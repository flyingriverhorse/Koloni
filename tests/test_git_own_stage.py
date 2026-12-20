"""G114: the git tool's stage with `own` stages only the chat Orchestrator's own changes of a file
(`own_stage`): the index's content with its own writes since replayed on it, the file in the folder
untouched - or nothing of that file, with why. Real git in a temp repository; the writes as
`FileChange` keeps them (their texts and digests). (`core.autocrlf` is read on every platform.)"""

import random
import subprocess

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
    assert said == (
        "Staged your own changes in lib.js (1 changed part) as KOLONİ's record has them; the rest "
        f"stays uncommitted in the file: lines {'6-9' if users_first else '1-4'} (git diff -- "
        "lib.js shows it). Look at git diff --cached -- lib.js before you commit."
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
    assert own_stage._since(repo, "lib.js", [gone, again]) == own_stage.WHY_WATCHED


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
    assert said.endswith(own_stage.OTHER_WAY)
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
    # read are `_readings`' shortcut: `test_a_reading_of_its_change_not_read_slips`.) Where it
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
            for way in own_stage._readings(before, after, True)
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
    assert "own true" in IN_THE_WAY_MIXED and "git apply --cached" in IN_THE_WAY_MIXED


@pytest.mark.xfail(
    strict=True, reason="_readings' shortcut: not every reading of its change is read"
)
@pytest.mark.parametrize(
    ("base", "before", "after"),
    [  # (the smallest the property found, in 280,000 generated cases: which lines its deletion or
        # insertion took is no fact, and a reading not read puts it elsewhere in git's copy)
        ("a a { b { }", "u { b } { } { {", "u { b } { {"),
        ("} { b b { b b b b", "} u a { { b b b b b b", "} u a { { b b X b b"),
    ],
)
def test_a_reading_of_its_change_not_read_slips(base, before, after):
    def lines_of(words: str) -> list[str]:
        return [one + "\n" for one in words.split()]

    was, now = lines_of(before), lines_of(after)
    assert isinstance(own_stage._own(lines_of(base), now, [(was, now)]), str)
