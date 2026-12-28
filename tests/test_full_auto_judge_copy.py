"""Slice 4-D (0.1.11), the day: in a turn you watch at Full auto, a sub-agent whose commands KOLONİ
runs in its working copy gets what the Orchestrator gets in the project (K3) - a plain delete inside
its copy runs on Full auto's judge's own "fine", its "risky" is refused (0.2.1: no card). A
recursive delete in a copy with linked dependency folders is put to the judge told so; a link made
while the judge looked is not run. (Its copy is its branch's worktree since 0.2.0.)"""

import asyncio
import os
import threading

import pytest

from app.judge import risk_judge
from tests.conftest import scaled
from tests.fakes import Script
from tests.test_agent_commands import cmd
from tests.test_agent_writes import edit
from tests.test_chat_flow import text
from tests.test_full_auto_judge import JUDGE_ASKED, go, said, settled
from tests.test_full_auto_judge_list import link, unlink
from tests.test_git_view import own_git  # noqa: F401  (a fixture)
from tests.test_judge_scenarios import judging  # noqa: F401  (a fixture)
from tests.test_spawn import call, spawn, step
from tests.test_take_in_scenarios import needs_git, repository

pytestmark = [pytest.mark.judge, pytest.mark.no_po, needs_git]

RISKY = "It deletes the user's module."


@pytest.fixture(autouse=True)
def _no_python_path(monkeypatch):
    monkeypatch.delenv("PYTHONPATH", raising=False)


def coder(judging, project_dir, coder_steps, verdicts, scripts=(), **more):
    """A chat at Full auto whose Orchestrator hands the work to a Coder playing `coder_steps` - in a
    git repository (made here unless it is one): the Coder works in its branch's worktree, its
    working copy (0.2.0)."""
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


def test_a_sub_agents_risky_delete_is_refused(judging, wait_run, own_git):
    project_dir = own_git
    client, judge, executor, cid, run_id = coder(
        judging,
        project_dir,
        [edit(), cmd("rm src/app.py", id="k2")],
        [said("risky", RISKY)] * 4,
    )
    snap = settled(client, cid, run_id)
    (one,) = [c for c in snap["commands"] if c["command"] == "rm src/app.py"]
    assert one["status"] == "refused" and one["judged"]["why"] == RISKY, one
    assert executor.started == [] and len(asked_of(judge)) == 1


def test_a_recursive_delete_in_a_copy_with_linked_folders_is_judged_told_so(
    judging, wait_run, own_git
):
    project_dir = own_git
    # (a dependency folder git ignores: its branch's worktree links it, as a copy did - 0.2.1:
    # the judge is told, a "copy" fact, and its "risky" refuses it)
    (project_dir / ".gitignore").write_text("node_modules/\n")
    (project_dir / "node_modules" / "pkg").mkdir(parents=True)
    (project_dir / "node_modules" / "pkg" / "index.js").write_text("// the project's own\n")
    client, judge, executor, cid, run_id = coder(
        judging, project_dir, [edit(), cmd("rm -rf src", id="k2")], [said("risky", RISKY)] * 4
    )
    snap = settled(client, cid, run_id)
    (one,) = [c for c in snap["commands"] if c["command"] == "rm -rf src"]
    assert one["status"] == "refused" and executor.started == []
    (prompt,) = asked_of(judge)
    assert "links to the project" in " ".join(one["judged"]["facts"]), prompt[-3000:]
    assert risk_judge.GUIDANCE["copy"] in prompt
    assert (project_dir / "node_modules" / "pkg" / "index.js").exists()


def test_a_link_made_in_the_copy_while_the_judge_looked_is_not_run(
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
        snap = settled(client, cid, run_id)
        (one,) = [c for c in snap["commands"] if c["command"] == "rm -rf build"]
        assert one["status"] == "refused" and one["judged"]["why"] == risk_judge.CHANGED_AFTER
        assert executor.started == [] and (outside / "keep").exists()
    finally:
        release.set()
        if made is not None and os.path.lexists(made):
            unlink(made)


@pytest.mark.usefixtures("kept_roles")
def test_a_first_command_before_its_lines_branch_is_made_runs_in_its_copy_on_a_fine(
    judging, wait_run, own_git
):
    """Moved from the parked old-order tests (K3b-1): an Architect's line has no branch until its
    Coder's first write or command. 0.2.1: the judge looks at the project's tree; on its "fine" the
    copy is made and the delete runs there, what it names being as the judge saw it (K3)."""
    project_dir = own_git
    (project_dir / "src").mkdir(exist_ok=True)
    (project_dir / "src" / "app.py").write_text("print('app')\n")
    if not (project_dir / ".git").exists():
        repository(project_dir)
    architect = {"role": "Architect", "task": "tidy src", "background": False}
    client, _lead, judge, executor = judging(
        {
            "Lead": [step(call("spawn_agent", architect, "a")), text("done")],
            "Architect": [spawn("Coder", "tidy src"), text("designed")],
            "Coder": [cmd("rm src/app.py", id="k2"), text("tidied")],
        },
        [said("fine", "Asked for.")] * 4,
        [Script([])],
    )
    _pid, cid, run_id = go(client, project_dir, "tidy src")
    snap = settled(client, cid, run_id)
    (one,) = [c for c in snap["commands"] if c["command"] == "rm src/app.py"]
    assert one["status"] == "exited" and one["judged"]["verdict"] == "fine", one
    assert in_a_copy(executor, project_dir) and (project_dir / "src" / "app.py").exists()


@pytest.mark.usefixtures("kept_roles")
@pytest.mark.usefixtures("this_python_first")  # (its python, judged fine, runs)
def test_a_judged_first_command_makes_the_architects_branch_only_once_it_may_run(
    make_client, wait_run, project_dir, monkeypatch
):
    """0.2.1 (the pytest sibling's finding): a first command the judge looks at makes nothing -
    refused, nothing is left behind; let run, it makes the Architect's branch there, and the work
    waits on the Architect's card."""
    from app.agent.risk_judge_mixin import RiskJudgeMixin
    from tests.test_copy_runner import commands, run
    from tests.test_k3b_routes import ARCHITECT, LONG, agent_named, branches, cards, turn
    from tests.test_take_in_scenarios import ready
    from tests.turn_helpers import judge_says

    ready(project_dir)
    made, secret = "open('notes.txt','w').write('m')", ".env"
    first, second = f'python -c "print(1)" {secret}', f'python -c "{made}" {secret}'
    asked = judge_says(monkeypatch, "refuse", only=[first])
    answer, seen = RiskJudgeMixin._judge_once, []

    async def looking(*args, **more):
        seen.append(branches(project_dir))  # (what git holds as the judge looks: nothing made)
        return await answer(*args, **more)

    monkeypatch.setattr(RiskJudgeMixin, "_judge_once", looking)
    script = {
        "Lead": [step(call("spawn_agent", ARCHITECT, "a")), text("led")],
        "Architect": [step(call("spawn_agent", {"role": "Coder", "task": "x"}, "c")), text("ok")],
        "Coder": [step(run(first, "c1")), step(run(second, "c2")), text("A done")],
    }
    client, cid, run_id = turn(make_client, project_dir, script, permission_mode="full_auto")
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert asked == [first, second] and seen == ["", ""], (asked, seen)
    assert [st for _c, st in commands(snap)] == ["refused", "exited"]
    branch = (agent_named(client, "Architect").copy or {}).get("on_branch") or ""
    assert branch.startswith("koloni/architect-"), agent_named(client, "Architect").copy
    (card,) = cards(client)
    assert card.branch["name"] == branch and card.taken.get("waits"), (card.branch, card.taken)
    assert not (project_dir / "notes.txt").exists()


def test_a_first_command_naming_the_project_is_judged_told_so_before_its_copy_is_made(
    judging, wait_run, own_git
):
    # (its copy not made yet: what it names of the project is the judge's `copy` fact all the
    # same - `copy_reason` with no tree - and refused, it touches neither the project nor a copy)
    project_dir = own_git
    line = f"rm -rf {(project_dir / 'src').as_posix()}"
    client, judge, executor, cid, run_id = coder(
        judging, project_dir, [cmd(line, id="k2")], [said("risky", RISKY)] * 4
    )
    snap = settled(client, cid, run_id)
    (one,) = [c for c in snap["commands"] if c["command"] == line]
    assert one["status"] == "refused" and executor.started == []
    (prompt,) = asked_of(judge)
    assert risk_judge.GUIDANCE["copy"] in prompt, one["judged"]
    assert (project_dir / "src" / "app.py").exists()
