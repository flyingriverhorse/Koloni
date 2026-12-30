"""What many tests share: a project and a chat made through the API, a turn's tool calls, a
wait for another thread, the app's event loop, a clock the test holds, and an app whose provider
is a stand-in CLI."""

import asyncio
import io
import json
import re
import struct
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from app.agent.limits_mixin import WATCHED_SLOW_MINUTES
from app.agent.words import HEARD_IN_RESULT
from app.config import load_settings
from app.llm import codex_own
from app.llm.model_agy import AgyClient
from app.llm.model_cli import ClaudeCliClient, CodexCliClient
from app.llm.model_native import CodexNativeClient, CopilotNativeClient
from app.llm.model_session import ClaudeSessionClient
from app.main import create_app
from app.shell import own_data
from tests.fakes import ScriptedModel
from tests.keyed import TestClient

ORIGIN = "http://127.0.0.1:8790"
NOBODY = "nobody is here to ask"
T0 = datetime(2026, 10, 8, 9, 0, tzinfo=UTC)
HERE = Path(__file__).parent


def setup(make_client, project_dir, scripts, executor=None, **conversation):
    client, model = make_client(scripts, executor=executor)
    client.headers["Origin"] = ORIGIN
    pid, cid = place(client, project_dir, **conversation)
    return client, model, pid, cid


def place(client, project_dir, **conversation):
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    if conversation:
        patched = client.patch(f"/api/conversations/{cid}", json=conversation)
        assert patched.status_code == 200, patched.text
    return pid, cid


def finished(client, wait_run, cid, run_id, timeout=10.0):
    return wait_run(client, cid, run_id, timeout=timeout)


def run_of(snap, run_id):
    return next(r for r in snap["runs"] if r["id"] == run_id)


def results(snap, run_id):
    return [
        (t["name"], t["status"], t["result"] or "")
        for t in snap["tool_calls"]
        if t["run_id"] == run_id
    ]


def until(check, what, seconds=10.0):
    """Look again and again until `check()` is true: for what another thread is doing."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        found = check()
        if found:
            return found
        time.sleep(0.02)
    raise AssertionError(f"never happened: {what}")


def on_loop(client, work):
    """Do something on the app's event loop, from the test's thread."""
    return client.portal.call(work)


def everything_kept(client) -> bytes:
    """The database as it is on disk, with what has not been folded into it yet."""
    database = client.app.state.settings.db_path
    return b"".join(
        path.read_bytes() for path in (database, Path(f"{database}-wal")) if path.exists()
    )


def zone_with_summer_time() -> ZoneInfo:
    """Central European time as zoneinfo reads it from a file: no table of past changes,
    only the rule (last Sunday of March 02:00 -> 03:00, last Sunday of October 03:00 ->
    02:00). Built here because this machine has no zone files and none may be installed."""

    def block() -> bytes:
        header = b"TZif2" + bytes(15) + struct.pack(">6l", 0, 0, 0, 0, 1, 4)
        return header + struct.pack(">lBB", 3600, 0, 0) + b"CET\0"

    data = block() + block() + b"\nCET-1CEST,M3.5.0,M10.5.0/3\n"
    return ZoneInfo.from_file(io.BytesIO(data), key="Test/Central_Europe")


class HeldClock:
    """Stands where the event loop's `call_later` is: what was set is kept, and happens
    when the test says so - no minute is ever waited for. `but`: clocks the test is not about
    (K-yavas: a watched Orchestrator's, `NOT_SLOW`), left to the event loop - and so is each
    sub-agent's own clock (0.1.11, `_agent_due`), unless `agents`: its 10 minutes are the very
    delay other clocks here are found by."""

    def __init__(self, but: tuple[float, ...] = (), agents: bool = False):
        self.set: list[SimpleNamespace] = []
        self.but, self.agents = but, agents

    def __call__(self, delay, callback, *args):
        if delay in self.but or (
            not self.agents and getattr(callback, "__name__", "") == "_agent_due"
        ):
            return asyncio.get_running_loop().call_later(delay, callback, *args)
        timer = SimpleNamespace(delay=delay, cancelled=False)
        timer.fire = lambda: callback(*args)
        timer.cancel = lambda: setattr(timer, "cancelled", True)
        self.set.append(timer)
        return timer


NOT_SLOW = (WATCHED_SLOW_MINUTES * 60.0,)  # (`HeldClock`'s `but`)


def held(client):
    """The client's runner on a `HeldClock`: its timers kept, fired by the test (`fire`)."""
    clock = client.app.state.runner.call_later = HeldClock()
    return clock


def lead_timers(clock, delay):
    """The timers of `clock` set for `delay` seconds and not cancelled."""
    return [t for t in clock.set if t.delay == delay and not t.cancelled]


def fire(client, timer):
    """A held timer goes off, in the app's own loop."""
    client.portal.call(timer.fire)


FAKES = {
    "session": HERE / "fake_session_cli.py",
    "step": HERE / "fake_cli.py",
    "native": HERE / "fake_codex_app_server.py",
    "copilot": HERE / "fake_copilot_cli.py",
    "agy": HERE / "fake_agy_cli.py",
}


def _fake(name):
    return [sys.executable, str(FAKES[name])]


# name -> (the provider as the user makes it, how its stand-in is built around a plan)
CLIS = {
    "claude session": (
        {"kind": "claude_cli", "mode": "session"},
        lambda plan: ClaudeSessionClient(
            launcher=_fake("session"), timeout=30, env={"FAKE_CLI_PLAN": plan}
        ),
    ),
    "claude step": (
        {"kind": "claude_cli", "mode": "step"},
        lambda plan: ClaudeCliClient(
            model=None, timeout=20, launcher=_fake("step"), env={"FAKE_CLI_PLAN": plan}
        ),
    ),
    "codex step": (
        {"kind": "codex_cli", "mode": "step"},
        lambda plan: CodexCliClient(
            model=None, timeout=20, launcher=_fake("step"), env={"FAKE_CLI_PLAN": plan}
        ),
    ),
    "codex native": (
        {"kind": "codex_cli", "mode": "native"},
        lambda plan: CodexNativeClient(
            launcher=_fake("native"), timeout=30, env={"FAKE_CLI_PLAN": plan}
        ),
    ),
    "copilot native": (
        {
            "kind": "copilot_cli",
            "mode": "native",
            "base_url": "http://127.0.0.1:9/v1",
            "api_key": "sk-secret-123",
            "default_model": "qwen-local",
        },
        lambda plan: CopilotNativeClient(
            None,
            "qwen-local",
            timeout=30,
            launcher=_fake("copilot"),
            env={"FAKE_CLI_PLAN": plan},
            base_url="http://127.0.0.1:9/v1",
            api_key="sk-secret-123",
            options={},
        ),
    ),
    "agy native": (
        {"kind": "agy_cli", "mode": "native"},
        lambda plan: AgyClient(
            None, None, timeout=30, reads=False, launcher=_fake("agy"), env={"FAKE_AGY_PLAN": plan}
        ),
    ),
    "agy reads": (
        {"kind": "agy_cli", "mode": "reads"},
        lambda plan: AgyClient(
            None, None, timeout=30, reads=True, launcher=_fake("agy"), env={"FAKE_AGY_PLAN": plan}
        ),
    ),
}


@pytest.fixture
def cli_app(settings_env, tmp_path):
    """An app with one provider, "Cli", that is a stand-in CLI following a plan; every
    other provider is a scripted model."""
    opened = []
    record, plan = tmp_path / "record.json", tmp_path / "plan.json"

    def make(which, default_steps=(), executor=None, provider=None, **plan_fields):
        told, build = CLIS[which]
        plan.write_text(json.dumps({"record": str(record), **plan_fields}), encoding="utf-8")
        default = ScriptedModel(
            default_steps if isinstance(default_steps, dict) else list(default_steps)
        )
        app = create_app(
            load_settings(settings_env),
            model=default,
            clients={"Cli": build(str(plan))},
            executors=executor.factory if executor else None,
        )
        client = TestClient(app, base_url=ORIGIN)
        client.__enter__()
        opened.append(client)
        client.headers["Origin"] = ORIGIN
        made = client.post("/api/providers", json={"name": "Cli", **told, **(provider or {})})
        assert made.status_code == 201, made.text
        return client, made.json(), default

    make.ran = record.exists
    from tests.test_agy_agent import read_record  # (it imports this file)

    make.record = lambda: read_record(record)
    yield make
    for client in opened:
        client.__exit__(None, None, None)


@pytest.fixture
def started(settings_env):
    """The app, started again and again on the same data, one at a time."""
    opened = []

    def stop():
        for client in opened:
            client.__exit__(None, None, None)
        opened.clear()

    def start(steps):
        stop()
        model = ScriptedModel(steps)
        client = TestClient(create_app(load_settings(settings_env), model=model), base_url=ORIGIN)
        client.__enter__()
        client.headers["Origin"] = ORIGIN
        opened.append(client)
        return client

    start.stop = stop
    yield start
    stop()


class Asked(list):
    """The lines a stand-in judge was asked of, as they came - and, by line, the facts it was told
    (`line_facts` of the line in its folder, then the caller's own), and its folder."""

    def __init__(self):
        super().__init__()
        self.facts: dict[str, list[tuple[str, str]]] = {}
        self.cwd: dict[str, str | None] = {}

    def kinds(self, line: str) -> list[str]:
        return [kind for kind, _sentence in self.facts.get(line, [])]


def judge_says(monkeypatch, verdict="refuse", why="It is risky.", only=None):
    """Full auto's judge MODEL stood in (0.2.1: no command card): one judge, "Fast · quick", whose
    every request (`_judge_once`) is answered - "refuse": `{"verdict": "risky"}` (refused, its
    agent told `risk_judge.REFUSED`, the user can ask for it again), "fine", or "unasked"
    (its request fails: it could not look, the command runs). `only`: the lines it says so of; of
    any other it is asked of it says "fine". All else is KOLONİ's own: which lines reach the judge,
    the code limits before it, the facts, the turn's cache, the record. The lines it was asked of,
    as they came, with the facts and folder its prompt told it (`Asked`)."""
    from dataclasses import replace

    from app.agent.risk_judge_mixin import FAILED, RiskJudgeMixin
    from app.judge import risk_judge

    asked = Asked()
    lines: dict[str, str] = {}  # (a prompt sent -> the line it asks of)
    prompt = risk_judge.prompt

    def told(said, command, *rest, **more):
        text = prompt(said, command, *rest, **more)
        line = command["command"]
        facts = [(kind, sentence) for kind, sentence in command.get("facts") or ()]
        assert all(sentence in text for _kind, sentence in facts), text  # (in its block)
        asked.append(line)
        asked.facts[line] = facts
        asked.cwd[line] = None if command["where"] == "not known" else command["where"]
        lines[text] = line
        return text

    real_judges = RiskJudgeMixin._judges_now

    def judges(self, session, ctx, conversation):
        # (only the command's judge: the read-outside judge's is as the test's app has it)
        if sys._getframe(1).f_code.co_name != "_risk_asked":
            return real_judges(self, session, ctx, conversation)
        return [(replace(ctx, provider="Fast", model_name="quick"), None, "stand-in")], ""

    real_once = RiskJudgeMixin._judge_once

    async def answers(self, ctx, asking, mode, text, room=None):
        if text not in lines:  # (no command's prompt - the read-outside judge's: the app's own)
            return await real_once(self, ctx, asking, mode, text, room)
        says = verdict if only is None or lines[text] in only else "fine"
        if says == "unasked":
            return None, FAILED
        word = "risky" if says == "refuse" else says
        return json.dumps({"verdict": word, "why": why}), ""

    # (the real gate, where conftest stood it aside: `judge_only_where_marked`)
    real = getattr(RiskJudgeMixin, "real_risk_judged", RiskJudgeMixin._risk_judged)
    monkeypatch.setattr(RiskJudgeMixin, "_risk_judged", real)
    monkeypatch.setattr(risk_judge, "prompt", told)
    monkeypatch.setattr(RiskJudgeMixin, "_judges_now", judges)
    monkeypatch.setattr(RiskJudgeMixin, "_judge_once", answers)
    return asked


def without_limits(client, sent: str) -> str:
    """What a CLI was sent, without KOLONİ's limits, which hold this test's own folder (a native
    Codex), or what it is told of the user's words, whose mark is each run's own (a session)."""
    heard = json.dumps(f"\n\n{HEARD_IN_RESULT}", ensure_ascii=False)[1:-1]
    sent = re.sub(re.escape(heard).replace(re.escape("{mark}"), r"\w+"), "", sent)
    settings = client.app.state.settings
    limits = codex_own.limits(settings.runtime_root, settings.port, False)
    return sent.replace(json.dumps(f"\n\n{limits}", ensure_ascii=False)[1:-1], "")


def cage_of(thread: dict) -> str:
    """The sandbox a Codex's thread was asked for with. One that may write in its temp folder alone
    is given a profile in place of it; so is, on Windows, one that writes."""
    if "config" not in thread:
        return thread["sandbox"]
    (rights,) = thread["config"]["permissions"].values()
    return {":read-only": "read-only in", ":workspace": "workspace-write"}[rights["extends"]]


def written_too(seen: dict) -> list[str]:
    """The folders outside its project a Codex that writes was given to write in (its record): by
    its turn's sandbox, or by its profile where it has one (on Windows)."""
    if "config" not in seen["thread"]:
        return seen["turn"].get("sandboxPolicy", {}).get("writableRoots", [])
    assert "sandbox" not in seen["thread"] and "sandboxPolicy" not in seen["turn"], seen["turn"]
    (rights,) = seen["thread"]["config"]["permissions"].values()
    assert rights["extends"] == ":workspace", rights
    return [folder for folder, how in rights["filesystem"].items() if how == "write"]


def only_temp(seen: dict) -> Path:
    """The one folder a read-only Codex was given to write in (`fake_codex_app_server.py`'s
    record): its commands' temp folder, and nothing else asked for beside it but, where its line
    turns its network proxy on, this computer's own addresses with KOLONİ's own data shut."""
    thread = seen["thread"]
    assert "sandbox" not in thread, thread  # (Codex would pass the profile over)
    config = thread["config"]
    name, (folder,) = config["default_permissions"], set(seen["temp"])
    rights: dict = {"extends": ":read-only", "filesystem": {folder: "write"}}
    if "features.network_proxy=true" in seen["argv"]:
        opened = {"localhost": "allow", "127.0.0.1": "allow"}
        rights["network"] = {"enabled": True, "allow_local_binding": True, "domains": opened}
        shut = [*set(config["permissions"][name]["filesystem"]) - {folder}]
        assert "page" in {Path(one).name for one in shut}, shut
        assert all(own_data.held(one, Path(one).parent) for one in shut), shut
        rights["filesystem"] = {folder: "write", **dict.fromkeys(shut, "deny")}
    assert config == {"default_permissions": name, "permissions": {name: rights}}, config
    return Path(folder)
