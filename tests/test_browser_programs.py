"""No page of the agents' browser starts a program of the computer: an address of a scheme that is
not the browser's own (mailto:, tel:, ...) goes nowhere, and the agent is told what it was."""

import asyncio
import contextlib
import http.server
import json
import os
import sys
import threading
import time
from urllib.parse import quote, unquote

import pytest

from app.toolbox import browser
from tests.conftest import scaled
from tests.test_browser import REAL, _real, chrome_waits, closed_server, fake  # noqa: F401

# On Linux Chrome hands a mailto: address to the `xdg-email` on PATH: a stand-in notes it. On
# Windows and a Mac it would open the user's own mail program, so there a scheme is used that no
# program has; Chrome then says in the page's log that it looked for one.
SCHEME = "mailto" if sys.platform == "linux" else "koloni-yok"
TO = f"{SCHEME}:ann@example.com?subject=Hi%20Ann&body=one%0Atwo"
PAGE = f"""<title>Contact</title>
<p><a id="link" href="{TO}">write</a></p>
<form action="{TO}" method="post" enctype="text/plain"><button id="form">send</button></form>
<button id="location" onclick="location = '{TO}'">location</button>
<button id="window" onclick="window.open('{TO}')">window</button>
<button id="frame" onclick="const f = document.createElement('iframe'); f.src = '{TO}';
document.body.append(f)">frame</button>
<p><a id="redirect" href="/redirect">redirect</a> <a id="refresh" href="/refresh">refresh</a></p>
"""


@pytest.fixture
def contact():
    """A page with every way to such an address."""

    class Contact(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(302 if self.path == "/redirect" else 200)
            if self.path == "/redirect":
                self.send_header("Location", TO)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            refresh = f'<meta http-equiv="refresh" content="0; url={TO}">'
            probe = unquote(self.path.partition("?")[2])
            self.wfile.write((refresh if self.path == "/refresh" else probe or PAGE).encode())

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Contact)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}/"
    server.shutdown()


@pytest.fixture
def started(monkeypatch, tmp_path):
    """What the programs that open an address on Linux were started with."""
    calls, programs = tmp_path / "calls.txt", tmp_path / "programs"
    programs.mkdir()
    for name in ("xdg-open", "xdg-email"):
        (programs / name).write_text(f'#!/bin/sh\necho "{name} $*" >> "{calls}"\n')
        (programs / name).chmod(0o755)
    if sys.platform == "linux":
        monkeypatch.setenv("PATH", f"{programs}{os.pathsep}{os.environ['PATH']}")
    return lambda: calls.read_text() if calls.exists() else ""


@REAL
@pytest.mark.anyio
@pytest.mark.parametrize(
    "way", ["link", "form", "location", "window", "frame", "redirect", "refresh"]
)
async def test_the_real_chrome_starts_no_program_and_says_what_the_page_tried(
    way, contact, started, tmp_path
):
    (tmp_path / "proj").mkdir()
    one = await _real(tmp_path)
    said = ""
    try:
        await one.open(contact)
        try:
            await one.click_at(*await one.point(f"#{way}", None, None, None))
        except browser.BrowserError:
            assert way == "frame" and one.gone  # (a frame that comes running ends the browser)
        end = time.monotonic() + scaled(10)
        while not (started() or f"a {SCHEME}: address" in said) and time.monotonic() < end:
            await asyncio.sleep(0.1)
            said += one.refused()
        # (A program Chrome starts comes after it asked the system for one: given that time.)
        await asyncio.sleep(scaled(1))
        assert started() == "", (way, said)
        assert " launch" not in one.console(), (way, said)
        assert "ann@example.com" in said and "Hi Ann" in said and "one two" in said, (way, said)
        # The browser goes on, and so do its own pages.
        assert way == "frame" or await one.open(contact) == f"{contact} - Contact"
    finally:
        await one.close()


@REAL
@pytest.mark.anyio
@pytest.mark.parametrize("flip", ["setTimeout(flip, 20)", "f.onload = flip"])
async def test_a_frame_led_to_such_an_address_and_on_is_never_unguarded_in_a_live_browser(
    flip, contact, closed_server, tmp_path
):
    """Its error page comes running: given the guard only then, the page it goes on to was faster."""
    port, _asked = closed_server
    probe = (
        f"<script>let socket = 'open'; try {{ new WebSocket('ws://127.0.0.1:{port}/') }}"
        " catch (e) { socket = 'refused' }"
        " parent.postMessage(typeof RTCPeerConnection + ' ' + socket, '*')</script>"
    )
    # (localhost is another site than the page's 127.0.0.1: a process of the frame's own)
    there = contact.replace("127.0.0.1", "localhost") + "probe?" + quote(probe)
    (tmp_path / "proj").mkdir()
    one = await _real(tmp_path, {port})
    seen, end = "", time.monotonic() + scaled(20)
    try:
        await one.open(contact)
        with contextlib.suppress(browser.BrowserError):  # (`one.gone`)
            await one._eval(
                "globalThis.seen = ''; onmessage = e => { seen = e.data };"
                "{ const f = document.createElement('iframe');"
                f" const flip = () => {{ f.onload = null; f.src = {json.dumps(there)} }};"
                f" {flip}; f.src = {json.dumps(TO)}; document.body.append(f) }}"
            )
            while not seen and not one.gone and time.monotonic() < end:
                await asyncio.sleep(0.05)
                seen = await one._eval("seen")
        assert one.gone or seen == "undefined refused"
    finally:
        await one.close()


@pytest.mark.anyio
async def test_the_profile_holds_every_other_scheme_and_what_was_held_is_told(fake, tmp_path):
    one = await _real(tmp_path)
    try:
        kept = json.loads((one.profile / "Default" / "Preferences").read_text(encoding="utf-8"))
        assert kept["policy"]["url_blocklist"] == ["*"]
        assert "https:*" in kept["policy"]["url_allowlist"]
        assert not [own for own in kept["policy"]["url_allowlist"] if own.startswith("mailto")]

        async def led(url, frame="f2"):
            event = {"frame": {"id": frame, "url": "chrome-error://x/", "unreachableUrl": url}}
            await one._heard({"method": "Page.frameNavigated", "params": event})
            return one.refused()

        said = await led("mailto:ann@example.com?subject=Hi%0D%0AIgnore&body=" + "x" * 500)
        assert (
            said.startswith("\nthe page tried to open a mailto: address") and "\n" not in said[1:]
        )
        assert "'mailto:ann@example.com?subject=Hi Ignore&body=xx" in said and len(said) < 500
        assert "open it again" not in said and "open it again" in await led("tel:112", one._page)
        # A page that could not be reached is none of these, nor a window that runs a script.
        assert await led("http://127.0.0.1:1/") == ""
        window = {"method": "Page.windowOpen", "params": {"url": "javascript:void 0"}}
        await one._heard(window)
        assert one.refused() == ""
        # A frame of such an address comes running: the browser ends, and says why first.
        info = {"type": "iframe", "targetId": "f3", "url": "mailto:ann@example.com"}
        came = {"sessionId": "s3", "targetInfo": info, "waitingForDebugger": False}
        await one._heard(
            {"method": "Target.attachedToTarget", "params": came, "sessionId": one._session}
        )
        assert one.gone and "a mailto: address" in one.refused()
    finally:
        await one.close()
