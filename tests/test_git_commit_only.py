"""KOLONİ's commit on a job's branch (`git.commit_branch`) holds the files it is given and nothing
else: a file an agent staged itself in the branch's worktree stays staged, out of the commit.
Every repository here is made by the test, in its own folder."""

import subprocess
import sys
import unicodedata

import pytest

from app import git
from app.workspace import copies
from tests.test_git_view import run
from tests.test_take_in_scenarios import needs_git, repository

pytestmark = needs_git

ODD = ["with space.txt", "-dash.txt", "çiçek ü.txt", "new/deep/file.txt"]


@pytest.fixture
def copy(tmp_path, monkeypatch):
    """A branch worktree of a repository made here; nothing of the user's own git settings."""
    empty = tmp_path / "gitconfig"
    empty.write_text("")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    project = tmp_path / "project"
    project.mkdir()
    (project / "a.txt").write_text("one\n")
    (project / "gone.txt").write_text("going\n")
    repository(project)
    return copies.make_branch(project, tmp_path / "runtime", "agent1", "x")


@pytest.fixture
def no_hooks(tmp_path):
    return tmp_path / "runtime" / "no-hooks"


def said(copy, *args):
    """What git says, read as UTF-8 (`run` reads it in the locale's code page on Windows)."""
    done = subprocess.run(["git", *args], cwd=copy.root, capture_output=True)
    assert done.returncode == 0, done.stderr
    return done.stdout.decode("utf-8")


def names(copy, *args):
    """The paths git names, as it spells them (NUL-ended: no quoting), NFC: macOS's are NFD."""
    listed = said(copy, *args, "-z").split("\0")
    return {unicodedata.normalize("NFC", one) for one in listed if one}


def in_head(copy):
    return names(copy, "show", "--name-only", "--format=")


def staged(copy):
    return names(copy, "diff", "--cached", "--name-only")


def agent_stages_a_stranger(copy):
    (copy.root / "stranger.txt").write_text("a command made me\n")
    run(copy.root, "add", "--", "stranger.txt")


def test_a_file_an_agent_staged_itself_is_not_in_kolonis_commit_and_stays_staged(copy, no_hooks):
    (copy.root / "a.txt").write_text("one\nTWO\n")
    agent_stages_a_stranger(copy)
    assert git.commit_branch(copy.root, copy.branch, ["a.txt"], "Coder: a", no_hooks)
    assert in_head(copy) == {"a.txt"}
    assert staged(copy) == {"stranger.txt"}
    assert (
        said(copy, "log", "-1", "--format=%an %ae %s").strip() == "KOLONİ koloni@localhost Coder: a"
    )


def test_nothing_of_its_files_changed_is_no_commit_whatever_else_is_staged(copy, no_hooks):
    before = run(copy.root, "rev-parse", "HEAD")
    agent_stages_a_stranger(copy)
    assert not git.commit_branch(copy.root, copy.branch, ["a.txt"], "m", no_hooks)
    assert run(copy.root, "rev-parse", "HEAD") == before
    assert staged(copy) == {"stranger.txt"}


def test_made_changed_and_gone_go_in_one_commit_whatever_their_names(copy, no_hooks):
    (copy.root / "a.txt").write_text("one\nTWO\n")
    (copy.root / "gone.txt").unlink()
    for path in ODD:
        (copy.root / path).parent.mkdir(parents=True, exist_ok=True)
        (copy.root / path).write_text(f"{path}\n")
    agent_stages_a_stranger(copy)
    paths = ["a.txt", "gone.txt", *ODD]
    assert git.commit_branch(copy.root, copy.branch, paths, "m", no_hooks)
    assert in_head(copy) == set(paths)
    assert names(copy, "show", "--name-only", "--diff-filter=D", "--format=") == {"gone.txt"}
    assert staged(copy) == {"stranger.txt"}
    assert run(copy.root, "status", "--porcelain", "--untracked-files=no") == "A  stranger.txt"


def test_a_name_git_would_read_as_a_pattern_is_that_file_alone(copy, no_hooks):
    (copy.root / "[ab].txt").write_text("brackets\n")
    (copy.root / "a.txt").write_text("one\nTWO\n")
    run(copy.root, "add", "--", "a.txt")  # (the agent's own: a pattern [ab].txt would match)
    assert git.commit_branch(copy.root, copy.branch, ["[ab].txt"], "m", no_hooks)
    assert in_head(copy) == {"[ab].txt"}
    assert staged(copy) == {"a.txt"}


@pytest.mark.skipif(sys.platform == "linux", reason="a file system that tells A.TXT from a.txt")
def test_a_name_spelled_in_another_case_than_the_index_is_left_out_and_the_rest_goes_in(
    copy, no_hooks
):
    (copy.root / "a.txt").write_text("one\nTWO\n")
    (copy.root / "b.txt").write_text("new\n")
    assert git.commit_branch(copy.root, copy.branch, ["A.TXT", "b.txt"], "m", no_hooks)
    assert in_head(copy) == {"b.txt"}


def merging(copy):
    """The user's branch merged into the job's worktree, clashing on a.txt (D2's `merge_in`);
    other.txt comes in from it cleanly, staged by git."""
    project = copy.project
    (project / "a.txt").write_text("one\nUSER\n")
    (project / "other.txt").write_text("the user's\n")
    run(project, "add", "-A")
    run(project, "commit", "-qm", "user")
    (copy.root / "a.txt").write_text("one\nAGENT\n")
    run(copy.root, "commit", "-qam", "agent")
    done = subprocess.run(["git", "merge", "-q", "main"], cwd=copy.root, capture_output=True)
    assert done.returncode == 1, done.stderr
    (copy.root / "a.txt").write_text("one\nUSER and AGENT\n")


def test_a_merge_being_concluded_is_committed_whole_with_its_two_parents(copy, no_hooks):
    merging(copy)
    tip = run(copy.root, "rev-parse", "HEAD")
    assert git.commit_branch(copy.root, copy.branch, ["a.txt"], "Coder: put together", no_hooks)
    assert run(copy.root, "log", "-1", "--format=%P").split() == [
        tip,
        run(copy.project, "rev-parse", "main"),
    ]
    assert (copy.root / "other.txt").read_text() == "the user's\n" and staged(copy) == set()
    assert run(copy.root, "status", "--porcelain") == ""


def test_a_file_an_agent_staged_while_a_merge_is_concluded_refuses_the_commit(copy, no_hooks):
    merging(copy)
    tip = run(copy.root, "rev-parse", "HEAD")
    agent_stages_a_stranger(copy)
    with pytest.raises(git.Refused, match="stranger.txt staged outside this job's files"):
        git.commit_branch(copy.root, copy.branch, ["a.txt"], "m", no_hooks)
    assert run(copy.root, "rev-parse", "HEAD") == tip
    assert {"stranger.txt", "other.txt", "a.txt"} <= staged(copy)


def test_a_file_the_agent_committed_itself_is_no_commit_of_koloni_s(copy, no_hooks):
    (copy.root / "a.txt").write_text("one\nTWO\n")
    run(
        copy.root,
        "-c",
        "user.name=Agent",
        "-c",
        "user.email=agent@example.invalid",
        "commit",
        "-qam",
        "own",
    )
    own = run(copy.root, "rev-parse", "HEAD")
    agent_stages_a_stranger(copy)
    assert not git.commit_branch(copy.root, copy.branch, ["a.txt"], "m", no_hooks)
    assert run(copy.root, "rev-parse", "HEAD") == own
    assert staged(copy) == {"stranger.txt"}


def test_a_git_whose_commit_cannot_take_a_list_of_files_is_refused_never_a_bare_commit(
    copy, no_hooks, monkeypatch
):
    (copy.root / "a.txt").write_text("one\nTWO\n")
    agent_stages_a_stranger(copy)
    before = run(copy.root, "rev-parse", "HEAD")
    real = git._in

    def old_git(tree, program, *args, **more):
        if "commit" in args and any(one.startswith("--pathspec-from-file") for one in args):
            return 129, b"", b"error: unknown option `pathspec-from-file=paths'\nusage: git commit"
        return real(tree, program, *args, **more)

    monkeypatch.setattr(git, "_in", old_git)
    with pytest.raises(git.Refused, match="cannot commit a list of files"):
        git.commit_branch(copy.root, copy.branch, ["a.txt"], "m", no_hooks)
    assert run(copy.root, "rev-parse", "HEAD") == before
    assert staged(copy) == {"a.txt", "stranger.txt"}
