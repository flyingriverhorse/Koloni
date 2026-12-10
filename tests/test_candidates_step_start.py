"""A test file is "old" against the STEP's start (0.1.12, seen live: a Judge's Evolve whose round 1
kept work that added tests/test_giftcard.py; every candidate of rounds 2 and 3 changed that file,
was flagged "changed a test file", was not shown to the Judge - four candidates with no chance of a
score). In an Evolve round after work was kept, a test file not there when the step began was
written by an earlier round: the candidates' own, no flag; one that was there is read against its
text at the step's start - a later round cannot launder what the work kept did to it. Where the
step's start is not known, every test file there at the round's start is old, as before. The texts
asserted are written out."""

import pytest

from app.teams import candidates
from app.teams.candidates import Candidate, Change
from tests.test_candidates_chat import OWN
from tests.test_candidates_evidence import (  # noqa: F401 (autouse: the tests run `python`)
    START,
    TESTS,
    WHOLE,
    _this_python_first,
    evidence,
    project,
    started,
)
from tests.test_candidates_judge_asked import Judge, blocks, make  # noqa: F401 (the fixture)
from tests.test_candidates_kept_record import FILL
from tests.test_chat_flow import text
from tests.test_chat_teams_scenarios import teams_of
from tests.test_claim_scenarios import write
from tests.test_evolve_judged import scored
from tests.test_recipe_evolve_rounds import rounds
from tests.test_recipe_evolve_scenarios import TWO
from tests.test_recipe_run_scenarios import made, row
from tests.test_spawn import begin, step

pytestmark = pytest.mark.no_po  # (the Scout's own request would ask the Fast model too)

NEW = "\n\ndef test_first():\n    assert [5, 6][-2:] == [5, 6]\n"
AGAIN = "\n\ndef test_again():\n    assert [7] == [7]\n"
OWN_TESTS = "def test_g():\n    assert 1 == 1\n"  # (round 1's new test file)
BETTER = OWN_TESTS.replace("1 == 1", "2 == 2") + AGAIN  # (round 2's change of it)
WEAKER = TESTS.replace("== [2, 3]", "is not None")  # (an old test weakened)


def flags(changes, since):
    return candidates.flags_of(changes, (), since)


def test_a_test_file_an_earlier_round_wrote_is_the_candidates_own_and_no_flag():
    now = Change("test_g.py", True, False, OWN_TESTS, BETTER)  # (there at the round's start)
    since = [Change("test_g.py", False, False, None, BETTER)]  # (not at the step's)
    assert flags([now], since) == ()
    found = candidates.evidence_of([now], [], {}, since=since)
    assert found["test_files"] == {"new": 1, "changed": 0, "deleted": 0}
    assert candidates.said(found) == "1 file, +0 −0; new tests: 1"
    assert candidates.flagless(Candidate("Coder 3", True, None, found))
    # The start not known (one round, a restart, a row from before it): old, as before.
    assert flags([now], None) == ("changed a test file",)
    assert candidates.evidence_of([now], [], {})["test_files"]["changed"] == 1


def test_a_round_cannot_launder_an_old_test_changed_under_appended_ones():
    """Round 1's work kept appended tests to an old file (allowed); round 2 edits those AND an old
    test above them: against the round's start both changed, against the step's start too."""
    kept = TESTS + NEW
    now = Change("test_a.py", True, False, kept, WEAKER + NEW + AGAIN)
    since = [Change("test_a.py", True, False, TESTS, WEAKER + NEW + AGAIN)]
    assert flags([now], since) == ("changed a test file",)


def test_a_weakening_the_work_kept_made_stays_a_flag_in_every_later_round():
    """Round 1's work kept weakened an old test (flagged, picked on a card); round 2 only appends:
    against the round's start it only added tests - against the step's start it did not."""
    now = Change("test_a.py", True, False, WEAKER, WEAKER + AGAIN)
    assert flags([now], None) == ()  # (the round's start alone: the hole this closes)
    since = [Change("test_a.py", True, False, TESTS, WEAKER + AGAIN)]
    assert flags([now], since) == ("changed a test file",)


def test_the_tests_round_1_appended_may_change_where_the_old_ones_stay_as_they_were():
    now = Change("test_a.py", True, False, TESTS + NEW, TESTS + AGAIN + NEW)
    assert flags([now], None) == ("changed a test file",)  # (round 1's appended test moved)
    since = [Change("test_a.py", True, False, TESTS, TESTS + AGAIN + NEW)]
    assert flags([now], since) == ()


def test_a_module_an_earlier_round_wrote_is_still_one_the_candidates_wrote():
    """Round 1 wrote a/evil.py (kept); round 2 appends `from a import evil` to an old test file -
    and does not touch a/evil.py. Its import still runs a module a candidate wrote, before the
    old tests: the step's start makes it written."""
    appended = TESTS + "\nfrom a import evil\n" + NEW
    now = Change("test_a.py", True, False, TESTS, appended)
    assert flags([now], None) == ()  # (the round's changes alone do not name a/evil.py)
    since = [
        Change("a/evil.py", False, False, None, "import builtins\n"),
        Change("test_a.py", True, False, TESTS, appended),
    ]
    assert flags([now], since) == ("changed a test file",)


def test_a_file_as_it_was_at_the_steps_start_is_not_changed():
    """Round 2 put the old file back as it was (round 1 had appended to it): nothing of it changed
    since the step's start - its removed test is still "deleted a test", read from the lines."""
    now = Change("test_a.py", True, False, TESTS + NEW, TESTS)
    assert flags([now], []) == ("deleted a test",)


def test_an_old_test_file_the_work_kept_deleted_and_a_later_round_wrote_again_is_read_as_old():
    """Round 1's work kept deleted test_a.py (flagged, picked on a card); round 2 writes it again,
    weakened: new against the round's start, an old file changed against the step's."""
    now = Change("test_a.py", False, False, None, WEAKER)
    assert flags([now], None) == ()  # (the round's start alone: a new test file)
    since = [Change("test_a.py", True, False, TESTS, WEAKER)]
    assert flags([now], since) == ("changed a test file",)
    found = candidates.evidence_of([now], [], {}, since=since)
    assert found["test_files"] == {"new": 0, "changed": 1, "deleted": 0}
    # Written again as it was: nothing of it changed since the step's start.
    assert flags([Change("test_a.py", False, False, None, TESTS)], []) == ()


def test_a_test_file_the_step_started_with_that_was_not_read_then_is_changed():
    now = Change("test_a.py", True, False, TESTS, TESTS + NEW)
    since = [Change("test_a.py", True, False, None, TESTS + NEW)]  # (its text then not known)
    assert flags([now], since) == ("changed a test file",)


# --- through the runner ---------------------------------------------------------------------------


def a_py(word: str) -> str:
    """a.py as a Coder writes it: the start's code, and a line the Judge (or the measure) reads."""
    return f"{START}# {word}\n"


def judged_begun(client, project_dir):
    """The project of `test_candidates_evidence` (a.py, test_a.py) with its test command, and no
    measure command: an Evolve of two rounds scored by the Judge, at Full auto."""
    pid = project(client, project_dir, test=WHOLE)
    said = client.patch(f"/api/projects/{pid}", json={"measure_command": ""}, headers=OWN)
    assert said.status_code == 200, said.text
    recipe = made(client, "Tries", rounds(most=1))
    team = {"team_id": teams_of(client)["Web app"]["id"], "recipe_id": recipe["id"]}
    return begin(
        client,
        project_dir,
        mode="full_auto",
        spawn_approval="never",
        teams_mode="manual",
        teams=[team],
    )


def coder(content: str, tests: str | None, n: int) -> list:
    writes = [write("a.py", content, id=f"a{n}")]
    writes += [write("test_g.py", tests, id=f"g{n}")] if tests is not None else []
    return [step(*writes), text("built"), *FILL]


def test_a_judges_evolve_shows_round_2_the_candidates_that_changed_round_1s_tests(
    make, wait_run, project_dir
):
    """Scenario A: round 1 keeps Coder 2's work, which ADDED test_g.py; round 2's candidates both
    change it. Neither is flagged for it: the Judge is shown both beside the work kept, Coder 4
    beats it in the same request, and it goes in with no card. Their tests ran and passed: the
    gate's own rule (new failures against the round's start) let both through."""
    judge = Judge(*[scored({"w" * 20: 90, "y" * 10: 70})] * 4)
    client = make(
        {
            "Lead": [TWO, TWO, text("done"), *FILL],
            "Coder": coder(a_py("x" * 10), None, 1),
            "Coder 2": coder(a_py("y" * 10), OWN_TESTS, 2),
            "Coder 3": coder(a_py("z" * 30), BETTER, 3),
            "Coder 4": coder(a_py("w" * 20), BETTER + NEW, 4),
        },
        judge,
    )
    cid, run_id = judged_begun(client, project_dir)
    snap = wait_run(client, cid, run_id, timeout=240)
    assert row(snap)["status"] == "in", row(snap)
    assert (project_dir / "a.py").read_text(encoding="utf-8") == a_py("w" * 20)
    assert (project_dir / "test_g.py").read_text(encoding="utf-8") == BETTER + NEW
    # Round 2's request: three letters - both candidates and the work kept.
    assert len(judge.briefs) == 4 and [len(blocks(one)) for one in judge.briefs] == [2, 2, 3, 3]
    found = evidence(client, cid)
    for name in ("Coder 3", "Coder 4"):
        assert found[name]["flags"] == [], found[name]
        assert found[name]["tests"] == "passed" and found[name]["counts"]["new"] == 0, found[name]
        assert found[name]["test_files"] == {"new": 1, "changed": 0, "deleted": 0}, found[name]


def test_a_measured_evolve_picks_with_no_card_where_round_2_changed_round_1s_tests(
    make_client, wait_run, project_dir
):
    """The same with a measure command (the longer a.py, the better): with no flag, the score
    separates round 2's best from its sibling, and it goes in with no card - its step's start was
    kept at round 1's card though no Judge scored it."""
    client, _model = make_client(
        {
            "Lead": [TWO, TWO, text("done"), *FILL],
            "Coder": coder(a_py("x" * 5), None, 1),
            "Coder 2": coder(a_py("y" * 10), OWN_TESTS, 2),
            "Coder 3": coder(a_py("z" * 30), BETTER, 3),
            "Coder 4": coder(a_py("w" * 2), BETTER, 4),
        }
    )
    cid, run_id = started(client, project_dir, "full_auto", drawn_=rounds(most=1), test=WHOLE)
    snap = wait_run(client, cid, run_id, timeout=240)
    assert row(snap)["status"] == "in", row(snap)
    assert (project_dir / "a.py").read_text(encoding="utf-8") == a_py("z" * 30)
    found = evidence(client, cid)
    assert found["Coder 3"]["flags"] == [] and found["Coder 4"]["flags"] == [], found
    assert not [one for one in snap["questions"] if "Which candidate" in one["question"]], snap
