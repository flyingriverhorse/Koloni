"""The helper process that uses the computer for KOLONİ: `python -m app.computer.worker`.

A line of JSON in ({"id", "op", "args", "port"}), a line out ({"id", "ok"} or {"id", "error"});
between them events (`base.Backend.show`): {"event": "stop"} (the user pressed Stop on the bar, or
the keys), "waiting" and "resumed" (for the user to pause), "unshown" (no bar or light), "note"
(for KOLONİ's log: this process has none).
{"op": "stop"} stops the call under way. KOLONİ gone (stdin at its end) ends it,
with no key or button left down. A process of its own, since a window that hangs, or a fault in a
system call, ends this and never KOLONİ - and so the elements of a window stay on one thread. Every
look and every act passes `never` here, just before it, whatever KOLONİ asked."""

import base64
import json
import os
import queue
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import asdict
from functools import partial
from typing import Any

from app.computer import base
from app.config import drop_uvs_home

AGAIN = "Look at the window again first"
FRONT = (
    "What has the keyboard in a window behind the user's is known only once it is in front: bring "
    "it there first (computer_window), or write into a field by its number (computer_read)"
)

# What a step led to is shown once two looks this far apart are alike; where nothing has changed yet
# it is given this long to. (s)
LOOKS, QUIET = 0.1, 0.6
WATCHES = 0.2  # s between two looks for the user's touch, while a window is held in front
# (kinds of what a program that just started shows before anything to use: its frame, a picture)
STILL_EMPTY = frozenset(("title bar", "text", "image", "group", "pane", "item"))
REDRAWN = 2.0  # s a window that is being drawn anew, and fails to answer, is asked again
FINDS = 1.0  # s an element is given to come (a menu just opened)


class Worker:
    """The calls of one KOLONİ, on a system's `Backend`."""

    def __init__(self, backend: base.Backend, tell: Callable[[dict], None]):
        self.backend, self.tell = backend, tell
        self.port = 0
        self.expected: dict | None = None
        self.op = ""
        self.args: dict = {}
        self.at: dict = {}
        self.seen: dict[tuple[int | None, str], object] = {}  # what its agent last saw of a window
        self.of, self.before = 0, set[int]()  # the last step's process and the windows it had
        backend.again, backend.onward = self.checked, self.onward

    def checked(self) -> base.Target | None:
        """What the call under way is aimed at, as it is now: refused where no agent uses it, or
        where it is not what KOLONİ let through any more."""
        if self.at.get("window") is None:
            return None
        one = self._used(**self.at)
        now, was = _same(one), self.expected
        if was is not None and self._differs(now, was):
            changed = [key for key in now if now[key] != was[key] and key != "front"]
            raise base.ComputerError(
                f"not done: it is not what it was a moment ago. {AGAIN if was['front'] else FRONT}",
                "; ".join(f"{key}: {was[key]!r}, now {now[key]!r}" for key in changed),
            )
        return one

    def _used(self, window: int, **more) -> base.Target:
        """What is there; refused where no agent uses it."""
        one = self.backend.target(window, **more)
        if why := base.never(one, self.port):
            raise base.ComputerError(f"KOLONİ does not use this window: {why}")
        return one

    def onward(self, window: int, at: str = "") -> None:
        """A step goes on in `window`: the one it was let through for, or another of its program (a
        dialog it opened) - what is in it has moved with the keys, but no agent uses it still, and
        no key presses a button nobody was asked about. `at`: the kind of what a press by a point
        reaches there."""
        one = self._used(window)
        was = self.expected or {}
        asked = not was.get("free") or was["site"]  # (else each step there is let through)
        other = one.browser and window != self.at["window"] and not base.site(one)
        if self.op == "press" and other and asked:
            # (a list a page drops down is a window of its own as well, and goes on)
            if at == "button":
                raise base.ComputerError(
                    "a prompt of the browser's covers that point: read it (computer_windows has "
                    "its window) and press by an element's number"
                )
            return
        if self._elsewhere(base.site(one), was) or (
            window == self.at["window"]
            and any(
                getattr(one, key) != was.get(key, getattr(one, key)) for key in ("path", "shell")
            )
        ):
            raise base.ComputerError("stopped part of the way: it is not what it was any more")
        if self.op == "type" and one.password and not was.get("password"):
            raise base.ComputerError(
                "stopped part of the way: the keyboard is in a password field now. Write into it "
                "in a step of its own"
            )
        if not was.get("free") and (one.kind, one.name) != (was.get("kind"), was.get("name")):
            self._no_button(one.kind, one.name)

    @staticmethod
    def _elsewhere(site: str, was: dict) -> bool:
        """Whether a browser shows another site than the one the step was let through on. One that
        cannot be read is another only where the site is why nobody was asked (`free`)."""
        if was.get("free") and was["site"]:
            return site != was["site"]
        return bool(site and was.get("site") and site != was["site"])

    def _no_button(self, kind: str, name: str) -> None:
        if kind == "button" and base.presses(self.op, self.args):
            raise base.ComputerError(
                "stopped: the keyboard is on a button there, which this would press. Press a "
                "button by its number, or write into a field by its number (computer_read)",
                f'the button "{name}"',
            )

    def _differs(self, now: dict, was: dict) -> bool:
        """Whether what is reached now is not what was let through. What has the keyboard in a
        window behind may be known only once it is in front (Explorer names its list there, and its
        chosen file in front): that alone is no difference, but for what `_unasked` says."""
        if self.op not in ("press", "type", "keys"):  # (of the window, whatever is chosen in it)
            # (a close is judged by the consoles in it: `ComputerMixin._consoles_of`)
            closes = self.op == "window" and self.args.get("action") == "close"
            told = closes and not was.get("free")
            keys = ("window", "path", "consoles") if told else ("window", "path")
            return any(now[key] != was[key] for key in keys)
        if self._elsewhere(now["site"], was):
            return True
        known = {key: was[key] for key in ("front", "site", "consoles")}
        named = was["front"] and (was["kind"] or was["name"])
        if not named and self.at["element"] is self.at["x"] is None:
            if self._unasked(now, was):
                return True
            known |= {key: was[key] for key in ("kind", "name", "password", "outside")}
        return {**now, **known} != {key: was[key] for key in now}

    def _unasked(self, now: dict, was: dict) -> bool:
        """Whether the step does what nobody was asked about, on what has the keyboard now: anything
        but moving about in a password field; and where each step is asked (not `free`), one that
        weighs only now, or the press of a button."""
        weighed = base.weighs(self.op, self.args, _target(now))
        if now["password"] and not was["password"] and (self.op == "type" or weighed):
            return True
        if was.get("free"):
            return bool(was["site"]) and now["outside"] and not was["outside"]
        if (now["kind"], now["name"]) != (was["kind"], was["name"]):
            self._no_button(now["kind"], now["name"])
        return weighed is not None and base.weighs(self.op, self.args, _target(was)) is None

    def does(self, op: str, args: dict) -> dict:
        """One call; what it gives back."""
        backend = self.backend
        if op == "show":
            leads = backend.leads(args["way"])
            words = args["words"] and f"{args['words']}, {'in front' if leads else 'behind you'}"
            backend.show(words, args["light"])
        elif op == "way":
            backend.leads(args["way"])
        elif op == "forget":
            backend.forget()
            self.seen.clear()
        elif op == "came":
            return self._came(args["window"])
        elif op == "windows":
            listed = self._windows()
            return {"missing": backend.missing(), "windows": listed, "idle": backend.idle()}
        elif op == "named":
            return {"ids": backend.named(args["program"])}
        elif op == "find":
            return {"element": self._found(**args)}
        elif op == "open":
            said, process, came = backend.open(args["program"], args["arguments"], args["folder"])
            listed = [{**asdict(one), "never": base.never(one, self.port)} for one in came]
            about = {"said": said, "process": process, "windows": listed}
            return {**about, "idle": backend.idle()}
        else:
            self.expected = args.pop("expect", None)
            backend.clicks = args.pop("clicks", base.clicks(op, args))
            self.op, self.args = op, args
            self.at = {key: args.get(key) for key in ("window", "element", "x", "y")}
            one = self._steady(self.checked) if op in ("target", "read", "look") else self.checked()
            if op == "target":
                assert one is not None
                return {**asdict(one), "expect": _same(one)}
            return self._acts(op, args, one)
        return {}

    def watched(self) -> bool:
        try:
            return self.backend.watched()
        except Exception:  # (a window gone as it was given back: never the end of the helper)
            return False

    def _windows(self) -> list[dict]:
        return [
            {**asdict(one), "where": where, "never": base.never(one, self.port)}
            for one, where in self.backend.windows()
        ]

    def _found(self, window: int, element: int | None, name: str | None) -> int:
        until = time.monotonic() + FINDS
        while True:
            self._used(window)
            try:
                return self.backend.find(window, element, name)
            except base.Stopped:
                raise
            except Exception:  # (or the system's own fault: a window being drawn anew)
                if time.monotonic() > until:
                    raise
            if self.backend.stop.wait(LOOKS):
                raise base.Stopped("stopped")

    def _steady(self, take: Callable[[], Any]) -> Any:
        """What is read of a window, asked again for a while where the system fails at it: it is
        being drawn anew."""
        until = time.monotonic() + REDRAWN
        while True:
            try:
                return take()
            except base.ComputerError:
                raise
            except Exception as exc:
                if time.monotonic() > until:
                    raise base.ComputerError(
                        f"that window cannot be read now ({exc}): look at it"
                    ) from None
            if self.backend.stop.wait(LOOKS):
                raise base.Stopped("stopped")

    def _came(self, window: int) -> dict:
        """The windows of the last step's program that were not there before it - where the one it
        was done in is gone (`gone`), else all that program has."""
        now = self.backend.beside(self.of) if self.of else []
        gone = window in self.before and window not in now
        new = [one for one in now if one not in self.before] or (now if gone else [])
        listed = [
            {**asdict(one), "never": base.never(one, self.port)}
            for one in (self.backend.target(each) for each in new)
        ]
        return {"gone": gone, "windows": listed}

    def _settled(
        self, op: str, window: int | None, take: Callable[[], Any], most: float, starts: bool
    ) -> Any:
        """What a window shows (`take`) after a step, once it stopped changing: two looks alike, and
        other than what its agent last saw. One of a program that just started (`starts`) comes in
        parts: once there is something to use in it, and no more came for QUIET. `most` s at the
        longest: a clock in it never stops."""
        since, before, now = time.monotonic(), None, take()
        last, grew = self.seen.get((window, op)), time.monotonic()
        while (took := time.monotonic() - since) < most:
            if starts:
                empty = op == "read" and _still_empty(now)
                done = not empty and time.monotonic() - grew >= QUIET
            else:
                loading = last is None and op == "read" and len(now) <= base.FEW
                done = now == before and not loading and (now != last or took >= QUIET)
            if done:
                break
            if self.backend.stop.wait(LOOKS):
                raise base.Stopped("stopped")
            self._steady(self.checked)
            before, now = now, take()
            if len(now) != len(before) if op == "read" else now != before:
                grew = time.monotonic()
        return now

    def _acts(self, op: str, args: dict, one: base.Target | None) -> dict:
        window, most = args["window"], args.pop("settle", 0)
        read = partial(self._steady, partial(self.backend.read, window))
        starts = args.pop("starts", False)
        if op == "look":
            part = args.get("part")
            shown = self._settled(
                op,
                window,
                lambda: self.backend.look(
                    window, part, lambda one: bool(base.never(one, self.port))
                ),
                most,
                starts,
            )
            if part is None:
                self.seen[window, op] = shown
            png = base64.b64encode(shown.png).decode()
            about = {"width": shown.width, "height": shown.height, "note": shown.note}
            return {"png": png, **about}
        if op == "read":
            lines = self._settled(op, window, read, most, starts)
            same, self.seen[window, op] = self.seen.get((window, op)) == lines, lines
            return {"lines": lines, "same": same}
        if op not in ("press", "type", "keys", "scroll", "window"):
            raise base.ComputerError(f"no such step: {op}")
        if op == "window" and args["action"] == "behind":  # (`leads`, just before, has done it)
            return {"said": "you work behind the user's windows", "idle": self.backend.idle()}
        # (`later`, of one call: a window that comes late after a step is seen at one of the next)
        if not args.pop("later", False):
            self.of = one.line[0][0] if one is not None and one.line else 0
            self.before = {*self.backend.beside(self.of)} if self.of else set()
        return {"said": getattr(self.backend, op)(**args), "idle": self.backend.idle()}

    def answer(self, asked: dict) -> dict:
        """The line a call is answered with: whatever fails is said, never the end of the helper."""
        self.port = asked["port"]
        try:
            return {"id": asked["id"], "ok": self.does(asked["op"], dict(asked.get("args") or {}))}
        except base.ComputerError as exc:
            return {"id": asked["id"], "error": str(exc), "seen": exc.seen}
        except Exception as exc:  # (a system call's own fault: a window gone while it was read)
            return {
                "id": asked["id"],
                "error": f"it could not be done ({type(exc).__name__}: {exc})",
            }


def _still_empty(lines: list[str]) -> bool:
    """Whether a reading has nothing to use yet: no more than a title bar's own buttons (which
    follow it), words and pictures."""
    bar = False
    for line in lines:
        kind = line.partition("] ")[2].partition(' "')[0]
        bar = kind == "title bar" or (bar and kind in ("button", "menu bar", "menu item"))
        if base.MAC and kind == "menu item":  # (its program's menus, there before any window)
            continue
        if not bar and kind and kind not in STILL_EMPTY:
            return False
    return True


def _target(same: dict) -> base.Target:
    """What `_same` kept, for `base.weighs`."""
    return base.Target(**{key: same[key] for key in ("shell", "kind", "name", "password")})


def _same(one: base.Target) -> dict:
    """What of a target must still be so when it is acted on (a title changes by itself)."""
    kept = asdict(one)
    keys = ("window", "path", "shell", "kind", "name", "password", "chooses", "front", "outside")
    # (as JSON brings them back, in one order: windows change theirs as they come to the front)
    consoles = sorted(list(each) for each in one.consoles)
    return {key: kept[key] for key in keys} | {"site": base.site(one), "consoles": consoles}


def serve(make: Callable[[Callable[[dict], None]], base.Backend]) -> None:
    """Answer KOLONİ till it is gone. `make(tell)`: the system's module, `tell` sends an event."""
    # (What anything prints goes to stderr: stdout is the answers' alone.)
    out = os.fdopen(os.dup(1), "wb")
    os.dup2(2, 1)
    writing = threading.Lock()

    def tell(line: dict) -> None:
        with writing:
            out.write(json.dumps(line).encode() + b"\n")
            out.flush()

    calls: queue.Queue[dict] = queue.Queue()
    backend = make(tell)
    worker = Worker(backend, tell)

    def hear() -> None:
        # (one call at a time: a new one means the last is over, and so is a stop of it)
        for line in sys.stdin.buffer:
            asked = json.loads(line)
            if asked["op"] == "stop":
                backend.stop.set()
            else:
                backend.stop.clear()
                calls.put(asked)
        backend.stop.set()
        backend.release()
        os._exit(0)

    threading.Thread(target=hear, daemon=True).start()
    while True:
        try:
            asked = calls.get(timeout=WATCHES if worker.watched() else None)
        except queue.Empty:
            continue
        tell(worker.answer(asked))


def main() -> None:
    """The module of the system it runs on."""
    drop_uvs_home()  # (a program opened with it that runs on another Python ends as it starts)
    if sys.platform == "win32":
        from app.computer import windows

        serve(windows.make)
    elif sys.platform == "darwin":
        from app.computer import macos

        serve(macos.make)
    raise SystemExit("KOLONİ does not use the computer on this system")


if __name__ == "__main__":
    main()
