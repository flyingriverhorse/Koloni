"""KOLONİ's own test run while the user is away (☾ Away; the user, 28 Nov: "you can write and run the
tests yourself"): in a job while its night runs, and in the chat they went away from, the project's
tests run with no card - the user's own command, or one the Orchestrator named that is ordinary
work - as at Full auto. What still holds: web switched off on the Tools page; once they are back - a
job still at work, its going-on turn - and in a turn they watch, a named line waits on one card at
Ask and Auto-edit as before. (A job's rows: `test_proof_end_scenarios`.)"""

import sys

import pytest

from app.checked import proof
from app.db.turn_models import Flag
from app.shell.commands import web_off_reason
from tests.conftest import named
from tests.fakes import ScriptedExecutor
from tests.test_agent_writes import edit, write
from tests.test_away_branch_scenarios import ONE, repo  # noqa: F401  (a fixture)
from tests.test_away_park import run
from tests.test_away_scenarios import ORIGIN, ended, evening, go_away, night
from tests.test_away_waiting import decide, waiting
from tests.test_backlog_auto import until
from tests.test_chat_flow import text
from tests.test_proof_background_scenarios import approve_write
from tests.test_proof_end_scenarios import (
    ONE_JOB,
    OWN,
    PASS,
    PASSES,
    away_job,
    begin,
    checked,
    job_rows,
)
from tests.test_take_in_scenarios import needs_git


def chat(client, cid):
    return client.get(f"/api/conversations/{cid}").json()


def card_then_yes(client, cid, line="python check.py"):
    """The one card of KOLONİ's test run in chat `cid`, waited for: nothing of `line` ran before
    it; then the user's yes, and the Checked rows once its turn wrote them."""

    def proposed():
        return [c for c in chat(client, cid)["commands"] if c["status"] == "proposed"]

    (card,) = until(proposed)
    assert card["command"] == line, card
    ran = [c for c in chat(client, cid)["commands"] if c["command"] == line]
    assert [c["status"] for c in ran] == ["proposed"], ran
    yes = client.post(f"/api/commands/{card['id']}/approve", json={"remember": False}, headers=OWN)
    assert yes.status_code == 200, yes.text
    return until(
        lambda: [m["checked"] for m in chat(client, cid)["messages"] if m["role"] == "checked"]
    )[-1]


def test_while_away_web_off_still_holds_a_test_line_that_reaches_the_internet(
    make_client, project_dir
):
    line = "pip install -q pytest && python check.py"

    def web_off(client, pid):
        named(client, project_dir, line)
        with client.app.state.session_factory() as session:
            session.add(Flag(name="tool_off:http_request", value="1"))
            session.commit()

    client, _pid, job = away_job(make_client, project_dir, "full_auto", ready=web_off)
    snap, (rows,) = job_rows(client, job)
    why = proof.NOT_RUN.format(why=web_off_reason(line, {"http_request"}))
    assert (rows[0]["state"], rows[0]["text"]) == ("not_run", why), rows
    assert [c for c in snap["commands"] if c["command"] == line] == []


@pytest.mark.parametrize("mode", ["ask", "auto_edit"])
def test_a_turn_you_watch_still_asks_on_one_card(make_client, wait_run, project_dir, mode):
    executor = ScriptedExecutor([PASS])
    client, _model = make_client([write("a.py", "x = 1\n"), text("done")], executor=executor)
    named(client, project_dir, "python -m pytest -q")
    cid, run_id = begin(client, project_dir, mode=mode)
    if mode == "ask":
        approve_write(client, cid, "a.py")

    def proposed():
        commands = client.get(f"/api/conversations/{cid}").json()["commands"]
        return [c for c in commands if c["status"] == "proposed"]

    (card,) = until(proposed)
    assert card["command"] == "python -m pytest -q"
    assert executor.started == []  # (it waits for you)
    yes = client.post(f"/api/commands/{card['id']}/approve", json={"remember": False}, headers=OWN)
    assert yes.status_code == 200
    assert checked(wait_run(client, cid, run_id))[0]["state"] == "passed"


@pytest.mark.parametrize(
    ("line", "held"), [('python -c "print(1)"', True), ("python -m pytest -q", False)]
)
def test_the_chat_you_went_away_from_holds_a_named_line_that_is_no_ordinary_work(
    make_client, wait_run, project_dir, gate, line, held
):
    # (slice 3a, review 1: a line the Orchestrator named runs there with no card only where it is
    # ordinary work; any other waits for you on its card, as the agent's own command would)
    executor = ScriptedExecutor([PASS])
    client, _model, pid, cid, run_id = evening(
        lambda steps, **_more: make_client(steps, executor=executor),
        project_dir,
        [gate.step(edit()), text("chat done"), text("one done")],
        mode="auto_edit",
        plan=ONE_JOB,
        lead_work="itself",
    )
    wait_run(client, cid, run_id)
    named(client, project_dir, line)
    sent = client.post(f"/api/conversations/{cid}/messages", json={"content": "fix the greeting"})
    later = sent.json()["run"]["id"]
    gate.wait_partial()
    assert go_away(client, cid).status_code == 200
    gate.release()
    if held:
        (card,) = until(
            lambda: [c for c in chat(client, cid)["commands"] if c["status"] == "proposed"]
        )
        assert card["command"] == line and executor.started == [], card
        no = client.post(f"/api/commands/{card['id']}/reject", headers=OWN)
        assert no.status_code == 200, no.text
    snap = wait_run(client, cid, later)
    rows = [m["checked"] for m in snap["messages"] if m["role"] == "checked"][-1]
    want = proof.NOT_RUN.format(why="declined on its card") if held else None
    assert (rows[0]["text"] if held else rows[0]["state"]) == (want or "passed"), rows
    ended(client, pid)


def test_after_im_back_the_going_on_turns_named_line_waits_on_its_card(
    make_client, wait_run, project_dir
):
    # (review S1: the night over, a job's going-on turn after the morning's decisions is the
    # user's again - in `_away_jobs` all the same, so that is not what decides)
    (project_dir / "check.py").write_text(PASSES, encoding="utf-8")
    client, _model, pid, cid, run_id = evening(
        make_client,
        project_dir,
        [run("echo hi"), text("one done"), edit(), text("went on")],
        mode="auto_edit",
        plan=ONE_JOB,
        lead_work="itself",
    )
    wait_run(client, cid, run_id)
    named(client, project_dir, "python check.py")
    assert go_away(client, cid).status_code == 200
    done = ended(client, pid)
    (row,) = waiting(client, done["id"])
    assert decide(client, done["id"], row["id"], "run").status_code == 200
    rows = card_then_yes(client, done["jobs"][0]["conversation_id"])
    assert rows[0]["state"] == "passed", rows


def test_back_while_a_job_is_at_work_its_named_line_waits_on_its_card(
    make_client, wait_run, project_dir, gate
):
    # (review S2: I'm back while the job's turn is at work - its end check is the user's again)
    (project_dir / "check.py").write_text(PASSES, encoding="utf-8")
    client, _model, pid, cid, run_id = evening(
        make_client,
        project_dir,
        [gate.step(edit()), text("one done")],
        mode="auto_edit",
        plan=ONE_JOB,
        lead_work="itself",
    )
    wait_run(client, cid, run_id)
    named(client, project_dir, "python check.py")
    assert go_away(client, cid).status_code == 200
    gate.wait_partial()
    found = night(client, pid)
    assert client.post(f"/api/away/{found['id']}/back", headers=ORIGIN).status_code == 200
    gate.release()
    job_cid = until(lambda: night(client, pid)["jobs"][0]["conversation_id"])
    rows = card_then_yes(client, job_cid)
    assert rows[0]["state"] == "passed", rows


@needs_git
def test_a_jobs_checks_green_on_a_named_command(
    make_client,
    wait_run,
    repo,  # noqa: F811
):
    # (what a job's push as it ends reads: `AwayBranchMixin._push_as_asked` - green only: a named
    # command's pass that counted its tests)
    line = f"{sys.executable} check.py"
    client, _model, pid, cid, run_id = evening(
        make_client, repo, [edit(), text("one done")], plan=ONE, lead_work="itself"
    )
    wait_run(client, cid, run_id)
    named(client, repo, line)
    assert go_away(client, cid).status_code == 200
    (job,) = ended(client, pid)["jobs"]
    assert job["branch"]["checks"] == "green", job
    _snap, (rows,) = job_rows(client, job)
    assert rows[0]["state"] == "passed", rows


@pytest.mark.parametrize(("whence", "parked"), [("guess", False), ("orchestrator", True)])
def test_a_line_koloni_kept_before_runs_unasked_at_night_and_a_named_one_is_parked(
    make_client, project_dir, whence, parked
):
    # (review of slice 3b, finding 2: KOLONİ's own saves - `.venv\Scripts\python.exe -m pytest`
    # and the like, no ordinary work - ran unasked at night until 0.1.11; the migration keeps where
    # they came from, so they still do. A line the Orchestrator named is held to 3a's rule.)
    from app.db.models import Project

    def kept(client, pid):
        with client.app.state.session_factory() as session:
            line = {"command": "python check.py", "from": whence, "at": "x"}
            session.get_one(Project, pid).tests_found = {".": line}
            session.commit()

    client, _pid, job = away_job(make_client, project_dir, "ask", ready=kept)
    _snap, (rows,) = job_rows(client, job)
    (row,) = [r for r in rows if r["kind"] == "tests"]
    if parked:
        assert row["state"] == "not_run" and "parked" in row["text"], (job, rows)
    else:
        assert (row["state"], job["asks"]) == ("passed", []), (job, rows)
