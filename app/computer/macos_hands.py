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
SLACK = 0.005  # s: two times nearer than that are one input's, read twice
STAMP_WITHIN = 0.25  # s an input of KOLONİ's own is given to show in macOS' time of the last one
MISSES = 3  # so many in a row that did not show: macOS does not count KOLONİ's own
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
        self._seen = 0.0  # the time of the last input that is accounted for
        self._theirs = 0.0  # the last one KOLONİ did not cause
        self._misses = 0
        # when KOLONİ's own last button and modifier key had gone
        self._click = self._modifier = 0.0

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
        if mods:
            self._modifier = time.monotonic()  # (as in `_sent`)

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
                    self._sent(one)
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
                self._sent(one)

    @staticmethod
    def _when(since: Callable[[], float]) -> float:
        """The time of an input, from how long ago macOS says it was."""
        for _ in range(5):
            before = time.monotonic()
            when = before - since()
            if time.monotonic() - before < SLACK / 2:  # (else read again: it was held up)
                break
        return when

    def _heard(self) -> None:
        """A time that KOLONİ's own input did not make is the user's."""
        if (last := self._when(self.mac.since_input)) > self._seen + SLACK:
            self._seen = self._theirs = last

    def _sent(self, one: Callable[[], None]) -> None:
        """An input of KOLONİ's own. Its time is waited for, so that every other one is the user's.
        shortcut: whether macOS counts such an input at all (Apple: the hardware's alone), and how
        soon, is not measured. Where it does later than STAMP_WITHIN, KOLONİ's own passes for the
        user's, and after MISSES of them for good: a first Mac would show it by a text that stops
        with nobody there."""
        self._heard()
        # (its time is told from KOLONİ's one before only where they lie apart)
        while self._theirs < self._seen and time.monotonic() < self._seen + 2 * SLACK:
            time.sleep(0.001)
            self._heard()
        since = time.monotonic()
        one()
        if self._misses >= MISSES or since < self._seen + SLACK:  # (the user is at it right now)
            return
        while self._when(self.mac.since_input) < self._seen + SLACK:
            if time.monotonic() - since > STAMP_WITHIN:
                self._misses += 1
                return
            time.sleep(0.001)
        # (now, not the time read: a reading that is held up comes out too early - by 2.9 ms on
        # GitHub's Mac - and the same input read right a moment later would be the user's)
        self._seen, self._misses = time.monotonic(), 0

    def letter(self, one: str) -> None:
        for down in (True, False):
            self._sent(partial(self.mac.key, 0, down, text=one))

    @contextlib.contextmanager
    def button(self, which: str, at: tuple[float, float], clicks: int = 1) -> Generator[None]:
        """A button held down, and let go of where the mouse is then, whatever happens."""
        number, down, up, _dragged = BUTTONS[which]
        with self._held(
            [lambda: self.mac.mouse(up, *self.mac.cursor(), number, clicks)],
            [partial(self.mac.mouse, down, *at, number, clicks)],
        ):
            self._click = time.monotonic()  # (as in `_sent`)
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
        self._sent(partial(self.mac.mouse, BUTTONS["left"][3] if dragged else MOVED, x, y))

    def wheel(self, lines: int) -> None:
        self._sent(partial(self.mac.wheel, lines))

    def release(self) -> None:
        with self._one:
            if self._up:
                self._let_go(self._up)

    def idle(self) -> float:
        """How long the user has touched neither, in s."""
        self._heard()
        return time.monotonic() - self._theirs

    def clicked(self, since: float) -> bool:
        """Whether the user pressed a button of the mouse after `since`."""
        return self._when(self.mac.since_click) > max(since, self._click + SLACK)

    def switched(self, since: float) -> bool:
        """Whether the user moved a modifier key after `since`: Cmd+Tab ends as Cmd goes up."""
        return self._when(self.mac.since_modifier) > max(since, self._modifier + SLACK)
