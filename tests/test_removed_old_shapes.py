"""0.2.0 (the owner's rule of 11 Dec 2026): KOLONİ's own readers of slides, diagrams, data and Word
files, the accessibility read of Pages, the live try and A test for the change are gone. What a
database or a folder kept from before still loads - the removed part ignored, or shown as the text
it was. Each record below is in the shape the code before the removal wrote it, as literals (the
code that wrote them is gone)."""

import pytest

from app.agent.risk_judge_mixin import JUDGE_OFF
from app.db.models import Command, Message, Run
from app.db.session import make_engine, make_session_factory, upgrade_db
from app.db.settings_models import app_settings
from tests.fakes import Script
from tests.keyed import OWN
from tests.test_agent_commands import cmd
from tests.test_chat_flow import text
from tests.test_decisions import chat, seed
from tests.test_judge_scenarios import RULE, begin, judging  # noqa: F401  (a fixture)


def row(kind, state, text, command=None):
    """A Checked row as the code before 0.2.1 wrote it (`proof.row`)."""
    return {"kind": kind, "state": state, "text": text, **({"command": command} if command else {})}


# A Checked section of 0.1.13, each row as `proof.row` wrote it: a deck's empty slide that went to a
# fix round, a diagram and a notebook, a page's accessibility, the live try and its Tester, the
# test ask's two rows, and the closing row of a kind's check that still failed.
OLD_ROWS = [
    row("slides", "failed", "deck.pptx: slide 2 is empty"),
    row("diagram", "passed", "flow.drawio: 3 edges, 4 shapes, all connected"),
    row("data", "note", "a.ipynb: not re-run: KOLONİ does not run notebooks"),
    row("ui", "failed", "index.html: 1 images without alt text at 375, 768, 1280 px - a.png"),
    row("try", "passed", "Tried python 'bin/tool.py' --help: exit 0, 12 lines"),
    row("try", "failed", "Tried: Tester (Local · m) on http://127.0.0.1:5173 - HOLD, x"),
    row("finding", "note", "Blocking: the button does nothing"),
    row("test", "note", "No new test: the Orchestrator said “a settings change”"),
    row("test", "note", "Not checked: a test for the change switched off in Settings"),
    {**row("rounds", "failed", "Still failing after 2 fix rounds"), "reason": "kinds"},
]


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "old.db"
    upgrade_db(path)
    engine = make_engine(path)
    yield make_session_factory(engine)
    engine.dispose()


def test_check_kinds_are_no_setting_now(client):
    # (its column is gone since 0235: `test_migration_0235`)
    shown = client.get("/api/settings")
    assert shown.status_code == 200 and "check_kinds" not in shown.json(), shown.text
    sent = client.patch("/api/settings", json={"check_kinds": {"config": False}}, headers=OWN)
    assert sent.status_code == 422  # (no switch to send)


@pytest.mark.parametrize(("field", "value"), [("teams", []), ("teams_mode", "none")])
def test_a_chats_or_a_projects_teams_from_a_page_left_open_are_refused_by_name(
    client, tmp_path, field, value
):
    # (0.2.1: recipes and teams are gone - a 422 naming the field, never a 200 that wrote nothing)
    pid, cid = chat(client, tmp_path / "a")
    for url in (f"/api/conversations/{cid}", f"/api/projects/{pid}"):
        sent = client.patch(url, json={field: value}, headers=OWN)
        assert sent.status_code == 422 and field in sent.text, (url, sent.text)


def test_an_old_checked_section_still_shows(client, tmp_path):
    _pid, cid = chat(client, tmp_path / "a")
    with client.app.state.session_factory() as session:
        run = Run(conversation_id=cid, status="completed")
        session.add(run)
        session.flush()
        held = Message(
            conversation_id=cid,
            run_id=run.id,
            role="checked",
            content="",
            blocks={"rows": OLD_ROWS},
        )
        session.add(held)
        session.commit()
    shown = client.get(f"/api/conversations/{cid}")
    assert shown.status_code == 200
    (checked,) = [one for one in shown.json()["messages"] if one["role"] == "checked"]
    assert "checked" not in checked  # (0.2.1: served as a message of its role, its rows not)


# --- 0.2.0, step 5 (S3): the fix ladder is gone -------------------------------------------------

# A Checked section the ladder wrote: its rows with their reason codes (a code it alone set is
# unknown now) and a pass of a stronger tier, with its diagnosis and tier.
LADDER_ROWS = [
    row("tests", "failed", "Tests failed: pytest -q - 1 failed, 3 passed", "pytest -q"),
    row("stronger", "note", "Handed to big-model (Strongest) after 2 rounds by quick"),
    {
        **row("stronger", "failed", "Not a pass: big-model changed a test without leave"),
        "command": "pytest -q",
        "reason": "touched",
    },
    {
        **row("rounds", "failed", "Still failing after rounds by quick and big-model"),
        "reason": "still",
    },
    {**row("not_taken", "failed", "Not taken in: on hold"), "reason": "on_hold"},
]
LADDER_PASSES = [
    {
        "n": 1,
        "kind": "check",
        "tests": "failed",
        "looks": [],
        "why": "tests fail",
        "sent": "fix",
        "fixers": [],
    },
    {
        "n": 2,
        "kind": "stronger",
        "tests": "failed",
        "looks": [],
        "why": "tests fail",
        "sent": "fix",
        "fixers": [],
        "diagnosis": "a1",
        "tier": "strongest",
    },
]


@pytest.mark.no_po
@pytest.mark.judge
def test_with_the_judge_off_a_delete_a_saved_line_names_runs_unjudged(
    judging, wait_run, project_dir
):
    # (0.2.0's Check what I said first box did nothing with the judge off - its column went in
    # 0235 - 0.2.1: no card, the line runs unjudged, its row saying so; no model is asked)
    client, _lead, judge, executor = judging([cmd("rm -rf build"), text("done")], [], [Script([])])
    with client.app.state.session_factory() as session:
        app_settings(session).full_auto_judge = False
        session.commit()
    _pid, cid, run_id = begin(client, project_dir, "tidy up", rules=RULE)
    (ran,) = wait_run(client, cid, run_id)["commands"]
    assert ran["status"] == "exited" and len(executor.started) == 1 and judge.calls == [], ran
    assert (ran["judged"]["verdict"], ran["judged"]["why"]) == ("off", JUDGE_OFF), ran


def test_old_records_of_the_words_check_load_on_a_chat(client, tmp_path):
    # (a "said" card with its `action`, kept from before 0.2.0, and the check's "words" records)
    pid, cid = chat(client, tmp_path / "a")
    ids = seed(client, pid, cid)
    with client.app.state.session_factory() as session:
        ran = session.get_one(Command, ids["ran"])
        said = {"kind": "said", "verdict": "ask", "quote": "Push it.", "source": "message"}
        one = Command(
            run_id=ran.run_id,
            agent_id=ran.agent_id,
            command="git push",
            location="host",
            status="proposed",
            timeout_seconds=60,
            judged={**said, "model": "", "action": "push"},
        )
        session.add(one)
        session.commit()
        old = one.id
    shown = client.get(f"/api/conversations/{cid}")
    assert shown.status_code == 200, shown.text
    judged = {row["id"]: row["judged"] for row in shown.json()["commands"]}
    assert judged[old]["kind"] == "said" and "action" not in judged[old], judged[old]
    assert judged[ids["ran"]]["kind"] == "words" and judged[ids["ran"]]["verdict"] == "run"


def test_an_old_checked_row_with_a_ladder_reason_reads(client, tmp_path):
    _pid, cid = chat(client, tmp_path / "a")
    with client.app.state.session_factory() as session:
        run = Run(conversation_id=cid, status="completed")
        session.add(run)
        session.flush()
        blocks = {"rows": LADDER_ROWS, "passes": LADDER_PASSES}
        session.add(
            Message(conversation_id=cid, run_id=run.id, role="checked", content="", blocks=blocks)
        )
        session.commit()
    shown = client.get(f"/api/conversations/{cid}")
    assert shown.status_code == 200, shown.text
    (checked,) = [one for one in shown.json()["messages"] if one["role"] == "checked"]
    assert "checked" not in checked and "passes" not in checked  # (0.2.1: its rows not served)
