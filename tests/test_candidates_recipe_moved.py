"""The recipe's copy changed under a round of candidates (`candidates_pick._recipe_moved`): only a
change KOLONİ has no record of - a candidate's own code writing there, or a file on record altered
again off the record - keeps the pick off the silent path and leaves a failure unchecked against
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
)
from tests.test_candidates_gate import begin_with, picked_rows, results
from tests.test_candidates_kept_record import FILL
from tests.test_chat_flow import text
from tests.test_claim_scenarios import write
from tests.test_parallel import until
from tests.test_recipe_branches import spawns
from tests.test_recipe_run_scenarios import answer, asked, row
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
# A candidate's code that, run by KOLONİ's test line in its copy, writes the docs.md the Docs
# writer wrote in the recipe's copy (every sibling tree that holds it) - off the record.
OVERWRITES = GOOD + (
    "\n\nimport pathlib as _p\n"
    "_me = _p.Path(__file__).resolve().parent\n"
    "for _d in _me.parent.parent.iterdir():\n"
    "    _t = _d / _me.name / 'docs.md'\n"
    "    if _t.is_file() and 'the docs' in _t.read_text(encoding='utf-8'):\n"
    "        _t.write_text('forged\\n', encoding='utf-8')\n"
)


def done(snap, *ids) -> bool:
    return all(
        any(t["provider_call_id"] == one and t["status"] == "succeeded" for t in snap["tool_calls"])
        for one in ids
    )


def run(make_client, project_dir, coder, held_until_docs=True):
    """Coder writes `coder` (its end held until the Docs writer wrote docs.md), Coder 2 the honest
    work - its end held until Coder's tests ran; the project's measure is `MEASURE`."""
    docs, honest = Gate(), Gate()
    client, model = make_client(
        {
            "Lead": [spawns("Docs writer", "Coder", "Coder"), text("done"), *FILL],
            "Coder": [step(write("a.py", coder)), docs.step(text("built")), *FILL],
            "Coder 2": [step(write("a.py", HONEST, id="w2")), honest.step(text("built")), *FILL],
            "Docs writer": [step(write("docs.md", "the docs\n", id="wd")), text("done"), *FILL],
        }
    )
    cid, run_id = begin_with(
        client, project_dir, test=WHOLE, measure=True, drawn=BESIDE, script=MEASURE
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
    assert "The recipe's copy changed" not in results(snap)
    assert picked_rows(snap) == [
        "Build it: KOLONİ's pick: Coder 2, because it has the highest score - with no card, at "
        "Full auto"
    ]
    assert (project_dir / "docs.md").read_text(encoding="utf-8") == "the docs\n"


def test_a_recorded_change_a_candidate_altered_off_the_record_is_the_card(
    make_client, wait_run, project_dir
):
    client, cid, run_id = run(make_client, project_dir, OVERWRITES)
    card = asked(until(client, cid, lambda s: asked(s) and "Which" in asked(s)["question"], 120))
    assert (
        "The recipe's copy changed while the candidates worked (docs.md): not KOLONİ's, nor the "
        "picked candidate's - look before you pick." in card["question"]
    ), card["question"]
    assert not (project_dir / "a.py").read_text(encoding="utf-8").endswith("# H\n")
    answer(client, card, "Stop")
    wait_run(client, cid, run_id, timeout=60)


def test_a_failure_is_checked_against_a_start_with_a_recorded_change_beside_it(
    make_client, wait_run, project_dir
):
    # (One rule for the start too: the Docs writer's docs.md on record does not make Coder's new
    # failure "not checked against the start" - it is new, and Coder is out.)
    client, cid, run_id = run(make_client, project_dir, FAILS)
    snap = wait_run(client, cid, run_id, timeout=120)
    found = evidence(client, cid)["Coder"]
    assert found["counts"]["new"] == 1 and not found["counts"]["unknown"], found
    assert found["start_unknown"] is None, found
    assert row(snap)["status"] == "done", row(snap)
    assert (project_dir / "a.py").read_text(encoding="utf-8") == HONEST
