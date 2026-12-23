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
    monkeypatch.setattr(one.reader, "stands_for", {"words": "row", "item": "item"}.get)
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


@pytest.mark.parametrize(("clicked", "under"), [(True, OURS), (True, USERS), (False, OURS)])
def test_a_click_into_the_window_held_in_front_makes_it_the_users(machine, clicked, under):
    seen = machine.seen
    machine.leads("front")
    machine.keys(OURS, "f2", 1)
    machine.held.since -= 1
    seen.idle, seen.clicked, seen.under = 0, clicked, under
    assert not machine.watched() and seen.told == ["touched"] and machine.held is None
    assert seen.front == (OURS if clicked and under == OURS else USERS)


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
        machine.last = None
        seen.did.clear()
        point(machine, **more)
        assert "through" not in seen.did and "hands" in seen.did
    seen.at, seen.did[:] = {"kind": "text", "name": "a mail", "whole": False, "item": 1}, []
    point(machine)
    assert "through" not in seen.did


def test_a_rows_own_words_are_pressed_by_number_as_the_row_and_again_with_the_mouse(
    machine, monkeypatch
):
    monkeypatch.setattr(machine, "_item", lambda _window, _element: "words")
    monkeypatch.setattr(machine, "_middle", lambda _window, _element: (5, 5))
    number(machine)
    assert machine.seen.did == ["through"] and machine.last == "row"
    number(machine)
    assert "hands" in machine.seen.did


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
        (item(row, reading.INVOKE), True, ["opened"]),
        (item(row), False, []),
        (item(button, *both), True, ["opened"]),
    ):
        did.clear()
        assert reader.pressed(one) is says_ and did == does
    # (a button is not given the keyboard: that would bring its program to the front)
    assert focus == [True, True, False]
    assert (reader.one.AutoSetFocus, reader.one.TransactionTimeout) == (True, 20_000)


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
    assert reader.stands_for(deep).CurrentControlType == row
    for alone in (item(-words, group, row), item(words, window), item(row, 50008)):
        assert reader.stands_for(alone) is alone  # (the first can be pressed by itself)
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


@pytest.mark.parametrize(
    ("how", "goes"),
    [
        ({}, False),  # (they type in their own window)
        ({"clicked": True}, False),  # (or click in it)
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
    assert at(item(50007, "a mail", item(50026, "", words))) == ("list item", "a mail", True)
    assert at(item(50007, "a mail", item(50000, "Delete"))) == ("button", "Delete", True)
    assert at(item(50007, "a mail", item(50000, ""))) == ("list item", "a mail", False)
    assert at(item(50007, "a mail", item(50020, "Undo", invoke=True))) == ("text", "Undo", True)
    assert at(item(50007, "a mail", item(50006, "", invoke=True))) == ("list item", "a mail", False)
    assert at(item(50000, "Open", item(50000, "Close"))) == ("button", "Close", True)


def test_the_schema_offers_both_ways():
    from app.toolbox.computer_tools import COMPUTER_SCHEMAS

    said = json.dumps(COMPUTER_SCHEMAS)
    assert '"behind"' in said and '"front": {"type": "boolean"' in said
