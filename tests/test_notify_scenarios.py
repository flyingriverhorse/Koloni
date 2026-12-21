"""Slice 20a's acceptance set: a desktop notification (0.1.10: the only place a notification
goes), a host allowed by hand, and secrets written in an address or a body. Written before the
code.

No test touches the real network or the real desktop: `app.web.raw`, `app.web.resolve` and
`app.web.desktop` (the one place a desktop notification is shown from) are stood in for.
"""

import json

import app.toolbox.web
from tests.test_chat_flow import text
from tests.test_spawn import call, step
from tests.test_web_tool_scenarios import Net, get, go, results, setup

SAYS = call("notify", {"message": 'the tests <pass> & "done"'}, "n")


def desk(monkeypatch):
    shown = []
    monkeypatch.setattr(app.toolbox.web, "has_desktop", lambda: True)
    monkeypatch.setattr(app.toolbox.web, "desktop", lambda title, said: shown.append((title, said)))
    return shown


def sent(monkeypatch):
    """Stand in for the network, keeping what was sent: (url, headers, body)."""
    Net(monkeypatch)
    out = []

    async def raw(method, url, headers, body, ip):
        out.append((url, {name.lower(): value for name, value in headers.items()}, body))
        return app.toolbox.web.Raw(200, {"content-type": "text/plain"}, b"ok")

    monkeypatch.setattr(app.toolbox.web, "raw", raw)
    return out


def test_a_desktop_notification_needs_no_address(make_client, wait_run, project_dir, monkeypatch):
    shown, out = desk(monkeypatch), sent(monkeypatch)
    client, model, pid, cid = setup(
        make_client, project_dir, [step(SAYS), text("done")], project={"notify_desktop": True}
    )
    snap = wait_run(client, cid, go(client, cid)["id"])
    ((status, said),) = results(snap, "notify")
    assert status == "succeeded" and "desktop" in said
    ((title, message),) = shown
    assert message == 'the tests <pass> & "done"' and "KOLON" in title  # as said, whole
    assert out == []
    assert client.get("/api/settings").json()["notify_desktop"] is True


def test_a_desktop_that_cannot_show_it_is_said_and_nothing_is_made_up(
    make_client, wait_run, project_dir, monkeypatch
):
    def desktop(title, said):
        raise app.toolbox.web.WebError("a desktop notification is not available on this system")

    monkeypatch.setattr(app.toolbox.web, "has_desktop", lambda: True)
    monkeypatch.setattr(app.toolbox.web, "desktop", desktop)
    sent(monkeypatch)
    client, model, pid, cid = setup(
        make_client, project_dir, [step(SAYS), text("done")], project={"notify_desktop": True}
    )
    snap = wait_run(client, cid, go(client, cid)["id"])
    ((status, said),) = results(snap, "notify")
    assert status == "failed" and "not available" in said


def test_a_host_is_no_rule_any_more_and_only_the_apps_own_page_is_told_so(
    make_client, wait_run, project_dir, monkeypatch
):
    # (0.2.1's k-ag-kartsiz: a bare GET goes unasked and anything that sends is judged - a host
    # to GET from is no rule: 410, from the user's own page only)
    net = Net(monkeypatch, {"example.com": (200, "text/plain", "ok")})
    client, model, pid, cid = setup(
        make_client, project_dir, [step(get("https://example.com/a", "a")), text("done")]
    )
    rules = f"/api/conversations/{cid}/allowed-web"
    assert client.post(rules, json={"host": "example.com"}).status_code == 410
    assert (
        client.post(rules, json={"host": "example.com"}, headers={"Origin": ""}).status_code == 403
    )  # the user's own page only
    snap = wait_run(client, cid, go(client, cid)["id"])
    assert snap["allowed_web"] == []
    assert ("GET", "https://example.com/a") in [(m, u) for m, u, _ip in net.asked]


def test_a_secret_written_in_the_address_or_the_body_is_not_kept(
    make_client, wait_run, project_dir, monkeypatch
):
    out = sent(monkeypatch)
    asked = call(
        "http_request",
        {
            "method": "POST",
            "url": "https://example.com/hook?api_key=K-11-SECRET&q=tea",
            "body": json.dumps(
                {
                    "password": "hunter2",
                    "note": "two cups",
                    "nested": {"Access_Token": "T-22-SECRET"},
                }
            ),
            "headers": {"Content-Type": "application/json"},
        },
        "p",
    )
    client, model, pid, cid = setup(
        make_client, project_dir, [step(asked), text("done")], permission_mode="full_auto"
    )
    # (0.2.1's k-ag-kartsiz: no card - Full auto's judge; none here, so it runs and says so)
    snap = wait_run(client, cid, go(client, cid)["id"])
    assert results(snap, "http_request")[0][0] == "succeeded"
    ((url, _headers, went),) = out  # what went is what was written
    assert "api_key=K-11-SECRET" in url and json.loads(went)["password"] == "hunter2"
    kept = json.dumps(snap)
    for secret in ("K-11-SECRET", "hunter2", "T-22-SECRET"):
        assert secret not in kept, secret
    assert "q=tea" in kept and "two cups" in kept  # the rest is as it was written
