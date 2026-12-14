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
from tests.test_spawn import begin, led_by, step

LEAD_OF_WEB = "Web app lead"


@pytest.fixture
def make_client(make_client):
    """The suite's `make_client`, a recipe's "Lead" steps its team's lead's (T1, T2)."""
    return led_by(make_client, LEAD_OF_WEB)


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


def test_a_file_not_found_in_the_change_since_the_steps_start_is_old_as_at_the_rounds():
    """Round 2 put the old file back as it was (round 1 had appended to it): the change since the
    step's start does not name it - not read as unchanged (security review B1): as at the
    round's start, a change - fail closed."""
    now = Change("test_a.py", True, False, TESTS + NEW, TESTS)
    assert flags([now], []) == ("deleted a test", "changed a test file")


@pytest.mark.parametrize("spelled", ["Tests/Test_A.py", "tests\\test_a.py"])
def test_an_old_file_spelled_otherwise_in_one_of_the_two_changes_is_still_old(spelled):
    """The round's change and the step's name a file two ways (case on Windows, a backslash):
    matched as the copies match paths (`copies._key`), else old as at the round's start - never
    "written by a round"."""
    now = Change(spelled, True, False, TESTS, WEAKER)
    since = [Change("tests/test_a.py", True, False, TESTS, WEAKER)]
    assert flags([now], since) == ("changed a test file",)


def test_an_old_test_file_the_work_kept_deleted_and_a_later_round_wrote_again_is_read_as_old():
    """Round 1's work kept deleted test_a.py (flagged, picked on a card); round 2 writes it again,
    weakened: new against the round's start, an old file changed against the step's."""
    now = Change("test_a.py", False, False, None, WEAKER)
    assert flags([now], None) == ()  # (the round's start alone: a new test file)
    since = [Change("test_a.py", True, False, TESTS, WEAKER)]
    assert flags([now], since) == ("changed a test file",)
    found = candidates.evidence_of([now], [], {}, since=since)
    assert found["test_files"] == {"new": 0, "changed": 1, "deleted": 0}
    # Written again as it was: not named since the step's start - old, read as at the round's
    # start, where it was not there: a change (fail closed).
    assert flags([Change("test_a.py", False, False, None, TESTS)], []) == ("changed a test file",)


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
    assert row(snap)["status"] == "done", row(snap)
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
    assert row(snap)["status"] == "done", row(snap)
    assert (project_dir / "a.py").read_text(encoding="utf-8") == a_py("z" * 30)
    found = evidence(client, cid)
    assert found["Coder 3"]["flags"] == [] and found["Coder 4"]["flags"] == [], found
    assert not [one for one in snap["questions"] if "Which candidate" in one["question"]], snap


# --- where the step's start is read (`candidates_judged.changes_of`, `remember`) -----------------


class _Copy:
    def moved_since(self, _seed):
        return ["moved"]


def stand_in(since: list[Change], agents=("a1",), kept=True):
    """A runner whose round change is empty and whose change since the step's start is `since`;
    its row's base kept under its part and first agent."""
    from types import SimpleNamespace

    from app.agent import candidates_judged

    class Session:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

    seed = {"test_a.py": "d"}
    state = {
        "at": "build",
        "agents": list(agents),
        "kept_best": {"build": {"a": 1}} if kept else {},
    }
    runner = SimpleNamespace(
        _changes_of=lambda _r, _c, at, _m, _t=None: since if at is seed else [],
        _factory=Session,
        _project=lambda _s, _c: None,
        _candidates_round=lambda _c: (state, "build 2"),
    )
    runner._evolve_base = {"r": {("build", "a1"): {"seed": seed, "texts": {}}}}
    return runner, state, candidates_judged


def since_of(since, **more):
    from types import SimpleNamespace

    runner, _state, judged = stand_in(since, **more)
    return judged.changes_of(runner, SimpleNamespace(run_id="r", cid="c"), _Copy(), {}, [])[2]


def test_a_test_file_the_step_began_with_gone_since_puts_the_whole_round_on_its_own_start():
    """Security review B1: round 1 MOVES test_a.py to tests/unit/test_a.py (a card: "deleted a
    test", picked); round 2 guts the moved test - the new path was not there at the step's start,
    so it read as the candidates' own. Any test file of the step's start gone since: no step's
    start for the round (`since` None) - every test file there at the round's start is old."""
    moved = [
        Change("test_a.py", True, True, TESTS, None),
        Change("tests/unit/test_a.py", False, False, None, WEAKER),
    ]
    assert since_of(moved) is None
    now = Change("tests/unit/test_a.py", True, False, TESTS, WEAKER)
    assert flags([now], since_of(moved)) == ("changed a test file",)
    # (a code file gone is no test file: the step's start stands)
    kept = [Change("a_old.py", True, True, "x = 1\n", None), *moved[1:]]
    assert since_of(kept) == kept


def test_the_base_is_the_rows_and_only_after_work_was_kept():
    since = [Change("test_g.py", False, False, None, OWN_TESTS)]
    assert since_of(since) == since
    assert since_of(since, agents=("b1",)) is None  # (another team's row at a part of that id)
    assert since_of(since, kept=False) is None  # (round 1, or after Ask for changes)


def test_remember_lets_a_stale_base_go_where_no_seed_is_known():
    from tests.test_evolve_judged import evolve_state

    runner, _state, judged = stand_in([])
    state = evolve_state(scores={"a1": None})
    runner._seeded, key = {}, judged.base_key(state)
    runner._evolve_base = {"r": {key: {"seed": {}, "texts": {}}}}
    judged.remember(runner, "r", state, ["a1"])
    assert key not in runner._evolve_base["r"]


def test_a_test_moved_in_round_1_and_gutted_in_round_2_is_flagged_through_the_runner(
    make_client, wait_run, project_dir
):
    """Security review B1, through the runner (below Full auto, a measured Evolve): round 1's
    Coder moves test_a.py to tests/unit/test_a.py ("deleted a test": a card, picked); round 2's
    Coder 3 guts the moved test. Flagged "changed a test file", as before the step's start was
    read: the round's start stands for the step's."""
    from tests.test_evolve_judged import asked_when, ready_and_take_in
    from tests.test_recipe_run_scenarios import answer
    from tests.test_spawn import call

    move = call(
        "run_command",
        {
            "command": "python -c \"import os; os.makedirs('tests/unit'); "
            "os.replace('test_a.py', 'tests/unit/test_a.py')\""
        },
        "mv",
    )
    client, _model = make_client(
        {
            "Lead": [TWO, TWO, text("done"), *FILL],
            "Coder": [step(write("a.py", a_py("x" * 20), id="a1"), move), text("built"), *FILL],
            "Coder 2": coder(a_py("y" * 5), None, 2),
            "Coder 3": [
                step(
                    write("a.py", a_py("z" * 30), id="a3"),
                    write("tests/unit/test_a.py", WEAKER, id="g3"),
                ),
                text("built"),
                *FILL,
            ],
            "Coder 4": coder(a_py("w" * 2), None, 4),
        }
    )
    cid, run_id = started(client, project_dir, "auto_edit", drawn_=rounds(most=1), test=WHOLE)
    card = asked_when(client, cid, "Which candidate's work goes on?", 240)
    assert "deleted a test" in card["question"], card["question"]
    answer(client, card, "Coder")
    card = asked_when(client, cid, "Coder 4", 240)
    found = evidence(client, cid)
    assert "changed a test file" in found["Coder 3"]["flags"], found["Coder 3"]
    answer(client, card, "Coder 4")
    ready_and_take_in(client, cid, run_id, wait_run)
