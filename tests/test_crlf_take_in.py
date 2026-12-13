"""T1: a branch in a repository git checks out with CRLF (`core.autocrlf=true`, git's Windows
default) where the project's files are LF: git stores the two alike (`copies._stored_alike`), so
the project's file is not "changed on both sides". (`core.autocrlf` is read on every platform: a
checkout with it true writes CRLF on Linux too. The night's end-to-end cases went with ☾ Away in
0.1.14.)"""

from types import SimpleNamespace

import pytest

from app import git
from app.workspace import copies
from tests.test_git_view import run as git_run
from tests.test_take_in_scenarios import needs_git

pytestmark = needs_git


@pytest.mark.parametrize(
    ("autocrlf", "project", "agents", "taken"),
    [
        ("false", "a\r\nb\r\n", "a\nb\nc\n", "a\nb\nc\n"),  # (git records the change: kept)
        ("true", "a\nb\n", "a\r\nb\r\nc\r\n", "a\nb\nc\n"),  # (git stores the two alike)
    ],
    ids=["autocrlf_false_kept", "autocrlf_true_turned"],
)
def test_line_ends_are_turned_only_where_git_stores_them_alike(
    tmp_path, autocrlf, project, agents, taken
):
    # (L-1: an agent's own change of a file's line ends, which git records, is never undone -
    # a CRLF file it rewrote as LF, with core.autocrlf=false; KOLONİ's write tool keeps a file's
    # line ends, so only a command of the agent's makes one)
    repo = tmp_path / "r"
    repo.mkdir()
    git_run(repo, "init", "-q")
    git_run(repo, "config", "core.autocrlf", autocrlf)
    copy = SimpleNamespace(branch="koloni/x", project=repo, names={})
    assert copies.Copy.ends_kept(copy, "f.txt", project, agents, []) == (project, taken)


def test_where_git_says_nothing_the_texts_are_not_alike(tmp_path, monkeypatch):
    # (the review: git timed out or did not start - `Refused` reached Take in's look)
    repo = tmp_path / "r"
    repo.mkdir()
    git_run(repo, "init", "-q")

    def refused(*_args, **_kwargs):
        raise git.Refused("git did not answer")

    monkeypatch.setattr(git, "_fed", refused)
    assert copies._stored_alike(repo, "f.txt", b"a\n", b"a\r\n") is False
