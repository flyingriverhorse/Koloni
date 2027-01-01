"""A CLI installed while KOLONİ runs is found where a new terminal finds it, and started."""

import os
import sys
from pathlib import Path

import pytest

from app.executors import host
from app.llm import catalog, own_models
from app.llm.model_cli import ClaudeCliClient

pytestmark = pytest.mark.anyio

later_folders = host._later_folders  # (stood in for every test: conftest)


def program(folder: Path, name: str, does: str = "") -> str:
    """A program `name` in `folder` that runs the one line `does`, as this system starts one."""
    folder.mkdir(parents=True, exist_ok=True)
    windows = sys.platform == "win32"
    at = folder / (f"{name}.cmd" if windows else name)
    at.write_text(f"@{does}\r\n" if windows else f"#!/bin/sh\n{does}\n", encoding="utf-8")
    at.chmod(0o755)
    return str(at)


def same(found: str | None, at: str) -> bool:
    return found is not None and os.path.normcase(found) == os.path.normcase(at)


@pytest.fixture
def places(tmp_path, monkeypatch):
    """KOLONİ's PATH, and a folder a new terminal's PATH has besides."""
    old, new = tmp_path / "old", tmp_path / "new"
    monkeypatch.setenv("PATH", str(old))
    monkeypatch.setattr(host, "_later_folders", lambda: iter([str(new)]))
    return old, new


async def test_a_cli_installed_while_koloni_runs_is_found_and_runs(places):
    _old, new = places
    assert not catalog.installed("claude_cli", None)
    # (as npm leaves it: its command starts `node` by name, installed in the same sitting)
    program(new, "node", "echo it runs")
    program(new, "claude", "node")
    assert catalog.installed("claude_cli", None)
    code, said, _ = await ClaudeCliClient().run_status(["--help"], 60)
    assert (code, said.strip()) == (0, "it runs")


def test_one_path_already_finds_stays_the_one(places):
    old, new = places
    at = program(old, "claude")
    program(new, "claude")
    program(new, "node")
    assert same(host.find_cli("claude"), at)
    env = {"PATH": str(old)}
    assert host.with_node(at, env) is env  # (its commands' PATH is as it was)


def test_vs_codes_stand_in_is_not_copilot_and_hides_none(places, monkeypatch):
    old, new = places
    shim = old / "copilot-shim"
    program(shim, "copilot")
    monkeypatch.setenv("PATH", f"{shim}{os.sep}")
    assert not catalog.installed("copilot_cli", None)
    at = program(new, "copilot")
    assert same(host.find_cli("copilot"), at)


def test_only_nodes_folder_is_added_and_no_empty_entry(places):
    _old, new = places
    at = program(new, "claude")
    assert host.with_node(at, {"PATH": ""}) == {"PATH": ""}  # (no node: nothing to add)
    program(new, "node")
    assert host.with_node(at, {"PATH": ""}) == {"PATH": str(new)}
    assert host.with_node(at, {"PATH": "a"}) == {"PATH": os.pathsep.join(["a", str(new)])}


def test_never_in_the_folder_koloni_runs_in_or_a_relative_one(places, tmp_path, monkeypatch):
    here = tmp_path / "project"
    program(here, "claude")
    program(here / "bin", "claude")
    monkeypatch.chdir(here)
    monkeypatch.setenv("PATH", os.pathsep.join([".", "", "bin"]))
    assert host.find_cli("claude") is None
    # (a path the user gave is that file)
    assert same(host.find_cli(str(here / "bin" / "claude")), program(here / "bin", "claude"))


def test_the_models_list_is_read_of_the_cli_that_is_started(places):
    _old, new = places

    class Row:
        executable, kind = None, "claude_cli"

    assert own_models._on_disk(Row()) is None
    program(new, "claude")
    assert own_models._on_disk(Row()) is not None


def test_windows_path_as_it_is_now_then_the_installers_folders(monkeypatch):
    monkeypatch.setenv("USERPROFILE", r"C:\Users\ada")
    monkeypatch.setenv("APPDATA", r"C:\Users\ada\AppData\Roaming")
    monkeypatch.setenv("LOCALAPPDATA", "relative")
    monkeypatch.setenv("SOME_ROOT", r"D:\tools")
    monkeypatch.setenv("NODE_ROOT", r"D:\as-koloni-started")
    monkeypatch.delenv("NVM_HOME", raising=False)
    monkeypatch.delenv("NOT_KNOWN", raising=False)
    machine = {
        "PATH": r"%SOME_ROOT%\bin;;.;bin;%NOT_KNOWN%\x;%Node_Root%",
        "NODE_ROOT": r"C:\machine",
    }
    # (installed while KOLONİ runs: only the registry knows its name, whose value names another)
    user = {
        "PATH": r"%NVM_HOME%;C:\new",
        "NVM_HOME": r"%APPDATA%\nvm",
        "NODE_ROOT": r"C:\user",
    }
    monkeypatch.setattr(host, "_registry", lambda: [machine, user])
    assert [one.replace("/", "\\") for one in later_folders(windows=True)] == [
        r"D:\tools\bin",
        r"C:\user",
        r"C:\Users\ada\AppData\Roaming\nvm",
        r"C:\new",
        r"C:\Users\ada\.local\bin",
        r"C:\Users\ada\AppData\Roaming\npm",
    ]


@pytest.mark.parametrize(("home", "told"), [("/home/ada", ["/home/ada/.local/bin"]), ("ada", [])])
def test_elsewhere_the_installers_folder_alone(monkeypatch, home, told):
    monkeypatch.setenv("HOME", home)
    monkeypatch.setattr(host, "_registry", lambda: pytest.fail("only Windows has one"))
    assert list(later_folders(windows=False)) == told
