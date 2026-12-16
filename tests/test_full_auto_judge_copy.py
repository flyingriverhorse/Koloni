"""Slice 4-D (0.1.11), the day: in a turn you watch at Full auto, a sub-agent whose commands KOLONİ
runs in its working copy gets what the Orchestrator gets in the project (K3) - a plain delete inside
its copy runs on Full auto's judge's own "fine", its "risky" is the judge's card (or its refusal).
A recursive delete in a copy with linked dependency folders is never put to the judge; a link made
while the judge looked is a card. (Its copy is its branch's worktree since 0.1.14, made before its
first step: no first command comes before it.)"""

import asyncio
import os
import threading

import pytest

from app.agent import take_in_gates
from app.shell.commands import DELETES_THROUGH_LINKS
from tests.conftest import scaled
from tests.fakes import Script
from tests.test_agent_commands import cmd
from tests.test_agent_writes import edit
from tests.test_chat_flow import text
from tests.test_full_auto_judge import JUDGE_ASKED, card, go, said, settled
from tests.test_full_auto_judge_list import link, unlink
from tests.test_git_view import own_git  # noqa: F401  (a fixture)
from tests.test_judge_scenarios import judging  # noqa: F401  (a fixture)
from tests.test_spawn import call, spawn, step
from tests.test_take_in_scenarios import git as run_git
from tests.test_take_in_scenarios import needs_git, repository


@pytest.fixture(autouse=True)
def take_in_on(monkeypatch):
    monkeypatch.setattr(take_in_gates, "ON", True)


pytestmark = [pytest.mark.judge, pytest.mark.no_po, needs_git]

RISKY = "It deletes the user's module."


@pytest.fixture(autouse=True)
def _no_python_path(monkeypatch):
    monkeypatch.delenv("PYTHONPATH", raising=False)


def coder(judging, project_dir, coder_steps, verdicts, scripts=(), **more):
    """A chat at Full auto whose Orchestrator hands the work to a Coder playing `coder_steps` - in a
    git repository (made here unless it is one): the Coder works in its branch's worktree, its
    working copy (0.1.14)."""
    (project_dir / "src").mkdir(exist_ok=True)
    (project_dir / "src" / "app.py").write_text("print('app')\n")
    if not (project_dir / ".git").exists():
        repository(project_dir)
    client, _lead, judge, executor = judging(
        {
            "Lead": [spawn("Coder", "tidy src"), text("done")],
            "Coder": [*coder_steps, text("tidied")],
        },
        verdicts,
        list(scripts),
    )
    _pid, cid, run_id = go(client, project_dir, "tidy src", **more)
    return client, judge, executor, cid, run_id


def asked_of(judge):
    return [one[0]["content"] for one in judge.calls if JUDGE_ASKED in one[0]["content"]]


def in_a_copy(executor, project_dir):
    return all(
        os.path.realpath(cwd) != os.path.realpath(project_dir) for _l, cwd in executor.started
    )


def test_a_sub_agents_plain_delete_in_its_copy_runs_on_the_judges_fine(judging, wait_run, own_git):
    project_dir = own_git
    client, judge, executor, cid, run_id = coder(
        judging,
        project_dir,
        [edit(), cmd("rm src/app.py", id="k2")],
        [said("fine", "Asked for.")] * 4,
        [Script([])],
    )
    snap = wait_run(client, cid, run_id)
    (ran,) = [one for one in snap["commands"] if one["command"] == "rm src/app.py"]
    assert ran["status"] == "exited" and (ran["judged"]["verdict"]) == "fine", ran
    assert [line for line, _cwd in executor.started] == ["rm src/app.py"]
    assert in_a_copy(executor, project_dir) and (project_dir / "src" / "app.py").exists()
    assert (
        next(a for a in snap["agents"] if a["name"] == "Coder")["copy"]["state"] == "own"
    )  # (on its branch)
    assert len(asked_of(judge)) == 1


@pytest.mark.parametrize("risky", ["ask", "refuse"])
def test_a_sub_agents_risky_delete_is_the_judges_card_or_its_refusal(
    judging, wait_run, own_git, risky
):
    project_dir = own_git
    client, judge, executor, cid, run_id = coder(
        judging,
        project_dir,
        [edit(), cmd("rm src/app.py", id="k2")],
        [said("risky", RISKY)] * 4,
        risky=risky,
    )
    if risky == "ask":  # (the user is there: a card, never parked)
        asked = card(client, cid)
        assert asked["status"] == "proposed" and asked["command"] == "rm src/app.py"
        assert (asked["judged"]["verdict"], asked["judged"]["why"]) == ("risky", RISKY)
    snap = settled(client, cid, run_id)
    (one,) = [c for c in snap["commands"] if c["command"] == "rm src/app.py"]
    assert one["status"] == ("rejected" if risky == "ask" else "refused"), one
    assert executor.started == [] and len(asked_of(judge)) == 1


def test_a_recursive_delete_in_a_copy_with_linked_folders_is_its_card_unjudged(
    judging, wait_run, own_git
):
    project_dir = own_git
    # (a dependency folder git ignores: its branch's worktree links it, as a copy did)
    (project_dir / ".gitignore").write_text("node_modules/\n")
    (project_dir / "node_modules" / "pkg").mkdir(parents=True)
    (project_dir / "node_modules" / "pkg" / "index.js").write_text("// the project's own\n")
    client, judge, executor, cid, run_id = coder(
        judging, project_dir, [edit(), cmd("rm -rf src", id="k2")], [said("fine")] * 4
    )
    asked = card(client, cid)
    assert asked["command"] == "rm -rf src"
    snap = settled(client, cid, run_id)
    (call,) = [c for c in snap["tool_calls"] if c["provider_call_id"] == "k2"]
    assert call["why_asked"] == DELETES_THROUGH_LINKS
    assert asked_of(judge) == [] and executor.started == []
    assert (project_dir / "node_modules" / "pkg" / "index.js").exists()


def test_a_link_made_in_the_copy_while_the_judge_looked_is_its_card(
    judging, wait_run, own_git, tmp_path
):
    project_dir = own_git
    looked, release = threading.Event(), threading.Event()
    outside = tmp_path / "outside"
    (outside / "keep").mkdir(parents=True)

    async def held(_on_delta):
        looked.set()
        await asyncio.to_thread(release.wait, scaled(20))
        return said("fine", "Build output.")

    client, judge, executor, cid, run_id = coder(
        judging, project_dir, [edit(), cmd("rm -rf build", id="k2")], [held, *[said("fine")] * 3]
    )
    made = None
    try:
        assert looked.wait(scaled(10))
        (copy,) = [one for one in client.app.state.runner._copies.values() if one]
        made = copy.root / "build"
        link(made, outside)
        release.set()
        asked = card(client, cid)
        assert asked["command"] == "rm -rf build"
        settled(client, cid, run_id)
        assert executor.started == [] and (outside / "keep").exists()
    finally:
        release.set()
        if made is not None and os.path.lexists(made):
            unlink(made)


def test_a_first_command_before_its_lines_branch_is_made_keeps_the_lists_card(
    judging, wait_run, own_git
):
    """Moved from test_full_auto_judge_copy_old_order (K3b-1): an Architect's line has no branch
    until its Coder's first write or command - that command, judged before any tree is made, keeps
    the list's card (the judge's "fine" opens nothing), and refused, it makes no branch at all."""
    project_dir = own_git
    (project_dir / "src").mkdir(exist_ok=True)
    (project_dir / "src" / "app.py").write_text("print('app')\n")
    if not (project_dir / ".git").exists():
        repository(project_dir)
    architect = {"role": "Architect", "task": "tidy src", "background": False}
    client, _lead, _judge, executor = judging(
        {
            "Lead": [step(call("spawn_agent", architect, "a")), text("done")],
            "Architect": [spawn("Coder", "tidy src"), text("designed")],
            "Coder": [cmd("rm src/app.py", id="k2"), text("tidied")],
        },
        [said("fine", "Asked for.")] * 4,
        [],
    )
    _pid, cid, run_id = go(client, project_dir, "tidy src")
    asked = card(client, cid, seconds=30)
    assert asked["command"] == "rm src/app.py" and asked["danger"] == "Deletes files or disks."
    settled(client, cid, run_id)
    assert executor.started == []
    assert run_git(project_dir, "branch", "--list", "koloni/*") == ""  # (refused: no branch)
