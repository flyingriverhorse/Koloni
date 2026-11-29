"""The app's settings (Settings in one place, slice 2): How agents work and When you're asked, the
same in every project and chat. Changed only from the app's own page; never written into a
folder (`.koloni/`)."""

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_session, require_origin, require_own_origin
from app.db.models import Conversation, now
from app.db.settings_models import app_settings
from app.shapes.schemas_settings import AppSettingsOut, AppSettingsPatch

router = APIRouter(
    prefix="/api/settings", tags=["settings"], dependencies=[Depends(require_origin)]
)


def _out(session: Session) -> dict:
    return AppSettingsOut.model_validate(app_settings(session)).model_dump(mode="json")


@router.get("", response_model=AppSettingsOut)
def get_settings(session: Session = Depends(get_session)):
    """The app's settings, and what migration 0200 kept where the projects had differed."""
    return _out(session)


# On the event loop: the open pages are told (`EventBus.emit_transient`) from its thread.
@router.patch("", response_model=AppSettingsOut, dependencies=[Depends(require_own_origin)])
async def patch_settings(
    body: AppSettingsPatch, request: Request, session: Session = Depends(get_session)
):
    """Who changes the files, the follow-up tasks, Full auto's judge, who answers while you are
    away, when a sub-agent asks, the deletes that go without a card, the longest command and what
    of your secrets commands see - in every project and chat: the user's to say from the app's own
    page, never a command's that an agent runs against the app's address. Every open chat is
    told."""
    own = app_settings(session)
    changed = False
    for name, value in body.model_dump(exclude_none=True).items():
        changed |= getattr(own, name) != value
        setattr(own, name, value)
    out = _out(session)  # (before the commit: an answer that cannot be made saves nothing)
    session.commit()
    if changed:
        _tell_chats(session, request.app.state.bus, out)
    return out


@router.post(
    "/merged/seen", response_model=AppSettingsOut, dependencies=[Depends(require_own_origin)]
)
def merged_seen(session: Session = Depends(get_session)):
    """The user's OK to what Settings said of the projects' values merged: not said again. The
    first OK's time is kept; what was merged too (going back to 0199 gives it back)."""
    own = app_settings(session)
    own.merged_seen_at = own.merged_seen_at or now()
    out = _out(session)  # (before the commit, as the PATCH's)
    session.commit()
    return out


def _tell_chats(session: Session, bus, out: dict) -> None:
    """Every chat follows the app's settings: a page open on one, with a folder or none, shows
    them anew.
    shortcut: told to each chat not put away, one at a time; thousands of chats would want one
    app-wide event."""
    for cid in session.scalars(select(Conversation.id).where(Conversation.archived_at.is_(None))):
        bus.emit_transient(cid, "settings.changed", out)
