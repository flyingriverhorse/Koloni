"""Routes that say how the app is doing: whether a model can be reached, and what
KOLONİ's data takes on disk."""

import hashlib
import os
import time
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import old_backups
from app.api.deps import get_session, require_own_origin
from app.config import REPO_ROOT
from app.db.models import Agent, Conversation, Merge, Run
from app.executors.host import shell_name, store_pwsh_note
from app.llm import standing
from app.llm.model_client import ModelUnavailable, OpenAICompatClient, safe_url
from app.llm.providers import NotListed, allowed, list_providers
from app.shapes.schemas_first import HealthOut
from app.shapes.schemas_settings import (
    BackupsDeletedOut,
    DeleteBackupsIn,
    KeptCopyOut,
    StorageOut,
)
from app.toolbox import web
from app.workspace import copies

router = APIRouter(prefix="/api", tags=["health"])
# How long one folder is counted before it is said as unknown: copies can be large.
COUNT_SECONDS = 5.0


def api_hash() -> str | None:
    """The API the page is typed against (`generated.ts`, which `check:api` keeps equal
    to this code's): a page built from another hashes it otherwise. None without it."""
    try:
        text = (REPO_ROOT / "frontend" / "src" / "api" / "generated.ts").read_bytes()
    except OSError:
        return None
    # (Line ends as git may write them on Windows: the same API either way.)
    return hashlib.sha256(text.replace(b"\r\n", b"\n")).hexdigest()[:12]


# Read once, as this server starts: code pulled since is not what it runs.
API_HASH = api_hash()


@router.get("/health", response_model=HealthOut)
async def health(
    request: Request, provider_id: str | None = None, session: Session = Depends(get_session)
):
    """Whether a provider can be reached - the one given (the open conversation's), else
    the default."""
    providers = list_providers(session)
    provider = next(
        (p for p in providers if p.id == provider_id), providers[0] if providers else None
    )
    report = {
        # (shown on the page: no password or key that the address may carry)
        "model_base_url": safe_url((provider.base_url if provider else None) or ""),
        "provider_id": provider.id if provider else None,
        "provider_name": provider.name if provider else None,
        "desktop_available": web.has_desktop(),
        "api_hash": API_HASH,
        "shell": shell_name(),
        "shell_note": store_pwsh_note(),
    }
    try:
        if provider is None:
            raise ModelUnavailable("no model provider is set up")
        allowed(provider, provider.default_model)
        client = request.app.state.providers.client(provider, provider.default_model)
        if isinstance(client, OpenAICompatClient):
            await client.reach()
        info = await client.info()
    except NotListed as exc:
        # Nothing was asked of it: it is not known to be out of reach.
        return HealthOut(
            state=standing.state(session, provider, False) if provider else "down",
            model_reachable=False,
            model_id=None,
            tools_supported=None,
            error=str(exc),
            not_listed=True,
            **report,
        )
    except ModelUnavailable as exc:
        return HealthOut(
            state=standing.state(session, provider, False) if provider else "down",
            model_reachable=False,
            model_id=None,
            tools_supported=None,
            error=str(exc),
            not_listed=False,
            **report,
        )
    return HealthOut(
        state=standing.state(session, provider, True),
        model_reachable=True,
        model_id=info.model_id,
        tools_supported=info.tools_supported,
        error=None,
        not_listed=False,
        **report,
    )


def _megabytes(paths: list[Path]) -> float | None:
    """The MB of these files and folders, following no link (a copy's .venv is a junction to
    the project's); None when the count takes over COUNT_SECONDS."""
    until, total = time.monotonic() + COUNT_SECONDS, 0
    todo = [path for path in paths if not copies._is_link(path)]
    while todo:
        if time.monotonic() > until:
            return None
        path = todo.pop()
        try:
            if path.is_file():
                total += path.stat().st_size
                continue
            with os.scandir(path) as found:
                for entry in found:
                    if entry.is_dir(follow_symlinks=False) and not entry.is_junction():
                        todo.append(Path(entry.path))
                    elif entry.is_file(follow_symlinks=False):
                        total += entry.stat(follow_symlinks=False).st_size
        except OSError:
            continue  # not there, or gone while counted
    return round(total / 2**20, 1)


@router.get("/storage", response_model=StorageOut)
def storage(request: Request, session: Session = Depends(get_session)):
    """What KOLONİ's data takes, counted when asked - and the copies kept for the
    user's word, which only their Discard deletes (a trigger over its budget keeps one a firing)."""
    settings = request.app.state.settings
    db = settings.db_path
    kept = session.execute(
        select(
            Merge.id,
            Merge.kept_in,
            Conversation.id,
            Conversation.title,
            Agent.name,
            Agent.role_name,
            Merge.created_at,
        )
        .join(Run, Run.id == Merge.run_id)
        .join(Conversation, Conversation.id == Run.conversation_id)
        .join(Agent, Agent.id == Merge.agent_id)
        .where(Merge.status == "interrupted", Merge.kept_in.is_not(None))
        .order_by(Merge.created_at)
    ).all()
    return StorageOut(
        db_mb=_megabytes([db, db.with_name(db.name + "-wal")]),
        backups_mb=_megabytes([db.parent / "backups"]),
        copies_mb=_megabytes(copies.folders(settings.runtime_root)),
        logs_mb=_megabytes([settings.runtime_root / "logs"]),
        kept=[
            KeptCopyOut(
                merge_id=merge,
                conversation_id=chat,
                title=title,
                agent=name or role,
                kept_at=at,
            )
            for merge, _in, chat, title, name, role, at in kept
        ],
        kept_mb=_megabytes([Path(folder) for _merge, folder, *_ in kept if folder is not None]),
        old_backups=old_backups.shown(db),
    )


@router.post(
    "/storage/delete-old-backups",
    response_model=BackupsDeletedOut,
    dependencies=[Depends(require_own_origin)],
)
def delete_old_backups(body: DeleteBackupsIn, request: Request):
    """Delete the database's old backups, all but the newest, for good: those the user was shown
    (`body.mark`), or none."""
    return old_backups.delete_old(request.app.state.settings.db_path, body.mark)
