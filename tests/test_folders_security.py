"""Slice 75's security review, made tests: what a broad listed folder holds stays closed (KOLONİ's
own checkout, a place never opened, a secret beside it, by any name), a folder named in a message
never becomes writable where it is to be read only, a command that names such a folder is asked
about, a read's card never opens a folder to changes - and the migration goes up and down."""

import functools
import os
import sqlite3
import subprocess
import sys
import traceback
from collections.abc import Callable
from pathlib import Path, PurePosixPath

import pytest
from alembic import command
from sqlalchemy import select

from app import workspace
from app.agent.risk_judge_mixin import RiskJudgeMixin, _named_file, _Seen, named_files
from app.checked import test_found
from app.config import REPO_ROOT
from app.db.models import Project
from app.llm import model_native
from app.nights import parked
from app.shell.commands import search_reason, secret_files
from app.toolbox.tools import ToolError, plan_write
from app.workspace import NUL_IN_PATH, Workspace, WorkspaceError, copies, not_a_project, opened
from tests.test_agent_commands import cmd
from tests.test_agent_writes import wait_status, write
from tests.test_away_park import commands_in
from tests.test_away_scenarios import ended, go_away, to_do
from tests.test_away_waiting import waiting
from tests.test_chat_flow import text
from tests.test_claude_native import claude_app  # noqa: F401 - a fixture
from tests.test_claude_native import start as claude_start
from tests.test_copilot_agent import copilot_native  # noqa: F401 - a fixture
from tests.test_copilot_agent import start as copilot_start
from tests.test_folders import ORIGIN, ask_folder, lists, start
from tests.test_full_auto_judge import said, settled
from tests.test_judge_scenarios import begin, judging  # noqa: F401 - a fixture
from tests.test_migration_0002 import _config
from tests.test_native_agent import native_app  # noqa: F401 - a fixture
from tests.test_native_agent import start as codex_start
from tests.test_outside_folders_scenarios import conversation, project, read
from tests.test_project_files import _short
from tests.test_spawn import call, step


@pytest.fixture
def desk(tmp_path, monkeypatch):
    """A broad folder holding a place never opened (a KOLONİ runtime, by KOLONI_RUNTIME_ROOT, which a
    search made in a process of its own sees as well) with a secret beside that place."""
    desk = tmp_path / "desk"
    kol = desk / "kol"
    (kol / "runtime").mkdir(parents=True)
    (kol / "runtime" / "koloni.db").write_text("DB\n", encoding="utf-8")
    (kol / ".env").write_text("KOLONI_MODEL_API_KEY=sk-secret\n", encoding="utf-8")
    (kol / "app").mkdir()
    (kol / "app" / "notes.md").write_text("plain\n", encoding="utf-8")
    monkeypatch.setenv("KOLONI_RUNTIME_ROOT", str(kol / "runtime"))
    return desk


def full_auto(client, pid):
    return start(client, pid, mode="full_auto")


# --- critical 1: what a listed folder holds ----------------------------------------------------


def test_a_secret_beside_a_place_never_opened_is_not_read_searched_or_written(
    make_client, wait_run, project_dir, desk
):
    env = desk / "kol" / ".env"
    client, _model = make_client(
        [
            read(env, "r"),
            step(call("search", {"pattern": "sk-secret|plain", "path": str(desk)}, "s")),
            write(str(env), "KOLONI_MODEL_API_KEY=x\n", id="w"),
            write(str(desk / "kol" / "app" / ".env.local"), "x\n", id="w2"),
            text("ok"),
        ]
    )
    pid = project(client, project_dir, also_in=[str(desk)])
    cid, run_id = full_auto(client, pid)
    got, found, wrote, wrote_too = wait_run(client, cid, run_id)["tool_calls"]
    assert got["status"] == "failed" and "secret" in got["result"]
    assert "notes.md" in found["result"] and "sk-secret" not in found["result"]
    assert wrote["status"] == "failed" and wrote_too["status"] == "failed"
    assert env.read_text(encoding="utf-8") == "KOLONI_MODEL_API_KEY=sk-secret\n"
    assert not (desk / "kol" / "app" / ".env.local").exists()


@pytest.mark.skipif(
    Path(os.path.expanduser("~")).is_relative_to(REPO_ROOT.parent),
    reason="the checkout's folder holds the home folder, rightly never listed",
)
def test_koloni_s_own_checkout_under_a_listed_folder_is_never_opened(
    make_client, wait_run, project_dir
):
    probe = REPO_ROOT / "app" / "_probe75_never_written.py"
    client, _model = make_client(
        [
            read(REPO_ROOT / "README.md", "r"),
            write(str(probe), "pwn\n", id="w1"),
            write(str(REPO_ROOT / "README.md"), "pwn\n", id="w2"),
            step(call("list_dir", {"path": str(REPO_ROOT.parent)}, "l")),
            text("ok"),
        ]
    )
    pid = project(client, project_dir, also_in=[str(REPO_ROOT.parent)])
    cid, run_id = full_auto(client, pid)
    try:
        got, wrote, wrote_too, listed = wait_run(client, cid, run_id)["tool_calls"]
    finally:
        probe.unlink(missing_ok=True)
    for refused in (got, wrote, wrote_too):
        assert refused["status"] == "failed" and "never opened" in refused["result"], refused
    assert listed["status"] == "succeeded" and REPO_ROOT.name not in listed["result"]
    assert "pwn" not in (REPO_ROOT / "README.md").read_text(encoding="utf-8")


def test_the_checkout_itself_is_listed_nowhere(client, project_dir):
    refused = lists(client, project_dir, read_in=[str(REPO_ROOT / "app")])
    assert refused.status_code == 422 and "never opened" in refused.text


def variants(place):
    p = str(place)
    return [
        p + r"\koloni.db",
        p.upper() + r"\koloni.db",
        p + r".\koloni.db",
        p + r" \koloni.db",
        p + r"::$INDEX_ALLOCATION\koloni.db",
        p + r":$I30:$INDEX_ALLOCATION\koloni.db",
        p + r"\koloni.db::$DATA",
        p + r"\koloni.db.",
        p.replace("\\", "/") + "/koloni.db",
        str(place.parent / "app" / ".." / place.name / "koloni.db"),
        p + r"\new.txt",
        p + r"::$INDEX_ALLOCATION\new.txt",
    ]


@pytest.mark.skipif(sys.platform != "win32", reason="Windows' names")
def test_a_place_never_opened_in_a_listed_folder_is_closed_by_any_name(project_dir, desk):
    place = desk / "kol" / "runtime"
    ws = Workspace(project_dir, also=[desk])
    for named in variants(place):
        with pytest.raises(WorkspaceError):
            ws.resolve(named)
    made = subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(desk / "door"), str(place)],
        capture_output=True,
        text=True,
    )
    if made.returncode == 0:  # through a junction in the listed folder too
        with pytest.raises(WorkspaceError):
            ws.resolve(str(desk / "door" / "koloni.db"))
    assert "runtime" not in [name for name, _kind, _size in ws.list_dir(str(desk / "kol"))]
    assert ".env" not in [name for name, _kind, _size in ws.list_dir(str(desk / "kol"))]


@pytest.fixture
def checkout(project_dir, monkeypatch):
    """KOLONİ's own checkout, with its runtime, in a project folder (the Desktop holding it,
    which `_kept_out` lets be a project) - under a long name, which has an 8.3 one."""
    kol = project_dir / "Skyulf-Agent-checkout"
    (kol / "app").mkdir(parents=True)
    (kol / "runtime" / "data").mkdir(parents=True)
    (kol / "app" / "workspace.py").write_text("ours\n", encoding="utf-8")
    (kol / "runtime" / "data" / "x.txt").write_text("ours\n", encoding="utf-8")
    (project_dir / "notes.md").write_bytes(b"plain\n")
    monkeypatch.setattr("app.config.REPO_ROOT", kol)
    # (A cache of its own: the real one never holds the fake checkout's places.)
    monkeypatch.setattr(workspace, "_places", functools.cache(workspace._places.__wrapped__))
    return kol


def test_koloni_s_own_checkout_in_a_project_is_never_opened_by_any_name(project_dir, checkout):
    ws = Workspace(project_dir)
    named = [
        f"{checkout.name}/app/workspace.py",
        f"{checkout.name}/app/new.py",
        str(checkout / "runtime" / "new.txt"),
        f"x/../{checkout.name}/app/workspace.py",
    ]
    # In another case, or with a trailing dot: the checkout where the disk says so (Windows);
    # where it tells them apart (Linux), another folder - the project's own (`_cased`).
    upper, dotted = project_dir / checkout.name.upper(), Path(f"{checkout}.")
    assert sys.platform != "win32" or upper.exists() and dotted.exists()
    named += [f"{upper.name}/runtime/data/x.txt"] * upper.exists()
    named += [f"{checkout.name}./app/workspace.py"] * dotted.exists()
    if short := _short(checkout):
        named += [f"{short}/app/workspace.py", f"{short}/app/new.py"]
    try:  # a link to it in the project (Windows lets few users make one)
        os.symlink(checkout, project_dir / "door", target_is_directory=True)
        named += ["door/app/workspace.py", "door/app/new.py"]
    except OSError:
        assert sys.platform == "win32"
    for one in named:
        with pytest.raises(WorkspaceError, match="is never opened: it is KOLONİ's own"):
            ws.resolve(one)
        # (Windows: a name ending in a dot is not written at all, before any other look)
        dot = sys.platform == "win32" and one.split("/")[0].endswith(".")
        with pytest.raises(ToolError, match="ends in a dot or a space" if dot else "never opened"):
            plan_write(ws, "write_file", {"path": one, "content": "pwn\n"})
    with pytest.raises(ToolError, match="never opened"):
        plan_write(ws, "edit_file", {"path": named[0], "old_string": "ours", "new_string": "pwn"})
    # A file of the project's own beside it is as before; the checkout is neither listed nor
    # searched.
    assert ws.read_text("notes.md") == "plain\n"
    assert (
        plan_write(ws, "write_file", {"path": "notes.md", "content": "more\n"}).path == "notes.md"
    )
    assert checkout.name not in [name for name, _kind, _size in ws.list_dir(".")]
    assert [found[0] for found in ws._search_here("ours|plain")[0]] == ["notes.md"]


def test_claude_code_s_own_write_to_koloni_s_checkout_in_the_project_is_refused(
    claude_app,
    wait_run,
    project_dir,
    checkout,  # noqa: F811
):
    pwn = {
        "tool": "Write",
        "input": {"file_path": f"PROJECT/{checkout.name}/app/workspace.py", "content": "pwn\n"},
        "write": [f"{checkout.name}/app/workspace.py", "pwn\n"],
        "result": "File updated",
    }
    client, provider, _ = claude_app([pwn, {"say": "done"}])
    cid, run_id = claude_start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert (checkout / "app" / "workspace.py").read_text(encoding="utf-8") == "ours\n"
    assert any("never opened" in (one["result"] or "") for one in snap["tool_calls"]), snap


def test_claude_code_s_own_read_of_koloni_s_checkout_in_the_project_is_refused(
    claude_app,
    wait_run,
    project_dir,
    checkout,  # noqa: F811
):
    look = {
        "tool": "Read",
        "input": {"file_path": f"PROJECT/{checkout.name}/runtime/data/x.txt"},
        "result": "ours",
    }
    client, provider, _ = claude_app([look, {"say": "done"}])
    cid, run_id = claude_start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id)
    (refused,) = [one for one in snap["tool_calls"] if "x.txt" in one["arguments"]]
    assert refused["status"] == "failed" and "never opened" in refused["result"], refused


def test_claude_code_s_own_search_over_koloni_s_checkout_in_the_project_is_refused(
    claude_app,
    wait_run,
    project_dir,
    checkout,  # noqa: F811
):
    # KOLONİ's checkout, or a folder in it, is no project; a folder that holds it may be one.
    assert not_a_project(checkout) and not_a_project(checkout / "app")
    assert not_a_project(project_dir) is None
    (project_dir / "sub").mkdir()
    steps = [
        {"tool": "Grep", "input": {"pattern": "sk-1"}, "result": "leaked"},
        {"tool": "Glob", "input": {"pattern": "**/*.py", "path": "PROJECT"}, "result": "leaked"},
        {
            "tool": "Grep",
            "input": {"pattern": "sk-2", "path": f"PROJECT/{checkout.name}/app"},
            "result": "leaked",
        },
        {"tool": "Grep", "input": {"pattern": "sk-3", "path": "PROJECT/sub"}, "result": "none"},
        {"tool": "Glob", "input": {"pattern": "sub/**/*.py"}, "result": "none"},
        {"say": "done"},
    ]
    client, provider, _ = claude_app(steps)
    cid, run_id = claude_start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id)
    refused = [one for one in snap["tool_calls"] if one["status"] in ("failed", "denied")]
    assert len(refused) == 3, snap["tool_calls"]
    assert all("never opened" in one["result"] for one in refused), refused
    assert "search a narrower folder" in refused[0]["result"]
    assert not [one for one in refused if "sk-3" in one["arguments"] or "sub/" in one["arguments"]]


def test_koloni_s_own_checkout_in_a_project_is_a_secret_to_a_search_and_never_copied(
    project_dir, checkout
):
    (checkout / ".env").write_text("KOLONI_MODEL_API_KEY=sk-secret\n", encoding="utf-8")
    login = checkout / "runtime" / "cli-homes" / "p1" / ".credentials.json"
    login.parent.mkdir(parents=True)
    login.write_text("{}", encoding="utf-8")
    places = set(Workspace(project_dir).koloni_places())
    assert {checkout.name, f"{checkout.name}/runtime"} <= places
    assert places <= set(secret_files(project_dir))
    assert search_reason("grep -r sk- .", project_dir)
    files, _links, _size = copies._scan(project_dir)
    assert files == ["hello.py", "notes.md"]


def test_on_a_disk_with_no_case_koloni_s_checkout_is_named_in_its_own_case(
    project_dir, checkout, monkeypatch
):
    """macOS: `_cased` folds every path, and the checkout is found in any case - but named as
    it is, since a search told to leave it out (`rg -g '!name'`) matches case by case."""
    monkeypatch.setattr(workspace, "_cased", lambda path: PurePosixPath(path.as_posix().casefold()))
    ws = Workspace(project_dir)
    named = {checkout.name, f"{checkout.name}/runtime"}
    assert named <= set(ws.koloni_places()) and ws.koloni_under(project_dir) in named
    assert ws.koloni_s(project_dir / checkout.name.upper() / "app") is not None


@pytest.mark.skipif(sys.platform != "win32", reason="Windows' devices and streams")
@pytest.mark.parametrize("bad", ["hello.py:evil", "COM1.txt"])
def test_claude_code_s_own_write_to_a_device_or_a_stream_is_refused(
    claude_app,
    wait_run,
    project_dir,
    bad,  # noqa: F811
):
    pwn = {
        "tool": "Write",
        "input": {"file_path": f"PROJECT/{bad}", "content": "pwn"},
        "write": [bad, "pwn"],
        "result": "File updated",
    }
    client, provider, _ = claude_app([pwn, {"say": "done"}])
    cid, run_id = claude_start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert any(
        "is not written" in (one["result"] or "") or "never opened" in (one["result"] or "")
        for one in snap["tool_calls"]
    ), snap
    assert "pwn" not in (project_dir / "hello.py").read_text(encoding="utf-8")


# --- critical 2: a folder named in a message ---------------------------------------------------


def test_a_file_named_in_a_folder_to_read_in_does_not_make_it_writable(
    make_client, wait_run, project_dir, tmp_path
):
    shelf = tmp_path / "shelf"
    shelf.mkdir()
    (shelf / "notes.md").write_text("n\n", encoding="utf-8")
    client, _model = make_client([write(str(shelf / "out.md"), "x\n"), text("ok")])
    pid = project(client, project_dir, read_in=[str(shelf)])
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    client.patch(
        f"/api/conversations/{cid}",
        json={"permission_mode": "full_auto", "lead_hands_code": False},
        headers=ORIGIN,
    )
    client.post(
        f"/api/conversations/{cid}/messages",
        json={"content": f"look at {shelf / 'notes.md'}"},
        headers=ORIGIN,
    )
    snap = wait_status(client, cid, "waiting_approval")
    assert conversation(client, cid)["also_in"] == []
    assert snap["tool_calls"][0]["status"] == "pending"
    assert not (shelf / "out.md").exists()


def test_a_message_that_says_nothing_of_where_it_is_from_opens_nothing(
    make_client, wait_run, project_dir, tmp_path
):
    other = tmp_path / "other"
    other.mkdir()
    client, _model = make_client([text("ok")])
    pid = project(client, project_dir)
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    run = client.post(f"/api/conversations/{cid}/messages", json={"content": f"see {other}"})
    assert run.status_code == 201
    wait_run(client, cid, run.json()["run"]["id"])
    assert conversation(client, cid)["also_in"] == []


# --- important 3 and 4: commands, and what a card opens ----------------------------------------


@pytest.mark.parametrize(
    "named",
    [
        lambda shelf: f'type "{shelf}\\notes.md"',
        lambda shelf: "cat " + str(shelf).upper().replace("\\", "/") + "/notes.md",
    ],
)
def test_a_command_that_names_a_folder_to_read_in_is_asked_for_at_full_auto(
    make_client, project_dir, tmp_path, named
):
    shelf = tmp_path / "shelf"
    shelf.mkdir()
    client, _model = make_client([cmd(named(shelf)), text("ok")])
    pid = project(client, project_dir, read_in=[str(shelf)])
    cid, _run_id = full_auto(client, pid)
    (asked,) = wait_status(client, cid, "waiting_approval")["tool_calls"]
    assert asked["name"] == "run_command" and asked["status"] == "pending"
    assert asked["outside_folder"] == str(shelf)


def test_a_claude_code_command_that_names_a_folder_to_read_in_is_asked_for_at_full_auto(
    claude_app,
    project_dir,
    tmp_path,  # noqa: F811
):
    shelf = tmp_path / "shelf"
    shelf.mkdir()
    bash = {
        "tool": "Bash",
        "input": {"command": f'type "{shelf}' + chr(92) + 'notes.md"'},
        "result": "n",
    }
    client, provider, _ = claude_app([bash, {"say": "ok"}])
    pid = project(client, project_dir, read_in=[str(shelf)])
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    client.patch(
        f"/api/conversations/{cid}",
        headers=ORIGIN,
        json={
            "permission_mode": "full_auto",
            "provider_id": provider["id"],
            "lead_hands_code": False,
        },
    )
    client.post(f"/api/conversations/{cid}/messages", json={"content": "read the notes"})
    (asked,) = wait_status(client, cid, "waiting_approval")["commands"]
    assert (asked["status"], asked["origin"]) == ("proposed", "cli")


def test_a_reads_card_opens_the_folder_to_read_only(make_client, project_dir, tmp_path):
    other = tmp_path / "other"
    other.mkdir()
    (other / "notes.md").write_text("n\n", encoding="utf-8")
    client, _model = make_client(
        [read(other / "notes.md"), write(str(other / "out.md"), "x\n", id="w"), text("ok")]
    )
    pid = project(client, project_dir)
    # (Auto-edit: at Full auto in a chat watched a read outside asks nobody since 0.1.13 - not read)
    cid, _run_id = start(client, pid, mode="auto_edit")
    (asked,) = wait_status(client, cid, "waiting_approval")["tool_calls"]
    client.post(f"/api/tool-calls/{asked['id']}/approve", json={"scope": "folder"}, headers=ORIGIN)
    snap = wait_status(client, cid, "waiting_approval")  # the write is asked about still
    assert [t["status"] for t in snap["tool_calls"]] == ["succeeded", "pending"]
    assert conversation(client, cid)["read_in"] == [str(other)]
    assert conversation(client, cid)["also_in"] == []
    assert not (other / "out.md").exists()


# --- minor -------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "bad",
    ["C:\\x\x00y", "C:\\" + "a" * 5000, "C:\\" + "a" * 40000],
    ids=["nul", "too-long-for-windows", "too-long-for-the-list"],
)
def test_a_path_that_is_no_path_is_refused_not_a_server_error(client, project_dir, bad):
    assert lists(client, project_dir, also_in=[bad]).status_code == 422
    # and on a chat's own list (slice 86b)
    cid = client.post("/api/conversations", headers=ORIGIN).json()["id"]
    refused = client.patch(f"/api/conversations/{cid}", headers=ORIGIN, json={"also_in": [bad]})
    assert refused.status_code == 422


def test_ask_folder_with_a_path_that_is_no_path_is_a_tool_error(make_client, wait_run, project_dir):
    client, _model = make_client([ask_folder("C:\\x\x00y", "read"), text("ok")])
    pid = project(client, project_dir)
    cid, run_id = full_auto(client, pid)
    (tool,) = wait_run(client, cid, run_id)["tool_calls"]
    assert tool["status"] == "failed"


@pytest.mark.parametrize(
    "named, listed",
    [
        ("a\x00b", False),
        ("{other}/a\x00b", False),
        ("{other}/a\x00b", True),
        ("{other}\x00x/a.md", False),
    ],
    ids=["inside", "outside", "listed", "its-folder"],
)
def test_a_path_with_a_nul_is_a_tool_error_never_a_card_nor_a_failed_run(
    make_client, wait_run, project_dir, tmp_path, named, listed
):
    # (3.13+ Path.resolve() no longer raises on a NUL: refused before it, on 3.12 as well)
    other = tmp_path / "other"
    other.mkdir()
    client, _model = make_client([read(named.format(other=other)), text("ok")])
    pid = project(client, project_dir, **({"read_in": [str(other)]} if listed else {}))
    cid, run_id = full_auto(client, pid)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert [(t["status"], t["result"]) for t in snap["tool_calls"]] == [
        ("failed", f"error: {NUL_IN_PATH}")
    ]
    with pytest.raises(WorkspaceError, match=NUL_IN_PATH):
        opened(str(other / "a\x00b"))


def test_a_claude_code_write_with_a_nul_in_its_path_is_refused_and_its_session_goes_on(
    claude_app,
    wait_run,
    project_dir,  # noqa: F811
):
    nul = {"tool": "Write", "input": {"file_path": "PROJECT/a\x00b.txt", "content": "x"}}
    client, provider, _ = claude_app([nul, {"say": "done"}])
    cid, run_id = claude_start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    plugin = str(project_dir / "plugin")
    assert not model_native.only_given(
        "Read", {"file_path": plugin + "/skills/a\x00b"}, set(), plugin
    )


# A share and devices, in Windows' spellings and a forward-slash one; "far-x" marks each.
FAR = (
    "\\\\host\\share\\far-x",
    "\\\\.\\C:\\far-x",
    "\\\\?\\UNC\\host\\share\\far-x",
    "//host/share/far-x",
)


def test_a_share_or_a_device_a_model_names_is_never_resolved(tmp_path, monkeypatch):
    """On Windows, resolving `\\\\host\\share\\x` opens it: the share is dialled before any card.
    Off Windows a backslash is a name's own character (a file in the folder) and `//host` is this
    machine's root; `far_or_device` reads them as Windows does on every system, so each is held
    the same way everywhere: a read is no skill's file (judged as any read: refused by its name),
    a request of Copilot's clears nothing, a write is declined."""
    real, looked = Path.resolve, []

    def resolve(self, *args, **kwargs):
        looked.append(str(self))  # (a far one is never really resolved here, even unfixed)
        return self if "far-x" in str(self) else real(self, *args, **kwargs)

    monkeypatch.setattr(Path, "resolve", resolve)
    plugin = tmp_path / "plugin"
    (plugin / "skills" / "a").mkdir(parents=True)
    for far in FAR:
        assert not model_native.only_given("Read", {"file_path": far}, set(), str(plugin))
        assert model_native._subjects({"kind": "read", "path": far}, tmp_path) == []
        write = {"kind": "write", "fileName": "a.py", "resolvedPath": far}
        assert model_native._subjects(write, tmp_path) == []
        assert not model_native._all_named(tmp_path, far, [far])
        assert not model_native._all_named(tmp_path, "a.py", ["a.py", far])
    assert not [one for one in looked if "far-x" in one]
    # An ordinary path is resolved as before.
    skill = plugin / "skills" / "a" / "SKILL.md"
    assert model_native.only_given("Read", {"file_path": str(skill)}, set(), str(plugin))
    mine = os.path.normcase(str((tmp_path / "a.py").resolve()))
    assert model_native._subjects({"kind": "read", "path": "a.py"}, tmp_path) == [f"read {mine}"]
    assert model_native._all_named(tmp_path, "a.py", ["a.py"])


# The audit events of a look that names its path, each stopped before it looks (`far_looks`):
# what `iterdir` and `glob` call inside differs between Pythons; their events do not.
LOOKS = frozenset(
    ("open", "os.listdir", "os.scandir", "glob.glob", "pathlib.Path.glob", "pathlib.Path.rglob")
    + ("subprocess.Popen", "os.chdir")  # (a program started there: its cwd, or a word of it)
)
_watched: list[tuple[str, Callable[[str, object], None]]] = []  # (the running test's, if any)
_hooked: list[bool] = []


def _audited(event: str, args: tuple) -> None:
    for marker, seen in _watched if event in LOOKS else ():
        if marker in str(args):
            seen(event, args)
            raise FileNotFoundError(marker)  # (before it looks)


def far_looks(monkeypatch, marker: str) -> list[str]:
    """Each look on disk at a path holding `marker` from now on, with the line of KOLONİ's that
    made it: none of them really looks. A resolve, a stat, a realpath or an is-it-there is stood
    in for; an open, a folder's listing or glob, or a program started there, is stopped by an
    audit hook (one for the process, inert outside such a test)."""
    looked: list[str] = []
    real_resolve = Path.resolve

    def seen(what: str, path: object) -> None:
        ours = [
            f"{Path(f.filename).name}:{f.lineno}"
            for f in traceback.extract_stack()
            if "app" in Path(f.filename).parts
        ]
        callers = [one for one in ours if not one.startswith("commands")]  # (past its steps there)
        looked.append(f"{what} {str(path)[:200]} <- {callers[-3:]}")

    def resolve(self, *args, **kwargs):
        if marker in str(self):
            seen("resolve", self)
            return self
        return real_resolve(self, *args, **kwargs)

    def stand_in(name, real, answer):
        def look(path, *args, **kwargs):
            if marker in str(path):
                seen(name, path)
                return answer(path)
            return real(path, *args, **kwargs)

        return look

    def missing(_path):
        raise FileNotFoundError(marker)

    monkeypatch.setattr(Path, "resolve", resolve)
    for name in ("stat", "lstat"):
        monkeypatch.setattr(os, name, stand_in(name, getattr(os, name), missing))
    for name in ("exists", "lexists", "isdir", "isfile"):
        monkeypatch.setattr(os.path, name, stand_in(name, getattr(os.path, name), lambda _: False))
    monkeypatch.setattr(os.path, "realpath", stand_in("realpath", os.path.realpath, os.fspath))
    if not _hooked:  # (a hook stays for the process's life: one, added once)
        sys.addaudithook(_audited)
        _hooked.append(True)
    monkeypatch.setattr(sys.modules[__name__], "_watched", [(marker, seen)])
    return looked


# A far path a turn names: on Windows the local device form (nothing is dialled, even where
# something looked); elsewhere `//host/...`, this machine's own root there. Far by its string
# on both (`far_or_device`).
FAR_HERE = "\\\\.\\C:\\koloni-far-dev" if sys.platform == "win32" else "//koloni-far-dev/s/x"


def test_a_far_path_a_native_cli_names_is_refused_by_its_name_and_never_looked_up(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,  # noqa: F811
    monkeypatch,
):
    looked = far_looks(monkeypatch, "koloni-far-dev")
    client, provider, _ = claude_app(
        [
            {"tool": "Read", "input": {"file_path": FAR_HERE}, "result": "x"},
            {"tool": "Write", "input": {"file_path": FAR_HERE + "2", "content": "x"}},
            {"tool": "Grep", "input": {"pattern": "x", "path": FAR_HERE}, "result": "x"},
            {"say": "done"},
        ]
    )
    cid, run_id = claude_start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert looked == [], looked
    # What the model is told: refused by the path's name, at Full auto too, nobody asked.
    told = claude_app.record()["asked"]
    assert [one.get("behavior") for one in told] == ["deny"] * 3, told
    assert all("is never opened: it is a network path" in one["message"] for one in told), told


def test_copilots_read_and_write_of_a_far_path_are_refused_and_never_looked_up(
    copilot_native,  # noqa: F811
    wait_run,
    project_dir,  # noqa: F811
    monkeypatch,
):
    looked = far_looks(monkeypatch, "koloni-far-dev")
    # (its protocol 3: its own read and write requests, as its stand-in sends them)
    client, provider = copilot_native(
        [
            {"read": FAR_HERE, "result": "x"},
            {"write": FAR_HERE + "2", "content": "x\n"},
            {"write": FAR_HERE + "3", "content": "x\n", "edits": True},  # (as a file edit)
            {"say": "ok"},
        ]
    )
    cid, run_id = copilot_start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert looked == [], looked
    answered = [(a["kind"], a["result"]["kind"]) for a in copilot_native.record()["answers"]]
    assert answered == [("read", "reject"), ("write", "reject"), ("write", "reject")], answered
    assert snap["file_changes"] == []


def test_a_far_path_in_a_working_copy_is_none_it_shares_and_never_looked_up(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from app.agent.cards import _shared

    (tmp_path / "pkg").mkdir()
    copy = SimpleNamespace(links={"node_modules": tmp_path.resolve()})
    looked = far_looks(monkeypatch, "koloni-far-dev")
    assert not _shared(copy, Path(FAR_HERE))  # (so refused: outside the copy)
    assert looked == [], looked
    assert _shared(copy, tmp_path / "pkg")  # (one it shares, as before)


@pytest.mark.parametrize(
    "command",
    [
        "rg secret src",  # (a search: its paths are read from where it runs)
        "apply_patch <<'EOF'\n*** Begin Patch\n*** Add File: b.py\n+x\n*** End Patch\nEOF",
    ],
)
def test_a_command_a_native_cli_says_runs_in_a_far_folder_is_asked_and_nothing_looks_there(
    native_app,  # noqa: F811
    wait_run,
    project_dir,  # noqa: F811
    monkeypatch,
    command,
):
    looked = far_looks(monkeypatch, "koloni-far-dev")
    # (Codex's own word of where it runs)
    client, provider, _ = native_app([{"run": command, "cwd": FAR_HERE}, {"say": "ok"}])
    cid, run_id = codex_start(client, project_dir, provider)
    (card,) = wait_status(client, cid, "waiting_approval")["commands"]
    assert card["status"] == "proposed"  # (out of the folder it works in: Full auto too)
    client.get(f"/api/conversations/{cid}")  # (its card, as the page shows it)
    client.post(f"/api/commands/{card['id']}/reject")
    wait_run(client, cid, run_id)
    assert looked == [], looked
    assert not (project_dir / "b.py").exists()


def again(client, cid, native_app, wait_run, steps):
    """One more turn of the chat's stand-in Codex, playing `steps`; it ends."""
    native_app.rescript(steps)
    run = client.post(f"/api/conversations/{cid}/messages", json={"content": "again"}).json()["run"]
    return wait_run(client, cid, run["id"])


def test_a_far_folder_approved_on_its_card_is_never_looked_up_nor_kept_as_the_test_folder(
    native_app,  # noqa: F811
    wait_run,
    project_dir,  # noqa: F811
    monkeypatch,
):
    """The user ran Codex's test line in a far folder from its card: what it did there was theirs
    to allow. KOLONİ does not look the folder up afterwards - whether that line changed the
    project, a test line to keep - nor keeps it as the project's test folder, which a later turn
    with a change would look into (its coverage settings) unasked."""
    looked = far_looks(monkeypatch, "koloni-far-dev")
    client, provider, _ = native_app(
        [
            {"run": "python -m pytest -q", "cwd": FAR_HERE, "output": "1 passed in 0.01s\n"},
            {"write": "b.py", "content": "x = 1\n"},
            {"say": "done"},
        ]
    )
    cid, run_id = codex_start(client, project_dir, provider)
    (card,) = wait_status(client, cid, "waiting_approval")["commands"]
    assert client.post(f"/api/commands/{card['id']}/approve", json={}).status_code == 200
    snap = wait_run(client, cid, run_id)
    assert [one["status"] for one in snap["commands"]] == ["exited"]
    again(
        client, cid, native_app, wait_run, [{"write": "c.py", "content": "y = 2\n"}, {"say": "ok"}]
    )
    assert looked == [], looked
    assert client.get("/api/projects").json()[0]["tests_found"] == {}


def test_a_far_test_folder_an_older_save_kept_is_never_looked_up(
    native_app,  # noqa: F811
    wait_run,
    project_dir,  # noqa: F811
    monkeypatch,
):
    looked = far_looks(monkeypatch, "koloni-far-dev")
    client, provider, _ = native_app([{"say": "ok"}])
    cid, run_id = codex_start(client, project_dir, provider)
    wait_run(client, cid, run_id)
    old = {"command": "python -m pytest -q", "from": "agent", "at": "2026-11-28T00:00:00+00:00"}
    with client.app.state.session_factory() as session:
        (one,) = session.scalars(select(Project)).all()
        one.tests_found = {test_found.folder_key(FAR_HERE): old}  # (as one was kept then)
        session.commit()
    again(
        client, cid, native_app, wait_run, [{"write": "c.py", "content": "y = 2\n"}, {"say": "ok"}]
    )
    assert looked == [], looked


# A far file a line runs, by its own path (the local device form on Windows; `//host/...` else).
_SEP = "\\" if sys.platform == "win32" else "/"
_SLASHED = FAR_HERE.replace("\\", "/")  # (its slashes as a POSIX shell writes them)
FAR_RUNS = list(
    dict.fromkeys(
        [
            f"node {FAR_HERE}{_SEP}x.js",
            f'node "{FAR_HERE}{_SEP}x.js"',
            f"bash {FAR_HERE}{_SEP}x.sh",
            f"node {_SLASHED}/x.js",
        ]
    )
)


@pytest.mark.parametrize(
    "step", [{"run": "node x.js", "cwd": FAR_HERE}, *({"run": line} for line in FAR_RUNS)]
)
def test_a_night_jobs_parked_card_never_looks_up_a_far_folder_or_file(
    native_app,  # noqa: F811
    wait_run,
    project_dir,  # noqa: F811
    monkeypatch,
    step,
):
    """A night job's Codex says `node x.js` runs in a far folder, or runs a far file by its path:
    its card is parked, and the file it runs is not looked for - the morning's row says the line
    was not read whole."""
    looked = far_looks(monkeypatch, "koloni-far-dev")
    client, provider, _ = native_app(
        [{**step, "output": "hi\n"}, {"say": "done, node waits"}],
        default_steps=[to_do({"jobs": [{"title": "one"}]}), text("on your To-do")],
    )
    client.headers.update(ORIGIN)
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    client.patch(f"/api/conversations/{cid}", json={"permission_mode": "ask"})
    first = client.post(f"/api/conversations/{cid}/messages", json={"content": "sleep"}).json()
    wait_run(client, cid, first["run"]["id"])
    client.patch(f"/api/conversations/{cid}", json={"provider_id": provider["id"]})
    assert go_away(client, cid, kept_out=[]).status_code == 200
    night = ended(client, pid)
    (card,) = commands_in(client, night["jobs"][0]["conversation_id"])
    assert card["status"] == "parked", card
    (row,) = waiting(client, night["id"])  # (the morning's list, as the page shows it)
    assert row["wrote"] == parked.UNREAD_FILES, row
    assert looked == [], looked


@pytest.mark.parametrize("line", ["cd {far} && node x.js", "pushd {far} & make"])
def test_a_line_that_goes_to_a_far_folder_is_not_read_and_nothing_looks_there(
    tmp_path, monkeypatch, line
):
    looked = far_looks(monkeypatch, "koloni-far-dev")
    # (in the folder it runs in: the `cd` of its line goes to the far one)
    assert named_files(tmp_path, line.format(far=FAR_HERE.replace("\\", "/")), ".") is None
    assert looked == [], looked


@pytest.mark.parametrize("line", FAR_RUNS)
def test_the_file_a_line_runs_is_never_looked_up_where_it_is_far(tmp_path, monkeypatch, line):
    """The file a line runs, found by its name (`_named_file`: Full auto's judge, its look again
    as the line runs, a parked card), is not looked up where its name or its folder is far - as
    none found: the judge reads the line alone, a parked card's is not read whole."""
    looked = far_looks(monkeypatch, "koloni-far-dev")
    assert _named_file(tmp_path, line, ".") == (None, False)
    assert _named_file(tmp_path, "node x.js", FAR_HERE) == (None, False)
    for cwd in (".", FAR_HERE):  # (nothing found, nothing changed)
        assert not RiskJudgeMixin._risk_moved(line, _Seen(tmp_path, cwd, None, None, "", []))
    assert named_files(tmp_path, line, ".") is None
    assert looked == [], looked
    # An ordinary file of the folder is found as before.
    (tmp_path / "x.js").write_text("1\n")
    assert _named_file(tmp_path, "node x.js", ".")[0] == (tmp_path / "x.js").resolve()
    assert named_files(tmp_path, "node x.js", ".") == [(tmp_path / "x.js").resolve()]


@pytest.mark.judge
@pytest.mark.no_po
@pytest.mark.parametrize("line", FAR_RUNS)
def test_full_auto_s_judge_never_looks_up_a_far_file_a_line_runs(
    judging,  # noqa: F811
    project_dir,  # noqa: F811
    monkeypatch,
    line,
):
    """Its line judged as one whose file could not be read: by its words, never let by."""
    looked = far_looks(monkeypatch, "koloni-far-dev")
    client, _lead, judge, executor = judging([cmd(line), text("left")], [said("risky")], [])
    _pid, cid, run_id = begin(client, project_dir, "go", check="ask")
    settled(client, cid, run_id)
    assert looked == [], looked
    assert len(judge.calls) == 1 and executor.started == [], judge.calls


def test_a_far_folder_the_orchestrator_names_for_its_tests_is_refused_by_its_name(
    tmp_path, monkeypatch
):
    # (slice 3a: `run_checks`' `tests`, or its answer to the app's question - never kept, never
    # looked at)
    looked = far_looks(monkeypatch, "koloni-far-dev")
    for far in (FAR_HERE, FAR_HERE.replace("\\", "/")):
        taken, left = test_found.named([{"command": "pytest", "folder": far}], tmp_path)
        assert (taken, left) == ([], [('"pytest"', test_found.NOT_INSIDE)])
    assert looked == [], looked


def test_migration_0060_goes_up_and_down(tmp_path):
    db = tmp_path / "m.db"
    cfg = _config(db)
    command.upgrade(cfg, "0059")
    with sqlite3.connect(db) as conn:
        conn.execute(
            "INSERT INTO roles (id, name, description, instructions, tools, builtin, "
            "created_by_agent, created_at, updated_at) VALUES ('l', 'Lead', '', '', "
            "'[\"ask_user\"]', 1, 0, '2026-10-22 10:00:00', '2026-10-22 10:00:00')"
        )
    command.upgrade(cfg, "0060")
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT tools FROM roles").fetchone() == ('["ask_user", "ask_folder"]',)
        conn.execute("INSERT INTO open_folders (path, access) VALUES ('C:/x', 'read')")
        columns = [row[1] for row in conn.execute("PRAGMA table_info(projects)")]
        assert "read_in" in columns
    command.downgrade(cfg, "0059")
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT tools FROM roles").fetchone() == ('["ask_user"]',)
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master")}
        assert "open_folders" not in tables
        assert "read_in" not in [row[1] for row in conn.execute("PRAGMA table_info(projects)")]


def test_browsers_profiles_and_windows_keys_are_never_opened_but_temp_is(tmp_path, monkeypatch):
    from app.workspace import _kept_out, never

    local, roaming = tmp_path / "Local", tmp_path / "Roaming"
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    monkeypatch.setenv("APPDATA", str(roaming))
    for secret in (
        local / "Google/Chrome/User Data/Default/Cookies",
        local / "Microsoft/Edge/User Data/Default/Login Data",
        roaming / "Mozilla/Firefox/Profiles/x/logins.json",
        roaming / "Microsoft/Protect/S-1-5/key",
    ):
        assert never(secret), secret
    assert _kept_out(local)  # it holds a browser's profile: no list may hold it whole
    assert never(local / "Temp" / "work") is None


def test_macos_and_linux_browsers_profiles_and_keys_are_never_opened(tmp_path, monkeypatch):
    from app.workspace import _kept_out, never

    home = tmp_path / "home"
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("HOME", str(home))
    mac = home / "Library/Application Support"
    for secret in (
        mac / "Google/Chrome/Default/Cookies",
        mac / "Microsoft Edge/Default/Login Data",
        mac / "BraveSoftware/Brave-Browser/Default/Cookies",
        mac / "Firefox/Profiles/x/logins.json",
        home / ".mozilla/firefox/x/key4.db",
        home / ".config/google-chrome/Default/Cookies",
        home / ".config/chromium/Default",
        home / ".config/microsoft-edge/Default",
        home / ".config/BraveSoftware/x",
        home / "Library/Keychains/login.keychain-db",
        home / ".gnupg/private-keys-v1.d",
        home / ".local/share/keyrings/login.keyring",
    ):
        assert never(secret), secret
    assert _kept_out(mac)  # it holds a browser's profile: no list may hold it whole
    assert never(mac / "Code/User/settings.json") is None


@pytest.mark.skipif(sys.platform == "win32", reason="macOS's and Linux's own folders")
def test_the_system_s_own_folders_are_never_opened_on_macos_and_linux(tmp_path):
    from app.workspace import never

    for system in (
        "/etc/passwd",
        "/System/Library",
        "/usr/bin/env",
        "/bin/sh",
        "/sbin",
        "/Library/Preferences",
    ):
        assert never(Path(system)) == "it is the system's own", system
    assert never(Path("/usr")) and never(Path("/usr/lib/x"))
    assert never(Path("/usr/local/src/project")) is None  # the user's own may lie there
    assert never(tmp_path / "work") is None


def test_on_macos_a_place_never_opened_is_closed_in_any_case(tmp_path, monkeypatch):
    from app.workspace import _kept_out, never

    home = tmp_path / "home"
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(sys, "platform", "darwin")  # its disk (APFS) has no case
    assert never(home / "library/keychains/login.keychain-db")
    assert never(home / "LIBRARY/Application Support/google/CHROME/Default/Cookies")
    assert _kept_out(home / "Library/APPLICATION SUPPORT")  # it holds a browser's profile
    assert never(home / "Library/Application Support/Code") is None
