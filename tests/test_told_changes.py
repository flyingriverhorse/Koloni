"""What a native CLI says it wrote in a file is its own to the last line where it alone makes the
file what a look finds (`told_changes`): the git tool's stage with `own` takes it. Any other change
stays one only seen while the CLI worked - the user's save can be in it - and the tool's answer
leaves a way that works, also where the CLI's sandbox keeps `.git` closed (seen live, 22 Dec 2026)."""

import difflib
from io import StringIO

import pytest
from sqlalchemy import select

from app.agent import own_stage
from app.db.models import FileChange
from app.llm.told_changes import TOLD, after, is_told
from app.workspace import sha256_text
from tests import test_claude_native, test_copilot_agent, test_native_agent
from tests.conftest import scaled
from tests.test_claude_native import claude_app  # noqa: F401  (a fixture)
from tests.test_copilot_agent import copilot_native  # noqa: F401  (a fixture)
from tests.test_dal_takim import repo  # noqa: F401  (a fixture)
from tests.test_git_view import run
from tests.test_native_agent import native_app  # noqa: F401  (a fixture)
from tests.test_take_in_scenarios import needs_git
from tests.turn_helpers import until

HEAD = "def first(text):\n    return text.split()[0]\n\n\ndef count(text):\n    return len(text)\n"
ONE = HEAD.replace("len(text)", "len(text.split())")
TWO = ONE + "\n\ndef last(text):\n    return text.split()[-1]\n"
USERS = "# TODO(me): not finished\n"
WATCHED = own_stage.WHY_WATCHED
PATHS = {"paths": ["words.py"]}
OWN = {"koloni": "git", "args": {"action": "stage", **PATHS, "own": True}}
WHOLE = {"koloni": "git", "args": {"action": "stage", **PATHS}}
COMMIT = {"koloni": "git", "args": {"action": "commit", "message": "Words"}}


def diff_of(before: str, now: str) -> str:
    """A file's change as a unified diff with no header, as Codex is taken to say it."""
    sides = [list(StringIO(one)) for one in (before, now)]
    lines = list(difflib.unified_diff(*sides, n=1))[2:]
    return "".join(
        one if one.endswith("\n") else one + "\n\\ No newline at end of file\n" for one in lines
    )


def codex(before: str, now: str, **more) -> dict:
    return {"write": "words.py", "content": now, "diff": diff_of(before, now), **more}


def claude(before: str, now: str) -> dict:
    """Claude Code's Edit of the one part that differs (its Write, of a file that is not there)."""
    named = {"file_path": "PROJECT/words.py"}
    if not before:
        return {"tool": "Write", "input": {**named, "content": now}, "write": ["words.py", now]}
    start = next((n for n, (a, b) in enumerate(zip(before, now, strict=False)) if a != b), None)
    old, new = (one[start or 0 :] for one in (before, now))
    given = {**named, "old_string": old, "new_string": new}
    return {"tool": "Edit", "input": given, "write": ["words.py", now]}


@pytest.fixture
def answer(request, repo, wait_run, tmp_path):  # noqa: F811
    """`answer(cli, edits, *steps)`: a turn of that native CLI at Full auto in which it makes its
    edits and, once KOLONİ has put them on record, calls the git tool. What each call answered, and
    how each change of words.py is on record."""

    def answer(cli: str, edits: list[dict], *steps: dict):
        kit, name = {
            "codex": (test_native_agent, "native_app"),
            "claude": (test_claude_native, "claude_app"),
            "copilot": (test_copilot_agent, "copilot_native"),
        }[cli]
        gate = tmp_path / "gate"
        script = [*edits, {"say": "edited"}, {"wait_for": str(gate)}, *steps, {"say": "done"}]
        client, provider, *_ = request.getfixturevalue(name)(script)
        cid, run_id = kit.start(client, repo, provider, "full_auto")

        def said():
            snap = client.get(f"/api/conversations/{cid}").json()
            return [one for one in snap["messages"] if one["content"] == "edited"]

        until(said, "its edits on record", scaled(20))
        gate.touch()
        snap = wait_run(client, cid, run_id, scaled(30))
        assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
        assert {one["origin"] for one in snap["file_changes"]} == {"cli"}  # (the page's word)
        with client.app.state.session_factory() as session:
            rows = select(FileChange.origin).where(FileChange.path == "words.py")
            origins = list(session.scalars(rows.order_by(FileChange.created_at)))
        return [one["result"] for one in snap["tool_calls"] if one["name"] == "git"], origins

    return answer


def held(repo, content: str, disk: str | None = None):  # noqa: F811
    """words.py as git holds it, and as the user left it in the folder."""
    (repo / "words.py").write_bytes(content.encode())
    run(repo, "add", "words.py")
    run(repo, "commit", "-qm", "words")
    (repo / "words.py").write_bytes((disk or content).encode())


def index(repo) -> str:  # noqa: F811
    return run(repo, "show", ":words.py")


@needs_git
@pytest.mark.parametrize("cli", ["codex", "claude", "copilot"])
def test_an_edit_the_cli_told_koloni_of_is_staged_as_its_own_and_committed(repo, answer, cli):  # noqa: F811
    # The live scene: Codex's one edit of a clean file, `own`, commit - refused as "watched" before.
    held(repo, HEAD)
    edit = {
        "codex": codex(HEAD, ONE),
        "claude": claude(HEAD, ONE),
        "copilot": {"write": "words.py", "content": ONE},
    }[cli]
    (staged, committed), origins = answer(cli, [edit], OWN, COMMIT)
    assert staged == "Staged 1: words.py", staged
    assert committed.startswith("Committed ") and origins == [TOLD]
    assert run(repo, "status", "--porcelain").strip() == ""
    assert run(repo, "show", "HEAD:words.py").strip() == ONE.strip()


@needs_git
@pytest.mark.parametrize("cli", ["codex", "claude"])
def test_a_new_file_and_two_edits_in_a_row_are_its_own(repo, answer, cli):  # noqa: F811
    edits = [claude("", HEAD), claude(HEAD, ONE), claude(ONE, TWO)]
    if cli == "codex":
        edits = [
            {"write": "words.py", "content": HEAD},
            # (the second is there before KOLONİ looks at the first: never ONE alone on the disk)
            {**codex(HEAD, ONE), "content": TWO},
            codex(ONE, TWO),
        ]
    (staged, _), origins = answer(cli, edits, OWN, COMMIT)
    assert staged == "Staged 1: words.py" and set(origins) == {TOLD}, (staged, origins)
    assert run(repo, "status", "--porcelain").strip() == ""


@needs_git
def test_the_users_unfinished_lines_in_the_file_are_left_out(repo, answer):  # noqa: F811
    held(repo, HEAD, USERS + HEAD)
    edit = codex(USERS + HEAD, USERS + ONE)
    (staged, committed), origins = answer("codex", [edit], OWN, COMMIT)
    assert staged.startswith("Staged your own changes in words.py (1 changed part)"), staged
    assert committed.startswith("Committed ") and origins == [TOLD]
    assert "TODO(me)" not in run(repo, "show", "HEAD:words.py")
    assert (repo / "words.py").read_text() == USERS + ONE


@needs_git
@pytest.mark.parametrize("when", ["before", "after"])
def test_the_users_save_seen_with_its_edit_is_never_its_own(repo, answer, when):  # noqa: F811
    # (before: right before it wrote, the diff then of the text that held the user's line)
    held(repo, HEAD)
    if when == "before":
        edit = codex(USERS + HEAD, USERS + ONE, saved=USERS + HEAD)
    else:
        edit = codex(HEAD, ONE, then=USERS + ONE)
    (staged,), origins = answer("codex", [edit], OWN)
    assert staged == own_stage.not_staged("words.py", WATCHED, git_closed=True), staged
    assert origins == ["cli"] and index(repo).strip() == HEAD.strip()


@needs_git
def test_a_save_of_the_users_an_earlier_look_saw_is_not_its_own_by_the_same_words(repo, answer):  # noqa: F811
    # (review: the CLI's words for `b()` fit `a()` as the user's save left it too: that row was
    # marked as the CLI's own, and the user's line staged)
    both = "def a():\n    return 1\n\n\ndef b():\n    return 1\n"
    users = both.replace("return 1", "return 2", 1)
    now = both.replace("return 1", "return 2")
    held(repo, both)
    save = {"tool": "Bash", "input": {"command": "ls"}, "write": ["words.py", users]}
    given = {"old_string": "return 1", "new_string": "return 2"}
    given["file_path"] = "PROJECT/words.py"
    edit = {"tool": "Edit", "input": given, "write": ["words.py", now]}
    (staged,), origins = answer("claude", [save, edit], OWN)
    assert WATCHED in staged and origins == ["cli", TOLD], (staged, origins)
    assert index(repo).strip() == both.strip()


@needs_git
def test_only_the_newest_change_is_held_against_the_clis_words(repo, answer):  # noqa: F811
    # (its words stand in one place each time, and fit the user's save too)
    texts = [f"def a():\n    return {n}\n" for n in (1, 10, 100)]
    held(repo, texts[0])
    save = {"tool": "Bash", "input": {"command": "ls"}, "write": ["words.py", texts[1]]}
    given = {"old_string": "return 1", "new_string": "return 10"}
    given["file_path"] = "PROJECT/words.py"
    edit = {"tool": "Edit", "input": given, "write": ["words.py", texts[2]]}
    (staged,), origins = answer("claude", [save, edit], OWN)
    assert WATCHED in staged and origins == ["cli", TOLD], (staged, origins)
    assert index(repo).strip() == texts[0].strip()


@needs_git
def test_a_file_staged_already_is_said_so_by_the_tool(repo, answer):  # noqa: F811
    # (seen live, 22 Dec 2026: "not a file the repository lists there")
    held(repo, HEAD)
    (staged, again), _ = answer("codex", [codex(HEAD, ONE)], WHOLE, OWN)
    assert staged == "Staged 1: words.py", staged
    assert "staged already, with nothing more of it to stage: words.py" in again, again


@needs_git
@pytest.mark.parametrize("own", [False, True])
def test_beside_a_file_staged_already_the_other_is_staged(repo, answer, own):  # noqa: F811
    held(repo, HEAD)
    both = {"action": "stage", "paths": ["words.py", "new.py"], "own": own}
    edits = [codex(HEAD, ONE), {"write": "new.py", "content": "n = 1\n"}]
    (_, again), _ = answer("codex", edits, WHOLE, {"koloni": "git", "args": both})
    assert again.startswith("Staged 1: new.py"), again
    assert "Staged already, with nothing more of it to stage: words.py" in again, again
    assert run(repo, "diff", "--cached", "--name-only").split() == ["new.py", "words.py"]


@needs_git
def test_a_file_written_whole_over_a_save_no_look_saw_is_not_its_own(repo, answer):  # noqa: F811
    # (Claude Code read the user's line and wrote it back: its Write's text alone fits the file)
    held(repo, HEAD)
    whole = USERS + ONE
    edit = {
        "tool": "Write",
        "input": {"file_path": "PROJECT/words.py", "content": whole},
        "write": ["words.py", whole],
    }
    save = {"tool": "Read", "input": {"file_path": "PROJECT/words.py"}}
    save["write"] = ["words.py", USERS + HEAD]  # (the user's save, while it reads)
    (staged,), origins = answer("claude", [save, edit], OWN)
    assert WATCHED in staged and "git apply --cached" in staged, staged
    assert origins == ["cli"] and index(repo).strip() == HEAD.strip()


@needs_git
def test_a_write_that_never_asked_takes_no_other_writes_word(repo, answer):  # noqa: F811
    # (its first Write was let by KOLONİ's hook and refused by its own check; the second runs past
    # the hook, over a save of the user's that no look saw)
    held(repo, HEAD)
    whole = {"tool": "Write", "input": {"file_path": "PROJECT/words.py", "content": USERS + ONE}}
    refused = {**whole, "refused": "not this one"}
    past = {**whole, "unhooked": True, "write": ["words.py", USERS + ONE]}
    (staged,), origins = answer("claude", [refused, past], OWN)
    assert WATCHED in staged and origins == ["cli"], (staged, origins)


@needs_git
def test_a_file_its_command_changed_is_staged_the_way_the_answer_says(repo, answer):  # noqa: F811
    held(repo, HEAD)
    # (it writes a second into its run: KOLONİ notes a start late under load, past `waiting.CLOCKS`)
    by_command = {"run": "python fix.py", "hold": 1, "touches": {"words.py": ONE}}
    (refused, staged, committed), origins = answer("codex", [by_command], OWN, WHOLE, COMMIT)
    assert WATCHED in refused and "stage the file without own" in refused, refused
    assert "git apply" not in refused and "keeps `.git` closed" in refused, refused
    # (staged, and not called the user's: its command wrote it last, K442)
    assert staged == "Staged 1: words.py"
    assert committed.startswith("Committed "), committed
    assert origins == ["cli"] and run(repo, "status", "--porcelain").strip() == ""


@needs_git
@pytest.mark.parametrize("cli", ["codex", "claude"])
def test_crlf(repo, answer, cli):  # noqa: F811
    before, now = (one.replace("\n", "\r\n") for one in (HEAD, ONE))
    held(repo, before)
    if cli == "codex":
        edit = codex(before, now)
    else:  # (it names plain line ends, and keeps the file's: the stand-in's own writes are LF)
        given = {"old_string": "count(text):\n    return len(text)\n"}
        given["new_string"] = given["old_string"].replace("len(text)", "len(text.split())")
        given["file_path"] = "PROJECT/words.py"
        edit = {"tool": "Edit", "input": given, "write": ["words.py", now]}
    (staged, _), origins = answer(cli, [edit], OWN, COMMIT)
    assert staged == "Staged 1: words.py" and origins == [TOLD], staged
    assert run(repo, "status", "--porcelain").strip() == ""


# --- the text alone ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("before", "now"),
    [
        ("a\nb\nc\n", "a\nB\nc\n"),
        ("a\nb", "a\nb\nc\n"),  # (no line end at its last line, before and after)
        ("a\nb\n", "a\nc"),
        ("", "x\n"),
        ("x\n" * 9, "x\n" * 5 + "y\n" + "x\n" * 4),  # (where it went, its line numbers say)
        ("a\r\nb\r\n", "a\r\nc\r\n"),
        ("a\n" + "k\n" * 9 + "z\n", "A\n" + "k\n" * 9 + "Z\n"),
    ],
)
def test_a_diff_makes_the_text_it_was_made_of(before, now):
    assert after(before, {"kind": "update", "said": diff_of(before, now)}) == now


def test_a_patch_with_no_line_numbers_and_what_fits_nothing():
    patch = "@@\n a\n-b\n+B\n\n@@ def f():\n-c\n+C\n"
    assert after("a\nb\n\nc\n", {"kind": "update", "said": patch}) == "a\nB\n\nC\n"
    assert after("a\r\nb\r\n\r\nc\r\n", {"kind": "update", "said": patch}) == (
        "a\r\nB\r\n\r\nC\r\n"
    )
    for said in (patch, "@@ -7 +7 @@\n-b\n+B\n", "Moved to: x", None, {"edits": []}, 3):
        assert after("a\nc\n", {"kind": "update", "said": said}) is None, said


def test_words_that_fit_in_more_than_one_place_tell_nothing():
    given = {"old_string": "a\n", "new_string": "b\n"}
    assert after("a\nx\na\n", {"kind": "update", "said": given}) is None
    every = {**given, "replace_all": True}
    assert after("a\nx\na\n", {"kind": "update", "said": every}) == "b\nx\nb\n"
    assert after("a\nx\na\n", {"kind": "update", "said": "@@\n-a\n+b\n"}) is None
    assert after("a\nx\na\n", {"kind": "update", "said": "@@ -3 +3 @@\n-a\n+b\n"}) == "a\nx\nb\n"


def test_two_edits_one_look_saw_as_one_are_both_its_own():
    first, second = (
        {"kind": "update", "said": {"old_string": old, "new_string": new}}
        for old, new in (("a", "A"), ("b", "B"))
    )
    assert not is_told("a\nb\n", "A\nB\n", [first])  # (the first's end: both on disk already)
    assert is_told("a\nb\n", "A\nB\n", [first, second])
    assert not is_told("a\nb\n", "A\nB\nu\n", [first, second])


def test_a_new_file_written_with_windows_line_ends_is_its_own():
    # (live, 25 Dec 2026: Copilot's apply_patch on Windows, every file it added)
    made = {"kind": "add", "said": "a\nb\n"}
    then = {"kind": "update", "said": "@@\n a\n-b\n+B\n"}
    assert is_told(None, "a\r\nb\r\n", [made]) and is_told(None, "a\r\nB\r\n", [made, then])
    assert not is_told(None, "a\r\nb\r\nu\r\n", [made])  # (the user's line in it)
    assert not is_told("a\n", "a\r\nb\r\n", [made])


def test_a_whole_text_is_its_own_only_over_the_text_it_was_put_over():
    given = {"content": "u\nnew\n"}
    over = {"kind": "update", "said": given, "on": sha256_text("old\n")}
    assert is_told("old\n", "u\nnew\n", [over])
    assert not is_told("older\n", "u\nnew\n", [over])
    assert not is_told("old\n", "u\nnew\n", [{"kind": "update", "said": given}])  # (never asked)
    assert is_told(None, "u\nnew\n", [{"kind": "add", "said": "u\nnew\n"}])
    assert is_told(None, "", [{"kind": "add", "said": ""}])  # (an empty new file)
    assert not is_told("u\n", "u\nnew\n", [{"kind": "add", "said": "u\nnew\n"}])
