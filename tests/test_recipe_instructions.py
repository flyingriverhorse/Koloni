"""k-tarif: a recipe is its team lead's instructions - what no longer holds the work, and what
still does (the chat's teams, a step's count), with what the lead is told instead."""

from app.agent.chat_rows_mixin import LEAD_RUNS_RECIPE, LEADS_RUN, RECIPE_UNUSED, ROW_LEFT
from tests.test_chat_flow import text
from tests.test_chat_teams_scenarios import teams_of
from tests.test_claim_scenarios import write
from tests.test_recipe_run_scenarios import (
    LEAD,
    NONE,
    by_call,
    made,
    manual,
    one_step,
    own_test,
    row,
    strip,
)
from tests.test_recipes_scenarios import graph
from tests.test_recipes_scenarios import step as part
from tests.test_spawn import begin, call, spawn, step


def build_then_review(client):
    return made(
        client,
        "Build then review",
        graph(
            [
                part("build", "Build it", {"role": "Coder"}),
                part("review", "Code review", {"role": "Reviewer"}, done_when="no_findings"),
            ],
            [("start", "build"), ("build", "review"), ("review", "end")],
            loops=[{"from": "review", "to": "build", "rounds": 1}],
        ),
    )


def test_a_review_that_found_nothing_and_wrote_no_checked_line_passes_its_record_is_told(
    make_client, wait_run, project_dir
):
    # k-tarif (block 11): a review with no `Checked:` line was a blocking finding ("no pass") and
    # sent the recipe back along its loop. Now it is no finding: the lead reads its report and the
    # "What it did" line KOLONİ adds from its record, and judges - the recipe goes on.
    client, _model = make_client(
        {
            "Lead": [spawn(LEAD, "the user's message", "l1"), text("its lead reports")],
            LEAD: [
                spawn("Coder", "build greet.py", "c1"),
                spawn("Reviewer", "review it", "r1"),
                text("all done"),
            ],
            "Coder": [step(write("greet.py", "print('Hello')\n")), text("built")],
            "Reviewer": [
                step(call("read_file", {"path": "greet.py"}, "rd")),
                text("Looks fine.\n\nFindings: none"),
            ],
        }
    )
    web = teams_of(client)["Web app"]
    cid, run_id = manual(client, project_dir, (web, build_then_review(client)))
    snap = wait_run(client, cid, run_id)
    reviewer = next(a for a in snap["agents"] if a["role_name"] == "Reviewer")
    assert reviewer["findings"] == []
    assert strip(row(snap)) == [("build", "done", 0), ("review", "done", 0), ("end", "done", 0)]
    assert [a["role_name"] for a in snap["agents"]].count("Coder") == 1  # (not sent back)
    said = by_call(snap)[-1][1]  # (the lead's spawn of the Reviewer)
    assert "What it did" in said and "no pass" not in said, said


def test_a_leads_step_agents_do_not_use_up_the_limit_on_its_agents_of_no_step(
    make_client, wait_run, project_dir
):
    # (k-tarif: a lead's Coder at Build it counted against "sub-agents per turn" for its agents
    # the steps do not name, so in a longer recipe the freedom to open another role went.)
    client, _model = make_client(
        {
            "Lead": [spawn(LEAD, "the user's message", "l1"), text("its lead reports")],
            LEAD: [
                spawn("Coder", "build greet.py", "c1"),
                spawn("Debugger", "look at a flaky line", "x1"),
                spawn("Debugger", "look at another", "x2"),
                spawn("Reviewer", "review it", "r1"),
                text("all done"),
            ],
            "Coder": [step(write("greet.py", "print('Hello')\n")), text("built")],
            "Debugger": [text("looked")],
            "Reviewer": [text(NONE)],
        }
    )
    web = teams_of(client)["Web app"]
    own_test(client, project_dir)
    cid, run_id = begin(
        client,
        project_dir,
        mode="full_auto",
        spawn_approval="never",
        spawn_max_agents=1,
        teams_mode="manual",
        teams=[{"team_id": web["id"], "recipe_id": build_then_review(client)["id"]}],
    )
    snap = wait_run(client, cid, run_id)
    calls = by_call(snap)[1:]  # (the lead's)
    assert [status for status, _ in calls] == ["succeeded", "succeeded", "failed", "succeeded"]
    assert "limit of 1 sub-agents per agent" in calls[2][1], calls[2]
    assert row(snap)["status"] == "done", row(snap)


def test_beside_two_led_teams_the_chats_teams_still_hold_the_orchestrator_not_the_recipe(
    make_client, wait_run, project_dir
):
    # (k-tarif: no step door - the Orchestrator was held to the teams' leads while their recipes
    # ran. A role in no chosen team is still refused, by the chat's teams; a team's role it opens
    # itself opens, its own, in no team's row.)
    client, _model = make_client(
        {
            "Lead": [
                spawn("Data analyst", "look at the numbers", "a0"),
                spawn("Coder", "look first", "c0"),
                step(
                    call("spawn_agent", {"role": "Web app lead", "task": "the page"}, "l1"),
                    call("spawn_agent", {"role": "Docs lead", "task": "the words"}, "l2"),
                ),
                text("both done"),
            ],
            "Web app lead": [spawn("Coder", "build a.py", "c"), text("web done")],
            "Docs lead": [spawn("Docs writer", "write b.md", "d"), text("docs done")],
            "Coder": [text("looked")],
            "Coder 2": [step(write("a.py", "a\n")), text("built")],
            "Docs writer": [step(write("b.md", "b\n", id="w2")), text("written")],
        }
    )
    teams = teams_of(client)
    build, words = (
        one_step(client, "Just build", "Coder"),
        one_step(client, "Just write", "Docs writer"),
    )
    cid, run_id = manual(client, project_dir, (teams["Web app"], build), (teams["Docs"], words))
    snap = wait_run(client, cid, run_id)
    refused, opened = by_call(snap)[:2]
    assert refused[0] == "failed", refused
    assert (
        "the Data analyst role is neither in nor the lead of any of this chat's teams"
        in (refused[1])
    ), refused
    assert opened[0] == "succeeded", opened
    ids = {a["name"]: a["id"] for a in snap["agents"]}
    assert ids["Coder"] not in row(snap, 0)["agents"] + row(snap, 1)["agents"]
    assert [row(snap, 0)["status"], row(snap, 1)["status"]] == ["done", "done"]


# --- k-tarif-2: a chosen recipe the Orchestrator did not use is said so ------------------------


def koloni_lines(snap):
    return [m["content"] for m in snap["messages"] if m["role"] == "koloni"]


def test_the_orchestrator_doing_a_recipes_team_work_itself_leaves_a_line_of_koloni(
    make_client, wait_run, project_dir
):
    # (Seen live with a cheap model: "Use the team for this ... no UI review is needed: have a
    # Tester check it instead" - its own Coder and Tester, no lead, and the page said nothing.)
    client, model = make_client(
        {
            "Lead": [
                spawn("Coder", "add titleCase", "c1"),
                spawn("Tester", "check it", "t1"),
                text("done"),
            ],
            "Coder": [text("added")],
            "Tester": [text("fine")],
        }
    )
    web = teams_of(client)["Web app"]
    cid, run_id = manual(client, project_dir, (web, one_step(client, "Just build", "Coder")))
    snap = wait_run(client, cid, run_id)
    assert RECIPE_UNUSED.format(team="Web app", recipe="Just build", agents="Coder, Tester") in (
        koloni_lines(snap)
    ), koloni_lines(snap)
    assert snap["conversation"]["teams"][0]["state"] is None  # (no row of it ran)
    # What it was told: the work the team covers goes to its lead, the user's words on its steps
    # in the lead's task; its roles opened itself leave the recipe, said in its answer.
    told = next(
        t["function"]["description"]
        for t in model.tool_args[0]
        if t["function"]["name"] == "spawn_agent"
    )
    assert LEAD_RUNS_RECIPE.format(team="Web app", recipe="Just build", lead="Web app lead") in told


def test_a_team_default_recipe_unused_by_one_coder_of_the_orchestrators_is_said_too(
    make_client, wait_run, project_dir
):
    # ("A bug for the team: ... have the team look into it" - one Coder of its own, called "the team".)
    client, _model = make_client(
        {"Lead": [spawn("Coder", "fix it", "c1"), text("the team fixed it")], "Coder": [text("ok")]}
    )
    web = teams_of(client)["Web app"]
    own_test(client, project_dir)
    cid, run_id = begin(
        client,
        project_dir,
        mode="full_auto",
        spawn_approval="never",
        teams_mode="manual",
        teams=[{"team_id": web["id"]}],  # (its default recipe: Feature)
    )
    snap = wait_run(client, cid, run_id)
    assert RECIPE_UNUSED.format(team="Web app", recipe="Feature", agents="Coder") in koloni_lines(
        snap
    ), koloni_lines(snap)


def test_a_recipe_its_lead_ran_leaves_no_such_line(make_client, wait_run, project_dir):
    client, _model = make_client(
        {
            "Lead": [spawn(LEAD, "the user's message", "l1"), text("its lead reports")],
            LEAD: [spawn("Coder", "build", "c1"), text("built")],
            "Coder": [text("built")],
        }
    )
    web = teams_of(client)["Web app"]
    cid, run_id = manual(client, project_dir, (web, one_step(client, "Just build", "Coder")))
    snap = wait_run(client, cid, run_id)
    assert not [one for one in koloni_lines(snap) if "was not used" in one], koloni_lines(snap)
    assert row(snap)["status"] == "done"


def test_the_texts_that_carry_the_recipe_to_the_orchestrator():
    told = LEAD_RUNS_RECIPE.format(team="Web app", recipe="Feature", lead="Web app lead")
    assert told.startswith(
        "the Web app team works by its Feature recipe: open Web app lead with the user's message"
    )
    assert "the lead leaves a step out, not you" in told
    assert "Opening the Web app team's roles yourself leaves the recipe" in told
    assert "say in your answer that the Feature recipe was not used, and why" in told
    assert ROW_LEFT.endswith("Say this in your answer to the user.")


def test_the_orchestrator_reads_where_the_recipe_is_first_and_its_lead_says_it_takes_the_work(
    make_client, wait_run, project_dir
):
    # (k-tarif-2: the lead's line in the list of roles said it ran stages "beside another team",
    # and "Now:" came after the whole list - a cheap model opened the team's roles.)
    from app.teams.roles import LEAD_DESCRIPTION

    client, model = make_client({"Lead": [text("nothing to do")]})
    web = teams_of(client)["Web app"]
    cid, run_id = manual(client, project_dir, (web, one_step(client, "Just build", "Coder")))
    wait_run(client, cid, run_id)
    told = next(
        t["function"]["description"]
        for t in model.tool_args[0]
        if t["function"]["name"] == "spawn_agent"
    )
    now = "Now: " + LEAD_RUNS_RECIPE.format(team="Web app", recipe="Just build", lead=LEAD)
    assert told.startswith(now), told
    assert f"{LEAD} — {LEAD_DESCRIPTION}" in told, told


def test_a_coder_the_user_declined_writes_no_such_line(make_client, wait_run, project_dir):
    from tests.keyed import OWN
    from tests.test_agent_writes import wait_status

    client, _model = make_client(
        {"Lead": [spawn("Coder", "fix it", "c1"), text("understood")], "Coder": [text("ok")]}
    )
    web = teams_of(client)["Web app"]
    own_test(client, project_dir)
    cid, run_id = begin(
        client,
        project_dir,
        mode="full_auto",
        spawn_approval="always",
        teams_mode="manual",
        teams=[{"team_id": web["id"]}],
    )
    snap = wait_status(client, cid, "waiting_approval")
    coder = next(a for a in snap["agents"] if a["name"] == "Coder")
    assert client.post(f"/api/agents/{coder['id']}/reject", headers=OWN).status_code == 200
    snap = wait_run(client, cid, run_id)
    assert next(a for a in snap["agents"] if a["name"] == "Coder")["status"] == "rejected"
    assert not [one for one in koloni_lines(snap) if "was not used" in one], koloni_lines(snap)


def test_the_answer_its_lead_ran_the_recipe_in_with_a_reviewer_of_its_own_writes_no_line(
    make_client, wait_run, project_dir
):
    client, _model = make_client(
        {
            "Lead": [
                spawn(LEAD, "the user's message", "l1"),
                spawn("Reviewer", "a look of my own", "r1"),
                text("its lead reports"),
            ],
            LEAD: [spawn("Coder", "build", "c1"), text("built")],
            "Coder": [text("built")],
            "Reviewer": [text(NONE)],
        }
    )
    web = teams_of(client)["Web app"]
    cid, run_id = manual(client, project_dir, (web, one_step(client, "Just build", "Coder")))
    snap = wait_run(client, cid, run_id)
    assert next(a for a in snap["agents"] if a["name"] == "Reviewer")["status"] == "completed"
    assert not [one for one in koloni_lines(snap) if "was not used" in one], koloni_lines(snap)


def test_a_team_on_no_recipe_writes_no_such_line(make_client, wait_run, project_dir):
    # (The user's way to silence it for a chat of small changes: its default Feature is not used.)
    client, _model = make_client(
        {"Lead": [spawn("Coder", "fix the typo", "c1"), text("fixed")], "Coder": [text("ok")]}
    )
    web = teams_of(client)["Web app"]
    own_test(client, project_dir)
    cid, run_id = begin(
        client,
        project_dir,
        mode="full_auto",
        spawn_approval="never",
        teams_mode="manual",
        teams=[{"team_id": web["id"], "no_recipe": True}],
    )
    snap = wait_run(client, cid, run_id)
    assert next(a for a in snap["agents"] if a["name"] == "Coder")["status"] == "completed"
    assert not [one for one in koloni_lines(snap) if "was not used" in one], koloni_lines(snap)


def test_beside_two_led_teams_the_line_names_the_team_whose_roles_it_opened_itself(
    make_client, wait_run, project_dir
):
    client, model = make_client(
        {
            "Lead": [
                spawn(LEAD, "the page", "l1"),
                spawn("Docs writer", "a line in the README", "d1"),
                text("both done"),
                text("both done"),  # (told once that it did not open the Docs team: `_left_to_do`)
            ],
            LEAD: [spawn("Coder", "build a.py", "c"), text("web done")],
            "Coder": [step(write("a.py", "a\n")), text("built")],
            "Docs writer": [text("written")],
        }
    )
    teams = teams_of(client)
    build, words = (
        one_step(client, "Just build", "Coder"),
        one_step(client, "Just write", "Docs writer"),
    )
    cid, run_id = manual(client, project_dir, (teams["Web app"], build), (teams["Docs"], words))
    snap = wait_run(client, cid, run_id)
    lines = [one for one in koloni_lines(snap) if "was not used" in one]
    assert lines == [
        RECIPE_UNUSED.format(team="Docs", recipe="Just write", agents="Docs writer")
    ], (snap["runs"][0]["error"], koloni_lines(snap))
    # (Beside it, KOLONİ's line of a team whose lead was not opened: the two say different things.)
    assert "Docs was not opened in this answer." in koloni_lines(snap), koloni_lines(snap)
    # (What it was told of two led teams: a lead's recipe, and its own opening of a team's roles.)
    told = next(
        t["function"]["description"]
        for t in model.tool_args[0]
        if t["function"]["name"] == "spawn_agent"
    )
    assert told.startswith("Now: " + LEADS_RUN.format(leads="Web app lead, Docs lead")), told
