"""What KOLONİ itself last wrote of a file that steers agents (`workspace.steering_wrote`), as the
security review of T7 asked: a hash is kept, never the file's bytes, and nothing of a branch's
worktree or a working copy under `.koloni/` (the look never walks them)."""

import pytest

from app.workspace import steering_wrote, write_bytes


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
    assert not steering_wrote.koloni_wrote(target, b"other\n", 0.0)


@pytest.mark.parametrize("kind", ["worktrees", "copies"])
def test_a_write_in_a_worktree_or_a_copy_records_nothing(tmp_path, kind):
    tree = tmp_path / ".koloni" / kind / "coder-1" / "tree"
    tree.mkdir(parents=True)
    write_bytes(tree / "AGENTS.md", b"be brief\n")
    assert steering_wrote.WROTE == {}
