"""A branch's worktree whose `.git` file an agent's own script rewrote (a command that names
nothing git-ish, `python tools/gen.py`): KOLONİ runs no git of its own there - its commit, its
merge-in, its look - unless the file still leads into the project's own git folder's
`worktrees/` (`git._own_tree`). The case a reviewer's probe showed: `.git` pointed at a git
folder the agent made, a partial clone whose `remote.origin.uploadpack` names a program, and
KOLONİ's `commit_branch` ran that program on the host (with commands in Docker: past the wall).
Every repository here is the test's own, in its folder; git reads no settings of the user's."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from app import git
from app.shell import git_looks
from app.workspace import copies
from tests.conftest import scaled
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


def armed(tmp_path, tree: Path) -> None:
    """The control: git itself, run plainly in the spoilt worktree (no `GIT_NO_LAZY_FETCH`), runs
    the trap's program - so a quiet KOLONİ is the check's doing, on this platform too."""
    env = {key: value for key, value in os.environ.items() if key != "GIT_NO_LAZY_FETCH"}
    subprocess.run(
        ["git", "diff", "--cached", "--name-only"],
        cwd=tree,
        env=env,
        capture_output=True,
        timeout=scaled(60),
    )
    assert (tmp_path / "MARKER").exists()
    (tmp_path / "MARKER").unlink()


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
    assert "no longer leads to this project's git" in (git.unsaved(copy.root) or "")
    assert not (tmp_path / "MARKER").exists()
    assert {one: one.read_bytes() for one in tips} == tips  # (nothing committed in its own either)
    armed(tmp_path, copy.root)


def _folder(tmp_path, copy):
    (copy.root / ".git").unlink()
    made_git_dir(tmp_path, copy.branch or "", copy.root / ".git")
    return True


def _missing(tmp_path, copy):
    (copy.root / ".git").unlink()


def _relative_outside(tmp_path, copy):
    fake = made_git_dir(tmp_path, copy.branch or "", tmp_path / "outside-gitdir")
    point(copy.root, f"gitdir: {os.path.relpath(fake, copy.root)}\n")
    return True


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
    return True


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
    return sys.platform != "win32"


def _too_long(tmp_path, copy):
    said = (copy.root / ".git").read_text(encoding="utf-8").rstrip("\r\n")
    point(copy.root, said + "\n" * 5000)


def _another_worktrees_git(tmp_path, copy):
    # (the same repository's, another agent's: its git folder's `gitdir` leads to that one's tree)
    other = copies.make_branch(copy.project, tmp_path / "runtime", "agent2", "Other")
    point(copy.root, (other.root / ".git").read_text(encoding="utf-8"))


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
        _another_worktrees_git,
        _admin_gone,
    ],
)
def test_a_git_pointer_not_into_the_projects_own_worktrees_is_refused(tmp_path, spoil):
    project, runtime, copy = branch_copy(tmp_path)
    trapped = spoil(tmp_path, copy)
    refused_and_quiet(tmp_path, project, copy, lambda: commit(copy, runtime))
    # (the start's sweep keeps a worktree its look gets no answer from: `copy_git.may_hold_work`)
    assert "no longer leads to this project's git" in (git.unsaved(copy.root) or "")
    if trapped:
        armed(tmp_path, copy.root)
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


def test_a_git_file_rewritten_after_the_check_is_never_read(tmp_path, monkeypatch):
    """A process the agent left running flips `.git` the moment the check has answered: every
    git of the commit after it is told the git folder checked, and never reads the file."""
    project, runtime, copy = branch_copy(tmp_path)
    made_git_dir(tmp_path, copy.branch or "", copy.root / "x-gitdir")
    checked = git._own_tree

    def flips_after(tree):
        admin = checked(tree)
        point(tree, "gitdir: x-gitdir\n")
        return admin

    monkeypatch.setattr(git, "_own_tree", flips_after)
    (copy.root / "a.txt").write_text("changed\n")
    assert commit(copy, runtime)
    assert not (tmp_path / "MARKER").exists()
    assert run(project, "show", f"{copy.branch}:a.txt") == "changed"
    armed(tmp_path, copy.root)


def test_the_looks_in_a_repointed_tree_run_nothing_on_a_git_with_no_lazy_fetch_switch(
    tmp_path, monkeypatch
):
    """A git older than 2.45 knows no `GIT_NO_LAZY_FETCH`; `-c protocol.allow=never` is beaten
    by the made folder's own `protocol.file.allow=always`. The looks are pinned all the same."""
    project, _runtime, copy = branch_copy(tmp_path)
    start = run(project, "rev-parse", "main")
    made_git_dir(tmp_path, copy.branch or "", copy.root / "x-gitdir")
    point(copy.root, "gitdir: x-gitdir\n")
    monkeypatch.delenv("GIT_NO_LAZY_FETCH", raising=False)
    monkeypatch.setattr(git, "UNASKED_ENV", {})
    monkeypatch.setattr(git_looks, "UNASKED_ENV", {})
    assert git.committed_since(copy.root, start) == []
    assert git.where(copy.root) is None  # ("git did not say", each)
    assert git.unsaved(copy.root)
    assert git_looks.not_committed(copy.root) is None
    assert git_looks.left_out(copy.root) is None
    (copy.root / "sub").mkdir()  # (a git started in a folder of the worktree is held to it too)
    git.run([git.find() or "git", "diff", "--cached", "--name-only"], copy.root / "sub", 60.0)
    assert not (tmp_path / "MARKER").exists()
    # (and the git folder it is told then is none from any folder: not `nul/…` on Windows)
    assert os.path.isabs(git.NOWHERE) and not os.path.lexists(git.NOWHERE)
    armed(tmp_path, copy.root)


@pytest.fixture
def outside(monkeypatch):
    """`make_branch`'s other place: the worktree outside the project (its `.koloni` a link)."""
    real = copies.in_project
    monkeypatch.setattr(
        copies,
        "in_project",
        lambda project, root, area: None if area == copies.WORKTREES else real(project, root, area),
    )
    monkeypatch.setattr(copies, "_clear", lambda place: True)


def test_a_worktree_outside_its_project_commits_and_is_held_to_it(tmp_path, outside):
    project, runtime, copy = branch_copy(tmp_path)
    assert not copy.root.is_relative_to(project)
    assert git._project_of(copy.root) == copy.project  # (its record's, `copies.Copy`)
    (copy.root / "a.txt").write_text("changed\n")
    assert commit(copy, runtime)
    assert run(project, "show", f"{copy.branch}:a.txt") == "changed"
    assert git.unsaved(copy.root) is None
    made_git_dir(tmp_path, copy.branch or "", copy.root / "x-gitdir")
    point(copy.root, "gitdir: x-gitdir\n")
    refused_and_quiet(tmp_path, project, copy, lambda: commit(copy, runtime))
    assert "no longer leads to this project's git" in (git.unsaved(copy.root) or "")
    armed(tmp_path, copy.root)


@pytest.mark.parametrize("far", ["//koloni-far-host/share/x", r"\\koloni-far-host\share\x"])
def test_a_pointer_to_a_network_share_is_refused_unlooked_at(tmp_path, monkeypatch, far):
    """Looked at, a share's path makes this machine dial its host: it is refused by its name."""
    project, runtime, copy = branch_copy(tmp_path)
    point(copy.root, f"gitdir: {far}\n")

    def never_there(real):
        def looked(path, *given, **more):
            assert "koloni-far-host" not in os.fspath(path), path
            return real(path, *given, **more)

        return looked

    for owner, name in ((os, "stat"), (os, "lstat"), (os.path, "realpath"), (os.path, "samefile")):
        monkeypatch.setattr(owner, name, never_there(getattr(owner, name)))
    refused_and_quiet(tmp_path, project, copy, lambda: commit(copy, runtime))
    assert "no longer leads to this project's git" in (git.unsaved(copy.root) or "")


def test_after_a_restart_a_worktree_outside_its_project_is_held_to_it_again(
    tmp_path, outside, monkeypatch
):
    """The record of where its project is lives in the process: once its branch is named again
    from KOLONİ's records (`_as_branch` - an agent told to go on), its commit goes as before."""
    from app.agent.merge import _as_branch

    project, runtime, copy = branch_copy(tmp_path)
    monkeypatch.setattr(git, "_VOUCHED", {})  # (a restart)
    (copy.root / "a.txt").write_text("changed\n")
    with pytest.raises(git.Refused):
        commit(copy, runtime)
    record = {"branch": copy.branch, "start": copy.start, "snapshot": copy.snapshot_sha}
    assert commit(_as_branch(copy, record), runtime)
    assert run(project, "show", f"{copy.branch}:a.txt") == "changed"
    made_git_dir(tmp_path, copy.branch or "", copy.root / "x-gitdir")
    point(copy.root, "gitdir: x-gitdir\n")
    refused_and_quiet(tmp_path, project, copy, lambda: commit(copy, runtime))
    armed(tmp_path, copy.root)


def test_a_project_that_is_itself_a_worktree_of_koloni_holds_its_own_agents_worktrees(tmp_path):
    """Someone opens an agent's worktree as a project: its own agents' worktrees are inside it,
    and each git there is held to the innermost one KOLONİ made."""
    project, runtime, outer = branch_copy(tmp_path)
    inner = copies.make_branch(outer.root, runtime, "agent2", "Inner")
    assert inner.root.is_relative_to(outer.root)
    (inner.root / "a.txt").write_text("inner\n")
    assert git.commit_branch(inner.root, inner.branch, ["a.txt"], "w", runtime / "no-hooks")
    assert run(project, "show", f"{inner.branch}:a.txt") == "inner"
    assert git.unsaved(inner.root) is None
    (outer.root / "a.txt").write_text("outer\n")
    assert commit(outer, runtime)
    assert run(project, "show", f"{outer.branch}:a.txt") == "outer"
