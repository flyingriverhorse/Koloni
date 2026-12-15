"""Six tests of `test_branch_snapshot_review` left on the old order (conftest's switch: no take_in)
as they were (K3a, finding F10's family): under take_in a pull-request project's kept card carries
none of the notes these pin before the user's Merge - `PR_UNPUSHED` ("you have 1 commit ... not on
GitHub", also "in your worktree ..."), the copied-under-another-name and stash / detached-commit
warnings - the wait for them times out with the card "kept" and its note None. The commands the
agent ran are still asked as before; the card's warning is what is missing.
"""

import pytest

from app.agent import NOT_IN_BRANCH, PR_SNAPSHOT, PR_UNPUSHED
from tests import test_dal_takim
from tests.conftest import Gate
from tests.test_branch_snapshot import needs_merge_base
from tests.test_branch_snapshot_review import (
    SHARED_LINES,
    copy_like,
    detached,
    other_worktree,
    pr_card,
    private,
    stashed,
    users_wt,
    worktree_of,
)
from tests.test_chat_flow import text
from tests.test_dal_takim import on_branch, pr_run, pushed_main, run
from tests.test_parallel import until
from tests.test_spawn import step
from tests.test_take_in_scenarios import LONG, edit, needs_git

pytestmark = needs_git
repo, github = test_dal_takim.repo, test_dal_takim.github


@needs_merge_base
def test_with_commits_of_yours_not_on_github_full_auto_asks_before_a_pull_request(
    make_client, wait_run, repo, github
):
    bare, _log = github

    def meanwhile():  # (theirs up, then one more not pushed - nothing of it on the branch)
        pushed_main(repo)
        private(repo, "mine.txt")

    client, cid, run_id = pr_run(make_client, repo, meanwhile)
    merge = until(
        client,
        cid,
        lambda s: (((s["merges"] or [{}])[0].get("branch") or {}).get("note") or "").startswith(
            "you have"
        ),
        timeout=LONG,
    )["merges"][0]
    assert merge["branch"]["note"] == PR_UNPUSHED.format(commits="1 commit", where="origin")
    assert merge["status"] == "pending" and run(bare, "for-each-ref", "refs/heads/koloni/") == ""
    assert client.post(f"/api/merges/{merge['id']}/approve", json={"shown": {}}).status_code == 200
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["merges"][0]["commit"]["state"] == "pull_request"
    pushed = run(bare, "rev-parse", "refs/heads/koloni/fix")
    assert run(bare, "diff", "--name-only", f"{pushed}^", pushed).split() == ["lines.txt"]


@needs_merge_base
@pytest.mark.parametrize(
    ("how", "yours"),
    [
        (stashed, "a stash"),
        (detached, "1 commit"),
        (other_worktree, "1 commit (in your worktree {wt})"),
    ],  # (k-okuyucu-3: which one)
    ids=["stash", "detached", "other-worktree"],
)
def test_a_stash_or_a_detached_commit_copied_onto_the_branch_is_asked_and_never_sent(
    make_client, wait_run, repo, github, how, yours
):
    bare, _log = github
    client, cid, _run_id = pr_run(make_client, repo, lambda: how(repo))
    merge = pr_card(client, cid)  # (Full auto: asked, the user has work not on GitHub)
    said = PR_UNPUSHED.format(commits=yours, where="origin").split(
        "{wt}"
    )  # (the folder as git keeps it)
    note = merge["branch"]["note"]
    assert (
        note.startswith(said[0])
        and note.endswith(said[-1])
        and (len(said) == 1 or "users-wt" in note)
    ), note
    assert merge["status"] == "pending"
    assert client.post(f"/api/merges/{merge['id']}/approve", json={"shown": {}}).status_code == 200
    merge = until(
        client,
        cid,
        lambda s: "not pushed yet" in ((s["merges"][0].get("branch") or {}).get("note") or ""),
        timeout=LONG,
    )["merges"][0]
    assert "private.txt in it is your work not pushed yet" in merge["branch"]["note"]
    assert run(bare, "for-each-ref", "refs/heads/koloni/") == ""


@needs_merge_base
@pytest.mark.parametrize("changed", [False, True])
def test_your_uncommitted_work_copied_under_another_name_is_asked_and_an_exact_copy_never_sent(
    make_client, wait_run, repo, github, changed
):
    bare, _log = github
    draft = "MY UNCOMMITTED DRAFT\n"

    def copied():  # (the snapshot put draft.txt in the worktree; the agent copies it away)
        pushed_main(repo)
        root = worktree_of(repo)
        (root / "docs").mkdir()
        (root / "docs" / "draft.txt").write_bytes(
            (root / "draft.txt").read_bytes() + (b"and the agent's own line\n" if changed else b"")
        )  # (byte for byte, or not)
        own = copy_like(root)
        own("add", "docs/draft.txt")
        own("commit", "-qm", "the agent's")

    client, cid, run_id = pr_run(make_client, repo, copied, wip={"draft.txt": draft})
    merge = pr_card(client, cid)
    assert merge["branch"]["note"] == PR_SNAPSHOT and merge["status"] == "pending"
    assert client.post(f"/api/merges/{merge['id']}/approve", json={"shown": {}}).status_code == 200
    if changed:  # (not the user's bytes: theirs to judge, and they said yes)
        snap = wait_run(client, cid, run_id, timeout=LONG)
        assert snap["merges"][0]["commit"]["state"] == "pull_request"
        return
    merge = until(
        client,
        cid,
        lambda s: "not pushed yet" in ((s["merges"][0].get("branch") or {}).get("note") or ""),
        timeout=LONG,
    )["merges"][0]
    assert "docs/draft.txt in it is your work not pushed yet" in merge["branch"]["note"]
    assert run(bare, "for-each-ref", "refs/heads/koloni/") == ""


@needs_merge_base
def test_at_ask_the_pull_requests_card_says_you_have_commits_not_on_github(
    make_client, wait_run, repo, github
):
    def meanwhile():
        pushed_main(repo)
        private(repo, "mine.txt")

    client, cid, _run_id = pr_run(make_client, repo, meanwhile, permission_mode="auto_edit")
    merge = pr_card(client, cid)
    assert merge["branch"]["note"] == PR_UNPUSHED.format(commits="1 commit", where="origin")


@needs_merge_base
@pytest.mark.parametrize("how", list(SHARED_LINES))
def test_at_full_auto_a_write_into_your_shared_git_by_a_built_path_waits_and_the_card_stays(
    make_client, wait_run, repo, github, how
):
    """K-okuyucu-3 (the reviews' probes): the agent's one unasked line would point the user's other
    worktree into its own folder, rewrite its HEAD, or forge a ref of origin's - KOLONİ would take
    that worktree for its own, and its unpushed commit would go out with the pull request, no card.
    Asked at Full auto: with the shared git's path built (BUILT_TARGET), or computed by a writer
    the reader does not list (`git rev-parse --git-dir`: SHARED_GIT)."""
    from app.shell.commands import BUILT_TARGET, SHARED_GIT
    from tests.test_agent_writes import wait_status
    from tests.test_full_auto_harm import why_asked
    from tests.test_spawn import call

    bare, _log = github
    held = Gate()
    client, cid, _run_id = on_branch(
        make_client,
        repo,
        [
            step(edit("two", "TWO-agent")),
            held.step(step(call("run_command", {"command": SHARED_LINES[how]}, "c"))),
            text("A done"),
        ],
        project={"finish_way": "pull_request", "check_command": "python check.py TWO-agent"},
    )
    held.wait_partial()
    pushed_main(repo)
    users_wt(repo, repo.parent)
    admin = repo / ".git" / "worktrees" / "users-wt"
    before = [(admin / name).read_bytes() for name in ("gitdir", "HEAD", "logs/HEAD")]
    held.release()
    snap = wait_status(client, cid, "waiting_approval")
    (asked,) = snap["commands"]
    assert why_asked(snap, asked) in (BUILT_TARGET, SHARED_GIT)  # (Full auto: asked)
    assert client.post(f"/api/commands/{asked['id']}/reject").status_code == 200
    merge = pr_card(client, cid)
    note = merge["branch"]["note"]
    assert note.startswith("you have 1 commit (in your worktree ") and "users-wt)" in note, note
    assert merge["status"] == "pending"
    assert [(admin / name).read_bytes() for name in ("gitdir", "HEAD", "logs/HEAD")] == before
    assert run(bare, "for-each-ref", "refs/heads/koloni/") == ""


@needs_merge_base
def test_the_card_says_what_of_yours_is_not_in_the_branch(make_client, wait_run, repo):
    client, cid, run_id = on_branch(
        make_client,
        repo,
        [step(edit("two", "TWO-agent")), text("A done")],
        wip={"notes.txt": "mine\n", ".env": "KEY=1\n", "token.json": "{}\n"},
    )
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = snap["merges"]
    assert merge["branch"]["not_taken"] == NOT_IN_BRANCH.format(count=2, files=".env, token.json")
    assert merge["status"] == "applied" and merge["branch"]["note"] is None
