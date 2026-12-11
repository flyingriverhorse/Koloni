"""0.1.10 (the user's, 26 Nov): Checked keeps the tests and code style on; Pages (KOLONİ's browser
at three widths) is off unless Check by kind of work ticks it (the app's since 0.1.11) - never
changed, it is off; ticked on, it stays on. (A test for the change, off unless ticked too, went in
0.1.14.)"""

import pytest

from app.checked import proof
from app.db.models import Conversation, Project
from app.db.session import make_engine, make_session_factory, upgrade_db
from app.db.settings_models import app_settings
from tests.keyed import OWN


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "checked.db"
    upgrade_db(path)
    engine = make_engine(path)
    yield make_session_factory(engine)
    engine.dispose()


def checks(db, after_change="check", **kinds):
    with db() as session:
        own = app_settings(session)
        own.after_change, own.check_kinds = after_change, kinds
        session.add(Project(id="p", name="p", root_path="C:/p"))
        session.flush()
        session.add(Conversation(id="c", project_id="p", title="c"))
        session.commit()
        return proof.checks_of(session, session.get_one(Conversation, "c"))


def test_a_project_that_never_changed_it_has_pages_off(db):
    found = checks(db)
    assert {"tests", "review", "style", "config", "scripts", "docs"} <= found.on
    assert "ui" not in found.on


def test_a_project_that_ticked_it_keeps_it(db):
    assert "ui" in checks(db, ui=True, test=True).on  # ("test": A test for the change's, gone)


def test_pages_follow_test_and_review(db):
    assert checks(db, "tests", ui=True).on == {"tests"}
    with db() as session:
        app_settings(session).after_change = "nothing"
        session.commit()
        nothing = proof.checks_of(session, session.get_one(Conversation, "c"))
    assert not nothing.on


def test_the_box_is_saved_from_the_apps_own_page(client):
    url = "/api/settings"
    assert client.patch(url, json={"check_kinds": {"ui": True}}).status_code == 403
    saved = client.patch(url, json={"check_kinds": {"ui": True}}, headers=OWN)
    assert saved.status_code == 200 and saved.json()["check_kinds"] == {"ui": True}
    assert client.patch(url, json={"check_kinds": {"nope": True}}, headers=OWN).status_code == 422
