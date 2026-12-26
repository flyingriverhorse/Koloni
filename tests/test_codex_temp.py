"""A read-only role's Codex has one folder it may write in, for its commands' temporary files (K92:
a project's tests fell on `mkdtemp`, and were told of as not passing). The project stays closed:
what Codex answers is held to that one folder, else it is started with nothing writable, as before."""

import os
import stat

import pytest

from app.llm import codex_own
from app.llm.model_client import ModelUnavailable
from tests.test_codex_resume import FIRST, SECOND, TID, codex, run  # noqa: F401  (a fixture)
from tests.turn_helpers import only_temp

SAYS = {"handshake": "", "profile": "permission profile", "sandbox": "its sandbox would be"}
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
    assert codex.starts() == 1 and result.session["temp"] is True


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
        {"sandbox": {"writableRoots": ["a\0b"]}},
        {"sandbox": {"writableRoots": 1}},
        {"sandbox": {"excludeSlashTmp": False}},
    ],
    ids=lambda answer: "-".join(map(str, answer.values())),
)
def test_any_other_answer_starts_it_again_with_nothing_writable(
    codex,  # noqa: F811
    tmp_path,
    monkeypatch,
    caplog,
    answer,
):
    made, new = [], codex_own.temp_folder
    monkeypatch.setattr(codex_own, "temp_folder", lambda env: made.append(new(env)) or made[-1])
    left = "01a20e24-0000-7000-8000-000000000009"
    first, _items = run(codex(**answer, profile_thread=left), tmp_path, FIRST, withheld=RUNS)
    seen = codex.record()
    assert seen["thread"]["sandbox"] == "read-only" and "config" not in seen["thread"]
    assert "sandboxPolicy" not in seen["turn"] and "fix the greeting" in seen["stdin"]
    assert codex.starts() == 2
    assert [TID in one.name for one in codex.rollouts()] == [True]  # (not the thread it left)
    # Its temp folder is the usual one then, not one it may not write in; and the log says why.
    assert seen["temp"] == [os.environ.get(name) for name in ("TMP", "TEMP", "TMPDIR")]
    assert not made[0].exists()
    (line,) = [one.getMessage() for one in caplog.records if "temp folder" in one.getMessage()]
    assert SAYS[next(iter(answer))] in line, line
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


@pytest.mark.parametrize("left_out", [True, False])
def test_its_folder_is_known_by_windows_long_spelling_too(tmp_path, left_out):
    told = {
        "approvalPolicy": "untrusted",
        "approvalsReviewer": "user",
        "activePermissionProfile": {"id": tmp_path.name, "extends": ":read-only"},
        "sandbox": {
            "type": "workspaceWrite",
            "writableRoots": [
                str(tmp_path),
                f"\\\\?\\{tmp_path}" if os.name == "nt" else str(tmp_path),
            ],
            "networkAccess": False,
            "excludeTmpdirEnvVar": left_out,  # (by whether its own TMP is that folder)
            "excludeSlashTmp": True,
        },
    }
    root, folder = tmp_path / "project", tmp_path.resolve()
    assert codex_own.not_as_asked(told, root, (), codex_own.READS, folder) is None
    assert codex_own.not_as_asked(told, root, (), codex_own.READS)  # (never without the folder)


def test_the_folder_goes_with_a_read_only_file_and_never_through_a_link(tmp_path):
    folder, kept = tmp_path / "held", tmp_path / "kept.txt"
    kept.write_text("x", encoding="utf-8")
    kept.chmod(stat.S_IREAD)
    mode = kept.stat().st_mode
    (folder / "objects").mkdir(parents=True)
    (folder / "objects" / "pack").write_text("x", encoding="utf-8")  # (as git's)
    (folder / "objects" / "pack").chmod(stat.S_IREAD)
    try:
        os.symlink(kept, folder / "link")
        os.symlink(tmp_path, folder / "links", target_is_directory=True)
    except OSError:  # (Windows, with no right to make one)
        pass
    codex_own.removed(folder)
    assert not folder.exists() and kept.exists() and kept.stat().st_mode == mode


def test_a_hard_link_left_in_it_leaves_the_file_outside_read_only(tmp_path):
    folder, kept = tmp_path / "held", tmp_path / "kept.txt"
    folder.mkdir()
    kept.write_text("x", encoding="utf-8")
    kept.chmod(stat.S_IREAD)
    mode = kept.stat().st_mode
    os.link(kept, folder / "link")
    codex_own.removed(folder)
    assert kept.stat().st_mode == mode


@pytest.mark.parametrize("name", ["TMP", "Temp", "TMPDIR"])
def test_a_client_with_a_temp_folder_of_its_own_is_given_none(codex, tmp_path, name):  # noqa: F811
    # (its own environment wins over the run's: the folder would not be where its commands write)
    cli = codex()
    cli._env[name] = str(tmp_path)
    run(cli, tmp_path, FIRST, withheld=RUNS)
    seen = codex.record()
    assert seen["thread"]["sandbox"] == "read-only" and codex.starts() == 1
