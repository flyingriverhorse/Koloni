"""Slice 4-D's review round (0.1.11): a line with a lone `&` is never Full auto's judge's - the shell runs
what is before it in the background, so `cd src & rm -rf build/` deletes at the top, where the gate
did not look; a delete handed to a package runner (`uvx rm x`, `uv run rm x`, `npx rm x`, …) is never
the judge's - the runner fetches, syncs or picks what it runs; and a judge's "fine" holds for the
tree it looked at alone - where the command would run in another, it does not start."""

import asyncio
import os
import threading
from pathlib import Path

import pytest

from app.judge.risk_judge import _judged_part, judges
from app.shell.command_runner import CommandRunner, _same_tree
from app.shell.commands import POWERSHELL
from app.toolbox.tools import ToolError
from app.workspace import Workspace
from tests.conftest import scaled
from tests.fakes import Script
from tests.keyed import OWN
from tests.test_agent_commands import cmd
from tests.test_agent_writes import edit
from tests.test_away_scenarios import ended, proposed_in, to_do
from tests.test_chat_flow import text
from tests.test_full_auto_judge import go, said
from tests.test_full_auto_judge_copy import coder
from tests.test_full_auto_judge_list import link, unlink
from tests.test_full_auto_judge_night import (
    GONE_WORDS,
    ONE,
    all_parked_unjudged,
    asked_of,
    away_night,
    lines,
    parked_rows,
)
from tests.test_judge_scenarios import judging  # noqa: F401  (a fixture)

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


@pytest.mark.parametrize("line", [*LONE_AMP, *RUNNERS])
@pytest.mark.parametrize("unattended", [False, True])
def test_a_lone_ampersand_or_a_package_runner_is_never_the_judges(line, unattended):
    assert not judges(line, unattended=unattended)
    assert not judges(line, POWERSHELL, unattended=unattended)


@pytest.mark.parametrize(
    "line", ["cd src && rm build/keep", "cd src; rm build/keep", "rm hello.py"]
)
def test_a_cd_chained_or_a_plain_delete_is_the_judges_as_before(line):
    # (`&&` and `;` run the delete after the cd, in src/: the gate looks there - `on_disk`)
    assert judges(line) and judges(line, unattended=True)


@pytest.mark.parametrize("line", ["cd src & rm -rf build/", "python -m pytest --basetemp=build"])
def test_a_delete_reaching_a_junction_at_the_copys_top_is_parked_at_night_unjudged(
    judging, wait_run, project_dir, tmp_path, line
):
    # (`build` at the copy's top made a junction while the judge looked at an earlier line: a lone
    # `&` never reaches the judge; pytest's `--basetemp=build` does, and `on_disk` sees the link -
    # parked, as the list parks it, either way)
    (project_dir / "src").mkdir()
    looked, release = threading.Event(), threading.Event()
    outside = tmp_path / "outside"
    (outside / "keep").mkdir(parents=True)

    async def held(_on_delta):
        looked.set()
        await asyncio.to_thread(release.wait, scaled(20))
        return said("fine", "Old docs.")

    client, _lead, judge, executor = judging(
        [to_do(ONE), text("on your To-do"), *lines("rm -rf docs", line), text("one done")],
        [held, *[said("fine")] * 6],
        [Script([])],
    )
    pid, cid, run_id = go(client, project_dir, GONE_WORDS)
    wait_run(client, cid, run_id)
    assert client.post(
        f"/api/conversations/{cid}/away", json={"task_ids": proposed_in(client, cid)}, headers=OWN
    ).is_success
    made = None
    try:
        assert looked.wait(scaled(10))
        (copy,) = [one for one in client.app.state.runner._copies.values() if one]
        made = copy.root / "build"
        link(made, outside)
        release.set()
        (job,) = ended(client, pid)["jobs"]
        (row,) = parked_rows(client)
        assert row.what == line and row.data["judge"] is None
        assert [one for one, _cwd in executor.started] == ["rm -rf docs"]
        assert len(asked_of(judge)) == 1 and (outside / "keep").exists()
        assert job["why"] == "1 parked"
    finally:
        release.set()
        if made is not None and os.path.lexists(made):
            unlink(made)


PYTEST_BASETEMP = [
    "python -m pytest --basetemp=out",
    "py -m pytest --basetemp=build",
    "pytest --basetemp=out",
]


@pytest.mark.parametrize("line", PYTEST_BASETEMP)
def test_pytest_by_python_m_empties_its_basetemp_under_the_judge_again(line):
    assert judges(line) and judges(line, POWERSHELL) and judges(line, unattended=True)


@pytest.mark.parametrize(
    "line", ["python -m pip install x", "python -c \"import shutil; shutil.rmtree('src')\""]
)
def test_no_other_python_line_is_the_judges_through_that_arm(line):
    # (as before: no harm the list reads - Full auto's judge looks at them as at any other line)
    assert not _judged_part(line) and not judges(line) and not judges(line, POWERSHELL)


@pytest.mark.parametrize(
    "line", ["./rm build/keep", r".\rm.ps1 src/a", r".\rm src/a", "bin/rm x", "/bin/rm x"]
)
def test_a_script_named_like_a_delete_program_is_not_that_program(line):
    assert not judges(line) and not judges(line, POWERSHELL) and not _judged_part(line)


@pytest.mark.parametrize("line", ["rm.exe x", "git.exe checkout -- x"])
def test_the_program_by_its_own_name_with_exe_is_judged_as_before(line):
    assert judges(line) and judges(line, POWERSHELL)


@pytest.mark.parametrize("line", ["uvx rm hello.py", "uv run rm hello.py"])
def test_a_delete_handed_to_a_package_runner_is_parked_at_night_unjudged(
    judging, wait_run, project_dir, line
):
    client, judge, executor, _done, job = away_night(
        judging, wait_run, project_dir, lines(line), [said("fine")] * 6
    )
    all_parked_unjudged(client, judge, executor, job, [line])


def test_a_fine_holds_for_the_tree_it_looked_at_alone(tmp_path):
    seen, other = tmp_path / "copy", tmp_path / "other"
    seen.mkdir()
    other.mkdir()
    _same_tree(True, seen, seen)  # (the same tree: it runs)
    _same_tree(False, other, seen)  # (no judge's "fine" opened it: as before)
    with pytest.raises(ToolError):
        _same_tree(True, other, seen)


def test_a_sub_agents_fine_does_not_run_where_its_copy_resolves_elsewhere(
    judging, wait_run, project_dir, tmp_path, monkeypatch
):
    # (the copy dropped and made anew, or the project's folder given back, between the judge's look
    # and the run: `where()` resolves another tree than `seen`)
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
    assert executor.started == [] and len(asked_of(judge)) == 1
