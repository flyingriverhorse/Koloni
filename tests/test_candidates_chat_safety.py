"""The Candidates a message asks for with Plan first on (`candidates_plans`; a chat's other wishes open
ordinary agents: `tests/test_chat_candidates.py`) stay inside the chat's door: the role the Orchestrator gives
with `ways` is held to the chat's teams (where no lead runs one of them, they sit out that one turn;
where one does, `test_candidates_led_scenarios`); the
user's number to Settings as they stand when the step opens; another turn of the chat never runs
them; the end check follows the chat's own switch; and no other maker of a turn carries the wish."""

import pytest
from sqlalchemy import select

from app.api.conversations import requeued
from app.checked.proof import after_change_of
from app.db.models import Conversation, Message, Role, Run, Team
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
    ways,
)
from tests.test_candidates_led_scenarios import holds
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


def test_a_role_only_in_a_team_the_orchestrator_may_not_pick_is_refused(
    make_client, wait_run, project_dir
):
    client, _model = make_client(
        {"Lead": [step(ways(2, role="Docs writer", id="docs")), *[text("done")] * 3]}
    )
    with client.app.state.runner._factory() as session:
        session.scalars(select(Team).where(Team.name == "Docs")).one().lead_may_pick = False
        session.commit()
    cid = chat(client, project_dir, plan_first=True, teams_mode="lead")
    run_id = sent(client, cid, wish=WISH)
    snap = wait_run(client, cid, run_id, timeout=60)
    (docs,) = spawns(snap)
    assert "the Docs writer role is only in teams the Orchestrator may not pick" in docs["result"]
    assert opened(snap, run_id) == []


# (Each a role the chat's teams do not hold, opened in a plain turn by the door's exemptions or the
# message's words: Planner and Lead always may, a built-in beside the Orchestrator's picks, the
# user's role named in the message.)
OUTSIDE = ["Planner", "Lead", "Coder", "Free hand", "parser"]


# --- another turn never runs them ------------------------------------------------------------


# --- the end check ---------------------------------------------------------------------------


def test_a_wish_turn_follows_the_chats_own_after_a_change(make_client, project_dir):
    client, _model = make_client({})
    wish = Run(teams=[candidates_chat.entry("w", CandidatesWish(kind="candidates"))])
    recipe = Run(teams=[{"team_id": "t" * 32, "state": {"run_id": "r", "status": "running"}}])
    cid = chat(client, project_dir, plan_first=True)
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
    cid = chat(client, project_dir, plan_first=True)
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
    cid = chat(client, project_dir, plan_first=True)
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


# --- Ask for changes at the Ready card ----------------------------------------------------------


# --- a chat whose teams are run by their leads --------------------------------------------------


def led_chat(client, project_dir, lead_on=True):
    """A Manual chat of Web app and Docs, no recipe: with their leads on, the leads run them."""
    ids = teams_of(client)
    with client.app.state.runner._factory() as session:
        for name in ("Web app", "Docs"):
            session.get_one(Team, ids[name]["id"]).lead_on = lead_on
        session.commit()
    rows = [{"team_id": ids[name]["id"], "no_recipe": True} for name in ("Web app", "Docs")]
    return chat(client, project_dir, plan_first=True, teams_mode="manual", teams=rows)


def set_leads(client, on):
    ids = teams_of(client)
    with client.app.state.runner._factory() as session:
        for name in ("Web app", "Docs"):
            session.get_one(Team, ids[name]["id"]).lead_on = on
        session.commit()


# --- a role the Orchestrator makes is never one the user named ----------------------------------

MADE = step(call("create_role", {"name": "parser", "tools": ["read_file", "write_file"]}, "made"))


def test_a_role_of_the_users_made_before_the_message_and_named_in_it_still_opens(
    make_client, wait_run, project_dir
):
    client, _model = make_client(
        {
            "Lead": [step(call("spawn_agent", {"role": "parser", "task": "parse"}, "open"))],
            "parser": [text("parsed")],
        }
    )
    # (the user's own role, made on the Agents page before the message)
    with client.app.state.runner._factory() as session:
        session.add(Role(name="parser", tools=["read_file"], created_by_agent=False))
        session.commit()
    cid = chat(
        client,
        project_dir,
        teams_mode="manual",
        teams=[{"team_id": teams_of(client)["Docs"]["id"]}],
    )
    run_id = sent(client, cid, "write a parser for the logs")
    snap = wait_run(client, cid, run_id, timeout=60)
    assert opened(snap, run_id) == ["parser"]


TWIN = {"name": "Teſter", "tools": ["read_file", "write_file"]}  # (ſ: U+017F, "Tester" casefolded)


@pytest.mark.parametrize(
    ("message", "theirs", "made", "asked", "why"),
    [
        (
            "let the Tester check the logs",
            None,
            TWIN,
            "Teſter",
            "in none of this chat's teams (Docs)",
        ),
        (
            "Çevirmen ile çevir",
            "Çevirmen",
            {"name": "çevirmen", "tools": ["read_file"]},
            "çevirmen",
            "in none of this chat's teams (Docs)",
        ),
        # (found, by casefold: a non-ASCII capital once was found by no lookup)
        ("Çevirmen ile çevir", "Çevirmen", None, "Çevirmen", "in none of this chat's teams (Docs)"),
    ],
    ids=["a twin of a built-in", "a twin of the user's", "the user's own"],
)
def test_a_role_named_or_like_one_named_is_no_way_to_candidates(
    make_client, wait_run, project_dir, message, theirs, made, asked, why
):
    script = [step(call("create_role", made, "made"))] if made else []
    client, _model = make_client(
        {"Lead": [*script, step(ways(2, role=asked, id="open")), *[text("done")] * 3]}
    )
    if theirs:
        with client.app.state.runner._factory() as session:
            session.add(Role(name=theirs, tools=["read_file"]))  # (the user's, in no team)
            session.commit()
    cid = docs_only(client, project_dir, plan_first=True)
    run_id = sent(client, cid, message, wish=WISH)
    snap = wait_run(client, cid, run_id, timeout=60)
    (opening,) = [t for t in spawns(snap) if t["provider_call_id"] == "open"]
    said = opening["result"]
    assert opening["status"] == "failed" and why in said, said
    assert opened(snap, run_id) == [] and not held(client, run_id).get("graph")


def test_a_chat_led_after_the_wish_turn_began_refuses_ways_with_the_leads_words(
    make_client, wait_run, project_dir
):
    gate = Gate()
    client, _model = make_client(
        {"Lead": [gate.step(step(ways(2, id="open"))), *[text("done")] * 3], **coders(5, 30)}
    )
    cid = led_chat(client, project_dir, lead_on=False)
    run_id = sent(client, cid, wish=WISH)
    gate.wait_partial()
    set_leads(client, True)
    gate.release()
    snap = wait_run(client, cid, run_id, timeout=60)
    (opening,) = [t for t in spawns(snap) if t["provider_call_id"] == "open"]
    assert opening["result"] == f"error: {candidates_chat.WAYS_LEAD}"
    assert opened(snap, run_id) == []
    holds(client, run_id, False)  # (its world as it began, whatever the chat is now)


def test_a_turn_with_no_message_of_the_users_names_no_role(make_client, wait_run, project_dir):
    from app.agent import AgentRunner

    client, _model = make_client({"Lead": [text("done")]})
    cid = chat(client, project_dir, plan_first=True)
    run_id = sent(client, cid, "let the Tester check it")
    wait_run(client, cid, run_id)
    with client.app.state.runner._factory() as session:
        assert "tester" in AgentRunner._named(session, run_id)
        for message in session.scalars(select(Message).where(Message.run_id == run_id)):
            session.delete(message)
        session.flush()
        assert AgentRunner._named(session, run_id) == frozenset()
        session.rollback()
