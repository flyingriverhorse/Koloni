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
import zlib
from collections.abc import Callable, Generator
from ctypes import wintypes as w
from dataclasses import dataclass
from typing import Any

from app.computer import base, start_menu
from app.computer.base import ComputerError, Picture, Stopped, Target

assert sys.platform == "win32"  # (a type checker for another system reads no further)

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
dwmapi = ctypes.WinDLL("dwmapi")
shell32 = ctypes.WinDLL("shell32", use_last_error=True)


class MouseInput(ctypes.Structure):
    _fields_ = [
        ("dx", w.LONG),
        ("dy", w.LONG),
        ("mouseData", w.DWORD),
        ("dwFlags", w.DWORD),
        ("time", w.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class KeyInput(ctypes.Structure):
    _fields_ = [
        ("wVk", w.WORD),
        ("wScan", w.WORD),
        ("dwFlags", w.DWORD),
        ("time", w.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _Either(ctypes.Union):
    _fields_ = [("mi", MouseInput), ("ki", KeyInput)]


class Input(ctypes.Structure):
    """Windows' INPUT."""

    _anonymous_ = ("either",)
    _fields_ = [("type", w.DWORD), ("either", _Either)]


class LastInput(ctypes.Structure):
    _fields_ = [("cbSize", w.UINT), ("dwTime", w.DWORD)]


class GuiThread(ctypes.Structure):
    """Windows' GUITHREADINFO."""

    _fields_ = [
        ("cbSize", w.DWORD),
        ("flags", w.DWORD),
        ("hwndActive", w.HWND),
        ("hwndFocus", w.HWND),
        ("hwndCapture", w.HWND),
        ("hwndMenuOwner", w.HWND),
        ("hwndMoveSize", w.HWND),
        ("hwndCaret", w.HWND),
        ("rcCaret", w.RECT),
    ]


class BitmapInfo(ctypes.Structure):
    """Windows' BITMAPINFOHEADER, with room for the colours it may be followed by."""

    _fields_ = [
        ("biSize", w.DWORD),
        ("biWidth", w.LONG),
        ("biHeight", w.LONG),
        ("biPlanes", w.WORD),
        ("biBitCount", w.WORD),
        ("biCompression", w.DWORD),
        ("biSizeImage", w.DWORD),
        ("biXPelsPerMeter", w.LONG),
        ("biYPelsPerMeter", w.LONG),
        ("biClrUsed", w.DWORD),
        ("biClrImportant", w.DWORD),
        ("colours", w.DWORD * 3),
    ]


class ProcessEntry(ctypes.Structure):
    """Windows' PROCESSENTRY32W."""

    _fields_ = [
        ("dwSize", w.DWORD),
        ("cntUsage", w.DWORD),
        ("th32ProcessID", w.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", w.DWORD),
        ("cntThreads", w.DWORD),
        ("th32ParentProcessID", w.DWORD),
        ("pcPriClassBase", w.LONG),
        ("dwFlags", w.DWORD),
        ("szExeFile", w.WCHAR * 260),
    ]


class ShellExecute(ctypes.Structure):
    """Windows' SHELLEXECUTEINFOW."""

    _fields_ = [
        ("cbSize", w.DWORD),
        ("fMask", w.ULONG),
        ("hwnd", w.HWND),
        ("lpVerb", w.LPCWSTR),
        ("lpFile", w.LPCWSTR),
        ("lpParameters", w.LPCWSTR),
        ("lpDirectory", w.LPCWSTR),
        ("nShow", ctypes.c_int),
        ("hInstApp", w.HINSTANCE),
        ("lpIDList", ctypes.c_void_p),
        ("lpClass", w.LPCWSTR),
        ("hkeyClass", w.HKEY),
        ("dwHotKey", w.DWORD),
        ("hIcon", w.HANDLE),
        ("hProcess", w.HANDLE),
    ]


EACH_WINDOW = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
_RECT = ctypes.POINTER(w.RECT)
_INT = ctypes.c_int

# Every call that takes or gives a handle is told so: ctypes would cut one to 32 bits.
for _dll, _name, _gives, _takes in (
    (user32, "EnumWindows", w.BOOL, (EACH_WINDOW, w.LPARAM)),
    (user32, "FindWindowExW", w.HWND, (w.HWND, w.HWND, w.LPCWSTR, w.LPCWSTR)),
    (user32, "IsWindow", w.BOOL, (w.HWND,)),
    (user32, "IsWindowVisible", w.BOOL, (w.HWND,)),
    (user32, "IsIconic", w.BOOL, (w.HWND,)),
    (user32, "IsZoomed", w.BOOL, (w.HWND,)),
    (user32, "IsHungAppWindow", w.BOOL, (w.HWND,)),
    (user32, "GetWindowTextW", _INT, (w.HWND, w.LPWSTR, _INT)),
    (user32, "GetClassNameW", _INT, (w.HWND, w.LPWSTR, _INT)),
    (user32, "GetWindowLongW", w.LONG, (w.HWND, _INT)),
    (user32, "GetWindowRect", w.BOOL, (w.HWND, _RECT)),
    (user32, "GetWindowThreadProcessId", w.DWORD, (w.HWND, ctypes.POINTER(w.DWORD))),
    (user32, "GetGUIThreadInfo", w.BOOL, (w.DWORD, ctypes.POINTER(GuiThread))),
    (user32, "GetForegroundWindow", w.HWND, ()),
    (user32, "SetForegroundWindow", w.BOOL, (w.HWND,)),
    (user32, "BringWindowToTop", w.BOOL, (w.HWND,)),
    (user32, "AttachThreadInput", w.BOOL, (w.DWORD, w.DWORD, w.BOOL)),
    (user32, "ShowWindow", w.BOOL, (w.HWND, _INT)),
    (user32, "PostMessageW", w.BOOL, (w.HWND, w.UINT, w.WPARAM, w.LPARAM)),
    (user32, "MoveWindow", w.BOOL, (w.HWND, _INT, _INT, _INT, _INT, w.BOOL)),
    (user32, "GetAncestor", w.HWND, (w.HWND, w.UINT)),
    (user32, "WindowFromPoint", w.HWND, (w.POINT,)),
    (user32, "GetCursorPos", w.BOOL, (ctypes.POINTER(w.POINT),)),
    (user32, "SetCursorPos", w.BOOL, (_INT, _INT)),
    (user32, "GetSystemMetrics", _INT, (_INT,)),
    (user32, "GetDC", w.HDC, (w.HWND,)),
    (user32, "ReleaseDC", _INT, (w.HWND, w.HDC)),
    (user32, "PrintWindow", w.BOOL, (w.HWND, w.HDC, w.UINT)),
    (user32, "SendInput", w.UINT, (w.UINT, ctypes.POINTER(Input), _INT)),
    (user32, "MapVirtualKeyW", w.UINT, (w.UINT, w.UINT)),
    (user32, "VkKeyScanW", ctypes.c_short, (w.WCHAR,)),
    (user32, "GetAsyncKeyState", ctypes.c_short, (_INT,)),
    (user32, "GetLastInputInfo", w.BOOL, (ctypes.POINTER(LastInput),)),
    (user32, "SetProcessDpiAwarenessContext", w.BOOL, (ctypes.c_void_p,)),
    (gdi32, "CreateCompatibleDC", w.HDC, (w.HDC,)),
    (gdi32, "CreateCompatibleBitmap", w.HBITMAP, (w.HDC, _INT, _INT)),
    (gdi32, "SelectObject", w.HGDIOBJ, (w.HDC, w.HGDIOBJ)),
    (gdi32, "DeleteObject", w.BOOL, (w.HGDIOBJ,)),
    (gdi32, "DeleteDC", w.BOOL, (w.HDC,)),
    (gdi32, "BitBlt", w.BOOL, (w.HDC, _INT, _INT, _INT, _INT, w.HDC, _INT, _INT, w.DWORD)),
    (
        gdi32,
        "StretchBlt",
        w.BOOL,
        (w.HDC, _INT, _INT, _INT, _INT, w.HDC, _INT, _INT, _INT, _INT, w.DWORD),
    ),
    (gdi32, "SetStretchBltMode", _INT, (w.HDC, _INT)),
    (
        gdi32,
        "GetDIBits",
        _INT,
        (w.HDC, w.HBITMAP, w.UINT, w.UINT, ctypes.c_void_p, ctypes.POINTER(BitmapInfo), w.UINT),
    ),
    (gdi32, "CreateRectRgn", w.HRGN, (_INT, _INT, _INT, _INT)),
    (gdi32, "CombineRgn", _INT, (w.HRGN, w.HRGN, w.HRGN, _INT)),
    (gdi32, "FillRgn", w.BOOL, (w.HDC, w.HRGN, w.HBRUSH)),
    (gdi32, "GetStockObject", w.HGDIOBJ, (_INT,)),
    (dwmapi, "DwmGetWindowAttribute", w.LONG, (w.HWND, w.DWORD, ctypes.c_void_p, w.DWORD)),
    (kernel32, "OpenProcess", w.HANDLE, (w.DWORD, w.BOOL, w.DWORD)),
    (kernel32, "CloseHandle", w.BOOL, (w.HANDLE,)),
    (
        kernel32,
        "QueryFullProcessImageNameW",
        w.BOOL,
        (w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD)),
    ),
    (kernel32, "GetProcessTimes", w.BOOL, (w.HANDLE, *[ctypes.POINTER(w.FILETIME)] * 4)),
    (kernel32, "GetProcessId", w.DWORD, (w.HANDLE,)),
    (kernel32, "GetTickCount", w.DWORD, ()),
    (kernel32, "GetCurrentThreadId", w.DWORD, ()),
    (kernel32, "GetCurrentProcessId", w.DWORD, ()),
    (kernel32, "CreateToolhelp32Snapshot", w.HANDLE, (w.DWORD, w.DWORD)),
    (kernel32, "Process32FirstW", w.BOOL, (w.HANDLE, ctypes.POINTER(ProcessEntry))),
    (kernel32, "Process32NextW", w.BOOL, (w.HANDLE, ctypes.POINTER(ProcessEntry))),
    (shell32, "ShellExecuteExW", w.BOOL, (ctypes.POINTER(ShellExecute),)),
):
    _call = getattr(_dll, _name)
    _call.restype, _call.argtypes = _gives, _takes

MOST_EDGE = 1400  # a picture's longer side
MOST_ELEMENTS = 350
MOST_TYPED = 400  # characters typed one by one while the user waits for their keyboard: 11 s
# s after each UTF-16 unit: Windows 11's Notepad garbled a sentence at 4 ms (3 of 3), not at 10 (1)
# or 15 (5).
PACE = 0.015
PAUSE = 2000  # ms the user has touched nothing
PAUSE_MOST = 300.0  # s waited for it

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
        self._ours = 0  # when its own last input was: later input is the user's
        self._theirs = 0

    def send(self, *inputs: Input) -> None:
        sent = user32.SendInput(len(inputs), (Input * len(inputs))(*inputs), ctypes.sizeof(Input))
        self._ours = kernel32.GetTickCount() or 1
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
        last = LastInput(cbSize=ctypes.sizeof(LastInput))
        user32.GetLastInputInfo(ctypes.byref(last))
        since = (last.dwTime - self._ours + 2**31) % 2**32 - 2**31
        if not self._ours or since > 40:
            self._theirs = last.dwTime
        return (kernel32.GetTickCount() - self._theirs) % 2**32

    @staticmethod
    def pressed() -> bool:
        """Whether the user holds a button or a modifier down."""
        held = (0x01, 0x02, VK["ctrl"], VK["shift"], VK["alt"])
        return any(user32.GetAsyncKeyState(one) < 0 for one in held)


# --- pictures --------------------------------------------------------------------------------


@dataclass
class Frame:
    """Where on the screen a picture is of, and how many of its pixels one of the picture's is."""

    left: int
    top: int
    width: int
    height: int
    scale_x: float = 1.0
    scale_y: float = 1.0

    def point(self, x: float, y: float) -> tuple[int, int]:
        """A pixel of the picture as a point of the screen (its middle)."""
        if not (0 <= x < self.width / self.scale_x and 0 <= y < self.height / self.scale_y):
            raise ComputerError("that point is outside the last picture")
        return (
            self.left + int((x + 0.5) * self.scale_x),
            self.top + int((y + 0.5) * self.scale_y),
        )


def fitted(width: int, height: int) -> tuple[int, int]:
    """A picture's size with its longer side at most MOST_EDGE."""
    most = max(width, height)
    if most <= MOST_EDGE:
        return width, height
    return max(1, width * MOST_EDGE // most), max(1, height * MOST_EDGE // most)


def png(width: int, height: int, pixels: bytes) -> bytes:
    """Windows' pixels (blue, green, red, one unused; rows from the top) as a PNG."""
    rgb = bytearray(width * height * 3)
    rgb[0::3], rgb[1::3], rgb[2::3] = pixels[2::4], pixels[1::4], pixels[0::4]
    row = width * 3
    rows = b"".join(b"\0" + rgb[at : at + row] for at in range(0, len(rgb), row))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    head = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", head)
        + chunk(b"IDAT", zlib.compress(rows, 6))
        + chunk(b"IEND", b"")
    )


@contextlib.contextmanager
def _canvas(width: int, height: int) -> Generator[tuple[int, int, int]]:
    """A bitmap of that size to paint on: its device context, the bitmap, and what that context
    held before it (Windows reads a bitmap's pixels only once it is out of every context)."""
    screen = user32.GetDC(None)
    if not screen:
        raise ComputerError("the screen cannot be read now: is it locked?")
    memory = gdi32.CreateCompatibleDC(screen)
    bitmap = gdi32.CreateCompatibleBitmap(screen, width, height)
    user32.ReleaseDC(None, screen)
    before = gdi32.SelectObject(memory, bitmap)
    try:
        yield memory, bitmap, before
    finally:
        gdi32.SelectObject(memory, before)
        gdi32.DeleteObject(bitmap)
        gdi32.DeleteDC(memory)


def _pixels(memory: int, bitmap: int, width: int, height: int) -> bytes:
    about = BitmapInfo(biSize=40, biWidth=width, biHeight=-height, biPlanes=1, biBitCount=32)
    data = ctypes.create_string_buffer(width * height * 4)
    if not gdi32.GetDIBits(memory, bitmap, 0, height, data, ctypes.byref(about), 0):
        raise ComputerError("the picture could not be read")
    return data.raw


def _screen() -> tuple[int, int, int, int]:
    """All the screens as one: left, top, width, height."""
    left, top, width, height = (user32.GetSystemMetrics(one) for one in (76, 77, 78, 79))
    return left, top, width, height


COPY = 0x00CC0020  # SRCCOPY


NOT_DRAWN = (
    "it is one colour from end to end: the window is empty, or does not draw itself for a picture "
    "while it is behind others. Bring it to the front (computer_window) and look again"
)


def _taken(frame: Frame, paint: Callable[[int], None]) -> tuple[Picture, bool]:
    """What `paint` paints of `frame`, made to fit; and whether it is one colour from end to end."""
    width, height = fitted(frame.width, frame.height)
    with (
        _canvas(frame.width, frame.height) as (full, _, _),
        _canvas(width, height) as (out, bitmap, before),
    ):
        paint(full)
        gdi32.SetStretchBltMode(out, 4)  # HALFTONE
        gdi32.StretchBlt(out, 0, 0, width, height, full, 0, 0, frame.width, frame.height, COPY)
        gdi32.SelectObject(out, before)
        pixels = _pixels(out, bitmap, width, height)
    plain = pixels == pixels[:4] * (width * height)
    return Picture(png(width, height, pixels), width, height), plain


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
        """The innermost element with a name at a point of a window, covered or not."""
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
                if about["name"] or about["password"]:
                    named = about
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


class Windows:
    """`base.Backend` on Windows."""

    def __init__(self, tell: Callable[[dict], None]):
        # (points are real pixels, on a screen scaled to 150 % too)
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        self.tell = tell
        self.stop = threading.Event()
        self.again: Callable[[], object] = lambda: None
        self.onward: Callable[[int], object] = lambda _window: None
        self.reader = Reader()
        self.hands = Hands(self.stop)
        self.elements: dict[int, list[Any]] = {}
        self.frames: dict[int | None, Frame] = {}
        self.light: Any = None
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

    def _target(self, window: int, parents: dict[int, int] | None = None) -> Target:
        """A window, with nothing of what is in it."""
        pid = _pid(window)[0]
        # (a Store app's window is a frame's; the program is the one that draws in it)
        inner = user32.FindWindowExW(window, None, "Windows.UI.Core.CoreWindow", None)
        if inner:
            pid = _pid(inner)[0]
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

    def read(self, window: int) -> list[str]:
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
        aimed at looked at again, and all of it given back after."""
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
            self.onward(top)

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
        if element is not None and button == "left" and not double and not to:
            front = user32.GetForegroundWindow()
            if self.reader.pressed(self._item(window, element)):
                self._nap(0.15)
                self._behind_again(front, window)
                return f"pressed element {element}, the user's mouse left alone"
        if element is None:
            assert x is not None and y is not None
            at = self._frame(window).point(x, y)
        else:
            at = self._middle(window, element)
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

    def _dragged(self, at: tuple[int, int], end: tuple[int, int]) -> None:
        self.hands.move(*at)
        self._nap(0.06)
        down, up = (self.hands.mouse(one) for one in BUTTONS["left"])
        # (stopped on its way, Esc first: what is dragged is not dropped where the mouse is)
        esc = [self.hands.key(VK["esc"], False), self.hands.key(VK["esc"], True)]
        with self.hands.held([self.hands.moved(*at), down], [*esc, up]):
            for step in range(1, 21):
                self._nap(0.012)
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
            if self.reader.written(item, text):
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
            if not self._front(window):
                raise ComputerError("Windows did not let that window come to the front")
            return "it is in front now"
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
        self._behind_again(front, window)
        gone = action == "close" and not user32.IsWindow(window)
        left = "it was asked to close: it may ask something first" if action == "close" else "done"
        return "closed" if gone else left

    def open(
        self, program: str, arguments: str, folder: str
    ) -> tuple[str, tuple[int, int] | None, list[Target]]:
        app, others = start_menu.found(program)
        # shortcut: whether arguments reach a program opened by its id is not measured
        app = "" if arguments else app
        also = f"has: {', '.join(others[:8])}"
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
            why = {
                2: "Windows could not find it",
                3: "Windows could not find it",
                5: "access is denied",
                1155: "no program is set to open it",
                1223: "the user said no to Windows' own question",
            }.get(code, f"Windows could not open it (code {code})")
            raise ComputerError(
                f"{program}: {why}" + (f"; the Start menu {also}" if others else "")
            )
        process = None
        if asked.hProcess:
            # (a Store app is started by Windows, which does not say as which process)
            process = None if "!" in app else _own(asked.hProcess, running)
            kernel32.CloseHandle(asked.hProcess)
        came: list[int] = []
        try:
            while not came and time.monotonic() - since < COMES_WITHIN:
                self._nap(0.2)
                came = [one for one in _listed() if one not in before]
            self._nap(0.4)
        finally:  # (some programs come to the front all the same; the user may have gone elsewhere)
            untouched = self.hands.idle() > (time.monotonic() - since) * 1000
            if untouched or user32.GetForegroundWindow() in came:
                self._back(front)
        said = f"Windows was asked to open {program}"
        said += f" (the Start menu also {also})" if others else ""
        return said, process, [self._target(one) for one in came if user32.IsWindow(one)]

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


def _paint_window(dc: int, window: int, frame: Frame) -> None:
    """The window's own picture of itself, covered or not."""
    rect = w.RECT()
    user32.GetWindowRect(window, ctypes.byref(rect))
    width, height = rect.right - rect.left, rect.bottom - rect.top
    if width <= 0 or height <= 0:
        return
    with _canvas(width, height) as (whole, _, _):
        user32.PrintWindow(window, whole, 2)  # PW_RENDERFULLCONTENT: what the card draws too
        gdi32.BitBlt(
            *(dc, 0, 0, frame.width, frame.height),
            *(whole, frame.left - rect.left, frame.top - rect.top, COPY),
        )


def _black(dc: int, area: tuple[int, ...], over: list[tuple[int, ...]]) -> None:
    """An area painted black, but where a window in front of it (`over`) shows."""
    left = gdi32.CreateRectRgn(*area)
    for one in over:
        cut = gdi32.CreateRectRgn(*one)
        gdi32.CombineRgn(left, left, cut, 4)  # RGN_DIFF
        gdi32.DeleteObject(cut)
    gdi32.FillRgn(dc, left, gdi32.GetStockObject(4))  # BLACK_BRUSH
    gdi32.DeleteObject(left)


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
