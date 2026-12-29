"""A turn whose look at the project's git runs out of time as it begins (live: a busy computer): git
is not known then, which is not "no repository" - it is looked at again where it is needed, and
what that reads is never taken for the turn's start (a push is compared with that one)."""

import logging

import pytest

from app import git
from app.agent import lead_tools_mixin
from app.agent.git_tool_mixin import NO_REPOSITORY, NOT_IN_TIME
from app.judge.push_judge import NOT_READ_AT_START, project_moved
from tests.conftest import scaled
from tests.test_chat_flow import text
from tests.test_claim_scenarios import setup
from tests.test_dal_takim import on_branch, repo  # noqa: F401  (a fixture)
from tests.test_git_tool import acts, commands, offered, origin, told  # noqa: F401  (a fixture)
from tests.test_git_view import run
from tests.test_parallel import until
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import LONG, edit, needs_git

pytestmark = needs_git
NOT_THERE = "not the top folder of a git repository"


@pytest.fixture
def slow(monkeypatch):
    """`slow(n)`: the first `n` looks at git have no time at all, the next have plenty. Returns the
    time each look was given (None: a turn's start's own)."""
    real, looks = git.looked, []

    def set_to(times):
        def looked(project, seconds=None):
            looks.append(seconds)
            return real(project, 0.0 if len(looks) <= times else scaled(60))

        monkeypatch.setattr(git, "looked", looked)
        return looks

    return set_to


def late_lines(caplog):
    return [one.getMessage() for one in caplog.records if "did not answer in time" in one.msg]


def test_a_look_that_ran_out_is_not_none(repo, tmp_path):  # noqa: F811
    with pytest.raises(git.NotInTime):
        git.looked(repo, 0.0)
    assert git.looked(repo, scaled(60))["branch"] == "main"
    (tmp_path / "plain").mkdir()
    assert git.looked(tmp_path / "plain", 0.0) is None  # (no `.git`: git is not asked)


def test_a_branch_asked_for_after_a_slow_start_is_had(
    make_client,
    wait_run,
    repo,  # noqa: F811
    slow,
    caplog,
):
    looks = slow(2)
    with caplog.at_level(logging.WARNING, "app.agent"):
        client, cid, run_id = on_branch(
            make_client, repo, [step(edit("two", "TWO-agent")), text("A done")]
        )
        snap = wait_run(client, cid, run_id, timeout=LONG)
    (spawned,) = [one for one in snap["tool_calls"] if one["name"] == "spawn_agent"]
    assert NOT_THERE not in spawned["result"] and spawned["status"] != "failed", spawned
    # (its Coder outlives the answer: git is known by then to hold its branch)
    (merge,) = until(client, cid, lambda s: s["merges"], timeout=LONG)["merges"]
    assert merge["branch"]["name"] == "koloni/fix" and merge["branch"]["into"] == "main"
    assert looks[:3] == [None, None, lead_tools_mixin.LOOK_AGAIN_SECONDS]
    # Once a turn on the log, with how long it took and no word of where.
    (line,) = [one for one in late_lines(caplog) if run_id in one]
    assert "not known after" in line and str(repo) not in line and repo.name not in line, line


def test_still_slow_says_so_and_never_that_there_is_no_repository(
    make_client,
    wait_run,
    repo,  # noqa: F811
    slow,
):
    slow(1000)
    spawn = {"role": "Coder", "task": "x", "on_branch": "fix"}
    steps = {
        "Lead": [
            step(call("spawn_agent", spawn, "s1")),
            step(call("git", {"action": "status"}, "g2")),
            text("done"),
        ]
    }
    client, model, cid, run_id = setup(make_client, repo, steps, permission_mode="full_auto")
    snap = wait_run(client, cid, run_id, timeout=LONG)
    branch, tool = (one["result"] for one in snap["tool_calls"])
    assert NOT_IN_TIME.format(what="a branch: leave on_branch out") in branch, branch
    assert NOT_IN_TIME.format(what="the git tool") in tool, tool
    for said in (branch, tool):
        assert "install" not in said and "top folder" not in said, said
    # (both were offered, at every step: the tools are the same all through the turn)
    assert all("git" in names for names in offered(model)), offered(model)


def test_a_git_folder_git_says_is_none_is_told_as_none(make_client, wait_run, project_dir, caplog):
    """It answered: not slow, so no other look and the words of before."""
    (project_dir / ".git").write_text("nothing git knows\n")
    spawn = {"role": "Coder", "task": "x", "on_branch": "fix"}
    steps = {
        "Lead": [
            step(call("spawn_agent", spawn, "s1")),
            step(call("git", {"action": "status"}, "g2")),
            text("done"),
        ]
    }
    with caplog.at_level(logging.WARNING, "app.agent"):
        client, model, cid, run_id = setup(
            make_client, project_dir, steps, permission_mode="full_auto"
        )
        snap = wait_run(client, cid, run_id, timeout=LONG)
    branch, tool = (one["result"] for one in snap["tool_calls"])
    assert NOT_THERE in branch and NO_REPOSITORY in tool, (branch, tool)
    assert not any("git" in names for names in offered(model)) and not late_lines(caplog)


@pytest.mark.judge  # (a push typed as a command is looked at as a user's turn has it)
def test_with_a_start_not_known_the_git_tool_works_and_sends_nothing(
    make_client,
    wait_run,
    repo,  # noqa: F811
    origin,  # noqa: F811
    slow,
):
    """The later look is no start: a push - by the tool or typed as a command - and a pull request
    are refused as in a turn whose start was not read, though git answers now."""
    slow(2)
    there = run(origin, "rev-parse", "main")
    (repo / "a.txt").write_text("changed\n")
    run(repo, "commit", "-q", "-am", "mine")
    steps = acts(
        {"action": "status"},
        {"action": "push"},
        {"action": "pull_request", "title": "x"},
    )
    steps["Lead"].insert(3, step(call("run_command", {"command": "git push origin main"}, "c")))
    client, model, cid, run_id = setup(make_client, repo, steps, permission_mode="full_auto")
    runner = client.app.state.runner
    kept, real = [], runner._git_look_again

    async def look_again(ctx):
        known = await real(ctx)
        kept.append((runner._git_at[ctx.run_id], runner._word_start(ctx.run_id)))
        return known

    runner._git_look_again = look_again
    snap = wait_run(client, cid, run_id, timeout=LONG)
    said = [one["result"] for one in snap["tool_calls"]]
    assert told(model, 1).startswith("On main"), said
    assert len(said) == 4 and all(NOT_READ_AT_START in one for one in said[1:]), said
    assert kept and all(one == (None, None) for one in kept), kept
    assert run(origin, "rev-parse", "main") == there
    # (a push of an agent's from its branch's worktree asks for the project's start too)
    assert project_moved(repo, None) == NOT_READ_AT_START
    assert [status for _line, status, *_ in commands(client)] == ["refused"]


def test_no_start_read_a_push_is_refused_at_once_and_looks_at_nothing(
    make_client,
    wait_run,
    repo,  # noqa: F811
    slow,
):
    """Its answer is fixed: "try again" would send the model round in circles, a look at a time."""
    looks = slow(1000)
    steps = acts({"action": "push"}, {"action": "pull_request", "title": "x"})
    client, _model, cid, run_id = setup(make_client, repo, steps, permission_mode="full_auto")
    snap = wait_run(client, cid, run_id, timeout=LONG)
    said = [one["result"] for one in snap["tool_calls"]]
    assert len(said) == 2 and all(NOT_READ_AT_START in one for one in said), said
    assert looks == [None, None]  # (the turn's start's own)


def test_an_agent_with_no_branch_named_waits_for_one_later_look_a_turn(
    make_client,
    wait_run,
    repo,  # noqa: F811
    slow,
):
    looks = slow(1000)
    plain = {"role": "Coder", "task": "x"}
    lead = [
        step(call("spawn_agent", plain, "s1")),
        step(call("spawn_agent", plain, "s2")),
        step(call("spawn_agent", {**plain, "on_branch": "fix"}, "s3")),
        step(call("git", {"action": "status"}, "g4")),
        text("done"),
    ]
    steps = {"Lead": lead, "Coder": [text("A done"), text("B done")]}
    client, _model, cid, run_id = setup(make_client, repo, steps, permission_mode="full_auto")
    snap = wait_run(client, cid, run_id, timeout=LONG)
    said = {one["id"]: one["result"] for one in snap["tool_calls"]}
    assert len(said) == 4, said
    later = [one for one in looks if one == lead_tools_mixin.LOOK_AGAIN_SECONDS]
    # The first agent's, none for the second, then the named branch's and the git tool's.
    assert len(later) == 3, (looks, said)


def test_github_not_known_in_time_takes_nothing_of_the_later_look_back(
    make_client,
    wait_run,
    repo,  # noqa: F811
    slow,
    monkeypatch,
):
    slow(2)

    def late(_root):
        raise git.NotInTime

    monkeypatch.setattr(lead_tools_mixin, "_on_github", late)
    steps = acts({"action": "status"})
    client, model, cid, run_id = setup(make_client, repo, steps, permission_mode="full_auto")
    wait_run(client, cid, run_id, timeout=LONG)
    assert told(model, 1).startswith("On main"), told(model, 1)


def test_a_git_that_runs_out_after_the_look_does_not_end_the_turn(
    make_client,
    wait_run,
    repo,  # noqa: F811
    monkeypatch,
):
    """What is read beside the look - origin's address, what a push goes by - has the same limit."""

    def late(*_args):
        raise git.NotInTime("git did not answer in time")

    monkeypatch.setattr(lead_tools_mixin, "_on_github", late)
    monkeypatch.setattr(git, "push_address", late)
    client, cid, run_id = on_branch(
        make_client, repo, [step(edit("two", "TWO-agent")), text("A done")]
    )
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "succeeded", snap["runs"]
