"""watch_ci: KOLONİ watches GitHub's checks in the background and wakes the Orchestrator when they
end (0.2.2) - `CiWatchMixin`.

The tool answers at once; a task a watch reads the checks (`ci_checks.watched`), its row
(`CiWatch`) says where it stands, and a restart goes on with those still watching
(`watch_ci_again`). Its end is a note of KOLONİ's left for the Orchestrator that asked, as an
agent's report is: an answer at work reads it, else it wakes one (`LivingMixin._wake`, with its
bounds). Nothing here writes or sends anything."""

import asyncio
import contextlib
import logging
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import exists, select
from sqlalchemy.orm import aliased

from app import git
from app.agent.chain import chain_of
from app.agent.ctx import Ctx
from app.agent.living_mixin import KOLONIS_END, _waiting
from app.agent.story_branch_mixin import _secret_given
from app.checked import ci_checks
from app.db.models import Message, Project, Run, now
from app.db.turn_models import CiWatch
from app.judge import injection
from app.shapes.serialize import ci_watch_out, message_out
from app.shell.commands import OutputMask
from app.toolbox.tools import ToolError
from app.toolbox.tools_at_work import WATCHING

if TYPE_CHECKING:
    from app.agent import AgentRunner

log = logging.getLogger("app.agent")
MOST_WATCHES = 5  # at once, a chat
CI_NOT_HERE = (
    "watch_ci is the Orchestrator's in an answer to the user's message, or one that woke for it, "
    "where gh is installed and the project's origin is on GitHub"
)
TOO_MANY = "KOLONİ watches {n} already in this chat, the most at once: {what}"
# Before the result, in the note the Orchestrator reads.
ENDED = "KOLONİ, of your watch_ci: "
TOLD_ALREADY = (
    "Not watched again: this is what you were told of the same commit, and nothing of it has "
    "changed on GitHub since. A new push, or its checks run again there, can be watched."
)
STILL_UNREAD = (
    "Not watched again: GitHub's checks of it still cannot be read. What you were told of it, for "
    "the user to look at:"
)
OVER_TRIES = 20  # (ten minutes: a database that is busy that long is not coming back)
OWN_FAULT = "KOLONİ could not go on watching (an error of its own)."


class CiWatchMixin:
    """`AgentRunner`'s part for the checks it watches."""

    def _ci_watch_init(self: "AgentRunner") -> None:
        """`_lead_tools_init`'s part."""
        self._ci_watches: dict[str, asyncio.Task] = {}  # (a row's id -> the task that reads it)
        self._ci_since = now()  # (KOLONİ's start: a secret given before it is known no more)

    def _watch_ci_offered(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether watch_ci is this agent's: the Orchestrator's git tool is (`_lead_offered`), in a
        turn whose end a note may wake an answer after (`_users_chain`: not a To-do task's; not an
        agy that only reads: `_lead_wakes`), in the project itself (not a copy: `IN_A_COPY`), where
        gh is installed and the project's origin is on GitHub (`_git_start`) - the same all through
        the turn."""
        return (
            not getattr(ctx.model, "reads", False)
            and self._users_chain(ctx.run_id)
            and self._works_in(ctx) is None
            and bool(self._on_github.get(ctx.run_id))
        )

    async def _watch_ci(self: "AgentRunner", ctx: Ctx, args: dict) -> str:
        """The watch_ci tool: what is asked for looked up on GitHub (`ci_checks.target`: of the
        model only an int, or a branch's name `name_why` passes, reaches gh) and watched from now
        on, in place of an earlier watch of the same - but one of the same commit goes on, where
        this answer's chain asked for it or the branch's commit here is not pushed (the answer
        says so then: `ci_checks.UNPUSHED`). Where its chain was told how the same commit's
        checks ended and nothing of them changed since, that is the answer (`_told_already`): a
        watch and the answer it wakes never go round with no push. A pull request that conflicts
        with its base and has no check is said at once (`ci_checks.blocked`), in place of a watch of
        it. Refused, with why, where it is not offered or gh, GitHub, the pull request or the branch
        is not there."""
        if not self._watch_ci_offered(ctx):
            raise ToolError(CI_NOT_HERE)
        number, branch = _named(args)
        try:
            target = await ci_checks.target(Path(ctx.root or "."), number, branch)
            if known := self._told_already(ctx, target):
                try:
                    if known[0] == await ci_checks.mark_now(Path(ctx.root or "."), target):
                        return f"{TOLD_ALREADY}{target.ahead}\n{known[1]}"
                except git.Refused:
                    if known[0] != ci_checks.UNREAD:
                        raise
                    return f"{STILL_UNREAD}{target.ahead}\n{known[1]}"
            blocked = await ci_checks.blocked(Path(ctx.root or "."), target)
        except git.Refused as refused:
            raise ToolError(str(refused)) from None
        with self._factory() as session:
            project = self._project(session, ctx.cid)
            if project is None:  # (no folder: never offered)
                raise ToolError(CI_NOT_HERE)
            watched = session.scalars(
                select(CiWatch).where(
                    CiWatch.conversation_id == ctx.cid, CiWatch.status == "watching"
                )
            ).all()
            same = [one.id for one in watched if _same(one, target)]
            if blocked:
                self.end_watches(CiWatch.id.in_(same), status="replaced")
                return blocked + target.ahead
            chain = chain_of(session, ctx.run_id)
            if any(_goes_on(one, target, chain) for one in watched):
                return _watching(target)
            others = [one.what for one in watched if one.id not in same]
            if len(others) >= MOST_WATCHES:
                raise ToolError(TOO_MANY.format(n=len(others), what=", ".join(others)))
            watch = CiWatch(
                conversation_id=ctx.cid,
                run_id=ctx.run_id,
                agent_id=ctx.agent_id,
                project_id=project.id,
                repo=target.repo,
                pull_request=target.number,
                branch=target.branch,
                commit=target.commit,
            )
            session.add(watch)
            session.commit()
            watch_id, payload = watch.id, ci_watch_out(watch)
            self._keep_start(session, ctx.run_id)  # (a push of the answer it wakes rests on it)
        self.end_watches(CiWatch.id.in_(same), status="replaced")
        # (first: were the page not told, the watch still goes on)
        self._watch_on(watch_id)
        self.bus.emit(ctx.cid, ctx.run_id, "ci_watch.updated", payload)
        return _watching(target)

    def _told_already(
        self: "AgentRunner", ctx: Ctx, target: ci_checks.Target
    ) -> tuple[str, str] | None:
        """The newest result of the same commit's checks left in this answer's chain: what it was
        of (`ci_checks.marked`, or UNREAD) and what it said. None: none."""
        with self._factory() as session:
            note = session.scalar(
                select(Message)
                .where(
                    Message.run_id.in_(chain_of(session, ctx.run_id)),
                    Message.role == "agent",
                    Message.blocks["ci_of"].as_string() == _of(target),
                )
                .order_by(Message.created_at.desc())
                .limit(1)
            )
            mark = note and (note.blocks or {}).get("ci_mark")
            return (mark, note.content.removeprefix(ENDED)) if note and mark else None

    def watch_ci_again(self: "AgentRunner") -> None:
        """At KOLONİ's start: every watch its last end cut off goes on, and a result left just
        before it, which nobody read, wakes its chat (`_wake`) - not one that waits for the user's
        next message since they stopped the answer it came to (`leave_held`)."""
        stopped = aliased(Run)
        with self._factory() as session:
            for one in session.scalars(select(CiWatch.id).where(CiWatch.status == "watching")):
                self._watch_on(one)
            left = session.execute(
                _waiting(select(Message.conversation_id, Message.run_id))
                .where(
                    KOLONIS_END,
                    ~exists().where(
                        stopped.conversation_id == Message.conversation_id,
                        stopped.status == "cancelled",
                        stopped.ended_at >= Message.created_at,
                    ),
                )
                .distinct()
            ).all()
        for cid, run_id in left:
            try:
                self._wake(cid, run_id)
            except Exception:  # (never KOLONİ's start: the chat's next answer reads it)
                log.warning("chat %s: a result left before the start woke none", cid, exc_info=True)

    def end_watches(self: "AgentRunner", *where, status: str = "stopped") -> int:
        """The watches `where` picks (none given: every one) end now, with no note: the user's Stop
        or Stop everything, or a later call in their place. How many."""
        with self._factory() as session:
            found = session.scalars(
                select(CiWatch).where(CiWatch.status == "watching", *where)
            ).all()
            for one in found:
                one.status, one.ended_at = status, now()
            session.commit()
            payloads = [ci_watch_out(one) for one in found]
        for one in payloads:
            if (task := self._ci_watches.get(one["id"])) is not None:
                task.cancel()
            self.bus.emit(one["conversation_id"], one["run_id"], "ci_watch.updated", one)
        return len(payloads)

    def _watch_on(self: "AgentRunner", watch_id: str) -> None:
        """Read a watch's checks till they end, in a task of its own."""
        task = asyncio.create_task(self._watching(watch_id), name=f"ci-{watch_id}")
        self._ci_watches[watch_id] = task
        task.add_done_callback(lambda _done: self._watch_gone(watch_id))

    def _watch_gone(self: "AgentRunner", watch_id: str) -> None:
        """A watch's task is over, however: the secrets of its chain it alone held go."""
        self._ci_watches.pop(watch_id, None)
        if not self._closing:
            self._let_go_secrets()

    async def _watching(self: "AgentRunner", watch_id: str) -> None:
        """`_watch_on`'s task: the watch to its end, and what comes of it. Cancelled (Stop, KOLONİ
        closing) it leaves no note."""
        of: list[tuple[Path, ci_checks.Target, float, list[str], bool]] = []
        if not await _till_done(lambda: of.extend(self._asked_of(watch_id))):
            await _till_done(lambda: self.end_watches(CiWatch.id == watch_id, status="not read"))
        if not of:
            return
        root, target, spent, chain, forgotten = of[0]
        try:
            seen, secrets = (
                partial(self._watch_seen, watch_id),
                partial(self._chain_spellings, chain),
            )
            found = await ci_checks.watched(root, target, spent, seen, secrets, forgotten)
        except Exception:
            log.warning("ci watch %s failed", watch_id, exc_info=True)
            text = f"{ci_checks.FAILED} - {target.shown}. {OWN_FAULT}"
            # (of what GitHub says now: told once, as any result, till a check of it changes)
            mark = ci_checks.UNREAD
            with contextlib.suppress(Exception):
                mark = await ci_checks.mark_now(root, target)
            found = ci_checks.Found(ci_checks.FAILED, text, "", target, mark)
        await self._watch_over(watch_id, found)

    def _asked_of(
        self: "AgentRunner", watch_id: str
    ) -> list[tuple[Path, ci_checks.Target, float, list[str], bool]]:
        """What a watch's row asks for: the project's folder, the target, how long ago it was asked,
        the chain it was asked in and whether a secret given in that is known no more (KOLONİ was
        restarted since: it is never written down); [] where it is gone (its chat deleted)."""
        with self._factory() as session:
            watch = session.get(CiWatch, watch_id)
            if watch is None:
                return []
            root = Path(session.get_one(Project, watch.project_id).root_path)
            target = ci_checks.Target(watch.repo, watch.pull_request, watch.branch, watch.commit)
            spent = (now() - watch.created_at).total_seconds()
            forgotten = _secret_given(session, watch.run_id, before=self._ci_since)
            return [(root, target, spent, chain_of(session, watch.run_id), forgotten)]

    def _watch_seen(self: "AgentRunner", watch_id: str, done: int, total: int, commit: str) -> None:
        """`_count_seen`; where it fails (a busy database), the next read says it."""
        try:
            self._count_seen(watch_id, done, total, commit)
        except Exception:
            log.warning("ci watch %s: a read not noted", watch_id, exc_info=True)

    def _count_seen(self: "AgentRunner", watch_id: str, done: int, total: int, commit: str) -> None:
        """How many checks had ended at a read, on the row and the page's line - and the commit they
        are of, a later push's now, for a restart to go on with. One no longer there
        (its chat deleted) is watched no more."""
        with self._factory() as session:
            watch = session.get(CiWatch, watch_id)
            if watch is None or watch.status != "watching":
                raise asyncio.CancelledError
            if (watch.done, watch.total, watch.commit) == (done, total, commit):
                return
            watch.done, watch.total, watch.commit = done, total, commit
            session.commit()
            payload = ci_watch_out(watch)
        self.bus.emit(payload["conversation_id"], payload["run_id"], "ci_watch.updated", payload)

    async def _watch_over(self: "AgentRunner", watch_id: str, found: ci_checks.Found) -> None:
        """A watch ended by itself: its note left (`_note_left`), the user warned where GitHub's
        words in it read like orders, and an answer woken for it where none is at work (`_wake`).
        Each is tried again where it fails (`_till_done`). A watch whose note cannot be left at all
        ends all the same."""
        left: list[tuple[str, str, str, dict, dict]] = []
        if not await _till_done(lambda: left.extend(self._note_left(watch_id, found))):
            await _till_done(
                lambda: self.end_watches(CiWatch.id == watch_id, status="not read"),
            )
        for cid, run_id, agent_id, payload, message in left:
            emit = partial(self.bus.emit, cid, run_id)
            await _till_done(partial(emit, "ci_watch.updated", payload))
            await _till_done(partial(emit, "message.created", message))
            if rules := injection.scan(found.raw, "web"):
                with contextlib.suppress(Exception):  # (a warning not written stops nothing)
                    of = (cid, run_id, agent_id, rules, "web", "GitHub's checks")
                    injection.warn(self._factory, self.bus, *of)
            await _till_done(partial(self._wake, cid, run_id))

    def _note_left(
        self: "AgentRunner", watch_id: str, found: ci_checks.Found
    ) -> list[tuple[str, str, str, dict, dict]]:
        """A watch's end on its row and, in the same write, its note for the Orchestrator that
        asked: KOLONİ's, never the user's word, GitHub's words in it fenced (`ci_checks.answer`).
        Its chat, turn and agent, and both as the page has them; [] where it is watched no more."""
        with self._factory() as session:
            watch = session.get(CiWatch, watch_id)
            if watch is None or watch.status != "watching":
                return []
            watch.status, watch.ended_at = found.said.removeprefix("CI: "), now()
            note = Message(
                conversation_id=watch.conversation_id,
                run_id=watch.run_id,
                agent_id=watch.agent_id,
                role="agent",
                # (the secrets the user gave in its chain too: no turn of it may be at work now)
                content=OutputMask(self._chain_spellings(chain_of(session, watch.run_id))).hide(
                    ENDED + found.text
                ),
                blocks={
                    "ci_watch": watch.what,
                    "ci_id": watch.id,
                    "ci_of": _of(found.target),
                    "ci_mark": found.mark,
                },
            )
            session.add(note)
            session.commit()
            of = (watch.conversation_id, watch.run_id, watch.agent_id)
            return [(*of, ci_watch_out(watch), message_out(note))]


async def _till_done(step: Callable[[], object]) -> bool:
    """`step`, tried again where it fails, POLL_SECONDS apart and OVER_TRIES times at most; whether
    it went through."""
    for left in reversed(range(OVER_TRIES)):
        try:
            step()
            return True
        except Exception:
            log.warning(
                "the end of what KOLONİ watched: failed, %d tries left", left, exc_info=True
            )
        if left:
            await asyncio.sleep(ci_checks.POLL_SECONDS)
    return False


def _of(target: ci_checks.Target) -> str:
    """What a watch is of, commit and all, in one word for its note."""
    return f"{target.repo}#{target.number or target.branch}@{target.commit}"


def _named(args: dict) -> tuple[int | None, str | None]:
    """The pull request's number or the branch's name a call gives, or neither. ToolError for any
    other value, and for both."""
    number, branch = args.get("pull_request"), args.get("branch")
    if number is not None and (type(number) is not int or not 0 < number < 10**9):
        raise ToolError("pull_request: the pull request's number, as 12")
    if branch is not None and (not isinstance(branch, str) or not branch):
        raise ToolError("branch: a branch's name")
    if number is not None and branch is not None:
        raise ToolError("give pull_request or branch, not both")
    return number, branch


def _watching(target: ci_checks.Target) -> str:
    """The tool's answer: what is watched, that a newer commit here is not, and a conflict."""
    what = f"#{target.number}" if target.number is not None else target.branch
    return WATCHING.format(what=what, commit=target.commit[:12]) + target.ahead + target.conflict


def _goes_on(watch: CiWatch, target: ci_checks.Target, chain: list[str]) -> bool:
    """Whether `watch` goes on as it is, with the time it has left: it reads the same checks of the
    same commit, and `chain` asked for it - or a commit not pushed is what brought the call."""
    reads = (watch.pull_request, watch.commit) == (target.number, target.commit)
    return _same(watch, target) and reads and bool(target.unpushed or watch.run_id in chain)


def _same(watch: CiWatch, target: ci_checks.Target) -> bool:
    """Whether a later call's `target` is what `watch` watches: the same pull request of the same
    repository - or, where one of them has none (it was opened between the two), the same branch."""
    if watch.repo != target.repo:  # (the project's origin is another one since)
        return False
    if watch.pull_request is not None and target.number is not None:
        return watch.pull_request == target.number
    return watch.branch == target.branch
