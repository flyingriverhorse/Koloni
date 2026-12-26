"""The order in which each tier's models are tried: the user's, set on the Models
page. The tier itself is set on the provider; each tiered model keeps its place as `order`
in its provider's list (app.api.providers._guide)."""

from math import inf

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.deps import get_session, require_own_origin
from app.db.models import Message, Provider
from app.llm import model_notes
from app.llm.providers import TIERS, list_providers
from app.shapes.schemas import TiersIn, TiersOut
from app.shapes.serialize import message_out

router = APIRouter(prefix="/api/tiers", tags=["providers"])


def tiers(providers: list[Provider]) -> dict[str, list[dict]]:
    """Each tier's models in the user's order; those never ordered after them, in the
    providers' order and then each list's (as `app.team.Would.first`)."""
    found: dict[str, list[tuple[float, dict]]] = {tier: [] for tier in TIERS}
    for provider in providers:
        for m in provider.models or []:
            if m.get("tier"):
                found[m["tier"]].append(
                    (
                        m.get("order", inf),
                        {
                            "provider_id": provider.id,
                            "provider_name": provider.name,
                            "model": m["name"],
                            # As the team guide has it (team.guide): passed over when off, or
                            # when
                            # it, or its provider, is switched off.
                            "agents": provider.for_agents
                            and provider.enabled is not False
                            and m.get("agents", True)
                            and m.get("enabled", True),
                        },
                    )
                )
    return {
        tier: [one for _at, one in sorted(rows, key=lambda row: row[0])]
        for tier, rows in found.items()
    }


@router.get("", response_model=TiersOut)
def get_tiers(session: Session = Depends(get_session)):
    """Each tier's models in the user's order."""
    return tiers(list_providers(session))


@router.put("", response_model=TiersOut, dependencies=[Depends(require_own_origin)])
def put_tiers(body: TiersIn, session: Session = Depends(get_session)):
    """The user's order of each tier: exactly the models that have it, each once."""
    providers = list_providers(session)
    now = tiers(providers)
    order: dict[tuple[str, str], int] = {}
    for tier in TIERS:
        told = [(one.provider_id, one.model) for one in getattr(body, tier)]
        if sorted(told) != sorted((one["provider_id"], one["model"]) for one in now[tier]):
            raise HTTPException(
                422, f"the {tier} list has to be exactly the models whose tier is {tier}, each once"
            )
        order.update((key, at) for at, key in enumerate(told))
    for provider in providers:
        # A new list, so the JSON column is seen to change.
        provider.models = [
            {**m, "order": order[(provider.id, m["name"])]} if m.get("tier") else m
            for m in provider.models or []
        ] or None
    session.commit()
    return tiers(providers)


@router.post(
    "/notes/{message_id}/undo", status_code=204, dependencies=[Depends(require_own_origin)]
)
async def undo_model_note(
    message_id: str, request: Request, session: Session = Depends(get_session)
):
    """Undo on KOLONİ's "Noted on …" line: the model's note as it was before, the chat's line marked
    undone - only from the app's own page."""
    message = session.get(Message, message_id)
    if message is None:
        raise HTTPException(404, "no such line")
    try:
        model_notes.undo(session, message)
    except (LookupError, model_notes.Changed) as exc:
        raise HTTPException(404 if isinstance(exc, LookupError) else 409, str(exc)) from None
    session.commit()
    request.app.state.bus.emit(
        message.conversation_id, message.run_id, "message.completed", message_out(message)
    )
