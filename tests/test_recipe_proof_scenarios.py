"""Kanıtlı bitiş S4 - the recipes' own proof (R1-R4), with the fake model and a Bugfix with Test it
and Review it, as the ready one was drawn before T1 thinned it (`TESTED`; the rules hold for such
a recipe of the user's): a failing test goes back to Fix it (R1); a check that reports nothing wrong while a test run on
record failed is blocked (R2) - a later help, list or narrower run of the tool hides none; a
Tester that ran no command but reads or ones that check nothing (`python -c "pass"`) is no longer
held (R3, k-tarif): its lead is told the fact - no test run of its own on record - and decides;
Reproduce it writes a failing test and fixes nothing (R4). The team's lead runs the row (T1,
`k-tarif-lider`): each scenario's "Lead" steps are its lead's (`make_client` below, `under`), the
steps opened under it. (T2: no end check, Ready for you nor Fix it of a recipe's.)"""

import pytest

from app.agent.words import RAN_NOTHING, REPRODUCE_FIRST
from app.teams.team import quoted
from tests.conftest import over
from tests.fakes import Script, ScriptedExecutor
from tests.test_agent_commands import cmd
from tests.test_chat_flow import text
from tests.test_chat_teams_scenarios import OWN, former, teams_of
from tests.test_claim_scenarios import write
from tests.test_parallel import until
from tests.test_recipe_conditions import FAILING
from tests.test_recipe_run_scenarios import NONE, by_call, made, recipe_named, row
from tests.test_recipes_scenarios import graph
from tests.test_recipes_scenarios import step as part
from tests.test_spawn import begin, call, led_by, spawn, step, under

PYTEST = "python -m pytest -q"
BACKEND, WEB = "Backend / API lead", "Web app lead"


@pytest.fixture
def make_client(make_client):
    """The suite's `make_client`, its "Lead" steps moved to the team's lead (`BACKEND`: its Bugfix;
    a scenario of Web app's names `WEB` itself)."""
    return led_by(make_client, BACKEND, WEB)


FAILED = Script(["1 failed, 3 passed\n"], exit_code=1)
PASSED = Script(["4 passed\n"], exit_code=0)


# The ready Bugfix as 0161 and 0170 drew it: Reproduce it, Fix it, Test it, Review it, each review
# looping back to Fix it twice; its Checks step tests and a review.
TESTED = {
    **graph(
        [
            part("reproduce", "Reproduce it with a failing test", {"role": "Debugger"}),
            part("fix", "Fix it", {"role": "Coder"}),
            part("test", "Test it", {"role": "Tester"}, done_when="no_findings"),
            part("review", "Review it", {"role": "Reviewer"}, done_when="no_findings"),
        ],
        [("start", "reproduce"), ("reproduce", "fix"), ("fix", "test"), ("test", "review")]
        + [("review", "end")],
        loops=[
            {"from": "review", "to": "fix", "rounds": 2},
            {"from": "test", "to": "fix", "rounds": 2},
        ],
    ),
    "checks": {"tests": True, "review": True},
}


def bugfix_run(client, project_dir, mode="full_auto", ready=False):
    """The Backend / API team by a Bugfix drawn as `TESTED` - or, `ready`, by its default: the
    ready Bugfix; at Full auto its commands run unasked."""
    backend = former(client, "Backend / API")["Backend / API"]  # (a ready team until 0.1.10)
    assert backend["default_recipe_id"] == recipe_named(client, "Bugfix")["id"]
    drawn = None if ready else made(client, "Bugfix with tests", TESTED)["id"]
    return begin(
        client,
        project_dir,
        mode=mode,
        spawn_approval="never",
        teams_mode="manual",
        teams=[{"team_id": backend["id"], "recipe_id": drawn}],
    )


def fix(id):
    return step(
        call("spawn_agent", {"role": "Coder", "task": "fix it", "findings_from": "Tester"}, id)
    )


def lead(tests, review=True):
    """The Lead's way through Bugfix: Reproduce it, Fix it, then each round's Test it (and the Fix
    it before the next one), then Review it - where the recipe gets there."""
    rounds = [spawn("Tester", "test it", f"t{i}") for i in range(len(tests))]
    way = [
        spawn("Debugger", "reproduce the crash", "d1"),
        spawn("Coder", "fix it", "c0"),
        rounds[0],
    ]
    for i, one in enumerate(rounds[1:], 1):
        way += [fix(f"c{i}"), one]
    return [*way, *([spawn("Reviewer", "review it", "r1")] if review else []), text("done")]


# R4 (S7): Reproduce it shows the bug with a failing test it wrote - its run, the executor's first.
REPRO = Script(
    ["FAILED tests/test_repro.py::test_calc - ZeroDivisionError\n1 failed\n"], exit_code=1
)
REPRODUCES = [
    step(write("tests/test_repro.py", "def test_calc(): 1 / 0\n", "wr")),
    cmd(f"{PYTEST} tests/test_repro.py", "kr"),
    text("Reproduced: calc(2) crashes."),
]


def scripts(*testers, review=True):
    """Each Tester's script by its agent's name ("Tester", "Tester 2", ...), and a Coder for each;
    the Debugger reproduces as R4 asks (`REPRODUCES`: the executor's first script is `REPRO`)."""
    named = [("Tester" if i == 0 else f"Tester {i + 1}") for i in range(len(testers))]
    coders = [("Coder" if i == 0 else f"Coder {i + 1}") for i in range(len(testers))]
    return {
        "Lead": lead(testers, review),
        "Debugger": list(REPRODUCES),
        **{
            name: [step(write("calc.py", f"x = {i}\n")), text("fixed")]
            for i, name in enumerate(coders)
        },
        **dict(zip(named, testers, strict=True)),
        "Reviewer": [text(NONE)],
    }


def ran_tests(report=NONE, id="k1"):
    return [cmd(PYTEST, id), text(report)]


def agent(snap, name):
    return next(a for a in snap["agents"] if a["name"] == name)


def told(snap, name):
    """What the lead was told of `name` as it finished: its spawn call's result."""
    return next(said for _status, said in by_call(snap) if said.startswith(f"{name} finished"))


def no_test_run(name, why=""):
    """R3's fact, as its lead is told it (k-tarif: told, nothing held)."""
    return RAN_NOTHING.format(name=name, why=why)


def opened(snap, depth=2):
    """The roles opened at `depth`, in order: 2 for the steps of a row its team's lead runs."""
    return [a["role_name"] for a in snap["agents"] if a["depth"] == depth]


def test_a_tester_that_says_none_with_a_failing_run_blocks(make_client, wait_run, project_dir):
    # R2: "Findings: none" with a failing run on record - Bugfix's Test it goes back to Fix it.
    executor = ScriptedExecutor([REPRO, FAILED, PASSED])
    client, _model = make_client(scripts(ran_tests(), ran_tests(id="k2")), executor=executor)
    cid, run_id = bugfix_run(client, project_dir)
    snap = wait_run(client, cid, run_id)
    assert opened(snap) == ["Debugger", "Coder", "Tester", "Coder", "Tester", "Reviewer"], by_call(
        snap
    )
    held = agent(snap, "Tester")["findings"]
    assert [(f["what"], f["blocking"]) for f in held] == [
        (f"last test run failed (exit 1): {PYTEST}", True)
    ], held
    assert "Findings are left: back to Fix it, round 1 of 2" in by_call(snap)[3][1]
    # (The second run passed: nothing held against it.)
    assert agent(snap, "Tester 2")["findings"] == []


def test_already_failing_before_is_not_blocked_by_r2(make_client, wait_run, project_dir):
    # (Review of S4: only where it names every test the run says failed - FAILING names test_x.)
    executor = ScriptedExecutor(
        [
            REPRO,
            Script(
                ["FAILED tests/test_x.py::test_x - assert 0\n1 failed, 3 passed\n"], exit_code=1
            ),
        ]
    )
    client, _model = make_client(scripts(ran_tests(FAILING)), executor=executor)
    cid, run_id = bugfix_run(client, project_dir)
    snap = wait_run(client, cid, run_id)
    assert opened(snap) == ["Debugger", "Coder", "Tester", "Reviewer"], by_call(snap)
    assert agent(snap, "Tester")["findings"] == []


# Review of S4 (HIGH): a line about another test does not hide this one's failure.
OTHER_BEFORE = (
    "Ran pytest.\n\nAlready failing before: test_old_flaky in tests/test_legacy.py\n\n"
    "Checked: ran pytest\n\nFindings: none"
)


def test_an_already_failing_line_about_another_test_does_not_turn_r2_off(
    make_client, wait_run, project_dir
):
    failed = Script(
        ["FAILED tests/test_repro.py::test_calc_2 - ZeroDivisionError\n1 failed, 3 passed\n"],
        exit_code=1,
    )
    executor = ScriptedExecutor([REPRO, failed, PASSED])
    client, _model = make_client(
        scripts(ran_tests(OTHER_BEFORE), ran_tests(id="k2")), executor=executor
    )
    cid, run_id = bugfix_run(client, project_dir)
    snap = wait_run(client, cid, run_id)
    assert opened(snap) == ["Debugger", "Coder", "Tester", "Coder", "Tester", "Reviewer"], by_call(
        snap
    )
    held = agent(snap, "Tester")["findings"]
    assert [(f["what"], f["blocking"]) for f in held] == [
        (f"last test run failed (exit 1): {PYTEST}", True)
    ], held


def test_the_reproduction_test_is_never_already_failing_before(make_client, wait_run, project_dir):
    # Review of S4 (re-review): what Reproduce it showed failing is the bug, not an old failure - a
    # Tester's honest line about it does not let it be taken in still failing.
    repro = Script(
        ["FAILED tests/test_repro.py::test_calc_2 - ZeroDivisionError\n1 failed\n"], exit_code=1
    )
    honest = (
        "Ran pytest.\n\nAlready failing before: the reproduction test_calc_2 was failing before the fix"
        "\n\nChecked: ran pytest\n\nFindings: none"
    )
    executor = ScriptedExecutor([repro, repro, PASSED])
    client, _model = make_client(
        {
            **scripts(ran_tests(honest), ran_tests(id="k2")),
            "Debugger": [
                step(write("tests/test_repro.py", "def test_calc_2(): 1 / 0\n")),
                cmd(f"{PYTEST} tests/test_repro.py", "kd"),
                text("Reproduced: test_calc_2 fails."),
            ],
        },
        executor=executor,
    )
    cid, run_id = bugfix_run(client, project_dir)
    snap = wait_run(client, cid, run_id)
    assert opened(snap) == ["Debugger", "Coder", "Tester", "Coder", "Tester", "Reviewer"], by_call(
        snap
    )
    held = agent(snap, "Tester")["findings"]
    assert [(f["what"], f["blocking"]) for f in held] == [
        (f"last test run failed (exit 1): {PYTEST}", True)
    ], held
    assert "Findings are left: back to Fix it, round 1 of 2" in by_call(snap)[3][1]


UNITTEST = "python -m unittest -q test_bf037"


def test_a_tester_whose_failing_run_is_followed_by_a_help_blocks(
    make_client, wait_run, project_dir
):
    # CL-305 B (in the browser): `unittest` failed, then `unittest -h` exited 0 and was taken for a
    # pass of the same tool - the work went in with a failing test on record.
    failed = Script(["F\nRan 1 test in 0.001s\n\nFAILED (failures=1)\n"], exit_code=1)
    usage = Script(["usage: python -m unittest [-h] [-v] [-q]\n"], exit_code=0)
    tester = [cmd(UNITTEST, "k0"), cmd("python -m unittest -h", "k1"), text(NONE)]
    executor = ScriptedExecutor([REPRO, failed, usage, PASSED])
    client, _model = make_client(scripts(tester, ran_tests(id="k2")), executor=executor)
    cid, run_id = bugfix_run(client, project_dir)
    snap = wait_run(client, cid, run_id)
    assert opened(snap) == ["Debugger", "Coder", "Tester", "Coder", "Tester", "Reviewer"], by_call(
        snap
    )
    held = agent(snap, "Tester")["findings"]
    assert [(f["what"], f["blocking"]) for f in held] == [
        (f"last test run failed (exit 1): {UNITTEST}", True)
    ], held
    assert "Findings are left: back to Fix it, round 1 of 2" in by_call(snap)[3][1]


def test_a_narrower_pass_does_not_hide_a_whole_runs_failure(make_client, wait_run, project_dir):
    tester = [cmd(PYTEST, "k0"), cmd(f"{PYTEST} tests/test_ok.py", "k1"), text(NONE)]
    executor = ScriptedExecutor([REPRO, FAILED, Script(["2 passed\n"]), PASSED])
    client, _model = make_client(scripts(tester, ran_tests(id="k2")), executor=executor)
    cid, run_id = bugfix_run(client, project_dir)
    snap = wait_run(client, cid, run_id)
    assert opened(snap) == ["Debugger", "Coder", "Tester", "Coder", "Tester", "Reviewer"], by_call(
        snap
    )
    assert [f["what"] for f in agent(snap, "Tester")["findings"]] == [
        f"last test run failed (exit 1): {PYTEST}"
    ]
    assert agent(snap, "Tester 2")["findings"] == []


def test_on_code_with_a_test_command_only_a_test_run_counts_as_one(
    make_client, wait_run, project_dir
):
    # Review of the R3 fix: the project's tests are known (its own command) and the recipe changes
    # code - a script of the Tester's own checks no test; the project's command does. (k-tarif: the
    # fact is told to its lead, nothing held - the recipe goes on.)
    from tests.test_recipe_run_scenarios import OWN_TEST, own_test

    executor = ScriptedExecutor([REPRO, Script(["all good\n"]), Script(["git version 2.47\n"])])
    client, _model = make_client(
        scripts([cmd("python check.py", "k0"), cmd(OWN_TEST, "k1"), text(NONE)]),
        executor=executor,
    )
    own_test(client, project_dir)
    cid, run_id = bugfix_run(client, project_dir)
    snap = wait_run(client, cid, run_id)
    assert opened(snap) == ["Debugger", "Coder", "Tester", "Reviewer"], by_call(snap)
    assert agent(snap, "Tester")["findings"] == []
    assert no_test_run("Tester") not in told(snap, "Tester")  # (the project's command ran)


def test_on_code_with_a_test_command_a_script_of_its_own_is_told_as_no_test_run(
    make_client, wait_run, project_dir
):
    from tests.test_recipe_run_scenarios import own_test

    executor = ScriptedExecutor([REPRO, Script(["all good\n"])])
    client, _model = make_client(
        scripts([cmd("python check.py", "k0"), text(NONE)]), executor=executor
    )
    own_test(client, project_dir)
    cid, run_id = bugfix_run(client, project_dir)
    snap = wait_run(client, cid, run_id)
    assert opened(snap) == ["Debugger", "Coder", "Tester", "Reviewer"], by_call(snap)
    assert agent(snap, "Tester")["findings"] == []
    assert no_test_run("Tester") in told(snap, "Tester")


def test_a_tester_that_ran_only_python_pass_is_told_as_no_test_run(
    make_client, wait_run, project_dir
):
    # CL-305 (noop): `python -c "pass"` started and is no read - and checks nothing.
    executor = ScriptedExecutor([REPRO, Script([])])
    client, _model = make_client(
        scripts([cmd('python -c "pass"', "k0"), text(NONE)]), executor=executor
    )
    cid, run_id = bugfix_run(client, project_dir)
    snap = wait_run(client, cid, run_id)
    assert opened(snap) == ["Debugger", "Coder", "Tester", "Reviewer"], by_call(snap)
    assert agent(snap, "Tester")["findings"] == []
    assert no_test_run("Tester") in told(snap, "Tester")


def test_a_tester_that_retried_with_another_spelling_passes(make_client, wait_run, project_dir):
    # Review of S4: `pytest` not on PATH, then `python -m pytest` passed - the same tool, passing.
    missing = Script(
        ["'pytest' is not recognized as an internal or external command\n"], exit_code=1
    )
    executor = ScriptedExecutor([REPRO, missing, PASSED])
    tester = [cmd("pytest -q", "k0"), cmd(PYTEST, "k1"), text(NONE)]
    client, _model = make_client(scripts(tester), executor=executor)
    cid, run_id = bugfix_run(client, project_dir)
    snap = wait_run(client, cid, run_id)
    assert opened(snap) == ["Debugger", "Coder", "Tester", "Reviewer"], by_call(snap)
    assert agent(snap, "Tester")["findings"] == []
    assert no_test_run("Tester") not in told(snap, "Tester")


def test_a_tester_that_only_read_is_told_as_no_test_run(make_client, wait_run, project_dir):
    # Review of S4: `ls` checks nothing - R3 counts a command that started and is no mere read.
    executor = ScriptedExecutor([REPRO, Script(["calc.py\n"])])
    client, _model = make_client(scripts([cmd("ls", "k0"), text(NONE)]), executor=executor)
    cid, run_id = bugfix_run(client, project_dir)
    snap = wait_run(client, cid, run_id)
    assert opened(snap) == ["Debugger", "Coder", "Tester", "Reviewer"], by_call(snap)
    assert agent(snap, "Tester")["findings"] == []
    assert no_test_run("Tester") in told(snap, "Tester")


def test_a_check_whose_command_the_user_declined_is_told_so_and_the_lead_decides(
    make_client, wait_run, project_dir
):
    # Review of S4 ended the recipe "not checked" here; k-tarif: the user's no is a fact its lead
    # is told, with the command, and nothing is held - the recipe goes on to its end.
    # (0.2.1, Full auto the one level: the Debugger's reproduction and a plain test line run
    # unasked - the Tester's line that cleans first waits on its card, and is declined)
    line = f"rm -rf build && {PYTEST}"
    client, _model = make_client(
        scripts([cmd(line, "k1"), text(NONE)]),
        executor=ScriptedExecutor([REPRO]),
    )
    cid, run_id = bugfix_run(client, project_dir, mode="full_auto")
    snap = until(client, cid, lambda s: [c for c in s["commands"] if c["status"] == "proposed"])
    (proposed,) = [c for c in snap["commands"] if c["status"] == "proposed"]
    assert proposed["command"] == line, proposed
    assert client.post(f"/api/commands/{proposed['id']}/reject", headers=OWN).status_code == 200
    snap = until(client, cid, over)
    assert (row(snap)["status"], row(snap)["why"]) == ("done", None), row(snap)
    assert opened(snap) == ["Debugger", "Coder", "Tester", "Reviewer"], by_call(snap)
    assert agent(snap, "Tester")["findings"] == []
    assert no_test_run("Tester", f" ({quoted(line)} was not run: declined or refused)") in told(
        snap, "Tester"
    )


def test_a_tester_at_the_reproduce_step_may_see_the_test_fail(make_client, wait_run, project_dir):
    # Review of S4: there the failing test is the work - said so, and nothing is held against it.
    # (In the ready Bugfix a Debugger reproduces - here a
    # recipe of the user's whose reproduce step is a Tester's.)
    fails = Script(
        ["FAILED tests/test_repro.py::test_calc_2 - ZeroDivisionError\n1 failed\n"], exit_code=1
    )
    client, _model = make_client(
        {
            **under(
                WEB,
                {
                    "Lead": [
                        spawn("Tester", "show the bug with a failing test", "t1"),
                        spawn("Coder", "fix it", "c1"),
                        text("done"),
                    ]
                },
            ),
            "Tester": ran_tests(),
            "Coder": [step(write("calc.py", "x = 1\n")), text("fixed")],
        },
        executor=ScriptedExecutor([fails]),
    )
    drawn = made(
        client,
        "Show then fix",
        graph(
            [
                part("reproduce", "Reproduce it", {"role": "Tester"}),
                part("fix", "Fix it", {"role": "Coder"}),
            ],
            [("start", "reproduce"), ("reproduce", "fix"), ("fix", "end")],
        ),
    )
    cid, run_id = begin(
        client,
        project_dir,
        mode="full_auto",
        spawn_approval="never",
        teams_mode="manual",
        teams=[{"team_id": teams_of(client)["Web app"]["id"], "recipe_id": drawn["id"]}],
    )
    snap = wait_run(client, cid, run_id)
    assert opened(snap) == ["Tester", "Coder"], by_call(snap)
    assert REPRODUCE_FIRST in agent(snap, "Tester")["task"]
    assert [(f["what"], f["blocking"]) for f in agent(snap, "Tester")["findings"]] == [
        ("fails as it should: tests/test_repro.py::test_calc_2", False)
    ]


def test_a_tester_that_ran_nothing_is_told_as_no_test_run_and_the_recipe_goes_on(
    make_client, wait_run, project_dir
):
    # R3: it could run commands, and ran none - what it says of the tests is not on record. (k-tarif
    # (block 12): no blocking finding, no loop back to Fix it - its lead is told the fact.)
    executor = ScriptedExecutor([REPRO])
    client, _model = make_client(scripts([text(NONE)]), executor=executor)
    cid, run_id = bugfix_run(client, project_dir)
    snap = wait_run(client, cid, run_id)
    assert opened(snap) == ["Debugger", "Coder", "Tester", "Reviewer"], by_call(snap)
    assert agent(snap, "Tester")["findings"] == []
    assert no_test_run("Tester") in told(snap, "Tester")
    assert "Next: Review it" in told(snap, "Tester")


def test_a_reviewer_that_ran_no_command_is_told_no_test_fact_that_is_the_testers(
    make_client, wait_run, project_dir
):
    # (and Take in's check of the Debugger's own test - 0.1.7) A Reviewer may run commands since
    # k-dokum-21 (its Run commands tile): one that read and ran none is no Tester - R3's fact,
    # "no test run of its own on record", is told of the built-in Tester alone (`_ran_nothing`).
    executor = ScriptedExecutor([REPRO, PASSED, PASSED])
    client, _model = make_client(scripts(ran_tests()), executor=executor)
    reviewer = next(r for r in client.get("/api/roles").json() if r["name"] == "Reviewer")
    assert "run_command" in reviewer["tools"]
    cid, run_id = bugfix_run(client, project_dir)
    snap = wait_run(client, cid, run_id)
    assert opened(snap) == ["Debugger", "Coder", "Tester", "Reviewer"], by_call(snap)
    # (It ran no command: its "none" stands.)
    assert not [c for c in snap["commands"] if c["agent_id"] == agent(snap, "Reviewer")["id"]]
    assert agent(snap, "Reviewer")["findings"] == []
    assert "no test run of its own" not in told(snap, "Reviewer")
    assert row(snap)["status"] == "done"


def test_a_cli_tester_whose_commands_are_not_seen_is_not_held_to_r3(
    make_client, wait_run, project_dir, monkeypatch
):
    # (A CLI whose own work KOLONİ does not record - Codex's, say: its commands may have run.)
    monkeypatch.setattr("app.teams.handoff.counted_on", lambda model: False)
    client, _model = make_client(scripts([text(NONE)]), executor=ScriptedExecutor([REPRO]))
    cid, run_id = bugfix_run(client, project_dir)
    snap = wait_run(client, cid, run_id)
    assert opened(snap) == ["Debugger", "Coder", "Tester", "Reviewer"], by_call(snap)
    assert agent(snap, "Tester")["findings"] == []
    assert "no test run of its own" not in told(snap, "Tester")


def test_bugfix_failing_test_goes_back_to_fix_twice_then_stops(make_client, wait_run, project_dir):
    # R1: Test it loops back to Fix it, at most 2 rounds, as Review it does - then the user's.
    executor = ScriptedExecutor([REPRO, FAILED, FAILED, FAILED])
    client, _model = make_client(
        scripts(ran_tests(), ran_tests(id="k2"), ran_tests(id="k3"), review=False),
        executor=executor,
    )
    cid, run_id = bugfix_run(client, project_dir)
    snap = wait_run(client, cid, run_id)
    assert opened(snap) == ["Debugger", "Coder", "Tester", "Coder", "Tester", "Coder", "Tester"], (
        by_call(snap)
    )
    state = row(snap)
    # (T2: the row ends with what was left said; its work waits on its lead's card - no "Not taken
    # in" of KOLONİ's own.)
    assert (state["status"], state["why"]) == (
        "done",
        "findings are left after 2 rounds of Test it",
    ), state
    told = [said for _status, said in by_call(snap)][1:]  # (the lead's own spawn calls)
    assert "round 1 of 2" in told[2] and "round 2 of 2" in told[4]
    assert "The recipe stops here: findings are left after 2 rounds of Test it" in told[6]


def test_the_reproduce_step_is_told_to_write_a_failing_test_only(
    make_client, wait_run, project_dir
):
    # R4: Reproduce it writes the failing test; Fix it makes it pass - the ready Bugfix's.
    from tests.test_recipe_cost_scenarios import THIN, fixed

    executor = ScriptedExecutor([REPRO, PASSED, PASSED])
    client, _model = make_client(
        {"Lead": THIN, "Debugger": list(REPRODUCES), "Coder": fixed()}, executor=executor
    )
    cid, run_id = bugfix_run(client, project_dir, ready=True)
    snap = wait_run(client, cid, run_id)
    assert REPRODUCE_FIRST in agent(snap, "Debugger")["task"]
    assert "open no other agent" in agent(snap, "Debugger")["task"]
    assert REPRODUCE_FIRST not in agent(snap, "Coder")["task"]
    assert [s["name"] for s in row(snap)["steps"]][:2] == [
        "Reproduce it with a failing test",
        "Fix it",
    ]


def test_a_reproduce_step_that_shows_no_failing_test_is_told_and_fix_it_starts(
    make_client, wait_run, project_dir
):
    # R4 (S7): Reproduce it is to leave a failing test run on record - words alone are no bug
    # shown. Until k-tarif (block 13) that held it, and a card asked before Fix it; now the fact is
    # told to its lead and to Fix it, which starts: the lead decided to go on.
    from app.agent.words import NOT_REPRODUCED, UNSHOWN_TOLD
    from tests.test_recipe_cost_scenarios import THIN, fixed

    shown = {
        "Lead": [*THIN, text("done again")],
        "Debugger": [text("Reproduced: calc(2) crashes.")],  # (words, no test run)
        "Coder": fixed(),
    }
    client, _model = make_client(shown, executor=ScriptedExecutor([PASSED]))
    cid, run_id = bugfix_run(client, project_dir, ready=True)  # (the ready Bugfix's R4)
    snap = wait_run(client, cid, run_id)
    fact = UNSHOWN_TOLD.format(why=NOT_REPRODUCED)
    assert agent(snap, "Debugger")["findings"] in ([], None)  # (no finding: a fact)
    assert fact in told(snap, "Debugger")  # (its lead is told)
    assert fact in agent(snap, "Coder")["task"]  # (and Fix it, under its task)
    assert not [q for q in snap["questions"] if "Go on to" in q["question"]]  # (no card)


def test_a_reproduce_steps_red_counts_by_its_test_files_not_by_the_test_named(
    make_client, wait_run, project_dir
):
    # (It wrote tests/test_repro.py, and another test failed in its run - before 11 Dec held as
    # "none of the tests it wrote failed"; one rule since: its test files as they were then count,
    # whatever the run named - the ready Bugfix's Checks review reads the diff.)
    from app.agent.words import NOT_REPRODUCED

    other = Script(["FAILED tests/test_other.py::test_q - x\n1 failed\n"], exit_code=1)
    shown = scripts(ran_tests())
    shown["Debugger"] = [
        step(write("tests/test_repro.py", "def test_calc(): assert 0\n")),
        cmd(PYTEST, "dd1"),
        text("Reproduced: calc(2) crashes."),
    ]
    client, _model = make_client(shown, executor=ScriptedExecutor([other, PASSED]))
    cid, run_id = bugfix_run(client, project_dir)
    snap = wait_run(client, cid, run_id)
    assert NOT_REPRODUCED.split(":")[0] not in told(snap, "Debugger")


def test_a_reproduce_step_whose_test_does_not_even_load_is_told_so(
    make_client, wait_run, project_dir
):
    # (Review of S7: its run failed on a syntax error, collecting - where its runner says no test
    # ran (`ledger._ran_none`), no bug shown. shortcut: pytest's bare "1 error in 0.1s" is read as
    # a failure, and counts.)
    from app.agent.words import NOT_REPRODUCED

    broken = Script(
        [
            "ERROR collecting tests/test_repro.py\nE   SyntaxError: invalid syntax\n"
            "ERROR tests/test_repro.py\n!!! Interrupted: 1 error during collection !!!\n"
            "=== no tests ran, 1 error in 0.1s ===\n"
        ],
        exit_code=2,
    )
    shown = scripts(ran_tests())
    shown["Debugger"] = [
        step(write("tests/test_repro.py", "def test_calc(:\n")),
        cmd(f"{PYTEST} tests/test_repro.py", "dd1"),
        text("Reproduced: calc(2) crashes."),
    ]
    client, _model = make_client(shown, executor=ScriptedExecutor([broken, PASSED]))
    cid, run_id = bugfix_run(client, project_dir)
    snap = wait_run(client, cid, run_id)
    assert NOT_REPRODUCED in told(snap, "Debugger")


def test_a_reproduce_step_whose_own_test_failed_is_told_nothing(make_client, wait_run, project_dir):
    from app.agent.words import NOT_REPRODUCED

    mine = Script(
        ["FAILED tests/test_repro.py::test_calc - ZeroDivisionError\n1 failed\n"], exit_code=1
    )
    shown = scripts(ran_tests())
    shown["Debugger"] = [
        step(write("tests/test_repro.py", "def test_calc(): assert 0\n")),
        cmd(PYTEST, "dd1"),
        text("Reproduced: calc(2) crashes."),
    ]
    client, _model = make_client(shown, executor=ScriptedExecutor([mine, PASSED]))
    cid, run_id = bugfix_run(client, project_dir)
    snap = wait_run(client, cid, run_id)
    assert NOT_REPRODUCED.split(":")[0] not in told(snap, "Debugger")
    assert NOT_REPRODUCED.split(":")[0] not in agent(snap, "Coder")["task"]
