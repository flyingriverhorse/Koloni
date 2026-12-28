"""What the Models page alone asks (`app.api.providers` has the rest): one model's row changed by
itself, and a model's last jobs with why it was picked, from the agents' own records."""

from datetime import datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import literal_column, select
from sqlalchemy.orm import Session

from app.agent.model_gate import listed_as
from app.api.deps import get_session, require_own_origin
from app.api.providers import _cli_says, _copy, _listed, _provider, _stays_off, change_models
from app.api.roles import NEVER_RAN
from app.db.models import Agent, Merge, Provider, Run, now
from app.llm import catalog, own_models
from app.shapes.schemas import AgentStatus, Effort, ProviderModel, ProviderOut, ProviderPatch
from app.teams.record import DAYS
from app.teams.roles import find_role
from app.teams.team import Entry

router = APIRouter(prefix="/api/providers", tags=["models"])
known = APIRouter(prefix="/api/models", tags=["models"])
OWN = [Depends(require_own_origin)]

# The jobs shown of a model; the count beside them is of all of them.
JOBS = 5


class ModelJob(BaseModel):
    agent_id: str
    conversation_id: str
    run_id: str
    role_name: str
    job: str | None
    task: str | None
    effort: Effort | None
    # Its opener's own words for the pick; None: none given.
    why: str | None
    # How the model came to it where its opener named none: its role's own model, an agent gone on
    # with, or the next of its tier's order. None: named, or not on record.
    by: Literal["role", "goes_on", "order"] | None
    chosen: bool
    status: AgentStatus
    stopped_by_koloni: bool
    # What became of its changes ("applied", "rejected", ...: `Merge.status`); None: none asked for.
    taken: str | None
    created_at: datetime


class ModelLately(BaseModel):
    days: int
    count: int
    jobs: list[ModelJob]


class ModelKnown(BaseModel):
    provider_id: str
    name: str
    # The window its cell shows: its CLI's own, else the catalogue's; None: not known.
    window: int | None
    # models.dev says it is being retired.
    retired: bool


class ModelsKnown(BaseModel):
    # The notes a catalogue fill writes by tier: nobody's own word on a model.
    stock_notes: list[str]
    models: list[ModelKnown]


@known.get("/known", response_model=ModelsKnown)
def models_known(request: Request, session: Session = Depends(get_session)):
    """What every cell of the page shows of its model with nobody asked, and what tells the
    user's own words from the catalogue's."""
    copy = _copy(request)
    models = []
    for provider in session.scalars(select(Provider)):
        for row in provider.models or []:
            told, said = catalog.facts(
                provider.kind, provider.base_url, row["name"], copy, provider.name
            )
            _cli_says(provider, row["name"], told, said)
            models.append(
                {
                    "provider_id": provider.id,
                    "name": row["name"],
                    "window": told.get("own_window") or told["context_window"],
                    "retired": told["deprecated"] is True,
                }
            )
    return {"stock_notes": list(catalog.NOTES.values()), "models": models}


@router.patch("/{provider_id}/model", response_model=ProviderOut, dependencies=OWN)
async def patch_model(
    provider_id: str, body: ProviderModel, session: Session = Depends(get_session)
):
    """Change one model of the provider's list: only what is sent, every other row as it is kept
    now - a page open for a while writes nothing old over them. 404 for one not on the list."""
    provider = _provider(session, provider_id)
    _stays_off(provider, ProviderPatch(enabled=True))
    if not any(row["name"] == body.name for row in provider.models or []):
        raise HTTPException(404, "that model is not on the provider's list")
    change_models(provider, [body])
    _listed(provider)
    provider.updated_at = now()
    session.commit()
    return provider


def _by(session: Session, agent: Agent, cid: str) -> str | None:
    """How the model came to a job whose opener named none.
    shortcut: a role's own model is read from the role as it is now; keep it on the agent's row if
    a role changed since is ever seen telling it wrong."""
    if agent.chosen:
        return None
    if agent.continues_id:
        return "goes_on"
    role = find_role(session, agent.role_name, cid)
    if role is not None and role.provider_id:
        return "role"
    return "order" if agent.tier else None


@router.get("/{provider_id}/lately", response_model=ModelLately)
def lately(provider_id: str, model: str, session: Session = Depends(get_session)):
    """The last jobs agents were given on this model, and how many in `DAYS` days: as recorded, no
    score made of them."""
    provider = _provider(session, provider_id)
    row = own_models.row_of(provider, model) or {}
    names = {model, row.get("resolved")} - {None}
    # (All of its list, not the guide's: a model closed to agents since had its jobs all the same.)
    every = Entry(
        provider_id=provider.id,
        name=provider.name,
        kind=provider.kind,
        runs="",
        note=None,
        models=tuple((one["name"], None) for one in provider.models or []),
        default=None if provider.models else provider.default_model,
    )
    agents = [
        agent
        for agent in session.scalars(
            select(Agent)
            .where(
                Agent.depth > 0,
                Agent.status.not_in(NEVER_RAN),
                Agent.provider_name == provider.name,
                Agent.created_at >= now() - timedelta(days=DAYS),
            )
            .order_by(Agent.created_at.desc(), literal_column("agents.rowid").desc())
        )
        if agent.model_id in names or listed_as(every, agent.model_id, agent.model_from) == model
    ]
    shown = agents[:JOBS]
    of_runs = select(Run.id, Run.conversation_id).where(Run.id.in_([a.run_id for a in shown]))
    chats = {run: chat for run, chat in session.execute(of_runs)}
    of_merges = (
        select(Merge.agent_id, Merge.status)
        .where(Merge.agent_id.in_([a.id for a in shown]))
        .order_by(Merge.created_at)  # (the last one's word counts)
    )
    taken = {agent: status for agent, status in session.execute(of_merges)}
    return {
        "days": DAYS,
        "count": len(agents),
        "jobs": [
            {
                "agent_id": agent.id,
                "conversation_id": chats[agent.run_id],
                "run_id": agent.run_id,
                "role_name": agent.role_name,
                "job": agent.job,
                "task": (agent.task or "")[:300] or None,
                "effort": agent.effort,
                "why": agent.chosen_why,
                "by": _by(session, agent, chats[agent.run_id]),
                "chosen": agent.chosen,
                "status": agent.status,
                "stopped_by_koloni": agent.stopped_by_koloni,
                "taken": taken.get(agent.id),
                "created_at": agent.created_at,
            }
            for agent in shown
        ],
    }
