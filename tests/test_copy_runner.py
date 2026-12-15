"""Working copies beyond the acceptance set (slice 19b): what the runner does with a copy
that tests/test_copy_scenarios.py does not ask about - an agent below an agent with a copy,
copies kept up to date, changes as records that can be reverted, what a command did, a
decision made over a file that moved on, a turn nobody watches, a restart.

Whole turns on the scripted model; commands are real ones, run in the copy.
"""

import asyncio
import os
import shutil
import time
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.agent import AgentRunner, take_in_gates
from app.config import load_settings
from app.db.models import Agent, Conversation, FileChange, Merge, Message, Project, Run, ToolCall
from app.db.session import make_engine, make_session_factory, upgrade_db
from app.executors.host import copy_python_path
from app.main import create_app
from app.shell.command_runner import CommandRunner
from app.workspace import copies
from app.workspace.claims import Claims
from tests.conftest import Gate
from tests.fakes import Script, ScriptedExecutor, ScriptedModel
from tests.keyed import TestClient
from tests.test_chat_flow import text
from tests.test_claim_scenarios import agent, calls, git_project, setup, two, write
from tests.test_copy_later_scenarios import MAKES, again
from tests.test_copy_scenarios import files, one, run
from tests.test_parallel import until
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import LONG, same
from tests.test_take_in_tool import take

ORIGIN = "http://127.0.0.1:8790"


@pytest.fixture(autouse=True)
def take_in_on(monkeypatch):
    monkeypatch.setattr(take_in_gates, "ON", True)


@pytest.fixture
def project_dir(project_dir, monkeypatch):
    """K3a, as the app runs: the project a git repository of one commit - each sub-agent the
    Orchestrator opens works on a branch of its own, in a worktree, and its work waits on its card
    for a take_in or the user's Merge (where git holds none it works in the project itself)."""
    return git_project(project_dir, monkeypatch)


def taken(client, cid):
    """The one card that waits as kept - a branch's - taken in by the user's Merge: its answer."""
    snap = until(client, cid, lambda s: merges(s) == ["kept"], timeout=20)
    went = client.post(f"/api/merges/{snap['merges'][0]['id']}/approve")
    assert went.status_code == 200, went.text
    return went.json()


def tree_of(client, snap, name="Coder"):
    """Where the named agent's branch's worktree is, as its record has it."""
    with client.app.state.session_factory() as session:
        return Path(session.get_one(Agent, agent(snap, name)["id"]).copy["tree"])


def began(client, cid, tool, name="Coder"):
    """Once `name` has called `tool`: its worktree is made before it starts - git's own time."""
    until(
        client,
        cid,
        lambda s: any(a["name"] == name for a in s["agents"]) and bool(calls(s, name, tool)),
        timeout=20,
    )


def worktrees(project_dir):
    """The worktrees KOLONİ holds for the project's branches (`.koloni/worktrees/<key>/<name>`)."""
    return [one for one in project_dir.glob(".koloni/worktrees/*/*") if one.is_dir()]


def read(path, id="r"):
    return call("read_file", {"path": path}, id)


def edit(path, old, new, id="e"):
    return call("edit_file", {"path": path, "old_string": old, "new_string": new}, id)


def python(code, id="c"):
    return run(f'python -c "{code}"', id)


def merges(snap):
    return [m["status"] for m in snap["merges"]]


def test_the_files_of_an_agent_below_go_on_to_the_agent_whose_copy_it_changed_them_in(tmp_path):
    table = Claims()
    table.take(tmp_path, "a.txt", "below", line=("owner", "lead"))
    table.take(tmp_path, "b.txt", "owner", line=("lead",))
    table.take(tmp_path, "b.txt", "below", line=("owner", "lead"))
    waiting = table.wait(tmp_path, "a.txt", "other")
    table.release("below", to="owner")
    assert table.of(tmp_path) == [("a.txt", "owner"), ("b.txt", "owner")]
    # whoever waited for it waits for that agent now, and has the file when that is done
    assert (waiting.state, waiting.holder) == ("waiting", "owner")
    table.release("owner")
    assert waiting.state == "held" and table.of(tmp_path) == [("a.txt", "other")]


def test_an_agent_below_one_with_a_copy_works_in_that_copy_and_goes_in_with_it(
    make_client, wait_run, project_dir
):
    above = Gate()
    client, model, cid, run_id = setup(
        make_client,
        project_dir,
        {
            "Lead": [step(call("spawn_agent", {"role": "Coder", "task": "A"}, "s")), text("done")],
            "Coder": [
                step(write("a.txt", "A")),
                step(call("spawn_agent", {"role": "Coder", "task": "B"}, "s2")),
                above.step(text("A done")),
            ],
            "Coder 2": [step(read("a.txt")), step(write("b.txt", "B")), text("B done")],
        },
    )
    began(client, cid, "write_file", "Coder 2")  # (the worktree is made before each starts)
    above.wait_partial()  # the one below is done; the one above is still at work
    snap = until(client, cid, lambda s: agent(s, "Coder 2")["status"] == "completed")
    assert agent(snap, "Coder")["copy"]["state"] == "own"  # (its branch's worktree)
    assert agent(snap, "Coder 2")["copy"] == {"state": "parent"}
    # it read what the agent above it had changed, and nothing of either is in the project
    assert calls(snap, "Coder 2", "read_file")[0][0] == "succeeded"
    assert not (project_dir / "a.txt").exists() and not (project_dir / "b.txt").exists()
    assert snap["merges"] == []
    # what it changed is held by the agent whose copy it is in, until that is taken in
    held = agent(snap, "Coder")["id"]
    assert snap["claims"] == [
        {"path": "a.txt", "agent_id": held},
        {"path": "b.txt", "agent_id": held},
    ]
    told = calls(snap, "Coder 2", "write_file")[0][1]
    assert "From here on you work in Coder's branch's worktree" in told, told
    above.release()
    wait_run(client, cid, run_id)
    # one card, the branch of the agent whose worktree it is: the user's Merge takes both in
    merge = taken(client, cid)
    assert merge["agent_id"] == held and merge["status"] == "applied"
    assert sorted(f["path"] for f in merge["files"]) == ["a.txt", "b.txt"]
    assert (project_dir / "b.txt").read_text(encoding="utf-8") == "B"
    assert client.get(f"/api/conversations/{cid}").json()["claims"] == []


def test_what_a_command_did_in_the_copy_is_taken_too(make_client, wait_run, project_dir):
    code = (
        "import os;open('made.txt','w').write('by a command');os.remove('hello.py');"
        "open('blob.bin','wb').write(bytes([255,0,254]));"
        "open('a.txt','a').write(' and more')"
    )
    client, model, cid, run_id = one(
        make_client,
        project_dir,
        [
            step(write("a.txt", "A")),
            step(python(code)),
            text("A done"),
        ],
    )
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed"
    # (K3a: on its branch with what it wrote itself, as one card; the user's Merge takes it in)
    merge = taken(client, cid)
    assert {f["path"]: f["kind"] for f in merge["files"]} == {
        "a.txt": "new",
        "blob.bin": "new",
        "hello.py": "deleted",
        "made.txt": "new",
    }
    assert (project_dir / "made.txt").read_text(encoding="utf-8") == "by a command"
    assert (project_dir / "a.txt").read_text(encoding="utf-8") == "A and more"
    assert (project_dir / "blob.bin").read_bytes() == bytes([255, 0, 254])
    assert not (project_dir / "hello.py").exists()
    assert {f["path"]: f["state"] for f in merge["files"]} == dict.fromkeys(
        ("a.txt", "blob.bin", "hello.py", "made.txt"), "applied"
    )
    # what is not text has no diff; its own write is a record, merged with the branch - and so is
    # each text file the command made or deleted (K-yeni-duzen F4); what is not text (blob.bin) is
    # in the branch's commit alone, on no record (git's revert takes it out)
    assert next(f for f in merge["files"] if f["path"] == "blob.bin")["diff"] is None
    snap = client.get(f"/api/conversations/{cid}").json()
    assert sorted((f["path"], f["kind"], f["status"]) for f in snap["file_changes"]) == [
        ("a.txt", "create", "merged"),
        ("hello.py", "delete", "merged"),
        ("made.txt", "create", "merged"),
    ]


def test_in_a_copy_file_tools_read_what_is_shared_and_do_not_write_what_is_left_out(
    make_client, wait_run, project_dir
):
    (project_dir / ".venv" / "lib").mkdir(parents=True)
    (project_dir / ".venv" / "lib" / "dep.py").write_text("DEP = 1\n", encoding="utf-8")
    client, model, cid, run_id = one(
        make_client,
        project_dir,
        [
            step(write("a.txt", "A")),
            step(read(".venv/lib/dep.py")),
            step(call("search", {"pattern": "DEP", "path": ".venv/lib"}, "se")),
            step(write("build/out.txt", "x", "w2")),
            step(write(".git/hooks/pre-commit", "x", "w3")),
            step(write(".git", "gitdir: x-gitdir\n", "w4")),
            step(python("import os;print(os.environ['PYTHONPATH'])")),
            text("A done"),
        ],
    )
    snap = wait_run(client, cid, run_id)
    assert "DEP = 1" in calls(snap, "Coder", "read_file")[0][1]
    assert ".venv/lib/dep.py:1: DEP = 1" in calls(snap, "Coder", "search")[0][1]
    made, built, hooked, pointed = calls(snap, "Coder", "write_file")
    assert made[0] == "succeeded" and "It is a git worktree on a branch of its own" in made[1]
    assert built[0] == "failed" and "not part of a working copy" in built[1]
    # (in a worktree `.git` is a file: a write under it fails by the filesystem; one of `.git`
    # itself, by KOLONİ's own guard)
    assert hooked[0] == "failed" and "'.git' is a file, not a folder" in hooked[1], hooked
    assert pointed[0] == "failed" and "not part of a working copy" in pointed[1], pointed
    assert not (project_dir / ".git" / "hooks" / "pre-commit").exists()
    # its commands find the copy's own code first
    out = calls(snap, "Coder", "run_command")[0][1]
    tree = tree_of(client, snap)
    assert str(tree) in out  # (its branch's worktree)
    taken(client, cid)
    assert not tree.exists()  # and the worktree is gone with its merge


def test_a_project_whose_commands_run_in_docker_gets_copies_too(make_client, wait_run, project_dir):
    """The container is handed the copy, and where its linked folders really are."""
    (project_dir / "node_modules" / "pkg").mkdir(parents=True)
    held, executor = Gate(), ScriptedExecutor([Script(chunks=["ok\n"])])
    client, model = make_client(
        {
            "Lead": [
                step(call("spawn_agent", {"role": "Coder", "task": "do it"}, "s")),
                text("done"),
            ],
            "Coder": [step(write("a.txt", "A")), step(run("pytest -q")), held.step(text("A done"))],
        },
        executor=executor,
    )
    client.headers["Origin"] = ORIGIN
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    assert (
        client.patch(
            f"/api/projects/{pid}", json={"exec_location": "docker", "docker_image": "python:3.12"}
        ).status_code
        == 200
    )
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    assert (
        client.patch(
            f"/api/conversations/{cid}",
            json={"permission_mode": "full_auto", "spawn_approval": "never"},
        ).status_code
        == 200
    )
    run_id = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}).json()[
        "run"
    ]["id"]
    began(client, cid, "run_command")
    held.wait_partial()
    snap = client.get(f"/api/conversations/{cid}").json()
    assert agent(snap, "Coder")["copy"]["state"] == "own"  # (its branch's worktree)
    assert not (project_dir / "a.txt").exists()
    assert executor.locations == ["docker"]
    tree = tree_of(client, snap)
    assert executor.started == [("pytest -q", str(tree))]
    assert executor.copies == [(tree, {"node_modules": project_dir / "node_modules"})]
    held.release()
    wait_run(client, cid, run_id)
    assert taken(client, cid)["status"] == "applied"
    assert (project_dir / "a.txt").read_text(encoding="utf-8") == "A"
    snap = client.get(f"/api/conversations/{cid}").json()
    assert [(f["path"], f["status"]) for f in snap["file_changes"]] == [("a.txt", "merged")]


def test_an_agent_that_goes_on_after_its_changes_were_taken_gets_a_copy_again(
    make_client, wait_run, project_dir
):
    client, model, cid, run_id = setup(
        make_client,
        project_dir,
        {
            "Lead": [
                step(call("spawn_agent", {"role": "Coder", "task": "A"}, "s")),
                take(id="t1"),
                step(call("message_agent", {"to": "Coder", "message": "one more"}, "m")),
                take(id="t2"),
                text("done"),
            ],
            "Coder": [
                step(write("a.txt", "A")),
                text("A done"),
                step(read("a.txt")),
                step(write("b.txt", "B", "w2")),
                text("B done"),
            ],
        },
    )
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    # (its first branch went in by the Orchestrator's take_in: it goes on on a branch anew)
    assert merges(snap) == ["applied", "applied"]
    assert calls(snap, "Coder", "read_file")[0][0] == "succeeded"  # of the project, by then
    assert (project_dir / "b.txt").read_text(encoding="utf-8") == "B"
    assert snap["claims"] == []


def test_a_decision_on_changes_is_the_users_own_and_is_taken_once(
    make_client, wait_run, project_dir
):
    client, model, cid, run_id = one(
        make_client,
        project_dir,
        [step(write("AGENTS.md", "A")), text("A done")],
        permission_mode="auto_edit",
    )
    snap = until(client, cid, lambda s: merges(s) == ["kept"], timeout=20)  # (its branch's)
    card = snap["merges"][0]["id"]
    assert client.post("/api/merges/nope/approve").status_code == 404
    # a request that does not say it is from the app's own page is not the user's: an
    # agent's command cannot say yes to its own changes
    del client.headers["Origin"]
    assert client.post(f"/api/merges/{card}/approve").status_code == 403
    assert not (project_dir / "AGENTS.md").exists()
    client.headers["Origin"] = ORIGIN
    assert client.post(f"/api/merges/{card}/approve").status_code == 200
    wait_run(client, cid, run_id)
    assert client.post(f"/api/merges/{card}/reject").status_code == 409
    assert (project_dir / "AGENTS.md").read_text(encoding="utf-8") == "A"


# --- the review's fix round ------------------------------------------------------------------


def here(client, snap, name="Coder"):
    """Where the named agent's working copy is (K-koloni-alan: in a git-less project's .koloni/)."""
    (project,) = client.get("/api/projects").json()
    held = copies.folder(client.app.state.settings.runtime_root, project["root_path"])
    return held / agent(snap, name)["id"] / copies.TREE


OUT = (
    "import os\nos.makedirs('ext')\nopen('ext/a.bin', 'wb').write(bytes([255, 0]))\n"
    "open('ext/big.txt', 'w').write('x' * (1024 * 1024 + 1))\nos.remove('old/f.bin')\n"
)


def links_out(tmp_path, project_dir):
    """A project with a link of its own to a folder outside it (never part of a copy), and
    a folder with a file the agent's command deletes in the copy."""
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "keep.txt").write_text("keep", encoding="utf-8")
    copies._link(project_dir / "ext", outside)
    (project_dir / "old").mkdir()
    (project_dir / "old" / "f.bin").write_bytes(b"\xfe")
    return outside


def becomes_a_link(tmp_path, project_dir):
    """While the agent is at work the project's folder becomes a link to another one."""
    other = tmp_path / "other"
    other.mkdir()
    (other / "f.bin").write_bytes(b"\xfe")
    shutil.rmtree(project_dir / "old")
    copies._link(project_dir / "old", other)
    return other


def test_taking_in_never_writes_or_deletes_through_a_link_of_the_projects(
    make_client, wait_run, project_dir, tmp_path
):
    """Not text, too large for a record, or deleted: none of them leaves the project."""
    outside, held = links_out(tmp_path, project_dir), Gate()
    client, model, cid, run_id = one(
        make_client,
        project_dir,
        [step(write("make.py", OUT)), step(run("python make.py")), held.step(text("A done"))],
    )
    began(client, cid, "run_command")
    held.wait_partial()
    other = becomes_a_link(tmp_path, project_dir)
    held.release()
    snap = wait_run(client, cid, run_id, timeout=15)
    assert snap["runs"][0]["status"] == "completed"  # full auto: nobody was asked
    # (K3a: on its branch; what its command made under the project's links is not on its card,
    # and its Merge takes the rest in - nothing written or deleted through a link.)
    # OPEN QUESTION (to the product side, K3a review): what becomes of the branch's worktree kept
    # after its Merge with what the merge did not take, and no card to discard it - not pinned here.
    merge = taken(client, cid)
    assert [f["path"] for f in merge["files"]] == ["make.py"]
    assert sorted(p.name for p in outside.iterdir()) == ["keep.txt"]
    assert (other / "f.bin").read_bytes() == b"\xfe"
    assert (project_dir / "make.py").is_file()


def unreadable_once(monkeypatch):
    real, failed = copies.Copy.changes, []

    def changes(self, *given):
        if not failed:
            failed.append(True)
            raise PermissionError(13, "Access is denied")
        return real(self, *given)

    monkeypatch.setattr(copies.Copy, "changes", changes)


def test_a_project_that_cannot_be_copied_is_worked_in_as_before_and_not_copied_again(
    make_client, wait_run, project_dir, monkeypatch
):
    tried, held = [], Gate()

    def make(*given):
        tried.append(given)
        raise PermissionError(13, "Access is denied")

    monkeypatch.setattr(copies, "make", make)
    monkeypatch.setattr(copies, "make_branch", make)  # (K3a: its branch's worktree, as the app)
    client, model, cid, run_id = setup(
        make_client,
        project_dir,
        {
            "Lead": [step(call("spawn_agent", {"role": "Coder", "task": "A"}, "s")), text("done")],
            "Coder": [
                step(write("a.txt", "A")),
                step(call("spawn_agent", {"role": "Coder", "task": "B"}, "s2")),
                held.step(step(write("c.txt", "C", "w3"))),
                text("A done"),
            ],
            "Coder 2": [step(write("b.txt", "B")), text("B done")],
        },
    )
    began(client, cid, "write_file")
    held.wait_partial()
    snap = client.get(f"/api/conversations/{cid}").json()
    assert agent(snap, "Coder")["copy"] == {"state": "failed"}
    # (the one below works where its owner does - the project: no place is tried for it)
    assert agent(snap, "Coder 2")["copy"] is None
    assert calls(snap, "Coder", "write_file") == [("succeeded", "applied: a.txt (+1 -0)")]
    assert (project_dir / "a.txt").read_text(encoding="utf-8") == "A"  # in the project at once
    held.release()
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed" and snap["merges"] == []
    assert (project_dir / "c.txt").read_text(encoding="utf-8") == "C"
    assert len(tried) == 1
    assert all(f["status"] == "applied" for f in snap["file_changes"])


def test_what_stop_kept_stays_on_record_in_its_copy(make_client, wait_run, project_dir):
    """6 Nov: Stop keeps a copy with changes for the user's Take in - nothing discarded."""
    first = Gate()
    client, model, cid, run_id = one(
        make_client, project_dir, [step(write("a.txt", "A")), first.step(text("A done"))]
    )
    began(client, cid, "write_file")
    first.wait_partial()
    assert client.post(f"/api/runs/{run_id}/cancel").status_code in (200, 202)
    snap = wait_run(client, cid, run_id)
    first.release()
    assert [f["status"] for f in snap["file_changes"]] == ["in_copy"]
    assert [m["status"] for m in snap["merges"]] == ["kept"]


def test_a_copy_is_not_deleted_under_a_command_that_is_still_being_killed(
    make_client, wait_run, project_dir
):
    """A second Stop does not wait for the kill: the copy goes when the command has, and
    stays for the next start if it could not be killed."""
    for outcome in ("gone", "alive"):
        first, kills = Gate(), []
        client, model, cid, run_id = one(
            make_client,
            project_dir,
            [
                # (A command alone: a copy with no change, which Stop does not keep - 6 Nov.)
                step(run("python -V")),
                first.step(text("A done")),
            ],
        )
        began(client, cid, "run_command")
        first.wait_partial()
        snap = client.get(f"/api/conversations/{cid}").json()
        copy = tree_of(client, snap)  # (its branch's worktree)

        def ending(root, copy=copy, kills=kills):
            assert root == copy
            kills.append(asyncio.get_running_loop().create_future())
            return kills[-1:]

        client.app.state.runner.commands.ending = ending
        assert client.post(f"/api/runs/{run_id}/cancel").status_code in (200, 202)
        snap = wait_run(client, cid, run_id)
        first.release()
        assert kills and copy.is_dir() and snap["claims"] == []
        (kill,) = kills
        if outcome == "gone":
            kill.get_loop().call_soon_threadsafe(kill.set_result, None)
            deadline = time.monotonic() + 5
            while copy.exists() and time.monotonic() < deadline:
                time.sleep(0.02)
            assert not copy.exists()
        else:
            kill.get_loop().call_soon_threadsafe(kill.set_exception, TimeoutError())
            time.sleep(0.3)
            assert copy.is_dir()


def test_a_kill_under_way_is_known_by_where_its_command_ran(tmp_path):
    async def scenario():
        runner = CommandRunner(None, None, None, None)
        release = asyncio.Event()

        class Running:
            async def kill(self):
                await release.wait()

            async def close(self):
                pass

        ending = asyncio.ensure_future(runner._end(Running(), True, tmp_path))
        await asyncio.sleep(0)
        ending.cancel()  # a second Stop: it does not wait
        assert await ending is True
        (kill,) = runner.ending(tmp_path)
        assert runner.ending(tmp_path / "other") == []
        release.set()
        await kill
        await asyncio.sleep(0)
        assert runner.ending(tmp_path) == []

    asyncio.run(scenario())


def short_name(path):
    """A folder's 8.3 name, or None where the disk keeps none."""
    import ctypes

    held = ctypes.create_unicode_buffer(600)
    if not ctypes.windll.kernel32.GetShortPathNameW(str(path), held, 600):
        return None
    return held.value.rsplit("\\", 1)[-1] if held.value != str(path) else None


@pytest.mark.skipif(os.name != "nt", reason="only Windows has 8.3 names")
def test_a_linked_folder_is_not_written_into_by_its_short_name(make_client, wait_run, project_dir):
    (project_dir / "node_modules" / "pkg").mkdir(parents=True)
    short = short_name(project_dir / "node_modules")
    if short is None or short.casefold() == "node_modules":
        pytest.skip("this disk keeps no 8.3 names")
    client, model, cid, run_id = one(
        make_client,
        project_dir,
        [step(write("a.txt", "A")), step(write(f"{short}/pkg/mine.js", "y", "w2")), text("A done")],
    )
    snap = wait_run(client, cid, run_id)
    made, refused = calls(snap, "Coder", "write_file")
    assert made[0] == "succeeded"
    assert refused[0] == "failed" and "shares with the project" in refused[1]
    assert not (project_dir / "node_modules" / "pkg" / "mine.js").exists()


def test_an_agent_is_told_once_and_in_full_that_it_works_in_a_copy(
    make_client, wait_run, project_dir
):
    client, model, cid, run_id = setup(
        make_client,
        project_dir,
        {
            "Lead": [step(call("spawn_agent", {"role": "Coder", "task": "A"}, "s")), text("done")],
            "Coder": [
                step(write("a.txt", "A")),
                step(write("b.txt", "B", "w2")),
                step(call("spawn_agent", {"role": "Coder", "task": "B"}, "s2")),
                text("A done"),
            ],
            "Coder 2": [step(write("c.txt", "C")), text("B done")],
        },
    )
    snap = wait_run(client, cid, run_id)
    first, second = calls(snap, "Coder", "write_file")
    # (K3a: its place is its branch's worktree - told so once, in full - and its helper below it
    # that it works in that worktree; the project's own path in it compared as a path)
    branch = agent(snap, "Coder")["copy"]["on_branch"]
    assert first[0] == "succeeded"
    told_in_full(
        first[1],
        "applied: a.txt (+1 -0)\n\nFrom here on you work in your own branch's worktree: ",
        branch,
        project_dir,
    )
    assert second == ("succeeded", "applied: b.txt (+1 -0)")
    ((_, below),) = calls(snap, "Coder 2", "write_file")
    told_in_full(
        below,
        "applied: c.txt (+1 -0)\n\nFrom here on you work in Coder's branch's worktree: ",
        branch,
        project_dir,
    )


def told_in_full(said, opening, branch, project_dir):
    """`said` is the worktree's told text whole: `opening`, `WORKTREE_TOLD` of `branch`, the
    project's own path, `IGNORED_TOLD` - nothing more, nothing less."""
    head = opening + WORKTREE_TOLD.format(branch=branch)
    assert said.startswith(head) and said.endswith(IGNORED_TOLD), said
    assert same(said[len(head) : -len(IGNORED_TOLD)], project_dir), said


# What an agent on a branch is told with its first change (`app.agent`'s told texts), after where.
WORKTREE_TOLD = (
    "your file tools and commands run there, agents outside it do not see what you change, and "
    "the changes are committed on {branch} and wait on a card until they are taken in. It is a "
    "git worktree on a branch of its own, {branch}: git status, diff, log, show, add and commit "
    "work there with a few plain options, and your commits go onto {branch}. Any other option, "
    "and what reaches the user's own repository - switching branches, stashing, reset, merge, "
    "push, config - is asked about every time. It is your working folder, in the project's place: "
    "your report names files by their paths relative to it. Other agents may work at the same "
    "time, each in a folder of its own. Change only the files your task needs. Write, move or "
    "delete nothing outside your folder: another agent's folder, the project folder, another "
    "agent's worktree or branch is not yours - say in your report what should go. Stop only "
    "processes you started; never kill programs by name (taskkill /IM, pkill, Stop-Process "
    "-Name): KOLONİ, the user's programs and other agents' runs share this machine. A server or "
    "test you start listens on a free port, never a fixed one. node_modules, .venv and venv are "
    "the project's own, shared with it and with every other agent: your file tools read there and "
    "do not write there; do not install into them, rebuild them or write in them - say in your "
    "report what to install. A command that deletes or writes there reaches the project's: such "
    "a command is asked about every time. Some files git ignores are not in your folder (deeper "
    "in its folders). Read them in the project by their full paths, under "
)
IGNORED_TOLD = (
    ", with read_file, list_dir or search. A test or a command run here does not find them, and a "
    "new file git ignores is not taken into the project: say in your report what would have to be "
    "run in the project itself."
)


# --- the second review's fix round -----------------------------------------------------------


def unreadable(monkeypatch):
    def changes(self, *given):
        raise PermissionError(13, "Access is denied")

    monkeypatch.setattr(copies.Copy, "changes", changes)


def kept_branch(client, cid, run_id, wait_run):
    """The turn over, the Coder's one card kept, and that the Coder worked on its branch."""
    snap = wait_run(client, cid, run_id, timeout=60)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert agent(snap, "Coder")["status"] == "completed"
    assert agent(snap, "Coder")["copy"]["state"] == "own", agent(snap, "Coder")["copy"]
    assert merges(snap) == ["kept"]
    return snap


def test_a_branch_that_cannot_be_read_is_kept_and_put_before_the_user(
    make_client, wait_run, project_dir, monkeypatch
):
    """K-yeni-duzen 9: one PermissionError listing the Coder's worktree failed the Coder and the
    turn. Its work is kept on its card, nothing taken in; the Lead is told it could not be read;
    the user's Merge then takes it in."""
    unreadable_once(monkeypatch)
    client, model, cid, run_id = one(
        make_client, project_dir, [step(write("a.txt", "A")), text("A done")]
    )
    snap = kept_branch(client, cid, run_id, wait_run)
    (card,) = snap["merges"]
    assert files(card) == {"a.txt": "ready"}
    assert not (project_dir / "a.txt").exists()
    assert (Path(card["kept_in"]) / "a.txt").read_text(encoding="utf-8") == "A"
    assert [f["status"] for f in snap["file_changes"]] == ["in_copy"]
    told = calls(snap, "Lead", "spawn_agent")[0][1]
    assert "could not be read: [Errno 13] Access is denied" in told, told
    assert client.post(f"/api/merges/{card['id']}/approve").status_code == 200
    snap = client.get(f"/api/conversations/{cid}").json()
    assert merges(snap) == ["applied"]
    assert (project_dir / "a.txt").read_text(encoding="utf-8") == "A"


def test_a_branch_whose_listing_failed_still_shows_a_conflict_as_one(
    make_client, wait_run, project_dir, monkeypatch
):
    """Only the listing failed: each file on record is still compared with the project, and a
    file the user changed meanwhile is shown as the clash it is."""
    unreadable_once(monkeypatch)
    held = Gate()
    client, model, cid, run_id = one(
        make_client,
        project_dir,
        [step(edit("hello.py", "hi", "from the copy")), held.step(text("A done"))],
    )
    # (its worktree made, git's seconds, before the 5 s gate)
    until(client, cid, lambda s: any(a["copy"] for a in s["agents"] if a["depth"]), timeout=LONG)
    held.wait_partial()
    (project_dir / "hello.py").write_text("THE USER'S OWN\n", encoding="utf-8")
    held.release()
    snap = kept_branch(client, cid, run_id, wait_run)
    (shown,) = snap["merges"][0]["files"]
    assert shown["state"] == "conflict", shown
    assert "-THE USER'S OWN" in (shown.get("clash") or shown["diff"])
    assert client.post(f"/api/merges/{snap['merges'][0]['id']}/reject").status_code == 200
    assert (project_dir / "hello.py").read_text(encoding="utf-8") == "THE USER'S OWN\n"


def test_a_branch_that_can_never_be_read_stays_kept_only_to_discard(
    make_client, wait_run, project_dir, monkeypatch
):
    """Its worktree still cannot be looked at: its files are on the card as refused, its Merge
    takes nothing (409) - a command may have made files in it that no card listed - and the
    user's Discard is what remains."""
    unreadable(monkeypatch)
    client, model, cid, run_id = one(
        make_client,
        project_dir,
        [
            step(write("a.txt", "A")),
            step(python("open('made.txt','w').write('m')")),
            text("A done"),
        ],
    )
    snap = kept_branch(client, cid, run_id, wait_run)
    (card,) = snap["merges"]
    assert files(card) == {"a.txt": "refused"}
    assert "could not be read: [Errno 13] Access is denied" in card["files"][0]["note"]
    copy = Path(card["kept_in"])
    assert (copy / "made.txt").read_text(encoding="utf-8") == "m"
    assert client.post(f"/api/merges/{card['id']}/approve").status_code == 409
    assert not (project_dir / "a.txt").exists()
    assert client.post(f"/api/merges/{card['id']}/reject").status_code == 200
    assert merges(client.get(f"/api/conversations/{cid}").json()) == ["rejected"]
    assert snap["claims"] == []


# --- the first command (slice 19c) -----------------------------------------------------------


def commands(snap):
    return [(c["command"], c["status"]) for c in snap["commands"]]


def test_in_a_copy_with_links_a_command_that_deletes_is_asked_at_full_auto_too(
    make_client, wait_run, project_dir
):
    """K-70-junction: the copy's node_modules is the project's own, linked in - before the
    copy is made by the command (its first) and after."""
    (project_dir / "node_modules" / "pkg").mkdir(parents=True)
    (project_dir / "node_modules" / "pkg" / "index.js").write_text("dep", encoding="utf-8")
    client, model, cid, run_id = one(
        make_client,
        project_dir,
        [
            step(run("rm -rf node_modules", "c1")),
            step(write("a.txt", "A")),
            step(run("Remove-Item -Recurse node_modules", "c2")),
            text("A done"),
        ],
    )
    for number in (1, 2):
        snap = until(
            client,
            cid,
            lambda s, n=number: (
                [st for _c, st in commands(s)][-1:] == ["proposed"] and len(commands(s)) == n
            ),
        )
        assert "Deletes" in snap["commands"][-1]["danger"]
        assert client.post(f"/api/commands/{snap['commands'][-1]['id']}/reject").status_code == 200
    snap = wait_run(client, cid, run_id)
    assert [st for _c, st in commands(snap)] == ["rejected", "rejected"]
    assert (project_dir / "node_modules" / "pkg" / "index.js").read_text(encoding="utf-8") == "dep"


def test_in_a_copy_the_agent_is_told_its_copys_folder_and_a_command_naming_the_project_is_asked(
    make_client, wait_run, project_dir
):
    """K-kopya-istem: from a copy, the project's own path leads into the project itself."""
    straight = f"python -c \"open(r'{project_dir}/x.txt','w')\""
    client, model, cid, run_id = one(
        make_client,
        project_dir,
        [step(write("a.txt", "A")), step(run(straight, "c1")), text("A done")],
    )
    snap = until(client, cid, lambda s: commands(s) == [(straight, "proposed")], timeout=20)
    assert client.post(f"/api/commands/{snap['commands'][0]['id']}/reject").status_code == 200
    snap = wait_run(client, cid, run_id)
    assert not (project_dir / "x.txt").exists()
    told = "working inside one project folder: {}\n"
    # (K3a: its branch's worktree is made before it starts: told so from its first request)
    requests = [request[0]["content"] for request in model.calls_of["Coder"]]
    assert requests and all(told.format(tree_of(client, snap)) in one for one in requests)


@pytest.mark.parametrize("first", [True, False], ids=["before its copy", "in its copy"])
def test_from_a_copy_a_command_run_in_the_project_by_a_listed_parent_is_refused(
    make_client, wait_run, tmp_path, monkeypatch, first
):
    """Review of batch-11: the folder holding the project is one to write in (slice 75), and
    a copy's command with the project as its cwd ran there at Full auto, past Take in."""
    project_dir = tmp_path / "desk" / "proj"  # (the test's home is in tmp_path: not listed)
    project_dir.mkdir(parents=True)
    (project_dir / "hello.py").write_text("print('hi')\n", encoding="utf-8")
    git_project(project_dir, monkeypatch)  # (K3a: the Coder on its branch, in a worktree)
    into = step(
        call(
            "run_command",
            {"command": "python -c \"open('x.txt','w').write('x')\"", "cwd": str(project_dir)},
            "c2",
        )
    )
    coder = [into, text("A done")] if first else [step(write("a.txt", "A")), into, text("A done")]
    client, model = make_client(
        {
            "Lead": [
                step(call("spawn_agent", {"role": "Coder", "task": "do it"}, "s")),
                text("done"),
            ],
            "Coder": coder,
        }
    )
    client.headers["Origin"] = ORIGIN
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    patched = client.patch(
        f"/api/conversations/{cid}",
        json={
            "permission_mode": "full_auto",
            "spawn_approval": "never",
            "also_in": [str(project_dir.parent)],
        },
    )
    assert patched.status_code == 200, patched.text
    run_id = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}).json()[
        "run"
    ]["id"]
    snap = wait_run(client, cid, run_id)
    ((status, said),) = calls(snap, "Coder", "run_command")
    assert status == "failed" and "is a file of the project itself" in said
    assert snap["commands"] == [] and not (project_dir / "x.txt").exists()


def test_in_a_copy_without_links_a_delete_and_kolonis_own_runtime_in_the_project_run_unasked(
    make_client, wait_run, project_dir, settings_env
):
    """No dependency folder to go through, before the copy is made or after; and KOLONİ on
    its own repository: its runtime (the copy, a skill's script) is not the project's."""
    runtime = project_dir / "runtime"
    settings_env["KOLONI_RUNTIME_ROOT"] = str(runtime)
    (project_dir / "build").mkdir()
    client, model, cid, run_id = one(
        make_client,
        project_dir,
        [
            step(run("rmdir build", "c1")),
            step(run(f'python -c "print(1)" {runtime}', "c2")),
            text("A done"),
        ],
    )
    # (K-fullauto-sorma: the delete is a card at Full auto for deleting, not for the copy -
    # its card says what `danger` says, nothing of a dependency folder or the project)
    snap = until(client, cid, lambda s: commands(s) == [("rmdir build", "proposed")])
    (asked,) = [t for t in snap["tool_calls"] if t["name"] == "run_command"]
    assert asked["why_asked"] == "Deletes files or disks."
    client.post(f"/api/commands/{snap['commands'][0]['id']}/approve", json={})
    snap = wait_run(client, cid, run_id)
    assert [st for _c, st in commands(snap)] == ["exited", "exited"]


def test_a_command_in_a_project_too_big_to_copy_runs_in_the_project(
    make_client, wait_run, project_dir, monkeypatch
):
    monkeypatch.setattr(copies, "MAX_FILES", 0)
    client, model, cid, run_id = one(
        make_client, project_dir, [step(python("open('made.txt','w').write('m')")), text("A done")]
    )
    snap = wait_run(client, cid, run_id)
    assert agent(snap, "Coder")["copy"] == {"state": "too_big"} and snap["merges"] == []
    assert (project_dir / "made.txt").read_text(encoding="utf-8") == "m"


# --- a restart ---------------------------------------------------------------------------------


def on_record(s, project):
    s.add(Project(id="p", name="p", root_path=str(project)))
    s.flush()
    s.add(Conversation(id="c", project_id="p"))
    s.flush()
    s.add(Run(id="r", conversation_id="c", status="waiting_approval"))
    s.flush()
    s.add(Message(id="m", conversation_id="c", run_id="r", role="assistant", content=""))
    s.flush()


def an_agent(s, id, status="completed", copy="own", parent=None):
    s.add(
        Agent(
            id=id,
            run_id="r",
            role_name="Coder",
            name=id,
            tools=[],
            depth=2 if parent else 1,
            parent_agent_id=parent,
            status=status,
            copy={"state": copy},
        )
    )
    s.add(
        ToolCall(
            id=f"t-{id}",
            run_id="r",
            agent_id=id,
            message_id="m",
            seq=1,
            provider_call_id="x",
            name="write_file",
            arguments="{}",
            status="succeeded",
        )
    )
    s.flush()


def a_change(s, id, by, path, kind="create"):
    s.add(
        FileChange(
            id=id,
            run_id="r",
            agent_id=by,
            tool_call_id=f"t-{by}",
            path=path,
            kind=kind,
            after_content="A",
            after_sha="x",
            status="in_copy",
        )
    )
    s.flush()


def test_closing_the_app_keeps_the_copies_whose_changes_wait_or_are_being_made(
    settings_env, project_dir
):
    """An ordinary stop of the app is a restart too: it does not discard like Stop."""
    held = Gate()
    app = create_app(
        load_settings(settings_env),
        model=ScriptedModel(
            {
                "Lead": [two(), text("done")],
                "Coder": [step(write("AGENTS.md", "A")), text("A done")],
                "Coder 2": [step(write("CLAUDE.md", "B")), held.step(text("B done"))],
            }
        ),
    )
    with TestClient(app, base_url="http://127.0.0.1:8790") as client:
        client.headers["Origin"] = ORIGIN
        pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
        cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
        assert (
            client.patch(
                f"/api/conversations/{cid}",
                json={
                    "permission_mode": "auto_edit",
                    "spawn_approval": "never",
                    "spawn_max_parallel": 2,
                },
            ).status_code
            == 200
        )
        client.post(f"/api/conversations/{cid}/messages", json={"content": "go"})
        snap = until(client, cid, lambda s: merges(s) == ["kept"], timeout=20)  # (a branch's)
        held.wait_partial()
        asked, at_work = tree_of(client, snap), tree_of(client, snap, "Coder 2")
    held.release()
    for _start in range(2):
        with TestClient(
            create_app(load_settings(settings_env)), base_url="http://127.0.0.1:8790"
        ) as client:
            snap = client.get(f"/api/conversations/{cid}").json()
        assert (asked / "AGENTS.md").read_text(encoding="utf-8") == "A"
        assert (at_work / "CLAUDE.md").read_text(encoding="utf-8") == "B"
        assert sorted(merges(snap)) == ["kept", "kept"]
        # each is where it was, and is shown to be taken or discarded
        assert {m["kept_in"]: [f["path"] for f in m["files"]] for m in snap["merges"]} == {
            str(asked): ["AGENTS.md"],
            str(at_work): ["CLAUDE.md"],
        }
        assert {f["status"] for f in snap["file_changes"]} == {"in_copy"}
        assert not (project_dir / "AGENTS.md").exists()


def at_work(settings_env, project_dir, coder):
    """A turn whose Coder is still at work when the app is closed; the conversation's id."""
    held = Gate()
    app_ = create_app(
        load_settings(settings_env),
        model=ScriptedModel(
            {
                "Lead": [
                    step(call("spawn_agent", {"role": "Coder", "task": "do it"}, "s")),
                    text("done"),
                ],
                "Coder": [*coder, held.step(text("A done"))],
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
                json={"permission_mode": "full_auto", "spawn_approval": "never"},
            ).status_code
            == 200
        )
        client.post(f"/api/conversations/{cid}/messages", json={"content": "go"})
        held.wait_partial()
    held.release()
    return cid


def card_of(client, cid):
    (card,) = client.get(f"/api/conversations/{cid}").json()["merges"]
    return card


def kept_folders(settings_env):
    held = copies.folders(load_settings(settings_env).runtime_root)
    return [entry for one in held if one.is_dir() for entry in one.iterdir()]


def test_after_a_restart_what_only_a_command_made_is_kept_and_can_be_taken(
    settings_env, project_dir
):
    """No change is on record of it: the copy itself says what it holds."""
    cid = at_work(settings_env, project_dir, [step(run(MAKES))])
    with again(settings_env) as client:
        card = card_of(client, cid)
        assert card["status"] == "kept" and files(card) == {"made.txt": "ready"}
        (tree,) = worktrees(project_dir)  # (its branch's, kept over the restart)
        assert card["kept_in"] == str(tree / copies.TREE)
        assert "+by a command" in card["files"][0]["diff"]
        assert client.post(f"/api/merges/{card['id']}/approve").status_code == 200
        snap = client.get(f"/api/conversations/{cid}").json()
        assert snap["merges"][0]["status"] == "applied" and snap["merges"][0]["kept_in"] is None
        assert (project_dir / "made.txt").read_text(encoding="utf-8") == "by a command"
        # (a command's: on record once its branch's commit is merged - K-yeni-duzen F4)
        assert [(f["path"], f["kind"], f["status"]) for f in snap["file_changes"]] == [
            ("made.txt", "create", "merged")
        ]
        assert worktrees(project_dir) == []


def test_a_restart_keeps_a_copy_whose_changes_never_reached_the_project(tmp_path, settings):
    upgrade_db(settings.db_path)
    factory = make_session_factory(make_engine(settings.db_path))
    project = tmp_path / "proj"
    (project / "node_modules").mkdir(parents=True)
    (project / "node_modules" / "dep.js").write_text("dep", encoding="utf-8")
    (project / "hello.py").write_text("x", encoding="utf-8")
    asked, at_work, done = (
        copies.make(project, settings.runtime_root, name) for name in ("asked", "atwork", "done")
    )
    (asked.root / "a.txt").write_text("A", encoding="utf-8")
    (at_work.root / "b.txt").write_text("B", encoding="utf-8")
    with factory() as s:
        on_record(s, project)
        # its card was waiting for the user
        an_agent(s, "asked")
        a_change(s, "f1", "asked", "a.txt")
        s.add(
            Merge(
                id="g",
                run_id="r",
                agent_id="asked",
                status="pending",
                files=[
                    {"path": "a.txt", "kind": "new", "state": "ready"},
                    {"path": "in.txt", "kind": "new", "state": "applied"},
                ],
            )
        )
        # it was at work, an agent below it in its copy
        an_agent(s, "atwork", status="running")
        an_agent(s, "below", status="running", copy="parent", parent="atwork")
        a_change(s, "f2", "below", "b.txt")
        a_change(s, "f3", "below", "b.txt", kind="modify")
        a_change(s, "f4", "atwork", "hello.py", kind="delete")
        # everything of it had reached the project
        an_agent(s, "done")
        # and one whose folder is not there any more
        an_agent(s, "lost")
        a_change(s, "f5", "lost", "c.txt")
        s.add(Merge(id="h", run_id="r", agent_id="lost", status="pending", files=[]))
        s.commit()
    for _start in range(2):  # and the start after that one keeps them too
        create_app(settings)
        assert not done.root.exists()
        # the user's work is where it was - without the links into the project
        assert (asked.root / "a.txt").read_text(encoding="utf-8") == "A"
        assert (at_work.root / "b.txt").read_text(encoding="utf-8") == "B"
        assert not (asked.root / "node_modules").exists()
        assert (project / "node_modules" / "dep.js").read_text(encoding="utf-8") == "dep"
        with factory() as s:
            assert s.get_one(Run, "r").status == "interrupted"
            merge = s.get_one(Merge, "g")
            assert merge.status == "interrupted"
            # what the copy itself holds that the project lacks, as a card shows it
            assert [(f["path"], f["state"]) for f in merge.files] == [
                ("a.txt", "ready"),
                ("in.txt", "applied"),
            ]
            assert merge.kept_in == str(asked.root)
            (made,) = s.scalars(select(Merge).where(Merge.agent_id == "atwork")).all()
            assert made.status == "interrupted" and made.kept_in == str(at_work.root)
            # (the deletion on record was never made in the copy: it is not shown)
            assert [(f["path"], f["kind"], f["state"]) for f in made.files] == [
                ("b.txt", "new", "ready")
            ]
            # nobody rejected them, and they are where they were
            assert {c.id: c.status for c in s.scalars(select(FileChange))} == {
                "f1": "in_copy",
                "f2": "in_copy",
                "f3": "in_copy",
                "f4": "in_copy",
                "f5": "discarded",
            }
            assert s.get_one(Merge, "h").status == "discarded"
            assert s.scalar(select(func.count()).select_from(Merge)) == 3


def test_a_script_made_runnable_in_the_copy_is_runnable_in_the_project(
    make_client, wait_run, project_dir
):
    """K3a: made on the Coder's branch, taken in by the user's Merge - git keeps its mode (100755)
    through the squash. The modes are POSIX's alone: Windows runs the rest."""
    code = "import os;open('run.sh','w').write('echo hi');os.chmod('run.sh',0o755)"
    client, model, cid, run_id = one(
        make_client,
        project_dir,
        [
            step(write("a.md", "A")),
            step(python(code)),
            text("A done"),
        ],
    )
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed"
    assert agent(snap, "Coder")["copy"]["state"] == "own", agent(snap, "Coder")["copy"]
    merge = taken(client, cid)
    assert merge["status"] == "applied"
    assert {f["path"]: f["state"] for f in merge["files"]} == {
        "a.md": "applied",
        "run.sh": "applied",
    }
    assert (project_dir / "run.sh").read_text(encoding="utf-8") == "echo hi"
    if os.name != "nt":  # (POSIX file modes)
        assert (project_dir / "run.sh").stat().st_mode & 0o111 == 0o111
        assert (project_dir / "a.md").stat().st_mode & 0o111 == 0


def test_own_tests_of_a_copy_that_cannot_be_read_are_not_run_and_say_why():
    # (CI of 0.1.7: Take in's check of a sub-agent's own tests listed the copy outside the guarded
    # look - an unreadable copy failed the turn instead of being kept for the user)
    import asyncio
    from types import SimpleNamespace

    from app.agent import OWN_UNREAD

    def own_runs(*_args):
        raise PermissionError(13, "Access is denied")

    runner = SimpleNamespace(_own_runs=own_runs)
    copy = SimpleNamespace(base={}, names={})
    owns, check = asyncio.run(AgentRunner._own_check(runner, None, copy))
    said = OWN_UNREAD.format(why="Access is denied")
    assert (owns, check["state"], check["command"], check["note"]) == ([], "not_run", "", said)


def test_the_copys_own_code_comes_first_on_the_python_path(tmp_path):
    (tmp_path / "src").mkdir()
    assert copy_python_path(tmp_path, "was").split(os.pathsep) == [
        str(tmp_path),
        str(tmp_path / "src"),
        "was",
    ]
    assert copy_python_path(tmp_path / "src", None) == str(tmp_path / "src")


# --- an older KOLONİ's kept card: a fault while it is taken in ---------------------------------
# (K3a: no plain copy is made for an agent now; its file-by-file take-in stays for an old card's
# Take in all - `_apply`, `_apply_file` -, written here as 0.1.13 left it.)


def old_kept(settings, project_dir, tree):
    """An older KOLONİ's kept copy of `tree` (every file of it on its agent's record) beside the
    project's hello.py: its folder."""
    from tests.test_old_kept_cards import old_card

    hi = {"hello.py": "print('hi')\n"}
    return old_card(settings, project_dir, "runtime", {**hi, **tree}, base=hi, recorded=tuple(tree))


def test_a_fault_at_one_file_loses_neither_it_nor_the_copy(settings, project_dir, monkeypatch):
    from tests.test_old_kept_cards import card_of as old_card_of
    from tests.test_old_kept_cards import upgraded

    real, failed = AgentRunner._apply_file, []

    def apply_file(self, ctx, copy, ws, path, *how):
        if path == "b.txt" and not failed:
            failed.append(True)
            raise RuntimeError("the disk is full")
        return real(self, ctx, copy, ws, path, *how)

    monkeypatch.setattr(AgentRunner, "_apply_file", apply_file)
    folder = old_kept(settings, project_dir, {"a.txt": "A", "b.txt": "B"})
    with upgraded(settings, monkeypatch) as client:
        card = old_card_of(client)
        said = client.post(f"/api/merges/{card['id']}/approve")
        assert said.status_code == 200, said.text
        card = old_card_of(client)
        assert files(card) == {"a.txt": "applied", "b.txt": "ready"}, card
        (b,) = [one for one in card["files"] if one["path"] == "b.txt"]
        assert "the disk is full" in b["note"]
        assert (project_dir / "a.txt").read_text(encoding="utf-8") == "A"
        assert not (project_dir / "b.txt").exists()
        assert (folder / copies.TREE / "b.txt").read_text(encoding="utf-8") == "B"
        assert client.post(f"/api/merges/{card['id']}/approve").status_code == 200
        card = old_card_of(client)
        assert files(card) == {"a.txt": "applied", "b.txt": "applied"}
        assert (project_dir / "b.txt").read_text(encoding="utf-8") == "B"
