"""The speech models' files (`app.voice.models`): downloaded from a stand-in for GitHub on this
machine, checked, and moved into place whole or not at all."""

import asyncio
import bz2
import hashlib
import http.server
import io
import tarfile
import threading

import pytest

from app.voice import models
from app.voice.models import Download, File, Models, Part
from tests.conftest import scaled

DETECTOR, ENCODER, WORDS = b"detector" * 20, b"encoder" * 300, b"words"


def file(name: str, data: bytes) -> File:
    return File(name, len(data), hashlib.sha256(data).hexdigest())


def packed(members: list[tuple[str, bytes | None]]) -> bytes:
    """An archive of these files; None: a link to a place outside."""
    made = io.BytesIO()
    with tarfile.open(fileobj=made, mode="w:bz2") as tar:
        for name, data in members:
            one = tarfile.TarInfo(name)
            if data is None:
                one.type, one.linkname = tarfile.SYMTYPE, "../../outside"
                tar.addfile(one)
            else:
                one.size = len(data)
                tar.addfile(one, io.BytesIO(data))
    return made.getvalue()


GOOD = packed(
    [
        ("pack/README.md", b"read me"),
        ("../outside", b"not here"),
        ("pack/encoder.onnx", ENCODER),
        ("pack/words.txt", WORDS),
    ]
)


class GitHub:
    """Answers `files` by their address, by way of another one as GitHub does; `held`: only half
    of a file comes till it is let go."""

    def __init__(self) -> None:
        self.files = {"/detector.onnx": DETECTOR, "/pack.tar.bz2": GOOD}
        self.asked: list[str] = []
        self.cut = False  # half of a file, and the connection ends
        self.held = threading.Event()
        self.held.set()
        github = self

        class Answer(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                github.asked.append(self.path)
                if not self.path.startswith("/there"):
                    self.send_response(302)
                    self.send_header("Location", "/there" + self.path)
                    self.end_headers()
                    return
                data = github.files.get(self.path.removeprefix("/there"))
                self.send_response(200 if data else 404)
                self.send_header("Content-Length", str(len(data or b"")))
                self.end_headers()
                if data:
                    self.wfile.write(data[: len(data) // 2])
                    self.wfile.flush()
                    github.held.wait(60)
                    if not github.cut:
                        self.wfile.write(data[len(data) // 2 :])

            def log_message(self, *said) -> None:
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Answer)
        self.server.daemon_threads = True
        self.address = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture
def github(monkeypatch):
    here = GitHub()
    monkeypatch.setattr(models, "FROM", here.address)
    pack = Part(
        (
            Download(
                "detector.onnx",
                len(DETECTOR),
                hashlib.sha256(DETECTOR).hexdigest(),
                file("detector.onnx", DETECTOR),
            ),
            Download("pack.tar.bz2", len(GOOD), hashlib.sha256(GOOD).hexdigest()),
        ),
        "pack",
        (file("encoder.onnx", ENCODER), file("words.txt", WORDS)),
    )
    monkeypatch.setattr(models, "PARTS", {"listening": pack})
    yield here
    here.held.set()
    here.server.shutdown()
    here.server.server_close()


async def ended(made: Models) -> dict:
    """The part's status once its download is over."""
    async with asyncio.timeout(scaled(20)):
        while made._tasks:
            await asyncio.sleep(0.02)
    return made.status()[0]


def bring(folder) -> tuple[Models, dict]:
    async def run():
        made = Models(folder)
        made.download("listening")
        made.download("listening")  # (pressed twice: one download)
        return made, await ended(made)

    return asyncio.run(run())


def test_a_part_is_downloaded_checked_and_moved_into_place(github, tmp_path):
    folder = tmp_path / "voice"
    made, said = bring(folder)
    assert (said["state"], said["error"]) == ("here", None)
    assert sorted(at.name for at in (folder / "listening").iterdir()) == [
        "detector.onnx",
        "encoder.onnx",
        "words.txt",
    ]
    assert [at.name for at in folder.iterdir()] == ["listening"]  # (nothing of the download)
    assert not (tmp_path / "outside").exists()
    assert len(github.asked) == 4

    asyncio.run(made.remove("listening"))
    assert made.status()[0]["state"] == "none" and list(folder.iterdir()) == []


@pytest.mark.parametrize(
    ("archive", "said"),
    [
        (packed([("pack/encoder.onnx", ENCODER[:-1] + b"X"), ("pack/words.txt", WORDS)]), "enc"),
        (packed([("pack/encoder.onnx", ENCODER[:-1]), ("pack/words.txt", WORDS)]), "encoder"),
        (packed([("pack/encoder.onnx", None), ("pack/words.txt", WORDS)]), "encoder.onnx"),
        (packed([("pack/encoder.onnx", ENCODER)]), "has no words.txt"),
        (packed([("pack/../encoder.onnx", ENCODER)]), "has no encoder.onnx"),
        (GOOD[: len(GOOD) // 2], "cannot be read"),
        (b"<html>not an archive</html>", "cannot be read"),
        (bz2.compress(b"\0" * 9000 + b"rubbish" * 100), ""),
    ],
)
def test_an_archive_that_is_not_what_it_should_be_is_not_kept(
    github, tmp_path, monkeypatch, archive, said
):
    github.files["/pack.tar.bz2"] = archive
    part = models.PARTS["listening"]
    known = Download("pack.tar.bz2", len(archive), hashlib.sha256(archive).hexdigest())
    other = Part((part.downloads[0], known), part.folder, part.files)
    monkeypatch.setitem(models.PARTS, "listening", other)
    folder = tmp_path / "voice"
    _, status = bring(folder)
    assert status["state"] == "failed" and said in status["error"], status
    assert list(folder.iterdir()) == []


def test_an_archive_that_unpacks_to_far_more_is_stopped(github, tmp_path, monkeypatch):
    # (Small on both sides: what counts is that it is not read to its end.)
    monkeypatch.setattr(models, "CHUNK", 1000)
    archive = tmp_path / "big.tar.bz2"
    archive.write_bytes(packed([("pack/zeros", b"\0" * 16_000), ("pack/words.txt", WORDS)]))
    with pytest.raises(models.Bad, match="more than it should"):
        models.unpack(archive, models.PARTS["listening"], tmp_path, lambda: False)


def test_a_download_that_is_cut_wrong_or_not_there_fails_and_can_be_tried_again(github, tmp_path):
    folder = tmp_path / "voice"
    github.files["/detector.onnx"] = DETECTOR[:-1] + b"X"
    assert "not the file it should be" in bring(folder)[1]["error"]
    github.files["/detector.onnx"] = DETECTOR * 2
    assert "not the file it should be" in bring(folder)[1]["error"]
    del github.files["/detector.onnx"]
    assert "404" in bring(folder)[1]["error"]
    github.files["/detector.onnx"] = DETECTOR
    github.cut = True
    assert bring(folder)[1]["state"] == "failed"
    assert list(folder.iterdir()) == []
    github.cut = False
    assert bring(folder)[1]["state"] == "here"


def test_a_download_with_no_memory_left_fails_and_says_so(github, tmp_path, monkeypatch):
    def full(*_said):
        raise MemoryError

    monkeypatch.setattr(models, "unpack", full)
    status = bring(tmp_path / "voice")[1]
    assert (status["state"], "memory" in status["error"]) == ("failed", True)
    assert list((tmp_path / "voice").iterdir()) == []


def test_a_download_is_stopped_and_leaves_nothing(github, tmp_path):
    folder = tmp_path / "voice"
    github.held.clear()

    async def run() -> dict:
        made = Models(folder)
        made.download("listening")
        async with asyncio.timeout(scaled(20)):
            while not made.status()[0]["got"]:
                await asyncio.sleep(0.02)
        assert made.status()[0]["state"] == "downloading"
        await made.stop("listening")
        return made.status()[0]

    assert asyncio.run(run())["state"] == "none"
    assert list(folder.iterdir()) == []


def test_what_a_crash_left_is_taken_away_at_the_start(github, tmp_path):
    (tmp_path / ".abc" / "made").mkdir(parents=True)
    (tmp_path / "listening").mkdir()
    (tmp_path / "listening" / "words.txt").write_bytes(WORDS)
    made = Models(tmp_path)
    assert [at.name for at in tmp_path.iterdir()] == ["listening"]
    assert not made.here("listening")  # (two of its files are not there)


def test_a_part_of_single_files_from_whole_addresses(github, tmp_path, monkeypatch):
    one = file("detector.onnx", DETECTOR)
    there = Download(f"{github.address}/detector.onnx", one.size, one.sha256, one)
    monkeypatch.setitem(models.PARTS, "listening", Part((there,), "", ()))
    monkeypatch.setattr(models, "FROM", "http://127.0.0.1:1/not-this-one")
    made, said = bring(tmp_path / "voice")
    assert (said["state"], said["error"]) == ("here", None)
    assert (made.folder / "listening" / one.name).read_bytes() == DETECTOR


def test_the_real_parts_say_what_is_downloaded():
    for part in models.PARTS.values():
        for one in (*part.all_files, *part.downloads):
            assert len(one.sha256) == 64 and one.size
    assert round(models.PARTS["reading"].size / 1e6) == 129
    assert round(models.PARTS["listening"].size / 1e6) == 564
