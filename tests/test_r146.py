"""K-r146: REA's R146 - once a recipe has ended in a turn, its lead may open an agent outside it
for a small follow-up (a finding the recipe left). (T2: no Ready for you card at its end - its Take
in and Fix the findings are gone.)"""

import pytest

from app.agent import take_in_gates
from tests.conftest import over
from tests.test_chat_flow import text
from tests.test_chat_teams_scenarios import teams_of
from tests.test_claim_scenarios import write
from tests.test_dal_takim import repo  # noqa: F401  (a fixture)
from tests.test_parallel import until
from tests.test_recipe_run_scenarios import FOUND, build_review_ship, by_call, manual, row
from tests.test_spawn import call, spawn, step, under
from tests.test_take_in_scenarios import LONG
from tests.test_take_in_tool import take

LEAD = "Web app lead"


@pytest.fixture(autouse=True)
def take_in_on(monkeypatch):
    monkeypatch.setattr(take_in_gates, "ON", True)


SCRIPTS = {
    "Coder": [step(write("greet.py", "print('Helo')\n")), text("built")],
    "Coder 2": [text("still Helo")],
    "Coder 3": [step(write("greet.py", "print('Hello')\n")), text("fixed")],
    "Reviewer": [text(FOUND)],
    "Reviewer 2": [text(FOUND)],
}
RECIPE = [
    spawn("Coder", "build", "c1"),
    spawn("Reviewer", "review", "r1"),
    step(call("spawn_agent", {"role": "Coder", "task": "fix", "findings_from": "Reviewer"}, "c2")),
    spawn("Reviewer", "review", "r2"),
]


def test_after_its_recipe_ends_the_lead_opens_a_coder_outside_it(
    make_client,
    wait_run,
    repo,  # noqa: F811
):
    # R146 (live): "the recipe has ended and Coder is not offered in this step" - Ask for changes
    # was the only way to a one-line finding.
    # (a git project: the lead works on its branch, every agent it opens in its worktree, and the
    # Orchestrator takes the lead's work in once it reports)
    lead = [*RECIPE, spawn("Coder", "fix the finding left in greet.py", "c3"), text("done")]
    orchestrator = [spawn(LEAD, "the user's message", "l1"), take(LEAD), text("in")]
    client, _model = make_client({"Lead": orchestrator, LEAD: lead, **SCRIPTS})
    cid, run_id = manual(client, repo, (teams_of(client)["Web app"], build_review_ship(client)))
    snap = wait_run(client, cid, run_id, timeout=3 * LONG)
    assert row(snap)["status"] == "done"
    status, said = by_call(snap)[-1]
    assert status == "succeeded" and "not in the project" not in said, said
    taken = next(t for t in snap["tool_calls"] if t["name"] == "take_in")
    assert taken["status"] == "succeeded" and taken["result"].startswith("MERGED"), taken
    # (its work is its lead's, as every step's: one card, the lead's branch's)
    coder = next(a for a in snap["agents"] if a["name"] == "Coder 3")
    assert coder["copy"]["state"] == "parent"  # (in its lead's worktree)
    assert (repo / "greet.py").read_text() == "print('Hello')\n"
    assert [m["status"] for m in snap["merges"]] == ["applied"]


def test_a_running_recipe_still_refuses_a_role_its_step_does_not_name(
    make_client, wait_run, project_dir
):
    # (Only an ended recipe lets one in: while it runs, its step is the door, as before.)
    lead = [spawn("Reviewer", "review first", "r0"), *RECIPE, text("done")]
    client, _model = make_client({**under(LEAD, {"Lead": lead}), **SCRIPTS})
    cid, run_id = manual(
        client, project_dir, (teams_of(client)["Web app"], build_review_ship(client))
    )
    snap = until(client, cid, over)
    assert "the Reviewer role is not one of its roles now" in by_call(snap)[1][1]
    wait_run(client, cid, run_id)
