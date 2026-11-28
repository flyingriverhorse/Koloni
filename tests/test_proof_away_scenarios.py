"""KOLONİ's own test run while the user is away (☾ Away; the user, 28 Nov: "you can write and run the
tests yourself"): in a job, and in the chat they went away from, the project's tests run with no card
- the user's own command, one KOLONİ saved, or its guess - as at Full auto. What still holds: web
switched off on the Tools page, a guess's pass is never green, and in a turn the user watches a guess
or a save waits on one card at Ask and Auto-edit as before. (A job's rows: `test_proof_end_scenarios`.)"""

import sys

import pytest

from app import proof
from app.commands import web_off_reason
from app.db.models import Project
from app.db.turn_models import Flag
from tests.fakes import ScriptedExecutor
from tests.test_agent_writes import edit, write
from tests.test_away_branch_scenarios import ONE, repo  # noqa: F401  (a fixture)
from tests.test_away_scenarios import ended, evening, go_away
from tests.test_backlog_auto import until
from tests.test_chat_flow import text
from tests.test_found_scenarios import saved_project
from tests.test_proof_background_scenarios import approve_write
from tests.test_proof_end_scenarios import (
    ONE_JOB,
    OWN,
    PASS,
    PASSES,
    away_job,
    begin,
    checked,
    guess,
    job_rows,
)
from tests.test_take_in_scenarios import needs_git


def saved(client, pid, line):
    """`line` saved as the project's test command by KOLONİ (no Always said on its card)."""
    with client.app.state.session_factory() as session:
        session.get_one(Project, pid).tests_found = {
            ".": {"command": line, "from": "guess", "at": "x"}
        }
        session.commit()


def test_while_away_web_off_still_holds_a_test_line_that_reaches_the_internet(
    make_client, project_dir
):
    line = "pip install -q pytest && python check.py"

    def web_off(client, pid):
        saved(client, pid, line)
        with client.app.state.session_factory() as session:
            session.add(Flag(name="tool_off:http_request", value="1"))
            session.commit()

    client, _pid, job = away_job(make_client, project_dir, "full_auto", ready=web_off)
    snap, (rows,) = job_rows(client, job)
    why = proof.NOT_RUN.format(why=web_off_reason(line, {"http_request"}))
    assert (rows[0]["state"], rows[0]["text"]) == ("not_run", why), rows
    assert [c for c in snap["commands"] if c["command"] == line] == []


@pytest.mark.parametrize("mode", ["ask", "auto_edit"])
@pytest.mark.parametrize("kind", ["guess", "saved"])
def test_a_turn_you_watch_still_asks_on_one_card(
    make_client, wait_run, project_dir, monkeypatch, mode, kind
):
    guess(monkeypatch)
    executor = ScriptedExecutor([PASS])
    client, _model = make_client([write("a.py", "x = 1\n"), text("done")], executor=executor)
    if kind == "saved":
        saved_project(client, project_dir)  # (`python -m pytest -q`, no Always)
    cid, run_id = begin(client, project_dir, mode=mode)
    if mode == "ask":
        approve_write(client, cid, "a.py")

    def proposed():
        commands = client.get(f"/api/conversations/{cid}").json()["commands"]
        return [c for c in commands if c["status"] == "proposed"]

    (card,) = until(proposed)
    assert card["command"] == ("python check.py" if kind == "guess" else "python -m pytest -q")
    assert executor.started == []  # (it waits for you)
    yes = client.post(f"/api/commands/{card['id']}/approve", json={"remember": False}, headers=OWN)
    assert yes.status_code == 200
    assert checked(wait_run(client, cid, run_id))[0]["state"] == "passed"


def test_the_chat_you_went_away_from_runs_a_guess_with_no_card(
    make_client, wait_run, project_dir, monkeypatch, gate
):
    # (its turn ends after Go away: nobody is there for a card either - as in a job)
    guess(monkeypatch)
    (project_dir / "check.py").write_text(PASSES, encoding="utf-8")
    client, _model, pid, cid, run_id = evening(
        make_client,
        project_dir,
        [gate.step(edit()), text("chat done"), text("one done")],
        mode="auto_edit",
        plan=ONE_JOB,
        lead_work="itself",
    )
    wait_run(client, cid, run_id)
    sent = client.post(f"/api/conversations/{cid}/messages", json={"content": "fix the greeting"})
    later = sent.json()["run"]["id"]
    gate.wait_partial()
    assert go_away(client, cid).status_code == 200
    gate.release()
    snap = wait_run(client, cid, later)
    rows = [m["checked"] for m in snap["messages"] if m["role"] == "checked"][-1]
    assert [(r["state"], r["guessed"]) for r in rows[:1]] == [("passed", True)], rows
    assert not [c for c in snap["commands"] if c["status"] in ("proposed", "parked")]
    ended(client, pid)


@needs_git
@pytest.mark.parametrize("kind", ["guess", "saved"])
def test_a_jobs_checks_green_on_a_saved_command_and_not_complete_on_a_guess(
    make_client,
    wait_run,
    repo,
    monkeypatch,
    kind,  # noqa: F811
):
    # (what a job's push as it ends reads: `AwayBranchMixin._push_as_asked` - green only. A guess
    # that passed is saved that night - "not complete" - and runs as saved the next.)
    line = f"{sys.executable} check.py"
    guess(monkeypatch, line)
    client, _model, pid, cid, run_id = evening(
        make_client, repo, [edit(), text("one done")], plan=ONE, lead_work="itself"
    )
    wait_run(client, cid, run_id)
    if kind == "saved":
        saved(client, pid, line)
    assert go_away(client, cid).status_code == 200
    (job,) = ended(client, pid)["jobs"]
    assert job["branch"]["checks"] == ("green" if kind == "saved" else "not complete"), job
    _snap, (rows,) = job_rows(client, job)
    assert (rows[0]["state"], rows[0]["guessed"]) == ("passed", kind == "guess"), rows
