"""Using the computer on a Mac: what is in a window, and its buttons and fields, through macOS'
Accessibility (the program stays where it is); a picture of the window itself; the real mouse or
keyboard only where that is not enough, borrowed once the user pauses, and given back.

macOS lets a program do so only with two permissions of the user's, Accessibility and Screen
Recording. KOLONİ says which is missing (`lacks`), does what goes without it, and looks for no way
around one. The calls themselves are in `macos_calls`. Runs in the helper process alone (`worker`).

Experimental: written with no Mac at hand; a real window is used on GitHub's Mac alone
(`tests/test_computer_macos.py`).
"""

import contextlib
import functools
import json
import os
import shlex
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Generator, Iterator
from dataclasses import dataclass, replace
from itertools import chain, islice
from pathlib import Path
from typing import Any

from app.computer import base, macos_calls, start_menu
from app.computer.base import ComputerError, Picture, Stopped, Target
from app.computer.glow_macos import BAR_HIGH, Light
from app.computer.macos_calls import Process, Rect, Window
from app.computer.macos_elements import LAYOUT, WAITS, Element, Reader, element_line, short
from app.computer.macos_hands import CODES, WHEEL_LINES, Hands

MOST_EDGE = 1400  # a picture's longer side
MOST_ELEMENTS = 350
MOST_ASKED = 3000  # elements looked at for them
# s after each letter. shortcut: what Windows 11's Notepad needs, not measured on a Mac; change it
# by what a Mac's editors show.
PACE = 0.015
PAUSE = 2.0  # s the user has touched nothing
PAUSE_MOST = 300.0  # s waited for it
COMES_WITHIN = 5.0  # s a program opened is given to show a window
COMES_AGAIN = 1.5  # ...where it has one already (as on Windows; not measured)
SWITCHES = 1.0  # s back a modifier key counts as a switch to the program that is in front now
LATE = 3.0  # s in which a program pressed through may still come to the front by itself
ACCESS_KEPT = 3  # s an answer of macOS' about the permissions is good for (`lacking`)

# Programs a line typed into runs as a command, or opens: by the name of the app or of its file.
# `FIELDS`: those with fields of their own, where a click may go into what is written already.
FIELDS = ("spotlight", "raycast", "alfred", "script editor", "automator", "shortcuts")
TERMINALS = frozenset(
    (
        *("terminal", "iterm", "iterm2", "ghostty", "kitty", "alacritty", "wezterm", "wezterm-gui"),
        *("warp", "hyper", "tabby", "rio"),
        *FIELDS,
    )
)
SPOTLIGHT = "spotlight"
SPOTLIGHT_HIGH = 60  # points: its own icon in the menu bar is lower than this
# macOS' own prompts for a password, an administrator's yes or a permission, and its lock screen.
PROMPTS = frozenset(
    (
        *("securityagent", "coreautha", "coreauthd", "authorizationhost", "loginwindow"),
        *("usernotificationcenter", "universalaccessauthwarn"),
    )
)

# The windows of Apple's that show saved passwords, by the program and the title (other browsers':
# `base.PASSWORD_PAGES`).
# shortcut: known by their title in English and Turkish alone; add a language when it is seen.
SAVED_IN = ("Safari", "System Settings", "System Preferences")
SAVED_TITLES = ("Passwords", "Parolalar")
# Browsers by their app's name too (macOS may name another path for one than it runs from), and what
# a program made as one has among its frameworks.
# shortcut: one made on macOS' own WebKit is not told; look for its web page if one is seen misused.
BROWSERS = frozenset(
    (
        *("safari", "google chrome", "microsoft edge", "firefox", "brave browser", "arc"),
        *("opera", "vivaldi", "chromium"),
    )
)
ENGINES = ("Electron Framework.framework", "Chromium Embedded Framework.framework")
APPS = "the Applications folder"  # (what Finder calls it; Launchpad shows the same)
# The title KOLONİ gives its terminal (`app.main.name_window`), anywhere in one: Terminal puts the
# folder's name before it.
KOLONIS = "KOLONİ - "
BLACK = (
    "it is black from end to end: the screen may be locked, the program may let nobody take a "
    "picture of it, or only windows no agent looks at are there"
)

# --- the two permissions -----------------------------------------------------------------------

ACCESSIBILITY, SCREEN = "accessibility", "screen"
# What is said of a missing one: what does not go, its name in System Settings.
LACKS = {
    ACCESSIBILITY: (
        "read what is in a window, press, write, press keys, scroll, or move a window",
        "Accessibility",
    ),
    SCREEN: (
        "take a picture of a window or of the screen",
        "Screen & System Audio Recording",  # (Screen Recording, before macOS 15)
    ),
}
NO_WAY_AROUND = (
    "Do not look for a way around it: say so in your answer. A web page can be tried in your own "
    "browser (browser_open), which needs neither permission"
)
# What still goes, by (Accessibility, Screen Recording).
GOES = {
    (True, False): "it can still read a window, press, write and move windows",
    (False, True): "it can still look at windows, open a program and end one",
    (False, False): "it can still say which windows are open and where, open a program and end one",
}
NO_PACKAGE = (
    "it can do nothing with the computer: the Python package pyobjc is not installed beside KOLONİ "
    "({why})"
)


def lacks(access: tuple[bool, bool], who: str) -> dict[str, str]:
    """What cannot be done for a permission not given, a sentence each, by the permission.
    `access`: Accessibility, Screen Recording. `who`: the program they are given to, as far as the
    line of processes tells (not from a tmux or an ssh session)."""
    given = dict(zip((ACCESSIBILITY, SCREEN), access, strict=True))
    return {
        one: f"it cannot {what}: macOS has not given the program KOLONİ was started from (as far "
        f'as KOLONİ can tell: {who}) the permission "{name}". Only the user can give it: System '
        f"Settings › Privacy & Security › {name}, then that program and KOLONİ started again. On a "
        "company's Mac an administrator may have closed it"
        for one, (what, name) in LACKS.items()
        if not given[one]
    }


# Where each is given: the page of System Settings KOLONİ's own page opens.
SETTINGS = {
    ACCESSIBILITY: "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility",
    SCREEN: "x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture",
}


def lacking() -> dict[str, str] | None:
    """`lacks` as macOS has it now, for KOLONİ's own page; one answer is good for `ACCESS_KEPT`.
    None where it could not be asked."""
    return _lacking(int(time.monotonic() // ACCESS_KEPT))


@functools.lru_cache(maxsize=1)
def _lacking(_now: int) -> dict[str, str] | None:
    """Asked in a process of its own: macOS may keep its answer for as long as one runs."""
    try:
        said = subprocess.run(  # noqa: S603
            [sys.executable, "-m", "app.computer.macos_calls"],
            capture_output=True,
            timeout=20,
            cwd=Path(__file__).resolve().parents[2],
            check=True,
        ).stdout
        given = json.loads(said)
        return lacks((given[ACCESSIBILITY], given[SCREEN]), given["who"])
    except (OSError, subprocess.SubprocessError, ValueError, KeyError):
        return None


# --- pictures ----------------------------------------------------------------------------------


@dataclass
class Frame:
    """What a picture is of, in the screen's points, and how many of them one pixel of it is."""

    place: Rect
    scale: float = 1.0

    def point(self, x: float, y: float) -> tuple[float, float]:
        """A pixel of the picture as a point of the screen (its middle)."""
        left, top, width, height = self.place
        if not (0 <= x < width / self.scale and 0 <= y < height / self.scale):
            raise ComputerError("that point is outside the last picture")
        return left + (x + 0.5) * self.scale, top + (y + 0.5) * self.scale


def around(places: list[Rect]) -> Rect:
    """The smallest place that holds them all."""
    left, top = min(one[0] for one in places), min(one[1] for one in places)
    right, bottom = max(one[0] + one[2] for one in places), max(one[1] + one[3] for one in places)
    return left, top, right - left, bottom - top


def _same(one: Rect, other: Rect) -> bool:
    return all(abs(a - b) < 2 for a, b in zip(one, other, strict=True))


def _holds(place: Rect, x: float, y: float) -> bool:
    return place[0] <= x < place[0] + place[2] and place[1] <= y < place[1] + place[3]


# --- the module's own ----------------------------------------------------------------------------


@dataclass
class Program:
    """A process that shows windows."""

    path: str
    name: str
    names: set[str]  # the app's and its file's, for the lists above

    @property
    def terminal(self) -> bool:
        return bool(self.names & TERMINALS)

    @property
    def spotlight(self) -> bool:
        return SPOTLIGHT in self.names

    @property
    def prompt(self) -> bool:
        return bool(self.names & PROMPTS)


def installed(path: str) -> bool:
    """Whether a program is one of the Applications folders' or of macOS' own (Finder, Screen
    Sharing), or a helper such a one brings for itself - not one it only holds (Xcode's Python and
    Simulator, a language's own `bin`)."""
    places = (*macos_calls.APPS_IN, "/System/Library/CoreServices")
    folders = tuple(f"{os.path.expanduser(one)}/" for one in places)
    inside = f"{path}/".partition(".app/")
    parts = ("Contents/MacOS/", "Contents/Frameworks/", "Contents/Helpers/")
    own = not inside[2] or inside[2].startswith(parts)
    return path.startswith(folders) and bool(inside[1]) and own


def _tiny(one: Window) -> bool:
    """Whether a window is too small for a user to work in."""
    return one.place[2] < 40 or one.place[3] < 20


def _stem(path: str) -> str:
    return path.rstrip("/").rsplit("/", 1)[-1].removesuffix(".app")


Front = tuple[int, Any]  # the program in front, and the window of it that has the keyboard


@dataclass
class Held:
    """A window kept in front, for a step or between them, and what to give back."""

    window: Window
    front: Front
    mouse: tuple[float, float]
    since: float


class MacOS(base.Backend):
    """`base.Backend` on a Mac. `mac`: the calls (`macos_calls.Mac`)."""

    def __init__(self, tell: Callable[[dict], None], mac: Any):
        self.tell, self.mac = tell, mac
        self.stop = threading.Event()
        self.again: Callable[[], object] = lambda: None
        self.onward: Callable[..., object] = lambda _window: None
        self.reader, self.hands = Reader(mac), Hands(mac, self.stop)
        # (each with what it said of itself as it was read)
        self.elements: dict[int, list[tuple[Any, Element]]] = {}
        self.frames: dict[int | None, Frame] = {}
        self.before: dict[int, Rect] = {}  # where a window was before it was maximized
        self.filled: dict[int, Rect | None] = {}  # ...and where macOS let it go then
        self.over: dict[int, bool] = {}  # (`_keyboard`)
        # What the Applications folder has under a name, as the judge was told it (`named`).
        self.menu: dict[str, tuple[list[str], list[str]]] = {}
        self.way = "behind"
        self.held: Held | None = None
        self.took = False  # the user took the front back: it is theirs till they are away
        # What a press may still bring to the front: the user's, the program pressed in, when that
        # was, when it was last looked for.
        self.late: tuple[Front, int, float, float] | None = None
        self.last: Any = None  # the element last pressed through its program
        self.light = Light(self._stopped, self._unshown)
        known = mac.processes()
        self.above = {pid for pid, _ in macos_calls.line(os.getpid(), known)}
        self.who = macos_calls.above(known, os.getpid())

    # --- the permissions -------------------------------------------------------------------

    def missing(self) -> list[str]:
        given = self.mac.access()
        lacking = [*lacks(given, self.who).values()]
        return [*lacking, f"{NO_WAY_AROUND}; {GOES[given]}"] if lacking else []

    def _need(self, permission: str) -> None:
        if why := lacks(self.mac.access(), self.who).get(permission):
            raise ComputerError(f"{why}. {NO_WAY_AROUND}")

    def _uses(self) -> bool:
        """Whether other programs may be read and pressed."""
        return self.mac.access()[0]

    # --- windows ---------------------------------------------------------------------------

    def _program(self, pid: int, known: dict[int, Process]) -> Program:
        ran = known[pid].path if pid in known else ""
        path = self.mac.app_path(pid) or ran
        # (the app's file, not the name it shows: that is in the user's language)
        name = _stem(path) or "a program macOS does not name"
        return Program(path, name, {_stem(path).casefold(), _stem(ran).casefold()})

    def _usable(self, one: Window, program: Program) -> bool:
        """Whether a window is a program's own to list: no panel, menu or part of the desktop."""
        if _tiny(one):
            return False
        special = program.prompt or (program.spotlight and one.place[3] > SPOTLIGHT_HIGH)
        return one.layer == 0 or special

    def windows(self) -> list[tuple[Target, str]]:
        known, front = self.mac.processes(), self.mac.front()
        listed: list[tuple[Target, str]] = []
        for one in self.mac.windows():
            program = self._program(one.pid, known)
            if not self._usable(one, program):
                continue
            left, top, width, height = (round(side) for side in one.place)
            where = f"{left},{top} {width}x{height}"
            if one.pid == front:  # (its front one alone)
                where, front = f"{where}, in front", 0
            listed.append((self._target(one, known), where))
        if self._uses():
            listed += [(self._target(one, known), "minimized") for one in self._minimized()]
        return listed

    def _minimized(self) -> list[Window]:
        away = [one for one in self.mac.windows(shown=False) if not one.shown and one.layer == 0]
        return [
            one
            for one in away
            if len(found := self._matching(one)) == 1 and self.mac.get(found[0], "AXMinimized")
        ]

    def beside(self, process: int) -> list[int]:
        """(One put away is there still, and Accessibility names it; one that was closed may stay
        in macOS' own list alone.)"""
        program = self._program(process, {})
        theirs = [one for one in self.mac.windows(shown=False) if one.pid == process]
        away = [one for one in theirs if not one.shown] if self._uses() else []
        return [
            *(o.id for o in self.mac.windows() if o.pid == process and self._usable(o, program)),
            *(one.id for one in away if one.layer == 0 and self._matching(one)),
        ]

    def _matching(self, one: Window) -> list[Any]:
        """The windows of its program that may be this one for Accessibility, which has no number
        for it: at the same place, by the same title where that tells."""
        found = [
            item
            for item in self.mac.get(self.mac.app(one.pid), "AXWindows") or ()
            if (at := self.mac.place(item)) is not None and _same(at, one.place)
        ]
        if len(found) > 1 and one.title:
            return [item for item in found if self.mac.get(item, "AXTitle") == one.title] or found
        return found

    def _window(self, one: Window) -> Any:
        """The window as Accessibility has it."""
        self._need(ACCESSIBILITY)
        found = self._matching(one)
        if len(found) == 1:
            return found[0]
        if found:
            raise ComputerError(
                "two windows of that program lie exactly over each other, and macOS does not say "
                "which is which: ask the user to move one"
            )
        raise ComputerError(
            "macOS lets nobody read or press that window: it may be a dialog of another one of "
            "that program (read that), or on another desktop"
        )

    def _found(self, window: int) -> Window:
        if (one := self.mac.window(window)) is None:
            raise ComputerError(f"no window has the id {window}: call computer_windows again")
        return one

    def _target(self, one: Window, known: dict[int, Process]) -> Target:
        """A window, with nothing of what is in it."""
        program = self._program(one.pid, known)
        title, address, name = one.title, "", program.name
        browser = self._browser(program.path)
        if self._uses() and len(found := self._matching(one)) == 1:
            said = self.mac.get(found[0], "AXTitle")
            title = said if isinstance(said, str) and said else title
            address = self._address(found[0]) if browser else ""
        # (whether Chromium's page of them says its address is not measured: its title counts too,
        # but where the page is one of the web's)
        page = bool(address) and not address.startswith("http")
        if (page and base.PASSWORD_TITLES.match(title)) or (
            name in SAVED_IN and title in SAVED_TITLES
        ):
            name = f"Passwords in {name}"  # (`base.KEEPERS`)
        return Target(
            window=one.id,
            title=short(title, 200),
            program=name,
            path=program.path,
            line=macos_calls.line(one.pid, known),
            shell=program.terminal or program.spotlight,
            system=program.prompt,
            # (its line of processes ends at a tmux or an ssh: the title is left there)
            hosts_koloni=one.pid in self.above or (program.terminal and KOLONIS in title),
            browser=browser,
            address=address,
            installed=installed(program.path),
        )

    def _browser(self, path: str) -> bool:
        """Whether a program is a browser, or made as one; True for one that is no app, where that
        cannot be told."""
        if not path.endswith(".app"):
            return True
        inside = os.path.join(path, "Contents", "Frameworks")
        return (
            _stem(path).casefold() in BROWSERS
            or path in self.mac.browsers()
            or any(os.path.isdir(os.path.join(inside, one)) for one in ENGINES)
        )

    def _others(self, one: Window, item: Any) -> list[int]:
        """The other window of its program that `item` is, or is in (a sheet: the one it is on). All
        of its others where macOS does not say, or no number is found for it."""
        top = item
        for _ in range(4):
            if top is None or self.mac.get(top, "AXRole") == "AXWindow":
                break
            top = self.mac.get(top, "AXParent")
        theirs = [other for other in self.mac.windows() if other.pid == one.pid]
        if top is not None:
            known = [other.id for other in theirs if self._matching(other) == [top]]
            if known:
                return [] if one.id in known else known
        return [other.id for other in theirs if other.id != one.id]

    def _address(self, window: Any) -> str:
        """The address of the page a browser's window shows; "" where it does not say."""
        said = str(self.mac.get(window, "AXDocument") or "")
        if said.startswith("file:"):  # (an editor made as a browser: the file it has open)
            said = ""
        waiting = [] if said else [window]
        for item in waiting:  # (grows as it goes)
            if self.mac.get(item, "AXRole") == "AXWebArea":
                said = self.mac.get(item, "AXURL")
                break
            if len(waiting) < 300:
                waiting += self.mac.get(item, "AXChildren") or ()
        return str(said or "")

    def target(
        self,
        window: int | None,
        element: int | None = None,
        x: float | None = None,
        y: float | None = None,
    ) -> Target:
        assert window is not None
        one = self._found(window)
        seen = self._target(one, self.mac.processes())
        program, seen.front = seen.program.casefold(), self._in_front(one)
        item = about = None
        if element is not None:
            about, item = self._about(window, element), self._item(window, element)[0]
        elif x is not None and y is not None:
            item, about = self.reader.reached(self._at(one, *self._frame(window).point(x, y)))
        elif self._uses():
            item = self._chosen(one)
            about = self.reader.about(item) if item is not None else None
        seen.outside = seen.browser and item is not None and self.reader.outside(item)
        if self.clicks and (element is not None or x is not None):
            about, seen.chooses = self._told(item, about, window, element)
        if about is not None:
            # (a terminal's screen is a text area to macOS: a click on it chooses no field)
            if seen.shell and about.kind == "text field" and program not in FIELDS:
                about.kind = "document"
            seen.kind, seen.name, seen.password = about.kind, about.name, about.password
        return seen

    def _goes(self, item: Any) -> tuple[Any, bool]:
        """What a plain press on an element goes to through its program, None for the mouse; and
        whether it is a row of a list, or in one that can be chosen. One chosen already, or pressed
        last, is the mouse's: choosing it does nothing."""
        whole = self.reader.whole(item)
        if whole is None:
            return None, item is not None and self.mac.get(item, "AXRole") == "AXRow"
        if self.mac.get(whole, "AXRole") != "AXRow":
            return whole, False
        done = whole == self.last or self.mac.get(whole, "AXSelected")
        return None if done else whole, True

    def _told(
        self, item: Any, about: Element | None, window: int, element: int | None
    ) -> tuple[Element | None, bool]:
        """What a single left press reaches, by the same rule as `press` goes by (`_goes`), and
        whether it only chooses a row (`base.Target.chooses`). Where the mouse clicks, what lies
        there is named."""
        goes, row = self._goes(item)
        if goes is None:
            if about and element is not None and self.mac.get(item, "AXRole") == "AXRow":
                # (the mouse clicks its middle; what cannot be told there is weighed as a point)
                there = self._at(self._found(window), *self._middle(window, element))
                about = self.reader.reached(there)[1] or replace(about, kind="")
            return about, False
        kind = getattr(self.reader.about(goes), "kind", "")
        return replace(about or Element("", "", False), kind=kind), row

    def _in_front(self, one: Window) -> bool:
        """Whether a window is the user's: its program's others are behind it."""
        if self.mac.front() != one.pid:
            return False
        chosen = self._uses() and self.mac.get(self.mac.app(one.pid), "AXFocusedWindow")
        return not (chosen and self._others(one, chosen))

    def _at(self, one: Window, x: float, y: float) -> Any:
        """What is at a point of a window, covered by another program or not."""
        if not self._uses():
            return None
        item = self.mac.at(self.mac.app(one.pid), x, y)
        if item is None or self.mac.get(item, "AXWindow") != self._window(one):
            return None
        return item

    def _chosen(self, one: Window) -> Any:
        """What has the keyboard in a window; None where that is not known."""
        item = self.mac.get(self.mac.app(one.pid), "AXFocusedUIElement")
        if item is None or self.mac.get(item, "AXWindow") not in self._matching(one):
            return None
        return item

    def _item(self, window: int, element: int) -> tuple[Any, Element]:
        known = self.elements.get(window, [])
        if not 1 <= element <= len(known):
            raise ComputerError("there is no such element: call computer_read on the window again")
        return known[element - 1]

    def _about(self, window: int, element: int) -> Element:
        item, read = self._item(window, element)
        was = read.name
        about = self.reader.about(item)
        if about is None:
            raise ComputerError("that element is gone: call computer_read on the window again")
        # (one of a menu is listed with the menu's name before its own)
        if about.kind == "menu item" and was.rsplit(" › ", 1)[-1] == about.name:
            about.name = was
        if about.name != was and about.kind in ("button", "menu item", "link"):
            raise ComputerError(
                f"element {element} is not the one it was: call computer_read on the window again",
                f'it was "{was}" and is "{about.name}" now',
            )
        return about

    # --- looking ---------------------------------------------------------------------------

    def _place(self, window: int | None) -> Rect:
        if window is None:
            return around(self.mac.screens())
        one = self._found(window)
        if not one.shown:
            raise ComputerError(
                "that window is minimized, hidden or on another desktop: restore it first "
                "(computer_window)"
            )
        return one.place

    def _frame(self, window: int | None) -> Frame:
        if (frame := self.frames.get(window)) is None:
            raise ComputerError("a point is one of a picture: call computer_look on the window")
        if frame.place != self._place(window):
            raise ComputerError("it was moved since the last picture of it: call computer_look")
        return frame

    def look(
        self, window: int | None, part: list[float] | None, hide: Callable[[Target], bool]
    ) -> Picture:
        self._need(SCREEN)
        self._late_back()
        whole = self._place(window)
        area = whole if part is None else self._part(self._frame(window), part)
        black: list[Rect] = []
        if window is None:
            with self.light.away():
                images = [(self.mac.picture(None, one), one) for one in self.mac.screens()]
                black = self._hidden(hide)
        else:
            images = [(self.mac.picture(window, whole), whole)]
        images = [(image, place) for image, place in images if image is not None]
        if not images:
            raise ComputerError("macOS gave no picture: is the screen locked, or the window gone?")
        # (a sharp screen has two pixels a point)
        sharp = max(self.mac.width(image) / place[2] for image, place in images)
        across = min(sharp, MOST_EDGE / max(area[2], area[3]))
        width, height = max(1, round(area[2] * across)), max(1, round(area[3] * across))

        def drawn(place: Rect) -> Rect:
            left, top = (place[0] - area[0]) * across, (place[1] - area[1]) * across
            return left, top, place[2] * across, place[3] * across

        png, dark = self.mac.drawn(
            *(width, height),
            *([(image, drawn(place)) for image, place in images], [drawn(one) for one in black]),
        )
        if part is None:
            self.frames[window] = Frame(whole, 1 / across)
        return Picture(png, width, height, BLACK if dark else "")

    @staticmethod
    def _part(frame: Frame, part: list[float]) -> Rect:
        left, top = frame.point(part[0], part[1])
        end = frame.place[0] + frame.place[2], frame.place[1] + frame.place[3]
        width = min(part[2] * frame.scale, end[0] - left)
        height = min(part[3] * frame.scale, end[1] - top)
        if width < 8 or height < 8:
            raise ComputerError("that part is too small, or not in the picture any more")
        return left, top, width, height

    def _hidden(self, hide: Callable[[Target], bool]) -> list[Rect]:
        """Where a window no agent looks at is, on any layer. All of it is black, with what lies
        over it too: which of the windows above are see-through is not known for certain."""
        known = self.mac.processes()
        return [one.place for one in self.mac.windows() if hide(self._target(one, known))]

    def read(self, window: int) -> list[str]:
        self._late_back()
        inside = self._inside(self._found(window))
        self.elements[window] = kept = []
        lines: list[str] = []
        more = asked = 0
        for element, about in inside:
            asked += 1
            if asked > MOST_ASKED:
                break
            if about is None or about.said:
                continue
            menu = about.kind == "menu item"
            line = element_line(
                about,
                menu or self.mac.get(element, "AXEnabled") is not False,
                not menu and bool(self.mac.get(element, "AXFocused")),
            )
            if line is None:
                continue
            if len(kept) >= MOST_ELEMENTS:
                more += 1
                continue
            kept.append((element, about))
            lines.append(f"[{len(kept)}] {line}")
        if not lines:
            lines.append("nothing in it can be read: look at it, or read it again in a moment")
        if asked > MOST_ASKED:
            lines.append("… and more, not looked at")
        return [*lines, f"… and {more} more, not listed"] if more > 0 else lines

    def _inside(self, one: Window) -> Iterator[tuple[Any, Element | None]]:
        """What is in a window, then what its program's menus hold; None for what does not show."""
        item, app = self._window(one), self.mac.app(one.pid)
        # (a program made with Electron says what is in it only once asked to; others know no such)
        self.mac.put(app, "AXManualAccessibility", True)
        # shortcut: a terminal's menus are not listed, since their Paste would run what nobody
        # sees; list them without it if a menu of one is wanted.
        terminal = self._program(one.pid, self.mac.processes()).terminal
        menus = () if terminal else self.reader.menus(app)
        for found in chain(self.reader.all(item, one.place), menus):
            if self.stop.is_set():
                raise Stopped("stopped")
            yield found

    def find(self, window: int, element: int | None, name: str | None) -> int:
        known = self.elements.setdefault(window, [])
        was = None if element is None else self._item(window, element)[1]
        wanted = short(was.name if was else name or "", 120).casefold()
        found = [
            (item, about)
            for item, about in islice(self._inside(self._found(window)), MOST_ASKED)
            if about is not None
            and about.name.casefold() == wanted
            and (was is None or about.kind == was.kind)
        ]
        if was is None:  # (a button's own words are a text of the same name)
            found = [one for one in found if one[1].kind not in LAYOUT] or found
            found = [one for one in found if not one[1].said] or found  # (nor its row's)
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

    # --- acting ----------------------------------------------------------------------------

    def _nap(self, seconds: float) -> None:
        if self.stop.wait(seconds):
            raise Stopped("stopped")

    def _pause(self) -> None:
        """Till the user has touched neither mouse nor keyboard for a moment; the bar and the chat
        say that it is waited for."""
        since, told = time.monotonic(), 0.0
        try:
            while self.hands.idle() < PAUSE or self.mac.held():
                now = time.monotonic()
                if now - since > PAUSE_MOST:
                    raise ComputerError(
                        "the user kept using the mouse and keyboard: press by an element's number "
                        "(computer_read), which needs neither, or say what is left to do"
                    )
                if not told or now - told > 10:
                    told = now
                    self._waits(True)
                self._nap(0.1)
        finally:
            if told:
                self._waits(False)

    def _waits(self, on: bool) -> None:
        self.tell({"event": "waiting" if on else "resumed"})
        self.light.waits(on)

    @contextlib.contextmanager
    def _borrowed(self, one: Window) -> Generator[None]:
        """The real mouse and keyboard, with that window in front: once the user pauses, what is
        aimed at looked at again, and all of it given back after - or, where windows are worked in
        in front (`leads`), kept there."""
        self._need(ACCESSIBILITY)
        if self.way == "call" and self.held is None:
            self._pause()
        if self._leads(one):
            try:
                self.again()
                yield
            finally:
                self.hands.release()
            return
        self._pause()
        mouse, front = self.mac.cursor(), self._fronted()
        self.held = Held(one, front, mouse, time.monotonic())  # (a touch takes it back at once)
        try:
            self._to_front(one)
            self.again()
            yield
        finally:
            self.hands.release()
            if not self._touched() and self.held is not None:
                self.held = None
                self._back(front)
                if self.hands.idle() > 0.5:  # (else the user has the mouse already)
                    self.mac.warp(*mouse)

    def leads(self, way: str) -> bool:
        if way == "behind":
            self._gives_back()
        elif not way:  # (the work is over: its window is left where it is)
            self.held = None
        self.way = way
        return way == "front" and self._uses() and (self.held is not None or self._free())

    def _free(self) -> bool:
        """Whether the front may be taken unasked: the user's hands rest."""
        needs = base.AWAY if self.took and self.way == "front" else PAUSE
        return self.hands.idle() >= needs and not self.mac.held()

    def _leads(self, one: Window, front: Front | None = None) -> bool:
        """The window brought to the front and kept there (`way`), the first time with what was in
        front before it (`front`, else what is now). False where it is worked in behind: so it is
        set, the user is at the computer, or macOS does not let it."""
        if self.way == "behind" or not self._uses() or self._touched():
            return False
        if self.held is None:
            if not self._free():
                return False
            self.held = Held(one, front or self._fronted(), self.mac.cursor(), time.monotonic())
        try:
            self._to_front(one)
        except ComputerError:
            self._gives_back()
            return False
        self.held.window, self.took, self.late = one, False, None
        return True

    def _touched(self) -> bool:
        """Whether the user used the mouse or keyboard since a window is held in front: then it is
        given back at once - but where they clicked into it, which leaves it to them."""
        held = self.held
        if held is None or self.hands.idle() >= time.monotonic() - held.since:
            return False
        self.took = True
        reached = self.hands.clicked(held.since) and self._under(*self.mac.cursor())[0]
        if reached and held.window.pid in reached:  # (they went there, or to its dialog)
            self.held = None
            self.hands.release()
        else:
            self._gives_back()
        if self.way == "front":
            self.tell({"event": "touched"})
        return True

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
            if self.mac.front() == held.window.pid:  # (else the user chose another)
                self._back(held.front)
            if self.hands.idle() > 0.5:  # (else the user has the mouse already)
                self.mac.warp(*held.mouse)

    def watched(self) -> bool:
        self._late_back()
        return (not self._touched() and self.held is not None) or self.late is not None

    def idle(self) -> float:
        return self.hands.idle()

    def _pressed_in(self, front: Front, worked: int) -> None:
        """After a press through a program: where that brought it to the front, the user's is there
        again - also where it comes a moment later (`_late_back`)."""
        if self.held is None:
            self._behind_again(front, worked)
            self.late = (front, worked, time.monotonic(), time.monotonic())

    def _late_back(self) -> None:
        if self.late is None:
            return
        front, worked, since, looked = self.late
        now = time.monotonic()
        self.late = (front, worked, since, now)
        # (they click in it or on the Dock, or switch by the keys: it is their choice. What they
        # type or click in their own program is not.)
        went = self.hands.clicked(looked) and front[0] not in self._under(*self.mac.cursor())[0]
        # (macOS goes there only as the key is up already: looked for a moment back)
        went = went or (
            self.mac.front() == worked and self.hands.switched(max(since, now - SWITCHES))
        )
        if went or now - since > LATE:
            self.late = None
        else:
            self._behind_again(front, worked)

    def _to_front(self, one: Window) -> None:
        if self._keyboard() == one.pid:
            if self._program(one.pid, {}).spotlight:
                return
            # (raised anew, it would close a menu or a rename box the step before opened)
            chosen = self.mac.get(self.mac.app(one.pid), "AXFocusedWindow")
            if chosen is not None and not self._others(one, chosen):
                return
        item = self._window(one)
        if self.mac.get(item, "AXMinimized"):
            self.mac.put(item, "AXMinimized", False)
        self.mac.put(item, "AXMain", True)
        self.mac.do(item, "AXRaise")
        if not self._front(one.pid):
            raise ComputerError(
                "macOS did not let that window take the keyboard: press by an element's number, or "
                "write into one (computer_read)"
            )

    def _front(self, pid: int) -> bool:
        """The program brought to the front."""
        for _ in range(10):
            if self._keyboard() == pid:
                return True
            self.mac.put(self.mac.app(pid), "AXFrontmost", True)
            time.sleep(0.1)
        return self._keyboard() == pid

    def _keyboard(self) -> int:
        """The program that what is typed now goes to: a prompt of macOS', Spotlight or another's
        panel (Raycast, 1Password) takes the keyboard with the user's program still in front."""
        above = [one for one in self.mac.windows() if one.layer]
        if any(one.pid not in self.over for one in above):  # (asked once of each program)
            known = self.mac.processes()
            for pid in {one.pid for one in above}:
                program = self._program(pid, known)
                self.over[pid] = program.prompt or program.spotlight
        for one in above:
            if self.over[one.pid] and one.place[3] > SPOTLIGHT_HIGH:
                return one.pid
        # (a page's field is of the browser's helper process; its window is of the browser)
        item = self.mac.get(self.mac.all, "AXFocusedUIElement")
        of = None if item is None else self.mac.get(item, "AXWindow") or item
        return (self.mac.pid(of) if of is not None else 0) or self.mac.front()

    def _fronted(self) -> Front:
        """What the user has in front."""
        pid = self.mac.front()
        item = self.mac.app(pid) if pid and self._uses() else None
        return pid, None if item is None else self.mac.get(item, "AXFocusedWindow")

    def _back(self, front: Front) -> None:
        """The program the user had in front, in front again, with the window they had there."""
        pid, window = front
        if pid and self.mac.front() != pid:
            self.mac.put(self.mac.app(pid), "AXFrontmost", True)
        if window is not None and self.mac.get(self.mac.app(pid), "AXFocusedWindow") != window:
            self.mac.put(window, "AXMain", True)
            self.mac.do(window, "AXRaise")

    def _behind_again(self, front: Front, worked: int) -> None:
        """Where a press brought its own program to the front, the user's is again."""
        if self.mac.front() == worked != front[0]:
            self._back(front)

    def _still(self, one: Window) -> None:
        """Only while the keyboard goes to that program - and to a window of it that agents use."""
        if self.stop.is_set():
            raise Stopped("stopped")
        self._untouched()
        if self._keyboard() != one.pid:
            raise ComputerError(
                "stopped part of the way: another window came to the front. Look before you go on"
            )
        for other in self._others(one, self.mac.get(self.mac.app(one.pid), "AXFocusedWindow")):
            self.onward(other)

    def _goes_on(self, one: Window) -> None:
        """After a key that may lead elsewhere (another tab, a dialog): what has the keyboard now is
        looked at again, once the program had a moment to go there.
        shortcut: one slower than that is seen at the next key alone."""
        self._nap(0.06)
        self._still(one)
        self.onward(one.id)

    def _reach(self, one: Window, x: float, y: float) -> None:
        """Only where a press at the point reaches that program."""
        others = self._reaches(one, x, y)
        if others is None:
            raise ComputerError(
                "another window covers that point: move one of them, or press by an element's "
                "number (computer_read)"
            )
        for other in others:
            _item, about = self.reader.reached(self.mac.at(self.mac.all, x, y))
            self.onward(other, about.kind if about else "")

    def _reaches(self, one: Window, x: float, y: float) -> list[int] | None:
        """What a press at the point reaches: [] for that window, others of its program for those,
        None for another program."""
        over, window, top = self._under(x, y)
        if one.pid not in over:
            return None
        if top is not None:
            return [] if top.id == one.id else [top.id]
        return self._others(one, window) if window is not None else []

    def _under(self, x: float, y: float) -> tuple[set[int], Any, Window | None]:
        """The programs a point of the screen is of, and its window there as Accessibility has it;
        else, where macOS names nothing, the one on top."""
        item = self.mac.at(self.mac.all, x, y)
        over = {self.mac.pid(item)} if item is not None else set()
        # (a page's part is of the browser's helper process; its window is of the browser)
        window = self.mac.get(item, "AXWindow") if item is not None else None
        if window is not None:
            over.add(self.mac.pid(window))
        if over - {0, self.light.pid}:  # (clicks go through the light)
            return over, window, None
        shown = (one for one in self.mac.windows() if one.pid != self.light.pid)
        top = next((one for one in shown if _holds(one.place, x, y)), None)
        return ({top.pid} if top else set()), None, top

    @contextlib.contextmanager
    def _clear(self, *points: tuple[float, float]) -> Generator[None]:
        """KOLONİ's bar out of the way of a press under it: its Stop is the user's to press."""
        bar = [
            one.place
            for one in self.mac.windows()
            if one.pid == self.light.pid and one.place[3] == BAR_HIGH
        ]
        if not any(_holds(place, *point) for place in bar for point in points):
            yield
            return
        with self.light.away():
            self._nap(0.1)
            yield

    def _middle(
        self, window: int, element: int, then: str = "scroll to it first"
    ) -> tuple[float, float]:
        at = self.mac.place(self._item(window, element)[0])
        if at is None or at[2] <= 0 or at[3] <= 0:
            raise ComputerError(f"that element is not on the screen: {then}")
        return at[0] + at[2] / 2, at[1] + at[3] / 2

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
        one = self._found(window)
        self._need(ACCESSIBILITY)
        point = None
        if element is None:
            assert x is not None and y is not None
            point = self._frame(window).point(x, y)
        if button == "left" and not double and not to:
            if point is None:
                item, what = self._item(window, element or 0)[0], f"element {element}"
            else:
                item, what = self._at(one, *point), "what is at the point"
            goes, row = self._goes(item)
            if point is not None:
                # (the one pressed so last may not have answered)
                goes = None if goes == self.last else goes
            elif goes is None and not row:
                goes = item
            if goes is not None and self._pressed(one, goes, point is not None or goes != item):
                return f"pressed {what}, the user's mouse left alone"
            if goes is not None and row:  # (nobody was asked about a click on what is in it)
                self.last = goes
                raise ComputerError(
                    "not pressed: that row did not let itself be chosen. Press it again, and it is "
                    "clicked with the mouse"
                )
        at = point or self._middle(window, element or 0)
        end = self._frame(window).point(*to) if to else None
        with self._borrowed(one), self._clear(at, *([end] if end else [])):
            self._reach(one, *at)
            if end:
                self._reach(one, *end)
                self._dragged(at, end)
                return "dragged"
            self.hands.move(*at)
            self._nap(0.04)
            for count in range(2 if double else 1):
                self._reach(one, *at)
                with self.hands.button(button, at, count + 1):
                    time.sleep(0.025)
                time.sleep(0.06)
            self._nap(0.12)
        what = f"element {element}" if element is not None else "the point"
        return f"{'double ' if double else ''}clicked {what} with the {button} button"

    def _pressed(self, one: Window, item: Any, by_mouse: bool) -> bool:
        """An element pressed through its program; False where it offers no way. `by_mouse`: one
        that fails so may still be pressed with the mouse."""
        if self.way == "front":
            self._leads(one)
        front, menu = self._fronted(), self.mac.get(item, "AXRole") == "AXMenuItem"
        try:
            with self._made_main(one) if menu else contextlib.nullcontext():
                pressed = self.reader.pressed(item)
                self._nap(0.15 if pressed else 0)
        except Stopped:
            raise
        except ComputerError:
            if by_mouse:
                return False
            raise
        if pressed:
            self.last = item
            self._pressed_in(front, one.pid)
        return pressed

    @contextlib.contextmanager
    def _made_main(self, one: Window) -> Generator[None]:
        """The window as its program's main one, which a command of a menu is for: looked at again
        as that, and the one that was main before made it again after.
        shortcut: that this brings no program to the front, and that a command follows it, is from
        Apple's documentation; correct it by what the first Mac shows."""
        app, item = self.mac.app(one.pid), self._window(one)
        was = self.mac.get(app, "AXMainWindow")
        if was != item and self.mac.front() == one.pid:  # (the user may be writing in that one)
            self._pause()
        try:
            if was != item:
                self.mac.put(item, "AXMain", True)
                self._nap(0.1)
            self.again()
            if self.mac.get(app, "AXMainWindow") != item:
                raise ComputerError(
                    "not pressed: a menu's command is for the program's main window, and that is "
                    "another one now. Bring this one to the front (computer_window), then read it "
                    "again"
                )
            yield
        finally:
            if was is not None and was != item:
                self.mac.put(was, "AXMain", True)

    def _dragged(self, at: tuple[float, float], end: tuple[float, float]) -> None:
        self.hands.move(*at)
        self._nap(0.06)
        with self.hands.drag(at):
            for step in range(1, 21):
                self._nap(0.012)
                self._untouched()
                x, y = (a + (b - a) * step / 20 for a, b in zip(at, end, strict=True))
                self.hands.move(x, y, dragged=True)
            self._nap(0.06)
        self._nap(0.12)

    def type(self, window: int, element: int | None, text: str) -> str:
        said = f"wrote {len(text)} characters"
        one = self._found(window)
        self._need(ACCESSIBILITY)
        if element is not None:
            item = self._item(window, element)[0]
            if self.way == "front":
                self._leads(one)
            front = self._fronted()
            if self.reader.written(item, text, self._about(window, element).password):
                self._pressed_in(front, one.pid)
                return f"{said} into element {element}, the user's keyboard left alone"
        if len(text) > base.MOST_TYPED:
            raise ComputerError(
                f"over {base.MOST_TYPED} characters are not typed one by one while the user waits "
                "for their keyboard: write into a field by its number, or into a file it opens"
            )
        with self._borrowed(one):
            if element is not None:
                if not self.mac.put(self._item(window, element)[0], "AXFocused", True):
                    raise ComputerError("that element takes no text")
                self._nap(0.08)
                self._still(one)
                self.hands.combination(["meta"], CODES["up"])
                self.hands.combination(["meta", "shift"], CODES["down"])
            moved = False
            # shortcut: macOS is asked a few things before each letter; ask less often if the first
            # Mac shows that the user waits long for their keyboard.
            for letter in text.replace("\r\n", "\n"):
                self._goes_on(one) if moved else self._still(one)
                if moved := letter in "\n\r\t":
                    self.hands.combination([], CODES["tab" if letter == "\t" else "enter"])
                else:
                    self.hands.letter(letter)
                time.sleep(PACE)
            self._nap(0.08)
        return said

    def keys(self, window: int, keys: str, times: int) -> str:
        one, pressed = self._found(window), self.hands.codes(keys)
        with self._borrowed(one):
            for count in range(times):
                self._goes_on(one) if count else self._still(one)
                self.hands.combination(*pressed)
            self._nap(0.1)
        return f"pressed {keys}{f' {times} times' if times > 1 else ''}"

    def scroll(
        self, window: int, x: float | None, y: float | None, dy: int, element: int | None = None
    ) -> str:
        one = self._found(window)
        if x is not None and y is not None:
            at = self._frame(window).point(x, y)
        elif element is not None:
            if self.reader.wheeled(self._item(window, element)[0]):
                raise ComputerError(base.WHEEL_SETS)
            at = self._middle(window, element, base.ONE_SHOWN)
        else:
            left, top, width, height = self._place(window)
            at = (left + width / 2, top + height / 2)
        with self._borrowed(one), self._clear(at):
            self._reach(one, *at)
            self.hands.move(*at)
            for _ in range(abs(dy)):
                self._still(one)
                self.hands.wheel(-WHEEL_LINES if dy > 0 else WHEEL_LINES)
                time.sleep(0.015)
            self._nap(0.15)
        return f"scrolled {'down' if dy > 0 else 'up'} {abs(dy)}"

    # --- windows moved, programs opened ----------------------------------------------------

    def window(self, window: int, action: str, place: dict[str, int]) -> str:
        one = self._found(window)
        if action == "close" and not self._uses():
            return self._quit(one)
        item = self._window(one)
        if action == "front":
            self._pause()
            self._touched()  # (one held till now is given back first)
            self.took, self.late = False, None
            # (else shown to the user, once: the work goes on behind)
            if self.way != "front" or not self._leads(one):
                self._to_front(one)
            return "it is in front now"
        if self.way == "front" and action in ("maximize", "restore", "move"):
            self._leads(one)
        front, done = self._fronted(), True
        if action == "close":
            button = self.mac.get(item, "AXCloseButton")
            done = button is not None and self.mac.do(button, "AXPress") in (0, WAITS)
        elif action == "minimize":
            done = self.mac.put(item, "AXMinimized", True)
        else:
            done = self._moved(one, item, action, place)
        if not done:
            raise ComputerError(f"that window does not let itself be asked to {action}")
        self._nap(0.4)
        if action == "maximize":
            self.filled[one.id] = self.mac.place(item)
        self._pressed_in(front, one.pid)
        if action != "close":
            return "done"
        left = self.mac.window(window)
        gone = left is None or not left.shown
        return "closed" if gone else "it was asked to close: it may ask something first"

    def _moved(self, one: Window, item: Any, action: str, place: dict[str, int]) -> bool:
        """A window moved; the size of its screen; or as it was before that, minimized or not."""
        if self.mac.get(item, "AXMinimized"):
            self.mac.put(item, "AXMinimized", False)
            if action == "restore":
                return True
        left, top, width, height = one.place
        if action == "move":
            size = max(place.get("width", width), 50), max(place.get("height", height), 50)
            return self.mac.move(item, (place.get("left", left), place.get("top", top), *size))
        if action == "restore":
            return (was := self.before.pop(one.id, None)) is None or self.mac.move(item, was)
        filled = self.filled.get(one.id)
        if filled is None or not _same(filled, one.place):  # (else it is maximized already)
            self.before[one.id] = one.place
        # (macOS keeps it under the menu bar by itself; its own full screen is another desktop)
        screens = self.mac.screens()
        x, y = left + width / 2, top + height / 2
        return self.mac.move(item, next((s for s in screens if _holds(s, x, y)), screens[0]))

    def _quit(self, one: Window) -> str:
        """A window closed with no Accessibility: its program asked to quit, where it has no other
        window, and is none that may show KOLONİ's own page unseen. (A minimized one, one on another
        desktop and one that was closed are all the same to macOS' list: each counts.)"""
        theirs = [w for w in self.mac.windows(shown=False) if w.pid == one.pid and not _tiny(w)]
        path = self.mac.app_path(one.pid)
        if path.endswith(".app") and self._browser(path):
            raise ComputerError(f"{lacks((False, True), self.who)[ACCESSIBILITY]}. {NO_WAY_AROUND}")
        if not one.shown or any(w.id != one.id for w in theirs):
            raise ComputerError(
                "not closed: that program has, or may have, another window (minimized, or on "
                "another desktop), and without the permission Accessibility KOLONİ can only end "
                "all of it. Ask the user to close it"
            )
        if not self.mac.quit(one.pid):
            raise ComputerError("that program did not take being asked to quit")
        self._nap(1.0)
        gone = self.mac.window(one.id) is None
        return "closed" if gone else "its program was asked to quit: it may ask something first"

    def open(
        self, program: str, arguments: str, folder: str
    ) -> tuple[str, tuple[int, int] | None, list[Target]]:
        try:
            words = shlex.split(arguments)
        except ValueError as exc:
            raise ComputerError(f"the arguments cannot be read ({exc})") from None
        front, running = self._fronted(), self.mac.processes()
        before, since = {one.id for one in self.mac.windows()}, time.monotonic()
        there = {one.id for one in self.mac.windows(shown=False)}  # (put away ones too)
        web, ids, others = _web(program, words), [], []
        path = web or os.path.expanduser(program)
        if not web and not os.path.isabs(path):
            ids, others = self.menu.pop(program, None) or self._listed(program)
            path = ids[0] if ids else ""
        also = ", ".join(others[:8])
        has = f"; {APPS} has other names" if others else ""
        if not web and not os.path.exists(path):
            raise ComputerError(f"{program}: macOS could not find it{has}", also)
        ran, pid, why = None if web else _started(path, words, folder), 0, ""
        if ran is None:
            pid, why = self.mac.open(path, words)
        if why:
            raise ComputerError(f"{program}: {why}{has}", also)
        pid = ran.pid if ran is not None else pid
        came: list[Window] = []
        try:
            came = self._waited(program, ran, pid, (before, there))
        finally:  # (some programs come to the front all the same; the user may have gone elsewhere)
            untouched = self.hands.idle() > time.monotonic() - since
            led = bool(came) and self.way == "front" and self._leads(came[0], front)
            if not led and self._uses():
                self._came_behind(front, came, untouched)
        # (one that was open already is the user's; so is one macOS does not name)
        known = self.mac.processes()
        new = known.get(pid) if pid not in running else None
        said = f"macOS was asked to open {program}"
        if len(ids) > 1:
            said += f" (the first of {len(ids)} apps of that name in {APPS})"
        if self.way == "front" and not self._uses():
            said += f"; it is not kept in front: {lacks((False, True), self.who)[ACCESSIBILITY]}"
        said += f"\n{APPS[0].upper()}{APPS[1:]} also has: {also}" if others else ""
        opened = [self._target(one, known) for one in came]
        for one in opened:
            # (what a program started now starts is its; not what one that ran before did - nor is
            # a program the user had open, which macOS chose for a file or an address)
            line = one.line if ran is not None else one.line[:1]
            asked = bool(new) or path.rstrip("/").endswith(".app")
            one.opened = asked and pid in (each for each, _started in line)
            one.before = one.window in there
        return said, (pid, new.started) if new else None, opened

    def _came_behind(self, front: Front, came: list[Window], untouched: bool) -> None:
        if untouched or self.mac.front() in {one.pid for one in came}:
            self._back(front)
        if came:
            self._pressed_in(front, came[0].pid)

    def _waited(
        self,
        program: str,
        ran: subprocess.Popen | None,
        pid: int,
        before: tuple[set[int], set[int]],
    ) -> list[Window]:
        """The windows that came as a program opened, or else the one it had. `before`: what was on
        the screen, and what there was at all."""
        shown, there = before
        came: list[Window] = []
        had: list[int] = []
        since = time.monotonic()
        while not came and time.monotonic() - since < (COMES_AGAIN if had else COMES_WITHIN):
            self._nap(0.2)
            if ran is not None and (code := ran.poll()):
                raise ComputerError(
                    f"{program} ended at once (exit code {code}): run it as a command to see why"
                )
            came = self._came(shown)
            # (macOS names the program it opened, one that ran already too)
            had = [one for one in self.beside(pid) if one in there] if pid else []
        self._nap(0.4)
        came = self._came(shown)  # (one that only said hello is gone, and it has its title)
        return came or [one for one in map(self.mac.window, had[:1]) if one is not None]

    def named(self, program: str) -> list[str]:
        self.menu = {program: self._listed(program)}
        return self.menu[program][0]

    def _listed(self, program: str) -> tuple[list[str], list[str]]:
        """The apps of that name, by their paths, the one that is opened first; the names beside
        them that hold it."""
        if "/" in program or ":" in program:  # (a path, an address)
            return [], []
        name = program.removesuffix(".app")
        ids, others = start_menu.found(name, self.mac.programs)
        # (an app's file may have another name than Finder shows: "Notes")
        path = "" if ids else self.mac.app_named(name) or shutil.which(program)
        return [path] if path else ids, others

    def _came(self, before: set[int]) -> list[Window]:
        """The windows on the screen that were not there before: an app that was open with none, or
        with one put away, shows that again. shortcut: all of a desktop (Space) the user goes to
        meanwhile count too; ask for the opened program's own if that is seen to mislead."""
        new = [one for one in self.mac.windows() if one.id not in before]
        known = self.mac.processes() if new else {}
        return [one for one in new if self._usable(one, self._program(one.pid, known))]

    # --- the bar and the light ---------------------------------------------------------------

    def show(self, words: str, light: bool) -> None:
        self.light.show(words, light)

    def _stopped(self) -> None:
        """Stop pressed: not a key more, whatever KOLONİ is at."""
        self.stop.set()
        self.release()
        self.tell({"event": "stop"})

    def _unshown(self, why: str, keys: bool) -> None:
        self.tell({"event": "unshown", "why": why, "keys": keys})

    def forget(self) -> None:
        self.elements.clear()
        self.frames.clear()

    def release(self) -> None:
        self.hands.release()


def _web(program: str, words: list[str]) -> str:
    """The address to open; "" for what is none."""
    if not base.ADDRESS.match(program):
        return ""
    if words:
        raise ComputerError("not opened: an address takes no arguments")
    # (as Windows makes of it; macOS opens none without its kind)
    return f"http://{program}" if program.casefold().startswith("www.") else program


def _started(path: str, words: list[str], folder: str) -> subprocess.Popen | None:
    """A program that is a plain file, started in the project; None for what is not one."""
    if not (os.path.isfile(path) and os.access(path, os.X_OK)):
        return None
    try:
        return subprocess.Popen(  # noqa: S603  (held to what run_command is before it comes here)
            [path, *words],
            cwd=folder,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError:  # (a document that a disk calls a program)
        return None


class Without(base.Backend):
    """A Mac with no PyObjC beside KOLONİ: it says so, and does nothing."""

    def __init__(self, why: str):
        self.stop = threading.Event()
        self.again: Callable[[], object] = lambda: None
        self.onward: Callable[..., object] = lambda _window: None
        self.why = why

    def missing(self) -> list[str]:
        return [self.why]

    def windows(self) -> list[tuple[Target, str]]:
        return []

    def _cannot(self, *_args: Any, **_more: Any) -> Any:
        raise ComputerError(self.why)

    target = look = read = press = type = keys = scroll = window = open = _cannot

    def show(self, words: str, light: bool) -> None:
        """Nothing is used: no bar."""

    def forget(self) -> None:
        """Nothing is kept."""

    def release(self) -> None:
        """Nothing is held down."""


def make(tell: Callable[[dict], None]) -> base.Backend:
    """The computer, on this system."""
    macos_calls.sweep()
    try:
        return MacOS(tell, macos_calls.Mac())
    except ImportError as exc:
        return Without(NO_PACKAGE.format(why=exc))
