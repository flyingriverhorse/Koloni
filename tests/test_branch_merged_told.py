"""A branch KOLONİ merged by itself, told to the agent's opener (live, 11 Dec 2026: at Full auto the
Coder's report said its branch was "unmerged" - true when it wrote it - and the Lead told the user
the change waited for their review after KOLONİ had merged it and deleted the branch)."""

from pathlib import Path

from tests.conftest import Gate
from tests.test_chat_flow import text
from tests.test_claim_scenarios import calls, write
from tests.test_dal_takim import on_branch, repo, runtime  # noqa: F401  (fixtures)
from tests.test_spawn import step
from tests.test_take_in_scenarios import (
    LINES,
    LONG,
    OWN,
    card,
    edit,
    lines,
    needs_git,
    of,
    own_test,
    root_runs,
)
from tests.test_take_in_scenarios import git as git_in

pytestmark = needs_git


def told(snap):
    ((_status, said),) = calls(snap, "Lead", "spawn_agent")
    return said


def test_at_full_auto_the_lead_is_told_its_branch_went_in_after_the_agents_report(
    make_client, wait_run, repo
):
    client, cid, run_id = on_branch(
        make_client,
        repo,
        [step(edit("two", "TWO-agent")), own_test("TWO-agent"), text("Work is unmerged")],
        project=root_runs(),
    )
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = snap["merges"]
    assert merge["status"] == "applied" and lines(repo)[1] == "TWO-agent"
    merged = (
        f"KOLONİ merged koloni/fix into main by itself (commit {merge['commit']['sha'][:7]}): "
        "its changes are in the project now, not waiting for the user, and the branch is gone."
    )
    said = told(snap)
    assert merged in said and said.index("Work is unmerged") < said.index(merged), said


def test_a_branch_that_brings_nothing_is_merged_with_no_commit_named(make_client, wait_run, repo):
    """k-metin-geri, the merge by itself: the user committed the agent's very change on main while
    it worked; the squash brings nothing - neither the card nor the opener names a commit (HEAD is
    the user's own, never the work's to revert)."""
    held = Gate()
    client, cid, run_id = on_branch(
        make_client,
        repo,
        [step(edit("two", "TWO-agent")), own_test("TWO-agent"), held.step(text("A done"))],
        project=root_runs(),
    )
    held.wait_partial()
    # (the user makes the agent's very files on main: its line, and its test as its worktree has it)
    tree = git_in(repo, "worktree", "list", "--porcelain").split("worktree ")[2].splitlines()[0]
    (repo / OWN).write_bytes((Path(tree) / OWN).read_bytes())
    (repo / "lines.txt").write_bytes(LINES.replace("two", "TWO-agent").encode())
    git_in(repo, "add", "-A")
    git_in(repo, "commit", "-q", "-m", "the user's own")
    users = git_in(repo, "rev-parse", "HEAD")
    held.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = snap["merges"]
    assert merge["status"] == "applied" and git_in(repo, "rev-parse", "HEAD") == users, merge
    assert merge["commit"]["sha"] is None and merge["commit"]["holds"] is None, merge["commit"]
    said = told(snap)
    assert users[:7] not in said and "(commit " not in said, said
    assert "brought nothing new" in said, said


def test_where_only_part_went_in_the_lead_is_not_told_all_of_it_did(make_client, wait_run, repo):
    (repo / ".gitignore").write_text(".venv/\nlocal.cfg\n")
    (repo / "local.cfg").write_text("the user's\n")
    client, cid, run_id = on_branch(
        make_client,
        repo,
        [
            step(write("local.cfg", "agent's\n")),
            step(edit("two", "TWO-agent", "e2")),
            own_test("TWO-agent"),
            text("A done"),
        ],
        project=root_runs(),
    )
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = snap["merges"]
    assert merge["status"] == "applied" and of(merge, "local.cfg")["state"] == "refused"
    said = told(snap)
    assert "into main by itself (commit " in said, said
    assert "its changes are in the project" not in said, said
    assert "its changes but those said next are in the project now" in said, said
    assert said.index("by itself") < said.index("were not applied to the project: local.cfg")


def test_a_branch_merged_on_the_users_card_is_not_said_to_have_gone_in_by_itself(
    make_client, wait_run, repo
):
    client, cid, run_id = on_branch(
        make_client,
        repo,
        [step(edit("two", "TWO-agent")), text("A done")],
        permission_mode="auto_edit",
    )
    merge = card(client, cid)
    assert lines(repo)[1] == "two"  # (it waits on its card: nothing went in by itself)
    assert client.post(f"/api/merges/{merge['id']}/approve").status_code == 200
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert [m["status"] for m in snap["merges"]] == ["applied"]
    said = told(snap)
    assert "A done" in said and "by itself" not in said, said
