"""k-soru-2: the Orchestrator's own question while the user is away. Settings' `when_away` "lead"
(the default): unanswered in `away_minutes`, its ask_user returns to it - no side call, no other
model - and it decides what can be undone itself (`AWAY_LEFT`); its card closes as not answered
("went_on"), and KOLONİ's line says so. "waits": its card waits for the user as long as it takes.
A sub-agent's question it passed on to the user comes back the same way: it answers the agent
itself. The user's word that they are away is the Orchestrator's own reading (`USER_AWAY`)."""

import asyncio
from datetime import datetime, timedelta

from app.agent.context_mixin import USER_AWAY
from app.agent.lead_questions import LEAD_ANSWER
from app.agent.push_words import read
from app.agent.questions_mixin import (
    AWAY_DESIGN,
    AWAY_LEFT,
    RECORDED,
    RECORDED_IN_ANSWER,
    WENT_ON_LINE,
)
from app.teams.team import quoted
from tests.conftest import Gate
from tests.test_agent_writes import wait_status
from tests.test_background_spawn import bg
from tests.test_chat_flow import text
from tests.test_plain_chat_scenarios import plain
from tests.test_question_to_orchestrator import (
    ask,
    asked,
    lines,
    made,
    result_of,
    settled,
    snap_of,
    tell,
    until,
    when,
)
from tests.test_questions import OWN, answer
from tests.test_spawn import begin, call, role_id, step
from tests.turn_helpers import NOT_SLOW, HeldClock, fire, lead_timers

# (Settings' `away_minutes` here: not a new KOLONİ's 5 - a watched Orchestrator's slow-model clock
# has 5 too, `WATCHED_SLOW_MINUTES`; that one is left to the event loop, `NOT_SLOW`)
SEVEN = 7 * 60.0
LEFT = AWAY_LEFT.format(minutes="7 minutes", record=RECORDED)


def moment(at: str) -> datetime:
    """A time as the API gives it."""
    return datetime.fromisoformat(at)


def held_at(client, when_away="lead"):
    """Settings' away choice, its minutes 7, and the runner's clock held (`fire`)."""
    body = {"when_away": when_away, "away_minutes": 7}
    assert client.patch("/api/settings", json=body, headers=OWN).status_code == 200
    clock = client.app.state.runner.call_later = HeldClock(but=NOT_SLOW)
    return clock


def minutes_up(client, clock):
    """The Orchestrator's question's minutes go by, unanswered (its one timer of them fired)."""
    (timer,) = until(lambda: lead_timers(clock, SEVEN))
    fire(client, timer)


def test_unanswered_in_its_minutes_the_orchestrators_question_comes_back_to_it(
    make_client, wait_run, project_dir
):
    client, model = make_client(
        {"Lead": [ask(), text("Went with strict for now: it can be undone. Lenient waits.")]}
    )
    clock = held_at(client)
    cid, run_id = begin(client, project_dir, mode="full_auto")
    (question,) = wait_status(client, cid, "waiting_approval")["questions"]
    # (its card says when: 7 minutes from when it was asked, a slow machine's moment more)
    waits = moment(question["goes_on_at"]) - moment(question["created_at"])
    assert timedelta(minutes=7) <= waits < timedelta(minutes=8), question
    minutes_up(client, clock)
    snap = wait_run(client, cid, run_id)
    assert snap["questions"][0]["goes_on_at"] is None, snap["questions"]
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    # (its call returns to it: what it is told, never an answer of the user's)
    assert result_of(snap, "q1")["result"] == LEFT
    assert "record each such decision with note_decision" in LEFT
    (card,) = snap["questions"]
    assert (card["status"], card["answer"], card["lead_why"]) == ("went_on", None, None), card
    said = WENT_ON_LINE.format(minutes="7 minutes", question=quoted("Strict or lenient?"))
    assert said in lines(snap), lines(snap)
    # (closed: a late answer is no longer taken)
    assert answer(client, question["id"], "strict").status_code == 409
    assert len(model.calls_of["Lead"]) == 2
    # (no answer of the user's on record: nothing that reads their words - the push judge's
    # timeline - takes the question or what the Orchestrator was told)
    with client.app.state.session_factory() as session:
        said = read(session, cid, "")[0]
    assert not [one for one in said if "Strict or lenient?" in str(one)], said
    assert not [one for one in said if "has not answered" in str(one)], said


def test_no_answer_is_no_yes_to_a_design_that_waits_for_one(make_client, wait_run, project_dir):
    # Spec and plan, on in the menu or by the Orchestrator's own agree_first in this very answer;
    # the approved design's work goes by the words of any other question.
    card = step(call("agree_first", {"way": "plan", "plan": "1. A calm page"}, "a"))
    by_itself = step(call("agree_first", {"way": "spec"}, "s"))
    for first, settings in (([], {"plan_first": "spec"}), ([by_itself], {})):
        steps = [*first, ask(), card, text("It waits on its card."), ask(id="q2"), text("Done.")]
        client, _model = make_client({"Lead": steps})
        clock = held_at(client)
        cid, run_id = begin(client, project_dir, mode="full_auto", **settings)
        wait_status(client, cid, "waiting_approval")
        minutes_up(client, clock)
        snap = wait_run(client, cid, run_id)
        assert result_of(snap, "q1")["result"] == LEFT + AWAY_DESIGN
        (run,) = snap["runs"]
        assert run["plan"]["status"] == "proposed", run["plan"]

        done = client.post(f"/api/runs/{run_id}/plan/approve", json={}, headers=OWN)
        assert done.status_code == 200, done.text
        wait_status(client, cid, "waiting_approval")
        minutes_up(client, clock)
        snap = wait_run(client, cid, done.json()["run_id"])
        assert result_of(snap, "q2")["result"] == LEFT


def test_at_waits_the_orchestrators_question_waits_for_the_user(make_client, wait_run, project_dir):
    client, _model = make_client({"Lead": [ask(), text("Strict, as you said.")]})
    clock = held_at(client, "waits")
    cid, run_id = begin(client, project_dir, mode="full_auto")
    (question,) = wait_status(client, cid, "waiting_approval")["questions"]
    assert question["goes_on_at"] is None  # (it does not go on by itself: its card says nothing)
    client.portal.call(asyncio.sleep, 0)
    assert lead_timers(clock, SEVEN) == [], clock.set  # (no clock: it waits as long as it takes)
    assert answer(client, question["id"], "strict").status_code == 200
    snap = wait_run(client, cid, run_id)
    assert result_of(snap, "q1")["result"] == "The user answered: strict"
    assert snap["questions"][0]["status"] == "answered"


def test_a_coders_question_passed_on_to_the_user_comes_back_and_the_orchestrator_answers_it(
    make_client, project_dir
):
    # Coder asks -> the Orchestrator asks the user -> its minutes go by -> its call returns -> it
    # answers the Coder itself -> the Coder goes on. No card left open; the chat says what happened.
    holder: dict = {}
    client, _model = made(
        make_client,
        {
            "Lead": [
                step(bg("Coder", "review", "s1")),
                when(asked(holder), ask("How strict, for the Coder?", (), id="lq")),
                tell("Coder", "Strict - my own call: the user was away; it can be undone."),
                text("Coder goes on strictly; how strict waits for your word."),
                text("Coder is done."),
                text("Read its report."),
            ],
            "Coder": [ask(), text("Reviewed strictly.")],
        },
        holder,
    )
    clock = held_at(client)
    cid, _run_id = begin(client, project_dir, mode="full_auto")
    minutes_up(client, clock)
    # (the Coder may outlive the Orchestrator's answer: the chat once all of it is over)
    snap = settled(client, cid)
    said = LEAD_ANSWER.format(
        answer=quoted("Strict - my own call: the user was away; it can be undone.")
    )
    assert result_of(snap, "lq")["result"] == LEFT, snap["tool_calls"]
    assert result_of(snap, "q1")["result"] == said, snap["tool_calls"]
    assert [(q["question"], q["status"]) for q in snap["questions"]] == [
        ("How strict, for the Coder?", "went_on")
    ], snap["questions"]
    line = WENT_ON_LINE.format(minutes="7 minutes", question=quoted("How strict, for the Coder?"))
    assert line in lines(snap), lines(snap)
    coder = next(a for a in snap["agents"] if a["name"] == "Coder")
    assert coder["status"] == "completed" and "Reviewed strictly." in (coder["report"] or ""), coder


def test_a_to_do_tasks_orchestrator_waits_its_minutes_then_goes_on(make_client, project_dir):
    # (An answer the user's message did not start: its question waits the minutes - its turn's
    # clock of nothing moving holds while it waits for the user - then it goes on to its end.)
    from tests.test_backlog import setup, task_turn
    from tests.test_todo_chat import ended
    from tests.test_todo_turn_rules import chat_of

    client, _model = make_client(
        {"Lead": [ask("Which part first?", ("a", "b"), id="lq"), text("Did a first, my call.")]}
    )
    clock = held_at(client)
    pid, (one,) = setup(client, project_dir, "a")
    cid = chat_of(client, pid)
    task_turn(client, cid, one)
    minutes_up(client, clock)
    (run,) = ended(client, cid, 1)
    assert run["status"] == "completed", run["error"]
    assert result_of(snap_of(client, cid), "lq")["result"] == LEFT


def test_the_orchestrator_is_told_a_users_word_that_they_are_away_is_its_to_read(
    make_client, project_dir
):
    # (no detector, no setting: one sentence where it is told when to ask - the Orchestrator's only)
    client, model = made(
        make_client,
        {
            "Lead": [step(bg("Coder", "review", "s1")), text("Coder is at work."), text("done")],
            "Coder": [text("Reviewed.")],
        },
        {},
    )
    cid, _run_id = begin(client, project_dir, mode="full_auto")
    settled(client, cid)
    assert AWAY.format(record=RECORDED) in model.calls_of["Lead"][0][0]["content"]
    assert AWAY.split("{record}")[0] not in model.calls_of["Coder"][0][0]["content"]


AWAY = USER_AWAY


def told_away(model) -> str:
    """How the Orchestrator's first instructions tell it to record what it decides, its user away."""
    sent = model.calls_of["Lead"][0][0]["content"]
    for record in (RECORDED, RECORDED_IN_ANSWER):
        if AWAY.format(record=record) in sent:
            return record
    raise AssertionError(sent)


def test_where_note_decision_is_not_offered_or_shown_the_away_word_says_in_your_answer(
    make_client, wait_run, project_dir
):
    # A plan turn (no note_decision offered); an Orchestrator that opens no agents has it, and a
    # chat with no folder, as Work lists its rows too.
    client, model = make_client({"Lead": [text("my plan")]})
    cid, run_id = begin(client, project_dir, mode="full_auto", plan_first=True)
    assert wait_run(client, cid, run_id)["runs"][0]["plan_turn"]
    assert told_away(model) == RECORDED_IN_ANSWER

    client, model = make_client({"Lead": [text("done")]})
    tools = [t for t in client.get("/api/roles").json() if t["name"] == "Lead"][0]["tools"]
    lead = f"/api/roles/{role_id(client, 'Lead')}"
    left = [one for one in tools if one != "spawn_agent"]
    assert client.patch(lead, json={"tools": left}, headers=OWN).status_code == 200
    cid, run_id = begin(client, project_dir, mode="full_auto")
    wait_run(client, cid, run_id)
    assert told_away(model) == RECORDED

    assert client.patch(lead, json={"tools": tools}, headers=OWN).status_code == 200
    client, model = make_client({"Lead": [text("hello")]})
    cid = plain(client)
    run = client.post(f"/api/conversations/{cid}/messages", json={"content": "hi"}, headers=OWN)
    wait_run(client, cid, run.json()["run"]["id"])
    assert told_away(model) == RECORDED


def test_the_same_question_asked_again_after_it_went_on_is_answered_at_once_with_no_card(
    make_client, wait_run, project_dir
):
    client, _model = make_client(
        {"Lead": [ask(), ask(id="q2"), text("Strict for now: it can be undone.")]}
    )
    clock = held_at(client)
    cid, run_id = begin(client, project_dir, mode="full_auto")
    wait_status(client, cid, "waiting_approval")
    minutes_up(client, clock)
    snap = wait_run(client, cid, run_id)
    assert result_of(snap, "q2")["result"] == LEFT, snap["tool_calls"]
    assert [q["status"] for q in snap["questions"]] == ["went_on"], snap["questions"]
    assert [t.delay for t in clock.set].count(SEVEN) == 1, clock.set  # (one card, one clock)


def test_its_card_closes_as_the_minutes_end_though_every_place_is_taken(
    make_client, wait_run, project_dir
):
    # (One place: a Coder holds it as the minutes end - the card and the line say so then, and an
    # answer is refused; not a card with live buttons that 409s while the Orchestrator queues.)
    gate = Gate()
    client, _model = make_client(
        {
            "Lead": [step(bg("Coder", "review", "s1")), ask(), text("Strict, my call.")],
            "Coder": [gate.step(text("Reviewed."))],
        }
    )
    clock = held_at(client)
    cid, run_id = begin(client, project_dir, mode="full_auto", spawn_max_parallel=1)
    (question,) = wait_status(client, cid, "waiting_approval")["questions"]
    gate.wait_partial()  # (the Coder has the one place)
    minutes_up(client, clock)
    line = WENT_ON_LINE.format(minutes="7 minutes", question=quoted("Strict or lenient?"))
    snap = until(lambda: next((now for now in [snap_of(client, cid)] if line in lines(now)), None))
    lead = next(a for a in snap["agents"] if a["name"] == "Lead")
    assert snap["questions"][0]["status"] == "went_on", (snap["questions"], lead["status"])
    # (closed while the Orchestrator still stands in line for the place: its call not back yet)
    assert result_of(snap, "q1")["result"] is None, (result_of(snap, "q1"), lead["status"])
    assert snap["runs"][0]["status"] not in ("completed", "failed"), snap["runs"]
    assert answer(client, question["id"], "strict").status_code == 409
    gate.release()
    snap = wait_run(client, cid, run_id)
    assert result_of(snap, "q1")["result"] == LEFT, snap["tool_calls"]


def test_once_the_user_writes_into_the_answer_the_same_question_asks_them_again(
    make_client, wait_run, project_dir
):
    # (Went on, then "I'm back - ask me that again" sent into the same answer: the question is a
    # card again - not the away words kept for it, which no longer hold.)
    gate = Gate()
    client, _model = make_client(
        {
            "Lead": [
                ask(),
                gate.step(text("Strict for now.")),
                ask(id="q2"),
                text("Strict, as you chose."),
                text("more"),
            ]
        }
    )
    clock = held_at(client)
    cid, run_id = begin(client, project_dir, mode="full_auto")
    wait_status(client, cid, "waiting_approval")
    minutes_up(client, clock)
    gate.wait_partial()  # (it works on, its question gone on)
    sent = client.post(
        f"/api/conversations/{cid}/messages",
        json={"content": "I'm back - ask me that again", "now": True},
        headers=OWN,
    )
    assert sent.status_code in (200, 201), sent.text
    gate.release()
    card = until(
        lambda: [q for q in snap_of(client, cid)["questions"] if q["status"] == "pending"]
    )[0]
    assert answer(client, card["id"], "strict").status_code == 200
    snap = wait_run(client, cid, run_id)
    assert result_of(snap, "q2")["result"] == "The user answered: strict", snap["tool_calls"]
