"""K91: at the start, KOLONİ looks up what each waiting copy's agents changed. With 114 copies that
read a 123 MB `file_changes` twice each (2 min 28 s): no look by an agent reads the whole table."""

import pytest
from sqlalchemy import event, func, select

from app.agent.merge import recover_copies
from app.api.board import _counted
from app.db.models import Agent, FileChange, Merge
from app.db.session import make_engine, make_session_factory
from app.workspace import copies
from tests.test_old_kept_cards import AGENT, old_card


@pytest.fixture
def looks(settings, project_dir, monkeypatch):
    """The database of a project with one waiting copy, and the plan (sqlite's own words) of each
    read of `file_changes` by an agent made of it."""
    old_card(settings, project_dir)
    monkeypatch.setattr(copies, "_PROJECTS", {})
    copies.register(settings.runtime_root, str(project_dir))
    engine, plans = make_engine(settings.db_path), []

    def asked(conn, _cursor, statement, parameters, _context, _many):
        if statement.startswith("SELECT") and "file_changes.agent_id IN" in statement:
            rows = conn.connection.execute(f"EXPLAIN QUERY PLAN {statement}", parameters)
            plans.append(" | ".join(row[3] for row in rows))

    event.listen(engine, "before_cursor_execute", asked)
    yield make_session_factory(engine), plans
    engine.dispose()


def test_no_look_at_the_start_or_on_the_board_reads_every_change_on_record(settings, looks):
    factory, plans = looks
    recover_copies(factory, settings.runtime_root)
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(Merge)) == 1  # (still its card)
        assert session.scalar(select(FileChange.status)) == "in_copy"
        assert _counted(session, session.get_one(Agent, AGENT))["files"] == 1
    assert len(plans) >= 4, plans  # (the copy's paths, its card, the board's count and files)
    assert not [plan for plan in plans if "SCAN file_changes" in plan], plans
