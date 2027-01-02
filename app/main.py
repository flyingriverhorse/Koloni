"""KOLONİ's server: the app (`create_app`), what guards it (the page key, the host names, no
framing) and how it is started (`run`)."""

import asyncio
import contextlib
import copy
import ctypes
import hmac
import io
import logging
import logging.config
import mimetypes
import os
import re
import secrets
import sys
import time
import tomllib
import webbrowser
from collections.abc import Callable, Mapping
from contextlib import asynccontextmanager
from html import escape
from pathlib import Path

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import (
    FileResponse,
    HTMLResponse,
    JSONResponse,
    PlainTextResponse,
    RedirectResponse,
)
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm.exc import StaleDataError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app import awake
from app import backup as backups
from app import page_key as page_keys
from app.agent import (
    AgentRunner,
    asks_open,
    bring_mixin,
    lead_questions,
    recover_copies,
    recover_interrupted,
)
from app.api import (
    agents,
    attachments,
    backlog,
    backup,
    board,
    builtin_tools,
    canvas,
    categories,
    ci_watches,
    commands,
    conversations,
    day,
    decisions,
    discussions,
    events,
    file_changes,
    first_run,
    folders,
    go_on,
    health,
    hold,
    judge,
    knowledge_page,
    learnings,
    local_server,
    mcp_servers,
    memory,
    merges,
    model_windows,
    models_page,
    models_web,
    own_commands,
    projects,
    providers,
    questions,
    record,
    roles,
    runs,
    skills,
    stories,
    tiers,
    usage,
    views,
    voice,
    web_requests,
    work,
)
from app.api import git as source_control
from app.api import settings as settings_api  # (`settings` is create_app's)
from app.api.deps import CHANGED_SINCE, carries_key, require_own_origin
from app.config import INSTALLED, Settings, load_settings, make_runtime
from app.db.models import Agent, Flag, McpServer, Project, Provider
from app.db.session import (
    NewerData,
    back_up_daily,
    make_engine,
    make_session_factory,
    tidy_db,
    upgrade_db,
)
from app.events import EventBus
from app.executors.host import find_cli
from app.extensions import mcp_client
from app.llm import models_dev, raw
from app.llm.kept_sessions import sweep_codex_threads, sweep_session_folders
from app.llm.local_server import LocalServer
from app.llm.model_agy import sweep_homes
from app.llm.model_client import ModelClient
from app.llm.providers import READERS, Providers, search_apis, search_clients, seed_providers
from app.memory import earlier
from app.shell import secret_set
from app.teams.roles import seed_builtin_roles
from app.toolbox import web
from app.voice.engine import Voice
from app.workspace import copies
from app.workspace.views import VIEWER_HEADERS


class NoPageKeys(logging.Filter):
    """A log filter that hides the page's key where an address carries it.
    The server writes the address of every request into its access log: there, and in anything
    else the server logs, the page's key, where an address carries it (`?key=`), is replaced by
    "[key]" before the line is written anywhere."""

    _address = re.compile(r"([?&]key=)[^/?#&\s\"']+", re.IGNORECASE)

    def _without(self, value: object) -> object:
        """`value` with the key of an address (`?key=` or `&key=`) hidden; not text: as it is."""
        return self._address.sub(r"\1[key]", value) if isinstance(value, str) else value

    def filter(self, record: logging.LogRecord) -> bool:
        """Hide the key in the record's message and arguments; the record is always kept."""
        record.msg = self._without(record.msg)
        if isinstance(record.args, dict):
            record.args = {name: self._without(value) for name, value in record.args.items()}
        elif isinstance(record.args, tuple):
            record.args = tuple(self._without(value) for value in record.args)
        return True


class NoRawStreamReads(logging.Filter):
    """A log filter that leaves the raw stream views' asking, and a page that listens, out of the
    access log.
    An open raw stream view asks for its agent's new lines every second, and a page that listens
    sends its sound four times a second. Those requests, when they were answered (200), are left
    out of the access log: they would bury the rest. One that failed is logged like any other."""

    _address = re.compile(r"GET /api/agents/[^/?#]+/raw(\?|$)|POST /api/voice/hear\?")

    def filter(self, record: logging.LogRecord) -> bool:
        """False for a `GET /api/agents/<id>/raw` or `POST /api/voice/hear` request that was
        answered 200; True for all else."""
        # (client, method, address, HTTP version, status): what the server logs of a request.
        told = record.args
        return not (
            isinstance(told, tuple)
            and len(told) == 5
            and told[4] == 200
            and isinstance(told[2], str)
            and self._address.match(f"{told[1]} {told[2]}")
        )


class NoFrame:
    """Middleware: no answer may be shown in another page's frame.
    A page of another origin could otherwise lay the app under its own and have the user click
    in it. Said in both of the ways browsers read (`HEADERS`: `frame-ancestors 'none'` and
    `X-Frame-Options: DENY`), on every answer the app gives - but one whose own policy says who
    may frame it: a view's file (`app.workspace.views`), framed by the app alone."""

    HEADERS = (
        (b"content-security-policy", b"frame-ancestors 'none'"),
        (b"x-frame-options", b"DENY"),
    )

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        async def framed(message):
            if message["type"] == "http.response.start" and not any(
                name.lower() == b"content-security-policy" and b"frame-ancestors" in value.lower()
                for name, value in message.get("headers", ())
            ):
                message = {**message, "headers": [*message.get("headers", ()), *self.HEADERS]}
            await send(message)

        await self.app(scope, receive, framed if scope["type"] == "http" else send)


class PageKey:
    """Middleware: every request to the API must carry the page key.
    The key goes in the `X-KOLONI-Key` header, or in `?key=` where a header cannot go (an event
    stream, an image's source; a download is fetched with the header, its address kept in the
    browser's list of downloads). A request without it is answered 401 before anything else is
    looked at: an agent's command can say any origin, but it does not know the key. What has a
    door of its own needs none (`OWN_DOORS`): health, the status line, opening the page with a
    code, and what a frame loads (a view's files and a project's `raw` files)."""

    OWN_DOORS = re.compile(
        r"GET /api/health|POST /api/limits/claude-session|POST /api/open"
        r"|GET /api/conversations/[^/]+/views/[^/]+/.*|GET /api/projects/[^/]+/raw/.*"
    )
    REFUSED = "open KOLONİ from the link in its window"

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "")
        if (
            scope["type"] == "http"
            and (path == "/api" or path.startswith("/api/"))
            and not self.OWN_DOORS.fullmatch(f"{scope['method']} {path}")
            and not self._carries(scope)
        ):
            await JSONResponse({"detail": self.REFUSED}, 401)(scope, receive, send)
            return
        await self.app(scope, receive, send)

    @staticmethod
    def _carries(scope) -> bool:
        """Whether the request carries the page key (`deps.carries_key`)."""
        return carries_key(scope)


SERVER_LOGS = ("uvicorn", "uvicorn.access", "uvicorn.error")
# How long the code the opened browser carries may be exchanged for the key (`open_code`).
OPEN_SECONDS = 120


def hide_page_keys() -> None:
    """Put the key filter (`NoPageKeys`) on each of the server's loggers, once.
    A filter on a logger sees only what is logged to that very logger, so each of them gets it.
    The access log gets `NoRawStreamReads` too. Called again, it adds nothing to a logger that has
    the filter."""
    for name in SERVER_LOGS:
        logger = logging.getLogger(name)
        kinds = (NoPageKeys, NoRawStreamReads) if name.endswith("access") else (NoPageKeys,)
        for kind in kinds:
            if not any(isinstance(known, kind) for known in logger.filters):
                logger.addFilter(kind())


def opens_browser() -> bool:
    """Whether this start opens the page in a browser: a start from a terminal does; a start
    without one (tests, e2e) or with `KOLONI_OPEN_BROWSER=0` does not."""
    return (
        sys.stdout is not None
        and sys.stdout.isatty()
        and os.environ.get("KOLONI_OPEN_BROWSER") != "0"
    )


def open_code(state) -> str:
    """A code for the browser this start opens, good once and for `OPEN_SECONDS`.
    A browser it starts keeps the address on its command line, where an agent's command can read
    it - so the address carries this code, which the page exchanges for the key
    (`POST /api/open`). It is kept in `state.open_code`."""
    code = secrets.token_urlsafe(32)
    state.open_code = (code, time.monotonic() + OPEN_SECONDS)
    return code


opening = APIRouter(prefix="/api", tags=["open"])


class OpenIn(BaseModel):
    """The one-time code the opened browser's address carries."""

    code: str = Field(max_length=100)


class OpenOut(BaseModel):
    """The page key."""

    key: str


@opening.post("/open", response_model=OpenOut, dependencies=[Depends(require_own_origin)])
async def open_page(body: OpenIn, request: Request):
    """The page key, for the code the opened browser's address carries (`open_code`): once,
    in time, from the app's own page. A request from another origin is refused (403); a wrong,
    used or expired code is told as a request without the key is (401)."""
    state = request.app.state
    code, until = getattr(state, "open_code", None) or ("", 0.0)
    # (As bytes: a str holding other than ASCII cannot be compared in constant time.)
    if (
        not code
        or time.monotonic() > until
        or not hmac.compare_digest(body.code.encode(), code.encode())
    ):
        raise HTTPException(401, PageKey.REFUSED)
    state.open_code = None
    return {"key": state.page_key}


@opening.post("/open/new", response_model=OpenOut, dependencies=[Depends(require_own_origin)])
async def new_link(request: Request):
    """A new page key, for the page that asked: the old one, the code not used yet and the streams
    opened on the old one end at once, and the window shows the new link. Refused where
    KOLONI_PAGE_KEY gives the key (409), or where the new one cannot be kept (503): the old one
    would be back at the next start. (No await: two of these never mix their keys.)"""
    state = request.app.state
    if state.settings.page_key:
        raise HTTPException(
            409, "KOLONI_PAGE_KEY sets the link: change it there, then start KOLONİ again."
        )
    try:
        state.page_key = page_keys.renew(state.settings.runtime_root)
    except OSError as exc:
        raise HTTPException(
            503, f"The new link could not be kept, so the old one stays: {exc.strerror or exc}"
        ) from None
    state.open_code = None
    raw.read_again()  # (hidden in output from now on)
    ended, state.closing = state.closing, asyncio.Event()
    ended.set()
    with contextlib.suppress(OSError, ValueError):  # (a window that is gone)
        say_link(state.settings.port, state.page_key)
    return {"key": state.page_key}


def say_link(port: int, key: str) -> None:
    """The link that opens the page with its key, printed in the window, never logged: a log is
    kept, and read by more than the user."""
    print(f"KOLONİ is open at http://127.0.0.1:{port}/#key={key}", flush=True)


def show_link(port: int, key: str, opening: Callable[[], str] | None = None) -> Callable[[], None]:
    """In the window, in place of uvicorn's "running on" line: the link that opens the page
    with its key - after "#", which a browser never sends (`say_link`). With `opening`, the page
    is opened once in a new tab of the default browser too, now that the server listens - with a
    one-time code from `opening`, never the key. Returns what takes the filter away again."""
    # (uvicorn says "running on" at INFO: at a quieter level there is no line to replace.)
    logger = logging.getLogger("uvicorn.error")

    def instead(record: logging.LogRecord) -> bool:
        if not str(record.msg).startswith("Uvicorn running on"):
            return True
        say_link(port, key)
        if opening is not None:
            with contextlib.suppress(Exception):  # no browser: the printed link is enough
                webbrowser.open_new_tab(f"http://127.0.0.1:{port}/#open={opening()}")
        return False

    logger.addFilter(instead)
    return lambda: logger.removeFilter(instead)


def name_window(port: int) -> Callable[[], None]:
    """The console KOLONİ runs in says so in its title, and what gives it its old one back: no agent
    uses the window with that title (`app.computer.base.never`). A classic console is known by its
    line of processes too; one that Windows Terminal shows, or a tmux on a Mac, by this alone."""
    if sys.platform == "darwin" and sys.stdout.isatty():
        # shortcut: xterm's way, not measured in Terminal or iTerm, nor that an empty one gives them
        # their own back; correct it by what the first Mac shows.
        def named(title: str) -> None:
            print(f"\x1b]0;{title}\x07", end="", flush=True)

        named(f"KOLONİ - its server, port {port}")
        return lambda: named("")
    if sys.platform != "win32":
        return lambda: None
    kernel32 = ctypes.windll.kernel32  # pyrefly: ignore[missing-attribute]  # (Windows only)
    was = ctypes.create_unicode_buffer(1024)
    kernel32.GetConsoleTitleW(was, 1024)
    kernel32.SetConsoleTitleW(f"KOLONİ - its server, port {port}")
    return lambda: kernel32.SetConsoleTitleW(was.value)


def known_secrets(factory, settings: Settings) -> list[str | None]:
    """Every secret KOLONİ knows, to be kept out of what an agent's CLI wrote (`app.llm.raw`).
    They are the providers' keys, the values of the MCP servers' variables and the keys in their
    arguments, the key of the model server it was started with, and Claude Code's status line
    key. A key that is not set is None."""
    with factory() as session:
        servers = session.scalars(select(McpServer)).all()
        return [
            settings.model_api_key,
            *session.scalars(select(Provider.api_key)),
            *(value for server in servers for value in server.env.values()),
            *(key for server in servers for key in mcp_client.keys_in(server.command)),
            *session.scalars(select(Flag.value).where(Flag.name == providers.SESSION_KEY)),
        ]


def loose_values(factory) -> list[str]:
    """What KOLONİ keeps that is masked where text is shown, but no secret a branch's look stops
    on, nor one a kept reason is masked of (`raw.known`). They are each MCP server's value that
    neither a secret's name nor a secret's shape holds (`secret_set.values`: `NODE_ENV=production`,
    `HOME`, a credentials file's path - not `GH=ghp_…`) - and a saved value that reads as a word
    (`raw.WORDISH`: a provider's key or `OPENAI_API_KEY` of `not-needed`)."""
    with factory() as session:
        envs = [server.env for server in session.scalars(select(McpServer))]
        keys = [one for one in session.scalars(select(Provider.api_key)) if one]
    named = [*(value for env in envs for value in secret_set.values(env)), *keys]
    return [
        *(value for env in envs for value in env.values() if value not in named),
        *(value for value in named if raw.WORDISH.fullmatch(value)),
    ]


def create_app(
    settings: Settings,
    model: ModelClient | None = None,
    executors=None,
    clients: dict[str, ModelClient] | None = None,
    which=find_cli,
) -> FastAPI:
    """Build the app. `model` stands in for every provider and `clients` for the
    providers they name (tests); `which` finds installed CLIs on the first start; `executors`
    goes to the agent runner.
    Before the app is made, a restore the user staged is applied (`backup.apply_staged`), the
    database is migrated and tidied, turns the last process left unfinished are recovered, a
    working copy still there is deleted - unless it holds changes that never reached the project -
    and the built-in roles and the providers are seeded. No docs or schema are served: they are
    outside /api, where no key is asked. The page key is `settings.page_key`, or the kept
    one (`app.page_key`). Three middlewares wrap the routes: `PageKey` (innermost), then one that
    lets only the host names 127.0.0.1 and localhost through - a page on another origin cannot reach
    the API by pointing its own host name at 127.0.0.1 (DNS rebinding) - and `NoFrame` around
    both, so that the answer to a host that is not allowed has its headers too."""

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Again here: by now the server has set its logging up, whatever it did to it.
        hide_page_keys()
        # MCP servers' start folders a KOLONİ that did not end well left: off the loop,
        # and before any server of this one's starts.
        await asyncio.to_thread(mcp_client.sweep, settings.mcp_home)

        # The turns that are over and not in the index of what was said: indexed beside
        # everything else, so that neither the start nor a request waits for them.
        indexing = asyncio.create_task(earlier.index_what_is_there(factory), name="earlier")
        app.state.runner.settle_cut_off()
        app.state.runner.watch_ci_again()  # (GitHub's checks it watched as it closed)
        # A catalogue a week old is downloaded again, beside everything else, unless the
        # user said not to.
        with factory() as session:
            fresh = session.get(Flag, models_dev.FRESH)
        refreshing = (
            asyncio.create_task(
                models_dev.refresh(settings.runtime_root),
                name="catalogue",
            )
            if settings.catalogue_refresh and (fresh is None or fresh.value != "0")
            else None
        )
        keeping = asyncio.create_task(app.state.awake.keep(), name="awake")
        plans = asyncio.create_task(app.state.runner.watch_plans(), name="plans")
        try:
            yield
        finally:
            # (Also when the server is made to quit - a second Ctrl+C: this is cancelled at
            # the yield, and what follows must still run.)
            keeping.cancel()  # (first: this computer may sleep again)
            plans.cancel()
            await asyncio.gather(keeping, plans, return_exceptions=True)
            indexing.cancel()
            await asyncio.gather(indexing, return_exceptions=True)
            if refreshing is not None:
                refreshing.cancel()
                await asyncio.gather(refreshing, return_exceptions=True)
            await app.state.runner.shutdown()
            # The model server the user started here ends with KOLONİ: none is left on the card.
            await app.state.local_server.stop()
            await app.state.voice.close()

    hide_page_keys()
    # A restore the user staged replaces the data before anything opens it.
    backups.apply_staged(settings.runtime_root, lambda: upgrade_db(settings.db_path))
    upgrade_db(settings.db_path)
    tidy_db(settings.db_path)  # (after the migration's backup, before anything else opens it)
    factory = make_session_factory(make_engine(settings.db_path))
    # What a session reads the user's copy of the catalogue from (`app.api.usage`'s prices),
    # and how each provider last looked (`app.llm.providers.looked_down`), one for every session.
    factory.configure(
        info={
            "runtime_root": settings.runtime_root,
            "looked_down": {},
            "looked_at": {},
            "signed_in": {},
        }
    )
    asks_open.said_on_restart(factory)  # (before they are closed: their chat says so)
    lead_questions.closed_on_restart(factory)  # (no asker waits for its note now)
    recover_interrupted(factory)
    # No turn outlives the process: a working copy that is still there is deleted -
    # unless it holds changes that never reached the project. (Each project's own
    # `.koloni/` is looked in too - its worktrees, and its copies where it has no git.)
    with factory() as session:
        copies.register(settings.runtime_root, *session.scalars(select(Project.root_path)))
    recover_copies(factory, settings.runtime_root)
    sweep_homes(settings.runtime_root / "agy-home")  # (as `providers` names it for agy)
    # (the kept sessions' own folders and Codex's threads no agent goes on in)
    with factory() as session:
        kept = list(session.scalars(select(Agent.cli_session).where(Agent.cli_session.isnot(None))))
        codex = list(session.scalars(select(Provider.id).where(Provider.kind == "codex_cli")))
    sweep_session_folders(settings.runtime_root, kept)
    with contextlib.suppress(OSError):  # (a folder it cannot read never stops KOLONİ starting)
        sweep_codex_threads(settings.runtime_root, kept, codex)
    with factory() as session:
        seed_builtin_roles(session)
        seed_providers(session, settings, which)
    # No docs or schema served: they are outside /api, where no key is asked.
    app = FastAPI(
        title="KOLONİ",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        # No request is reported to a collector, whatever OTEL_ variables the environment has.
        telemetry={"tracing": False, "metrics": False, "logs": False, "auto_configure": False},
    )
    app.state.page_key = settings.page_key or page_keys.at_start(settings.runtime_root)
    # Innermost of the three: its refusal has NoFrame's headers; a wrong host is told so first.
    app.add_middleware(PageKey)
    # Loopback names only: a page on another origin cannot reach the API by pointing
    # its own host name at 127.0.0.1 (DNS rebinding).
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    # Added after it, so around it: the answer to a host that is not allowed has them too.
    app.add_middleware(NoFrame)

    @app.exception_handler(RequestValidationError)
    async def _invalid(request: Request, exc: RequestValidationError) -> JSONResponse:
        # Say what was wrong, never what was sent: a request body can hold an API key.
        problems = [
            {"loc": list(error.get("loc", ())), "msg": error.get("msg"), "type": error.get("type")}
            for error in exc.errors()
        ]
        return JSONResponse(status_code=422, content={"detail": problems})

    @app.exception_handler(StaleDataError)
    async def _changed_since(request: Request, exc: StaleDataError) -> JSONResponse:
        # Two writes of one role at once: the second changed nothing (`Role.updated_at`).
        return JSONResponse(status_code=409, content={"detail": CHANGED_SINCE})

    @app.exception_handler(Exception)
    async def _failed(request: Request, exc: Exception) -> PlainTextResponse:
        # The server's own answer to an error nobody caught goes out around every
        # middleware: this one, Starlette's very text, carries NoFrame's headers itself.
        return PlainTextResponse(
            "Internal Server Error",
            500,
            headers=dict((name.decode(), value.decode()) for name, value in NoFrame.HEADERS),
        )

    app.state.settings = settings
    app.state.session_factory = factory
    app.state.providers = Providers(
        settings, override=model, named=clients, session_factory=factory
    )
    # The CLIs a web search can fall back on: the user's own providers, read when asked.
    web.searchers = lambda: search_clients(factory)
    # ...and those a page can be read through.
    web.readers = lambda: search_clients(factory, READERS)
    # ...and the Anthropic providers with a key, for the last way a search is tried.
    web.apis = lambda: search_apis(factory)
    # (and those given on a card this turn - and the page's own key, which drives
    # the whole API)
    raw.use(
        lambda: [
            *known_secrets(factory, settings),
            *app.state.runner.given_spellings(),
            *bring_mixin.known(),
            app.state.page_key,
        ],
        lambda: [*loose_values(factory), *bring_mixin.wordish()],
    )
    app.state.bus = EventBus(factory)
    # Set by the server's exit signal (`ClosingServer`) and by a new link (`new_link`, which puts
    # another in its place): the page's open streams end on it.
    app.state.closing = asyncio.Event()
    app.state.runner = AgentRunner(settings, factory, app.state.bus, app.state.providers, executors)
    with factory() as session:
        kept_awake = session.get(Flag, awake.FLAG)
    app.state.awake = awake.Awake(
        app.state.runner.stays_up, awake.USUAL if kept_awake is None else kept_awake.value != "0"
    )
    app.state.local_server = LocalServer(
        settings.runtime_root, settings.local_server, settings.nvidia_smi
    )
    app.state.voice = Voice(settings.runtime_root)
    for module in (
        health,
        first_run,
        projects,
        providers,
        roles,
        mcp_servers,
        skills,
        conversations,
        runs,
        file_changes,
        merges,
        commands,
        web_requests,
        agents,
        questions,
        discussions,
        memory,
        usage,
        record,
        folders,
        go_on,
        board,
        backlog,
        stories,
        day,
        decisions,
        views,
        events,
        voice,
        own_commands,
        tiers,
        local_server,
        categories,
        ci_watches,
        canvas,
        work,
        attachments,
        builtin_tools,
        hold,
        backup,
        knowledge_page,
        learnings,
        models_page,
        models_web,
        judge,
        model_windows,
    ):
        app.include_router(module.router)
    app.include_router(models_page.known)
    app.include_router(providers.catalogue_router)
    app.include_router(providers.session_router)
    app.include_router(judge.advisor_router)  # (the Advisor model)
    app.include_router(decisions.plain_router)  # (the log of the chats with no project)
    app.include_router(decisions.noted_router)  # (OK and Change on a noted decision)
    app.include_router(source_control.router)  # (Source Control)
    app.include_router(settings_api.router)  # (the app's settings)
    app.include_router(opening)
    # Python reads these from Windows' registry, which some installers set to text/plain:
    # the page's modules were refused and it stayed blank (`views.TYPES` says the same).
    for end, kind in (
        (".js", "text/javascript"),
        (".mjs", "text/javascript"),
        (".css", "text/css"),
        (".svg", "image/svg+xml"),
        (".json", "application/json"),
        (".wasm", "application/wasm"),
    ):
        mimetypes.add_type(kind, end)
    _serve_guide(app, settings.guide_site)
    _serve_frontend(app, settings.frontend_dist)
    return app


GUIDE_NOT_BUILT = """<!doctype html><meta charset="utf-8"><title>KOLONİ guide</title>
<h1>The guide is not built yet</h1>
<p>Build it once in KOLONİ's folder, then reload this page:</p>
<pre>uv pip install -r pyproject.toml --extra docs
.venv/Scripts/zensical build   (macOS and Linux: .venv/bin/zensical build)</pre>
<p>Once Zensical is installed, scripts/update.ps1 and scripts/update.sh rebuild it on each
update.</p>
"""


GUIDE_ONLINE = """<!doctype html><meta charset="utf-8"><title>KOLONİ guide</title>
<h1>The guide is online</h1>
"""


# On the page key's origin: the theme's scripts may load more (mermaid, a lightbox, pyodide) from
# a CDN - none is let in. 'unsafe-inline' for the theme's own inline scripts; frame-ancestors in
# it keeps NoFrame from adding a second policy.
GUIDE_HEADERS = (
    (
        b"content-security-policy",
        b"; ".join(
            [
                b"script-src 'self' 'unsafe-inline'",
                b"worker-src 'self'",
                b"connect-src 'self'",
                b"style-src 'self' 'unsafe-inline'",
                b"font-src 'self'",
                b"img-src 'self' data:",
                b"media-src 'self'",
                b"object-src 'none'",
                b"base-uri 'none'",
                b"frame-ancestors 'none'",
            ]
        ),
    ),
    (b"x-content-type-options", b"nosniff"),
    # (A guide built anew keeps its files' names: the browser asks each time, 304 where unchanged.)
    (b"cache-control", b"no-cache"),
)


def _serve_guide(app: FastAPI, site: Path) -> None:
    """The user guide `zensical build` made, at /guide/, without the page key: like the page, it
    is public, read-only and no API. Looked for at each request, so a build needs no restart;
    where there is none, a 404 page says how to build it, or where to read it online. A path with a
    backslash or a colon is refused as text (404) before the file system is touched, and every
    answer under /guide/ carries `GUIDE_HEADERS`."""
    files = StaticFiles(directory=site, html=True, check_dir=False)
    online = None
    with contextlib.suppress(OSError, tomllib.TOMLDecodeError, KeyError):
        # (zensical.toml's site_dir is runtime/site: the file is two folders up.)
        online = tomllib.loads((site.parents[1] / "zensical.toml").read_text("utf-8"))[
            "project"
        ].get("site_url")
    # (An installed KOLONİ has no folder to build it in.)
    not_built = (GUIDE_ONLINE if INSTALLED else GUIDE_NOT_BUILT) + (
        f'<p>Read it online: <a href="{escape(online)}">{escape(online)}</a></p>' if online else ""
    )

    async def guide(scope, receive, send):
        started = False

        async def guarded(message):
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                message = {**message, "headers": [*message.get("headers", ()), *GUIDE_HEADERS]}
            await send(message)

        # A drive or a backslash is refused as text, before the file system is touched (a UNC
        # path would be dialled out to).
        if "\\" in scope["path"] or ":" in scope["path"]:
            answer = PlainTextResponse("Not Found", 404)
        elif not (site / "index.html").is_file():
            answer = HTMLResponse(not_built, 404)
        else:
            try:
                await files(scope, receive, guarded)
                return
            except (OSError, StarletteHTTPException) as error:
                # A name Windows will not look up (? * < | " or too long): not found, not a 500.
                # (Answered here, not by the app's handler: with the headers above.)
                if started:
                    raise
                status = getattr(error, "status_code", 404)
                answer = PlainTextResponse("Not Found" if status == 404 else "Refused", status)
        await answer(scope, receive, guarded)

    app.add_api_route("/guide", lambda: RedirectResponse("/guide/"), include_in_schema=False)
    # shortcut: Zensical's 404.html links its styles and pages under site_url's /manual/, which
    # the app does not serve, so a missing page here shows unstyled; rewrite its links if common.
    app.mount("/guide", guide)


def _serve_frontend(app: FastAPI, dist: Path) -> None:
    """Serve the built single-page app, if there is a build, from the same origin.
    A path names the built file (`asset_path`), or else index.html; a path under /api is a 404
    here. A file under drawio/ (the diagram viewer's page, framed by the app) is served with
    `VIEWER_HEADERS`, a policy of its own."""
    index = dist / "index.html"
    if not index.is_file():
        return
    root = dist.resolve()

    @app.get("/{path:path}", include_in_schema=False)
    async def frontend(path: str):
        if path.startswith("api/") or path == "api":
            raise HTTPException(404, "not found")
        found = asset_path(root, path)
        # The diagram viewer's page is framed by the app, under a policy of its own.
        return FileResponse(
            found or index,
            headers=VIEWER_HEADERS if found and path.lower().startswith("drawio/") else None,
        )


def asset_path(root: Path, requested: str) -> Path | None:
    """The built file a URL path names, or None.
    The path is vetted as text before the file system is touched: on Windows a
    UNC or drive path would otherwise be opened (and a UNC path dialled out to) - and a part
    ending in a dot or a space is opened without it, so `drawio./viewer.html` would be the
    viewer's page served without its policy. None too for a path that names no file."""
    parts = requested.split("/")
    if not requested or any(
        not part or part in (".", "..") or "\\" in part or ":" in part or part != part.rstrip(". ")
        for part in parts
    ):
        return None
    candidate = root.joinpath(*parts)
    return candidate if candidate.is_file() else None


def not_dumpable() -> None:
    """On Linux, this process's /proc/<pid>/environ, fd and cwd closed to every other process
    of the user's - its children, an agent's commands, too (PR_SET_DUMPABLE 0): the kernel
    keeps the environment KOLONİ started with, KOLONI_PAGE_KEY with it though `load_settings`
    took it out, and `cat /proc/$PPID/environ` would print it. Called before any child is
    started; where it fails, the log says so and KOLONİ starts all the same. Does nothing off
    Linux.
    shortcut: a CLI given a provider's key in its own environment (`model_cli`) can still be
    read through its own /proc/<pid>/environ by the commands it runs; and macOS has no such
    call (`ps -E` shows a process's environment to its user) - hold those when it is met."""
    if not sys.platform.startswith("linux"):
        return
    try:
        if ctypes.CDLL(None, use_errno=True).prctl(4, 0, 0, 0, 0) != 0:  # PR_SET_DUMPABLE, 0
            raise OSError(ctypes.get_errno(), "prctl(PR_SET_DUMPABLE) failed")
    except (OSError, AttributeError) as exc:
        logging.getLogger(__name__).warning(
            "KOLONİ's environment stays readable to its children (/proc): %s", exc
        )


# KOLONİ's own log beside the window's, at most this many bytes × files.
LOG_BYTES = 10 * 1024 * 1024
LOG_FILES = 5


def log_config(runtime_root: Path) -> dict:
    """uvicorn's logging configuration, with a file that rotates by size added to it.
    The file is `runtime/logs/koloni.log` (in `runtime_root`; the folder is made if need be): at
    most `LOG_BYTES` bytes, with `LOG_FILES` older ones kept beside it. It is under the server's
    loggers (which reach no other) and every other's. uvicorn's loggers stay at INFO and
    KOLONİ's own `app` loggers are at INFO; every other logger is at the root's WARNING.
    Its keys are hidden as in the window: the filters sit on the loggers, before any handler."""
    import uvicorn.config

    (runtime_root / "logs").mkdir(parents=True, exist_ok=True)
    config = copy.deepcopy(uvicorn.config.LOGGING_CONFIG)
    config["formatters"]["file"] = {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"}
    config["handlers"]["file"] = {
        "class": "logging.handlers.RotatingFileHandler",
        "formatter": "file",
        "encoding": "utf-8",
        "filename": str(runtime_root / "logs" / "koloni.log"),
        "maxBytes": LOG_BYTES,
        "backupCount": LOG_FILES,
    }
    for name in ("uvicorn", "uvicorn.access"):
        config["loggers"][name]["handlers"].append("file")
    # Everything else at WARNING, as before (an httpx line at INFO would carry its address);
    # KOLONİ's own at INFO.
    config["root"] = {"handlers": ["default", "file"], "level": "WARNING"}
    config["loggers"]["app"] = {"level": "INFO"}
    return config


# The addresses that are this machine only; anything else (0.0.0.0, ::) is the network's.
# (Not ::1: the page's link, its Host and its Origin are 127.0.0.1's or localhost's.)
LOOPBACK = ("127.0.0.1", "localhost")


def bind_allowed(host: str, environ: Mapping[str, str] = os.environ) -> bool:
    """Whether KOLONİ may listen on `host`: this machine only (`LOOPBACK`), unless it runs in
    its image (KOLONI_IN_CONTAINER is `1` in `environ`, set by the Dockerfile), whose port is
    published as 127.0.0.1:N:N."""
    return host in LOOPBACK or environ.get("KOLONI_IN_CONTAINER") == "1"


def serve(app: FastAPI, **options) -> None:
    """Run `app` with uvicorn (`options` are its `Config`'s), until the server exits.
    The server is one whose exit signal also ends the page's open streams (`closing_server`).
    After its shutdown the server raises that signal again, and a Ctrl+C (SIGINT) comes out as
    `KeyboardInterrupt`: it ends here quietly, as uvicorn's own `run` ends it. A server that
    ended because it could take no more connections exits with 1, once its shutdown ran."""
    import uvicorn

    if sys.platform == "win32":  # (one broken connection ended the listening: `app.listening`)
        options["loop"] = "app.listening:serving_loop"
    server = closing_server(uvicorn.Config(app, **options))
    with contextlib.suppress(KeyboardInterrupt):
        server.run()
        if server.deaf:
            sys.exit(1)


def closing_server(config):
    """A uvicorn server for `config`, not yet run, whose exit signal (Ctrl+C, the stop of a
    service) also sets the app's `closing`, where the page's /events stream ends
    (`app.api.events`): uvicorn waits for the open connections before the lifespan's shutdown,
    and that stream never ended by itself - every close took its whole graceful time, 5 s, and
    said "Cancel N running task(s)". It ends the same way, `deaf`, once a socket it listens on
    is closed under it (Windows' loop closes one whose accept fails): it says so, rather than
    live on where nobody can reach it."""
    import uvicorn

    class ClosingServer(uvicorn.Server):
        deaf = False

        async def on_tick(self, counter: int) -> bool:
            if sys.platform == "win32" and any(
                sock.fileno() == -1 for server in self.servers for sock in server.sockets
            ):
                logging.getLogger(__name__).error(
                    "KOLONİ can take no more connections (its listening socket broke): it closes. "
                    "Start it again."
                )
                self.deaf = True
                self._end_streams()
                return True
            return await super().on_tick(counter)

        def handle_exit(self, sig, frame) -> None:
            self._end_streams()
            super().handle_exit(sig, frame)

        def _end_streams(self) -> None:
            closing = getattr(getattr(self.config.app, "state", None), "closing", None)
            if closing is not None:
                try:  # (a signal's handler: the loop wakes for it)
                    asyncio.get_running_loop().call_soon_threadsafe(closing.set)
                except RuntimeError:
                    closing.set()

    return ClosingServer(config)


def run() -> None:
    """Start the server: the entry point.
    It first closes /proc to the app's children (`not_dumpable`: before any child is started)
    and loads the settings. It refuses to start (exits with a message) where `KOLONI_HOST` is not
    this machine and the app does not run in its image (`bind_allowed`): KOLONİ serves the user's
    keys and files with no TLS. Otherwise it sets the logging up, builds the app, makes the day's
    copy of the database (only a start that serves does), prints the link that opens the page
    with its key (and opens the page, where `opens_browser` says so) and serves until the exit
    signal. Open streams end on it; a connection that does not end is given 5 s."""
    not_dumpable()  # (first: before any child is started)
    settings = load_settings()
    if not bind_allowed(settings.host):
        if settings.host == "::1":
            sys.exit("KOLONİ does not open at ::1: set KOLONI_HOST to 127.0.0.1 or localhost.")
        sys.exit(
            f"KOLONİ serves your keys and files with no TLS: bind to this machine "
            f"(KOLONI_HOST={settings.host} is not), or run the image."
        )
    # Before the app is made: what its start says (`tidy_db`) is in the log too.
    make_runtime(settings.runtime_root)
    logging.config.dictConfig(log_config(settings.runtime_root))
    try:
        app = create_app(settings)
    except NewerData as why:
        sys.exit(str(why))
    # Only here, the start that serves (no app a test makes): the day's copy of the database,
    # migrated and tidied by now.
    back_up_daily(settings.db_path)
    # A pipe's encoding (cp1252 on Windows) has no "İ": the link is printed all the same.
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(errors="replace")
    if INSTALLED:  # (a checkout's is in its own folder)
        print(f"Your data is in {settings.runtime_root}", flush=True)
    show_link(
        settings.port,
        app.state.page_key,
        (lambda: open_code(app.state)) if opens_browser() else None,
    )
    # The page's /events stream ends on the exit signal (`closing_server`); the time limit stays
    # for a connection that does not: without it the first Ctrl+C would wait on one, and the
    # second skips the lifespan's shutdown.
    old_name = name_window(settings.port)
    try:
        serve(
            app,
            host=settings.host,
            port=settings.port,
            log_config=None,  # (set up above)
            timeout_graceful_shutdown=5,
        )
    finally:
        old_name()


if __name__ == "__main__":
    run()
