"""0.2.2: the bar and the light on a Mac, in a process of their own (`app.computer.glow_macos`), on
stand-ins; the real ones are shown on GitHub's Mac (`tests.test_computer_macos`)."""

import sys
import threading
from types import SimpleNamespace
from unittest.mock import MagicMock

from app.computer import glow_macos
from tests.conftest import scaled
from tests.test_chat_flow import until

STANDS_IN = """
import json, sys
for line in sys.stdin:
    said = json.loads(line)
    if said.get("away"):
        print("away", flush=True)
    if said.get("words") == "stop":
        print("stop", flush=True)
    if "waiting" in said.get("words", ""):
        print("unshown keys OSError: no window", flush=True)
    if said.get("words") == "end":
        sys.exit(3)
"""


def test_the_bars_stop_reaches_the_helper_and_the_bar_is_away_for_a_picture(monkeypatch):
    monkeypatch.setattr(glow_macos, "command", lambda: [sys.executable, "-c", STANDS_IN])
    stopped = threading.Event()
    faults: list[tuple[str, bool]] = []
    light = glow_macos.Light(stopped.set, lambda *why: faults.append(why))
    light.show("", False)  # (nor is it started to show nothing)
    assert light._process is None
    with light.away():  # (not shown yet: nothing to wait for)
        assert not light._gone.is_set()
    light.show("KOLONİ is using Notes", True)
    process = light._process
    with light.away():
        assert light._gone.is_set()
    assert not stopped.is_set()
    light.show("stop", True)
    assert stopped.wait(scaled(10)) and light._process is process
    light.show("", False)  # (nothing shown: the stop keys are heard on)
    assert light._process is process and process.poll() is None and faults == []
    process.stdin.close()
    assert process.wait(scaled(10)) == 0
    light.show("again", True)
    light.waits(True)
    second = light._process
    light.show("end", True)
    assert second.wait(scaled(10)) == 3
    until(lambda: faults)
    # (once, however often it fails)
    assert faults == [("OSError: no window", True)]
    light.show("again", True)
    assert light._process is not second
    light._process.stdin.close()
    light._process.wait(scaled(10))


def test_a_bar_that_cannot_be_shown_is_told_and_one_that_ends_takes_the_keys(monkeypatch):
    said, timer = [], MagicMock()
    shown = SimpleNamespace(turn=MagicMock(side_effect=OSError("no\nwindow")), say=said.append)
    shown.key = None
    glow_macos.Shown.beat_once(shown, timer)
    assert said == ["unshown none OSError: no window"] and timer.invalidate.called
    monkeypatch.setattr(glow_macos, "command", lambda: [sys.executable, "-c", STANDS_IN])
    faults: list[tuple[str, bool]] = []
    light = glow_macos.Light(lambda: None, lambda *why: faults.append(why))
    light.show("end", True)
    until(lambda: faults)
    assert faults == [("what shows them ended, with exit code 3", False)]


def test_the_lights_strips_go_round_a_screen():
    places = [place for place, _angle in glow_macos.strips((100.0, 50.0, 800.0, 600.0))]
    assert sum(width * high for _l, _b, width, high in places) == 800 * 600 - (800 - 52) * 548


def test_the_bar_and_the_light_go_for_a_picture_and_come_back(monkeypatch):
    def rect(x, y, width, height):
        return SimpleNamespace(
            origin=SimpleNamespace(x=x, y=y), size=SimpleNamespace(width=width, height=height)
        )

    kit = MagicMock()
    screen = SimpleNamespace(
        frame=lambda: rect(0, 0, 800, 600), visibleFrame=lambda: rect(0, 60, 800, 500)
    )
    kit.NSScreen.screens.return_value = [screen]
    kit.NSTextField.labelWithString_.return_value.frame.return_value = rect(0, 0, 200, 16)
    kit.NSPanel.alloc.return_value.initWithContentRect_styleMask_backing_defer_ = MagicMock(
        side_effect=lambda *_: MagicMock()
    )
    monkeypatch.setattr(glow_macos, "stop_key", lambda _pressed: None)
    monkeypatch.setattr(glow_macos, "_classes", lambda *_: (MagicMock(), MagicMock()))
    said = []
    shown = glow_macos.Shown(kit, said.append)
    shown.asked = {"words": "KOLONİ is using Notes", "light": True, "away": False}
    shown.turn()
    lights, bar = shown.lights, shown.bar
    assert len(lights) == 4 and all(one.orderFrontRegardless.called for one in (*lights, bar))
    assert all(one.setIgnoresMouseEvents_.called for one in lights)
    assert not bar.setIgnoresMouseEvents_.called  # (its Stop is pressed)
    # (in the middle, under the menu bar; Stop at its right)
    kit.NSMakeRect.assert_called_with(201, 518, 398, 34)
    shown.stop.setFrameOrigin_.assert_called_with((228, 0))
    shown.asked = {**shown.asked, "away": True}
    shown.turn()
    shown.turn()
    assert said == ["away"] and all(one.orderOut_.call_count == 1 for one in (*lights, bar))
    shown.asked = {**shown.asked, "away": False, "light": False}
    shown.turn()
    assert shown.lights == [] and bar.orderFrontRegardless.call_count == 2
    shown.asked = {**shown.asked, "words": ""}
    shown.turn()
    assert bar.orderOut_.call_count == 2 and bar.orderFrontRegardless.call_count == 2
