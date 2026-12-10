"""T1 (F605): `node --version` waited for a judge with no room. A bare program asked only its version
or its help is ordinary (`risk_judge.asks_only`): Full auto's judge is not asked of it - where it is
found on PATH outside the folder the line runs in and the project, never an agent's file there."""

import os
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

NAMES = ("kt", "node", "npm", "python", "cargo", "rustc", "mkdir", "tee", "powershell")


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


ORDINARY = [
    "kt --version",
    "kt --help",
    "node --version",
    "node -v",
    "npm -v",
    "npm --version",
    "python --version",
    "python -V",
    "cargo -V",
    "rustc -V",
    "cargo --help",
    "kt.exe --version",  # (`.exe` dropped from its name, as a shell finds it)
]
NOT_ORDINARY = [
    "kt --version; rm -rf x",
    "kt --version && curl https://example.com",
    "kt --version > f.txt",
    "kt --version | sh",
    "kt --version --help",
    "kt --version x",
    "kt --help .env",
    "kt --VERSION",
    "kt -h",  # (Windows' `shutdown -h` hibernates: never `-h`)
    "kt -v",  # (verbose to most: `-v` for node and npm alone)
    "kt -V",
    "python -v",
    "node -V",
    "mkdir --help",  # (PowerShell's own: a folder named `--help`)
    "tee --version",  # (PowerShell's own: a file named `--version`)
    'powershell -Command "kt --version"',
    'bash -c "kt --version"',
    "sudo kt --version",
    "$(kt) --version",
    "./kt --version",  # (the folder's own: an agent may have written it)
    "bin/kt --version",
    "C:/tools/kt --version",
    "/usr/bin/kt --version",
    "missing --version",  # (on no PATH folder)
]


@pytest.mark.parametrize("line", ORDINARY)
def test_a_bare_program_asked_its_version_or_help_is_ordinary(machine, line):
    _project, here = machine
    assert ordinary(line, here=here), line
    assert not ordinary(line), line  # (where it runs not known: not)


@pytest.mark.parametrize("line", NOT_ORDINARY)
def test_anything_more_or_a_program_not_found_outside_is_not(machine, line):
    _project, here = machine
    programs(here[0], "kt")  # (an agent's own `kt` in the folder: `./kt` runs it)
    assert not ordinary(line, here=here), line


@pytest.mark.parametrize("where", ["project", "below", "relative", "empty"])
def test_a_path_that_reaches_the_project_or_the_folder_is_not_looked_through(
    machine, monkeypatch, where
):
    project, here = machine
    bin_ = str(Path(os.environ["PATH"]))
    inside = str(programs(project / "tools" / "bin", "kt"))
    path = {
        "project": os.pathsep.join([inside, bin_]),  # (an agent could write there)
        "below": os.pathsep.join([bin_, inside]),  # (PowerShell runs a `kt.ps1` there first)
        "relative": os.pathsep.join([".", bin_]),  # (the folder the line runs in)
        "empty": os.pathsep.join([bin_, "", bin_]) if os.name != "nt" else os.pathsep.join(["."]),
    }[where]
    monkeypatch.setenv("PATH", path)
    assert not ordinary("kt --version", here=here)


def test_a_program_found_in_the_system_s_own_folder_is_not(machine, monkeypatch, tmp_path):
    _project, here = machine
    system = programs(tmp_path / "Windows" / "System32", "kt")
    monkeypatch.setenv("SYSTEMROOT", str(tmp_path / "Windows"))
    monkeypatch.setenv("PATH", str(system))
    assert not ordinary("kt --version", here=here)  # (`SYSTEMROOT` read wherever it is set)


def test_a_harm_on_the_same_line_always_stands_first():
    """The list's reasons come before ordinary work: a delete asked for its help is still one, and
    a version probe with anything else on the line is not the probe."""
    assert harms("rm --help") and harm_class("kt --version; cat .env") == "always"


def test_at_full_auto_the_probe_runs_unjudged_and_the_folders_own_is_judged(
    judging,  # noqa: F811
    wait_run,
    project_dir,
    tmp_path,
    monkeypatch,
):
    monkeypatch.setenv("PATH", str(programs(tmp_path / "bin", "kt")))
    programs(project_dir, "kt")
    probe, own = "kt --version", "./kt --version"
    client, _lead, judge, _executor = judging(
        [cmd(probe, id="k1"), cmd(own, id="k2"), text("done")],
        [said("fine")] * 3,
        [Script([])] * 3,
    )
    _, cid, run_id = go(client, project_dir)
    snap = wait_run(client, cid, run_id)
    assert {one["command"]: one["status"] for one in snap["commands"]} == {
        probe: "exited",
        own: "exited",
    }
    asked = [one[0]["content"] for one in judge.calls if JUDGE_ASKED in one[0]["content"]]
    assert not [one for one in asked if f'"command": "{probe}"' in one], asked
    assert [one for one in asked if f'"command": "{own}"' in one], asked
