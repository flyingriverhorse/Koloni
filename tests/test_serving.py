"""The server stays reachable: many requests at once do not freeze it (the database's connections),
and on Windows a connection that breaks as it is accepted does not end its listening."""

import asyncio
import contextlib
import gc
import http.client
import logging
import socket
import struct
import sys
import threading
import time
from typing import Annotated

import httpx2
import pytest
import uvicorn  # noqa: F401  (before a test fakes the platform it is imported on)
from fastapi import Depends, FastAPI
from sqlalchemy import text
from sqlalchemy.orm import Session

import app.main
from app.api.deps import get_session
from app.db.session import make_engine, make_session_factory
from app.main import serve as real_serve  # (before `no_real_server` replaces it)
from tests.conftest import scaled

windows_only = pytest.mark.skipif(
    sys.platform != "win32", reason="only Windows' loop closes a listening socket on an accept"
)


def test_many_requests_at_once_each_get_a_connection_and_none_freezes_the_loop(tmp_path):
    """18 requests of an `async def` route, each holding its session's connection until all have
    one: the 16th waited for one ON the event loop, which alone could give one back."""
    many, api, said, all_hold = 18, FastAPI(), [], None
    engine = make_engine(tmp_path / "x.db")
    api.state.session_factory = make_session_factory(engine)

    @api.get("/")
    async def reads(session: Annotated[Session, Depends(get_session)]):
        session.execute(text("select 1"))
        await all_hold.wait()
        return "ok"

    async def ask():
        nonlocal all_hold
        all_hold = asyncio.Barrier(many)
        transport = httpx2.ASGITransport(app=api)
        async with httpx2.AsyncClient(transport=transport, base_url="http://t") as client:
            said.extend(await asyncio.gather(*(client.get("/") for _ in range(many))))

    # (A thread: a frozen loop cannot end its own waiting.)
    asking = threading.Thread(target=lambda: asyncio.run(ask()), daemon=True)
    asking.start()
    asking.join(scaled(10))
    assert not asking.is_alive(), "the event loop is frozen"
    assert [one.status_code for one in said] == [200] * many
    engine.dispose()


class Served:
    """A small app served by `app.main.serve` in a thread, on a free port of 127.0.0.1."""

    def __init__(self, monkeypatch):
        self.shut_down, self.exit = False, None
        made = app.main.closing_server

        def kept(config):
            self.server = made(config)
            return self.server

        monkeypatch.setattr(app.main, "closing_server", kept)

        @contextlib.asynccontextmanager
        async def lifespan(_api):
            yield
            self.shut_down = True

        api = FastAPI(lifespan=lifespan)

        @api.get("/")
        async def here():
            return "ok"

        @api.get("/fail")
        async def fails():
            async def wrong():
                raise OSError("a task's own")

            asyncio.create_task(wrong())  # noqa: RUF006  (nobody asks for its outcome)

        @api.get("/break")
        async def breaks():
            # On the loop: each is there, and reset, before the loop looks at its accept.
            for _ in range(20):
                client = socket.create_connection(("127.0.0.1", self.port), scaled(5))
                client.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("hh", 1, 0))
                client.close()

        def run():
            try:
                real_serve(api, host="127.0.0.1", port=0, log_config=None)
            except SystemExit as ended:
                self.exit = ended.code

        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()
        deadline = time.monotonic() + scaled(20)
        while not (hasattr(self, "server") and self.server.started):
            assert self.thread.is_alive() and time.monotonic() < deadline, "it never started"
            time.sleep(0.02)
        self.port = self.server.servers[0].sockets[0].getsockname()[1]

    def get(self, path: str) -> int:
        client = http.client.HTTPConnection("127.0.0.1", self.port, timeout=scaled(5))
        try:
            client.request("GET", path)
            return client.getresponse().status
        finally:
            client.close()

    def end(self):
        self.server.should_exit = True
        self.thread.join(scaled(20))
        assert not self.thread.is_alive()


@pytest.fixture
def served(monkeypatch):
    one = Served(monkeypatch)
    yield one
    one.end()


@windows_only
def test_a_connection_that_breaks_as_it_is_accepted_does_not_end_the_listening(served):
    for _ in range(3):
        assert served.get("/break") == 200
        assert served.get("/") == 200
    served.end()
    assert served.shut_down and served.exit is None


@windows_only
def test_a_connection_passed_over_is_no_error_in_the_log_and_a_tasks_own_error_is(served, caplog):
    def errors():
        gc.collect()  # (asyncio says it as the task is let go of)
        return [one.exc_info[1] for one in caplog.records if one.exc_info]

    with caplog.at_level(logging.DEBUG, logger="app.listening"):
        assert served.get("/break") == 200
        assert served.get("/") == 200  # (every broken one before it is passed over)
        passed = [one for one in caplog.records if one.name == "app.listening"]
        assert passed and errors() == [], caplog.text
        assert served.get("/fail") == 200
        deadline = time.monotonic() + scaled(10)
        while not errors() and time.monotonic() < deadline:
            time.sleep(0.02)
    assert [str(one) for one in errors()] == ["a task's own"], caplog.text


@windows_only
def test_a_listening_socket_that_is_broken_is_said_and_ends_the_server(served, monkeypatch, caplog):
    def refused(*_args):
        raise OSError(22, "Invalid argument", None, 10022)

    monkeypatch.setattr(asyncio.IocpProactor, "accept", refused)
    with caplog.at_level(logging.ERROR):
        # The accept that waited already is this one's; the next is refused. (Its answer is not
        # looked at: the server may close first.)
        with contextlib.suppress(OSError, http.client.HTTPException):
            served.get("/")
        served.thread.join(scaled(20))
    assert not served.thread.is_alive(), caplog.text
    assert served.shut_down and served.exit == 1
    assert "can take no more connections" in caplog.text


@pytest.mark.parametrize(
    ("platform", "loop"), [("win32", "app.listening:serving_loop"), ("linux", "auto")]
)
def test_only_windows_gets_a_loop_of_kolonis(platform, loop, monkeypatch):
    asked = []

    class Ended:
        deaf = False

        def __init__(self, config):
            asked.append(config.loop)

        def run(self):
            pass

    monkeypatch.setattr(app.main, "closing_server", Ended)
    monkeypatch.setattr(sys, "platform", platform)
    real_serve(FastAPI(), log_config=None)
    assert asked == [loop]
