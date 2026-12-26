"""K48: an agent's work put into the user's folder on top of what is not committed, and taken back
out (`git.put_on_top`, `git.take_off`) - on real repositories, each made by its test."""

import os
import shutil
import sys

import pytest

from app import git
from app.workspace import Workspace, copies
from tests.test_git_view import repo as repo  # (a fixture)
from tests.test_git_view import run
from tests.test_take_in_scenarios import needs_git

pytestmark = needs_git


@pytest.fixture
def begun(repo, tmp_path):
    """The user's folder with work not committed (a.txt, mine.txt), and an agent's branch begun
    from it as it was."""
    run(repo, "config", "core.autocrlf", "false")
    (repo / "bin.dat").write_bytes(bytes(range(256)))
    (repo / "old name.txt").write_bytes(b"to be renamed\n")
    (repo / "gone.txt").write_bytes(b"to go\n")
    (repo / ".gitignore").write_bytes(b"*.log\n")
    run(repo, "add", "-A")
    run(repo, "commit", "-q", "-m", "more")
    (repo / "a.txt").write_bytes(b"a\nmine, not committed\n")
    (repo / "mine.txt").write_bytes(b"mine, new\n")
    return copies.make_branch(repo, tmp_path / "runtime", "agent1", "Work")


def committed(copy, tmp_path):
    paths = [path for path, _kind, _state in copy.changes()]
    assert git.commit_branch(copy.root, copy.branch, paths, "work", tmp_path / "no-hooks")
    return git.branch_look(copy.project, copy.branch, copy.start, copy.snapshot_sha)


def put(copy, look, tmp_path):
    kept = tmp_path / "runtime" / "put-in" / "card"
    return git.put_on_top(copy.project, look["since"], look["tip"], list(look["files"]), kept), kept


def folder(root):
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file() and not {".git", ".koloni"} & set(path.relative_to(root).parts)
    }


def git_state(root):
    """All of git a put may not touch: HEAD, its branches' commits but KOLONİ's, index, stash."""
    return (
        run(root, "rev-parse", "HEAD"),
        run(root, "ls-files", "-s"),
        run(root, "stash", "list"),
        run(root, "diff", "--cached"),
    )


def test_every_kind_of_change_lands_uncommitted_and_goes_back(begun, repo, tmp_path):
    work = begun.root
    (work / "a.txt").write_bytes(b"a\nmine, not committed\nthe agent's\n")
    (work / "mine.txt").write_bytes(b"mine, new\nand more\n")
    (work / "bin.dat").write_bytes(bytes(reversed(range(256))))
    (work / "old name.txt").rename(work / "new name.txt")
    (work / "gone.txt").unlink()
    (work / "deep" / "er").mkdir(parents=True)
    (work / "deep" / "er" / "made é.txt").write_bytes(b"new\n")
    look = committed(begun, tmp_path)
    run(repo, "add", "mine.txt")  # (staged by the user meanwhile: stays staged as it was)
    was, state = folder(repo), git_state(repo)
    (files, no_bit), kept = put(begun, look, tmp_path)
    assert sorted(files) == sorted(look["files"]) and no_bit == []
    assert folder(repo) == folder(work)
    assert git_state(repo) == state
    assert sorted(git.take_off(repo, kept)) == sorted(files)
    assert folder(repo) == was and git_state(repo) == state
    assert not (repo / "deep").exists()


def test_a_file_changed_since_the_agent_began_puts_nothing_in(begun, repo, tmp_path):
    (begun.root / "a.txt").write_bytes(b"the agent's\n")
    (begun.root / "made.txt").write_bytes(b"new\n")
    look = committed(begun, tmp_path)
    (repo / "a.txt").write_bytes(b"a\nmine, not committed\nand since\n")
    was = folder(repo)
    with pytest.raises(git.Refused, match=r"a\.txt changed in the project's folder since"):
        put(begun, look, tmp_path)
    assert folder(repo) == was
    why = git.on_top_why(repo, look["since"], look["tip"], list(look["files"]), tmp_path / "s")
    assert "a.txt" in why and "made.txt" not in why


@pytest.mark.parametrize("name", ["made.txt", "made.log"])
def test_a_new_file_never_goes_over_one_of_the_users(begun, repo, tmp_path, name):
    (begun.root / name).write_bytes(b"the agent's\n")
    run(begun.root, "add", "-f", name)
    run(begun.root, "commit", "-q", "-m", "its own")
    look = git.branch_look(repo, begun.branch, begun.start, begun.snapshot_sha)
    (repo / name).write_bytes(b"the user's\n")
    with pytest.raises(git.Refused, match="of its own"):
        put(begun, look, tmp_path)
    assert (repo / name).read_bytes() == b"the user's\n"


def test_a_file_deleted_by_the_user_since_is_changed(begun, repo, tmp_path):
    (begun.root / "gone.txt").write_bytes(b"kept after all\n")
    look = committed(begun, tmp_path)
    (repo / "gone.txt").unlink()
    with pytest.raises(git.Refused, match=r"gone\.txt changed"):
        put(begun, look, tmp_path)
    assert not (repo / "gone.txt").exists()


def test_the_line_ends_the_folder_has_are_kept(repo, tmp_path):
    """A checkout with CRLF, and beside it a file an editor left with LF."""
    run(repo, "config", "core.autocrlf", "true")
    (repo / "crlf.txt").write_bytes(b"one\r\ntwo\r\n")
    (repo / "lf.txt").write_bytes(b"one\ntwo\n")
    copy = copies.make_branch(repo, tmp_path / "runtime", "agent1", "Work")
    for name in ("crlf.txt", "lf.txt"):
        data = (copy.root / name).read_bytes()
        (copy.root / name).write_bytes(data + b"three" + data[3:].partition(b"t")[0])
    look = committed(copy, tmp_path)
    was = folder(repo)
    _files, kept = put(copy, look, tmp_path)
    assert (repo / "crlf.txt").read_bytes() == b"one\r\ntwo\r\nthree\r\n"
    assert (repo / "lf.txt").read_bytes() == b"one\ntwo\nthree\n"
    git.take_off(repo, kept)
    assert folder(repo) == was


def test_the_executable_bit(begun, repo, tmp_path):
    run(begun.root, "update-index", "--chmod=+x", "a.txt")
    run(begun.root, "commit", "-q", "-m", "runs")
    look = git.branch_look(repo, begun.branch, begun.start, begun.snapshot_sha)
    was = (repo / "a.txt").stat().st_mode
    (files, no_bit), kept = put(begun, look, tmp_path)
    assert files == ["a.txt"]
    if sys.platform == "win32":
        assert no_bit == ["a.txt"]
        return
    assert no_bit == [] and os.access(repo / "a.txt", os.X_OK)
    git.take_off(repo, kept)
    assert (repo / "a.txt").stat().st_mode == was


def test_a_rename_of_case_alone_or_a_link_is_not_put_in(begun, repo, tmp_path):
    run(begun.root, "mv", "gone.txt", "Gone.txt")
    run(begun.root, "commit", "-q", "-m", "case")
    look = git.branch_look(repo, begun.branch, begun.start, begun.snapshot_sha)
    was = folder(repo)
    if (repo / "GONE.txt").exists():  # (a file system that tells no case)
        with pytest.raises(git.Refused):
            put(begun, look, tmp_path)
        assert folder(repo) == was
    oid = run(begun.root, "rev-parse", "HEAD:a.txt")
    run(begun.root, "update-index", "--add", "--cacheinfo", f"120000,{oid},link")
    run(begun.root, "commit", "-q", "-m", "link")
    look = git.branch_look(repo, begun.branch, begun.start, begun.snapshot_sha)
    with pytest.raises(git.Refused, match="link: a link or a submodule"):
        put(begun, look, tmp_path)
    assert folder(repo) == was


@pytest.mark.parametrize("how", ["saved", "refused"])
def test_a_write_that_breaks_off_takes_all_of_it_back(begun, repo, tmp_path, monkeypatch, how):
    """The user's editor saves a file between the check and its write; or the disk refuses one."""
    for name in ("a.txt", "bin.dat", "new.txt"):
        (begun.root / name).write_bytes(b"the agent's\n")
    look = committed(begun, tmp_path)
    was, wrote = folder(repo), git._write

    def write(ws, path, data, new):
        if path == "new.txt" and how == "refused":
            raise PermissionError(13, "held by another program")
        wrote(ws, path, data, new)
        if path == "a.txt" and how == "saved":
            (repo / "bin.dat").write_bytes(b"saved by the user\n")

    monkeypatch.setattr(git, "_write", write)
    with pytest.raises(git.Refused, match="nothing was put in"):
        put(begun, look, tmp_path)
    assert folder(repo) == was | ({"bin.dat": b"saved by the user\n"} if how == "saved" else {})


def test_what_was_saved_over_the_agents_file_stays_and_the_first_is_kept(
    begun, repo, tmp_path, monkeypatch
):
    for name in ("a.txt", "bin.dat"):
        (begun.root / name).write_bytes(b"the agent's\n")
    look = committed(begun, tmp_path)
    first, wrote = (repo / "a.txt").read_bytes(), git._write

    def write(ws, path, data, new):
        wrote(ws, path, data, new)
        if path == "bin.dat":
            (repo / "a.txt").write_bytes(b"saved by the user\n")

    monkeypatch.setattr(git, "_write", write)
    kept = tmp_path / "runtime" / "put-in" / "card"
    with pytest.raises(git.Refused, match=r"a\.txt changed meanwhile too and stays"):
        put(begun, look, tmp_path)
    assert (repo / "a.txt").read_bytes() == b"saved by the user\n"
    assert (repo / "bin.dat").read_bytes() == bytes(range(256))
    assert first in [one.read_bytes() for one in kept.iterdir()]


def test_one_cut_off_half_way_goes_back_before_the_next(begun, repo, tmp_path, monkeypatch):
    """KOLONİ died after its first file: the next put begins from the folder as it was."""
    for name in ("a.txt", "bin.dat"):
        (begun.root / name).write_bytes(b"the agent's\n")
    look = committed(begun, tmp_path)
    was, wrote = folder(repo), git._write

    class Died(BaseException):
        pass

    def write(ws, path, data, new):
        wrote(ws, path, data, new)
        raise Died

    with monkeypatch.context() as patch:
        patch.setattr(git, "_write", write)
        with pytest.raises(Died):
            put(begun, look, tmp_path)
    assert folder(repo) != was
    _files, kept = put(begun, look, tmp_path)
    assert (repo / "bin.dat").read_bytes() == b"the agent's\n"
    git.take_off(repo, kept)
    assert folder(repo) == was


def test_undo_only_where_every_file_is_as_it_was_put_in(begun, repo, tmp_path):
    (begun.root / "a.txt").write_bytes(b"the agent's\n")
    (begun.root / "made.txt").write_bytes(b"new\n")
    look = committed(begun, tmp_path)
    _files, kept = put(begun, look, tmp_path)
    (repo / "made.txt").write_bytes(b"new\nand the user's\n")
    held = folder(repo)
    with pytest.raises(git.Refused, match=r"^made\.txt changed since it was put in"):
        git.take_off(repo, kept)
    assert folder(repo) == held
    (repo / "made.txt").write_bytes(b"new\n")
    git.take_off(repo, kept)
    assert not (repo / "made.txt").exists()
    git.take_off(repo, kept)  # (cut off before its card said so: again, the same)
    shutil.rmtree(kept)
    with pytest.raises(git.Refused, match="no longer kept"):
        git.take_off(repo, kept)


def test_a_hard_link_is_not_written_through(begun, repo, tmp_path):
    other = tmp_path / "elsewhere.txt"
    os.link(repo / "a.txt", other)
    (begun.root / "a.txt").write_bytes(b"the agent's\n")
    look = committed(begun, tmp_path)
    with pytest.raises(git.Refused, match="hard link"):
        put(begun, look, tmp_path)
    assert b"mine, not committed" in other.read_bytes()


def test_a_branch_from_the_last_commit(repo, tmp_path):
    """Its base is where it parted from the user's branch."""
    copy = copies.make_branch(repo, tmp_path / "runtime", "agent1", "Work")
    (copy.root / "a.txt").write_bytes((copy.root / "a.txt").read_bytes() + b"more\n")
    look = committed(copy, tmp_path)
    since = git.merge_base(repo, "HEAD", look["tip"])
    kept = tmp_path / "k" / "card"
    git.put_on_top(repo, since, look["tip"], list(look["files"]), kept)
    assert (repo / "a.txt").read_bytes() == (copy.root / "a.txt").read_bytes()
    assert Workspace(repo).root == repo.resolve()
