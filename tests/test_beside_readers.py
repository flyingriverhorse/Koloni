"""G163 (live, 23 Dec 2026): a Reviewer on Codex run Native read the project, in its read-only
sandbox, with no copy; the user saved a line into README.md meanwhile. KOLONİ put it on record as
the Reviewer's ("wrote 1"), and the Orchestrator took the user's uncommitted line back out, 2 of 6
times. What changes in the project beside a CLI started with no write tool of its own is not known
to be its (`cards._no_own_writes`)."""

import asyncio
from datetime import timedelta
from types import SimpleNamespace
from typing import Any, cast

import pytest
from sqlalchemy import select

from app.agent import own_stage, waiting
from app.agent.observe_mixin import ObserveMixin
from app.agent.words import IN_THE_PROJECT
from app.checked import ledger
from app.db.models import Agent, BacklogTask, Conversation, FileChange, Message, Project, Run, now
from app.llm.told_changes import BESIDE
from app.teams import handoff, record
from app.todo import stories
from tests.test_chat_flow import text
from tests.test_claude_native import claude_app  # noqa: F401  (a fixture)
from tests.test_copy_guards import by_the_cli
from tests.test_git_view import run
from tests.test_native_agent import native_app, start  # noqa: F401  (a fixture)
from tests.test_native_copies import changes
from tests.test_parallel import until
from tests.test_read_only_roles_scenarios import clis, on  # noqa: F401  (a fixture)
from tests.test_spawn import begin, call, reads_only, role_id, spawn, step
from tests.test_take_in_scenarios import needs_git

MINE = "My own line.\n"


def held(go, cli=""):
    waits = {"wait_for": str(go)}
    if cli == "agy":  # (its stand-in waits as a tool of its own ends)
        waits |= {"tool": "list_dir", "parameters": {"DirectoryPath": "."}, "output": "README.md"}
    return [{"say": "Looking."}, waits, {"say": "Found nothing."}]


def at_work(client, cid):
    """Once the CLI said it looks: it is held there until its `go` is made. (agy's message ends in a
    line break while it is written.)"""
    looking = lambda s: any(m["content"].strip() == "Looking." for m in s["messages"])  # noqa: E731
    return until(client, cid, looking, timeout=20)


@pytest.fixture
def opened(clis, claude_app):  # noqa: F811
    """An app whose scripted Orchestrator opens `role` on `cli`, which runs `script`: the client
    and the Orchestrator's model."""

    def make(cli, role, script, commands=True):
        lead = [spawn(role, "look at it", "r0"), text("done")]
        if cli == "Claude Code":
            client, provider, model = claude_app(script, default_steps=lead)
            client.headers["Origin"] = "http://127.0.0.1:8790"
            providers = {cli: provider}
        else:
            client, providers = clis(lead, **{cli.lower(): script})
            model = client.app.state.runner.providers.override
        on(client, providers, cli, role)
        if not commands:
            tools = {"tools": reads_only(client, role)}
            assert client.patch(f"/api/roles/{role_id(client, role)}", json=tools).is_success
        return client, model

    return make


@pytest.mark.parametrize(
    ("cli", "commands"),
    [
        ("Codex", True),  # (its shell, in its read-only sandbox)
        ("Codex", False),
        ("Copilot", True),  # (no sandbox holds its commands: it or someone else)
        ("Copilot", False),
        ("Claude Code", True),
        ("Claude Code", False),
        ("agy", False),
    ],
)
def test_what_the_user_saves_while_a_reviewer_reads_the_project_is_not_the_reviewers(
    opened, wait_run, project_dir, cli, commands
):
    go = project_dir.parent / "go"
    client, _model = opened(cli, "Reviewer", held(go, cli), commands)
    (project_dir / ".env").write_text("KEY=old-value-1\n", encoding="utf-8")
    cid, run_id = begin(client, project_dir)
    at_work(client, cid)
    (project_dir / "README.md").write_text(MINE, encoding="utf-8")
    (project_dir / ".env").write_text("KEY=new-value-2\n", encoding="utf-8")
    go.write_text("", encoding="utf-8")
    snap = wait_run(client, cid, run_id, timeout=60)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    # on record, as nobody's
    assert changes(snap) == [("README.md", "applied", "beside")], by_the_cli(snap)
    assert any(said.startswith(f"{IN_THE_PROJECT}: README.md") for said in by_the_cli(snap))
    assert "value-1" not in str(snap) and "value-2" not in str(snap)
    # what the Orchestrator reads
    (report,) = [t["result"] for t in snap["tool_calls"] if t["name"] == "spawn_agent"]
    assert ledger.DID_BESIDE.format(files='"README.md"') in report, report
    assert "wrote 1" not in report and ledger.DID_SEEN.split("{")[0] not in report, report
    (line,) = [m["content"] for m in snap["messages"] if m["role"] == "landed"]
    assert line == "Changed in the project meanwhile, by whom is not known: README.md (+1 −0)."
    # nobody is named beside the file, nor is it counted as an agent's
    with client.app.state.session_factory() as session:
        pid = snap["conversation"]["project_id"]
        assert handoff.last_on(session, pid, ["README.md"]) == {}
        assert handoff.on_file(session, pid, "README.md") is None
        rows = record.rows(session, now() - timedelta(hours=1))
        assert rows and not any(one["changes"]["taken"] for one in rows), rows
    assert (project_dir / "README.md").read_text(encoding="utf-8") == MINE


def test_a_document_the_user_saves_beside_a_read_only_codex_is_no_output_of_its(
    opened, wait_run, project_dir
):
    go = project_dir.parent / "go"
    script = [*held(go)[:2], {"run": "git status", "output": "clean"}, {"say": "Done."}]
    client, _model = opened("Codex", "Reviewer", script)
    cid, run_id = begin(client, project_dir)
    at_work(client, cid)
    (project_dir / "plan.pdf").write_bytes(b"%PDF-1.4 \xff\xfe\x00")
    go.write_text("", encoding="utf-8")
    snap = wait_run(client, cid, run_id, timeout=60)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert client.get(f"/api/conversations/{cid}/views").json() == [], snap["file_changes"]


def test_what_the_orchestrator_writes_beside_a_reviewer_stays_the_orchestrators(
    opened, wait_run, project_dir
):
    """ "While it reads, add firstWord yourself": the Reviewer's look finds nothing of nobody's."""
    go = project_dir.parent / "go"

    async def writes(_on_delta):
        looking = select(Message.id).where(Message.content == "Looking.")
        while True:
            with client.app.state.session_factory() as session:
                if session.scalar(looking):
                    break
            await asyncio.sleep(0.02)
        return step(call("write_file", {"path": "made.py", "content": "x = 1\n"}, "w0"))

    async def lets_go(_on_delta):
        go.write_text("", encoding="utf-8")
        return text("done")

    client, model = opened("Codex", "Reviewer", held(go))
    model.steps = [
        step(call("spawn_agent", {"role": "Reviewer", "task": "look", "background": True}, "r0")),
        writes,
        lets_go,
        text("it found nothing"),
    ]
    cid, run_id = begin(client, project_dir)
    snap = wait_run(client, cid, run_id, timeout=60)
    assert changes(snap) == [("made.py", "applied", "koloni")], by_the_cli(snap)
    with client.app.state.session_factory() as session:
        assert ledger.not_known_whose(session, run_id) == set()


def test_a_save_beside_a_cli_that_writes_in_the_project_itself_is_said_only_seen(
    opened, wait_run, project_dir
):
    """No git here, so a Coder works in the project itself and can write there: a change it did not
    say is its or the user's, and its opener reads so."""
    go = project_dir.parent / "go"
    client, _model = opened("Codex", "Coder", [{"write": "a.py", "content": "x = 1\n"}, *held(go)])
    cid, run_id = begin(client, project_dir)
    at_work(client, cid)
    (project_dir / "README.md").write_text(MINE, encoding="utf-8")
    go.write_text("", encoding="utf-8")
    snap = wait_run(client, cid, run_id, timeout=60)
    (report,) = [t["result"] for t in snap["tool_calls"] if t["name"] == "spawn_agent"]
    assert 'wrote 1 ("a.py")' in report, report
    # (what it said it wrote, to the letter, is its own: `cli_told`)
    assert ledger.DID_SEEN.format(files='"README.md"') in report, report


def test_a_change_beside_an_orchestrator_with_no_write_tool_is_not_its_own_to_stage(monkeypatch):
    row = ("modify", "b", "a", "was", "is", BESIDE)
    monkeypatch.setattr(own_stage.waiting, "own_texts", lambda *_: [row])
    monkeypatch.setattr(own_stage, "_since", lambda _root, _path, rows: (rows, None))
    assert own_stage.watched(None, "c", None, "README.md")


def test_who_holds_a_file_is_not_told_that_a_cli_beside_it_changed_it():
    sent = []
    runner = SimpleNamespace(
        claims=SimpleNamespace(holder=lambda *_: "coder"),
        _line=lambda _ctx: [],
        _ctxs={"coder": "its ctx"},
        _send=lambda _ctx, _to, said, **more: sent.append((said, more["koloni"])),
        _name_of=lambda _id: "Coder",
    )
    ctx = SimpleNamespace(folder=".", agent_id="reviewer", name="Reviewer")
    said = ObserveMixin._changed_under(cast(Any, runner), cast(Any, ctx), "README.md")
    assert said == "; changed while Coder held it"
    ((told, by_koloni),) = sent
    assert "Reviewer" not in told and "by whom is not known" in told and by_koloni


def report_of(snap):
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    (report,) = [t["result"] for t in snap["tool_calls"] if t["name"] == "spawn_agent"]
    return report


def test_a_write_outside_the_project_is_not_said_only_seen_in_it(
    opened, wait_run, project_dir, tmp_path
):
    """On record before the CLI made it, by its full path: no look of KOLONİ's found it."""
    (tmp_path / "away").mkdir()
    note = str(tmp_path / "away" / "note.txt")
    write = {
        "tool": "Write",
        "input": {"file_path": note, "content": "x\n"},
        "write": [note, "x\n"],
    }
    client, _model = opened("Claude Code", "Coder", [write, {"say": "Done."}])
    cid, run_id = begin(client, project_dir)
    snap = wait_run(client, cid, run_id, timeout=60)
    assert [one["path"] for one in snap["file_changes"]] == [note]
    report = report_of(snap)
    assert "wrote 1" in report and "only saw" not in report, report
    with client.app.state.session_factory() as session:
        assert ledger.ONLY_SEEN not in (ledger.of_turn(session, run_id) or "")


def test_what_a_reviewers_own_command_may_have_changed_is_not_said_to_be_none_of_its(
    opened, wait_run, project_dir
):
    formats = {
        "tool": "Bash",
        "input": {"command": "ruff format hello.py"},
        "write": ["hello.py", "print('formatted')\n"],
        "result": "1 file reformatted",
    }
    client, _model = opened("Claude Code", "Reviewer", [formats, {"say": "I formatted it."}])
    cid, run_id = begin(client, project_dir)
    snap = wait_run(client, cid, run_id, timeout=60)
    assert changes(snap) == [("hello.py", "applied", "beside")], by_the_cli(snap)
    report = report_of(snap)
    assert ledger.DID_BY_COMMAND.format(files='"hello.py"') in report, report
    assert "do not undo it" not in report and "wrote 0" not in report, report


def test_what_agy_reading_only_says_it_wrote_is_its_own(opened, wait_run, project_dir):
    """The user's own agy settings let it through: the step that ended names the file."""
    write = {
        "tool": "write_to_file",
        "parameters": {"TargetFile": "hello.py"},
        "touches": {"hello.py": "print('changed')\n"},
        "output": "ok",
    }
    client, _model = opened("agy", "Reviewer", [write, {"say": "Done."}], False)
    cid, run_id = begin(client, project_dir)
    snap = wait_run(client, cid, run_id, timeout=60)
    assert changes(snap) == [("hello.py", "applied", "cli")], by_the_cli(snap)
    report = report_of(snap)
    # (Not matched to the letter, so it can hold the user's save: named apart, off the agent's words.)
    assert "\n\n" + ledger.DID_SEEN.format(files='"hello.py"') in report, report
    assert "wrote" not in report.split("KOLONİ only saw")[0], report


@needs_git
def test_what_the_user_saves_beside_a_native_orchestrator_is_told_with_care(
    native_app,  # noqa: F811
    wait_run,
    project_dir,
):
    run(project_dir, "init", "-q", "-b", "main")
    run(project_dir, "config", "user.email", "me@example.com")
    run(project_dir, "config", "user.name", "Me")
    run(project_dir, "add", "-A")
    run(project_dir, "commit", "-qm", "x")
    go = project_dir.parent / "go"
    client, provider, _ = native_app([{"write": "a.py", "content": "x = 1\n"}, *held(go)])
    cid, run_id = start(client, project_dir, provider)
    at_work(client, cid)
    (project_dir / "README.md").write_text(MINE, encoding="utf-8")
    go.write_text("", encoding="utf-8")
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
    factory = client.app.state.session_factory
    with factory() as session:
        told = ledger.of_turn(session, run_id)
    # (what it said it wrote, to the letter, is its own)
    assert f'"a.py" (+1 -0), "README.md" (+1 -0{ledger.ONLY_SEEN})' in told, told
    run(project_dir, "add", "-A")
    staged = waiting.not_yours(factory, cid, project_dir, ["a.py", "README.md"])
    assert staged == [("README.md", "unsure")]


@pytest.mark.parametrize("origin", [BESIDE, "cli_told"])
def test_a_storys_notebook_names_only_the_files_its_turn_changed(make_client, origin):
    """The turn's lists of its own files (`told_changes.on_record`): not one changed beside it."""
    client, _ = make_client([])
    with client.app.state.session_factory() as session:
        project = Project(name="p", root_path="p")
        session.add(project)
        session.flush()
        chat = Conversation(project_id=project.id)
        task = BacklogTask(
            project_id=project.id, title="Greet", status="done", position=1, created_by="user"
        )
        session.add_all([task, chat])
        session.flush()
        turn = Run(conversation_id=chat.id, status="completed")
        session.add(turn)
        session.flush()
        lead = Agent(run_id=turn.id, role_name="Lead", tools=[])
        session.add(lead)
        session.flush()
        session.add(
            FileChange(
                run_id=turn.id,
                agent_id=lead.id,
                path="README.md",
                kind="modify",
                after_content="x",
                after_sha="x",
                status="applied",
                origin=origin,
            )
        )
        session.flush()
        stories.turn_notes(session, turn, task, "")
        notes = str(stories.notebook_text(task, None))
    assert ("README.md" in notes) == (origin != BESIDE), notes
