"""The git tool's stage with `own`, again and again: the chat's own commits of a file one after the
other, and others' commits of it between them, while the user's lines stay uncommitted in it - each
stage holds what git does not hold yet of the chat's writes (`own_stage._in_head`)."""

import random
from datetime import UTC, datetime
from itertools import pairwise

import pytest
from sqlalchemy import select

from app.agent import own_stage
from app.db.models import FileChange
from tests.test_background_spawn import tool_result
from tests.test_chat_flow import text
from tests.test_dal_takim import repo  # noqa: F401  (a fixture)
from tests.test_git_own_stage import committed, index, staged_own, users, wrote
from tests.test_git_view import run
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import edit, needs_git
from tests.test_take_in_whose import chat, koloni

pytestmark = needs_git

MUL = "def mul(a, b):\n    return a * b\n"
DIV = "\n\ndef div(a, b):\n    if b == 0:\n        raise ValueError(1)\n    return a / b\n"
RENAMED = "\n\ndef div(top, bottom):\n    if bottom == 0:\n        raise ValueError(1)\n    return top / bottom\n"
NOTE = "\n\n# my own unfinished note\n"


class Chat:
    """A file the user's note stands in uncommitted all the while: the chat's writes of it (`to`),
    each stage of its own (`stage`), the commits between them - each step 10 s after the one before,
    by a clock of the test's own (git keeps whole seconds)."""

    def __init__(self, repo, monkeypatch, start=MUL, eol="\n"):
        self.repo, self.monkeypatch, self.eol = repo, monkeypatch, eol
        self.rows: list[tuple] = []
        self.clock = 1_700_000_000
        self._tick()
        committed(repo, start, autocrlf="false" if eol == "\n" else "true")
        users(repo, self._text(start + NOTE))

    def _text(self, text: str) -> str:
        return text.replace("\n", self.eol)

    def _tick(self) -> None:
        self.clock += 10
        self.monkeypatch.setenv("GIT_COMMITTER_DATE", f"@{self.clock} +0000")

    def git(self, *args: str) -> str:
        self._tick()
        return run(self.repo, *args)

    def to(self, text: str, origin: str = "koloni") -> None:
        self._tick()
        before = (self.repo / "lib.js").read_bytes().decode()
        row = wrote(self.repo, before, self._text(text), origin=origin)
        self.rows.append((*row[:6], datetime.fromtimestamp(self.clock, UTC)))

    def stage(self) -> str:
        return staged_own(self.repo, self.monkeypatch, {"lib.js": self.rows})

    def commit(self, *more: str) -> None:
        self.git("commit", "-qm", "own", *more)
        own_stage._STAGED.clear()  # (KOLONİ started again since: nothing kept in memory is needed)

    def own(self, holds: str) -> None:
        """Its own changes staged now make git's copy `holds`; committed."""
        said = self.stage()
        assert index(self.repo).decode() == holds, (said, index(self.repo))
        assert said.startswith("Staged your own changes in lib.js"), said
        self.commit()

    def nothing(self, why: str) -> None:
        was, said = index(self.repo), self.stage()
        assert said == own_stage.not_staged("lib.js", why), said
        assert index(self.repo) == was


@pytest.fixture
def noted(repo, monkeypatch):  # noqa: F811
    return lambda **more: Chat(repo, monkeypatch, **more)


@pytest.mark.parametrize("eol", ["\n", "\r\n"])
def test_its_second_own_commit_holds_only_what_the_first_does_not(noted, eol):
    # Live with Codex: the second stage put the function the first commit held in again beside the
    # renamed one ("Staged your own changes"): no text of the record equals git's copy while the
    # user's note is in the file, so every write was replayed again.
    one = noted(eol=eol)
    one.to(MUL + DIV + NOTE)
    one.own(MUL + DIV)
    one.nothing(own_stage.WHY_NONE)
    one.to(MUL + RENAMED + NOTE)
    one.own(MUL + RENAMED)
    one.to("import os\n" + MUL + RENAMED + NOTE)
    one.to("import os\n" + MUL + RENAMED + "\n\nX = 1\n" + NOTE)
    one.own("import os\n" + MUL + RENAMED + "\n\nX = 1\n")
    one.nothing(own_stage.WHY_NONE)


def test_a_write_after_its_stage_goes_into_the_next_commit(noted):
    one = noted()
    one.to(MUL + DIV + NOTE)
    assert one.stage().startswith("Staged your own")
    one.to(MUL + RENAMED + NOTE)  # (between the stage and the commit)
    one.commit()
    assert one.git("show", "HEAD:lib.js") == (MUL + DIV).strip()
    one.own(MUL + RENAMED)


def test_commits_of_others_making_amended_and_taken_back_are_read_as_they_are(noted):
    one = noted()
    one.to(MUL + DIV + NOTE)
    one.own(MUL + DIV)
    one.to(MUL + RENAMED + NOTE)
    one.stage()
    one.commit("--amend")  # (both writes in one commit)
    one.nothing(own_stage.WHY_NONE)
    one.git("reset", "-q", "HEAD~1")  # (none of them is in HEAD now)
    one.own(MUL + RENAMED)
    # the user commits a function of their own there with a command, the note left out
    theirs = "import os\n\n\ndef mine():\n    return os.sep\n\n\n"
    users(one.repo, theirs + MUL + RENAMED)
    one.git("commit", "-qam", "user")
    users(one.repo, theirs + MUL + RENAMED + NOTE)
    one.to(theirs + MUL + RENAMED + "\n\nX = 1\n" + NOTE)
    one.own(theirs + MUL + RENAMED + "\n\nX = 1\n")
    # another branch, where the file is the same, and one where only the user's commit is new
    one.git("checkout", "-q", "-b", "other")
    one.to(theirs + MUL + RENAMED + "\n\nX = 2\n" + NOTE)
    one.own(theirs + MUL + RENAMED + "\n\nX = 2\n")


def test_a_line_of_its_the_user_changed_and_committed_stays_as_they_have_it(noted):
    one = noted()
    one.to(MUL + DIV + NOTE)
    one.own(MUL + DIV)
    tuned = DIV.replace("ValueError(1)", "ValueError('zero')")
    users(one.repo, MUL + tuned)
    one.git("commit", "-qam", "user")
    users(one.repo, MUL + tuned + NOTE)
    one.to("X = 1\n" + MUL + tuned + NOTE)
    one.own("X = 1\n" + MUL + tuned)


def test_a_part_of_a_write_committed_is_refused_not_put_in_again(noted):
    one = noted()
    one.to("import os\n" + MUL + DIV + NOTE)
    users(one.repo, "import os\n" + MUL)  # (`git add -p`: one of its two parts)
    one.git("commit", "-qam", "a part")
    users(one.repo, "import os\n" + MUL + DIV + NOTE)
    one.nothing(own_stage.WHY_HELD)


def test_a_write_undone_by_a_later_one_and_the_same_text_written_twice(noted):
    one, note = noted(), "# my own unfinished note\n"
    users(one.repo, note + MUL)
    one.to(note + MUL + DIV)
    one.own(MUL + DIV)
    one.to(note + MUL)  # (its function taken out again)
    one.own(MUL)
    one.to(note + MUL + DIV)  # (and written as before)
    one.own(MUL + DIV)
    one.to(note + MUL + RENAMED)
    one.to(note + MUL + DIV)
    one.nothing(own_stage.WHY_NONE)


def test_code_that_really_repeats_is_staged_again(repo, monkeypatch):  # noqa: F811
    one = Chat(repo, monkeypatch)
    one.to(MUL + "run()\n" + NOTE)
    one.own(MUL + "run()\n")
    one.to(MUL + "run()\nwait()\nrun()\n" + NOTE)
    one.own(MUL + "run()\nwait()\nrun()\n")


def test_a_new_file_of_the_users_it_adds_to_twice(noted, repo):  # noqa: F811
    one = noted()
    (repo / "lib.js").unlink()
    one.git("rm", "-q", "--cached", "lib.js")
    one.git("commit", "-qm", "gone")
    users(repo, NOTE)
    one.to(MUL + NOTE)
    one.own(MUL)
    one.to(MUL + DIV + NOTE)
    one.own(MUL + DIV)


def test_the_writes_it_follows_are_counted_from_what_is_committed(repo, monkeypatch):  # noqa: F811
    monkeypatch.setattr(own_stage, "MOST_WRITES", 3)
    one, text = Chat(repo, monkeypatch), MUL
    for upto in (3, 6):
        for n in range(upto - 3, upto):
            text += f"X{n} = {n}\n"
            one.to(text + NOTE)
        one.own(text)
    for n in range(6, 10):
        text += f"X{n} = {n}\n"
        one.to(text + NOTE)
    one.nothing(own_stage.WHY_WRITES)


def test_a_change_seen_while_a_cli_worked_holds_no_later_stage_once_it_is_committed(noted):
    one = noted()
    one.to(MUL + DIV + NOTE, origin="cli")
    one.nothing(own_stage.WHY_WATCHED)
    users(one.repo, MUL + DIV)
    one.git("commit", "-qam", "by hand")
    users(one.repo, MUL + DIV + NOTE)
    one.to(MUL + RENAMED + NOTE)
    one.own(MUL + RENAMED)


def test_a_revert_a_merge_and_a_rebase_are_followed(noted):
    one, theirs = noted(), "import os\n\n\n"

    def clean(*lines: str) -> None:  # (git takes no such step over the note: put back after)
        one.git("checkout", "-q", "--", "lib.js")
        for line in lines:
            one.git(*line.split())
        users(one.repo, (one.repo / "lib.js").read_bytes().decode() + NOTE)

    clean("branch trunk", "checkout -q -b theirs")
    users(one.repo, theirs + MUL)
    one.git("commit", "-qam", "theirs")
    clean("checkout -q -b work trunk")
    one.to(MUL + DIV + NOTE)
    one.own(MUL + DIV)
    clean("rebase -q theirs")  # (others' commit first, its own put on it)
    one.nothing(own_stage.WHY_NONE)
    one.to(theirs + MUL + RENAMED + NOTE)
    one.own(theirs + MUL + RENAMED)
    clean("checkout -q trunk", "merge -q --no-ff -m merged work")
    one.nothing(own_stage.WHY_NONE)
    one.to(theirs + MUL + RENAMED + "X = 1\n" + NOTE)
    one.own(theirs + MUL + RENAMED + "X = 1\n")
    clean("revert --no-edit HEAD")  # (committed, and taken out again: not put back)
    one.nothing(own_stage.WHY_NONE)
    one.to(theirs + MUL + RENAMED + "Y = 1\n" + NOTE)
    one.own(theirs + MUL + RENAMED + "Y = 1\n")


def test_too_many_commits_of_the_file_since_its_first_write_are_not_walked(repo, monkeypatch):  # noqa: F811
    monkeypatch.setattr(own_stage, "MOST_COMMITS", 0)
    one = Chat(repo, monkeypatch)
    one.to(MUL + DIV + NOTE)
    one.stage()
    one.commit()
    one.to(MUL + RENAMED + NOTE)
    one.nothing(own_stage.WHY_HELD)


def _a_history(rnd: random.Random):
    """A file of functions (their lines alike), the user's uncommitted note in it, the chat's
    writes of it (a function put in, a line changed), and commits between them: of all the chat's,
    of a function of the user's, of both, or of only some of the chat's changes. As (the writes,
    when, git's copies (when, its lines), the file now, what a stage of its own is to give)."""
    names = iter(range(99))

    def function(kind: str) -> list:
        name, last = next(names), rnd.choice(["None", "a / b", "f"])
        guard = ["    if b == 0:\n", "        raise ValueError(1)\n"] * rnd.randint(0, 1)
        now = ["\n", "\n", f"def f{name}(a, b):\n", *guard, f"    return {last}\n"]
        return [kind, now, now if kind != "chat" else []]  # (its lines now, and in git)

    parts = [function("chat") for _ in range(rnd.randint(2, 4))]
    for one in parts:
        one[2] = one[1]
    note = ["user", ["\n", "\n", "# my note\n"], []]
    parts.insert(rnd.randint(0, len(parts)), note)

    def text(n: int) -> list[str]:
        return [line for one in parts for line in one[n]]

    writes, when, commits = [], [], [(0, text(2))]
    for at in range(10, 10 * rnd.randint(3, 7), 10):
        does = rnd.choice(["write", "write", "write", "own", "user", "both", "part"])
        if does == "write":
            before = text(1)
            if rnd.random() < 0.5:
                parts.insert(rnd.randint(0, len(parts)), function("chat"))
            else:
                one = rnd.choice([one for one in parts if one[0] == "chat"])
                n = rnd.randrange(2, len(one[1]))
                one[1] = [*one[1][:n], one[1][n].replace("b", "z"), *one[1][n + 1 :]]
            writes.append((before, text(1)))
            when.append(float(at))
            continue
        if does in ("user", "both"):
            parts.insert(rnd.randint(0, len(parts)), function("users"))
        for one in parts:
            if one is not note and does != "user" and (does != "part" or rnd.random() < 0.5):
                one[2] = one[1]
        if text(2) != commits[-1][1]:
            commits.append((at, text(2)))
    return writes, when, commits, text(1), [x for one in parts if one is not note for x in one[1]]


def test_after_any_commits_a_stage_holds_each_line_of_its_own_once_or_nothing():
    # A property: whoever committed what of the file since, git's copy with the writes it does not
    # hold (`_in_head`) has every line of the chat's once and none of the user's note - or nothing
    # is built. (Counted by text: a function beside one the user committed since at the same spot
    # can go above or below it.)
    rnd, built, refused = random.Random(0), 0, 0
    for _ in range(3000):
        writes, when, commits, there, want = _a_history(rnd)
        pairs = [(at, was, now) for (_, was), (at, now) in pairwise(commits)]
        cut = own_stage._in_head(writes, when, pairs)
        if cut is None or not writes:
            refused += cut is None
            continue
        got = own_stage._own(commits[-1][1], there, writes[cut:])
        if isinstance(got, str):
            refused += 1
            continue
        built += 1
        assert sorted(got) == sorted(want), (writes, when, commits, there, want, got)
    assert built > 1500 and refused < built / 2, (built, refused)


def test_the_git_tools_own_stage_and_commit_twice_with_the_users_line_there_throughout(
    make_client,
    wait_run,
    repo,  # noqa: F811
):
    (repo / "lib.js").write_text("one\ntwo\nthree\nfour\nfive\nsix\nseven\neight\n")
    run(repo, "add", "lib.js")
    run(repo, "commit", "-qm", "lib")
    held = (repo / "lib.js").read_text()
    (repo / "lib.js").write_text(held.replace("one\n", "one\n// TODO(me): not finished\n"))

    def own(name: str):
        yield step(call("git", {"action": "stage", "paths": ["lib.js"], "own": True}, f"s{name}"))
        yield step(call("git", {"action": "commit", "message": name}, f"c{name}"))

    lead = [
        step(edit("seven", "seven\ndiv(a, b)", "e1", path="lib.js")),
        *own("1"),
        step(edit("div(a, b)", "div(top, bottom)", "e2", path="lib.js")),
        *own("2"),
        text("done"),
    ]
    client, model, cid = chat(make_client, wait_run, repo, lead, "Two commits of your own change.")
    calls = model.calls_of["Lead"][-1]
    for name in ("1", "2"):
        said = tool_result(calls, f"s{name}")
        assert said.startswith("Staged your own changes in lib.js (1 changed part)"), said
        assert "staged only in part" not in tool_result(calls, f"c{name}")
    # (when each write was made is a moment, not a clock's reading: west of UTC the commits since
    # were taken for older ones)
    with client.app.state.session_factory() as session:
        assert session.scalars(select(FileChange.created_at)).first().tzinfo is not None
    want = "one\ntwo\nthree\nfour\nfive\nsix\nseven\n{}\neight"
    assert run(repo, "show", "HEAD~1:lib.js") == want.format("div(a, b)")
    assert run(repo, "show", "HEAD:lib.js") == want.format("div(top, bottom)")
    assert "// TODO(me): not finished" in (repo / "lib.js").read_text()
    assert koloni(client, cid) == []
