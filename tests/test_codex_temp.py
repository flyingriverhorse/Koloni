"""A read-only role's Codex has one folder it may write in, for its commands' temporary files (K92:
a project's tests fell on `mkdtemp`, and were told of as not passing). The project stays closed:
what Codex answers is held to that one folder, else it is started with nothing writable, as before."""

import os
import stat
from pathlib import Path

import pytest

from app.llm import codex_own
from app.llm.model_client import ModelUnavailable
from tests.test_codex_resume import FIRST, SECOND, TID, codex, run  # noqa: F401  (a fixture)
from tests.turn_helpers import only_temp

RUNS = ("read_only", "write")  # (withheld of a Reviewer: its Run commands is on)


def test_its_commands_have_one_temp_folder_which_is_gone_with_its_run(
    codex,  # noqa: F811
    tmp_path,
    monkeypatch,
):
    held, removed = [], codex_own.removed

    def looked(folder):
        held.extend(one.name for one in folder.rglob("*"))
        removed(folder)

    monkeypatch.setattr(codex_own, "removed", looked)
    wrote = {"run": "npm test", "unasked": True, "touches": {"$TMP/one/a.txt": "x"}}
    result, _items = run(codex([wrote, {"say": "44 passed"}]), tmp_path, FIRST, withheld=RUNS)
    seen = codex.record()
    folder = only_temp(seen)
    # Beside the run's own folder, which holds the key to its tools; not in the project.
    assert "koloni-cli-" not in str(folder) and not folder.is_relative_to(tmp_path)
    assert sorted(held) == ["a.txt", "one"] and not folder.exists()
    assert "sandboxPolicy" not in seen["turn"]  # (it would make the project writable)
    assert codex.starts() == 1 and "no_temp" not in result.session


def test_a_role_with_no_shell_is_started_with_nothing_writable(codex, tmp_path):  # noqa: F811
    run(codex(), tmp_path, FIRST, withheld=("read_only", "write", "run"))
    seen = codex.record()
    assert seen["thread"]["sandbox"] == "read-only" and "config" not in seen["thread"]


@pytest.mark.parametrize(
    "answer",
    [
        {"handshake": "old"},  # (an older Codex: it passes the profile over)
        {"handshake": "refused"},
        {"handshake": "wider"},
        {"handshake": "network"},
        {"handshake": "read-only"},
        {"profile": {"id": "koloni_reads"}},
        {"profile": {"extends": ":workspace"}},
        {"profile": {"extends": None}},
        {"sandbox": {"type": "dangerFullAccess"}},
        {"sandbox": {"writableRoots": []}},
        {"sandbox": {"writableRoots": ["/"]}},
        {"sandbox": {"excludeTmpdirEnvVar": False}},
        {"sandbox": {"excludeSlashTmp": False}},
    ],
    ids=lambda answer: "-".join(map(str, answer.values())),
)
def test_any_other_answer_starts_it_again_with_nothing_writable(codex, tmp_path, answer):  # noqa: F811
    left = "01a20e24-0000-7000-8000-000000000009"
    first, _items = run(codex(**answer, profile_thread=left), tmp_path, FIRST, withheld=RUNS)
    seen = codex.record()
    assert seen["thread"]["sandbox"] == "read-only" and "config" not in seen["thread"]
    assert "sandboxPolicy" not in seen["turn"] and "fix the greeting" in seen["stdin"]
    assert codex.starts() == 2
    assert [TID in one.name for one in codex.rollouts()] == [True]  # (not the thread it left)
    assert not Path(seen["temp"][0]).exists()
    # Its next turn goes on in that thread, asked for as it was: not refused again each time.
    run(codex(**answer), tmp_path, SECOND, session=first.session, withheld=RUNS)
    seen = codex.record()
    assert seen["thread_method"] == "thread/resume" and seen["thread"]["sandbox"] == "read-only"
    assert codex.starts() == 3


def test_one_that_is_not_read_only_either_way_is_stopped(codex, tmp_path):  # noqa: F811
    with pytest.raises(ModelUnavailable, match='"workspaceWrite", not read-only'):
        run(codex(handshake="writable"), tmp_path, FIRST, withheld=RUNS)
    assert "turn" not in codex.record()


def test_its_next_turn_goes_on_in_its_thread_with_a_folder_of_its_own(codex, tmp_path):  # noqa: F811
    kept = run(codex(), tmp_path, FIRST, withheld=RUNS)[0].session
    before = only_temp(codex.record())
    kept = run(codex(), tmp_path, SECOND, session=kept, withheld=RUNS)[0].session
    seen = codex.record()
    assert seen["thread_method"] == "thread/resume" and codex.starts() == 2
    assert only_temp(seen) != before and "sandboxPolicy" not in seen["turn"]
    # Gone on in with more than that folder writable: not gone on in.
    run(codex(handshake="wider"), tmp_path, SECOND, session=kept, withheld=RUNS)
    seen = codex.record()
    assert seen["thread_method"] == "thread/start" and seen["thread"]["sandbox"] == "read-only"


def test_its_folder_is_known_by_windows_long_spelling_too(tmp_path):
    told = {
        "approvalPolicy": "untrusted",
        "approvalsReviewer": "user",
        "activePermissionProfile": {"id": tmp_path.name, "extends": ":read-only"},
        "sandbox": {
            "type": "workspaceWrite",
            "writableRoots": [f"\\\\?\\{tmp_path}" if os.name == "nt" else str(tmp_path)],
            "networkAccess": False,
            "excludeTmpdirEnvVar": True,
            "excludeSlashTmp": True,
        },
    }
    root, folder = tmp_path / "project", tmp_path.resolve()
    assert codex_own.not_as_asked(told, root, (), codex_own.READS, folder) is None
    assert codex_own.not_as_asked(told, root, (), codex_own.READS)  # (never without the folder)


def test_the_folder_goes_with_a_read_only_file_and_never_through_a_link(tmp_path):
    folder, kept = codex_own.temp_folder(), tmp_path / "kept.txt"
    kept.write_text("x", encoding="utf-8")
    kept.chmod(stat.S_IREAD)
    mode = kept.stat().st_mode
    (folder / "objects").mkdir()
    (folder / "objects" / "pack").write_text("x", encoding="utf-8")  # (as git's)
    (folder / "objects" / "pack").chmod(stat.S_IREAD)
    try:
        os.symlink(kept, folder / "link")
        os.symlink(tmp_path, folder / "links", target_is_directory=True)
    except OSError:  # (Windows, with no right to make one)
        pass
    codex_own.removed(folder)
    assert not folder.exists() and kept.exists() and kept.stat().st_mode == mode
