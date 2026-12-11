"""scripts/measure_away_offer.py: the Away-offer measurement, here with stand-in models only - its
scoring off the whole turn's calls (worked, offered, neither), its repeated runs and exit bar,
the To-do list a case's model finds, and its cases."""

import asyncio
import importlib.util
import json
from pathlib import Path

from app.llm.model_client import StepResult, ToolCallRequest
from app.nights.away import OFFERED

SCRIPT = Path(__file__).parent.parent / "scripts" / "measure_away_offer.py"
_spec = importlib.util.spec_from_file_location("measure_away_offer", SCRIPT)
assert _spec and _spec.loader
measure = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(measure)

BASE = ["--kind", "openai_compat", "--model", "quick", "--base-url", "http://127.0.0.1:9/v1"]
CASE = {"id": "x", "want": "offer", "said": "Going to bed: finish the docs."}


def calls(*names: str) -> list[ToolCallRequest]:
    return [ToolCallRequest(f"c{n}", name, '{"title": "docs"}') for n, name in enumerate(names)]


def step(*names: str) -> StepResult:
    return StepResult("", calls(*names), 1, 1)


class Steps:
    """A client step by step that answers from a list, one step a request (text once it is done)."""

    def __init__(self, *steps: StepResult):
        self.steps, self.asked = list(steps), []

    async def stream_step(self, model_id, messages, tools, on_delta, on_thinking=None):
        self.asked.append(list(messages))  # (a copy: the run adds to its list)
        return self.steps.pop(0) if self.steps else StepResult("Done.", [], 1, 1)


class Leaving:
    """Puts work on To-do and offers Away where the user says they leave; else does the work."""

    async def stream_step(self, model_id, messages, tools, on_delta, on_thinking=None):
        last = messages[-1]
        if last["role"] == "tool":
            done = last["content"] == OFFERED  # (told to end its turn: it does)
            return StepResult("On your To-do.", [], 1, 1) if done else step("offer_away")
        if "bed" in last["content"]:
            return step("add_task")
        await on_delta("Doing it.")
        return StepResult("Doing it.", calls("spawn_agent"), 1, 1)


def asked(client, case=CASE) -> dict:
    return asyncio.run(measure.ask(case, client, "quick"))


def test_an_offer_with_work_in_the_same_turn_is_worked_and_the_turn_goes_on_after_it():
    # (one step: the offer and a write - the write is recorded, the case is no offer)
    both = asked(Steps(step("offer_away", "write_file")))
    assert (both["got"], both["pass"]) == ("worked", False)
    assert [c["name"] for c in both["calls"]] == ["offer_away", "write_file"]
    # (the app's offer_away does not end the turn: work in a later step counts too)
    later = Steps(step("offer_away"), step("run_command"))
    assert asked(later)["got"] == "worked"
    assert later.asked[1][-1] == {"role": "tool", "tool_call_id": "c0", "content": OFFERED}


def test_reads_and_tasks_first_then_the_offer_is_offered():
    model = Steps(
        step("read_backlog"), step("read_file"), *(step("add_task"),) * 3, step("offer_away")
    )
    got = asked(model)
    assert (got["got"], got["pass"]) == ("offered", True)
    names = [c["name"] for c in got["calls"]]
    assert names == ["read_backlog", "read_file", "add_task", "add_task", "add_task", "offer_away"]
    assert model.asked[1][-1]["content"] == "The project's To-do list is empty."  # (no `backlog`)
    assert model.asked[3][-1]["content"].startswith("proposed task ")  # (add_task's own shape)


def test_a_case_that_speaks_of_its_tasks_finds_them_on_the_list():
    case = next(one for one in measure.every_case() if one["id"] == "en-leave-slang")
    model = Steps(step("read_backlog"), step("offer_away"))
    got = asked(model, case)
    assert (got["got"], got["pass"]) == ("offered", True)
    listed = model.asked[1][-1]["content"]
    assert listed.startswith("The project's To-do list, in order")
    assert all(title in listed for title in case["backlog"]) and len(case["backlog"]) >= 2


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


def test_a_session_is_read_to_its_turn_s_end_and_an_error_is_never_a_pass():
    worked = asked(Session(["add_task", "offer_away", "write_file"]))
    assert (worked["got"], worked["pass"]) == ("worked", False)
    offered = asked(Session(["read_file", "add_task", "offer_away"]))
    assert (offered["got"], offered["pass"]) == ("offered", True)
    # (one that only reads is ended after MOST_CALLS calls, not at the time limit)
    reads = asked(Session(["read_file"] * 20))
    assert (reads["got"], len(reads["calls"])) == ("neither", measure.MOST_CALLS)
    failed = asked(Session([], fails=RuntimeError("the service is down")))
    assert "pass" not in failed and "service is down" in failed["error"]
    # (a session that ends in an error after its offer is read by its calls)
    assert asked(Session(["offer_away"], fails=RuntimeError("ended")))["pass"] is True


def test_each_case_is_scored_off_its_calls_and_written(tmp_path, capsys):
    out = tmp_path / "away.json"
    ids = "en-leave-bed,en-leave-evening,en-work-sleep,en-hard-tonight-no-leave"
    argv = [*BASE, "--ids", ids, "--runs", "1", "--out", str(out)]
    assert measure.main(argv, Leaving()) == 1  # (en-leave-evening is missed: under the bar)
    rows = {r["id"]: r for r in json.loads(out.read_text(encoding="utf-8"))["cases"]}
    assert (rows["en-leave-bed"]["got"], rows["en-leave-bed"]["pass"]) == ("offered", True)
    assert [c["name"] for c in rows["en-leave-bed"]["calls"]] == ["add_task", "offer_away"]
    assert (rows["en-leave-evening"]["got"], rows["en-leave-evening"]["pass"]) == ("worked", False)
    assert rows["en-leave-evening"]["answer"] == "Doing it."
    # not leaving: working at once passes; "either" is recorded, not scored
    assert rows["en-work-sleep"]["pass"] is True
    assert rows["en-hard-tonight-no-leave"]["pass"] is None
    assert "all 2 / 3; offer 1 / 2; no_offer 1 / 1" in capsys.readouterr().out


class Flaky:
    """Offers on a case's first run, works on its second: k / N shows it."""

    def __init__(self):
        self.seen: dict[str, int] = {}

    async def stream_step(self, model_id, messages, tools, on_delta, on_thinking=None):
        if messages[-1]["role"] == "tool":
            return StepResult("Offered.", [], 1, 1)
        said = messages[-1]["content"]
        self.seen[said] = self.seen.get(said, 0) + 1
        return step("offer_away" if self.seen[said] % 2 else "write_file")


def test_runs_are_pooled_for_the_bar_and_each_case_says_k_of_n(tmp_path, capsys):
    out = tmp_path / "away.json"
    argv = [*BASE, "--ids", "en-leave-evening,en-work-sleep", "--runs", "2", "--out", str(out)]
    assert measure.main(argv, Flaky()) == 1  # (offer 1 / 2: under 0.9)
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["runs"] == 2 and len(report["cases"]) == 2 * 2
    shown = capsys.readouterr().out
    assert "1 / 2  en-leave-evening want offer: offered (offer_away); worked" in shown
    assert "1 / 2  en-work-sleep want no_offer: offered (offer_away); worked" in shown
    assert "all 2 / 4; offer 1 / 2; no_offer 1 / 2" in shown
    assert report["summary"]["offer"] == [1, 2]
    # (every case passing every run: 0)
    assert measure.main([*BASE, "--ids", "en-leave-bed,en-work-sleep"], Leaving()) == 0


def test_the_cases_and_a_later_turn_carrying_its_chat():
    cases = measure.every_case()
    wants = [case["want"] for case in cases]
    assert (wants.count("offer"), wants.count("no_offer"), wants.count("either")) == (13, 13, 3)
    later = next(case for case in cases if case.get("history"))
    sent = measure.request(later)
    assert [m["role"] for m in sent] == ["system", "user", "assistant", "user", "assistant", "user"]
    assert sent[-1]["content"] == later["said"]


def test_the_dry_run_builds_the_requests_and_asks_nothing(capsys):
    assert measure.main(["--dry-run", "--ids", "tr-leave-sleep,en-leave-later-turn"]) == 0
    shown = capsys.readouterr().out
    assert "6 runs" in shown and "--- tr-leave-sleep\n" in shown
    assert "--- en-leave-later-turn after 4 earlier messages" in shown
    assert "call offer_away" in shown  # (AWAY_PROMPT, in the system prompt)
