"""The Reviewer before the pick (0.1.12): in a recipe's Candidates / Evolve step, under Check it and
with no review step of its own after it, KOLONİ's read-only Reviewer looks at the provisional first
in that candidate's own copy before the pick. A HOLD puts it behind the next, which is looked at
once; at most two looks a round. A HOLD only demotes, a MERGE never promotes; a pick with no card
needs its candidate looked at and MERGE (or "No review: …"). The texts asserted are written out,
not imported, so a change of them is seen."""

from app.teams import recipe_run
from tests.test_recipe_checks_scenarios import run_of
from tests.test_recipes_scenarios import graph
from tests.test_recipes_scenarios import step as part

# Build it (candidates), then a review of its own that may send the work back to it.
REVIEWED = graph(
    [
        part("build", "Build it", {"candidates": "Coder", "most": 2}),
        part("look", "Review it", {"role": "Reviewer"}, done_when="no_findings"),
    ],
    [("start", "build"), ("build", "look"), ("look", "end")],
    loops=[{"from": "look", "to": "build", "rounds": 1}],
)


def test_a_later_review_loop_back_to_candidates_clears_the_work_kept():
    """A later review's findings send the work back to the step of candidates: its candidates are
    opened again, and the work kept from before is not what they must beat - as Ask for changes
    (`recipe_run.back_to`) lets it go."""
    state = run_of(REVIEWED)
    state["kept_best"] = {"build": {"agent": "a1", "name": "Coder", "score": 90.0}}
    state["flat"] = {"build": 1}
    state["done"], state["at"] = ["build"], "look"
    entry = recipe_run.opened(state, "r1", "Reviewer")
    entry.update(ok=True, found=True, findings=True)
    said = recipe_run.advance(state)
    assert said.startswith("Findings are left: back to Build it"), said
    assert state["at"] == "build"
    assert "build" not in state.get("kept_best", {}) and "build" not in state.get("flat", {})
