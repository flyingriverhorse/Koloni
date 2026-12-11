"""Codex asked with no tools of KOLONİ's, reaching for a tool of its own (11 Dec 2026, gpt-6-luna,
scripts/probe_codex_own_tool.py: 4 of 20 guide asks stopped - `list_mcp_resources` 3,
`list_mcp_resource_templates` 1 - each listing asking KOLONİ's own tool server `resources/list` or
`resources/templates/list`, refused then). KOLONİ's server answers the two listings empty (it gives a
session no MCP resources), and such a listing over KOLONİ's server alone no longer ends the session
(`codex_listing.let_through`); every other tool of its own still does. Through the stand-in
app-server, and the probe's counting (no real model)."""

import asyncio
import importlib.util
import json
import logging
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.llm import codex_listing
from app.llm.codex_listing import AT_MOST, kolonis_alone
from app.llm.model_client import OwnStop
from app.llm.model_native import CodexSessionClient
from app.llm.model_session import ToolServer, _UnknownMethod
from app.llm.providers import ask_once
from app.memory import knowledge
from tests.test_knowledge_measure import LEARNED, PRICE, _known
from tests.test_knowledge_page import _pages

FAKE = [sys.executable, str(Path(__file__).with_name("fake_codex_app_server.py"))]
STOP = "Codex used a tool of its own (list_mcp_resources); the session was stopped"
ANSWER = "SOURCE: none\nKNOWN: no"
# The listing on a server of the stand-in's own naming: not Codex's own item ("codex"), so stopped.
LISTING = {"mcp": {"server": "theirs", "tool": "list_mcp_resources"}}
ASKED = [{"role": "user", "content": "Hi?"}]


@pytest.fixture(scope="module")
def probe():
    script = Path(__file__).parent.parent / "scripts" / "probe_codex_own_tool.py"
    spec = importlib.util.spec_from_file_location("probe_codex_own_tool", script)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def codex(tmp_path: Path, script: list[dict], kind=CodexSessionClient):
    """Codex as a session (`kind`), the stand-in app-server following `script`; the file it
    records in."""
    record, plan, home = tmp_path / "record.json", tmp_path / "plan.json", tmp_path / "codex"
    home.mkdir(exist_ok=True)
    plan.write_text(json.dumps({"record": str(record), "script": script}), encoding="utf-8")
    env = {"FAKE_CLI_PLAN": str(plan), "CODEX_HOME": str(home)}
    return kind(launcher=FAKE, timeout=30, env=env), record


def recorded(record: Path) -> dict:
    return json.loads(record.read_text(encoding="utf-8"))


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


def test_a_stop_on_one_title_loses_the_guides_whole_measure_not_that_title(project_dir):
    # (What a stop of any other kind still does: `knowledge_page._measured` logs it, and the page
    # says "Not measured yet".)
    _pages(
        project_dir, {"0001.md": "The registry keeps models.\nModels have versions."}, ["0001.md"]
    )
    asked = []

    async def ask(messages):
        asked.append(messages)
        if len(asked) == 2:
            raise OwnStop(STOP)
        return "Versions.\nSOURCE: pages/0001.md:5\nKNOWN: yes", SimpleNamespace(
            input_tokens=1, output_tokens=1
        )

    record = {**LEARNED, "cost": {"amount": 0.1, "currency": "USD"}}
    with pytest.raises(OwnStop):
        asyncio.run(knowledge.measure(str(project_dir), _known(), record, ask, PRICE, 1))
    kept = project_dir / ".koloni" / "knowledge" / "pay" / "learned.json"
    assert "unknown" not in json.loads(kept.read_text(encoding="utf-8"))


class Session:
    """A session client that ends each run as `ends` says, in turn: a stop's words, an error, or
    what it answers."""

    session = True

    def __init__(self, ends: list):
        self.ends, self.tools = list(ends), []

    async def run_session(self, model_id, messages, tools, call_tool, on_text, *_more):
        self.tools.append(tools)
        end = self.ends.pop(0)
        if isinstance(end, Exception):
            raise end
        await on_text(end)


def test_the_probe_counts_answers_stops_by_tool_and_other_errors(probe, tmp_path, capsys):
    out = tmp_path / "p.json"
    right = "It is so.\nSOURCE: pages/0001.md:5\nKNOWN: yes"  # (the first cases want yes)
    client = Session(
        [
            OwnStop(STOP),
            right,
            "No idea.",
            OwnStop("Codex began a tool of its own (dynamicToolCall); the session was stopped"),
            OwnStop("Codex asked 3 times for what KOLONİ declines"),
            RuntimeError("no server"),
        ]
    )
    argv = ["--model", "gpt-6-luna", "--runs", "6", "--out", str(out)]
    assert probe.main(argv, override=client) == 0
    summary = json.loads(out.read_text("utf-8"))["summary"]
    assert {key: summary[key] for key in ("runs", "answered", "right", "stopped", "errors")} == {
        "runs": 6,
        "answered": 2,
        "right": 1,
        "stopped": 2,
        "errors": 2,
    }
    assert summary["by_tool"] == {"list_mcp_resources": 1, "dynamicToolCall": 1}
    assert client.tools == [[]] * 6  # (asked as the product asks: no tools, nothing tried again)
    assert "stopped on a tool of its own 2" in capsys.readouterr().out


def test_the_probe_keeps_a_stopped_runs_own_tool_item_through_the_real_stop(probe, tmp_path):
    client, _record = codex(tmp_path, [LISTING, {"say": ANSWER}])
    out = tmp_path / "p.json"
    assert probe.main(["--model", "m", "--runs", "1", "--out", str(out)], override=client) == 0
    report = json.loads(out.read_text("utf-8"))
    assert report["summary"]["by_tool"] == {"list_mcp_resources": 1}
    (row,) = report["runs"]
    began = [one for one in row["seen"] if one["method"] == "item/started"]
    assert began[0]["params"]["item"]["tool"] == "list_mcp_resources"
    assert "unserved" not in row  # (the stand-in asks KOLONİ's server nothing for it)


def test_the_probes_two_arms_as_the_product_now_asks_and_as_before(probe, tmp_path, capsys):
    out = tmp_path / "p.json"
    script = [{"own_mcp": "list_mcp_resources"}, {"say": ANSWER}]
    now, _record = codex(tmp_path, script)
    assert probe.main(["--model", "m", "--runs", "1", "--out", str(out)], override=now) == 0
    summary = json.loads(out.read_text("utf-8"))["summary"]
    assert (summary["answered"], summary["stopped"], summary["listed"]) == (1, 0, 1)
    assert summary["unserved"] == {}
    before, _record = codex(tmp_path, script)
    argv = ["--model", "m", "--runs", "1", "--as-before", "--out", str(out)]
    assert probe.main(argv, override=before) == 0
    summary = json.loads(out.read_text("utf-8"))["summary"]
    assert (summary["answered"], summary["stopped"]) == (0, 1)
    assert summary["unserved"] == {"resources/list": 1}
    said = capsys.readouterr().out
    assert "as the product asks (no tools)" in said and "as before 0.1.14's fix" in said
    # (and the product is as it was after the arm: its listing goes on again)
    again, _record = codex(tmp_path, script)
    assert asyncio.run(ask_once(again, "m", ASKED))[0] == ANSWER


def test_evidence_keeps_its_own_tools_items_and_its_requests_alone(probe):
    item = {"type": "mcpToolCall", "server": "theirs", "tool": "list_mcp_resources"}
    lines = [
        json.dumps({"method": "item/started", "params": {"item": item}}),
        json.dumps({"method": "item/completed", "params": {"item": {"type": "agentMessage"}}}),
        json.dumps({"method": "item/started", "params": {"item": {**item, "server": "koloni"}}}),
        json.dumps({"id": 7, "method": "mcpServer/elicitation/request", "params": {}}),
        json.dumps({"method": "turn/completed", "params": {}}),
        "not json",
        "[1]",
    ]
    kept = probe.evidence(lines)
    assert [one["method"] for one in kept] == ["item/started", "mcpServer/elicitation/request"]
    assert kept[0]["params"]["item"]["server"] == "theirs"


def test_a_dry_run_builds_no_client_and_a_bad_line_is_refused(probe, capsys):
    assert probe.main(["--dry-run", "--runs", "2"]) == 0
    said = capsys.readouterr().out
    assert said.count("What do your documents say about") == 2 and "2 model requests" in said
    for argv in ([], ["--model", "m", "--runs", "0"]):
        with pytest.raises(SystemExit):
            probe.main(argv)
