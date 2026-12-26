"""The page key is kept from one start to the next (the user, 26 Dec 2026: an open tab and a
bookmark work after a restart), in a file no agent opens, and renewed only from KOLONİ's page."""

import asyncio
import json
import logging
import os
import re
import stat
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

import app.db.session
from app import backup, page_key
from app.agent.computer_mixin import _path_refused
from app.api import events
from app.config import load_settings
from app.llm import raw
from app.main import create_app, new_link, open_code
from app.shell import own_data
from app.shell.command_facts import KOLONI_DATA
from app.workspace import Workspace, WorkspaceError, never, project_files
from tests.conftest import scaled
from tests.keyed import TestClient
from tests.test_command_look_lands import linked, unlinked
from tests.test_koloni_limits_seams import layout, limit_of  # noqa: F401  (a fixture)

OWN = {"Origin": "http://127.0.0.1:8790"}
KEY = re.compile(r"[A-Za-z0-9_-]{43}")


@pytest.fixture
def own_app(settings_env):
    """An app that keeps its key, and the file it is in."""
    made = create_app(load_settings(settings_env))
    return made, Path(settings_env["KOLONI_RUNTIME_ROOT"]) / page_key.NAME


def test_a_restart_has_the_same_key_and_the_old_tab_goes_on(settings_env, own_app):
    first, file = own_app
    key = first.state.page_key
    assert KEY.fullmatch(key) and file.read_text("ascii") == key
    if os.name != "nt":
        assert stat.S_IMODE(file.stat().st_mode) == 0o600
    again = create_app(load_settings(settings_env))
    assert again.state.page_key == key
    with TestClient(again, base_url="http://127.0.0.1:8790") as tab:
        assert tab.get("/api/projects", headers={"X-KOLONI-Key": key}).status_code == 200


def test_a_given_key_wins_and_is_not_written_down(settings_env, tmp_path):
    made = create_app(load_settings({**settings_env, "KOLONI_PAGE_KEY": "k" * 40}))
    root = made.state.settings.runtime_root
    assert made.state.page_key == "k" * 40
    assert not list(root.glob(f"{page_key.NAME}*"))
    # Nor is it renewed: the next start would have the given one again.
    with TestClient(made, base_url="http://127.0.0.1:8790") as page:
        refused = page.post("/api/open/new", headers=OWN)
        assert refused.status_code == 409 and "KOLONI_PAGE_KEY" in refused.json()["detail"]
    assert made.state.page_key == "k" * 40


@pytest.mark.parametrize("held", [b"", b"short", b"\xff" * 43, b"a" * 5000, b"a" * 42 + b"/"])
def test_a_file_that_holds_no_key_gets_a_new_one(tmp_path, held):
    file = tmp_path / page_key.NAME
    file.write_bytes(held)
    made = page_key.at_start(tmp_path)
    assert KEY.fullmatch(made) and file.read_text("ascii") == made
    assert page_key.at_start(tmp_path) == made
    assert os.listdir(tmp_path) == [page_key.NAME]  # (no part of it is left)


def test_a_key_that_cannot_be_kept_is_this_starts_only(tmp_path, monkeypatch, caplog):
    def full(_handle):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(page_key.os, "fsync", full)
    with caplog.at_level(logging.WARNING, logger="app.page_key"):
        made = page_key.at_start(tmp_path)
    assert KEY.fullmatch(made) and "No space left" in caplog.text and made not in caplog.text
    assert os.listdir(tmp_path) == []


def test_of_two_starts_at_once_both_have_the_key_of_the_first(tmp_path, monkeypatch):
    theirs = "t" * 43
    fsync = os.fsync

    def meanwhile(handle):  # (the other start keeps its key as this one is about to)
        (tmp_path / page_key.NAME).write_text(theirs, "ascii")
        fsync(handle)

    monkeypatch.setattr(page_key.os, "fsync", meanwhile)
    assert page_key.at_start(tmp_path) == theirs
    assert (tmp_path / page_key.NAME).read_text("ascii") == theirs


def test_a_folder_link_in_its_place_is_not_followed(tmp_path):
    elsewhere, root = tmp_path / "elsewhere", tmp_path / "rt"
    elsewhere.mkdir()
    root.mkdir()
    linked(elsewhere, root / page_key.NAME)
    assert KEY.fullmatch(page_key.at_start(root))
    assert os.listdir(elsewhere) == []
    if (root / page_key.NAME).is_dir():  # (Windows: a junction is not replaced)
        unlinked(root / page_key.NAME)


@pytest.mark.skipif(sys.platform == "win32", reason="a file's link needs a right on Windows")
def test_a_file_link_in_its_place_is_not_followed(tmp_path):
    planted = tmp_path / "planted"
    planted.write_text("p" * 43, "ascii")
    root = tmp_path / "rt"
    root.mkdir()
    (root / page_key.NAME).symlink_to(planted)
    made = page_key.at_start(root)
    assert made != "p" * 43 and planted.read_text("ascii") == "p" * 43
    assert not (root / page_key.NAME).is_symlink() and page_key.at_start(root) == made


def test_a_new_link_ends_the_old_key_and_the_code_not_used_yet(settings_env, own_app, capsys):
    made, file = own_app
    old = made.state.page_key
    with TestClient(made, base_url="http://127.0.0.1:8790") as page:
        # Only KOLONİ's own page: neither another origin nor none (an agent's command).
        for headers in ({}, {"Origin": "http://evil.example"}):
            assert page.post("/api/open/new", headers=headers).status_code == 403
        assert page.post("/api/open/new", headers={**OWN, "X-KOLONI-Key": ""}).status_code == 401
        assert made.state.page_key == old
        raw.hidden("")  # (the secrets are read: the new one has to be read anew)
        code = open_code(made.state)
        answer = page.post("/api/open/new", headers=OWN)
        new = answer.json()["key"]
        assert answer.status_code == 200 and KEY.fullmatch(new) and new != old
        assert page.get("/api/projects").status_code == 401  # (it still carries the old one)
        page.headers["X-KOLONI-Key"] = new
        assert page.get("/api/projects").status_code == 200
        assert page.post("/api/open", json={"code": code}, headers=OWN).status_code == 401
    assert f"http://127.0.0.1:8790/#key={new}" in capsys.readouterr().out
    assert raw.hidden(f"key={new}") == f"key={raw.HIDDEN}"
    assert file.read_text("ascii") == new
    assert create_app(load_settings(settings_env)).state.page_key == new


def test_a_new_link_that_cannot_be_kept_changes_nothing(own_app, monkeypatch):
    made, file = own_app
    old, closing = made.state.page_key, made.state.closing

    def full(_handle):
        raise OSError(28, "No space left on device")

    with TestClient(made, base_url="http://127.0.0.1:8790") as page:
        monkeypatch.setattr(page_key.os, "fsync", full)
        refused = page.post("/api/open/new", headers=OWN)
        assert refused.status_code == 503 and "No space left" in refused.json()["detail"]
        assert page.get("/api/projects").status_code == 200
    assert file.read_text("ascii") == old and made.state.closing is closing


@pytest.mark.anyio
async def test_a_new_link_ends_the_streams_of_the_old_one(own_app):
    """Called as the server calls them: a test client waits for a stream's end."""
    made, _file = own_app
    request = SimpleNamespace(app=made, headers={})
    old = await events.stream_events("c", request, after=0)
    rest = asyncio.ensure_future(anext(old.body_iterator, "ended"))
    await asyncio.sleep(0)
    await new_link(request)
    assert await asyncio.wait_for(rest, scaled(5)) == "ended"
    # One opened since goes on: it waits for what comes.
    since = await events.stream_events("c", request, after=0)
    rest = asyncio.ensure_future(anext(since.body_iterator, "ended"))
    done, _ = await asyncio.wait({rest}, timeout=0.3)
    assert not done
    rest.cancel()
    await asyncio.gather(rest, return_exceptions=True)


@pytest.mark.parametrize(
    "line",
    [
        "cat {rt}/page-key",
        "cp {rt}/page-key x",
        "echo x > {rt}/page-key",
        "rm {rt}/page-key",
        "cat {rt}/page-key.k3j_9",  # (while it is written)
        "cat {rt}/pag*",
        "cd {rt}; cat page-key",
        "type %KOLONI_RUNTIME_ROOT%\\page-key",
        "cat $KOLONI_RUNTIME_ROOT/page-key",
        "python -c \"import os; print(open(os.environ['KOLONI_RUNTIME_ROOT'] + '/page-key').read())\"",
    ],
)
def test_no_command_reaches_it(layout, line):  # noqa: F811
    assert limit_of(line, layout) == KOLONI_DATA


def test_a_projects_own_file_of_that_name_is_not_it(layout):  # noqa: F811
    kind, _project, _runtime = layout
    if kind != "under":
        assert limit_of("cat docs/page-key", layout) == ""
    assert limit_of('git commit -m "the page-key file"', layout) == ""


def test_no_file_tool_search_or_preview_opens_it(layout):  # noqa: F811
    kind, project, runtime = layout
    file = runtime / page_key.NAME
    file.write_text("s" * 43, "ascii")
    assert never(file) and never(file, wide=True)  # (at Full access, a CLI run Native too)
    assert own_data.held(str(file), runtime)
    assert _path_refused(str(file), runtime)  # (what is typed into a program's window)
    ws = Workspace(project)
    paths = [str(file)]
    if kind == "holds":  # (KOLONİ's own checkout as the project: its runtime is inside)
        paths.append(file.relative_to(project).as_posix())
    for path in paths:
        with pytest.raises(WorkspaceError):
            ws.read_text(path)
        with pytest.raises(project_files.Refused):
            project_files.raw(str(project), path)  # (the door with no key)
    assert "s" * 43 not in json.dumps(ws.search("s{43}"), default=str)


def test_it_is_in_no_export_and_a_restore_leaves_it(own_app, tmp_path):
    made, file = own_app
    root, key = made.state.settings.runtime_root, made.state.page_key
    out = tmp_path / "all.zip"
    backup.export(root, made.state.settings.db_path, out, secrets=True)
    with zipfile.ZipFile(out) as archive:
        assert not [name for name in archive.namelist() if page_key.NAME in name]
        assert not any(key.encode() in archive.read(name) for name in archive.namelist())
    made.state.session_factory.kw["bind"].dispose()
    backup.stage(root, out)
    db = made.state.settings.db_path
    assert backup.apply_staged(root, lambda: app.db.session.upgrade_db(db)) is True
    assert file.read_text("ascii") == key
    # A file made to bring one is no export.
    with zipfile.ZipFile(out, "a") as archive:
        archive.writestr(page_key.NAME, "x" * 43)
    with pytest.raises(backup.Refused, match=page_key.NAME):
        backup.stage(root, out)
