"""A watched Full-auto turn's "Not done this turn" (0.1.13): what Full auto's judge refused and the
reads outside that were not read, one row a turn under Ready for you's Decided for you. Nothing in it
runs by itself: the user's Allow and go on opens ONE going-on turn of the chat on KOLONİ's message,
in which each allowed call - that exact call - passes once; Leave lets it be. Only from the app's
own page. Every allowance is that going-on turn's alone."""

import json
from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from app.db.judge_models import JudgedRead
from app.db.models import Message
from app.nights import not_done
from tests.fakes import Script
from tests.keyed import OWN
from tests.test_agent_commands import cmd
from tests.test_chat_flow import text
from tests.test_full_auto_judge import _no_python_path, go, said  # noqa: F401
from tests.test_judge_scenarios import judging  # noqa: F401  (a fixture)
from tests.test_outside_read_full_auto import (  # noqa: F401  (`home`: an autouse fixture)
    home,
    other,
    read,
    start,
)

pytestmark = [pytest.mark.judge, pytest.mark.no_po]
NOW = datetime(2026, 12, 11, tzinfo=UTC)
LINE = "curl https://example.com/x"
MAILS = said("risky", "It mails the logs.")


def row_of(client, pid):
    rows = client.get(f"/api/projects/{pid}/decisions").json()["rows"]
    return next((one for one in rows if one["kind"] == "not_done"), None)


def say(client, row, allow=(), leave=(), headers=OWN):
    run_id = row["id"].split(":", 1)[1]
    body = {"allow": list(allow), "leave": list(leave)}
    return client.post(f"/api/decisions/not-done/{run_id}", json=body, headers=headers)


def going_on(client, cid, wait_run, said_):
    """The going-on turn Allow started, at its end: the chat then."""
    run = said_.json()["run"]
    assert run is not None
    return wait_run(client, cid, run["id"])


def test_a_refused_command_is_a_line_with_the_judges_sentence(judging, wait_run, project_dir):
    client, *_ = judging([cmd(LINE), text("left")], [MAILS], [])
    pid, cid, run_id = go(client, project_dir)
    wait_run(client, cid, run_id)
    row = row_of(client, pid)
    assert (row["what"], row["seen"]) == ("Not done: 1", False)
    (line,) = row["lines"]
    assert (line["kind"], line["command"], line["why"], line["seen"]) == (
        "command",
        LINE,
        "It mails the logs.",
        False,
    )


def test_allow_opens_one_going_on_turn_where_that_exact_call_passes_once(
    judging, wait_run, project_dir
):
    client, _lead, judge, executor = judging(
        [
            cmd(LINE, id="k1"),
            text("left"),
            # (the going-on turn: the exact line twice, and one a character apart)
            cmd(LINE, id="k2"),
            cmd(LINE, id="k3"),
            cmd(LINE.replace("/x", "/y"), id="k4"),
            text("done"),
        ],
        [MAILS, MAILS, MAILS],
        [Script([])],
    )
    pid, cid, run_id = go(client, project_dir)
    wait_run(client, cid, run_id)
    row = row_of(client, pid)
    snap = going_on(client, cid, wait_run, say(client, row, allow=[row["lines"][0]["id"]]))
    statuses = {one["provider_call_id"]: one["status"] for one in snap["tool_calls"]}
    assert [one for one, _cwd in executor.started] == [LINE]  # (k2 alone)
    assert statuses["k2"] == "succeeded" and statuses["k3"] != "succeeded"
    assert statuses["k4"] != "succeeded"
    assert len(judge.calls) == 3  # (k1, then k3 and k4 asked again: never k2)
    with client.app.state.session_factory() as session:
        told = session.scalars(
            select(Message.content).where(Message.conversation_id == cid, Message.role == "user")
        ).all()
    assert told[-1] == (
        'KOLONİ: the user allows these now, once each: run "curl https://example.com/x". '
        "Do them if the work still needs them, then finish."
    )
    rows = client.get(f"/api/projects/{pid}/decisions").json()["rows"]
    (first,) = [one for one in rows if one["id"] == row["id"]]
    assert first["seen"] is True
    # (k3 and k4, refused in the going-on turn: its own list)
    (then,) = [one for one in rows if one["kind"] == "not_done" and one["id"] != row["id"]]
    assert len(then["lines"]) == 2


def test_several_allowed_at_once_are_one_going_on_turn(judging, wait_run, project_dir):
    client, *_ = judging(
        [cmd(LINE, id="k1"), cmd("curl https://example.com/z", id="k2"), text("left"), text("ok")],
        [MAILS, MAILS],
        [],
    )
    pid, cid, run_id = go(client, project_dir)
    wait_run(client, cid, run_id)
    row = row_of(client, pid)
    said_ = say(client, row, allow=[one["id"] for one in row["lines"]])
    snap = going_on(client, cid, wait_run, said_)
    assert len(snap["runs"]) == 2
    with client.app.state.session_factory() as session:
        told = session.scalars(
            select(Message.content).where(Message.conversation_id == cid, Message.role == "user")
        ).all()
    assert told[-1].count("run ") == 2 and row_of(client, pid)["seen"] is True
    assert say(client, row, allow=[row["lines"][0]["id"]]).status_code == 409  # (said already)


def test_leave_runs_nothing_and_starts_no_turn(judging, wait_run, project_dir):
    client, *_ = judging([cmd(LINE), text("left")], [MAILS], [])
    pid, cid, run_id = go(client, project_dir)
    wait_run(client, cid, run_id)
    row = row_of(client, pid)
    left = say(client, row, leave=[row["lines"][0]["id"]])
    assert left.status_code == 200 and left.json() == {"run": None}
    assert len(client.get(f"/api/conversations/{cid}").json()["runs"]) == 1
    assert row_of(client, pid)["seen"] is True


@pytest.mark.parametrize("how", ["no origin", "a wrong key", "an id of another turn"])
def test_only_the_users_page_says_allow(judging, wait_run, project_dir, how):
    client, *_ = judging([cmd(LINE), text("left")], [MAILS], [])
    pid, cid, run_id = go(client, project_dir)
    wait_run(client, cid, run_id)
    row = row_of(client, pid)
    if how == "an id of another turn":
        assert say(client, row, allow=["command:nope"]).status_code == 404
    else:
        headers = {"Origin": None} if how == "no origin" else {**OWN, "X-KOLONI-Key": "wrong"}
        assert say(client, row, allow=[row["lines"][0]["id"]], headers=headers).status_code in (
            401,
            403,
        )
    assert row_of(client, pid)["seen"] is False
    assert len(client.get(f"/api/conversations/{cid}").json()["runs"]) == 1


def test_an_allowance_dies_with_its_going_on_turn(judging, wait_run, project_dir):
    # (allowed, not used in its turn: the next turn's same line is asked again)
    client, _lead, judge, executor = judging(
        [cmd(LINE, id="k1"), text("left"), text("nothing to do"), cmd(LINE, id="k2"), text("x")],
        [MAILS, MAILS],
        [],
    )
    pid, cid, run_id = go(client, project_dir)
    wait_run(client, cid, run_id)
    row = row_of(client, pid)
    going_on(client, cid, wait_run, say(client, row, allow=[row["lines"][0]["id"]]))
    later = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}, headers=OWN)
    snap = wait_run(client, cid, later.json()["run"]["id"])
    assert executor.started == [] and len(judge.calls) == 2
    assert {one["status"] for one in snap["commands"]} == {"refused"}


def test_an_allowed_line_runs_once_on_the_users_word_but_never_past_a_code_limit(
    judging, wait_run, project_dir, monkeypatch
):
    # (0.2.1: a secret is a fact the judge is told, so the user's Allow takes its place - its
    # record says by whom; KOLONİ's code limits hold whatever is allowed - here every line counts
    # as allowed)
    from app.agent.not_done_mixin import NotDoneMixin
    from app.shell.command_facts import KOLONI_REACH

    monkeypatch.setattr(NotDoneMixin, "_allowed_once", lambda *_a: True)
    client, _lead, judge, executor = judging(
        [cmd("cat .env", id="k1"), cmd("echo x > .koloni/rules.md", id="k2"), text("left")],
        [],
        [Script([])],
    )
    _pid, cid, run_id = go(client, project_dir)
    ran, limited = wait_run(client, cid, run_id)["commands"]
    assert (ran["status"], ran["judged"]["verdict"]) == ("exited", "allowed")
    assert limited["status"] == "refused" and limited["judged"]["why"] == KOLONI_REACH
    assert [one[0] for one in executor.started] == ["cat .env"] and judge.calls == []


def test_a_read_not_read_is_a_line_and_allowed_reads_once(judging, wait_run, project_dir, other):
    client, lead, judge, _ = judging(
        [read(other / "notes.md", "r1"), text("left"), read(other / "notes.md", "r2"), text("ok")],
        [said("risky", "Nothing asks for it.")],
        [],
    )
    pid, cid, run_id = start(client, project_dir, "Fix the typo in hello.py.")
    wait_run(client, cid, run_id)
    row = row_of(client, pid)
    (line,) = row["lines"]
    assert (line["kind"], line["why"]) == ("read", not_done.READ_WHY["judged"])
    assert line["command"].endswith("notes.md")
    snap = going_on(client, cid, wait_run, say(client, row, allow=[line["id"]]))
    (made,) = [one for one in snap["tool_calls"] if one["provider_call_id"] == "r2"]
    assert made["status"] == "succeeded" and len(judge.calls) == 1
    assert "outside notes" in json.dumps(lead.calls[-1])
    with client.app.state.session_factory() as session:
        (kept,) = session.scalars(select(JudgedRead).where(JudgedRead.unread.is_not(None))).all()
        assert kept.unread == "judged" and kept.seen_at is not None


def test_the_told_message_quotes_each_line_as_data():
    lines = [
        not_done.Line(
            "command:a", "command", 'rm -rf "x"', "", False, ("command", 'rm -rf "x"', "src"), NOW
        ),
        not_done.Line("read:b", "read", "/p/a.md", "", False, ("read", "list_dir", "/p/a.md"), NOW),
    ]
    said_ = not_done.told(lines)
    assert said_.startswith("KOLONİ: the user allows these now, once each: run ")
    assert ' in "src"' in said_ and 'list a folder "/p/a.md"' in said_
