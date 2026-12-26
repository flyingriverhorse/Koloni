"""A CLI agent run as one session whose only tools are KOLONİ's.
The CLI keeps its own loop for the length of an agent's work, but its own tools are
switched off and the one MCP server it is given is KOLONİ's. Every tool call comes
back here, is recorded and run the usual way (approvals, commands, sub-agents,
questions) and its result is returned to the CLI.
"""

import asyncio
import contextlib
import hashlib
import json
import logging
import os
import re
import secrets
import shutil
import sys
import tempfile
import time
from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from dataclasses import dataclass, replace
from functools import reduce
from pathlib import Path
from typing import Any

from app.llm import mcp_bridge
from app.llm.context_fill import list_cost
from app.llm.kept_sessions import (
    CLAUDE_SESSIONS,
    RESUMED,
    SESSION_ANEW,
    SESSION_ID,
    Acted,
    NotResumed,
    copilot_compacted,
    drop_folder,
    new_folder,
    resumable,
    session_folder,
    session_line,
)
from app.llm.load_first import marked, uncut
from app.llm.model_cli import (
    RESULT_TEXT,
    CliStepClient,
    Exited,
    _brief,
    _cache_tokens,
    _dict,
    _events,
    _input_tokens,
    _reason,
    classed,
    complaints,
    conversation,
    error_words,
    level_in_name,
    levels_of,
    own_error,
    since_its_last_word,
)
from app.llm.model_client import ModelUnavailable, OwnStop, count_of
from app.llm.raw import feed

log = logging.getLogger(__name__)

SERVER = "koloni"
PREFIX = f"mcp__{SERVER}__"
PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")  # what this server speaks
LINE_LIMIT = 2**24  # one line can hold a whole file being written
KEY_WAIT_SECONDS = 10.0
# Why a session ends when a second program presents its tool server's key.
SECOND_BRIDGE = (
    "a second connection with this run's key was turned away (another program "
    "had it, or the CLI started KOLONİ's bridge again), so the run is stopped"
)
INIT_WAIT_SECONDS = 10.0
# MCP's two listings of resources, each answered empty: KOLONİ gives a session no MCP resources.
# Codex's own listing tools ask them (`codex_listing.LISTINGS`); the keys are those Codex
# hands its model (measured 11 Dec 2026 with a probe, since removed: `{"resources":[]}`,
# `{"resourceTemplates":[]}` - with this server refusing both, -32601). `initialize` still names
# tools alone: Codex asked without a resources capability (measured), and naming one is a change
# its model may see. With this answer the probe's 20 asks were all answered (11 Dec 2026).
LISTED_EMPTY = {"resources/list": "resources", "resources/templates/list": "resourceTemplates"}
# How long a CLI is asked to wait for one tool: an approval can take a while.
TOOL_WAIT_MS = str(24 * 60 * 60 * 1000)

SESSION_RULES = """You are an agent that another program, KOLONİ, runs. The input is a JSON
document with "instructions" (who you are and how to work) and "conversation" (everything so
far, oldest first). Carry on from the end of the conversation: do what the last user message
asks.

Your only tools are the ones of the "koloni" server; their names start with mcp__koloni__.
The conversation and the instructions name tools without that prefix: read_file there is
mcp__koloni__read_file here, and so on. You have no other way to read files, run commands
or reach the network, and that is expected. A tool result that says the user declined
something is their decision, not an error to work around.

The folder you are started in is a temporary one of KOLONİ's, not the project: the project
folder is the one the instructions name.

When the work is done, close as the instructions say."""
# (The temporary folder: a Lead once took it for the project.)

# Where ask_user is offered, for Copilot (`CopilotSessionClient.asks`). Live, 23 Dec 2026: told "ask
# me first and wait", its model said in 5 of 6 chats that it could not wait for an answer in this
# session; the same model run natively asked (3 of 3).
ASKING_WORKS = (
    "You can ask in this session, and wait: ask_user works here, and its call waits for the "
    "user's answer."
)

SYSTEM_LINE = "You are an agent run by KOLONİ. Follow the rules at the top of the input."

# Called with a tool's short name and its arguments as JSON text; returns whether it
# succeeded and the text to give back.
CallTool = Callable[[str, str], Awaitable[tuple[bool, str]]]
# A session's tool may give pictures too, MCP image blocks after its text: a CLI that
# keeps its own loop is never sent one with a next step of KOLONİ's (`_history`).
CallShowing = Callable[[str, str], Awaitable[tuple[bool, str, list[dict]]]]


class SessionStop(Exception):
    """Raised by the tool callback to end the session; the reason is passed on."""

    # As `ModelUnavailable`'s: the model it said it ran on, and why auto picked it.
    model: str | None = None
    picked_why: str | None = None
    # How the agent's job ends - "cancelled" where your Stop or its opener's ended it
    # (`_Transcript._begin`).
    ended: str = "failed"


class _UnknownMethod(Exception):
    """A request this server does not answer."""


@dataclass(frozen=True)
class SessionResult:
    """What a CLI session left: its token counts, the model it said it used, and what else it said
    of it."""

    input_tokens: int | None
    output_tokens: int | None
    # The model the CLI said it used; None when it did not say.
    model: str | None = None
    # Of `input_tokens`: what it says it read again from the cache, and wrote to it.
    cache_read: int | None = None
    cache_write: int | None = None
    # The session its run left, to be resumed ({"id", "under", "home"}: Claude Code's, `run_native`,
    # as a session with its "folder" too; Copilot's and Codex's with their "spent"); None: none.
    session: dict | None = None
    # What Copilot says it spent in its own units: AI credits in billionths (totalNanoAiu) and
    # premium requests, its older one; None where it said nothing.
    nano_aiu: int | None = None
    premium_requests: float | None = None
    # What Claude Code says its run cost, in USD at list prices (`context_fill.list_cost`).
    list_cost: float | None = None
    # Why Copilot's auto picked `model`, as it said it (`session.auto_mode_resolved`); None: no
    # pick was said.
    picked_why: str | None = None
    # The window its CLI's session says it is held to (Copilot's `session.usage_info`); None: not
    # said.
    context_window: int | None = None
    # Copilot (`copilot_own_agents`): this turn's model calls' own usage, summed by the fields
    # above, and whether a sub-agent of its own spent of it; None: no call said any. Its counts are
    # filled from it (`with_own_calls`), once its kept session's are its turn's (`copilot_since`).
    own_calls: dict | None = None
    own_spent: bool = False


# What a session's counts are, of `SessionResult` (Copilot's kept "spent": `copilot_since`).
COUNTED = (
    "input_tokens",
    "output_tokens",
    "cache_read",
    "cache_write",
    "nano_aiu",
    "premium_requests",
)


def copilot_since(result: SessionResult, spent: dict | None) -> tuple[SessionResult, dict]:
    """A Copilot turn's own counts and the session's total spent by its end: (result, total).
    The total is kept with the session for its next turn. Its checkpoint is the session's total
    (measured on 1.0.114, resumed in a new process: 1 -> 2 -> 3 premium requests), so a resumed turn
    is that less what the session had spent before it (`spent`; None: a new session, all of it this
    turn's). A count not known before, or one that went down, is not known: None, never made up. One
    this turn did not say keeps the total before it."""

    def less(now: object, then: object) -> object:
        if spent is None:
            return now
        if not isinstance(now, int | float) or not isinstance(then, int | float) or now < then:
            return None
        return now - then

    totals = {
        name: getattr(result, name)
        if getattr(result, name) is not None
        else (spent or {}).get(name)
        for name in COUNTED
    }
    return (
        replace(
            result,
            **{name: less(getattr(result, name), (spent or {}).get(name)) for name in COUNTED},  # pyrefly: ignore[bad-argument-type]  # (the counted fields)
        ),
        totals,
    )


def why_picked(told: dict, reported: str | None, why: str | None) -> str | None:
    """Why Copilot's auto picked the model a "model" event names (`told`), or None.
    It is its own reason (from `session.auto_mode_resolved`), the one before for the same model,
    none for another model named without one - never one model's reason for another."""
    if "why" in told:
        return told["why"]
    return why if told.get("model") in (None, "", reported) else None


def _sum(one: object, other: object) -> int | None:
    """Two counts of tokens added up; None where neither is one."""
    counted = [part for part in (count_of(one), count_of(other)) if part is not None]
    return sum(counted) if counted else None


def copilot_counts(usage: dict | None) -> SessionResult:
    """What Copilot's last session.usage_checkpoint says its session spent, as a SessionResult.
    It is the same natively and with `-p` (measured on 1.0.103 `-p`, 5 Nov 2026:
    `test_copilot_agent.LUNA`). Its models' counts, summed (one per model it used); only the
    snapshot's modelMetrics: its agentMetrics and providerModelMetrics say the same again.
    inputTokens holds what it read from and wrote to its cache. None where it said nothing: never a
    made-up 0.
    Measured 22 Dec 2026: it holds no accountingSnapshot any more, only its own units and
    its cache's state - natively the tokens are its model calls' own then (`with_own_calls`).
    shortcut: with `-p` that form, and whether its stream has its calls' usage, are not measured:
    its tokens stay unknown there; read its assistant.usage in `_translate` once seen."""
    used = [
        _dict(_dict(one).get("usage"))
        for one in _dict(_dict(_dict(usage).get("accountingSnapshot")).get("modelMetrics")).values()
    ]

    def total(name: str) -> int | None:
        return reduce(_sum, (one.get(name) for one in used), None)

    premium = _dict(usage).get("totalPremiumRequests")
    return SessionResult(
        total("inputTokens"),
        total("outputTokens"),
        None,
        total("cacheReadTokens"),
        total("cacheWriteTokens"),
        nano_aiu=count_of(_dict(usage).get("totalNanoAiu")),
        premium_requests=premium
        if isinstance(premium, int | float) and not isinstance(premium, bool)
        else None,
    )


# Tools whose calls do not wait for one another.
TOGETHER = frozenset({"spawn_agent"})
# What a turn does not wait for: a question, whose answer its CLI would never read once its turn
# is over - it stays the user's, its agent started again with the answer (`app.agent.asks_open`).
QUESTIONS = frozenset({"ask_user", "ask_secret"})
# ...nor a read, which may wait on the user's card for a place outside - nor a web read, whose card
# may wait too (live: Codex gave up on a read_page 300 s into its card, which then read "rejected").
# Their calls run apart from the CLI's (`_apart`): let go of, KOLONİ decides what of them goes on.
# (Not http_request: it may send, and a turn waits for one at work to put its answer on record.)
LET_GO = QUESTIONS | {"read_file", "list_dir", "search", "read_page", "web_search"}
# The call being answered, as `_apart` runs it: (set once its CLI reads it no more; set once KOLONİ
# has decided what of it goes on - `asks_open.held`; set as KOLONİ's agent takes it in hand).
LET_GONE: ContextVar[tuple[asyncio.Event, ...] | None] = ContextVar("let_gone", default=None)


class ToolServer:
    """KOLONİ's tools as an MCP server for one session, on a loopback port with a key.
    One rule holds for every tool call: it ends in a reply, or it ends the session with a reason the
    session's owner gets to see. Whoever connects without the key is dropped. With `alone` (the
    default) the key serves one connection, the session's one bridge: its file (`bridge_file`) is
    removed once it is in, and another program with the key ends the session, said why."""

    def __init__(self, tools: list[dict], call_tool: CallTool | CallShowing, alone: bool = True):
        self._tools = tools
        self._call_tool = call_tool
        self.key = secrets.token_urlsafe(24)
        # The key serves one connection, the session's one bridge: its file
        # (`bridge_file`) is removed once it is in, and another program with the key ends
        # the session, said why. Not `alone`: agy's door (`model_agy`), a connection per call.
        self._alone = alone
        self._taken = False
        self.file: Path | None = None
        self.port = 0
        self._server: asyncio.Server | None = None
        self._tasks: set[asyncio.Task] = set()
        # Why the session must end, if a tool call said so: a SessionStop from the
        # callback, a refusal to serve, or a bug inside a tool.
        self.ended: BaseException | None = None
        self.on_end: Callable[[], None] = lambda: None
        # Awaited before a call is run; may refuse it by raising.
        self.before_call: Callable[[], Awaitable[None]] | None = None
        # Calls are answered one at a time, in the order they arrive.
        self._turn = asyncio.Lock()
        self.in_flight = 0  # calls being run or waiting their turn
        self.at_work: list[str] = []  # (their tools' names)
        self.over: frozenset[str] = frozenset()  # (the tools let go of: `let_go`)
        self._named: dict[asyncio.Task, str] = {}  # (the job of each call at work: its tool)
        self.last_reply = time.monotonic()

    async def start(self) -> None:
        """Start listening on 127.0.0.1 on a free port, which is then `port`."""
        self._server = await asyncio.start_server(self._serve, "127.0.0.1", 0, limit=LINE_LIMIT)
        self.port = self._server.sockets[0].getsockname()[1]

    async def close(self) -> None:
        """Stop listening, cancel the requests being answered and wait for them."""
        if self._server:
            self._server.close()
        for task in list(self._tasks):
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        if self._server:
            with contextlib.suppress(Exception):
                await asyncio.wait_for(self._server.wait_closed(), 2)

    def let_go(self, names: frozenset[str]) -> None:
        """Give up the calls of these tools at work, as the CLI does (`_given_up`): its turn is
        over and it reads none of their answers - KOLONİ keeps what waits on the user. One of them
        still in line for its turn is let go of as it gets it (`_apart`)."""
        self.over |= names
        for job, name in list(self._named.items()):
            if name in names:
                job.cancel()

    def outrun(self) -> bool:
        """Whether a call is still at work as its CLI's turn is over - but a question or read
        (`LET_GO`): its session never saw that call's end."""
        return any(name not in LET_GO for name in self.at_work)

    async def let_go_done(self, waited: bool) -> None:
        """After its CLI's turn, before this server closes: where its turn outran a call (`waited`),
        any call still at work, a question in line behind them too - let go of, it is handed on as
        it gets its turn; closing first cut it unasked. So too where only questions and reads are
        left, let go of as the turn completed (`over`): one still in line behind another gets its
        turn - asked, or refused, on record - at once."""
        while waited and self.at_work and not self.ended:
            await asyncio.sleep(0.1)
        while (
            self.over
            and self.at_work
            and all(name in LET_GO for name in self.at_work)
            and not self.ended
        ):
            await asyncio.sleep(0.1)

    async def _apart(self, name: str, text: str):
        """`_call_tool`, run apart from the call where it is one of `LET_GO`: the call given up
        (let go of, the CLI's notifications/cancelled, the server closing) sets its `LET_GONE`
        instead of cancelling it, so it is never cut before KOLONİ has it in hand."""
        if name not in LET_GO:
            return await self._call_tool(name, text)
        gone, taken, claimed = asyncio.Event(), asyncio.Event(), asyncio.Event()
        held = LET_GONE.set((gone, taken, claimed))
        try:
            work = asyncio.ensure_future(self._call_tool(name, text))
        finally:
            LET_GONE.reset(held)
        if name in self.over:
            gone.set()
        try:
            return await asyncio.shield(work)
        except asyncio.CancelledError:
            if not claimed.is_set():  # (no agent of KOLONİ's has it: cut with the call, as ever)
                work.cancel()
                raise
            gone.set()  # (and the turn's end waits till KOLONİ has it in hand: its wait handed on)
            waiting = asyncio.ensure_future(taken.wait())
            await asyncio.wait({work, waiting}, return_when=asyncio.FIRST_COMPLETED)
            waiting.cancel()
            # What is left of it is its unwinding (a native place taken back, a look at its files):
            # cut, as with the call - the wait handed on is a task of its own (`asks_open._later`).
            # shortcut: an answer that lands in the very tick its CLI lets go, after `held` has
            # returned it, goes with the call and no note is sent; look at the call's result here
            # once the cancel lands if that is ever seen.
            work.cancel()
            raise

    def describe(self) -> list[dict]:
        """The tools as MCP lists them: name, description and inputSchema (`load_first.MARK`)."""
        return [
            {
                "name": tool["function"]["name"],
                "description": tool["function"]["description"],
                "inputSchema": tool["function"]["parameters"],
                **tool.get("listed", {}),
            }
            for tool in self._tools
        ]

    def _end(self, reason: BaseException) -> None:
        """End the session with `reason`; the first reason stays."""
        if self.ended is None:
            self.ended = reason
            self.on_end()

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:  # noqa: C901
        """Serve one connection: the key first, then JSON lines; each request is answered apart."""
        task = asyncio.current_task()
        if task:
            self._tasks.add(task)
        writing = asyncio.Lock()

        async def send(message: dict) -> None:
            # (A CLI gone while its call ran - Codex, waited for past its turn - hears nothing.)
            with contextlib.suppress(ConnectionError):
                async with writing:
                    writer.write(json.dumps(message).encode("utf-8") + b"\n")
                    await writer.drain()

        async def answer(request: dict) -> None:
            request_id = request.get("id")
            try:
                result = await self._handle(request.get("method"), _dict(request.get("params")))
            except _UnknownMethod as exc:
                await send(
                    {
                        "jsonrpc": "2.0",
                        "id": request_id,
                        "error": {"code": -32601, "message": str(exc)},
                    }
                )
                return
            await send({"jsonrpc": "2.0", "id": request_id, "result": result})

        try:
            presented = await asyncio.wait_for(reader.readline(), KEY_WAIT_SECONDS)
            # Whoever connects without the key is not this session's CLI.
            if not secrets.compare_digest(presented.strip(), self.key.encode("ascii")):
                return
            if self._taken:
                # shortcut: a CLI that starts its bridge again (none is measured to) ends here
                # too, said why; let one back in, by a key of its own, once one is seen to.
                log.warning("%s", SECOND_BRIDGE)
                self._end(OwnStop(SECOND_BRIDGE))
                return
            self._taken = self._alone
            if self._alone and self.file:
                self.file.unlink(missing_ok=True)  # read by its bridge, and by nobody after
            pending: dict[asyncio.Task, str] = {}  # the requests being answered: their ids
            async for raw in reader:
                try:
                    request = json.loads(raw)
                except ValueError:
                    continue
                if not isinstance(request, dict):
                    continue  # noise
                if request.get("id") is None:
                    _given_up(request, pending)  # a notification
                    continue
                if "method" not in request:
                    continue  # a reply to something this server never asked
                job = asyncio.ensure_future(answer(request))
                pending[job] = json.dumps(request["id"])
                self._tasks.add(job)
                job.add_done_callback(lambda done: pending.pop(done, None))
                job.add_done_callback(self._tasks.discard)
            await asyncio.gather(*pending, return_exceptions=True)
        except (ConnectionError, asyncio.IncompleteReadError, TimeoutError, ValueError):
            pass  # gone, never said who it was, or sent a line too long to be a request
        finally:
            if task:
                self._tasks.discard(task)
            writer.close()

    async def _handle(self, method: object, params: dict) -> dict:
        """Answer one MCP request (initialize, ping, tools/list, tools/call, the two listings of
        resources: `LISTED_EMPTY`); any other raises _UnknownMethod."""
        if method == "initialize":
            wanted = params.get("protocolVersion")
            return {
                "protocolVersion": wanted if wanted in PROTOCOLS else PROTOCOLS[0],
                "capabilities": {"tools": {}},
                "serverInfo": {"name": SERVER, "version": "1"},
            }
        if method == "ping":
            return {}
        if method == "tools/list":
            return {"tools": self.describe()}
        if method == "tools/call":
            return await self._call(params)
        if isinstance(method, str) and method in LISTED_EMPTY:  # (a method may be any JSON)
            return {LISTED_EMPTY[method]: []}
        raise _UnknownMethod(f"method not supported: {method}")

    async def _call(self, params: dict) -> dict:
        """Run one tool call and return its MCP reply; a stop, a refusal or a bug in a tool ends the
        session."""
        name = params.get("name")
        arguments = params.get("arguments")
        text = json.dumps(arguments if arguments is not None else {})
        if name not in {tool["name"] for tool in self.describe()}:
            return _tool_text(f"error: {name} is not one of the tools offered here", failed=True)
        self.in_flight += 1
        self.at_work.append(str(name))
        job = asyncio.current_task()
        try:
            # Sub-agents asked for at once work at once; everything else takes its turn.
            together = name in TOGETHER
            if not together:
                await self._turn.acquire()
            if job is not None:  # (once it has its turn: one in line is not let go of unasked)
                self._named[job] = str(name)
            try:
                if self.ended:
                    return _tool_text("error: the session has ended", failed=True)
                try:
                    if self.before_call:
                        await self.before_call()
                    ok, output, *images = await self._apart(str(name), text)
                except Exception as exc:
                    # A stop asked for by KOLONİ, a refusal, or a bug in a tool: either
                    # way the session is over and its owner hears why.
                    self._end(exc)
                    return _tool_text("error: the session has ended", failed=True)
            finally:
                if not together:
                    self._turn.release()
            said = _tool_text(output, failed=not ok)
            said["content"] += images[0] if images else []
            return said
        finally:
            self.in_flight -= 1
            self.at_work.remove(str(name))
            if job is not None:
                self._named.pop(job, None)
            self.last_reply = time.monotonic()


def _given_up(notice: dict, pending: dict[asyncio.Task, str]) -> None:
    """Cancel the request the CLI no longer waits for (MCP's notifications/cancelled).
    That is the CLI's own time limit on a tool, say. Its work is cancelled and nothing is answered
    to it (as MCP has it); a call of KOLONİ's in it is closed "interrupted"
    (`AgentRunner._run_from_cli`). Any other notification is nothing to this server.
    shortcut: which CLI sends it, and when, is measured for none (the MCP SDKs send it at their
    request's time limit); read their lines once one is seen to give up on a call."""
    if notice.get("method") != "notifications/cancelled":
        return
    wanted = json.dumps(_dict(notice.get("params")).get("requestId"))
    for job, asked in list(pending.items()):
        if asked == wanted:
            job.cancel()


def _tool_text(text: str, failed: bool) -> dict:
    """A tool's MCP reply: `text`, marked as an error where `failed`."""
    return {"content": [{"type": "text", "text": text}], "isError": failed}


def bridge_file(server: ToolServer, workdir: Path) -> Path:
    """Write the session's port and key to its folder's bridge.json, and return that path.
    Only its bridge (`app.llm.mcp_bridge`) is pointed at it: the key is never on a command line, nor
    in a CLI's own config."""
    server.file = workdir / "bridge.json"
    server.file.write_text(json.dumps({"port": server.port, "key": server.key}), encoding="utf-8")
    return server.file


def build_session_prompt(messages: list[dict], rules: str = SESSION_RULES) -> str:
    """What the CLI reads on stdin: the rules, then instructions and conversation as JSON."""
    instructions = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
    document = {"instructions": instructions, "conversation": conversation(messages)}
    return f"{rules}\n\n{json.dumps(document, ensure_ascii=False)}"


def only_new(messages: list[dict]) -> list[dict] | None:
    """What a session gone on in is sent of `messages`: the instructions as they stand now, and
    what came since its last answer; None where nothing did."""
    new = since_its_last_word(messages)
    return [*(m for m in messages if m["role"] == "system"), *new] if new else None


# What the agent's record is given of a CLI's session (`session_line`), as `run_native`'s OnItem.
OnLine = Callable[[str, dict], Awaitable[None]]


async def _unsaid(_phase: str, _item: dict) -> None:
    """No record to say it on."""


class CliSessionClient(CliStepClient):
    """Runs a CLI for a whole agent session with KOLONİ's tools as its only tools."""

    session = True
    # Whether what a failed `result` holds is the CLI's own error line (Copilot: its
    # `session.error`) and not the text of its answer, which can be the model's words.
    result_is_its_error = False
    # The variable that names a kept session's own folder to the CLI (`session_folder`); None: it
    # is started in that folder.
    kept_env: str | None = None
    # What it says of a session it does not have, where measured: only that starts a new one
    # (`_lacks`); None: any failure before it said or did anything.
    NO_SESSION: re.Pattern | None = None
    # What it is told besides SESSION_RULES where it is offered ask_user; "" for nothing.
    asks = ""

    async def stream_step(self, model_id, messages, tools, on_delta, on_thinking=None, effort=None):
        """Always raises OwnStop: a session client runs a whole session (`run_session`), not one
        step."""
        raise OwnStop(f"{self.label} runs as a session, not step by step")

    def _session_arguments(self, config: Path, allowed: list[str]) -> list[str]:
        """The CLI's arguments for a session; each CLI gives its own."""
        raise NotImplementedError

    def _session_env(self, workdir: Path) -> dict[str, str]:
        """The environment variables a session adds for the CLI; none by default."""
        return {}

    def _mcp_config(self, server: "ToolServer", workdir: Path) -> dict:
        """What the CLI is told about its one MCP server, KOLONİ's."""
        return {
            "mcpServers": {
                SERVER: {
                    "command": sys.executable,
                    "args": [str(Path(mcp_bridge.__file__)), str(bridge_file(server, workdir))],
                }
            }
        }

    def _translate(self, event: dict) -> list[dict]:
        """One line of the CLI's stream, as the events this client reads (those of
        Claude Code's stream-json). A CLI with a stream of its own puts it into them."""
        return [event]

    def _hide(self, text: str) -> str:
        """What the CLI said, without anything that must not be repeated (a key).
        Applied to the whole text, before it is cut short for an error message."""
        return text

    def _kept_in(self) -> Path | None:
        """The folder its kept sessions' own folders are in; None: none is kept."""
        return None

    @property
    def resumes(self) -> bool:
        """Whether its session is kept for the agent's next answer in the topic to go on in
        (`run_session`'s `keep`), as natively."""
        return self._kept_in() is not None

    def _setup(self) -> list:
        """What else a session of its is started under (`_under`): whose it is."""
        return [str(self.home)]

    def _under(self, model_id: str, root: str, level: str) -> str:
        """What its session is started under: whose it is, the model, the project's folder and the
        permission level - another of any starts a new one, and none run natively is ever the same.
        KOLONİ's tools are no part of it: each run is given them anew, on its line and by its MCP
        server, and only those are served (`ToolServer._call`).
        shortcut: a session resumed with other tools than it had is not measured; look live."""
        started = ["session", self.command, *self._setup(), self._model, model_id, root, level]
        return hashlib.sha256(json.dumps(started).encode()).hexdigest()

    def _kept_line(self, arguments: list[str], resume: str | None) -> list[str]:
        """Its arguments for a session that is kept, gone on in where `resume` names one."""
        return [*arguments, f"--resume={resume}"] if resume else arguments

    def _lacks(self, failed: ModelUnavailable) -> bool:
        """Whether a resumed run's failure, before it said or did anything, says it could not go on
        in that session: not a limit of its plan, nor a sign-in's or credit's word."""
        if self.NO_SESSION:
            return bool(self.NO_SESSION.search(str(failed)))
        return failed.failure in (None, RESULT_TEXT)

    async def _kept_turn(
        self,
        conversed: Callable[[Any, Path, str | None], Awaitable[SessionResult]],
        anew: Callable[[], Awaitable[None]] | None,
        given: object,
        told: object,
        resume: str | None,
        kept: dict | None,
        under: str,
        on_item: OnLine,
    ) -> SessionResult:
        """A turn whose session is kept, as a session (`run_session`) and natively (Copilot's,
        `run_native`).
        It goes on in, in the folder it is kept in, sent `told` (what came since its last answer) -
        else, or where it cannot go on there (`NotResumed`: said once on the agent's record), a new
        session in a new folder, sent the whole conversation (`given`). A folder it was not kept in
        goes (`_keep`); one made for a turn that failed too. `anew`: awaited before a new one is
        started after that."""
        folders = self._kept_in()
        assert folders is not None  # (`resumes`)
        folder = session_folder(kept, folders.parent) if kept and resume and told else None
        if kept and folder:
            try:
                if not folder.is_dir():  # (removed by hand, or not in a backup restored)
                    raise NotResumed("its folder is gone")
                result = await conversed(told, folder, resume)
                return self._keep(result, under, folder, kept.get("spent") or {})
            except NotResumed as exc:
                said = SESSION_ANEW.format(label=self.label, why=str(exc).rstrip("."))
                await on_item("completed", session_line("session", said, server=self.command))
                if anew:
                    await anew()
        folder = new_folder(folders)
        try:
            return self._keep(await conversed(given, folder, None), under, folder, None)
        except BaseException:
            drop_folder(folder, folders.parent)
            raise

    def _keep(
        self, result: SessionResult, under: str, folder: Path, spent: dict | None
    ) -> SessionResult:
        """A kept session's turn: its session, in `folder`, for the topic's next turn. One that
        names no session leaves its folder to go. `spent`: Copilot's."""
        number = str((result.session or {}).get("id"))
        if not SESSION_ID.fullmatch(number):
            folders = self._kept_in()
            assert folders is not None  # (`_kept_turn`)
            drop_folder(folder, folders.parent)
            return replace(result, session=None)
        home = {"home": str(self.home)} if self.home else {}
        kept = {"id": number, "under": under, **home, "folder": str(folder)}
        return replace(result, session=kept)

    async def run_session(
        self,
        model_id: str,
        messages: list[dict],
        tools: list[dict] | None,
        call_tool: CallTool | CallShowing,
        on_text: Callable[[str], Awaitable[None]],
        on_message: Callable[[object], None] | None = None,
        effort: str | None = None,
        on_live: Callable[[dict], None] | None = None,
        on_line: OnLine = _unsaid,
        session: dict | None = None,
        keep: tuple[str, str] | None = None,
    ) -> SessionResult:
        """Run the CLI for a whole agent session and return its `SessionResult`.
        `on_message`: told, before anything of it is passed on, which message of the model a piece
        of the stream belongs to - a message with several tool calls comes in several pieces, and is
        one step. `on_live`: what the CLI says live of its session, shown and never on record.
        `keep`: its session is kept for the agent's next answer (`resumes`), under this folder and
        permission level, and the result says it; None: it is kept nowhere. `session`: the one its
        last answer left, which it goes on in with only what is new where it is started under the
        same now (`_under`). `on_line`: given what goes on the agent's record of it
        (`session_line`)."""

        async def run(
            sent: list[dict], folder: Path | None = None, resume: str | None = None
        ) -> SessionResult:
            # (A tool server and a temporary folder for each run: its config, its bridge's key and
            # its pictures are never in the folder kept.)
            acted = Acted()
            server = ToolServer(marked(self.command, tools), acted.noted(call_tool))
            allowed = [PREFIX + tool["name"] for tool in server.describe()]
            workdir: Path | None = None
            try:
                workdir = Path(tempfile.mkdtemp(prefix="koloni-cli-"))
                await server.start()
                config = workdir / "mcp.json"
                config.write_text(json.dumps(self._mcp_config(server, workdir)), encoding="utf-8")
                command, shim = self._command()
                line, env = self._session_arguments(config, allowed), self._session_env(workdir)
                if folder:
                    line = self._kept_line(line, resume)
                    env |= {self.kept_env: str(folder)} if self.kept_env else {}
                asks = self.asks if f"{PREFIX}ask_user" in allowed else ""
                rules = "\n\n".join(filter(None, (SESSION_RULES, asks, resume and RESUMED)))
                arguments, prompt = await asyncio.to_thread(  # (its pictures are read)
                    self._given,
                    self._leveled(line, effort),
                    build_session_prompt(sent, rules),
                    sent,
                    workdir,
                )
                return await self._converse(
                    [*command, *arguments],
                    shim,
                    prompt,
                    folder if folder and not self.kept_env else workdir,
                    env,
                    server,
                    allowed,
                    acted.noted(on_text),
                    on_message,
                    on_live,
                    on_line,
                )
            except ModelUnavailable as exc:
                if resume and not acted.yes and not server.ended and self._lacks(exc):
                    raise NotResumed(str(exc)) from None
                raise
            finally:
                await server.close()
                if workdir:
                    shutil.rmtree(workdir, ignore_errors=True)

        if keep is None or not self.resumes:
            return replace(await run(messages), session=None)
        under = self._under(model_id, *keep)
        resume = resumable(session, under)
        told = only_new(messages) if resume else None
        return await self._kept_turn(run, None, messages, told, resume, session, under, on_line)

    async def _converse(  # noqa: C901
        self,
        argv,
        shim,
        prompt,
        workdir: Path,
        env: dict[str, str],
        server: ToolServer,
        allowed: list[str],
        on_text,
        on_message,
        on_live,
        on_line: OnLine,
    ) -> SessionResult:
        """Run the CLI's process for one session and read its stream to the end; its result."""
        try:
            process, job = await self._start(argv, shim, workdir, env)
        except OSError as exc:
            reason = exc.strerror or exc
            raise OwnStop(f"{self.label} could not be started: {reason}") from None
        stdin, stdout, errors = process.stdin, process.stdout, process.stderr
        assert stdin is not None and stdout is not None and errors is not None  # all piped
        stderr = asyncio.ensure_future(complaints(errors, (server.key,)))
        result: dict | None = None
        outran = False  # (a call of KOLONİ's at work as it finished: not gone on in)
        counted: SessionResult | None = None  # what it last said it spent, where not in `result`
        reported: str | None = None  # the model it says it is using
        picked_why: str | None = None  # why Copilot's auto picked it, where it said so
        limited = None  # what it said of its plan's limit, if it turned this run away
        own_word: tuple | None = None  # what its own word says a failure is (`own_error`)
        held: str | None = None  # its words with it: an answer only if it goes on
        heard = time.monotonic()  # when the CLI last said anything
        # The CLI says which tools it starts with before anything else. Until it has,
        # and they are all KOLONİ's, nothing it writes is taken and no tool is run.
        vetted = asyncio.Event()
        # The stream says "the model calls tool X" before the call itself arrives here.
        # A call waits (briefly) until the stream has got that far, so the text the
        # model wrote before the call is already recorded when the call is.
        announced = 0
        answered = 0
        caught_up = asyncio.Condition()
        text_open = False  # whether the model message being written already has text

        async def before_call() -> None:
            nonlocal answered
            try:
                await asyncio.wait_for(vetted.wait(), INIT_WAIT_SECONDS)
            except TimeoutError:
                raise OwnStop(
                    f"{self.label} did not say which tools it started with, so its tool "
                    "calls are not served"
                ) from None
            async with caught_up:
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(caught_up.wait_for(lambda: announced > answered), 3)
                answered += 1

        def end_now() -> None:
            # The session is over as far as KOLONİ is concerned: end the CLI at once.
            if job:
                job.terminate()
            with contextlib.suppress(ProcessLookupError):
                process.kill()

        server.before_call = before_call
        server.on_end = end_now

        async def talk() -> None:  # noqa: C901
            nonlocal result, counted, announced, heard, text_open, reported, limited, own_word
            nonlocal picked_why, outran, held
            with contextlib.suppress(BrokenPipeError, ConnectionResetError):
                stdin.write(prompt.encode("utf-8"))
                await stdin.drain()
            stdin.close()
            async for raw in stdout:
                heard = time.monotonic()
                written = raw.decode("utf-8", errors="replace")
                feed("stdout", written, (server.key,))
                for event in (told for line in _events(written) for told in self._translate(line)):
                    kind = event.get("type")
                    if isinstance(event.get("model"), str) and kind in ("system", "model"):
                        picked_why = why_picked(event, reported, picked_why)
                        reported = event["model"] or reported
                    if kind == "model":
                        continue
                    if kind == "koloni.usage":  # (Copilot's checkpoint: its session's total so far)
                        counted = event["counted"]
                        continue
                    if kind == "rate_limit_event":
                        limited = self._limit_event(event)
                        continue
                    if kind == "koloni.line":
                        await on_line("completed", event["item"])
                        continue
                    if kind == "system" and event.get("subtype") == "init":
                        started_with = event.get("tools")
                        if not isinstance(started_with, list):
                            continue
                        own = [t for t in started_with if t not in allowed]
                        if own:
                            # Tools KOLONİ would neither approve nor record.
                            raise OwnStop(
                                f"{self.label} started with tools of its own "
                                f"({', '.join(map(str, own[:5]))}); the session was stopped"
                            )
                        vetted.set()
                    elif (  # (an error says why it did not start: said below)
                        kind == "assistant" or kind == "result" and not event.get("is_error")
                    ) and not vetted.is_set():
                        raise OwnStop(
                            f"{self.label} did not say which tools it started with; "
                            "the session was stopped"
                        )
                    if held and kind in ("assistant", "result") and not event.get("is_error"):
                        await on_text(("\n\n" if text_open else "") + held)
                        text_open, held = True, None
                    if (words := error_words(event)) is not None:
                        own_word, held = own_error(event) or own_word, words
                    elif kind == "assistant":
                        message = _dict(event.get("message"))
                        if on_message:
                            # Claude Code writes one event for each piece of a message,
                            # all under the message's id. An event that names none is a
                            # whole message (Copilot's, as `_translate` hands it on).
                            on_message(message.get("id") or object())
                        for block in message.get("content") or []:
                            if not isinstance(block, dict):
                                continue
                            if block.get("type") == "text" and block.get("text"):
                                # Two pieces of text in one message are two paragraphs.
                                await on_text(("\n\n" if text_open else "") + block["text"])
                                text_open = True
                            elif block.get("type") == "tool_use" and str(
                                block.get("name", "")
                            ).startswith(PREFIX):
                                text_open = False
                                async with caught_up:
                                    announced += 1
                                    caught_up.notify_all()
                    elif kind == "result":
                        result, outran = event, server.outrun()
                        return  # it has finished; whatever lingers is ended below
                if server.ended:
                    return
            await process.wait()

        talking = asyncio.ensure_future(talk())
        try:
            # The limit is on silence. Time spent on a tool - an approval, a long
            # command, a whole sub-agent - is KOLONİ's time, not the CLI's silence. A CLI
            # that is gone (`Exited`) is said below as it ended.
            gone = Exited(process, job)
            while not talking.done():
                await asyncio.wait({talking}, timeout=min(1.0, self._timeout / 4))
                quiet = time.monotonic() - max(heard, server.last_reply)
                if not talking.done() and await gone():
                    break
                if not talking.done() and server.in_flight == 0 and quiet > self._timeout:
                    raise ModelUnavailable(
                        f"{self.label} sent nothing for {self._timeout:g} seconds"
                    )
            if talking.done():
                try:
                    talking.result()
                except ValueError:
                    raise ModelUnavailable(f"{self.label} sent a line too long to read") from None
        except ModelUnavailable as exc:
            exc.model, exc.picked_why = reported, picked_why  # (its pick, on record)
            raise
        finally:
            talking.cancel()
            with contextlib.suppress(BaseException):
                await asyncio.shield(asyncio.wait({talking}, timeout=2))
            await self._end(process, job)
            complaint = b""
            with contextlib.suppress(Exception):
                complaint = await asyncio.wait_for(asyncio.shield(stderr), 2)
            stderr.cancel()
        if server.ended:
            if isinstance(server.ended, SessionStop | ModelUnavailable):
                server.ended.model, server.ended.picked_why = reported, picked_why
            raise server.ended
        if result is None:
            reason = _brief(self._hide(complaint.decode("utf-8", errors="replace")))
            code = process.returncode or 0
            if held:
                why = f"reported an error: {_reason(self._hide(held))}"
            elif reason:
                why = f"exited with code {code}: {reason}"
            else:
                why = f"ended without finishing (exit code {code})"
            failed = ModelUnavailable(f"{self.label} {why}")
            failed.failure = classed(limited, own_word)
            failed.model, failed.picked_why = reported, picked_why
            raise failed
        if result.get("is_error"):
            reason = _reason(self._hide(str(result.get("result") or result.get("errors"))))
            failed = ModelUnavailable(f"{self.label} reported an error: {reason}")
            # shortcut: refusal wording of Copilot's result not measured: a words-only refusal of
            # Full auto's judge is its card (`no_room.refused_for_room`), never "no room"; class
            # this site's first line as `model_cli._first_line_room` does once one is measured.
            failed.failure = classed(limited, own_word) or (
                None if self.result_is_its_error else RESULT_TEXT
            )
            failed.model, failed.picked_why = reported, picked_why
            raise failed
        number = result.get("session_id")
        left = {"id": number} if isinstance(number, str) and not outran else None
        if counted is not None:
            return replace(counted, model=reported, picked_why=picked_why, session=left)
        usage = _dict(result.get("usage"))
        sent, made = _input_tokens(usage), usage.get("output_tokens")
        made = made if isinstance(made, int) else None
        cache = _cache_tokens(usage)
        if not sent and not made:
            # zeros from a CLI that does not count are not a count
            sent, made, cache = None, None, (None, None)
        # (A local model has no list price, whatever its CLI fills in.)
        cost = None if self.server else list_cost(result)
        return SessionResult(
            sent, made, reported, *cache, session=left, picked_why=picked_why, list_cost=cost
        )


class ClaudeSessionClient(CliSessionClient):
    """Claude Code as a session: its own tools off, KOLONİ's server the only MCP server."""

    command = "claude"
    label = "Claude Code"
    efforts = levels_of("claude_cli")

    def _kept_in(self) -> Path | None:
        """In this runtime's `cli-homes`, on the user's own sign-in too (its transcript is then in
        their ~/.claude); None on a model server, whose home is made anew.
        It files a session by the folder it is started in, and goes on in one only there: so each
        is started in an empty folder of its own (`session_folder`)."""
        if self.home:
            return self.home.parent / CLAUDE_SESSIONS
        # (`_homes`: `server-homes`, beside it)
        beside = None if self.server else self._homes
        return beside.with_name("cli-homes") / CLAUDE_SESSIONS if beside else None

    def _kept_line(self, arguments: list[str], resume: str | None) -> list[str]:
        """As natively: its session written to its sign-in folder, and gone on in by its id."""
        line = [one for one in arguments if one != "--no-session-persistence"]
        return [*line, "--resume", resume] if resume else line

    def _session_env(self, workdir: Path) -> dict[str, str]:
        """The environment Claude Code runs with: its MCP tool time limit (MCP_TOOL_TIMEOUT), and
        no tool's description cut (`uncut`)."""
        return {"MCP_TOOL_TIMEOUT": TOOL_WAIT_MS, **uncut()}

    def _session_arguments(self, config: Path, allowed: list[str]) -> list[str]:
        """Claude Code's arguments for a session: its own tools off, only KOLONİ's allowed."""
        arguments = [
            "-p",
            "--tools",
            "",  # none of its own tools
            "--strict-mcp-config",  # no MCP server but KOLONİ's
            "--mcp-config",
            str(config),
            "--no-session-persistence",
            "--setting-sources",
            "",
            "--output-format",
            "stream-json",
            "--verbose",
            "--system-prompt",
            SYSTEM_LINE,
        ]
        if allowed:
            arguments += ["--allowedTools", ",".join(allowed)]
        if self._model:
            arguments += ["--model", self._model]
        return arguments


COPILOT_PREFIX = f"{SERVER}-"  # how the Copilot CLI names an MCP server's tools
# Seen live: on a Claude model (its auto picked one) it first asks for its own
# `tool_search_tool`, which finds the tools it may call - here only KOLONİ's
# (`--available-tools`); each one it then calls comes over KOLONİ's server, asked and recorded
# as any. Let through by its name: a search acts on nothing.
# shortcut: that it only lists tools is read off its name and Claude Code's ToolSearch (measured
# on 2.1.311), not measured for Copilot, and no flag that turns it off is known; check its
# arguments and result live, and stop it again if it reads a file or reaches anything else.
COPILOT_FINDS = ("tool_search_tool",)


def copilot_error(data: dict) -> str | None:
    """A `session.error` of Copilot's in its own words, or None if it has no message.
    Where its `errorType` says its context is full, "(context_limit)" follows them (with no message:
    "its context is full (context_limit)"). Its type holds whatever its words become, and a refusal
    for size is known by it (`app.agent.loop_mixin.OVERFLOW`)."""
    said = data.get("message")
    if data.get("errorType") != "context_limit":
        return said
    return f"{said or 'its context is full'} (context_limit)"


# Copilot refusing a model its account does not have, seen live: as its session is made natively
# ('Request session.create failed with message: Model "gpt-5.4-nano" is not available.'), and as
# its turn starts once made, natively or as a session ('Execution failed: Model "gpt-6-luna" is not
# available.', CLI 1.0.122) - though the account's own list named it.
_NOT_ON_ACCOUNT = re.compile(r'(?:^|failed(?: with message)?: )Model "([^"]+)" is not available')


def raise_if_not_on_account(said: str, model: str | None, sent: bool = False) -> None:
    """OwnStop naming the cause where Copilot's words `said` refuse `model` as not on the account
    (`app.agent.tiers_mixin._refused` switches its row off; nothing asks it again): the model's
    refusal, not a failure of Copilot's. Nothing for any other words, nor for another model's -
    one its auto or Fusion routed to - unless `sent`: a refusal of the model KOLONİ sent it (its
    session.create's), whatever name it spells."""
    found = _NOT_ON_ACCOUNT.search(said)
    if found and model and (sent or found[1] == model):
        raise OwnStop(f"Copilot can't use {model} on your account: pick another model")


def _finds(said: dict, key: str) -> bool:
    """Copilot's own tool search (`COPILOT_FINDS`): by its name, and of no MCP server's."""
    return said.get(key) in COPILOT_FINDS and said.get("mcpServerName") is None


# Copilot's routings of its own models, as its 1.0.114 package types them: Auto's tier
# (`AutoTier`) and Fusion's (`FusionTier`: several models try each turn and one is kept; High
# and Max cost more). Each by its model's name, sent as its flag to a session and as
# session.create's `capi` field natively - never both of them. Which the user's account offers
# is its own `models.list`'s (`app.llm.copilot_offers`): on 24 Nov 2026 only balance and fast.
# Since 0.1.13 a GitHub account's one routed row is fusion (Fusion Standard is Auto's balance,
# measured 10 Dec 2026): its `fast` is Auto's hidden Fast tier, sent as it was, `--model auto
# --auto-tier fast` (`CopilotSessionClient.sent`).
# shortcut: `fast` is offered by the account (models.list, enabled, not in its picker) and was
# given to a native run that went well, but that session.create took it as such (not as the
# default) is not measured; check `session.model.getCurrent` once on a run with it.
ROUTINGS = {
    "auto": ("efficiency", "balance", "intelligence", "fast"),
    "fusion": ("standard", "high", "max", "fast"),
}
ROUTE_FLAGS = {"auto": ("--auto-tier", "autoTier"), "fusion": ("--fusion-tier", "fusionTier")}
# fusion's routings sent as Auto's - the model `auto`, with Auto's tier (None: none): its Fast, and
# where its account's Auto has no Fusion tier for it (`copilot_offers.fusion_routing`), Standard as
# Auto's own balance and none as plain auto. The last two are KOLONİ's picks, never a row's.
AS_AUTO = {"fast": "fast", "auto-balance": "balance", "auto": None}


class CopilotSessionClient(CliSessionClient):
    """GitHub Copilot CLI as a session: KOLONİ's tools over MCP, none of its own.
    Measured on 2026-10-06 (CLI 1.0.91): `--available-tools` with only KOLONİ's names turns every
    tool of its own off; `--allow-tool koloni` instead of `--allow-all-tools` leaves it no
    permission for anything else; a `COPILOT_HOME` of its own keeps the user's MCP servers, plugins
    and settings out. With COPILOT_PROVIDER_BASE_URL it runs on a model server of the user's own and
    needs no GitHub sign-in. It reported no token counts then; its session.usage_checkpoint has them
    (`copilot_counts`).

    On a GitHub account it signs in by the provider's token, or without one by the user's own GitHub
    CLI login (measured on 1.0.103, 24 Oct 2026: `authType: "gh-cli"` in that empty home) - never
    with the user's own Copilot home, its plugins, skills and hooks.
    """

    command = "copilot"
    label = "GitHub Copilot CLI"
    result_is_its_error = True
    # Its levels as its --help names them (CLI 1.0.105, 6 Nov 2026), the same for every model.
    # Measured 6 Nov 2026 (`-p`, CLI 1.0.105): a level its model does not take is no error -
    # gpt-6-luna ran at max and at none, claude-haiku-4.5 at none (still with reasoning
    # tokens: taken, apparently not applied). So no refused-level fallback (`refused_effort`).
    # shortcut: a level on a model server of the user's own is not measured; measure it with
    # one cheap call if one errors there.
    efforts = levels_of("copilot_cli")
    effort_flag = "--reasoning-effort"
    effort_words = {"off": "none"}  # its own word for no thinking
    # Its sign-in's variables (COPILOT_GITHUB_TOKEN, GH_TOKEN, GITHUB_TOKEN: the MIT SDK's
    # docs/auth/authenticate.md) are the user's own set-up, never given (`_inherited`):
    # it is given KOLONİ's token, or finds gh's login. No other secret variable either.
    logins = frozenset()
    asks = ASKING_WORKS
    kept_env = "COPILOT_HOME"  # (its sessions are in its home: measured natively, and with -p)
    # Measured with -p, 22 Dec 2026: "Error: No session, task, or name matched '<id>'.", exit code
    # 1, nothing on stdout and nothing sent to a model.
    # shortcut: that a resumed one says its tools at its start as a new one does is not measured:
    # where it does not (the second words, `_converse`'s), a new one is started; drop them if seen.
    NO_SESSION = re.compile(
        r"No session, task, or name matched|did not say which tools it started with"
    )

    def __init__(
        self,
        executable: str | None = None,
        model: str | None = None,
        timeout: float = 900.0,
        *,
        base_url: str | None = None,
        api_key: str | None = None,
        options: dict | None = None,
        context: str | None = None,
        routing: str | None = None,
        sessions: Path | None = None,
        provider: str | None = None,
        **more,
    ):
        super().__init__(executable, model, timeout, **more)
        # Where its kept sessions' homes are (`resumes`): this runtime's `cli-homes/` +
        # COPILOT_SESSIONS; None: none is kept, each run's home is an empty one removed after it.
        # `provider`: whose they are (its id): another provider's run never goes on in one.
        self._sessions, self._provider = sessions, provider
        self._base_url, self._api_key, self._options = base_url, api_key, dict(options or {})
        self._context = context  # the model row's tier
        # The model row's routing: only its auto's or fusion's own, only on GitHub's account.
        self._routing = (
            routing
            if not base_url
            and (
                routing in ROUTINGS.get(str(model), ()) or model == "fusion" and routing in AS_AUTO
            )
            else None
        )
        # Its `auto` on GitHub takes no level (`level_in_name`): none is sent.
        self.level_named = not base_url and level_in_name("copilot_cli", model)
        if self.level_named:
            self.efforts = ()

    def _kept_in(self) -> Path | None:
        """Where KOLONİ gave it a folder for them (`app.llm.providers.Providers._build`). Measured
        with -p, 22 Dec 2026: in the same COPILOT_HOME, started in another folder, `--resume=<id>`
        goes on and remembers."""
        return self._sessions

    def _setup(self) -> list:
        """Whose session it is: its provider's, where its model comes from, its routing and tier."""
        return [self._provider, self._base_url, self._routing, self._context]

    def _keep(
        self, result: SessionResult, under: str, folder: Path, spent: dict | None
    ) -> SessionResult:
        """As `CliSessionClient._keep`, `folder` being its home, with its turn's own counts
        (`copilot_since`: `spent` is what its session had spent before it, None for a new one) and
        what it has spent in all."""
        counted, totals = copilot_since(result, spent)
        kept = super()._keep(counted, under, folder, spent)
        if kept.session is None:
            return kept
        number = kept.session["id"]
        return replace(
            kept, session={"id": number, "under": under, "home": str(folder), "spent": totals}
        )

    def _leveled(self, arguments: list[str], effort: str | None) -> list[str]:
        """The arguments with the level added, unless the model is named with its level
        (`level_named`)."""
        return super()._leveled(arguments, None if self.level_named else effort)

    def _command(self) -> tuple[list[str], bool]:
        """The command to start: on Windows with no launcher or executable set, the `copilot.exe`
        app alias if it exists, which is the program itself."""
        # On Windows `copilot` is usually a .bat or .cmd wrapper, and what follows it
        # would be read by the command interpreter. The app alias is the program itself.
        if not self._launcher and not self._executable and sys.platform == "win32":
            alias = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/WindowsApps/copilot.exe"
            if alias.is_file():
                return [str(alias)], False
        return super()._command()

    def _inherited(self, pass_env: str | None = None) -> dict[str, str]:
        """The environment the run inherits, less COPILOT_* variables, GH_TOKEN and GITHUB_TOKEN."""
        # Nothing of the user's own Copilot or GitHub set-up reaches the run: such a
        # variable can grant every tool, send another credential, or name another model -
        # nor does one the user passes (`pass_env`) for its commands.
        # shortcut: without a token it signs in by gh's stored login (measured); a gh login
        # held only in GH_TOKEN is stripped here - pass it on if a user signs in that way.
        return {
            name: value
            for name, value in super()._inherited(pass_env).items()
            if not name.upper().startswith("COPILOT_")
            and name.upper() not in ("GH_TOKEN", "GITHUB_TOKEN")
        }

    def _hide(self, text: str) -> str:
        """The CLI's text with the provider's key replaced by `[key]`."""
        return text.replace(self._api_key, "[key]") if self._api_key else text

    def _mcp_config(self, server: ToolServer, workdir: Path) -> dict:
        """What Copilot is told about its one MCP server, KOLONİ's."""
        return {
            "mcpServers": {
                SERVER: {
                    "type": "local",
                    "command": sys.executable,
                    "args": [str(Path(mcp_bridge.__file__)), str(bridge_file(server, workdir))],
                    "tools": ["*"],
                }
            }
        }

    def _session_env(self, workdir: Path) -> dict[str, str]:
        """The environment of a Copilot session: an empty home of its own, and where its model comes
        from."""
        # A home of its own, empty, either way: none of the user's Copilot plugins,
        # skills, hooks, MCP servers or settings, and none of its stored sign-in.
        home = workdir / "home"
        home.mkdir(exist_ok=True)
        if not self._base_url:
            # On the user's GitHub account: by the token they gave this provider, or else
            # by their own gh login, which Copilot finds itself.
            # shortcut: measured with gh's login; Copilot's own device login without gh is
            # not measured - it may not be found from this empty home; measure it if used.
            token = {"COPILOT_GITHUB_TOKEN": self._api_key} if self._api_key else {}
            return {"COPILOT_HOME": str(home), **token}
        if not self._model:
            raise OwnStop(
                "choose a model for this provider: a model server of your own has no "
                "default that Copilot knows"
            )
        env = {
            "COPILOT_HOME": str(home),
            "COPILOT_PROVIDER_BASE_URL": self._base_url,
            "COPILOT_PROVIDER_TYPE": str(self._options.get("provider_type") or "openai"),
            "COPILOT_MODEL": self._model,
        }
        if self._api_key:
            env["COPILOT_PROVIDER_API_KEY"] = self._api_key
        for name, variable in (
            ("max_prompt_tokens", "COPILOT_PROVIDER_MAX_PROMPT_TOKENS"),
            ("max_output_tokens", "COPILOT_PROVIDER_MAX_OUTPUT_TOKENS"),
        ):
            if self._options.get(name):
                env[variable] = str(self._options[name])
        if self._options.get("offline", True):
            env["COPILOT_OFFLINE"] = "true"
        return env

    def _session_arguments(self, config: Path, allowed: list[str]) -> list[str]:
        """Copilot's arguments for a session: only KOLONİ's tools allowed and available, its own
        tool search aside (no flag is known to turn that off)."""
        # shortcut: Copilot's own time limit on an MCP call is not measured and none is set (Claude
        # Code gets MCP_TOOL_TIMEOUT, Codex tool_timeout_sec: 24 h) - a run_command, which has no
        # time limit unless the user set a Longest command, may be given up on by it;
        # measure it and set one where it has one.
        names = [COPILOT_PREFIX + name.removeprefix(PREFIX) for name in allowed]
        arguments = [
            "--output-format",
            "json",
            "--allow-tool",
            SERVER,  # permission for KOLONİ's server and nothing else
            "--additional-mcp-config",
            f"@{config}",
            "--disable-builtin-mcps",
            "--no-custom-instructions",
            "--no-auto-update",
            "--no-color",
            "--no-ask-user",
        ]
        arguments += self._account_arguments()
        # Only these exist for the model. With no tool at all, a name nothing has.
        return [*arguments, "--available-tools", *(names or [COPILOT_PREFIX + "none"])]

    @property
    def sent(self) -> str | None:
        """The model's name as Copilot is sent it on GitHub's account: its row's, but fusion's
        Fast is Auto's hidden `fast` tier, sent as it always was, `auto` (a native run with it went
        well; `--fusion-tier fast` is not measured). Everything else - what an agent asks for
        again, what it is said to have run on - keeps the row's name. Fusion is sent as auto too
        where its account's Auto has no Fusion tier for it (`AS_AUTO`)."""
        return "auto" if self._model == "fusion" and self._routing in AS_AUTO else self._model

    @property
    def _tier(self) -> str | None:
        """The tier sent with `sent` (its routing; Auto's own where fusion is sent as auto)."""
        as_auto = self._model == "fusion" and self._routing in AS_AUTO
        return AS_AUTO[self._routing] if as_auto and self._routing else self._routing

    def _account_arguments(self) -> list[str]:
        """What depends on where the model comes from: the secret to keep out of the
        CLI's own output, and - on a GitHub account - which of GitHub's models."""
        if self._base_url:
            return ["--secret-env-vars=COPILOT_PROVIDER_API_KEY"] if self._api_key else []
        arguments = ["--secret-env-vars=COPILOT_GITHUB_TOKEN"] if self._api_key else []
        if self._model:
            arguments += ["--model", str(self.sent)]
        if tier := self._tier:
            # --fusion-tier measured live on 1.0.122 (10 Dec 2026,
            # scripts/measure_copilot_fusion.py, -p session): "--model fusion --fusion-tier
            # standard" was not refused, ran on mai-code-2-flash, 1 premium request; fusion with
            # no routing on its row is sent its account's Standard (copilot_offers.fusion_routing).
            # On 1.0.124 (10 Dec 2026, the same prompt to both) "--model fusion --fusion-tier
            # standard" and "--model auto --auto-tier balance" were one thing: neither refused,
            # both streams said autoTier=balance (session.start, session.auto_mode_resolved),
            # named the model `auto`, ran on mai-code-2-flash, 1 premium request each.
            # shortcut: --fusion-tier high/max and auto's other tiers are not run; measure each
            # with one cheap turn.
            arguments += [ROUTE_FLAGS[str(self.sent)][0], tier]
        return [*arguments, *self.context_arguments()]

    def capi(self) -> dict:
        """Its routing as session.create takes it (`CapiSessionOptions`, 1.0.114's package: one
        of autoTier or fusionTier, never both); {} with none. Measured live (1.0.114, 21 Nov
        2026): `session.model.getCurrent` keeps it (Fusion Standard as Auto Balance), both at once
        is refused, and a tier the plan lacks is refused at session.create (`CopilotNativeClient`).
        shortcut: protocol 3's flat `capi` is not measured (no 1.0.105 left to run it on)."""
        return {"capi": {ROUTE_FLAGS[str(self.sent)][1]: tier}} if (tier := self._tier) else {}

    def context_arguments(self) -> list[str]:
        """Copilot's long context window, where the model's row asks for it; nothing for the
        default, so that it runs as it always has. Never on a model server of the user's own.
        shortcut: which models offer the long tier, and what Copilot does with it on one that
        does not (an error, or ignored), is not measured; its own error is what the user sees
        then - say "choose Default" for it once that error has been seen.
        shortcut: `--model auto` with the long tier is not measured (whether auto then picks
        only models that offer it); measure with one cheap call before trusting it."""
        return (
            ["--context", "long_context"]
            if self._context == "long_context" and not self._base_url
            else []
        )

    def _translate(self, event: dict) -> list[dict]:  # noqa: C901
        """One event of Copilot's stream as the events this client reads.
        A tool of its own, used or asked for, raises OwnStop: the session is stopped. Its own tool
        search (`COPILOT_FINDS`) is let through."""
        kind, data = event.get("type"), _dict(event.get("data"))
        if kind == "session.tools_updated":
            # It has settled what it starts with; its own tools are off by the flags
            # above, and any use of one is caught below.
            return [{"type": "system", "subtype": "init", "tools": [], "model": data.get("model")}]
        if kind == "model.call_start":  # (under auto: the model it picked - 1.0.105, 7 Nov 2026)
            return [{"type": "model", "model": data.get("model")}]
        if kind == "session.auto_mode_resolved":  # its auto has picked a model, and says why
            return [
                {
                    "type": "model",
                    "model": data.get("chosenModel"),
                    "why": data.get("selectionReason"),
                }
            ]
        if kind == "session.usage_checkpoint":  # (its tokens and AI credits, as natively)
            return [{"type": "koloni.usage", "counted": copilot_counts(data)}]
        if kind == "session.compaction_complete":  # (as natively; not seen with -p)
            return [{"type": "koloni.line", "item": copilot_compacted(data, self._hide)}]
        if (
            kind == "tool.execution_start"
            and data.get("mcpServerName") != SERVER
            and not (_finds(data, "toolName"))
        ):
            raise OwnStop(
                f"{self.label} used a tool of its own ({data.get('toolName')}); "
                "the session was stopped"
            )
        if kind == "assistant.message":
            blocks: list[dict] = []
            if data.get("content"):
                blocks.append({"type": "text", "text": str(data["content"])})
            # (Its tool search is no tool of KOLONİ's: nothing comes to its server for it.)
            asked = [_dict(one) for one in data.get("toolRequests") or []]
            for request in [one for one in asked if not _finds(one, "name")]:
                if request.get("mcpServerName") != SERVER:
                    raise OwnStop(
                        f"{self.label} asked for a tool of its own ({request.get('name')}); "
                        "the session was stopped"
                    )
                name = PREFIX + str(request.get("mcpToolName"))
                blocks.append({"type": "tool_use", "name": name})
            return [{"type": "assistant", "message": {"content": blocks}}] if blocks else []
        if kind == "session.error":
            raise_if_not_on_account(str(data.get("message")), self._model)
            return [{"type": "result", "is_error": True, "result": copilot_error(data)}]
        if kind == "result":
            code = event.get("exitCode")
            said = f"exit code {code}"
            number = event.get("sessionId")  # (its session's id: 22 Dec 2026)
            return [
                {"type": "result", "is_error": bool(code), "result": said, "session_id": number}
            ]
        return []

    async def run_session(self, *args, **more) -> SessionResult:
        """Run the session as `CliSessionClient.run_session` does.
        A ModelUnavailable it raises has the provider's key replaced by `[key]` in its message; any
        other failure passes as it is."""
        try:
            return await super().run_session(*args, **more)
        except ModelUnavailable as exc:
            # Whatever the CLI or the server said, the key is not repeated.
            if self._api_key and self._api_key in str(exc):
                # (Still what it was: KOLONİ's own stop or the provider's, with its class.)
                hidden = type(exc)(str(exc).replace(self._api_key, "[key]"))
                hidden.failure, hidden.model, hidden.picked_why = (
                    exc.failure,
                    exc.model,
                    exc.picked_why,
                )
                raise hidden from None
            raise
