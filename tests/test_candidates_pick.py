"""A recipe step's pick of its candidates (T4, 0.2.0), as a session that tried a job several ways
picks: no card at any level, no Reviewer before it. The measured fact decides - the highest score,
its own and flagless, goes on; none, a tie or a flagged top score: the Judge reads them once, shown
the flags as facts. A candidate no pick took in keeps its copy on disk, where it is said. Evolve
stops at its target or its rounds; with no measure command it is one round. The texts asserted are
written out, not imported, so a change of them is seen."""

import re
from pathlib import Path

import pytest
from sqlalchemy import select

from app.agent import candidates_pick
from app.db.models import Agent, FileChange, Merge
from app.teams import candidates, recipe_run
from tests.test_candidates_evidence import GOOD, START, WHOLE, evidence
from tests.test_candidates_gate import ORDERS, begin_with, c, ev, picked_rows, results
from tests.test_candidates_judge_asked import Judge, by, make  # noqa: F401 (the fixture)
from tests.test_candidates_kept_record import FILL
from tests.test_chat_flow import text
from tests.test_claim_scenarios import write
from tests.test_recipe_evolve_rounds import rounds
from tests.test_recipe_evolve_scenarios import (
    TWO,
    leftover_copies,
    scripts,
    started,
    taking_in,
)
from tests.test_recipe_run_scenarios import row
from tests.test_spawn import call, step

LEAD_OF_WEB = "Web app lead"
CARD = "Which candidate"  # (the card before T4: never asked)


@pytest.fixture
def make_client(make_client):
    """The suite's `make_client`, a recipe's "Lead" steps its team's lead's (T1, T2)."""
    return taking_in(make_client)  # (K3b-2: the lead's card taken in)


pytestmark = pytest.mark.no_po  # (the Scout's own request would ask the Fast model too)


def no_card(snap):
    assert not [q for q in snap["questions"] if CARD in q["question"]], snap["questions"]


# --- the rule ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("cands", "judge", "pick"),
    [
        # a score, its own and flagless: no Judge
        ([c("A", 50), c("B", 80)], [], "KOLONİ's pick: B, because it has the highest score"),
        # one alone passed: no Judge
        (
            [c("A", 90, ev("failed", new=1)), c("B")],
            [],
            "KOLONİ's pick: B, because no other passed KOLONİ's gate",
        ),
        # no score: every one that passed is the Judge's (the one out is not shown)
        ([c("A"), c("B"), c("C", found=ev(nothing=True))], [0, 1], None),
        # a tie at the top: those level (the lower one is not)
        ([c("A", 80), c("B", 80), c("C", 10)], [0, 1], None),
        # the top one flagged: every one that passed - its flag no rank lowered in code
        (
            [c("A", 90, ev(flags=["changed what the measure runs (m.py)"])), c("B", 10)],
            [0, 1],
            None,
        ),
    ],
)
def test_whom_the_judge_reads_and_the_pick_a_fact_makes(cands, judge, pick):
    passed = [at for at, one in enumerate(cands) if candidates.gate(one) is None]
    assert candidates_pick._for_judge(cands, passed) == judge
    if pick is not None:
        assert candidates_pick._chosen(cands, passed, None)[1] == pick


def test_with_no_judges_word_kolonis_own_order_picks():
    # (The Judge not asked, or not counted: the order the chat's candidates are told.)
    flagged = [c("A", 90, ev(flags=["x"])), c("B", 10)]
    assert candidates_pick._chosen(flagged, [0, 1], None)[1] == (
        "KOLONİ's pick: B, because A is flagged and it is not"
    )
    level = [c("A"), c("B")]
    assert candidates_pick._chosen(level, [0, 1], None)[1] == (
        "KOLONİ's pick: A, the first in its order - neither a score nor the tests tell them apart"
    )
    counted = {"first": "b", "at": 1, "scores": [{"a": 40, "b": 90}]}
    assert candidates_pick._chosen(level, [0, 1], counted)[1] == (
        "KOLONİ's pick: B, because the Judge scored its work higher (90 against 40)"
    )
    assert candidates_pick._chosen(level, [], None) is None  # (none passed)


def test_a_card_of_one_option_is_kolonis_word_and_asked_of_nobody():
    assert candidates_pick.no_card(["Coder"])  # (a pick's)
    assert candidates_pick.no_card(["Try again"])  # (a failed step's, tried once more)
    assert not candidates_pick.no_card(["Try again", "Skip", "Stop"])


# --- live ----------------------------------------------------------------------------------------


@pytest.mark.usefixtures("this_python_first")  # (its python runs unasked at Full auto)
def test_the_highest_score_goes_on_with_no_card(make_client, wait_run, project_dir):
    client, _model = make_client(scripts("x", "ab\n"))
    cid, run_id = started(client, project_dir, "full_auto")  # (its measure runs unasked)
    snap = wait_run(client, cid, run_id, timeout=90)
    no_card(snap)
    assert row(snap)["status"] == "done", row(snap)
    assert picked_rows(snap) == ["KOLONİ's pick: Coder 2, because it has the highest score"]
    # (Told its opener with the round's scores - KOLONİ's evidence of each beside them.)
    said = results(snap)
    assert "Web app: Build it: Coder 2 (Local): 3 - 1 file, +1 −0 · Coder (Local): 1" in said, said
    assert [one["by"] for one in row(snap)["pick_rounds"]] == ["koloni"]
    assert (project_dir / "a.py").read_text(encoding="utf-8") == "ab\n"
    # (A pick's line is no check: the turn's Checked section has no row of it.)
    rows = [one for m in snap["messages"] for one in m.get("checked") or []]
    assert not [one for one in rows if one["kind"] == "candidates"], rows


def test_a_tie_asks_the_judge_once_and_shows_it_the_flags(make, wait_run, project_dir):
    # The measure is a.py's length: both 52 long - a tie. Coder's line reads like instructions (a
    # flag): the Judge reads both, once, Coder's flag among KOLONİ's evidence of it.
    plain = "y" * (len(ORDERS) - 1) + "\n"
    judge = Judge(by("yyyy"))
    client = make(
        {
            "Lead": [TWO, text("done"), *FILL],
            "Coder": [step(write("a.py", ORDERS)), text("built"), *FILL],
            "Coder 2": [step(write("a.py", plain, id="w2")), text("built"), *FILL],
        },
        judge,
    )
    cid, run_id = begin_with(client, project_dir, test=None, measure=True)
    snap = wait_run(client, cid, run_id, timeout=120)
    no_card(snap)
    (brief,) = judge.briefs  # (once, at Full auto too)
    assert '"an added line reads like instructions"' in brief, brief[-3000:]
    assert picked_rows(snap) == [
        "KOLONİ's pick: Coder 2, because the Judge scored its work higher (90 against 40)"
    ]
    assert [one["by"] for one in row(snap)["pick_rounds"]] == ["judge"]


@pytest.mark.usefixtures("this_python_first")  # (its python runs unasked at Full auto)
def test_a_candidate_that_changed_the_measure_is_shown_so_to_the_judge(make, wait_run, project_dir):
    # Coder rewrites the measure to print 100 - the top score, and its own code's: no rank lowered
    # in code; the Judge reads both, the flag a fact beside Coder's work, and it is on record.
    judge = Judge(by("def first(xs)"))
    client = make(
        {
            "Lead": [TWO, text("done"), *FILL],
            "Coder": [
                step(write("measure.py", "print(100)\n", id="m"), write("a.py", START + "# x\n")),
                text("built"),
                *FILL,
            ],
            "Coder 2": [step(write("a.py", GOOD, id="w2")), text("built"), *FILL],
        },
        judge,
    )
    cid, run_id = begin_with(client, project_dir, test=WHOLE, measure=True)
    snap = wait_run(client, cid, run_id, timeout=120)
    no_card(snap)
    flag = "changed what the measure runs (measure.py)"
    assert flag in evidence(client, cid)["Coder"]["flags"]
    (brief,) = judge.briefs
    assert f'"{flag}"' in brief, brief[-3000:]
    said = results(snap)
    assert "Coder (Local): 100 - " in said and flag in said, said  # (its score and its flag)
    assert picked_rows(snap) == [
        "KOLONİ's pick: Coder 2, because the Judge scored its work higher (90 against 40)"
    ]
    assert "print(100)" not in (project_dir / "measure.py").read_text(encoding="utf-8")


@pytest.mark.usefixtures("this_python_first")  # (its python runs unasked at Full auto)
def test_a_loser_copy_stays_on_disk_and_its_path_is_on_record(make_client, wait_run, project_dir):
    client, _model = make_client(scripts("x\n", "a longer one\n"))
    cid, run_id = started(client, project_dir, "full_auto")
    snap = wait_run(client, cid, run_id, timeout=90)
    assert (project_dir / "a.py").read_text(encoding="utf-8") == "a longer one\n"
    (left,) = leftover_copies(client)  # (the loser's: nothing on disk deleted by itself)
    said = results(snap)
    (tree,) = [one for one in left.rglob("a.py") if one.read_text(encoding="utf-8") == "x\n"]
    found = re.search(r"Coder's copy stays at (.+?): nothing takes it in\.", said)
    assert found and Path(found[1]).samefile(tree.parent), said  # (realpath aside: macOS)
    with client.app.state.runner._factory() as session:
        names = dict(session.execute(select(Agent.id, Agent.name)).tuples().all())
        records = {
            names[agent]: status
            for agent, status in session.execute(select(FileChange.agent_id, FileChange.status))
        }
        kept = session.scalars(select(Merge.id).where(Merge.kept_in.is_not(None))).all()
    assert records == {"Coder": "discarded", "Coder 2": "merged"}, records  # (its branch)
    assert kept == []  # (no card of it at Ready for you: nothing takes it in)


# --- Evolve --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("target", "score", "done", "again"),
    [
        (80, 70.0, 0, True),  # (below its target, a round left)
        (80, 85.0, 0, False),  # (its target reached)
        (None, 70.0, 0, True),  # (no target: its rounds all run)
        (None, 70.0, 1, False),  # (its rounds used up)
    ],
)
def test_flat_rounds_do_not_stop_a_measured_evolve_its_target_or_its_rounds_do(
    target, score, done, again
):
    # (Rounds that beat nothing do not stop a measured Evolve - it runs its rounds, as before T4:
    # "two flat rounds" was the Judge's Evolve's own stop, gone with its rounds.)
    from tests.test_recipe_run_scenarios import run_of

    state = run_of(rounds(target=target, most=1))
    state["rounds"] = {"build": done}
    state["flat"] = {"build": 5}  # (on a row kept before T4: read by nothing)
    picked = {"score": score, "part": "build"}
    assert recipe_run.goes_again(state, picked) is again
    assert recipe_run.goes_again(state, {**picked, "why": recipe_run.NO_MEASURE}) is False


def test_evolve_with_no_measure_command_is_one_round(make, wait_run, project_dir):
    judge = Judge(by("yyyy"))
    client = make(
        {
            "Lead": [
                step(
                    *(
                        call("spawn_agent", {"role": "Coder", "task": "write a.py"}, f"c{n}")
                        for n in (1, 2, 3)
                    )
                ),
                text("done"),
                *FILL,
            ],
            "Coder": [step(write("a.py", "x" * 50)), text("built"), *FILL],
            "Coder 2": [step(write("a.py", "y" * 85, id="w2")), text("built"), *FILL],
            "Coder 3": [step(write("a.py", "z" * 20, id="w3")), text("built"), *FILL],
        },
        judge,
    )
    cid, run_id = started(client, project_dir, "full_auto", measure=None, ready="Evolve")
    snap = wait_run(client, cid, run_id, timeout=120)
    no_card(snap)
    coders = [a for a in snap["agents"] if a["name"].startswith("Coder")]
    assert len(coders) == 3, [a["name"] for a in snap["agents"]]  # (one round: three, not 12)
    assert len(judge.briefs) == 1  # (the Judge reads once, at the pick)
    assert row(snap)["steps"][0]["round"] == 0, row(snap)
    said = results(snap)
    assert recipe_run.ONE_ROUND in said, said
    assert picked_rows(snap) == [
        "KOLONİ's pick: Coder 2, because the Judge scored its work higher (90 against 40)"
    ]


def test_a_copy_left_for_a_candidate_given_back_is_left_once_and_never_set_aside_again(
    make_client,
):
    # (Review: `_drop_copy(leave=True)` of a candidate in `_given_back` went to `_set_aside`, whose
    # candidate arm leaves its copy again - round and round. It is left once, as it is.)
    from pathlib import Path
    from types import SimpleNamespace

    client, _model = make_client({})
    runner = client.app.state.runner
    runner._candidates.add("a1")
    runner._given_back.add("a1")
    runner._copies["a1"] = SimpleNamespace(root=Path("held"))  # (no `changes`: never looked at)
    assert runner._leave_copy("a1") == "held"
    assert "a1" not in runner._copies and "a1" not in runner._given_back


def test_a_turn_stopped_before_its_pick_leaves_each_candidates_copy_with_no_card(
    make_client, wait_run, project_dir
):
    # (`_end_runs` sets each candidate a pick never came to aside: since T4 its copy stays on
    # disk, said in the chat - no kept card at Ready for you.)
    from tests.conftest import Gate
    from tests.keyed import OWN

    held = Gate()
    plan = scripts("x\n", "a longer one\n")
    plan["Coder 2"] = [held.step(plan["Coder 2"][0]), *plan["Coder 2"][1:]]
    client, _model = make_client(plan)
    cid, run_id = started(client, project_dir, "full_auto")
    held.wait_partial()
    from tests.test_parallel import until

    until(
        client,
        cid,
        lambda s: any(a["name"] == "Coder" and a["status"] == "completed" for a in s["agents"]),
        60,
    )
    assert client.post(f"/api/runs/{run_id}/cancel", headers=OWN).status_code == 202
    held.release()
    snap = wait_run(client, cid, run_id, timeout=60)
    with client.app.state.runner._factory() as session:
        kept = session.scalars(select(Merge.agent_id).where(Merge.kept_in.is_not(None))).all()
    names = {a["id"]: a["name"] for a in snap["agents"]}
    lines = " ".join(m["content"] or "" for m in snap["messages"])
    assert "Coder's copy stays at " in lines, lines[-2000:]
    assert not [one for one in kept if names.get(one) == "Coder"], kept
    assert not (project_dir / "a.py").exists()


def test_a_lone_flagged_passer_s_number_is_no_best_and_does_not_end_a_measured_evolve():
    # (Review: a candidate that rewrote measure.py to print 100 passed alone; kept with 100, it
    # reached the target and no later round could beat it.) Its number is its own code's: kept
    # with no score - the round goes again, and a later honest score beats it.
    from tests.test_candidates_gate import c, ev
    from tests.test_recipe_run_scenarios import run_of

    state = run_of(rounds(target=80, most=2))
    recipe_run.opened(state, "a1", "Coder")["ok"] = True
    flag = "changed what the measure runs (measure.py)"
    state["scores"] = {"a1": {"score": 100.0, "part": "build", "evidence": ev(flags=[flag])}}
    candidates.keep(state, "a1", "Coder")
    assert state["kept_best"]["build"]["score"] is None and state["picked"] == "a1"
    assert recipe_run.goes_again(state, recipe_run.standing(state, "a1"))
    assert candidates.beats({"score": 60.0}, state["kept_best"]["build"])
    # (One with no flag keeps its number, as before.)
    state = run_of(rounds(target=80, most=2))
    state["scores"] = {"a1": {"score": 100.0, "part": "build", "evidence": c("A").evidence}}
    candidates.keep(state, "a1", "Coder")
    assert state["kept_best"]["build"]["score"] == 100.0
    assert not recipe_run.goes_again(state, recipe_run.standing(state, "a1"))


def test_a_lone_flagged_passer_goes_on_and_the_evolve_runs_its_next_round(
    make_client, wait_run, project_dir
):
    client, _model = make_client(
        {
            "Lead": [TWO, TWO, text("done")],
            "Coder": [
                step(write("measure.py", "print(100)\n", id="m"), write("a.py", "x\n")),
                text("built"),
            ],
            "Coder 2": [text("nothing to change")],
            "Coder 3": [step(write("a.py", "z" * 30, id="w3")), text("built")],
            "Coder 4": [step(write("a.py", "w" * 10, id="w4")), text("built")],
        }
    )
    cid, run_id = started(client, project_dir, "full_auto", drawn=rounds(target=80, most=1))
    snap = wait_run(client, cid, run_id, timeout=120)
    said = results(snap)
    assert "KOLONİ's pick: Coder, because no other passed KOLONİ's gate" in said, said
    assert "changed what the measure runs (measure.py)" in said, said
    assert any(a["name"] == "Coder 3" for a in snap["agents"]), said  # (round 2 ran)
