"""A folder or file nobody here can open - a CLI's sandbox leaves such (live, 22 Dec 2026: pytest's
temp folder in Codex's sandbox, "[WinError 5] Access is denied") - holds back nothing else, where git
does not track it; and take_in says ALREADY IN only of an agent whose newest work is in."""

import getpass
import os
import subprocess
import sys

import pytest

from app import git as app_git
from app.agent import take_in_texts, waiting
from app.agent.take_in_texts import ALREADY_DISCARDED, ALREADY_IN, NOT_OPENED, WENT_BEFORE
from app.agent.words import SECRET_IN_COPY, SECRET_NOT_SHOWN
from app.workspace import Workspace, copies, secret_files
from tests.conftest import Gate
from tests.test_chat_flow import text
from tests.test_dal_takim import PR, github, kept, pr_run, pushed_main, repo, run  # noqa: F401
from tests.test_hidden_secret_scenarios import asked, give, waits
from tests.test_spawn import call, step
from tests.test_take_in_branch import line, snap_of
from tests.test_take_in_scenarios import edit, git, needs_git, ready, start
from tests.test_take_in_tool import SPAWN, model_of, result_of, started, take

pytestmark = [
    needs_git,
    pytest.mark.skipif(
        sys.platform != "win32" and os.geteuid() == 0, reason="root opens everything"
    ),
]
TWO, THREE = edit("two", "TWO-agent"), edit("three", "THREE-agent", id="e2")
FOUR = edit("four", "FOUR-agent", id="e3")
STAYS = take_in_texts.WORKTREE_STAYS.split("{")[0]


@pytest.fixture
def shut():
    """`shut(path)`: nobody can open it, until the test is over (or `shut.open()`)."""
    closed = []

    def close(path):
        if sys.platform == "win32":
            # (Reading alone: with all of it denied not even its owner could give it back.)
            deny = f"{getpass.getuser()}:{'(OI)(CI)' if path.is_dir() else ''}(RD)"
            subprocess.run(["icacls", str(path), "/deny", deny], check=True, capture_output=True)
        else:
            path.chmod(0)
        closed.append(path)
        try:
            os.listdir(path) if path.is_dir() else path.read_bytes()
        except PermissionError:
            return
        if sys.platform == "win32":  # (GitHub's runner: an admin with the backup privilege on)
            pytest.skip("this account opens what it is denied")
        pytest.fail(f"{path} still opens")

    def back():
        while closed:
            path = closed.pop()
            if not os.path.lexists(path):
                continue
            if sys.platform == "win32":
                undo = ["icacls", str(path), "/remove:d", getpass.getuser()]
                subprocess.run(undo, check=True, capture_output=True)
            else:
                path.chmod(0o700)

    close.open = back
    yield close
    back()


def left(tree, name=".pytest-tmp"):
    """A folder a command left in `tree`, with a file in it."""
    (tree / name / "case").mkdir(parents=True)
    (tree / name / "case" / "made.txt").write_text("x\n")
    return tree / name


def trees(project_dir):
    return sorted((project_dir / ".koloni" / "worktrees").glob("*/*/tree"), key=os.path.getmtime)


def ends(make_client, project_dir, wait_run, does, lead, coder=(), first=None, **more):
    """A chat whose Coder changes line two (or does `first`), has `does(its worktree)` done to it
    and ends; then the Lead's `lead`."""
    held = Gate()
    client, _pid, cid, run_id = start(
        make_client,
        project_dir,
        [first or step(TWO), held.step(text("done")), *coder],
        lead=[SPAWN, *lead],
        repo=True,
        **more,
    )
    started(held)
    does(trees(project_dir)[-1])
    held.release()
    return client, cid, run_id


def test_a_folder_nobody_can_open_holds_nothing_back(make_client, project_dir, wait_run, shut):
    client, cid, run_id = ends(
        make_client,
        project_dir,
        wait_run,
        lambda tree: shut(left(tree)),
        [take(), text("in")],
    )
    snap = wait_run(client, cid, run_id, timeout=60)
    model = model_of(client)
    assert NOT_OPENED.format(files=".pytest-tmp") in result_of(model, "s"), result_of(model, "s")
    said = result_of(model, "t")
    assert said.startswith("MERGED ") and STAYS in said, said
    assert line(project_dir) == "TWO-agent" and [m["status"] for m in snap["merges"]] == ["applied"]
    (note,) = snap["merges"][0]["commit"]["notes"]
    assert note.startswith(STAYS) and git(project_dir, "status", "--porcelain") == ""
    client, _model = make_client({})  # (KOLONİ started again: what is left there is no work)
    assert [m["status"] for m in snap_of(client, cid)["merges"]] == ["applied"]


def made(shut):
    """A new file in the worktree, held by another program as its agent ends."""

    def does(tree):
        (tree / "made.txt").write_text("x\n")
        shut(tree / "made.txt")

    return does


# A Coder whose only work is what a program leaves in its worktree.
LOOKS = step(call("run_command", {"command": "git status"}, "c"))


def test_a_new_file_still_shut_does_not_hold_back_the_others(
    make_client, project_dir, wait_run, shut
):
    does = made(shut)
    client, cid, run_id = ends(make_client, project_dir, wait_run, does, [take(), text("in")])
    snap = wait_run(client, cid, run_id, timeout=60)
    model = model_of(client)
    assert NOT_OPENED.format(files="made.txt") in result_of(model, "s"), result_of(model, "s")
    said, stays = result_of(model, "t"), "it holds what the merge did not take (made.txt)"
    assert said.startswith("MERGED ") and stays in said, said
    # (its last words: a cheap model left the file out of its own answer)
    assert said.endswith(take_in_texts.TELL_SHUT.format(files="made.txt")), said
    assert line(project_dir) == "TWO-agent" and not (project_dir / "made.txt").exists()
    assert [(one["path"], one["state"]) for one in snap["merges"][0]["files"]] == [
        ("lines.txt", "applied"),
        ("made.txt", "refused"),
    ]
    assert stays in snap["merges"][0]["commit"]["notes"][0]
    # (nothing looks at it again once its card is merged)
    note = take_in_texts.NOT_MERGED + take_in_texts.IN_WORKTREE
    assert snap["merges"][0]["files"][1]["note"] == note
    assert (trees(project_dir)[-1] / "made.txt").exists()


@pytest.mark.parametrize("first", [step(TWO), LOOKS], ids=["beside other work", "alone"])
def test_a_file_shut_for_a_moment_is_taken_in_after_it(
    make_client, project_dir, wait_run, shut, first
):
    held = Gate()
    lead = [held.step(take()), text("in")]
    client, cid, run_id = ends(make_client, project_dir, wait_run, made(shut), lead, first=first)
    started(held)
    (card,) = snap_of(client, cid)["merges"]
    (one,) = [file for file in card["files"] if file["path"] == "made.txt"]
    assert (one["state"], one["note"]) == ("refused", copies.SHUT) and card["status"] == "kept"
    shut.open()
    held.release()
    snap = wait_run(client, cid, run_id, timeout=60)
    said = result_of(model_of(client), "t")
    assert said.startswith("MERGED ") and "worktree" not in said, said
    assert (project_dir / "made.txt").read_text() == "x\n"
    assert {file["state"] for file in snap["merges"][0]["files"]} == {"applied"}
    assert not trees(project_dir)


def test_the_only_file_shut_waits_on_its_card_until_it_opens(
    make_client, project_dir, wait_run, shut
):
    """(Review: the card was closed, naming no file, as take_in said the file waits on it.)"""
    client, cid, run_id = ends(
        make_client, project_dir, wait_run, made(shut), [take(), text("later")], first=LOOKS
    )
    (card,) = wait_run(client, cid, run_id, timeout=60)["merges"]
    said = result_of(model_of(client), "t")
    assert said.startswith("WAITS: ") and "made.txt could not be opened" in said, said
    assert card["status"] == "kept" and [one["path"] for one in card["files"]] == ["made.txt"]
    answer = client.post(f"/api/merges/{card['id']}/approve")
    assert answer.status_code == 409 and "made.txt could not be opened" in answer.text
    shut.open()
    # (a click takes in only what its card showed)
    answer = client.post(f"/api/merges/{card['id']}/approve")
    assert answer.status_code == 409 and take_in_texts.CARD_CHANGED in answer.text, answer.text
    (card,) = snap_of(client, cid)["merges"]
    assert [one["state"] for one in card["files"]] == ["ready"], card
    assert client.post(f"/api/merges/{card['id']}/approve").status_code == 200
    assert (project_dir / "made.txt").read_text() == "x\n"


def test_take_in_is_told_which_files_the_card_had_not_named(
    make_client, project_dir, wait_run, shut
):
    held = Gate()
    lead = [held.step(take()), text("look")]
    client, cid, run_id = ends(make_client, project_dir, wait_run, made(shut), lead)
    started(held)
    (trees(project_dir)[-1] / "users.txt").write_text("mine\n")
    shut.open()
    held.release()
    (card,) = wait_run(client, cid, run_id, timeout=60)["merges"]
    said = result_of(model_of(client), "t")
    assert said.startswith("WAITS: " + take_in_texts.CARD_GREW.format(files="users.txt")), said
    assert card["status"] == "kept" and not (project_dir / "users.txt").exists()


def test_a_branch_pushed_already_gets_no_new_commit(
    make_client,
    wait_run,
    repo,  # noqa: F811
    github,  # noqa: F811
    tmp_path,
    monkeypatch,
    shut,
):
    """(Review: its push done and `gh pr create` failed, the file opened: every click after it said
    that origin already has such a branch.)"""
    bare, _log = github
    once = tmp_path / "fail-once"
    once.write_text("x")
    monkeypatch.setenv("FAKE_GH_FAIL_ONCE", str(once))

    def meanwhile():
        pushed_main(repo)
        made(shut)(trees(repo)[-1])

    client, cid, run_id = pr_run(make_client, repo, meanwhile)
    card = kept(client, cid, wait_run, run_id)
    first = client.post(f"/api/merges/{card['id']}/approve", json=PR)
    assert first.status_code == 409 and "gh pr create failed" in first.text, first.text
    pushed = run(bare, "rev-parse", "refs/heads/koloni/fix")
    shut.open()
    went = client.post(f"/api/merges/{card['id']}/approve", json=PR)
    assert went.status_code == 200, went.text
    assert run(bare, "rev-parse", "refs/heads/koloni/fix") == pushed == went.json()["commit"]["sha"]
    assert "(made.txt)" in went.json()["commit"]["notes"][-1]
    assert (trees(repo)[-1] / "made.txt").exists()


def test_where_a_secret_was_given_the_true_reason_is_said(make_client, project_dir, wait_run, shut):
    held = Gate()
    client, _pid, cid, run_id = start(
        make_client,
        project_dir,
        [*waits(), LOOKS, held.step(text("done"))],
        lead=[SPAWN, text("later")],
        repo=True,
    )
    give(client, asked(client, cid)["id"])
    started(held)
    made(shut)(trees(project_dir)[-1])
    held.release()
    (card,) = wait_run(client, cid, run_id, timeout=60)["merges"]
    shut.open()
    answer = client.post(f"/api/merges/{card['id']}/approve")
    assert answer.status_code == 409 and "a secret was given in this chat" in answer.text
    assert "made.txt could not be opened as its agent ended" in answer.text, answer.text
    assert not (project_dir / "made.txt").exists()


def test_a_file_that_holds_a_secret_is_not_named_where_the_worktree_is_kept(project_dir):
    ready(project_dir)
    for name in ("late.txt", "x-secret.txt"):
        (project_dir / name).write_text("x\n")
    files = {"x-secret.txt": {"path": "x-secret.txt", "note": SECRET_IN_COPY}}
    (said,) = waiting.left_out(project_dir, files, "2 files changed")
    assert said.endswith(f"(late.txt; {SECRET_NOT_SHOWN})") and "x-secret" not in said, said


def test_a_file_shut_for_a_moment_is_looked_at_for_a_secret_as_it_opens(
    make_client, project_dir, wait_run, shut, monkeypatch
):
    monkeypatch.setattr(copies.Copy, "every_secret", lambda self: ["x-very-secret-1"])
    held = Gate()

    def does(tree):
        (tree / "made.txt").write_text("x-very-secret-1\n")
        shut(tree / "made.txt")

    lead = [held.step(take()), text("no")]
    client, cid, run_id = ends(make_client, project_dir, wait_run, does, lead)
    started(held)
    shut.open()
    held.release()
    (card,) = wait_run(client, cid, run_id, timeout=60)["merges"]
    said = result_of(model_of(client), "t")
    assert said.startswith("WAITS: its card held back 1 file"), said
    assert card["status"] == "kept" and line(project_dir) == "two"
    assert "x-very-secret-1" not in git(project_dir, "log", "--all", "-p")


def test_sent_on_twice_and_taken_in_each_time_the_newer_work_goes_in_too(
    make_client, project_dir, wait_run, shut
):
    """(Live: the second piece was a kept card of the user's, and take_in said ALREADY IN.)"""
    again, last = Gate(), Gate()
    on = step(call("message_agent", {"to": "Coder", "message": "line three too"}, "m"))
    more = step(call("message_agent", {"to": "Coder", "message": "and line four"}, "m2"))
    client, cid, run_id = ends(
        make_client,
        project_dir,
        wait_run,
        lambda tree: shut(left(tree)),
        [take(), on, take(id="t2"), more, take(id="t3"), take(id="t4"), text("in")],
        [step(THREE), again.step(text("done again")), step(FOUR), last.step(text("and again"))],
    )
    started(again)
    shut(left(trees(project_dir)[-1]))
    again.release()
    started(last)
    shut(left(trees(project_dir)[-1]))
    last.release()
    wait_run(client, cid, run_id, timeout=60)
    model = model_of(client)
    assert ".pytest-tmp" in result_of(model, "m"), result_of(model, "m")
    assert result_of(model, "t2").startswith("MERGED "), result_of(model, "t2")
    assert result_of(model, "t3").startswith("MERGED "), result_of(model, "t3")
    assert [line(project_dir, n) for n in (1, 2, 3)] == ["TWO-agent", "THREE-agent", "FOUR-agent"]
    assert result_of(model, "t4") == ALREADY_IN.format(name="Coder")


def test_nothing_changed_but_such_a_folder_left_says_where_it_stays(
    make_client, project_dir, wait_run, shut
):
    """An agent that only ran the tests: no card, no failure."""
    held = Gate()
    look = step(call("run_command", {"command": "git status"}, "c"))
    client, _pid, cid, run_id = start(
        make_client,
        project_dir,
        [look, held.step(text("they pass"))],
        lead=[SPAWN, text("x")],
        repo=True,
    )
    started(held)
    shut(left(trees(project_dir)[-1]))
    held.release()
    snap = wait_run(client, cid, run_id, timeout=60)
    told = result_of(model_of(client), "s")
    assert NOT_OPENED.format(files=".pytest-tmp") in told and STAYS in told, told
    assert snap["runs"][0]["status"] == "completed" and not snap["merges"]


def test_discarded_it_says_where_the_folder_stays(make_client, project_dir, wait_run, shut):
    drop = step(call("take_in", {"agent": "Coder", "way": "discard"}, "t"))
    client, cid, run_id = ends(
        make_client, project_dir, wait_run, lambda tree: shut(left(tree)), [drop, text("x")]
    )
    wait_run(client, cid, run_id, timeout=60)
    told = result_of(model_of(client), "t")
    assert told.startswith("DISCARDED") and STAYS in told, told
    assert line(project_dir) == "two"


def test_a_merge_with_nothing_shut_says_nothing_of_a_folder(make_client, project_dir, wait_run):
    client, cid, run_id = ends(
        make_client, project_dir, wait_run, lambda tree: None, [take(), text("in")]
    )
    snap = wait_run(client, cid, run_id, timeout=60)
    told = result_of(model_of(client), "t")
    assert told.startswith("MERGED ") and "worktree" not in told, told
    assert not snap["merges"][0]["commit"]["notes"]


def tracked_folder(project_dir):
    (project_dir / "kept").mkdir()
    (project_dir / "kept" / "a.txt").write_text("a\n")


def test_newer_work_that_could_not_be_read_is_never_already_in(
    make_client, project_dir, wait_run, shut
):
    """A folder git has files of cannot be opened: a kept card, as before - and take_in says so."""
    tracked_folder(project_dir)
    again = Gate()
    on = step(call("message_agent", {"to": "Coder", "message": "line three too"}, "m"))
    client, cid, run_id = ends(
        make_client,
        project_dir,
        wait_run,
        lambda tree: None,
        [take(), on, take(id="t2"), text("in")],
        [step(THREE), again.step(text("done again"))],
    )
    started(again)
    shut(trees(project_dir)[-1] / "kept")
    again.release()
    snap = wait_run(client, cid, run_id, timeout=60)
    model = model_of(client)
    said = result_of(model, "t2")
    assert said.startswith("WAITS: Coder's work is kept on a card of the user's"), said
    assert "could not be read" in said and "in " + str(trees(project_dir)[-1]) in said
    assert said.endswith(WENT_BEFORE)
    assert line(project_dir, 2) == "three" and snap["merges"][-1]["status"] == "kept"


def test_work_sent_on_and_discarded_is_not_already_in(make_client, project_dir, wait_run):
    on = step(call("message_agent", {"to": "Coder", "message": "line three too"}, "m"))
    drop = step(call("take_in", {"agent": "Coder", "way": "discard"}, "t2"))
    client, cid, run_id = ends(
        make_client,
        project_dir,
        wait_run,
        lambda tree: None,
        [take(), on, drop, take(id="t3"), text("in")],
        [step(THREE), text("done again")],
    )
    wait_run(client, cid, run_id, timeout=60)
    assert result_of(model_of(client), "t3") == ALREADY_DISCARDED.format(name="Coder")


def test_a_tracked_file_nobody_can_open_still_refuses(make_client, project_dir, wait_run, shut):
    client, cid, run_id = ends(
        make_client,
        project_dir,
        wait_run,
        lambda tree: shut(tree / "lines.txt"),
        [take(), text("it waits")],
    )
    wait_run(client, cid, run_id, timeout=60)
    assert result_of(model_of(client), "t").startswith("WAITS: "), result_of(model_of(client), "t")
    assert line(project_dir) == "two"


@pytest.mark.skipif(not app_git.merge_base_known(app_git.find() or "git"), reason="git before 2.40")
def test_a_copy_begins_from_the_users_folder_without_what_nobody_can_open(
    make_client, project_dir, wait_run, shut
):
    ready(project_dir)
    (project_dir / "notes.txt").write_text("the user's own\n")
    (project_dir / "locked.txt").write_text("x\n")
    shut(project_dir / "locked.txt")
    shut(left(project_dir))
    look = step(call("read_file", {"path": "notes.txt"}, "l"))
    client, _pid, cid, run_id = start(
        make_client, project_dir, [step(TWO), look, text("done")], lead=[SPAWN, text("x")]
    )
    wait_run(client, cid, run_id, timeout=60)
    assert "the user's own" in result_of(model_of(client), "l", "Coder")
    (card,) = snap_of(client, cid)["merges"]
    assert card["branch"].get("started") is None
    assert "2 of your files (.pytest-tmp, locked.txt)" in card["branch"]["not_taken"]


def test_a_folder_git_has_files_of_is_no_snapshot(project_dir, tmp_path, shut):
    ready(project_dir)
    tracked_folder(project_dir)
    git(project_dir, "add", "-A")
    git(project_dir, "commit", "-qm", "all of it")
    (project_dir / "notes.txt").write_text("the user's own\n")
    shut(project_dir / "kept")
    made = copies.make_branch(project_dir, tmp_path / "runtime", "a1", "x")
    assert made.snapshot_sha is None and "could not read all" in (made.from_head or "")


def test_a_search_a_plain_copy_and_a_first_commit_go_on_past_it(
    project_dir, tmp_path, shut, client
):
    (project_dir / "z").mkdir()
    (project_dir / "z" / "found.txt").write_text("needle\n")
    (project_dir / "z" / ".env").write_text("A=1\n")
    shut(left(project_dir))
    found = Workspace(project_dir)._search_here("needle")[0]
    assert [one[0] for one in found] == ["z/found.txt"]
    assert "z/.env" in secret_files(project_dir)
    copy = copies.make(project_dir, tmp_path / "runtime", "a1")
    assert (copy.root / "z" / "found.txt").exists() and copy.changes() == []
    said = app_git.first_commit(project_dir, tmp_path / "no-hooks")
    assert ".pytest-tmp (could not be read)" in said, said
    assert "z/found.txt" in git(project_dir, "ls-files")
