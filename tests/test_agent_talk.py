"""Agents talk to each other: names, message_agent, the two kinds of reply turn."""

import asyncio
import json
import sqlite3
import time
from types import SimpleNamespace

import pytest
from alembic import command

from app.agent.take_in_mixin import NO_PLACE_TOLD, _handle_of, _is
from app.db.models import Agent, Conversation, Merge, Run
from app.llm.model_client import ModelUnavailable
from app.toolbox.tools import ToolError
from tests.test_chat_flow import text
from tests.test_migration_0002 import _config
from tests.test_spawn import begin, call, names, reported, spawn, step

# `project_dir` is no git repository: an agent the Orchestrator opens there works in the project
# itself, and its opener is told so after its report (0.2.0).
NOT_GIT = "the project folder is not the top folder of a git repository"


def in_project(name="Coder", before="\n\n"):
    """The line said after the report of `name`, opened by the Orchestrator in `project_dir`
    (after "started:" with a space: `before`)."""
    return before + NO_PLACE_TOLD.format(why=NOT_GIT, name=name)


READ = ["list_dir", "read_file", "search"]


def message(to, content="how is it going?", id="m1"):
    return step(call("message_agent", {"to": to, "message": content}, id))


def tool_named(tools, name):
    return next(t["function"] for t in tools if t["function"]["name"] == name)


# --- names --------------------------------------------------------------------


def test_agents_get_names_unique_in_the_turn(make_client, wait_run, project_dir):
    client, model = make_client(
        [
            spawn("Reviewer", "first look", id="s1"),
            text("fine"),
            spawn("reviewer", "second look", id="s2"),
            text("still fine"),
            text("done"),
        ]
    )
    cid, run_id = begin(client, project_dir)
    snap = wait_run(client, cid, run_id)

    assert [a["name"] for a in snap["agents"]] == ["Lead", "Reviewer", "Reviewer 2"]
    assert [a["role_name"] for a in snap["agents"]] == ["Lead", "Reviewer", "Reviewer"]
    assert reported(model.calls[2][-1]["content"]) == "Reviewer finished.\n\nfine"
    assert reported(model.calls[4][-1]["content"]) == "Reviewer 2 finished.\n\nstill fine"
    assert "Your name here is Reviewer 2" in model.calls[3][0]["content"]
    assert "Your name here is Reviewer." in model.calls[1][0]["content"]


def test_a_role_with_only_talking_tools_has_no_tools_here(make_client, wait_run, project_dir):
    client, model = make_client(
        [
            spawn("Chatter"),
            text("did it myself"),
        ]
    )
    made = client.post(
        "/api/roles",
        json={
            "name": "Chatter",
            "description": "",
            "instructions": "",
            "tools": ["ask_user", "message_agent"],
        },
    )
    assert made.status_code == 201, made.text
    cid, run_id = begin(client, project_dir)
    snap = wait_run(client, cid, run_id)
    assert "would have no tools here" in snap["tool_calls"][0]["result"]
    assert len(snap["agents"]) == 1


def test_migration_0008_names_agents_and_lets_builtin_roles_message(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, "0007")
    at = "2026-10-05 10:00:0"
    roles = [("b1", "Reviewer", ["read_file", "ask_user"], 1), ("u1", "Mine", ["read_file"], 0)]
    agents = [
        ("a1", "r1", "Lead"),
        ("a2", "r1", "Reviewer"),
        ("a3", "r1", "Reviewer"),
        ("a4", "r2", "Reviewer"),
    ]
    with sqlite3.connect(db) as conn:
        for id, name, tools, builtin in roles:
            conn.execute(
                "INSERT INTO roles (id, name, description, instructions, tools, builtin, "
                "created_by_agent, created_at, updated_at) VALUES (?, ?, '', '', ?, ?, 0, ?, ?)",
                (id, name, json.dumps(tools), builtin, at + "0", at + "0"),
            )
        for index, (id, run, role) in enumerate(agents):
            conn.execute(
                "INSERT INTO agents (id, run_id, role_name, tools, depth, status, created_at) "
                "VALUES (?, ?, ?, '[]', 0, 'completed', ?)",
                (id, run, role, at + str(index)),
            )

    command.upgrade(cfg, "0008")
    with sqlite3.connect(db) as conn:
        named = dict(conn.execute("SELECT id, name FROM agents"))
        tools = {name: json.loads(t) for name, t in conn.execute("SELECT name, tools FROM roles")}
        columns = [row[1] for row in conn.execute("PRAGMA table_info(messages)")]
    assert named == {"a1": "Lead", "a2": "Reviewer", "a3": "Reviewer 2", "a4": "Reviewer"}
    assert tools == {"Reviewer": ["read_file", "ask_user", "message_agent"], "Mine": ["read_file"]}
    assert "from_agent_id" in columns

    command.downgrade(cfg, "0007")
    with sqlite3.connect(db) as conn:
        tools = {name: json.loads(t) for name, t in conn.execute("SELECT name, tools FROM roles")}
        agent_columns = [row[1] for row in conn.execute("PRAGMA table_info(agents)")]
        columns = [row[1] for row in conn.execute("PRAGMA table_info(messages)")]
    assert tools == {"Reviewer": ["read_file", "ask_user"], "Mine": ["read_file"]}
    assert "name" not in agent_columns and "from_agent_id" not in columns


def wait_terminal(client, cid):
    for _ in range(250):
        snap = client.get(f"/api/conversations/{cid}").json()
        if snap["runs"][-1]["status"] in ("completed", "failed", "cancelled"):
            return snap
        time.sleep(0.02)
    raise AssertionError("the run never ended")


# --- a parent carries on with a finished child ----------------------------------


def test_message_finds_a_unique_agent_or_card_handle_in_this_chat(app):
    runner = app.state.runner
    ctx = SimpleNamespace(cid="chat")
    with runner._factory() as session:
        session.add(Conversation(id=ctx.cid))
        session.flush()
        session.add(Run(id="r", conversation_id=ctx.cid))
        session.flush()
        for key, name in (("e9c744a", "Coder 2"), ("f637c7a", "Coder")):
            session.add(Agent(id=key, run_id="r", name=name, role_name="Coder", tools=[]))
        session.flush()
        session.add(Merge(id="123abc1", run_id="r", agent_id="e9c744a", files=[]))
        session.commit()
        assert runner._addressed(ctx, "Coder #f637c7") == "f637c7a"
        assert runner._addressed(ctx, "Coder 2 #e9c744") == "e9c744a"
        assert runner._addressed(ctx, "Coder 2 #123abc") == "e9c744a"
        assert runner._addressed(ctx, "Coder #123abc") is None
        session.add(Agent(id="f637c7b", run_id="r", name="Coder", role_name="Coder", tools=[]))
        session.commit()
        assert runner._addressed(ctx, "Coder #f637c7") is None


def test_lead_continues_a_finished_child(make_client, wait_run, project_dir):
    client, model = make_client(
        [
            spawn("Coder", "Add a notes file"),
            text("Nothing written yet."),
            message("coder", "Now write new.txt"),
            step(call("write_file", {"path": "new.txt", "content": "x\n"}, "w1")),
            text("Wrote new.txt."),
            text("All done."),
        ]
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)

    assert (project_dir / "new.txt").read_text() == "x\n"
    assert model.calls[5][-1]["content"] == "Coder replied:\n\nWrote new.txt." + in_project()
    again = model.calls[3]
    assert [m["role"] for m in again] == ["system", "user", "assistant", "user"]
    assert again[1]["content"] == "Add a notes file"
    assert again[2]["content"] == "Nothing written yet."
    assert (
        again[3]["content"]
        == "Message from Orchestrator (the agent you work for):\n\nNow write new.txt"
    )
    assert "write_file" in names(model.tool_args[3])

    lead, coder = snap["agents"]
    assert (coder["status"], coder["report"]) == ("completed", "Wrote new.txt.")
    assert lead["status"] == "completed"
    assert [(c["kind"], c["from_agent_id"] == lead["id"]) for c in snap["channel_messages"]] == [
        ("task", True),
        ("report", False),
        ("message", True),
        ("reply", False),
    ]
    assert snap["channel_messages"][3]["content"] == "Wrote new.txt." + in_project()
    sent = [m for m in snap["messages"] if m["role"] == "agent"]
    assert [(m["agent_id"], m["from_agent_id"], m["content"]) for m in sent] == [
        (coder["id"], lead["id"], "Now write new.txt")
    ]
    assert [t["status"] for t in snap["tool_calls"]] == ["succeeded"] * 3


def test_the_tool_lists_who_can_be_reached_and_is_absent_when_nobody_can(
    make_client, wait_run, project_dir
):
    client, model = make_client([spawn("Coder"), text("coded"), text("done")])
    cid, run_id = begin(client, project_dir, mode="full_auto")
    wait_run(client, cid, run_id)
    assert "message_agent" not in names(model.tool_args[0])
    described = tool_named(model.tool_args[2], "message_agent")["description"]
    assert "- Coder (Coder role): it has finished" in described
    # The Coder, while it works, can write to the Lead that waits for it: a note for its next step.
    assert (
        "- Orchestrator (Orchestrator role): it is at work"
        in tool_named(model.tool_args[1], "message_agent")["description"]
    )


def test_tokens_of_a_reply_turn_go_to_the_receiver(make_client, wait_run, project_dir):
    client, _ = make_client(
        [
            spawn("Coder"),
            text("coded", i=5, o=3),
            message("Coder"),
            text("more", i=7, o=4),
            text("done"),
        ]
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    coder = wait_run(client, cid, run_id)["agents"][1]
    # as for every agent: the size of its latest prompt, and all it has written
    assert (coder["input_tokens"], coder["output_tokens"]) == (7, 7)


# --- answer turns ---------------------------------------------------------------


def test_a_child_messages_its_waiting_parent_who_acts_on_it_in_its_own_work(
    make_client, wait_run, project_dir
):
    # F640 (live): a lead waiting on its Spec writer answered it "This reply is read-only, so I
    # couldn't publish it", and another team took that for the lead's own state. A message to
    # one at work - waiting for its sub-agents too - is handed to it at its next step, in its
    # work, with all its tools (the owner, 15 Dec 2026): here spawn_agent, which no read-only
    # side answer had.
    first, second = "Open a Reviewer for hello.py.", "And tell it the greeting is merhaba."
    client, model = make_client(
        {
            "Lead": [
                spawn("Coder", "Fix the greeting"),
                step(call("spawn_agent", {"role": "Reviewer", "task": "look at hello.py"}, "r")),
                text("Reviewed."),
            ],
            "Coder": [
                message("Lead", first, id="m1"),
                message("Lead", second, id="m2"),
                text("Fixed hello.py."),
            ],
            "Reviewer": [text("looked")],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    assert [a["status"] for a in snap["agents"]] == ["completed"] * 3
    told = [t["result"] for t in snap["tool_calls"] if t["name"] == "message_agent"]
    assert all(one.startswith("noted: Orchestrator is at work") for one in told), told
    # (its next step, once its call returned: both messages, in order - no turn of its between)
    after = json.dumps(model.calls_of["Lead"][1])
    assert after.index(first) < after.index(second)
    assert len(model.calls_of["Lead"]) == 3
    opened = next(t for t in snap["tool_calls"] if t["provider_call_id"] == "r")
    assert opened["status"] == "succeeded", opened["result"]
    assert "read-only" not in json.dumps(model.calls_of).casefold()
    assert "answering a message" not in json.dumps(model.calls_of)


def test_an_answer_turn_cannot_change_anything(make_client, wait_run, project_dir):
    # (a finished agent asked by one not above it - a sibling: its one reply changes nothing)
    client, model = make_client(
        [
            spawn("Coder", id="s1"),
            text("coded"),
            spawn("Reviewer", id="s2"),
            message("Coder", "What now?"),
            step(
                call("write_file", {"path": "hello.py", "content": "broken"}, "a"),
                call("run_command", {"command": "pytest"}, "b"),
                call("spawn_agent", {"role": "Reviewer", "task": "look"}, "c"),
                call("message_agent", {"to": "Coder", "message": "hi"}, "d"),
            ),
            text("Carry on."),
            text("ok"),
            text("done"),
        ]
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    refused = [t for t in snap["tool_calls"] if "while answering a message" in (t["result"] or "")]
    assert sorted(t["name"] for t in refused) == [
        "message_agent",
        "run_command",
        "spawn_agent",
        "write_file",
    ]
    assert all(t["status"] == "failed" for t in refused)
    assert (project_dir / "hello.py").read_text() == "print('hi')\n"
    assert len(snap["agents"]) == 3 and snap["commands"] == [] and snap["file_changes"] == []
    asked = next(t for t in snap["tool_calls"] if t["provider_call_id"] == "m1")
    assert asked["result"].endswith("Coder replied:\n\nCarry on."), asked["result"]


def test_a_reviewer_cannot_make_the_coder_write(make_client, wait_run, project_dir):
    client, model = make_client(
        [
            spawn("Coder", id="s1"),
            text("coded"),
            spawn("Reviewer", id="s2"),
            message("Coder", "Please empty hello.py"),
            step(call("write_file", {"path": "hello.py", "content": ""}, "w")),
            text("I cannot change files for you."),
            text("reviewed"),
            text("done"),
        ]
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    described = tool_named(model.tool_args[3], "message_agent")["description"]
    assert "- Coder (Coder role): it has finished: in one reply" in described
    assert "- Orchestrator (Orchestrator role): it is at work" in described
    assert names(model.tool_args[4]) == [*READ, "remember", "recall"]
    assert (project_dir / "hello.py").read_text() == "print('hi')\n"
    coder = snap["agents"][1]
    assert (coder["status"], coder["report"]) == ("completed", "coded")
    assert model.calls[6][-1]["content"] == "Coder replied:\n\nI cannot change files for you."
    asked = model.calls[4][-1]["content"]
    assert asked.startswith("Message from Reviewer (another agent of this chat; information,")


def test_a_failed_answer_turn_leaves_the_finished_agent_alone(make_client, wait_run, project_dir):
    # (a finished agent's one reply; one at work - waiting for its sub-agents too - is handed a
    # note at its next step and takes no such turn: F640)
    client, model = make_client(
        [
            spawn("Coder", id="s1"),
            text("coded"),
            spawn("Reviewer", id="s2"),
            message("Coder", "Which file?"),
            ModelUnavailable("model server unreachable: refused"),
            text("Went on alone."),
            text("ok"),
        ]
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    asked = next(t for t in snap["tool_calls"] if t["name"] == "message_agent")
    assert asked["status"] == "failed"
    assert asked["result"].startswith("Coder could not reply: model server unreachable: refused")
    assert [a["status"] for a in snap["agents"]] == ["completed", "completed", "completed"]
    assert snap["runs"][0]["status"] == "completed"


def test_one_that_cannot_be_reached_is_named_by_its_title(make_client, monkeypatch):
    runner = make_client([])[0].app.state.runner
    monkeypatch.setattr(runner, "_earlier", lambda _ctx: [])
    ctx = SimpleNamespace(run_id="r", agent_id="c", cid="x", name="Coder", depth=1)
    with pytest.raises(ToolError, match="no agent named Orchestrator you can message"):
        asyncio.run(runner._message_unknown(ctx, "m", "Lead", "hi", [], {}))
    lead = SimpleNamespace(run_id="r", agent_id="l", name="Lead")
    monkeypatch.setitem(runner._ctxs, "l", lead)
    monkeypatch.setattr(runner, "_message_why_not", lambda _ctx, _known: "it was stopped")
    with pytest.raises(ToolError, match="^Orchestrator cannot be messaged by you now"):
        asyncio.run(runner._message_unknown(ctx, "m", "Lead", "hi", [], {}))


def test_a_card_of_the_orchestrators_is_shown_and_found_by_its_title():
    lead = SimpleNamespace(name="Lead")
    assert _handle_of(SimpleNamespace(id="3f2a91bc"), lead) == "Orchestrator #3f2a91"
    assert _is(lead, "orchestrator") and _is(lead, "lead") and not _is(lead, "coder")


def test_unreachable_receivers_are_tool_errors(make_client, wait_run, project_dir):
    client, model = make_client(
        [
            spawn("Reviewer"),
            text("r"),
            step(
                call("message_agent", {"to": "Nobody", "message": "hi"}, "a"),
                call("message_agent", {"to": " lead ", "message": "hi"}, "b"),
                call("message_agent", {"to": "Reviewer", "message": "  "}, "c"),
                call("message_agent", {"to": "Reviewer", "message": "x" * 8001}, "d"),
                # (G81: the name given as `name` - the error says where it goes; no alias)
                call("message_agent", {"name": "Reviewer", "message": "hi"}, "f"),
            ),
            text("done"),
        ]
    )
    cid, _ = begin(client, project_dir)
    snap = wait_terminal(client, cid)
    results = [t["result"] for t in snap["tool_calls"] if t["name"] == "message_agent"]
    assert "no agent named Nobody" in results[0] and "You can reach: Reviewer" in results[0]
    assert "cannot message yourself" in results[1]
    assert "missing required argument: message" in results[2]
    assert "at most 8000 characters" in results[3]
    named = "missing required argument: to - the agent's name goes in to, not in name"
    named += '\n[KOLONİ: message_agent has no argument "name"; it has: to, message'  # (K86)
    assert [one for one in results if named in one], results
    assert [c["kind"] for c in snap["channel_messages"]] == ["task", "report"]
    assert not [m for m in snap["messages"] if m["role"] == "agent"]


def test_forty_messages_between_two_agents_in_one_answer_all_arrive(
    make_client, wait_run, project_dir
):
    # (G49, live: "limit of 30 messages between agents per turn reached" at minute 7 refused a
    # Coder's "implementation complete … 196 passed" - there is no such limit any more)
    talk = [step for n in range(40) for step in (message("Coder", id=f"m{n}"), text(f"r{n}"))]
    client, _model = make_client([spawn("Coder"), text("coded"), *talk, text("done")])
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id, timeout=120)
    sent = [t for t in snap["tool_calls"] if t["name"] == "message_agent"]
    assert [t["status"] for t in sent] == ["succeeded"] * 40, [t["result"] for t in sent][-3:]
    assert [c["kind"] for c in snap["channel_messages"]].count("message") == 40


def test_a_receiver_that_fails_fails_the_call_not_the_turn(make_client, wait_run, project_dir):
    # (until 0.2.0 it was a step limit that failed it: there is none any more)
    client, model = make_client(
        [
            spawn("Researcher"),
            text("found"),
            message("Researcher"),
            RuntimeError("the model went away"),
            text("gave up"),
        ]
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id, timeout=20)
    result = model.calls[-1][-1]["content"]
    assert result.startswith("Researcher could not reply:"), result
    kid = snap["agents"][1]
    assert kid["status"] == "failed" and "the model went away" in kid["error"], kid
    assert snap["runs"][0]["status"] == "completed"
    assert [c["kind"] for c in snap["channel_messages"]] == ["task", "report", "message", "reply"]


def test_stop_during_a_reply_turn(make_client, wait_run, project_dir, gate):
    client, _ = make_client(
        [spawn("Coder"), text("coded"), message("Coder"), gate.step(text("never"))]
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    gate.wait_partial()
    client.post(f"/api/runs/{run_id}/cancel")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "cancelled"
    assert [a["status"] for a in snap["agents"]] == ["cancelled", "cancelled"]
    sent = next(t for t in snap["tool_calls"] if t["name"] == "message_agent")
    assert sent["status"] == "interrupted"


def test_stop_while_a_finished_agent_answers_keeps_it_completed(
    make_client, wait_run, project_dir, gate
):
    client, _ = make_client(
        [
            spawn("Coder", id="s1"),
            text("coded"),
            spawn("Reviewer", id="s2"),
            message("Coder"),
            gate.step(text("never")),
        ]
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    gate.wait_partial()
    snap = client.get(f"/api/conversations/{cid}").json()
    assert [a["status"] for a in snap["agents"]] == ["waiting", "running", "waiting"]
    client.post(f"/api/runs/{run_id}/cancel")
    snap = wait_run(client, cid, run_id)
    assert [a["status"] for a in snap["agents"]] == ["cancelled", "completed", "cancelled"]
    assert snap["agents"][1]["report"] == "coded"


# --- review fixes ---------------------------------------------------------------


def test_an_internal_error_while_answering_leaves_the_finished_agent_alone(
    make_client, wait_run, project_dir
):
    client, model = make_client(
        [
            spawn("Coder", id="s1"),
            text("coded"),
            spawn("Reviewer", id="s2"),
            message("Coder", "Which file?"),
            RuntimeError("boom"),
            text("Went on alone."),
            text("ok"),
        ]
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    asked = next(t for t in snap["tool_calls"] if t["name"] == "message_agent")
    assert asked["status"] == "failed"
    assert [a["status"] for a in snap["agents"]] == ["completed", "completed", "completed"]
