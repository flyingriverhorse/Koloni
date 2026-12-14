"""0.1.14, step 5 (S3): nothing repairs by itself. After the Fix rounds are spent with a test still
failing, KOLONİ hands the work to no stronger model - whatever an old "Then a stronger model" said -
and a recipe's work it leaves failing is held: never taken in, "Not taken in", Take in anyway or
Fix it. A fake model and a scripted executor."""

import pytest

from app.db.settings_models import app_settings
from tests.fakes import ScriptedExecutor
from tests.test_agent_writes import write
from tests.test_chat_flow import text
from tests.test_proof_end_scenarios import OWN, checked, failing, texts
from tests.test_spawn import begin, step
from tests.test_team import team  # noqa: F401  (a fixture)
from tests.test_tier_scenarios import WHY, tiered
from tests.test_tier_scenarios import spawn as tier_spawn

pytestmark = pytest.mark.no_po

CHECK = "python check.py"


def begin_at(client, project_dir, project, chat, content="fix it"):
    """A chat in a project set as `project` says, at the chat's `chat` settings, its message sent."""
    from tests.conftest import set_settings
    from tests.test_recipes_scenarios import OWN

    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    set_settings(client, pid, **project)
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    assert client.patch(f"/api/conversations/{cid}", json=chat, headers=OWN).status_code == 200
    posted = client.post(
        f"/api/conversations/{cid}/messages", json={"content": content}, headers=OWN
    ).json()
    return cid, posted["run"]["id"]


def test_no_stronger_model_after_failing_rounds(team, wait_run, project_dir):  # noqa: F811
    """A stronger tier is set on the Models page and the old setting is on: the rounds spent, the
    tests still fail, and no agent more is opened - the work is as the rounds left it."""
    executor = ScriptedExecutor([failing(), failing(), failing()])
    client, _default, _quick = team(
        {
            "Lead": [step(tier_spawn("Coder", "balanced", WHY)), text("done"), text("as it is")],
            "Coder 2": [text("Diagnosis: fix-incomplete - x")],  # (never asked)
        },
        {"Coder": [step(write("a.py", "x = 1\n").tool_calls[0]), text("wrote it")]},
        executor=executor,
    )
    tiered(team, client)
    with client.app.state.session_factory() as session:
        assert app_settings(session).stronger_model  # (the old column, on by default: unread)
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    patched = client.patch(
        f"/api/projects/{pid}", json={"check_command": CHECK, "fix_rounds": 1}, headers=OWN
    )
    assert patched.status_code == 200, patched.text
    cid, run_id = begin(client, project_dir, mode="full_auto", spawn_approval="never")
    snap = wait_run(client, cid, run_id, timeout=60)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert [a["name"] for a in snap["agents"]] == ["Lead", "Coder"]
    rows = texts(snap)
    assert not any(one.startswith(("Handed to", "No stronger")) for one in rows), rows
    assert "Still failing after 1 fix round: you decide (Fix it)" in rows, rows
    assert not any(one["kind"] == "stronger" for one in checked(snap)), rows
    # (the end check once: the round's answer changed nothing - no stronger model's runs after)
    assert [one for one, _cwd in executor.started] == [CHECK]
