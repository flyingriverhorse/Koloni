"""Routes for how much each model reads (its context window), as the Agents page shows it: the
number the user said of it, else what the catalogue or its server says. A role has none of its
own: it reads what its model reads."""

import asyncio

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_session, require_origin, require_own_origin
from app.api.roles import _levels
from app.db.models import Provider, Role
from app.llm import catalog, models_dev
from app.llm.model_client import OwnStop
from app.llm.own_models import MAX_WINDOW
from app.llm.providers import dashed, list_providers, window_said

router = APIRouter(prefix="/api/model-windows", tags=["roles"])


class ModelWindowOut(BaseModel):
    """How many tokens a model reads at most."""

    provider_id: str
    # "": the provider's own, where it has no model named.
    model_id: str
    # As the catalogue or its server says it; None: neither does.
    context_window: int | None
    # Where that is from, as the Models page names it ("server", "models.dev" ...).
    source: str | None = None
    # The user's own number for it: where set, it counts instead of `context_window`.
    said_by_you: int | None


class ModelWindowIn(BaseModel):
    provider_id: str
    model_id: str = Field(max_length=200)
    # A whole number as such; null takes the user's number away.
    context_window: int | None = Field(strict=True)


# shortcut: no model anyone runs reads less; lower it if one does.
MIN_WINDOW = 1_000


def _names(provider: Provider, roles) -> list[str]:
    """The models of a provider the Agents page may name: its list's, its default, those the roles
    name, and those the user gave a number."""
    named = [
        *(row["name"] for row in provider.models or []),
        provider.default_model,
        *(role.model_id for role in roles if role.provider_id == provider.id),
        *(
            one["model_id"]
            for role in roles
            for one in role.models or []
            if one["provider_id"] == provider.id
        ),
        *(provider.windows or {}),
    ]
    # ("": a server with no model named runs the one it has.)
    return list(dict.fromkeys(name or "" for name in named))


def _known(request: Request) -> list[tuple[ModelWindowOut, object]]:
    """Each model's window as it is known without asking; and the client to ask, where it is not."""
    copy = models_dev.load(request.app.state.settings.runtime_root)
    found = []
    with request.app.state.session_factory() as session:
        roles = session.scalars(select(Role).where(Role.chat_id.is_(None))).all()
        for provider in list_providers(session):
            for name in _names(provider, roles):
                # (What a run is measured against: a CLI's own catalogue is only the Models page's.)
                facts, sources = catalog.facts(provider.kind, provider.base_url, name, copy)
                window = facts["context_window"]
                client = None
                if not window and provider.kind in ("openai_compat", "anthropic"):
                    try:
                        client = request.app.state.providers.client(provider, name or None)
                    except OwnStop:  # (not runnable as it is set up: nothing to ask)
                        client = None
                row = ModelWindowOut(
                    provider_id=provider.id,
                    model_id=name,
                    context_window=window,
                    source=sources.get("context_window") if window else None,
                    said_by_you=window_said(provider, name),
                )
                found.append((row, client))
    return found


@router.get("", response_model=list[ModelWindowOut], dependencies=[Depends(require_origin)])
async def model_windows(request: Request):
    """How many tokens each model reads at most: `context_window` as the catalogue or its
    server says it (asked only where that runs nothing and costs nothing), null where neither does;
    and the user's own number for it (`said_by_you`), which goes before it."""
    # (Off the event loop; no connection is held while a server is asked.)
    found = await asyncio.to_thread(_known, request)
    asked = list(dict.fromkeys(client for _row, client in found if client is not None))
    said = dict(zip(asked, await asyncio.gather(*map(_levels, asked)), strict=True))
    for row, client in found:
        if client is not None:
            row.context_window = said[client][1]
            row.source = "server" if row.context_window else None
    return [row for row, _client in found]


@router.put("", status_code=204, dependencies=[Depends(require_own_origin)])
def say_window(body: ModelWindowIn, session: Session = Depends(get_session)):
    """The user's own number for a model, used instead of what is found; null takes it away. For
    every role and chat on that model, from the app's own page."""
    provider = session.get(Provider, body.provider_id)
    if provider is None:
        raise HTTPException(404, "provider not found")
    name = body.model_id.strip()
    if not name.isprintable() or dashed(name):
        raise HTTPException(422, "a model name is one line of printable text")
    tokens = body.context_window
    if tokens is not None and not MIN_WINDOW <= tokens <= MAX_WINDOW:
        raise HTTPException(
            422, f"No model reads that: type a number from {MIN_WINDOW:,} to {MAX_WINDOW:,}."
        )
    # (Kept where it is read: `window_said`.)
    name = name or provider.default_model or ""
    kept = {k: v for k, v in (provider.windows or {}).items() if k != name}
    if tokens is not None:
        kept[name] = tokens
    provider.windows = kept or None
    session.commit()
    return Response(status_code=204)
