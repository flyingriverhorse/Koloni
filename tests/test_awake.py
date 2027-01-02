"""This computer stays awake while agents work (`app.awake`): each system asked its own way, and let
go as the work ends, waits for the user, is switched off, or KOLONİ closes. No real system is asked:
`conftest.no_computer_is_kept_awake`, and the stand-ins here."""

import os
import time

import pytest

from app import awake
from app.db.models import Flag
from tests.conftest import Gate, scaled
from tests.test_chat_flow import text
from tests.test_spawn import call, step
from tests.turn_helpers import run_of, setup

EVIL = {"Origin": "http://evil.example"}


class Child:
    """A stand-in for what holds a system awake while it runs."""

    def __init__(self, line, **given):
        self.line, self.code, self.closed = line, None, False

    def poll(self):
        return self.code

    def terminate(self):
        self.code = -15

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.closed = True


@pytest.fixture
def system(monkeypatch):
    """What each system was asked, in order: Windows' states and the children started."""
    asked: list = []

    def start(line, **given):
        asked.append(Child(line, **given))
        return asked[-1]

    monkeypatch.setattr(awake, "_tell_windows", lambda state: asked.append(state) or 0x80000000)
    monkeypatch.setattr(awake, "_start", start)
    monkeypatch.setattr(awake, "which", lambda name: f"/bin/{name}")
    return asked


def test_windows_is_asked_once_as_work_begins_and_once_as_it_ends(system):
    work = [False]
    one = awake.Awake(lambda: work[0], on=True, platform="win32")
    one.look()
    assert (system, one.holds) == ([], False)
    work[0] = True
    one.look()
    one.look()
    # the system alone, never the screen (0x2)
    assert (system, one.holds) == ([0x80000001], True)
    one.on = False  # the switch, off in the middle of the work
    one.look()
    assert (system, one.holds) == ([0x80000001, 0x80000000], False)


@pytest.mark.parametrize(
    ("platform", "line"),
    [
        ("darwin", ["caffeinate", "-i", "-w", str(os.getpid())]),
        ("linux", ["systemd-inhibit", "--what=idle:sleep"]),
    ],
)
def test_elsewhere_a_child_holds_it_and_is_ended_with_the_work(system, platform, line):
    work = [True]
    one = awake.Awake(lambda: work[0], on=True, platform=platform)
    one.look()
    one.look()
    (child,) = system
    assert (child.line[: len(line)], one.holds) == (line, True)
    work[0] = False
    one.look()
    assert (child.code, child.closed, one.holds) == (-15, True, False)


def test_a_system_that_refuses_is_not_asked_again_and_nothing_is_said_to_be_held(
    system, monkeypatch
):
    one = awake.Awake(lambda: True, on=True, platform="linux")
    one.look()
    system[0].code = 1  # no logind: it ends at once
    one.look()
    one.look()
    assert (len(system), one.can, one.holds) == (1, False, False)
    monkeypatch.setattr(awake, "which", lambda name: None)
    assert awake.Awake(lambda: True, on=True, platform="linux").can is False
    monkeypatch.setattr(awake, "_tell_windows", lambda state: 0)
    one = awake.Awake(lambda: True, on=True, platform="win32")
    one.look()
    assert (one.can, one.holds) == (False, False)


def test_it_holds_while_an_answer_works_not_while_it_waits_for_you_nor_after(
    system, make_client, wait_run, project_dir, monkeypatch
):
    monkeypatch.setattr(awake, "EVERY", 0.02)
    first, last = Gate(), Gate()
    asks = step(call("ask_user", {"question": "Which one?"}, "q1"))
    client, _model, _pid, cid = setup(
        make_client,
        project_dir,
        {"Lead": [first.step(asks), last.step(text("done"))]},
    )

    def becomes(held):
        end = time.monotonic() + scaled(5)
        while client.get("/api/hold").json()["awake"] is not held:
            assert time.monotonic() < end, (held, system)
            time.sleep(0.02)

    assert client.get("/api/keep-awake").json() == {"keep_awake": True, "can": True}
    becomes(False)
    sent = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"})
    run_id = sent.json()["run"]["id"]
    first.wait_partial()
    becomes(True)
    first.release()
    becomes(False)  # its question waits for the user
    (question,) = client.get(f"/api/conversations/{cid}").json()["questions"]
    client.post(f"/api/questions/{question['id']}/answer", json={"answer": "this"})
    last.wait_partial()
    becomes(True)
    # Off in Settings - from the app's own page only -: let go at once, and kept.
    assert (
        client.put("/api/keep-awake", headers=EVIL, json={"keep_awake": False}).status_code == 403
    )
    off = client.put("/api/keep-awake", json={"keep_awake": False})
    assert off.json() == {"keep_awake": False, "can": True}
    assert client.get("/api/hold").json()["awake"] is False
    with client.app.state.session_factory() as session:
        assert session.get(Flag, awake.FLAG).value == "0"
    client.put("/api/keep-awake", json={"keep_awake": True})
    becomes(True)
    last.release()
    assert run_of(wait_run(client, cid, run_id), run_id)["status"] == "completed"
    becomes(False)


def test_koloni_closing_lets_go(system, make_client, project_dir, monkeypatch):
    monkeypatch.setattr(awake, "EVERY", 0.02)
    client, _model, _pid, _cid = setup(make_client, project_dir, {"Lead": [text("hi")]})
    one = client.app.state.awake
    one.at_work = lambda: True
    end = time.monotonic() + scaled(5)
    while not one.holds:
        assert time.monotonic() < end
        time.sleep(0.02)
    client.__exit__(None, None, None)
    assert one.holds is False
