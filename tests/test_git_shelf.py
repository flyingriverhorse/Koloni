"""Source Control's stashes (0.1.11, `app.git.shelf`): what is set aside, setting aside, bringing
back, dropping - a stash named by the commit it is, not by its place in the list. Real git."""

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
    (folder / "b.txt").write_bytes(b"b\n")
    repository(folder)
    return folder


def refused(what, *args, **more) -> str:
    with pytest.raises(git.Refused) as told:
        what(*args, **more)
    return str(told.value)


def test_what_is_set_aside_is_listed_newest_first_and_the_folder_is_clean(repo):
    assert git.stashes(repo) == []
    (repo / "a.txt").write_bytes(b"first\n")
    git.stash_put(repo, "  the first\n one ")
    (repo / "b.txt").write_bytes(b"second\n")
    (repo / "new.txt").write_bytes(b"new\n")
    git.stash_put(repo, untracked=True)
    seen = git.state(repo)
    assert (seen["changed"], seen["untracked"], seen["stashes"]) == ([], [], 2)
    newest, oldest = git.stashes(repo)
    assert (newest["index"], oldest["index"]) == (0, 1)
    assert oldest["message"].endswith("the first one") and newest["message"].startswith(
        "WIP on main"
    )
    assert len(newest["sha"]) == 40 and isinstance(newest["at"], int)
    assert not (repo / "new.txt").exists()


def test_new_files_stay_unless_they_are_asked_for_and_nothing_is_no_stash(repo):
    (repo / "new.txt").write_bytes(b"new\n")
    assert refused(git.stash_put, repo) == git.NOTHING_TO_STASH
    assert (repo / "new.txt").exists() and git.stashes(repo) == []
    git.stash_put(repo, untracked=True)
    assert not (repo / "new.txt").exists()


def test_a_stash_is_brought_back_by_the_commit_it_is_and_popped_it_is_gone(repo):
    (repo / "a.txt").write_bytes(b"first\n")
    git.stash_put(repo, "first")
    (repo / "b.txt").write_bytes(b"second\n")
    git.stash_put(repo, "second")
    first = git.stashes(repo)[1]["sha"]
    git.stash_apply(repo, first)
    assert (repo / "a.txt").read_bytes() == b"first\n" and (repo / "b.txt").read_bytes() == b"b\n"
    assert len(git.stashes(repo)) == 2  # (applied: kept)
    run(repo, "checkout", "--", "a.txt")
    git.stash_apply(repo, first, pop=True)
    assert [one["message"].split(": ")[-1] for one in git.stashes(repo)] == ["second"]
    assert (repo / "a.txt").read_bytes() == b"first\n"


def test_a_stash_named_by_its_place_cannot_be_the_wrong_one(repo):
    """The list moves as stashes come and go: a drop of "the second" after a new one came would
    drop another. By its commit there is one stash it can be, or none."""
    (repo / "a.txt").write_bytes(b"keep me\n")
    git.stash_put(repo, "keep")
    (repo / "b.txt").write_bytes(b"drop me\n")
    git.stash_put(repo, "drop")
    drop = git.stashes(repo)[0]["sha"]
    (repo / "a.txt").write_bytes(b"a newer one\n")
    git.stash_put(repo, "newer")  # (the list moved: "drop" is the second now)
    git.stash_drop(repo, drop)
    assert [one["message"].split(": ")[-1] for one in git.stashes(repo)] == ["newer", "keep"]
    assert refused(git.stash_drop, repo, drop) == git.NO_SUCH_STASH
    assert refused(git.stash_apply, repo, "0" * 40) == git.NO_SUCH_STASH
    for odd in ("", "stash@{0}", "--all", "-q"):
        assert refused(git.stash_drop, repo, odd) == git.NO_SUCH_STASH
    assert len(git.stashes(repo)) == 2


def test_a_stash_that_meets_a_conflict_says_so_and_is_kept(repo):
    (repo / "a.txt").write_bytes(b"set aside\n")
    git.stash_put(repo, "mine")
    (repo / "a.txt").write_bytes(b"committed meanwhile\n")
    run(repo, "commit", "-q", "-am", "meanwhile")
    said = refused(git.stash_apply, repo, git.stashes(repo)[0]["sha"], pop=True)
    assert said.startswith(git.PARTLY_BACK)  # (said as it is: part of it is in the folder)
    assert len(git.stashes(repo)) == 1  # (a pop that met a conflict keeps the stash)
    assert [one["path"] for one in git.state(repo)["conflicted"]] == ["a.txt"]


def test_a_message_that_reads_like_an_option_is_a_message(repo):
    (repo / "a.txt").write_bytes(b"x\n")
    git.stash_put(repo, "--all --keep-index")
    (only,) = git.stashes(repo)
    assert only["message"].endswith("--all --keep-index")
    assert (repo / "a.txt").read_bytes() == b"a\n"


def test_a_folder_that_is_no_repository_has_no_stashes(tmp_path):
    assert git.stashes(tmp_path) is None


def test_a_stash_is_brought_back_by_its_commit_whatever_came_meanwhile(repo, monkeypatch):
    """Between the look and the deed another stash came: the one asked for is the one that
    comes back, not the one that now stands in its place."""
    (repo / "a.txt").write_bytes(b"the one asked for\n")
    git.stash_put(repo, "asked for")
    asked = git.stashes(repo)[0]["sha"]
    nth = git._nth

    def meanwhile(project, exe, sha):
        found = nth(project, exe, sha)
        (repo / "b.txt").write_bytes(b"another, meanwhile\n")
        run(repo, "stash", "push", "-q", "-m", "came meanwhile")
        return found

    monkeypatch.setattr(git, "_nth", meanwhile)
    git.stash_apply(repo, asked)
    assert (repo / "a.txt").read_bytes() == b"the one asked for\n"
    assert (repo / "b.txt").read_bytes() == b"b\n"


def test_a_drop_that_hit_another_stash_puts_it_back_and_is_refused(repo, monkeypatch):
    """git drops by place: where a stash came in the moment between, what was dropped is held
    against what was asked for - another one is stored back, and nothing is lost."""
    (repo / "a.txt").write_bytes(b"to drop\n")
    git.stash_put(repo, "to drop")
    asked = git.stashes(repo)[0]["sha"]
    nth = git._nth

    def meanwhile(project, exe, sha):
        found = nth(project, exe, sha)
        (repo / "b.txt").write_bytes(b"came meanwhile\n")
        run(repo, "stash", "push", "-q", "-m", "came meanwhile")
        return found  # (the place it had: another stash stands there now)

    monkeypatch.setattr(git, "_nth", meanwhile)
    assert refused(git.stash_drop, repo, asked) == git.NO_SUCH_STASH
    monkeypatch.setattr(git, "_nth", nth)
    held = git.stashes(repo)
    assert asked in [one["sha"] for one in held] and len(held) == 2
    newer = next(one["sha"] for one in held if one["sha"] != asked)
    git.stash_apply(repo, newer)
    assert (repo / "b.txt").read_bytes() == b"came meanwhile\n"


def test_what_is_said_of_a_stash_is_one_cut_line(repo):
    (repo / "a.txt").write_bytes(b"x\n")
    git.stash_put(repo, "y" * 180)
    (only,) = git.stashes(repo)
    assert len(only["message"]) <= git.STASH_MESSAGE and "\n" not in only["message"]
