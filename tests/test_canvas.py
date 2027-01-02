"""What is drawn on a chat's Canvas (0.2.6): the one door both the Orchestrator and the user go
through (`canvas.apply`), and Undo and Redo as rows of their own."""

import copy
import math

import pytest
from sqlalchemy import select

from app import canvas
from app.canvas import NotTaken, apply
from app.db.canvas_models import CanvasRevision
from app.db.models import Conversation
from app.db.session import make_engine, make_session_factory, upgrade_db

KEY = "sk-ant-api03-" + "q" * 40
OFFERS = "| Carrier | Price |\n|---|---|\n| Ak | 62 |"


def put(*things, **more):
    return {"put": list(things), **more}


@pytest.fixture
def drawn():
    """Two texts, one in a group, and an arrow between them: the model's."""
    return apply(
        {},
        put(
            {"id": "line", "from": "offers", "to": "choice"},  # (named before they come)
            {"id": "ship", "title": "Shipping", "at": [100, 50]},
            {"id": "offers", "text": OFFERS, "in": "ship", "at": [20, 60]},
            {"id": "choice", "text": "Ak", "near": "offers"},
        ),
        "model",
    )


def test_what_both_sides_change_stays_and_says_whose_it_is(drawn):
    assert drawn["offers"] == {
        "text": OFFERS,
        "in": "ship",
        "at": [20, 60],
        "by": "model",
        "placed_by": "model",
    }
    # The user moves one and writes another; the model, which had read neither, changes a third
    # field of the first: nothing of the user's is lost.
    now = apply(drawn, put({"id": "offers", "at": [90.6, 70]}, {"id": "mine", "text": "x"}), "user")
    now = apply(now, put({"id": "offers", "text": "| new |"}), "model")
    assert now["offers"]["at"] == [91, 70] and now["offers"]["text"] == "| new |"
    assert (now["offers"]["by"], now["offers"]["placed_by"]) == ("model", "user")
    assert now["mine"] == {"text": "x", "by": "user"}
    # The same field twice: the later one.
    now = apply(now, put({"id": "mine", "text": "y"}), "model")
    assert now["mine"] == {"text": "y", "by": "model"}
    # What only moved is still whose it was.
    assert apply(drawn, put({"id": "choice", "at": [1, 2]}), "user")["choice"]["by"] == "model"


def test_who_did_it_is_never_what_the_change_says(drawn):
    forged = {"id": "choice", "text": "b", "at": [1, 1], "by": "user", "placed_by": "user"}
    assert apply(drawn, put(forged), "model")["choice"] == {
        "text": "b",
        "at": [1, 1],
        "by": "model",
        "placed_by": "model",
    }


def test_the_newest_word_on_a_place_holds(drawn):
    now = apply(drawn, put({"id": "choice", "at": [5, 5]}), "user")
    assert "near" not in now["choice"]
    now = apply(now, put({"id": "choice", "near": "offers"}), "model")
    assert "at" not in now["choice"] and now["choice"]["near"] == "offers"
    now = apply(now, put({"id": "choice", "near": None, "in": "ship"}), "model")
    assert now["choice"] == {"text": "Ak", "in": "ship", "by": "model", "placed_by": "model"}


def test_a_place_kolonis_page_chose_is_kept_as_nobodys(drawn):
    laid = {"choice": [300, 0], "offers": [9, 9], "line": [1, 1], "gone": [1, 1]}
    now = apply(drawn, put({"id": "ship", "at": [0, 0]}, laid=laid), "user")
    assert now["choice"]["at"] == [300, 0] and now["choice"]["placed_by"] == "model"
    assert now["offers"]["at"] == [20, 60]  # (it had one)
    assert now["line"] == drawn["line"] and "gone" not in now


def test_a_group_with_no_place_of_its_own_leaves_its_things_where_the_page_had_them():
    group = {"id": "g", "title": "G"}
    drew = apply({}, put(group, {"id": "a", "text": "x", "in": "g"}), "model")
    now = apply(drew, {"remove": ["g"], "laid": {"g": [200, 10], "a": [16, 44]}}, "user")
    assert now["a"]["at"] == [216, 54] and "in" not in now["a"]


def test_what_goes_takes_its_arrows_and_a_group_leaves_its_things_where_they_stood(drawn):
    assert list(apply(drawn, {"remove": ["offers", "line"]}, "model")) == ["ship", "choice"]
    assert "near" not in apply(drawn, {"remove": ["offers"]}, "user")["choice"]
    now = apply(drawn, {"remove": ["ship"]}, "user")
    assert now["offers"]["at"] == [120, 110] and "in" not in now["offers"]


@pytest.mark.parametrize(
    "bad",
    [
        {"id": "a b", "text": "x"},
        {"id": "step:3", "text": "x"},
        {"id": "x" * 41, "text": "x"},
        {"text": "no id"},
        "words",
        {"id": "a"},
        {"id": "a", "text": "  "},
        {"id": "a", "text": 3},
        {"id": "a", "text": "x" * 8_001},
        {"id": "a", "text": "x", "title": "y"},
        {"id": "offers", "title": "a group now"},
        {"id": "offers", "text": None},
        {"id": "a", "from": "offers"},
        {"id": "a", "from": "offers", "to": "step:3"},
        {"id": "a", "from": "offers", "to": "line"},
        {"id": "a", "from": "offers", "to": "offers"},
        {"id": "line", "at": [1, 1]},
        {"id": "a", "text": "x", "near": "agent:Coder"},
        {"id": "a", "text": "x", "near": "a"},
        {"id": "a", "text": "x", "in": "offers"},
        {"id": "a", "title": "x", "in": "ship"},
        {"id": "a", "text": "x", "at": [1]},
        {"id": "a", "text": "x", "at": [1, math.nan]},
        {"id": "a", "text": "x", "at": [True, 1]},
        {"id": "a", "text": "x", "at": [1, 10**9]},
        {"id": "a", "text": "x", "at": [1, 10**400]},
        {"id": "a", "text": "x", "size": [10, 10**9]},
        {"id": "a", "text": "x", "size": [math.nan, 90]},
        {"id": "a", "text": "x", "html": "<b>"},
    ],
)
def test_one_bad_thing_refuses_all_of_a_change(drawn, bad):
    before = copy.deepcopy(drawn)
    with pytest.raises(NotTaken):
        apply(drawn, put({"id": "good", "text": "x"}, bad, remove=["choice"]), "model")
    assert drawn == before


def test_all_that_is_wrong_is_told_at_once_and_nothing_twice(drawn):
    chart = {"file": "a.txt", "as": "pie", "y": "loss"}
    with pytest.raises(NotTaken) as told:
        apply(
            drawn,
            put(
                {"id": "a", "text": 3, "html": "<b>", "at": [1]},
                {"id": "c", "chart": chart},
                {"id": "step:run1:3", "title": "Done", "mark": "yes"},
                {"id": "line", "to": "gone"},
                {"id": "b", "text": "x", "near": "a"},  # (`a` is refused itself: no second fault)
                remove=["nobody"],
            ),
            "model",
        )
    faults = str(told.value).split("; ")
    assert sorted(one.split(":")[0] for one in faults) == sorted(
        ["a"] * 3 + ["c"] * 3 + ["step"] * 2 + ["line", "remove"]
    ), faults


def test_a_size_under_the_least_is_the_least():
    now = apply({}, put({"id": "a", "text": "x", "size": [300, 20]}), "model")
    assert now["a"]["size"] == [300, 80]


def test_what_lies_over_another_is_known_where_both_have_a_place():
    things = [
        {"id": "story", "text": "x", "at": [0, 0], "size": [400, 300]},
        {"id": "late", "text": "x", "at": [390, 290]},
        {"id": "ship", "title": "S", "at": [300, 100], "size": [200, 200]},
        {"id": "within", "text": "x", "in": "ship", "at": [20, 50]},
        {"id": "beside", "text": "x", "near": "story"},
        {"id": "clear", "text": "x", "at": [900, 0]},
        {"id": "step:run1:3", "at": [0, 0]},
    ]
    now = apply({}, put(*things), "model")
    assert canvas.over_each_other(now, [*now]) == [
        ("ship", "story"),  # (a group under the rest, whichever was put first)
        ("ship", "late"),
        ("story", "late"),
    ]
    assert canvas.over_each_other(now, ["clear", "within", "beside"]) == []
    # What it holds makes a group bigger; folded it is its title, and what is in it is not seen.
    grown = apply(now, put({"id": "within", "at": [700, 50]}), "user")
    assert canvas.over_each_other(grown, ["clear"]) == []
    assert ("ship", "clear") in canvas.over_each_other(
        apply(grown, put({"id": "clear", "at": [1000, 200]}), "user"), ["clear"]
    )
    shut = apply(now, put({"id": "ship", "fold": True, "at": [300, 310]}), "model")
    assert canvas.over_each_other(shut, ["ship"]) == [("ship", "late")]


@pytest.mark.parametrize("bad", [{"remove": ["nobody"]}, {"remove": "ship"}, {"remove": [["x"]]}])
def test_what_is_not_there_cannot_go(drawn, bad):
    with pytest.raises(NotTaken):
        apply(drawn, bad, "user")


def test_a_box_of_the_work_is_placed_and_never_rewritten(drawn):
    box = "step:run1:3"
    now = apply(drawn, put({"id": box, "in": "ship", "at": [20, 200], "mark": True}), "model")
    assert now[box] == {"in": "ship", "at": [20, 200], "mark": True, "placed_by": "model"}
    # Out of the group by the user's hand: what was not said of it stays.
    now = apply(now, put({"id": box, "in": None, "at": [5, 5]}), "user")
    assert now[box] == {"at": [5, 5], "mark": True, "placed_by": "user"}
    # A group that goes leaves the work's boxes to the map, not where the group stood.
    held = apply(drawn, put({"id": box, "in": "ship", "at": [20, 200]}), "model")
    assert box not in apply(held, {"remove": ["ship"]}, "user")
    # Nothing said of it any more: no entry.
    assert box not in apply(now, put({"id": box, "at": None, "mark": False}), "user")
    for bad in (
        {"id": box, "text": "done"},
        {"id": box, "title": "Done"},
        {"id": box, "near": "offers"},
        {"id": box, "holds": "done"},
        {"id": box, "mark": "yes"},
        {"id": box, "in": "choice"},
        {"id": "choice", "near": box},
        {"id": "choice", "fold": True},
        {"id": "ship", "holds": "broken"},
        {"id": "a b:c", "at": [1, 1]},
    ):
        with pytest.raises(NotTaken):
            apply(now, put(bad), "model")
    with pytest.raises(NotTaken):
        apply(now, {"remove": [box]}, "model")


def test_a_group_that_fills_itself_takes_no_box_put_in_it(drawn):
    boxes = [{"id": "agent:a1", "in": "ship"}, {"id": "step:r:3", "in": "ship", "mark": True}]
    now = apply(drawn, put(*boxes), "user")
    now = apply(now, put({"id": "ship", "holds": "done", "fold": True}), "model")
    assert (now["ship"]["holds"], now["ship"]["fold"]) == ("done", True)
    # What was put in it by name goes back to standing as it stands; a text stays.
    assert "agent:a1" not in now and now["step:r:3"] == {"mark": True}
    assert now["offers"]["in"] == "ship"
    assert apply(now, put({"id": "agent:a1", "in": "ship"}), "user") == now
    now = apply(now, put({"id": "ship", "holds": None, "fold": False}), "user")
    assert not now["ship"].keys() & {"holds", "fold"}
    assert apply(now, put({"id": "agent:a1", "in": "ship"}), "user")["agent:a1"]["in"] == "ship"


def test_the_canvas_has_an_end():
    many = [{"id": f"n{at}", "text": "x"} for at in range(200)]
    now = apply({}, put(*many), "model")
    with pytest.raises(NotTaken, match="200 things"):
        apply(now, put({"id": "more", "text": "x"}), "user")
    long = [{"id": f"n{at}", "text": "x" * 8_000} for at in range(63)]
    with pytest.raises(NotTaken, match="500,000"):
        apply({}, put(*long), "model")


def test_a_secret_is_masked_and_a_table_keeps_its_lines():
    table = (
        f"| Key | Of |\n|---|---|\n| {KEY} | the shop |\n\n```mermaid\nflowchart LR\n  A --> B\n```"
    )
    now = apply({}, put({"id": "a", "text": table}, {"id": "b", "title": f"x\n{KEY}"}), "model")
    assert KEY not in str(now) and now["a"]["text"] == table.replace(KEY, "***")
    assert now["b"]["title"] == "x ***"


@pytest.mark.parametrize(
    "before", ["Authorization: Bearer", "password:", "password: ", "api_key ="]
)
@pytest.mark.parametrize("line", ["\n", "\r\n", "\n  "])
def test_a_secret_on_the_line_after_its_name_is_masked_too(before, line):
    now = apply({}, put({"id": "a", "text": f"{before}{line}tr0ub4dorandthree\nmore"}), "model")
    assert now["a"]["text"] == f"{before}{line}***\nmore"


def test_what_follows_a_name_is_left_where_it_is_no_value():
    for text in ("| Name | Secret:\n|------|-------|\n| a | b |", "The password:\n\nAnything goes"):
        assert apply({}, put({"id": "a", "text": text}), "model")["a"]["text"] == text


def test_the_users_words_over_the_models_say_so_until_it_writes_them_anew():
    drew = apply({}, put({"id": "a", "text": "one", "changed": True}), "model")
    assert "changed" not in drew["a"]
    theirs = apply(drew, put({"id": "a", "text": "two"}), "user")
    assert (theirs["a"]["by"], theirs["a"]["changed"]) == ("user", True)
    assert "changed" not in apply(theirs, put({"id": "a", "text": "three"}), "model")["a"]
    assert "changed" not in apply({}, put({"id": "b", "text": "own"}), "user")["b"]


# --- Undo and Redo ----------------------------------------------------------------------


@pytest.fixture
def chat(tmp_path):
    db = tmp_path / "x.db"
    upgrade_db(db)
    with make_session_factory(make_engine(db))() as session:
        session.add(Conversation(id="c", title="c"))
        session.commit()
        yield session


def note(session, words, by="user"):
    return canvas.change(session, "c", put({"id": "n", "text": words}), by)


def words(session):
    return canvas.standing(session, "c").things.get("n", {}).get("text")


def test_undo_and_redo_go_through_every_change_whoever_made_it(chat):
    assert canvas.ways(chat, "c") == {"undo": None, "redo": None}
    assert [note(chat, "one", "model"), note(chat, "two"), note(chat, "three")] == [1, 2, 3]
    assert note(chat, "three") is None  # (nothing changed: no row)
    seen = []
    for way in ("undo", "undo", "redo", "redo"):
        canvas.go(chat, "c", way, "user")
        seen.append(words(chat))
    assert seen == ["two", "one", "two", "three"]
    with pytest.raises(NotTaken):
        canvas.go(chat, "c", "redo", "user")
    # Down to the empty Canvas, and no further.
    for left in ("two", "one", None):
        canvas.go(chat, "c", "undo", "user")
        assert words(chat) == left
    with pytest.raises(NotTaken):
        canvas.go(chat, "c", "undo", "user")
    canvas.go(chat, "c", "redo", "user")
    assert words(chat) == "one"
    assert chat.scalars(select(CanvasRevision.seq)).all() == [*range(1, 12)]  # (all on record)


def test_a_change_after_an_undo_takes_the_place_of_what_was_undone(chat):
    for one in ("one", "two", "three"):
        note(chat, one)
    canvas.go(chat, "c", "undo", "user")
    note(chat, "else", "model")
    assert canvas.ways(chat, "c")["redo"] is None
    seen = []
    for way in ("undo", "undo", "redo", "redo"):
        canvas.go(chat, "c", way, "user")
        seen.append(words(chat))
    assert seen == ["two", "one", "two", "else"]  # ("three" never comes back)
    assert canvas.ways(chat, "c")["redo"] is None
