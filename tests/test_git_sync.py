"""Source Control's fetch, pull and push (0.1.11, `app.git.sync`): the user's own, to a remote that
is a folder on this machine - no network. Every repository here is made by the test, with real git."""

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


@pytest.fixture
def origin(repo, tmp_path):
    """A bare origin the repository's `main` is pushed to and follows."""
    bare = tmp_path / "origin.git"
    run(tmp_path, "init", "-q", "--bare", "-b", "main", str(bare))
    run(repo, "remote", "add", "origin", str(bare))
    run(repo, "push", "-q", "-u", "origin", "main")
    return bare


@pytest.fixture
def other(origin, tmp_path):
    """Someone else's clone of the origin: `commit(name)` there puts a commit on origin's main."""
    clone = tmp_path / "other"
    run(tmp_path, "clone", "-q", str(origin), str(clone))
    for key, value in (("user.name", "Someone Else"), ("user.email", "else@example.com")):
        run(clone, "config", key, value)
    run(clone, "config", "commit.gpgsign", "false")

    def commit(name: str) -> str:
        run(clone, "pull", "-q", "--ff-only", "origin", "main")  # (what was pushed since)
        (clone / name).write_bytes(name.encode())
        run(clone, "add", name)
        run(clone, "commit", "-q", "-m", name)
        run(clone, "push", "-q", "origin", "main")
        return run(clone, "rev-parse", "HEAD")

    return commit


def refused(what, *args, **more) -> str:
    with pytest.raises(git.Refused) as told:
        what(*args, **more)
    return str(told.value)


def own(repo, name: str) -> str:
    (repo / name).write_bytes(name.encode())
    run(repo, "add", name)
    run(repo, "commit", "-q", "-m", name)
    return run(repo, "rev-parse", "HEAD")


def test_a_fetch_says_how_far_behind_the_branch_is_and_touches_nothing_else(repo, other):
    theirs = other("theirs.txt")
    assert git.state(repo)["behind"] == 0  # (as git knows here: nothing was fetched)
    git.fetch(repo)
    seen = git.state(repo)
    assert (seen["ahead"], seen["behind"]) == (0, 1)
    assert run(repo, "rev-parse", "origin/main") == theirs
    assert not (repo / "theirs.txt").exists()


def test_a_pull_steps_the_branch_forward_and_only_forward(repo, other):
    theirs = other("theirs.txt")
    git.pull(repo)
    assert run(repo, "rev-parse", "HEAD") == theirs
    assert (repo / "theirs.txt").read_bytes() == b"theirs.txt"
    # two histories: no merge is made unasked
    other("more.txt")
    mine = own(repo, "mine.txt")
    assert refused(git.pull, repo).startswith("git pull failed:")
    assert run(repo, "rev-parse", "HEAD") == mine
    # with rebase, the user's commit goes onto theirs
    git.pull(repo, rebase=True)
    assert run(repo, "log", "--format=%s", "-3").splitlines() == [
        "mine.txt",
        "more.txt",
        "theirs.txt",
    ]
    assert git.state(repo)["under_way"] is None


def test_a_pull_is_not_started_while_something_is_under_way(repo, origin):
    (repo / ".git" / "rebase-merge").mkdir()
    assert "a rebase is under way" in refused(git.pull, repo)


def test_a_push_sends_the_branch_to_its_upstream_and_nothing_is_forced(repo, origin, other):
    mine = own(repo, "mine.txt")
    assert git.target(repo) == {
        "branch": "main",
        "remote": "origin",
        "to": "main",
        "publish": False,
        "protected": True,
    }
    git.push(repo)
    assert run(origin, "rev-parse", "main") == mine
    assert git.state(repo)["ahead"] == 0
    # origin moved on meanwhile: the push is refused in git's words, origin keeps what it has
    theirs = other("theirs.txt")
    own(repo, "second.txt")
    assert refused(git.push, repo).startswith("git push failed:")
    assert run(origin, "rev-parse", "main") == theirs


def test_a_branch_that_is_on_no_remote_goes_up_only_when_it_is_published(repo, origin):
    run(repo, "switch", "-q", "-c", "feat/halve")
    mine = own(repo, "halve.txt")
    to = git.target(repo)
    assert (to["to"], to["publish"], to["protected"]) == ("feat/halve", True, False)
    assert refused(git.push, repo) == git.NO_UPSTREAM
    assert "feat/halve" not in run(origin, "branch", "--list")
    git.push(repo, publish=True)
    assert run(origin, "rev-parse", "feat/halve") == mine
    seen = git.state(repo)
    assert (seen["upstream"], seen["ahead"]) == ("origin/feat/halve", 0)
    assert git.target(repo)["publish"] is False


def test_the_remote_s_own_default_branch_is_protected_whatever_its_name(repo, tmp_path):
    bare = tmp_path / "trunk.git"
    run(tmp_path, "init", "-q", "--bare", "-b", "trunk", str(bare))
    run(repo, "branch", "-m", "trunk")
    run(repo, "remote", "add", "origin", str(bare))
    run(repo, "push", "-q", "-u", "origin", "trunk")
    run(repo, "remote", "set-head", "origin", "trunk")
    assert git.target(repo)["protected"] is True
    run(repo, "switch", "-q", "-c", "side")
    assert git.target(repo)["protected"] is False


def test_nothing_is_pushed_from_no_branch_or_to_no_remote(repo):
    assert refused(git.target, repo) == git.NO_REMOTE
    assert refused(git.push, repo, publish=True) == git.NO_REMOTE
    run(repo, "checkout", "-q", "--detach")
    assert refused(git.target, repo) == git.NO_BRANCH
    assert refused(git.push, repo) == git.NO_BRANCH


def test_a_remote_that_would_run_a_program_is_not_reached(repo, tmp_path):
    """`ext::` runs a command as the transport: never, for a fetch or a push."""
    marker = tmp_path / "ran.txt"
    run(repo, "remote", "add", "origin", f"ext::sh -c 'echo ran > {marker.as_posix()}'")
    assert refused(git.fetch, repo).startswith("git fetch failed:")
    assert refused(git.push, repo, publish=True).startswith("git push failed:")
    assert not marker.exists()


def test_a_remote_s_name_that_reads_like_an_option_is_a_name(repo, tmp_path):
    """The branch's remote is read from the repository's settings: it goes to git after `--`."""
    marker = tmp_path / "ran.txt"
    run(repo, "config", "branch.main.remote", f"--receive-pack=echo ran > {marker.as_posix()}")
    run(repo, "config", "branch.main.merge", "refs/heads/main")
    assert refused(git.push, repo).startswith("git push failed:")
    assert not marker.exists()
