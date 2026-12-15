"""A working copy's agent runs the project's own venv Python by its full path (0.1.11, the user's
cards of 30 Nov): with the project's dependency folders linked in, the copy's `.venv` is the
project's, so that one path is read as the copy's own (`copy_venv.as_the_copys`) - and nothing
else of the project is opened. Its agent is told to run it from its copy; and a card asked for a
reason no rule lifts offers no rule.

Every line here is a string handed to the readers, or to the gate with a scripted runner."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from app.agent import LINKED_IN, RUN_LINKED, take_in_gates
from app.shell import copy_venv
from app.shell.commands import NAMES_PROJECT, copy_reason, installs
from app.workspace import copies
from tests.conftest import scaled
from tests.fakes import Script, ScriptedExecutor
from tests.test_agent_commands import cmd
from tests.test_agent_writes import wait_status
from tests.test_chat_flow import text
from tests.test_claim_scenarios import ORIGIN, agent, git_project
from tests.test_spawn import call, step

WINDOWS = sys.platform == "win32"
# A made-up project, KOLONİ's runtime beside it, and the copy's tree in its copies folder.
PROJECT = r"C:\Users\Demo\Projects\Ornek" if WINDOWS else "/home/demo/projects/ornek"
RUNTIME = r"C:\Users\Demo\koloni-rt" if WINDOWS else "/home/demo/koloni-rt"
OWN = copies.folders(Path(RUNTIME))[0] / "a" / "tree"
VENV = r"\.venv\Scripts\python.exe" if WINDOWS else "/.venv/bin/python"
FULL = PROJECT + VENV
HERE = VENV[1:]  # (the copy's own spelling: `.venv\Scripts\python.exe`)
NAMED = NAMES_PROJECT.format(root=PROJECT)
SEP = "\\" if WINDOWS else "/"

# The user's own lines (his cards, 30 Nov), by a made-up project.
USERS_LINES = [
    '$py="{py}"; & $py -m pytest tests/unit -q --tb=short 2>&1 | Select-Object -Last 30',
    "{py} -m pytest tests/unit/test_x.py -q",
    '& "{py}" -m pytest tests -q -x',
    '$py="{py}"; & $py -m pytest tests -q; & $py -c "import sys; print(sys.version)"',
]
# A variable set to it alone in its part, and only started: as the user's line.
STARTED_BY_VARIABLE = [
    "$py = '{py}'; & $py -m pytest -q",
    '$PY="{py}"; & $py -m pytest -q',
    "PY={py}; $PY -m pytest -q",
    'p={py} && "$p" -m pytest -q',
    '$py="{py}"; & $py -m pytest; & "$py" -V',
]


@pytest.fixture(autouse=True)
def take_in_on(monkeypatch):
    monkeypatch.setattr(take_in_gates, "ON", True)


def asked(command, linked=True, cwd="."):
    """What the gate asks of a line in the copy at every level: its copy's reason, else its
    install's (`AgentRunner._shared_install`)."""
    why = copy_reason(command, linked, PROJECT, RUNTIME, OWN, cwd, [PROJECT])
    return why or (installs(command) if linked else "")


@pytest.mark.parametrize("line", USERS_LINES)
def test_the_users_lines_name_the_project_only_where_the_copy_is_not_linked(line):
    command = line.format(py=FULL)
    assert asked(command) == "", command
    assert copy_reason(command, False, PROJECT, RUNTIME, OWN, ".", [PROJECT]) == NAMED, command


@pytest.mark.parametrize(
    "line", ["{py} -m pytest -q; echo EXIT=$LASTEXITCODE", "{py} -m pytest -q 2>&1 | tail -5"]
)
def test_a_started_path_beside_an_exit_code_or_a_pipe_is_the_copys(line):
    assert asked(line.format(py=FULL)) == "", line


@pytest.mark.parametrize("line", STARTED_BY_VARIABLE)
def test_a_variable_set_to_it_and_only_started_is_the_copys(line):
    assert asked(line.format(py=FULL)) == "", line


@pytest.mark.parametrize(
    "name",
    ["python", "python3", "python3.12"] + (["python.exe", "PYTHON.EXE"] if WINDOWS else []),
)
@pytest.mark.parametrize("venv", [".venv", "venv"])
def test_the_projects_venv_python_by_any_of_its_names_is_the_copys(venv, name):
    for bin_ in ("Scripts", "bin") if WINDOWS else ("bin",):
        full = SEP.join((PROJECT, venv, bin_, name))
        for line in (f"{full} -m pytest -q", f"'{full}' -m pytest", f"cd x; {full} -m pytest"):
            assert asked(line) == "", line


@pytest.mark.skipif(not WINDOWS, reason="Windows' slashes and case")
def test_on_windows_either_slash_and_any_case_is_the_projects_path():
    for spelt in (
        FULL.replace("\\", "/"),
        FULL.upper(),
        r"c:\users\demo\projects\ornek\.VENV\scripts\Python.exe",
    ):
        assert asked(f"{spelt} -m pytest -q") == "", spelt


@pytest.mark.parametrize(
    "line",
    [
        # the interpreter and any other mention of the project
        "{py} {p}{s}src{s}x.py",
        "{py} -c \"open(r'{p}{s}a','w')\"",
        "{py} -m pytest --rootdir={p}",
        "cd {p}; {py} -m pytest",
        "{py} -m pytest; type {p}{s}README.md",
        # another file of the venv
        "{p}{s}.venv{s}Scripts{s}pip.exe install x",
        "{p}{s}.venv{s}Scripts{s}pytest.exe -q",
        "{p}{s}.venv{s}Scripts{s}Activate.ps1",
        "{py} {p}{s}.venv{s}Lib{s}site-packages{s}x",
        "{p}{s}.venv{s}bin{s}python3.exe -m pytest",
        "{p}{s}.venv{s}bin{s}pythonw.exe -m pytest",
        # the path going on past the name, or glued before it
        "{py}{s}..{s}..{s}src",
        "{py}{s}..{s}..{s}..{s}src{s}x.py -m pytest",
        "{py}.bak -m pytest",
        "{py}:stream -m pytest",
        "{py}x -m pytest",
        "{py}\u00a0-m pytest",
        "{py}>out.txt",
        '"{py}"{s}..{s}..{s}..{s}src',
        '"{py} "{s}..{s}..{s}..{s}src',
        "x{py} -m pytest",
        'x"{py}" -m pytest',
        "\\\\?\\{py} -m pytest",
        # in quotes opened before it, a space joins words: never read as the copy's
        'Set-Content "a {py} {s}..{s}..{s}..{s}src{s}x" hi',
        'pytest "--rootdir={py} {s}..{s}..{s}.."',
        'cmd /c "{py} -m pytest"',
        'echo "a"; {py} -m pytest',
        "pytest “--rootdir={py} {s}..{s}..{s}..”",
        "{py} -m pytest “--basetemp=a {py} {s}..{s}..{s}..{s}src”",
        "Set-Content “a {py} {s}..{s}..{s}..{s}src{s}x” hi",
        # a venv not the project's own top one
        "{p}{s}sub{s}.venv{s}Scripts{s}python.exe -m pytest",
        # not started: a program's value, not where it begins (`$(...)`, `(...)` too)
        "$({py} -c 'print(1)')",
        "Set-Content ({py}) hi",
        "cmd /c {py} -m pytest",
        "env X=1 {py} -m pytest",
        "p={py} {py} -m pytest",
    ],
)
def test_what_else_names_the_project_still_does_in_a_linked_copy(line):
    command = line.format(py=FULL, p=PROJECT, s=SEP)
    assert asked(command) == NAMED, command


# The review of this slice (30 Nov): the path as a value - continued, built on, or a target -
# names the project at run time, whatever the gate reads of the copy's own spelling.
AS_A_VALUE = [
    '$p="{py}"; Set-Content "$p{s}..{s}..{s}..{s}src{s}x.py" hi',
    "$p='{py}'; Set-Content \"$p{s}..{s}..{s}..{s}src{s}x.py\" hi",
    '$p="{py}"; $r=Split-Path (Split-Path (Split-Path $p)); Set-Content "$r{s}src{s}x.py" hi',
    '$p="{py}"; $r=Split-Path (Split-Path (Split-Path $p)); Remove-Item -Recurse -Force "$r{s}src"',
    '$p="{py}"; Remove-Item -Recurse -Force ((Split-Path (Split-Path (Split-Path $p))) + "{s}src")',
    "$p={py}; Set-Content $p{s}..{s}..{s}..{s}src{s}x.py hi",
    "Set-Content (Join-Path {py} ..{s}..{s}..{s}src{s}x.py) hi",
    "Set-Content (Split-Path (Split-Path (Split-Path {py}))) hi",
    'p={py}; echo hi > "$(dirname "$(dirname "$(dirname "$p")")")/src/x.py"',
    "p={py}; rm -rf $(dirname $(dirname $(dirname $p)))/src",
    "PY={py} && rm -rf ${{PY%/.venv*}}/src",
    # the variable used any other way, or set any other way
    '$py="{py}"; & $py; & "$py{s}..{s}..{s}..{s}src{s}x.py"',
    '$py="{py}"; & ${{py}} -V',
    '$py="{py}"; & $($py) -V',
    '$py="{py}"; & $script:py -V',
    '$py="{py}"; $py.Length',
    '$py="{py}"; $py = "x"; & $py',
    '$py="{py}"; $py += "x"; & $py',
    '$py="{py}"; Set-Variable py x; & $py',
    '$py="{py}"; . ./x.ps1; & $py',
    '$py="{py}"; Split-Path $py',
    '$py="{py}"; cp x $py',
    '& $py; $py="{py}"',
    '$py="{py}" | Out-Null; & $py',
    "p={py}; read p; $p -V",
    "p={py}; IFS=/; $p -V",
    "p={py}; p=x; $p -V",
    'p={py}; "$p"/../src -V',
    # the path as a target
    "mv {py} x",
    "Move-Item {py} x",
    "ren {py} python.bak",
    "Rename-Item {py} x",
    "New-Item -Value hi -Path {py}",
    "curl -o {py} https://example.invalid/x",
    "Invoke-WebRequest https://example.invalid/x -OutFile {py}",
    "icacls {py} /grant x:F",
    "takeown /f {py}",
    "attrib -r {py}",
    "mklink /J x {py}",
    "git -C {py} status",
    "Set-Content {py} hi",
    "cp x {py}",
    "Copy-Item x -Destination {py}",
    "cp x --target-directory={py}",
    "echo x > {py}",
    "echo x >{py}",
    "tee {py}",
    "rm -rf {py}",
    "Remove-Item {py}",
    "del {py}",
    "{py} -m pytest -q 2>{py}",
    # (second review) a redirect's `&` or `|` ends no part: the path is its target
    "echo evil >& {py}",
    "echo evil 2>& {py}",
    "echo evil >| {py}",
    "cat <& {py}",
    "echo x &> {py}",
    "echo x &>> {py}",
    # (second review) a line break starts nothing: below the first line, data
    "while read p; do echo hi > $(dirname $(dirname $(dirname $p)))/src/x.py; done <<EOF\n{py}\nEOF",
    "p=(\n{py}\n); echo hi > $(dirname $(dirname $(dirname ${{p[0]}})))/src/x.py",
    "xargs -I@ cp evil @ <<EOF\n{py}\nEOF",
    "cat > run.ps1 <<EOF\n{py}\nEOF",
    "for p in \\\n{py}; do echo hi > $(dirname $(dirname $(dirname $p)))/src/x.py; done",
    "Set-Content x -Value @(\n{py}\n)",
    "echo hi |\n{py} -c x",
    '$PY="{py}"\n& $py -m pytest -q',
    # (last read) a `;` in an open bracket is a list's: the path there is data
    "for %i in (x;{py}) do del %i",
    "for %i in (x;{py}) do copy evil %i",
    "$a = @(1; {py}); Remove-Item $a[1]",
    "$a = $(1; {py}); Remove-Item $a",
    "if (1; {py}) {{ }}",
    "(cd x; {py} -m pytest)",
    # (last read) "the previous word" gives the started path back as a value
    "{py}; cp evil $_",
    "{py}; echo hi > $(dirname $(dirname $(dirname $_)))/src/x.py",
    "{py} -V; Set-Content $$ hi",
    "{py} -V; echo hi > !$/../../../src/x.py",
    # (a here-document on the same line, a here-string: no rewrite)
    "{py} -m pytest <<EOF\nx\nEOF",
    "{py} - <<< 'print(1)'",
    "Set-Content x @'\n{py}\n'@",
    'Set-Content x @"\n{py}\n"@',
]


@pytest.mark.parametrize("line", AS_A_VALUE)
@pytest.mark.parametrize("cwd", [".", "a/b/c"])
def test_the_path_as_a_value_still_names_the_project(line, cwd):
    command = line.format(py=FULL, s=SEP)
    assert asked(command, cwd=cwd) == NAMED, command


def test_a_venv_of_another_folder_is_as_it_was():
    other = PROJECT + "-old" + VENV
    home = str(Path(PROJECT).parent.parent) + VENV
    for command in (f"{other} -m pytest", f"{home} -m pytest"):
        assert asked(command) == copy_reason(command, False, PROJECT, RUNTIME, OWN), command
        assert copy_venv.as_the_copys(command, PROJECT) == command


@pytest.mark.skipif(not WINDOWS, reason="Windows' own spellings of a path")
def test_a_share_a_device_path_or_git_bashs_spelling_still_names_the_project():
    rest = FULL[2:]
    for spelt in (
        f"\\\\localhost\\c$\\{rest[1:]}",
        f"//localhost/c$/{rest[1:]}".replace("\\", "/"),
        f"\\\\?\\{FULL}",
        "/c" + rest.replace("\\", "/"),
    ):
        assert asked(f"{spelt} -m pytest") == NAMED, spelt
    # (a short name, or a drive `subst` made, is not seen as the project - as before)
    for spelt in (r"C:\Users\Demo\Projects\ORNEK~1" + VENV, r"X:" + VENV):
        command = f"{spelt} -m pytest"
        assert asked(command) == copy_reason(command, False, PROJECT, RUNTIME, OWN), spelt


@pytest.mark.parametrize("line", ["{py} -m pytest -q", "{py} -c pass", "{py} x.py"])
def test_a_copy_without_links_names_the_project(line):
    command = line.format(py=FULL)
    assert asked(command, linked=False) == NAMED, command


# Each line shape that starts it: the project's full path and the copy's own spelling get the same
# answer (every other shape names the project: `AS_A_VALUE`).
SHAPES = [
    "{py} -m pytest -q",
    "{py} -m pip install x",
    "{py} -m pip install -r requirements.txt",
    "{py} -m pip uninstall -y x",
    "{py} -m venv .venv",
    "{py} -m venv --clear .venv",
    "{py} -m pytest; {py} -m pip install x",
    '$py="{py}"; & $py -m pip install x',
    '& "{py}" -m pip install x',
    "x | {py} -m pip install y",
    "x && {py} -m pip install y",
    "x & {py} -m pip install y",
    "x |& {py} -m pip install y",
    "{py} -m pytest && rm -rf .venv",
]


@pytest.mark.parametrize("shape", SHAPES)
@pytest.mark.parametrize("cwd", [".", "src"])
def test_the_full_path_and_the_copys_own_spelling_get_the_same_answer(shape, cwd):
    full, here = shape.format(py=FULL), shape.format(py=HERE)
    assert asked(full, cwd=cwd) == asked(here, cwd=cwd), (full, asked(full, cwd=cwd))


def test_the_same_answer_is_a_card_where_it_should_be():
    for shape in ("{py} -m pip install x", "{py} -m venv .venv", "{py} -m pytest && rm -rf .venv"):
        assert asked(shape.format(py=FULL)), shape


def test_reading_the_line_is_quick_on_a_long_adversarial_one():
    # (16 KB at most, in a child process: a pattern that backtracks holds up that process, never
    # this test run)
    code = (
        "import sys, time\n"
        "from app.shell import copy_venv\n"
        "p, full = sys.argv[1], sys.argv[2]\n"
        "bad = [('=' + full + 'x') * (16_000 // (len(full) + 2)), \"'\" * 16_000,\n"
        "       ('\"' + full[:-1]) * (16_000 // len(full)), (' ' + full) * (16_000 // (len(full) + 1)),\n"
        "       ('=' + p + '/.venv/bin/python3.') * 300, ' ' * 15_000 + full + '\u00a0',\n"
        "       ('\"' + full + '\" ') * (16_000 // (len(full) + 3))]\n"
        "copy_venv.as_the_copys(full, p)  # (its first call imports the judge's names)\n"
        "began = time.perf_counter()\n"
        "for line in bad:\n"
        "    copy_venv.as_the_copys(line, p)\n"
        "print(1000 * (time.perf_counter() - began))\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", code, PROJECT, FULL],
        capture_output=True,
        text=True,
        timeout=scaled(60),
        cwd=Path(__file__).resolve().parents[1],
    )
    assert done.returncode == 0, done.stderr
    # (measured: 5 ms for all of them here; a prefix searched again per match was 4 ms each)
    limit = 400 if os.environ.get("CI") else 100
    assert float(done.stdout) < limit, done.stdout


@pytest.mark.parametrize(
    ("family", "why", "offered"),
    [
        ("rule", 'your rule "pytest" does not cover this line: …', True),  # (`cards.KEPT_OFF`)
        ("rule", "", True),
        ("outside", NAMED, False),
        ("install", "It installs or removes packages: …", False),
        ("other", "it may reach https://example.invalid", False),
    ],
)
def test_a_card_offers_its_rule_unless_the_gate_gave_it_a_reason(monkeypatch, family, why, offered):
    from datetime import datetime

    from app.db.models import Command
    from app.shapes import serialize

    monkeypatch.setattr(serialize, "_why_asked", lambda _command: why)
    row = Command(
        id="c", run_id="r", agent_id="a", tool_call_id="t", command="pytest -q", cwd=".",
        location="host", image=None, status="proposed", exit_code=None, output="",
        output_truncated=False, timeout_seconds=60, origin="koloni", keep_running=False,
        web_off=False, preview_url=None, judged=None, disposable=None, asked_reason=family,
        created_at=datetime(2026, 11, 30), started_at=None, ended_at=None,
    )  # fmt: skip
    said = serialize.command_out(row)["suggested_prefix"]
    assert said == ("pytest" if offered else ""), (family, said)


# --- through the gate, with a scripted runner ------------------------------------------------


def coder_runs(make_client, project_dir, monkeypatch, *commands, executor=None):
    """A Lead spawns a Coder that runs `commands`, at the Ask level, in a git project - the Coder
    on a branch of its own, in a worktree; the project's `.venv` is git's to ignore, so it is
    linked in where it is there: (client, cid)."""
    git_project(project_dir, monkeypatch, ignore=".venv/\n")
    client, _model = make_client(
        {
            "Lead": [step(call("spawn_agent", {"role": "Coder", "task": "test"}, "s")), text("ok")],
            "Coder": [*(cmd(one, f"k{at}") for at, one in enumerate(commands)), text("done")],
        },
        executor=executor,
    )
    client.headers["Origin"] = ORIGIN
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    settings = {"permission_mode": "auto_edit", "spawn_approval": "never"}
    assert client.patch(f"/api/conversations/{cid}", json=settings).status_code == 200
    client.post(f"/api/conversations/{cid}/messages", json={"content": "go"})
    return client, cid


def venv_python(project_dir):
    python = project_dir / ".venv" / ("Scripts/python.exe" if WINDOWS else "bin/python")
    python.parent.mkdir(parents=True)
    python.write_bytes(b"")
    return python


def card(client, cid, command):
    """The card of `command` once it waits, and its call's record."""
    snap = wait_status(client, cid, "waiting_approval")
    (asked_,) = [c for c in snap["commands"] if c["command"] == command]
    (made,) = [t for t in snap["tool_calls"] if t["id"] == asked_["tool_call_id"]]
    return snap, asked_, made


def test_in_a_linked_copy_the_projects_venv_python_is_an_ordinary_card(
    make_client, wait_run, project_dir, monkeypatch
):
    python = venv_python(project_dir)
    line = f"{python} -m pytest -q"
    executor = ScriptedExecutor([Script(["1 passed\n"], exit_code=0)])
    client, cid = coder_runs(make_client, project_dir, monkeypatch, line, executor=executor)
    snap, asked_, made = card(client, cid, line)
    assert agent(snap, "Coder")["copy"]["state"] == "own"  # (its worktree)
    # below Full auto: its usual card, with "Always" - no reason at every level
    assert asked_["status"] == "proposed" and not made["why_asked"], made
    assert asked_["suggested_prefix"].endswith("-m pytest"), asked_
    client.post(f"/api/commands/{asked_['id']}/approve", json={"remember": False})
    snap = wait_run(client, cid, snap["runs"][-1]["id"])
    assert [one for one, _cwd in executor.started] == [line]
    # its agent was told to run it from its copy, with the first thing it did there
    (ran,) = [t for t in snap["tool_calls"] if t["id"] == asked_["tool_call_id"]]
    assert agent(snap, "Coder")["id"] == ran["agent_id"]
    assert LINKED_IN + RUN_LINKED in ran["result"], ran["result"]


def test_without_links_it_names_the_project_and_its_card_offers_no_rule(
    make_client, wait_run, project_dir, monkeypatch
):
    line = f"{project_dir / '.venv' / 'Scripts' / 'python.exe'} -m pytest -q"
    client, cid = coder_runs(make_client, project_dir, monkeypatch, line)
    snap, asked_, made = card(client, cid, line)
    assert agent(snap, "Coder")["copy"]["state"] == "own"  # (its worktree)
    assert made["why_asked"] == NAMES_PROJECT.format(root=str(project_dir)), made
    # a rule would never let it by: none is offered
    assert asked_["suggested_prefix"] == "", asked_
    client.post(f"/api/commands/{asked_['id']}/reject", headers={"Origin": ORIGIN})
    snap = wait_run(client, cid, snap["runs"][-1]["id"])
    assert all(RUN_LINKED not in (t["result"] or "") for t in snap["tool_calls"])
