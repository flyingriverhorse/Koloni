"""What KOLONİ itself last wrote of a file that steers agents (`workspace.steering_wrote`), as the
security review of T7 asked: a hash is kept, never the file's bytes, and nothing of a branch's
worktree or a working copy under `.koloni/` (the look never walks them)."""

import os
import threading
import time

import pytest

from app.agent.merge import _put_back
from app.workspace import steering_wrote, write_bytes
from app.workspace.project_view import standing as standing_files


@pytest.fixture(autouse=True)
def _clean():
    was = dict(steering_wrote.WROTE)
    steering_wrote.WROTE.clear()
    yield
    steering_wrote.WROTE.clear()
    steering_wrote.WROTE.update(was)


def test_a_steering_file_is_kept_as_a_hash_and_still_matches(tmp_path):
    target = tmp_path / "AGENTS.md"
    write_bytes(target, b"be brief\n")
    ((key, (kept, _at)),) = steering_wrote.WROTE.items()
    assert key == str(target.resolve()) and b"be brief" not in kept and len(kept) == 32
    assert steering_wrote.koloni_wrote(target, b"be brief\n", 0.0)
    target.write_bytes(b"other\n")  # (another's write over it: no longer KOLONİ's)
    assert not steering_wrote.koloni_wrote(target, b"other\n", 0.0)


def test_a_look_that_reads_a_steering_file_while_koloni_writes_it_takes_nothing_back(
    tmp_path, monkeypatch
):
    """`write_bytes` empties the file, then writes it: a command's look in another thread that
    reads it in between (`merge._put_back`) meets neither what was there nor what KOLONİ writes -
    under way, the write is KOLONİ's all the same. (Taken back, the file was put back as the
    command's and a Keep / Take back card asked: `test_places`' random run on Linux CI.)"""
    target = tmp_path / "AGENTS.md"
    target.write_bytes(b"old\n")
    before, since = standing_files(tmp_path), time.monotonic()
    emptied, looked = threading.Event(), threading.Event()
    opened = os.fdopen

    class Held:  # (the handle of KOLONİ's write: it waits, emptied, for the look)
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
            assert looked.wait(30)
            return self.file.write(data)

    monkeypatch.setattr(os, "fdopen", lambda *args: Held(opened(*args)))
    writer = threading.Thread(target=write_bytes, args=(target, b"new\n"))
    writer.start()
    assert emptied.wait(30)
    monkeypatch.setattr(os, "fdopen", opened)
    try:
        taken, _let = _put_back(tmp_path, dict(before), set(), since=since)
    finally:
        looked.set()
        writer.join(30)
    assert taken == [] and target.read_bytes() == b"new\n", (taken, target.read_bytes())


def test_what_a_look_read_while_koloni_wrote_is_judged_by_what_the_file_holds_once_written(
    tmp_path,
):
    """The look read the file emptied (`held` b""); by its judgement the write has ended: the file
    holds KOLONİ's bytes, which stand. Another's write over them since does not."""
    target = tmp_path / "AGENTS.md"
    write_bytes(target, b"new\n")
    assert steering_wrote.koloni_wrote(target, b"", 0.0)
    assert not steering_wrote.koloni_wrote(target, b"", time.monotonic() + 60)  # (before `since`)
    target.write_bytes(b"a command's\n")
    assert not steering_wrote.koloni_wrote(target, b"", 0.0)


def test_a_merge_git_makes_is_koloni_s_while_it_writes_and_as_it_left_each_file(tmp_path):
    """`writing_all`: what git writes of the files that steer agents (its merge of an agent's branch),
    on record as `write_bytes`' are - a file the merge deleted as none."""
    made, gone = tmp_path / "AGENTS.md", tmp_path / "CLAUDE.md"
    gone.write_bytes(b"old\n")
    with steering_wrote.writing_all([str(made.resolve()), str(gone.resolve())]):
        assert steering_wrote.koloni_wrote(made, None, 0.0)  # (under way: whatever it holds)
        made.write_bytes(b"merged\n")
        gone.unlink()
    assert steering_wrote.koloni_wrote(made, b"merged\n", 0.0)
    assert steering_wrote.koloni_wrote(gone, None, 0.0)
    made.write_bytes(b"a command's\n")
    assert not steering_wrote.koloni_wrote(made, b"a command's\n", 0.0)


def test_kolonis_own_dot_koloni_write_met_half_way_by_a_look_takes_nothing_back(
    tmp_path, monkeypatch
):
    """`koloni.write` writes `<name>.koloni-tmp` beside the file, then moves it into place. A
    look in another thread between the two met that temporary file, on record nowhere: it took it
    back (deleted it), asked Keep / Take back as the command's, and KOLONİ's own move then failed -
    the user's rules not saved. Both are KOLONİ's while under way (`writing_all`)."""
    from app.workspace import koloni

    (tmp_path / ".koloni").mkdir()
    before, since = standing_files(tmp_path), time.monotonic()
    written, looked = threading.Event(), threading.Event()
    replace = koloni._replace

    def held(temp, target):
        written.set()
        assert looked.wait(30)
        return replace(temp, target)

    monkeypatch.setattr(koloni, "_replace", held)
    writer = threading.Thread(target=koloni.write, args=(str(tmp_path), "rules.md", "be brief"))
    writer.start()
    assert written.wait(30)
    try:
        taken, _let = _put_back(tmp_path, dict(before), set(), since=since)
    finally:
        looked.set()
        writer.join(30)
    assert taken == [] and (tmp_path / ".koloni" / "rules.md").read_text() == "be brief\n", taken
    assert not (tmp_path / ".koloni" / "rules.md.koloni-tmp").exists()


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
