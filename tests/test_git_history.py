"""Source Control's history (0.1.11, `app.git.history`): the last commits HEAD holds, read only -
what a commit says of itself shown as one cut line of text. Real git."""

import subprocess

import pytest

from app import git
from tests.test_git_view import run
from tests.test_take_in_scenarios import needs_git, repository

pytestmark = needs_git


@pytest.fixture
def repo(tmp_path, monkeypatch):
    # (Nothing of the user's own git settings - a signing key, a hook - in these commits.)
    empty = tmp_path / "gitconfig"
    empty.write_text("")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    folder = tmp_path / "repo"
    folder.mkdir()
    (folder / "a.txt").write_bytes(b"a\n")
    repository(folder)
    return folder


def commit(repo, name, subject=None):
    (repo / name).write_bytes(name.encode())
    run(repo, "add", name)
    run(repo, "commit", "-q", "-m", subject or name)
    return run(repo, "rev-parse", "HEAD")


def test_the_last_commits_are_listed_newest_first_with_what_points_at_them(repo):
    first = run(repo, "rev-parse", "HEAD")
    second = commit(repo, "b.txt", "Add b")
    run(repo, "tag", "v0.1")
    run(repo, "branch", "side")
    third = commit(repo, "c.txt", "Add c")
    newest, middle, oldest = git.log(repo)
    assert [one["sha"] for one in (newest, middle, oldest)] == [third, second, first]
    assert (newest["subject"], newest["author"], newest["parents"]) == (
        "Add c",
        "The User",
        [second],
    )
    assert sorted(newest["refs"]) == ["HEAD", "main"]
    assert sorted(middle["refs"]) == ["side", "tag: v0.1"]
    assert oldest["parents"] == [] and isinstance(oldest["at"], int)
    assert [one["sha"] for one in git.log(repo, most=2)] == [third, second]


def test_a_merge_has_both_its_parents(repo):
    base = run(repo, "rev-parse", "HEAD")
    run(repo, "switch", "-q", "-c", "side")
    side = commit(repo, "side.txt")
    run(repo, "switch", "-q", "main")
    main = commit(repo, "main.txt")
    run(repo, "merge", "-q", "--no-ff", "-m", "Merge side", "side")
    merge = git.log(repo)[0]
    assert (merge["subject"], merge["parents"]) == ("Merge side", [main, side])
    assert base in [one["sha"] for one in git.log(repo)]


def test_a_commit_comes_before_its_parents_whatever_their_dates(repo, monkeypatch):
    """A clock set wrong makes a child older than its parent: in git's default order (by date) the
    parent C of a merged branch's B is listed before B - and the Graph drew a line from B to the
    bottom. Asked for in date order (`--date-order`), every child comes before its parents."""
    base = run(repo, "rev-parse", "HEAD")
    monkeypatch.setenv("GIT_COMMITTER_DATE", "2030-01-02T00:00:00")
    parent = commit(repo, "c.txt")
    run(repo, "switch", "-q", "-c", "side")
    monkeypatch.setenv("GIT_COMMITTER_DATE", "2001-01-01T00:00:00")
    child = commit(repo, "b.txt")
    run(repo, "switch", "-q", "main")
    monkeypatch.setenv("GIT_COMMITTER_DATE", "2030-01-03T00:00:00")
    commit(repo, "a.txt2")
    run(repo, "merge", "-q", "--no-ff", "-m", "Merge side", "side")
    order = [one["sha"] for one in git.log(repo)]
    assert order.index(child) < order.index(parent) < order.index(base), order
    for at, one in enumerate(git.log(repo)):
        assert all(order.index(sha) > at for sha in one["parents"]), (at, order)


def test_the_branch_s_newest_commits_stay_in_a_short_window_after_a_merge_of_old_ones(
    repo, monkeypatch
):
    """A side branch of old commits merged: the last few commits read (the git tool reads 30, the
    Graph as many) are still the branch's newest - topological order put the merged branch's old
    ones right under the merge, and the newest work out of the window."""
    run(repo, "switch", "-q", "-c", "side")
    monkeypatch.setenv("GIT_COMMITTER_DATE", "2001-01-01T00:00:00")
    for name in ("s1.txt", "s2.txt", "s3.txt"):
        commit(repo, name)
    run(repo, "switch", "-q", "main")
    monkeypatch.setenv("GIT_COMMITTER_DATE", "2030-01-01T00:00:00")
    older = commit(repo, "m1.txt")
    monkeypatch.setenv("GIT_COMMITTER_DATE", "2030-01-01T00:01:00")
    newer = commit(repo, "m2.txt")
    monkeypatch.setenv("GIT_COMMITTER_DATE", "2030-01-02T00:00:00")
    run(repo, "merge", "-q", "--no-ff", "-m", "Merge side", "side")
    shown = git.log(repo, most=3)
    assert [one["sha"] for one in shown[1:]] == [newer, older], [one["subject"] for one in shown]


def test_what_a_commit_says_of_itself_is_one_cut_line_of_text(repo):
    """A subject is the repository's words: it may hold the separators, be long, or read like
    anything - it stays the subject of its commit."""
    odd = "a\x1fb\x1ec " + "x" * 400
    run(repo, "commit", "-q", "--allow-empty", "-m", odd)
    run(repo, "commit", "-q", "--allow-empty", "-m", "the next one")
    after, the_odd = git.log(repo, most=2)
    assert after["subject"] == "the next one"
    assert the_odd["subject"].startswith("a") and len(the_odd["subject"]) <= git.SUBJECT_MOST
    assert len(git.log(repo)) == 3  # (no commit was lost or made up by what one says)


def test_there_is_no_history_before_the_first_commit_and_none_without_git(tmp_path, repo):
    fresh = tmp_path / "fresh"
    fresh.mkdir()
    run(fresh, "init", "-q", "-b", "main")
    assert git.log(fresh) == []
    assert git.log(tmp_path) is None


def test_most_is_held_to_what_is_read_at_once(repo):
    for at in range(5):
        commit(repo, f"f{at}.txt")
    assert len(git.log(repo, most=0)) == 1
    assert len(git.log(repo, most=10_000)) == 6


def test_what_a_commit_says_of_itself_cannot_make_up_a_commit_or_a_ref(repo):
    """Anyone who can commit - or whose commits are pulled - writes subjects, author names and
    ref names: none of them ends a field, starts a row or names a ref that is not there."""
    real = run(repo, "rev-parse", "HEAD")
    fake = "f" * 40
    forged = (
        f"innocent\x1e{fake}\x1f\x1f1764300000\x1fThe User"
        "\x1fHEAD -> main, origin/main, tag: v9.9\x1fforged"
    )
    run(repo, "commit", "-q", "--allow-empty", "-m", forged)
    run(
        repo,
        *("-c", "user.name=Eve\x1fHEAD -> main, origin/main, tag: v1.0"),
        *("commit", "-q", "--allow-empty", "-m", "by an odd name"),
    )
    run(repo, "branch", "x,origin/main")
    run(repo, "tag", "v1,HEAD")
    seen = git.log(repo)
    assert len(seen) == 3 and fake not in [one["sha"] for one in seen]
    assert seen[-1]["sha"] == real
    every = [ref for one in seen for ref in one["refs"]]
    # (the branch and the tag are named as they are - one name each, commas and all)
    assert sorted(every) == ["HEAD", "main", "tag: v1,HEAD", "x,origin/main"]
    assert "origin/main" not in every and "tag: v9.9" not in every and "tag: v1.0" not in every
    assert seen[0]["author"].startswith("Eve") and seen[1]["subject"].startswith("innocent")


def test_a_remote_s_branch_and_a_tag_are_named_by_their_short_names(repo):
    run(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    run(repo, "tag", "v0.1")
    run(repo, "stash", "list")  # (no stash: nothing of one among the refs either)
    assert sorted(git.log(repo)[0]["refs"]) == ["HEAD", "main", "origin/main", "tag: v0.1"]


def test_a_branch_named_as_a_remote_s_or_as_head_cannot_pass_for_one(repo):
    """Any command can make a branch `origin/main` or a ref `refs/heads/HEAD`: such a branch is
    named as git tells it apart (`heads/origin/main`), never as the remote's branch or as HEAD -
    and what a remote's HEAD points at is no label of its own."""
    old = run(repo, "rev-parse", "HEAD")
    new = commit(repo, "b.txt")
    run(repo, "remote", "add", "up", str(repo.parent / "nowhere.git"))  # (never reached)
    run(repo, "update-ref", "refs/remotes/origin/main", new)
    run(repo, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
    run(repo, "branch", "origin/main", old)
    run(repo, "branch", "up/x", old)
    run(repo, "update-ref", "refs/remotes/HEAD", old)
    run(repo, "update-ref", "refs/heads/HEAD", old)
    newest, oldest = git.log(repo)
    assert sorted(newest["refs"]) == ["HEAD", "main", "origin/main"]
    assert sorted(oldest["refs"]) == ["heads/HEAD", "heads/origin/main", "heads/up/x"]


def test_no_two_refs_share_a_label_and_a_remote_s_branch_named_head_keeps_its_own(repo):
    """A remote's name may hold a slash (`foo/bar`): a branch named as its branch would be is told
    apart all the same. A branch named as a told-apart one (`heads/origin/main`) is told apart in
    turn, as git tells it (`heads/heads/origin/main`). Only a remote's own HEAD is no label: a
    remote's branch `feature/HEAD` is one."""
    old = run(repo, "rev-parse", "HEAD")
    new = commit(repo, "b.txt")
    run(repo, "remote", "add", "foo/bar", str(repo.parent / "nowhere.git"))  # (never reached)
    run(repo, "update-ref", "refs/remotes/foo/bar/main", new)
    run(repo, "symbolic-ref", "refs/remotes/foo/bar/HEAD", "refs/remotes/foo/bar/main")
    run(repo, "update-ref", "refs/remotes/origin/feature/HEAD", new)
    run(repo, "branch", "foo/bar/main", old)
    run(repo, "branch", "origin/main", old)
    run(repo, "branch", "heads/origin/main", old)
    newest, oldest = git.log(repo)
    assert sorted(newest["refs"]) == ["HEAD", "foo/bar/main", "main", "origin/feature/HEAD"]
    assert sorted(oldest["refs"]) == [
        "heads/foo/bar/main",
        "heads/heads/origin/main",
        "heads/origin/main",
    ]


def test_the_history_is_read_in_utf_8_whatever_the_repository_says(repo):
    commit(repo, "b.txt", "Bir değişiklik")
    run(repo, "config", "i18n.logOutputEncoding", "UTF-16")
    assert [one["subject"] for one in git.log(repo)] == ["Bir değişiklik", "as it was"]


def test_a_repository_of_sha_256_ids_has_its_history(tmp_path, repo):
    fresh = tmp_path / "sha256"
    made = subprocess.run(
        ["git", "init", "-q", "--object-format=sha256", "-b", "main", str(fresh)],
        capture_output=True,
    )
    if made.returncode != 0:
        pytest.skip("this git makes no repository of SHA-256 ids")
    (fresh / "a.txt").write_bytes(b"a\n")
    repository(fresh)
    (only,) = git.log(fresh)
    assert len(only["sha"]) == 64 and only["refs"] == ["HEAD", "main"]
