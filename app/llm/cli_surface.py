"""A CLI updates itself, and the protocol names KOLONİ speaks to it can change with its version.
A version KOLONİ's protocol use was not measured with is asked, once, the request its protocol
starts with; one that does not answer it runs the older way (its talker: KOLONİ's own tools, its own
off). This is never a reason not to run. Copilot says its version and protocol itself
(`status.get`): it is judged by those.

`cli_surface.json` holds, per CLI, the versions measured and the names KOLONİ relies on (the second
for `scripts/cli-surface.ps1`)."""

import asyncio
import contextlib
import copy
import json
import logging
import re
import shutil
import tempfile
from collections.abc import Awaitable, Callable
from pathlib import Path

from app.llm import own_check
from app.llm.agy_words import HEARS_FROM
from app.llm.copilot_own import PROTOCOL
from app.llm.model_agy import BRIDGE_FROM
from app.llm.model_cli import _dict
from app.llm.model_client import ModelUnavailable, OwnStop
from app.llm.model_native import HOOK, PROTOCOLS
from app.stops import to_its_end

log = logging.getLogger(__name__)
# Of a Copilot that is stopped where it is run Native (`copilot_own.Running.speaks`).
NOT_NATIVE = f"it does not run Native here - update it, or {own_check.AS_SESSION}"

SURFACE = json.loads(Path(__file__).with_name("cli_surface.json").read_text(encoding="utf-8"))
# The CLIs with a version to judge (`note`).
KINDS = {"codex_cli": "codex", "claude_cli": "claude", "copilot_cli": "copilot"}
SECONDS = 30.0  # from before its start to its answer (Claude Code's own wait: START_SECONDS)
MAX_BYTES = 2**20  # of all it says before it answers (`limits.MAX_BYTES`, Codex's own list's)
# What each says first in its protocol, as its run says it (`_converse`, `_control`); agy has
# no protocol, Copilot says its own (`_copilot`).
FIRST = {
    "codex": {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {"clientInfo": {"name": "koloni", "version": "0"}},
    },
    "claude": {
        "type": "control_request",
        "request_id": "init",
        "request": {
            "subtype": "initialize",
            "hooks": {"PreToolUse": [{"matcher": None, "hookCallbackIds": [HOOK]}]},
        },
    },
}

# shortcut: kept while KOLONİ runs, not on disk: after a restart each new version is asked
# once more (a second or two), and two runs starting together may each ask; keep it in the
# runtime folder, under a lock, if that is ever felt.
_answered: dict[tuple, bool] = {}  # (command, executable, launcher, version) -> it answered
_said: dict[tuple[str, str], str] = {}  # (command, executable) -> what the Models page says


def measured(command: str, version: str) -> bool | None:
    """Whether KOLONİ's protocol use was measured with this version; None if no version is known.
    shortcut: only its numbers count (a "-beta" falls away with a fake's "-fake"); count the rest if
    a prerelease is ever seen to differ from its release."""
    found = re.match(r"\d+(?:\.\d+)+", version)
    return None if not found else found[0] in SURFACE[command]["measured"]


def note(kind: str, executable: str | None) -> str | None:
    """What the Models page says of the version a provider of this kind last ran on, or None."""
    command = KINDS.get(kind) or ("agy" if kind == "agy_cli" else None)
    return _said.get((command, executable or "")) if command else None


async def checked(client):
    """The client to run instead of `client` (a CLI about to work with tools of its own).
    That is `client` itself, or its talker where its version was not measured and its first request
    went unanswered. Copilot is judged by its own `status.get` (`_copilot`). agy has no protocol:
    before the version its tools reach it from (`BRIDGE_FROM`) it gets a copy that does not
    collaborate, and the Models page says it cannot open sub-agents; before HEARS_FROM one that
    reads no word while it works and keeps no conversation. A version that cannot be read
    gets `client` itself for Codex, Claude Code and agy; Copilot gets its talker (the old way)."""
    command = client.command
    if command == "copilot":
        return await _copilot(client, (command, client._executable or ""))
    if command not in FIRST and command != "agy":
        return client
    whose = (command, client._executable or "")
    version = await client._version()
    if command == "agy":  # (no protocol, but KOLONİ's tools only from BRIDGE_FROM on)
        found = re.match(r"(\d+)\.(\d+)\.(\d+)", version)
        number: tuple[int, ...] = tuple(map(int, found.groups())) if found else HEARS_FROM
        if number >= BRIDGE_FROM:
            _said.pop(whose, None)
            if number >= HEARS_FROM:
                return client
            older = copy.copy(client)
            older.hears = False  # (no hook that hands it words, each answer anew)
            return older
        # (Ends as the Models card's louder words do: `cards.tsx`.)
        _said[whose] = (
            f"agy {version} cannot open sub-agents here (KOLONİ's tools reach agy "
            f"from {'.'.join(map(str, BRIDGE_FROM))} on): running the old way"
        )
        older = copy.copy(client)
        older.collaborates = False  # (offered none: `AgentRunner._native_work` says so)
        return older
    if measured(command, version) is not False:
        _said.pop(whose, None)
        return client
    key = (*whose, tuple(client._launcher or ()), version)
    answered = _answered.get(key)
    if answered is None:
        try:
            answered = await _shakes(client)
            _answered[key] = answered
        except TimeoutError:
            # shortcut: a slow start (a busy machine) is not kept as a no: asked again next run.
            answered = False
        except Exception:  # (not found, a line it cannot take: its run says so itself)
            log.warning(
                "%s %s could not be asked its first request", command, version, exc_info=True
            )
            return client
    label = SURFACE[command]["label"]
    if answered:
        _said[whose] = f"{label} {version} not measured with KOLONİ"
        return client
    _said[whose] = f"{label} {version} not measured; running the old way"
    return client.talker()


async def _copilot(client, whose: tuple[str, str]):
    """Copilot by what its own `status.get` says, as KOLONİ starts it: itself or its talker.
    It is itself on a protocol KOLONİ speaks (`PROTOCOLS`), whatever the version: on 4 it runs
    natively, on 3, which has no permission mode, its run stops saying so. Any other, including one
    that does not say its version or protocol, runs the old way, and the Models page says why."""
    told = await client._status()
    version, protocol = told.get("version"), told.get("protocolVersion")
    if not isinstance(version, str) or not version.strip() or type(protocol) is not int:
        _said[whose] = f"{SURFACE['copilot']['label']} did not say its version; running the old way"
        return client.talker()
    label, version = SURFACE["copilot"]["label"], version.strip()
    if protocol in PROTOCOLS:
        if protocol != PROTOCOL:
            _said[whose] = f"{label} {version} is too old for its own check: {NOT_NATIVE}"
        elif measured("copilot", version):
            _said.pop(whose, None)
        else:
            _said[whose] = f"{label} {version} not measured with KOLONİ"
        return client
    _said[whose] = (
        f"{label} {version} "
        + (
            "is newer than KOLONİ knows"
            if protocol > max(PROTOCOLS)
            else "speaks a protocol KOLONİ does not know"
        )
        + "; running the old way"
    )
    return client.talker()


async def _shakes(client) -> bool:
    """Whether the CLI answers its protocol's first request (`handshake`). TimeoutError where it
    is slow or says too much first (`_answer`): no for this run, not kept."""
    return await handshake(client) is not None


async def handshake(client) -> dict | None:
    """What the CLI answers its protocol's first request - Codex's result, Claude Code's control
    response's own `response` - or None where it does not answer it as its run goes on from.
    It is started with its run's line in an empty folder (no project of anyone's, so none of a
    project's hooks) and ended after. The answer can say whose account it is: a caller keeps only
    what it needs of it (`own_models`: its models' rows). Raises TimeoutError past `SECONDS`, from
    before its start (as `own_models.codex`), or past `MAX_BYTES` (`_answer`): one started is ended
    whatever happens, however many cancels come (`to_its_end`)."""
    workdir = Path(tempfile.mkdtemp(prefix="koloni-cli-"))
    starting: asyncio.Future | None = None
    drained: asyncio.Future | None = None
    try:
        async with asyncio.timeout(SECONDS):
            command, shim = client._command()
            # (Claude Code's line names KOLONİ's bridge with no bridge.json yet: the bridge exits
            # at once, `mcp_bridge.where`, and its server is only missing.)
            arguments = await asyncio.to_thread(
                client._native_arguments, workdir, workdir / "bridge.json"
            )
            starting = asyncio.ensure_future(
                client._start([*command, *arguments], shim, workdir, client._native_env(workdir))
            )
            process, _job = await asyncio.shield(starting)
            stdin, stdout, errors = process.stdin, process.stdout, process.stderr
            assert stdin is not None and stdout is not None and errors is not None  # all piped
            drained = asyncio.ensure_future(_unheard(errors))
            body = json.dumps(FIRST[client.command]).encode("utf-8")
            with contextlib.suppress(BrokenPipeError, ConnectionResetError):
                stdin.write(body + b"\n")
                await stdin.drain()
            return await _answer(client.command, stdout)
    finally:
        await to_its_end(ended(client, starting, drained, workdir))


async def asked[T](
    client,
    talk: Callable[[asyncio.StreamWriter, asyncio.StreamReader], Awaitable[T]],
    timeout: float,
) -> T:
    """What `talk` reads of a CLI started with `client`'s own line, in an empty folder, to be asked
    what is left of its plan. TimeoutError when all of it - its line being built and its start
    included - takes longer than `timeout`; then, as on every other path, it is ended before this
    returns (`_end`: a few seconds at most). ModelUnavailable when it cannot be started or ends."""
    workdir = Path(tempfile.mkdtemp(prefix="koloni-limits-"))
    starting: asyncio.Future | None = None
    complaints: asyncio.Future | None = None
    try:
        async with asyncio.timeout(timeout):
            command, shim = client._command()
            arguments = await asyncio.to_thread(client._arguments, workdir)

            # Not given up half-way: a CLI that was started is one that is ended below.
            async def start() -> tuple:
                return await client._start([*command, *arguments], shim, workdir)

            starting = asyncio.ensure_future(start())
            try:
                process, _job = await asyncio.shield(starting)
            except OSError as exc:
                raise OwnStop(
                    f"{client.label} could not be started: {exc.strerror or exc}"
                ) from None
            stdin, stdout, errors = process.stdin, process.stdout, process.stderr
            assert stdin is not None and stdout is not None and errors is not None  # piped
            complaints = asyncio.ensure_future(_unheard(errors))
            return await talk(stdin, stdout)
    except (BrokenPipeError, ConnectionResetError, ValueError):
        raise ModelUnavailable(
            f"{client.label} ended without saying what is left of its plan"
        ) from None
    finally:
        # On every path, however many cancels come: the CLI and anything it started end here.
        await to_its_end(ended(client, starting, complaints, workdir))


async def ended(client, starting: asyncio.Future | None, reader: asyncio.Future | None, workdir):
    """A CLI started for one ask (`handshake`, `own_models.codex`) ended once its start is done, its
    error output's reader stopped and its folder gone."""
    if starting is not None:
        with contextlib.suppress(Exception):
            await client._end(*await starting)
    if reader is not None:
        reader.cancel()
        with contextlib.suppress(BaseException):
            await asyncio.wait({reader}, timeout=2)
    shutil.rmtree(workdir, ignore_errors=True)


async def _unheard(errors: asyncio.StreamReader) -> None:
    """Its error output read as it comes, none kept: so that it cannot fill up."""
    while await errors.read(2**16):
        pass


async def _answer(command: str, stdout: asyncio.StreamReader) -> dict | None:
    """The CLI's answer to the first request where it is the one its run goes on from, else None.
    For Codex that is a response with id 1 that holds a result; for Claude Code a control response
    to request "init" with subtype success and `hooks_applied` true. None if the output ends
    first; TimeoutError if it says more than `MAX_BYTES` without it - as a slow start, not a no
    kept for its version (`checked`)."""
    read = 0
    async for raw in stdout:
        read += len(raw)
        if read > MAX_BYTES:
            raise TimeoutError(f"said more than {MAX_BYTES} bytes before its answer")
        try:
            told = _dict(json.loads(raw))
        except ValueError:
            continue
        if command == "codex" and told.get("id") == 1 and "method" not in told:
            return _dict(told["result"]) if "result" in told else None
        response = _dict(told.get("response"))
        if told.get("type") == "control_response" and response.get("request_id") == "init":
            said = _dict(response.get("response"))
            ok = response.get("subtype") == "success" and said.get("hooks_applied") is True
            return said if ok else None
    return None
