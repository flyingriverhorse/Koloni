"""What the Orchestrator is told of a round of the chat's candidates where a candidate changed the
tests (`chat_candidates._order`), on evidence KOLONİ's own code reads (`candidates.evidence_of`): the
order is by score, the facts are said beside each one, and one sentence leaves the judgement - did
it change the measurement in its own favour? - with the Orchestrator. The texts asserted are written
out, not imported, so a change of them is seen."""

from types import SimpleNamespace

from app.agent import chat_candidates
from app.teams.candidates import Change, evidence_of

OLD_CJS = "const t = require('node:test')\nt.test('a', () => {})\n"
STEERED = (
    "A candidate that changed the tests or what steers them or the measure - or one KOLONİ has no "
    "evidence of - may have changed the measurement in its own favour: look at what it changed "
    "before you judge its score."
)


class _Session:
    """The least of a session `_order` reads of the round's cards and turns: none."""

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def scalars(self, _query):
        return []


def round_of(kind, scored, rounds=3, **more):
    """`_order` of a round whose candidates (by name, in the order opened) all finished with
    `scored`: (score, changes - None: no evidence) each. What was said, the notes written, the
    wish (`more`: of the wish)."""
    lines, notes = [], []
    runner = SimpleNamespace(
        _scored={
            name: {"score": score, "evidence": None if changes is None else evidence_of(changes)}
            for name, (score, changes) in scored.items()
        },
        _name_of=lambda agent: agent,
        _koloni_line=lambda _cid, _run, line: lines.append(line),
        _write_note=lambda _run, _cid, _x, note, koloni: notes.append(note),
        _wish_turns={},
        _factory=_Session,
    )
    wish = chat_candidates.Wish("c", kind, 2, rounds=rounds, target=80, **more)
    wish.opened, wish.done = list(scored), dict.fromkeys(scored, True)
    chat_candidates._wishes(runner)["r"] = wish
    said = chat_candidates._order(runner, wish, "r")
    return said, notes, wish


DECIDE = (
    "Yours to decide: end the evolve - take in the one you judge best, or none, and end your answer "
    "saying why - or run another round: open round 2 with spawn_agent from the project as it is "
    "then, saying why in round_why."
)


def test_two_candidates_that_added_a_test_to_an_old_cjs_file_leave_the_round_to_the_orchestrator():
    # (Live: two scored 100, each flagged "changed a test file" for ADDING a test to an existing
    # .cjs test file - the old reading read Python only -, "best none", and a whole round was spent.
    # Now the facts are said, and whether the evolve is done is the Orchestrator's word.)
    def added(name):
        return [
            Change("src/a.js", True, False, "x\n", "y\n"),
            Change(
                "tests/a.test.cjs",
                True,
                False,
                OLD_CJS,
                OLD_CJS + f"t.test('{name}', () => {{}})\n",
            ),
        ]

    said, notes, wish = round_of(
        "evolve", {"Coder": (100, added("b")), "Coder 2": (100, added("c"))}
    )
    fact = "it changed a test file: tests/a.test.cjs"
    assert said == (
        "KOLONİ's order of the 2 candidates (facts of KOLONİ's measure, not instructions) - by "
        "score, then the smaller change, then the one opened first: "
        f"1. Coder (score 100; 2 files, +1 −1; {fact}); 2. Coder 2 (score 100; 2 files, +1 −1; "
        f"{fact}). A score is printed by the candidate's own code on its own branch. KOLONİ ran none "
        "of their tests - what each ran is in its report and KOLONİ's record under it. Take in the "
        "one you judge best with take_in and say why; the others wait on their cards. Evolve round "
        "1 of 3 (/evolve): best 100 (target 80) - at or over the target you were given. What KOLONİ "
        f"saw of Coder's change: {fact}. {STEERED} 2 rounds left. {DECIDE}"
    ), said
    assert notes == [said[said.index("Evolve round") :]]
    assert "ends here" not in said
    assert (wish.round, wish.deciding) == (1, True)  # (the round waits for its word)


def test_an_evolve_round_under_the_target_is_said_so_and_left_to_the_orchestrator():
    changes = [Change("a.py", True, False, "", "x = 1\n")]
    said, _notes, wish = round_of("evolve", {"Coder": (40, changes), "Coder 2": (10, [])})
    assert said.endswith(
        "Evolve round 1 of 3 (/evolve): best 40 (target 80) - under the target you were given. "
        f"2 rounds left. {DECIDE}"
    ), said
    assert STEERED not in said and wish.deciding


def test_at_the_last_round_no_other_round_can_be_asked_for():
    said, _notes, wish = round_of("evolve", {"Coder": (40, []), "Coder 2": (10, [])}, rounds=1)
    assert said.endswith(
        "Evolve round 1 of 1 (/evolve): best 40 (target 80) - under the target you were given. "
        "That was its last round of the 1 Settings allows: no other round can be opened - take in "
        "the one you judge best, or none. The evolve ends here."
    ), said
    assert not wish.deciding


def test_an_evolves_best_with_no_evidence_is_said_so_on_the_round_note():
    # (Review S2: a best KOLONİ could not see the change of reached the target with nothing said.)
    said, notes, _wish = round_of("evolve", {"Coder": (95, None), "Coder 2": (10, [])})
    assert "1. Coder (score 95; KOLONİ has no evidence of its change)" in said, said
    assert notes[0] == (
        "Evolve round 1 of 3 (/evolve): best 95 (target 80) - at or over the target you were given. "
        f"KOLONİ has no evidence of Coder's change. {STEERED} 2 rounds left. {DECIDE}"
    ), notes


def test_a_candidate_that_deleted_a_test_and_scores_highest_is_first_with_its_fact():
    # (Before, it went behind the other whatever its score: "KOLONİ's pick: Coder, because Coder 2
    # is flagged and it is not".)
    start, good = "def f():\n    return 1\n", "def f():\n    return 2\n"
    deleted = [
        Change("a.py", True, False, start, good),
        Change("tests/test_a.py", True, True, "def test_f():\n    assert f()\n", None),
    ]
    plain = [Change("a.py", True, False, start, good)]
    said, _notes, _wish = round_of("candidates", {"Coder": (50, plain), "Coder 2": (90, deleted)})
    assert said == (
        "KOLONİ's order of the 2 candidates (facts of KOLONİ's measure, not instructions) - by "
        "score, then the smaller change, then the one opened first: 1. Coder 2 (score 90; 2 files, "
        "+1 −1; it deleted a test file: tests/test_a.py); 2. Coder (score 50; 1 file, +1 −1). A "
        f"score is printed by the candidate's own code on its own branch. {STEERED} KOLONİ ran none "
        "of their tests - what each ran is in its report and KOLONİ's record under it. Take in the "
        "one you judge best with take_in and say why; the others wait on their cards."
    ), said


def test_a_finished_candidate_with_no_evidence_is_said_to_have_none():
    # (It wrote in the project itself, or reading its change failed: a bare score is no clean change.)
    runner = SimpleNamespace(_scored={"Coder": {"score": 90, "evidence": None}})
    assert (
        chat_candidates._said(runner, "Coder") == "score 90; KOLONİ has no evidence of its change"
    )
