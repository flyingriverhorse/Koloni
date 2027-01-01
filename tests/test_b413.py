"""B-413 (REA's R219-R220, PLAN-T112-05: three teams, a room, messages between leads; the
Orchestrator ended on `step_limit` after the work was in the project): it had the app's 25 and
B-398's 8 for each led team - 49 - and spent them on its own work no count per team covers, with
no Continue card at depth 0. (Teams went in 0.2.1; the Orchestrator's long turn is checked
alone.) No agent counts steps (since 0.2.0), and since 18 Dec 2026 KOLONİ stops none for repeating
itself either: what it counts (the same failure `signs.AGAIN_AT` times, `signs.IDLE_AT` calls in a
row that bring nothing new) is told to the agent and its opener as a fact; the tokens and money
the user set, and Stop, hold it."""

import asyncio
import json
import re
import sys
import threading
import time
from types import SimpleNamespace

import pytest

from app.agent.limits_mixin import AGENT_NUDGE, OPENER_TOLD
from app.config import load_settings
from app.llm.model_client import ModelUnavailable
from app.main import create_app
from app.toolbox import signs
from tests.conftest import answer_question, asks_user, scaled
from tests.fakes import ScriptedModel
from tests.kept_helpers import agent
from tests.keyed import TestClient
from tests.test_backlog import setup as backlog_setup
from tests.test_backlog_auto import auto, tasks, worked
from tests.test_backlog_auto import until as task_until
from tests.test_chat_flow import start_in_mode, text
from tests.test_claim_scenarios import write
from tests.test_parallel import SPAWN_BOTH
from tests.test_spawn import begin, call, spawn, step
from tests.turn_helpers import HeldClock, fire, lead_timers

OWN = {"Origin": "http://127.0.0.1:8790"}
IDLE = signs.IDLE.format(count=signs.IDLE_AT)
LOOP = signs.IDLE_AT + 1  # (the first call is new; the next IDLE_AT repeat it)
NUDGE = AGENT_NUDGE.format(why=IDLE)
SAME_ERROR = (
    "with the same arguments and the same error, with no change of this turn on record and no "
    "command of its own succeeding in between."
)


def looks(n, start=0):  # (each another call: none is the same as one before it)
    return [
        step(call("list_dir", {"path": f"nowhere{i}"}, f"k{i}")) for i in range(start, start + n)
    ]


def circles(n, start=0):  # (the same call, with the same result, again and again)
    return [step(call("list_dir", {}, f"c{i}")) for i in range(start, start + n)]


# --- a long, honest turn: no count of steps ------------------------------------------------------


def test_the_orchestrator_takes_60_steps_and_ends(make_client, wait_run, project_dir):
    client, model = make_client([*looks(60), text("looked everywhere")])
    cid, run_id = begin(client, project_dir)
    snap = wait_run(client, cid, run_id, timeout=30)
    assert agent(snap, "Lead")["status"] == "completed", agent(snap, "Lead")["error"]
    assert len(model.calls) == 61


class Looking(ScriptedModel):
    """A CLI session for the Lead: a message and a call of another path, 60 times."""

    session = True

    def __init__(self):
        super().__init__([])
        self.looked = 0

    async def run_session(
        self,
        model_id,
        messages,
        tools,
        call_tool,
        on_text,
        on_message=None,
        effort=None,
        on_live=None,
    ):
        for i in range(60):
            await on_text(f"Looking at nowhere{i}.")
            await call_tool("list_dir", json.dumps({"path": f"nowhere{i}"}))
            self.looked += 1
        await on_text("looked everywhere")
        return SimpleNamespace(input_tokens=5, output_tokens=1, model=None)


def test_a_session_orchestrator_takes_60_steps_and_ends(settings_env, wait_run, project_dir):
    cli = Looking()
    with TestClient(
        create_app(load_settings(settings_env), model=cli), base_url="http://127.0.0.1:8790"
    ) as client:
        client.headers["Origin"] = OWN["Origin"]
        cid, run_id = begin(client, project_dir)
        snap = wait_run(client, cid, run_id, timeout=30)
    assert (snap["runs"][0]["status"], cli.looked) == ("completed", 60), snap["runs"][0]["error"]


# --- going round in circles ----------------------------------------------------------------------


def test_a_looping_orchestrator_is_told_once_and_goes_on_with_no_card_and_no_stop(
    make_client, wait_run, project_dir
):
    # (18 Dec 2026: the count stays a fact, the stop goes - no card, the user has Stop)
    client, model = make_client([*circles(3 * LOOP), text("I could not find it")])
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id, timeout=30)
    assert (snap["runs"][0]["status"], snap["questions"]) == ("completed", []), snap["runs"]
    assert len(model.calls) == 3 * LOOP + 1
    # told once, with its 11th call's result: never again however long it goes on
    assert NUDGE in str(model.calls[LOOP]) and NUDGE not in str(model.calls[LOOP - 1])
    assert str(model.calls[-1]).count(NUDGE) == 1
    assert agent(snap, "Lead")["sign"]["text"].startswith("list_dir returned the same result")


def test_told_once_it_finds_another_way_and_ends_with_no_card(make_client, wait_run, project_dir):
    client, model = make_client([*circles(LOOP), *looks(3), text("found it another way")])
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id, timeout=20)
    assert (snap["runs"][0]["status"], snap["questions"]) == ("completed", [])
    assert NUDGE in str(model.calls[LOOP])


def test_the_same_failure_five_times_is_told_too(make_client, wait_run, project_dir):
    gone = [
        step(call("read_file", {"path": "gone.py"}, f"g{i}")) for i in range(2 * signs.AGAIN_AT)
    ]
    client, model = make_client([*gone, text("gone.py is not there")])
    cid, run_id = begin(client, project_dir)
    snap = wait_run(client, cid, run_id, timeout=20)
    assert (snap["runs"][0]["status"], snap["questions"]) == ("completed", [])
    said = AGENT_NUDGE.format(why=f"read_file failed 5 times {SAME_ERROR}")
    assert said in str(model.calls[signs.AGAIN_AT]), model.calls[signs.AGAIN_AT]


def test_agents_that_fail_the_same_way_are_one_failure_whatever_their_names(
    make_client, wait_run, project_dir
):
    # (no limit on their number holds an Orchestrator that opens one after another, 29 Dec 2026)
    refused = {
        name: [ModelUnavailable("the key was refused")]
        for name in ("Coder", *(f"Coder {n}" for n in range(2, signs.AGAIN_AT + 2)))
    }
    lead = [spawn("Coder", "do A", f"s{n}") for n in range(signs.AGAIN_AT + 1)]
    client, model = make_client({"Lead": [*lead, text("the key is refused")], **refused})
    cid, run_id = begin(client, project_dir)
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    told = [str(one) for one in model.calls_of["Lead"]]
    third = f"[Counted by KOLONİ: spawn_agent failed {signs.SIGN_AT} times {SAME_ERROR}]"
    assert third in told[signs.SIGN_AT] and third not in told[signs.SIGN_AT - 1]
    said = AGENT_NUDGE.format(why=f"spawn_agent failed {signs.AGAIN_AT} times {SAME_ERROR}")
    assert said in told[signs.AGAIN_AT] and said not in told[signs.AGAIN_AT - 1]


# --- a To-do run: the task is blocked with why, and the next one runs -----------------------------


def test_what_counts_as_a_repeat():
    counts = signs.Counts()
    for _ in range(3):  # (the same call with the same words is a repeat)
        counts.heard("read_file", "{}", "the same")
    assert counts.idle == 2
    counts.moved()
    for _ in range(11):  # (a fan-out of one call in one step is one)
        counts.heard("list_dir", "{}", "hello.py", step="m1")
    assert counts.idle == 0
    counts.heard("list_dir", "{}", "hello.py", step="m2")
    assert counts.idle == 1
    to_lead = json.dumps({"to": "Coder", "message": "how far?"})
    counts.wrote_to(to_lead)  # (to one it had not written to: a move)
    assert counts.idle == 0
    counts.heard("list_dir", "{}", "hello.py")
    counts.wrote_to(to_lead)  # (to the same one again: none)
    counts.heard("list_dir", "{}", "hello.py")
    assert counts.idle == 1


def test_the_same_answered_question_again_is_a_repeat_counted_as_any():
    # (the review's S1: "You asked this N times" differed each time - no sign, and every ask new)
    from app.agent.questions_mixin import ASKED_AGAIN

    counts, args, said = signs.Counts(), '{"question": "Which db?"}', []
    for n in range(3, 12):  # (from the third ask, told the answer stands)
        out = ASKED_AGAIN.format(answer='"sqlite"')
        found = counts.failed("ask_user", args, out)
        said.append((counts.heard("ask_user", args, out, step=n), counts.idle, found))
    assert [new for new, _idle, _found in said] == [True] + [False] * 8
    assert [idle for _new, idle, _found in said] == list(range(9))
    assert said[2][2]["count"] == signs.SIGN_AT and said[2][2]["kind"] == "same_failure"
    assert counts.going_round(said[4][2]).startswith("ask_user failed 5 times")


def test_heard_says_whether_a_call_is_new():
    counts = signs.Counts()
    assert counts.heard("read_file", "{}", "the same") is True
    assert counts.heard("read_file", "{}", "the same") is False
    assert counts.heard("read_file", "{}", "another") is True  # (another result: new)
    counts.moved()
    assert counts.heard("read_file", "{}", "the same") is True
    # (a repeat in one step says what its first said: a fan-out of one call is one)
    assert [counts.heard("list_dir", "{}", "a.py", step="m1") for _ in range(3)] == [True] * 3
    assert [counts.heard("list_dir", "{}", "a.py", step="m2") for _ in range(3)] == [False] * 3
    assert counts.idle == 1


def held_until(box, name, steps, result):
    """A step given once the agent `name` was asked for its `steps`-th step: what it called
    before has run and been counted by then. Never waits past its limit: it fails instead."""

    async def held(on_delta):
        deadline = time.monotonic() + scaled(20)
        while len(box["model"].calls_of.get(name, [])) < steps:
            assert time.monotonic() < deadline, f"{name} never came to step {steps}"
            await asyncio.sleep(0.01)
        return result

    return held


GONE = call("read_file", {"path": "gone.py"}, "g")  # (fails the same way every time)


def test_a_siblings_change_does_not_start_a_circling_agents_counts_again(
    make_client, wait_run, project_dir
):
    # (the Tester reads a file that is not there; the Coder writes a file between each read)
    box: dict = {}
    client, box["model"] = make_client(
        {
            "Lead": [SPAWN_BOTH, text("both back")],
            "Coder": [
                held_until(box, "Tester", 2, step(write("a0.txt", "0"))),
                held_until(box, "Tester", 3, step(write("a1.txt", "1"))),
                text("written"),
            ],
            "Tester": [
                step(GONE),
                held_until(box, "Coder", 2, step(GONE)),
                held_until(box, "Coder", 3, step(GONE)),
                text("looked"),
            ],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id, timeout=30)
    assert agent(snap, "Coder")["status"] == "completed", agent(snap, "Coder")["error"]
    assert (
        (agent(snap, "Tester")["sign"] or {}).get("text", "").startswith("read_file failed 3 times")
    ), agent(snap, "Tester")["sign"]


def test_its_own_change_starts_its_counts_again(make_client, wait_run, project_dir):
    own = [
        part
        for i in range(3)
        for part in (step(GONE), step(write(f"a{i}.txt", str(i))))  # (it edits between)
    ]
    client, _model = make_client(
        {"Lead": [spawn("Coder"), text("back")], "Coder": [*own, step(GONE), text("done")]}
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id, timeout=30)
    assert agent(snap, "Coder")["sign"] is None, agent(snap, "Coder")["sign"]


# --- a sub-agent going round in circles: told once, never stopped; its opener told (18 Dec) ------


def told(tool):
    """The word to an agent that goes on repeating `tool`, as far as it names it."""
    return f"KOLONİ counted of your work: {tool}"


def opener_told(why, name="Coder"):
    return OPENER_TOLD.format(name=name, why=why)


def fails(n):  # (the same failing call, n times)
    return [step(GONE) for _ in range(n)]


def coder_circling(make_client, project_dir, coder, mode="full_auto"):
    client, model = make_client({"Lead": [spawn("Coder"), text("the Coder could not")], **coder})
    cid, run_id = begin(client, project_dir, mode=mode)
    return client, model, cid, run_id


def lead_heard(model):
    return [m["content"] for m in model.calls_of["Lead"][1] if m["role"] == "tool"][0]


def test_a_circling_sub_agent_is_told_once_and_goes_on_its_opener_told_the_counts(
    make_client, wait_run, project_dir
):
    client, model, cid, run_id = coder_circling(
        make_client,
        project_dir,
        {"Coder": [*fails(3 * signs.AGAIN_AT), text("gone.py is not there")]},
    )
    snap = wait_run(client, cid, run_id, timeout=30)
    coder = agent(snap, "Coder")
    seen = model.calls_of["Coder"]
    # told with its 5th call's result, not before, and once; never stopped
    assert told("read_file") in str(seen[signs.AGAIN_AT]), seen[signs.AGAIN_AT]
    assert told("read_file") not in str(seen[signs.AGAIN_AT - 1])
    assert str(seen[-1]).count(told("read_file")) == 1
    assert len(seen) == 3 * signs.AGAIN_AT + 1, len(seen)
    assert (coder["status"], coder["error"]) == ("completed", None), coder
    # its opener told once, at the fifth, as the agent is - no card, no line
    lead = str(model.calls_of["Lead"][1])
    assert opener_told(f"read_file failed {signs.AGAIN_AT} times {SAME_ERROR}") in lead, lead
    assert lead.count(opener_told("")) == 1, lead
    assert snap["questions"] == []
    assert lead_heard(model).startswith("Coder finished.")
    assert snap["runs"][0]["status"] == "completed"


def test_streaks_of_three_between_its_own_changes_tell_the_opener_nothing(
    make_client, wait_run, project_dir
):
    # (the review's S2: told at each sign reached, a growing log or a test failing again after
    # each edit gave its opener a note every third call - now only the word at the fifth is)
    streaks = [
        part for i in range(4) for part in (*fails(signs.SIGN_AT), step(write(f"a{i}.txt", str(i))))
    ]
    client, _model, cid, run_id = coder_circling(
        make_client, project_dir, {"Coder": [*streaks, text("gone.py is not there")]}
    )
    snap = wait_run(client, cid, run_id, timeout=30)
    notes = [m for m in snap["messages"] if m["content"].startswith(opener_told(""))]
    assert notes == [], notes
    assert agent(snap, "Coder")["status"] == "completed", agent(snap, "Coder")["error"]


def test_ten_calls_that_bring_nothing_new_are_told_too(make_client, wait_run, project_dir):
    client, model, cid, run_id = coder_circling(
        make_client,
        project_dir,
        {"Coder": [*circles(LOOP), *circles(LOOP, LOOP), text("found nothing")]},
    )
    snap = wait_run(client, cid, run_id, timeout=30)
    seen = model.calls_of["Coder"]
    assert NUDGE in str(seen[LOOP]) and len(seen) == 2 * LOOP + 1, len(seen)
    assert agent(snap, "Coder")["status"] == "completed", agent(snap, "Coder")["error"]
    assert opener_told(IDLE) in str(model.calls_of["Lead"][1])
    assert snap["runs"][0]["status"] == "completed"


def test_told_once_a_sub_agent_that_finds_another_way_ends_its_work(
    make_client, wait_run, project_dir
):
    client, model, cid, run_id = coder_circling(
        make_client, project_dir, {"Coder": [*circles(LOOP), *looks(3), text("found it")]}
    )
    snap = wait_run(client, cid, run_id, timeout=30)
    assert NUDGE in str(model.calls_of["Coder"][LOOP])
    assert agent(snap, "Coder")["status"] == "completed", agent(snap, "Coder")["error"]
    assert snap["runs"][0]["status"] == "completed"


def test_an_unattended_turns_sub_agent_is_not_stopped_either(make_client, wait_run, project_dir):
    # (a To-do task's turn: nobody may be there - its sub-agent is told all the same, never
    # stopped for repeating; the turn's own clocks still hold it)
    client, model = make_client(
        {
            "Lead": [spawn("Coder"), text("one done"), text("never said")],
            "Coder": [*fails(2 * signs.AGAIN_AT), text("gone.py is not there")],
        }
    )
    pid, _ = backlog_setup(client, project_dir, "one")
    auto(client, pid, True)
    assert worked(client, wait_run, pid, "one")["status"] == "completed"
    cid, _run_id = first_run(client, pid)
    snap = client.get(f"/api/conversations/{cid}").json()
    assert agent(snap, "Coder")["status"] == "completed", agent(snap, "Coder")["error"]
    assert len(model.calls_of["Coder"]) == 2 * signs.AGAIN_AT + 1 and snap["questions"] == []


class Repeating(ScriptedModel):
    """A CLI session for every agent: the Lead opens a Coder, and once it is back (finished or
    failed) answers with what it heard of it; the Coder makes the same call up to 20 times - a read of `path` (one
    not there fails), each after the message `says` where there is one."""

    session = True

    def __init__(self, says="", path="gone.py"):
        super().__init__([])
        self.says, self.path = says, path
        self.coder: list[str] = []
        self.lead_heard = ""

    async def run_session(
        self,
        model_id,
        messages,
        tools,
        call_tool,
        on_text,
        on_message=None,
        effort=None,
        on_live=None,
    ):
        done = SimpleNamespace(input_tokens=5, output_tokens=1, model=None)
        if "Your name here is" in str(messages[0]["content"]):  # (the Coder)
            for _ in range(20):
                if self.says:
                    await on_text(self.says)
                _ok, said, _images = await call_tool("read_file", json.dumps({"path": self.path}))
                self.coder.append(said)
            await on_text("never said")
            return done
        back = "Coder finished" in str(messages[1:]) or "Coder failed" in str(messages[1:])
        if not self.lead_heard and back:
            self.lead_heard = str(messages)
            await on_text("the Coder could not")
            return done
        await call_tool("spawn_agent", json.dumps({"role": "Coder", "task": "read gone.py"}))
        await on_text("opened the Coder")
        return done


def test_a_session_cli_sub_agent_is_told_with_its_koloni_calls_result_and_goes_on(
    settings_env, wait_run, project_dir
):
    cli = Repeating()
    with TestClient(
        create_app(load_settings(settings_env), model=cli), base_url="http://127.0.0.1:8790"
    ) as client:
        client.headers["Origin"] = OWN["Origin"]
        cid, run_id = begin(client, project_dir, mode="full_auto")
        snap = wait_run(client, cid, run_id, timeout=30)
    # told with its 5th call's result, once; all its 20 calls run
    assert told("read_file") in cli.coder[signs.AGAIN_AT - 1], cli.coder
    assert sum(told("read_file") in one for one in cli.coder) == 1, cli.coder
    assert len(cli.coder) == 20, cli.coder
    assert agent(snap, "Coder")["status"] == "completed", agent(snap, "Coder")
    assert opener_told(f"read_file failed {signs.AGAIN_AT} times") in cli.lead_heard
    assert snap["runs"][0]["status"] == "completed" and snap["questions"] == []


# --- the same message again and again (0.1.11) ---------------------------------------------------


def test_the_same_message_counts_and_anything_new_starts_it_again():
    counts = signs.Counts()
    assert [counts.said("Let me check.") for _ in range(2)] == [None, None]
    sign = counts.said("  Let me\n check. ")  # (the same words, however spaced)
    assert sign is not None and (sign["count"], sign["text"]) == (
        3,
        "it wrote the same message 3 times with nothing new between.",
    )
    assert counts.going_round(None) is None
    counts.heard("read_file", "{}", "something new")  # (a call heard as new: back to 0)
    assert [counts.said("Let me check.") for _ in range(2)] == [None, None]
    counts.moved()  # (something moved: back to 0)
    assert [counts.said("Let me check.") for _ in range(2)] == [None, None]
    assert [counts.said(empty) for empty in ("", "  \n")] == [None, None]  # (never counted)
    assert counts.said("Something else.") is None  # (another message: a row of its own)
    for _ in range(signs.AGAIN_AT - 1):
        counts.said("Something else.")
    assert counts.going_round(None) == "it wrote the same message 5 times with nothing new between."


def test_a_sub_agent_that_writes_the_same_message_with_the_same_call_is_told(
    settings_env, wait_run, project_dir
):
    cli = Repeating("Let me check the file.", "hello.py")
    with TestClient(
        create_app(load_settings(settings_env), model=cli), base_url="http://127.0.0.1:8790"
    ) as client:
        client.headers["Origin"] = OWN["Origin"]
        cid, run_id = begin(client, project_dir, mode="full_auto")
        snap = wait_run(client, cid, run_id, timeout=30)
    # (its first read is new: the five in a row are its 2nd to 6th messages; told with the 6th
    # call's result, once - and all its 20 calls run)
    said = "it wrote the same message 5 times with nothing new between."
    assert AGENT_NUDGE.format(why=said) in cli.coder[5], cli.coder
    assert sum(AGENT_NUDGE.format(why=said) in one for one in cli.coder) == 1, cli.coder
    # (KOLONİ's own word: never under the mark that says the user's)
    assert not any(re.search(r"\[KOLONİ [0-9a-f]{8}\]", one) for one in cli.coder), cli.coder
    assert len(cli.coder) == 20, cli.coder
    assert agent(snap, "Coder")["status"] == "completed", agent(snap, "Coder")["error"]
    assert snap["runs"][0]["status"] == "completed" and snap["questions"] == []


def test_the_same_words_before_different_work_are_not_a_loop(make_client, wait_run, project_dir):
    rounds = [
        part
        for i in range(6)
        for part in (
            step(write(f"a{i}.txt", str(i)), content="Editing."),
            step(call("read_file", {"path": "hello.py"}, f"r{i}"), content="Running the tests."),
        )
    ]
    client, _model, cid, run_id = coder_circling(
        make_client, project_dir, {"Coder": [*rounds, text("all six")]}
    )
    snap = wait_run(client, cid, run_id, timeout=30)
    coder = agent(snap, "Coder")
    assert (coder["status"], coder["sign"]) == ("completed", None), coder


# --- the review's findings ------------------------------------------------------------------------


def test_the_same_command_again_and_again_is_going_round(make_client, wait_run, project_dir):
    # (a command that succeeded is no move: it is judged by what it said)
    command = "cd" if sys.platform == "win32" else "pwd"
    runs = [step(call("run_command", {"command": command}, f"r{i}")) for i in range(2 * LOOP)]
    client, model = make_client([*runs, text("the same each time")])
    cid, run_id = start_in_mode(client, project_dir, "full_auto")
    snap = wait_run(client, cid, run_id, timeout=60)
    assert (snap["runs"][0]["status"], snap["questions"]) == ("completed", [])
    assert "KOLONİ counted of your work: its last 10 calls each repeated" in str(model.calls[-1])


def test_the_unattended_limits_are_settings_of_the_app(client):
    client.headers.update(OWN)
    assert client.get("/api/unattended").json() == {"stuck_minutes": 30, "turn_hours": 8}
    for wrong in (
        {"stuck_minutes": 4},
        {"stuck_minutes": 1441},
        {"turn_hours": 0},
        {"turn_hours": 73},
        {"turn_hours": "8"},
    ):
        assert client.put("/api/unattended", json=wrong).status_code == 422
    assert client.put("/api/unattended", json={"stuck_minutes": 45}).json() == {
        "stuck_minutes": 45,
        "turn_hours": 8,
    }
    assert client.put("/api/unattended", json={"turn_hours": None}).json() == {
        "stuck_minutes": 45,
        "turn_hours": None,
    }  # (no ceiling)
    assert (
        client.put(
            "/api/unattended", json={"turn_hours": 5}, headers={"Origin": "http://evil.example"}
        ).status_code
        == 403
    )


def todo_held(make_client, project_dir, monkeypatch, *script):
    """A project with two tasks, the runner's clock held: (client, clock, pid)."""
    client, _model = make_client(list(script))
    clock = client.app.state.runner.call_later = HeldClock()
    pid, _ids = backlog_setup(client, project_dir, "one", "two")
    return client, clock, pid


def first_run(client, pid):
    cid = tasks(client, pid)["one"]["conversation_id"]
    return cid, client.get(f"/api/conversations/{cid}").json()["runs"][-1]["id"]


def test_a_todo_task_that_keeps_changing_files_has_no_hour_its_clock_starts_again(
    make_client, wait_run, project_dir, monkeypatch
):
    from tests.test_backlog_auto import full_auto

    writes = [
        step(call("write_file", {"path": f"part{i}.txt", "content": str(i)}, f"w{i}"))
        for i in range(4)
    ]
    client, clock, pid = todo_held(
        make_client, project_dir, monkeypatch, *writes, text("all four parts"), text("two done")
    )
    full_auto(client, pid)
    auto(client, pid, True)
    assert worked(client, wait_run, pid, "one")["status"] == "completed"
    stuck = [t for t in clock.set if t.delay == 30 * 60]
    # its 30 minutes start again at each file it changed; no hour holds it, only the ceiling
    assert len([t for t in stuck if t.cancelled]) >= 4
    assert not [t for t in clock.set if t.delay == 60 * 60]
    assert [t.delay for t in clock.set if t.delay > 30 * 60] == [8 * 3600]  # (its turn's ceiling)


class Silent(ScriptedModel):
    """A CLI session for every Lead: it looks once and then says nothing more - no message open,
    no command, nobody below it: idle - for its first `hangs` runs; then it is done."""

    session = True

    def __init__(self, hangs):
        super().__init__([])
        self.hangs, self.runs = hangs, 0

    async def run_session(
        self,
        model_id,
        messages,
        tools,
        call_tool,
        on_text,
        on_message=None,
        effort=None,
        on_live=None,
    ):
        self.runs += 1
        await on_text("Looking.")
        await call_tool("list_dir", "{}")
        if self.runs <= self.hangs:
            await asyncio.sleep(3600)
        await on_text("done")
        return SimpleNamespace(input_tokens=5, output_tokens=1, model=None)


@pytest.fixture
def silent_todo(settings_env, project_dir, monkeypatch):
    """Turns on two tasks' words on a Silent Lead, its clock held: (client, clock, pid)."""
    opened = []

    def make(hangs):
        client = TestClient(
            create_app(load_settings(settings_env), model=Silent(hangs)),
            base_url="http://127.0.0.1:8790",
        )
        client.__enter__()
        opened.append(client)
        clock = client.app.state.runner.call_later = HeldClock()
        pid, _ = backlog_setup(client, project_dir, "one", "two")
        return client, clock, pid

    yield make
    for client in opened:
        client.__exit__(None, None, None)


def idle_run(client, clock, pid, ended=()):
    """The task "one"'s run at work and idle: (cid, run_id)."""
    cid = task_until(lambda: tasks(client, pid)["one"]["conversation_id"])
    run_id = task_until(
        lambda: next(
            (
                r["id"]
                for r in client.get(f"/api/conversations/{cid}").json()["runs"]
                if r["id"] not in ended
            ),
            None,
        )
    )
    task_until(
        lambda: any(
            t["name"] == "list_dir" and t["status"] == "succeeded"
            for t in client.get(f"/api/conversations/{cid}").json()["tool_calls"]
            if t["run_id"] == run_id
        )
    )
    return cid, run_id


def test_nothing_moving_for_its_minutes_ends_the_turn_with_why(silent_todo, wait_run):
    from app.agent.limits_mixin import NO_PROGRESS

    client, clock, pid = silent_todo(hangs=2)
    auto(client, pid, True)
    ended: list[str] = []
    cid, run_id = idle_run(client, clock, pid, ended)
    fire(client, lead_timers(clock, 30 * 60.0)[-1])
    run = next(r for r in wait_run(client, cid, run_id, timeout=20)["runs"] if r["id"] == run_id)
    assert (run["status"], run["error"]) == (
        "failed",
        NO_PROGRESS.format(minutes=30),
    )  # (never cancelled: its work kept)


@pytest.mark.parametrize("what", ["command", "file", "agent"])
def test_what_is_under_way_keeps_its_clock_from_ending_it(silent_todo, wait_run, what):
    # (a long command, a native CLI's own edit on record, an agent below it at work)
    from app.db.models import Command, FileChange, now

    client, clock, pid = silent_todo(hangs=1)
    auto(client, pid, True)
    cid, run_id = idle_run(client, clock, pid)
    snap = client.get(f"/api/conversations/{cid}").json()
    lead = next(a["id"] for a in snap["agents"] if a["depth"] == 0)
    row = {
        "command": lambda: Command(
            run_id=run_id,
            agent_id=lead,
            command="train --long",
            location="host",
            timeout_seconds=7200,
            status="running",
        ),
        "file": lambda: FileChange(
            run_id=run_id,
            agent_id=lead,
            path="model.py",
            kind="create",
            after_content="x",
            after_sha="0" * 64,
            status="in_copy",
            origin="cli",
        ),
        "agent": lambda: None,
    }[what]()
    if row is None:  # (a step of its work, as `_counted` notes it: not an answer to a message)
        client.app.state.runner._worked_below[run_id] = now()
    else:
        with client.app.state.runner._factory() as session:
            session.add(row)
            session.commit()
    (timer,) = lead_timers(clock, 30 * 60.0)
    fire(client, timer)
    run = next(
        r for r in client.get(f"/api/conversations/{cid}").json()["runs"] if r["id"] == run_id
    )
    assert run["status"] == "running" and lead_timers(clock, 30 * 60.0)  # (its clock again)
    client.post(f"/api/runs/{run_id}/cancel")


def test_a_slow_model_step_keeps_its_clock_from_ending_it(
    make_client, wait_run, project_dir, monkeypatch
):
    from tests.conftest import Gate

    step_held = Gate()
    client, clock, pid = todo_held(
        make_client, project_dir, monkeypatch, step_held.step(text("one done")), text("two done")
    )
    auto(client, pid, True)
    step_held.wait_partial()  # (a model step under way: its message is open)
    fire(client, lead_timers(clock, 30 * 60.0)[-1])
    step_held.release()
    assert worked(client, wait_run, pid, "one")["status"] == "completed"


def test_a_todo_task_that_waits_for_the_user_is_spared_by_its_ceiling_too(
    make_client, wait_run, project_dir, monkeypatch
):
    asks = asks_user()  # (its turn waits for the user)
    client, clock, pid = todo_held(
        make_client, project_dir, monkeypatch, asks, text("one done"), text("two done")
    )
    auto(client, pid, True)
    cid = task_until(
        lambda: (
            tasks(client, pid)["one"]["waiting"] and tasks(client, pid)["one"]["conversation_id"]
        )
    )
    fire(client, lead_timers(clock, 8 * 3600.0)[0])  # (its hours are up while its card waits)
    snap = client.get(f"/api/conversations/{cid}").json()
    assert snap["runs"][-1]["status"] == "waiting_approval"
    assert lead_timers(clock, 60.0)  # (looked at again a minute later)
    answer_question(client, cid)
    assert worked(client, wait_run, pid, "one")["status"] == "completed"


def test_a_todo_task_that_waits_for_the_user_is_not_stuck(
    make_client, wait_run, project_dir, monkeypatch
):
    # (a To-do task's question waits for the user)
    asks = asks_user()  # (its turn waits for the user)
    client, clock, pid = todo_held(
        make_client, project_dir, monkeypatch, asks, text("one done"), text("two done")
    )
    auto(client, pid, True)
    cid = task_until(
        lambda: (
            tasks(client, pid)["one"]["waiting"] and tasks(client, pid)["one"]["conversation_id"]
        )
    )
    fire(client, lead_timers(clock, 30 * 60.0)[-1])  # (half an hour, and the user away)
    snap = client.get(f"/api/conversations/{cid}").json()
    assert snap["runs"][-1]["status"] == "waiting_approval"
    assert lead_timers(clock, 30 * 60.0)  # (its clock starts again)
    answer_question(client, cid)
    assert worked(client, wait_run, pid, "one")["status"] == "completed"


def test_the_ceiling_the_user_set_stops_a_turn_that_keeps_making_moves(
    make_client, wait_run, project_dir, monkeypatch
):
    from tests.conftest import Gate

    turn = Gate()
    client, clock, pid = todo_held(
        make_client,
        project_dir,
        monkeypatch,
        turn.step(text("never said")),
        text("fixed it"),
        text("two done"),
    )
    assert (
        client.put("/api/unattended", json={"stuck_minutes": 45, "turn_hours": 2}).status_code
        == 200
    )
    auto(client, pid, True)
    turn.wait_partial()
    cid, run_id = first_run(client, pid)
    assert lead_timers(clock, 45 * 60.0)  # (the minutes the user set)
    fire(client, lead_timers(clock, 2 * 3600.0)[0])  # (its moves kept its clock going: its hours)
    snap = wait_run(client, cid, run_id, timeout=20)
    turn.release()
    assert (snap["runs"][0]["status"], snap["runs"][0]["error"]) == (
        "failed",
        "stopped after 2 hours, the longest a To-do task's turn works: what it did is kept",
    )


def test_with_no_ceiling_a_todo_tasks_turn_has_none(
    make_client, wait_run, project_dir, monkeypatch
):
    client, clock, pid = todo_held(
        make_client, project_dir, monkeypatch, text("one done"), text("two done")
    )
    assert client.put("/api/unattended", json={"turn_hours": None}).status_code == 200
    auto(client, pid, True)
    assert worked(client, wait_run, pid, "one")["status"] == "completed"
    assert not [t for t in clock.set if t.delay > 30 * 60]


class Round(ScriptedModel):
    """A CLI session for every agent of a To-do run: the Lead's first opens a Coder and ends;
    the Coder makes one call, waits for the test (`go`), makes `more` calls - the same as its
    first, or each another - then says nothing more, with nothing open: idle. `asks`: each call is
    the same question instead, asked three times before the wait (twice for its answer, once told
    it stands), so that every one after it is told the same."""

    session = True

    def __init__(self, same, more=4, asks=False):
        super().__init__([])
        self.same, self.more, self.leads, self.asks = same, more, 0, asks
        self.first, self.go, self.done = threading.Event(), threading.Event(), threading.Event()
        self.said: list[str] = []

    async def run_session(
        self,
        model_id,
        messages,
        tools,
        call_tool,
        on_text,
        on_message=None,
        effort=None,
        on_live=None,
    ):
        if "Your name here is" not in str(messages[0]["content"]):  # (the Lead)
            self.leads += 1
            if self.leads == 1:
                await call_tool("spawn_agent", json.dumps({"role": "Coder", "task": "look"}))
            await on_text("done")
            return SimpleNamespace(input_tokens=5, output_tokens=1, model=None)
        asked = ("ask_user", json.dumps({"question": "Which db?", "options": []}))
        for _ in range(3 if self.asks else 1):
            await call_tool(*(asked if self.asks else ("list_dir", "{}")))
        self.first.set()
        while not self.go.is_set():
            await asyncio.sleep(0.01)
        for i in range(self.more):
            if self.asks:
                self.said.append((await call_tool(*asked))[1])
                continue
            await call_tool("list_dir", "{}" if self.same else json.dumps({"path": f"n{i}"}))
        self.done.set()
        await asyncio.sleep(3600)
        return SimpleNamespace(input_tokens=5, output_tokens=1, model=None)


@pytest.mark.parametrize("same", [True, False, "asks"])
def test_a_circling_sub_agent_does_not_keep_an_unattended_turns_clock(
    settings_env, project_dir, wait_run, same
):
    # ("asks": the same answered question again and again - told the answer stands in the same
    # words each time, so it moves nothing, and its count is told at the fifth: the review's S1)
    from datetime import timedelta

    from app.agent.limits_mixin import NO_PROGRESS
    from app.db.models import now

    model = Round(bool(same), more=8 if same == "asks" else 4, asks=same == "asks")
    with TestClient(
        create_app(load_settings(settings_env), model=model), base_url="http://127.0.0.1:8790"
    ) as client:
        clock = client.app.state.runner.call_later = HeldClock()
        pid, _ = backlog_setup(client, project_dir, "one")
        auto(client, pid, True)
        assert model.first.wait(scaled(20)), "the Coder never made its first call"
        cid, run_id = first_run(client, pid)
        runner = client.app.state.runner
        # (as if its minutes went by since its first call, which was new)
        client.portal.call(
            lambda: runner._worked_below.__setitem__(run_id, now() - timedelta(minutes=31))
        )
        model.go.set()
        assert model.done.wait(scaled(20)), "the Coder never made its calls"
        fire(client, lead_timers(clock, 30 * 60.0)[-1])
        if same:  # (its calls brought nothing new: nothing moved)
            run = next(
                r for r in wait_run(client, cid, run_id, timeout=20)["runs"] if r["id"] == run_id
            )
            assert (run["status"], run["error"]) == ("failed", NO_PROGRESS.format(minutes=30))
            if same == "asks":  # (told once, with the 5th repeat of the same words: the 7th ask)
                told = [i for i, said in enumerate(model.said) if "KOLONİ counted of your" in said]
                assert told == [3], model.said
        else:  # (each brought something new: its clock starts again)
            snap = client.get(f"/api/conversations/{cid}").json()
            run = next(r for r in snap["runs"] if r["id"] == run_id)
            assert run["status"] == "running" and lead_timers(clock, 30 * 60.0)
            client.post(f"/api/runs/{run_id}/cancel")
            wait_run(client, cid, run_id, timeout=20)


@pytest.mark.parametrize("how", ["only busy", "new calls"])
def test_a_sub_agents_own_clock_keeps_no_unattended_turn_alive(
    settings_env, project_dir, wait_run, how
):
    # (the two clocks together: its own, 10 minutes in a To-do turn, comes before the turn's 30)
    from datetime import timedelta

    from app.agent.limits_mixin import NO_PROGRESS
    from app.db.models import Agent, now

    model = Round(False, more=0 if how == "only busy" else 2)
    with TestClient(
        create_app(load_settings(settings_env), model=model), base_url="http://127.0.0.1:8790"
    ) as client:
        clock = client.app.state.runner.call_later = HeldClock(agents=True)
        pid, _ = backlog_setup(client, project_dir, "one")
        auto(client, pid, True)
        assert model.first.wait(scaled(20)), "the Coder never made its first call"
        cid, run_id = first_run(client, pid)
        runner = client.app.state.runner
        coder = agent(client.get(f"/api/conversations/{cid}").json(), "Coder")["id"]
        if how == "only busy":  # (an agent it opened is at work, and moves nothing)
            with runner._factory() as session:
                session.add(
                    Agent(
                        run_id=run_id,
                        role_name="Tester",
                        name="Tester",
                        parent_agent_id=coder,
                        depth=2,
                        tools=[],
                    )
                )
                session.commit()
        client.portal.call(
            lambda: runner._worked_below.__setitem__(run_id, now() - timedelta(minutes=31))
        )
        model.go.set()
        assert model.done.wait(scaled(20)), "the Coder never made its calls"
        fire(client, runner._agent_clocks[coder])  # (its own minutes: busy, or told)
        fire(client, lead_timers(clock, 30 * 60.0)[-1])  # (then the turn's)
        if how == "only busy":
            run = next(
                r for r in wait_run(client, cid, run_id, timeout=20)["runs"] if r["id"] == run_id
            )
            assert (run["status"], run["error"]) == ("failed", NO_PROGRESS.format(minutes=30))
        else:  # (its new calls moved: the turn goes on)
            run = next(
                r
                for r in client.get(f"/api/conversations/{cid}").json()["runs"]
                if r["id"] == run_id
            )
            assert run["status"] == "running", run
            client.post(f"/api/runs/{run_id}/cancel")
            wait_run(client, cid, run_id, timeout=20)


def test_a_sub_agents_change_still_starts_the_orchestrators_counts_again(
    make_client, wait_run, project_dir
):
    # (a change of its turn is a move for the Orchestrator - the review's P2)
    from app.db.models import Agent, FileChange
    from app.llm.model_client import ToolCallRequest

    client, _model = make_client([text("hi")])
    cid, run_id = begin(client, project_dir)
    wait_run(client, cid, run_id)
    runner = client.app.state.runner
    lead = client.get(f"/api/conversations/{cid}").json()["agents"][0]["id"]
    with runner._factory() as session:
        kid = Agent(run_id=run_id, role_name="Coder", name="Coder", depth=1, tools=[])
        session.add(kid)
        session.commit()
        kid_id = kid.id
    ctx = SimpleNamespace(agent_id=lead, run_id=run_id, cid=cid, depth=0, answering=False)
    look = ToolCallRequest("x", "read_file", '{"path": "gone.py"}')
    for n in range(signs.AGAIN_AT):
        with runner._factory() as session:  # (its Coder's change lands between each)
            session.add(
                FileChange(
                    run_id=run_id,
                    agent_id=kid_id,
                    path=f"a{n}.py",
                    kind="create",
                    after_content="x",
                    after_sha="0" * 64,
                    status="applied",
                )
            )
            session.commit()
        said = runner._counted(ctx, "x", look, "failed", "no such file: gone.py")
        assert "Counted by KOLONİ" not in said, said
    assert lead not in runner._circling_told


def test_a_speech_or_an_answer_has_no_message_counted(client):
    # (a speaker makes no call: nothing would set its count back)
    runner = client.app.state.runner
    for n, one in enumerate(({"answering": True}, {"discussion": "d1"})):
        ctx = SimpleNamespace(
            agent_id=f"a{n}", cid="c", run_id="r", **{"answering": False, "discussion": None, **one}
        )
        for _ in range(signs.AGAIN_AT):
            runner._said_counted(ctx, "I agree.")
    assert runner._counts == {}


def test_an_answer_to_a_message_is_no_step_of_work_for_the_clock(
    make_client, wait_run, project_dir
):
    from app.llm.model_client import ToolCallRequest

    client, _model = make_client([text("hi")])
    cid, run_id = begin(client, project_dir)
    wait_run(client, cid, run_id)
    runner = client.app.state.runner
    lead = client.get(f"/api/conversations/{cid}").json()["agents"][0]["id"]
    look = ToolCallRequest("x", "list_dir", "{}")
    replying = SimpleNamespace(agent_id=lead, run_id=run_id, cid=cid, depth=1, answering=True)
    runner._counted(replying, "x", look, "succeeded", "hello.py")
    assert run_id not in runner._worked_below  # (a ping-pong of messages keeps nothing going)
    runner._counted(
        SimpleNamespace(**{**vars(replying), "answering": False}),
        "x",
        look,
        "succeeded",
        "hello.py\nnew.py",  # (0.1.11: a call it made before, with what it said then, is none)
    )
    assert run_id in runner._worked_below
