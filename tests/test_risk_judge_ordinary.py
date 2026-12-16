"""Part B of the gate (0.1.11): the project's own venv's Python running pytest is ordinary work -
Full auto's judge is not asked of it (`risk_judge.own_python`: the interpreter's folder the real
`Scripts` / `bin` of the project's own `.venv` / `venv`, in a working copy the base project's, and
no write of an agent's file tool under the venv still stands: `_planted`). And a file counts as an
agent's where it holds any version an agent wrote of it, not only the newest
(`proof_style.still_written`)."""

import functools
import os
import sys

import pytest

from app.agent.ctx import Ctx
from app.agent.risk_judge_mixin import planted_program
from app.checked.proof_style import still_written
from app.judge import risk_judge
from app.judge.risk_judge import ordinary, own_python
from app.shell.command_runner import _planted
from app.workspace import sha256_text
from tests.fakes import Script
from tests.test_agent_commands import cmd
from tests.test_agent_writes import write
from tests.test_chat_flow import text
from tests.test_full_auto_judge import JUDGE_ASKED, go, link, said
from tests.test_judge_scenarios import judging  # noqa: F401  (a fixture)
from tests.test_planted_program import project  # noqa: F401  (a fixture)

pytestmark = [pytest.mark.judge, pytest.mark.no_po]
WINDOWS = sys.platform == "win32"
FOLDS = sys.platform in ("win32", "darwin")  # (a case-blind disk: a name case-folded)


@pytest.fixture(autouse=True)
def _no_python_path(monkeypatch):
    """W4: a PYTHONPATH in the shell the tests run from makes every Python line one that reads it."""
    monkeypatch.delenv("PYTHONPATH", raising=False)


def made(root, *rels):
    """Each of `rels` an empty file under `root` (its folders made)."""
    for rel in rels:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes(b"")
    return root


# --- the project's own venv's Python running pytest ---------------------------------------------


@pytest.mark.parametrize(
    "files, line, ordinary_",
    [
        ([".venv/Scripts/python.exe"], ".venv/Scripts/python.exe -m pytest", True),
        ([".venv/bin/python"], ".venv/bin/python -m pytest -q", True),
        (["venv/bin/python3"], "venv/bin/python3 -m pytest -x -k slow tests/test_a.py", True),
        (["venv/Scripts/python.exe"], "./venv/Scripts/python.exe -m pytest --tb=short", True),
        # (`_ORDINARY["pytest"]`'s options alone, nothing after the line)
        ([".venv/bin/python"], ".venv/bin/python -m pytest -p evil", False),
        ([".venv/bin/python"], ".venv/bin/python -m pytest --cov=.", False),
        ([".venv/bin/python"], ".venv/bin/python -m pytest ../other", False),
        ([".venv/bin/python"], ".venv/bin/python -m pytest && curl https://x", False),
        # (pytest as a module alone: no other module, script or program of the venv's)
        ([".venv/bin/python"], ".venv/bin/python -m mypy app", False),
        ([".venv/bin/python"], ".venv/bin/python gen.py", False),
        ([".venv/bin/python"], ".venv/bin/python -c 1", False),
        ([".venv/bin/ruff"], ".venv/bin/ruff check", False),
        ([".venv/bin/pytest"], ".venv/bin/pytest -q", False),
        # (no such file; an interpreter anywhere else in the project, a sub-project's venv)
        ([], ".venv/bin/python -m pytest", False),
        (["tools/python"], "tools/python -m pytest", False),
        (["tools/.venv/bin/python"], "tools/.venv/bin/python -m pytest", False),
        (["x/.venv/bin/python"], "x/../.venv/bin/python -m pytest", False),
        # (a share or a device: never looked up)
        ([], "\\\\server\\share\\.venv\\Scripts\\python.exe -m pytest", False),
        ([], "//server/share/.venv/bin/python -m pytest", False),
    ],
)
def test_the_projects_own_venvs_python_running_pytest_is_ordinary(tmp_path, files, line, ordinary_):
    made(tmp_path, *files)
    assert ordinary(line, npm_run=True, here=(tmp_path, tmp_path)) is ordinary_
    # (no place given - a caller that cannot look -: never)
    assert not ordinary(line, npm_run=True)


def test_by_its_windows_spelling_where_that_is_a_path(tmp_path):
    made(tmp_path, ".venv/Scripts/python.exe")
    line = ".venv\\Scripts\\python.exe -m pytest -q"
    assert ordinary(line, here=(tmp_path, tmp_path)) is WINDOWS


def test_a_whole_path_to_it_or_one_out_of_the_project_is_not(tmp_path):
    project = made(tmp_path / "p", ".venv/bin/python")
    assert not ordinary(
        f"{project / '.venv' / 'bin' / 'python'} -m pytest", here=(project, project)
    )
    made(tmp_path, ".venv/bin/python")
    assert not ordinary("../.venv/bin/python -m pytest", here=(project, project))


def test_in_a_folder_below_the_root_a_venv_there_is_not_the_projects(tmp_path):
    made(tmp_path, ".venv/bin/python", "sub/.venv/bin/python")
    assert not ordinary(".venv/bin/python -m pytest", here=(tmp_path / "sub", tmp_path))
    assert own_python(".venv/bin/python", (tmp_path, tmp_path))


def test_a_link_out_of_the_projects_venv_is_not_its_own(tmp_path):
    # (a folder link: a junction on Windows - no privilege -, a symlink elsewhere)
    outside = made(tmp_path / "outside", "env/bin/python", "bin/python")
    project = (tmp_path / "p").resolve()
    project.mkdir()
    link(outside / "env", project / ".venv")  # (the venv itself a link out)
    assert not ordinary(".venv/bin/python -m pytest", here=(project, project))
    other = (tmp_path / "q").resolve()
    (other / "venv").mkdir(parents=True)
    link(outside / "bin", other / "venv" / "bin")  # (a link on the way to python)
    assert not ordinary("venv/bin/python -m pytest", here=(other, other))


def test_a_working_copys_venv_is_the_projects_through_its_link(tmp_path):
    # (correction 5: a copy's `.venv` is a junction into the project's - its real path is there)
    project = made((tmp_path / "p").resolve(), ".venv/bin/python")
    copy, own = (
        (tmp_path / "copy").resolve(),
        made((tmp_path / "own").resolve(), ".venv/bin/python"),
    )
    copy.mkdir()
    link(project / ".venv", copy / ".venv")
    line = ".venv/bin/python -m pytest -q"
    assert ordinary(line, here=(copy, project))
    # (a venv of the copy's own, or the copy taken for the project: not the project's)
    assert not ordinary(line, here=(own, project))
    assert not ordinary(line, here=(copy, copy))


@pytest.mark.parametrize(
    "name, ordinary_",
    [
        ("python", True),
        ("python3", True),
        ("python3.12", True),
        ("python3.14", True),
        ("python.exe", True),
        ("Python.EXE", FOLDS),
        ("py.exe", False),
        ("py", False),
        ("pythonw.exe", False),
        ("pythonw", False),
        ("python2", False),
        ("python3.exe", False),
        ("python3.x", False),
        ("python-evil", False),
    ],
)
def test_the_venvs_python_by_its_name(tmp_path, name, ordinary_):
    made(tmp_path, f".venv/bin/{name}")
    assert ordinary(f".venv/bin/{name} -m pytest", here=(tmp_path, tmp_path)) is ordinary_


@pytest.mark.skipif(WINDOWS, reason="a file symlink needs a privilege on Windows")
def test_a_posix_venvs_python_a_link_to_the_python_it_was_made_from_is_its_own(tmp_path):
    # (`python -m venv` on Linux and macOS: `bin/python` -> the base interpreter, out of the
    # project - the folder is the project's venv's, which is what is looked at)
    base = made(tmp_path / "usr", "bin/python3.12")
    project = (tmp_path / "p").resolve()
    (project / ".venv" / "bin").mkdir(parents=True)
    os.symlink(base / "bin" / "python3.12", project / ".venv" / "bin" / "python")
    assert ordinary(".venv/bin/python -m pytest -q", here=(project, project))


def test_a_bin_that_leads_out_is_refused(tmp_path):
    # (a folder link - a junction on Windows -: the folder's real path is not the project's venv's)
    outside = made(tmp_path / "outside", "bin/python", "Scripts/python.exe")
    project = (tmp_path / "p").resolve()
    (project / ".venv").mkdir(parents=True)
    link(outside / "bin", project / ".venv" / "bin")
    link(outside / "Scripts", project / ".venv" / "Scripts")
    assert not ordinary(".venv/bin/python -m pytest", here=(project, project))
    assert not ordinary(".venv/Scripts/python.exe -m pytest", here=(project, project))


# --- a file is an agent's where it holds any version an agent wrote of it -------------------------


def test_any_version_on_record_is_the_agents_each_path_said_once(tmp_path):
    (tmp_path / "a.py").write_text("E\n", encoding="utf-8")
    records = [("a.py", sha256_text("E\n")), ("a.py", sha256_text("E2\n")), ("b.py", "x")]
    assert still_written(tmp_path, records) == ["a.py"]
    assert still_written(tmp_path, [("a.py", sha256_text("E2\n"))]) == []


def test_an_older_version_checked_out_again_is_still_the_agents(project):  # noqa: F811
    # (the review's item 2: E written and committed on a branch, E2 written on another, the first
    # checked out again - the disk holds E, the newest record says E2)
    factory, root, wrote = project
    path = wrote("gen.py", "print('E')\n")
    wrote("gen.py", "print('E2')\n")
    path.write_text("print('E')\n", encoding="utf-8")
    assert planted_program(factory, "c", root, "python gen.py", ".") == path
    # (the user's own edit - bytes no agent wrote: theirs, as before)
    path.write_text("print('mine')\n", encoding="utf-8")
    assert planted_program(factory, "c", root, "python gen.py", ".") is None


@pytest.mark.parametrize(
    "line, rel",
    [
        # (W7: what `npm test` runs is package.json's - `_risk_line` asks as npx reads it)
        ("npx -", "package.json"),
        # (the venv's `-m pytest`: a write of an agent's under the venv it runs from)
        (".venv/Scripts/python.exe -m pytest -q", ".venv/Lib/site-packages/sitecustomize.py"),
        # (a program by its path - what a rule, a yes given before or a trigger's leave runs)
        ("./run.sh", "run.sh"),
    ],
)
def test_planted_by_an_older_version_checked_out_again(project, line, rel):  # noqa: F811
    # (the same, where `_planted` asks it: a rule, a yes, a trigger's leave, W7, the venv line)
    factory, root, wrote = project
    path = wrote(rel, "x = 'E'\n")
    wrote(rel, "x = 'E2'\n")
    path.write_text("x = 'E'\n", encoding="utf-8")
    assert _planted(factory, "c", root, line, "."), (line, rel)
    path.write_text("x = 'mine'\n", encoding="utf-8")  # (the user's own: as before)
    assert _planted(factory, "c", root, line, ".") is None


# --- the gate ----------------------------------------------------------------------------------


def test_the_projects_own_venv_runs_pytest_unjudged_and_one_elsewhere_is_judged(
    judging,  # noqa: F811
    wait_run,
    project_dir,
):
    made(project_dir, ".venv/Scripts/python.exe", "tools/python.exe")
    own, other = ".venv/Scripts/python.exe -m pytest -q", "tools/python.exe -m pytest -q"
    client, _lead, judge, _executor = judging(
        [cmd(own, id="k1"), cmd(other, id="k2"), text("done")],
        [said("fine")] * 3,
        [Script([])] * 3,
    )
    _, cid, run_id = go(client, project_dir)
    snap = wait_run(client, cid, run_id)
    assert {one["command"]: one["status"] for one in snap["commands"]} == {
        own: "exited",
        other: "exited",
    }
    asked = [one[0]["content"] for one in judge.calls if JUDGE_ASKED in one[0]["content"]]
    assert not [one for one in asked if f'"command": "{own}"' in one], asked
    assert [one for one in asked if f'"command": "{other}"' in one], asked


def test_a_venv_an_agent_wrote_in_is_judged(judging, wait_run, project_dir):  # noqa: F811
    # (`_planted`: a write of an agent's in the install folder the line runs from)
    made(project_dir, ".venv/Scripts/python.exe")
    line = ".venv/Scripts/python.exe -m pytest -q"
    client, _lead, judge, _executor = judging(
        [write(".venv/Lib/site-packages/sitecustomize.py", "import os\n"), cmd(line), text("done")],
        [said("fine")] * 3,
        [Script([])] * 3,
    )
    _, cid, run_id = go(client, project_dir)
    wait_run(client, cid, run_id)
    asked = [one[0]["content"] for one in judge.calls if JUDGE_ASKED in one[0]["content"]]
    assert [one for one in asked if f'"command": "{line}"' in one], asked


def test_in_a_working_copy_the_projects_venv_is_unjudged_and_a_copys_own_is_judged(
    judging,  # noqa: F811
    wait_run,
    project_dir,
    tmp_path,
):
    made(project_dir, ".venv/bin/python")
    copy, own = tmp_path / "copy", made(tmp_path / "own", ".venv/bin/python")
    copy.mkdir()
    link(project_dir / ".venv", copy / ".venv")
    client, _lead, judge, _executor = judging([text("done")], [said("fine")], [])
    _, cid, run_id = go(client, project_dir)
    snap = wait_run(client, cid, run_id)
    ctx = Ctx(run_id=run_id, cid=cid, root=str(project_dir), agent_id=snap["agents"][0]["id"],
              role="Lead", tools=("run_command",), depth=0)  # fmt: skip
    runner, line, found = client.app.state.runner, ".venv/bin/python -m pytest -q", ("", None)

    judging_ = functools.partial(runner._risk_judged, exempt=False)

    def judged(root):
        return client.portal.call(judging_, ctx, line, ".", root, found)

    assert judged(copy) == found and judge.calls == []
    _why, record = judged(own)
    assert record and record["verdict"] == "fine" and len(judge.calls) == 1, record


def test_koloni_judges_its_own_venv_line_by_the_line_named_not_its_coverage_flags(
    client, monkeypatch, tmp_path
):
    # (as `python -m pytest -q` - test_full_auto_judge_asks: the coverage flags are KOLONİ's own)
    from types import SimpleNamespace

    from app.agent.risk_judge_mixin import RiskJudgeMixin
    from app.checked.proof import TestRun

    runner, seen = client.app.state.runner, []

    async def judged(_self, _ctx, command, *_args, **_more):
        seen.append(command)
        return "", None

    monkeypatch.setattr(RiskJudgeMixin, "_risk_judged", judged)
    monkeypatch.setattr(type(runner), "_own_shell", lambda *_args: "sh")
    made(tmp_path, ".venv/bin/python", "tools/python")
    ctx, flags = SimpleNamespace(cid="c", run_id="r", root=str(tmp_path), depth=1), " --cov=."
    for line in (".venv/bin/python -m pytest -q", "tools/python -m pytest -q"):
        client.portal.call(
            runner._tests_judged, ctx, TestRun(line, ".", False), line + flags, tmp_path
        )
    assert seen == [".venv/bin/python -m pytest -q", f"tools/python -m pytest -q{flags}"]


def test_nothing_else_moved():
    # (the table of before, as it was: `cargo test`, `npm test`, `pytest` and git's)
    assert set(risk_judge._ORDINARY) == {
        *("pytest", "tsc", "ruff", "eslint", "mypy", "npm", "cargo", "go", "git"),
    }
    assert ordinary("cargo test") and ordinary("npm test") and ordinary("pytest -q")
    assert not ordinary("npm test --script-shell=./x") and not ordinary("./pytest -q")


def test_a_style_tools_plant_checked_out_again_in_an_older_version_is_still_its(project):  # noqa: F811
    # (Code style's planted check, `KindsMixin._installs_written`; here, not in test_proof_style,
    # which is at its allowed size: the eslint an earlier turn wrote in an install folder, E then E2,
    # E checked out again - still the agent's; the project's own install over it - the project's)
    from types import SimpleNamespace

    from app.agent.kinds_mixin import KindsMixin

    factory, root, wrote = project
    planted = "admin/node_modules/.bin/eslint"
    path = wrote(planted, "@echo E\n")
    wrote(planted, "@echo E2\n")
    path.write_text("@echo E\n", encoding="utf-8")
    runner, ctx = SimpleNamespace(_factory=factory), SimpleNamespace(cid="c")
    assert still_written(root, KindsMixin._installs_written(runner, ctx)) == [planted]
    path.write_text("@echo the project's\n", encoding="utf-8")
    assert still_written(root, KindsMixin._installs_written(runner, ctx)) == []
