"""The git tool's stage with `own`, again and again: the chat's own commits of a file one after the
other, and others' commits of it between them, while the user's lines stay uncommitted in it - each
stage holds what git does not hold yet of the chat's writes (`own_lines`)."""

import pytest

from app.agent import own_stage, waiting
from app.agent.take_in_texts import (
    IN_THE_WAY,
    IN_THE_WAY_MIXED,
    IN_THE_WAY_UNSURE,
)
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
    each stage of its own (`stage`), the commits between them."""

    def __init__(self, repo, monkeypatch, start=MUL, eol="\n"):
        self.repo, self.monkeypatch, self.eol = repo, monkeypatch, eol
        self.rows: list[tuple] = []
        committed(repo, start, autocrlf="false" if eol == "\n" else "true")
        users(repo, self._text(start + NOTE))

    def _text(self, text: str) -> str:
        return text.replace("\n", self.eol)

    def git(self, *args: str) -> str:
        return run(self.repo, *args)

    def to(self, text: str, origin: str = "koloni") -> None:
        before = (self.repo / "lib.js").read_bytes().decode()
        self.rows.append(wrote(self.repo, before, self._text(text), origin=origin))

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

    def in_the_way(self) -> str:
        """What take_in is told of the file, uncommitted in its way."""
        writes = {"lib.js": [row[:3] for row in self.rows]}
        self.monkeypatch.setattr(waiting, "own_writes", lambda _factory, _cid: writes)
        self.monkeypatch.setattr(waiting, "own_texts", lambda _factory, _cid, _path: self.rows)
        return waiting.in_the_way(None, "c", ["lib.js"], self.repo)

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


def test_what_is_in_the_way_is_said_as_the_users_once_its_own_changes_are_committed(noted):
    # (review: the note alone left there was said as "both changes you made in this chat and
    # uncommitted changes": told to commit its own, its stage found none, and take_in said it again)
    users_note = IN_THE_WAY.format(files="lib.js")
    both = IN_THE_WAY_MIXED.format(files="lib.js", holds="holds")
    one = noted()
    one.to(MUL + DIV + NOTE)
    assert one.in_the_way() == both
    one.stage()
    assert one.in_the_way() == both  # (staged, not committed yet)
    one.commit()
    assert one.in_the_way() == users_note
    one.nothing(own_stage.WHY_NONE)
    one.git("add", "lib.js")  # (the plain stage's word: it holds none of its own to stage alone)
    assert waiting.not_yours(None, "c", one.repo, ["lib.js"]) == [("lib.js", "theirs")]
    one.git("reset", "-q")
    one.to(MUL + RENAMED + NOTE)
    users(one.repo, MUL + RENAMED + NOTE + "# more of it\n")  # (saved again after its write)
    assert one.in_the_way() == both
    one.own(MUL + RENAMED)
    assert one.in_the_way() == users_note


def test_where_what_is_committed_cannot_be_told_nothing_there_is_said_to_be_its_own(noted):
    one = noted()
    one.to(MUL + DIV + NOTE)
    one.own(MUL + DIV)
    one.to(MUL + RENAMED + NOTE)
    users(one.repo, MUL + RENAMED.replace("bottom", "b") + NOTE)  # (the user on its own lines)
    unsure = IN_THE_WAY_UNSURE.format(files="lib.js")
    assert one.in_the_way() == unsure
    users(one.repo, MUL + RENAMED + NOTE)
    assert one.in_the_way() == IN_THE_WAY_MIXED.format(files="lib.js", holds="holds")
    one.monkeypatch.setattr(own_stage, "MOST_SECONDS", -1)  # (no time left to look)
    assert one.in_the_way() == unsure


@pytest.mark.parametrize("eol", ["\n", "\r\n"])
def test_what_it_staged_is_known_for_its_own_after_a_restart(noted, eol):
    one = noted(eol=eol)

    def ours() -> bool:
        own_stage._STAGED.clear()  # (KOLONİ started again)
        return own_stage.ours(None, "c", one.repo, "lib.js")

    one.to(MUL + DIV + NOTE)
    one.stage()
    assert ours()
    one.commit()
    one.to(MUL + RENAMED + NOTE)
    one.stage()
    assert ours()
    one.to(MUL + RENAMED + "\n\nX = 1\n" + NOTE)
    assert not ours()  # (written to since: no longer what a stage would hold)
    one.git("add", "lib.js")
    assert not ours()  # (the user's note staged too)


def test_a_new_file_it_staged_is_known_for_its_own_after_a_restart(noted, repo):  # noqa: F811
    one = noted()
    one.git("rm", "-q", "--cached", "lib.js")
    one.git("commit", "-qm", "gone")
    one.to(MUL + DIV)
    one.rows[:] = [("create", None, one.rows[0][2], None, *one.rows[0][4:])]
    users(repo, MUL + DIV + NOTE)
    one.stage()
    own_stage._STAGED.clear()
    assert index(repo).decode() == MUL + DIV
    assert own_stage.ours(None, "c", repo, "lib.js")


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


def test_the_rest_of_a_write_committed_in_part_is_staged(noted):
    one = noted()
    one.to("import os\n" + MUL + DIV + NOTE)
    users(one.repo, "import os\n" + MUL)  # (`git add -p`: one of its two parts)
    one.git("commit", "-qam", "a part")
    users(one.repo, "import os\n" + MUL + DIV + NOTE)
    one.own("import os\n" + MUL + DIV)
    one.nothing(own_stage.WHY_NONE)


def test_a_function_the_user_commits_while_its_own_waits_holds_no_stage_up(repo, monkeypatch):  # noqa: F811
    # (review: any line the two share - a `}` - had it refused, that time and every time after)
    def function(name: str) -> str:
        return f"function {name}(a) {{\n  return a.{name}()\n}}\n"

    upper, theirs, last = function("upper"), function("mine"), "\nmodule.exports = {}\n"
    note = "\n// not finished\n"
    one = Chat(repo, monkeypatch, start=upper + last)
    users(repo, upper + note + last)
    one.to(upper + note + "\n" + function("add") + last)
    users(repo, theirs + "\n" + upper + last)
    one.git("commit", "-qam", "user")
    users(repo, theirs + "\n" + upper + note + "\n" + function("add") + last)
    one.own(theirs + "\n" + upper + "\n" + function("add") + last)
    one.to(theirs + "\n" + upper + note + "\n" + function("plus") + last)
    one.own(theirs + "\n" + upper + "\n" + function("plus") + last)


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
        async def after_a_restart(_on_delta):  # (what it staged, kept in memory, is gone)
            own_stage._STAGED.clear()
            return step(call("git", {"action": "commit", "message": name}, f"c{name}"))

        yield step(call("git", {"action": "stage", "paths": ["lib.js"], "own": True}, f"s{name}"))
        yield after_a_restart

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
    want = "one\ntwo\nthree\nfour\nfive\nsix\nseven\n{}\neight"
    assert run(repo, "show", "HEAD~1:lib.js") == want.format("div(a, b)")
    assert run(repo, "show", "HEAD:lib.js") == want.format("div(top, bottom)")
    assert "// TODO(me): not finished" in (repo / "lib.js").read_text()
    assert koloni(client, cid) == []
