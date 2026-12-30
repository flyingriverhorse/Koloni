"""What a key pressed on a site's page reaches (`browser._what_js` with `press`), read by the page
script itself in jsdom (frontend's own copy): a field's form is read by its submit control, never
by what was typed; a button-like input pressed is read by its own words, as a click (the review of
0.2.1's k-ag-kartsiz). Skipped where node or the frontend's jsdom is not installed."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from app.config import REPO_ROOT
from app.toolbox import browser

JSDOM = REPO_ROOT / "frontend" / "node_modules" / "jsdom"
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(
    NODE is None or not JSDOM.is_dir(), reason="node and the frontend's jsdom are needed"
)

RUN = """
const fs = require('fs');
const { JSDOM } = require(process.argv[2]);
const [script, cases] = [fs.readFileSync(process.argv[3], 'utf8'), JSON.parse(fs.readFileSync(process.argv[4], 'utf8'))];
const out = {};
for (const [name, html] of Object.entries(cases)) {
  const dom = new JSDOM('<!doctype html><body>' + html + '</body>', { runScripts: 'outside-only', url: 'https://shop.test/' });
  Object.defineProperty(dom.window.HTMLElement.prototype, 'innerText', { get() { return this.textContent; } });
  dom.window.document.getElementById('t').focus();
  out[name] = JSON.parse(dom.window.eval(script));
}
console.log(JSON.stringify(out));
"""

CASES = {
    "button input, no form": '<input id=t type=button value="Pay now">',
    "button input beside a Search submit": (
        '<form><input name=q><input id=t type=button value="Buy now">'
        "<button type=submit>Search</button></form>"
    ),
    "submit input, no form": '<input id=t type=submit value="Sign in">',
    "image input, no form": '<input id=t type=image alt="Pay">',
    "a typed field in a POST form": (
        '<form method=post><input id=t name=q value="buy milk"><button>Add</button></form>'
    ),
    "a typed field, its submit tied from outside": (
        '<form id=f method=post><input id=t name=q value="x"></form><button form=f>Pay now</button>'
    ),
}


def test_a_pressed_key_reads_a_buttons_own_words_and_a_fields_forms_submit(tmp_path):
    script, cases, runner = tmp_path / "what.js", tmp_path / "cases.json", tmp_path / "run.cjs"
    script.write_text(browser._what_js({"selector": None, "press": True}), encoding="utf-8")
    cases.write_text(json.dumps(CASES), encoding="utf-8")
    runner.write_text(RUN, encoding="utf-8")
    done = subprocess.run(
        [str(NODE), str(runner), str(JSDOM), str(script), str(cases)],
        capture_output=True,
        text=True,
        timeout=60,
        cwd=Path(tmp_path),
    )
    assert done.returncode == 0, done.stderr
    got = {name: one["words"] for name, one in json.loads(done.stdout).items()}
    assert got == {
        "button input, no form": "Pay now",
        "button input beside a Search submit": "Buy now",
        "submit input, no form": "Sign in",
        "image input, no form": "Pay",
        "a typed field in a POST form": "Add",
        "a typed field, its submit tied from outside": "Pay now",
    }, got
    # (each button-like one is a stop: judged, Pay ones told so)
    for name in ("button input, no form", "submit input, no form", "image input, no form"):
        assert browser.stop({"host": "shop.test", "words": got[name]}, "press") is not None, name


FIND = """
const fs = require('fs');
const { JSDOM } = require(process.argv[2]);
const [script, cases] = [fs.readFileSync(process.argv[3], 'utf8'), JSON.parse(fs.readFileSync(process.argv[4], 'utf8'))];
const out = {};
for (const [name, html] of Object.entries(cases)) {
  const { window } = new JSDOM('<!doctype html><body>' + html + '</body>', { runScripts: 'outside-only' });
  const page = window.HTMLElement.prototype;
  Object.defineProperty(page, 'innerText', { get() {
    return [...this.childNodes].map(n => n.nodeType === 3 ? n.data : n.hidden ? '' : n.innerText).join('');
  } });
  page.scrollIntoView = () => {};
  // (jsdom lays nothing out: a box is as wide as the element's place among all, a hidden one has none)
  page.getClientRects = function () { return this.hidden ? [] : [1]; };
  const all = [...window.document.querySelectorAll('*')];
  page.getBoundingClientRect = function () { return { x: 0, y: 0, width: all.indexOf(this), height: 1 }; };
  const box = JSON.parse(window.eval(script));
  out[name] = box && (all[box.width].id || all[box.width].localName);
}
console.log(JSON.stringify(out));
"""


def test_a_press_by_words_goes_to_the_button_not_to_the_paragraph_around_it(tmp_path):
    cases = {
        "a button in a paragraph": "<p><button id=t>Send</button></p>",
        "a plain element that listens": "<div><div><span id=t>Send</span></div></div>",
        "a hidden twin": "<p id=t>Send<span hidden>Send</span></p>",
        "a paragraph of its own": "<p id=t>Send</p>",
        "a button with a mark in it": "<p>x</p><button id=t><b>Send</b></button>",
        "nothing": "<p>Other</p>",
    }
    script, given, runner = tmp_path / "find.js", tmp_path / "cases.json", tmp_path / "run.cjs"
    script.write_text(browser._find_js("Send"), encoding="utf-8")
    given.write_text(json.dumps(cases), encoding="utf-8")
    runner.write_text(FIND, encoding="utf-8")
    done = subprocess.run(
        [str(NODE), str(runner), str(JSDOM), str(script), str(given)],
        capture_output=True,
        text=True,
        timeout=60,
        cwd=Path(tmp_path),
    )
    assert done.returncode == 0, done.stderr
    got = json.loads(done.stdout)
    assert got == {name: None if name == "nothing" else "t" for name in got}, got
