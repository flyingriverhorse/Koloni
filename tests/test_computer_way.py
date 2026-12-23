"""0.2.2: agents work behind the user's windows or in front of them - the choice on the Tools page,
the agent's own, and the user's touch that takes the front back -, on a stand-in for the machine
(`tests.computer_fake`); Windows' own side with every call that moves something stood in for."""

import json
import sys
import threading
import time
import types

import pytest

from app.computer import base
from app.computer.worker import Worker
from app.db.models import Flag
from tests.computer_fake import computer  # noqa: F401  (a fixture)
from tests.keyed import OWN
from tests.test_chat_flow import text
from tests.test_computer import begin, calls, ours  # noqa: F401  (a fixture)
from tests.test_spawn import call, step

WAY = "/api/builtin-tools/computer/way"


def keys(n, **more):
    return call("computer_keys", {"window": 1, "keys": "down", "then": "nothing", **more}, f"k{n}")


def says(action, n="w"):
    return call("computer_window", {"window": 1, "action": action, "then": "nothing"}, n)


def go(make_client, project_dir, wait_run, steps, way=None):
    client, _model = make_client([*[step(one) for one in steps], text("done")])
    if way:
        assert client.put(WAY, json={"way": way}, headers=OWN).json() == {"way": way}
    cid, run_id = begin(client, project_dir)
    return calls(wait_run(client, cid, run_id))


def ways(computer):  # noqa: F811
    return [one["way"] for one in computer.did("way")]


# --- the choice --------------------------------------------------------------------------------


def test_the_tools_page_says_where_agents_work_at_first_as_they_judge(make_client):
    client, _model = make_client([text("ok")])
    assert client.get(WAY).json() == {"way": "own"}
    assert client.put(WAY, json={"way": "front"}).status_code == 403
    assert client.put(WAY, json={"way": "up"}, headers=OWN).status_code == 422
    for way in ("front", "behind"):
        client.put(WAY, json={"way": way}, headers=OWN)
        assert client.get(WAY).json() == {"way": way}
    client.put(WAY, json={"way": "own"}, headers=OWN)
    with client.app.state.session_factory() as session:
        assert session.query(Flag).filter(Flag.name == "computer_way").count() == 0


def test_an_agent_chooses_the_front_and_goes_behind_again(
    make_client,
    project_dir,
    wait_run,
    computer,  # noqa: F811
    ours,  # noqa: F811
):
    steps = [keys(1), says("front"), keys(2), says("behind", "b"), keys(3)]
    done = go(make_client, project_dir, wait_run, steps)
    assert [one[1] for one in done] == ["succeeded"] * 5, done
    assert ways(computer) == ["front", "behind"]
    assert "you work behind the user's windows" in done[3][2]
    did = [one["did"] for one in computer.did("window", "keys", "way")]
    assert did == ["keys", "way", "window", "keys", "way", "keys"]
    words = [one["words"] for one in computer.did("show")]
    assert words[1].endswith(", in front") and words[-1].endswith((", behind you", ""))


@pytest.mark.parametrize(("way", "contrary"), [("behind", "front"), ("front", "behind")])
def test_a_way_the_user_set_holds_the_agent_to_it(
    make_client,
    project_dir,
    wait_run,
    computer,  # noqa: F811
    ours,  # noqa: F811
    way,
    contrary,
):
    computer.set(idle=5)
    done = go(make_client, project_dir, wait_run, [says(contrary), keys(1)], way)
    assert done[0][1] == "failed" and f"the user set that agents work {way}"[:30] in done[0][2]
    assert done[1] == ("keys", "succeeded", "notes.exe: did keys")
    assert ways(computer) == (["front"] if way == "front" else [])


def test_an_agent_is_told_when_the_user_last_touched_the_mouse_and_as_they_come_or_go(
    make_client,
    project_dir,
    wait_run,
    computer,  # noqa: F811
    ours,  # noqa: F811
):
    computer.set(idle=240, leads_to={"idle": 7})
    steps = [call("computer_windows", {}, "w"), keys(1), keys(2)]
    listed, came, still = go(make_client, project_dir, wait_run, steps)
    assert listed[2].startswith("The user last touched the mouse or keyboard 4 min ago.")
    assert came[2].endswith("The user last touched the mouse or keyboard 7 s ago.")
    assert "last touched" not in still[2]


def test_a_touch_that_takes_the_front_back_is_told_and_the_agent_goes_on_behind(
    make_client,
    project_dir,
    wait_run,
    computer,  # noqa: F811
    ours,  # noqa: F811
):
    computer.set(leads_to={"touches": True})
    steps = [says("front"), keys(1), keys(2)]
    _front, touched, on = go(make_client, project_dir, wait_run, steps)
    assert "their window is in front again" in touched[2] and on[1] == "succeeded"
    assert ways(computer) == ["front", "behind"]


def test_a_touch_between_two_steps_is_told_in_the_list_of_windows_too(
    make_client,
    project_dir,
    wait_run,
    computer,  # noqa: F811
    ours,  # noqa: F811
    monkeypatch,
):
    from app.agent import AgentRunner

    list_them = AgentRunner._windows_open

    async def touched(self, ctx):
        self._computer_heard({"event": "touched"})
        return await list_them(self, ctx)

    monkeypatch.setattr(AgentRunner, "_windows_open", touched)
    computer.set(idle=3)
    steps = [says("front"), call("computer_windows", {}, "w")]
    first, second, *_ = go(make_client, project_dir, wait_run, steps)[1][2].splitlines()
    assert "their window is in front again" in first and "3 s ago" in second


def test_the_steps_of_one_call_keep_the_front_they_need_and_give_it_back(
    make_client,
    project_dir,
    wait_run,
    computer,  # noqa: F811
    ours,  # noqa: F811
):
    several = {"window": 1, "steps": [{"keys": "f2"}, {"keys": "enter"}], "then": "nothing"}
    done = go(make_client, project_dir, wait_run, [call("computer_press", several, "s"), keys(1)])
    assert [one[1] for one in done] == ["succeeded"] * 2
    assert ways(computer) == ["call", "behind"]


def test_a_program_is_opened_in_front_where_the_agent_says_so(
    make_client,
    project_dir,
    wait_run,
    computer,  # noqa: F811
):
    client, _model = make_client(
        [step(call("computer_open", {"program": "calc", "front": True}, "o")), text("done")]
    )
    cid, run_id = begin(client, project_dir, mode="full_access")
    ((_op, status, _result),) = calls(wait_run(client, cid, run_id))
    assert status == "succeeded" and ways(computer) == ["front"]


def test_a_program_asked_for_in_front_stays_behind_where_the_user_set_so(
    make_client,
    project_dir,
    wait_run,
    computer,  # noqa: F811
):
    client, _model = make_client(
        [step(call("computer_open", {"program": "calc", "front": True}, "o")), text("done")]
    )
    client.put(WAY, json={"way": "behind"}, headers=OWN)
    cid, run_id = begin(client, project_dir, mode="full_access")
    ((_op, status, result),) = calls(wait_run(client, cid, run_id))
    assert status == "succeeded" and "worked in behind" in result and ways(computer) == []


def test_a_window_held_in_front_is_looked_after_between_two_calls():
    """A system's module that says nothing of it, a Mac's, is worked behind."""

    class Plain(base.Backend):
        def __init__(self):
            self.stop = threading.Event()

        def show(self, words, light):
            self.words = words

    plain = Plain()
    worker = Worker(plain, lambda _event: None)
    worker.does("show", {"words": "KOLONİ is using x", "light": False, "way": "front"})
    assert plain.words == "KOLONİ is using x, behind you" and not worker.watched()
    plain.watched = lambda: 1 / 0
    assert not worker.watched()


# --- Windows' own side -------------------------------------------------------------------------

USERS, OURS, OTHER = 10, 20, 21  # windows: the last two of one program


@pytest.fixture
def machine(monkeypatch):
    """Windows' module with nothing of the real machine in it: which window is in front, how long
    the user touched nothing (ms), and what was done, are `seen`'s."""
    if sys.platform != "win32":
        pytest.skip("Windows' own calls")
    from app.computer import windows

    one = windows.Windows(lambda event: seen.told.append(event["event"]))
    seen = types.SimpleNamespace(front=USERS, idle=10**7, did=[], told=[], at={}, takes=True)

    def fronted(window):
        seen.front = window
        seen.did.append(("front", window))
        return True

    def pressed(_item):
        seen.did.append("through")
        if seen.takes == "raises":
            seen.front = OURS
        return bool(seen.takes)

    def paused():
        seen.did.append("pause")
        seen.idle = 10**7

    monkeypatch.setattr(windows, "_pid", lambda window: (window // 10, 0))
    for name, does in {
        "GetForegroundWindow": lambda: seen.front,
        "GetCursorPos": lambda _point: True,
        "SetCursorPos": lambda *_at: seen.did.append("mouse back"),
        "SetForegroundWindow": lambda _window: 1 / 0,
        "ShowWindow": lambda *_more: 1 / 0,
        "IsWindow": lambda _window: True,
    }.items():
        monkeypatch.setattr(windows.user32, name, does)
    monkeypatch.setattr(one, "_front", fronted)
    monkeypatch.setattr(one, "_pause", paused)
    monkeypatch.setattr(one, "_nap", lambda _seconds: None)
    monkeypatch.setattr(one, "_reach", lambda *_at: None)
    monkeypatch.setattr(one, "_frame", lambda _window: windows.Frame(0, 0, 100, 100))
    monkeypatch.setattr(one, "_item", lambda _window, _element: "item")
    monkeypatch.setattr(one.hands, "send", lambda *_inputs: seen.did.append("hands"))
    monkeypatch.setattr(one.hands, "idle", lambda: seen.idle)
    monkeypatch.setattr(one.hands, "pressed", lambda: False)
    monkeypatch.setattr(one.reader, "at", lambda *_at: dict(seen.at))
    monkeypatch.setattr(one.reader, "pressed", pressed)
    monkeypatch.setattr(
        one.reader, "one", types.SimpleNamespace(CompareElements=lambda a, b: a == b)
    )
    one.seen = seen
    return one


def fronts(seen):
    return [one[1] for one in seen.did if isinstance(one, tuple)]


def number(machine, window=OURS):
    return machine.press(window, 1, None, None, "left", False, None)


def point(machine, button="left", double=False):
    return machine.press(OURS, None, 5, 5, button, double, None)


def test_behind_each_step_that_needs_the_keyboard_gives_it_back(machine):
    machine.keys(OURS, "f2", 1)
    machine.keys(OURS, "f2", 1)
    assert fronts(machine.seen) == [OURS, USERS] * 2 and machine.seen.did.count("pause") == 2
    machine.seen.did.clear()
    number(machine)
    assert machine.seen.did == ["through"] and machine.held is None


def test_in_front_a_window_stays_there_till_the_user_touches_anything(machine):
    seen = machine.seen
    assert machine.leads("front")
    machine.keys(OURS, "f2", 1)
    number(machine)
    machine.keys(OTHER, "f2", 1)
    assert "pause" not in seen.did and seen.front == OTHER and machine.watched()
    seen.idle = 0
    machine.held.since -= 1  # (this machine's clock has steps of 15 ms)
    assert not machine.watched() and seen.told == ["touched"]
    assert seen.front == USERS and "mouse back" not in seen.did  # (the mouse is in their hand)
    # (behind from here, though it is set so, till they are away; asked for again, at once)
    seen.idle = 30_000
    assert not machine.leads("front")
    seen.did.clear()
    machine.keys(OURS, "f2", 1)
    assert fronts(seen) == [OURS, USERS] and "pause" in seen.did
    seen.idle = 61_000
    assert machine.leads("front")


def test_once_the_work_is_over_its_window_stays_and_a_touch_moves_nothing(machine):
    seen = machine.seen
    machine.leads("front")
    machine.keys(OURS, "f2", 1)
    assert not machine.leads("")
    seen.did.clear()
    seen.idle = 0
    machine.leads("behind")  # (the next agent's first step)
    assert not machine.watched() and seen.front == OURS and seen.did == seen.told == []


def test_in_front_nobody_who_works_there_is_waited_for_or_disturbed(machine):
    machine.seen.idle = 100
    assert not machine.leads("front")
    number(machine)
    assert machine.seen.did == ["through"]


def test_a_touch_in_the_middle_of_a_text_stops_it(machine, monkeypatch):
    machine.leads("front")
    typed = []

    def letter(one):
        typed.append(one)
        machine.held.since -= 1  # (this machine's clock has steps of 15 ms)
        machine.seen.idle = 0 if len(typed) == 3 else machine.seen.idle

    monkeypatch.setattr(machine.hands, "letter", letter)
    with pytest.raises(base.ComputerError, match="the user took the mouse and keyboard back"):
        machine.type(OURS, None, "a house")
    assert typed == ["a", " ", "h"] and machine.seen.front == USERS


def test_the_steps_of_a_call_wait_once_and_give_back_at_its_end(machine):
    seen = machine.seen
    assert not machine.leads("call")
    machine.keys(OURS, "f2", 1)
    machine.keys(OURS, "enter", 1)
    assert fronts(seen) == [OURS, OURS] and seen.did.count("pause") == 1
    machine.leads("behind")
    assert seen.front == USERS and seen.did[-1] == "mouse back" and seen.told == []


def test_a_point_over_a_button_is_pressed_through_its_program_the_mouse_left_alone(machine):
    seen = machine.seen
    seen.at = {"kind": "button", "name": "Save", "whole": True, "item": "save"}
    assert "mouse left alone" in point(machine) and seen.did == ["through"]
    point(machine)  # (it may not have answered: the mouse, this time)
    assert "hands" in seen.did
    for more in ({"button": "right"}, {"double": True}):
        machine.last = None
        seen.did.clear()
        point(machine, **more)
        assert "through" not in seen.did and "hands" in seen.did
    seen.at, seen.did[:] = {"kind": "list item", "name": "a mail", "whole": False, "item": 1}, []
    point(machine)
    assert "through" not in seen.did


def test_a_program_that_comes_to_the_front_a_moment_late_goes_behind_again(machine, monkeypatch):
    monkeypatch.setattr(machine.reader, "all", lambda _window: [])
    seen = machine.seen
    seen.takes = "raises"
    number(machine)
    assert seen.front == USERS
    seen.front = OURS
    machine.read(OURS)
    assert seen.front == USERS
    seen.front, seen.idle = OURS, 0  # (the user went there)
    machine.late = (USERS, OURS, time.monotonic() - 1)
    machine.read(OURS)
    assert seen.front == OURS


def test_a_buttons_own_words_are_the_button(monkeypatch):
    if sys.platform != "win32":
        pytest.skip("Windows' own calls")
    from app.computer import windows

    def item(kind, name, *parts):
        rect = types.SimpleNamespace(left=0, top=0, right=9, bottom=9)
        found = types.SimpleNamespace(Length=len(parts), GetElement=lambda n: parts[n])
        return types.SimpleNamespace(
            CurrentControlType=kind,
            CurrentName=name,
            CurrentIsPassword=False,
            CurrentBoundingRectangle=rect,
            FindAll=lambda _how, _what: found,
        )

    reader = windows.Reader.__new__(windows.Reader)

    def at(*parts):
        top = item(50032, "window", *parts)
        reader.one = types.SimpleNamespace(
            CreateTrueCondition=lambda: None, ElementFromHandle=lambda _window: top
        )
        found = reader.at(1, 5, 5)
        return found["kind"], found["name"], found["whole"]

    words = item(50020, "Save it")
    assert at(item(50000, "Save", item(50026, "", words))) == ("button", "Save", True)
    assert at(item(50031, "Save", words)) == ("text", "Save it", False)  # (two halves)
    assert at(item(50007, "a mail", words)) == ("text", "Save it", False)
    assert at(item(50000, "Open", item(50000, "Close"))) == ("button", "Close", True)


def test_the_schema_offers_both_ways():
    from app.toolbox.computer_tools import COMPUTER_SCHEMAS

    said = json.dumps(COMPUTER_SCHEMAS)
    assert '"behind"' in said and '"front": {"type": "boolean"' in said
