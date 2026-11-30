"""The app's settings: How agents work - what a new chat starts with too -, When you're asked,
When the work is done, Limits and money, Memory and web and Notifications - the same in every
project and chat. Changed only from the app's own page; never written into a folder
(`.koloni/`)."""

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_session, require_origin, require_own_origin
from app.api.providers import _model
from app.db.models import Conversation, Project, Provider, now
from app.db.settings_models import AppSettings, app_settings
from app.nights.clock import local_day
from app.shapes.schemas_settings import AppSettingsOut, AppSettingsPatch
from app.toolbox import web

router = APIRouter(
    prefix="/api/settings", tags=["settings"], dependencies=[Depends(require_origin)]
)


def _out(session: Session) -> dict:
    """The app's settings as the page is told of them."""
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
    search and the notifications, what a new chat starts with - in every project and chat: the
    user's to say from the app's own page, never a command's that an agent runs against the app's
    address. Every open chat is told."""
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
    _new_chat_model(session, own, sent)
    for name, value in sent.items():
        setattr(own, name, value)
    _day_note(request, session, own, sent, was)
    out = _out(session)  # (before the commit: an answer that cannot be made saves nothing)
    session.commit()
    if "max_agents" in sent:
        request.app.state.runner.let_in()  # there may be room now for agents that wait
    if out != was:
        _tell_chats(session, request.app.state.bus, out)
    return out


def _new_chat_model(session: Session, own: AppSettings, sent: dict) -> None:
    """A new chat's model, set in `sent` before it is saved as a chat's is
    (`providers.apply_choice`): a provider that is there - one that is not is refused, but the one
    saved now (GET's answer sent back as it is, its provider deleted since); a provider sent with no
    model, its default (none); null, the Models page's first, and no model. A model is named as a
    chat's (`_model`), and only with a provider (422)."""
    if "new_chat_provider_id" in sent:
        provider = sent["new_chat_provider_id"]
        if provider is None and sent.get("new_chat_model_id") is not None:
            raise HTTPException(422, "a new chat's model is named with its provider")
        if provider not in (None, own.new_chat_provider_id) and not session.get(Provider, provider):
            raise HTTPException(422, "unknown provider")
        sent.setdefault("new_chat_model_id", None)
    if "new_chat_model_id" in sent:
        provider = sent.get("new_chat_provider_id", own.new_chat_provider_id)
        if provider is None and sent["new_chat_model_id"] is not None:
            raise HTTPException(422, "a new chat's model is named with its provider")
        sent["new_chat_model_id"] = _model(sent["new_chat_model_id"])


def _address(sent: str | None) -> str | None:
    """The search address, trimmed; None where empty; 422 unless it is an http or https address
    with a host and no user name or password, at most 500 characters."""
    address = (sent or "").strip()
    if address and not web.settable(address):
        raise HTTPException(
            422, "search_url must be an http or https address, without a user name or password"
        )
    return address or None


def _day_note(request: Request, session: Session, own: AppSettings, sent: dict, was: dict) -> None:
    """422 for desktop notifications asked for where the machine has none, and for a day's summary
    time with desktop notifications off. Switching the summary on marks each project's yesterday
    as sent: a day it was off is not sent late."""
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
