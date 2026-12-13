"""The git tool's revert (0.1.14, when Undo turn went): `git revert --no-edit <sha>` of a commit of
HEAD's history - one new commit as the user, none of the repository's hooks, no signing. Refused,
saying why, mid-merge / rebase / revert, with something staged, for a sha outside HEAD's history, and
where the user's uncommitted work is in a file the commit touches. One that does not apply cleanly is
taken back with `git revert --abort` - only a revert KOLONİ itself started in that call. Its gate is
the commit's. Real git in a temporary repository; no model."""

import subprocess

import pytest

from app import git
from app.checked import ledger
from app.git import control
from tests.test_agent_writes import wait_status
from tests.test_claim_scenarios import setup
from tests.test_dal_takim import repo  # noqa: F401  (a fixture)
from tests.test_git_tool import acts, commands, told
from tests.test_git_view import run
from tests.test_take_in_scenarios import needs_git

pytestmark = needs_git


def made(repo, name, content, message):  # noqa: F811
    (repo / name).write_bytes(content.encode())
    run(repo, "add", "--", name)
    run(repo, "commit", "-q", "-m", message)
    return run(repo, "rev-parse", "HEAD")


def head(repo):  # noqa: F811
    return run(repo, "rev-parse", "HEAD")


def test_git_revert_makes_one_revert_commit_without_hooks(repo, tmp_path):  # noqa: F811
    sha = made(repo, "a.txt", "one\ntwo\nthree\n", "Add three")
    # (hooks that would fail the commit or leave a mark; signing with a program that is not there)
    hooks = repo / ".git" / "hooks"
    hooks.mkdir(exist_ok=True)
    for name in ("pre-commit", "prepare-commit-msg", "commit-msg", "post-commit"):
        (hooks / name).write_text(f"#!/bin/sh\necho {name} >> hook-ran.txt\nexit 1\n")
        (hooks / name).chmod(0o755)
    run(repo, "config", "commit.gpgsign", "true")
    run(repo, "config", "gpg.program", str(tmp_path / "no-such-signer"))
    before = head(repo)
    new = git.revert(repo, sha[:7], tmp_path / "no-hooks")
    assert run(repo, "rev-parse", f"{new}~1") == before == sha
    assert (repo / "a.txt").read_text() == "one\ntwo\n"  # (as git writes it here: CRLF or not)
    assert run(repo, "log", "-1", "--format=%s") == 'Revert "Add three"'
    assert run(repo, "log", "-1", "--format=%an") == "The User"
    assert run(repo, "status", "--porcelain") == ""
    assert not (repo / "hook-ran.txt").exists()


def test_a_revert_that_clashes_is_aborted_and_says_which_files(repo, tmp_path, monkeypatch):  # noqa: F811
    sha = made(repo, "a.txt", "one\ntwo\nthree\n", "three")
    made(repo, "a.txt", "one\ntwo\nfour\n", "four")
    made(repo, "b.txt", "b\n", "b")
    # (the user's own uncommitted work in a file the commit does not touch: left as it is)
    (repo / "b.txt").write_bytes(b"mine\r\nunsaved")
    (repo / "notes.md").write_bytes(b"new, mine")
    before, aborts = head(repo), []
    real = git._in

    def watched(project, found, *args, **more):
        if "--abort" in args:
            aborts.append(args)
        return real(project, found, *args, **more)

    monkeypatch.setattr(git, "_in", watched)
    with pytest.raises(git.Refused) as refused:
        git.revert(repo, sha, tmp_path / "no-hooks")
    assert str(refused.value) == control.NOT_CLEAN.format(files="a.txt")
    assert len(aborts) == 1
    assert head(repo) == before and git.state(repo)["under_way"] is None
    assert (repo / "a.txt").read_text() == "one\ntwo\nfour\n"
    assert (repo / "b.txt").read_bytes() == b"mine\r\nunsaved"
    assert (repo / "notes.md").read_bytes() == b"new, mine"


def test_an_abort_that_fails_is_said_plainly(repo, tmp_path, monkeypatch):  # noqa: F811
    sha = made(repo, "a.txt", "one\ntwo\nthree\n", "three")
    made(repo, "a.txt", "one\ntwo\nfour\n", "four")
    real = git._in
    monkeypatch.setattr(
        git, "_in", lambda *a, **k: (1, b"", b"held") if "--abort" in a else real(*a, **k)
    )
    with pytest.raises(git.Refused, match="the revert is still under way"):
        git.revert(repo, sha, tmp_path / "no-hooks")
    assert git.state(repo)["under_way"] == "a revert"


@pytest.mark.parametrize("how", ["rebase", "revert", "staged"])
def test_no_revert_mid_rebase_or_with_staged_changes(repo, tmp_path, monkeypatch, how):  # noqa: F811
    sha = made(repo, "c.txt", "c\n", "c")
    if how == "rebase":
        (repo / ".git" / "rebase-merge").mkdir()
    if how == "revert":  # (the user's own revert, stopped on a clash: never aborted by KOLONİ)
        made(repo, "c.txt", "c two\n", "c two")
        done = run_failing(repo, "revert", "--no-edit", sha)
        assert done != 0 and (repo / ".git" / "REVERT_HEAD").exists()
    if how == "staged":
        (repo / "a.txt").write_text("staged\n")
        run(repo, "add", "a.txt")
    before, aborts = head(repo), []
    real = git._in
    monkeypatch.setattr(
        git, "_in", lambda *a, **k: (aborts.append(a) if "--abort" in a else None) or real(*a, **k)
    )
    wanted = {
        "rebase": "a rebase is under way in the repository: finish or abort it first",
        "revert": "a revert is under way in the repository: finish or abort it first",
        "staged": control.STAGED_FIRST,
    }[how]
    with pytest.raises(git.Refused, match="^" + wanted.replace("(", r"\(").replace(")", r"\)")):
        git.revert(repo, sha, tmp_path / "no-hooks")
    assert head(repo) == before and aborts == []
    if how == "revert":
        assert (repo / ".git" / "REVERT_HEAD").exists()


def run_failing(folder, *args):
    return subprocess.run(["git", *args], cwd=folder, capture_output=True).returncode


@pytest.mark.parametrize("sha", ["other", "--help", "HEAD~1", "0000000", ""])
def test_a_revert_of_a_commit_outside_head_s_history_is_refused(repo, tmp_path, sha):  # noqa: F811
    run(repo, "switch", "-q", "-c", "side")
    other = made(repo, "side.txt", "side\n", "on side")
    run(repo, "switch", "-q", "main")
    asked = other if sha == "other" else sha
    before = head(repo)
    with pytest.raises(git.Refused, match="is not a commit of this branch's history"):
        git.revert(repo, asked, tmp_path / "no-hooks")
    assert head(repo) == before and run(repo, "status", "--porcelain") == ""


@pytest.mark.parametrize("where", ["changed", "new at a path it deleted", "ignored there"])
def test_the_user_s_uncommitted_work_in_a_touched_file_refuses_the_revert(repo, tmp_path, where):  # noqa: F811
    if where == "changed":
        sha = made(repo, "a.txt", "one\ntwo\nthree\n", "three")
        path, mine = repo / "a.txt", b"one\r\ntwo\r\nthree\r\nmine, unsaved"
    else:
        made(repo, "gone.txt", "was\n", "add gone")
        run(repo, "rm", "-q", "gone.txt")
        run(repo, "commit", "-q", "-m", "remove gone")
        sha = head(repo)
        if where == "ignored there":
            (repo / ".git" / "info").mkdir(exist_ok=True)
            (repo / ".git" / "info" / "exclude").write_text("gone.txt\n")
        path, mine = repo / "gone.txt", b"mine, not git's"
    path.write_bytes(mine)
    before = head(repo)
    with pytest.raises(git.Refused) as refused:
        git.revert(repo, sha, tmp_path / "no-hooks")
    assert str(refused.value) == control.YOURS_IN_IT.format(files=path.name)
    assert head(repo) == before and path.read_bytes() == mine


def test_a_merge_commit_is_not_reverted_by_the_tool(repo, tmp_path):  # noqa: F811
    run(repo, "switch", "-q", "-c", "side")
    made(repo, "side.txt", "side\n", "on side")
    run(repo, "switch", "-q", "main")
    made(repo, "main.txt", "main\n", "on main")
    run(repo, "merge", "-q", "--no-ff", "--no-edit", "side")
    with pytest.raises(git.Refused, match="merge commit"):
        git.revert(repo, head(repo), tmp_path / "no-hooks")


@pytest.mark.parametrize("mode", ["ask", "auto_edit", "full_auto"])
def test_revert_asks_as_commit_does_at_each_level(make_client, wait_run, repo, mode):  # noqa: F811
    sha = made(repo, "c.txt", "c\n", "Add c")
    (repo / "a.txt").write_text("changed\n")
    run(repo, "add", "a.txt")
    client, model, cid, run_id = setup(
        make_client,
        repo,
        acts({"action": "commit", "message": "Change a"}, {"action": "revert", "sha": sha[:7]}),
        permission_mode=mode,
    )
    lines = ["git commit -m 'Change a'", f"git revert --no-edit {sha[:12]}"]
    if mode == "full_auto":  # (neither asked)
        assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
    else:  # (each a card, in turn)
        for at, line in enumerate(lines):
            card = wait_status(client, cid, "waiting_approval")["commands"][at]
            assert (card["command"], card["status"]) == (line, "proposed")
            client.post(f"/api/commands/{card['id']}/approve", json={})
        assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
    assert [(line, status, by) for line, status, _code, by in commands(client)] == [
        (line, "exited", "koloni") for line in lines
    ]
    assert told(model, 2).startswith(f"Reverted {sha[:12]}"), told(model, 2)
    assert not (repo / "c.txt").exists()
    assert run(repo, "log", "-1", "--format=%s") == 'Revert "Add c"'
    # (it rewrites the project's files: Checked takes it for a command that may have written)
    assert not ledger.tool_wrote_nothing("git", "koloni", lines[1])


def test_a_revert_where_a_filter_is_attached_is_a_card_at_full_auto(make_client, wait_run, repo):  # noqa: F811
    from tests.test_full_auto_harm import why_asked

    run(repo, "config", "--global", "filter.mark.clean", "echo ran >> filter-ran.txt; cat")
    (repo / ".gitattributes").write_text("*.dat filter=mark\n")
    (repo / "x.dat").write_text("x\n")
    run(repo, "add", "x.dat", ".gitattributes")
    run(repo, "commit", "-q", "-m", "x")
    sha = made(repo, "c.txt", "c\n", "Add c")
    (repo / "filter-ran.txt").unlink(missing_ok=True)
    client, model, cid, run_id = setup(make_client, repo, acts({"action": "revert", "sha": sha}))
    snap = wait_status(client, cid, "waiting_approval")
    assert [one["status"] for one in snap["commands"]] == ["proposed"]
    assert "filter mark" in why_asked(snap, snap["commands"][-1])
    assert not (repo / "filter-ran.txt").exists()


def test_a_revert_refused_before_anyone_is_asked_makes_no_card(make_client, wait_run, repo):  # noqa: F811
    client, model, cid, run_id = setup(
        make_client, repo, acts({"action": "revert", "sha": "0000000"}), permission_mode="ask"
    )
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
    assert "is not a commit of this branch's history" in told(model, 1)
    assert commands(client) == []
