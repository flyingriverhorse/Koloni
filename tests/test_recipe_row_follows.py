"""k-tarif-3: a recipe's row tells the truth when its lead leaves the drawn order. A role of a later
step moves the row on to that step - the steps passed over skipped, "not run as a step" - and a
lead that reported has reached the row's end: done, with what it left out in its why. (Seen live
with a cheap model: the Coder built the page, and the strip said "Build it was not run as a step";
a lead that knowingly left a step out and reported was "stopped", "ended before its end".)"""

from app.agent.chat_rows_mixin import LEAD_OPENS, ROW_DONE, ROW_LEFT
from app.teams.team import quoted
from app.toolbox.tools import spawn_schema
from tests.test_chat_flow import text
from tests.test_chat_teams_scenarios import teams_of
from tests.test_claim_scenarios import write
from tests.test_recipe_run_scenarios import LEAD, NONE, by_call, made, manual, one_step, row, strip
from tests.test_recipes_scenarios import graph
from tests.test_recipes_scenarios import step as part
from tests.test_spawn import call, spawn, step

REPORT = "Built and checked: the user wanted no UI review, a Tester checked it instead."


def feature(client):
    """The ready Feature's shape: Write the spec [Ask the Orchestrator] → Build it → UI review →
    Report."""
    return made(
        client,
        "Feature here",
        graph(
            [
                part("spec", "Write the spec", {"role": "Spec writer"}, ask_me=True),
                part("build", "Build it", {"role": "Coder"}),
                part("ui", "UI review", {"role": "UI designer"}, done_when="no_findings"),
            ],
            [("start", "spec"), ("spec", "build"), ("build", "ui"), ("ui", "end")],
        ),
    )


def passes(snap):
    names = {a["id"]: a["name"] for a in snap["agents"]}
    return [(p["part"], [names[a] for a in p["agents"]]) for p in row(snap)["passes"]]


def test_a_lead_that_left_a_step_out_and_reported_ends_the_row_done(
    make_client, wait_run, project_dir
):
    # Live shape 1: "no UI review is needed: have a Tester check it instead" - Spec writer, Coder, a
    # Tester the recipe does not name, and the lead's report. The row was "stopped", its why "Web
    # app lead ended before its end: UI review was not run as a step", Report "next".
    client, _model = make_client(
        {
            "Lead": [spawn(LEAD, "the user's message", "l1"), text("Fine."), text("done")],
            LEAD: [
                spawn("Spec writer", "write the spec", "s1"),
                spawn("Coder", "build it", "c1"),
                spawn("Tester", "check it in place of the UI review", "t1"),
                *[text(REPORT)] * 3,  # (told twice what the recipe has left: `_left_to_do`)
            ],
            "Spec writer": [text("the spec")],
            "Coder": [step(write("a.py", "a\n")), text("built")],
            "Tester": [text("it works")],
        }
    )
    cid, run_id = manual(client, project_dir, (teams_of(client)["Web app"], feature(client)))
    snap = wait_run(client, cid, run_id)
    state = row(snap)
    # (k-soru-2: its spec step is marked Ask the Orchestrator - the lead went past it unasked)
    why = "Write the spec: the Orchestrator was not asked; UI review was not run as a step"
    assert (state["status"], state["why"]) == ("done", why), state
    assert strip(state) == [
        ("spec", "done", 0),
        ("build", "done", 0),
        ("ui", "skipped", 0),
        ("end", "done", 0),
    ]
    tester = next(a for a in snap["agents"] if a["name"] == "Tester")
    assert tester["id"] in state["agents"]  # (the row's, in no step)
    assert passes(snap) == [("spec", ["Spec writer"]), ("build", ["Coder"])]
    # What the Orchestrator hears beside the lead's report: it finished, with the step left out.
    (opened,) = [t for t in snap["tool_calls"] if t["provider_call_id"] == "l1"]
    said = ROW_DONE.format(why=quoted(why))
    assert said in opened["result"], opened["result"]
    assert "ended before its end" not in opened["result"]


def test_a_later_steps_role_moves_the_row_on_its_build_done(make_client, wait_run, project_dir):
    # Live shape 2: "No need to write a spec ... have a Tester check it where the recipe would have
    # a UI review" - the lead opened the Coder first. The Coder built it, and the strip said "Write
    # the spec and Build it and UI review were not run as steps".
    client, _model = make_client(
        {
            "Lead": [spawn(LEAD, "the user's message", "l1"), text("done")],
            LEAD: [
                spawn("Coder", "build it", "c1"),
                spawn("Tester", "check it", "t1"),
                *[text(REPORT)] * 3,
            ],
            "Coder": [step(write("a.py", "a\n")), text("built")],
            "Tester": [text("it works")],
        }
    )
    cid, run_id = manual(client, project_dir, (teams_of(client)["Web app"], feature(client)))
    snap = wait_run(client, cid, run_id)
    state = row(snap)
    assert state["status"] == "done", state
    assert state["why"] == (
        "Write the spec (the Orchestrator was not asked) and UI review were not run as steps"
    ), state["why"]
    assert strip(state) == [
        ("spec", "skipped", 0),
        ("build", "done", 0),
        ("ui", "skipped", 0),
        ("end", "done", 0),
    ]
    assert passes(snap) == [("build", ["Coder"])]
    assert snap["questions"] == []  # (the passed-over Ask the Orchestrator: no card)


def test_a_lead_that_ends_with_no_report_still_ended_before_its_end(
    make_client, wait_run, project_dir
):
    client, _model = make_client(
        {
            "Lead": [spawn(LEAD, "the user's message", "l1"), text("done")],
            LEAD: [spawn("Coder", "build it", "c1"), text(""), text(""), text("")],
            "Coder": [step(write("a.py", "a\n")), text("built")],
        }
    )
    cid, run_id = manual(client, project_dir, (teams_of(client)["Web app"], feature(client)))
    snap = wait_run(client, cid, run_id)
    state = row(snap)
    lead = next(a for a in snap["agents"] if a["name"] == LEAD)
    assert not (lead["report"] or "").strip(), lead
    assert state["status"] == "stopped", state
    assert state["why"].startswith(f"{LEAD} ended before its end: Write the spec"), state["why"]
    assert [s["state"] for s in state["steps"]] == ["skipped", "done", "skipped", "next"]
    # (KOLONİ's record of a stopped row goes to the Orchestrator beside the lead's report.)
    (opened,) = [t for t in snap["tool_calls"] if t["provider_call_id"] == "l1"]
    assert ROW_LEFT.format(why=quoted(state["why"])) in opened["result"], opened["result"]


def test_a_role_of_two_later_steps_takes_the_nearest_and_an_earlier_ones_is_off_step(
    make_client, wait_run, project_dir
):
    client, _model = make_client(
        {
            "Lead": [spawn(LEAD, "the user's message", "l1"), text("done")],
            LEAD: [
                spawn("Coder", "build it", "c1"),
                spawn("Reviewer", "review it", "r1"),
                spawn("Debugger", "a look after all", "d1"),  # (an earlier step's: no step)
                spawn("Coder", "polish it", "c2"),
                text("done"),
            ],
            "Coder": [step(write("a.py", "a\n")), text("built")],
            "Coder 2": [text("polished")],
            "Reviewer": [text(NONE)],
            "Debugger": [text("looked")],
        }
    )
    drawn = graph(
        [
            part("look", "Look first", {"role": "Debugger"}),
            part("build", "Build it", {"role": "Coder"}),
            part("review", "Review it", {"role": "Reviewer"}, done_when="no_findings"),
            part("polish", "Polish it", {"role": "Coder"}),
        ],
        [("start", "look"), ("look", "build"), ("build", "review"), ("review", "polish")]
        + [("polish", "end")],
    )
    cid, run_id = manual(
        client, project_dir, (teams_of(client)["Web app"], made(client, "Four", drawn))
    )
    snap = wait_run(client, cid, run_id)
    state = row(snap)
    assert passes(snap) == [
        ("build", ["Coder"]),
        ("review", ["Reviewer"]),
        ("polish", ["Coder 2"]),
    ], state
    looked = next(a for a in snap["agents"] if a["name"] == "Debugger")
    assert looked["id"] in state["agents"]  # (the row's, in no step: it did not go back)
    assert [s["state"] for s in state["steps"]] == ["skipped", "done", "done", "done", "done"]
    assert (state["status"], state["why"]) == (
        "done",
        "Look first (Debugger worked outside it) was not run as a step",
    )


def test_a_later_steps_drawn_count_still_refuses(make_client, wait_run, project_dir):
    client, _model = make_client(
        {
            "Lead": [spawn(LEAD, "the user's message", "l1"), text("done")],
            LEAD: [
                step(
                    call("spawn_agent", {"role": "Reviewer", "task": "review a"}, "r1"),
                    call("spawn_agent", {"role": "Reviewer", "task": "review b"}, "r2"),
                ),
                text("done"),
            ],
            "Reviewer": [text(NONE)],
            "Reviewer 2": [text(NONE)],
        }
    )
    drawn = graph(
        [
            part("build", "Build it", {"role": "Coder"}),
            part("review", "Review it", {"role": "Reviewer"}, done_when="no_findings"),
        ],
        [("start", "build"), ("build", "review"), ("review", "end")],
    )
    cid, run_id = manual(
        client, project_dir, (teams_of(client)["Web app"], made(client, "Two", drawn))
    )
    snap = wait_run(client, cid, run_id)
    calls = sorted(by_call(snap)[1:])  # (the lead's two, in one reply: in no order)
    assert [status for status, _ in calls] == ["failed", "succeeded"], calls
    assert "draws 1 agent, and has them" in calls[0][1], calls[0]
    state = row(snap)
    assert [s["state"] for s in state["steps"]] == ["skipped", "done", "done"], state
    assert (state["status"], state["why"]) == ("done", "Build it was not run as a step")


# --- E: the Orchestrator's list of roles marks a chosen team's, its lead running its recipe ------


def spawn_told(model, at=0):
    return next(
        t["function"]["description"]
        for t in model.tool_args[at]
        if t["function"]["name"] == "spawn_agent"
    )


def test_the_orchestrators_list_marks_a_recipe_teams_roles_as_its_leads(
    make_client, wait_run, project_dir
):
    client, model = make_client({"Lead": [text("nothing to do")]})
    web = teams_of(client)["Web app"]
    cid, run_id = manual(client, project_dir, (web, one_step(client, "Just build", "Coder")))
    wait_run(client, cid, run_id)
    told = spawn_told(model)
    mark = LEAD_OPENS.format(teams="Web app's")
    assert f"- Coder — Writes and changes code.{mark}\n" in told, told
    lines = [one for one in told.split("\n") if one.startswith("- ")]
    assert not [one for one in lines if one.startswith(f"- {LEAD} ") and mark in one], lines


def test_no_mark_where_no_lead_runs_a_recipe_and_the_list_is_as_before(
    make_client, wait_run, project_dir
):
    from app.db.models import Role
    from app.teams.roles import list_roles
    from tests.test_spawn import begin

    client, model = make_client({"Lead": [text("nothing to do")]})
    web = teams_of(client)["Web app"]
    cid, run_id = begin(
        client,
        project_dir,
        mode="full_auto",
        spawn_approval="never",
        teams_mode="manual",
        teams=[{"team_id": web["id"], "no_recipe": True}],
    )
    wait_run(client, cid, run_id)
    told = spawn_told(model)
    assert "its lead opens it" not in told, told
    # (spawn_schema with no marks is what it was, byte for byte.)
    with client.app.state.session_factory() as session:
        roles: list[Role] = list_roles(session)
        assert spawn_schema(roles) == spawn_schema(roles, (), {}) == spawn_schema(roles, (), None)


def test_a_role_in_two_led_teams_names_both_teams(make_client, wait_run, project_dir):
    from app.agent.chat_rows_mixin import LEADS_OPEN

    client, model = make_client({"Lead": [text("nothing to do")]})
    teams = teams_of(client)
    cid, run_id = manual(
        client,
        project_dir,
        (teams["Web app"], one_step(client, "Just build", "Coder")),
        (teams["Quality"], one_step(client, "Just test", "Tester")),
    )
    wait_run(client, cid, run_id)
    lines = {
        one.split(" — ")[0][2:]: one
        for one in spawn_told(model).split("\n")
        if one.startswith("- ")
    }
    assert lines["Tester"].endswith(LEADS_OPEN.format(teams="Web app's and Quality's")), lines
    assert lines["Coder"].endswith(LEAD_OPENS.format(teams="Web app's")), lines
    assert lines["Security reviewer"].endswith(LEAD_OPENS.format(teams="Quality's")), lines


def test_an_expert_opened_where_learn_was_passed_stays_learns_kind_of_work():
    # (The ready Integration: Learn the team's experts whose guide is old → Plan → every expert
    # checks the plan → Build. With every guide fresh, Learn is passed: an expert its lead opens to
    # learn at Plan stays the row's agent in no step - not Check's, which would leave Plan skipped
    # under the Planner that comes next.)
    from app.shapes.schemas import RecipeGraph
    from app.teams import recipe_moves, recipe_run
    from tests.test_experts_work_scenarios import EXPERTS

    experts = [("Pay expert",), ("Users expert",)]

    def slots(step):
        return [] if step.id == "learn" else experts if step.id == "check" else [(step.who.role,)]

    drawn = RecipeGraph.model_validate(EXPERTS)
    state = recipe_run.begin(drawn, "r", "Integration", slots)
    assert state["at"] == "plan"
    assert recipe_moves.later(state, "Pay expert") is None
    assert recipe_moves.later(state, "Coder") == "build"  # (a later step's own role moves it)
    stale = recipe_run.begin(
        drawn, "r", "Integration", lambda s: [("Pay expert",)] if s.id == "learn" else slots(s)
    )
    assert stale["at"] == "learn"  # (an expert whose guide is fresh, at Learn: Learn's too)
    assert recipe_moves.later(stale, "Users expert") is None
