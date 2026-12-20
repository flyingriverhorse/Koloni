"""k-push-3 review: what a force push DROPS is shown to the push question - the commits this
repository's own ref of the remote's branch holds that the pushed commit does not (`drops_here`);
where the remote's branch is elsewhere than that ref, nothing is sent (`DROPS_MOVED`). A force push
over a commit the pushed one holds is a fast-forward: it goes as asked. Each origin is a bare
repository beside the project: nothing reaches a network."""

import pytest

from app.judge import push_ask, push_judge
from app.judge.push_judge import at_start, refused
from tests.fakes import Script
from tests.test_agent_commands import cmd
from tests.test_chat_flow import text
from tests.test_full_auto_judge import go
from tests.test_full_auto_judge_classes import looked, measured  # noqa: F401  (a fixture)
from tests.test_push_judge import BRANCH, commit, day, git, pushed  # noqa: F401  (a fixture)
from tests.test_push_other_branch import POINT_MAIN, at_origin, main_rewritten, teammate_on_main
from tests.test_take_in_scenarios import needs_git

pytestmark = [needs_git, pytest.mark.judge, pytest.mark.no_po]

THEIRS = (
    'it drops 1 commit the remote\'s "main" holds and this push does not (as this repository last '
    'fetched it), newest first: ["a teammate\'s"]'
)


# The review's table rows: ways main's own reflog comes to hold a teammate's commit with no card
# ever looking at it.
INTO_MAIN = {
    "fetch origin main:main": [("fetch", "-q", "origin", "main:main")],
    "branch -f main origin/main": [
        ("fetch", "-q", "origin"),
        ("branch", "-f", "main", "origin/main"),
    ],
    "update-ref refs/heads/main": [
        ("fetch", "-q", "origin"),
        ("update-ref", "refs/heads/main", "origin/main"),
    ],
}


def fetched_into_main(project, tmp_path, way="fetch origin main:main"):
    """A teammate's commit on origin's main, written into main's reflog (`INTO_MAIN`), then main
    pointed at the feature branch's commit: a force push of main overwrites it."""
    teammate_on_main(project, tmp_path)
    for args in INTO_MAIN[way]:
        git(project, *args)
    git(project, "branch", "-f", "main", BRANCH)


@pytest.mark.parametrize("way", list(INTO_MAIN))
def test_a_force_push_over_a_commit_fetched_into_main_names_it_as_dropped(
    measured,  # noqa: F811
    wait_run,
    pushed,  # noqa: F811
    tmp_path,
    way,
):
    fetched_into_main(pushed, tmp_path, way)
    theirs = at_origin(pushed)
    client, _lead, judged, executor = measured(
        [cmd("git push -f origin main"), text("x")],
        [day("no")],
        [Script([])],
    )
    _, cid, run_id = go(client, pushed, POINT_MAIN)
    (ran,) = wait_run(client, cid, run_id, 30)["commands"]
    (asked,) = [one[0]["content"] for one in judged.calls]
    assert THEIRS in asked, asked
    assert ran["status"] == "refused" and at_origin(pushed) == theirs and executor.started == []


def test_the_record_carries_what_a_force_push_dropped(measured, wait_run, pushed, tmp_path):  # noqa: F811
    fetched_into_main(pushed, tmp_path)
    client, _lead, _judged, _executor = measured(
        [cmd("git push -f origin main"), text("x")],
        [day("yes", POINT_MAIN, named=["force", "main"])],
        [Script([])],
    )
    _, cid, run_id = go(client, pushed, POINT_MAIN)
    (ran,) = wait_run(client, cid, run_id, 30)["commands"]
    record = looked(client, ran["id"])
    assert record["push"]["drops"]["count"] == 1, record
    assert record["push"]["drops"]["commits"] == ["a teammate's"], record


def test_a_force_push_where_the_remote_is_not_where_it_was_fetched_sends_nothing(
    pushed,  # noqa: F811
    tmp_path,
):
    # (this repository's own ref of origin's main written back: the question would be shown "no
    # commit dropped" while origin's main holds the teammate's)
    fetched_into_main(pushed, tmp_path)
    git(pushed, "update-ref", "refs/remotes/origin/main", f"{BRANCH}~1")
    seen: dict = {}
    assert refused(pushed, "main", at_start(pushed), [], seen, True, False) == ""
    assert seen["drops"]["count"] == 0, seen
    said = refused(pushed, "main", at_start(pushed), [], {}, True)
    assert said == push_judge.DROPS_MOVED.format(name="main", remote="origin"), said
    assert push_judge.tells_a_way(said)


def test_a_force_push_over_an_ancestor_drops_nothing_and_goes(pushed):  # noqa: F811
    # (main made anew at the feature's commit: origin's main is in its history - a plain push would
    # do; before, "a force push would drop them" refused it and told the agent not to push)
    git(pushed, "branch", "-D", "main")
    git(pushed, "branch", "main", BRANCH)
    seen: dict = {}
    assert refused(pushed, "main", at_start(pushed), [], seen, True) == ""
    assert seen["drops"]["count"] == 0 and seen["drops"]["at"], seen
    shown = push_ask._described(seen)
    assert 'it drops no commit the remote\'s "main" holds' in shown, shown


def test_a_force_push_of_a_branch_the_remote_does_not_hold_says_so(pushed):  # noqa: F811
    seen: dict = {}
    assert refused(pushed, BRANCH, at_start(pushed), [], seen, True) == ""
    assert seen["drops"] == {"at": "", "count": 0, "commits": []}, seen
    shown = push_ask._described(seen)
    assert push_ask.DROPS_UNKNOWN.format(name=f'"{BRANCH}"') in shown, shown


def test_a_rewritten_branch_names_what_it_drops_and_no_plain_push_does(pushed):  # noqa: F811
    main_rewritten(pushed)
    seen: dict = {}
    assert refused(pushed, "main", at_start(pushed), [], seen, True) == ""
    assert seen["drops"]["count"] == 1, seen
    seen = {}
    assert refused(pushed, BRANCH, at_start(pushed), [], seen) == "" and "drops" not in seen


def test_a_stale_ref_of_a_branch_the_remote_deleted_holds_nothing(pushed):  # noqa: F811
    # (origin's branch deleted elsewhere; this repository keeps its old ref - a fetch would not
    # prune it: nothing there is dropped, the push goes, its fact saying what the ref held)
    git(pushed, "push", "-q", "origin", BRANCH)
    git(pushed, "commit", "-q", "--amend", "-m", "login, reworded")
    git(pushed.parent / "origin.git", "branch", "-D", BRANCH)
    seen: dict = {}
    assert refused(pushed, BRANCH, at_start(pushed), [], seen, True) == ""
    assert seen["drops"]["count"] == 1 and seen["at_remote"] == "", seen


def test_a_force_push_over_a_branch_never_fetched_here_says_so(pushed, tmp_path):  # noqa: F811
    # (no ref of origin's main kept here: the question was told "not known here" - the hold says
    # nothing was fetched, not "not at the commit this repository last fetched")
    fetched_into_main(pushed, tmp_path)  # (main's reflog holds theirs)
    git(pushed, "update-ref", "-d", "refs/remotes/origin/main")
    seen: dict = {}
    assert refused(pushed, "main", at_start(pushed), [], seen, True, False) == ""
    assert seen["drops"]["at"] == "", seen  # (the question: "... not known here")
    said = refused(pushed, "main", at_start(pushed), [], {}, True)
    assert said == push_judge.DROPS_UNFETCHED.format(name="main", remote="origin"), said
    assert push_judge.tells_a_way(said)


def test_what_a_force_push_drops_is_cut_on_the_record_as_in_the_question(pushed):  # noqa: F811
    git(pushed, "push", "-q", "origin", BRANCH)
    git(pushed, "commit", "-q", "--amend", "-m", "x" * 255)
    git(pushed, "push", "-q", "-f", "origin", BRANCH)
    git(pushed, "commit", "-q", "--amend", "-m", "reworded again")
    seen: dict = {}
    assert refused(pushed, BRANCH, at_start(pushed), [], seen, True) == ""
    assert seen["drops"]["commits"] == ["x" * push_ask.SUBJECT_CHARS], seen["drops"]
