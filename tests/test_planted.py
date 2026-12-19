"""The facts behind "a program an agent wrote": which program a turn's writes plant, which module a
Python imports first, which settings a tsc line reads (`app.shell.planted`). (What Code style's own
lines checked of the program they ran, `planted.planted`, went with them in 0.2.1.)"""

import os

from app.shell import planted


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
