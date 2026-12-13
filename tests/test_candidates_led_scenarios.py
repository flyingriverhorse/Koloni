"""Candidates from the chat with Plan first on (`candidates_plans`; a chat's other wishes open
ordinary agents: `tests/test_chat_candidates.py`) in a chat whose teams are run by their leads: the world is fixed as the
turn starts (`led` on the turn's entry). There the turn keeps the chat's own rows, the Orchestrator
still gives the role and `ways`, and the step runs on the row of the role's team - where that team's
lead is on, the call becomes the opening of that lead, who opens the role once and KOLONİ the
others beside it; the pick card is the lead's, Ready for you and Take in the Orchestrator's. Until
the candidates are opened no lead is opened plainly; a turn that ends with none opened says so."""

import pytest
from sqlalchemy import select

from app.db.models import (
    Agent,
    Conversation,
    ConversationTeam,
    Message,
    Role,
    Run,
    Team,
    ToolCall,
)
from app.teams import candidates_chat
from app.teams.roles import team_roles
from tests.test_candidates_chat import chat, held, sent, spawns, ways
from tests.test_chat_flow import text
from tests.test_chat_teams_scenarios import teams_of
from tests.test_parallel import until
from tests.test_recipe_run_scenarios import answer, asked, one_step
from tests.test_spawn import call, step

WISH = {"kind": "candidates", "most": None}
MORE = [text("ok")] * 6


def plain(role, id, task="write a.py"):
    return call("spawn_agent", {"role": role, "task": task}, id)


def led(client, project_dir, docs_lead=True, web_recipe=None, docs_recipe=None, order=None, **more):
    """A Manual chat of Web app (its own recipe: the team's default Feature unless given) and Docs
    (no recipe unless given), Web app's lead on, Docs' as `docs_lead`; Auto edit, no measure."""
    ids = teams_of(client)
    with client.app.state.runner._factory() as session:
        session.get_one(Team, ids["Web app"]["id"]).lead_on = True
        session.get_one(Team, ids["Docs"]["id"]).lead_on = docs_lead
        session.commit()
    rows = {
        "Web app": {"team_id": ids["Web app"]["id"]}
        | ({"recipe_id": web_recipe} if web_recipe else {}),
        "Docs": {"team_id": ids["Docs"]["id"]}
        | ({"recipe_id": docs_recipe} if docs_recipe else {"no_recipe": True}),
    }
    teams = [rows[name] for name in order or ("Web app", "Docs")]
    return chat(
        client,
        project_dir,
        **({"mode": "auto_edit", "measure": None, "plan_first": True} | more),
        teams_mode="manual",
        teams=teams,
    )


def card(client, cid, words, timeout=60):
    return asked(until(client, cid, lambda s: asked(s) and words in asked(s)["question"], timeout))


def through(client, cid, run_id, wait_run):
    """The pick (the first), Ready for you (Take in), the turn's end."""
    pick = card(client, cid, "Which candidate")
    answer(client, pick, pick["options"][0])
    answer(client, card(client, cid, "Ready for you"), "Take in")
    return pick, wait_run(client, cid, run_id, timeout=90)


def holds(client, run_id, led_as):
    """The invariants of a wish's turn, on record: its entry kept to its end, its world as it began
    (`led`); no plan first; `ways` honoured only for the Orchestrator, in the reply the entry names;
    every agent of the step of the graph's role. In a led turn: no agent of a role of a team its
    lead runs is the Orchestrator's own, and no lead is opened before the step is kept: the lead of
    the row they run on by the `ways` call itself or in a later reply; another team's lead in that
    reply or a later one."""
    with client.app.state.runner._factory() as session:
        run = session.get_one(Run, run_id)
        one = candidates_chat.wish_of(run)
        assert one is not None and one.get("led") is led_as, one
        assert run.plan_turn is False
        agents = list(session.scalars(select(Agent).where(Agent.run_id == run_id)))
        by_id = {a.id: a for a in agents}
        calls = {
            c.id: c for c in session.scalars(select(ToolCall).where(ToolCall.name == "spawn_agent"))
        }
        given = [c for c in calls.values() if '"ways"' in c.arguments and c.status == "succeeded"]
        for one_call in given:
            assert by_id[one_call.agent_id].depth == 0, one_call.arguments
            assert one_call.message_id == one["opened_in"]
        leads = {}
        for row in session.get_one(Conversation, run.conversation_id).teams:
            team = session.get_one(Team, row.team_id)
            lead = session.get(Role, team.lead_role_id or "")
            if led_as and lead is not None and team.lead_on:
                leads[lead.name] = team
        led_roles = {name for team in leads.values() for name in team_roles(session, team)}
        for agent in agents:
            if agent.depth and agent.role_name in led_roles:
                assert by_id[agent.parent_agent_id].depth != 0, agent.name
        opened_leads = [a for a in agents if a.role_name in leads]
        if not one.get("graph"):
            assert not opened_leads, [a.name for a in opened_leads]
            return
        kept_at = session.get_one(Message, one["opened_in"]).created_at
        for agent in opened_leads:
            by = calls[agent.tool_call_id]
            at = session.get_one(Message, by.message_id).created_at
            theirs = leads[agent.role_name].id == one.get("row")
            later = at >= kept_at and (by.message_id != one["opened_in"] or not theirs)
            assert later or '"ways"' in by.arguments, agent.name
        role = one["graph"]["steps"][0]["who"]["candidates"]
        state = (
            next(
                row.state
                for row in session.scalars(
                    select(ConversationTeam).where(ConversationTeam.team_id == one["row"])
                )
                if row.conversation_id == run.conversation_id
            )
            if led_as
            else one["live"]
        )
        workers = [by_id[a] for a in state["agents"] if by_id[a].role_name not in leads]
        assert workers and {a.role_name for a in workers} == {role}, [a.role_name for a in workers]


# --- the role's team's lead opens them --------------------------------------------------------


# --- no lead before them; none opened is said --------------------------------------------------


def lines_of(snap, run_id):
    return [
        m["content"] for m in snap["messages"] if m["run_id"] == run_id and m["role"] == "koloni"
    ]


@pytest.mark.parametrize("how", ["lead answers", "lead off", "team taken out"])
def test_a_step_set_with_no_candidate_opened_is_said(
    make_client, monkeypatch, wait_run, project_dir, how
):
    """The step was set for them, but none of its role was opened: the lead answered without
    them, the lead's role is off, or the team left the chat meanwhile."""
    client, _model = make_client(
        {
            "Lead": [step(ways(2, id="o1")), *MORE],
            "Web app lead": [text("done without them"), *MORE],
        }
    )
    cid = led(client, project_dir)
    web = teams_of(client)["Web app"]["id"]
    if how == "lead off":
        with client.app.state.runner._factory() as session:
            session.get_one(Role, session.get_one(Team, web).lead_role_id).enabled = False
            session.commit()
    if how == "team taken out":
        real = candidates_chat.keep_graph

        def keep(session, run_id, graph, message_id, row=None):
            real(session, run_id, graph, message_id, row)
            for one in session.scalars(
                select(ConversationTeam).where(ConversationTeam.team_id == web)
            ):
                session.delete(one)

        monkeypatch.setattr(candidates_chat, "keep_graph", keep)
    run_id = sent(client, cid, "/candidates build it", WISH)
    wait_run(client, cid, run_id, timeout=60)
    said = candidates_chat.NONE_OPENED.format(role="Coder")
    snap = until(client, cid, lambda s: said in lines_of(s, run_id), 30)
    assert lines_of(snap, run_id).count(said) == 1, lines_of(snap, run_id)
    assert candidates_chat.NOT_OPENED not in lines_of(snap, run_id)
    assert (
        said
        == "Candidates were not opened in this turn: their step was set, but no Coder was opened."
    )


def test_a_wish_turn_that_opens_none_says_so_in_both_worlds(make_client, wait_run, project_dir):
    client, _model = make_client({"Lead": [text("answered")] * 8})
    for cid in (
        led(client, project_dir),
        chat(client, project_dir, teams_mode="none", plan_first=True),
    ):
        run_id = sent(client, cid, "/candidates build it", WISH)
        wait_run(client, cid, run_id, timeout=60)

        def lines(s, run_id=run_id):
            return [
                m["content"]
                for m in s["messages"]
                if m["run_id"] == run_id and m["role"] == "koloni"
            ]

        # (Said as the turn is let go of, just after it completes.)
        snap = until(client, cid, lambda s: candidates_chat.NOT_OPENED in lines(s), 30)
        assert lines(snap).count(candidates_chat.NOT_OPENED) == 1, lines(snap)


def test_candidates_on_a_team_already_at_work_in_the_turn_are_refused(
    make_client, wait_run, project_dir
):
    """A row the Orchestrator runs began its own recipe when it opened one of its roles: the
    candidates would take its place - refused, with why."""
    client, _model = make_client(
        {
            "Lead": [
                step(plain("Docs writer", "plain", task="tidy")),
                step(ways(2, role="Docs writer", id="o1")),
                *MORE,
            ],
            "Docs writer": [text("tidied")],
        }
    )
    words = one_step(client, "Just write", "Docs writer")
    cid = led(client, project_dir, docs_lead=False, docs_recipe=words["id"])
    run_id = sent(client, cid, "/candidates write it", WISH)
    snap = until(
        client,
        cid,
        lambda s: any(t["provider_call_id"] == "o1" and t["result"] for t in spawns(s)),
        60,
    )
    (o1,) = [t for t in spawns(snap) if t["provider_call_id"] == "o1"]
    assert o1["result"] == "error: " + candidates_chat.WAYS_ROW_BUSY.format(team="Docs")
    assert not held(client, run_id).get("graph")


# --- the world, fixed as the turn starts ---------------------------------------------------------


def set_lead(client, name, on):
    ids = teams_of(client)
    with client.app.state.runner._factory() as session:
        session.get_one(Team, ids[name]["id"]).lead_on = on
        session.commit()


def test_a_step_set_is_said_unopened_though_a_helper_of_its_role_was_opened_before(
    make_client, wait_run, project_dir
):
    """The step's own record counts, not any agent of the role in the turn."""
    client, _model = make_client(
        {
            "Lead": [
                step(plain("Coder", "h", task="look first")),
                step(ways(2, id="o1", folder="no/such/part")),
                *MORE,
            ],
            "Coder": [text("looked"), *MORE],
        }
    )
    cid = chat(
        client, project_dir, mode="auto_edit", measure=None, teams_mode="none", plan_first=True
    )
    run_id = sent(client, cid, "/candidates build it", WISH)
    wait_run(client, cid, run_id, timeout=60)
    said = candidates_chat.NONE_OPENED.format(role="Coder")
    snap = until(client, cid, lambda s: said in lines_of(s, run_id), 30)
    assert lines_of(snap, run_id).count(said) == 1
