"""T1 (`k-tarif-lider`, plan `2026-12-13-tursuz-adim9-plan.md` §4): every recipe row is run by its
team's lead, never by the Orchestrator - one team in the chat too, and the team's lead switched off.
`lead_on` keeps its meaning for a team with no recipe only. Where the work goes does not change yet
(the turn's one copy, Ready for you: T2). The holdout: the chat's team-less /candidates entry, which
has no team and no lead, is still run by the Orchestrator (till T5)."""

import pytest

from app.agent.chat_rows_mixin import LEAD_RUNS_RECIPE, NO_LEAD, STEP_TO_LEAD
from tests.test_candidates_chat import chat, coders, drawn, offered, sent, ways
from tests.test_chat_flow import text
from tests.test_chat_teams_scenarios import OWN, teams_of
from tests.test_claim_scenarios import write
from tests.test_parallel import until
from tests.test_recipe_run_scenarios import (
    answer,
    asked,
    by_call,
    manual,
    one_step,
    own_test,
    row,
)
from tests.test_spawn import begin, call, spawn, step

READY = "Ready for you"


def led(lead, *steps):
    """A scripted chat of one team run by its lead (`lead`, its agent's name): the Orchestrator
    opens the lead and answers; the lead opens `steps` (each a spawn step) in order, then reports."""
    return {
        "Lead": [spawn(lead, "the user's message", "l1"), text("its lead reports")],
        lead: [*steps, text("at its end")],
    }


def depths(snap):
    """Each agent by its name: (its depth, the name of its opener)."""
    names = {a["id"]: a["name"] for a in snap["agents"]}
    return {a["name"]: (a["depth"], names.get(a["parent_agent_id"])) for a in snap["agents"]}


def take_in(client, wait_run, cid, run_id):
    snap = until(client, cid, lambda s: asked(s) and READY in asked(s)["question"])
    answer(client, asked(snap), "Take in")
    return wait_run(client, cid, run_id)


def lead_off(client, team):
    changed = client.patch(f"/api/teams/{team['id']}", json={"lead_on": False}, headers=OWN)
    assert changed.status_code == 200 and changed.json()["lead_on"] is False, changed.text


def test_one_team_recipe_is_run_by_its_lead_not_the_orchestrator(
    make_client, wait_run, project_dir
):
    client, model = make_client(
        {
            **led("Web app lead", spawn("Coder", "build a.py", "c1")),
            "Coder": [step(write("a.py", "a\n")), text("built")],
        }
    )
    web = teams_of(client)["Web app"]
    cid, run_id = manual(client, project_dir, (web, one_step(client, "Just build", "Coder")))

    snap = take_in(client, wait_run, cid, run_id)
    assert (project_dir / "a.py").read_text(encoding="utf-8") == "a\n"
    assert depths(snap)["Web app lead"] == (1, "Lead")
    assert depths(snap)["Coder"] == (2, "Web app lead")
    state = row(snap)
    ids = {a["name"]: a["id"] for a in snap["agents"]}
    assert state["status"] == "in" and {ids["Web app lead"], ids["Coder"]} <= set(state["agents"])
    # The Orchestrator is told to open the lead, not the step's role.
    told = LEAD_RUNS_RECIPE.format(team="Web app", recipe="Just build", lead="Web app lead")
    assert told in offered(model)[0][1], offered(model)[0][1]
    # The lead is told the recipe it runs, one step after another.
    (lead_task,) = [m for m in model.calls_of["Web app lead"][0] if m["role"] == "user"][:1]
    assert "Your team's recipe, which KOLONİ keeps you to one step after another" in str(
        lead_task["content"]
    )


def test_the_orchestrator_opening_a_steps_role_is_refused_with_open_its_lead(
    make_client, wait_run, project_dir
):
    script = led("Web app lead", spawn("Coder", "build a.py", "c1"))
    script["Lead"].insert(0, spawn("Coder", "build a.py", "c0"))
    client, _model = make_client({**script, "Coder": [step(write("a.py", "a\n")), text("built")]})
    web = teams_of(client)["Web app"]
    cid, run_id = manual(client, project_dir, (web, one_step(client, "Just build", "Coder")))

    snap = take_in(client, wait_run, cid, run_id)
    refused = by_call(snap)[0]
    assert refused[0] == "failed", refused
    assert (
        STEP_TO_LEAD.format(role="Coder", team="Web app", recipe="Just build", lead="Web app lead")
        in refused[1]
    ), refused
    assert depths(snap)["Coder"] == (2, "Web app lead")


def test_a_team_with_its_lead_off_runs_its_recipe_under_its_lead(
    make_client, wait_run, project_dir
):
    client, _model = make_client(
        {
            **led("Web app lead", spawn("Coder", "build a.py", "c1")),
            "Coder": [step(write("a.py", "a\n")), text("built")],
        }
    )
    web = teams_of(client)["Web app"]
    lead_off(client, web)
    cid, run_id = manual(client, project_dir, (web, one_step(client, "Just build", "Coder")))

    snap = take_in(client, wait_run, cid, run_id)
    assert depths(snap)["Web app lead"] == (1, "Lead")
    assert depths(snap)["Coder"] == (2, "Web app lead")
    assert row(snap)["status"] == "in"


def test_a_team_with_no_recipe_and_lead_off_is_run_as_before(make_client, wait_run, project_dir):
    client, _model = make_client(
        {
            "Lead": [spawn("Coder", "build a.py", "c1"), text("done")],
            "Coder": [step(write("a.py", "a\n")), text("built")],
        }
    )
    teams = teams_of(client)
    lead_off(client, teams["Web app"])
    cid, run_id = begin(
        client,
        project_dir,
        mode="auto_edit",
        spawn_approval="never",
        teams_mode="manual",
        teams=[{"team_id": teams["Web app"]["id"], "no_recipe": True}],
    )

    snap = wait_run(client, cid, run_id)
    assert by_call(snap)[0][0] == "succeeded", by_call(snap)
    assert depths(snap)["Coder"] == (1, "Lead")
    assert "Web app lead" not in depths(snap)
    assert (project_dir / "a.py").exists()


def test_step_agents_under_a_lead_may_open_helpers(make_client, wait_run, project_dir):
    # The levels are counted from the team's lead (`_level`): at the chat's default of 2, the
    # step's Coder opens a helper, and a helper's helper is refused.
    client, _model = make_client(
        {
            **led("Web app lead", spawn("Coder", "build", "c")),
            "Coder": [spawn("Coder", "help", "h1"), text("built")],
            "Coder 2": [spawn("Coder", "help more", "h2"), text("helped")],
        }
    )
    web = teams_of(client)["Web app"]
    cid, run_id = manual(client, project_dir, (web, one_step(client, "Just build", "Coder")))

    snap = wait_run(client, cid, run_id)
    assert depths(snap)["Coder"] == (2, "Web app lead")
    assert depths(snap)["Coder 2"] == (3, "Coder")
    assert "Coder 3" not in depths(snap)
    helped = next(t for t in snap["tool_calls"] if t["provider_call_id"] == "h2")
    assert helped["status"] == "failed" and "depth limit" in helped["result"]


@pytest.mark.skip(reason="T5: /candidates opens ordinary agents; Plan first's is the holdout")
def test_chat_candidates_with_no_team_still_run_by_the_orchestrator(
    make_client, wait_run, project_dir
):
    # The holdout (till T5): a /candidates message in a chat of one team is the Orchestrator's to
    # run - its entry has no team and no lead - and the next message is the team lead's again.
    client, _model = make_client(
        {
            "Web app lead": [spawn("Spec writer", "the spec", "s1"), text("at its end")],
            "Lead": [
                step(ways(2)),
                text("tried"),
                spawn("Web app lead", "write the spec", "l1"),
                text("its lead reports"),
            ],
            **coders(5, 30),
            "Spec writer": [step(write("spec.md", "the spec\n", id="ws")), text("written")],
        }
    )
    web = teams_of(client)["Web app"]["id"]
    spec = one_step(client, "Spec it", "Spec writer")
    cid = chat(
        client, project_dir, teams_mode="manual", teams=[{"team_id": web, "recipe_id": spec["id"]}]
    )
    first = sent(client, cid, wish={"kind": "candidates", "most": 2})
    snap = wait_run(client, cid, first, timeout=90)
    assert drawn(snap, first)["status"] == "in"
    assert (depths(snap)["Coder"], depths(snap)["Coder 2"]) == ((1, "Lead"), (1, "Lead"))
    assert "Web app lead" not in depths(snap)

    second = sent(client, cid, "write the spec")
    snap = wait_run(client, cid, second, timeout=60)
    mine = {a["name"]: a for a in snap["agents"] if a["run_id"] == second}
    assert mine["Web app lead"]["depth"] == 1
    assert depths(snap)["Spec writer"] == (2, "Web app lead")
    (row_now,) = snap["conversation"]["teams"]
    assert (row_now["state"]["run_id"], row_now["state"]["recipe"]) == (second, "Spec it")


def test_stop_on_the_team_stops_its_lead_and_its_step(make_client, wait_run, project_dir, gate):
    client, model = make_client(
        {
            **led("Web app lead", spawn("Coder", "build a.py", "c1")),
            "Coder": [gate.step(step(write("a.py", "a\n"))), text("never said")],
        }
    )
    web = teams_of(client)["Web app"]
    cid, run_id = manual(client, project_dir, (web, one_step(client, "Just build", "Coder")))
    gate.wait_partial()
    assert (
        client.post(f"/api/conversations/{cid}/teams/{web['id']}/stop", headers=OWN).status_code
        == 200
    )
    gate.release()

    snap = wait_run(client, cid, run_id)
    assert (row(snap)["status"], row(snap)["why"]) == ("stopped", "Stopped by you")
    coder = next(a for a in snap["agents"] if a["name"] == "Coder")
    assert coder["status"] == "failed" and "stopped" in coder["error"].lower()
    assert not (project_dir / "a.py").exists()
    # After the Stop the Orchestrator hears where the recipe is, not "open its lead".
    after = offered(model)[-1][1]
    assert "is stopped" in after and "works by its Just build recipe" not in after, after


def test_a_recipe_of_a_team_with_no_lead_is_refused_with_open_it_on_the_agents_page(
    make_client, wait_run, project_dir
):
    # (No team is made without its lead - the Agents page and migration 0073 make one - so this is
    # a team whose lead went missing: the Orchestrator does not run its recipe in the lead's place.)
    from app.db.models import Team

    client, _model = make_client({"Lead": [spawn("Coder", "build a.py", "c1"), text("refused")]})
    web = teams_of(client)["Web app"]
    with client.app.state.session_factory() as session:
        session.get_one(Team, web["id"]).lead_role_id = None
        session.commit()
    cid, run_id = manual(client, project_dir, (web, one_step(client, "Just build", "Coder")))

    snap = wait_run(client, cid, run_id)
    (refused,) = by_call(snap)
    assert refused[0] == "failed" and NO_LEAD.format(team="Web app") in refused[1], refused
    assert not (project_dir / "a.py").exists()


def test_a_lead_opened_with_spawn_agents_default_runs_its_recipe_to_its_end(
    make_client, wait_run, project_dir
):
    # As a model opens it - `background` left out (`tests/fakes.waited`: None is the default) -
    # the lead of a recipe is still waited for: its row reaches Ready for you, not stopped at the
    # answer's end.
    opened = {"role": "Web app lead", "task": "the user's message", "background": None}
    client, _model = make_client(
        {
            "Lead": [step(call("spawn_agent", opened, "l1")), text("its lead reports")],
            "Web app lead": [spawn("Coder", "build a.py", "c1"), text("at its end")],
            "Coder": [step(write("a.py", "a\n")), text("built")],
        }
    )
    web = teams_of(client)["Web app"]
    cid, run_id = manual(client, project_dir, (web, one_step(client, "Just build", "Coder")))

    snap = take_in(client, wait_run, cid, run_id)
    assert row(snap)["status"] == "in", row(snap)
    assert (project_dir / "a.py").read_text(encoding="utf-8") == "a\n"


def test_a_role_the_users_message_names_still_opens_in_a_one_team_recipe_chat(
    make_client, wait_run, project_dir
):
    # As before T1: the user's own names pass the door - its lead runs only the recipe.
    client, _model = make_client(
        {"Lead": [spawn("Tester", "look at a.py", "t1"), text("looked")], "Tester": [text("fine")]}
    )
    web, recipe = teams_of(client)["Web app"], one_step(client, "Just build", "Coder")
    own_test(client, project_dir)
    cid, run_id = begin(
        client,
        project_dir,
        mode="auto_edit",
        content="have the Tester look at a.py",
        spawn_approval="never",
        teams_mode="manual",
        teams=[{"team_id": web["id"], "recipe_id": recipe["id"]}],
    )

    snap = wait_run(client, cid, run_id)
    assert by_call(snap)[0][0] == "succeeded", by_call(snap)
    assert depths(snap)["Tester"] == (1, "Lead")
    assert "not yours to open" not in str(by_call(snap))


def test_after_its_recipe_ended_the_orchestrator_opens_a_team_role_as_with_no_recipe(
    make_client, wait_run, project_dir
):
    script = led("Web app lead", spawn("Coder", "build a.py", "c1"))
    script["Lead"].insert(1, spawn("Tester", "a small follow-up", "t9"))
    client, _model = make_client(
        {
            **script,
            "Coder": [step(write("a.py", "a\n")), text("built")],
            "Tester": [text("followed up")],
        }
    )
    web = teams_of(client)["Web app"]
    cid, run_id = manual(client, project_dir, (web, one_step(client, "Just build", "Coder")))

    snap = take_in(client, wait_run, cid, run_id)
    assert row(snap)["status"] == "in", row(snap)
    follow = next(t for t in snap["tool_calls"] if t["provider_call_id"] == "t9")
    assert follow["status"] == "succeeded", follow["result"]
    assert depths(snap)["Tester"] == (1, "Lead")


def test_a_refusal_that_is_no_step_of_the_recipe_keeps_its_own_words(
    make_client, wait_run, project_dir
):
    client, _model = make_client(
        {
            "Lead": [
                spawn("Judge", "compare", "j1"),
                spawn("Tester", "test it", "t1"),
                text("refused twice"),
            ]
        }
    )
    web = teams_of(client)["Web app"]
    cid, run_id = manual(client, project_dir, (web, one_step(client, "Just build", "Coder")))

    snap = wait_run(client, cid, run_id)
    judge, tester = by_call(snap)
    assert judge[0] == "failed" and "asked by KOLONİ itself" in judge[1], judge
    assert tester[0] == "failed" and "not one of its roles now" in tester[1], tester
    assert "not yours to open" not in judge[1] + tester[1]
