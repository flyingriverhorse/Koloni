"""What is in a window on a Mac: a program's elements, as macOS' Accessibility says them."""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from app.computer.base import WHEELED, ComputerError
from app.computer.macos_calls import Rect

# Menus that are left out: they name the program's other windows and pages, and bring them up.
# shortcut: in English and Turkish alone. What a press reaches does not hang on it (`_made_main`).
OTHERS = frozenset(
    (
        *("window", "history", "bookmarks"),
        *("pencere", "geçmiş", "yer imleri", "Yer İmleri".casefold(), "yer işaretleri"),
    )
)

KINDS = {
    "AXButton": "button",
    "AXMenuButton": "button",
    "AXDisclosureTriangle": "button",
    "AXCheckBox": "check box",
    "AXRadioButton": "radio button",
    "AXPopUpButton": "combo box",
    "AXComboBox": "combo box",
    "AXTextField": "text field",
    "AXTextArea": "text field",
    "AXStaticText": "text",
    "AXHeading": "text",
    "AXLink": "link",
    "AXImage": "image",
    "AXList": "list",
    "AXTable": "list",
    "AXOutline": "list",
    "AXRow": "row",
    "AXMenuBar": "menu bar",
    "AXMenuBarItem": "menu item",
    "AXMenuItem": "menu item",
    "AXSlider": "slider",
    "AXWebArea": "document",
    "AXGroup": "group",
    "AXRadioGroup": "group",
    "AXTabGroup": "group",
    "AXToolbar": "group",
    "AXSheet": "pane",
    "AXScrollArea": "pane",
    "AXSplitGroup": "pane",
    "AXWindow": "pane",
}
LAYOUT = frozenset(("group", "pane", "image", "text", "list", "row", "item"))  # (no name: left out)
# Kinds whose own parts say the same again, where they have a name.
WHOLE = frozenset(
    ("button", "check box", "radio button", "combo box", "text field", "text", "tab", "link")
)
# What a press at a point goes through the program for, and what may lie on it: its words, its
# picture.
PRESSED = frozenset(("button", "link", "menu item", "tab", "check box", "radio button"))
ON_IT = frozenset(("text", "image", "group", "item"))
# A window's own buttons: `computer_window` does what they do, and they are there before anything.
FRAME = frozenset(("AXCloseButton", "AXMinimizeButton", "AXZoomButton", "AXFullScreenButton"))
# (a long list says which of its rows show)
LISTS = {"AXTable": "AXVisibleRows", "AXOutline": "AXVisibleRows", "AXList": "AXVisibleChildren"}
SECURE = "AXSecureTextField"
WAITS, GONE = -25204, -25202  # kAXErrorCannotComplete, …InvalidUIElement


def meet(one: Rect, other: Rect) -> bool:
    return (
        one[0] < other[0] + other[2]
        and other[0] < one[0] + one[2]
        and one[1] < other[1] + other[3]
        and other[1] < one[1] + one[3]
    )


def short(text: str, most: int) -> str:
    line = " ".join(text.split())
    return line if len(line) <= most else f"{line[:most]}…"


@dataclass
class Element:
    """An element as it says it is. A password field is never asked for its text."""

    kind: str
    name: str
    password: bool
    value: Any = None
    said: bool = False  # words that the row they stand in says already


class Reader:
    """The elements of a program."""

    def __init__(self, mac: Any):
        self.mac = mac

    def about(self, item: Any) -> Element | None:
        """An element as it is now; None for one that is gone."""
        get = self.mac.get
        role, sort = get(item, "AXRole"), get(item, "AXSubrole")
        if not role:
            return None
        kind = "tab" if sort == "AXTabButton" else KINDS.get(str(role), "item")
        secure = sort == SECURE
        # (a check box's is 1 where it is on; a group's or a list's is not asked for)
        value = None if secure or kind in ("group", "pane", "list") else get(item, "AXValue")
        name = value if kind == "text" and isinstance(value, str) else ""
        name = name.strip() or self._text(item, "AXTitle") or self._text(item, "AXDescription")
        if not name and (label := get(item, "AXTitleUIElement")) is not None:
            name = self._text(label, "AXValue") or self._text(label, "AXTitle")
        name = name or self._text(item, "AXPlaceholderValue") or self._text(item, "AXHelp")
        return Element(kind, short(name, 120), secure, value)

    def _text(self, item: Any, name: str) -> str:
        said = self.mac.get(item, name)
        return said if isinstance(said, str) and said.strip() else ""

    def parts(self, item: Any) -> list[Any]:
        """What is right in an element, only what shows of a long list."""
        shown = LISTS.get(str(self.mac.get(item, "AXRole")))
        return list(
            (self.mac.get(item, shown) if shown else None) or self.mac.get(item, "AXChildren") or ()
        )

    def all(self, window: Any, place: Rect) -> Iterator[tuple[Any, Element | None]]:
        """What shows in a window, from its top; None for a thing in it that does not."""
        waiting = [(part, "") for part in reversed(self.parts(window))]
        while waiting:
            item, row = waiting.pop()
            at = self.mac.place(item)
            out = at is not None and at[2] > 0 and at[3] > 0 and not meet(at, place)
            about = None if out else self.about(item)
            if about is not None and about.kind == "button":
                about = None if self.mac.get(item, "AXSubrole") in FRAME else about
            if about is not None and about.kind == "text" and about.name:
                about.said = _says(row, about.name) and "AXPress" not in self.mac.actions(item)
            yield item, about
            if about is not None and not (about.name and about.kind in WHOLE):
                row = about.name if about.kind == "row" else row
                waiting += [(part, row) for part in reversed(self.parts(item))]

    def menus(self, app: Any) -> Iterator[tuple[Any, Element]]:
        """What the program's menus hold, one deep: a press on one opens nothing on the screen. The
        first menu, of the system's own (Restart, Lock Screen), and `OTHERS` are left out."""
        bar = self.mac.get(app, "AXMenuBar")
        for menu in self.parts(bar)[1:] if bar is not None else ():
            title = self._text(menu, "AXTitle")
            if title.strip().casefold() in OTHERS:
                continue
            for inside in self.parts(menu):
                for item in self.parts(inside):
                    name = self._text(item, "AXTitle")
                    if name and self.mac.get(item, "AXEnabled"):
                        yield item, Element("menu item", short(f"{title} › {name}", 120), False)

    def named(self, item: Any) -> Element | None:
        """An element, or the nearest it is in that has a name - up to its window."""
        for _ in range(12):
            about = self.about(item)
            if about is None or self.mac.get(item, "AXRole") == "AXWindow":
                return None
            if about.name or about.password:
                return about
            item = self.mac.get(item, "AXParent")
            if item is None:
                return None
        return None

    def whole(self, item: Any) -> Any:
        """The button, link, menu item, tab or box that a thing at a point is, or is on - or the row
        of a list, but for a thing in it that is pressed by itself; None for none."""
        own = False
        for _ in range(8):
            about = self.about(item) if item is not None else None
            if about is None or about.kind in PRESSED:
                return item if about is not None else None
            if about.kind == "row":
                return None if own or self._list(item) is None else item
            if about.kind not in ON_IT:
                return None
            own = own or "AXPress" in self.mac.actions(item)
            item = self.mac.get(item, "AXParent")
        return None

    def _list(self, row: Any) -> Any:
        """The list a row is chosen in through its program; None where it lets nobody (a web page's
        table)."""
        for _ in range(3):
            row = self.mac.get(row, "AXParent")
            if row is None or self.mac.can_put(row, "AXSelectedRows"):
                return row
        return None

    def reached(self, item: Any) -> tuple[Any, Element | None]:
        """What a press at a point reaches, by what lies there: of a button's own words the button;
        else that, by the nearest name around it."""
        whole = self.whole(item)
        if whole is not None and self.mac.get(whole, "AXRole") != "AXRow":
            return whole, self.about(whole)
        about = None if item is None else self.named(item)
        if (
            about is not None and about.kind == "row"
        ):  # (a click on an empty part of one is no more)
            about = self._own(item) or about
        return item, about

    def _own(self, item: Any) -> Element | None:
        """What takes a click of its own in a row, named or not; None for an empty part of it."""
        for _ in range(12):
            about = self.about(item) if item is not None else None
            if about is None or about.kind == "row":
                return None
            if about.kind not in LAYOUT or "AXPress" in self.mac.actions(item):
                return about
            item = self.mac.get(item, "AXParent")
        return None

    def pressed(self, item: Any) -> bool:
        """An element pressed through its own program, the mouse left alone; False for one that
        offers no such way. As a click does, it chooses a row and does not open it: its AXPress is
        not used."""
        if self.mac.get(item, "AXRole") == "AXRow":
            # (it alone: AXSelected of its own may add it to those chosen)
            of = self._list(item)
            return of is not None and self.mac.put(of, "AXSelectedRows", [item])
        if "AXPress" in self.mac.actions(item):
            # (one that opens a dialog may answer only once that closes: it is not waited for)
            if (failed := self.mac.do(item, "AXPress")) in (0, WAITS):
                return True
            if failed == GONE:
                raise ComputerError("that element is gone: call computer_read on the window again")
            return False
        if self.mac.get(item, "AXSelected"):  # (the mouse's: choosing it does nothing)
            return False
        return self.mac.can_put(item, "AXSelected") and self.mac.put(item, "AXSelected", True)

    def wheeled(self, item: Any) -> bool:
        """Whether the wheel over an element may set it, or what it is a part of."""
        ones = (item, self.mac.get(item, "AXParent"))
        roles = [self.mac.get(one, "AXRole") for one in ones if one is not None]
        return any(one == "AXIncrementor" or KINDS.get(str(one)) in WHEELED for one in roles)

    def outside(self, item: Any) -> bool:
        """Whether an element of a browser's is in none of its pages, and is no field (the address
        bar). shortcut: from Apple's documentation, not measured on a Mac; one that cannot be told
        counts as the page's."""
        if KINDS.get(str(self.mac.get(item, "AXRole"))) == "text field":
            return False
        for _ in range(200):
            role = self.mac.get(item, "AXRole") if item is not None else None
            if role in (None, "AXWebArea"):
                return False
            if role in ("AXWindow", "AXApplication"):
                return True
            item = self.mac.get(item, "AXParent")
        return False

    def written(self, item: Any, text: str, secure: bool) -> bool:
        """A field given `text` through its own program; False where it takes none so."""
        if not (self.mac.can_put(item, "AXValue") and self.mac.put(item, "AXValue", text)):
            return False
        return secure or self.mac.get(item, "AXValue") == text


def _says(words: str, name: str) -> bool:
    """Whether they are among a row's words, whole (the "9" of a "9:12" is another)."""
    return bool(words and re.search(rf"(?<!\S){re.escape(name)}(?=[,.;…]*(?:\s|$))", words))


def element_line(one: Element, enabled: bool, chosen: bool) -> str | None:
    """An element as `read` lists it; None for one that is there for layout alone."""
    held = one.value if isinstance(one.value, str) and one.value.strip() else ""
    if not one.name and not held and not one.password and one.kind in LAYOUT:
        return None
    said = f'{one.kind} "{one.name}"'
    if held and short(held, 120) != one.name:
        said += f' holds "{short(held, 300)}"'
    if one.kind in ("check box", "radio button", "tab") and one.value == 1:
        said += ", on"
    if one.password:
        said += ", a password field"
    if not enabled:
        said += ", disabled"
    if chosen:
        said += ", has the keyboard"
    return said
