"""The Candidates a message asks for stay inside the chat's door: the role the Orchestrator gives
with `ways` is held to the chat's teams (their leads sit out that one turn, as their rows do); the
user's number to Settings as they stand when the step opens; another turn of the chat never runs
them; the end check follows the chat's own switch; and no other maker of a turn carries the wish."""

import pytest
from sqlalchemy import select

from app.api.conversations import requeued
from app.checked.proof import after_change_of, checks_of
from app.db.models import Conversation, ConversationTeam, Message, Role, Run, Team
from app.shapes.schemas_at_work import CandidatesWish
from app.teams import candidates_chat
from tests.conftest import Gate
from tests.test_candidates_chat import (
    OWN,
    chat,
    coders,
    drawn,
    held,
    offered,
    send,
    sent,
    spawns,
    turn,
    ways,
)
from tests.test_chat_flow import text
from tests.test_chat_teams_scenarios import teams_of
from tests.test_claim_scenarios import write
from tests.test_parallel import until
from tests.test_recipe_run_scenarios import answer, asked, one_step, own_test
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
    assert said["coder"]["result"] == "error: " + candidates_chat.WAYS_NO_TEAM.format(
        role="Coder", teams="Docs"
    )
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


# (Each a role the chat's teams do not hold, opened in a plain turn by the door's exemptions or the
# message's words: Planner and Lead always may, a built-in beside the Orchestrator's picks, the
# user's role named in the message.)
OUTSIDE = ["Planner", "Lead", "Coder", "Free hand", "parser"]


@pytest.mark.parametrize("teams_mode", ["manual", "lead"])
@pytest.mark.parametrize("role", OUTSIDE)
def test_ways_is_only_ever_of_a_role_a_team_of_the_chat_holds(
    make_client, wait_run, project_dir, role, teams_mode
):
    """Where the chat has teams (Lead mode: the Docs row left from an earlier pick), the role of
    `ways` is one of theirs - no exemption - whatever the message names or the turn made."""
    client, _model = make_client(
        {
            **writers(role, 5, 30),
            "Lead": [
                step(call("create_role", {"name": "parser", "tools": ["read_file"]}, "made")),
                step(ways(2, role=role, id="open")),
                *[text("done")] * 3,
            ],
        }
    )
    with client.app.state.runner._factory() as session:
        session.add(Role(name="Free hand", tools=["read_file", "write_file"]))  # (in no team)
        session.commit()
    if teams_mode == "lead":  # (its Docs row left, as an earlier turn's pick leaves one)
        cid = chat(client, project_dir, teams_mode="lead")
        with client.app.state.runner._factory() as session:
            docs = teams_of(client)["Docs"]["id"]
            session.add(
                ConversationTeam(conversation_id=cid, team_id=docs, picked_by="lead", position=0)
            )
            session.commit()
    else:
        cid = docs_only(client, project_dir)
    run_id = sent(client, cid, f"let {role} write a parser", wish=WISH)
    snap = wait_run(client, cid, run_id, timeout=60)
    (opening,) = [t for t in spawns(snap) if t["provider_call_id"] == "open"]
    assert opening["status"] == "failed", opening
    assert opening["result"] == "error: " + candidates_chat.WAYS_NO_TEAM.format(
        role=role, teams="Docs"
    ), opening["result"]
    assert opened(snap, run_id) == [] and not held(client, run_id).get("graph")


def test_in_a_chat_with_no_teams_ways_opens_any_role_that_is_on(make_client, wait_run, project_dir):
    client, _model = make_client(
        {
            "Lead": [step(ways(2, role="Free hand", id="open")), text("done")],
            **writers("Free hand", 5, 30),
        }
    )
    with client.app.state.runner._factory() as session:
        session.add(Role(name="Free hand", tools=["read_file", "write_file"]))  # (in no team)
        session.commit()
    cid = chat(client, project_dir, teams_mode="none")
    run_id = sent(client, cid, wish=WISH)
    snap = wait_run(client, cid, run_id, timeout=90)
    assert opened(snap, run_id) == ["Free hand", "Free hand 2"]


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


@pytest.mark.parametrize("kind", ["candidates", "evolve"])
def test_the_users_number_is_held_to_settings_as_they_stand_when_the_step_opens(
    make_client, wait_run, project_dir, kind
):
    gate = Gate()
    client, _model = make_client(
        {
            "Lead": [gate.step(text("first")), step(ways(5)), text("done")],
            **coders(5, 90, 12, 7, 9),
        }
    )
    assert (
        client.patch("/api/settings", json={"candidates_most": 5}, headers=OWN).status_code == 200
    )
    cid = chat(client, project_dir)
    first = sent(client, cid, "first")
    gate.wait_partial()
    run_id = sent(client, cid, wish={"kind": kind, "most": 5})  # (taken: Settings say 5)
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


# --- Ask for changes at the Ready card ----------------------------------------------------------


def test_ask_for_changes_at_the_ready_card_opens_the_candidates_again_with_the_users_words(
    make_client, wait_run, project_dir
):
    client, model = make_client(
        {
            "Lead": [
                step(ways(2)),
                step(call("spawn_agent", {"role": "Coder", "task": "again"}, "again")),
                *[text("done")] * 3,
            ],
            **coders(5, 30, 40, 9),
        }
    )
    cid = chat(client, project_dir, mode="auto_edit", measure=None)
    run_id = sent(client, cid, wish=WISH)

    def card(word):
        return asked(until(client, cid, lambda s: asked(s) and word in asked(s)["question"], 60))

    answer(client, card("Which candidate"), "Coder 2")
    ready = card("Ready for you")
    assert "Ask for changes" in ready["options"]
    answer(client, ready, "Ask for changes: make it longer")
    # The step runs again: the Orchestrator opens the role once more and KOLONİ the other beside it.
    answer(client, card("Which candidate"), "Coder 3")
    snap = until(client, cid, lambda s: drawn(s, run_id)["status"] != "running", 60)
    assert opened(snap, run_id) == ["Coder", "Coder 2", "Coder 3", "Coder 4"]
    told = [
        str(m["content"])
        for name in ("Coder 3", "Coder 4")
        for c in model.calls_of[name]
        for m in c
    ]
    assert any("make it longer" in one for one in told), told
    answer(client, card("Ready for you"), "Take in")
    wait_run(client, cid, run_id, timeout=60)
    assert (project_dir / "a.py").read_text(encoding="utf-8") == "x" * 40


# --- a chat whose teams are run by their leads --------------------------------------------------


def led_chat(client, project_dir, lead_on=True):
    """A Manual chat of Web app and Docs, no recipe: with their leads on, the leads run them."""
    ids = teams_of(client)
    with client.app.state.runner._factory() as session:
        for name in ("Web app", "Docs"):
            session.get_one(Team, ids[name]["id"]).lead_on = lead_on
        session.commit()
    rows = [{"team_id": ids[name]["id"], "no_recipe": True} for name in ("Web app", "Docs")]
    return chat(client, project_dir, teams_mode="manual", teams=rows)


def set_leads(client, on):
    ids = teams_of(client)
    with client.app.state.runner._factory() as session:
        for name in ("Web app", "Docs"):
            session.get_one(Team, ids[name]["id"]).lead_on = on
        session.commit()


def test_in_a_chat_whose_teams_are_run_by_their_leads_the_wish_is_refused_at_send(
    make_client, project_dir
):
    client, _model = make_client({"Lead": [text("done")]})
    cid = led_chat(client, project_dir)
    refused = send(client, cid, wish=WISH)
    assert refused.status_code == 422
    assert refused.json()["detail"] == candidates_chat.LEADS_NOT_YET.format(teams="Web app, Docs")
    assert client.get(f"/api/conversations/{cid}").json()["runs"] == []


def test_a_wish_whose_chat_became_led_before_it_ran_is_a_plain_turn_the_leads_hold(
    make_client, wait_run, project_dir
):
    """The leads hold as in a plain turn: the Orchestrator's own spawn_agent of a team's role, or
    of a role the user named, gets the plain turn's answer; `ways` is not offered, and sent anyway
    it says whose they are; nothing opens and the next plain turn is as before."""
    gate = Gate()
    client, model = make_client(
        {
            "Lead": [
                gate.step(text("first")),
                step(
                    call("spawn_agent", {"role": "Coder", "task": "plain"}, "coder"),
                    call("spawn_agent", {"role": "Free hand", "task": "named"}, "named"),
                ),
                step(ways(2, id="ways")),
                *[text("done")] * 4,
            ]
        }
    )
    with client.app.state.runner._factory() as session:
        session.add(Role(name="Free hand", tools=["read_file", "write_file"]))  # (in no team)
        session.commit()
    cid = led_chat(client, project_dir, lead_on=False)
    first = sent(client, cid, "first")
    gate.wait_partial()
    wish = sent(client, cid, "do it with Free hand please", WISH)  # (taken: no lead runs yet)
    set_leads(client, True)
    gate.release()
    wait_run(client, cid, first)
    snap = wait_run(client, cid, wish, timeout=60)
    said = {t["provider_call_id"]: t["result"] for t in spawns(snap)}
    for plain in ("coder", "named"):
        assert "this chat's teams are run by their leads" in said[plain], said[plain]
    assert said["ways"] == f"error: {candidates_chat.WAYS_NOT_HERE}"  # (a plain turn now)
    assert opened(snap, wish) == []
    assert all("ways" not in one[0] for one in offered(model) if one)
    # A plain turn through and through: no Candidates entry on its Run, the chat told why, and its
    # rows are the chat's own (`_rows_of_turn`), which its turn moves on.
    assert held(client, wish) is None
    lines = [
        m["content"] for m in snap["messages"] if m["run_id"] == wish and m["role"] == "koloni"
    ]
    assert candidates_chat.TURNED_PLAIN in lines, lines
    runner = client.app.state.runner
    with runner._factory() as session:
        rows = runner._rows_of_turn(session, cid, wish)
        assert sorted(team.name for _row, team, _lead in rows) == ["Docs", "Web app"]


def test_a_team_whose_lead_is_off_leaves_the_candidates_to_the_orchestrator(
    make_client, wait_run, project_dir
):
    client, _model = make_client({"Lead": [step(ways(2)), text("done")], **coders(5, 30)})
    cid = led_chat(client, project_dir, lead_on=False)
    run_id = sent(client, cid, wish=WISH)
    snap = wait_run(client, cid, run_id, timeout=90)
    assert opened(snap, run_id) == ["Coder", "Coder 2"]


# --- a role the Orchestrator makes is never one the user named ----------------------------------

MADE = step(call("create_role", {"name": "parser", "tools": ["read_file", "write_file"]}, "made"))


@pytest.mark.parametrize(
    # (a wish in a chat run by its leads is refused at send: `test_in_a_chat_whose_teams_...`)
    ("wish", "led"),
    [(None, False), (WISH, False), (None, True)],
    ids=["plain", "wish", "plain-led"],
)
def test_a_role_made_in_the_turn_named_after_a_word_of_the_message_is_not_the_users(
    make_client, wait_run, project_dir, wish, led
):
    opening = (
        ways(2, role="parser", id="open")
        if wish
        else call("spawn_agent", {"role": "parser", "task": "parse"}, "open")
    )
    client, _model = make_client({"Lead": [MADE, step(opening), *[text("done")] * 4]})
    ids = teams_of(client)
    names = ("Web app", "Docs") if led else ("Docs",)
    rows = [{"team_id": ids[name]["id"], "no_recipe": True} for name in names]
    cid = chat(client, project_dir, teams_mode="manual", teams=rows)
    run_id = sent(client, cid, "write a parser for the logs", wish)
    snap = wait_run(client, cid, run_id, timeout=60)
    made = next(t for t in snap["tool_calls"] if t["name"] == "create_role")
    assert made["status"] == "succeeded", made
    (spawned,) = [t for t in spawns(snap) if t["provider_call_id"] == "open"]
    assert spawned["status"] == "failed", spawned
    why = (
        "this chat's teams are run by their leads"
        if led
        else f"the parser role is in none of this chat's teams ({', '.join(names)})"
    )
    assert why in spawned["result"], spawned["result"]
    assert opened(snap, run_id) == []
    if wish:
        assert not held(client, run_id).get("graph")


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


def test_a_role_outside_the_chats_teams_the_message_names_is_refused_for_ways(
    make_client, wait_run, project_dir
):
    """Only a role the chat's teams hold: what the message names opens as an ordinary helper in a
    plain turn (`test_a_role_of_the_users_made_before_...`), never as candidates."""
    client, _model = make_client(
        {
            "Lead": [
                step(ways(2, role="Free hand", id="named")),
                step(ways(2, role="Docs writer", id="docs")),
                text("done"),
            ],
            **writers("Docs writer", 5, 30),
        }
    )
    with client.app.state.runner._factory() as session:
        session.add(Role(name="Free hand", tools=["read_file", "write_file"]))  # (in no team)
        session.commit()
    cid = docs_only(client, project_dir)
    run_id = sent(client, cid, "let Free hand fix it", wish=WISH)
    snap = wait_run(client, cid, run_id, timeout=90)
    (named,) = [t for t in spawns(snap) if t["provider_call_id"] == "named"]
    assert named["result"] == "error: " + candidates_chat.WAYS_NO_TEAM.format(
        role="Free hand", teams="Docs"
    ), named["result"]
    # (refused before anything was kept: the wish is not used up)
    assert opened(snap, run_id) == ["Docs writer", "Docs writer 2"]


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
    cid = docs_only(client, project_dir)
    run_id = sent(client, cid, message, wish=WISH)
    snap = wait_run(client, cid, run_id, timeout=60)
    (opening,) = [t for t in spawns(snap) if t["provider_call_id"] == "open"]
    said = opening["result"]
    assert opening["status"] == "failed" and why in said, said
    assert opened(snap, run_id) == [] and not held(client, run_id).get("graph")


def test_a_role_made_in_an_earlier_turn_and_named_by_a_word_is_no_way_to_candidates(
    make_client, wait_run, project_dir
):
    made = call("create_role", {"name": "parser", "tools": ["read_file", "write_file"]}, "made")
    client, _model = make_client(
        {
            "Lead": [
                step(made),
                text("made"),
                step(ways(2, role="parser", id="open")),
                *[text("x")] * 3,
            ]
        }
    )
    cid = docs_only(client, project_dir)
    wait_run(client, cid, sent(client, cid, "hello there"))
    run_id = sent(client, cid, "write a parser for the logs", wish=WISH)
    snap = wait_run(client, cid, run_id, timeout=60)
    (opening,) = [t for t in spawns(snap) if t["provider_call_id"] == "open"]
    assert "the parser role is in none of this chat's teams (Docs)" in opening["result"], opening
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


def test_a_wish_turned_plain_in_a_led_chat_runs_its_teams_recipes_as_a_plain_turn(
    make_client, wait_run, project_dir
):
    """A wish turned plain is a plain turn for the chat's rows too: the lead's recipe step holds
    (a role out of its step refused), Ready for you is asked, Take in puts the work in, no row is
    left running and no Candidates entry stays on the Run."""
    gate = Gate()
    client, _model = make_client(
        {
            "Lead": [
                gate.step(text("first")),
                step(call("spawn_agent", {"role": "Web app lead", "task": "the page"}, "l1")),
                *[text("done")] * 3,
            ],
            "Web app lead": [
                step(call("spawn_agent", {"role": "Coder", "task": "build a.py"}, "c")),
                step(call("spawn_agent", {"role": "Tester", "task": "test it"}, "t")),
                text("web done"),
            ],
            "Coder": [step(write("a.py", "a\n")), text("built")],
        }
    )
    own_test(client, project_dir)
    ids = teams_of(client)
    build = one_step(client, "Just build", "Coder")
    words = one_step(client, "Just write", "Docs writer")
    set_leads(client, False)
    rows = [
        {"team_id": ids["Web app"]["id"], "recipe_id": build["id"]},
        {"team_id": ids["Docs"]["id"], "recipe_id": words["id"]},
    ]
    cid = chat(client, project_dir, mode="auto_edit", teams_mode="manual", teams=rows)
    first = sent(client, cid, "first")
    gate.wait_partial()
    wish = sent(client, cid, "build the page", WISH)  # (taken: no lead runs yet)
    set_leads(client, True)
    gate.release()
    wait_run(client, cid, first)
    snap = until(client, cid, lambda s: asked(s) and "Ready for you" in asked(s)["question"], 60)
    (tester,) = [t for t in spawns(snap) if t["provider_call_id"] == "t"]
    assert tester["status"] == "failed", tester  # (the recipe's step holds the lead's door)
    answer(client, asked(snap), "Take in")
    snap = wait_run(client, cid, wish, timeout=60)
    assert (project_dir / "a.py").read_text(encoding="utf-8") == "a\n"
    kept = turn(snap, wish)["teams"]
    assert all(t["team_id"] != candidates_chat.CANDIDATES_TEAM for t in kept), kept
    web = next(t for t in kept if t["team_id"] == ids["Web app"]["id"])
    assert web["state"]["status"] == "in"
    assert not [t for t in kept if t["state"]["status"] == "running"], kept
    assert held(client, wish) is None


def test_send_again_of_a_wish_in_a_chat_still_led_runs_it_as_a_plain_turn(
    make_client, wait_run, project_dir
):
    gate = Gate()
    client, _model = make_client({"Lead": [gate.step(text("first")), *[text("plain")] * 3]})
    cid = led_chat(client, project_dir, lead_on=False)
    first = sent(client, cid, "first")
    gate.wait_partial()
    wish = sent(client, cid, "fix it", WISH)
    with client.app.state.runner._factory() as session:
        session.get_one(Run, wish).status = "interrupted"  # (as a restart leaves a queued one)
        session.commit()
    set_leads(client, True)
    gate.release()
    wait_run(client, cid, first)
    assert client.post(f"/api/runs/{wish}/send", json={}, headers=OWN).status_code == 200
    snap = wait_run(client, cid, wish)
    assert turn(snap, wish)["status"] == "completed" and held(client, wish) is None
    lines = [
        m["content"] for m in snap["messages"] if m["run_id"] == wish and m["role"] == "koloni"
    ]
    assert candidates_chat.TURNED_PLAIN in lines


@pytest.mark.parametrize(
    ("settings", "switch", "checked"), [("nothing", "on", True), ("check", "off", False)]
)
def test_a_real_wish_turn_is_checked_as_the_chats_own_switch_says(
    make_client, wait_run, project_dir, settings, switch, checked
):
    client, _model = make_client({"Lead": [step(ways(2)), text("done")], **coders(5, 30)})
    assert (
        client.patch("/api/settings", json={"after_change": settings}, headers=OWN).status_code
        == 200
    )
    cid = chat(client, project_dir, after_change=switch)
    run_id = sent(client, cid, wish=WISH)
    wait_run(client, cid, run_id, timeout=90)
    with client.app.state.runner._factory() as session:
        found = checks_of(session, session.get_one(Conversation, cid), session.get_one(Run, run_id))
    assert (found.setting, "tests" in found.on) == (("check", True) if checked else ("off", False))


def test_a_turn_with_no_message_of_the_users_names_no_role(make_client, wait_run, project_dir):
    from app.agent import AgentRunner

    client, _model = make_client({"Lead": [text("done")]})
    cid = chat(client, project_dir)
    run_id = sent(client, cid, "let the Tester check it")
    wait_run(client, cid, run_id)
    with client.app.state.runner._factory() as session:
        assert "tester" in AgentRunner._named(session, run_id)
        for message in session.scalars(select(Message).where(Message.run_id == run_id)):
            session.delete(message)
        session.flush()
        assert AgentRunner._named(session, run_id) == frozenset()
        session.rollback()
