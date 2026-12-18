"""A Reviewer's commands in a working copy (a team lead's worktree): they run only where what they
write can be put back, one window at a time in a copy (`_copy_lock`) shared with KOLONİ's own test
runs, which take it only once they have the machine. (0.2.0: KOLONİ's own look at a turn's end went
with the end check; these windows and locks are a Reviewer's and run_checks' now.)"""

import pytest

from tests.conftest import scaled

pytestmark = pytest.mark.no_po


class _Unread:
    """A copy KOLONİ cannot read (`changes` fails), or whose put back leaves a file."""

    def __init__(self, left=()):
        self.left = list(left)

    def changes(self):
        if not self.left:
            raise OSError("the copy is gone")
        return []

    def snapshot(self, _keep):
        return {"a.txt": "x"}, {}

    def moved_since(self, _was):
        return list(self.left)

    def put_back(self, _paths, _was, _kept):
        return list(self.left)

    def save(self):
        pass


class _Runner:
    def __init__(self, copy):
        self._ctxs, self._copies = {"lead": object()}, {"lead": copy}

    def _works_in(self, _ctx):
        return "lead"


def test_a_looks_command_runs_only_where_what_it_writes_can_be_put_back():
    # (review: a copy that could not be read first never runs the command unkept; what the put
    # back left is said with its output, never dropped)
    import asyncio

    from app.agent.ctx import Ctx
    from app.agent.review_mixin import ReviewMixin
    from app.toolbox.tools import ToolError

    look = Ctx("r", "c", "x", "look", "Reviewer", (), 1, parent_id="lead")
    with pytest.raises(ToolError, match="could not read the copy"):
        asyncio.run(ReviewMixin._look_trace(_Unread()))
    left = _Unread(["htmlcov/index.html"])
    trace = asyncio.run(ReviewMixin._look_trace(left))
    said = asyncio.run(ReviewMixin._look_untrace(_Runner(left), look, trace))
    assert "could not put back" in said and "htmlcov/index.html" in said, said


def test_two_looks_commands_in_one_copy_leave_neither_ones_report(tmp_path):
    # (S1 of the review: the Reviewer's and the Security reviewer's runs at once - A writes its
    # report, B starts, A puts back, B puts back: B's snapshot held A's report and brought it
    # back as work. One window at a time in a copy, `_copy_lock`: B waits for A's put back.)
    import asyncio
    import contextlib

    from app.agent.check_runs_mixin import CheckRunsMixin
    from app.agent.ctx import Ctx
    from app.agent.review_mixin import ReviewMixin
    from app.workspace import copies

    project, runtime = tmp_path / "proj", tmp_path / "rt"
    project.mkdir()
    runtime.mkdir()
    (project / "calc.py").write_text("x = 1\n", encoding="utf-8")
    copy = copies.make(project, runtime, "two-looks")

    class Runner:
        _ctxs, _copies, _copy_locks = {"lead": object()}, {"lead": copy}, {}
        _works_in = staticmethod(lambda _ctx: "lead")
        _copy_lock = CheckRunsMixin._copy_lock
        _look_kept, _look_untrace = ReviewMixin._look_kept, ReviewMixin._look_untrace
        _look_trace = staticmethod(ReviewMixin._look_trace)

    runner = Runner()

    async def where():
        return copy.workspace()

    a = Ctx("r", "c", "x", "rev", "Reviewer", (), 1, parent_id="lead")
    b = Ctx("r", "c", "x", "sec", "Security reviewer", (), 1, parent_id="lead")

    async def both():
        (copy.root / "calc.py").write_text("x = 2  # the work\n", encoding="utf-8")
        a_in, a_go, b_in, b_go = (asyncio.Event() for _ in range(4))

        async def look_a():
            async with runner._look_kept(a, True, where) as (go, _said):
                await go()  # (it may run: its window taken)
                (copy.root / "report_a.xml").write_text("<a/>\n", encoding="utf-8")
                a_in.set()
                await a_go.wait()

        async def look_b():
            await a_in.wait()
            async with runner._look_kept(b, True, where) as (go, _said):
                await go()
                (copy.root / "report_b.xml").write_text("<b/>\n", encoding="utf-8")
                b_in.set()
                await b_go.wait()

        first, second = asyncio.ensure_future(look_a()), asyncio.ensure_future(look_b())
        await asyncio.wait_for(a_in.wait(), 30)
        # (B's command starts while A's still goes - or, held to the copy's one window, waits)
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(b_in.wait(), 1)
        a_go.set()
        await asyncio.wait_for(first, 30)  # (A puts back first)
        b_go.set()
        await asyncio.wait_for(second, 30)

    try:
        asyncio.run(both())
        assert [path for path, _kind, _state in copy.changes()] == ["calc.py"], copy.changes()
        assert (copy.root / "calc.py").read_text(encoding="utf-8") == "x = 2  # the work\n"
    finally:
        copies.remove(runtime, "two-looks")


def test_a_looks_command_takes_its_window_only_once_it_may_run(tmp_path):
    # (k-dokum-21: a Reviewer's command is asked about as any agent's now - while its card waits,
    # its copy's window is not held: KOLONİ's test runs and other looks go on, and a Coder's writes
    # meanwhile are no part of what it puts back. A card said no to never takes it.)
    import asyncio

    from app.agent.check_runs_mixin import CheckRunsMixin
    from app.agent.ctx import Ctx
    from app.agent.review_mixin import ReviewMixin
    from app.workspace import copies

    project, runtime = tmp_path / "proj", tmp_path / "rt"
    project.mkdir()
    runtime.mkdir()
    (project / "calc.py").write_text("x = 1\n", encoding="utf-8")
    copy = copies.make(project, runtime, "card")

    class Runner:
        _ctxs, _copies, _copy_locks = {"lead": object()}, {"lead": copy}, {}
        _works_in = staticmethod(lambda _ctx: "lead")
        _copy_lock = CheckRunsMixin._copy_lock
        _look_kept, _look_untrace = ReviewMixin._look_kept, ReviewMixin._look_untrace
        _look_trace = staticmethod(ReviewMixin._look_trace)

    runner = Runner()
    look = Ctx("r", "c", "x", "rev", "Reviewer", (), 1, parent_id="lead")

    async def where():
        return copy.workspace()

    async def go():
        lock = runner._copy_lock(copy)
        async with runner._look_kept(look, True, where) as (_go, said):  # (said no to: never run)
            (copy.root / "calc.py").write_text("x = 2  # the Coder's\n", encoding="utf-8")
            assert not lock.locked()
        assert said == [] and not lock.locked()
        async with runner._look_kept(look, True, where) as (may_run, said):
            (copy.root / "calc.py").write_text(
                "x = 3  # the Coder's, as it waits\n", encoding="utf-8"
            )
            assert not lock.locked()
            await may_run()
            assert lock.locked()
            (copy.root / "report.xml").write_text("<r/>\n", encoding="utf-8")
        assert said == [""] and not lock.locked()

    try:
        asyncio.run(go())
        assert (copy.root / "calc.py").read_text(
            encoding="utf-8"
        ) == "x = 3  # the Coder's, as it waits\n"
        assert not (copy.root / "report.xml").exists()
    finally:
        copies.remove(runtime, "card")


def test_a_run_waiting_for_the_machine_holds_up_no_looks_command_in_its_copy(
    make_client, tmp_path, monkeypatch
):
    # (review of k-bakis-yeri's lock: a run of KOLONİ's queued for the app-wide test slot held its
    # copy's lock all the while - every command of a look there, a `cat` too, waited behind it.
    # The window is taken once the run has the machine.)
    import asyncio

    from app.agent.check_runs_mixin import Check, Slots
    from app.agent.ctx import Ctx
    from app.agent.proof_mixin import Proof
    from app.checked.proof import TestRun
    from app.workspace import copies

    client, _model = make_client([])
    runner = client.app.state.runner
    project, runtime = tmp_path / "proj", tmp_path / "rt"
    project.mkdir()
    runtime.mkdir()
    (project / "calc.py").write_text("x = 1\n", encoding="utf-8")
    copy = copies.make(project, runtime, "waits")
    lead = Ctx("r", "c", str(project), "lead", "Lead", (), 1)  # (a team lead in its worktree)
    look = Ctx("r", "c", str(project), "look", "Reviewer", (), 1, parent_id="lead")
    ran = []

    async def run_in_copy(_ctx, ws, _line, _call_id, **more):
        await more["where"]({})  # (waits for the machine, as `_run_in_copy` does)
        ran.append(ws.root)
        return 0, "1 passed in 0.1s\n", "exit code 0", "exited"

    async def nothing(*_args, **_more):
        return None

    for name, value in {
        "_record_calls": lambda *_args: [("call1", {})],
        "_set_call": lambda *_args, **_more: None,
        "_sources_now": nothing,
        "_changed_said": nothing,
        "_used": lambda *_args: "",
        "_timeout_on_record": lambda *_args: None,
        "_run_in_copy": run_in_copy,
    }.items():
        monkeypatch.setattr(runner, name, value)
    # (the lead's worktree, its Reviewer reading there)
    runner._copies["lead"], runner._ctxs["lead"] = copy, lead

    async def where():
        return copy.workspace()

    async def both():
        slot = Slots(1)
        await slot.acquire()  # (another run has the machine)
        check = Check("r", "c", "p", "tests", "pytest -q", ".")
        going = asyncio.ensure_future(
            runner._run_tests_now(
                lead, TestRun("pytest -q", ".", True), "run", Proof(), None, "m", check, (slot, 1)
            )
        )
        await asyncio.wait_for(check.started, 10)  # (past its card, waiting for the machine)
        async with asyncio.timeout(5):  # (the look's command goes on at once)
            async with runner._look_kept(look, True, where) as (go, _said):
                await go()
        slot.release()
        await asyncio.wait_for(going, 10)

    try:
        asyncio.run(both())
        assert ran == [copy.root]
    finally:
        for one in (runner._copies, runner._ctxs):
            one.pop("lead", None)
        copies.remove(runtime, "waits")


TICK = 0.016  # (one tick of Windows' clock, ~15.6 ms)


def test_a_runs_window_waits_no_longer_than_its_wait_and_lets_go_of_the_lock_it_took(tmp_path):
    # (review of k-onceki-017: a run that had the app-wide slot waited for its copy's window with
    # no bound - every other run of KOLONİ's stood behind a look's long command; and its window was
    # let go by the lock its key found then, which a junction's path could make another one)
    import asyncio

    from app.agent.check_runs_mixin import SLOT_BUSY, CheckRunsMixin
    from app.toolbox.tools import ToolError
    from app.workspace import copies

    project, runtime = tmp_path / "proj", tmp_path / "rt"
    project.mkdir()
    runtime.mkdir()
    (project / "calc.py").write_text("x = 1\n", encoding="utf-8")
    copy = copies.make(project, runtime, "window")

    class Runner:
        _copy_locks: dict = {}
        _copy_lock = CheckRunsMixin._copy_lock
        _window_open, _window_close = CheckRunsMixin._window_open, CheckRunsMixin._window_close

        async def _tests_put_back(self, *_args):
            return None

    runner = Runner()

    async def go():
        held = runner._copy_lock(copy)
        await held.acquire()  # (a look's command in the copy)
        taken: list[bool] = []
        with pytest.raises(ToolError, match=SLOT_BUSY):
            await runner._window_open(copy, {}, 0.05, taken)
        assert taken == [False] and held.locked()
        held.release()
        look: dict = {}
        await runner._window_open(copy, look, 5, [])
        runner._copy_locks.clear()  # (its path reads another way now: another key, another lock)
        await runner._window_close(copy, look)
        assert not held.locked()
        # What other work held the copy is said in `look` - off the run's wait (`_run_tests_now`):
        # held past the wait, all of it; let go of after a while, that while.
        busy: dict = {}
        held = runner._copy_lock(copy)
        await held.acquire()
        with pytest.raises(ToolError, match=SLOT_BUSY):
            await runner._window_open(copy, busy, 0.2, [])
        # (a lower bound one clock tick short: Windows' clock ticks ~15 ms - 0.188 seen on CI)
        assert busy["other"] >= 0.2 - TICK, busy
        asyncio.get_running_loop().call_later(0.3, held.release)
        look = {"other": 1.0}  # (its wait for the machine before)
        await runner._window_open(copy, look, scaled(5), [])
        # (0.3 s of it, as a timer measures it: Windows' clock ticks in ~15 ms - one tick of room)
        assert 0.25 - TICK <= look["other"] - 1.0 < scaled(5), look
        await runner._window_close(copy, look)

    try:
        asyncio.run(go())
    finally:
        copies.remove(runtime, "window")


def test_code_styles_window_waits_no_longer_than_its_time_and_says_the_copy_busy(tmp_path):
    # (k-code-style beside k-onceki-017: the style run's window in a copy - its lock taken before
    # the app-wide slot, waited for no longer than what is left of its time; past it the copy is
    # said busy, never an error out of the gate; held, it is let go after the block)
    import asyncio

    from app.agent.check_runs_mixin import CheckRunsMixin
    from app.agent.kinds_mixin import KindsMixin
    from app.agent.review_mixin import COPY_BUSY
    from app.workspace import copies

    project, runtime = tmp_path / "proj", tmp_path / "rt"
    project.mkdir()
    runtime.mkdir()
    copy = copies.make(project, runtime, "style")

    class Runner:
        _copy_locks: dict = {}
        _copy_lock = CheckRunsMixin._copy_lock
        _copy_window = KindsMixin._copy_window

    runner = Runner()

    async def go():
        held = runner._copy_lock(copy)
        await held.acquire()  # (a look's command in the copy)
        async with runner._copy_window(copy, 0.05) as busy:
            assert busy == COPY_BUSY
        held.release()
        async with runner._copy_window(copy, 5) as busy:
            assert busy is None and held.locked()
        assert not held.locked()
        async with runner._copy_window(None, 0) as busy:  # (in the project: nothing to hold)
            assert busy is None

    try:
        asyncio.run(go())
    finally:
        copies.remove(runtime, "style")
