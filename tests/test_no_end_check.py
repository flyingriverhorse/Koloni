"""0.2.0 (T7): no answer ends in KOLONİ's end check. Whatever started the work - the user's message,
an approved plan, a decision's Change and redo or its Change applied later, Not done's Allow, a
To-do card's work, a folder that is no git repository - the Orchestrator's change is left as it
wrote it and no test runs unless run_checks is called. Old records of the end check (Checked rows
of rounds and held work, a Fix-it message) still open, as plain history; an old Fix rounds setting
still loads."""

import shutil

import pytest

from app.api.conversations import new_turn
from app.checked import proof
from app.db.models import Message, Run
from app.db.settings_models import AppSettings
from app.todo import topics
from tests.conftest import OWN
from tests.fakes import ScriptedExecutor
from tests.test_agent_writes import write
from tests.test_chat_flow import text
from tests.test_proof_drop_scenarios import committed
from tests.test_proof_end_scenarios import begin

pytestmark = pytest.mark.no_po

PYTEST = "python -m pytest -q"

# How each kind of answer is started (as its route starts it): None - the user's own message.
KINDS = {
    "a page message": None,
    "a plan's work": {"users_click": True},  # (`start_work`)
    "a redo": {"users_click": True},  # (`nights.redo`)
    "a Change applied later": {},  # (`api.decisions.noted_change`: KOLONİ's message)
    "an Allow": {},  # (`api.decisions.not_done_said`)
    "a To-do card's work": {"task_id": "t"},  # (an old story / To-do turn)
    "a folder that is no git repository": None,
}


def started_as(client, cid, fields: dict) -> str:
    """A turn of chat `cid` started as KOLONİ starts that kind: its run's id."""
    state = client.app.state
    with state.session_factory() as session:
        topic, _ = topics.for_message(session, cid, "go on")
        run, _ = new_turn(session, cid, topic.id, "go on", **fields)
        session.commit()
        run_id = run.id

    async def go():
        state.runner.start(run_id)

    client.portal.call(go)
    return run_id


@pytest.mark.parametrize("kind", list(KINDS))
def test_no_turn_runs_an_end_check(make_client, wait_run, project_dir, kind):
    git = kind != "a folder that is no git repository"
    if git:
        if shutil.which("git") is None:
            pytest.skip("git is not installed")
        (project_dir / "README.md").write_text("hi\n", encoding="utf-8")
        committed(project_dir)
    fields = KINDS[kind]
    first = [] if fields is None else [text("hello")]
    executor = ScriptedExecutor([])  # (a command started would find no script: it must not)
    client, _model = make_client(
        [*first, write("a.py", "x = 1\n"), text("done")], executor=executor
    )
    cid, run_id = begin(client, project_dir, check_command=PYTEST)
    if fields is not None:
        wait_run(client, cid, run_id)
        run_id = started_as(client, cid, fields)
    snap = wait_run(client, cid, run_id)
    assert (project_dir / ".git").exists() is git  # (the folder is what the case says)
    turn = next(one for one in snap["runs"] if one["id"] == run_id)
    assert turn["status"] == "completed", turn["error"]
    assert executor.started == []  # (no test ran: run_checks was not called)
    assert (project_dir / "a.py").read_text(encoding="utf-8") == "x = 1\n"  # (as it wrote it)
    rows = [
        row
        for m in snap["messages"]
        if m["role"] == "checked" and m["run_id"] == run_id
        for row in m["checked"]
    ]
    assert all(row["kind"] == "not_checked" for row in rows), rows
    assert all(row["state"] not in ("failed", "running") for row in rows), rows


def test_old_settings_with_fix_rounds_load(make_client):
    client, _model = make_client([])
    for old in (3, None):  # (None: "until it passes", as 0.1.x saved it)
        with client.app.state.session_factory() as session:
            row = session.get(AppSettings, 1)
            assert row is not None
            row.fix_rounds = old
            session.commit()
        got = client.get("/api/settings")
        assert got.status_code == 200, got.text
        assert "fix_rounds" not in got.json()


OLD_ROWS = [  # (as 0.1.x wrote them: `proof.row` with an end check's kinds and codes)
    proof.row("tests", "failed", "Tests failed: pytest -q - 1 failed", PYTEST),
    proof.row("rounds", "failed", "Sent back to fix: round 1"),
    {
        **proof.row(
            "not_taken", "failed", "Not taken in: its tests still fail - you decide (Fix it)"
        ),
        "merge_id": "m-old",
        "question": "Fix it?",
        "reason": "on_hold",
    },
    proof.row("review", "passed", "Reviewed: nothing to fix"),
    proof.row("kinds", "failed", "Lint: 2 problems (held)", reason="kinds"),
    proof.row(
        "tests",
        "failed",
        "You asked that the tests be left alone: they still fail",
        PYTEST,
        "left_alone",
    ),
    proof.row(
        "rounds", "failed", "Not a pass: a fix round put a.py back as it was", reason="undone"
    ),
    {
        **proof.row("tests", "running", f"Full tests running: {PYTEST}", PYTEST),
        "started_at": "2026-12-01T10:00:00+00:00",
    },
]
OLD_PASSES = [
    {
        "n": 1,
        "kind": "check",
        "tests": "failed",
        "looks": [{"agent_id": "a-old", "role": "Reviewer", "verdict": "FIX"}],
        "why": "tests fail",
        "sent": "fix",
        "fixers": ["a-fixer"],
    }
]


def test_an_old_chat_with_end_check_records_opens(make_client, wait_run, project_dir):
    """A chat of 0.1.x: an answer whose end check sent the work back, held it ("Not taken in"),
    and the user's Fix it after it. It opens; its rows are history, and nothing offers Fix it."""
    client, _model = make_client([text("hello")])
    cid, run_id = begin(client, project_dir)
    wait_run(client, cid, run_id)
    with client.app.state.session_factory() as session:
        session.add(
            Message(
                conversation_id=cid,
                run_id=run_id,
                role="checked",
                content="",
                blocks={"rows": OLD_ROWS, "passes": OLD_PASSES},
            )
        )
        fix = Run(conversation_id=cid, status="completed", users_click=True)
        session.add(fix)
        session.flush()
        session.add(
            Message(
                conversation_id=cid,
                run_id=fix.id,
                role="user",
                content="Fix it: the last turn's work was not taken in: its tests still fail.",
            )
        )
        session.commit()
    snap = client.get(f"/api/conversations/{cid}", headers=OWN)
    assert snap.status_code == 200, snap.text
    (checked,) = [m for m in snap.json()["messages"] if m["role"] == "checked"]
    assert [row["text"] for row in checked["checked"]] == [row["text"] for row in OLD_ROWS]
    assert fix.id in [one["id"] for one in snap.json()["runs"]]
    assert client.post(f"/api/runs/{run_id}/held/fix", json={}, headers=OWN).status_code in (
        404,
        405,
    )  # (the route is gone)
