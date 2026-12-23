"""The user's real mouse and keyboard on a Mac, and what KOLONİ holds down of them."""

import contextlib
import threading
import time
from collections.abc import Callable, Generator, Sequence
from functools import partial
from typing import Any

from app.computer import base
from app.computer.base import ComputerError, Stopped

# Keys that are where they are on every keyboard (Apple's kVK_ codes); a character's is asked of
# the user's own (`macos_calls.layout`).
CODES = {
    **{"enter": 36, "tab": 48, "space": 49, "backspace": 51, "esc": 53, "delete": 117},
    **{"home": 115, "end": 119, "pageup": 116, "pagedown": 121, "menu": 110},
    **{"left": 123, "right": 124, "down": 125, "up": 126},
    **{"f1": 122, "f2": 120, "f3": 99, "f4": 118, "f5": 96, "f6": 97, "f7": 98, "f8": 100},
    **{"f9": 101, "f10": 109, "f11": 103, "f12": 111, "f13": 105, "f14": 107, "f15": 113},
    **{"f16": 106, "f17": 64, "f18": 79, "f19": 80, "f20": 90},
}
# A modifier's key, and what it sets on the keys pressed with it.
MODIFIERS = {
    "ctrl": (59, 0x40000),
    "shift": (56, 0x20000),
    "alt": (58, 0x80000),
    "meta": (55, 0x100000),
}
MOVED, WHEEL_LINES = 5, 3
SLACK = 0.05  # s in which macOS notes an input of KOLONİ's own
# A button's number and its events: down, up, dragged.
BUTTONS = {"left": (0, 1, 2, 6), "right": (1, 3, 4, 7)}


class Hands:
    """The real mouse and keyboard, and what of them is down now. With `stop` set nothing more goes
    down."""

    def __init__(self, mac: Any, stop: threading.Event):
        self.mac, self.stop = mac, stop
        self._one = threading.Lock()  # (`release` comes from another thread, at any time)
        # What lets go of each thing that is down, the last one last. Whoever pressed it sends that
        # again from a list of its own: one let go of twice is up.
        self._up: Sequence[Callable[[], None]] = []
        self._drags = False  # (`drag`)
        self._ours = 0.0  # when its own last input was: later input is the user's
        self._theirs = 0.0
        self._click = 0.0  # when it last pressed a button of the mouse

    def codes(self, keys: str) -> tuple[list[str], int | None]:
        """A combination as its modifiers and its key's code (None for modifiers alone)."""
        mods, key = base.combo(keys)
        if not key or key in CODES:
            return [*mods], CODES.get(key)
        found = self.mac.layout().get("+" if key == "plus" else key)
        if found is None:
            raise ComputerError(f"the keyboard has no key for {key!r}: write it with computer_type")
        code, shift = found
        return [*mods, *(["shift"] if shift and "shift" not in mods else [])], code

    def combination(self, mods: list[str], code: int | None) -> None:
        flags, keys = 0, []
        for one in mods:
            number, flag = MODIFIERS[one]
            flags |= flag
            keys.append((number, flags))
        if code is not None:
            keys.append((code, flags))
        up = [partial(self.mac.key, number, False) for number, _ in keys]
        with self._held(up, [partial(self.mac.key, number, True, flag) for number, flag in keys]):
            time.sleep(0.025)

    @contextlib.contextmanager
    def _held(
        self, up: Sequence[Callable[[], None]], down: Sequence[Callable[[], None]]
    ) -> Generator[None]:
        """`down` pressed, and let go of whatever happens."""
        try:
            with self._one:
                if self.stop.is_set():
                    raise Stopped("stopped")
                self._up = up
                for one in down:
                    one()
                self._ours = time.monotonic()  # (a drag looks for the user's touch while it holds)
            yield
        finally:
            with self._one:
                self._up = []
                self._let_go(up)

    def _let_go(self, up: Sequence[Callable[[], None]]) -> None:
        esc: list[Callable[[], None]] = []
        if self._drags:  # (once: a second one might close something)
            self._drags = False
            esc = [partial(self.mac.key, CODES["esc"], down) for down in (False, True)]
        for one in reversed([*up, *esc]):
            with contextlib.suppress(Exception):  # (the others go up all the same)
                one()
        self._ours = time.monotonic()

    def letter(self, one: str) -> None:
        self.mac.key(0, True, text=one)
        self.mac.key(0, False, text=one)
        self._ours = time.monotonic()

    @contextlib.contextmanager
    def button(self, which: str, at: tuple[float, float], clicks: int = 1) -> Generator[None]:
        """A button held down, and let go of where the mouse is then, whatever happens."""
        number, down, up, _dragged = BUTTONS[which]
        with self._held(
            [lambda: self.mac.mouse(up, *self.mac.cursor(), number, clicks)],
            [partial(self.mac.mouse, down, *at, number, clicks)],
        ):
            self._click = time.monotonic()
            yield

    @contextlib.contextmanager
    def drag(self, at: tuple[float, float]) -> Generator[None]:
        """`button` for a drag. Stopped on its way, Esc comes first: what is dragged is not dropped
        where the mouse is. shortcut: that Esc ends a drag in every program is not measured."""
        with self.button("left", at):
            self._drags = not self.stop.is_set()
            yield
            self._drags = False

    def move(self, x: float, y: float, dragged: bool = False) -> None:
        self.mac.mouse(BUTTONS["left"][3] if dragged else MOVED, x, y)
        self._ours = time.monotonic()

    def wheel(self, lines: int) -> None:
        self.mac.wheel(lines)
        self._ours = time.monotonic()

    def release(self) -> None:
        with self._one:
            if self._up:
                self._let_go(self._up)

    def idle(self) -> float:
        """How long the user has touched neither, in s.
        shortcut: macOS says when the last input was, not whose: one within SLACK of KOLONİ's own
        counts as KOLONİ's, so a touch while it types shows with the next one after the text.
        Whether KOLONİ's own count there at all (Apple: of the hardware alone) is not measured;
        where they do not, take every one as the user's."""
        now = time.monotonic()
        last = now - self.mac.since_input()
        if not self._ours or last > self._ours + SLACK:
            self._theirs = last
        return now - self._theirs

    def clicked(self, since: float) -> bool:
        """Whether the user pressed a button of the mouse after `since`."""
        last = time.monotonic() - self.mac.since_click()
        return last > max(since, self._click + SLACK)
