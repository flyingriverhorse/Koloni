"""Slice 60b's review round: what a card of the Board says of a conversation's last turn."""

from tests.conftest import Gate
from tests.test_board_scenarios import ORIGIN, board, go, on_board, project, talk
from tests.test_chat_flow import text
from tests.test_claim_scenarios import write
from tests.test_parallel import until
from tests.test_spawn import call, spawn, step


def test_a_turn_of_two_agents_counts_both_and_all_their_tokens(make_client, wait_run, project_dir):
    client, _model = make_client(
        {
            "Lead": [
                spawn("Reviewer", "Review hello.py"),
                text("The reviewer is happy.", i=100, o=11),
            ],
            "Reviewer": [text("No problems found.", i=40, o=7)],
        }
    )
    client.headers["Origin"] = ORIGIN
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = talk(client, pid)
    snap = wait_run(client, cid, go(client, cid))
    turn = on_board(board(client, pid), cid)["turn"]
    assert turn["agents"] == 2
    # as the chat's turn summary adds it up: the Lead's last prompt and all it wrote, and the Reviewer's
    assert turn["tokens"] == 100 + (2 + 11) + 40 + 7
    lead = next(a for a in snap["agents"] if a["depth"] == 0)
    assert (
        (turn["provider_name"], turn["model_id"])
        == (lead["provider_name"], lead["model_id"])
        == ("Local", "fake-model")
    )
    assert turn["plan_waits"] is False


def test_a_message_taken_back_before_its_turn_started_is_not_the_last_turn(
    make_client, wait_run, project_dir
):
    first = Gate()
    client, _model, pid = project(make_client, project_dir, [first.step(text("A done"))])
    cid = talk(client, pid)
    ran = go(client, cid)
    first.wait_partial()
    queued = go(client, cid)
    assert client.post(f"/api/runs/{queued}/cancel").status_code == 202
    assert on_board(board(client, pid), cid)["turn"]["id"] == ran
    first.release()
    wait_run(client, cid, ran)
    assert on_board(board(client, pid), cid)["turn"]["id"] == ran


def test_a_plan_that_waits_for_a_yes_is_said_so_until_it_is_answered(
    make_client, wait_run, project_dir
):
    client, _model, pid = project(make_client, project_dir, [text("PLAN: 1. Read hello.py.")])
    client.headers["Origin"] = ORIGIN
    cid = talk(client, pid, plan_first=True)
    run_id = go(client, cid)
    wait_run(client, cid, run_id)
    assert on_board(board(client, pid), cid)["turn"]["plan_waits"] is True
    assert client.post(f"/api/runs/{run_id}/plan/reject", json={}).status_code == 200
    assert on_board(board(client, pid), cid)["turn"]["plan_waits"] is False


def test_a_card_says_a_change_to_approve_apart_from_a_question(make_client, wait_run, project_dir):
    """K-board-ayrim: what an agent asks is counted by kind, from what it put before the user."""
    client, _model, pid = project(
        make_client,
        project_dir,
        [
            step(call("ask_user", {"question": "Which one?"}, "q1")),
            step(write(".github/AGENTS.md", "A")),  # (a standing file: a card at Full auto)
            text("done"),
        ],
    )
    cid = talk(client, pid, permission_mode="full_auto", lead_hands_code=False)
    run_id = go(client, cid)
    snap = until(client, cid, lambda s: [q["status"] for q in s["questions"]] == ["pending"])
    (lead,) = on_board(board(client, pid), cid)["agents"]
    assert (
        lead["status"],
        lead["questions"],
        lead["own_questions"],
        lead["changes_to_approve"],
    ) == ("waiting_approval", 1, 1, 0)
    answered = client.post(
        f"/api/questions/{snap['questions'][0]['id']}/answer", json={"answer": "yes"}
    )
    assert answered.status_code == 200
    snap = until(client, cid, lambda s: [c["status"] for c in s["file_changes"]] == ["proposed"])
    (lead,) = on_board(board(client, pid), cid)["agents"]
    assert (lead["status"], lead["questions"], lead["changes_to_approve"]) == (
        "waiting_approval",
        0,
        1,
    )
    assert (
        client.post(f"/api/file-changes/{snap['file_changes'][0]['id']}/approve").status_code == 200
    )
    wait_run(client, cid, run_id)
    assert on_board(board(client, pid), cid)["agents"] == []


def test_koloni_s_own_card_for_an_agent_waits_but_is_not_the_agent_asking(
    make_client, wait_run, project_dir
):
    """Review of B-204: KOLONİ's card about an agent (`leave`) is counted as what waits, apart from
    the agent's own questions - its note on the bell keeps "waits for you", only an agent's own
    question "asks you" (frontend/src/shell/NotificationBell.tsx). (The card is put on record here as
    KOLONİ puts one - its step limit's card did it until 0.2.0.)"""
    from app.db.models import Agent, Question

    gate = Gate()
    client, _model = make_client(
        {
            "Lead": [spawn("Researcher", "Look around"), text("done")],
            "Researcher": [gate.step(text("found"))],
        }
    )
    client.headers["Origin"] = ORIGIN
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = talk(client, pid, permission_mode="full_auto")
    run_id = go(client, cid)
    gate.wait_partial()
    with client.app.state.session_factory() as session:
        researcher = session.query(Agent).filter_by(run_id=run_id, name="Researcher").one()
        card = Question(
            run_id=run_id, agent_id=researcher.id, question="Go on?", options=["Yes"], leave=True
        )
        session.add(card)
        session.commit()
        card_id, researcher_id = card.id, researcher.id
    runner = client.app.state.runner
    runner._asks[researcher_id] = 1  # (held as asking, as `_ask_user` holds it)

    def asking():
        return [
            a
            for a in on_board(board(client, pid), cid)["agents"]
            if a["status"] == "waiting_approval"
        ]

    assert [(a["name"], a["questions"], a["own_questions"]) for a in asking()] == [
        ("Researcher", 1, 0)
    ], asking()
    with client.app.state.session_factory() as session:
        session.get_one(Question, card_id).status = "answered"
        session.commit()
    runner._asks.pop(researcher_id)
    gate.release()
    wait_run(client, cid, run_id)
