"""Work its Orchestrator's plan cut short: what can take it up now, the user's "Go on" - with the
same model or another - and their Cancel of the wait for the plan (`app.agent.plan_wait`)."""

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.agent.plan_wait import back_at, cut_at_limit, in_time, lead_now, provider_of
from app.api.conversations import _conversation, refuse_above_shown
from app.api.deps import get_session, require_own_origin
from app.api.usage import over_limit
from app.config import is_local
from app.db.models import Conversation, Provider
from app.llm import plan_fresh
from app.llm.limits import Limits, account, another_account, at_limit, has_room, on_server
from app.llm.providers import TIERS, dashed, down_now, list_providers, mode_of, per_token
from app.shapes.schemas_at_work import GoOnIn, GoOnOut
from app.shapes.serialize import conversation_out
from app.teams.roles import shown_name
from app.told.orchestrator import LIMIT_OVER

router = APIRouter(prefix="/api/conversations/{conversation_id}/go-on", tags=["conversations"])
OWN = [Depends(require_own_origin)]

# KOLONİ's line over an answer the user's press started (frontend `MessageList.UNFOLDED`).
WENT_ON = "You went on with {name}."
PRESSED = "You pressed Go on."
NOTHING = "there is nothing to go on with here now"
NOT_ONE = "that model cannot take the work up now"
STILL_FULL = "{name}'s limit is still reached"


def _can_take(session: Session, left: Provider, to: Provider) -> bool:
    """Whether work may go from `left`, at its limit, to `to`: no other account of the same CLI,
    none paid for by what it writes, none the user's own limits or its state stand against."""
    return not (
        to.enabled is False
        or per_token(to)
        or (on_server(to) and not is_local(to.base_url))  # (whether it is paid for is not known)
        or account(to) == account(left)
        or another_account(left, to, "rate_limited")
        or mode_of(to) == "reads"  # (agy so has no hook: `_lead_wakes`)
        or over_limit(session, to)
        or to.id in down_now(session)
    )


def _has_room(session: Session, limits: Limits, to: Provider, model: str) -> bool:
    """Whether its plan has room for the model - not the account's credits."""
    told = limits.last(to)
    room = has_room(session, to, told, never_ran_is_room=True, model=model)
    return room is not None and not at_limit(told, model)


def _offered(session: Session, limits: Limits, conversation: Conversation) -> dict:
    """What can take up the work its plan cut short (`GoOnOut`)."""
    none = {"same": False, "first": None, "more": []}
    cut, would = cut_at_limit(session, conversation.id), lead_now(session, conversation)
    if cut is None or would is None:
        return none
    left, told = provider_of(session, cut[1]), limits.last(would.provider)
    full = at_limit(told, would.model_id)
    same = not full or in_time(back_at(told, would.model_id)) is not None
    if left is None:
        return none | {"same": same}
    able = [to for to in list_providers(session) if _can_take(session, left, to)]
    if would.source not in ("conversation", "default"):  # (its role says what it runs on)
        if would.provider not in able or not would.model_id or full:
            return none | {"same": same}
        return none | {"first": _named(would.provider, would.model_id)}
    found = [
        (TIERS[::-1].index(row["tier"]) if row.get("tier") in TIERS else len(TIERS), row, to)
        for to in able
        for row in to.models or []
        if row.get("enabled", True)
        and not dashed(row["name"])
        and _has_room(session, limits, to, row["name"])
    ]
    found.sort(key=lambda one: (one[0], one[1].get("order", float("inf"))))  # (the user's order)
    first = found.pop(0) if found and found[0][0] == 0 else None
    return {
        "same": same,
        "first": _named(first[2], first[1]["name"]) if first else None,
        "more": [_named(to, row["name"]) for _tier, row, to in found],
    }


def _named(provider: Provider, model: str) -> dict:
    name = shown_name(provider.name)
    return {"provider_id": provider.id, "provider": name, "model": model}


@router.get("", response_model=GoOnOut)
def offered(conversation_id: str, request: Request, session: Session = Depends(get_session)):
    """What can take up the chat's newest answer, which its Orchestrator's plan cut short."""
    conversation = _conversation(session, conversation_id)
    return _offered(session, request.app.state.providers.limits, conversation)


@router.post("", status_code=204, dependencies=OWN)
async def go_on(
    conversation_id: str, body: GoOnIn, request: Request, session: Session = Depends(get_session)
):
    """The user's press: the work goes on now, on `provider_id`'s `model` - the chat's from then
    on - or on the chat's own; where that one's plan is still full, the work waits for it again. No
    words of theirs: it gives leave for nothing (`Run.woken`)."""
    runner, limits = request.app.state.runner, request.app.state.providers.limits
    conversation = _conversation(session, conversation_id)
    refuse_above_shown(conversation, body.shown_level)
    would = lead_now(session, conversation)
    if would is not None and body.provider_id is None:
        await plan_fresh.met(limits, would.provider)
        session.refresh(conversation)
    can, cut = _offered(session, limits, conversation), cut_at_limit(session, conversation_id)
    if cut is None or would is None:
        raise HTTPException(409, NOTHING)
    said, told = PRESSED, LIMIT_OVER["pressed"]
    if body.provider_id is not None:
        rows = [one for one in (can["first"], *can["more"]) if one is not None]
        to = next(
            (o for o in rows if (o["provider_id"], o["model"]) == (body.provider_id, body.model)),
            None,
        )
        if to is None:
            raise HTTPException(409, NOT_ONE)
        if would.source in ("conversation", "default"):
            conversation.provider_id, conversation.model_id = to["provider_id"], to["model"]
        said = WENT_ON.format(name=f"{to['provider']} · {to['model']}")
    elif at_limit(limits.last(would.provider), would.model_id):
        if runner.wait_again(conversation_id):
            return
        raise HTTPException(409, STILL_FULL.format(name=shown_name(would.provider.name)))
    session.flush()
    why = runner._wake_bound(session, conversation, cut[0].id)
    if why or runner._lead_wakes(session, conversation) is None:
        session.rollback()
        raise HTTPException(409, f"it is over {why}" if why else NOT_ONE)
    session.commit()
    payload = conversation_out(conversation)
    request.app.state.bus.emit(conversation_id, None, "conversation.updated", payload)
    if runner.goes_on(conversation_id, said, told) is not None:
        raise HTTPException(409, NOTHING)


@router.delete("", status_code=204, dependencies=OWN)
async def cancel(conversation_id: str, request: Request):
    """The user's Cancel: nothing of the chat starts by itself when the plan is back."""
    request.app.state.runner.cancel_wait(conversation_id)
