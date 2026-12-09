"""The Candidates a message asks for, by themselves (`app.teams.candidates_chat`): the one step
they run by, the turn's entry, and the row the runner reads - never one of the chat's, never in a
session."""

import pytest
from sqlalchemy import inspect

from app.agent import AgentRunner
from app.db.models import ConversationTeam, Run, Team
from app.shapes.schemas import ChatTeamOut
from app.shapes.schemas_at_work import CandidatesWish
from app.teams import candidates_chat, recipe_run
from app.teams.recipes import problems
from tests.test_candidates_chat import chat, sent
from tests.test_chat_flow import text


@pytest.mark.parametrize(("kind", "rounds"), [("candidates", 4), ("evolve", 2), ("evolve", 6)])
def test_the_step_runs_for_both_kinds(make_client, kind, rounds):
    client, _model = make_client({})
    graph = candidates_chat.graph_of("Coder", 3, kind, rounds)
    with client.app.state.runner._factory() as session:
        assert problems(session, graph, client.app.state.providers) == []
    (step,) = graph.steps
    assert (step.who.candidates, step.who.most) == ("Coder", 3)
    if kind == "evolve":
        assert step.name == "Evolve it" and step.who.target == candidates_chat.EVOLVE_TARGET == 80
        assert [(one.from_, one.to, one.rounds) for one in graph.loops] == [
            ("try", "try", rounds - 1)
        ]
    else:
        assert (step.name, step.who.target, graph.loops) == ("Try it 3 ways", None, [])
    assert graph.checks is None  # (the project's After a change, as for a turn of a recipe)


def test_the_entry_is_what_the_page_draws_and_holds_the_wish():
    wish = CandidatesWish(kind="evolve", most=2)
    one = candidates_chat.entry("r1", wish)
    drawn = ChatTeamOut.model_validate(one)
    assert (drawn.team_id, drawn.picked_by, drawn.state and drawn.state.status) == (
        "koloni-candidates",
        "user",
        "waiting",
    )
    assert one["wish"] == {"kind": "evolve", "most": 2}
    assert candidates_chat.wish_of(Run(teams=[one])) is one
    assert candidates_chat.wish_of(Run(teams=None)) is None
    assert candidates_chat.wish_of(None) is None


def test_the_row_is_never_one_of_a_sessions_and_its_saves_keep_the_wish_and_the_step(
    make_client, wait_run, project_dir
):
    client, _model = make_client({"Lead": [text("done")] * 3})
    cid = chat(client, project_dir)
    plain = sent(client, cid, "plain")
    wait_run(client, cid, plain)
    run_id = sent(client, cid, wish={"kind": "candidates", "most": None})
    wait_run(client, cid, run_id)
    graph = candidates_chat.graph_of("Coder", 2, "candidates", 4)
    with client.app.state.runner._factory() as session:
        assert candidates_chat.row_of(session, cid, plain) is None  # (asked for none)
        run = session.get_one(Run, run_id)
        row, team = candidates_chat.row_of(session, cid, run_id)
        assert inspect(row).transient and inspect(team).transient
        assert row not in session and team not in session
        assert (row.id, team.name, team.lead_role_id) == (run.id, "Candidates", None)
        assert candidates_chat.recipe_of(session, row) is None  # (before `ways`)
        candidates_chat.keep_graph(session, run.id, graph, "m1")
        name, kept = candidates_chat.recipe_of(session, row)
        assert (name, kept) == ("Candidates", graph)
        row.state = {**recipe_run.begin(graph, run.id, name, lambda s: [("Coder",)]), "steps": []}
        candidates_chat.save(session, row)
        one = candidates_chat.wish_of(run)
        assert one["wish"] == {"kind": "candidates", "most": None} and one["opened_in"] == "m1"
        assert one["graph"] == graph.model_dump(mode="json", by_alias=True)
        assert one["live"]["status"] == one["state"]["status"] == "running"
        assert "graph" not in one["state"]  # (the page is given what it draws)
        assert row not in session
        session.rollback()


def test_a_turn_that_ends_late_never_takes_the_next_ones_candidates(make_client):
    """A turn's end (`_forget_turn`) may come after the chat's next turn began: it lets go of its
    own Candidates only, and any turn's start sets the chat's anew (`_wish_begins`)."""
    client, _model = make_client({})
    runner = client.app.state.runner
    session = runner._factory()  # (no chat "c1": a chat of no teams)

    def begins(run, cid):
        runner._wish_begins(session, run, cid)

    wish = Run(id="b" * 32, teams=[candidates_chat.entry("b" * 32, CandidatesWish(kind="evolve"))])
    begins(Run(id="a" * 32, teams=None), "c1")
    assert runner._wish_turns == {}
    begins(wish, "c1")
    assert runner._wish_turns == {"c1": "b" * 32} and "b" * 32 in runner._picked
    runner._wish_ends("a" * 32, "c1")  # (the turn before, ending late)
    assert runner._wish_turns == {"c1": "b" * 32}
    begins(Run(id="c" * 32, teams=None), "c1")  # (a plain one next)
    assert runner._wish_turns == {}
    begins(wish, "c1")
    runner._wish_ends("b" * 32, "c1")
    assert runner._wish_turns == {} and "b" * 32 not in runner._picked
    session.close()


@pytest.mark.parametrize(("kind", "rounds"), [("evolve", 4), ("evolve", 6), ("candidates", None)])
def test_the_strip_says_an_evolves_rounds_in_all(kind, rounds):
    """Any Evolve's - a recipe's step with a loop to itself too: its loop's rounds and the first."""
    graph = candidates_chat.graph_of("Coder", 3, kind, rounds or 4)
    row = ConversationTeam(state={})
    state = recipe_run.begin(graph, "r", "Tries", lambda s: [("Coder",)])
    AgentRunner._save_row(row, Team(name="Web app"), state)
    assert row.state["steps"][0]["rounds"] == rounds
