"""K48: an agent's work put into the user's folder on top of what is not committed, and taken back
out (`git.put_on_top`, `git.take_off`) - on real repositories, each made by its test."""

import json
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


class Killed(BaseException):
    """KOLONİ is gone, in the middle of a write."""


def killed_in(monkeypatch, path, least):
    """KOLONİ dies with `least` bytes of `path` written."""
    real = Workspace._write_bytes

    def write(ws, target, data):
        if target.name == path:
            target.write_bytes(data[:least])
            raise Killed
        real(ws, target, data)

    return monkeypatch.setattr(Workspace, "_write_bytes", write)


@pytest.mark.parametrize("least", [0, 5])
@pytest.mark.parametrize("undo", [False, True])
def test_a_file_koloni_died_writing_is_its_own_not_the_users(
    begun, repo, tmp_path, monkeypatch, undo, least
):
    for name in ("a.txt", "bin.dat"):
        (begun.root / name).write_bytes(b"the agent's\n")
    look, was = committed(begun, tmp_path), folder(repo)
    if undo:
        _files, kept = put(begun, look, tmp_path)
    with monkeypatch.context() as patch, pytest.raises(Killed):
        killed_in(patch, "bin.dat", least)
        git.take_off(repo, kept) if undo else put(begun, look, tmp_path)
    assert len((repo / "bin.dat").read_bytes()) == least
    if undo:
        assert git.take_off(repo, kept) == ["a.txt", "bin.dat"]
    assert git.half_back(repo, tmp_path / "runtime" / "put-in" / "card") == ""
    assert folder(repo) == was
    _files, kept = put(begun, look, tmp_path)
    # Only what KOLONİ was writing: the user's own cut of a file that was whole stays theirs.
    (repo / "bin.dat").write_bytes(b"the agent")
    with pytest.raises(git.Refused, match=r"^bin\.dat changed since it was put in"):
        git.take_off(repo, kept)


def test_an_empty_file_the_user_makes_in_that_instant_is_not_deleted(
    begun, repo, tmp_path, monkeypatch
):
    (begun.root / "made.txt").write_bytes(b"the agent's\n")
    look, wrote = committed(begun, tmp_path), git._write

    def write(ws, path, data, new):
        (repo / path).touch()
        wrote(ws, path, data, new)

    monkeypatch.setattr(git, "_write", write)
    with pytest.raises(git.Refused, match=r"made\.txt is empty: .* delete it if it is not yours$"):
        put(begun, look, tmp_path)
    assert (repo / "made.txt").read_bytes() == b""


def test_a_new_file_koloni_died_making_is_said_till_it_is_deleted(
    begun, repo, tmp_path, monkeypatch
):
    (begun.root / "made.txt").write_bytes(b"the agent's\n")
    look, was = committed(begun, tmp_path), folder(repo)

    def died(ws, path, _data, _new):
        (ws.root / path).touch()
        raise Killed

    with monkeypatch.context() as patch, pytest.raises(Killed):
        patch.setattr(git, "_write", died)
        put(begun, look, tmp_path)
    with pytest.raises(git.Refused, match=r"half way: .* delete it if it is not yours$"):
        put(begun, look, tmp_path)
    (repo / "made.txt").unlink()
    _files, kept = put(begun, look, tmp_path)
    # The user's own emptying of a file that was whole is theirs, and not said to be KOLONİ's.
    (repo / "made.txt").write_bytes(b"")
    with pytest.raises(git.Refused, match=r"^made\.txt changed since") as refused:
        git.take_off(repo, kept)
    assert "is empty" not in str(refused.value)
    (repo / "made.txt").unlink()
    git.take_off(repo, kept)
    assert folder(repo) == was


def test_what_the_user_wrote_over_a_half_written_file_stays(begun, repo, tmp_path, monkeypatch):
    (begun.root / "bin.dat").write_bytes(b"the agent's\n")
    look = committed(begun, tmp_path)
    with monkeypatch.context() as patch, pytest.raises(Killed):
        killed_in(patch, "bin.dat", 5)
        put(begun, look, tmp_path)
    (repo / "bin.dat").write_bytes(b"the user's\n")
    with pytest.raises(git.Refused, match=r"broke off half way: bin\.dat changed since"):
        put(begun, look, tmp_path)
    assert (repo / "bin.dat").read_bytes() == b"the user's\n"


def test_an_undo_of_a_half_written_file_that_breaks_off_leaves_it_whole(
    begun, repo, tmp_path, monkeypatch
):
    for name in ("a.txt", "bin.dat"):
        (begun.root / name).write_bytes(b"the agent's\n")
    look, was = committed(begun, tmp_path), folder(repo)
    with monkeypatch.context() as patch, pytest.raises(Killed):
        killed_in(patch, "bin.dat", 5)
        put(begun, look, tmp_path)
    kept, wrote = tmp_path / "runtime" / "put-in" / "card", git._write

    def write(ws, path, data, new):
        if path == "bin.dat" and refuses:
            refuses.pop()
            raise PermissionError(13, "held by another program")
        wrote(ws, path, data, new)

    refuses = [1]
    monkeypatch.setattr(git, "_write", write)
    assert "nothing was taken back" in git.half_back(repo, kept)
    assert git.half_back(repo, kept) == "" and folder(repo) == was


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


def test_a_hard_link_is_not_deleted_either(begun, repo, tmp_path):
    """Undo would make another file, no more the same as its other name."""
    other = tmp_path / "elsewhere.txt"
    os.link(repo / "a.txt", other)
    (begun.root / "a.txt").unlink()
    look = committed(begun, tmp_path)
    with pytest.raises(git.Refused, match="hard link"):
        put(begun, look, tmp_path)
    assert os.path.samefile(repo / "a.txt", other)


@pytest.mark.skipif(sys.platform == "win32", reason="Windows keeps no executable bit")
def test_nor_is_its_executable_bit(begun, repo, tmp_path):
    other = tmp_path / "elsewhere.txt"
    os.link(repo / "a.txt", other)
    run(begun.root, "update-index", "--chmod=+x", "a.txt")
    run(begun.root, "commit", "-q", "-m", "runs")
    look = git.branch_look(repo, begun.branch, begun.start, begun.snapshot_sha)
    was = other.stat().st_mode
    with pytest.raises(git.Refused, match="hard link"):
        put(begun, look, tmp_path)
    assert other.stat().st_mode == was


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


def test_undo_refused_says_where_the_first_text_is(begun, repo, tmp_path):
    (begun.root / "a.txt").write_bytes(b"the agent's\n")
    look = committed(begun, tmp_path)
    first = (repo / "a.txt").read_bytes()
    _files, kept = put(begun, look, tmp_path)
    (repo / "a.txt").write_bytes(b"the agent's\nand the user's\n")
    with pytest.raises(git.Refused) as refused:
        git.take_off(repo, kept)
    assert str(refused.value).endswith(f"held before is in {kept}")
    assert (kept / "0-a.txt").read_bytes() == first


def test_an_undo_asked_again_writes_nothing(begun, repo, tmp_path):
    """KOLONİ died after the files were back, before the card said so; the user went on."""
    (begun.root / "a.txt").write_bytes(b"the agent's\n")
    look = committed(begun, tmp_path)
    _files, kept = put(begun, look, tmp_path)
    assert git.take_off(repo, kept) == ["a.txt"]
    for text in (b"the agent's\n", b"the user's next\n"):
        (repo / "a.txt").write_bytes(text)
        assert git.take_off(repo, kept) == ["a.txt"]
        assert (repo / "a.txt").read_bytes() == text
    assert git.half_back(repo, kept) == "" and not kept.exists()
    assert (repo / "a.txt").read_bytes() == b"the user's next\n"


def test_a_record_that_does_not_name_what_it_kept(begun, repo, tmp_path):
    (begun.root / "a.txt").write_bytes(b"the agent's\n")
    look = committed(begun, tmp_path)
    first = (repo / "a.txt").read_bytes()
    _files, kept = put(begun, look, tmp_path)
    record = json.loads((kept / git.RECORD).read_text("utf-8"))
    for at, one in enumerate(record["files"]):
        (kept / one.pop("kept")).rename(kept / str(at))
    (kept / git.RECORD).write_text(json.dumps(record), encoding="utf-8")
    assert git.take_off(repo, kept) == ["a.txt"]
    assert (repo / "a.txt").read_bytes() == first


ODD = ["", "[]", "{}", '{"files": [1], "folders": []}', '{"files": [{"path": "a"}], "folders": []}']


@pytest.mark.parametrize("text", ODD)
def test_an_odd_record_is_refused_and_stays(repo, tmp_path, text):
    (tmp_path / git.RECORD).write_text(text, encoding="utf-8")
    with pytest.raises(git.Refused, match="no longer kept"):
        git.take_off(repo, tmp_path)
    assert "no longer kept" in git.half_back(repo, tmp_path)
    assert (tmp_path / git.RECORD).read_text("utf-8") == text


def test_a_put_that_broke_off_with_a_file_saved_since_says_so(begun, repo, tmp_path):
    for name in ("a.txt", "bin.dat"):
        (begun.root / name).write_bytes(b"the agent's\n")
    look = committed(begun, tmp_path)
    put(begun, look, tmp_path)  # (as if KOLONİ died before its card said so)
    (repo / "bin.dat").write_bytes(b"saved by the user\n")
    held = folder(repo)
    with pytest.raises(git.Refused, match=r"^an earlier try .* half way: bin\.dat changed since"):
        put(begun, look, tmp_path)
    assert folder(repo) == held


def test_a_file_made_between_the_look_and_the_write_is_not_written_over(
    begun, repo, tmp_path, monkeypatch
):
    (begun.root / "made.txt").write_bytes(b"the agent's\n")
    look, wrote = committed(begun, tmp_path), git._write

    def write(ws, path, data, new):
        (repo / path).write_bytes(b"the user's, just now\n")
        wrote(ws, path, data, new)

    monkeypatch.setattr(git, "_write", write)
    with pytest.raises(git.Refused, match="is there already"):
        put(begun, look, tmp_path)
    assert (repo / "made.txt").read_bytes() == b"the user's, just now\n"


@pytest.mark.parametrize("how", ["saved", "refused"])
def test_an_undo_that_breaks_off_takes_nothing_back(begun, repo, tmp_path, monkeypatch, how):
    """The user saves the last file while Undo writes the first ones; or the disk refuses it."""
    for name in ("a.txt", "bin.dat", "z.txt"):
        (begun.root / name).write_bytes(b"the agent's\n")
    (begun.root / "b").mkdir()
    (begun.root / "b" / "made.txt").write_bytes(b"new\n")
    (begun.root / "gone.txt").unlink()
    look, wrote = committed(begun, tmp_path), git._write
    _files, kept = put(begun, look, tmp_path)
    was, saved = folder(repo), {"z.txt": b"saved by the user\n"} if how == "saved" else {}

    def write(ws, path, data, new):
        if path == "z.txt":
            raise PermissionError(13, "held by another program")
        wrote(ws, path, data, new)
        if saved and path == "gone.txt":
            (repo / "z.txt").write_bytes(saved["z.txt"])

    with monkeypatch.context() as patch:
        patch.setattr(git, "_write", write)
        with pytest.raises(git.Refused, match="nothing was taken back") as refused:
            git.take_off(repo, kept)
    assert saved == {} or str(refused.value).startswith("z.txt changed as it was taken back")
    assert folder(repo) == was | saved
    (repo / "z.txt").write_bytes(b"the agent's\n")
    git.take_off(repo, kept)
    assert not (repo / "b").exists() and (repo / "gone.txt").read_bytes() == b"to go\n"
    assert (repo / "bin.dat").read_bytes() == bytes(range(256))


def test_an_undo_that_breaks_off_leaves_what_was_saved_meanwhile(
    begun, repo, tmp_path, monkeypatch
):
    for name in ("a.txt", "bin.dat"):
        (begun.root / name).write_bytes(b"the agent's\n")
    look, wrote = committed(begun, tmp_path), git._write
    _files, kept = put(begun, look, tmp_path)

    def write(ws, path, data, new):
        wrote(ws, path, data, new)
        for name in ("a.txt", "bin.dat"):
            (repo / name).write_bytes(b"saved by the user\n")

    monkeypatch.setattr(git, "_write", write)
    with pytest.raises(git.Refused, match=r"a\.txt changed meanwhile too and stays"):
        git.take_off(repo, kept)
    assert (repo / "a.txt").read_bytes() == b"saved by the user\n"
    assert (repo / "bin.dat").read_bytes() == b"saved by the user\n"


@pytest.mark.skipif(sys.platform == "win32", reason="Windows keeps no such mode")
def test_a_mode_the_user_set_after_the_put_in_stays(begun, repo, tmp_path):
    for name in ("a.txt", "bin.dat"):
        (begun.root / name).write_bytes(b"the agent's\n")
    (begun.root / "bin.dat").chmod(0o755)
    look = committed(begun, tmp_path)
    was = (repo / "bin.dat").stat().st_mode
    _files, kept = put(begun, look, tmp_path)
    (repo / "a.txt").chmod(0o600)
    git.take_off(repo, kept)
    assert b"mine, not committed" in (repo / "a.txt").read_bytes()
    assert (repo / "a.txt").stat().st_mode & 0o777 == 0o600
    assert (repo / "bin.dat").stat().st_mode == was


def test_a_folder_of_the_users_where_the_agent_made_a_file(begun, repo, tmp_path):
    (begun.root / "made").write_bytes(b"the agent's\n")
    look = committed(begun, tmp_path)
    (repo / "made").mkdir()
    with pytest.raises(git.Refused, match="has made of its own"):
        put(begun, look, tmp_path)


def test_what_only_a_merge_brings_in_is_said_so(begun, repo, tmp_path):
    """A file that becomes a folder, and a folder that becomes a file: nothing changed since."""
    (begun.root / "gone.txt").unlink()
    (begun.root / "gone.txt").mkdir()
    (begun.root / "gone.txt" / "in.txt").write_bytes(b"new\n")
    look, was = committed(begun, tmp_path), folder(repo)
    with pytest.raises(git.Refused) as refused:
        put(begun, look, tmp_path)
    assert str(refused.value).startswith("gone.txt/in.txt: only a merge brings it in")
    assert folder(repo) == was


def test_a_file_under_a_linked_folder_is_a_merges(repo, tmp_path):
    (repo / "sub").mkdir()
    (repo / "sub" / "f.txt").write_bytes(b"f\n")
    run(repo, "add", "-A")
    run(repo, "commit", "-q", "-m", "sub")
    copy = copies.make_branch(repo, tmp_path / "runtime", "agent1", "Work")
    (copy.root / "sub" / "f.txt").write_bytes(b"the agent's\n")
    look = committed(copy, tmp_path)
    since = git.merge_base(repo, "HEAD", look["tip"])
    (repo / "sub").rename(tmp_path / "elsewhere")
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(tmp_path / "elsewhere"), str(repo / "sub"))
    else:
        (repo / "sub").symlink_to(tmp_path / "elsewhere", target_is_directory=True)
    why = git.on_top_why(repo, since, look["tip"], list(look["files"]), tmp_path / "s")
    assert why.startswith("sub/f.txt: only a merge brings it in")
    assert (tmp_path / "elsewhere" / "f.txt").read_bytes() == b"f\n"


def test_a_file_a_filter_writes_is_a_merges(repo, tmp_path):
    """As Git LFS: the folder holds other bytes than git keeps (no program is run by the look)."""
    run(repo, "config", "filter.big.clean", "false")
    run(repo, "config", "filter.big.smudge", "false")
    (repo / ".gitattributes").write_bytes(b"*.big filter=big\n")
    (repo / "f.big").write_bytes(b"kept by git\n")
    run(repo, "-c", "filter.big.clean=", "add", "-A")
    run(repo, "-c", "filter.big.clean=", "commit", "-q", "-m", "big")
    since = run(repo, "rev-parse", "HEAD")
    copy = copies.make_branch(repo, tmp_path / "runtime", "agent1", "Work")
    (copy.root / "f.big").write_bytes(b"the agent's\n")
    look = committed(copy, tmp_path)
    (repo / "f.big").write_bytes(b"as the filter writes it\n")
    why = git.on_top_why(repo, since, look["tip"], ["f.big"], tmp_path / "s")
    assert why.startswith("f.big: only a merge brings it in")


@pytest.mark.parametrize("name", ["x.big", "new.big"])
def test_work_that_changes_which_files_a_filter_writes_is_a_merges(repo, tmp_path, name):
    """The folder's attributes do not know the filter yet: git's own form of it would land there."""
    for one in ("clean", "smudge"):
        run(repo, "config", f"filter.big.{one}", "")
    (repo / "x.big").write_bytes(b"as it is\n")
    run(repo, "add", "-A")
    run(repo, "commit", "-q", "-m", "x")
    since = run(repo, "rev-parse", "HEAD")
    copy = copies.make_branch(repo, tmp_path / "runtime", "agent1", "Work")
    (copy.root / ".gitattributes").write_bytes(b"*.big filter=big\n")
    (copy.root / name).write_bytes(b"the agent's\n")
    look = committed(copy, tmp_path)
    was = folder(repo)
    with pytest.raises(git.Refused, match=r"^\.gitattributes changed, .* only a merge brings"):
        put(copy, {**look, "since": since}, tmp_path)
    assert folder(repo) == was
    for one in ("clean", "smudge"):  # (no filter is set up here: attributes are a file as any)
        run(repo, "config", "--unset", f"filter.big.{one}")
    assert not git.on_top_why(repo, since, look["tip"], list(look["files"]), tmp_path / "s")


def test_a_new_file_a_filter_writes_is_a_merges_too(repo, tmp_path):
    """Else the folder gets what git keeps of it, as Git LFS's pointer, in the file's stead."""
    for name in ("clean", "smudge"):
        run(repo, "config", f"filter.big.{name}", "false")
    (repo / ".gitattributes").write_bytes(b"*.big filter=big\n")
    run(repo, "add", "-A")
    run(repo, "commit", "-q", "-m", "attributes")
    since = run(repo, "rev-parse", "HEAD")
    copy = copies.make_branch(repo, tmp_path / "runtime", "agent1", "Work")
    (copy.root / "new.big").write_bytes(b"the agent's\n")
    look = committed(copy, tmp_path)
    why = git.on_top_why(repo, since, look["tip"], ["new.big"], tmp_path / "s")
    assert why.startswith("new.big: only a merge brings it in")
