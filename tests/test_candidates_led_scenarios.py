"""Helpers of a chat whose teams are run by their leads, shared by the suite's tests of a recipe's
pick. Its tests of the chat's `/candidates` there (0.1.12 to 0.1.14: the role's team's lead opened
them on its row) are gone with that path: a wish's turn has no rows since 0.2.0 - the chat's teams
sit it out (`tests/test_candidates_chat.py`)."""

from app.db.models import (
    Team,
)
from tests.test_candidates_chat import chat
from tests.test_chat_flow import text
from tests.test_chat_teams_scenarios import teams_of
from tests.test_parallel import until
from tests.test_recipe_run_scenarios import answer, asked
from tests.test_spawn import call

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
