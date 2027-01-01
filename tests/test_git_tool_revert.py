"""The git tool's revert (0.2.0, when Undo turn went): `git revert --no-edit <sha>` of a commit of
HEAD's history - one new commit as the user, none of the repository's hooks, no signing. Refused,
saying why, mid-merge / rebase / revert, with something staged, for a sha outside HEAD's history, and
where the user's uncommitted work is in a file the commit touches or a folder above it is no plain
folder. One that does not apply cleanly is taken back with `git revert --abort` - only a revert KOLONİ
itself started in that call. At Full auto (0.2.1: no card) the judge's, told where a filter of the
user's would run on what it brings back. Real git in a temporary repository; the judge a scripted
model."""

import os
import subprocess
import sys

import pytest

from app import git
from app.git import control
from tests.judged_helpers import LineJudge, judge_first  # noqa: F401  (a fixture)
from tests.test_branch_snapshot_review import junction
from tests.test_claim_scenarios import setup
from tests.test_dal_takim import repo  # noqa: F401  (a fixture)
from tests.test_git_tool import acts, commands, told
from tests.test_git_tool_judged import filter_told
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


def test_where_git_knows_no_name_the_revert_is_kolonis_as_the_commit_was(repo, tmp_path):  # noqa: F811
    """31 Dec 2026, live: "take that back" stopped at it, in a folder whose commits KOLONİ makes."""
    sha = made(repo, "b.txt", "b\n", "Add b")
    for key in ("name", "email"):
        run(repo, "config", "--unset", f"user.{key}")
    git.revert(repo, sha, tmp_path / "no-hooks")
    assert run(repo, "log", "-1", "--format=%ae") == "koloni@localhost"
    assert not (repo / "b.txt").exists()
    # (with a remote the name goes out: the user is asked)
    run(repo, "remote", "add", "origin", "https://example.com/x.git")
    with pytest.raises(git.Refused, match="does not know who commits"):
        git.may_revert(repo, head(repo))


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
    with pytest.raises(git.Refused, match="is not in the history of the branch you are on"):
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


def removed_in_a_folder(repo, folder):  # noqa: F811
    """A commit that adds `folder`/x.txt, then the commit that removes it - the one to revert -,
    `folder` then kept out by the repository's exclude (as a link is: no trailing slash)."""
    (repo / folder).mkdir()
    made(repo, f"{folder}/x.txt", "git's\n", f"add {folder}/x.txt")
    run(repo, "rm", "-q", "-r", folder)
    run(repo, "commit", "-q", "-m", f"remove {folder}")
    (repo / ".git" / "info").mkdir(exist_ok=True)
    (repo / ".git" / "info" / "exclude").write_text(f"{folder}\n")
    return head(repo)


def refused_untouched(repo, tmp_path, monkeypatch, sha, path):  # noqa: F811
    """The revert of `sha` refused for `path` before git's revert ran, HEAD as it was."""
    before, ran = head(repo), []
    real = git._in
    monkeypatch.setattr(
        git, "_in", lambda *a, **k: (ran.append(a) if "revert" in a else None) or real(*a, **k)
    )
    with pytest.raises(git.Refused) as refused:
        git.revert(repo, sha, tmp_path / "no-hooks")
    assert str(refused.value) == control.YOURS_IN_IT.format(files=path)
    assert ran == [] and head(repo) == before


def test_an_ignored_file_where_the_revert_needs_a_folder_refuses_it(repo, tmp_path, monkeypatch):  # noqa: F811
    sha = removed_in_a_folder(repo, "d")
    (repo / "d").write_bytes(b"mine, \r\nnot git's")
    refused_untouched(repo, tmp_path, monkeypatch, sha, "d/x.txt")
    assert (repo / "d").is_file() and (repo / "d").read_bytes() == b"mine, \r\nnot git's"


def test_an_ignored_link_where_the_revert_needs_a_folder_refuses_it(repo, tmp_path, monkeypatch):  # noqa: F811
    sha = removed_in_a_folder(repo, "nm")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "theirs.txt").write_bytes(b"outside")
    if (
        sys.platform == "win32"
    ):  # (a symlink needs a privilege there: a junction, as an install makes)
        junction(repo / "nm", outside)
    else:
        os.symlink(outside, repo / "nm", target_is_directory=True)
    refused_untouched(repo, tmp_path, monkeypatch, sha, "nm/x.txt")
    assert sorted(os.listdir(outside)) == ["theirs.txt"]
    assert (outside / "theirs.txt").read_bytes() == b"outside"


def test_a_revert_brings_a_file_back_into_a_real_folder(repo, tmp_path):  # noqa: F811
    sha = removed_in_a_folder(repo, "d")
    (repo / "d").mkdir()
    (repo / "d" / "mine.txt").write_bytes(b"mine")
    git.revert(repo, sha, tmp_path / "no-hooks")
    assert (repo / "d" / "x.txt").read_text() == "git's\n"
    assert (repo / "d" / "mine.txt").read_bytes() == b"mine"


@pytest.mark.parametrize("asked", ["", "true"], ids=["git's own way", "the user's config"])
def test_a_file_comes_back_in_its_own_folder_not_where_that_was_renamed_to(
    repo,  # noqa: F811
    tmp_path,
    asked,
):
    """A review's: git puts it into the folder's new name, over the user's file that it ignores."""
    (repo / "src").mkdir()
    for name in ("src/a.txt", "src/b.txt", "src/c.txt"):
        made(repo, name, f"{name}\n" * 9, f"Add {name}")
    run(repo, "rm", "-q", "src/c.txt")
    run(repo, "commit", "-q", "-m", "Remove c")
    sha = head(repo)
    run(repo, "mv", "src", "lib")
    run(repo, "commit", "-q", "-m", "src is lib now")
    made(repo, ".gitignore", "lib/c.txt\n", "Ignore")
    (repo / "lib" / "c.txt").write_bytes(b"mine\n")
    if asked:
        run(repo, "config", "merge.directoryRenames", asked)
    git.revert(repo, sha, tmp_path / "no-hooks")
    assert (repo / "lib" / "c.txt").read_bytes() == b"mine\n"
    assert run(repo, "ls-files", "src", "lib/c.txt") == "src/c.txt"


def test_a_merge_commit_is_not_reverted_by_the_tool(repo, tmp_path):  # noqa: F811
    run(repo, "switch", "-q", "-c", "side")
    made(repo, "side.txt", "side\n", "on side")
    run(repo, "switch", "-q", "main")
    made(repo, "main.txt", "main\n", "on main")
    run(repo, "merge", "-q", "--no-ff", "--no-edit", "side")
    with pytest.raises(git.Refused, match="merge commit"):
        git.revert(repo, head(repo), tmp_path / "no-hooks")


def test_the_user_s_undo_takes_a_merge_commit_out_as_well(repo, tmp_path):  # noqa: F811
    """What the merge brought goes, what was on the branch it went into stays - and the user's
    uncommitted work in a file it brought is seen (a merge's own diff names no file)."""
    run(repo, "switch", "-q", "-c", "side")
    made(repo, "side.txt", "side\n", "on side")
    run(repo, "switch", "-q", "main")
    made(repo, "main.txt", "main\n", "on main")
    run(repo, "merge", "-q", "--no-ff", "--no-edit", "side")
    merge = head(repo)
    (repo / "side.txt").write_bytes(b"mine\n")
    with pytest.raises(git.Refused) as said:
        git.revert(repo, merge, tmp_path / "no-hooks", merges=True)
    assert str(said.value) == control.YOURS_IN_IT.format(files="side.txt")
    assert head(repo) == merge and (repo / "side.txt").read_bytes() == b"mine\n"
    run(repo, "checkout", "-q", "--", "side.txt")
    git.revert(repo, merge, tmp_path / "no-hooks", merges=True)
    assert run(repo, "rev-parse", "HEAD~1") == merge
    assert not (repo / "side.txt").exists() and (repo / "main.txt").exists()


def test_what_was_reverted_since_is_known_by_gits_own_sentence(repo, tmp_path):  # noqa: F811
    first, second = made(repo, "b.txt", "b\n", "Add b"), made(repo, "c.txt", "c\n", "Add c")
    run(repo, "checkout", "-q", "-b", "side")
    made(repo, "side.txt", "side\n", "Add side")
    run(repo, "checkout", "-q", "-")
    made(repo, "main.txt", "main\n", "Add main")
    run(repo, "merge", "-q", "--no-ff", "-m", "merge side", "side")
    start = merge = head(repo)
    git.revert(repo, first, tmp_path / "no-hooks")
    since = head(repo)
    git.revert(repo, merge, tmp_path / "no-hooks", merges=True)
    assert git.reverted(repo, since) == {merge}
    said = (
        f"See {second}\n\nNot so: This reverts commit {second}.\nThis reverts commit {second[:12]}."
    )
    run(repo, "commit", "-q", "--allow-empty", "-m", said)
    assert git.reverted(repo, start) == {first, merge} == git.reverted(repo, None)
    # (put back by a revert of its revert; and out once more)
    again = git.revert(repo, since, tmp_path / "no-hooks")
    assert git.reverted(repo, start) == {since, merge}
    git.revert(repo, again, tmp_path / "no-hooks")
    assert git.reverted(repo, start) == {again, first, merge}


def test_a_revert_runs_as_a_commit_does(make_client, wait_run, repo):  # noqa: F811
    sha = made(repo, "c.txt", "c\n", "Add c")
    (repo / "a.txt").write_text("changed\n")
    run(repo, "add", "a.txt")
    client, model, cid, run_id = setup(
        make_client,
        repo,
        acts({"action": "commit", "message": "Change a"}, {"action": "revert", "sha": sha[:7]}),
    )
    lines = ["git commit -m 'Change a'", f"git revert --no-edit {sha[:12]}"]
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
    assert [(line, status, by) for line, status, _code, by in commands(client)] == [
        (line, "exited", "koloni") for line in lines
    ]
    assert told(model, 2).startswith(f"Reverted {sha[:12]}"), told(model, 2)
    assert not (repo / "c.txt").exists()
    assert run(repo, "log", "-1", "--format=%s") == 'Revert "Add c"'


@pytest.mark.judge
def test_a_revert_where_a_filter_is_attached_is_judged_with_that_fact(
    make_client, wait_run, repo, judge_first
):  # noqa: F811
    run(repo, "config", "--global", "filter.mark.clean", "echo ran >> filter-ran.txt; cat")
    (repo / ".gitattributes").write_text("*.dat filter=mark\n")
    (repo / "x.dat").write_text("x\n")
    run(repo, "add", "x.dat", ".gitattributes")
    run(repo, "commit", "-q", "-m", "x")
    sha = made(repo, "c.txt", "c\n", "Add c")
    (repo / "filter-ran.txt").unlink(missing_ok=True)
    judge = judge_first(LineJudge(default="risky"))
    client, model, cid, run_id = setup(make_client, repo, acts({"action": "revert", "sha": sha}))
    (row,) = wait_run(client, cid, run_id)["commands"]
    assert row["status"] == "refused"
    filter_told(judge, row["command"])
    assert not (repo / "filter-ran.txt").exists()


def filtered_then(repo, how):  # noqa: F811
    """A filter of the user's (clean and smudge, each leaving a mark), `*.dat` named for it, and
    the commit to revert: one that removed the only x.dat ("gone"), x.dat and the attributes
    ("both gone"), x.dat with the attributes' line taken out in the folder since ("folder"), or
    one that touches only c.txt while x.dat stays ("other")."""
    for key in ("clean", "smudge"):
        run(repo, "config", "--global", f"filter.mark.{key}", f"echo {key} >> filter-ran.txt; cat")
    (repo / ".gitattributes").write_text("*.dat filter=mark\n")
    (repo / "x.dat").write_text("x\n")
    run(repo, "add", "x.dat", ".gitattributes")
    run(repo, "commit", "-q", "-m", "x")
    if how == "other":
        sha = made(repo, "c.txt", "c\n", "Add c")
        run(repo, "rm", "-q", "x.dat")  # (no file of the index the filter is named for)
        run(repo, "commit", "-q", "-m", "x goes")
    else:
        run(repo, "rm", "-q", "x.dat", *([".gitattributes"] if how == "both gone" else []))
        run(repo, "commit", "-q", "-m", "x goes")
        sha = head(repo)
    if how == "folder":
        (repo / ".gitattributes").write_text("# nothing named here now\n")
    (repo / "filter-ran.txt").unlink(missing_ok=True)
    return sha


@pytest.mark.parametrize("how", ["gone", "both gone", "folder", "other"])
def test_a_revert_asks_for_a_filter_of_what_it_brings_back(repo, how):  # noqa: F811
    from app.agent.git_tool_mixin import _filter_asks

    sha = filtered_then(repo, how)
    assert _filter_asks(repo, "revert", {"sha": sha[:7]}) == ([] if how == "other" else ["mark"])
    assert not (repo / "filter-ran.txt").exists()


@pytest.mark.judge
@pytest.mark.parametrize("how", ["gone", "both gone"])
def test_a_revert_that_brings_back_a_filtered_file_is_judged_with_that_fact(
    make_client, wait_run, repo, judge_first, how
):  # noqa: F811
    sha = filtered_then(repo, how)
    judge = judge_first(LineJudge(default="risky"))
    client, model, cid, run_id = setup(make_client, repo, acts({"action": "revert", "sha": sha}))
    (row,) = wait_run(client, cid, run_id)["commands"]
    assert row["status"] == "refused"
    filter_told(judge, row["command"])
    assert not (repo / "x.dat").exists() and not (repo / "filter-ran.txt").exists()


def test_a_revert_refused_before_anyone_is_asked_makes_no_card(make_client, wait_run, repo):  # noqa: F811
    client, model, cid, run_id = setup(
        make_client, repo, acts({"action": "revert", "sha": "0000000"}), permission_mode="full_auto"
    )
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
    assert "is not in the history of the branch you are on" in told(model, 1)
    assert commands(client) == []
