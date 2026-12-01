"""Dependencies shared by the routes: the database session, and the origin and key checks."""

import hmac
from collections.abc import Iterator

from fastapi import HTTPException, Request
from sqlalchemy.orm import Session
from starlette.datastructures import Headers, QueryParams

from app.workspace import views


def get_session(request: Request) -> Iterator[Session]:
    """A database session for one request."""
    with request.app.state.session_factory() as session:
        yield session


def require_origin(request: Request) -> None:
    """403 where a request names an Origin that is not one of the app's allowed origins; one
    that names none passes."""
    origin = request.headers.get("origin")
    if origin and origin not in request.app.state.settings.allowed_origins:
        raise HTTPException(403, "origin not allowed")


def carries_key(scope) -> bool:
    """Whether a request carries the key this start made: in `X-KOLONI-Key`, or
    `?key=`."""
    key = scope["app"].state.page_key.encode()
    given = (
        Headers(scope=scope).get("x-koloni-key"),
        QueryParams(scope["query_string"]).get("key"),
    )
    # (As bytes: a str holding other than ASCII cannot be compared in constant time.)
    return any(value and hmac.compare_digest(value.encode(), key) for value in given)


def keyed_if_read_by_the_app(request: Request, kind: str) -> None:
    """A document no frame loads (`views.KEYED`) is served on a keyless door
    only with the key all the same (401 without it)."""
    if kind in views.KEYED and not carries_key(request.scope):
        raise HTTPException(401, "open KOLONİ from the link in its window")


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


# A message from anywhere but the app's own page to a chat above Ask.
FROM_NO_PAGE = (
    "This chat is above Ask before changes, so it takes a message only from KOLONİ's own page: "
    "send it from there, or set the chat to Ask before changes first."
)


def from_own_page(request: Request, level: str) -> bool:
    """Whether a message comes from the app's own page. One that says
    nothing of where it is from (an agent's command, say) is never the user's word, and above
    Ask its turn would run with no card: only a chat at Ask (`level`) takes it (403)."""
    own = is_own_page(request)
    if level != "ask" and not own:
        raise HTTPException(403, FROM_NO_PAGE)
    return own
