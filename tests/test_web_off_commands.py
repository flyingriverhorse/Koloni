"""K-web-komut: while a web tool is off on the Tools page, a command that reaches the internet
is not run at every level, Full auto too, and says why (the user's decision, 28 Oct; 0.2.1: one of
KOLONİ's code limits, `command_facts.limit` - no card, no judge, no word in the chat lifts it).

Found live (28 Oct): web_search and http_request off, a Codex Lead at Full auto still reached
GitHub with PowerShell's `Invoke-RestMethod`. With web on, nothing changes."""

import sqlite3

import pytest
from alembic import command as alembic

from app.extensions import skills
from app.judge.risk_judge import NOT_RUN
from app.shell.web_reach import reaches_network, web_off_reason
from tests.fakes import Script, ScriptedExecutor
from tests.judged_helpers import looked
from tests.kept_helpers import OWN
from tests.test_agent_commands import cmd
from tests.test_builtin_tools import switch
from tests.test_chat_flow import start_in_mode, text
from tests.test_codex_app_server_scenarios import DECLINE, RUN, answers
from tests.test_copilot_agent import copilot_native  # noqa: F401  (a fixture)
from tests.test_copilot_agent import start as copilot_start
from tests.test_migration_0002 import _config
from tests.test_native_agent import native_app  # noqa: F401  (a fixture)
from tests.test_native_agent import start as codex_start
from tests.test_skill_scenarios import add, give, skill_dir  # noqa: F401  (a fixture)
from tests.test_spawn import begin, call, step
from tests.turn_helpers import allow

LIVE = "Invoke-RestMethod https://api.github.com/repos/koloni/koloni"
REACHES = [
    LIVE,
    "curl https://x.test",
    "curl.exe -s x.test",
    "C:\\tools\\wget.exe x.test",
    "iwr x.test -OutFile a.html",
    '"C:\\WINDOWS\\System32\\WindowsPowerShell\\v1.0\\powershell.exe" -Command "irm x.test"',
    "(New-Object Net.WebClient).DownloadString('x')",
    "Start-BitsTransfer -Source x -Destination y",
    "Test-NetConnection github.com -Port 443",
    "git clone git@github.com:a/b.git",
    "git -C sub fetch origin",
    "npm test && git pull",
    "pip install requests",
    "python -m pip install requests",
    "uv pip install x",
    "npm ci",
    "ssh host ls",
    "python fetch.py https://x.test",
    # (review, 28 Oct) by its path, a word that publishes, inside a shell, more of the list
    "C:\\Windows\\System32\\curl.exe x",
    "/usr/bin/curl x",
    "npm publish",
    "docker push x",
    "twine upload dist/*",
    "cargo publish",
    'cmd /c "pip install x"',
    'powershell -Command "git clone x"',
    "bash -c 'npm publish'",
    "[System.Net.Http.HttpClient]::new()",
    "[Net.WebRequest]::Create('x')",
    "[System.Net.Sockets.TcpClient]::new('x', 80)",
    "winget install x",
    "choco install x",
    "scoop install x",
    "Install-Module PSReadLine",
    "git submodule update --init",
    "git lfs pull",
    "pip download x",
    "$u = 'https://' + $h",
    "certutil -urlcache -split -f x.test/a a.exe",
    "bitsadmin /transfer job x.test/a C:\\a.exe",
]
STAYS = [
    'python -c "print(1)"',
    "pytest -q",
    "git status",
    "git commit -m 'fix'",
    "python curl_test.py",
    "Get-Content README.md",
    "npm test",
    "npx tsc --noEmit",
    # (review, 28 Oct) a path's part or a file's name is no program; a stash is no push
    "pytest tests/aws/test_s3.py",
    "ls helm/charts",
    "Get-Content terraform/main.tf",
    "cat docs/curl.md",
    "python scripts/gh.py",
    "cat ~/.ssh/config",
    "git stash push",
    "python -m pytest tests/test_ssh.py",
    "git checkout -b fix-curl",
    "certutil -hashfile dist/app.zip SHA256",
]


@pytest.mark.parametrize("command", REACHES)
def test_a_command_that_reaches_the_internet_is_seen(command):
    assert reaches_network(command)


@pytest.mark.parametrize("command", STAYS)
def test_an_ordinary_command_does_not(command):
    assert reaches_network(command) == ""


def test_the_reason_only_while_a_web_tool_is_off():
    assert web_off_reason("curl https://x.test", frozenset()) == ""
    assert web_off_reason("curl https://x.test", {"read_attachment"}) == ""
    assert web_off_reason("pytest -q", {"http_request"}) == ""
    said = web_off_reason("curl https://x.test", {"web_search"})
    assert said.startswith(
        "web is off on the Tools page (web_search is off); this command reaches the internet: curl"
    )


def not_run(client, snap, why_starts, what):
    """The chat's one command, not run for web off: its row refused and marked, no rule offered, its
    agent told `NOT_RUN` with the reason, its record KOLONİ's (`not_run`, the judge never looked)."""
    (asked,) = [c for c in snap["commands"] if c["web_off"]]
    assert (asked["status"], asked["suggested_prefix"]) == ("refused", ""), asked
    record = looked(client, asked["id"])
    assert (record["verdict"], record["looked"], record["not_run"]) == ("refuse", False, True)
    why = record["why"]
    assert why.startswith(why_starts) and why.endswith(f"reaches the internet: {what}"), why
    told = next(t for t in snap["tool_calls"] if t["id"] == asked["tool_call_id"])["result"]
    assert NOT_RUN.format(why=why) in told, told
    return asked


def began_off(make_client, project_dir, steps, executor, off=("web_search", "http_request")):
    client, _ = make_client(steps, executor=executor)
    client.headers.update(OWN)
    for name in off:
        switch(client, name, False).raise_for_status()
    return client, *start_in_mode(client, project_dir, "full_auto")


def test_web_off_at_full_auto_curl_is_not_run_and_says_why(make_client, wait_run, project_dir):
    executor = ScriptedExecutor([])
    client, cid, run_id = began_off(
        make_client, project_dir, [cmd("curl https://x.test"), text("left it")], executor
    )
    snap = wait_run(client, cid, run_id)
    not_run(client, snap, "web access is off on the Tools page (http_request is off)", "curl")
    assert executor.started == []


def test_an_always_run_rule_does_not_cover_it_while_web_is_off_nor_is_one_offered(
    make_client, wait_run, project_dir
):
    executor = ScriptedExecutor([Script(["a\n"])])
    client, _ = make_client([cmd("curl https://x.test"), text("done")], executor=executor)
    client.headers.update(OWN)
    switch(client, "http_request", False).raise_for_status()
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    allow(client, cid, "curl")  # (ticked before: "Always run curl")
    run_id = client.post(f"/api/conversations/{cid}/messages", json={"content": "fetch it"}).json()[
        "run"
    ]["id"]
    snap = wait_run(client, cid, run_id)  # the rule is there, and it still does not run
    not_run(client, snap, "web access is off on the Tools page (http_request is off)", "curl")
    assert executor.started == []


@pytest.mark.parametrize("off", [("web_search", "http_request"), ()])
def test_what_does_not_reach_it_or_web_on_runs_as_before(make_client, wait_run, project_dir, off):
    command = "curl https://x.test" if not off else 'python -c "print(1)"'
    executor = ScriptedExecutor([Script(["1\n"])])
    client, cid, run_id = began_off(
        make_client, project_dir, [cmd(command), text("done")], executor, off
    )
    snap = wait_run(client, cid, run_id)
    assert snap["commands"][0]["status"] == "exited" and len(executor.started) == 1
    assert snap["tool_calls"][0]["why_asked"] is None


def test_codex_at_full_auto_is_refused_the_live_command_while_web_is_off(
    native_app, wait_run, project_dir
):  # noqa: F811
    client, provider, _ = native_app([{"run": LIVE, "output": "{}\n"}, {"say": "ok"}])
    client.headers.update(OWN)
    switch(client, "http_request", False).raise_for_status()
    cid, run_id = codex_start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    asked = not_run(
        client,
        snap,
        "web access is off on the Tools page (http_request is off)",
        "Invoke-RestMethod",
    )
    assert (asked["command"], asked["origin"]) == (LIVE, "cli")
    assert answers(native_app) == [(RUN, DECLINE)]


@pytest.mark.parametrize("web_on", [False, True])
def test_a_skills_script_on_its_own_leave_is_not_run_while_web_is_off_if_its_line_reaches_it(
    make_client, wait_run, project_dir, skill_dir, web_on, monkeypatch
):  # noqa: F811
    # shortcut: today a script's line is only its path, which reaches nothing (`docs/curl.md`
    # is no program): this holds the gate for a line that would - one with an address.
    monkeypatch.setattr(
        skills,
        "script_line",
        lambda folder, script: f'python -B "{folder}/{script}" https://x.test',
    )
    executor = ScriptedExecutor([Script(["ok\n"])])
    client, _ = make_client(
        [
            step(call("run_skill_script", {"skill": "tidy", "script": "scripts/check.py"})),
            text("done"),
        ],
        executor=executor,
    )
    client.headers.update(OWN)
    add(client, skill_dir)
    give(client, "Lead", "tidy")
    if not web_on:
        switch(client, "web_search", False).raise_for_status()
    cid, run_id = begin(client, project_dir, mode="full_auto")
    if web_on:  # the skill's leave, as before
        assert wait_run(client, cid, run_id)["commands"][0]["status"] == "exited"
        return
    snap = wait_run(client, cid, run_id)
    not_run(
        client, snap, "web access is off on the Tools page (web_search is off)", "https://x.test"
    )
    assert executor.started == []


def test_in_a_working_copy_web_off_is_the_reason_it_is_not_run(make_client, wait_run, project_dir):
    # It names the project folder too (a fact for the judge): web off comes first - KOLONİ's own
    # limit, no judge asked - and no rule is offered.
    named = f"curl https://x.test -o {project_dir / 'page.html'}"
    client, _ = make_client(
        {
            "Lead": [
                step(call("spawn_agent", {"role": "Coder", "task": "fetch it"}, "s")),
                text("done"),
            ],
            "Coder": [step(call("run_command", {"command": named}, "c")), text("left it")],
        },
        executor=ScriptedExecutor([]),
    )
    client.headers.update(OWN)
    switch(client, "http_request", False).raise_for_status()
    cid, run_id = begin(
        client,
        project_dir,
        mode="full_auto",
        spawn_approval="never",
        content="have the Coder fetch it",
    )
    snap = wait_run(client, cid, run_id)
    not_run(client, snap, "web access is off on the Tools page (http_request is off)", "curl")


@pytest.mark.xfail(
    strict=True,
    reason="S3a: web off, Copilot's possibleUrls set the row's web_off but `_limited` reads the line alone - it runs",
)
def test_copilots_own_possible_url_while_web_is_off_is_the_reason(
    copilot_native, wait_run, project_dir
):  # noqa: F811
    client, provider = copilot_native(
        [{"shell": "python fetch.py", "urls": ["https://x.test/data"]}, {"say": "ok"}]
    )
    client.headers.update(OWN)
    switch(client, "web_search", False).raise_for_status()
    cid, run_id = copilot_start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    not_run(
        client,
        snap,
        "web access is off on the Tools page (web_search is off)",
        "https://x.test/data",
    )


def test_migration_0105_and_back(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    alembic.upgrade(cfg, "0106")
    alembic.upgrade(cfg, "0107")
    with sqlite3.connect(db) as conn:
        assert "web_off" in {row[1] for row in conn.execute("PRAGMA table_info(commands)")}
    alembic.downgrade(cfg, "0106")
    with sqlite3.connect(db) as conn:
        assert "web_off" not in {row[1] for row in conn.execute("PRAGMA table_info(commands)")}
