"""A computer for the tests: the real helper process and its line of JSON, with windows that are
only written down (`scene.json`) - nothing of the machine is looked at or touched. What it is asked
to do is in `did.jsonl`."""

import json
import re
import threading
from pathlib import Path

import pytest

from app.computer import base

ROOT = Path(__file__).resolve().parents[1]
PNG = b"\x89PNG\r\n\x1a\n" + b"\0\0\0\rIHDR" + b"\0\0\0\x02\0\0\0\x03" + bytes(5)

NOTES = {"window": 1, "title": "todo - Notes", "program": "notes.exe", "path": "C:/notes.exe"}
MAIL = {"window": 2, "title": "Inbox - Mail", "program": "mail.exe", "path": "C:/mail.exe"}
TERMINAL = {"window": 3, "title": "shell", "program": "cmd.exe", "path": "cmd", "shell": True}
ELEMENTS = {
    "1": {"kind": "button", "name": "Send"},
    "2": {"kind": "text field", "name": "Subject"},
    "3": {"kind": "text field", "name": "Password", "password": True},
    "4": {"kind": "tab", "name": "Drafts"},
}


class FakeBackend(base.Backend):
    def __init__(self, folder: Path, tell):
        self.folder, self.tell = folder, tell
        self.stop = threading.Event()
        self.again = self.onward = lambda *_: None
        self.way = "behind"

    def scene(self) -> dict:
        return json.loads((self.folder / "scene.json").read_text(encoding="utf-8"))

    def did(self, what: str, **more) -> None:
        with (self.folder / "did.jsonl").open("a", encoding="utf-8") as out:
            out.write(json.dumps({"did": what, **more}) + "\n")

    def leads(self, way):
        if way != self.way:  # (only a change is written down)
            self.did("way", way=way)
        self.way = way
        return way == "front"

    def idle(self):
        return self.scene().get("idle")

    def missing(self):
        return self.scene().get("missing", [])

    def windows(self):
        return [(base.Target(**one), "0,0 800x600") for one in self.scene()["windows"]]

    def target(self, window, element=None, x=None, y=None):
        scene = self.scene()
        found = next((one for one in scene["windows"] if one["window"] == window), None)
        if found is None:
            raise base.ComputerError(f"no window has the id {window}: call computer_windows again")
        if element in scene.get("gone", []):
            raise base.ComputerError("that element is gone: call computer_read on the window again")
        return base.Target(**{"browser": False, **found, **scene["elements"].get(str(element), {})})

    def look(self, window, part, hide):
        hidden = [one["window"] for one in self.scene()["windows"] if hide(base.Target(**one))]
        self.did("look", window=window, part=part, hidden=hidden)
        return base.Picture(PNG, 2, 3, self.scene().get("note", ""))

    def find(self, window, element, name):
        found = self.scene().get("found", {})  # (by its old number, or its name)
        if (at := found.get(str(element or name))) is None:
            raise base.ComputerError("no elements there have that name")
        if element is not None:
            scene = self.scene()
            self.write({**scene, "gone": [], "elements": {**scene["elements"], str(element): at}})
            return element
        return at

    def read(self, window):
        self.did("read", window=window)
        return self.scene().get("lines", ['[1] button "Send"'])

    def beside(self, process):
        windows = self.scene()["windows"]
        return [one["window"] for one in windows if one.get("line", [[0]])[0][0] == process]

    def _act(self, what, **more):
        scene = self.scene()
        if scene.get("crash") == what:
            self.write({**scene, "crash": None})
            import os

            os._exit(3)
        if scene.get("pressed_stop") == what:
            for _twice in range(2):  # (a double click on it is one Stop)
                self.tell({"event": "stop"})
        if scene.get("wait") == what or scene.get("pressed_stop") == what:
            self.stop.wait(30)
            self.release()
            raise base.Stopped("stopped")
        if scene.get("pauses") == what:  # (it waits for the user, till the scene says otherwise)
            self.tell({"event": "waiting"})
            while self.scene().get("pauses") == what and not self.stop.wait(0.02):
                pass
            self.tell({"event": "resumed"})
        self.did(what, **more)
        if scene.get("touches"):  # (the user, while a window is held in front)
            self.tell({"event": "touched"})
        if scene.get("leads_to"):  # (what is there once something was done)
            self.write(scene | scene["leads_to"])
        return f"did {what}"

    def write(self, scene: dict) -> None:
        (self.folder / "scene.json").write_text(json.dumps(scene), encoding="utf-8")

    def press(self, window, element, x, y, button, double, to):
        return self._act("press", window=window, element=element, x=x)

    def type(self, window, element, text):
        # (as a system's module does: looked at again after each Enter and Tab)
        for n, part in enumerate(re.split(r"(?<=[\n\t])(?=.)", text, flags=re.S)):
            if n:
                self.onward(window)
            self._act("type", window=window, element=element, text=part)
        return "did type"

    def keys(self, window, keys, times):
        for n in range(times):
            if n:
                self.onward(window)
            self._act("keys", window=window, keys=keys)
        return "did keys"

    def scroll(self, window, x, y, dy, element=None):
        return self._act("scroll", window=window, element=element, dy=dy)

    def window(self, window, action, place):
        return self._act("window", window=window, action=action, place=place)

    def open(self, program, arguments, folder):
        self._act("open", program=program, arguments=arguments)
        scene = self.scene()
        came = [self.target(one) for one in scene.get("came", [])]
        said = f"Windows was asked to open {program}{scene.get('menu', '')}"
        if scene.get("fails"):
            raise base.ComputerError(f"{program}: Windows could not find it", scene["fails"])
        return said, scene.get("started"), came

    def named(self, program):
        return self.scene().get("ids", {}).get(program, [])

    def show(self, words, light):
        self.did("show", words=words, light=light)
        if self.scene().get("unshown"):
            self.tell({"event": "unshown", "why": "no window"})

    def forget(self):
        self.did("forget")

    def release(self):
        self.did("release")


class Computer:
    """What a test sets and sees of it."""

    def __init__(self, folder: Path):
        self.folder = folder
        self.set(windows=[NOTES, MAIL, TERMINAL], elements=ELEMENTS)

    def set(self, **scene) -> None:
        path = self.folder / "scene.json"
        old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        path.write_text(json.dumps({**old, **scene}), encoding="utf-8")

    def did(self, *what: str) -> list[dict]:
        """What it did, in order; only `what`, where given."""
        path = self.folder / "did.jsonl"
        lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        every = [json.loads(line) for line in lines]
        return [one for one in every if not what or one["did"] in what]


@pytest.fixture
def computer(tmp_path, monkeypatch) -> Computer:
    """KOLONİ with a computer that is only written down."""
    folder = tmp_path / "computer"
    folder.mkdir()
    script = folder / "helper.py"
    script.write_text(
        f"import sys\nsys.path.insert(0, {str(ROOT)!r})\n"
        f"from tests.computer_fake import main\nmain({str(folder)!r})\n",
        encoding="utf-8",
    )
    monkeypatch.setenv(base.FAKE, str(script))
    return Computer(folder)


def main(folder: str) -> None:
    from app.computer.worker import serve

    serve(lambda tell: FakeBackend(Path(folder), tell))
