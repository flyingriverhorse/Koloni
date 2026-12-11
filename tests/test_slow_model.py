"""K-yavas (the user, 20 Nov 2026): a turn the user watches sat for minutes with nothing happening -
a free model queued 7 min for the Orchestrator, Codex at its 5-hour limit answering every
7-10 min - and Stop was the only way out. Now its Orchestrator's model, silent for
WATCHED_SLOW_MINUTES, is said in the chat on one line of KOLONİ's own (0.1.14: a card before, Keep
waiting or Stop and pick another model). Nothing is stopped for it; a sub-agent and a turn nobody
watches are as before."""

import asyncio
import threading
import time
from dataclasses import replace
from types import SimpleNamespace

from sqlalchemy import select

from app.agent import merge
from app.agent.limits_mixin import WATCHED_SLOW_MINUTES
from app.config import load_settings
from app.db.models import Agent, BoardPost, Command, Question, ToolCall, now
from app.main import create_app
from tests.conftest import scaled
from tests.fakes import ScriptedModel
from tests.keyed import TestClient
from tests.test_chat_flow import text
from tests.test_lead_decides import fire
from tests.test_parallel import now_snap, until
from tests.test_spawn import begin, spawn
from tests.test_team_requests_scenarios import agent
from tests.turn_helpers import HeldClock, on_loop

OWN = {"Origin": "http://127.0.0.1:8790"}
SLOW = WATCHED_SLOW_MINUTES * 60.0
# The card of before 0.1.14, as `_slow_asked` wrote it.
OLD_CARD = "Codex · gpt-6-astra has not answered for 5 min. Keep waiting, or stop this turn and pick another model?"
OLD_OPTIONS = ["Keep waiting", "Stop and pick another model"]


def slow_timers(clock):
    return [t for t in clock.set if t.delay == SLOW and not t.cancelled]


def once(ready, what, timeout=5):
    """`ready()`'s value once it is true."""
    deadline = time.monotonic() + scaled(timeout)
    while not (found := ready()):
        assert time.monotonic() < deadline, what
        time.sleep(0.01)
    return found


def armed(clock, timeout=5):
    """The slow clock of the turn, once it is set."""
    return once(lambda: slow_timers(clock), "no slow clock was set", timeout)


def who(snap):
    lead = agent(snap, "Lead")
    return f"{lead['provider_name']} · {lead['model_id']}"


def nothing_left(runner):
    assert not runner._slow_turns and not runner._answers and not runner._asks_aside


def said(who):
    return f"No answer from {who} for 5 minutes - Stop ends the turn."


def lines(snap):
    return [m["content"] for m in snap["messages"] if m["role"] == "koloni"]


def told(client, cid):
    """The chat, once KOLONİ's line is in it."""
    return until(client, cid, lambda snap: lines(snap) and snap)


async def held(event: threading.Event) -> None:
    while not event.is_set():
        await asyncio.sleep(0.01)


class Queued(ScriptedModel):
    """A CLI session for the Lead that says each of `lines`, each then held until the test lets
    it go on; then its answer."""

    session = True

    def __init__(self, lines):
        super().__init__([])
        self.lines, self.go = lines, [threading.Event() for _ in lines]
        self.at, self.ended = -1, False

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
        try:
            for i, line in enumerate(self.lines):
                await on_text(line)
                self.at = i
                await held(self.go[i])
            await on_text("done")
        except asyncio.CancelledError:
            self.ended = True
            raise
        return SimpleNamespace(input_tokens=5, output_tokens=1, model=None)


def queued_app(settings_env, lines):
    cli = Queued(lines)
    client = TestClient(
        create_app(load_settings(settings_env), model=cli), base_url="http://127.0.0.1:8790"
    )
    client.__enter__()
    client.headers.update(OWN)
    return client, cli


def at(cli, i):
    once(lambda: cli.at >= i, f"the session never came to its line {i}")


# --- a silent model --------------------------------------------------------------------------------


def test_a_silent_orchestrator_is_said_once_in_the_chat_and_nothing_is_stopped(
    make_client, wait_run, project_dir, gate
):
    client, _model = make_client([gate.step(text("done at last"))])
    runner = client.app.state.runner
    clock = runner.call_later = HeldClock()
    cid, run_id = begin(client, project_dir)
    gate.wait_partial()
    (timer,) = armed(clock)
    fire(client, timer)
    snap = told(client, cid)
    assert lines(snap) == [said(who(snap))]
    assert snap["questions"] == []  # (no card: nothing waits for the user)
    assert snap["runs"][0]["status"] == "running"
    assert agent(snap, "Lead")["status"] == "running"
    assert slow_timers(clock) == [timer]  # (once a silence: no new clock till its model speaks)
    gate.release()
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert lines(snap) == [said(who(snap))] and snap["questions"] == []
    assert not slow_timers(clock)
    nothing_left(runner)


def test_words_from_the_model_start_its_clock_again_and_nothing_is_said(
    make_client, wait_run, project_dir, gate
):
    client, _model = make_client([gate.step(text("done"), partial="Looking at it")])
    clock = client.app.state.runner.call_later = HeldClock()
    cid, run_id = begin(client, project_dir)
    gate.wait_partial()
    timers = [t for t in clock.set if t.delay == SLOW]
    assert [t.cancelled for t in timers] == [
        True,
        False,
    ]  # (set as it was asked, again at its words)
    gate.release()
    snap = wait_run(client, cid, run_id)
    assert snap["questions"] == [] and lines(snap) == [] and not slow_timers(clock)


def test_each_word_of_a_cli_session_starts_its_clock_again(settings_env, wait_run, project_dir):
    # (each word, not each half a minute as its row's time is put on record, `_touch`)
    client, cli = queued_app(settings_env, ["Looking", " still looking"])
    try:
        clock = client.app.state.runner.call_later = HeldClock()
        cid, run_id = begin(client, project_dir)
        at(cli, 0)
        (first,) = slow_timers(clock)
        cli.go[0].set()
        at(cli, 1)  # (its next word, a moment later)
        (second,) = slow_timers(clock)
        assert first.cancelled and second is not first
        cli.go[1].set()
        snap = wait_run(client, cid, run_id)
        assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
        assert snap["questions"] == [] and not slow_timers(clock)
    finally:
        for go in cli.go:
            go.set()
        client.__exit__(None, None, None)


def test_a_wait_that_is_not_its_models_holds_the_clock_and_says_nothing(
    make_client, wait_run, project_dir, gate
):
    client, _model = make_client([gate.step(text("done"))])
    runner = client.app.state.runner
    clock = runner.call_later = HeldClock()
    cid, run_id = begin(client, project_dir)
    gate.wait_partial()
    snap = now_snap(client, cid)
    lead, message = agent(snap, "Lead")["id"], snap["messages"][0]["id"]

    def users_card(session):  # (any card of the turn: the user is slow, not the model)
        session.add(
            Command(
                run_id=run_id,
                agent_id=lead,
                command="make",
                location="host",
                timeout_seconds=60,
                status="proposed",
            )
        )

    def call_at_work(session):  # (a call of it at work: KOLONİ's time - a sub-agent, a command)
        session.add(
            ToolCall(
                run_id=run_id,
                agent_id=lead,
                message_id=message,
                seq=1,
                provider_call_id="c1",
                name="read_file",
                arguments="{}",
                status="running",
            )
        )

    def in_line(session):  # (not at work itself: in line for a place)
        session.get_one(Agent, lead).status = "queued"

    def undone(session):
        session.query(Command).filter_by(run_id=run_id).update({"status": "rejected"})
        session.query(ToolCall).filter_by(run_id=run_id).update({"status": "succeeded"})
        session.get_one(Agent, lead).status = "running"

    for wait in (users_card, call_at_work, in_line):
        with runner._factory() as session:
            wait(session)
            session.commit()
        (timer,) = armed(clock)
        fire(client, timer)
        (again,) = slow_timers(clock)  # (set again, a whole limit; nothing said)
        assert timer.cancelled and again is not timer, wait.__name__
        assert lines(now_snap(client, cid)) == [], wait.__name__
        with runner._factory() as session:
            undone(session)
            session.commit()
    fire(client, armed(clock)[0])
    told(client, cid)
    gate.release()
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    # (and waits for nothing: neither the turn's note nor the next Lead is told it does)
    with runner._factory() as session:
        notes = session.scalars(select(BoardPost.content).where(BoardPost.run_id == run_id)).all()
    assert not [note for note in notes if "No answer from" in note], notes
    nothing_left(runner)


def test_stop_after_the_line_ends_the_turn_and_its_cli_as_stop_does(
    settings_env, wait_run, project_dir
):
    client, cli = queued_app(settings_env, ["Looking"])
    try:
        runner = client.app.state.runner
        clock = runner.call_later = HeldClock()
        cid, run_id = begin(client, project_dir)
        at(cli, 0)
        fire(client, armed(clock)[0])
        snap = told(client, cid)
        assert lines(snap) == [said(who(snap))]
        assert client.post(f"/api/runs/{run_id}/cancel", headers=OWN).status_code == 202
        snap = wait_run(client, cid, run_id)
        assert snap["runs"][0]["status"] == "cancelled" and cli.ended
        assert agent(snap, "Lead")["status"] == "cancelled"
        nothing_left(runner)
    finally:
        cli.go[0].set()
        client.__exit__(None, None, None)


def test_a_slow_card_stored_before_0_1_14_is_closed_by_the_restart_and_answers_nothing(
    make_client, wait_run, project_dir
):
    # (a card of the old shape - no `kind`, its two options - still pending as the app stopped)
    client, _model = make_client([text("done")])
    runner = client.app.state.runner
    cid, run_id = begin(client, project_dir)
    snap = wait_run(client, cid, run_id)
    with runner._factory() as session:
        session.add(
            Question(
                run_id=run_id,
                agent_id=agent(snap, "Lead")["id"],
                question=OLD_CARD,
                options=OLD_OPTIONS,
                leave=True,
                status="pending",
            )
        )
        session.commit()
    merge.recover_interrupted(runner._factory)
    snap = now_snap(client, cid)
    assert [(q["question"], q["status"]) for q in snap["questions"]] == [(OLD_CARD, "interrupted")]
    (card,) = snap["questions"]
    # Its answer now is refused like any card's that no longer waits: it stops nothing.
    assert client.post(
        f"/api/questions/{card['id']}/answer", json={"answer": OLD_OPTIONS[1]}, headers=OWN
    ).status_code in (404, 409)
    assert lines(now_snap(client, cid)) == []


# --- where it is not -----------------------------------------------------------------------------


def test_its_answer_to_a_message_and_its_speech_in_a_discussion_leave_its_clock_alone(
    make_client, wait_run, project_dir, gate
):
    # (they run on its own agent, beside its own work: their steps neither set nor stop its clock)
    client, _model = make_client([gate.step(text("done"))])
    runner = client.app.state.runner
    clock = runner.call_later = HeldClock()
    cid, run_id = begin(client, project_dir)
    gate.wait_partial()
    (timer,) = armed(clock)
    lead = runner._ctxs[agent(now_snap(client, cid), "Lead")["id"]]
    for beside in (replace(lead, answering=True), replace(lead, discussion="d")):
        on_loop(client, lambda beside=beside: runner._slow(beside, arm=True))
        on_loop(client, lambda beside=beside: runner._slow_off(beside))
    # (a step or call of theirs is on its row as one of its own: `_answering` says it is theirs)
    on_loop(client, lambda: answering(runner, cid, lead.agent_id))
    assert slow_timers(clock) == [timer]
    on_loop(client, lambda: runner._set_agent(cid, lead.agent_id, last_event_at=now()))
    (again,) = slow_timers(clock)  # (one of its own: its clock again)
    assert timer.cancelled and again is not timer
    gate.release()
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"


def answering(runner, cid, agent_id):
    """A step of the agent's answer to a message, or of its speech, put on its row."""
    runner._answering[agent_id] = "waiting"
    try:
        runner._set_agent(cid, agent_id, last_event_at=now())
    finally:
        del runner._answering[agent_id]


def test_a_sub_agent_has_no_slow_clock(make_client, wait_run, project_dir, gate):
    # (its provider's failure moves it on - `_moved_on`; its opener's clock is off while it waits)
    client, _model = make_client(
        {"Lead": [spawn("Coder", "write it"), text("done")], "Coder": [gate.step(text("written"))]}
    )
    clock = client.app.state.runner.call_later = HeldClock()
    cid, run_id = begin(client, project_dir, mode="full_auto")
    gate.wait_partial()
    assert not slow_timers(clock)
    gate.release()
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
