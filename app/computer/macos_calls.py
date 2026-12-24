"""The calls to macOS that `macos` is made of, and nothing decided: each is one or a few of Apple's
documented ones, through PyObjC (MIT) or, where that has none, ctypes. The tests stand another in.

`access()` needs no PyObjC: `python -m app.computer.macos_calls` prints it as JSON, for KOLONİ's own
page (asked of a process of its own: macOS may keep the answer for as long as a process runs).
"""

import contextlib
import ctypes
import importlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

Rect = tuple[float, float, float, float]  # left, top, width, height: points from the first screen

FRAMEWORKS = "/System/Library/Frameworks"
PS = ("/bin/ps", "-axww", "-o", "pid=,ppid=,lstart=,comm=")
OPEN_MOST = 30.0  # s a program may take to open
# (Safari is in the last one: macOS updates it apart from the rest)
APPS_IN = (
    *("/Applications", "~/Applications", "/System/Applications"),
    "/System/Cryptexes/App/System/Applications",
)
# The kinds of events (CGEventType) a mouse, a trackpad, a pen or a keyboard makes: the buttons down
# and up, moved and dragged, a key down and up, a modifier key, the wheel, a pen.
INPUTS = (*range(1, 8), 10, 11, 12, *range(22, 28))
PICTURES = "koloni-look-"  # (the folder a picture is made in, in the system's temp folder)


@dataclass
class Window:
    """A window as the window server lists it."""

    id: int
    pid: int
    title: str  # "" without the Screen Recording permission
    layer: int  # 0: a program's own; above it panels, menus, the system's prompts
    shown: bool  # on the screen now: not minimized, hidden or on another desktop
    place: Rect


@dataclass
class Process:
    parent: int
    started: int  # s since 1970
    path: str


def processes() -> dict[int, Process]:
    """Every process, by its id."""
    env = {**os.environ, "LC_ALL": "C"}
    said = subprocess.run(PS, capture_output=True, env=env, timeout=20).stdout  # noqa: S603
    return parsed(said.decode("utf-8", "replace"))


def parsed(listed: str) -> dict[int, Process]:
    found = {}
    for line in listed.splitlines():
        with contextlib.suppress(ValueError):  # (no line of a process)
            # (the date is five words; one that names no program has none after it)
            pid, parent, *date, path = [*line.split(None, 7), ""][:8]
            when = time.mktime(time.strptime(" ".join(date), "%a %b %d %H:%M:%S %Y"))
            found[int(pid)] = Process(int(parent), int(when), path)
    return found


def sweep() -> None:
    """The pictures a helper that was killed left behind. (A newer one may be another KOLONİ's, at
    work now.)"""
    for old in Path(tempfile.gettempdir()).glob(f"{PICTURES}*"):
        try:
            if time.time() - old.stat().st_mtime > 300:
                shutil.rmtree(old, ignore_errors=True)
        except OSError:  # (gone meanwhile)
            continue


def access() -> tuple[bool, bool]:
    """Whether macOS lets KOLONİ use other programs (Accessibility), and see their windows (Screen
    Recording). Asked, never asked for: no prompt comes of it."""
    services = ctypes.CDLL(f"{FRAMEWORKS}/ApplicationServices.framework/ApplicationServices")
    graphics = ctypes.CDLL(f"{FRAMEWORKS}/CoreGraphics.framework/CoreGraphics")
    services.AXIsProcessTrusted.restype = ctypes.c_bool
    graphics.CGPreflightScreenCaptureAccess.restype = ctypes.c_bool
    return services.AXIsProcessTrusted(), graphics.CGPreflightScreenCaptureAccess()


def layout() -> dict[str, tuple[int, bool]]:
    """Each character's key on the user's keyboard, and whether it takes shift."""
    carbon = ctypes.CDLL(f"{FRAMEWORKS}/Carbon.framework/Carbon")
    core = ctypes.CDLL(f"{FRAMEWORKS}/CoreFoundation.framework/CoreFoundation")
    pointer = ctypes.c_void_p
    current = carbon.TISCopyCurrentASCIICapableKeyboardLayoutInputSource
    current.restype = pointer
    asked = carbon.TISGetInputSourceProperty
    asked.restype, asked.argtypes = pointer, (pointer, pointer)
    core.CFDataGetBytePtr.restype, core.CFDataGetBytePtr.argtypes = pointer, (pointer,)
    carbon.LMGetKbdType.restype = ctypes.c_uint8
    translate = carbon.UCKeyTranslate
    translate.argtypes = (
        *(pointer, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint32, ctypes.c_uint32),
        *(ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32), ctypes.c_ulong),
        *(ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_uint16)),
    )
    kept = asked(current(), pointer.in_dll(carbon, "kTISPropertyUnicodeKeyLayoutData"))
    keys, kind = core.CFDataGetBytePtr(kept), carbon.LMGetKbdType()
    found: dict[str, tuple[int, bool]] = {}
    for shift in (False, True):
        for code in range(51):  # (the letters' block)
            dead, length = ctypes.c_uint32(), ctypes.c_ulong()
            text = (ctypes.c_uint16 * 4)()
            # (kUCKeyActionDisplay, with no dead keys)
            failed = translate(
                *(keys, code, 3, 2 if shift else 0, kind, 1, ctypes.byref(dead), 4),
                *(ctypes.byref(length), text),
            )
            if not failed and length.value == 1 and text[0] > 32:
                found.setdefault(chr(text[0]).casefold(), (code, shift))
    return found


class Mac:
    """The calls that need PyObjC. An element is an AXUIElement."""

    def __init__(self) -> None:
        self.quartz: Any = importlib.import_module("Quartz")
        self.ax: Any = importlib.import_module("ApplicationServices")
        self.kit: Any = importlib.import_module("AppKit")
        self.all: Any = self.ax.AXUIElementCreateSystemWide()
        # (a program that hangs is waited for so long, at each call; of this process, for all)
        self.ax.AXUIElementSetMessagingTimeout(self.all, 3.0)
        self.access, self.processes, self.layout = access, processes, layout

    # --- windows and programs ----------------------------------------------------------------

    def windows(self, shown: bool = True) -> list[Window]:
        """The windows on the screen, the front one first; else every window there is."""
        # (kCGWindowListOptionOnScreenOnly, or …All)
        return self._listed(self.quartz.CGWindowListCopyWindowInfo(1 if shown else 0, 0))

    def window(self, window: int) -> Window | None:
        # (kCGWindowListOptionIncludingWindow)
        found = self._listed(self.quartz.CGWindowListCopyWindowInfo(8, window))
        return next((one for one in found if one.id == window), None)

    @staticmethod
    def _listed(found: Any) -> list[Window]:
        def place(one: Any) -> Rect:
            left, top, width, height = (float(one[side]) for side in ("X", "Y", "Width", "Height"))
            return left, top, width, height

        return [
            Window(
                id=int(one["kCGWindowNumber"]),
                pid=int(one["kCGWindowOwnerPID"]),
                title=str(one.get("kCGWindowName") or ""),
                layer=int(one["kCGWindowLayer"]),
                shown=bool(one.get("kCGWindowIsOnscreen")),
                place=place(one["kCGWindowBounds"]),
            )
            for one in found or ()
        ]

    def app_path(self, pid: int) -> str:
        """The bundle a program is of; "" for one that is of none."""
        app = self.kit.NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
        url = app.bundleURL() if app else None
        return str(url.path()) if url else ""

    def front(self) -> int:
        """The program that is in front."""
        # (AppKit learns of a change only as the run loop turns)
        soon = self.kit.NSDate.dateWithTimeIntervalSinceNow_(0.01)
        self.kit.NSRunLoop.currentRunLoop().runUntilDate_(soon)
        app = self.kit.NSWorkspace.sharedWorkspace().frontmostApplication()
        return int(app.processIdentifier()) if app else 0

    def screens(self) -> list[Rect]:
        """Each screen, the first one first."""
        _failed, screens, count = self.quartz.CGGetActiveDisplayList(16, None, None)
        return [_rect(self.quartz.CGDisplayBounds(one)) for one in screens[:count]]

    def browsers(self) -> set[str]:
        """The programs that open a web page."""
        url = self.kit.NSURL.URLWithString_("http://localhost")
        found = self.kit.NSWorkspace.sharedWorkspace().URLsForApplicationsToOpenURL_(url)
        return {str(one.path()) for one in found or ()}

    def quit(self, pid: int) -> bool:
        """The program asked to quit, as its own menu does: it may ask about what is not saved."""
        app = self.kit.NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
        return bool(app and app.terminate())

    def app_named(self, name: str) -> str:
        """Where a program of that name is; "" where there is none."""
        return str(self.kit.NSWorkspace.sharedWorkspace().fullPathForApplication_(name) or "")

    def programs(self) -> list[tuple[str, str]]:
        """The apps where Finder and Launchpad show them from, by the name they show, which may be
        in the user's language; each with its path."""
        files = self.kit.NSFileManager.defaultManager()
        return [
            (str(files.displayNameAtPath_(str(one))).removesuffix(".app"), str(one))
            for folder in APPS_IN
            for deep in ("*.app", "*/*.app")  # (Utilities, a maker's own folder)
            for one in sorted(Path(folder).expanduser().glob(deep))
        ]

    def open(self, path: str, arguments: list[str]) -> tuple[int, str]:
        """An app, a file in its own or a web address in the user's browser, opened behind the
        user's window: its process (0 where that is not known), and why it could not be."""
        workspace = self.kit.NSWorkspace.sharedWorkspace()
        how = self.kit.NSWorkspaceOpenConfiguration.configuration()
        how.setActivates_(False)
        how.setArguments_(arguments)
        over, got, make = threading.Event(), [0, ""], self.kit.NSURL
        url = make.fileURLWithPath_(path) if path[0] == "/" else make.URLWithString_(path)
        if url is None:
            return 0, "macOS cannot read that address"

        def done(app: Any, error: Any) -> None:
            got[:] = [
                int(app.processIdentifier()) if app else 0,
                str(error.localizedDescription()) if error else "",
            ]
            over.set()

        if path.rstrip("/").endswith(".app"):
            workspace.openApplicationAtURL_configuration_completionHandler_(url, how, done)
        else:
            workspace.openURL_configuration_completionHandler_(url, how, done)
        if not over.wait(OPEN_MOST):
            return 0, f"it did not open within {OPEN_MOST:.0f} s"
        return int(got[0]), str(got[1])

    # --- elements ----------------------------------------------------------------------------

    def app(self, pid: int) -> Any:
        return self.ax.AXUIElementCreateApplication(pid)

    def get(self, item: Any, name: str) -> Any:
        """What an element says of itself; None where it says nothing."""
        failed, value = self.ax.AXUIElementCopyAttributeValue(item, name, None)
        return None if failed else value

    def put(self, item: Any, name: str, value: Any) -> bool:
        return not self.ax.AXUIElementSetAttributeValue(item, name, value)

    def can_put(self, item: Any, name: str) -> bool:
        failed, can = self.ax.AXUIElementIsAttributeSettable(item, name, None)
        return bool(can) and not failed

    def actions(self, item: Any) -> list[str]:
        failed, names = self.ax.AXUIElementCopyActionNames(item, None)
        return [] if failed else [str(one) for one in names]

    def do(self, item: Any, action: str) -> int:
        """An action of an element: 0, or macOS' code for why not (an AXError)."""
        return int(self.ax.AXUIElementPerformAction(item, action))

    def place(self, item: Any) -> Rect | None:
        at, size = self.get(item, "AXPosition"), self.get(item, "AXSize")
        if at is None or size is None:
            return None
        # (kAXValueCGPointType, …CGSizeType)
        (fine, point), (good, wide) = (
            self.ax.AXValueGetValue(at, 1, None),
            self.ax.AXValueGetValue(size, 2, None),
        )
        return (point.x, point.y, wide.width, wide.height) if fine and good else None

    def move(self, item: Any, place: Rect) -> bool:
        quartz, ax = self.quartz, self.ax
        at = ax.AXValueCreate(1, quartz.CGPointMake(*place[:2]))
        size = ax.AXValueCreate(2, quartz.CGSizeMake(*place[2:]))
        moved = self.put(item, "AXPosition", at)
        return self.put(item, "AXSize", size) or moved

    def at(self, item: Any, x: float, y: float) -> Any:
        """The element at a point of a program (or of the screen: `all`); None where none is."""
        failed, found = self.ax.AXUIElementCopyElementAtPosition(item, x, y, None)
        return None if failed else found

    def pid(self, item: Any) -> int:
        failed, pid = self.ax.AXUIElementGetPid(item, None)
        return 0 if failed else int(pid)

    # --- pictures ----------------------------------------------------------------------------

    def picture(self, window: int | None, place: Rect) -> Any:
        """A window's own picture, covered or not, without its shadow; of a part of the screen where
        no window is given. None where macOS gives none. (macOS' own program for it: the call it
        stands for, CGWindowListCreateImage, is gone from newer systems.)"""
        what = (
            ("-R" + ",".join(f"{one:g}" for one in place),)
            if window is None
            else ("-o", f"-l{window}")
        )
        with tempfile.TemporaryDirectory(prefix=PICTURES) as folder:
            path = os.path.join(folder, "look.png")
            command = ["/usr/sbin/screencapture", "-x", *what, path]
            subprocess.run(command, capture_output=True, timeout=30)  # noqa: S603
            data = self.kit.NSData.dataWithContentsOfFile_(path)
        source = self.quartz.CGImageSourceCreateWithData(data, None) if data else None
        return self.quartz.CGImageSourceCreateImageAtIndex(source, 0, None) if source else None

    def width(self, image: Any) -> int:
        return int(self.quartz.CGImageGetWidth(image))

    def drawn(
        self, width: int, height: int, images: list[tuple[Any, Rect]], black: list[Rect]
    ) -> tuple[bytes, bool]:
        """A PNG of that size: each image at its place in it, then what is black; and whether all
        of it is."""
        quartz = self.quartz

        def turned(rect: Rect) -> Any:  # (Quartz counts from the bottom)
            left, top, wide, high = rect
            return quartz.CGRectMake(left, height - top - high, wide, high)

        colours = quartz.CGColorSpaceCreateDeviceRGB()
        # (kCGImageAlphaNoneSkipLast, kCGInterpolationHigh)
        paper = quartz.CGBitmapContextCreate(None, width, height, 8, 0, colours, 5)
        quartz.CGContextSetInterpolationQuality(paper, 3)
        for image, rect in images:
            quartz.CGContextDrawImage(paper, turned(rect), image)
        quartz.CGContextSetRGBFillColor(paper, 0, 0, 0, 1)
        for rect in black:
            quartz.CGContextFillRect(paper, turned(rect))
        image = quartz.CGBitmapContextCreateImage(paper)
        made = self.kit.NSBitmapImageRep.alloc().initWithCGImage_(image)
        png = bytes(made.representationUsingType_properties_(4, {}))  # NSBitmapImageFileTypePNG
        pixels = bytes(quartz.CGDataProviderCopyData(quartz.CGImageGetDataProvider(image)))
        return png, not any(max(pixels[colour::4]) for colour in range(3))

    # --- the mouse and the keyboard ----------------------------------------------------------

    def _post(self, event: Any) -> None:
        self.quartz.CGEventPost(0, event)  # kCGHIDEventTap

    def key(self, code: int, down: bool, flags: int = 0, text: str = "") -> None:
        """A key of the keyboard; with `text`, one that writes that, whatever key it is."""
        event = self.quartz.CGEventCreateKeyboardEvent(None, code, down)
        if text:
            units = len(text.encode("utf-16-le")) // 2
            self.quartz.CGEventKeyboardSetUnicodeString(event, units, text)
            self.quartz.CGEventSetFlags(event, 0)
        elif flags:  # (an arrow has flags of its own)
            self.quartz.CGEventSetFlags(event, self.quartz.CGEventGetFlags(event) | flags)
        self._post(event)

    def mouse(self, kind: int, x: float, y: float, button: int = 0, clicks: int = 1) -> None:
        """A mouse event, by its CGEventType."""
        event = self.quartz.CGEventCreateMouseEvent(None, kind, (x, y), button)
        self.quartz.CGEventSetIntegerValueField(event, 1, clicks)  # kCGMouseEventClickState
        self._post(event)

    def wheel(self, lines: int) -> None:
        # (kCGScrollEventUnitLine; up where positive)
        self._post(self.quartz.CGEventCreateScrollWheelEvent(None, 1, 1, lines))

    def cursor(self) -> tuple[float, float]:
        at = self.quartz.CGEventGetLocation(self.quartz.CGEventCreate(None))
        return at.x, at.y

    def warp(self, x: float, y: float) -> None:
        self.quartz.CGWarpMouseCursorPosition((x, y))

    def since_input(self) -> float:
        """How long ago the mouse or the keyboard was last used, in s."""
        # (kCGEventSourceStateHIDSystemState. Not kCGAnyInputEventType: that counts empty events
        # (kCGEventNull) too, which macOS sends by itself: measured on GitHub's Mac, 24 Dec 2026)
        asked = self.quartz.CGEventSourceSecondsSinceLastEventType
        return min(float(asked(1, kind)) for kind in INPUTS)

    def since_click(self) -> float:
        """How long ago a button of the mouse last went down, in s."""
        # (kCGEventLeftMouseDown, …RightMouseDown)
        asked = self.quartz.CGEventSourceSecondsSinceLastEventType
        return min(float(asked(1, 1)), float(asked(1, 3)))

    def since_modifier(self) -> float:
        """How long ago a modifier key (cmd, shift ...) last went down or up, in s."""
        # (kCGEventFlagsChanged)
        return float(self.quartz.CGEventSourceSecondsSinceLastEventType(1, 12))

    def held(self) -> bool:
        """Whether a button or a modifier key is down."""
        quartz = self.quartz
        if any(quartz.CGEventSourceButtonState(1, button) for button in (0, 1)):
            return True
        return bool(quartz.CGEventSourceFlagsState(1) & 0x1E0000)  # shift, control, option, command


def _rect(rect: Any) -> Rect:
    return rect.origin.x, rect.origin.y, rect.size.width, rect.size.height


def main() -> None:
    accessibility, screen = access()
    who = above(processes(), os.getpid())
    print(json.dumps({"accessibility": accessibility, "screen": screen, "who": who}))


def line(pid: int, known: dict[int, Process]) -> list[tuple[int, int]]:
    """A process and those above it, the nearest first, each with when it started - no further
    than a parent that ended: its number may be another's now (one that started later)."""
    found: list[tuple[int, int]] = []
    while (one := known.get(pid)) and pid not in (at for at, _ in found):
        if found and one.started > found[-1][1]:
            break
        found.append((pid, one.started))
        pid = one.parent
    return found


def above(known: dict[int, Process], pid: int) -> str:
    """The program whose permissions a process has: the app that started it (Terminal, say), as the
    lists in System Settings name it; the Python it runs on where no app did."""
    paths = [known[one].path for one, _ in line(pid, known)]
    apps = [path.partition(".app/")[0].rpartition("/")[2] for path in paths if ".app/" in path]
    return apps[-1] if apps else sys.executable


if __name__ == "__main__":
    main()
