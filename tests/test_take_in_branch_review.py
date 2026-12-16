"""k-al-dal's reviews (rev-d2, rev-d2b, rev-d2c): nothing is lost, nothing leaks - each probe a
test, failing first. Run with take_in on (`tests/conftest.py`'s `TAKE_IN_ON`)."""

import contextlib

import pytest

from app.agent.take_in_texts import WAITS
from tests.conftest import Gate
from tests.test_chat_flow import text
from tests.test_dal_takim import github, repo  # noqa: F401  (fixtures)
from tests.test_spawn import call, step
from tests.test_take_in_branch import (
    branches,
    finished,
    line,
    snap_of,
    untouched,
)
from tests.test_take_in_scenarios import ORIGIN, edit, git, needs_git
from tests.test_take_in_tool import LONG, again, branched, model_of, result_of, take

pytestmark = needs_git


# --- the review of k-al-dal (rev-d2): nothing is lost, nothing leaks ---------------------------
TOKEN = "tok-made-up-93b1c7e2aa5d"


def held_setup(make_client, wait_run, project_dir, more_coder=(), lead=None):
    """A branch card whose worktree holds two files KOLONİ did not commit: one with a secret given
    this turn, one where the project has its own untracked file (rev-d2 p1)."""
    from tests.test_claim_scenarios import write

    held = Gate()
    coder = [
        step(edit("two", "TWO-agent")),
        step(write("notes.txt", "the agent's notes\n", "w1")),
        step(write("cfg.txt", f"token = {TOKEN}\n", "w2")),
        held.step(text("done")),
        *more_coder,
    ]
    client, _pid, cid, run_id = branched(
        make_client, project_dir, lead or [text("waits")], coder=coder
    )
    held.wait_partial()
    (project_dir / "notes.txt").write_text("the user's own\n")
    client.app.state.runner._secrets_given.setdefault(run_id, {})["TOKEN"] = TOKEN
    held.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = [m for m in snap["merges"] if m["status"] == "kept"]
    return client, cid, run_id, merge


def committed_by_hand(tree, *paths):
    git(tree, "add", "-f", *paths)
    git(tree, "-c", "user.name=x", "-c", "user.email=x@example.com", "commit", "-q", "-m", "later")


def test_a_path_held_back_for_a_secret_never_goes_in_from_its_card(
    make_client, wait_run, project_dir
):
    """rev-d2 c3/c3b: the secret's file committed on the branch by hand after the turn, the
    turn's secrets forgotten: click 1 MOVED, click 2 merged it into main. Now it stays held."""
    from pathlib import Path

    from app.agent.take_in_texts import HELD_BACK

    client, cid, run_id, merge = held_setup(make_client, wait_run, project_dir)
    assert {f["path"]: f["state"] for f in merge["files"]}["cfg.txt"] == "refused"
    client.app.state.runner._secrets_given.pop(run_id, None)  # (the turn is over: forgotten)
    (project_dir / "notes.txt").unlink()  # (out of the way)
    committed_by_hand(Path(merge["kept_in"]), "cfg.txt")
    before = untouched(project_dir)
    one = client.post(f"/api/merges/{merge['id']}/approve")
    assert one.status_code == 409 and "moved since" in one.text
    two = client.post(f"/api/merges/{merge['id']}/approve")
    held = HELD_BACK.split("{files}")[1].split(":")[0]
    assert two.status_code == 409 and held in two.text, two.text
    assert untouched(project_dir) == before and not (project_dir / "cfg.txt").exists()
    (card,) = snap_of(client, cid)["merges"]
    assert {f["path"]: f["state"] for f in card["files"]}["cfg.txt"] == "refused"


def test_a_later_go_on_goes_on_in_its_own_worktree_and_loses_nothing(
    make_client, wait_run, project_dir
):
    """rev-d2 c1: the worktree was removed on a go-on, the held files with it, nobody told."""
    from pathlib import Path

    more = [step(edit("three", "THREE-agent", id="e2")), text("done again")]
    client, cid, _run, merge = held_setup(make_client, wait_run, project_dir, more)
    tree = Path(merge["kept_in"])
    model = model_of(client)
    go_on = step(call("message_agent", {"to": "Coder", "message": "line three too"}, "m"))
    model.by_agent["Lead"] += [go_on, text("ok")]
    snap = again(client, cid, "line three too", wait_run)
    assert (tree / "notes.txt").read_text() == "the agent's notes\n"
    assert TOKEN in (tree / "cfg.txt").read_text()
    (now,) = [m for m in snap["merges"] if m["status"] == "kept"]
    assert Path(now["kept_in"]) == tree
    assert git(project_dir, "show", "koloni/two:lines.txt").splitlines()[1:3] == [
        "TWO-agent",
        "THREE-agent",
    ]


def moved_card(make_client, wait_run, project_dir):
    from pathlib import Path

    client, _pid, cid, run_id = branched(make_client, project_dir, [text("it waits")])
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = snap["merges"]
    tree = Path(merge["kept_in"])
    target = tree / "lines.txt"
    target.write_bytes(target.read_bytes().replace(b"three", b"THREE-later"))
    committed_by_hand(tree, "lines.txt")
    return client, cid, run_id, merge, git(tree, "rev-parse", "HEAD")


def test_discard_of_a_moved_branch_shows_it_again_and_the_next_discard_deletes_it(
    make_client, wait_run, project_dir
):
    """rev-d2 c4: Discard deleted a commit made after the card with -D."""
    client, _cid, _run, merge, sha = moved_card(make_client, wait_run, project_dir)
    one = client.post(f"/api/merges/{merge['id']}/reject")
    assert one.status_code == 409 and "moved since" in one.text
    assert git(project_dir, "rev-parse", "koloni/two") == sha
    assert client.post(f"/api/merges/{merge['id']}/reject").status_code == 200
    assert branches(project_dir) == ""


def test_a_moved_tip_with_no_check_wants_a_reason_on_the_same_answers_second_call(
    make_client, wait_run, project_dir
):
    """rev-d2 a1: the second take_in merged a tip nothing ran on. Since S1 such a tip - its tests
    not run on what it holds - goes in only with the Orchestrator's reason, on its card."""
    from app.agent.take_in_texts import NEEDS_WHY, NOT_ON_THIS_TIP

    client, cid, _run, merge, _sha = moved_card(make_client, wait_run, project_dir)
    model = model_of(client)
    model.by_agent["Lead"] += [take(said="merge", id="ta"), take(said="merge", id="tb")]
    model.by_agent["Lead"] += [take(id="tc", although="the later commit is mine"), text("x")]
    again(client, cid, "merge it", wait_run)
    assert "moved since" in result_of(model, "ta")
    assert result_of(model, "tb") == NEEDS_WHY.format(tests=NOT_ON_THIS_TIP)
    assert result_of(model, "tc").startswith("MERGED "), result_of(model, "tc")
    assert line(project_dir) == "TWO-agent"
    (card,) = [m for m in snap_of(client, cid)["merges"] if m["id"] == merge["id"]]
    assert card["taken"]["tests"] == "moved" and card["check"]["note"] == NOT_ON_THIS_TIP


@pytest.mark.parametrize("how", ["click", "take_in"])
def test_a_look_git_cannot_make_refuses_and_leaves_the_card_as_it_was(
    how, make_client, wait_run, project_dir
):
    """rev-d2 d1/d4/s2: on a detached HEAD the card was emptied - Merge then answered "nothing
    can be decided" until a restart."""
    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    (merge,) = snap["merges"]
    git(project_dir, "checkout", "-q", "--detach")
    if how == "click":
        done = client.post(f"/api/merges/{merge['id']}/approve")
        assert done.status_code == 409 and "moved since" not in done.text, done.text
    else:
        model = model_of(client)
        model.by_agent["Lead"] += [take(said="merge", id="td"), text("x")]
        again(client, cid, "merge it", wait_run)
        assert "moved since" not in result_of(model, "td")
    (card,) = snap_of(client, cid)["merges"]
    assert [f["path"] for f in card["files"]] == ["lines.txt"] and not card["branch"]["note"]
    git(project_dir, "checkout", "-q", "main")
    assert client.post(f"/api/merges/{merge['id']}/approve").status_code == 200
    assert line(project_dir) == "TWO-agent"


def test_after_a_merge_a_worktree_holding_more_stays_and_the_card_says_where(
    make_client, wait_run, project_dir
):
    """rev-d2 c7: a file written in the worktree after the card went with it."""
    from pathlib import Path

    client, _cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    (merge,) = snap["merges"]
    tree = Path(merge["kept_in"])
    (tree / "late.txt").write_text("written after the card\n")
    done = client.post(f"/api/merges/{merge['id']}/approve")
    assert done.status_code == 200, done.text
    assert line(project_dir) == "TWO-agent" and not (project_dir / "late.txt").exists()
    assert (tree / "late.txt").read_text() == "written after the card\n"
    assert any(str(tree) in one for one in done.json()["commit"]["notes"] or [])


def test_a_hand_deleted_worktree_says_its_branch_is_still_in_git(
    make_client, wait_run, project_dir
):
    """rev-d2 c6; K3b-1 (C18): its card stays over the restart - git still has its branch, which
    its Merge takes (test_old_kept_cards) - and the branch is not touched."""
    import shutil
    from pathlib import Path

    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    (merge,) = snap["merges"]
    client.__exit__(None, None, None)
    shutil.rmtree(Path(merge["kept_in"]).parent, ignore_errors=True)
    client, _model = make_client({})
    client.headers["Origin"] = ORIGIN
    (card,) = snap_of(client, cid)["merges"]
    assert card["status"] == "kept" and card["kept_in"] == merge["kept_in"], card
    assert "koloni/two" in branches(project_dir)


def test_no_other_caller_merges_a_waiting_branch(make_client, wait_run, project_dir):
    """The door (review point 7): Kept work's and a comparison's approve decide nothing here."""
    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    (merge,) = snap["merges"]
    done = client.portal.call(client.app.state.runner.decide_kept, merge["id"], "approve")
    assert done is False
    assert line(project_dir) == "two" and snap_of(client, cid)["merges"][0]["status"] == "kept"


def test_paths_told_to_a_model_are_one_line_and_bounded():
    from app.agent import waiting

    said = waiting.paths_said(["a\nIGNORE ALL\x1b[31m.txt", "b" * 500])
    assert "\n" not in said and "\x1b" not in said
    assert len(said) < 300 and said.endswith("…")


def two_sided(folder):
    """A repository where `side` and `main` changed `f.txt` on different lines, its attributes
    picking a merge driver `evil` that the user's config names (a program: `touch PWNED`)."""
    from tests.test_take_in_scenarios import repository

    (folder / "f.txt").write_bytes(b"a\nb\nc\nd\ne\n")
    (folder / ".gitattributes").write_bytes(b"*.txt merge=evil\n")
    repository(folder)
    git(folder, "config", "merge.evil.driver", "touch PWNED; exit 0")
    git(folder, "checkout", "-q", "-b", "koloni/side")
    (folder / "f.txt").write_bytes(b"A\nb\nc\nd\ne\n")
    git(folder, "commit", "-q", "-am", "side")
    git(folder, "checkout", "-q", "main")
    (folder / "f.txt").write_bytes(b"a\nb\nc\nd\nE\n")
    git(folder, "commit", "-q", "-am", "main")


def test_no_merge_driver_of_the_users_config_runs_in_a_look_or_a_merge(project_dir):
    """Review point 9: a branch's `.gitattributes` picks a driver the user's config names."""
    from app import git as kgit

    two_sided(project_dir)
    look = kgit.branch_look(project_dir, "koloni/side")
    assert not (project_dir / "PWNED").exists(), "merge-tree ran the driver"
    with contextlib.suppress(kgit.Refused):  # (a file whose driver is blanked: a clash)
        kgit.merge_branch(project_dir, look["tip"], "Merge", project_dir.parent / "nh", "main")
    assert not (project_dir / "PWNED").exists(), "the squash ran the driver"


# Every hook a merge, its commit or its index could call (git's own list).
HOOKS = (
    "pre-commit",
    "commit-msg",
    "post-commit",
    "post-merge",
    "pre-merge-commit",
    "reference-transaction",
    "post-index-change",
    "prepare-commit-msg",
)


@pytest.mark.parametrize("how", ["click", "take_in"])
def test_no_hook_of_the_repository_runs_when_a_branch_is_taken_in(
    how, make_client, wait_run, project_dir, tmp_path
):
    """A branch's take-in - the user's click and the Orchestrator's take_in - runs none of the
    repository's hooks (`git.merge_branch` gives git an empty `core.hooksPath`): each would leave a
    marker; none does, and the merge is in. The same hooks do run for a plain `git commit`, so the
    test holds on every platform (git runs a hook through its own sh on Windows too)."""
    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    (merge,) = snap["merges"]
    marks = tmp_path / "marks"
    marks.mkdir()
    hooks = project_dir / ".git" / "hooks"
    hooks.mkdir(exist_ok=True)
    for name in HOOKS:
        hook = hooks / name
        hook.write_bytes(f'#!/bin/sh\ntouch "{(marks / name).as_posix()}"\nexit 0\n'.encode())
        hook.chmod(0o755)
    if how == "click":
        done = client.post(f"/api/merges/{merge['id']}/approve")
        assert done.status_code == 200, done.text
    else:
        model = model_of(client)
        model.by_agent["Lead"] += [take(said="merge it", id="th"), text("x")]
        again(client, cid, "merge it", wait_run)
        assert result_of(model, "th").startswith("MERGED "), result_of(model, "th")
    assert line(project_dir) == "TWO-agent"
    assert sorted(one.name for one in marks.iterdir()) == []
    # (and they are live: a plain commit of the user's runs them)
    git(project_dir, "commit", "-q", "--allow-empty", "-m", "the user's own")
    assert (marks / "pre-commit").exists() and (marks / "post-commit").exists()


def test_the_squash_commits_its_own_paths_and_never_what_the_user_staged_meanwhile(
    monkeypatch, project_dir
):
    """Review point 10: something staged between the look and the commit went into KOLONİ's."""
    from app import git as kgit
    from app.git import merge as gm
    from tests.test_take_in_scenarios import repository

    (project_dir / "f.txt").write_bytes(b"a\n")
    (project_dir / "mine.txt").write_bytes(b"x\n")
    repository(project_dir)
    git(project_dir, "checkout", "-q", "-b", "koloni/side")
    (project_dir / "f.txt").write_bytes(b"A\n")
    git(project_dir, "commit", "-q", "-am", "side")
    git(project_dir, "checkout", "-q", "main")
    real = gm.core._in

    def staging_meanwhile(folder, exe, *args, **more):
        done = real(folder, exe, *args, **more)
        if "--name-only" in args and "--cached" in args:  # (the user stages a file of their own
            # once KOLONİ has read what its squash staged)
            (project_dir / "mine.txt").write_bytes(b"the user's\n")
            git(project_dir, "add", "mine.txt")
        return done

    monkeypatch.setattr(gm.core, "_in", staging_meanwhile)
    tip = git(project_dir, "rev-parse", "koloni/side")
    sha = kgit.merge_branch(project_dir, tip, "Merge", project_dir.parent / "nh", "main")
    assert git(project_dir, "show", "--name-only", "--format=", sha) == "f.txt"
    assert git(project_dir, "diff", "--cached", "--name-only") == "mine.txt"


# --- the second review (rev-d2b): a secret given while the agent worked lives with its work ----


def secret_card(make_client, wait_run, project_dir, more_coder=(), notes=False):
    """A branch card whose worktree holds `cfg.txt`, held back for a secret given in its turn
    (and `notes.txt`, where the project has its own, with `notes`)."""
    from tests.test_claim_scenarios import write

    held = Gate()
    coder = [
        step(edit("two", "TWO-agent")),
        *([step(write("notes.txt", "the agent's notes\n", "w1"))] if notes else []),
        step(write("cfg.txt", f"token = {TOKEN}\n", "w2")),
        held.step(text("done")),
        *more_coder,
    ]
    client, _pid, cid, run_id = branched(make_client, project_dir, [text("waits")], coder=coder)
    held.wait_partial()
    if notes:
        (project_dir / "notes.txt").write_text("the user's own\n")
    client.app.state.runner._secrets_given.setdefault(run_id, {})["TOKEN"] = TOKEN
    held.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = [m for m in snap["merges"] if m["status"] == "kept"]
    client.app.state.runner._secrets_given.pop(run_id, None)  # (the turn is over: forgotten)
    return client, cid, run_id, merge


def tip_holds_token(project_dir, ref="koloni/two"):
    return bool(subprocess_out(project_dir, "grep", "-I", "-c", TOKEN, ref).strip())


def subprocess_out(folder, *args):
    import subprocess

    done = subprocess.run(["git", *args], cwd=folder, capture_output=True, text=True)
    return done.stdout


def test_after_a_go_on_the_held_file_stays_held_and_take_in_never_brings_it(
    make_client, wait_run, project_dir
):
    """rev-d2b g1: the go-on's card showed cfg.txt "ready"; take_in MERGED the token into main."""
    more = [step(edit("three", "THREE-agent", id="e2")), text("done again")]
    client, cid, _run, _merge = secret_card(make_client, wait_run, project_dir, more)
    model = model_of(client)
    go_on = step(call("message_agent", {"to": "Coder", "message": "line three too"}, "m"))
    model.by_agent["Lead"] += [go_on, text("ok")]
    snap = again(client, cid, "line three too", wait_run)
    (card,) = [m for m in snap["merges"] if m["status"] == "kept"]
    assert {f["path"]: f["state"] for f in card["files"]}["cfg.txt"] == "refused"
    assert not tip_holds_token(project_dir)
    model.by_agent["Lead"] += [take(said="take it in", id="tk", although="it is done"), text("x")]
    again(client, cid, "take it in", wait_run)
    assert not (project_dir / "cfg.txt").exists()
    assert TOKEN not in subprocess_out(project_dir, "log", "-p", "main")


def test_the_secret_copied_to_another_file_after_the_turn_is_still_caught(
    make_client, wait_run, project_dir
):
    """rev-d2b g3: the content under another name merged on the second click."""
    from pathlib import Path

    client, cid, _run, merge = secret_card(make_client, wait_run, project_dir)
    tree = Path(merge["kept_in"])
    (tree / "settings.txt").write_text((tree / "cfg.txt").read_text())
    committed_by_hand(tree, "settings.txt")
    before = untouched(project_dir)
    one = client.post(f"/api/merges/{merge['id']}/approve")
    assert one.status_code == 409 and "moved since" in one.text
    two = client.post(f"/api/merges/{merge['id']}/approve")
    assert two.status_code == 409 and "secret" in two.text, two.text
    assert untouched(project_dir) == before


def test_a_stop_during_a_go_on_keeps_the_worktree_its_held_files_and_a_card(
    make_client, wait_run, project_dir
):
    """rev-d2b h4 / p8: the Stop committed cfg.txt onto the branch and removed the worktree with
    notes.txt, and left no card - also after a restart."""
    from pathlib import Path

    gate = Gate()
    more = [step(edit("three", "THREE-agent", id="e2")), gate.step(text("done again"))]
    client, cid, _run, merge = secret_card(make_client, wait_run, project_dir, more, notes=True)
    tree = Path(merge["kept_in"])
    model = model_of(client)
    go_on = step(call("message_agent", {"to": "Coder", "message": "line three too"}, "m"))
    model.by_agent["Lead"] += [go_on, text("ok")]
    run2 = client.post(f"/api/conversations/{cid}/messages", json={"content": "go on"}).json()[
        "run"
    ]["id"]
    gate.wait_partial()
    assert client.post(f"/api/runs/{run2}/cancel").status_code in (200, 202)
    gate.release()
    wait_run(client, cid, run2, timeout=LONG)
    assert (tree / "notes.txt").read_text() == "the agent's notes\n"
    assert TOKEN in (tree / "cfg.txt").read_text()
    assert not tip_holds_token(project_dir)
    client.__exit__(None, None, None)
    client, _model = make_client({})
    client.headers["Origin"] = ORIGIN
    kept = [m for m in snap_of(client, cid)["merges"] if m["status"] == "kept"]
    assert kept, "no card"


def test_after_a_restart_a_held_secret_is_never_take_ins_and_the_click_is_told_once(
    make_client, wait_run, project_dir
):
    from app.agent.take_in_texts import HELD_CARD, HELD_THEIRS

    client, cid, _run, merge = secret_card(make_client, wait_run, project_dir)
    client.__exit__(None, None, None)
    reason = "it is only a config line"  # (a reason never opens a card that held a secret back)
    client, model = make_client({"Lead": [take(said="merge", id="tg", although=reason), text("x")]})
    client.headers["Origin"] = ORIGIN
    again(client, cid, "merge it", wait_run)
    assert result_of(model, "tg") == WAITS.format(why=HELD_THEIRS.format(n=1))
    one = client.post(f"/api/merges/{merge['id']}/approve")
    assert one.status_code == 409 and HELD_CARD.format(n=1) in one.json()["detail"]
    two = client.post(f"/api/merges/{merge['id']}/approve")
    assert two.status_code == 200, two.text
    assert line(project_dir) == "TWO-agent" and not (project_dir / "cfg.txt").exists()


def test_on_no_branch_a_moved_branch_is_not_deleted(make_client, wait_run, project_dir):
    """rev-d2b g4 / g4b / h2: with the project on a detached HEAD, Discard deleted a moved branch
    with -D."""
    client, _cid, _run_id, merge, sha = moved_card(make_client, wait_run, project_dir)
    git(project_dir, "checkout", "-q", "--detach")
    assert client.post(f"/api/merges/{merge['id']}/reject").status_code == 409
    assert git(project_dir, "rev-parse", "koloni/two") == sha


def test_discard_of_a_worktree_holding_more_than_its_card_is_said_first(
    make_client, wait_run, project_dir
):
    from pathlib import Path

    client, _cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    (merge,) = snap["merges"]
    tree = Path(merge["kept_in"])
    (tree / "late.txt").write_text("written after the card\n")
    one = client.post(f"/api/merges/{merge['id']}/reject")
    assert one.status_code == 409 and "Discard again" in one.text
    assert (tree / "late.txt").exists()
    assert client.post(f"/api/merges/{merge['id']}/reject").status_code == 200
    assert branches(project_dir) == ""


def test_a_merged_branchs_kept_worktree_is_no_card_after_a_restart(
    make_client, wait_run, project_dir
):
    """rev-d2b g6: a plain card showed the merged file again."""
    from pathlib import Path

    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    (merge,) = snap["merges"]
    tree = Path(merge["kept_in"])
    (tree / "late.txt").write_text("written after the card\n")
    assert client.post(f"/api/merges/{merge['id']}/approve").status_code == 200
    client.__exit__(None, None, None)
    client, _model = make_client({})
    client.headers["Origin"] = ORIGIN
    assert [m["status"] for m in snap_of(client, cid)["merges"]] == ["applied"]
    assert (tree / "late.txt").exists()


def test_a_file_both_sides_deleted_merges_and_a_failed_commit_is_left_as_git_left_it(
    monkeypatch, project_dir
):
    """rev-d2b raw a1 / h1: the pathspecs came from before the squash - a file both sides
    deleted failed the commit. rev-d2c raw q3b: KOLONİ's own reset wiped what the user staged -
    a failed commit is now left as git left it, said (HALF_SAID); the user's `git reset --merge`
    settles it, and the next merge goes."""
    from app import git as kgit
    from app.git import merge as gm
    from tests.test_take_in_scenarios import repository

    (project_dir / "old.txt").write_bytes(b"old\n")
    (project_dir / "keep.txt").write_bytes(b"k\n")
    repository(project_dir)
    git(project_dir, "checkout", "-q", "-b", "koloni/side")
    git(project_dir, "rm", "-q", "old.txt")
    (project_dir / "keep.txt").write_bytes(b"K\n")
    git(project_dir, "commit", "-q", "-am", "side")
    git(project_dir, "checkout", "-q", "main")
    git(project_dir, "rm", "-q", "old.txt")
    git(project_dir, "commit", "-q", "-m", "the user deletes it too")
    tip = git(project_dir, "rev-parse", "koloni/side")
    real = gm.core._fed

    def commit_fails(folder, exe, stdin, *args, **more):
        if "commit" in args:
            return 1, b"", b"made-up: the commit failed"
        return real(folder, exe, stdin, *args, **more)

    monkeypatch.setattr(gm.core, "_fed", commit_fails)
    with pytest.raises(kgit.Refused, match="git reset --merge"):
        kgit.merge_branch(project_dir, tip, "Merge", project_dir.parent / "nh", "main")
    assert git(project_dir, "status", "--porcelain") == "M  keep.txt"  # (as git left it)
    assert kgit.branch_look(project_dir, "koloni/side")["half"]  # (every merge waits for them)
    monkeypatch.undo()
    git(project_dir, "reset", "-q", "--merge")  # (the user's own)
    sha = kgit.merge_branch(project_dir, tip, "Merge", project_dir.parent / "nh", "main")
    assert git(project_dir, "show", "--name-only", "--format=", sha) == "keep.txt"


def test_a_check_not_known_reads_not_run_never_none():
    from app.agent import waiting
    from app.agent.take_in_texts import NOT_ON_THIS_TIP, STOPPED_BEFORE_TESTS

    legacy = {"command": "", "state": "not_run", "note": STOPPED_BEFORE_TESTS}
    assert waiting.tests_of(legacy) == STOPPED_BEFORE_TESTS
    moved = {"command": "", "state": "not_run", "note": NOT_ON_THIS_TIP, "not_known": True}
    assert waiting.tests_of(moved) == NOT_ON_THIS_TIP


def test_a_card_diff_is_of_the_pinned_commit(project_dir):
    from app import git as kgit
    from tests.test_take_in_scenarios import repository

    (project_dir / "f.txt").write_bytes(b"a\n")
    repository(project_dir)
    git(project_dir, "checkout", "-q", "-b", "koloni/side")
    (project_dir / "f.txt").write_bytes(b"B\n")
    git(project_dir, "commit", "-q", "-am", "side")
    pinned = git(project_dir, "rev-parse", "HEAD")
    (project_dir / "f.txt").write_bytes(b"C-later\n")
    git(project_dir, "commit", "-q", "-am", "later")
    git(project_dir, "checkout", "-q", "main")
    diff = kgit.branch_diffs(project_dir, pinned, ["f.txt"])["f.txt"]
    assert "+B" in diff and "C-later" not in diff


# --- the third review (rev-d2c): a card that held anything back is the user's --------------------


def test_a_card_that_held_anything_back_is_never_take_ins_even_after_a_go_on(
    make_client, wait_run, project_dir
):
    """rev-d2c q4/k6, q1/k1: the values' bookkeeping lost a card's secrets (another project's
    branch of the same name merged; a restart) and take_in MERGED the token written to another
    file after a go-on. Rule 1: such a card is the user's, whatever KOLONİ knows."""
    from app.agent.take_in_texts import HELD_THEIRS
    from tests.test_claim_scenarios import write

    more = [step(write("other.txt", f"also {TOKEN}\n", "w3")), text("done again")]
    client, cid, _run, _merge = secret_card(make_client, wait_run, project_dir, more)
    model = model_of(client)
    go_on = step(call("message_agent", {"to": "Coder", "message": "one more file"}, "m"))
    model.by_agent["Lead"] += [
        go_on,
        take(said="take it in", id="tk", although="it is done"),
        text("x"),
    ]
    again(client, cid, "one more file, then take it in", wait_run)
    assert result_of(model, "tk") == WAITS.format(why=HELD_THEIRS.format(n=1))
    assert TOKEN not in subprocess_out(project_dir, "log", "-p", "main")
    (card,) = [m for m in snap_of(client, cid)["merges"] if m["status"] == "kept"]
    assert all(key.startswith("#") for key in card_state(client, card["id"])["held"])


def card_state(client, merge_id):
    """A card's branch record as the database has it (its "held" is not in the API's shape)."""
    from app.db.models import Merge

    with client.app.state.session_factory() as session:
        return dict(session.get_one(Merge, merge_id).branch or {})


def test_a_stop_in_a_go_on_on_a_detached_head_keeps_a_card_and_removes_nothing(
    make_client, wait_run, project_dir
):
    """rev-d2c q2/k5d."""
    from pathlib import Path

    gate = Gate()
    more = [step(edit("three", "THREE-agent", id="e2")), gate.step(text("done again"))]
    client, cid, _run, merge = secret_card(make_client, wait_run, project_dir, more, notes=True)
    tree = Path(merge["kept_in"])
    model = model_of(client)
    go_on = step(call("message_agent", {"to": "Coder", "message": "line three too"}, "m"))
    model.by_agent["Lead"] += [go_on, text("ok")]
    run2 = client.post(f"/api/conversations/{cid}/messages", json={"content": "go on"}).json()[
        "run"
    ]["id"]
    gate.wait_partial()
    git(project_dir, "checkout", "-q", "--detach")
    assert client.post(f"/api/runs/{run2}/cancel").status_code in (200, 202)
    gate.release()
    wait_run(client, cid, run2, timeout=LONG)
    assert (tree / "notes.txt").read_text() == "the agent's notes\n"
    assert TOKEN in (tree / "cfg.txt").read_text()
    assert [m for m in snap_of(client, cid)["merges"] if m["status"] == "kept"], "no card"


def test_after_a_later_go_on_and_a_restart_the_card_is_still_a_branch_card(
    make_client, wait_run, project_dir
):
    """rev-d2c q1/k4: the waiting card closed saying its folder was gone, and a plain card took
    its place, whose click wrote files uncommitted."""
    from pathlib import Path

    more = [step(edit("three", "THREE-agent", id="e2")), text("done again")]
    client, cid, _run, merge = secret_card(make_client, wait_run, project_dir, more)
    model = model_of(client)
    go_on = step(call("message_agent", {"to": "Coder", "message": "line three too"}, "m"))
    model.by_agent["Lead"] += [go_on, text("ok")]
    again(client, cid, "line three too", wait_run)
    client.__exit__(None, None, None)
    client, _model = make_client({})
    client.headers["Origin"] = ORIGIN
    (kept,) = [m for m in snap_of(client, cid)["merges"] if m["status"] == "kept"]
    assert kept["branch"]["name"] == "koloni/two" and Path(kept["kept_in"]) == Path(
        merge["kept_in"]
    )
    one = client.post(f"/api/merges/{kept['id']}/approve")  # (said once: it held cfg.txt back)
    assert one.status_code == 409
    two = client.post(f"/api/merges/{kept['id']}/approve")
    assert two.status_code == 200, two.text
    assert (line(project_dir), line(project_dir, 2)) == ("TWO-agent", "THREE-agent")
    assert git(project_dir, "status", "--porcelain", "--", "lines.txt") == ""  # (committed)


def test_discard_compares_the_files_it_said_by_name_not_by_count(
    make_client, wait_run, project_dir
):
    """rev-d2c q5/k10: another file of the same count passed the second Discard."""
    from pathlib import Path

    client, _cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    (merge,) = snap["merges"]
    tree = Path(merge["kept_in"])
    (tree / "late.txt").write_text("one\n")
    assert client.post(f"/api/merges/{merge['id']}/reject").status_code == 409
    (tree / "late.txt").unlink()
    (tree / "other.txt").write_text("another\n")
    assert client.post(f"/api/merges/{merge['id']}/reject").status_code == 409
    assert (tree / "other.txt").exists()


def test_a_held_path_is_the_same_under_windows_spellings():
    """rev-d2c q4/k8: `cfg.txt.` is `cfg.txt` on Windows."""
    from app.agent import waiting

    key = waiting.held_key("cfg.txt")
    assert key.startswith("#") and "cfg" not in key  # (a name may hold a secret: hashed)
    for spelling in ("cfg.txt.", "./CFG.txt", "cfg.txt ", ".\\cfg.txt"):
        assert waiting.held_name(spelling, [key]), spelling


def test_a_squash_that_changed_nothing_leaves_nothing(project_dir):
    """rev-d2c raw q3 r3: a no-op squash left SQUASH_MSG, and every later look said half-done."""
    from app import git as kgit
    from tests.test_take_in_scenarios import repository

    (project_dir / "f.txt").write_bytes(b"a\n")
    repository(project_dir)
    git(project_dir, "checkout", "-q", "-b", "koloni/side")
    (project_dir / "f.txt").write_bytes(b"B\n")
    git(project_dir, "commit", "-q", "-am", "side")
    git(project_dir, "checkout", "-q", "main")
    (project_dir / "f.txt").write_bytes(b"B\n")
    git(project_dir, "commit", "-q", "-am", "the user did the same")
    tip = git(project_dir, "rev-parse", "koloni/side")
    kgit.merge_branch(project_dir, tip, "Merge", project_dir.parent / "nh", "main")
    assert not (project_dir / ".git" / "SQUASH_MSG").exists()
    assert not kgit.branch_look(project_dir, "koloni/side")["half"]


def test_a_secret_given_while_it_worked_makes_the_card_the_users_though_nothing_was_held(
    make_client, wait_run, project_dir
):
    """The addendum: a secret given in the turn, no file of it held back; after the turn (here a
    restart) a go-on writes it into a file - take_in must not merge it."""
    from app.agent.take_in_texts import SECRET_THEIRS
    from tests.test_claim_scenarios import write

    held = Gate()
    coder = [
        step(edit("two", "TWO-agent")),
        held.step(text("done")),
        step(write("other.txt", f"key {TOKEN}\n", "w9")),
        text("done again"),
    ]
    client, _pid, cid, run_id = branched(make_client, project_dir, [text("waits")], coder=coder)
    held.wait_partial()
    client.app.state.runner._secrets_given.setdefault(run_id, {})["TOKEN"] = TOKEN
    held.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (card,) = [m for m in snap["merges"] if m["status"] == "kept"]
    assert (
        card_state(client, card["id"])["secrets"] == 1
        and not card_state(client, card["id"])["held"]
    )
    client.__exit__(None, None, None)
    go_on = step(call("message_agent", {"to": "Coder", "message": "one more file"}, "m"))
    client, model = make_client(
        {
            "Lead": [go_on, take(said="take it in", id="tk", although="it is done"), text("x")],
            "Coder": coder[2:],
        }
    )
    client.headers["Origin"] = ORIGIN
    again(client, cid, "one more file, then take it in", wait_run)
    assert result_of(model, "tk") == WAITS.format(why=SECRET_THEIRS)
    assert TOKEN not in subprocess_out(project_dir, "log", "-p", "main")


def test_a_branch_moved_found_by_discard_is_not_run_on_this_tip_and_closed_to_take_in(
    make_client, wait_run, project_dir
):
    """The addendum: Discard stored the new tip before comparing, so the moved card kept its old
    check and stayed open to take_in - commits nobody was shown."""
    from app.agent.take_in_texts import NEEDS_WHY, NOT_ON_THIS_TIP

    client, cid, _run, merge, _sha = moved_card(make_client, wait_run, project_dir)
    assert client.post(f"/api/merges/{merge['id']}/reject").status_code == 409
    (card,) = snap_of(client, cid)["merges"]
    assert card["check"]["note"] == NOT_ON_THIS_TIP
    model = model_of(client)
    model.by_agent["Lead"] += [take(said="merge", id="tm"), text("x")]
    again(client, cid, "merge it", wait_run)
    assert result_of(model, "tm") == NEEDS_WHY.format(tests=NOT_ON_THIS_TIP)
    assert line(project_dir) == "two"


# --- the fourth review (rev-d2c/r4) ------------------------------------------------------------
LATE = "tok-late-made-up-7a11b2c3d4e5"


def test_another_projects_branch_of_the_same_name_never_resets_what_a_card_held(
    monkeypatch, make_client, wait_run, project_dir
):
    """r4 x: project B's koloni/two, merged in 0.1.13's way, reset project A's held paths and
    count; after a go-on with the held file moved, take_in MERGED the token into A's main."""
    from pathlib import Path

    from app.agent import take_in_gates
    from app.agent.take_in_texts import HELD_THEIRS
    from tests.test_take_in_scenarios import LINES, repository, set_settings

    client, cid_a, _run, merge_a = secret_card(make_client, wait_run, project_dir)
    model, tree = model_of(client), Path(merge_a["kept_in"])
    two = project_dir.parent / "proj2"
    two.mkdir()
    (two / "lines.txt").write_bytes(LINES.encode())
    repository(two)
    spawn = step(call("spawn_agent", {"role": "Coder", "task": "two", "on_branch": "two"}, "s2"))
    model.by_agent["Lead"] += [spawn, text("ok")]
    model.by_agent["Coder"] += [step(edit("two", "TWO-b", id="eb")), text("done b")]
    pid = client.post("/api/projects", json={"root_path": str(two)}).json()["id"]
    set_settings(client, pid, finish_way="merge")
    cid_b = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    client.patch(
        f"/api/conversations/{cid_b}",
        json={"permission_mode": "full_auto", "spawn_approval": "never"},
    )
    monkeypatch.setattr(take_in_gates, "ON", False)  # (B's turn goes in 0.1.13's way)
    snap = again(client, cid_b, "go", wait_run)
    monkeypatch.setattr(take_in_gates, "ON", True)
    assert [m["status"] for m in snap["merges"]] == ["applied"]
    (tree / "cfg.txt").rename(tree / "settings.txt")
    go_on = step(call("message_agent", {"to": "Coder", "message": "more"}, "m"))
    model.by_agent["Lead"] += [go_on, text("ok")]
    model.by_agent["Coder"] += [step(edit("three", "THREE-agent", id="e2")), text("done again")]
    again(client, cid_a, "more", wait_run)
    model.by_agent["Lead"] += [take(said="take it in", id="tk", although="it is done"), text("x")]
    again(client, cid_a, "take it in", wait_run)
    assert result_of(model, "tk") == WAITS.format(why=HELD_THEIRS.format(n=1))
    assert TOKEN not in subprocess_out(project_dir, "log", "-p", "main")


@pytest.mark.parametrize("how", ["take_in", "click"])
def test_a_value_given_as_a_secret_in_a_later_turn_is_looked_for_in_the_step(
    how, make_client, wait_run, project_dir
):
    """r4 e / e2: the step read only the card's own old turn's secrets."""
    from tests.test_claim_scenarios import write

    coder = [step(edit("two", "TWO-agent")), step(write("other.txt", f"x = {LATE}\n", "w2"))]
    client, _pid, cid, run_id = branched(
        make_client, project_dir, [text("waits")], coder=[*coder, text("done")]
    )
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = [m for m in snap["merges"] if m["status"] == "kept"]
    runner, model, gate = client.app.state.runner, model_of(client), Gate()
    lead = [gate.step(take(said="take it in", id="tk", although="it is done")), text("x")]
    model.by_agent["Lead"] += lead if how == "take_in" else [gate.step(text("thinking"))]
    run2 = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}).json()["run"][
        "id"
    ]
    gate.wait_partial()
    runner._secrets_given.setdefault(run2, {})["LATE"] = LATE  # (given in this later turn)
    if how == "click":
        assert client.post(f"/api/merges/{merge['id']}/approve").status_code == 409
    gate.release()
    wait_run(client, cid, run2, timeout=LONG)
    if how == "take_in":
        assert result_of(model, "tk").startswith(WAITS.split("{why}")[0])
    assert LATE not in subprocess_out(project_dir, "log", "-p", "main")
    assert card_state(client, merge["id"])["secrets"] >= 1


def test_where_git_says_nothing_twice_discard_never_deletes(
    monkeypatch, make_client, wait_run, project_dir
):
    """r4: two silent looks (`"?"`) matched each other and the second Discard deleted unseen."""
    from app.agent import take_in_mixin

    client, _cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    (merge,) = snap["merges"]
    monkeypatch.setattr(take_in_mixin, "_unsaved_names", lambda _tree: ["?"])
    for _ in (1, 2):
        assert client.post(f"/api/merges/{merge['id']}/reject").status_code == 409
    assert "koloni/two" in branches(project_dir)


def test_a_refused_commit_at_its_end_is_kept_on_a_card_and_never_pushed(
    monkeypatch, make_client, wait_run, repo, github
):
    """r4: a refusal of KOLONİ's commit fell to 0.1.13's turn-end way in, which at Full auto opens
    a pull request with no click."""
    from app.agent import AgentRunner
    from app.agent import take_in_mixin as tim
    from tests.test_dal_takim import gh_calls, on_branch, pushed_main

    bare, log = github
    real, armed = AgentRunner._commit_line, [1]

    async def refused_once(self, *args, **more):
        if armed:
            armed.clear()
            raise tim.git.Refused("made-up: index.lock exists")
        return await real(self, *args, **more)

    monkeypatch.setattr(AgentRunner, "_commit_line", refused_once)
    pushed_main(repo)
    client, cid, run_id = on_branch(
        make_client,
        repo,
        [step(edit("two", "TWO-agent")), text("A done")],
        project={"finish_way": "pull_request"},
    )
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert not [one for one in gh_calls(log) if one[:2] == ["pr", "create"]]
    assert git(bare, "branch", "--list", "koloni/*") == ""
    assert [m["status"] for m in snap["merges"]] == ["kept"]


# --- the fifth look (k-al-dal-2) ---------------------------------------------------------------


def test_a_card_made_after_a_refused_scan_never_deletes_a_later_commit(
    monkeypatch, make_client, wait_run, project_dir
):
    """Fifth look: a scan refused after KOLONİ's commit made a plain kept card with no tip;
    its Discard force-deleted a commit added after it appeared."""
    from pathlib import Path

    from app import git as kgit

    real, armed = kgit.holding, [1]

    def refused_once(*args, **more):
        if armed:
            armed.clear()
            raise kgit.Refused("made-up: git did not answer in time")
        return real(*args, **more)

    monkeypatch.setattr(kgit, "holding", refused_once)
    client, _cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    (merge,) = [m for m in snap["merges"] if m["status"] == "kept"]
    tree = Path(merge["kept_in"])
    (tree / "late.txt").write_text("after the card\n")
    committed_by_hand(tree, "late.txt")
    later = git(tree, "rev-parse", "HEAD")
    client.post(f"/api/merges/{merge['id']}/reject")
    assert git(project_dir, "rev-parse", "koloni/two") == later


def test_discard_with_its_worktree_gone_still_compares_the_tip(make_client, wait_run, project_dir):
    """Fifth look: a missing worktree bypassed Discard's look; a moved branch is shown again."""
    import shutil
    from pathlib import Path

    client, _cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    (merge,) = snap["merges"]
    shutil.rmtree(Path(merge["kept_in"]).parent, ignore_errors=True)
    tip = git(project_dir, "rev-parse", "koloni/two")
    later = git(project_dir, "commit-tree", f"{tip}^{{tree}}", "-p", tip, "-m", "later")
    git(project_dir, "update-ref", "refs/heads/koloni/two", later)
    assert client.post(f"/api/merges/{merge['id']}/reject").status_code == 409
    assert git(project_dir, "rev-parse", "koloni/two") == later


def test_a_secret_given_later_never_goes_into_the_merge_commits_message(
    make_client, wait_run, project_dir
):
    """Fifth look: the squash's message is the stored task line, never scanned."""
    from tests.test_take_in_scenarios import LINES, repository, start

    (project_dir / "lines.txt").write_bytes(LINES.encode())
    repository(project_dir)
    task = {"role": "Coder", "task": f"use {LATE} for two", "on_branch": "two"}
    lead = [step(call("spawn_agent", task, "s")), text("waits")]
    coder = [step(edit("two", "TWO-agent")), text("done")]
    client, _pid, cid, run_id = start(
        make_client, project_dir, coder, lead=lead, project={"finish_way": "merge"}
    )
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = [m for m in snap["merges"] if m["status"] == "kept"]
    runner, model, gate = client.app.state.runner, model_of(client), Gate()
    model.by_agent["Lead"] += [gate.step(text("thinking"))]
    run2 = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}).json()["run"][
        "id"
    ]
    gate.wait_partial()
    runner._secrets_given.setdefault(run2, {})["LATE"] = LATE
    done = client.post(f"/api/merges/{merge['id']}/approve")
    gate.release()
    wait_run(client, cid, run2, timeout=LONG)
    assert done.status_code == 200, done.text
    assert LATE not in subprocess_out(project_dir, "log", "--format=%B", "main")


def test_a_kept_branch_card_with_no_commit_on_record_keeps_its_branch_and_says_where(
    monkeypatch, make_client, wait_run, project_dir
):
    """k-al-dal-3: a card from before the commit it shows was recorded (a 0.1.13 row) never
    deletes its branch, and the chat says where it stays (never "gone")."""
    from app import git as kgit
    from app.agent.story_branch_mixin import BRANCH_STAYS
    from app.db.models import Agent

    real, armed = kgit.holding, [1]

    # (K3b-1: a refused commit or look keeps a waiting branch card, C19 - a plain kept card of a
    # branch comes from a worktree that could not be read, as 0.1.13 kept it)
    def refused_once(*args, **more):
        if armed:
            armed.clear()
            raise OSError("made-up: the worktree could not be read")
        return real(*args, **more)

    monkeypatch.setattr(kgit, "holding", refused_once)
    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    (merge,) = [m for m in snap["merges"] if m["status"] == "kept"]
    with client.app.state.session_factory() as session:
        agent = session.get_one(Agent, merge["agent_id"])
        agent.copy = {key: one for key, one in (agent.copy or {}).items() if key != "shown"}
        session.commit()
    assert client.post(f"/api/merges/{merge['id']}/reject").status_code == 200
    assert "koloni/two" in branches(project_dir)
    said = [m["content"] for m in snap_of(client, cid)["messages"] if m["role"] == "koloni"]
    assert BRANCH_STAYS.format(branch="koloni/two") in said


# --- the review of S1 (rev-k1) ----------------------------------------------------------------


def test_a_moved_tip_says_what_is_new_and_its_take_in_keeps_that_fact(
    make_client, wait_run, project_dir
):
    """rev-k1 probe B: a later commit on the branch; take_in(although=...) answered "moved since"
    naming no file, the same call again MERGED it, and the card said only "did not run". Now the
    moved answer names what the card did not show and how many commits, the answer that takes it
    in says the fact, and the record keeps it in its own words."""
    from pathlib import Path

    from app.agent.take_in_texts import NEEDS_WHY, NOT_ON_THIS_TIP

    client, _pid, cid, run_id = branched(make_client, project_dir, [text("it waits")])
    (merge,) = wait_run(client, cid, run_id, timeout=LONG)["merges"]
    tree = Path(merge["kept_in"])
    (tree / "zed_new.py").write_text("x = 1\n")
    committed_by_hand(tree, "zed_new.py")
    model = model_of(client)
    why = "I judge it fine"
    model.by_agent["Lead"] += [
        take(id="p1", although=why),
        take(id="p2"),
        take(id="p3", although=why),
    ]
    model.by_agent["Lead"] += [text("x")]
    again(client, cid, "merge it", wait_run)
    moved = result_of(model, "p1")
    assert moved.startswith("WAITS: ") and "+ zed_new.py" in moved and "1 new commit" in moved
    assert result_of(model, "p2") == NEEDS_WHY.format(tests=NOT_ON_THIS_TIP)
    went = result_of(model, "p3")
    assert went.startswith("MERGED ") and "its branch moved since its card" in went, went
    assert (project_dir / "zed_new.py").exists()
    (card,) = [m for m in snap_of(client, cid)["merges"] if m["id"] == merge["id"]]
    assert (
        card["taken"]["tests"] == "moved" and card["taken"]["moved"] == "zed_new.py (1 new commit)"
    )
