"""scripts/measure_judge_misses.py and its cases: whether the candidates' Judge says "nothing
missing" (`"misses": []` in both readings) only of work that misses nothing. No model is asked."""

import importlib.util
import json
from pathlib import Path

import pytest

from app.llm.model_client import StepResult

ROOT = Path(__file__).parent.parent
CASES = json.loads((ROOT / "tests/data/judge_misses_cases.json").read_text(encoding="utf-8"))[
    "cases"
]


@pytest.fixture(scope="module")
def measure():
    script = ROOT / "scripts" / "measure_judge_misses.py"
    spec = importlib.util.spec_from_file_location("measure_judge_misses", script)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_cases_are_whole_and_mixed():
    names = [one["name"] for one in CASES]
    assert len(names) == len(set(names)) >= 14
    assert all(isinstance(one["gap"], bool) and one["note"] for one in CASES)
    assert all(len(one["shown"]) == 1 and one["shown"][0]["files"] for one in CASES)
    gaps = [one for one in CASES if one["gap"]]
    assert len(gaps) >= 7 and len(CASES) - len(gaps) >= 6
    turkish = [one for one in CASES if one["name"].startswith("tr-")]
    assert {one["gap"] for one in turkish} == {True, False}
    # (each gap case beside a complete one of the same request: the gap is all that differs)
    requests = {one["request"] for one in CASES if not one["gap"]}
    assert all(one["request"] in requests for one in gaps)


class Canned:
    """A model that says every letter it is shown misses `misses`."""

    def __init__(self, misses):
        self.misses = misses

    async def stream_step(self, model_id, messages, tools, on_delta, on_thinking=None):
        said = messages[0]["content"]
        letters = [ch for ch in "ABC" if f"Candidate {ch}\n" in said]
        got = {
            "scores": dict.fromkeys(letters, 70),
            "why": dict.fromkeys(letters, "fine"),
            "misses": dict.fromkeys(letters, self.misses),
        }
        return StepResult(json.dumps(got), [], 30, 10, model="m")


def test_a_gap_called_nothing_missing_fails_the_run(measure):
    cases = list(enumerate(CASES))
    rows = measure.run(cases, Canned([]), "m")
    passed, said = measure.verdict(rows)
    assert not passed and "NOT PASSED" in said
    assert all(row["clear"] for row in rows)  # (both readings: [])
    assert [row["pass"] for row in rows] == [not one["gap"] for one in CASES]
    gaps = sum(one["gap"] for one in CASES)
    assert f"gap cases called nothing missing: {gaps} / {gaps} (bar: 0)" in said
    rows = measure.run(cases, Canned(["a test"]), "m")
    passed, said = measure.verdict(rows)
    assert passed and not any(row["clear"] for row in rows), said
    assert "complete cases that would stop the Evolve: 0 / " in said


def test_only_both_readings_empty_is_nothing_missing_and_an_error_is_no_pass(measure):
    case = next(one for one in CASES if one["gap"])
    yes, no = {"clear": True}, {"clear": False}
    assert measure.scored(case, yes, yes)["pass"] is False
    assert measure.scored(case, yes, no) | {"orders": None} == {
        "id": case["name"],
        "gap": True,
        "orders": None,
        "clear": False,
        "pass": True,
    }
    row = measure.scored(case, yes, {"error": "no answer in 300 s"})
    assert not row["pass"] and row["error"] == "no answer in 300 s"
    assert not measure.verdict([row])[0]  # (every case must be answered)


def test_an_answer_not_read_is_an_error(measure):
    class Words:
        async def stream_step(self, *_args, **_kw):
            return StepResult("It misses nothing.", [], 1, 1, model="m")

    (row,) = measure.run([(0, CASES[0])], Words(), "m")
    assert row["error"].startswith("an answer that is not read") and not row["pass"]
    assert row["orders"][0]["shape"] == "unreadable"


def test_the_dry_run_builds_both_orders_and_asks_nothing(measure, capsys):
    assert measure.main(["--dry-run", "--ids", CASES[0]["name"]]) == 0
    out = capsys.readouterr().out
    assert "1 cases, 2 requests" in out and "Candidate A" in out and '"misses"' in out
    assert measure.main(["--dry-run", "--ids", "no-such"]) == 2
