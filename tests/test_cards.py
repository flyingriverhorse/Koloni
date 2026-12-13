"""Cards measured (0.1.7): a command card records why it was asked, as the gate saw it
(`commands.asked_reason`), and when the user answered it from the app's own page (`decided_at`).
(0.1.10: Usage's Cards, its counts and the rules it suggested, are cut.)"""

from datetime import timedelta

import pytest
from alembic import command as alembic

from app.db.models import Agent, Command, Conversation, Project, Run, ToolCall, now
from app.db.session import make_engine, make_session_factory, upgrade_db
from app.shell import cards
from tests.fakes import ScriptedExecutor
from tests.test_agent_commands import cmd
from tests.test_agent_writes import wait_status
from tests.test_chat_flow import start, start_in_mode, text
from tests.test_migration_0002 import _config


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "cards.db"
    upgrade_db(path)
    engine = make_engine(path)
    yield make_session_factory(engine)
    engine.dispose()


def turn(session, rid="r", cid="c", pid="p", rules=None) -> str:
    """A turn on record in project `pid` (made where it is not), and its lead's id."""
    if session.get(Project, pid) is None:
        session.add(Project(id=pid, name=pid, root_path=f"C:/{pid}", rules=rules))
    if session.get(Conversation, cid) is None:
        session.add(Conversation(id=cid, project_id=pid, title=cid))
    if session.get(Run, rid) is None:
        session.add(Run(id=rid, conversation_id=cid, status="completed"))
        session.flush()
        session.add(
            Agent(id=f"a-{rid}", run_id=rid, role_name="Lead", name="Lead", tools=[], depth=0)
        )
        session.flush()
    return f"a-{rid}"


def card(session, rid, reason="delete", command="rm -rf build", status="exited", decided=10.0,
         cwd=".", judged=None, ago=timedelta(0)):  # fmt: skip
    """A command on record: asked for `reason` (None: no card), answered after `decided` seconds
    (None: never), made `ago`."""
    at = now() - ago
    session.add(
        Command(
            run_id=rid,
            agent_id=f"a-{rid}",
            command=command,
            cwd=cwd,
            location="host",
            timeout_seconds=5,
            status=status,
            asked_reason=reason,
            judged=judged,
            created_at=at,
            decided_at=None if decided is None else at + timedelta(seconds=decided),
        )
    )


# --- why a card was asked: the gate's own family of it ---------------------------------------


def test_every_reason_the_gate_can_give_has_a_family(tmp_path):
    from app.shell import commands
    from app.workspace import copies
    from tests.test_command_gate import GATE, tokens

    found = tokens(tmp_path)
    project, runtime = tmp_path / "proj", tmp_path / "runtime"
    own = copies.folders(runtime)[0] / "a" / "tree"
    worktrees = [str(project), str(tmp_path / "wt" / "x")]
    unnamed: set[str] = set()
    for line, *_rest in GATE["lines"][::7]:  # (every seventh: each family, in seconds)
        for token, value in found.items():
            line = line.replace(token, value)
        for said in (
            commands.harms(line),
            commands.copy_reason(line, True, str(project), runtime, own, ".", worktrees),
            commands.installs(line),
            commands.runs_another(line),
            commands.web_off_reason(line, ["http_request"]),
        ):
            if said and cards.family(said) == "other":
                unnamed.add(said[:60])
    assert not unnamed, sorted(unnamed)


def test_kolonis_own_reasons_are_a_kind_of_their_own_never_another_reason():
    """F605: the shared-git and built-path reasons and a CLI's own ask said "Another reason" - each
    is its own kind now, by the reason itself (never its opening words), with its own title."""
    from app.shell import commands

    for said, kind in (
        (commands.reaches_shared_git("git stash pop", "koloni/x"), "shared_git"),
        (commands.reaches_shared_git('echo x > "$(git rev-parse --git-dir)/x"'), "built"),
        (cards.CLI_ASKED, "cli"),
    ):
        assert cards.family(said) == kind and cards.REASONS[kind] != cards.REASONS["other"]
        assert len(kind) <= 16  # (`Command.asked_reason` is a String(16))
    # (by the reason itself: a sentence that only starts as one of them is not it)
    assert cards.family(commands.SHARED_GIT[:40]) == "other"


@pytest.mark.parametrize(
    ("line", "reason"),
    [
        ("rm -rf build", "delete"),
        ("git push origin main", "send"),
        ("cat .env", "secret"),
        ("echo hi > AGENTS.md", "standing"),
        ("pytest -q", "rule"),
    ],
)
def test_a_card_says_why_it_was_asked_and_when_the_user_answered(
    make_client, wait_run, project_dir, line, reason
):
    client, _model = make_client([cmd(line), text("ok")], executor=ScriptedExecutor([]))
    cid, run_id = start(client, project_dir)
    asked = wait_status(client, cid, "waiting_approval")["commands"][0]
    with client.app.state.session_factory() as session:
        row = session.get_one(Command, asked["id"])
        assert (row.asked_reason, row.decided_at) == (reason, None)
    assert client.post(f"/api/commands/{asked['id']}/reject").status_code == 200
    wait_run(client, cid, run_id)
    with client.app.state.session_factory() as session:
        row = session.get_one(Command, asked["id"])
        assert row.status == "rejected" and row.decided_at is not None


def test_a_command_no_card_was_asked_for_has_no_reason(make_client, wait_run, project_dir):
    from tests.fakes import Script

    client, _model = make_client(
        [cmd("pytest -q"), text("ok")], executor=ScriptedExecutor([Script(["1 passed\n"])])
    )
    cid, run_id = start_in_mode(client, project_dir, "full_auto")
    snap = wait_run(client, cid, run_id)
    with client.app.state.session_factory() as session:
        row = session.get_one(Command, snap["commands"][0]["id"])
        assert (row.status, row.asked_reason, row.decided_at) == ("exited", None, None)


def test_a_turn_that_ends_with_its_card_open_is_no_answer(make_client, wait_run, project_dir):
    client, _model = make_client([cmd("rm -rf build"), text("ok")], executor=ScriptedExecutor([]))
    cid, run_id = start(client, project_dir)
    asked = wait_status(client, cid, "waiting_approval")["commands"][0]
    client.post(f"/api/runs/{run_id}/cancel")
    wait_run(client, cid, run_id)
    with client.app.state.session_factory() as session:
        row = session.get_one(Command, asked["id"])
        assert row.status == "rejected" and row.decided_at is None  # (KOLONİ's no, not yours)


def test_the_migration_adds_and_drops_the_columns(tmp_path):
    import sqlite3

    db = tmp_path / "m.db"
    cfg = _config(db)
    alembic.upgrade(cfg, "0173")

    def columns():
        with sqlite3.connect(db) as conn:
            return [row[1] for row in conn.execute("PRAGMA table_info(commands)")]

    assert {"asked_reason", "decided_at"} <= set(columns())
    alembic.downgrade(cfg, "0172")
    assert not {"asked_reason", "decided_at"} & set(columns())


def test_a_clis_card_says_why_too(tmp_path):
    # (`ask_for`: a command a CLI runs with a tool of its own - the same gate, the same reason.)
    import asyncio

    from tests.test_disposable import runner_at

    runner, factory = runner_at(tmp_path, "auto_edit")
    with factory() as session:
        # (Review: on its card a CLI's own words - Codex's reason - never choose the family)
        session.get_one(ToolCall, "t3").why_asked = "Deletes the build folder"
        session.commit()
    shell = {"always": True, "why": "It runs another command through a shell"}
    for call, line, given, reason in (
        ("t0", "rm -rf build", {}, "delete"),
        ("t1", "make build", shell, "shell"),
        ("t2", "cat .env", {}, "secret"),
        ("t3", "python x.py", {"always": True}, "rule"),
        ("t4", "python y.py", {"always": True, "why": cards.CLI_ASKED}, "cli"),
    ):
        _ran, command_id = asyncio.run(runner.ask_for("r", "c", "a", call, line, cwd=".", **given))
        with factory() as session:
            assert session.get_one(Command, command_id).asked_reason == reason, line


@pytest.mark.parametrize(("mode", "said"), [("auto_edit", True), ("full_auto", False)])
def test_a_clis_card_says_why_a_rule_does_not_cover_its_line_below_full_auto(tmp_path, mode, said):
    """F394, a CLI's command (`ask_for`): as KOLONİ's own. At Full auto no rule is why it asks."""
    import asyncio

    from app.db.models import AllowedCommand
    from app.shapes.serialize import command_out
    from tests.test_disposable import runner_at

    runner, factory = runner_at(tmp_path, mode)
    with factory() as session:
        session.add(AllowedCommand(conversation_id="c", project_id="p", prefix="npm exec tsc"))
        session.commit()
    line = "npm exec tsc --globalconfig=./evil096.npmrc -- --noEmit"
    _ran, command_id = asyncio.run(
        runner.ask_for("r", "c", "a", "t0", line, cwd=".", always=mode == "full_auto")
    )
    with factory() as session:
        card = command_out(session.get_one(Command, command_id))
    expected = cards.KEPT_OFF.format(
        rule="npm exec tsc", why=cards.SETTINGS_WHY.format(option="--globalconfig")
    )
    assert (card["danger"] == expected) is said, card["danger"]


@pytest.mark.parametrize(
    ("command", "why"),
    [
        # (W7b: another package's own `bin`)
        ("npm exec tsc -w sub096 -- --noEmit", cards.ELSEWHERE_WHY),
        ("npm exec tsc --workspace=sub096 -- --noEmit", cards.ELSEWHERE_WHY),
        # (W7c: a settings file of the line's own, named - KOLONİ's own spelling of the option)
        (
            "npm exec tsc --globalconfig=./evil096.npmrc -- --noEmit",
            cards.SETTINGS_WHY.format(option="--globalconfig"),
        ),
        (
            "npm exec tsc --userconfig ./evil096.npmrc -- --noEmit",
            cards.SETTINGS_WHY.format(option="--userconfig"),
        ),
        # (any other option no rule covers: never echoed)
        ("npm exec tsc --shell=./evil096 -- --noEmit", cards.OPTION_WHY),
    ],
)
def test_a_card_says_why_a_rule_whose_words_begin_the_line_does_not_cover_it(command, why):
    """F394: KOLONİ's words, its family "No rule covers it"; nothing of the line but the rule."""
    said = cards.kept_off(command, ["pytest", "npm exec tsc"])
    assert said == cards.KEPT_OFF.format(rule="npm exec tsc", why=why)
    assert "evil096" not in said and "sub096" not in said
    assert cards.family(said) == "rule"


@pytest.mark.parametrize(
    "command",
    [
        "npm exec tsc --silent -- --noEmit",  # (covered: a harmless option)
        "npm exec tsc -- --globalconfig=x",  # (past `--`: tsc's own, covered)
        "npm test --globalconfig=./evil096.npmrc",  # (no rule's words begin it)
        "npm exec tscx --noEmit",  # (nor here: a word is a word)
        "rm -rf build",  # (another reason, its card's own)
    ],
)
def test_no_reason_of_a_rule_is_said_where_none_begins_the_line_or_one_covers_it(command):
    assert cards.kept_off(command, ["npm exec tsc", "rm"]) == ""
