"""What the user sees while an agent uses the computer, on Windows: a faint light at the edges of
the screens, and a bar at the top of the first with what is used and Stop. Clicks go through the
light; neither is in a picture KOLONİ takes. Ctrl+Shift+F9 is Stop too.

Carried from Kovan (`desktop/glow.rs`; AGPL-3.0, the same owner). On a thread of its own, till the
helper process ends.
"""

import ctypes
import math
import sys
import threading
import time
from collections.abc import Callable
from ctypes import wintypes as w

assert sys.platform == "win32"  # (a type checker for another system reads no further)

from app.computer.windows_calls import BitmapInfo, gdi32, kernel32, user32  # noqa: E402

COLOUR = (240, 178, 62)
MOST = 0.62  # how strong the light is at the very edge
THICK = 26  # pixels, on a screen that is not scaled
STOP = "Stop  (Ctrl+Shift+F9)"
WAITS = "waiting for you to pause"

LRESULT = ctypes.c_ssize_t
WINDOW_PROC = ctypes.WINFUNCTYPE(LRESULT, w.HWND, w.UINT, w.WPARAM, w.LPARAM)  # pyrefly: ignore[missing-attribute]  # (Windows only)
EACH_MONITOR = ctypes.WINFUNCTYPE(w.BOOL, w.HANDLE, w.HDC, ctypes.POINTER(w.RECT), w.LPARAM)  # pyrefly: ignore[missing-attribute]  # (Windows only)


class WindowClass(ctypes.Structure):
    """Windows' WNDCLASSW."""

    _fields_ = [
        ("style", w.UINT),
        ("lpfnWndProc", WINDOW_PROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", w.HINSTANCE),
        ("hIcon", w.HANDLE),
        ("hCursor", w.HANDLE),
        ("hbrBackground", w.HBRUSH),
        ("lpszMenuName", w.LPCWSTR),
        ("lpszClassName", w.LPCWSTR),
    ]


class Paint(ctypes.Structure):
    """Windows' PAINTSTRUCT."""

    _fields_ = [
        ("hdc", w.HDC),
        ("fErase", w.BOOL),
        ("rcPaint", w.RECT),
        ("fRestore", w.BOOL),
        ("fIncUpdate", w.BOOL),
        ("rgbReserved", ctypes.c_byte * 32),
    ]


class Blend(ctypes.Structure):
    """Windows' BLENDFUNCTION."""

    _fields_ = [
        ("BlendOp", ctypes.c_ubyte),
        ("BlendFlags", ctypes.c_ubyte),
        ("SourceConstantAlpha", ctypes.c_ubyte),
        ("AlphaFormat", ctypes.c_ubyte),
    ]


_INT = ctypes.c_int
_POINT, _SIZE, _RECT = (ctypes.POINTER(one) for one in (w.POINT, w.SIZE, w.RECT))
for _dll, _name, _gives, _takes in (
    (user32, "RegisterClassW", w.ATOM, (ctypes.POINTER(WindowClass),)),
    (
        user32,
        "CreateWindowExW",
        w.HWND,
        (
            *(w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, _INT, _INT, _INT, _INT),
            *(w.HWND, w.HMENU, w.HINSTANCE, ctypes.c_void_p),
        ),
    ),
    (user32, "DefWindowProcW", LRESULT, (w.HWND, w.UINT, w.WPARAM, w.LPARAM)),
    (user32, "DestroyWindow", w.BOOL, (w.HWND,)),
    (user32, "SetWindowDisplayAffinity", w.BOOL, (w.HWND, w.DWORD)),
    (user32, "SetWindowTextW", w.BOOL, (w.HWND, w.LPCWSTR)),
    (user32, "InvalidateRect", w.BOOL, (w.HWND, _RECT, w.BOOL)),
    (user32, "GetClientRect", w.BOOL, (w.HWND, _RECT)),
    (user32, "BeginPaint", w.HDC, (w.HWND, ctypes.POINTER(Paint))),
    (user32, "EndPaint", w.BOOL, (w.HWND, ctypes.POINTER(Paint))),
    (user32, "FillRect", _INT, (w.HDC, _RECT, w.HBRUSH)),
    (user32, "DrawTextW", _INT, (w.HDC, w.LPCWSTR, _INT, _RECT, w.UINT)),
    (user32, "LoadCursorW", w.HANDLE, (w.HINSTANCE, ctypes.c_void_p)),
    (user32, "EnumDisplayMonitors", w.BOOL, (w.HDC, _RECT, EACH_MONITOR, w.LPARAM)),
    (user32, "GetDpiForSystem", w.UINT, ()),
    (
        user32,
        "UpdateLayeredWindow",
        w.BOOL,
        (
            *(w.HWND, w.HDC, _POINT, _SIZE, w.HDC, _POINT, w.COLORREF),
            *(ctypes.POINTER(Blend), w.DWORD),
        ),
    ),
    (user32, "PeekMessageW", w.BOOL, (ctypes.POINTER(w.MSG), w.HWND, w.UINT, w.UINT, w.UINT)),
    (user32, "DispatchMessageW", LRESULT, (ctypes.POINTER(w.MSG),)),
    (user32, "RegisterHotKey", w.BOOL, (w.HWND, _INT, w.UINT, w.UINT)),
    (user32, "SystemParametersInfoW", w.BOOL, (w.UINT, w.UINT, ctypes.c_void_p, w.UINT)),
    (gdi32, "CreateSolidBrush", w.HBRUSH, (w.COLORREF,)),
    (gdi32, "SetBkMode", _INT, (w.HDC, _INT)),
    (gdi32, "SetTextColor", w.COLORREF, (w.HDC, w.COLORREF)),
    (gdi32, "CreateFontW", w.HANDLE, (*[_INT] * 5, *[w.DWORD] * 8, w.LPCWSTR)),
    (
        gdi32,
        "CreateDIBSection",
        w.HBITMAP,
        (
            *(w.HDC, ctypes.POINTER(BitmapInfo), w.UINT),
            *(ctypes.POINTER(ctypes.c_void_p), w.HANDLE, w.DWORD),
        ),
    ),
    (kernel32, "GetModuleHandleW", w.HMODULE, (w.LPCWSTR,)),
):
    _call = getattr(_dll, _name)
    _call.restype, _call.argtypes = _gives, _takes

LAYERED, THROUGH, TOPMOST, TOOL, NOT_ACTIVE = 0x80000, 0x20, 0x8, 0x80, 0x08000000
POPUP = 0x80000000


def _hidden_from_pictures(window: int) -> None:
    # (WDA_EXCLUDEFROMCAPTURE; before Windows 10 2004 it is refused: the light is in the picture)
    user32.SetWindowDisplayAffinity(window, 0x11)


def fall(far: int, thick: int) -> float:
    """How bright the light is so many pixels from an edge, 0 to 1."""
    left = 1 - min(far / thick, 1)
    return left**3


def shades(width: int, height: int, thick: int, side: str) -> bytes:
    """The pixels of a strip at one side of a screen of that size, their alpha multiplied in."""
    high = height - 2 * thick
    if side in ("top", "bottom"):
        rows, columns = range(thick) if side == "top" else range(height - thick, height), width
    else:
        rows, columns = range(1), thick
    first = width - thick if side == "right" else 0

    def pixel(x: int, y: int) -> bytes:
        # (each edge's light on its own; in a corner the two run into each other)
        dark = 1.0
        for far in (x, width - 1 - x, y, height - 1 - y):
            dark *= 1 - fall(far, thick)
        a = int((1 - dark) * MOST * 255)
        r, g, b = (one * a // 255 for one in COLOUR)
        return bytes((b, g, r, a))

    if side in ("left", "right"):  # (every row is alike, far from the corners)
        row = b"".join(pixel(first + x, height // 2) for x in range(columns))
        return row * high
    made = []
    for y in rows:
        near = b"".join(pixel(x, y) for x in range(thick))
        far = b"".join(pixel(width - thick + x, y) for x in range(thick))
        made.append(near + pixel(width // 2, y) * (columns - 2 * thick) + far)
    return b"".join(made)


class Strip:
    """The light along one side of a screen: a window clicks go through."""

    def __init__(self, module: int, at: tuple[int, int], size: tuple[int, int], pixels: bytes):
        styles = LAYERED | THROUGH | TOPMOST | TOOL | NOT_ACTIVE
        self.window = user32.CreateWindowExW(
            styles, "KoloniLight", "", POPUP, *at, *size, None, None, module, None
        )
        _hidden_from_pictures(self.window)
        self.at, self.size = w.POINT(*at), w.SIZE(*size)
        self.memory = gdi32.CreateCompatibleDC(None)
        about = BitmapInfo(biSize=40, biWidth=size[0], biHeight=-size[1], biPlanes=1, biBitCount=32)
        bits = ctypes.c_void_p()
        self.bitmap = gdi32.CreateDIBSection(
            self.memory, ctypes.byref(about), 0, ctypes.byref(bits), None, 0
        )
        self.before = gdi32.SelectObject(self.memory, self.bitmap)
        if bits.value:
            ctypes.memmove(bits.value, pixels, len(pixels))
        user32.ShowWindow(self.window, 4)  # SW_SHOWNOACTIVATE

    def strength(self, much: float) -> None:
        blend = Blend(SourceConstantAlpha=int(much * 255), AlphaFormat=1)
        user32.UpdateLayeredWindow(
            *(self.window, None, ctypes.byref(self.at), ctypes.byref(self.size), self.memory),
            *(ctypes.byref(w.POINT()), 0, ctypes.byref(blend), 2),  # ULW_ALPHA
        )

    def end(self) -> None:
        user32.DestroyWindow(self.window)
        gdi32.SelectObject(self.memory, self.before)
        gdi32.DeleteObject(self.bitmap)
        gdi32.DeleteDC(self.memory)


def _monitors() -> list[tuple[int, int, int, int]]:
    """Each screen: left, top, right, bottom."""
    found: list[tuple[int, int, int, int]] = []

    @EACH_MONITOR
    def each(_monitor, _dc, rect, _more) -> bool:
        one = rect.contents
        found.append((one.left, one.top, one.right, one.bottom))
        return True

    user32.EnumDisplayMonitors(None, None, each, 0)
    return found


def _moves() -> bool:
    """Whether the user lets windows move by themselves (Settings › Accessibility › Visual
    effects: "Animation effects"), as a page's prefers-reduced-motion."""
    on = w.BOOL(True)
    user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(on), 0)  # SPI_GETCLIENTAREAANIMATION
    return bool(on.value)


class Glow:
    """The bar and the light, on their own thread from the first `show` on. `on_fault`: they cannot
    be shown, with why; the stop keys are watched for all the same."""

    def __init__(self, on_stop: Callable[[], None], on_fault: Callable[[str], None]):
        self.on_stop, self.on_fault = on_stop, on_fault
        self.words, self.light = "", False
        self._waiting = False
        self._said = ""  # what the bar says now
        self._bar = 0
        self._low = False  # at the bottom of the screen, out of the way of a press
        self._stop_from = 0  # where the bar's Stop begins, in its pixels
        self._started = False
        self._hears = WINDOW_PROC(self._hear)  # (kept: Windows calls it as long as the bar is)

    def show(self, words: str, light: bool) -> None:
        """`words` "": nothing is shown, till the next."""
        self.words, self.light = words, light
        if not self._started:
            self._started = True
            threading.Thread(target=self._live, daemon=True).start()

    def waits(self, on: bool) -> None:
        """The bar says that the user's pause is waited for, or not any more."""
        self._waiting = on

    def aside(self, x: int, y: int) -> None:
        """The bar at the other end of the screen, where it covers a point about to be pressed."""
        rect = w.RECT()
        if not self._bar or not user32.GetWindowRect(self._bar, ctypes.byref(rect)):
            return
        if rect.left <= x < rect.right and rect.top <= y < rect.bottom:
            self._low = not self._low
            user32.MoveWindow(self._bar, *self._place(), True)

    # --- the thread --------------------------------------------------------------------------

    def _begun(self) -> int:
        """The two kinds of window made known to Windows; this program's module."""
        module = kernel32.GetModuleHandleW(None)
        self.scale = user32.GetDpiForSystem() / 96
        hand = user32.LoadCursorW(None, ctypes.c_void_p(32649))  # IDC_HAND
        for name in ("KoloniLight", "KoloniBar"):
            user32.RegisterClassW(
                ctypes.byref(
                    WindowClass(
                        lpfnWndProc=self._hears,
                        hInstance=module,
                        hCursor=hand,
                        lpszClassName=name,
                    )
                )
            )
        return module

    def _live(self) -> None:
        try:
            self._shown()
        except Exception as exc:  # (a call of Windows' that failed: no light, but never no Stop)
            self.on_fault(f"{type(exc).__name__}: {exc}")
            was_held = False
            while True:
                was_held = self._keys(was_held)
                time.sleep(0.05)

    def _shown(self) -> None:
        module = self._begun()
        # (the hot key keeps the keys from the program in front; they are watched for too, where
        # another program has it already)
        user32.RegisterHotKey(None, 1, 0x2 | 0x4 | 0x4000, 0x78)
        strips: list[Strip] = []
        known: list[tuple[int, int, int, int]] = []
        was_held, beat = False, 0
        moves = _moves()
        while True:
            words = f"{self.words} - {WAITS}" if self.words and self._waiting else self.words
            if words != self._said:
                self._say(module, words)
            screens = _monitors() if self.light else []
            if screens != known:
                for strip in strips:
                    strip.end()
                known, strips, beat = screens, self._strips(module, screens), 0
                for strip in strips:
                    strip.strength(1.0)
            if moves and strips:  # (a slow breath)
                beat += 1
                breath = 1 - 0.14 * (0.5 + 0.5 * math.cos(beat * 0.09))
                for strip in strips:
                    strip.strength(min(beat / 10, 1) * breath)
            was_held = self._listened(was_held)
            time.sleep(0.05)

    def _strips(self, module: int, screens: list[tuple[int, int, int, int]]) -> list[Strip]:
        thick, made = int(THICK * self.scale), []
        for left, top, right, bottom in screens:
            width, height = right - left, bottom - top
            for side, at, size in (
                ("top", (left, top), (width, thick)),
                ("bottom", (left, bottom - thick), (width, thick)),
                ("left", (left, top + thick), (thick, height - 2 * thick)),
                ("right", (right - thick, top + thick), (thick, height - 2 * thick)),
            ):
                made.append(Strip(module, at, size, shades(width, height, thick, side)))
        return made

    def _listened(self, was_held: bool) -> bool:
        """The windows' messages answered; Stop told once for each press of its keys."""
        message, pressed = w.MSG(), False
        while user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 1):
            pressed |= message.message == 0x312  # WM_HOTKEY
            user32.DispatchMessageW(ctypes.byref(message))
        return self._keys(was_held, pressed)

    def _keys(self, was_held: bool, pressed: bool = False) -> bool:
        held = all(user32.GetAsyncKeyState(one) < 0 for one in (0x11, 0x10, 0x78))
        if pressed or (held and not was_held):
            self.on_stop()
        return held

    def _say(self, module: int, words: str) -> None:
        """The bar, at the middle of the first screen's top; gone with no words."""
        self._said = words
        if not words:
            user32.ShowWindow(self._bar, 0)
            return
        self._stop_from = int((28 + 7.5 * len(words)) * self.scale)
        left, top, width, height = self._place()
        if not self._bar:
            self._bar = user32.CreateWindowExW(
                *(TOPMOST | TOOL | NOT_ACTIVE, "KoloniBar", words, POPUP),
                *(left, top, width, height, None, None, module, None),
            )
            if not self._bar:
                raise OSError("Windows made no window for the bar")
            _hidden_from_pictures(self._bar)
        user32.SetWindowTextW(self._bar, f"{words} - {STOP}")
        user32.MoveWindow(self._bar, left, top, width, height, True)
        user32.ShowWindow(self._bar, 4)
        user32.InvalidateRect(self._bar, None, True)

    def _place(self) -> tuple[int, int, int, int]:
        width, height = self._stop_from + int(170 * self.scale), int(34 * self.scale)
        # (at the bottom: above the taskbar)
        low = user32.GetSystemMetrics(1) - height - int(60 * self.scale)
        top = low if self._low else int(8 * self.scale)
        return (user32.GetSystemMetrics(0) - width) // 2, top, width, height

    def _hear(self, window: int, message: int, wide: int, long: int) -> int:
        if window == self._bar and window:
            if message == 0x0F:  # WM_PAINT
                self._paint(window)
                return 0
            if message == 0x21:  # WM_MOUSEACTIVATE: the user's window stays in front
                return 3
            if message == 0x202 and (long & 0xFFFF) >= self._stop_from:  # WM_LBUTTONUP
                self.on_stop()
                return 0
        return user32.DefWindowProcW(window, message, wide, long)

    def _paint(self, window: int) -> None:
        paint, area = Paint(), w.RECT()
        dc = user32.BeginPaint(window, ctypes.byref(paint))
        user32.GetClientRect(window, ctypes.byref(area))
        dark, bright = gdi32.CreateSolidBrush(0x221C1A), gdi32.CreateSolidBrush(0x3EB2F0)
        font = gdi32.CreateFontW(
            *(-int(14 * self.scale), 0, 0, 0, 600), *(0, 0, 0, 1, 0, 0, 5, 0), "Segoe UI"
        )
        before = gdi32.SelectObject(dc, font)
        user32.FillRect(dc, ctypes.byref(area), dark)
        gdi32.SetBkMode(dc, 1)  # TRANSPARENT
        words = w.RECT(int(14 * self.scale), 0, self._stop_from, area.bottom)
        gdi32.SetTextColor(dc, 0xF2F2F2)
        user32.DrawTextW(dc, self._said, -1, ctypes.byref(words), 0x8824)  # one line, …, no "&"
        stop = w.RECT(self._stop_from, 0, area.right, area.bottom)
        user32.FillRect(dc, ctypes.byref(stop), bright)
        gdi32.SetTextColor(dc, 0x221C1A)
        user32.DrawTextW(dc, STOP, -1, ctypes.byref(stop), 0x0825)
        gdi32.SelectObject(dc, before)
        for one in (dark, bright, font):
            gdi32.DeleteObject(one)
        user32.EndPaint(window, ctypes.byref(paint))
