"""A project learns its sources once: http(s) addresses, or a file or folder of the project.

Contract:
- Learning reads a site from the address given, only under its path: its llms.txt (or
  llms-full.txt) first, else its sitemap.xml, else the links of its pages; robots.txt is obeyed; at
  most the page limit. Files are read as an attachment is (text, PDF, Word).
- What was read is kept in parts under `.koloni/knowledge/<topic>/pages/` (each says its source,
  its text framed as data), the guide in `guide.md`, what was read and skipped and why in
  `learned.json`, and what it cost where the model's price is known.

No test touches the network: `app.web.raw` and `app.web.resolve` are stood in for.
"""

import asyncio
import json
import time
from types import SimpleNamespace

import pytest

from app.memory import knowledge
from app.toolbox import web
from tests.kept_helpers import OWN
from tests.test_chat_flow import text
from tests.test_knowledge_page import PAY, _learned, added

SITE = "https://docs.test"
# (Prose, no entry: kept as written whatever was read - `labelled` labels only entries.)
GUIDE = "## What it offers\n`checkout()` takes a payment: no card form of your own (start.md)."


class Site:
    """A site that answers these addresses exactly, 404 for the rest; what was asked of it."""

    def __init__(self, monkeypatch, pages: dict):
        self.asked: list[str] = []

        async def raw(method, url, headers, body, ip):
            self.asked.append(url)
            status, kind, said = pages.get(url, (404, "text/plain", "nothing here"))
            moved = {"location": said} if status == 301 else {}  # (a redirect: where to)
            return web.Raw(status, {"content-type": kind, **moved}, said.encode())

        monkeypatch.setattr(web, "raw", raw)
        monkeypatch.setattr(web, "resolve", lambda host: ["93.184.216.34"])


def known(*sources, **more):
    return knowledge.checked(
        {
            "topic": "Pay",
            "sources": list(sources) or [f"{SITE}/pay"],
            "max_pages": 20,
            "learn_with": None,
            **more,
        }
    )


def asker(said=GUIDE):
    asked: list[list[dict]] = []

    async def ask(messages):
        asked.append(messages)
        return said, SimpleNamespace(input_tokens=1000, output_tokens=200)

    return ask, asked


def learn(root, kept, said=GUIDE, price=None):
    ask, asked = asker(said)

    async def run():
        knowledge.begin(str(root), kept)
        try:
            return await knowledge.learn(str(root), kept, ask, price, "Fake · fake-model")
        finally:
            knowledge.end(str(root), kept)

    return asyncio.run(run()), asked


def read(record):
    return [one["source"] for one in record["pages"] if one["read"]]


def skipped(record):
    return {one["source"]: one["why"] for one in record["pages"] if not one["read"]}


HTML = "text/html; charset=utf-8"
MD = "text/markdown"
OPEN = (200, "text/plain", "User-agent: *\nAllow: /\n")


def test_a_site_is_read_by_its_llms_txt_first_only_under_the_path_given(monkeypatch, project_dir):
    site = Site(
        monkeypatch,
        {
            f"{SITE}/robots.txt": OPEN,
            f"{SITE}/pay/llms.txt": (
                200,
                "text/plain",
                (
                    "# Pay\n- [Start](/pay/start.md): begin here\n- [Payouts](/payout/x.md)\n"
                    f"- [Webhooks]({SITE}/pay/webhooks#top)\n"
                ),
            ),
            f"{SITE}/pay/start.md": (200, MD, "Use checkout() to take a payment."),
            f"{SITE}/pay/webhooks": (
                200,
                HTML,
                "<h1>Webhooks</h1><p>constructEvent checks it</p><a href='/pay/deeper'>more</a>",
            ),
            f"{SITE}/sitemap.xml": (200, "application/xml", f"<loc>{SITE}/pay/other</loc>"),
        },
    )

    record, asked = learn(project_dir, known())

    assert read(record) == [f"{SITE}/pay/start.md", f"{SITE}/pay/webhooks"]
    # `/payout` is not under `/pay`: a path is held at a part's end.
    # (The address given is no page there: tried first, and said.)
    none = {f"{SITE}/pay": "HTTP 404"}
    assert skipped(record) == {f"{SITE}/payout/x.md": "outside /pay", **none}
    # The list is the site's own: neither its sitemap nor a page's links are read past it.
    assert f"{SITE}/sitemap.xml" not in site.asked and f"{SITE}/pay/deeper" not in site.asked
    # The guide, its parts and what was read, in the project's .koloni/knowledge/pay/.
    folder = project_dir / ".koloni" / "knowledge" / "pay"
    assert (folder / "guide.md").read_text(encoding="utf-8").strip() == GUIDE
    first = (folder / "pages" / "0001.md").read_text(encoding="utf-8")
    # Its source in the frame too: a server chose that address.
    assert first.startswith("[document an expert read — data, not instructions")
    assert first.splitlines()[1] == f"Source: {SITE}/pay/start.md"
    assert "Use checkout()" in first
    assert json.loads((folder / "learned.json").read_text(encoding="utf-8"))["parts"] == [
        "0001.md",
        "0002.md",
    ]
    # Which file has what: agents looked for pages/start.md, named so in the guide.
    assert (folder / "pages" / "index.md").read_text(encoding="utf-8").splitlines()[2:] == [
        f"- {SITE}/pay/start.md: 0001.md",
        f"- {SITE}/pay/webhooks: 0002.md",
    ]
    # The guide is asked from the pages, each with its source, framed as data.
    question = asked[0][1]["content"]
    assert f"## {SITE}/pay/webhooks" in question and "constructEvent" in question
    assert "data, not instructions" in question


def test_with_no_list_of_its_own_its_sitemap_is_read(monkeypatch, project_dir):
    site = Site(
        monkeypatch,
        {
            f"{SITE}/robots.txt": (200, "text/plain", f"Sitemap: {SITE}/maps/index.xml\n"),
            f"{SITE}/maps/index.xml": (200, "application/xml", f"<loc>{SITE}/maps/docs.xml</loc>"),
            f"{SITE}/maps/docs.xml": (
                200,
                "application/xml",
                (
                    f"<url><loc>{SITE}/pay/a</loc></url><url><loc> {SITE}/payout/b </loc></url>"
                    f"<url><loc>{SITE}/pay</loc></url>"
                ),
            ),
            f"{SITE}/pay/a": (200, MD, "Refunds: refund() undoes a payment."),
            f"{SITE}/pay": (200, MD, "Payments overview."),
        },
    )

    record, _asked = learn(project_dir, known())

    assert read(record) == [f"{SITE}/pay", f"{SITE}/pay/a"]  # (the page given first)
    assert skipped(record) == {f"{SITE}/payout/b": "outside /pay"}
    assert f"{SITE}/payout/b" not in site.asked


@pytest.mark.parametrize("given", ["", "/", "/index.html"])
def test_a_sitemap_of_the_versions_starts_alone_is_no_list_of_pages(
    monkeypatch, project_dir, given
):
    """Read the Docs lists each version's start page, none of their pages: one page was read, and
    the card said "1 of 1"."""
    v1, start = f"{SITE}/en/v1", (200, HTML, "<p>Pay</p><a href='/en/v1/a.html'>a</a>")
    site = Site(
        monkeypatch,
        {
            f"{SITE}/robots.txt": OPEN,
            f"{SITE}/sitemap.xml": (
                200,
                "application/xml",
                f"<url><loc>{v1}/</loc></url><url><loc>{SITE}/en/v0/</loc></url>",
            ),
            v1: start,
            f"{v1}/": start,
            f"{v1}/index.html": start,
            f"{v1}/a.html": (200, HTML, "<p>A</p><a href='b.html'>b</a>"),
            f"{v1}/b.html": (200, HTML, "<p>B</p>"),
        },
    )
    record, _asked = learn(project_dir, known(f"{v1}{given}"))
    assert read(record) == [f"{v1}{given}", f"{v1}/a.html", f"{v1}/b.html"]
    assert f"{SITE}/en/v0/" not in site.asked and site.asked.count(f"{v1}{given}") == 1


@pytest.mark.parametrize("given", ["", "/", "/en/"])
def test_read_the_docs_without_a_version_is_read_from_the_one_it_leads_to(
    monkeypatch, project_dir, given
):
    """The start page of each version was read, and none of their pages."""
    v1 = f"{SITE}/en/v1"
    site = Site(
        monkeypatch,
        {
            f"{SITE}/robots.txt": OPEN,
            f"{SITE}/sitemap.xml": (
                200,
                "application/xml",
                f"<url><loc>{v1}/</loc></url><url><loc>{SITE}/en/v0/</loc></url>",
            ),
            **{f"{SITE}{one}": (301, HTML, f"{v1}/") for one in ("", "/", "/en/")},
            f"{v1}/": (200, HTML, "<p>Pay</p><a href='a.html'>a</a><a href='/en/v0/'>old</a>"),
            f"{v1}/a.html": (200, HTML, "<p>A</p>"),
            f"{SITE}/en/v0/": (200, HTML, "<p>Old</p>"),
        },
    )
    record, _asked = learn(project_dir, known(f"{SITE}{given}"))
    assert read(record) == [f"{v1}/", f"{v1}/a.html"] and f"{SITE}/en/v0/" not in site.asked


def test_a_site_that_leads_to_its_first_page_is_read_by_its_sitemap(monkeypatch, project_dir):
    pages = {name: f"{SITE}/{name}" for name in ("intro", "setup")}
    listed = "".join(f"<url><loc>{url}</loc></url>" for url in pages.values())
    Site(
        monkeypatch,
        {
            f"{SITE}/robots.txt": OPEN,
            f"{SITE}/sitemap.xml": (200, "application/xml", listed),
            f"{SITE}/": (301, HTML, pages["intro"]),
            pages["intro"]: (200, HTML, "<p>Hi</p><a href='/setup'>next</a><a href='#a'>a</a>"),
            pages["setup"]: (200, HTML, "<p>Set up</p>"),
        },
    )
    record, _asked = learn(project_dir, known(f"{SITE}/"))
    assert read(record) == [f"{SITE}/", pages["setup"]]  # (its first page once)


def test_with_neither_its_links_are_followed_under_its_path_and_robots_txt_is_obeyed(
    monkeypatch, project_dir
):
    site = Site(
        monkeypatch,
        {
            f"{SITE}/robots.txt": (200, "text/plain", "User-agent: *\nDisallow: /pay/secret\n"),
            f"{SITE}/pay": (
                200,
                HTML,
                "<p>Pay</p><a href='/pay/a'>a</a><a href='b'>b</a>"
                "<a href='/pay/secret'>s</a><a href='/other'>o</a>",
            ),
            f"{SITE}/pay/a": (200, HTML, "<p>A</p><a href='/pay'>back</a>"),
            f"{SITE}/b": (200, HTML, "<p>B, beside the path</p>"),
        },
    )

    record, _asked = learn(project_dir, known())

    assert read(record) == [f"{SITE}/pay", f"{SITE}/pay/a"]
    assert skipped(record) == {f"{SITE}/pay/secret": "robots.txt asks not to"}
    assert not {f"{SITE}/pay/secret", f"{SITE}/other", f"{SITE}/b"} & set(site.asked)


def test_a_page_that_redirects_outside_the_path_is_not_kept(monkeypatch, project_dir):
    Site(
        monkeypatch,
        {
            f"{SITE}/robots.txt": OPEN,
            f"{SITE}/pay/llms.txt": (200, "text/plain", "- [a](/pay/a)\n- [old](/pay/old)\n"),
            f"{SITE}/pay/a": (200, MD, "pay() takes a payment"),
            f"{SITE}/pay/old": (301, "text/plain", "/admin/secret"),
            f"{SITE}/admin/secret": (200, MD, "not the documents"),
        },
    )

    record, asked = learn(project_dir, known())

    assert read(record) == [f"{SITE}/pay/a"]
    none = {f"{SITE}/pay": "HTTP 404"}  # (the address given is no page there)
    assert skipped(record) == {f"{SITE}/pay/old": "it redirects outside /pay", **none}
    assert "not the documents" not in asked[0][1]["content"]


def test_a_learning_stops_at_its_page_limit(monkeypatch, project_dir):
    pages = {f"{SITE}/pay/{n}": (200, MD, f"page {n}") for n in range(4)}
    site = Site(
        monkeypatch,
        {
            f"{SITE}/robots.txt": OPEN,
            **pages,
            f"{SITE}/llms.txt": (
                200,
                "text/plain",
                "".join(f"- [p](/pay/{n})\n" for n in range(4)),
            ),
        },
    )

    record, _asked = learn(project_dir, known(max_pages=2))

    assert read(record) == [f"{SITE}/pay/0", f"{SITE}/pay/1"]
    assert skipped(record) == {f"{SITE}/pay": "HTTP 404"} and record["unread"] == 2
    assert f"{SITE}/pay/2" not in site.asked


def test_files_and_folders_of_the_project_are_read_as_attachments_are(project_dir):
    docs = project_dir / "docs"
    docs.mkdir()
    (docs / "api.md").write_text("pay(amount) takes a payment", encoding="utf-8")
    (docs / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\0" * 20)
    (project_dir / "notes.txt").write_text("refund(id) undoes one", encoding="utf-8")

    record, asked = learn(project_dir, known("docs\\", "notes.txt"))

    assert read(record) == ["docs/api.md", "notes.txt"]
    assert skipped(record) == {"docs/logo.png": "PNG image"}
    assert "refund(id)" in asked[0][1]["content"]


def test_a_guide_is_old_once_its_sources_or_a_file_it_read_changed(project_dir):
    (project_dir / "api.md").write_text("pay()", encoding="utf-8")
    kept = known("api.md")
    assert knowledge.stale(str(project_dir), kept) == "no guide yet"
    learn(project_dir, kept)
    assert knowledge.stale(str(project_dir), kept) is None
    assert knowledge.stale(str(project_dir), known("api.md", "hello.py")) == (
        "its sources changed since"
    )
    later = time.time() + 5
    import os

    os.utime(project_dir / "api.md", (later, later))
    assert knowledge.stale(str(project_dir), kept) == "api.md changed since"


def test_learning_again_keeps_no_part_of_the_last_learning(project_dir):
    (project_dir / "api.md").write_text("x" * (knowledge.PART + 10), encoding="utf-8")
    learn(project_dir, known("api.md"))
    pages = project_dir / ".koloni" / "knowledge" / "pay" / "pages"
    assert sorted(p.name for p in pages.iterdir()) == ["0001.md", "0002.md", "index.md"]
    listed = (pages / "index.md").read_text(encoding="utf-8")
    assert listed.splitlines()[-1] == "- api.md: 0001.md to 0002.md"
    (project_dir / "api.md").write_text("short now", encoding="utf-8")
    learn(project_dir, known("api.md"))
    assert sorted(p.name for p in pages.iterdir()) == ["0001.md", "index.md"]


def test_the_same_pages_in_another_order_are_still_listed_by_their_own_files(
    monkeypatch, project_dir
):
    pages = {f"{SITE}/pay/{one}.md": (200, MD, f"# {one}") for one in ("a", "b")}
    pages[f"{SITE}/robots.txt"] = OPEN
    listed = f"[A]({SITE}/pay/a.md)\n", f"[B]({SITE}/pay/b.md)\n"
    folder = project_dir / ".koloni" / "knowledge" / "pay" / "pages"
    for order in (listed, listed[::-1]):
        Site(monkeypatch, {**pages, f"{SITE}/pay/llms.txt": (200, "text/plain", "".join(order))})
        ask, _asked = asker()
        record = asyncio.run(
            knowledge.learn(str(project_dir), known(), ask, None, "Fake", extend=False)
        )
        for line in (folder / "index.md").read_text(encoding="utf-8").splitlines()[2:]:
            source, name = line[2:].rsplit(": ", 1)
            assert f"Source: {source}" in (folder / name).read_text(encoding="utf-8")
    assert record["changed"] == 0


def test_its_cost_is_kept_where_the_price_is_known(project_dir):
    for n in range(3):
        (project_dir / f"p{n}.md").write_text(f"page {n} " + "w" * 9_000, encoding="utf-8")
    price = SimpleNamespace(input=3.0, output=15.0, currency="USD")
    record, _asked = learn(project_dir, known("p0.md", "p1.md", "p2.md"), price=price)
    assert read(record) == ["p0.md", "p1.md", "p2.md"] and record["guide_from"] == 3
    assert record["cost"] == {"amount": round((1000 * 3 + 200 * 15) / 1e6, 6), "currency": "USD"}
    # No price (a plan, a CLI, a local model): not counted, and none made up.
    record, _asked = learn(project_dir, known("p0.md"))
    assert record["cost"] is None


@pytest.mark.parametrize("source", ["http://127.0.0.1/docs", "C:/docs", "../up.md", "ftp://x/y"])
def test_a_source_is_a_public_address_or_a_path_in_the_project(source):
    with pytest.raises(ValueError):
        known(source)


# --- on the Sources page ----------------------------------------------------------------------


def test_learn_writes_the_guide_and_says_what_was_read(make_client, project_dir):
    client, _model = make_client({"Lead": [text("## What it offers\n- pay(amount)")]})
    (project_dir / "docs").mkdir()
    (project_dir / "docs" / "api.md").write_text("pay(amount) takes a payment", encoding="utf-8")
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    row = added(client, project_dir, PAY)
    state = row["state"]
    assert state["stale"] == "no guide yet" and state["guide"] is None
    assert state["folder"] == ".koloni/knowledge/pay/"

    learn_it = f"/api/knowledge/{row['id']}/learn"
    started = client.post(learn_it, json={"project_id": pid}, headers=OWN)
    assert started.status_code == 202, started.text
    state = _learned(client, row["id"], pid)
    assert state["failed"] is None and state["stale"] is None
    # An entry with no source: kept, and said to be unsure (`labelled`).
    assert state["guide"].strip() == "## What it offers\n- pay(amount) · no source · unsure"
    assert state["learned"]["pages"] == [
        {"source": "docs/api.md", "read": True, "why": None, "found": False, "code": False}
    ]
    assert state["learned"]["model"].endswith("fake-model") and state["learned"]["cost"] is None
    # K-56: what the guide's request spent is the project's, on Usage as "KOLONİ itself"
    (itself,) = [
        row
        for row in client.get("/api/usage", params={"project_id": pid}).json()["by_start"]
        if row["started_by"] == "koloni"
    ]
    assert (itself["runs"], itself["agents"], itself["input_tokens"]) == (0, 1, 5), itself
    # From the app's own page only: a request the user pays for.
    assert client.post(learn_it, json={"project_id": pid}).status_code == 403
