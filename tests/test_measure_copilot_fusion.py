"""scripts/measure_copilot_fusion.py: the main session's one-turn measurement of `fusion` and
`auto` at Standard. No Copilot is started here: its dry run, what it reads of a stream's event, and
a turn whose start is refused."""

import asyncio
import importlib.util
import json
import tempfile
from pathlib import Path

import pytest

from app.llm.model_session import CopilotSessionClient

SCRIPT = Path(__file__).parent.parent / "scripts" / "measure_copilot_fusion.py"
_spec = importlib.util.spec_from_file_location("measure_copilot_fusion", SCRIPT)
assert _spec and _spec.loader
measure = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(measure)


def never(*_args, **_kwargs):
    raise AssertionError("a dry run starts nothing")


def test_the_dry_run_prints_both_lines_and_starts_nothing(capsys, monkeypatch):
    monkeypatch.setattr(CopilotSessionClient, "_start", never)
    monkeypatch.setattr(measure, "version", never)
    assert measure.main(["--dry-run", "--case", "both", "--cli", "no-such-copilot"]) == 0
    a, b = capsys.readouterr().out.strip().splitlines()
    sent = {line[:6]: json.loads(line[8:]) for line in (a, b)}
    for argv in sent.values():
        # (Never an update of the program, never the user's own Copilot set-up.)
        assert "--no-auto-update" in argv and "--no-custom-instructions" in argv
        assert argv[argv.index("--model") + 1] == "fusion"
    assert sent["case a"][sent["case a"].index("--fusion-tier") + 1] == "standard"
    assert "--fusion-tier" not in sent["case b"]


def test_a_refused_start_is_reported_with_its_line_and_its_empty_home(monkeypatch):
    async def refused(self, argv, shim, workdir, extra_env=None):
        raise OSError("not here")

    monkeypatch.setattr(CopilotSessionClient, "_start", refused)
    with tempfile.TemporaryDirectory() as tmp:
        provider = measure.provider_of("fusion", "standard", "no-such-copilot", None)
        client = measure.client_of(provider, Path(tmp))
        monkeypatch.setattr(client, "_command", lambda: (["copilot"], False))
        row = asyncio.run(measure.one("a", client, "Name three prime numbers."))
    assert row["refused"].startswith("OwnStop: GitHub Copilot CLI could not be started")
    assert row["argv"][row["argv"].index("--fusion-tier") + 1] == "standard"
    assert row["get_current"] is None and row["ran_on"] is None
    # KOLONİ's own empty home, in the run's temp folder: never ~/.copilot.
    home = Path(row["copilot_home"])
    assert home.name == "home" and home.parent.name.startswith("koloni-cli-")


def test_the_dry_run_of_auto_and_a_comma_list(capsys, monkeypatch):
    monkeypatch.setattr(CopilotSessionClient, "_start", never)
    assert measure.main(["--dry-run", "--case", "a,c,d", "--cli", "no-such-copilot"]) == 0
    lines = capsys.readouterr().out.strip().splitlines()
    sent = {line[:6]: json.loads(line[8:]) for line in lines}
    assert list(sent) == ["case a", "case c", "case d"]
    model = {case: argv[argv.index("--model") + 1] for case, argv in sent.items()}
    assert model == {"case a": "fusion", "case c": "auto", "case d": "auto"}
    # c: auto at Copilot's own id of the tier it shows as Standard; d: no tier.
    assert sent["case c"][sent["case c"].index("--auto-tier") + 1] == "balance"
    assert not {"--auto-tier", "--fusion-tier"} & set(sent["case d"])
    assert "--no-auto-update" in sent["case d"]


def test_a_wrong_case_or_an_empty_prompt_is_refused(capsys):
    for wrong in (["--case", "a,e"], ["--case", ""], ["--prompt", "  "]):
        with pytest.raises(SystemExit):
            measure.arguments(["--dry-run", *wrong])
    assert measure.arguments(["--case", "both"]).cases == ["a", "b"]


def test_the_tier_and_models_a_stream_s_event_names_are_read_with_where():
    event = {
        "type": "session.auto_mode_resolved",
        "data": {
            "chosenModel": "mai-code-2-flash",
            "autoTier": "balance",
            "tried": [{"model": "gpt-6-luna"}, {"modelId": "claude-haiku-4.5"}],
            "usage": {"fusionTier": "standard", "tokens": 3},
        },
    }
    tiers, models = measure.said_in(event)
    assert tiers == [
        "session.auto_mode_resolved.data.autoTier=balance",
        "session.auto_mode_resolved.data.usage.fusionTier=standard",
    ]
    assert models == ["mai-code-2-flash", "gpt-6-luna", "claude-haiku-4.5"]
    assert measure.said_in({"type": "assistant.message", "data": {"content": "OK"}}) == ([], [])


def test_a_turn_keeps_what_its_stream_said_once_each(monkeypatch):
    from app.llm.model_session import SessionResult

    async def turn(client, model, asked):
        assert (model, asked) == ("auto", [{"role": "user", "content": "Count to three."}])
        start = {"type": "session.start", "data": {"model": "auto", "autoTier": "balance"}}
        for event in (start, start, {"type": "session.error", "data": {"message": "slow down"}}):
            client._translate(event)
        return "1 2 3", SessionResult(3, 5, "gpt-6-luna", premium_requests=1)

    monkeypatch.setattr(measure, "ask_once", turn)
    with tempfile.TemporaryDirectory() as tmp:
        client = measure.client_of(measure.provider_of("auto", "balance", None, None), Path(tmp))
        row = asyncio.run(measure.one("c", client, "Count to three."))
    assert row["tier_said"] == ["session.start.data.autoTier=balance"]
    assert row["models_said"] == ["auto"] and row["ran_on"] == "gpt-6-luna"
    assert row["errors"] == ['{"message": "slow down"}'] and row["premium_requests"] == 1
