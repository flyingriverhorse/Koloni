"""0.2.2: Windows' own side of using the computer (`app.computer.windows`). What moves the real
mouse, presses real keys or shows the light runs on GitHub's Windows machine alone, or where
KOLONI_REAL_DESKTOP=1 says nobody sits at this one; the rest runs anywhere on Windows, a window on a
desktop of its own that nobody sees."""

import asyncio
import ctypes
import os
import struct
import subprocess
import sys
import threading
import time
import zlib

import pytest

from tests.conftest import scaled

if sys.platform != "win32":
    pytest.skip("Windows' own calls", allow_module_level=True)

from ctypes import wintypes

from app.computer import base, glow_windows, windows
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
        assert ctypes.sizeof(windows.GuiThread) == 72


def test_a_picture_is_a_png_of_its_pixels():
    pixels = bytes((3, 2, 1, 0, 6, 5, 4, 0))  # (blue, green, red)
    assert decoded(windows.png(2, 1, pixels)) == (2, 1, bytes((1, 2, 3, 4, 5, 6)))
    assert windows.fitted(2800, 700) == (1400, 350) and windows.fitted(20, 10) == (20, 10)


def test_a_point_of_a_smaller_picture_is_a_point_of_the_screen():
    frame = windows.Frame(100, 50, 2800, 1400, 2.0, 2.0)
    assert frame.point(0, 0) == (101, 51) and frame.point(1399, 699) == (2899, 1449)
    with pytest.raises(base.ComputerError):
        frame.point(1400, 10)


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


def test_a_window_nobody_sees_is_listed_and_drawn_by_itself(monkeypatch):
    """A classic window of this process, on a desktop of its own: found, told apart, looked at."""
    monkeypatch.setattr(windows.user32, "SetProcessDpiAwarenessContext", lambda _how: True)
    monkeypatch.setattr(windows.kernel32, "GetCurrentProcessId", lambda: 0)  # (not left out)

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
        glow = glow_windows.Glow(lambda: told.append("stop"))
        module = glow._begun()
        glow.words = "KOLONİ is using notes.exe"
        strips = glow._strips(module, [(0, 0, 400, 300)])
        for strip in strips:
            strip.strength(0.5)
        styles = [windows._style(strip.window) for strip in strips]
        glow._say(module, glow.words)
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
        helper = Computer(lambda: None, 8790)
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
            await helper.call("show", words="KOLONİ is using a test", light=True)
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
