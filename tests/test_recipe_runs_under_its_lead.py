"""T1 (`k-tarif-lider`, plan `2026-12-13-tursuz-adim9-plan.md` §4): every recipe row is run by its
team's lead, never by the Orchestrator - one team in the chat too, and the team's lead switched off.
`lead_on` keeps its meaning for a team with no recipe only. Where the work goes does not change yet
(the turn's one copy, Ready for you: T2). The holdout: the chat's team-less /candidates entry, which
has no team and no lead, is still run by the Orchestrator (till T5)."""

from app.agent.chat_rows_mixin import LEAD_RUNS_RECIPE, NO_LEAD
from tests.test_candidates_chat import offered
from tests.test_chat_flow import text
from tests.test_chat_teams_scenarios import OWN, teams_of
from tests.test_claim_scenarios import write
from tests.test_recipe_run_scenarios import (
    by_call,
    manual,
    one_step,
    own_test,
    row,
)
from tests.test_spawn import begin, call, depths, led, spawn, step


def take_in(client, wait_run, cid, run_id):
    """The turn's end: the lead's work in the project - in these modules (take_in off) by 0.1.13's
    way in at the lead's end, no card asked (T2: no Ready for you)."""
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
    assert state["status"] == "done" and {ids["Web app lead"], ids["Coder"]} <= set(state["agents"])
    # The Orchestrator is told to open the lead, not the step's role.
    told = LEAD_RUNS_RECIPE.format(team="Web app", recipe="Just build", lead="Web app lead")
    assert told in offered(model)[0][1], offered(model)[0][1]
    # The lead is told the recipe it runs, one step after another - its instructions (k-tarif).
    (lead_task,) = [m for m in model.calls_of["Web app lead"][0] if m["role"] == "user"][:1]
    assert "Your team's recipe, your instructions for the work, one step after another" in str(
        lead_task["content"]
    )


def test_the_orchestrator_opening_a_steps_role_itself_opens_it_outside_the_recipe(
    make_client, wait_run, project_dir
):
    # (Until k-tarif refused: "Coder is not yours to open: ... open Web app lead". Now its own
    # agent, in no step of the row; the lead runs the recipe all the same.)
    script = led("Web app lead", spawn("Coder", "build a.py", "c1"))
    script["Lead"].insert(0, spawn("Coder", "look at the project first", "c0"))
    client, _model = make_client(
        {
            **script,
            "Coder": [text("looked")],
            "Coder 2": [step(write("a.py", "a\n")), text("built")],
        }
    )
    web = teams_of(client)["Web app"]
    cid, run_id = manual(client, project_dir, (web, one_step(client, "Just build", "Coder")))

    snap = take_in(client, wait_run, cid, run_id)
    opened = by_call(snap)[0]
    assert opened[0] == "succeeded" and "not yours to open" not in opened[1], opened
    assert depths(snap)["Coder"] == (1, "Lead")
    assert depths(snap)["Coder 2"] == (2, "Web app lead")
    ids = {a["name"]: a["id"] for a in snap["agents"]}
    state = row(snap)
    assert ids["Coder"] not in state["agents"]  # (the Orchestrator's own, not the row's)
    assert [p["agents"] for p in state["passes"]] == [[ids["Coder 2"]]]
    assert state["status"] == "done", state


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
    assert row(snap)["status"] == "done"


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
        mode="full_auto",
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
    assert coder["status"] == "cancelled" and "stopped" in coder["error"].lower()  # (G33: Stopped)
    # (No git here: its lead works in the project itself, T2 - the held write may land before the
    # Stop reaches it, released as it is; before, a recipe's copy hid that.)
    # After the Stop it is not told to open its lead: the recipe has ended in this turn, the chat's
    # door is its own again (T2).
    after = offered(model)[-1][1]
    assert "works by its Just build recipe" not in after, after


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
    assert row(snap)["status"] == "done", row(snap)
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
        mode="full_auto",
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
    assert row(snap)["status"] == "done", row(snap)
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
                text("refused once"),
            ],
            "Tester": [text("tested")],
        }
    )
    web = teams_of(client)["Web app"]
    cid, run_id = manual(client, project_dir, (web, one_step(client, "Just build", "Coder")))

    snap = wait_run(client, cid, run_id)
    judge, tester = by_call(snap)
    assert judge[0] == "failed" and "asked by KOLONİ itself" in judge[1], judge
    # (k-tarif: a role the recipe's step does not name is no longer refused for it)
    assert tester[0] == "succeeded", tester
    assert "not yours to open" not in judge[1] + tester[1]
