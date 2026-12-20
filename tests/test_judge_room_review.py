"""The adversarial review of 0.1.13's judge (11 Dec 2026), each finding pinned: a throttle the client
would retry is no want of room; past the refusal limits the judge is not asked; a judge with no
verdict is asked once more, never a weaker one; a CLI's long complaint is classed by its first line
alone; the chat's count is taken again at the turn's end; a read of a path not there asks no judge.
(Its findings on "Not done this turn" and its Allow went with them in 0.2.1.)"""

import os
import stat
import threading

import pytest
from sqlalchemy import select

from app.agent.not_done_mixin import NONE_PREFIX, identity
from app.agent.risk_judge_mixin import LATE, UNLOOKED
from app.db.models import Message
from app.judge import no_room, risk_judge
from app.llm.model_cli import _first_line_room
from app.llm.model_client import ModelUnavailable
from tests.conftest import scaled
from tests.fakes import Script
from tests.test_agent_commands import cmd
from tests.test_chat_flow import text
from tests.test_full_auto_judge import _no_python_path, go, said  # noqa: F401
from tests.test_full_auto_judge_no_room import FULL, calls, chained  # noqa: F401  (a fixture)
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
    _, cid, run_id = go(client, project_dir)
    snap = wait_run(client, cid, run_id)
    assert {one["status"] for one in snap["commands"]} == {"refused"}
    assert calls(models) == {"Fast": 3} and executor.started == []  # (the 4th to 6th unasked)
    # (each refusal stays on its command's record: the judge's three, then KOLONİ's three)
    whys = sorted(one["judged"]["why"] for one in snap["commands"])
    assert whys.count(risk_judge.CAPPED_WHY) == 3, whys


# --- 3: no verdict - the same judge once more, then the card; never a weaker judge ---------------


@pytest.mark.parametrize("first", [text("I cannot tell"), RuntimeError("content filter")])
def test_a_judge_with_no_verdict_is_asked_once_more_then_it_runs_unasked(
    chained, wait_run, project_dir, first
):
    # (never another judge: only a refusal for room moves on; 0.2.1 - no card: it runs)
    client, _lead, models, executor = chained(
        [cmd("python gen.py"), text("left")],
        {"Fast": [first, first], "Spare": [said("fine")]},
        [Script([])],
    )
    _, cid, run_id = go(client, project_dir)
    (ran,) = wait_run(client, cid, run_id)["commands"]
    assert ran["status"] == "exited" and ran["judged"]["verdict"] == "unasked"
    assert calls(models) == {"Fast": 2, "Spare": 0}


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


# --- 6: the chat's count at the turn's end ------------------------------------------------------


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


# --- 7: a read of a path not there asks no judge -------------------------------------------------


def test_a_read_of_a_path_not_there_fails_and_asks_no_judge(chained, wait_run, project_dir, other):
    client, _lead, models, _executor = chained(
        [read(other / "missing.md", "r1"), text("left")], {"Fast": []}, []
    )
    _, cid, run_id = start(client, project_dir)
    snap = wait_run(client, cid, run_id)
    (made,) = snap["tool_calls"]
    assert made["status"] == "failed" and "there is no such file or folder" in made["result"]
    assert calls(models) == {"Fast": 0}


# --- round 2 of the review (11 Dec) ---------------------------------------------------------------


@pytest.mark.parametrize("second", [text("I cannot tell"), "hang"])
def test_a_refusal_for_room_then_no_verdict_from_the_next_judge_is_no_room(
    chained, wait_run, project_dir, monkeypatch, second
):
    # (the border between "no answer" and "no room": only every judge refused for room is the
    # latter - here its record says the next judge gave no verdict)
    from tests.test_full_auto_judge import hang

    monkeypatch.setattr(risk_judge, "API_SECONDS", 0.2)
    step = hang if second == "hang" else second
    client, _lead, models, executor = chained(
        [cmd("python gen.py"), text("left")], {"Fast": [FULL], "Spare": [step, step]}, [Script([])]
    )
    _, cid, run_id = go(client, project_dir)
    (ran,) = wait_run(client, cid, run_id)["commands"]
    assert ran["judged"]["verdict"] == "unasked" and "no room" not in ran["judged"]["why"]
    assert len(executor.started) == 1 and calls(models) == {"Fast": 1, "Spare": 2}


def test_a_first_try_that_times_out_and_a_retry_that_raises_runs_it_unasked(
    chained, wait_run, project_dir, monkeypatch
):
    # (any exception of the second try - not only a provider's - is no answer: it runs, its
    # record saying why the first gave none)
    from tests.test_full_auto_judge import hang

    monkeypatch.setattr(risk_judge, "API_SECONDS", 0.2)
    client, _lead, models, executor = chained(
        [cmd("python gen.py"), text("left")], {"Fast": [hang, IndexError("pop")]}, [Script([])]
    )
    _, cid, run_id = go(client, project_dir)
    (ran,) = wait_run(client, cid, run_id)["commands"]
    assert ran["judged"]["why"] == UNLOOKED.format(why=LATE) and len(executor.started) == 1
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


# --- round 3 of the review (11 Dec) ---------------------------------------------------------------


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


def _hooked(tmp_path, *uses):
    """A watch whose CLI's hook said these calls of `read_file` (`USED_INSIDE`): a tool use's id
    for its sub-agent's, "" for the Lead's own; and whose each of the identical calls is taken as."""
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
    sub = "call-of-sub"
    assert _hooked(tmp_path, "toolu_a", "toolu_b") == [sub, sub]
    # (and the Lead's identical one beside them: taken first)
    assert _hooked(tmp_path, "toolu_a", "toolu_b", "") == [None, sub, sub]
    assert _hooked(tmp_path, "toolu_a", "") == [None, sub]
    assert _hooked(tmp_path, "") == [None]
    assert _hooked(tmp_path) == [None]  # (no hook said: Codex, Copilot)
