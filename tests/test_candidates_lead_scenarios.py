"""A team's lead opens a recipe's step of candidates, as KOLONİ runs it today: in a chat whose teams
are run by their leads, the Orchestrator opens the team's lead, the lead opens the step's role once
and KOLONİ opens the others beside it - under the lead. The pick is told the lead (no card); the
picked work is the lead's, on its card (T2: no Ready for you, Take in nor Ask for changes of a recipe's)."""

import pytest

from tests.test_candidates_chat import chat, coders, sent, spawns
from tests.test_chat_flow import text
from tests.test_chat_teams_scenarios import teams_of
from tests.test_parallel import until
from tests.test_recipe_run_scenarios import asked, made
from tests.test_recipes_scenarios import graph
from tests.test_recipes_scenarios import step as part
from tests.test_spawn import call, led_by, step

LEAD_OF_WEB = "Web app lead"


@pytest.fixture
def make_client(make_client):
    """The suite's `make_client`, a recipe's "Lead" steps its team's lead's (T1, T2)."""
    return led_by(make_client, LEAD_OF_WEB)


MORE = [text("ok")] * 6


def led_candidates_chat(client, project_dir):
    """A Manual chat of Web app (its recipe one step of 2 Coder candidates) and Docs, leads on."""
    from app.db.models import Team

    tries = made(
        client,
        "Try two",
        graph(
            [part("try", "Try it", {"candidates": "Coder", "most": 2})],
            [("start", "try"), ("try", "end")],
        ),
    )
    ids = teams_of(client)
    with client.app.state.runner._factory() as session:
        for name in ("Web app", "Docs"):
            session.get_one(Team, ids[name]["id"]).lead_on = True
        session.commit()
    rows = [
        {"team_id": ids["Web app"]["id"], "recipe_id": tries["id"]},
        {"team_id": ids["Docs"]["id"], "no_recipe": True},
    ]
    return chat(
        client, project_dir, mode="full_auto", measure=None, teams_mode="manual", teams=rows
    )


def card(client, cid, words):
    return asked(until(client, cid, lambda s: asked(s) and words in asked(s)["question"], 60))


def agents(snap, run_id):
    return {a["id"]: a for a in snap["agents"] if a["run_id"] == run_id}


def test_the_leads_step_of_candidates_opens_under_it_and_the_pick_is_the_leads(
    make_client, wait_run, project_dir
):
    client, _model = make_client(
        {
            "Lead": [
                step(call("spawn_agent", {"role": "Web app lead", "task": "build a.py"}, "l1")),
                *MORE,
            ],
            "Web app lead": [
                step(call("spawn_agent", {"role": "Coder", "task": "write a.py"}, "c")),
                *MORE,
            ],
            **coders(5, 30),
        }
    )
    cid = led_candidates_chat(client, project_dir)
    run_id = sent(client, cid, "build the page")
    snap = wait_run(client, cid, run_id, timeout=60)
    mine = agents(snap, run_id)
    (lead,) = [a for a in mine.values() if a["role_name"] == "Web app lead"]
    coders_ = [a for a in mine.values() if a["role_name"] == "Coder"]
    assert sorted(a["name"] for a in coders_) == ["Coder", "Coder 2"]
    assert {a["parent_agent_id"] for a in coders_} == {lead["id"]}, coders_
    by_call = {t["id"]: t for t in spawns(snap)}
    callers = sorted(
        by_call[a["tool_call_id"]]["provider_call_id"].startswith("koloni_") for a in coders_
    )
    assert callers == [False, True]  # (the lead's own call, and KOLONİ's beside it)
    # (T4: no pick card - KOLONİ's pick told the lead, in its own call's result.)
    (told,) = [t for t in spawns(snap) if "KOLONİ's pick:" in (t["result"] or "")]
    assert told["agent_id"] == lead["id"] and "Web app: Try it:" in told["result"], told
    assert not [q for q in snap["questions"] if "Which candidate" in q["question"]]
    assert not [q for q in snap["questions"] if "Ready for you" in q["question"]]
    (row,) = [
        t for t in snap["conversation"]["teams"] if t["state"] and t["state"]["team"] == "Web app"
    ]
    assert (row["state"]["recipe"], row["state"]["status"]) == ("Try two", "done")
