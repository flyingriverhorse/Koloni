"""Slice 42b beyond its acceptance set: how an address is read from a server's output, what a
command that keeps running may not do, and a real server on this machine stopped with Stop."""

import asyncio
import json
import sys
import threading
import time
import urllib.request
from types import SimpleNamespace

import httpx
import pytest

from app.config import load_settings
from app.db.models import Command
from app.executors.host import ProcessCommand
from app.llm.model_client import StepResult, ToolCallRequest
from app.main import create_app
from app.shell import command_runner
from app.shell.command_runner import CommandRunner, port_of, preview_url
from app.toolbox.tools import ToolError
from app.workspace import Workspace
from tests.conftest import scaled
from tests.fakes import Script, ScriptedExecutor, ScriptedModel
from tests.keyed import TestClient
from tests.test_chat_flow import start_in_mode, text

ORIGIN = {"Origin": "http://127.0.0.1:8790"}


def serve(command="npm run dev", id="k1"):
    args = json.dumps({"command": command, "keep_running": True})
    return StepResult("", [ToolCallRequest(id, "run_command", args)], 1, 1)


def snap(client, cid):
    return client.get(f"/api/conversations/{cid}").json()


def until(check, timeout=10.0):
    deadline = time.monotonic() + timeout
    while not (found := check()):
        assert time.monotonic() < deadline, "not in time"
        time.sleep(0.05)
    return found


def test_an_address_is_read_as_printed_colours_aside_and_never_half():
    vite = "  \x1b[32m➜\x1b[39m  Local:   \x1b[36mhttp://localhost:\x1b[1m5173\x1b[22m/\x1b[39m\n"
    assert preview_url(vite, set()) == "http://localhost:5173/"
    assert preview_url(" * Running on http://[::1]:5000\n", set()) == "http://[::1]:5000"
    assert preview_url("at http://127.0.0.1:51", set()) is None  # the rest of it may follow
    assert preview_url("http://127.0.0.1:8790/ then http://127.0.0.1:3000/\n", {8790}) == (
        "http://127.0.0.1:3000/"
    )
    assert preview_url("http://localhost.evil.com:3000/ http://10.0.0.2:3000/\n", set()) is None


def test_the_next_turn_goes_on_while_it_runs_and_putting_the_chat_away_stops_it(
    make_client, wait_run, project_dir, gate
):
    executor = ScriptedExecutor([Script(["Local: http://127.0.0.1:3000\n"], hold=gate)])
    client, _model = make_client([serve(), text("up"), text("still here")], executor=executor)
    cid, run_id = start_in_mode(client, project_dir, "full_auto")
    wait_run(client, cid, run_id)
    second = client.post(f"/api/conversations/{cid}/messages", json={"content": "and?"}).json()
    after = wait_run(client, cid, second["run"]["id"])
    assert after["commands"][0]["status"] == "running"
    assert (
        client.patch(
            f"/api/conversations/{cid}", json={"archived": True}, headers=ORIGIN
        ).status_code
        == 200
    )
    until(lambda: snap(client, cid)["commands"][0]["status"] == "killed")
    assert executor.killed == [after["commands"][0]["id"]]
    assert (
        client.post(f"/api/commands/{after['commands'][0]['id']}/stop", headers=ORIGIN).status_code
        == 409
    )


def test_one_running_when_koloni_closes_is_recorded_so(settings_env, project_dir, gate):
    executor = ScriptedExecutor([Script(["Local: http://127.0.0.1:3000\n"], hold=gate)])
    app = create_app(
        load_settings(settings_env),
        model=ScriptedModel([serve(), text("up")]),
        executors=executor.factory,
    )
    with TestClient(app, base_url="http://127.0.0.1:8790") as client:
        cid, _run_id = start_in_mode(client, project_dir, "full_auto")
        until(lambda: snap(client, cid)["runs"][0]["status"] == "completed")
    with app.state.session_factory() as session:
        (left,) = session.query(Command).all()
        assert (left.status, left.keep_running) == ("interrupted", True)
    assert executor.killed == [left.id]


SERVER = """
import http.server, socket, sys
socket.getfqdn = lambda name="": name  # (HTTPServer's reverse lookup: 35 s on a macOS runner)
class Page(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        if "deny" in sys.argv:
            self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(b"served")
    def log_message(self, *args):
        pass
server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Page)
print(f"Local: http://127.0.0.1:{server.server_address[1]}/", flush=True)
server.serve_forever()
"""


def test_a_real_server_is_shown_asked_whether_it_may_be_framed_and_stopped(
    make_client, wait_run, project_dir
):
    (project_dir / "serve.py").write_text(SERVER)
    python = f'& "{sys.executable}"' if sys.platform == "win32" else f'"{sys.executable}"'
    client, _model = make_client(
        [serve(f"{python} -u serve.py"), serve(f"{python} -u serve.py deny", "k2"), text("up")]
    )
    cid, run_id = start_in_mode(client, project_dir, "full_auto")
    served, denied = wait_run(client, cid, run_id, timeout=30)["commands"]
    try:
        assert urllib.request.urlopen(served["preview_url"], timeout=5).read() == b"served"
        frame = client.get(f"/api/commands/{served['id']}/frame").json()
        assert frame == {"frameable": True}
        assert client.get(f"/api/commands/{denied['id']}/frame").json() == {"frameable": False}
    finally:
        for command in (served, denied):
            client.post(f"/api/commands/{command['id']}/stop", headers=ORIGIN)
    until(lambda: {c["status"] for c in snap(client, cid)["commands"]} == {"killed"}, 30)

    def gone():
        try:
            urllib.request.urlopen(served["preview_url"], timeout=2)
        except OSError:
            return True
        return False

    until(gone, 10)


def test_a_server_stays_on_when_the_launcher_that_started_it_ends(
    make_client, wait_run, project_dir, monkeypatch
):
    ended, wait = threading.Event(), ProcessCommand.wait

    async def seen(self):
        code = await wait(self)
        ended.set()
        return code

    monkeypatch.setattr(ProcessCommand, "wait", seen)
    monkeypatch.setattr(command_runner, "DRAIN_GRACE_SECONDS", 0.1)
    # (it ends by itself too, were it never stopped)
    itself = "import os, threading\nthreading.Timer(60, os._exit, [0]).start()\n"
    (project_dir / "serve.py").write_text(itself + SERVER)
    if sys.platform == "win32":
        (project_dir / "up.bat").write_text(f'@start /b "" "{sys.executable}" -u serve.py\n')
        launcher = "& .\\up.bat"
    else:
        launcher = f'"{sys.executable}" -u serve.py &'
    client, _model = make_client([serve(launcher), text("up")])
    cid, run_id = start_in_mode(client, project_dir, "full_auto")
    (served,) = wait_run(client, cid, run_id, timeout=30)["commands"]
    try:
        assert ended.wait(scaled(10))
        time.sleep(1)  # (well past the grace a command that is waited for gets)
        assert snap(client, cid)["commands"][0]["status"] == "running"
        assert urllib.request.urlopen(served["preview_url"], timeout=5).read() == b"served"
    finally:
        client.post(f"/api/commands/{served['id']}/stop", headers=ORIGIN)
    until(lambda: snap(client, cid)["commands"][0]["status"] == "killed", scaled(10))
    with pytest.raises(OSError):
        urllib.request.urlopen(served["preview_url"], timeout=5)


def test_the_frame_check_follows_redirects_on_this_machine_only(
    make_client, project_dir, gate, monkeypatch
):
    """K-42b: a redirect to a page that refuses a frame is read as refused; one off this
    machine is not followed - nothing is asked of it - and is not known."""
    executor = ScriptedExecutor([Script(["Local: http://127.0.0.1:3000/\n"], hold=gate)])
    client, _model = make_client([serve(), text("up")], executor=executor)
    cid, _run_id = start_in_mode(client, project_dir, "full_auto")
    command = until(
        lambda: next((c for c in snap(client, cid)["commands"] if c["preview_url"]), None)
    )
    asked, pages = [], {}

    def answer(request):
        asked.append(str(request.url))
        status, headers = pages[request.url.path]
        return httpx.Response(status, headers=headers)

    real = httpx.AsyncClient
    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **kw: real(**kw, transport=httpx.MockTransport(answer))
    )
    frame = lambda: client.get(f"/api/commands/{command['id']}/frame").json()  # noqa: E731
    pages.update({"/": (302, {"Location": "/in"}), "/in": (200, {"X-Frame-Options": "DENY"})})
    assert frame() == {"frameable": False}
    assert asked == ["http://127.0.0.1:3000/", "http://127.0.0.1:3000/in"]
    asked.clear()
    pages["/"] = (302, {"Location": "http://example.com/in"})
    assert frame() == {"frameable": None}
    assert asked == ["http://127.0.0.1:3000/"]
    pages["/"] = (302, {"Location": "/"})  # round and round
    assert frame() == {"frameable": None}


def test_a_linked_address_and_one_printed_last_are_read_whole():
    # (OSC 8: a terminal hyperlink round the address, as newer dev servers print it)
    linked = "Local: \x1b]8;;http://localhost:5173/\x1b\\http://localhost:5173/\x1b]8;;\x1b\\\n"
    assert preview_url(linked, set()) == "http://localhost:5173/"
    assert preview_url("ready at http://127.0.0.1:4000", set()) is None  # more may follow...
    assert preview_url("ready at http://127.0.0.1:4000" + "\n", set()) == "http://127.0.0.1:4000"


def test_a_model_server_on_its_scheme_s_own_port_is_closed_too():
    assert port_of("http://127.0.0.1/v1") == 80 and port_of("https://localhost/v1") == 443
    assert port_of("http://127.0.0.1:1234/v1") == 1234 and port_of("http://[::1:x/") is None


def test_an_address_printed_last_with_nothing_after_it_is_taken_once_quiet(
    make_client, wait_run, project_dir, gate
):
    executor = ScriptedExecutor([Script(["ready at http://127.0.0.1:4000"], hold=gate)])
    client, model = make_client([serve(), text("up")], executor=executor)
    cid, run_id = start_in_mode(client, project_dir, "full_auto")
    (command,) = wait_run(client, cid, run_id)["commands"]
    assert command["preview_url"] == "http://127.0.0.1:4000"
    assert "serving http://127.0.0.1:4000" in model.calls[1][-1]["content"]


@pytest.mark.parametrize("why", ["three", "unwatched", "lead"])
def test_no_fourth_server_in_a_copy_nor_one_in_a_turn_nobody_watches(tmp_path, why):
    project = SimpleNamespace(root_path=str(tmp_path))
    (tmp_path / "copy").mkdir()
    ws = Workspace(tmp_path / "copy" if why != "unwatched" else tmp_path)
    runner = CommandRunner(None, None, None, None)
    runner.with_agent = {"1": "a", "2": "a", "3": "a", "4": "b"}
    runner._may_serve(None, "c", project, Workspace(tmp_path / "copy"), True, None, "b")

    with pytest.raises(ToolError) as refused:
        runner._may_serve(None, "c", project, ws, why != "unwatched", None, "a", lead=why == "lead")
    # (B-311 review: a recipe's Lead in its copy has nobody above it to start the server.)
    assert (
        "nobody watches"
        if why == "unwatched"
        else "the user's Put it in"
        if why == "lead"
        else "commands of yours keep running"
    ) in str(refused.value)


def test_koloni_s_port_and_every_model_server_s_are_closed(client):
    from app.db.models import Provider

    with client.app.state.session_factory() as session:
        session.add(Provider(name="lm", kind="openai_compat", base_url="http://127.0.0.1:5555/v1"))
        session.add(Provider(name="plain", kind="openai_compat", base_url="http://localhost/v1"))
        session.commit()
    closed = client.app.state.runner.commands.closed_ports()
    assert {5555, 80, 9, client.app.state.settings.port} <= closed


def test_an_api_s_port_out_there_is_not_closed(client):
    """B-361: an API's https base_url closed 443, and with it every https site to the browser."""
    from app.db.models import Provider

    with client.app.state.session_factory() as session:
        session.add(Provider(name="api", kind="anthropic", base_url="https://api.anthropic.com"))
        session.commit()
    assert 443 not in client.app.state.runner.commands.closed_ports()


def test_a_command_that_never_got_on_record_is_ended(tmp_path):
    """The review: between its start and its record nothing would ever have stopped it."""
    ended = []

    class Running:
        async def kill(self):
            ended.append("kill")

        async def close(self):
            ended.append("close")

    runner = object.__new__(CommandRunner)
    runner._ending = {}
    runner._set = lambda *_a, **_k: (_ for _ in ()).throw(OSError("the disk is full"))
    with pytest.raises(OSError):
        asyncio.run(runner._begun("c", "k", Running(), tmp_path))
    assert ended == ["kill", "close"]


def test_an_agents_servers_are_cancelled_before_anything_is_waited_for():
    """The review: a Stop while its MCP servers ended skipped them."""

    async def ends():
        runner = object.__new__(CommandRunner)
        hers, other = (asyncio.ensure_future(asyncio.sleep(60)) for _ in range(2))
        runner.with_agent = {"1": "a", "2": "b"}
        runner._serving = {"1": ("c", hers), "2": ("c", other)}
        lives = runner.end_with("a")
        assert lives == {hers} and hers.cancelling() and not other.cancelling()
        assert runner.end_with("a") == {hers} and hers.cancelling() == 1
        await runner.gone(lives)
        assert hers.cancelled()
        other.cancel()

    asyncio.run(ends())
