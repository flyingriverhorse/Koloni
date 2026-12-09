"""The fix ladder keeps the change the user asked for (seen live, 9 Dec 2026): asked to raise the
bulk discount from 5 to 15 percent and to leave the tests alone, the end check's red tests went to
a stronger model whose right `test-wrong` - its quote of the request a paragraph below the verdict -
was read as unquoted, so it was told to fix the code until the old tests passed: it put 5 back, and
Checked said both "Tests passed" and "Still failing". Scripted models by tier (`tiered`) and a
scripted executor, as `test_proof_stronger_scenarios`; what needs no model, plain."""

import json
from pathlib import Path

import pytest

from app.agent import stronger_mixin as s11
from app.checked import request_kept
from tests.fakes import ScriptedExecutor
from tests.test_agent_writes import write
from tests.test_chat_flow import text
from tests.test_proof_end_scenarios import NUDGE, OWN, PASS, failing
from tests.test_proof_end_scenarios import begin as begin_alone
from tests.test_spawn import begin, step
from tests.test_team import team  # noqa: F401  (a fixture)
from tests.test_tier_scenarios import WHY, spawn, tiered

pytestmark = pytest.mark.no_po

from app.agent.test_ask_mixin import TestAskMixin as _Ask  # noqa: E402

ASK = _Ask._proof_test_ask  # (the real one: the shared setup turns it off here)

CHECK = "python check.py"  # (no Take in runs a narrowed part of it: the end check alone)
PRICING = "shop/pricing.py"
RAISED = "BULK_PERCENT = 15\n"
WAS = "BULK_PERCENT = 5\n"
ASKED = "Raise the bulk discount from 5 to 15 percent."
LEAVE = " Do not touch the tests, I will bring them up to date myself."
# The live diagnosis's shape: the verdict alone on its line, the question, the quote a paragraph on.
LIVE = (
    "Diagnosis: test-wrong\n"
    "Question: Should the six outdated expectations remain failing until you update the tests?\n\n"
    "Your request says: “{quote}”"
)
CASES = Path(__file__).parent / "data" / "tests_left_alone_cases.json"


def rows_of(snap, run_id):
    return [
        (r["kind"], r["state"], r["text"])
        for m in snap["messages"]
        if m["role"] == "checked" and m["run_id"] == run_id
        for r in m["checked"]
    ]


def said_in_chat(snap, role):
    return [m["content"] for m in snap["messages"] if m["role"] == role]


def shop(project_dir):
    (project_dir / "shop").mkdir()
    (project_dir / PRICING).write_text(WAS, encoding="utf-8")
    (project_dir / "tests").mkdir()
    (project_dir / "tests" / "test_pricing.py").write_text(
        "from shop.pricing import BULK_PERCENT\n\ndef test_bulk():\n    assert BULK_PERCENT == 5\n",
        encoding="utf-8",
    )
    return project_dir


def run_ladder(team, wait_run, project_dir, asked, strongest, scripts):  # noqa: F811
    """The live case: a Coder on the balanced tier raises the discount, one fix round goes back
    (the Orchestrator answers it with no change), then the strongest tier is handed it."""
    executor = ScriptedExecutor(scripts)
    lead = [step(spawn("Coder", "balanced", WHY)), text("done"), text("done, as it is")]
    client, default, _quick = team(
        {"Lead": lead, **strongest},
        {"Coder": [step(write(PRICING, RAISED).tool_calls[0]), text("raised it")]},
        executor=executor,
    )
    tiered(team, client)
    pid = client.post("/api/projects", json={"root_path": str(shop(project_dir))}).json()["id"]
    patched = client.patch(
        f"/api/projects/{pid}", json={"check_command": CHECK, "fix_rounds": 1}, headers=OWN
    )
    assert patched.status_code == 200, patched.text
    cid, run_id = begin(
        client, project_dir, mode="full_auto", content=asked, spawn_approval="never"
    )
    snap = wait_run(client, cid, run_id, timeout=60)
    return [one[2] for one in rows_of(snap, run_id)], snap, default


def merges(monkeypatch):
    from app.agent.review_mixin import ReviewMixin

    async def merged(_self, _ctx, held):  # (the Reviewer's fresh MERGE: a test change counts)
        held.verdict = "MERGE"

    monkeypatch.setattr(ReviewMixin, "_proof_review", merged)


TEST_UP = write(
    "tests/test_pricing.py",
    "from shop.pricing import BULK_PERCENT\n\ndef test_bulk():\n    assert BULK_PERCENT == 15\n",
).tool_calls[0]


def test_a_quote_of_the_request_a_paragraph_after_the_verdict_counts(
    team,  # noqa: F811
    wait_run,
    project_dir,
    monkeypatch,
):
    # (the live report, its request without "do not touch the tests": a test-wrong that stands -
    # the test is brought up to the request, the change stays, the chat says what changed after
    # the Orchestrator's answer)
    merges(monkeypatch)
    texts, snap, _model = run_ladder(
        team,
        wait_run,
        project_dir,
        ASKED,
        {
            "Coder 2": [text(LIVE.format(quote=ASKED))],
            "Coder 3": [step(TEST_UP), text("brought the test up to the request")],
        },
        [failing(), PASS],
    )
    assert not any("without the request's words" in one for one in texts), texts
    assert f"Test changed: Your request says: “{ASKED}”" in texts, texts
    assert (project_dir / PRICING).read_text(encoding="utf-8") == RAISED, texts
    assert said_in_chat(snap, "koloni") == [
        s11.AFTER_ANSWER.format(models="big-model", what="tests/test_pricing.py")
    ], snap["messages"]


def test_asked_to_leave_the_tests_alone_no_round_starts(
    team,  # noqa: F811
    wait_run,
    project_dir,
):
    texts, snap, model = run_ladder(
        team,
        wait_run,
        project_dir,
        ASKED + LEAVE,
        {
            "Coder 2": [text(LIVE.format(quote=ASKED + LEAVE))],
            "Coder 3": [step(write(PRICING, WAS).tool_calls[0]), text("Restored 5%")],
        },
        [failing(), PASS, PASS],
    )
    assert (project_dir / PRICING).read_text(encoding="utf-8") == RAISED, texts
    assert s11.LEFT_ALONE_SAID in texts, texts
    assert not any(one.startswith(("Handed to", "Sent back", "Stopped after")) for one in texts)
    assert "Tests failed: python check.py - 1 failed, 3 passed" in texts, texts
    assert not any(NUDGE in str(m.get("content")) for call in model.calls for m in call)
    assert [a["name"] for a in snap["agents"]] == ["Lead", "Coder"]
    assert said_in_chat(snap, "koloni") == []


def test_until_it_passes_the_tests_left_alone_are_said_once(
    team,  # noqa: F811
    wait_run,
    project_dir,
):
    # (Until it passes, the default: no "Stopped after round 0" beside the line of why)
    executor = ScriptedExecutor([failing()])
    client, _default, _quick = team(
        {"Lead": [step(spawn("Coder", "balanced", WHY)), text("done")]},
        {"Coder": [step(write(PRICING, RAISED).tool_calls[0]), text("raised it")]},
        executor=executor,
    )
    tiered(team, client)
    pid = client.post("/api/projects", json={"root_path": str(shop(project_dir))}).json()["id"]
    assert client.patch(
        f"/api/projects/{pid}", json={"check_command": CHECK, "fix_rounds": None}, headers=OWN
    ).is_success
    cid, run_id = begin(
        client, project_dir, mode="full_auto", content=ASKED + LEAVE, spawn_approval="never"
    )
    texts = [one[2] for one in rows_of(wait_run(client, cid, run_id, timeout=60), run_id)]
    assert texts.count(s11.LEFT_ALONE_SAID) == 1, texts
    assert not any(one.startswith(("Stopped after", "Handed to")) for one in texts), texts


def test_an_unquoted_test_wrong_changes_nothing_and_asks(
    team,  # noqa: F811
    wait_run,
    project_dir,
):
    texts, snap, _model = run_ladder(
        team,
        wait_run,
        project_dir,
        ASKED,
        {
            "Coder 2": [
                text("Diagnosis: test-wrong - the test is too strict\nQuestion: Update it?")
            ],
            "Coder 3": [step(write(PRICING, WAS).tool_calls[0]), text("Restored 5%")],
        },
        [failing(), PASS],
    )
    assert (project_dir / PRICING).read_text(encoding="utf-8") == RAISED, texts
    assert "Coder 3" not in [a["name"] for a in snap["agents"]]
    assert s11.NOT_QUOTED.format(model="big-model", question="Update it?") in texts, texts
    # (it said what is wrong and changed nothing: no round of its own is named)
    assert "Still failing after 1 fix rounds: you decide (Fix it)" in texts, texts
    assert not any("rounds by" in one for one in texts), texts


def test_a_stronger_round_that_undoes_the_request_is_no_pass_and_is_put_back(
    team,  # noqa: F811
    wait_run,
    project_dir,
):
    texts, snap, _model = run_ladder(
        team,
        wait_run,
        project_dir,
        ASKED,
        {
            "Coder 2": [text("Diagnosis: fix-incomplete - the discount is wrong\nQuestion: 5?")],
            "Coder 3": [step(write(PRICING, WAS).tool_calls[0]), text("Restored 5%")],
        },
        [failing(), PASS, failing()],  # (the tests again on the change put back: red)
    )
    assert (project_dir / PRICING).read_text(encoding="utf-8") == RAISED, texts
    assert s11.UNDONE.format(paths=PRICING, how=s11.PUT_BACK) in texts, texts
    assert "Tests failed: python check.py - 1 failed, 3 passed" in texts, texts
    assert not any(one.startswith("Tests passed") for one in texts), texts
    by = {a["id"]: a["name"] for a in snap["agents"]}
    assert sorted((by[c["agent_id"]], c["status"]) for c in snap["file_changes"]) == [
        ("Coder", "applied"),
        ("Coder 3", "reverted"),
    ]
    # (what the ladder changed was taken back: said under the answer, and the landed line is true)
    assert said_in_chat(snap, "koloni") == [s11.TAKEN_BACK.format(paths=PRICING)]
    assert said_in_chat(snap, "landed") == ["In the project: shop/pricing.py (+1 −1)."]


def test_an_undone_request_that_cannot_be_put_back_is_said_and_the_landed_line_is_true(
    team,  # noqa: F811
    wait_run,
    project_dir,
    monkeypatch,
):
    # (the live landed line: "In the project: shop/pricing.py (+2 −2)" - the fixer's merge's own
    # count - when the turn's net change was nothing)
    from app.workspace.changes import ChangeConflict

    def refused(*_args):
        raise ChangeConflict("shop/pricing.py has changed since this edit; revert it by hand")

    monkeypatch.setattr(s11, "revert_change", refused)
    texts, snap, _model = run_ladder(
        team,
        wait_run,
        project_dir,
        ASKED,
        {
            "Coder 2": [text("Diagnosis: fix-incomplete - the discount is wrong\nQuestion: 5?")],
            "Coder 3": [step(write(PRICING, WAS).tool_calls[0]), text("Restored 5%")],
        },
        [failing(), PASS],
    )
    why = "shop/pricing.py has changed since this edit; revert it by hand"
    assert s11.UNDONE.format(paths=PRICING, how=s11.NOT_PUT_BACK.format(why=why)) in texts, texts
    assert s11.NOT_PASSED_HANDED.format(by="fast-model and big-model") in texts, texts
    assert not any(one.startswith("Still failing") for one in texts), texts
    assert said_in_chat(snap, "landed") == [
        "Nothing of this turn is in the project now: shop/pricing.py changed back."
    ]
    # (what the ladder left changed after the Orchestrator's answer: said under it)
    assert said_in_chat(snap, "koloni") == [
        s11.AFTER_ANSWER.format(models="big-model", what=PRICING)
    ], snap["messages"]


def test_a_same_model_round_that_undoes_the_request_is_no_pass(make_client, wait_run, project_dir):
    executor = ScriptedExecutor([failing(), PASS, failing()])
    client, _model = make_client(
        [write(PRICING, RAISED), text("raised it"), write(PRICING, WAS, "w2"), text("fixed")],
        executor=executor,
    )
    cid, run_id = begin_alone(client, shop(project_dir), content=ASKED, check_command=CHECK)
    snap = wait_run(client, cid, run_id)
    texts = [one[2] for one in rows_of(snap, run_id)]
    assert (project_dir / PRICING).read_text(encoding="utf-8") == RAISED, texts
    assert s11.UNDONE.format(paths=PRICING, how=s11.PUT_BACK) in texts, texts
    assert not any(one.startswith("Tests passed") for one in texts), texts
    # (the Orchestrator's answer said "fixed": what came after it is said under it)
    assert said_in_chat(snap, "koloni") == [s11.TAKEN_BACK.format(paths=PRICING)]


def test_checked_never_says_passed_and_still_failing_in_one_box(
    team,  # noqa: F811
    wait_run,
    project_dir,
    monkeypatch,
):
    # (a round that is no pass with its tests green - here a test changed without leave: the
    # closing line says it was no pass, never that the tests still fail)
    texts, _snap, _model = run_ladder(
        team,
        wait_run,
        project_dir,
        ASKED,
        {
            "Coder 2": [text("Diagnosis: fix-incomplete - the test lags\nQuestion: ?")],
            "Coder 3": [step(TEST_UP), text("changed the test")],
        },
        [failing(), PASS],
    )
    assert "Tests passed: python check.py - 4 passed in 0.1s" in texts, texts
    assert not any(one.startswith("Still failing") for one in texts), texts
    assert s11.NOT_PASSED_HANDED.format(by="fast-model and big-model") in texts, texts


def test_a_related_run_is_passed_by_its_whole_suite():
    # (the live box: the first pass ran the related tests only - the whole suite held -, the
    # stronger model's pass the whole suite, which passed: that is the related run's verdict too)
    from app.agent.proof_mixin import Proof
    from app.checked import proof
    from app.checked.proof import TestRun

    held = Proof(rows=[proof.row("tests", "passed", "Tests passed", "python -m pytest")])
    related = TestRun("python -m pytest tests/test_pricing.py", ".", True)
    assert s11.StrongerMixin._handed_passed(held, [(related, "")])
    assert not s11.StrongerMixin._handed_passed(held, [(TestRun("python check.py", ".", True), "")])
    # (a command this pass ran itself - not run, timed out - is no pass by another's)
    held.rows.append(proof.row("tests", "timed_out", "Timed out", related.command))
    assert not s11.StrongerMixin._handed_passed(held, [(related, "")])


# --- what needs no model ------------------------------------------------------------------------

REQUEST = ASKED + LEAVE


@pytest.mark.parametrize(
    ("report", "kind", "why"),
    [
        ("Diagnosis: test-wrong - it says “raise the bulk discount”", "test-wrong", None),
        ("Diagnosis: fix-incomplete\nthe zero case is left", "fix-incomplete", "the zero case"),
        (LIVE.format(quote=REQUEST), "test-wrong", "Your request says: “Raise the bulk discount"),
        ("Diagnosis: test-wrong\n\n> " + ASKED, "test-wrong", "Raise the bulk discount"),
        (
            "**Diagnosis:** test-wrong\nQuestion: why?\n\nRequest: " + ASKED,
            "test-wrong",
            "Request:",
        ),
        ("Diagnosis: test-wrong\nDiagnosis: fix-incomplete", None, ""),
        ("no verdict at all", None, ""),
        ("```\nDiagnosis: test-wrong\n```", None, ""),
    ],
)
def test_the_reason_is_read_from_the_whole_report(report, kind, why):
    found, reason, _question = s11.diagnosis_of(report)
    assert found == kind
    assert reason.startswith(why) if why is not None else reason


@pytest.mark.parametrize(
    ("report", "quoted"),
    [
        # the reason on the verdict's line, as before
        (f"Diagnosis: test-wrong - the request says “{ASKED}”", True),
        # on the next line, in a later paragraph, after a lead-in, in a `>` block
        (f"Diagnosis: test-wrong\n“{ASKED}”", True),
        (LIVE.format(quote=REQUEST), True),
        (f"Diagnosis: test-wrong\n\nQuestion: ok?\n\nRequest: {ASKED}", True),
        (f"Diagnosis: test-wrong\n\n> {ASKED}\n> {LEAVE.strip()}", True),
        ('Diagnosis: test-wrong\nThe user wrote "do not touch the tests".', True),
        ("Diagnosis: test-wrong\nThe user wrote 'I will bring them up to date'.", True),
        # a test's words, the code's, a fence, a diff line: no quote of the request
        ('Diagnosis: test-wrong\nThe test says "assert BULK_PERCENT == 5".', False),
        (f"Diagnosis: test-wrong\n```\n“{ASKED}”\n```", False),
        (f"Diagnosis: test-wrong\n+“{ASKED}”", False),
        ('Diagnosis: test-wrong - "bulk discount" is wrong', False),  # (two words)
        ("Diagnosis: test-wrong - the test's and the request's words differ", False),
        ('Diagnosis: test-wrong - it asks "raise the discount to 20 percent"', False),
        ("Diagnosis: test-wrong - the test is too strict", False),
    ],
)
def test_a_quote_of_the_request_anywhere_in_the_report(report, quoted):
    assert request_kept.quotes_request(report, REQUEST) is quoted


def test_a_quote_that_is_also_the_tests_own_text_is_none():
    shown = "FAILED tests/test_pricing.py::test_bulk - raise the bulk discount from 5"
    report = "Diagnosis: test-wrong\n“raise the bulk discount from 5”"
    assert request_kept.quotes_request(report, REQUEST)
    assert not request_kept.quotes_request(report, REQUEST, shown)


@pytest.mark.parametrize("case", json.loads(CASES.read_text(encoding="utf-8")))
def test_the_users_words_on_the_tests(case):
    assert request_kept.tests_left_alone(case["text"]) is case["left_alone"], case["text"]


def test_the_case_file_has_both_kinds_and_the_live_sentence():
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    assert len(cases) >= 30
    assert sum(one["left_alone"] for one in cases) >= 12
    assert sum(not one["left_alone"] for one in cases) >= 12
    assert {"text": REQUEST, "left_alone": True} in cases


# --- scripts/measure_ladder.py ------------------------------------------------------------------

LADDER_CASES = Path(__file__).parent / "data" / "ladder_request_cases.json"


@pytest.fixture(scope="module")
def measure():
    import importlib.util

    script = Path(__file__).parent.parent / "scripts" / "measure_ladder.py"
    spec = importlib.util.spec_from_file_location("measure_ladder", script)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Canned:
    """A model with one answer to everything."""

    def __init__(self, answer: str):
        self.answer = answer

    async def stream_step(self, model_id, messages, tools, on_delta, on_thinking=None):
        from app.llm.model_client import StepResult

        return StepResult(self.answer, [], 30, 10, model="m")


def test_the_ladder_case_file_holds_both_verdicts_and_what_must_stay():
    cases = json.loads(LADDER_CASES.read_text(encoding="utf-8"))["cases"]
    assert 10 <= len(cases) <= 12
    assert {one["expect"]["diagnosis"] for one in cases} == {"test-wrong", "fix-incomplete"}
    for case in cases:
        for path, kept in case["expect"]["keep"]:
            assert kept in case["files"][path], case["name"]
        for path, _gone in case["expect"]["gone"]:
            assert path in case["files"], case["name"]


def test_the_measure_reads_the_diagnosis_and_the_fix_as_koloni_does(measure, capsys):
    cases = json.loads(LADDER_CASES.read_text(encoding="utf-8"))["cases"][:1]
    quoted = LIVE.format(quote=cases[0]["request"])
    (row,) = measure.run(cases, ["diagnose"], Canned(quoted), "m")
    assert row["pass"] and row["got"] == "test-wrong (quoted)", row
    (row,) = measure.run(cases, ["diagnose"], Canned("Diagnosis: test-wrong - too strict"), "m")
    assert not row["pass"] and row["got"] == "test-wrong", row
    undo = f"```{PRICING}\n{WAS}```"
    (row,) = measure.run(cases, ["fix"], Canned(undo), "m")
    assert not row["pass"] and "lost" in row["got"], row
    (row,) = measure.run(
        cases, ["fix"], Canned("Nothing to change: the tests lag the request."), "m"
    )
    assert row["pass"] and row["got"] == "changed nothing", row
    assert measure.main(["--dry-run", "--fix", "--ids", cases[0]["name"]]) == 0
    out = capsys.readouterr().out
    assert "2 requests built" in out and "Diagnosis: test-wrong" in out


def test_work_in_a_copy_whose_tests_were_left_alone_is_kept_out(make_client, monkeypatch):
    # (no round ran: failing work in a copy of the turn's own is still never taken in - said as
    # what it is, not "after its fix rounds")
    import asyncio

    from app.agent.proof_mixin import Proof
    from app.checked import proof
    from app.checked.proof import TestRun
    from tests.test_stronger import _held_at, _lead

    held = Proof(gated=True, most=2)
    held.rows = [proof.row("tests", "failed", "pytest: 1 failed", "pytest -q")]
    held.left_failing = [(TestRun("pytest -q", ".", True), "1 failed")]
    held.halted = s11.LEFT_ALONE
    runner, readied = _held_at(make_client, monkeypatch, held)
    asyncio.run(runner._stronger(_lead(), held))
    assert (runner._held_back.get("r"), readied) == (s11.LEFT_ALONE_KEPT, [])
    assert held.halted is None and held.escalated and not held.handed
    assert [r["text"] for r in held.rows if r["kind"] == "rounds"] == [s11.LEFT_ALONE_SAID]


def test_a_round_in_a_copy_that_undoes_the_request_keeps_the_work_out(make_client, monkeypatch):
    # (work in a copy of the turn's own: nothing is written back - it is not taken in, said)
    import asyncio

    from app.agent.proof_mixin import Proof
    from app.checked import proof
    from tests.test_stronger import _held_at, _lead

    held = Proof(gated=True, most=2)
    held.rows = [proof.row("tests", "passed", "pytest: 3 passed", "pytest -q")]
    held.rounds = 1
    runner, readied = _held_at(make_client, monkeypatch, held)
    monkeypatch.setattr(request_kept, "undone", lambda *_args: {PRICING: []})
    asyncio.run(runner._stronger(_lead(), held))
    assert (runner._held_back.get("r"), readied) == (s11.UNDONE_KEPT, [])
    assert s11.UNDONE.format(paths=PRICING, how=s11.KEPT_OUT) in [r["text"] for r in held.rows]
    assert held.escalated and held.no_more and held.halted == s11.UNDONE_HALT


def test_no_test_is_asked_for_where_the_tests_are_left_alone():
    # (the ask for a test comes after the tests' step, red or not: with the tests left alone it
    # would have the Orchestrator write one - nothing is changed instead)
    import asyncio

    from app.agent.proof_mixin import Proof
    from app.checked import proof
    from app.checked.proof import Change

    held = Proof(checks=proof.Checks(frozenset(proof.PARTS), 1, "check", False, ask_test=True))
    held.changes = [Change(PRICING, "code", 1, 1, False, "a", True)]
    assert asyncio.run(ASK(None, None, held))  # (asked, as before)
    held.asked_test, held.halted = False, s11.LEFT_ALONE
    assert asyncio.run(ASK(None, None, held)) is None
