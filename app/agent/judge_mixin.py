"""What a judge reads of the user's own words (`JudgeMixin`): the user's preferences, the project's
rules as saved and their messages in the chat, for Full auto's judge of a command and of a read
outside the project - and a push's one key at Full auto (0.2.1), the push question whether the
user's typed words ask for this very push (`_push_leave`)."""

import asyncio
import hashlib
import json
import logging
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from sqlalchemy import literal_column, select

from app import git, judge
from app.agent import push_words
from app.agent.cards import _answer
from app.agent.chain import chain_of
from app.agent.ctx import Ctx
from app.agent.push_words import NO_LEAVE
from app.db.models import Conversation, Message, Project, Provider, Run, project_of
from app.db.settings_models import app_settings
from app.judge import push_ask, push_judge, risk_judge
from app.llm import raw
from app.llm.providers import ask_once
from app.memory import one_line, preference_words
from app.teams.roles import LEAD, find_role
from app.teams.team import judge_chosen, judge_pick, would_run

if TYPE_CHECKING:
    from app.agent import AgentRunner

log = logging.getLogger("app.agent")


# Why the push question gave no yes (`Asked.no`): the push is refused, and the Orchestrator told why
# (`RiskJudgeMixin._push_goes`) - KOLONİ's words, which the record shows too.
PUSH_NO_SENTENCE = push_ask.NO_SENTENCE
DAY_NOT_YOURS = (
    "this work is not one the user started in this chat (a To-do task's, a recipe's or a job's)"
)
NO_PROJECT = "this chat has no project folder"
# Why the judge could not look (`Asked.not_looked`): an ordinary push goes on the Orchestrator's own
# reading of the user's words (the owner, 19 Dec 2026: "if the judge cannot look, the model looks
# itself and decides"), and the record says so - any other kind is refused (`_push_leave`).
NO_JUDGE = "no judge model to ask: none is chosen, and the Fast tier has none"
DAY_TOO_LONG = (
    "the user's newest words are longer than KOLONİ's judge reads whole - ask for the push in a "
    "short message"
)
DAY_NO_ROOM = (
    "the work on this message is past its token limit, or its model's provider has no room"
)
PUSH_NO_ANSWER = "it did not answer in time, or its request failed"
PUSH_UNREAD = push_ask.UNREAD
# Where the judge could not look and the push is refused all the same (`_push_leave`): a kind no
# plain "push it" asks for - only a sentence the judge read and named it may - and a push the judge
# said no to earlier in this turn (an agent that tries again until it cannot look gets no further).
NOT_LOOKED_KIND = (
    "KOLONİ's judge could not look ({why}), and {what} goes only on a sentence of the user's that "
    "the judge read and found naming it - they can push it themselves, or ask again once the "
    "judge can look"
)
SAID_NO_BEFORE = (
    "KOLONİ's judge answered no earlier in this turn to a push to this place or of this work, and "
    "could not look this time ({why})"
)


def _place(push: dict) -> tuple[str, str]:
    """Where a push sends (`JudgeMixin._push_leave`'s key of the turn's no): its remote and the ref
    there - a tag's, a deleted branch's or the branch it goes to -, however its line was spelt."""
    if push.get("tag"):
        ref = f"refs/tags/{push['tag']}"
    else:
        ref = f"refs/heads/{push.get('to') or push.get('branch') or ''}"
    return push.get("remote") or "origin", ref


class Asked(NamedTuple):
    """The push question's answer (`JudgeMixin._push_leave`), one of three: a yes (`leave`, with the
    digest of the user's words it was asked on), a no (`no`: why, in KOLONİ's words - refused), or
    no look (`not_looked`: why - an ordinary push of the branch goes on the Orchestrator's own
    reading). `model`: who answered ("" none)."""

    leave: push_ask.Leave | None = None
    no: str = ""
    not_looked: str = ""
    digest: str = ""
    model: str = ""
    held: bool = False  # (a no of KOLONİ's own, no answer of the judge's: `NOT_LOOKED_KIND`)


def _answered(answer: str, push: dict, words: list, used: set[str], model: str) -> Asked:
    """The push question's answer read (`JudgeMixin._push_leave`): a yes only from an answer strict
    as a whole (`push_ask.strict`: one JSON object, at most in one fence) - never a line of one
    with more around it, which may be data the judge quotes -, every check of the reader's on it
    (`push_ask.says`); a no in one not read whole is a no (`push_ask.said_no`); anything else: no
    look (`PUSH_UNREAD`)."""
    if push_ask.strict(answer) is None:
        if push_ask.said_no(answer):
            return Asked(no=push_ask.SAID_NO, model=model)
        return Asked(not_looked=PUSH_UNREAD, model=model)
    leave, why = push_ask.says(answer, push, words, used)
    return Asked(leave=leave, model=model) if leave is not None else Asked(no=why, model=model)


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
        """Whom the push question asks in `ctx`'s turn (`_push_leave`): whichever model is the
        judge (`judge_pick`: the user's Judge model, else the Fast tier's first - or the one asked
        in place of the chosen one, where that one is down). None where there is none. Else what
        asks it, looked at as it is called: the model as `ctx` asks it and how its provider runs
        (`_on`), or None - the turn over its token limit (the app's), or no room on its
        provider. No model is held back for not being measured (the owner, 19 Dec 2026)."""
        fast = judge_pick(
            session,
            would_run(session, find_role(session, LEAD), conversation),
            self.providers,
            judge_chosen(session),
        )
        if fast is None:
            return None
        provider = session.get_one(Provider, fast[0].provider_id)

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

    async def _push_leave(self: "AgentRunner", ctx: Ctx, push: dict) -> Asked:
        """`_push_look`, with what holds where the judge could not look: a no earlier in this turn
        stays a no for a push to the same place (`_place`) or of the work it would have sent - its
        commit, or one after it (`SAID_NO_BEFORE`: kept in the turn's start - a woken answer's is
        its chain head's; a new typed message starts afresh) -, and a force push, main, a tag, a
        delete or another remote is refused (`NOT_LOOKED_KIND`): only an ordinary push of the
        branch goes on the Orchestrator's own reading."""
        asked = await self._push_look(ctx, push)
        start = self._words_start(ctx)[0]
        kept = start if isinstance(start, dict) else {}
        said_no, sent_no = kept.setdefault("said_no", set()), kept.setdefault("sent_no", set())
        # (a delete sends no commit; a tag its own)
        sends = "" if push.get("delete") else push.get("sends") or push.get("tip") or ""
        if asked.no:
            said_no.add(_place(push))
            sent_no.update([sends] if sends else [])
        if not asked.not_looked:
            return asked
        why = asked.not_looked
        root = push.get("root") or ""
        again = _place(push) in said_no or (
            bool(root and sends)
            and any(
                [
                    await asyncio.to_thread(push_judge.descends, Path(root), one, sends)
                    for one in tuple(sent_no)
                ]
            )
        )
        if again:
            return Asked(no=SAID_NO_BEFORE.format(why=why), model=asked.model)
        if kinds := push_ask.classes(push):
            what = " and ".join(push_ask._what(push, one) for one in kinds)
            return Asked(
                no=NOT_LOOKED_KIND.format(why=why, what=what), model=asked.model, held=True
            )
        return asked

    async def _push_look(self: "AgentRunner", ctx: Ctx, push: dict) -> Asked:
        """A push's one key at Full auto (`RiskJudgeMixin._push_goes`; take_in's and the git tool's
        pull request, `_pr_judged`): the sentence of the user's own typed words in this chat that
        asks for this very push (`push`: what was looked at - its branch, remote, kind and commits;
        a pull request's `pr`, and where given its `commits`, `in_hand` and `github`), as the push
        question finds it (`push_ask.prompt`, one request of the judge's model, `_judge_said`) and
        KOLONİ reads its strict answer (`push_ask.says`: a whole sentence of their prose, in a turn
        that gives leave, not negated nor taken back, bound to this turn and the branch in hand or
        a standing word naming it, and for a force push, one to main, a delete, a tag or another
        remote the model's word that it asks for those kinds) - with the digest of their words it
        was asked on (the caller looks at them again after its last look at the repository:
        `_push_words_still`).
        A no (`Asked.no`): a turn that is not the user's own (`Run.by_user`: a To-do task's, a
        recipe's, the Scout's, a job's, one KOLONİ went on with), no message they typed that may
        ask, the model's no or a yes the reader does not take, an answer not read whole that says
        no, KOLONİ's own look at what is sent failing, their newest words longer than it reads
        whole (never cut: a "don't" may stand past the cut - they ask again in a short message).
        No look (`Asked.not_looked`): no judge model, the turn past its token limit or no room on
        its provider, no answer, or one that cannot be read - an ordinary push goes on the
        Orchestrator's own reading of the user's words (the owner, 19 Dec 2026; `_push_leave`).
        A pull request's own push is of the same ask as the push of its branch the same sentence
        asked for: no sentence is used up for it."""
        with self._factory() as session:
            if (turn := self._push_turn(session, ctx)) is None:
                return Asked(no=DAY_NOT_YOURS)
            conversation = session.get_one(Conversation, ctx.cid)
            project = project_of(session, conversation)
            if project is None:
                return Asked(no=NO_PROJECT)
            asks = self._judge_model(session, ctx, conversation, project)
            words, said, digest, short, standing = self._push_words(session, ctx, project, turn)
            if short:  # (their newest words alone past what it reads: never cut inside them)
                return Asked(no=DAY_TOO_LONG)
            if not any(one.leave for one in words):
                return Asked(no=PUSH_NO_SENTENCE)
            if asks is None:
                return Asked(not_looked=NO_JUDGE)
            if (picked := asks()) is None:
                return Asked(not_looked=DAY_NO_ROOM)
        start = self._word_start(turn) or {}
        try:
            described = await self._push_described(ctx, push, turn, start)
        except git.Refused as refused:  # (KOLONİ's own look: never read as sending nothing)
            return Asked(no=one_line(str(refused))[:600] or git.NO_ANSWER)
        asked = push_ask.prompt(described, said, standing)
        by: list[str | None] = []
        answer = await self._judge_said(ctx, *picked, asked, by)
        model = (by[0] if by else None) or picked[0].model_name or ""
        if answer is None:
            return Asked(not_looked=PUSH_NO_ANSWER, model=model)
        used: set[str] = set() if push.get("pr") else set(start.get("pushed_on") or ())
        return _answered(answer, described, words, used, model)._replace(digest=digest)

    async def _push_described(
        self: "AgentRunner", ctx: Ctx, push: dict, turn: str, start: dict
    ) -> dict:
        """The push as the question names it (`_push_leave`): `push` with whether a bare "push it"
        of this turn can mean its branch (`in_hand`: the branch the turn began on, or one made in
        it, at the commit it began on or one after it - never another branch's checked out
        meanwhile; in a woken answer only the branch its chain's head began on: one made since, by
        anyone, is no work in hand of that message - its sentence must name it), the subjects of
        the commits it sends (an agent's words, masked as its stored messages are) and the files
        under .github among them (`push_judge.sent_github`) - each read here only where `push`
        does not give it (a pull request's own). git.Refused where git does not say what it
        sends."""
        root, tip, branch = Path(push["root"]), push["tip"], push.get("branch") or ""
        head, woken = start.get("head") or "", turn != ctx.run_id
        own = (
            branch == start.get("branch")
            or not woken
            and branch not in start.get("names", [branch])
        )
        in_hand = push.get("in_hand")
        if in_hand is None:
            in_hand = (
                bool(head) and own and await asyncio.to_thread(push_judge.descends, root, head, tip)
            )
        # (a tag's commit, not HEAD's; a delete sends none)
        sends = "" if push.get("delete") else push.get("sends") or tip
        remote = push.get("remote") or "origin"
        commits = push.get("commits")
        if commits is None:
            subjects = (
                await asyncio.to_thread(push_judge.subjects_here, root, sends, remote)
                if sends
                else []
            )
            commits = [raw.hidden(one) for one in subjects]
        github = push.get("github")
        if github is None:
            github = (
                await asyncio.to_thread(push_judge.sent_github, root, sends, remote)
                if sends
                else []
            )
        return {
            **push,
            "commits": commits,
            "in_hand": in_hand,
            "woken": woken,
            "github": [raw.hidden(one) for one in github],
        }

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
    ) -> tuple[list[push_ask.Word], list[push_ask.Said], str, bool, list[str]]:
        """What the push question reads (`push_words`: what the user typed, the words a yes may
        rest on, and all their words in one timeline - what they typed, which may ask, and what
        can only take an ask back, what they pasted among them), one digest of it all with the
        preferences and rules a judge reads (`_words_read`) - looked at again after the last look
        at the repository (`_push_words_still`) -, whether their newest words alone were too long,
        and those preferences and rules, masked (`push_ask.STANDING`: they can only take back)."""
        texts, also, _leave = self._words_read(session, ctx, project)
        turn = turn or ctx.run_id
        words, said, short = push_words.read(session, ctx.cid, turn, turn != ctx.run_id)
        standing = [*texts["preferences"], *texts["rules"]]
        return words, said, push_words.digest(words, said, also), short, standing

    def _push_words_still(self: "AgentRunner", ctx: Ctx, digest: str) -> bool:
        """Whether what the push question read is still what it was (`_push_words`): a "don't"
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
        """The push question's request (`_push_leave`): what the judge's model answered `asked` (a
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
