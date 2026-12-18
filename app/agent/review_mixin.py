"""Where a Reviewer works - `ReviewMixin`. A built-in Reviewer or Security reviewer an agent opens
(`_looks_in_place`: its role has no tool that writes a file) looks at the work where it is: it gets
no copy or branch of its own (`_copy_owner`), and its commands are any agent's there - its role's
run_command tile, asked about as the place's rules say. Where it works in another's working copy (a
team lead's worktree), what such a command writes there is put back after it (`_look_kept`)."""

import asyncio
import contextlib
import logging
from typing import TYPE_CHECKING

from app.agent import candidates_plans
from app.agent.ctx import Ctx
from app.teams.roles import DIAGRAM, WRITE, builtin_name
from app.toolbox.tools import ToolError

if TYPE_CHECKING:
    from app.agent import AgentRunner

log = logging.getLogger(__name__)

REVIEWERS = ("Reviewer", "Security reviewer")
# What a Reviewer's command wrote in the copy that could not be put back (`_look_untrace`).
LEFT_IN_COPY = "\n\nKOLONİ could not put back what this command wrote in the copy: {paths}"
# (how long a Reviewer's command waits for KOLONİ's own test run in its copy to end - `_look_kept`)
LOOK_WAIT = 30.0
COPY_BUSY = (
    "not run: the copy is busy with KOLONİ's own test run - read the files, or run it again "
    "in a while"
)


class ReviewMixin:
    """Where a Reviewer looks, and what its commands leave in another's copy."""

    @contextlib.asynccontextmanager
    async def _look_kept(self: "AgentRunner", ctx: Ctx, review: bool, where=None):
        """Around a command: for a Reviewer's (`review`) in the copy of the work it reads (its
        opener's, `_ws`; `where` makes it, as `CommandRunner.run` asks for it), what it writes
        there is put back after it. Yields `where` as the command is to ask for it - once it may
        run, past any card - and the list that what could not be put back is said into. Its
        window is the copy's one at a time (`_copy_lock`: another such command, KOLONİ's own test
        run), taken only once the command may run and waited for at most `LOOK_WAIT` seconds: a
        command that cannot have it is not run (`COPY_BUSY`). In the project (no `where`) what it
        writes stays, as any agent's command's."""
        opener = self._ctxs.get(ctx.parent_id or "") if review else None
        said: list[str] = []
        if opener is None or where is None:
            yield where, said
            return
        held: list = []  # (the copy's lock and its trace, once taken)

        async def looked():
            ws = await where()  # (the copy, made now where its first command makes it)
            copy = self._copies.get(self._works_in(opener) or "")
            if copy is None:
                return ws
            lock = self._copy_lock(copy)
            try:
                await asyncio.wait_for(lock.acquire(), LOOK_WAIT)
            except TimeoutError:
                raise ToolError(COPY_BUSY) from None
            try:
                held.extend([lock, await self._look_trace(copy)])
            except BaseException:
                lock.release()
                raise
            return ws

        try:
            yield looked, said
        finally:
            if held:
                try:
                    said.append(await self._look_untrace(ctx, held[1]))
                finally:
                    held[0].release()

    @staticmethod
    async def _look_trace(copy) -> tuple:
        """The copy as it is before a Reviewer's command, for `_look_untrace`. A copy that cannot
        be read first: the command is not run (ToolError) - never one whose writes could not be
        put back."""
        try:
            was, kept = await asyncio.to_thread(
                lambda: copy.snapshot([path for path, _kind, _state in copy.changes()])
            )
        except OSError as exc:
            raise ToolError(
                f"not run: KOLONİ could not read the copy it runs in first ({exc})"
            ) from None
        return copy, was, kept

    async def _look_untrace(self: "AgentRunner", ctx: Ctx, trace: tuple) -> str:
        """Put back what one command of a Reviewer wrote in the copy (a report, a cache): it is
        not the work, and is never taken in. Returns a sentence naming at most five paths that
        could not be put back, "" where all were."""
        copy, was, kept = trace
        try:
            touched = await asyncio.to_thread(copy.moved_since, was)
            failed = copy.put_back(touched, was, kept)
            if touched:
                copy.save()
        except OSError as exc:
            failed = [str(exc)]
        if not failed:
            return ""
        log.warning("run %s: a Reviewer's command left in the copy: %s", ctx.run_id, failed)
        return LEFT_IN_COPY.format(paths=", ".join(failed[:5]))

    @staticmethod
    def _looks_in_place(role) -> bool:
        """Whether a spawn of `role` is a built-in Reviewer or Security reviewer (never a role of
        the user's own of that name) with no tool that writes a file: it looks at the work where
        it is - no copy or branch of its own (`_review_commands`). Where the user gave the role
        such a tool, it is an agent that writes, as any."""
        return (
            role.builtin
            and builtin_name(role) in REVIEWERS
            and not any(tool in role.tools for tool in (*WRITE, *DIAGRAM))
        )

    def _review_refuses(self: "AgentRunner", ctx: Ctx, tool: str) -> None:
        """A plan's candidate calls only what it may (`candidates_plans.refuses`): any other tool
        is refused by raising ToolError. Calls of any other agent pass."""
        if refused := candidates_plans.refuses(self, ctx, tool):  # (a plan's candidate)
            raise ToolError(refused)
