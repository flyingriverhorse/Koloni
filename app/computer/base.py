"""What using a computer is on every system: the interface a system's module gives (`Backend`),
what an action is aimed at (`Target`), the names of keys, and the few decisions that are code -
what no agent uses at any level (`never`), and which steps are put to Full auto's judge (`weighs`:
by what the thing is, never by the words on it - those are the judge's to read).

Carried from Kovan (`desktop/mod.rs`, `policy.rs`; AGPL-3.0, the same owner). Knows no system.
"""

import os
import sys
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol

# The systems with a module here; elsewhere the tools are offered to nobody.
SYSTEMS = ("win32", "darwin")
FAKE = "KOLONI_COMPUTER_FAKE"  # (tests: a script run as the helper process)


def supported() -> bool:
    """Whether KOLONİ can use the computer it runs on."""
    return bool(os.environ.get(FAKE)) or sys.platform in SYSTEMS


class ComputerError(Exception):
    """What could not be done, in the words its agent is told."""


class Stopped(ComputerError):
    """The work was stopped while it was under way."""


@dataclass
class Target:
    """What an action would reach, as it is now."""

    window: int = 0
    title: str = ""
    program: str = ""  # its name, as the user knows it
    path: str = ""  # what tells it from another program of that name
    # The process that shows the window and those above it, nearest first: (id, when it started).
    line: list[tuple[int, int]] = field(default_factory=list)
    shell: bool = False  # what is typed into it runs as a command (a terminal, a Run box)
    system: bool = False  # the system's own prompt for a password or an administrator's yes
    hosts_koloni: bool = False  # the terminal KOLONİ itself runs in
    address: str = ""  # a browser's: the page's address, where the system could read it
    kind: str = ""  # the element's kind (`KINDS`), "" where there is none or it is not known
    name: str = ""  # the words on it
    password: bool = False


# The kinds of element, in every system's list.
KINDS = (
    "button",
    "text field",
    "text",
    "check box",
    "radio button",
    "combo box",
    "link",
    "list item",
    "list",
    "menu item",
    "menu bar",
    "tab",
    "tree item",
    "document",
    "slider",
    "row",
    "title bar",
    "image",
    "group",
    "pane",
    "item",
)

# --- what no agent uses, at any level --------------------------------------------------------

# Programs that keep passwords, by their file's name without its ending, spaces and marks off.
# shortcut: one not named here, and a browser's own page of saved passwords, are not known for
# one; add it when seen (a password field's own text is never read anywhere).
KEEPERS = (
    "1password",
    "bitwarden",
    "dashlane",
    "enpass",
    "keepass",
    "keeperpassword",
    "lastpass",
    "nordpass",
    "passwordsafe",
    "protonpass",
    "pwsafe",
    "roboform",
    "stickypassword",
    "keychainaccess",
    "passwords",
)
KOLONIS = "it shows KOLONİ's own page: only the user presses its cards and settings"
KEEPER = "it is a password manager: no agent looks at one or uses it"
SYSTEMS_OWN = "it is the system's own question for a password or an administrator's yes"
HOSTS = "KOLONİ itself runs in that terminal"


def never(one: Target, port: int) -> str | None:
    """Why no agent looks at or uses this window at any level, or None. `port`: KOLONİ's own."""
    if one.system:
        return SYSTEMS_OWN
    plain = "".join(c for c in one.program.casefold() if c.isalnum())
    if any(plain.startswith(keeper) for keeper in KEEPERS):
        return KEEPER
    # (Its page's title is KOLONİ's own, always; an address with its port is a page of it too,
    # one that shows no title - its API's.)
    places = [f"{host}:{port}" for host in ("127.0.0.1", "localhost", "[::1]")]
    if one.title.startswith("KOLONİ") or any(
        place in text.casefold() for place in places for text in (one.title, one.address)
    ):
        return KOLONIS
    return HOSTS if one.hosts_koloni else None


# --- keys ------------------------------------------------------------------------------------

MODIFIERS = {
    "ctrl": "ctrl",
    "control": "ctrl",
    "shift": "shift",
    "alt": "alt",
    "option": "alt",
    "win": "meta",
    "windows": "meta",
    "super": "meta",
    "cmd": "meta",
    "command": "meta",
    "meta": "meta",
}
KEYS = {
    "return": "enter",
    "escape": "esc",
    "del": "delete",
    "page_up": "pageup",
    "page_down": "pagedown",
    "+": "plus",
    **{
        name: name
        for name in (
            *("enter", "esc", "tab", "space", "backspace", "delete", "insert", "home", "end"),
            *("pageup", "pagedown", "left", "right", "up", "down", "menu", "plus"),
        )
    },
    **{f"f{n}": f"f{n}" for n in range(1, 25)},
}
# Keys that only move about, alone or with shift.
MOVES = frozenset(
    ("esc", "tab", "home", "end", "pageup", "pagedown", "left", "right", "up", "down")
)


def combo(keys: str) -> tuple[tuple[str, ...], str]:
    """A combination ("ctrl+shift+s") as its modifiers and its key, each by one name; the key "" for
    a modifier alone. ComputerError for a key there is none of."""
    text = keys.strip().casefold()
    text = "plus" if text == "+" else text.removesuffix("++") + "+plus" * text.endswith("++")
    mods: list[str] = []
    key = ""
    for part in (one.strip() for one in text.split("+")):
        if part in MODIFIERS and not key:
            mods.append(MODIFIERS[part])
        elif not key and (part in KEYS or len(part) == 1):
            key = KEYS.get(part, part)
        else:
            raise ComputerError(
                f"no such key: {keys!r}. Give one at a time, such as enter, ctrl+s or alt+f4"
            )
    return tuple(dict.fromkeys(mods)), key


# --- what is put to the judge ----------------------------------------------------------------

# What a single left press only goes into or opens to view.
VIEWS = ("text field", "tab")


def weighs(op: str, args: dict, one: Target) -> str | None:
    """What a step does, in words for Full auto's judge, where it may be one that cannot be taken
    back: any press but of a field or a tab, a key but one that moves about, a line end or a
    password typed, text typed with no field to go into, a window closed. None: nothing to weigh."""
    what = f'the {one.kind or "point"} "{one.name}"' if one.name else "a point with no name on it"
    if op == "press":
        if args.get("to"):
            return f"drag from {what}"
        if one.kind in VIEWS and not (args.get("button") == "right" or args.get("double")):
            return None
        return f"press {what}"
    if op == "keys":
        mods, key = combo(args["keys"])
        if key in MOVES and set(mods) <= {"shift"}:
            return None
        on = f" with {what} chosen" if one.name else ""
        return f"press the keys {args['keys']}{on}"
    if op == "type":
        if one.password:
            return "type into a password field"
        if "\n" in args["text"] or "\r" in args["text"]:
            return f"type a line end (the Enter key) into {what}"
        return None if one.kind in ("text field", "document", "combo box") else f"type into {what}"
    if op == "window" and args.get("action") == "close":
        return "close the window: what is not saved in it may be lost"
    return None


# --- a system's module -----------------------------------------------------------------------


@dataclass
class Picture:
    """A picture of a window or of the screen, PNG."""

    png: bytes
    width: int
    height: int


class Backend(Protocol):
    """What a system's module does (`make(tell)` in it returns one). Every call comes on one
    thread, the helper's main one; `release` and `stop.set()` on another. A window is named by
    its number from `windows`; an element by its number in that window's last `read`; a point by its
    pixel in that window's last `look` (window None: in the whole screen's). What cannot be done
    raises ComputerError in words for the agent; a wait looks at `stop` and raises Stopped."""

    stop: threading.Event
    # Called by the module once it took the real mouse or keyboard, just before it uses them: the
    # window is looked at again there, since the user's pause was waited for. It raises.
    again: Callable[[], object]

    def missing(self) -> list[str]:
        """What it cannot do here now and why, a sentence each (a permission not given)."""
        ...

    def windows(self) -> list[tuple[Target, str]]:
        """The open windows, the front one first, and where each is ("10,10 800x600")."""
        ...

    def target(
        self,
        window: int | None,
        element: int | None = None,
        x: float | None = None,
        y: float | None = None,
    ) -> Target:
        """What a step there reaches: the element or the point's; with neither, what has the
        keyboard in that window. An element that is gone, or not the one read, raises."""
        ...

    def look(
        self, window: int | None, part: list[float] | None, hide: Callable[[Target], bool]
    ) -> Picture:
        """A picture of a window, covered or not; of the whole screen (None) with every window
        `hide` says yes to blacked out. `part`: left, top, width, height in the last picture, shown
        larger; the points stay those of the picture it is of."""
        ...

    def read(self, window: int) -> list[str]:
        """What is in a window, a line an element: "[3] button "Save"", numbered from 1. A password
        field's text is never read."""
        ...

    def press(
        self,
        window: int,
        element: int | None,
        x: float | None,
        y: float | None,
        button: str,
        double: bool,
        to: list[float] | None,
    ) -> str: ...

    def type(self, window: int, element: int | None, text: str) -> str:
        """Into an element: in place of what it held. With none: where the keyboard is."""
        ...

    def keys(self, window: int, keys: str, times: int) -> str: ...

    def scroll(self, window: int, x: float | None, y: float | None, dy: int) -> str: ...

    def window(self, window: int, action: str, place: dict[str, int]) -> str: ...

    def open(self, program: str, arguments: str, folder: str) -> tuple[str, tuple[int, int] | None]:
        """Opens a program or a file behind the user's window: what is said of it, and the process
        it started (id, when it started) where it is known."""
        ...

    def show(self, words: str, light: bool) -> None:
        """The bar with `words` and Stop, and the light at the edges of the screens (`light`);
        neither is in a picture, and both go as the helper ends. Its Stop, and the stop keys, call
        `tell({"event": "stop"})`."""
        ...

    def forget(self) -> None:
        """Another agent begins: the numbers and the pictures of the last one are not its."""
        ...

    def release(self) -> None:
        """No key or button stays down (from any thread, at any time)."""
        ...
