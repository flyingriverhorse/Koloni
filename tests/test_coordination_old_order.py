"""Parked here unchanged (K3a piece 2), in 0.1.13's order - the suite's switch still off in this
module - while a finding of the new order is open: a waiting branch the Orchestrator's take_in
merges (`_merge_waiting`) has its worktree removed and its branch deleted (`_branch_in` ->
`_kept_branch_gone` -> `git.drop_branch`) after the one way in (`_way_in`) is let go, where 0.1.13's
own merge (`_merge_branch`) drops them under it - "git's lock on the repository would fail it beside
another team's merge". Moves back into `tests/test_coordination.py` once decided.

And, pinned here until that code goes (no finding): a branch's merge brings what it took into the
plain copies at work beside it (`_into_copies`, from `_merge_waiting` too); nothing else pins it."""

from app.agent import AgentRunner
from tests.conftest import Gate
from tests.test_chat_flow import text
from tests.test_claim_scenarios import calls, setup, write
from tests.test_dal_takim import on_branch, repo, run  # noqa: F401  (a fixture)
from tests.test_parallel import until
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import LINES, LONG, edit, lines, needs_git


def read(path, id="r"):
    return call("read_file", {"path": path}, id)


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


def branch_and_copy(make_client, repo, coder, coder_2):  # noqa: F811
    """A Lead that opens a Coder on a branch `koloni/fix` and a Coder 2 in a copy at once, in a
    repository with `lines.txt` committed, at Full auto: the client, the chat's and run's ids."""
    (repo / "lines.txt").write_bytes(LINES.encode())
    run(repo, "add", "-A")
    run(repo, "commit", "-qm", "lines")
    lead = [
        step(
            call("spawn_agent", {"role": "Coder", "task": "fix two", "on_branch": "fix"}, "s1"),
            call("spawn_agent", {"role": "Coder", "task": "write notes"}, "s2"),
        ),
        text("done"),
    ]
    client, _model, cid, run_id = setup(
        make_client, repo, {"Lead": lead, "Coder": coder, "Coder 2": coder_2}
    )
    return client, cid, run_id


@needs_git
def test_a_copy_gets_what_a_branchs_merge_brought(make_client, wait_run, repo):  # noqa: F811
    first, second = Gate(), Gate()
    client, cid, run_id = branch_and_copy(
        make_client,
        repo,
        [step(edit("two", "TWO-branch")), first.step(text("A done"))],
        [step(write("notes.txt", "b\n")), second.step(step(read("lines.txt"))), text("B done")],
    )
    first.wait_partial()
    second.wait_partial()  # (the Coder 2's copy is made: it wrote its notes there)
    first.release()
    until(client, cid, lambda s: [m["status"] for m in s["merges"]] == ["applied"], timeout=LONG)
    second.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    ((status, said),) = calls(snap, "Coder 2", "read_file")
    assert status == "succeeded" and "TWO-branch" in said
    # (its own notes go in by themselves: nothing of the merge is the Coder 2's to take in)
    assert sorted(m["status"] for m in snap["merges"]) == ["applied", "applied"]
    assert (repo / "notes.txt").read_text() == "b\n" and lines(repo)[1] == "TWO-branch"
