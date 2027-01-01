"""A CLI run as one session per agent goes on in its session from one answer of a topic to the next,
as a Native one does: sent only what is new, its CLI compacting it. (Natively: `test_claude_resume`,
`test_codex_resume`, `test_copilot_resume`; on the user's own sign-in, both ways:
`test_own_sign_in_sessions`.)"""

import asyncio
import json
import shutil
import sys
from pathlib import Path

import pytest

from app.agent.loop_mixin import STARTED_AGAIN
from app.config import load_settings
from app.db.models import Agent
from app.llm import agy_home
from app.llm.agy_session import AgySessionClient
from app.llm.kept_sessions import (
    AGY_SESSIONS,
    CLAUDE_SESSIONS,
    CODEX_COMPACTED,
    CODEX_ROLLOUTS,
    COPILOT_SESSIONS,
    forget_session,
    resumable,
    sweep_session_folders,
)
from app.llm.model_agy import AgyClient
from app.llm.model_cli import HOMES
from app.llm.model_native import (
    CALLS_OUTLIVED,
    ClaudeNativeClient,
    CodexNativeClient,
    CodexSessionClient,
    CopilotNativeClient,
)
from app.llm.model_session import ClaudeSessionClient, CopilotSessionClient
from app.llm.providers import ask_once
from app.main import create_app
from app.told.clis import RESUMED
from tests.conftest import scaled
from tests.fakes import ScriptedModel
from tests.keyed import TestClient
from tests.test_agy_agent import read_record
from tests.test_copilot_agent import PAGE, start
from tests.test_outlive_scenarios import until_true
from tests.test_send_now import now

# (a provider's id, as its sign-in folder is named: `kept_sessions.FOLDER`)
P1 = "1" * 32

HERE = Path(__file__).parent
FAKES = {
    "claude": "fake_session_cli.py",
    "codex": "fake_codex_app_server.py",
    "copilot": "fake_copilot_cli.py",
    "agy": "fake_agy_cli.py",
}
CLIENTS = {
    "claude": ClaudeSessionClient,
    "codex": CodexSessionClient,
    "copilot": CopilotSessionClient,
    "agy": AgySessionClient,
}
EVERY = pytest.mark.parametrize("kind", list(FAKES))
ID = "01a20e24-a85d-7a31-a32d-16a0e50a9fbe"
OWN = {"Origin": "http://127.0.0.1:8790"}
SYSTEM = {"role": "system", "content": "You are the Lead."}
FIRST = [SYSTEM, {"role": "user", "content": "fix the greeting"}]
SECOND = [*FIRST, {"role": "assistant", "content": "Done."}, {"role": "user", "content": "tests"}]
HELD = ("C:/work", "full_auto")  # (what a run is kept under: `run_session`'s `keep`)


def spent(premium: int) -> dict:
    """A Copilot session's total so far, as its checkpoint says it with -p (22 Dec 2026)."""
    return {"totalPremiumRequests": premium, "totalNanoAiu": premium * 1000}


class Stand:
    """One CLI's stand-in, its plan and record, and where KOLONİ keeps its sessions."""

    def __init__(self, kind: str, tmp_path: Path, homes: Path):
        self.kind, self.homes, self.home = kind, homes, homes / P1
        self._plan, self._record = tmp_path / "plan.json", tmp_path / "record.json"

    def plan(self, script=({"say": "Done."},), **more) -> None:
        named = {"thread_id": ID} if self.kind == "codex" else {"session_id": ID}
        told = {"record": str(self._record), "script": list(script), **named, **more}
        self._plan.write_text(json.dumps(told), encoding="utf-8")

    def client(self, native=False, signed_in=True, **more):
        build = CLIENTS[self.kind]
        fake = FAKES[self.kind]
        if native:
            fake = "fake_claude_native_cli.py" if self.kind == "claude" else fake
            build = {
                "claude": ClaudeNativeClient,
                "codex": CodexNativeClient,
                "copilot": CopilotNativeClient,
                "agy": AgyClient,
            }[self.kind]
            more = {"reads": False, **more} if self.kind == "agy" else more
        launcher = [sys.executable, str(HERE / fake)]
        if self.kind == "copilot":
            more = {"sessions": self.homes / COPILOT_SESSIONS, "provider": P1, **more}
        elif self.kind == "agy":
            more = {"homes": self.homes.with_name("agy-home"), **more}
            more["env"] = {"FAKE_AGY_PLAN": str(self._plan)}
        elif signed_in:
            more = {"home": self.home, **more}
        else:  # (the user's own, never the real one: a `home` of the test's)
            more = {"homes": self.homes.with_name("server-homes"), **more}
            more["env"] = {HOMES[self.kind]: str(self.home)}
        env = {"FAKE_CLI_PLAN": str(self._plan), **more.pop("env", {})}
        return build(None, "a-model", timeout=30, launcher=launcher, env=env, **more)

    def record(self) -> dict:
        seen = read_record(self._record)
        if self.kind == "agy" and seen.get("stdin"):  # (its prompt, in the line it comes in)
            seen["stdin"] = json.loads(seen["stdin"])["message"]["content"]
        return {**seen, "stdin": seen.get("stdin") or ""}

    def resumed(self) -> str | None:
        """The session its last start was asked to go on in."""
        seen = self.record()
        if self.kind == "codex":
            return seen["thread"].get("threadId")
        argv = seen["argv"]
        if self.kind == "claude":
            return argv[argv.index("--resume") + 1] if "--resume" in argv else None
        if self.kind == "agy":
            return argv[argv.index("--conversation") + 1] if "--conversation" in argv else None
        return next((a.split("=", 1)[1] for a in argv if a.startswith("--resume=")), None)

    def kept(self) -> list[Path]:
        """What is left on disk of its sessions."""
        if self.kind == "codex":
            return sorted(self.home.glob(CODEX_ROLLOUTS.format(id="*")))
        if self.kind == "copilot":
            return sorted((self.homes / COPILOT_SESSIONS).glob("*"))
        if self.kind == "agy":
            return sorted((self.homes / AGY_SESSIONS).glob("*"))
        return [
            *sorted((self.homes / CLAUDE_SESSIONS).glob("*")),
            *sorted(self.home.glob("projects/*")),
        ]

    def lose(self) -> None:
        """Its CLI has its session no more (its folder, where it has one, still there)."""
        for one in self.kept():
            if self.kind == "codex":
                one.unlink()
            elif self.kind == "copilot":
                shutil.rmtree(one / "session-state")
            elif self.kind == "agy":
                shutil.rmtree(one / ".gemini" / "antigravity-cli" / "conversations")
            elif one.parent.name == "projects":
                shutil.rmtree(one)


@pytest.fixture(autouse=True)
def patient(monkeypatch):
    """agy's stand-in has time to leave by itself on a slow machine."""
    monkeypatch.setattr(agy_home, "LEAVES_SECONDS", scaled(5))


@pytest.fixture
def stand(kind, tmp_path):
    made = Stand(kind, tmp_path, tmp_path / "runtime" / "cli-homes")
    made.plan()
    return made


def run(cli, messages, call=None, tools=(), heard=None, **more):
    """One run of it as a session; what it left, and what it put on record."""
    lines: list[str] = []

    async def call_tool(name, arguments):
        return await call() if call else (True, "{}")

    async def on_text(text):
        if heard:
            heard(text)

    async def on_line(_phase, item):
        lines.append(item["result"]["content"][0]["text"])

    result = asyncio.run(
        cli.run_session(
            "a-model", messages, list(tools), call_tool, on_text, on_line=on_line, **more
        )
    )
    return result, lines


@EVERY
def test_no_session_run_natively_is_gone_on_in_as_one_nor_the_other_way(stand):
    native, cli = stand.client(native=True), stand.client()
    kept = run(cli, FIRST, keep=HELD)[0].session
    under = native._under("a-model", HELD[0], (), (), (), HELD[1])
    assert resumable(kept, kept["under"]) == ID and resumable(kept, under) is None
    again = run(cli, SECOND, session={**kept, "under": under}, keep=HELD)[0].session
    assert stand.resumed() is None and "fix the greeting" in stand.record()["stdin"]
    # The same, asked as it was started, goes on - in another folder, model or level it does not.
    for other in ({"keep": ("C:/other", HELD[1])}, {"keep": (HELD[0], "full_access")}):
        run(cli, SECOND, session=again, **other)
        assert stand.resumed() is None
    run(cli, SECOND, session=again, keep=HELD)
    assert stand.resumed() == ID


@EVERY
def test_a_run_not_kept_leaves_nothing_and_goes_on_in_none(stand):
    # (A discussion's, a question asked once: `ask_once`.)
    cli = stand.client()
    kept = run(cli, FIRST, keep=HELD)[0].session
    before = stand.kept()
    result, _ = run(cli, SECOND, session=kept)
    assert result.session is None and stand.resumed() is None and stand.kept() == before
    said, _ = asyncio.run(ask_once(cli, "a-model", SECOND))
    assert said == "Done." and stand.resumed() is None and stand.kept() == before


@EVERY
def test_a_run_that_outran_kolonis_call_keeps_no_session(stand, tmp_path):
    at_work = tmp_path / "at-work"

    over = asyncio.Event()  # (Codex's turn waits for the call and says so; the others' cut it)

    async def call():
        at_work.write_text("", encoding="utf-8")
        await over.wait()
        return True, "exit code 0"

    def heard(text):
        if CALLS_OUTLIVED.format(label="Codex") in text:
            over.set()

    tool = {"name": "run_command", "description": "Run.", "parameters": {}}
    asks = {
        "claude": [{"send": "run_command"}, {"wait_for": str(at_work)}],
        "codex": [{"koloni": "run_command", "pending": True, "after": str(at_work)}],
        "copilot": [{"call": "run_command", "pending": True, "after": str(at_work)}],
        "agy": [{"koloni": "run_command", "wrapped": True, "after": str(at_work)}],
    }
    stand.plan([*asks[stand.kind], {"say": "It is still running."}])
    offered = [{"type": "function", "function": tool}]
    result, _ = run(stand.client(), FIRST, call, offered, heard, keep=HELD)
    assert result.session is None and stand.kept() == []


@pytest.mark.parametrize("kind", ["claude"])
def test_claude_codes_folder_is_gone_with_its_session_and_a_closed_turns_is_swept(stand):
    runtime = stand.homes.parent
    kept = run(stand.client(), FIRST, keep=HELD)[0].session
    left = run(stand.client(), FIRST, keep=HELD)[0].session  # (its turn never went on record)
    assert len(stand.kept()) == 4  # (each its folder, and what was filed under it)
    sweep_session_folders(runtime, [kept])
    assert not Path(left["folder"]).exists() and len(stand.kept()) == 2
    # Never a folder that is not one KOLONİ made for a session.
    stray = stand.homes / CLAUDE_SESSIONS / "not-ours"
    stray.mkdir()
    forget_session({**kept, "id": "x", "folder": str(stray)}, runtime)
    forget_session({**kept, "id": "x", "folder": str(stand.homes)}, runtime)
    assert stray.is_dir() and Path(kept["folder"]).is_dir()
    stray.rmdir()
    forget_session(kept, runtime)  # (what was filed under it too)
    assert stand.kept() == [] and stand.home.is_dir()


# --- in the app: the topic's later turns -----------------------------------------------------


@pytest.fixture
def native() -> bool:
    return False


@pytest.fixture
def users_home() -> str | None:
    """The CLI on the user's own sign-in: that folder, in the test's own."""
    return None


@pytest.fixture
def chat(kind, native, users_home, settings_env, tmp_path, project_dir, wait_run):
    """An app whose provider runs `kind` as a session (`native`: with its own tools): chat(words)
    sends the next message."""
    settings = load_settings(settings_env)
    stand = Stand(kind, tmp_path, settings.runtime_root / "cli-homes")
    stand.plan(usage=[spent(1)]) if kind == "copilot" else stand.plan()
    if users_home:
        stand.home = tmp_path / users_home
    clients = {"Cli": stand.client(native=native, signed_in=not users_home)}
    app = create_app(settings, model=ScriptedModel([]), clients=clients)
    with TestClient(app, base_url="http://127.0.0.1:8790", headers=PAGE) as client:
        provider = client.post(
            "/api/providers",
            json={"name": "Cli", "kind": f"{kind}_cli", "mode": "native" if native else "session"},
        ).json()
        cid, run_id = start(client, project_dir, provider)
        first = wait_run(client, cid, run_id, 30.0)
        assert first["runs"][-1]["status"] == "completed", first["runs"][-1]["error"]

        def turn(words, status="completed", new_topic=False):
            told = {"content": words, **({"new_topic": True} if new_topic else {})}
            answered = client.post(f"/api/conversations/{cid}/messages", json=told).json()
            snap = wait_run(client, cid, answered["run"]["id"], 30.0)
            assert snap["runs"][-1]["status"] == status, snap["runs"][-1]["error"]
            return snap

        turn.client, turn.cid, turn.db = client, cid, app.state.session_factory
        turn.stand, turn.cli, turn.provider = stand, clients["Cli"], provider["id"]
        yield turn


def leads(chat) -> list[Agent]:
    with chat.db() as session:
        query = session.query(Agent).filter(Agent.parent_agent_id.is_(None))
        return query.order_by(Agent.created_at).all()


def lines(snap, tool="session") -> list[str]:
    """What the record says of its CLI's session (`session_line`)."""
    return [one["result"] for one in snap["tool_calls"] if one["name"].endswith(f"__{tool}")]


@EVERY
def test_it_goes_on_within_its_topic_sent_only_what_is_new(chat):
    stand = chat.stand
    kept, before = stand.kept(), stand.record()
    assert stand.resumed() is None and kept
    snap = chat("now the tests")
    seen = stand.record()
    assert stand.resumed() == ID and RESUMED in seen["stdin"]
    assert "now the tests" in seen["stdin"] and "what does it print?" not in seen["stdin"]
    assert not lines(snap) and stand.kept() == kept
    # Claude Code finds a session only from the folder it was started in; agy is started in the
    # same one too, the others need none.
    assert (seen["cwd"] == before["cwd"]) is (stand.kind in ("claude", "agy"))
    # Nothing of a run's is left with its session: its config, its bridge's port and key.
    left = [p for one in kept for p in ([one] if one.is_file() else one.rglob("*"))]
    assert not [p for p in left if p.name in ("mcp.json", "bridge.json")]
    if stand.kind == "claude":  # (its tools off as ever, its session's folder empty)
        assert "--no-session-persistence" not in seen["argv"] and seen["files"] == []
        assert seen["argv"][seen["argv"].index("--tools") + 1] == ""
    # Taken over by each later lead, which compacts it itself: KOLONİ does not.
    assert [one.cli_session is not None for one in leads(chat)] == [False, True]
    (_, lead) = snap["agents"]
    assert lead["compacts_itself"] is True
    refused = chat.client.post(f"/api/agents/{lead['id']}/compact", headers=OWN)
    assert refused.status_code == 409 and "its CLI keeps what it is sent" in refused.text
    chat("and the docs")
    assert stand.resumed() == ID and "now the tests" not in stand.record()["stdin"]


@pytest.mark.parametrize("kind", ["codex"])
def test_codex_whose_sandbox_is_not_set_up_runs_goes_on_and_writes_with_kolonis_tools(
    chat, project_dir
):
    write = {"koloni": "write_file", "args": {"path": "new.py", "content": "x = 1\n"}}
    chat.stand.plan([write, {"say": "Written."}], handshake="read-only")
    assert not lines(chat("write it"))
    assert chat.stand.resumed() == ID
    assert (project_dir / "new.py").read_text(encoding="utf-8") == "x = 1\n"
    chat("something else", new_topic=True)  # (a new thread of its too)
    assert chat.stand.resumed() is None


@EVERY
def test_new_topic_starts_anew_and_what_was_kept_goes_with_it_and_with_the_chat(chat):
    stand, before = chat.stand, chat.stand.kept()
    if stand.kind == "codex":  # (its threads are told apart by their ids alone)
        stand.plan(thread_id=ID[:-1] + "0")
    chat("something else", new_topic=True)
    assert stand.resumed() is None
    assert not set(before) & set(stand.kept()) and stand.kept()
    assert [one.cli_session is not None for one in leads(chat)] == [False, True]
    done = {"json": {"archived": True}, "headers": OWN}
    assert chat.client.patch(f"/api/conversations/{chat.cid}", **done).status_code == 200
    deleted = chat.client.post("/api/conversations/delete", json={"ids": [chat.cid]}, headers=OWN)
    assert deleted.json()["deleted"] == [chat.cid] and stand.kept() == []


@EVERY
def test_a_session_that_is_gone_starts_anew_sent_everything_said_once(chat):
    chat.stand.lose()
    anew = ID[:-1] + "0"
    chat.stand.plan(**{"thread_id" if chat.stand.kind == "codex" else "session_id": anew})
    snap = chat("now the tests")
    told = chat.stand.record()["stdin"]
    assert chat.stand.resumed() is None and RESUMED not in told
    assert "what does it print?" in told and "now the tests" in told
    (line,) = lines(snap)
    assert "could not go on in its session of earlier answers" in line
    why = {"claude": "No conversation found", "codex": "no rollout found", "copilot": "No session"}
    why["agy"] = "not found"
    assert why[chat.stand.kind] in line
    assert lines(chat("and the docs")) == [line] and chat.stand.resumed() == anew


@pytest.mark.parametrize("kind", ["copilot"])
def test_copilots_later_answer_counts_only_its_own_credits(chat):
    chat.stand.plan(usage=[spent(2), spent(3)])  # (its session's total so far: 1 was the first's)
    chat("now the tests")
    assert [(one.premium_requests, one.nano_aiu) for one in leads(chat)] == [(1, 1000), (2, 2000)]
    chat.stand.lose()
    chat.stand.plan(usage=[spent(1)])  # (a new session's: all of it its own)
    chat("and the docs")
    assert leads(chat)[-1].premium_requests == 1


CLAUDE_BOTH_WAYS = pytest.mark.parametrize(
    ("kind", "native"), [("claude", True), ("claude", False)]
)


def worth(chat, total: float, made: int, own: int = 4, **more) -> float | None:
    """One more answer of Claude Code's that writes `own` tokens, whose result says `total`, and
    `made` for its session; what its Orchestrator is on record to have cost."""
    models = {"claude-haiku-5-5": {"outputTokens": made, "costBasis": "list"}}
    said = {"usage": {"input_tokens": 10, "output_tokens": own}, "modelUsage": models}
    chat.stand.plan(more_result={**said, "total_cost_usd": total})
    chat("go on", **more)
    return leads(chat)[-1].list_cost


@CLAUDE_BOTH_WAYS
def test_claude_codes_later_answer_costs_only_its_own_part_of_its_sessions_total(chat):
    # (The first answer's kept session has no total: as one kept before KOLONİ kept it. What its
    # answers before cost is in this one, unknown how much.)
    assert worth(chat, 0.36, 8) is None and chat.stand.resumed() == ID
    # Measured 31 Dec 2026, over three processes of one session: each carries all before it.
    told = [(0.3806, 12), (0.40037, 16), (0.41949, 20), (0.43861, 24), (0.45772, 28)]
    cost = [worth(chat, *one) for one in told]
    assert cost == pytest.approx([0.0206, 0.01977, 0.01912, 0.01912, 0.01911])
    # Its total started again (most live ones): all of it is this answer's.
    assert worth(chat, 0.149, 4) == pytest.approx(0.149) and chat.stand.resumed() == ID


@CLAUDE_BOTH_WAYS
def test_claude_codes_later_answer_may_carry_an_earlier_one_but_the_last(chat):
    # Live (Opus, Session; the tokens are made up): the third carries the first alone.
    assert worth(chat, 0.1652, 50, 50, new_topic=True) == pytest.approx(0.1652)
    assert worth(chat, 0.3003, 90, 40) == pytest.approx(0.1351)
    assert worth(chat, 0.2460, 80, 30) == pytest.approx(0.0808) and chat.stand.resumed() == ID
    # Compacted in the turn: more tokens than its own and none's before. As it is, never too low.
    assert worth(chat, 0.4785, 940, 40) == pytest.approx(0.4785)
    # A new session knows none of them: all of it is its own.
    assert worth(chat, 0.2, 54, 4, new_topic=True) == pytest.approx(0.2)
    assert chat.stand.resumed() is None


@EVERY
def test_a_session_whose_turn_failed_is_not_gone_on_in(chat):
    ends = {"error": "boom"} if chat.stand.kind == "codex" else {"exit": 3, "stderr": "boom"}
    chat.stand.plan([{"say": "Let me look."}, ends])
    chat("now the tests", status="failed")
    # It had said something: never run twice for that, and nothing of it is left.
    assert chat.stand.resumed() == ID and chat.stand.kept() == []
    chat.stand.plan()
    assert not lines(chat("and the docs"))
    assert chat.stand.resumed() is None
    assert "what does it print?" in chat.stand.record()["stdin"]


def went_on(chat) -> str:
    """What it was sent, going on in its session, after "conversation" (the rules name it too)."""
    assert chat.stand.resumed() == ID
    return chat.stand.record()["stdin"].rpartition('"conversation": ')[2]


def begun(chat, words, tmp_path, *after, first=()):
    """A turn of `words` at work, its CLI held (once it did `first`) till `go` is there, then doing
    `after`: (its id, `go`)."""
    go = tmp_path / "go"
    chat.stand.plan([*first, {"wait_for": str(go)}, *after])
    run = chat.client.post(f"/api/conversations/{chat.cid}/messages", json={"content": words})
    until_true(lambda: words in chat.stand.record().get("stdin", ""), 20)
    return run.json()["run"]["id"], go


@EVERY
def test_a_word_sent_now_it_did_not_read_is_what_it_goes_on_with_in_its_session(
    chat, tmp_path, wait_run
):
    run_id, go = begun(chat, "now the tests", tmp_path, {"say": "Done with it."})
    assert now(chat.client, chat.cid, "also the zebra").json()["run"]["id"] == run_id
    go.write_text("", encoding="utf-8")
    snap = wait_run(chat.client, chat.cid, run_id, 30.0)
    assert snap["runs"][-1]["status"] == "completed", snap["runs"][-1]["error"]
    sent = went_on(chat)
    assert sent.count("also the zebra") == 1 and "now the tests" not in sent
    assert "unread" not in sent and not lines(snap)
    chat.stand.plan()
    chat("and the docs")  # (heard: not once more)
    assert "zebra" not in went_on(chat)


@pytest.mark.parametrize("kind", ["claude"])
def test_a_message_in_the_words_of_one_sent_now_before_is_sent(chat, tmp_path, wait_run):
    run_id, go = begun(
        chat, "now the tests", tmp_path, {"call": "list_dir", "args": {"path": "."}}, {"say": "."}
    )
    assert now(chat.client, chat.cid, "go on please").json()["run"]["id"] == run_id
    go.write_text("", encoding="utf-8")
    wait_run(chat.client, chat.cid, run_id, 30.0)
    assert "go on please" in json.dumps(chat.stand.record()["results"])  # (read as it worked)
    chat.stand.plan()
    chat("other work", new_topic=True)
    chat("go on please")
    assert '"content": "go on please"' in went_on(chat)


@pytest.mark.parametrize("kind", ["claude"])
def test_kolonis_word_it_did_not_read_is_sent_as_it_goes_on(chat, tmp_path, wait_run):
    first = [{"call": "list_dir", "args": {"path": "."}}]
    run_id, go = begun(chat, "now the tests", tmp_path, {"say": "Done with it."}, first=first)
    runner = chat.client.app.state.runner
    lead = runner._lead_of(run_id)
    until_true(lambda: chat.stand.record()["results"], 20)
    chat.client.portal.call(runner._word_to, lead, "KOLONİ: you are going round.")
    now(chat.client, chat.cid, "also the zebra")  # (what starts it once more)
    go.write_text("", encoding="utf-8")
    wait_run(chat.client, chat.cid, run_id, 30.0)
    assert went_on(chat).count("KOLONİ: you are going round.") == 1
    assert not runner._heard_later.get(lead.agent_id)


@pytest.mark.parametrize("kind", ["claude"])
def test_a_resumed_session_that_says_another_id_keeps_its_folder(chat):
    chat.stand.plan(resumed_id="01a20e24-0000-7000-8000-000000000002")
    chat("now the tests")
    (folder, _) = chat.stand.kept()
    lead = leads(chat)[-1]
    assert Path(lead.cli_session["folder"]).samefile(folder)
    assert not lines(chat("and the docs"))
    assert chat.stand.resumed() == lead.cli_session["id"] != ID


@pytest.mark.parametrize("kind", ["codex", "copilot"])
def test_a_compaction_of_its_own_is_on_the_record_and_ends_nothing(chat):
    if chat.stand.kind == "codex":
        chat.stand.plan([{"compaction": True}, {"say": "Done."}])
        said = CODEX_COMPACTED
    else:
        chat.stand.plan(compaction={"preCompactionTokens": 900, "postCompactionTokens": 90})
        said = "900 -> 90 tokens"
    (line,) = lines(chat("now the tests"), "compaction")
    assert said in line
    chat.stand.plan()
    chat("and the docs")
    assert chat.stand.resumed() == ID


@pytest.mark.parametrize("kind", ["copilot"])
def test_refused_for_its_size_it_is_summarised_and_started_anew(chat):
    chat("now the tests")
    full = {"error": "The context window is full", "error_type": "context_limit"}
    scripts = {"1": [full], "2": [{"say": "SUMMARY: it prints hi"}]}
    chat.stand.plan(at_start=scripts)
    snap = chat("and the docs")
    assert [m["content"] for m in snap["messages"] if m["role"] == "koloni"] == [STARTED_AGAIN]
    told = chat.stand.record()["stdin"]
    assert chat.stand.resumed() is None and "SUMMARY: it prints hi" in told
    assert "and the docs" in told
    chat.stand.plan()
    chat("and the rest")
    assert chat.stand.resumed() == ID
