"""K-fikir-okunmamis: while a message of the user's waits behind the running turn, an agent's
ask_user opens no new question card - it is handed the message instead, once."""

from app.agent import USER_WROTE
from tests.test_agent_writes import wait_status
from tests.test_chat_flow import start_in_mode, text
from tests.test_parallel import until
from tests.test_send_now import now
from tests.test_send_now_cli import started
from tests.test_session_agent import session_app  # noqa: F401  (a fixture)
from tests.test_spawn import call, step

ASK = step(call("ask_user", {"question": "Which colour?", "options": ["Red", "Blue"]}, "q1"))


def test_a_queued_message_is_handed_to_the_agent_in_place_of_its_question(
    make_client, wait_run, project_dir, gate
):
    client, _ = make_client([gate.step(ASK), text("blue it is"), text("done again")])
    cid, run_id = start_in_mode(client, project_dir, "full_auto")
    gate.wait_partial()
    queued = client.post(f"/api/conversations/{cid}/messages", json={"content": "make it blue"})
    assert queued.json()["run"]["status"] == "queued"
    gate.release()
    snap = wait_run(client, cid, run_id)
    assert snap["questions"] == []
    ((status, result),) = [(t["status"], t["result"]) for t in snap["tool_calls"]]
    assert status == "denied"
    assert result == USER_WROTE.format(words='"make it blue"')
    # Its own turn still comes after.
    assert wait_run(client, cid, queued.json()["run"]["id"])["runs"][-1]["status"] == "completed"


def test_an_answer_sent_into_the_turn_is_read_and_its_question_not_asked_again_on_a_card(
    make_client, wait_run, project_dir, gate
):
    # The question was written, the user answered in the chat as the next step was under way.
    client, model = make_client([gate.step(ASK), text("blue it is")])
    cid, run_id = start_in_mode(client, project_dir, "full_auto")
    gate.wait_partial()
    assert now(client, cid, "make it blue").json()["run"]["id"] == run_id
    gate.release()
    snap = wait_run(client, cid, run_id)
    assert snap["questions"] == [] and len(snap["runs"]) == 1
    ((status, result),) = [(t["status"], t["result"]) for t in snap["tool_calls"]]
    assert (status, result) == ("denied", USER_WROTE.format(words='"make it blue"'))
    assert "make it blue" in [m["content"] for m in model.calls[1] if m["role"] == "user"]


def test_so_in_a_session_whose_question_stands_in_the_chat_while_it_works(
    session_app,  # noqa: F811
    wait_run,
    project_dir,
    tmp_path,
):
    go = tmp_path / "go"
    asks = {"question": "Which colour?", "options": ["Red", "Blue"]}
    client, provider, _ = session_app(
        [
            {"say": "Which colour? I go on with the rest."},
            {"wait_for": str(go)},
            {"call": "ask_user", "args": asks},
            {"say": "blue it is"},
        ]
    )
    cid, run_id = started(client, project_dir, provider)
    until(client, cid, lambda s: any("Which colour?" in m["content"] for m in s["messages"]))
    assert now(client, cid, "make it blue").json()["run"]["id"] == run_id
    go.touch()
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert snap["questions"] == []
    ((status, result),) = [(t["status"], t["result"]) for t in snap["tool_calls"]]
    assert (status, result) == ("denied", USER_WROTE.format(words='"make it blue"'))


def test_with_no_message_waiting_the_question_is_a_card_as_before(
    make_client, wait_run, project_dir
):
    client, _ = make_client([ASK, text("done")])
    cid, run_id = start_in_mode(client, project_dir, "full_auto")
    (question,) = wait_status(client, cid, "waiting_approval")["questions"]
    assert question["question"] == "Which colour?"
    client.post(
        f"/api/questions/{question['id']}/answer",
        json={"answer": "Red"},
        headers={"Origin": "http://127.0.0.1:8790"},
    )
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"


# --- ask_user may offer a Take in card's own words: the card is shown anyway -------------------

TAKE_IN = step(
    call(
        "ask_user",
        {
            "question": "Take the Coder's work in? And HEAD?",
            "options": [
                "Take in, HEAD stays as it is",
                "Take in, and make HEAD match GET",
                "Discard the copy",
            ],
        },
        "q1",
    )
)


def test_while_a_kept_copy_waits_take_in_words_are_asked_too(
    make_client, wait_run, project_dir, gate
):
    # (B-359 refused it by the options' words; the model asks what it likes, the card stays.)
    from app.db.models import Agent, Merge

    client, _ = make_client([gate.step(TAKE_IN), text("done")])
    cid, run_id = start_in_mode(client, project_dir, "full_auto")
    gate.wait_partial()
    with client.app.state.session_factory() as session:
        lead = session.query(Agent).filter_by(run_id=run_id).one()
        session.add(
            Merge(
                run_id=run_id,
                agent_id=lead.id,
                status="interrupted",
                files=[],
                kept_in=str(project_dir / "kept"),
            )
        )
        session.commit()
    gate.release()
    (question,) = wait_status(client, cid, "waiting_approval")["questions"]
    assert question["question"] == "Take the Coder's work in? And HEAD?"
    client.post(
        f"/api/questions/{question['id']}/answer",
        json={"answer": "Discard the copy"},
        headers={"Origin": "http://127.0.0.1:8790"},
    )
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed"
    assert [m["status"] for m in snap["merges"]] == ["kept"]  # (its card still there)


def test_with_no_card_waiting_take_in_words_are_a_question_as_any(
    make_client, wait_run, project_dir
):
    client, _ = make_client([TAKE_IN, text("done")])
    cid, run_id = start_in_mode(client, project_dir, "full_auto")
    (question,) = wait_status(client, cid, "waiting_approval")["questions"]
    client.post(
        f"/api/questions/{question['id']}/answer",
        json={"answer": "Discard the copy"},
        headers={"Origin": "http://127.0.0.1:8790"},
    )
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
