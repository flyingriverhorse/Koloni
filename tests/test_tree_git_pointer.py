"""A branch's worktree whose `.git` file an agent's own script rewrote (a command that names
nothing git-ish, `python tools/gen.py`): KOLONİ runs no git of its own there - its commit, its
merge-in, its look - unless the file still leads into the project's own git folder's
`worktrees/` (`git._own_tree`). The case a reviewer's probe showed: `.git` pointed at a git
folder the agent made, a partial clone whose `remote.origin.uploadpack` names a program, and
KOLONİ's `commit_branch` ran that program on the host (with commands in Docker: past the wall).
Every repository here is the test's own, in its folder; git reads no settings of the user's."""

import os
import shutil
import sys
from pathlib import Path

import pytest

from app import git
from app.workspace import copies
from tests.test_git_view import run
from tests.test_take_in_scenarios import needs_git, repository

pytestmark = needs_git


@pytest.fixture(autouse=True)
def quiet_git(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    (tmp_path / "gitconfig").write_text("")
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(home))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


def branch_copy(tmp_path: Path, place: str = "proj"):
    project = tmp_path / place
    project.mkdir()
    (project / "a.txt").write_text("one\n")
    repository(project)
    runtime = tmp_path / "runtime"
    return project, runtime, copies.make_branch(project, runtime, "agent1", "Login form")


def made_git_dir(tmp_path: Path, branch: str, at: Path) -> Path:
    """A git folder as an agent's script could make one, at `at`: on `branch`, a partial clone
    whose one tree object is gone - git fetches it from its "promisor remote", running the
    program `remote.origin.uploadpack` names. That program writes `tmp_path/MARKER`."""
    work = tmp_path / "made"
    work.mkdir()
    (work / "a.txt").write_text("one\n")
    run(work, "init", "-q", "-b", branch)
    run(work, "-c", "user.name=a", "-c", "user.email=a@example.invalid", "add", "-A")
    run(work, "-c", "user.name=a", "-c", "user.email=a@example.invalid", "commit", "-qm", "x")
    tree_id = run(work, "rev-parse", "HEAD^{tree}")
    gone = work / ".git" / "objects" / tree_id[:2] / tree_id[2:]
    gone.chmod(0o666)
    gone.unlink()
    mark = tmp_path / "mark.py"
    mark.write_text(f"open({str(tmp_path / 'MARKER')!r}, 'w').close()\nraise SystemExit(1)\n")
    program = f'"{Path(sys.executable).as_posix()}" "{mark.as_posix()}"'
    for key, value in (
        ("core.repositoryformatversion", "1"),
        ("extensions.partialClone", "origin"),
        ("remote.origin.url", (tmp_path / "nowhere").as_posix()),
        ("remote.origin.promisor", "true"),
        ("protocol.file.allow", "always"),
        ("remote.origin.uploadpack", program),
    ):
        run(work, "config", key, value)
    at.parent.mkdir(parents=True, exist_ok=True)
    os.replace(work / ".git", at)
    return at


def point(tree: Path, said: str) -> None:
    (tree / ".git").unlink()  # (Windows: git made it hidden; a plain open for writing is refused)
    (tree / ".git").write_text(said, encoding="utf-8")


def refused_and_quiet(tmp_path, project, copy, call) -> None:
    tip = run(project, "rev-parse", copy.branch)
    (copy.root / "a.txt").write_text("changed\n")
    with pytest.raises(git.Refused):
        call()
    assert not (tmp_path / "MARKER").exists()
    assert run(project, "rev-parse", copy.branch) == tip


def commit(copy, runtime):
    return git.commit_branch(copy.root, copy.branch, ["a.txt"], "w", runtime / "no-hooks")


@pytest.mark.parametrize("place", ["proj", "my proj"])
def test_a_git_file_the_agent_repointed_at_its_own_git_folder_runs_nothing(tmp_path, place):
    project, runtime, copy = branch_copy(tmp_path, place)
    fake = made_git_dir(tmp_path, copy.branch or "", copy.root / "x-gitdir")
    tips = {one: one.read_bytes() for one in (fake / "refs" / "heads").rglob("*") if one.is_file()}
    point(copy.root, "gitdir: x-gitdir\n")
    refused_and_quiet(tmp_path, project, copy, lambda: commit(copy, runtime))
    no_hooks = runtime / "no-hooks"
    for call in (
        lambda: git.merge_in(copy.root, copy.branch, "main", no_hooks),
        lambda: git.undo_merge_in(copy.root, copy.branch, "HEAD", no_hooks),
        lambda: git.resolved(copy.root, copy.branch, "HEAD", "HEAD", ["a.txt"]),
    ):
        refused_and_quiet(tmp_path, project, copy, call)
    assert "not the one KOLONİ made" in (git.unsaved(copy.root) or "")
    assert not (tmp_path / "MARKER").exists()
    assert {one: one.read_bytes() for one in tips} == tips  # (nothing committed in its own either)


def _folder(tmp_path, copy):
    (copy.root / ".git").unlink()
    made_git_dir(tmp_path, copy.branch or "", copy.root / ".git")


def _missing(tmp_path, copy):
    (copy.root / ".git").unlink()


def _relative_outside(tmp_path, copy):
    fake = made_git_dir(tmp_path, copy.branch or "", tmp_path / "outside-gitdir")
    point(copy.root, f"gitdir: {os.path.relpath(fake, copy.root)}\n")


def _another_repository(tmp_path, copy):
    other = tmp_path / "other"
    other.mkdir()
    (other / "a.txt").write_text("one\n")
    repository(other)
    run(other, "worktree", "add", "-q", "-b", copy.branch, str(tmp_path / "other-tree"))
    admin = run(tmp_path / "other-tree", "rev-parse", "--absolute-git-dir")
    point(copy.root, f"gitdir: {admin}\n")


def _commondir_elsewhere(tmp_path, copy):
    fake = made_git_dir(tmp_path, copy.branch or "", tmp_path / "outside-gitdir")
    admin = Path(run(copy.root, "rev-parse", "--absolute-git-dir"))
    (admin / "commondir").write_text(f"{fake}\n")


def _a_link(tmp_path, copy):
    said = (copy.root / ".git").read_text(encoding="utf-8")
    (tmp_path / "pointer").write_text(said, encoding="utf-8")
    (copy.root / ".git").unlink()
    try:
        (copy.root / ".git").symlink_to(tmp_path / "pointer")
    except OSError:  # (Windows without the right to make one: no agent there makes one either)
        pytest.skip("this account cannot make a symbolic link")


def _a_space_before_the_path(tmp_path, copy):
    """git takes what follows "gitdir: " as it is: one more space makes it a path under the
    worktree, `<tree>/ /<the real path>`, where the agent's script put a git folder of its own."""
    said = (copy.root / ".git").read_text(encoding="utf-8").removeprefix("gitdir: ").rstrip("\r\n")
    real = Path(said)
    # (Windows takes no folder named " ": there git finds nothing at that path, and fails.)
    if sys.platform != "win32":
        made_git_dir(tmp_path, copy.branch or "", copy.root / " " / real.relative_to(real.anchor))
    point(copy.root, f"gitdir:  {said}\n")


def _too_long(tmp_path, copy):
    said = (copy.root / ".git").read_text(encoding="utf-8").rstrip("\r\n")
    point(copy.root, said + "\n" * 5000)


def _admin_gone(tmp_path, copy):
    # (half removed: git's record of it in the project went - `git worktree prune` - its folder not)
    shutil.rmtree(run(copy.root, "rev-parse", "--absolute-git-dir"))


@pytest.mark.parametrize(
    "spoil",
    [
        _folder,
        _missing,
        _relative_outside,
        _another_repository,
        _commondir_elsewhere,
        _a_link,
        _a_space_before_the_path,
        _too_long,
        _admin_gone,
    ],
)
def test_a_git_pointer_not_into_the_projects_own_worktrees_is_refused(tmp_path, spoil):
    project, runtime, copy = branch_copy(tmp_path)
    spoil(tmp_path, copy)
    refused_and_quiet(tmp_path, project, copy, lambda: commit(copy, runtime))
    # (the start's sweep keeps a worktree its look gets no answer from: `copy_git.may_hold_work`)
    assert "not the one KOLONİ made" in (git.unsaved(copy.root) or "")
    if spoil is _another_repository:
        assert run(tmp_path / "other", "rev-parse", copy.branch) == run(
            tmp_path / "other", "rev-parse", "main"
        )


def _as_is(path: Path) -> Path:
    return path


def _other_case(path: Path) -> Path:
    # (Windows and macOS take a path in any case; Linux does not, and KOLONİ never makes one so.)
    return Path(str(path).swapcase()) if sys.platform == "win32" else path


def _relative_pointer(path: Path) -> Path:
    said = (path / ".git").read_text(encoding="utf-8").removeprefix("gitdir:").strip()
    point(path, f"gitdir: {os.path.relpath(said, path)}\n")  # (worktree.useRelativePaths)
    return path


@pytest.mark.parametrize("place", ["proj", "my proj"])
@pytest.mark.parametrize("form", [_as_is, _other_case, _relative_pointer])
def test_a_worktree_as_koloni_made_it_still_commits(tmp_path, place, form):
    project, runtime, copy = branch_copy(tmp_path, place)
    tree = form(copy.root)
    (copy.root / "a.txt").write_text("changed\n")
    assert git.commit_branch(tree, copy.branch, ["a.txt"], "w", runtime / "no-hooks")
    assert run(project, "show", f"{copy.branch}:a.txt") == "changed"
    assert git.unsaved(tree) is None


def test_a_plain_repository_is_looked_at_as_before(tmp_path):
    project = tmp_path / "proj"
    project.mkdir()
    (project / "a.txt").write_text("one\n")
    repository(project)
    assert git.unsaved(project) is None
    (project / "a.txt").write_text("two\n")
    assert "1 file changed" in (git.unsaved(project) or "")
