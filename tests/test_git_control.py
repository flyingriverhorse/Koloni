"""Source Control's engine (0.1.11, `app.git.control`): the repository as the bar shows it, stage
and unstage, a discard KOLONİ can bring back, the user's own commit and its undo, who the user is
to git. Every repository here is made by the test, in its own folder, with real git."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from app import git
from app.workspace import copies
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
    (folder / "src").mkdir(parents=True)
    (folder / "a.txt").write_bytes(b"a\n")
    (folder / "gone.txt").write_bytes(b"gone\n")
    (folder / "src" / "keep.txt").write_bytes(b"keep\n")
    repository(folder)
    return folder


@pytest.fixture
def origin(repo, tmp_path):
    """A bare origin the repository's `main` is pushed to and follows."""
    bare = tmp_path / "origin.git"
    run(tmp_path, "init", "-q", "--bare", "-b", "main", str(bare))
    run(repo, "remote", "add", "origin", str(bare))
    run(repo, "push", "-q", "-u", "origin", "main")
    return bare


def paths(entries):
    return [(one["path"], one["letter"]) for one in entries]


def refused(what, *args, **more) -> str:
    with pytest.raises(git.Refused) as told:
        what(*args, **more)
    return str(told.value)


# --- what the bar shows ----------------------------------------------------------------------


def test_a_clean_repository_is_its_branch_and_nothing_else(repo):
    seen = git.state(repo)
    assert seen == {
        "branch": "main",
        "detached": False,
        "born": True,
        "head": run(repo, "rev-parse", "HEAD"),
        "upstream": None,
        "ahead": None,
        "behind": None,
        "stashes": 0,
        "staged": [],
        "changed": [],
        "untracked": [],
        "conflicted": [],
        "under_way": None,
        "merge_message": None,
        "identity": {"name": "The User", "email": "user@example.com"},
        "remotes": False,
        "remote": None,
        "pulls_from": None,
        "upstream_here": False,
        "there": None,
    }


def test_a_repository_has_a_remote_once_git_lists_one(repo, tmp_path):
    """Where `git remote` lists none, a branch has nowhere to be published (the bar offers no
    Publish there); a remote added - reached or not - is one."""
    assert git.state(repo)["remotes"] is False
    run(repo, "remote", "add", "origin", str(tmp_path / "nowhere.git"))
    assert git.state(repo)["remotes"] is True


@pytest.mark.parametrize(
    ("name", "address", "called"),
    [
        ("origin", "https://github.com/someone/thing.git", "GitHub"),
        ("origin", "git@github.com:someone/thing.git", "GitHub"),
        ("origin", "https://evilgithub.com/someone/thing.git", "origin"),
        ("work", "ssh://git@example.com/github.com/thing.git", "work"),
    ],
)
def test_the_remote_is_called_github_only_where_its_address_is_github_s(
    repo, name, address, called
):
    run(repo, "remote", "add", name, address)
    assert git.state(repo)["remote"] == called


def test_the_remote_named_is_the_one_the_branch_follows(repo, origin):
    """Two remotes, the branch on the one that is not origin: that one is named (a remote's name
    may hold a slash)."""
    run(repo, "remote", "set-url", "origin", "https://github.com/someone/thing.git")
    assert git.state(repo)["remote"] == "GitHub"
    run(repo, "remote", "add", "team/shared", str(origin))
    run(repo, "push", "-q", "-u", "team/shared", "main")
    assert git.state(repo)["remote"] == "team/shared"


def test_the_remote_is_called_by_where_a_push_goes(repo):
    run(repo, "remote", "add", "origin", "https://github.com/someone/thing.git")
    run(
        repo,
        "remote",
        "set-url",
        "--push",
        "origin",
        "https://user:hunter2@elsewhere.test/thing.git",
    )
    seen = git.state(repo)
    assert seen["remote"] == "origin"
    assert "hunter2" not in str(seen) and "elsewhere.test" not in str(seen)
    run(repo, "remote", "set-url", "--push", "origin", "git@github.com:someone/thing.git")
    assert git.state(repo)["remote"] == "GitHub"
    # (two addresses, one of them elsewhere: not GitHub's alone)
    run(repo, "remote", "set-url", "--add", "--push", "origin", "https://example.com/thing.git")
    assert git.state(repo)["remote"] == "origin"


def test_a_branch_that_follows_one_of_this_repository_is_on_no_remote(repo, origin):
    run(repo, "switch", "-q", "-c", "side", "--track", "main")
    seen = git.state(repo)
    assert (seen["upstream"], seen["remote"], seen["upstream_here"]) == ("main", None, True)
    assert (seen["remotes"], seen["ahead"]) == (True, 0)


def test_a_local_branch_called_as_a_remote_s_is_none_of_the_remote(repo, origin):
    run(repo, "branch", "origin/x")
    run(repo, "switch", "-q", "-c", "side", "main")
    run(repo, "branch", "--set-upstream-to=refs/heads/origin/x")
    seen = git.state(repo)
    assert (seen["upstream"], seen["remote"], seen["upstream_here"]) == ("origin/x", None, True)


@pytest.mark.parametrize("key", ["remote.pushDefault", "branch.main.pushRemote"])
def test_the_remote_set_for_pushes_is_the_one_named_as_a_push_goes_to_it(repo, origin, key):
    run(repo, "remote", "add", "fork", "https://github.com/me/thing.git")
    run(repo, "config", key, "fork")
    seen = git.state(repo)
    assert (seen["remote"], seen["pulls_from"]) == ("fork", "origin")
    assert git.target(repo)["remote"] == "fork"
    # (set to the one it follows: no other; to an address: that is shown to nobody)
    run(repo, "config", key, "origin")
    seen = git.state(repo)
    assert (seen["remote"], seen["pulls_from"]) == ("origin", None)
    run(repo, "config", key, "https://user:hunter2@elsewhere.test/thing.git")
    assert "hunter2" not in str(git.state(repo))


def test_a_remote_s_name_that_is_not_read_in_time_takes_nothing_else_with_it(
    repo, origin, monkeypatch
):
    said = git._said

    def spent(*args, **more):
        if "get-url" in args:
            raise git.Refused("git did not answer")
        return said(*args, **more)

    monkeypatch.setattr(git, "_said", spent)
    seen = git.state(repo)
    assert (seen["upstream"], seen["remote"], seen["upstream_here"]) == ("origin/main", None, False)


def test_each_change_is_in_the_list_it_belongs_to_and_one_staged_then_changed_is_in_both(repo):
    (repo / "a.txt").write_bytes(b"staged\n")
    run(repo, "add", "a.txt")
    (repo / "a.txt").write_bytes(b"staged, then changed\n")
    (repo / "gone.txt").unlink()
    (repo / "new.txt").write_bytes(b"new\n")
    (repo / "added.txt").write_bytes(b"added\n")
    run(repo, "add", "added.txt")
    run(repo, "mv", "src/keep.txt", "src/kept.txt")
    seen = git.state(repo)
    assert paths(seen["staged"]) == [("a.txt", "M"), ("added.txt", "A"), ("src/kept.txt", "R")]
    assert paths(seen["changed"]) == [("a.txt", "M"), ("gone.txt", "D")]
    assert paths(seen["untracked"]) == [("new.txt", "?")]
    (renamed,) = [one for one in seen["staged"] if one["letter"] == "R"]
    assert renamed["from"] == "src/keep.txt"


def test_a_secret_is_marked_and_what_is_koloni_s_own_is_not_listed(repo):
    (repo / ".env").write_bytes(b"TOKEN=made-up\n")
    (repo / ".koloni" / "worktrees" / "abc").mkdir(parents=True)
    (repo / ".koloni" / "worktrees" / "abc" / "x.txt").write_bytes(b"x\n")
    (repo / "plain.txt").write_bytes(b"plain\n")
    seen = git.state(repo)
    assert {one["path"]: one["secret"] for one in seen["untracked"]} == {
        ".env": True,
        "plain.txt": False,
    }


def test_a_name_with_spaces_and_letters_of_another_alphabet_is_one_path(repo):
    (repo / "çok güzel dosya.txt").write_bytes(b"x\n")
    (repo / "a b").mkdir()
    (repo / "a b" / "c d.txt").write_bytes(b"x\n")
    assert paths(git.state(repo)["untracked"]) == [
        ("a b/c d.txt", "?"),
        ("çok güzel dosya.txt", "?"),
    ]
    git.stage(repo, ["çok güzel dosya.txt", "a b/c d.txt"])
    assert paths(git.state(repo)["staged"]) == [("a b/c d.txt", "A"), ("çok güzel dosya.txt", "A")]


def test_ahead_and_behind_are_what_git_knows_of_the_upstream(repo, origin):
    assert (git.state(repo)["upstream"], git.state(repo)["ahead"]) == ("origin/main", 0)
    (repo / "a.txt").write_bytes(b"more\n")
    run(repo, "commit", "-q", "-am", "one ahead")
    seen = git.state(repo)
    assert (seen["ahead"], seen["behind"]) == (1, 0)
    run(repo, "reset", "-q", "--hard", "HEAD~1")
    run(repo, "update-ref", "refs/remotes/origin/main", run(repo, "rev-parse", "HEAD@{1}"))
    seen = git.state(repo)
    assert (seen["ahead"], seen["behind"]) == (0, 1)


def test_a_head_on_no_branch_is_detached_and_stashes_are_counted(repo):
    (repo / "a.txt").write_bytes(b"to stash\n")
    run(repo, "stash", "-q")
    run(repo, "checkout", "-q", "--detach")
    seen = git.state(repo)
    assert (seen["branch"], seen["detached"], seen["stashes"]) == (None, True, 1)
    # (a git before 2.35 does not say them: unknown, not none)
    assert git._parsed("# branch.head main\0")["stashes"] is None


def test_a_merge_that_met_a_conflict_is_under_way_and_its_file_is_conflicted(repo):
    run(repo, "switch", "-q", "-c", "other")
    (repo / "a.txt").write_bytes(b"theirs\n")
    run(repo, "commit", "-q", "-am", "theirs")
    run(repo, "switch", "-q", "main")
    (repo / "a.txt").write_bytes(b"ours\n")
    run(repo, "commit", "-q", "-am", "ours")
    met = subprocess.run(["git", "merge", "other"], cwd=repo, capture_output=True)
    assert met.returncode != 0
    seen = git.state(repo)
    assert (seen["under_way"], paths(seen["conflicted"])) == ("a merge", [("a.txt", "U")])
    assert (seen["staged"], seen["changed"]) == ([], [])
    # git's own message for it, without the comment that lists the files
    # (some gits say "into main" too)
    ready = (repo / ".git" / "MERGE_MSG").read_text()
    assert "a.txt" in ready and ready.startswith("Merge branch 'other'")
    assert seen["merge_message"] == ready.splitlines()[0]


def test_a_folder_that_is_no_repository_shows_none(tmp_path):
    assert git.state(tmp_path) is None


# --- a path is a path -----------------------------------------------------------------------

NO_PATHS = ["", "..", "../out.txt", "a/../../out.txt", "/etc/passwd", "a\0b", "a\nb.txt"]
if sys.platform == "win32":  # (what Windows would open as something else)
    NO_PATHS += ["C:/x.txt", "NUL", "src/con.txt", "a.txt.", "a.txt ", "a.txt::$DATA"]


@pytest.mark.parametrize("rel", NO_PATHS)
def test_what_is_no_path_of_the_project_is_refused_everywhere(repo, rel):
    for what in (git.stage, git.unstage, git.thrown):
        assert refused(what, repo, [rel]).startswith(git.NOT_A_PATH)
    assert refused(git.put_back, repo, rel, b"x", 0, None).startswith(git.NOT_A_PATH)
    assert git.state(repo)["staged"] == []


def test_a_file_named_like_an_option_is_a_file(repo):
    (repo / "--force").write_bytes(b"x\n")
    (repo / "-n").write_bytes(b"x\n")
    git.stage(repo, ["--force", "-n"])
    assert paths(git.state(repo)["staged"]) == [("--force", "A"), ("-n", "A")]
    git.unstage(repo, ["--force"])
    assert paths(git.state(repo)["staged"]) == [("-n", "A")]
    git.discard(repo, git.thrown(repo, ["--force"]), repo.parent / "no-hooks")
    assert not (repo / "--force").exists()


def test_a_name_that_reads_like_a_pattern_is_one_file_not_those_it_would_match(repo):
    for name in ("b.txt", "[ab].txt"):
        (repo / name).write_bytes(b"new\n")
    (repo / "a.txt").write_bytes(b"changed\n")
    git.stage(repo, ["[ab].txt"])
    assert paths(git.state(repo)["staged"]) == [("[ab].txt", "A")]
    git.unstage(repo, ["[ab].txt"])
    (one,) = throw(repo, ["[ab].txt"])
    assert one["gone"] and not (repo / "[ab].txt").exists()
    assert (repo / "a.txt").read_bytes() == b"changed\n"
    assert (repo / "b.txt").read_bytes() == b"new\n"


# --- one file's diff -------------------------------------------------------------------------


def test_a_diff_is_what_is_staged_or_what_is_not_yet(repo):
    (repo / "a.txt").write_bytes(b"staged\n")
    run(repo, "add", "a.txt")
    (repo / "a.txt").write_bytes(b"staged\nand more\n")
    staged = git.diff(repo, "a.txt", "staged")
    worktree = git.diff(repo, "a.txt", "worktree")
    head = git.diff(repo, "a.txt")
    assert "-a\n+staged\n" in staged and "and more" not in staged
    assert " staged\n+and more\n" in worktree and "-a\n" not in worktree
    assert "-a\n+staged\n+and more\n" in head


def test_a_file_taken_out_of_the_index_and_still_in_the_folder_is_all_added_on_its_new_side(repo):
    """`git rm --cached`: staged as deleted, and new in the folder - its Changes row's diff is the
    whole file added (not HEAD's file, which the folder side does not compare with). A tracked
    file deleted only in the folder still diffs as deleted."""
    from app.workspace import project_files

    run(repo, "rm", "-q", "--cached", "a.txt")
    seen = git.state(repo)
    assert ("a.txt", "D") in paths(seen["staged"]) and ("a.txt", "?") in paths(seen["untracked"])
    assert git.diff(repo, "a.txt", "worktree") is None
    added = project_files.diff_of(str(repo), "a.txt", "worktree")["diff"].splitlines()
    assert "+a" in added and "-a" not in added
    run(repo, "add", "a.txt")
    (repo / "a.txt").unlink()
    assert "-a\n" in git.diff(repo, "a.txt", "worktree")


def test_a_filter_driver_s_name_is_read_whole_and_a_settings_error_is_no_none(repo, monkeypatch):
    """`git config -z`: a driver whose name holds a line-like character (a form feed) is found, and
    turned off for a look; git failing to read its settings (not its "none") refuses."""
    run(repo, "config", "--global", "filter.a\fb.clean", "cat")
    (repo / ".gitattributes").write_bytes(b"x.txt filter=a\x0cb\n")
    (repo / "x.txt").write_text("x\n")
    assert git.staging_filters(repo, ["x.txt"]) == ["a\fb"]
    exe, _folder = git.repository(repo)
    assert "filter.a\fb.clean" in git._no_filters(repo, exe, 15.0).values()
    real = git._in
    monkeypatch.setattr(
        git, "_in", lambda *a, **k: (3, b"", b"bad config") if "config" in a else real(*a, **k)
    )
    with pytest.raises(git.Refused, match="filter settings could not be read"):
        git._no_filters(repo, exe, 15.0)


def test_an_untracked_file_has_no_diff_on_either_side(repo):
    (repo / "new.txt").write_bytes(b"new\n")
    assert git.diff(repo, "new.txt", "worktree") is None
    assert git.diff(repo, "new.txt", "staged") is None


# --- stage and unstage -----------------------------------------------------------------------


def test_stage_takes_a_change_a_new_file_and_a_deletion(repo):
    (repo / "a.txt").write_bytes(b"changed\n")
    (repo / "new.txt").write_bytes(b"new\n")
    (repo / "gone.txt").unlink()
    assert git.stage(repo, ["a.txt", "new.txt", "gone.txt"]) == []
    seen = git.state(repo)
    assert paths(seen["staged"]) == [("a.txt", "M"), ("gone.txt", "D"), ("new.txt", "A")]
    assert (seen["changed"], seen["untracked"]) == ([], [])


def test_a_secret_is_left_out_of_a_stage_until_the_user_was_asked(repo):
    (repo / ".env").write_bytes(b"TOKEN=made-up\n")
    (repo / "new.txt").write_bytes(b"new\n")
    assert git.stage(repo, [".env", "new.txt"]) == [".env"]
    assert paths(git.state(repo)["staged"]) == [("new.txt", "A")]
    assert git.stage(repo, [".env"], secrets_too=True) == []
    assert paths(git.state(repo)["staged"]) == [(".env", "A"), ("new.txt", "A")]


def test_a_folder_is_not_staged_as_one_so_no_secret_in_it_goes_along(repo):
    (repo / "src" / ".env").write_bytes(b"TOKEN=made-up\n")
    (repo / "src" / "new.txt").write_bytes(b"new\n")
    for folder in ("src", "src/", "."):
        refused(git.stage, repo, [folder])
    assert refused(git.stage, repo, ["src"]) == f"{git.NOT_LISTED}: src"
    assert git.state(repo)["staged"] == []


def test_what_the_repository_does_not_list_is_not_staged_unstaged_or_discarded(repo):
    (repo / "new.txt").write_bytes(b"new\n")
    assert refused(git.stage, repo, ["new.txt", "not-there.txt", "a.txt"]) == (
        f"{git.NOT_LISTED}: not-there.txt, a.txt"
    )
    assert git.state(repo)["staged"] == []  # (not the one that could have been staged either)
    assert refused(git.unstage, repo, ["new.txt"]) == f"{git.NOT_LISTED}: new.txt"
    assert refused(git.thrown, repo, ["a.txt"]) == "nothing unstaged to discard in 'a.txt'"


def test_a_file_in_conflict_is_resolved_by_staging_it(repo):
    run(repo, "switch", "-q", "-c", "other")
    (repo / "a.txt").write_bytes(b"theirs\n")
    run(repo, "commit", "-q", "-am", "theirs")
    run(repo, "switch", "-q", "main")
    (repo / "a.txt").write_bytes(b"ours\n")
    run(repo, "commit", "-q", "-am", "ours")
    assert subprocess.run(["git", "merge", "other"], cwd=repo, capture_output=True).returncode
    (repo / "a.txt").write_bytes(b"both\n")
    git.stage(repo, ["a.txt"])
    seen = git.state(repo)
    assert (seen["conflicted"], paths(seen["staged"])) == ([], [("a.txt", "M")])
    git.commit_own(repo, "Merge other")
    assert git.state(repo)["under_way"] is None
    assert len(run(repo, "rev-list", "--parents", "-n", "1", "HEAD").split()) == 3


def test_unstage_leaves_the_folder_s_file_as_it_is(repo):
    (repo / "a.txt").write_bytes(b"changed\n")
    git.stage(repo, ["a.txt"])
    git.unstage(repo, ["a.txt"])
    seen = git.state(repo)
    assert (seen["staged"], paths(seen["changed"])) == ([], [("a.txt", "M")])
    assert (repo / "a.txt").read_bytes() == b"changed\n"


def test_a_renamed_file_is_unstaged_by_both_its_names(repo):
    run(repo, "mv", "src/keep.txt", "src/kept.txt")
    git.unstage(repo, ["src/kept.txt", "src/keep.txt"])
    seen = git.state(repo)
    assert (seen["staged"], paths(seen["changed"]), paths(seen["untracked"])) == (
        [],
        [("src/keep.txt", "D")],
        [("src/kept.txt", "?")],
    )


def test_unstage_works_before_the_first_commit(tmp_path, repo):
    fresh = tmp_path / "fresh"
    fresh.mkdir()
    run(fresh, "init", "-q", "-b", "main")
    (fresh / "one.txt").write_bytes(b"one\n")
    git.stage(fresh, ["one.txt"])
    assert paths(git.state(fresh)["staged"]) == [("one.txt", "A")]
    git.unstage(fresh, ["one.txt"])
    seen = git.state(fresh)
    assert (seen["staged"], paths(seen["untracked"])) == ([], [("one.txt", "?")])


# --- discard, and bringing it back -----------------------------------------------------------


def throw(repo, names, for_good=False):
    return git.discard(repo, git.thrown(repo, names, for_good), repo.parent / "no-hooks")


def back(repo, one):
    git.put_back(repo, one["path"], one["content"], one["mode"], one["left"])


def link(target, at) -> None:
    """A link to a folder: a symbolic link, or - Windows, where making one is a privilege - a
    junction."""
    try:
        os.symlink(target, at, target_is_directory=True)
    except OSError:
        if sys.platform != "win32":
            raise
        import _winapi

        _winapi.CreateJunction(str(target), str(at))


def test_a_discarded_change_goes_back_to_head_and_can_be_brought_back(repo):
    (repo / "a.txt").write_bytes(b"my work\n")
    records = git.thrown(repo, ["a.txt"])
    (one,) = records
    assert (one["path"], one["kind"], one["content"], one["kept"], one["gone"]) == (
        "a.txt",
        "changed",
        b"my work\n",
        True,
        False,
    )
    assert (repo / "a.txt").read_bytes() == b"my work\n"  # (read, and nothing touched)
    assert git.discard(repo, records, repo.parent / "no-hooks") is records and one["gone"]
    assert (repo / "a.txt").read_bytes() == b"a\n"
    assert git.state(repo)["changed"] == []
    back(repo, one)
    assert (repo / "a.txt").read_bytes() == b"my work\n"


def test_a_discard_goes_back_to_what_is_staged_not_to_head(repo):
    (repo / "a.txt").write_bytes(b"staged\n")
    git.stage(repo, ["a.txt"])
    (repo / "a.txt").write_bytes(b"staged, then more\n")
    throw(repo, ["a.txt"])
    assert (repo / "a.txt").read_bytes() == b"staged\n"
    assert paths(git.state(repo)["staged"]) == [("a.txt", "M")]


def test_a_discarded_deletion_is_the_file_again_and_undone_it_is_gone_again(repo):
    (repo / "gone.txt").unlink()
    (one,) = throw(repo, ["gone.txt"])
    assert (one["kind"], one["content"], one["kept"], one["gone"]) == ("deleted", None, True, True)
    assert (repo / "gone.txt").read_bytes() == b"gone\n"
    back(repo, one)
    assert not (repo / "gone.txt").exists()


def test_a_discarded_new_file_is_deleted_and_can_be_brought_back(repo):
    (repo / "deep" / "er").mkdir(parents=True)
    (repo / "deep" / "er" / "new.txt").write_bytes(b"new\n")
    (one,) = throw(repo, ["deep/er/new.txt"])
    assert (one["kind"], one["gone"], one["left"]) == ("untracked", True, None)
    assert not (repo / "deep" / "er" / "new.txt").exists()
    back(repo, one)
    assert (repo / "deep" / "er" / "new.txt").read_bytes() == b"new\n"


def test_a_file_written_since_the_discard_is_not_written_over(repo):
    (repo / "a.txt").write_bytes(b"my work\n")
    (one,) = throw(repo, ["a.txt"])
    (repo / "a.txt").write_bytes(b"something newer\n")
    assert refused(back, repo, one) == git.CHANGED_SINCE
    assert (repo / "a.txt").read_bytes() == b"something newer\n"
    (repo / "new.txt").write_bytes(b"new\n")
    (new,) = throw(repo, ["new.txt"])
    (repo / "new.txt").write_bytes(b"another one of that name\n")
    assert refused(back, repo, new) == git.CHANGED_SINCE


def test_a_file_written_between_the_read_and_the_discard_stays(repo):
    """What was kept is no longer what would be thrown away: nothing is, for that file."""
    (repo / "a.txt").write_bytes(b"my work\n")
    (repo / "new.txt").write_bytes(b"new\n")
    (repo / "gone.txt").unlink()
    records = git.thrown(repo, ["a.txt", "new.txt", "gone.txt"])
    (repo / "a.txt").write_bytes(b"my work, and a line more\n")
    (repo / "new.txt").write_bytes(b"new, and more\n")
    git.discard(repo, records, repo.parent / "no-hooks")
    assert [(one["path"], one["gone"]) for one in records] == [
        ("a.txt", False),
        ("new.txt", False),
        ("gone.txt", True),
    ]
    assert (repo / "a.txt").read_bytes() == b"my work, and a line more\n"
    assert (repo / "new.txt").read_bytes() == b"new, and more\n"


def test_a_file_git_will_not_let_go_stays_and_the_others_go(repo, monkeypatch):
    (repo / "a.txt").write_bytes(b"my work\n")
    (repo / "gone.txt").write_bytes(b"changed too\n")
    done = git._done

    def held(project, found, what, names, *args):
        if what == "restore" and "a.txt" in names:
            raise git.Refused("git restore failed: a.txt is held open")
        return done(project, found, what, names, *args)

    monkeypatch.setattr(git, "_done", held)
    records = throw(repo, ["a.txt", "gone.txt"])
    assert [(one["path"], one["gone"]) for one in records] == [("a.txt", False), ("gone.txt", True)]
    assert (repo / "a.txt").read_bytes() == b"my work\n"
    assert (repo / "gone.txt").read_bytes() == b"gone\n"


def test_what_cannot_be_kept_is_not_discarded_until_the_user_was_asked(repo, monkeypatch):
    monkeypatch.setattr(git, "DISCARD_MOST", 8)
    (repo / "a.txt").write_bytes(b"more than eight bytes\n")
    (repo / ".env").write_bytes(b"T=1\n")
    (repo / "gone.txt").write_bytes(b"small\n")
    said = refused(git.thrown, repo, ["a.txt", ".env", "gone.txt"])
    assert said == f"{git.NOT_KEPT}: a.txt, .env"
    records = throw(repo, ["a.txt", ".env", "gone.txt"], for_good=True)
    assert [(one["path"], one["kept"], one["content"], one["gone"]) for one in records] == [
        ("a.txt", False, None, True),
        (".env", False, None, True),
        ("gone.txt", True, b"small\n", True),
    ]
    assert (repo / "a.txt").read_bytes() == b"a\n"
    assert not (repo / ".env").exists()


def test_a_file_with_another_name_is_not_kept_nor_written_into(repo, tmp_path):
    """A hard link: its other name may be a key anywhere - KOLONİ keeps no copy of it, and
    brings nothing back into one."""
    (tmp_path / "elsewhere.key").write_bytes(b"made-up key\n")
    try:
        os.link(tmp_path / "elsewhere.key", repo / "new.txt")
    except OSError:
        pytest.skip("no hard links here")
    assert refused(git.thrown, repo, ["new.txt"]) == f"{git.NOT_KEPT}: new.txt"
    (one,) = git.thrown(repo, ["new.txt"], for_good=True)
    assert (one["kept"], one["content"]) == (False, None)
    sha = git._sha(repo / "new.txt")
    assert refused(git.put_back, repo, "new.txt", b"over it\n", 0, sha) == git.CHANGED_SINCE
    assert (tmp_path / "elsewhere.key").read_bytes() == b"made-up key\n"


def test_one_path_with_nothing_to_discard_refuses_them_all_before_anything_is_touched(repo):
    (repo / "a.txt").write_bytes(b"my work\n")
    (repo / "new.txt").write_bytes(b"new\n")
    said = refused(git.thrown, repo, ["a.txt", "new.txt", "src/keep.txt"])
    assert said == "nothing unstaged to discard in 'src/keep.txt'"
    assert (repo / "a.txt").read_bytes() == b"my work\n"
    assert (repo / "new.txt").exists()


def test_a_path_named_twice_is_discarded_once(repo):
    (repo / "a.txt").write_bytes(b"my work\n")
    assert [one["path"] for one in throw(repo, ["a.txt", "a.txt"])] == ["a.txt"]


def test_a_folder_of_new_files_is_not_one_discard(repo):
    (repo / "fresh").mkdir()
    (repo / "fresh" / "one.txt").write_bytes(b"one\n")
    assert refused(git.thrown, repo, ["fresh"]) == "nothing unstaged to discard in 'fresh'"
    assert (repo / "fresh" / "one.txt").exists()


def test_nothing_is_brought_back_through_a_link_out_of_the_project(repo, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "theirs.txt").write_bytes(b"not the project's\n")
    link(outside, repo / "way-out")
    theirs = git._sha(outside / "theirs.txt")
    for rel, left in (("way-out/theirs.txt", theirs), ("way-out/new.txt", None)):
        assert "goes through, a link" in refused(git.put_back, repo, rel, b"x", 0, left)
    assert (outside / "theirs.txt").read_bytes() == b"not the project's\n"
    assert not (outside / "new.txt").exists()


def test_nothing_is_brought_back_into_a_link_that_stands_where_the_file_was(repo, tmp_path):
    """A link put at the path after the discard, leading to a file that is not there yet:
    writing through it would make that file, outside the project."""
    try:
        os.symlink(tmp_path / "outside.txt", repo / "new.txt")
    except OSError:
        pytest.skip("this user may not make links to files here")
    said = refused(git.put_back, repo, "new.txt", b"x", 0, None)
    assert "is, or goes through, a link" in said
    assert not (tmp_path / "outside.txt").exists()


def test_a_new_link_is_discarded_as_a_link_and_what_it_leads_to_stays(repo, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "theirs.txt").write_bytes(b"not the project's\n")
    try:
        os.symlink(outside / "theirs.txt", repo / "new-link")
    except OSError:
        pytest.skip("this user may not make links to files here")
    (one,) = throw(repo, ["new-link"], for_good=True)
    assert (one["kept"], one["content"], one["gone"]) == (False, None, True)
    assert not (repo / "new-link").is_symlink()
    assert (outside / "theirs.txt").read_bytes() == b"not the project's\n"


@pytest.mark.skipif(sys.platform == "win32", reason="a file's mode is the folder's on Windows")
def test_a_file_brought_back_has_the_mode_it_had(repo):
    (repo / "run.sh").write_bytes(b"#!/bin/sh\n")
    (repo / "run.sh").chmod(0o755)
    (one,) = throw(repo, ["run.sh"])
    back(repo, one)
    assert (repo / "run.sh").stat().st_mode & 0o777 == 0o755


# --- what the independent review of the engine found (28 Nov) -------------------------------


def test_a_file_git_wrote_and_then_failed_on_is_gone_and_its_record_says_so(repo, monkeypatch):
    """git may write the file and fail afterwards (a hook, a filter): what it says is not what
    happened. The record goes by the file - gone, and what stands there - so it is kept."""
    (repo / "a.txt").write_bytes(b"my work\n")
    done = git._done

    def late(project, found, what, names, *args):
        done(project, found, what, names, *args)
        if what == "restore":
            raise git.Refused("git restore failed: a hook said no")

    monkeypatch.setattr(git, "_done", late)
    (one,) = throw(repo, ["a.txt"])
    assert (repo / "a.txt").read_bytes() == b"a\n"
    assert (one["gone"], one["left"]) == (True, git._sha(repo / "a.txt"))
    back(repo, one)
    assert (repo / "a.txt").read_bytes() == b"my work\n"


def test_an_error_in_the_middle_of_a_discard_leaves_every_record_saying_how_its_file_stands(
    repo, monkeypatch
):
    (repo / "a.txt").write_bytes(b"my work\n")
    (repo / "new.txt").write_bytes(b"new\n")
    restored = git._restored

    def breaks(project, found, names, hooks):
        restored(project, found, names, hooks)
        raise RuntimeError("the disk went away")

    monkeypatch.setattr(git, "_restored", breaks)
    records = git.thrown(repo, ["a.txt", "new.txt"])
    with pytest.raises(RuntimeError):
        git.discard(repo, records, repo.parent / "no-hooks")
    assert [(one["path"], one["gone"], one["left"] != git.PENDING) for one in records] == [
        ("a.txt", True, True),  # (restored before the error: its record is to stay)
        ("new.txt", False, True),  # (never reached: still there)
    ]
    assert (repo / "new.txt").read_bytes() == b"new\n"


def test_a_discard_refused_before_anything_was_tried_leaves_no_record_pending(repo, monkeypatch):
    (repo / "a.txt").write_bytes(b"my work\n")
    records = git.thrown(repo, ["a.txt"])
    monkeypatch.setattr(git, "find", lambda: None)  # (git is gone meanwhile)
    assert refused(git.discard, repo, records, repo.parent / "no-hooks") == git.NOT_FOUND
    assert [(one["gone"], one["left"] == git.PENDING) for one in records] == [(False, False)]
    assert (repo / "a.txt").read_bytes() == b"my work\n"


def test_a_discard_runs_no_hook_of_the_repository(repo):
    hook = repo / ".git" / "hooks" / "post-checkout"
    hook.parent.mkdir(exist_ok=True)
    hook.write_bytes(b"#!/bin/sh\necho ran > hook-ran.txt\nexit 1\n")
    hook.chmod(0o755)
    (repo / "a.txt").write_bytes(b"my work\n")
    (one,) = throw(repo, ["a.txt"])
    assert one["gone"] and (repo / "a.txt").read_bytes() == b"a\n"
    assert not (repo / "hook-ran.txt").exists()
    assert list((repo.parent / "no-hooks").iterdir()) == []  # (its empty folder is gone)
    assert "hookspath" not in (repo / ".git" / "config").read_text().lower()


def test_of_one_request_what_is_past_what_is_kept_is_not_kept_and_is_asked_about(repo, monkeypatch):
    for name in ("one.txt", "two.txt", "three.txt"):
        (repo / name).write_bytes(b"new\n")
    asked = ["one.txt", "two.txt", "three.txt"]
    monkeypatch.setattr(git, "DISCARDS_KEPT", 2)
    assert refused(git.thrown, repo, asked) == f"{git.NOT_KEPT}: three.txt"
    records = git.thrown(repo, asked, for_good=True)
    assert [(one["kept"], one["content"]) for one in records] == [
        (True, b"new\n"),
        (True, b"new\n"),
        (False, None),
    ]
    monkeypatch.setattr(git, "DISCARDS_KEPT", 200)
    monkeypatch.setattr(git, "DISCARDS_BYTES", 5)  # (two of four bytes do not fit together)
    assert refused(git.thrown, repo, asked) == f"{git.NOT_KEPT}: two.txt, three.txt"
    assert all((repo / name).exists() for name in asked)  # (read, and nothing touched)


def test_nothing_is_staged_through_a_link_out_of_the_project(repo, tmp_path):
    """Git walks into a junction (Windows) and lists what is behind it: none of that is staged.
    A symbolic link it lists as one entry: staged, it is the link itself - where it leads - and
    nothing from outside."""
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "theirs.txt").write_bytes(b"not the project's\n")
    link(outside, repo / "way-out")
    listed = [one["path"] for one in git.state(repo)["untracked"] if one["path"] != "a.txt"]
    assert listed and all(path.startswith("way-out") for path in listed)
    for path in listed:
        if path == "way-out":
            git.stage(repo, [path])
        else:
            assert "goes through, a link" in refused(git.stage, repo, [path])
    index = run(repo, "ls-files", "--stage")
    assert "way-out/" not in index
    if listed == ["way-out"]:  # (a link, by its mode: a line of text, not the folder's files)
        assert [line.split()[0] for line in index.splitlines() if "way-out" in line] == ["120000"]


def test_a_folder_the_user_put_a_file_in_the_place_of_is_staged_with_what_went(repo):
    """Not "a file that became a folder": the deletions under the path are the add's own."""
    (repo / "src" / "keep.txt").unlink()
    (repo / "src").rmdir()
    (repo / "src").write_bytes(b"a file now\n")
    git.stage(repo, ["src/keep.txt"])  # (the deletion, staged first: it stays staged)
    assert git.stage(repo, ["src"]) == []
    assert paths(git.state(repo)["staged"]) == [("src", "A"), ("src/keep.txt", "D")]


def test_a_file_with_another_name_is_not_staged_until_the_user_was_asked(repo, tmp_path):
    (tmp_path / "elsewhere.key").write_bytes(b"made-up key\n")
    try:
        os.link(tmp_path / "elsewhere.key", repo / "notes.txt")
    except OSError:
        pytest.skip("no hard links here")
    (repo / "plain.txt").write_bytes(b"plain\n")
    assert git.stage(repo, ["notes.txt", "plain.txt"]) == ["notes.txt"]
    assert paths(git.state(repo)["staged"]) == [("plain.txt", "A")]
    assert git.stage(repo, ["notes.txt"], secrets_too=True) == []
    assert paths(git.state(repo)["staged"]) == [("notes.txt", "A"), ("plain.txt", "A")]


def test_with_names_too_a_secret_s_name_is_staged_and_a_hard_link_still_is_not(repo, tmp_path):
    # (the git tool's stage since 0.2.1: a name is said, a hard link may be a key anywhere)
    (tmp_path / "elsewhere.key").write_bytes(b"made-up key\n")
    try:
        os.link(tmp_path / "elsewhere.key", repo / "notes.txt")
    except OSError:
        pytest.skip("no hard links here")
    (repo / ".env").write_bytes(b"TOKEN=made-up\n")
    asked = [".env", "notes.txt"]
    assert git.sorted_to_stage(repo, asked, names_too=True) == ([".env"], ["notes.txt"])
    assert git.stage(repo, asked, names_too=True) == ["notes.txt"]
    assert paths(git.state(repo)["staged"]) == [(".env", "A")]


def test_a_file_that_became_a_folder_while_it_was_staged_brings_nothing_in(repo, monkeypatch):
    (repo / "notes").write_bytes(b"a file\n")
    done = git._done

    def swapped(project, found, what, names, *args):
        if what == "add":  # (between the look and the add)
            (repo / "notes").unlink()
            (repo / "notes").mkdir()
            (repo / "notes" / ".env").write_bytes(b"TOKEN=made-up\n")
            (repo / "notes" / "plain.txt").write_bytes(b"plain\n")
        return done(project, found, what, names, *args)

    monkeypatch.setattr(git, "_done", swapped)
    assert refused(git.stage, repo, ["notes"]) == git.BECAME_A_FOLDER
    assert git.state(repo)["staged"] == []


def test_a_secret_that_was_renamed_is_a_secret_still(repo):
    (repo / ".env").write_bytes(b"TOKEN=made-up\n")
    run(repo, "add", "-f", ".env")
    run(repo, "commit", "-q", "-m", "a secret, committed by mistake")
    run(repo, "mv", ".env", "settings.txt")
    (staged,) = git.state(repo)["staged"]
    assert (staged["path"], staged["from"], staged["secret"]) == ("settings.txt", ".env", True)
    (repo / "settings.txt").write_bytes(b"TOKEN=made-up-2\n")
    (changed,) = git.state(repo)["changed"]
    assert (changed["from"], changed["secret"]) == (None, True)
    assert refused(git.thrown, repo, ["settings.txt"]) == f"{git.NOT_KEPT}: settings.txt"
    (one,) = git.thrown(repo, ["settings.txt"], for_good=True)
    assert (one["kept"], one["content"]) == (False, None)


@pytest.mark.parametrize(
    "rel",
    [
        ".git/hooks/pre-commit",
        ".GIT/config",
        "src/.git/config",
        "GIT~1/config",
        "//etc/x",
        "src/",
        "src//keep.txt",
        "./a.txt",
        ".koloni/worktrees/abc/x.txt",
    ],
)
def test_git_s_own_folder_koloni_s_and_an_odd_spelling_are_no_path_of_the_project(repo, rel):
    for what in (git.stage, git.unstage, git.thrown):
        assert refused(what, repo, [rel]).startswith(git.NOT_A_PATH)
    assert refused(git.put_back, repo, rel, b"x", 0, None).startswith(git.NOT_A_PATH)
    assert not (repo / ".git" / "hooks" / "pre-commit").exists()


@pytest.mark.skipif(sys.platform == "win32", reason="a backslash parts a path on Windows")
def test_a_backslash_is_a_character_of_a_name_where_the_system_has_it_so(repo):
    (repo / "a\\b").write_bytes(b"one file\n")
    (repo / "a").mkdir()
    (repo / "a" / "b").write_bytes(b"another\n")
    git.stage(repo, ["a\\b"])
    assert paths(git.state(repo)["staged"]) == [("a\\b", "A")]


def test_what_cannot_be_written_back_is_refused_in_words(repo):
    (repo / "deep").mkdir()
    (repo / "deep" / "new.txt").write_bytes(b"new\n")
    (one,) = throw(repo, ["deep/new.txt"])
    (repo / "deep").rmdir()
    (repo / "deep").write_bytes(b"a file where the folder was\n")
    assert refused(back, repo, one).startswith(git.NOT_WRITTEN)
    assert (repo / "deep").read_bytes() == b"a file where the folder was\n"


def test_a_record_whose_discard_was_cut_short_is_looked_at_before_it_is_brought_back(repo):
    """`left` was never written down (the server stopped): what stands there is what a discard
    leaves, or it is not."""
    (repo / "a.txt").write_bytes(b"my work\n")
    (repo / "new.txt").write_bytes(b"new\n")
    # nothing was thrown away: the file is still what was read
    assert git.left_after(repo, "a.txt", "changed", b"my work\n") == git.PENDING
    assert git.left_after(repo, "new.txt", "untracked", b"new\n") == git.PENDING
    # the discard did happen: the file as it is staged, nothing of the new file
    run(repo, "restore", "a.txt")
    (repo / "new.txt").unlink()
    assert git.left_after(repo, "a.txt", "changed", b"my work\n") == git._sha(repo / "a.txt")
    assert git.left_after(repo, "new.txt", "untracked", b"new\n") is None
    # written since: not what a discard leaves
    (repo / "a.txt").write_bytes(b"something newer\n")
    (repo / "new.txt").write_bytes(b"another one\n")
    assert refused(git.left_after, repo, "a.txt", "changed", b"my work\n") == git.CHANGED_SINCE
    assert refused(git.left_after, repo, "new.txt", "untracked", b"new\n") == git.CHANGED_SINCE
    # a file of that name git does not track or watch is nobody's discard
    run(repo, "restore", "a.txt")
    run(repo, "update-index", "--assume-unchanged", "a.txt")
    (repo / "a.txt").write_bytes(b"the user's own, unwatched\n")
    assert refused(git.left_after, repo, "a.txt", "changed", b"my work\n") == git.CHANGED_SINCE
    run(repo, "update-index", "--no-assume-unchanged", "a.txt")
    run(repo, "rm", "-q", "--cached", "a.txt")
    assert refused(git.left_after, repo, "a.txt", "changed", b"my work\n") == git.CHANGED_SINCE
    (repo / ".gitignore").write_bytes(b"ignored.txt\n")
    (repo / "ignored.txt").write_bytes(b"the user's own, ignored\n")
    assert refused(git.left_after, repo, "ignored.txt", "deleted", None) == git.CHANGED_SINCE
    # a pending record is never written back by itself
    assert refused(git.put_back, repo, "a.txt", b"my work\n", 0, git.PENDING) == git.CHANGED_SINCE


def test_before_the_first_commit_a_changed_file_is_unstaged_and_a_diff_has_its_sides(
    tmp_path, repo
):
    fresh = tmp_path / "fresh"
    fresh.mkdir()
    run(fresh, "init", "-q", "-b", "main")
    (fresh / "one.txt").write_bytes(b"one\n")
    git.stage(fresh, ["one.txt"])
    (fresh / "one.txt").write_bytes(b"one\nand more\n")
    staged = git.diff(fresh, "one.txt", "staged")
    assert "+one\n" in staged and "and more" not in staged
    assert "+and more\n" in git.diff(fresh, "one.txt", "worktree")
    assert git.diff(fresh, "one.txt") is None  # (no HEAD: the whole file is the change)
    git.unstage(fresh, ["one.txt"])  # (git's own `rm --cached` refuses a changed file)
    seen = git.state(fresh)
    assert (seen["staged"], paths(seen["untracked"])) == ([], [("one.txt", "?")])
    assert (fresh / "one.txt").read_bytes() == b"one\nand more\n"


@pytest.mark.parametrize(
    "marker", ["rebase-merge", "CHERRY_PICK_HEAD", "REVERT_HEAD", "BISECT_LOG"]
)
def test_the_last_commit_is_not_taken_back_while_something_is_under_way(repo, marker):
    (repo / "a.txt").write_bytes(b"x\n")
    run(repo, "commit", "-q", "-am", "second")
    head = run(repo, "rev-parse", "HEAD")
    if marker == "rebase-merge":
        (repo / ".git" / marker).mkdir()
    else:
        (repo / ".git" / marker).write_text(head)
    assert "is under way in the repository" in refused(git.undo_commit, repo)
    assert run(repo, "rev-parse", "HEAD") == head


# --- the user's own commit -------------------------------------------------------------------


def test_a_commit_holds_what_is_staged_and_nothing_else(repo):
    (repo / "a.txt").write_bytes(b"in the commit\n")
    (repo / "src" / "keep.txt").write_bytes(b"not in it\n")
    git.stage(repo, ["a.txt"])
    made = git.commit_own(repo, "Say what a is\n\nAnd why.")
    assert made == run(repo, "rev-parse", "HEAD")
    said = run(repo, "log", "-1", "--format=%s|%b|%an|%ae").split("|")
    assert [part.strip() for part in said] == [
        "Say what a is",
        "And why.",
        "The User",
        "user@example.com",
    ]
    assert run(repo, "show", "--name-only", "--format=", "HEAD") == "a.txt"
    assert paths(git.state(repo)["changed"]) == [("src/keep.txt", "M")]


def test_a_message_that_starts_like_an_option_is_a_message(repo):
    (repo / "a.txt").write_bytes(b"x\n")
    git.stage(repo, ["a.txt"])
    git.commit_own(repo, "--amend --no-verify")
    assert run(repo, "log", "-1", "--format=%s") == "--amend --no-verify"
    assert run(repo, "rev-list", "--count", "HEAD") == "2"


def test_a_commit_is_refused_without_a_message_or_with_nothing_staged(repo):
    assert refused(git.commit_own, repo, "  \n ") == git.NO_MESSAGE
    (repo / "a.txt").write_bytes(b"not staged\n")
    assert refused(git.commit_own, repo, "a message") == git.NOTHING_STAGED
    assert run(repo, "rev-list", "--count", "HEAD") == "1"


def test_a_commit_is_refused_where_git_does_not_know_who_commits(repo):
    run(repo, "config", "--unset", "user.name")
    (repo / "a.txt").write_bytes(b"x\n")
    git.stage(repo, ["a.txt"])
    assert git.state(repo)["identity"] is None
    assert refused(git.commit_own, repo, "a message") == git.NO_IDENTITY
    assert git.set_identity(repo, "  Ada L.  ", "ada@example.com") == {
        "name": "Ada L.",
        "email": "ada@example.com",
    }
    git.commit_own(repo, "a message")
    assert run(repo, "log", "-1", "--format=%an <%ae>") == "Ada L. <ada@example.com>"


def test_a_sign_off_is_added_when_asked(repo):
    (repo / "a.txt").write_bytes(b"x\n")
    git.stage(repo, ["a.txt"])
    git.commit_own(repo, "a message", signoff=True)
    assert "Signed-off-by: The User <user@example.com>" in run(repo, "log", "-1", "--format=%b")


def test_a_hook_that_says_no_is_passed_on_in_its_words(repo):
    hook = repo / ".git" / "hooks" / "pre-commit"
    hook.parent.mkdir(exist_ok=True)
    hook.write_bytes(b"#!/bin/sh\necho 'the linter says no' >&2\nexit 1\n")
    hook.chmod(0o755)
    (repo / "a.txt").write_bytes(b"x\n")
    git.stage(repo, ["a.txt"])
    said = refused(git.commit_own, repo, "a message")
    assert said.startswith("git commit failed:") and "the linter says no" in said
    assert run(repo, "rev-list", "--count", "HEAD") == "1"


def test_the_user_may_commit_without_the_hooks(repo, tmp_path):
    hook = repo / ".git" / "hooks" / "pre-commit"
    hook.parent.mkdir(exist_ok=True)
    hook.write_bytes(b"#!/bin/sh\necho 'the linter says no' >&2\nexit 1\n")
    hook.chmod(0o755)
    (repo / "a.txt").write_bytes(b"x\n")
    git.stage(repo, ["a.txt"])
    git.commit_own(repo, "a message", no_hooks=tmp_path / "koloni" / "no-hooks")
    assert run(repo, "rev-list", "--count", "HEAD") == "2"
    assert list((tmp_path / "koloni" / "no-hooks").iterdir()) == []  # (its empty folder is gone)
    assert "hookspath" not in (repo / ".git" / "config").read_text().lower()


def test_an_amend_changes_the_last_commit_while_it_is_on_no_remote(repo, origin):
    (repo / "a.txt").write_bytes(b"x\n")
    git.stage(repo, ["a.txt"])
    git.commit_own(repo, "frist")
    (repo / "new.txt").write_bytes(b"forgotten\n")
    git.stage(repo, ["new.txt"])
    git.commit_own(repo, "first", amend=run(repo, "rev-parse", "--short", "HEAD"))
    assert run(repo, "log", "-1", "--format=%s") == "first"
    assert run(repo, "show", "--name-only", "--format=", "HEAD").split() == ["a.txt", "new.txt"]
    assert run(repo, "rev-list", "--count", "HEAD") == "2"
    run(repo, "push", "-q", "origin", "main")
    last = run(repo, "rev-parse", "HEAD")
    assert refused(git.commit_own, repo, "rewritten", amend=last) == git.AMEND_PUSHED
    assert run(repo, "log", "-1", "--format=%s") == "first"


def test_an_amend_is_of_the_commit_the_user_was_shown_not_of_one_that_came_since(repo):
    shown = run(repo, "rev-parse", "--short", "HEAD")
    run(repo, "commit", "-q", "--allow-empty", "-m", "from outside")
    newer = run(repo, "rev-parse", "HEAD")
    assert "“from outside”" in refused(git.commit_own, repo, "mine", amend=shown)
    assert run(repo, "rev-parse", "HEAD") == newer


def test_a_commit_is_refused_while_a_rebase_is_under_way(repo):
    (repo / ".git" / "rebase-merge").mkdir()
    (repo / "a.txt").write_bytes(b"x\n")
    git.stage(repo, ["a.txt"])
    assert refused(git.commit_own, repo, "a message").startswith("a rebase is under way")


def test_the_first_commit_of_a_repository_can_be_made(tmp_path, repo):
    fresh = tmp_path / "fresh"
    fresh.mkdir()
    run(fresh, "init", "-q", "-b", "main")
    git.set_identity(fresh, "The User", "user@example.com")
    (fresh / "one.txt").write_bytes(b"one\n")
    git.stage(fresh, ["one.txt"])
    assert git.commit_own(fresh, "the first") == run(fresh, "rev-parse", "HEAD")
    assert refused(git.undo_commit, fresh) == git.FIRST_COMMIT


# --- taking the last commit back -------------------------------------------------------------


def test_an_undone_commit_s_changes_are_staged_again(repo):
    before = run(repo, "rev-parse", "HEAD")
    (repo / "a.txt").write_bytes(b"x\n")
    git.stage(repo, ["a.txt"])
    git.commit_own(repo, "too early")
    assert git.undo_commit(repo) == before
    assert run(repo, "rev-parse", "HEAD") == before
    assert paths(git.state(repo)["staged"]) == [("a.txt", "M")]
    assert (repo / "a.txt").read_bytes() == b"x\n"


def test_a_commit_on_a_remote_or_a_merge_is_not_undone(repo, origin):
    assert refused(git.undo_commit, repo) == git.FIRST_COMMIT
    (repo / "a.txt").write_bytes(b"x\n")
    run(repo, "commit", "-q", "-am", "pushed")
    run(repo, "push", "-q", "origin", "main")
    assert refused(git.undo_commit, repo) == git.AMEND_PUSHED
    run(repo, "switch", "-q", "-c", "other", "HEAD~1")
    (repo / "gone.txt").write_bytes(b"other\n")
    run(repo, "commit", "-q", "-am", "other")
    run(repo, "switch", "-q", "main")
    run(repo, "merge", "-q", "--no-ff", "-m", "a merge", "other")
    assert refused(git.undo_commit, repo) == git.A_MERGE


# --- who the user is to git ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "email"),
    [
        ("", "a@example.com"),
        ("Ada", ""),
        ("Ada\nuser.signingkey = x", "a@example.com"),
        ("Ada <x>", "a@example.com"),
        ("Ada", "not-an-address"),
        ("Ada", "a b@example.com"),
        ("A" * 201, "a@example.com"),
    ],
)
def test_a_name_or_an_e_mail_that_is_not_one_line_of_its_kind_is_refused(repo, name, email):
    refused(git.set_identity, repo, name, email)
    assert git.identity(repo) == {"name": "The User", "email": "user@example.com"}


def test_the_identity_is_this_repository_s_alone(repo, tmp_path):
    git.set_identity(repo, "Ada L.", "ada@example.com")
    assert run(repo, "config", "--local", "user.name") == "Ada L."
    assert (tmp_path / "gitconfig").read_text() == ""


def test_a_lock_git_left_is_named_and_never_deleted(repo, tmp_path):
    """A git killed as it wrote leaves `index.lock`: what KOLONİ says names it, first."""
    runtime = tmp_path / "runtime"
    copy = copies.make_branch(repo, runtime, "agent1", "x")
    (copy.root / "a.txt").write_text("one\nTWO\n")
    (repo / "a.txt").write_text("mine\n")
    held = Path(run(copy.root, "rev-parse", "--absolute-git-dir")) / "index.lock"
    own = repo / ".git" / "index.lock"
    for lock, commits in (
        (
            held,
            lambda: git.commit_branch(copy.root, copy.branch, ["a.txt"], "m", runtime / "no-hooks"),
        ),
        (own, lambda: git.stage(repo, ["a.txt"])),
    ):
        lock.touch()
        with pytest.raises(git.Refused) as refused:
            commits()
        said = str(refused.value)
        file, rest = said.split("git's lock file is in the way: ")[1].split(" - if no git", 1)
        assert os.path.samefile(file, lock), said
        assert said.startswith("git add failed: git's lock file") and "delete that file" in rest
        assert lock.exists()
        lock.unlink()
        commits()


@pytest.mark.parametrize("quotes", ["''", "«»", "“”", '""'])
def test_a_lock_is_found_whatever_quotes_git_puts_around_it(tmp_path, quotes):
    lock = tmp_path / "Murat's repo" / "index.lock"
    said = f"fatal: Unable to create {quotes[0]}{lock.as_posix()}{quotes[1]}: File exists."
    assert git._text(said.encode()) == said  # (no such file: nothing to delete)
    lock.parent.mkdir()
    lock.touch()
    assert git._text(said.encode()) == f"{git.LOCKED.format(file=lock)}\n{said}"
