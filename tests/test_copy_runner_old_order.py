"""Parked here (K3a piece 2), in 0.1.13's order - the suite's switch still off in this module.

Not a finding: KOLONİ's own take-in of a plain copy (`_merge`, whose `_record_merge` fault keeps the
copy) still runs - a candidate's winner into a lead that works in the project, a named branch git
refuses -, and an old card's Take in all does not reach `_record_merge`: pinned here until that path
goes.

(K-yeni-duzen: the five on a worktree that cannot be read, a folder that could not be deleted and a
Stop's leftover went - the first three to `tests/test_copy_runner.py` on a branch card, the other two
pinned by `tests/test_yeni_duzen.py`'s
`test_a_worktree_folder_that_could_not_be_deleted_does_not_keep_the_agent_from_a_new_branch` and
`test_a_worktree_a_stop_left_with_no_card_goes_at_the_next_start`.)
"""

from app.agent import AgentRunner
from tests.test_chat_flow import text
from tests.test_claim_scenarios import write
from tests.test_copy_runner import here
from tests.test_copy_scenarios import one
from tests.test_spawn import step


def test_a_fault_while_the_changes_are_put_on_record_keeps_the_copy_without_its_links(
    make_client, wait_run, project_dir, monkeypatch
):
    (project_dir / "node_modules" / "pkg").mkdir(parents=True)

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
    copy = here(client, snap)
    assert (copy / "AGENTS.md").read_text(encoding="utf-8") == "A"  # not thrown away
    assert not (copy / "node_modules").exists()  # and leads nowhere
    assert (project_dir / "node_modules" / "pkg").is_dir()
    assert not (project_dir / "AGENTS.md").exists()
    (merge,) = snap["merges"]
    assert merge["status"] == "kept" and merge["kept_in"] == str(copy)
    assert [f["status"] for f in snap["file_changes"]] == ["in_copy"]
    assert snap["claims"] == []
