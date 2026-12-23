"""Asking a model once, with no tools, for KOLONİ's own small requests from the page (the To-do
draft): whom it is asked of, in turn (`askers`), and the asking (`ask_in_turn`)."""

from time import monotonic

from fastapi import HTTPException, Request
from sqlalchemy import literal_column, select
from sqlalchemy.orm import Session

from app.api.usage import over_limit
from app.config import is_local
from app.db.models import Agent, Conversation, Provider, Run
from app.llm.model_client import UNREACHABLE, ModelUnavailable
from app.llm.providers import LIST_DOWN_SECONDS, TIERS, ask_own, down_now, looked_down, mode_of
from app.llm.providers import Refused as RefusedClient
from app.teams.roles import LEAD, find_role
from app.teams.team import askable, would_run

NO_MODEL = "There is no model to ask: add a provider on the Models page."
# Models that can be had, and none of them talks with its tools off.
NO_ONE = (
    "There is no model to ask: give a model a tier on the Models page, or pick a model in the chat."
)
# ...or every one there is was passed over as not running (`down_now`), and how to fix it.
START = "Start {names} on the Models page, give a model a tier there, or pick a model in the chat."
NOT_RUNNING = "There is no model to ask: {names} {are} not running. {fix}"


def chat_of(
    session: Session, conversation_id: str | None, project_id: str | None = None
) -> Conversation | None:
    """The chat the page is open on: its Orchestrator's model is asked - the one
    its model picker chose. None - none given, gone, or not of the page's project: as before."""
    chat = session.get(Conversation, conversation_id) if conversation_id else None
    return chat if chat is not None and project_id in (None, chat.project_id) else None


def writer(
    session: Session, conversation: Conversation | None = None
) -> tuple[Provider, str | None] | str:
    """The Lead's model - in `conversation`, the one that chat picked -, which "Or write it" asks
    - or why it cannot be asked now. What the page shows and what the request does are this one
    answer."""
    try:
        would = would_run(session, find_role(session, LEAD), conversation)
    except ModelUnavailable:
        return NO_MODEL
    if would.refused:
        return str(would.refused)
    over = over_limit(session, would.provider)
    if over:
        return f"The Orchestrator's model is {over}."
    return would.provider, would.model_id


# Whom a draft is asked of, and how the page names it: (provider, model, "Balanced: Local · x").
Asked = tuple[Provider, str | None, str]


def askers(
    session: Session,
    providers,
    tier: str,
    conversation: Conversation | None = None,
    project_id: str | None = None,
) -> list[Asked] | str:
    """Whom a draft is asked of, in turn, each once: each model of `tier` the Lead may pick, as
    KOLONİ's other small requests go (`askable`: not one whose provider looked down when last
    read - a local model server not running -), then the other tiers' (fast, balanced,
    strongest); then the Lead's own in the chat the page is on (`writer`: that chat's model
    picker, so a chat that runs on another provider than the app's default is asked on that
    one, even where the default's server is not running); then the model the newest chat ran on.
    Never a CLI that keeps its tools, nor one past its provider's limit. A string: why nobody
    is asked."""
    try:
        would = would_run(session, find_role(session, LEAD), conversation)
    except ModelUnavailable:
        return NO_MODEL
    found: dict[tuple[str, str | None], Asked] = {}
    down = down_now(session)  # (a local server not running, as a tier passes it over)
    passed: list[str] = []

    def add(provider: Provider, model: str | None, label: str) -> None:
        key = (provider.id, model or provider.default_model)
        # (A model not named stands for whichever its provider gives: one already asked of it.)
        again = key in found or key[1] is None and any(one[0] == provider.id for one in found)
        if provider.id in down and provider.name not in passed:
            passed.append(provider.name)
        if (
            not again
            and provider.id not in down
            and not over_limit(session, provider)
            and _talks(session, providers, provider, model)
        ):
            named = model or provider.default_model or "its default model"
            found[key] = (provider, model, f"{label}: {provider.name} · {named}")

    for one in (tier, *(other for other in TIERS if other != tier)):
        for entry, model in askable(session, would, providers, one):
            add(session.get_one(Provider, entry.provider_id), model, one.capitalize())
    can = writer(session, conversation)
    if not isinstance(can, str):
        add(*can, "the Orchestrator's model")
    if (newest := _newest_chats(session, project_id)) is not None:
        add(*newest, "the newest chat's model")
    if found:
        return list(found.values())
    if passed:
        return NOT_RUNNING.format(
            names=" and ".join(passed),
            are="is" if len(passed) == 1 else "are",
            fix=START.format(names=" and ".join(passed)),
        )
    return can if isinstance(can, str) else NO_ONE


def _talks(session: Session, providers, provider: Provider, model: str | None) -> bool:
    """`askable`'s rule for a model asked outside a tier: a CLI at work with its own tools speaks
    with them off - one that still has them then is passed over; and one that may not run at all
    (`Refused`: switched off, or a kind no longer run) talks not."""
    client = providers.client(provider, model)
    if isinstance(client, RefusedClient):
        return False
    if getattr(client, "native", False):
        client = client.talker()
    return not getattr(client, "native", False)


def _newest_chats(
    session: Session,
    project_id: str | None = None,
) -> tuple[Provider, str | None] | None:
    """The model the newest chat's Orchestrator ran on, as it was last used - of `project_id`'s
    chats where a project asks (its text goes to no model only another project's chat used);
    None: no chat ran, or its provider is gone."""
    of_project = (
        []
        if project_id is None
        else [
            Agent.run_id.in_(
                select(Run.id)
                .join(Conversation, Conversation.id == Run.conversation_id)
                .where(Conversation.project_id == project_id)
            )
        ]
    )
    lead = session.scalars(
        select(Agent)
        .where(Agent.depth == 0, Agent.provider_name.is_not(None), *of_project)
        .order_by(Agent.created_at.desc(), literal_column("agents.rowid").desc())
        .limit(1)
    ).first()
    provider = (
        session.scalar(select(Provider).where(Provider.name == lead.provider_name))
        if lead is not None
        else None
    )
    return (provider, lead.model_id) if provider is not None and lead is not None else None


async def asked_once(
    request: Request,
    provider: Provider,
    model: str | None,
    messages: list[dict],
    project_id: str | None = None,
) -> tuple[str, str]:
    """`messages` asked once, with no tools: what was said, and by which model. ModelUnavailable
    says why the provider did not answer, its key masked."""
    client = request.app.state.providers.client(provider, model)
    try:
        model = model or (await client.info()).model_id  # as the Lead learns its own
        said, answer = await ask_own(
            request.app.state.session_factory,
            (provider.name, mode_of(provider)),
            client,
            model,
            messages,
            project_id=project_id,
        )
    except ModelUnavailable as exc:
        reason = str(exc)
        raise ModelUnavailable(
            reason.replace(provider.api_key, "[key]") if provider.api_key else reason
        ) from None
    return said, getattr(answer, "model", None) or model


async def ask_in_turn(
    request: Request,
    session: Session,
    can: list[Asked],
    messages: list[dict],
    project_id: str | None = None,
) -> tuple[Provider, str, str]:
    """`messages` asked of `askers`' models in turn (`asked_once`) until one answers: by whom,
    what it said, and its model. A local server not running is passed over for each of its
    models, here and by a tier's pick for a while (one started later is asked again); with none
    answering, a 502 names each one asked and why."""
    tried: list[str] = []
    stopped: set[str] = set()
    for provider, model, _named in can:
        if provider.id in stopped:
            continue
        try:
            said, model_id = await asked_once(request, provider, model, messages, project_id)
            return provider, said, model_id
        except ModelUnavailable as exc:
            reason = str(exc)
            if is_local(provider.base_url) and reason.startswith(UNREACHABLE):
                looked_down(session)[provider.id] = (
                    "not answering",
                    monotonic() + LIST_DOWN_SECONDS,
                )
                reason = "not running"
                stopped.add(provider.id)
            tried.append(f"{provider.name}{f' · {model}' if model else ''} ({reason})")
    # (how to fix it, in KOLONİ's words)
    names = [one.name for one in session.scalars(select(Provider).where(Provider.id.in_(stopped)))]
    fix = (
        START.format(names=" and ".join(names))
        if names
        else ("Give a model a tier on the Models page, or pick a model in the chat.")
    )
    raise HTTPException(502, f"No model answered: {', '.join(tried)}. {fix}")
