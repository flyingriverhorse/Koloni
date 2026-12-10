"""scripts/measure_copilot_fusion.py: the main session's one-turn measurement of `fusion` at
Standard. No Copilot is started here: its dry run, and a turn whose start is refused."""

import asyncio
import importlib.util
import json
import tempfile
from pathlib import Path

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
        provider = measure.provider_of("standard", "no-such-copilot", None)
        client = measure.client_of(provider, Path(tmp))
        monkeypatch.setattr(client, "_command", lambda: (["copilot"], False))
        row = asyncio.run(measure.one("a", client))
    assert row["refused"].startswith("OwnStop: GitHub Copilot CLI could not be started")
    assert row["argv"][row["argv"].index("--fusion-tier") + 1] == "standard"
    assert row["get_current"] is None and row["ran_on"] is None
    # KOLONİ's own empty home, in the run's temp folder: never ~/.copilot.
    home = Path(row["copilot_home"])
    assert home.name == "home" and home.parent.name.startswith("koloni-cli-")
