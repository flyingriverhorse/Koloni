"""What is in a window on Windows, read and pressed through its program (UI Automation)."""

import contextlib
import ctypes
import importlib
import re
import sys
from typing import Any

from app.computer.base import ComputerError

assert sys.platform == "win32"  # (a type checker for another system reads no further)

from app.computer.windows_calls import GuiThread, user32  # noqa: E402


def short(text: str, most: int) -> str:
    line = " ".join(text.split())
    return line if len(line) <= most else f"{line[:most]}…"


def in_front() -> int:
    """The window in front: of a Store app the frame, also where Windows names what is in it."""
    now = user32.GetForegroundWindow()
    return user32.GetAncestor(now, 2) or now  # GA_ROOT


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
# two halves (50031).
WHOLE = frozenset((50000, 50002, 50005, 50011, 50013, 50019))
# Of a list, a tree or a table: so too, but for what is a button in it.
ROWS = frozenset((50007, 50024, 50029))
# What no words' own button or row is looked for beyond: a field, a list, a tree, a page, a window.
ENDS = frozenset((50004, 50008, 50023, 50028, 50030, 50031, 50032))
INVOKE, SELECT, CHOSEN = 10000, 10010, 30079  # what a program lets be done; that a row is chosen
LAYOUT = frozenset((50006, 50020, 50025, 50026, 50027, 50033, 50038))
# What holds others, and does nothing itself (a list, a menu bar, a scroll bar, a window ...). With
# no name these are left out, as those of LAYOUT are.
FRAMES = frozenset(
    (
        *(50008, 50009, 50010, 50012, 50014, 50017, 50018, 50021, 50022, 50023, 50028, 50032),
        *(50034, 50036, 50039, 50040),
    )
)
# Windows' own names of its layers, no program's words.
LAYERS = frozenset(
    (
        *("PopupHost", "DesktopWindowXamlSource", "Chrome Legacy Window"),
        "Non Client Input Sink Window",
    )
)
# What says its own words in its line: a combo box, a text field, a row of a table, a button of two
# halves, a head of a column.
SAYS = WHOLE | ROWS | {50003, 50004, 50029, 50031, 50035}
NAME, KIND, BOUNDS, FOCUSED, ENABLED, CONTROL, PASSWORD, OFFSCREEN, VALUE, INVOKABLE = (
    *(30005, 30003, 30001, 30008, 30010, 30016, 30019, 30022, 30045, 30031),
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
            # (CUIAutomation8: the older one has no TransactionTimeout and no AutoSetFocus)
            self.one = client.CreateObject(
                "{e22ad333-b25f-460c-83d0-0581107395c9}", interface=self.uia.IUIAutomation2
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
        for number in (NAME, KIND, BOUNDS, FOCUSED, ENABLED, PASSWORD, VALUE, INVOKABLE):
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
            "name": short(item.CurrentName or "", 120),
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
        own words the button, of a row's the row (`whole`: a press there does what a press of it
        does)."""
        if self.one is None:
            return {}
        every, item, named, row = self.one.CreateTrueCondition(), None, {}, False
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
                own = named.get("whole") and kind in LAYOUT
                if own and not (row and item.GetCurrentPattern(INVOKE)):
                    continue
                if about["name"] or about["password"]:
                    named = {**about, "whole": bool(own) or kind in WHOLE or kind in ROWS}
                    row = kind in ROWS
                elif named:  # (one with no name in it, pressed by itself)
                    named["whole"] = False
        return named

    def focused(self, window: int, thread: int) -> dict:
        """What has the keyboard in a window; {} where that is not known (of a window behind, only
        a classic control's is)."""
        if self.one is None:
            return {}
        with contextlib.suppress(Exception):
            if in_front() == window:
                return self.about(self.one.GetFocusedElement())
            info = GuiThread(cbSize=ctypes.sizeof(GuiThread))
            user32.GetGUIThreadInfo(thread, ctypes.byref(info))
            if info.hwndFocus and info.hwndFocus != window:
                return self.about(self.one.ElementFromHandle(info.hwndFocus))
        return {}

    def holder(self, item: Any) -> Any:
        """The button, link or row whose own words an element is; None for none."""
        with contextlib.suppress(Exception):
            walker = self.one.ControlViewWalker
            if item.CurrentControlType not in LAYOUT:
                return None
            for _ in range(40):
                item = walker.GetParentElement(item)
                if not item or item.CurrentControlType in ENDS:
                    return None
                if item.CurrentControlType in WHOLE | ROWS:
                    return item
        return None

    def stands_for(self, item: Any) -> Any:
        """What a press of an element presses: the button or row whose own words it is, where it
        cannot be pressed itself; else the element."""
        with contextlib.suppress(Exception):
            if not item.GetCurrentPattern(INVOKE):
                return self.holder(item) or item
        return item

    def pressed(self, item: Any) -> bool:
        """An element pressed through its own program, the mouse left alone; False for one that
        offers no such way. A button that opens a dialog may answer only once that closes: it is
        not waited for. As a click does, it chooses a row and does not open it (Explorer opens a
        file by its Invoke). A row chosen already is left to the mouse: choosing it does nothing."""
        uia, one, kind = self.uia, self.one, item.CurrentControlType
        row = kind in ROWS
        ways = [
            (INVOKE, uia.IUIAutomationInvokePattern, lambda one: one.Invoke()),
            (10015, uia.IUIAutomationTogglePattern, lambda one: one.Toggle()),
            (SELECT, uia.IUIAutomationSelectionItemPattern, lambda one: one.Select()),
            (10005, uia.IUIAutomationExpandCollapsePattern, _opened_or_closed),
        ]
        if row:
            ways = [ways[2], ways[0], ways[3]]
        # Windows gives what is pressed the keyboard, which brings a program behind to the front: a
        # button needs none. A row does, for the keys that come next, as a field written into.
        before, one.TransactionTimeout, one.AutoSetFocus = (
            one.TransactionTimeout,
            3000,
            kind not in WHOLE,
        )
        try:
            for number, pattern, does in ways:
                if way := item.GetCurrentPattern(number):
                    if number == SELECT and row and item.GetCurrentPropertyValue(CHOSEN):
                        return False
                    try:
                        does(way.QueryInterface(pattern))
                    except Exception as exc:
                        if getattr(exc, "hresult", 0) & 0xFFFFFFFF != BUSY:
                            raise ComputerError(f"it could not be pressed: {exc}") from None
                    return True
            return False
        finally:
            one.TransactionTimeout, one.AutoSetFocus = before, True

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


def element_line(item: Any) -> str | None:
    """An element as `read` lists it; None for one that is there for layout alone. A password
    field's text is not asked for."""
    kind, name = item.CachedControlType, item.CachedName or ""
    secret = bool(item.CachedIsPassword)
    value = "" if secret else item.GetCachedPropertyValue(VALUE)
    value = value if isinstance(value, str) else ""
    empty = not name.strip() and not value.strip() and not secret
    if kind in LAYOUT | FRAMES and not item.CachedHasKeyboardFocus and (empty or name in LAYERS):
        return None
    line = f'{KINDS.get(kind, "item")} "{short(name, 160)}"'
    if value.strip() and value != name:
        line += f' holds "{short(value, 300)}"'
    if secret:
        line += ", a password field"
    if not item.CachedIsEnabled:
        line += ", disabled"
    if item.CachedHasKeyboardFocus:
        line += ", has the keyboard"
    return line


def _in(rect: Any, other: Any) -> bool:
    """Whether the middle of an element lies in another."""
    x, y = (rect.left + rect.right) / 2, (rect.top + rect.bottom) / 2
    return other.left <= x < other.right and other.top <= y < other.bottom


class Listed:
    """Which elements of a window get a line, asked in their order (each before what is in it): not
    one that says again what stands there already. Every word of a program's stays in some line."""

    def __init__(self, title: str) -> None:
        self.title, self.titled = title.strip(), False
        self.holders: list[tuple[Any, list[str]]] = []  # those it is in: where, words not said yet
        self.buttons: dict[str, list[Any]] = {}

    def line(self, item: Any) -> str | None:
        line = element_line(item)
        return None if line is None or self._again(item, line) else line

    def _again(self, item: Any, line: str) -> bool:
        kind, name = item.CachedControlType, (item.CachedName or "").strip()
        rect = item.CachedBoundingRectangle
        while self.holders and not _in(rect, self.holders[-1][0]):
            self.holders.pop()
        plain = name and not item.CachedHasKeyboardFocus and " holds " not in line
        words = plain and kind in LAYOUT | FRAMES and not item.GetCachedPropertyValue(INVOKABLE)
        if words and ((self.titled and name == self.title) or self._said(name)):
            return True
        if kind == 50000 and name:  # (a title bar's buttons, there twice in some programs)
            twins = self.buttons.setdefault(name, [])
            if plain and any(_in(rect, one) and _in(one, rect) for one in twins):
                return True
            twins.append(rect)
        self.titled = self.titled or name == self.title
        if kind in SAYS:
            self.holders.append((rect, [line.partition(' "')[2]]))
        return False

    def _said(self, name: str) -> bool:
        """Whether the button or row an element is in says its words; each is counted once."""
        if not self.holders:
            return False
        words, left = " ".join(name.split()), self.holders[-1][1]
        # (whole: the "9" of a "9:12" is another)
        whole = rf'(?<![^\s"(]){re.escape(words)}(?=[",.;:…)]*(?:\s|$))'
        parts = re.split(whole, left[0], maxsplit=1)
        left[0] = "\0".join(parts)
        return len(parts) > 1
