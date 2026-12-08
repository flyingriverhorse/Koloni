"""The Candidates a message asks for stay inside what a plain turn of the chat may do: the role the
Orchestrator gives with `ways` is held to the chat's teams; the user's number to Settings as they
stand when the step opens; another turn of the chat never runs them; the end check follows the
chat's own switch; and no other maker of a turn carries the wish."""

from sqlalchemy import select

from app.api.conversations import requeued
from app.checked.proof import after_change_of
from app.db.models import Conversation, Message, Run, Team
from app.shapes.schemas_at_work import CandidatesWish
from app.teams import candidates_chat
from tests.conftest import Gate
from tests.test_candidates_chat import (
    OWN,
    chat,
    coders,
    held,
    sent,
    spawns,
    turn,
    ways,
)
from tests.test_chat_flow import text
from tests.test_chat_teams_scenarios import teams_of
from tests.test_claim_scenarios import write
from tests.test_spawn import call, step

WISH = {"kind": "candidates", "most": 2}


def writers(role, *sizes):
    """`role`, `role` 2, ... each writes a.py of `sizes[i]` characters."""
    names = [role, *(f"{role} {n}" for n in range(2, len(sizes) + 1))]
    return {
        name: [step(write("a.py", "x" * size, id=f"d{i}")), text("written")]
        for i, (name, size) in enumerate(zip(names, sizes, strict=True))
    }


def docs_only(client, project_dir, **more):
    """A Manual chat whose only team is the ready Docs team."""
    docs = teams_of(client)["Docs"]["id"]
    return chat(client, project_dir, teams_mode="manual", teams=[{"team_id": docs}], **more)


def opened(snap, run_id):
    return sorted(a["name"] for a in snap["agents"] if a["run_id"] == run_id and a["depth"])


# --- the role is held to the chat's teams ----------------------------------------------------


def test_the_role_given_with_ways_is_held_to_the_chats_teams(make_client, wait_run, project_dir):
    client, _model = make_client(
        {
            "Lead": [
                step(ways(2, role="Coder", id="coder")),
                step(ways(2, role="Docs writer", id="docs")),
                text("done"),
            ],
            **writers("Docs writer", 5, 30),
        }
    )
    cid = docs_only(client, project_dir)
    run_id = sent(client, cid, wish=WISH)
    snap = wait_run(client, cid, run_id, timeout=90)
    said = {t["provider_call_id"]: t for t in spawns(snap)}
    assert said["coder"]["status"] == "failed"
    assert said["coder"]["result"].startswith("error: these candidates cannot run: the Coder role")
    assert "in none of this chat's teams (Docs)" in said["coder"]["result"]
    # Refused before anything was kept: the wish is not used up, the right role opens two.
    assert opened(snap, run_id) == ["Docs writer", "Docs writer 2"]
    assert held(client, run_id)["graph"]["steps"][0]["who"]["candidates"] == "Docs writer"


def test_a_role_made_in_the_turn_is_held_to_the_chats_teams_as_in_a_plain_turn(
    make_client, wait_run, project_dir
):
    client, _model = make_client(
        {
            "Lead": [
                step(
                    call(
                        "create_role",
                        {"name": "Free hand", "tools": ["read_file", "write_file"]},
                        "made",
                    )
                ),
                step(ways(2, role="Free hand", id="free")),
                text("done"),
                text("done"),
                text("done"),
            ]
        }
    )
    cid = docs_only(client, project_dir)
    run_id = sent(client, cid, wish=WISH)
    snap = wait_run(client, cid, run_id, timeout=60)
    made = next(t for t in snap["tool_calls"] if t["name"] == "create_role")
    assert made["status"] == "succeeded", made
    free = next(t for t in spawns(snap) if t["provider_call_id"] == "free")
    assert "the Free hand role is in none of this chat's teams (Docs)" in free["result"], free
    assert opened(snap, run_id) == [] and not held(client, run_id).get("graph")


def test_a_role_only_in_a_team_the_orchestrator_may_not_pick_is_refused(
    make_client, wait_run, project_dir
):
    client, _model = make_client(
        {"Lead": [step(ways(2, role="Docs writer", id="docs")), *[text("done")] * 3]}
    )
    with client.app.state.runner._factory() as session:
        session.scalars(select(Team).where(Team.name == "Docs")).one().lead_may_pick = False
        session.commit()
    cid = chat(client, project_dir, teams_mode="lead")
    run_id = sent(client, cid, wish=WISH)
    snap = wait_run(client, cid, run_id, timeout=60)
    (docs,) = spawns(snap)
    assert "the Docs writer role is only in teams the Orchestrator may not pick" in docs["result"]
    assert opened(snap, run_id) == []


# --- another turn never runs them ------------------------------------------------------------


def test_a_plain_turn_beside_another_turns_wish_opens_only_what_it_asks(
    make_client, wait_run, project_dir
):
    gate = Gate()
    client, _model = make_client(
        {
            "Lead": [
                gate.step(step(call("spawn_agent", {"role": "Coder", "task": "one"}, "one"))),
                text("plain done"),
                *[text("more")] * 4,
            ],
            **coders(5),
        }
    )
    cid = chat(client, project_dir)
    plain = sent(client, cid, "one coder")
    gate.wait_partial()
    queued = sent(client, cid, wish={"kind": "candidates", "most": 3})
    runner = client.app.state.runner
    with runner._factory() as session:
        graph = candidates_chat.graph_of("Coder", 3, "candidates", 4)
        candidates_chat.keep_graph(session, queued, graph, "elsewhere")
        session.commit()
    runner._wish_turns[cid] = queued  # (as if the chat's other turn had begun meanwhile)
    gate.release()
    snap = wait_run(client, cid, plain, timeout=60)
    assert opened(snap, plain) == ["Coder"]
    assert turn(snap, plain)["teams"] is None
    wait_run(client, cid, queued, timeout=60)


# --- the end check ---------------------------------------------------------------------------


def test_a_wish_turn_follows_the_chats_own_after_a_change(make_client, project_dir):
    client, _model = make_client({})
    wish = Run(teams=[candidates_chat.entry("w", CandidatesWish(kind="candidates"))])
    recipe = Run(teams=[{"team_id": "t" * 32, "state": {"run_id": "r", "status": "running"}}])
    cid = chat(client, project_dir)
    for settings, switch, plain_turn, recipe_turn in (
        ("nothing", "on", "check", "nothing"),
        ("check", "off", "off", "check"),
    ):
        assert (
            client.patch("/api/settings", json={"after_change": settings}, headers=OWN).status_code
            == 200
        )
        patched = client.patch(
            f"/api/conversations/{cid}", json={"after_change": switch}, headers=OWN
        )
        assert patched.status_code == 200, patched.text
        with client.app.state.runner._factory() as session:
            conversation = session.get_one(Conversation, cid)
            assert after_change_of(session, conversation, wish) == plain_turn
            assert after_change_of(session, conversation, None) == plain_turn
            assert after_change_of(session, conversation, recipe) == recipe_turn


# --- the number against Settings at the call -------------------------------------------------


def test_the_users_number_is_held_to_settings_as_they_stand_when_the_step_opens(
    make_client, wait_run, project_dir
):
    gate = Gate()
    client, _model = make_client(
        {
            "Lead": [gate.step(text("first")), step(ways(5)), text("done")],
            **coders(5, 30, 12, 7, 9),
        }
    )
    assert (
        client.patch("/api/settings", json={"candidates_most": 5}, headers=OWN).status_code == 200
    )
    cid = chat(client, project_dir)
    first = sent(client, cid, "first")
    gate.wait_partial()
    run_id = sent(client, cid, wish={"kind": "candidates", "most": 5})  # (taken: Settings say 5)
    assert (
        client.patch("/api/settings", json={"candidates_most": 2}, headers=OWN).status_code == 200
    )
    gate.release()
    wait_run(client, cid, first)
    snap = wait_run(client, cid, run_id, timeout=90)
    assert opened(snap, run_id) == ["Coder", "Coder 2"]
    (call_,) = [t for t in spawns(snap) if t["provider_call_id"] == "c1"]
    assert candidates_chat.SETTINGS_NOW.format(n=2) in call_["result"], call_["result"]
    assert "Settings › Limits and money allows 2 now: 2 are opened." in call_["result"]


# --- what nothing else may do ------------------------------------------------------------------


def test_a_sub_agent_before_the_step_is_opened_cannot_open_it(make_client, wait_run, project_dir):
    client, _model = make_client(
        {
            # (the Orchestrator looks first, with a plain helper - who asks for candidates itself)
            "Lead": [
                step(call("spawn_agent", {"role": "Coder", "task": "look first"}, "look")),
                *[text("done")] * 3,
            ],
            "Coder": [step(ways(2, task="more", id="sub")), text("looked")],
        }
    )
    cid = chat(client, project_dir)
    run_id = sent(client, cid, wish=WISH)
    snap = wait_run(client, cid, run_id, timeout=60)
    sub = next(t for t in spawns(snap) if t["provider_call_id"] == "sub")
    assert sub["result"] == f"error: {candidates_chat.WAYS_NOT_HERE}"
    assert opened(snap, run_id) == ["Coder"]
    assert not held(client, run_id).get("graph")


def test_no_other_maker_of_a_turn_carries_the_wish(make_client, wait_run, project_dir):
    """Only a message from the app's own page carries it (`post_message`). Words sent now into a
    wish turn and requeued (`requeued`) go into turns of their own with no entry; the next
    message, sent with no wish, has none either."""
    client, _model = make_client({"Lead": [text("done")] * 4})
    cid = chat(client, project_dir)
    run_id = sent(client, cid, wish=WISH)
    wait_run(client, cid, run_id)
    with client.app.state.runner._factory() as session:
        wish_turn = session.get_one(Run, run_id)
        word = Message(conversation_id=cid, run_id=run_id, role="user", content="/candidates 2 x")
        session.add(word)
        session.flush()
        (again,) = requeued(session, wish_turn, [word], [None])
        assert again.teams is None and candidates_chat.wish_of(again) is None
        session.rollback()
    later = sent(client, cid, "/candidates 2 again")
    wait_run(client, cid, later)
    assert held(client, later) is None
