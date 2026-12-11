"""A program asked only its version or its help (`node --version`, `git --help`, `python -V`) is
judged like any other command (0.1.14). 0.1.13 let eight programs' probes by Full auto's judge where
found on PATH outside the folder and the project (F605: the judge had no room); the judge is always
asked since, every judge out of room runs it as with the judge off, and the door - a rule table
that needed a second guard and two review rounds - is gone."""

from pathlib import Path

import pytest

from app.judge.risk_judge import ordinary
from app.shell.commands import harm_class, harms
from tests.fakes import Script
from tests.test_agent_commands import cmd
from tests.test_chat_flow import text
from tests.test_full_auto_judge import JUDGE_ASKED, go, said
from tests.test_judge_scenarios import judging  # noqa: F401  (a fixture)

pytestmark = [pytest.mark.judge, pytest.mark.no_po]

NAMES = ("git", "node", "npm", "python", "python3", "pip", "cargo", "rustc")


def programs(folder: Path, *names: str) -> Path:
    """Each of `names` a program in `folder` as a shell finds one: `x.exe` (Windows' PATHEXT) and
    `x`, executable (elsewhere)."""
    folder.mkdir(parents=True, exist_ok=True)
    for name in names:
        for one in (folder / name, folder / f"{name}.exe"):
            one.write_bytes(b"")
            one.chmod(0o755)
    return folder


@pytest.fixture
def machine(tmp_path, monkeypatch):
    """A project, the folder a line runs in (its root) and a PATH of one folder outside both."""
    project = (tmp_path / "proj").resolve()
    project.mkdir()
    monkeypatch.setenv("PATH", str(programs(tmp_path / "bin", *NAMES)))
    return project, (project, project)


PROBES = [
    "git --version",
    "git --help",
    "node --version",
    "node -v",
    "npm -v",
    "npm --version",
    "python --version",
    "python -V",
    "python3 --help",
    "pip --version",
    "cargo -V",
    "cargo --help",
    "rustc -V",
    "git.exe --version",
]


@pytest.mark.parametrize("line", PROBES)
def test_a_version_or_help_probe_is_no_ordinary_work(machine, line):
    # (found on PATH outside the project, the folder clean: the 0.1.13 door's best case)
    _project, here = machine
    assert not ordinary(line, here=here), line
    assert not ordinary(line), line


def test_a_test_runners_own_verbose_flag_is_ordinary_as_its_other_options():
    # (`pytest -v` was taken for a probe and refused by it; `python -m pytest -v` never was)
    assert ordinary("pytest -v") and ordinary("python -m pytest -v")


def test_a_harm_on_the_same_line_always_stands_first():
    """The list's reasons come before the judge: a delete asked for its help is still one."""
    assert harms("rm --help") and harm_class("git --version; cat .env") == "always"


def test_at_full_auto_the_judge_is_asked_of_a_probe(
    judging,  # noqa: F811
    wait_run,
    project_dir,
    tmp_path,
    monkeypatch,
):
    monkeypatch.setenv("PATH", str(programs(tmp_path / "bin", "git")))
    probe = "git --version"
    client, _lead, judge, _executor = judging(
        [cmd(probe, id="k1"), text("done")],
        [said("fine")] * 2,
        [Script([])] * 2,
    )
    _, cid, run_id = go(client, project_dir)
    snap = wait_run(client, cid, run_id)
    assert {one["command"]: one["status"] for one in snap["commands"]} == {probe: "exited"}
    asked = [one[0]["content"] for one in judge.calls if JUDGE_ASKED in one[0]["content"]]
    assert [one for one in asked if f'"command": "{probe}"' in one], asked
