"""What of the user's words the day's push question reads (k-push-son, the last security look):
ONE window over ONE timeline - the newest entries of all their words, merged by time, cut by count
and by characters - so nothing later than an ask it shows can be missing; and their words that a
turn has not read yet (a message queued "After this turn", Fix it's reply) in it too, as words
that can only take an ask back."""

from datetime import timedelta

import pytest
from sqlalchemy import select

from app import judge
from app.agent import push_words
from app.db.models import Agent, Message, Question, Run, now
from app.told.orchestrator import APPROVED
from tests.keyed import OWN
from tests.test_chat_flow import text
from tests.test_message_origin import chat_at, over

BRANCH = "feature/login"
STANDING = f"Push {BRANCH} whenever its tests pass."


def _sent(client, cid, words):
    body = {"content": words, "pasted": []}
    sent = client.post(f"/api/conversations/{cid}/messages", json=body, headers=OWN)
    assert sent.status_code == 201, sent.text
    run_id = sent.json()["run"]["id"]
    over(client, run_id)
    return run_id


def test_a_take_back_answered_on_a_card_never_falls_out_while_the_standing_word_stays(
    make_client, project_dir
):
    # (the review: answers were cut to the newest 6 alone - six more answers after "Stop pushing"
    # pushed it out while the standing word stayed quotable)
    client, _model = make_client([text("ok")])
    cid = chat_at(client, project_dir)
    run_id = _sent(client, cid, STANDING)
    with client.app.state.session_factory() as session:
        agent = session.scalar(select(Agent.id).where(Agent.run_id == run_id))
        at = now()
        answers = ["Stop pushing for now - no more pushes.", *(f"Option {n}" for n in range(6))]
        for n, answer in enumerate(answers):
            session.add(
                Question(
                    run_id=run_id,
                    agent_id=agent,
                    question="?",
                    options=[],
                    status="answered",
                    answer=answer,
                    answered_at=at + timedelta(seconds=n + 1),
                )
            )
        session.commit()
        said = push_words.read(session, cid, "")[0]
    # (one window: the newest `MOST_MESSAGES` of all their words - the standing word is older. An
    # answer to the Orchestrator's own question is one of them, its question shown beside it -
    # k-push-2 G103 - and counted nothing: six answers, six questions)
    answers = [one for one in said if not one.asked]
    assert len(answers) == judge.MOST_MESSAGES and all(one.answer for one in answers), said
    assert [one.text for one in said if one.asked] == ["?"] * judge.MOST_MESSAGES, said
    assert "Stop pushing" not in " ".join(one.text for one in said)


def test_answered_questions_never_push_a_typed_take_back_or_the_standing_word_out(
    make_client, project_dir
):
    # (k-push-2 G103: each answered question of the Orchestrator's adds its question's lines - a
    # model's words, counted nothing: four long ones after "Stop pushing" leave it and the
    # standing word in, where counted they would cut the window by characters)
    client, _model = make_client([text("ok"), text("ok")])
    cid = chat_at(client, project_dir)
    _sent(client, cid, STANDING)
    stop = "Stop pushing for now."
    run_id = _sent(client, cid, stop)
    long = "\n".join(["Which of these? " + "q" * 300] * 20)
    with client.app.state.session_factory() as session:
        agent = session.scalar(select(Agent.id).where(Agent.run_id == run_id))
        at = now()
        for n in range(4):
            session.add(
                Question(
                    run_id=run_id,
                    agent_id=agent,
                    question=long,
                    options=[],
                    status="answered",
                    answer=f"Option {n}",
                    answered_at=at + timedelta(seconds=n + 1),
                )
            )
        session.commit()
        said = push_words.read(session, cid, "")[0]
    typed = [one.text for one in said if one.asks and not one.answer]
    assert typed == [STANDING, stop], said
    assert [one.text for one in said if one.answer] == [f"Option {n}" for n in range(4)], said


def test_the_window_is_cut_by_characters_too_and_an_ask_older_than_it_is_gone(
    make_client, project_dir
):
    client, _model = make_client([text("ok"), text("ok")])
    cid = chat_at(client, project_dir)
    _sent(client, cid, "Push it.")
    second = _sent(client, cid, "Fix the footer. " + "x" * (judge.MOST_CHARS - 20))
    with client.app.state.session_factory() as session:
        said = push_words.read(session, cid, "")[0]
        assert [one.asks for one in said] == [True] and "Push it." not in said[0].text
        (now,) = push_words.read(session, cid, second)[0]
        assert now.when == "now" and "Push it." not in now.text, now


def test_a_word_queued_after_this_turn_can_take_back(make_client, project_dir):
    # (the review: "Wait - do not push yet." sent After this turn never reached the question)
    client, _model = make_client([text("ok")])
    cid = chat_at(client, project_dir)
    run_id = _sent(client, cid, "Fix the footer. Push it.")
    with client.app.state.session_factory() as session:
        turn = session.get_one(Run, run_id)
        turn.status = "running"  # (the turn at work again, as while its push is decided)
        queued = Run(conversation_id=cid, topic_id=turn.topic_id, by_user=True, status="queued")
        session.add(queued)
        session.flush()
        wait = "Wait - do not push yet."
        session.add(
            Message(
                conversation_id=cid,
                run_id=queued.id,
                role="user",
                content=wait,
                typed=wait,
                pasted=[],
                created_at=now(),
            )
        )
        session.commit()
        said = push_words.read(session, cid, "")[0]
        assert [(one.asks, one.text) for one in said][-1] == (False, wait), said
        assert [one.text for one in push_words.read(session, cid, run_id)[0] if one.asks] == [
            "Fix the footer. Push it."
        ]


def test_fix_it_s_reply_by_its_own_route_can_take_back(make_client, project_dir):
    # (`app/api/runs.py` held fix: a turn KOLONİ starts with the user's reply in it - not theirs to
    # quote, theirs to take back with)
    client, _model = make_client([text("ok")])
    cid = chat_at(client, project_dir)
    run_id = _sent(client, cid, "Fix the footer. Push it.")
    with client.app.state.session_factory() as session:
        turn = session.get_one(Run, run_id)
        fix = Run(conversation_id=cid, topic_id=turn.topic_id, status="completed")
        session.add(fix)
        session.flush()
        session.add(
            Message(
                conversation_id=cid,
                run_id=fix.id,
                role="user",
                content="The tests failed. Your answer: do not push it",
                typed="do not push it",
                created_at=now(),
            )
        )
        session.commit()
        said = push_words.read(session, cid, "")[0]
    assert [(one.asks, one.text) for one in said][-1] == (False, "do not push it"), said


# k-plan-al's corner: an approved plan's work row carries the request the plan answers, written as
# the plan is approved (`runs.start_work`) - after what the user answered the planner meanwhile.
REQUEST = "Fix the footer and push it."
NO = "No, don't push it yet."


def _planned(make_client, project_dir):
    """A plan's request, the planner's question answered "no", then its work on the user's click."""
    client, _model = make_client([text("ok")])
    cid = chat_at(client, project_dir)
    plan = _sent(client, cid, REQUEST)
    with client.app.state.session_factory() as session:
        agent = session.scalar(select(Agent.id).where(Agent.run_id == plan))
        at = now()
        session.add(
            Question(
                run_id=plan,
                agent_id=agent,
                question="Push it too?",
                options=[],
                status="answered",
                answer=NO,
                answered_at=at + timedelta(seconds=1),
            )
        )
        work = Run(conversation_id=cid, users_click=True, status="running")
        session.add(work)
        session.flush()
        session.add(
            Message(
                conversation_id=cid,
                run_id=work.id,
                role="user",
                content=APPROVED + "1. Fix the footer.",
                typed=REQUEST,
                pasted=[],
                created_at=at + timedelta(seconds=2),
            )
        )
        session.commit()
    return client, cid, work.id


def test_a_no_to_the_planners_question_before_approval_still_holds(make_client, project_dir):
    client, cid, work = _planned(make_client, project_dir)
    with client.app.state.session_factory() as session:
        said, _short = push_words.read(session, cid, work)
    # (the request where it was typed, the "no" after it: never asked again by the approval. The
    # planner is the Orchestrator of the plan's turn: the "no" is the user's own word beside its
    # question - k-push-2 G103 - of the same request's work, as the request is: being answered)
    assert [(one.text, one.when) for one in said] == [
        (REQUEST, "now"),
        ("Push it too?", ""),
        (NO, "now"),
    ], said
    assert [one.answer for one in said] == [False, False, True] and said[1].asked, said


def test_the_plans_request_is_read_once(make_client, project_dir):
    client, cid, work = _planned(make_client, project_dir)
    with client.app.state.session_factory() as session:
        said, _short = push_words.read(session, cid, work)
    # (the request once - neither the plan's message beside the work's, nor inside the question)
    assert [(one.text, one.when) for one in said if one.asks and not one.answer] == [
        (REQUEST, "now")
    ], said
    assert [one.text for one in said].count(REQUEST) == 1, said
    assert not any(REQUEST in one.text for one in said if one.asked or one.answer), said


@pytest.mark.parametrize("before", [NO, "Push it now."])
def test_a_word_typed_into_the_plans_work_stays_where_it_was_typed(
    make_client, project_dir, before
):
    """K127: only the work's first message is the request the plan answers. A word sent into it that
    says what an older message of theirs said is no copy of that one: "don't" after the request."""
    client, _model = make_client([text("ok")] * 2)
    cid = chat_at(client, project_dir)
    _sent(client, cid, before)
    _sent(client, cid, REQUEST)
    with client.app.state.session_factory() as session:
        work = Run(conversation_id=cid, users_click=True, status="running")
        session.add(work)
        session.flush()
        for content, typed in ((APPROVED + "1. Fix the footer.", REQUEST), (before, before)):
            session.add(
                Message(
                    conversation_id=cid,
                    run_id=work.id,
                    role="user",
                    content=content,
                    typed=typed,
                    pasted=[],
                    created_at=now(),
                )
            )
            session.flush()
        session.commit()
        said, _short = push_words.read(session, cid, work.id)
        assert push_words.wrote(session, cid, before)
        assert not push_words.wrote(session, cid, "1. Fix the footer.")
    assert [(one.text, one.when, one.asks) for one in said] == [
        (before, "earlier", True),
        (REQUEST, "now", True),
        (before, "now", True),
    ], said
