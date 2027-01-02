"""The Judge model: whom KOLONİ's judges ask - Full auto's, and the push question. The
user's choice in Settings, for every project; none chosen, the Fast tier's first
model that answers with no tools (`team.judge_pick`). Beside it, the Advisor model."""

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.api.deps import get_session, require_origin, require_own_origin
from app.db.models import Flag, Provider, UserPreferences
from app.llm.model_client import OwnStop
from app.llm.providers import mode_of
from app.teams.roles import LEAD, find_role
from app.teams.team import (
    JUDGE_CLOSED,
    Entry,
    Would,
    judge_choices,
    judge_chosen,
    judge_listed,
    judge_pick,
    would_run,
)
from app.toolbox import advisor

router = APIRouter(prefix="/api/judge", tags=["judge"], dependencies=[Depends(require_origin)])


class JudgeModel(BaseModel):
    """A model a judge may ask: its provider and name, and whether it is a CLI."""

    provider_id: str
    provider_name: str
    model_id: str
    # Whether it is a CLI: its one-shot start makes each judged command wait for it.
    cli: bool


class JudgeChoice(JudgeModel):
    """A model that may be chosen, with the tier it is of."""

    tier: str


class JudgeOut(BaseModel):
    # The user's choice; null: none (the Fast tier's first).
    """The Judge model setting: the user's choice, whom the judges ask now, and what may be
    chosen."""

    provider_id: str | None
    model_id: str | None
    # Whom the judges ask now: the choice where it may be asked, else the Fast tier's first;
    # null: nobody (Full auto's judge stands aside, and says so in the chat).
    now: JudgeModel | None
    # Whom they ask where none is chosen: the Fast tier's first; where no model has that tier, the
    # fast one of a Claude Code or Codex with no list of models. null: nobody.
    first: JudgeModel | None
    # The user's switch: a chosen model is asked where it is closed to agents too.
    closed_too: bool
    # What may be chosen: of every tier, the models that answer with no tools now.
    choices: list[JudgeChoice]


class JudgeIn(BaseModel):
    """The user's choice of Judge (or Advisor) model; both null: none."""

    provider_id: str | None = Field(default=None, max_length=32)
    model_id: str | None = Field(default=None, max_length=200)


class JudgeChange(JudgeIn):
    """The Judge model, its switch, or both: what is not sent stays."""

    closed_too: bool | None = None


def _model(session: Session, one: Entry, name: str) -> dict:
    """One model as the page is told of it."""
    provider = session.get_one(Provider, one.provider_id)
    return {
        "provider_id": one.provider_id,
        "provider_name": one.name,
        "model_id": name,
        "cli": mode_of(provider) is not None,
    }


def _would(session: Session) -> Would | None:
    """What the Orchestrator would run on, with no chat; None: no provider at all."""
    try:
        return would_run(session, find_role(session, LEAD), None)
    except OwnStop:
        return None


def _choices(session: Session, request: Request, of=judge_choices) -> list[dict]:
    """What may be chosen now (`of`: for the Judge, `judge_listed`), as the page is told of it."""
    would = _would(session)
    return [
        {**_model(session, one, name), "tier": tier}
        for one, name, tier in (of(session, would, request.app.state.providers) if would else [])
    ]


def _judge(session: Session, request: Request) -> dict:
    """The Judge model setting as the page is told of it."""
    providers = request.app.state.providers
    chosen = judge_chosen(session)
    would = _would(session)
    now = judge_pick(session, would, providers, chosen) if would else None
    first = judge_pick(session, would, providers, None) if would else None
    return {
        "provider_id": chosen[0] if chosen else None,
        "model_id": chosen[1] if chosen else None,
        "now": _model(session, *now) if now else None,
        "first": _model(session, *first) if first else None,
        "closed_too": session.get(Flag, JUDGE_CLOSED) is not None,
        "choices": _choices(session, request, judge_listed),
    }


@router.get("", response_model=JudgeOut)
def get_judge(request: Request, session: Session = Depends(get_session)):
    """The Judge model: the user's choice, whom the judges ask now, and what may be chosen."""
    return _judge(session, request)


@router.put("", response_model=JudgeOut, dependencies=[Depends(require_own_origin)])
def put_judge(body: JudgeChange, request: Request, session: Session = Depends(get_session)):
    """The user's Judge model: one of `choices` now, or none (both null: the Fast tier's first);
    and, where `closed_too` is sent, their switch: one closed to agents is asked too."""
    if body.closed_too is not None:
        session.execute(delete(Flag).where(Flag.name == JUDGE_CLOSED))
        if body.closed_too:
            session.add(Flag(name=JUDGE_CLOSED, value="1"))
        session.flush()
    if not body.model_fields_set & {"provider_id", "model_id"}:
        session.commit()
        return _judge(session, request)
    chosen = (body.provider_id, body.model_id) if body.provider_id or body.model_id else None
    offered = _choices(session, request, judge_listed)
    listed = {(one["provider_id"], one["model_id"]) for one in offered}
    if chosen is not None and chosen not in listed:
        raise HTTPException(422, "the Judge model is one of the models listed, or none")
    # (The one row of the user's preferences, made where none is: no words of theirs in it.)
    session.execute(insert(UserPreferences).values(id=1).on_conflict_do_nothing())
    row = session.get_one(UserPreferences, 1)
    row.judge_provider_id, row.judge_model_id = chosen or (None, None)
    session.commit()
    return _judge(session, request)


# --- ask_advisor: the Advisor model, beside the Judge model ---------------------------

advisor_router = APIRouter(
    prefix="/api/advisor", tags=["judge"], dependencies=[Depends(require_origin)]
)


class AdvisorOut(BaseModel):
    # The user's choice; null: none - another provider's than the Orchestrator's (`advisor.pick`).
    """The Advisor model setting: the user's choice and what may be chosen."""

    provider_id: str | None
    model_id: str | None
    # What may be chosen: of every tier, the models that answer with no tools now.
    choices: list[JudgeChoice]


def _advisor(session: Session, request: Request) -> dict:
    """The Advisor model setting as the page is told of it."""
    chosen = advisor.chosen(session)
    return {
        "provider_id": chosen[0] if chosen else None,
        "model_id": chosen[1] if chosen else None,
        "choices": _choices(session, request),
    }


@advisor_router.get("", response_model=AdvisorOut)
def get_advisor(request: Request, session: Session = Depends(get_session)):
    """The Advisor model: the user's choice and what may be chosen."""
    return _advisor(session, request)


@advisor_router.put("", response_model=AdvisorOut, dependencies=[Depends(require_own_origin)])
def put_advisor(body: JudgeIn, request: Request, session: Session = Depends(get_session)):
    """The user's Advisor model: one of `choices` now, or none (both null: another provider's)."""
    chosen = (body.provider_id, body.model_id) if body.provider_id or body.model_id else None
    listed = {(one["provider_id"], one["model_id"]) for one in _choices(session, request)}
    if chosen is not None and chosen not in listed:
        raise HTTPException(422, "the Advisor model is one of the models listed, or none")
    advisor.choose(session, chosen)
    session.commit()
    return _advisor(session, request)


class AdvisorAsks(BaseModel):
    """The most asks of an advisor paid per token in one answer (`advisor.asks_most`, its range
    `advisor.ASKS_RANGE`, written again here and in AppRows.tsx); null: no limit. An advisor on a
    subscription, a plan or this machine is never counted."""

    model_config = ConfigDict(extra="forbid")
    asks_most: int | None = Field(None, ge=1, le=100, strict=True)


@advisor_router.get("/asks", response_model=AdvisorAsks)
def get_advisor_asks(session: Session = Depends(get_session)):
    """The user's most asks of an advisor paid per token in one answer (null: no limit)."""
    return {"asks_most": advisor.asks_most(session)}


@advisor_router.put("/asks", response_model=AdvisorAsks, dependencies=[Depends(require_own_origin)])
def put_advisor_asks(body: AdvisorAsks, session: Session = Depends(get_session)):
    """The user's most asks of an advisor paid per token in one answer; null: no limit."""
    session.merge(Flag(name=advisor.ASKS_FLAG, value=str(body.asks_most or "")))
    session.commit()
    return get_advisor_asks(session)
