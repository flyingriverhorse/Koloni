"""The facts behind "a program an agent wrote": which program a turn's writes plant, which module a
Python imports first, which settings a tsc line reads (`app.shell.planted`)."""

import os

import pytest

from app.checked import proof_style
from app.shell import planted
from tests.test_planted_gate import NODE, eslint_in


def an_eslint(folder: str) -> proof_style.Run:
    return proof_style.Run("eslint", f"{NODE} --format stylish --no-color ./x.js", folder, ())


@pytest.mark.parametrize(
    "written",
    [
        "admin/NODE_MODULES/.bin/eslint.cmd",  # (another case: one folder on Windows and macOS)
        "admin/Node_Modules/.bin/eslint",
        "admin/node_modules/eslint/bin/eslint.js",  # (what the .cmd shim runs)
        "admin/node_modules/.bin/eslint.cmd",
    ],
)
def test_a_program_the_turn_wrote_in_its_install_folder_is_never_run(tmp_path, written):
    eslint_in(tmp_path, "admin")
    said = planted.planted(tmp_path, tmp_path, an_eslint("admin"), ["admin/x.js", written])
    assert said == "this turn wrote in admin/node_modules: no install of the project's"
    # (the project's own, the turn writing elsewhere: it may run)
    assert planted.planted(tmp_path, tmp_path, an_eslint("admin"), ["admin/x.js"]) is None
    ruff = proof_style.Run("ruff", "ruff check ./a.py", ".", ("a.py",))  # (on PATH: none)
    assert planted.planted(tmp_path, tmp_path, ruff, [written]) is None


def test_a_program_through_a_link_is_judged_where_it_really_is(tmp_path):
    from tests.test_project_map import _link

    project, copy, outside = tmp_path / "p", tmp_path / "copy", tmp_path / "outside"
    eslint_in(project, "web")
    # (a copy's node_modules is a link into the project's: the project's own program)
    (copy / "web").mkdir(parents=True)
    _link(project / "web" / "node_modules", copy / "web" / "node_modules")
    assert planted.planted(copy, project, an_eslint("web"), ["web/x.js"]) is None
    # (one the turn made a link to a folder it wrote in, or out of the project: not run)
    (project / "admin" / "vendor" / ".bin").mkdir(parents=True)
    (project / "admin" / "vendor" / NODE.removeprefix("node_modules/")).write_text("x")
    _link(project / "admin" / "vendor", project / "admin" / "node_modules")
    wrote = ["admin/vendor/.bin/eslint.cmd", "admin/x.js"]
    assert "this turn wrote in" in planted.planted(project, project, an_eslint("admin"), wrote)
    eslint_in(outside, "x")
    (project / "far").mkdir()
    _link(outside / "x" / "node_modules", project / "far" / "node_modules")
    assert planted.planted(project, project, an_eslint("far"), ["far/x.js"]) == (
        f"its program is not in the project ({NODE})"
    )


@pytest.mark.parametrize("name", ["node.cmd", "NODE.EXE", "python.exe", "node", "py.bat"])
def test_a_name_a_shim_runs_bare_written_where_it_runs_is_never_run(tmp_path, name):
    # W1: npm's tsc.cmd runs `node` - cmd.exe looked in the folder it runs in first
    eslint_in(tmp_path, "admin")
    said = planted.planted(tmp_path, tmp_path, an_eslint("admin"), [f"admin/{name}"])
    assert said == f"this turn wrote {name} in the folder it runs in"
    # (elsewhere, or another name: as before)
    assert planted.planted(tmp_path, tmp_path, an_eslint("admin"), [f"web/{name}"]) is None
    for other in ("admin/nodes.cmd", "admin/node.txt", "admin/src/node.cmd"):
        assert planted.planted(tmp_path, tmp_path, an_eslint("admin"), [other]) is None


def test_a_program_named_by_its_path_is_planted_by_itself_or_its_install_folder(tmp_path):
    (tmp_path / "web").mkdir()
    wrote = planted.wrote_program
    # (out of an install folder: the program, or a file Windows runs by its name, alone)
    assert wrote(tmp_path, ".", "./scripts/check", ["scripts/check.cmd"]) == "scripts/check"
    assert wrote(tmp_path, ".", "scripts/check", ["scripts/CHECK"]) == "scripts/check"
    assert wrote(tmp_path, ".", "scripts/check", ["scripts/check.txt", "scripts/x.cmd"]) is None
    # (in one: anything in it - what its shim runs is there too)
    tsc = "node_modules/.bin/tsc"
    assert wrote(tmp_path, "web", tsc, ["web/node_modules/typescript/bin/tsc"]) == (
        "web/node_modules"
    )
    # (and in a node_modules above it, which Node loads from too: the root's `espree` a subfolder's
    # eslint loads - the review's probe; never a sibling's, nor a .venv above)
    assert wrote(tmp_path, "web", tsc, ["node_modules/espree/x.js"]) == "node_modules"
    assert wrote(tmp_path, "web/a", tsc, ["web/NODE_MODULES/x.js"]) == "web/node_modules"
    assert wrote(tmp_path, "web", tsc, ["admin/node_modules/x.js"]) is None
    assert wrote(tmp_path, ".", ".venv\\Scripts\\ruff.exe", [".venv/Lib/site-packages/x.py"]) == (
        ".venv"
    )
    assert wrote(tmp_path, "web", ".venv/Scripts/ruff.exe", [".venv/x.py"]) is None
    eslint_in(tmp_path, "web")
    said = planted.planted(tmp_path, tmp_path, an_eslint("web"), ["node_modules/espree/x.js"])
    assert said == "this turn wrote in node_modules: no install of the project's"


def test_what_python_m_imports_from_its_folder_before_the_tools_own():
    shadows = planted.shadows
    assert shadows(".", "subprocess.py") == "subprocess.py"
    assert shadows(".", "Click/__init__.py") == "Click"
    assert shadows("api", "api/json.py") == "api/json.py"
    assert shadows("api", "json.py") is None  # (another folder's)
    assert shadows(".", "app/core.py") is None  # (in a package of the project's own)
    assert shadows(".", "notes.md") is None
    # (`startup_only`: what `site` imports before anything - pytest's own run)
    assert shadows("src", "src/sitecustomize.py", startup_only=True) == "src/sitecustomize.py"
    assert shadows(".", "subprocess.py", startup_only=True) is None


def test_what_tsc_reads_follows_extends_and_references_once_each_and_not_for_ever(tmp_path):
    reads = planted.tsc_reads
    (tmp_path / "a.json").write_text('{"extends": "./b.json"}', encoding="utf-8")
    (tmp_path / "b.json").write_text('{"extends": ["./a.json"], "references": [{"path": "p"}]}')
    (tmp_path / "p").mkdir()
    (tmp_path / "p" / "tsconfig.json").write_text('{"extends": "../../outside.json"}')
    found = reads(tmp_path, ".", ["-p", "a.json"])
    assert {os.path.basename(one) for one in found} == {"a.json", "b.json", "tsconfig.json"}
    # (past MOST_TSC_READS of them: None - any JSON may be one)
    for at in range(planted.MOST_TSC_READS + 1):
        (tmp_path / f"c{at}.json").write_text(f'{{"extends": "./c{at + 1}.json"}}')
    (tmp_path / f"c{planted.MOST_TSC_READS + 1}.json").write_text("{}")
    assert reads(tmp_path, ".", ["--project", "c0.json"]) is None
    assert planted.tsc_setting(tmp_path, "x/data.json", None) == "x/data.json"
    assert planted.tsc_setting(tmp_path, "x/data.md", None) is None
