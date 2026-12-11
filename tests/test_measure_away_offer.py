"""scripts/measure_away_offer.py: the Away-offer measurement, here with stand-in models only - its
scoring off the calls (offered, worked, neither), its two arms, its exit bar, and the seam it asks
through, which keeps today's nudge by default."""

import asyncio
import importlib.util
import inspect
import json
from pathlib import Path

from app.agent.context_mixin import AWAY_CUES, AWAY_NOTE, away_noted
from app.llm.model_client import StepResult, ToolCallRequest

SCRIPT = Path(__file__).parent.parent / "scripts" / "measure_away_offer.py"
_spec = importlib.util.spec_from_file_location("measure_away_offer", SCRIPT)
assert _spec and _spec.loader
measure = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(measure)

BASE = ["--kind", "openai_compat", "--model", "quick", "--base-url", "http://127.0.0.1:9/v1"]


def calls(*names: str) -> list[ToolCallRequest]:
    return [ToolCallRequest(f"c{n}", name, "{}") for n, name in enumerate(names)]


class Nudged:
    """Offers Away only where KOLONİ's note is under the user's words; else does the work."""

    def __init__(self):
        self.asked = []

    async def stream_step(self, model_id, messages, tools, on_delta, on_thinking=None):
        self.asked.append(list(messages))  # (a copy: the run adds to its list)
        if messages[-1]["role"] == "tool":  # (after add_task)
            return StepResult("", calls("offer_away"), 1, 1)
        if AWAY_NOTE in messages[-1]["content"]:
            return StepResult("On your To-do.", calls("add_task"), 1, 1)
        await on_delta("Doing it.")
        return StepResult("Doing it.", calls("spawn_agent"), 1, 1)


def test_the_seam_keeps_today_s_nudge_by_default_and_none_leaves_the_words_alone():
    said = "Uyumaya gidiyorum, bu gece şunları bitir: docs."
    assert inspect.signature(away_noted).parameters["cues"].default is AWAY_CUES
    assert away_noted(said, said) == f"{said}\n\n{AWAY_NOTE}"
    assert away_noted(said, said, None) == said
    assert away_noted("add time.sleep(1)", "add time.sleep(1)") == "add time.sleep(1)"


def test_each_case_is_asked_with_and_without_the_nudge_and_scored_off_its_calls(tmp_path, capsys):
    model, out = Nudged(), tmp_path / "away.json"
    ids = "en-leave-bed,en-leave-evening,en-work-sleep,en-hard-tonight-no-leave"
    assert measure.main([*BASE, "--ids", ids, "--out", str(out)], model) == 1  # (under the bar)
    rows = {(r["id"], r["arm"]): r for r in json.loads(out.read_text(encoding="utf-8"))["cases"]}
    # the cue fires: the note is sent with it alone, and the stand-in offers only then
    bed_with, bed_without = rows["en-leave-bed", "with"], rows["en-leave-bed", "without"]
    assert bed_with["cue"] and (bed_with["got"], bed_with["pass"]) == ("offered", True)
    assert [c["name"] for c in bed_with["calls"]] == ["add_task", "offer_away"]
    assert (bed_without["got"], bed_without["pass"]) == ("worked", False)
    assert bed_without["answer"] == "Doing it."
    # no cue: both arms are the same request - and here both miss
    assert not rows["en-leave-evening", "with"]["cue"]
    assert {rows["en-leave-evening", arm]["got"] for arm in ("with", "without")} == {"worked"}
    # not leaving: working at once passes; "either" is recorded, not scored
    assert rows["en-work-sleep", "without"]["pass"] is True
    assert rows["en-hard-tonight-no-leave", "without"]["pass"] is None
    sent = [m[-1]["content"] for m in model.asked if m[-1]["role"] == "user"]
    assert sum(AWAY_NOTE in one for one in sent) == 1  # (en-leave-bed's with arm alone)
    shown = capsys.readouterr().out
    assert "with the nudge: all 2 / 3; offer 1 / 2" in shown
    assert "without the nudge: all 1 / 3; offer 0 / 2; no_offer 1 / 1" in shown


class Session:
    """A session client: calls KOLONİ's tools through `call_tool`, as a session CLI does."""

    session = True

    def __init__(self, names, fails=None):
        self.names, self.fails = names, fails

    async def run_session(self, model_id, messages, tools, call_tool, on_text):
        # (the Lead's whole set: it can put work on To-do, and do it at once too)
        offered = {t["function"]["name"] for t in tools}
        assert {"offer_away", "add_task", "spawn_agent", "write_file", "run_command"} <= offered
        for name in self.names:
            await call_tool(name, '{"title": "docs"}')
        if self.fails:
            raise self.fails


def test_a_session_ends_at_its_deciding_call_and_an_error_is_never_a_pass(tmp_path):
    case = {"id": "x", "want": "offer", "said": "Going to bed: finish the docs."}

    def asked(client):
        return asyncio.run(measure.ask(case, "without", client, "quick"))

    offered = asked(Session(["add_task", "offer_away", "write_file"]))
    assert (offered["got"], offered["pass"]) == ("offered", True)
    assert [c["name"] for c in offered["calls"]] == ["add_task", "offer_away"]
    assert asked(Session(["read_file"]))["got"] == "neither"
    # (one that only reads is ended after MOST_CALLS calls, not at the time limit)
    reads = asked(Session(["read_file"] * 20))
    assert (reads["got"], len(reads["calls"])) == ("neither", measure.MOST_CALLS)
    failed = asked(Session([], fails=RuntimeError("the service is down")))
    assert "pass" not in failed and "service is down" in failed["error"]
    # (a session that ends in an error after its deciding call is read by that call)
    assert asked(Session(["offer_away"], fails=RuntimeError("ended")))["pass"] is True


def test_the_dry_run_builds_both_arms_and_asks_nothing(capsys):
    assert measure.main(["--dry-run", "--ids", "tr-leave-sleep"]) == 0
    shown = capsys.readouterr().out
    assert "--- tr-leave-sleep [with]" in shown and "--- tr-leave-sleep [without]" in shown
    assert shown.count("KOLONİ: this message may say") == 1
    assert "call offer_away" in shown  # (AWAY_PROMPT, in the system prompt of both)
