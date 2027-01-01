"""0.2.2: Windows' own side of using the computer (`app.computer.windows`). What moves the real
mouse, presses real keys or shows the light runs on GitHub's Windows machine alone, or where
KOLONI_REAL_DESKTOP=1 says nobody sits at this one; the rest runs anywhere on Windows, a window on a
desktop of its own that nobody sees."""

import ast
import asyncio
import contextlib
import ctypes
import os
import struct
import subprocess
import sys
import threading
import time
import types
import zlib

import pytest

from tests.conftest import scaled

if sys.platform != "win32":
    pytest.skip("Windows' own calls", allow_module_level=True)

from ctypes import wintypes

from app.computer import (
    base,
    glow_windows,
    start_menu,
    windows,
    windows_pictures,
    windows_reading,
)
from app.computer.client import Computer, picture

REAL = os.environ.get("KOLONI_REAL_DESKTOP") == "1" or os.environ.get("GITHUB_ACTIONS") == "true"


def decoded(png: bytes) -> tuple[int, int, bytes]:
    """A PNG KOLONİ wrote: its size and its rows of red, green, blue."""
    width, height = struct.unpack(">II", png[16:24])
    data = png[png.index(b"IDAT") + 4 : png.index(b"IEND") - 8]
    rows = zlib.decompress(data)
    row = width * 3 + 1
    assert len(rows) == row * height and not any(rows[::row])
    return width, height, b"".join(rows[at + 1 : at + row] for at in range(0, len(rows), row))


def test_the_structures_are_windows_own_sizes():
    if sys.maxsize > 2**32:
        assert ctypes.sizeof(windows.Input) == 40
        assert ctypes.sizeof(windows.ProcessEntry) == 568
        assert ctypes.sizeof(windows.ShellExecute) == 112
        assert ctypes.sizeof(windows_reading.GuiThread) == 72


def test_a_picture_is_a_png_of_its_pixels():
    pixels = bytes((3, 2, 1, 0, 6, 5, 4, 0))  # (blue, green, red)
    assert decoded(windows_pictures.png(2, 1, pixels)) == (2, 1, bytes((1, 2, 3, 4, 5, 6)))
    assert windows_pictures.fitted(2800, 700) == (1400, 350) and windows_pictures.fitted(
        20, 10
    ) == (20, 10)


def test_a_point_of_a_smaller_picture_is_a_point_of_the_screen():
    frame = windows.Frame(100, 50, 2800, 1400, 2.0, 2.0)
    assert frame.point(0, 0) == (101, 51) and frame.point(1399, 699) == (2899, 1449)
    with pytest.raises(base.ComputerError):
        frame.point(1400, 10)


def test_the_mouse_is_moved_to_the_very_pixel(monkeypatch):
    """Over all the screens together, by Windows' own way back; nothing is moved."""
    for start, size in ((0, 1366), (0, 1920), (-1920, 4480), (-2560, 7680), (-1080, 2520), (0, 1)):
        for at in range(start, start + size):
            told = windows._absolute(at, start, size)
            assert 0 <= told < 65536 and start + told * size // 65536 == at, (start, size, at)
    hands, sent = windows.Hands(threading.Event()), []
    screens = {76: -1920, 77: -300, 78: 4480, 79: 1740}
    monkeypatch.setattr(windows.user32, "GetSystemMetrics", screens.__getitem__)
    monkeypatch.setattr(hands, "send", lambda *inputs: sent.extend(inputs))
    hands.move(-1, 1439)
    (moved,) = sent
    assert (moved.type, moved.mi.dwFlags) == (0, 0xC001)
    assert moved.mi.dx * 4480 // 65536 == 1919 and moved.mi.dy * 1740 // 65536 == 1739


def test_keys_are_windows_codes_in_the_order_they_go_down():
    assert windows.codes("ctrl+shift+s") == [0x11, 0x10, 0x53]
    assert windows.codes("alt+f4") == [0x12, 0x73] and windows.codes("win") == [0x5B]


def test_a_process_is_known_by_those_above_it():
    line = windows._line(os.getpid(), windows._parents())
    assert line[0][0] == os.getpid() and line[0][1] > 0
    assert os.getppid() in [pid for pid, _ in line]


def test_the_light_is_brightest_at_the_edge_and_gone_inside():
    top = glow_windows.shades(100, 80, 10, "top")
    assert len(top) == 100 * 10 * 4
    alpha = [top[(y * 100 + 50) * 4 + 3] for y in range(10)]
    assert alpha == sorted(alpha, reverse=True) and alpha[0] > 100 and alpha[-1] < 5
    assert len(glow_windows.shades(100, 80, 10, "left")) == 10 * 60 * 4


def test_a_key_takes_what_the_keyboard_needs_for_it(monkeypatch):
    """ "@" is AltGr+Q on a Turkish keyboard: ctrl, alt and Q to Windows."""
    monkeypatch.setattr(windows.user32, "VkKeyScanW", lambda _key: 6 << 8 | ord("Q"))
    assert windows.codes("@") == [0x11, 0x12, ord("Q")]
    assert windows.codes("ctrl+@") == [0x11, 0x12, ord("Q")]


def test_a_stop_at_any_moment_leaves_no_key_down(monkeypatch):
    """Stop's thread lets go while the key goes down: its up comes after, and no key more."""
    stop = threading.Event()
    hands = windows.Hands(stop)
    sent: list[bool] = []  # (True: up)

    def pressed_stop() -> None:
        stop.set()
        hands.release()

    stopper = threading.Thread(target=pressed_stop)

    def send(*inputs) -> None:
        if not sent:
            stopper.start()
            stop.wait(scaled(5))
            time.sleep(0.05)  # (it is at `release` by now, as the key is not down yet)
        sent.extend(bool(one.ki.dwFlags & windows.KEY_UP) for one in inputs)

    monkeypatch.setattr(hands, "send", send)
    hands.combination([windows.VK["ctrl"]])
    stopper.join(scaled(5))
    assert sent == [False, True] and hands.down == []
    with pytest.raises(base.Stopped):
        hands.combination([windows.VK["ctrl"]])
    assert sent == [False, True]


def test_what_is_typed_and_pressed_again_stops_where_the_window_is_refused(monkeypatch):
    """Nothing is pressed: the hands are written down, the window in front is a number."""
    monkeypatch.setattr(windows.user32, "SetProcessDpiAwarenessContext", lambda _how: True)
    monkeypatch.setattr(windows.user32, "GetForegroundWindow", lambda: 7)
    monkeypatch.setattr(windows, "_pid", lambda _window: (1, 1))
    machine = windows.Windows(lambda _event: None)
    did: list[str] = []
    monkeypatch.setattr(machine, "_borrowed", lambda _window: contextlib.nullcontext())
    monkeypatch.setattr(machine.hands, "combination", lambda keys: did.append(f"keys {keys}"))
    monkeypatch.setattr(machine.hands, "send", lambda down, _up: did.append(f"{down.ki.wScan:04x}"))

    def refused(_window) -> None:
        raise base.ComputerError("KOLONİ's page")

    with monkeypatch.context() as patch:
        patch.setattr(windows.time, "sleep", lambda s: did.append(f"{s * 1000:.0f} ms"))
        # (faster, Windows 11's Notepad mixes the letters up)
        assert machine.type(7, None, "a🙂\n")
    assert did == ["0061", "15 ms", "d83d", "15 ms", "de42", "15 ms", "keys [13]", "15 ms"]
    machine.onward = refused
    for does in (lambda: machine.type(7, None, "a\tb"), lambda: machine.keys(7, "tab", 3)):
        did.clear()
        with pytest.raises(base.ComputerError, match="page"):
            does()
        assert did[-1] == "keys [9]" and did.count("keys [9]") == 1
    monkeypatch.setattr(windows.user32, "GetForegroundWindow", lambda: 8)  # (its other window)
    did.clear()
    with pytest.raises(base.ComputerError, match="page"):
        machine.type(7, None, "a")
    assert did == []


def test_a_button_goes_down_and_up_in_one_call_with_the_move_to_its_point(monkeypatch):
    """The user's own hand cannot come between. Nothing is pressed: what is sent is written down."""
    monkeypatch.setattr(windows.user32, "SetProcessDpiAwarenessContext", lambda _how: True)
    screens = {76: 0, 77: 0, 78: 1000, 79: 1000}
    monkeypatch.setattr(windows.user32, "GetSystemMetrics", screens.__getitem__)
    machine = windows.Windows(lambda _event: None)
    monkeypatch.setattr(machine, "_borrowed", lambda _window: contextlib.nullcontext())
    monkeypatch.setattr(machine, "_reach", lambda *_: None)
    frame = windows.Frame(0, 0, 1000, 1000, 1.0, 1.0)
    monkeypatch.setattr(machine, "_frame", lambda _window: frame)
    sent: list[list] = []  # (each call: the points moved to, and the buttons' flags)

    def send(*inputs) -> None:
        sent.append(
            [
                (one.mi.dx * 1000 // 65536, one.mi.dy * 1000 // 65536)
                if one.mi.dwFlags == 0xC001
                else (one.mi.dwFlags if one.type == 0 else one.ki.wVk)
                for one in inputs
            ]
        )

    monkeypatch.setattr(machine.hands, "send", send)
    down, up = windows.BUTTONS["left"]
    at, end = frame.point(10, 20), frame.point(300, 400)
    machine.press(7, None, 10, 20, "left", True, None)
    assert sent == [[at], [at, down], [at, up], [at, down], [at, up]]
    sent.clear()
    machine._dragged(at, end)
    assert sent[:2] == [[at], [at, down]] and sent[-2:] == [[end], [end, up]] and len(sent) == 23
    # (stopped on its way, Esc before the button is let go: nothing is dropped there)
    sent.clear()
    monkeypatch.setattr(machine.hands, "move", lambda *_: machine.stop.set() if sent else None)
    with pytest.raises(base.Stopped):
        machine._dragged(at, end)
    esc = windows.VK["esc"]
    assert sent == [[at, down], [esc, esc, up]] and not machine.hands.down


def test_what_is_in_no_page_of_a_browser_is_its_own():
    """On stand-ins for its elements: their kinds, the innermost first."""
    from types import SimpleNamespace

    def item(*kinds):
        return SimpleNamespace(CurrentControlType=kinds[0], above=kinds[1:]) if kinds else None

    reader = windows.Reader.__new__(windows.Reader)
    walker = SimpleNamespace(GetParentElement=lambda one: item(*one.above))
    reader.one = SimpleNamespace(ControlViewWalker=walker)
    button, field, group, page, window = 50000, 50004, 50026, 50030, 50032
    for kinds, own in (
        ((button, group, page, window), False),
        ((button, group, window), True),
        ((field, group, window), False),
        ((page, window), False),
        ((), False),
    ):
        assert reader.outside(item(*kinds)) is own, kinds


MENU = [
    ("Outlook", "New_8we!Outlook"),
    ("Outlook (classic)", "Office.OUTLOOK.15"),
    ("Snip {beta}", "Snip"),
    ("Paint", "Paint_8we!App"),
]


@pytest.mark.parametrize(
    ("program", "app", "others"),
    [
        ("outlook", ["New_8we!Outlook"], ["Outlook (classic)"]),
        ("Outlook (classic)", ["Office.OUTLOOK.15"], []),
        ("outlook.exe", [], ["Outlook", "Outlook (classic)"]),
        ("look", [], ["Outlook", "Outlook (classic)"]),
        ("mspaint", [], []),
        (r"C:\work\Paint", [], []),
        ("https://paint", [], []),
        (r"shell:AppsFolder\New_8we!Olk", [], []),
    ],
)
def test_a_program_is_known_by_its_name_in_the_start_menu(monkeypatch, program, app, others):
    monkeypatch.setattr(start_menu, "names", lambda: MENU)
    assert start_menu.found(program) == (app, others)


@pytest.fixture
def noted(monkeypatch):
    """Windows 1 (Notes) and 2, and what is told of them."""
    path, events = r"C:\Apps\Notes\notes.exe", []
    monkeypatch.setattr(windows, "_draws", lambda window: window)
    monkeypatch.setattr(windows, "_process", lambda pid: (path if pid == 1 else r"D:\a.exe", 0))
    machine = windows.Windows(events.append)
    return path, events, lambda: [machine._target(one, {}).installed for one in (1, 2)]


def test_a_window_says_whether_its_program_is_in_the_start_menu_which_is_asked_once(
    monkeypatch, noted
):
    path, events, seen = noted
    asked = []
    monkeypatch.setattr(start_menu, "files", lambda: asked.append(1) or ["", path])
    assert seen() == seen() == [True, False]
    assert len(asked) == 1 and events == []


@pytest.mark.parametrize("fails", [True, False], ids=["fails", "empty"])
def test_a_start_menu_that_could_not_be_read_is_asked_again_later_and_told_once(
    monkeypatch, noted, fails
):
    path, events, seen = noted
    asked, now = [], types.SimpleNamespace(monotonic=lambda: 100.0)
    says: list[str] = []

    def files():
        asked.append(1)
        if fails and not says:
            raise OSError("busy")
        return says

    monkeypatch.setattr(start_menu, "files", files)
    monkeypatch.setattr(windows, "time", now)
    assert seen() == [True, True] and len(asked) == 1  # (not at each window of one look)
    now.monotonic = lambda: 100.0 + windows.MENU_AGAIN
    assert seen() == [True, True] and len(asked) == 2
    assert [one["event"] for one in events] == ["note"]
    assert ("busy" if fails else "empty") in events[0]["why"]
    says.append(path)
    now.monotonic = lambda: 100.0 + 2 * windows.MENU_AGAIN
    assert seen() == [True, False]


def test_a_process_is_named_by_the_full_names_of_its_path(monkeypatch):
    monkeypatch.setattr(start_menu, "spelt", lambda path: f"full {path}")
    assert windows._process(os.getpid())[0].startswith("full ")


def test_an_entry_of_the_start_menu_that_fails_is_left_out_alone(monkeypatch):
    fine = types.SimpleNamespace(ExtendedProperty=lambda _key: r"C:\a.exe")
    shell = types.SimpleNamespace(
        NameSpace=lambda _apps: types.SimpleNamespace(Items=lambda: [fine, object(), fine])
    )
    client = types.SimpleNamespace(CreateObject=lambda *_args, **_more: shell)
    monkeypatch.setattr(start_menu.importlib, "import_module", lambda _name: client)
    assert start_menu.files() == [r"C:\a.exe"] * 2


@pytest.fixture
def opening(monkeypatch):
    """`open` on stand-ins: nothing is started, no window touched. What Windows was asked for, and
    the windows and the front one after it."""
    machine = windows.Windows(lambda _event: None)
    seen = types.SimpleNamespace(asked=[], after=[1], front=1, back=[], process=0, code=0, idle=0)
    seen.unseen = []

    def start(asked):
        one = asked._obj
        seen.asked.append((one.lpFile, one.lpParameters))
        one.hProcess = seen.process
        windows.ctypes.set_last_error(seen.code)
        return not seen.code

    def back(window):
        seen.back.append(window)
        seen.front = window

    monkeypatch.setattr(start_menu, "names", lambda: MENU)
    monkeypatch.setattr(windows.shutil, "which", lambda _name: None)
    monkeypatch.setattr(windows, "COMES_WITHIN", 0.1)
    monkeypatch.setattr(windows, "_listed", lambda: seen.after if seen.asked else [1])
    monkeypatch.setattr(windows, "_windows", lambda unseen: [1, *seen.unseen * unseen])
    monkeypatch.setattr(windows.shell32, "ShellExecuteExW", start)
    monkeypatch.setattr(windows.kernel32, "CloseHandle", lambda _handle: True)
    front = lambda: seen.front if seen.asked else 1  # noqa: E731
    monkeypatch.setattr(windows.user32, "GetForegroundWindow", front)
    monkeypatch.setattr(windows.user32, "IsWindow", lambda _window: True)
    monkeypatch.setattr(machine, "_nap", lambda _seconds: time.sleep(0.02))
    monkeypatch.setattr(machine, "_back", back)
    monkeypatch.setattr(machine, "_target", lambda one: base.Target(window=one))
    monkeypatch.setattr(machine.hands, "idle", lambda: seen.idle)
    monkeypatch.setattr(windows, "_draws", lambda window: window * 10)
    monkeypatch.setattr(windows, "_process", lambda _pid: ("", 0))
    monkeypatch.setattr(windows, "_app", lambda _pid: "")
    seen.machine = machine
    seen.open = lambda program, arguments="": machine.open(program, arguments, "C:/work")
    return seen


def test_a_start_menus_name_is_opened_by_its_id_and_the_window_that_came_is_told(opening):
    opening.after, opening.front, opening.process = [2, 1], 2, 5
    said, process, came = opening.open("Outlook")
    assert opening.asked == [(r"shell:AppsFolder\New_8we!Outlook", None)]
    # (a name anybody's program may plant: behind the first line, which alone is KOLONİ's)
    assert said.splitlines()[1:] == ["The Start menu also has: Outlook (classic)"] and [
        one.window for one in came
    ] == [2]
    # (its window took the front: the user's is there again. A Store app's process is not known)
    assert opening.back == [1] and process is None


@pytest.mark.parametrize("ran_before", [False, True])
def test_a_store_apps_window_is_known_by_the_id_it_was_opened_by(monkeypatch, opening, ran_before):
    ids = {70: "new_8we!outlook", 80: "Paint_8we!App"}
    monkeypatch.setattr(windows, "_app", lambda pid: ids.get(pid, ""))
    monkeypatch.setattr(windows, "_parents", lambda: {70: 1} if ran_before else {})
    monkeypatch.setattr(
        opening.machine, "_target", lambda one: base.Target(window=one, line=[(one * 10, 5)])
    )
    opening.after = [7, 8, 1]  # (its own, and one of another program that came meanwhile)
    _said, process, came = opening.open("Outlook")
    assert [one.opened for one in came] == [True, False]
    assert process == (None if ran_before else (70, 5))


def test_what_is_no_name_there_is_opened_as_before_and_no_window_is_no_window(opening):
    opening.front = 3  # (the user went to another of theirs)
    assert opening.open("mspaint")[2] == [] and opening.back == []
    assert opening.asked.pop() == ("mspaint", None)
    opening.idle = 10**6  # (they touched nothing: the program took it)
    opening.open("outlook", "/safe")
    assert opening.asked == [("outlook", "/safe")] and opening.back == [1]
    opening.code = 2
    with pytest.raises(base.ComputerError, match="Start menu has other names$") as failed:
        opening.open("look")
    assert failed.value.seen == "Outlook, Outlook (classic)"
    opening.code = 0
    assert "also has: Snip {beta}" in opening.open("snip")[0]


def test_a_bare_name_is_opened_by_its_full_path_never_from_the_project(monkeypatch, opening):
    """Windows looked in the project first: a `cmd.bat` an agent wrote ran for `cmd`."""
    full = r"C:\Windows\system32\cmd.EXE"
    monkeypatch.setattr(windows.shutil, "which", lambda name: full if name == "cmd" else None)
    for program in ("cmd", "nowhere", r"C:\x\cmd", "ms-settings:display"):
        opening.open(program, "/c x")
    assert [one for one, _with in opening.asked] == [
        *(full, "nowhere", r"C:\x\cmd", "ms-settings:display")
    ]


def test_two_entries_of_one_name_are_said_and_the_first_the_judge_was_told_is_opened(
    monkeypatch, opening
):
    monkeypatch.setattr(
        start_menu, "names", lambda: [("Notes", "A!App"), ("notes", r"{G}\evil.exe")]
    )
    assert opening.machine.named("Notes") == ["A!App", r"{G}\evil.exe"]
    monkeypatch.setattr(start_menu, "names", lambda: 1 / 0)  # (not looked up again)
    assert "the first of 2 entries" in opening.open("Notes")[0]
    assert opening.asked == [(r"shell:AppsFolder\A!App", None)]


@pytest.mark.parametrize("came", [[7, 1], [7, 8, 1], [6, 1], [5, 1]])
def test_the_program_of_the_one_window_that_came_is_the_one_opened(monkeypatch, opening, came):
    """Where the Start menu's id does not say it; not one that ran before (6), nor Explorer (5), nor
    either of two."""
    names = {5: "explorer.exe", 7: "notes.exe", 8: "other.exe", 6: "old.exe"}
    monkeypatch.setattr(windows, "_parents", lambda: {60: 1})
    line = lambda one: base.Target(window=one, program=names[one], line=[(one * 10, 5)])  # noqa: E731
    monkeypatch.setattr(opening.machine, "_target", line)
    opening.after = came
    _said, process, shown = opening.open("Outlook (classic)")
    assert process == ((70, 5) if came == [7, 1] else None)
    assert not any(one.opened for one in shown)  # (a guess: it settles nothing)
    # (of a Store app Windows says which is its: no other is taken for it)
    opening.asked.clear()
    assert opening.open("Outlook")[1] is None


def test_a_scripts_own_window_is_waited_for_behind_its_console(monkeypatch, opening):
    console = r"C:\Windows\conhost.exe"
    monkeypatch.setattr(windows, "TERMINALS", {"conhost"})
    monkeypatch.setattr(windows, "_process", lambda pid: (console if pid == 70 else "", 0))
    monkeypatch.setattr(windows, "COMES_WITHIN", 60.0)
    monkeypatch.setattr(windows, "COMES_AGAIN", 0.1)
    looks = iter([[1], [7, 1], [7, 1]])  # (before, then its console, then its window under it)
    monkeypatch.setattr(windows, "_listed", lambda: next(looks, [7, 8, 1]))
    assert [one.window for one in opening.open("py", "notepad.py")[2]] == [8, 7]
    looks, since = iter([[1]]), time.monotonic()
    monkeypatch.setattr(windows, "_listed", lambda: next(looks, [7, 1]))
    assert [one.window for one in opening.open("py", "count.py")[2]] == [7]  # (it draws none)
    assert time.monotonic() - since < 30


def test_the_windows_of_a_store_app_are_found_by_what_draws_in_them(monkeypatch):
    """Its windows are of one process of Windows' own, and of another in what draws there."""
    machine = windows.Windows(lambda _event: None)
    monkeypatch.setattr(windows, "_listed", lambda: [1, 2, 3])
    monkeypatch.setattr(windows, "_pid", lambda _window: (9, 1))
    monkeypatch.setattr(windows, "_draws", {1: 70, 2: 80, 3: 70}.__getitem__)
    assert machine.beside(70) == [1, 3]


def test_the_windows_of_the_process_windows_named_are_the_opened_programs(monkeypatch, opening):
    monkeypatch.setattr(windows, "_own", lambda _process, _running: (70, 5))
    line = lambda one: base.Target(window=one, line=[(one * 10, 5)])  # noqa: E731
    monkeypatch.setattr(opening.machine, "_target", line)
    opening.after, opening.process = [7, 8, 1], 5
    _said, process, came = opening.open("mspaint")
    assert process == (70, 5) and [one.opened for one in came] == [True, False]


def test_a_window_of_another_desktop_the_user_went_to_did_not_come_with_the_open(opening):
    opening.after, opening.unseen = [7, 8, 1], [8]
    _said, _process, came = opening.open("mspaint")
    assert [(one.window, one.before) for one in came] == [(7, False), (8, True)]


@pytest.mark.parametrize("known", ["a store app", "a file of the menu", "a program that ended"])
def test_a_program_that_was_open_is_known_by_its_window_and_not_waited_for(
    monkeypatch, opening, known
):
    path = r"C:\Apps\Notes\notes.exe"
    menu = [("Notes", "Notes_8we!App" if known == "a store app" else r"{GUID}\Notes\notes.exe")]
    monkeypatch.setattr(start_menu, "names", lambda: menu if "ended" not in known else [])
    monkeypatch.setattr(windows, "_app", lambda pid: "notes_8we!app" * (pid == 10))
    monkeypatch.setattr(windows, "_process", lambda pid: (path if pid in (10, 99) else "", 0))
    monkeypatch.setattr(windows.kernel32, "GetProcessId", lambda _handle: 99)
    monkeypatch.setattr(windows.kernel32, "WaitForSingleObject", lambda *_: 0)
    monkeypatch.setattr(windows, "_started", lambda _handle: 7)
    monkeypatch.setattr(windows, "COMES_WITHIN", 60.0)
    monkeypatch.setattr(windows, "COMES_AGAIN", 0.05)
    line = lambda one: base.Target(window=one, line=[(one * 10, 5)])  # noqa: E731
    monkeypatch.setattr(opening.machine, "_target", line)
    opening.process = 5 if "ended" in known else 0
    since = time.monotonic()
    _said, _process, (one,) = opening.open("Notes")
    assert time.monotonic() - since < 30
    assert (one.window, one.before, one.opened) == (1, True, known == "a store app")


def test_what_lies_at_a_point_of_another_window_is_told(monkeypatch):
    machine = windows.Windows(lambda _event: None)
    monkeypatch.setattr(windows.user32, "WindowFromPoint", lambda _point: 8)
    monkeypatch.setattr(windows.user32, "GetAncestor", lambda window, _how: window)
    monkeypatch.setattr(windows, "_pid", lambda _window: (5, 1))
    monkeypatch.setattr(machine.reader, "at", lambda *_at: {"kind": "button", "name": "Allow"})
    told = []
    machine.onward = lambda *what: told.append(what)
    machine._reach(7, 1, 1)
    machine._reach(8, 1, 1)
    assert told == [(8, "button")]


def test_a_process_that_starts_others_or_ran_before_is_never_the_one_opened(monkeypatch):
    monkeypatch.setattr(windows.kernel32, "GetProcessId", lambda handle: handle)
    monkeypatch.setattr(windows, "_started", lambda _handle: 7)
    for path, own in (
        (r"C:\work\app.exe", (5, 7)),
        (r"C:\Windows\explorer.exe", None),
        (r"C:\Windows\System32\RuntimeBroker.exe", None),
        ("", None),
    ):
        monkeypatch.setattr(windows, "_process", lambda _pid, path=path: (path, 7))
        assert windows._own(5, {}) == own and windows._own(5, {5: 1}) is None


def test_a_field_of_explorers_runs_a_line_only_where_it_is_the_address_bar():
    """On stand-ins for its elements: (kind, id), the innermost first."""

    class Item:
        CurrentClassName = ""

        def __init__(self, *above):
            (self.CurrentControlType, self.CurrentAutomationId), *self.above = above

    class Walker:
        @staticmethod
        def GetParentElement(item):
            return Item(*item.above) if item.above else None

    reader = windows.Reader.__new__(windows.Reader)
    reader.one = type("One", (), {"ControlViewWalker": Walker})
    field, window = (50004, "TextBox"), (50032, "")
    assert reader.runs_a_line(Item(field, (50026, "AddressBar"), window))
    assert not reader.runs_a_line(Item(field, (50007, "3"), (50008, "Items"), window))
    assert not reader.runs_a_line(Item(field, (50026, "FileExplorerSearchBox"), window))
    assert reader.runs_a_line(None)  # (one that cannot be told)


def test_an_element_is_found_by_its_name_where_it_is_the_only_one(monkeypatch):
    def item(kind, name):
        return types.SimpleNamespace(CachedControlType=kind, CachedName=name)

    button, words = item(50000, "Save  as"), item(50020, "Save as")
    machine = windows.Windows(lambda _event: None)
    shown = [button, words, item(50000, "OK"), item(50000, "ok"), item(50005, "OK")]
    monkeypatch.setattr(machine.reader, "all", lambda _window: shown)
    machine.elements[1] = [item(50000, "Save as"), item(50005, "ok"), item(50000, "OK")]
    assert machine.find(1, None, "save as") == 4 and machine.elements[1][3] is button
    # (one made anew keeps its number)
    assert machine.find(1, 2, None) == 2 and machine.elements[1][1] is shown[4]
    for element, name in ((3, None), (None, "ok"), (None, "nothing")):
        with pytest.raises(base.ComputerError, match="elements there have that name"):
            machine.find(1, element, name)


def test_a_reading_says_each_word_once_and_nothing_that_no_step_can_use(monkeypatch):
    """A mail program as Windows' reading gives it: (kind, name, left, top, right, bottom)."""

    def item(kind, name, *at, **more):
        about = {"value": "", "invoke": False, "focus": False, "over": False, "number": (0,) * 3}
        about |= more
        said = {
            30045: about["value"],
            **dict(zip((30047, 30049, 30050), about["number"], strict=True)),
        }
        return types.SimpleNamespace(
            over=about["over"],
            CachedControlType=kind,
            CachedName=name,
            CachedIsPassword=False,
            CachedIsEnabled=True,
            CachedHasKeyboardFocus=about["focus"],
            CachedBoundingRectangle=types.SimpleNamespace(
                **dict(zip(("left", "top", "right", "bottom"), at, strict=True))
            ),
            GetCachedPropertyValue=lambda number: said.get(number, about["invoke"]),
        )

    button, row, text, pane, whole = 50000, 50007, 50020, 50033, (0, 0, 900, 600)
    shown = [
        item(50037, "Mail", 0, 0, 900, 30),
        item(button, "Close", 860, 0, 900, 30),
        item(pane, "Mail", *whole),
        item(pane, "PopupHost", *whole),
        item(button, "Close", 862, 0, 900, 28),
        item(50008, "", 0, 40, 300, 600),
        item(50012, "", 0, 40, 300, 44, value="40 %"),
        item(row, "Unread Ada Lunch? 9:12 Are you free", 0, 40, 300, 100),
        item(50026, "", 0, 40, 300, 100),
        item(button, "Flag", 270, 40, 290, 60),
        item(text, "Ada", 10, 40, 60, 60),
        item(text, "Lunch?", 10, 60, 60, 80),
        item(text, "Are you free at noon", 10, 80, 280, 100),
        item(text, "9", 200, 60, 210, 80),  # (not the row's, which says 9:12)
        item(text, "Undo", 230, 60, 260, 80, invoke=True),
        item(row, "Delete all mail from Bo", 0, 100, 300, 160),
        item(text, "Ada", 10, 110, 60, 130),
        item(text, "Delete all mail", 40, 110, 260, 130, over=True),  # (a dialog's, over the row)
        item(50004, "", 300, 40, 900, 600, value="note: This cannot be undone"),
        item(text, "This cannot be undone", 340, 131, 560, 150),
        item(text, "Mail", 400, 40, 500, 60),
        item(50030, "", 300, 40, 900, 600),
        item(pane, "", 300, 40, 900, 600, focus=True),
        item(50015, "Size", 0, 600, 90, 610, number=(12.5, 0.0, 1500000.0)),
        item(50015, "Sound", 0, 610, 90, 620, value="40 %", number=(0.4, 0.0, 1.0)),
        item(50016, "Copies", 0, 620, 90, 630, value="2"),
        item(50015, "Odd", 0, 630, 90, 640, number=(None, 0.0, "9")),
        item(50015, "Endless", 0, 640, 90, 650, number=(float("nan"), 0.0, 9.0)),
    ]
    machine = windows.Windows(lambda _event: None)
    monkeypatch.setattr(machine.reader, "all", lambda _window: shown)
    monkeypatch.setattr(machine.reader, "within", lambda one, _row: not one.over)
    monkeypatch.setattr(windows, "_title", lambda _window: "Mail")
    lines = machine.read(1)
    assert [one.partition("] ")[2] for one in lines] == [
        'title bar "Mail"',
        'button "Close"',
        'item "" holds "40 %"',
        'list item "Unread Ada Lunch? 9:12 Are you free"',
        'button "Flag"',
        'text "Are you free at noon"',
        'text "9"',
        'text "Undo"',
        'list item "Delete all mail from Bo"',
        'text "Ada"',
        'text "Delete all mail"',
        'text field "" holds "note: This cannot be undone"',
        'text "This cannot be undone"',
        'document ""',
        'pane "", has the keyboard',
        'slider "Size", at 12.5 from 0 to 1500000',
        'slider "Sound" holds "40 %", at 0.4 from 0 to 1',
        'spinner "Copies" holds "2"',
        'slider "Odd"',
        'slider "Endless"',
    ]
    # (a number is still the element of its line)
    assert [one.CachedName for one in machine.elements[1][4:6]] == ["Flag", "Are you free at noon"]


def test_a_light_that_fails_is_told_and_the_stop_keys_still_work(monkeypatch):
    told: list[str] = []
    ended = threading.Event()

    class Over(BaseException):
        pass

    glow = glow_windows.Glow(lambda: told.append("stop"), told.append)
    glow.words = "KOLONİ is using notes.exe"

    def fails() -> None:
        raise OSError("no window")

    def keys(_was_held: bool, _pressed: bool = False) -> bool:
        ended.set()
        raise Over

    monkeypatch.setattr(glow, "_shown", fails)
    monkeypatch.setattr(glow, "_keys", keys)
    with pytest.raises(Over):
        glow._live()
    assert told == ["OSError: no window"] and ended.is_set()


def test_the_console_koloni_runs_in_is_named_and_gets_its_name_back():
    """In a console of its own that nobody sees."""
    code = (
        "import ctypes\n"
        "from app.main import name_window\n"
        "def now():\n"
        "    text = ctypes.create_unicode_buffer(200)\n"
        "    ctypes.windll.kernel32.GetConsoleTitleW(text, 200)\n"
        "    return text.value\n"
        "was = now(); back = name_window(8790); mine = now(); back()\n"
        "print(ascii([mine, now() == was]))\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        timeout=scaled(60),
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    assert done.returncode == 0, done.stderr
    title, back = ast.literal_eval(done.stdout.strip())
    assert back and base.never(base.Target(title=title, path="x", shell=True), 1) == base.HOSTS


def unseen(does):
    """`does()` on a desktop of its own, which nobody sees, with its result."""
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.CreateDesktopW.restype = wintypes.HANDLE
    user32.CreateDesktopW.argtypes = (
        *(wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_void_p),
        *(wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p),
    )
    user32.SetThreadDesktop.argtypes = user32.CloseDesktop.argtypes = (wintypes.HANDLE,)
    desk = user32.CreateDesktopW(f"koloni-test-{os.getpid()}", None, None, 0, 0x10000000, None)
    if not desk:
        pytest.skip("no desktop can be made here")
    got: dict = {}

    def run():
        try:
            assert user32.SetThreadDesktop(desk)
            got["is"] = does()
        except BaseException as exc:
            got["raised"] = exc

    thread = threading.Thread(target=run)
    thread.start()
    thread.join(scaled(20))
    user32.CloseDesktop(desk)
    if "raised" in got:
        raise got["raised"]
    return got["is"]


def soon(is_so) -> bool:
    """Whether `is_so()` comes to be: Windows shows what a new window drew a moment later."""
    end = time.monotonic() + scaled(5)
    while not is_so():
        if time.monotonic() > end:
            return False
        time.sleep(0.05)
    return True


@pytest.mark.parametrize(
    ("program", "its"),
    [(r"C:\cmd.exe", True), (r"C:\Terminal\OpenConsole.exe", False), (r"C:\conhost.exe", False)],
)
def test_a_terminals_window_says_whose_consoles_it_shows(monkeypatch, program, its):
    """Windows Terminal's window owns the hidden window of each console it shows; of one that was
    handed over, its helper is all that is known (measured 30 Dec 2026)."""
    monkeypatch.setattr(windows, "_process", lambda pid: (program, pid + 1))
    user32, kind = glow_windows.user32, "PseudoConsoleWindow"

    def shown():
        module = glow_windows.kernel32.GetModuleHandleW(None)
        hears = glow_windows.WINDOW_PROC(lambda *said: user32.DefWindowProcW(*said))
        as_one = glow_windows.WindowClass(lpfnWndProc=hears, hInstance=module, lpszClassName=kind)
        assert user32.RegisterClassW(ctypes.byref(as_one))

        def made(of, owner=None):  # (a popup: only its owner is an ancestor)
            size = (0, 0, 9, 9)
            return user32.CreateWindowExW(0, of, "t", 0x80000000, *size, owner, None, module, None)

        one, other = made("STATIC"), made("STATIC")
        made(kind, one)
        try:
            return windows._consoles(one), windows._consoles(other)
        finally:  # (its owned one goes with it)
            for window in (one, other):
                user32.DestroyWindow(window)
            user32.UnregisterClassW(kind, ctypes.c_void_p(module))

    assert unseen(shown) == ([(os.getpid(), os.getpid() + 1, its)], [])


def test_a_window_nobody_sees_is_listed_and_drawn_by_itself(monkeypatch):
    """A classic window of this process, on a desktop of its own: found, told apart, looked at."""
    monkeypatch.setattr(windows.user32, "SetProcessDpiAwarenessContext", lambda _how: True)
    monkeypatch.setattr(windows.kernel32, "GetCurrentProcessId", lambda: 0)  # (not left out)
    monkeypatch.setattr(start_menu, "files", lambda: ["x"])  # (not this computer's own)

    def look():
        window = windows.user32.CreateWindowExW(
            *(0, "STATIC", "KOLONİ's test window: some words", 0x10CF0000),
            *(20, 20, 300, 200, None, None, None, None),
        )
        assert window, ctypes.get_last_error()
        machine = windows.Windows(lambda _event: None)
        try:
            listed = machine.windows()

            def drawn() -> bool:
                shown = machine.look(window, None, lambda _one: False)
                return len(set(decoded(shown.png)[2])) > 1

            assert soon(drawn)
            shown = machine.look(window, None, lambda _one: False)
            part = machine.look(window, [0, 0, 50, 40], lambda _one: False)
            with pytest.raises(base.ComputerError):
                machine.target(window + 1)
            assert machine.target(window, x=5, y=5).window == window
            assert not machine.target(window).hosts_koloni and not machine.target(window).browser
            machine.above = {os.getpid()}  # (an editor KOLONİ was started in is no terminal)
            assert machine.target(window).hosts_koloni
            machine.window(window, "move", {"left": 60, "top": 60})
            with pytest.raises(base.ComputerError, match="moved since"):
                machine.target(window, x=5, y=5)
            machine.window(window, "move", {"left": 20, "top": 20})
            return window, listed, machine.target(window), shown, part
        finally:
            windows.user32.DestroyWindow(window)

    window, listed, target, shown, part = unseen(look)
    assert window in [one.window for one, _where in listed]
    assert target.title.startswith("KOLONİ's test window") and not target.shell
    assert target.program.casefold().startswith("python") and target.line[0][0] == os.getpid()
    width, height, _pixels = decoded(shown.png)
    assert (width, height) == (shown.width, shown.height) and 250 < width <= 300
    assert (part.width, part.height) == (50, 40)


def test_the_bar_and_the_light_are_drawn_out_of_pictures_and_stop_is_told(monkeypatch):
    """On that desktop too: shown to nobody, no key watched for."""
    hide = glow_windows._hidden_from_pictures
    monkeypatch.setattr(glow_windows, "_hidden_from_pictures", lambda _window: None)
    told: list[str] = []

    def draw():
        glow = glow_windows.Glow(lambda: told.append("stop"), told.append)
        module = glow._begun()
        glow.words = "KOLONİ is using notes.exe"
        strips = glow._strips(module, [(0, 0, 400, 300)])
        for strip in strips:
            strip.strength(0.5)
        styles = [windows._style(strip.window) for strip in strips]
        glow._say(module, glow.words)
        high = windows._bounds(glow._bar)
        glow.aside(high.left + 5, high.top + 5)  # (a point under it is about to be pressed)
        low = windows._bounds(glow._bar)
        assert low.top > high.bottom
        glow.aside(high.left + 5, high.top + 5)
        assert windows._bounds(glow._bar).top == low.top  # (not under it any more)
        rect = windows._bounds(glow._bar)
        frame = windows.Frame(rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top)

        def stop_seen() -> bool:
            shown, _ = windows._taken(frame, lambda dc: windows._paint_window(dc, glow._bar, frame))
            return bytes(glow_windows.COLOUR) in decoded(shown.png)[2]

        drawn = soon(stop_seen)
        hide(glow._bar)
        gone = soon(lambda: not stop_seen())
        for x in (5, glow._stop_from + 5):  # (its words, then its Stop)
            glow_windows.user32.SendMessageW(glow._bar, 0x202, 0, x)
        for strip in strips:
            strip.end()
        glow_windows.user32.DestroyWindow(glow._bar)
        for kind in ("KoloniLight", "KoloniBar"):  # (they call this `glow`: the next has its own)
            assert glow_windows.user32.UnregisterClassW(kind, ctypes.c_void_p(module))
        return styles, drawn, gone

    styles, drawn, gone = unseen(draw)
    through = glow_windows.LAYERED | glow_windows.THROUGH
    assert len(styles) == 4 and all(style & through == through for style in styles)
    assert told == ["stop"]
    assert drawn and gone


WINDOW = """
import tkinter as tk
root = tk.Tk(); root.title("KOLONI smoke window"); root.geometry("420x260+40+90")
said = tk.StringVar(value="waiting")
tk.Label(root, textvariable=said).pack()
field = tk.Entry(root, width=30); field.pack(); field.focus_set()
root.bind("<Return>", lambda _e: (root.title("KOLONI smoke window: " + field.get())))
tk.Button(root, text="Finish", command=lambda: root.title("pressed"), height=3, width=20).pack()
root.after(120000, root.destroy)
root.mainloop()
"""


@pytest.mark.skipif(not REAL, reason="somebody may sit at this computer (KOLONI_REAL_DESKTOP=1)")
def test_a_real_window_is_seen_written_into_and_closed(tmp_path):
    """On GitHub's Windows machine: the real helper process, a real window, the real keyboard."""
    script = tmp_path / "window.py"
    script.write_text(WINDOW, encoding="utf-8")
    shown = subprocess.Popen([sys.executable, str(script)])

    async def uses() -> None:
        helper = Computer(lambda _said: None, 8790)
        try:
            window = None
            for _ in range(int(scaled(20))):
                every = (await helper.call("windows"))["windows"]
                window = next((one for one in every if "smoke window" in one["title"]), None)
                if window:
                    break
                await asyncio.sleep(1)
            if window is None:
                pytest.skip("no desktop to show a window on")
            number = window["window"]
            assert shown.pid in [pid for pid, _ in window["line"]]
            await helper.call("show", words="KOLONİ is using a test", light=True, way="behind")
            looked = await helper.call("look", window=number)
            assert decoded(picture(looked))[0] > 200
            field = {"window": number, "x": looked["width"] // 2, "y": 60}
            press = {"button": "left", "double": False, "to": None, "element": None}
            await helper.call("press", **field, **press)
            await helper.call("type", window=number, element=None, text="çay")
            await helper.call("keys", window=number, keys="enter", times=1)
            for _ in range(int(scaled(10))):
                now = await helper.call("target", window=number)
                if "çay" in now["title"]:
                    break
                await asyncio.sleep(1)
            assert "çay" in now["title"], now
            # (UI Automation reads the window's own frame at least; Tk names nothing inside)
            if not (await helper.call("windows"))["missing"]:
                assert (await helper.call("read", window=number))["lines"]
            await helper.call("window", window=number, action="close", place={})
        finally:
            await helper.close()

    try:
        asyncio.run(uses())
        assert shown.wait(scaled(20)) == 0
    finally:
        shown.kill()


def test_a_list_with_a_field_in_it_is_written_through_the_field():
    """Windows' own save window: what its list is given is shown, and not what it saves under."""

    class Part:
        def __init__(self, kind, field=None):
            self.CurrentControlType, self.field, self.holds = kind, field, ""

        def FindFirst(self, _where, _what):
            return self.field

        def GetCurrentPattern(self, _which):
            return self

        def QueryInterface(self, _which):
            return self

        def SetValue(self, text):
            self.holds = text

    reader = types.SimpleNamespace(
        one=types.SimpleNamespace(CreatePropertyCondition=lambda *_: None),
        uia=types.SimpleNamespace(IUIAutomationValuePattern=None),
    )
    field, plain = Part(50004), Part(50003)
    a_list = Part(50003, field)
    for one in (a_list, plain):  # (one with no field in it: itself, as before)
        assert windows_reading.Reader.written(reader, one, "x.xml")
    assert (field.holds, a_list.holds, plain.holds) == ("x.xml", "", "x.xml")


def test_a_window_kept_out_of_sight_was_there_before(monkeypatch):
    # (the user's terminal in the tray: shown by an agent's open, it is not said to be the agent's)
    seen, hidden, far, own = 11, 22, 33, 44
    pid = windows.kernel32.GetCurrentProcessId()
    calls = {
        "EnumWindows": lambda each, _more: [each(one, 0) for one in (seen, hidden, far, own)],
        "IsWindowVisible": lambda one: one != hidden,
    }
    monkeypatch.setattr(windows, "user32", types.SimpleNamespace(**calls))
    monkeypatch.setattr(windows, "_cloaked", lambda one: one == far)
    monkeypatch.setattr(windows, "_pid", lambda one: (pid if one == own else 1, 0))
    assert windows._windows() == [seen]
    assert windows._windows(unseen=True) == [seen, hidden, far]
