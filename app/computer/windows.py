"""Using the computer on Windows: windows and the mouse and keyboard through Win32 (ctypes), what is
in a window through UI Automation (comtypes). A program works on behind the user's window where it
can: its buttons through the program itself, its picture drawn by itself. Where it cannot, the real
mouse or keyboard is borrowed once the user pauses, and given back.

Carried from Kovan (`desktop/win.rs`; AGPL-3.0, the same owner). Runs in the helper process alone
(`worker`): the elements and the pictures belong to its main thread.
"""

import contextlib
import ctypes
import importlib
import struct
import sys
import threading
import time
from collections.abc import Callable, Generator
from ctypes import wintypes as w
from dataclasses import dataclass
from typing import Any

from app.computer import base, start_menu
from app.computer.base import ComputerError, Picture, Stopped, Target

assert sys.platform == "win32"  # (a type checker for another system reads no further)

from app.computer.windows_calls import (  # noqa: E402
    EACH_WINDOW,
    GuiThread,
    Input,
    KeyInput,
    LastInput,
    MouseInput,
    ProcessEntry,
    ShellExecute,
    dwmapi,
    gdi32,
    kernel32,
    shell32,
    user32,
)
from app.computer.windows_pictures import (  # noqa: E402
    COPY,
    NOT_DRAWN,
    Frame,
    _black,
    _paint_window,
    _screen,
    _taken,
)

MOST_ELEMENTS = 350
MOST_TYPED = 400  # characters typed one by one while the user waits for their keyboard: 13 s
# s after each UTF-16 unit: Windows 11's Notepad garbled a sentence at 4 ms (3 of 3), not at 10 (1)
# or 15 (5).
PACE = 0.015
PAUSE = 2000  # ms the user has touched nothing
PAUSE_MOST = 300.0  # s waited for it
# ms the user has touched nothing, before a window comes to the front again after they took it back
AWAY = base.AWAY * 1000
TICK = 16  # ms, the steps of Windows' clock and of its time of the last input
STAMP_WITHIN = 0.04  # s KOLONİ's own input is given to show in Windows' time of the last input
LATE = 3.0  # s in which a program pressed may still bring its window to the front by itself

# Programs a line typed into runs as a command.
TERMINALS = frozenset(
    (
        *("cmd", "powershell", "pwsh", "powershell_ise", "windowsterminal", "openconsole"),
        *("conhost", "wsl", "bash", "mintty", "wezterm", "wezterm-gui", "alacritty", "putty"),
        *("kitty", "tabby", "conemu", "conemu64", "cmder", "hyper"),
    )
)
BROWSERS = frozenset(
    (
        *("chrome", "msedge", "firefox", "brave", "opera", "vivaldi", "chromium", "arc", "zen"),
        *("librewolf", "waterfox", "iexplore"),
    )
)
# (what most of them are built on: a browser under another file's name is one too, and so is a
# program made as a page, which has an address as well)
BROWSER_WINDOWS = frozenset(("Chrome_WidgetWin_1", "MozillaWindowClass"))
# Windows' own search and Start: what is typed there is opened by Enter.
LAUNCHERS = frozenset(("searchhost", "searchapp", "startmenuexperiencehost"))
# Windows' prompts for a password or an administrator's yes, and its lock screen.
PROMPTS = frozenset(("consent", "credentialuibroker", "logonui", "lockapp"))
# What starts programs for others: never the one that was opened (all the user has open stands below
# Explorer).
STARTERS = frozenset(
    (
        *("explorer", "applicationframehost", "runtimebroker", "sihost", "svchost", "dllhost"),
        *("backgroundtaskhost", "openwith"),
    )
)
COMES_WITHIN = 5.0  # s a program opened is given to show a window
# ...where it has one already. shortcut: not measured; longer if a second window is missed.
COMES_AGAIN = 1.5


# --- the windows -----------------------------------------------------------------------------


def _windows() -> list[int]:
    """Every window on the screen, the front one first (this process's own left out)."""
    found: list[int] = []

    @EACH_WINDOW
    def each(window: int, _more: int) -> bool:
        found.append(window)
        return True

    user32.EnumWindows(each, 0)
    own = kernel32.GetCurrentProcessId()
    return [
        one
        for one in found
        if user32.IsWindowVisible(one) and not _cloaked(one) and _pid(one)[0] != own
    ]


def _listed() -> list[int]:
    """Those a user would call one: with a title, and no tool window."""
    return [one for one in _windows() if not _style(one) & 0x80 and _title(one)]


def _cloaked(window: int) -> bool:
    value = w.DWORD()
    dwmapi.DwmGetWindowAttribute(window, 14, ctypes.byref(value), 4)  # DWMWA_CLOAKED
    return bool(value.value)


def _style(window: int) -> int:
    return user32.GetWindowLongW(window, -20) & 0xFFFFFFFF  # GWL_EXSTYLE


def _title(window: int) -> str:
    text = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(window, text, 512)
    return text.value


def _class(window: int) -> str:
    text = ctypes.create_unicode_buffer(128)
    user32.GetClassNameW(window, text, 128)
    return text.value


def _pid(window: int) -> tuple[int, int]:
    """The process and the thread a window is of."""
    pid = w.DWORD()
    thread = user32.GetWindowThreadProcessId(window, ctypes.byref(pid))
    return pid.value, thread


def _bounds(window: int) -> w.RECT:
    """Where a window is, without its shadow."""
    rect = w.RECT()
    size = ctypes.sizeof(rect)
    if (  # DWMWA_EXTENDED_FRAME_BOUNDS
        dwmapi.DwmGetWindowAttribute(window, 9, ctypes.byref(rect), size) != 0
        or rect.right <= rect.left
    ):
        user32.GetWindowRect(window, ctypes.byref(rect))
    return rect


def _found(window: int) -> int:
    if not user32.IsWindow(window) or user32.GetAncestor(window, 2) != window:  # GA_ROOT
        raise ComputerError(f"no window has the id {window}: call computer_windows again")
    if user32.IsHungAppWindow(window):
        raise ComputerError("that window does not answer: its program hangs")
    return window


def _short(text: str, most: int) -> str:
    line = " ".join(text.split())
    return line if len(line) <= most else f"{line[:most]}…"


# --- the processes ---------------------------------------------------------------------------


def _parents() -> dict[int, int]:
    """Each process's parent, by its id."""
    found: dict[int, int] = {}
    entry = ProcessEntry(dwSize=ctypes.sizeof(ProcessEntry))
    listed = kernel32.CreateToolhelp32Snapshot(2, 0)  # TH32CS_SNAPPROCESS
    try:
        more = kernel32.Process32FirstW(listed, ctypes.byref(entry))
        while more:
            found[entry.th32ProcessID] = entry.th32ParentProcessID
            more = kernel32.Process32NextW(listed, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(listed)
    return found


def _process(pid: int) -> tuple[str, int]:
    """A process's program file and when it started; ("", 0) for one that cannot be opened."""
    handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return "", 0
    try:
        path, length = ctypes.create_unicode_buffer(1024), w.DWORD(1024)
        kernel32.QueryFullProcessImageNameW(handle, 0, path, ctypes.byref(length))
        return path.value, _started(handle)
    finally:
        kernel32.CloseHandle(handle)


def _app(pid: int) -> str:
    """The id the Start menu opens a Store app by, of its process; "" for any other program."""
    handle = kernel32.OpenProcess(0x1000, False, pid)
    if not handle:
        return ""
    try:
        name, length = ctypes.create_unicode_buffer(256), w.UINT(256)
        got = kernel32.GetApplicationUserModelId(handle, ctypes.byref(length), name)
        return "" if got else name.value
    finally:
        kernel32.CloseHandle(handle)


def _draws(window: int) -> int:
    """The process that draws in a window: a Store app's window is a frame's of Windows' own."""
    inner = user32.FindWindowExW(window, None, "Windows.UI.Core.CoreWindow", None)
    return _pid(inner or window)[0]


def _started(handle: int) -> int:
    times = [w.FILETIME() for _ in range(4)]
    if not kernel32.GetProcessTimes(handle, *(ctypes.byref(one) for one in times)):
        return 0
    return times[0].dwHighDateTime << 32 | times[0].dwLowDateTime


def _line(pid: int, parents: dict[int, int]) -> list[tuple[int, int]]:
    """A process and those above it, the nearest first, each with when it started - no further
    than a parent that ended: its number may be another's now (one that started later)."""
    line: list[tuple[int, int]] = []
    while pid and len(line) < 40 and pid not in (one[0] for one in line):
        started = _process(pid)[1]
        if not started or (line and started > line[-1][1]):
            break
        line.append((pid, started))
        pid = parents.get(pid, 0)
    return line


def _own(process: int, before: dict[int, int]) -> tuple[int, int] | None:
    """The process a program was opened as; None for one that ran `before` or starts others."""
    pid = kernel32.GetProcessId(process)
    stem = _process(pid)[0].rsplit("\\", 1)[-1].casefold().removesuffix(".exe")
    return None if pid in before or not stem or stem in STARTERS else (pid, _started(process))


def _is_its(window: int, app: str, process: int | None) -> bool:
    """Whether a window that was there is of the program opened, which hands itself to the one that
    runs: by its id in the Start menu, or by the file of what was started, once that ended."""
    pid = _draws(window)
    if "!" in app:
        return _app(pid).casefold() == app.casefold()
    path = _process(pid)[0].casefold()
    if app.startswith("{"):  # (a known folder's id, then the path in it)
        return path.endswith(app.partition("}")[2].casefold())
    if not process or not path or kernel32.WaitForSingleObject(process, 0):
        return False
    if path.rsplit("\\", 1)[-1].removesuffix(".exe") in STARTERS:  # (another folder's window)
        return False
    return path == _process(kernel32.GetProcessId(process))[0].casefold()


def _began(
    app: str, process: tuple[int, int] | None, came: list[Target], running: dict[int, int]
) -> tuple[int, int] | None:
    """The process a program was opened as, and which of the windows that came are its
    (`Target.opened`): by its id in the Start menu, or by the process Windows named. Where it named
    none, the only one that started since - a guess, so no window is `opened` by it."""
    if "!" in app:
        for one in came:
            one.opened = bool(one.line) and _app(one.line[0][0]).casefold() == app.casefold()
        its = (one.line[0] for one in came if one.opened)
        return next((line for line in its if line[0] not in running), None)
    if process:
        for one in came:
            one.opened = process in one.line
        return process
    new = {
        one.line[0]
        for one in came
        if one.line
        and one.line[0][0] not in running
        and one.program.casefold().removesuffix(".exe") not in STARTERS
    }
    return new.pop() if len(new) == 1 else None


# --- the user's mouse and keyboard -----------------------------------------------------------

VK = {
    "ctrl": 0x11,
    "shift": 0x10,
    "alt": 0x12,
    "meta": 0x5B,
    "enter": 0x0D,
    "esc": 0x1B,
    "tab": 0x09,
    "space": 0x20,
    "backspace": 0x08,
    "delete": 0x2E,
    "insert": 0x2D,
    "home": 0x24,
    "end": 0x23,
    "pageup": 0x21,
    "pagedown": 0x22,
    "left": 0x25,
    "up": 0x26,
    "right": 0x27,
    "down": 0x28,
    "menu": 0x5D,
    "plus": 0xBB,
    **{f"f{n}": 0x6F + n for n in range(1, 25)},
}
# Keys of the block beside the letters: without this flag they are the number pad's.
EXTENDED = frozenset(
    VK[one]
    for one in (
        *("delete", "insert", "home", "end", "pageup", "pagedown"),
        *("left", "up", "right", "down", "menu", "meta"),
    )
)
KEY_UP, UNICODE = 0x2, 0x4
BUTTONS = {"left": (0x2, 0x4), "right": (0x8, 0x10)}


def codes(keys: str) -> list[int]:
    """A combination as Windows' key codes, in the order they go down."""
    mods, key = base.combo(keys)
    found = [VK[one] for one in mods]
    if not key:
        return found
    if key in VK:
        return [*found, VK[key]]
    if key.isascii() and key.isalnum():
        return [*found, ord(key.upper())]
    code = user32.VkKeyScanW(key)
    if code == -1:
        raise ComputerError(f"the keyboard has no key for {key!r}: write it with computer_type")
    # (what the key takes on this keyboard: "@" is AltGr, which is ctrl+alt, and Q on a Turkish one)
    takes = [VK[one] for n, one in enumerate(("shift", "ctrl", "alt")) if code >> 8 & 1 << n]
    return [*found, *(one for one in takes if one not in found), code & 0xFF]


def _absolute(at: int, start: int, size: int) -> int:
    """A pixel as SendInput takes it, in 65536ths of all the screens together: its middle, so that
    Windows' rounding down lands on it."""
    return (2 * (at - start) + 1) * 65536 // (2 * size)


class Hands:
    """The real mouse and keyboard, and what of them is down now. With `stop` set nothing more goes
    down."""

    def __init__(self, stop: threading.Event) -> None:
        self.stop = stop
        self.down: list[Input] = []  # (what would let go of each)
        self._one = threading.Lock()  # (Stop comes on another thread, between any two lines)
        self._stamp: int | None = None  # Windows' time of the last input, as it was last read
        self._due = False  # KOLONİ's own last input has not been seen in it: the next change is it
        self._ours = 0  # when KOLONİ last sent any
        self._theirs = 0  # the last stamp KOLONİ did not cause

    def _heard(self) -> int:
        """The time of the last input, whoever's; one KOLONİ did not cause is kept as the user's."""
        last = LastInput(cbSize=ctypes.sizeof(LastInput))
        user32.GetLastInputInfo(ctypes.byref(last))
        if last.dwTime != self._stamp:
            if not self._due:
                self._theirs = last.dwTime
            self._stamp, self._due = last.dwTime, False
        return last.dwTime

    def send(self, *inputs: Input) -> None:
        """Its stamp is waited for, so that every other one is the user's. Two inputs in one TICK
        have one stamp: one tick between two sends is left free of KOLONİ's, where the user's
        shows.
        shortcut: that a stamp is there within STAMP_WITHIN is not measured; a later one passes for
        KOLONİ's only till the next send."""
        while (kernel32.GetTickCount() - self._ours) % 2**32 <= TICK:
            self._heard()
            time.sleep(0.001)
        same_tick = self._heard() == kernel32.GetTickCount()  # (the user's: seen already)
        sent = user32.SendInput(len(inputs), (Input * len(inputs))(*inputs), ctypes.sizeof(Input))
        self._due = bool(sent)
        self._heard()
        until = time.monotonic() + STAMP_WITHIN
        while self._due and not same_tick and time.monotonic() < until:
            time.sleep(0.001)
            self._heard()
        self._ours = kernel32.GetTickCount()
        self.clicked()  # (its own click is not the user's)
        if sent != len(inputs):
            raise ComputerError(
                "Windows blocked the input: the window may be of a program that runs as "
                "administrator, or the screen is locked"
            )

    def key(self, code: int, up: bool) -> Input:
        flags = (1 if code in EXTENDED else 0) | (KEY_UP if up else 0)
        scan = user32.MapVirtualKeyW(code, 0)
        return Input(type=1, ki=KeyInput(wVk=code, wScan=scan, dwFlags=flags))

    @staticmethod
    def mouse(flags: int, data: int = 0) -> Input:
        return Input(type=0, mi=MouseInput(dwFlags=flags, mouseData=data & 0xFFFFFFFF))

    @contextlib.contextmanager
    def held(self, down: list[Input], up: list[Input]) -> Generator[None]:
        """`down` pressed, and let go of whatever happens (`release`, from another thread too)."""
        try:
            with self._one:
                if self.stop.is_set():
                    raise Stopped("stopped")
                self.down = [*up]
                self.send(*down)
            yield
        finally:
            self.release()

    def release(self) -> None:
        with self._one:
            up, self.down = self.down, []
            if up:
                self.send(*up)

    def combination(self, keys: list[int]) -> None:
        up = [self.key(code, True) for code in reversed(keys)]
        with self.held([self.key(code, False) for code in keys], up):
            time.sleep(0.025)

    def letter(self, one: str) -> None:
        """(an emoji is two units or more: with no wait between them Notepad broke it)"""
        raw = one.encode("utf-16-le")
        for unit in struct.unpack(f"<{len(raw) // 2}H", raw):
            self.send(
                Input(type=1, ki=KeyInput(wScan=unit, dwFlags=UNICODE)),
                Input(type=1, ki=KeyInput(wScan=unit, dwFlags=UNICODE | KEY_UP)),
            )
            time.sleep(PACE)

    def move(self, x: int, y: int) -> None:
        self.send(self.moved(x, y))

    def moved(self, x: int, y: int) -> Input:
        """The mouse moved as a hand moves it. (Put there by SetCursorPos, with an empty move after
        it, Windows 11's Paint drew nothing of a drag, 0 of 3; so 3 of 3.) Sent in one call with a
        button, the user's own hand on the mouse does not come between the two."""
        left, top, width, height = _screen()
        moved = self.mouse(0xC001)  # MOUSEEVENTF_MOVE | ABSOLUTE | VIRTUALDESK
        moved.mi.dx, moved.mi.dy = _absolute(x, left, width), _absolute(y, top, height)
        return moved

    def idle(self) -> int:
        """How long the user has touched neither, in ms."""
        self._heard()
        return (kernel32.GetTickCount() - self._theirs) % 2**32

    @staticmethod
    def clicked() -> bool:
        """Whether a mouse button is down, or was since this was last asked."""
        return any([user32.GetAsyncKeyState(one) & 0x8001 for one in (0x01, 0x02)])

    @staticmethod
    def pressed() -> bool:
        """Whether the user holds a button or a modifier down."""
        held = (0x01, 0x02, VK["ctrl"], VK["shift"], VK["alt"])
        return any(user32.GetAsyncKeyState(one) < 0 for one in held)


# --- UI Automation ---------------------------------------------------------------------------

KINDS = {
    50000: "button",
    50002: "check box",
    50003: "combo box",
    50004: "text field",
    50005: "link",
    50006: "image",
    50007: "list item",
    50008: "list",
    50010: "menu bar",
    50011: "menu item",
    50013: "radio button",
    50015: "slider",
    50019: "tab",
    50020: "text",
    50024: "tree item",
    50026: "group",
    50029: "row",
    50030: "document",
    50031: "button",
    50033: "pane",
    50037: "title bar",
}
# What a press on it, or on its own words, does whole: pressed through the program. Not a button of
# two halves (50031), nor a row of a list, which may hold buttons that say no such thing.
WHOLE = frozenset((50000, 50002, 50005, 50011, 50013, 50019))
LAYOUT = frozenset((50006, 50020, 50025, 50026, 50027, 50033, 50038))  # (with no name: left out)
NAME, KIND, BOUNDS, FOCUSED, ENABLED, CONTROL, PASSWORD, OFFSCREEN, VALUE = (
    *(30005, 30003, 30001, 30008, 30010, 30016, 30019, 30022, 30045),
)
CHILDREN, DESCENDANTS = 2, 4
BUSY = 0x80131505  # UIA_E_TIMEOUT
NO_READING = (
    "it cannot read what is in a window, nor press by an element's number: {why}. Look at the "
    "window, and press a point of the picture"
)


class Reader:
    """UI Automation: the elements of a window."""

    def __init__(self) -> None:
        self.why = ""
        self.uia: Any = None
        self.one: Any = None
        try:
            setattr(sys, "coinit_flags", 0)  # noqa: B010  (comtypes reads it: no message loop here)
            client: Any = importlib.import_module("comtypes.client")
            client.GetModule("UIAutomationCore.dll")
            self.uia = importlib.import_module("comtypes.gen.UIAutomationClient")
            self.one = client.CreateObject(
                "{ff48dba4-60ef-4201-aa87-54103eef594e}", interface=self.uia.IUIAutomation
            )
        except ImportError:
            self.why = "the Python package comtypes is not installed beside KOLONİ"
        except Exception as exc:  # (COM's own refusals)
            self.why = f"Windows' UI Automation did not start ({exc})"

    def ready(self) -> Any:
        if self.one is None:
            raise ComputerError(NO_READING.format(why=self.why))
        return self.one

    def all(self, window: int) -> list[Any]:
        """What is shown in a window, in one go, what is asked of each read with it."""
        one = self.ready()
        cache = one.CreateCacheRequest()
        for number in (NAME, KIND, BOUNDS, FOCUSED, ENABLED, PASSWORD, VALUE):
            cache.AddProperty(number)
        shown = one.CreateAndCondition(
            one.CreatePropertyCondition(OFFSCREEN, False),
            one.CreatePropertyCondition(CONTROL, True),
        )
        found = one.ElementFromHandle(window).FindAllBuildCache(DESCENDANTS, shown, cache)
        return [found.GetElement(n) for n in range(found.Length)] if found else []

    def about(self, item: Any) -> dict:
        """An element as it is now: its kind, its name, whether it holds a password."""
        return {
            "kind": KINDS.get(item.CurrentControlType, "item"),
            "name": _short(item.CurrentName or "", 120),
            "password": bool(item.CurrentIsPassword),
            "item": item,
        }

    def runs_a_line(self, item: Any) -> bool:
        """Whether a field of Explorer's is its address bar, whose line runs: none in a list (a
        file's new name) and none of its search. One that cannot be told counts as it.
        shortcut: read by the elements above it and their ids, as measured on Windows 11 (the
        address bar in PART_AutoSuggestBox, the search in FileExplorerSearchBox, a rename in its
        list item); look at them again where another Windows is seen to differ."""
        with contextlib.suppress(Exception):
            walker = self.one.ControlViewWalker
            for _ in range(12):
                if not item or item.CurrentControlType in (50007, 50008, 50024):  # (list, tree)
                    return not item
                if "search" in f"{item.CurrentAutomationId} {item.CurrentClassName}".casefold():
                    return False
                item = walker.GetParentElement(item)
        return True

    def outside(self, item: Any) -> bool:
        """Whether an element of a browser's is in none of its pages, and is no field (the address
        bar). shortcut: by the elements above it, from their documentation, not measured; one that
        cannot be told counts as the page's."""
        with contextlib.suppress(Exception):
            walker = self.one.ControlViewWalker
            if not item or item.CurrentControlType == 50004:
                return False
            for _ in range(200):
                if item.CurrentControlType == 50030:  # (a document)
                    return False
                if not (item := walker.GetParentElement(item)):
                    return True
        return False

    def address(self, window: int) -> str:
        """The address of the page a browser's window shows, "" where it could not be read.
        shortcut: a browser gives its page's address as the value of the document, else of its first
        field, the address bar - from their documentation, not measured in each."""
        if self.one is None or user32.IsHungAppWindow(window) or user32.IsIconic(window):
            return ""
        with contextlib.suppress(Exception):
            top = self.one.ElementFromHandle(window)
            for kind in (50030, 50004):  # (a document, a text field)
                found = top.FindFirst(DESCENDANTS, self.one.CreatePropertyCondition(KIND, kind))
                value = found.GetCurrentPropertyValue(VALUE) if found else ""
                if isinstance(value, str) and value.strip():
                    return value.strip()[:2000]
        return ""

    def at(self, window: int, x: int, y: int) -> dict:
        """The innermost element with a name at a point of a window, covered or not; of a button's
        own words the button (`whole`: a press there does what a press of it does)."""
        if self.one is None:
            return {}
        every, item, named = self.one.CreateTrueCondition(), None, {}
        with contextlib.suppress(Exception):  # (one that goes as it is read: what is known so far)
            item = self.one.ElementFromHandle(window)
            for _ in range(40):
                parts = item.FindAll(CHILDREN, every)
                item = next(
                    (
                        part
                        for part in (parts.GetElement(n) for n in range(parts.Length))
                        if (r := part.CurrentBoundingRectangle).left <= x < r.right
                        and r.top <= y < r.bottom
                    ),
                    None,
                )
                if item is None:
                    break
                about = self.about(item)
                kind = item.CurrentControlType
                if named.get("whole") and kind in LAYOUT:
                    continue
                if about["name"] or about["password"]:
                    named = {**about, "whole": kind in WHOLE}
        return named

    def focused(self, window: int, thread: int) -> dict:
        """What has the keyboard in a window; {} where that is not known (of a window behind, only
        a classic control's is)."""
        if self.one is None:
            return {}
        with contextlib.suppress(Exception):
            if user32.GetForegroundWindow() == window:
                return self.about(self.one.GetFocusedElement())
            info = GuiThread(cbSize=ctypes.sizeof(GuiThread))
            user32.GetGUIThreadInfo(thread, ctypes.byref(info))
            if info.hwndFocus and info.hwndFocus != window:
                return self.about(self.one.ElementFromHandle(info.hwndFocus))
        return {}

    def pressed(self, item: Any) -> bool:
        """An element pressed through its own program, the mouse left alone; False for one that
        offers no such way. A button that opens a dialog may answer only once that closes: it is
        not waited for."""
        uia = self.uia
        patient = None
        with contextlib.suppress(Exception):
            patient = self.one.QueryInterface(uia.IUIAutomation2)
        before = patient.TransactionTimeout if patient else 0
        if patient:
            patient.TransactionTimeout = 3000
        try:
            for number, kind, does in (
                (10000, uia.IUIAutomationInvokePattern, lambda one: one.Invoke()),
                (10015, uia.IUIAutomationTogglePattern, lambda one: one.Toggle()),
                (10010, uia.IUIAutomationSelectionItemPattern, lambda one: one.Select()),
                (10005, uia.IUIAutomationExpandCollapsePattern, _opened_or_closed),
            ):
                if way := item.GetCurrentPattern(number):
                    try:
                        does(way.QueryInterface(kind))
                    except Exception as exc:
                        if getattr(exc, "hresult", 0) & 0xFFFFFFFF != BUSY:
                            raise ComputerError(f"it could not be pressed: {exc}") from None
                    return True
            return False
        finally:
            if patient:
                patient.TransactionTimeout = before

    def written(self, item: Any, text: str) -> bool:
        """A field given `text` through its own program; False where it takes none so."""
        with contextlib.suppress(Exception):
            if way := item.GetCurrentPattern(10002):
                way.QueryInterface(self.uia.IUIAutomationValuePattern).SetValue(text)
                return True
        return False


def _opened_or_closed(one: Any) -> None:
    if one.CurrentExpandCollapseState == 1:  # expanded
        one.Collapse()
    else:
        one.Expand()


# --- the module's own ------------------------------------------------------------------------


@dataclass
class Held:
    """A window kept in front between steps, and what to give back."""

    window: int
    front: int | None  # the user's window
    mouse: w.POINT
    since: float


class Windows(base.Backend):
    """`base.Backend` on Windows."""

    def __init__(self, tell: Callable[[dict], None]):
        # (points are real pixels, on a screen scaled to 150 % too)
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        self.tell = tell
        self.stop = threading.Event()
        self.again: Callable[[], object] = lambda: None
        self.onward: Callable[..., object] = lambda _window: None
        self.reader = Reader()
        self.hands = Hands(self.stop)
        self.elements: dict[int, list[Any]] = {}
        self.frames: dict[int | None, Frame] = {}
        self.light: Any = None
        self.way = "behind"
        self.held: Held | None = None
        self.took = False  # the user took the front back: it is theirs till they are away
        # What a press may still bring to the front: the user's window, the one pressed in, when.
        self.late: tuple[int | None, int, float] | None = None
        # What the Start menu has under a name, as the judge was told it (`named`).
        self.menu: dict[str, tuple[list[str], list[str]]] = {}
        self.last: Any = None  # the element last pressed through its program
        self.above = {pid for pid, _ in _line(kernel32.GetCurrentProcessId(), _parents())}

    def missing(self) -> list[str]:
        return [NO_READING.format(why=self.reader.why)] if self.reader.why else []

    # --- looking ---------------------------------------------------------------------------

    def windows(self) -> list[tuple[Target, str]]:
        parents, front = _parents(), user32.GetForegroundWindow()
        listed = []
        for one in _listed():
            rect = _bounds(one)
            place = f"{rect.left},{rect.top} {rect.right - rect.left}x{rect.bottom - rect.top}"
            where = "minimized" if user32.IsIconic(one) else place
            listed.append(
                (self._target(one, parents), where + (", in front" if one == front else ""))
            )
        return listed

    def beside(self, process: int) -> list[int]:
        return [one for one in _listed() if _draws(one) == process]

    def _target(self, window: int, parents: dict[int, int] | None = None) -> Target:
        """A window, with nothing of what is in it."""
        pid = _draws(window)
        path = _process(pid)[0]
        name = path.rsplit("\\", 1)[-1]
        stem, kind = name.casefold().removesuffix(".exe"), _class(window)
        terminal = stem in TERMINALS or kind == "ConsoleWindowClass"
        browser = stem in BROWSERS or kind in BROWSER_WINDOWS
        return Target(
            window=window,
            title=_short(_title(window), 200),
            # (one that cannot be opened runs as administrator, or is the system's: `base.never`)
            program=name or "a program run as administrator",
            path=path,
            line=_line(pid, _parents() if parents is None else parents),
            # shortcut: a terminal inside a program (an editor's) is not known for one: Enter there
            # is the judge's in a program of the user's, nobody's in one the chat opened; ask UI
            # Automation what has the keyboard if one is seen misused.
            shell=terminal or stem in LAUNCHERS or (stem == "explorer" and kind == "#32770"),
            system=stem in PROMPTS,
            browser=browser,
            address=self.reader.address(window) if browser else "",
            # (a Windows Terminal that took KOLONİ's console over is not above it: it is known by
            # the title KOLONİ gives its console, `app.main.name_window`)
            # (an editor whose terminal it was started in is; Explorer, which starts what is
            # started from the desktop, is not)
            hosts_koloni=pid in self.above and stem != "explorer",
        )

    def target(
        self,
        window: int | None,
        element: int | None = None,
        x: float | None = None,
        y: float | None = None,
    ) -> Target:
        assert window is not None
        one = self._target(_found(window))
        one.front = user32.GetForegroundWindow() == window
        if element is not None:
            about = self._about(window, element)
        elif x is not None and y is not None:
            about = self.reader.at(window, *self._frame(window).point(x, y))
            about.pop("whole", None)
        else:
            about = self.reader.focused(window, _pid(window)[1])
        item = about.pop("item", None)
        for key, value in about.items():
            setattr(one, key, value)
        # (a line in Explorer's address bar runs, as one in a Run box does)
        if one.program.casefold() == "explorer.exe" and one.kind in ("text field", "combo box"):
            one.shell = one.shell or self.reader.runs_a_line(item)
        one.outside = one.browser and self.reader.outside(item)
        return one

    def _item(self, window: int, element: int) -> Any:
        known = self.elements.get(window, [])
        if not 1 <= element <= len(known):
            raise ComputerError("there is no such element: call computer_read on the window again")
        return known[element - 1]

    def _about(self, window: int, element: int) -> dict:
        item = self._item(window, element)
        try:
            about = self.reader.about(item)
        except Exception:
            raise ComputerError(
                "that element is gone: call computer_read on the window again"
            ) from None
        was = _short(item.CachedName or "", 120)
        if about["name"] != was and about["kind"] in ("button", "menu item", "link"):
            raise ComputerError(
                f"element {element} is not the one it was: call computer_read on the window again",
                f'it was "{was}" and is "{about["name"]}" now',
            )
        return about

    def _frame(self, window: int | None) -> Frame:
        if (frame := self.frames.get(window)) is None:
            raise ComputerError("a point is one of a picture: call computer_look on the window")
        now = self._place(window)
        if (frame.left, frame.top, frame.width, frame.height) != (
            *(now.left, now.top, now.width, now.height),
        ):
            raise ComputerError("it was moved since the last picture of it: call computer_look")
        return frame

    def look(
        self, window: int | None, part: list[float] | None, hide: Callable[[Target], bool]
    ) -> Picture:
        self._late_back()
        frame = self._place(window)
        if part is not None:
            whole = self._frame(window)
            left, top = whole.point(part[0], part[1])
            right = min(left + int(part[2] * whole.scale_x), frame.left + frame.width)
            bottom = min(top + int(part[3] * whole.scale_y), frame.top + frame.height)
            if right - left < 8 or bottom - top < 8:
                raise ComputerError("that part is too small, or not in the picture any more")
            frame = Frame(left, top, right - left, bottom - top)
        if window is None:
            shown, _ = _taken(frame, lambda dc: self._paint_screen(dc, frame, hide))
        else:
            shown, plain = _taken(frame, lambda dc: _paint_window(dc, window, frame))
            if plain:  # (one just opened may not be drawn yet)
                self._nap(0.3)
                shown, plain = _taken(frame, lambda dc: _paint_window(dc, window, frame))
            if plain and user32.GetForegroundWindow() == window:
                # (it did not draw itself: in front, the screen shows it)
                shown, plain = _taken(frame, lambda dc: self._paint_screen(dc, frame, hide))
            if plain:
                shown.note = NOT_DRAWN
        if part is None:
            frame.scale_x = frame.width / shown.width
            frame.scale_y = frame.height / shown.height
            self.frames[window] = frame
        return shown

    @staticmethod
    def _place(window: int | None) -> Frame:
        left, top, width, height = _screen()
        if window is None:
            return Frame(left, top, width, height)
        if user32.IsIconic(window):
            raise ComputerError("that window is minimized: restore it first (computer_window)")
        rect = _bounds(window)
        right, bottom = min(rect.right, left + width), min(rect.bottom, top + height)
        left, top = max(rect.left, left), max(rect.top, top)
        if right <= left or bottom <= top:
            raise ComputerError("nothing of that window is on the screen: move it first")
        return Frame(left, top, right - left, bottom - top)

    def _paint_screen(self, dc: int, frame: Frame, hide: Callable[[Target], bool]) -> None:
        """The screen as it is, black where a window no agent looks at shows."""
        screen = user32.GetDC(None)
        done = gdi32.BitBlt(
            *(dc, 0, 0, frame.width, frame.height),
            *(screen, frame.left, frame.top, COPY | 0x40000000),  # CAPTUREBLT
        )
        user32.ReleaseDC(None, screen)
        if not done:
            raise ComputerError(
                "the screen cannot be read now: is it locked, or does Windows ask for a yes?"
            )
        parents, over = _parents(), []
        for window in _windows():
            if user32.IsIconic(window):
                continue
            rect = _bounds(window)
            area = (
                *(rect.left - frame.left, rect.top - frame.top),
                *(rect.right - frame.left, rect.bottom - frame.top),
            )
            if hide(self._target(window, parents)):
                _black(dc, area, over)
            elif not _style(window) & 0x80000:  # (WS_EX_LAYERED: what is behind may show through)
                over.append(area)

    def find(self, window: int, element: int | None, name: str | None) -> int:
        known = self.elements.setdefault(window, [])
        was = None if element is None else self._item(window, element)
        wanted = _short((was.CachedName if was else name) or "", 160).casefold()
        found = [
            one
            for one in self.reader.all(window)
            if _short(one.CachedName or "", 160).casefold() == wanted
            and (was is None or one.CachedControlType == was.CachedControlType)
        ]
        if was is None:  # (a button's own words are a text of the same name)
            found = [one for one in found if one.CachedControlType not in LAYOUT] or found
        if len(found) != 1:
            raise ComputerError(
                f"{len(found) or 'no'} elements there have that name: call computer_read, and give "
                "the number"
            )
        if element is not None:
            known[element - 1] = found[0]
            return element
        known.append(found[0])
        return len(known)

    def read(self, window: int) -> list[str]:
        self._late_back()
        self.elements[window] = kept = []
        lines, more = [], 0
        try:
            found = self.reader.all(window)
        except ComputerError:
            raise
        except Exception as exc:
            raise ComputerError(f"that window cannot be read ({exc}): look at it") from None
        for item in found:
            if self.stop.is_set():
                raise Stopped("stopped")
            line = _element_line(item)
            if line is None:
                continue
            if len(kept) >= MOST_ELEMENTS:
                more += 1
                continue
            kept.append(item)
            lines.append(f"[{len(kept)}] {line}")
        if not lines:
            lines.append("nothing in it can be read: look at it")
        return [*lines, f"… and {more} more, not listed"] if more else lines

    # --- acting ----------------------------------------------------------------------------

    def _nap(self, seconds: float) -> None:
        if self.stop.wait(seconds):
            raise Stopped("stopped")

    def _pause(self) -> None:
        """Till the user has touched neither mouse nor keyboard for a moment; the bar and the chat
        say that it is waited for."""
        since, told = time.monotonic(), 0.0
        try:
            while self.hands.idle() < PAUSE or self.hands.pressed():
                now = time.monotonic()
                if now - since > PAUSE_MOST:
                    raise ComputerError(
                        "the user kept using the mouse and keyboard: press by an element's number "
                        "(computer_read), which needs neither, or say what is left to do"
                    )
                if now - told > 10:
                    told = now
                    self._waits(True)
                self._nap(0.1)
        finally:
            if told:
                self._waits(False)

    def _waits(self, on: bool) -> None:
        self.tell({"event": "waiting" if on else "resumed"})
        if self.light is not None:
            self.light.waits(on)

    @contextlib.contextmanager
    def _borrowed(self, window: int) -> Generator[None]:
        """The real mouse and keyboard, with that window in front: once the user pauses, what is
        aimed at looked at again, and all of it given back after - or, where windows are worked in
        in front (`leads`), kept there."""
        if self.way == "call" and self.held is None:
            self._pause()
        if self._leads(window):
            try:
                self.again()
                yield
            finally:
                self.hands.release()
            return
        self._pause()
        mouse, front = w.POINT(), user32.GetForegroundWindow()
        user32.GetCursorPos(ctypes.byref(mouse))
        try:
            if not self._front(window):
                raise ComputerError(
                    "Windows did not let that window take the keyboard: press by an element's "
                    "number, or write into one (computer_read)"
                )
            self.again()
            yield
        finally:
            self.hands.release()
            self._back(front)
            if self.hands.idle() > 500:  # (else the user has the mouse already)
                user32.SetCursorPos(mouse.x, mouse.y)

    def leads(self, way: str) -> bool:
        if way == "behind":
            self._gives_back()
        elif not way:  # (the work is over: its window is left where it is)
            self.held = None
        self.way = way
        return way == "front" and (self.held is not None or self._free())

    def _free(self) -> bool:
        """Whether the front may be taken unasked: the user's hands rest."""
        needs = AWAY if self.took and self.way == "front" else PAUSE
        return self.hands.idle() >= needs and not self.hands.pressed()

    def _leads(self, window: int, front: int | None = None) -> bool:
        """The window brought to the front and kept there (`way`), the first time with what was in
        front before it (`front`, else what is now). False where it is worked in behind: so it is
        set, or the user is at the computer."""
        if self.way == "behind" or self._touched():
            return False
        if self.held is None:
            if not self._free():
                return False
            mouse = w.POINT()
            user32.GetCursorPos(ctypes.byref(mouse))
            was = front or user32.GetForegroundWindow()
            self.held = Held(window, was, mouse, time.monotonic())
        if not self._front(window):
            self._gives_back()
            return False
        self.held.window, self.took, self.late = window, False, None
        return True

    def _touched(self) -> bool:
        """Whether the user used the mouse or keyboard since a window is held in front: then it is
        given back at once."""
        held = self.held
        if held is None or self.hands.idle() >= (time.monotonic() - held.since) * 1000:
            return False
        self.took = True
        if self.hands.clicked() and self._under_mouse() == held.window:  # (they went there)
            self.held = None
            self.hands.release()
        else:
            self._gives_back()
        if self.way == "front":
            self.tell({"event": "touched"})
        return True

    @staticmethod
    def _under_mouse() -> int:
        mouse = w.POINT()
        user32.GetCursorPos(ctypes.byref(mouse))
        return user32.GetAncestor(user32.WindowFromPoint(mouse), 2)

    def _untouched(self) -> None:
        if self._touched():
            raise ComputerError(
                "stopped part of the way: the user took the mouse and keyboard back, and the front "
                "is theirs. Look before you go on"
            )

    def _gives_back(self) -> None:
        held, self.held = self.held, None
        if held is not None:
            self.hands.release()
            if user32.GetForegroundWindow() == held.window:
                self._back(held.front)
            else:  # (another window of that program's; one of the user's choice stays)
                self._behind_again(held.front, held.window)
            if self.hands.idle() > 500:  # (else the user has the mouse already)
                user32.SetCursorPos(held.mouse.x, held.mouse.y)

    def watched(self) -> bool:
        return not self._touched() and self.held is not None

    def idle(self) -> float:
        return self.hands.idle() / 1000

    def _pressed_in(self, front: int | None, window: int) -> None:
        """After a press through a program: where that brought it to the front, the user's window is
        there again - also where it comes a moment later (`_late_back`)."""
        if self.held is None:
            self._behind_again(front, window)
            self.late = (front, window, time.monotonic())

    def _late_back(self) -> None:
        if self.late is None:
            return
        front, window, since = self.late
        gone = time.monotonic() - since
        if gone > LATE or self.hands.idle() < gone * 1000:  # (the user may have gone there)
            self.late = None
        else:
            self._behind_again(front, window)

    def _front(self, window: int) -> bool:
        """The window brought to the front. Windows leaves that to whoever had the last input."""
        if user32.IsIconic(window):
            user32.ShowWindow(window, 9)  # SW_RESTORE
        mine = kernel32.GetCurrentThreadId()
        for attempt in range(3):
            front = user32.GetForegroundWindow()
            if front == window:
                return True
            theirs = _pid(front)[1] if front else 0
            joined = bool(theirs) and user32.AttachThreadInput(mine, theirs, True)
            try:
                if attempt == 1 and not self.stop.is_set():  # (an empty Alt is input enough)
                    self.hands.combination([VK["alt"]])
                user32.BringWindowToTop(window)
                user32.SetForegroundWindow(window)
            finally:
                if joined:
                    user32.AttachThreadInput(mine, theirs, False)
            time.sleep(0.12)
        return user32.GetForegroundWindow() == window

    def _back(self, front: int | None) -> None:
        """The window the user had in front, in front again."""
        if front and user32.IsWindow(front) and user32.GetForegroundWindow() != front:
            self._front(front)

    def _behind_again(self, front: int | None, worked: int) -> None:
        """Where a press brought its own program to the front, the user's window is again."""
        now = user32.GetForegroundWindow()
        if now and front and now != front and _pid(now)[0] == _pid(worked)[0] != _pid(front)[0]:
            self._back(front)

    def _still(self, window: int) -> None:
        """Only while the keyboard goes to that program."""
        if self.stop.is_set():
            raise Stopped("stopped")
        self._untouched()
        now = user32.GetForegroundWindow()
        if not now or _pid(now)[0] != _pid(window)[0]:
            raise ComputerError(
                "stopped part of the way: another window came to the front. Look before you go on"
            )
        if now != window:  # (another of that program's: a dialog, or a page of KOLONİ's)
            self.onward(now)

    def _goes_on(self, window: int) -> None:
        """After a key that may lead elsewhere (another tab, a dialog): what has the keyboard now is
        looked at again, once the program had a moment to go there.
        shortcut: one slower than that is seen at the next key alone."""
        self._nap(0.06)
        self._still(window)
        if user32.GetForegroundWindow() == window:  # (else `_still` has)
            self.onward(window)

    def _reach(self, window: int, x: int, y: int) -> None:
        """Only where a press at the point reaches that program. KOLONİ's own bar goes out of its
        way."""
        if self.light is not None:
            self.light.aside(x, y)
        top = user32.GetAncestor(user32.WindowFromPoint(w.POINT(x, y)), 2)
        if not top or (top != window and _pid(top)[0] != _pid(window)[0]):
            raise ComputerError(
                "another window covers that point: move one of them, or press by an element's "
                "number (computer_read)"
            )
        if top != window:
            self.onward(top, self.reader.at(top, x, y).get("kind", ""))

    def _middle(self, window: int, element: int) -> tuple[int, int]:
        rect = self._item(window, element).CurrentBoundingRectangle
        if rect.right <= rect.left or rect.bottom <= rect.top:
            raise ComputerError("that element is not on the screen: scroll to it first")
        return (rect.left + rect.right) // 2, (rect.top + rect.bottom) // 2

    def press(
        self,
        window: int,
        element: int | None,
        x: float | None,
        y: float | None,
        button: str,
        double: bool,
        to: list[float] | None,
    ) -> str:
        point = None
        if element is None:
            assert x is not None and y is not None
            point = self._frame(window).point(x, y)
        if button == "left" and not double and not to:
            what = f"element {element}" if element is not None else "what is at the point"
            item = self._whole(window, *point) if point else self._item(window, element or 0)
            if self.way == "front":
                self._leads(window)
            front = user32.GetForegroundWindow()
            pressed = False
            try:
                pressed = item is not None and self.reader.pressed(item)
            except ComputerError:
                if element is not None:  # (at a point the mouse may still do it)
                    raise
            if pressed:
                self.last = item
                self._nap(0.15)
                self._pressed_in(front, window)
                return f"pressed {what}, the user's mouse left alone"
        at = point or self._middle(window, element or 0)
        end = self._frame(window).point(*to) if to else None
        with self._borrowed(window):
            self._reach(window, *at)
            if end:
                self._reach(window, *end)
                self._dragged(at, end)
                return "dragged"
            self.hands.move(*at)
            self._nap(0.04)
            for _ in range(2 if double else 1):
                self._reach(window, *at)
                there = self.hands.moved(*at)
                down, up = (self.hands.mouse(one) for one in BUTTONS[button])
                with self.hands.held([there, down], [there, up]):
                    time.sleep(0.025)
                time.sleep(0.06)
            self._nap(0.12)
        what = f"element {element}" if element is not None else "the point"
        return f"{'double ' if double else ''}clicked {what} with the {button} button"

    def _whole(self, window: int, x: int, y: int) -> Any:
        """What a point of a window is pressed through instead of with the mouse; None for none, and
        for what was pressed so last: it may not have answered."""
        about = self.reader.at(window, x, y)
        item = about["item"] if about.get("whole") else None
        with contextlib.suppress(Exception):
            if item is not None and self.last is not None:
                same = self.reader.one.CompareElements(item, self.last)
                item = None if same else item
        return item

    def _dragged(self, at: tuple[int, int], end: tuple[int, int]) -> None:
        self.hands.move(*at)
        self._nap(0.06)
        down, up = (self.hands.mouse(one) for one in BUTTONS["left"])
        # (stopped on its way, Esc first: what is dragged is not dropped where the mouse is)
        esc = [self.hands.key(VK["esc"], False), self.hands.key(VK["esc"], True)]
        with self.hands.held([self.hands.moved(*at), down], [*esc, up]):
            for step in range(1, 21):
                self._nap(0.012)
                self._untouched()
                x, y = (a + (b - a) * step // 20 for a, b in zip(at, end, strict=True))
                self.hands.move(x, y)
            self._nap(0.06)
            if self.hands.down:
                self.hands.down = [self.hands.moved(*end), up]
        self._nap(0.12)

    def type(self, window: int, element: int | None, text: str) -> str:
        said = f"wrote {len(text)} characters"
        if element is not None:
            item = self._item(window, element)
            if self.way == "front":
                self._leads(window)
            front = user32.GetForegroundWindow()
            if self.reader.written(item, text):
                self._pressed_in(front, window)
                return f"{said} into element {element}, the user's keyboard left alone"
        if len(text) > MOST_TYPED:
            raise ComputerError(
                f"over {MOST_TYPED} characters are not typed one by one while the user waits for "
                "their keyboard: write into a field by its number, or into a file it opens"
            )
        with self._borrowed(window):
            if element is not None:
                try:
                    self._item(window, element).SetFocus()
                except Exception:
                    raise ComputerError("that element takes no text") from None
                self._nap(0.08)
                self._still(window)
                # (an old text box knows no ctrl+a)
                self.hands.combination(codes("ctrl+home"))
                self.hands.combination(codes("ctrl+shift+end"))
            moved = False
            for one in text.replace("\r\n", "\n"):
                self._goes_on(window) if moved else self._still(window)
                if moved := one in "\n\r\t":
                    self.hands.combination([VK["tab" if one == "\t" else "enter"]])
                    time.sleep(PACE)
                else:
                    self.hands.letter(one)
            self._nap(0.08)
        return said

    def keys(self, window: int, keys: str, times: int) -> str:
        pressed = codes(keys)
        with self._borrowed(window):
            for count in range(times):
                self._goes_on(window) if count else self._still(window)
                self.hands.combination(pressed)
            self._nap(0.1)
        return f"pressed {keys}{f' {times} times' if times > 1 else ''}"

    def scroll(self, window: int, x: float | None, y: float | None, dy: int) -> str:
        if x is not None and y is not None:
            at = self._frame(window).point(x, y)
        else:
            place = self._place(window)
            at = (place.left + place.width // 2, place.top + place.height // 2)
        with self._borrowed(window):
            self._reach(window, *at)
            self.hands.move(*at)
            for _ in range(abs(dy)):
                self._still(window)
                self.hands.send(self.hands.mouse(0x800, -120 if dy > 0 else 120))
                time.sleep(0.015)
            self._nap(0.15)
        return f"scrolled {'down' if dy > 0 else 'up'} {abs(dy)}"

    def window(self, window: int, action: str, place: dict[str, int]) -> str:
        front = user32.GetForegroundWindow()
        if action == "front":
            self._pause()
            self.took = False
            # (else shown to the user, once: the work goes on behind)
            if not (self._leads(window) if self.way == "front" else self._front(window)):
                raise ComputerError("Windows did not let that window come to the front")
            return "it is in front now"
        if self.way == "front" and action in ("maximize", "restore", "move"):
            self._leads(window)
            front = user32.GetForegroundWindow()
        if action == "close":
            user32.PostMessageW(window, 0x10, 0, 0)  # WM_CLOSE
        elif action == "move":
            if user32.IsZoomed(window) or user32.IsIconic(window):
                user32.ShowWindow(window, 4)
            now = _bounds(window)
            size = {"width": now.right - now.left, "height": now.bottom - now.top}
            want = {"left": now.left, "top": now.top, **size, **place}
            wide, high = max(want["width"], 50), max(want["height"], 50)
            if not user32.MoveWindow(window, want["left"], want["top"], wide, high, True):
                raise ComputerError("it could not be moved")
        else:  # (restored as the user's stays in front: SW_SHOWNOACTIVATE)
            user32.ShowWindow(window, {"minimize": 7, "maximize": 3, "restore": 4}[action])
        self._nap(0.25)
        self._pressed_in(front, window)
        gone = action == "close" and not user32.IsWindow(window)
        left = "it was asked to close: it may ask something first" if action == "close" else "done"
        return "closed" if gone else left

    def open(
        self, program: str, arguments: str, folder: str
    ) -> tuple[str, tuple[int, int] | None, list[Target]]:
        ids, others = self.menu.pop(program, None) or start_menu.found(program)
        # shortcut: whether arguments reach a program opened by its id is not measured
        app = ids[0] if ids and not arguments else ""
        also = ", ".join(others[:8])
        front, before, running = user32.GetForegroundWindow(), {*_listed()}, _parents()
        since = time.monotonic()
        asked = ShellExecute(
            cbSize=ctypes.sizeof(ShellExecute),
            fMask=0x40 | 0x100 | 0x400,  # its process kept, waited for, no box of Windows' own
            lpFile=f"{start_menu.APPS}\\{app}" if app else program,
            lpParameters=arguments or None,
            lpDirectory=folder,
            nShow=4,  # SW_SHOWNOACTIVATE
        )
        if not shell32.ShellExecuteExW(ctypes.byref(asked)):
            code = ctypes.get_last_error()
            why = start_menu.NOT_OPENED.get(code, f"Windows could not open it (code {code})")
            raise ComputerError(
                f"{program}: {why}" + ("; the Start menu has other names" if others else ""), also
            )
        process, came, had = None, [], []
        try:
            if asked.hProcess and "!" not in app:
                # (a Store app is started by Windows, which does not say as which process: `_app`)
                process = _own(asked.hProcess, running)
            while not came and time.monotonic() - since < (COMES_AGAIN if had else COMES_WITHIN):
                self._nap(0.2)
                came = [one for one in _listed() if one not in before]
                if not came and not had:
                    had = [one for one in before if _is_its(one, app, asked.hProcess)]
            self._nap(0.4)
            had = [one for one in _listed() if one in had][:1]  # (the one that is in front most)
            came = came or had
        finally:  # (some programs come to the front all the same; the user may have gone elsewhere)
            untouched = self.hands.idle() > (time.monotonic() - since) * 1000
            led = bool(came) and self.way == "front" and self._leads(came[0], front)
            if not led and (untouched or user32.GetForegroundWindow() in came):
                self._back(front)
            if asked.hProcess:
                kernel32.CloseHandle(asked.hProcess)
        said = f"Windows was asked to open {program}"
        if app and len(ids) > 1:
            said += f" (the first of {len(ids)} entries of that name in the Start menu)"
        said += f"\nThe Start menu also has: {also}" if others else ""
        shown = [self._target(one) for one in came if user32.IsWindow(one)]
        for one in shown:
            one.before = one.window in before
        return said, _began(app, process, shown, running), shown

    def named(self, program: str) -> list[str]:
        self.menu = {program: start_menu.found(program)}
        return self.menu[program][0]

    # --- the bar and the light ---------------------------------------------------------------

    def show(self, words: str, light: bool) -> None:
        if self.light is None:
            if not words:
                return
            from app.computer.glow_windows import Glow

            self.light = Glow(
                self._stopped, lambda why: self.tell({"event": "unshown", "why": why})
            )
        self.light.show(words, light)

    def _stopped(self) -> None:
        """Stop pressed: not a key more, whatever KOLONİ is at (it clears `stop` with its next
        call, which the agent it ends does not make)."""
        self.stop.set()
        self.release()
        self.tell({"event": "stop"})

    def forget(self) -> None:
        self.elements.clear()
        self.frames.clear()

    def release(self) -> None:
        with contextlib.suppress(ComputerError):
            self.hands.release()


def _element_line(item: Any) -> str | None:
    """An element as `read` lists it; None for one that is there for layout alone. A password
    field's text is not asked for."""
    kind, name = item.CachedControlType, item.CachedName or ""
    secret = bool(item.CachedIsPassword)
    value = "" if secret else item.GetCachedPropertyValue(VALUE)
    value = value if isinstance(value, str) else ""
    if not name.strip() and not value.strip() and not secret and kind in LAYOUT:
        return None
    line = f'{KINDS.get(kind, "item")} "{_short(name, 160)}"'
    if value.strip() and value != name:
        line += f' holds "{_short(value, 300)}"'
    if secret:
        line += ", a password field"
    if not item.CachedIsEnabled:
        line += ", disabled"
    if item.CachedHasKeyboardFocus:
        line += ", has the keyboard"
    return line


def make(tell: Callable[[dict], None]) -> Windows:
    """The computer, on this system."""
    return Windows(tell)
