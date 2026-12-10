"""A no-pick card's buttons (security review A3, 0.1.12): "no pick" is decided between the first
and one other, so only those level with the first on every rule but the size and the order opened
go in the order opened; the rest follow in KOLONİ's order. The first button - the one the Reviewer
looks at first (`candidates_review.after`) - is never below another. Enumerated, small."""

import itertools

from app.teams import candidates
from app.teams.candidates import Candidate
from tests.test_candidates_gate import sized

KINDS = {
    "ok": lambda: sized(3),
    "big": lambda: sized(30),
    "flag": lambda: sized(3, flags=("deleted a test",)),
    "unk": lambda: sized(3, tests="not_run"),
    "hung": lambda: sized(3, hung=True),
    "none": lambda: None,
    "held": lambda: sized(3),
}


def made(kinds) -> list[Candidate]:
    return [
        Candidate(f"C{n}", True, score, KINDS[kind](), held=kind == "held")
        for n, (kind, score) in enumerate(kinds, 1)
    ]


def below(cands, one: int, other: int) -> bool:
    """Whether `one` is below `other` on a rule before the size and the order opened."""
    ranks = candidates.judged(cands)
    return candidates._key(cands, ranks, one)[:-2] > candidates._key(cands, ranks, other)[:-2]


def test_a_no_pick_cards_first_button_is_never_below_another_and_level_ones_go_as_opened():
    no_pick = 0
    for size in (2, 3):
        for kinds in itertools.product(itertools.product(KINDS, (None, 50.0)), repeat=size):
            cands = made(kinds)
            chosen = candidates.pick(cands)
            if chosen is None or chosen[1] != candidates.NO_PICK_SAID:
                continue
            no_pick += 1
            names = candidates.options(cands, None, chosen)
            at = {one.name: n for n, one in enumerate(cands)}
            first = at[names[0]]
            assert not any(below(cands, first, at[one]) for one in names), (kinds, names)
            level = [n for n in candidates.order(cands) if not below(cands, n, first)]
            assert names[: len(level)] == [cands[n].name for n in sorted(level)], (kinds, names)
            assert sorted(names) == sorted(cands[n].name for n in candidates.order(cands))
            assert candidates.listed(cands, None, chosen) == names
    assert no_pick > 100, no_pick


def test_the_reviews_case_two_clean_and_level_first_the_flagged_last():
    cands = made([("flag", None), ("ok", None), ("ok", None)])
    chosen = candidates.pick(cands)
    assert chosen is not None and chosen[1] == candidates.NO_PICK_SAID
    assert candidates.options(cands, None, chosen) == ["C2", "C3", "C1"]
    # (all level: the order opened - none reads as first)
    cands = made([("big", None), ("ok", None)])
    assert candidates.options(cands, None, candidates.pick(cands)) == ["C1", "C2"]


def test_a_no_pick_cards_text_lists_them_as_its_buttons():
    from app.teams import evolve

    said = evolve.table({"C1": None, "C2": None, "C3": None}, {}, first=["C2", "C3", "C1"])
    assert said.startswith("C2: no score") and said.index("C3") < said.index("C1"), said
    assert candidates.listed(made([("ok", 50.0), ("ok", None)]), None, (0, "x")) == []
