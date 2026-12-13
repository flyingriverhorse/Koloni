"""A ready recipe deleted from the Recipes tab (as one of the user's is): the Orchestrator is no
longer offered it, and a chat that ran by it still opens with what ran - each turn keeps its own
copy of the recipe's steps. Deleting, bringing back and the catalogue are in
`test_recipes_scenarios`; a recipe deleted mid-run is
`test_recipe_run_scenarios.test_a_recipe_deleted_mid_run_runs_on_as_it_started`."""

import json

import pytest

from tests.test_chat_flow import text
from tests.test_chat_teams_scenarios import OWN, pick, recipe
from tests.test_recipe_run_choices import EVERY_REVIEW, review_only, reviewers
from tests.test_recipe_run_scenarios import LEAD, row
from tests.test_spawn import begin, opens, spawn

pytestmark = pytest.mark.usefixtures("lead_runs_row")


def test_a_deleted_ready_recipe_is_not_offered_to_the_orchestrator(
    make_client, wait_run, project_dir
):
    client, model = make_client(
        [pick({"team": "Docs", "recipe": "Bugfix", "why": "a bug"}), text("done")]
    )
    bugfix = recipe(client, "Bugfix")
    assert client.delete(f"/api/recipes/{bugfix['id']}", headers=OWN).status_code == 204
    cid, run_id = begin(
        client, project_dir, mode="full_auto", spawn_approval="never", teams_mode="lead"
    )
    snap = wait_run(client, cid, run_id)
    (offered,) = [
        t["function"] for t in model.tool_args[0] if t["function"]["name"] == "pick_teams"
    ]
    named = offered["parameters"]["properties"]["teams"]["items"]["properties"]["recipe"]["enum"]
    assert "Feature" in named and "Bugfix" not in json.dumps(offered)
    ((status, said),) = [
        (t["status"], t["result"]) for t in snap["tool_calls"] if t["name"] == "pick_teams"
    ]
    assert status == "failed" and "Bugfix is not a recipe. Recipes: " in said, said
    assert "Bugfix" not in said.split("Recipes: ", 1)[1]


def test_an_old_chat_that_ran_by_a_deleted_ready_recipe_still_opens(
    make_client, wait_run, project_dir
):
    client, _model = make_client(
        {"Lead": opens(LEAD), LEAD: [spawn("Reviewer", "review cart.py", "r1"), text("reviewed")]}
        | EVERY_REVIEW
    )
    review = recipe(client, "Review only")
    cid, run_id = review_only(client, project_dir)
    ran = wait_run(client, cid, run_id)
    assert reviewers(ran) == ["Reviewer", "Security reviewer", "UI designer"]
    assert client.delete(f"/api/recipes/{review['id']}", headers=OWN).status_code == 204
    opened = client.get(f"/api/conversations/{cid}")
    assert opened.status_code == 200, opened.text
    snap = opened.json()
    # The chat's row runs by its team's default from now on; what ran is kept as it ran.
    assert snap["conversation"]["teams"][0]["recipe_id"] is None
    assert row(snap)["recipe"] == "Review only"
    (turn,) = [r for r in snap["runs"] if r["id"] == run_id]
    kept = turn["teams"][0]["state"]
    assert kept["recipe"] == "Review only"
    assert {s["id"] for s in kept["steps"]} == {s["id"] for s in row(ran)["steps"]}
    assert len(kept["steps"]) > 1
