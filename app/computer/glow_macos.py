"""What the user sees while an agent uses the computer, on a Mac: a faint light at the edges of the
screens, and a bar at the top of the first with what is used and Stop. Clicks go through the light.
Ctrl+Shift+F9 is Stop too.

A process of its own (`python -m app.computer.glow_macos`), since Cocoa shows windows on a
process' main thread alone, and the helper's is at the agent's work: `Light` is the helper's side of
it. A line of JSON in ({"words", "light", "away"}), "stop", "away" or "unshown" and why out; its
stdin at its end ends it, so it goes with the helper. Needs neither of the two permissions.
"""

import contextlib
import ctypes
import importlib
import json
import os
import subprocess
import sys
import threading
from collections.abc import Callable, Generator
from typing import Any

COLOUR = (240 / 255, 178 / 255, 62 / 255)
MOST = 0.62  # how strong the light is at the very edge
THICK = 26.0  # points
BAR_HIGH, STOP_WIDE = 34.0, 170.0
STOP, STOP_ALONE = "Stop  (Ctrl+Shift+F9)", "Stop"
STOP_KEY = 101, 0x1200  # F9; controlKey | shiftKey
WAITS = "waiting for you to pause"
AWAY_MOST = 2.0  # s waited for the bar and the light to be gone from the screen


def command() -> list[str]:
    return [sys.executable, "-m", "app.computer.glow_macos"]


class Light:
    """The bar and the light, in a process that lives while they are shown. `on_fault`: they cannot
    be, with why, and whether the stop keys are heard all the same."""

    def __init__(self, on_stop: Callable[[], None], on_fault: Callable[[str, bool], None]):
        self.on_stop, self.on_fault = on_stop, on_fault
        self.pid = 0
        self.words, self.light = "", False
        self._faulted = False  # (said once: the next step starts it anew)
        self._process: subprocess.Popen[bytes] | None = None
        self._gone = threading.Event()

    def show(self, words: str, light: bool) -> None:
        """`words` "": the process ends, so that Ctrl+Shift+F9 is the user's own again too."""
        self.words, self.light = words, light
        if not words:
            if self._process is not None and self._process.stdin is not None:
                with contextlib.suppress(OSError):
                    self._process.stdin.close()
            self._process, self.pid = None, 0
            return
        if self._process is None or self._process.poll() is not None:
            try:
                self._process = subprocess.Popen(  # noqa: S603  (this module, on this Python)
                    command(), stdin=subprocess.PIPE, stdout=subprocess.PIPE
                )
            except OSError as exc:
                self._failed(str(exc), keys=False)
                return
            self.pid = self._process.pid
            threading.Thread(target=self._hear, args=(self._process,), daemon=True).start()
        self._say({"words": words, "light": light})

    def waits(self, on: bool) -> None:
        """The bar says that the user's pause is waited for, or not any more."""
        self._say({"words": f"{self.words} - {WAITS}" if on else self.words})

    def _failed(self, why: str, keys: bool) -> None:
        if not self._faulted:
            self._faulted = True
            self.on_fault(why, keys)

    @contextlib.contextmanager
    def away(self) -> Generator[None]:
        """Neither on the screen, while a picture of it is taken or a point under the bar pressed.
        (Both are marked as in no picture too, which newer systems do not hold every program to.)"""
        self._gone.clear()
        if self._say({"away": True}):
            self._gone.wait(AWAY_MOST)
        try:
            yield
        finally:
            self._say({"away": False})

    def _say(self, line: dict) -> bool:
        if self._process is None or self._process.stdin is None:
            return False
        try:
            self._process.stdin.write(json.dumps(line).encode() + b"\n")
            self._process.stdin.flush()
        except OSError:  # (it ended: the next `show` starts it anew)
            return False
        return True

    def _hear(self, process: subprocess.Popen[bytes]) -> None:
        assert process.stdout is not None
        for line in process.stdout:
            word, _, why = line.decode("utf-8", "replace").strip().partition(" ")
            if word == "stop" and self._process is process:
                self.on_stop()
            elif word == "away":
                self._gone.set()
            elif word == "unshown":
                keys, _, why = why.partition(" ")
                self._failed(why, keys == "keys")
        if code := process.wait():
            self._failed(f"what shows them ended, with exit code {code}", keys=False)


# --- the process -----------------------------------------------------------------------------


def strips(screen: tuple[float, float, float, float]) -> list[tuple[tuple, float]]:
    """The four sides of a screen, and the angle their light falls off at (0: to the right, 90: up).
    Cocoa's places: from the bottom left."""
    left, bottom, width, height = screen
    inside = height - 2 * THICK
    return [
        ((left, bottom + height - THICK, width, THICK), 270.0),
        ((left, bottom, width, THICK), 90.0),
        ((left, bottom + THICK, THICK, inside), 0.0),
        ((left + width - THICK, bottom + THICK, THICK, inside), 180.0),
    ]


def stop_key(pressed: Callable[[], None]) -> object | None:
    """Ctrl+Shift+F9 anywhere calls `pressed` (Carbon's hot key: it needs no permission, and keeps
    the keys from the program in front). What must be kept for it to go on; None where another
    program has it."""

    class Kind(ctypes.Structure):
        _fields_ = [("of", ctypes.c_uint32), ("kind", ctypes.c_uint32)]

    class Name(ctypes.Structure):
        _fields_ = [("signature", ctypes.c_uint32), ("id", ctypes.c_uint32)]

    pointer = ctypes.c_void_p
    carbon = ctypes.CDLL("/System/Library/Frameworks/Carbon.framework/Carbon")
    hears = ctypes.CFUNCTYPE(ctypes.c_int32, pointer, pointer, pointer)

    @hears
    def heard(_next: Any, _event: Any, _more: Any) -> int:
        pressed()
        return 0

    carbon.GetApplicationEventTarget.restype = pointer
    carbon.InstallEventHandler.argtypes = (
        *(pointer, hears, ctypes.c_ulong, ctypes.POINTER(Kind)),
        *(pointer, pointer),
    )
    carbon.RegisterEventHotKey.argtypes = (
        *(ctypes.c_uint32, ctypes.c_uint32, Name, pointer, ctypes.c_uint32),
        ctypes.POINTER(pointer),
    )
    target, kept = carbon.GetApplicationEventTarget(), pointer()
    # (kEventClassKeyboard 'keyb', kEventHotKeyPressed)
    kind = Kind(int.from_bytes(b"keyb"), 5)
    if carbon.InstallEventHandler(target, heard, 1, ctypes.byref(kind), None, None):
        return None
    name = Name(int.from_bytes(b"KOLO"), 1)
    if carbon.RegisterEventHotKey(*STOP_KEY, name, target, 0, ctypes.byref(kept)):
        return None
    return heard, kept


class Shown:
    """The windows, all on the main thread: `turn` is called there twenty times a second."""

    def __init__(self, kit: Any, say: Callable[[str], None]):
        self.kit, self.say = kit, say
        self.asked: dict = {"words": "", "light": False, "away": False}
        self.done: dict = {}
        self.screens: list[tuple] = []
        self.lights: list[Any] = []
        self.bar: Any = None
        self.words: Any = None
        self.stop: Any = None
        self.beat = 0
        # (Settings › Accessibility › Display › Reduce motion, as a page's prefers-reduced-motion)
        self.still = bool(
            kit.NSWorkspace.sharedWorkspace().accessibilityDisplayShouldReduceMotion()
        )
        self.key = stop_key(lambda: say("stop"))
        self.edge, self.button = _classes(kit, lambda: say("stop"))

    def beat_once(self, timer: Any) -> None:
        """A turn; one that fails is told, and is the last: the keys are heard on."""
        try:
            self.turn()
        except Exception as exc:
            timer.invalidate()
            why = " ".join(f"{type(exc).__name__}: {exc}".split())[:200]
            self.say(f"unshown {'keys' if self.key else 'none'} {why}")

    def turn(self) -> None:
        asked, away = dict(self.asked), self.asked["away"]
        screens = [_flat(one.frame()) for one in self.kit.NSScreen.screens()]
        if asked != self.done or screens != self.screens:
            if not asked["light"] or screens != self.screens:
                for one in self.lights:
                    one.orderOut_(None)
                self.lights = []
            if asked["light"] and not self.lights:
                self.lights = [self._strip(*one) for screen in screens for one in strips(screen)]
            if asked["words"]:
                self._write(asked["words"])
            for one in (*self.lights, *([self.bar] if self.bar else [])):
                if away:
                    one.orderOut_(None)
                else:
                    one.orderFrontRegardless()
            self.screens, was, self.done = screens, self.done, asked
            if away and not was.get("away"):
                self.say("away")
        if self.lights and not self.still:  # (a slow breath)
            self.beat += 1
            much = 1 - 0.14 * abs((self.beat % 70) / 35 - 1)
            for one in self.lights:
                one.setAlphaValue_(much)

    def _window(self, rect: tuple, style: int) -> Any:
        """A window in front of all others, on every desktop, in no picture and never chosen."""
        kit = self.kit
        window = kit.NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            kit.NSMakeRect(*rect), style, 2, False
        )
        window.setLevel_(1000)  # NSScreenSaverWindowLevel: over a program's full screen too
        window.setSharingType_(0)  # NSWindowSharingNone
        # (canJoinAllSpaces, stationary, ignoresCycle, fullScreenAuxiliary)
        window.setCollectionBehavior_(1 | 16 | 64 | 256)
        window.setHidesOnDeactivate_(False)
        window.setReleasedWhenClosed_(False)
        window.setHasShadow_(False)
        return window

    def _strip(self, rect: tuple, angle: float) -> Any:
        window = self._window(rect, 0)
        window.setOpaque_(False)
        window.setBackgroundColor_(self.kit.NSColor.clearColor())
        window.setIgnoresMouseEvents_(True)
        view = self.edge.alloc().initWithFrame_(self.kit.NSMakeRect(0, 0, *rect[2:]))
        view.angle = angle
        window.setContentView_(view)
        return window

    def _write(self, words: str) -> None:
        """The bar, at the middle of the first screen's top."""
        kit = self.kit
        if self.bar is None:
            self.bar = self._window((0, 0, 10, BAR_HIGH), 1 << 7)  # (…NonactivatingPanel)
            self.bar.setBackgroundColor_(_colour(kit, (0x1A / 255, 0x1C / 255, 0x22 / 255)))
            self.words = kit.NSTextField.labelWithString_(words)
            self.words.setTextColor_(_colour(kit, (0.95, 0.95, 0.95)))
            self.words.setFont_(kit.NSFont.systemFontOfSize_weight_(13, 0.3))
            stop = self.button.alloc().initWithFrame_(kit.NSMakeRect(0, 0, STOP_WIDE, BAR_HIGH))
            stop.setTitle_(STOP if self.key else STOP_ALONE)
            stop.setBordered_(False)
            stop.cell().setBackgroundColor_(_colour(kit, COLOUR))
            stop.setContentTintColor_(_colour(kit, (0x1A / 255, 0x1C / 255, 0x22 / 255)))
            stop.setTarget_(stop)
            stop.setAction_("pressed:")
            self.stop = stop
            self.bar.contentView().addSubview_(self.words)
            self.bar.contentView().addSubview_(stop)
        self.words.setStringValue_(words)
        self.words.sizeToFit()
        size = self.words.frame().size
        shown = kit.NSScreen.screens()[0]
        left, _bottom, across, _high = _flat(shown.frame())
        _, low, _, tall = _flat(shown.visibleFrame())  # (without the menu bar)
        width = min(28 + size.width + STOP_WIDE, across)
        self.words.setFrameOrigin_((14, (BAR_HIGH - size.height) / 2))
        self.stop.setFrameOrigin_((width - STOP_WIDE, 0))
        place = (left + (across - width) / 2, low + tall - BAR_HIGH - 8, width, BAR_HIGH)
        self.bar.setFrame_display_(kit.NSMakeRect(*place), True)


def _flat(rect: Any) -> tuple[float, float, float, float]:
    return rect.origin.x, rect.origin.y, rect.size.width, rect.size.height


def _colour(kit: Any, rgb: tuple[float, float, float], much: float = 1.0) -> Any:
    return kit.NSColor.colorWithSRGBRed_green_blue_alpha_(*rgb, much)


def _classes(kit: Any, pressed: Callable[[], None]) -> tuple[Any, Any]:
    """The light's view, and the bar's button: Cocoa asks a class of its own for what they do."""

    class KoloniEdge(kit.NSView):
        angle = 0.0

        def drawRect_(self, _part: Any) -> None:
            falls = [_colour(kit, COLOUR, one) for one in (MOST, MOST / 8, 0.0)]
            kit.NSGradient.alloc().initWithColors_(falls).drawInRect_angle_(
                self.bounds(), self.angle
            )

    class KoloniStop(kit.NSButton):
        def acceptsFirstMouse_(self, _event: Any) -> bool:
            return True  # (one click is enough, with the user's own window in front)

        def pressed_(self, _sender: Any) -> None:
            pressed()

    return KoloniEdge, KoloniStop


def main() -> None:
    kit: Any = importlib.import_module("AppKit")
    program = kit.NSApplication.sharedApplication()
    program.setActivationPolicy_(1)  # …Accessory: no icon in the Dock, never in front

    def say(word: str) -> None:
        sys.stdout.buffer.write(word.encode() + b"\n")
        sys.stdout.flush()

    shown = Shown(kit, say)

    def hear() -> None:
        for line in sys.stdin.buffer:
            shown.asked = {**shown.asked, **json.loads(line)}
        os._exit(0)

    threading.Thread(target=hear, daemon=True).start()
    kit.NSTimer.scheduledTimerWithTimeInterval_repeats_block_(
        0.05, True, lambda timer: shown.beat_once(timer)
    )
    program.run()


if __name__ == "__main__":
    main()
