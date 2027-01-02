"""The steps of an approved plan as the request's list (0.2.4): KOLONİ writes them itself, numbered,
as the user approved them; what the Orchestrator says of its steps - what they wait for, who does
them, why one is left out - stays on record and comes back in the answer a report wakes; and an
agent's record says the step it was opened for. KOLONİ holds nobody to an order."""

import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.agent import plan_list
from app.agent.plan_document import ADDED, LEFT_OUT, approved_steps
from app.checked.proof import LISTED_CALL
from app.teams import record
from app.told.orchestrator import PLAN_LISTED, PLAN_MAP, PLAN_STEPS, STEPS_PROMPT, STEPS_SO_FAR
from app.toolbox.tools_at_work import PLAN_OPEN, PLAN_SHOWN
from tests.conftest import Gate
from tests.test_agree_first import PLAN
from tests.test_background_spawn import bg, tool_result
from tests.test_chat_flow import text
from tests.test_outlive_scenarios import a_repository, until_true  # noqa: F401  (a fixture)
from tests.test_plain_chat_scenarios import say
from tests.test_plan_document import approve, documents
from tests.test_plan_first_scenarios import planned
from tests.test_session_resume import (
    EVERY,
    chat,  # noqa: F401  (a fixture)
    native,  # noqa: F401  (a fixture)
    users_home,  # noqa: F401  (a fixture)
)
from tests.test_spawn import begin, call, spawn, step
from tests.test_spec_and_plan import OWN
from tests.test_wake_scenarios import settled, woken_one

SECRET = "sk-ant-api03-" + "y" * 40
CASES = json.loads((Path(__file__).parent / "data" / "plan_steps.json").read_text("utf-8"))["cases"]
SIX = "\n".join(f"{n}. Part {n}" for n in range(1, 7))
APPROVED = {n: f"Part {n}" for n in range(1, 7)}


def counted(k, m):
    """What update_plan answers first: while one is open, also to tick the last one."""
    return PLAN_SHOWN.format(k=k, m=m) + (PLAN_OPEN if k < m else "")


def row(own, status="pending", **more):
    return {"id": own, "step": f"Part {own}", "status": status, **more}


def agents_of(client, cid):
    return client.get(f"/api/conversations/{cid}").json()["agents"]


def lists(snap, run_id=None):
    """The lists of steps on record, oldest first."""
    rows = [
        one
        for one in snap["tool_calls"]
        if one["name"] == "update_plan" and run_id in (None, one["run_id"])
    ]
    return [json.loads(one["arguments"]) for one in sorted(rows, key=lambda one: one["seq"])]


# --- the plan's text ------------------------------------------------------------------------------


@pytest.mark.parametrize("case", CASES, ids=[one["note"] for one in CASES])
def test_a_plans_steps_are_those_its_card_has(case):
    """(The page's half: planText.test.ts, on the same cases.)"""
    assert approved_steps(case["text"]) == dict(enumerate(case["words"], 1))


def test_a_step_left_out_is_none_and_the_users_own_lines_are_the_last():
    whole = (
        f"{PLAN}\n3. Tell them\n\n{LEFT_OUT[1]}\n- 2. Test it\n\n{ADDED[0]}\n- **a** button\n- x"
    )
    assert approved_steps(f"{whole}\n\n## Details\n\n1. a.py") == {
        1: "Add the export",
        3: "Tell them",
        4: "a button",
        5: "x",
    }
    # (nothing under its details line: the page puts the user's choice after it)
    bare = f"1. A\n2. B\n3. C\n## Details\n\n\n{LEFT_OUT[0]}\n- 1. A\n\n{ADDED[0]}\n- x"
    assert approved_steps(bare) == {2: "B", 3: "C", 4: "x"}
    # (a code block never closed: what the page put after it is still the user's; in one that is
    # closed, and in the details, such words are the model's)
    code = f"1. A\n2. B\n\n```\nx\n\n{LEFT_OUT[0]}\n- 1. A\n\n{ADDED[0]}\n- y"
    assert approved_steps(code) == {2: "B", 3: "y"}
    assert approved_steps(f"{code}\n```\n") == {1: "A", 2: "B"}
    said = f"1. A\n2. B\n\n## Details\n\nNote\n\n{ADDED[0]}\n- y"
    assert approved_steps(said) == {1: "A", 2: "B"}
    assert approved_steps("1. a \ue0007\ue000 `b`\n2. " + "**a " * 5000)[1] == "a 7 b"


# --- the list -------------------------------------------------------------------------------------


def test_a_list_nobody_numbered_stays_as_it_was_sent():
    sent = [{"step": "Read it", "status": "completed"}, {"step": "Mend it", "status": "pending"}]
    assert plan_list.shown_steps(sent) == sent
    assert plan_list.brought_up(sent, [{"step": "Old", "status": "pending"}], {}) == (sent, "")


def test_what_a_model_writes_of_a_step_is_masked_cut_and_read_as_it_may_come():
    (one, two) = plan_list.shown_steps(
        [
            {"id": "3", "step": "a", "status": "gone", "after": ["1", 2, "1-4", True, None, 0]},
            {
                "id": True,
                "step": 7,
                "after": "1",
                "who": f"C {SECRET}" + " look" * 60,
                "why": ["no"],
            },
        ]
    )
    assert one == {"id": 3, "step": "a", "status": "pending", "after": [1, 2]}
    assert (two["step"], len(two["who"]), sorted(two)) == ("7", 200, ["status", "step", "who"])
    assert SECRET not in two["who"] and "***" in two["who"]
    assert plan_list.shown_steps("no") == plan_list.shown_steps([None]) == []
    # (haiku's: 21 of 860 calls came back for it, 28 Dec 2026)
    for sent in ("Read shop.py", {"title": "Read shop.py"}, {"text": "Read shop.py"}):
        assert plan_list.shown_steps([sent]) == [{"step": "Read shop.py", "status": "pending"}]


def test_unknown_numbers_and_circles_in_after_go_and_the_rest_stays():
    given = [row(1, after=[3]), row(2, after=[1, 9, 1]), row(3, after=[3, 2, 1]), row(4, after=[3])]
    steps, told = plan_list.brought_up(given, [], {})
    assert [one["after"] for one in steps] == [[3], [1], [], [3]] and told == ""


def test_a_step_keeps_its_number_and_what_a_later_call_leaves_unsaid():
    before = [
        row(1, "completed"),
        row(2, after=[1], who="Coder", why="asked for"),
        row(3, "inProgress", after=[2], why="2 findings"),
    ]
    given = [
        {"step": "part 2.", "status": "pending"},  # (by its words)
        {"step": "More", "status": "pending"},
        {"id": 3, "step": "", "status": "completed", "after": []},
        {"id": 3, "step": "Twice", "status": "pending"},
    ]
    steps, _told = plan_list.brought_up(given, before, {})
    assert steps == [
        row(1, "completed"),  # (done, and not sent: it stays)
        {**row(2, after=[1], who="Coder", why="asked for"), "step": "part 2."},
        {"id": 4, "step": "More", "status": "pending", "added": True},
        row(3, "completed", after=[]),  # (why it was taken up again is over with it)
        {"id": 5, "step": "Twice", "status": "pending", "added": True},
    ]


def test_a_step_whose_words_change_keeps_what_it_waits_for():
    """Seen live (28 Dec 2026): "Tester looks again" became "4 faults found", sent under its own
    number with no `after`, and the map drew it beside the first step."""
    before = [row(1, "completed"), row(2, after=[1], who="Tester", why="asked for")]
    (_, two), _told = plan_list.brought_up([row(1), {**row(2), "step": "4 faults"}], before, {})
    assert two == {**row(2, after=[1]), "step": "4 faults"}


def test_an_approved_step_is_never_lost():
    before = [row(1, "completed"), row(2, why="big"), *(row(n) for n in range(3, 7))]
    given = [
        row(1),
        {"id": 3, "step": "Something else", "status": "inProgress"},
        row(4, "left_out", why="not needed"),
        row(6),
        {"id": 7, "step": "Mend the build", "status": "pending", "added": False},
    ]
    steps, told = plan_list.brought_up(given, before, APPROVED)
    assert steps == [
        row(1),
        row(2, why="big"),  # (as it stood: only the model says that one is left out)
        row(3, "inProgress"),
        row(4, "left_out", why="not needed"),
        row(5),
        row(6),
        {"id": 7, "step": "Mend the build", "status": "pending", "added": True},
    ]
    said = plan_list.NOT_SENT.format(ids="2, 5") + plan_list.WORDS_KEPT.format(ids="3")
    assert told == said
    # Dropped again, those done or left out are not asked for again; done stays done.
    again = [one for one in steps if one["id"] not in (1, 4)]
    again, told = plan_list.brought_up(again, [row(1, "completed"), *steps[1:]], APPROVED)
    assert (again[0], again[3], told) == (row(1, "completed"), steps[3], "")
    # (left out by the model's word, with no why: it is asked for one)
    (_, two, *_), told = plan_list.brought_up(
        [row(1), row(2, "left_out")], before[:2], {1: "Part 1", 2: "Part 2"}
    )
    assert (two, told) == (row(2, "left_out"), plan_list.NO_WHY.format(ids="2"))


def test_with_no_plan_a_step_that_came_once_work_had_begun_is_added():
    def added(given, before):
        steps, _told = plan_list.brought_up(given, before, {})
        return [one["id"] for one in steps if one.get("added")]

    begun = [row(1, "completed"), row(2, "inProgress"), row(3)]
    more = [*begun, row(4)]
    assert added(more, begun) == [4]
    assert added(more[1:], begun) == [4]  # (the done one not sent: it stays)
    steps, _told = plan_list.brought_up(more, begun, {})
    assert added(more, steps) == [4]  # (it says so on, whatever else becomes of the list)
    assert added([*more[:2], row(4), row(5)], steps) == [4]
    # The first list, and one sent anew before any work: its own steps.
    assert added(more, []) == added(more, [row(1), row(2), row(3)]) == []
    # Another list; one a step is gone from, which the new one may be in other words; one that had no numbers.
    other = [{"id": n, "step": f"Other {n}", "status": "pending"} for n in range(1, 6)]
    assert added(other, steps) == added([*begun[:2], row(4)], begun) == []
    assert added(more, [{k: v for k, v in one.items() if k != "id"} for one in begun]) == []
    # The new one put in the middle: known by the others' words, and not where one has other words.
    new = row(3) | {"step": "New"}
    assert added([*begun[:2], new, row(3) | {"id": 4}], begun) == [4]
    assert added([*begun[:2], new, row(4) | {"step": "The last, and the new"}], begun) == []


def states(steps):
    return [(one["id"], one["step"], one["status"]) for one in steps]


def test_a_list_numbered_anew_after_a_dropped_step_ticks_no_other_step():
    """(Before: "Part 3" sent as number 2 ticked Part 2.)"""
    given = [
        row(1, "completed"),
        {"id": 2, "step": "Part 3", "status": "completed", "after": [1]},
        {"id": 3, "step": "Part 4", "status": "pending", "after": [2]},
    ]
    before = [row(n) for n in range(1, 5)]
    steps, told = plan_list.brought_up(given, before, {n: f"Part {n}" for n in range(1, 5)})
    assert states(steps) == [
        (1, "Part 1", "completed"),
        (2, "Part 2", "pending"),
        (3, "Part 3", "completed"),
        (4, "Part 4", "pending"),
    ]
    assert [one.get("after") for one in steps] == [None, None, [1], [3]]
    numbers = plan_list.NUMBERS.format(ids="“Part 3” is 3, “Part 4” is 4")
    assert told == plan_list.NOT_SENT.format(ids="2") + numbers


def test_a_step_of_its_own_put_first_takes_no_approved_steps_number():
    given = [
        {"id": 1, "step": "Look around", "status": "completed"},
        {"id": 2, "step": "Part 1", "status": "inProgress", "after": [1]},
        {"id": 3, "step": "Part 2", "status": "pending", "after": [2]},
    ]
    steps, told = plan_list.brought_up(given, [row(1), row(2)], {1: "Part 1", 2: "Part 2"})
    assert states(steps) == [
        (3, "Look around", "completed"),
        (1, "Part 1", "inProgress"),
        (2, "Part 2", "pending"),
    ]
    assert [one.get("after") for one in steps] == [None, [3], [1]]
    assert told == plan_list.NUMBERS.format(ids="“Look around” is 3, “Part 1” is 1, “Part 2” is 2")


def test_two_steps_with_the_same_words_are_told_apart_by_their_number_else_their_order():
    words = {1: "Edit a", 2: "Run the tests", 3: "Edit b", 4: "Run the tests"}
    before = [{"id": n, "step": said, "status": "pending"} for n, said in words.items()]
    marks = ("completed", "completed", "inProgress", "pending")
    given = [
        {"step": said, "status": mark} for said, mark in zip(words.values(), marks, strict=True)
    ]
    steps, told = plan_list.brought_up(given, before, words)
    assert states(steps) == list(zip(words, words.values(), marks, strict=True)) and told == ""
    last = [{"id": 4, "step": "Run the tests", "status": "completed"}]
    steps, _told = plan_list.brought_up(last, before, words)
    assert [one["id"] for one in steps if one["status"] == "completed"] == [4]


def test_other_words_under_an_old_number_take_nothing_over_from_it():
    before = [row(1, "completed", who="Scout"), row(2, who="Coder", after=[1], why="big")]
    given = [
        {"id": 1, "step": "Write docs", "status": "pending"},
        {"id": 2, "step": "Ship", "status": "pending"},
    ]
    assert plan_list.brought_up(given, before, {}) == (given, "")
    blank = {"id": 2, "step": "", "status": "pending"}
    steps, _told = plan_list.brought_up([before[0], blank], before, {})
    assert steps == before


def test_an_approved_step_in_other_words_keeps_all_that_was_said_of_it():
    before = [row(1), row(2, "left_out", after=[1], who="Coder", why="not needed")]
    given = [row(1), {"id": 2, "step": "The second part", "status": "left_out"}]
    steps, told = plan_list.brought_up(given, before, {1: "Part 1", 2: "Part 2"})
    assert steps == before and told == plan_list.WORDS_KEPT.format(ids="2")


@pytest.mark.parametrize("words", ["", "Part 2"])
def test_a_step_the_user_struck_from_the_plan_does_not_come_back(words):
    approved = {1: "Part 1", 3: "Part 3"}
    before = [{"id": n, "step": words, "status": "pending"} for n, words in approved.items()]
    given = plan_list.shown_steps(
        [
            {"id": 1, "status": "completed"},
            {"id": 2, "step": words, "status": "left_out"},
            {"id": 3},
        ]
    )
    steps, _told = plan_list.brought_up(given, before, approved)
    assert [(one["id"], one["step"], one["status"]) for one in steps] == [
        (1, "Part 1", "completed"),
        (3, "Part 3", "pending"),
    ]


def test_a_done_step_stays_where_a_model_sends_only_what_is_left(
    make_client, wait_run, project_dir
):
    """Seen live (haiku, no approved plan): ids 1-4, then 2-4, 3-4, and 4: one step of one."""
    calls = [
        [row(first, "completed"), *(row(n) for n in range(first + 1, 5))] for first in range(1, 5)
    ]
    script = [step(call("update_plan", {"steps": one}, f"p{at}")) for at, one in enumerate(calls)]
    client, model = make_client([*script, text("Done.")])
    cid, run_id = begin(client, project_dir)
    kept = lists(wait_run(client, cid, run_id))
    assert kept[-1] == {"steps": [row(n, "completed") for n in range(1, 5)]}
    assert [len(one["steps"]) for one in kept] == [4, 4, 4, 4]
    assert tool_result(model.calls[-1], "p3") == counted(4, 4)
    # One not done and not sent is gone; a call with no ids is a new list.
    before = [row(1, "completed"), row(2), row(3)]
    steps, _told = plan_list.brought_up([row(3)], before, {})
    assert steps == [before[0], row(3)]


def test_all_done_and_other_words_is_a_new_list():
    before = [
        row(n, "completed", step=words) for n, words in enumerate(["Read", "Test", "Ship"], 1)
    ]
    new = [row(1, "inProgress", step="Write docs"), row(2, step="Proofread")]
    assert plan_list.brought_up(new, before, {})[0] == new
    # One of the words from before, and it is the same list, gone on with.
    more = [row(3, "completed", step="ship."), row(4, step="Write docs")]
    steps, _told = plan_list.brought_up(more, before, {})
    assert [one["id"] for one in steps] == [1, 2, 3, 4]
    steps, _told = plan_list.brought_up([{"step": "New", "status": "pending"}], before, {})
    assert steps == [{"id": 4, "step": "New", "status": "pending"}]


def test_a_finished_list_in_other_words_is_no_new_list(make_client, project_dir):
    """Seen live: haiku's last call had its three steps, all done, in new sentences: the map let
    their agents go and fell apart."""
    end = [row(n, "completed", step=words) for n, words in enumerate(["Built", "Tested"], 1)]
    client, _model = make_client(
        {
            "Lead": [
                step(call("update_plan", {"steps": [row(1, "inProgress"), row(2)]}, "p1")),
                step(call("spawn_agent", {"role": "Coder", "task": "a", "step": 1}, "a")),
                step(call("update_plan", {"steps": end}, "p2")),
                text("ok"),
                text("ok"),
            ],
            "Coder": [text("A done")],
        }
    )
    cid, _run_id = begin(client, project_dir)
    settled(client, cid, 30)
    assert {one["name"]: one["step"] for one in agents_of(client, cid)} == {
        "Lead": None,
        "Coder": 1,
    }
    assert lists(client.get(f"/api/conversations/{cid}").json())[-1] == {"steps": end}


def test_other_work_under_a_done_steps_number_is_a_new_step():
    """It took the number, and with it the agent of the step that was done."""
    words = ["Look", "Write", "Run the tests"]
    before = [row(n, "completed", step=one) for n, one in enumerate(words, 1)]
    new = [row(1, "inProgress", step="Mend the login"), row(2, step=words[2], after=[1])]
    steps, told = plan_list.brought_up(new, before, {})
    assert steps == [
        *before[:2],
        row(4, "inProgress", step="Mend the login", added=True),
        row(3, step=words[2], after=[4]),
    ]
    assert told == plan_list.NUMBERS.format(ids="“Mend the login” is 4, “Run the tests” is 3")
    # Still done, in other words, it is the step it was; so is an approved one, whatever is said.
    said = [row(1, "completed", step="Looked"), *before[1:]]
    assert plan_list.brought_up(said, before, {}) == (said, "")
    again = [row(1, "inProgress", step="Look twice"), *before[1:]]
    steps, _told = plan_list.brought_up(again, before, {1: "Look"})
    assert steps[0] == row(1, "inProgress", step="Look")


def test_a_step_taken_back_from_at_work_is_told_and_what_is_done_is_counted(
    make_client, wait_run, project_dir
):
    """Seen live (haiku): it did each step and sent it back as pending, was answered "step 1 of 5"
    every time, and the finished work stood with nothing ticked."""
    calls = [
        [row(1, "inProgress"), row(2, "inProgress"), row(3, "completed"), row(4)],
        [row(1), row(2), row(3, "completed"), row(4, "inProgress")],
        [row(1), row(2, "completed"), row(3, "completed"), row(4, "completed")],
    ]
    script = [step(call("update_plan", {"steps": one}, f"p{at}")) for at, one in enumerate(calls)]
    client, model = make_client([*script, text("Done.")])
    cid, run_id = begin(client, project_dir)
    kept = lists(wait_run(client, cid, run_id))
    assert [one["steps"] for one in kept] == calls  # (told, and nothing changed)
    assert [tool_result(model.calls[-1], f"p{at}") for at in range(3)] == [
        counted(1, 4),
        counted(1, 4) + plan_list.TAKEN_BACK.format(ids="1, 2"),
        counted(3, 4),
    ]
    assert "1 of 4 completed" in tool_result(model.calls[-1], "p1")
    bare = [{"step": "Read it", "status": "inProgress"}, {"step": "Mend it", "status": "pending"}]
    back = plan_list.taken_back([bare[0] | {"status": "pending"}, bare[1]], bare)
    assert back == plan_list.TAKEN_BACK.format(ids="“Read it”")
    # Of two with the same words, the one that was.
    twice = [row(1, "inProgress", step="Test"), row(2, step="Test")]
    back = plan_list.taken_back([row(1, "completed", step="Test"), twice[1]], twice)
    assert back == ""
    # Another step under the number of one at work was never begun.
    assert plan_list.taken_back([row(1, step="Ship it")], [row(1, "inProgress")]) == ""


@pytest.mark.usefixtures("kept_roles")
def test_a_wholly_new_list_leaves_the_old_ones_agents(make_client, wait_run, project_dir):
    new = [row(1, "inProgress", step="Mend the login"), row(2, step="Try it")]
    scout = {"role": "Scout", "task": "b"}
    held = Gate()
    client, model = make_client(
        {
            "Lead": [
                step(call("update_plan", {"steps": [row(1, "inProgress"), row(2)]}, "p1")),
                step(call("spawn_agent", {"role": "Coder", "task": "a", "step": 1}, "a")),
                step(call("spawn_agent", {**scout, "background": True, "step": 2}, "b")),
                # (The same list with one step in other words is the same list.)
                step(call("update_plan", {"steps": [row(1, "completed"), row(2, step="B")]}, "p2")),
                held.step(step(call("update_plan", {"steps": new}, "p3"))),
                step(call("spawn_agent", {"role": "Tester", "task": "c", "step": 1}, "c")),
                text("ok"),
                text("ok"),
            ],
            "Coder": [text("A done")],
            "Scout": [(at_work := Gate()).step(text("B done"))],
            "Tester": [text("C done")],
        }
    )
    cid, run_id = begin(client, project_dir)
    until_true(lambda: len(model.calls_of.get("Lead", [])) > 4, 20)  # (two agents opened by then)
    held.wait_partial()
    at = {one["name"]: one["step"] for one in agents_of(client, cid)}
    assert at == {"Lead": None, "Coder": 1, "Scout": 2}
    held.release()
    until_true(lambda: any(one["name"] == "Tester" for one in agents_of(client, cid)), 20)
    until_true(
        lambda: (
            {one["name"]: one["step"] for one in agents_of(client, cid)}
            == {"Lead": None, "Coder": None, "Scout": None, "Tester": 1}
        ),
        20,
    )
    # (The one still at work is named to the Orchestrator; before, nobody was let go.)
    sent = model.calls_of["Lead"][-1]
    # (Said back: haiku gave two agents of step 3 the number 4, and the map showed them there.)
    assert plan_list.ON_STEP.format(id=2, words=row(2)["step"]) in tool_result(sent, "b")
    assert tool_result(sent, "p2") == counted(1, 2)
    assert tool_result(sent, "p3") == counted(0, 2) + plan_list.LET_GO.format(names="Scout")
    at_work.release()
    settled(client, cid, 30)


def test_a_clis_own_plan_unticks_nothing_it_only_has_pending():
    steps = [row(1, "completed"), row(2, "left_out", why="done by 1"), row(3, "inProgress")]
    own = [{"step": f"Part {n}", "status": "pending"} for n in (1, 2, 3)]
    assert plan_list.marked(own, steps) == [*steps[:2], row(3)]
    again = [{"step": "Part 1", "status": "inProgress"}]
    assert plan_list.marked(again, steps) == [row(1, "inProgress"), *steps[1:]]


def test_past_thirty_steps_an_approved_one_is_never_the_one_that_goes():
    words = {n: f"Part {n}" for n in range(1, 31)}
    before = [row(n) for n in words]
    new = {"id": 31, "step": "Mend the build", "status": "inProgress"}
    for given in ([new, *before], [*before, new]):
        steps, told = plan_list.brought_up(plan_list.shown_steps(given), before, words)
        assert steps == before and told.endswith(
            "Not shown: the last ones that are not of the approved plan."
        )
    plain = [{"step": f"Part {n}", "status": "pending"} for n in range(33)]
    steps, told = plan_list.brought_up(plan_list.shown_steps(plain), [], {})
    assert steps == plain[:30] and told == plan_list.NOT_FIT.format(which="")


def bare(*words, status="pending", **more):
    return [{"step": one, "status": status, **more} for one in words]


def test_with_no_ids_at_all_its_words_say_which_step_it_is_or_nobody_can_tell():
    before = [row(n) for n in APPROVED]
    known, nobodys = [*APPROVED.values()], plan_list.nobodys
    # In the plan's own words each is its step; what it leaves out stands, as with ids.
    assert not nobodys(bare(*known), before, APPROVED)
    assert not nobodys(bare("part 1."), before, APPROVED)
    steps, told = plan_list.brought_up(bare("Part 1", status="completed"), before, APPROVED)
    assert steps == [row(1, "completed"), *before[1:]]
    assert told == plan_list.NOT_SENT.format(ids="2, 3, 4, 5, 6")
    # One more beside all of the plan's is work the plan does not have.
    assert not nobodys(bare(*known, "A button"), before, APPROVED)
    # Other words, and the plan's are not all there: which of them is it?
    assert nobodys(bare("Do the first one"), before, APPROVED)
    assert nobodys(bare("Part 1", "The rest"), before, APPROVED)
    # With an id it says so itself; nothing is left to do; no approved plan.
    assert not nobodys([row(1, step="Do the first one")], before, APPROVED)
    assert not nobodys(bare("Write docs"), [row(n, "completed") for n in APPROVED], APPROVED)
    assert not nobodys(bare("Write docs"), before, {})


def test_with_no_ids_at_all_after_says_the_places_of_the_call():
    given = [*bare("Read"), *bare("Mend", after=[1]), *bare("Try", after=[1, 2])]
    before = [row(1, "completed"), row(2, "completed")]
    steps, _told = plan_list.brought_up(given, before, {})
    assert [(one["id"], one.get("after")) for one in steps] == [(3, None), (4, [3]), (5, [3, 4])]


def test_with_no_ids_a_step_worded_anew_keeps_its_number_by_its_place():
    """Seen of haiku: one step went 1, 4, 5 as its words changed, and its agents fell off it."""
    steps = [row(1, "inProgress", who="Coder"), row(2, after=[1]), row(3, after=[2])]
    for words in ("Build the page", "Build the page and its form"):
        given = [*bare(words, status="inProgress"), *bare("Part 2", "Part 3")]
        steps, told = plan_list.brought_up(given, steps, {})
        assert steps == [
            row(1, "inProgress", step=words),
            row(2, after=[1]),
            row(3, after=[2]),
        ]
        assert told == plan_list.NUMBERS.format(ids=f"“{words}” is 1")  # (which it was taken for)
    # Between two known ones, and at the end; what it waits for stands.
    given = bare("Build the page and its form", "Check it", "Part 3")
    steps, _told = plan_list.brought_up(given, steps, {})
    assert steps[1] == row(2, step="Check it", after=[1])
    # A step that is over is begun again by no other work, an approved one neither.
    before = [row(1, "completed"), row(2), row(3)]
    for approved in ({}, {n: f"Part {n}" for n in (1, 2, 3)}):
        given = bare("Another thing", "Part 2", "Part 3")
        steps, told = plan_list.brought_up(given, before, approved)
        assert {one["id"]: one["step"] for one in steps}[4] == "Another thing"
        assert row(1, "pending") not in steps
    ticked = [*bare("Built", status="completed"), *bare("Part 2", "Part 3")]
    assert states(plan_list.brought_up(ticked, before, {})[0])[0] == (1, "Built", "completed")
    # A CLI's own plan still ticks only the steps it has the words of (`marked`).
    own = [*bare("Part 1"), *bare("Something", status="completed"), *bare("Part 3")]
    assert plan_list.marked(own, before) == before


def test_with_no_ids_and_another_count_steps_in_other_words_are_new():
    before = [row(1), row(2), row(3)]
    given = bare("Build the page", "Build its form", "Part 2", "Part 3")
    steps, told = plan_list.brought_up(given, before, {})
    assert [one["id"] for one in steps] == [4, 5, 2, 3]
    # It opens agents by the places it sees, so it is told the numbers.
    names = "“Build the page” is 4, “Build its form” is 5, “Part 2” is 2, “Part 3” is 3"
    assert told == plan_list.NUMBERS.format(ids=names)


def test_a_call_with_no_ids_is_told_the_numbers_only_where_they_are_not_its_places():
    before = [row(1), row(2), row(3)]
    assert plan_list.brought_up(bare("Part 1", "Part 2", "Part 3"), before, {})[1] == ""
    steps, told = plan_list.brought_up(bare("Part 1", "Part 3"), before, {})
    assert [one["id"] for one in steps] == [1, 3]
    assert told == plan_list.NUMBERS.format(ids="“Part 3” is 3")
    # A first list nobody numbered stays one, and one with ids of its own knows them.
    assert plan_list.brought_up(bare("Read", "Mend"), [], {}) == (bare("Read", "Mend"), "")
    assert plan_list.brought_up([row(3)], before, {})[1] == ""


def test_an_answer_that_goes_on_reads_all_that_was_said():
    steps = [row(1, "completed"), row(2, "left_out", after=[1], who="Coder", why="done by 1")]
    assert plan_list.told(steps) == (
        "1. Part 1 (completed)\n2. Part 2 (left_out; after 1; who: Coder; why: done by 1)"
    )


def test_when_it_is_done_is_masked_cut_and_met_only_by_what_shows_it():
    points, told = plan_list.shown_points(
        [
            {"point": f"It {SECRET}" + " runs" * 60, "met": True, "shown_by": "14 of 14 pass"},
            {"point": "It fits a phone", "met": True, "shown_by": " "},
            {"point": "It is fast", "met": "true", "shown_by": "not tried"},
            {"point": "It logs in", "met": True, "shown_by": f"by hand with {SECRET}"},
            {"point": " ", "met": True, "shown_by": "x"},
            None,
        ]
    )
    assert len(points[0]["point"]) == 200 and SECRET not in points[0]["point"]
    assert (points[0]["met"], points[0]["shown_by"]) == (True, "14 of 14 pass")
    logs_in = points.pop()
    assert logs_in["met"] and SECRET not in logs_in["shown_by"] and "***" in logs_in["shown_by"]
    assert points[1:] == [
        {"point": "It fits a phone", "met": False},
        {"point": "It is fast", "met": False, "shown_by": "not tried"},
    ]
    assert told == plan_list.NOT_MET.format(points="“It fits a phone”")
    assert plan_list.shown_points("no") == plan_list.shown_points(None) == ([], "")
    assert plan_list.told([row(1)], points[1:]) == (
        "1. Part 1 (pending)\nIt is done when (done_when):\n- It fits a phone (not met)\n"
        "- It is fast (not met; shown_by: not tried)"
    )


# --- an approved plan's work ----------------------------------------------------------------------


def test_the_approved_steps_are_listed_before_the_orchestrator_says_a_word(
    make_client, wait_run, project_dir
):
    """luna made 4 and 3 of 6 approved steps when told to list them itself (27 Dec 2026)."""
    held = Gate()
    merged = [{"id": 1, "step": "Part 1", "status": "inProgress", "who": "Coder"}]
    client, model = make_client(
        {
            "Lead": [
                text(SIX),
                held.step(step(call("update_plan", {"steps": merged}, "p"))),
                text("Done."),
                text("Hello."),
            ]
        }
    )
    cid, run_id, _snap = planned(client, project_dir, wait_run, "do six things")
    asked = f"{SIX}\n\n{LEFT_OUT[0]}\n- 2. Part 2\n\n{ADDED[0]}\n- a button"
    work = approve(client, run_id, text=asked)
    held.wait_partial()
    snap = client.get(f"/api/conversations/{cid}").json()
    words = ["Part 1", "Part 3", "Part 4", "Part 5", "Part 6", "a button"]
    numbers = (1, 3, 4, 5, 6, 7)
    ready = [
        {"id": n, "step": one, "status": "pending"} for n, one in zip(numbers, words, strict=True)
    ]
    assert lists(snap) == [{"steps": ready}]
    # (no call of the model's: Codex's "my tools are off" as a first answer is still tried again)
    runner = client.app.state.runner
    assert [runner._calls_of(one) for one in runner._ctxs.values() if one.run_id == work] == [0]
    held.release()
    snap = wait_run(client, cid, work)
    (_listed, now) = lists(snap)
    assert [(one["id"], one["step"], one["status"]) for one in now["steps"]] == [
        (1, "Part 1", "inProgress"),
        *((n, one, "pending") for n, one in zip(numbers[1:], words[1:], strict=True)),
    ]
    # The model is told of the list, and never that it made the call.
    sent = model.calls_of["Lead"]
    listed = "\n".join(f"{n}. {one}" for n, one in zip(numbers, words, strict=True))
    assert [PLAN_LISTED.format(steps=listed) in one[0]["content"] for one in sent] == [
        False,
        *[True] * (len(sent) - 1),
    ]
    assert LISTED_CALL not in str(sent) and not any("tool_calls" in one for one in sent[1])
    assert tool_result(sent[-1], "p") == counted(0, 6) + plan_list.NOT_SENT.format(
        ids="3, 4, 5, 6, 7"
    )
    assert PLAN_STEPS not in str(sent)
    # No empty word of the assistant's stands for it, in this answer or in a later one: a real
    # provider refuses such a message.
    wait_run(client, cid, say(client, cid, "thanks"))
    sent = model.calls_of["Lead"]
    assert [one["role"] for one in sent[1]][-1] == "user"
    empty = [m for one in sent for m in one if m["role"] == "assistant" and not m.get("content")]
    assert all(m.get("tool_calls") for m in empty), empty


def test_the_steps_keep_the_plans_own_numbers(make_client, wait_run, project_dir):
    """The model reads the plan with a step struck, and calls the others by the numbers they have
    there. (Before: KOLONİ's list was numbered anew, and "Write tests" was left out.)"""
    plan = "1. Read it\n2. Ask them\n3. Write tests\n4. Ship it"
    sent = [
        {"id": 1, "step": "Read it", "status": "completed"},
        {"id": 3, "step": "Write tests", "status": "completed"},
        {"id": 4, "step": "Ship it", "status": "pending"},
    ]
    client, model = make_client([text(plan), step(call("update_plan", {"steps": sent})), text("k")])
    cid, run_id, _snap = planned(client, project_dir, wait_run)
    asked = f"{plan}\n\n{LEFT_OUT[0]}\n- 2. Ask them\n\n{ADDED[0]}\n- a button"
    snap = wait_run(client, cid, approve(client, run_id, text=asked))
    (ready, now) = lists(snap)
    assert [one["id"] for one in ready["steps"]] == [1, 3, 4, 5]
    assert states(now["steps"]) == [
        (1, "Read it", "completed"),
        (3, "Write tests", "completed"),
        (4, "Ship it", "pending"),
        (5, "a button", "pending"),
    ]
    assert "1. Read it\n3. Write tests\n4. Ship it\n5. a button\n" in model.calls[1][0]["content"]


@pytest.mark.parametrize("plan", ["# I would add it, then test it.", "# Add it\n\n1. Add it"])
def test_a_plan_that_is_no_list_is_listed_by_the_model_as_before(
    make_client, wait_run, project_dir, plan
):
    client, model = make_client([text(plan), text("Done.")])
    cid, run_id, _snap = planned(client, project_dir, wait_run)
    snap = wait_run(client, cid, approve(client, run_id))
    assert lists(snap) == [] and PLAN_STEPS in model.calls[-1][0]["content"]


def test_the_users_own_words_like_an_approval_list_nothing(make_client, wait_run, project_dir):
    client, _model = make_client([text("Hi."), text("Hello.")])
    cid, run_id = begin(client, project_dir)
    wait_run(client, cid, run_id)
    asked = say(
        client, cid, f"Go ahead: carry out the approved plan below.\n\nThe approved plan:\n{PLAN}"
    )
    assert lists(wait_run(client, cid, asked)) == []  # (the user's own words, no click)


def calling(kind, tool, **args):
    """A call of KOLONİ's tool, as each CLI's stand-in makes it."""
    way = {"claude": "call", "copilot": "call"}.get(kind, "koloni")
    return {way: tool, "args": args, **({"wrapped": True} if kind == "agy" else {})}


def test_kolonis_list_is_no_step_or_deed_of_the_agents(make_client, wait_run, project_dir):
    client, _model = make_client([text(SIX), text("Done.")])
    cid, run_id, _snap = planned(client, project_dir, wait_run)
    work = approve(client, run_id)
    snap = wait_run(client, cid, work)
    (lead,) = [one for one in snap["agents"] if one["run_id"] == work]
    ctx = SimpleNamespace(run_id=work, agent_id=lead["id"])
    long_ago = datetime.now(UTC) - timedelta(days=1)
    with client.app.state.session_factory() as session:
        assert client.app.state.runner._risk_earlier(session, ctx) == []
        assert [one["steps"] for one in record.rows(session, long_ago)] == [1]


@EVERY
@pytest.mark.parametrize("native", [True, False])
def test_whatever_cli_runs_it_the_list_is_there_and_goes_on(
    chat,  # noqa: F811
    kind,
    native,  # noqa: F811
    wait_run,
    project_dir,
):
    """Its approved work: told of the list as KOLONİ wrote it, its session gone on in as ever - and
    its document marked by that list, as no change of the CLI's."""
    calls = (kind, native) != ("claude", True)  # (that stand-in makes no call to KOLONİ's server)
    if calls:
        asked = [calling(kind, "agree_first", way="plan", plan=SIX), {"say": "It is on its card."}]
    else:
        chat.client.patch(
            f"/api/conversations/{chat.cid}", json={"plan_first": "plan"}, headers=OWN
        )
        asked = [{"say": SIX}]
    chat.stand.plan(asked)
    run_id = chat("do six things, a plan first")["runs"][-1]["id"]
    now = [row(1, "completed"), *(row(n, after=[1], who="Coder") for n in range(2, 7))]
    update = [calling(kind, "update_plan", steps=now)] if calls else []
    chat.stand.plan([*update, {"say": "Done."}])
    work = approve(chat.client, run_id)
    snap = wait_run(chat.client, chat.cid, work, 30.0)
    assert snap["runs"][-1]["status"] == "completed", snap["runs"][-1]["error"]
    ready = {"steps": [row(n) for n in range(1, 7)]}
    assert lists(snap, work) == [ready, *([{"steps": now}] if calls else [])]
    told = re.sub(r"\\+n", "\n", chat.stand.record()["stdin"])  # (its prompt is JSON)
    listed = "\n".join(f"{n}. Part {n}" for n in range(1, 7))
    assert PLAN_LISTED.format(steps=listed) in told and LISTED_CALL not in told
    assert "carry out the approved plan below" in told
    (document,) = documents(project_dir).values()
    done = "x" if calls else " "
    assert document.startswith(f"- [{done}] 1. Part 1\n- [ ] 2. Part 2\n")
    assert snap["file_changes"] == []


# --- sent with the plan, before it is approved ----------------------------------------------------


def test_what_was_sent_beside_a_plan_is_its_steps_only_where_the_numbers_are_the_cards():
    card = [row(n) for n in range(1, 5)]
    sent = [{**row(n, after=[1] if n > 1 else []), "step": f"Do {n}"} for n in range(1, 5)]
    now = plan_list.as_proposed(card, card, card, sent)
    assert now == [row(n, after=[1] if n > 1 else []) for n in range(1, 5)]  # (the card's words)
    # Nothing is guessed, as on the page.
    bare = [{key: one[key] for key in ("step", "status")} for one in sent]
    others = [[], sent[:3], [*sent, row(5)], [*sent[:3], bare[3]], bare, [*sent[:3], sent[2]]]
    lost = [*sent[:3], sent[3] | {"after": [9]}]
    # (The card's own words, at other places than the card has them.)
    crossed = [row(1), row(3, after=[2]), row(2, after=[1]), row(4)]
    for other in (*others, lost, crossed):
        assert plan_list.as_proposed(card, card, card, other) == card
        assert plan_list.as_sent(card, card, other) == {}


# A step put between others before approval, as models send it: the old ones keep their numbers.
PUT_IN = {1: [], 2: [], 5: [1, 2], 3: [5], 4: [3]}
PAGES = ["Write the menu page", "Write the hours page", "Proofread", "Link them", "Try it"]
WHO = ["Coder", "Coder", "Reviewer", "Coder", "Tester"]
IN_PLACE = [[], [], [1, 2], [3], [4]]


def test_steps_sent_with_other_numbers_than_the_cards_have_its_places():
    card = [row(n) for n in range(1, 6)]
    sent = [{**row(n, after=on), "step": f"Do {n}"} for n, on in PUT_IN.items()]
    now = plan_list.as_proposed(card, card, card, sent)
    assert now == [row(n, after=on) for n, on in enumerate(IN_PLACE, 1)]
    # One left out: what waited for it waits for what it did; and which each was sent as.
    left = [one for one in card if one["id"] != 3]
    now = plan_list.as_proposed(left, card, card, sent)
    assert [one["after"] for one in now] == [[], [], [1, 2], [4]]
    assert plan_list.as_sent(card, card, sent) == dict(enumerate(sent, 1))


def test_only_the_order_sent_before_tells_an_old_number_by_itself():
    approved = {n: f"Part {n}" for n in range(1, 4)}
    sent = {n: row(old) for n, old in enumerate((1, 3, 2), 1)}
    other = [row(1, step="A"), row(3, step="B"), row(2, step="C")]
    now = plan_list.in_plans_words(other, sent, approved)
    assert [one["step"] for one in now] == ["Part 1", "Part 2", "Part 3"]
    # In the approved plan's order its numbers are the approved one's; so is a part of the list.
    for given in ([other[0], other[2], other[1]], other[1:]):
        assert plan_list.in_plans_words(given, sent, approved) == given


def test_words_sent_for_two_steps_tell_neither():
    approved = {1: "Write it", 2: "Read the page", 3: "Write more", 4: "Read the rest"}
    words = ["Write it", "Review", "Write more", "Review"]
    sent = {n: row(n, step=one) for n, one in enumerate(words, 1)}
    now = plan_list.in_plans_words(list(sent.values()), sent, approved)
    assert [one["step"] for one in now] == words  # (so its number does)
    del approved[4]  # (nor where one of the two was left out)
    now = plan_list.in_plans_words(list(sent.values()), sent, approved)
    assert [one["step"] for one in now] == words


@pytest.mark.parametrize(
    ("third", "said", "role", "is_on"),
    [
        ("pending", 3, "Coder", 4),
        ("inProgress", 3, "Coder", 3),  # to mend what the third step's Reviewer found
        ("inProgress", 7, "Coder", 5),  # no step has it now
        ("inProgress", 9, "Coder", 9),  # nor had it before
    ],
)
def test_the_number_an_agent_is_opened_with_is_the_one_of_now_where_that_step_is_begun(
    third, said, role, is_on
):
    who = ["Coder", "Coder", "Reviewer", "Coder", "Tester"]
    steps = [row(n, who=one) for n, one in enumerate(who, 1)]
    steps[2]["status"] = third
    sent = {n: row(old) for n, old in enumerate((1, 2, 5, 3, 7), 1)}
    assert plan_list.meant(steps, sent, said, role) == is_on


@pytest.mark.parametrize("words", ["the card's", "its own", "others each time"])
def test_the_model_may_go_on_with_the_numbers_it_sent_before_the_approval(
    make_client, wait_run, project_dir, words
):
    """Its number of the third step is that of the last one on the card."""

    def own(*done):
        more = {"the card's": "", "its own": "Do: "}.get(words, f"After {len(done)}: ")
        said = [more + one for one in PAGES]
        return [
            {"id": n, "step": one, "after": on, "who": who}
            | {"status": "completed" if n in done else "pending"}
            for (n, on), one, who in zip(PUT_IN.items(), said, WHO, strict=True)
        ]

    client, model = make_client(
        {
            "Lead": [
                step(call("update_plan", {"steps": own()}, "u")),
                text(as_left(*PAGES)),
                step(call("update_plan", {"steps": own(1, 2)}, "v")),
                step(call("spawn_agent", {"role": "Reviewer", "task": "a", "step": 5}, "a")),
                step(call("spawn_agent", {"role": "Tester", "task": "b", "step": 5}, "b")),
                step(call("update_plan", {"steps": own(1, 2, 5)}, "w")),
                text("Done."),
            ],
            "Reviewer": [text("Read")],
            "Tester": [text("Tried")],
        }
    )
    cid, run_id, _snap = planned(client, project_dir, wait_run)
    work = approve(client, run_id)
    snap = wait_run(client, cid, work)

    def kept(*done):
        return [
            {"id": n, "step": one, "after": on, "who": who}
            | {"status": "completed" if n in done else "pending"}
            for n, (one, on, who) in enumerate(zip(PAGES, IN_PLACE, WHO, strict=True), 1)
        ]

    assert lists(snap, work) == [{"steps": kept(*done)} for done in ((), (1, 2), (1, 2, 3))]
    # The number said is that of a Tester's step now: only a Tester stands there.
    at = {one["name"]: one["step"] for one in agents_of(client, cid) if one["depth"]}
    assert at == {"Reviewer": 3, "Tester": 5}
    assert "“Proofread” is 3" in tool_result(model.calls_of["Lead"][-1], "v")


@pytest.mark.parametrize(
    ("change", "at"),
    [
        ({}, 3),  # (seen live with luna: 5 was the number of the third)
        ({4: {"who": "a third agent"}}, 5),  # no step of the Orchestrator's own
        ({4: {"after": [1, 2]}}, 5),  # it can begin
        ({4: {"status": "inProgress"}}, 5),  # it has begun
        ({2: {"status": "completed"}}, 5),  # the one it was is over
    ],
)
def test_an_old_number_the_roles_do_not_tell_is_known_by_what_can_have_begun(
    make_client, wait_run, project_dir, change, at
):
    who = ["Coder", "Coder", "a third agent", "Coder", "the Orchestrator"]

    def of(ids, orders):
        return [
            {"id": n, "step": one, "status": "pending", "after": on, "who": by}
            for n, one, on, by in zip(ids, PAGES, orders, who, strict=True)
        ]

    now = of(range(1, 6), IN_PLACE)
    for n, state in enumerate(("completed", "completed", "inProgress")):
        now[n]["status"] = state
    for n, more in change.items():
        now[n] |= more
    client, _model = make_client(
        {
            "Lead": [
                step(call("update_plan", {"steps": of(PUT_IN, PUT_IN.values())}, "u")),
                text(as_left(*PAGES)),
                step(call("update_plan", {"steps": now}, "v")),
                step(call("spawn_agent", {"role": "Coder", "task": "a", "step": 5}, "a")),
                text("Done."),
            ],
            "Coder": [text("Read")],
        }
    )
    cid, run_id, _snap = planned(client, project_dir, wait_run)
    wait_run(client, cid, approve(client, run_id))
    assert [one["step"] for one in agents_of(client, cid) if one["depth"]] == [at]


def test_a_step_nobody_said_the_order_of_keeps_the_one_it_was_drawn_in():
    card = [row(n) for n in range(1, 5)]
    # Drawn 1 and 2 side by side, 3 under 2, 4 under all three.
    sent = [row(1), row(2, who="Coder"), row(3, after=[2]), row(4)]
    now = plan_list.as_proposed([card[0], *card[2:]], card, card, sent)
    assert [one["after"] for one in now] == [[], [], [1, 3]]
    now = plan_list.as_proposed(card[:2], card, card, sent)
    assert [one["after"] for one in now] == [[], []]
    # Where it was said of none, they stay as they were sent: one under the other.
    assert plan_list.as_proposed(card[:2], card, card, card) == card[:2]


@pytest.mark.parametrize("numbered", [True, False])
@pytest.mark.parametrize("by", ["Plan first", "agree_first"])
def test_a_list_sent_anew_before_the_card_has_its_own_numbers(
    make_client, wait_run, project_dir, by, numbered
):
    """Found by a review: merged by its words into the first, a step put in took the number 4, the
    others kept theirs, and the tests stood before the work."""
    words = ["Keep addresses", "Address page", "Show it", "Test it"]
    whole = [
        {"id": n, "step": one, "status": "pending", "after": [n - 1] if n > 1 else [], "who": one}
        for n, one in enumerate(words, 1)
    ]
    first = [one | {"id": n} for n, one in enumerate((whole[0], *whole[2:]), 1)]
    first = [one | {"after": [one["id"] - 1] if one["id"] > 1 else []} for one in first]
    said = [first, whole]
    if not numbered:  # (as haiku sends them)
        said = [[{k: v for k, v in one.items() if k != "id"} for one in steps] for steps in said]
    plan = as_left(*words)
    card = [step(call("agree_first", {"way": "plan", "plan": plan}, "a")), text("On its card.")]
    client, model = make_client(
        [
            step(call("update_plan", {"steps": said[0]}, "u")),
            step(call("update_plan", {"steps": said[1]}, "v")),
            *([text(plan)] if by == "Plan first" else card),
            text("Done."),
        ]
    )
    if by == "Plan first":
        cid, run_id, snap = planned(client, project_dir, wait_run)
    else:
        cid, run_id = begin(client, project_dir, "full_auto")
        snap = wait_run(client, cid, run_id)
    assert lists(snap)[-1] == {"steps": whole}
    assert "Numbers" not in tool_result(model.calls[2], "v")
    work = approve(client, run_id)
    assert lists(wait_run(client, cid, work), work) == [{"steps": whole}]


def test_many_steps_left_out_that_wait_for_each_other_take_no_time():
    card = [row(n) for n in range(1, 31)]
    sent = [row(n, after=[*range(1, n)]) for n in range(1, 31)]
    ends = plan_list.as_proposed([row(1), row(30)], card, card, sent)
    assert ends == [row(1, after=[]), row(30, after=[1])]


def as_left(*words, out=(), added=()):
    """A plan's text as its card sends it: these steps, numbered, some left out, some added."""
    lines = [f"{n}. {one}" for n, one in enumerate(words, 1)]
    text = "\n".join(lines)
    text += f"\n\n{LEFT_OUT[0]}\n" + "\n".join(f"- {lines[n - 1]}" for n in out) if out else ""
    return text + (f"\n\n{ADDED[0]}\n" + "\n".join(f"- {one}" for one in added) if added else "")


ONE, TWO, THREE, FOUR, FIVE, LAST = APPROVED.values()
WAITS = {1: [], 2: [1], 3: [2], 4: [2], 5: [3, 4], 6: [5]}
# The text as approved, and what each of its steps waits for ({}: no order is said, nor who).
CHOSEN = {
    "as it was": (None, WAITS),
    "one left out, one added": (
        as_left(*APPROVED.values(), out=[2], added=["Tell them"]),
        {1: [], 3: [1], 4: [1], 5: [3, 4], 6: [5], 7: None},
    ),
    "one changed": (as_left(ONE, TWO, "My own", FOUR, FIVE, LAST), WAITS),
    "two changed side by side": (as_left(ONE, TWO, "My own", "Mine too", FIVE, LAST), WAITS),
    "the last changed, the one before it left out, one added": (
        as_left(ONE, TWO, THREE, FOUR, FIVE, "My own", out=[5], added=["Tell them"]),
        {1: [], 2: [1], 3: [2], 4: [2], 6: [3, 4], 7: None},
    ),
    "one changed, one put in before it": (
        as_left("First this", ONE, TWO, "My own", FOUR, FIVE, LAST),
        {1: None, 2: [], 3: [2], 4: [3], 5: [3], 6: [4, 5], 7: [6]},
    ),
    "two in the other order, another changed": (
        as_left(ONE, "My own", FOUR, THREE, FIVE, LAST),
        {1: [], 2: [1], 3: [2], 4: [2], 5: [4, 3], 6: [5]},
    ),
    "one put before the one it waited for": (
        as_left(TWO, ONE, THREE, FOUR, FIVE, LAST),
        {1: [], 2: [], 3: [1], 4: [1], 5: [3, 4], 6: [5]},
    ),
    # Nobody can tell which of the card's these are: no order rather than a wrong one.
    "one changed and moved": (
        as_left(ONE, TWO, FOUR, "My own", FIVE, LAST),
        {1: [], 2: [1], 3: [2], 4: None, 5: [2, 3], 6: [5]},
    ),
    "one taken out of the text, the next changed": (
        as_left(ONE, TWO, "My own", FIVE, LAST),
        {1: [], 2: [1], 3: None, 4: [2], 5: [4]},
    ),
    "another plan": (as_left(*(f"New {n}" for n in range(1, 7))), dict.fromkeys(range(1, 7))),
}


@pytest.mark.parametrize(
    ("by", "chosen"),
    [("Plan first", "as it was"), *(("agree_first", chosen) for chosen in CHOSEN)],
)
def test_an_approved_plans_steps_keep_what_was_said_of_them_beside_it(
    make_client, wait_run, project_dir, by, chosen
):
    waits = {1: [], 2: [1], 3: [2], 4: [2], 5: [3, 4], 6: [5]}
    # (in other words than the card's, as haiku and luna send them)
    sent = [{**row(n, after=on, who="Coder"), "step": f"Do {n}"} for n, on in waits.items()]
    shown = step(call("update_plan", {"steps": sent}, "u"))
    card = step(call("agree_first", {"way": "plan", "plan": SIX}, "a"))
    first = by == "Plan first"
    then = [text(SIX)] if first else [card, text("On its card.")]
    client, model = make_client([shown, *then, text("Done.")])
    if first:
        cid, run_id, snap = planned(client, project_dir, wait_run)
        assert tool_result(model.calls[1], "u") == PLAN_SHOWN.format(k=0, m=6)
    else:
        cid, run_id = begin(client, project_dir, "full_auto")
        snap = wait_run(client, cid, run_id)
    assert snap["runs"][-1]["plan"]["text"] == SIX and lists(snap) == [{"steps": sent}]
    system = model.calls[0][0]["content"]
    assert (PLAN_MAP in system, STEPS_PROMPT in system) == (first, not first)
    offered = {one["function"]["name"]: str(one) for one in model.tool_args[0]}
    assert "update_plan" in offered and (first or PLAN_MAP in offered["agree_first"])
    assert not first or not {"git", "note_decision", "stop_agent"} & {*offered}

    approved, now = CHOSEN[chosen]
    work = approve(client, run_id, **({"text": approved} if approved else {}))
    snap = wait_run(client, cid, work)
    words = approved_steps(approved or SIX)
    said = {n: {} if on is None else {"after": on, "who": "Coder"} for n, on in now.items()}
    assert words.keys() == now.keys()
    kept = [{**row(n, **said[n]), "step": one} for n, one in words.items()]
    assert lists(snap, work) == [{"steps": kept}]


@EVERY
@pytest.mark.parametrize("native", [True, False])
def test_whatever_cli_plans_it_may_send_its_steps_with_the_plan(chat, kind, native):  # noqa: F811
    if (kind, native) == ("codex", True):
        pytest.skip("it plans a step at a time (test_plan_first.py): not this stand-in's protocol")
    url = f"/api/conversations/{chat.cid}"
    chat.client.patch(url, json={"plan_first": "plan"}, headers=OWN)
    calls = (kind, native) != ("claude", True)  # (that stand-in makes no call to KOLONİ's server)
    sent = [row(n, after=[1] if n > 1 else [], who="Coder") for n in range(1, 7)]
    chat.stand.plan([*([calling(kind, "update_plan", steps=sent)] if calls else []), {"say": SIX}])
    snap = chat("do six things")
    assert snap["runs"][-1]["plan"]["text"].strip() == SIX
    assert lists(snap) == ([{"steps": sent}] if calls else [])
    told = str(chat.stand.record())
    assert PLAN_MAP in told and STEPS_PROMPT not in told


@pytest.mark.parametrize("kind", ["codex"])
@pytest.mark.parametrize("native", [True])
def test_codexs_own_plan_takes_no_approved_plans_place(chat, kind, wait_run):  # noqa: F811
    own = [{"step": "Look around", "status": "inProgress"}, {"step": "Do it", "status": "pending"}]
    chat.stand.plan([{"plan": own}, calling(kind, "agree_first", way="plan", plan=SIX)])
    snap = chat("do six things, a plan first")
    assert lists(snap) == [{"steps": own}]  # (elsewhere it is the request's list, as before)
    # ...there it only marks the steps it has in the plan's words; the list and the rest stay.
    marked = [
        {"step": "Part 2", "status": "inProgress"},
        {"step": "part 1.", "status": "completed"},
    ]
    chat.stand.plan([{"plan": own}, {"plan": [*own, *marked]}, {"say": "Done."}])
    work = approve(chat.client, snap["runs"][-1]["id"])
    snap = wait_run(chat.client, chat.cid, work, 30.0)
    rest = [row(n) for n in range(3, 7)]
    assert lists(snap, work) == [
        {"steps": [row(1), row(2), *rest]},
        {"steps": [row(1, "completed"), row(2, "inProgress"), *rest]},
    ]


@pytest.mark.parametrize("kind", ["codex"])
@pytest.mark.parametrize("native", [True])
def test_codexs_own_plan_leaves_when_it_is_done(chat, kind):  # noqa: F811
    steps = [{"step": "Look", "status": "inProgress"}, {"step": "Do it", "status": "pending"}]
    points = [{"point": "It runs", "met": False}]
    ticked = [{"step": "Look", "status": "completed"}, {"step": "Do it", "status": "completed"}]
    said = calling(kind, "update_plan", steps=steps, done_when=points)
    chat.stand.plan([said, {"plan": ticked}, {"say": "Done."}])
    assert lists(chat("look and do it")) == [
        {"steps": steps, "done_when": points},
        {"steps": ticked, "done_when": points},
    ]


@pytest.mark.parametrize("kind", ["codex"])
@pytest.mark.parametrize("native", [True])
def test_codexs_own_plan_keeps_the_numbers_of_the_list_it_goes_on_with(chat, kind):  # noqa: F811
    own = [
        {"step": "Look", "status": "completed"},
        {"step": "Do it", "status": "inProgress"},
        {"step": "Tell", "status": "pending"},
    ]
    listed = [
        {"id": 2, "step": "Look", "status": "inProgress"},
        {"id": 4, "step": "Do it", "status": "pending", "after": [2]},
    ]
    said = calling(kind, "update_plan", steps=listed)
    chat.stand.plan([said, {"plan": own}, {"say": "Done."}])
    assert lists(chat("look, do it and tell"))[-1] == {
        "steps": [
            {"id": 2, "step": "Look", "status": "completed"},
            {"after": [2], "id": 4, "step": "Do it", "status": "inProgress"},
            {"id": 5, "step": "Tell", "status": "pending", "added": True},
        ]
    }


def test_a_second_approved_plan_has_a_list_of_its_own(make_client, wait_run, project_dir):
    client, _model = make_client(
        [text("1. A\n2. B"), text("Done."), text("1. C\n2. D\n3. E"), text("Done.")]
    )
    cid, run_id, _snap = planned(client, project_dir, wait_run)
    first = approve(client, run_id)
    wait_run(client, cid, first)
    second = say(client, cid, "and now the rest")  # (Plan first is still on)
    wait_run(client, cid, second)
    work = approve(client, second)
    snap = wait_run(client, cid, work)
    assert [
        [one["step"] for one in kept["steps"]] for at in (first, work) for kept in lists(snap, at)
    ] == [
        ["A", "B"],
        ["C", "D", "E"],
    ]


def test_after_stop_go_on_begins_a_list_of_its_own(make_client, wait_run, project_dir):
    held = Gate()
    rest = [{"step": "The rest", "status": "inProgress"}, {"step": "Test", "status": "pending"}]
    client, model = make_client(
        [
            text(SIX),
            held.step(text("x")),
            step(call("update_plan", {"steps": rest})),
            text("Done."),
        ]
    )
    cid, run_id, _snap = planned(client, project_dir, wait_run)
    client.patch(f"/api/conversations/{cid}", json={"plan_first": "off"}, headers=OWN)
    work = approve(client, run_id)
    held.wait_partial()
    client.post(f"/api/runs/{work}/cancel", headers=OWN)
    held.release()
    wait_run(client, cid, work)
    after = say(client, cid, "go on")
    snap = wait_run(client, cid, after)
    assert lists(snap, work) == [{"steps": [row(n) for n in range(1, 7)]}]
    assert lists(snap, after) == [{"steps": rest}]
    assert "The user sees its steps as your list" not in model.calls[-1][0]["content"]


# --- the answer a report wakes, and an agent's step -----------------------------------------------


def test_the_order_comes_back_in_the_answer_a_report_wakes(make_client, wait_run, project_dir):
    gate = Gate()
    said = {
        "steps": [row(1, "inProgress", who="Coder"), row(2, after=[1], who="Tester")],
        "done_when": [{"point": "A is in", "met": False}],
    }
    later = {"steps": [{"id": 1, "step": "Part 1", "status": "completed"}, row(2, "inProgress")]}
    client, model = make_client(
        {
            "Lead": [
                text("1. Part 1\n2. Part 2"),
                step(call("update_plan", said, "p1"), bg("Coder", "do A", "s1")),
                text("Coder is at work on it"),
                step(call("update_plan", later, "p2")),
                text("A is in."),
            ],
            "Coder": [gate.step(text("A done"))],
        }
    )
    cid, run_id, _snap = planned(client, project_dir, wait_run)
    work = approve(client, run_id)
    wait_run(client, cid, work)
    until_true(lambda: work in client.app.state.runner._answer_over)
    gate.release()
    woken = woken_one(client, cid, 30)
    told = STEPS_SO_FAR.format(steps=plan_list.told(said["steps"], said["done_when"]))
    assert "2. Part 2 (pending; after 1; who: Tester)" in told
    of_woken = model.calls_of["Lead"][3:]
    bare = [m for m in of_woken[0] if m["role"] == "assistant" and not m.get("content")]
    assert all(m.get("tool_calls") for m in bare), bare
    assert len(of_woken) == 2 and all(told in one[0]["content"] for one in of_woken)
    assert not any("The user sees its steps as your list" in one[0]["content"] for one in of_woken)
    snap = settled(client, cid, 30)
    assert lists(snap, woken.id) == [
        {
            "steps": [
                row(1, "completed", who="Coder"),
                row(2, "inProgress", after=[1], who="Tester"),
            ],
            "done_when": said["done_when"],  # (left unsaid, it stands)
        }
    ]


def test_a_woken_answer_can_still_say_what_showed_it(make_client, wait_run, project_dir):
    """All steps done and a point still open: the answer a report wakes is told of the list."""
    gate = Gate()
    done = {
        "steps": [row(1, "completed"), row(2, "completed")],
        "done_when": [{"point": "A is in", "met": True}],
    }
    client, model = make_client(
        {
            "Lead": [
                step(call("update_plan", done, "p1"), bg("Coder", "do A", "s1")),
                text("Coder is at work on it"),
                text("A is in."),
            ],
            "Coder": [gate.step(text("A done"))],
        }
    )
    cid, run_id = begin(client, project_dir)
    wait_run(client, cid, run_id)
    until_true(lambda: run_id in client.app.state.runner._answer_over)
    gate.release()
    woken_one(client, cid, 30)
    settled(client, cid, 30)
    assert plan_list.NOT_MET.format(points="“A is in”") in tool_result(
        model.calls_of["Lead"][1], "p1"
    )
    assert "- A is in (not met)" in model.calls_of["Lead"][2][0]["content"]


@pytest.mark.usefixtures("kept_roles")
def test_an_agents_record_says_its_step_and_a_message_may_move_it(
    make_client, wait_run, project_dir
):
    client, model = make_client(
        {
            "Lead": [
                step(
                    call("spawn_agent", {"role": "Coder", "task": "a", "step": "2"}, "a"),
                    call("spawn_agent", {"role": "Scout", "task": "b", "step": 2}, "b"),
                    call("spawn_agent", {"role": "Tester", "task": "c", "step": "two"}, "c"),
                    call("spawn_agent", {"role": "Reviewer", "task": "d"}, "d"),
                ),
                step(
                    call("message_agent", {"to": "Coder", "message": "mend it", "step": 1}, "e"),
                    call("message_agent", {"to": "Scout", "message": "look again"}, "f"),
                ),
                text("ok"),
                step(call("message_agent", {"to": "Coder", "message": "more", "step": 3}, "g")),
                text("ok"),
            ],
            "Coder": [text("A done")] * 3,
            "Scout": [text("B done")] * 2,
            "Tester": [text("C done")],
            "Reviewer": [spawn("Scout", "x"), text("D done")],
        }
    )
    cid, run_id = begin(client, project_dir)
    snap = wait_run(client, cid, run_id)
    assert {one["name"]: one["step"] for one in snap["agents"]} == {
        "Lead": None,
        "Coder": 1,
        "Scout": 2,  # (two agents may work on one step; a message with none moves nobody)
        "Tester": None,
        "Reviewer": None,
    }
    assert "no argument" not in str(model.calls_of["Lead"][-1])
    # Gone on with in a later answer it is another agent's record, with that answer's step.
    asked = say(client, cid, "go on")
    snap = wait_run(client, cid, asked)
    assert [one["step"] for one in snap["agents"] if one["run_id"] == asked] == [None, 3]


def test_only_who_has_a_list_is_offered_the_step(make_client, wait_run, project_dir):
    client, model = make_client(
        {
            "Lead": [spawn("Planner", "plan it"), text("ok")],
            "Planner": [text("planned")],
        }
    )
    cid, run_id = begin(client, project_dir)
    wait_run(client, cid, run_id)
    has = [
        "step" in tool["function"]["parameters"]["properties"]
        for tools in model.tool_args
        for tool in tools or []
        if tool["function"]["name"] in ("spawn_agent", "message_agent")
    ]
    assert True in has
    for tools in model.tool_args:
        names = {t["function"]["name"]: t["function"]["parameters"]["properties"] for t in tools}
        for name in {"spawn_agent", "message_agent"} & names.keys():
            assert ("step" in names[name]) is ("update_plan" in names)


@pytest.mark.parametrize(
    "going, who, step_of",
    [
        (["inProgress", "pending"], None, 1),
        (["inProgress"] * 2, None, None),
        (["inProgress"] * 2, "a coder", 2),
        (["completed", "pending"], "Coder", 2),
        (["inProgress", "pending"], "Reviewer", 1),
    ],
)
def test_an_agent_opened_for_no_step_is_on_the_one_it_can_only_be_for(
    make_client, wait_run, project_dir, going, who, step_of
):
    """Seen live (28 Dec 2026): luna opened three agents in step 1 and named the step of none."""
    steps = [row(n, status) for n, status in enumerate(going, 1)]
    steps[1] |= {"who": who} if who else {}
    client, model = make_client(
        {
            "Lead": [
                step(call("update_plan", {"steps": steps}, "p")),
                step(call("spawn_agent", {"role": "Coder", "task": "a"}, "a")),
                text("ok"),
            ],
            "Coder": [text("A done")],
        }
    )
    cid, run_id = begin(client, project_dir)
    snap = wait_run(client, cid, run_id)
    assert {one["name"]: one["step"] for one in snap["agents"]} == {"Lead": None, "Coder": step_of}
