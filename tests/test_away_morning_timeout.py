"""☾ Away, the morning's Run of a parked command (0.1.11): it runs with the time limit kept on its row,
held to the longest a command may run now - one parked before the user lowered it runs with today's
longest instead of being refused for an older one; with no longest (No limit) the kept one stands; a
row with no limit kept runs as any command asking for none: with today's longest."""

from sqlalchemy import select

from app.db.away_models import Parked
from app.db.models import Command
from tests.conftest import set_settings
from tests.fakes import Script, ScriptedExecutor
from tests.test_away_park import run
from tests.test_away_scenarios import ended, evening, go_away
from tests.test_away_waiting import decide, waiting
from tests.test_backlog_auto import until
from tests.test_chat_flow import text

ONE = {"jobs": [{"title": "one"}], "kept_out": []}


def parked_at(make_client, wait_run, project_dir, kept, now=10):
    """A night at Ask whose job parks `echo hi` with a 30-minute limit (the longest 30 then), the
    row's kept limit set to `kept` (None: none kept); then the longest set to `now` minutes (0: no
    limit) and the line Run in the morning. The morning's record of it, once it ran."""
    executor = ScriptedExecutor([Script(["hi\n"])])
    client, _m, pid, cid, run_id = evening(
        lambda steps: make_client(steps, executor=executor),
        project_dir,
        [run("echo hi", timeout_seconds=1800), text("one done"), text("went on")],
        mode="ask",
        plan=ONE,
        longest_command=30,
    )
    wait_run(client, cid, run_id)
    go_away(client, cid)
    done = ended(client, pid)
    with client.app.state.session_factory() as session:
        (row,) = session.scalars(select(Parked)).all()
        assert row.data["timeout"] == 1800
        row.data = {key: value for key, value in row.data.items() if key != "timeout"} | (
            {"timeout": kept} if kept is not None else {}
        )
        session.commit()
    set_settings(client, longest_command=now)
    (item,) = waiting(client, done["id"])
    assert decide(client, done["id"], item["id"], "run").status_code == 200
    until(lambda: executor.started or None)

    def ran():
        with client.app.state.session_factory() as session:
            return session.scalars(select(Command).where(Command.status != "parked")).first()

    return until(ran), executor


def test_a_line_parked_with_a_longer_limit_runs_with_todays_longest(
    make_client, wait_run, project_dir
):
    command, executor = parked_at(make_client, wait_run, project_dir, 1800)
    assert [line for line, _cwd in executor.started] == ["echo hi"]
    assert command.timeout_seconds == 600  # (10 minutes, not refused: "between 1 and 600")


def test_with_no_longest_now_the_kept_limit_stands(make_client, wait_run, project_dir):
    command, executor = parked_at(make_client, wait_run, project_dir, 1800, now=0)
    assert [line for line, _cwd in executor.started] == ["echo hi"]
    assert command.timeout_seconds == 1800


def test_a_line_with_no_limit_kept_runs_as_before(make_client, wait_run, project_dir):
    # (as a command that asks for no limit: today's longest - `plan_command`)
    command, executor = parked_at(make_client, wait_run, project_dir, None)
    assert [line for line, _cwd in executor.started] == ["echo hi"]
    assert command.timeout_seconds == 600
