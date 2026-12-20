"""G114: the git tool's stage with `own` stages only the chat Orchestrator's own changes of a file
(`own_stage`): the index's content with its own writes since replayed on it, the file in the folder
untouched - or nothing of that file, with why. Real git in a temp repository; the writes as
`FileChange` keeps them (their texts and digests). (`core.autocrlf` is read on every platform.)"""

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


def wrote(repo, before: str | None, after: str, name="lib.js"):  # noqa: F811
    """The Orchestrator's write as KOLONİ keeps it (`own_texts`' row), done on disk."""
    (repo / name).write_bytes(after.encode())
    kind = "create" if before is None else "modify"
    return (kind, sha256_text(before), sha256_text(after), before, after)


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
    return own_stage.staged(None, "c", repo, take, [], repo.parent / "no-hooks")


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
    assert said.startswith("Staged your own changes in lib.js (1 changed part); the rest stays")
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
    assert said == own_stage.NOT_STAGED.format(path="lib.js", why=why), said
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


def test_line_ends_git_keeps_as_they_are_and_that_differ_are_refused(repo, monkeypatch):  # noqa: F811
    committed(repo, HEAD)  # (LF in git, no autocrlf: CRLF on disk is a change of every line)
    crlf = HEAD.replace("\n", "\r\n")
    rows = [wrote(repo, crlf, crlf + OWN.replace("\n", "\r\n"))]
    said = staged_own(repo, monkeypatch, {"lib.js": rows})
    assert said == own_stage.NOT_STAGED.format(path="lib.js", why=own_stage.WHY_ENDS), said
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


def test_a_file_staged_already_and_a_write_kept_as_digests_only_are_refused(repo, monkeypatch):  # noqa: F811
    committed(repo, HEAD)
    rows = [wrote(repo, HEAD, HEAD + OWN)]
    users(repo, TODO + HEAD + OWN)
    run(repo, "add", "lib.js")
    users(repo, TODO + HEAD + OWN + "// more\n")
    said = staged_own(repo, monkeypatch, {"lib.js": rows})
    assert said == own_stage.NOT_STAGED.format(path="lib.js", why=own_stage.WHY_STAGED), said
    run(repo, "reset", "-q")
    kind, before, after, _text, _after = rows[0]
    said = staged_own(repo, monkeypatch, {"lib.js": [(kind, before, after, None, "")]})
    assert said == own_stage.NOT_STAGED.format(path="lib.js", why=own_stage.WHY_DIGESTS), said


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


# --- through the git tool, in a chat ------------------------------------------------------------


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
