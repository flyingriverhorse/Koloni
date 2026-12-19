"""0.2.0: KOLONİ's own Undo turn and Restore to before are gone - taking work back is git's revert,
which the Orchestrator reaches through the git tool (`test_git_tool_revert`). What stays: a change
row's own Revert, and a chat of before still loads with its Undo-era rows read as they are. Those
rows are written below as literals, in the shape the code before the removal wrote them."""

from app.db.models import Agent, FileChange, Message, Run
from app.workspace import sha256_text
from tests.keyed import OWN
from tests.test_decisions import chat

# A drop the user kept, then put back by Undo turn (0.1.13's `proof_before.PUT_BACK`).
PUT_BACK_ROW = {
    "kind": "tests",
    "state": "failed",
    "text": "Tests went from 48 to 47 (1 removed) - kept as the count at your word - then put back "
    "when the turn was undone",
    "command": "python -m pytest",
}


def old_turn(client, tmp_path, status="reverted"):
    """A chat of before 0.2.0 with one finished turn that changed a.txt ("old" to "new") - its
    change row `status` ("reverted": the turn was undone) - and its Checked section with a count
    put back. (chat, run, change id)."""
    _pid, cid = chat(client, tmp_path / "p")
    (tmp_path / "p" / "a.txt").write_text("new" if status == "applied" else "old", "utf-8")
    with client.app.state.session_factory() as session:
        run = Run(conversation_id=cid, status="completed")
        session.add(run)
        session.flush()
        agent = Agent(run_id=run.id, role_name="Lead", name="Orchestrator", tools=[], depth=0)
        session.add(agent)
        session.flush()
        change = FileChange(
            run_id=run.id,
            agent_id=agent.id,
            path="a.txt",
            kind="modify",
            before_content="old",
            after_content="new",
            before_sha=sha256_text("old"),
            after_sha=sha256_text("new"),
            status=status,
        )
        session.add(change)
        rows = [PUT_BACK_ROW]
        session.add(
            Message(
                conversation_id=cid,
                run_id=run.id,
                role="checked",
                content="",
                blocks={"rows": rows},
            )
        )
        session.commit()
        return cid, run.id, change.id


def test_no_undo_route_is_left(client, tmp_path):
    cid, run_id, _change = old_turn(client, tmp_path)
    for method, path in (
        ("GET", f"/api/runs/{run_id}/undo"),
        ("POST", f"/api/runs/{run_id}/undo"),
        ("GET", f"/api/conversations/{cid}/restore?before={run_id}"),
        ("POST", f"/api/conversations/{cid}/restore?before={run_id}"),
    ):
        # (a POST meets the page's own GET-only fallback where the frontend is built: 405)
        wanted = (404,) if method == "GET" else (404, 405)
        assert client.request(method, path, headers=OWN).status_code in wanted, (method, path)
    paths = client.app.openapi()["paths"]
    assert not [one for one in paths if one.endswith(("/undo", "/restore")) and "/runs/" in one]
    assert "/api/conversations/{cid}/restore" not in paths


def test_an_old_chat_with_undo_era_rows_still_loads_them_as_text(client, tmp_path):
    cid, _run_id, change_id = old_turn(client, tmp_path)
    shown = client.get(f"/api/conversations/{cid}")
    assert shown.status_code == 200, shown.text
    (checked,) = [one for one in shown.json()["messages"] if one["role"] == "checked"]
    assert "checked" not in checked  # (0.2.1: served as a message of its role, its rows not)
    (row,) = shown.json()["file_changes"]
    assert (row["id"], row["status"]) == (change_id, "reverted")


def test_an_old_turns_change_row_still_reverts(client, tmp_path):
    cid, _run_id, change_id = old_turn(client, tmp_path, status="applied")
    done = client.post(f"/api/file-changes/{change_id}/revert", headers=OWN)
    assert done.status_code == 200, done.text
    assert (tmp_path / "p" / "a.txt").read_text("utf-8") == "old"
    assert done.json()["status"] == "reverted"
