"""The first steps: how the providers stand, the default a fresh install takes once by itself, a
CLI's sign-in in a terminal, and a new, empty folder to work in. The user's, from the app's own
page."""

import asyncio
import contextlib
import re
from pathlib import Path

import httpx2
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_session, require_own_origin
from app.api.projects import create_project
from app.api.providers import _cli_ready, _own_list
from app.config import Settings
from app.db.models import Flag, Provider, Run
from app.llm import standing, terminal
from app.llm.limits import cli_home
from app.llm.model_client import ModelUnavailable, OpenAICompatClient
from app.llm.providers import (
    CLI_NAMES,
    DEFAULT_CHOSEN,
    FRESH,
    allowed,
    is_seeded,
    list_providers,
)
from app.shapes.schemas import ProjectIn, ProjectOut
from app.shapes.schemas_first import FirstStepsOut, NewFolderIn, State
from app.workspace import not_a_project
from app.workspace.views import Refused

router = APIRouter(
    prefix="/api/first-steps", tags=["first steps"], dependencies=[Depends(require_own_origin)]
)

# One folder's name: letters and digits of any script and these, not first a dot or a dash, not
# last a dot or a space, and none of Windows' own.
FOLDER_NAME = re.compile(
    r"(?!(?:con|prn|aux|nul|com\d|lpt\d)(?:\.|$))\w(?:[\w .()+@#~-]{0,78}[\w)+@#~-])?",
    re.IGNORECASE,
)


async def _state(request: Request, session: Session, provider: Provider) -> tuple[State, dict]:
    """How a provider stands now, no model asked: a CLI its sign-in, a service its list."""
    told: dict = {}
    try:
        allowed(provider, provider.default_model)
        if provider.kind in CLI_NAMES:
            await _cli_ready(request, provider, told)
            standing.note(session, provider, told.get("signed_in"))
            if provider.base_url:
                await request.app.state.providers.client(provider, provider.default_model).info()
        else:
            _listed, note, _advice = await _own_list(provider, request.app.state.providers)
            if note:
                return "down", told
    except ModelUnavailable:
        return standing.state(session, provider, False), told
    return standing.state(session, provider, True), told


async def _answers(request: Request, provider: Provider) -> bool:
    """Whether a model server is at a local server's address: nobody there, or another program's
    page, is none. One still loading (503), busy or asking for a key (401) is one."""
    client = request.app.state.providers.client(provider, provider.default_model)
    if not isinstance(client, OpenAICompatClient):
        return True
    try:
        await client.reach()
        return bool(await client.models())  # (none to run: no use as the default)
    except ModelUnavailable as exc:
        why = exc.__context__
        if isinstance(why, httpx2.HTTPStatusError):
            return why.response.status_code != 404  # (no /models here: another program's)
        return isinstance(why, httpx2.ReadTimeout)


def _only_seeded(session: Session, settings: Settings, *ran) -> Provider | None:
    """The default, where it is still the local server KOLONİ put there, switched on, and none was
    ever taken - on an install recorded as new (`FRESH`: no run is no sign of one, its chats may be
    deleted) with no run, or, given `ran`, with none like that."""
    first = next(iter(list_providers(session)), None)
    if (
        first is not None
        and first.enabled is not False
        and is_seeded(first, settings)
        and session.get(Flag, FRESH) is not None
        and session.get(Flag, DEFAULT_CHOSEN) is None
        and session.scalar(select(Run.id).where(*ran).limit(1)) is None
    ):
        return first
    return None


def _take(session: Session, settings: Settings, provider_id: str) -> None:
    """Make a ready CLI a fresh install's default, once: the flag is written with it, so of two
    pages (or a page and the user's own press) only one does."""
    session.expire_all()  # (others may have written while the CLIs were asked)
    if not _only_seeded(session, settings):
        return
    rows = sorted(list_providers(session), key=lambda one: one.id != provider_id)
    if rows[0].id != provider_id:
        return  # (deleted meanwhile)
    for position, row in enumerate(rows):
        row.position = position
    session.add(Flag(name=DEFAULT_CHOSEN, value=provider_id))
    try:
        session.commit()
    except IntegrityError:
        session.rollback()


def _sign_in(settings: Settings, provider: Provider, told: dict | None) -> dict | None:
    home = cli_home(settings.runtime_root, provider)
    return told and {
        "command": told["command"],
        "cmd": told.get("cmd"),
        "terminal": terminal.can_open(provider.kind, provider.executable, home),
    }


def _make_in() -> Path:
    documents = Path.home() / "Documents"
    return documents if documents.is_dir() else Path.home()


@router.post("", response_model=FirstStepsOut)
async def first_steps(request: Request, session: Session = Depends(get_session)):
    """How each switched-on provider stands now, no model run. On a fresh install whose own local
    server does not answer, the first ready CLI is made the default - here, once and never again:
    an existing install, a default the user chose and a local server that answers stay."""
    settings = request.app.state.settings
    rows = [one for one in list_providers(session) if one.enabled is not False]
    stands = dict(
        zip(
            [one.id for one in rows],
            await asyncio.gather(*(_state(request, session, one) for one in rows)),
            strict=True,
        )
    )
    # (A message that failed was no use of it: the page then still asks what the user has.)
    first = _only_seeded(session, settings, Run.status == "completed")
    seeded = first is not None and not await _answers(request, first)
    ready = next((p for p in rows if p.kind in CLI_NAMES and stands[p.id][0] == "ready"), None)
    if seeded and ready:
        _take(session, settings, ready.id)
        rows = [one for one in list_providers(session) if one.id in stands]
        seeded = session.get(Flag, DEFAULT_CHOSEN) is None
    return {
        "providers": [
            {
                "id": p.id,
                "name": p.name,
                "kind": p.kind,
                "state": stands[p.id][0],
                "sign_in": _sign_in(settings, p, stands[p.id][1].get("sign_in")),
            }
            for p in rows
        ],
        "only_seeded": seeded,
        "make_in": str(_make_in()),
    }


@router.post("/sign-in/{provider_id}", status_code=204)
def sign_in(provider_id: str, request: Request, session: Session = Depends(get_session)):
    """Open a terminal on this computer with the provider's CLI's own sign-in in it. It takes no
    command: the CLI's kind has one. 409 where none can be opened."""
    provider = session.get(Provider, provider_id)
    if provider is None:
        raise HTTPException(404, "no such provider")
    home = cli_home(request.app.state.settings.runtime_root, provider)
    try:
        terminal.open_sign_in(provider.kind, provider.executable, home)
    except Refused as exc:
        raise HTTPException(exc.status, str(exc)) from None
    return Response(status_code=204)


@router.post("/folder", response_model=ProjectOut, status_code=201)
def new_folder(
    body: NewFolderIn,
    request: Request,
    response: Response,
    session: Session = Depends(get_session),
):
    """Make a new, empty folder in `make_in` and open it as a project. 422 for a name that is not
    one folder's, 409 where something has it already."""
    name = body.name.strip()
    if not FOLDER_NAME.fullmatch(name):
        raise HTTPException(422, "Use letters, digits, spaces, dots and dashes for the name.")
    folder = _make_in() / name
    if why := not_a_project(folder):
        raise HTTPException(422, f"{folder} cannot be opened as a folder: {why}")
    try:
        folder.mkdir()
    except FileExistsError:
        raise HTTPException(409, f"{folder} is there already: give another name.") from None
    except OSError as exc:
        raise HTTPException(422, f"{folder} could not be made: {exc.strerror or exc}") from None
    try:
        return create_project(ProjectIn(root_path=str(folder)), request, response, session)
    except HTTPException:
        with contextlib.suppress(OSError):
            folder.rmdir()  # (only an empty one goes: the name is free for another try)
        raise
