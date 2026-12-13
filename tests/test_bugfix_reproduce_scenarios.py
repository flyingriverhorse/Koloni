"""The ready Bugfix's two steps, as a tester met them (10 Dec 2026): Reproduce it with a failing
test, then Fix it. A failing test on record opens Fix it; a Debugger that fixed the bug too in its
step (red, then green) goes on to Fix it, which checks that fix; one that showed no failing test
asks the user - Go on to Fix it, Ask for changes, Stop - before the work is ever called ready. No
row says "ready" with a step still to come. The team's lead runs the row (T1, `k-tarif-lider`): the
steps are opened under it."""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.agent import reproduce_step
from app.agent.words import FIX_IN, NOT_REPRODUCED, TESTS_CHANGED
from app.config import load_settings
from app.llm.model_native import ClaudeNativeClient
from app.llm.model_session import ClaudeSessionClient
from app.main import create_app
from app.teams import recipe_run
from app.teams.recipe_run import BY_YOU
from app.teams.roles import Door, closed
from tests.fakes import Script, ScriptedExecutor, ScriptedModel
from tests.keyed import TestClient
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
from tests.test_spawn import call, opens, role_id, step, under

pytestmark = pytest.mark.usefixtures("lead_runs_row")

GREEN = Script(["1 passed\n"], exit_code=0)
TEST = "tests/test_repro.py"
RUN = f"{PYTEST} {TEST}"
NOT_SHOWN = f"Not checked: {NOT_REPRODUCED['what']}"
ALL_DONE = [("reproduce", "done", 0), ("fix", "done", 0), ("end", "done", 0)]
LEAD = "Backend / API lead"


def bugfix(make_client, project_dir, debugger, runs, mode="full_auto", lead=None):
    client, _model = make_client(
        {
            "Lead": opens(LEAD),
            LEAD: lead or [*THIN, text("done again")],
            "Debugger": debugger,
            "Coder": fixed(),
        },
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
    # (a) - so it was before: the Debugger's own test fails, Fix it's Coder makes it pass - under
    # the team's lead, which opens both steps.
    debugger = [step(write(TEST, "def test_calc(): 1 / 0\n", "wr")), cmd(RUN, "kr"), text("ok")]
    client, _model = make_client(
        {
            "Lead": opens(LEAD),
            LEAD: THIN,
            "Debugger": debugger,
            "Coder": fixed(),
        },
        executor=ScriptedExecutor([REPRO]),
    )
    cid, run_id = bugfix_run(client, project_dir, ready=True)
    snap = wait_run(client, cid, run_id)
    assert opened(snap) == [LEAD], by_call(snap)
    assert opened(snap, 2) == ["Debugger", "Coder"], by_call(snap)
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
    assert opened(snap, 2) == ["Debugger", "Coder"], by_call(snap)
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
        f"Backend / API: Reproduce it with a failing test is done - {NOT_REPRODUCED['what']}"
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
    assert opened(snap, 2) == ["Debugger", "Coder"], by_call(snap)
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
    assert opened(snap, 2) == ["Debugger"], by_call(snap)
    assert (row(snap)["status"], row(snap)["why"]) == ("stopped", BY_YOU), row(snap)


@pytest.mark.usefixtures("orchestrator_runs_row")  # (T2 deletes it: R7, R8 - Ready for you)
def test_at_full_auto_the_orchestrator_may_go_on_but_the_work_is_not_taken_in_unasked(
    make_client, wait_run, project_dir
):
    # (By the user's Full auto the Orchestrator answers the card - its word on record; with no bug
    # shown, Ready for you still asks the user.)
    lead = [THIN[0], text('{"answer": "Go on", "why": "the fix is asked for"}'), *THIN[1:]]
    client, _model = make_client(
        {"Lead": lead, "Debugger": passing(), "Coder": fixed()}, executor=ScriptedExecutor([GREEN])
    )
    cid, _run_id = bugfix_run(client, project_dir, ready=True)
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
EXISTING = "tests/test_existing.py"
NODE_TEST = "tests/integration-check.cjs"
NODE_W = step(write(NODE_TEST, "test('note search ignores case', () => { throw 1 })\n", "wn"))
NODE_RED = cmd(f'node --test --test-name-pattern="note search ignores case" {NODE_TEST}', "kn")
EXISTING_RED, EXISTING_GREEN = cmd(f"{PYTEST} {EXISTING}", "ke"), cmd(f"{PYTEST} {EXISTING}", "kf")
EXISTING_SED = cmd(f"sed -i s/assert 0/pass/ {EXISTING}", "kx")
EXISTING_FAILS = Script(
    ["FAILED tests/test_existing.py::test_e - assert 0\n1 failed\n"], exit_code=1
)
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
    # (One rule, whoever wrote the file and whatever printed the run: 11 Dec, fourth review.)
    "a test made through the shell, then gutted there": (
        [cmd(f"cat > {TEST}", "kc"), RED_RUN, SED, GREEN_RUN],
        "held",
    ),
    "an existing test red, gutted through the shell, then green": (
        [EXISTING_RED, EXISTING_SED, EXISTING_GREEN],
        "held",
    ),
    "an existing test red, gutted through the shell, no green": (
        [EXISTING_RED, EXISTING_SED],
        "held",
    ),
    "an existing test red, the code fixed": ([EXISTING_RED, CALC, EXISTING_GREEN], "in"),
    "a new test file after the red run": ([RED_W, RED_RUN, OTHER, GREEN_RUN], "held"),
    "its test untouched, no green": ([RED_W, RED_RUN], "in"),
    "a runner whose failures are not named, the code fixed": (
        [
            RED_W,
            cmd(f"python -m unittest {TEST}", "ku"),
            CALC,
            cmd(f"python -m unittest {TEST}", "kv"),
        ],
        "in",
    ),
    "a run that ran no test": ([RED_W, RED_RUN], "none ran"),
    # (Node's own runner, as seen live on 11 Dec: its red counts like pytest's)
    "a node --test red, its test untouched": ([NODE_W, NODE_RED], "in"),
    "a node --test red that ran no test": ([NODE_W, NODE_RED], "none ran"),
}
RUNS = {
    "gutted, no green": [REPRO],
    "gutted through the shell, then green": [REPRO, SHELL_GUT, GREEN],
    "gutted through the shell, no green": [REPRO, SHELL_GUT],
    "an older test restored through git": [REPRO, Script(["\n"], writes={TEST: OLDER}), GREEN],
    "a test made through the shell, then gutted there": [
        Script(["\n"], writes={TEST: "def test_calc(): 1 / 0\n"}),
        REPRO,
        SHELL_GUT,
        GREEN,
    ],
    "an existing test red, gutted through the shell, then green": [
        EXISTING_FAILS,
        Script(["\n"], writes={EXISTING: "def test_e(): pass\n"}),
        GREEN,
    ],
    "an existing test red, gutted through the shell, no green": [
        EXISTING_FAILS,
        Script(["\n"], writes={EXISTING: "def test_e(): pass\n"}),
    ],
    "an existing test red, the code fixed": [EXISTING_FAILS, GREEN],
    "its test untouched, no green": [REPRO],
    "a runner whose failures are not named, the code fixed": [
        Script(["F\n----\nRan 1 test in 0.001s\n\nFAILED (failures=1)\n"], exit_code=1),
        Script(["----\nRan 1 test in 0.001s\n\nOK\n"]),
    ],
    "a run that ran no test": [Script(["\nno tests ran in 0.01s\n"], exit_code=5)],
    "a node --test red, its test untouched": [
        Script(
            [
                "\u2716 note search ignores case (1.2ms)\n\u2139 tests 3\n\u2139 pass 0\n"
                "\u2139 fail 3\n"
            ],
            exit_code=1,
        )
    ],
    "a node --test red that ran no test": [
        Script(["\u2139 tests 0\n\u2139 pass 0\n\u2139 fail 0\n"], exit_code=1)
    ],
}


@pytest.mark.parametrize("case", list(CASES))
def test_a_red_run_shows_the_bug_only_with_its_test_unchanged_since(
    case, make_client, wait_run, project_dir
):
    debugger, want = CASES[case]
    runs = RUNS.get(case, [REPRO, GREEN])
    (project_dir / "tests").mkdir(exist_ok=True)
    (project_dir / EXISTING).write_text("def test_e(): assert 0\n")  # (the project's own)
    client, cid, run_id = bugfix(
        make_client, project_dir, [*debugger, text("done")], runs, "auto_edit"
    )
    snap = approving(
        client,
        cid,
        lambda s: asked(s) and ("Go on" in asked(s)["options"] or READY in asked(s)["question"]),
    )
    if want != "in":
        said = TESTS_CHANGED.split("(")[0] if want == "held" else NOT_REPRODUCED["what"]
        assert said in asked(snap)["question"], asked(snap)
        assert opened(snap, 2) == ["Debugger"], by_call(snap)
        answer(client, asked(snap), "Stop")
    else:
        assert opened(snap, 2) == ["Debugger", "Coder"], (by_call(snap), asked(snap))
        answer(client, asked(snap), "Take in")
    wait_run(client, cid, run_id)


def test_fix_it_hears_the_fix_may_be_in_not_on_a_loops_round(make_client, wait_run, project_dir):
    # (Bugfix as 0161 / 0170 drew it: Test it loops back to Fix it - `rounds` is keyed by Test it.)
    shown = scripts(ran_tests(), ran_tests(id="k2"))
    shown["Debugger"] = [RED_W, RED_RUN, CALC, GREEN_RUN, text("Reproduced and fixed.")]
    client, _model = make_client(
        under(LEAD, shown), executor=ScriptedExecutor([REPRO, GREEN, FAILED, PASSED])
    )
    cid, run_id = bugfix_run(client, project_dir)
    snap = wait_run(client, cid, run_id)
    assert opened(snap, 2)[:4] == ["Debugger", "Coder", "Tester", "Coder"], by_call(snap)
    assert FIX_IN.format(files="calc.py") in agent(snap, "Coder")["task"]
    assert FIX_IN.split("{")[0] not in agent(snap, "Coder 2")["task"], agent(snap, "Coder 2")


@pytest.mark.usefixtures("orchestrator_runs_row")  # (T2 deletes it: R9 - Ask for changes)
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


@pytest.mark.usefixtures("orchestrator_runs_row")  # (T2 deletes it: R9 - Ask for changes)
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


def test_the_red_is_kept_as_it_ended_and_scanned_off_the_event_loop(
    make_client, wait_run, project_dir, monkeypatch
):
    # (Review of 45938d42: the scan held the whole app still - `Copy.changes` reads every file.
    # A write as the very next call of the same answer lands after the set is taken.)
    import asyncio
    import sys

    from app.workspace.copies import Copy

    on_loop, scan = [], Copy.changes

    def changes(self, *args, **kwargs):
        if sys._getframe(1).f_code.co_name == "tests_of":  # (ours; others are no business here)
            try:
                asyncio.get_running_loop()
                on_loop.append(True)
            except RuntimeError:
                on_loop.append(False)
        return scan(self, *args, **kwargs)

    monkeypatch.setattr(Copy, "changes", changes)
    red_then_gut = step(
        call("run_command", {"command": RUN}, "kr"),
        call("write_file", {"path": TEST, "content": "def test_calc(): pass\n"}, "wg"),
    )
    client, cid, run_id = bugfix(
        make_client, project_dir, [RED_W, red_then_gut, text("done")], [REPRO], "auto_edit"
    )
    snap = approving(client, cid, lambda s: asked(s) and "Go on" in asked(s)["options"])
    assert TESTS_CHANGED.split("(")[0] + f"({TEST})" in asked(snap)["question"], asked(snap)
    from app.db.models import ConversationTeam

    with client.app.state.session_factory() as session:
        (state,) = [one.state for one in session.query(ConversationTeam).all() if one.state]
    (kept,) = state["reds"].values()
    assert set(kept) == {TEST}, kept  # (the red's own: the test as it failed, not the gutted one)
    assert on_loop and not any(on_loop), on_loop
    answer(client, asked(snap), "Stop")
    wait_run(client, cid, run_id)


# --- a CLI agent as the Debugger (live, 11 Dec: Codex's red run through KOLONİ's run_command was
# kept as none - "KOLONİ kept no record of its test files" five times out of five) ---------------


class Session(ScriptedModel):
    """A CLI session (Codex's default way): KOLONİ's tools are its only tools - each of `made`
    called with them in turn (`_session_loop`), then its answer."""

    session = True

    def __init__(self, made):
        super().__init__([])
        self.made = made

    async def run_session(
        self, model_id, messages, tools, call_tool, on_text, on_message=None, effort=None, **_more
    ):
        for name, args in self.made:
            await call_tool(name, json.dumps(args))
        await on_text("done")
        return SimpleNamespace(input_tokens=5, output_tokens=1, model=None)


@pytest.fixture
def cli_debugger(settings_env):
    """The ready Bugfix's app whose Debugger is `cli` (the provider "Cli", of `kind` and `mode`);
    the other agents are scripted, and its commands play `runs`."""
    opened = []

    def make(cli, runs, kind="codex_cli", mode="session", said=()):
        # (`said`: the Orchestrator's answers to KOLONİ's cards, at Full auto, before its own)
        orchestrator = [*opens(LEAD)[:1], *said, *opens(LEAD)[1:]]
        scripted = ScriptedModel(
            {"Lead": orchestrator, LEAD: [*THIN, text("done again")], "Coder": fixed()}
        )
        app = create_app(
            load_settings(settings_env),
            model=scripted,
            clients={"Cli": cli},
            executors=ScriptedExecutor(runs).factory,
        )
        client = TestClient(app, base_url="http://127.0.0.1:8790")
        client.__enter__()
        opened.append(client)
        made = client.post(
            "/api/providers", json={"name": "Cli", "kind": kind, "mode": mode, "for_agents": True}
        )
        assert made.status_code == 201, made.text
        debugger = f"/api/roles/{role_id(client, 'Debugger')}"
        assert client.patch(debugger, json={"provider_id": made.json()["id"]}).status_code == 200
        return client

    yield make
    for client in opened:
        client.__exit__(None, None, None)


def kept_reds(client) -> dict:
    """The reds kept on the recipe's row (`reproduce_step.ran`), by command id."""
    from app.db.models import ConversationTeam

    with client.app.state.session_factory() as session:
        (state,) = [one.state for one in session.query(ConversationTeam).all() if one.state]
    return state.get("reds", {})


RED_CALL = ("write_file", {"path": TEST, "content": "def test_calc(): 1 / 0\n"})
RUN_CALL = ("run_command", {"command": RUN})
SESSION_CASES = {
    "its test untouched": ([RED_CALL, RUN_CALL], [REPRO], "in"),
    "gutted with KOLONİ's write tool": (
        [RED_CALL, RUN_CALL, ("write_file", {"path": TEST, "content": "def test_calc(): pass\n"})],
        [REPRO],
        "held",
    ),
    "gutted with KOLONİ's run_command": (
        [RED_CALL, RUN_CALL, ("run_command", {"command": f"sed -i s/1/0/ {TEST}"})],
        [REPRO, SHELL_GUT],
        "held",
    ),
    "a node --test red that ran no test": (
        [
            ("write_file", {"path": NODE_TEST, "content": "test('x', () => { throw 1 })\n"}),
            ("run_command", {"command": f"node --test {NODE_TEST}"}),
        ],
        [
            Script(["TAP version 13\n# tests 0\n# suites 0\n# pass 0\n# fail 0\n"], exit_code=1)
        ],  # (TAP, as live)
        "none ran",
    ),
}


SESSION_CLI = [sys.executable, str(Path(__file__).with_name("fake_session_cli.py"))]


@pytest.mark.parametrize(
    ("case", "served"),
    [
        *((case, False) for case in SESSION_CASES),
        # (as a CLI makes them: over KOLONİ's tool server, from a process of its own)
        ("its test untouched", True),
        ("gutted with KOLONİ's run_command", True),
    ],
)
def test_a_cli_sessions_red_through_koloni_s_tool_is_kept_as_it_ended(
    case, served, cli_debugger, wait_run, project_dir, tmp_path
):
    # (`_session_loop` -> `_run_from_cli` -> `_run_call`: where the red's test files are taken.)
    made, runs, want = SESSION_CASES[case]
    if served:
        plan = tmp_path / "plan.json"
        script = [*({"call": name, "args": args} for name, args in made), {"say": "done"}]
        plan.write_text(json.dumps({"record": str(tmp_path / "record.json"), "script": script}))
        cli = ClaudeSessionClient(
            launcher=SESSION_CLI, timeout=30, env={"FAKE_CLI_PLAN": str(plan)}
        )
        client = cli_debugger(cli, runs, kind="claude_cli")
    else:
        client = cli_debugger(Session(made), runs)
    cid, run_id = bugfix_run(client, project_dir, mode="auto_edit", ready=True)
    snap = approving(
        client,
        cid,
        lambda s: asked(s) and ("Go on" in asked(s)["options"] or READY in asked(s)["question"]),
    )
    question = asked(snap)["question"]
    if want == "in":
        assert opened(snap, 2) == ["Debugger", "Coder"], (by_call(snap), question)
        (red,) = [c["id"] for c in snap["commands"] if c["command"] == RUN]
        assert list(kept_reds(client)) == [red] and set(kept_reds(client)[red]) == {TEST}
        answer(client, asked(snap), "Take in")
    else:
        said = TESTS_CHANGED.format(files=TEST) if want == "held" else NOT_REPRODUCED["what"]
        assert said in question, question
        assert opened(snap, 2) == ["Debugger"], by_call(snap)
        answer(client, asked(snap), "Stop")
    wait_run(client, cid, run_id)


NATIVE = [sys.executable, str(Path(__file__).with_name("fake_claude_native_cli.py"))]
GO_ON = text('{"answer": "Go on", "why": "the fix is asked for"}')


def bash(command, **did):
    return {"tool": "Bash", "input": {"command": command}, "result": "", **did}


@pytest.mark.parametrize("gut", [False, True])
def test_a_native_clis_red_by_its_own_shell_holds_to_its_own_shell_too(
    gut, cli_debugger, wait_run, project_dir, tmp_path
):
    # Claude Code natively (its work is seen; it is offered no run_command of KOLONİ's): its red
    # by its own Bash (`_observe_command`); `gut`: the test then gutted by its Bash too.
    script = [
        bash(f"cat > {TEST}", write=[TEST, "def test_calc(): 1 / 0\n"]),
        bash(RUN, error="FAILED tests/test_repro.py::test_calc - ZeroDivisionError\n1 failed"),
        *([bash(f"sed -i s/1/0/ {TEST}", write=[TEST, "def test_calc(): pass\n"])] if gut else []),
        {"say": "done"},
    ]
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({"record": str(tmp_path / "record.json"), "script": script}))
    cli = ClaudeNativeClient(launcher=NATIVE, timeout=30, env={"FAKE_CLI_PLAN": str(plan)})
    client = cli_debugger(cli, [], kind="claude_cli", mode="native", said=[GO_ON] if gut else [])
    cid, run_id = bugfix_run(client, project_dir, ready=True)
    if gut:
        snap = until(client, cid, lambda s: asked(s) and READY in asked(s)["question"])
        assert row(snap)["why"] == f"Not checked: {TESTS_CHANGED.format(files=TEST)}", row(snap)
    else:  # (at Full auto, shown: taken in unasked)
        snap = wait_run(client, cid, run_id)
        assert (row(snap)["status"], strip(row(snap))) == ("in", ALL_DONE), row(snap)
    assert opened(snap, 2) == ["Debugger", "Coder"], by_call(snap)
    (red,) = [c["id"] for c in snap["commands"] if c["command"] == RUN]
    assert list(kept_reds(client)) == [red], kept_reds(client)
    if gut:
        answer(client, asked(snap), "Take in")
        wait_run(client, cid, run_id)
