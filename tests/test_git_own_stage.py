"""G114: the git tool's stage with `own` stages only the chat Orchestrator's own changes of a file
(`own_stage`): the index's content with its own writes since replayed on it, the file in the folder
untouched - or nothing of that file, with why. Real git in a temp repository; the writes as
`FileChange` keeps them (their texts and digests). (`core.autocrlf` is read on every platform.)"""

import random
import subprocess
from datetime import UTC, datetime

import pytest

from app import git
from app.agent import own_stage, waiting
from app.agent.take_in_texts import (
    COMMITTED_UNSEEN,
    IN_THE_WAY_MIXED,
    STAGED_NOT_YOURS,
    STAGED_OWN_FIRST,
)
from app.workspace import sha256_text
from tests.test_background_spawn import tool_result
from tests.test_chat_flow import text
from tests.test_dal_takim import repo  # noqa: F401  (a fixture)
from tests.test_git_view import run
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import edit, needs_git
from tests.test_take_in_whose import chat, koloni

pytestmark = needs_git

HEAD = "function upper(text) {\n  return text.toUpperCase()\n}\n\nmodule.exports = { upper }\n"
TODO = (
    "// TODO(me): not finished - do not ship yet\nfunction shout(text) {\n  return text + '!'\n}\n"
)
OWN = "\nfunction lastWord(text) {\n  return text.split(' ').pop()\n}\n"


def committed(repo, body: str, name="lib.js", autocrlf="false"):  # noqa: F811
    run(repo, "config", "core.autocrlf", autocrlf)
    (repo / name).write_bytes(body.encode())
    run(repo, "add", name)
    run(repo, "commit", "-qm", name)


def wrote(repo, before: str | None, after: str, name="lib.js", origin="koloni"):  # noqa: F811
    """The Orchestrator's write as KOLONİ keeps it (`own_texts`' row), done on disk."""
    (repo / name).write_bytes(after.encode())
    kind = "create" if before is None else "modify"
    return (kind, sha256_text(before), sha256_text(after), before, after, origin)


def users(repo, now: str, name="lib.js"):  # noqa: F811
    """The user's own save: on no record."""
    (repo / name).write_bytes(now.encode())


def index(repo, name="lib.js") -> bytes:  # noqa: F811
    return subprocess.run(
        ["git", "show", f":{name}"], cwd=repo, capture_output=True, check=True
    ).stdout


def staged_own(repo, monkeypatch, rows: dict, paths=("lib.js",)) -> str:  # noqa: F811
    """The tool's stage with own of `paths`, the chat's writes `rows` (path -> rows)."""
    digests = {waiting.path_key(p): [one[:3] for one in found] for p, found in rows.items()}
    monkeypatch.setattr(waiting, "own_writes", lambda _factory, _cid: digests)
    monkeypatch.setattr(waiting, "own_texts", lambda _factory, _cid, path: rows.get(path, []))
    take, _left = git.sorted_to_stage(repo, list(paths))
    said, _later = own_stage.staged(None, "c", repo, take, [], repo.parent / "no-hooks")
    return said


@pytest.mark.parametrize("users_first", [False, True])
def test_its_function_beside_the_users_unfinished_block_is_staged_alone(
    repo,  # noqa: F811
    monkeypatch,
    users_first,
):
    # The live scenario: the user's `// TODO(me)` block and a function the chat added, both in
    # lib.js. Its own staged alone; the file keeps both, the block uncommitted. Both orders: the
    # user's block saved while it worked, or before - its function then right after the block.
    committed(repo, HEAD)
    if users_first:
        users(repo, HEAD + TODO)
        rows = [wrote(repo, HEAD + TODO, HEAD + TODO + OWN)]
    else:
        rows = [wrote(repo, HEAD, HEAD + OWN)]
        users(repo, TODO + HEAD + OWN)
    disk = (repo / "lib.js").read_bytes()
    said = staged_own(repo, monkeypatch, {"lib.js": rows})
    # (its function right after the user's block: its `}` can read as the block's, a reading set
    # aside - so the answer says where it was put among equal lines is KOLONİ's reading)
    look = own_stage.LOOK_BESIDE if users_first else own_stage.LOOK
    assert said == (
        "Staged your own changes in lib.js (1 changed part) as KOLONİ's record has them; the rest "
        f"stays uncommitted in the file: lines {'6-9' if users_first else '1-4'} (git diff -- "
        "lib.js shows it)." + look.format(path="lib.js")
    ), said
    assert index(repo) == (HEAD + OWN).encode(), index(repo)
    assert (repo / "lib.js").read_bytes() == disk  # (the folder's file untouched)
    assert "+// TODO(me): not finished" in run(repo, "diff", "--", "lib.js")
    run(repo, "commit", "-qm", "Add lastWord")
    assert run(repo, "show", "HEAD:lib.js").count("TODO(me)") == 0
    assert "function lastWord" in run(repo, "show", "HEAD:lib.js")


def test_two_writes_of_its_own_with_the_users_edit_between_them(repo, monkeypatch):  # noqa: F811
    committed(repo, HEAD)
    first = wrote(repo, HEAD, "// lib\n" + HEAD)
    users(repo, "// lib\n" + HEAD.replace("toUpperCase()", "toUpperCase() // user"))
    now = (repo / "lib.js").read_text()
    second = wrote(repo, now, now + OWN)
    said = staged_own(repo, monkeypatch, {"lib.js": [first, second]})
    assert said.startswith("Staged your own changes in lib.js (2 changed parts)"), said
    assert "lines 3" in said or "line 3" in said, said  # (the user's line, left)
    assert index(repo) == ("// lib\n" + HEAD + OWN).encode()
    assert (repo / "lib.js").read_text() == now + OWN


def test_a_line_both_changed_is_refused_and_nothing_of_it_staged(repo, monkeypatch):  # noqa: F811
    committed(repo, HEAD)
    users(repo, HEAD.replace("toUpperCase()", "toUpperCase() // user"))
    now = (repo / "lib.js").read_text()
    rows = [wrote(repo, now, now.replace("// user", "// user, and the chat's"))]
    said = staged_own(repo, monkeypatch, {"lib.js": rows})
    why = own_stage.WHY_OVERLAP.format(n=2)
    assert said == own_stage.not_staged("lib.js", why), said
    assert index(repo) == HEAD.encode()  # (nothing guessed)


def test_lines_it_wrote_changed_again_by_the_user_are_refused(repo, monkeypatch):  # noqa: F811
    committed(repo, HEAD)
    rows = [wrote(repo, HEAD, HEAD + OWN)]
    users(repo, HEAD + OWN.replace("pop()", "pop() // user"))
    said = staged_own(repo, monkeypatch, {"lib.js": rows})
    assert said.startswith("lib.js: nothing of it was staged - lines you wrote there"), said
    assert index(repo) == HEAD.encode()


def test_a_file_wholly_its_own_is_staged_as_a_plain_stage_does(repo, monkeypatch):  # noqa: F811
    committed(repo, HEAD)
    rows = [wrote(repo, HEAD, HEAD + OWN)]
    assert staged_own(repo, monkeypatch, {"lib.js": rows}) == "Staged 1: lib.js"
    assert index(repo) == (HEAD + OWN).encode()


@pytest.mark.parametrize("form", ["lf", "crlf"])
def test_with_autocrlf_its_own_lines_are_staged_as_git_stores_them(repo, monkeypatch, form):  # noqa: F811
    # (an agent or an editor left the file LF where git checks it out CRLF - or it is CRLF, as git
    # on Windows checks it out: the index keeps LF either way, as `git add` would)
    committed(repo, HEAD, autocrlf="true")
    turn = (lambda one: one.replace("\n", "\r\n")) if form == "crlf" else (lambda one: one)
    users(repo, turn(HEAD))
    rows = [wrote(repo, turn(HEAD), turn(HEAD + OWN))]
    users(repo, turn(TODO + HEAD + OWN))
    said = staged_own(repo, monkeypatch, {"lib.js": rows})
    assert said.startswith("Staged your own changes in lib.js"), said
    assert index(repo) == (HEAD + OWN).encode(), index(repo)


def test_with_autocrlf_a_lone_cr_is_refused_as_git_keeps_such_a_file_as_it_is(repo, monkeypatch):  # noqa: F811
    # (review: a text with a CR not followed by LF is binary to git's own turning - `git add` keeps
    # its CRLFs - while it was staged turned to LF here)
    committed(repo, "one\ntwo\nthree\n", autocrlf="true")
    users(repo, "one\r\ntwo\r\nthree\r\n")
    rows = [wrote(repo, "one\r\ntwo\r\nthree\r\n", "one\r\ntwo\r\nOWN\rX\r\nthree\r\n")]
    users(repo, "USER\r\none\r\ntwo\r\nOWN\rX\r\nthree\r\n")
    said = staged_own(repo, monkeypatch, {"lib.js": rows})
    assert said == own_stage.not_staged("lib.js", own_stage.WHY_ENDS), said
    assert index(repo) == b"one\ntwo\nthree\n"


def test_line_ends_git_keeps_as_they_are_and_that_differ_are_refused(repo, monkeypatch):  # noqa: F811
    committed(repo, HEAD)  # (LF in git, no autocrlf: CRLF on disk is a change of every line)
    crlf = HEAD.replace("\n", "\r\n")
    rows = [wrote(repo, crlf, crlf + OWN.replace("\n", "\r\n"))]
    said = staged_own(repo, monkeypatch, {"lib.js": rows})
    assert said == own_stage.not_staged("lib.js", own_stage.WHY_ENDS), said
    assert index(repo) == HEAD.encode()


def test_a_new_file_it_made_is_its_own_and_one_the_user_added_to_holds_its_lines_alone(
    repo,  # noqa: F811
    monkeypatch,
):
    rows = {"new.js": [wrote(repo, None, OWN, "new.js")]}
    assert staged_own(repo, monkeypatch, rows, ["new.js"]) == "Staged 1: new.js"
    run(repo, "reset", "-q")  # (unstaged again)
    users(repo, OWN + TODO, "new.js")
    said = staged_own(repo, monkeypatch, rows, ["new.js"])
    assert said.startswith("Staged your own changes in new.js (1 changed part)"), said
    assert index(repo, "new.js") == OWN.encode()
    assert "+// TODO(me)" in run(repo, "diff", "--", "new.js")


def test_a_call_that_stages_one_file_and_refuses_another_says_a_patch_holds_the_other_alone(
    repo,  # noqa: F811
    monkeypatch,
):
    # (F707: the test file was staged whole, lib.js refused; one patch of both then failed on the
    # staged one - "does not apply")
    committed(repo, HEAD)
    committed(repo, "test\n", "test.js")
    users(repo, HEAD.replace("toUpperCase()", "toUpperCase() // user"))
    now = (repo / "lib.js").read_text()
    rows = {
        "lib.js": [wrote(repo, now, now.replace("// user", "// user, and the chat's"))],
        "test.js": [wrote(repo, "test\n", "test\nmore\n", "test.js")],
    }
    said = staged_own(repo, monkeypatch, rows, ["lib.js", "test.js"])
    assert said.splitlines() == [
        "Staged 1: test.js",
        own_stage.not_staged("lib.js", own_stage.WHY_OVERLAP.format(n=2)),
        own_stage.STAGED_BESIDE.format(files="test.js", refused="lib.js"),
    ], said
    assert index(repo, "test.js") == b"test\nmore\n" and index(repo) == HEAD.encode()
    # (a file with no patch to stage beside it - staged already: nothing more is said)
    run(repo, "reset", "-q")
    run(repo, "add", "lib.js")
    users(repo, (repo / "lib.js").read_text() + "// more\n")
    said = staged_own(repo, monkeypatch, rows, ["lib.js", "test.js"])
    assert said.splitlines() == [
        "Staged 1: test.js",
        own_stage.not_staged("lib.js", own_stage.WHY_STAGED),
    ], said


def test_a_file_whose_writes_are_all_committed_has_nothing_of_its_own_and_the_call_goes_on(
    repo,  # noqa: F811
    monkeypatch,
):
    # (review: the chat wrote lib.js and committed it, the user edited it since; with no write left
    # since HEAD the check after the replay raised - "went wrong" - and test.js, staged whole
    # before it in the same call, stayed staged with nothing said)
    committed(repo, HEAD)
    committed(repo, "test\n", "test.js")
    mine = wrote(repo, HEAD, HEAD + OWN)
    run(repo, "commit", "-qam", "its own")
    users(repo, TODO + HEAD + OWN)
    rows = {"lib.js": [mine], "test.js": [wrote(repo, "test\n", "test\nmore\n", "test.js")]}
    said = staged_own(repo, monkeypatch, rows, ["lib.js", "test.js"])
    assert said.splitlines() == [
        "Staged 1: test.js",
        own_stage.not_staged("lib.js", own_stage.WHY_NONE),
    ], said
    assert index(repo) == (HEAD + OWN).encode()
    assert own_stage._own(["a\n"], ["a\n", "u\n"], []) == ["a\n"]  # (its smallest form)


def test_where_nothing_of_its_own_is_left_nothing_else_is_said():
    # (review, seed 317618: it took out the user's own line, which the user typed again with more;
    # nothing of git's copy changes, yet the check after the replay said "lines you took out there
    # stand there again" and offered a patch)
    was = words("def return }")
    got = own_stage._own(was, words("y u7 u5"), [(words("y"), [])])
    assert got == was, got


def test_a_file_it_never_wrote_stages_nothing(repo, monkeypatch):  # noqa: F811
    committed(repo, HEAD)
    users(repo, TODO + HEAD)
    said = staged_own(repo, monkeypatch, {})
    assert said == own_stage.THEIRS.format(path="lib.js"), said
    assert index(repo) == HEAD.encode()


def test_a_file_it_wrote_after_the_users_block_and_the_user_saved_again_is_built(repo, monkeypatch):  # noqa: F811
    # (review: `whose` reads "theirs" here - its write did not begin from HEAD, nor is the file as it
    # left it - and the tool said "KOLONİ has no record of you changing it", staging nothing)
    committed(repo, HEAD)
    users(repo, TODO + HEAD)
    rows = [wrote(repo, TODO + HEAD, TODO + HEAD + OWN)]
    users(repo, TODO.replace("yet", "yet, more") + HEAD + OWN)
    said = staged_own(repo, monkeypatch, {"lib.js": rows})
    assert said.startswith("Staged your own changes in lib.js (1 changed part)"), said
    assert index(repo) == (HEAD + OWN).encode()


def test_a_change_recorded_by_watching_a_cli_at_work_is_not_staged_as_its_own(repo, monkeypatch):  # noqa: F811
    # (review: one look of the watcher while a CLI worked saw the CLI's line and the user's own
    # `// TODO(me)` save as one row - "origin cli"; the index got the user's line under "Staged
    # your own changes")
    committed(repo, "one\ntwo\nthree\n")
    rows = [wrote(repo, "one\ntwo\nthree\n", "// TODO(me)\none\nTWO\nthree\n", origin="cli")]
    users(repo, "// TODO(me)\none\nTWO\nthree\nlater\n")
    said = staged_own(repo, monkeypatch, {"lib.js": rows})
    assert said == own_stage.not_staged("lib.js", own_stage.WHY_WATCHED), said
    assert index(repo) == b"one\ntwo\nthree\n"


def test_a_file_wholly_of_writes_seen_while_a_cli_worked_is_not_staged_whole(repo, monkeypatch):  # noqa: F811
    # (review: the watcher's rows chain from HEAD to the file as it is - "yours" - so the file went
    # to the plain stage whole, the user's save seen in a look with it)
    committed(repo, "one\ntwo\nthree\n")
    first = wrote(repo, "one\ntwo\nthree\n", "one\nTWO\nthree\n", origin="cli")
    second = wrote(repo, "one\nTWO\nthree\n", "// TODO(me)\none\nTWO\nthree\n", origin="cli")
    said = staged_own(repo, monkeypatch, {"lib.js": [first, second]})
    assert said == own_stage.not_staged("lib.js", own_stage.WHY_WATCHED), said
    assert index(repo) == b"one\ntwo\nthree\n"
    # (a delete of its own, then the file made again as watched: the watched row is seen first -
    # `whole` stages a file whole on any answer of `_since` but this one)
    gone = (
        "delete",
        sha256_text("one\ntwo\nthree\n"),
        sha256_text(""),
        "one\ntwo\nthree\n",
        "",
        "",
    )
    again = wrote(repo, None, "// TODO(me)\nnew\n", origin="cli")
    assert own_stage._refused([gone, again]) == own_stage.WHY_WATCHED


def test_only_whose_blank_lines_are_whose_in_doubt_is_staged_and_said(repo, monkeypatch):  # noqa: F811
    # (seen live, 22 Dec 2026: Codex's function between git's last line and the user's note, two
    # blank lines above each, was refused - "the lines around it repeat")
    base = "def sub(a, b):\n    return a - b\n\n\ndef mul(a, b):\n    return a * b\n"
    div = "\n\ndef div(a, b):\n    if not b:\n        return None\n    return a / b\n"
    note, last = "\n\n# my own unfinished note\n", "\n\ndef last():\n    pass\n"
    for name, end in (("end.py", ""), ("mid.py", last)):  # (at the file's end, and in it)
        committed(repo, base + end, name)
        rows = [wrote(repo, base + note + end, base + div + note + end, name)]
        said = staged_own(repo, monkeypatch, {name: rows}, [name])
        assert said.startswith(f"Staged your own changes in {name} (1 changed part)"), said
        assert said.endswith(own_stage.LOOK_BESIDE.format(path=name)), said
        assert index(repo, name) == (base + div + end).encode()


def test_a_blank_line_inside_its_own_string_is_never_dropped():
    # (review: "whose blank line" was settled by one of the string's own - git got `one`, `two`)
    text = "TEXT = '''one\n\ntwo'''\n"
    for was, before, after in (
        ("x = 1\n\n", "x = 1\n\n\n\n", f"x = 1\n\n\n{text}\n"),
        (
            "x = 1\n\ny = 2\n",
            "x = 1\n\n\n\n# note\ny = 2\n",
            f"x = 1\n\n\n\n{text}\n# note\ny = 2\n",
        ),
    ):
        was, before, after = (one.splitlines(True) for one in (was, before, after))
        got = own_stage._own(was, after, [(before, after)])
        assert isinstance(got, str) or text in "".join(got), got


def test_places_that_differ_in_more_than_blank_lines_are_refused_still():
    # (`WHY_PLACE`'s case below with blank lines at its end, one of them the user's)
    was = [*words("} { b b { b b b b"), "\n"]
    before = [*words("} u a { { b b b b b b"), "\n", "\n"]
    after = [*words("} u a { { b b X b b"), "\n", "\n"]
    got = own_stage._own(was, after, [(before, after)], beside := [])
    assert isinstance(got, str) and got.startswith(own_stage.WHY_PLACE.split("{n}")[0]), got
    assert not beside


def test_a_file_staged_already_with_nothing_more_to_stage_is_said_so(repo):  # noqa: F811
    committed(repo, HEAD)
    users(repo, HEAD + OWN)
    run(repo, "add", "lib.js")
    with pytest.raises(git.Refused, match=f"^{git.STAGED_ALREADY}: lib.js$"):
        git.sorted_to_stage(repo, ["lib.js"])
    with pytest.raises(git.Refused, match=f"^{git.NOT_LISTED}: none.js$"):
        git.sorted_to_stage(repo, ["lib.js", "none.js"])


def saved_as_git_reads(monkeypatch, save):
    """`save` done right before git reads the files of the next add."""
    done = git._done

    def saved(project, exe, what, *given, **more):
        if what == "add":
            save()
        return done(project, exe, what, *given, **more)

    monkeypatch.setattr(git, "_done", saved)


@pytest.mark.parametrize("was", ["changed", "new", "deleted", "conflict"])
def test_a_save_as_git_reads_the_file_is_not_staged_as_its_own(repo, monkeypatch, was):  # noqa: F811
    # (review: 0.3-0.4 s between the look that found the file its own and git's own reading of it)
    if was != "new":
        committed(repo, HEAD)
    if was == "deleted":
        (repo / "lib.js").unlink()
        rows = [("delete", sha256_text(HEAD), None, HEAD, None, "koloni")]
    else:
        rows = [wrote(repo, None if was == "new" else HEAD, HEAD + OWN)]
    if was == "conflict":
        blob = run(repo, "rev-parse", ":lib.js").strip()
        entries = "".join(f"100644 {blob} {n}\tlib.js\n" for n in (1, 2, 3))
        lines = f"0 {'0' * len(blob)}\tlib.js\n{entries}".encode()
        subprocess.run(["git", "update-index", "--index-info"], cwd=repo, input=lines, check=True)
    other = [wrote(repo, None, "o\n", "other.js")]
    before = run(repo, "ls-files", "-s", "--", "lib.js")
    saved_as_git_reads(monkeypatch, lambda: users(repo, TODO + HEAD + OWN))
    said = staged_own(
        repo, monkeypatch, {"lib.js": rows, "other.js": other}, ["lib.js", "other.js"]
    )
    moved = own_stage.not_staged("lib.js", own_stage.WHY_MOVED)
    assert said == f"Staged 1: other.js\n{moved}", said
    assert run(repo, "ls-files", "-s", "--", "lib.js") == before
    assert (repo / "lib.js").read_bytes() == (TODO + HEAD + OWN).encode()


def test_a_save_back_to_gits_copy_or_a_refused_add_leaves_the_index_as_it_was(repo, monkeypatch):  # noqa: F811
    committed(repo, HEAD)
    rows = {"lib.js": [wrote(repo, HEAD, HEAD + OWN)]}
    saved_as_git_reads(monkeypatch, lambda: users(repo, HEAD))
    said = staged_own(repo, monkeypatch, rows)
    assert said == own_stage.not_staged("lib.js", own_stage.WHY_MOVED), said

    users(repo, HEAD + OWN)
    monkeypatch.undo()
    saved_as_git_reads(monkeypatch, lambda: users(repo, TODO + HEAD + OWN))

    def refuses(*_given):
        raise git.Refused("no")

    monkeypatch.setattr(git, "_only_those", refuses)
    with pytest.raises(git.Refused, match=rf"^no \(lib.js: {own_stage.WHY_MOVED}\)$"):
        staged_own(repo, monkeypatch, rows)
    assert index(repo) == HEAD.encode()


@pytest.mark.parametrize("ends", ["\r\n", "mixed"])
def test_what_git_turns_as_it_stages_is_still_its_own(repo, monkeypatch, ends):  # noqa: F811
    committed(repo, HEAD)
    run(repo, "config", "core.autocrlf", "true")
    now = (HEAD + OWN).replace("\n", "\r\n", 2 if ends == "mixed" else -1)
    said = staged_own(repo, monkeypatch, {"lib.js": [wrote(repo, HEAD, now)]})
    assert said == "Staged 1: lib.js" and index(repo) == (HEAD + OWN).encode(), said


def test_a_file_staged_already_and_a_write_kept_as_digests_only_are_refused(repo, monkeypatch):  # noqa: F811
    committed(repo, HEAD)
    rows = [wrote(repo, HEAD, HEAD + OWN)]
    users(repo, TODO + HEAD + OWN)
    run(repo, "add", "lib.js")
    users(repo, TODO + HEAD + OWN + "// more\n")
    said = staged_own(repo, monkeypatch, {"lib.js": rows})
    # (its step is unstage, then stage with own: no patch by a command)
    assert said == (
        "lib.js: nothing of it was staged - it is staged already: unstage it first (the git tool), "
        "then stage your own changes."
    ), said
    run(repo, "reset", "-q")
    kind, before, after, _text, _after, origin = rows[0]
    said = staged_own(repo, monkeypatch, {"lib.js": [(kind, before, after, None, "", origin)]})
    assert said == own_stage.not_staged("lib.js", own_stage.WHY_DIGESTS), said
    assert said.endswith(own_stage.OTHER_WAY.format(path="lib.js"))
    closed = own_stage.not_staged("lib.js", own_stage.WHY_DIGESTS, git_closed=True)
    assert "git apply" in said and "git apply" not in closed and "without own" in closed
    assert own_stage.not_staged("a", own_stage.WHY_NONE).endswith("beyond what git holds already.")


def test_a_file_over_the_lines_it_replays_on_is_refused_before_any_replay(repo, monkeypatch):  # noqa: F811
    # (review: a 1 MiB JSON or lock file was minutes of replay; a few bytes a line here)
    many = "x\n" * own_stage.MOST_LINES
    committed(repo, many)
    rows = [wrote(repo, many, many + "mine\n")]
    users(repo, "user\n" + many + "mine\n")
    replayed = []
    monkeypatch.setattr(own_stage, "_own", lambda *given: replayed.append(given))
    said = staged_own(repo, monkeypatch, {"lib.js": rows})
    assert said == own_stage.not_staged("lib.js", "it is over 4000 lines long"), said
    assert replayed == [] and index(repo) == many.encode()


def test_a_filter_on_a_file_staged_by_parts_is_not_asked_about(repo, monkeypatch):  # noqa: F811
    # (review: with own, the card asked the user about the filter of a file `built` then refused
    # for that filter; only a file staged whole runs it)
    from types import SimpleNamespace

    from app.agent.git_tool_mixin import GitToolMixin

    committed(repo, HEAD)
    (repo / ".gitattributes").write_text("*.js filter=mine\n")
    run(repo, "add", ".gitattributes")
    run(repo, "commit", "-qm", "attributes")
    run(repo, "config", "filter.mine.clean", "cat")
    rows = {"lib.js": [wrote(repo, HEAD, HEAD + OWN)]}
    users(repo, TODO + HEAD + OWN)
    digests = {waiting.path_key(p): [one[:3] for one in found] for p, found in rows.items()}
    monkeypatch.setattr(waiting, "own_writes", lambda _factory, _cid: digests)
    monkeypatch.setattr(waiting, "own_texts", lambda _factory, _cid, path: rows.get(path, []))
    runner = SimpleNamespace(_factory=None, settings=SimpleNamespace(runtime_root=repo.parent))
    args = {"paths": ["lib.js"], "own": True}
    _line, why, stage = GitToolMixin._git_staging(runner, repo, "stage", args, "c")  # type: ignore[arg-type]
    assert why is False
    assert stage() == own_stage.not_staged("lib.js", own_stage.WHY_FILTER.format("mine"))


def test_a_link_in_the_folder_is_said_as_a_link(repo):  # noqa: F811
    committed(repo, HEAD)
    try:
        (repo / "link.js").symlink_to(repo / "lib.js")
    except OSError:
        pytest.skip("no symbolic links here")
    assert own_stage._texts(repo, "link.js", None) == own_stage.WHY_FOLDER_LINK


def test_a_change_put_on_lines_it_cannot_place_is_unclear():
    # (the replay alone: a run that stands changed is never guessed at)
    applied = own_stage._applied
    assert applied(["a\n", "b\n"], ["a\n", "b\n"], ["a\n", "x\n", "b\n"]) == ["a\n", "x\n", "b\n"]
    # (there already, as it has it: left)
    assert applied(["a\n", "x\n", "b\n"], ["a\n", "b\n"], ["a\n", "x\n", "b\n"]) == [
        "a\n",
        "x\n",
        "b\n",
    ]
    # (inside the others' block, neither neighbour its own: where it goes is not known)
    with pytest.raises(own_stage.Unclear):
        applied(
            ["a\n", "b\n"], ["a\n", "u1\n", "u2\n", "b\n"], ["a\n", "u1\n", "x\n", "u2\n", "b\n"]
        )


JS = "function a() {\n  return 1\n}\n\nfunction b() {\n  return 2\n}\n"
SHOUT = JS.replace("function b", "function shout(t) {\n  // todo\n}\n\nfunction b")


def lines(text: str) -> list[str]:
    return text.splitlines(True)


def test_a_line_it_wrote_inside_the_users_unfinished_function_is_refused(repo, monkeypatch):  # noqa: F811
    # (review of G114: the user's `shout` ends with a `}` like the `}` above it, so a diff pairs the
    # user's `}` with `a`'s; the chat's line inside `shout` went into `a` and "Staged your own
    # changes" was said. The user's block is not in the index: the line has no place there.)
    committed(repo, JS)
    users(repo, SHOUT)
    rows = [wrote(repo, SHOUT, SHOUT.replace("  // todo\n", "  // todo\n  return t + '!'\n"))]
    said = staged_own(repo, monkeypatch, {"lib.js": rows})
    assert said == own_stage.not_staged("lib.js", own_stage.WHY_OVERLAP.format(n=7)), said
    assert index(repo) == JS.encode()
    # (its smallest form: A } -> the user's U1 } after it -> the chat's X inside the user's)
    with pytest.raises(own_stage.Unclear):
        own_stage._applied(
            lines("A\n}\nB\n}\n"), lines("A\n}\nU1\n}\nB\n}\n"), lines("A\n}\nU1\nX\n}\nB\n}\n")
        )


@pytest.mark.parametrize(
    ("name", "head", "before", "after", "users_line"),
    [  # (review of the fix round: its change read by fewest lines was the user's line moved)
        (  # the chat moves function a below the user's draft line, in one write
            "lib.js",
            JS,
            JS.replace("function b", "const API_KEY_DRAFT = 'do-not-commit-yet'\nfunction b"),
            "const API_KEY_DRAFT = 'do-not-commit-yet'\n" + JS,
            "API_KEY_DRAFT",
        ),
        (  # Ruby: it takes out the last `end` and blank, adds a function after the user's line
            "lib.rb",
            "def c\n  x\nend\n\ndef f1\n  x\nend\n\n",
            "def c\n  x\nend\n\ndef f1\n  x\nend\n\n  draft_of_the_user\n",
            "def c\n  x\nend\n\ndef f1\n  x\n  draft_of_the_user\ndef c1\n  nil\nend\n\n",
            "draft_of_the_user",
        ),
    ],
)
def test_lines_it_moves_past_the_users_line_never_carry_that_line_into_the_index(
    repo,  # noqa: F811
    monkeypatch,
    name,
    head,
    before,
    after,
    users_line,
):
    committed(repo, head, name)
    users(repo, before, name)
    said = staged_own(repo, monkeypatch, {name: [wrote(repo, before, after, name)]}, [name])
    assert said == own_stage.not_staged(name, own_stage.WHY_UNWRITTEN), said
    assert index(repo, name) == head.encode()
    assert users_line not in run(repo, "diff", "--cached")


MINE = "function mine() {\n  return 3\n}\n\n"


@pytest.mark.parametrize(
    ("target", "before", "after", "staged"),
    [  # (the live scenario's shapes: the user's block last, first, mid-file; its own after it, before)
        (HEAD, HEAD + TODO, HEAD + TODO + OWN, HEAD + OWN),
        (HEAD, TODO + HEAD, TODO + HEAD + OWN, HEAD + OWN),
        (
            JS,
            SHOUT,
            SHOUT.replace("function b", MINE + "function b"),
            JS.replace("function b", MINE + "function b"),
        ),
        (
            JS,
            SHOUT,
            SHOUT.replace("function shout", MINE + "function shout"),
            JS.replace("function b", MINE + "function b"),
        ),
        (
            JS,
            JS + "\nfunction s() {\n}\n",
            JS + "\nfunction s() {\n}\n\nfunction m() {\n}\n",
            JS + "\nfunction m() {\n}\n",
        ),
        ("a\nb\n", "a\nU\nb\n", "a\nU\nX\nb\n", "a\nX\nb\n"),
        ("a\nb\n", "a\nU\nb\n", "a\nX\nU\nb\n", "a\nX\nb\n"),
    ],
)
def test_its_own_beside_the_users_block_lands_where_it_wrote_it(target, before, after, staged):
    assert "".join(own_stage._applied(lines(target), lines(before), lines(after))) == staged


def _a_case(rnd: random.Random):
    """A committed file of few, much repeated lines; the user's edits on it (each line with the
    committed line it is, None: the user's - "u0", "u1"... a line only the user wrote); the chat's
    change of that (X and Y, copies of lines that are not "u", or such lines moved: never a "u"
    line), as lines and as what it changed ((i, j, new) of the user's file). None where the user's
    edits undo each other somewhere (a line deleted and written back): whose a line is, is no fact."""
    base = [rnd.choice("}{ab") + "\n" for _ in range(rnd.randint(0, 6))]
    users: list[tuple[str, int | None]] = [(line, n) for n, line in enumerate(base)]
    marks = iter(range(99))

    def users_line(other: str = "") -> str:
        return rnd.choice(
            [*(one + "\n" for one in "}{a" if one + "\n" != other), f"u{next(marks)}\n"]
        )

    for _ in range(rnd.randint(1, 2)):
        at = rnd.randint(0, len(users))
        if rnd.random() < 0.5 or not users:
            users[at:at] = [(users_line(), None) for _ in range(rnd.randint(1, 3))]
        elif rnd.random() < 0.5:
            at = min(at, len(users) - 1)
            users[at] = (users_line(users[at][0]), None)
        else:
            del users[min(at, len(users) - 1)]
    before = [line for line, _n in users]
    if _common(base, before) != sum(n is not None for _line, n in users):
        return None
    copied = [line for line in before if not line.startswith("u")]
    changes = _moved(rnd, before) if rnd.random() < 0.3 else []
    at = len(users) + 1 if changes else 0
    while at <= len(users) and len(changes) < 2:
        i = rnd.randint(at, len(users))
        j = i if rnd.random() < 0.5 or i == len(users) else min(len(users), i + rnd.randint(1, 2))
        pool = ["X\n", "Y\n", *(copied if rnd.random() < 0.5 else [])]
        changes.append((i, j, [rnd.choice(pool) for _ in range(rnd.randint(i == j, 2))]))
        at = j + 1 + (i == j)
    after, last = [], 0
    for i, j, new in changes:
        after += [*before[last:i], *new]
        last = j
    after += before[last:]
    return base, users, after, changes


def _moved(rnd: random.Random, before: list[str]) -> list:
    """One or two lines of `before` (no "u" line) moved past others, as `_a_case`'s changes; []
    where there is no such move."""
    start = rnd.randrange(len(before)) if before else 0
    end = min(len(before), start + rnd.randint(1, 2))
    spots = [k for k in range(len(before) + 1) if k <= start - 2 or k > end]
    if start == end or any(one.startswith("u") for one in before[start:end]) or not spots:
        return []
    k = rnd.choice(spots)
    return sorted([(start, end, []), (k, k, before[start:end])])


def _common(one: list[str], other: list[str]) -> int:
    """The most lines two lists share in order."""
    row = [0] * (len(other) + 1)
    for line in one:
        new = [0]
        for k, theirs in enumerate(other):
            new.append(row[k] + 1 if line == theirs else max(row[k + 1], new[k]))
        row = new
    return row[-1]


def _reference(base: list[str], users: list, changes: list) -> list[str] | None:
    """`base` with only the chat's `changes` of the user's file (`users`, by whose each line is) put
    where it wrote them; None where that has no one place: a change of the user's lines (taking
    them out alone is nothing), of committed lines apart, or put beside no committed line."""
    put = []
    for i, j, new in changes:
        whose = [n for _line, n in users[i:j]]
        if j > i and all(n is None for n in whose) and not new:
            continue
        if j > i:
            if None in whose or whose != list(range(whose[0], whose[0] + len(whose))):
                return None
            put.append((whose[0], whose[-1] + 1, new))
            continue
        left = users[i - 1][1] if i else -1
        right = users[i][1] if i < len(users) else len(base)
        if left is None and right is None:
            return None
        spot = right if left is None else left + 1
        if right is not None and left is not None and right != left + 1:
            return None
        put.append((spot, spot, new))
    done = list(base)
    for start, end, new in reversed(put):
        done[start:end] = new
    return done


def test_what_it_builds_is_only_its_own_change_as_it_wrote_it_or_nothing():
    # A property: where `_own` builds content, it is the committed file with only the chat's
    # changes put where it wrote them - every way its change reads (`_readings`: lines repeat) that
    # has one place giving those same lines; where none has (its change on the user's lines,
    # inside their block, by lines they took out) it builds nothing. (Readings of its change not
    # read are `_readings`' shortcut: `test_a_change_that_reads_in_ways_not_read_is_refused`.) Where it
    # moves or copies lines, which lines are its own is no fact either - but a line only the user
    # wrote ("u0") is never built: a move of its lines past the user's line reads, by fewest lines,
    # as the user's line moved (`_only_written`).
    rnd = random.Random(0)
    built = 0
    for _ in range(3000):
        case = _a_case(rnd)
        if case is None:
            continue
        base, users, after, changes = case
        before = [line for line, _n in users]
        readings = [changes] + [
            [(i1, i2, after[j1:j2]) for i1, i2, j1, j2 in way]
            for way in own_stage._readings(before, after)
        ]
        want = {tuple(one) for way in readings if (one := _reference(base, users, way)) is not None}
        got = own_stage._own(base, after, [(before, after)])
        if isinstance(got, str) or got == base:
            continue
        built += 1
        assert not [one for one in got if one.startswith("u")], (base, users, after, got)
        if all(one in ("X\n", "Y\n") for _i, _j, new in changes for one in new):
            assert want == {tuple(got)}, (base, users, after, got, want)
    assert built > 500  # (no test of refusing everything)


def test_the_git_tools_own_stage_and_commit_hold_only_its_function_and_nothing_is_said_of_it(
    make_client,
    wait_run,
    repo,  # noqa: F811
):
    # At Full auto it runs with no card (the line `git add --patch -- lib.js`, ordinary local git);
    # its commit is no "staged only in part" one, and KOLONİ writes no line of it under the answer.
    (repo / "lib.js").write_text("one\ntwo\nthree\nfour\nfive\nsix\nseven\neight\n")
    run(repo, "add", "lib.js")
    run(repo, "commit", "-qm", "lib")

    async def users_block(_on_delta):  # (the user's save while it works: on no record)
        held = (repo / "lib.js").read_text()
        (repo / "lib.js").write_text("// TODO(me): not finished\n" + held)
        return step(call("git", {"action": "stage", "paths": ["lib.js"], "own": True}, "g1"))

    lead = [
        step(edit("seven", "SEVEN-lead", "e1", path="lib.js")),
        users_block,
        step(call("git", {"action": "commit", "message": "Seven"}, "g2")),
        text("done"),
    ]
    client, model, cid = chat(make_client, wait_run, repo, lead, "Commit your own change only.")
    calls = model.calls_of["Lead"][-1]
    assert tool_result(calls, "g1").startswith("Staged your own changes in lib.js (1 changed part)")
    sha = run(repo, "rev-parse", "HEAD")
    assert tool_result(calls, "g2") == f"Committed {sha[:12]}: Seven", tool_result(calls, "g2")
    assert COMMITTED_UNSEEN.format(files="lib.js") not in tool_result(calls, "g2")
    assert not own_stage.ours(repo, "lib.js")  # (what it staged is committed: its mark goes)
    shown = run(repo, "show", "HEAD:lib.js")
    assert "SEVEN-lead" in shown and "TODO(me)" not in shown
    assert (repo / "lib.js").read_text().startswith("// TODO(me): not finished\n")
    snap = client.get(f"/api/conversations/{cid}").json()
    (command,) = [one for one in snap["commands"] if "--patch" in one["command"]]
    assert command["command"] == "git add --patch -- lib.js" and command["status"] == "exited"
    assert koloni(client, cid) == []  # (its own lines alone: nothing to say of it)


def test_a_plain_stage_tells_own_first_only_of_a_file_that_holds_its_own_lines(
    make_client,
    wait_run,
    repo,  # noqa: F811
):
    # (F703: "to commit only your own lines" was said of the user's own files too, where there are
    # none of its own; and the way it offers first is the stage with own true)
    for name in ("lib.js", "theirs.js"):
        (repo / name).write_text("one\ntwo\nthree\n")
    run(repo, "add", "-A")
    run(repo, "commit", "-qm", "two")
    (repo / "theirs.js").write_text("one\ntwo\nthree\nuser\n")

    async def users_line(_on_delta):
        (repo / "lib.js").write_text((repo / "lib.js").read_text() + "user\n")
        return step(call("git", {"action": "stage", "paths": ["lib.js", "theirs.js"]}, "g1"))

    lead = [step(edit("two", "TWO-lead", "e1", path="lib.js")), users_line, text("done")]
    _client, model, _cid = chat(make_client, wait_run, repo, lead, "stage them")
    files = waiting.paths_said(["lib.js", "theirs.js"])
    want = (
        "Staged 2: lib.js, theirs.js"
        + STAGED_NOT_YOURS.format(files=files)
        + STAGED_OWN_FIRST.format(files="lib.js")
    )
    assert tool_result(model.calls_of["Lead"][-1], "g1") == want
    # (what is left where it cannot is the stage's own answer's to say, by who reads it)
    assert "own true" in IN_THE_WAY_MIXED and "git apply" not in IN_THE_WAY_MIXED


def words(text: str) -> list[str]:
    return [one + "\n" for one in text.split()]


@pytest.mark.parametrize(
    ("base", "before", "after", "why"),
    [  # (the smallest the property found, in 280,000 generated cases: which lines its deletion or
        # insertion took is no fact, and a reading between those read put it elsewhere in git's
        # copy - strict xfail tests until one reading with no place beside one with a place was
        # refused where more ways to read it are left, `_unread`; two of them take lines out that,
        # read one way, are the user's: `Taken` comes first)
        ("a a { b { }", "u { b } { } { {", "u { b } { {", own_stage.WHY_TAKEN),
        ("} { b b { b b b b", "} u a { { b b b b b b", "} u a { { b b X b b", own_stage.WHY_PLACE),
        ("a b a } a", "a b a a", "a X", own_stage.WHY_TAKEN),  # (its kept `a`: first, last, middle)
    ],
)
def test_a_change_that_reads_in_ways_not_read_is_refused(base, before, after, why):
    was, now = words(before), words(after)
    said = own_stage._own(words(base), now, [(was, now)])
    assert said.startswith(why.split("{n}")[0]), said


def test_each_refusal_says_its_own_cause():
    # (F707: a check that could not place lines said "lines you wrote there were changed again after
    # you wrote them" - nobody had touched them)
    head = words("a b c")
    mine = words("a b c X")
    said = own_stage._own(head, mine + words("u") * 600, [(head, mine)])
    assert said == own_stage.WHY_SAVED_MANY, said
    assert own_stage._own(head, words("a b c Y"), [(head, mine)]) == own_stage.WHY_AGAIN.format(n=4)
    unclear = {own_stage.WHY_PLACE, own_stage.WHY_UNPLACED, own_stage.WHY_SAVED_MANY}
    assert not [one for one in unclear if "changed again" in one]


# F707, live with Codex luna: the user's unfinished block right above `module.exports` - the natural
# place for a new helper -, the chat's function right above that block and, by a second write, the
# exports line right below it changed. `own` refused 3 times of 3 ("lines you wrote there were
# changed again after you wrote them"): a diff of git's copy and the folder's read its two writes as
# one change the user's block split, the lines around them repeating (`}`, a blank line).
TEXT = (
    "'use strict'\n\nfunction upper(text) {\n  return text.toUpperCase()\n}\n\n"
    "function lower(text) {\n  return text.toLowerCase()\n}\n\nmodule.exports = { upper, lower }\n"
)
BLOCK = TODO + "\n"  # (the user's 5 lines)
LAST_WORD = "function lastWord(text) {\n  return text.split(' ').pop()\n}\n\n"
EXPORTS = "module.exports = { upper, lower }"
OWN_EXPORTS = "module.exports = { upper, lower, lastWord }"


def changed(diff: str) -> tuple[list[str], list[str]]:
    """The lines a diff adds and takes out, each sorted."""
    rows = [one for one in diff.splitlines() if not one.startswith(("+++", "---"))]
    added = sorted(one[1:] for one in rows if one.startswith("+"))
    return added, sorted(one[1:] for one in rows if one.startswith("-"))


def mine_beside(below: bool) -> tuple[str, str, str]:
    """The live file with the user's block: before the chat, after its function, after its exports."""
    users_file = TEXT.replace(EXPORTS, BLOCK + EXPORTS)
    put = (EXPORTS, LAST_WORD + EXPORTS) if below else (BLOCK, LAST_WORD + BLOCK)
    with_function = users_file.replace(*put)
    return users_file, with_function, with_function.replace(EXPORTS, OWN_EXPORTS)


@pytest.mark.parametrize("form", ["lf", "crlf"])
@pytest.mark.parametrize("below", [False, True])
def test_its_lines_right_above_and_below_the_users_block_are_staged_alone(
    repo,  # noqa: F811
    monkeypatch,
    form,
    below,
):
    # (and with its function right below the user's block: between the block and the exports line)
    committed(repo, TEXT, "text.js", autocrlf="true" if form == "crlf" else "false")
    turn = (lambda one: one.replace("\n", "\r\n")) if form == "crlf" else (lambda one: one)
    users_file, with_function, done = (turn(one) for one in mine_beside(below))
    users(repo, users_file, "text.js")
    rows = [
        wrote(repo, users_file, with_function, "text.js"),
        wrote(repo, with_function, done, "text.js"),
    ]
    said = staged_own(repo, monkeypatch, {"text.js": rows}, ["text.js"])
    assert said.startswith("Staged your own changes in text.js ("), said
    assert index(repo, "text.js") == TEXT.replace(EXPORTS, LAST_WORD + OWN_EXPORTS).encode()
    assert (repo / "text.js").read_bytes() == done.encode()  # (the folder's file untouched)
    own = [*LAST_WORD.splitlines(), OWN_EXPORTS]
    assert changed(run(repo, "diff", "--cached", "--", "text.js")) == (sorted(own), [EXPORTS])
    assert changed(run(repo, "diff", "--", "text.js")) == (sorted(BLOCK.splitlines()), [])
    run(repo, "commit", "-qm", "Add lastWord")
    assert "TODO(me)" not in run(repo, "show", "HEAD:text.js")


@pytest.mark.parametrize("watched", [False, True])
def test_the_users_block_saved_between_its_two_writes(repo, monkeypatch, watched):  # noqa: F811
    # (the user saved the block right below its new function after its first write, before its
    # second: on no record - or seen by the watcher while a CLI worked, which is never staged so)
    committed(repo, TEXT, "text.js")
    first = wrote(repo, TEXT, TEXT.replace(EXPORTS, LAST_WORD + EXPORTS), "text.js")
    saved = TEXT.replace(EXPORTS, LAST_WORD + BLOCK + EXPORTS)
    seen = wrote(repo, first[4], saved, "text.js", origin="cli")
    second = wrote(repo, saved, saved.replace(EXPORTS, OWN_EXPORTS), "text.js")
    rows = [first, seen, second] if watched else [first, second]
    said = staged_own(repo, monkeypatch, {"text.js": rows}, ["text.js"])
    if watched:
        assert said == own_stage.not_staged("text.js", own_stage.WHY_WATCHED), said
        assert index(repo, "text.js") == TEXT.encode()
        return
    assert said.startswith("Staged your own changes in text.js ("), said
    assert index(repo, "text.js") == TEXT.replace(EXPORTS, LAST_WORD + OWN_EXPORTS).encode()
    assert changed(run(repo, "diff", "--", "text.js")) == (sorted(BLOCK.splitlines()), [])


THREE = (
    "function a() {\n}\n\nfunction b() {\n}\n\nfunction c() {\n}\n\nmodule.exports = { a, b, c }\n"
)
USERS_U = "function u() {\n}\n\n"
MINE_D = "function d() {\n}\n\n"


@pytest.mark.parametrize("below", [False, True])
@pytest.mark.parametrize("one_write", [False, True])
def test_three_equal_closing_lines_around_its_lines_and_the_users_block(below, one_write):
    # (`}` and a blank line, four times over: each of its writes pins where its lines went)
    exports, own_exports = "module.exports = { a, b, c }", "module.exports = { a, b, c, d }"
    users_file = THREE.replace(exports, USERS_U + exports)
    put = (exports, MINE_D + exports) if below else (USERS_U, MINE_D + USERS_U)
    with_function = users_file.replace(*put)
    done = with_function.replace(exports, own_exports)
    writes = (
        [(users_file, done)] if one_write else [(users_file, with_function), (with_function, done)]
    )
    got = own_stage._own(lines(THREE), lines(done), [(lines(b), lines(a)) for b, a in writes])
    assert got == lines(THREE.replace(exports, MINE_D + own_exports)), got


def test_a_line_it_took_out_and_the_user_put_back_is_refused():
    # (its change there no longer stands in the file: a commit of it would take out a line the
    # folder holds again)
    base, gone, back = words("a b c D e"), words("a b c e"), words("a b c D e X")
    why = own_stage.WHY_BACK.format(n=4)
    assert own_stage._own(base, base, [(base, gone)]) == why  # (put back after its write)
    assert own_stage._own(base, back, [(base, gone), (base, back)]) == why  # (between its writes)
    assert own_stage._own(base, back, [(base, gone), (gone, words("a b c e X"))]) == (
        own_stage.WHY_BACK.format(n=4)  # (or after both)
    )


def test_a_line_it_wrote_the_user_may_have_taken_out_is_refused():
    # (two equal lines, one of them its own; the user took one out after its write: which is no
    # fact)
    base = words("a }")
    mine = words("a } }")
    said = own_stage._own(base, words("a }"), [(base, mine)])
    assert said == own_stage.WHY_UNPLACED.format(n=2), said


def _a_chain(rnd: random.Random):
    """A committed file of few, much repeated lines; one or two writes of the chat's (each a run of
    lines put in, or one line replaced or taken out, X and Y among them); the user's block of
    "u" lines and repeated ones right above or below one of them (sometimes anywhere), saved before
    its first write, between its writes or after the last; and sometimes a line it wrote ("X" or
    "Y" that stands once) changed by the user after. As (git's copy, the writes, the file now, what
    holds only its changes, whether the user changed a line of its); None where two writes share
    a place."""
    pool = ["}\n", "\n", "{\n", "a\n", "});\n"]
    n = rnd.randint(0, 8)
    base, count = [rnd.choice(pool) for _ in range(n)], rnd.randint(1, 2)
    edits = []
    for _ in range(count):
        replace = n > 0 and rnd.random() < 0.4
        at = rnd.randint(0, n - 1) if replace else rnd.randint(0, n)
        if at in [one[0] for one in edits]:
            return None
        new = [
            rnd.choice(["X\n", "Y\n", *pool]) for _ in range(rnd.randint(0 if replace else 1, 3))
        ]
        edits.append((at, replace, new))
    block = [
        f"u{k}\n" if rnd.random() < 0.5 else rnd.choice(pool) for k in range(rnd.randint(1, 4))
    ]
    block[rnd.randrange(len(block))] = "u9\n"
    at, replace, _new = rnd.choice(edits)
    side = rnd.choice([0, 1])
    spot = (at + side * replace if rnd.random() < 0.8 else rnd.randint(0, n), side)
    when = rnd.randint(0, count)

    def state(done: int, user: bool) -> list[str]:
        out = []
        for slot in range(n + 1):
            groups = [
                new for k, (at, rep, new) in enumerate(edits) if at == slot and not rep and k < done
            ]
            if user and spot[0] == slot:
                groups.insert(len(groups) if spot[1] else 0, block)
            out += [line for group in groups for line in group]
            if slot < n:
                rep = [k for k, (at, rep, _new) in enumerate(edits) if rep and at == slot]
                out += edits[rep[0]][2] if rep and rep[0] < done else [base[slot]]
        return out

    writes = [(state(k, when <= k), state(k + 1, when <= k)) for k in range(count)]
    there, want, again = state(count, True), state(count, False), False
    k = rnd.randrange(count)
    at, replace, new = edits[k]
    alone = [x for x, line in enumerate(new) if line in ("X\n", "Y\n") and want.count(line) == 1]
    if alone and rnd.random() < 0.2:
        edits[k] = (at, replace, [*new[: alone[0]], "u7\n", *new[alone[0] + 1 :]])
        there, again = state(count, True), True
    return base, writes, there, want, again


def test_beside_the_users_block_it_stages_exactly_its_own_lines_or_nothing():
    # A property over generated chains (the record's writes, the user's block beside them saved at
    # any time): what is built is git's copy with only the chat's changes, never a user's line;
    # where the user changed a line of its after it wrote it, nothing. Measured on 20,000 chains
    # (seed 0), 16,625 with a change of its own: staged 12,822 before, 14,484 now; of those where
    # the user changed nothing of its own, refused 2,630 before (1,833 "changed again" by the
    # folder's check) and 968 now (886 placing on git's copy, 82 lines it took out that stand
    # again in the user's block). A user's line staged: 0 before and now.
    rnd, staged, refused, blank = random.Random(0), 0, 0, 0
    for _ in range(4000):
        case = _a_chain(rnd)
        if case is None or case[3] == case[0]:
            continue
        base, writes, there, want, again = case
        beside: list[int] = []
        got = own_stage._own(base, there, writes, beside)
        if isinstance(got, str):
            refused += 1
            continue
        staged += 1
        # (whose blank line is whose may be a reading, `_but_blank` - said so, and nothing else is)
        same = got == want or beside and own_stage._full(got) == own_stage._full(want)
        assert not again and same, (base, writes, there, want, got)
        blank += got != want
    assert blank < staged / 200, (blank, staged)  # (8 of 2,895, each said)
    assert staged > 2500 and refused < staged / 4, (staged, refused)


def lns(*texts: str) -> list[str]:
    return [one + "\n" for one in texts]


@pytest.mark.parametrize(
    ("was", "before", "after"),
    [  # (review of k-own-2, its generator's seeds: each staged what was not git's copy with only
        # the chat's writes - now each is refused, "which lines a change of yours took out cannot
        # be told")
        (lns("x", "}"), lns("}", "x", "}"), lns("}")),  # 37075: the EMPTY file, git's `}` gone too
        (  # 2273: the index got `return` alone
            lns("def f0", "return", "}"),
            lns("return", "}", "def f0", "return", "}"),
            lns("return", "return", "}"),
        ),
        (  # 14625: an order the chat never wrote
            lns("return", "u1"),
            lns("return", "u1", "u3", "y"),
            lns("return", "u1", "u3", "a6", "a7", "u3"),
        ),
        (lns("x", "}", "", "x"), lns("x", "}", "x"), lns("x", "a5")),  # 194054: `'' x a5` staged
    ],
)
def test_a_change_that_takes_out_lines_with_no_place_in_gits_copy_is_refused(was, before, after):
    said = own_stage._own(was, after, [(before, after)])
    assert said.startswith(own_stage.WHY_TAKEN.split("{n}")[0]), said


def _a_shape(rnd: random.Random):
    """The shapes `_a_chain` lacks: its write takes out one of the user's uncommitted lines (and puts
    an X among git's lines); puts lines between two of the user's; takes out a run across a line the
    user took out. As (shape, git's copy, the writes, the file now, what holds only its changes -
    None: they have no place in git's copy)."""
    pool = ["}\n", "\n", "{\n", "a\n", "});\n"]
    n = rnd.randint(3, 8)
    base = [rnd.choice(pool) for _ in range(n)]
    block = [
        (f"u{k}\n" if rnd.random() < 0.5 else rnd.choice(pool), "u")
        for k in range(rnd.randint(2, 4))
    ]
    block[rnd.randrange(len(block))] = ("u9\n", "u")
    shape = rnd.choice(["cut", "inside", "across"])
    items: list[tuple[str, int | str]] = [(line, i) for i, line in enumerate(base)]
    gone = rnd.randint(1, n - 2) if shape == "across" else -9
    items = [one for one in items if one[1] != gone]
    q = rnd.choice([k for k in range(len(items) + 1) if k != gone])
    items[q:q] = block
    before = [line for line, _whose in items]
    if shape == "across":
        after = [line for line, whose in items if whose not in (gone - 1, gone + 1)]
        want = [line for i, line in enumerate(base) if i not in (gone - 1, gone + 1)]
    elif shape == "cut":
        out = block[rnd.randrange(len(block))]
        x = rnd.randint(0, n)
        kept = [one for one in items if one is not out]
        at = next((i for i, one in enumerate(kept) if one[1] == x), len(kept))
        after = [line for line, _whose in [*kept[:at], ("X\n", "x"), *kept[at:]]]
        want = [*base[:x], "X\n", *base[x:]]
    else:
        k = rnd.randrange(len(block) - 1)
        lines = [rnd.choice(["X\n", *pool]) for _ in range(rnd.randint(1, 2))]
        after = before[: q + k + 1] + lines + before[q + k + 1 :]
        want = None
    there = ["u8\n", *after] if rnd.random() < 0.3 else after  # (a save of the user's after it)
    return shape, base, [(before, after)], there, want


def test_its_write_on_the_users_lines_stages_exactly_its_own_or_says_where_it_reads():
    # A property over `_a_shape`: never a user's line staged; where its write takes out the user's
    # line or a run across one the user took out, what is staged is git's copy with only its
    # changes; lines it put between two of the user's have no place in git's copy - where one of
    # them is staged (they slid out among equal lines), the answer says where it was put among equal
    # lines is KOLONİ's reading (`beside`). Measured on 20,000 (seed 0), before the refusal of a
    # reading that takes out lines with no place (`Taken`) and after: across 498 right / 325 WRONG
    # -> 163 right / 0 wrong; cut 5,577 right -> 5,563 right (5 with the sentence); between 304
    # staged without a word -> 304 with the sentence, the rest refused.
    rnd, staged, blank = random.Random(0), 0, 0
    for _ in range(3000):
        shape, base, writes, there, want = _a_shape(rnd)
        beside: list[int] = []
        got = own_stage._own(base, there, writes, beside)
        if isinstance(got, str):
            continue
        staged += 1
        assert not [one for one in got if one.startswith("u")], (shape, base, writes, got)
        same = got == want or beside and own_stage._full(got) == own_stage._full(want or [])
        assert same if want is not None else beside, (shape, base, writes, there, got)
        blank += want is not None and got != want
    assert blank < staged / 50, (blank, staged)
    assert staged > 800, staged


def test_a_look_past_its_time_is_refused_and_ends_soon_after(tmp_path):
    # (review: at the 4000-line cap, lines of two kinds in runs of falling length, `difflib`'s
    # longest-match search alone took 44 s and one write's look 88 s, in a thread a stopped answer
    # cannot stop. The bomb rule: ~6 KB here, in a process of its own with a time limit; the look
    # is timed, not the interpreter's start. Unbounded this shape took 5.4 s here.)
    import os
    import subprocess
    import sys
    from pathlib import Path

    from tests.conftest import scaled

    probe = tmp_path / "probe.py"
    probe.write_text(
        "import random, time\n"
        "from app.agent import own_stage as o\n"
        "rnd = random.Random(1)\n"
        "was = [rnd.choice(['}\\n', '\\n']) for _ in range(2000)]\n"
        "at, pos = set(), 0\n"
        "for i in range(240):\n"
        "    pos += max(1, 2 * (2000 // 240) * (240 - i) // 240)\n"
        "    at.add(pos)\n"
        "mine = [one for i, line in enumerate(was) for one in (['u\\n'] if i in at else []) + [line]]\n"
        "users, after = was[:5] + ['v\\n'] * 20 + was[5:], mine[:5] + ['v\\n'] * 20 + mine[5:]\n"
        "o._UNTIL.set(time.monotonic() + 0.5)\n"
        "at = time.monotonic()\n"
        "said = o._own(was, after, [(users, after)])\n"
        "print(round(time.monotonic() - at, 2))\n"
        "print(said == o.WHY_SLOW)\n",
        encoding="utf-8",
    )
    assert len(probe.read_text(encoding="utf-8")) < 16_000
    here = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1])}
    done = subprocess.run(
        [sys.executable, str(probe)], capture_output=True, text=True, timeout=scaled(120), env=here
    )
    assert done.returncode == 0, done.stderr
    took, slow = done.stdout.split()
    assert slow == "True" and float(took) < scaled(3), done.stdout


def test_a_file_written_more_times_than_it_follows_is_refused(repo, monkeypatch):  # noqa: F811
    committed(repo, HEAD)
    users(repo, TODO + HEAD)
    rows, text = [], TODO + HEAD
    for n in range(own_stage.MOST_WRITES + 1):
        rows.append(wrote(repo, text, text + f"// {n}\n"))
        text += f"// {n}\n"
    said = staged_own(repo, monkeypatch, {"lib.js": rows})
    assert said == own_stage.not_staged("lib.js", own_stage.WHY_WRITES), said
    assert index(repo) == HEAD.encode()


# --- its own commits, one after the other, while the user's lines stay uncommitted in the file ----

MUL = "def mul(a, b):\n    return a * b\n"
DIV = "\n\ndef div(a, b):\n    if b == 0:\n        raise ValueError(1)\n    return a / b\n"
RENAMED = "\n\ndef div(top, bottom):\n    if bottom == 0:\n        raise ValueError(1)\n    return top / bottom\n"
NOTE = "\n\n# my own unfinished note\n"


class Chat:
    """A file the user's note stands in uncommitted all the while: the chat's writes of it (`to`),
    each stage of its own (`stage`), the commits between them. `dated`: its record says when each
    was made, as KOLONİ's does (`own_texts`) - without, only the lines tell what is committed."""

    def __init__(self, repo, monkeypatch, start=MUL, eol="\n", dated=True):
        self.repo, self.monkeypatch, self.eol, self.dated = repo, monkeypatch, eol, dated
        self.rows: list[tuple] = []
        committed(repo, start, autocrlf="false" if eol == "\n" else "true")
        users(repo, self._text(start + NOTE))

    def _text(self, text: str) -> str:
        return text.replace("\n", self.eol)

    def to(self, text: str) -> None:
        before = (self.repo / "lib.js").read_bytes().decode()
        row = wrote(self.repo, before, self._text(text))
        self.rows.append((*row, datetime.now(UTC)) if self.dated else row)

    def stage(self) -> str:
        return staged_own(self.repo, self.monkeypatch, {"lib.js": self.rows})

    def commit(self, *more: str) -> None:
        run(self.repo, "commit", "-qm", "own", *more)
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


@pytest.fixture(params=[True, False], ids=["dated", "undated"])
def noted(request, repo, monkeypatch):  # noqa: F811
    return lambda **more: Chat(repo, monkeypatch, dated=request.param, **more)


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
    assert run(one.repo, "show", "HEAD:lib.js") == (MUL + DIV).strip()
    one.own(MUL + RENAMED)


def test_commits_of_others_making_amended_and_taken_back_are_read_as_they_are(noted):
    one = noted()
    one.to(MUL + DIV + NOTE)
    one.own(MUL + DIV)
    one.to(MUL + RENAMED + NOTE)
    one.stage()
    one.commit("--amend")  # (both writes in one commit)
    one.nothing(own_stage.WHY_NONE)
    run(one.repo, "reset", "-q", "HEAD~1")  # (none of them is in HEAD now)
    one.own(MUL + RENAMED)
    # the user commits a function of their own there with a command, the note left out
    theirs = "import os\n\n\ndef mine():\n    return os.sep\n\n\n"
    users(one.repo, theirs + MUL + RENAMED)
    run(one.repo, "commit", "-qam", "user")
    users(one.repo, theirs + MUL + RENAMED + NOTE)
    one.to(theirs + MUL + RENAMED + "\n\nX = 1\n" + NOTE)
    one.own(theirs + MUL + RENAMED + "\n\nX = 1\n")
    # another branch, where the file is the same, and one where only the user's commit is new
    run(one.repo, "checkout", "-q", "-b", "other")
    one.to(theirs + MUL + RENAMED + "\n\nX = 2\n" + NOTE)
    one.own(theirs + MUL + RENAMED + "\n\nX = 2\n")


def test_a_line_of_its_the_user_changed_and_committed_stays_as_they_have_it(noted):
    one = noted()
    one.to(MUL + DIV + NOTE)
    one.own(MUL + DIV)
    tuned = DIV.replace("ValueError(1)", "ValueError('zero')")
    users(one.repo, MUL + tuned)
    run(one.repo, "commit", "-qam", "user")
    users(one.repo, MUL + tuned + NOTE)
    one.to("X = 1\n" + MUL + tuned + NOTE)
    one.own("X = 1\n" + MUL + tuned)


def test_a_part_of_a_write_committed_is_refused_not_put_in_again(noted):
    one = noted()
    one.to("import os\n" + MUL + DIV + NOTE)
    users(one.repo, "import os\n" + MUL)  # (`git add -p`: one of its two parts)
    run(one.repo, "commit", "-qam", "a part")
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
    run(repo, "rm", "-q", "--cached", "lib.js")
    run(repo, "commit", "-qm", "gone")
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
    one.to(MUL + DIV + NOTE)
    one.rows[0] = (*one.rows[0][:5], "cli", *one.rows[0][6:])
    one.nothing(own_stage.WHY_WATCHED)
    users(one.repo, MUL + DIV)
    run(one.repo, "commit", "-qam", "by hand")
    users(one.repo, MUL + DIV + NOTE)
    one.to(MUL + RENAMED + NOTE)
    one.rows[1:] = [(*one.rows[1][:5], "koloni", *one.rows[1][6:])]
    said = one.stage()
    assert index(one.repo).decode() == MUL + RENAMED, said


def test_a_second_stage_beside_the_users_block_holds_exactly_its_own_or_nothing():
    # A property over the chains of `_a_chain` with two writes, the first staged and committed:
    # the second stage gives git's copy with both writes, each once, or nothing - by the file's
    # earlier text in git as by its lines alone (there it refuses more: lines that repeat).
    # Here 1,143 of 1,143 staged by the earlier text, 1,016 by the lines alone (127 refused).
    rnd, staged, refused = random.Random(0), {True: 0, False: 0}, {True: 0, False: 0}
    for _ in range(4000):
        case = _a_chain(rnd)
        if case is None or len(case[1]) != 2 or case[4]:
            continue
        base, writes, there, want, _again = case
        first = own_stage._own(base, writes[1][0], writes[:1])
        whole = own_stage._own(base, there, writes)
        if isinstance(first, str) or first == base or whole != want:
            continue
        rows = [("modify", "", "", "", "", "koloni")] * 2
        for held in ([base, first], []):
            with pytest.MonkeyPatch.context() as patched:
                patched.setattr(own_stage, "_refused", lambda _rows: None)
                got = own_stage._own_left(rows, first, there, writes, (1, held), near := [])
            if isinstance(got, str):
                refused[bool(held)] += 1
                continue
            staged[bool(held)] += 1
            same = got == want or near and own_stage._full(got) == own_stage._full(want)
            assert same, (base, first, writes, there, want, got, held)
    assert staged[True] > 500 and refused[True] < staged[True] / 50, (staged, refused)
    assert staged[False] > 500, (staged, refused)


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
    want = "one\ntwo\nthree\nfour\nfive\nsix\nseven\n{}\neight"
    assert run(repo, "show", "HEAD~1:lib.js") == want.format("div(a, b)")
    assert run(repo, "show", "HEAD:lib.js") == want.format("div(top, bottom)")
    assert "// TODO(me): not finished" in (repo / "lib.js").read_text()
    assert koloni(client, cid) == []
