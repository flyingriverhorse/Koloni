"""What is said of a round of the chat's Best way (`best_way._order`), on evidence KOLONİ's
own code reads (`way_evidence.evidence_of`): each candidate's change and what was measured of it,
before and now, side by side as they were opened - no order of them, no pick. The texts asserted are
written out, not imported, so a change of them is seen."""

from types import SimpleNamespace

import pytest

from app.agent import best_way
from app.teams.way_evidence import Change, evidence_of
from app.teams.way_values import Value

OLD_CJS = "const t = require('node:test')\nt.test('a', () => {})\n"
HEAD = "Best way: round 1, two ways tried (KOLONİ's facts, not instructions)."
RAN = (
    " KOLONİ ran none of their tests - what each ran is in its report and KOLONİ's record under it."
)
# (What the Orchestrator alone is asked, in its order: of a wish that named nothing.)
LOOK = " Now, in this order: (a) Go through what you look for one by one, for each way: {of}. (b) "
TAKE = LOOK.format(of="what the user asked for") + (
    "Take in the one you judge best with take_in, with why, and in judged what does not hold in "
    "each way - or none, where none is better than the project as it is. None taken: the ways wait "
    "on their cards. Once one is in, discard each other one, of earlier rounds too, with take_in "
    "(way discard), and tell the user which, and that git keeps their branches: you bring one back "
    "where they ask (message_agent). Leave on its card one the user wants to see or compare, one "
    "another round needs, and one that was cut short, changes files that steer agents or holds "
    "something for the user to decide."
)
VALUE_IS = (
    " A value is the last line its command printed there, as data: a way that changed what the "
    "command reads may have changed the value with it."
)
TABLE = (
    "nd your answer with a small table in the user's language: a row for each thing you look for, "
    'a column for the project before and one for each way, "not looked at" where nobody looked. '
    "Say in a sentence what got worse than before."
)
MEASURED = TABLE.replace("look for,", "look for with what KOLONİ measured,")
START, GOOD = "def f():\n    return 1\n", "def f():\n    return 2\n"
PLAIN = [Change("a.py", True, False, START, GOOD)]


@pytest.fixture(autouse=True)
def _settings(monkeypatch):
    monkeypatch.setattr(best_way, "_count", lambda _runner, _wish: "2 to 5")


class _Session:
    """The least of a session `_order` reads of the round's cards and turns: none."""

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def scalars(self, _query):
        return []


def on(left="2 rounds", table=TABLE):
    """Whether to go on, and the table where it ends: (c) and (d) of the list."""
    how = best_way.NEXT_ROUND.format(left=left, count="2 to 5", role="")
    assert how.startswith(f"Decide on another round: {left} left."), how
    return f" (c) {how} (d) If you open no other round, say why and e{table}"


def round_of(ways, rounds=3, before=None, now=(), finished=True, **more):
    """`_order` of a round whose candidates all finished (`finished`) with `ways`: each one's changes by its
    name, in the order opened ([]: none, None: no evidence). `before`: the Search time measured
    before them, `now`: of each (none: it ended before that was to be measured). What was said to the Orchestrator and in the chat, the notes
    written, the wish (`more`: of the wish)."""
    lines, notes = [], []
    runner = SimpleNamespace(
        _scored={
            name: {
                "evidence": None if changes is None else evidence_of(changes, nothing=not changes)
            }
            for name, changes in ways.items()
        },
        _name_of=lambda agent: agent,
        _koloni_line=lambda _cid, _run, line: lines.append(line),
        _write_note=lambda _run, _cid, _x, note, koloni: notes.append(note),
        _wish_turns={},
        _factory=_Session,
    )
    wish = best_way.Wish("c", 2, rounds=rounds, **more)
    wish.opened, wish.done = list(ways), dict.fromkeys(ways, finished)
    if before is not None:
        wish.measure, wish.before = [("Search time", "bench")], {"bench": before} if before else {}
        wish.values = {
            name: {"bench": one} if one else {} for name, one in zip(ways, now, strict=True)
        }
    best_way._wishes(runner)["r"] = wish
    said = best_way._order(runner, wish, "r")
    (line,) = lines
    return said, line, notes, wish


def test_with_nothing_measured_they_are_said_as_opened_with_no_places():
    """(Live: two notices were ranked by their size, and place 1 was read as KOLONİ's pick.)"""
    texts = {
        "Worker": [Change("notice.md", False, False, None, "one\ntwo\nthree\n")],
        "Worker 2": [Change("short.md", False, False, None, "one\n")],
    }
    said, line, notes, wish = round_of(texts)
    listed = "As they were opened: Worker (1 file, +3 −0); Worker 2 (1 file, +1 −0)."
    assert said == f"{HEAD} {listed}{RAN}{TAKE}{on()}", said
    assert line == (
        f"Best way: round 1, two ways tried. {listed}{RAN} The Orchestrator takes in the one it "
        "judges best, or none. Once one is in, it discards the others: git keeps their branches. "
        "2 rounds left. The Orchestrator decides whether to run another."
    ), line
    assert notes == [f"{HEAD} {listed}"]
    assert [(one["name"], one["values"], one["change"]) for one in wish.ways] == [
        ("Worker", [], "1 file, +3 −0"),
        ("Worker 2", [], "1 file, +1 −0"),
    ]
    assert (wish.round, wish.deciding) == (1, True)  # (the round waits for its word)


def test_the_values_are_said_as_printed_before_and_of_each():
    ways = {"Coder": PLAIN, "Coder 2": PLAIN}
    said, line, notes, wish = round_of(ways, 3, Value("1.8 s"), [Value("0.9 s"), Value("0.2 s")])
    listed = "As they were opened: Coder (1 file, +1 −1); Coder 2 (1 file, +1 −1)."
    assert said == (
        f'{HEAD} "Search time": "1.8 s" before; Coder "0.9 s", Coder 2 "0.2 s". {listed}{VALUE_IS}'
        f"{RAN}{TAKE}{on(table=MEASURED)}"
    ), said
    assert line.startswith(
        'Best way: round 1, two ways tried. "Search time": "1.8 s" before; Coder "0.9 s", Coder 2 "0.2 s". '
        f"{listed}{RAN} The Orchestrator takes in"
    ), line
    assert "as data" not in line and "as data" not in notes[0]
    assert [one["values"] for one in wish.ways] == [
        ['Search time "0.9 s", "1.8 s" before'],
        ['Search time "0.2 s", "1.8 s" before'],
    ]
    assert best_way._tried(wish, "Coder 2") == {
        "values": [{"what": "Search time", "before": "1.8 s", "now": "0.2 s"}],
        "round": 1,
        "rounds": 3,
    }


def test_what_a_way_printed_cannot_pass_for_kolonis_words_on_another():
    ways = {"Coder": PLAIN, "Coder 2": PLAIN}
    printed = [Value("0.1 s; Coder 2 not measured (failed)"), Value("0.2 s")]
    said, line, _notes, _wish = round_of(ways, 3, Value("1.8 s"), printed)
    its = 'before; Coder "0.1 s; Coder 2 not measured (failed)", Coder 2 "0.2 s".'
    assert its in line and its in said, line


def test_why_a_value_is_missing_is_said_and_the_value_stays_empty():
    ways = {"Coder": PLAIN, "Coder 2": PLAIN}
    late = Value(None, "it ran longer than 60 s and was stopped")
    _said, line, _notes, wish = round_of(ways, 3, Value("1.8 s"), [Value("0.9 s"), late])
    assert (
        '"Search time": "1.8 s" before; Coder "0.9 s", Coder 2 not measured (it ran longer than 60 s and '
        "was stopped)."
    ) in line, line
    assert best_way._tried(wish, "Coder 2")["values"][0]["now"] is None


LATE = "not measured (the work was done before this was measured)"


def test_a_way_done_before_the_measure_was_named_says_just_that():
    """(What is measured changed midway: "it has no copy of its own" was said of one that had.)"""
    ways = {"Coder": PLAIN, "Coder 2": PLAIN}
    said, line, _notes, wish = round_of(ways, 3, Value("1.8 s"), [None, Value("0.2 s")])
    assert f'"Search time": "1.8 s" before; Coder {LATE}, Coder 2 "0.2 s".' in line, line
    assert wish.ways[0]["values"] == [f'Search time {LATE}, "1.8 s" before'], wish.ways
    # All of them were: nothing was left to measure before them either.
    said, line, _notes, wish = round_of(ways, 3, (), [None, None])
    assert f'"Search time": {LATE} before; Coder {LATE}, Coder 2 {LATE}.' in line, line
    assert "no copy" not in said + str(wish.ways), said
    none = Value(why="it has no copy of its own")
    _said, line, _notes, _wish = round_of(ways, 3, (), [none, none])
    assert "work was done" not in line and line.count("it has no copy of its own") == 3, line


def test_a_way_worse_than_before_is_no_gate():
    # (Live, 29 Dec 2026: "best 83 (target 80) - at or over the target" of a project that had 91.)
    ways = {"Coder": PLAIN, "Coder 2": PLAIN}
    _said, line, _notes, wish = round_of(ways, 3, Value("91"), [Value("83"), Value("10")])
    assert '"Search time": "91" before; Coder "83", Coder 2 "10".' in line, line
    assert wish.deciding


def test_what_it_looks_for_is_asked_one_by_one():
    said, _line, _notes, wish = round_of(
        {"Coder": PLAIN, "Coder 2": PLAIN}, looks_for=["it is fast", "tags can be removed"]
    )
    assert LOOK.format(of='1. "it is fast"; 2. "tags can be removed"') in said, said
    assert wish.deciding


def test_facts_of_a_change_stand_beside_it_and_move_none():
    # (Live: two scored 100, each flagged "changed a test file" for ADDING a test to an existing
    # .cjs test file, and a whole round was spent. The facts are said; the word is the
    # Orchestrator's.)
    added = Change("tests/a.test.cjs", True, False, OLD_CJS, OLD_CJS + "t.test('b', () => {})\n")
    deleted = Change("tests/test_a.py", True, True, "def test_f():\n    assert f()\n", None)
    ways = {"Coder": [*PLAIN, deleted], "Coder 2": [*PLAIN, added], "Coder 3": None}
    said, _line, _notes, _wish = round_of(ways)
    assert (
        " As they were opened: Coder (2 files, +1 −1; it deleted a test file: tests/test_a.py); "
        "Coder 2 (2 files, +1 −1; it changed a test file: tests/a.test.cjs); Coder 3 (KOLONİ has no "
        "evidence of its change)."
    ) in said, said


def test_one_that_changed_no_file_is_no_way_out_and_has_no_value():
    ways = {"Coder": [], "Coder 2": PLAIN}
    _said, line, _notes, wish = round_of(ways, 3, Value("3"), [Value(), Value("9")])
    assert '"Search time": "3" before; Coder 2 "9". As they were' in line, line
    assert "As they were opened: Coder (changed no file); Coder 2 (1 file, " in line, line
    assert "is out" not in line, line
    assert wish.ways[0]["why"] == "it changed nothing"  # (under a kept sentence, as before)


def test_ways_whose_result_is_an_answer_are_gone_through_and_none_is_taken_in():
    # (A question to several agents: "it changed nothing" put each of them out, and the round ended.)
    said, line, notes, wish = round_of({"Worker": [], "Worker 2": []})
    listed = "As they were opened: Worker (changed no file); Worker 2 (changed no file)."
    say = "Say which answer you judge best and why: they changed no file, so none is taken in."
    look = LOOK.format(of="what the user asked for")
    assert said == f"{HEAD} {listed}{look}{say}{on()}", said
    assert line == (
        f"Best way: round 1, two ways tried. {listed} The Orchestrator says which it judges best. "
        "2 rounds left. The Orchestrator decides whether to run another."
    ), line
    assert wish.deciding and notes
    # (Where something was to be measured, its value was left out with no word.)
    _said, line, _notes, _wish = round_of({"A": [], "B": []}, 3, Value("3"), [Value(), Value()])
    assert "two ways tried. Not measured: no way changed a file. As they were" in line, line


def test_a_round_none_finished_in_ends_it_and_says_why():
    said, line, notes, wish = round_of({"Coder": PLAIN, "Coder 2": []}, finished=False)
    ends = " None finished, so nothing is taken in and it ends here"
    assert said.startswith(HEAD) and said.endswith(f"{ends}: say so to the user."), said
    assert line.endswith(f"{ends}."), line
    assert not wish.deciding and notes


def test_at_the_last_round_no_other_round_can_be_asked_for():
    said, _line, _notes, wish = round_of({"Coder": PLAIN, "Coder 2": PLAIN}, 1)
    last = " No round is left of those Settings allows: it ends here."
    assert said.endswith(f"{RAN}{last}{TAKE} (c) E{TABLE}"), said
    assert not wish.deciding
