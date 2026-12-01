"""0.1.11: a command that runs to its end (not one that keeps running) stopped alone, from its
row's Stop - the user's, from the app's own page (`app.api.commands.stop`). With no time limit
by default, a command that never ends (a server started without keep_running, one that waits on
the network) would hold its turn till the turn's own Stop. Its process ends with what it started,
as at the turn's Stop; its record says the user stopped it; its agent is told so as its result
and goes on. `Foreground`, held by `CommandRunner` - and how a command ended, for the model
(`told`)."""

import asyncio
from collections.abc import Awaitable, Callable

from app.db.models import Command
from app.shell.commands import for_model

# How a command ended: its status, exit code, output, and why it failed to start.
Ended = tuple[str, int | None, str, str | None]
# How one its row's Stop ended is said (`told`), and what is added to its record's output.
BY_USER = "stopped_by_user"
STOPPED = "stopped by the user from its row - it did not end by itself"
STOPPED_NOTE = "\n[stopped by the user]"


class Foreground:
    def __init__(self, factory, set_record: Callable[..., None]) -> None:
        self._factory, self._set = factory, set_record
        self._at: dict[str, asyncio.Task] = {}  # command id -> its watch, while it runs
        self._stopped: set[str] = set()

    async def through(self, cid: str, command_id: str, work: Awaitable[Ended]) -> Ended:
        """`work` (its watch to its end, `CommandRunner._through`: how it ended) in a task its
        row's Stop can cancel alone - then (BY_USER, None, its output, None), its record's output
        marked. The turn's Stop goes through as ever."""
        task = asyncio.ensure_future(work)
        self._at[command_id] = task
        try:
            return await task
        except asyncio.CancelledError:
            me = asyncio.current_task()
            if command_id not in self._stopped or (me is not None and me.cancelling()):
                raise
        finally:
            self._at.pop(command_id, None)
            self._stopped.discard(command_id)
        with self._factory() as session:  # (ended "killed" on record by now)
            output = session.get_one(Command, command_id).output or ""
        self._set(cid, command_id, output=output + STOPPED_NOTE)
        return BY_USER, None, output, None

    def stop(self, command_id: str) -> bool:
        """Its row's Stop: the command ends alone; False where none such runs."""
        task = self._at.get(command_id)
        if task is None or task.done():
            return False
        self._stopped.add(command_id)
        task.cancel()
        return True


def told(
    status: str,
    code: int | None,
    output: str,
    failure: str | None,
    timeout: int | None,
    seconds: float,
    call_id: str | None = None,
) -> tuple[str, str]:
    """How a command ended, for the model: the tool call's status and its result - where
    that is cut, with the id that gives the whole of it. Its row's Stop ended it (BY_USER): said
    as a failed result, and its agent goes on.
    shortcut: not a server's (`_first_words`): it goes on printing; pass its id there if
    an agent is seen to need a server's whole output."""
    shown = for_model(output, call_id)
    if failure:
        return "failed", f"error: {failure}\n{shown}"
    if status == "timed_out":
        return "failed", f"error: timed out after {timeout} seconds and was stopped\n{shown}"
    if status == BY_USER:
        return "failed", f"error: {STOPPED}\n{shown}"
    if status != "exited":
        return "failed", f"error: the command was stopped\n{shown}"
    # A non-zero exit code is a result for the model to read, not a tool failure.
    return "succeeded", f"exit code {code} ({seconds:.1f}s)\n{shown}"
