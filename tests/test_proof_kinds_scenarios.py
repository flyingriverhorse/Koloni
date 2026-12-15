"""Kanıtlı bitiş S5a in run_checks' pass (0.2.0: no answer's end runs one): what the work wrote of
documents is checked with no model (`KindsMixin._proof_kinds`), after the tests; a sure problem is
said in run_checks' answer; a kind switched off checks nothing of it."""

import pytest

from app.checked.proof_kinds import KINDS_TO_FIX
from tests.fakes import ScriptedExecutor
from tests.test_agent_writes import write
from tests.test_chat_flow import text
from tests.test_proof_end_scenarios import PASS, answered, asked, begin, checked
from tests.test_proof_end_scenarios import ran_rows as texts

pytestmark = pytest.mark.no_po  # (the Scout's own request would take a scripted step)

NUDGE = KINDS_TO_FIX.split(".")[0]  # "KOLONİ's checks of what this turn wrote found problems"
GOOD = "# Readme\n\nSee [the guide](docs/guide.md).\n"
BROKEN = "# Readme\n\nSee [the guide](docs/gone.md).\n"


def told(model) -> int:
    """How often the Orchestrator was told of problems in what it wrote, in its last request."""
    return sum(NUDGE in str(m.get("content")) for m in model.calls[-1] if m["role"] == "tool")


@pytest.fixture
def guide(project_dir):
    (project_dir / "docs").mkdir()
    (project_dir / "docs" / "guide.md").write_text("# Guide\n", encoding="utf-8")
    return project_dir


def test_a_docs_turn_checks_links_and_runs_no_tests(make_client, wait_run, guide):
    executor = ScriptedExecutor([])
    client, model = make_client(
        [write("README.md", GOOD), asked("k501"), text("done")], executor=executor
    )
    cid, run_id = begin(client, guide)
    snap = wait_run(client, cid, run_id)
    assert executor.started == [] and told(model) == 0
    assert texts(snap) == [
        "No tests: only documents, slides, diagrams or data changed",
        "README.md: 1 links, all found",
        "Spelling: not checked",
    ]


def test_a_deck_a_diagram_and_data_are_said_not_checked_with_the_documents(
    make_client, wait_run, guide
):
    # (0.1.14: no reader of KOLONİ's - said as any file the documents' check does not read is)
    client, model = make_client(
        [write("deck.pptx", "x"), write("flow.drawio", "<x", "w2"), asked("k502"), text("done")],
        executor=ScriptedExecutor([]),
    )
    cid, run_id = begin(client, guide)
    snap = wait_run(client, cid, run_id)
    assert told(model) == 0
    assert texts(snap) == [
        "No tests: only documents, slides, diagrams or data changed",
        "deck.pptx: not checked: only Markdown and plain text are read",
        "flow.drawio: not checked: only Markdown and plain text are read",
        "Spelling: not checked",
    ]


def test_a_broken_link_is_said_in_run_checks_answer_then_found(make_client, wait_run, guide):
    client, model = make_client(
        [
            write("README.md", BROKEN),
            asked("k1"),
            write("README.md", GOOD, "w2"),
            asked("k2"),
            text("fixed"),
        ],
        executor=ScriptedExecutor([]),
    )
    cid, run_id = begin(client, guide)
    snap = wait_run(client, cid, run_id)
    first = answered(snap, "k1")
    assert first.startswith("CHECKS: red") and NUDGE in first, first
    assert "README.md: link to docs/gone.md not found" in first
    assert "README.md: 1 links, all found" in texts(snap), texts(snap)


def test_a_switched_off_kind_is_said_not_checked(make_client, wait_run, guide):
    client, model = make_client(
        [write("README.md", BROKEN), asked("k503"), text("done")], executor=ScriptedExecutor([])
    )
    cid, run_id = begin(client, guide, check_kinds={"docs": False})
    snap = wait_run(client, cid, run_id)
    assert told(model) == 0
    assert "Not checked: documents switched off in Settings" in texts(snap)


def test_a_project_that_never_ticked_pages_says_its_page_was_not_checked(
    make_client, wait_run, guide
):
    # (0.1.10: Pages are off unless ticked - this module leaves them as a project has them)
    client, model = make_client(
        [write("index.html", "<!doctype html><title>t</title>\n"), asked("k504"), text("done")],
        executor=ScriptedExecutor([PASS]),
    )
    cid, run_id = begin(client, guide, check_command="python check.py")
    snap = wait_run(client, cid, run_id)
    assert "Not checked: pages switched off in Settings" in texts(snap), texts(snap)


def test_mixed_code_and_docs_turn_has_both_lines(make_client, wait_run, guide):
    client, _model = make_client(
        [write("a.py", "x = 1\n"), write("README.md", GOOD, "w2"), asked("k505"), text("done")],
        executor=ScriptedExecutor([PASS]),
    )
    cid, run_id = begin(client, guide, check_command="python check.py")
    said = texts(wait_run(client, cid, run_id))
    assert said[0] == "Tests passed: python check.py - 4 passed in 0.1s"
    assert "README.md: 1 links, all found" in said


def test_an_old_tests_only_checks_the_kinds_too(make_client, wait_run, guide):
    # (Tests only, gone in 0.2.0 with After a change: a row saved so is read by nothing - the
    # documents are checked as in every project.)
    from app.db.settings_models import app_settings

    client, model = make_client(
        [write("README.md", BROKEN), asked("k506"), text("done")], executor=ScriptedExecutor([])
    )
    with client.app.state.session_factory() as session:
        app_settings(session).after_change = "tests"
        session.commit()
    cid, run_id = begin(client, guide)
    said = texts(wait_run(client, cid, run_id))
    assert "README.md: link to docs/gone.md not found" in said, said


def test_a_link_broken_before_the_turn_is_said_and_not_sent_back(make_client, wait_run, guide):
    # (A README the turn only added to: its old broken link is not the turn's to fix.)
    (guide / "README.md").write_text("# Readme\n\n[old](docs/gone.md)\n", encoding="utf-8")
    client, model = make_client(
        [
            write(
                "README.md", "# Readme\n\n[old](docs/gone.md)\n\nSee [the guide](docs/guide.md).\n"
            ),
            asked(),
            text("done"),
        ],
        executor=ScriptedExecutor([]),
    )
    cid, run_id = begin(client, guide)
    rows = [(row["state"], row["text"]) for row in checked(wait_run(client, cid, run_id))]
    assert told(model) == 0
    assert ("note", "README.md: link to docs/gone.md not found - so before this turn") in rows, rows
