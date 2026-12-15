"""Working copies, second part (slice 19c): the acceptance set, written before the code.

What slice 19b left open: a command run before the first write still ran in the project, and
after a restart the work kept in a copy could only be looked up in a folder. Now a
sub-agent's first command gets it its copy as its first write does, and what a restart
interrupted comes back as a card: Apply puts it in the project, Discard removes the folder.
"""

import pytest

import app.workspace.copies

if not hasattr(
    app.workspace.copies, "BASE_FILE"
):  # written before the code: skipped until it exists
    pytest.skip("slice 19c is not built yet", allow_module_level=True)

from app.agent import take_in_gates  # noqa: E402
from app.config import load_settings  # noqa: E402
from app.main import create_app  # noqa: E402
from tests.conftest import Gate  # noqa: E402
from tests.fakes import ScriptedModel  # noqa: E402
from tests.keyed import TestClient  # noqa: E402
from tests.test_chat_flow import text  # noqa: E402
from tests.test_claim_scenarios import agent, calls, git_project, write  # noqa: E402
from tests.test_copy_scenarios import one, run  # noqa: E402
from tests.test_parallel import until  # noqa: E402
from tests.test_spawn import call, step  # noqa: E402
from tests.test_take_in_scenarios import LONG, card, needs_git  # noqa: E402

pytestmark = needs_git
ORIGIN = "http://127.0.0.1:8790"
MAKES = "python -c \"open('made.txt','w').write('by a command')\""


@pytest.fixture(autouse=True)
def take_in_on(monkeypatch):
    """K3a: as the app runs - each Coder here on a branch of a git project (0.1.14)."""
    monkeypatch.setattr(take_in_gates, "ON", True)


def test_a_command_run_before_any_write_runs_in_the_copy_too(
    make_client, wait_run, project_dir, monkeypatch
):
    # (K3a: its place is its branch's worktree, in a git project; its work waits on its card)
    git_project(project_dir, monkeypatch)
    first = Gate()
    client, model, cid, run_id = one(
        make_client,
        project_dir,
        [
            step(run(MAKES)),
            first.step(text("A done")),
        ],
    )
    # (its worktree is made before it starts: git's own time, as `start(repo=True)` waits)
    snap = until(
        client,
        cid,
        lambda s: (
            any(a["name"] == "Coder" for a in s["agents"])
            and [one for one, _ in calls(s, "Coder", "run_command")] == ["succeeded"]
        ),
        timeout=LONG,
    )
    first.wait_partial()
    assert agent(snap, "Coder")["copy"]["state"] == "own"  # (its worktree)
    assert not (project_dir / "made.txt").exists()  # not in the project while at work
    first.release()
    wait_run(client, cid, run_id)
    merge = card(client, cid, "kept")
    assert not (project_dir / "made.txt").exists()  # (it waits for a take_in or the user's Merge)
    assert client.post(f"/api/merges/{merge['id']}/approve").status_code == 200
    assert (project_dir / "made.txt").read_text(encoding="utf-8") == "by a command"


def test_an_agent_that_only_reads_leaves_nothing_to_take_in(
    make_client, wait_run, project_dir, settings_env, monkeypatch
):
    # (K3a: a Coder the Orchestrator opens has its branch's worktree before it starts, read or
    # write - one that changed nothing leaves no card; where git holds no branch, no place at all)
    git_project(project_dir, monkeypatch)
    client, model, cid, run_id = one(
        make_client,
        project_dir,
        [
            step(call("read_file", {"path": "hello.py"}, "r")),
            step(call("list_dir", {}, "l")),
            text("A done"),
        ],
    )
    snap = until(
        client,
        cid,
        lambda s: any(a["name"] == "Coder" and a["status"] == "completed" for a in s["agents"]),
        timeout=LONG,
    )
    wait_run(client, cid, run_id)
    snap = client.get(f"/api/conversations/{cid}").json()
    assert agent(snap, "Coder")["copy"]["state"] == "own"  # (it had its worktree)
    assert snap["merges"] == [] and worktrees(settings_env, project_dir) == []  # (gone with it)


def interrupted(settings_env, project_dir, branch=None):
    """A turn whose Coder's card is waiting when the app is closed - its copy holds AGENTS.md, a
    file that steers agents, asked about at Auto-edit; returns the conversation's id. `branch`: a
    test's monkeypatch, in a module run as the app runs (take_in on) - the project is made a git
    repository first, the Coder works on a branch of its own, and its finished work waits on its
    card as kept, for a take_in or the user's Merge (0.1.14)."""
    if branch is not None:
        git_project(project_dir, branch)
    app_ = create_app(
        load_settings(settings_env),
        model=ScriptedModel(
            {
                "Lead": [
                    step(call("spawn_agent", {"role": "Coder", "task": "do it"}, "s")),
                    text("done"),
                ],
                "Coder": [step(write("AGENTS.md", "A")), text("A done")],
            }
        ),
    )
    with TestClient(app_, base_url="http://127.0.0.1:8790") as client:
        client.headers["Origin"] = ORIGIN
        pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
        cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
        assert (
            client.patch(
                f"/api/conversations/{cid}",
                json={"permission_mode": "auto_edit", "spawn_approval": "never"},
            ).status_code
            == 200
        )
        client.post(f"/api/conversations/{cid}/messages", json={"content": "go"})
        if branch is None:
            until(client, cid, lambda s: [m["status"] for m in s["merges"]] == ["pending"])
        else:  # (a worktree made and its commit: git's own time, as `start(repo=True)` waits)
            until(client, cid, lambda s: [m["status"] for m in s["merges"]] == ["kept"], timeout=20)
    return cid


def again(settings_env):
    client = TestClient(create_app(load_settings(settings_env)), base_url="http://127.0.0.1:8790")
    client.headers["Origin"] = ORIGIN
    return client


def worktrees(settings_env, project_dir):
    """The worktrees KOLONİ keeps for the project's branches (`copies.make_branch`)."""
    held = app.workspace.copies.in_project(
        project_dir, load_settings(settings_env).runtime_root, app.workspace.copies.WORKTREES
    )
    return [one for one in held.iterdir() if one.is_dir()] if held and held.is_dir() else []


def test_after_a_restart_the_kept_work_can_be_put_in_the_project(
    settings_env, project_dir, monkeypatch
):
    cid = interrupted(settings_env, project_dir, branch=monkeypatch)
    with again(settings_env) as client:
        (card,) = client.get(f"/api/conversations/{cid}").json()["merges"]
        assert card["status"] == "kept" and card["branch"]["name"].startswith("koloni/coder")
        assert [f["path"] for f in card["files"]] == ["AGENTS.md"]
        assert not (project_dir / "AGENTS.md").exists()
        assert client.post(f"/api/merges/{card['id']}/approve").status_code == 200
        snap = client.get(f"/api/conversations/{cid}").json()
        assert snap["merges"][0]["status"] == "applied"
        assert [f["status"] for f in snap["file_changes"]] == ["merged"]
        assert (project_dir / "AGENTS.md").read_text(encoding="utf-8") == "A"
        assert worktrees(settings_env, project_dir) == []
        # and it is taken once
        assert client.post(f"/api/merges/{card['id']}/approve").status_code == 409


def test_after_a_restart_what_changed_in_the_project_meanwhile_is_not_written_over(
    settings_env, project_dir, monkeypatch
):
    cid = interrupted(settings_env, project_dir, branch=monkeypatch)
    (project_dir / "AGENTS.md").write_text("THE USER'S OWN", encoding="utf-8")
    with again(settings_env) as client:
        (card,) = client.get(f"/api/conversations/{cid}").json()["merges"]
        assert card["status"] == "kept", card
        went = client.post(f"/api/merges/{card['id']}/approve")
        # (its Merge is held - whose side of the file is taken is the user's to say - and the
        # card still waits)
        assert went.status_code == 409 and "AGENTS.md" in went.json()["detail"], went.text
        assert (project_dir / "AGENTS.md").read_text(encoding="utf-8") == "THE USER'S OWN"
        assert client.get(f"/api/conversations/{cid}").json()["merges"][0]["status"] == "kept"


def test_after_a_restart_discard_removes_the_kept_folder_and_nothing_else(
    settings_env, project_dir, monkeypatch
):
    cid = interrupted(settings_env, project_dir, branch=monkeypatch)
    with again(settings_env) as client:
        (card,) = client.get(f"/api/conversations/{cid}").json()["merges"]
        assert client.post(f"/api/merges/{card['id']}/reject").status_code == 200
        snap = client.get(f"/api/conversations/{cid}").json()
        assert snap["merges"][0]["status"] == "rejected"
        assert [f["status"] for f in snap["file_changes"]] == ["rejected"]
        assert not (project_dir / "AGENTS.md").exists()
        assert (project_dir / "hello.py").read_text(encoding="utf-8") == "print('hi')\n"
        assert worktrees(settings_env, project_dir) == []
    # the next start has nothing left to offer
    with again(settings_env) as client:
        assert client.get(f"/api/conversations/{cid}").json()["merges"][0]["status"] == "rejected"
