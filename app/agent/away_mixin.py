"""What is left of ☾ Away's mixin while another writer's file still reads it (0.1.14, step 8
S5b): shortcut: `git_tool_mixin` (k-undo-sil's) imports `branch_held` from here and calls
`_night_asks`, `_parker` and `_job_asks` - take this module out with that file's next change."""

from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING

from app.agent.chain import branch_held as branch_held  # (git_tool_mixin reads it here)
from app.agent.ctx import Ctx

if TYPE_CHECKING:
    from app.agent import AgentRunner


class AwayMixin:
    """The old names `git_tool_mixin` still calls: one forwarder and two stubs that say no."""

    def _night_asks(
        self: "AgentRunner", ctx: Ctx, plain: str, cwd: object = None, scratch_of: str | None = None
    ) -> str:
        """`ApprovalsMixin._harm_asks` by its old name."""
        return self._harm_asks(ctx, plain, cwd, scratch_of)

    def _parker(
        self: "AgentRunner", ctx: Ctx, make: object = None
    ) -> Callable[[str], Awaitable[str]] | None:
        """No card is parked any more: always None (git_tool_mixin's `park=` reads it)."""
        return None

    def _job_asks(self: "AgentRunner", ctx: Ctx, action: str) -> str | None:
        """No job's push is asked for any more: always None (git_tool_mixin reads it)."""
        return None
