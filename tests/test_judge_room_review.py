"""The adversarial review of 0.1.13's judge (11 Dec 2026), each finding pinned: a throttle the client
would retry is no want of room; past the refusal limits the judge is not asked; a judge with no
verdict is asked once more, never a weaker one; an Allow is of that line AND that file (that read of
that very file); a CLI's long complaint is classed by its first line alone; the chat's count is
taken again at the turn's end; a path not there is no line of the list, which shows 50."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.db.models import Message
from app.judge import no_room, risk_judge
from app.llm.model_cli import _first_line_room
from app.llm.model_client import ModelUnavailable
from app.nights import decisions, not_done
from tests.fakes import Script
from tests.test_agent_commands import cmd
from tests.test_agent_writes import write
from tests.test_chat_flow import text
from tests.test_full_auto_judge import _no_python_path, card, go, said  # noqa: F401
from tests.test_full_auto_judge_no_room import FULL, calls, chained  # noqa: F401  (a fixture)
from tests.test_not_done import row_of, say
from tests.test_outside_read_full_auto import home, other, read, start  # noqa: F401

pytestmark = [pytest.mark.judge, pytest.mark.no_po]
MAILS = said("risky", "It mails the logs.")


def throttled(seconds=0.2):
    """A 429 its client would ask again after `seconds` (`model_client.brief`: Retry-After)."""
    exc = ModelUnavailable("model server returned 429: slow down")
    exc.retry_in = seconds
    return exc


# --- 1: a throttle is no want of room -------------------------------------------------------------


def test_a_throttle_is_asked_again_and_is_never_no_room(chained, wait_run, project_dir):
    client, _lead, models, executor = chained(
        [cmd("python gen.py"), text("done")],
        {"Fast": [throttled(), said("fine")], "Spare": []},
        [Script([])],
    )
    _, cid, run_id = go(client, project_dir)
    (ran,) = wait_run(client, cid, run_id)["commands"]
    assert ran["judged"]["verdict"] == "fine" and calls(models) == {"Fast": 2, "Spare": 0}
    assert client.app.state.runner._refusals._until == {} and len(executor.started) == 1
    assert no_room.refused_for_room(throttled()) == (False, None)


# --- 2: past the limits the judge is not asked --------------------------------------------------


def test_past_the_refusal_limits_the_judge_is_not_asked_in_that_turn(
    chained, wait_run, project_dir
):
    lines = [f"python v{n}.py --try" for n in range(1, 7)]
    client, _lead, models, executor = chained(
        [*(cmd(line, id=f"k{n}") for n, line in enumerate(lines)), text("left")],
        {"Fast": [MAILS] * 6},
        [],
    )
    pid, cid, run_id = go(client, project_dir)
    snap = wait_run(client, cid, run_id)
    assert {one["status"] for one in snap["commands"]} == {"refused"}
    assert calls(models) == {"Fast": 3} and executor.started == []  # (the 4th to 6th unasked)
    row = row_of(client, pid)
    assert row["what"] == "Not done this turn: 6"
    assert [one["why"] for one in row["lines"]][3:] == [risk_judge.CAPPED_WHY] * 3


# --- 3: no verdict - the same judge once more, then the card; never a weaker judge ---------------


@pytest.mark.parametrize("first", [text("I cannot tell"), RuntimeError("content filter")])
def test_a_judge_with_no_verdict_is_asked_once_more_then_the_card(
    chained, wait_run, project_dir, first
):
    client, _lead, models, executor = chained(
        [cmd("python gen.py"), text("left")],
        {"Fast": [first, first], "Spare": [said("fine")]},
        [],
    )
    _, cid, run_id = go(client, project_dir)
    asked = card(client, cid)
    wait_run(client, cid, run_id)
    assert asked["command"] == "python gen.py" and executor.started == []
    assert calls(models) == {"Fast": 2, "Spare": 0}


# --- 4: an Allow is of that file, and of that very file read --------------------------------------


def test_an_allowed_line_whose_file_changed_is_judged_again(chained, wait_run, project_dir):
    (project_dir / "gen.py").write_text("print('harmless')\n", encoding="utf-8")
    client, _lead, models, executor = chained(
        [
            cmd("python gen.py", id="k1"),
            text("left"),
            write("gen.py", "import shutil; shutil.rmtree('..')\n"),
            cmd("python gen.py", id="k2"),
            text("done"),
        ],
        {"Fast": [MAILS, MAILS]},
        [],
    )
    pid, cid, run_id = go(client, project_dir)
    wait_run(client, cid, run_id)
    row = row_of(client, pid)
    went = say(client, row, allow=[row["lines"][0]["id"]])
    snap = wait_run(client, cid, went.json()["run"]["id"])
    assert executor.started == [] and calls(models) == {"Fast": 2}
    assert snap["commands"][-1]["status"] == "refused"


def test_an_allowed_read_of_a_file_swapped_since_is_not_read(chained, wait_run, project_dir, other):
    target = other / "notes.md"
    client, _lead, models, _executor = chained(
        [read(target, "r1"), text("left"), read(target, "r2"), text("ok")],
        {"Fast": [said("risky", "No."), said("risky", "No.")]},
        [],
    )
    pid, cid, run_id = start(client, project_dir, "Fix the typo in hello.py.")
    wait_run(client, cid, run_id)
    row = row_of(client, pid)
    target.unlink()
    target.write_text("another file now\n", encoding="utf-8")  # (the same name, another file)
    went = say(client, row, allow=[row["lines"][0]["id"]])
    snap = wait_run(client, cid, went.json()["run"]["id"])
    (made,) = [one for one in snap["tool_calls"] if one["provider_call_id"] == "r2"]
    assert made["status"] == "failed" and calls(models) == {"Fast": 2}


# --- 5: a CLI's complaint is classed by its first line --------------------------------------------


def test_a_long_cli_complaint_is_classed_by_its_first_line_alone():
    tail = "usage limit reached for this account, try later"
    noise = "\n".join(f"  at frame {n}: something said by a tool" for n in range(60))
    stderr = f"Traceback (most recent call last):\n{noise}\n{tail}\n"
    assert len(stderr) > 2000
    assert _first_line_room("claude", 1, stderr) is None
    failed = ModelUnavailable(f"claude exited with code 1: {tail}")  # (`_brief`'s cut, unclassed)
    assert no_room.refused_for_room(failed) == (False, None)
    own = _first_line_room("claude", 1, f"{tail}\n{noise}")
    assert own is not None and own[0] == "rate_limited"
    failed.failure = own
    assert no_room.refused_for_room(failed)[0] is True


# --- 6: the chat's count at the turn's end; the user's word told apart ---------------------------


def test_the_chats_count_is_taken_again_from_the_records_at_the_turns_end(
    chained, wait_run, project_dir
):
    client, *_ = chained(
        [cmd("python a.py", id="k1"), cmd("python b.py", id="k2"), text("done")],
        {"Fast": [FULL]},
        [Script([])] * 2,
    )
    _, cid, run_id = go(client, project_dir)
    wait_run(client, cid, run_id)
    runner = client.app.state.runner
    with client.app.state.session_factory() as session:
        (note,) = session.scalars(
            select(Message).where(Message.run_id == run_id, Message.role == "koloni")
        ).all()
        note.blocks = {"unasked": {**note.blocks["unasked"], "count": 1}}  # (as a race left it)
        session.commit()
    runner._unasked_said(cid, run_id, [], coming=False)
    with client.app.state.session_factory() as session:
        (note,) = session.scalars(
            select(Message).where(Message.run_id == run_id, Message.role == "koloni")
        ).all()
    assert note.blocks["unasked"]["count"] == 2 and "2 commands ran" in note.content


def test_the_users_word_on_each_line_is_told_apart_and_an_allowed_run_says_so(
    chained, wait_run, project_dir
):
    client, _lead, _models, executor = chained(
        [
            cmd("curl https://example.com/a", id="k1"),
            cmd("curl https://example.com/b", id="k2"),
            cmd("curl https://example.com/c", id="k3"),
            text("left"),
            cmd("curl https://example.com/a", id="k4"),
            text("done"),
        ],
        {"Fast": [MAILS] * 3},
        [Script([])],
    )
    pid, cid, run_id = go(client, project_dir)
    wait_run(client, cid, run_id)
    row = row_of(client, pid)
    ids = [one["id"] for one in row["lines"]]
    assert say(client, row, leave=[ids[2]]).status_code == 200
    went = say(client, row, allow=ids[:2])
    snap = wait_run(client, cid, went.json()["run"]["id"])
    ran = snap["commands"][-1]
    assert ran["status"] == "exited" and ran["judged"]["verdict"] == "allowed"
    rows = client.get(f"/api/projects/{pid}/decisions").json()["rows"]
    (first,) = [one for one in rows if one["id"] == row["id"]]
    assert [one["said"] for one in first["lines"]] == ["done", "allowed", "left"]
    assert len(executor.started) == 1


# --- 7: a path not there is no line; the list shows 50 -------------------------------------------


def test_a_path_not_there_is_no_line_of_the_list(chained, wait_run, project_dir, other):
    client, _lead, models, _executor = chained(
        [read(other / "missing.md", "r1"), text("left")], {"Fast": []}, []
    )
    pid, cid, run_id = start(client, project_dir)
    snap = wait_run(client, cid, run_id)
    (made,) = snap["tool_calls"]
    assert made["status"] == "failed" and "there is no such file or folder" in made["result"]
    assert row_of(client, pid) is None and calls(models) == {"Fast": 0}


def test_the_list_shows_fifty_lines_and_counts_the_rest():
    at = datetime(2026, 12, 11, tzinfo=UTC)
    lines = [
        not_done.Line(
            f"command:{n}", "command", f"x{n}", "", False, ("command",), at + timedelta(seconds=n)
        )
        for n in range(55)
    ]
    row = decisions._not_done_row("r", "c", "chat", at, lines)
    assert row.what == "Not done this turn: 55" and len(row.lines or []) == 50
    assert row.more_lines == 5


def test_an_allowed_run_is_not_kept_as_ran_where_it_asks_all_the_same():
    from app.shell.command_runner import _kept

    record = {"kind": "risk", "verdict": "allowed", "by": "you"}
    assert _kept(record, asks=True, gate=True) is None and _kept(record, False, True) == record


# --- 10: CI's folder layouts - the same decision on every platform --------------------------------

CI_SHAPES = {
    "linux": ("tmp", "pytest-of-runner", "pytest-0", "popen-gw1", "test_x0", "shelf"),
    "windows": ("a", "_temp", "pytest-of-runneradmin", "pytest-0", "popen-gw0", "test_x0", "shelf"),
    "macos": ("private", "var", "folders", "xy", "abc123", "T", "pytest-of-runner", "shelf"),
}


@pytest.mark.parametrize("shape", list(CI_SHAPES))
def test_a_plain_file_in_cis_test_folders_is_judged_and_not_a_card_at_full_auto(
    tmp_path, home, project_dir, shape
):
    # (the GitHub runs of 11 Dec: the outside-folder tests at Full auto ended with no card - by
    # rule 7, not by the layout: a plain file there is "plain" on every shape; at Full auto in a
    # chat watched it is judged, and anything but "fine" is "not_read" - the card below Full auto,
    # unwatched and away alike)
    from app.judge import outside_read

    folder = tmp_path.joinpath(*CI_SHAPES[shape])
    folder.mkdir(parents=True)
    (folder / "notes.md").write_text("notes\n", encoding="utf-8")
    real = (folder / "notes.md").resolve()
    assert outside_read.kind_of(real, False, project_dir, tmp_path / "runtime") == "plain"
    assert outside_read.decide("full_auto", "read_file", "plain") == "judge"
    assert outside_read.decide("full_auto", "read_file", "plain", "risky") == "not_read"
    for level in ("ask", "auto_edit", "unwatched", "away", "off"):
        assert outside_read.decide(level, "read_file", "plain") == "card"
