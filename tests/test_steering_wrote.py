"""What KOLONİ itself last wrote of a file that steers agents (`workspace.steering_wrote`), as the
security review of T7 asked: a hash is kept, never the file's bytes, and nothing of a branch's
worktree or a working copy under `.koloni/` (the look never walks them). And as the review of
k-geri-alma asked: the record holds only bytes KOLONİ wrote itself, never what the disk holds, and
its key never follows a link; a look waits for KOLONİ's writes under way (`settled`)."""

import os
import sys
import threading
import time
from pathlib import Path

import pytest

from app.agent import merge as agent_merge
from app.agent.merge import _put_back
from app.workspace import koloni, steering_wrote, write_bytes
from app.workspace.project_view import standing as standing_files
from tests.conftest import scaled

# How long one thread waits for another's step here (the look's, KOLONİ's write's): never shorter
# than the run waits it sits inside (`wait_run`'s, `scaled(20)`); 3 minutes on CI.
HAND_OFF = scaled(60)


@pytest.fixture(autouse=True)
def _clean():
    was = dict(steering_wrote.WROTE)
    steering_wrote.WROTE.clear()
    yield
    steering_wrote.WROTE.clear()
    steering_wrote.WROTE.update(was)


def _project(tmp_path: Path) -> tuple[Path, dict[str, bytes], float]:
    """A project whose AGENTS.md holds "old", as a command's look took it as the command started."""
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "AGENTS.md").write_bytes(b"old\n")
    return tmp_path, standing_files(tmp_path), time.monotonic()


def _look(root: Path, before: dict[str, bytes], since: float) -> list:
    """The look after a command that wrote nothing by name: what it took back, by path."""
    return [one[0] for one in _put_back(root, before, set(), since=since)[0]]


def test_a_steering_file_is_kept_as_a_hash_and_still_matches(tmp_path):
    target = tmp_path / "AGENTS.md"
    write_bytes(target, b"be brief\n")
    ((key, (kept, _at)),) = steering_wrote.WROTE.items()
    assert key == steering_wrote.key_of(target) and b"be brief" not in kept and len(kept) == 32
    assert steering_wrote.koloni_wrote(target, b"be brief\n", 0.0)
    assert not steering_wrote.koloni_wrote(target, b"other\n", 0.0)
    # (judged by what the look read alone: the disk is never asked)
    target.write_bytes(b"other\n")
    assert not steering_wrote.koloni_wrote(target, b"other\n", 0.0)
    assert not steering_wrote.koloni_wrote(target, b"be brief\n", time.monotonic() + 60)


@pytest.fixture
def arrived(monkeypatch):
    """(the look waits, it waits or has read, what was under way at each of its reads): the look's
    arrival in `settled`'s wait, so that KOLONİ's write is let go only once the look is there - or
    has read already, as without `settled` - and, by its read of the project (`standing_files` in
    `_put_back`), the keys of KOLONİ's writes under way just then."""
    waiting, onward, reads = threading.Event(), threading.Event(), []

    class Watched(threading.Condition):
        def wait(self, timeout=None):
            waiting.set()
            onward.set()
            return super().wait(timeout)

    monkeypatch.setattr(steering_wrote, "_FLIGHT", Watched())
    real = agent_merge.standing_files

    def read(root):
        with steering_wrote._FLIGHT:
            reads.append(sorted(steering_wrote._UNDER_WAY))
        onward.set()
        return real(root)

    monkeypatch.setattr(agent_merge, "standing_files", read)
    return waiting, onward, reads


def test_a_look_that_comes_while_koloni_writes_a_steering_file_waits_and_takes_nothing_back(
    tmp_path, monkeypatch, arrived
):
    """`write_bytes` empties the file, then writes it: a command's look in another thread that read
    it in between met neither what was there nor what KOLONİ writes, and took KOLONİ's write back as
    the command's - a Keep / Take back card (`test_places`' random run on Linux CI). The look waits
    now for the write to end (`settled`): held emptied until the look waits, nothing is under way
    as it reads."""
    waiting, onward, reads = arrived
    root, before, since = _project(tmp_path)
    emptied, came = threading.Event(), []
    opened = os.fdopen

    class Held:  # (the handle of KOLONİ's write: emptied, it goes on once the look has come)
        def __init__(self, file):
            self.file = file

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            self.file.close()

        def __getattr__(self, name):
            return getattr(self.file, name)

        def write(self, data):
            emptied.set()
            onward.wait(HAND_OFF)
            came.append(waiting.is_set())  # (the look has come, and waits for it)
            return self.file.write(data)

    monkeypatch.setattr(os, "fdopen", lambda *args: Held(opened(*args)))
    writer = threading.Thread(target=write_bytes, args=(root / "AGENTS.md", b"new\n"))
    writer.start()
    assert emptied.wait(HAND_OFF), "KOLONİ's write never emptied the file"
    monkeypatch.setattr(os, "fdopen", opened)
    snapshot, found = dict(before), []
    look = threading.Thread(target=lambda: found.append(_look(root, snapshot, since)))
    look.start()
    _ended(look, writer)
    _waited_and_read_with_none(came, reads)
    assert found == [[]] and (root / "AGENTS.md").read_bytes() == b"new\n", found
    assert snapshot["AGENTS.md"] == b"new\n"  # (what the write left: never b"" adopted)


def test_kolonis_own_dot_koloni_write_met_half_way_by_a_look_takes_nothing_back(
    tmp_path, monkeypatch, arrived
):
    """`koloni.write` writes `<name>.koloni-tmp` beside the file, then moves it into place. A look
    in another thread between the two met that file written aside, on record nowhere: it deleted it,
    asked Keep / Take back as the command's, and KOLONİ's own move then failed - the user's rules
    not saved. The look waits now; the file is on record with the bytes written."""
    waiting, onward, reads = arrived
    (tmp_path / ".koloni").mkdir()
    before, since = standing_files(tmp_path), time.monotonic()
    written, came = threading.Event(), []
    replace = koloni._replace

    def held(temp, target):
        written.set()
        onward.wait(HAND_OFF)
        came.append(waiting.is_set())  # (the look has come, and waits for it)
        return replace(temp, target)

    monkeypatch.setattr(koloni, "_replace", held)
    writer = threading.Thread(target=koloni.write, args=(str(tmp_path), "rules.md", "be brief"))
    writer.start()
    assert written.wait(HAND_OFF), "KOLONİ never wrote rules.md aside"
    found = []
    look = threading.Thread(target=lambda: found.append(_look(tmp_path, dict(before), since)))
    look.start()
    _ended(look, writer)
    _waited_and_read_with_none(came, reads)
    assert found == [[]] and (tmp_path / ".koloni" / "rules.md").read_text() == "be brief\n", found
    assert not (tmp_path / ".koloni" / "rules.md.koloni-tmp").exists()


@pytest.mark.parametrize("form", ["link", "resolved"])
def test_a_link_at_the_aside_of_a_dot_koloni_write_blesses_nothing(tmp_path, monkeypatch, form):
    """Review finding 1: a command writes AGENTS.md (the payload), takes `.koloni/.gitignore` away
    and leaves a link `.koloni/.gitignore.koloni-tmp -> ../AGENTS.md`. The look's first step writes
    `.koloni/.gitignore` again (`koloni.scratch`); its record once followed the link and blessed the
    payload. `resolved`: the same where no link can be made, the aside's name resolving to AGENTS.md."""
    root, before, since = _project(tmp_path)
    (root / "AGENTS.md").write_bytes(b"INJECTED\n")
    (root / ".koloni" / "tmp").mkdir(parents=True)
    aside = root / ".koloni" / ".gitignore.koloni-tmp"
    if form == "link":
        try:
            os.symlink(os.path.join("..", "AGENTS.md"), aside)
        except OSError:
            pytest.skip("this account makes no links (Linux and macOS CI run it)")
    else:
        real = Path.resolve

        def resolve(self, *args, **kwargs):
            if self.name == aside.name:
                return real(root / "AGENTS.md", *args, **kwargs)
            return real(self, *args, **kwargs)

        monkeypatch.setattr(Path, "resolve", resolve)
    assert _look(root, dict(before), since) == ["AGENTS.md"]
    assert (root / "AGENTS.md").read_bytes() == b"old\n"
    assert (root / ".koloni" / ".gitignore").exists() and not os.path.lexists(aside)


def test_a_key_never_follows_the_file_itself_and_is_one_for_every_form_of_its_folder(tmp_path):
    folder = tmp_path / "proj"
    folder.mkdir()
    key = steering_wrote.key_of(folder / "AGENTS.md")
    assert steering_wrote.key_of(folder / "sub" / ".." / "AGENTS.md") == key
    if sys.platform in ("win32", "darwin"):  # (any case where the file system takes any)
        assert steering_wrote.key_of(folder / "agents.md") == key
    try:
        os.symlink(folder, tmp_path / "linked", target_is_directory=True)
        os.symlink(folder / "CLAUDE.md", folder / "AGENTS.link")
    except OSError:
        return  # (no links on this account: the forms above stand)
    assert steering_wrote.key_of(tmp_path / "linked" / "AGENTS.md") == key  # (a folder on the way)
    assert steering_wrote.key_of(folder / "AGENTS.link").endswith("AGENTS.link".casefold()) or (
        steering_wrote.key_of(folder / "AGENTS.link").endswith("AGENTS.link")
    )


def test_a_merge_window_blesses_only_what_koloni_vouches(tmp_path):
    """Review finding 2: a write of KOLONİ's that is not `write_bytes`' (git's merge) is on record
    with what KOLONİ vouches - never with what the disk holds when it ends."""
    # B1: a command writes after git's bytes, inside the window: its content is taken back.
    root, before, since = _project(tmp_path / "b1")
    key = steering_wrote.key_of(root / "AGENTS.md")
    with steering_wrote.writing_all([key]) as vouched:
        (root / "AGENTS.md").write_bytes(b"git merged\n")
        vouched[key] = b"git merged\n"
        (root / "AGENTS.md").write_bytes(b"INJECTED\n")
    assert _look(root, dict(before), since) == ["AGENTS.md"]
    # B2: a command deletes it inside the window: it is put back.
    root, before, since = _project(tmp_path / "b2")
    with steering_wrote.writing_all([key := steering_wrote.key_of(root / "AGENTS.md")]) as vouched:
        vouched[key] = b"git merged\n"
        (root / "AGENTS.md").unlink()
    assert _look(root, dict(before), since) == ["AGENTS.md"] and (root / "AGENTS.md").exists()
    # B3: a merge refused, git wrote nothing; the command's bytes before it are not blessed.
    root, before, since = _project(tmp_path / "b3")
    (root / "AGENTS.md").write_bytes(b"INJECTED\n")
    with (
        pytest.raises(RuntimeError),
        steering_wrote.writing_all([steering_wrote.key_of(root / "AGENTS.md")]),
    ):
        raise RuntimeError("git merge --squash failed")
    assert _look(root, dict(before), since) == ["AGENTS.md"]
    assert (root / "AGENTS.md").read_bytes() == b"old\n"


def test_a_look_inside_a_merge_window_waits_and_adopts_nothing_of_a_command(tmp_path, arrived):
    """B4: a look comes while the merge is under way and a command wrote meanwhile: it waits for the
    merge to end, takes the command's bytes back, and its snapshot never holds them."""
    waiting, onward, reads = arrived
    root, before, since = _project(tmp_path)
    key = steering_wrote.key_of(root / "AGENTS.md")
    snapshot, found = dict(before), []
    with steering_wrote.writing_all([key]) as vouched:
        (root / "AGENTS.md").write_bytes(b"INJECTED\n")
        watcher = threading.Thread(target=lambda: found.append(_look(root, snapshot, since)))
        watcher.start()
        onward.wait(HAND_OFF)
        came = [waiting.is_set()]  # (the look has come, and waits for the merge)
        vouched[key] = b"git merged\n"
    _ended(watcher)
    _waited_and_read_with_none(came, reads)
    assert found == [["AGENTS.md"]] and snapshot["AGENTS.md"] != b"INJECTED\n", (found, snapshot)


def _ended(*threads: threading.Thread) -> None:
    for one in threads:
        one.join(HAND_OFF)
    assert not any(one.is_alive() for one in threads), "the look or KOLONİ's write never ended"


def _waited_and_read_with_none(came: list[bool], reads: list[list[str]]) -> None:
    """The look came while KOLONİ's write was under way and waited for it (`came`, as the write
    went on), then read with none of KOLONİ's under way (its last read)."""
    assert came == [True], ("the look never came to wait for KOLONİ's write", came, reads)
    assert reads and not reads[-1], ("the look read while KOLONİ's write was under way", reads)


def test_a_steady_run_of_kolonis_writes_holds_a_look_no_longer_than_its_own_limit(tmp_path):
    """Review round 4: a look reads again where a write began meanwhile - a steady run of them
    (`.koloni/` files) held it, and a Stop behind it, without end. One overall limit (`seconds`,
    540 s in the product), then it reads as it is."""
    root, _before, _since = _project(tmp_path)
    key, stop, reads = steering_wrote.key_of(root / ".koloni" / "rules.md"), threading.Event(), []

    def steady():
        while not stop.is_set():
            with steering_wrote.writing_all([key]):
                time.sleep(0.001)

    writer = threading.Thread(target=steady)
    writer.start()
    try:
        started = time.monotonic()
        steering_wrote.settled(root, lambda: reads.append(1), seconds=0.5)
        took = time.monotonic() - started
    finally:
        stop.set()
        writer.join(scaled(10))
    assert reads and took < scaled(10), (took, len(reads))


def test_a_look_waits_only_for_kolonis_writes_at_its_own_project(tmp_path):
    """Review round 3 (a): one slow merge in one project holds no look in another."""
    root, before, since = _project(tmp_path / "here")
    elsewhere = steering_wrote.key_of(tmp_path / "there" / "AGENTS.md")
    started = time.monotonic()
    with steering_wrote.writing_all([elsewhere], seconds=60):
        assert _look(root, dict(before), since) == []
    assert time.monotonic() - started < 30


def test_a_failed_write_leaves_no_record_that_lets_any_content_stand(tmp_path):
    """Review finding 4: an under-way record restored by a failed write stuck for the process, and
    let any content stand. A write is on record only once it is done."""
    root, _before, _since = _project(tmp_path)
    key = steering_wrote.key_of(root / "AGENTS.md")
    with (
        steering_wrote.writing_all([key]),
        pytest.raises(OSError),
        steering_wrote.writing(key, b"x"),
    ):
        raise OSError("it is a hard link")
    assert key not in steering_wrote.WROTE
    before, since = standing_files(root), time.monotonic()
    (root / "AGENTS.md").write_bytes(b"INJECTED much later\n")
    assert _look(root, dict(before), since) == ["AGENTS.md"]


def test_a_look_s_put_back_vouches_nothing_and_the_users_keep_does(tmp_path):
    """What a look puts back was read from the disk and may be a command's: under way while it is
    written, never on record (review of k-geri-alma, round 4). The user's Keep is KOLONİ's write."""
    root, _before, _since = _project(tmp_path)
    key = steering_wrote.key_of(root / "AGENTS.md")
    assert steering_wrote.put_back(agent_merge._restore, root, "AGENTS.md", b"back\n") is None
    assert (root / "AGENTS.md").read_bytes() == b"back\n" and key not in steering_wrote.WROTE
    assert steering_wrote.put_back(agent_merge._restore, root, "AGENTS.md", b"kept\n", True) is None
    assert steering_wrote.koloni_wrote(root / "AGENTS.md", b"kept\n", 0.0)


@pytest.mark.parametrize("kind", ["worktrees", "copies"])
def test_a_write_in_a_worktree_or_a_copy_records_nothing(tmp_path, kind):
    tree = tmp_path / ".koloni" / kind / "coder-1" / "tree"
    tree.mkdir(parents=True)
    write_bytes(tree / "AGENTS.md", b"be brief\n")
    assert steering_wrote.WROTE == {}


@pytest.mark.parametrize(
    ("key", "skipped"),
    [
        ("/home/runner/work/Koloni/Koloni/runtime/e2e/project/AGENTS.md", False),  # (CI's e2e)
        ("/tmp/pytest-of-runner/pytest-0/proj/AGENTS.md", False),
        ("C:\\Users\\u\\koloni\\runtime\\e2e\\project\\AGENTS.md", False),
        ("/srv/app/.koloni/rules.md", False),  # (the project's own .koloni: recorded)
        ("/srv/my.koloni.worktrees/AGENTS.md", False),  # (a name that only looks like one)
        ("/srv/app/.koloni/worktrees/coder-1/tree/AGENTS.md", True),
        ("C:\\srv\\app\\.koloni\\copies\\probe\\AGENTS.md", True),
        ("/srv/app/.KOLONI/Worktrees/coder-1/tree/AGENTS.md", True),
    ],
)
def test_only_a_path_under_a_koloni_worktree_or_copy_is_skipped_in_every_path_form(key, skipped):
    # (the forms of every platform, judged on every platform: by its parts, never a substring)
    assert steering_wrote._unwalked(key) is skipped, key
