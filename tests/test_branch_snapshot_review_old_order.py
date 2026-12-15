"""A test of `test_branch_snapshot_review` left on the old order (conftest's switch: no take_in) as it
was (K3a, F13): the MERGED card still saying what of the user's is not in the branch (`not_taken`,
NOT_IN_BRANCH). Under take_in the kept card says it (pinned in `test_branch_snapshot_review`), but
the Merge / take_in drops it: `_as_branch` keeps no `not_taken` - a product fix being written.
Convert this once that fix is in.
"""

from app.agent import NOT_IN_BRANCH
from tests import test_dal_takim
from tests.test_branch_snapshot import needs_merge_base
from tests.test_chat_flow import text
from tests.test_dal_takim import on_branch
from tests.test_spawn import step
from tests.test_take_in_scenarios import LONG, edit, needs_git

pytestmark = needs_git
repo, github = test_dal_takim.repo, test_dal_takim.github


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
