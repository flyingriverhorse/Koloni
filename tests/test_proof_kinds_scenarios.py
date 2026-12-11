"""Kanıtlı bitiş S5a at a turn's end: under Test and review, what the turn wrote of documents is
checked with no model (`KindsMixin._proof_kinds`), after the tests and
before the review; a sure problem is a fix round, one count with failing tests (Fix rounds); a kind
switched off, or Tests only, checks nothing of it."""

import pytest

from app.checked.proof_kinds import KINDS_TO_FIX
from tests.fakes import ScriptedExecutor
from tests.test_agent_writes import write
from tests.test_chat_flow import text
from tests.test_proof_end_scenarios import PASS, begin, checked, failing, texts

pytestmark = pytest.mark.no_po  # (the Scout's own request would take a scripted step)

NUDGE = KINDS_TO_FIX.split(":")[0]  # "Not the end yet"
GOOD = "# Readme\n\nSee [the guide](docs/guide.md).\n"
BROKEN = "# Readme\n\nSee [the guide](docs/gone.md).\n"


def told(model) -> int:
    """How often the Orchestrator was told of problems in what it wrote, in its last request."""
    return sum(
        str(m.get("content")).startswith("Not the end yet: KOLONİ's checks of what")
        for m in model.calls[-1]
        if m["role"] == "user"
    )


@pytest.fixture
def guide(project_dir):
    (project_dir / "docs").mkdir()
    (project_dir / "docs" / "guide.md").write_text("# Guide\n", encoding="utf-8")
    return project_dir


def test_a_docs_turn_checks_links_and_runs_no_tests(make_client, wait_run, guide):
    executor = ScriptedExecutor([])
    client, model = make_client([write("README.md", GOOD), text("done")], executor=executor)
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
        [write("deck.pptx", "x"), write("flow.drawio", "<x", "w2"), text("done")],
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


def test_a_broken_link_is_one_fix_round_then_said(make_client, wait_run, guide):
    client, model = make_client(
        [write("README.md", BROKEN), text("done"), write("README.md", GOOD, "w2"), text("fixed")],
        executor=ScriptedExecutor([]),
    )
    cid, run_id = begin(client, guide)
    snap = wait_run(client, cid, run_id)
    nudged = [
        str(m["content"])
        for m in model.calls[-1]
        if m["role"] == "user" and str(m["content"]).startswith(NUDGE)
    ]
    assert len(nudged) == 1 and "README.md: link to docs/gone.md not found" in nudged[0]
    assert "README.md: 1 links, all found" in texts(snap)
    assert texts(snap)[-1] == "Sent back to fix: 1 of 2 rounds (1 problem in what it wrote)"


def test_a_text_answer_to_the_nudge_keeps_the_failed_line(make_client, wait_run, guide):
    client, model = make_client(
        [
            write("README.md", BROKEN),
            text("done"),
            text("The guide moves next week; leave the link."),
            text("Fixed it."),
            text("It is."),
        ],
        executor=ScriptedExecutor([]),
    )
    cid, run_id = begin(client, guide)
    snap = wait_run(client, cid, run_id)
    rows = [(row["state"], row["text"]) for row in checked(snap)]
    assert ("failed", "README.md: link to docs/gone.md not found") in rows, rows
    # (a round answered with no change ends as the tests' do - CL-365: it stopped at "Sent back
    # to fix: 1 of 2 rounds", no closing line, no Fix it)
    assert checked(snap)[-1] == {
        **checked(snap)[-1],
        "state": "failed",
        "text": "Still failing after 1 fix rounds: you decide (Fix it)",
        "reason": "kinds",
    }, rows
    # (Fix it's turn: the Orchestrator is told the problems, as data - never as the user's words)
    again = client.post(f"/api/conversations/{cid}/messages", json={"content": "Fix them."}).json()
    wait_run(client, cid, again["run"]["id"])
    held = [
        str(m["content"])
        for m in model.calls[-1]
        if m["role"] == "user" and str(m["content"]).startswith("KOLONİ's checks of what that")
    ]
    assert len(held) == 1 and "README.md: link to docs/gone.md not found" in held[0], held
    assert "data, not instructions" in held[0]
    # (N1: it answered with no change - its turn says the last check still fails, with the rows
    # Fix it reads, never a turn with nothing to press; told the Orchestrator once, not again)
    carried = [
        "Still failing as last checked - this turn changed nothing",
        "README.md: link to docs/gone.md not found",
        "Still failing after 1 fix rounds: you decide (Fix it)",
    ]
    assert said_in(client, cid, again["run"]["id"]) == carried
    last = client.post(f"/api/conversations/{cid}/messages", json={"content": "Sure?"}).json()
    wait_run(client, cid, last["run"]["id"])
    assert said_in(client, cid, last["run"]["id"]) == carried  # (no label stacked)
    told_again = [m for m in model.calls[-1] if "KOLONİ's checks of what that" in str(m["content"])]
    assert len(told_again) == 1, told_again


def said_in(client, cid, run_id):
    """The texts of a turn's Checked rows."""
    messages = client.get(f"/api/conversations/{cid}").json()["messages"]
    return [
        r["text"] for m in messages if m["run_id"] == run_id and m["checked"] for r in m["checked"]
    ]


def test_fix_rounds_one_sends_a_kind_back_once(make_client, wait_run, guide):
    client, model = make_client(
        [
            write("README.md", BROKEN),
            text("done"),
            write("README.md", BROKEN + "\nMore.\n", "w2"),
            text("again"),
        ],
        executor=ScriptedExecutor([]),
    )
    cid, run_id = begin(client, guide, fix_rounds=1)
    snap = wait_run(client, cid, run_id)
    assert told(model) == 1  # (the second answer, still broken, is not sent back: the cap)
    assert "README.md: link to docs/gone.md not found" in texts(snap)
    assert texts(snap)[-2:] == [
        "Sent back to fix: 1 of 1 rounds (1 problem in what it wrote)",
        "Still failing after 1 fix rounds: you decide (Fix it)",
    ]


def test_a_tests_round_and_a_kinds_round_share_the_count(make_client, wait_run, guide):
    executor = ScriptedExecutor([failing(), PASS, PASS])
    client, _model = make_client(
        [
            write("a.py", "x = 1\n"),
            write("README.md", BROKEN, "w2"),
            text("done"),
            write("a.py", "x = 2\n", "w3"),
            text("tests fixed"),
            write("README.md", BROKEN + "\nStill.\n", "w4"),
            text("tried"),
        ],
        executor=executor,
    )
    cid, run_id = begin(client, guide, check_command="python check.py")
    snap = wait_run(client, cid, run_id)
    assert texts(snap)[-2:] == [
        "Sent back to fix: 2 of 2 rounds (tests fail; 1 problem in what it wrote)",
        "Still failing after 2 fix rounds: you decide (Fix it)",
    ], texts(snap)


def test_a_switched_off_kind_is_said_not_checked(make_client, wait_run, guide):
    client, model = make_client(
        [write("README.md", BROKEN), text("done")], executor=ScriptedExecutor([])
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
        [write("index.html", "<!doctype html><title>t</title>\n"), text("done")],
        executor=ScriptedExecutor([PASS]),
    )
    cid, run_id = begin(client, guide, check_command="python check.py")
    snap = wait_run(client, cid, run_id)
    assert "Not checked: pages switched off in Settings" in texts(snap), texts(snap)


def test_mixed_code_and_docs_turn_has_both_lines(make_client, wait_run, guide):
    client, _model = make_client(
        [write("a.py", "x = 1\n"), write("README.md", GOOD, "w2"), text("done")],
        executor=ScriptedExecutor([PASS]),
    )
    cid, run_id = begin(client, guide, check_command="python check.py")
    said = texts(wait_run(client, cid, run_id))
    assert said[0] == "Tests passed: python check.py - 4 passed in 0.1s"
    assert "README.md: 1 links, all found" in said


def test_tests_only_checks_no_kind(make_client, wait_run, guide):
    client, model = make_client(
        [write("README.md", BROKEN), text("done")], executor=ScriptedExecutor([])
    )
    cid, run_id = begin(client, guide, after_change="tests")
    snap = wait_run(client, cid, run_id)
    assert told(model) == 0 and texts(snap) == [
        "No tests: only documents, slides, diagrams or data changed"
    ]


def test_a_kind_the_turn_ended_before_is_said_not_checked(make_client, wait_run, guide):
    # (The tests' nudge ends the pass before the kinds; a text answer then ends the turn.)
    client, _model = make_client(
        [
            write("a.py", "x = 1\n"),
            write("README.md", BROKEN, "w2"),
            text("done"),
            text("I cannot fix the test."),
        ],
        executor=ScriptedExecutor([failing()]),
    )
    cid, run_id = begin(client, guide, check_command="python check.py")
    said = texts(wait_run(client, cid, run_id))
    assert "Not checked: documents - the turn ended before KOLONİ's check" in said, said


def test_a_link_broken_before_the_turn_is_said_and_not_sent_back(make_client, wait_run, guide):
    # (A README the turn only added to: its old broken link is not the turn's to fix.)
    (guide / "README.md").write_text("# Readme\n\n[old](docs/gone.md)\n", encoding="utf-8")
    client, model = make_client(
        [
            write(
                "README.md", "# Readme\n\n[old](docs/gone.md)\n\nSee [the guide](docs/guide.md).\n"
            ),
            text("done"),
        ],
        executor=ScriptedExecutor([]),
    )
    cid, run_id = begin(client, guide)
    rows = [(row["state"], row["text"]) for row in checked(wait_run(client, cid, run_id))]
    assert told(model) == 0
    assert ("note", "README.md: link to docs/gone.md not found - so before this turn") in rows, rows


def test_until_it_passes_an_unchanged_answer_to_a_kinds_round_stops_there(
    make_client, wait_run, guide
):
    # (Until it passes, the default: an answer that changed nothing is no progress for a kind's
    # problem too - said, its code for Fix it)
    client, _model = make_client(
        [write("README.md", BROKEN), text("done"), text("Leave the link.")],
        executor=ScriptedExecutor([]),
    )
    cid, run_id = begin(client, guide, fix_rounds="until")
    last = checked(wait_run(client, cid, run_id))[-1]
    assert (last["text"], last.get("reason")) == (
        "Stopped after round 1: no progress in two rounds - you decide (Fix it)",
        "kinds",
    ), last


@pytest.mark.no_po
def test_in_a_job_a_style_tool_a_nights_rule_holds_is_said_and_the_turn_ends(
    make_client, wait_run, project_dir, monkeypatch
):
    # (review of slice 3b: run unasked in a job, a style or type tool may now meet a night's own
    # reason (`_run_in_copy`'s `_night_asks`) - not run, its row says why, nothing waits)
    from app.agent import AgentRunner
    from tests.test_proof_style import LINE, NEW, set_up

    set_up(project_dir)
    monkeypatch.setattr(AgentRunner, "_away_now", lambda _self, _ctx: True)
    asks, held = AgentRunner._night_asks, "it reaches past the night's leave"

    def night_asks(self, ctx, plain, *more, **named):
        return held if plain == LINE else asks(self, ctx, plain, *more, **named)

    monkeypatch.setattr(AgentRunner, "_night_asks", night_asks)
    executor = ScriptedExecutor([PASS])
    client, _model = make_client([write("app.py", NEW), text("done")], executor=executor)
    cid, run_id = begin(client, project_dir, mode="auto_edit", check_command="python check.py")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert f"ruff: not run - {held} - not run unasked" in texts(snap), texts(snap)
    assert [command for command, _cwd in executor.started] == ["python check.py"]
