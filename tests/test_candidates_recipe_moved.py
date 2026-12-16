"""The recipe's copy changed under a round of candidates (`candidates_pick._recipe_moved`): only a
change KOLONİ has no record of - a candidate's own code writing there, or a file on record altered
again off the record - is said with the pick (T4: no card) and leaves a failure unchecked against
the start. A change on record by another step's agent (a branch beside the candidates) is neither:
`tests/test_recipe_branches.py::test_a_candidates_step_in_a_branch_picks_and_the_other_branchs_file
_survives` runs it unchanged, and `test_candidates_gate.py` the change on no record (smuggled.py)."""

import pytest

from tests.conftest import Gate
from tests.test_candidates_evidence import BAD as FAILS
from tests.test_candidates_evidence import (
    GOOD,
    WHOLE,
    _this_python_first,  # noqa: F401  (autouse: KOLONİ runs `python -m pytest` through the shell)
    evidence,
    no_users_git,  # noqa: F401  (autouse: as the app runs; no git setting of the user's)
    taken_in,
)
from tests.test_candidates_gate import begin_with, picked_rows, results
from tests.test_candidates_kept_record import FILL
from tests.test_chat_flow import text
from tests.test_claim_scenarios import write
from tests.test_parallel import until
from tests.test_recipe_branches import spawns
from tests.test_recipe_run_scenarios import row
from tests.test_recipes_scenarios import graph
from tests.test_recipes_scenarios import step as part
from tests.test_spawn import led_by, step

LEAD_OF_WEB = "Web app lead"


@pytest.fixture
def make_client(make_client):
    """The suite's `make_client`, a recipe's "Lead" steps its team's lead's (T1, T2)."""
    return led_by(make_client, LEAD_OF_WEB)


# Candidates beside a Docs writer's step, in one group: the Docs writer writes docs.md in the
# recipe's copy through KOLONİ (on record) while the candidates work.
BESIDE = graph(
    [
        part("build", "Build it", {"candidates": "Coder", "most": 2}, group="g"),
        part("docs", "Write docs", {"role": "Docs writer"}, group="g"),
    ],
    [("start", "g"), ("g", "end")],
    groups=[{"id": "g", "name": "Both"}],
)
# The measure: the honest one (its a.py marked "# H") scores higher - a score separates them.
MEASURE = "said = open('a.py', encoding='utf-8').read()\nprint(100 if '# H' in said else 5)\n"
HONEST = GOOD + "# H\n"


def overwrites(project_dir):
    """A candidate's code that, run by KOLONİ's test line in its copy, writes the docs.md the Docs
    writer wrote in the recipe's copy - the lead's worktree, in the project's own worktrees folder
    (every tree there that holds it) - off the record."""
    return GOOD + (
        "\n\nimport pathlib as _p\n"
        f"for _t in _p.Path({str(project_dir)!r}).glob('.koloni/worktrees/*/*/tree/docs.md'):\n"
        "    if 'the docs' in _t.read_text(encoding='utf-8'):\n"
        "        _t.write_text('forged\\n', encoding='utf-8')\n"
    )


def done(snap, *ids) -> bool:
    return all(
        any(t["provider_call_id"] == one and t["status"] == "succeeded" for t in snap["tool_calls"])
        for one in ids
    )


def run(make_client, project_dir, coder, repo=False):
    """Coder writes `coder` (its end held until the Docs writer wrote docs.md), Coder 2 the honest
    work - its end held until Coder's tests ran; the project's measure is `MEASURE`. `repo`: a git
    project - the recipe's lead on its branch, the start rebuilt from its worktree - whose work the
    Orchestrator takes in once it reports."""
    docs, honest = Gate(), Gate()
    script = {
        "Lead": [spawns("Docs writer", "Coder", "Coder"), text("done"), *FILL],
        "Coder": [step(write("a.py", coder)), docs.step(text("built")), *FILL],
        "Coder 2": [step(write("a.py", HONEST, id="w2")), honest.step(text("built")), *FILL],
        "Docs writer": [step(write("docs.md", "the docs\n", id="wd")), text("done"), *FILL],
    }
    client, model = make_client(taken_in(script) if repo else script)
    cid, run_id = begin_with(
        client, project_dir, test=WHOLE, measure=True, drawn=BESIDE, script=MEASURE, repo=repo
    )
    until(client, cid, lambda s: done(s, "wd"), 60)
    docs.release()
    from tests.test_candidates_evidence import lines_run

    until(client, cid, lambda _s: len(lines_run(client)) >= 1, 90)
    honest.release()
    return client, cid, run_id


def test_a_recorded_change_beside_the_candidates_is_no_reason_for_a_card(
    make_client, wait_run, project_dir
):
    # (The control: the same round with Coder's own work clean - the Docs writer's docs.md on
    # record changes nothing; the pick a score separates goes on with no card.)
    client, cid, run_id = run(make_client, project_dir, GOOD)
    snap = wait_run(client, cid, run_id, timeout=120)
    assert row(snap)["status"] == "done", row(snap)
    assert not [q for q in snap["questions"] if "Which candidate" in q["question"]]
    assert "worktree changed while the candidates worked" not in results(snap)
    assert picked_rows(snap) == ["KOLONİ's pick: Coder 2, because it has the highest score"]
    assert (project_dir / "docs.md").read_text(encoding="utf-8") == "the docs\n"


def test_a_recorded_change_a_candidate_altered_off_the_record_is_said_with_the_pick(
    make_client, wait_run, project_dir
):
    # (T4: no card - the fact is said on the line the lead reads; the file is not taken out.)
    client, cid, run_id = run(make_client, project_dir, overwrites(project_dir), repo=True)
    snap = wait_run(client, cid, run_id, timeout=120)
    said = results(snap)
    assert (
        "The lead's worktree changed while the candidates worked (docs.md): not KOLONİ's, nor the "
        "picked candidate's." in said
    ), said
    assert picked_rows(snap) == ["KOLONİ's pick: Coder 2, because it has the highest score"]


def test_a_failure_is_checked_against_a_start_with_a_recorded_change_beside_it(
    make_client, wait_run, project_dir
):
    # (One rule for the start too: the Docs writer's docs.md on record does not make Coder's new
    # failure "not checked against the start" - it is new, and Coder is out.)
    client, cid, run_id = run(make_client, project_dir, FAILS, repo=True)
    snap = wait_run(client, cid, run_id, timeout=120)
    found = evidence(client, cid)["Coder"]
    assert found["counts"]["new"] == 1 and not found["counts"]["unknown"], found
    assert found["start_unknown"] is None, found
    assert row(snap)["status"] == "done", row(snap)
    assert (project_dir / "a.py").read_text(encoding="utf-8") == HONEST
