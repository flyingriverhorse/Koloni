"""0.1.14 (the owner's rule of 11 Dec 2026): KOLONİ's own readers of slides, diagrams, data and Word
files, the accessibility read of Pages, the live try and A test for the change are gone. What a
database or a folder kept from before still loads - the removed part ignored, or shown as the text
it was. Each record below is in the shape the code before the removal wrote it, as literals (the
code that wrote them is gone)."""

import json

import pytest

from app.agent.kinds_mixin import kinds_held
from app.checked import proof
from app.db.models import Conversation, Message, Project, Run
from app.db.session import make_engine, make_session_factory, upgrade_db
from app.db.settings_models import app_settings
from app.shapes.schemas import RecipeGraph
from app.teams import recipes
from tests.keyed import OWN
from tests.test_decisions import chat

# Check by kind of work as 0.1.13 saved it: the three kinds and the test ask switched.
OLD_KINDS = {"slides": False, "diagram": True, "data": False, "ui": True, "test": True}
# A recipe's Checks step as 0.1.13 saved it (`RecipeChecks`): Slides, Diagrams and Data ticked.
OLD_CHECKS = {
    "tests": True,
    "review": True,
    "docs": True,
    "diagram": True,
    "data": True,
    "slides": True,
    "ui": False,
    "config": True,
    "scripts": True,
    "style": True,
    "fix_rounds": 2,
}
# A Checked section of 0.1.13, each row as `proof.row` wrote it: a deck's empty slide that went to a
# fix round, a diagram and a notebook, a page's accessibility, the live try and its Tester, the
# test ask's two rows, and the closing row of a kind's check that still failed.
OLD_ROWS = [
    proof.row("slides", "failed", "deck.pptx: slide 2 is empty"),
    proof.row("diagram", "passed", "flow.drawio: 3 edges, 4 shapes, all connected"),
    proof.row("data", "note", "a.ipynb: not re-run: KOLONİ does not run notebooks"),
    proof.row("ui", "failed", "index.html: 1 images without alt text at 375, 768, 1280 px - a.png"),
    proof.row("try", "passed", "Tried python 'bin/tool.py' --help: exit 0, 12 lines"),
    proof.row("try", "failed", "Tried: Tester (Local · m) on http://127.0.0.1:5173 - HOLD, x"),
    proof.row("finding", "note", "Blocking: the button does nothing"),
    proof.row("test", "note", "No new test: the Orchestrator said “a settings change”"),
    proof.row("test", "note", "Not checked: a test for the change switched off in Settings"),
    {**proof.row("rounds", "failed", "Still failing after 2 fix rounds"), "reason": "kinds"},
]


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "old.db"
    upgrade_db(path)
    engine = make_engine(path)
    yield make_session_factory(engine)
    engine.dispose()


def test_old_check_kinds_are_read_the_removed_ones_ignored(db):
    with db() as session:
        own = app_settings(session)
        own.after_change, own.check_kinds = "check", {**OLD_KINDS, "docs": False}
        session.add(Project(id="p", name="p", root_path="C:/p"))
        session.flush()
        session.add(Conversation(id="c", project_id="p", title="c"))
        session.commit()
        found = proof.checks_of(session, session.get_one(Conversation, "c"))
    assert "ui" in found.on and "docs" not in found.on
    assert not {"slides", "diagram", "data", "test"} & found.on


def test_old_check_kinds_saved_still_take_a_change(client):
    with client.app.state.session_factory() as session:
        app_settings(session).check_kinds = OLD_KINDS
        session.commit()
    assert client.get("/api/settings").status_code == 200
    done = client.patch("/api/settings", json={"check_kinds": {"config": False}}, headers=OWN)
    assert done.status_code == 200 and done.json()["check_kinds"]["config"] is False
    for gone in ("slides", "diagram", "data", "test"):  # (a removed kind is no switch to send)
        sent = client.patch("/api/settings", json={"check_kinds": {gone: True}}, headers=OWN)
        assert sent.status_code == 422


def test_an_old_recipes_checks_are_read_the_removed_ones_ignored(tmp_path):
    graph = {**recipes.READY["Feature"], "checks": OLD_CHECKS}
    read = RecipeGraph.model_validate(graph)
    assert read.checks is not None and read.checks.fix_rounds == 2
    assert not {"slides", "diagram", "data"} & set(read.checks.model_dump())
    # ...and one a folder keeps in .koloni/recipes, read as the page lists it
    (tmp_path / ".koloni" / "recipes").mkdir(parents=True)
    kept = {"name": "Old one", "graph": graph}
    (tmp_path / ".koloni" / "recipes" / "old-one.json").write_text(json.dumps(kept), "utf-8")
    found, broken = recipes.folder_recipes(str(tmp_path))
    assert broken == [] and [name for name, _recipe in found] == ["old-one"]


def test_an_old_checked_section_still_shows(client, tmp_path):
    _pid, cid = chat(client, tmp_path / "a")
    with client.app.state.session_factory() as session:
        run = Run(conversation_id=cid, status="completed")
        session.add(run)
        session.flush()
        held = Message(
            conversation_id=cid,
            run_id=run.id,
            role="checked",
            content="",
            blocks={"rows": OLD_ROWS},
        )
        session.add(held)
        session.commit()
        told = kinds_held(held)
    shown = client.get(f"/api/conversations/{cid}")
    assert shown.status_code == 200
    (checked,) = [one for one in shown.json()["messages"] if one["role"] == "checked"]
    assert [one["text"] for one in checked["checked"]] == [one["text"] for one in OLD_ROWS]
    # (the Orchestrator's later turns are told a kind's problem still held: the page's, as data)
    assert told is not None and "index.html" in told
