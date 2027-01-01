"""K-tarayici-disari A1: the agent's browser opens the sites the user allows - a project's list
(`allowed_web` kind "page"), each site with its Ask first mark; one marked on the web card, one not
on it opened unasked at Full auto (the one level since 0.2.1) and not listed; one marked, and a
form, a password or a payment on a site's page, go to Full auto's judge (0.2.1's k-ag-kartsiz). A site is faked by a name of a test's
own (site.test) for a server on loopback: the stand-in browser fetches it there, the real Chrome
is told so by --host-resolver-rules. Nothing reaches the network."""

import asyncio
import contextlib
import functools
import http.server
import json
import os
import socket
import threading
import time

import pytest

import app.toolbox.web
from app.agent.browser_mixin import ASK_FIRST, PAYS
from app.agent.risk_judge_mixin import JUDGE_OFF
from app.db.models import AllowedWeb
from app.judge import risk_judge
from app.toolbox import browser
from app.workspace import Workspace
from tests.test_browser import FAKE, REAL, _calls, chrome_waits, closed_server  # noqa: F401
from tests.test_chat_flow import text
from tests.test_full_auto_judge import said
from tests.test_judge_scenarios import judged, judging  # noqa: F401
from tests.test_parallel import until
from tests.test_spawn import call, step

ORIGIN = {"Origin": "http://127.0.0.1:8790"}
PAGE = b"<!doctype html><title>Site</title><h1>SITE-MARKER</h1><button id=b>Start</button>"


@pytest.fixture
def site():
    """A site's server on loopback; what it was asked for."""
    asked: list[str] = []

    class Site(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            asked.append(self.path)
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(PAGE)

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_address[1], asked
    server.shutdown()


# What a test's names stand for out there (`web.check`): nothing is looked up for real.
PUBLIC, INSIDE_IP = "93.184.216.34", "192.168.1.1"


@pytest.fixture(autouse=True)
def names(monkeypatch):
    monkeypatch.setattr(
        app.toolbox.web, "resolve", lambda host: [INSIDE_IP if host.startswith("lan.") else PUBLIC]
    )


# --- the rule ------------------------------------------------------------------------------


def test_a_site_is_told_from_this_machine_and_its_network():
    assert browser.site_of("http://127.0.0.1:5173/") is None
    assert browser.site_of("http://localhost:5173/") is None
    assert browser.site_of("docs/index.html") is None
    assert browser.site_of("file:///C:/x.html") is None
    assert browser.site_of(" https://Example.COM/docs ") == "example.com"
    assert browser.site_of("http://example.com:8080/") == "example.com"
    for inside in (
        "http://192.168.1.5/",
        "http://10.0.0.1/",
        "http://2130706433/",
        "https://localhost./",
        "http://app.localhost/",
        "http://[fd00::1]/",
        "http://169.254.169.254/",
    ):
        with pytest.raises(browser.BrowserError, match="this machine or its network"):
            browser.site_of(inside)
    # A name of one word, or a home network's (`web.check` judges the rest by its address).
    for inside in (
        "http://printer/",
        "https://router.lan/",
        "http://foo.internal/",
        "http://nas.home.arpa/",
        "https://x.corp/",
        "http://box.local/",
    ):
        with pytest.raises(browser.BrowserError, match="this machine or its network"):
            browser.site_of(inside)
    for odd in (
        "https://user@example.com/",
        "https://example.com%2f@x/",
        "https://example.com\\@x/",
    ):
        with pytest.raises(browser.BrowserError, match="with \\\\, @ or %"):
            browser.site_of(odd)


def test_what_a_sites_page_loads_is_judged():
    sites, closed = frozenset({"example.com"}), {8790}
    # The page itself: only an allowed site, on any port but a closed one.
    browser.outside("https://example.com/a", sites, closed, main=True)
    browser.outside("http://example.com:8080/a", sites, closed, main=True)
    refused = {
        ("https://other.org/", True): "not a site the user allowed",
        ("https://www.example.com/", True): "not a site the user allowed",
        ("http://example.com:8790/", True): "a closed port",
        ("http://127.0.0.1:5173/", True): "does not reach this machine",
        # What the page loads besides: https from any host out on the internet.
        ("http://cdn.example.net/x.js", False): "only https",
        ("http://example.com/x.css", False): "only https",
        ("https://10.0.0.1/x", False): "this machine or its network",
        ("https://127.0.0.1:5173/x", False): "does not reach this machine",
        ("http://localhost:5173/x", False): "does not reach this machine",
        ("https://cdn.example.net:8790/x", False): "a closed port",
        ("file:///C:/Windows/win.ini", False): "does not reach this machine or a file",
    }
    for (url, main), why in refused.items():
        with pytest.raises(browser.BrowserError, match=why):
            browser.outside(url, sites, closed, main=main)
    browser.outside("https://cdn.example.net/x.js", sites, closed, main=False)


@pytest.mark.anyio
async def test_the_judge_of_a_browser_that_went_out(tmp_path):
    """The page's own frame (its target's id) only to an allowed site; a frame in it and what
    it loads as any other load; the refusals said in the next result."""
    one = browser.Browser(tmp_path, "a")
    one.away, one._page, one.sites, one.closed = True, "t1", frozenset({"site.test"}), {9}
    one._project = Workspace(str(tmp_path))
    told: list[str] = []

    async def tell(method, params, session):
        told.append(method)

    one._tell = tell  # type: ignore[method-assign]

    async def judge(url, kind="Document", frame="t1", method="GET"):
        await one._judge(
            {
                "params": {
                    "requestId": "r",
                    "resourceType": kind,
                    "frameId": frame,
                    "request": {"url": url, "method": method},
                }
            }
        )
        return told.pop()

    assert await judge("http://site.test:5000/") == "Fetch.continueRequest"
    # (an allowed name that stands for an inside address: refused as the page itself)
    one.sites = frozenset({"site.test", "lan.test"})
    assert await judge("http://lan.test:5000/") == "Fetch.failRequest"
    assert "lan.test is on this machine or its network" in one.refused()
    assert await judge("https://other.test/") == "Fetch.failRequest"
    assert await judge("https://other.test/", frame="f2") == "Fetch.continueRequest"
    assert await judge("http://other.test/", frame="f2") == "Fetch.failRequest"
    assert await judge("http://127.0.0.1:5000/x", kind="Fetch", frame="f2") == "Fetch.failRequest"
    assert await judge("data:text/plain,x", kind="Image") == "Fetch.continueRequest"
    said = one.refused()
    assert "other.test is not a site the user allowed" in said
    assert "http://other.test/: only https" in said and "127.0.0.1:5000" in said
    # A2: a form the page or a frame of it sends goes once, right after a yes - never else.
    assert await judge("http://site.test:5000/in", method="POST") == "Fetch.failRequest"
    assert await judge("https://pay.test/in", frame="f2", method="POST") == "Fetch.failRequest"
    assert "tried to send a form" in one.refused()
    one.posting = time.monotonic() + 10
    # (a yes is for an action on the page itself: a frame's form still is not sent)
    assert await judge("https://pay.test/in", frame="f2", method="POST") == "Fetch.failRequest"
    assert await judge("http://site.test:5000/in", method="POST") == "Fetch.continueRequest"
    assert await judge("http://site.test:5000/in", method="POST") == "Fetch.failRequest"
    # (a page's own fetch POST is not a form: not asked)
    assert (
        await judge("https://api.test/x", kind="XHR", frame="t1", method="POST")
        == "Fetch.continueRequest"
    )


def test_what_waits_for_the_users_yes_on_a_sites_page():
    def seen(**over):
        return {
            "host": "site.test",
            "words": "",
            "password": False,
            "posts": False,
            "frame": False,
            **over,
        }

    assert browser.stop(None, "click")[0] == "sign"  # (what cannot be read waits)
    assert browser.stop(seen(frame=True), "type")[0] == "sign"
    assert browser.stop(seen(password=True), "type") == (
        "password",
        "type into a password field",
        "site.test",
    )
    assert browser.stop(seen(words="Sign in", editable=True), "type") is None
    # (what has the focus and cannot be seen into - a closed shadow root's host - waits)
    assert browser.stop(seen(editable=True, hidden=True), "type")[0] == "field"
    assert browser.stop(seen(), "type")[0] == "field"
    assert browser.stop(seen(words="Pay"), "click") == (
        "sign",
        "click a button or link - the page's own words on it: 'Pay'",
        "site.test",
    )
    assert browser.keys_held(seen(hidden=True)) and not browser.keys_held(seen())
    assert browser.stop(seen(posts=True, words="Go"), "click")[0] == "form"
    assert browser.stop(seen(posts=True), "press")[0] == "form"
    for words in (
        "Sign in",
        "LOG IN",
        "Pay now",
        "Checkout",
        "Buy",
        "Subscribe",
        "Place order",
        "Delete account",
        "Satın al",
        "Giriş yap",
    ):
        assert browser.stop(seen(words=words), "click")[0] == "sign", words
    for words in ("Display", "Payload", "Docs", "Start", "Logo"):
        assert browser.stop(seen(words=words), "click") is None, words


def test_screenshots_older_than_a_week_are_swept(tmp_path):
    (tmp_path / "shots").mkdir()
    for name in ("old.png", "new.png"):
        (tmp_path / "shots" / name).write_bytes(b"x")
    week = time.time() - browser.SHOTS_KEPT - 60
    os.utime(tmp_path / "shots" / "old.png", (week, week))
    browser.sweep(tmp_path, keep=set())
    assert [p.name for p in (tmp_path / "shots").iterdir()] == ["new.png"]


# --- the card, end to end on the stand-in browser -------------------------------------------


@pytest.fixture
def fake(monkeypatch):
    monkeypatch.setenv("KOLONI_BROWSER_FAKE", FAKE)


def _setup(make_client, project_dir, steps, mode):
    client, _model = make_client(steps)
    client.headers.update(ORIGIN)
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    assert (
        client.patch(f"/api/conversations/{cid}", json={"permission_mode": mode}).status_code == 200
    )
    return client, pid, cid


def _go(client, cid):
    return client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}).json()["run"][
        "id"
    ]


def _asked(client, cid):
    snap = until(client, cid, lambda s: any(w["status"] == "proposed" for w in s["web_requests"]))
    return next(w for w in snap["web_requests"] if w["status"] == "proposed")


def _allow(client, cid, host, ask_first=False):
    made = client.post(f"/api/conversations/{cid}/allowed-web", json={"host": host, "kind": "page"})
    assert made.status_code == 200, made.text
    rule = made.json()
    if ask_first:
        rule = client.patch(f"/api/allowed-web/{rule['id']}", json={"ask_first": True}).json()
    return rule


def test_a_site_marked_ask_first_is_judged_told_so_and_keeps_no_rule(
    fake,
    site,
    judging,  # noqa: F811
    wait_run,
    project_dir,
):
    """0.2.1's k-ag-kartsiz, the owner's Q3: Full auto's judge decides in the user's place."""
    port, _asked_paths = site
    make, held = judged(judging, [said("fine", "The user asked for this site.")])
    client, _pid, cid = _setup(
        make,
        project_dir,
        [step(call("browser_open", {"url": f"http://site.test:{port}/"}, "b1")), text("done")],
        "full_auto",
    )
    rule = _allow(client, cid, "SITE.test", ask_first=True)
    assert (rule["host"], rule["ask_first"]) == ("site.test", True)
    snap = wait_run(client, cid, _go(client, cid))
    assert _calls(client, cid)["browser_open"]["status"] == "succeeded"
    (asked,) = held["judge"].calls
    assert f"- {ASK_FIRST.format(host=chr(34) + 'site.test' + chr(34))}\n" in asked[0]["content"]
    assert [(r["host"], r["ask_first"]) for r in snap["allowed_web"]] == [("site.test", True)]
    assert snap["web_requests"] == []


def test_an_allowed_site_opens_unasked_and_a_refusal_is_on_record_as_denied(
    fake,
    site,
    judging,  # noqa: F811
    wait_run,
    project_dir,
):
    port, asked = site
    make, held = judged(judging, [said("risky", "Nobody asked for it.")])
    client, _pid, cid = _setup(
        make,
        project_dir,
        [
            step(call("browser_open", {"url": f"http://site.test:{port}/"}, "b1")),
            step(call("browser_open", {"url": f"http://other.test:{port}/"}, "b2")),
            text("done"),
        ],
        "full_auto",
    )
    _allow(client, cid, "site.test")
    _allow(client, cid, "other.test", ask_first=True)  # (judged at Full auto)
    wait_run(client, cid, _go(client, cid))
    opened = [
        t
        for t in client.get(f"/api/conversations/{cid}").json()["tool_calls"]
        if t["name"] == "browser_open"
    ]
    assert [t["status"] for t in opened] == ["succeeded", "denied"]
    assert opened[1]["result"].endswith(risk_judge.REFUSED)
    assert len(held["judge"].calls) == 1  # (the listed site was never judged)
    assert asked == ["/"]  # (other.test was never asked for)


def test_at_full_auto_a_site_not_on_the_list_opens_unasked_and_is_not_listed(
    fake, site, make_client, wait_run, project_dir
):
    port, asked = site
    client, _pid, cid = _setup(
        make_client,
        project_dir,
        [step(call("browser_open", {"url": f"http://site.test:{port}/"}, "b1")), text("done")],
        "full_auto",
    )
    snap = wait_run(client, cid, _go(client, cid))
    assert _calls(client, cid)["browser_open"]["status"] == "succeeded"
    assert snap["web_requests"] == [] and snap["allowed_web"] == [] and asked == ["/"]


LOGIN = (
    '<title>Login</title><button>Start</button><form method="post" action="/in">'
    '<input id="user"><input id="pw" type="password"><button>Sign in</button></form>'
)


def test_a_password_and_a_form_on_a_site_are_judged_at_full_auto(
    fake,
    judging,  # noqa: F811
    wait_run,
    project_dir,
    tmp_path,
):
    folder = tmp_path / "login"
    folder.mkdir()
    (folder / "index.html").write_text(LOGIN, encoding="utf-8")

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(Quiet, directory=str(folder))
    )
    threading.Thread(target=server.serve_forever, daemon=True).start()
    make, held = judged(judging, [said("fine", "Asked to sign in."), said("risky", "Not asked.")])
    try:
        client, _pid, cid = _setup(
            make,
            project_dir,
            [
                step(
                    call(
                        "browser_open",
                        {"url": f"http://site.test:{server.server_address[1]}/"},
                        "b1",
                    )
                ),
                step(call("browser_type", {"selector": "#user", "text": "murat"}, "b2")),
                step(call("browser_type", {"selector": "#pw", "text": "hunter2-SECRET"}, "b3")),
                step(call("browser_click", {"text": "Start"}, "b4")),
                step(call("browser_click", {"text": "Sign in"}, "b5")),
                step(call("browser_key", {"key": "x"}, "b6")),
                step(call("browser_key", {"key": "Space"}, "b6s")),
                step(call("browser_key", {"key": "Tab"}, "b7")),
                text("done"),
            ],
            "full_auto",
        )
        snap = wait_run(client, cid, _go(client, cid))
    finally:
        server.shutdown()
    done = [(t["name"], t["status"]) for t in snap["tool_calls"]]
    assert done == [
        ("browser_open", "succeeded"),
        ("browser_type", "succeeded"),
        ("browser_type", "succeeded"),
        ("browser_click", "succeeded"),
        ("browser_click", "denied"),
        ("browser_key", "failed"),
        ("browser_key", "failed"),
        ("browser_key", "succeeded"),
    ]
    password, form = (one[0]["content"] for one in held["judge"].calls)
    assert '"type into a password field"' in password and '"text_chars": 14' in password
    assert '"send a form' in form and "Sign in" in form and risk_judge.GUIDANCE["page"] in form
    # (the review's P3: what was typed into an ordinary field is shown to the form's judge; the
    # password, by its length only)
    assert "murat" in form and "text_chars" in form
    assert risk_judge.GUIDANCE["pays"] not in form  # (a sign-in pays nothing)
    # (a key at a time into the password field - focused by browser_type - is never pressed)
    assert "not pressed" in snap["tool_calls"][5]["result"]
    assert "SECRET" not in json.dumps([password, form])  # (the judge sees its length only)
    assert snap["web_requests"] == [] and snap["allowed_web"] == []


@pytest.mark.parametrize(
    "page, pays", [(LOGIN, False), (LOGIN.replace("Sign in", "Pay now"), True)]
)
def test_a_click_at_a_mark_on_sign_in_or_pay_is_judged_as_its_words_are(
    fake,
    judging,  # noqa: F811
    wait_run,
    project_dir,
    tmp_path,
    page,
    pays,
):
    """K-gorsel-motor: A2 looks at what is at a mark's point, as at x, y. A button that pays (the
    owner's Q4) is told so: fine only on the user's own words for that payment."""
    folder = tmp_path / "login"
    folder.mkdir()
    (folder / "index.html").write_text(page, encoding="utf-8")

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(Quiet, directory=str(folder))
    )
    threading.Thread(target=server.serve_forever, daemon=True).start()
    make, held = judged(judging, [said("risky", "Not asked.")])
    try:
        client, _pid, cid = _setup(
            make,
            project_dir,
            [
                step(
                    call(
                        "browser_open",
                        {"url": f"http://site.test:{server.server_address[1]}/"},
                        "b1",
                    )
                ),
                step(call("browser_screenshot", {"marks": True}, "b2")),
                step(call("browser_click", {"mark": 2}, "b3")),
                text("done"),
            ],
            "full_auto",
        )
        snap = wait_run(client, cid, _go(client, cid))
    finally:
        server.shutdown()
    words = "Pay now" if pays else "Sign in"
    assert f"2: button '{words}'" in snap["tool_calls"][1]["result"]
    assert snap["tool_calls"][2]["status"] == "denied"
    (asked,) = held["judge"].calls
    assert '"send a form' in asked[0]["content"] and words in asked[0]["content"]
    assert (PAYS in asked[0]["content"]) is pays
    assert (risk_judge.GUIDANCE["pays"] in asked[0]["content"]) is pays


def test_an_allowed_name_that_stands_for_an_inside_address_is_not_opened(
    fake, site, make_client, wait_run, project_dir
):
    """As a web request: what the name stands for is looked up after the yes, and an inside
    address - wildcard DNS, a rebinding name - is refused before the browser goes there."""
    port, asked = site
    client, _pid, cid = _setup(
        make_client,
        project_dir,
        [step(call("browser_open", {"url": f"http://lan.test:{port}/"}, "b1")), text("done")],
        "full_auto",
    )
    _allow(client, cid, "lan.test")
    wait_run(client, cid, _go(client, cid))
    opened = _calls(client, cid)["browser_open"]
    assert (
        opened["status"] == "failed"
        and "lan.test is on this machine or its network" in opened["result"]
    )
    assert asked == []


def test_a_site_unlisted_or_marked_while_the_browser_runs_is_out_from_the_next_call(
    fake,
    site,
    judging,  # noqa: F811
    wait_run,
    project_dir,
    gate,
):
    port, _asked_paths = site
    opens = [
        step(call("browser_open", {"url": f"http://{host}.test:{port}/"}, f"b{n}"))
        for n, host in enumerate(("site", "other", "third", "fourth"))
    ]
    # (the judge of third.test holds while the user changes the list)
    make, held = judged(judging, [gate.step(said("fine")), said("risky")])
    client, _pid, cid = _setup(make, project_dir, [*opens, text("done")], "full_auto")
    rule = _allow(client, cid, "site.test")
    _allow(client, cid, "third.test", ask_first=True)
    _allow(client, cid, "fourth.test", ask_first=True)
    run_id = _go(client, cid)
    # site.test is listed, other.test is not: both open unasked and the browser holds them.
    gate.wait_partial()
    (one,) = client.app.state.runner._browsers.values()
    assert one.sites == {"site.test", "other.test"}
    # The user takes site.test off the list and marks other.test Ask first: both are gone
    # from the next call, not kept as a let-through.
    assert client.delete(f"/api/allowed-web/{rule['id']}").status_code == 204
    _allow(client, cid, "other.test", ask_first=True)
    gate.release()
    wait_run(client, cid, run_id)
    assert one.sites == {"third.test"}, one.sites
    assert len(held["judge"].calls) == 2  # (third.test, then fourth.test)


def test_a_site_is_listed_by_its_name_and_only_a_site_is_marked(make_client, project_dir):
    client, _pid, cid = _setup(make_client, project_dir, [], "full_auto")
    # Judged as an agent's open is (`site_of`), and said why in words of the user's.
    for bad, why in (
        ("localhost", "not a site"),
        ("http://192.168.0.1/", "network"),
        ("http://[::1]:5173/", "not a site"),
        ("printer", "network"),
        ("nas.lan", "network"),
        ("a@b.test", "@"),
    ):
        refused = client.post(
            f"/api/conversations/{cid}/allowed-web", json={"host": bad, "kind": "page"}
        )
        assert refused.status_code == 422, bad
        assert why in refused.json()["detail"] and "browser_open" not in refused.json()["detail"]
    one = _allow(client, cid, "https://Example.com:8443/x")
    assert (one["host"], one["conversation_id"]) == ("example.com", None)
    assert _allow(client, cid, "example.com")["id"] == one["id"]  # (one rule for one site)
    # (0.2.1: a host to GET from is no rule - 410; one from before is no site, and has no mark)
    host = client.post(f"/api/conversations/{cid}/allowed-web", json={"host": "example.com"})
    assert host.status_code == 410
    with client.app.state.session_factory() as session:
        kept = AllowedWeb(conversation_id=cid, kind="host", host="example.com")
        session.add(kept)
        session.commit()
        kept_id = kept.id
    assert client.patch(f"/api/allowed-web/{kept_id}", json={"ask_first": True}).status_code == 404
    # From another place than the app's own page: no.
    assert (
        client.patch(
            f"/api/allowed-web/{one['id']}",
            json={"ask_first": True},
            headers={"Origin": "http://evil.example"},
        ).status_code
        == 403
    )


def test_a_site_is_the_projects_added_on_its_settings_and_outlives_the_chat(
    make_client, project_dir
):
    client, pid, cid = _setup(make_client, project_dir, [], "full_auto")
    sites = f"/api/projects/{pid}/sites"
    made = client.post(sites, json={"host": "Docs.test", "ask_first": True})
    assert made.status_code == 200, made.text
    site = made.json()
    assert (site["host"], site["ask_first"], site["project_id"], site["conversation_id"]) == (
        "docs.test",
        True,
        pid,
        None,
    )
    assert client.post(sites, json={"host": "printer"}).status_code == 422
    # Allowed again in a chat: the one rule it was; every chat of the project has it.
    assert _allow(client, cid, "docs.test")["id"] == site["id"]
    assert [r["id"] for r in client.get(f"/api/conversations/{cid}").json()["allowed_web"]] == [
        site["id"]
    ]
    with client.app.state.session_factory() as session:  # (a GET rule from before 0.2.1)
        kept = AllowedWeb(conversation_id=cid, kind="host", host="api.test")
        session.add(kept)
        session.commit()
        get = {"id": kept.id}
    # The chat goes for good, with its own GET rule; the site stays the project's.
    assert client.patch(f"/api/conversations/{cid}", json={"archived": True}).status_code == 200
    assert client.post("/api/conversations/delete", json={"ids": [cid]}).json()["deleted"] == [cid]
    assert client.delete(f"/api/allowed-web/{get['id']}").status_code == 404
    assert [r["host"] for r in client.get(sites).json()] == ["docs.test"]
    assert (
        client.patch(f"/api/allowed-web/{site['id']}", json={"ask_first": False}).json()[
            "ask_first"
        ]
        is False
    )
    assert client.delete(f"/api/allowed-web/{site['id']}").status_code == 204
    assert client.get(sites).json() == []
    assert (
        client.post(
            sites, json={"host": "x.test"}, headers={"Origin": "http://evil.example"}
        ).status_code
        == 403
    )
    long = client.post(sites, json={"host": ".".join(["a" * 60] * 4) + ".abcdef.test"})
    assert (long.status_code, long.json()["detail"]) == (
        422,
        "a site's name is at most 253 characters",
    )


def test_a_chat_moved_into_a_project_brings_its_sites_and_keeps_ask_first(make_client, project_dir):
    client, pid, _cid = _setup(make_client, project_dir, [], "full_auto")
    plain = client.post("/api/conversations", json={}).json()["id"]
    marked = _allow(client, plain, "docs.test", ask_first=True)
    assert (marked["conversation_id"], marked["project_id"]) == (plain, None)
    _allow(client, plain, "own.test")
    client.post(f"/api/projects/{pid}/sites", json={"host": "docs.test"})
    assert client.patch(f"/api/conversations/{plain}", json={"project_id": pid}).status_code == 200
    # One rule a site, the project's; the chat's Ask first is kept, never lost for the move.
    sites = client.get(f"/api/projects/{pid}/sites").json()
    assert sorted((s["host"], s["ask_first"], s["conversation_id"]) for s in sites) == [
        ("docs.test", True, None),
        ("own.test", False, None),
    ]
    assert sorted(
        r["host"] for r in client.get(f"/api/conversations/{plain}").json()["allowed_web"]
    ) == ["docs.test", "own.test"]
    assert client.app.state.runner._page_rules(plain) == {"docs.test": True, "own.test": False}


def test_a_site_held_twice_is_asked_about_if_either_rule_says_so(make_client, project_dir):
    client, pid, cid = _setup(make_client, project_dir, [], "full_auto")
    client.post(f"/api/projects/{pid}/sites", json={"host": "docs.test"})
    runner = client.app.state.runner
    # (As a chat moved in before its sites went with it: its own marked rule beside the project's.)
    with runner._factory() as session:
        session.add(AllowedWeb(conversation_id=cid, kind="page", host="docs.test", ask_first=True))
        session.commit()
    assert runner._page_rules(cid) == {"docs.test": True}


# --- the real Chrome ------------------------------------------------------------------------


async def _away(tmp_path, port, sites=frozenset({"site.test"}), closed=frozenset(), resolver=None):
    (tmp_path / "proj").mkdir(exist_ok=True)
    one = browser.Browser(tmp_path / "scratch", "agent1")
    command = browser.find_browser()
    assert command is not None
    # (A test's names only - and nothing else resolves, the network never reached.)
    await one.start(
        command,
        Workspace(str(tmp_path / "proj")),
        set(closed),
        away=True,
        resolver=resolver
        if resolver is not None
        else "MAP site.test 127.0.0.1, MAP other.test 127.0.0.1, MAP * ~NOTFOUND, ",
    )
    one.sites = sites
    return one


@REAL
@pytest.mark.anyio
async def test_the_real_chrome_opens_an_allowed_site_and_keeps_it_from_this_machine(tmp_path, site):
    port, asked = site
    one = await _away(tmp_path, port)
    try:
        assert (await one.open(f"http://site.test:{port}/")).endswith(" - Site")
        assert "SITE-MARKER" in await one.read()
        said = await one._eval(
            f"Promise.all([fetch('http://127.0.0.1:{port}/loop').then(() => 'got', () => 'no'),"
            f" fetch('http://other.test:{port}/plain').then(() => 'got', () => 'no'),"
            " (() => { try { new WebSocket('ws://site.test/'); return 'made' }"
            "          catch (e) { return e.name } })(),"
            " (() => { try { new WebSocket('wss://127.0.0.1/'); return 'made' }"
            "          catch (e) { return e.name } })()]).then(r => r.join(' '))",
            wait=True,
        )
        assert said == "no no SecurityError SecurityError"
        # The page takes itself to a site not on the list: refused.
        await one._eval(f"setTimeout(() => location.href = 'http://other.test:{port}/away', 10)")
        await asyncio.sleep(1.5)
        refused = one.refused()
        assert "other.test is not a site the user allowed" in refused
        assert "/loop" not in asked and "/plain" not in asked and "/away" not in asked
        assert "127.0.0.1" in refused and "only https" in refused
    finally:
        await one.close()


@REAL
@pytest.mark.anyio
async def test_the_real_chrome_that_went_out_resolves_nothing_of_this_machine(
    tmp_path, site, monkeypatch
):
    """The backstop behind the judge, for what it does not see (a worker's socket): with every
    load let through, this machine by name or address still does not resolve."""
    port, asked = site
    monkeypatch.setattr(browser, "outside", lambda *args, **kwargs: None)
    monkeypatch.setattr(browser, "looked_up", lambda url: asyncio.sleep(0))  # (a judge too)
    one = await _away(tmp_path, port, resolver="")
    try:
        for url in (
            f"http://127.0.0.1:{port}/a",
            f"http://localhost:{port}/b",
            f"http://[::1]:{port}/c",
        ):
            with contextlib.suppress(browser.BrowserError):
                await one.open(url)
        assert asked == []
    finally:
        await one.close()


def test_no_rule_of_the_inside_takes_every_name():
    """B-361: Chrome matches a rule against host:port too - "*:*" took example.com:443."""
    assert "*:*" not in browser.INSIDE and "*::*" in browser.INSIDE


@REAL
@pytest.mark.anyio
async def test_the_real_chrome_that_went_out_does_not_reach_an_ipv6_server_here(
    tmp_path, monkeypatch
):
    """The rules out of `INSIDE` alone keep a server on [::1] out of reach. The tests before
    B-361 each put `MAP * ~NOTFOUND` in front, so no name was ever resolved by those rules -
    and "*:*" refusing every one went unseen."""

    class Six(http.server.ThreadingHTTPServer):
        address_family = socket.AF_INET6

    asked: list[str] = []

    class Here(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            asked.append(self.path)
            self.send_response(200)
            self.end_headers()

        def log_message(self, *args):
            pass

    try:
        server = Six(("::1", 0), Here)
    except OSError:
        pytest.skip("no IPv6 loopback on this machine")
    threading.Thread(target=server.serve_forever, daemon=True).start()
    # (Every judge let through - the page's own lookup refuses [::1] too - so only the rules.)
    monkeypatch.setattr(browser, "outside", lambda *args, **kwargs: None)
    monkeypatch.setattr(browser, "looked_up", lambda url: asyncio.sleep(0))
    one = await _away(tmp_path, 0, resolver="")
    try:
        with contextlib.suppress(browser.BrowserError):
            await one.open(f"http://[::1]:{server.server_address[1]}/six")
        assert asked == []
    finally:
        await one.close()
        server.shutdown()


@REAL
@pytest.mark.anyio
async def test_the_real_chrome_sees_a_password_and_a_form_and_holds_the_form_till_a_yes(tmp_path):
    """A2 on the real Chrome: what a click or typing reaches is seen in a world of KOLONİ's
    own - a page that hides it from its own scripts does not hide it - and a form the page
    sends by itself is refused until a yes."""
    posted: list[str] = []

    class Login(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(
                b"<title>Login</title><form method=post action=/in><input id=pw type=password>"
                b"<button id=go style='width:200px;height:40px'>Sign in</button></form>"
                b"<script>document.elementFromPoint = () => null;"
                b" Element.prototype.closest = function () { return null };</script>"
            )

        def do_POST(self):
            posted.append(self.path)
            self.send_response(303)
            self.send_header("Location", "/")
            self.end_headers()

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Login)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_address[1]
    one = await _away(tmp_path, port)
    try:
        await one.open(f"http://site.test:{port}/")
        at, _named = await one.point("#go", None, None, None)
        assert browser.stop(await one.what(at=at), "click") == (
            "form",
            "send a form - the page's own words on it: 'Sign in'",
            "site.test",
        )
        assert browser.stop(await one.what(selector="#pw"), "type")[0] == "password"
        await one._eval("document.getElementById('pw').focus()")
        assert browser.stop(await one.what(), "type")[0] == "password"  # (the focused field)
        # The page sends it by itself: refused, nothing posted.
        await one._eval("document.forms[0].submit()")
        await asyncio.sleep(1.0)
        assert "tried to send a form" in one.refused() and posted == []
        # After a yes, the click sends it once.
        await one.open(f"http://site.test:{port}/")
        one.posting = time.monotonic() + browser.LOAD_WAIT
        await one.click_at(at, "#go")
        assert posted == ["/in"] and one.posting == 0.0
    finally:
        await one.close()
        server.shutdown()


@REAL
@pytest.mark.anyio
async def test_the_real_chrome_guards_a_workers_socket_and_looks_at_the_field_once_focused(
    tmp_path, site, closed_server
):  # noqa: F811
    """Security review: a Blob worker's WebSocket reached a closed port; a page that names
    another field, turns one into a password field as it is focused, or hides one in a closed
    shadow root, typed with no card. What is typed into is looked at once it has the focus,
    in KOLONİ's own world."""
    port, _asked_paths = site
    closed, upgrades = closed_server
    one = await _away(tmp_path, port, closed={closed})
    try:
        await one.open(f"http://site.test:{port}/")
        said = await one._eval(
            "new Promise(r => { const w = new Worker(URL.createObjectURL(new Blob(["
            f"\"try {{ new WebSocket('wss://site.test:{closed}/w'); postMessage('made') }}"
            ' catch (e) { postMessage(e.name) }"]))); w.onmessage = e => r(e.data);'
            " setTimeout(() => r('timeout'), 3000) })",
            wait=True,
        )
        assert said == "SecurityError" and upgrades == []
        await one._eval(
            "document.body.innerHTML = '<input id=q><input id=pw type=password>"
            "<input id=t data-k=password onfocus=this.type=this.dataset.k>"
            "<x-box id=box></x-box>';"
            "const pw = document.getElementById('pw');"
            "const real = Document.prototype.querySelector;"
            "document.querySelector = s => s === '#q' ? pw : real.call(document, s);"
            "const root = document.getElementById('box').attachShadow("
            "{ mode: 'closed', delegatesFocus: true }); root.innerHTML = '<input type=password>'"
        )
        seen: list = []

        async def judge(found):
            seen.append(found)
            raise browser.BrowserError("held")  # (the card's no: nothing typed)

        for selector, kind in (("#q", "password"), ("#t", "password"), ("#box", "field")):
            seen.clear()
            with pytest.raises(browser.BrowserError, match="held"):
                await one.type(selector, "x", judge)
            assert browser.stop(seen[0], "type")[0] == kind, (selector, seen)
        assert await one._eval("document.getElementById('pw').value") == ""
    finally:
        await one.close()


@REAL
@pytest.mark.anyio
async def test_the_real_chrome_does_not_follow_a_page_to_an_allowed_name_that_is_inside(
    tmp_path, site
):
    port, asked = site
    one = await _away(
        tmp_path,
        port,
        sites=frozenset({"site.test", "lan.test"}),
        resolver="MAP site.test 127.0.0.1, MAP lan.test 127.0.0.1, MAP * ~NOTFOUND, ",
    )
    try:
        await one.open(f"http://site.test:{port}/")
        await one._eval(f"setTimeout(() => location.href = 'http://lan.test:{port}/away', 10)")
        await asyncio.sleep(1.5)
        assert "lan.test is on this machine or its network" in one.refused()
        assert "/away" not in asked
    finally:
        await one.close()


def _served(page):
    """A page of a test's own on loopback, as site.test: (server, its address)."""

    class One(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(page.encode())

        do_POST = do_GET

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), One)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://site.test:{server.server_address[1]}/"


@pytest.mark.parametrize(
    "form, typed, asked, pays",
    [
        (
            '<form method="post" action="/todo"><input id="f"><button>Add</button></form>',
            "buy milk",
            True,
            False,
        ),
        (
            '<form method="get" action="/s"><input id="f"><button>Search</button></form>',
            "how to pay taxes",
            False,
            False,
        ),
        (
            '<form method="post" action="/pay"><input id="f"><button>Place order</button></form>',
            "4242",
            True,
            True,
        ),
    ],
)
def test_s2_enter_in_a_field_is_read_by_its_forms_submit_never_by_what_was_typed(
    fake,
    judging,  # noqa: F811
    wait_run,
    project_dir,
    form,
    typed,
    asked,
    pays,
):
    """The review's S2: "pays" was read off the focused field's own value - a to-do's "buy milk"
    paid, a search for "how to pay taxes" was a pay button, and Enter in a checkout field paid
    nothing. A key pressed in a field now reads its form's submit control."""
    server, url = _served(f"<title>Form</title>{form}")
    make, held = judged(judging, [said("fine", "Asked.")])
    try:
        client, _pid, cid = _setup(
            make,
            project_dir,
            [
                step(call("browser_open", {"url": url}, "b1")),
                step(call("browser_type", {"selector": "#f", "text": typed}, "b2")),
                step(call("browser_key", {"key": "Enter"}, "b3")),
                text("done"),
            ],
            "full_auto",
        )
        wait_run(client, cid, _go(client, cid))
    finally:
        server.shutdown()
    prompts = [one[0]["content"] for one in held["judge"].calls]
    assert len(prompts) == int(asked), prompts
    assert any(PAYS in one for one in prompts) is pays


@pytest.mark.parametrize("off", [False, True])
def test_an_ask_first_site_and_a_form_run_where_the_judge_cannot_look_or_is_off(
    fake, make_client, wait_run, project_dir, off
):
    server, url = _served(LOGIN)
    try:
        client, _pid, cid = _setup(
            make_client,
            project_dir,
            [
                step(call("browser_open", {"url": url}, "b1")),
                step(call("browser_click", {"text": "Sign in"}, "b2")),
                text("done"),
            ],
            "full_auto",
        )
        _allow(client, cid, "site.test", ask_first=True)
        if off:
            assert client.patch("/api/settings", json={"full_auto_judge": False}).is_success
        snap = wait_run(client, cid, _go(client, cid))
    finally:
        server.shutdown()
    rows = {t["provider_call_id"]: t for t in snap["tool_calls"]}
    assert [rows[one]["status"] for one in ("b1", "b2")] == ["succeeded", "succeeded"]
    end = JUDGE_OFF if off else "could not look"
    assert all(end in rows[one]["why_asked"] for one in ("b1", "b2")), rows


def test_a_file_opens_at_a_part_of_it_by_the_same_rules(tmp_path):
    """`page.html#programme`, `page.html?day=2` (live: "is not a file of the project"): the file is
    looked up without it, the address opened with it - and nothing more is let through by it."""
    for name in ("docs/index.html", "C#/a.html", "secret.key"):
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_text("<p>hi</p>", encoding="utf-8")
    ws, whole = Workspace(str(tmp_path)), tmp_path / "docs" / "index.html"
    page = whole.resolve().as_uri()
    for tail in ("#programme", "?day=2", "?day=2#a/../b%20c"):
        for named in ("docs/index.html", str(whole), page):
            assert browser.allowed(named + tail, ws, set()) == page + tail
    # (one in a name is the name's, as before)
    sharp = (tmp_path / "C#" / "a.html").resolve().as_uri()
    assert "C%23" in sharp and browser.allowed("C#/a.html", ws, set()) == sharp
    assert browser.allowed(f"{sharp}#a", ws, set()) == f"{sharp}#a"
    outside = "outside the project|never opened"
    refused = {
        "../outside.html#a": outside,
        "docs/missing.html#a": "is not a file of the project",
        "docs/missing.html#/../../../outside.html": outside,
        "docs#a": "is not a file of the project",
        "secret.key?x#a": "secret",
        "https://example.com/#a": "is not on this machine",
        "file://host/share/x.html#a": "is not a file of the project",
        "//host/share/x.html#a": outside,
        "\\\\host\\share\\x.html?a": f"{outside}|is not a file",  # (a name, off Windows)
        f"{tmp_path.as_uri()}/docs/%2e%2e/%2e%2e/elsewhere.html#a": outside,
        # (decoded once: a folder named %2e%2e, which is not there)
        f"{tmp_path.as_uri()}/docs/%252e%252e/docs/index.html#a": "is not a file of the project",
    }
    for url, why in refused.items():
        with pytest.raises(browser.BrowserError, match=why):
            browser.allowed(url, ws, set())
