"""The helper process that uses the computer for KOLONİ: `python -m app.computer.worker`.

A line of JSON in ({"id", "op", "args", "port"}), a line out ({"id", "ok"} or {"id", "error"});
between them events (`base.Backend.show`): {"event": "stop"} (the user pressed Stop on the bar, or
the keys), "waiting" and "resumed" (for the user to pause), "unshown" (no bar or light).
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
from collections.abc import Callable
from dataclasses import asdict

from app.computer import base

AGAIN = "Look at the window again first"
FRONT = (
    "What has the keyboard in a window behind the user's is known only once it is in front: bring "
    "it there first (computer_window), or write into a field by its number (computer_read)"
)


class Worker:
    """The calls of one KOLONİ, on a system's `Backend`."""

    def __init__(self, backend: base.Backend, tell: Callable[[dict], None]):
        self.backend, self.tell = backend, tell
        self.port = 0
        self.expected: dict | None = None
        self.op = ""
        self.args: dict = {}
        self.at: dict = {}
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

    def onward(self, window: int) -> None:
        """A step goes on in `window`: the one it was let through for, or another of its program (a
        dialog it opened) - what is in it has moved with the keys, but no agent uses it still, and
        no key presses a button nobody was asked about."""
        one = self._used(window)
        was = self.expected or {}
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
        if (one.kind, one.name) != (was.get("kind"), was.get("name")):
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
            return any(now[key] != was[key] for key in ("window", "path"))
        if self._elsewhere(now["site"], was):
            return True
        known = {key: was[key] for key in ("front", "site")}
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
            backend.show(args["words"], args["light"])
        elif op == "forget":
            backend.forget()
        elif op == "windows":
            return {"missing": backend.missing(), "windows": self._windows()}
        elif op == "open":
            said, process, came = backend.open(args["program"], args["arguments"], args["folder"])
            listed = [{**asdict(one), "never": base.never(one, self.port)} for one in came]
            return {"said": said, "process": process, "windows": listed}
        else:
            self.expected = args.pop("expect", None)
            self.op, self.args = op, args
            self.at = {key: args.get(key) for key in ("window", "element", "x", "y")}
            one = self.checked()
            if op == "target":
                assert one is not None
                return {**asdict(one), "expect": _same(one)}
            return self._acts(op, args)
        return {}

    def _windows(self) -> list[dict]:
        return [
            {**asdict(one), "where": where, "never": base.never(one, self.port)}
            for one, where in self.backend.windows()
        ]

    def _acts(self, op: str, args: dict) -> dict:
        if op == "look":
            shown = self.backend.look(
                args["window"], args.get("part"), lambda one: bool(base.never(one, self.port))
            )
            png = base64.b64encode(shown.png).decode()
            about = {"width": shown.width, "height": shown.height, "note": shown.note}
            return {"png": png, **about}
        if op == "read":
            return {"lines": self.backend.read(args["window"])}
        if op not in ("press", "type", "keys", "scroll", "window"):
            raise base.ComputerError(f"no such step: {op}")
        return {"said": getattr(self.backend, op)(**args)}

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


def _target(same: dict) -> base.Target:
    """What `_same` kept, for `base.weighs`."""
    return base.Target(**{key: same[key] for key in ("shell", "kind", "name", "password")})


def _same(one: base.Target) -> dict:
    """What of a target must still be so when it is acted on (a title changes by itself)."""
    kept = asdict(one)
    keys = ("window", "path", "shell", "kind", "name", "password", "front", "outside")
    return {key: kept[key] for key in keys} | {"site": base.site(one)}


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
        tell(worker.answer(calls.get()))


def main() -> None:
    """The module of the system it runs on."""
    if sys.platform == "win32":
        from app.computer import windows

        serve(windows.make)
    elif sys.platform == "darwin":
        from app.computer import macos

        serve(macos.make)
    raise SystemExit("KOLONİ does not use the computer on this system")


if __name__ == "__main__":
    main()
