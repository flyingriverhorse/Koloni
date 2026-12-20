"""K-evrim slice 1: a measure command's score, and how KOLONİ says it."""

import pytest

from app.teams.evolve import number, score_of


@pytest.mark.parametrize(
    ("output", "score"),
    [
        ("85", 85.0),
        ("compiling\nlength 12\n72.5\n", 72.5),
        ("0", 0.0),
        ("100", 100.0),
        ("  42  \n\n  \n", 42.0),  # trailing blank lines: the last line with something on it
        ("50\r\n", 50.0),
    ],
)
def test_the_last_non_empty_line_is_the_score(output, score):
    assert score_of(output) == score


@pytest.mark.parametrize(
    "output",
    [
        "",
        "\n\n",
        "oops",
        "score: 85",
        "85%",
        "-5",
        "100.5",
        "101",
        "1e2",
        "nan",
        "inf",
        "85 90",
        "85\ndone",  # the number must be the last line
    ],
)
def test_anything_else_is_no_score(output):
    assert score_of(output) is None


def test_a_score_is_said_as_a_number_or_no_score():
    assert [number(85.0), number(72.5), number(None)] == ["85", "72.5", "no score"]
