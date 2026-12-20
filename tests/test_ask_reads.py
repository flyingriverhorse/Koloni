"""Below Full auto a command that only reads or lists what it names in the project runs
unasked (K-ask-okuma, the user's decision of 25 October): native Codex read each file by a
command, and a one-line patch at Ask opened some five cards (B-49). One that names a secret
file, searches the whole folder, reaches outside the project or may write is still asked.
Written before the code. (0.2.1: one level - what is left here holds at Full auto.)"""

import json

import pytest

from app.shell import commands
from tests.fakes import Script, ScriptedExecutor
from tests.test_agent_commands import cmd
from tests.test_chat_flow import start, text
from tests.test_codex_app_server_scenarios import ACCEPT, DECLINE, DOUBLE, RUN, answers
from tests.test_judge_scenarios import begin, judging  # noqa: F401  (a fixture)
from tests.test_native_agent import native_app  # noqa: F401  (a fixture)
from tests.test_native_agent import start as start_native
from tests.turn_helpers import judge_says

READS = [
    "Get-Content notes.md",
    "Get-Content -LiteralPath 'notes.md' -Raw",
    "gc src/app.py",
    "cat README.md",
    "type README.md",
    "head -n 20 app.py",
    "tail app.py",
    "grep KEY app.py",
    "Select-String -Path README.md -Pattern KEY",
    "ls",
    "ls -la src",
    "dir",
    "Get-ChildItem src",
    "git status",
    "git diff",
    "git log --oneline -5",
    "pwd",
]

ASKED = [
    "Get-Content .env",
    "cat config/.env.local",
    "rg foo",
    "grep -r KEY .",
    "Get-ChildItem -Recurse",
    "ls -R",
    "Get-Content C:\\Users\\x\\notes.md",
    "cat /etc/hosts",
    "cat ~/notes.md",
    "Get-Content ..\\other\\notes.md",
    "cat a.txt > b.txt",
    "Get-Content a.txt | Set-Content b.txt",
    "Set-Content a.txt x",
    "git -C .. status",
    "git diff --output=x.patch",
    "git diff --ext-diff",
    "git diff --no-index C:\\Windows\\win.ini a.txt",
    "git commit -m x",
    "git checkout -- a.py",
    "powershell -Command 'Get-Content a.txt'",
    "more README.md",
    "tail -f app.log",
    "Get-Content app.log -Wait",
    "python x.py",
    "npm test",
    # (found in review, 25 Oct) a program of the folder's own, by its path
    ".\\cat notes.txt",
    "./ls",
    "tools\\git status",
    # ...a PowerShell list past the checks
    "gc a,..\\..\\x",
    "gc a,.git/config",
    "gc a,\\\\host\\share\\x",
    # ...another drive's folder, a provider
    "type D:notes.txt",
    "gc env:PATH",
    "ls env:",
    "dir HKCU:Software",
    "gci -Depth 9",
    "cat x -Wait",
]


@pytest.mark.parametrize("command", READS)
def test_a_harmless_read_only_reads(command):
    assert commands.only_reads(command)


@pytest.mark.parametrize("command", ASKED)
def test_what_names_a_secret_searches_reaches_out_or_writes_does_not(command):
    assert not commands.only_reads(command)


def test_a_secret_in_a_powershell_list_is_named():
    # (Full auto too: it predates K-ask-okuma)
    assert commands.names_secret("gc a,.git/config")
    assert commands.names_secret("Get-Content README.md,config/.env.local")


@pytest.mark.judge
def test_at_full_auto_a_harmless_read_runs_unasked_and_a_secret_read_is_judged_with_its_fact(
    judging, wait_run, project_dir
):
    # (0.2.1: no card - the secret read goes to the judge, told what KOLONİ found; its "risky"
    # refuses it; the harmless read is never asked of)
    risky = text(json.dumps({"verdict": "risky", "why": "It reads a secret."}), i=30, o=10)
    client, _lead, judge, executor = judging(
        [cmd("Get-Content README.md", "k1"), cmd("Get-Content .env", "k2"), text("done")],
        [risky],
        [Script(["hi\n"])],
    )
    _pid, cid, run_id = begin(client, project_dir, "show me the readme")
    snap = wait_run(client, cid, run_id)
    assert [c["status"] for c in snap["commands"]] == ["exited", "refused"]
    assert [c for c, _ in executor.started] == ["Get-Content README.md"]
    (asked,) = judge.calls
    assert 'it names a file named like a secret: [".env"]' in asked[0]["content"]


@pytest.mark.parametrize("command", ["rg foo"])
def test_a_search_where_a_secret_is_goes_to_the_judge(
    make_client, wait_run, project_dir, command, monkeypatch
):
    (project_dir / ".env").write_text("KEY=FAKE\n", encoding="utf-8")
    asked = judge_says(monkeypatch, "refuse")
    executor = ScriptedExecutor([])
    client, _ = make_client([cmd(command), text("done")], executor=executor)
    cid, run_id = start(client, project_dir)
    snap = wait_run(client, cid, run_id)
    assert asked == [command] and snap["commands"][0]["status"] == "refused"
    assert executor.started == []


def test_at_full_auto_native_codexs_read_in_its_powershell_line_runs_unasked(
    native_app, wait_run, project_dir, monkeypatch
):  # noqa: F811
    client, provider, _ = native_app(
        [
            {"run": DOUBLE.format("Get-Content -LiteralPath 'notes.md' -Raw")},
            {"run": DOUBLE.format("Get-Content -LiteralPath '.env' -Raw")},
            {"say": "ok"},
        ]
    )
    asked = judge_says(monkeypatch, "refuse", only=["Get-Content -LiteralPath '.env' -Raw"])
    cid, run_id = start_native(client, project_dir, provider, "full_auto")
    wait_run(client, cid, run_id)
    assert "Get-Content -LiteralPath '.env' -Raw" in asked
    assert answers(native_app) == [(RUN, ACCEPT), (RUN, DECLINE)]
