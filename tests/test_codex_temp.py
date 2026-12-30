"""A read-only role's Codex has one folder it may write in, for its commands' temporary files (K92:
a project's tests fell on `mkdtemp`, and were told of as not passing). The project stays closed:
what Codex answers is held to that one folder, else it is started with nothing writable, as before.
On Windows' own sandbox it reaches this computer's own servers too, and nothing else (K322)."""

import json
import os
import stat

import pytest

from app.llm import codex_own
from app.llm.model_client import ModelUnavailable
from tests.test_codex_resume import FIRST, SECOND, TID, codex, run  # noqa: F401  (a fixture)
from tests.turn_helpers import only_temp

SAYS = {"handshake": "", "profile": "permission profile", "sandbox": "its sandbox would be"}
RUNS = ("read_only", "write")  # (withheld of a Reviewer: its Run commands is on)
PROXY = "features.network_proxy=true"
MXC = "features.prefer_mxc=true"


@pytest.fixture(autouse=True)
def _elsewhere(request, monkeypatch):
    """A run is not on Windows, on every system, unless its test says so: it asks for no network."""
    if "codex" in request.fixturenames:
        monkeypatch.setattr(codex_own, "WINDOWS", False)


@pytest.fixture
def windows(monkeypatch):
    monkeypatch.setattr(codex_own, "WINDOWS", True)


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


def test_on_windows_own_sandbox_it_reaches_this_computers_servers(codex, tmp_path, windows):  # noqa: F811
    kept = run(codex(), tmp_path, FIRST, withheld=RUNS)[0].session
    seen = codex.record()
    assert PROXY in seen["argv"] and seen["argv"][-1] == "app-server"
    only_temp(seen)  # (the addresses with it and no other, and the page key's folder shut)
    assert codex.starts() == 1 and kept["temp"] is True and kept["local"] is True
    run(codex(), tmp_path, SECOND, session=kept, withheld=RUNS)
    seen = codex.record()
    assert seen["thread_method"] == "thread/resume" and codex.starts() == 2
    assert PROXY in seen["argv"] and only_temp(seen)


@pytest.mark.parametrize("home", ["koloni", "user"])
def test_on_any_sign_in_it_runs_in_windows_own_sandbox(codex, tmp_path, windows, home):  # noqa: F811
    # (the user's own, set up the older way, let the internet by and refused localhost: measured)
    def cli(**answer):
        return codex(**answer, **({} if home == "koloni" else {"home": None}))

    run(cli(), tmp_path, FIRST, withheld=RUNS)
    seen = codex.record()
    assert seen["argv"].count(MXC) == 1 and PROXY in seen["argv"] and only_temp(seen)
    # Where it does not go so, it is started as it was before: in the user's own, on theirs.
    run(cli(proxy="dies"), tmp_path, FIRST, withheld=RUNS)
    seen = codex.record()
    assert seen["argv"].count(MXC) == (home == "koloni") and only_temp(seen)


def test_localhost_is_never_open_without_the_page_keys_folder_shut(codex, tmp_path, windows):  # noqa: F811
    cli = codex()
    cli.key_folder = None
    kept = run(cli, tmp_path, FIRST, withheld=RUNS)[0].session
    seen = codex.record()
    assert PROXY not in seen["argv"] and "network" not in json.dumps(seen["thread"])
    assert codex.starts() == 1 and (kept["temp"], kept["local"]) == (True, False)
    for shut in (None, tmp_path / "page"):
        config = codex_own.cage(codex_own.READS, tmp_path, shut)["config"]
        rights = config["permissions"][tmp_path.name]
        assert ("network" in rights) == ("deny" in rights["filesystem"].values()) == bool(shut)


@pytest.mark.parametrize("way", ["elsewhere", "writes", "full", "no shell"])
def test_any_other_codex_is_asked_for_no_network(codex, tmp_path, monkeypatch, way):  # noqa: F811
    monkeypatch.setattr(codex_own, "WINDOWS", way != "elsewhere")
    withheld = {"writes": (), "full": (), "no shell": (*RUNS, "run")}.get(way, RUNS)
    run(
        codex(),
        tmp_path,
        FIRST,
        withheld=withheld,
        level="full_access" if way == "full" else "full_auto",
    )
    seen = codex.record()
    assert codex.starts() == 1 and not [one for one in seen["argv"] if "network_proxy" in one]
    assert "network" not in json.dumps(seen["thread"])


@pytest.mark.parametrize(
    "proxy",
    [
        {"error": {"code": -32600, "message": "unknown variant"}},  # (an older Codex)
        {"result": {"data": [{"name": "apps", "enabled": True}]}},
        {"result": {"data": [{"name": "network_proxy", "enabled": False}]}},  # (kept off)
        {"result": {"data": [{"name": "network_proxy", "enabled": "yes"}]}},
        {"result": {"data": 1}},
        {"result": None},
    ],
)
def test_with_its_proxy_not_on_no_network_is_asked_for(codex, tmp_path, windows, caplog, proxy):  # noqa: F811
    kept = run(codex(proxy=proxy), tmp_path, FIRST, withheld=RUNS)[0].session
    seen = codex.record()
    assert "network" not in json.dumps(seen["thread"]) and "turn" in seen
    assert seen["thread"]["config"]["default_permissions"].startswith("koloni_reads_")
    assert codex.starts() == 2 and (kept["temp"], kept["local"]) == (True, False)
    assert PROXY not in seen["argv"] and "network proxy is on" in caplog.text


@pytest.mark.parametrize(
    "answer",
    [
        {"proxy": "dies"},
        {"profile": {"id": "koloni_reads"}},
        {"profile": {"extends": ":workspace"}},
        {"handshake": "wider"},
        {"handshake": "refused"},
        {"sandbox": {"networkAccess": "some"}},
    ],
    ids=lambda answer: "-".join(map(str, answer.values())),
)
def test_one_not_as_asked_is_started_again_without_the_network(codex, tmp_path, windows, answer):  # noqa: F811
    kept = run(codex(**answer), tmp_path, FIRST, withheld=RUNS)[0].session
    seen = codex.record()
    assert PROXY not in seen["argv"] and "network" not in json.dumps(seen["thread"])
    # Its temp folder stays where the network alone was in the way.
    only = "proxy" in answer
    assert codex.starts() == (2 if only else 3) and "turn" in seen
    assert (kept["temp"], kept["local"]) == (only, False)
    # Its next turn goes on in that thread, asked for as it was.
    run(codex(**answer), tmp_path, SECOND, session=kept, withheld=RUNS)
    seen = codex.record()
    assert seen["thread_method"] == "thread/resume" and PROXY not in seen["argv"]
    assert codex.starts() == (3 if only else 4)


def test_a_network_is_taken_of_koloni_s_own_profile_alone_and_only_where_asked(tmp_path):
    told = {
        "approvalPolicy": "untrusted",
        "approvalsReviewer": "user",
        "activePermissionProfile": {"id": tmp_path.name, "extends": ":read-only"},
        "sandbox": {
            "type": "workspaceWrite",
            "writableRoots": [str(tmp_path)],
            "networkAccess": True,
            "excludeSlashTmp": True,
        },
    }
    root, folder, reads = tmp_path / "project", tmp_path.resolve(), codex_own.READS
    assert codex_own.not_as_asked(told, root, (), reads, folder, True) is None
    assert codex_own.not_as_asked(told, root, (), reads, folder)
    closed = {**told, "sandbox": {**told["sandbox"], "networkAccess": False}}
    assert codex_own.not_as_asked(closed, root, (), reads, folder, True)  # (never answered so)
    other = {**told, "activePermissionProfile": {"id": "mine", "extends": ":read-only"}}
    assert "not KOLONİ's" in str(codex_own.not_as_asked(other, root, (), reads, folder, True))
    writes = {**told, "approvalPolicy": "on-request", "approvalsReviewer": "auto_review"}
    assert "use the network" in str(
        codex_own.not_as_asked(writes, root, (folder,), codex_own.OWN_REVIEW, None, True)
    )
