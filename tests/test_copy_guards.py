"""Guards around working copies that the review of slice 19c found no test for: each test
here fails with its guard taken out. And what a native Codex sub-agent writes straight into
the project, by an absolute path, from its copy.
"""

import hashlib
import json
import os
from pathlib import Path

import pytest

from app.agent.words import IN_THE_PROJECT
from app.checked import ledger
from app.config import load_settings
from app.teams import handoff
from app.workspace import copies
from tests.conftest import Gate
from tests.test_agy_agent import agy_app  # noqa: F401  (a fixture)
from tests.test_chat_flow import text
from tests.test_claim_scenarios import agent, git_project, write
from tests.test_claude_native import claude_app, hello  # noqa: F401  (a fixture)
from tests.test_copy_places import mark
from tests.test_copy_runner import ORIGIN
from tests.test_copy_scenarios import files, one
from tests.test_native_agent import native_app  # noqa: F401  (a fixture)
from tests.test_native_copies import LEAD, WRITE, begin, changes
from tests.test_old_kept_cards import card_of as old_card_of
from tests.test_old_kept_cards import old_card, upgraded
from tests.test_parallel import until
from tests.test_spawn import call, role_id, spawn, step
from tests.test_work_landed_scenarios import landed

HI = "print('hi')\n"


@pytest.fixture
def project_dir(project_dir, monkeypatch):
    """K3a, as the app runs: the project a git repository of one commit - every sub-agent here
    works on a branch of its own, in a worktree, its work waiting on its card for a take_in or the
    user's Merge (where git holds none it works in the project itself, and nothing is guarded)."""
    return git_project(project_dir, monkeypatch)


def worktrees(project_dir):
    """The worktrees KOLONİ holds for the project's branches (`.koloni/worktrees/<key>/<name>`)."""
    return [one for one in project_dir.glob(".koloni/worktrees/*/*") if one.is_dir()]


def merged(client, cid, name="Coder"):
    """`name`'s kept branch card taken in by the user's Merge: what the Merge answered."""
    snap = until(
        client,
        cid,
        lambda s: any(
            m["status"] == "kept" and agent(s, name)["id"] == m["agent_id"] for m in s["merges"]
        ),
        timeout=20,
    )
    (card,) = [m for m in snap["merges"] if m["agent_id"] == agent(snap, name)["id"]]
    went = client.post(f"/api/merges/{card['id']}/approve")
    assert went.status_code == 200, went.text
    return went.json()


def by_the_cli(snap):
    return [t["result"] for t in snap["tool_calls"] if t["origin"] == "cli"]


def at_work(client, cid, said="Looking."):
    """Once the CLI at work in its copy said `said`: it is held there (its script's `wait_for`)
    until the test lets it go on. (A sub-agent's ask_user no longer holds it: its question goes
    to the Orchestrator, never to a card of the user's.)"""
    return until(
        client,
        cid,
        lambda s: any(m["content"] == said for m in s["messages"]),
        timeout=20,
    )


def test_a_path_a_native_sub_agent_names_in_its_copy_is_looked_up_in_the_copy(
    claude_app,
    wait_run,
    project_dir,
    settings_env,  # noqa: F811
):
    """Looked up in the project, the file it wrote in its copy was a file "outside"."""
    client, provider, _ = claude_app([WRITE, {"say": "Fixed."}], default_steps=LEAD)
    cid, run_id = begin(client, project_dir, provider)
    snap = wait_run(client, cid, run_id, timeout=20)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert by_the_cli(snap) == ["changed by the CLI: hello.py (+1 -1)"]


def test_what_is_written_in_the_project_is_not_looked_for_in_a_native_agents_copy(
    native_app,
    wait_run,
    project_dir,
    settings_env,  # noqa: F811
):
    """A CLI at work in a copy is not beside an agent that writes in the project: looked
    at for that, what its copy holds went on record as changed in the project."""
    go = project_dir.parent / "go"
    client, provider, _ = native_app(
        [{"say": "Looking."}, {"wait_for": str(go)}, {"say": "Done."}], default_steps=LEAD
    )
    cid, run_id = begin(client, project_dir, provider)
    at_work(client, cid)
    runner = client.app.state.runner
    (copy,) = [c for c in runner._copies.values() if c is not None]
    (copy.root / "silent.txt").write_text("not said yet\n", encoding="utf-8")
    lead = next(ctx for ctx in runner._ctxs.values() if ctx.depth == 0)
    client.portal.call(runner._seen_by_watchers, lead, {"elsewhere.txt"})
    assert client.get(f"/api/conversations/{cid}").json()["file_changes"] == []
    go.write_text("", encoding="utf-8")
    snap = wait_run(client, cid, run_id, timeout=20)
    # never on record as changed in the project; in the project only once its branch went in
    assert not [c for c in changes(snap) if c[1] == "applied"], changes(snap)
    assert not (project_dir / "silent.txt").exists()
    merged(client, cid)
    assert (project_dir / "silent.txt").read_text(encoding="utf-8") == "not said yet\n"


def test_a_hand_change_in_the_project_while_an_asking_cli_works_in_its_copy_is_on_record(
    native_app,
    wait_run,
    project_dir,
    settings_env,  # noqa: F811
):
    """B4-04 (live, 25 Oct): a CLI that asks first and keeps to its copy (Codex, Claude Code)
    had the project watched by no look - a file changed there by hand was on no record, and
    nothing said it. Now it is, as one whose maker is not known (K-70-kimin) - and no record says
    the agent wrote it (G158, live: "wrote 4 ("my-notes.txt", …)", "In the project: my-notes.txt")."""
    go = project_dir.parent / "go"
    client, provider, default = native_app(
        [
            {"write": "mine.py", "content": "x = 1\n"},
            {"say": "Looking."},
            {"wait_for": str(go)},
            {"say": "Done."},
        ],
        default_steps=LEAD,
    )
    cid, run_id = begin(client, project_dir, provider, "full_auto")
    at_work(client, cid)
    (project_dir / "notes.md").write_text("by hand\n", encoding="utf-8")
    go.write_text("", encoding="utf-8")
    snap = wait_run(client, cid, run_id, timeout=20)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert any(said.startswith(f"{IN_THE_PROJECT}: notes.md") for said in by_the_cli(snap))
    report = default.calls[1][-1]["content"]
    assert 'wrote 1 ("mine.py")' in report
    assert ledger.DID_BESIDE.format(files='"notes.md"') in report
    (line,) = [m["content"] for m in snap["messages"] if m["role"] == "landed"]
    assert line.startswith(
        "Changed in the project meanwhile, by whom is not known: notes.md (+1 −0)."
    )
    assert "In the project:" not in line and "mine.py waits" in line
    assert ("notes.md", "applied", "beside") in changes(snap)
    with client.app.state.session_factory() as session:
        turn = ledger.of_turn(session, run_id)
        # (nobody is named for it as the last on the file)
        pid = snap["conversation"]["project_id"]
        assert handoff.last_on(session, pid, ["notes.md"]) == {}
        assert handoff.on_file(session, pid, "notes.md") is None
    assert '- files changed: "mine.py" (+1 -0)\n' in turn
    assert '- changed in the project meanwhile, by whom is not known: "notes.md"' in turn
    assert (project_dir / "notes.md").read_text(encoding="utf-8") == "by hand\n"


def test_a_secret_file_changed_by_hand_beside_a_cli_in_its_copy_is_named_and_kept_nowhere(
    native_app,
    wait_run,
    project_dir,
    settings_env,  # noqa: F811
):
    """B4-04's review: the user's .env edit became a change of the CLI's, with what it held.
    Only its name is on record."""
    go = project_dir.parent / "go"
    client, provider, _ = native_app(
        [{"say": "Looking."}, {"wait_for": str(go)}, {"say": "Done."}],
        default_steps=LEAD,
    )
    (project_dir / ".env").write_text("KEY=old-value-1\n", encoding="utf-8")
    cid, run_id = begin(client, project_dir, provider, "full_auto")
    at_work(client, cid)
    (project_dir / ".env").write_text("KEY=new-value-2\n", encoding="utf-8")
    go.write_text("", encoding="utf-8")
    snap = wait_run(client, cid, run_id, timeout=20)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert f"{IN_THE_PROJECT}: .env (a secret file: KOLONİ keeps no copy of it)" in by_the_cli(snap)
    assert ".env" not in [c[0] for c in changes(snap)]
    assert "value-1" not in str(snap) and "value-2" not in str(snap)


def test_what_a_command_of_native_claude_code_writes_into_the_project_is_found_as_it_runs(
    claude_app,
    wait_run,
    project_dir,
    settings_env,  # noqa: F811
):
    """C2 (security review, 7 Nov): no sandbox holds Claude Code's Bash to its copy - at Full
    auto a command that wrote into the project by a path it did not name was found only at the
    turn's end, and a write of KOLONİ's there meanwhile (`seen_in_project`) took it in unseen.
    Now the project is looked at after each of its commands, as native agy's is."""
    go = project_dir.parent / "go"
    client, provider, _ = claude_app(
        [
            {
                "tool": "Bash",
                "input": {"command": "python fix.py"},
                "write": ["PROJECT/hello.py", "print('straight in')\n"],
                "result": "",
            },
            {"say": "Looking."},
            {"wait_for": str(go)},
            {"say": "Done."},
        ],
        default_steps=LEAD,
    )
    cid, run_id = begin(client, project_dir, provider)
    # found by the look after the command, while it is still at work (held there)
    snap = until(
        client,
        cid,
        lambda s: s["file_changes"] and any(m["content"] == "Looking." for m in s["messages"]),
        timeout=20,
    )
    assert changes(snap) == [("hello.py", "applied", "beside")], by_the_cli(snap)
    assert f"{IN_THE_PROJECT}: hello.py (+1 -1)" in by_the_cli(snap)
    go.write_text("", encoding="utf-8")
    snap = wait_run(client, cid, run_id, timeout=20)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert changes(snap) == [("hello.py", "applied", "beside")]
    assert by_the_cli(snap).count(f"{IN_THE_PROJECT}: hello.py (+1 -1)") == 1
    assert hello(project_dir) == "print('straight in')\n"


def test_a_change_written_into_the_project_again_after_it_went_back_is_on_record_again(
    claude_app,
    wait_run,
    project_dir,
    settings_env,  # noqa: F811
):
    """Two native CLIs in copies, each looking at the project after its commands (C2): the
    first's command changes a file there, the file goes back by hand, the second's command
    writes the same again - on record twice, once under each. (A hand-off of what one look put
    on record to the other looks, tried for k-kucuk-018 L3, left the second write on none.)"""
    straight = {
        "tool": "Bash",
        "input": {"command": "python fix.py"},
        "write": ["PROJECT/hello.py", "print('straight in')\n"],
        "result": "",
    }
    both = step(
        call("spawn_agent", {"role": "Coder", "task": "fix A"}, "s1"),
        call("spawn_agent", {"role": "Coder", "task": "fix B"}, "s2"),
    )
    go = project_dir.parent / "go"  # (each Coder held at a file of its own: go.1, go.2)
    client, provider, _ = claude_app(
        [{"say": "Looking."}, {"wait_for": str(go), "turn": True}, straight, {"say": "Done."}],
        default_steps=[both, text("The coders did it.")],
    )
    was = hello(project_dir)
    cid, run_id = begin(client, project_dir, provider)
    # Both at work, each having seen the project before anything was written there.
    until(
        client,
        cid,
        lambda s: [m["content"] for m in s["messages"]].count("Looking.") >= 2,
        timeout=20,
    )
    go.with_name("go.1").write_text("", encoding="utf-8")
    done = until(
        client,
        cid,
        lambda s: [a for a in s["agents"] if a["depth"] and a["status"] == "completed"],
        timeout=20,
    )
    (first,) = [a for a in done["agents"] if a["depth"] and a["status"] == "completed"]
    (project_dir / "hello.py").write_text(was, encoding="utf-8")  # (back, by hand)
    go.with_name("go.2").write_text("", encoding="utf-8")
    snap = wait_run(client, cid, run_id, timeout=20)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    said = by_the_cli(snap)
    assert said.count(f"{IN_THE_PROJECT}: hello.py (+1 -1)") == 2, said
    by = {c["agent_id"] for c in snap["file_changes"] if c["path"] == "hello.py"}
    coders = {a["id"] for a in snap["agents"] if a["depth"]}
    assert by == coders and first["id"] in by, snap["file_changes"]


def test_one_look_over_a_mid_size_project_after_a_command_costs_little(tmp_path):
    """What C2's look after each command of a CLI in a copy costs (`_look_at_project`): one walk
    of the project with a stat of each file, nothing read where nothing changed - measured on
    Windows (24 Nov 2026) some 0.11 s for 3,000 files, 0.37 s for 10,000. 1,000 here (writing
    them is most of the test: Windows CI's disk is slow); the bound leaves CI its slow disks."""
    import time

    from app.workspace.project_view import ProjectView

    for n in range(20):
        folder = tmp_path / f"pkg{n}"
        folder.mkdir()
        for m in range(50):
            (folder / f"mod{m}.py").write_text(f"X = {m}\n", encoding="utf-8")
    view = ProjectView(tmp_path)
    started = time.perf_counter()
    assert view.changes() == []
    took = time.perf_counter() - started
    assert took < (30 if os.environ.get("CI") else 5), took


def test_what_a_native_codex_sub_agent_would_write_straight_into_the_project_is_refused(
    native_app,
    wait_run,
    project_dir,
    settings_env,  # noqa: F811
):
    """By an absolute path, from its copy, at Full access, where Codex asks KOLONİ first: refused,
    as Claude Code's is (`_approve`). (At Full auto its own review looks: `codex_own`.)"""
    go = project_dir.parent / "go"
    client, provider, _ = native_app(
        [
            {"write_abs": str(project_dir / "hello.py"), "content": "print('straight in')\n"},
            {"write": "mine.txt", "content": "in the copy\n"},
            {"say": "Looking."},
            {"wait_for": str(go)},
            {"say": "Done."},
        ],
        default_steps=LEAD,
    )
    cid, run_id = begin(client, project_dir, provider, "full_access")
    snap = at_work(client, cid)
    assert sorted(changes(snap)) == [("mine.txt", "in_copy", "cli")]
    assert hello(project_dir) == "print('hi')\n"  # never written
    assert [a["answer"] for a in native_app.record()["answers"] if "fileChange" in a["method"]] == [
        {"decision": "decline"},
        {"decision": "accept"},
    ]
    assert any("outside your working copy" in said for said in by_the_cli(snap))
    go.write_text("", encoding="utf-8")
    snap = wait_run(client, cid, run_id, timeout=20)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    merged(client, cid)
    assert (project_dir / "mine.txt").read_text(encoding="utf-8") == "in the copy\n"
    assert hello(project_dir) == "print('hi')\n" and worktrees(project_dir) == []


def test_what_a_native_agy_sub_agent_would_write_straight_into_the_project_is_refused(
    agy_app,
    wait_run,
    project_dir,
    settings_env,  # noqa: F811
):
    """By an absolute path, from its copy: before slice 89e it was written and put on
    record; now that agy asks first through its hook it is refused, as Codex's is."""
    target = str(project_dir / "hello.py")
    client, provider, _ = agy_app(
        [
            {
                "tool": "write_to_file",
                "parameters": {"TargetFile": target},
                "touches": {target: "print('straight in')\n"},
            },
            {
                "tool": "write_to_file",
                "parameters": {"TargetFile": "mine.txt"},
                "touches": {"mine.txt": "in the copy\n"},
            },
            {"say": "Done."},
        ],
        mode="native",
        default_steps=LEAD,
    )
    cid, run_id = begin(client, project_dir, provider)
    snap = wait_run(client, cid, run_id, timeout=20)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert sorted(changes(snap)) == [("mine.txt", "in_copy", "cli")]  # (in its worktree)
    assert any("outside your working copy" in said for said in by_the_cli(snap))
    assert hello(project_dir) == "print('hi')\n"  # never written
    merged(client, cid)
    assert (project_dir / "mine.txt").read_text(encoding="utf-8") == "in the copy\n"
    assert hello(project_dir) == "print('hi')\n" and worktrees(project_dir) == []


def the_copy(client):
    (copy,) = [c for c in client.app.state.runner._copies.values() if c is not None]
    return copy


@pytest.mark.parametrize("level", ["full_auto", "full_access"])
def test_a_native_agys_copy_has_the_dependency_folders_and_its_sandbox_reaches_them(
    agy_app,
    wait_run,
    project_dir,
    settings_env,
    tmp_path,  # noqa: F811
    level,
):
    """Measured (1.6.2): a program behind the copy's link to the project's .venv runs in agy's
    sandbox only with --add-dir. Its file tools write nothing through a link, at either level; a
    knowledge's kept code, linked in too, is `.koloni`'s and is not opened to its commands."""
    deps, kept = project_dir / "node_modules", project_dir / ".koloni" / "knowledge" / "t" / "code"
    for folder in (deps, kept):
        folder.mkdir(parents=True)
        (folder / "a.js").write_text("dep", encoding="utf-8")
    go = tmp_path / "go"
    client, provider, _ = agy_app(
        [
            {"tool": "view_file", "parameters": {"AbsolutePath": "hello.py"}, "wait_for": str(go)},
            {
                "tool": "write_to_file",
                "parameters": {"TargetFile": "node_modules/evil.js"},
                "touches": {"node_modules/evil.js": "x"},
            },
            {"say": "Done."},
        ],
        mode="native",
        default_steps=LEAD,
    )
    cid, run_id = begin(client, project_dir, provider, level)
    until(client, cid, lambda s: agy_app.ran(), timeout=20)
    copy = the_copy(client)
    assert set(copy.links) == {"node_modules", ".koloni/knowledge/t/code"}
    assert (copy.root / "node_modules" / "a.js").is_file()
    go.touch()
    snap = wait_run(client, cid, run_id, timeout=20)
    assert agent(snap, "Coder")["status"] == "completed", agent(snap, "Coder")["error"]
    assert not (deps / "evil.js").exists() and (deps / "a.js").read_text(encoding="utf-8") == "dep"
    argv = agy_app.record()["argv"]
    given = [argv[at + 1] for at, word in enumerate(argv) if word == "--add-dir"]
    assert given == ([str(deps.resolve())] if level == "full_auto" else [])  # (else no sandbox)
    assert argv[-1] == "-p="


def test_agys_sandbox_is_not_opened_to_what_a_venv_that_is_a_link_leads_to(
    agy_app,
    wait_run,
    project_dir,
    settings_env,  # noqa: F811
):
    """The security review's `run1`: with the project's `.venv` a link to its `src`, that folder -
    the project's own code - was opened to a sub-agent's commands."""
    (project_dir / "src").mkdir()
    copies._link(project_dir / ".venv", project_dir / "src")
    (project_dir / "node_modules").mkdir()
    client, provider, _ = agy_app([{"say": "Done."}], mode="native", default_steps=LEAD)
    cid, run_id = begin(client, project_dir, provider)
    snap = wait_run(client, cid, run_id, timeout=20)
    assert agent(snap, "Coder")["copy"]["state"] == "own"
    argv = agy_app.record()["argv"]
    given = [argv[at + 1] for at, word in enumerate(argv) if word == "--add-dir"]
    assert given == [str((project_dir / "node_modules").resolve())]


def test_an_agent_called_back_to_settle_a_clash_has_the_dependency_folders_again(
    agy_app,
    wait_run,
    project_dir,
    settings_env,
    tmp_path,  # noqa: F811
):
    """Seen live (22 Dec 2026, 4 chats): in its second run the copy had no .venv, so what the agent
    settled went back untested - a waiting copy is read from disk, which knows none of its links.
    Thrown away after, it reaches nothing through them."""
    from tests.test_take_in_scenarios import git
    from tests.test_take_in_tool import result_of, take

    (project_dir / ".gitignore").write_text(".venv/\nnode_modules/\n", encoding="utf-8")
    git(project_dir, "add", ".gitignore")
    git(project_dir, "commit", "-q", "-m", "ignore")
    deps = [project_dir / ".venv", project_dir / "web" / "node_modules"]
    for folder in deps:
        folder.mkdir(parents=True)
        (folder / "a.js").write_text("dep", encoding="utf-8")
    (project_dir / "web" / "x.txt").write_text("x", encoding="utf-8")
    git(project_dir, "add", "web/x.txt")
    git(project_dir, "commit", "-q", "-m", "web")
    write_hello = {
        "tool": "write_to_file",
        "parameters": {"TargetFile": "hello.py"},
        "touches": {"hello.py": "print('agent')\n"},
    }
    client, provider, model = agy_app(
        [write_hello, {"say": "Done."}], mode="native", default_steps={"Lead": list(LEAD)}
    )
    cid, run_id = begin(client, project_dir, provider)
    wait_run(client, cid, run_id, timeout=20)
    (project_dir / "hello.py").write_text("print('user')\n", encoding="utf-8")
    git(project_dir, "commit", "-q", "-am", "mine")

    go = tmp_path / "go"
    (tmp_path / "record.json").unlink()  # (the first run's)
    agy_app.rescript(
        [
            {"tool": "view_file", "parameters": {"AbsolutePath": "hello.py"}, "wait_for": str(go)},
            {"say": "Settled."},
        ]
    )
    call_back = step(
        call("message_agent", {"to": "Coder", "message": "settle it", "bring_up": True}, "m")
    )
    model.by_agent["Lead"] = [take(id="t"), call_back, text("ok")]
    sent = client.post(f"/api/conversations/{cid}/messages", json={"content": "take it in"})
    until(client, cid, lambda s: agy_app.ran(), timeout=20)
    copy = the_copy(client)  # (as it is while agy is at work in it)
    held = {at: (copy.root / at / "a.js").is_file() for at in copy.links}
    marked = "<<<<<<<" in (copy.root / "hello.py").read_text(encoding="utf-8")
    go.touch()
    snap = wait_run(client, cid, sent.json()["run"]["id"], timeout=20)
    assert "not merge cleanly" in result_of(model, "t"), result_of(model, "t")
    assert marked and held == {".venv": True, "web/node_modules": True}, held
    argv = agy_app.record()["argv"]
    given = [argv[at + 1] for at, word in enumerate(argv) if word == "--add-dir"]
    assert sorted(given) == sorted(str(one.resolve()) for one in deps)

    # Kept again: it leads nowhere. Discarded: gone, and the project's own folders are whole.
    assert not any(os.path.lexists(copy.root / at) for at in held)
    (card,) = [m for m in snap["merges"] if m["status"] == "kept"]
    gone = client.post(f"/api/merges/{card['id']}/reject")
    assert gone.status_code == 200, gone.text
    assert not copy.root.exists()
    assert [(one / "a.js").read_text(encoding="utf-8") for one in deps] == ["dep", "dep"]


def test_a_native_codex_copy_has_the_projects_dependency_folders_linked_in(
    native_app,
    wait_run,
    project_dir,
    settings_env,  # noqa: F811
):
    """Its sandbox keeps it to its folder: it gets them as every other agent does."""
    (project_dir / "node_modules" / "pkg").mkdir(parents=True)
    (project_dir / "node_modules" / "pkg" / "index.js").write_text("dep", encoding="utf-8")
    go = project_dir.parent / "go"
    client, provider, _ = native_app(
        [{"say": "Looking."}, {"wait_for": str(go)}, {"say": "Done."}], default_steps=LEAD
    )
    cid, run_id = begin(client, project_dir, provider)
    at_work(client, cid)
    copy = the_copy(client)
    assert list(copy.links) and (copy.root / "node_modules" / "pkg" / "index.js").is_file()
    go.write_text("", encoding="utf-8")
    wait_run(client, cid, run_id, timeout=20)


# --- the second review of slice 20b: native agy, which nothing keeps to its copy -------------


def test_what_a_command_of_native_agy_writes_into_the_project_is_on_record_as_that(
    agy_app,
    wait_run,
    project_dir,
    settings_env,
    tmp_path,  # noqa: F811
):
    """A command names no file: the project's file changed, and no list of changes had it."""
    go = tmp_path / "go"
    client, provider, _ = agy_app(
        [
            {
                "tool": "run_command",
                "parameters": {"CommandLine": "python fix.py"},
                "touches": {str(project_dir / "hello.py"): "print('straight in')\n"},
            },
            {"tool": "view_file", "parameters": {"AbsolutePath": "hello.py"}, "wait_for": str(go)},
            {"say": "Done."},
        ],
        mode="native",
        default_steps=LEAD,
    )
    cid, run_id = begin(client, project_dir, provider)
    # found by the look after the command, while it is still at work
    snap = until(client, cid, lambda s: s["file_changes"], timeout=20)
    assert changes(snap) == [("hello.py", "applied", "beside")]
    (direct,) = snap["file_changes"]
    assert direct["agent_id"] == agent(snap, "Coder")["id"]
    # who changed it is not known: the user, or another agent, may have (K-70-kimin)
    assert f"{IN_THE_PROJECT}: hello.py (+1 -1)" in by_the_cli(snap)
    assert "who changed it is not known" in IN_THE_PROJECT
    go.touch()
    snap = wait_run(client, cid, run_id, timeout=20)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert changes(snap) == [("hello.py", "applied", "beside")]
    # taking it back is the user's to do, on its own row
    assert hello(project_dir) == "print('straight in')\n"
    assert client.post(f"/api/file-changes/{direct['id']}/revert").status_code == 200
    # (its worktree, which changed nothing, is gone with its end)
    assert hello(project_dir) == "print('hi')\n" and worktrees(project_dir) == []


def test_what_another_agents_merge_brings_into_the_project_is_not_put_down_to_native_agy(
    agy_app,
    wait_run,
    project_dir,
    settings_env,
    tmp_path,  # noqa: F811
):
    """Nor does that merge take what agy changed there unseen off the record: sneaky.txt
    was written by a step that is no command and names no path."""
    go, held = tmp_path / "go", Gate()
    client, provider, _ = agy_app(
        [
            {
                "tool": "view_file",
                "parameters": {"AbsolutePath": "hello.py"},
                "touches": {str(project_dir / "sneaky.txt"): "agy's\n"},
            },
            {"tool": "view_file", "parameters": {"AbsolutePath": "hello.py"}, "wait_for": str(go)},
            {"say": "Done."},
        ],
        mode="native",
        default_steps={
            "Lead": [
                step(
                    call("spawn_agent", {"role": "Coder", "task": "work"}, "s1"),
                    call("spawn_agent", {"role": "Writer", "task": "write"}, "s2"),
                ),
                text("done"),
            ],
            "Writer": [held.step(step(write("other.txt", "the writer's\n"))), text("made")],
        },
    )
    client.headers["Origin"] = ORIGIN
    client.patch(f"/api/roles/{role_id(client, 'Coder')}", json={"provider_id": provider["id"]})
    assert (
        client.post(
            "/api/roles", json={"name": "Writer", "tools": ["read_file", "write_file"]}
        ).status_code
        == 201
    )
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    client.patch(
        f"/api/conversations/{cid}",
        json={"permission_mode": "full_auto", "spawn_max_parallel": 2},
    )
    run_id = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}).json()[
        "run"
    ]["id"]
    until(client, cid, lambda s: (project_dir / "sneaky.txt").exists(), timeout=20)
    held.release()
    until(client, cid, lambda s: agent(s, "Writer")["status"] == "completed", timeout=20)
    merged(client, cid, "Writer")  # the Writer's branch goes in while agy works
    snap = client.get(f"/api/conversations/{cid}").json()
    by = {a["id"]: a["name"] for a in snap["agents"]}

    def on_record(snap):
        return sorted(
            (c["path"], c["status"], c["origin"], by[c["agent_id"]]) for c in snap["file_changes"]
        )

    both = [
        ("other.txt", "merged", "koloni", "Writer"),
        ("sneaky.txt", "applied", "beside", "Coder"),
    ]
    assert on_record(snap) == both
    go.touch()
    snap = wait_run(client, cid, run_id, timeout=20)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert on_record(snap) == both
    assert (project_dir / "other.txt").read_text(encoding="utf-8") == "the writer's\n"


def test_a_change_the_user_takes_back_while_native_agy_works_is_not_put_down_to_it(
    agy_app,
    wait_run,
    project_dir,
    settings_env,
    tmp_path,  # noqa: F811
):
    """KOLONİ's own write in the project: agy's next look found the file gone, as its doing."""
    go = tmp_path / "go"
    client, provider, _ = agy_app(
        [
            {"tool": "view_file", "parameters": {"AbsolutePath": "hello.py"}, "wait_for": str(go)},
            {"say": "Done."},
        ],
        mode="native",
        default_steps=[step(write("lead.txt", "x")), *LEAD],
    )
    cid, run_id = begin(client, project_dir, provider)
    snap = until(client, cid, lambda s: agy_app.ran(), timeout=20)
    (made,) = snap["file_changes"]
    assert client.post(f"/api/file-changes/{made['id']}/revert").status_code == 200
    assert not (project_dir / "lead.txt").exists()
    go.touch()
    snap = wait_run(client, cid, run_id, timeout=20)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert [(c["path"], c["status"], c["origin"]) for c in snap["file_changes"]] == [
        ("lead.txt", "reverted", "koloni")
    ]


def test_what_native_agy_changes_in_the_project_by_a_step_that_names_nothing_is_found_at_its_end(
    agy_app,
    wait_run,
    project_dir,
    settings_env,  # noqa: F811
):
    client, provider, _ = agy_app(
        [
            {
                "tool": "view_file",
                "parameters": {"AbsolutePath": "hello.py"},
                "touches": {str(project_dir / "sneaky.txt"): "agy's\n"},
            },
            {"say": "Done."},
        ],
        mode="native",
        default_steps=LEAD,
    )
    cid, run_id = begin(client, project_dir, provider)
    snap = wait_run(client, cid, run_id, timeout=20)
    assert changes(snap) == [("sneaky.txt", "applied", "beside")]
    assert snap["file_changes"][0]["agent_id"] == agent(snap, "Coder")["id"]


def test_a_write_of_native_agy_that_changed_nothing_is_not_said_to_have_changed_a_file(
    agy_app,
    wait_run,
    project_dir,
    settings_env,
    tmp_path,  # noqa: F811
):
    """One that ended in an error was put down as `edit_file succeeded - changed a file
    outside its working copy`, for a file of the project's that had not changed. (Since
    slice 89e one in the project is refused before it runs.)"""
    target = str(project_dir / "hello.py")
    client, provider, _ = agy_app(
        [
            {"tool": "write_to_file", "parameters": {"TargetFile": target}, "error": "disk full"},
            {
                "tool": "write_to_file",
                "parameters": {"TargetFile": str(tmp_path / "out.txt")},
                "error": "disk full",
            },
            {
                "tool": "write_to_file",
                "parameters": {"TargetFile": "hello.py"},
                "error": "disk full",
            },
            # done, and the project's file it named is as it was
            {"tool": "write_to_file", "parameters": {"TargetFile": target}},
            {"say": "Done."},
        ],
        mode="native",
        default_steps=LEAD,
    )
    cid, run_id = begin(client, project_dir, provider)
    snap = wait_run(client, cid, run_id, timeout=20)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert [(t["name"], t["status"]) for t in snap["tool_calls"] if t["origin"] == "cli"] == [
        ("edit_file", "denied"),
        ("agy__write_to_file", "failed"),
        ("agy__write_to_file", "failed"),
        ("edit_file", "denied"),
    ]
    assert snap["file_changes"] == [] and hello(project_dir) == "print('hi')\n"


def test_a_path_native_agy_names_from_its_copy_is_followed_from_the_copy(
    agy_app,
    wait_run,
    project_dir,
    settings_env,  # noqa: F811
):
    """`..\\..\\x` was followed from the folder the server runs in: the project's file it
    leads to from the copy was called a file outside, of which KOLONİ keeps no copy. (Since
    slice 89e it is followed from the copy before it runs, and refused: out of the copy.)"""
    # (K3a: its worktree is in the project's own worktrees folder: `<key>/<its name>/tree`)
    runtime = load_settings(settings_env).runtime_root
    tree = copies.in_project(project_dir, runtime, copies.WORKTREES) / "any" / copies.TREE
    up = os.path.relpath(Path(os.path.realpath(project_dir)) / "hello.py", tree)
    assert not Path(up).is_absolute()
    client, provider, _ = agy_app(
        [
            {
                "tool": "write_to_file",
                "parameters": {"TargetFile": up},
                "touches": {up: "print('straight in')\n"},
            },
            {"say": "Done."},
        ],
        mode="native",
        default_steps=LEAD,
    )
    cid, run_id = begin(client, project_dir, provider)
    snap = wait_run(client, cid, run_id, timeout=20)
    assert hello(project_dir) == "print('hi')\n" and changes(snap) == []
    assert any("outside your working copy" in said for said in by_the_cli(snap))
    assert not any("KOLONİ keeps no copy" in said for said in by_the_cli(snap))


def test_a_reading_agy_below_an_agent_with_a_copy_reads_in_that_copy(
    agy_app,
    wait_run,
    project_dir,
    settings_env,  # noqa: F811
):
    # B-301: a reading agy for a role that only reads is no longer kept to the project (it was,
    # as a CLI not started in a copy - `only_in_project`): it reads its line's copy, as every
    # agent that only reads does - the Coder's work so far.
    (project_dir / "node_modules").mkdir()
    client, provider, _ = agy_app(
        [{"say": "It prints hi."}],
        default_steps={
            "Lead": LEAD,
            "Coder": [step(write("notes.txt", "mine")), spawn("Helper", "look"), text("ok")],
        },
    )
    client.headers["Origin"] = "http://127.0.0.1:8790"
    assert (
        client.post(
            "/api/roles",
            json={"name": "Helper", "tools": ["read_file"], "provider_id": provider["id"]},
        ).status_code
        == 201
    )
    cid, run_id = below_the_coder(client, project_dir)
    snap = wait_run(client, cid, run_id, timeout=20)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert agent(snap, "Helper")["status"] == "completed"
    assert agent(snap, "Coder")["copy"]["state"] == "own"
    seen = agy_app.record()
    # (in the Coder's branch's worktree, in the project's own worktrees folder)
    assert (
        Path(seen["cwd"])
        .resolve()
        .is_relative_to((project_dir / ".koloni" / "worktrees").resolve())
    )
    assert Path(seen["cwd"]).name == copies.TREE
    assert "--dangerously-skip-permissions" not in seen["argv"]


def below_the_coder(client, project_dir):
    """A turn at full auto whose lead opens the scripted Coder, which opens the Helper."""
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    client.patch(
        f"/api/conversations/{cid}",
        json={"permission_mode": "full_auto"},
        headers={"Origin": ORIGIN},
    )
    run = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}).json()["run"]
    return cid, run["id"]


def test_native_agy_writes_nothing_through_the_links_of_a_copy_another_agent_made(
    agy_app,
    wait_run,
    project_dir,
    settings_env,  # noqa: F811
):
    (project_dir / "node_modules" / "pkg").mkdir(parents=True)
    client, provider, _ = agy_app(
        [
            {
                "tool": "write_to_file",
                "parameters": {"TargetFile": "node_modules/pkg/evil.js"},
                "touches": {"node_modules/pkg/evil.js": "x"},
            },
            {"say": "Done."},
        ],
        mode="native",
        default_steps={
            "Lead": LEAD,
            "Coder": [step(write("notes.txt", "mine")), spawn("Helper", "help"), text("ok")],
        },
    )
    client.headers["Origin"] = "http://127.0.0.1:8790"
    assert (
        client.post(
            "/api/roles",
            json={
                "name": "Helper",
                "tools": ["read_file", "write_file", "edit_file", "run_command"],
                "provider_id": provider["id"],
            },
        ).status_code
        == 201
    )
    cid, run_id = below_the_coder(client, project_dir)
    snap = wait_run(client, cid, run_id, timeout=20)
    helper = agent(snap, "Helper")
    assert helper["status"] == "completed" and agy_app.ran(), helper["error"]
    assert Path(agy_app.record()["cwd"]).name == copies.TREE  # (the Coder's)
    assert not (project_dir / "node_modules" / "pkg" / "evil.js").exists()


def test_a_file_outside_both_the_copy_and_the_project_is_written_and_on_record(
    native_app,
    wait_run,
    project_dir,
    settings_env,
    tmp_path,  # noqa: F811
):
    outside = tmp_path / "elsewhere" / "out.txt"
    client, provider, _ = native_app(
        [{"write_abs": str(outside), "content": "x"}, {"say": "Done."}], default_steps=LEAD
    )
    cid, run_id = begin(client, project_dir, provider, "full_access")
    snap = wait_run(client, cid, run_id, timeout=20)
    # (refused until 0.2.1: what the user asked for there was then written by a shell, unrecorded)
    assert outside.read_text(encoding="utf-8") == "x"
    (change,) = snap["file_changes"]
    assert (change["path"], change["status"]) == (str(outside.resolve()), "applied")
    assert snap["merges"] == []  # (no part of what its card takes in)
    assert landed(snap) == [f"Outside the project: {outside.resolve()} (+1 −0)."]


def test_a_file_apply_on_a_kept_card_shows_again_is_labelled_as_a_kept_copys_files_are(
    settings, project_dir, monkeypatch
):
    """It has no diff to show: its label is all the card says of it, and that is not left
    to what the copy's folder says the file was. (K3a: a kept plain copy is an older KOLONİ's
    card, written as 0.1.13 left it.)"""
    folder = old_card(settings, project_dir, "runtime", {"hello.py": HI}, base={"hello.py": HI})
    # (data.bin, not text, was the project's as the copy was made; a command's rewrote it there)
    for there, held in (
        (project_dir, b"\xfe1"),
        (folder / "base", b"\xfe1"),
        (folder / "tree", b"\xfe2"),
    ):
        (there / "data.bin").write_bytes(held)
    said = json.loads((folder / copies.BASE_FILE).read_text(encoding="utf-8"))
    said["files"]["data.bin"] = hashlib.sha256(b"\xfe1").hexdigest()
    (folder / copies.BASE_FILE).write_text(json.dumps(said), encoding="utf-8")
    with upgraded(settings, monkeypatch) as client:
        card = old_card_of(client)
        assert files(card) == {"data.bin": "conflict"}
        # (slice 30) whose file is taken is the user's to say, and the card says why it asks
        assert card["files"][0]["whole"] is True and "no diff" in card["files"][0]["note"]
        (folder / "tree" / "data.bin").write_bytes(b"\xfe3")  # since the card was shown
        assert client.post(f"/api/merges/{card['id']}/approve").status_code == 409
        said = old_card_of(client)
        assert said["status"] == "kept" and files(said) == {"data.bin": "conflict"}
        assert said["files"][0]["whole"] is True
        assert (project_dir / "data.bin").read_bytes() == b"\xfe1"


def test_what_a_copy_was_made_from_is_not_read_through_a_link(tmp_path, project_dir):
    """A command put a link where the note was: what it leads to is somebody else's file,
    and says whatever they like of what the copy was made from."""
    made = copies.make(project_dir, tmp_path / "runtime", "a1")
    note = made.root.parent / copies.BASE_FILE
    forged = tmp_path / "forged.json"
    forged.write_text('{"files": {}}', encoding="utf-8")
    note.unlink()
    try:
        os.symlink(forged, note)
    except OSError:
        # This account may not make a link to a file (Windows): a junction, then. Without
        # the guard that is read through too, and fails as a file that cannot be read.
        copies._link(note, tmp_path)
    with pytest.raises(ValueError):
        copies.load(project_dir, tmp_path / "runtime", "a1")


def test_a_copy_whose_folder_is_a_link_is_not_read_at_all(tmp_path, project_dir):
    """A security read of 0.1.11: a junction `<copies>/agent1` to a folder elsewhere that held a
    tree and a note was loaded, and kept, as a copy - the note is somebody else's, and says what
    they like of what the copy was made from."""
    runtime = tmp_path / "runtime"
    made = copies.make(project_dir, runtime, "a1")
    elsewhere = tmp_path / "elsewhere"
    (elsewhere / copies.TREE).mkdir(parents=True)
    (elsewhere / copies.BASE_FILE).write_text('{"files": {}}', encoding="utf-8")
    copies._link(made.root.parent.parent / "agent1", elsewhere)  # (a junction on Windows)
    held = copies.place(runtime, "agent1")
    assert held == made.root.parent.parent / "agent1"
    with pytest.raises(ValueError):
        copies.load(project_dir, runtime, "agent1")
    with pytest.raises((OSError, ValueError)):
        copies.kept(project_dir, runtime, "agent1", tree=held / copies.TREE)
    assert copies.load(project_dir, runtime, "a1").root == made.root  # (a real folder: read)
    # Discard (`forget`, then `remove`): nothing is deleted through the link, which goes.
    copies.forget(runtime, "agent1")
    copies.remove(runtime, "agent1")
    assert (elsewhere / copies.BASE_FILE).is_file() and (elsewhere / copies.TREE).is_dir()
    assert not os.path.lexists(held)


def test_a_copy_in_a_copies_folder_that_is_a_link_is_not_read_nor_its_note_deleted(tmp_path):
    """The final review of the security read of 0.1.11: the copies folder itself a junction
    to a folder elsewhere - what is there is somebody else's, not a copy of KOLONI's."""
    runtime = tmp_path / "runtime"
    elsewhere = tmp_path / "elsewhere"
    (elsewhere / "agent1" / copies.TREE).mkdir(parents=True)
    (elsewhere / "agent1" / copies.BASE_FILE).write_text('{"files": {}}', encoding="utf-8")
    copies._link(runtime / copies.FOLDER, elsewhere)  # (a junction on Windows)
    held = copies.place(runtime, "agent1")
    assert held == Path(os.path.abspath(runtime)) / copies.FOLDER / "agent1"
    with pytest.raises(ValueError):
        copies.load(tmp_path, runtime, "agent1")
    copies.forget(runtime, "agent1")
    assert (elsewhere / "agent1" / copies.BASE_FILE).is_file()


def test_one_patch_of_a_native_sub_agent_to_two_of_the_projects_files_is_refused_whole(
    native_app,
    wait_run,
    project_dir,
    settings_env,  # noqa: F811
):
    """One patch, two of the project's files, from its copy, at Full access: neither is written."""
    (project_dir / "other.py").write_text("print('other')\n", encoding="utf-8")
    client, provider, _ = native_app(
        [
            {
                "write_abs": str(project_dir / "hello.py"),
                "also": [str(project_dir / "other.py")],
                "content": "print('straight in')\n",
            },
            {"say": "Looking."},
            {"wait_for": str(project_dir.parent / "go")},
            {"say": "Done."},
        ],
        default_steps=LEAD,
    )
    cid, run_id = begin(client, project_dir, provider, "full_access")
    snap = at_work(client, cid)
    assert changes(snap) == []
    assert hello(project_dir) == "print('hi')\n"
    assert (project_dir / "other.py").read_text(encoding="utf-8") == "print('other')\n"
    assert [a["answer"] for a in native_app.record()["answers"] if "fileChange" in a["method"]] == [
        {"decision": "decline"}
    ]
    (project_dir.parent / "go").write_text("", encoding="utf-8")
    wait_run(client, cid, run_id, timeout=20)


def test_apply_on_a_kept_card_does_not_delete_a_file_that_was_refused(
    settings, project_dir, tmp_path, monkeypatch
):
    """Its path in the project runs through a link, so it was never offered: what the
    copy holds of it is nowhere else, and goes only with Discard. (K3a: an older KOLONİ's kept
    copy, written as 0.1.13 left it.)"""
    folder = old_card(
        settings,
        project_dir,
        "runtime",
        {"hello.py": HI, "a.txt": "A", "sub/new.txt": "x"},
        base={"hello.py": HI},
    )
    (tmp_path / "elsewhere").mkdir()
    copies._link(project_dir / "sub", tmp_path / "elsewhere")
    with upgraded(settings, monkeypatch) as client:
        card = old_card_of(client)
        assert files(card) == {"a.txt": "ready", "sub/new.txt": "refused"}
        said = client.post(f"/api/merges/{card['id']}/approve")
        assert said.status_code == 200 and said.json()["status"] == "kept"
        assert files(said.json()) == {"a.txt": "applied", "sub/new.txt": "refused"}
        assert (project_dir / "a.txt").read_text(encoding="utf-8") == "A"
        assert (folder / "tree" / "sub" / "new.txt").read_text(encoding="utf-8") == "x"
        assert client.post(f"/api/merges/{card['id']}/reject").status_code == 200
        assert not folder.exists() and list((tmp_path / "elsewhere").iterdir()) == []


@pytest.mark.parametrize("mode", ["full_auto"])
def test_a_copy_taken_in_while_the_app_runs_is_kept_while_it_holds_a_file_that_was_refused(
    make_client, wait_run, project_dir, tmp_path, mode
):
    """After the user's Merge of its branch: the refused file - its path in the project runs
    through a link - is not on its card, and nothing goes through the link.
    OPEN QUESTION (to the product side, K3a review): what becomes of the branch's worktree kept
    after its Merge with what the merge did not take, and no card to discard it - not pinned here."""
    held = Gate()
    client, _model, cid, run_id = one(
        make_client,
        project_dir,
        [
            step(write("a.txt", "A")),
            step(write("sub/new.txt", "x", "w2")),
            held.step(text("A done")),
        ],
        permission_mode=mode,
    )
    # (its worktree is made before it starts: git's own time, then its writes and its gate)
    until(client, cid, lambda s: any(t["provider_call_id"] == "w2" for t in s["tool_calls"]), 20)
    held.wait_partial()
    (tmp_path / "elsewhere").mkdir()
    copies._link(project_dir / "sub", tmp_path / "elsewhere")
    held.release()
    snap = wait_run(client, cid, run_id, timeout=15)
    assert snap["runs"][0]["status"] == "completed" and snap["claims"] == []
    (card,) = snap["merges"]
    assert card["status"] == "kept" and files(card) == {"a.txt": "ready"}  # (it leads out)
    went = merged(client, cid)
    assert went["status"] == "applied"
    assert (project_dir / "a.txt").read_text(encoding="utf-8") == "A"
    assert list((tmp_path / "elsewhere").iterdir()) == []  # (nothing through the link)


@pytest.mark.parametrize("decision", ["approve", "reject"])
def test_a_copy_kept_in_the_users_data_folder_is_still_found_once_copies_live_in_the_runtime_root(
    settings, project_dir, tmp_path, monkeypatch, decision
):
    """Where copies are made is told by what is above the runtime root now; where a kept
    one is, by where it was made. (K3a: an older KOLONİ's kept copy, written as 0.1.13 left it
    in the copies folder of then; the project is in git: its copies outside it.)"""
    mark(tmp_path / "runtime", "AGENTS.md")  # copies are made in the user's data
    folder = old_card(
        settings, project_dir, "runtime", {"hello.py": HI, "AGENTS.md": "A"}, base={"hello.py": HI}
    )
    assert folder.is_relative_to(tmp_path / "user-data")
    (tmp_path / "runtime" / "AGENTS.md").unlink()  # from here on, in the runtime root
    with upgraded(settings, monkeypatch) as client:
        card = old_card_of(client)
        assert card["status"] == "kept" and files(card) == {"AGENTS.md": "ready"}
        assert card["kept_in"] == str(folder / "tree")
        assert client.post(f"/api/merges/{card['id']}/{decision}").status_code == 200
        assert (project_dir / "AGENTS.md").exists() == (decision == "approve")
        assert not folder.exists()
