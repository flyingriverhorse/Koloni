"""K-yeni-duzen (16 Dec 2026): small faults the move of the suite to production's order (take_in on)
found, each pinned where it was met - in a git project, as `test_dal_takim`'s `repo` makes one, or
in a plain folder where the agent works in the project itself."""

import asyncio
import contextlib
from types import SimpleNamespace

import pytest

import app.toolbox.web
import app.workspace.copies
from app.agent import AgentRunner, branch_rows, reproduce_step, take_in_gates, waiting
from app.checked import ledger, proof
from app.config import load_settings
from app.db.models import Agent, FileChange
from app.main import create_app
from app.toolbox import signs
from tests.conftest import scaled
from tests.fakes import Script, ScriptedExecutor, ScriptedModel
from tests.keyed import TestClient
from tests.test_agent_commands import cmd
from tests.test_chat_flow import text
from tests.test_claim_scenarios import write
from tests.test_copy_later_scenarios import again
from tests.test_dal_takim import repo  # noqa: F401  (a fixture)
from tests.test_parallel import until
from tests.test_recipe_run_scenarios import answer, asked
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import LONG, git, needs_git
from tests.test_take_in_tool import take
from tests.turn_helpers import until as until_true

ORIGIN = "http://127.0.0.1:8790"
SPAWN = step(call("spawn_agent", {"role": "Coder", "task": "do it"}, "s"))
CIRCLES = f"{signs.CIRCLING}{signs.IDLE.format(count=signs.IDLE_STOP)}"
LOOP = signs.IDLE_STOP + 1  # (the first call is new; the next IDLE_STOP repeat it)


@pytest.fixture(autouse=True)
def take_in_on(monkeypatch):
    monkeypatch.setattr(take_in_gates, "ON", True)


def begin(make_client, project_dir, scripts, executor=None, mode="full_auto", notices=False):
    """A chat of the project on `scripts`' model, its message sent: (client, cid, run id)."""
    client, _model = make_client(scripts, **({"executor": executor} if executor else {}))
    client.headers["Origin"] = ORIGIN
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    if notices:  # (as `test_done_notice.begin` turns them on)
        assert (
            client.patch(f"/api/projects/{pid}", json={"notify_desktop": True}).status_code == 200
        )
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    settings = {"permission_mode": mode, "spawn_approval": "never"}
    assert client.patch(f"/api/conversations/{cid}", json=settings).status_code == 200
    run = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}).json()["run"]
    return client, cid, run["id"]


def ended(client, cid, run_id, wait_run):
    snap = wait_run(client, cid, run_id, timeout=3 * LONG)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    return snap


def calls_of(snap, name):
    """The Coder's calls of a tool, as (status, result)."""
    coder = next(a["id"] for a in snap["agents"] if a["depth"])
    return [
        (t["status"], t["result"] or "")
        for t in snap["tool_calls"]
        if t["agent_id"] == coder and t["name"] == name
    ]


def stood(client, cid, seen):
    """The chat's snapshot now, kept in `seen` for a failure to say."""
    seen[:] = [client.get(f"/api/conversations/{cid}").json()]
    return seen[0]


def said_of(snap):
    """Where a turn stood, for a failure: its runs, cards, agents, questions, KOLONİ's lines, the
    Lead's last words and what each of its list_dir calls answered."""
    lead = next((a["id"] for a in snap["agents"] if not a["depth"]), None)
    return {
        "runs": [(r["status"], r["error"]) for r in snap["runs"]],
        "merges": [m["status"] for m in snap["merges"]],
        "agents": [(a["name"], a["status"]) for a in snap["agents"]],
        "questions": [(q["question"][:80], q["status"]) for q in snap["questions"]],
        "koloni": [m["content"][:160] for m in snap["messages"] if m["role"] == "koloni"],
        "lead said": [
            m["content"][:80]
            for m in snap["messages"]
            if m["role"] == "assistant" and m["agent_id"] == lead
        ][-2:],
        "list_dir": [
            (t["status"], (t["result"] or "")[:60].replace("\n", "|"))
            for t in snap["tool_calls"]
            if t["name"] == "list_dir"
        ],
    }


def circles(n, start=0):  # (the same call, with the same result, again and again)
    return [step(call("list_dir", {}, f"c{i}")) for i in range(start, start + n)]


# --- 1. a branch taken in is dropped in the one way in ------------------------------------------


@needs_git
def test_a_branch_taken_in_is_dropped_in_the_one_way_in(
    make_client,
    wait_run,
    repo,  # noqa: F811
    monkeypatch,
):
    """Its worktree's removal and the branch's delete hold `_way_in`, as 0.1.13's merge did: a
    reopen of the branch (made under it) never lands between them."""
    held = []
    gone = AgentRunner._kept_branch_gone

    def watched(self, ctx, project, *more):
        held.append(self._way_in(project).locked())
        return gone(self, ctx, project, *more)

    monkeypatch.setattr(AgentRunner, "_kept_branch_gone", watched)
    coder = [step(write("notes.txt", "A")), text("A done")]
    client, cid, run_id = begin(
        make_client, repo, {"Lead": [SPAWN, take(), text("in")], "Coder": coder}
    )
    snap = ended(client, cid, run_id, wait_run)
    assert [m["status"] for m in snap["merges"]] == ["applied"]
    assert held == [True]


# --- 2. what a command made on the branch is on record once taken in ----------------------------


@needs_git
def test_a_file_a_command_made_on_the_branch_is_on_record_once_taken_in(
    make_client,
    wait_run,
    repo,  # noqa: F811
):
    """F4 (B-324 for a branch): side.txt, made by the Coder's command, reaches the project in the
    merge - and now on a change record of its own, "merged" as the line's others, so the turn's
    changes (`proof.changes`, what `run_checks` checks) hold it too."""
    coder = [
        cmd("python make.py", "k"),
        step(write("made.txt", "new\n", "w")),
        text("made them"),
    ]
    executor = ScriptedExecutor([Script(["ok\n"], writes={"side.txt": "x\n"})])
    client, cid, run_id = begin(
        make_client, repo, {"Lead": [SPAWN, take(), text("in")], "Coder": coder}, executor
    )
    snap = ended(client, cid, run_id, wait_run)
    assert (repo / "side.txt").read_text() == "x\n"
    by = {a["id"]: a["name"] for a in snap["agents"]}
    rows = {(c["path"], c["status"], by[c["agent_id"]]) for c in snap["file_changes"]}
    assert rows == {("made.txt", "merged", "Coder"), ("side.txt", "merged", "Coder")}, rows
    with client.app.state.session_factory() as session:
        lead = next(a["id"] for a in snap["agents"] if a["name"] == "Lead")
        found = {one.path for one in proof.changes(session, run_id, lead)}
    assert found == {"made.txt", "side.txt"}


# --- 3. NO_CHANGE where the agent works in the project itself -----------------------------------


def test_a_coder_in_the_project_that_changed_nothing_is_said_so(make_client, wait_run, project_dir):
    """F1: in a folder git cannot branch its opener is told where it worked - which is no file
    left out: the record's word that it changed nothing comes first, as it does in a copy."""
    (project_dir / "hello.py").write_text("print('hi')\n")
    coder = [step(call("read_file", {"path": "hello.py"}, "r")), text("## Done\nAdded it.")]
    client, cid, run_id = begin(
        make_client, project_dir, {"Lead": [SPAWN, text("ok")], "Coder": coder}
    )
    snap = ended(client, cid, run_id, wait_run)
    said = next(t["result"] for t in snap["tool_calls"] if t["name"] == "spawn_agent")
    assert said.startswith(f"Coder finished.\n\n{ledger.NO_CHANGE}\n\n## Done"), said
    with client.app.state.session_factory() as session:
        coder_row = session.get_one(Agent, next(a["id"] for a in snap["agents"] if a["depth"]))
        assert (coder_row.copy or {}).get("state") == "no_branch"
        assert coder_row.changed_nothing is True


# --- 4. the circling stop counts a branch the user took in --------------------------------------


@needs_git
def test_stopped_after_the_user_took_a_branch_in_the_turn_is_completed(
    make_client,
    wait_run,
    repo,  # noqa: F811
):
    """F6 (B-413's own path, on a branch): the Coder's work waits on its kept card, the user's
    Take in merges it, then the Orchestrator goes round and the user says Stop here - the turn's
    work is in the project: completed, with KOLONİ's line, as after a copy's Take in.
    (The Lead goes round only once the Take in is in: a merge landing between its calls is a change
    of the turn, which starts the circling count again - CI on Linux met that, the turn ending on
    "never said" with no question. That is right, and no circling then.)"""
    from tests.conftest import Gate

    held = Gate()
    coder = [step(write("notes.txt", "A")), text("A done")]
    first, *rest = circles(LOOP)
    lead = [SPAWN, held.step(first), *rest, *circles(LOOP, LOOP), text("never said")]
    client, cid, run_id = begin(make_client, repo, {"Lead": lead, "Coder": coder}, mode="auto_edit")
    seen = []

    def kept_card():
        seen[:] = [client.get(f"/api/conversations/{cid}").json()]
        return [m for m in seen[0]["merges"] if m["status"] == "kept"]

    # (A failure says where the turn stood: its runs, cards, agents and questions.)
    with contextlib.suppress(AssertionError):
        until_true(kept_card, "the kept card", scaled(3 * LONG))
    assert kept_card(), [
        (key, [(o.get("name") or o.get("status"), o.get("status")) for o in seen[0][key]])
        for key in ("runs", "merges", "agents", "questions")
    ]
    card = kept_card()[0]
    assert client.post(f"/api/merges/{card['id']}/approve").status_code == 200  # (Take in)
    held.release()  # (the Lead goes round from here)
    with contextlib.suppress(AssertionError):
        until_true(lambda: asked(stood(client, cid, seen)), "the question", scaled(3 * LONG))
    assert asked(seen[0]), said_of(seen[0])
    answer(client, asked(seen[0]), "Stop here")
    snap = wait_run(client, cid, run_id, timeout=3 * LONG)
    assert (repo / "notes.txt").read_text(encoding="utf-8") == "A"
    assert [m["status"] for m in snap["merges"]] == ["applied"]
    assert (snap["runs"][0]["status"], snap["runs"][0]["error"]) == ("completed", None)
    said = [m["content"] for m in snap["messages"] if m["role"] == "koloni"]
    assert f"The Orchestrator ended after this answer's work was in the project: {CIRCLES}" in said


# --- 5. a decided branch worktree left on disk goes at the next start ----------------------------


def kept_at_close(settings_env, project_dir):
    """A git project's turn whose Coder's finished work waits on its kept card when the app is
    closed: notes.txt written on its branch; the conversation's id."""
    app_ = create_app(
        load_settings(settings_env),
        model=ScriptedModel(
            {"Lead": [SPAWN, text("done")], "Coder": [step(write("notes.txt", "A")), text("A")]}
        ),
    )
    with TestClient(app_, base_url=ORIGIN) as client:
        client.headers["Origin"] = ORIGIN
        pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
        cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
        settings = {"permission_mode": "auto_edit", "spawn_approval": "never"}
        assert client.patch(f"/api/conversations/{cid}", json=settings).status_code == 200
        client.post(f"/api/conversations/{cid}/messages", json={"content": "go"})
        until(client, cid, lambda s: [m["status"] for m in s["merges"]] == ["kept"], 3 * LONG)
    return cid


def worktree_folders(settings_env):
    runtime = load_settings(settings_env).runtime_root
    return [
        path
        for held in app.workspace.copies.folders(runtime)
        if held.is_dir()
        for path in held.iterdir()
    ]


@needs_git
@pytest.mark.parametrize("left", ["nothing", "a file", "a commit of a detached HEAD"])
def test_a_decided_branch_worktree_left_on_disk_goes_at_the_next_start(
    settings_env,
    repo,  # noqa: F811
    monkeypatch,
    left,
):
    """F7: its card turned down while the folder could not be deleted (a file held open): at the
    next start it goes - as a plain copy's did - where git says the worktree holds nothing but
    commits (its branch keeps them). One that holds a file git does not have stays, and so does one
    whose HEAD is on no branch, its own commit named by nothing else."""
    cid = kept_at_close(settings_env, repo)
    with again(settings_env) as client:
        (card,) = client.get(f"/api/conversations/{cid}").json()["merges"]
        (folder,) = worktree_folders(settings_env)
        with monkeypatch.context() as patched:
            patched.setattr(
                app.workspace.copies, "remove", lambda *a: (_ for _ in ()).throw(OSError("held"))
            )
            assert client.post(f"/api/merges/{card['id']}/reject").status_code == 200
    assert folder.is_dir()
    # (Its branch is not deleted under the worktree left: that left the tree on no branch, every
    # file of it "not saved" to git - kept at every start.)
    assert git(repo, "branch", "--list", "koloni/*")
    tree = folder / app.workspace.copies.TREE
    if left == "a file":
        (tree / "later.txt").write_text("written after")
    if left.endswith("detached HEAD"):  # (clean, its commit named by no branch: kept)
        git(tree, "checkout", "-q", "--detach")
        (tree / "later.txt").write_text("committed after")
        git(tree, "add", "later.txt")
        git(tree, "-c", "user.name=x", "-c", "user.email=x@x", "commit", "-q", "-m", "later")
    with again(settings_env) as client:
        assert client.get(f"/api/conversations/{cid}").json()["merges"][0]["status"] == "rejected"
    assert folder.exists() == (left != "nothing")


@needs_git
def test_a_waiting_cards_worktree_whose_note_git_clean_took_stays(
    settings_env,
    repo,  # noqa: F811
):
    """Not decided: its note gone (`git clean -fdx` takes it, not the tree) - it stays at the
    next start, as it did, whatever git says of the tree."""
    cid = kept_at_close(settings_env, repo)
    (folder,) = worktree_folders(settings_env)
    (folder / app.workspace.copies.BASE_FILE).unlink()
    with again(settings_env) as client:
        merges = client.get(f"/api/conversations/{cid}").json()["merges"]
    assert folder.is_dir() and [m["status"] for m in merges] == ["kept"], merges


# --- 6. a waited-for spawn on a git project gets no desktop notice -------------------------------


@needs_git
def test_a_spawn_waited_for_on_a_git_project_gets_no_notice(
    make_client,
    wait_run,
    repo,  # noqa: F811
    monkeypatch,
):
    """F9 as measured (16 Dec): none comes. The notice `test_done_notice`'s third part met on a git
    project was its second part's background Coder: on a branch it outlives that answer and ends
    later - after the third part turned notices on again in the shared database."""
    said: list = []
    monkeypatch.setattr(app.toolbox.web, "has_desktop", lambda: True)
    monkeypatch.setattr(app.toolbox.web, "desktop", lambda title, words: said.append(words))
    for background, told in ((False, []), (True, ["Coder finished"])):  # (and the control)
        spawn = {"role": "Coder", "task": "do A", "background": background}
        lead = [step(call("spawn_agent", spawn, "s1")), text("x"), text("read")]
        client, cid, run_id = begin(
            make_client, repo, {"Lead": lead, "Coder": [text("A done")]}, notices=True
        )
        ended(client, cid, run_id, wait_run)
        over = client.app.state.runner
        until_true(lambda r=over: not r._ctxs and not r._telling, "all over", scaled(3 * LONG))
        assert said == told
        said.clear()


# --- 7. a branch agent lists and searches a top folder its worktree holds only part of ------------


@needs_git
def test_a_branch_agent_lists_and_searches_what_git_ignores_in_a_folder_it_holds_part_of(
    make_client,
    wait_run,
    repo,  # noqa: F811
):
    """data/ holds a tracked .gitkeep and a train.csv git ignores: the worktree has data/ with the
    .gitkeep alone. Its read_file of the project's data/train.csv worked; list_dir and search of
    the project's data/ were refused as "a file of the project itself" - `Copy.left` was never set
    for a branch, as it is for a copy of what git tracks. A secret's name there stays refused."""
    (repo / ".gitignore").write_text(".venv/\ndata/*\n!data/.gitkeep\n")
    (repo / "data").mkdir()
    (repo / "data" / ".gitkeep").write_text("")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "data")
    (repo / "data" / "train.csv").write_text("a,b\n1,train-row\n")
    (repo / "data" / ".env").write_text("TOKEN=x\n")
    data = str(repo / "data")
    coder = [
        step(call("list_dir", {"path": data}, "l")),
        step(call("search", {"pattern": "train-row", "path": data}, "f")),
        step(call("read_file", {"path": str(repo / "data" / ".env")}, "e")),
        step(call("search", {"pattern": "TOKEN", "path": data}, "t")),
        text("looked"),
    ]
    # (The Orchestrator's own search of the project's data/, beside it: the limit it is held to.)
    lead = [SPAWN, step(call("search", {"pattern": "TOKEN", "path": "data"}, "lt")), text("ok")]
    client, cid, run_id = begin(make_client, repo, {"Lead": lead, "Coder": coder})
    snap = ended(client, cid, run_id, wait_run)
    ((listed, shown),) = calls_of(snap, "list_dir")
    (searched, found), (_, token) = sorted(
        calls_of(snap, "search"), key=lambda one: "TOKEN" in one[1]
    )
    lead_id = next(a["id"] for a in snap["agents"] if not a["depth"])
    (own,) = [t for t in snap["tool_calls"] if t["agent_id"] == lead_id and t["name"] == "search"]
    ((read, secret),) = calls_of(snap, "read_file")
    assert listed == "succeeded" and "train.csv" in shown, shown
    assert searched == "succeeded" and "train-row" in found, found
    assert read != "succeeded" and "TOKEN" not in secret, secret
    # (A secret's name is never searched in: as the Orchestrator's own search of data/ finds it.)
    assert "TOKEN=x" not in token and "TOKEN=x" not in (own["result"] or ""), (token, own)


# --- 8. Reproduce: no record at an agent's second end is never its first end's ------------------


def test_an_end_with_no_record_drops_an_earlier_ends(monkeypatch):
    """A Reproduce agent that ends a second time with no record of its tests then (too big, a
    folder gone) is not held to the record of its first end: `held` asks."""

    @contextlib.contextmanager
    def factory():
        yield None

    runner = SimpleNamespace(
        _factory=factory,
        _in_step=lambda session, ctx, step_id: True,
        _rows=lambda session, cid: [("row", None, None)],
        _live_state=lambda row, run_id: {"reds": {"command": {"tests/test_x.py": "a"}}},
        _works_in=lambda ctx: None,
        _copies={},
    )
    runner.__dict__["_tests_at_end"] = {"debugger": {"tests/test_x.py": "a"}}
    child = SimpleNamespace(agent_id="debugger", cid="c", run_id="r", root="nowhere")

    async def nothing(place):
        return None

    monkeypatch.setattr(reproduce_step, "_kept", nothing)
    asyncio.run(reproduce_step.at_end(runner, child))
    assert "debugger" not in runner.__dict__["_tests_at_end"]


# --- 9. a worktree that cannot be read is kept on its card, and the turn goes on -----------------


@needs_git
@pytest.mark.parametrize("how", ["once", "always"])
def test_a_worktree_that_cannot_be_read_is_kept_and_the_turn_goes_on(
    make_client,
    wait_run,
    repo,  # noqa: F811
    monkeypatch,
    how,
):
    """One PermissionError listing the Coder's worktree ("Access is denied") failed the Coder and
    its Orchestrator's turn. Now its work stays on its card, nothing of it taken in, the turn goes
    on, and its opener is told its work could not be read - as a plain copy's was."""
    real, failed = app.workspace.copies.Copy.changes, []

    def changes(self, *given):
        if how == "always" or not failed:
            failed.append(True)
            raise PermissionError(13, "Access is denied")
        return real(self, *given)

    monkeypatch.setattr(app.workspace.copies.Copy, "changes", changes)
    coder = [step(write("notes.txt", "A")), text("A done")]
    client, cid, run_id = begin(make_client, repo, {"Lead": [SPAWN, text("x")], "Coder": coder})
    snap = ended(client, cid, run_id, wait_run)
    assert [(a["name"], a["status"]) for a in snap["agents"]] == [
        ("Lead", "completed"),
        ("Coder", "completed"),
    ]
    assert [m["status"] for m in snap["merges"]] == ["kept"]
    assert not (repo / "notes.txt").exists()
    said = next(t["result"] for t in snap["tool_calls"] if t["name"] == "spawn_agent")
    assert "could not be read: [Errno 13] Access is denied" in said, said


# --- 10. a worktree folder that could not be deleted keeps no agent from its next branch ---------


@needs_git
def test_a_worktree_folder_that_could_not_be_deleted_does_not_keep_the_agent_from_a_new_branch(
    make_client,
    wait_run,
    repo,  # noqa: F811
    monkeypatch,
):
    """Its first branch taken in and its folder left (a file held open): told to go on, the Coder
    gets a branch and a worktree of a free name again - not the project ("git worktree add
    failed"). Its first branch is not deleted under the folder left: the next one is named anew."""
    monkeypatch.setattr(app.workspace.copies, "remove", lambda *given: None)
    coder = [step(write("a.txt", "A")), text("A done"), step(write("b.txt", "B", "w2")), text("B")]
    lead = [
        SPAWN,
        take(),
        step(call("message_agent", {"to": "Coder", "message": "one more"}, "m")),
        take(id="t2"),
        text("done"),
    ]
    client, cid, run_id = begin(make_client, repo, {"Lead": lead, "Coder": coder})
    snap = ended(client, cid, run_id, wait_run)
    assert [m["status"] for m in snap["merges"]] == ["applied", "applied"]
    (coder_row,) = [a for a in snap["agents"] if a["depth"]]
    assert coder_row["copy"]["state"] == "own", coder_row["copy"]
    assert (repo / "a.txt").read_text() == "A" and (repo / "b.txt").read_text() == "B"


# --- 11. a worktree a Stop left with no card goes at the next start -----------------------------


@needs_git
@pytest.mark.parametrize("links", ["as made here", "as git on POSIX sees them"])
def test_a_worktree_a_stop_left_with_no_card_goes_at_the_next_start(
    settings_env,
    repo,  # noqa: F811
    monkeypatch,
    links,
):
    """Its command could not be killed, say: the folder is still there, no card holds it - and it
    holds nothing git has not committed. At the next start it goes, as a plain copy left so did.
    KOLONİ's own link of the project's `.venv` in the worktree is no work of the agent's: on POSIX
    git sees a link as a file, which `.venv/` (a folder's pattern) does not ignore - CI on Linux
    and macOS met a card for it, "1 file changed, not saved in git". A file there stands in for it
    on every platform - to KOLONİ a link still (`_is_link`), as a POSIX symlink is."""
    from tests.conftest import Gate

    if links != "as made here":
        is_link = app.workspace.copies._is_link

        def as_git_sees_it(link, target):
            link.parent.mkdir(parents=True, exist_ok=True)
            link.write_text("a link to the project's folder, as git on POSIX sees one")

        monkeypatch.setattr(app.workspace.copies, "_link", as_git_sees_it)
        monkeypatch.setattr(
            app.workspace.copies,
            "_is_link",
            lambda path: is_link(path) or (path.name == ".venv" and path.is_file()),
        )
    held = Gate()
    cannot = monkeypatch.context()  # (a folder that cannot be deleted - till the app closes)
    cannot.__enter__().setattr(app.workspace.copies, "remove", lambda *given: None)
    app_ = create_app(
        load_settings(settings_env),
        model=ScriptedModel(
            {
                "Lead": [SPAWN, text("done")],
                "Coder": [cmd("python -V", "k"), held.step(text("A done"))],
            }
        ),
        executors=ScriptedExecutor([Script(["Python 3\n"])]).factory,
    )
    with TestClient(app_, base_url=ORIGIN) as client:
        client.headers["Origin"] = ORIGIN
        pid = client.post("/api/projects", json={"root_path": str(repo)}).json()["id"]
        cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
        settings = {"permission_mode": "full_auto", "spawn_approval": "never"}
        assert client.patch(f"/api/conversations/{cid}", json=settings).status_code == 200
        run = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}).json()
        until_true(held._partial_seen.is_set, "the Coder at its step", scaled(3 * LONG))
        assert client.post(f"/api/runs/{run['run']['id']}/cancel").status_code in (200, 202)
        until(client, cid, lambda s: s["runs"][0]["status"] == "cancelled", 3 * LONG)
        held.release()
        (folder,) = worktree_folders(settings_env)
        if links != "as made here":
            assert (folder / app.workspace.copies.TREE / ".venv").is_file()  # (as git sees it)
        snap = client.get(f"/api/conversations/{cid}").json()
        assert snap["merges"] == [], said_of(snap)  # (no card: it changed nothing)
    cannot.__exit__(None, None, None)
    with again(settings_env) as client:
        assert client.get(f"/api/conversations/{cid}").json()["merges"] == []
    assert worktree_folders(settings_env) == []


@needs_git
def test_the_records_of_a_merge_that_cannot_be_written_never_fail_it(
    make_client,
    wait_run,
    repo,  # noqa: F811
    monkeypatch,
):
    """They are bookkeeping: git's or the database's error writing them is said in the log - the
    merge stands, its card closes, the turn goes on."""

    def broken(*given):
        raise OSError("git could not be started")

    monkeypatch.setattr(branch_rows, "_sides", broken)
    coder = [cmd("python make.py", "k"), text("made it")]
    executor = ScriptedExecutor([Script(["ok\n"], writes={"side.txt": "x\n"})])
    client, cid, run_id = begin(
        make_client, repo, {"Lead": [SPAWN, take(), text("in")], "Coder": coder}, executor
    )
    snap = ended(client, cid, run_id, wait_run)
    assert [m["status"] for m in snap["merges"]] == ["applied"]
    assert (repo / "side.txt").read_text() == "x\n" and snap["file_changes"] == []


@needs_git
def test_a_file_of_the_merge_named_as_a_secret_gets_no_record(
    make_client,
    wait_run,
    repo,  # noqa: F811
):
    """Its text is never on record: as its card names it, never shows it (`secret_in_branch`)."""
    client, cid, run_id = begin(make_client, repo, {"Lead": [text("hi")]})
    snap = ended(client, cid, run_id, wait_run)
    (repo / ".env").write_bytes(b"TOKEN=x\n")
    (repo / "notes.txt").write_bytes(b"n\n")
    git(repo, "add", "-f", ".env", "notes.txt")
    git(repo, "commit", "-q", "-m", "an agent's own")
    sha = git(repo, "rev-parse", "HEAD")
    ctx = SimpleNamespace(agent_id=snap["agents"][0]["id"], run_id=run_id)
    runner = client.app.state.runner
    client.portal.call(branch_rows.written, runner, ctx, repo, sha, {".env": "A", "notes.txt": "A"})
    with client.app.state.session_factory() as session:
        rows = {row.path: row.after_content for row in session.query(FileChange).all()}
    assert rows == {"notes.txt": "n\n"}


# --- the start's sweep asks keep() whatever its links do; a link's name is no excuse for a file -----


@needs_git
def test_a_kept_cards_folder_whose_links_cannot_be_taken_away_is_still_kept_at_the_start(
    settings_env,
    repo,  # noqa: F811
    monkeypatch,
):
    """Its links taken away first (`copies.clear`) - where that fails, `keep()` is asked all the
    same: the card stays kept and its records stay open, the folder with them. (Before, one walk
    that raised skipped `keep()`, and the start closed the card as "gone".)"""
    cid = kept_at_close(settings_env, repo)

    def cannot(_folder):
        raise PermissionError(13, "Access is denied")

    monkeypatch.setattr(app.workspace.copies, "_unlink_links", cannot)
    with again(settings_env) as client:
        snap = client.get(f"/api/conversations/{cid}").json()
    assert [m["status"] for m in snap["merges"]] == ["kept"], said_of(snap)
    assert [f["status"] for f in snap["file_changes"]] == ["in_copy"]
    (folder,) = worktree_folders(settings_env)
    assert (folder / app.workspace.copies.TREE / "notes.txt").read_text() == "A"


@needs_git
def test_a_file_an_agent_put_where_the_link_was_is_its_work(repo, tmp_path):  # noqa: F811
    """`waiting.unsaved_work` leaves out KOLONİ's own link of `.venv` only while it is one: a
    file put in its place is work - its card and worktree stay."""
    copy = app.workspace.copies.make_branch(repo, tmp_path / "runtime", "a1", "coder")
    assert ".venv" in copy.links
    assert waiting.unsaved_work(copy) is None  # (the link alone: no work)
    app.workspace.copies._unlink(copy.root / ".venv")
    (copy.root / ".venv").write_text("an agent's own file")
    assert (
        waiting.unsaved_work(copy) == "1 file changed, not saved in git — commit or set aside first"
    )


def test_an_answer_of_git_with_no_list_of_files_stands(monkeypatch, tmp_path):
    """A merge under way (or git not saying) is no count of the copy's links: it stands."""
    (tmp_path / ".venv").mkdir()
    copy = SimpleNamespace(root=tmp_path, links={".venv": tmp_path})
    monkeypatch.setattr(app.workspace.copies, "_is_link", lambda path: path.name == ".venv")
    monkeypatch.setattr(waiting, "_unsaved_names", lambda _tree: [".venv"])
    under_way = "a merge is under way in the repository — finish or abort it first"
    monkeypatch.setattr(waiting.git, "unsaved", lambda _tree: under_way)
    assert waiting.unsaved_work(copy) == under_way
    monkeypatch.setattr(waiting.git, "unsaved", lambda _tree: "1 file changed, not saved")
    assert waiting.unsaved_work(copy) is None  # (git's count of the link alone)
