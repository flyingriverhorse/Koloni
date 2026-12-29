"""0.2.2: a Mac's side of working behind the user's windows or in front of them, and of what a step
led to: found by name, the windows beside it, a point pressed through its program. On a stand-in for
the calls to macOS (`tests.test_computer_macos.FakeMac`)."""

import time

import pytest

from app.computer import base, macos, macos_calls, macos_hands, worker
from app.computer.macos_calls import Window
from app.computer.worker import Worker
from tests.conftest import scaled
from tests.test_computer_macos import (
    BROWSER,
    NOTES,
    TERMINAL,
    FakeMac,
    Item,
    looked,
    needs_a_mac,
    on,
)


@pytest.fixture(params=[True, False], ids=["counted", "not counted"])
def mac(request):
    """The user has the browser in front; the agent works in Notes. macOS counts KOLONİ's own input
    as input, or does not: that is not known."""
    one = FakeMac()
    one.in_front, one.counts = BROWSER, request.param
    return one


def told(mac):
    events = []
    one = on(mac)
    one.tell = events.append
    return one, events


def touch(mac, clicked=False):
    """The user uses the mouse, now."""
    mac.since, mac.click = 0.0, 0.0 if clicked else 100.0


# --- in front --------------------------------------------------------------------------------


def test_behind_each_step_that_needs_the_keyboard_gives_it_back(mac):
    one, _events = told(mac)
    assert one.leads("behind") is False
    one.keys(1, "down", 1)
    assert mac.in_front == BROWSER and mac.did("warp") and not one.watched()


def test_in_front_a_window_stays_there_till_the_user_touches_anything(mac, monkeypatch):
    one, events = told(mac)
    assert one.leads("front") is True
    one.keys(1, "down", 1)
    assert mac.in_front == NOTES and not mac.did("warp") and one.watched()
    monkeypatch.setattr(one, "_pause", lambda: pytest.fail("nobody is waited for"))
    one.keys(1, "down", 1)
    time.sleep(macos_hands.SLACK + 0.02)
    touch(mac)
    assert one.watched() is False
    assert mac.in_front == BROWSER and events == [{"event": "touched"}]
    assert not mac.did("warp")  # (the mouse is in the user's hand)
    # (theirs till they are away, or it is asked for again)
    mac.since = 10.0
    assert one.leads("front") is False
    one.hands._theirs -= base.AWAY
    assert one.leads("front") is True


def test_a_window_is_brought_to_the_front_again_where_the_agent_asks_after_a_touch(mac):
    one, _events = told(mac)
    one.leads("front")
    one.keys(1, "down", 1)
    time.sleep(macos_hands.SLACK + 0.02)
    touch(mac)
    one.watched()
    mac.since = macos.PAUSE + 1
    assert "in front now" in one.window(1, "front", {})
    assert mac.in_front == NOTES and one.watched()


PLACES = ["drag", "press", "scroll", "type", "keys"]


@pytest.mark.parametrize("does", PLACES)
def test_in_front_kolonis_own_input_is_never_the_users_touch(mac, does):
    one = looked(mac)
    mac.in_front, events = BROWSER, []
    one.tell = events.append
    one.leads("front")
    for _ in range(2):
        {
            "drag": lambda: one.press(1, None, 5, 5, "left", False, [200, 200]),
            "press": lambda: one.press(1, None, 5, 5, "left", True, None),
            "scroll": lambda: one.scroll(1, 5, 5, 3),
            "type": lambda: one.type(1, None, "tea\n"),
            "keys": lambda: one.keys(1, "down", 3),
        }[does]()
        time.sleep(macos_hands.SLACK + 0.03)
        assert one.watched()
    assert mac.in_front == NOTES and events == []


@pytest.mark.parametrize(
    ("clicked", "into", "front"),
    [(True, NOTES, NOTES), (True, TERMINAL, BROWSER), (False, NOTES, BROWSER)],
)
def test_a_click_into_the_window_held_in_front_makes_it_the_users(mac, clicked, into, front):
    one, events = told(mac)
    one.leads("front")
    one.keys(1, "down", 1)
    time.sleep(macos_hands.SLACK + 0.02)
    touch(mac, clicked)
    mac.under = Item("AXTextArea", AXWindow=mac.ax(into))
    mac.under.pid = into
    assert one.watched() is False
    assert mac.in_front == front and events == [{"event": "touched"}]


def test_a_click_into_a_dialog_of_the_window_held_in_front_leaves_both_to_the_user(mac):
    one, _events = told(mac)
    one.leads("front")
    one.keys(1, "down", 1)
    time.sleep(macos_hands.SLACK + 0.02)
    touch(mac, clicked=True)
    mac.under = Item("AXButton", AXWindow=mac.also(9, NOTES, "Sure?"))
    mac.under.pid = NOTES
    assert one.watched() is False and mac.in_front == NOTES


# (held in front, for one step alone, for the steps of a call, in front already)
PATHS = [("front", BROWSER), ("behind", BROWSER), ("call", BROWSER), ("behind", NOTES)]


@pytest.mark.parametrize(("way", "front"), PATHS)
@pytest.mark.parametrize("does", ["type", "keys", "drag"])
def test_a_touch_in_the_middle_stops_it_on_every_path(mac, monkeypatch, does, way, front):
    one, events = looked(mac), []
    one.tell = events.append
    mac.in_front = front
    one.leads(way)
    name = {"type": "letter", "keys": "combination", "drag": "move"}[does]
    done, real = [], getattr(one.hands, name)

    def second(*args, **more):
        real(*args, **more)
        done.append(args)
        if len(done) == 2:
            time.sleep(0.03)
            touch(mac)

    monkeypatch.setattr(one.hands, name, second)
    with pytest.raises(base.ComputerError, match="took the mouse and keyboard back"):
        {
            "type": lambda: one.type(1, None, "abcd"),
            "keys": lambda: one.keys(1, "down", 4),
            "drag": lambda: one.press(1, None, 5, 5, "left", False, [200, 200]),
        }[does]()
    assert len(done) == 2 and mac.in_front == front and one.held is None
    assert events == ([{"event": "touched"}] if way == "front" else [])
    assert not mac.did("warp")  # (the mouse is in the user's hand)


def test_a_drag_stops_where_the_user_takes_the_mouse(mac, monkeypatch):
    one = looked(mac)
    mac.in_front = BROWSER
    one.leads("front")
    move, moves = one.hands.move, []

    def moved(x, y, dragged=False):
        move(x, y, dragged)
        if dragged:
            moves.append(x)
            time.sleep(0.03)
            touch(mac)

    monkeypatch.setattr(one.hands, "move", moved)
    with pytest.raises(base.ComputerError, match="took the mouse and keyboard back"):
        one.press(1, None, 5, 5, "left", False, [200, 200])
    assert len(moves) == 1
    # (Esc before the button goes up: nothing is dropped there)
    ends = [line for line in mac.log if line[:3] == ("key", 53, True) or line[:2] == ("mouse", 2)]
    assert [line[0] for line in ends[:2]] == ["key", "mouse"]


def test_the_steps_of_a_call_wait_once_and_give_back_at_its_end(mac, monkeypatch):
    one, events = told(mac)
    waits = []
    monkeypatch.setattr(one, "_pause", lambda: waits.append(1))
    assert one.leads("call") is False
    one.keys(1, "down", 1)
    one.keys(1, "down", 1)
    assert waits == [1] and mac.in_front == NOTES
    one.leads("behind")
    assert mac.in_front == BROWSER and events == []


def test_once_the_work_is_over_its_window_stays_and_a_touch_moves_nothing(mac):
    one, events = told(mac)
    one.leads("front")
    one.keys(1, "down", 1)
    assert one.leads("") is False
    touch(mac)
    assert one.watched() is False and mac.in_front == NOTES and events == []


def test_without_accessibility_nothing_leads_and_it_is_said_where_a_program_opens(
    mac, monkeypatch, tmp_path
):
    monkeypatch.setattr(macos, "COMES_WITHIN", 0.1)
    mac.given = (False, True)
    one, _events = told(mac)
    assert one.leads("front") is False and one.watched() is False
    with pytest.raises(base.ComputerError, match='"Accessibility"'):
        one.window(1, "front", {})
    said, _process, _came = one.open(str(tmp_path), "", str(tmp_path))
    assert "not kept in front" in said and '"Accessibility"' in said


def test_another_window_of_the_program_the_user_had_in_front_is_there_again(mac):
    """The user writes in one window of Notes, the agent in another."""
    theirs = mac.also(9, NOTES, "mine")
    app = mac.apps[NOTES].said
    app["AXFocusedWindow"], mac.in_front = theirs, NOTES
    put = mac.put

    def focused(item, name, value):
        if name == "AXMain":
            app["AXFocusedWindow"] = item
        return put(item, name, value)

    mac.put = focused
    one, _events = told(mac)
    one.keys(1, "down", 1)
    assert mac.did("key") and app["AXFocusedWindow"] is theirs and theirs.done == ["AXRaise"]


def test_a_window_in_front_already_is_not_raised_anew_which_would_close_its_menu(mac):
    one, _events = told(mac)
    one.leads("call")
    one.keys(1, "down", 1)
    mac.apps[NOTES].said["AXFocusedWindow"] = mac.ax(NOTES)
    raised = len(mac.ax(NOTES).done)
    one.keys(1, "enter", 1)
    assert len(mac.ax(NOTES).done) == raised


def test_a_program_that_comes_to_the_front_a_moment_late_goes_behind_again(mac):
    mac.ax(NOTES).holds(Item("AXButton", AXTitle="Save", actions=["AXPress"]))
    one, _events = told(mac)
    one.read(1)
    one.press(1, 1, None, None, "left", False, None)
    mac.in_front = NOTES
    one.read(1)
    assert mac.in_front == BROWSER
    time.sleep(0.05)
    mac.in_front, mac.since = NOTES, 0.0  # (a key, typed on in their own window)
    assert one.watched() and mac.in_front == BROWSER
    one.late = (*one.late[:2], one.late[2] - macos.LATE, one.late[3])
    mac.in_front = NOTES
    assert not one.watched() and mac.in_front == NOTES


def pressed_behind(mac):
    """A button of Notes pressed through its program, the user in the browser."""
    mac.ax(NOTES).holds(Item("AXButton", AXTitle="Save", actions=["AXPress"]))
    one, _events = told(mac)
    one.read(1)
    one.press(1, 1, None, None, "left", False, None)
    assert one.watched()
    time.sleep(0.03)
    return one


@pytest.mark.parametrize(("at", "stays"), [(TERMINAL, True), (NOTES, True), (BROWSER, False)])
def test_a_click_outside_the_users_own_program_is_their_going_there(mac, at, stays):
    one = pressed_behind(mac)
    touch(mac, clicked=True)
    mac.under = Item("AXGroup", AXWindow=mac.ax(at))
    mac.under.pid = at
    assert one.watched() is not stays
    mac.in_front = NOTES  # (a moment after the click)
    one.watched()
    assert mac.in_front == (NOTES if stays else BROWSER)


def test_a_switch_by_the_keys_stays_though_macos_goes_there_after_a_look(mac):
    one = pressed_behind(mac)
    mac.since = mac.modifier = 0.0  # (Cmd let go of)
    assert one.watched()  # (their program is in front still)
    mac.in_front = NOTES
    assert not one.watched() and mac.in_front == NOTES


def test_kolonis_own_modifier_key_is_no_switch_of_the_users(mac):
    one = pressed_behind(mac)
    one.hands.combination(["meta"], 1)
    mac.in_front = NOTES
    assert one.watched() and mac.in_front == BROWSER


def test_a_press_through_its_program_keeps_a_window_held_in_front_there(mac):
    mac.ax(NOTES).holds(Item("AXButton", AXTitle="Save", actions=["AXPress"]))
    one, _events = told(mac)
    one.read(1)
    one.leads("front")
    one.press(1, 1, None, None, "left", False, None)
    assert mac.in_front == NOTES and one.watched() and not mac.did("mouse")


# --- whose an input was ----------------------------------------------------------------------


def test_kolonis_own_input_and_click_are_not_the_users(mac):
    hands = on(mac).hands
    began = time.monotonic()
    for _ in range(3):
        with hands.button("left", (1.0, 1.0)):
            pass
        hands.letter("a")
    assert hands.idle() > 50 and not hands.clicked(began)
    time.sleep(macos_hands.SLACK + 0.02)
    mac.since = mac.click = 0.0
    time.sleep(macos_hands.SLACK + 0.02)
    hands.letter("b")  # (KOLONİ's own after it does not hide it)
    assert hands.idle() < 5 and hands.clicked(began)


def test_a_busy_mac_does_not_make_kolonis_own_input_the_users(mac, monkeypatch):
    hands, busy = on(mac).hands, [0.03]
    for of in ("since_input", "since_click", "since_modifier"):
        read = getattr(mac, of)
        # (held up on its way there, so that each input seems to be from that much earlier)
        monkeypatch.setattr(mac, of, lambda read=read: time.sleep(busy[0]) or read())
    began = time.monotonic()
    with hands.button("left", (1.0, 1.0)):
        pass
    hands.combination(["meta"], None)
    busy[0] = 0
    assert hands.idle() > 50 and not hands.clicked(began) and not hands.switched(began)
    time.sleep(macos_hands.SLACK + 0.02)
    mac.since = mac.click = 0.0
    assert hands.idle() < 5 and hands.clicked(began)


def test_a_mac_that_does_not_count_kolonis_input_is_waited_for_three_times_alone(monkeypatch):
    mac = FakeMac()
    mac.counts = False
    monkeypatch.setattr(macos_hands, "STAMP_WITHIN", 0.02)
    hands = on(mac).hands
    for _ in range(4):
        hands.letter("a")
    assert hands._misses == macos_hands.MISSES and hands.idle() > 50
    mac.since = 0.0
    assert hands.idle() < 5


@needs_a_mac
def test_an_empty_event_of_macos_own_is_not_the_users_input():
    mac = macos_calls.Mac()
    quartz = mac.quartz
    empty = quartz.CGEventCreate(None)
    quartz.CGEventSetType(empty, 0)  # (kCGEventNull)
    until, told_apart = time.monotonic() + scaled(10), False
    # (more than once: another test may press a key of its own meanwhile)
    while not told_apart and time.monotonic() < until:
        time.sleep(0.1)
        began = time.monotonic()
        quartz.CGEventPost(0, empty)
        time.sleep(0.05)
        users = mac.since_input()  # (read first: held up after it, the empty event is no older)
        since = time.monotonic() - began
        any_input = quartz.CGEventSourceSecondsSinceLastEventType(1, 0xFFFFFFFF)
        told_apart = any_input < since < users
    assert told_apart


# --- the rows of a list ----------------------------------------------------------------------


def a_list(mac, *cell, settable=("AXSelectedRows",), row=(), **said):
    """A list in Notes as Apple's tables are: a row, a cell in it, and what that holds."""
    first = Item("AXRow", actions=row, **said).holds(Item("AXCell").holds(*cell))
    table = Item("AXTable", settable=settable).holds(first)
    mac.ax(NOTES).holds(table)
    table.said["AXParent"] = mac.ax(NOTES)
    for it in (*cell, first, table):
        it.pid = NOTES
        it.said["AXWindow"] = mac.ax(NOTES)
    one = looked(mac)
    mac.under, mac.in_front = cell[0], BROWSER
    return one, table, first


def test_a_point_on_a_row_chooses_the_row_through_its_program(mac):
    one, table, row = a_list(mac, Item("AXStaticText", AXValue="Anna"), row=["AXPress"])
    one.clicks = True  # (a single left press)
    seen = one.target(1, x=5, y=5)
    assert (seen.kind, seen.name, seen.chooses) == ("row", "Anna", True)  # (as the judge is told)
    one.clicks = False  # (a double click, a drag: the mouse's)
    seen = one.target(1, x=5, y=5)
    assert (seen.kind, seen.name, seen.chooses) == ("text", "Anna", False)
    assert "what is at the point" in one.press(1, None, 5, 5, "left", False, None)
    assert table.said["AXSelectedRows"] == [row] and row.done == [] and not mac.did("mouse")
    assert mac.in_front == BROWSER


def test_a_rows_words_by_their_number_choose_the_row(mac):
    one, table, row = a_list(mac, Item("AXStaticText", AXValue="Anna"))
    assert one.read(1) == ['[1] text "Anna"']
    assert "element 1" in one.press(1, 1, None, None, "left", False, None)
    assert table.said["AXSelectedRows"] == [row] and not mac.did("mouse")


@pytest.mark.parametrize(
    ("part", "more"),
    [
        (Item("AXStaticText", AXValue="Anna"), {"AXSelected": True}),  # (chosen already)
        (Item("AXStaticText", AXValue="Anna"), {"settable": ()}),  # (a web page's table)
        (Item("AXImage", actions=["AXPress"], AXDescription="a flag"), {}),
        (Item("AXTextField", AXValue="Anna"), {}),
    ],
)
def test_what_is_no_plain_part_of_a_row_is_clicked(mac, part, more):
    one, table, _row = a_list(mac, part, **more)
    assert "clicked the point" in one.press(1, None, 5, 5, "left", False, None)
    assert "AXSelectedRows" not in table.said and mac.did("mouse")


def asking(one):
    """The helper on that Mac: `told()` what a press of what is at the point, or of an element,
    reaches, with what the judge is asked of it; `press()` the step let through as that."""
    helper = Worker(one, lambda _event: None)
    more = {"button": "left", "double": False, "to": None}

    def call(op, element, **args):
        at = {"x": 5, "y": 5} if element is None else {"x": None, "y": None}
        asked = {"window": 1, "element": element, **at, **args}
        return helper.answer({"id": 1, "op": op, "args": asked, "port": 8790})

    def told(element=None):
        seen = call("target", element, clicks=base.clicks("press", more))["ok"]
        reached = {key: seen[key] for key in ("kind", "name", "chooses", "shell")}
        return seen["expect"], base.weighs("press", more, base.Target(**reached))

    def press(expect, element=None):
        said = call("press", element, **more, expect=expect)
        return said.get("error") or said["ok"]["said"]

    return told, press


@pytest.mark.parametrize("element", [None, 1], ids=["point", "number"])
@pytest.mark.parametrize("row", [(), ("AXPress",)], ids=["plain", "opens"])
def test_a_row_is_chosen_unasked_and_a_click_on_its_words_is_weighed(mac, element, row):
    """`Delete` in the row takes a click alone: its program says of it no more than of words."""
    one, table, first = a_list(mac, Item("AXStaticText", AXValue="Delete"), row=row)
    one.read(1)
    told, press = asking(one)
    expect, weighed = told(element)
    assert (expect["kind"], weighed) == ("row", None)
    assert "mouse left alone" in press(expect, element)
    assert table.said["AXSelectedRows"] == [first] and first.done == [] and not mac.did("mouse")
    # (once more: choosing it does nothing, so the mouse would click the words)
    assert "not what it was" in press(expect, element) and not mac.did("mouse")
    expect, weighed = told(element)
    assert weighed == 'press the text "Delete"'
    assert "clicked" in press(expect, element) and mac.did("mouse") and first.done == []


@pytest.mark.parametrize("element", [None, 1], ids=["point", "number"])
def test_a_row_chosen_since_the_judge_was_told_is_not_clicked(mac, element):
    one, _table, first = a_list(mac, Item("AXStaticText", AXValue="Delete"))
    one.read(1)
    told, press = asking(one)
    expect, _weighed = told(element)
    first.said["AXSelected"] = True  # (by the user, or by the program)
    assert "not what it was" in press(expect, element) and not mac.did("mouse")
    # (...and where it happens once the step is under way)
    first.said["AXSelected"] = False
    one._need = lambda _permission: first.said.update(AXSelected=True)
    assert "not what it was" in press(expect, element) and not mac.did("mouse")


@pytest.mark.parametrize("element", [None, 1], ids=["point", "number"])
def test_a_row_that_does_not_let_itself_be_chosen_is_not_clicked_unasked(mac, element):
    one, _table, _first = a_list(mac, Item("AXStaticText", AXValue="Delete"))
    one.read(1)
    told, press = asking(one)
    put = mac.put
    mac.put = lambda item, name, value: name != "AXSelectedRows" and put(item, name, value)
    assert "did not let itself be chosen" in press(told(element)[0], element)
    assert not mac.did("mouse")
    expect, weighed = told(element)
    assert weighed == 'press the text "Delete"' and "clicked" in press(expect, element)


BUY = 'press the button "Buy"'
NAMELESS = "press a point with no name on it"


@pytest.mark.parametrize(
    ("part", "weighs"),
    [
        (lambda: Item("AXButton", AXTitle="Buy", actions=["AXPress"]), BUY),
        (lambda: Item("AXImage", actions=["AXPress"]), NAMELESS),
        (lambda: Item("AXSlider"), NAMELESS),
        (lambda: Item("AXGroup"), None),  # (an empty part of the row)
    ],
    ids=["button", "pressed itself", "slider", "empty"],
)
@pytest.mark.parametrize("why", ["a web page's", "chosen already", "pressed last"])
def test_a_row_the_mouse_clicks_is_told_as_what_lies_at_its_middle(mac, part, weighs, why):
    """By the row's own number. Its AXPress, which may open it, is never used."""
    lets = () if why == "a web page's" else ("AXSelectedRows",)
    lies = part()
    one, table, row = a_list(mac, lies, settable=lets, row=["AXPress"], AXDescription="Shoes")
    assert one.read(1)[0] == '[1] row "Shoes"'
    row.said["AXSelected"] = why == "chosen already"
    one.last = row if why == "pressed last" else None
    told, press = asking(one)
    expect, weighed = told(1)
    assert weighed == weighs and not expect["chooses"]
    assert "clicked element 1" in press(expect, 1)
    assert mac.did("mouse")[0][2:4] == (45, 50)  # (its middle: 20 + 50 / 2, 40 + 20 / 2)
    assert lies.done == row.done == [] and "AXSelectedRows" not in table.said


def test_a_row_under_another_window_of_its_program_is_weighed_as_a_point(mac):
    one, _table, _row = a_list(mac, Item("AXGroup"), settable=(), AXDescription="Shoes")
    one.read(1)
    mac.under = Item("AXButton", AXTitle="Delete", AXWindow=mac.also(9, NOTES, "Sure?"))
    mac.under.pid = NOTES
    assert asking(one)[0](1)[1] == 'press the point "Shoes"'


def test_a_nameless_part_of_a_row_that_is_pressed_itself_is_weighed_at_a_point(mac):
    one, _table, _row = a_list(mac, Item("AXImage", actions=["AXPress"]), AXDescription="Shoes")
    assert asking(one)[0]()[1] == NAMELESS


def test_a_row_listed_itself_is_not_clicked_where_it_was_chosen_since(mac):
    said = {"AXDescription": "Invoice 12"}
    one, _table, first = a_list(mac, Item("AXGroup"), **said)
    one.read(1)
    told, press = asking(one)
    expect, weighed = told(1)
    assert weighed is None and expect["chooses"]
    first.said["AXSelected"] = True
    assert "not what it was" in press(expect, 1) and not mac.did("mouse")


def test_words_that_a_field_or_a_document_holds_are_read_where_a_dialog_says_them_too(mac):
    warns = "Delete all?"
    mac.ax(NOTES).holds(
        Item("AXTextArea", AXValue=warns),
        Item("AXSheet").holds(Item("AXStaticText", AXValue=warns)),
        Item("AXRow").holds(
            Item("AXTextField", AXValue=warns), Item("AXStaticText", AXValue=warns)
        ),
    )
    assert sum(warns in line for line in on(mac).read(1)) == 4


def test_a_button_in_a_row_is_pressed_not_the_row(mac):
    button = Item("AXButton", AXTitle="Delete", actions=["AXPress"])
    one, table, _row = a_list(mac, button)
    one.press(1, None, 5, 5, "left", False, None)
    assert button.done == ["AXPress"] and "AXSelectedRows" not in table.said


def test_a_reading_leaves_out_what_a_row_says_already_and_the_windows_own_buttons(mac):
    words = [Item("AXStaticText", AXValue=one) for one in ("Anna", "9", "new")]
    one, _table, _row = a_list(mac, *words, AXDescription="Anna, 9:12, unread")
    close = Item("AXButton", AXSubrole="AXCloseButton")
    mac.ax(NOTES).said["AXChildren"].insert(0, close)
    lines = one.read(1)
    assert lines == ['[1] row "Anna, 9:12, unread"', '[2] text "9"', '[3] text "new"']
    assert one._item(1, one.find(1, None, "Anna"))[0] is words[0]


def test_a_program_that_starts_has_nothing_to_use_while_only_its_menus_are_there(monkeypatch):
    menus = ['[1] text "Loading"', '[2] menu item "File › Save"']
    monkeypatch.setattr(base, "MAC", True)
    assert worker._still_empty(menus)
    assert not worker._still_empty([*menus, '[3] text field "Body"'])


# --- a point, a name, the windows beside -----------------------------------------------------


def words_on(mac, role="AXButton", **said):
    """A button with its words in it, and the words what lies at the point."""
    words = Item("AXStaticText", AXValue="Delete", AXWindow=mac.ax(NOTES))
    button = Item(role, actions=["AXPress"], AXTitle="Delete all", AXWindow=mac.ax(NOTES), **said)
    button.holds(words)
    button.said["AXParent"] = mac.ax(NOTES)
    words.pid = button.pid = NOTES
    one = looked(mac)
    mac.under, mac.in_front = words, BROWSER
    return one, button


def test_a_point_over_a_button_is_pressed_through_its_program_the_mouse_left_alone(mac):
    one, button = words_on(mac)
    seen = one.target(1, x=5, y=5)
    assert (seen.kind, seen.name) == ("button", "Delete all")  # (what the judge is told)
    assert "what is at the point" in one.press(1, None, 5, 5, "left", False, None)
    assert button.done == ["AXPress"] and not mac.did("mouse") and mac.in_front == BROWSER
    # (it may not have answered: the same again goes with the mouse)
    assert "clicked the point" in one.press(1, None, 5, 5, "left", False, None)
    assert button.done == ["AXPress"] and mac.did("mouse")


def test_a_point_whose_button_does_not_answer_its_program_is_clicked(mac):
    one, button = words_on(mac)
    mac.do = lambda _item, _action: -25202  # (kAXErrorInvalidUIElement)
    assert "clicked the point" in one.press(1, None, 5, 5, "left", False, None)
    assert mac.did("mouse") and one.last is None and button.done == []


@pytest.mark.parametrize("role", ["AXTextArea", "AXPopUpButton"])
def test_a_point_over_anything_else_is_clicked(mac, role):
    one, _item = words_on(mac, role)
    assert "clicked the point" in one.press(1, None, 5, 5, "left", False, None)


@pytest.mark.parametrize(("role", "refused"), [("AXButton", True), ("AXGroup", False)])
def test_a_browsers_own_prompt_over_the_point_is_not_pressed_unasked(role, refused):
    """A window of the browser's with no address, over the page let through."""
    mac = FakeMac()
    page = mac.ax(BROWSER)
    page.said.update({"AXTitle": "a page", "AXDocument": "https://a.example/"})
    mac.listed[2] = Window(3, BROWSER, "a page", 0, True, page.place)
    prompt = mac.also(9, BROWSER, "", (0.0, 40.0, 300.0, 200.0))
    one = on(mac)
    asks = Worker(one, lambda _event: None)
    mac.under = Item(role, AXTitle="Allow", AXWindow=prompt)
    mac.under.pid = BROWSER
    one.look(3, None, lambda _one: False)

    def asked(op, **args):
        return asks.answer({"id": 1, "op": op, "args": args, "port": 8790})

    at = {"window": 3, "element": None, "x": 5, "y": 5}
    expect = asked("target", **at)["ok"]["expect"]
    more = {"button": "left", "double": False, "to": None, "expect": expect}
    said = asked("press", **at, **more).get("error", "")
    assert ("a prompt of the browser's covers that point" in said) is refused
    assert bool(mac.did("mouse")) is not refused


def test_a_scroll_by_an_element_turns_the_wheel_over_it(mac):
    mac.ax(NOTES).holds(Item("AXTable", (40, 60, 20, 10), AXTitle="Teas"))
    one = on(mac)
    one.read(1)
    one.scroll(1, None, None, 2, element=1)
    turned = mac.log.index(mac.did("wheel")[0])
    assert ("mouse", 5, 50, 65, 0, 1) in mac.log[:turned] and len(mac.did("wheel")) == 2


@pytest.mark.parametrize("role", ["AXSlider", "AXIncrementor", "AXPopUpButton", "AXComboBox"])
def test_a_scroll_by_what_the_wheel_would_set_is_refused(mac, role):
    part = Item("AXButton", (40, 60, 20, 10), AXTitle="More")
    held = Item(role, (40, 60, 20, 10), AXTitle="Amount")
    part.said["AXParent"] = held
    mac.ax(NOTES).holds(held, part)
    one = on(mac)
    assert len(one.read(1)) == 2
    for element in (1, 2):  # (it, and a part of it)
        with pytest.raises(base.ComputerError, match="the wheel over a slider"):
            one.scroll(1, None, None, 2, element=element)
    assert not mac.did("wheel") and mac.in_front == BROWSER


def test_a_scroll_by_an_element_out_of_sight_is_not_told_to_scroll_there(mac):
    item = Item("AXTable", (40, 60, 20, 10), AXTitle="Teas")
    mac.ax(NOTES).holds(item)
    one = on(mac)
    one.read(1)
    item.place = (40, 60, 0, 0)
    with pytest.raises(base.ComputerError, match="not on the screen: scroll by one that is"):
        one.scroll(1, None, None, 2, element=1)


def test_an_element_is_found_by_its_name_and_one_made_anew_under_its_number(mac):
    save = Item("AXButton", AXTitle="Save", actions=["AXPress"])
    mac.ax(NOTES).holds(save, Item("AXStaticText", AXValue="Name"))
    one = on(mac)
    one.read(1)
    anew = Item("AXButton", AXTitle="Save", actions=["AXPress"])
    shown = [Item("AXLink", AXTitle="More"), anew, Item("AXStaticText", AXValue="More")]
    mac.ax(NOTES).holds(*shown)
    assert one.find(1, 1, None) == 1 and one._item(1, 1)[0] is anew
    assert one.find(1, None, "more") == 3 and one._item(1, 3)[0] is shown[0]  # (not its words)
    with pytest.raises(base.ComputerError, match="no elements"):
        one.find(1, None, "Send")
    mac.ax(NOTES).holds(anew, save)
    with pytest.raises(base.ComputerError, match="2 elements"):
        one.find(1, 1, None)


@pytest.mark.parametrize(("window", "pid"), [(1, NOTES), (2, TERMINAL)])
def test_a_menus_command_is_found_by_name_but_not_a_terminals(mac, window, pid):
    paste = Item("AXMenuItem", AXTitle="Paste")
    edit = Item("AXMenuBarItem", AXTitle="Edit").holds(Item("AXMenu").holds(paste))
    first = Item("AXMenuBarItem", AXTitle="Apple")
    mac.apps[pid].said["AXMenuBar"] = Item("AXMenuBar").holds(first, edit)
    one = on(mac)
    if pid == NOTES:
        assert one._item(1, one.find(window, None, "Edit › Paste"))[0] is paste
    else:
        with pytest.raises(base.ComputerError, match="no elements"):
            one.find(window, None, "Edit › Paste")


def test_the_windows_beside_are_the_programs_put_away_ones_too_and_no_menus(mac):
    away = (50.0, 50.0, 300.0, 200.0)
    mac.also(8, NOTES, "old", away)
    mac.listed[-1] = Window(8, NOTES, "old", 0, False, away)
    mac.listed += [
        Window(9, NOTES, "closed", 0, False, (60.0, 60.0, 100.0, 100.0)),  # (in no list of its)
        Window(10, NOTES, "", 101, True, (0.0, 0.0, 200.0, 300.0)),  # (an open menu)
    ]
    assert on(mac).beside(NOTES) == [1, 8]
    mac.given = (False, True)
    assert on(mac).beside(NOTES) == [1]


# --- a program opened ------------------------------------------------------------------------


@pytest.mark.parametrize("way", ["front", "behind"])
def test_a_program_opened_is_the_systems_word_and_comes_to_the_front_where_agents_work_there(
    mac, monkeypatch, tmp_path, way
):
    monkeypatch.setattr(macos, "COMES_AGAIN", 0.1)
    new = Window(60, TERMINAL, "new", 0, True, (500.0, 300.0, 600.0, 400.0))
    mac.also(60, TERMINAL, "new", new.place)
    mac.listed.pop()
    mac.comes, mac.opened = [new, Window(61, NOTES, "?", 0, True, new.place)], (TERMINAL, "")
    app = tmp_path / "Terminal.app"
    app.mkdir()
    one, _events = told(mac)
    one.leads(way)
    _said, process, came = one.open(str(app), "", str(tmp_path))
    assert process is None  # (it ran before)
    assert [(it.window, it.opened, it.before) for it in came] == [
        (60, True, False),
        (61, False, False),
    ]
    assert mac.in_front == (TERMINAL if way == "front" else BROWSER)


@pytest.mark.parametrize("ran", [True, False])
def test_a_file_in_a_program_the_user_had_open_makes_that_none_of_the_agents(mac, tmp_path, ran):
    mac.comes = [Window(60, NOTES, "a.txt", 0, True, (500.0, 300.0, 600.0, 400.0))]
    mac.opened, every = (NOTES, ""), mac.processes()
    before = every if ran else {pid: one for pid, one in every.items() if pid != NOTES}
    mac.processes = lambda: every if mac.did("open") else before
    (it,) = on(mac).open(str(tmp_path), "", str(tmp_path))[2]
    assert it.window == 60 and it.opened is not ran


def test_without_macos_word_on_the_program_no_window_is_taken_for_its_own(mac, tmp_path):
    mac.comes = [Window(60, NOTES, "new", 0, True, (500.0, 300.0, 600.0, 400.0))]
    (it,) = on(mac).open(str(tmp_path), "", str(tmp_path))[2]
    assert it.window == 60 and not it.opened
