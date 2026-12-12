"""What the user pasted is never their ask for a push (k-yapistir): the page marks which characters
of a message were pasted (`MessageIn.pasted`), KOLONİ keeps them with it (`Message.pasted`) and the
day's push question never quotes a line that holds one (`push_ask.cut`, `push_words`) - such a
line can only take an ask back. A mark it cannot read, or none, makes the whole message pasted."""

import json
from pathlib import Path

import pytest

from app.agent import push_words
from app.db.models import Message
from app.judge import push_ask
from tests.keyed import NO_ORIGIN, OWN
from tests.test_chat_flow import text
from tests.test_message_origin import chat_at, over

FIXTURE = json.loads((Path(__file__).parent / "data" / "pasted_marks.json").read_text("utf-8"))[
    "cases"
]


@pytest.mark.parametrize("case", FIXTURE, ids=[one["note"] for one in FIXTURE])
def test_the_server_cuts_the_very_characters_the_page_marked(case):
    # (the page's half: frontend/src/chat/pastedMarks.test.ts, on the same steps; code points
    # both sides - an emoji before a paste, a dotted İ, two emoji sharing a UTF-16 unit)
    marked = push_ask.ranges(case["content"], case["pasted"])
    assert marked == case["pasted"]
    assert [case["content"][start:end] for start, end in marked] == case["pieces"]
    # (what may be quoted: the lines with no pasted character - a line that mixes goes whole)
    typed, _lines = push_ask.cut(case["content"], marked)
    assert typed == case["typed"]
    assert all(
        "push" not in plain for _shown, plain in push_ask.prose(typed) if "glued" in case["note"]
    )


def test_offsets_are_of_the_words_as_sent_and_kept_as_offsets_of_what_is_kept():
    # (Python strips characters JavaScript's trim leaves - a file separator, U+001C - and the
    # other way round: the server measures the string it was sent, then its own strip)
    sent = "\x1c ok push it \x1c"
    assert push_ask.ranges(sent, [[5, 12]]) == [[3, 10]]
    assert push_ask.cut(sent.strip(), [[3, 10]]) == ("", ["ok push it"])
    assert push_ask.ranges(" ok", [[0, 1]]) == []  # (only what the strip took)
    assert push_ask.ranges("ok", []) == []


@pytest.mark.parametrize(
    "given",
    [
        "[[0, 2]]",
        {"0": 2},
        [[0, 2, 3]],
        [(0, 2)],
        [[True, 2]],
        [[0, 2.0]],
        [[0, "2"]],
        [[2, 2]],
        [[3, 2]],
        [[-1, 2]],
        [[0, 9]],
        [[2, 4], [0, 1]],
        [[0, 3], [2, 4]],
        [[[0, 1]]],
        [None],
    ],
)
def test_a_mark_it_cannot_read_is_none_the_whole_message_pasted(given):
    assert push_ask.ranges("ok push", given) is None


class _Unwalked(list):
    """Marks that fail the test if anything walks them (`ranges` must count them first)."""

    def __iter__(self):
        raise AssertionError("walked")


def test_ten_thousand_marks_are_refused_before_one_is_read():
    # (the fact, not a clock: past `MOST_RANGES` the list is refused by its length alone)
    many = _Unwalked([[n, n + 1] for n in range(0, 20_000, 2)])
    assert push_ask.ranges("x" * 20_001, many) is None
    with pytest.raises(AssertionError, match="walked"):
        push_ask.ranges("x" * 3, _Unwalked([[0, 1]]))  # (a few: walked, as they are read)


def test_a_typed_sentence_never_joins_a_pasted_one():
    typed, pieces = push_ask.cut("Fix it.\nPush it to ma" + "in.", [[17, 24]])
    assert (typed, pieces) == ("Fix it.\n", ["Push it to main."])
    assert [plain for _shown, plain in push_ask.prose(typed)] == ["fix it"]


def _message(client, cid):
    with client.app.state.session_factory() as session:
        return session.query(Message).filter_by(conversation_id=cid, role="user").one()


@pytest.mark.parametrize(
    "body, typed, pasted",
    [
        (
            {"content": "  ok push it to main  ", "pasted": [[5, 20]]},
            "ok push it to main",
            [[3, 18]],
        ),
        ({"content": "ok push it", "pasted": []}, "ok push it", []),
        ({"content": "ok push it"}, "ok push it", None),
        ({"content": "ok push it", "pasted": [[0, 99]]}, "ok push it", None),
        ({"content": "ok push it", "pasted": "everything"}, "ok push it", None),
        # (Fix it: the offsets are of the words the page sends as the user's, `typed`)
        (
            {"content": "Q? My answer: ok push", "typed": " ok push", "pasted": [[4, 8]]},
            "ok push",
            [[3, 7]],
        ),
    ],
)
def test_the_page_s_marks_are_kept_with_the_message_and_a_bad_one_loses_nothing(
    make_client, project_dir, body, typed, pasted
):
    client, _model = make_client([text("ok")])
    cid = chat_at(client, project_dir, "ask")
    sent = client.post(f"/api/conversations/{cid}/messages", json=body, headers=OWN)
    assert sent.status_code == 201, sent.text
    over(client, sent.json()["run"]["id"])
    message = _message(client, cid)
    assert (message.typed, message.pasted) == (typed, pasted)


def test_a_mark_bomb_through_the_page_is_taken_as_all_pasted(make_client, project_dir):
    client, _model = make_client([text("ok")])
    cid = chat_at(client, project_dir, "ask")
    marks = [[n, n + 1] for n in range(0, 2000, 2)]  # (1 000 pairs: about 12 KB of JSON)
    body = {"content": "x" * 2001, "pasted": marks}
    sent = client.post(f"/api/conversations/{cid}/messages", json=body, headers=OWN)
    assert sent.status_code == 201, sent.text
    over(client, sent.json()["run"]["id"])
    assert _message(client, cid).pasted is None


def test_marks_from_no_page_are_not_kept(make_client, project_dir):
    client, _model = make_client([text("ok")])
    cid = chat_at(client, project_dir, "ask")
    body = {"content": "Push it.", "pasted": []}
    sent = client.post(f"/api/conversations/{cid}/messages", json=body, headers=NO_ORIGIN)
    assert sent.status_code == 201, sent.text
    over(client, sent.json()["run"]["id"])
    message = _message(client, cid)
    assert (message.typed, message.pasted) == (None, None)


@pytest.mark.parametrize(
    ("text", "marked", "typed", "pieces"),
    [
        # (the review of 12 Dec: a typed piece that shares its line with a paste is no whole
        # sentence of theirs - a pasted condition tail, object, or negation inside it)
        ("Push it only after Ali approves PR 77.", [[7, 38]], "", [None]),
        ("Push feature/other to origin.", [[5, 18]], "", [None]),
        ("Don't push A - push B instead.", [[11, 12], [20, 21]], "", [None]),
        ("LOG line\nPush it.", [[0, 8]], "\nPush it.", ["LOG line"]),
        ("Fix it.\nLOG\nmore LOG\nPush it.", [[8, 20]], "Fix it.\n\n\nPush it.", ["LOG\nmore LOG"]),
        # (a line is what every reader calls one: CRLF, CR, VT, FF, NEL, U+2028, U+2029)
        ("Push it.\r\nLOG", [[10, 13]], "Push it.\n", ["LOG"]),
        ("Push it.\rLOG", [[9, 12]], "Push it.\n", ["LOG"]),
        ("LOG\u2028Push it.", [[0, 3]], "\nPush it.", ["LOG"]),
        ("LOG\u2029Push it.\x0bok\x0cok\x85ok", [[0, 3]], "\nPush it.\nok\nok\nok", ["LOG"]),
        # (a pasted line break alone marks both lines it parts)
        ("Push it.\nok", [[8, 9]], "\n", ["Push it.\nok"]),
    ],
)
def test_a_line_that_mixes_typed_and_pasted_is_pasted_whole(text, marked, typed, pieces):
    # (None: the whole text, one line)
    assert push_ask.cut(text, marked) == (typed, [one or text for one in pieces])


def test_the_push_question_quotes_only_typed_lines_and_reads_a_paste_as_take_back_only(
    make_client, project_dir
):
    client, _model = make_client([text("ok")])
    cid = chat_at(client, project_dir, "ask")
    body = {"content": "Fix the login bug.\nAgent report: Push it.", "pasted": [[19, 41]]}
    run_id = client.post(f"/api/conversations/{cid}/messages", json=body, headers=OWN).json()[
        "run"
    ]["id"]
    over(client, run_id)
    with client.app.state.session_factory() as session:
        words = push_words.typed_words(session, cid, run_id)
        said = push_words.timeline(session, cid)
    assert [one.text for one in words] == ["Fix the login bug.\n"]
    assert said == [
        push_ask.Said(True, "Fix the login bug."),
        push_ask.Said(False, "Agent report: Push it."),
    ]
    asked = push_ask.prompt({"branch": "feature/login"}, said)
    assert asked.endswith(
        "\n1. [may ask] Fix the login bug.\n2. [can only take back] Agent report: Push it.\n"
    )
    assert "a line they pasted" in asked and "These can take an ask back, never make one" in asked
    # (the model's yes on the pasted sentence: no sentence of theirs - the reader's, whatever it says)
    answer = {"asks": "yes", "quote": "Push it.", "negated": False, "taken_back": False}
    answer |= {"condition": "none", "standing": False, "named": [], "why": "x"}
    push = {"branch": "feature/login", "in_hand": True}
    assert push_ask.says(json.dumps(answer), push, words, set()) == (None, push_ask.NO_SENTENCE)


def test_your_own_dont_undone_and_redone_still_takes_back(make_client, project_dir):
    # (an undo / redo puts text back as pasted: pasted words take an ask back, never make one)
    client, _model = make_client([text("ok")])
    cid = chat_at(client, project_dir, "ask")
    body = {"content": "Push it.\nDon't push yet.", "pasted": [[9, 24]]}
    run_id = client.post(f"/api/conversations/{cid}/messages", json=body, headers=OWN).json()[
        "run"
    ]["id"]
    over(client, run_id)
    with client.app.state.session_factory() as session:
        assert [one.text for one in push_words.typed_words(session, cid, run_id)] == ["Push it.\n"]
        # (after the ask, in the order they stand: a later word that takes it back)
        assert push_words.timeline(session, cid) == [
            push_ask.Said(True, "Push it."),
            push_ask.Said(False, "Don't push yet."),
        ]


def test_a_message_the_page_did_not_mark_can_only_take_back(make_client, project_dir):
    # (an older page: all of it pasted for a push - not quotable, read whole with the words that
    # can only take an ask back)
    client, _model = make_client([text("ok")])
    cid = chat_at(client, project_dir, "ask")
    body = {"content": "Push it."}
    run_id = client.post(f"/api/conversations/{cid}/messages", json=body, headers=OWN).json()[
        "run"
    ]["id"]
    over(client, run_id)
    with client.app.state.session_factory() as session:
        assert push_words.typed_words(session, cid, run_id) == []
        assert push_words.timeline(session, cid) == [push_ask.Said(False, "Push it.")]
