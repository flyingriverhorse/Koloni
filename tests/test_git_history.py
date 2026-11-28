"""Source Control's history (0.1.11, `app.git.history`): the last commits HEAD holds, read only -
what a commit says of itself shown as one cut line of text. Real git."""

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
