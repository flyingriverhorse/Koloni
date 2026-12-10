"""Measure whether Codex and Claude Code say their models without a model turn.

On the Models page a Copilot or agy provider says beside each model whether it can be used now:
those CLIs list their models. For Codex and Claude Code KOLONİ asks nothing. This script asks each,
as KOLONİ starts it, every way the CLI itself names, and never sends a prompt: no model turn, no
cost.

Codex: `codex --version`, `--help` and each subcommand's `--help` (and the subcommands of
`app-server` and of any subcommand named for models); then the app server's own JSON schema
(`app-server generate-json-schema`, where its help names it, as `scripts/cli-surface.ps1` makes it)
gives the method names. One app server is started as KOLONİ starts it to read its plan
(`app.llm.limits._AppServer`: the user's own MCP servers and skills off), greeted (`initialize`,
`initialized`) and asked each method of the schema with "model" in its name that lists or reads,
then `model/list`, `models/list`, `listModels`, and `account/read` where the schema names it.
Claude Code: the same version and help; then it is started as KOLONİ starts a native run
(`ClaudeNativeClient`'s line, `cli_surface.FIRST`'s `initialize` control request, as
`cli_surface._shakes` does), and what it says unasked for a few seconds after is kept too (a
`system` event). No user message is ever sent: `send` refuses anything but those requests. Where a
list came, the same start is made once more with an empty sign-in folder of its own (`home`:
CODEX_HOME / CLAUDE_CONFIG_DIR), to see whether the list needs a signed-in account.

  python scripts/measure_cli_models.py --out models.json
  python scripts/measure_cli_models.py --kind codex_cli --out codex-models.json
  python scripts/measure_cli_models.py --dry-run

Everything runs in a temporary folder of its own; the script itself reads nothing under ~/.claude,
~/.codex, ~/.copilot or ~/.gemini (KOLONİ's Codex start reads Codex's config.toml for the names of
the user's MCP servers and lists their skills, to switch them off: their names are counted, never
printed). Neither CLI is given a no-update flag: KOLONİ passes one to Copilot alone. Each request
waits at most `--timeout` seconds (a help at most HELP_SECONDS), a kind at most `--budget` in all;
every process started is ended (its job or group, then itself) before the script goes on. Emails,
tokens, keys and account, organisation and user ids are masked in what is printed and written
(`masked`); of an answer only its keys and its model entries are kept.
"""

import argparse
import asyncio
import contextlib
import io
import itertools
import json
import re
import shutil
import sys
import tempfile
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.llm.cli_surface import FIRST  # noqa: E402
from app.llm.limits import _AppServer  # noqa: E402
from app.llm.model_cli import SKILL_OFF, CliStepClient, _dict  # noqa: E402
from app.llm.model_client import ModelUnavailable  # noqa: E402
from app.llm.model_native import ClaudeNativeClient  # noqa: E402

KINDS = {"codex_cli": "Codex", "claude_cli": "Claude Code"}
COMMANDS = {"codex_cli": "codex", "claude_cli": "claude"}
FALLBACKS = ("model/list", "models/list", "listModels")
CODEX_INIT = {"clientInfo": {"name": "koloni", "version": "0"}}
HELP_SECONDS = 15.0  # a --help or --version answers at once
GRACE = 3.0  # how long Claude Code is listened to, unasked, after its `initialize`
MAX_SUBS = 30  # subcommands whose --help is read, a level
MAX_BYTES = 2**22  # of all one start says
PAGES = 5  # pages of one list followed (`nextCursor`)
ENTRIES = 200  # model entries kept of one answer
# Subcommands whose --help is not even asked: they install or update the CLI.
NOT_ASKED = frozenset({"update", "upgrade", "install", "uninstall", "migrate-installer"})
HOMES = (".claude", ".codex", ".copilot", ".gemini")
METHOD = re.compile(r'"([a-z][A-Za-z]*(?:/[A-Za-z]+)+)"')
# (Not a bare "login": an unknown method's error can list `account/login/start` among the rest.)
SIGN_IN = re.compile(
    r"(?i)not (?:signed|logged) in|please (?:sign|log) ?in|unauthori[sz]ed|\b401\b"
    r"|authentication (?:required|failed)|no credentials"
)

# --- masking: one choke point (`masked`) before anything is printed or written ---------------

# A key whose value is masked: an account's, organisation's or user's (anything but a bool or
# null), a secret's (a string: `maxTokens: 8192` is no secret).
ACCOUNTISH = re.compile(
    r"(?i)e-?mail|uuid|^(?:org|organi[sz]ation)$"
    r"|(?:account|org|organi[sz]ation|user|session)_?(?:id|uuid|name)"
)
SECRETISH = re.compile(r"(?i)token|secret|password|api_?key")
SECRETS = [
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "<email>"),
    (re.compile(r"\b(?:sk|pk|rk)-[\w-]{12,}|\bgh[pousr]_\w{20,}|\bgithub_pat_\w{20,}"), "***"),
    (
        re.compile(r"\beyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]*|\bxox[abp]-[\w-]{10,}|\bAIza[\w-]{20,}"),
        "***",
    ),
    (re.compile(r"\b(?:org|user|acct)-[A-Za-z0-9]{8,}"), "<id>"),
    (re.compile(r"(?i)\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b"), "<id>"),
    (re.compile(r"(?i)\b[0-9a-f]{32,}\b"), "<id>"),
]


def _home_paths() -> re.Pattern:
    home = Path.home()
    spellings = {str(home), home.as_posix(), str(home).replace("\\", "\\\\")}
    return re.compile("|".join(map(re.escape, sorted(spellings, key=len, reverse=True))), re.I)


def masked(value: object, home: re.Pattern | None = None) -> Any:
    """`value` with every email, token, key, account / organisation / user id and the user's home
    folder (as `~`) masked: by its key where it has one (`ACCOUNTISH`, `SECRETISH`), by its shape
    in any string."""
    home = home or _home_paths()
    if isinstance(value, dict):
        return {
            masked(k, home): "***" if _hidden(str(k), v) else masked(v, home)
            for k, v in value.items()
        }
    if isinstance(value, list | tuple):
        return [masked(one, home) for one in value]
    if not isinstance(value, str):
        return value
    for pattern, instead in SECRETS:
        value = pattern.sub(instead, value)
    return home.sub("~", value)


def _hidden(key: str, value: object) -> bool:
    if value is None or isinstance(value, bool):
        return False
    return bool(ACCOUNTISH.search(key)) or (
        bool(SECRETISH.search(key)) and not isinstance(value, int | float)
    )


# --- what is kept of an answer -----------------------------------------------------------------


def shape(value: object) -> object:
    """An answer's keys, never its values: a bool or null as it is, a dict its keys, a list its
    length, anything else its type."""
    if not isinstance(value, dict):
        return type(value).__name__
    return {
        k: v
        if v is None or isinstance(v, bool)
        else sorted(v)
        if isinstance(v, dict)
        else f"list of {len(v)}"
        if isinstance(v, list)
        else type(v).__name__
        for k, v in value.items()
    }


def _trim(value: object, depth: int = 3) -> object:
    """A model entry's value, kept short: strings cut, lists and dicts a few levels deep."""
    if isinstance(value, str):
        return value[:200]
    if isinstance(value, dict):
        return {k: _trim(v, depth - 1) for k, v in value.items()} if depth else "{…}"
    if isinstance(value, list):
        return [_trim(v, depth - 1) for v in value[:16]] if depth else "[…]"
    return value


def listed(answer: object) -> list | None:
    """The model entries of an answer: itself if a list, else its first list under a key that
    names models (or `data`); None where there is none."""
    if isinstance(answer, list):
        return [_trim(one) for one in answer[:ENTRIES]]
    for key, value in _dict(answer).items():
        if isinstance(value, list) and ("model" in key.lower() or key == "data"):
            return [_trim(one) for one in value[:ENTRIES]]
    return None


def name_of(entry: object) -> str:
    """How a model entry names its model."""
    found = _dict(entry)
    for key in ("id", "slug", "model", "value", "name", "displayName"):
        if isinstance(found.get(key), str):
            return found[key]
    return entry if isinstance(entry, str) else json.dumps(entry)[:40]


# --- what is sent: only these --------------------------------------------------------------------


def askable(method: str) -> bool:
    """Whether a JSON-RPC method may be sent to Codex: its greeting, or one that lists or reads -
    never one that starts a thread or a turn, sets, writes or signs in."""
    if method in ("initialize", "initialized"):
        return True
    if method.startswith(("thread/", "turn/")):
        return False
    return bool(re.fullmatch(r"(?:[A-Za-z]+/)*(?:list|read)|list[A-Z]\w*", method))


def checked(message: dict) -> dict:
    """`message` if it may be sent (`askable`; Claude Code: its `initialize` control request alone),
    else ValueError: no user message, turn or setting is ever sent."""
    if "method" in message:
        if askable(str(message["method"])):
            return message
    elif (
        message.get("type") == "control_request"
        and _dict(message.get("request")).get("subtype") == "initialize"
    ):
        return message
    raise ValueError(f"not sent: {json.dumps(message)[:120]}")


async def send(stdin: asyncio.StreamWriter, message: dict) -> None:
    stdin.write((json.dumps(checked(message)) + "\n").encode("utf-8"))
    await stdin.drain()


class Lines:
    """A started CLI's output, one JSON line at a time; what came that was not waited for is
    summed up in `heard` (its method or type, its keys, any model it names)."""

    def __init__(self, stdout: asyncio.StreamReader) -> None:
        self._stdout, self._read = stdout, 0
        self.heard: list[dict] = []

    async def until(self, wanted: Callable[[dict], bool], seconds: float) -> dict:
        async with asyncio.timeout(seconds):
            while raw := await self._stdout.readline():
                self._read += len(raw)
                if self._read > MAX_BYTES:
                    raise ModelUnavailable("it said too much")
                try:
                    told = json.loads(raw)
                except ValueError:
                    continue
                if not isinstance(told, dict):
                    continue
                if wanted(told):
                    return told
                name = told.get("method") or "/".join(
                    str(told[k]) for k in ("type", "subtype") if k in told
                )
                said = {"name": name, "keys": sorted(told)}
                if not str(name).startswith("account/"):  # (whose account it is: not kept)
                    said |= {
                        k: v for k, v in told.items() if "model" in k.lower() and isinstance(v, str)
                    }
                    if (models := listed(told)) is not None:
                        said["models"] = models
                self.heard.append(said)
        raise ModelUnavailable("it ended first")


# --- one start of a CLI, ended on every path -----------------------------------------------------


async def started(
    client: CliStepClient,
    arguments: Callable[[Path], list[str]],
    extra_env: Callable[[Path], dict[str, str]],
    talk: Callable[[asyncio.StreamWriter, Lines], Awaitable[None]],
    report: dict,
) -> None:
    """Start `client` with `arguments` in a folder of its own, `talk` to it, and end it (with
    anything it started) whatever happens. Its argv goes in `report["started"]`, the end of what
    it wrote on stderr in `report["stderr_tail"]`."""
    workdir = Path(tempfile.mkdtemp(prefix="koloni-models-"))
    command, shim = client._command()
    argv = [*command, *await asyncio.to_thread(arguments, workdir)]
    report["started"] = shown_argv(argv)
    tail = bytearray()
    starting = asyncio.ensure_future(client._start(argv, shim, workdir, extra_env(workdir)))
    complaints = None
    try:
        process, _job = await asyncio.shield(starting)
        stdin, stdout, errors = process.stdin, process.stdout, process.stderr
        assert stdin is not None and stdout is not None and errors is not None  # all piped

        async def unheard() -> None:
            while chunk := await errors.read(2**16):
                tail.extend(chunk)
                del tail[:-2048]

        complaints = asyncio.ensure_future(unheard())
        try:
            await talk(stdin, Lines(stdout))
        finally:
            with contextlib.suppress(Exception):
                stdin.close()
    finally:
        with contextlib.suppress(Exception):
            await client._end(*await starting)
        if complaints is not None:
            complaints.cancel()
            with contextlib.suppress(BaseException):
                await asyncio.wait({complaints}, timeout=2)
        report["stderr_tail"] = tail.decode("utf-8", errors="replace")[-1000:]


def shown_argv(argv: list[str]) -> list[str]:
    """A CLI's argv as it is shown: the user's own MCP servers and skills Codex is started without
    counted, not named."""
    shown, servers, at = [], 0, 0
    while at < len(argv):
        one, after = argv[at], argv[at + 1] if at + 1 < len(argv) else ""
        if one == "-c" and re.fullmatch(r"mcp_servers\.[\w-]+\.enabled=false", after):
            servers, at = servers + 1, at + 2
            continue
        if one == "-c" and after.startswith("skills.config="):
            shown += ["-c", f"skills.config=<{len(SKILL_OFF.findall(after))} of your skills off>"]
            at += 2
            continue
        shown.append(one)
        at += 1
    if servers:
        shown[1:1] = ["-c", f"mcp_servers.<{servers} of yours>.enabled=false"]
    return shown


# --- version and help ----------------------------------------------------------------------------


def subcommands(text: str) -> list[str]:
    """The subcommands a help names in its Commands block (clap's and commander's: two spaces in);
    not `help`."""
    found, inside = [], False
    for line in text.splitlines():
        if re.fullmatch(r"(?i)\s*(?:sub)?commands:\s*", line):
            inside = True
        elif inside and (one := re.match(r"  ([a-z][\w-]*)(?=[\s|\[<,]|$)", line)):
            if one[1] != "help":
                found.append(one[1])
        elif inside and line.strip() and not line.startswith(" "):
            inside = False
    return list(dict.fromkeys(found))


async def status(client: CliStepClient, words: list[str], seconds: float) -> tuple[dict, str]:
    """`client` run once with `words` (a --help, --version): its attempt and what it printed."""
    attempt: dict = {"request": " ".join(words)}
    try:
        code, out, err = await client.run_status(words, seconds)
    except (ModelUnavailable, OSError, TimeoutError) as exc:
        return attempt | {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:300]}, ""
    text = out if out.strip() else err
    return attempt | {"ok": code == 0, "exit": code}, text


async def helps(client: CliStepClient, seconds: float, attempts: list) -> dict[tuple, str]:
    """`--help`, each subcommand's, and those of the subcommands of `app-server` and of any
    named for models: each an attempt with the subcommands and the lines naming a model it shows.
    What each printed, by its words."""
    texts: dict[tuple, str] = {}

    async def helped(words: tuple[str, ...]) -> list[str]:
        if NOT_ASKED & set(words):
            attempts.append({"request": " ".join(words), "skipped": "it installs or updates"})
            return []
        attempt, text = await status(client, [*words, "--help"], seconds)
        texts[words] = text
        lines = [line.strip() for line in text.splitlines() if "model" in line.lower()]
        attempts.append(attempt | {"commands": subcommands(text), "model_lines": lines[:40]})
        return subcommands(text)

    for sub in (await helped(()))[:MAX_SUBS]:
        nested = await helped((sub,))
        if sub == "app-server" or "model" in sub:
            for one in nested[:MAX_SUBS]:
                await helped((sub, one))
    return texts


# --- Codex ---------------------------------------------------------------------------------------


async def codex_methods(
    client: CliStepClient, texts: dict[tuple, str], folder: Path, seconds: float, attempts: list
) -> tuple[list[str], dict | None]:
    """The methods to ask Codex, in order: those of its app server's own schema with "model" in
    their name that list or read, then FALLBACKS, then `account/read` if the schema names it. Also
    the `initialize` params that ask for its experimental methods, where the schema names them."""
    generator = min(  # (its JSON schema's before any other)
        (w[1] for w in texts if len(w) == 2 and w[0] == "app-server" and "schema" in w[1]),
        key=lambda name: "json" not in name,
        default=None,
    )
    named_by_help = generator is not None and "--out" in texts[("app-server", generator)]
    if generator is None or not named_by_help:
        # (Its help names none: the line `scripts/cli-surface.ps1` makes it with.)
        generator, helped = "generate-json-schema", "--experimental"
    else:
        helped = texts[("app-server", generator)]
    names: set[str] = set()
    experimental = None
    schema, files = folder / "codex-schema", []
    for flags in [["--experimental"], []] if "--experimental" in helped else [[]]:
        attempt, _text = await status(
            client, ["app-server", generator, *flags, "--out", str(schema)], seconds
        )
        attempts.append(attempt | {"named_by_help": named_by_help})
        if files := sorted(schema.rglob("*.json")) if schema.is_dir() else []:
            break
    for file in files:
        text = file.read_text(encoding="utf-8", errors="replace")
        names |= set(METHOD.findall(text))
        if "initialize" in file.name.lower() and "experimentalApi" in text:
            experimental = {**CODEX_INIT, "capabilities": {"experimentalApi": True}}
    named = sorted(one for one in names if "model" in one.lower())
    attempts[-1] |= {
        "schema_files": len(files),
        "methods_named": len(names),
        "model_methods": named,
        "not_sent": [one for one in named if not askable(one)],
    }
    ours = [one for one in sorted(names) if "model" in one.lower() and askable(one)]
    account = ["account/read"] if "account/read" in names else []
    return list(dict.fromkeys([*ours, *FALLBACKS, *account])), experimental


async def codex_session(
    executable: str | None,
    methods: list[str],
    seconds: float,
    report: dict,
    which,
    launcher: list[str] | None,
    home: Path | None = None,
    init: dict = CODEX_INIT,
) -> None:
    """One app server, started as KOLONİ reads Codex's plan (`limits._AppServer`), greeted and
    asked each of `methods`: each an attempt in `report["attempts"]`."""
    client = _AppServer(executable, which=which, launcher=launcher, home=home)
    attempts = report["attempts"]

    async def talk(stdin: asyncio.StreamWriter, lines: Lines) -> None:
        numbers = itertools.count(1)

        async def ask(method: str, params: dict | None) -> dict:
            number = next(numbers)
            message = {"jsonrpc": "2.0", "id": number, "method": method}
            await send(stdin, message | ({} if params is None else {"params": params}))
            return await lines.until(
                lambda told: told.get("id") == number and "method" not in told, seconds
            )

        greeted = await asked(ask, "initialize", init)
        attempts.append(greeted)
        if not greeted["ok"]:
            return
        await send(stdin, {"jsonrpc": "2.0", "method": "initialized"})
        for method in methods:
            attempts.append(await asked(ask, method, {}))
        if lines.heard:
            attempts.append({"request": "(unasked)", "ok": True, "heard": lines.heard[:40]})

    await started(client, client._arguments, lambda _w: {}, talk, report)


async def asked(ask, method: str, params: dict) -> dict:
    """One method asked (`ask`) as an attempt: its answer's keys, or its error; a list's model
    entries, its pages followed. Invalid params (-32602) is asked once more without any."""
    attempt: dict = {"request": method, "params": params}
    try:
        told = await ask(method, params)
        if _dict(told.get("error")).get("code") == -32602 and params == {}:
            attempt["params"], told = None, await ask(method, None)
        attempt["answered"] = True  # (by the CLI itself: its result or its error)
        if "result" not in told:
            return attempt | {"ok": False, "error": told.get("error")}
        result = told["result"]
        attempt |= {"ok": True, "keys": shape(result)}
        models = listed(result)
        for _page in range(PAGES - 1):
            cursor = _dict(result).get("nextCursor")
            if models is None or not isinstance(cursor, str) or not cursor:
                break
            result = _dict((await ask(method, {"cursor": cursor})).get("result"))
            models += listed(result) or []
        if models is not None:
            attempt["models"] = models
        return attempt
    except (ModelUnavailable, OSError, TimeoutError, ValueError) as exc:
        return attempt | {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:300]}


# --- Claude Code ---------------------------------------------------------------------------------


async def claude_session(
    executable: str | None,
    seconds: float,
    report: dict,
    which,
    launcher: list[str] | None,
    home: Path | None = None,
) -> None:
    """Claude Code started as a native run is (`ClaudeNativeClient`: its line, its environment),
    sent its `initialize` control request alone and listened to for GRACE seconds after."""
    client = ClaudeNativeClient(executable, which=which, launcher=launcher, home=home)
    attempts = report["attempts"]

    async def talk(stdin: asyncio.StreamWriter, lines: Lines) -> None:
        attempt: dict = {"request": "control_request initialize"}
        try:
            await send(stdin, FIRST["claude"])
            told = await lines.until(
                lambda t: (
                    t.get("type") == "control_response"
                    and _dict(t.get("response")).get("request_id") == "init"
                ),
                seconds,
            )
        except (ModelUnavailable, OSError, TimeoutError, ValueError) as exc:
            attempts.append(attempt | {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:300]})
            return
        response = _dict(told.get("response"))
        answer = response.get("response")
        attempt |= {
            "ok": response.get("subtype") == "success",
            "answered": True,
            "keys": shape(answer),
        }
        if response.get("error"):
            attempt["error"] = str(response["error"])[:300]
        if (models := listed(answer)) is not None:
            attempt["models"] = models
        attempts.append(attempt)
        with contextlib.suppress(ModelUnavailable, TimeoutError, ValueError, OSError):
            await lines.until(lambda _t: False, GRACE)
        attempts.append(
            {
                "request": f"(nothing, {GRACE:g} s)",
                "ok": True,
                "answered": bool(lines.heard),
                "heard": lines.heard[:40],
            }
            | next(({"models": one["models"]} for one in lines.heard if "models" in one), {})
        )

    await started(
        client,
        lambda workdir: client._native_arguments(workdir, workdir / "bridge.json"),
        client._native_env,
        talk,
        report,
    )


# --- one kind, the whole run ---------------------------------------------------------------------


def _models_attempt(report: dict) -> dict | None:
    return next((one for one in report["attempts"] if one.get("models")), None)


def verdict(report: dict) -> str:
    """`lists its models: yes (N models via …: …) | no | needs sign-in | not installed`."""
    if report["binary"] is None:
        return "lists its models: not installed"
    found = _models_attempt(report)
    if found:
        names = [name_of(one) for one in found["models"]]
        shown = ", ".join(names[:12]) + (", …" if len(names) > 12 else "")
        return f"lists its models: yes ({len(names)} models via {found['request']}: {shown})"
    errors = [json.dumps(one.get("error") or "") for one in report["attempts"] if "error" in one]
    if any(SIGN_IN.search(one) for one in errors):
        return "lists its models: needs sign-in"
    return "lists its models: no"


async def measure(kind: str, args: argparse.Namespace, which, launcher, folder: Path) -> dict:
    """One kind measured: its report (masked later, as a whole)."""
    codex = kind == "codex_cli"
    report: dict = {
        "kind": kind,
        "label": KINDS[kind],
        "binary": None,
        "version": None,
        "no_update_flag": "none: KOLONİ passes one to Copilot alone",
        "attempts": [],
        "needed_sign_in": "not determined",
    }
    client = (_AppServer if codex else ClaudeNativeClient)(None, which=which, launcher=launcher)
    try:
        report["binary"] = " ".join(client._command()[0])
    except ModelUnavailable:
        report["verdict"] = verdict(report)
        return report
    attempts, helping = report["attempts"], min(args.timeout, HELP_SECONDS)
    try:
        async with asyncio.timeout(args.budget):
            said, text = await status(client, ["--version"], helping)
            report["version"] = text.strip().splitlines()[0][:120] if text.strip() else None
            attempts.append(said)
            texts = await helps(client, helping, attempts)
            try:
                if codex:
                    await codex_kind(client, texts, args.timeout, report, which, launcher, folder)
                else:
                    await claude_session(None, args.timeout, report, which, launcher)
                if found := _models_attempt(report):
                    await signed_out(codex, found, args.timeout, report, which, launcher, folder)
            except (ModelUnavailable, OSError, ValueError) as exc:  # (it could not be started)
                attempts.append({"request": "(start)", "ok": False, "error": _why(exc)})
    except TimeoutError:
        attempts.append({"request": "(the rest)", "ok": False, "error": f"past {args.budget:g} s"})
    report["verdict"] = verdict(report)
    return report


def _why(exc: BaseException) -> str:
    return f"{type(exc).__name__}: {exc}"[:300]


async def codex_kind(client, texts, seconds, report, which, launcher, folder: Path) -> None:
    """Codex's methods (`codex_methods`) asked in one app server; those it refused as experimental
    asked again in another, greeted with the switch its schema names."""
    attempts = report["attempts"]
    methods, experimental = await codex_methods(client, texts, folder, seconds, attempts)
    report["asked"] = methods
    await codex_session(None, methods, seconds, report, which, launcher)
    again = [
        one["request"]
        for one in attempts
        if one.get("request") in methods and "experimental" in str(one.get("error"))
    ]
    if again and experimental:
        report["experimental_init"] = experimental  # (its sign-in check is greeted so too)
        retried: dict = {"attempts": []}
        await codex_session(None, again, seconds, retried, which, launcher, init=experimental)
        attempts += [
            one | {"request": f"{one['request']} (experimentalApi)"} for one in retried["attempts"]
        ]


async def signed_out(codex, found, seconds, report, which, launcher, folder: Path) -> None:
    """The request that listed asked again, the CLI started with an empty sign-in folder of its
    own (and Codex asked `account/read` too, where it is named: whose that start was) - what that
    showed in `report["needed_sign_in"]` (`sign_in_said`)."""
    home = Path(tempfile.mkdtemp(prefix="empty-home-", dir=folder))
    again: dict = {"attempts": []}
    method = found["request"].removesuffix(" (experimentalApi)")
    try:
        if codex:
            greeting = report.get("experimental_init") if method != found["request"] else None
            also = ["account/read"] if "account/read" in report.get("asked", []) else []
            await codex_session(
                None,
                list(dict.fromkeys([method, *also])),
                seconds,
                again,
                which,
                launcher,
                home=home,
                init=greeting or CODEX_INIT,
            )
        else:
            await claude_session(None, seconds, again, which, launcher, home=home)
    except (ModelUnavailable, OSError, ValueError) as exc:  # (it could not be started)
        again["attempts"].append({"request": "(start)", "ok": False, "error": _why(exc)})
    report["signed_out"] = again
    report["needed_sign_in"] = sign_in_said(again["attempts"], method)


def sign_in_said(attempts: list[dict], method: str) -> str:
    """What a start with an empty sign-in folder showed of `method`: "no" where it listed too (that
    folder taken to be signed out - its account's keys say), "yes" where the CLI itself answered
    with none or refused, "not determined" where it did not answer."""
    if listed_too := next((one["models"] for one in attempts if one.get("models")), None):
        return (
            f"no: with an empty sign-in folder it listed {len(listed_too)} too (if that start"
            " was signed out: see its account's keys)"
        )
    one = next((a for a in attempts if a["request"] == method), None)
    if one is None or not one.get("answered"):
        why = (one or (attempts[-1] if attempts else {})).get("error") or "it was not asked"
        return f"not determined: with an empty sign-in folder, {json.dumps(why)[:200]}"
    if one.get("ok"):
        return "yes: with an empty sign-in folder it answered with no models"
    return f"yes: with an empty sign-in folder it refused: {json.dumps(one.get('error'))[:200]}"


# --- dry run, report, command line ---------------------------------------------------------------


def dry(kind: str, which, launcher) -> dict:
    """What a run would start and send for `kind`, nothing started; Codex's line without reading
    anything of the user's (their MCP servers and skills are added at its start)."""
    codex = kind == "codex_cli"
    client = (_AppServer if codex else ClaudeNativeClient)(None, which=which, launcher=launcher)
    try:
        command = client._command()[0]
    except ModelUnavailable:
        return {"kind": kind, "binary": None, "verdict": "lists its models: not installed"}
    helps = ["--version", "--help", "<each subcommand> --help"]
    if codex:
        argv = [
            *command,
            "-c",
            "mcp_servers.<each of your own Codex MCP servers>.enabled=false",
            "-c",
            "skills.config=<each of your own skills off>",
            "app-server",
        ]
        sent = [
            *helps,
            "app-server <each of its subcommands> --help",
            "app-server <its schema subcommand> [--experimental] --out <temp>",
            "jsonrpc initialize " + json.dumps(CODEX_INIT),
            "jsonrpc initialized (a notification)",
            "jsonrpc <each method of its schema with 'model' in it that lists or reads> {}",
            *(f"jsonrpc {one} {{}}" for one in FALLBACKS),
            "jsonrpc account/read {} (where its schema names it)",
            "the method that listed (and account/read), again, with an empty CODEX_HOME",
        ]
    else:
        assert isinstance(client, ClaudeNativeClient)
        with tempfile.TemporaryDirectory(prefix="koloni-models-", ignore_cleanup_errors=True) as w:
            argv = shown_argv(
                [*command, *client._native_arguments(Path(w), Path(w) / "bridge.json")]
            )
        sent = [
            *helps,
            "control_request " + json.dumps(FIRST["claude"]["request"]),
            f"(nothing: what it says unasked for {GRACE:g} s)",
            "initialize again with an empty CLAUDE_CONFIG_DIR, where it listed",
        ]
    return {"kind": kind, "binary": " ".join(command), "argv": argv, "requests": sent}


def shown(reports: list[dict]) -> str:
    """The report as text."""
    lines: list[str] = []
    for report in reports:
        lines += [
            f"\n== {KINDS[report['kind']]} ({report['kind']}) ==",
            f"binary: {report['binary']}",
        ]
        if "requests" in report:  # (a dry run's)
            lines += [f"would start: {' '.join(report['argv'])}", "would send, in order:"]
            lines += [f"  {one}" for one in report["requests"]]
            continue
        if report["binary"] is None:
            lines.append(report["verdict"])
            continue
        lines += [
            f"version: {report['version']}",
            f"started as: {' '.join(report.get('started') or ['(not started)'])}",
            f"no-update flag: {report['no_update_flag']}",
        ]
        for one in report["attempts"]:
            lines += _attempt_lines(one)
        if report.get("stderr_tail", "").strip():
            lines.append("its stderr's end: " + report["stderr_tail"].strip()[-400:])
        for one in report.get("signed_out", {}).get("attempts", []):
            lines.append("(empty sign-in folder) " + _attempt_lines(one)[0])
        lines += [report["verdict"], f"needed sign-in: {report['needed_sign_in']}"]
    return "\n".join(lines)


def _attempt_lines(one: dict) -> list[str]:
    state = "skipped" if "skipped" in one else "ok" if one.get("ok") else "error"
    head = f"[{state}] {one['request']}"
    if "skipped" in one:
        return [f"{head}: {one['skipped']}"]
    if "error" in one:
        head += f"  error: {json.dumps(one['error'], ensure_ascii=False)[:300]}"
    if "keys" in one:
        head += f"  keys: {json.dumps(one['keys'], ensure_ascii=False)[:300]}"
    if one.get("commands"):
        head += f"  commands: {', '.join(one['commands'])}"
    if "model_methods" in one:
        head += f"  methods named: {one['methods_named']}, with 'model': {one['model_methods']}"
    lines = [head, *(f"    | {line}" for line in one.get("model_lines") or [])]
    lines += [
        f"    heard: {json.dumps(h, ensure_ascii=False)[:300]}" for h in one.get("heard") or []
    ]
    models = one.get("models")
    if models is not None:
        fields = sorted({k for entry in models for k in _dict(entry)})
        lines.append(f"    {len(models)} models; fields: {', '.join(fields)}")
        lines += [f"    - {json.dumps(m, ensure_ascii=False)[:400]}" for m in models]
    return lines


def arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--kind", choices=tuple(KINDS), action="append", help="default: both")
    parser.add_argument("--out", type=Path, help="where the JSON report is written")
    parser.add_argument("--timeout", type=float, default=40.0, help="seconds a request, at most")
    parser.add_argument("--budget", type=float, default=240.0, help="seconds a kind, at most")
    parser.add_argument("--dry-run", action="store_true", help="start nothing, say what would be")
    args = parser.parse_args(argv)
    if not args.dry_run and not args.out:
        parser.error("--out is needed, or --dry-run")
    if args.timeout <= 0 or args.budget <= 0:
        parser.error("--timeout and --budget must be above 0")
    homes = [(Path.home() / one).resolve() for one in HOMES]
    if args.out and any(args.out.resolve().is_relative_to(one) for one in homes):
        parser.error("--out may not be in a CLI's own folder (~/.claude, ~/.codex, …)")
    args.kind = list(dict.fromkeys(args.kind or KINDS))
    return args


def main(argv: list[str] | None = None, which=None, launcher: list[str] | None = None) -> int:
    """Run the measurement (or `--dry-run`); 0, with "not installed" an answer. `which` and
    `launcher`: how the CLIs are found and started (the tests' stand-ins; PATH by default)."""
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    args = arguments(argv)
    which = which or shutil.which
    print(
        f"Each request waits at most {args.timeout:g} s, a kind at most {args.budget:g} s"
        f" ({len(args.kind) * args.budget:g} s in all, and a few to end what it started)."
    )
    if args.dry_run:
        print(shown(masked([dry(kind, which, launcher) for kind in args.kind])))
        return 0
    before = tempfile.tempdir
    with tempfile.TemporaryDirectory(prefix="koloni-models-", ignore_cleanup_errors=True) as tmp:
        folder = Path(tmp).resolve()
        if any(folder.is_relative_to((Path.home() / one).resolve()) for one in HOMES):
            print("the temporary folder is in a CLI's own folder: nothing started", file=sys.stderr)
            return 2
        tempfile.tempdir = str(folder)  # (every folder KOLONİ's start makes is in this one)
        try:
            reports = [
                asyncio.run(measure(kind, args, which, launcher, folder)) for kind in args.kind
            ]
        finally:
            tempfile.tempdir = before
    reports = masked(reports)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(reports, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(shown(reports))
    return 0


if __name__ == "__main__":
    sys.exit(main())
