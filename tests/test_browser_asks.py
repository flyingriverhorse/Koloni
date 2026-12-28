"""What an agent answers a page's question (confirm, prompt, "leave the page?") in its own browser:
Cancel, and OK where the call that brings it up says so (`ok`) - on the real Chrome or Edge of this
machine; on a site, Full auto's judge looks at that OK first (the stand-in browser)."""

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
        ("browser_key", {"key": "Enter", "ok": "yes"}),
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
        with one.saying("yes"):  # (an alert asks nothing, and its OK is not kept for later)
            await one.click_at(*await one.point("#told", None, None, None))
        assert one.refused() == "\nthe page showed a dialog: Saved; it was dismissed"
        # A timer's, once the call is over.
        later = "new Promise(done => setTimeout(() => done(confirm('Later?')), 50))"
        assert await one._eval(later, wait=True) is False
        assert one.refused() == f"\nthe page asked 'Later?'{HOW}"
        monkeypatch.setattr(browser, "ASK_WAIT", 0.1)
        with one.saying("yes"):
            await one.click_at(*await one.point("#none", None, None, None))
        assert one.refused() == "\nthe page asked nothing: OK was not pressed"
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
        call("browser_key", {"key": "Delete", "ok": "yes"}, "b5"),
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
        assert "and press OK on the question the page then asks" in shown and '"ok": "yes"' in shown
    assert "'Start'" in click and "'Start'" not in key
