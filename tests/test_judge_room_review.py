"""The adversarial review of 0.1.13's judge (11 Dec 2026), each finding pinned: a throttle the client
would retry is no want of room; past the refusal limits the judge is not asked; a judge with no
verdict is asked once more, never a weaker one; an Allow is of that line AND that file (that read of
that very file); a CLI's long complaint is classed by its first line alone; the chat's count is
taken again at the turn's end; a path not there is no line of the list, which shows 50."""

import os
import stat
import threading
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.agent.not_done_mixin import NONE_PREFIX, identity
from app.db.models import Message
from app.judge import no_room, risk_judge
from app.llm.model_cli import _first_line_room
from app.llm.model_client import ModelUnavailable
from app.nights import decisions, not_done
from tests.conftest import scaled
from tests.fakes import Script
from tests.keyed import OWN
from tests.test_agent_commands import cmd
from tests.test_agent_writes import write
from tests.test_chat_flow import text
from tests.test_claude_native import claude_app  # noqa: F401  (a fixture)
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


# --- round 2 of the review (11 Dec) ---------------------------------------------------------------


def test_an_allowed_read_of_a_file_rewritten_in_place_is_not_read(
    chained, wait_run, project_dir, other
):
    target = other / "notes.md"
    client, _lead, models, _executor = chained(
        [read(target, "r1"), text("left"), read(target, "r2"), text("ok")],
        {"Fast": [said("risky", "No."), said("risky", "No.")]},
        [],
    )
    pid, cid, run_id = start(client, project_dir, "Fix the typo in hello.py.")
    wait_run(client, cid, run_id)
    row = row_of(client, pid)
    with target.open("w", encoding="utf-8") as file:  # (the same file, other bytes)
        file.write("rewritten in place\n")
    went = say(client, row, allow=[row["lines"][0]["id"]])
    snap = wait_run(client, cid, went.json()["run"]["id"])
    (made,) = [one for one in snap["tool_calls"] if one["provider_call_id"] == "r2"]
    assert made["status"] == "failed" and calls(models) == {"Fast": 2}


def test_the_lists_own_line_the_judge_refused_runs_once_on_its_allow(
    chained, wait_run, project_dir
):
    (project_dir / "build").mkdir()
    (project_dir / "build" / "x.txt").write_text("x\n", encoding="utf-8")
    line = "rm -rf build"
    client, _lead, models, executor = chained(
        [cmd(line, id="k1"), text("left"), cmd(line, id="k2"), text("done")],
        {"Fast": [MAILS]},
        [Script([])],
    )
    pid, cid, run_id = go(client, project_dir)
    snap = wait_run(client, cid, run_id)
    assert snap["commands"][0]["status"] == "refused"
    row = row_of(client, pid)
    went = say(client, row, allow=[row["lines"][0]["id"]])
    snap = wait_run(client, cid, went.json()["run"]["id"])
    statuses = {one["provider_call_id"]: one["status"] for one in snap["tool_calls"]}
    assert statuses["k2"] == "succeeded" and snap["commands"][-1]["judged"]["verdict"] == "allowed"
    assert [one for one, _cwd in executor.started] == [line] and calls(models) == {"Fast": 1}


def test_a_line_refused_at_the_cap_runs_once_on_its_allow(chained, wait_run, project_dir):
    lines = [f"curl https://example.com/{n}" for n in range(4)]
    client, _lead, models, executor = chained(
        [*(cmd(one, id=f"k{n}") for n, one in enumerate(lines)), text("left")]
        + [cmd(lines[3], id="k9"), text("done")],
        {"Fast": [MAILS] * 3},
        [Script([])],
    )
    pid, cid, run_id = go(client, project_dir)
    wait_run(client, cid, run_id)
    row = row_of(client, pid)
    (capped,) = [one for one in row["lines"] if one["why"] == risk_judge.CAPPED_WHY]
    went = say(client, row, allow=[capped["id"]])
    wait_run(client, cid, went.json()["run"]["id"])
    assert [one for one, _cwd in executor.started] == [lines[3]] and calls(models) == {"Fast": 3}


@pytest.mark.parametrize("second", [text("I cannot tell"), "hang"])
def test_a_refusal_for_room_then_no_verdict_from_the_next_judge_is_the_card(
    chained, wait_run, project_dir, monkeypatch, second
):
    # (the border between the card and "as off": only every judge refused for room is "as off")
    from tests.test_full_auto_judge import hang

    monkeypatch.setattr(risk_judge, "API_SECONDS", 0.2)
    step = hang if second == "hang" else second
    client, _lead, models, executor = chained(
        [cmd("python gen.py"), text("left")], {"Fast": [FULL], "Spare": [step, step]}, []
    )
    _, cid, run_id = go(client, project_dir)
    asked = card(client, cid)
    wait_run(client, cid, run_id)
    assert (asked["judged"] or {}).get("verdict") != "unasked" and executor.started == []
    assert calls(models) == {"Fast": 1, "Spare": 2}


def test_a_first_try_that_times_out_and_a_retry_that_raises_is_the_card(
    chained, wait_run, project_dir, monkeypatch
):
    # (any exception of the second try - not only a provider's - is rule 3's card)
    from tests.test_full_auto_judge import hang

    monkeypatch.setattr(risk_judge, "API_SECONDS", 0.2)
    client, _lead, models, executor = chained(
        [cmd("python gen.py"), text("left")], {"Fast": [hang, IndexError("pop")]}, []
    )
    _, cid, run_id = go(client, project_dir)
    asked = card(client, cid)
    wait_run(client, cid, run_id)
    assert asked["danger"] == "KOLONİ's judge: it did not answer in time" and executor.started == []
    assert calls(models) == {"Fast": 2}


def test_a_nan_wait_is_no_wait(chained, wait_run, project_dir):
    client, _lead, models, executor = chained(
        [cmd("python gen.py"), text("done")],
        {"Fast": [throttled(float("nan")), said("fine")]},
        [Script([])],
    )
    _, cid, run_id = go(client, project_dir)
    (ran,) = wait_run(client, cid, run_id, 10)["commands"]
    assert ran["judged"]["verdict"] == "fine" and calls(models) == {"Fast": 2}


def test_qoders_measured_words_on_its_first_line_are_a_refusal_for_room():
    # (the wording seen in a live run, 25 Oct 2026: `limits._LIMIT`)
    said_ = _first_line_room("Qoder", 1, "You've reached your credit usage limit\nmore lines\n")
    assert said_ is not None and said_[0] == "rate_limited"
    failed = ModelUnavailable("Qoder exited with code 1: more lines")
    failed.failure = said_
    assert no_room.refused_for_room(failed)[0] is True


def test_the_turns_end_is_never_held_by_its_line_of_unasked_commands(
    chained, wait_run, project_dir, monkeypatch, caplog
):
    from app.agent.judge_room_mixin import JudgeRoomMixin

    real = JudgeRoomMixin._unasked_said

    def broken(self, cid, run_id, names, coming=True):
        if not coming:
            raise RuntimeError("the database is gone")
        return real(self, cid, run_id, names, coming)

    monkeypatch.setattr(JudgeRoomMixin, "_unasked_said", broken)
    client, *_ = chained([cmd("python a.py"), text("done")], {"Fast": [FULL]}, [Script([])])
    _, cid, run_id = go(client, project_dir)
    snap = wait_run(client, cid, run_id)
    run = next(one for one in snap["runs"] if one["id"] == run_id)
    assert run["status"] == "completed", run
    assert "not said anew" in caplog.text


def test_allow_all_covers_the_lines_past_the_fifty_shown(chained, wait_run, project_dir):
    from app.db.models import Command

    client, *_ = chained([cmd("curl https://example.com/0"), text("left")], {"Fast": [MAILS]}, [])
    pid, cid, run_id = go(client, project_dir)
    snap = wait_run(client, cid, run_id)
    with client.app.state.session_factory() as session:
        first = session.get_one(Command, snap["commands"][0]["id"])
        for n in range(1, 55):
            session.add(
                Command(
                    run_id=run_id,
                    agent_id=first.agent_id,
                    command=f"curl https://example.com/{n}",
                    cwd=first.cwd,
                    location=first.location,
                    timeout_seconds=first.timeout_seconds,
                    status="refused",
                    judged={**first.judged},
                )
            )
        session.commit()
    row = row_of(client, pid)
    assert (len(row["lines"]), row["more_lines"], len(row["open_ids"])) == (50, 5, 55)
    left = say(client, row)
    assert left.status_code == 404  # (nothing named)
    run = row["id"].split(":", 1)[1]
    done = client.post(
        f"/api/decisions/not-done/{run}", json={"leave": row["open_ids"]}, headers=OWN
    )
    assert done.status_code == 200, done.text
    row = row_of(client, pid)
    assert row["seen"] is True and row["open_ids"] == []


# --- round 3 of the review (11 Dec) ---------------------------------------------------------------


def test_an_all_names_the_lines_the_page_held_and_a_later_one_is_untouched(
    chained, wait_run, project_dir
):
    from app.db.models import Command

    client, *_ = chained(
        [cmd("curl https://example.com/a"), cmd("curl https://example.com/b"), text("left")]
        + [text("ok")],
        {"Fast": [MAILS, MAILS]},
        [],
    )
    pid, cid, run_id = go(client, project_dir)
    snap = wait_run(client, cid, run_id)
    row = row_of(client, pid)  # (the page reads two)
    assert len(row["allow_ids"]) == 2
    with client.app.state.session_factory() as session:  # (a third refused meanwhile)
        first = session.get_one(Command, snap["commands"][0]["id"])
        late = Command(
            run_id=run_id,
            agent_id=first.agent_id,
            command="curl https://example.com/late",
            cwd=first.cwd,
            location=first.location,
            timeout_seconds=first.timeout_seconds,
            status="refused",
            judged={**first.judged},
        )
        session.add(late)
        session.commit()
        late_id = f"command:{late.id}"
    went = say(client, row, allow=row["allow_ids"])
    wait_run(client, cid, went.json()["run"]["id"])
    now = row_of(client, pid)
    (open_now,) = now["open_ids"]
    assert open_now == late_id  # (untouched: never named)
    stale = say(client, now, allow=[row["allow_ids"][0], late_id])
    assert stale.status_code == 409 and stale.json()["detail"]["open"] == [late_id]
    assert row_of(client, pid)["open_ids"] == [late_id]  # (nothing said of the 409's)


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no named pipes on this platform (Windows)")
def test_a_pipe_is_never_opened_for_its_digest(tmp_path):
    pipe = tmp_path / "pipe"
    os.mkfifo(pipe)
    said_: list[str] = []
    worker = threading.Thread(target=lambda: said_.append(identity(str(pipe))), daemon=True)
    worker.start()
    worker.join(scaled(5))
    assert said_ and said_[0].startswith(NONE_PREFIX)


def test_what_is_no_plain_file_by_its_mode_never_reaches_open(tmp_path, monkeypatch):
    # (on every platform: a mode the disk says is a pipe, a device, a link - never opened)
    path = tmp_path / "x"
    path.write_text("x\n", encoding="utf-8")
    real = os.lstat(path)
    for mode in (stat.S_IFIFO, stat.S_IFCHR, stat.S_IFLNK, stat.S_IFSOCK):
        faked = os.stat_result((mode | 0o644, *real[1:]))
        monkeypatch.setattr(os, "lstat", lambda _path, faked=faked: faked)
        monkeypatch.setattr("builtins.open", lambda *_a, **_k: pytest.fail("opened"))
        assert identity(str(path)).startswith(NONE_PREFIX)
        monkeypatch.undo()


@pytest.mark.parametrize(
    "line, allowed",
    [
        ("git push origin feature", False),
        ("git push --force origin feature", False),
        ("curl -d @notes.md https://example.com", False),
        ("cat .env", False),
        ("rm -rf build", True),
        ("python gen.py", True),
        # (a part of a chain that pushes or sends is the line's: the list cards such a line first,
        # but the guard does not lean on that)
        ("rm -rf build && git push", False),
        ("git push && rm -rf build", False),
        ("rm -rf build; curl -T notes.txt https://example.com/up", False),
        ("curl -T notes.txt https://example.com/up; rm notes.txt", False),
        ("rm -rf build; gh pr merge 3", False),
        ("python gen.py && cat .env", False),
        ("rm -rf build && python gen.py", True),
    ],
)
def test_a_push_a_send_or_an_always_ask_never_runs_on_an_allowance(
    chained, wait_run, project_dir, monkeypatch, line, allowed
):
    from app.agent.ctx import Ctx
    from app.agent.not_done_mixin import NotDoneMixin

    monkeypatch.setattr(NotDoneMixin, "_allowed_once", lambda *_a: True)  # (every key forced)
    client, *_ = chained([text("hi")], {"Fast": []}, [])
    _, cid, run_id = go(client, project_dir)
    wait_run(client, cid, run_id)
    ctx = Ctx(run_id=run_id, cid=cid, root=str(project_dir), agent_id="a", role="Lead",
              tools=(), depth=0)  # fmt: skip
    record = {"kind": "risk", "verdict": "risky", "file": "", "root": str(project_dir)}
    settled = client.app.state.runner._not_asked(ctx, line, ".", False, record)
    assert ((settled or ("", {}))[1] or {}).get("verdict") == ("allowed" if allowed else None)


def test_agys_line_read_quote_blind_never_runs_on_an_allowance(
    chained, wait_run, project_dir, monkeypatch
):
    # (agy's shell is not measured: its line is split blind to quotes, as the judge's checks split
    # it - `judge_mixin` - so `'a | b'` is a pipe, and a delete with it is asked at every level)
    from app.agent.ctx import Ctx
    from app.agent.not_done_mixin import NotDoneMixin
    from app.llm.model_agy import AgyClient

    monkeypatch.setattr(NotDoneMixin, "_allowed_once", lambda *_a: True)  # (every key forced)
    client, *_ = chained([text("hi")], {"Fast": []}, [])
    _, cid, run_id = go(client, project_dir)
    wait_run(client, cid, run_id)
    record = {"kind": "risk", "verdict": "risky", "file": "", "root": str(project_dir)}
    line = "rm -rf 'a | b'"
    for model, allowed in ((None, True), (AgyClient(launcher=["no-such-agy"]), False)):
        ctx = Ctx(run_id=run_id, cid=cid, root=str(project_dir), agent_id="a", role="Lead",
                  tools=(), depth=0, model=model)  # fmt: skip
        settled = client.app.state.runner._not_asked(ctx, line, ".", False, record)
        verdict = ((settled or ("", {}))[1] or {}).get("verdict")
        assert verdict == ("allowed" if allowed else None), model


def test_a_cli_leads_own_sub_agent_never_spends_its_allowance(
    claude_app, wait_run, project_dir, monkeypatch
):
    # (Claude Code's Agent tool: its sub-agent's calls come under the Lead's own ctx, depth 0 -
    # the call's `under` says whose it is. The Lead's line runs on the Allow; the sub-agent's
    # identical one is judged as with none.)
    from app.agent.not_done_mixin import NotDoneMixin
    from app.agent.risk_judge_mixin import RiskJudgeMixin
    from tests.test_claude_native import AGENT, NOTIFIED, SUB
    from tests.test_claude_native import start as start_claude

    spent, judged = [], []

    def allowed_once(self, ctx, key):
        spent.append(key[1])
        return True  # (every key forced: the Lead's Allow for any line)

    async def asked(self, ctx, command, cwd, seen, key, record, *_a, **_k):
        judged.append(command)
        return "", {**record, "verdict": "fine"}

    monkeypatch.setattr(NotDoneMixin, "_allowed_once", allowed_once)
    monkeypatch.setattr(RiskJudgeMixin, "_risk_asked", asked)
    line = {"tool": "Bash", "input": {"command": "python gen.py"}, "result": "made"}
    client, provider, _ = claude_app(
        [
            line,
            {**AGENT},
            {**line, **SUB},
            {"say": "Made.", **SUB},
            {"system": {**NOTIFIED["system"], "summary": "Made."}},
            {"say": "Done."},
        ]
    )
    cid, run_id = start_claude(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert (spent, judged) == (["python gen.py"], ["python gen.py"])


@pytest.mark.parametrize("case", ["late", "Skill", "Workflow", "unseen"])
def test_a_cli_sub_agents_call_koloni_cannot_place_never_spends(
    claude_app, wait_run, project_dir, monkeypatch, case
):
    # (A review's cases: the sub-agent's tool use announced on the stream 0.4 s after it asks -
    # its `can_use_tool` announces it first, with no parent -; and a call whose parent is a tool
    # use KOLONİ does not know as a sub-agent's start - a Skill, a Workflow, none seen. In each the
    # hook's `agent_type` - Claude Code's word on a sub-agent's tool use - says whose it is.)
    import asyncio

    from app.agent.not_done_mixin import NotDoneMixin
    from app.agent.observe_mixin import ObserveMixin
    from app.agent.risk_judge_mixin import RiskJudgeMixin
    from tests.test_claude_native import AGENT, NOTIFIED, SUB
    from tests.test_claude_native import start as start_claude

    spent, judged, later = [], [], []

    def allowed_once(self, ctx, key):
        spent.append(key[1])
        return True

    async def asked(self, ctx, command, cwd, seen, key, record, *_a, **_k):
        judged.append(command)
        return "", {**record, "verdict": "fine"}

    real_use = ObserveMixin._observe_use

    async def observe_use(self, ctx, transcript, watch, phase, item, kind):
        if case == "late" and phase == "announced" and item.get("parent"):

            async def behind():
                await asyncio.sleep(0.4)
                await real_use(self, ctx, transcript, watch, phase, item, kind)

            later.append(asyncio.ensure_future(behind()))
            return None
        return await real_use(self, ctx, transcript, watch, phase, item, kind)

    monkeypatch.setattr(NotDoneMixin, "_allowed_once", allowed_once)
    monkeypatch.setattr(RiskJudgeMixin, "_risk_asked", asked)
    monkeypatch.setattr(ObserveMixin, "_observe_use", observe_use)
    line = {"tool": "Bash", "input": {"command": "python gen.py"}, "result": "made"}
    if case == "late":
        inner = {**line, **SUB, "agent_type": "general-purpose"}
        script = [line, {**AGENT}, inner, {"say": "Made.", **SUB}, NOTIFIED]
    else:
        started = {"tool": case, "id": "toolu_sub", "result": "ok", "input": {"skill": "x"}}
        inner = {**line, "parent": "toolu_sub", "agent_type": "general-purpose"}
        script = [line, *([] if case == "unseen" else [started]), inner]
    client, provider, _ = claude_app([*script, {"say": "Done."}])
    cid, run_id = start_claude(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert (spent, judged) == (["python gen.py"], ["python gen.py"])


def _hooked(tmp_path, *uses):
    """A watch whose CLI's hook said these calls of `read_file` (`USED_INSIDE`): a tool use's id
    for its sub-agent's, "" for the Lead's own; and how each of three identical calls is taken -
    (whose, whether a sub-agent's waits: then it spends no allowance)."""
    import json

    from app.agent.ctx import _Watch, inside_key
    from app.workspace.project_view import ProjectView

    watch = _Watch(ProjectView(tmp_path))
    watch.subs, watch.at_work = {"toolu_sub": "call-of-sub"}, {"toolu_sub"}
    args = json.dumps({"path": "C:/other/notes.md"})
    for use in uses:
        if use:
            watch.inside[use] = "toolu_sub"
        watch.koloni_inside.setdefault(inside_key("read_file", json.loads(args)), []).append(use)
    return [watch.koloni_under("read_file", args) for _ in range(len(uses) or 1)]


def test_two_identical_calls_of_kolonis_tool_from_a_sub_agent_are_both_its_own(tmp_path):
    # (One slot per tool and input took the second for the Lead's: a queue, taken in order.)
    sub = ("call-of-sub", True)
    assert _hooked(tmp_path, "toolu_a", "toolu_b") == [sub, sub]
    # (and the Lead's identical one beside them: taken first, spending none while they wait)
    assert _hooked(tmp_path, "toolu_a", "toolu_b", "") == [(None, True), sub, sub]


def test_while_a_sub_agents_call_waits_no_identical_call_spends(tmp_path):
    # (Its hook, then the Lead's identical call - its hook too -, then its own call: which is
    # whose is not told apart, so neither spends; both are judged. Fails closed.)
    assert _hooked(tmp_path, "toolu_a", "") == [(None, True), ("call-of-sub", True)]
    # (with no sub-agent's waiting, the Lead's own spends as before)
    assert _hooked(tmp_path, "") == [(None, False)]
    assert _hooked(tmp_path) == [(None, False)]  # (no hook said: Codex, Copilot)


def test_a_cli_leads_own_sub_agent_spends_none_through_kolonis_tools_either(
    claude_app, wait_run, project_dir, other, monkeypatch
):
    # (KOLONİ's own read_file - bridged to a CLI started read-only -, called from inside Claude
    # Code's own sub-agent, runs under the Lead's ctx too: `Watch.koloni_under` says whose. The
    # Lead's outside read goes through on its Allow; the sub-agent's identical one is judged.)
    from app.agent import native_mixin
    from app.agent.not_done_mixin import NotDoneMixin
    from app.agent.outside_mixin import OutsideMixin
    from tests.test_claude_native import AGENT, NOTIFIED
    from tests.test_claude_native import start as start_claude

    spent, judged = [], []

    class Every(dict):  # (every read allowed, each spend seen; its record none)
        def __contains__(self, _run_id):
            return True

        def get(self, *_a):
            return self

        def pop(self, key, *_a):
            spent.append(key[:2])
            return f"{key[0]}:none"

    async def read_asked(self, ctx, asked, real, kind):
        judged.append(("read", asked[0]))
        return {"verdict": "fine", "why": "", "model": "m"}

    monkeypatch.setattr(native_mixin, "reads_only", lambda *_a: True)
    monkeypatch.setattr(NotDoneMixin, "_allowances", property(lambda _self: Every()))
    monkeypatch.setattr(OutsideMixin, "_read_asked", read_asked)
    read = {"koloni": "read_file", "args": {"path": str(other / "notes.md")}}
    inside = {"parent": "toolu_sub", "agent_type": "general-purpose"}
    client, provider, _ = claude_app(
        [read, {**AGENT}, {**read, **inside}, NOTIFIED, {"say": "Done."}]
    )
    cid, run_id = start_claude(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    calls = [(c["name"], c["status"], c["parent_call_id"] is not None) for c in snap["tool_calls"]]
    assert ("read_file", "succeeded", True) in calls, calls  # (the sub-agent's, under it)
    assert (spent, judged) == ([("read", "read_file")], [("read", "read_file")]), calls


@pytest.mark.parametrize("refused_by", ["Lead", "Coder"])
def test_only_the_going_on_turns_lead_spends_an_allowance(
    chained, wait_run, project_dir, refused_by
):
    from tests.test_spawn import spawn

    line = "curl https://example.com/x"
    first = (
        {"Lead": [cmd(line, id="k1"), text("left")]}
        if refused_by == "Lead"
        else {
            "Lead": [spawn("Coder", "fetch it", "s0"), text("left")],
            "Coder": [cmd(line, id="k1"), text("refused")],
        }  # fmt: skip
    )
    lead = first["Lead"] + [spawn("Coder", "fetch it", "s1"), cmd(line, id="k3"), text("done")]
    coder = first.get("Coder", []) + [cmd(line, id="k2"), text("tried")]
    client, _lead, models, executor = chained(
        {"Lead": lead, "Coder": coder}, {"Fast": [MAILS, MAILS]}, [Script([])]
    )
    pid, cid, run_id = go(client, project_dir)
    wait_run(client, cid, run_id)
    row = row_of(client, pid)
    went = say(client, row, allow=row["allow_ids"])
    snap = wait_run(client, cid, went.json()["run"]["id"])
    statuses = {one["provider_call_id"]: one["status"] for one in snap["tool_calls"]}
    # (the sub-agent's try is judged - refused -; the Lead's then runs on the Allow)
    assert statuses["k2"] != "succeeded" and statuses["k3"] == "succeeded", statuses
    assert calls(models) == {"Fast": 2} and len(executor.started) == 1
