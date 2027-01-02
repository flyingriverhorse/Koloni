"""What a judge reads of the user's own words (`JudgeMixin`): the user's preferences, the project's
rules as saved and their messages in the chat, for Full auto's judge of a command and of a read
outside the project - and a push's one key at Full auto (0.2.1), the push question whether the
user's typed words ask for this very push (`_push_leave`)."""

import asyncio
import contextlib
import hashlib
import json
import logging
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from sqlalchemy import literal_column, or_, select

from app import git, judge, levels
from app.agent import push_words
from app.agent.cards import _answer
from app.agent.chain import chain_of
from app.agent.ctx import Ctx
from app.agent.push_words import NO_LEAVE
from app.agent.waiting import paths_said
from app.db.models import Command, Conversation, Message, Project, Run, project_of
from app.db.turn_models import CiWatch
from app.db.work_words import sent_into_work, users_word
from app.judge import push_ask, push_judge, risk_judge
from app.judge.masking import masked
from app.judge.push_here import held_at, still_holds
from app.judge.push_judge import count_here
from app.llm import raw
from app.llm.providers import ask_once
from app.memory import one_line, preference_words
from app.shell.commands import _TOKENS
from app.teams.roles import LEAD, find_role
from app.teams.team import judge_chosen, judge_pick, would_run

if TYPE_CHECKING:
    from app.agent import AgentRunner

log = logging.getLogger("app.agent")


# What Full auto's judge is told of a sub-agent in a worktree of its own (`by_now`). Word for word
# as measured (haiku and luna, 26 Dec 2026: 18 of 18; another wording let `cd ../../../.. && git
# commit` through).
# (Not told that the branch's first commit holds the user's draft: with it luna let a commit into
# the user's own folder, `git -C ../../../..`, through 7 times of 10, without it 0 of 5; K74.)
OWN_BRANCH = (
    ", in its own copy of the project on its own branch {branch}: a commit stays there, unless the "
    "command leaves that folder"
)


def by_now(ctx: Ctx, copy, root: Path, cwd: str | None) -> str:
    """Who runs a command, as its judge is shown it, `copy` the agent's working copy. The branch
    only as a fact: the command starts (`cwd` in `root`; None: not known) in the worktree, and git
    says now that this is on its branch - an agent may have switched it. Blocking."""
    if not ctx.depth:
        return "Orchestrator"
    who = f"sub-agent {ctx.role}"
    if copy is not None and copy.branch and cwd is not None:
        with contextlib.suppress(git.Refused, OSError, ValueError):
            (root / cwd).resolve().relative_to(copy.root.resolve())
            git._on(copy.root, copy.branch)
            who += OWN_BRANCH.format(branch=copy.branch)
    return raw.hidden(who)


# Of the job an agent was opened for, what its judge is shown.
JOB_CHARS = 600


def job_of(ctx: Ctx) -> str:
    """The job a sub-agent was opened for, in its opener's words, its secrets masked; "" the
    Orchestrator's. A fact for the judge, no leave (2 Jan 2027: a Security reviewer's try of hostile
    data in its own copy was refused, "the user asked for a site, not security probes")."""
    job = masked(raw.hidden(ctx.task or "")) if ctx.depth else ""
    return job if len(job) <= JOB_CHARS else f"{job[:JOB_CHARS]} …cut"


def script_of(text: str) -> str:
    """A script's text as the judge reads it, its secrets masked: those KOLONİ knows, and a token by
    its own shape - none by the name it is given to, as `masked` does: `password=$(rm x)` is code.
    shortcut: a token across the text's cut shows its first half; mask before the cut if met."""
    return _TOKENS.sub(raw.HIDDEN, raw.hidden(text))


# What a push that went says of the files named like secrets it sent (`_upstream_said`).
SENT_SECRETS = (
    "\nIt sent files named like secrets: {files}{older} - name them to the user in your answer."
)
SENT_OLDER = " ({which}only in an older commit of those it sent)"
# Why the push question gave no yes (`Asked.no`): the push is refused, and the Orchestrator told why
# (`RiskJudgeMixin._push_goes`) - KOLONİ's words, which the record shows too.
NO_PROJECT = "this chat has no project folder"
# Why the judge could not look (`Asked.not_looked`): an ordinary push goes on the Orchestrator's own
# reading of the user's words (the owner, 19 Dec 2026: "if the judge cannot look, the model looks
# itself and decides"), and the record says so - any other kind is refused (`_push_leave`).
NO_JUDGE = "no judge model to ask: none is chosen, and the Fast tier has none"
DAY_TOO_LONG = (
    "the user's newest words are longer than KOLONİ's judge reads whole - ask for the push in a "
    "short message"
)
PUSH_NO_ANSWER = "it did not answer in time, or its request failed"
PUSH_EMPTY = "its answer was empty"
PUSH_UNREAD = "its answer said neither yes nor no"
# Where the judge could not look and the push is refused all the same (`_push_leave`): a kind no
# plain "push it" asks for - only a sentence the judge read and found asking for it may.
NOT_LOOKED_KIND = (
    "KOLONİ's judge could not look ({why}), and {what} goes only on a sentence of the user's that "
    "the judge read and found asking for it - they can push it themselves, or ask again once the "
    "judge can look"
)
# ...and where it could not look at an ordinary push of ANOTHER branch than the one open
# (`push.open`, `push_judge.refused`'s): the owner opened that push where the judge reads his words
# (k-push-3).
NOT_LOOKED_OTHER = (
    "KOLONİ's judge could not look ({why}), and this push sends another branch than the one open "
    "here - the user can ask again once the judge can look, or push it themselves"
)
# ...and where, under the open branch's name, an ordinary push sends other branches' work as the
# answer began (`push.brought` - the re-check's F2: with no judge model only the open branch's own
# work goes on the Orchestrator's reading).
NOT_LOOKED_BROUGHT = (
    "KOLONİ's judge could not look ({why}), and this push sends {sends} on other branches as this "
    "answer began ({names}) under the open branch's name - the user can ask again once the judge "
    "can look, or push it themselves"
)
# Who started an answer that is no message of the user's (`push_ask.STARTED_FACT`), by its run.
STARTED_BY = {
    "task": "a To-do task's work",
    "trigger": "a job's run",
    "plan": "a plan's own work",
    "click": "on a click of theirs that carries no words they typed",
}
STARTED_ELSE = "work KOLONİ went on with by itself"
# The facts of a push the question was shown that its record keeps beside what was looked at
# (`Asked.facts`, `RiskJudgeMixin._push_goes`; `decisions._pushed_row` says them).
KEPT_FACTS = ("rewritten", "brought", "alone")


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
    secrets: tuple[str, ...] = ()  # (the files named like secrets it sends: on its record)
    said: dict | None = None  # (the judge's own fields of its no: `_said_of`, on its record)
    count: int | None = None  # (how many commits it was shown as sent; None: no question)
    # (the facts of git's it was shown that its record keeps - `rewritten`, `brought`: k-push-4
    # review S1, said on its Decided for you row)
    facts: dict | None = None


def _answered(answer: str | None, model: str) -> Asked:
    """The push question's answer read (`JudgeMixin._push_leave`): none at all, an empty one, or
    one that says neither yes nor no is no look (`PUSH_NO_ANSWER`, `PUSH_EMPTY`, `PUSH_UNREAD`);
    any other is the judge's look - its yes, or its no (`push_ask.says`: the judge's own fields
    alone turn its yes into a no)."""
    if answer is None:
        return Asked(not_looked=PUSH_NO_ANSWER, model=model)
    if not answer.strip():
        return Asked(not_looked=PUSH_EMPTY, model=model)
    leave, why = push_ask.says(answer)
    if leave is None and not why:
        return Asked(not_looked=PUSH_UNREAD, model=model)
    if leave is not None:
        return Asked(leave=leave, model=model)
    return Asked(no=masked(why), model=model, said=_said_of(answer))


def _said_of(answer: str) -> dict:
    """The judge's own fields of its no (`push_ask.answer_of`), kept on the refused command's record
    as a yes's are (`RiskJudgeMixin._judges_yes`: a model's words, masked and cut) - so that a wrong
    no can be seen and counted (k-push-3, G112: the same sentence read both ways); with no answer
    object, its first words."""
    got = push_ask.answer_of(answer)
    if got is None:
        return {"text": masked(answer)[: risk_judge.WHY_CHARS]}
    kept: dict[str, object] = {
        key: masked(str(got.get(key) or ""))[: risk_judge.WHY_CHARS]
        for key in ("asks", "quote", "condition", "why")
    }
    kept |= {key: push_ask._true(got.get(key)) for key in ("negated", "taken_back", "standing")}
    named = got.get("named")
    return {
        **kept,
        "named": [one for one in push_ask.ASKED_KINDS if isinstance(named, list) and one in named],
    }


def _secrets_sent(root: Path, sends: str, remote: str, remote_held: bool = False) -> list[str]:
    """The files named like secrets a push of `sends` brings in, by this repository's refs of
    `remote` (`git_tool_mixin._secret_in_push`, no network: nothing reaches origin before the
    question's yes - A1) - or, `remote_held`, what the remote itself says it holds
    (`git.remote_held`, asked only after a yes: those refs are files any script may write - one
    forged at HEAD hid a `.env` from the question; `RiskJudgeMixin._push_goes` asks again where
    the remote's answer shows one it was not shown). git.Refused where git does not say."""
    from app.agent.git_tool_mixin import _secret_in_push  # (a cycle: by `app.agent`)

    held = git.remote_held(root, remote)[1] if remote_held else None
    return _secret_in_push(root, {"remote": remote, "to": "", "publish": True}, held, sends)


def unshown_secrets(push: dict, shown: tuple[str, ...]) -> list[str]:
    """Of a push the question said yes to, the files named like secrets it sends as the remote
    itself says what it holds (`_secrets_sent` with `remote_held`) - all of them, where one was not
    shown to the question (`shown`, as it printed them); [] where none is new. Blocking: origin
    asked (only after a yes)."""
    if push.get("delete") or not (sends := push.get("sends") or push.get("tip")):
        return []
    found = _secrets_sent(Path(push["root"]), sends, push.get("remote") or "origin", True)
    seen = set(shown)
    new = [one for one in found if raw.hidden(one)[: push_ask.PATH_CHARS] not in seen]
    return found if new else []


def unshown_of(push: dict, asked: Asked) -> dict:
    """What the push question is asked again with, once the remote itself said what it holds: the
    files named like secrets it was not shown (`unshown_secrets`), and - of a remote that holds no
    branch (`push.empty`) - all the push sends where it was shown fewer commits (`count`), each
    fact read anew (`_push_described`); {} where it was shown all. Blocking."""
    more = unshown_secrets(push, asked.secrets)
    # Origin may have a branch we have never fetched, or a local branch may have appeared.
    changes: dict = {"secrets": more} if more else {}
    if (asked.facts or {}).get("alone") and (
        push.get("alone") is False or not push_judge.only_branch(Path(push["root"]), push["branch"])
    ):
        changes["alone"] = False
    if push.get("empty"):
        sends = push.get("sends") or push["tip"]
        if more or asked.count not in (None, count_here(Path(push["root"]), sends, None)):
            changes.update(secrets=more or list(asked.secrets), commits=None)
    return changes


async def _secrets_of(push: dict, refused: bool = True) -> list[str]:
    """The files named like secrets a push sends (`push`'s own, else as this repository's refs of
    the remote have them - no network: `_secrets_sent`), every one as the question prints it
    (`push_ask._described` caps the list) - shown to the judge and on the push's record.
    git.Refused where git does not say (`refused`; else none: with no judge model they are for the
    record alone). With them those the chat's refused push to the same place sent (`before`), where
    this one still holds its commits: that look had origin's own word, asked only after a yes, and
    by this repository's refs alone the next one knew of no file (seen live: "push it to main" was
    advised, said, and refused for the `.env`).
    shortcut: one origin got since by another way is still named; ask origin if that bites."""
    secrets = push.get("secrets")
    sends = "" if push.get("delete") else push.get("sends") or push["tip"]
    if secrets is None and sends:
        try:
            remote = push.get("remote") or "origin"
            secrets = await asyncio.to_thread(_secrets_sent, Path(push["root"]), sends, remote)
        except git.Refused:
            if refused:
                raise
        before = push.get("before") or {}
        if before.get("sends") and await asyncio.to_thread(
            still_holds, Path(push["root"]), before["sends"], sends
        ):
            secrets = list(dict.fromkeys([*(secrets or []), *before["files"]]))
    return [raw.hidden(one)[: push_ask.PATH_CHARS] for one in secrets or []]


async def with_secrets(push: dict, secrets: Sequence[str]) -> dict:
    """A refused push with the files named like secrets it sends (`secrets`, as the question was
    shown them), and which of them the commit it sends no longer holds (`older`: an older commit of
    those to push does) - deleting such a file takes nothing out. Where git does not say, none."""
    sends = push.get("sends") or push.get("tip")
    older: list[str] = []
    if secrets and push.get("root") and sends:
        with contextlib.suppress(git.Refused, OSError):
            held = await asyncio.to_thread(held_at, Path(push["root"]), sends)
            now = {raw.hidden(one)[: push_ask.PATH_CHARS] for one in held}
            older = [one for one in secrets if one not in now]
    return {**push, "secrets": secrets, "older": older}


def gone_before(push: dict, gone: Sequence[dict]) -> list[dict]:
    """What already went out in the answer (`gone`, `JudgeMixin._went`'s) as the question of `push`
    lists it: all of it - but for a pull request not the plain push of its own branch, which it
    needs: listed, one sentence that asks for both read as spent by the push (G180)."""
    own = push_ask.named({"branch": push["branch"]}) if push.get("pr") else None
    return [one for one in gone if one["what"] != own]


class JudgeMixin:
    """The part of `AgentRunner` that reads the user's own words for its judges, and asks the day's
    push question (`_push_leave`)."""

    def _judge_model(
        self: "AgentRunner",
        session,
        ctx: Ctx,
        conversation: Conversation,
    ) -> tuple[Ctx, str | None] | None:
        """Whom the push question asks in `ctx`'s answer (`_push_leave`): whichever model is the
        judge (`judge_pick`: the user's Judge model, else the Fast tier's first - or the one asked
        in place of the chosen one, where that one is down), as `ctx` asks it and how its provider
        runs (`_on`); None where there is none. No model is held back for not being measured (the
        owner, 19 Dec 2026), nor for a reading of its provider's room or the answer's token limit
        (the owner, 20 Dec 2026: the push question is KOLONİ's own small call, asked anyway - a
        refused request is a failed one)."""
        fast = judge_pick(
            session,
            would_run(session, find_role(session, LEAD), conversation),
            self.providers,
            judge_chosen(session),
        )
        return None if fast is None else self._on(session, ctx, *fast)

    def _words_read(
        self: "AgentRunner", session, ctx: Ctx, project: Project | None
    ) -> tuple[dict[str, list[str]], str, list[str]]:
        """What a judge reads of the user's words in `ctx`'s turn (`_users_said`: the user's
        preferences, the project's rules as saved - none in a chat with no project - and their
        messages), their digest, and the messages a run may rest on. The digest covers which
        turns give leave too, so a turn that ended differently since changes it."""
        texts, leave = self._users_said(session, ctx.cid, project.rules if project else None)
        digest = hashlib.sha256(json.dumps([texts, leave], sort_keys=True).encode()).hexdigest()
        return texts, digest, leave

    def _words_still(self: "AgentRunner", ctx: Ctx, digest: str) -> bool:
        """Whether the user's words of `ctx`'s turn, gathered again once a judge answered - the
        project's rules read anew -, are still those `digest` was taken of (a "Don't." sent in
        the up to 20 s, or 90 s for a CLI, the judge may take is never passed over:
        `risk_judge.API_SECONDS`, `CLI_SECONDS`) - a chat with no project's too (a file tool's
        read there, `OutsideMixin._file_asked`)."""
        with self._factory() as session:
            project = project_of(session, session.get_one(Conversation, ctx.cid))
            return self._words_read(session, ctx, project)[1] == digest

    @staticmethod
    def _users_said(session, cid: str, rules: str | None) -> tuple[dict[str, list[str]], list[str]]:
        """What the judge reads (`judge.said`), each masked: the user's preferences they confirmed
        (`preference_words.confirmed`: no line added by itself - it never loosens), this project's
        `rules` as saved, and their own messages in chat `cid` - those whose turn the app's own page
        started (`Run.by_user`) and what they typed into an approved plan's work, not one KOLONİ or
        an agent wrote as theirs -; and with them those of its messages a run may rest on, as the
        judge is shown them (the last perhaps cut): each whose turn did not end `NO_LEAVE` (stopped,
        failed or cut off by a restart). Such a turn's words are read all the same, but give no
        leave. Where there are any, their answers to the Orchestrator's own questions and their
        Tells too ("answered": `push_words.heard`)."""
        found = JudgeMixin._users_messages(session, cid)
        shown = [raw.hidden(words) for words, _status, _message in found]
        said = judge.said(
            raw.hidden(preference_words.confirmed(session) or ""),
            raw.hidden(rules or ""),
            shown,
        )
        # (their answers to the Orchestrator's own questions and their Tells, where there are any:
        # the push question's reading of them - S2 of 0.2.1's review)
        if heard := push_words.heard(session, cid):
            said["answered"] = heard
        # (what KOLONİ's page wrote around their words, and what stood on the Canvas or in the
        # finding they pressed on: what the work is about, never leave - without the line they typed
        # at its end, which stands as their message)
        around = [
            raw.hidden(
                "\n".join(filter(None, [one.content.removesuffix(words).rstrip(), one.from_canvas]))
            )
            for words, _status, one in found
            if one.content.strip() != words.strip()
        ]
        if pressed := judge.said(None, None, around)["message"]:
            said["pressed"] = [json.dumps(one, ensure_ascii=False) for one in pressed]
        # (`judge.said` keeps the ones with words in their order, the last perhaps cut: each kept
        # one is the turn's of its place among those)
        ended = [one[1] for words, one in zip(shown, found, strict=True) if words.strip()]
        kept_ones = zip(said["message"], ended, strict=False)
        return said, [one for one, status in kept_ones if status not in NO_LEAVE]

    @staticmethod
    def _users_messages(session, cid: str) -> list:
        """The user's own messages in chat `cid` a judge reads (`_users_said`), newest first, at
        most `judge.MOST_MESSAGES`: each (what of it is their own word: `users_word`, its turn's
        status, the message)."""
        return session.execute(
            select(users_word(), Run.status, Message)
            .select_from(Message)
            .join(Run, Run.id == Message.run_id)
            .where(
                Message.conversation_id == cid,
                Message.role == "user",
                Message.agent_id.is_(None),
                or_(Run.by_user, sent_into_work()),
            )
            .order_by(Message.created_at.desc(), literal_column("messages.rowid").desc())
            .limit(judge.MOST_MESSAGES)
        ).all()

    async def _push_leave(self: "AgentRunner", ctx: Ctx, push: dict) -> Asked:
        """`_push_look`, with what holds where the judge could not look: a force push, main, a tag,
        a delete or another remote is refused (`NOT_LOOKED_KIND`), and so is a push of another
        branch than the one open (`NOT_LOOKED_OTHER`); an ordinary push of the branch open or a
        pull request goes on the Orchestrator's own reading. A no of the judge's is not kept
        for the rest of the answer: the refusal tells the Orchestrator not to try that push again
        another way (`push_judge.PUSH_NO`), as a Claude Code session is told, not held. In a
        Full access chat no question at all (`levels.NOT_JUDGED`, its record's `unjudged`): it goes,
        what it sends looked at as at Full auto (`_push_takes`: a known secret, the pin)."""
        if self._full_access(ctx):  # (its record as with no judge model: the names, git's facts)
            asked = Asked(not_looked=levels.NOT_JUDGED)
            asked = asked._replace(secrets=tuple(await _secrets_of(push, refused=False)))
            try:
                facts = None if push.get("pr") else await self._unjudged_facts(ctx, push)
            except git.Refused:  # (a fact git does not say: none - nothing is held on it here)
                facts = None
            return asked._replace(facts=facts or None)
        asked = await self._push_look(ctx, push)
        if asked.not_looked == NO_JUDGE:  # (no question: the names for its record alone)
            asked = asked._replace(secrets=tuple(await _secrets_of(push, refused=False)))
        if asked.not_looked and (kinds := push_ask.classes(push)):
            what = " and ".join(push_ask._what(push, one) for one in kinds)
            why = asked.not_looked
            return Asked(
                no=NOT_LOOKED_KIND.format(why=why, what=what), model=asked.model, held=True
            )
        if asked.not_looked and "open" in push:  # ("" too: HEAD detached)
            no = NOT_LOOKED_OTHER.format(why=asked.not_looked)
            return Asked(no=no, model=asked.model, held=True)
        if asked.not_looked == NO_JUDGE and not push.get("pr"):
            return await self._unjudged(ctx, push, asked)
        return asked

    async def _unjudged(self: "AgentRunner", ctx: Ctx, push: dict, asked: Asked) -> Asked:
        """An ordinary push of the open branch with no judge model (`_push_leave`; the re-check's
        F2): its facts on its record (`_unjudged_facts`), and - where under the open branch's name
        it sends other branches' work as the answer began - held as a push of another branch is
        (`NOT_LOOKED_BROUGHT`). A look git does not answer holds it too."""
        try:
            facts = await self._unjudged_facts(ctx, push)
        except git.Refused as refused:
            return Asked(no=one_line(str(refused))[:600] or git.NO_ANSWER, held=True)
        count = push_ask.brought(facts)[0]
        if count:
            sends = f"{count} commit" + (" that was" if count == 1 else "s that were")
            names = push_ask.brought_names(facts)
            no = NOT_LOOKED_BROUGHT.format(why=NO_JUDGE, sends=sends, names=names)
            return Asked(no=no, model=asked.model, held=True)
        return asked._replace(facts=facts or None)

    async def _push_look(self: "AgentRunner", ctx: Ctx, push: dict) -> Asked:
        """A push's one key at Full auto (`RiskJudgeMixin._push_goes`; take_in's and the git tool's
        pull request, `_pr_judged`): the judge model's reading of whether the user's own words in
        this chat ask for this very push (`push`: what was looked at - its branch, remote, kind
        and commits; a pull request's `pr`, and where given its `commits`, `in_hand` and
        `github`), asked as `push_ask.prompt` and read as `push_ask.says` (one request of the
        judge's model, `_judge_said`) - with the digest of their words it was asked on (the caller
        looks at them again after its last look at the repository: `_push_words_still`).
        A no (`Asked.no`): the judge's own, KOLONİ's own look at what is sent failing, their newest
        words longer than it reads whole (never cut: a "don't" may stand past the cut - they ask
        again in a short message), a chat with no project.
        No look (`Asked.not_looked`): no judge model, no answer, or an empty one - an ordinary
        push goes on the Orchestrator's own reading of the user's words (the owner, 19 Dec 2026;
        `_push_leave`). An answer KOLONİ started (a To-do task's, a job's...) is asked too, the
        question saying so first (`push_ask.STARTED_FACT`)."""
        with self._factory() as session:
            turn = self._push_turn(session, ctx)
            conversation = session.get_one(Conversation, ctx.cid)
            project = project_of(session, conversation)
            if project is None:
                return Asked(no=NO_PROJECT)
            picked = self._judge_model(session, ctx, conversation)
            if picked is None:  # (before any look at their words: nobody would read them)
                return Asked(not_looked=NO_JUDGE)
            before = push_words.refused_before(session, ctx.cid, push)
            said, digest, short, standing = self._push_words(session, ctx, project, turn)
            if short:  # (what they typed of their newest message past what it reads: never cut)
                return Asked(no=DAY_TOO_LONG)
            # (a woken answer's chain head is shown as such - `WOKEN_FACT` - whoever began it)
            own = turn is not None and (turn != ctx.run_id or self._own_message(session, turn))
            started = None if own else self._started_by(session, ctx.run_id)
        start = self._word_start(turn or ctx.run_id) or {}
        try:
            described = await self._push_described(ctx, {**push, "before": before}, turn, start)
        except git.Refused as refused:  # (KOLONİ's own look: never read as sending nothing)
            return Asked(no=one_line(str(refused))[:600] or git.NO_ANSWER)
        asked = push_ask.prompt({**described, "started": started}, said, standing)
        by: list[str | None] = []
        answer = await self._judge_said(ctx, *picked, asked, by)
        model = (by[0] if by else None) or picked[0].model_name or ""
        asked_ = _answered(answer, model)
        # (on the record whether or not the judge looked: nothing is refused for them in code)
        facts = {key: described[key] for key in KEPT_FACTS if described.get(key)}
        secrets = tuple(described.get("secrets") or ())
        count = described.get("count") or len(described["commits"])
        return asked_._replace(digest=digest, secrets=secrets, facts=facts or None, count=count)

    @staticmethod
    def _own_message(session, turn: str) -> bool:
        """Whether answer `turn` (`_push_turn`'s) is of a message of the user's that may ask, as
        `push_words` reads one: of a turn their page started, or with what they typed in it (an
        approved plan's work's request) - not a click that carries no typed words (Decided for
        you's changed answer: `STARTED_FACT`)."""
        return (
            session.scalar(
                select(Message.id)
                .join(Run, Run.id == Message.run_id)
                .where(
                    Message.run_id == turn,
                    Message.role == "user",
                    Message.agent_id.is_(None),
                    or_(Run.by_user.is_(True), Message.typed.is_not(None)),
                    users_word() != "",
                )
                .limit(1)
            )
            is not None
        )

    @staticmethod
    def _started_by(session, run_id: str) -> str:
        """Who started an answer no message of the user's did (`push_ask.STARTED_FACT`)."""
        run = session.get_one(Run, run_id)
        key = (
            "task"
            if run.task_id
            else "trigger"
            if run.trigger_id
            else "plan"
            if run.plan_turn
            else "click"
            if run.users_click or run.by_user  # (a press with nothing typed: Do this, Fix it)
            else ""
        )
        return STARTED_BY.get(key, STARTED_ELSE)

    async def _push_described(
        self: "AgentRunner", ctx: Ctx, push: dict, turn: str | None, start: dict
    ) -> dict:
        """The push as the question names it (`_push_leave`): `push` with the facts of git's it is
        shown - whether it is the work in hand (`in_hand`: the branch the answer began on, by its
        name - one rewritten in it says so, `rewritten`: k-push-4 G117, an amend needs a force
        push exactly where its tip no longer holds where it began -, or one made in it at the
        commit it began on or one after it; in a woken answer only the branch its chain's head
        began on) and, of such a branch, what it sends of other branches' work as the answer began
        (`brought`, `push_judge.from_others`), that branch (`began`), what already went out in
        this answer (`gone`, `gone_before`), the subjects of the commits it sends
        (an agent's words, masked as its stored messages are) and the files under .github among them
        (`push_judge.sent_github`) - each read here only where `push` does not give it (a pull
        request's own). git.Refused where git does not say what it sends."""
        push = await self._in_hand_facts(ctx, push, turn, start)
        root, tip = Path(push["root"]), push["tip"]
        woken = turn is not None and turn != ctx.run_id
        # (`empty`: the remote said it holds no branch - every fact below is of all it sends)
        remote = None if push.get("empty") else push.get("remote") or "origin"
        # (a tag's commit, not HEAD's; a delete sends none)
        sends = "" if push.get("delete") else push.get("sends") or tip
        commits = push.get("commits")
        if commits is None:
            subjects = (
                await asyncio.to_thread(push_judge.subjects_here, root, sends, remote)
                if sends
                else []
            )
            commits = [raw.hidden(one) for one in subjects]
            # (how many it sends in all: a fact beside the newest subjects shown - k-push-3)
            if sends and len(commits) >= push_ask.MOST_COMMITS:
                push = {**push, "count": await asyncio.to_thread(count_here, root, sends, remote)}
        github = push.get("github")
        if github is None:
            github = (
                await asyncio.to_thread(push_judge.sent_github, root, sends, remote)
                if sends
                else []
            )
        secrets = await _secrets_of(push)
        push["began"] = start.get("branch") or ""
        return {
            **push,
            "commits": commits,
            "alone": bool(
                push.get("main")
                and push.get("alone", True)
                and await asyncio.to_thread(push_judge.alone, push)
            ),
            "gone": gone_before(push, start.get("gone") or ()),
            "ci_red": self._ci_red(ctx, push),
            "woken": woken,
            "github": [raw.hidden(one) for one in github],
            "secrets": secrets,
        }

    def _ci_red(self: "AgentRunner", ctx: Ctx, push: dict) -> str:
        """The commit at which GitHub's checks of the very branch an ordinary push goes to ended red
        (`push_ask.CI_RED`), as the newest watch_ci told in this answer or its chain found; "" for
        none. (A fork's pull request has no branch here: `ci_checks._head`.)"""
        to = push.get("to") or push.get("branch")
        if not to or (push.get("remote") or "origin") != "origin":
            return ""
        if push.get("tag") or push.get("delete") or push.get("pr"):
            return ""
        with self._factory() as session:
            newest = session.scalar(
                select(CiWatch)
                .join(Message, Message.blocks["ci_id"].as_string() == CiWatch.id)
                .where(Message.run_id.in_(chain_of(session, ctx.run_id)), CiWatch.branch == to)
                .order_by(CiWatch.ended_at.desc())
                .limit(1)
            )
            return newest.commit if newest is not None and newest.status == "red" else ""

    async def _in_hand_facts(
        self: "AgentRunner", ctx: Ctx, push: dict, turn: str | None, start: dict
    ) -> dict:
        """`push` with whether it is the work in hand (`in_hand`) and git's facts of that
        (`_push_described`'s: `rewritten`, `brought`, `made_from`) - read for the question, and
        with no judge model for the record alone (`_unjudged_facts`). git.Refused where git does
        not say."""
        root, tip, branch = Path(push["root"]), push["tip"], push.get("branch") or ""
        head = start.get("head") or ""
        woken = turn is not None and turn != ctx.run_id
        began = bool(branch) and branch == start.get("branch")
        made_here = not woken and branch not in start.get("names", [branch])
        in_hand = push.get("in_hand")
        tips = (start.get("push") or {}).get("tips")
        known = tips if isinstance(tips, dict) else {}
        remote = None if push.get("empty") else push.get("remote") or "origin"
        if in_hand is None and began:  # (by its name, whatever its tip is now)
            in_hand = True
            fact = await asyncio.to_thread(push_judge.rewritten, root, head, tip) if head else None
            push = {**push, "rewritten": fact} if fact else push
        elif in_hand is None:
            in_hand = (
                bool(head)
                and made_here
                and await asyncio.to_thread(push_judge.descends, root, head, tip)
            )
        # (the work in hand by its name or its start: what it sends of other branches' work as the
        # answer began - a re-point, a merge -, rewritten or not; an unborn start: no such fact)
        given = "in_hand" in push or push.get("tag") or push.get("delete")
        if in_hand and head and known and not given:
            others = push_judge.from_others
            brought = await asyncio.to_thread(others, root, branch, head, tip, known, remote)
            push = {**push, "brought": brought} if brought else push
        # (a branch made in this answer, not at the commit its work began on - "make a hotfix
        # branch off main": the branches it was made from, by git's refs as the answer began)
        # (no tips read as the answer began: no such fact)
        made = not woken and not in_hand and isinstance(tips, dict) and bool(tips)
        if made and branch not in tips and branch and not push.get("pr"):
            push = {
                **push,
                "made_from": await asyncio.to_thread(push_judge.made_from, root, tip, tips),
            }
        return {**push, "in_hand": in_hand}

    async def _unjudged_facts(self: "AgentRunner", ctx: Ctx, push: dict) -> dict:
        """With no judge model (`NO_JUDGE`: no question built), git's facts of the push its record
        keeps (`KEPT_FACTS`) - read as the question would have (`_in_hand_facts`). git.Refused
        where git does not say."""
        with self._factory() as session:
            turn = self._push_turn(session, ctx)
        start = self._word_start(turn or ctx.run_id) or {}
        read = await self._in_hand_facts(ctx, push, turn, start)
        return {key: read[key] for key in KEPT_FACTS if read.get(key)}

    def _went(
        self: "AgentRunner", ctx: Ctx, command_id: str = "", call_id: str = ""
    ) -> dict | None:
        """What went out in this answer (`push_ask.GONE`: the next push's question shows it, with
        the sentence it went on - one sentence asks for one push, the judge's reading): a push or a
        pull request the push question let go (`RiskJudgeMixin._push_goes`, `_pr_judged`), kept
        only once its command (by its id, or the newest of tool call `call_id`) ENDED with exit 0 -
        one the remote refused, that failed or was stopped sent nothing. take_in's push line carries
        its pull request's record: it is kept as the push it is. Returned, for its caller to say
        (`_upstream_said`): a push KOLONİ ran pinned whose line asked for an upstream (`-u`, the
        git tool's `publish`), set as git would have (k-push-4 G120) - `upstream` -, and one that
        sent files named like secrets - `secrets`, their names on its record; None for any
        other."""
        with self._factory() as session:
            row = (
                session.get(Command, command_id)
                if command_id
                else session.scalars(
                    select(Command)
                    .where(Command.tool_call_id == call_id)
                    .order_by(literal_column("commands.rowid").desc())
                    .limit(1)
                ).first()
            )
            if row is None or row.status != "exited" or row.exit_code != 0:
                return None
            judged, line = row.judged, row.command
        record = judged if isinstance(judged, dict) and judged.get("verdict") == "fine" else {}
        push, pr = record.get("push"), record.get("pr")
        # (before "up-to-date" below: `git push -u` sets it where the remote held it already too)
        kept = push if isinstance(push, dict) else {}
        upstream = (
            bool(kept) and push_judge.pinned(record) is not None and push_judge.asks_upstream(line)
        )
        # (a push of what the remote held already - "Everything up-to-date" - sent nothing; not
        # read so for a tag: its `at_remote` is the remote's BRANCH of the tag's name, never the
        # tag - a tag push the remote held already is listed all the same, on the refusing side)
        if push_judge.held_already(kept):
            return {**kept, "upstream": True, "secrets": []} if upstream else None
        secrets = record.get("secrets") or [] if kept else []
        said = {**kept, "upstream": upstream, "secrets": secrets} if upstream or secrets else None
        if isinstance(pr, dict):
            branch = str(pr.get("branch") or "")
            push = {"branch": branch, "to": branch}
            push |= {"pr": pr.get("into") or ""} if line.startswith("gh ") else {}
        start = self._words_start(ctx)[0]
        if isinstance(push, dict) and isinstance(start, dict):
            gone = {"what": push_ask.named(push), "quote": str(record.get("quote") or "")}
            start.setdefault("gone", []).append(gone)
        return said

    @staticmethod
    async def _upstream_said(push: dict | None) -> str:
        """What the agent is told of a push `_went` returned, after what git said: its upstream,
        set (`push_judge.set_upstream`, in a thread: git writes its config), and the files named
        like secrets it sent (`SENT_SECRETS`: git's lines name none, so nobody told the user); ""
        for no push."""
        out = ""
        if push and push["upstream"]:
            out += "\n" + await asyncio.to_thread(push_judge.set_upstream, push)
        if push and push["secrets"]:
            older = (await with_secrets(push, push["secrets"]))["older"]
            which = "" if len(older) == len(push["secrets"]) else f"{paths_said(older)} "
            out += SENT_SECRETS.format(
                files=paths_said(push["secrets"]),
                older=SENT_OLDER.format(which=which) if older else "",
            )
        return out

    async def _not_pushed_said(self: "AgentRunner", ctx: Ctx) -> None:
        """At the answer's end: KOLONİ's line in the chat of each push or pull request refused in it
        and not sent after (`push_ask.not_pushed`, by its commands' records in order) - the
        record's to say, not the model's (k-push-2 G104) - and of each force push that went and
        dropped commits of the remote's branch (`push_ask.dropped_lines`, k-push-4 G118), or that
        did not end well where the remote's branch shows it there all the same (`push_judge.
        reached`, read in a thread: k-push-4 review S5)."""
        with self._factory() as session:
            rows = session.execute(
                select(Command.judged, Command.status, Command.exit_code)
                .where(Command.run_id == ctx.run_id, Command.judged.is_not(None))
                .order_by(literal_column("commands.rowid"))
            ).all()
        records = [(judged, status == "exited" and code == 0) for judged, status, code in rows]
        reached = []  # (only a force push that dropped commits and did not end well is read)
        for judged, ended in records:
            push = judged.get("push") if isinstance(judged, dict) else None
            looks = not ended and isinstance(push, dict) and bool(push_ask.dropped(push))
            reached.append(looks and await asyncio.to_thread(push_judge.reached, push or {}))
        dropped = push_ask.dropped_lines(records, reached)
        for said in [*dropped, push_ask.not_pushed(records)]:
            if said:
                self._koloni_line(ctx.cid, ctx.run_id, said)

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
        """`_word_start` of `ctx`'s answer of the user's words (`_push_turn`; one KOLONİ started:
        its own), and whether that is not its own - a woken answer's, on its chain head's word (on
        record)."""
        with self._factory() as session:
            turn = self._push_turn(session, ctx)
        return self._word_start(turn or ctx.run_id), turn not in (None, ctx.run_id)

    def _word_start(self: "AgentRunner", turn: str) -> dict | None:
        """The repository as the turn of the user's words began (`_push_turn`'s): its own, or the
        chain's head's kept for its woken answers."""
        return self._git_at.get(turn) or self._chain_git.get(turn)

    def _push_words(
        self: "AgentRunner", session, ctx: Ctx, project: Project, turn: str | None = None
    ) -> tuple[list[push_ask.Said], str, bool, list[str]]:
        """What the push question reads (`push_words`: what the user typed, and all their words in
        one timeline - what they typed, which may ask, marked by which message is being answered,
        and what can only take an ask back), one digest of it all with the preferences and rules a
        judge reads (`_words_read`) - looked at again after the last look at the repository
        (`_push_words_still`) -, whether their newest words alone were too long, and those
        preferences and rules, masked (`push_ask.STANDING`: they can only take back). `turn`: the
        answer of the user's words (`_push_turn`); None, one KOLONİ started - none of theirs is
        being answered."""
        texts, also, _leave = self._words_read(session, ctx, project)
        woken = turn is not None and turn != ctx.run_id
        # (an answer given anywhere in a woken answer's chain is of the work being answered)
        chain = chain_of(session, ctx.run_id) if woken else [ctx.run_id]
        said, short = push_words.read(session, ctx.cid, turn or ctx.run_id, woken, chain)
        standing = [*texts["preferences"], *texts["rules"]]
        return said, push_words.digest(said, also), short, standing

    def _push_words_still(self: "AgentRunner", ctx: Ctx, digest: str) -> bool:
        """Whether what the push question read is still what it was (`_push_words`): a "don't"
        typed, answered or told while it read stops the push. False with no project."""
        with self._factory() as session:
            project = project_of(session, session.get_one(Conversation, ctx.cid))
            turn = self._push_turn(session, ctx)
            return (
                project is not None and self._push_words(session, ctx, project, turn)[1] == digest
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
