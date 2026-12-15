"""K-gitsiz (15 Dec 2026): the ready Bugfix's Reproduce step holds a red run to the test files as they
were when it failed, read where its agent really works (`reproduce_step._place`) - in the order
production runs (take_in on). In a git project that is the team lead's worktree, which the step's
agents share; in a folder git holds no branch for, the project itself. Before, the second read the
agent's own copy, which there is none of: every Reproduce said KOLONİ kept no record of its test
files and asked "Go on to Fix it?"."""

import functools
import sys

import pytest

import tests.test_bugfix_reproduce_scenarios as bugfix_scenarios
from app.agent import take_in_gates
from app.agent.words import NONE_KEPT, TESTS_CHANGED
from app.workspace import copies
from tests.conftest import over
from tests.test_bugfix_reproduce_scenarios import CASES, EXISTING, TEST, approving, bugfix
from tests.test_chat_flow import text
from tests.test_parallel import until
from tests.test_recipe_proof_scenarios import opened
from tests.test_recipe_run_scenarios import answer, asked, by_call
from tests.test_take_in_scenarios import LONG, needs_git, repository


@pytest.fixture(autouse=True)
def take_in_on(monkeypatch):
    monkeypatch.setattr(take_in_gates, "ON", True)
    # (A git project's worktrees are made before the first card: git's pace, seconds on Windows.)
    monkeypatch.setattr(bugfix_scenarios, "until", functools.partial(until, timeout=LONG))


def reproduce(make_client, project_dir, case, git=False):
    """The ready Bugfix run on the Debugger of `case`, at Auto-edit; its snapshot once its Reproduce
    card asks or the turn is over."""
    debugger, _want = CASES[case]
    (project_dir / "tests").mkdir(exist_ok=True)
    (project_dir / EXISTING).write_text("def test_e(): assert 0\n")  # (the project's own)
    if git:
        repository(project_dir)
    client, cid, run_id = bugfix(
        make_client,
        project_dir,
        [*debugger, text("done")],
        [bugfix_scenarios.REPRO, bugfix_scenarios.GREEN],
        "auto_edit",
    )
    snap = approving(
        client, cid, lambda s: (asked(s) and "Go on" in asked(s)["options"]) or over(s)
    )
    return client, cid, run_id, snap


@pytest.mark.parametrize("git", [pytest.param(True, marks=needs_git), False], ids=["git", "no git"])
@pytest.mark.parametrize("case", ["gutted", "its test untouched, then green"])
def test_reproduce_holds_its_red_run_to_the_tests_where_its_agent_works(
    case, git, make_client, wait_run, project_dir
):
    client, cid, run_id, snap = reproduce(make_client, project_dir, case, git)
    debugging = next(one for one in snap["agents"] if one["name"] == "Debugger")
    lead = next(one for one in snap["agents"] if one["depth"] == 1)
    # Where it worked: its lead's worktree, or - git holding none - the project itself.
    assert (lead["copy"]["state"], (debugging["copy"] or {}).get("state")) == (
        ("own", "parent") if git else ("no_branch", None)
    ), (lead["copy"], debugging["copy"])
    if CASES[case][1] == "held":
        assert asked(snap)["question"].startswith("Backend / API: Reproduce it"), asked(snap)
        assert TESTS_CHANGED.format(files=TEST) in asked(snap)["question"], asked(snap)
        assert opened(snap, 2) == ["Debugger"], by_call(snap)
        answer(client, asked(snap), "Stop")
    else:
        assert opened(snap, 2) == ["Debugger", "Coder"], (by_call(snap), asked(snap))
    wait_run(client, cid, run_id, timeout=LONG)


@pytest.mark.parametrize("why", ["too big", "a folder gone"])
def test_a_project_it_cannot_walk_whole_keeps_no_record_and_the_card_asks(
    why, make_client, wait_run, project_dir, monkeypatch
):
    """Past a copy's own limit (made small here: never a real big tree), or a folder of the project
    gone while it is walked (another chat's build): no record, and the card asks - an untouched red
    test that would go on to Fix it."""
    if why == "too big":
        monkeypatch.setattr(copies, "MAX_FILES", 1)
    else:
        walk = copies._scan

        def gone(top, *args, **kwargs):
            if sys._getframe(1).f_code.co_name == "tests_of":  # (Reproduce's walk alone)
                raise FileNotFoundError(2, "a folder went while it was walked")
            return walk(top, *args, **kwargs)

        monkeypatch.setattr(copies, "_scan", gone)
    client, cid, run_id, snap = reproduce(
        make_client, project_dir, "its test untouched, then green"
    )
    assert NONE_KEPT in asked(snap)["question"], asked(snap)
    assert opened(snap, 2) == ["Debugger"], by_call(snap)
    answer(client, asked(snap), "Stop")
    wait_run(client, cid, run_id, timeout=LONG)
