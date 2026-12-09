"""A team's lead opens a recipe's step of candidates, as KOLONİ runs it today: in a chat whose teams
are run by their leads, the Orchestrator opens the team's lead, the lead opens the step's role once
and KOLONİ opens the others beside it - under the lead. The pick card is the lead's; Ready for you
and Take in are the Orchestrator's; Ask for changes sends the row back to its step, and the lead
opened again opens the candidates again."""

from tests.test_candidates_chat import chat, coders, sent, spawns
from tests.test_chat_flow import text
from tests.test_chat_teams_scenarios import teams_of
from tests.test_claim_scenarios import write
from tests.test_parallel import until
from tests.test_recipe_run_scenarios import answer, asked, made
from tests.test_recipes_scenarios import graph
from tests.test_recipes_scenarios import step as part
from tests.test_spawn import call, step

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
        client, project_dir, mode="auto_edit", measure=None, teams_mode="manual", teams=rows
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
    pick = card(client, cid, "Which candidate")
    snap = client.get(f"/api/conversations/{cid}").json()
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
    assert pick["agent_id"] == lead["id"] and pick["question"].startswith("Web app: Try it:")
    answer(client, pick, pick["options"][0])
    ready = card(client, cid, "Ready for you")
    assert mine[ready["agent_id"]]["depth"] == 0, ready  # (the Orchestrator's)
    answer(client, ready, "Take in")
    snap = wait_run(client, cid, run_id, timeout=60)
    assert (project_dir / "a.py").exists()
    (row,) = [
        t for t in snap["conversation"]["teams"] if t["state"] and t["state"]["team"] == "Web app"
    ]
    assert (row["state"]["recipe"], row["state"]["status"]) == ("Try two", "in")


def test_ask_for_changes_opens_the_lead_again_and_its_candidates_again(
    make_client, wait_run, project_dir
):
    client, _model = make_client(
        {
            "Lead": [
                step(call("spawn_agent", {"role": "Web app lead", "task": "build a.py"}, "l1")),
                step(call("spawn_agent", {"role": "Web app lead", "task": "go on"}, "l2")),
                *MORE,
            ],
            "Web app lead": [
                step(call("spawn_agent", {"role": "Coder", "task": "write a.py"}, "c")),
                *MORE,
            ],
            "Web app lead 2": [
                step(call("spawn_agent", {"role": "Coder", "task": "write a.py again"}, "c2")),
                *MORE,
            ],
            **coders(5, 30),
            "Coder 3": [step(write("a.py", "y" * 3, id="w3")), text("again 3")],
            "Coder 4": [step(write("a.py", "y" * 9, id="w4")), text("again 4")],
        }
    )
    cid = led_candidates_chat(client, project_dir)
    run_id = sent(client, cid, "build the page")
    first = card(client, cid, "Which candidate")
    answer(client, first, first["options"][0])
    answer(client, card(client, cid, "Ready for you"), "Ask for changes: make it shorter")
    second = until(
        client,
        cid,
        lambda s: (
            asked(s) and "Which candidate" in asked(s)["question"] and asked(s)["id"] != first["id"]
        ),
        60,
    )
    again = asked(second)
    mine = agents(second, run_id)
    (lead_2,) = [a for a in mine.values() if a["name"] == "Web app lead 2"]
    assert again["agent_id"] == lead_2["id"]
    later = [a for a in mine.values() if a["name"] in ("Coder 3", "Coder 4")]
    assert len(later) == 2 and {a["parent_agent_id"] for a in later} == {lead_2["id"]}, later
    answer(client, again, "Coder 4")
    answer(client, card(client, cid, "Ready for you"), "Take in")
    wait_run(client, cid, run_id, timeout=60)
    assert (project_dir / "a.py").read_text(encoding="utf-8") == "y" * 9
