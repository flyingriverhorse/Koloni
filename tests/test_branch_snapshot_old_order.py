"""A test of `test_branch_snapshot` left on the old order (conftest's switch: no take_in) as it was
(K3a, F11): the branch from your last commit, its MERGED card still saying `FROM_HEAD` (an old git
that cannot snapshot work not committed). Under take_in the kept card says it (pinned in
`test_branch_snapshot`), but the Merge / take_in drops it: `_as_branch` keeps no `from_head` - a
product fix being written. Convert this once that fix is in.
"""

from app import git
from app.agent import FROM_HEAD
from tests import test_dal_takim
from tests.test_branch_snapshot import MINE, porcelain
from tests.test_chat_flow import text
from tests.test_dal_takim import on_branch, run
from tests.test_spawn import step
from tests.test_take_in_scenarios import LONG, edit, needs_git

pytestmark = needs_git
repo, runtime, github = test_dal_takim.repo, test_dal_takim.runtime, test_dal_takim.github


def test_a_branch_from_your_last_commit_says_so_on_its_card(
    make_client, wait_run, repo, monkeypatch
):
    monkeypatch.setattr(git, "merge_base_known", lambda _git: False)
    client, cid, run_id = on_branch(
        make_client, repo, [step(edit("two", "TWO-agent")), text("A done")], wip=MINE
    )
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = snap["merges"]
    version = run(repo, "--version").removeprefix("git version ").split()[0]
    assert merge["branch"]["started"] == FROM_HEAD.format(
        branch="koloni/fix", why=git.OLD_GIT.format(version=version)
    )
    assert merge["status"] == "applied" and merge["branch"]["note"] is None
    assert porcelain(repo) == [" M a.txt", "?? notes.txt"]
