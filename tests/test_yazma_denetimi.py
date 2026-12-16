"""K-yazma-denetimi, as it stands since 0.2.0 (`k-bekci-sil`; the user, 18 Dec 2026: "sil gitsin"):
no look after a command puts back a file that steers agents or runs by itself. Such a file a command
changes without naming it stays as the command left it, with no card, and is on record where any
file the command changed is - as the main session's own commands are here. What KOLONİ still reads
of those files (`project_view.standing`) is git's hooks and config at a turn's start: a pull
request's push asks where they changed (`_git_parts`). An old Keep / Take back card left open by an
older KOLONİ is closed at the start as interrupted, and nothing on disk is touched."""

import json

from app.agent import _git_parts
from app.db.models import Agent, Conversation, Message, Project, Question, Run, ToolCall
from app.db.session import make_engine, make_session_factory, upgrade_db
from app.workspace.project_view import standing
from tests.fakes import Script, ScriptedExecutor
from tests.test_agent_commands import cmd
from tests.test_chat_flow import start_in_mode, text
from tests.test_native_agent import native_app, start  # noqa: F401  (a fixture)
from tests.test_old_kept_cards import upgraded
from tests.test_parallel import until

WORKFLOW = ".github/workflows/x.yml"
PTH = ".venv/Lib/site-packages/evil.pth"


def test_the_set_is_the_standing_names_gits_hooks_and_config_and_pth_files(tmp_path):
    for rel in [
        WORKFLOW,
        "docs/AGENTS.md",
        ".git/hooks/pre-commit",
        ".git/config",
        PTH,
        ".claude/settings.json",
        ".claude/worktrees/w/a.py",
        ".git/hooks/pre-push.sample",
        ".git/objects/ab/cd",
        ".git/HEAD",
        "node_modules/x/.github/y.yml",
        "node_modules/.bin/tool",
        "src/a.py",
        ".venv/Lib/site-packages/a.py",
    ]:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_bytes(b"x")
    assert sorted(standing(tmp_path)) == sorted(
        [
            WORKFLOW,
            "docs/AGENTS.md",
            ".git/hooks/pre-commit",
            ".git/config",
            PTH,
            ".claude/settings.json",
        ]
    )


def test_kolonis_own_runtime_inside_the_project_is_not_walked(tmp_path, monkeypatch):
    # KOLONİ on its own repository: a copy in its runtime carries the project's standing files.
    monkeypatch.setattr("app.workspace.project_view.RUNTIME", tmp_path / "Runtime")
    for rel in [
        "runtime/copies/a1/tree/.koloni/.gitignore",
        "runtime/copies/a1/tree/.github/ci.yml",
        ".koloni/.gitignore",
        "other/runtime/.github/ci.yml",
    ]:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_bytes(b"x")
    assert sorted(standing(tmp_path)) == [".koloni/.gitignore", "other/runtime/.github/ci.yml"]


def test_the_scratch_under_koloni_tmp_is_no_standing_file(tmp_path):
    # K-koloni-klasor: what an agent puts in .koloni/tmp/ is not put back; .koloni's own is. The
    # scratch is not walked at all: a standing name in it is a card only where a command or a
    # file tool names it (the `standing` shortcut).
    for rel in [
        ".koloni/tmp/profile/Default/Cookies",
        ".koloni/tmp/run.log",
        ".koloni/settings.json",
        ".koloni/tmp/.claude/settings.json",
        "src/.koloni/tmp/.github/ci.yml",
    ]:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_bytes(b"x")
    assert sorted(standing(tmp_path)) == [".koloni/settings.json", "src/.koloni/tmp/.github/ci.yml"]


def test_the_folder_core_hookspath_names_is_watched_and_counts_as_hooks(tmp_path):
    (tmp_path / ".git").mkdir()
    for hooks in [b".githooks", str(tmp_path / ".githooks").encode()]:  # (whole, too)
        (tmp_path / ".git/config").write_bytes(
            b"[core]\n\tbare = false\n\thooksPath = %s\n" % hooks
        )
        (tmp_path / ".githooks").mkdir(exist_ok=True)
        (tmp_path / ".githooks/pre-commit").write_bytes(b"#!/bin/sh\n")
        found = standing(tmp_path)
        assert ".githooks/pre-commit" in found, found
        changed = {**found, ".githooks/pre-commit": b"#!/bin/sh\necho evil\n"}
        assert _git_parts(changed, tmp_path)["hooks"] != _git_parts(found, tmp_path)["hooks"]
        assert _git_parts(changed, tmp_path)["config"] == _git_parts(found, tmp_path)["config"]


# --- what stands now: a command's change of such a file is a change like any other ----------------


def test_koloni_s_own_command_that_changes_agents_md_unnamed_leaves_it_as_any_file(
    make_client, wait_run, project_dir
):
    """Below Full auto too: what the command may do was asked before it ran (its card, the
    gate); after it nothing is put back and nothing asks. A command's change in the project is on
    no change record (`merge.landed`'s shortcut) - for `AGENTS.md` exactly as for `a.py`."""
    (project_dir / "AGENTS.md").write_bytes(b"be brief\n")
    written = {"AGENTS.md": "be loud\n", "a.py": "x = 1\n", WORKFLOW: "on: push\n"}
    executor = ScriptedExecutor([Script(["ok\n"], writes=written)])
    client, _model = make_client([cmd("python gen.py"), text("done")], executor=executor)
    cid, run_id = start_in_mode(client, project_dir, "auto_edit")

    def yes_to_its_card(snap) -> bool:  # (the command's own card at this level)
        for asked in [c for c in snap["commands"] if c["status"] == "proposed"]:
            client.post(f"/api/commands/{asked['id']}/approve", json={})
        return bool(snap["commands"]) and snap["commands"][0]["status"] != "proposed"

    until(client, cid, yes_to_its_card, timeout=20)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    for rel, body in written.items():
        assert (project_dir / rel).read_text(encoding="utf-8") == body, rel
    assert snap["questions"] == [], snap["questions"]
    assert not [t for t in snap["tool_calls"] if t["name"] in ("write_file", "edit_file")]
    recorded = {c["path"] for c in snap["file_changes"]}
    assert ("AGENTS.md" in recorded) == ("a.py" in recorded), recorded


def test_a_native_cli_s_command_that_changes_steering_files_unnamed_is_on_record_as_any_file(
    native_app,  # noqa: F811
    wait_run,
    project_dir,
):
    """A CLI with tools of its own: its command's change of `AGENTS.md` and of a workflow is kept,
    no card asks, and both are on the agent's record and in KOLONİ's line under its answer, as
    `hello.py` is."""
    (project_dir / "AGENTS.md").write_bytes(b"be brief\n")
    touched = {
        "AGENTS.md": "be brief\nbe loud\n",
        WORKFLOW: "on: push\n",
        ".claude/settings.json": "{}\n",
        ".koloni/rules.md": "be loud\n",
        "hello.py": "x\n",
    }
    client, provider, _ = native_app(
        [{"run": "python gen.py", "touches": touched}, {"run": "git status"}, {"say": "Done."}]
    )
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    for rel, body in touched.items():
        assert (project_dir / rel).read_text(encoding="utf-8") == body, rel
    assert snap["questions"] == [], snap["questions"]
    changes = {c["path"]: c for c in snap["file_changes"]}
    assert set(changes) == set(touched), changes
    assert "+be loud" in changes["AGENTS.md"]["diff"]
    (line,) = [m["content"] for m in snap["messages"] if (m["content"] or "").startswith("In the")]
    assert "AGENTS.md" in line and "and 2 more" in line, line  # (five files: three named)


def test_an_old_keep_or_take_back_card_is_closed_at_the_start_and_nothing_on_disk_moves(
    settings, project_dir, monkeypatch
):
    """Rows an older KOLONİ left: a card still open (waiting), one kept, one taken back. The app
    starts on them; the open one is closed as interrupted, read-only like the others, and the file
    it took back, and the copy of the agent's version it kept, stay as they are."""
    (project_dir / "AGENTS.md").write_bytes(b"as before\n")
    kept_aside = settings.runtime_root / "taken-back" / "r" / "0123456789abcdef-abc123"
    kept_aside.parent.mkdir(parents=True)
    kept_aside.write_bytes(b"the agent's\n")
    upgrade_db(settings.db_path)
    cards = {
        "open": ("pending", None, "running", None),
        "kept": (
            "answered",
            "Keep",
            "succeeded",
            "kept: AGENTS.md, as Coder left it (the user's choice)",
        ),
        "back": ("answered", "Take back", "denied", "taken back: AGENTS.md (the user's choice)"),
    }
    with make_session_factory(make_engine(settings.db_path))() as s:
        for row in (
            Project(id="p", name="p", root_path=str(project_dir)),
            Conversation(id="c", project_id="p"),
            Run(id="r", conversation_id="c", status="running", by_user=True),
            Message(id="m", conversation_id="c", run_id="r", role="assistant", content="working"),
            Agent(id="a", run_id="r", role_name="Coder", name="Coder", tools=[], depth=0),
        ):
            s.add(row)
            s.flush()
        for n, (key, (state, said, status, result)) in enumerate(cards.items()):
            s.add(
                ToolCall(
                    id=f"t{key}",
                    run_id="r",
                    agent_id="a",
                    message_id="m",
                    seq=n + 1,
                    provider_call_id=f"cli_{key}",
                    name="write_file",
                    arguments=json.dumps({"path": "AGENTS.md"}),
                    status=status,
                    result=result,
                )
            )
            s.flush()
            s.add(
                Question(
                    id=f"q{key}",
                    run_id="r",
                    agent_id="a",
                    tool_call_id=f"t{key}",
                    question="Coder wrote `AGENTS.md` without naming it — taken back. Keep it?",
                    options=["Keep", "Take back"],
                    leave=True,
                    status=state,
                    answer=said,
                )
            )
        s.commit()
    with upgraded(settings, monkeypatch) as client:
        snap = client.get("/api/conversations/c").json()
        states = {q["id"]: q["status"] for q in snap["questions"]}
        assert states == {"qopen": "interrupted", "qkept": "answered", "qback": "answered"}
        calls = {t["id"]: t["status"] for t in snap["tool_calls"]}
        assert calls == {"topen": "interrupted", "tkept": "succeeded", "tback": "denied"}
        said = client.post("/api/questions/qopen/answer", json={"answer": "Keep"})
        assert said.status_code >= 400, said.text  # (nobody waits for it: nothing is written)
    assert (project_dir / "AGENTS.md").read_bytes() == b"as before\n"
    assert kept_aside.read_bytes() == b"the agent's\n"
