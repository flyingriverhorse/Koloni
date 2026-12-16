"""In Docker, git's hooks and config of the folder a container gets are read-only to an agent's
command (`docker.git_locked`): since 0.2.0 no look after a command puts a planted hook back, and the
host's git would run it at its next commit. Only the `docker run` line is built here - no Docker."""

from pathlib import Path, PurePosixPath, PureWindowsPath

import pytest

from app.executors.docker import GitParts, docker_argv, git_locked, git_parts

ROOTS = [PureWindowsPath(r"C:\Users\u\proj"), PurePosixPath("/home/u/proj")]
BLANKS = [PureWindowsPath(r"C:\koloni\runtime\empty-git"), PurePosixPath("/srv/koloni/empty-git")]


def mounts(argv: list[str]) -> list[str]:
    return [argv[n + 1] for n, part in enumerate(argv) if part == "-v"]


@pytest.mark.parametrize(
    ("root", "blank"), list(zip(ROOTS, BLANKS, strict=True)), ids=["windows", "posix"]
)
def test_hooks_and_config_are_mounted_read_only_over_themselves(root, blank):
    said = mounts(git_locked(root, GitParts(True, True), blank))
    assert said == [
        f"{root / '.git' / 'hooks'}:/workspace/.git/hooks:ro",
        f"{root / '.git' / 'config'}:/workspace/.git/config:ro",
    ]


@pytest.mark.parametrize(
    ("root", "blank"), list(zip(ROOTS, BLANKS, strict=True)), ids=["windows", "posix"]
)
def test_a_hooks_folder_that_is_not_there_gets_an_empty_one_so_none_can_be_made(root, blank):
    """KOLONİ's own `git init` uses no template: no `.git/hooks` at all. The container still cannot
    make one - an empty folder is put there, read-only; nothing of the user's is rewritten."""
    said = mounts(git_locked(root, GitParts(False, True), blank))
    assert said[0] == f"{blank / 'folder'}:/workspace/.git/hooks:ro"
    assert said[1] == f"{root / '.git' / 'config'}:/workspace/.git/config:ro"


@pytest.mark.parametrize("root", ROOTS, ids=["windows", "posix"])
def test_the_folder_core_hooks_path_names_is_read_only_too(root):
    said = mounts(git_locked(root, GitParts(True, True, ".githooks", True), None))
    assert said[-1] == f"{root / '.githooks'}:/workspace/.githooks:ro"
    nested = mounts(git_locked(root, GitParts(True, True, "tools/hooks", False), BLANKS[1]))
    assert nested[-1] == f"{BLANKS[1] / 'folder'}:/workspace/tools/hooks:ro"


def test_no_git_folder_adds_nothing():
    assert git_locked(ROOTS[1], None, BLANKS[1]) == []


def test_what_is_read_from_the_disk(tmp_path):
    """A repository with no hooks folder; `core.hooksPath` in it, outside it, and git's own; a
    worktree's `.git` file (its git folder is not in the container); no repository at all."""
    assert git_parts(tmp_path) is None  # (no repository)
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "config").write_bytes(b"[core]\n\thooksPath = .githooks\n")
    assert git_parts(tmp_path) == GitParts(False, True, ".githooks", False)
    (tmp_path / ".githooks").mkdir()
    (tmp_path / ".git" / "hooks").mkdir()
    assert git_parts(tmp_path) == GitParts(True, True, ".githooks", True)
    for outside in ("../elsewhere", str(tmp_path.parent / "elsewhere"), ".git/hooks"):
        (tmp_path / ".git" / "config").write_text(f"[core]\n\thooksPath = {outside}\n")
        assert git_parts(tmp_path) == GitParts(True, True, None, False), outside
    (tmp_path / ".git" / "config").write_text(f"[core]\n\thooksPath = {tmp_path / 'hk'}\n")
    assert git_parts(tmp_path) == GitParts(True, True, "hk", False)  # (written whole, inside)
    worktree = tmp_path / "wt"
    worktree.mkdir()
    (worktree / ".git").write_text("gitdir: /somewhere/.git/worktrees/wt\n")
    assert git_parts(worktree) is None


def test_the_run_line_holds_them_for_the_project_and_nothing_for_a_worktree_or_no_git(tmp_path):
    project = tmp_path / "p"
    (project / ".git" / "hooks").mkdir(parents=True)
    (project / ".git" / "config").write_bytes(b"[core]\n")
    blank = tmp_path / "empty-git"
    said = mounts(docker_argv("n", "alpine", project, project, False, "ls", blank=blank))
    assert said[0] == f"{project}:/workspace"
    assert f"{project / '.git' / 'hooks'}:/workspace/.git/hooks:ro" in said
    assert f"{project / '.git' / 'config'}:/workspace/.git/config:ro" in said
    worktree = tmp_path / "wt"
    worktree.mkdir()
    (worktree / ".git").write_text("gitdir: x\n")
    assert mounts(docker_argv("n", "alpine", worktree, worktree, False, "ls", blank=blank)) == [
        f"{worktree}:/workspace"
    ]
    plain = Path(tmp_path / "plain")
    plain.mkdir()
    assert mounts(docker_argv("n", "alpine", plain, plain, False, "ls", blank=blank)) == [
        f"{plain}:/workspace"
    ]
