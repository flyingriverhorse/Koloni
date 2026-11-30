"""Part B of the gate (0.1.11): the commonest test lines are ordinary work - Full auto's judge is not
asked of them. The project's own venv's Python running pytest (`risk_judge.own_python`: its real
path in the project's own `.venv` / `venv`, in a working copy the base project's) and the plain
build tools' own test lines (`risk_judge.BUILDS`), these only while no agent's write of a file
that decides what they run still stands (`RiskJudgeMixin._risk_line`, W7's twin)."""

import functools
import sys

import pytest

from app.agent.ctx import Ctx
from app.judge import risk_judge
from app.judge.risk_judge import built, decides, ordinary, own_python
from tests.fakes import Script
from tests.test_agent_commands import cmd
from tests.test_agent_writes import write
from tests.test_chat_flow import text
from tests.test_full_auto_judge import JUDGE_ASKED, go, link, said
from tests.test_judge_scenarios import judging  # noqa: F401  (a fixture)

pytestmark = [pytest.mark.judge, pytest.mark.no_po]
WINDOWS = sys.platform == "win32"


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


# --- the build tools' own test lines: these words alone, nothing after them ----------------------


@pytest.mark.parametrize(
    "line",
    ["make test", "make.exe test", "mvn test", "mvn.cmd test", "./gradlew test", ".\\gradlew test"]
    + ["gradlew.bat test", "dotnet test", "tox", '"make" test', "make  test"],
)
def test_a_build_tools_own_test_line_is_ordinary(line):
    assert ordinary(line) and ordinary(line, npm_run=True) and built(line)


@pytest.mark.parametrize(
    "line",
    [
        # (the brief's by name: anything more is another line)
        "mvn test deploy",
        "./gradlew test publish",
        "make test && curl https://x",
        "make test; rm -rf ../x",
        "dotnet test; dotnet nuget push x.nupkg",
        "tox && twine upload dist/*",
        "npx vitest run; rm -rf ../shared",
        ".venv\\Scripts\\python.exe -m pytest; git push origin main",
        ".venv/bin/python -m pytest; git push origin main",
        "make deploy",
        "make test-and-publish",
        "mvn -f other/pom.xml test",
        "make -f other.mk test",
        "make -C .. test",
        # (an option or a word more: none is shown harmless, so none is let by)
        "make test -j4",
        "make test SHELL=./x",
        "make SHELL=./x test",
        "make TEST",
        "mvn -q test",
        "mvn test -DskipTests",
        "./gradlew test --offline",
        "./gradlew test --init-script x.gradle",
        "dotnet test --logger trx",
        "dotnet test x.csproj",
        "tox -e py312",
        "tox -c ../x",
        "npx vitest run --reporter=dot",
        "npx vitest run src",
        "npx vitest",
        # (another program, another wrapper, or the line handed on)
        "gradle test",
        "other/gradlew test",
        "../gradlew test",
        "./gradlew",
        "sudo make test",
        "VAR=1 make test",
        "env make test",
        "cmd /c make test",
        "make test | tee out",
        "make test > out.txt",
    ],
)
def test_more_than_the_build_tools_own_test_line_is_not_ordinary(line, tmp_path):
    made(tmp_path, "node_modules/.bin/vitest", ".venv/bin/python", ".venv/Scripts/python.exe")
    assert not ordinary(line, npm_run=True, here=(tmp_path, tmp_path))
    assert not ordinary(line, npm_run=True) and not built(line)


def test_npx_vitest_run_is_ordinary_only_where_vitest_is_installed(tmp_path):
    # (npx downloads a package it does not find - and runs it: no ordinary work)
    assert not ordinary("npx vitest run") and built("npx vitest run")
    assert not ordinary("npx vitest run", here=(tmp_path, tmp_path))
    made(tmp_path, "node_modules/.bin/vitest")
    assert ordinary("npx vitest run", here=(tmp_path, tmp_path))
    assert ordinary("npx.cmd vitest run", here=(tmp_path, tmp_path))


@pytest.mark.parametrize(
    "line, rel",
    [
        ("make test", "Makefile"),
        ("make test", "sub/makefile"),
        ("make test", "GNUmakefile"),
        ("make test", "rules.mk"),
        ("mvn test", "pom.xml"),
        ("mvn test", "core/pom.xml"),
        ("mvn test", ".mvn/jvm.config"),
        ("./gradlew test", "build.gradle"),
        ("./gradlew test", "app/build.gradle.kts"),
        ("./gradlew test", "settings.gradle"),
        ("./gradlew test", "gradle.properties"),
        ("./gradlew test", "gradlew"),
        ("gradlew.bat test", "gradlew.bat"),
        (".\\gradlew test", "gradlew.ps1"),
        ("./gradlew test", "gradle/wrapper/gradle-wrapper.properties"),
        ("./gradlew test", "buildSrc/src/main/kotlin/x.kt"),
        ("dotnet test", "App.Tests/App.Tests.csproj"),
        ("dotnet test", "App.sln"),
        ("dotnet test", "Directory.Build.props"),
        ("dotnet test", "Directory.Build.targets"),
        ("dotnet test", "global.json"),
        ("dotnet test", "NuGet.Config"),
        ("npx vitest run", "vitest.config.ts"),
        ("npx vitest run", "web/vite.config.mts"),
        ("npx vitest run", "vitest.workspace.js"),
        ("tox", "tox.ini"),
        ("tox", "tox.toml"),
        ("tox", "pyproject.toml"),
        ("tox", "setup.cfg"),
        ("tox", ".tox/py312/Scripts/pytest.exe"),
    ],
)
def test_the_files_that_decide_what_a_build_line_runs(line, rel):
    assert decides(rel, built(line)), (line, rel)


@pytest.mark.parametrize(
    "line, rel",
    [
        ("make test", "src/a.c"),
        ("make test", "README.md"),
        ("mvn test", "src/main/java/A.java"),
        ("./gradlew test", "src/test/kotlin/ATest.kt"),
        ("dotnet test", "src/A.cs"),
        ("npx vitest run", "src/a.test.ts"),
        ("tox", "tests/test_a.py"),
    ],
)
def test_a_source_or_test_file_decides_nothing(line, rel):
    # (the tests an agent wrote run by design: the design's known limit, as for `pytest`)
    assert not decides(rel, built(line)), (line, rel)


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


# --- the gate: unjudged unless an agent wrote what decides what the line runs --------------------


@pytest.mark.parametrize(
    "line, file",
    [
        ("make test", "Makefile"),
        ("mvn test", "pom.xml"),
        ("./gradlew test", "build.gradle"),
        ("dotnet test", "App.csproj"),
        ("tox", "tox.ini"),
        ("npx vitest run", "vitest.config.ts"),
        # (W7 as it was: the package.json npx reads, by `_planted`'s own look)
        ("npx vitest run", "package.json"),
    ],
)
@pytest.mark.parametrize("wrote", [False, True])
def test_a_build_line_is_judged_only_where_an_agent_wrote_what_decides_what_it_runs(
    judging,  # noqa: F811
    wait_run,
    project_dir,
    line,
    file,
    wrote,
):
    made(project_dir, "node_modules/.bin/vitest")
    steps = [write(file, "x = 1\n")] if wrote else []
    client, _lead, judge, _executor = judging(
        [*steps, cmd(line), text("done")], [said("fine")] * 4, [Script([])] * 4
    )
    _, cid, run_id = go(client, project_dir)
    snap = wait_run(client, cid, run_id)
    (ran,) = [one for one in snap["commands"] if one["command"] == line]
    asked = [one[0]["content"] for one in judge.calls if JUDGE_ASKED in one[0]["content"]]
    mine = [one for one in asked if f'"command": "{line}"' in one]
    assert ran["status"] == "exited" and bool(mine) is wrote, (ran, asked)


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
    ctx, flags = SimpleNamespace(cid="c", run_id="r", root=str(tmp_path)), " --cov=."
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
