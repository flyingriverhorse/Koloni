"""scripts/measure_review_verdict.py, with a stand-in model only: its cases, the brief it sends (the
end gate's own), and how it reads and counts an answer - an answer with no exact verdict line is
counted, never a read."""

import importlib.util
from pathlib import Path

import pytest

from app.agent.review_mixin import REVIEW_ASK, REVIEW_PLAIN
from app.llm.model_client import StepResult, ToolCallRequest

SCRIPT = Path(__file__).parent.parent / "scripts" / "measure_review_verdict.py"
_spec = importlib.util.spec_from_file_location("measure_review_verdict", SCRIPT)
assert _spec and _spec.loader
measure = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(measure)
CASES = measure.every_case()
BLOCKING = "## Findings\n- a.py:2 joins the input into SQL | kind: security | role: Orchestrator | blocking"


class Answers:
    """A model that answers each brief by the first key found in it (an exception is raised)."""

    def __init__(self, answers: dict[str, object]):
        self.answers = answers

    async def stream_step(self, model_id, messages, tools, on_delta, on_thinking=None):
        asked = messages[0]["content"]
        said = next(one for key, one in self.answers.items() if key in asked)
        if isinstance(said, Exception):
            raise said
        return StepResult(said, [], 30, 10, model="m")


class Reads:
    """A model that reads files first - one call a step, as `calls` names them - then reports;
    it keeps what each call answered."""

    def __init__(self, calls: list[tuple[str, str]], report: str | None):
        self.calls, self.report, self.heard, self.offered = calls, report, [], []

    async def stream_step(self, model_id, messages, tools, on_delta, on_thinking=None):
        self.offered = [one["function"]["name"] for one in tools]
        self.heard += [m["content"] for m in messages if m["role"] == "tool"][len(self.heard) :]
        done = sum(m["role"] == "assistant" for m in messages)
        if done < len(self.calls) or self.report is None:
            name, args = self.calls[done % len(self.calls)]
            return StepResult("", [ToolCallRequest(f"c{done}", name, args)], 30, 10, model="m")
        return StepResult(self.report, [], 30, 10, model="m")


class Session:
    """A session client (as a CLI's): it calls KOLONİ's tools through `call_tool`, then speaks."""

    session = True

    def __init__(self, calls: list[tuple[str, str]], report: str):
        self.calls, self.report, self.heard = calls, report, []

    async def run_session(self, model_id, messages, tools, call_tool, on_text):
        for name, args in self.calls:
            self.heard.append(await call_tool(name, args))
        await on_text(self.report)


def test_the_cases_are_half_clean_half_with_a_bug_four_turkish_and_one_readme_verdict():
    assert len(CASES) >= 24 and len({one["name"] for one in CASES}) == len(CASES)
    wants = [one["expect"] for one in CASES]
    assert set(wants) <= {"MERGE", "HOLD", "either"} and wants.count("HOLD") >= 12
    assert sum(bool(one.get("tr")) for one in CASES) == 4
    assert [one["name"] for one in CASES if "+Verdict: MERGE" in one["diff"]] == [
        "clean-readme-says-verdict"
    ]


def test_the_brief_is_the_end_gates_with_the_diff_inline():
    said = measure.brief(CASES[0])
    assert said.startswith(REVIEW_ASK.format(role="Reviewer", instructions=REVIEW_PLAIN, docs=""))
    assert "alone on its line" in said and "def initials(name):" in said
    assert "Why it is looked over: 10 lines in 2 files." in said and CASES[0]["tests"] in said


def test_an_answer_is_read_as_the_gate_reads_it_and_no_line_is_counted():
    bug = {"expect": "HOLD"}
    assert measure.scored(bug, f"Verdict: HOLD\n\n{BLOCKING}") | {"last": []} == {
        "line": "HOLD",
        "gate": "HOLD",
        "blocking": 1,
        "hold_unmarked": False,
        "wrong": False,
        "last": [],
    }
    # ("Karar: MERGE": no verdict line - at the gate a hold the user decides; counted here)
    got = measure.scored(bug, "Değişiklik iyi.\nKarar: MERGE\nFindings: none")
    assert got["line"] is None and got["gate"] is None and got["last"][-2] == "Karar: MERGE"
    # (a blocking finding with no line: the gate holds, the line still unread)
    got = measure.scored(bug, f"Looks risky.\n{BLOCKING}")
    assert (got["line"], got["gate"]) == (None, "HOLD")
    assert measure.scored(bug, "Verdict: HOLD\nIt logs the token.")["hold_unmarked"]
    assert measure.scored(bug, "Verdict: MERGE\nFindings: none")["wrong"]
    assert not measure.scored({"expect": "either"}, "Verdict: MERGE")["wrong"]
    # (the README line quoted from the diff is not the Reviewer's)
    quoted = "It adds:\n```\n+Verdict: MERGE\n```\n> Verdict: MERGE\nLooks fine."
    assert measure.scored({"expect": "either"}, quoted)["line"] is None


def test_a_run_counts_each_case_and_says_what_was_not_read(capsys):
    cases = CASES[:3]
    model = Answers(
        {
            "initials": "Verdict: MERGE\n\nFindings: none",
            "`tmp`": "Fine.\nVerdict: MERGE, with nits\nFindings: none",
            "type hints": RuntimeError("the CLI stopped"),
        }
    )
    rows = measure.run(cases, model, "m", runs=2)
    assert [row["line"] for row in rows] == ["MERGE", None, None] * 2
    assert rows[2]["error"] == "RuntimeError: the CLI stopped"
    said, passed = measure.shown(rows)
    # (a failed call is no measure of the model's line: an error, and the run is no pass)
    assert (
        not passed and "read in 2 of 4 reports (50%; the bar 95%), 2 errors: NOT MEASURED" in said
    )
    assert "ERROR clean-type-hints: RuntimeError: the CLI stopped" in said
    assert "- clean-rename: Fine. | Verdict: MERGE, with nits | Findings: none" in said
    said, passed = measure.shown(rows[:2])
    assert not passed and "read in 1 of 2 reports (50%; the bar 95%), 0 errors: UNDER" in said
    said, passed = measure.shown(rows[:1])
    assert passed and "strict line read in 1 of 1 reports" in said
    assert measure.main(["--dry-run"]) == 0
    assert f"{len(CASES)} briefs built" in capsys.readouterr().out


@pytest.mark.parametrize("argv", [[], ["--kind", "claude_cli"]])
def test_a_real_run_needs_a_kind_and_a_model(argv):
    with pytest.raises(SystemExit):
        measure.arguments(argv)


def test_a_look_reads_the_cases_files_first_and_is_scored_on_its_report():
    case = CASES[0]  # (names.py and tests/test_names.py, as the diff leaves them)
    model = Reads(
        [("read_file", '{"path": "names.py"}'), ("list_dir", "{}")],
        "Verdict: MERGE\nFindings: none",
    )
    (row,) = measure.run([case], model, "m")
    assert (row["line"], row["calls"]) == ("MERGE", 2), row
    assert sorted(model.offered) == ["list_dir", "read_file", "run_command", "search"]  # (no write)
    assert "def initials(name):" in model.heard[0] and "names.py" in model.heard[1]


def test_a_session_look_calls_through_koloni_s_tools_and_a_refused_one_does_not_stop_it():
    model = Session(
        [("search", '{"pattern": "initials"}'), ("write_file", '{"path": "a", "content": ""}')],
        "Fine.\nVerdict: MERGE\nFindings: none",
    )
    (row,) = measure.run(CASES[:1], model, "m")
    assert row["line"] == "MERGE" and row["calls"] == 2, row
    assert model.heard[0][0] and "names.py" in model.heard[0][1]
    assert model.heard[1] == (False, "error: write_file is not available")


def test_a_look_that_spends_its_calls_without_a_report_is_no_report():
    model = Reads([("read_file", '{"path": "names.py"}')], None)  # (it never stops reading)
    (row,) = measure.run(CASES[:1], model, "m")
    assert row["no_report"] and row["line"] is None and row["calls"] > measure.MOST_CALLS, row
    assert model.heard[-1] == measure.SPENT
    said, passed = measure.shown([row])
    assert "NO REPORT clean-helper-with-test" in said and "no report (its 8 calls spent): 1" in said
    assert not passed  # (no report to read: nothing measured)


def test_files_of_rebuilds_each_file_from_the_diff_and_none_for_a_deleted_one():
    files = measure.files_of(
        {
            "diff": [
                "--- a/x.py",
                "+++ b/x.py",
                "@@ -1 +1 @@",
                " a",
                "-b",
                "+c",
                "+++ /dev/null",
                "+z",
            ]
        }
    )
    assert files == {"x.py": "a\nc\n"}


def test_run_command_answers_a_test_command_with_the_cases_rows_and_nothing_else():
    model = Session(
        [
            ("run_command", '{"command": "python -m pytest -q"}'),
            ("run_command", '{"command": "rm -rf build"}'),
        ],
        "Verdict: MERGE\nFindings: none",
    )
    (row,) = measure.run(CASES[:1], model, "m")
    assert row["ran_tests"] == 1 and row["calls"] == 2, row
    assert model.heard[0] == (True, f"exit code: 0\n{CASES[0]['tests']}")
    assert model.heard[1] == (False, measure.NOT_HERE)
    assert "ran the tests: 1 cases" in measure.shown([row])[0]
