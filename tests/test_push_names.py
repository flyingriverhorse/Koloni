"""A branch named in the letters of any language is pushed as an ASCII one is, by a line and by the
git tool; a name that could be read as another, or write words into a question, is not - saying why
(`push_ask.name_why`)."""

import unicodedata

import pytest

from app.agent import risk_judge_mixin
from app.judge import push_ask, push_judge
from app.judge.push_judge import Push, at_start, read, refused, special
from tests.test_agent_commands import cmd
from tests.test_chat_flow import text
from tests.test_full_auto_judge import go
from tests.test_judge_scenarios import judging  # noqa: F401  (a fixture)
from tests.test_push_judge import bare, commit, git, pushed  # noqa: F401  (a fixture)
from tests.test_push_leave import asked_of, day, measured  # noqa: F401  (a fixture)
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import needs_git

NAME = "özellik/son-kelime"
OTHER = "feature/özellik-kelime"

TAKEN = [
    NAME,
    OTHER,
    "İğne/ışık_2",
    "feature/login",
    "123",
    "_x",
    "v1.2.3",
    "größe/straße",
    "tiếng-việt",
    "ветка/слово-2",
    "λέξη",
    "修正/UI修正",
    "機能/ログイン・画面".replace("・", "-"),
    "データ/こーひー",
    "기능/로그인",
    "सुधार/हिन्दी",
    "ميزة/كلمة",
    "תכונה/מילה",
    "แก้ไข/น้ำ",
    "feature-ветка",  # (a word of each: nothing in one looks like the other's)
    "\u1eb9\u0301ka",  # (Yoruba: the accent has no composed form)
    "maintenance",
]


@pytest.mark.parametrize("name", TAKEN)
def test_a_name_in_any_languages_letters_is_taken(name):
    assert unicodedata.is_normalized("NFC", name)
    assert push_ask.name_why(name) == ""
    assert read(f"git push -u origin {name}") == Push(name, False, False)


REFUSED = [
    ("o\u0308zellik", push_ask.NOT_COMPOSED),
    ("f\u0435ature", "a word in it mixes Cyrillic and Latin letters"),
    ("m\u0430in", "a word in it mixes Cyrillic and Latin letters"),
    ("\u03bfrigin", "a word in it mixes Greek and Latin letters"),
    ("ma\u0131n", "it reads as main, but is not that branch"),
    ("mai\u0307n", "it reads as main, but is not that branch"),
    ("main\u0358", "it reads as main, but is not that branch"),
    ("m\u0335a\u0131n", "it reads as main, but is not that branch"),
    ("\u039c\u0391\u0399\u039d", "it reads as main, but is not that branch"),  # (all Greek)
    ("\u043c\u0430\u0455\u0442\u0435\u0433", "it reads as master, but"),  # (all Cyrillic)
    ("M\u0251in", "it reads as main, but is not that branch"),
    ("ma\ua731ter", "it reads as master, but is not that branch"),
    ("x\u202ey", "it holds U+202E (RIGHT-TO-LEFT OVERRIDE)"),
    ("x\u200fy", "it holds U+200F (RIGHT-TO-LEFT MARK)"),
    ("a\u200bb", "it holds U+200B (ZERO WIDTH SPACE)"),
    ("a\u3164b", "it holds U+3164 (HANGUL FILLER)"),
    ("a\u115fb", "it holds U+115F (HANGUL CHOSEONG FILLER)"),
    ("ma\ufe0fin", "it holds U+FE0F (VARIATION SELECTOR-16)"),
    ("1\u0301", "it holds U+0301 (COMBINING ACUTE ACCENT)"),  # (an accent on a digit)
    ("a\u034fb", "it holds U+034F (COMBINING GRAPHEME JOINER)"),
    ("\uff4d\uff41\uff49\uff4e", "it holds U+FF4D (FULLWIDTH LATIN SMALL LETTER M)"),
    ("\ufb01x", "it holds U+FB01 (LATIN SMALL LIGATURE FI)"),
    ("\U0001d426ain", "it holds U+1D426 (MATHEMATICAL BOLD SMALL M)"),
    ("v\u0661", "it holds U+0661 (ARABIC-INDIC DIGIT ONE)"),
    ("a\u2010b", "it holds U+2010 (HYPHEN)"),
    ("a\u2215b", "it holds U+2215 (DIVISION SLASH)"),
    ("a\u01c3b", "it holds U+01C3 (LATIN LETTER RETROFLEX CLICK)"),
    ("x\ua4f8", "it holds U+A4F8 (LISU LETTER TONE MYA TI)"),  # (drawn as a full stop)
    ("\u0651\u0628", "it holds U+0651"),  # (a mark with no letter before it)
    ("x\u00a0,\u00a0delete\u00a0main", "it holds U+00A0 (NO-BREAK SPACE)"),
    ("x,delete-main", "it holds U+002C (COMMA)"),
    ('x"y', "it holds U+0022 (QUOTATION MARK)"),
    ("a#1", "it holds U+0023 (NUMBER SIGN)"),
    ("x\ny", "it holds U+000A (no name)"),
    ("x\ud800", "it holds U+D800 (no name)"),
    ("-özellik", push_ask.NO_SUCH_NAME),
    ("", push_ask.NO_SUCH_NAME),
    ("a..b", push_ask.NO_SUCH_NAME),
    ("ö.lock", push_ask.NO_SUCH_NAME),
    ("ö/", push_ask.NO_SUCH_NAME),
]


@pytest.mark.parametrize(("name", "why"), REFUSED)
def test_a_name_that_reads_as_another_is_refused_with_its_true_reason(name, why):
    said = push_ask.name_why(name)
    assert said.startswith(why), said
    assert said.isascii()  # (KOLONİ's words alone: nothing of the name's)


@pytest.mark.parametrize(
    ("char", "what"),
    [
        ("\u017f", push_ask.OTHER_FORM),  # (a long s)
        ("\uff4d", push_ask.OTHER_FORM),  # (fullwidth)
        ("\u13a0", push_ask.OTHER_LETTER),  # (Cherokee)
        ("\u01c3", push_ask.OTHER_LETTER),  # (a click, drawn as "!")
        ("\u115f", push_ask.UNSEEN_LETTER),
        ("\u0661", push_ask.NO_LETTER),
        (",", push_ask.NO_LETTER),
    ],
)
def test_a_letter_is_never_said_to_be_none(char, what):
    assert push_ask.name_why(f"x{char}y").endswith(what)


@pytest.mark.parametrize("name", [NAME, "修正/UI修正", "ميزة"])
def test_every_reader_of_a_push_line_reads_such_a_name(name):
    for quoted in (name, f"'{name}'", f'"{name}"'):
        assert read(f"git push origin {quoted}") == Push(name, False, False)
        assert read(f"git push --force origin {quoted}") == Push(name, True, False)
        assert read(f"git push mirror {quoted}") == Push(name, False, False, "mirror")
        assert read(f"git push origin --delete {quoted}").delete
    leased = read(f"git push --force-with-lease={name}:0123abcd origin {name}")
    assert leased == Push(name, True, False, lease="0123abcd")
    assert special(f"git push origin tag {name}") == Push("", False, False, "origin", name)


@pytest.mark.parametrize(
    "line",
    [
        f"git push origin '{NAME}' && rm -rf x",
        f"git push origin '{NAME}; rm x'",
        f"git push origin '{NAME}$(x)'",
        f"git push origin '{NAME}",
        f"git push origin {NAME}:main",
        f"git push origin +{NAME}",
        "git push origin a\u00a0b",  # (a space of another kind parts no word)
        "git push origin a\u2028main",
        "git push örigin x",
        "git push --förce origin x",
    ],
)
def test_no_other_line_is_read_for_its_letters(line):
    assert read(line) is None


def on(project, name):
    """`project` on a branch `name` of its own with a commit no remote holds."""
    git(project, "switch", "-q", "-c", name)
    commit(project, "o.txt", "o\n", "one word")


# --- in a repository ------------------------------------------------------------------------------


@needs_git
@pytest.mark.parametrize("name", [NAME, OTHER])
@pytest.mark.parametrize("line", ["git push", "git push origin {}", "git push -f origin '{}'"])
def test_a_line_that_names_it_is_looked_at_as_any(pushed, name, line):  # noqa: F811
    on(pushed, name)
    seen: dict = {}
    asked = read(line.format(name))
    why = refused(pushed, asked.word, at_start(pushed), [], seen, asked.force)
    assert why == "" and seen["to"] == name, why
    code, said = push_judge.run_pinned(
        pushed, push_judge.pinned({"verdict": "fine", "push": seen}) or ()
    )
    assert code == 0, said
    held = git(pushed.parent / "origin.git", "rev-parse", f"refs/heads/{name}")
    assert held == git(pushed, "rev-parse", "HEAD")


@needs_git
def test_a_name_kept_apart_says_so_where_its_twin_is_typed(pushed, monkeypatch):  # noqa: F811
    # (as git may hold one written on a Mac: its accents characters of their own; `_tips` faked, as
    # a file system may itself compose a ref's name)
    apart = unicodedata.normalize("NFD", NAME)
    start = at_start(pushed)
    monkeypatch.setattr(push_judge, "_tips", lambda *_a: {apart: "0" * 40})
    why = refused(pushed, NAME, start, [])
    assert push_ask.NOT_COMPOSED in why and why.startswith('KOLONİ does not push "'), why


@needs_git
@pytest.mark.judge
@pytest.mark.no_po
@pytest.mark.parametrize("name", [NAME, OTHER])
@pytest.mark.parametrize("by", ["the tool", "a line", "a bare line"])
def test_a_push_of_it_on_your_word_goes(measured, wait_run, pushed, name, by):  # noqa: F811
    on(pushed, name)
    asks = {
        "the tool": step(call("git", {"action": "push", "publish": True}, "g1")),
        "a line": cmd(f"git push -u origin '{name}'"),
        "a bare line": cmd("git push"),
    }[by]
    client, _lead, judged, _executor = measured([asks, text("done")], [day("yes", "Push it.")], [])
    _, cid, run_id = go(client, pushed, "Push it.")
    (ran,) = wait_run(client, cid, run_id, 30)["commands"]
    assert ran["status"] == "exited", ran
    held = git(pushed.parent / "origin.git", "rev-parse", f"refs/heads/{name}")
    assert held == git(pushed, "rev-parse", "HEAD")
    asked = asked_of(judged)[1][0]
    assert f'"{name}"' in asked, asked  # (as data: `_json`)


@needs_git
@pytest.mark.judge
@pytest.mark.no_po
def test_the_tools_push_under_another_name_is_said_so_only_where_it_is(
    measured,  # noqa: F811
    wait_run,
    pushed,  # noqa: F811
):
    # (a name KOLONİ reads no more is never told as "an upstream of another name": it had none)
    git(pushed, "push", "-q", "origin", "main:develop")
    git(pushed, "fetch", "-q", "origin")
    git(pushed, "switch", "-q", "-c", OTHER, "--track", "origin/develop")
    commit(pushed, "o.txt", "o\n", "one word")
    push = step(call("git", {"action": "push"}, "g1"))
    client, _lead, _judged, _executor = measured([push, text("done")], [], [])
    _, cid, run_id = go(client, pushed, "Push it.")
    (ran,) = wait_run(client, cid, run_id, 30)["commands"]
    assert ran["judged"]["why"] == risk_judge_mixin.NOT_READ_TOOL_PUSH, ran
