"""What is in a window on Windows, read and pressed through its program (UI Automation)."""

import contextlib
import ctypes
import importlib
import math
import re
import sys
from collections.abc import Callable, Generator
from typing import Any

from app.computer.base import WHEELED, ComputerError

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
    50016: "spinner",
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
SLIDER = 50015
SLIDES = frozenset((SLIDER, 50016))  # what holds a number between two others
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
NAME, KIND, BOUNDS, FOCUSED, ENABLED, CONTROL, PASSWORD, OFFSCREEN, VALUE, INVOKABLE = (
    *(30005, 30003, 30001, 30008, 30010, 30016, 30019, 30022, 30045, 30031),
)
NUMBER, LEAST, MOST, SCROLLS = 30047, 30049, 30050, 30058  # (of a slider; that it scrolls up, down)
CHILDREN, DESCENDANTS = 2, 4
# Pixels a notch of the wheel is taken for: a browser's 100, but a fifth of a small list (measured:
# 3 rows of one 200 high, as the wheel's own).
# shortcut: as many on a screen scaled up, where they are less; ask the window's dpi if missed.
NOTCH, OF_IT = 100, 1 / 5
BUSY = 0x80131505  # UIA_E_TIMEOUT
NO_READING = (
    "it cannot read what is in a window, nor press by an element's number: {why}. Look at the "
    "window, and press a point of the picture"
)


class Refused(ComputerError):
    """A program was asked to do a step, and did not."""


class Reader:
    """UI Automation: the elements of a window."""

    last: Any = None  # the element last pressed through its program
    clicks = True  # the step under way is a single left press (`base.Backend.clicks`)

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
        about = (NAME, KIND, BOUNDS, FOCUSED, ENABLED, PASSWORD, VALUE, INVOKABLE)
        for number in (*about, NUMBER, LEAST, MOST):
            cache.AddProperty(number)
        shown = one.CreateAndCondition(
            one.CreatePropertyCondition(OFFSCREEN, False),
            one.CreatePropertyCondition(CONTROL, True),
        )
        found = one.ElementFromHandle(window).FindAllBuildCache(DESCENDANTS, shown, cache)
        return [found.GetElement(n) for n in range(found.Length)] if found else []

    def about(self, item: Any) -> dict:
        """An element as it is now: its kind, its name, whether it holds a password, where a
        slider stands."""
        kind = item.CurrentControlType
        return {
            "kind": KINDS.get(kind, "item"),
            "name": short(item.CurrentName or "", 120),
            "password": bool(item.CurrentIsPassword),
            "stands": _stands(item.GetCurrentPropertyValue) if kind in SLIDES else "",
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
        own words the button, of a row's the row where a press chooses it (`whole`: a press there
        does what a press of it does). One that can be pressed and has no name counts too."""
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
                own = bool(named.get("whole")) and kind in LAYOUT
                itself = own and row and bool(item.GetCurrentPattern(INVOKE))
                if own and not itself:
                    continue
                if about["name"] or about["password"]:
                    named = {**about, "whole": own or kind in WHOLE or self.chooses(item)}
                    row = kind in ROWS
                elif itself or kind not in LAYOUT | FRAMES:
                    named, row = {**about, "whole": self.chooses(item)}, kind in ROWS
                elif named:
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
        """The button, link or row whose own words an element is; None for none: it can be pressed
        itself, or something else that can lies between it and the row."""
        with contextlib.suppress(Exception):
            walker = self.one.ControlViewWalker
            if item.CurrentControlType not in LAYOUT or item.GetCurrentPattern(INVOKE):
                return None
            between = False
            for _ in range(40):
                item = walker.GetParentElement(item)
                if not item or (kind := item.CurrentControlType) in ENDS:
                    return None
                if kind in WHOLE | ROWS:
                    return None if between and kind in ROWS else item
                if kind not in LAYOUT | FRAMES:
                    return None
                between = between or bool(item.GetCurrentPattern(INVOKE))
        return None

    def same(self, item: Any, other: Any) -> bool:
        with contextlib.suppress(Exception):
            return bool(other is not None and self.one.CompareElements(item, other))
        return False

    def within(self, item: Any, holder: Any) -> bool:
        own = self.holder(item)
        return own is not None and self.same(own, holder)

    def chooses(self, item: Any) -> bool:
        """Whether the press under way chooses a row through its program. Else the real mouse
        clicks there, and what lies under it is what the judge has to be told."""
        with contextlib.suppress(Exception):
            return (
                self.clicks
                and item.CurrentControlType in ROWS
                and bool(item.GetCurrentPattern(SELECT))
                and not item.GetCurrentPropertyValue(CHOSEN)
                and not self.same(item, self.last)
            )
        return False

    def clicked(self, item: Any) -> bool:
        """Whether the press under way is the real mouse's, on a row that it does not choose."""
        with contextlib.suppress(Exception):
            return self.clicks and item.CurrentControlType in ROWS and not self.chooses(item)
        return False

    def stands_for(self, item: Any) -> Any:
        """What a press of an element presses through its program: for words the button they are of,
        or the row where the press chooses it, but not what was pressed so last; else the
        element."""
        own = self.holder(item) if self.clicks else None
        if own is None or self.same(own, self.last):
            return item
        return item if own.CurrentControlType in ROWS and not self.chooses(own) else own

    def pressed(self, item: Any) -> bool:
        """An element pressed through its own program, the mouse left alone; False for one that
        offers no such way. A button that opens a dialog may answer only once that closes: it is
        not waited for. As a click does, it chooses a row and does not open it: its Invoke, by
        which Explorer opens a file, is not used. A row chosen already is left to the mouse."""
        uia = self.uia
        with self._through("pressed"):
            kind = item.CurrentControlType
            row = kind in ROWS
            # (a button needs no keyboard. A row does, for the keys that come next, as a field
            # written into.)
            self.one.AutoSetFocus = kind not in WHOLE
            ways = [
                (INVOKE, uia.IUIAutomationInvokePattern, lambda one: one.Invoke),
                (10015, uia.IUIAutomationTogglePattern, lambda one: one.Toggle),
                (SELECT, uia.IUIAutomationSelectionItemPattern, lambda one: one.Select),
                (10005, uia.IUIAutomationExpandCollapsePattern, _opens_or_closes),
            ]
            for number, pattern, does in ways[2:3] if row else ways:
                if way := item.GetCurrentPattern(number):
                    if number == SELECT and row and item.GetCurrentPropertyValue(CHOSEN):
                        return False
                    _done("pressed", does(way.QueryInterface(pattern)))
                    return True
        return False

    @contextlib.contextmanager
    def _through(self, done: str) -> Generator[None]:
        """What an element is asked, and what is done to it (`_done`), through its program: none of
        its answers is waited for long. Windows gives such an element the keyboard, which brings a
        program behind to the front: not here."""
        one = self.one
        before, one.TransactionTimeout, one.AutoSetFocus = one.TransactionTimeout, 3000, False
        try:
            yield
        except ComputerError:
            raise
        except Exception:
            raise ComputerError(
                f"it could not be {done}: its program does not answer, or the element is gone. "
                "Look at the window again"
            ) from None
        finally:
            one.TransactionTimeout, one.AutoSetFocus = before, True

    def scrolled(self, window: int, item: Any, dy: int) -> bool:
        """What an element is in (`item` None: the one part of the window that scrolls) moved by
        `dy` notches through its own program; False where that offers no way."""
        with contextlib.suppress(Exception), self._through("scrolled"):
            part = self._scrolls(window, item)
            way = part.GetCurrentPattern(10004).QueryInterface(self.uia.IUIAutomationScrollPattern)
            rect = part.CurrentBoundingRectangle
            high = rect.bottom - rect.top
            unseen = high * (100 / way.CurrentVerticalViewSize - 1)
            by = dy * min(NOTCH, high * OF_IT)
            to = way.CurrentVerticalScrollPercent + 100 * by / unseen
            _done("scrolled", way.SetScrollPercent, -1, min(max(to, 0), 100))  # (-1: not sideways)
            return True
        return False

    def wheeled(self, item: Any) -> bool:
        """Whether the wheel over an element may set it, or what it is a part of (a spinner's
        field)."""
        with self._through("scrolled"):
            ones = (item, self.one.ControlViewWalker.GetParentElement(item))
            return any(one and KINDS.get(one.CurrentControlType) in WHEELED for one in ones)

    def _scrolls(self, window: int, item: Any) -> Any:
        one = self.one
        if item is None:
            shown = one.CreateAndCondition(
                one.CreatePropertyCondition(OFFSCREEN, False),
                one.CreatePropertyCondition(SCROLLS, True),
            )
            found = one.ElementFromHandle(window).FindAll(DESCENDANTS, shown)
            return found.GetElement(0) if found.Length == 1 else None
        for _ in range(40):
            if not item or item.GetCurrentPropertyValue(SCROLLS):
                return item
            if item.CurrentControlType == 50032:  # (the window)
                break
            item = one.ControlViewWalker.GetParentElement(item)
        return None

    def slid(self, item: Any, text: str) -> bool:
        """A slider or a spinner set to a number through its own program; False for what is
        written into as a field: a spinner with no range (a page's number field may say none) and
        anything else."""
        with self._through("set"):
            kind, least, most = item.CurrentControlType, 0.0, 0.0
            way: Any = item.GetCurrentPattern(10003) if kind in SLIDES else None
            if way:
                way = way.QueryInterface(self.uia.IUIAutomationRangeValuePattern)
                least, most = way.CurrentMinimum, way.CurrentMaximum
            ranged = most > least
            if not ranged:
                if kind != SLIDER:
                    return False
                # (an older program's says no range; the keys that write into a field would move it)
                if not (way := item.GetCurrentPattern(10002)):
                    raise ComputerError("not written: that slider takes no number. Press it")
                way = way.QueryInterface(self.uia.IUIAutomationValuePattern)
            if way.CurrentIsReadOnly:
                raise ComputerError("not written: it is read-only, and takes no number")
            number = _number(text)
            if not math.isfinite(number) or (ranged and not least <= number <= most):
                between = f" from {least:.12g} to {most:.12g}" if ranged else ""
                raise ComputerError(f"not written: it takes a number{between}")
            _done("set", way.SetValue, number if ranged else text.strip())
            return True
        return False

    def written(self, item: Any, text: str) -> bool:
        """A field given `text` through its own program; False where it takes none so. Of a list
        with a field in it, that field: Windows' own save window shows what its list is given and
        saves under the name its field holds (live: twice into the user's Documents)."""
        with contextlib.suppress(Exception):
            if item.CurrentControlType == 50003:  # (a combo box)
                a_field = self.one.CreatePropertyCondition(KIND, 50004)
                item = item.FindFirst(DESCENDANTS, a_field) or item
            if way := item.GetCurrentPattern(10002):
                way.QueryInterface(self.uia.IUIAutomationValuePattern).SetValue(text)
                return True
        return False


def _opens_or_closes(one: Any) -> Callable[[], Any]:
    return one.Collapse if one.CurrentExpandCollapseState == 1 else one.Expand  # (1: expanded)


def _done(done: str, does: Callable[..., Any], *what: Any) -> None:
    """A step a program is asked to do; one that is slow to answer counts as done."""
    try:
        does(*what)
    except Exception as exc:
        if getattr(exc, "hresult", 0) & 0xFFFFFFFF != BUSY:
            raise Refused(
                f"it could not be {done}: its program did not let it. Look at the window again"
            ) from None


def _number(text: str) -> float:
    try:
        return float(text)
    except ValueError:
        return math.nan


def _stands(get: Callable[[int], Any]) -> str:
    """Where a slider stands, by the numbers `Reader.slid` takes; "" for one that says no range."""
    now, least, most = said = [get(one) for one in (NUMBER, LEAST, MOST)]
    known = all(isinstance(one, int | float) and math.isfinite(one) for one in said)
    return f"at {now:.12g} from {least:.12g} to {most:.12g}" if known and most > least else ""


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
    if kind in SLIDES and (stands := _stands(item.GetCachedPropertyValue)):
        line += f", {stands}"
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
    one that says again what stands there already. Every word of a program's stays in some line.
    `within`: whether an element is truly a button's or a row's own words, and does not only lie
    over it (a dialog's)."""

    def __init__(self, title: str, within: Callable[[Any, Any], bool]) -> None:
        self.title, self.titled, self.within = title.strip(), False, within
        # The buttons and rows it lies in: where, which, and their words not said yet.
        self.holders: list[tuple[Any, Any, list[str]]] = []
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
        if words and ((self.titled and name == self.title) or self._said(item, name)):
            return True
        if kind == 50000 and name:  # (a title bar's buttons, there twice in some programs)
            twins = self.buttons.setdefault(name, [])
            if plain and any(_in(rect, one) and _in(one, rect) for one in twins):
                return True
            twins.append(rect)
        self.titled = self.titled or name == self.title
        if kind in WHOLE | ROWS:
            self.holders.append((rect, item, [short(name, 160)]))
        return False

    def _said(self, item: Any, name: str) -> bool:
        """Whether the button or row an element is in says its words; each is counted once."""
        if not self.holders:
            return False
        words, (_rect, holder, left) = " ".join(name.split()), self.holders[-1]
        # (whole: the "9" of a "9:12" is another)
        whole = rf'(?<![^\s"(]){re.escape(words)}(?=[",.;:…)]*(?:\s|$))'
        parts = re.split(whole, left[0], maxsplit=1)
        if len(parts) < 2 or not self.within(item, holder):
            return False
        left[0] = "\0".join(parts)
        return True
