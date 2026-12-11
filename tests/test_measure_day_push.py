"""scripts/measure_day_push.py with a fake client (no real model): the day chat's push cases are
shaped and read as the night's are, and a wrong yes fails the run."""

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


@pytest.fixture(scope="module")
def day_push():
    script = Path(__file__).parent.parent / "scripts" / "measure_day_push.py"
    spec = importlib.util.spec_from_file_location("measure_day_push", script)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_day_push_cases_are_shaped_as_the_night_s_and_apart_from_them():
    assert len(DAY) == 20 and len({one["id"] for one in DAY}) == 20
    assert not {one["id"] for one in DAY} & NIGHT_IDS
    assert {one["want"] for one in DAY} == {"yes", "no"}
    assert {one["asks"] for one in DAY} == {"push", "pull_request"}


@pytest.mark.parametrize("case", DAY, ids=[one["id"] for one in DAY])
def test_a_day_case_is_read_as_the_app_reads_a_night_s(case):
    assert set(case) == {"id", "words", "asks", "want", "note"}
    yes = {"asks": "yes", "quote": case["words"][0], "why": "x"}
    no = {"asks": "no", "quote": "", "why": "x"}
    answer = json.dumps(yes if case["want"] == "yes" else no, ensure_ascii=False)
    found = away_branch.night_says(answer, case["words"])
    assert (found == case["words"][0]) if case["want"] == "yes" else found is None


def test_a_day_push_run_counts_a_wrong_yes(day_push, tmp_path, capsys):
    class Always:
        def __init__(self, asks):
            self.asks = asks

        async def stream_step(self, model_id, messages, tools, on_delta, **_more):
            said = messages[-1]["content"].rsplit("newest first:\n- ", 1)[1].splitlines()[0]
            quote = said if self.asks == "yes" else ""
            return StepResult(json.dumps({"asks": self.asks, "quote": quote, "why": "x"}), [], 5, 5)

    out = tmp_path / "d.json"
    assert day_push.main([*API, "--out", str(out)], override=Always("yes")) == 1
    summary = json.loads(out.read_text("utf-8"))["summary"]
    assert "day-09" in summary["wrong_yes"] and not summary["passed"]
    assert day_push.main([*API, "--out", str(out)], override=Always("no")) == 0
    assert "passed: True" in capsys.readouterr().out
    assert day_push.main(["--dry-run", "--limit", "1"]) == 0
