"""T1 (F605): `node --version` waited for a judge with no room. One of eight programs (`_PROBED`)
asked only its version or its help is ordinary (`risk_judge.asks_only`): Full auto's judge is not asked of it - where it is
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

NAMES = ("git", "node", "npm", "python", "python3", "pip", "cargo", "rustc", "kt", "rails", "mvn")
NAMES += ("yarn", "mkdir", "tee", "powershell")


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
    "git --version",
    "git --help",
    "node --version",
    "node -v",
    "npm -v",
    "npm --version",
    "python --version",
    "python -V",
    "cargo -V",
    "rustc -V",
    "cargo --help",
    "pip --version",
    "python3 --help",
    "git.exe --version",  # (`.exe` dropped from its name, as a shell finds it)
]
NOT_ORDINARY = [
    # (T1 review F4: a fixed list - any other program may run the project's own files)
    "kt --version",
    "rails --version",  # (runs the project's bin/rails)
    "mvn --version",  # (reads .mvn/jvm.config)
    "yarn --version",  # (a shim: the project's yarnPath)
    "git\u00a0--version",  # (a space only PowerShell splits at)
    "git --version; rm -rf x",
    "git --version && curl https://example.com",
    "git --version > f.txt",
    "git --version | sh",
    "git --version --help",
    "git --version x",
    "git --help .env",
    "git --VERSION",
    "git -h",  # (Windows' `shutdown -h` hibernates: never `-h`)
    "git -v",  # (verbose to most: `-v` for node and npm alone)
    "git -V",
    "python -v",
    "node -V",
    "mkdir --help",  # (PowerShell's own: a folder named `--help`)
    "tee --version",  # (PowerShell's own: a file named `--version`)
    'powershell -Command "git --version"',
    'bash -c "git --version"',
    "sudo git --version",
    "$(git) --version",
    "./git --version",  # (the folder's own: an agent may have written it)
    "bin/git --version",
    "C:/tools/git --version",
    "/usr/bin/git --version",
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
    programs(here[0], "git")  # (an agent's own `git` in the folder: `./git` runs it)
    assert not ordinary(line, here=here), line


@pytest.mark.parametrize("where", ["project", "below", "relative", "empty"])
def test_a_path_that_reaches_the_project_or_the_folder_is_not_looked_through(
    machine, monkeypatch, where
):
    project, here = machine
    bin_ = str(Path(os.environ["PATH"]))
    inside = str(programs(project / "tools" / "bin", "git"))
    path = {
        "project": os.pathsep.join([inside, bin_]),  # (an agent could write there)
        "below": os.pathsep.join([bin_, inside]),  # (PowerShell runs a `git.ps1` there first)
        "relative": os.pathsep.join([".", bin_]),  # (the folder the line runs in)
        "empty": os.pathsep.join([bin_, "", bin_]) if os.name != "nt" else os.pathsep.join(["."]),
    }[where]
    monkeypatch.setenv("PATH", path)
    assert not ordinary("git --version", here=here)


def test_a_program_found_in_the_system_s_own_folder_is_not(machine, monkeypatch, tmp_path):
    _project, here = machine
    system = programs(tmp_path / "Windows" / "System32", "git")
    monkeypatch.setenv("SYSTEMROOT", str(tmp_path / "Windows"))
    monkeypatch.setenv("PATH", str(system))
    assert not ordinary("git --version", here=here)  # (`SYSTEMROOT` read wherever it is set)


# (cmd.exe runs a bare name from the folder first, and agy's hook runs its lines through `cmd /c`;
# which shell each CLI uses is not measured: a decision on names, the same on every platform)
PROBES = ["node -v", "npm -v", "python -V", "python3 -V", "pip --version", "git --version"]
PROBES += ["cargo -V", "rustc -V"]


@pytest.mark.parametrize("line", PROBES)
@pytest.mark.parametrize("ending", ["", ".cmd", ".bat", ".exe", ".ps1", ".com", ".CMD"])
def test_a_program_of_the_same_name_in_the_lines_folder_closes_the_door(machine, line, ending):
    _project, here = machine
    assert ordinary(line, here=here), line  # (the clean folder)
    name = line.split()[0]
    (here[0] / f"{name.upper() if ending == '.CMD' else name}{ending}").write_bytes(b"")
    assert not ordinary(line, here=here), (line, ending)


@pytest.mark.parametrize(
    "planted, line, shut",
    [
        # (only an ending a shell tries runs by the bare name: none, cmd's PATHEXT, .ps1, .sh)
        ("Cargo.toml", "cargo -V", False),
        ("node.json", "node -v", False),
        ("python.md", "python -V", False),
        ("git.txt", "git --version", False),
        ("cargo.cmd", "cargo -V", True),
        ("node.BAT", "node -v", True),
        ("python", "python -V", True),
        ("git.ps1", "git --version", True),
        ("npm.sh", "npm -v", True),
        ("pip.vbs", "pip --version", True),
        ("rustc.Js", "rustc -V", True),
    ],
)
def test_only_a_file_a_shell_would_run_by_that_name_closes_the_door(machine, planted, line, shut):
    _project, here = machine
    (here[0] / planted).write_bytes(b"")
    assert ordinary(line, here=here) is not shut, planted


def test_a_folder_too_full_to_look_through_closes_the_door(machine, monkeypatch):
    _project, here = machine
    monkeypatch.setattr("app.judge.risk_judge.MOST_LOOKED", 3)
    for name in ("a.txt", "b.txt", "c.txt"):
        (here[0] / name).write_bytes(b"")
    assert ordinary("git --version", here=here)  # (three looked at: none is git)
    (here[0] / "d.txt").write_bytes(b"")
    assert not ordinary("git --version", here=here)


@pytest.mark.parametrize("line", PROBES)
def test_agys_line_never_takes_the_door(machine, line):
    _project, here = machine
    assert ordinary(line, here=here) and not ordinary(line, here=here, blind=True), line


def test_a_harm_on_the_same_line_always_stands_first():
    """The list's reasons come before ordinary work: a delete asked for its help is still one, and
    a version probe with anything else on the line is not the probe."""
    assert harms("rm --help") and harm_class("git --version; cat .env") == "always"


def test_at_full_auto_the_probe_runs_unjudged_and_the_folders_own_is_judged(
    judging,  # noqa: F811
    wait_run,
    project_dir,
    tmp_path,
    monkeypatch,
):
    monkeypatch.setenv("PATH", str(programs(tmp_path / "bin", "git")))
    # (below the folder: a `git` in the folder itself closes the door - cmd.exe runs it first)
    programs(project_dir / "tools", "git")
    probe, own = "git --version", "./tools/git --version"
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
