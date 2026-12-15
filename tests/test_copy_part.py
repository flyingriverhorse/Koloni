"""An agent that works in one part of a project (spawn_agent's `folder`, or a chat set to a part).

K2 (15 Dec 2026): in a git project it works on a branch of the WHOLE project, as any agent the
Orchestrator opens does - its commands run in its part's folder of that worktree, it is told its
part's AGENTS.md and test command as before, and what it changes anywhere in the project is on its
branch's one card. Where git holds no branch it works in the project itself. No part copy is made
any more.

What stays from K-buyuk-proje's third slice: the copy of ONE part an older KOLONİ made (its part,
the root's own files, the links) - still read for an old card after the upgrade (`copies.load` /
`kept` with the records' part; `tests/test_old_kept_cards.py` takes and discards one). The first
tests here pin that layout with `copies.make(part=...)`, which nothing but them makes now."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from sqlalchemy import select

from app.agent.take_in_mixin import NO_PLACE_TOLD
from app.agent.take_in_texts import MERGED
from app.db.models import Agent
from app.workspace import copies
from tests.conftest import Gate
from tests.fakes import Script, ScriptedExecutor
from tests.test_chat_flow import text
from tests.test_claim_scenarios import ORIGIN, calls, write
from tests.test_parallel import until
from tests.test_project_map import _link, _put
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import needs_git, repository
from tests.test_take_in_tool import result_of, take

SECRET = "TOKEN=sk-web-secret-123"
LONG = 20.0


def mono(root: Path) -> Path:
    """Three parts (core, web, docs), root config and the repository's .venv at the root."""
    return _put(
        root,
        {
            "pyproject.toml": "[tool.pytest.ini_options]\n",
            "conftest.py": "",
            ".gitignore": "*.log\n",
            "core/pyproject.toml": "",
            "core/pkg/a.py": "A = 1\n",
            "core/tests/test_a.py": "",
            "web/package.json": json.dumps({"scripts": {"test": "vitest run"}}),
            "web/notes.txt": "web notes",
            "web/.env": SECRET,
            "docs/guide.md": "guide",
            ".venv/Scripts/python.exe": "",
        },
    )


@pytest.fixture
def project(tmp_path: Path) -> Path:
    return mono(tmp_path / "repo").resolve()


@pytest.fixture
def runtime(tmp_path: Path) -> Path:
    return tmp_path / "runtime"


def held(copy: copies.Copy) -> list[str]:
    return sorted(
        p.relative_to(copy.root).as_posix()
        for p in copy.root.rglob("*")
        if p.is_file() and ".venv" not in p.parts
    )


# --- an older KOLONİ's copy of one part, as an old card reads it -----------------------------


def test_a_part_copy_holds_only_its_part_the_root_files_and_the_links(project, runtime):
    copy = copies.make(project, runtime, "a1", part="core/")
    assert held(copy) == [
        ".gitignore",
        "conftest.py",
        "core/pkg/a.py",
        "core/pyproject.toml",
        "core/tests/test_a.py",
        "pyproject.toml",
    ]
    assert (
        list(copy.links) == [".venv"] and (copy.root / ".venv" / "Scripts" / "python.exe").exists()
    )
    assert copy.part == "core/" and copy.left == ("docs/", "web/") and not copy.git
    # An agent without a part: the whole project, as before.
    whole = copies.make(project, runtime, "a2")
    assert "web/notes.txt" in held(whole) and whole.part is None and whole.left == ()


def test_take_in_offers_only_what_the_copy_holds_never_a_part_left_out_as_deleted(project, runtime):
    copy = copies.make(project, runtime, "a1", part="core/")
    (copy.root / "core" / "pkg" / "a.py").write_text("A = 2\n", encoding="utf-8")
    (copy.root / "pyproject.toml").write_text("[tool.ruff]\n", encoding="utf-8")
    # A command's doing outside the part: shown, never taken (`NOT_IN_PART`).
    _put(copy.root, {"web/made.py": "x", "docs/guide.md": "theirs"})
    assert copy.changes() == [
        ("core/pkg/a.py", "changed", "ready"),
        ("docs/guide.md", "changed", "left_out"),
        ("pyproject.toml", "changed", "ready"),
        ("web/made.py", "new", "left_out"),
    ]
    # So is a file at the root named like another part's folder.
    shutil.rmtree(copy.root / "web")
    (copy.root / "web").write_text("a file", encoding="utf-8")
    assert not copy.holds("web") and ("web", "new", "left_out") in copy.changes()


def test_a_root_file_the_project_turned_into_a_folder_is_no_change_of_the_copy(project, runtime):
    copy = copies.make(project, runtime, "a1", part="core/")
    (project / "conftest.py").unlink()
    _put(project, {"conftest.py/x.py": ""})  # (the user's, since: not the part copy's)
    assert copy.changes() == []


def test_behind_and_refresh_ignore_the_other_parts(project, runtime):
    copy = copies.make(project, runtime, "a1", part="core/")
    _put(
        project,
        {
            "core/pkg/a.py": "A = 3\n",
            "web/notes.txt": "new",
            "web/new.txt": "n",
            "docs/more.md": "m",
            "README.md": "root",
        },
    )
    assert sorted(copy.behind()) == ["README.md", "core/pkg/a.py"]
    assert not copy.refresh("web/notes.txt") and not copy.refresh("web/new.txt")
    assert not (copy.root / "web").exists()
    assert copy.refresh("core/pkg/a.py") and copy.refresh("README.md")
    assert copy.changes() == []


def test_the_other_parts_are_read_in_the_project_never_what_the_copy_holds(
    project, runtime, tmp_path
):
    copy = copies.make(project, runtime, "a1", part="core/")
    elsewhere = _put(tmp_path / "elsewhere", {"x.txt": "x"})
    _link(elsewhere, project / "web" / "out")
    _link(project / "core", project / "web" / "core")
    try:
        assert copy.left_out(project / "web" / "notes.txt") and copy.left_out(project / "web")
        assert copy.left_out(project / "docs" / "guide.md")
        assert copy.left_out(project / "web" / ".env")  # (by name refused: `Workspace.resolve`)
        assert not copy.left_out(project / "core" / "pkg" / "a.py")
        assert not copy.left_out(project / "web" / "core" / "pkg" / "a.py")  # (the copy's)
        assert not copy.left_out(project / "web" / "out" / "x.txt")  # (out of the project)
        assert not copy.left_out(project / "pyproject.toml") and not copy.left_out(project)
        assert not copy.left_out(project / ".venv" / "Scripts" / "python.exe")
    finally:
        copies._unlink(project / "web" / "out")
        copies._unlink(project / "web" / "core")


@pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")
def test_a_part_over_the_caps_is_copied_as_git_tracks_it(project, runtime, monkeypatch):
    _put(project, {".gitignore": "core/data/\n", "core/data/big.csv": "a,b\n"})
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)
    subprocess.run(["git", "add", "-A"], cwd=project, check=True)
    monkeypatch.setattr(copies, "MAX_FILES", 6)
    copy = copies.make(project, runtime, "a1", part="core/")
    assert held(copy) == [
        ".gitignore",
        "conftest.py",
        "core/pkg/a.py",
        "core/pyproject.toml",
        "core/tests/test_a.py",
        "pyproject.toml",
    ]
    assert copy.git and copy.part == "core/" and copy.left == ("core/", "docs/", "web/")
    assert copy.left_out(project / "core" / "data" / "big.csv")
    assert copy.left_out(project / "web" / "notes.txt")


def forge(copy: copies.Copy, **said) -> None:
    note = copy.root.parent / copies.BASE_FILE
    found = json.loads(note.read_text(encoding="utf-8"))
    note.write_text(json.dumps({**found, **said}), encoding="utf-8")


def test_a_restart_keeps_the_part_and_a_forged_note_changes_nothing(project, runtime):
    copy = copies.make(project, runtime, "a1", part="core/")
    again = copies.load(project, runtime, "a1", part="core/")
    assert again.part == "core/" and again.base == copy.base and again.changes() == []
    # The agent rewrote the note: a part of its own, and another part's files as if held.
    real = copies.digest(project / "web" / "notes.txt")
    files = {**{copy.names[k]: v for k, v in copy.base.items()}, "web/notes.txt": real}
    for part in (None, "web/", "core/pkg/", "../web/", 7):
        forge(copy, part=part, files=files)
        kept = copies.kept(project, runtime, "a1", copy.root, [], part="core/")
        assert kept.part == "core/" and "web/notes.txt" not in kept.names, part
        assert kept.changes() == [], part  # (never "web/notes.txt", "deleted", "ready")
    # The records are the only word on the part: a whole copy is never narrowed by the note.
    forge(copy, part="core/")
    assert copies.load(project, runtime, "a1").part is None
    # One with nothing to say what it was made from is held to its part all the same.
    (copy.root.parent / copies.BASE_FILE).unlink()
    kept = copies.kept(project, runtime, "a1", copy.root, ["web/notes.txt"], part="core/")
    assert kept.two_way and kept.part == "core/" and kept.changes() == []


def test_a_submodule_part_in_gits_list_is_held(project):
    listed = ["core", "web", "pyproject.toml", "web/x.py", "core/x.py"]
    assert copies._held(project, "core/", listed) == ["core", "pyproject.toml", "core/x.py"]


# --- K2: in a turn, an agent of one part works on a branch of the whole project ---------------

CORE_TEST = "python -m pytest -q"
PART_SECRET = "sk-part-k2-made-up-4471"
# What a part's agent never reads, whatever its worktree holds: a secret by its name (git-ignored:
# read in the project, refused), git's own folder, KOLONİ's, and a path outside the project.
NEVER = [".env", ".git/config", ".koloni/worktrees", "../outside.txt"]


@pytest.fixture
def take_in_on(monkeypatch):
    """As the app runs: every answer's Orchestrator takes work in (the suite's switch, on)."""
    from app.agent import take_in_gates

    monkeypatch.setattr(take_in_gates, "ON", True)


def started(make_client, root, scripts, executor=None, test=None):
    """A turn in the project `root` at Full auto (two agents at once); `test`: core/'s test
    command, set on the project map. The client, the model, the chat's and the turn's ids."""
    client, model = make_client(scripts, executor=executor)
    client.headers["Origin"] = ORIGIN
    pid = client.post("/api/projects", json={"root_path": str(root)}).json()["id"]
    if test:
        put = client.put(f"/api/projects/{pid}/map/test", json={"path": "core/", "command": test})
        assert put.status_code == 200, put.text
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    settings = {"permission_mode": "full_auto", "spawn_approval": "never", "spawn_max_parallel": 2}
    assert client.patch(f"/api/conversations/{cid}", json=settings).status_code == 200
    run = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}).json()["run"]
    return client, model, cid, run["id"]


def spawn(folder, id="s", task="do it", **more):
    return call("spawn_agent", {"role": "Coder", "task": task, "folder": folder, **more}, id)


def coders(client):
    """Each Coder's record of its working copy, by its name."""
    with client.app.state.session_factory() as session:
        return {a.name: a.copy for a in session.scalars(select(Agent).where(Agent.depth == 1))}


def same(a, b) -> bool:
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def parts_repo(root: Path) -> Path:
    """Two parts (core, web) and a root file, a git repository with its first commit (and a
    secret git ignores: never in a worktree)."""
    _put(
        root,
        {
            ".gitignore": ".env\n",
            ".env": f"TOKEN={PART_SECRET}\n",
            "pyproject.toml": "",
            "README.md": "readme\n",
            "core/pyproject.toml": "",
            "core/pkg/a.py": "A = 1\n",
            "web/package.json": json.dumps({"scripts": {"test": "vitest run"}}),
            "web/notes.txt": "web notes\n",
        },
    )
    repository(root)
    return root


def read(root: Path, path: str) -> str:
    return (root / path).read_text(
        encoding="utf-8"
    )  # (any line ends: `_put` writes the platform's)


@needs_git
def test_a_part_agent_works_on_a_branch_in_its_folder(
    take_in_on, make_client, wait_run, project_dir
):
    root = parts_repo(project_dir)
    (root.parent / "outside.txt").write_text("OUTSIDE-K2-4471\n", encoding="utf-8")
    executor = ScriptedExecutor([Script(["ok\n"])])
    client, model, cid, run_id = started(
        make_client,
        root,
        {
            "Lead": [step(spawn("core")), take(said="take it in"), text("in")],
            "Coder": [
                step(write("core/pkg/a.py", "A = 2\n")),
                step(call("read_file", {"path": "core/pkg/a.py"}, "r")),
                *(step(call("read_file", {"path": path}, f"r{n}")) for n, path in enumerate(NEVER)),
                step(call("run_command", {"command": CORE_TEST}, "c")),
                text("done"),
            ],
        },
        executor,
        test=CORE_TEST,
    )
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    # Paths from the project root, read in its own branch's worktree; its command in core/ there.
    ((status, body), *never) = calls(snap, "Coder", "read_file")
    assert status == "succeeded" and "A = 2" in body, body
    # The whole worktree is its own - never what no agent opens, nor anything outside it.
    assert [one[0] for one in never] == ["failed"] * len(NEVER), never
    assert not [one for one in never if PART_SECRET in one[1] or "OUTSIDE-K2" in one[1]], never
    record = coders(client)["Coder"]
    assert record["state"] == "own" and record["on_branch"].startswith("koloni/coder-"), record
    ((command, cwd),) = executor.started
    assert command == CORE_TEST and same(cwd, Path(record["tree"]) / "core"), (cwd, record)
    assert not same(record["tree"], root)
    # Told its part, its AGENTS.md's place and its test command as before.
    told = model.calls_of["Coder"][0][0]["content"]
    assert f'You work in the project\'s part "core/"; its test command is "{CORE_TEST}"' in told
    # One branch card; take_in merges it.
    (merge,) = snap["merges"]
    assert merge["branch"]["name"] == record["on_branch"] and merge["status"] == "applied"
    assert result_of(model, "t").startswith(MERGED.split("{")[0]), result_of(model, "t")
    assert read(root, "core/pkg/a.py") == "A = 2\n"


def test_a_root_lockfile_from_a_whole_copy_waits_for_the_user_too(make_client, project):
    # K-lead-folder (R115): a Coder opened without folder ran npm install at the root of its
    # whole copy, and the root lockfile went in at Full auto. A lockfile in a part does not wait.
    # (The suite's switch off here: 0.1.13's own way in, which still makes a plain copy.)
    client, _model, cid, _run_id = started(
        make_client,
        project,
        {
            "Lead": [step(spawn(None)), text("done")],
            "Coder": [
                step(write("core/uv.lock", "x")),
                step(write("package-lock.json", "{}", "w2")),
                text("done"),
            ],
        },
    )
    snap = until(
        client, cid, lambda s: [m["status"] for m in s["merges"]] == ["pending"], timeout=15
    )
    found = {f["path"]: f["state"] for f in snap["merges"][0]["files"]}
    assert found == {"core/uv.lock": "applied", "package-lock.json": "ready"}
    assert "from a working copy" in snap["merges"][0]["files"][1]["note"]
    assert (project / "core" / "uv.lock").exists() and not (project / "package-lock.json").exists()


@needs_git
def test_a_part_agents_change_outside_its_folder_is_on_its_card(
    take_in_on, make_client, wait_run, project_dir
):
    root = parts_repo(project_dir)
    client, _model, cid, run_id = started(
        make_client,
        root,
        {
            "Lead": [step(spawn("core")), text("it waits")],
            "Coder": [
                step(write("core/pkg/a.py", "A = 2\n")),
                step(write("web/notes.txt", "from core\n", "w2")),
                step(write("README.md", "both\n", "w3")),
                text("done"),
            ],
        },
    )
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert [status for status, _said in calls(snap, "Coder", "write_file")] == ["succeeded"] * 3
    (merge,) = snap["merges"]
    assert merge["status"] == "kept" and merge["branch"]["name"].startswith("koloni/coder-")
    assert sorted(f["path"] for f in merge["files"]) == [
        "README.md",
        "core/pkg/a.py",
        "web/notes.txt",
    ]
    assert read(root, "web/notes.txt") == "web notes\n"  # (nothing in the project yet)
    done = client.post(f"/api/merges/{merge['id']}/approve")
    assert done.status_code == 200 and done.json()["status"] == "applied", done.text
    assert (read(root, "web/notes.txt"), read(root, "README.md")) == ("from core\n", "both\n")


@needs_git
def test_on_branch_with_folder_is_accepted(take_in_on, make_client, wait_run, project_dir):
    root = parts_repo(project_dir)
    client, _model, cid, run_id = started(
        make_client,
        root,
        {
            "Lead": [step(spawn("core", on_branch="core-work")), text("it waits")],
            "Coder": [step(write("core/pkg/a.py", "A = 2\n")), text("done")],
        },
    )
    snap = wait_run(client, cid, run_id, timeout=LONG)
    ((status, said),) = [
        (t["status"], t["result"]) for t in snap["tool_calls"] if t["name"] == "spawn_agent"
    ]
    assert status == "succeeded", said
    (merge,) = snap["merges"]
    assert merge["branch"]["name"] == "koloni/core-work" and merge["status"] == "kept"
    assert [f["path"] for f in merge["files"]] == ["core/pkg/a.py"]


@needs_git
def test_two_part_agents_do_not_wait_for_each_other(take_in_on, make_client, wait_run, project_dir):
    # (Both write the same root file, each on its own branch, and hold on after it - their work,
    # and so their files, not over: one that waited for the other would never reach its hold.
    # Which Coder gets which part is a race.)
    root = parts_repo(project_dir)
    one, other = Gate(), Gate()
    client, _model, cid, run_id = started(
        make_client,
        root,
        {
            "Lead": [step(spawn("core", "s1"), spawn("web", "s2")), text("they wait")],
            "Coder": [step(write("README.md", "one\n")), one.step(text("done"))],
            "Coder 2": [step(write("README.md", "two\n")), other.step(text("done"))],
        },
    )
    try:
        one.wait_partial()
        other.wait_partial()
        snap = client.get(f"/api/conversations/{cid}").json()
        assert [status for status, _ in calls(snap, "Coder", "write_file")] == ["succeeded"]
        assert [status for status, _ in calls(snap, "Coder 2", "write_file")] == ["succeeded"]
        assert all(a["status"] != "blocked" for a in snap["agents"]), snap["agents"]
    finally:
        one.release()
        other.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    records = coders(client)
    assert records["Coder"]["tree"] != records["Coder 2"]["tree"]
    assert sorted(m["branch"]["name"] for m in snap["merges"]) == sorted(
        r["on_branch"] for r in records.values()
    )


def test_a_part_agent_in_a_folder_with_no_repository_works_in_the_project(
    take_in_on, make_client, wait_run, project
):
    # (As any agent there: git holds no branch, so it writes in the project itself - another
    # part's file too - its commands in its part's folder, and its opener hears why.)
    executor = ScriptedExecutor([Script(["ok\n"])])
    client, _model, cid, run_id = started(
        make_client,
        project,
        {
            "Lead": [step(spawn("core")), text("done")],
            "Coder": [
                step(write("core/pkg/a.py", "A = 2\n")),
                step(write("web/x.txt", "x\n", "w2")),
                step(call("run_command", {"command": CORE_TEST}, "c")),
                text("done"),
            ],
        },
        executor,
    )
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert read(project, "core/pkg/a.py") == "A = 2\n" and read(project, "web/x.txt") == "x\n"
    ((_command, cwd),) = executor.started
    assert same(cwd, project / "core"), cwd
    assert snap["merges"] == [] and coders(client)["Coder"]["state"] == "no_branch"
    ((spawned,),) = [[t["result"] for t in snap["tool_calls"] if t["name"] == "spawn_agent"]]
    assert NO_PLACE_TOLD.split("{why}")[0] in spawned and "works in the project itself" in spawned
    places = copies.folders(client.app.state.settings.runtime_root)
    assert not [one for place in places if place.is_dir() for one in place.iterdir()]
