"""k-tmp-sil: "Agents may delete what is disposable without asking" is gone, with the table behind it
(`app.shell.disposable`) - every delete is Full auto's judge's: a build folder git ignores, a merged
branch, KOLONİ's own command's or a CLI's. The setting is no longer served nor taken (an old page's
PATCH that still sends it gets 422), and a command row from before the upgrade is read and shown
with no note of it. `git_looks.default_branch` stays: the git tool's."""

import pytest

from app.db.models import Command
from app.shapes.schemas import CommandOut
from app.shell import git_looks
from tests.fakes import Script, ScriptedExecutor
from tests.keyed import OWN
from tests.test_agent_commands import cmd
from tests.test_chat_flow import start_in_mode, text
from tests.test_codex_app_server_scenarios import ACCEPT, RUN, answers
from tests.test_native_agent import native_app  # noqa: F401  (a fixture)
from tests.test_native_agent import start as start_native
from tests.test_take_in_scenarios import git, needs_git, repository
from tests.turn_helpers import judge_says


@pytest.fixture
def at_git(project_dir, monkeypatch):
    """The project as a git repository: build/ ignored (and there), a branch `old` merged."""
    empty = project_dir.parent / "gitconfig"
    empty.write_text("")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    (project_dir / ".gitignore").write_text("build/\n")
    repository(project_dir)
    git(project_dir, "branch", "old")
    (project_dir / "build").mkdir()
    return project_dir


def test_the_switch_is_gone_from_the_settings_and_an_old_pages_patch_is_refused(client):
    assert "disposable_deletes" not in client.get("/api/settings").json()
    said = client.patch("/api/settings", json={"disposable_deletes": True}, headers=OWN)
    assert said.status_code == 422


@needs_git
def test_a_build_folder_and_a_merged_branch_deleted_by_koloni_s_own_command_are_judged(
    make_client, wait_run, at_git, monkeypatch
):
    asked = judge_says(monkeypatch, "fine")
    executor = ScriptedExecutor([Script([""]), Script([""])])
    client, _ = make_client(
        [cmd("git branch -D old", "k1"), cmd("rm -rf build", "k2"), text("done")],
        executor=executor,
    )
    cid, run_id = start_in_mode(client, at_git, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert sorted(asked) == ["git branch -D old", "rm -rf build"]
    assert [c["status"] for c in snap["commands"]] == ["exited", "exited"]
    assert not any("disposable" in c for c in snap["commands"])


@needs_git
def test_a_clis_own_delete_is_judged(native_app, wait_run, at_git, monkeypatch):  # noqa: F811
    asked = judge_says(monkeypatch, "fine")
    client, provider, _ = native_app([{"run": "git branch -D old", "output": ""}, {"say": "ok"}])
    cid, run_id = start_native(client, at_git, provider, "full_auto")
    (ran,) = wait_run(client, cid, run_id)["commands"]
    assert ran["origin"] == "cli" and asked == ["git branch -D old"]
    assert answers(native_app) == [(RUN, ACCEPT)]


def test_a_command_row_carries_no_note_of_it():
    # (0236 drops the column: a row from before the upgrade is read as any - the page's own test
    # shows it with no note, `commands.test.tsx`)
    assert not hasattr(Command, "disposable") and "disposable" not in CommandOut.model_fields


@needs_git
def test_the_default_branch_is_the_remotes_else_main(at_git):
    assert git_looks.default_branch(at_git) == "main"
    git(at_git, "branch", "develop")
    git(at_git, "update-ref", "refs/remotes/origin/develop", "HEAD")
    git(at_git, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/develop")
    assert git_looks.default_branch(at_git) == "develop"
