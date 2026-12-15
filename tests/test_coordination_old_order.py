"""Parked here unchanged (K3a piece 2), in 0.1.13's order - the suite's switch still off in this
module - while a finding of the new order is open: a waiting branch the Orchestrator's take_in
merges (`_merge_waiting`) has its worktree removed and its branch deleted (`_branch_in` ->
`_kept_branch_gone` -> `git.drop_branch`) after the one way in (`_way_in`) is let go, where 0.1.13's
own merge (`_merge_branch`) drops them under it - "git's lock on the repository would fail it beside
another team's merge". Moves back into `tests/test_coordination.py` once decided."""

from app.agent import AgentRunner
from tests.test_chat_flow import text
from tests.test_dal_takim import on_branch, repo  # noqa: F401  (a fixture)
from tests.test_spawn import step
from tests.test_take_in_scenarios import LONG, edit, needs_git


@needs_git
def test_a_merged_branch_and_its_worktree_go_while_no_other_merge_writes(
    make_client,
    wait_run,
    repo,
    monkeypatch,  # noqa: F811
):
    held: list[bool] = []
    real = AgentRunner._drop_copy

    def drop_copy(self, owner, became="discarded"):
        if getattr(self._copies.get(owner), "branch", None):  # (a branch's worktree goes)
            held.extend(lock.locked() for lock in self._merging_in.values())
        return real(self, owner, became)

    monkeypatch.setattr(AgentRunner, "_drop_copy", drop_copy)
    client, cid, run_id = on_branch(
        make_client, repo, [step(edit("two", "TWO-agent")), text("A done")]
    )
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert [m["status"] for m in snap["merges"]] == ["applied"]
    # (git's `worktree remove` and `branch -D` of one team never meet another team's merge)
    assert held and all(held)
