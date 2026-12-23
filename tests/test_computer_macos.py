"""0.2.2: a Mac's side of using the computer (`app.computer.macos`). What it decides is tested on
every system, on a stand-in for the calls to macOS (`FakeMac`); the calls themselves only on
GitHub's Mac, or where KOLONI_REAL_DESKTOP=1 says nobody sits at this one."""

import asyncio
import contextlib
import os
import pathlib
import subprocess
import sys
import threading
import time
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app import main
from app.agent import computer_mixin
from app.api import builtin_tools
from app.computer import base, glow_macos, macos, macos_calls, macos_elements
from app.computer.client import Computer
from app.computer.macos_calls import Process, Window
from app.computer.worker import Worker
from app.workspace import opening
from tests.conftest import scaled
from tests.keyed import OWN
from tests.test_chat_flow import until

REAL = sys.platform == "darwin" and (
    os.environ.get("CI") == "true" or os.environ.get("KOLONI_REAL_DESKTOP") == "1"
)

NOTES, TERMINAL, BROWSER, PROMPT, SPOTLIGHT, KEYS = 101, 102, 103, 104, 105, 106
APPS = {
    NOTES: "/System/Applications/Notes.app",
    TERMINAL: "/System/Applications/Utilities/Terminal.app",
    BROWSER: "/Applications/Google Chrome.app",
    SPOTLIGHT: "/System/Library/CoreServices/Spotlight.app",
    KEYS: "/System/Applications/Passwords.app",
}
AGENT = "/System/Library/Frameworks/Security.framework/SecurityAgent.bundle/MacOS/SecurityAgent"


class Item:
    """An element of a program, as macOS has it."""

    def __init__(self, role, place=(20, 40, 50, 20), actions=(), settable=(), **said):
        self.said = {"AXRole": role, "AXEnabled": True, **said}
        self.place, self.actions, self.settable = place, list(actions), set(settable)
        self.done: list[str] = []
        self.pid = 0

    def holds(self, *parts):
        self.said["AXChildren"] = list(parts)
        for one in parts:
            one.said.setdefault("AXParent", self)
        return self


class FakeMac:
    """`macos_calls.Mac`, on windows that are only written down."""

    def __init__(self, access=(True, True)):
        self.given, self.all = access, Item("AXSystemWide")
        self.main_stays = False  # (a program that lets nobody choose its main window)
        self.listed = [
            Window(1, NOTES, "todo", 0, True, (10.0, 30.0, 800.0, 600.0)),
            Window(2, TERMINAL, "zsh", 0, True, (100.0, 100.0, 400.0, 300.0)),
            Window(3, BROWSER, "KOLONİ", 0, True, (0.0, 30.0, 1000.0, 700.0)),
        ]
        self.apps = {pid: Item("AXApplication") for pid in (*APPS, PROMPT)}
        for one in self.listed:
            shown = Item("AXWindow", one.place, AXTitle=one.title)
            shown.pid = one.pid
            self.apps[one.pid].said["AXWindows"] = [shown]
        self.in_front, self.log, self.under, self.asked = NOTES, [], None, []
        self.since, self.click, self.opened = 100.0, 100.0, (0, "")
        self.comes: list[Window] = []  # (the windows of what is opened)
        self.named: list[tuple[str, str]] = []
        self.at_mouse = (5.0, 5.0)
        self.dark = False

    def ax(self, pid):
        return self.apps[pid].said["AXWindows"][0]

    def access(self):
        return self.given

    def processes(self):
        ran = {pid: Process(1, 50, f"{path}/Contents/MacOS/x") for pid, path in APPS.items()}
        ran[PROMPT] = Process(1, 60, AGENT)
        ran[os.getpid()] = Process(TERMINAL, 90, "/usr/bin/python3")
        return ran

    def layout(self):
        return {"s": (1, False), "?": (44, True), "+": (24, True)}

    def windows(self, shown=True):
        titled = self.given[1]
        every = [one for one in self.listed if one.shown or not shown]
        return [one if titled else Window(**{**vars(one), "title": ""}) for one in every]

    def window(self, window):
        return next((one for one in self.windows(shown=False) if one.id == window), None)

    def app_path(self, pid):
        return APPS.get(pid, "")

    def front(self):
        return self.in_front

    def screens(self):
        return [(0.0, 0.0, 1000.0, 800.0), (1000.0, 0.0, 500.0, 400.0)]

    def browsers(self):
        return {APPS[BROWSER]}

    def quit(self, pid):
        self.log.append(("quit", pid))
        return True

    def app_named(self, name):
        return next((path for path in APPS.values() if path.endswith(f"/{name}.app")), "")

    def programs(self):
        return self.named

    def open(self, path, arguments):
        self.log.append(("open", path, arguments))
        self.listed = [*self.comes, *self.listed]
        return self.opened

    def app(self, pid):
        return self.apps[pid]

    def get(self, item, name):
        assert self.given[0], "macOS says nothing without Accessibility"
        self.asked.append((item, name))
        return item.said.get(name)

    def put(self, item, name, value):
        if name == "AXFrontmost":
            self.in_front = next(pid for pid, app in self.apps.items() if app is item)
            return True
        if name in item.settable or name in ("AXMain", "AXMinimized", "AXFocused"):
            item.said[name] = value
            if name == "AXMain" and not self.main_stays:
                self.apps[item.pid].said["AXMainWindow"] = item
            return True
        return False

    def can_put(self, item, name):
        return name in item.settable

    def actions(self, item):
        return item.actions

    def do(self, item, action):
        item.done.append(action)
        return 0

    def place(self, item):
        return item.place

    def move(self, item, place):
        item.place = place
        self.listed = [
            Window(**{**vars(one), "place": place}) if self.ax(one.pid) is item else one
            for one in self.listed
        ]
        return True

    def at(self, item, x, y):
        return self.under

    def pid(self, item):
        return item.pid

    def picture(self, window, place):
        return SimpleNamespace(wide=int(place[2] * 2), of=window)

    def width(self, image):
        return image.wide

    def drawn(self, width, height, images, black):
        self.log.append(("drawn", width, height, [rect for _, rect in images], black))
        return b"png", self.dark

    def key(self, code, down, flags=0, text=""):
        self.log.append(("key", text or code, down, flags))

    def mouse(self, kind, x, y, button=0, clicks=1):
        self.at_mouse = (x, y)
        self.log.append(("mouse", kind, x, y, button, clicks))

    def wheel(self, lines):
        self.log.append(("wheel", lines))

    def cursor(self):
        return self.at_mouse

    def warp(self, x, y):
        self.log.append(("warp", x, y))

    def since_input(self):
        return self.since

    def since_click(self):
        return self.click

    def held(self):
        return False

    def did(self, what):
        return [one for one in self.log if one[0] == what]

    def also(self, window, pid, title, place=(500.0, 300.0, 600.0, 400.0)):
        """One more window of a program."""
        self.listed.append(Window(window, pid, title, 0, True, place))
        shown = Item("AXWindow", place, AXTitle=title)
        shown.pid = pid
        self.apps[pid].said["AXWindows"].append(shown)
        return shown


def on(mac):
    """KOLONİ's computer on that Mac, its bar and light not shown."""
    return macos.MacOS(lambda _event: None, mac)


# --- the two permissions -------------------------------------------------------------------------


def test_each_permission_not_given_is_said_with_whose_it_is_and_what_still_goes():
    assert on(FakeMac()).missing() == []
    no_pictures = on(FakeMac((True, False))).missing()
    assert len(no_pictures) == 2 and "take a picture" in no_pictures[0]
    assert "was started from (as far as KOLONİ can tell: Terminal) the" in no_pictures[0]
    assert "browser_open" in no_pictures[1] and "still read a window" in no_pictures[1]
    no_hands = on(FakeMac((False, True))).missing()
    assert "press, write" in no_hands[0] and "still look at windows" in no_hands[1]
    neither = on(FakeMac((False, False))).missing()
    assert len(neither) == 3 and "open a program" in neither[-1]


def never(_one):
    return False


@pytest.mark.parametrize("sees", [True, False])
def test_without_accessibility_nothing_is_read_or_pressed(sees):
    mac = FakeMac((False, sees))
    one = on(mac)
    assert [target.window for target, _ in one.windows()] == [1, 2, 3]
    for does in (
        lambda: one.read(1),
        lambda: one.press(1, None, 3, 3, "left", False, None),
        lambda: one.type(1, None, "x"),
        lambda: one.keys(1, "enter", 1),
        lambda: one.scroll(1, None, None, 1),
        lambda: one.window(1, "minimize", {}),
    ):
        with pytest.raises(base.ComputerError, match='"Accessibility"'):
            does()
    assert not mac.did("key") and not mac.did("mouse") and mac.in_front == NOTES
    if sees:
        assert one.look(1, None, never).png == b"png"
    else:
        with pytest.raises(base.ComputerError, match="Screen & System Audio Recording"):
            one.look(1, None, never)


def test_without_screen_recording_a_window_is_read_and_pressed_and_no_picture_taken():
    mac = FakeMac((True, False))
    mac.ax(NOTES).holds(Item("AXButton", AXTitle="Save", actions=["AXPress"]))
    one = on(mac)
    assert one.read(1)[0] == '[1] button "Save"'
    assert "mouse left alone" in one.press(1, 1, None, None, "left", False, None)
    with pytest.raises(base.ComputerError, match="permission"):
        one.look(None, None, never)
    assert not mac.did("drawn")


@pytest.mark.parametrize("access", [(True, True), (True, False), (False, True), (False, False)])
def test_konolis_own_page_is_used_by_nobody_whatever_is_given(access):
    """Its title is macOS' where pictures are allowed, Accessibility's where only that is."""
    mac = FakeMac(access)
    worker = Worker(on(mac), lambda _event: None)

    def asked(op, **args):
        return worker.answer({"id": 1, "op": op, "args": args, "port": 8790}).get("error")

    if any(access):
        assert base.KOLONIS in asked("look", window=3, part=None)
        assert base.KOLONIS in asked("read", window=3)
        assert base.KOLONIS in asked("keys", window=3, keys="enter", times=1)
    # (with neither, all that goes is ending a program: never one that shows web pages)
    assert asked("window", window=3, action="close", place={})
    assert not mac.did("quit") and not mac.did("drawn") and not mac.did("key")


def test_a_program_with_one_window_is_asked_to_quit_where_no_window_can_be_closed():
    mac = FakeMac((False, False))
    assert "asked to quit" in on(mac).window(1, "close", {})
    assert mac.did("quit") == [("quit", NOTES)]
    mac.listed.append(Window(8, 4321, "a script's", 0, True, (0.0, 0.0, 300.0, 300.0)))
    assert "asked to quit" in on(mac).window(8, "close", {})  # (no app)
    mac.listed.append(Window(9, NOTES, "other", 0, True, (0.0, 0.0, 300.0, 300.0)))
    with pytest.raises(base.ComputerError, match="more than one window"):
        on(mac).window(1, "close", {})


def test_the_tools_page_says_what_is_not_given_and_opens_only_those_two_settings(
    make_client, monkeypatch
):
    client, _model = make_client([])
    access, settings = "/api/builtin-tools/computer/access", "/api/builtin-tools/computer/settings"
    started = []
    monkeypatch.setattr(opening, "popen", lambda command, **_more: started.append(command))
    monkeypatch.setattr(builtin_tools, "sys", SimpleNamespace(platform="win32"))
    assert client.get(access).json() == {"experimental": False, "lacks": []}
    assert client.post(f"{settings}/screen", headers=OWN).status_code == 404
    monkeypatch.setattr(builtin_tools, "sys", SimpleNamespace(platform="darwin"))
    lacks = macos.lacks((True, False), "Terminal")
    monkeypatch.setattr(macos, "lacking", lambda: lacks)
    said = client.get(access).json()
    assert said["experimental"] and [one["permission"] for one in said["lacks"]] == ["screen"]
    assert client.post(f"{settings}/screen", headers=OWN).status_code == 204
    assert client.post(f"{settings}/https:evil", headers=OWN).status_code == 404
    assert client.post(f"{settings}/screen", headers={"Origin": "http://x.test"}).status_code == 403
    assert started == [["/usr/bin/open", macos.SETTINGS["screen"]]]
    monkeypatch.setattr(macos, "lacking", lambda: None)
    assert client.get(access).json()["lacks"] is None


# --- what a window is ----------------------------------------------------------------------------


def test_a_terminal_spotlight_a_prompt_and_the_password_app_are_known():
    mac = FakeMac()
    away = Window(8, NOTES, "old", 0, False, (50.0, 50.0, 300.0, 200.0))
    mac.listed += [
        Window(4, PROMPT, "", 1000, True, (300.0, 200.0, 400.0, 200.0)),
        Window(5, SPOTLIGHT, "", 23, True, (300.0, 200.0, 600.0, 90.0)),
        Window(6, KEYS, "", 0, True, (300.0, 200.0, 600.0, 500.0)),
        Window(7, SPOTLIGHT, "", 25, True, (900.0, 0.0, 40.0, 24.0)),  # (its icon)
        Window(10, NOTES, "", 101, True, (900.0, 0.0, 400.0, 240.0)),  # (an open menu)
        away,
    ]
    gone = Item("AXWindow", away.place, AXTitle="old", AXMinimized=True)
    mac.apps[NOTES].said["AXWindows"].append(gone)
    listed = {target.window: (target, where) for target, where in on(mac).windows()}
    assert set(listed) == {1, 2, 3, 4, 5, 6, 8}
    assert listed[1][1] == "10,30 800x600, in front" and listed[8][1] == "minimized"
    assert listed[1][0].program == "Notes" and listed[1][0].line == [(NOTES, 50)]
    # (KOLONİ runs in the terminal)
    assert listed[2][0].shell and listed[2][0].hosts_koloni
    assert listed[5][0].shell and not listed[5][0].hosts_koloni
    assert base.never(listed[4][0], 8790) == base.SYSTEMS_OWN
    assert base.never(listed[6][0], 8790) == base.KEEPER


def test_the_program_koloni_was_started_in_is_refused_a_terminal_or_not():
    """An editor's terminal too: all of its windows, since the editor is above KOLONİ."""
    mac = FakeMac()
    ran = {**mac.processes(), os.getpid(): Process(NOTES, 90, "/usr/bin/python3")}
    mac.processes = lambda: ran
    mac.also(9, NOTES, "other")
    listed = on(mac)
    assert {base.never(listed.target(one), 8790) for one in (1, 9)} == {base.HOSTS}
    assert not base.never(listed.target(2), 8790)
    # (through a tmux the terminal is not above it: its title tells)
    mac.also(10, TERMINAL, "app — KOLONİ - its server, port 8790 — tmux")
    assert base.never(listed.target(10), 8790) == base.HOSTS


def test_a_window_whose_program_cannot_be_told_is_for_nobody():
    mac = FakeMac((False, True))
    mac.listed.append(Window(9, 4321, "?", 0, True, (0.0, 0.0, 300.0, 300.0)))
    assert base.never(on(mac).target(9), 8790) == base.UNSEEN


@pytest.mark.parametrize("name", ["Script Editor", "Automator", "Shortcuts"])
def test_what_is_written_into_a_program_that_runs_it_is_a_command(monkeypatch, name):
    monkeypatch.setitem(APPS, NOTES, f"/System/Applications/{name}.app")
    assert on(FakeMac()).target(1).shell


@pytest.mark.parametrize(
    ("title", "address", "refused"),
    [
        ("Password Manager", "chrome://new-name/", True),
        ("Settings – Payment methods", "", True),
        ("Password Manager - reviews", "https://example.com/", False),
        ("a page", "chrome://settings/payments", True),
    ],
)
def test_a_browsers_password_page_is_known_by_its_title_too(title, address, refused):
    mac = FakeMac()
    mac.ax(BROWSER).said.update({"AXTitle": title, "AXDocument": address})
    assert (base.never(on(mac).target(3), 8790) == base.KEEPER) is refused


def test_a_browser_and_a_program_made_as_one_are_told(tmp_path):
    made = tmp_path / "Code.app"
    (made / "Contents" / "Frameworks" / "Electron Framework.framework").mkdir(parents=True)
    one = on(FakeMac())
    assert not one._browser(APPS[NOTES]) and one._browser(APPS[BROWSER])
    assert one._browser("/System/Volumes/Preboot/Cryptexes/App/Applications/Safari.app")
    assert one._browser(str(made)) and one._browser("/usr/local/bin/x") and one._browser("")
    seen = {number: one.target(number) for number in (1, 3)}
    assert not seen[1].browser and base.place("press", {}, seen[1]) == APPS[NOTES]
    assert seen[3].browser and base.place("press", {}, seen[3]) == ""  # (no address: each step)


@pytest.mark.parametrize(
    ("said", "address"),
    [
        ({"AXDocument": "https://a.example/x"}, "https://a.example/x"),
        ({"AXDocument": "file:///work/a.py"}, "app://code/"),  # (an editor's open file)
        ({}, "app://code/"),
    ],
)
def test_a_page_and_what_a_browser_shows_around_it_are_told_apart(said, address):
    mac = FakeMac()
    shown = mac.ax(BROWSER)
    link = Item("AXLink", AXTitle="Buy", AXWindow=shown)
    allow = Item("AXButton", AXTitle="Allow", AXWindow=shown)
    bar = Item("AXTextField", AXTitle="Address", AXWindow=shown)
    torn = Item("AXButton", AXTitle="Gone", AXWindow=shown)
    page = Item("AXWebArea", AXURL="app://code/").holds(Item("AXGroup").holds(link))
    shown.holds(Item("AXToolbar").holds(bar, allow), page).said.update({"AXTitle": "x", **said})
    one = on(mac)
    one.look(3, None, never)
    for item, outside in ((link, False), (allow, True), (bar, False), (torn, False)):
        mac.under = item
        seen = one.target(3, x=5, y=5)
        assert (seen.name, seen.outside) == (item.said["AXTitle"], outside)
        assert seen.address == address and (base.place("press", {}, seen) == "") is outside
    # (what has the keyboard, and an ordinary program's buttons)
    mac.apps[BROWSER].said["AXFocusedUIElement"] = allow
    assert one.target(3).outside
    mac.ax(NOTES).holds(Item("AXButton", AXTitle="Allow"))
    one.read(1)
    assert not one.target(1, 1).outside


def test_konolis_terminal_is_named_on_a_mac_and_gets_its_own_name_back(monkeypatch, capsys):
    terminal = SimpleNamespace(isatty=lambda: True)
    monkeypatch.setattr(main, "sys", SimpleNamespace(platform="darwin", stdout=terminal))
    back = main.name_window(8790)
    title = capsys.readouterr().out.removeprefix("\x1b]0;").removesuffix("\x07")
    assert base.never(base.Target(title=title, path="x", shell=True), 1) == base.HOSTS
    assert macos.KOLONIS in title
    back()
    assert capsys.readouterr().out == "\x1b]0;\x07"
    terminal.isatty = lambda: False
    main.name_window(8790)()
    assert capsys.readouterr().out == ""


def test_what_macos_allows_is_asked_once_in_a_few_seconds(monkeypatch):
    asked = []

    def run(*_args, **_more):
        asked.append(1)
        return SimpleNamespace(stdout='{"accessibility": true, "screen": false, "who": "x"}')

    monkeypatch.setattr(macos.subprocess, "run", run)
    now = SimpleNamespace(monotonic=lambda: 3.0)
    monkeypatch.setattr(macos, "time", now)
    macos._lacking.cache_clear()
    try:
        assert [*(macos.lacking() or {})] == ["screen"] == [*(macos.lacking() or {})]
        now.monotonic = lambda: 3.0 + macos.ACCESS_KEPT
        macos.lacking()
        assert len(asked) == 2
    finally:
        macos._lacking.cache_clear()


def test_a_picture_left_behind_goes_and_one_being_made_stays(monkeypatch, tmp_path):
    monkeypatch.setattr(macos_calls.tempfile, "tempdir", str(tmp_path))
    old, new, other = (tmp_path / f"{name}1" for name in ("koloni-look-a", "koloni-look-b", "x"))
    for one in (old, new, other):
        one.mkdir()
        (one / "look.png").write_bytes(b"x")
    for one in (old, other):
        os.utime(one, (1, 1))
    macos_calls.sweep()
    assert {one.name for one in pathlib.Path(tmp_path).iterdir()} == {new.name, other.name}


@pytest.mark.parametrize(
    ("said", "refused"),
    [
        ({"AXDocument": "chrome://password-manager/passwords"}, True),
        ({"AXDocument": "edge://settings/passwords"}, True),
        ({"AXDocument": "http://127.0.0.1:8790/api/health"}, True),
        ({"AXDocument": "https://example.com/passwords"}, False),
        ({"AXChildren": [Item("AXGroup").holds(Item("AXWebArea", AXURL="about:logins"))]}, True),
    ],
)
def test_a_browsers_page_of_saved_passwords_is_known_by_its_address(said, refused):
    mac = FakeMac()
    mac.listed[2] = Window(**{**vars(mac.listed[2]), "title": "a page"})
    mac.ax(BROWSER).said.update({"AXTitle": "a page", **said})
    assert bool(base.never(on(mac).target(3), 8790)) is refused


def test_two_windows_that_cannot_be_told_apart_are_not_used():
    mac = FakeMac((True, False))
    mac.apps[NOTES].said["AXWindows"].append(Item("AXWindow", mac.listed[0].place, AXTitle="b"))
    with pytest.raises(base.ComputerError, match="exactly over each other"):
        on(mac).read(1)
    mac.given = (True, True)  # (its title tells)
    assert on(mac).read(1)


def test_the_processes_are_read_and_the_program_whose_permissions_koloni_has_is_the_app_above():
    app = "/System/Applications/Utilities/Terminal.app/Contents/MacOS/Terminal"
    known = macos_calls.parsed(
        "    1     0 Tue Dec 22 08:00:01 2026     /sbin/launchd\n"
        f"  300     1 Wed Dec 23 09:00:00 2026     {app}\n"
        "  301   300 Wed Dec 23 09:00:01 2026     -zsh\n"
        "  302   301 Wed Dec  2 09:00:02 2026     /a b/Python.app/Contents/MacOS/Python\n"
        "not a line\n"
    )
    assert known[302].path == "/a b/Python.app/Contents/MacOS/Python" and len(known) == 4
    assert [pid for pid, _ in macos_calls.line(301, known)] == [301, 300, 1]
    assert macos_calls.above(known, 301) == "Terminal"
    # (a parent that started later has the number of one that ended)
    assert [pid for pid, _ in macos_calls.line(302, known)] == [302]
    assert macos_calls.above(known, 302) == "Python"
    assert macos_calls.above(known, 1) == sys.executable


# --- reading -------------------------------------------------------------------------------------


def test_a_window_is_read_as_a_list_and_a_password_is_not_asked_for():
    secret = Item("AXTextField", AXSubrole="AXSecureTextField", AXDescription="Password")
    mac = FakeMac()
    rows = [Item("AXRow").holds(Item("AXStaticText", AXValue=f"row {n}")) for n in range(3)]
    mac.ax(NOTES).holds(
        Item("AXGroup").holds(
            Item("AXButton", AXTitle="Save").holds(Item("AXStaticText", AXValue="Save")),
            Item("AXTextField", AXTitleUIElement=Item("AXStaticText", AXValue="Subject")),
        ),
        secret,
        Item("AXCheckBox", AXTitle="Bold", AXValue=1, AXEnabled=False),
        Item("AXRadioButton", AXSubrole="AXTabButton", AXTitle="Drafts"),
        Item("AXTextArea", AXValue="two\nlines", AXDescription="Body", AXFocused=True),
        Item("AXButton", (20, 5000, 10, 10), AXTitle="far below"),
        Item("AXTable", AXVisibleRows=rows[:2]).holds(*rows),
    )
    menu = Item("AXMenuBarItem", AXTitle="File").holds(
        Item("AXMenu").holds(
            Item("AXMenuItem", AXTitle="Save", actions=["AXPress"]),
            Item("AXMenuItem", AXTitle=""),
            Item("AXMenuItem", AXTitle="Undo", AXEnabled=False),
        )
    )
    apple = Item("AXMenuBarItem", AXTitle="Apple").holds(
        Item("AXMenu").holds(Item("AXMenuItem", AXTitle="Restart…"))
    )
    mac.apps[NOTES].said["AXMenuBar"] = Item("AXMenuBar").holds(apple, menu)
    one = on(mac)
    assert one.read(1) == [
        '[1] button "Save"',
        '[2] text field "Subject"',
        '[3] text field "Password", a password field',
        '[4] check box "Bold", on, disabled',
        '[5] tab "Drafts"',
        '[6] text field "Body" holds "two lines", has the keyboard',
        '[7] text "row 0"',
        '[8] text "row 1"',
        '[9] menu item "File › Save"',
    ]
    assert (secret, "AXValue") not in mac.asked
    assert one.target(1, 3).password
    assert one.target(1, 9).name == "File › Save"
    one.press(1, 9, None, None, "left", False, None)
    with pytest.raises(base.ComputerError, match="call computer_read"):
        one.target(1, 10)
    one.elements[1][0][0].said["AXTitle"] = "Delete"
    with pytest.raises(base.ComputerError, match="not the one it was") as said:
        one.target(1, 1)
    # (a window's words are data, never an error's)
    assert "Delete" not in str(said.value) and "Delete" in said.value.seen


def test_a_terminals_menus_are_not_listed_since_one_pastes():
    mac = FakeMac()
    paste = Item("AXMenu").holds(Item("AXMenuItem", AXTitle="Paste"))
    bar = Item("AXMenuBar").holds(Item("AXMenuBarItem"), Item("AXMenuBarItem").holds(paste))
    mac.apps[TERMINAL].said["AXMenuBar"] = mac.apps[NOTES].said["AXMenuBar"] = bar
    assert not any("Paste" in line for line in on(mac).read(2))
    assert any("Paste" in line for line in on(mac).read(1))


@pytest.mark.parametrize(("name", "own"), [("iTerm", True), ("Script Editor", False)])
def test_a_click_on_a_terminals_screen_is_nothing_done_on_its_line(monkeypatch, name, own):
    monkeypatch.setitem(APPS, NOTES, f"/Applications/{name}.app")
    mac = FakeMac()
    one = looked(mac)
    mac.under = Item("AXTextArea", AXDescription="shell", AXWindow=mac.ax(NOTES))
    seen = one.target(1, x=5, y=5)
    assert seen.shell and base.is_line("press", {"to": None}, seen) is own


def test_a_push_in_two_pieces_is_seen_in_a_macs_terminal_written_by_number_too():
    """A terminal's screen is a text field to macOS: what is written into it goes on at its line."""
    line, one = computer_mixin.Line(), base.Target(shell=True, kind="text field")
    for text, element in (("git pu", None), ("sh origin main", 1)):
        line = computer_mixin._line_with({"text": text, "element": element}, line, one)
    assert line.text == "git push origin main" and len(line.did) == 2


def test_menus_that_name_other_windows_and_pages_are_not_listed():
    mac = FakeMac()
    titles = ("Apple", "View", "Window", "History", "Bookmarks", "Yer İmleri", "Pencere")
    mac.apps[NOTES].said["AXMenuBar"] = Item("AXMenuBar").holds(
        *(
            Item("AXMenuBarItem", AXTitle=one).holds(
                Item("AXMenu").holds(Item("AXMenuItem", AXTitle="x"))
            )
            for one in titles
        )
    )
    assert on(mac).read(1) == ['[1] menu item "View › x"']


def test_every_kind_is_one_of_the_shared_list():
    assert {*macos_elements.KINDS.values(), "tab", "item"} <= {*base.KINDS}


# --- acting --------------------------------------------------------------------------------------


def looked(mac):
    one = on(mac)
    one.look(1, None, never)
    mac.under = Item("AXButton", AXTitle="Send", AXWindow=mac.ax(NOTES))
    mac.under.pid = NOTES
    return one


def test_a_point_is_pressed_with_the_mouse_and_everything_given_back():
    mac = FakeMac()
    one = looked(mac)
    assert one.target(1, x=10, y=10).name == "Send"
    mac.in_front = BROWSER
    seen = []
    one.again = lambda: seen.append(mac.in_front)
    one.press(1, None, 700, 0, "left", True, None)
    at = (10 + 700.5 * 800 / 1400, 30 + 0.5 * 800 / 1400)
    kinds = [(kind, clicks) for _, kind, _x, _y, _button, clicks in mac.did("mouse")]
    assert kinds == [(5, 1), (1, 1), (2, 1), (1, 2), (2, 2)]
    assert all(one[2:4] == pytest.approx(at) for one in mac.did("mouse"))
    assert seen == [NOTES] and mac.in_front == BROWSER
    assert mac.log[-1] == ("warp", 5.0, 5.0)


def test_a_point_another_program_covers_is_not_pressed():
    mac = FakeMac()
    one = looked(mac)
    mac.under.said["AXWindow"], mac.under.pid = mac.ax(BROWSER), BROWSER
    with pytest.raises(base.ComputerError, match="covers that point"):
        one.press(1, None, 5, 5, "left", False, None)
    assert not mac.did("mouse")


def test_keys_go_only_to_the_program_and_never_into_spotlight_or_a_prompt():
    mac = FakeMac()
    one = on(mac)
    one.keys(1, "cmd+shift+s", 1)
    shift, command = 0x20000, 0x100000
    assert mac.did("key") == [
        ("key", 55, True, command),
        ("key", 56, True, command | shift),
        ("key", 1, True, command | shift),
        ("key", 1, False, 0),
        ("key", 56, False, 0),
        ("key", 55, False, 0),
    ]
    mac.log.clear()
    for pid in (SPOTLIGHT, PROMPT):
        mac.listed.insert(0, Window(5, pid, "", 23, True, (300.0, 200.0, 600.0, 90.0)))
        with pytest.raises(base.ComputerError, match="did not let that window"):
            one.keys(1, "enter", 1)
        mac.listed.pop(0)
    assert not mac.did("key")


def test_keys_do_not_go_into_another_programs_panel_that_has_the_keyboard():
    """Raycast's, 1Password's: the user's program stays the front one, and is not where keys go."""
    mac = FakeMac()
    one = on(mac)
    field = Item("AXTextField")
    field.pid = KEYS
    mac.all.said["AXFocusedUIElement"] = field
    with pytest.raises(base.ComputerError, match="did not let that window"):
        one.keys(1, "enter", 1)
    assert not mac.did("key") and mac.in_front == NOTES
    # (a page's field is of a helper process; its window is the browser's)
    field.said["AXWindow"] = mac.ax(NOTES)
    one.keys(1, "enter", 1)
    assert mac.did("key")


def refusing(one, *windows):
    """`onward` as KOLONİ's: these windows are for nobody."""
    seen = []

    def onward(window, _at=""):
        seen.append(window)
        if window in windows:
            raise base.ComputerError(base.KOLONIS)

    one.onward = onward
    return seen


def test_keys_and_presses_stop_at_another_window_of_the_program_that_nobody_uses():
    mac = FakeMac()
    other = mac.also(9, NOTES, "KOLONİ")
    one = looked(mac)
    app = mac.apps[NOTES].said
    app["AXFocusedWindow"] = Item("AXSheet", AXParent=mac.ax(NOTES))  # (of the window itself)
    seen = refusing(one, 9)
    one.keys(1, "enter", 1)
    one.press(1, None, 5, 5, "left", False, None)
    assert seen == []
    for focused in (other, None):  # (None: macOS does not say, so it may be that one)
        app["AXFocusedWindow"] = focused
        mac.log.clear()
        with pytest.raises(base.ComputerError, match="KOLONİ's own page"):
            one.keys(1, "enter", 1)
        assert not mac.did("key")
    mac.under.said["AXWindow"] = other
    with pytest.raises(base.ComputerError, match="KOLONİ's own page"):
        one.press(1, None, 5, 5, "left", False, None)
    assert not mac.did("mouse")


def test_a_menus_command_is_for_the_window_that_was_read_or_not_pressed():
    """KOLONİ's own page is the browser's main window, another page was read."""
    mac = FakeMac()
    page = mac.also(9, BROWSER, "a page")
    koloni, app = mac.ax(BROWSER), mac.apps[BROWSER].said
    app["AXMainWindow"] = koloni
    reload = Item("AXMenuItem", AXTitle="Reload", actions=["AXPress"])
    app["AXMenuBar"] = Item("AXMenuBar").holds(
        Item("AXMenuBarItem"),
        Item("AXMenuBarItem", AXTitle="View").holds(Item("AXMenu").holds(reload)),
    )
    was_main = []
    act = mac.do
    mac.do = lambda *what: was_main.append(app["AXMainWindow"]) or act(*what)
    worker = Worker(on(mac), lambda _event: None)

    def press(window):
        worker.answer({"id": 1, "op": "read", "args": {"window": 9}, "port": 8790})
        args = {"window": window, "element": 1, "x": None, "y": None}
        args |= {"button": "left", "double": False, "to": None}
        return worker.answer({"id": 2, "op": "press", "args": args, "port": 8790})

    assert "ok" in press(9)
    assert was_main == [page] and reload.done == ["AXPress"]
    assert app["AXMainWindow"] is koloni and mac.in_front == NOTES  # (as it was)
    assert "error" in press(3)  # (KOLONİ's own)
    mac.main_stays = True
    assert "main window" in press(9)["error"]
    assert reload.done == ["AXPress"]


def test_a_point_macos_names_nothing_at_is_of_the_window_on_top_whatever_its_layer():
    mac = FakeMac()
    one = looked(mac)
    mac.under = None
    one.light.pid = 999
    mac.listed.insert(0, Window(50, 999, "", 1000, True, (0.0, 0.0, 900.0, 900.0)))
    one.press(1, None, 5, 5, "left", False, None)
    mac.log.clear()
    mac.listed.insert(0, Window(51, KEYS, "", 3, True, (0.0, 0.0, 900.0, 900.0)))
    with pytest.raises(base.ComputerError, match="covers that point"):
        one.press(1, None, 5, 5, "left", False, None)
    assert not mac.did("mouse")


def test_what_a_window_behind_named_as_having_the_keyboard_is_no_difference_in_front():
    """A button named only in front is refused all the same, to a key that presses it."""
    mac = FakeMac()
    mac.in_front, app = BROWSER, mac.apps[NOTES].said
    worker = Worker(on(mac), lambda _event: None)

    def named(role, name):
        app["AXFocusedUIElement"] = Item(role, AXTitle=name, AXWindow=mac.ax(NOTES))

    def asked(op, **args):
        return worker.answer({"id": 1, "op": op, "args": {"window": 1, **args}, "port": 8790})

    put = mac.put

    def comes_front(item, name, value):
        if name == "AXFrontmost" and item is mac.apps[NOTES]:
            named(*there)
        return put(item, name, value)

    mac.put = comes_front
    there = []
    for role, name, goes in (("AXRow", "a.txt", True), ("AXButton", "Delete", False)):
        there[:] = role, name
        named("AXList", "Files")
        seen = asked("target")["ok"]
        assert not seen["front"] and seen["name"] == "Files"
        did = asked("keys", keys="enter", times=1, expect=seen["expect"])
        assert ("ok" in did) is goes, did
        assert bool(mac.did("key")) is goes
        mac.log.clear()
    assert mac.in_front == BROWSER and asked("target", window=3)["error"]


@pytest.mark.parametrize("in_front", [BROWSER, NOTES])
def test_a_window_brought_to_the_front_takes_the_keys_refused_behind(in_front):
    """Behind another program's window, or another one of its own: what the refusal says to do
    is all it takes."""
    mac = FakeMac()
    other, app = mac.also(9, NOTES, "other"), mac.apps[NOTES].said
    mac.in_front, app["AXFocusedWindow"] = in_front, other
    app["AXFocusedUIElement"] = Item("AXTextField", AXTitle="Name", AXWindow=other)
    secret = Item("AXTextField", AXSubrole="AXSecureTextField", AXWindow=mac.ax(NOTES))
    put = mac.put

    def comes_front(item, name, value):
        if name == "AXMain" and item is mac.ax(NOTES):
            app["AXFocusedWindow"] = item
            app["AXFocusedUIElement"] = secret
        elif name == "AXMain":
            app["AXFocusedWindow"] = item
        return put(item, name, value)

    mac.put = comes_front
    worker = Worker(on(mac), lambda _event: None)

    def asked(op, **args):
        return worker.answer({"id": 1, "op": op, "args": {"window": 1, **args}, "port": 8790})

    def writes():
        seen = asked("target")["ok"]
        return seen["front"], asked("type", element=None, text="a", expect=seen["expect"])

    front, said = writes()
    assert not front and "bring it there first (computer_window)" in said["error"]
    assert not mac.did("key")
    app["AXFocusedWindow"] = other  # (the user went back to that one)
    app["AXFocusedUIElement"] = Item("AXTextField", AXTitle="Name", AXWindow=other)
    assert "in front now" in asked("window", action="front", place={})["ok"]["said"]
    front, said = writes()
    assert front and "ok" in said and mac.did("key"), said


def test_a_character_is_where_the_users_keyboard_has_it():
    hands = macos.Hands(FakeMac(), threading.Event())
    assert hands.codes("cmd+s") == (["meta"], 1) and hands.codes("?") == (["shift"], 44)
    assert hands.codes("cmd++") == (["meta", "shift"], 24) and hands.codes("cmd") == (
        ["meta"],
        None,
    )
    assert hands.codes("f9") == ([], 101)
    with pytest.raises(base.ComputerError, match="no key for"):
        hands.codes("cmd+é")


def test_a_field_is_written_through_its_program_or_typed_into():
    mac = FakeMac()
    direct = Item("AXTextField", AXTitle="To", settable=["AXValue"])
    typed = Item("AXTextField", AXTitle="Body")
    mac.ax(NOTES).holds(direct, typed)
    one = on(mac)
    one.read(1)
    assert "keyboard left alone" in one.type(1, 1, "çay")
    assert direct.said["AXValue"] == "çay" and not mac.did("key")
    one.type(1, 2, "ç\n")
    written = [(what, flags) for _, what, down, flags in mac.did("key") if down]
    assert written[-2:] == [("ç", 0), (36, 0)] and typed.said["AXFocused"]
    with pytest.raises(base.ComputerError, match="not typed one by one"):
        one.type(1, None, "x" * 500)


def test_stop_lets_go_of_what_is_down_and_nothing_more_is_pressed():
    mac = FakeMac()
    one = looked(mac)
    told, stops = [], []
    one.tell = told.append
    moves = mac.mouse

    def stopped(kind, *more):
        moves(kind, *more)
        if kind == 6 and not stops:
            stops.append(threading.Thread(target=one._stopped))
            stops[0].start()

    mac.mouse = stopped
    with pytest.raises(base.Stopped):
        one.press(1, None, 5, 5, "left", False, [900, 500])
    kinds = [one[1] for one in mac.did("mouse")]
    # (let go of by Stop, and once more by the press itself)
    assert kinds.count(1) == 1 and kinds[-1] == 2 and told == [{"event": "stop"}]
    # (Esc before the button goes up, once: what is dragged is dropped nowhere)
    let_go = next(at for at, did in enumerate(mac.log) if did[:2] == ("mouse", 2))
    assert mac.log[let_go - 2 : let_go] == mac.did("key")
    assert [(code, down) for _, code, down, _ in mac.did("key")] == [(53, True), (53, False)]
    with pytest.raises(base.Stopped):
        one.hands.combination([], 36)
    assert [code for _, code, down, _ in mac.did("key") if down] == [53]


def test_a_drag_that_comes_to_its_end_is_dropped_there():
    mac = FakeMac()
    one = looked(mac)
    assert one.press(1, None, 5, 5, "left", False, [900, 500]) == "dragged"
    assert mac.did("mouse")[-1][1] == 2 and not mac.did("key")


@pytest.mark.parametrize(
    "does", [lambda one: one.type(1, None, "a\nb"), lambda one: one.keys(1, "enter", 3)]
)
def test_after_each_key_that_may_change_the_window_it_is_looked_at_again(does):
    mac = FakeMac()
    one = on(mac)
    refusing(one, 1)
    with pytest.raises(base.ComputerError, match="KOLONİ's own page"):
        does(one)
    assert mac.did("key")[-1] == ("key", 36, False, 0)  # (nothing after the first Enter)
    one.type(1, None, "a\n")  # (nothing more to come: nothing more is asked)


def test_the_bar_steps_aside_for_a_press_under_it():
    mac = FakeMac()
    one = looked(mac)
    away = []

    @contextlib.contextmanager
    def gone():
        away.append(len(mac.did("mouse")))
        yield
        away.append(len(mac.did("mouse")))

    one.light = SimpleNamespace(pid=999, away=gone, waits=lambda _on: None)
    mac.listed.insert(0, Window(50, 999, "", 1000, True, (0.0, 30.0, 400.0, 34.0)))
    one.press(1, None, 1000, 900, "left", False, None)
    assert away == []
    before = len(mac.did("mouse"))
    one.press(1, None, 5, 5, "left", False, None)
    assert away == [before, len(mac.did("mouse"))]


def test_the_user_is_waited_for_and_koloni_says_it_waits(monkeypatch):
    mac = FakeMac()
    mac.since = 0.0  # (the user types on)
    one = on(mac)
    told, bar = [], []
    one.tell = told.append
    one.light.waits = bar.append
    monkeypatch.setattr(macos, "PAUSE_MOST", 0.2)
    with pytest.raises(base.ComputerError, match="kept using the mouse"):
        one.keys(1, "enter", 1)
    assert not mac.did("key") and bar == [True, False]
    assert told == [{"event": "waiting"}, {"event": "resumed"}]


def test_windows_are_moved_through_accessibility():
    mac = FakeMac()
    one = on(mac)
    one.window(1, "move", {"left": 40, "width": 500})
    assert mac.listed[0].place == (40.0, 30.0, 500.0, 600.0)
    one.window(1, "maximize", {})
    assert mac.listed[0].place == (0.0, 0.0, 1000.0, 800.0)
    one.window(1, "restore", {})
    assert mac.listed[0].place == (40.0, 30.0, 500.0, 600.0)
    close = Item("AXButton")
    mac.ax(NOTES).said["AXCloseButton"] = close
    assert "asked to close" in one.window(1, "close", {}) and close.done == ["AXPress"]
    one.window(1, "minimize", {})
    assert mac.ax(NOTES).said["AXMinimized"]


# --- pictures ------------------------------------------------------------------------------------


def test_a_picture_of_a_sharp_screen_is_made_to_fit_and_its_points_are_the_screens():
    mac = FakeMac()
    one = on(mac)
    shown = one.look(1, None, never)
    assert (shown.width, shown.height) == (1400, 1050)  # (800x600 points, two pixels each)
    assert one._frame(1).point(1399, 1049) == pytest.approx((809.7, 629.7), abs=0.1)
    part = one.look(1, [0, 0, 350, 175], never)
    assert (part.width, part.height) == (400, 200)  # (its own pixels: 200x100 points, by two)
    with pytest.raises(base.ComputerError, match="outside"):
        one.target(1, x=1400, y=5)
    mac.move(mac.ax(NOTES), (11.0, 30.0, 800.0, 600.0))
    with pytest.raises(base.ComputerError, match="moved since"):
        one.target(1, x=5, y=5)


def test_a_picture_that_is_all_black_says_why_it_may_be():
    mac = FakeMac()
    mac.dark = True
    assert "black from end to end" in on(mac).look(1, None, never).note
    mac.dark = False
    assert on(mac).look(1, None, never).note == ""


def test_the_whole_screen_is_black_where_a_window_no_agent_looks_at_is():
    mac = FakeMac()
    on(mac).look(None, None, lambda one: bool(base.never(one, 8790)))
    ((_, width, height, images, black),) = mac.did("drawn")
    assert (width, height) == (1400, 747) and len(images) == 2
    across = 1400 / 1500
    # (the terminal KOLONİ runs in, and its page)
    assert [tuple(round(side / across) for side in one) for one in black] == [
        (100, 100, 400, 300),
        (0, 30, 1000, 700),
    ]


# --- opening -------------------------------------------------------------------------------------


def test_a_program_opened_is_the_chats_only_where_it_was_not_open_before(tmp_path, monkeypatch):
    monkeypatch.setattr(macos, "COMES_WITHIN", 0.1)
    mac = FakeMac()
    one = on(mac)
    mac.opened = (NOTES, "")
    app = tmp_path / "Notes.app"
    app.mkdir()
    mac.app_named = {"Notes": str(app)}.get
    _said, process, came = one.open("Notes", "", str(tmp_path))
    # (the user's own, that was open: its window is named)
    assert [(it.window, it.before, it.opened) for it in came] == [(1, True, True)] and not process
    assert mac.did("open") == [("open", str(app), [])]
    mac.opened = (777, "")
    before = mac.processes()
    mac.processes = lambda: (
        {**before, 777: Process(1, 99, "/x")} if len(mac.did("open")) > 1 else before
    )
    assert one.open("Notes", "--new 'a b'", str(tmp_path))[1] == (777, 99)
    assert mac.did("open")[-1] == ("open", str(app), ["--new", "a b"])


def test_an_app_is_opened_by_the_name_finder_shows_and_the_window_that_came_is_told(tmp_path):
    mac = FakeMac()
    mail, old = tmp_path / "Mail.app", tmp_path / "Outlook.app"
    mail.mkdir()
    mac.named = [("Posta", str(mail)), ("Posta (eski)", str(old)), ("Notlar", APPS[NOTES])]
    # (put away till now: Notes was open with no window on the screen)
    mac.listed[0] = Window(**{**vars(mac.listed[0]), "shown": False})
    mac.in_front, mac.since, came = BROWSER, 0.0, Window(**{**vars(mac.listed[0]), "shown": True})
    mac.comes = [came, Window(60, NOTES, "", 101, True, (0.0, 0.0, 300.0, 200.0))]  # (a menu)
    opens = mac.open

    def opened(path, arguments):
        mac.listed.pop(0)
        mac.in_front = NOTES
        return opens(path, arguments)

    mac.open = opened
    since = time.monotonic()
    said, _process, windows = on(mac).open("posta", "", str(tmp_path))
    assert mac.did("open") == [("open", str(mail), [])]
    # (names anybody's app may have: never among KOLONİ's own words, on the first line)
    assert said.splitlines()[1:] == ["The Applications folder also has: Posta (eski)"]
    assert [(one.window, one.program) for one in windows] == [(1, "Notes")]
    assert time.monotonic() - since < macos.COMES_WITHIN  # (no longer than it takes)
    assert mac.in_front == BROWSER  # (it had taken the front)
    with pytest.raises(base.ComputerError, match="folder has other names$") as none:
        on(mac).open("post", "", str(tmp_path))
    assert none.value.seen == "Posta, Posta (eski)"


@pytest.mark.parametrize(("since", "front"), [(0.0, TERMINAL), (100.0, BROWSER)])
def test_a_user_who_went_elsewhere_while_a_program_opens_is_left_there(
    tmp_path, monkeypatch, since, front
):
    monkeypatch.setattr(macos, "COMES_WITHIN", 0.1)
    mac = FakeMac()
    mac.in_front, mac.since = BROWSER, since
    monkeypatch.setattr(mac, "app_named", lambda _name: str(tmp_path))
    monkeypatch.setattr(mac, "open", lambda *_: setattr(mac, "in_front", TERMINAL) or (0, ""))
    assert on(mac).open("x", "", str(tmp_path))[2] == [] and mac.in_front == front


def test_what_the_judge_was_told_of_a_name_is_what_opens(tmp_path, monkeypatch):
    monkeypatch.setattr(macos, "COMES_WITHIN", 0.1)
    mac, first = FakeMac(), tmp_path / "Mail.app"
    first.mkdir()
    mac.named = [("Mail", str(first)), ("Mail", APPS[NOTES])]
    one = on(mac)
    assert one.named("Mail") == [str(first), APPS[NOTES]]
    mac.named = [("Mail", APPS[NOTES])]  # (put there meanwhile)
    said = one.open("Mail", "", str(tmp_path))[0]
    assert mac.did("open") == [("open", str(first), [])]
    assert said == "macOS was asked to open Mail (the first of 2 apps of that name in " + (
        f"{macos.APPS})"
    )
    assert one.named("Notes") == [APPS[NOTES]]  # (by its file's name)
    assert one.named("mailto:a@b.example") == one.named("/work/a.txt") == []


def test_an_address_is_opened_whatever_its_kind(monkeypatch):
    monkeypatch.setattr(macos, "COMES_WITHIN", 0.1)
    mac = FakeMac()
    said, _process, _came = on(mac).open("HTTPS://a.example/x?y=~#z", "", ".")
    assert mac.did("open") == [("open", "HTTPS://a.example/x?y=~#z", [])]
    assert "asked to open HTTPS://a.example" in said
    # (what may be opened is the judge's to say, as for a command)
    for one in ("file:///work/a.txt", "mailto:a@b.example"):
        on(mac).open(one, "", ".")
        assert mac.did("open")[-1] == ("open", one, [])
    with pytest.raises(base.ComputerError, match="takes no arguments"):
        on(mac).open("https://a.example", "--remote-debugging-port=1", ".")
    assert len(mac.did("open")) == 3


def test_an_address_is_handed_to_macos_as_one_and_a_path_as_a_file():
    kit = MagicMock()
    kit.NSURL.URLWithString_.return_value = None
    calls = SimpleNamespace(kit=kit)
    assert "cannot read" in macos_calls.Mac.open(calls, "https://[", [])[1]  # type: ignore
    kit.NSURL.URLWithString_.return_value = "address"
    kit.NSURL.fileURLWithPath_.return_value = "file"
    opens = kit.NSWorkspace.sharedWorkspace.return_value
    opens.openURL_configuration_completionHandler_.side_effect = lambda url, _how, done: done(
        SimpleNamespace(processIdentifier=lambda: 7), None
    )
    for path, url in (("https://a.example", "address"), ("/work/a.txt", "file")):
        assert macos_calls.Mac.open(calls, path, []) == (7, "")  # type: ignore
        assert opens.openURL_configuration_completionHandler_.call_args[0][0] == url
    kit.NSWorkspaceOpenConfiguration.configuration().setActivates_.assert_called_with(False)


def test_what_cannot_be_opened_is_said(tmp_path):
    mac = FakeMac()
    one = on(mac)
    with pytest.raises(base.ComputerError, match="could not find it"):
        one.open("No Such Program", "", str(tmp_path))
    file = tmp_path / "a.txt"
    file.write_text("x")
    file.chmod(0o644)
    mac.opened = (0, "no program opens it")
    if sys.platform != "win32":  # (there every file counts as a program)
        with pytest.raises(base.ComputerError, match="no program opens it"):
            one.open(str(file), "", str(tmp_path))


def test_without_pyobjc_koloni_says_so_and_does_nothing(monkeypatch):
    def none():
        raise ImportError("No module named 'Quartz'")

    monkeypatch.setattr(macos_calls, "Mac", none)
    one = macos.make(lambda _event: None)
    assert "pyobjc is not installed" in one.missing()[0] and one.windows() == []
    with pytest.raises(base.ComputerError, match="pyobjc"):
        one.look(None, None, never)


# --- the keys a Mac has for itself ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("keys", "leaves", "pastes"),
    [
        ("cmd+space", True, False),
        ("cmd+tab", True, False),
        ("cmd+q", True, False),
        ("cmd+shift+4", True, False),
        ("cmd+shift", False, False),
        ("cmd+s", False, False),
        ("cmd+v", False, True),
        ("ctrl+v", False, True),
    ],
)
def test_cmd_is_a_programs_own_shortcut_on_a_mac(monkeypatch, keys, leaves, pastes):
    monkeypatch.setattr(base, "MAC", True)
    step = {"keys": keys, "times": 1}
    assert computer_mixin._leaves(step) is leaves
    assert computer_mixin._pastes("keys", step) is pastes
    monkeypatch.setattr(base, "MAC", False)
    assert computer_mixin._leaves(step) is ("cmd" in keys)


def test_a_drag_in_a_macs_terminal_is_a_paste(monkeypatch):
    """What is chosen in it is written where it is dropped, line ends and all."""
    step = {"button": "left", "to": [5.0, 5.0]}
    monkeypatch.setattr(base, "MAC", True)
    assert computer_mixin._pastes("press", step)
    assert not computer_mixin._pastes("press", {**step, "to": None})
    monkeypatch.setattr(base, "MAC", False)
    assert not computer_mixin._pastes("press", step)


@pytest.mark.parametrize(
    ("keys", "asked", "closes"),
    [
        ("cmd+a", False, False),
        ("cmd+f", False, False),
        ("ctrl+a", True, False),
        ("ctrl+f", True, False),
        ("cmd+w", True, True),
        ("alt+cmd+w", True, True),
        ("cmd+q", True, True),
        ("alt+cmd+delete", True, True),
        ("alt+cmd+backspace", True, True),
        ("cmd+shift+backspace", True, True),  # (empties the Trash)
        ("cmd+backspace", True, False),  # (into the Trash)
        ("alt+backspace", True, False),
    ],
)
def test_what_is_asked_at_each_step_on_a_mac_whatever_was_said_of_the_program(
    monkeypatch, keys, asked, closes
):
    monkeypatch.setattr(base, "MAC", True)
    one = base.Target(path="/Finder.app", program="Finder", browser=False)
    assert (base.weighs("keys", {"keys": keys}, one) is not None) is asked
    assert (base.place("keys", {"keys": keys}, one) == "") is closes


# --- the bar and the light -----------------------------------------------------------------------

STANDS_IN = """
import json, sys
for line in sys.stdin:
    said = json.loads(line)
    if said.get("away"):
        print("away", flush=True)
    if said.get("words") == "stop":
        print("stop", flush=True)
    if "waiting" in said.get("words", ""):
        print("unshown keys OSError: no window", flush=True)
    if said.get("words") == "end":
        sys.exit(3)
"""


def test_the_bars_stop_reaches_the_helper_and_the_bar_is_away_for_a_picture(monkeypatch):
    monkeypatch.setattr(glow_macos, "command", lambda: [sys.executable, "-c", STANDS_IN])
    stopped = threading.Event()
    faults: list[tuple[str, bool]] = []
    light = glow_macos.Light(stopped.set, lambda *why: faults.append(why))
    light.show("", False)  # (nor is it started to show nothing)
    assert light._process is None
    with light.away():  # (not shown yet: nothing to wait for)
        assert not light._gone.is_set()
    light.show("KOLONİ is using Notes", True)
    process = light._process
    with light.away():
        assert light._gone.is_set()
    assert not stopped.is_set()
    light.show("stop", True)
    assert stopped.wait(scaled(10)) and light._process is process
    light.show("", False)  # (nothing shown: the stop keys are heard on)
    assert light._process is process and process.poll() is None and faults == []
    process.stdin.close()
    assert process.wait(scaled(10)) == 0
    light.show("again", True)
    light.waits(True)
    second = light._process
    light.show("end", True)
    assert second.wait(scaled(10)) == 3
    until(lambda: faults)
    # (once, however often it fails)
    assert faults == [("OSError: no window", True)]
    light.show("again", True)
    assert light._process is not second
    light._process.stdin.close()
    light._process.wait(scaled(10))


def test_a_bar_that_cannot_be_shown_is_told_and_one_that_ends_takes_the_keys(monkeypatch):
    said, timer = [], MagicMock()
    shown = SimpleNamespace(turn=MagicMock(side_effect=OSError("no\nwindow")), say=said.append)
    shown.key = None
    glow_macos.Shown.beat_once(shown, timer)
    assert said == ["unshown none OSError: no window"] and timer.invalidate.called
    monkeypatch.setattr(glow_macos, "command", lambda: [sys.executable, "-c", STANDS_IN])
    faults: list[tuple[str, bool]] = []
    light = glow_macos.Light(lambda: None, lambda *why: faults.append(why))
    light.show("end", True)
    until(lambda: faults)
    assert faults == [("what shows them ended, with exit code 3", False)]


def test_the_lights_strips_go_round_a_screen():
    places = [place for place, _angle in glow_macos.strips((100.0, 50.0, 800.0, 600.0))]
    assert sum(width * high for _l, _b, width, high in places) == 800 * 600 - (800 - 52) * 548


def test_the_bar_and_the_light_go_for_a_picture_and_come_back(monkeypatch):
    def rect(x, y, width, height):
        return SimpleNamespace(
            origin=SimpleNamespace(x=x, y=y), size=SimpleNamespace(width=width, height=height)
        )

    kit = MagicMock()
    screen = SimpleNamespace(
        frame=lambda: rect(0, 0, 800, 600), visibleFrame=lambda: rect(0, 60, 800, 500)
    )
    kit.NSScreen.screens.return_value = [screen]
    kit.NSTextField.labelWithString_.return_value.frame.return_value = rect(0, 0, 200, 16)
    kit.NSPanel.alloc.return_value.initWithContentRect_styleMask_backing_defer_ = MagicMock(
        side_effect=lambda *_: MagicMock()
    )
    monkeypatch.setattr(glow_macos, "stop_key", lambda _pressed: None)
    monkeypatch.setattr(glow_macos, "_classes", lambda *_: (MagicMock(), MagicMock()))
    said = []
    shown = glow_macos.Shown(kit, said.append)
    shown.asked = {"words": "KOLONİ is using Notes", "light": True, "away": False}
    shown.turn()
    lights, bar = shown.lights, shown.bar
    assert len(lights) == 4 and all(one.orderFrontRegardless.called for one in (*lights, bar))
    assert all(one.setIgnoresMouseEvents_.called for one in lights)
    assert not bar.setIgnoresMouseEvents_.called  # (its Stop is pressed)
    # (in the middle, under the menu bar; Stop at its right)
    kit.NSMakeRect.assert_called_with(201, 518, 398, 34)
    shown.stop.setFrameOrigin_.assert_called_with((228, 0))
    shown.asked = {**shown.asked, "away": True}
    shown.turn()
    shown.turn()
    assert said == ["away"] and all(one.orderOut_.call_count == 1 for one in (*lights, bar))
    shown.asked = {**shown.asked, "away": False, "light": False}
    shown.turn()
    assert shown.lights == [] and bar.orderFrontRegardless.call_count == 2
    shown.asked = {**shown.asked, "words": ""}
    shown.turn()
    assert bar.orderOut_.call_count == 2 and bar.orderFrontRegardless.call_count == 2


# --- a real Mac ----------------------------------------------------------------------------------

needs_a_mac = pytest.mark.skipif(
    not REAL, reason="needs a Mac nobody sits at (GitHub's, or KOLONI_REAL_DESKTOP=1)"
)

WINDOW = """
from AppKit import *
class Hears(NSObject):
    def pressed_(self, sender):
        window.setTitle_("KOLONI smoke window: " + field.stringValue())
    def windowWillClose_(self, note):
        app.terminate_(None)
app = NSApplication.sharedApplication()
app.setActivationPolicy_(0)
hears = Hears.alloc().init()
window = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
    NSMakeRect(200, 200, 420, 260), 1 | 2 | 4, 2, False)
window.setReleasedWhenClosed_(False)
window.setTitle_("KOLONI smoke window")
window.setDelegate_(hears)
field = NSTextField.alloc().initWithFrame_(NSMakeRect(20, 150, 380, 24))
button = NSButton.buttonWithTitle_target_action_("Finish", hears, "pressed:")
button.setFrame_(NSMakeRect(20, 60, 120, 32))
window.contentView().addSubview_(field)
window.contentView().addSubview_(button)
window.makeKeyAndOrderFront_(None)
NSTimer.scheduledTimerWithTimeInterval_repeats_block_(120, False, lambda _: app.terminate_(None))
app.run()
"""


@needs_a_mac
def test_the_users_keyboard_is_asked_where_its_characters_are():
    keys = macos_calls.layout()
    assert keys["a"] == (0, False) and keys["z"] == (6, False)  # (GitHub's is a US one)
    assert keys["1"] == (18, False) and keys["+"] == (24, True)


@needs_a_mac
def test_the_apps_are_listed_by_the_names_finder_shows():
    listed = dict(macos_calls.Mac().programs())
    assert listed["TextEdit"].endswith("/TextEdit.app") and "Terminal" in listed


@needs_a_mac
def test_the_permissions_are_asked_of_macos():
    assert macos.lacking() is not None


@needs_a_mac
def test_the_real_bar_and_light_come_go_away_for_a_picture_and_end():
    light = glow_macos.Light(lambda: None, lambda *_why: None)
    light.show("KOLONİ is using a test", True)
    with light.away():
        gone = light._gone.wait(scaled(10))
    process = light._process
    assert gone and process.poll() is None
    process.stdin.close()
    assert process.wait(scaled(10)) == 0


@needs_a_mac
def test_a_real_window_is_seen_read_written_into_pressed_and_closed(tmp_path):
    """The real helper process and a real window, through all of `macos_calls`."""
    script = tmp_path / "window.py"
    script.write_text(WINDOW, encoding="utf-8")
    shown = subprocess.Popen([sys.executable, str(script)])

    async def uses() -> None:
        events: list[dict] = []
        helper = Computer(events.append, 8790)

        async def found() -> dict | None:
            every = (await helper.call("windows"))["windows"]
            return next((one for one in every if shown.pid in [p for p, _ in one["line"]]), None)

        async def titled(words: str) -> None:
            now: dict = {}
            for _ in range(int(scaled(10))):
                now = await helper.call("target", window=number)
                if words in now["title"]:
                    return
                await asyncio.sleep(1)
            raise AssertionError(now)

        async def press(**what) -> str:
            step = {"button": "left", "double": False, "to": None}
            step |= {"element": None, "x": None, "y": None, **what}
            return (await helper.call("press", window=number, **step))["said"]

        try:
            window = None
            for _ in range(int(scaled(20))):
                if window := await found():
                    break
                assert shown.poll() is None, "the test's own window ended"
                await asyncio.sleep(1)
            assert window, "the test's window is not listed"
            number = window["window"]
            # (failed, not skipped: else nobody would see that a real window is tried nowhere)
            missing = (await helper.call("windows"))["missing"]
            assert not missing, f"a window is listed; not more: {' '.join(missing)}"
            assert "smoke window" in window["title"], window
            await helper.call("show", words="KOLONİ is using a test", light=True, way="behind")
            whole = await helper.call("look", window=None)
            assert whole["width"] > 400
            picture = await helper.call("look", window=number)
            assert picture["width"] >= 420
            lines = (await helper.call("read", window=number))["lines"]

            def numbered(kind: str) -> int:
                line = next((one for one in lines if f"] {kind}" in one), None)
                assert line, (kind, lines)
                return int(line[1 : line.index("]")])

            wrote = await helper.call(
                "type", window=number, element=numbered("text field"), text="çay"
            )
            assert "left alone" in wrote["said"]
            # (a point over the button: pressed through the program all the same)
            across = picture["width"] / 420
            finish = {"x": 80 * across, "y": picture["height"] - (60 + 16) * across}
            assert "what is at the point" in await press(**finish)
            await titled(": çay")
            # (the real mouse at the field's end, then the real keyboard)
            down = picture["height"] - (150 + 12) * across
            await press(x=390 * across, y=down)
            await helper.call("type", window=number, element=None, text="!")
            await helper.call("keys", window=number, keys="shift+1", times=1)
            assert "left alone" in await press(element=numbered('button "Finish"'))
            await titled(": çay!!")
            # (all of it chosen by a real drag, and written over at the pace of real letters)
            sentence = "Kahve 🙂 içelim mi, yoksa çay mı?"
            await press(x=390 * across, y=down, to=[5 * across, down])
            await helper.call("type", window=number, element=None, text=sentence)
            await press(element=numbered('button "Finish"'))
            await titled(f"window: {sentence}")
            # (kept in front from step to step, and KOLONİ's own input never taken for the user's)
            await helper.call("way", way="front")
            for _ in range(2):
                await helper.call("keys", window=number, keys="right", times=3)
                await asyncio.sleep(1)
            now = await found()
            assert now and "in front" in now["where"], now
            assert {"event": "touched"} not in events, events
            await helper.call("way", way="behind")
            await helper.call("window", window=number, action="move", place={"left": 60})
            await helper.call("window", window=number, action="close", place={})
        finally:
            await helper.close()

    try:
        asyncio.run(uses())
        end = time.monotonic() + scaled(20)
        while shown.poll() is None and time.monotonic() < end:
            time.sleep(0.1)
        assert shown.poll() == 0
    finally:
        shown.kill()
