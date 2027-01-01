"""Whose each uncommitted line is (`own_lines`), and the git tool's stage with `own` on it: a
property over files the chat and the user write and commit in turns, by line identity."""

import random
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

from app.agent import own_lines, own_stage, waiting
from app.db.models import now
from tests.conftest import scaled
from tests.test_dal_takim import repo  # noqa: F401  (a fixture)
from tests.test_git_own_stage import committed, index, staged_own, users, wrote
from tests.test_git_view import run
from tests.test_take_in_scenarios import needs_git


class File:
    """A file of functions (their lines alike: `}`, `return`, blank ones) that the chat ("c") and
    the user ("u") write in turns: each line it has had, in order, as [text, who put it there, who
    took it out]; what git holds of them; and the steps done (`done`: ("write", before, after),
    ("save", after), ("commit", git's text, the file's))."""

    def __init__(self, rnd: random.Random):
        self.rnd, self.names, self.js = rnd, iter(range(99)), rnd.random() < 0.6
        self.lines: list[list] = [[f"{self.note()} file\n", "u", None], ["\n", "u", None]]
        for _ in range(rnd.randint(1, 4)):
            self.lines += self.function("u")
        self.held = {id(one) for one in self.lines}
        self.start, self.done = self.text(), []

    def note(self) -> str:
        return "//" if self.js else "#"

    def function(self, who: str) -> list[list]:
        name, value, deep = next(self.names), self.rnd.randint(0, 3), self.rnd.random() < 0.4
        if self.js:
            deeper = ["  if (a) {\n", "    log(a)\n", "  }\n"] if deep else []
            body = [f"function f{name}(a) {{\n", *deeper, f"  return a + {value}\n", "}\n", "\n"]
        else:
            deeper = ["    if a:\n", "        log(a)\n"] if deep else []
            body = [f"def f{name}(a):\n", *deeper, f"    return a + {value}\n", "\n", "\n"]
        return [[text, who, None] for text in body]

    def text(self) -> str:
        return "".join(text for text, _who, gone in self.lines if not gone)

    def git(self) -> str:
        return "".join(one[0] for one in self.lines if id(one) in self.held)

    def own(self) -> str:
        """git's copy with the chat's uncommitted changes alone."""
        return "".join(
            text
            for text, who, gone, held in ((*one, id(one) in self.held) for one in self.lines)
            if (gone != "c" if held else not gone and who == "c")
        )

    def edit(self, who: str) -> None:
        """A function or a line above one put in, a `return` changed, a function or a line gone."""
        rnd, lines = self.rnd, self.lines
        stand = [n for n, one in enumerate(lines) if not one[2]]
        heads = [n for n in stand if lines[n][0].startswith(("function", "def"))]
        does = rnd.choices(["function", "note", "change", "drop", "line"], [35, 15, 25, 15, 10])[0]
        if does in ("function", "note"):
            put = self.function(who)
            if does == "note":
                put = [[f"{self.note()} {who} {next(self.names)}\n", who, None]]
            at = rnd.choice([*heads, len(lines)])
            lines[at:at] = put
        elif does == "change":
            if at := [n for n in stand if "return" in lines[n][0]]:
                n = rnd.choice(at)
                lines[n][2] = who
                other = rnd.choice([d for d in "456789" if d != lines[n][0][-2]])
                lines.insert(n + 1, [f"{lines[n][0][:-2]}{other}\n", who, None])
        elif does == "drop" and heads:
            n = rnd.choice(heads)
            after = (k for k in stand if k > n and lines[k][0][:2] in ("fu", "de", "//", "# "))
            for one in lines[n : next(after, len(lines))]:
                one[2] = one[2] or who
        elif does == "line" and stand:
            lines[rnd.choice(stand)][2] = who

    def commit(self) -> None:
        """All of the file, the chat's changes, the user's, or some of its changed parts."""
        which = self.rnd.choice(["all", "c", "u", "parts"])
        part: list[list] = []
        for one in [*self.lines, ["", "", None]]:
            in_git, now = id(one) in self.held, not one[2]
            if in_git != now and one[1]:
                part.append(one)
            elif now:
                if which != "parts" or self.rnd.random() < 0.5:
                    taken = {id(x) for x in part if which in ("all", "parts", x[2] or x[1])}
                    self.held ^= taken
                part = []

    def go(self) -> "File":
        for _ in range(self.rnd.randint(2, 7)):
            was, git, does = self.text(), self.git(), self.rnd.choice("ccu.")
            if does == ".":
                self.commit()
                if self.git() != git:
                    self.done.append(("commit", self.git(), was))
                continue
            self.edit(does)
            if self.text() != was:
                self.done.append(
                    ("write", was, self.text()) if does == "c" else ("save", self.text())
                )
        return self


def full(text: str) -> list[str]:
    return [one for one in text.splitlines() if one.strip()]


def its_words(got: str, one: File) -> None:
    """What holds of whatever is staged: no line only the user wrote and git has not, and none of
    the lines that stand once (a function's first, a note) twice."""
    git, now = full(one.git()), Counter(full(got))
    chats = {text.strip("\n") for text, who, _gone in one.lines if who == "c"}
    theirs = {text.strip("\n") for text, who, _gone in one.lines if who == "u"} - chats - {*git}
    assert not theirs & {*now}, (one.done, got)
    names = [text for text in now if text.startswith(("function", "def", "//", "#"))]
    assert all(now[text] == 1 for text in names), (one.done, got)


def test_what_is_the_chats_is_told_whoever_committed_what_of_the_file_since():
    # A property: git's copy with only the chat's uncommitted changes, by whose each line is, or a
    # refusal. In 1 of 700 files it reads another way than the lines were written (lines repeat):
    # still never a line of the user's, nor one twice.
    built = refused = off = more = 0
    for seed in range(3000):
        one = File(random.Random(seed)).go()
        writes = [
            (was.splitlines(True), now.splitlines(True))
            for kind, was, now in (x for x in one.done if x[0] == "write")
        ]
        if not writes:
            continue
        git, there = one.git().splitlines(True), one.text().splitlines(True)
        got = own_lines.own(git, there, writes)
        if isinstance(got, str):
            refused += 1
            continue
        built += 1
        its_words("".join(got), one)
        off += full("".join(got)) != full(one.own())
        # (what is taken out of git's copy the chat took out, what is put in it put there - but where
        # the user renamed git's function and the chat then changed a line of it: by the letter that
        # is git's line it changed, and so it is staged)
        was, now = Counter(full(one.git())), Counter(full("".join(got)))
        its = [Counter(), Counter()]
        for text, who, gone in one.lines:
            its[0][text.strip("\n")] += gone == "c"
            its[1][text.strip("\n")] += who == "c"
        more += bool((was - now) - its[0] or (now - was) - its[1])
    assert built > 2000 and refused < built / 4, (built, refused)
    assert more <= built / 500, (more, built)
    assert off <= built / 300, (off, built)


@needs_git
@pytest.mark.parametrize("eol", ["\n", "\r\n"])
def test_the_same_through_git_whatever_its_clock_says(repo, monkeypatch, eol):  # noqa: F811
    # (each commit dated before or after the writes it holds, by up to a year)
    rnd, built = random.Random(1), 0

    def put(text: str) -> None:
        users(repo, text.replace("\n", eol))

    for seed in range(12):
        one = File(random.Random(seed)).go()
        committed(repo, one.start + f"// {seed}\n", autocrlf="false" if eol == "\n" else "true")
        put(one.start)
        run(repo, "commit", "-qam", "start")
        rows = []
        for kind, *texts in one.done:
            if kind == "write":
                put(texts[0])
                rows.append(wrote(repo, *(text.replace("\n", eol) for text in texts)))
            elif kind == "commit":
                moment = 1_700_000_000 + rnd.randint(-(10**7), 10**7)
                monkeypatch.setenv("GIT_COMMITTER_DATE", f"@{moment} +0000")
                put(texts[0])
                run(repo, "commit", "-qam", "by whom it may be")
        put(one.text())
        if not rows or one.text() == one.git():
            continue
        said, got = staged_own(repo, monkeypatch, {"lib.js": rows}), index(repo).decode()
        if said.startswith("Staged"):
            built += 1
            its_words(got, one)
            assert full(got) == full(one.own()), (seed, one.done)
        else:
            assert got == one.git(), said  # (refused: the index as it was)
        run(repo, "reset", "-q")
    assert built > 4, built


@needs_git
def test_a_file_git_cannot_give_is_said_beside_the_others_staged(repo, monkeypatch):  # noqa: F811
    # (review: in a clone without all its objects git's refusal of the second file was raised with
    # the first one staged, and not a word of it)
    rows = {}
    for name in ("a.js", "b.js"):
        committed(repo, "one\n", name)
        users(repo, "// mine\none\n", name)
        rows[name] = [wrote(repo, "// mine\none\n", "// mine\none\ntwo\n", name)]
    held = own_stage.git.blob_at

    def missing(root, at, path, *given, **more):
        if path == "b.js":
            raise own_stage.git.Refused("git cat-file failed: missing blob")
        return held(root, at, path, *given, **more)

    monkeypatch.setattr(own_stage.git, "blob_at", missing)
    said = staged_own(repo, monkeypatch, rows, ["a.js", "b.js"])
    assert "Staged your own changes in a.js" in said, said
    assert "b.js: nothing of it was staged - git cat-file failed: missing blob." in said, said
    assert index(repo, "a.js") == b"one\ntwo\n" and index(repo, "b.js") == b"one\n"


def lines(text: str) -> list[str]:
    return [one + "\n" for one in text.split()]


def test_a_write_whose_text_is_not_kept_or_not_its_own_is_no_matter_once_git_holds_it():
    was, there = lines("a b c"), lines("u a b c X")
    kept = (lines("u a b c"), there)
    assert own_lines.own(was, there, [(None, None, "lost"), kept]) == "lost"
    assert own_lines.own(lines("u a b c"), there, [(None, None, "lost"), kept]) == there
    seen = (lines("a"), lines("a b"), "seen")
    assert own_lines.own(
        lines("a b"), lines("u a b X"), [seen, (lines("u a b"), lines("u a b X"))]
    ) == (lines("a b X"))
    assert own_lines.own(
        lines("a"), lines("u a b X"), [seen, (lines("u a b"), lines("u a b X"))]
    ) == ("seen")


def test_what_the_user_put_back_or_moved_is_not_its_own_change_any_more():
    base, gone = lines("a b c D e"), lines("a b c e")
    assert own_lines.own(base, base, [(base, gone)]) == base  # (nothing is uncommitted)
    back = own_lines.own(base, lines("a b c D e X"), [(base, gone), (gone, lines("a b c e X"))])
    assert back == own_lines.WHY_BACK.format(n=4)
    moved = own_lines.own(lines("a b c"), lines("X a b c"), [(lines("a b c"), lines("a b c X"))])
    assert moved == own_lines.WHY_AGAIN.format(n=1)


def test_a_function_the_user_wrote_anew_and_the_chat_took_out_is_not_staged_by_half():
    # (git's copy would keep the two lines the user had changed, and nothing between them)
    was, its = lines("a f1 if log end ret2 }"), lines("a c f1 if log end ret2 }")
    writes = [(was, its), (lines("a c f6 if log end ret3 }"), lines("a c"))]
    assert own_lines.own(was, lines("a c"), writes) == own_lines.WHY_TAKEN.format(n=3)


@pytest.mark.parametrize("again", [False, True])  # (its line written once, or twice)
def test_a_line_it_changed_in_a_function_the_user_then_took_out_is_not_staged_alone(again):
    # (review: only git's `function add(a) {` was taken out, the body left, and "Staged")
    was = lines("a add(a){ ret }")
    writes = [(was, lines("a add(a,b){ ret }"))]
    if again:
        writes.append((lines("a add(a,b){ ret }"), lines("a add(a,c){ ret }")))
    said = own_lines.own(was, lines("a"), writes)
    assert said == own_lines.WHY_AGAIN.format(n=2)


def test_a_line_of_gits_it_changed_between_the_users_lines_is_staged():
    # (review: refused as one inside the user's block; it stands where git's line does)
    was, before = lines("a x=1 b"), ["a\n", "u\n", "\n", "x=1\n", "\n", "v\n", "b\n"]
    after = [one.replace("x=1", "x=2") for one in before]
    assert own_lines.own(was, after, [(before, after)]) == lines("a x=2 b")
    twice = [one.replace("x=1", "x=3") for one in before]
    assert own_lines.own(was, twice, [(before, after), (after, twice)]) == lines("a x=3 b")


@needs_git
def test_a_commit_that_swept_one_file_whole_is_not_said_of_one_staged_with_own(repo, monkeypatch):  # noqa: F811
    names, rows = ("a.js", "b.js"), {}
    for name in names:
        committed(repo, "one\n", name)
    head = run(repo, "rev-parse", "HEAD")
    for name in names:
        users(repo, "// mine\none\n", name)
        rows[name] = [wrote(repo, "// mine\none\n", "// mine\none\ntwo\n", name)]
    staged_own(repo, monkeypatch, rows, ["b.js"])
    run(repo, "add", "a.js")
    run(repo, "commit", "-qm", "both")
    writes = {name: [row[:3] for row in of] for name, of in rows.items()}
    monkeypatch.setattr(waiting, "own_writes", lambda _factory, _cid: writes)
    monkeypatch.setattr(waiting, "own_texts", lambda _factory, _cid, path: rows[path])
    told = {run(repo, "rev-parse", "HEAD")[:12]}
    began = (now(), {*names})
    said = waiting.commits_not_yours(None, "c", repo, head, set(), told, began=began)
    assert "were in a.js before" in said, said


def test_a_look_past_its_time_or_of_too_many_equal_lines_is_refused(monkeypatch):
    was, mine = ["}\n", "\n"] * 30, ["}\n", "\n", "x\n"] * 30
    writes = [(was, mine)]
    until = own_lines.UNTIL.set(0)
    try:
        assert own_lines.own(was, ["u\n", *mine], writes) == own_lines.WHY_SLOW
    finally:
        own_lines.UNTIL.reset(until)
    monkeypatch.setattr(own_lines, "MOST_CELLS", 100)
    assert own_lines.own(was, ["u\n", *mine], writes) == own_lines.WHY_MANY


@pytest.mark.parametrize(("block", "times"), [(20, 40), (1, 1500)])
@pytest.mark.parametrize("held", [False, True])  # (git holds its first text of it, or none)
def test_a_block_it_wrote_again_and_again_is_read_in_one_pass(block, times, held):
    # (review: each earlier text's lines were walked again from each later one's - 5 lines written
    # 11 times took 27 s, whatever the time it had - and 1,200 rewrites ended in RecursionError.
    # Its own work is counted, in a process of its own: a walk that never ends is stopped.)
    probe = f"""
import time
from app.agent import own_lines
texts = [["a\\n", "u\\n", *(f"{{k}} {{n}}\\n" for n in range({block})), "b\\n"] for k in range({times})]
was = [one for one in texts[0] if {held} or one in ("a\\n", "b\\n")]
was.remove("u\\n") if {held} else None
writes = [(["a\\n", "u\\n", "b\\n"], texts[0]), *zip(texts, texts[1:])]
at = time.process_time()
got = own_lines.own(was, texts[-1], writes)
assert got == [one for one in texts[-1] if one != "u\\n"], got
print(time.process_time() - at)
"""
    done = subprocess.run(
        [sys.executable, "-c", probe],
        capture_output=True,
        text=True,
        timeout=scaled(60),
        cwd=Path(__file__).resolve().parents[1],
    )
    assert done.returncode == 0, done.stderr
    assert float(done.stdout) < scaled(10)  # (0.6 s here)
