"""Slice 4-D's review round (0.1.11): a line with a lone `&` (the shell runs what is before it in the
background, so `cd src & rm -rf build/` deletes at the top) and a delete handed to a package runner
(`uvx rm x`, `uv run rm x`, `npx rm x`, …) were never the judge's; 0.2.1 (no command card): each is a
harm the judge is asked of, its whole line shown. And a judge's "fine" holds for the tree it looked
at alone - where the command would run in another, it does not start."""

from pathlib import Path

import pytest

from app.shell.command_facts import limit
from app.shell.command_runner import CommandRunner, _same_tree
from app.shell.commands import harms
from app.toolbox.tools import ToolError
from app.workspace import Workspace
from tests.fakes import Script
from tests.test_agent_commands import cmd
from tests.test_agent_writes import edit
from tests.test_dal_takim import repo  # noqa: F401  (a fixture)
from tests.test_full_auto_judge import JUDGE_ASKED, said
from tests.test_full_auto_judge_copy import coder
from tests.test_judge_scenarios import judging  # noqa: F401  (a fixture)
from tests.test_take_in_scenarios import needs_git

pytestmark = [pytest.mark.judge, pytest.mark.no_po]

LONE_AMP = ["cd src & rm -rf build/", "cd src & rm build/keep", "cd docs & Remove-Item build/keep"]
RUNNERS = [
    "uv run rm hello.py",
    "poetry run rm hello.py",
    "pdm run rm hello.py",
    "pipenv run rm hello.py",
    "hatch run rm hello.py",
    "conda run rm hello.py",
    "rye run rm hello.py",
    "npm exec rm hello.py",
    "pnpm exec rm hello.py",
    "yarn exec rm hello.py",
    "npx rm hello.py",
    "uvx rm hello.py",
]


@pytest.fixture(autouse=True)
def _no_python_path(monkeypatch):
    monkeypatch.delenv("PYTHONPATH", raising=False)


PYTEST_BASETEMP = [
    "python -m pytest --basetemp=out",
    "py -m pytest --basetemp=build",
    "pytest --basetemp=out",
]


@pytest.mark.parametrize(
    "line",
    [
        *LONE_AMP,
        *RUNNERS,
        *PYTEST_BASETEMP,
        "cd src && rm build/keep",
        "./rm build/keep",
        r".\rm.ps1 src/a",
        "rm.exe x",
        "git.exe checkout -- x",
    ],
)
def test_each_is_a_harm_the_judge_is_asked_of_whatever_a_rule_says(line):
    # (0.2.1: no plain-line gate - `risk_judge.judges` is gone: every harm is judged, its whole
    # line shown, never let by on a rule or an earlier allow; none of these is a code limit)
    assert harms(line, False) and not limit(line)


def test_a_fine_holds_for_the_tree_it_looked_at_alone(tmp_path):
    seen, other = tmp_path / "copy", tmp_path / "other"
    seen.mkdir()
    other.mkdir()
    _same_tree(True, seen, seen)  # (the same tree: it runs)
    _same_tree(False, other, seen)  # (no judge's "fine" opened it: as before)
    with pytest.raises(ToolError):
        _same_tree(True, other, seen)


@needs_git
def test_a_sub_agents_fine_does_not_run_where_its_copy_resolves_elsewhere(
    judging, wait_run, repo, tmp_path, monkeypatch
):
    # (the copy dropped and made anew, or the project's folder given back, between the judge's look
    # and the run: `where()` resolves another tree than `seen`; a git project: its copy is its
    # branch's worktree, 0.2.0)
    project_dir = repo
    other = tmp_path / "elsewhere"
    (other / "src").mkdir(parents=True)
    real = CommandRunner.run

    async def run(self, *args, where=None, seen=None, **more):
        async def elsewhere():
            return Workspace(Path(other).resolve())

        moved = elsewhere if where is not None and seen is not None else where
        return await real(self, *args, where=moved, seen=seen, **more)

    monkeypatch.setattr(CommandRunner, "run", run)
    client, judge, executor, cid, run_id = coder(
        judging,
        project_dir,
        [edit(), cmd("rm src/app.py", id="k2")],
        [said("fine", "Asked for.")] * 4,
        [Script([])],
    )
    snap = wait_run(client, cid, run_id)
    (one,) = [c for c in snap["commands"] if c["command"] == "rm src/app.py"]
    assert one["status"] == "failed_to_start", one
    assert "another folder than Full auto's judge saw" in one["output"]
    asked = [one for one in judge.calls if JUDGE_ASKED in one[0]["content"]]
    assert executor.started == [] and len(asked) == 1
    assert (
        next(a for a in snap["agents"] if a["name"] == "Coder")["copy"]["state"] == "own"
    )  # (on its branch)
