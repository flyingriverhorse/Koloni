"""scripts/measure_cli_models.py: whether Codex and Claude Code say their models without a turn.
No real CLI here: its dry run and a CLI not installed start nothing; a stand-in CLI (a Python
script) answers its helps, its schema and both protocols, so that what is sent, what is kept and
what is masked are seen end to end."""

import asyncio
import importlib.util
import json
import sys
import textwrap
from pathlib import Path

import pytest

from tests.conftest import scaled

SCRIPT = Path(__file__).parent.parent / "scripts" / "measure_cli_models.py"
_spec = importlib.util.spec_from_file_location("measure_cli_models", SCRIPT)
assert _spec and _spec.loader
measure = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(measure)

# A stand-in for both CLIs: its helps, Codex's schema and app server, Claude Code's `initialize`.
# Started with an empty sign-in folder of the script's (`empty-home-*`), it lists nothing.
FAKE = textwrap.dedent(
    """
    import json, os, sys
    from pathlib import Path
    args = sys.argv[1:]
    def say(message):
        print(json.dumps(message), flush=True)
    def empty(variable):
        return Path(os.environ.get(variable, "x")).name.startswith("empty-home-")
    if "--version" in args:
        print("fake-cli 9.9.9")
    elif args == ["--help"]:
        print("Usage: fake [OPTIONS]\\n\\nCommands:\\n  app-server  Run the app server\\n"
              "  update      Update it\\n  help        Print help\\n\\nOptions:\\n  --model <M>")
    elif args == ["app-server", "--help"]:
        print("Commands:\\n  generate-json-schema  Write its schema\\n  help  Print help")
    elif args[:2] == ["app-server", "generate-json-schema"] and "--help" in args:
        print("Options:\\n  --out <DIR>\\n  --experimental")
    elif args[:2] == ["app-server", "generate-json-schema"]:
        out = Path(args[args.index("--out") + 1])
        out.mkdir(parents=True)
        (out / "ClientRequest.json").write_text(json.dumps({"enum": [
            "initialize", "model/list", "model/set", "account/read", "thread/start"]}))
    elif "--help" in args:
        print("Usage: fake " + args[0])
    elif args and args[-1] == "app-server":
        for line in sys.stdin:
            asked = json.loads(line)
            method, number = asked.get("method"), asked.get("id")
            if method == "initialize":
                say({"id": number, "result": {"userAgent": "fake"}})
            elif method == "model/list" and empty("CODEX_HOME"):
                if os.environ.get("FAKE_SIGNED_OUT") == "ends":
                    sys.exit(0)
                say({"id": number, "error": {"code": -32600, "message": "not signed in"}})
            elif method == "model/list":
                say({"method": "account/updated", "params": {"email": "me@example.com"}})
                say({"id": number, "result": {"data": [{"id": "gpt-x", "displayName": "X",
                     "isDefault": True, "ownerEmail": "me@example.com", "maxTokens": 8192}],
                     "nextCursor": None}})
            elif method == "account/read":
                say({"id": number, "result": {"account": {"email": "me@example.com",
                     "type": "chatgpt"}, "requiresOpenaiAuth": True}})
            elif number is not None:
                say({"id": number, "error": {"code": -32601, "message": "no " + method}})
    elif "-p" in args:
        for line in sys.stdin:
            asked = json.loads(line)
            if asked.get("type") == "control_request":
                models = [] if empty("CLAUDE_CONFIG_DIR") else [{"value": "sonnet"}]
                # (Before its answer: heard however short the wait after it.)
                say({"type": "system", "subtype": "init", "model": "claude-x",
                     "session_id": "s-1"})
                say({"type": "control_response", "response": {"subtype": "success",
                     "request_id": "init", "response": {"hooks_applied": True, "models": models,
                     "account": {"email": "me@example.com", "organization": "Acme Ltd"}}}})
    """
)


@pytest.fixture
def nothing_started(monkeypatch):
    async def refused(*_args, **_kwargs):
        raise AssertionError("a process was started")

    monkeypatch.setattr(asyncio, "create_subprocess_exec", refused)
    monkeypatch.setattr(asyncio, "create_subprocess_shell", refused)


def test_the_dry_run_says_what_it_would_start_and_send_and_starts_nothing(nothing_started, capsys):
    assert measure.main(["--dry-run"], which=lambda name: f"/opt/bin/{name}") == 0
    said = capsys.readouterr().out
    assert (
        "would start: /opt/bin/codex -c mcp_servers.<each of your own Codex MCP servers>"
        ".enabled=false -c skills.config=<each of your own skills off> app-server"
    ) in said
    assert "app-server" in said and "generate-json-schema" not in said.split("would send")[0]
    for request in ("jsonrpc initialize", "jsonrpc model/list {}", "jsonrpc listModels {}"):
        assert request in said
    assert "would start: /opt/bin/claude -p --input-format stream-json" in said
    assert 'control_request {"subtype": "initialize"' in said
    assert "a kind at most 240 s (480 s in all" in said


def test_a_cli_not_installed_is_an_answer_and_nothing_is_started(nothing_started, tmp_path, capsys):
    out = tmp_path / "models.json"
    assert measure.main(["--out", str(out)], which=lambda _name: None) == 0
    reports = json.loads(out.read_text(encoding="utf-8"))
    assert [(one["kind"], one["verdict"]) for one in reports] == [
        ("codex_cli", "lists its models: not installed"),
        ("claude_cli", "lists its models: not installed"),
    ]
    assert measure.main(["--dry-run"], which=lambda _name: None) == 0
    assert capsys.readouterr().out.count("lists its models: not installed") == 4


def test_only_a_greeting_or_a_list_or_read_is_ever_sent():
    for message in (
        {"method": "initialize"},
        {"method": "initialized"},
        {"method": "model/list"},
        {"method": "models/list"},
        {"method": "listModels"},
        {"method": "account/read"},
        {"type": "control_request", "request": {"subtype": "initialize"}},
    ):
        assert measure.checked(message) is message
    for message in (
        {"method": "turn/start"},
        {"method": "thread/start"},
        {"method": "thread/list"},
        {"method": "model/set"},
        {"method": "account/login/start"},
        {"type": "user", "message": {"role": "user", "content": "hi"}},
        {"type": "control_request", "request": {"subtype": "interrupt"}},
        {"type": "control_request", "request": {"subtype": "set_model", "model": "opus"}},
    ):
        with pytest.raises(ValueError, match="not sent"):
            measure.checked(message)


def test_emails_tokens_ids_and_the_home_folder_are_masked():
    home = str(Path.home())
    told = measure.masked(
        {
            "email": "me@example.com",
            "accountId": "acc_123",
            "organization": {"name": "Acme Ltd"},
            "org_uuid": "x",
            "user_id": 42,
            "apiKey": "abc",
            "maxTokens": 8192,
            "hasToken": True,
            "line": f"me@example.com in org-AbCdEf123456 at {home}{'/' if '/' in home else chr(92)}x"
            " with sk-ant-abcdefghijklmnop and 123e4567-e89b-12d3-a456-426614174000",
            "models": [{"id": "gpt-x", "displayName": "X"}],
        }
    )
    assert told == {
        "email": "***",
        "accountId": "***",
        "organization": "***",
        "org_uuid": "***",
        "user_id": "***",
        "apiKey": "***",
        "maxTokens": 8192,
        "hasToken": True,
        "line": "<email> in <id> at ~" + ("/" if "/" in home else "\\") + "x with *** and <id>",
        "models": [{"id": "gpt-x", "displayName": "X"}],
    }


def stand_in(tmp_path, monkeypatch) -> list[str]:
    """The stand-in CLI's launcher; a home of the test's, empty (KOLONİ's Codex start reads its
    config and skills), and waits of this runner's."""
    fake = tmp_path / "fake_cli.py"
    fake.write_text(FAKE, encoding="utf-8")
    for variable in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(variable, str(tmp_path / "home"))
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "codex-home"))
    monkeypatch.setattr(measure, "GRACE", 0.2)  # (the stand-in says its init before its answer)
    monkeypatch.setattr(measure, "HELP_SECONDS", scaled(15))
    return [sys.executable, str(fake)]


def waits() -> list[str]:
    return ["--timeout", str(scaled(30)), "--budget", str(scaled(240))]


def test_a_stand_in_cli_is_asked_its_models_and_its_answer_is_kept_masked(
    tmp_path, monkeypatch, capsys
):
    launcher = stand_in(tmp_path, monkeypatch)
    out = tmp_path / "models.json"
    assert measure.main(["--out", str(out), *waits()], launcher=launcher) == 0
    written = out.read_text(encoding="utf-8")
    assert "me@example.com" not in written and "Acme" not in written
    codex, claude = json.loads(written)

    assert codex["verdict"] == "lists its models: yes (1 models via model/list: gpt-x)", codex
    assert codex["version"] == "fake-cli 9.9.9"
    assert codex["started"][-1] == "app-server"
    assert codex["asked"] == ["model/list", "models/list", "listModels", "account/read"]
    by_request = {one["request"]: one for one in codex["attempts"]}
    assert by_request["update"] == {"request": "update", "skipped": "it installs or updates"}
    schema = next(one for one in codex["attempts"] if "model_methods" in one)
    assert schema["named_by_help"] is True
    assert schema["model_methods"] == ["model/list", "model/set"]
    assert schema["not_sent"] == ["model/set"]
    (entry,) = by_request["model/list"]["models"]
    assert entry == {
        "id": "gpt-x",
        "displayName": "X",
        "isDefault": True,
        "ownerEmail": "***",
        "maxTokens": 8192,
    }
    assert by_request["listModels"]["error"]["code"] == -32601
    assert by_request["account/read"]["keys"] == {
        "account": ["email", "type"],
        "requiresOpenaiAuth": True,
    }
    assert codex["needed_sign_in"] == (
        'yes: with an empty sign-in folder it refused: {"code": -32600, "message": "not signed in"}'
    )
    assert [one["request"] for one in codex["signed_out"]["attempts"]] == [
        "initialize",
        "model/list",
        "account/read",
    ]

    assert claude["verdict"] == (
        "lists its models: yes (1 models via control_request initialize: sonnet)"
    ), claude
    assert "--input-format" in claude["started"]
    (heard,) = next(one for one in claude["attempts"] if "heard" in one)["heard"]
    assert heard == {
        "name": "system/init",
        "keys": ["model", "session_id", "subtype", "type"],
        "model": "claude-x",
    }
    initialize = next(one for one in claude["attempts"] if "models" in one)
    assert initialize["keys"]["account"] == ["email", "organization"]
    assert (
        claude["needed_sign_in"] == "yes: with an empty sign-in folder it answered with no models"
    )
    said = capsys.readouterr().out
    assert "lists its models: yes (1 models via model/list: gpt-x)" in said
    assert "me@example.com" not in said


def test_a_sign_in_check_the_cli_does_not_answer_is_not_determined(tmp_path, monkeypatch):
    launcher = stand_in(tmp_path, monkeypatch)
    monkeypatch.setenv("FAKE_SIGNED_OUT", "ends")  # (it exits at model/list, signed out)
    out = tmp_path / "models.json"
    assert (
        measure.main(["--kind", "codex_cli", "--out", str(out), *waits()], launcher=launcher) == 0
    )
    (codex,) = json.loads(out.read_text(encoding="utf-8"))
    assert codex["verdict"].startswith("lists its models: yes (1 models"), codex
    assert codex["needed_sign_in"].startswith("not determined: with an empty sign-in folder"), codex
    assert "it ended first" in codex["needed_sign_in"]
