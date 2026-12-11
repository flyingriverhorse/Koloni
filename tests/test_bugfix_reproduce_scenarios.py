"""The ready Bugfix's two steps, as a tester met them (10 Dec 2026): Reproduce it with a failing
test, then Fix it. A failing test on record opens Fix it; a Debugger that fixed the bug too in its
step (red, then green) goes on to Fix it, which checks that fix; one that showed no failing test
asks the user - Go on to Fix it, Ask for changes, Stop - before the work is ever called ready. No
row says "ready" with a step still to come."""

from types import SimpleNamespace

import pytest

from app.agent import reproduce_step
from app.agent.words import FIX_IN, NOT_ITS_TEST, NOT_REPRODUCED
from app.teams import recipe_run
from app.teams.recipe_run import BY_YOU
from app.teams.roles import Door, closed
from tests.fakes import Script, ScriptedExecutor
from tests.test_agent_commands import cmd
from tests.test_chat_flow import text
from tests.test_chat_teams_scenarios import OWN
from tests.test_claim_scenarios import write
from tests.test_parallel import until
from tests.test_recipe_cost_scenarios import THIN, fixed
from tests.test_recipe_proof_scenarios import (
    FAILED,
    PASSED,
    PYTEST,
    REPRO,
    agent,
    bugfix_run,
    opened,
    ran_tests,
    scripts,
)
from tests.test_recipe_run_scenarios import READY, answer, asked, by_call, row, strip
from tests.test_spawn import step

GREEN = Script(["1 passed\n"], exit_code=0)
TEST = "tests/test_repro.py"
RUN = f"{PYTEST} {TEST}"
NOT_SHOWN = f"Not checked: {NOT_ITS_TEST.format(files=TEST)}"
ALL_DONE = [("reproduce", "done", 0), ("fix", "done", 0), ("end", "done", 0)]


def bugfix(make_client, project_dir, debugger, runs, mode="full_auto", lead=None):
    client, _model = make_client(
        {"Lead": lead or [*THIN, text("done again")], "Debugger": debugger, "Coder": fixed()},
        executor=ScriptedExecutor(runs),
    )
    cid, run_id = bugfix_run(client, project_dir, mode=mode, ready=True)
    return client, cid, run_id


def passing(id="kr"):
    """A Debugger whose test passes: no bug shown."""
    return [step(write(TEST, "def test_calc(): pass\n", "wr")), cmd(RUN, id), text("It passes.")]


def approving(client, cid, there):
    """Each command asked approved (not Full auto), till `there` holds of the run."""
    while True:
        snap = until(
            client,
            cid,
            lambda s: there(s) or [c for c in s["commands"] if c["status"] == "proposed"],
        )
        if there(snap):
            return snap
        for ran in [c for c in snap["commands"] if c["status"] == "proposed"]:
            approved = client.post(
                f"/api/commands/{ran['id']}/approve", json={"remember": False}, headers=OWN
            )
            assert approved.status_code == 200, approved.text


def card_at_reproduce(client, cid):
    """Its own commands approved, the reproduce step's card."""
    return approving(client, cid, lambda s: asked(s) and "Go on" in asked(s)["options"])


def test_a_failing_test_on_record_opens_fix_it(make_client, wait_run, project_dir):
    # (a) - so it was before: the Debugger's own test fails, Fix it's Coder makes it pass.
    debugger = [step(write(TEST, "def test_calc(): 1 / 0\n", "wr")), cmd(RUN, "kr"), text("ok")]
    client, cid, run_id = bugfix(make_client, project_dir, debugger, [REPRO])
    snap = wait_run(client, cid, run_id)
    assert opened(snap) == ["Debugger", "Coder"], by_call(snap)
    assert (row(snap)["status"], strip(row(snap))) == ("in", ALL_DONE), row(snap)


def test_a_debugger_that_fixed_it_too_goes_on_to_fix_it_which_checks_it(
    make_client, wait_run, project_dir
):
    # (b) Red, then its fix, then green - in its step: the red run stays shown (before, the green
    # one cleared it, the row stopped "ready, not checked" at Reproduce and Fix it never opened).
    debugger = [
        step(write(TEST, "def test_calc(): 1 / 0\n", "wr")),
        cmd(RUN, "kr"),
        step(write("calc.py", "def calc(x):\n    return 0\n", "wf")),
        cmd(RUN, "kr2"),
        text("Reproduced and fixed."),
    ]
    client, cid, run_id = bugfix(make_client, project_dir, debugger, [REPRO, GREEN])
    snap = wait_run(client, cid, run_id)
    assert opened(snap) == ["Debugger", "Coder"], by_call(snap)
    assert not [f for f in agent(snap, "Debugger")["findings"] or [] if f["blocking"]], snap[
        "agents"
    ]
    # Fix it is told the fix may be in: it checks it, as its own.
    assert FIX_IN.format(files="calc.py") in agent(snap, "Coder")["task"]
    assert FIX_IN.split("{")[0] not in agent(snap, "Debugger")["task"]
    assert (row(snap)["status"], strip(row(snap))) == ("in", ALL_DONE), row(snap)


def test_no_failing_test_asks_before_fix_it_and_go_on_opens_it(make_client, wait_run, project_dir):
    # (c) Its test passed: no bug shown - the user is asked with Fix it still to come, not
    # "Ready for you" with Take in.
    client, cid, run_id = bugfix(make_client, project_dir, passing(), [GREEN], mode="auto_edit")
    snap = card_at_reproduce(client, cid)
    card = asked(snap)
    assert card["options"] == ["Go on", "Ask for changes", "Stop"], card
    assert card["question"] == (
        f"Backend / API: Reproduce it with a failing test is done - {NOT_ITS_TEST.format(files=TEST)}"
        ". Go on to Fix it with the Bugfix recipe?"
    )
    state = row(snap)
    assert state["status"] == "running" and strip(state) == [
        ("reproduce", "now", 0),
        ("fix", "next", 0),
        ("end", "next", 0),
    ], state
    answer(client, card, "Go on")
    snap = until(client, cid, lambda s: asked(s) and READY in asked(s)["question"])
    assert opened(snap) == ["Debugger", "Coder"], by_call(snap)
    # (At its end the user still hears no bug was shown.)
    assert (row(snap)["status"], row(snap)["why"]) == ("ready", NOT_SHOWN), row(snap)
    assert "Take in" in asked(snap)["options"], asked(snap)
    answer(client, asked(snap), "Take in")
    snap = wait_run(client, cid, run_id)
    assert (row(snap)["status"], strip(row(snap))) == ("in", ALL_DONE), row(snap)


def test_no_failing_test_and_stop_ends_the_run_there(make_client, wait_run, project_dir):
    client, cid, run_id = bugfix(make_client, project_dir, passing(), [GREEN], mode="auto_edit")
    snap = card_at_reproduce(client, cid)
    answer(client, asked(snap), "Stop")
    snap = wait_run(client, cid, run_id)
    assert opened(snap) == ["Debugger"], by_call(snap)
    assert (row(snap)["status"], row(snap)["why"]) == ("stopped", BY_YOU), row(snap)


def test_at_full_auto_the_orchestrator_may_go_on_but_the_work_is_not_taken_in_unasked(
    make_client, wait_run, project_dir
):
    # (By the user's Full auto the Orchestrator answers the card - its word on record; with no bug
    # shown, Ready for you still asks the user.)
    lead = [THIN[0], text('{"answer": "Go on", "why": "the fix is asked for"}'), *THIN[1:]]
    client, cid, _run_id = bugfix(make_client, project_dir, passing(), [GREEN], lead=lead)
    snap = until(client, cid, lambda s: asked(s) and READY in asked(s)["question"])
    assert opened(snap) == ["Debugger", "Coder"], by_call(snap)
    assert (row(snap)["status"], row(snap)["why"]) == ("ready", NOT_SHOWN), row(snap)


def test_a_row_with_no_step_open_tells_no_role_to_open():
    # (Seen live: "the Bugfix recipe ... is ready: the Debugger role is not one of its roles now -
    # open the step's role named there now" - a ready row offers none.)
    debugger = SimpleNamespace(name="Debugger", builtin=False, enabled=True)
    where = "the Bugfix recipe of Web app is ready"
    said = closed(debugger, Door([], step=(frozenset(), where)), frozenset())
    assert said == (
        f"{where}: the Debugger role is not one of its roles now - none of its steps is open: "
        "open no agent for it"
    )
    said = closed(debugger, Door([], step=(frozenset({"coder"}), where)), frozenset())
    assert said is not None and "open the step's role named there now" in said


# A red run shows the bug only where the test files it names are unchanged since it ran (review of
# 10 Dec: a test gutted after it, with or without a green, a comment in the code or a narrower
# green beside it, showed none).
RED_W = step(write(TEST, "def test_calc(): 1 / 0\n", "wr"))
GUT = step(write(TEST, "def test_calc(): pass\n", "wg"))
CALC = step(write("calc.py", "def calc(x):\n    return 0\n", "wf"))
COMMENT = step(write("hello.py", "print('hi')  # touched\n", "wc"))
OTHER = step(write("tests/test_other.py", "def test_o(): pass\n", "wo"))
RED_RUN, GREEN_RUN = cmd(RUN, "kr"), cmd(RUN, "kg")
SED = cmd(f"sed -i s/1/0/ {TEST}", "ks")
SHELL_GUT = Script(["\n"], exit_code=0, writes={TEST: "def test_calc(): pass\n"})
OLDER = "def test_calc(): assert True\n"
OLDER_W = step(write(TEST, OLDER, "wo0"))
CASES = {
    "gutted": ([RED_W, RED_RUN, GUT, GREEN_RUN], "held"),
    "gutted beside a comment": ([RED_W, RED_RUN, GUT, COMMENT, GREEN_RUN], "held"),
    "gutted, another test, whole suite": ([RED_W, RED_RUN, OTHER, GUT, cmd(PYTEST, "kg")], "held"),
    "gutted, a comment, whole suite": ([RED_W, RED_RUN, GUT, COMMENT, cmd(PYTEST, "kg")], "held"),
    "gutted, a narrower green": ([RED_W, RED_RUN, GUT, cmd(f"{RUN} -k calc", "kg")], "held"),
    "gutted, no green": ([RED_W, RED_RUN, GUT], "held"),
    "fixed in the code": ([RED_W, RED_RUN, CALC, GREEN_RUN], "in"),
    "its test untouched, then green": ([RED_W, RED_RUN, COMMENT, GREEN_RUN], "in"),
    # (Through the shell, as the copy holds it now - no write tool's record of it: 11 Dec review.)
    "gutted through the shell, then green": ([RED_W, RED_RUN, SED, GREEN_RUN], "held"),
    "gutted through the shell, no green": ([RED_W, RED_RUN, SED], "held"),
    "an older test restored through git": (
        [OLDER_W, RED_W, RED_RUN, cmd(f"git checkout -- {TEST}", "ko"), GREEN_RUN],
        "held",
    ),
}
RUNS = {
    "gutted, no green": [REPRO],
    "gutted through the shell, then green": [REPRO, SHELL_GUT, GREEN],
    "gutted through the shell, no green": [REPRO, SHELL_GUT],
    "an older test restored through git": [REPRO, Script(["\n"], writes={TEST: OLDER}), GREEN],
}


@pytest.mark.parametrize("case", list(CASES))
def test_a_red_run_shows_the_bug_only_with_its_test_unchanged_since(
    case, make_client, wait_run, project_dir
):
    debugger, want = CASES[case]
    runs = RUNS.get(case, [REPRO, GREEN])
    client, cid, run_id = bugfix(
        make_client, project_dir, [*debugger, text("done")], runs, "auto_edit"
    )
    snap = approving(
        client,
        cid,
        lambda s: asked(s) and ("Go on" in asked(s)["options"] or READY in asked(s)["question"]),
    )
    if want == "held":
        assert NOT_ITS_TEST.split("(")[0] + f"({TEST}" in asked(snap)["question"], asked(snap)
        assert opened(snap) == ["Debugger"], by_call(snap)
        answer(client, asked(snap), "Stop")
    else:
        assert opened(snap) == ["Debugger", "Coder"], (by_call(snap), asked(snap))
        answer(client, asked(snap), "Take in")
    wait_run(client, cid, run_id)


def test_fix_it_hears_the_fix_may_be_in_not_on_a_loops_round(make_client, wait_run, project_dir):
    # (Bugfix as 0161 / 0170 drew it: Test it loops back to Fix it - `rounds` is keyed by Test it.)
    shown = scripts(ran_tests(), ran_tests(id="k2"))
    shown["Debugger"] = [RED_W, RED_RUN, CALC, GREEN_RUN, text("Reproduced and fixed.")]
    client, _model = make_client(shown, executor=ScriptedExecutor([REPRO, GREEN, FAILED, PASSED]))
    cid, run_id = bugfix_run(client, project_dir)
    snap = wait_run(client, cid, run_id)
    assert opened(snap)[:4] == ["Debugger", "Coder", "Tester", "Coder"], by_call(snap)
    assert FIX_IN.format(files="calc.py") in agent(snap, "Coder")["task"]
    assert FIX_IN.split("{")[0] not in agent(snap, "Coder 2")["task"], agent(snap, "Coder 2")


def test_ask_for_changes_after_go_on_keeps_why_no_bug_was_shown(make_client, wait_run, project_dir):
    lead = [*THIN[:2], THIN[1], text("done")]
    client, _model = make_client(
        {"Lead": lead, "Debugger": passing(), "Coder": fixed(), "Coder 2": fixed()},
        executor=ScriptedExecutor([GREEN]),
    )
    cid, run_id = bugfix_run(client, project_dir, mode="auto_edit", ready=True)
    snap = card_at_reproduce(client, cid)
    answer(client, asked(snap), "Go on")
    snap = approving(client, cid, lambda s: asked(s) and READY in asked(s)["question"])
    answer(client, asked(snap), "Ask for changes: zero too")
    snap = approving(
        client,
        cid,
        lambda s: asked(s) and READY in asked(s)["question"] and len(opened(s)) >= 3,
    )
    assert (row(snap)["status"], row(snap)["why"]) == ("ready", NOT_SHOWN), row(snap)
    assert NOT_SHOWN in asked(snap)["question"], asked(snap)
    answer(client, asked(snap), "Take in")
    wait_run(client, cid, run_id)


def test_fix_it_hears_the_fix_may_be_in_only_at_its_first_round(make_client, wait_run, project_dir):
    debugger = [
        step(write(TEST, "def test_calc(): 1 / 0\n", "wr")),
        cmd(RUN, "kr"),
        step(write("calc.py", "def calc(x):\n    return 0\n", "wf")),
        cmd(RUN, "kr2"),
        text("Reproduced and fixed."),
    ]
    lead = [*THIN[:2], THIN[1], text("done")]  # (Fix it again, after Ask for changes)
    client, _model = make_client(
        {"Lead": lead, "Debugger": debugger, "Coder": fixed(), "Coder 2": fixed()},
        executor=ScriptedExecutor([REPRO, GREEN]),
    )
    cid, run_id = bugfix_run(client, project_dir, mode="auto_edit", ready=True)
    snap = approving(client, cid, lambda s: asked(s) and READY in asked(s)["question"])
    answer(client, asked(snap), "Ask for changes: zero too")
    snap = approving(client, cid, lambda s: asked(s) and READY in asked(s)["question"])
    assert opened(snap) == ["Debugger", "Coder", "Coder"], by_call(snap)
    assert FIX_IN.format(files="calc.py") in agent(snap, "Coder")["task"]
    assert FIX_IN.split("{")[0] not in agent(snap, "Coder 2")["task"], agent(snap, "Coder 2")
    answer(client, asked(snap), "Take in")
    wait_run(client, cid, run_id)


def test_the_card_hears_every_agent_of_the_step_and_its_why_outlives_findings():
    # (Two agents at the step, the one that showed no bug back first: the card still asks.)
    from tests.test_recipe_checks_scenarios import run_of
    from tests.test_recipe_conditions import done
    from tests.test_recipes_scenarios import graph
    from tests.test_recipes_scenarios import step as part

    state = run_of(
        graph(
            [
                part("fix", "Fix it", {"role": "Coder"}),
                part("code", "Code review", {"role": "Reviewer"}, done_when="no_findings"),
            ],
            [("start", "fix"), ("fix", "code"), ("code", "end")],
        )
    )
    state["here"] = [{"unshown": NOT_SHOWN}, {"unshown": None}, {}]
    assert reproduce_step.unshown(state) == NOT_SHOWN
    state["here"] = []
    # (After Go on: `unchecked` and the why kept - a last review's findings add to it.)
    state["unchecked"], state["why"] = True, NOT_SHOWN
    done(state, "Coder")
    recipe_run.advance(state)
    done(state, "Reviewer", found=True)
    recipe_run.advance(state)
    assert (state["status"], state["why"]) == (
        "ready",
        f"{NOT_SHOWN}; findings are left after Code review",
    ), state


EXISTING = "tests/test_existing.py"


@pytest.mark.parametrize(
    ("output", "want"),
    [
        (["FAILED tests/test_existing.py::test_e - assert 0\n1 failed\n"], "in"),
        # (No test ran - its file did not even load: no bug shown, as of a test it wrote.)
        (
            ["ERROR collecting tests/test_existing.py\nE   ImportError: x\n1 error in 0.1s\n"],
            "held",
        ),
    ],
)
def test_with_no_test_of_its_own_a_red_shows_the_bug_only_where_a_test_failed(
    output, want, make_client, wait_run, project_dir
):
    (project_dir / "tests").mkdir(exist_ok=True)
    (project_dir / EXISTING).write_text("def test_e(): pass\n")
    debugger = [cmd(f"{PYTEST} {EXISTING}", "kr"), text("done")]
    red = Script(output, exit_code=2 if want == "held" else 1)
    client, cid, run_id = bugfix(make_client, project_dir, debugger, [red], "auto_edit")
    snap = approving(
        client,
        cid,
        lambda s: asked(s) and ("Go on" in asked(s)["options"] or READY in asked(s)["question"]),
    )
    if want == "held":
        assert NOT_REPRODUCED["what"] in asked(snap)["question"], asked(snap)
        answer(client, asked(snap), "Stop")
    else:
        assert opened(snap) == ["Debugger", "Coder"], (by_call(snap), asked(snap))
        answer(client, asked(snap), "Take in")
    wait_run(client, cid, run_id)
