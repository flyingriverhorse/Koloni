"""A PDF in the agents' own browser, on the real Chrome or Edge of this machine."""

import asyncio
import base64
from types import SimpleNamespace

import pytest

from app.toolbox import browser
from tests.conftest import scaled
from tests.test_attachments import pdf
from tests.test_browser import REAL, _real, chrome_waits  # noqa: F401


async def _differs(one: browser.Browser, *pictures: bytes) -> float:
    """The share of the points of two pictures that are not alike, by the browser itself."""
    a, b = (base64.b64encode(picture).decode() for picture in pictures)
    return await one._eval(
        "(async () => { const [a, b] = await Promise.all(["
        f"'{a}', '{b}'"
        "].map(async one => { const i = new Image(); i.src = 'data:image/png;base64,' + one; "
        "await i.decode(); const c = new OffscreenCanvas(i.width, i.height).getContext('2d'); "
        "c.drawImage(i, 0, 0); return c.getImageData(0, 0, i.width, i.height).data })); "
        "let n = 0; for (let k = 0; k < a.length; k += 4) "
        "n += Math.abs(a[k] - b[k]) + Math.abs(a[k + 1] - b[k + 1]) > 24; "
        "return n * 4 / a.length })()",
        wait=True,
    )


@pytest.mark.anyio
async def test_a_slow_viewers_bar_is_not_taken_for_the_drawn_page(monkeypatch):
    # (a Mac of GitHub's, 28 Dec 2026: the first picture was not yet the drawn page)
    monkeypatch.setattr(browser, "PDF_PAUSE", 0)
    looks = [b"empty", b"empty", b"empty", b"bar", b"bar", b"bar", b"page"]

    async def screenshot():
        return (looks.pop(0) if len(looks) > 1 else looks[0]), ""

    await browser.Browser._pdf_drawn(SimpleNamespace(screenshot=screenshot))
    assert looks == [b"page"]


@REAL
@pytest.mark.anyio
async def test_the_real_chrome_shows_a_pdf_and_no_page_reads_the_files_its_viewer_is_made_of(
    tmp_path,
):
    # (they were refused: a PDF an agent had made stood empty, 28 Dec 2026)
    project = tmp_path / "proj"
    project.mkdir()
    (project / "list.pdf").write_bytes(pdf("Shopping list"))
    (project / "page.html").write_text(
        "<p>m</p><script src='chrome://resources/js/cr.js'></script>"
    )
    one = await _real(tmp_path)
    try:
        await one.open((project / "list.pdf").resolve().as_uri())
        first, _ = await one.screenshot()  # (at once, as an agent takes it: the page is drawn)
        await asyncio.sleep(scaled(1.0))
        later, _ = await one.screenshot()
        assert one.refused() == ""
        await one.open((project / "page.html").resolve().as_uri())
        # (Not byte for byte: a Mac's scroll bar fades. A page not drawn yet is half the picture.)
        assert await _differs(one, first, later) < 0.02
        reads = "fetch('chrome://resources/js/load_time_data.js').then(r => r.text(), () => 'no')"
        assert await one._eval(reads, wait=True) == "no"
    finally:
        await one.close()
