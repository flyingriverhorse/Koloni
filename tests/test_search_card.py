"""A command that searches a whole folder is asked at every level, Full auto too, while that
folder holds a secret file (the user's decision, 24 October). Written before the code.

Found in a real run (slice 89e): native agy at Full auto ran
`Get-ChildItem -Path . -Force -Recurse -File | Select-String -Pattern "FAKE"`. It named no
`.env`, so `names_secret` let it through, and `.env`'s line went to the model.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from app import workspace
from app.shell import commands
from tests.conftest import scaled
from tests.fakes import Script, ScriptedExecutor
from tests.test_agent_commands import approve, cmd
from tests.test_chat_flow import start, start_in_mode, text
from tests.test_claude_native import claude_app  # noqa: F401  (a fixture)
from tests.test_claude_native import start as start_claude
from tests.test_command_safety_scenarios import waiting

AGY = 'Get-ChildItem -Path . -Force -Recurse -File | Select-String -Pattern "FAKE"'

SEARCHES = [
    AGY,
    "cmd /c findstr /si key *",
    "findstr /S KEY app.py",
    "grep -rn KEY .",
    "grep -R KEY",
    "grep --recursive KEY .",
    "rg KEY",
    "ripgrep KEY",
    "ag KEY",
    "ack KEY",
    "git grep KEY",
    "powershell -Command 'Select-String -Path * -Pattern x'",
    "\"C:\\WINDOWS\\System32\\WindowsPowerShell\\v1.0\\powershell.exe\" -Command 'rg KEY'",
    "Select-String -Pattern KEY",
    "sls KEY *",
    "Get-ChildItem -Recurse | Get-Content",
    "gci -rec -File | % { gc $_ }",
    "Get-Content *",
    "gc *.env*",
    "type *",
    "cat *",
    "find . -type f -exec cat {} +",
    "find . -name '*.py' | xargs grep KEY",
    "ls -R | xargs cat",
    "npm test && rg KEY",
    "Select-String -Pattern KEY -Path (Get-ChildItem -Recurse -File)",
    "gc (gci -r -File)",
    "sls KEY -Path (gci -r).FullName",
    "git --no-pager grep KEY",
    "git -C . grep KEY",
    # (B-46: what a pipe hands Select-String or a reader is still seen)
    "Get-ChildItem -Recurse | Select-String KEY",
    "Select-String -Path .\\* -Pattern KEY",
    "gci | sls KEY",
    "rg --files | Get-Content",
    "rg --files-with-matches KEY",
    # (found in review, 25 Oct) what else hands Select-String files; grep's other recursion
    "gi * | sls KEY",
    "Get-Item * | Select-String KEY",
    "Resolve-Path * | sls KEY",
    "git ls-files --others | % { gc $_ } | sls KEY",
    "grep -d recurse KEY .",
    "grep --directories recurse KEY .",
    "grep -drecurse KEY .",
    "gci -Depth 9 -File | gc",
    # a lister of one level handed to Get-Content opens each file it names (29 Oct)
    "gci | gc",
    "ls | cat",
    "dir -File | Get-Content",
    "gci tests | gc",
    "gci | gc | sls KEY",
    # (review, 29 Oct) opened in a block, or past a stage that only shapes the names
    "gci | % { gc $_ }",
    "Get-ChildItem | foreach-object { Get-Content $_ }",
    "gci | select -first 3 | gc",
    "gci | sort | gc",
]

ORDINARY = [
    "npm test",
    "git status",
    "git commit -m 'fix the search'",
    "Get-Content README.md",
    "grep KEY app.py",
    "Select-String -Path README.md -Pattern KEY",
    "Select-String KEY README.md",
    "findstr /c:test app.py",
    "ls",
    "ls -la",
    "Get-ChildItem",
    "Get-ChildItem -Recurse",
    "find . -name x",
    "pytest -q",
    "python x.py",
    # (seen live, 24 Oct: B-46) names only; what came down a pipe from the web
    "rg --files -g AGENTS.md",
    "curl.exe -s https://example.com | Select-String -Pattern '<title>'",
    "gci",
    "gc a.py",
    "gci | measure-object",
    "gci | select name",
    "ls | head",
]


@pytest.mark.parametrize("command", SEARCHES)
def test_a_search_of_the_whole_folder_is_seen(command):
    assert commands.searches_folder(command)


@pytest.mark.parametrize("command", ORDINARY)
def test_an_ordinary_command_is_no_search(command):
    assert not commands.searches_folder(command)


def test_in_full_auto_a_search_is_asked_where_the_project_holds_a_secret(
    make_client, wait_run, project_dir
):
    (project_dir / ".env").write_text("KEY=FAKE\n", encoding="utf-8")
    executor = ScriptedExecutor([])
    client, _ = make_client([cmd("rg KEY"), text("Understood.")], executor=executor)
    cid, run_id = start_in_mode(client, project_dir, "full_auto")
    asked = waiting(client, cid, 1)[0]
    assert "searches the whole folder" in asked["danger"]
    client.post(f"/api/commands/{asked['id']}/reject")
    snap = wait_run(client, cid, run_id)
    assert executor.started == [] and snap["tool_calls"][0]["status"] == "denied"


def test_in_full_auto_a_search_runs_unasked_where_the_project_holds_none(
    make_client, wait_run, project_dir
):
    executor = ScriptedExecutor([Script(["hello.py:1:x\n"])])
    client, _ = make_client([cmd("rg KEY"), text("done")], executor=executor)
    cid, run_id = start_in_mode(client, project_dir, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["commands"][0]["status"] == "exited" and len(executor.started) == 1


def test_where_the_project_holds_no_secret_a_searchs_card_says_nothing_of_one(
    make_client, wait_run, project_dir
):
    # (B-44: the line once showed on every search card at Ask)
    client, _ = make_client([cmd("rg TODO"), text("done")], executor=ScriptedExecutor([]))
    cid, run_id = start(client, project_dir)
    asked = waiting(client, cid, 1)[0]
    assert asked["danger"] == ""
    # (nor where nobody looked: the answer to a decision does not say it either)
    assert client.post(f"/api/commands/{asked['id']}/reject").json()["danger"] == ""
    wait_run(client, cid, run_id)


def test_where_the_project_holds_no_secret_a_clis_search_card_says_nothing_of_one(
    claude_app, wait_run, project_dir
):  # noqa: F811
    bash = {"tool": "Bash", "ask": True, "input": {"command": "rg TODO"}, "result": "x"}
    client, provider, _ = claude_app([bash, {"say": "done"}])
    cid, run_id = start_claude(client, project_dir, provider, "full_auto")
    asked = waiting(client, cid, 1)[0]
    assert asked["origin"] == "cli" and asked["danger"] == ""
    client.post(f"/api/commands/{asked['id']}/reject")
    wait_run(client, cid, run_id)


def test_an_always_run_rule_does_not_cover_a_search_while_the_project_holds_a_secret(
    make_client, wait_run, project_dir
):
    (project_dir / ".env").write_text("KEY=FAKE\n", encoding="utf-8")
    executor = ScriptedExecutor([Script(["x\n"]), Script(["y\n"])])
    client, _ = make_client(
        [cmd("rg TODO", "k1"), cmd("rg KEY", "k2"), text("done")], executor=executor
    )
    cid, run_id = start(client, project_dir)
    first = waiting(client, cid, 1)[0]
    assert first["suggested_prefix"] == "rg"
    approve(client, first["id"], remember=True)
    second = waiting(client, cid, 2)[1]  # the rule `rg` is there, and it still asks
    assert second["command"] == "rg KEY"
    approve(client, second["id"])
    wait_run(client, cid, run_id)


def test_a_native_clis_search_is_asked_in_full_auto_where_the_project_holds_a_secret(
    claude_app, wait_run, project_dir
):  # noqa: F811
    (project_dir / ".env").write_text("KEY=FAKE\n", encoding="utf-8")
    bash = {"tool": "Bash", "ask": True, "input": {"command": AGY}, "result": "x"}
    client, provider, _ = claude_app([bash, {"say": "done"}])
    cid, run_id = start_claude(client, project_dir, provider, "full_auto")
    asked = waiting(client, cid, 1)[0]
    assert asked["origin"] == "cli" and asked["command"] == AGY
    client.post(f"/api/commands/{asked['id']}/reject")
    snap = wait_run(client, cid, run_id)
    assert [v["behavior"] for v in claude_app.record()["asked"]] == ["deny"]
    noted = json.loads(snap["tool_calls"][0]["arguments"])
    assert "searches the whole folder" in noted["reason"] and ".env" in noted["reason"]


def test_a_secret_installed_in_node_modules_or_venv_or_in_git_is_not_counted(tmp_path):
    for kept in ("node_modules/pkg/.env", ".venv/lib/x.pem", ".git/config", "src/.env.example"):
        (tmp_path / kept).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / kept).write_text("x", encoding="utf-8")
    assert workspace.secret_held(tmp_path.resolve()) is None
    assert commands.search_reason("rg KEY", tmp_path.resolve()) == ""
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / ".env").write_text("x", encoding="utf-8")
    workspace._held.clear()  # (the answer is kept a few seconds)
    assert ".env" in commands.search_reason("rg KEY", tmp_path.resolve())


# A search, or a lister feeding a reader, inside a group of the line - a script block, a loop's or
# a condition's body or header, `( )`, `$( )`, a case's branch, in a shell's quoted line too - reads
# no scope where it is fed: it reaches every secret file, run from a folder below too (1 Dec: each
# read the project's `.env` unasked from `tests`). What the block is fed is not followed.
IN_A_GROUP = [
    "foreach ($d in '..') { gci $d -Recurse | gc }",
    "'..' | % { gci $_ -Recurse | gc }",
    "'..' | ForEach-Object { gci $_ -Recurse } | gc",
    "'..' | % { gci $_ } | gc",
    "1..3 | % { rg KEY .. }",
    "gci | % { gc $_ }",
    "gci -Recurse | % { gc $_.FullName }",
    "gci -Recurse | Where-Object { $_.Name -like '*.env' } | gc",
    "& { rg KEY }",
    "Invoke-Command { gci -Recurse | gc }",
    "if ($true) { rg KEY }",
    "try { rg KEY } catch { }",
    "function f { rg KEY }; f",
    "for d in ..; do grep -r KEY $d; done",
    'echo .. | while read d; do grep -r KEY "$d"; done',
    "for f in $(ls -R ..); do cat $f; done",
    "( cd ..; rg KEY )",
    "{ rg KEY; }",
    'find . -type f | while read f; do cat "$f"; done',
    "ls | xargs -I{} cat {}",
    "x=$(rg KEY src)",
    "pwsh -c \"foreach ($d in '..') { gci $d -Recurse | gc }\"",
    "bash -c 'for d in ..; do grep -r KEY $d; done'",
    # (and their kin: a bracket inside the block, a value set there, a case's branch, xargs's
    # `{}` apart)
    "foreach ($d in '..') { Get-Content (Join-Path $d '*') }",
    "if ($true) { $x = rg KEY ..; $x }",
    r"""foreach ($d in '..') { $c = Get-Content "$d\*"; $c }""",
    "case x in *) grep -r KEY ..;; esac",
    "ls | xargs -I {} cat {}",
    "ls | xargs -I '{}' cat '{}'",
    # (review of 1 Dec) a shell's line handed by xargs, or alone
    "find . -type f | xargs -I{} sh -c 'cat {}'",
    "find . -type f -print0 | xargs -0 -I{} sh -c 'cat {}'",
    "find . -type f | xargs -I {} sh -c 'cat {}'",
    'find . -type f | xargs -I{} sh -c "cat {}"',
    """find . -type f | xargs -I{} bash -c 'cat "{}"'""",
    "ls -R | xargs -I{} sh -c 'cat {}'",
    "gci -r | xargs -I{} sh -c 'cat {}'",
    "find src -type f | xargs -I{} sh -c 'cat {}'",
    "xargs -a list.txt -I{} sh -c 'cat {}'",
    "echo .. | xargs -I{} sh -c 'rg KEY {}'",
    "echo .. | xargs -I {} sh -c 'grep -r KEY {}'",
    "bash -c 'rg KEY ..'",
    'bash -c "rg KEY .."',
    "sh -c 'grep -r KEY ..'",
    "sh -c 'rg KEY ..; true'",
    "bash -c 'rg KEY .. | head'",
    """find . -type f | xargs sh -c 'cat "$@"' _""",
    # ...the words `case` and `esac` elsewhere in the line; a search in a foreach's header
    "foreach ($l in gci .. -Recurse | Get-Content) { $l } <# case esac #>",
    "foreach ($l in gci -Recurse | gc) { $l } # case esac",
    "echo case esac; foreach ($f in ls -R .. | cat) { $f }",
    "$w = 'case','esac'; foreach ($l in gci -Recurse | Get-Content) { $l }",
    "foreach ($f in rg KEY ..) { $f }",
    "foreach ($f in rg -l KEY ..) { $f }",
    "foreach ($l in rg KEY .. | sort) { $l }",
    "foreach ($f in gci .. -r | gc) { 1 }",
    # ...a shell's here-document, a substitution in a message, a line handed to a shell
    "bash <<'EOF'\nrg KEY ..\nEOF",
    "bash <<'EOF'\n( rg KEY .. )\nEOF",
    'echo "$(rg KEY ..)"',
    'cmd /c "for /r %f in (*) do type %f"',
    "iex \"foreach ($d in '..') { gci $d -Recurse | gc }\"",
    "sh -c '(rg KEY ..)'",
    "bash -c '{ rg KEY ..; }'",
    # ...a value set, with no group too; cmd's walks
    "$x = rg KEY ..",
    "$x = rg KEY ..; $x",
    "$x = gci .. -r; $x | gc",
    "for /f %f in ('dir /s /b ..') do type %f",
    "for /r %f in (*) do type %f",
    'forfiles /s /c "cmd /c type @path"',
    'forfiles -s -c "cmd /c type @path"',
    # (second review of 1 Dec) every way PowerShell sets a value; text piped into a shell
    "${x} = rg KEY ..",
    "[string]$x = rg KEY ..",
    "$x += rg KEY ..",
    "$h.k = rg KEY ..",
    "$a[0] = rg KEY ..",
    'echo "rg KEY .." | sh',
    "echo 'rg KEY ..' | bash -s",
    'Write-Output "rg KEY .." | iex',
    'echo "gci .. -r | gc" | pwsh -Command -',
    "cat run.txt | sh",
    "printf '%s\\n' \"cat x\" | bash",
    'echo "type x" | cmd',
    # ...and a loop that reads files by its variable, as a bare `gc $f` does
    "foreach ($f in 'a.py','b.py') { gc $f }",
    'for f in *.py; do head -1 "$f"; done',
]
# Read from the top only: from `tests`, these search `tests` alone, which holds no secret file.
ASK_AT_THE_TOP = [
    "if true; then rg KEY; fi",
    "$x = gci -Recurse | gc; $x",
]
# ...but a group that searches nothing, a search kept to a folder with no secret in it - behind
# a lead word or a value set too -, a message's brackets and a data here-document's body ask
# nothing (from the top: from `tests`, `src` names no folder there).
NO_SEARCH_IN_A_GROUP = [
    "gci tests -Recurse -Filter *.py | sls x",
    "gci src | % { $_.Name }",
    "git status | % { $_ }",
    "1..3 | % { echo $_ }",
    "if (Test-Path x) { echo y }",
    "for f in a b; do echo $f; done",
    "rg KEY src",
    "if (Test-Path src) { cat README.md }",
    'grep -n "{}" app.py',
    "grep -c 'useState({})' x.tsx",
    "foreach ($line in gc README.md) { $line }",
    "foreach ($f in 'a','b') { $f }",
    "foreach ($f in Get-ChildItem src) { $f }",
    "foreach ($d in gci .. -Directory) { $d }",
    "git commit -m \"$(cat <<'EOF'\nFix the search.\n\nFind the files once, then read them.\nEOF\n)\"",
    "gh pr create --title x --body \"$(cat <<'EOF'\n## Summary\nls output is now sorted by name.\nEOF\n)\"",
    'git commit -m "$(cat <<-EOF\n\tuse (rg x) here\n\tEOF\n)"',
    'echo "done (ls)"; cat README.md',
    'Write-Host "Listing (gci) results:"; gc README.md',
    'gh pr create --body "uses rg (ripgrep) for search"',
    'gh issue comment 1 --body "ran (ls -la) and cat x"',
    'git commit -m "fix (rg x)"',
    "$p='src'; rg KEY $p",
    "$x = rg KEY src",
    "if true; then rg KEY src; fi",
    "! rg KEY src",
    "$p = 'src'; rg KEY $p",
    "$x == rg",
    "$a = 1; rg KEY src",
    "echo hi | sort",
    "gci src | sls x",
    "echo x | sh -c 'cat README.md'",
]


@pytest.fixture
def top_secret(tmp_path):
    root = tmp_path / "proj"
    for folder in ("tests", "src"):
        (root / folder).mkdir(parents=True)
    (root / ".env").write_text("KEY=FAKE\n", encoding="utf-8")
    (root / "README.md").write_text("# x\n", encoding="utf-8")
    return root.resolve()


@pytest.mark.parametrize("cwd", ["tests", "."])
@pytest.mark.parametrize("line", IN_A_GROUP)
def test_a_search_inside_a_group_asks_where_the_folder_holds_a_secret(top_secret, line, cwd):
    assert "secret file" in commands.search_reason(line, top_secret, cwd)


@pytest.mark.parametrize("line", ASK_AT_THE_TOP)
def test_a_search_behind_a_lead_or_a_value_set_reads_its_own_scope(top_secret, line):
    assert "secret file" in commands.search_reason(line, top_secret)
    assert commands.search_reason(line, top_secret, "tests") == ""


@pytest.mark.parametrize("line", NO_SEARCH_IN_A_GROUP)
def test_a_group_that_searches_nothing_asks_nothing_beside_a_secret(top_secret, line):
    assert commands.search_reason(line, top_secret) == ""


@pytest.mark.parametrize("line", IN_A_GROUP + ASK_AT_THE_TOP + NO_SEARCH_IN_A_GROUP)
def test_where_the_folder_holds_no_secret_a_group_asks_nothing(tmp_path, line):
    (tmp_path / "tests").mkdir()
    assert commands.search_reason(line, tmp_path.resolve(), "tests") == ""
    assert commands.search_reason(line, tmp_path.resolve()) == ""


def test_a_line_of_a_thousand_brackets_is_read_in_time():
    # (each at most ~16 KB, in a process of its own: a reading that tried brackets every way
    # would not end; a case's branches are read twice, with their patterns and without)
    lines = ["{" * 1000 + " rg KEY " + "}" * 1000, "(" * 8000, ")" * 8000, "$(" * 1000 + "rg x"]
    lines += ["{ gc $_ " * 1500, "case x in " + "a) rg x;; " * 1600 + "esac"]
    lines += ["{ " + "gci -r | gc; " * 1230 + "}", "xargs -I{} {} " * 1140]
    # (a value set's cast, member and index, tried at a command's start only)
    lines += ["[a]" * 5400, "$x" + ".k" * 8000, "$x" + "[a]" * 5400 + " = rg x", ";[a]" * 4000]
    code = (
        "import json, sys; from app.shell import commands; "
        "print([commands.searches_folder(line) for line in json.load(sys.stdin)])"
    )
    done = subprocess.run(
        [sys.executable, "-c", code],
        input=json.dumps(lines),
        capture_output=True,
        text=True,
        timeout=scaled(30),
        cwd=Path(__file__).resolve().parents[1],
    )
    found = [True, False, False, True, True, True, True, False, False, False, True, False]
    assert done.stdout.strip() == str(found), done.stderr
