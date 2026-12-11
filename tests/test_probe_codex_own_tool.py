"""Codex asked with no tools of KOLONİ's, reaching for a tool of its own (11 Dec 2026, gpt-6-luna:
`list_mcp_resources` in 3 of 20 guide asks). What a stop does today, through the session's own
rule with the stand-in app-server, and scripts/probe_codex_own_tool.py's counting (no real model).

What KOLONİ can say to a request of Codex's app-server is yes or no (`DECLINED`, `_decide`), never
a tool's result: it cannot answer the listing itself there. The stop comes from its item, ended and
not declined (`CodexSessionClient.run_session`).
shortcut: whether the real listing is asked about first (a request KOLONİ would decline) is not
measured - the stand-in asks only for a step with "elicit"; the probe's `--out` shows it (`seen`)."""

import asyncio
import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.llm.model_client import OwnStop
from app.llm.model_native import CodexSessionClient
from app.llm.providers import ask_once
from app.memory import knowledge
from tests.test_knowledge_measure import LEARNED, PRICE, _known
from tests.test_knowledge_page import _pages

FAKE = [sys.executable, str(Path(__file__).with_name("fake_codex_app_server.py"))]
STOP = "Codex used a tool of its own (list_mcp_resources); the session was stopped"
# shortcut: the listing as the stand-in's `mcp` step sends it, on a server named as the stand-in
# names one ("theirs"); which server and arguments the real item carries is in no fixture - the
# probe's `--out` keeps it (`seen`): write it here once it has been run.
LISTING = {"mcp": {"server": "theirs", "tool": "list_mcp_resources"}}


@pytest.fixture(scope="module")
def probe():
    script = Path(__file__).parent.parent / "scripts" / "probe_codex_own_tool.py"
    spec = importlib.util.spec_from_file_location("probe_codex_own_tool", script)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def codex(tmp_path: Path, script: list[dict]) -> tuple[CodexSessionClient, Path]:
    """Codex as a session, the stand-in app-server following `script`; the file it records in."""
    record, plan, home = tmp_path / "record.json", tmp_path / "plan.json", tmp_path / "codex"
    home.mkdir(exist_ok=True)
    plan.write_text(json.dumps({"record": str(record), "script": script}), encoding="utf-8")
    env = {"FAKE_CLI_PLAN": str(plan), "CODEX_HOME": str(home)}
    return CodexSessionClient(launcher=FAKE, timeout=30, env=env), record


def test_a_listing_of_its_own_that_ran_ends_a_tool_less_ask(tmp_path):
    client, record = codex(tmp_path, [LISTING, {"say": "SOURCE: none\nKNOWN: no"}])
    with pytest.raises(OwnStop, match=r"used a tool of its own \(list_mcp_resources\)"):
        asyncio.run(ask_once(client, "gpt-6-luna", [{"role": "user", "content": "Hi?"}]))
    # (As the stand-in sends it, unasked: nothing went to KOLONİ before it ended.)
    assert json.loads(record.read_text(encoding="utf-8"))["answers"] == []


def test_a_stop_on_one_title_loses_the_guides_whole_measure_not_that_title(project_dir):
    # (Today: `knowledge_page._measured` logs it, and the page says "Not measured yet".)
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
    client, _record = codex(tmp_path, [LISTING, {"say": "SOURCE: none\nKNOWN: no"}])
    out = tmp_path / "p.json"
    assert probe.main(["--model", "m", "--runs", "1", "--out", str(out)], override=client) == 0
    report = json.loads(out.read_text("utf-8"))
    assert report["summary"]["by_tool"] == {"list_mcp_resources": 1}
    (row,) = report["runs"]
    began = [one for one in row["seen"] if one["method"] == "item/started"]
    assert began[0]["params"]["item"]["tool"] == "list_mcp_resources"
    assert "unserved" not in row  # (the stand-in asks KOLONİ's server nothing for it)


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
