"""0.1.11: the row's Stop of a command that runs to its end (`app.shell.foreground`) at its edges:
a Stop - the row's or the turn's - before its watch took a step still kills it and ends its record;
a Stop as it ends by itself never turns its own end into "stopped by the user"; a Stop again while
the kill is under way is the same Stop. A stand-in process and record; no real process."""

import asyncio
import contextlib
from pathlib import Path
from types import SimpleNamespace

from app.shell import command_runner
from app.shell.foreground import BY_USER, STOPPED, STOPPED_NOTE, Foreground, told


class Running:
    """A started command: it exits by itself after `exits_at` seconds (None: never), and a child
    of it keeps its output open, so its output never ends by itself."""

    def __init__(self, exits_at=None, kill_takes=0.0):
        self.exits_at, self.kill_takes = exits_at, kill_takes
        self.killed, self.closed = 0, 0
        self.ended = asyncio.Event()

    async def wait(self):
        if self.exits_at is None:
            await self.ended.wait()
            return -9
        await asyncio.sleep(self.exits_at)
        return 0

    def __aiter__(self):
        return self

    async def __anext__(self):
        await asyncio.Event().wait()

    async def kill(self):
        await asyncio.sleep(self.kill_takes)
        self.killed += 1
        self.ended.set()

    async def close(self):
        self.closed += 1

    def start_failure(self, code, output):
        return None


def runner_of():
    """A CommandRunner's stop path alone: its record is a dict, what it set is kept in `set`."""
    record = {"status": "running", "exit_code": None, "output": ""}
    sets = []
    runner = command_runner.CommandRunner.__new__(command_runner.CommandRunner)
    runner._live, runner._masks, runner._heard, runner._ending = {}, {}, {}, {}
    runner._closing = False

    def set_record(_cid, _command_id, **fields):
        sets.append(fields)
        record.update(fields)

    class Session:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def get_one(self, _model, _id):
            return SimpleNamespace(**record)

    runner._set = set_record
    runner.foreground = Foreground(Session, set_record)
    runner._live["c"] = ("cid", "out\n")
    runner._masks["c"] = command_runner.OutputMask([])
    runner._heard["c"] = 0.0
    return runner, record, sets


def watched(runner, running):
    return runner.foreground.through(
        "cid", "c", runner._through("cid", "c", running, Path("."), None)
    )


def left_of(runner):
    return [one for one in (runner._live, runner._masks, runner._heard) if "c" in one]


def test_a_rows_stop_before_its_watch_took_a_step_kills_it_and_ends_its_record():
    async def main():
        runner, record, _sets = runner_of()
        running = Running()
        turn = asyncio.ensure_future(watched(runner, running))
        await asyncio.sleep(0)  # (the turn's first step: its watch made - and started)
        assert runner.foreground.stop("c")
        return await turn, running, record, left_of(runner)

    ended, running, record, left = asyncio.run(main())
    assert ended[0] == BY_USER and running.killed == 1
    assert record["status"] == "killed" and record["output"].endswith(STOPPED_NOTE)
    assert left == []


def test_the_turns_stop_before_its_watch_took_a_step_kills_it_too():
    async def main():
        runner, record, _sets = runner_of()
        running = Running()
        turn = asyncio.ensure_future(watched(runner, running))
        await asyncio.sleep(0)
        turn.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await turn
        return running, record, left_of(runner)

    running, record, left = asyncio.run(main())
    assert running.killed == 1 and record["status"] == "killed" and left == []
    assert STOPPED_NOTE not in record["output"]  # (the turn's Stop: not the row's)


def test_a_stop_as_it_ends_by_itself_keeps_its_own_end():
    async def main():
        runner, record, _sets = runner_of()
        running = Running(exits_at=0.05)
        turn = asyncio.ensure_future(watched(runner, running))
        await asyncio.sleep(0.3)  # (exited 0; its output still open: in the drain's grace)
        assert runner.foreground.stop("c")
        return await turn, running, record

    ended, running, record = asyncio.run(main())
    assert ended[:2] == ("exited", 0) and record["status"] == "exited"
    assert STOPPED_NOTE not in record["output"]
    assert running.killed == 1  # (what it left holding its output ends with it)
    assert told(*ended, None, 0.3)[0] == "succeeded"


def test_a_stop_again_while_its_kill_is_under_way_is_the_same_stop():
    async def main():
        runner, record, _sets = runner_of()
        running = Running(kill_takes=0.3)
        turn = asyncio.ensure_future(watched(runner, running))
        await asyncio.sleep(0.05)
        assert runner.foreground.stop("c")
        await asyncio.sleep(0.05)  # (inside its kill)
        assert runner.foreground.stop("c")  # (said stopped: the same Stop, no cancel again)
        ended = await turn
        return ended, running.killed, runner.foreground.stop("c")

    ended, killed, after = asyncio.run(main())
    assert ended[0] == BY_USER and killed == 1  # (its agent answered once the kill was done)
    assert after is False


def test_the_row_stops_result_begins_as_any_stopped_commands():
    # (a parked morning command stopped from its row is "stopped", as `away_mixin` reads it)
    status, said = told(BY_USER, None, "out\n", None, None, 1.0)
    assert status == "failed" and said.startswith("error: the command was stopped")
    assert said.startswith(f"error: {STOPPED}\n")
