"""The app's settings (Settings in one place, slices 2 and 3): How agents work, When you're asked,
When the work is done, Limits and money, Memory and web and Notifications - the same in every
project and chat. Changed only from the app's own page; never written into a folder
(`.koloni/`)."""

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_session, require_origin, require_own_origin
from app.db.models import Conversation, Project, now
from app.db.settings_models import AppSettings, app_settings
from app.nights.clock import local_day
from app.shapes.schemas_settings import AppSettingsOut, AppSettingsPatch
from app.toolbox import web

router = APIRouter(
    prefix="/api/settings", tags=["settings"], dependencies=[Depends(require_origin)]
)


def _out(session: Session) -> dict:
    return AppSettingsOut.model_validate(app_settings(session)).model_dump(mode="json")


@router.get("", response_model=AppSettingsOut)
def get_settings(session: Session = Depends(get_session)):
    """The app's settings."""
    return _out(session)


# On the event loop: the open pages are told (`EventBus.emit_transient`) from its thread.
@router.patch("", response_model=AppSettingsOut, dependencies=[Depends(require_own_origin)])
async def patch_settings(
    body: AppSettingsPatch, request: Request, session: Session = Depends(get_session)
):
    """Who changes the files, the follow-up tasks, Full auto's judge, who answers while you are
    away, when a sub-agent asks, the deletes that go without a card, the longest command, what of
    your secrets commands see, what is checked after a change, the budget and the limits, the
    search and the notifications - in every project and chat: the user's to say from the app's own
    page, never a command's that an agent runs against the app's address. Every open chat is
    told."""
    own = app_settings(session)
    was = _out(session)
    sent = body.model_dump(exclude_unset=True)
    if sent.get("fix_rounds") == "until":  # (k-canli-016: until it passes)
        sent["fix_rounds"] = None
    if "check_kinds" in sent:  # (S5a: merged - a kind left out keeps its switch)
        sent["check_kinds"] = {**was["check_kinds"], **sent["check_kinds"]}
    if "after_change" in sent:  # (0162's note of the old switch is said no more: theirs now)
        sent["finish_tests"] = None
    if "search_url" in sent:
        sent["search_url"] = _address(sent["search_url"])
    for name, value in sent.items():
        setattr(own, name, value)
    _day_note(request, session, own, sent, was)
    out = _out(session)  # (before the commit: an answer that cannot be made saves nothing)
    session.commit()
    if out != was:
        if out["max_agents"] != was["max_agents"]:
            request.app.state.runner.let_in()  # there may be room now for agents that wait
        _tell_chats(session, request.app.state.bus, out)
    return out


def _address(sent: str | None) -> str | None:
    address = (sent or "").strip()
    if address and not web.settable(address):
        raise HTTPException(
            422, "search_url must be an http or https address, without a user name or password"
        )
    return address or None


def _day_note(request: Request, session: Session, own: AppSettings, sent: dict, was: dict) -> None:
    if sent.get("notify_desktop") and not web.has_desktop():
        raise HTTPException(422, web.NO_DESKTOP)  # as the tool would say each time
    # As the settings are after this change: a time with nowhere to send it is never kept.
    if own.day_note_at and not own.notify_desktop:
        raise HTTPException(
            422,
            "the day's summary is sent as a desktop notification: keep it on, or empty the "
            "summary's time",
        )
    if own.day_note_at and not was["day_note_at"]:
        # Switched on: a day it was off is no day to send late (`Clock.day_notes`) - in no project.
        yesterday = local_day(now(), request.app.state.clock.zone) - timedelta(days=1)
        for project in session.scalars(select(Project)):
            project.day_note_sent = max(project.day_note_sent or yesterday, yesterday)


def _tell_chats(session: Session, bus, out: dict) -> None:
    """Every chat follows the app's settings: a page open on one, with a folder or none, shows
    them anew.
    shortcut: told to each chat not put away, one at a time; thousands of chats would want one
    app-wide event."""
    for cid in session.scalars(select(Conversation.id).where(Conversation.archived_at.is_(None))):
        bus.emit_transient(cid, "settings.changed", out)
