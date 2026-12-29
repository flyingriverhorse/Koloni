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
from tests.test_computer import begin, calls, ours, say  # noqa: F401  (a fixture)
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


def test_a_way_the_user_set_holds_the_agent_to_it(
    make_client,
    project_dir,
    wait_run,
    computer,  # noqa: F811
    ours,  # noqa: F811
):
    computer.set(idle=5)
    done = go(make_client, project_dir, wait_run, [says("behind"), keys(1)], "front")
    assert done[0][1] == "failed" and "the user set that agents work in front" in done[0][2]
    assert done[1] == ("keys", "succeeded", "notes.exe: did keys")
    assert ways(computer) == ["front"]


def test_a_window_is_still_shown_to_the_user_who_set_behind_and_the_work_stays_there(
    make_client,
    project_dir,
    wait_run,
    computer,  # noqa: F811
    ours,  # noqa: F811
):
    shown, on = go(make_client, project_dir, wait_run, [says("front"), keys(1)], "behind")
    assert shown[1] == on[1] == "succeeded" and "You go on behind" in shown[2]
    assert [one["action"] for one in computer.did("window")] == ["front"] and ways(computer) == []


def test_the_choice_of_the_front_ends_with_the_answer(
    make_client,
    project_dir,
    wait_run,
    computer,  # noqa: F811
    ours,  # noqa: F811
):
    client, _model = make_client([step(says("front")), text("done"), step(keys(1)), text("ok")])
    cid, run_id = begin(client, project_dir)
    wait_run(client, cid, run_id)
    wait_run(client, cid, say(client, cid, "press down once more"))
    words = [one["words"] for one in computer.did("show") if one["words"]]
    assert words[0].endswith("in front") and words[-1].endswith("behind you")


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
    assert "the front is theirs again" in touched[2] and on[1] == "succeeded"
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
    assert "the front is theirs again" in first and "3 s ago" in second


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
    assert status == "succeeded" and "You go on behind" in result and ways(computer) == []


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
    seen.clicked, seen.switched, seen.under = False, False, USERS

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
    monkeypatch.setattr(one.hands, "clicked", lambda: seen.clicked)
    monkeypatch.setattr(one.hands, "switched", lambda: seen.switched)
    monkeypatch.setattr(one, "_under_mouse", lambda: seen.under)
    monkeypatch.setattr(one.reader, "at", lambda *_at: dict(seen.at))
    monkeypatch.setattr(one.reader, "pressed", pressed)
    monkeypatch.setattr(one.reader, "stands_for", lambda item: item)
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


@pytest.mark.parametrize(
    ("clicked", "under"), [(True, OURS), (True, OTHER), (True, USERS), (False, OURS)]
)
def test_a_click_into_the_window_held_in_front_makes_it_the_users(machine, clicked, under):
    seen = machine.seen
    machine.leads("front")
    machine.keys(OURS, "f2", 1)
    machine.held.since -= 1
    seen.idle, seen.clicked, seen.under = 0, clicked, under
    assert not machine.watched() and seen.told == ["touched"] and machine.held is None
    assert seen.front == (OURS if clicked and under != USERS else USERS)


@pytest.fixture
def clock(monkeypatch):
    """Windows' clock and its stamp of the last input, both in its steps of 16 ms, for the real
    `Hands`: KOLONİ's own input shows in the stamp `late` ms after it is sent."""
    if sys.platform != "win32":
        pytest.skip("Windows' own calls")
    from app.computer import windows

    # (`due`: when KOLONİ's own show; `theirs`: when the user touches something)
    seen = types.SimpleNamespace(now=100_000.0, stamp=90_000, late=0, due=[], theirs=[])
    tick = lambda: int(seen.now // 16 * 16)  # noqa: E731

    def passes(seconds):
        until = seen.now + seconds * 1000
        for at in sorted(one for one in seen.due + seen.theirs if one <= until):
            seen.now = max(seen.now, at)
            seen.stamp = tick()
            (seen.due if at in seen.due else seen.theirs).remove(at)
        seen.now = until

    def sent(count, *_inputs):
        seen.due.append(seen.now + seen.late)
        passes(0)
        return count

    def last(at):
        at._obj.dwTime = seen.stamp
        return True

    calls = {"SendInput": sent, "GetLastInputInfo": last, "GetAsyncKeyState": lambda _key: 0}
    monkeypatch.setattr(windows, "user32", types.SimpleNamespace(MapVirtualKeyW=max, **calls))
    monkeypatch.setattr(windows, "kernel32", types.SimpleNamespace(GetTickCount=tick))
    timed = types.SimpleNamespace(sleep=passes, monotonic=lambda: seen.now / 1000)
    monkeypatch.setattr(windows, "time", timed)
    seen.passes, seen.hands = passes, windows.Hands(threading.Event())
    return seen


@pytest.mark.parametrize("late", [0, 3, 14, 30])
def test_kolonis_own_input_never_passes_for_the_users(clock, monkeypatch, late):
    clock.late = late
    hands = clock.hands
    monkeypatch.setattr(hands, "key", lambda *_key: _input())
    monkeypatch.setattr(hands, "moved", lambda *_at: _input())
    rested = hands.idle()
    since = clock.now
    for n in range(200):
        hands.letter("a")
        hands.move(n, n)
        if not n % 10:
            hands.combination([9])
        clock.passes(0.001 * (n % 23))
        assert hands.idle() >= rested + clock.now - since - 16, n
    clock.passes(1)
    assert hands.idle() >= rested + clock.now - since - 16


@pytest.mark.parametrize("after", range(0, 64, 3))
def test_the_users_keys_among_kolonis_letters_are_seen(clock, after):
    """A key of theirs is two inputs, its up some 80 ms after its down."""
    hands = clock.hands
    hands.idle()
    for _letter in range(20):
        hands.letter("a")
    assert hands.idle() > 1000
    down = clock.now + after
    clock.theirs = [down, down + 80]
    while hands.idle() > 1000 and clock.now < down + 500:
        hands.letter("a")
    assert clock.now < down + 150


def test_a_single_tap_among_kolonis_letters_is_seldom_missed(clock):
    """One input alone, wherever it falls in the two ticks a letter takes: KOLONİ's own of the same
    tick hides it, so KOLONİ sends late in its tick."""
    hands, missed = clock.hands, 0
    for after in range(32):
        for _letter in range(3):
            hands.letter("a")
        clock.passes(1.1)
        for _letter in range(3):
            hands.letter("a")
        clock.theirs = [clock.now + after]
        since = clock.now
        for _letter in range(4):
            hands.letter("a")
        missed += hands.idle() > clock.now - since + 16
    assert missed <= 6


@pytest.fixture
def whole(machine, clock, monkeypatch):
    """The module with its real `Hands` and its real wait for the user, on the clock above."""
    from app.computer import windows

    seen = machine.seen
    for name, does in {
        "GetCursorPos": lambda _point: True,
        "SetCursorPos": lambda *_at: True,
        "IsWindow": lambda _window: True,
        "GetAncestor": lambda window, _how: window,
        "FindWindowExW": lambda *_more: None,
    }.items():
        setattr(windows.user32, name, does)
    monkeypatch.setattr(windows, "in_front", lambda: seen.front)
    seen.typed, clock.hands.stop, letter = [], machine.stop, clock.hands.letter

    def typed(one):
        seen.typed.append(one)
        letter(one)

    monkeypatch.setattr(clock.hands, "letter", typed)
    monkeypatch.setattr(machine, "hands", clock.hands)
    monkeypatch.setattr(machine, "_nap", clock.passes)
    monkeypatch.setattr(machine, "_pause", types.MethodType(windows.Windows._pause, machine))
    monkeypatch.setattr(machine, "onward", lambda *_at: None)
    return machine


PATHS = ["held in front", "in front already", "in front, after a touch", "of one call", "behind"]


@pytest.mark.parametrize("path", PATHS)
def test_a_text_stops_at_the_users_key_whichever_way_it_goes(whole, clock, path):
    way = {"of one call": "call", "behind": "behind"}.get(path, "front")
    for after in range(0, 40, 7):
        clock.passes(40 if "after" in path else 100)  # (away, or not yet)
        whole.leads("")
        whole.seen.front = OURS if path == "in front already" else USERS
        whole.took = path == "in front, after a touch"
        clock.theirs, whole.seen.typed = [], []
        whole.leads(way)
        assert whole.type(OURS, None, "a" * 60)  # (nobody touches anything: to its end)
        clock.theirs = [clock.now + 5000 + after, clock.now + 5000 + after + 90]
        whole.seen.typed.clear()
        with pytest.raises(base.ComputerError, match="the user took the mouse and keyboard back"):
            whole.type(OURS, None, "a" * 400)
        assert len(whole.seen.typed) < 175
        assert whole.held is None and clock.hands.down == []
        assert whole.seen.front == (OURS if path == "in front already" else USERS)


def test_a_drag_stops_where_the_user_takes_the_mouse(machine, monkeypatch):
    machine.leads("front")
    machine.keys(OURS, "f2", 1)
    monkeypatch.setattr(machine.hands, "moved", lambda *_at: _input())
    moves = []

    def move(*_at):
        moves.append(1)
        if len(moves) == 5:
            machine.held.since -= 1
            machine.seen.idle = 0

    monkeypatch.setattr(machine.hands, "move", move)
    with pytest.raises(base.ComputerError, match="the user took the mouse"):
        machine.press(OURS, None, 5, 5, "left", False, [50, 50])
    assert len(moves) == 5 and machine.hands.down == [] and machine.seen.front == USERS


def _input():
    from app.computer import windows

    return windows.Input()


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
        machine.reader.last = None
        seen.did.clear()
        point(machine, **more)
        assert "through" not in seen.did and "hands" in seen.did
    seen.at, seen.did[:] = {"kind": "text", "name": "a mail", "whole": False, "item": 1}, []
    point(machine)
    assert "through" not in seen.did


ROW, TABLE_ROW, BUTTON, WORDS, GROUP, PICTURE = 50007, 50029, 50000, 50020, 50026, 50006


def elements(did):
    """The stand-in for UI Automation's elements; what is done to one goes to `did`."""

    class Element:
        raises = False

        def __init__(self, kind, name, *parts, ways=(), chosen=False):
            self.CurrentControlType, self.CurrentName, self.CachedName = kind, name, name
            self.CurrentIsPassword, self.ways, self.chosen, self.up = False, ways, chosen, None
            self.CurrentBoundingRectangle = types.SimpleNamespace(left=0, top=0, right=9, bottom=9)
            self.parts = parts
            for one in parts:
                one.up = self

        def FindAll(self, _how, _what):  # noqa: N802
            return types.SimpleNamespace(Length=len(self.parts), GetElement=lambda n: self.parts[n])

        def GetCurrentPattern(self, number):  # noqa: N802
            return self if number in self.ways else None

        def QueryInterface(self, _kind):  # noqa: N802
            return self

        def GetCurrentPropertyValue(self, _number):  # noqa: N802
            return self.chosen

        def Invoke(self):  # noqa: N802
            did.append(f"invoked {self.CurrentName}")

        def Select(self):  # noqa: N802
            if self.raises:
                raise OSError("the element is not enabled")
            did.append(f"chose {self.CurrentName}")

    return Element


@pytest.fixture
def tree(machine, monkeypatch):
    """A window's elements, one tree of stand-ins for the real `Reader`, under the real `Worker`:
    `press` asks what the step reaches, has it weighed, and does it, as KOLONİ's own steps go."""
    from app.computer import windows
    from app.computer import windows_reading as reading

    did = machine.seen.did
    Element = elements(did)  # noqa: N806

    class Every:
        def __getattr__(self, _name):
            return None

    reader = reading.Reader.__new__(reading.Reader)
    reader.uia, seen = Every(), types.SimpleNamespace(element=Element, did=did, asks=lambda: None)
    reader.one = types.SimpleNamespace(
        AutoSetFocus=True,
        TransactionTimeout=1,
        CreateTrueCondition=lambda: None,
        ElementFromHandle=lambda _window: seen.top,
        ControlViewWalker=types.SimpleNamespace(GetParentElement=lambda one: one.up),
        CompareElements=lambda a, b: a is b,
    )
    monkeypatch.setattr(machine, "reader", reader)
    monkeypatch.setattr(windows, "_found", lambda window: window)
    monkeypatch.setattr(
        machine, "_target", lambda window: base.Target(window=window, path="p", browser=False)
    )
    worker = Worker(machine, lambda _event: None)

    def shows(row):
        seen.top = Element(50032, "window", Element(50008, "", row))
        seen.words = row
        while seen.words.parts:
            seen.words = seen.words.parts[0]
        seen.row = row

    def press(by, **more):
        did.clear()
        item = seen.row if by == "its own number" else seen.words
        monkeypatch.setattr(machine, "_item", lambda _window, _element: item)
        at = (
            {"element": None, "x": 5, "y": 5}
            if by == "point"
            else {"element": 1, "x": None, "y": None}
        )
        step = {"button": "left", "double": False, "to": None, **more}
        aimed = {"window": OURS, **at}
        got = worker.does("target", {**aimed, "clicks": base.clicks("press", step)})
        expect = got.pop("expect")
        one = base.Target(**{key: got[key] for key in ("kind", "name", "chooses")})
        weighed = base.weighs("press", step, one)
        seen.asks()
        worker.does("press", {**aimed, **step, "expect": expect})
        by_mouse = "hands" in did
        return one.name, weighed, "mouse" if by_mouse else did[0]

    seen.shows, seen.press, seen.reader = shows, press, reader
    return seen


def words_in(tree, kind, *between, **row):
    inner = tree.element(WORDS, "Delete")
    for one in between:
        inner = tree.element(*one[:2], inner, ways=one[2:])
    found = tree.element(kind, "Invoice 12 Delete", inner, **row)
    tree.shows(found)
    return found


@pytest.mark.parametrize("by", ["number", "point"])
@pytest.mark.parametrize("kind", [ROW, TABLE_ROW])
def test_a_row_is_what_is_pressed_only_where_its_program_chooses_it(tree, by, kind):
    """Else the real mouse clicks the words, and it is they that the judge is asked about."""
    invoke, select = 10000, 10010
    words = ("Delete", 'press the text "Delete"', "mouse")
    row = words_in(tree, kind, (GROUP, ""), ways=(select, invoke))
    assert tree.press(by) == ("Invoice 12 Delete", None, "chose Invoice 12 Delete")
    assert tree.press(by) == words  # (once more: it may not have answered)
    tree.reader.last, row.chosen = None, True
    assert tree.press(by) == words
    row.chosen = False
    for other in ({"double": True}, {"button": "right"}):
        assert tree.press(by, **other) == words
    for ways in ((), (invoke,)):  # (its Invoke may open a file)
        words_in(tree, kind, ways=ways)
        assert tree.press(by) == words


@pytest.mark.parametrize("by", ["number", "point"])
def test_a_row_chosen_while_the_judge_was_asked_is_not_clicked_instead(tree, by):
    row = words_in(tree, ROW, ways=(10010,))
    tree.asks = lambda: setattr(row, "chosen", True)
    with pytest.raises(base.ComputerError, match="it is not what it was a moment ago"):
        tree.press(by)
    assert "hands" not in tree.did


def test_what_can_be_pressed_between_words_and_their_row_is_not_passed_over(tree):
    words_in(tree, ROW, (GROUP, "", 10000), ways=(10010,))
    for by in ("number", "point"):
        assert tree.press(by) == ("Delete", 'press the text "Delete"', "mouse")
    words_in(tree, ROW, (GROUP, "Undo", 10000), ways=(10010,))
    assert tree.press("point") == ("Undo", 'press the group "Undo"', "invoked Undo")


@pytest.mark.parametrize("bin_", [(BUTTON, ()), (PICTURE, (10000,)), (50016, ())])
def test_a_button_with_no_name_in_a_row_is_asked_about(tree, bin_):
    kind, ways = bin_
    row = tree.element(ROW, "Invoice 12", tree.element(kind, "", ways=ways), ways=(10010,))
    tree.shows(row)
    assert tree.press("point") == ("", "press a point with no name on it", "mouse")


@pytest.mark.parametrize("kind", [ROW, TABLE_ROW])
def test_a_row_by_its_own_number_that_the_mouse_clicks_is_what_lies_at_its_middle(tree, kind):
    by, select, invoke = "its own number", 10010, 10000
    buy, plain = ("Buy", 'press the button "Buy"', "mouse"), ("Tea", None, "mouse")
    row = tree.element(kind, "Tea", tree.element(GROUP, "", tree.element(BUTTON, "Buy")))
    tree.shows(row)
    assert tree.press(by) == buy
    row.ways = (invoke,)  # (which may open a file)
    assert tree.press(by) == buy
    row.ways = (select,)
    assert tree.press(by) == ("Tea", None, "chose Tea") and tree.press(by) == buy
    tree.reader.last, row.chosen = None, True
    assert tree.press(by) == buy
    tree.shows(tree.element(kind, "Tea"))  # (nothing in it: the row)
    assert tree.press(by) == plain


@pytest.mark.parametrize("by", ["number", "point", "its own number"])
def test_a_row_that_refuses_to_be_chosen_is_the_mouses_the_next_time(tree, by):
    words_in(tree, ROW, ways=(10010,)).raises = True
    with pytest.raises(base.ComputerError, match="could not be pressed"):
        tree.press(by)
    assert tree.press(by) == ("Delete", 'press the text "Delete"', "mouse")


def test_a_row_is_chosen_by_a_click_and_a_chosen_one_is_left_to_the_mouse():
    """Explorer opens a file by its Invoke, which a click there does not."""
    if sys.platform != "win32":
        pytest.skip("Windows' own calls")
    from app.computer import windows_reading as reading

    did, focus = [], []

    class Way:
        def QueryInterface(self, kind):  # noqa: N802
            focus.append(reader.one.AutoSetFocus)
            return self

        Invoke = lambda _self: did.append("opened")  # noqa: E731
        Select = lambda _self: did.append("chosen")  # noqa: E731

    def item(kind, *ways, chosen=False):
        return types.SimpleNamespace(
            CurrentControlType=kind,
            GetCurrentPattern=lambda number: Way() if number in ways else None,
            GetCurrentPropertyValue=lambda _number: chosen,
        )

    class Every:
        def __getattr__(self, _name):
            return None

    reader = reading.Reader.__new__(reading.Reader)
    reader.uia = Every()
    reader.one = types.SimpleNamespace(AutoSetFocus=True, TransactionTimeout=20_000)
    both, row, button = (reading.INVOKE, reading.SELECT), 50007, 50000
    for one, says_, does in (
        (item(row, *both), True, ["chosen"]),
        (item(row, *both, chosen=True), False, []),
        (item(row, reading.INVOKE), False, []),
        (item(row), False, []),
        (item(button, *both), True, ["opened"]),
    ):
        did.clear()
        assert reader.pressed(one) is says_ and did == does
    # (a button is not given the keyboard: that would bring its program to the front)
    assert focus == [True, False]
    assert (reader.one.AutoSetFocus, reader.one.TransactionTimeout) == (True, 20_000)


class Part:
    """An element that scrolls (`view`: how much of it shows, in %), or holds a number (`between`)
    or a value; what is done to it goes to `did`, with whether it was given the keyboard."""

    raises = False
    CurrentIsPassword = CurrentIsReadOnly = False
    CurrentVerticalScrollPercent = 50.0

    def __init__(self, reader, did, kind, name, *parts, view=0, between=None, value=False):
        self.reader, self.did = reader, did
        self.CurrentControlType, self.CurrentName, self.CachedName = kind, name, name
        self.CurrentBoundingRectangle = types.SimpleNamespace(left=0, top=0, right=9, bottom=1000)
        self.CurrentVerticalViewSize, self.parts, self.up = view, parts, None
        self.CurrentMinimum, self.CurrentMaximum = between or (0.0, 0.0)
        self.ways = {10004: view, 10003: between, 10002: value}
        for one in parts:
            one.up = self

    def every(self):
        return [self, *(one for part in self.parts for one in part.every())]

    def GetCurrentPattern(self, number):  # noqa: N802
        return self if self.ways.get(number) else None

    def QueryInterface(self, _kind):  # noqa: N802
        return self

    def GetCurrentPropertyValue(self, number):  # noqa: N802
        stands = {30047: 12.5, 30049: self.CurrentMinimum, 30050: self.CurrentMaximum}
        return stands.get(number, number == 30058 and 0 < self.CurrentVerticalViewSize < 100)

    def _does(self, what):
        if self.raises:
            raise OSError("the element is not enabled")
        self.did.append((what, self.CurrentName, self.reader.one.AutoSetFocus))

    def SetScrollPercent(self, across, down):  # noqa: N802
        assert across == -1
        self._does(round(down, 1))

    def SetValue(self, value):  # noqa: N802
        self._does(value)


@pytest.fixture
def parts(tree, machine, monkeypatch):
    """A window with what scrolls and what holds a number, under the real `Worker`."""
    from app.computer import windows

    def FindAll(_how, _what):  # noqa: N802
        found = [one for one in seen.top.every() if one.GetCurrentPropertyValue(30058)]
        return types.SimpleNamespace(Length=len(found), GetElement=lambda n: found[n])

    one = tree.reader.one
    one.CreateAndCondition = one.CreatePropertyCondition = lambda *_: None
    one.ElementFromHandle = lambda _window: types.SimpleNamespace(FindAll=FindAll)
    monkeypatch.setattr(machine, "_place", lambda _window: windows.Frame(0, 0, 100, 100))
    monkeypatch.setattr(machine, "_item", lambda _window, _element: seen.item)
    worker = Worker(machine, lambda _event: None)

    def part(*about, **more):
        return Part(tree.reader, tree.did, *about, **more)

    def does(op, element=1, **more):
        """A step, let through for what it reaches now; `judged` runs in between."""
        tree.did.clear()
        aimed = {"window": OURS, "element": element, "x": None, "y": None}
        expect = worker.does("target", {**aimed, "clicks": False})["expect"]
        seen.judged()
        aimed = aimed if op == "scroll" else {"window": OURS, "element": element}
        return worker.does(op, {**aimed, **more, "expect": expect})["said"]

    seen = types.SimpleNamespace(part=part, does=does, did=tree.did, judged=lambda: None)
    seen.words = part(WORDS, "Tea")
    seen.list = part(50008, "Teas", part(ROW, "Tea", seen.words), view=50)
    seen.size = part(50015, "Size", between=(0.0, 50.0))
    seen.page = part(50030, "Page", seen.list, seen.size, view=100)  # (nothing more of it)
    seen.top, seen.item = part(50032, "window", seen.page), seen.words
    return seen


def test_what_an_element_is_in_is_scrolled_through_its_program(parts, machine):
    """Half of it shows: 100 of its other 1000 pixels a notch, 10 % of the way."""
    alone = "the user's mouse left alone"
    assert parts.does("scroll", dy=2) == f"scrolled down 2, {alone}"
    assert parts.did == [(70.0, "Teas", False)]  # (no keyboard: that brings its program in front)
    assert parts.does("scroll", dy=-9).startswith("scrolled up 9, ")
    assert parts.did == [(0, "Teas", False)]
    # (none given: the one part there that scrolls)
    assert alone in parts.does("scroll", element=None, dy=1)
    assert parts.did == [(60.0, "Teas", False)] and machine.held is None
    assert (parts.words.reader.one.AutoSetFocus, parts.words.reader.one.TransactionTimeout) == (
        *(True, 1),
    )


@pytest.mark.parametrize("why", ["two", "none", "raises", "a point"])
def test_what_no_program_scrolls_is_turned_by_the_wheel_once_the_user_pauses(parts, machine, why):
    more = {"element": None, "dy": 1}
    if why == "two":
        parts.page.CurrentVerticalViewSize = 40
    elif why == "none":
        parts.list.CurrentVerticalViewSize, more["element"] = 100, 1
    elif why == "raises":
        parts.list.raises = True
    else:
        more |= {"x": 5, "y": 5}
    assert parts.does("scroll", **more) == "scrolled down 1"
    assert "pause" in parts.did and "hands" in parts.did
    assert fronts(machine.seen) == [OURS, USERS]


@pytest.mark.parametrize("kind", [50015, 50016, 50003])  # (a slider, a spinner, a combo box)
def test_the_wheel_is_not_turned_by_what_it_would_set(parts, kind):
    """To write there or press it is asked about; to scroll is not."""
    parts.list.CurrentVerticalViewSize = 100
    own = parts.part(50000, "More")
    for item in (parts.part(kind, "Amount", own), own):
        parts.item = item
        with pytest.raises(base.ComputerError, match="the wheel over a slider"):
            parts.does("scroll", dy=1)
        assert parts.did == []


def test_a_scroll_by_an_element_out_of_sight_is_not_told_to_scroll_there(parts):
    parts.list.CurrentVerticalViewSize, parts.words.CurrentBoundingRectangle.right = 100, 0
    with pytest.raises(base.ComputerError, match="not on the screen: scroll by one that is"):
        parts.does("scroll", dy=1)
    assert parts.did == []


def hung(reader, kind, between=None, **more):
    """An element that notes under which limit it is asked anything, and answers all but the
    `hangs`th time, as its program hangs."""
    limits: list[int] = []

    class Asked(Part):
        CurrentExpandCollapseState = 0
        hangs, late = -1, False
        Invoke = Select = Expand = lambda self: self._does("done")

        def _does(self, what):
            if self.late:
                raise slow()

        def __getattribute__(self, name):
            if name.startswith(("Current", "GetCurrent")):
                limits.append(reader.one.TransactionTimeout)
                if len(limits) - 1 == self.hangs:
                    raise slow()
            return super().__getattribute__(name)

    one = Asked(reader, [], kind, "Tea", between=between, **more)
    limits.clear()
    return one, limits


def slow():
    exc = OSError("UIA_E_TIMEOUT")
    exc.hresult = -2146233083  # type: ignore[attr-defined]
    return exc


STEPS = {
    "a press": (50000, {}, 10000, lambda reader, one: reader.pressed(one)),
    "a row's": (50007, {}, 10010, lambda reader, one: reader.pressed(one)),
    "a menu's": (50011, {}, 10005, lambda reader, one: reader.pressed(one)),
    "a slider": (50015, {"between": (0.0, 9.0)}, 0, lambda reader, one: reader.slid(one, "7")),
    "an old one": (50015, {"value": True}, 0, lambda reader, one: reader.slid(one, "7")),
    "a scroll": (50008, {"view": 50}, 0, lambda reader, one: reader.scrolled(OURS, one, 1)),
    "the wheel": (50015, {}, 0, lambda reader, one: reader.wheeled(one)),
}


@pytest.mark.parametrize("step", STEPS)
def test_a_program_that_hangs_is_not_waited_for_and_its_step_not_said_done(parts, step):
    kind, more, way, does = STEPS[step]
    reader = parts.words.reader
    one, limits = hung(reader, kind, **more)
    one.ways[way] = True
    assert does(reader, one) is True
    assert limits and {*limits} == {3000}
    for n in range(len(limits)):
        limits.clear()
        type(one).hangs = n
        if step == "a scroll":
            assert does(reader, one) is False
            continue
        with pytest.raises(base.ComputerError, match="does not answer") as said:
            does(reader, one)
        assert "UIA" not in str(said.value)
    assert (reader.one.AutoSetFocus, reader.one.TransactionTimeout) == (True, 1)
    # (asked to do it, it may be slow: a button whose dialog is open)
    type(one).hangs, one.late = -1, True
    assert does(reader, one) is True


def test_a_row_whose_program_hangs_as_it_is_chosen_is_not_clicked_instead(tree):
    row = words_in(tree, ROW, ways=(10010,))
    asks, hangs = row.GetCurrentPattern, []

    def pattern(number):
        hangs.extend([1] * (tree.reader.one.TransactionTimeout == 3000))
        if hangs:
            raise slow()
        return asks(number)

    row.GetCurrentPattern = pattern
    with pytest.raises(base.ComputerError, match="does not answer"):
        tree.press("point")
    assert "hands" not in tree.did


def test_a_slider_takes_a_number_in_its_range_through_its_program(parts):
    parts.item = parts.size
    assert parts.does("type", text=" 42.5 ") == "set element 1 to 42.5, the user's mouse left alone"
    assert parts.did == [(42.5, "Size", False)]
    for wrong in ("51", "-1", "nan", "much", ""):
        with pytest.raises(base.ComputerError, match="it takes a number from 0 to 50$"):
            parts.does("type", text=wrong)
        assert parts.did == []
    parts.size.raises = True
    with pytest.raises(base.ComputerError, match="could not be set") as said:
        parts.does("type", text="7")
    assert parts.did == [] and "not enabled" not in str(said.value)  # (Windows' own words)


@pytest.mark.parametrize("more", [{"between": (0.0, 9.0), "value": True}, {"value": True}])
def test_a_read_only_slider_is_said_to_be_so(parts, more):
    parts.item = parts.part(50015, "Battery", **more)
    parts.item.CurrentIsReadOnly = True
    with pytest.raises(base.ComputerError, match="it is read-only"):
        parts.does("type", text="7")
    assert parts.did == []


def test_the_judge_is_told_where_a_slider_stands(parts):
    about = parts.words.reader.about
    one = base.Target(kind="slider", name="Size", stands=about(parts.size)["stands"])
    assert base.weighs("type", {"text": "7"}, one) == (
        'type into the slider "Size" (now at 12.5 from 0 to 50)'
    )
    assert about(parts.words)["stands"] == ""


def test_a_slider_with_no_range_is_given_its_value_and_never_typed_into(parts):
    parts.item = parts.part(50015, "Old", value=True)
    parts.does("type", text=" 60 ")
    assert parts.did == [("60", "Old", False)]
    for wrong in ("inf", "much"):
        with pytest.raises(base.ComputerError, match="it takes a number$"):
            parts.does("type", text=wrong)
    parts.item = parts.part(50015, "Its own")
    with pytest.raises(base.ComputerError, match="takes no number"):
        parts.does("type", text="60")
    assert parts.did == []
    # (a field is written into as before, also one that holds a number; a page's may say no range)
    for kind, between in ((50016, None), (50004, (0.0, 9.0))):
        parts.item = parts.part(kind, "Amount", between=between, value=True)
        assert parts.does("type", text="60").startswith("wrote 2 characters")
        assert parts.did == [("60", "Amount", True)]


@pytest.mark.parametrize(("op", "more"), [("scroll", {"dy": 1}), ("type", {"text": "7"})])
def test_a_scroll_and_a_slider_pass_what_a_press_through_its_program_does(
    parts, machine, monkeypatch, op, more
):
    parts.item = parts.size
    did = (55.0, "Page", False) if op == "scroll" else (7.0, "Size", False)
    parts.page.CurrentVerticalViewSize, parts.page.CurrentBoundingRectangle.bottom = 50, 250
    # (a program that comes to the front with it goes behind the user's window again)
    real = Part._does

    def comes(self, what):
        real(self, what)
        machine.seen.front = OURS

    with monkeypatch.context() as patch:
        patch.setattr(Part, "_does", comes)
        parts.does(op, **more)
    assert "pause" not in parts.did and parts.did[1:] == [("front", USERS)]
    # (where agents work in front, its window comes there and stays)
    machine.leads("front")
    parts.does(op, **more)
    assert parts.did[0] == ("front", OURS) and machine.seen.front == OURS and machine.watched()
    machine.leads("behind")
    # (another program there since it was let through, and a window no agent uses)
    keeper = {"path": "p", "program": "KeePass.exe"}
    for other, why in (({"path": "q"}, "not what it was"), (keeper, "password manager")):
        parts.judged = lambda other=other: monkeypatch.setattr(
            machine, "_target", lambda window: base.Target(window=window, browser=False, **other)
        )
        with pytest.raises(base.ComputerError, match=why):
            parts.does(op, **more)
        assert did not in parts.did and "hands" not in parts.did
        parts.judged = lambda: None
        monkeypatch.setattr(
            machine, "_target", lambda window: base.Target(window=window, path="p", browser=False)
        )


def test_a_slider_that_became_another_since_the_judge_was_told_is_not_set(parts):
    parts.item = parts.size
    parts.judged = lambda: setattr(parts, "item", parts.part(50015, "Price", between=(0.0, 50.0)))
    with pytest.raises(base.ComputerError, match="not what it was a moment ago"):
        parts.does("type", text="7")
    assert parts.did == []


def test_the_holder_of_words_is_the_nearest_button_or_row():
    if sys.platform != "win32":
        pytest.skip("Windows' own calls")
    from app.computer import windows

    def item(*kinds):
        if not kinds:
            return None
        invokes = lambda _number: kinds[0] < 0 or None  # noqa: E731
        return types.SimpleNamespace(
            CurrentControlType=abs(kinds[0]), up=kinds[1:], GetCurrentPattern=invokes
        )

    reader = windows.Reader.__new__(windows.Reader)
    walker = types.SimpleNamespace(GetParentElement=lambda one: item(*one.up))
    reader.one = types.SimpleNamespace(ControlViewWalker=walker)
    words, group, row, field, window = 50020, 50026, 50007, 50004, 50032
    deep = item(words, *[group] * 12, 50036, row, 50008)
    assert reader.holder(deep).CurrentControlType == row
    # (what can be pressed by itself, or lies beyond something that can)
    for kinds in ((-words, group, row), (words, -group, row), (words, 50003, row)):
        assert reader.holder(item(*kinds)) is None
    assert reader.holder(item(words, -group, 50000)).CurrentControlType == 50000
    for kinds in ((words, group, window), (words, field, row), (row, 50008), (words,)):
        assert reader.holder(item(*kinds)) is None


def test_a_program_that_comes_to_the_front_a_moment_late_goes_behind_again(machine, monkeypatch):
    monkeypatch.setattr(machine.reader, "all", lambda _window: [])
    seen = machine.seen
    seen.takes = "raises"
    number(machine)
    assert seen.front == USERS
    seen.front = OURS
    machine.read(OURS)
    assert seen.front == USERS


def test_no_alt_is_sent_among_the_users_keys(machine, monkeypatch):
    from app.computer import windows

    sent, seen = [], machine.seen
    monkeypatch.setattr(machine, "_front", types.MethodType(windows.Windows._front, machine))
    monkeypatch.setattr(machine.hands, "combination", sent.append)
    monkeypatch.setattr(machine.hands, "any_down", lambda: seen.switched)
    monkeypatch.setattr(windows.time, "sleep", lambda _seconds: None)
    for name in ("SetForegroundWindow", "BringWindowToTop", "IsIconic", "AttachThreadInput"):
        monkeypatch.setattr(windows.user32, name, lambda *_more: False)
    for idle, down, alts in ((100, False, 0), (700, True, 0), (700, False, 1)):
        seen.idle, seen.switched = idle, down
        assert not machine._front(OURS) and len(sent) == alts


@pytest.mark.parametrize(
    ("how", "goes"),
    [
        ({}, False),  # (they type in their own window)
        ({"clicked": True}, False),  # (or click in it)
        ({"clicked": True, "under": USERS + 1}, False),  # (or in a dialog of its program)
        ({"clicked": True, "under": OURS}, True),
        ({"clicked": True, "under": 99}, True),  # (the taskbar)
        ({"switched": True}, True),
    ],
)
def test_a_program_that_comes_late_stays_in_front_only_where_the_user_went_there(
    machine, how, goes
):
    seen = machine.seen
    seen.idle = 0
    number(machine)
    seen.front = OURS
    vars(seen).update(how)
    assert machine.watched() is not goes  # (looked after between two calls too)
    assert seen.front == (OURS if goes else USERS) and seen.told == []
    seen.front, seen.clicked, seen.switched = OURS, False, False
    if not goes:
        machine.late = (*machine.late[:2], time.monotonic() - 60)
    assert not machine.watched() and seen.front == OURS


def test_a_store_app_is_known_by_what_draws_in_its_frame(machine, monkeypatch):
    """All their frames are of one process of Windows' own."""
    from app.computer import windows

    draws = {USERS: 1, OURS: 5, OTHER: 6, 99: 5}
    monkeypatch.setattr(windows, "_pid", lambda _window: (7, 0))
    monkeypatch.setattr(windows, "_draws", draws.get)
    monkeypatch.setattr(machine, "onward", lambda *_at: None)
    seen = machine.seen
    number(machine)
    seen.front = 99
    machine.watched()
    assert seen.front == USERS
    seen.front = OTHER  # (another Store app the user went to)
    machine.watched()
    assert seen.front == OTHER
    with pytest.raises(base.ComputerError, match="another window came to the front"):
        machine._still(OURS)
    seen.front = 99
    machine._still(OURS)


def test_a_buttons_own_words_are_the_button(monkeypatch):
    if sys.platform != "win32":
        pytest.skip("Windows' own calls")
    from app.computer import windows

    def item(kind, name, *parts, invoke=False):
        rect = types.SimpleNamespace(left=0, top=0, right=9, bottom=9)
        found = types.SimpleNamespace(Length=len(parts), GetElement=lambda n: parts[n])
        return types.SimpleNamespace(
            CurrentControlType=kind,
            CurrentName=name,
            CurrentIsPassword=False,
            CurrentBoundingRectangle=rect,
            GetCurrentPattern=lambda _number: invoke or None,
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
    # (of a row the row, but for what can be pressed by itself in it)
    mail = item(50007, "a mail", item(50026, "", words))
    assert at(mail) == ("text", "Save it", False)  # (no row that a press chooses)
    mail.GetCurrentPattern = lambda number: number == 10010
    mail.GetCurrentPropertyValue = lambda _number: False
    assert at(mail) == ("list item", "a mail", True)
    assert at(item(50007, "a mail", item(50000, "Delete"))) == ("button", "Delete", True)
    assert at(item(50000, "Open", item(50000, "Close"))) == ("button", "Close", True)


def test_the_schema_offers_both_ways():
    from app.toolbox.computer_tools import COMPUTER_SCHEMAS

    said = json.dumps(COMPUTER_SCHEMAS)
    assert '"behind"' in said and '"front": {"type": "boolean"' in said
