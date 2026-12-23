"""Codex asked with no tools of KOLONİ's, reaching for a tool of its own (11 Dec 2026, gpt-6-luna,
a probe of 20 asks: 4 stopped - `list_mcp_resources` 3, `list_mcp_resource_templates` 1 - each
listing asking KOLONİ's own tool server `resources/list` or `resources/templates/list`, refused
then). KOLONİ's server answers the two listings empty (it gives a session no MCP resources), and
such a listing over KOLONİ's server alone no longer ends the session (`codex_listing.let_through`);
every other tool of its own still does. Through the stand-in app-server (no real model)."""

import asyncio
import json
import logging
import sys
from pathlib import Path

import pytest

from app.llm import codex_listing
from app.llm.codex_listing import AT_MOST, kolonis_alone
from app.llm.model_client import OwnStop
from app.llm.model_native import CodexSessionClient
from app.llm.model_session import ToolServer, _UnknownMethod
from app.llm.providers import ask_once
from tests.test_agy_agent import read_record

FAKE = [sys.executable, str(Path(__file__).with_name("fake_codex_app_server.py"))]
ANSWER = "It is so."
# The listing on a server of the stand-in's own naming: not Codex's own item ("codex"), so stopped.
LISTING = {"mcp": {"server": "theirs", "tool": "list_mcp_resources"}}
ASKED = [{"role": "user", "content": "Hi?"}]


def codex(tmp_path: Path, script: list[dict], kind=CodexSessionClient):
    """Codex as a session (`kind`), the stand-in app-server following `script`; the file it
    records in."""
    record, plan, home = tmp_path / "record.json", tmp_path / "plan.json", tmp_path / "codex"
    home.mkdir(exist_ok=True)
    plan.write_text(json.dumps({"record": str(record), "script": script}), encoding="utf-8")
    env = {"FAKE_CLI_PLAN": str(plan), "CODEX_HOME": str(home)}
    return kind(launcher=FAKE, timeout=30, env=env), record


def recorded(record: Path) -> dict:
    return read_record(record)


def test_kolonis_server_answers_the_two_listings_empty_and_refuses_the_rest():
    server = ToolServer([], None)  # type: ignore[arg-type]  # (no tool is called)
    assert asyncio.run(server._handle("resources/list", {})) == {"resources": []}
    assert asyncio.run(server._handle("resources/templates/list", {})) == {"resourceTemplates": []}
    for method in ("resources/read", "prompts/list", ["resources/list"], None):
        with pytest.raises(_UnknownMethod):
            asyncio.run(server._handle(method, {}))


@pytest.mark.parametrize(
    "tool, method, listed",
    [
        ("list_mcp_resources", "resources", {"resources": []}),
        ("list_mcp_resource_templates", "templates", {"resourceTemplates": []}),
    ],
)
def test_its_listing_over_kolonis_server_alone_goes_on_to_the_answer(
    tmp_path, caplog, tool, method, listed
):
    caplog.set_level(logging.INFO, "app.llm.codex_listing")
    client, record = codex(tmp_path, [{"own_mcp": tool}, {"say": ANSWER}])
    said, _result = asyncio.run(ask_once(client, "gpt-6-luna", ASKED))
    assert said == ANSWER
    (answer,) = recorded(record)["listed"]
    assert answer["result"] == listed, answer
    assert f"its own {tool} let through" in caplog.text  # (on record: the log, the raw stream)


def test_as_many_listings_as_a_session_may_go_on(tmp_path):
    script = [{"own_mcp": "list_mcp_resources", "arguments": {"server": "koloni"}}] * AT_MOST
    client, record = codex(tmp_path, [*script, {"say": ANSWER}])
    assert asyncio.run(ask_once(client, "gpt-6-luna", ASKED))[0] == ANSWER
    assert len(recorded(record)["listed"]) == AT_MOST


@pytest.mark.parametrize(
    "script, said",
    [
        ([{"own_mcp": "read_mcp_resource"}], r"used a tool of its own \(read_mcp_resource\)"),
        ([LISTING], r"used a tool of its own \(list_mcp_resources\)"),
        (
            [{"own_mcp": "list_mcp_resources", "arguments": {"server": "theirs"}}],
            r"used a tool of its own \(list_mcp_resources\)",
        ),
        ([{"own_mcp": "list_mcp_resources_v2"}], r"used a tool of its own"),
        ([{"run": "dir"}], "its shell was switched off"),
        ([{"web": "kolonı"}], r"began a tool of its own \(webSearch\)"),
        # (arguments other than none or KOLONİ's server: a page, more, not a table)
        ([{"own_mcp": "list_mcp_resources", "arguments": {"cursor": "1"}}], "list_mcp_resources"),
        (
            [{"own_mcp": "list_mcp_resources", "arguments": {"server": "koloni", "uri": "x"}}],
            "list_mcp_resources",
        ),
        ([{"own_mcp": "list_mcp_resources", "arguments": []}], "list_mcp_resources"),
        # (a tool that is no name: stopped as ever, no error of another kind)
        ([{"mcp": {"server": "codex", "tool": ["list_mcp_resources"]}}], "used a tool of its own"),
        # (a listing, then reading a resource: the read stops it)
        (
            [{"own_mcp": "list_mcp_resources"}, {"own_mcp": "read_mcp_resource"}],
            r"used a tool of its own \(read_mcp_resource\)",
        ),
        # (one listing past `AT_MOST`)
        ([{"own_mcp": "list_mcp_resources"}] * (AT_MOST + 1), "list_mcp_resources"),
    ],
)
def test_every_other_tool_of_its_own_still_ends_the_ask(tmp_path, script, said):
    client, _record = codex(tmp_path, [*script, {"say": ANSWER}])
    with pytest.raises(OwnStop, match=said):
        asyncio.run(ask_once(client, "gpt-6-luna", ASKED))


class Another(CodexSessionClient):
    """A session whose line leaves another MCP server on beside KOLONİ's."""

    def _native_arguments(self, root, bridge_config, withheld=(), linked=(), also=()):
        line = super()._native_arguments(root, bridge_config, withheld, linked, also)
        return [*line[:-1], "-c", "mcp_servers.extra.command='extra'", line[-1]]


def late(text: bytes | None):
    """A session whose user's Codex config becomes `text` (None: a folder) once its line is built:
    what the listing's check reads again."""

    class Late(CodexSessionClient):
        def _native_arguments(self, root, bridge_config, withheld=(), linked=(), also=()):
            line = super()._native_arguments(root, bridge_config, withheld, linked, also)
            config = Path(self._env["CODEX_HOME"]) / "config.toml"
            if text is None:
                config.mkdir()
            else:
                config.write_bytes(text)
            return line

    return Late


@pytest.mark.parametrize(
    "kind",
    [
        Another,
        late(b'[mcp_servers.late]\ncommand = "late"\n'),  # (a server added: not on its line)
        late(b'profile = "p"\n[profiles.p.mcp_servers.x]\ncommand = "x"\n'),
        late(b'mcp_servers = "x"\n'),
        late(b'[mcp_servers."a b"]\ncommand = "x"\n'),
        late(b"[mcp_servers\nnot toml"),
        late(b"\xff\xfe\x00x"),
        late(None),
    ],
)
def test_a_listing_where_another_mcp_server_may_be_on_ends_the_ask(tmp_path, kind):
    client, _record = codex(tmp_path, [{"own_mcp": "list_mcp_resources"}, {"say": ANSWER}], kind)
    with pytest.raises(OwnStop, match=r"used a tool of its own \(list_mcp_resources\)"):
        asyncio.run(ask_once(client, "gpt-6-luna", ASKED))


def test_a_check_that_fails_lets_no_listing_through(tmp_path, monkeypatch):
    def deep(_client):
        raise RecursionError("maximum recursion depth exceeded")  # (a config nested too deep)

    monkeypatch.setattr(codex_listing, "theirs", deep)
    client, _record = codex(tmp_path, [{"own_mcp": "list_mcp_resources"}, {"say": ANSWER}])
    with pytest.raises(OwnStop, match=r"used a tool of its own \(list_mcp_resources\)"):
        asyncio.run(ask_once(client, "gpt-6-luna", ASKED))


def test_a_server_of_the_users_switched_off_on_its_line_leaves_kolonis_alone(tmp_path):
    client, _record = codex(tmp_path, [{"own_mcp": "list_mcp_resources"}, {"say": ANSWER}])
    (tmp_path / "codex" / "config.toml").write_text(
        '[mcp_servers.theirs]\ncommand = "theirs"\n', encoding="utf-8"
    )
    assert asyncio.run(ask_once(client, "gpt-6-luna", ASKED))[0] == ANSWER


def test_only_kolonis_server_left_on_by_a_line():
    off = ["-c", "mcp_servers.theirs.enabled=false"]
    kolonis = ["-c", "mcp_servers.koloni.enabled=true", "-c", "mcp_servers.koloni.command='py'"]
    assert kolonis_alone([*off, *kolonis], ["theirs", "koloni"])
    assert not kolonis_alone(kolonis, ["theirs"])  # (one of the user's not switched off)
    assert not kolonis_alone([*kolonis, *off, "-c", "mcp_servers.theirs.url='x'"], ["theirs"])
    assert not kolonis_alone([*kolonis, "-c", "mcp_servers={x={command='x'}}"], [])
    assert not kolonis_alone([*kolonis, "-c", 'mcp_servers."a.b".enabled=true'], [])
    assert not kolonis_alone([*kolonis, "-c", "profiles.p.mcp_servers.x.command='x'"], [])
    assert not kolonis_alone([*kolonis, "-c", " mcp_servers.x.command='x'"], [])
    assert not kolonis_alone([*kolonis, *off], None)  # (its config not understood)
    assert not kolonis_alone([], []) and not kolonis_alone(off, ["theirs"])  # (KOLONİ's not on)
