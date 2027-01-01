"""What using a computer is on every system: the interface a system's module gives (`Backend`),
what an action is aimed at (`Target`), the names of keys, and the few decisions that are code -
what no agent uses at any level (`never`), and which steps are put to Full auto's judge (`weighs`:
by what the thing is, never by the words on it - those are the judge's to read).

Carried from Kovan (`desktop/mod.rs`, `policy.rs`; AGPL-3.0, the same owner). Knows no system.
"""

import os
import re
import sys
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol
from urllib.parse import urlsplit

# The systems with a module here; elsewhere the tools are offered to nobody.
SYSTEMS = ("win32", "darwin")
MAC = sys.platform == "darwin"
# A reading of no more lines says next to nothing: the window still loads, or draws its controls.
FEW = 3
# Characters typed one by one while the user waits for their keyboard: two of Windows' steps of
# 16 ms each, three where its stamp comes late, so 13 to 19 s.
MOST_TYPED = 400
AWAY = 60.0  # s without a touch of mouse or keyboard after which the user counts as away
# What `open` takes for an address, not a program or a file. (Never a drive: that is one letter.)
ADDRESS = re.compile(r"^(?:[a-z][a-z0-9+.-]+:|www\.)", re.IGNORECASE)
FAKE = "KOLONI_COMPUTER_FAKE"  # (tests: a script run as the helper process)


def supported() -> bool:
    """Whether KOLONİ can use the computer it runs on."""
    return bool(os.environ.get(FAKE)) or sys.platform in SYSTEMS


class ComputerError(Exception):
    """What could not be done, in the words its agent is told. `seen`: what of it a window said (the
    name of a button), handed on as data, never among KOLONİ's own words."""

    def __init__(self, why: str, seen: str = ""):
        super().__init__(why)
        self.seen = seen


class Stopped(ComputerError):
    """The work was stopped while it was under way."""


@dataclass
class Target:
    """What an action would reach, as it is now."""

    window: int = 0
    title: str = ""
    program: str = ""  # its name, as the user knows it
    # What tells it from another program of that name; "" where the system does not let KOLONİ see
    # which program it is.
    path: str = ""
    # The process that shows the window and those above it, nearest first: (id, when it started).
    line: list[tuple[int, int]] = field(default_factory=list)
    # A terminal's that is handed the consoles of programs it did not start: the process each
    # console it shows says for its own, as in `line`, and whether that is the program in it, not
    # the helper that serves the console.
    consoles: list[tuple[int, int, bool]] = field(default_factory=list)
    shell: bool = False  # what is typed into it runs as a command (a terminal, a Run box)
    system: bool = False  # the system's own prompt for a password or an administrator's yes
    hosts_koloni: bool = False  # the terminal (an editor's too) KOLONİ itself runs in
    address: str = ""  # a browser's: the page's address, where the system could read it
    kind: str = ""  # the element's kind (`KINDS`), "" where there is none or it is not known
    name: str = ""  # the words on it
    password: bool = False
    stands: str = ""  # a slider's number and range, as far as they are known
    chooses: bool = (
        False  # a press only chooses it (a row), through its program: nothing is clicked
    )
    # Whether the window is in front: of one behind, what has the keyboard may be named wrongly.
    front: bool = True
    # A browser, or a program made as one: what is let through in it is let through by `site`.
    browser: bool = True
    outside: bool = False  # in a browser's own bars and prompts, as far as is known; not in a page
    # Of a window `open` gives: whether the system says it is the opened program's, one that ran
    # before too; never by a guess.
    opened: bool = False
    before: bool = False  # ...and one that was there before: no new one came
    # One of the programs the user has, by the system's own place for them (Windows' Start menu, a
    # Mac's Applications folders), but no language's own, which runs the project's code.
    installed: bool = False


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
    "spinner",
    "row",
    "title bar",
    "image",
    "group",
    "pane",
    "item",
)

# What the wheel over it sets, where nothing scrolls: `type` and `press` do that, and are weighed.
WHEELED = ("slider", "spinner", "combo box")
WHEEL_SETS = (
    "not scrolled: the wheel over a slider, a spinner or a combo box would change it. Scroll by an "
    "element beside it. To set it, press or drag it, or on Windows write a slider's number"
)
ONE_SHOWN = "scroll by one that is, in the same list or page"

# --- what no agent uses, at any level --------------------------------------------------------

# Programs that keep passwords, by their file's name without its ending, spaces and marks off.
# shortcut: one not named here is not known for one; add it when seen (a password field's own text
# is never read anywhere).
KEEPERS = (
    "1password",
    "authy",
    "bitwarden",
    "dashlane",
    "enpass",
    "keepass",
    "keeweb",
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
# The browsers' own pages of saved passwords and cards, and the web's best known ones, by address
# (an address bar may leave its https:// out); by the title where the address could not be read
# (English only: `Target.address` is the way they are known).
# shortcut: one not named here is not known for one; add it when seen. Of 1Password's, where each
# team has an address of its own, the public ones are named instead: add one that is missed.
PASSWORD_PAGES = re.compile(
    r"^(?:about:logins|(?:chrome|edge|brave|vivaldi|opera)://"
    r"(?:password-manager|wallet|settings/(?:passwords|payments|autofill))"
    r"|(?:https?://)?(?:passwords\.google\.com|vault\.bitwarden\.(?:com|eu)"
    r"|(?!(?:www|support|blog|developer|start|status|releases|downloads|community)\.1p)"
    r"(?:[\w-]+\.)+1password\.(?:com|eu|ca)|app\.dashlane\.com|pass\.proton\.me"
    r"|app\.nordpass\.com|online\.roboform\.com"
    r"|vault\.(?:zoho\.(?:com|eu|in|com\.au|jp|sa|uk|com\.cn)|zohocloud\.ca)"
    r"|(?:www\.)?lastpass\.(?:com|eu)/vault|govcloud\.keepersecurity\.us/vault"
    r"|(?:www\.)?keepersecurity\.(?:com|eu|com\.au|ca|jp)/vault)(?=[:/?#]|$))",
    re.IGNORECASE,
)
PASSWORD_TITLES = re.compile(
    r"^(?:(?:google |microsoft )?password manager"
    r"|settings [-–] (?:passwords|payment methods)|about:logins) ?(?:-|–|—|$)",
    re.IGNORECASE,
)
# KOLONİ's page's title in a browser's: alone, with how many wait before it, with the browser's
# name or its other tabs after it ("KOLONİ ve 3 sayfa daha - Edge") - not a file's that begins so.
OWN_TITLE = re.compile(r"^(?:\(\d+\+?\) *)?KOLONİ(?:$| *[-–—|]| \D{1,20}\d+ )")
EXTENSION = re.compile(r"^[a-z-]+-extension://", re.IGNORECASE)  # (a browser's: its own page)
KOLONIS = "it shows KOLONİ's own page: only the user presses its cards and settings"
KEEPER = "it is a password manager: no agent looks at one or uses it"
SYSTEMS_OWN = "it is the system's own question for a password or an administrator's yes"
HOSTS = "KOLONİ itself runs in it"
UNSEEN = "the system does not say which program it is: it runs as administrator, say"


def never(one: Target, port: int) -> str | None:
    """Why no agent looks at or uses this window at any level, or None. `port`: KOLONİ's own."""
    if one.system:
        return SYSTEMS_OWN
    plain = "".join(c for c in one.program.casefold() if c.isalnum())
    if any(plain.startswith(keeper) for keeper in KEEPERS):
        return KEEPER
    if PASSWORD_PAGES.match(one.address) or (not one.address and PASSWORD_TITLES.match(one.title)):
        return KEEPER
    titled = "".join(c for c in one.title.casefold() if c.isalnum())
    if EXTENSION.match(one.address) and any(keeper in titled for keeper in KEEPERS):
        return KEEPER
    # (the terminal it runs in is given its page's title: `app.main.name_window`)
    if one.hosts_koloni or (one.shell and OWN_TITLE.match(one.title)):
        return HOSTS
    # (An address with its port, by any name of this machine's, is a page of it too - one that
    # shows no title, its API's.)
    at_port = re.compile(rf":{port}(?!\d)")
    if OWN_TITLE.match(one.title) or at_port.search(one.title) or at_port.search(one.address):
        return KOLONIS
    return None if one.path else UNSEEN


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

# What a single left press only goes into, chooses or opens to view.
VIEWS = ("text field", "tab", "list item", "tree item", "row", "combo box", "menu bar")
# What a terminal is made of: a press there only brings it the keyboard.
TERMINALS_OWN = ("", "text", "document", "pane", "group", "item")


def is_line(op: str, args: dict, one: Target) -> bool:
    """Whether a step in a terminal only goes to its line, which is judged as the command it is."""
    if op == "type":
        return True
    if op == "press":
        return one.kind in TERMINALS_OWN and not args.get("to")
    return op == "keys" and set(combo(args["keys"])[0]) <= {"shift"}


def presses(op: str, args: dict) -> bool:
    """Whether a button that has the keyboard would be pressed by it: enter, space, or a text that
    holds one."""
    if op == "keys":
        return combo(args["keys"])[1] in ("enter", "space")
    return op == "type" and any(one in args["text"] for one in " \n\r")


FILES = ("explorer.exe", "finder")  # the systems' file managers


def _for_good(op: str, args: dict) -> bool:
    """Whether a step closes a window or a tab, by its keys too (alt+f4, ctrl+w, ctrl+q), or deletes
    past the bin (a Mac's backspace with cmd and alt; with cmd and shift it empties the bin)."""
    if op == "keys":
        mods, key = combo(args["keys"])
        if key in ("delete", "backspace"):
            mac = "meta" in mods and ("alt" in mods or "shift" in mods)
            return mac or (key == "delete" and "shift" in mods)
        return key in ("f4", "w", "q") and bool({*mods} - {"shift"})
    return op == "window" and args.get("action") == "close"


# A browser's empty page whose address says all that is in it. (Not about:blank: a site may open one
# and write its own page into it, with the same address and no title.)
EMPTY = "data:,"
# This computer's own address, as an address bar shows it without its http://.
LOCAL = re.compile(r"(?:localhost|127\.0\.0\.1|\[::1\])(?::\d+)?(?:[/?#]|$)", re.IGNORECASE)


def site(one: Target) -> str:
    """The site a browser's window shows ("https://example.com"), `EMPTY` for that page: what is let
    through there is for no site; "" where it is not known."""
    if (address := one.address) == EMPTY:
        return address
    try:
        parts = urlsplit(f"http://{address}" if LOCAL.match(address) else address)
    except ValueError:
        return ""
    host = parts.netloc.rpartition("@")[2].casefold()
    return f"{parts.scheme}://{host}" if parts.scheme == "file" or (parts.scheme and host) else ""


def place(op: str, args: dict, one: Target) -> str:
    """What the judge's yes to work without a question at each step holds for: the program, in a
    browser the site's pages and the address bar. "" where each step is asked, whatever it said:
    a page whose address could not be read, a browser's own prompts, a terminal, a password, closing
    a window."""
    password = one.password and op in ("type", "keys")
    if _for_good(op, args) or password or one.shell:
        return ""
    if one.browser and (one.outside or not site(one)):
        return ""
    return f"{one.path} {site(one)}".rstrip()


def clicks(op: str, args: dict) -> bool:
    """Whether a step is a single press with the left button."""
    other = args.get("button") == "right" or args.get("double") or args.get("to")
    return op == "press" and not other


def weighs(op: str, args: dict, one: Target) -> str | None:
    """What a step does, in words for Full auto's judge, where it may be one that cannot be taken
    back: any press but of a field or a tab, a key but one that moves about or selects, a line
    end or a password typed, text typed with no field to go into, a window closed. None: nothing to
    weigh."""
    if one.shell and is_line(op, args, one):
        return None
    what = f'the {one.kind or "point"} "{one.name}"' if one.name else "a point with no name on it"
    if op == "press":
        if args.get("to"):
            return f"drag from {what}"
        if (one.kind in VIEWS or one.chooses) and clicks(op, args):
            return None
        return f"press {what}"
    if op == "keys":
        mods, key = combo(args["keys"])
        if key in MOVES and set(mods) <= {"shift"}:
            return None
        # (select all, find; a Mac's ctrl is for other things)
        if key in ("a", "f") and (mods == ("meta",) or (mods == ("ctrl",) and not MAC)):
            return None
        on = f" with {what} chosen" if one.name else ""
        return f"press the keys {args['keys']}{on}"
    if op == "type":
        if one.password:
            return "type into a password field"
        if "\n" in args["text"] or "\r" in args["text"]:
            return f"type a line end (the Enter key) into {what}"
        now = one.stands and f" (now {one.stands})"
        field = one.kind in ("text field", "document", "combo box")
        return None if field else f"type into {what}{now}"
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
    note: str = ""  # what the agent is told of it (a window that did not draw itself)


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
    # Called with the window that has the keyboard (or is under the mouse) as a step goes on: after
    # each Enter and Tab of a text with more to come, before each repetition of keys, and wherever
    # another window of the same program is reached - with the kind of what lies at the point, for
    # a press by one. It raises where that is one no agent uses.
    onward: Callable[..., object]
    # Whether what `target` is asked about is `clicks`: it may then name what that press reaches
    # through the program (`Target.chooses`), which another press there, by the mouse, does not.
    clicks: bool = False

    def leads(self, way: str) -> bool:
        """How windows are worked in from now on: "behind" the user's; "front" - the one worked in
        comes to the front and stays there between steps, without waiting for a pause, till the user
        touches mouse or keyboard: then the front and the mouse are theirs again, `tell({"event":
        "touched"})`, and it is worked behind till they are away (`AWAY`) or it is asked for again;
        "call" - as behind, but what the real mouse or keyboard needed in front stays there till
        "behind" is said again (several steps of one call); "" - the work is over, and what is in
        front stays there. Whether it goes on in front now."""
        return False

    def watched(self) -> bool:
        """Asked several times a second between two calls while it says yes: a window is held in
        front, or one just pressed in may still come there by itself. It is given back here where
        the user touched mouse or keyboard, or did not go to it."""
        return False

    def idle(self) -> float | None:
        """How long the user has touched neither mouse nor keyboard, in s; None: not known."""
        return None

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
        """A picture of a window, covered or not (`Picture.note` where it did not draw itself); of
        the whole screen (None) with every window `hide` says yes to blacked out.
        `part`: left, top, width, height in the last picture, shown larger; the points stay those
        of the picture it is of."""
        ...

    def find(self, window: int, element: int | None, name: str | None) -> int:
        """The number of the one element with this name now; with `element`, of the one of its kind
        and name, under that same number: it is gone, or made anew. Raises where there is none, or
        more than one. The other numbers of the last `read` stay."""
        raise ComputerError(
            "an element is not found by its name on this system: give its number (computer_read)"
        )

    def read(self, window: int) -> list[str]:
        """What is in a window, a line an element: "[3] button "Save"", numbered from 1. A password
        field's text is never read."""
        ...

    def beside(self, process: int) -> list[int]:
        """The windows of a process (`Target.line`'s first), the front one first: asked before and
        after each step. None where the system's module does not say."""
        return []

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
        """Into an element: in place of what it held; a slider's number. With none: where the
        keyboard is."""
        ...

    def keys(self, window: int, keys: str, times: int) -> str: ...

    def scroll(
        self, window: int, x: float | None, y: float | None, dy: int, element: int | None = None
    ) -> str:
        """With the wheel at a point; else what an element is in, with none what scrolls in the
        window, through its program where that offers it."""
        ...

    def window(self, window: int, action: str, place: dict[str, int]) -> str: ...

    def open(
        self, program: str, arguments: str, folder: str
    ) -> tuple[str, tuple[int, int] | None, list[Target]]:
        """Opens a program or a file behind the user's window: what is said of it, the process it
        started (id, when it started) where it is known, and the windows that are new since - else
        the one it had already (`Target.before`). What the system's own list of programs says goes
        behind the first line, or into `seen` of its error: anybody's program is named there."""
        ...

    def named(self, program: str) -> list[str]:
        """What the system's own list of programs has under that name, by its ids or paths, the one
        `open` opens first. [] for nothing, or where that is not known."""
        return []

    def show(self, words: str, light: bool) -> None:
        """The bar with `words` and Stop, and the light at the edges of the screens (`light`);
        neither is in a picture, and both go as the helper ends, or with `words` "". Its Stop, and
        the stop keys, call `tell({"event": "stop"})`; where neither can be shown,
        `tell({"event": "unshown", "why": ...})`. While a step waits for the user to pause, the bar
        says so, and `tell({"event": "waiting"})` comes at once and at least every 10 s, then
        `tell({"event": "resumed"})`."""
        ...

    def forget(self) -> None:
        """Another agent begins: the numbers and the pictures of the last one are not its."""
        ...

    def release(self) -> None:
        """No key or button stays down (from any thread, at any time)."""
        ...
