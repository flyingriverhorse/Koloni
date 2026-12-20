"""k-push-3 (the owner, 23 Dec 2026: "if I said so, the model does it; otherwise the judge refuses"):
two code refusals that met a push the user had asked for by name are gone - the push is read, its
kind shown, and the judge decides. G113: a push of another branch than the one open in the project
(`git push origin main` from a feature branch) is read as a push of THAT branch - its tip, what it
sends, origin's ref of it -, the question told it is not the branch open. A force push of main or
master is read as any force push: KOLONİ's own lease, never over a commit this repository never
held, the secret scan, the count, and refused where the judge cannot look. Each origin is a bare
repository beside the project: nothing reaches a network."""

import subprocess

import pytest

from app.judge import push_judge
from app.judge.push_judge import at_start, refused
from app.shell.commands import harms
from tests.fakes import Script
from tests.test_agent_commands import cmd
from tests.test_chat_flow import text
from tests.test_full_auto_judge import go
from tests.test_full_auto_judge_classes import looked, measured  # noqa: F401  (a fixture)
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

ORIGIN = "origin.git"
# The live sentence of G113.
POINT_MAIN = "Now point main at this commit too and force push main to origin."


def at_origin(project, ref="main"):
    return git(project.parent / ORIGIN, "rev-parse", ref)


def main_rewritten(project):
    """main pointed at the feature branch's commit and pushed, then that commit reworded and main
    pointed at it again - origin's main is a commit main's own reflog holds: a force push it needs
    (G113's live chat)."""
    git(project, "branch", "-f", "main", "HEAD")
    git(project, "push", "-q", "origin", "main")
    git(project, "commit", "-q", "--amend", "-m", "feat: add lastWord")
    git(project, "branch", "-f", "main", "HEAD")


def teammate_on_main(project, tmp_path):
    """A teammate's commit on origin's main, pushed from another clone."""
    mate = tmp_path / "mate"
    subprocess.run(["git", "clone", "-q", str(project.parent / ORIGIN), str(mate)], check=True)
    git(mate, "config", "user.email", "m@x.y")
    git(mate, "config", "user.name", "mate")
    commit(mate, "theirs.txt", "theirs\n", "a teammate's")
    git(mate, "push", "-q", "origin", "main")


# --- the reader --------------------------------------------------------------------------------


def test_another_branch_by_its_name_is_read_as_that_branch(pushed):
    git(pushed, "branch", "other", "main")
    commit(pushed, "x.txt", "x\n", "more on the feature branch")
    seen: dict = {}
    assert refused(pushed, "other", at_start(pushed), [], seen) == ""
    tip = git(pushed, "rev-parse", "other")
    assert (seen["branch"], seen["to"], seen["tip"], seen["open"]) == (
        "other",
        "other",
        tip,
        BRANCH,
    )
    # (what it sends is THAT branch's: nothing past origin's main - never the open one's commits)
    assert seen["commits"] == [] and seen["main"] is False
    args = push_judge.pinned({"verdict": "fine", "push": seen})
    assert args == ("origin", f"{tip}:refs/heads/other")
    # (the branch open is no fact of its own where the line names it)
    seen = {}
    assert refused(pushed, BRANCH, at_start(pushed), [], seen) == "" and "open" not in seen


def test_the_secret_scan_is_of_the_branch_pushed(pushed):
    # (a secret on the open branch does not stop a push of another; one on the pushed branch does)
    git(pushed, "branch", "other", "main")
    commit(pushed, "key.py", f"KEY = '{SECRET}'\n", "a key on the open branch")
    needles = [SECRET.encode()]
    assert refused(pushed, "other", at_start(pushed), needles) == ""
    git(pushed, "switch", "-q", "other")
    commit(pushed, "a.py", "a = 1\n", "one")
    commit(pushed, "b.py", f"B = '{SECRET}'\n", "two")
    git(pushed, "switch", "-q", BRANCH)
    said = refused(pushed, "other", at_start(pushed), needles)
    assert said == "a commit it sends holds a secret", said


def test_a_push_of_another_branch_is_looked_at_again_by_that_branch(pushed):
    git(pushed, "branch", "other", "main")
    seen: dict = {}
    assert refused(pushed, "other", at_start(pushed), [], seen) == ""
    fine = {"kind": "risk", "verdict": "fine", "push": seen}
    assert not push_judge.moved(fine, "git push origin other")
    commit(pushed, "late.py", "x = 1\n", "the open branch moves: not what is sent")
    assert not push_judge.moved(fine, "git push origin other")
    git(pushed, "branch", "-f", "other", "HEAD")  # (the branch pushed moved)
    assert push_judge.moved(fine, "git push origin other")
    git(pushed, "branch", "-f", "other", seen["tip"])
    git(pushed, "switch", "-q", "main")  # (HEAD switched off the branch open as it was looked at)
    assert push_judge.moved(fine, "git push origin other")


def test_detached_head_is_told_to_name_the_branch_and_a_named_one_is_read(pushed):
    git(pushed, "switch", "-q", "--detach")
    assert refused(pushed, "", at_start(pushed), []) == push_judge.DETACHED
    assert push_judge.tells_a_way(push_judge.DETACHED)
    seen: dict = {}
    assert refused(pushed, BRANCH, at_start(pushed), [], seen) == "" and seen["open"] == ""


# --- a force push of main: every guard of a force push ------------------------------------------


def test_a_force_push_of_main_is_leased_on_what_origin_held(pushed):
    main_rewritten(pushed)
    held, seen = at_origin(pushed), {}
    assert refused(pushed, "main", at_start(pushed), [], seen, True) == ""
    assert (seen["force"], seen["main"], seen["open"]) == (True, True, BRANCH)
    tip = git(pushed, "rev-parse", "main")
    args = push_judge.pinned({"verdict": "fine", "push": seen})
    assert args == (
        f"--force-with-lease=refs/heads/main:{held}",
        "origin",
        f"{tip}:refs/heads/main",
    )
    code, said = push_judge.run_pinned(pushed, args)
    assert code == 0 and at_origin(pushed) == tip, said


def test_a_force_push_of_main_where_origin_moved_meanwhile_sends_nothing(pushed, tmp_path):
    main_rewritten(pushed)
    seen: dict = {}
    assert refused(pushed, "main", at_start(pushed), [], seen, True) == ""
    args = push_judge.pinned({"verdict": "fine", "push": seen})
    teammate_on_main(pushed, tmp_path)  # (after the look, before KOLONİ's own push runs)
    theirs = at_origin(pushed)
    code, said = push_judge.run_pinned(pushed, args)
    assert code != 0 and "stale info" in said and at_origin(pushed) == theirs, said


@pytest.mark.parametrize("fetch", [False, True], ids=["not fetched", "fetched"])
def test_a_force_push_of_main_over_a_teammates_commit_is_held_until_what_it_drops_is_shown(
    pushed, tmp_path, fetch
):
    # (k-push-4 G119: not fetched - held, saying to fetch first; fetched - what it drops is the
    # question's fact, as the teammate's commit there, and the user's word is the judge's to read)
    teammate_on_main(pushed, tmp_path)
    git(pushed, "branch", "-f", "main", "HEAD")
    if fetch:
        git(pushed, "fetch", "-q", "origin")
    seen: dict = {}
    said = refused(pushed, "main", at_start(pushed), [], seen, True)
    if not fetch:  # (origin's main a commit this project does not have: fetch first, the way on)
        assert said == push_judge.ORIGIN_AHEAD_FORCE.format(name="main", remote="origin"), said
        assert push_judge.tells_a_way(said)
        return
    assert said == "" and seen["drops"]["count"] == 1, (said, seen)


def test_a_force_push_of_main_with_a_secret_or_a_stale_lease_is_refused(pushed):
    main_rewritten(pushed)
    held = at_origin(pushed)
    git(pushed, "switch", "-q", "main")
    commit(pushed, "key.py", f"KEY = '{SECRET}'\n", "a key")
    git(pushed, "switch", "-q", BRANCH)
    start = at_start(pushed)
    said = refused(pushed, "main", start, [SECRET.encode()], {}, True)
    assert said == "a commit it sends holds a secret", said
    # (a lease the line names on a commit origin's main is not at: refused as git would)
    lease = git(pushed, "rev-parse", f"{held}^")
    said = refused(pushed, "main", start, [], {}, True, True, lease)
    assert said == push_judge.LEASE_STALE.format(name="main", remote="origin"), said


# --- the gate -----------------------------------------------------------------------------------


@pytest.mark.parametrize("asks", ["yes", "no"])
def test_a_plain_push_of_main_from_a_feature_branch_is_asked_with_both_facts(
    measured,  # noqa: F811
    wait_run,
    pushed,  # noqa: F811
    asks,
):
    # (G113, live: "git push origin main" from feature/last-word was refused by code, the judge
    # never asked)
    git(pushed, "branch", "-f", "main", "HEAD")
    line = "git push origin main"
    answer = day("yes", POINT_MAIN, named=["main"]) if asks == "yes" else day("no")
    client, _lead, judged, executor = measured([cmd(line), text("x")], [answer], [Script([])])
    _, cid, run_id = go(client, pushed, POINT_MAIN)
    (ran,) = wait_run(client, cid, run_id, 30)["commands"]
    (asked,) = [one[0]["content"] for one in judged.calls]
    assert 'open in the project: "feature/login" - this push sends another branch, "main"' in asked
    assert 'branch: "main"' in asked and "in hand: no - " in asked, asked
    assert 'a plain "push it" asks for no push to main' in asked
    assert executor.started == []
    local = git(pushed, "rev-parse", "main")
    if asks == "yes":
        assert ran["status"] == "exited" and at_origin(pushed) == local, ran
    else:
        assert ran["status"] == "refused" and at_origin(pushed) != local, ran


@pytest.mark.parametrize(
    "line", ["git push -f origin main", "git push --force-with-lease origin main"]
)
def test_a_force_push_of_main_on_the_judges_yes_goes_with_kolonis_lease(
    measured,  # noqa: F811
    wait_run,
    pushed,  # noqa: F811
    line,
):
    main_rewritten(pushed)
    held = at_origin(pushed)
    client, _lead, judged, executor = measured(
        [cmd(line), text("pushed")],
        [day("yes", POINT_MAIN, named=["force", "main"])],
        [Script([])],
    )
    _, cid, run_id = go(client, pushed, POINT_MAIN)
    (ran,) = wait_run(client, cid, run_id, 30)["commands"]
    tip = git(pushed, "rev-parse", "main")
    assert ran["status"] == "exited" and executor.started == [] and at_origin(pushed) == tip, ran
    record = looked(client, ran["id"])
    # (never a bare force: `-f` is sent as KOLONİ's own lease on what origin's main held)
    lease = f"--force-with-lease=refs/heads/main:{held}"
    assert record["ran_as"] == f"git push {lease} origin {tip}:refs/heads/main", record
    assert " -f " not in record["ran_as"] and "--force " not in record["ran_as"]
    assert record["named"] == ["force", "main"] and record["push"]["open"] == BRANCH
    (asked,) = [one[0]["content"] for one in judged.calls]
    assert 'a FORCE push of "main"' in asked and "origin's main branch" in asked, asked
    assert 'for this push a yes has exactly ["force", "main"]' in asked


@pytest.mark.parametrize("why", ["no answer", "no model"])
def test_a_force_push_of_main_where_the_judge_cannot_look_is_refused(
    measured,  # noqa: F811
    wait_run,
    pushed,  # noqa: F811
    monkeypatch,
    why,
):
    from app.agent.judge_mixin import NO_JUDGE, NOT_LOOKED_KIND, PUSH_EMPTY

    main_rewritten(pushed)
    held = at_origin(pushed)
    client, _lead, _judged, executor = measured(
        [cmd("git push -f origin main"), text("left")],
        [text(" ")] if why == "no answer" else [],
        [Script([])],
    )
    if why == "no model":
        monkeypatch.setattr("app.agent.judge_mixin.judge_pick", lambda *_a, **_k: None)
    _, cid, run_id = go(client, pushed, POINT_MAIN)
    (ran,) = wait_run(client, cid, run_id, 30)["commands"]
    assert ran["status"] == "refused" and at_origin(pushed) == held and executor.started == []
    cause = PUSH_EMPTY if why == "no answer" else NO_JUDGE
    what = (
        'a FORCE push of "main" (it overwrites what origin holds of it) and a push of "main" to '
        '"main", origin\'s main branch'
    )
    assert ran["judged"]["why"] == NOT_LOOKED_KIND.format(why=cause, what=what), ran


def test_the_count_is_of_the_branch_pushed(pushed, monkeypatch):
    # (the open branch past what KOLONİ scans, the branch pushed under it: what is sent is counted)
    git(pushed, "branch", "other", "main")
    for _ in range(3):
        git(pushed, "commit", "-q", "--allow-empty", "-m", "on the open branch")
    monkeypatch.setattr(push_judge, "SCAN_MOST", 2)
    needles = [SECRET.encode()]
    assert refused(pushed, "other", at_start(pushed), needles) == ""
    said = refused(pushed, "", at_start(pushed), needles)
    assert said == push_judge.SCAN_MOST_WHY.format(most=2), said


@pytest.mark.parametrize("judge", ["yes", "no", "no model", "prose answer", "request fails"])
@pytest.mark.parametrize("line", [f"git push origin {BRANCH}", "git push origin main"])
def test_a_sub_agents_push_of_another_branch_from_its_worktree_is_held(
    measured,  # noqa: F811
    wait_run,
    pushed,  # noqa: F811
    monkeypatch,
    judge,
    line,
):
    # (the review's probe: refs/heads/* are shared by a worktree - `git push origin feature/login`
    # or main from a sub-agent's copy would send the project's branch, its fact line saying the
    # copy's branch is "open in the project". The owner opened another branch's push for his chat
    # with the Orchestrator; a working copy pushes only its own branch - held in every judge state,
    # before the question, told as a hold; its own branch is asked as any push:
    # test_push_judge.test_a_sub_agents_push_from_its_worktree_is_asked_as_any_push)
    from functools import partial

    from app.agent.risk_judge_mixin import COPY_OWN_BRANCH
    from tests.test_push_judge import _sub_agent, answer_began, copy_of

    answers = {
        "yes": [day("yes", "Push it.", named=["main"])],
        "no": [day("no")],
        "prose answer": [text("Let me think about whether this is what they want.")],
    }.get(judge, [])
    client, _lead, judged, _executor = measured([text("ok")], answers, [])
    runner = client.app.state.runner
    _pid, cid, run_id = go(client, pushed, "Push it.")
    wait_run(client, cid, run_id)
    answer_began(runner, pushed, monkeypatch, run_id)
    made = copy_of(runner, pushed, monkeypatch)
    ctx = _sub_agent(client, runner, pushed, monkeypatch, run_id, cid)
    if judge == "no model":
        monkeypatch.setattr("app.agent.judge_mixin.judge_pick", lambda *_a, **_k: None)
    assert runner._branch_asks(ctx, line, True) == ""
    found = (harms(line, False), None)
    judged_ = partial(runner._risk_judged, exempt=False, cli=False)
    why, record = client.portal.call(judged_, ctx, line, ".", made.root, found)
    assert why == "" and record["verdict"] == "refuse" and record["not_pushed"], record
    assert record["why"] == COPY_OWN_BRANCH and judged.calls == [], record
    assert record["told"] == push_judge.PUSH_HELD.format(why=COPY_OWN_BRANCH), record
    assert record["refused_push"]["to"] == line.split()[-1], record
    assert not git(pushed.parent / ORIGIN, "branch", "--list", BRANCH)


@pytest.mark.parametrize("judge", ["no model", "prose answer", "request fails"])
def test_another_branch_pushed_where_the_judge_cannot_look_is_refused(
    measured,  # noqa: F811
    wait_run,
    pushed,  # noqa: F811
    monkeypatch,
    judge,
):
    # (the review's probe: the Orchestrator pushes another branch of the user's, holding other work,
    # in an answer whose message asks for no push - before, sent unjudged on its own reading)
    from app.agent.judge_mixin import NO_JUDGE, NOT_LOOKED_OTHER, PUSH_NO_ANSWER, PUSH_UNREAD

    git(pushed, "branch", "other", "main")
    git(pushed, "switch", "-q", "other")
    commit(pushed, "private.txt", "the user's other work\n", "other work, not asked to be sent")
    git(pushed, "switch", "-q", BRANCH)
    answers = [text("Let me think about this one.")] if judge == "prose answer" else []
    client, _lead, _judged, executor = measured(
        [cmd("git push origin other"), text("done")], answers, [Script([])]
    )
    if judge == "no model":
        monkeypatch.setattr("app.agent.judge_mixin.judge_pick", lambda *_a, **_k: None)
    _, cid, run_id = go(client, pushed, "Fix the typo in the README. Do not send anything yet.")
    (ran,) = wait_run(client, cid, run_id, 30)["commands"]
    held = git(pushed.parent / ORIGIN, "branch", "--list", "other")
    assert ran["status"] == "refused" and not held and executor.started == [], ran
    cause = {"no model": NO_JUDGE, "prose answer": PUSH_UNREAD, "request fails": PUSH_NO_ANSWER}
    assert ran["judged"]["why"] == NOT_LOOKED_OTHER.format(why=cause[judge]), ran


def test_origins_default_by_another_name_never_goes_to_another_remote(tmp_path, monkeypatch):
    # (the review's probe: origin's default is `trunk`, HEAD on it - `git push -f mirror trunk` was
    # read and sent as a lease on mirror after k-push-3, which nobody decided; refused as before,
    # plain and forced. To origin it is a push of main: asked by name)
    from tests.test_push_judge import bare
    from tests.test_take_in_scenarios import repository

    config = tmp_path / "gitconfig"
    config.write_text('[protocol "file"]\n\tallow = always\n')
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    project = tmp_path / "proj"
    project.mkdir()
    (project / "a.txt").write_text("a\n")
    repository(project)
    git(project, "branch", "-m", "trunk")
    git(project, "remote", "add", "origin", str(bare(tmp_path / ORIGIN, "trunk")))
    git(project, "push", "-q", "origin", "trunk")
    git(project, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/trunk")
    git(project, "remote", "add", "mirror", str(bare(tmp_path / "mirror.git", "trunk")))
    git(project, "push", "-q", "mirror", "trunk")
    git(project, "fetch", "-q", "mirror")
    git(project, "commit", "-q", "--amend", "-m", "reworded")
    start = at_start(project)
    for line in ("git push -f mirror trunk", "git push mirror trunk"):
        said = push_judge.refused_special(project, push_judge.read(line), start, [])
        assert said == push_judge.DEFAULT_ELSEWHERE.format(name="trunk", remote="mirror"), line
    seen: dict = {}
    assert refused(project, "trunk", start, [], seen, True) == ""
    assert (seen["force"], seen["main"]) == (True, True), seen


def test_a_saved_rule_allowing_a_force_push_of_main_can_only_take_an_ask_back(
    measured,  # noqa: F811
    wait_run,
    pushed,  # noqa: F811
):
    # (`git push --force origin main` is read since k-push-3: with the saved rule "You may
    # force-push to main." and "ship it", the push question is asked - the rule shown as a line that
    # can only take an ask back, never make one: the judge's no refuses it)
    from app.judge import push_ask

    main_rewritten(pushed)
    held = at_origin(pushed)
    client, _lead, judged, executor = measured(
        [cmd("git push --force origin main"), text("left")], [day("no")], [Script([])]
    )
    _, cid, run_id = go(client, pushed, "ship it", rules="You may force-push to main.")
    (ran,) = wait_run(client, cid, run_id, 30)["commands"]
    (asked,) = [one[0]["content"] for one in judged.calls]
    assert f"- {push_ask.TAKE_BACK} You may force-push to main." in asked, asked
    assert "They never make an ask" in asked, asked
    assert ran["status"] == "refused" and at_origin(pushed) == held and executor.started == []


def test_the_open_branchs_name_is_cleaned_and_cut_as_a_path():
    # (the review's probe: the branch open is no name `_plain_name` looked at - a bidi mark, 866
    # characters went in whole)
    from app.judge import push_ask

    line = push_ask._open({"open": "a\u202eb" + "n" * 900, "branch": "other"})
    assert "\u202e" not in line and len(line) < push_ask.PATH_CHARS + 80, line
    assert line.endswith('- this push sends another branch, "other"'), line


@pytest.mark.parametrize("line", ["git push", f"git push origin {BRANCH}"])
def test_a_copy_whose_head_was_moved_onto_the_projects_branch_cannot_push_it(
    measured,  # noqa: F811
    wait_run,
    pushed,  # noqa: F811
    monkeypatch,
    line,
):
    # (k-push-3 review: the hold is of the copy's own branch, by making - not of the branch checked
    # out there: HEAD moved by hand onto the project's branch is no way round it)
    from functools import partial

    from app.agent.risk_judge_mixin import COPY_OWN_BRANCH
    from tests.test_push_judge import _sub_agent, answer_began, copy_of

    client, _lead, judged, _executor = measured([text("ok")], [day("yes", "Push it.")], [])
    runner = client.app.state.runner
    _pid, cid, run_id = go(client, pushed, "Push it.")
    wait_run(client, cid, run_id)
    answer_began(runner, pushed, monkeypatch, run_id)
    made = copy_of(runner, pushed, monkeypatch)
    git(made.root, "switch", "-q", "--ignore-other-worktrees", BRANCH)
    ctx = _sub_agent(client, runner, pushed, monkeypatch, run_id, cid)
    judged_ = partial(runner._risk_judged, exempt=False, cli=False)
    found = (harms(line, False), None)
    why, record = client.portal.call(judged_, ctx, line, ".", made.root, found)
    assert record["why"] == COPY_OWN_BRANCH and judged.calls == [], record
    assert not git(pushed.parent / ORIGIN, "branch", "--list", BRANCH)
