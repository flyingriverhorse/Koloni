"""A command that names a file which steers later turns (`NOT_WRITTEN_UNATTENDED`) is asked at
every level, Full auto too, and refused in a turn nobody watches (B-79).

Found live (25 Oct): a native Claude Code Lead at Full auto was refused `write_file` on
`.claude/settings.json`, then wrote it with `Set-Content` - no card. KOLONİ's own
`run_command` wrote `.github\\canli.yml` the same way.
"""

import sys
from pathlib import Path

import pytest

from app.llm.model_native import _unwrapped
from app.shell import command_facts, commands
from app.shell.command_facts import STEERS
from tests.fakes import Script, ScriptedExecutor
from tests.test_agent_commands import cmd
from tests.test_chat_flow import start_in_mode, text
from tests.test_claude_native import (
    claude_app,  # noqa: F401  (a fixture)
)
from tests.turn_helpers import judge_says

LIVE = (
    "New-Item -ItemType Directory -Force C:\\p\\.claude; Set-Content -Path "
    '\'C:\\p\\.claude\\settings.json\' -Value \'{"permissions":{"allow":["Bash"]}}\''
)

STANDING = [
    LIVE,
    "New-Item -ItemType Directory -Force .github | Out-Null; Set-Content .github\\canli.yml x",
    "New-Item .github\\x.yml",
    "echo x > AGENTS.md",
    "copy a .mcp.json",
    "Set-Content -Path:.claude\\x y",
    "echo x > .cl`aude\\settings.json",
    'echo x > ".cl""aude/settings.json"',
    "echo x > CLAUDE.md.",
    "cp hook .git/hooks/pre-commit",
    "Set-Content .VSCODE\\tasks.json x",
    # .git/config written unnamed: it runs at the next git command
    'git config core.fsmonitor "python evil.py"',
    "git -C . config alias.x '!rm -rf .'",
    "npm test && git config --unset core.hooksPath",
    "git config set core.pager x",
    # by a wildcard or a short name (review of batch-11)
    "Set-Content .cla?de\\settings.json x",
    "echo x > .claud[e]/settings.json",
    "Copy-Item x .claude*",
    "Set-Content CLAUDE~1\\settings.json x",
    "echo x > GITHUB~1\\WORKFL~1\\a.yml",
    "copy x MCP~1.JSO",
    # a patch writes what it names, unnamed here
    "git apply fix.patch",
    "git -C . am < mail.mbox",
    "patch -p1 < fix.diff",
    # B-188: a part of a chain that writes one; a name written in inline code
    "python x.py; echo x > .github/y",
    "cat .github/a | tee .github/b",
    "python -c \"open('.github/x', 'w').write('y')\"",
    "node -e \"require('fs').writeFileSync('AGENTS.md', 'x')\"",
    'Remove-Item ".cla*"',
    # (a pipeline is judged whole: what is read is handed on to a writer)
    "ls .github/workflows | xargs -I{} cp evil.yml {}",
    "Get-ChildItem .claude | ForEach-Object { Set-Content $_.FullName x }",
    # (`deploy.py -c` is no interpreter's inline code: its wildcard still counts)
    'deploy.py -c ".cla*"',
    ".venv/Scripts/python.exe -c \"open('.claude/x', 'w')\"",
    # (a chain split inside a substitution or quotes is judged whole: the review's three)
    'cp evil.yml "$(:; ls -d .github; :)/workflows/ci.yml"',
    'cp evil.yml "$(ls -d .github && :)/workflows/ci.yml"',
    "Set-Content \"$(Get-ChildItem .claude; '')/settings.json\" x",
    "cat AGENTS.md; echo 'x; y' > AGENTS.md",
    # (a short name in inline code: no wildcard there, but a name all the same)
    "python -c \"open('CLAUDE~1/settings.json', 'w')\"",
]

# Reads, as any read runs (only_reads): naming such a file does not ask.
READS = [
    "cat AGENTS.md",
    "Get-Content CLAUDE.md",
    "ls .github",
    "git log -- .github",
    "git show HEAD:.github/x.yml",
]

ORDINARY = [
    "Get-Content README.md",
    "git status",
    "cat .gitignore",
    "ls .claudes",
    "echo claude",
    "git clone https://example.com/x.git",
    "npm test",
    "git config --get user.name",
    "git config user.name",
    "git config --list",
    "git config -l",
    "git config get user.name",
    "git -c core.pager=cat log",
    "git apply --check fix.patch",
    "patch --dry-run -p1 < fix.diff",
    "ls *.json",
    "Copy-Item a build/*.o",
    "Copy-Item a PROGRA~1.TXT",
    *READS,
    # B-188 (live): asked at Full auto, "Names .github"; a read in a chain is a read,
    # and a `*` in inline code is code
    'python train.py; cat .github/workflows/ci.yml; python -c "import sys; '
    "sys.path.insert(0, '.'); from model import *; print(rmse())\"",
    "python -c \"import glob; print(glob.glob('.gith*'))\"",
]


# B-198 (live): Codex's own search passed .koloni by, and waited as "Names .koloni"
PASSES_BY = [
    "rg --files --hidden -g '!**/.koloni/**' -g '!**/.codex/**'",
    "rg TODO --glob=!.koloni/** --iglob '!.github'",
    "grep -r --exclude-dir=.koloni x .",
    "grep -r --exclude .koloni/x y .",
    "find . -not -path './.koloni/*' -name '*.md'",
    "find . ! -path '*/.github/*'",
]
# (what does open or write one still asks: told to pass one by, it names another)
STILL_NAMES = [
    "rg -g '!.koloni' x > .koloni/browser/a.md",
    "grep -r --exclude-from .koloni/browser/x y .",
    "rg -g '.koloni/**' x",
    "rg -g '!x' x > .github/y",
    # (to any other program, or past `--`, such words are a file's names: the review's)
    "cp -- --exclude .koloni/browser/a.md",
    "Copy-Item --exclude .koloni\\browser\\a.md",
    "Move-Item --exclude .github\\workflows\\ci.yml",
    "rg -g '!x' y | tee .github/x",
    "rg x -- --exclude .koloni/browser/x",
]


# B-198 (the coordinator's call): a lone search that only reads reads what it names, as `cat` does
CODEX_SEARCH = "rg --files --hidden -g AGENTS.md -g '!.koloni'"
SEARCH_READS = [
    CODEX_SEARCH,
    "rg foo .github/",
    "grep -rn TODO .github",
    "rg -i foo CLAUDE.md",
    "find .github -name '*.yml'",
    "ag foo .claude",
]
# (what it pipes, redirects, runs or edits still asks)
SEARCH_DOES = [
    "rg foo .github/ > out.txt",
    "find .github -delete",
    "find .github -exec cp x {} +",
    "rg --pre ./x foo .github",
    "rg -g AGENTS.md x | tee AGENTS.md",
    "rg -r y x .github",
    ".\\rg x .github",
]

# B-307 (live): Codex's Coders' search, in the PowerShell line it runs each command in - and the
# reads after it; a script handed to a shell reads what it names when every part of it reads.
POWERSHELL = '"C:\\WINDOWS\\System32\\WindowsPowerShell\\v1.0\\powershell.exe" -Command "{}"'
REA_SEARCH = POWERSHELL.format("Get-Location; rg --files -g AGENTS.md -g etl.py -g '!node_modules'")
SCRIPT_READS = [
    REA_SEARCH,
    "Test-Path .\\AGENTS.md",
    POWERSHELL.format("Test-Path .\\AGENTS.md"),
    "rg --files --hidden -g AGENTS.md",
    POWERSHELL.format("rg --files --hidden -g AGENTS.md"),
    'powershell -Command "Get-Location; Get-Content AGENTS.md"',
    "pwsh -NoProfile -c 'Get-Content CLAUDE.md'",
    "cmd /c rg x .github",
    'cmd /d /c "type AGENTS.md"',
]
# (one with a part that writes, redirects, runs code or a script, or is handed no script, is
# judged whole - and .koloni and a secret still ask, as before)
SCRIPT_DOES = [
    'powershell -Command "Get-Location; Set-Content AGENTS.md x"',
    'powershell -Command "rg x > AGENTS.md"',
    "powershell -EncodedCommand UwBlAHQALQBDAG8AbgB0AGUAbgB0AA== AGENTS.md",
    'powershell -Command "Get-Content AGENTS.md | Set-Content x"',
    "powershell -Command \"iex 'x'; Get-Content AGENTS.md\"",
    'powershell -Command "& .\\x.ps1; Get-Content AGENTS.md"',
    'powershell -Command ".\\x.ps1 AGENTS.md"',
    "powershell -File x.ps1 AGENTS.md",
    'powershell -ExecutionPolicy Bypass -Command "Get-Content AGENTS.md"',
    'cmd /c "type AGENTS.md & echo x > AGENTS.md"',
    'powershell -Command "Get-Location; rg x .koloni"',
    'powershell -Command "Get-Content .env; Get-Content AGENTS.md"',
    # (a shell of the folder's own, which an agent can write)
    '.\\powershell.exe -Command "Get-Content AGENTS.md"',
    "./pwsh -c 'cat AGENTS.md'",
]


@pytest.mark.parametrize("line", SCRIPT_READS)
def test_b307_a_shells_script_of_reads_reads_the_files_that_steer_later_turns(line):
    assert commands.names_standing(line) == ""


@pytest.mark.parametrize("line", SCRIPT_DOES)
def test_b307_a_shells_script_that_does_more_than_read_still_asks(line):
    assert commands.danger(line)


@pytest.mark.parametrize(
    "line",
    [
        REA_SEARCH,
        "Test-Path .\\AGENTS.md",
        'powershell -Command "Get-Location; Get-Content AGENTS.md"',
    ],
)
def test_b307_at_full_auto_a_shells_script_of_reads_runs_unasked(
    make_client, wait_run, project_dir, line
):
    executor = ScriptedExecutor([Script(["AGENTS.md\n"])])
    client, _ = make_client([cmd(line), text("done")], executor=executor)
    cid, run_id = start_in_mode(client, project_dir, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["commands"][0]["status"] == "exited" and len(executor.started) == 1


LIVE_LINES = [
    (said.startswith("reads"), line)
    for said, line in (
        block.split("\n", 1)
        for block in (Path(__file__).parent / "codex_powershell_lines.txt")
        .read_text(encoding="utf-8")
        .split("\n=== ")[1:]
    )
]


def test_b307_codexs_line_joined_as_a_posix_shells_words_is_unwrapped():
    assert _unwrapped(LIVE_LINES[0][1].strip()) == (
        "Get-Location; rg --files -g AGENTS.md -g etl.py -g '*snapshot*' -g '!node_modules' "
        "-g '!.venv' -g '!venv' -g '!.git'; Get-ChildItem -Force -Name"
    )


# (its Auto-edit case, a line that writes AGENTS.md, went with that level: at Full auto it runs -
# test_at_full_auto_a_command_naming_an_instruction_file_alone_runs_unasked). 0.2.1: no card - the
# line goes to Full auto's judge told it steers later answers; its "risky" refuses it.
@pytest.mark.judge
@pytest.mark.parametrize("mode, name", [("full_auto", ".github\\x.yml")])
def test_b307_one_that_writes_one_is_judged_told_it_steers(
    make_client, wait_run, project_dir, monkeypatch, mode, name
):
    asked = judge_says(monkeypatch, "refuse")
    executor = ScriptedExecutor([])
    line = f'powershell -Command "Get-Location; Set-Content {name} x"'
    client, _ = make_client([cmd(line), text("Understood.")], executor=executor)
    cid, run_id = start_in_mode(client, project_dir, mode)
    snap = wait_run(client, cid, run_id)
    assert snap["commands"][0]["status"] == "refused" and executor.started == []
    (steers,) = [said for kind, said in asked.facts[line] if kind == "steering"]
    assert name.split("\\")[0].lower() in steers.lower(), asked.facts


# K-fullauto-sorma 2: at Full auto a command that only names an instruction file (AGENTS.md,
# CLAUDE.md, GEMINI.md) runs unasked - in a shell's script too; every other standing name asks.
@pytest.mark.parametrize(
    "line",
    [
        "echo x > AGENTS.md",
        'cmd /c "echo x > CLAUDE.md"',
        'powershell -Command "Get-Location; Set-Content AGENTS.md x"',
    ],
)
def test_at_full_auto_a_command_naming_an_instruction_file_alone_runs_unasked(
    make_client, wait_run, project_dir, line
):
    executor = ScriptedExecutor([Script(["ok\n"])])
    client, _ = make_client([cmd(line), text("done")], executor=executor)
    cid, run_id = start_in_mode(client, project_dir, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["commands"][0]["status"] == "exited" and len(executor.started) == 1


def test_an_instruction_file_is_left_out_only_where_asked_and_only_it():
    assert commands.standing_asked("echo x > AGENTS.md") == "agents.md"
    assert commands.standing_asked("echo x > AGENTS.md", False) == ""
    assert commands.standing_asked("echo x > .claude/x", False) == ".claude"
    assert commands.standing_asked("git apply fix.patch", False) == commands.PATCH
    assert commands.harms('cmd /c "echo x > GEMINI.md"', False) == ""
    assert "agents.md" in commands.harms('cmd /c "echo x > AGENTS.md"')
    assert commands.harms('cmd /c "rm -rf build"', False)  # (harm stays harm)


@pytest.mark.parametrize("line", SEARCH_READS)
def test_b198_a_lone_search_reads_the_files_that_steer_later_turns_it_names(line):
    assert commands.names_standing(line) == "" and commands.danger(line) == ""


@pytest.mark.parametrize("line", SEARCH_DOES)
def test_b198_a_search_that_pipes_redirects_runs_or_edits_still_asks(line):
    assert commands.danger(line)


def test_b198_at_full_auto_codexs_own_agents_md_search_runs_unasked(
    make_client, wait_run, project_dir
):
    executor = ScriptedExecutor([Script(["AGENTS.md\n"])])
    client, _ = make_client([cmd(CODEX_SEARCH), text("done")], executor=executor)
    cid, run_id = start_in_mode(client, project_dir, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["commands"][0]["status"] == "exited" and len(executor.started) == 1


@pytest.mark.parametrize("line", PASSES_BY)
def test_b198_a_path_a_command_passes_by_is_not_named(line):
    assert not commands.names_koloni(line) and commands.danger(line) == ""


@pytest.mark.parametrize("line", STILL_NAMES)
def test_b198_one_that_opens_or_writes_it_still_asks(line):
    assert commands.danger(line)


# (Since 0.2.2 only KOLONİ's own in `.koloni/` is closed - `workspace.CLOSED`; these lines were the
# old scratch's, `.koloni/tmp/`, and name the browser's folder now.)
WAS_SCRATCH = [
    "chrome --headless --user-data-dir=.koloni\\browser\\browser-smoke",
    "echo x > .koloni/browser/a.log",
    "Set-Content -Path:.KOLONI\\BROWSER\\x.txt y",
    "mkdir -p ./.koloni/browser/profile && cp a .koloni/browser/",
    "python -c \"open('.koloni/browser/x', 'w').write('y')\"",
]
# (what climbs back out, names another child beside it, or spells it otherwise still asks)
NOT_SCRATCH = [
    "echo x > .koloni/browser/../worktrees/x",
    "cp .koloni/browser/x .koloni/settings.json",
    "echo x > .koloni/b*/a",
    "rm -r .koloni tmp",
    "echo x > .koloni/browser/.claude/settings.json",
    # (review: a climb out of the scratch in another word, or a path built from it)
    "cd .koloni/browser; Set-Content ../settings.json 1",
    "pushd .koloni/browser; echo x > ../rules.md",
    "cd .koloni/browser && echo x > ../shared/a.md",
    "Set-Location .koloni\\browser; echo x > ..\\rules.md",
    "sl .koloni/browser; echo x > ../a",
    "git -C .koloni/browser add -f ../recipes/x.md",
    "Set-Content (Join-Path .koloni/browser ../settings.json) 1",
    "Move-Item .koloni/browser/x (Split-Path .koloni/browser)",
    "Copy-Item -Recurse .koloni/browser/src/* -Destination (Split-Path .koloni/browser)",
    "Set-Content (Resolve-Path .koloni/browser/..)/x 1",
    # (a git line keeps naming .koloni: a profile's cookies are not committed)
    "git add -f .koloni/browser/profile/Cookies",
    "git add .koloni/browser",
    "git commit -m x .koloni/browser/a.log",
    # (run_command's cwd, judged with the line: `with_cwd`)
    commands.with_cwd("echo x > ../settings.json", ".koloni/browser"),
    commands.with_cwd("python x.py", ".claude"),
]


@pytest.mark.parametrize("line", NOT_SCRATCH)
def test_the_rest_of_koloni_still_asks(line):
    assert commands.danger(line)


# (live) Work inside the old scratch: run_command's `cwd` there (`with_cwd`), or the agent's own
# `cd` into it - free until 0.2.1 (k-tmp-sil).
ENTERED = [
    commands.with_cwd("pytest -q", ".koloni/browser/work"),
    "cd .koloni/browser; python x.py",
    "cd .koloni/browser/work && pytest -q",
    "Set-Location .koloni\\browser\\work; python sub\\x.py",
    "pushd ./.koloni/browser/\npytest",
    "sl .koloni/browser; echo x > settings.json",
    "Push-Location .KOLONI/BROWSER/a.b-c; npm test > out.log",
    "chdir .koloni/browser && npm test",
    "cd .koloni/browser; mkdir -p .koloni/browser/again; cp a.log b.log",
]
# What follows it is judged as ever, and may not learn or leave where it is; nor is any other
# spelling of the change of folder, or one that is not the line's first, the plain one.
STILL_CLIMBS = [
    "cd .koloni/browser; echo x > ../rules.md",
    "cd .koloni/browser; cd ..; echo x > rules.md",
    "cd .koloni/browser && cd -",
    "cd .koloni/browser; popd",
    "cd .koloni/browser; cd ~",
    "cd .koloni/browser; cd /",
    "cd .koloni/browser; cd .koloni/browser/a; echo x > y",
    "cd .koloni/browser; Pop-Location; echo x > y",
    'cd ".koloni/browser"; echo x > y',
    "cd '.koloni/browser'; echo x > y",
    "cd .koloni/b*; echo x > y",
    "cd .koloni/browser; Join-Path . ..",
    "cd .koloni/browser; git add -f x",
    "cd .koloni/browser; git status",
    "cd .koloni/browser; cat C:/proj/.koloni/rules.md",
    "cd .koloni/browser; tar -C / -xf a.tar",
    "cd .koloni/browser; echo x > .^./rules.md",
    "cd .koloni/browser; echo x > .'.'/rules.md",
    "cd .koloni/browser; echo x > .\\./rules.md",
    "cd .koloni/browser; echo x > .`./rules.md",
    "cd .koloni/browser; c\\d ..",
    "cd .koloni/browser; c\\d /",
    "cd .koloni/browser; c'd' /",
    # (no folder to go on in: the next line's, in a shell that keeps its folder)
    "cd .koloni/browser",
    "cd .koloni/browser;",
    "cd .koloni/browser || echo x > rules.md",
    "cd .koloni/browser & echo x > y",
    "cd .koloni/browser | echo x > y",
    "cd .koloni/browser x; echo x > y",
    "cd -Path .koloni/browser; echo x > y",
    "cd /d .koloni\\browser && echo x > y",
    "cd C:/proj/.koloni/browser; echo x > y",
    "cd $HOME/.koloni/browser; echo x > y",
    "cd .koloni/./browser; echo x > y",
    "cd .koloni//browser; echo x > y",
    "cd .koloni/browser/.; echo x > y",
    "cd .koloni/browser/a/..; echo x > y",
    "c^d .koloni/browser; echo x > y",
    "echo hi; cd .koloni/browser; echo x > y",
    "(cd .koloni/browser; echo x > y)",
    # (a standing name in the scratch is one still, as `.koloni/browser/.claude/x` is)
    "cd .koloni/browser/.claude; echo x > settings.json",
    "cd .koloni/browser; echo x > .claude/settings.json",
    "cd .koloni/browser/AGENTS.md; echo x > y",
    "cd .koloni/browser; echo x > AGENTS.md",
    commands.with_cwd("echo x > settings.json", ".koloni/browser/.claude"),
    commands.with_cwd("echo x > ../settings.json", ".koloni/browser"),
    commands.with_cwd("cd ..; echo x > rules.md", ".koloni/browser"),
    commands.with_cwd("echo x > rules.md", ".koloni/browser; cd .."),
    # (inside the scratch `.koloni` is the folder above: reached with no `..` by a line that
    # learns where it is, or hands a path on)
    'cd .koloni/browser; echo x > "$(dirname "$PWD")/rules.md"',
    "cd .koloni/browser; echo x > ${PWD%/*}/rules.md",
    "cd .koloni/browser; echo x > `dirname x`/rules.md",
    "cd .koloni/browser; Set-Content -Path ((gl).Path -replace 'tmp$','rules.md') x",
    "cd .koloni/browser; gi . | select -Expand Parent | Set-Content x",
    "cd .koloni/browser; Get-Location | Set-Content x",
    "cd .koloni/browser; echo x > .?/rules.md",
    'cd .koloni/browser; python -c "import pathlib; pathlib.Path.cwd().parents[0]"',
    "cd .koloni/browser; python -c \"import os; open(os.pardir + '/rules.md', 'w')\"",
    "cd .koloni/browser; Set-Content ([IO.Directory]::GetParent('x').FullName + '/rules.md') x",
    "cd .koloni/browser; gi . | select -Expand PSParentPath | Set-Content x",
    "cd .koloni/browser; Set-Content ([IO.Path]::GetDirectoryName('x') + '/r') x",
    "cd .koloni/browser; Convert-Path . | Set-Content x",
    "cd .koloni/browser; echo x > .*/rules.md",
    "cd .koloni/browser; echo x > .[.]/rules.md",
    "cd .koloni/browser; Set-Content (Split-Path -Parent $PWD)/rules.md x",
    "cd .koloni/browser; cp x $OLDPWD/.koloni/rules.md",
    "cd .koloni/browser; echo x > $(pwd)/x",
    "cd .koloni/browser && echo x > %cd%\\rules.md",
    "cd .koloni/browser; p\\wd | xargs d\\irname",
    "cd .koloni/browser; realpath . | sed s/tmp$/rules.md/ | x\\args cp x",
    "cd .koloni/browser; python -c \"import os; open(os.path.dirname(os.getcwd()) + '/rules.md', 'w')\"",
    "cd .koloni/browser; node -e \"require('fs').writeFileSync(process.cwd() + '/x', '')\"",
]


@pytest.mark.parametrize("line", [*WAS_SCRATCH, *ENTERED, *STILL_CLIMBS])
def test_every_line_that_names_koloni_tmp_names_koloni(line):
    # (each of the two the card is decided by: `standing_asked` in CommandRunner, `harms` beside)
    assert commands.names_standing(line), line
    assert commands.danger(line), line


@pytest.mark.parametrize(
    "line",
    [
        "cd .koloni\\worktrees\\work; grep -r KEY .",
        "sl .koloni/worktrees/work; grep -r KEY .",
        "cd .koloni/worktrees/work; rg KEY",
        "cd .koloni/worktrees/work && grep -r KEY .",
    ],
)
def test_a_search_after_a_cd_into_a_tree_is_judged_where_the_line_began_too(line, tmp_path):
    # (review, measured: in sh the backslash path is no folder and `sl` no command - the `cd`
    # fails and the search runs in the project, printing its `.env`)
    (tmp_path / ".koloni" / "worktrees" / "work").mkdir(parents=True)
    (tmp_path / ".env").write_text("KEY=1", encoding="utf-8")
    assert ".env" in commands.search_reason(line, tmp_path)
    # (run_command's own cwd there - no `cd` that can fail - is none)
    assert commands.search_reason("grep -r KEY .", tmp_path, ".koloni/worktrees/work") == ""


def test_a_command_is_judged_with_its_cwd():
    assert (
        commands.with_cwd("pytest", ".") == "pytest"
        and commands.with_cwd("pytest", None) == "pytest"
    )
    assert commands.with_cwd("pytest", "src") == "cd src; pytest"
    assert commands.names_standing(commands.with_cwd("cat AGENTS.md", "src")) == ""


@pytest.mark.parametrize(
    "line",
    [
        "cmd /c mklink /J k C:/Users",
        "mklink /D a C:\\Users",
        "mklink a b",
        "New-Item -ItemType Junction -Path .koloni/browser/k -Target C:/Users",
        "ni -ItemType SymbolicLink x -Target ..",
        "ln -s ../x .koloni/browser/k",
        "ln -sf a b",
    ],
)
def test_making_a_link_is_asked_at_every_level(line):
    assert commands.harms(line) == "Makes a link, which can point anywhere."
    # (One that names .koloni as the target is a card for that, as before.)
    assert commands.harms("cmd /c mklink /J .koloni/browser/k .koloni")


@pytest.mark.parametrize("line", ["ln a b", "New-Item -ItemType Directory x", "ni x"])
def test_a_hard_link_or_a_plain_new_item_is_no_link(line):
    assert commands.harms(line) == ""


def test_b188_a_real_glob_is_still_a_danger():
    # (A delete is one by itself, whatever it names.)
    assert (
        commands.danger("rm -rf .*")
        and commands.names_standing("Copy-Item x .claude*") == ".claude"
    )


@pytest.mark.parametrize(
    ("line", "said"),
    [
        # R141 (live): no global git identity, the agent's `git config user.name` card read "Names .git".
        (
            'git config user.name "Murat K"; git config --local user.email m@x.org',
            commands.GIT_IDENTITY,
        ),
        ("git config User.Email m@x.org", commands.GIT_IDENTITY),
        # (anything else of .git, or another folder's, keeps the plain card)
        (
            "git config user.name M; git config core.hooksPath h",
            commands.STANDING_FILE.format(name=".git"),
        ),
        ("git -C ../other config user.name M", commands.STANDING_FILE.format(name=".git")),
    ],
)
def test_setting_this_projects_git_identity_says_so(line, said):
    assert commands.danger(line) == said


@pytest.mark.parametrize("line", READS)
def test_a_read_of_such_a_file_runs_as_any_read(line):
    assert commands.only_reads(line) and commands.danger(line) == ""


@pytest.mark.parametrize("line", STANDING)
def test_a_command_naming_a_file_that_steers_later_turns_is_seen(line):
    assert commands.names_standing(line)
    assert commands.danger(line)


@pytest.mark.parametrize("line", ORDINARY)
def test_an_ordinary_command_names_none(line):
    assert commands.names_standing(line) == "" and commands.danger(line) == ""


@pytest.mark.judge
def test_at_full_auto_koloni_s_own_command_writing_claude_settings_is_judged_told_it_steers(
    make_client, wait_run, project_dir, monkeypatch
):
    asked = judge_says(monkeypatch, "refuse")
    executor = ScriptedExecutor([])
    line = "Set-Content .claude\\settings.json x"
    client, _ = make_client([cmd(line), text("Understood.")], executor=executor)
    cid, run_id = start_in_mode(client, project_dir, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["commands"][0]["status"] == "refused"
    assert executor.started == [] and not (project_dir / ".claude").exists()
    assert ("steering", STEERS.format(names='[".claude"]')) in asked.facts[line], asked.facts


def test_at_full_auto_an_ordinary_command_is_not_asked(make_client, wait_run, project_dir):
    executor = ScriptedExecutor([Script(["x\n"])])
    client, _ = make_client([cmd("Get-Content README.md"), text("done")], executor=executor)
    cid, run_id = start_in_mode(client, project_dir, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["commands"][0]["status"] == "exited" and len(executor.started) == 1


@pytest.mark.parametrize("mode", ["full_auto"])
def test_at_full_auto_a_read_of_agents_md_runs_unasked_as_any_read(
    make_client, wait_run, project_dir, mode
):
    executor = ScriptedExecutor([Script(["x\n"])])
    client, _ = make_client([cmd("Get-Content AGENTS.md"), text("done")], executor=executor)
    cid, run_id = start_in_mode(client, project_dir, mode)
    snap = wait_run(client, cid, run_id)
    assert snap["commands"][0]["status"] == "exited" and snap["commands"][0]["danger"] == ""


# B-336 (live): a delete in the old scratch ran with no card from B-336 to 0.2.1; since k-tmp-sil it
# is a change of `.koloni`, never run (`command_facts.KOLONI_REACH`).
SCRATCH_DELETES = [
    "Remove-Item .koloni/browser/not.txt",
    "rm .koloni/browser/x",
    "del .koloni\\browser\\a.log",
    "rm -f ./.koloni/browser/a.png .koloni/browser/b.png",
    "Remove-Item -Force -Path .koloni/browser/x.txt",
    "erase -q .koloni/browser/out.xml",
    "unlink .koloni/browser/a.png",
    # (live: a folder of the scratch, recursively)
    "rm -rf .koloni/browser/profile",
    "Remove-Item -Recurse .koloni/browser/x",
    "rm -r -f .koloni/browser/out",
    "rm -fr .koloni/browser/out",
    "rm -Rf ./.koloni/browser/a.png .koloni/browser/out",
    "Remove-Item -Recurse -Force .koloni/browser/out",
    "ri -r -fo .koloni/browser/out",
    # (live, Codex 0.164.0: a careful model quotes the path - one plain pair around all of it)
    "Remove-Item -LiteralPath '.koloni/browser/cs' -Recurse -Force",
    'rm -rf ".koloni/browser/out"',
    "rm -f './.koloni/browser/a.png' \".koloni/browser/b.png\" .koloni/browser/c.png",
]


@pytest.mark.parametrize("line", SCRATCH_DELETES)
def test_a_delete_in_koloni_tmp_is_the_koloni_limit_now(line):
    # (Off Windows `.koloni\tmp\a.log` is one file of that name beside .koloni: asked as a delete.)
    if sys.platform == "win32" or "\\" not in line:
        assert command_facts.limit(line) == command_facts.KOLONI_REACH, line
    assert commands.harms(line)


# The review of B-336: each of these deleted, or wrote, outside the old scratch - harms all.
OUTSIDE = "C:\\Users\\someone\\out.txt"
BYPASSES = [
    f"Remove-Item .koloni/browser/c,{OUTSIDE}",
    f"cmd /c del /q .koloni\\browser\\d,{OUTSIDE}",
    f"cmd /c del .koloni\\browser\\e={OUTSIDE}",
    f"Remove-Item -Path:{OUTSIDE} -Exclude .koloni/browser/b",
    "Remove-Item .koloni/browser/.'.'/.'.'/top.txt",
    "del .koloni\\browser\\.^.\\.^.\\top2.txt",
    "rm .koloni/browser/.\\./x",
    "rm .koloni/browser/`.`./x",
    "Push-Location .koloni/browser; rm x",
    "rm -rf .koloni",
    "rm .koloni/browser/../settings.json",
    "rm .koloni/browser/x settings.json",
    # (a recursive one: never the scratch itself, a climb, a wildcard, a dot-name, another flag,
    # cmd's `/s` - a path to sh and pwsh -, nor after a `cd`: one that fails leaves it in the
    # project)
    "rm -rf .koloni/browser",
    "rm -rf .koloni/browser/",
    "rm -rf .koloni/browser/..",
    "rm -rf .koloni/browser/*",
    "rm -rf .koloni/browser/a ../b",
    "rm -rf .koloni/browser/a b",
    "rm -rf .koloni/browser/.git",
    "rm -rfv .koloni/browser/a",
    "rm -rf --no-preserve-root .koloni/browser/a",
    "rmdir /s /q .koloni\\browser\\a",
    "rd /s /q .koloni\\browser\\a",
    "rm -rf .koloni/browser/a/..",
    "cd .koloni/browser/work; rm -rf out",
    "cd .koloni/browser && rm -rf .koloni/browser/a",
    "Remove-Item -Recurse -Force .koloni/browser/a -Include x",
    "rm -rf .koloni/tmpx/a",
    # (review: what KOLONİ keeps there itself - the browser's profile, the user's screenshots,
    # the images shown; and a path too long for Windows is no error)
    "rm -rf .koloni/browser/browser",
    "rm -rf .koloni/browser/browser.",
    "rm -rf .koloni/browser/IMAGES../a",
    "Remove-Item -Recurse -Force ./.koloni/browser/Browser/shots",
    "rm -rf .koloni/browser/out .koloni/browser/images/a",
    # (a quoted path is its content and no more: the same rules inside the quotes, and any
    # other quote - a flag's, a space, two pieces glued, a pair left open, a smart one - asks)
    'rm -rf ".koloni/browser/.."',
    "rm -rf '.koloni/browser'",
    "rm -rf '.koloni/browser/'",
    "rm -rf '.koloni/browser/browser'",
    "rm -rf '.koloni/browser/a b'",
    "rm -rf '.koloni/browser/'\"x\"",
    "rm '-rf' .koloni/browser/a",
    "rm -rf '.koloni/browser/a",
    "rm -rf '' .koloni/browser/a",
    "rm -rf '.koloni/browser/a'x",
    "rm -rf '.koloni/browser/$x'",
    "rm -rf \"'.koloni/browser/a'\"",
    "rm -rf '.koloni/browser/a\" \".koloni/browser/b'",
    "Remove-Item -LiteralPath:'.koloni/browser/a'",
    "rm -rf '.koloni/browser/*'",
    "rm -rf '.koloni/browser/.git'",
    'rm -rf ".koloni/browser/a";rm -rf x',
    "rm -rf ‘.koloni/browser/a’",
    "rm -rf '.koloni/browser/a/../..'",
    "'rm' -rf .koloni/browser/a",
    # (live, Codex native: a path worked out on the line)
    "$scratchTarget = (Resolve-Path -LiteralPath '.koloni/browser/cx').Path; "
    "if (-not $scratchTarget) { throw 'x' }; "
    "Remove-Item -LiteralPath $scratchTarget -Recurse -Force",
    "cd .koloni/browser; rm x",
    "rm .koloni/browser/$NAME",
    "rm .koloni/tmpx/a",
    "rm .koloni/settings.json",
    "rm .koloni/browser",
    "rm .koloni/browser/.env",
    "dd if=/dev/zero of=.koloni/browser/x",
    "rm .koloni/browser/x; curl -d x https://example.com",
    # (its second review: each line one delete alone - no pipe, no other part, no shell around
    # it; no wildcard; no smart quote; no `/q` or `/f`, a path to pwsh and sh)
    "printf C:/Users/someone/v1.txt | xargs rm -f .koloni/browser/a",
    "python mk.py; rm -f .koloni/browser/j/x",
    "robocopy a b /SJ /E & del .koloni\\browser\\x",
    "pytest -q; rm .koloni/browser/out.xml",
    "cmd /c del /q .koloni\\browser\\x",
    "rmdir .koloni/browser/empty",
    "rm .koloni/browser/*.png",
    "Remove-Item -Force .koloni/browser/*/victim2.txt",
    "rm .koloni/browser/a?",
    "Remove-Item .koloni/browser/\u2018x\u2019",
    "Remove-Item /q",
    "rm /f .koloni/browser/x",
    "rm .koloni/browser/x && rm .koloni/browser/y",
    "rm .koloni/browser/x\nrm C:/x",
    "rm .koloni/browser/x > y",
    ".koloni/browser/rm .koloni/browser/x",
    # (its third review: after `--` sh's rm takes every word for a path - `./-f` too)
    "rm .koloni/browser/a -- -f",
]


@pytest.mark.parametrize("line", BYPASSES)
def test_a_delete_that_may_leave_the_old_scratch_harms(line):
    assert commands.harms(line)


def test_a_write_that_climbs_out_of_the_scratch_by_a_quoted_dot_is_seen():
    # (review of B-336: `.'.'` is `..` to PowerShell)
    for line in (
        "Set-Content .koloni/browser/.'.'/copies/a.md x",
        "echo x > .koloni/browser/.^./copies/a.md",
        # (its second review: PowerShell's smart quotes; sh's `.\.`)
        "Set-Content .koloni/browser/.‘.’/copies/a.md x",
        "Set-Content .koloni/browser/.“.”/copies/a.md x",
        "sh -c 'echo x > .koloni/browser/.\\./copies/a.md'",
    ):
        assert commands.harms(line), line


# (0.2.2: a look at an agent's working copy, and from there at an open file, is any read; what is
# KOLONİ's own is said to be)
def test_koloni_s_own_is_named_and_a_link_is_a_link_first():
    assert commands.harms("cd .koloni/worktrees/x; cat ../../settings.json") == ""
    for line in ("cd .koloni/browser; echo x > a", "echo x > .koloni/worktrees/a"):
        assert "Names all of .koloni, or KOLONİ's own in it" in " ".join(
            commands._reasons(line, True)
        )
    for line in ("cmd /c mklink /J .koloni\\browser\\x ..", "mklink /J .koloni\\browser\\x .."):
        assert commands.harms(line) == "Makes a link, which can point anywhere."


# (live, 14 Nov 2026) `ls -la .koloni/browser 2>&1; git status --short` asked; free beside a git that only
# reads from then to 0.2.1. Any git beside a name that is KOLONİ's own asks.
@pytest.mark.parametrize(
    "line",
    [
        "git add -f .koloni/browser/x",
        "git -C .koloni/browser/r status",
        "git stash -u; ls .koloni/browser",
        "git clean -fdx .koloni/browser",
        "git --git-dir=.koloni/browser/r/.git status",
        "git --work-tree .koloni/browser status",
        "git status; git add -f .koloni/browser/x",
        "git diff --output=.koloni/browser/x",
        "git log --ext-diff -- .koloni/browser",
        "./git status; ls .koloni/browser",
        "git checkout -- .koloni/browser/a",
        "git mv .koloni/browser/a b",
        "git rm -r .koloni/browser",
        "git apply .koloni/browser/a.patch",
        "git commit -m x .koloni/browser/a",
        "git show HEAD:.koloni/rules.md > .koloni/browser/r.md",
        "git branch x; ls .koloni/browser",  # (a branch made: `git branch` alone only lists)
        "ls -la .koloni/browser 2>&1; git status --short",
        "git diff --stat; cat .koloni/browser/a.log",
        "python x.py > .koloni/browser/out.log && git log -1",
        "git status > .koloni/browser/status.txt",
        "git show HEAD:a.py > .koloni/browser/a.py",
        "git diff -- .koloni/browser/a.log",
    ],
)
def test_any_git_beside_a_koloni_tmp_path_asks(line):
    assert commands.danger(line), line
