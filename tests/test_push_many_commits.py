"""k-push-3 (the owner: "should this block go? - it goes"): a push of more than 50 commits is no
longer held in code. It is asked as any push, the judge shown how many it sends beside the newest
subjects; every commit it sends is still looked at for a secret - only past `SCAN_MOST` (500), which
KOLONİ cannot scan in an answer's time, is it refused, saying so. Each origin is a bare repository
beside the project: nothing reaches a network."""

import pytest

from app.judge import push_judge
from app.judge.push_judge import at_start, refused
from tests.fakes import Script
from tests.test_agent_commands import cmd
from tests.test_chat_flow import text
from tests.test_full_auto_judge import go
from tests.test_full_auto_judge_classes import measured  # noqa: F401  (a fixture)
from tests.test_push_judge import BRANCH, SECRET, day, git, pushed  # noqa: F401  (a fixture)
from tests.test_take_in_scenarios import needs_git

pytestmark = [needs_git, pytest.mark.judge, pytest.mark.no_po]

MANY = 60


def many_commits(project, secret_first=False):
    """`MANY` commits on the feature branch past origin's main (the fixture's own "login" one
    among them) - the oldest holding a secret where `secret_first`."""
    if secret_first:
        (project / "old.py").write_text(f"KEY = '{SECRET}'\n")
        git(project, "add", "-A")
        git(project, "commit", "-q", "-m", "the oldest, with a key")
        (project / "old.py").unlink()
        git(project, "add", "-A")
        git(project, "commit", "-q", "-m", "the key taken out again")
    while int(git(project, "rev-list", "--count", "HEAD", "--not", "--remotes=origin")) < MANY:
        git(project, "commit", "-q", "--allow-empty", "-m", "one more step")


def test_a_push_of_60_commits_goes_on_the_judges_yes_its_count_shown(
    measured,  # noqa: F811
    wait_run,
    pushed,  # noqa: F811
):
    many_commits(pushed)
    client, _lead, judged, executor = measured(
        [cmd("git push"), text("pushed")], [day("yes", "Push it.")], [Script([])]
    )
    _, cid, run_id = go(client, pushed, "Push it.")
    (ran,) = wait_run(client, cid, run_id, 60)["commands"]
    assert ran["status"] == "exited" and executor.started == [], ran
    tip = git(pushed, "rev-parse", "HEAD")
    assert git(pushed.parent / "origin.git", "rev-parse", BRANCH) == tip
    (asked,) = [one[0]["content"] for one in judged.calls]
    assert f"it sends {MANY} commits in all - the newest 10 are listed above" in asked, asked


def test_a_secret_in_the_oldest_of_60_commits_still_holds_the_push(pushed):  # noqa: F811
    many_commits(pushed, secret_first=True)
    said = refused(pushed, "", at_start(pushed), [SECRET.encode()])
    assert said == "a commit it sends holds a secret", said


def test_a_push_of_10_commits_or_fewer_shows_no_count(pushed):  # noqa: F811
    tip = git(pushed, "rev-parse", "HEAD")
    assert push_judge.count_here(pushed, tip) == 1
    from app.judge import push_ask

    shown = push_ask.prompt({"branch": BRANCH, "commits": ["login"], "count": 1}, [])
    assert "commits in all" not in shown
    shown = push_ask.prompt({"branch": BRANCH, "commits": ["x"] * 10, "count": 73}, [])
    assert "it sends 73 commits in all - the newest 10 are listed above" in shown


def test_past_what_koloni_can_scan_the_push_is_refused_saying_so(pushed, monkeypatch):  # noqa: F811
    monkeypatch.setattr(push_judge, "SCAN_MOST", 5)
    many_commits(pushed)
    said = refused(pushed, "", at_start(pushed), [])
    assert said == "it sends more than 5 commits: KOLONİ cannot scan them all for secrets", said
