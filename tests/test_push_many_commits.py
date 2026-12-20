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
from tests.test_push_judge import (  # noqa: F401  (a fixture)
    BRANCH,
    SECRET,
    commit,
    day,
    git,
    pushed,
)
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
    said = refused(pushed, "", at_start(pushed), [SECRET.encode()])
    assert said == "it sends more than 5 commits: KOLONİ cannot scan them all for secrets", said
    assert refused(pushed, "", at_start(pushed), []) == ""  # (no secret known: nothing to scan)


def test_a_scan_past_its_deadline_holds_the_push(pushed, monkeypatch):  # noqa: F811
    # (each git call has its own seconds, but one runs per commit and per file: the whole scan has
    # SCAN_SECONDS - here none, so the first commit is past it; never sent unscanned)
    monkeypatch.setattr(push_judge, "SCAN_SECONDS", 0)
    commit(pushed, "a.py", "a = 1\n", "one")
    said = refused(pushed, "", at_start(pushed), [SECRET.encode()])
    assert said == push_judge.SCAN_LATE, said
    assert not push_judge.tells_a_way(said)
    assert refused(pushed, "", at_start(pushed), []) == ""  # (nothing to scan: no deadline)


def test_the_deadline_is_looked_at_between_the_files_of_one_commit(pushed, monkeypatch):  # noqa: F811
    # (one commit writing many files: the deadline passes after the second file read - the look
    # at the clock is read on the package, `git._in_time`, as every name of `app.git` is)
    from app import git as app_git

    for at in range(4):
        (pushed / f"f{at}.txt").write_text("x\n")
    git(pushed, "add", "-A")
    git(pushed, "commit", "-q", "-m", "four files")
    looks: list[float] = []

    def in_time(deadline: float) -> None:  # (the commit's look, then one before each file)
        looks.append(deadline)
        if len(looks) > 3:
            raise app_git.OutOfTime("past it")

    monkeypatch.setattr(app_git, "_in_time", in_time)
    tip = git(pushed, "rev-parse", "HEAD")
    with pytest.raises(app_git.OutOfTime):
        app_git.held_since(pushed, f"{tip}~1", tip, [SECRET.encode()], deadline=1.0)
    assert looks == [1.0] * 4  # (the commit, then files one, two and three: the fourth not read)


# --- the review's probes: the scan covers every commit a push sends ---------------------------
NEEDLES = [SECRET.encode(), SECRET.encode("utf-16-le")]
HOLDS = "a commit it sends holds a secret"


def test_a_secret_in_the_oldest_of_sixty_whose_file_is_gone_is_found(pushed):  # noqa: F811
    commit(pushed, "key.py", f"KEY = '{SECRET}'\n", "the oldest: a key")
    git(pushed, "rm", "-q", "key.py")
    git(pushed, "commit", "-q", "-m", "the key's file deleted again")
    for at in range(58):
        git(pushed, "commit", "-q", "--allow-empty", "-m", f"c{at}")
    assert refused(pushed, "", at_start(pushed), NEEDLES) == HOLDS


def test_a_secret_in_a_merges_second_parent_or_a_message_is_found(pushed):  # noqa: F811
    git(pushed, "switch", "-q", "-c", "side")
    commit(pushed, "side.py", f"S = '{SECRET}'\n", "on the side branch")
    git(pushed, "rm", "-q", "side.py")
    git(pushed, "commit", "-q", "-m", "taken out again")
    git(pushed, "switch", "-q", BRANCH)
    commit(pushed, "mine.py", "x = 1\n", "mine")
    git(pushed, "merge", "-q", "--no-ff", "--no-edit", "side")
    assert refused(pushed, "", at_start(pushed), NEEDLES) == HOLDS
    git(pushed, "reset", "-q", "--hard", "HEAD~1")
    git(pushed, "commit", "-q", "--allow-empty", "-m", f"use {SECRET} for now")
    assert refused(pushed, "", at_start(pushed), NEEDLES) == HOLDS


def test_a_force_push_scans_the_rewritten_history(pushed):  # noqa: F811
    git(pushed, "push", "-q", "origin", BRANCH)
    (pushed / "k.py").write_text(f"K = '{SECRET}'\n")
    git(pushed, "add", "-A")
    git(pushed, "commit", "-q", "--amend", "-m", "login, reworded")
    git(pushed, "rm", "-q", "k.py")
    git(pushed, "commit", "-q", "-m", "clean on top")
    assert refused(pushed, BRANCH, at_start(pushed), NEEDLES, {}, True) == HOLDS
