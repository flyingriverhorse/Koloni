"""B-413 (REA's R219-R220, PLAN-T112-05: three teams, a room, messages between leads; the
Orchestrator ended on `step_limit` after the work was in the project): it had the app's 25 and
B-398's 8 for each led team - 49 - and spent them on its own work no count per team covers, with
no Continue card at depth 0. The Orchestrator now counts no steps of its own, anywhere: its loop
guard stops it (the same failure `signs.STOP_AT` times, `signs.IDLE_STOP` calls in a row that
bring nothing new), and a limit the user set - its role's, a trigger's - still holds. In a turn
the user started the guard asks on a card; elsewhere it ends with why, and a To-do run goes on."""

import asyncio
import json
import sys
import threading
import time
from types import SimpleNamespace

import pytest

import app.toolbox.web
from app.agent.limits_mixin import CIRCLING_WAIT
from app.config import load_settings
from app.main import create_app
from app.toolbox import signs
from tests.conftest import scaled
from tests.fakes import ScriptedModel
from tests.keyed import TestClient
from tests.test_backlog import setup as backlog_setup
from tests.test_backlog_auto import auto, tasks, worked
from tests.test_backlog_auto import until as task_until
from tests.test_chat_flow import start_in_mode, text
from tests.test_chat_teams_scenarios import former
from tests.test_claim_scenarios import write
from tests.test_lead_decides import fire, lead_timers
from tests.test_parallel import SPAWN_BOTH, until
from tests.test_recipe_run_scenarios import answer, asked
from tests.test_spawn import begin, call, role_id, spawn, step
from tests.test_team_requests_scenarios import agent
from tests.turn_helpers import HeldClock

OWN = {"Origin": "http://127.0.0.1:8790"}
THREE = ("Backend / API", "Web app", "Docs")
CIRCLES = f"{signs.CIRCLING}{signs.IDLE.format(count=signs.IDLE_STOP)}"
LOOP = signs.IDLE_STOP + 1  # (the first call is new; the next IDLE_STOP repeat it)
NUDGE = (
    "KOLONİ: you seem to go round in circles: list_dir again and again, with the same "
    "result, and nothing moved in between. Try a different approach, or report what you "
    "did and end."
)


def three_teams(client, project_dir, mode="ask"):
    teams = former(client, *THREE)  # (Backend / API: a ready team until 0.1.10)
    return begin(
        client,
        project_dir,
        mode=mode,
        teams_mode="manual",
        teams=[{"team_id": teams[name]["id"]} for name in THREE],
    )


def looks(n, start=0):  # (each another call: none is the same as one before it)
    return [
        step(call("list_dir", {"path": f"nowhere{i}"}, f"k{i}")) for i in range(start, start + n)
    ]


def circles(n, start=0):  # (the same call, with the same result, again and again)
    return [step(call("list_dir", {}, f"c{i}")) for i in range(start, start + n)]


# --- a long, honest turn: no count of steps ------------------------------------------------------


def test_the_orchestrator_of_three_led_teams_takes_60_steps_and_ends(
    make_client, wait_run, project_dir
):
    client, model = make_client([*looks(60), text("looked everywhere")])
    cid, run_id = three_teams(client, project_dir)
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


def test_a_session_orchestrator_of_three_led_teams_takes_60_steps_and_ends(
    settings_env, wait_run, project_dir
):
    cli = Looking()
    with TestClient(
        create_app(load_settings(settings_env), model=cli), base_url="http://127.0.0.1:8790"
    ) as client:
        client.headers["Origin"] = OWN["Origin"]
        cid, run_id = three_teams(client, project_dir)
        snap = wait_run(client, cid, run_id, timeout=30)
    assert (snap["runs"][0]["status"], cli.looked) == ("completed", 60), snap["runs"][0]["error"]


def test_a_limit_the_user_set_on_the_lead_role_still_holds(make_client, wait_run, project_dir):
    client, model = make_client([*looks(10), text("never said")])
    client.headers["Origin"] = OWN["Origin"]
    assert (
        client.patch(f"/api/roles/{role_id(client, 'Lead')}", json={"max_steps": 6}).status_code
        == 200
    )
    cid, run_id = begin(client, project_dir)
    snap = wait_run(client, cid, run_id, timeout=20)
    assert (snap["runs"][0]["error"], len(model.calls)) == (
        "stopped at its role's limit of 6 steps",
        6,
    )


# --- going round in circles ----------------------------------------------------------------------


def test_a_looping_orchestrator_is_told_once_then_asked_on_a_card_go_on_then_stop_here(
    make_client, wait_run, project_dir
):
    client, model = make_client(
        [*circles(LOOP), *circles(LOOP, LOOP), *circles(LOOP, 2 * LOOP), text("never said")]
    )
    clock = client.app.state.runner.call_later = HeldClock()
    cid, run_id = begin(client, project_dir, mode="full_auto")  # (the user's, at Full auto too)
    card = asked(until(client, cid, asked, timeout=20))
    # the first time it was told, and went on; the card is the second time
    assert len(model.calls) == 2 * LOOP and NUDGE in str(model.calls[LOOP])
    assert card["question"].startswith(
        "The Orchestrator has no step limit, and it seems to go round in circles: its last 10 "
        "calls each repeated one it had made, with the same result"
    )
    assert card["options"] == ["Go on", "Stop here"]
    (timer,) = lead_timers(clock, CIRCLING_WAIT)
    answer(client, card, "Go on")  # (in time: its counts start again, and no second nudge)
    card = asked(
        until(client, cid, lambda s: (q := asked(s)) and q["id"] != card["id"], timeout=20)
    )
    assert timer.cancelled and len(model.calls) == 3 * LOOP
    answer(client, card, "Stop here")
    snap = wait_run(client, cid, run_id, timeout=20)
    assert (snap["runs"][0]["status"], snap["runs"][0]["error"]) == ("failed", CIRCLES)


def test_told_once_it_finds_another_way_and_ends_with_no_card(make_client, wait_run, project_dir):
    client, model = make_client([*circles(LOOP), *looks(3), text("found it another way")])
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id, timeout=20)
    assert (snap["runs"][0]["status"], snap["questions"]) == ("completed", [])
    assert NUDGE in str(model.calls[LOOP])


def test_nobody_answering_ends_the_turn_with_its_work_and_a_report_and_the_next_message_runs(
    make_client, wait_run, project_dir
):
    wrote = step(call("write_file", {"path": "notes.txt", "content": "done"}, "w1"))
    client, _model = make_client(
        [
            wrote,
            *circles(LOOP),
            *circles(LOOP, LOOP),
            text("never said"),
            text("the next one, done"),
        ]
    )
    clock = client.app.state.runner.call_later = HeldClock()
    cid, run_id = start_in_mode(client, project_dir, "full_auto")  # (the Lead writes itself)
    card = asked(until(client, cid, asked, timeout=20))
    queued = client.post(
        f"/api/conversations/{cid}/messages", json={"content": "and then?"}, headers=OWN
    )
    assert queued.status_code in (200, 201, 202), queued.text
    (timer,) = lead_timers(clock, CIRCLING_WAIT)
    fire(client, timer)  # (ten minutes, and nobody answered)
    snap = wait_run(client, cid, run_id, timeout=20)
    first = next(r for r in snap["runs"] if r["id"] == run_id)
    # its work landed, so it is completed - not cancelled: what waits behind it goes on
    assert (first["status"], first["error"]) == ("completed", None)
    assert (project_dir / "notes.txt").read_text() == "done"
    assert next(q for q in snap["questions"] if q["id"] == card["id"])["answer"] == (
        "No answer in 10 minutes"
    )
    said = [m["content"] for m in snap["messages"] if m["role"] == "koloni"]
    assert (
        "No answer in 10 minutes: the Orchestrator's turn ended here, its work kept. It had "
        "opened 0 agents and changed 1 file in the project; it got stuck repeating "
        "list_dir."
    ) in said
    later = until(client, cid, lambda s: len(s["runs"]) == 2 and s, timeout=20)
    assert wait_run(client, cid, later["runs"][-1]["id"], timeout=20)["runs"][-1]["status"] == (
        "completed"
    )


def test_the_card_that_it_seems_stuck_is_told_on_the_desktop(
    make_client, wait_run, project_dir, monkeypatch
):
    shown = []
    monkeypatch.setattr(app.toolbox.web, "has_desktop", lambda: True)
    monkeypatch.setattr(app.toolbox.web, "desktop", lambda title, said: shown.append(said))
    client, _model = make_client([*circles(LOOP), *circles(LOOP, LOOP), text("never said")])
    client.headers.update(OWN)
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    assert client.patch(f"/api/projects/{pid}", json={"notify_desktop": True}).status_code == 200
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    run_id = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}).json()[
        "run"
    ]["id"]
    card = asked(until(client, cid, asked, timeout=20))
    until(client, cid, lambda _s: shown, timeout=20)
    assert shown == [
        "The Orchestrator seems stuck: it repeated list_dir with the same result. "
        "Go on or Stop here in the chat; with no answer in 10 minutes its turn "
        "ends, its work kept."
    ]
    answer(client, card, "Stop here")
    wait_run(client, cid, run_id, timeout=20)


def test_stopped_after_the_turns_work_is_in_the_project_the_turn_is_completed(
    make_client, wait_run, project_dir
):
    # (the live B-413: the work was in the project, and the turn ended red)
    wrote = step(call("write_file", {"path": "notes.txt", "content": "done"}, "w1"))
    client, _model = make_client([wrote, *circles(LOOP), *circles(LOOP, LOOP), text("never said")])
    cid, run_id = start_in_mode(client, project_dir, "full_auto")  # (the Lead writes itself)
    answer(client, asked(until(client, cid, asked, timeout=20)), "Stop here")
    snap = wait_run(client, cid, run_id, timeout=20)
    assert (project_dir / "notes.txt").read_text() == "done"
    assert (snap["runs"][0]["status"], snap["runs"][0]["error"]) == ("completed", None)
    assert [m["content"] for m in snap["messages"] if m["role"] == "koloni"] == [
        f"The Orchestrator ended after this turn's work was in the project: {CIRCLES}"
    ]


def test_the_same_failure_five_times_stops_it_too(make_client, wait_run, project_dir):
    gone = [
        step(call("read_file", {"path": "gone.py"}, f"g{i}")) for i in range(2 * signs.STOP_AT)
    ]  # (told once, then the card)
    client, _model = make_client([*gone, text("never said")])
    cid, run_id = begin(client, project_dir)
    card = asked(until(client, cid, asked, timeout=20))
    assert "read_file failed 5 times with the same arguments and the same error" in card["question"]
    answer(client, card, "Stop here")
    snap = wait_run(client, cid, run_id, timeout=20)
    assert snap["runs"][0]["error"].startswith(f"{signs.CIRCLING}read_file failed 5 times")


# --- a To-do run: the task is blocked with why, and the next one runs -----------------------------


def test_stopped_after_a_copy_was_taken_in_the_turn_is_completed(
    make_client, wait_run, project_dir
):
    # (the live B-413's own path: a Coder's copy, its Take in, then the Orchestrator went round)
    from tests.test_claim_scenarios import write
    from tests.test_copy_scenarios import one

    opened = step(call("spawn_agent", {"role": "Coder", "task": "do it"}, "s"))
    client, _model, cid, run_id = one(
        make_client,
        project_dir,
        [step(write("a.txt", "A")), text("A done")],
        lead=[opened, *circles(LOOP), *circles(LOOP, LOOP), text("never said")],
        permission_mode="ask",
    )
    card = until(
        client, cid, lambda s: [m for m in s["merges"] if m["status"] == "pending"], timeout=20
    )["merges"][0]
    assert client.post(f"/api/merges/{card['id']}/approve").status_code == 200  # (Take in)
    answer(client, asked(until(client, cid, asked, timeout=20)), "Stop here")
    snap = wait_run(client, cid, run_id, timeout=20)
    assert (project_dir / "a.txt").read_text(encoding="utf-8") == "A"
    assert [m["status"] for m in snap["merges"]] == ["applied"]  # (by the copy's Take in)
    assert (snap["runs"][0]["status"], snap["runs"][0]["error"]) == ("completed", None)
    assert f"The Orchestrator ended after this turn's work was in the project: {CIRCLES}" in [
        m["content"] for m in snap["messages"] if m["role"] == "koloni"
    ]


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
    to_lead = json.dumps({"to": "Web app lead", "message": "how far?"})
    counts.wrote_to(to_lead)  # (to one it had not written to: a move)
    assert counts.idle == 0
    counts.heard("list_dir", "{}", "hello.py")
    counts.wrote_to(to_lead)  # (to the same one again: none)
    counts.heard("list_dir", "{}", "hello.py")
    assert counts.idle == 1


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
    cid, run_id = begin(client, project_dir, mode="full_auto", spawn_approval="never")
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
    cid, run_id = begin(client, project_dir, mode="full_auto", spawn_approval="never")
    snap = wait_run(client, cid, run_id, timeout=30)
    assert agent(snap, "Coder")["sign"] is None, agent(snap, "Coder")["sign"]


# --- a sub-agent going round in circles: told once, then stopped; its opener hears why (0.1.11) ---


def told(tool):
    return (
        f"KOLONİ: you keep repeating {tool} and nothing has changed between the calls. Try "
        "another way, or write your report and end."
    )


def fails(n):  # (the same failing call, n times)
    return [step(GONE) for _ in range(n)]


def coder_circling(make_client, project_dir, coder, mode="full_auto"):
    client, model = make_client({"Lead": [spawn("Coder"), text("the Coder could not")], **coder})
    cid, run_id = begin(client, project_dir, mode=mode, spawn_approval="never")
    return client, model, cid, run_id


def lead_heard(model):
    return [m["content"] for m in model.calls_of["Lead"][1] if m["role"] == "tool"][0]


def test_a_circling_sub_agent_is_told_once_then_stopped_and_its_lead_hears_why(
    make_client, wait_run, project_dir
):
    client, model, cid, run_id = coder_circling(
        make_client, project_dir, {"Coder": [*fails(2 * signs.STOP_AT), text("never said")]}
    )
    snap = wait_run(client, cid, run_id, timeout=30)
    coder = agent(snap, "Coder")
    seen = model.calls_of["Coder"]
    # told with its 5th call's result, not before; stopped at its 10th, as KOLONİ's own stop -
    # then its last step, with no tools (0.1.11, `_last_step`)
    assert told("read_file") in str(seen[signs.STOP_AT]), seen[signs.STOP_AT]
    assert told("read_file") not in str(seen[signs.STOP_AT - 1])
    assert len(seen) == 2 * signs.STOP_AT + 1, len(seen)
    assert coder["status"] == "failed", coder
    assert coder["error"].startswith(f"{signs.CIRCLING}read_file failed 5 times"), coder["error"]
    # no card, no line of KOLONİ's in the chat: its opener hears it, and the turn goes on
    assert snap["questions"] == []
    assert not [m for m in snap["messages"] if m["role"] == "koloni" and "circles" in m["content"]]
    heard = lead_heard(model)
    assert heard.startswith(
        "Coder failed: stopped going round in circles: read_file failed 5 times"
    )
    assert snap["runs"][0]["status"] == "completed"
    assert "the Coder could not" in [m["content"] for m in snap["messages"]]


def test_ten_calls_that_bring_nothing_new_stop_a_sub_agent_too(make_client, wait_run, project_dir):
    client, model, cid, run_id = coder_circling(
        make_client,
        project_dir,
        {"Coder": [*circles(LOOP), *circles(LOOP, LOOP), text("never said")]},
    )
    snap = wait_run(client, cid, run_id, timeout=30)
    seen = model.calls_of["Coder"]
    assert told("list_dir") in str(seen[LOOP]) and len(seen) == 2 * LOOP + 1, len(seen)  # (+ last)
    assert (agent(snap, "Coder")["status"], agent(snap, "Coder")["error"]) == ("failed", CIRCLES)
    assert lead_heard(model).startswith(f"Coder failed: {CIRCLES}")
    assert snap["runs"][0]["status"] == "completed"


def test_told_once_a_sub_agent_that_finds_another_way_ends_its_work(
    make_client, wait_run, project_dir
):
    client, model, cid, run_id = coder_circling(
        make_client, project_dir, {"Coder": [*circles(LOOP), *looks(3), text("found it")]}
    )
    snap = wait_run(client, cid, run_id, timeout=30)
    assert told("list_dir") in str(model.calls_of["Coder"][LOOP])
    assert agent(snap, "Coder")["status"] == "completed", agent(snap, "Coder")["error"]
    assert snap["runs"][0]["status"] == "completed"


def test_an_unattended_turns_sub_agent_is_stopped_the_same_way_and_the_turn_goes_on(
    make_client, wait_run, project_dir
):
    # (a To-do task's turn: nobody may be there, and no card is asked of a sub-agent anyway)
    client, model = make_client(
        {
            "Lead": [spawn("Coder"), text("one done"), text("never said")],
            "Coder": [*fails(2 * signs.STOP_AT), text("never said")],
        }
    )
    pid, _ = backlog_setup(client, project_dir, "one")
    assert client.patch("/api/settings", json={"spawn_approval": "never"}).status_code == 200
    auto(client, pid, True)
    assert worked(client, wait_run, pid, "one")["status"] == "review"
    cid, _run_id = first_run(client, pid)
    snap = client.get(f"/api/conversations/{cid}").json()
    assert agent(snap, "Coder")["error"].startswith(f"{signs.CIRCLING}read_file failed 5 times")
    # (and its last step: 0.1.11)
    assert len(model.calls_of["Coder"]) == 2 * signs.STOP_AT + 1 and snap["questions"] == []


class Repeating(ScriptedModel):
    """A CLI session for every agent: the Lead opens a Coder, and once it is back answers with
    what it heard of it; the Coder makes the same call up to 20 times - a read of `path` (one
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
        if not self.lead_heard and "Coder" in str(messages[1:]) and "failed" in str(messages[1:]):
            self.lead_heard = str(messages)
            await on_text("the Coder could not")
            return done
        await call_tool("spawn_agent", json.dumps({"role": "Coder", "task": "read gone.py"}))
        await on_text("opened the Coder")
        return done


def test_a_session_cli_sub_agent_is_stopped_at_its_next_koloni_call(
    settings_env, wait_run, project_dir
):
    cli = Repeating()
    with TestClient(
        create_app(load_settings(settings_env), model=cli), base_url="http://127.0.0.1:8790"
    ) as client:
        client.headers["Origin"] = OWN["Origin"]
        cid, run_id = begin(client, project_dir, mode="full_auto", spawn_approval="never")
        snap = wait_run(client, cid, run_id, timeout=30)
    # told with its 5th call's result; its 10th call's carries its last step's word (0.1.11), and
    # its next call ends it there, not run
    assert told("read_file") in cli.coder[signs.STOP_AT - 1], cli.coder
    assert len(cli.coder) == 2 * signs.STOP_AT, cli.coder
    coder = agent(snap, "Coder")
    assert (coder["status"], coder["error"].startswith(signs.CIRCLING)) == ("failed", True), coder
    assert "stopped going round in circles: read_file failed 5 times" in cli.lead_heard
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
    for _ in range(signs.STOP_AT - 1):
        counts.said("Something else.")
    assert counts.going_round(None) == "it wrote the same message 5 times with nothing new between."


def test_a_sub_agent_that_writes_the_same_message_with_the_same_call_is_stopped(
    settings_env, wait_run, project_dir
):
    cli = Repeating("Let me check the file.", "hello.py")
    with TestClient(
        create_app(load_settings(settings_env), model=cli), base_url="http://127.0.0.1:8790"
    ) as client:
        client.headers["Origin"] = OWN["Origin"]
        cid, run_id = begin(client, project_dir, mode="full_auto", spawn_approval="never")
        snap = wait_run(client, cid, run_id, timeout=30)
    # (its first read is new: the five in a row are its 2nd to 6th messages; told with the 6th
    # call's result, its counts start again, and the same comes once more: stopped at the 12th,
    # whose result carries its last step's word - its 13th call ends it)
    assert told("read_file") in cli.coder[5] and told("read_file") not in cli.coder[4], cli.coder
    assert len(cli.coder) == 12, cli.coder
    coder = agent(snap, "Coder")
    assert (coder["status"], coder["error"]) == (
        "failed",
        f"{signs.CIRCLING}it wrote the same message 5 times with nothing new between.",
    ), coder
    assert "Coder failed: stopped going round in circles: it wrote the same" in cli.lead_heard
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


@pytest.mark.parametrize("how", ["stop_here", "nobody_answers"])
def test_its_end_after_work_landed_waits_for_nothing_and_asks_nothing_more(
    make_client, wait_run, project_dir, how
):
    # (teams_mode "lead": "no team picked" would send it back for a step more; and nothing
    # resets its counts, so a second card would come)
    wrote = step(call("write_file", {"path": "notes.txt", "content": "done"}, "w1"))
    client, model = make_client(
        [wrote, *circles(LOOP), *circles(LOOP, LOOP), *circles(5, 50), text("never said")]
    )
    clock = client.app.state.runner.call_later = HeldClock()
    cid, run_id = begin(
        client, project_dir, mode="full_auto", lead_hands_code=False, teams_mode="lead"
    )
    card = asked(until(client, cid, asked, timeout=20))
    calls = len(model.calls)
    if how == "stop_here":
        answer(client, card, "Stop here")
    else:
        fire(client, lead_timers(clock, CIRCLING_WAIT)[0])
    snap = wait_run(client, cid, run_id, timeout=20)
    assert len(model.calls) == calls and len(snap["questions"]) == 1
    assert snap["runs"][0]["status"] == "completed"
    assert len([m for m in snap["messages"] if m["role"] == "koloni"]) == 1  # (one line of it)


def test_the_same_command_again_and_again_is_going_round(make_client, wait_run, project_dir):
    # (a command that succeeded is no move: it is judged by what it said)
    command = "cd" if sys.platform == "win32" else "pwd"
    runs = [step(call("run_command", {"command": command}, f"r{i}")) for i in range(3 * LOOP)]
    client, _model = make_client([*runs, text("never said")])
    cid, run_id = start_in_mode(client, project_dir, "full_auto")
    card = asked(until(client, cid, asked, timeout=60))
    assert "run_command" in card["question"] or "repeated" in card["question"]
    answer(client, card, "Stop here")
    assert wait_run(client, cid, run_id, timeout=20)["runs"][0]["status"] == "failed"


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
    """A To-do run of two tasks, its clock held: (client, clock, pid)."""
    client, _model = make_client(list(script))
    clock = client.app.state.runner.call_later = HeldClock()
    pid, _ = backlog_setup(client, project_dir, "one", "two")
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
    assert client.patch("/api/settings", json={"lead_work": "itself"}).status_code == 200
    auto(client, pid, True)
    assert worked(client, wait_run, pid, "one")["status"] == "review"
    stuck = [t for t in clock.set if t.delay == 30 * 60]
    # its 30 minutes start again at each file it changed; no hour holds it, only the ceiling
    assert len([t for t in stuck if t.cancelled]) >= 4
    assert not [t for t in clock.set if t.delay == 60 * 60]
    assert [t.delay for t in clock.set if t.delay > 30 * 60] == [8 * 3600] * 2  # (one a task)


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
    """A To-do run of two tasks on a Silent Lead, its clock held: (client, clock, pid)."""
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


def test_nothing_moving_for_its_minutes_blocks_the_task_and_the_next_one_runs(
    silent_todo, wait_run
):
    from app.agent.limits_mixin import NO_PROGRESS

    client, clock, pid = silent_todo(hangs=2)
    auto(client, pid, True)
    ended: list[str] = []
    for _ in range(2):  # (its turn, then its fix round: nothing moves in either)
        cid, run_id = idle_run(client, clock, pid, ended)
        fire(client, lead_timers(clock, 30 * 60.0)[-1])
        run = next(
            r for r in wait_run(client, cid, run_id, timeout=20)["runs"] if r["id"] == run_id
        )
        ended.append(run_id)
        assert (run["status"], run["error"]) == (
            "failed",
            NO_PROGRESS.format(minutes=30),
        )  # (never cancelled: the run goes on)
    one = task_until(lambda: (t := tasks(client, pid)["one"])["status"] == "blocked" and t)
    assert one["stuck"] == NO_PROGRESS.format(minutes=30)
    task_until(lambda: tasks(client, pid)["two"]["conversation_id"])
    assert worked(client, wait_run, pid, "two")["status"] == "review"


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


def test_its_end_check_waiting_for_the_machine_keeps_its_clock_from_ending_it(
    silent_todo, wait_run
):
    """0.1.11: a command has no limit, so another chat's suite may hold KOLONİ's test-run slot
    for hours: this turn's end check waiting for it (or for a copy another run holds) is no turn
    stuck - a check not done is under way (`checking`). Once it is done, nothing is."""
    from concurrent.futures import Future
    from types import SimpleNamespace

    from app.agent.limits_mixin import NO_PROGRESS

    client, clock, pid = silent_todo(hangs=1)
    auto(client, pid, True)
    cid, run_id = idle_run(client, clock, pid)
    runner = client.app.state.runner
    waiting = Future()  # (its task: waiting for the machine, not done)
    runner._checks[waiting] = SimpleNamespace(run_id=run_id, project_id=pid, call_id=None)
    (timer,) = lead_timers(clock, 30 * 60.0)
    fire(client, timer)
    run = next(
        r for r in client.get(f"/api/conversations/{cid}").json()["runs"] if r["id"] == run_id
    )
    assert run["status"] == "running"
    waiting.set_result(None)  # (it got the machine and ended: nothing under way now)
    runner._checks.pop(waiting)
    timer = lead_timers(clock, 30 * 60.0)[-1]  # (its clock again)
    fire(client, timer)
    run = next(r for r in wait_run(client, cid, run_id, timeout=20)["runs"] if r["id"] == run_id)
    assert (run["status"], run["error"]) == ("failed", NO_PROGRESS.format(minutes=30))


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
    assert worked(client, wait_run, pid, "one")["status"] == "review"


def test_a_todo_task_that_waits_for_the_user_is_spared_by_its_ceiling_too(
    make_client, wait_run, project_dir, monkeypatch
):
    asks = step(call("run_command", {"command": "cmd /c echo hi"}, "k1"))  # (asked at Ask)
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
    (asked,) = [c for c in snap["commands"] if c["status"] == "proposed"]
    assert client.post(f"/api/commands/{asked['id']}/reject").status_code == 200
    assert worked(client, wait_run, pid, "one")["status"] == "review"


def test_a_todo_task_that_waits_for_the_user_is_not_stuck(
    make_client, wait_run, project_dir, monkeypatch
):
    # (a To-do task's card waits for the user, as its chat's level asks)
    asks = step(call("run_command", {"command": "cmd /c echo hi"}, "k1"))  # (asked at Ask)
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
    (asked,) = [c for c in snap["commands"] if c["status"] == "proposed"]
    assert client.post(f"/api/commands/{asked['id']}/reject").status_code == 200
    assert worked(client, wait_run, pid, "one")["status"] == "review"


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
    task_until(lambda: tasks(client, pid)["one"]["status"] == "review")  # (its fix round)
    assert worked(client, wait_run, pid, "two")["status"] == "review"


def test_with_no_ceiling_a_todo_tasks_turn_has_none(
    make_client, wait_run, project_dir, monkeypatch
):
    client, clock, pid = todo_held(
        make_client, project_dir, monkeypatch, text("one done"), text("two done")
    )
    assert client.put("/api/unattended", json={"turn_hours": None}).status_code == 200
    auto(client, pid, True)
    assert worked(client, wait_run, pid, "one")["status"] == "review"
    assert not [t for t in clock.set if t.delay > 30 * 60]


class Round(ScriptedModel):
    """A CLI session for every agent of a To-do run: the Lead's first opens a Coder and ends;
    the Coder makes one call, waits for the test (`go`), makes `more` calls - the same as its
    first, or each another - then says nothing more, with nothing open: idle."""

    session = True

    def __init__(self, same, more=4):
        super().__init__([])
        self.same, self.more, self.leads = same, more, 0
        self.first, self.go, self.done = threading.Event(), threading.Event(), threading.Event()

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
        await call_tool("list_dir", "{}")
        self.first.set()
        while not self.go.is_set():
            await asyncio.sleep(0.01)
        for i in range(self.more):
            await call_tool("list_dir", "{}" if self.same else json.dumps({"path": f"n{i}"}))
        self.done.set()
        await asyncio.sleep(3600)
        return SimpleNamespace(input_tokens=5, output_tokens=1, model=None)


@pytest.mark.parametrize("same", [True, False])
def test_a_circling_sub_agent_does_not_keep_an_unattended_turns_clock(
    settings_env, project_dir, wait_run, same
):
    from datetime import timedelta

    from app.agent.limits_mixin import NO_PROGRESS
    from app.db.models import now

    model = Round(same)
    with TestClient(
        create_app(load_settings(settings_env), model=model), base_url="http://127.0.0.1:8790"
    ) as client:
        clock = client.app.state.runner.call_later = HeldClock()
        pid, _ = backlog_setup(client, project_dir, "one")
        assert client.patch("/api/settings", json={"spawn_approval": "never"}).status_code == 200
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
        assert client.patch("/api/settings", json={"spawn_approval": "never"}).status_code == 200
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
    # (the Orchestrator's guard as it was: a change of its turn is a move for it - the review's P2)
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
    for n in range(signs.STOP_AT):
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
        runner._counted(ctx, "x", look, "failed", "no such file: gone.py")
    assert lead not in runner._stuck, runner._stuck


def test_a_speech_or_an_answer_has_no_message_counted(client):
    # (a speaker makes no call: nothing would set its count back)
    runner = client.app.state.runner
    for n, one in enumerate(({"answering": True}, {"discussion": "d1"})):
        ctx = SimpleNamespace(
            agent_id=f"a{n}", cid="c", run_id="r", **{"answering": False, "discussion": None, **one}
        )
        for _ in range(signs.STOP_AT):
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
