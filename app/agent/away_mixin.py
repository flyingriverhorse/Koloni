"""What is left of ☾ Away's mixin while two other writers' files still read it (0.1.14, step 8
S5b): `branch_held` (now `app.agent.chain`'s), why a command waits for git's sake or for its harm
(`_branch_asks`, `_harm_asks` - their home is `approvals_mixin` once those files are free), and two
stubs of the night that always say no (`_parker`, `_job_asks`)."""

from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING

from sqlalchemy import select

from app.agent.chain import branch_held as branch_held  # (git_tool_mixin reads it here)
from app.agent.ctx import Ctx
from app.db.models import Conversation
from app.shell.commands import harms, reaches_shared_git, switches_branch, with_cwd
from app.shell.scratch_delete import scratch_delete_only

if TYPE_CHECKING:
    from app.agent import AgentRunner


class AwayMixin:
    """Why a command waits for the user at every level, for git's sake or for its harm."""

    def _branch_asks(self: "AgentRunner", ctx: Ctx, command: str, in_copy: bool) -> str:
        """Why a command waits for the user at every level for the sake of git; "" for none.
        In a branch's worktree (made, or about to be: the first command makes it), where git is
        the user's own repository, what reaches its shared state (`reaches_shared_git`). Else,
        for an agent's own switch of the project's branch (`switches_branch`): another turn of
        the project is at work, or a copy of it is held (an agent of this turn at work in one,
        a Take in or a kept copy waits), so the switch would move the project under that work
        (`branch_held`). Alone it runs, and the turn's end says it (`git.turn_note`). "" too in
        a working copy (`in_copy`), where git is not there, and in a chat with no folder."""
        owner = self._works_in(ctx) or ""
        copy = self._copies.get(owner)
        # (Or about to be made: the first command makes it - `_working_copy`.)
        if (
            copy is not None
            and copy.branch
            or owner not in self._copies
            and (owner in self._on_branch)
        ):
            return reaches_shared_git(command, copy.branch if copy is not None else None)
        if in_copy or ctx.root is None or not switches_branch(command):
            return ""
        with self._factory() as session:
            project_id = session.scalar(
                select(Conversation.project_id).where(Conversation.id == ctx.cid)
            )
            held = project_id and branch_held(session, project_id, ctx.run_id, copies=True)
        return f"switches the branch under {held[0]}'s work" if held else ""

    def _harm_asks(
        self: "AgentRunner", ctx: Ctx, plain: str, cwd: object = None, scratch_of: str | None = None
    ) -> str:
        """Why a command waits for the user at every level; "" for none: its harm (`harms`: it
        deletes or overwrites, opens a secret file, names `.koloni` or another file that steers
        later turns, or sends something off this machine) - at Full auto too, by the user's rule
        that nothing else asks there, though there an instruction file alone is no harm; and a
        delete only in the project's scratch folder is none (`scratch_delete_only`). `plain` runs
        in `cwd` (run_command's), as `with_cwd` judges it. `scratch_of`: the folder the command
        runs in, where a delete only in its scratch is no harm to ask about; None, not a copy's
        nor a CLI's own."""
        command = with_cwd(plain, cwd)
        if scratch_delete_only(command, scratch_of):
            return ""
        return harms(command, not self._full_auto(ctx))

    # shortcut: the old name, for approvals_mixin and git_tool_mixin until their writers merge.
    _night_asks = _harm_asks

    def _parker(
        self: "AgentRunner", ctx: Ctx, make: object = None
    ) -> Callable[[str], Awaitable[str]] | None:
        """No card is parked any more: always None (git_tool_mixin's `park=` reads it)."""
        return None

    def _job_asks(self: "AgentRunner", ctx: Ctx, action: str) -> str | None:
        """No job's push is asked for any more: always None (git_tool_mixin reads it)."""
        return None

    def _keeps_out(self: "AgentRunner", ctx: Ctx, **_said: object) -> str | None:
        """No place is kept out of a job any more: always None (approvals_mixin reads it)."""
        return None
