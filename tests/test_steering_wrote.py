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
