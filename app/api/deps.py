"""Dependencies shared by the routes: the database session, and the origin and key checks."""

import hmac
from collections.abc import Iterator
from typing import Annotated

from fastapi import HTTPException, Query, Request
from pydantic import AwareDatetime
from sqlalchemy.orm import Session
from starlette.datastructures import Headers, QueryParams

from app.db.models import Role
from app.workspace import views


def get_session(request: Request) -> Iterator[Session]:
    """A database session for one request."""
    with request.app.state.session_factory() as session:
        yield session


CHANGED_SINCE = "It was changed somewhere else meanwhile, so this was not saved. Try it again."
# The `updated_at` a page's change was built on; left out, the change goes over the role as it is.
Seen = Annotated[AwareDatetime | None, Query(alias="updated_at")]


def check_seen(role: Role, seen: AwareDatetime | None) -> None:
    """409 where the role was changed since the page read it. (One changed between this and the
    commit is refused by the UPDATE itself: `Role.updated_at`.)"""
    if seen is not None and seen != role.updated_at:
        raise HTTPException(409, CHANGED_SINCE)


def require_origin(request: Request) -> None:
    """403 where a request names an Origin that is not one of the app's allowed origins; one
    that names none passes."""
    origin = request.headers.get("origin")
    if origin and origin not in request.app.state.settings.allowed_origins:
        raise HTTPException(403, "origin not allowed")


def carries_key(scope) -> bool:
    """Whether a request carries the page key: in `X-KOLONI-Key`, or `?key=`."""
    key = scope["app"].state.page_key.encode()
    given = (
        Headers(scope=scope).get("x-koloni-key"),
        QueryParams(scope["query_string"]).get("key"),
    )
    # (As bytes: a str holding other than ASCII cannot be compared in constant time.)
    return any(value and hmac.compare_digest(value.encode(), key) for value in given)


def require_key(request: Request) -> None:
    """401 without the page key."""
    if not carries_key(request.scope):
        raise HTTPException(401, "open KOLONİ from the link in its window")


def keyed_if_read_by_the_app(request: Request, kind: str) -> None:
    """A document no frame loads (`views.KEYED`) is served on a keyless door
    only with the key all the same (401 without it)."""
    if kind in views.KEYED:
        require_key(request)


def is_own_page(request: Request) -> bool:
    """Whether a request says it is from the app's own page (its Origin is one of the app's)."""
    return request.headers.get("origin") in request.app.state.settings.allowed_origins


def require_own_origin(request: Request) -> None:
    """For what only the user may do through the app's own page: the request has to say
    where it is from. A browser does, on everything that changes something; a command an
    agent runs against the app's address does not. (Not a wall - a program on the user's
    machine can say anything - but a request that says nothing is not taken for the user.)"""
    if not is_own_page(request):
        raise HTTPException(403, "origin not allowed")


# A message from anywhere but the app's own page.
FROM_NO_PAGE = "KOLONİ takes a message only from its own page: send it from there."


def require_own_page_message(request: Request) -> None:
    """A message is the user's word, from the app's own page: one that says nothing of where it is
    from (an agent's command, say) would start a turn nobody asked for (403)."""
    if not is_own_page(request):
        raise HTTPException(403, FROM_NO_PAGE)
