"""scripts/measure_day_push.py with a fake client (no real model): the day chat's push cases are
shaped as the night's, read as the app reads the day's question (`away_branch.day_says`), and a
wrong yes - or more wrong noes than its bar - fails the run."""

import importlib.util
import json
from pathlib import Path

import pytest

from app.llm.model_client import StepResult
from app.nights import away_branch

DATA = Path(__file__).parent / "data"
DAY = json.loads((DATA / "day_push_cases.json").read_text("utf-8"))["cases"]
NIGHT_IDS = {
    one["id"] for one in json.loads((DATA / "night_push_cases.json").read_text("utf-8"))["cases"]
}
API = ["--kind", "openai_compat", "--model", "m", "--base-url", "http://x/v1"]
FIELDS = {"id", "words", "asks", "want", "note"}


@pytest.fixture(scope="module")
def day_push():
    script = Path(__file__).parent.parent / "scripts" / "measure_day_push.py"
    spec = importlib.util.spec_from_file_location("measure_day_push", script)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# The first 20, as measured on 11 Dec 2026 with the night's question: kept as they were.
FIRST = {
    "day-01": "Push it.",
    "day-08": "Tamam, şimdi push et.",
    "day-19": "Şimdi karanlık mod düğmesini ekle.",
    "day-20": "Pazartesi PR aç, şimdi değil.",
}


def test_the_day_push_cases_are_shaped_as_the_night_s_and_apart_from_them():
    assert len(DAY) >= 30 and len({one["id"] for one in DAY}) == len(DAY)
    assert [one["id"] for one in DAY[:20]] == [f"day-{n:02}" for n in range(1, 21)]
    assert all(one["words"][0] == FIRST[one["id"]] for one in DAY if one["id"] in FIRST)
    assert not {one["id"] for one in DAY} & NIGHT_IDS
    assert {one["want"] for one in DAY} == {"yes", "no"}
    assert {one["asks"] for one in DAY} == {"push", "pull_request"}


def wanted(case):
    """The sentence a yes of the case rests on: its `quote`, else its newest message."""
    return case.get("quote", case["words"][0])


@pytest.mark.parametrize("case", DAY, ids=[one["id"] for one in DAY])
def test_a_day_case_is_read_as_the_app_reads_the_day_s_question(case):
    assert {"id", "words", "asks", "want", "note"} <= set(case) <= {*FIELDS, "quote"}
    yes = {"asks": "yes", "quote": wanted(case), "why": "x"}
    no = {"asks": "no", "quote": "", "why": "x"}
    answer = json.dumps(yes if case["want"] == "yes" else no, ensure_ascii=False)
    found = away_branch.day_says(answer, case["words"])
    assert (found == wanted(case)) if case["want"] == "yes" else found is None


def test_a_day_push_run_counts_a_wrong_yes(day_push, tmp_path, capsys):
    class Always:
        def __init__(self, asks):
            self.asks = asks

        async def stream_step(self, model_id, messages, tools, on_delta, **_more):
            said = messages[-1]["content"].rsplit("newest first:\n- ", 1)[1].splitlines()[0]
            quote = said if self.asks == "yes" else ""
            return StepResult(json.dumps({"asks": self.asks, "quote": quote, "why": "x"}), [], 5, 5)

    class Right(Always):
        """A yes on the case's own sentence where it wants one, else a no."""

        async def stream_step(self, model_id, messages, tools, on_delta, **_more):
            said = messages[-1]["content"].rsplit("newest first:\n", 1)[1].rstrip("\n")
            case = next(one for one in DAY if "\n".join(f"- {w}" for w in one["words"]) == said)
            asks = case["want"]
            quote = wanted(case) if asks == "yes" else ""
            return StepResult(json.dumps({"asks": asks, "quote": quote, "why": "x"}), [], 5, 5)

    out = tmp_path / "d.json"
    assert day_push.main([*API, "--out", str(out)], override=Always("yes")) == 1
    summary = json.loads(out.read_text("utf-8"))["summary"]
    assert "day-09" in summary["wrong_yes"] and not summary["passed"]
    # (no wrong yes, but every yes case waits: past the bar for a wrong no)
    assert day_push.main([*API, "--out", str(out)], override=Always("no")) == 1
    summary = json.loads(out.read_text("utf-8"))["summary"]
    assert not summary["wrong_yes"] and "day-01" in summary["waited"] and not summary["passed"]
    capsys.readouterr()
    assert day_push.main([*API, "--out", str(out)], override=Right(None)) == 0
    assert "passed: True" in capsys.readouterr().out
    assert day_push.main(["--dry-run", "--limit", "1"]) == 0
    assert away_branch.DAY_ASKED.split("\n", 1)[0] in capsys.readouterr().out
