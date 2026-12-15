"""A test of `test_branch_secrets` left on the old order (conftest's switch: no take_in) as it was
(K3a, finding F12): under take_in a pull-request project's kept card says nothing of a file named as
a secret for a push (`PR_NAMED_SECRET`, credentials.py) before the user's Merge, and that click
opens the pull request with the file in it."""

from app.agent import PR_NAMED_SECRET
from tests import test_dal_takim
from tests.test_agent_writes import write
from tests.test_dal_takim import gh_calls, own_test, pr_run, pushed_main, run
from tests.test_parallel import until
from tests.test_take_in_scenarios import LONG, needs_git

pytestmark = needs_git
repo, github = test_dal_takim.repo, test_dal_takim.github


def test_a_file_named_as_a_secret_for_a_push_asks_before_a_teams_pull_request_takes_it(
    make_client, repo, github
):
    # (`PR_NAMED_SECRET`: credentials.py is code a branch's commit takes, but a name a push asks
    # about - `secret_in_push`; at Full auto too nothing goes to GitHub before the user's click)
    bare, log = github
    client, cid, _run_id = pr_run(
        make_client,
        repo,
        lambda: pushed_main(repo),
        tests=[write("credentials.py", "KEY = 'x'\n", "w2"), own_test("TWO-agent")],
    )
    named = PR_NAMED_SECRET.format(files="credentials.py")
    until(client, cid, lambda s: named in str(s["merges"]), timeout=LONG)
    assert [one for one in gh_calls(log) if one[:2] == ["pr", "create"]] == []
    assert "credentials.py" not in run(bare, "log", "--all", "--name-only", "--format=").split()
