"""What an agent answers a page's question (confirm, prompt, "leave the page?") in its own browser:
Cancel, and OK where the call that brings it up says so (`ok`) - on the real Chrome or Edge of this
machine; on a site, Full auto's judge looks at that OK first (the stand-in browser)."""

import http.server
import threading

import pytest

from app.toolbox import browser
from tests.conftest import scaled
from tests.test_browser import REAL, _real, chrome_waits, fake  # noqa: F401
from tests.test_browser_sites import _go, _setup, names, site  # noqa: F401
from tests.test_chat_flow import start_in_mode, text
from tests.test_full_auto_judge import said
from tests.test_judge_scenarios import judged, judging  # noqa: F401
from tests.test_spawn import call, step

PAGE = """<!doctype html><meta charset="utf-8"><title>Bookings</title>
<button id="del" onclick="document.title = 'deleted: ' + confirm('Delete Ada?')">Delete</button>
<button id="twice" onclick="document.title = [confirm('One?'), confirm('Two?')]">Twice</button>
<button id="name" onclick="document.title = 'name: ' + prompt('New name?', 'Ada')">Rename</button>
<button id="none">Nothing</button>
<button id="told" onclick="alert('Saved')">Told</button>
<button id="late" onclick="setTimeout(() => { document.title = confirm('Late?') }, 600)">Late</button>
<button id="both" onclick="alert('Careful'); document.getElementById('late').click()">Both</button>
<input id="note" oninput="window.addEventListener('beforeunload', e => e.preventDefault())">"""
HOW = ": Cancel was pressed. For OK, give ok in the call that brings the question up"


@REAL
def test_the_real_chrome_answers_ok_only_where_the_call_says_so(make_client, wait_run, project_dir):
    (project_dir / "a.html").write_text(PAGE, encoding="utf-8")
    (project_dir / "b.html").write_text("<title>Other</title>", encoding="utf-8")
    asked = [
        ("browser_open", {"url": "a.html"}),
        ("browser_click", {"selector": "#del"}),
        ("browser_click", {"selector": "#del", "ok": "yes"}),
        ("browser_click", {"selector": "#del"}),  # (the word held for its own call)
        ("browser_key", {"key": "Enter"}),  # (on the button clicked last)
        ("browser_key", {"key": "Enter", "ok": True}),  # (a switch, as models send one)
        ("browser_click", {"selector": "#twice", "ok": "yes"}),
        ("browser_click", {"selector": "#name", "ok": "Zoë"}),
        ("browser_click", {"selector": "#name", "ok": ""}),  # (filled in by reflex: not said)
        ("browser_type", {"selector": "#note", "text": "x"}),
        ("browser_open", {"url": "b.html"}),
        ("browser_open", {"url": "b.html", "ok": "yes"}),
    ]
    steps = [step(call(name, args, f"b{n}")) for n, (name, args) in enumerate(asked)]
    client, _model = make_client([*steps, text("done")])
    cid, run_id = start_in_mode(client, project_dir, "full_auto")
    calls = wait_run(client, cid, run_id, timeout=120)["tool_calls"]
    ends = [one["result"].split(" - ", 1)[-1] for one in calls]
    delete, pressed = "the page asked 'Delete Ada?'", "deleted: true\n"
    assert ends[1] == f"deleted: false\n{delete}{HOW}"
    assert ends[2] == f"{pressed}{delete}: OK was pressed"
    assert ends[3] == ends[1] == ends[4]
    assert ends[5] == ends[2]
    assert (
        ends[6] == f"true,false\nthe page asked 'One?': OK was pressed\nthe page asked 'Two?'{HOW}"
    )
    name = "the page asked 'New name?' and for a text (it offers 'Ada')"
    assert ends[7] == f"name: Zoë\n{name}: OK was pressed, with 'Zoë'"
    assert ends[8] == f"name: null\n{name}{HOW}"
    leave = "the page asked whether to leave it unsaved"
    assert calls[10]["status"] == "failed" and ends[10].endswith(f"\n{leave}{HOW}")
    assert ends[11] == f"Other\n{leave}: OK was pressed"


@REAL
@pytest.mark.anyio
async def test_the_real_chrome_waits_for_the_question_and_cancels_a_later_one(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(browser, "ASK_WAIT", scaled(5))
    (tmp_path / "proj").mkdir()
    page = tmp_path / "proj" / "a.html"
    page.write_text(PAGE, encoding="utf-8")
    one = await _real(tmp_path)
    try:
        await one.open(page.resolve().as_uri())
        with one.saying("yes"):
            await one.click_at(*await one.point("#late", None, None, None))
        assert one.refused() == "\nthe page asked 'Late?': OK was pressed"
        assert await one._eval("document.title") == "true"
        with one.saying("yes"):  # (an alert asks nothing: the question after it is waited for)
            await one.click_at(*await one.point("#both", None, None, None))
        alert = "\nthe page showed a dialog: {!r}; it was dismissed"
        assert one.refused() == f"{alert.format('Careful')}\nthe page asked 'Late?': OK was pressed"
        monkeypatch.setattr(browser, "ASK_WAIT", 0.1)
        nothing = "\nthe page asked nothing: OK was not pressed"
        for selector, line in (("#none", nothing), ("#told", alert.format("Saved") + nothing)):
            with one.saying("yes"):
                await one.click_at(*await one.point(selector, None, None, None))
            assert one.refused() == line
        # A timer's, once the call is over - also one that failed.
        with pytest.raises(browser.BrowserError), one.saying("yes"):
            await one.type("#nowhere", "x")
        later = "new Promise(done => setTimeout(() => done(confirm('Later?')), 50))"
        assert await one._eval(later, wait=True) is False
        assert one.refused() == f"\nthe page asked 'Later?'{HOW}"
    finally:
        await one.close()


@pytest.fixture
def two_hosts():
    """One server under two names: a page on 127.0.0.1 with a frame of localhost's, which Chrome
    gives a process of its own, and a page of localhost's that asks as it opens. The first asks
    before it is left once its note is written in, and Chrome knows of that from its load on: set
    only as the note was written, the question was twice not asked on GitHub's Linux (29 Dec 2026;
    never seen here in 90 tries, the cause not known)."""
    frame = """<button style="width: 300px; height: 150px" onclick="confirm('Frame?')">f</button>"""
    main = """<title>Main</title><button id="go" onclick="location = 'http://localhost:%d/asks'">
Go</button><button id="pop" onclick="window.open('about:blank').confirm('Window?');
document.title = confirm('Page?')">Pop</button><iframe id="f" src="http://localhost:%d/frame"
width="400" height="200"></iframe>
<input id="note"><script>window.addEventListener('beforeunload', e => {
if (document.getElementById('note').value) e.preventDefault() })</script>"""

    class Two(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            port = self.server.server_address[1]
            asks = "<title>Asks</title><script>document.title = confirm('Other?')</script>"
            page = {"/frame": frame, "/asks": asks}.get(self.path, main % (port, port))
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(page.encode())

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Two)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}/"
    server.shutdown()


@REAL
@pytest.mark.anyio
async def test_the_real_chrome_keeps_an_ok_for_the_host_it_was_judged_for(tmp_path, two_hosts):
    (tmp_path / "proj").mkdir()
    one = await _real(tmp_path)

    async def said(selector, host):
        await one.open(two_hosts)
        at = await one.point(selector, None, None, None)
        with one.saying("yes", host):
            await one.click_at(*at)
        return one.refused()

    try:
        other = "the page on localhost asked 'Other?'"
        judged_for = "Cancel was pressed, as the OK was for a page on 127.0.0.1"
        assert await said("#go", "127.0.0.1") == f"\n{other}: {judged_for}"
        assert await one._eval("document.title") == "false"
        # (the user's own pages, which nobody judged: any)
        assert await said("#go", None) == f"\n{other}: OK was pressed"
        # (nothing of whether Chrome lets a frame of another host ask at all)
        assert "'Frame?': OK" not in await said("#f", "127.0.0.1")
        # An open leaves a page of another host than the one it was judged for.
        await one.open(two_hosts)
        await one.click_at(*await one.point("#note", None, None, None))
        await one.type(None, "x")
        state = await one._eval(
            "[document.activeElement.id, document.getElementById('note').value, "
            "navigator.userActivation.hasBeenActive].join()"
        )
        with one.saying("yes", "localhost"):
            await one.open(two_hosts.replace("127.0.0.1", "localhost") + "asks")
        leave = "the page on 127.0.0.1 asked whether to leave it unsaved: OK was pressed"
        assert one.refused() == f"\n{leave}\n{other}{HOW}", state
        # A window the page opens: its question does not use up the page's OK.
        popped = await said("#pop", "127.0.0.1")
        assert "\nthe page on 127.0.0.1 asked 'Page?': OK was pressed" in popped
        assert "'Window?': OK" not in popped
    finally:
        await one.close()


@pytest.mark.usefixtures("fake", "names")
def test_on_a_site_an_ok_is_judged_first_whatever_the_button_says(
    site,  # noqa: F811
    judging,  # noqa: F811
    wait_run,
    project_dir,
    monkeypatch,
):
    monkeypatch.setattr(browser, "ASK_WAIT", 0.1)
    says, spoken = browser.Browser.saying, []
    monkeypatch.setattr(
        browser.Browser, "saying", lambda one, *ok: spoken.append(ok) or says(one, *ok)
    )
    port, _asked = site
    make, held = judged(
        judging, [said("fine", "Asked for."), said("risky", "Not asked."), said("fine", "Asked.")]
    )
    address = {"url": f"http://site.test:{port}/"}
    steps = [
        call("browser_open", address, "b1"),
        call("browser_click", {"text": "Start"}, "b2"),
        call("browser_key", {"key": "Tab"}, "b3"),
        call("browser_click", {"text": "Start", "ok": "yes"}, "b4"),
        call("browser_key", {"key": "Delete", "ok": True}, "b5"),
        call("browser_open", {**address, "ok": "yes"}, "b6"),
    ]
    client, _pid, cid = _setup(make, project_dir, [*map(step, steps), text("done")], "full_auto")
    snap = wait_run(client, cid, _go(client, cid))
    assert [one["status"] for one in snap["tool_calls"]] == [
        *["succeeded"] * 4,
        "denied",
        "succeeded",
    ]
    click, key, again = (one[0]["content"] for one in held["judge"].calls)
    for shown in (click, key, again):
        assert '"ok": "yes"' in shown
    for shown in (click, key):
        assert "and press OK on the question the page then asks" in shown
    assert "a question it asks as it opens, or on whether to leave the page open now" in again
    # (an OK goes with the site its judge was told)
    assert [one for one in spoken if one[0]] == [("yes", "site.test")] * 2
    assert "'Start'" in click and "'Start'" not in key


@REAL
def test_the_real_chrome_gives_a_page_the_key_a_keyboard_would(make_client, wait_run, project_dir):
    """A game goes by the key's place ("Space"), a field by its text."""
    (project_dir / "game.html").write_text(
        "<title>Game</title><p id=seen></p><p id=field></p><input id=name><script>"
        "onkeydown = e => { seen.textContent += `[${e.code}|${e.key}]` };"
        "oninput = e => { field.textContent = `(${e.target.value})` }</script>",
        encoding="utf-8",
    )
    asked = [("browser_open", {"url": "game.html"})]
    asked += [("browser_key", {"key": key}) for key in ("Space", " ", "a", "7", "ArrowUp")]
    asked += [("browser_type", {"selector": "#name", "text": "Zoe"})]
    asked += [
        ("browser_key", {"key": "Space"}),
        ("browser_key", {"key": "B"}),
        ("browser_read", {}),
    ]
    steps = [step(call(name, args, f"k{n}")) for n, (name, args) in enumerate(asked)]
    client, _model = make_client([*steps, text("done")])
    cid, run_id = start_in_mode(client, project_dir, "full_auto")
    read = wait_run(client, cid, run_id, timeout=120)["tool_calls"][-1]["result"]
    assert "[Space| ][Space| ][KeyA|a][Digit7|7][ArrowUp|ArrowUp]" in read, read
    assert "(Zoe B)" in read, read
