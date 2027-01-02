"""Questions for the user (ask_user) and who answers them.
`QuestionsMixin` holds an agent's question - the Orchestrator's to the user, a sub-agent's to the
Orchestrator (`lead_questions`) - and the user's words told to an agent at work.
"""

import asyncio
import contextlib
import logging
from collections.abc import Callable
from datetime import timedelta
from typing import TYPE_CHECKING

from sqlalchemy import literal_column, select
from sqlalchemy.orm import Session

from app import memory as kept
from app.agent import lead_questions
from app.agent.chain import request_of
from app.agent.ctx import Ctx
from app.agent.push_words import USER_TELL
from app.agent.words import (
    AGENT_TERMINAL,
    ANSWER_PREFIX,
    ANSWER_STEERED,
    LEAD_TOLD_ABOUT,
    OF_THE_USER,
    READY_FOR_YOU,
    TOLD_UNREAD,
    WORD_MAYBE_UNREAD,
    WORD_NOT_SENT,
    ByVoice,
    OnCard,
)
from app.db.models import (
    Agent,
    FileChange,
    Merge,
    Message,
    Question,
    Run,
    ToolCall,
    now,
)
from app.db.settings_models import app_settings
from app.llm.delivery import NOT_SENT, TAKEN, UNKNOWN
from app.shapes.serialize import file_change_out, question_out
from app.teams.roles import list_roles, title_of
from app.teams.team import quoted
from app.told.canvas import DRAWN
from app.told.everyone import SAID_AGAIN
from app.told.orchestrator import (
    ANSWERED_BY_VOICE,
    BY_VOICE,
    DECIDED_ON_CARD,
    GOES_ON,
    GOES_ON_HERE,
    MAY_GO_ON,
    PUT_IN_MEANWHILE,
    SAY_AS_ASKED,
    SAY_IN,
    SAY_PROMPT,
    SAY_STYLE,
    THREW_MEANWHILE,
)
from app.toolbox.tools import ToolError, plan_question
from app.toolbox.tools_at_work import ROLE_JUST_OPENED

if TYPE_CHECKING:
    from app.agent import AgentRunner

log = logging.getLogger("app.agent")

# How long an answer given is waited for on record (`take_answer`).
ANSWER_SECONDS = 5.0
# The most a question's result waits for the user's answer to be written into its CLI's turn
# (`_answer_steered`), whatever goes in before it: past `STEER_SECONDS` for each, so only a CLI that
# hangs meets it.
STEERED_SECONDS = 30.0

# Seen live: with its answer given at once, an agent asked the same question 20 times in 8
# minutes for "a new answer". From the third time it is not asked: it is told the answer stands -
# the same words each time, so the repeat is counted as any repeated failure (`signs.Counts`: a
# sign at 3, a word at 5) and moves no clock (`_counted`); nothing is stopped.
ASKED_AGAIN_AT = 3
ASKED_AGAIN = (
    "You asked this again; the answer stands: {answer}. Don't ask it again; "
    "go on with the answer, or report what blocks you."
)

# The Orchestrator's own question the user did not answer in Settings' minutes (`when_away` "lead",
# `away_minutes`): its ask_user returns this - the Orchestrator decides what can be undone, as the
# main session in a Claude Code session does with the user away (no other model, no side call).
AWAY_LEFT = (
    "The user has not answered in {minutes} and may not be at the screen. Decide yourself what "
    "can be undone and record each such decision {record}; leave what is outward or cannot be "
    "undone (a push, a send, a delete, spending) for them; go on with the rest, and say in your "
    "answer what you decided for them and what still waits for their word."
)
# ...and after it, where the chat's design is agreed on first (`_design_waits`). Live, 30 Dec 2026:
# asked which of three drafts, unanswered, Opus took its own pick and changed the page with no card.
AWAY_DESIGN = (
    " This is not their yes to a design: Spec and plan is on in this chat. For a job whose design "
    "they have not approved, take the answer you recommended, say in the design's details that you "
    "chose it, and put the design on its card with agree_first. The card waits for them: change "
    "nothing before they approve it."
)
RECORDED = "with note_decision"
RECORDED_IN_ANSWER = "in your answer (not with note_decision here)"
# The repeat guard's mark of a question that went on (`_asked_again`): the same question asked
# again gets the same words at once, no card - seen: six asks, six cards and six waits.
WENT_ON_KEPT = "\0went on\0"
# ...and KOLONİ's line in the chat (kept out of the answer's fold: MessageList's `UNFOLDED`).
WENT_ON_LINE = (
    "You did not answer the Orchestrator's question in {minutes}: {question} - it went on "
    "without your answer, deciding what can be undone itself; its answer says what it decided "
    "and what waits for you."
)

# The user's own word to an agent at work, from its window (`tell_at_work`).
USER_TOLD = "The user tells you while you work - their own word: {words}"
# ...and what the Orchestrator does with it. (31 Dec 2026, live: Opus had "how is it going" in 23 s
# and answered in 2:19; a question beside the job, had in 14 s, stood unanswered for minutes.)
ANSWER_NOW = (
    "\n\nAnswer them now with tell_user, all they said in one message, before your next step: a "
    "sentence or two for each, more where the question needs it. Then go on with the work, and "
    "with what their word changes in it."
)

# ...and the Orchestrator hears it too, else it reports what the user asked for as unasked.
LEAD_TOLD = "KOLONİ: the user told {name} while it worked - their own word: {words}"


class QuestionsMixin:
    """The agent runner's part that asks the user, or answers for them where it may."""

    # --- questions -----------------------------------------------------------

    async def _agents_question(
        self: "AgentRunner",
        ctx: Ctx,
        call_id: str,
        args: dict,
    ) -> tuple[str, str]:
        """An agent's own ask_user. The Orchestrator's waits for the user; a sub-agent's is the
        Orchestrator's to answer or ask the user (`lead_questions`) - never a card. The same words
        and options, answered twice in the turn (a sub-agent's: asked twice), are not asked a third
        time: the agent is told the answer stands (`ASKED_AGAIN`); the Orchestrator's that went on
        unanswered (`AWAY_LEFT`) is not asked again at all - it reads the same words at once, no
        card."""
        text, options = plan_question(args)
        if text.casefold().startswith(READY_FOR_YOU.casefold()):
            # (The page would draw it as KOLONİ's own card, with its Take in.)
            raise ToolError(
                f'a question may not start with "{READY_FOR_YOU}": '
                "that is KOLONİ's own card. Ask it in other words."
            )
        key = (ctx.agent_id, text, tuple(one for one in options if one != "Stop"))
        asked = self._asked_again.setdefault(ctx.run_id, {})
        count, answer = asked.get(key, (0, None))
        if answer is not None and answer.startswith(WENT_ON_KEPT):  # (no card again: `AWAY_LEFT`)
            asked[key] = (count + 1, answer)
            return "succeeded", answer.removeprefix(WENT_ON_KEPT)
        if (answer is not None or ctx.depth) and count + 1 >= ASKED_AGAIN_AT:
            answer = answer or lead_questions.UNANSWERED  # (a sub-agent's never answered)
            count += 1
            asked[key] = (count, answer)
            return "failed", ASKED_AGAIN.format(answer=quoted(answer[:300]))
        if ctx.depth:  # (the Orchestrator's: it answers, asks the user, or nobody does)
            status, said, given = await lead_questions.ask(self, ctx, text, options)
            asked[key] = (count + 1, given or answer or "")
            return status, said
        ids: list[str] = []
        status, output = await self._ask_user(ctx, call_id, args, ids=ids, away=True)
        with self._factory() as session:
            question = session.get_one(Question, ids[0])
            given, went = question.answer, question.status == "went_on"
        if given is not None or went:
            asked[key] = (count + 1, WENT_ON_KEPT + output if went else given or "")
        return status, output

    async def _ask_user(
        self: "AgentRunner",
        ctx: Ctx,
        call_id: str | None,
        args: dict,
        ids: list[str] | None = None,
        tell: bool = True,
        away: bool = False,
    ) -> tuple[str, str]:
        """Put a question to the user and wait, however long, for the answer.
        `ids`: given, the question's id is put in it.
        `tell`: False where the caller tells the desktop itself (`_users_word`). `call_id` None:
        a card of the turn's own, under no call. `away`: the Orchestrator's own ask_user - not
        answered in Settings' minutes, it returns to the Orchestrator (`_away_clock`)."""
        text, options = plan_question(args)
        with self._factory() as session:
            question = Question(
                run_id=ctx.run_id,
                agent_id=ctx.agent_id,
                tool_call_id=call_id,
                question=text,
                options=options,
            )
            session.add(question)
            session.commit()
            question_id = question.id
        if ids is not None:
            ids.append(question_id)

        future: asyncio.Future[str] = asyncio.get_running_loop().create_future()
        self._answers[question_id] = future
        went: list[int] = []  # (its minutes, once they went with no answer: `_away_clock`)
        stand_down = (
            self._away_clock(
                question_id,
                future,
                went,
                lambda m: self._question_went_on(ctx, question_id, text, m),
            )
            if away
            else (lambda: None)
        )
        # (its clock set first: the card says when the Orchestrator goes on)
        payload = question_out(question, self.goes_on_at.get(question_id))
        self.bus.emit(ctx.cid, ctx.run_id, "question.created", payload)
        self._update_run(ctx.run_id, ctx.cid, status="waiting_approval")

        def heard(answer: str, _waits: bool) -> None:
            # On record the moment it is given, however long the agent then stands in
            # line for a place: an answer is not asked for twice. (None where the minutes went:
            # no answer is the user's - `_question_went_on`.)
            if went:
                return
            with self._factory() as session:
                question = session.get_one(Question, question_id)
                question.status, question.answer, question.answered_at = ("answered", answer, now())
                if isinstance(answer, OnCard):  # (no words of theirs)
                    question.status, question.answer = "on_card", None
                question.by_voice = isinstance(answer, ByVoice)
                session.commit()
                payload = question_out(question)
            self.bus.emit(ctx.cid, ctx.run_id, "question.updated", payload)
            self._back_at_screen(ctx.run_id)

        try:
            answer = await self._users_word(ctx, future, heard, tell=tell)
        finally:
            stand_down()
            self._answers.pop(question_id, None)
            self.goes_on_at.pop(question_id, None)
            # Also when it is cut short: the turn no longer waits on this question.
            self._update_run(ctx.run_id, ctx.cid, status="running")
        if went:  # (its card and the chat's line said so as the minutes ended: `_question_went_on`)
            said = f"{went[0]} minute" + ("" if went[0] == 1 else "s")
            left = AWAY_LEFT.format(minutes=said, record=self._record_where(ctx))
            with self._factory() as session:
                return "succeeded", left + (AWAY_DESIGN if self._design_waits(session, ctx) else "")
        if isinstance(answer, OnCard):
            return "succeeded", str(answer)
        await self._answer_steered(ctx, answer)
        note = f"\n\n{ANSWERED_BY_VOICE}" if isinstance(answer, ByVoice) else ""
        return "succeeded", ANSWER_PREFIX + answer + note

    async def _answer_steered(self: "AgentRunner", ctx: Ctx, answer: str) -> None:
        """The user's answer to this agent's question written into its CLI's turn as their word,
        before the question's result - where its own check reads the user's messages, never a
        tool's result (`check_reads_user`), and looks at its steps. Live, 23 Dec 2026: told "ask me
        X first and wait", Copilot asked, was answered, and its check refused the edit all the same
        (3 of 3); with the answer in its turn as the user's word it approved. The answer's words
        alone, never the question's, which an agent wrote. The result waits till it is written -
        after another word on its way there (`_changing`) - or can be no more, the CLI's turn over
        (a Stop ends this wait too), STEERED_SECONDS at most. No record: the question holds it, and
        its result brings it too, also where this could not be written."""
        if not getattr(ctx.model, "check_reads_user", False) or self._full_access(ctx):
            return
        told = f"{ANSWER_STEERED} {quoted(answer)}"

        # (not written in time, it is let go: later it would reach the next turn)
        with contextlib.suppress(TimeoutError):
            async with asyncio.timeout(STEERED_SECONDS):
                while ctx.agent_id in self._changing:  # (one at a time, as `_steer_notes` waits)
                    await asyncio.sleep(0.05)
                try:
                    await self._steer_sent(ctx, told, kept=True)
                except Exception as exc:
                    log.warning("agent %s: its answer was not steered: %r", ctx.agent_id, exc)

    def _away_clock(
        self: "AgentRunner",
        question_id: str,
        asked: asyncio.Future[str],
        went: list[int],
        gone_now: Callable[[int], None],
    ) -> Callable[[], None]:
        """The Orchestrator's own question, at Settings' `when_away` "lead": after `away_minutes`
        unanswered, it is let go (its minutes put in `went`, `gone_now` called with them at once -
        its card closed then, not once the Orchestrator has a place again) - the Orchestrator goes
        on and decides what can be undone (`AWAY_LEFT`); "waits": it waits for the user. Returns
        its stand-down; the moment is kept in `goes_on_at`.
        shortcut: the minutes are read as it is asked - a change in Settings counts for the next
        question; read them again at their end if one is seen to wait on."""
        with self._factory() as session:
            own = app_settings(session)
            if own.when_away != "lead":
                return lambda: None
            minutes = own.away_minutes

        def gone() -> None:
            if asked.done():
                return
            went.append(minutes)
            try:
                gone_now(minutes)
            finally:  # (whatever the record does, the Orchestrator goes on)
                asked.set_result("")

        self.goes_on_at[question_id] = now() + timedelta(minutes=minutes)
        later = self.call_later or asyncio.get_running_loop().call_later
        return later(minutes * 60.0, gone).cancel

    def _question_went_on(
        self: "AgentRunner", ctx: Ctx, question_id: str, text: str, minutes: int
    ) -> None:
        """The Orchestrator's question its minutes went by unanswered, as they end: its card closed
        as not answered ("went_on" - an answer sent now is refused) and KOLONİ's line in the chat
        (`WENT_ON_LINE`). Its decisions are its own records (note_decision), none here."""
        with self._factory() as session:
            question = session.get_one(Question, question_id)
            question.status = "went_on"
            session.commit()
            payload = question_out(question)
        self.bus.emit(ctx.cid, ctx.run_id, "question.updated", payload)
        said = f"{minutes} minute" + ("" if minutes == 1 else "s")
        shown = lead_questions.shown(self, ctx, text)
        self._koloni_line(ctx.cid, ctx.run_id, WENT_ON_LINE.format(minutes=said, question=shown))

    def _record_where(self: "AgentRunner", ctx: Ctx, offered: bool | None = None) -> str:
        """How the Orchestrator records what it decided for the user (`AWAY_LEFT`, `USER_AWAY`):
        with note_decision where it is offered it (`offered`, else `_at_work_open`), else in its
        answer."""
        offered = self._at_work_open(ctx) if offered is None else offered
        return RECORDED if offered else RECORDED_IN_ANSWER

    def _back_at_screen(self: "AgentRunner", run_id: str) -> None:
        """A word of the user's came into the answer (`word_came`, or an answer to a question of
        it): they are at the screen, so a question of the Orchestrator's that went on unanswered
        (`WENT_ON_KEPT`) makes a card again when it is asked again - not the away words
        of before."""
        asked = self._asked_again.get(run_id, {})
        for key in [k for k, (_n, said) in asked.items() if said.startswith(WENT_ON_KEPT)]:
            del asked[key]

    def answer_question(self: "AgentRunner", question_id: str, answer: str) -> bool:
        """Deliver the user's answer to the waiting agent; False if nothing waits."""
        future = self._answers.get(question_id)
        if future is None or future.done():
            return False
        future.set_result(answer)
        return True

    def decided_while_asked(self: "AgentRunner", session: Session, merge: Merge) -> bool:
        """The user put a card's work in, or threw it away, while the Orchestrator's own ask_user
        about the same request waits: that wait ends, and its result says so (`DECIDED_ON_CARD`).
        False: no such question waits. Never KOLONİ's own card, such as leave for a folder."""
        did = {"applied": PUT_IN_MEANWHILE, "rejected": THREW_MEANWHILE}.get(merge.status)
        run = session.get_one(Run, merge.run_id)
        asked = self.question_here(run.conversation_id, run.topic_id) if run.topic_id else None
        if did is None or asked is None:
            return False
        question = session.get_one(Question, asked)
        call = session.get(ToolCall, question.tool_call_id) if question.tool_call_id else None
        if call is None or call.name != "ask_user":
            return False
        if merge.run_id not in request_of(session, question.run_id):
            return False
        agent = session.get_one(Agent, merge.agent_id)
        did = did.format(whose=f"{title_of(agent.name or agent.role_name)}'s")
        return self.answer_question(asked, OnCard(DECIDED_ON_CARD.format(did=did)))

    async def take_answer(
        self: "AgentRunner", question_id: str, answer: str, pasted: list | None = None
    ) -> bool:
        """`answer_question`, and whether the answer is on record: the agent's task writes it
        (`_ask_user`), and False where nothing waited or a Stop got there first - the agent never
        saw it. (Handed over before anything is awaited.) `pasted`: what of it the user pasted
        (`Question.pasted`), on record before the agent goes on with it.
        shortcut: not on record in ANSWER_SECONDS, it is told as not taken, though the agent may
        read it yet - the user's words sent as a message then come twice, never lost; take the
        answer back there if one is ever seen so late."""
        waits = self._answers.get(question_id)
        if pasted and waits is not None and not waits.done():
            with self._factory() as session:
                session.get_one(Question, question_id).pasted = pasted
                session.commit()
        if not self.answer_question(question_id, answer):
            return False
        deadline = asyncio.get_running_loop().time() + ANSWER_SECONDS
        while True:
            await asyncio.sleep(0.01)
            with self._factory() as session:
                status = session.get_one(Question, question_id).status
            if status != "pending" or asyncio.get_running_loop().time() > deadline:
                # (Superseded: heard, and its card asked again at once.)
                return status in ("answered", "superseded")

    def question_here(self: "AgentRunner", cid: str, topic_id: str) -> str | None:
        """The Orchestrator's own question that waits for the user in this chat and topic - the one
        asked first, as the page's card opens on it; None for none. Never a sub-agent's, nor an old
        chat's card of KOLONİ's (`leave`)."""
        with self._factory() as session:
            pending = session.scalars(
                select(Question.id)
                .join(Run, Run.id == Question.run_id)
                .join(Agent, Agent.id == Question.agent_id)
                .where(
                    Run.conversation_id == cid,
                    Run.topic_id == topic_id,
                    Agent.depth == 0,
                    Question.status == "pending",
                    Question.leave.is_(False),
                )
                .order_by(Question.created_at, literal_column("questions.rowid"))
            ).all()
        waits = (one for one in pending if (wait := self._answers.get(one)) and not wait.done())
        return next(waits, None)

    def _how_said(self: "AgentRunner", ctx: Ctx, message_id: str) -> str:
        """What goes after a word of the user's into a CLI's turn: `_said_how`, `_opened_by`,
        `_to_say`."""
        with self._factory() as session:
            word = session.get_one(Message, message_id)
            said = self._said_how(word, True) + self._opened_by(session, ctx, word)
            return said + self._to_say(session, session.get(Run, word.run_id))

    def _opened_by(self: "AgentRunner", session: Session, ctx: Ctx, word: Message) -> str:
        """What goes after a word of the user's sent into the answer at work: the roles that were
        closed in this chat until it named them (`ROLE_JUST_OPENED`); "" for none, and for an agent
        that opens none. Never on record: the message stays theirs."""
        if ctx.depth or "spawn_agent" not in set(ctx.tools) - self._off():
            return ""
        at = word.created_at
        before = self._named(session, word.run_id, at - timedelta(microseconds=1))
        opened = self._named(session, word.run_id, at) - before
        names = [one.name for one in list_roles(session) if one.name.casefold() in opened]
        return "".join(f"\n\n{ROLE_JUST_OPENED.format(role=title_of(one))}" for one in names)

    @staticmethod
    def _said_how(word: Message, into: bool) -> str:
        """What goes after words of the user's that a speech model wrote down, that are said again
        in the folder their chat moved to, or that came with a drawing; "" for others.
        `into`: they came into a turn at work, they did not start it."""
        goes_on = GOES_ON_HERE if into else GOES_ON
        notes = [BY_VOICE, MAY_GO_ON] if word.by_voice else []
        notes += [goes_on] if word.goes_on else []
        notes += [SAID_AGAIN] if word.again else []
        notes += [DRAWN.format(data=word.from_canvas)] if word.from_canvas else []
        return "".join(f"\n\n{note}" for note in notes)

    @staticmethod
    def _to_say(session: Session, turn: Run | None) -> str:
        """What goes after the user's words in a turn that asked for a spoken answer: the line to
        say, in the manner they chose; "" in any other. A later turn does not read it."""
        if turn is None or not turn.spoken:
            return ""
        style, language = turn.spoken.get("style"), kept.answer_in(session)
        parts = [
            SAY_PROMPT,
            SAY_STYLE.format(style=quoted(style)) if style else "",
            # (in "Answer in" where set - one language for all it writes)
            SAY_IN.format(language=language) if language else SAY_AS_ASKED,
        ]
        return f"\n\n(KOLONİ, for this answer only: {' '.join(filter(None, parts))})"

    async def tell_at_work(
        self: "AgentRunner", agent_id: str, words: str, to_lead: bool = False
    ) -> str | None:
        """Pass the user's own word, from an agent's window, to it while it works (`steer`):
        theirs, with their authority, on record in its conversation as KOLONİ passed it on.
        `to_lead`: to the turn's Orchestrator instead, about it, for a CLI that hears nothing
        while it works. Returns why not, or None once said."""
        ctx = self._ctxs.get(agent_id)
        with self._factory() as session:
            agent = session.get(Agent, agent_id)
            at_work = agent is not None and agent.status not in AGENT_TERMINAL
        if ctx is None or not at_work:
            return "it has finished"
        if to_lead:
            if (lead := self._lead_of(ctx.run_id)) is None or lead.agent_id == agent_id:
                return "the Orchestrator is not at work"
            name = ctx.name or ctx.role
            said = LEAD_TOLD_ABOUT.format(name=name, words=quoted(words))
            mark = {USER_TELL: words, OF_THE_USER: True}
            note = self._send(lead, lead, said, False, True, blocks=mark)
            unread = TOLD_UNREAD.format(name=name, words=quoted(words))
            self._told_lead_word(lead, note, unread)
            return None
        told = USER_TOLD.format(words=quoted(words))
        door = agent_id in self._doors
        sent = await self._steer_sent(ctx, told, kept=True)
        if isinstance(sent, str):
            return self._not_taken(ctx, sent, door)
        note = self._send(ctx, ctx, told, delivered=True, koloni=True, blocks={USER_TELL: words})
        if sent is not None:  # (into its CLI's turn - what came of it, once it shows it)
            sent.then(lambda outcome: self._told_went(ctx, note, words, outcome))
        if ctx.depth and (lead := self._lead_of(ctx.run_id)) is not None:
            self._send(
                lead,
                lead,
                LEAD_TOLD.format(name=ctx.name or ctx.role, words=quoted(words)),
                delivered=False,
                koloni=True,
                blocks={OF_THE_USER: True},
            )
        return None

    def _told_went(self: "AgentRunner", ctx: Ctx, note: str, words: str, outcome: str) -> None:
        """What came of the user's word steered into an agent's CLI turn from its window. Unknown:
        the user is told so in the chat, and it is never sent again. Not sent (its CLI's no came
        after STEER_SECONDS: its turn was over): put back (`_put_back`), and said in the chat
        too, since a CLI whose turn is over may take no step to be handed it in."""
        if outcome == TAKEN:
            return
        if outcome == NOT_SENT:
            self._put_back(ctx, note)
        said = WORD_MAYBE_UNREAD if outcome == UNKNOWN else WORD_NOT_SENT
        name = title_of(ctx.name or ctx.role)
        self._koloni_line(ctx.cid, ctx.run_id, said.format(name=name, words=quoted(words)))

    def _mark_change(self: "AgentRunner", ctx: Ctx, change_id: str, status: str) -> None:
        """Put a file change's new `status` on record and tell the page; nothing where it has
        that status already."""
        with self._factory() as session:
            change = session.get_one(FileChange, change_id)
            if change.status == status:
                return
            change.status, change.decided_at = status, now()
            session.commit()
            payload = file_change_out(change)
        self.bus.emit(ctx.cid, ctx.run_id, "file_change.updated", payload)
