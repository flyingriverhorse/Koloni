"""The steps of an approved plan as the request's list (0.2.4): KOLONİ writes them itself, numbered,
as the user approved them; what the Orchestrator says of its steps - what they wait for, who does
them, why one is left out - stays on record and comes back in the answer a report wakes; and an
agent's record says the step it was opened for. KOLONİ holds nobody to an order."""

import json
import re
from pathlib import Path

import pytest

from app.agent import plan_list
from app.agent.plan_document import ADDED, LEFT_OUT, approved_steps
from app.agent.words import PLAN_LISTED, PLAN_STEPS
from app.checked.proof import LISTED_CALL
from app.toolbox.tools_at_work import PLAN_SHOWN, STEPS_SO_FAR
from tests.conftest import Gate
from tests.test_agree_first import PLAN
from tests.test_background_spawn import bg, tool_result
from tests.test_chat_flow import text
from tests.test_outlive_scenarios import a_repository, until_true  # noqa: F401  (a fixture)
from tests.test_plain_chat_scenarios import say
from tests.test_plan_document import approve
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


def row(own, status="pending", **more):
    return {"id": own, "step": f"Part {own}", "status": status, **more}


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
    assert approved_steps(case["text"]) == case["words"]


def test_a_step_left_out_is_none_and_the_users_own_lines_are_the_last():
    whole = (
        f"{PLAN}\n3. Tell them\n\n{LEFT_OUT[1]}\n- 2. Test it\n\n{ADDED[0]}\n- **a** button\n- x"
    )
    assert approved_steps(f"{whole}\n\n## Details\n\n1. a.py") == [
        "Add the export",
        "Tell them",
        "a button",
        "x",
    ]
    assert approved_steps("1. a \ue0007\ue000 `b`\n2. " + "**a " * 5000)[0] == "a 7 b"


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
    points = [
        {"point": "It exports", "met": True},
        {"point": "It is tested", "met": True, "shown_by": f"14 of 14 {SECRET}"},
        {"met": True, "shown_by": "nothing"},
    ]
    (bare, shown) = plan_list.shown_points(points)
    assert bare == {"point": "It exports", "met": False, "shown_by": ""}  # (nothing showed it)
    assert shown["met"] and SECRET not in shown["shown_by"]
    assert plan_list.shown_steps("no") == plan_list.shown_points(None) == []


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
        {**row(2, after=[], who="Coder", why="asked for"), "step": "part 2."},  # (1 is gone)
        {"id": 4, "step": "More", "status": "pending"},
        row(3, "completed", after=[]),  # (why it was taken up again is over with it)
        {"id": 5, "step": "Twice", "status": "pending"},
    ]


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
        row(2, "left_out"),  # (its why was of another state)
        row(3, "inProgress"),
        row(4, "left_out", why="not needed"),
        row(5, "left_out"),
        row(6),
        {"id": 7, "step": "Mend the build", "status": "pending", "added": True},
    ]
    said = plan_list.NO_WHY.format(ids="2, 5") + plan_list.WORDS_KEPT.format(ids="3")
    assert told == said
    # Dropped again, what was said of them stands, and is not asked for again; done stays done.
    again = [one for one in steps if one["id"] not in (1, 4)]
    again, told = plan_list.brought_up(again, [row(1, "completed"), *steps[1:]], APPROVED)
    assert (again[0], again[3], told) == (row(1, "completed"), steps[3], "")


def test_with_no_ids_at_all_nobody_can_tell_what_was_dropped():
    before = [row(n, after=[1] if n == 2 else []) for n in APPROVED]
    given = [{"step": "Part 1", "status": "completed"}, {"step": "The rest", "status": "pending"}]
    steps, told = plan_list.brought_up(given, before, APPROVED)
    assert steps[:6] == [row(1, "completed", after=[]), *before[1:]]
    assert steps[6] == {"id": 7, "step": "The rest", "status": "pending", "added": True}
    assert told == plan_list.AS_THEY_WERE.format(ids="2, 3, 4, 5, 6")


def test_an_answer_that_goes_on_reads_all_that_was_said():
    steps = [row(1, "completed"), row(2, "left_out", after=[1], who="Coder", why="done by 1")]
    points = [
        {"point": "It exports", "met": True, "shown_by": "a file"},
        {"point": "It is quick", "met": False, "shown_by": ""},
    ]
    assert plan_list.told(steps, points) == (
        "1. Part 1 (completed)\n2. Part 2 (left_out; after 1; who: Coder; why: done by 1)\n"
        "Done when (done_when):\n- It exports (met, shown by: a file)\n- It is quick (not met yet)"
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
    ready = [{"id": n, "step": one, "status": "pending"} for n, one in enumerate(words, 1)]
    assert lists(snap) == [{"steps": ready}]
    # (no call of the model's: Codex's "my tools are off" as a first answer is still tried again)
    runner = client.app.state.runner
    assert [runner._calls_of(one) for one in runner._ctxs.values() if one.run_id == work] == [0]
    held.release()
    snap = wait_run(client, cid, work)
    (_listed, now) = lists(snap)
    assert [(one["id"], one["step"], one["status"]) for one in now["steps"]] == [
        (1, "Part 1", "inProgress"),
        *((n, one, "left_out") for n, one in enumerate(words[1:], 2)),
    ]
    # The model is told of the list, and never that it made the call.
    sent = model.calls_of["Lead"]
    listed = "\n".join(f"{n}. {one}" for n, one in enumerate(words, 1))
    assert [PLAN_LISTED.format(steps=listed) in one[0]["content"] for one in sent] == [
        False,
        *[True] * (len(sent) - 1),
    ]
    assert LISTED_CALL not in str(sent) and not any("tool_calls" in one for one in sent[1])
    assert tool_result(sent[-1], "p") == PLAN_SHOWN.format(k=1, m=1) + plan_list.NO_WHY.format(
        ids="2, 3, 4, 5, 6"
    )
    assert PLAN_STEPS not in str(sent)
    # No empty word of the assistant's stands for it, in this answer or in a later one: a real
    # provider refuses such a message.
    wait_run(client, cid, say(client, cid, "thanks"))
    sent = model.calls_of["Lead"]
    assert [one["role"] for one in sent[1]][-1] == "user"
    empty = [m for one in sent for m in one if m["role"] == "assistant" and not m.get("content")]
    assert all(m.get("tool_calls") for m in empty), empty


@pytest.mark.parametrize("plan", ["I would add it, then test it.", "1. Add it"])
def test_a_plan_that_is_no_list_is_listed_by_the_model_as_before(
    make_client, wait_run, project_dir, plan
):
    client, model = make_client([text(plan), text("Done.")])
    cid, run_id, _snap = planned(client, project_dir, wait_run)
    snap = wait_run(client, cid, approve(client, run_id))
    assert lists(snap) == [] and PLAN_STEPS in model.calls[-1][0]["content"]


def test_change_and_an_ordinary_message_list_nothing(make_client, wait_run, project_dir):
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


@EVERY
@pytest.mark.parametrize("native", [True, False])
def test_whatever_cli_runs_it_the_list_is_there_and_goes_on(chat, kind, native, wait_run):  # noqa: F811
    """Its approved work: told of the list as KOLONİ wrote it, its session gone on in as ever."""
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


@pytest.mark.parametrize("kind", ["codex"])
@pytest.mark.parametrize("native", [True])
def test_codexs_own_plan_takes_no_approved_plans_place(chat, kind, wait_run):  # noqa: F811
    own = [{"step": "Look around", "status": "inProgress"}, {"step": "Do it", "status": "pending"}]
    chat.stand.plan([{"plan": own}, calling(kind, "agree_first", way="plan", plan=SIX)])
    snap = chat("do six things, a plan first")
    assert lists(snap) == [{"steps": own}]  # (elsewhere it is the request's list, as before)
    chat.stand.plan([{"plan": own}, {"say": "Done."}])
    work = approve(chat.client, snap["runs"][-1]["id"])
    snap = wait_run(chat.client, chat.cid, work, 30.0)
    assert lists(snap, work) == [{"steps": [row(n) for n in range(1, 7)]}]


# --- the answer a report wakes, and an agent's step -----------------------------------------------


def test_the_order_comes_back_in_the_answer_a_report_wakes(make_client, wait_run, project_dir):
    gate = Gate()
    points = [{"point": "It exports", "met": False, "shown_by": ""}]
    said = {
        "steps": [row(1, "inProgress", who="Coder"), row(2, after=[1], who="Tester")],
        "done_when": points,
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
    told = STEPS_SO_FAR.format(steps=plan_list.told(said["steps"], points))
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
            "done_when": points,
        }
    ]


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
