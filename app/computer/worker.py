"""The helper process that uses the computer for KOLONİ: `python -m app.computer.worker`.

A line of JSON in ({"id", "op", "args", "port"}), a line out ({"id", "ok"} or {"id", "error"});
between them events: {"event": "stop"} (the user pressed Stop on the bar, or the keys) and
{"event": "waiting"} (it waits for the user to pause). {"op": "stop"} stops the call under way.
KOLONİ gone (stdin at its end) ends it, with no key or button left down. A process of its own, since
a window that hangs, or a fault in a system call, ends this and never KOLONİ - and so the elements
of a window stay on one thread. Every look and every act passes `never` here, just before it,
whatever KOLONİ asked."""

import base64
import json
import os
import queue
import sys
import threading
from collections.abc import Callable
from dataclasses import asdict

from app.computer import base


class Worker:
    """The calls of one KOLONİ, on a system's `Backend`."""

    def __init__(self, backend: base.Backend, tell: Callable[[dict], None]):
        self.backend, self.tell = backend, tell
        self.port = 0
        self.expected: dict | None = None
        self.op = ""
        self.at: dict = {}
        backend.again = self.checked

    def checked(self) -> base.Target | None:
        """What the call under way is aimed at, as it is now: refused where no agent uses it, or
        where it is not what KOLONİ let through any more."""
        if self.at.get("window") is None:
            return None
        one = self.backend.target(**self.at)
        if why := base.never(one, self.port):
            raise base.ComputerError(f"KOLONİ does not use this window: {why}")
        if self.expected is not None and self._differs(_same(one), self.expected):
            raise base.ComputerError(
                "not done: it is not what it was a moment ago. Look at the window again first"
            )
        return one

    def _differs(self, now: dict, was: dict) -> bool:
        """Whether what is reached now is not what was let through. What has the keyboard in a
        window behind may be known only once it is in front: a button is refused then, by name."""
        if self.op not in ("press", "type", "keys"):  # (of the window, whatever is chosen in it)
            return any(now[key] != was[key] for key in ("window", "path"))
        if not was["kind"] and not was["name"] and self.at["element"] is self.at["x"] is None:
            if now["kind"] == "button":
                raise base.ComputerError(
                    f'not done: the keyboard is on the button "{now["name"]}" there. Press a '
                    "button by its number, or write into a field by its number (computer_read)"
                )
            now = {**now, "kind": "", "name": ""}
        return now != was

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
            said, process = backend.open(args["program"], args["arguments"], args["folder"])
            return {"said": said, "process": process}
        else:
            self.expected = args.pop("expect", None)
            self.op = op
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
            return {"png": png, "width": shown.width, "height": shown.height}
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
            return {"id": asked["id"], "error": str(exc)}
        except Exception as exc:  # (a system call's own fault: a window gone while it was read)
            return {
                "id": asked["id"],
                "error": f"it could not be done ({type(exc).__name__}: {exc})",
            }


def _same(one: base.Target) -> dict:
    """What of a target must still be so when it is acted on (a title changes by itself)."""
    kept = asdict(one)
    return {key: kept[key] for key in ("window", "path", "shell", "kind", "name", "password")}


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
