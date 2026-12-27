"""A secret's card does not hold the agent (0.2.4): ask_secret puts it up and returns, the agent goes
on with what does not need it and is told at its next step - by the variable's name, never its value -
once the user gave it or said no. With nothing else left it calls again for the same name, and that
call waits. Its work over, the card closes unanswered. (What a given secret may never do:
`test_hidden_secret_scenarios`.)"""

import json

import pytest

from app.agent import asks_open, secret_cards
from app.agent.context_mixin import ANSWER_AGAIN
from app.db.models import Command
from tests.conftest import Gate, scaled
from tests.fakes import Script, ScriptedExecutor
from tests.test_agent_commands import cmd
from tests.test_agent_writes import wait_status
from tests.test_background_spawn import tool_result
from tests.test_chat_flow import start_in_mode, text
from tests.test_claim_scenarios import setup
from tests.test_command_output import on_its_id
from tests.test_hidden_secret_scenarios import NAME, PRINTS, SECRET, ask, asked, give, results
from tests.test_host_executor import py
from tests.test_keep_running import serve
from tests.test_parallel import until
from tests.test_session_agent import session_app as session_app  # noqa: F401  (a fixture)
from tests.test_session_agent import start as session_start
from tests.test_spawn import call, step
from tests.turn_helpers import everything_kept

GIVEN = secret_cards.GIVEN.format(name=NAME)
DENIED = secret_cards.DENIED.format(name=NAME)
ASKED = secret_cards.ASKED.format(name=NAME)
TOLD = "KOLONİ, of your ask_secret: "


def cards(snap):
    return [t for t in snap["tool_calls"] if t["name"] == "ask_secret" and t["status"] == "pending"]


def notes(snap):
    return [m["content"] for m in snap["messages"] if (m["content"] or "").startswith(TOLD)]


def lines(snap):
    return [m["content"] for m in snap["messages"] if m["role"] == "koloni"]


def on_board(client):
    (chat,) = client.get("/api/board").json()["conversations"]
    return [(one["status"], one["secrets"]) for one in chat["agents"]]


def closed(who):
    return asks_open.CLOSED.format(who=who, what=json.dumps(NAME))


# --- it goes on, and is told at its next step ------------------------------------------------------


@pytest.mark.parametrize("given", [True, False])
def test_an_api_model_works_on_with_the_card_open_and_is_told_at_its_next_step(
    make_client, wait_run, project_dir, gate, given
):
    client, model = make_client(
        [
            ask(),
            cmd(py("print('no key needed')", project_dir)),
            gate.step(cmd(py(PRINTS, project_dir), id="k2")),
            text("done"),
        ]
    )
    cid, run_id = start_in_mode(client, project_dir, "full_auto")
    gate.wait_partial()
    snap = client.get(f"/api/conversations/{cid}").json()
    # The card waits for the user; the agent, which was answered at once, works.
    (card,) = cards(snap)
    assert (card["result"], card["ended_at"]) == (ASKED, None)
    assert "no key needed" in results(snap)[1][2]
    assert snap["runs"][0]["status"] == snap["agents"][0]["status"] == "running"
    assert on_board(client) == [("running", 1)]
    assert tool_result(model.calls[1], "a") == ASKED
    assert give(client, card["id"], SECRET if given else None).status_code == 200
    assert on_board(client) == [("running", 0)]
    assert give(client, card["id"]).status_code == 409  # (answered once)
    gate.release()
    snap = wait_run(client, cid, run_id, timeout=20)
    asked_, _other, (_, _, output) = results(snap)
    assert asked_ == ("ask_secret", "succeeded" if given else "denied", ASKED)
    assert ("key=***" if given else "key=None") in output
    said = TOLD + (GIVEN if given else DENIED)
    assert notes(snap) == [said]
    assert said in [m["content"] for m in model.calls[3]]
    assert SECRET not in json.dumps(model.calls) and SECRET not in json.dumps(snap)


def test_a_cli_session_works_on_with_the_card_open_and_is_told_with_its_next_result(
    session_app,  # noqa: F811
    wait_run,
    project_dir,
    tmp_path,
):
    go = tmp_path / "go"
    client, provider, _default = session_app(
        [
            {"call": "ask_secret", "args": {"name": NAME, "why": "to charge the test card"}},
            {
                "call": "run_command",
                "args": {"command": py("print('no key needed')", project_dir)},
            },
            {"wait_for": str(go)},
            {"call": "run_command", "args": {"command": py(PRINTS, project_dir)}},
            {"say": "Charged."},
        ]
    )
    cid, run_id = session_start(client, project_dir, provider)
    snap = until(
        client,
        cid,
        lambda s: len(s["tool_calls"]) == 2 and s["tool_calls"][1]["ended_at"],
        timeout=scaled(20),
    )
    assert snap["tool_calls"][1]["status"] == "succeeded", snap["tool_calls"][1]["result"]
    (card,) = cards(snap)
    assert snap["runs"][0]["status"] == snap["agents"][0]["status"] == "running"
    assert give(client, card["id"]).status_code == 200
    go.touch()
    snap = wait_run(client, cid, run_id, timeout=20)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    first, other, last = session_app.record()["results"]
    assert not first.get("isError") and first["content"][0]["text"] == ASKED
    assert "no key needed" in other["content"][0]["text"]
    assert "key=***" in last["content"][0]["text"]
    assert last["content"][0]["text"].endswith(TOLD + GIVEN)
    assert SECRET not in json.dumps(session_app.record()) and SECRET not in json.dumps(snap)


def test_a_command_at_work_as_it_is_given_prints_it_hidden_and_does_not_have_it(
    make_client, wait_run, project_dir, tmp_path
):
    """It printed the value before it was given, and prints it after: hidden in both, where the user
    or the agent reads it later. Only a command started after has it in its environment."""
    kept, go = tmp_path / "key.txt", tmp_path / "go"
    kept.write_text(SECRET, encoding="utf-8")
    shows = (
        "import os, pathlib, time\n"
        f"kept, go = pathlib.Path({str(kept)!r}), pathlib.Path({str(go)!r})\n"
        "print('before', kept.read_text(), flush=True)\n"
        "while not go.exists(): time.sleep(0.02)\n"
        f"print('after', kept.read_text(), os.environ.get('{NAME}'), flush=True)\n"
    )
    client, model = make_client(
        [ask(), cmd(py(shows, project_dir)), cmd(py(PRINTS, project_dir), id="k2"), text("ok")]
    )
    cid, run_id = start_in_mode(client, project_dir, "full_auto")
    snap = until(
        client,
        cid,
        lambda s: s["commands"] and "before" in (s["commands"][0]["output"] or ""),
        timeout=scaled(20),
    )
    assert give(client, cards(snap)[0]["id"]).status_code == 200
    go.touch()
    snap = wait_run(client, cid, run_id, timeout=20)
    _ask, (_, ran, output), (_, _, later) = results(snap)
    assert ran == "succeeded" and "before ***" in output and "after *** None" in output
    assert "before ***" in snap["commands"][0]["output"]
    assert "key=***" in later
    assert SECRET not in json.dumps(snap) and SECRET not in json.dumps(model.calls)


def test_a_command_at_work_that_prints_it_only_after_leaves_it_nowhere(
    make_client, wait_run, project_dir, tmp_path
):
    kept, started, go = tmp_path / "key.txt", tmp_path / "started", tmp_path / "go"
    kept.write_text(SECRET, encoding="utf-8")
    shows = (
        "import pathlib, time\n"
        f"pathlib.Path({str(started)!r}).touch()\n"
        f"while not pathlib.Path({str(go)!r}).exists(): time.sleep(0.02)\n"
        f"print('after', pathlib.Path({str(kept)!r}).read_text(), flush=True)\n"
    )
    client, model = make_client([ask(), cmd(py(shows, project_dir)), text("ok")])
    bus, events = client.app.state.bus, []
    emit, transient = bus.emit, bus.emit_transient
    bus.emit = lambda *a, **k: (events.append(json.dumps([a, k], default=str)), emit(*a, **k))[1]
    bus.emit_transient = lambda *a, **k: (
        events.append(json.dumps([a, k], default=str)),
        transient(*a, **k),
    )[1]
    cid, run_id = start_in_mode(client, project_dir, "full_auto")
    snap = until(client, cid, lambda s: started.exists() and s, timeout=scaled(20))
    assert give(client, cards(snap)[0]["id"]).status_code == 200
    go.touch()
    snap = wait_run(client, cid, run_id, timeout=20)
    assert "after ***" in results(snap)[1][2]
    assert SECRET not in json.dumps(snap) and SECRET not in json.dumps(model.calls)
    assert not [event for event in events if SECRET in event]
    client.__exit__(None, None, None)
    assert SECRET.encode() not in everything_kept(client)


def test_a_server_that_printed_it_before_it_was_given_shows_it_no_more(
    make_client, wait_run, project_dir, gate
):
    """It keeps running past the answer: its output is hidden from the user's word on - in the chat,
    on record, on a page that is open, and where the next answer reads it. (What the agent was told
    of it before, its start's result, stays as it was told.)"""
    hold = Gate()
    executor = ScriptedExecutor([Script([f"using key {SECRET}\n"], hold=hold)])
    client, model = make_client([serve(), ask(), gate.step(text("one"))], executor=executor)
    bus, synced = client.app.state.bus, []
    transient = bus.emit_transient
    bus.emit_transient = lambda cid, kind, payload: (
        synced.append(payload) if kind == "command.sync" else None,
        transient(cid, kind, payload),
    )[1]
    cid, run_id = start_in_mode(client, project_dir, "full_auto")
    gate.wait_partial()
    snap = until(client, cid, lambda s: SECRET in (s["commands"][0]["output"] or "") and s)
    assert give(client, cards(snap)[0]["id"]).status_code == 200
    snap = client.get(f"/api/conversations/{cid}").json()
    assert snap["commands"][0]["output"] == "using key ***\n"
    assert [one["output"] for one in synced] == [snap["commands"][0]["output"]]
    with client.app.state.runner._factory() as session:
        assert session.get_one(Command, snap["commands"][0]["id"]).output == synced[0]["output"]
    gate.release()
    wait_run(client, cid, run_id)
    model.steps.extend([on_its_id(model, "command_output", call_id="o1"), text("two")])
    more = client.post(f"/api/conversations/{cid}/messages", json={"content": "what did it print"})
    next_run = more.json()["run"]["id"]
    snap = wait_run(client, cid, next_run)
    ((_, _, read),) = results(snap, next_run)
    assert "using key ***" in read and SECRET not in read
    assert snap["commands"][0]["output"] == "using key ***\n"
    hold.release()


# --- its second call waits on that card -------------------------------------------------------------


def test_a_second_call_for_the_name_waits_on_the_one_card(make_client, wait_run, project_dir):
    client, model = make_client([ask(), ask(id="b"), text("charged")])
    cid, run_id = start_in_mode(client, project_dir, "full_auto")
    snap = wait_status(client, cid, "waiting_approval")
    (card,) = cards(snap)
    assert [t["status"] for t in snap["tool_calls"]] == ["pending", "running"]
    snap = until(client, cid, lambda s: s["agents"][0]["status"] == "waiting" and s)
    assert on_board(client) == [("waiting_approval", 1)]
    assert give(client, card["id"]).status_code == 200
    snap = wait_run(client, cid, run_id)
    assert results(snap) == [
        ("ask_secret", "succeeded", ASKED),
        ("ask_secret", "succeeded", GIVEN),
    ]
    assert notes(snap) == []  # (its own call said it)
    assert SECRET not in json.dumps(model.calls)


def test_a_clis_second_call_waits_on_the_card_and_brings_the_word(
    session_app,  # noqa: F811
    wait_run,
    project_dir,
):
    args = {"name": NAME, "why": "to charge the test card"}
    client, provider, _default = session_app(
        [
            {"call": "ask_secret", "args": args},
            {"call": "ask_secret", "args": args},
            {"say": "Charged."},
        ]
    )
    cid, run_id = session_start(client, project_dir, provider)
    card = asked(client, cid)
    until(client, cid, lambda s: s["agents"][0]["status"] == "waiting")
    assert give(client, card["id"]).status_code == 200
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert [one["content"][0]["text"] for one in session_app.record()["results"]] == [ASKED, GIVEN]


def test_a_mistyped_key_is_asked_for_again_and_the_new_one_takes_its_place(
    make_client, wait_run, project_dir, gate
):
    """Given while a step was under way, it is answered as given first; once told, asking again puts
    up a new card. The old value stays hidden, and no command gets it any more."""
    right = "the-right-words-ninety-two"
    shows = f"{PRINTS}; print('old {SECRET}')"
    names = "import os; print('names', [n for n in os.environ if n.startswith('STRIPE')])"
    client, model = make_client(
        [
            ask(),
            gate.step(ask(id="b")),
            ask(id="c"),
            ask(id="d"),
            cmd(py(shows, project_dir)),
            cmd(py(names, project_dir), id="k2"),
            text("charged"),
        ]
    )
    cid, run_id = start_in_mode(client, project_dir, "full_auto")
    gate.wait_partial()
    (card,) = cards(client.get(f"/api/conversations/{cid}").json())
    assert give(client, card["id"], SECRET).status_code == 200
    gate.release()
    again = asked(client, cid)
    assert again["id"] != card["id"]
    runner = client.app.state.runner
    assert runner.commands.secrets(run_id)[NAME] == SECRET
    assert give(client, again["id"], right).status_code == 200
    snap = wait_run(client, cid, run_id, timeout=20)
    (*said, (_, _, output), (_, _, held)) = results(snap)
    assert [one[2] for one in said] == [ASKED, GIVEN, ASKED, GIVEN]
    assert "key=***" in output and "old ***" in output and f"names ['{NAME}']" in held
    for value in (SECRET, right):
        assert value not in json.dumps(model.calls) and value not in json.dumps(results(snap))


def test_a_record_that_fails_leaves_no_call_waiting(
    make_client, wait_run, project_dir, monkeypatch
):
    client, _model = make_client([ask(), ask(id="b"), text("charged")])
    cid, run_id = start_in_mode(client, project_dir, "full_auto")
    card = asked(client, cid)
    until(client, cid, lambda s: s["agents"][0]["status"] == "waiting")
    runner = client.app.state.runner
    record = runner._set_call

    def fails(cid, call_id, **fields):
        if call_id == card["id"]:
            raise RuntimeError("no record")
        return record(cid, call_id, **fields)

    monkeypatch.setattr(runner, "_set_call", fails)
    with pytest.raises(RuntimeError):
        give(client, card["id"])
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert results(snap)[1] == ("ask_secret", "succeeded", GIVEN)


# --- two agents, one name ---------------------------------------------------------------------------


@pytest.mark.parametrize("given", [True, False])
def test_two_agents_each_have_a_card_and_a_value_closes_both_a_no_its_own(
    make_client, wait_run, project_dir, given
):
    one, two = Gate(), Gate()
    client, model, cid, run_id = setup(
        make_client,
        project_dir,
        {
            "Lead": [
                step(
                    call("spawn_agent", {"role": "Coder", "task": "a"}, "s1"),
                    call("spawn_agent", {"role": "Tester", "task": "b"}, "s2"),
                ),
                text("done"),
            ],
            "Coder": [ask(why="to build"), one.step(step(call("list_dir", {}, "l"))), text("A")],
            "Tester": [ask(why="to test"), two.step(step(call("list_dir", {}, "l"))), text("B")],
        },
    )
    one.wait_partial()
    two.wait_partial()
    snap = client.get(f"/api/conversations/{cid}").json()
    assert {json.loads(t["arguments"])["why"] for t in cards(snap)} == {"to build", "to test"}
    coder = next(a["id"] for a in snap["agents"] if a["name"] == "Coder")
    mine = next(t for t in cards(snap) if t["agent_id"] == coder)
    assert give(client, mine["id"], SECRET if given else None).status_code == 200
    snap = client.get(f"/api/conversations/{cid}").json()
    assert len(cards(snap)) == (0 if given else 1)
    one.release()
    two.release()
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    told = {
        name: json.dumps(model.calls_of[name][2], ensure_ascii=False)
        for name in ("Coder", "Tester")
    }
    assert ("was given" in told["Coder"], "was given" in told["Tester"]) == (given, given)
    assert "declined to give" not in told["Tester"]
    assert ("declined to give" in told["Coder"]) is not given
    assert lines(snap) == ([] if given else [closed("Tester")])


# --- its work ends ----------------------------------------------------------------------------------


def test_an_agent_that_ends_with_its_card_open_closes_it_and_the_turn_goes_on(
    make_client, wait_run, project_dir, gate
):
    client, _model, cid, run_id = setup(
        make_client,
        project_dir,
        {
            "Lead": [
                step(call("spawn_agent", {"role": "Coder", "task": "a"}, "s1")),
                gate.step(text("the key is missing")),
            ],
            "Coder": [ask(), text("not done: no key")],
        },
    )
    gate.wait_partial()
    snap = client.get(f"/api/conversations/{cid}").json()
    (row,) = [t for t in snap["tool_calls"] if t["name"] == "ask_secret"]
    assert (row["status"], row["result"]) == ("interrupted", asks_open.UNANSWERED)
    assert lines(snap) == [closed("Coder")]
    # Nothing takes a value for it any more, though its answer goes on.
    assert give(client, row["id"]).status_code == 409
    assert client.app.state.runner._secrets_given == {}
    gate.release()
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"


def test_the_orchestrators_card_closes_as_its_answer_ends(make_client, wait_run, project_dir):
    client, _model = make_client([ask(), text("not done: no key")])
    cid, run_id = start_in_mode(client, project_dir, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed"
    assert results(snap) == [("ask_secret", "interrupted", asks_open.UNANSWERED)]
    assert lines(snap) == [closed("Orchestrator")]


@pytest.mark.parametrize("given", [True, False])
def test_a_value_given_as_a_sub_agent_ends_is_not_lost(
    make_client, wait_run, project_dir, gate, given
):
    """It wrote its last words as the key came: a step more to use it. A no adds nothing to them."""
    client, model, cid, run_id = setup(
        make_client,
        project_dir,
        {
            "Lead": [
                step(call("spawn_agent", {"role": "Coder", "task": "a"}, "s1")),
                text("ok"),
            ],
            "Coder": [ask(), gate.step(text("not done: no key")), text("done with the key")],
        },
    )
    gate.wait_partial()
    (card,) = cards(client.get(f"/api/conversations/{cid}").json())
    assert give(client, card["id"], SECRET if given else None).status_code == 200
    gate.release()
    snap = wait_run(client, cid, run_id)
    said = "done with the key" if given else "not done: no key"
    assert said in tool_result(model.calls_of["Lead"][1], "s1")
    assert len(model.calls_of["Coder"]) == (3 if given else 2)
    if given:
        last = [m["content"] for m in model.calls_of["Coder"][2]]
        assert TOLD + GIVEN in last and last[-1] == ANSWER_AGAIN
    assert lines(snap) == []


def test_a_stop_while_it_works_closes_the_card_once_and_takes_no_value(
    make_client, wait_run, project_dir, gate
):
    client, _model, cid, run_id = setup(
        make_client, project_dir, {"Lead": [ask(), gate.step(text("never"))]}
    )
    gate.wait_partial()
    (card,) = cards(client.get(f"/api/conversations/{cid}").json())
    client.post(f"/api/runs/{run_id}/cancel")
    snap = wait_run(client, cid, run_id)
    assert results(snap) == [("ask_secret", "interrupted", asks_open.UNANSWERED)]
    assert lines(snap) == [closed("Orchestrator")]
    assert give(client, card["id"]).status_code == 409
    runner = client.app.state.runner
    assert (runner._secret_asks, runner._secrets_given) == ({}, {})
