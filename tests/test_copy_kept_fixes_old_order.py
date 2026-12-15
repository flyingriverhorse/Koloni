"""Parked here unchanged (K3a piece 2), in 0.1.13's order - the suite's switch still off in this
module: KOLONİ's own take-in of a plain copy (`_merge`, whose `_record_merge` fault keeps the copy
and shows its card at once) still runs today - a candidate's winner into a lead that works in the
project, a named branch git refuses - and an old card's Take in all does not reach
`_record_merge`. Pinned here until that path goes; then it goes with it."""

from app.agent import AgentRunner
from app.workspace import copies
from tests.test_chat_flow import text
from tests.test_claim_scenarios import write
from tests.test_copy_scenarios import files, one
from tests.test_spawn import step


def test_a_copy_kept_by_an_error_is_shown_at_once_as_it_is_after_a_restart(
    make_client, wait_run, project_dir, monkeypatch
):
    """The copy and what it was made from are in hand: its card is not only to discard."""

    def record(self, *given):
        raise RuntimeError("the database is locked")

    monkeypatch.setattr(AgentRunner, "_record_merge", record)
    client, model, cid, run_id = one(
        make_client,
        project_dir,
        [step(write("AGENTS.md", "A")), text("A done")],
        permission_mode="auto_edit",
    )
    snap = wait_run(client, cid, run_id)
    (card,) = snap["merges"]
    assert card["status"] == "kept" and files(card) == {"AGENTS.md": "ready"}
    assert "+A" in card["files"][0]["diff"]
    assert client.post(f"/api/merges/{card['id']}/approve").status_code == 200
    snap = client.get(f"/api/conversations/{cid}").json()
    assert snap["merges"][0]["status"] == "applied"
    assert (project_dir / "AGENTS.md").read_text(encoding="utf-8") == "A"
    assert [f["status"] for f in snap["file_changes"]] == ["applied"]
    assert (
        not copies.folder(client.app.state.settings.runtime_root)
        .joinpath(card["agent_id"])
        .exists()
    )
