"""The record of a command (0.1.7): when the user answered its card (`decided_at`), and why it was
asked (`asked_reason`: nothing writes it since 0.2.1, the column stays)."""

from alembic import command as alembic

from app.db.models import Command
from tests.fakes import ScriptedExecutor
from tests.test_agent_commands import cmd
from tests.test_chat_flow import start_in_mode, text
from tests.test_migration_0002 import _config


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
