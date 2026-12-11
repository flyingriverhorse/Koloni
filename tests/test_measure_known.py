"""scripts/measure_known.py with fake clients (no real model): the case file's shape, that every
title is asked as the measure asks it, how an answer's KNOWN line is scored, and the exit code."""

import importlib.util
import json
from pathlib import Path

import pytest

from app.llm.model_client import OwnStop, StepResult, ToolCallRequest
from app.memory import knowledge

CASES = Path(__file__).parent / "data" / "knowledge_known_cases.json"
RUNS = 26
ARGV = ["--kind", "openai_compat", "--model", "m", "--base-url", "http://x/v1"]


@pytest.fixture(scope="module")
def measure():
    script = Path(__file__).parent.parent / "scripts" / "measure_known.py"
    spec = importlib.util.spec_from_file_location("measure_known", script)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Step:
    """A step client that answers each case as `answer(case, its messages)` says."""

    def __init__(self, answer):
        self.answer, self.sent = answer, []

    async def stream_step(self, model_id, messages, tools, on_delta, **_more):
        self.sent.append((messages, tools))
        asked = messages[-1]["content"]
        cases = json.loads(CASES.read_text("utf-8"))["cases"]
        case = next(
            one for one in cases if knowledge.MEASURE_ASKED.format(title=one["title"]) == asked
        )
        return StepResult(self.answer(case), [], 10, 2)


def right(case) -> str:
    source = "none" if case["want"] == "no" else f"pages/{case.get('page', '0001.md')}:5"
    return f"It is so.\n\n**SOURCE: {source}**\n**KNOWN: {case['want']}**"


def test_the_case_file_is_half_english_about_half_answerable_and_every_title_is_asked():
    cases = json.loads(CASES.read_text("utf-8"))["cases"]
    assert len(cases) == RUNS and len({one["id"] for one in cases}) == len(cases)
    langs, wants = [one["lang"] for one in cases], [one["want"] for one in cases]
    assert langs.count("en") == langs.count("tr") and abs(wants.count("yes") - len(cases) / 2) <= 2
    # (four answered in a page's last line or past line 150, each naming the page it must)
    assert sum("page" in one for one in cases) == 4


def test_a_right_model_passes_and_the_report_is_written(measure, tmp_path, capsys):
    out = tmp_path / "r.json"
    client = Step(right)
    assert measure.main([*ARGV, "--out", str(out)], override=client) == 0
    report = json.loads(out.read_text("utf-8"))
    assert report["summary"]["passed"] and report["summary"]["line_right"] == [RUNS] * 2
    assert report["summary"]["source_right"] == report["summary"]["counted_right"] == [RUNS] * 2
    # (asked as the measure asks - the guide and the parts found - with KOLONİ's read tools)
    messages, tools = client.sent[0]
    assert "Here you have no tools" in messages[0]["content"]
    assert {one["function"]["name"] for one in tools} == {"list_dir", "read_file", "search"}
    assert "passed: True" in capsys.readouterr().out


class Reads:
    """A step client that reads its first page with read_file, then answers from what it read."""

    def __init__(self):
        self.read: list[str] = []

    async def stream_step(self, model_id, messages, tools, on_delta, **_more):
        if messages[-1]["role"] == "tool":
            self.read.append(messages[-1]["content"])
            return StepResult("SOURCE: pages/0001.md:5\nKNOWN: yes", [], 10, 2)
        where = ".koloni/knowledge/pay/pages/0001.md"
        call = ToolCallRequest("r1", "read_file", json.dumps({"path": where}))
        return StepResult("", [call], 10, 2)


def test_a_read_tool_is_answered_from_the_fake_knowledge(measure, tmp_path):
    client = Reads()
    out = tmp_path / "r.json"
    assert (
        measure.main([*ARGV, "--out", str(out), "--ids", "en-yes-approval"], override=client) == 0
    )
    (row,) = json.loads(out.read_text("utf-8"))["cases"]
    assert (row["calls"], row["counted_right"]) == (1, True) and "second approval" in client.read[0]


class Stops:
    """A step client KOLONİ's own rule stops `times` times a case, then answers right."""

    def __init__(self, times: int):
        self.times, self.seen = times, {}

    async def stream_step(self, model_id, messages, tools, on_delta, **_more):
        asked = messages[-1]["content"]
        self.seen[asked] = self.seen.get(asked, 0) + 1
        if self.seen[asked] <= self.times:
            raise OwnStop("Codex used a tool of its own (list_mcp_resources)")
        case = next(
            one
            for one in json.loads(CASES.read_text("utf-8"))["cases"]
            if knowledge.MEASURE_ASKED.format(title=one["title"]) == asked
        )
        return StepResult(right(case), [], 10, 2)


def test_a_run_stopped_by_koloni_is_tried_once_more_then_an_error(measure, tmp_path, capsys):
    out = tmp_path / "r.json"
    assert measure.main([*ARGV, "--out", str(out)], override=Stops(1)) == 0
    summary = json.loads(out.read_text("utf-8"))["summary"]
    assert summary["line_right"] == [RUNS] * 2 and len(summary["tried_again"]) == RUNS
    assert measure.main([*ARGV, "--out", str(out)], override=Stops(2)) == 1
    summary = json.loads(out.read_text("utf-8"))["summary"]
    # (an error, never a wrong line)
    assert len(summary["errors"]) == RUNS and summary["wrong_line"] == summary["no_line"] == []
    assert "OwnStop twice" in json.loads(out.read_text("utf-8"))["cases"][0]["error"]


def test_no_line_or_an_unclear_one_is_wrong_and_fails(measure, tmp_path):
    def unclear(case):
        said = "SOURCE: pages/0001.md:5"
        return f"{said}\nKNOWN: yes, mostly" if case["lang"] == "en" else said

    out = tmp_path / "r.json"
    assert measure.main([*ARGV, "--out", str(out)], override=Step(unclear)) == 1
    summary = json.loads(out.read_text("utf-8"))["summary"]
    assert summary["line_right"] == [0, RUNS] and len(summary["no_line"]) == RUNS
    # (an unclear line counts as not known: right for the "no" cases alone)
    nos = sum(one["want"] == "no" for one in measure.every()["cases"])
    assert summary["counted_right"] == [nos, RUNS]


def test_how_an_answer_is_scored(measure, tmp_path):
    file = measure.every()
    root = tmp_path / "p"
    known = measure.write(root, "en", file["knowledge"]["en"])
    cases = {one["id"]: one for one in file["cases"]}
    yes, far, no = cases["en-yes-pay"], cases["en-yes-payout-far"], cases["en-no-fees"]

    def row(case, said):
        return measure.scored(case, said, root, known)

    got = row(yes, "KNOWN: yes")  # (no SOURCE: the line right, not counted)
    assert (got["line"], got["line_right"], got["counted_right"]) == ("yes", True, False)
    got = row(yes, "SOURCE: pages/0002.md:3\nKNOWN: no")
    assert (got["line_right"], got["source_right"], got["counted_right"]) == (False, True, False)
    # (a long line number that is there is counted; one past the page's end is not)
    assert row(far, "SOURCE: pages/0005.md:154\nKNOWN: yes")["counted_right"]
    got = row(far, "SOURCE: pages/0005.md:999\nKNOWN: yes")
    assert (got["source_right"], got["counted_right"]) == (True, False)
    # (the case names its page: another page is the wrong SOURCE)
    assert not row(far, "SOURCE: pages/0001.md:5\nKNOWN: yes")["source_right"]
    got = row(no, "SOURCE: none\nKNOWN: no")
    assert (got["source_right"], got["counted_right"]) == (True, True)
    assert not row(no, "SOURCE: pages/0002.md:5\nKNOWN: no")["source_right"]


def test_an_error_is_never_an_answer_and_a_dry_run_asks_nothing(measure, tmp_path, capsys):
    class Broken:
        async def stream_step(self, *_args, **_more):
            raise RuntimeError("no server")

    out = tmp_path / "r.json"
    assert measure.main([*ARGV, "--out", str(out)], override=Broken()) == 1
    summary = json.loads(out.read_text("utf-8"))["summary"]
    assert len(summary["errors"]) == RUNS and not summary["passed"]
    assert measure.main(["--dry-run", "--limit", "2"]) == 0
    assert "End your answer with two lines: SOURCE: the page" in capsys.readouterr().out
    assert measure.main(["--dry-run", "--ids", "no-such"]) == 2
    with pytest.raises(SystemExit):
        measure.main(["--kind", "openai_compat"])
