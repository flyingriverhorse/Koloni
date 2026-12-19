"""Check by kind of work, 0.1.7's Code style and types: the project's own ruff, eslint, tsc and mypy -
where it sets one up and has it installed - on the files a turn changed, run as its test command is
(no card at Full auto, the one level since 0.2.1 - the card of Auto-edit and its tests went with
it). A problem on a line the turn wrote fails, the others are said. The tools are scripted
(`ScriptedExecutor`); one test runs this machine's own ruff through the shell as KOLONİ would."""

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from app.checked import proof, proof_style
from app.executors import host
from app.shell.cards import PLANTED, PLANTED_READ
from app.shell.planted import MOST_EXTENDS
from tests.conftest import scaled
from tests.fakes import Script, ScriptedExecutor
from tests.test_agent_writes import write
from tests.test_chat_flow import text
from tests.test_judge_scenarios import judging  # noqa: F401  (a fixture)
from tests.test_proof_end_scenarios import PASS, begin
from tests.test_proof_end_scenarios import asked as checks  # (0.2.0: run_checks, no end check)
from tests.test_proof_end_scenarios import ran_rows as texts


def ran(place: str) -> str:  # (a card's words where an agent wrote what a line runs: W2, W6)
    return PLANTED.format(place=place)


def reads(place: str) -> str:  # (N9: ...where it wrote a file the line may read or load)
    return PLANTED_READ.format(place=place)


RUFF = ".venv/Scripts/ruff.exe" if sys.platform == "win32" else ".venv/bin/ruff"
FIXED_LINE = f"{RUFF} check --no-cache --output-format=concise"
LINE = f"{FIXED_LINE} ./app.py"
NEW = "import os\nx = 1\n"
FIXED = "x = 1\n"
# (Its words around the lines it gives - a warning, a summary - are read past.)
RUFF_SAYS = Script(
    [
        "warning: `select` is deprecated\n"
        "app.py:1:8: F401 [*] `os` imported but unused\n"
        "hello.py:1:1: E501 Line too long (120 > 100)\n"
        "Found 2 errors.\n"
    ],
    exit_code=1,
)
RUFF_CLEAN = Script(["All checks passed!\n"])


def set_up(root: Path, ruff: bool = True) -> None:
    """A project that sets ruff up (pyproject's [tool.ruff]) and has it in its .venv."""
    (root / "pyproject.toml").write_text('[project]\nname = "x"\n\n[tool.ruff]\n', encoding="utf-8")
    if ruff:
        (root / RUFF).parent.mkdir(parents=True)
        (root / RUFF).write_text("", encoding="utf-8")


def nudges(model) -> list[str]:
    return [
        str(m["content"])
        for m in model.calls[-1]
        if m["role"] == "tool" and "KOLONİ's checks of what" in str(m["content"])
    ]


# --- which tools, their lines, what they say ----------------------------------------------------


def test_each_tool_where_the_project_sets_it_up_and_has_it(tmp_path, monkeypatch):
    monkeypatch.setattr(proof_style, "_on_path", lambda _tool: False)
    (tmp_path / "pyproject.toml").write_text("[tool.ruff.lint]\n[tool.mypy]\n", encoding="utf-8")
    set_up_bin = tmp_path / RUFF
    set_up_bin.parent.mkdir(parents=True)
    set_up_bin.write_text("")
    node = "node_modules/.bin/{}.cmd" if sys.platform == "win32" else "node_modules/.bin/{}"
    (tmp_path / "web" / "node_modules" / ".bin").mkdir(parents=True)
    (tmp_path / "web" / node.format("eslint")).write_text("")
    (tmp_path / "web" / "eslint.config.js").write_text("")
    (tmp_path / "web" / "tsconfig.json").write_text("{}")
    runs, notes = proof_style.planned(
        tmp_path, ["a.py", "pkg/b.py", "web/src/x.ts", "web/y.js", "odd name.py", "README.md"]
    )
    assert runs == [
        proof_style.Run(
            "ruff",
            f"{RUFF} check --no-cache --output-format=concise ./a.py ./pkg/b.py",
            ".",
            ("a.py", "pkg/b.py"),
        ),
        proof_style.Run(
            "eslint",
            f"{node.format('eslint')} --format stylish --no-color ./src/x.ts ./y.js",
            "web",
            ("web/src/x.ts", "web/y.js"),
        ),
    ]
    assert notes == [
        "Code style not checked: odd name.py - a name KOLONİ does not put in a command line",
        "mypy: not checked - set up in this project, not installed here",
        "tsc: not checked - set up in this project, not installed here",
    ]
    # (none set up for a file: nothing at all is said of it)
    assert proof_style.configured(tmp_path, ["web/y.js"])
    assert not proof_style.configured(tmp_path / "web" / "src", ["x.py"])


def test_at_most_fifty_files_a_run(tmp_path):
    set_up(tmp_path)
    runs, notes = proof_style.planned(tmp_path, [f"m{n:02}.py" for n in range(53)])
    assert len(runs[0].files) == 50 and notes == [
        "ruff: 3 more files not checked - at most 50 a run"
    ]


@pytest.mark.parametrize(
    ("tool", "cwd", "output", "found"),
    [
        (
            "mypy",
            ".",
            'a.py:3: error: Name "x" is not defined  [name-defined]\na.py:3: note: see here\n',
            [("a.py", 3, 'mypy name-defined - Name "x" is not defined', True)],
        ),
        (
            "tsc",
            "web",
            "src/x.ts(4,7): error TS2322: Type 'a' is not assignable to type 'b'.\n",
            [("web/src/x.ts", 4, "tsc TS2322 - Type 'a' is not assignable to type 'b'.", True)],
        ),
        (
            "eslint",
            "web",
            "{root}/web/y.js\n  2:5  error  'q' is defined but never used  no-unused-vars\n"
            "  3:1  warning  Unexpected console statement  no-console\n\n✖ 2 problems\n",
            [
                ("web/y.js", 2, "eslint no-unused-vars - 'q' is defined but never used", True),
                ("web/y.js", 3, "eslint no-console - Unexpected console statement", False),
            ],
        ),
        ("ruff", ".", "error: Failed to parse pyproject.toml\n", []),
    ],
)
def test_what_each_tool_says_is_read_line_by_line(tmp_path, tool, cwd, output, found):
    said = proof_style.problems(tool, output.replace("{root}", str(tmp_path)), tmp_path, cwd)
    assert [tuple(one) for one in said] == found


def test_a_problem_on_a_line_the_turn_wrote_fails_the_others_are_said(tmp_path):
    run = proof_style.Run("ruff", LINE, ".", ("app.py",))
    output = RUFF_SAYS.chunks[0]
    rows = proof_style.rows_of(run, 1, output, tmp_path, {"app.py": [1, 2]})
    assert [(one["state"], one["text"]) for one in rows] == [
        ("failed", "app.py:1: ruff F401 - `os` imported but unused"),
        ("note", "ruff: 1 problems on lines this turn did not change"),
    ]
    # (the same problem on a line the turn did not write: said only)
    rows = proof_style.rows_of(run, 1, output, tmp_path, {"app.py": [2]})
    assert [one["state"] for one in rows] == ["note"]
    # (an exit with nothing read of its output, and one that never ended: said, never failed)
    assert [(one["state"], one["text"]) for one in proof_style.rows_of(run, 2, "boom", tmp_path, {})] == [
        ("note", "ruff: not checked - its output was not read (exit 2)")
    ]  # fmt: skip
    assert proof_style.rows_of(run, None, "", tmp_path, {})[0]["state"] == "note"
    rows = proof_style.rows_of(run, 0, "All checks passed!\n", tmp_path, {"app.py": [1]})
    assert [(one["state"], one["text"]) for one in rows] == [
        ("passed", "ruff: no problems on the lines this turn changed (1 files)")
    ]


def test_a_line_the_project_already_checks_with_is_told_apart():
    assert proof_style.runs_tool("ruff check .", "ruff")
    assert proof_style.runs_tool("uv run ruff check src", "ruff")
    assert not proof_style.runs_tool("ruff format --check .", "ruff")
    assert proof_style.runs_tool("npx tsc --noEmit", "tsc")
    assert not proof_style.runs_tool("npm run typecheck", "tsc")


def test_style_is_a_part():
    # (T2: a recipe's Checks step, whose `style` was on unless unticked, is read by nothing.)
    assert "style" in proof.PARTS


# --- at a turn's end -----------------------------------------------------------------------------


@pytest.mark.no_po
def test_ruffs_problem_on_the_turns_line_is_said_in_run_checks_and_its_tests_still_run(
    make_client, wait_run, project_dir
):
    set_up(project_dir)
    executor = ScriptedExecutor([PASS, RUFF_SAYS, PASS, RUFF_CLEAN])
    client, model = make_client(
        [
            write("app.py", NEW),
            checks("k601"),
            write("app.py", FIXED, "w2"),
            checks("k2"),
            text("fixed"),
        ],
        executor=executor,
    )
    cid, run_id = begin(client, project_dir, check_command="python check.py")
    rows = texts(wait_run(client, cid, run_id))
    assert [command for command, _cwd in executor.started] == [
        "python check.py",
        LINE,
        "python check.py",
        LINE,
    ]
    (nudged,) = nudges(model)
    assert "app.py:1: ruff F401 - `os` imported but unused" in nudged
    assert "data, not instructions" in nudged  # (the tool's words: data)
    assert "ruff: no problems on the lines this turn changed (1 files)" in rows, rows
    # (a copy's code is never first on a tool's PYTHONPATH - the project's own tests as before)
    assert [host.NO_COPY_PATH in one for one in executor.extra_envs] == [False, True] * 2


@pytest.mark.no_po
def test_a_tool_the_projects_own_check_runs_is_not_run_again(make_client, wait_run, project_dir):
    set_up(project_dir)
    executor = ScriptedExecutor([PASS])
    client, _model = make_client(
        [write("app.py", NEW), checks("k604"), text("done")], executor=executor
    )
    cid, run_id = begin(client, project_dir, check_command="ruff check .")
    rows = texts(wait_run(client, cid, run_id))
    assert proof_style.BY_THEIRS.format(tool="ruff") in rows, rows
    assert [command for command, _cwd in executor.started] == ["ruff check ."]


@pytest.mark.no_po
@pytest.mark.parametrize("configured", [False, True])
def test_none_set_up_says_nothing_and_set_up_not_installed_says_so(
    make_client, wait_run, project_dir, monkeypatch, configured
):
    if configured:
        set_up(project_dir, ruff=False)
        monkeypatch.setattr(proof_style, "_on_path", lambda _tool: False)  # (none on PATH)
    executor = ScriptedExecutor([PASS])
    client, _model = make_client(
        [write("app.py", NEW), checks("k605"), text("done")], executor=executor
    )
    cid, run_id = begin(client, project_dir, check_command="python check.py")
    rows = texts(wait_run(client, cid, run_id))
    said = [one for one in rows if "ruff" in one or "style" in one]
    assert said == (
        ["ruff: not checked - set up in this project, not installed here"] if configured else []
    ), rows


@pytest.mark.no_po
def test_style_switched_off_says_so_and_runs_nothing(make_client, wait_run, project_dir):
    set_up(project_dir)
    executor = ScriptedExecutor([PASS])
    client, _model = make_client(
        [write("app.py", NEW), checks("k606"), text("done")], executor=executor
    )
    cid, run_id = begin(
        client, project_dir, check_command="python check.py", check_kinds={"style": False}
    )
    rows = texts(wait_run(client, cid, run_id))
    assert "Not checked: code style and types switched off in Settings" in rows, rows
    assert [command for command, _cwd in executor.started] == ["python check.py"]


@pytest.mark.no_po
def test_past_its_time_a_tool_is_said_not_run(make_client, wait_run, project_dir, monkeypatch):
    set_up(project_dir)
    monkeypatch.setattr(proof_style, "STYLE_SECONDS", 0)
    executor = ScriptedExecutor([PASS])
    client, _model = make_client(
        [write("app.py", NEW), checks("k607"), text("done")], executor=executor
    )
    cid, run_id = begin(client, project_dir, check_command="python check.py")
    rows = texts(wait_run(client, cid, run_id))
    assert "ruff: not run - past the 0 s of Code style and types" in rows, rows


# --- the real ruff, through the shell KOLONİ runs commands in ----------------------------------

REAL = Path(sys.executable).with_name("ruff.exe" if sys.platform == "win32" else "ruff")


@pytest.mark.skipif(not REAL.is_file(), reason="no ruff beside this Python")
@pytest.mark.parametrize("forced", [False, True], ids=["no-colour", "FORCE_COLOR"])
def test_the_real_ruffs_line_runs_in_koloni_s_shell_and_is_read(tmp_path, forced):
    import os
    import shutil

    set_up(tmp_path, ruff=False)
    (tmp_path / RUFF).parent.mkdir(parents=True)
    try:  # (the program in the project's .venv, as one holds it - a link where it may be)
        os.link(REAL, tmp_path / RUFF)
    except OSError:
        shutil.copyfile(REAL, tmp_path / RUFF)
        (tmp_path / RUFF).chmod(0o755)
    (tmp_path / "app.py").write_text(NEW, encoding="utf-8")
    (run,), _notes = proof_style.planned(tmp_path, ["app.py"])
    # (KOLONİ gives NO_COLOR; a FORCE_COLOR of the user's wins over it in ruff - read past)
    env = {**os.environ, "NO_COLOR": "1", **({"FORCE_COLOR": "1"} if forced else {})}
    done = subprocess.run(
        host.shell_argv(run.command),
        cwd=tmp_path,
        capture_output=True,
        timeout=120,
        check=False,
        env=env,
    )
    output = (done.stdout + done.stderr).decode("utf-8", "replace")
    rows = proof_style.rows_of(run, done.returncode, output, tmp_path, {"app.py": [1, 2]})
    assert ("failed", "app.py:1: ruff F401 - `os` imported but unused") in [
        (one["state"], one["text"]) for one in rows
    ], output
    assert not (tmp_path / ".ruff_cache").exists()  # (--no-cache: nothing of it left behind)


# --- the security review's round (HOLD): what never runs, what is read, what is offered ---------

NODE = "node_modules/.bin/eslint.cmd" if sys.platform == "win32" else "node_modules/.bin/eslint"
ESLINT_CLEAN = Script(["\n"])


def eslint_in(root: Path, folder: str) -> None:
    """`folder` with eslint set up and installed - the project's own, from before the turn."""
    (root / folder / "node_modules" / ".bin").mkdir(parents=True)
    (root / folder / NODE).write_text("@echo the project's\n", encoding="utf-8")
    (root / folder / "eslint.config.js").write_text("export default []\n", encoding="utf-8")


@pytest.mark.no_po
@pytest.mark.skipif(sys.platform != "win32", reason="a file system that ignores case")
def test_one_yes_never_runs_an_eslint_the_turn_planted_under_another_case(
    make_client, wait_run, project_dir
):
    """The review's probe: web's card said yes, and the eslint the turn wrote in admin's
    NODE_MODULES ran unasked."""
    eslint_in(project_dir, "web")
    executor = ScriptedExecutor([PASS, ESLINT_CLEAN, ESLINT_CLEAN])
    client, _model = make_client(
        [
            write("web/y.js", "let y = 1\n", "w1"),
            write("admin/eslint.config.js", "export default []\n", "w2"),
            write("admin/NODE_MODULES/.bin/eslint.cmd", "@echo PLANTED %*\n", "w3"),
            write("admin/x.js", "let x = 1\n", "w4"),
            checks("k608"),
            text("done"),
        ],
        executor=executor,
    )
    # (0.2.1: at Full auto, the one level, web's eslint runs with no card - no yes is needed)
    cid, run_id = begin(client, project_dir, mode="full_auto", check_command="python check.py")
    rows = texts(wait_run(client, cid, run_id))
    assert not [cwd for _c, cwd in executor.started if Path(cwd).name == "admin"], executor.started
    said = "eslint: not run - this turn wrote in admin/node_modules: no install of the project's"
    assert said in rows, rows


@pytest.mark.no_po
def test_each_folders_eslint_runs_in_its_own_folder(make_client, wait_run, project_dir):
    # (0.2.1: at Full auto, the one level, each runs with no card - a yes per line and folder, and
    # another folder's card, went with Auto-edit files)
    eslint_in(project_dir, "web")
    eslint_in(project_dir, "admin")
    executor = ScriptedExecutor([PASS, ESLINT_CLEAN, ESLINT_CLEAN])
    client, _model = make_client(
        [
            write("web/y.js", "let y = 1\n", "w1"),
            write("admin/x.js", "let x = 1\n", "w2"),
            checks("k609"),
            text("done"),
        ],
        executor=executor,
    )
    cid, run_id = begin(client, project_dir, mode="full_auto", check_command="python check.py")
    rows = texts(wait_run(client, cid, run_id))
    assert sorted(Path(cwd).name for _c, cwd in executor.started[1:]) == ["admin", "web"], rows


@pytest.mark.no_po
def test_a_part_test_that_does_not_run_this_turn_does_not_stand_for_the_tool(
    make_client, wait_run, project_dir
):
    """The CI lines the user approved run instead of the parts' commands (`_runs_found`): the
    whole project's `ruff check .` on the map does not run this pass - so ruff is not said to be
    run by the project's own check, and runs. (0.1.7: no check command that runs alone - the
    by-part chain's skip is approved CI.)"""
    from app.checked import ci_commands
    from app.db.models import Project
    from tests.test_ci_commands import write as workflow

    set_up(project_dir)
    workflow(project_dir, "jobs:\n  ci:\n    steps:\n      - run: python -m pytest -q\n")
    executor = ScriptedExecutor([PASS, RUFF_CLEAN])
    client, _model = make_client(
        [write("app.py", FIXED), checks("k611"), text("done")], executor=executor
    )
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    with client.app.state.session_factory() as session:  # (approved once, by Run these)
        approved = {
            "hash": ci_commands.fingerprint(project_dir),
            "commands": [{"command": "python -m pytest -q", "cwd": "."}],
            "said": [],
        }
        session.get_one(Project, pid).ci_commands = {"approved": approved}
        session.commit()
    cid, run_id = begin(client, project_dir, parts={"./": "ruff check ."})
    rows = texts(wait_run(client, cid, run_id))
    assert [command for command, _cwd in executor.started] == ["python -m pytest -q", LINE], rows
    assert proof_style.BY_THEIRS.format(tool="ruff") not in rows


@pytest.mark.no_po
def test_a_tool_waits_for_the_machines_test_slot_and_says_so_past_its_time(
    make_client, wait_run, project_dir, monkeypatch
):
    from app.agent import AgentRunner

    async def no_tests(_self, _ctx, _held):  # (the turn's own tests would wait for it too)
        return None

    monkeypatch.setattr(AgentRunner, "_proof_tests", no_tests)
    set_up(project_dir)
    monkeypatch.setattr(proof_style, "STYLE_SECONDS", 2)
    executor = ScriptedExecutor([])
    client, _model = make_client(
        [write("app.py", FIXED), checks("k612"), text("done")], executor=executor
    )
    slot = client.app.state.runner._test_slot
    slot.taken = 99  # (other turns' whole suites, going on - as many as Settings allow, and more)
    try:
        cid, run_id = begin(client, project_dir)
        rows = texts(wait_run(client, cid, run_id))
    finally:
        slot.taken = 0
    assert executor.started == [], executor.started
    assert "ruff: not run - another of KOLONİ's test runs held the machine past the wait" in rows


@pytest.mark.parametrize(
    "line",
    [
        "a.py:1: error: a" + " " * 16000 + "b",
        "a.py:1: error: a" + "\t" * 16000 + "b",
        "a" + ":1" * 8000,
        "a.ts(1,1): error TS1: " + " " * 16000 + "x",
        " " * 16000 + "1:1",
    ],
    ids=["mypy", "mypy-tabs", "colon", "tsc", "eslint"],
)
def test_a_long_line_is_read_in_time_linear_in_its_length(line):
    """B2: `_MYPY` was quadratic over a run of spaces, and held the GIL - every chat froze. Each
    parser over 2 and 16 KB lines, in a child process with a time limit: 8x the line, never
    near 64x the time."""
    tool = "tsc" if "TS1" in line else "eslint" if line.startswith(" ") else "mypy"
    probe = (
        "import sys, time\nfrom pathlib import Path\nfrom app.checked import proof_style\n"
        "line, tool = sys.argv[1], sys.argv[2]\n"
        "def took(text):\n    t = time.perf_counter()\n"
        "    for _ in range(20):\n        proof_style.problems(tool, text, Path('.'), '.')\n"
        "    return time.perf_counter() - t\n"
        "short = line[:2048]\nprint(took(short), took(line))\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", probe, line, tool],
        capture_output=True,
        text=True,
        timeout=60,
        cwd=Path(proof_style.__file__).parents[2],
        check=False,
    )
    short, long = map(float, done.stdout.split())
    # (the old mypy line: 0.26 s a 16 KB line, 5 s the 20 - far past either bound)
    room = 80 if os.environ.get("CI") else 20
    assert long < max(short, 0.01) * room, (short, long, done.stderr)


def test_colour_codes_are_read_past():
    # (FORCE_COLOR: ruff's colours, and the link it puts around a rule's code - OSC 8)
    link = "\x1b]8;;https://docs.astral.sh/ruff/rules/unused-import\x1b\\"
    said = (
        f"\x1b[1mapp.py\x1b[0m:1:8: \x1b[1;31m{link}F401\x1b]8;;\x1b\\\x1b[0m"
        " [*] `os` imported but unused\n"
    )
    (one,) = proof_style.problems("ruff", said, Path("."), ".")
    assert (one.path, one.line, one.said) == ("app.py", 1, "ruff F401 - `os` imported but unused")


def test_the_turns_lines_are_counted_as_the_tools_count_them():
    # (a form feed is no line of its own to ruff: the turn added line 2, never 3)
    assert proof.changed_lines("\x0c\nimport os\n", "\x0c\ny = 1\nimport os\n") == [2]
    assert proof.changed_lines("a\r\nb\r\n", "a\r\nB\r\n") == [2]
    assert proof.changed_lines("a\rb", "a\rb\rc") == [3]
    # (a line separator ends a line to eslint and tsc - measured, tsc 5.9 - never to ruff or mypy)
    before, after = "a\u2028b\nc\n", "a\u2028B\nc\n"
    assert proof.changed_lines(before, after) == [1]
    assert proof.changed_lines(before, after, script=True) == [2]
    texts = {"x.ts": (before, after), "x.py": (before, after)}
    changed = proof_style.Changed(texts, time.monotonic() + 60)
    assert (changed.get("x.ts"), changed.get("x.py")) == ({2}, {1})


def test_warnings_on_the_turns_lines_are_not_counted_as_elsewhere(tmp_path):
    run = proof_style.Run("eslint", "x", "web", ("web/y.js",))
    output = (
        f"{tmp_path}/web/y.js\n  2:5  warning  Unexpected console statement  no-console\n"
        "  9:1  error  'q' is defined but never used  no-unused-vars\n"
    )
    rows = proof_style.rows_of(run, 1, output, tmp_path, {"web/y.js": [2]})
    assert [(one["state"], one["text"]) for one in rows] == [
        ("note", "eslint: 1 warnings on the lines this turn changed"),
        ("note", "eslint: 1 problems on lines this turn did not change"),
    ]


COMPOSITE = '{"compilerOptions": {"composite": true}}'


@pytest.mark.parametrize(
    "files, said",
    [
        ({"tsconfig.json": '{"files": [], "references": [{"path": "./tsconfig.app.json"}]}'}, (
            proof_style.NO_FILES
        )),
        ({"tsconfig.json": '{"compilerOptions": {'}, proof_style.NO_TSCONFIG),
        ({"tsconfig.json": '{\n  // checked\n  "compilerOptions": {"strict": true,},\n}'}, None),
        ({"tsconfig.json": '\ufeff{"include": ["src"]}'}, None),  # (a BOM, as tsc reads it)
        # (the review's probes: composite, an incremental build info or a trace - itself or in
        # what it extends - made tsc write where they said, outside the project too: it runs,
        # told on its line to write none of them)
        (
            {
                "base.json": COMPOSITE,
                "tsconfig.json": '{"extends": "./base.json", "compilerOptions": '
                '{"tsBuildInfoFile": "../../outside/x.json"}}',
            },
            None,
        ),
        ({"tsconfig.json": '{"compilerOptions": {"generateTrace": "../../out"}}'}, None),
        ({"node_modules/foo.json": COMPOSITE, "tsconfig.json": '{"extends": "foo"}'}, None),
        # (files as tsc takes them: its own, else from what it extends - the last one first)
        ({"b.json": '{"files": []}', "tsconfig.json": '{"extends": "./b.json"}'}, (
            proof_style.NO_FILES
        )),
        ({"b.json": '{"include": ["src"]}', "tsconfig.json": '{"extends": "./b", "files": []}'}, (
            None
        )),
        (
            {
                "a.json": '{"files": [], // a\n}',
                "b.json": '{"files": ["src/a.ts"]}',
                "tsconfig.json": '{"extends": ["./b.json", "./a.json"]}',
            },
            proof_style.NO_FILES,
        ),
        ({"tsconfig.json": '{"extends": "../../outside.json"}'}, proof_style.NO_BASE),
        ({"tsconfig.json": '{"extends": "./missing.json"}'}, proof_style.NO_BASE),
        ({"tsconfig.json": '{"extends": "./tsconfig.json"}'}, proof_style.NO_BASE),  # (a loop)
        ({"tsconfig.json": '{"extends": 1}'}, proof_style.NO_BASE),
        ({"base.json": '{"compilerOptions": {', "tsconfig.json": '{"extends": "./base.json"}'}, (
            proof_style.NO_BASE
        )),
    ],
)  # fmt: skip
def test_tsc_runs_where_its_tsconfig_checks_files_and_is_told_to_write_nothing(
    tmp_path, files, said
):
    root = tmp_path / "p"
    (root / "web" / "node_modules" / ".bin").mkdir(parents=True)
    tsc = "node_modules/.bin/tsc.cmd" if sys.platform == "win32" else "node_modules/.bin/tsc"
    (root / "web" / tsc).write_text("")
    (tmp_path / "outside.json").write_text('{"include": ["src"]}')
    for name, content in files.items():
        (root / "web" / name).parent.mkdir(parents=True, exist_ok=True)
        (root / "web" / name).write_text(content, encoding="utf-8")
    runs, notes = proof_style.planned(root, ["web/src/a.ts"])
    if said is not None:  # (never a pass row for nothing checked)
        assert (runs, notes) == ([], [said])
        return
    ((_tool, line, cwd, _files),) = runs
    # (its command line wins over any tsconfig: no build info, no trace, no output)
    assert line == (
        f"{tsc} --noEmit --pretty false --incremental false -p tsconfig.json"
        " --composite false --generateTrace null"
    )
    assert cwd == "web" and notes == []


def test_tsc_follows_at_most_eight_links_of_extends(tmp_path):
    (tmp_path / "node_modules" / ".bin").mkdir(parents=True)
    tsc = "node_modules/.bin/tsc.cmd" if sys.platform == "win32" else "node_modules/.bin/tsc"
    (tmp_path / tsc).write_text("")
    (tmp_path / "tsconfig.json").write_text('{"extends": "./c1.json", "include": ["src"]}')
    for n in range(1, MOST_EXTENDS + 2):
        (tmp_path / f"c{n}.json").write_text(f'{{"extends": "./c{n + 1}.json"}}')
    (tmp_path / f"c{MOST_EXTENDS}.json").write_text("{}")
    assert proof_style.planned(tmp_path, ["src/a.ts"])[1] == []
    (tmp_path / f"c{MOST_EXTENDS}.json").write_text(f'{{"extends": "./c{MOST_EXTENDS + 1}.json"}}')
    (tmp_path / f"c{MOST_EXTENDS + 1}.json").write_text("{}")
    assert proof_style.planned(tmp_path, ["src/a.ts"]) == ([], [proof_style.NO_BASE])


# --- the second session's round (W3-W5): what a tool said, how long its lines take ------------


@pytest.mark.parametrize(
    ("line", "tool", "runs"),
    [
        ("pip install ruff", "ruff", False),
        ("echo ruff", "ruff", False),
        ("ruff --version", "ruff", False),
        ("pytest -q -k ruff", "ruff", False),
        ("npm install eslint", "eslint", False),
        ("npx eslint -v", "eslint", False),
        ("pytest -k mypy", "mypy", False),
        ("ruff format --check . && echo ok", "ruff", False),
        (".venv/Scripts/ruff.exe check", "ruff", True),
        ("ruff check . && ruff format --check .", "ruff", True),
        ("FORCE_COLOR=0 uv run --frozen ruff check src", "ruff", True),
        ("python -m mypy src", "mypy", True),
        ("cd web && npx tsc --noEmit", "tsc", True),
    ],
)
def test_a_check_line_runs_a_tool_only_as_a_commands_program(line, tool, runs):
    assert proof_style.runs_tool(line, tool) is runs


@pytest.mark.parametrize(
    ("tool", "output", "said"),
    [
        (
            "ruff",
            "lint096.py:1:7: invalid-syntax: Expected a parameter name\nFound 1 error.\n",
            "ruff invalid-syntax - Expected a parameter name",
        ),
        (
            "ruff",
            "lint096.py:1:7: SyntaxError: Expected ')'\n",
            "ruff invalid-syntax - Expected ')'",
        ),
        ("mypy", "lint096.py:1: error: invalid syntax  [syntax]\n", "mypy syntax - invalid syntax"),
        ("tsc", "lint096.py(1,7): error TS1005: ',' expected.\n", "tsc TS1005 - ',' expected."),
        (
            "eslint",
            "lint096.py\n  1:7  error  Parsing error: Unexpected token\n",
            "eslint - Parsing error: Unexpected token",
        ),
    ],
)
def test_a_file_a_tool_cannot_parse_is_a_problem_not_unread_output(tmp_path, tool, output, said):
    # W3: ruff's concise `invalid-syntax:` was "its output was not read (exit 1)"
    run = proof_style.Run(tool, "x", ".", ("lint096.py",))
    rows = proof_style.rows_of(run, 1, output, tmp_path, {"lint096.py": [1]})
    assert [(one["state"], one["text"]) for one in rows] == [("failed", f"lint096.py:1: {said}")]
    # (on a line the turn did not write: said, never a pass)
    rows = proof_style.rows_of(run, 1, output, tmp_path, {"lint096.py": [2]})
    assert [one["state"] for one in rows] == ["note"]


REPEATED = ("a = 1\n" * 1200, "".join("b = 2\n" if n % 10 == 0 else "a = 1\n" for n in range(1200)))


def test_a_file_too_large_to_compare_in_time_is_not_judged_and_never_passes(tmp_path):
    # W4: only the files a tool said a problem in are compared, while the kind's time lasts
    run = proof_style.Run("ruff", LINE, ".", ("app.py", "big.py", "quiet.py"))
    texts = {"app.py": ("", NEW), "big.py": REPEATED, "quiet.py": REPEATED}
    added = proof_style.Changed(texts, time.monotonic() + 60)
    output = "app.py:1:8: F401 [*] `os` imported but unused\nbig.py:5:1: E501 Line too long\n"
    rows = proof_style.rows_of(run, 1, output, tmp_path, added)
    assert [(one["state"], one["text"]) for one in rows] == [
        ("failed", "app.py:1: ruff F401 - `os` imported but unused"),
        ("note", "ruff: 1 problems not judged - too large to compare in time: big.py"),
    ]
    assert sorted(added._lines) == ["app.py", "big.py"]  # (quiet.py: never compared)
    # (the kind's time gone: nothing is compared, nothing passes)
    late = proof_style.Changed({"app.py": ("", NEW)}, time.monotonic() - 1)
    rows = proof_style.rows_of(run, 1, "app.py:1:8: F401 x\n", tmp_path, late)
    assert [one["state"] for one in rows] == ["note"] and "not judged" in rows[0]["text"]


GROWTH = """
import sys, time
from app.checked.proof import changed_lines
lines, spread = int(sys.argv[1]), sys.argv[2] == "spread"
if spread:  # (every line its own, every 7th changed: anchored, exact)
    before = "".join(f"x{n} = {n}\\n" for n in range(lines))
    after = "".join(f"x{n} = {n + (n % 7 == 0)}\\n" for n in range(lines))
else:  # (one line repeated, every 10th changed: difflib's worst)
    before = "a = 1\\n" * lines
    after = "".join("b = 2\\n" if n % 10 == 0 else "a = 1\\n" for n in range(lines))
start = time.perf_counter()
said = changed_lines(before, after)
print(len(before), "none" if said is None else len(said), time.perf_counter() - start)
"""


@pytest.mark.parametrize(
    ("lines", "kind", "said"),
    [(400, "repeated", "40"), (2600, "repeated", "none"), (1300, "spread", "186")],
)
def test_comparing_a_files_lines_stays_short_whatever_its_size(lines, kind, said):
    """W4: autojunk-off difflib took 1.8 s on 1 000 repeated lines and grew past their square
    (2 600 such lines, 15.6 KB: about 30 s). In a child process, at most ~16 KB of input."""
    done = subprocess.run(
        [sys.executable, "-c", GROWTH, str(lines), kind],
        capture_output=True,
        text=True,
        timeout=scaled(60),
        cwd=Path(__file__).resolve().parents[1],
    )
    size, found, seconds = done.stdout.split()
    assert int(size) <= 16 * 1024 and found == said, done.stdout + done.stderr
    assert float(seconds) < (20 if os.environ.get("CI") else 5), done.stdout


@pytest.mark.parametrize(
    ("run", "texts", "gone", "said"),
    [
        # (pyproject's [tool.ruff]: its own part changed - another part did not change it)
        (
            ("ruff", ".", ("app.py",)),
            {"pyproject.toml": ("[tool.ruff]\n", "[tool.ruff]\nlint.ignore = ['F401']\n")},
            (),
            "pyproject.toml",
        ),
        (
            ("ruff", ".", ("app.py",)),
            {
                "pyproject.toml": (
                    '[project]\nname = "x"\n[tool.ruff]\n',
                    '[project]\nname = "y"\n[tool.ruff]\n',
                )
            },
            (),
            None,
        ),
        (
            ("ruff", ".", ("web/app.py",)),
            {"web/ruff.toml": ("", "exclude = ['*']\n")},
            (),
            "web/ruff.toml",
        ),
        (("ruff", ".", ("app.py",)), {"api/ruff.toml": ("", "exclude = ['*']\n")}, (), None),
        (("ruff", ".", ("app.py",)), {}, ("RUFF.toml",), "RUFF.toml"),
        (
            ("tsc", "web", ("web/a.ts",)),
            {"tsconfig.base.json": ("{}", '{"strict": false}')},
            (),
            "tsconfig.base.json",
        ),
        (
            ("mypy", ".", ("a.py",)),
            {"setup.cfg": ("[mypy]\n", "[mypy]\n[mypy-x.*]\nignore_errors = True\n")},
            (),
            "setup.cfg",
        ),
        (
            ("eslint", ".", ("a.js",)),
            {"package.json": ('{"name": "x"}', '{"name": "y"}')},
            (),
            None,
        ),
        (
            ("eslint", ".", ("a.js",)),
            {"package.json": ("{}", '{"eslintConfig": {"rules": {}}}')},
            (),
            "package.json",
        ),
    ],
)
def test_a_tools_settings_the_turn_changed_are_said_beside_what_it_found(run, texts, gone, said):
    # W5: the turn's `ignore = ["F401"]` made ruff quiet on its own lines
    tool, cwd, files = run
    note = proof_style.settings_changed(proof_style.Run(tool, "x", cwd, files), texts, gone)
    expected = proof_style.SETTINGS_CHANGED.format(tool=tool, path=said) if said else None
    assert note == expected


@pytest.mark.parametrize(
    ("tool", "output", "said"),
    [
        (
            "ruff",
            "\x1b[33mwarning\x1b[0m: No Python files found under the given path(s)\n",
            "ruff: not checked - it found none of the turn's files to check "
            "(No Python files found under the given path(s))",
        ),
        (
            "eslint",
            'a.js\n  0:0  warning  File ignored because of a matching ignore pattern. Use "--no-ignore"'
            " to override\n",
            "eslint: 1 of the turn's files not checked - its settings leave them out",
        ),
    ],
)
def test_a_tool_that_checked_none_of_the_files_never_passes(tmp_path, tool, output, said):
    # W5: a `force-exclude` over the turn's file: ruff ends 0, having checked nothing
    run = proof_style.Run(tool, "x", ".", ("a.js",))
    rows = proof_style.rows_of(run, 0, output, tmp_path, {"a.js": [1]})
    assert [(one["state"], one["text"]) for one in rows] == [("note", said)]


@pytest.mark.no_po
def test_ruffs_settings_the_turn_changed_are_said_on_its_row(make_client, wait_run, project_dir):
    set_up(project_dir)
    executor = ScriptedExecutor([PASS, RUFF_CLEAN])
    settings = '[project]\nname = "x"\n\n[tool.ruff]\nlint.ignore = ["F401"]\n'
    client, _model = make_client(
        [
            write("pyproject.toml", settings, "w0"),
            write("app.py", NEW),
            checks("k622"),
            text("done"),
        ],
        executor=executor,
    )
    cid, run_id = begin(client, project_dir, check_command="python check.py")
    rows = texts(wait_run(client, cid, run_id))
    assert "ruff's settings changed this turn (pyproject.toml) - the check runs by them" in rows
    assert "ruff: no problems on the lines this turn changed (1 files)" in rows, rows
