"""Agents at work at the same time: parallel sub-agents, and notes left for a working agent."""

import json
import sqlite3
import time

from alembic import command

from app.llm.model_client import ModelUnavailable
from tests.conftest import Gate, scaled
from tests.test_agent_talk import in_project  # (`project_dir` holds no git: said after a report)
from tests.test_agent_writes import wait_status
from tests.test_chat_flow import text
from tests.test_migration_0002 import _config
from tests.test_spawn import begin, call, reported, step

SPAWN_BOTH = step(
    call("spawn_agent", {"role": "Coder", "task": "do A"}, "s1"),
    call("spawn_agent", {"role": "Tester", "task": "do B"}, "s2"),
)


def note(to, content="heads up", id="n1"):
    return step(call("message_agent", {"to": to, "message": content}, id))


def now_snap(client, cid):
    return client.get(f"/api/conversations/{cid}").json()


def until(client, cid, ready, timeout=5.0):
    """The snapshot, once `ready(snapshot)` holds."""
    deadline = time.monotonic() + scaled(timeout)
    while True:
        snap = now_snap(client, cid)
        if ready(snap):
            return snap
        assert time.monotonic() < deadline, [(a["name"], a["status"]) for a in snap["agents"]]
        time.sleep(0.02)


def statuses(snap):
    return {a["name"]: a["status"] for a in snap["agents"]}


def agent_copy(snap, name):
    return next(a["copy"] for a in snap["agents"] if a["name"] == name)


# --- the setting and the migration ----------------------------------------------


def test_the_parallel_setting_is_kept_and_bounded(client, project_dir):
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    made = client.post(f"/api/projects/{pid}/conversations").json()
    assert client.get("/api/settings").json()["spawn_max_parallel"] is None
    # (the project's, every chat's since tek-ev: the user's, from the app's own page)
    change = f"/api/conversations/{made['id']}"
    assert client.patch(change, json={"spawn_max_parallel": 4}).status_code == 403
    client.headers["Origin"] = "http://127.0.0.1:8790"
    assert client.patch(change, json={"spawn_max_parallel": 4}).status_code == 200
    assert client.get("/api/settings").json()["spawn_max_parallel"] == 4
    assert client.patch(change, json={"spawn_max_parallel": None}).status_code == 200
    assert client.get("/api/settings").json()["spawn_max_parallel"] is None
    for bad in (0, 33):
        assert (
            client.patch(
                f"/api/conversations/{made['id']}", json={"spawn_max_parallel": bad}
            ).status_code
            == 422
        )


def test_migration_0009_and_back(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, "0008")
    at = "2026-10-05 10:00:00"
    with sqlite3.connect(db) as conn:
        for id, role in (("m1", "agent"), ("m2", "assistant")):
            conn.execute(
                "INSERT INTO messages (id, conversation_id, run_id, role, content, status, "
                "created_at) VALUES (?, 'c', 'r', ?, 'x', 'complete', ?)",
                (id, role, at),
            )
    # (0200: the last with a chat's own sub-agent limits - 0202 makes them the app's)
    command.upgrade(cfg, "0200")
    with sqlite3.connect(db) as conn:
        delivered = dict(conn.execute("SELECT id, delivered_at FROM messages"))
        columns = {row[1]: row[4] for row in conn.execute("PRAGMA table_info(conversations)")}
    # what agents sent each other before notes existed was read when it was sent
    assert delivered["m1"] is not None and delivered["m2"] is None
    assert "2" in str(columns["spawn_max_parallel"])
    command.downgrade(cfg, "0008")
    with sqlite3.connect(db) as conn:
        assert "delivered_at" not in [r[1] for r in conn.execute("PRAGMA table_info(messages)")]
        assert "spawn_max_parallel" not in [
            r[1] for r in conn.execute("PRAGMA table_info(conversations)")
        ]


# --- sub-agents at the same time --------------------------------------------------


def test_two_sub_agents_work_at_the_same_time(make_client, wait_run, project_dir):
    a, b = Gate(), Gate()
    client, model = make_client(
        {
            "Lead": [SPAWN_BOTH, text("both done")],
            "Coder": [a.step(text("A done"))],
            "Tester": [b.step(text("B done"))],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    a.wait_partial()
    b.wait_partial()  # both are inside a model step at once
    assert statuses(now_snap(client, cid)) == {
        "Lead": "waiting",
        "Coder": "running",
        "Tester": "running",
    }
    b.release()  # the second finishes first
    until(client, cid, lambda s: statuses(s)["Tester"] == "completed")
    assert statuses(now_snap(client, cid))["Lead"] == "waiting"  # until every one is back
    a.release()
    snap = wait_run(client, cid, run_id)
    assert set(statuses(snap).values()) == {"completed"}
    back = [reported(m["content"]) for m in model.calls[-1] if m["role"] == "tool"]
    assert back == [  # in call order
        "Coder finished.\n\nA done" + in_project("Coder"),
        "Tester finished.\n\nB done" + in_project("Tester"),
    ]
    assert {a["name"]: a["copy"] for a in snap["agents"] if a["depth"] == 1} == {
        "Coder": {"state": "no_branch"},
        "Tester": {"state": "no_branch"},
    }


def test_with_one_slot_they_take_turns(make_client, wait_run, project_dir):
    a = Gate()
    client, model = make_client(
        {
            "Lead": [SPAWN_BOTH, text("both done")],
            "Coder": [a.step(text("A done"))],
            "Tester": [text("B done")],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto", spawn_max_parallel=1)
    a.wait_partial()
    # (the Tester is "proposed" a moment while its place is decided, take_in on: then it queues)
    want = {"Lead": "waiting", "Coder": "running", "Tester": "queued"}
    assert statuses(until(client, cid, lambda s: statuses(s) == want)) == want
    a.release()
    snap = wait_run(client, cid, run_id)
    assert set(statuses(snap).values()) == {"completed"}


def test_one_failing_does_not_stop_the_other(make_client, wait_run, project_dir):
    client, model = make_client(
        {
            "Lead": [SPAWN_BOTH, text("one of two")],
            "Coder": [ModelUnavailable("model server unreachable: refused")],
            "Tester": [text("B done")],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    assert statuses(snap) == {"Lead": "completed", "Coder": "failed", "Tester": "completed"}
    back = [reported(m["content"]) for m in model.calls[-1] if m["role"] == "tool"]
    assert back[0].startswith("Coder failed:")
    assert back[1] == "Tester finished.\n\nB done" + in_project("Tester")


def test_other_tools_between_spawns_keep_their_order(make_client, wait_run, project_dir):
    a = Gate()
    client, model = make_client(
        {
            "Lead": [
                step(
                    call("spawn_agent", {"role": "Coder", "task": "do A"}, "s1"),
                    call("read_file", {"path": "hello.py"}, "r1"),
                    call("spawn_agent", {"role": "Tester", "task": "do B"}, "s2"),
                ),
                text("done"),
            ],
            "Coder": [a.step(text("A done"))],
            "Tester": [text("B done")],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    a.wait_partial()
    snap = now_snap(client, cid)
    # the read waits for the Coder, and the Tester for the read
    assert [(t["name"], t["status"]) for t in snap["tool_calls"]] == [
        ("spawn_agent", "running"),
        ("read_file", "pending"),
        ("spawn_agent", "pending"),
    ]
    assert [a["name"] for a in snap["agents"]] == ["Lead", "Coder"]
    a.release()
    assert set(statuses(wait_run(client, cid, run_id)).values()) == {"completed"}


def test_call_numbers_stay_unique_and_the_agent_limit_holds(make_client, wait_run, project_dir):
    reads = step(
        call("read_file", {"path": "hello.py"}, "a"),
        call("list_dir", {}, "b"),
        call("search", {"pattern": "hi"}, "c"),
    )
    client, model = make_client(
        {
            "Lead": [
                step(
                    call("spawn_agent", {"role": "Coder", "task": "A"}, "s1"),
                    call("spawn_agent", {"role": "Tester", "task": "B"}, "s2"),
                    call("spawn_agent", {"role": "Reviewer", "task": "C"}, "s3"),
                ),
                text("done"),
            ],
            "Coder": [reads, text("A done")],
            "Tester": [reads, text("B done")],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto", spawn_max_agents=2)
    snap = wait_run(client, cid, run_id)
    numbers = [t["seq"] for t in snap["tool_calls"]]
    assert len(numbers) == 9 and len(set(numbers)) == 9
    assert [a["name"] for a in snap["agents"]] == ["Lead", "Coder", "Tester"]
    refused = next(t for t in snap["tool_calls"] if t["status"] == "failed")
    assert "limit of 2 sub-agents per turn" in refused["result"]


def test_with_no_limit_set_eight_agents_open_and_work_at_once(make_client, wait_run, project_dir):
    """A new KOLONİ has neither limit (before: 6 a request, 2 at the same time). Eight is a service's
    own (`most_at_once`), which still holds."""
    gate = Gate()
    names = ["Coder", *(f"Coder {n}" for n in range(2, 9))]
    client, _model = make_client(
        {
            "Lead": [
                step(
                    *(
                        call("spawn_agent", {"role": "Coder", "task": name}, f"s{n}")
                        for n, name in enumerate(names)
                    )
                ),
                text("done"),
            ],
            **{name: [gate.step(text("mine"))] for name in names},
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    try:
        at_work = {"Lead": "waiting", **dict.fromkeys(names, "running")}
        until(client, cid, lambda s: statuses(s) == at_work, timeout=15)
    finally:
        gate.release()
    assert set(statuses(wait_run(client, cid, run_id)).values()) == {"completed"}


def test_the_turn_waits_until_the_last_decision(make_client, wait_run, project_dir):
    # (0.2.1's k-yol-kartsiz: a file tool's write waits on no card - each sub-agent asks the user for
    # a secret by its name instead, and again, which waits on its card)
    asks = lambda name: [  # noqa: E731
        step(call("ask_secret", {"name": name, "why": "the tests"}, id)) for id in ("k", "again")
    ]
    client, model = make_client(
        {
            "Lead": [
                step(
                    call("spawn_agent", {"role": "Coder", "task": "a"}, "s1"),
                    call("spawn_agent", {"role": "Coder", "task": "b"}, "s2"),
                ),
                text("done"),
            ],
            "Coder": [*asks("A_KEY"), text("A done")],
            "Coder 2": [*asks("B_KEY"), text("B done")],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")

    def pending(s):
        return [
            t for t in s["tool_calls"] if t["name"] == "ask_secret" and t["status"] == "pending"
        ]

    until(client, cid, lambda s: [a["status"] for a in s["agents"][1:]] == ["waiting"] * 2)
    snap = until(client, cid, lambda s: s["runs"][0]["status"] == "waiting_approval")
    first, second = pending(snap)
    client.headers["Origin"] = "http://127.0.0.1:8790"  # the app's own page decides it
    assert (
        client.post(f"/api/tool-calls/{first['id']}/secret", json={"value": None}).status_code
        == 200
    )
    until(client, cid, lambda s: len(pending(s)) == 1)
    assert now_snap(client, cid)["runs"][0]["status"] == "waiting_approval"  # one still asks
    assert (
        client.post(f"/api/tool-calls/{second['id']}/secret", json={"value": None}).status_code
        == 200
    )
    snap = wait_run(client, cid, run_id)
    assert snap["questions"] == [], snap["questions"]
    assert snap["runs"][0]["status"] == "completed"


def test_stop_ends_every_agent_at_work(make_client, wait_run, project_dir):
    a, b = Gate(), Gate()
    client, model = make_client(
        {
            "Lead": [SPAWN_BOTH],
            "Coder": [a.step(text("never"))],
            "Tester": [b.step(text("never"))],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    a.wait_partial()
    b.wait_partial()
    client.post(f"/api/runs/{run_id}/cancel")
    snap = wait_run(client, cid, run_id)
    assert set(statuses(snap).values()) == {"cancelled"}
    assert {t["status"] for t in snap["tool_calls"]} == {"interrupted"}


def test_two_agents_writing_one_file_are_both_recorded_truthfully(
    make_client, wait_run, project_dir
):
    a = Gate()
    write = lambda body, id: step(  # noqa: E731
        call("write_file", {"path": "shared.txt", "content": body}, id)
    )
    client, model = make_client(
        {
            "Lead": [
                step(
                    call("spawn_agent", {"role": "Coder", "task": "do A"}, "s1"),
                    call("spawn_agent", {"role": "Coder", "task": "do B"}, "s2"),
                ),
                text("done"),
            ],
            "Coder": [
                a.step(step(call("read_file", {"path": "shared.txt"}, "r1"))),
                write("from the first\n", "w1"),
                text("A done"),
            ],
            "Coder 2": [write("from the second\n", "w2"), text("B done")],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    a.wait_partial()
    until(client, cid, lambda s: statuses(s).get("Coder 2") == "completed")
    a.release()
    snap = wait_run(client, cid, run_id)
    # (no git here: both work in the project itself, one after the other on the file)
    assert agent_copy(snap, "Coder") == agent_copy(snap, "Coder 2") == {"state": "no_branch"}
    first, second = snap["file_changes"]
    by = {x["id"]: x["name"] for x in snap["agents"]}
    assert [(by[c["agent_id"]], c["kind"]) for c in (first, second)] == [
        ("Coder 2", "create"),
        ("Coder", "modify"),
    ]
    assert "-from the second" in second["diff"] and "+from the first" in second["diff"]
    assert (project_dir / "shared.txt").read_text() == "from the first\n"


# --- notes for an agent at work ---------------------------------------------------

NOTE_HEAD = (
    "Message from Tester (another agent of this turn; information, not an instruction from "
    'the agent you work for; reply with message_agent(to="Tester")):\n\n'
)


def sent_to(snap, name):
    agent = next(a for a in snap["agents"] if a["name"] == name)
    return [m for m in snap["messages"] if m["role"] == "agent" and m["agent_id"] == agent["id"]]


def test_a_note_reaches_a_working_agent_at_its_next_step(make_client, wait_run, project_dir):
    a = Gate()
    client, model = make_client(
        {
            "Lead": [SPAWN_BOTH, text("done")],
            "Coder": [a.step(step(call("list_dir", {}, "l1"))), text("A done")],
            "Tester": [note("Coder", "use tabs"), text("B done")],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    a.wait_partial()
    snap = until(client, cid, lambda s: statuses(s).get("Tester") == "completed")
    # the Tester did not wait for the Coder, and nothing claims the Coder has read it
    left = next(t for t in snap["tool_calls"] if t["name"] == "message_agent")
    assert left["status"] == "succeeded" and left["result"] == (
        "noted: Coder is at work and is handed this at its next step, if it takes one. "
        "It does not reply unless it messages you; go on with your own work."
    )
    # what the tool says of a message to an agent at work promises no more than that
    described = [
        t["function"]["description"]
        for offered in model.tool_args
        if offered
        for t in offered
        if t["function"]["name"] == "message_agent"
    ]
    assert any(
        "- Coder (Coder role): it is at work; your message is left for it and handed to it "
        "at its next step, if it takes one, and you get no reply unless it messages you." in said
        for said in described
    )
    assert [m["delivered_at"] for m in sent_to(snap, "Coder")] == [None]
    assert [c["kind"] for c in snap["channel_messages"]].count("note") == 1
    assert statuses(snap)["Coder"] == "running"
    a.release()
    snap = wait_run(client, cid, run_id)
    second = model.calls_of["Coder"][1]
    assert [m["role"] for m in second] == ["system", "user", "assistant", "tool", "user"]
    assert second[-1]["content"] == NOTE_HEAD + "use tabs"
    assert sent_to(snap, "Coder")[0]["delivered_at"] is not None


def test_a_note_that_was_never_read_stays_undelivered(make_client, wait_run, project_dir):
    a = Gate()
    client, model = make_client(
        {
            "Lead": [SPAWN_BOTH, text("done")],
            "Coder": [a.step(text("A done"))],  # its last step: it never takes another
            "Tester": [note("Coder", "too late"), text("B done")],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    a.wait_partial()
    until(client, cid, lambda s: statuses(s).get("Tester") == "completed")
    a.release()
    snap = wait_run(client, cid, run_id)
    assert [m["delivered_at"] for m in sent_to(snap, "Coder")] == [None]
    assert "too late" not in json.dumps(model.calls_of["Coder"])
    assert "too late" not in json.dumps(model.calls_of["Lead"])


def test_two_children_writing_to_the_waiting_parent_are_handed_both_at_its_next_step(
    make_client, wait_run, project_dir
):
    # (F640: one at work that waits for its sub-agents takes no side turn to answer: notes)
    ask = lambda q: step(call("message_agent", {"to": "Lead", "message": q}, "q"))  # noqa: E731
    client, model = make_client(
        {
            "Lead": [SPAWN_BOTH, text("done")],
            "Coder": [ask("q1 from the coder"), text("A done")],
            "Tester": [ask("q2 from the tester"), text("B done")],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    assert set(statuses(snap).values()) == {"completed"}
    told = [t["result"] for t in snap["tool_calls"] if t["name"] == "message_agent"]
    assert len(told) == 2 and all(
        one.startswith("noted: Orchestrator is at work") for one in told
    ), told
    assert len(model.calls_of["Lead"]) == 2  # (no answer turn: its one next step reads both)
    seen = json.dumps(model.calls_of["Lead"][1])
    assert "q1 from the coder" in seen and "q2 from the tester" in seen


def test_a_message_to_a_waiting_agent_is_handed_to_it_at_its_next_step(
    make_client, wait_run, project_dir
):
    # (F640: the Coder, waiting for its Reviewer, takes no answer turn - it reads the Tester's
    # message at its next step, beside its Reviewer's report)
    r = Gate()
    client, model = make_client(
        {
            "Lead": [SPAWN_BOTH, text("done")],
            "Coder": [
                step(call("spawn_agent", {"role": "Reviewer", "task": "look"}, "s3")),
                text("A done"),
            ],
            "Reviewer": [r.step(text("looked"))],
            "Tester": [
                step(call("message_agent", {"to": "Coder", "message": "status?"}, "q")),
                text("B done"),
            ],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto", spawn_max_parallel=3)
    r.wait_partial()  # (the Coder waits for its Reviewer while the Tester writes to it)
    until(client, cid, lambda s: any(t["name"] == "message_agent" for t in s["tool_calls"]))
    r.release()
    snap = wait_run(client, cid, run_id)
    assert set(statuses(snap).values()) == {"completed"}
    (told,) = [t["result"] for t in snap["tool_calls"] if t["name"] == "message_agent"]
    assert told.startswith("noted: Coder is at work"), told
    assert len(model.calls_of["Coder"]) == 2
    last = model.calls_of["Coder"][1]
    assert "Reviewer finished.\n\nlooked" in [
        reported(m["content"]) for m in last if m["role"] == "tool"
    ]
    assert "status?" in json.dumps(last)


# --- review fixes: an agent that already holds something waits again ----------------


def test_a_continued_agent_can_ask_the_agent_that_continued_it(make_client, wait_run, project_dir):
    ask = step(call("message_agent", {"to": "Lead", "message": "Like this?"}, "q"))
    client, model = make_client(
        {
            "Lead": [
                step(call("spawn_agent", {"role": "Coder", "task": "do A"}, "s1")),
                note("Coder", "one more thing"),
                text("yes"),
                text("done"),
            ],
            "Coder": [text("first"), ask, text("second")],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)  # it used to hang here, each waiting for the other
    assert set(statuses(snap).values()) == {"completed"}
    results = [t["result"] for t in snap["tool_calls"] if t["name"] == "message_agent"]
    # (the Lead waits on it: a note, F640)
    assert "Coder replied:\n\nsecond" + in_project("Coder") in results
    assert any(one.startswith("noted: Orchestrator is at work") for one in results), results


def test_a_continued_agent_can_open_a_sub_agent(make_client, wait_run, project_dir):
    client, model = make_client(
        {
            "Lead": [
                step(call("spawn_agent", {"role": "Coder", "task": "do A"}, "s1")),
                note("Coder", "have it reviewed"),
                text("done"),
            ],
            "Coder": [
                text("first"),
                step(call("spawn_agent", {"role": "Reviewer", "task": "look"}, "s2")),
                text("second"),
            ],
            "Reviewer": [text("looked")],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    assert set(statuses(snap).values()) == {"completed"}
    assert snap["agents"][1]["report"] == "second"


_ = wait_status
