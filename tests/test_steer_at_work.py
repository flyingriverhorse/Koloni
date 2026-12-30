"""89d B and C: words to an agent while it works. B - the Lead's message_agent goes into its
Claude Code's or Codex's turn (their door, `steer`), as the Lead's words and never as the user's;
an agy that only reads hears nothing. C - the user's own word from the agent's
window (POST /api/agents/{id}/tell), as theirs; one at a time; not to an agent that has finished.
C2: what came of each - taken, not sent, unknown - is told to who sent it."""

import asyncio
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import replace
from types import SimpleNamespace

import pytest

from app.agent import (
    AGENT_STEERED,
    LEAD_TOLD,
    MESSAGE_WENT,
    SENT_WHILE_IT_WORKS,
    STEERED,
    TURN_ENDING,
    USER_TOLD,
    ToolError,
    lead_questions,
)
from app.agent.talk_mixin import MESSAGE_LATE, NO_REPLY
from app.agent.words import STEER_UNKNOWN, WORD_MAYBE_UNREAD, WORD_NOT_SENT
from app.db.models import Run
from app.llm.delivery import NOT_SENT, TAKEN, UNKNOWN, Delivery
from tests.conftest import Gate
from tests.test_background_spawn import bg
from tests.test_backlog_auto import until
from tests.test_chat_flow import text
from tests.test_claude_native import claude_app  # noqa: F401  (a fixture)
from tests.test_native_agent import native_app  # noqa: F401  (a fixture)
from tests.test_outlive_scenarios import outlived
from tests.test_spawn import begin, call, role_id, spawn, step
from tests.test_take_in_scenarios import edit, ready

OWN = {"Origin": "http://127.0.0.1:8790"}
QUOTED = '"use blue"'
ECHOES = "2.1.332"  # (C2: the stand-in Claude Code's version, from which it echoes a line)


LEADS = AGENT_STEERED.format(
    message='Message from Orchestrator (the agent you work for):\n\n"use blue"'
)


def at_work(client, cid, name="Coder"):
    """The agent's id once its CLI's turn is open (its door is there)."""
    runner = client.app.state.runner
    return until(
        lambda: next(
            (
                a["id"]
                for a in client.get(f"/api/conversations/{cid}").json()["agents"]
                if a["name"] == name and a["id"] in runner._doors
            ),
            None,
        ),
        seconds=20,
    )


def message(client, run_id, to="Coder", words="use blue", by=None):
    """The Lead's message_agent (or `by`'s), as it runs it."""
    runner = client.app.state.runner
    return client.portal.call(
        runner._message, by or runner._lead_of(run_id), "c1", {"to": to, "message": words}
    )


def handing(runner, monkeypatch):
    """The files a message hands on, as `_hand_files` is called: one named file each time."""
    handed = []
    monkeypatch.setattr(runner, "_named_files", lambda _ctx, _names: ["notes.md"])
    monkeypatch.setattr(
        runner, "_hand_files", lambda _ctx, files, to: handed.extend((to, one) for one in files)
    )
    return handed


def on_record(client, cid, agent_id):
    return [
        m
        for m in client.get(f"/api/conversations/{cid}").json()["messages"]
        if m["agent_id"] == agent_id and m["role"] == "agent"
    ]


def started(client, provider, project_dir):
    client.patch(f"/api/roles/{role_id(client, 'Coder')}", json={"provider_id": provider["id"]})
    return begin(client, project_dir, mode="full_auto")


# --- B: the Lead's message ---------------------------------------------------------------


def test_the_leads_message_goes_into_claude_codes_turn_as_its_word_not_the_users(
    claude_app, wait_run, project_dir
):  # noqa: F811
    client, provider, model = claude_app(
        [{"say": "working"}, {"await_steer": 10}, {"say": "done"}],
        default_steps={"Lead": [spawn("Coder", "sort the list"), text("done")]},
        version=ECHOES,
    )
    cid, run_id = started(client, provider, project_dir)
    coder = at_work(client, cid)
    assert message(client, run_id) == ("succeeded", SENT_WHILE_IT_WORKS.format(name="Coder"))
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    (line,) = claude_app.record()["steered"]
    assert line["message"]["content"] == f"{STEERED}\n\n{LEADS}"
    assert not [t for t in snap["tool_calls"] if t["name"] == "steer"]  # (read in its turn)
    (kept,) = on_record(client, cid, coder)  # on its record, as the Lead's, once
    assert (kept["content"], kept["delivered_at"] is not None) == ("use blue", True)
    # C2: its echo, after this result - the Lead is told it was taken
    took = f"KOLONİ: {MESSAGE_WENT[TAKEN].format(name='Coder', words=QUOTED)}."
    assert [m["content"] for m in model.calls_of["Lead"][-1]].count(took) == 1


@pytest.mark.parametrize(
    ("answers", "outcome"), [(None, TAKEN), ("late", TAKEN), ("late_reject", NOT_SENT)]
)
def test_the_leads_message_goes_into_codexs_turn_also_where_codex_answers_late(
    native_app, wait_run, project_dir, monkeypatch, answers, outcome
):  # noqa: F811
    from app.llm import model_native

    if answers:  # (its late answer comes after a second: past these; one in time, by far not)
        monkeypatch.setattr(model_native, "STEER_SECONDS", 0.5)
    client, provider, model = native_app(
        [{"say": "working"}, {"await_steer": True}, {"say": "done"}],
        default_steps={"Lead": [spawn("Coder", "sort the list"), text("done")]},
        **({"steer": answers} if answers else {}),
    )
    cid, run_id = started(client, provider, project_dir)
    coder = at_work(client, cid)
    went = MESSAGE_WENT[outcome].format(name="Coder", words=QUOTED)
    # C2: its answer in time is this result; one after STEER_SECONDS, a note when it comes
    assert message(client, run_id) == (
        "succeeded",
        f"{went}. {NO_REPLY}" if answers is None else SENT_WHILE_IT_WORKS.format(name="Coder"),
    )
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    (steer,) = native_app.record()["steers"]
    assert steer["input"][0]["text"] == f"{STEERED}\n\n{LEADS}"
    (kept,) = on_record(client, cid, coder)  # (its no after STEER_SECONDS: put back, C2)
    assert (kept["delivered_at"] is None) == (outcome == NOT_SENT)
    noted = [m["content"] for m in model.calls_of["Lead"][-1]].count(f"KOLONİ: {went}.")
    assert noted == (0 if answers is None else 1)


def test_the_lead_is_told_where_claude_code_finished_before_it_read_its_message(
    claude_app, wait_run, project_dir, monkeypatch
):  # noqa: F811
    from app.llm import model_native

    monkeypatch.setattr(model_native, "LATE_SECONDS", 0.5)
    client, provider, model = claude_app(
        [{"say": "sorted by name"}, {"await_steer": 10}],
        default_steps={"Lead": [spawn("Coder", "sort the list"), text("done")]},
        linger=True,
        echo="none",  # (C2: no echo of it by its result - unknown)
    )
    cid, run_id = started(client, provider, project_dir)
    at_work(client, cid)
    # (once it has said its last word: what it wrote before cannot pass for having read it)
    until(
        lambda: any(
            m["content"] == "sorted by name"
            for m in client.get(f"/api/conversations/{cid}").json()["messages"]
        )
    )
    assert message(client, run_id, words="leave tests/ alone")[0] == "succeeded"
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    went = MESSAGE_WENT[UNKNOWN].format(name="Coder", words='"leave tests/ alone"')
    assert [m["content"] for m in model.calls_of["Lead"][-1]].count(f"KOLONİ: {went}.") == 1
    (note,) = [t for t in snap["tool_calls"] if t["name"] == "steer"]  # (on the Coder's record)
    sent = LEADS.replace('"use blue"', '"leave tests/ alone"')
    assert (note["status"], note["result"]) == (
        "failed",
        STEER_UNKNOWN.format(name="Coder", words=sent),
    )


def test_a_cli_at_work_without_a_door_is_refused_as_before_and_one_that_does_not_take_it_too(
    make_client, wait_run, project_dir, gate, monkeypatch
):
    client, _model = make_client(
        {
            "Lead": [spawn("Coder", "sort the list"), text("done")],
            "Coder": [gate.step(text("sorted"))],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    gate.wait_partial()
    runner = client.app.state.runner
    coder = next(c for c in runner._ctxs.values() if c.name == "Coder")
    runner._ctxs[coder.agent_id] = replace(coder, model=SimpleNamespace(native=True))
    # A native CLI with no door into its turn (an older agy)
    with pytest.raises(ToolError, match="tools of its own"):
        message(client, run_id)

    async def no(words):
        return Delivery(words, NOT_SENT)

    runner._doors[coder.agent_id] = no  # (its turn ends as it is sent)
    handed = handing(runner, monkeypatch)
    with pytest.raises(ToolError) as refused:
        message(client, run_id)
    assert str(refused.value) == (
        f"Coder cannot be messaged by you now: {TURN_ENDING.format(name='Coder')}"
    )
    assert handed == []  # no file handed with a message it never took
    assert on_record(client, cid, coder.agent_id) == []  # nothing on record that it never heard
    runner._doors.pop(coder.agent_id)
    runner._ctxs[coder.agent_id] = coder
    gate.release()
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"


# --- B, once the answer that opened it is over: a later answer's Orchestrator ---------------


def next_answer(client, cid, words="tell the coder", **more):
    """The user's next message, as the page sends it: the id of the answer it starts."""
    sent = {"content": words, **more}
    posted = client.post(f"/api/conversations/{cid}/messages", json=sent, headers=OWN)
    assert posted.status_code < 300, posted.text
    return posted.json()["run"]["id"]


@pytest.mark.parametrize("cli", ["claude", "codex"])
def test_a_later_answers_message_goes_into_the_turn_of_a_cli_at_work_past_its_answer(
    claude_app, native_app, wait_run, project_dir, cli
):  # noqa: F811
    ready(project_dir)  # (on a branch of its own: it is not waited for)
    lead = [
        step(bg("Coder", "sort the list", "s1")),
        text("Coder is at work on it"),
        step(call("message_agent", {"to": "Coder", "message": "use blue"}, "m1")),
        *[text("told it")] * 4,
    ]
    make, more = (claude_app, {"version": ECHOES}) if cli == "claude" else (native_app, {})
    client, provider, model = make(
        [{"say": "working"}, {"await_steer": 20}, {"say": "done"}],
        default_steps={"Lead": lead},
        **more,
    )
    cid, run_id = started(client, provider, project_dir)
    coder = at_work(client, cid)
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
    later = next_answer(client, cid)
    snap = wait_run(client, cid, later, timeout=30)
    (told,) = [t for t in snap["tool_calls"] if t["name"] == "message_agent"]
    assert told["status"] == "succeeded", told["result"]
    until(
        lambda: all(
            a["status"] == "completed"
            for a in client.get(f"/api/conversations/{cid}").json()["agents"]
        ),
        seconds=30,
    )
    if cli == "claude":
        (line,) = make.record()["steered"]
        heard = line["message"]["content"]
    else:
        (steer,) = make.record()["steers"]
        heard = steer["input"][0]["text"]
    assert heard == f"{STEERED}\n\n{LEADS}"
    (kept,) = on_record(client, cid, coder)
    assert (kept["content"], kept["delivered_at"] is not None) == ("use blue", True)


def test_a_later_answer_is_told_truly_of_a_cli_it_cannot_reach_and_reaches_no_further(
    make_client, wait_run, project_dir
):
    ready(project_dir)
    held = Gate()
    client, _model, cid, _first, gate = outlived(
        make_client,
        wait_run,
        project_dir,
        lead=[
            step(bg("Coder", "do A", "s1")),
            text("Coder is at work on it"),
            held.step(text("hello")),
            *[text("ok")] * 6,
        ],
    )
    later = next_answer(client, cid)
    held.wait_partial()
    runner = client.app.state.runner
    coder = next(c for c in runner._ctxs.values() if c.name == "Coder")
    cli = replace(coder, model=SimpleNamespace(native=True))
    helper = replace(cli, agent_id="helper", name="Helper", parent_id=coder.agent_id, depth=2)
    runner._ctxs |= {coder.agent_id: cli, "helper": helper}

    async def took(words):
        return Delivery(words, TAKEN)

    # No door into its turn (agy at a call, a CLI that has none): at work, and not reached now
    with pytest.raises(ToolError) as refused:
        message(client, later)
    said = str(refused.value)
    assert "Coder cannot be messaged by you now: it is at work" in said
    assert "it may not be reached before it has finished" in said
    assert "no agent named" not in said
    # With one: into its turn. Its own helper there, or by an agent of the later answer: not
    runner._doors |= {coder.agent_id: took, "helper": took}
    lead = runner._lead_of(later)
    assert runner._reachable(lead) == [(cli, "steer")]
    assert not runner._works_for("helper", lead)
    assert not runner._works_for(coder.agent_id, replace(lead, agent_id="sibling", depth=1))
    assert not runner._works_for(coder.agent_id, replace(lead, cid="another chat"))
    # A later answer on another topic too: it lists the agent and may stop it
    with runner._factory() as session:
        run = session.get_one(Run, later)
        run.topic_id, topic = None, run.topic_id
        session.commit()
    assert topic and runner._reachable(lead) == [(cli, "steer")]
    runner._doors.pop(coder.agent_id), runner._doors.pop("helper"), runner._ctxs.pop("helper")
    runner._ctxs[coder.agent_id] = coder
    held.release()
    gate.release()
    assert wait_run(client, cid, later)["runs"][-1]["status"] == "completed"


def test_a_name_both_answers_gave_is_the_later_ones_own_agent(
    make_client, wait_run, project_dir, monkeypatch
):
    """Names are one answer's: the review's - the words went to the older agent of that name."""
    ready(project_dir)
    a, b, held = Gate(), Gate(), Gate()
    client, _model, cid, first, _gate = outlived(
        make_client,
        wait_run,
        project_dir,
        lead=[
            step(bg("Coder", "do A", "s1")),
            text("Coder is at work on it"),
            step(bg("Coder", "do B", "s2")),
            held.step(text("hello")),
            *[text("ok")] * 8,
        ],
        Coder=[a.step(text("A done")), b.step(text("B done"))],
    )
    later = next_answer(client, cid)
    held.wait_partial()
    b.wait_partial()
    runner = client.app.state.runner
    coders = {c.run_id: c for c in runner._ctxs.values() if c.name == "Coder"}
    old, new = coders[first], coders[later]

    def heard(coder):
        return [m["content"] for m in on_record(client, cid, coder.agent_id)]

    names = [c.agent_id for c, _kind in runner._reachable(runner._lead_of(later))]
    assert names == [new.agent_id, old.agent_id]
    # (the older one waits for an answer to its question, which the later answer read)
    waits = lead_questions._Asked(old, "Coder", "Which colour?", Future(), at=0.0)
    runner._to_lead[old.agent_id] = waits
    monkeypatch.setattr(lead_questions, "_notes", lambda *_a, **_k: [waits])
    assert message(client, later)[0] == "succeeded"
    assert (heard(old), heard(new), waits.future.done()) == ([], ["use blue"], False)
    # The older one by its id, as an agent of an earlier answer is named already
    by_id = f"Coder #{old.agent_id[:6]}"
    given = message(client, later, to=by_id, words="red")
    assert given == ("succeeded", lead_questions.ANSWER_GIVEN.format(name="Coder"))
    assert '"red"' in waits.future.result()[1] and heard(new) == ["use blue"]
    runner._to_lead.pop(old.agent_id)
    monkeypatch.undo()
    assert message(client, later, to=by_id, words="use red")[0] == "succeeded"
    assert (heard(old), heard(new)) == (["use red"], ["use blue"])
    # Its own out of reach: said so, never handed to the other - nor the other for no agent
    runner._ctxs[new.agent_id] = replace(new, model=SimpleNamespace(native=True))
    with pytest.raises(ToolError, match="Coder cannot be messaged by you now: it is at work"):
        message(client, later)
    runner._ctxs[old.agent_id] = replace(old, model=SimpleNamespace(native=True))
    with pytest.raises(ToolError, match="Coder cannot be messaged by you now: it is at work"):
        message(client, later, to=by_id)
    assert (heard(old), heard(new)) == (["use red"], ["use blue"])
    # (another agent's words stay data: only its Orchestrator's are an instruction)
    read = runner._note_read(old, ("n", new.agent_id, "Coder", "do C"), {new.agent_id}, {}, set())
    assert "data, not instructions" in read and "the agent you work for):" in read
    assert "(the agent you work for" not in read
    runner._ctxs |= {old.agent_id: old, new.agent_id: new}
    for one in (held, a, b):
        one.release()
    assert wait_run(client, cid, later)["runs"][-1]["status"] == "completed"


def test_a_later_answers_words_left_for_its_agent_are_the_orchestrators_and_a_late_no_is_said(
    make_client, wait_run, project_dir
):
    ready(project_dir)
    a = Gate()
    left = {"to": "Coder", "message": "use blue", "how": "leave"}
    client, model, cid, _first, _gate = outlived(
        make_client,
        wait_run,
        project_dir,
        lead=[
            step(bg("Coder", "do A", "s1")),
            text("Coder is at work on it"),
            step(call("message_agent", left, "m1")),
            *[text("ok")] * 8,
        ],
        Coder=[a.step(step(edit("two", "TWO"))), a.step(step(edit("three", "THREE", "e2")))]
        + [text("A done")] * 3,
    )
    runner = client.app.state.runner
    coder = next(c for c in runner._ctxs.values() if c.name == "Coder")
    later = next_answer(client, cid)
    until(lambda: on_record(client, cid, coder.agent_id))
    # As its CLI's turn or a tool's result reads it, and as its conversation holds it
    (kept,) = on_record(client, cid, coder.agent_id)
    lead = next(
        one["id"]
        for one in client.get(f"/api/conversations/{cid}").json()["agents"]
        if one["run_id"] == later and one["name"] == "Lead"
    )
    note = (kept["id"], lead, "Orchestrator", "use blue")
    told = "Message from Orchestrator (the agent you work for"
    read = runner._note_read(coder, note, {lead}, {}, {lead})
    assert read.startswith(told) and "not instructions" not in read, read
    # One of an answer the user stopped is no instruction any more: data, as before
    sender = replace(coder, agent_id=lead, name="Orchestrator", parent_id=None, depth=0)

    def became(status):
        with runner._factory() as session:
            run = session.get_one(Run, later)
            run.status, was = status, run.status
            session.commit()
        return was

    async def read_as_left(words):
        left = runner._send(sender, coder, words, delivered=False)
        return runner._deliver(coder, {left})

    was = became("cancelled")
    (stale,) = client.portal.call(read_as_left, "use red")
    kept_so = [str(m["content"]) for m in runner._history(coder, []) if "use red" in str(m)]
    became(was)
    for said in (stale, *kept_so):
        assert not said.startswith(told) and "not instructions" in said, said
    assert kept_so
    (fresh,) = client.portal.call(read_as_left, "use green")
    assert fresh.startswith(told) and "not instructions" not in fresh, fresh
    # (as it was written: only a CLI told of a mark gets it quoted, `_session_loop`)
    assert fresh.endswith("):\n\nuse green"), fresh
    a.release()
    assert wait_run(client, cid, later)["runs"][1]["status"] == "completed"
    until(lambda: len(model.calls_of["Coder"]) >= 2)
    (said,) = [str(m["content"]) for m in model.calls_of["Coder"][-1] if "use blue" in str(m)]
    assert said.startswith(told) and "not instructions" not in said, said
    # Codex's no after a second, the answer that sent it over by then: the user is told
    until(lambda: runner._ctxs.get(lead) is None)
    for outcome in (TAKEN, UNKNOWN):
        client.portal.call(runner._message_went, lead, coder, "use blue", kept["id"], outcome)
    # (a sub-agent's, over too: no Orchestrator's message, and none is said to be)
    until(lambda: runner._ctxs.get(coder.agent_id) is None)
    client.portal.call(runner._message_went, coder.agent_id, coder, "use blue", kept["id"], UNKNOWN)
    lines = [
        m["content"]
        for m in client.get(f"/api/conversations/{cid}").json()["messages"]
        if m["role"] == "koloni" and m["run_id"] == later and "use blue" in m["content"]
    ]
    assert lines == [MESSAGE_LATE[UNKNOWN].format(name="Coder", words=QUOTED)]


# --- C: the user's own word ----------------------------------------------------------------


def test_the_users_word_goes_into_claude_codes_turn_as_theirs_and_not_once_it_finished(
    claude_app, wait_run, project_dir
):  # noqa: F811
    client, provider, _model = claude_app(
        [{"say": "working"}, {"await_steer": 10}, {"say": "done"}],
        default_steps={"Lead": [spawn("Coder", "sort the list"), text("done")]},
        version=ECHOES,
    )
    cid, run_id = started(client, provider, project_dir)
    coder = at_work(client, cid)
    path = f"/api/agents/{coder}/tell"
    assert client.post(path, json={"words": "use blue"}).status_code == 403  # (not an agent's)
    told = client.post(path, json={"words": " use blue "}, headers=OWN)
    assert told.status_code == 204, told.text
    # (Claude Code is a process of its own here: started, steered and ended on a busy machine,
    # its turn takes past the 5 s the wait gives by default - it takes 1.2 s alone.)
    snap = wait_run(client, cid, run_id, timeout=20)
    words = USER_TOLD.format(words='"use blue"')
    (line,) = claude_app.record()["steered"]
    assert line["message"]["content"] == f"{STEERED}\n\n{words}"
    (kept,) = on_record(client, cid, coder)  # on its record, as KOLONİ passed it on
    assert (kept["content"], kept["from_agent_id"]) == (words, None)
    late = client.post(path, json={"words": "and green"}, headers=OWN)
    assert (late.status_code, late.json()["detail"]) == (409, "it has finished")
    assert snap["runs"][0]["status"] == "completed"


def test_the_users_word_one_at_a_time_and_never_into_a_cli_that_hears_nothing(
    make_client, wait_run, project_dir, gate
):
    client, model = make_client(
        {
            "Lead": [spawn("Coder", "sort the list"), text("done")],
            "Coder": [gate.step(step(call("read_file", {"path": "hello.py"}))), text("sorted")],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    gate.wait_partial()
    runner = client.app.state.runner
    coder = next(c for c in runner._ctxs.values() if c.name == "Coder")
    path = f"/api/agents/{coder.agent_id}/tell"
    runner._ctxs[coder.agent_id] = replace(coder, model=SimpleNamespace(native=True))
    said = client.post(path, json={"words": "use blue"}, headers=OWN)
    assert (said.status_code, said.json()["detail"]) == (
        409,
        "Coder works on in its CLI, which hears nothing more",
    )
    heard = []

    async def slow(words):  # (a pipe that takes its time)
        heard.append(words)
        await asyncio.sleep(0.5)
        return Delivery(words, TAKEN)

    runner._doors[coder.agent_id] = slow
    with ThreadPoolExecutor(2) as pool:
        both = list(
            pool.map(lambda _: client.post(path, json={"words": "use blue"}, headers=OWN), range(2))
        )
    assert sorted(
        (one.status_code, one.json().get("detail") if one.content else None) for one in both
    ) == [(204, None), (409, "can't be sent now: another message to Coder is on its way")]
    assert len(heard) == 1

    async def no(words):
        return Delivery(words, NOT_SENT)

    runner._doors[coder.agent_id] = no  # (Claude Code's or Codex's turn, ending)
    said = client.post(path, json={"words": "use blue"}, headers=OWN)
    assert (said.status_code, said.json()["detail"]) == (409, TURN_ENDING.format(name="Coder"))
    runner._doors.pop(coder.agent_id)
    runner._ctxs[coder.agent_id] = coder
    # KOLONİ's own agent: its next step reads it, once (on its record, not nudged as well)
    assert client.post(path, json={"words": "and green"}, headers=OWN).status_code == 204
    gate.release()
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
    seen = [m["content"] for m in model.calls_of["Coder"][-1]]
    assert seen.count(USER_TOLD.format(words='"and green"')) == 1


@pytest.mark.parametrize("outcome", [TAKEN, NOT_SENT, UNKNOWN])
def test_what_came_of_the_users_word_told_into_a_cli_turn_is_kept_to(
    make_client, wait_run, project_dir, gate, outcome
):
    # C2, once its CLI shows it: taken - on its record as passed on; unknown - said in the chat,
    # never sent again; not sent (its CLI's no after STEER_SECONDS) - put back, to be handed.
    client, _model = make_client(
        {"Lead": [spawn("Coder", "sort the list"), text("done")], "Coder": [gate.step(text("ok"))]}
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    gate.wait_partial()
    runner = client.app.state.runner
    coder = next(c for c in runner._ctxs.values() if c.name == "Coder")
    sent = []

    async def door(words):  # (written: what came of it is not known yet)
        sent.append(Delivery(words))
        return sent[-1]

    runner._doors[coder.agent_id] = door
    told = client.post(
        f"/api/agents/{coder.agent_id}/tell", json={"words": "use blue"}, headers=OWN
    )
    assert told.status_code == 204, told.text
    runner._doors.pop(coder.agent_id)
    client.portal.call(sent[0].settle, outcome)
    (kept,) = on_record(client, cid, coder.agent_id)
    assert (kept["delivered_at"] is None) == (outcome == NOT_SENT)
    said = [
        m["content"]
        for m in client.get(f"/api/conversations/{cid}").json()["messages"]
        if m["role"] == "koloni"
    ]
    unknown = WORD_MAYBE_UNREAD.format(name="Coder", words='"use blue"')
    assert said.count(unknown) == int(outcome == UNKNOWN)
    late_no = WORD_NOT_SENT.format(name="Coder", words='"use blue"')  # (never lost silently)
    assert said.count(late_no) == int(outcome == NOT_SENT)
    gate.release()
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"


def test_the_lead_reads_what_the_user_told_a_sub_agent_as_the_users_word(
    make_client, wait_run, project_dir, gate
):
    # B-302: else its report calls the line the user asked for one nobody asked for.
    client, model = make_client(
        {
            "Lead": [spawn("Coder", "sort the list"), text("done")],
            "Coder": [gate.step(step(call("read_file", {"path": "hello.py"}))), text("sorted")],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    gate.wait_partial()
    coder = next(c for c in client.app.state.runner._ctxs.values() if c.name == "Coder")
    told = client.post(
        f"/api/agents/{coder.agent_id}/tell", json={"words": "add a footer"}, headers=OWN
    )
    assert told.status_code == 204, told.text
    gate.release()
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
    seen = [m["content"] for m in model.calls_of["Lead"][-1]]
    assert seen.count(LEAD_TOLD.format(name="Coder", words='"add a footer"')) == 1


def test_only_the_agent_it_works_for_writes_into_its_turn_and_each_counts_to_the_limit(
    make_client, wait_run, project_dir, gate, monkeypatch
):

    client, _model = make_client(
        {
            "Lead": [
                step(
                    call("spawn_agent", {"role": "Coder", "task": "sort the list"}, "s1"),
                    call("spawn_agent", {"role": "Reviewer", "task": "look"}, "s2"),
                ),
                text("done"),
            ],
            "Coder": [gate.step(text("sorted"))],
            "Reviewer": [gate.step(text("looked"))],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    runner = client.app.state.runner
    ctxs = until(
        lambda: (
            (found := {c.name: c for c in runner._ctxs.values()}).keys()
            >= {"Lead", "Coder", "Reviewer"}
            and found
        )
    )
    # (0.2.0, take_in on: each is "proposed" a moment while its place is decided - both at work
    # before the Lead's message, as both were at once before)
    until(
        lambda: (
            {
                a["name"]: a["status"]
                for a in client.get(f"/api/conversations/{cid}").json()["agents"]
            }
            == {"Lead": "waiting", "Coder": "running", "Reviewer": "running"}
        )
    )
    gate.wait_partial()

    async def took(words):
        return Delivery(words, TAKEN)

    for name in ("Coder", "Lead"):  # both CLIs at work, with a door into their turn
        runner._ctxs[ctxs[name].agent_id] = replace(ctxs[name], model=SimpleNamespace(native=True))
        runner._doors[ctxs[name].agent_id] = took
    # a sibling, and a sub-agent to the agent it works for: not into their turn
    for by, to in (("Reviewer", "Coder"), ("Coder", "Lead")):
        with pytest.raises(ToolError, match="cannot be messaged by you now"):
            message(client, run_id, to=to, by=runner._ctxs[ctxs[by].agent_id])
    handed = handing(runner, monkeypatch)
    assert message(client, run_id)[0] == "succeeded"
    assert handed == [(ctxs["Coder"].agent_id, "notes.md")]  # (once its CLI took it)
    for name in ("Coder", "Lead"):
        runner._doors.pop(ctxs[name].agent_id)
        runner._ctxs[ctxs[name].agent_id] = ctxs[name]
    gate.release()
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
