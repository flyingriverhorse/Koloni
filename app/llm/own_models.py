"""The models Codex and Claude Code list themselves, read with no model turn, as the Models page
shows them (`app.api.providers.availability`).

Codex: its app server's `model/list` after `initialize`, started as its plan is read
(`limits._AppServer`: the user's own MCP servers and skills off). Claude Code: the `models` of its
answer to the `initialize` control request a native run starts with (`cli_surface.handshake`), and
no user message. Measured on 10 Dec 2026 (`scripts/measure_cli_models.py`; Codex 0.172.0: 8 models,
each with `id`, `description`, `hidden`, `supportedReasoningEfforts`; Claude Code 2.1.341: 16, each
with `value`, `resolvedModel`, `description`, `supportedEffortLevels`, the older ones `overflow`).
Both answered signed out too, with another list: a list is read only for a CLI its own status says
is signed in, and kept by that sign-in.

A list is kept per provider (`_kept`), under the key `(executable, sign-in folder, signed in,
plan, the executable's file time and size)`: read again when that key changes (a CLI that updated
itself too), or on the page's Check (`again`); dropped when the CLI is not signed in. One that could
not be read is kept as none for `FAILED_HOLD`, so it is not asked again each time the page opens.
Of an answer only each model's row is kept (`_rows`): never its account.
Codex's list is read with each model's context window from its own catalogue (`codex_windows`),
kept beside the rows and shown on the Models page alone (`window`).
A vendor's description is data from a CLI: one printable line, cut at `MAX_NOTE`, and said in the
team guide as that CLI's list's (`app.teams.team.describe`).
shortcut: kept in memory: after a restart the team guide has the catalogue's notes until the Models
page reads the list again; keep it on the provider's row if that is ever felt.
"""

import asyncio
import contextlib
import json
import logging
import os
import tempfile
import time
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from app.db.models import Provider
from app.executors.host import find_cli
from app.llm import cli_surface
from app.llm.limits import MAX_BYTES, _AppServer
from app.llm.model_cli import CodexCliClient, _dict, codex_model
from app.llm.model_client import EFFORTS, ModelUnavailable
from app.llm.model_native import ClaudeNativeClient
from app.stops import to_its_end

log = logging.getLogger(__name__)

KINDS = ("codex_cli", "claude_cli")
# Where a row's note and levels came from, as the page and the team guide say it.
LABELS = {"codex_cli": "Codex's own list", "claude_cli": "Claude Code's own list"}
SECONDS = 40.0  # a list, from before it is started to its answer (the script's limit a request)
WINDOW_SECONDS = 15.0  # Codex's catalogue (`codex_windows`), after its list
# A window past this is no model's (the largest measured: 1,050,000): unknown, not shown as a number
# the page cannot hold.
MAX_WINDOW = 100_000_000
FAILED_HOLD = 300.0  # seconds one that could not be read is kept as none before it is asked again
PAGES = 5  # pages of Codex's list followed (`nextCursor`)
MOST = 60  # rows kept of one list
MAX_NAME = 200  # (`app.llm.providers.MAX_MODEL_NAME`)
MAX_NOTE = 160
# Claude Code's row for "no model named": the provider's own default, not a model to offer.
NO_MODEL = "default"


@dataclass
class Kept:
    key: tuple
    rows: list[dict] | None  # None: it could not be read under this key
    read_on: str  # the day it was read, ISO
    stamp: float  # when, monotonic: a client built before it is built again (`Providers.client`)
    # {model: (its context window, the % of it the CLI uses or None)}: Codex's own catalogue's
    windows: dict[str, tuple[int, int | None]] = field(default_factory=dict)
    default: str | None = None  # the model the CLI marks as its own default (`_marked`)


_kept: dict[str, Kept] = {}
_locks: dict[str, asyncio.Lock] = {}


def _line(value: object, most: int) -> str | None:
    """One printable line of at most `most` characters - what does not print made a space, spaces
    evened - or None for anything else or nothing."""
    if not isinstance(value, str):
        return None
    text = " ".join("".join(c if c.isprintable() else " " for c in value).split())
    return (text if len(text) <= most else text[: most - 1].rstrip() + "…") or None


def _name(value: object) -> str | None:
    """A model's name as `--model` takes it: one printable word, not starting with "-"."""
    ok = isinstance(value, str) and 0 < len(value) <= MAX_NAME and value.isprintable()
    return value if ok and " " not in value and not value.startswith("-") else None


def _levels(said: object) -> list[str] | None:
    """The levels a model takes, as KOLONİ names them, in its order; None where none are said, or
    none it says is a word KOLONİ knows (the catalogue's levels then apply).
    Neither CLI has words of its own for a level (`effort_words`), and neither catalogue sends Off.
    shortcut: Codex's level words past `medium` are not in the measurement (each row was cut at
    400 characters); a word KOLONİ does not know is left out: read them whole when next measured.
    """
    if not isinstance(said, list):
        return None
    named = {_dict(one).get("reasoningEffort") if isinstance(one, dict) else one for one in said}
    return [level for level in EFFORTS if level in named] or None


def _rows(kind: str, listed: object) -> list[dict]:
    """A list's models as KOLONİ keeps them: {name, resolved, note, efforts, hidden}.
    `resolved`: the model an alias runs today (Claude Code's `resolvedModel`), None where it is the
    name itself; `hidden`: one the CLI keeps out of its own picker (Codex's `hidden`, Claude Code's
    `overflow`)."""
    rows: dict[str, dict] = {}
    for told in (listed if isinstance(listed, list) else [])[: MOST * 2]:
        told = _dict(told)
        codex = kind == "codex_cli"
        name = _name(told.get("id" if codex else "value"))
        if name is None or name == NO_MODEL and not codex or name in rows:
            continue
        resolved = None if codex else _name(told.get("resolvedModel"))
        rows[name] = {
            "name": name,
            "resolved": resolved if resolved != name else None,
            "note": _line(told.get("description"), MAX_NOTE),
            "efforts": _levels(
                told.get("supportedReasoningEfforts" if codex else "supportedEffortLevels")
            ),
            "hidden": told.get("hidden" if codex else "overflow") is True,
        }
    return list(rows.values())[:MOST]


def _marked(kind: str, listed: object) -> str | None:
    """The model a list marks as the CLI's own default - what runs where none is named: Codex's
    `isDefault`, what Claude Code's `default` row runs (`resolvedModel`). None where none is."""
    for told in listed if isinstance(listed, list) else []:
        told = _dict(told)
        if kind == "codex_cli" and told.get("isDefault") is True:
            return _name(told.get("id"))
        if kind == "claude_cli" and told.get("value") == NO_MODEL:
            return _name(told.get("resolvedModel"))
    return None


async def _codex_list(stdin: asyncio.StreamWriter, stdout: asyncio.StreamReader) -> list:
    """For `codex`: Codex greeted and asked `model/list`, its pages followed; its models."""
    read = 0

    async def ask(message: dict) -> None:
        stdin.write((json.dumps({"jsonrpc": "2.0", **message}) + "\n").encode())
        await stdin.drain()

    async def answer(to: int) -> dict:
        nonlocal read
        while raw := await stdout.readline():  # (its notifications come in between)
            read += len(raw)
            if read > MAX_BYTES:
                raise ModelUnavailable("Codex said too much without listing its models")
            with contextlib.suppress(ValueError):
                told = _dict(json.loads(raw))
                if told.get("id") == to and "method" not in told:  # (not a request of its own)
                    if "result" not in told:
                        raise ModelUnavailable("Codex would not list its models")
                    return _dict(told["result"])
        raise ModelUnavailable("Codex ended without listing its models")

    await ask({"id": 1, "method": "initialize", "params": cli_surface.FIRST["codex"]["params"]})
    await answer(1)
    await ask({"method": "initialized"})
    models: list = []
    cursor = None
    for number in range(2, 2 + PAGES):
        await ask(
            {"id": number, "method": "model/list", "params": {"cursor": cursor} if cursor else {}}
        )
        result = await answer(number)
        if not isinstance(result.get("data"), list):
            raise ModelUnavailable("Codex's answer held no list of models")
        models += result["data"]
        cursor = result.get("nextCursor")
        if not (isinstance(cursor, str) and cursor) or len(models) >= MOST:
            break
    return models


def _windows(printed: str) -> dict[str, tuple[int, int | None]]:
    """Each model's context window in what `codex debug models` printed: {slug: (`context_window`,
    `effective_context_window_percent` or None)}; {} for anything but its JSON."""
    try:
        told = _dict(json.loads(printed))
    except ValueError:
        return {}
    windows: dict[str, tuple[int, int | None]] = {}
    models = told.get("models")
    for model in models if isinstance(models, list) else []:
        model = _dict(model)
        name, size, part = (
            _name(model.get("slug")),
            model.get("context_window"),
            model.get("effective_context_window_percent"),
        )
        sane = type(size) is int and 0 < size <= MAX_WINDOW
        if name and sane and len(windows) < MOST * 2:
            windows[name] = (size, part if type(part) is int and 0 < part <= 100 else None)
    return windows


async def codex_windows(
    executable: str | None, home: Path | None, **more
) -> dict[str, tuple[int, int | None]]:
    """Each model's context window as Codex's own catalogue says it (`codex debug models`, no
    model called; measured 15 Dec 2026, codex-cli 0.172.0: each model's `slug`, `context_window`,
    `effective_context_window_percent`, no largest output), started as its sign-in status is
    (`run_status`: its home, its environment). {} where it cannot be read - an older Codex without
    the command, other output, past WINDOW_SECONDS: the page then has models.dev's.
    shortcut: the live form, which may refresh the catalogue over the network (`--bundled` would
    not, and would lag behind the account's models); not measured offline - take `--bundled`
    if it is seen to hang there.
    shortcut: an older Codex without `debug models` is taken to end at once with a usage error
    (not measured on an old version; one that waited would cost WINDOW_SECONDS once per list read):
    ask its `--version` first if one is seen to wait."""
    try:
        client = CodexCliClient(executable, home=home, **more)
        code, printed, _ = await client.run_status(["debug", "models"], WINDOW_SECONDS)
        return _windows(printed) if code == 0 else {}
    except Exception:  # (not found, too old, too slow, too deep: models.dev's stands)
        log.info("Codex did not say its models' windows", exc_info=True)
        return {}


async def codex(
    executable: str | None, home: Path | None, **more
) -> tuple[list, dict[str, tuple[int, int | None]]]:
    """What `codex app-server` lists (`_codex_models`), and the windows of its own catalogue
    (`codex_windows`), read once the list is.
    shortcut: a list that cannot be read takes its windows with it (both are kept or neither);
    read them apart if a Codex is seen to give one and not the other."""
    listed = await _codex_models(executable, home, **more)
    return listed, await codex_windows(executable, home, **more)


async def _codex_models(executable: str | None, home: Path | None, **more) -> list:
    """What `codex app-server` lists (`model/list`): started and ended as its plan is read
    (`limits.app_server`, whose start this follows). TimeoutError past SECONDS; ModelUnavailable
    where it cannot be started or says no."""
    client = _AppServer(executable, home=home, **more)
    workdir = Path(tempfile.mkdtemp(prefix="koloni-models-"))
    starting: asyncio.Future | None = None
    complaints: asyncio.Future | None = None
    try:
        async with asyncio.timeout(SECONDS):
            command, shim = client._command()
            arguments = await asyncio.to_thread(client._arguments, workdir)

            async def start() -> tuple:
                return await client._start([*command, *arguments], shim, workdir)

            starting = asyncio.ensure_future(start())  # (one started is one ended below)
            try:
                process, _job = await asyncio.shield(starting)
            except OSError as exc:
                raise ModelUnavailable(
                    f"Codex could not be started: {exc.strerror or exc}"
                ) from None
            stdin, stdout, errors = process.stdin, process.stdout, process.stderr
            assert stdin is not None and stdout is not None and errors is not None  # piped

            async def unheard() -> None:
                while await errors.read(2**16):  # (read so that it cannot fill up; none kept)
                    pass

            complaints = asyncio.ensure_future(unheard())
            return await _codex_list(stdin, stdout)
    except (BrokenPipeError, ConnectionResetError):
        raise ModelUnavailable("Codex ended without listing its models") from None
    finally:
        await to_its_end(cli_surface.ended(client, starting, complaints, workdir))


async def claude(executable: str | None, home: Path | None, **more) -> list:
    """The `models` of Claude Code's answer to `initialize`, started as a native run is and sent
    nothing else (`cli_surface.handshake`). TimeoutError past its SECONDS; ModelUnavailable where it
    does not answer as a run goes on from."""
    said = await cli_surface.handshake(ClaudeNativeClient(executable, home=home, **more))
    if said is None:
        raise ModelUnavailable("Claude Code did not answer its first request")
    return said.get("models") or []


READERS = {"codex_cli": codex, "claude_cli": claude}


def _on_disk(provider: Provider) -> tuple[int, int] | None:
    """The CLI's executable as it is on disk now (its file time and size), found as its client
    finds it: one that updated itself is asked its list again, with no version call. None where it
    is not found.
    shortcut: of a batch shim (npm's `claude.cmd`) only the shim is read, which an update of its
    package may leave as it was: Check reads the list again; read the package's file if missed."""
    found = find_cli(provider.executable or cli_surface.KINDS[provider.kind])
    try:
        told = os.stat(found) if found else None
    except OSError:
        return None
    return (told.st_mtime_ns, told.st_size) if told else None


async def read(
    provider: Provider, home: Path | None, signed_in: bool | None, plan: str | None, again: bool
) -> Kept | None:
    """The provider's list, read where its key changed or `again`, else as kept; None for a provider
    that does not list (another kind, or on a model server of the user's) or one not signed in.
    Never raises: what cannot be read is no list, and the page says what it said before."""
    if provider.kind not in KINDS or provider.base_url or signed_in is not True:
        _kept.pop(provider.id, None)  # (signed out, or another account's next: not this list)
        return None
    key = (provider.executable or "", str(home or ""), signed_in, plan, _on_disk(provider))
    async with _locks.setdefault(provider.id, asyncio.Lock()):  # (two looks start one CLI)
        kept = _kept.get(provider.id)
        failed_long_ago = kept and not kept.rows and time.monotonic() - kept.stamp > FAILED_HOLD
        if kept is None or kept.key != key or again or failed_long_ago:
            windows: dict = {}
            default = None
            try:
                listed = await READERS[provider.kind](provider.executable, home)
                listed, windows = listed if isinstance(listed, tuple) else (listed, {})
                rows, default = _rows(provider.kind, listed), _marked(provider.kind, listed)
                if provider.kind == "codex_cli":  # (its settings file's model runs before it)
                    # shortcut: with a profile there, which may name another, the marked one is
                    # said; read the profile if a name is ever seen wrong.
                    default = codex_model({"CODEX_HOME": str(home)} if home else None) or default
            except Exception:  # (not found, too old, says something else: today's sentence)
                log.info("%s did not list its models", LABELS[provider.kind], exc_info=True)
                rows = []
            today = date.today().isoformat()
            kept = Kept(key, rows or None, today, time.monotonic(), windows, default)
            _kept[provider.id] = kept
    return kept if kept.rows else None


def cached(provider: Provider) -> Kept | None:
    """The list last read for a provider, with none started; None where there is none."""
    kept = _kept.get(provider.id) if provider.kind in KINDS and not provider.base_url else None
    return kept if kept and kept.rows else None


def default_of(provider: Provider) -> str | None:
    """The model the CLI marks as its own default, in the list last read; None where unknown."""
    kept = cached(provider)
    return kept.default if kept else None


def names(provider: Provider, everything: bool = True) -> list[str] | None:
    """The names a kept list offers: each row's, and the model an alias runs today; without
    `everything` only the rows the CLI shows in its own picker (a fill's), no alias's model."""
    kept = cached(provider)
    if kept is None or kept.rows is None:
        return None
    if not everything:
        return [row["name"] for row in kept.rows if not row["hidden"]]
    return list(dict.fromkeys(n for row in kept.rows for n in (row["name"], row["resolved"]) if n))


def row_of(provider: Provider, name: str | None) -> dict | None:
    """A kept list's row for a model, by its name or the model its alias runs; None if none."""
    kept = cached(provider)
    rows = kept.rows or [] if kept else []
    return next((r for r in rows if r["name"] == name), None) or next(
        (r for r in rows if name and r["resolved"] == name), None
    )


def facts(provider: Provider, name: str) -> dict:
    """What the page shows beside a model of a kept list (`ModelState`): the model its alias
    runs, whether the CLI keeps it out of its picker, its description, and where and when that was
    read."""
    row, kept = row_of(provider, name), cached(provider)
    if row is None or kept is None:
        return {}
    return {
        "resolved": row["resolved"] if row["name"] == name else None,
        "hidden": row["hidden"] if row["name"] == name else False,
        "note": row["note"],
        "source": LABELS[provider.kind],
        "read_on": kept.read_on,
    }


def described(provider: Provider, name: str) -> tuple[str, str, str] | None:
    """A kept list's description of a model for the team guide: (its words, the day read, which
    list); None where it says none."""
    row, kept = row_of(provider, name), cached(provider)
    if row is None or kept is None or not row["note"]:
        return None
    return row["note"], kept.read_on, LABELS[provider.kind]


def levels(provider: Provider, name: str | None) -> list[str] | None:
    """The levels a kept list says a model takes; None where it says none (the catalogue's)."""
    row = row_of(provider, name)
    return None if row is None else row["efforts"]


def window(provider: Provider, name: str | None) -> tuple[int, str] | None:
    """A model's context window as its CLI's own catalogue says it, and that said in words; None
    where it says none. For the Models page alone (`app.api.providers.model_facts`): a run's
    summaries keep the catalogue's (`context_mixin._catalogued_window`)."""
    kept = cached(provider)
    said = kept.windows.get(name) if kept and name else None
    if said is None:
        return None
    size, part = said
    return size, "from Codex itself" + (f"; Codex uses {part} % of it" if part else "")


def stamp(provider: Provider) -> float | None:
    """When the provider's list was last read (a client is built again after it), or None."""
    kept = cached(provider)
    return kept.stamp if kept else None
