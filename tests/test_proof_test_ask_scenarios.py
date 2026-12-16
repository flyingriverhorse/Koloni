"""Kanıtlı bitiş S2: a turn's Checked section names the new tests and a test it removed. Since
0.1.14 no turn is asked for a test at its end (A test for the change is gone): an agent that writes
and runs code is told, with the tests near its change, to add or update a test or say why none
fits; the Orchestrator that the main check is its run_checks (0.2.0: no answer's end checks)."""

import pytest
from sqlalchemy import select

from app.agent.words import CHECKS_YOURS, OWN_TESTS
from app.checked.checks_now import NOT_CHECKED_ASKED
from app.db.models import Agent, FileChange, Run
from app.workspace.changes import DELETED_SHA
from tests.fakes import ScriptedExecutor
from tests.test_agent_writes import write
from tests.test_chat_flow import text
from tests.test_proof_end_scenarios import OWN, PASS, asked, begin, checked, texts
from tests.test_spawn import spawn

pytestmark = pytest.mark.no_po  # (the Scout's own request would take a scripted step)

ASKED = "Not the end yet: a.py changed and no test did."  # (the ask of before 0.1.14)
TEST_A = "def test_a():\n    assert True\n"


def asked_for_a_test(model) -> int:
    """How often the Orchestrator was asked for a test, in its last request."""
    return sum(
        str(m.get("content")).startswith(ASKED) for m in model.calls[-1] if m["role"] == "user"
    )


def test_a_change_without_a_test_is_not_asked_for_one(make_client, wait_run, project_dir):
    # (0.1.14: whatever Settings saved for the box - an old project's "test": true too)
    executor = ScriptedExecutor([PASS])
    client, model = make_client(
        [write("a.py", "x = 1\n"), asked(), text("done")], executor=executor
    )
    cid, run_id = begin(client, project_dir, check_command="python check.py")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert asked_for_a_test(model) == 0 and len(model.calls) == 3
    assert texts(snap)[0] == "Tests passed: python check.py - 4 passed in 0.1s"


def test_a_turn_with_a_test_changed_is_not_asked(make_client, wait_run, project_dir):
    executor = ScriptedExecutor([PASS])
    client, model = make_client(
        [write("a.py", "x = 1\n"), write("tests/test_a.py", TEST_A, "w2"), asked(), text("done")],
        executor=executor,
    )
    cid, run_id = begin(client, project_dir, check_command="python check.py")
    snap = wait_run(client, cid, run_id)
    assert asked_for_a_test(model) == 0 and len(model.calls) == 4
    assert texts(snap)[-1] == "New tests: tests/test_a.py"


def deletes(client, project_dir, path):
    """A step that deletes a file of the project, recorded as a CLI with tools of its own records
    a deletion (KOLONİ's own tools delete none), then answers."""

    async def deleted(_on_delta):
        with client.app.state.session_factory() as session:
            run = session.scalar(select(Run).order_by(Run.created_at.desc()).limit(1))
            lead = session.scalar(select(Agent).where(Agent.run_id == run.id, Agent.depth == 0))
            before = (project_dir / path).read_text(encoding="utf-8")
            session.add(
                FileChange(
                    run_id=run.id,
                    agent_id=lead.id,
                    path=path,
                    kind="delete",
                    before_content=before,
                    after_content="",
                    after_sha=DELETED_SHA,
                    status="applied",
                )
            )
            session.commit()
        (project_dir / path).unlink()
        return asked("k0")  # (then run_checks)

    return deleted


def test_a_deleted_test_file_is_a_fact_note(make_client, wait_run, project_dir):
    (project_dir / "tests").mkdir()
    (project_dir / "tests" / "test_old.py").write_text(TEST_A, encoding="utf-8")
    executor = ScriptedExecutor([PASS])
    client, model = make_client([write("a.py", "x = 1\n")], executor=executor)
    model.steps += [deletes(client, project_dir, "tests/test_old.py"), text("done")]
    cid, run_id = begin(client, project_dir, check_command="python check.py")
    snap = wait_run(client, cid, run_id)
    rows = [(row["state"], row["text"]) for row in checked(snap)]
    assert ("note", "Test file removed: tests/test_old.py") in rows, rows
    assert not any(state == "failed" for state, _text in rows), rows


def old_off(client, cid=None) -> None:
    """After a change saved at Nothing - and a chat's own "off" - as an old database keeps them:
    gone in 0.2.0, read by nothing."""
    from app.db.models import Conversation
    from app.db.settings_models import app_settings

    with client.app.state.session_factory() as session:
        app_settings(session).after_change = "nothing"
        if cid is not None:
            session.get_one(Conversation, cid).after_change = "off"
        session.commit()


@pytest.mark.parametrize("chat_off", [False, True])
def test_where_nothing_or_off_was_saved_the_lead_is_told_and_nothing_asked(
    make_client, wait_run, project_dir, chat_off
):
    client, model = make_client(
        [write("a.py", "x = 1\n"), text("done")], executor=ScriptedExecutor([])
    )
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    old_off(client, cid if chat_off else None)
    level = client.patch(
        f"/api/conversations/{cid}",
        json={"permission_mode": "full_auto", "lead_hands_code": False},
        headers=OWN,
    )
    assert level.status_code == 200, level.text
    run_id = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}).json()[
        "run"
    ]["id"]
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed" and asked_for_a_test(model) == 0
    assert texts(snap) == [NOT_CHECKED_ASKED]
    assert all(CHECKS_YOURS in str(call[0]["content"]) for call in model.calls)


def test_the_lead_is_told_what_koloni_checks_at_every_step(make_client, wait_run, project_dir):
    client, model = make_client(
        [write("a.py", "x = 1\n"), text("done")], executor=ScriptedExecutor([PASS])
    )
    cid, run_id = begin(client, project_dir, check_command="python check.py")
    wait_run(client, cid, run_id)
    systems = [str(call[0]["content"]) for call in model.calls]
    assert len(systems) == 2 and all(CHECKS_YOURS in one for one in systems)
    assert len(set(systems)) == 1  # (the same words at every step: the cache's prefix holds)


def test_a_coder_is_told_to_run_nearby_tests(make_client, wait_run, project_dir):
    client, model = make_client(
        {
            "Lead": [spawn("Coder", "fix it"), text("done")],
            "Coder": [write("calc.py", "x = 1\n"), text("fixed")],
        },
        executor=ScriptedExecutor([PASS]),
    )
    cid, run_id = begin(client, project_dir, check_command="python check.py")
    wait_run(client, cid, run_id)
    # (and, since 0.1.14, to add or update a test for its change - A test for the change's ask gone)
    assert OWN_TESTS in str(model.calls_of["Coder"][0][0]["content"])
    assert "add or update a test for it" in OWN_TESTS
    assert OWN_TESTS not in str(model.calls_of["Lead"][0][0]["content"])


def test_a_coder_is_told_to_run_nearby_tests_where_settings_once_said_nothing(
    make_client, wait_run, project_dir
):
    client, model = make_client(
        {
            "Lead": [spawn("Coder", "fix it"), text("done")],
            "Coder": [write("calc.py", "x = 1\n"), text("fixed")],
        },
        executor=ScriptedExecutor([]),
    )
    old_off(client)
    cid, run_id = begin(client, project_dir)
    wait_run(client, cid, run_id)
    assert OWN_TESTS in str(model.calls_of["Coder"][0][0]["content"])


@pytest.mark.skipif(__import__("shutil").which("git") is None, reason="git is not installed")
def test_a_test_a_command_deleted_is_said_removed(make_client, wait_run, project_dir, monkeypatch):
    from app.checked import proof
    from tests.fakes import Script
    from tests.test_proof_end_scenarios import _Deletes, _git_project, run

    # (CL-329 G: no Checked section, no "Test removed" - the command's deletion was unseen)
    (project_dir / "test_b.py").write_text("def test_b():\n    pass\n")
    _git_project(project_dir, monkeypatch)
    executor = _Deletes([Script(["\n"]), PASS])
    client, _model = make_client([run("python rm.py"), asked(), text("done")], executor=executor)
    cid, run_id = begin(client, project_dir, check_command="python check.py")
    rows = texts(wait_run(client, cid, run_id))
    assert proof.UNRECORDED.format(command="test_b.py - python rm.py") in rows, rows
    assert proof.TEST_REMOVED.format(files="test_b.py") in rows, rows
