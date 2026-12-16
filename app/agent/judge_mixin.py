"""What a judge reads of the user's own words (`JudgeMixin`): the user's preferences, the project's
rules as saved and their messages in the chat, for Full auto's judge of a command and of a read
outside the project - and a push's second key at Full auto, the day's question whether the user's
typed words ask for this very push (`_push_leave`)."""

import asyncio
import hashlib
import json
import logging
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import literal_column, select

from app import judge
from app.agent import push_words
from app.agent.cards import _answer
from app.agent.chain import chain_of
from app.agent.ctx import Ctx
from app.agent.push_words import NO_LEAVE
from app.checked import proof, proof_before
from app.db.models import Conversation, Message, Project, Provider, Run, project_of
from app.db.settings_models import app_settings
from app.judge import push_ask, push_judge, risk_judge
from app.llm import raw
from app.llm.providers import ask_once
from app.memory import preference_words
from app.teams.roles import LEAD, find_role
from app.teams.team import judge_chosen, judge_pick, would_run

if TYPE_CHECKING:
    from app.agent import AgentRunner

log = logging.getLogger("app.agent")


# Why a push Full auto's judge called fine waits on its card all the same (`_push_leave`): the
# second key is missing - asked, and no sentence of the user's asks for it (or why the one it
# found is none: `push_ask.says`)...
PUSH_NO_SENTENCE = push_ask.NO_SENTENCE
PUSH_OTHER_MODEL = (
    "KOLONİ's judge was answered by {model}, not the model measured for this question: its answer "
    "is not read"
)
# ...not asked...
PUSH_NOT_ASKED = "KOLONİ's judge was not asked whether your words ask for this push: {why}"
DAY_NOT_MEASURED = "no judge model is measured for that question yet"
DAY_TOO_LONG = "your words are longer than it reads whole"
DAY_NOT_YOURS = "this work is not one you started"
DAY_NO_ROOM = (
    "the work on this message is past its token limit, or its model's provider has no room"
)
# ...or no answer it could read.
PUSH_NO_ANSWER = "KOLONİ's judge did not answer whether your words ask for this push"
PUSH_UNREAD = push_ask.UNREAD


class JudgeMixin:
    """The part of `AgentRunner` that reads the user's own words for its judges, and asks the day's
    push question (`_push_leave`)."""

    def _judge_model(
        self: "AgentRunner",
        session,
        ctx: Ctx,
        conversation: Conversation,
        project: Project,
    ) -> Callable[[], tuple[Ctx, str | None] | None] | None:
        """Whom the day's push question asks in `ctx`'s turn (`_push_leave`). None where no judge
        model may be asked it: none to pick (`judge_pick`: the user's Judge model, else the Fast
        tier's first), or it is not one that passed the question's measurement as it runs
        (`judge.DAY_MEASURED`) - nor one asked only because the chosen one is down. Else what
        asks it, looked at as it is called: the model as `ctx` asks it and how its provider runs
        (`_on`), or None - the turn over its token limit (the app's), or no room on its
        provider."""
        chosen = judge_chosen(session)
        fast = judge_pick(
            session,
            would_run(session, find_role(session, LEAD), conversation),
            self.providers,
            chosen,
        )
        if fast is None:
            return None
        provider = session.get_one(Provider, fast[0].provider_id)
        # (measured as it runs, and the user's own pick: a model asked because the chosen one
        # is down is never the measured one)
        fallback = chosen is not None and (fast[0].provider_id, fast[1]) != chosen
        if fallback or not judge.measured(provider, fast[1], judge.DAY_MEASURED):
            return None

        def asking() -> tuple[Ctx, str | None] | None:
            limit = app_settings(session).turn_token_limit
            if (
                limit
                and self._turn_spent(session, ctx.run_id)[0] > limit
                or not self._has_room(session, provider, project)
            ):
                return None
            return self._on(session, ctx, *fast)

        return asking

    def _words_read(
        self: "AgentRunner", session, ctx: Ctx, project: Project
    ) -> tuple[dict[str, list[str]], str, list[str]]:
        """What a judge reads of the user's words in `ctx`'s turn (`_users_said`: the user's
        preferences, the project's rules as saved and their messages), their digest, and the
        messages a run may rest on. The digest covers which turns give leave too, so a turn that
        ended differently since changes it."""
        texts, leave = self._users_said(session, ctx.cid, project.rules)
        digest = hashlib.sha256(json.dumps([texts, leave], sort_keys=True).encode()).hexdigest()
        return texts, digest, leave

    def _words_still(self: "AgentRunner", ctx: Ctx, digest: str) -> bool:
        """Whether the user's words of `ctx`'s turn, gathered again once a judge answered - the
        project's rules read anew -, are still those `digest` was taken of (a "Don't." sent in
        the up to 20 s, or 90 s for a CLI, the judge may take is never passed over:
        `risk_judge.API_SECONDS`, `CLI_SECONDS`). False where they cannot be gathered (no
        project)."""
        with self._factory() as session:
            project = project_of(session, session.get_one(Conversation, ctx.cid))
            read = self._words_read(session, ctx, project) if project else None
            return read is not None and read[1] == digest

    @staticmethod
    def _users_said(session, cid: str, rules: str | None) -> tuple[dict[str, list[str]], list[str]]:
        """What the judge reads (`judge.said`), each masked: the user's preferences they confirmed
        (`preference_words.confirmed`: no line added by itself - it never loosens), this project's
        `rules` as saved, and their own messages in chat `cid` - those whose turn the app's own page
        started (`Run.by_user`), not one KOLONİ or an agent wrote as theirs -; and with them those
        of its messages a run may rest on, as the judge is shown them (the last perhaps cut): each
        whose turn did not end `NO_LEAVE` (stopped, failed or cut off by a restart). Such a turn's
        words are read all the same, but give no leave."""
        found = JudgeMixin._users_messages(session, cid)
        shown = [raw.hidden(content) for content, _status in found]
        said = judge.said(
            raw.hidden(preference_words.confirmed(session) or ""),
            raw.hidden(rules or ""),
            shown,
        )
        # (`judge.said` keeps the ones with words in their order, the last perhaps cut: each kept
        # one is the turn's of its place among those)
        ended = [status for one, (_c, status) in zip(shown, found, strict=True) if one.strip()]
        kept_ones = zip(said["message"], ended, strict=False)
        return said, [one for one, status in kept_ones if status not in NO_LEAVE]

    @staticmethod
    def _users_messages(session, cid: str) -> list:
        """The user's own messages in chat `cid` a judge reads (`_users_said`), newest first, at
        most `judge.MOST_MESSAGES`: each (content, its turn's status)."""
        return session.execute(
            select(Message.content, Run.status)
            .join(Run, Run.id == Message.run_id)
            .where(
                Message.conversation_id == cid,
                Message.role == "user",
                Message.agent_id.is_(None),
                Run.by_user.is_(True),
            )
            .order_by(Message.created_at.desc(), literal_column("messages.rowid").desc())
            .limit(judge.MOST_MESSAGES)
        ).all()

    async def _push_leave(
        self: "AgentRunner", ctx: Ctx, push: dict
    ) -> tuple[push_ask.Leave | None, str, str]:
        """A push's second key at Full auto (`RiskJudgeMixin._push_goes`): the sentence of the
        user's own typed words in this chat that asks for this very push (`push`: what
        `_push_takes` looked at - its branch, remote, kind and commits), as the day's question
        finds it (`push_ask.prompt`, one request of the judge's model, `_judge_said`) and KOLONİ
        reads its strict answer (`push_ask.says`: a whole sentence of their prose, in a turn that
        gives leave, not negated nor taken back, bound to this turn and the branch in hand or a
        standing word naming it, and for a force push, one to main, a delete, a tag or another
        remote the model's word that it asks for those kinds) - with the digest of their words it
        was asked on (the caller looks at them again after its last look at the repository:
        `_words_still`). (None, why, "") where there is none: first of all a turn that is not the
        user's own (`Run.by_user`: a To-do task's, a recipe's, the Scout's,
        a job's, one KOLONİ went on with never asks it), the judge model not measured for the
        question (`judge.DAY_MEASURED`, `_judge_model`), the turn past its token limit or no
        room on its provider, their words longer than it reads whole (never cut: a "don't" may stand
        past the cut), no answer or one it cannot read, a yes the reader does not take. Whether
        "when the tests pass" is met is the model's, read from the tests' fact the question states
        (`_tests_fact`)."""
        with self._factory() as session:
            if (turn := self._push_turn(session, ctx)) is None:
                return None, PUSH_NOT_ASKED.format(why=DAY_NOT_YOURS), ""
            conversation = session.get_one(Conversation, ctx.cid)
            project = project_of(session, conversation)
            asks = self._judge_model(session, ctx, conversation, project) if project else None
            if project is None or asks is None:
                return None, PUSH_NOT_ASKED.format(why=DAY_NOT_MEASURED), ""
            words, said, digest, short = self._push_words(session, ctx, project, turn)
            if short:  # (their newest words alone past what it reads: never cut inside them)
                return None, PUSH_NOT_ASKED.format(why=DAY_TOO_LONG), ""
            if not any(one.leave for one in words):
                return None, PUSH_NO_SENTENCE, ""
            if (picked := asks()) is None:
                return None, PUSH_NOT_ASKED.format(why=DAY_NO_ROOM), ""
            # (who must answer, where the measured name is an alias a newer model may take)
            kind = session.get_one(Provider, picked[0].provider_id).kind
            answers = judge.DAY_ANSWERED_BY.get((kind, picked[0].model_name or ""))
        start = self._word_start(turn) or {}
        # (a bare "push it" of this turn means the work in hand: the branch the turn began on, or
        # one made in it, at the commit it began on or one after it - never another branch's
        # checked out meanwhile; any other the sentence names)
        root, tip, branch = Path(push["root"]), push["tip"], push.get("branch") or ""
        head, woken = start.get("head") or "", turn != ctx.run_id
        # (in a woken answer only the branch its chain's head began on: one made since, by
        # anyone, is no work in hand of that message - its sentence must name it)
        own = (
            branch == start.get("branch")
            or not woken
            and branch not in start.get("names", [branch])
        )
        in_hand = (
            bool(head) and own and await asyncio.to_thread(push_judge.descends, root, head, tip)
        )
        # (the commits' subjects, read only now a model is asked: an agent's words, masked as its
        # stored messages are)
        # (a tag's commit, not HEAD's; a delete sends none)
        sends = "" if push.get("delete") else push.get("sends") or tip
        subjects = (
            await asyncio.to_thread(
                push_judge.subjects_here, root, sends, push.get("remote") or "origin"
            )
            if sends
            else []
        )
        commits = [raw.hidden(one) for one in subjects]
        sent = (
            await asyncio.to_thread(
                push_judge.sent_tests, root, sends, push.get("remote") or "origin"
            )
            if sends
            else None
        )
        with self._factory() as session:
            tests = self._tests_fact(session, ctx, sends, sent)
        described = {**push, "commits": commits, "in_hand": in_hand, "woken": woken, "tests": tests}
        asked = push_ask.prompt(described, said)
        by: list[str | None] = []
        said = await self._judge_said(ctx, *picked, asked, by)
        if said is None:
            return None, PUSH_NO_ANSWER, ""
        if answers and by != [answers]:  # (another model answered than the one measured: unread)
            return (
                None,
                PUSH_OTHER_MODEL.format(model=by[0] if by and by[0] else "one that did not say"),
                "",
            )
        leave, why = push_ask.says(said, described, words, set(start.get("pushed_on") or ()))
        if leave is None:
            return None, why, ""
        return leave, "", digest

    def _tests_fact(
        self: "AgentRunner", session, ctx: Ctx, sends: str, sent: push_judge.Sent | None = None
    ) -> str:
        """The project's tests as the day's question states them (`push_ask.tests_fact`): this
        turn's newest run_checks answer as it gave it (`Proof.answered`; in a woken answer, that
        answer's, over its chain's work) - its verdict, all its rows, and git's state as its
        pass's first run of KOLONİ's began (its look: unknown where none was taken - in a copy, or
        on runs of an agent's) -, the commit the push sends (`sends`), and whether a change was
        recorded after its pass began (`proof.last_change` of what run_checks checks now -
        `_checked_scope` - past `Proof.seen`). And, whatever turn made them, what went away in
        what it sends (`sent`, `push_judge.sent_tests`): its removed test files, and the drops
        in a count on record since (`_drops_on_record`)."""
        sent = sent or push_judge.Sent([], None)
        went = (self._drops_on_record(session, ctx, sent.since), sent.removed)
        held = self._proofs.get(ctx.run_id)
        if held is None or held.answered is None:
            return push_ask.tests_fact(None, sends, False, *went)
        verdict, rows, _gone, look = held.answered
        before = look[0] if look else None
        later = proof.last_change(
            session, ctx.run_id, also=self._checked_scope(session, ctx.run_id)
        )
        ran = {
            "verdict": verdict,
            "rows": [dict(one) for one in rows],
            "head": before.head if before else None,
            "dirty": before.dirty if before else None,
        }
        changed = later is not None and held.seen is not None and later > held.seen
        return push_ask.tests_fact(ran, sends, changed, *went)

    def _drops_on_record(self: "AgentRunner", session, ctx: Ctx, since) -> list[str]:
        """The drops in a count a push sends (`since`: what its commits were made on; None: it
        sends none), from the record, not from the turn: the "count" rows of the project's
        Checked notes of passes since then (their own time: `proof_before.drops_now`), and this
        turn's not yet written - each suite's highest count
        that ran (lowest skipped) against its last passing run now. A drop put back since is no
        drop; a suite Forget it dropped is none."""
        project = self._project(session, ctx.cid)
        if project is None or since is None:
            return []
        notes = session.scalars(
            select(Message.blocks)
            .join(Conversation, Conversation.id == Message.conversation_id)
            .where(
                Conversation.project_id == project.id,
                Message.role == "checked",
                Message.created_at >= since,
            )
        )
        held = self._proofs.get(ctx.run_id)
        rows = [*(row for blocks in notes for row in (blocks or {}).get("rows") or [])]
        return proof_before.drops_now(
            [*rows, *(held.rows if held is not None else [])], project.tests_green or {}, since
        )

    def _day_eligible(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether a model may be asked the day's push question in `ctx`'s turn: one measured for
        it (`judge.DAY_MEASURED`) as `_judge_model` picks it. With none, a push goes the
        way it went before 0.1.14 - nothing more is read, run or asked for it."""
        if not judge.DAY_MEASURED:
            return False
        with self._factory() as session:
            conversation = session.get(Conversation, ctx.cid)  # (none: no chat - not eligible)
            project = project_of(session, conversation) if conversation is not None else None
            return project is not None and (
                self._judge_model(session, ctx, conversation, project) is not None
            )

    def _push_turn(self: "AgentRunner", session, ctx: Ctx) -> str | None:
        """The turn whose typed message a push in `ctx`'s turn may rest on: its own, where the
        user's page started it (`Run.by_user`) or their click did (`Run.users_click`: an approved
        plan's work, whose typed message is the request the plan answers - `push_words` reads
        that alone, never the plan's text); in a woken answer, the head of its chain - the
        user's own message or click whose agents' reports woke it (`chain_of`: by `woken_by`,
        never by where it stands) - only while that head's start of the repository is kept
        (`_chain_git`: a bare "push it" is of the work in hand then). None for any other turn
        (a To-do task's, a plan's own, a job's, Fix it's, a chain not found)."""
        run = session.get_one(Run, ctx.run_id)
        if run.by_user or run.users_click:  # (a click's: only what they typed - `push_words`)
            return run.id
        head = chain_of(session, run.id)[0] if run.woken else run.id
        return head if head != run.id and head in self._chain_git else None

    def _words_start(self: "AgentRunner", ctx: Ctx) -> tuple[dict | None, bool]:
        """`_word_start` of `ctx`'s turn of the user's words (`_push_turn`; None for none), and
        whether that is not its own - a woken answer's, on its chain head's word (on record)."""
        with self._factory() as session:
            turn = self._push_turn(session, ctx)
        return (self._word_start(turn) if turn else None), turn not in (None, ctx.run_id)

    def _word_start(self: "AgentRunner", turn: str) -> dict | None:
        """The repository as the turn of the user's words began (`_push_turn`'s): its own, or the
        chain's head's kept for its woken answers."""
        return self._git_at.get(turn) or self._chain_git.get(turn)

    def _push_words(
        self: "AgentRunner", session, ctx: Ctx, project: Project, turn: str | None = None
    ) -> tuple[list[push_ask.Word], list[push_ask.Said], str, bool]:
        """What the day's question reads (`push_words`: what the user typed, the words a yes may
        rest on, and all their words in one timeline - what they typed, which may ask, and what
        can only take an ask back, what they pasted among them) and one digest of it
        all with the preferences and rules a judge reads (`_words_read`) - looked at again after
        the last look at the repository (`_push_words_still`)."""
        also = self._words_read(session, ctx, project)[1]
        turn = turn or ctx.run_id
        words, said, short = push_words.read(session, ctx.cid, turn, turn != ctx.run_id)
        return words, said, push_words.digest(words, said, also), short

    def _push_words_still(self: "AgentRunner", ctx: Ctx, digest: str) -> bool:
        """Whether what the day's question read is still what it was (`_push_words`): a "don't"
        typed, answered or told while it read stops the push. False with no project."""
        with self._factory() as session:
            project = project_of(session, session.get_one(Conversation, ctx.cid))
            turn = self._push_turn(session, ctx)
            return (
                project is not None
                and turn is not None
                and self._push_words(session, ctx, project, turn)[2] == digest
            )

    async def _judge_said(
        self: "AgentRunner",
        ctx: Ctx,
        asking: Ctx,
        mode: str | None,
        asked: str,
        by: list[str | None] | None = None,
    ) -> str | None:
        """The day's question's request (`_push_leave`): what the judge's model answered `asked` (a
        reasoning model's thinking taken off, `_answer`), in the turn's usage (`_own_request`);
        None where it failed or timed out (Full auto's judge's limits). `by` gets the model its
        answer says answered (None: it did not say). A Stop goes on as a Stop."""
        try:
            try:
                # (a CLI's one-shot start is longer: Full auto's judge's limit for it)
                async with asyncio.timeout(
                    risk_judge.API_SECONDS if mode is None else risk_judge.CLI_SECONDS
                ):
                    said, answer = await ask_once(
                        asking.model, asking.model_name or "", [{"role": "user", "content": asked}]
                    )
            except BaseException:
                self._own_request(ctx, asking, mode, None)  # sent, and not heard out
                raise
            self._own_request(ctx, asking, mode, answer)
            if by is not None:
                by.append(getattr(answer, "model", None))
        except asyncio.CancelledError:
            raise
        except Exception:
            log.warning("run %s: the push question failed", ctx.run_id, exc_info=True)
            return None
        return _answer(said)
