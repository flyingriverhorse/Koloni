"""The one gate between an agent KOLONİ starts and the user's list of models for agents.

A provider whose models are listed (the Models page) starts an agent only on a row of that list
that agents may use ("Agents may use") and that is switched on (`on_list`, which the team guide
offers by too). The provider's Default model is no exception, and no model at all - a CLI's own
default, a model server's first, which KOLONİ does not choose and cannot see - is not on it: the
list's model of the agent's tier is taken (`Would.tried`, the tier's order the user set), else
the Default where it is such a row, else the list's first such row; only where the list has
none is the agent not started, and its opener is told what to do about it (`for_agent`). A
provider with no list runs as before. The Orchestrator's own model - the
chat's, the user's pick - is no agent's and is not held here; nor is a model the user chose for
KOLONİ's judges or for learning, a role run inside a CLI by the CLI itself (`_inside_roles`), or
a CLI's web search (`providers.search_clients`)."""

import json
import re
from dataclasses import replace

from sqlalchemy.orm import Session

from app.db.models import Agent, Conversation, Provider, Role
from app.llm.providers import ClosedToAgents, NotListed
from app.teams.roles import shown_name
from app.teams.team import (
    CLOSED_TO_AGENTS,
    PICK_AN_OPEN_ONE,
    Entry,
    Would,
    guide,
    on_list,
    tier_for,
    would_run,
)
from app.toolbox.tools import NOT_A_MODEL

# Said where an agent would run on no row of its provider's list, with what the user does about it.
NOT_ON_LIST = (
    "{role} can't open: {provider}'s {model} is not on its list of models for agents. Add it to "
    "that list on the Models page."
)
NO_MODEL_LISTED = (
    "{role} can't open: {provider} would run on {what}, which is not on its list of models for "
    "agents, and {lacks}"
)
NONE_OPEN = (
    'that list has no model agents may use. Tick "Agents may use" for one on the Models page.'
)
# Said with an agent's reason, and by the table of who uses what, where no model was named and
# its tier had none on the list. The page knows it by its start (`ModelCards.FIRST_ALLOWED`).
TOOK_FIRST = "the first model allowed for agents on {provider}: no model is named for it{lacks}"
NO_TIER_THERE = ", and none of {provider}'s models for agents has the {tier} tier"
# On an agent's row (`Agent.effort_note`) where its provider reported another model
# (`reported_off`).
ASKED_FOR = "Asked for {asked}; {provider} reported running on {model}."


def for_agent(
    would: Would,
    role: Role | None,
    provider: Provider,
    model: str | None,
    tier: str | None = None,
    refused: NotListed | None = None,
) -> tuple[str | None, NotListed | None, str | None]:
    """The model an agent of `role` is started on at `provider`, why it may not be (None: it may),
    and why it is the list's first (`TOOK_FIRST`, said with its reason; None: it is not). Called
    by everything that starts an agent, just before its client is made, and by the table of who
    uses what. `model`: what it would be started on. None, or the provider's Default where that
    is no row of its list (what its provider alone gives), becomes, in this order: the list's
    first model of `tier` (the opener's, else the role's own by `tier_for`), the Default where it
    is a row agents may use, the list's first row agents may use in the user's order - refused
    only where the list has none. `refused`: a reason found before, kept."""
    if refused is not None or role is None or on_list(provider, model):
        return model, refused, None
    try:
        wanted = tier_for(role, tier)
    except ValueError:  # (a tier its rule no longer allows: the role's own)
        wanted = tier_for(role)
    rows = provider.models or []
    unnamed = model is None or (
        model == provider.default_model and all(m["name"] != model for m in rows)
    )
    open_ones = guide([provider])
    shown, named = shown_name(provider.name), json.dumps(model, ensure_ascii=False)
    if unnamed:
        listed = (
            replace(would, pick_from=open_ones).tried(wanted, blocked_too=True) if wanted else []
        )
        if listed:
            return listed[0][1], None, None
        if on_list(provider, provider.default_model):
            return provider.default_model, None, None
        if open_ones and open_ones[0].models:
            first = open_ones[0].models[0][0]
            lacks = NO_TIER_THERE.format(provider=shown, tier=wanted) if wanted else ""
            return first, None, TOOK_FIRST.format(provider=shown, lacks=lacks)
        what = f"its Default model {named}" if model else "its own default model"
        said = NO_MODEL_LISTED.format(
            role=shown_name(role.name), provider=shown, what=what, lacks=NONE_OPEN
        )
    elif any(m["name"] == model for m in rows):  # (a row agents may not use)
        said = CLOSED_TO_AGENTS.format(role=shown_name(role.name), what=f"{shown}'s {named} is not")
    else:
        said = NOT_ON_LIST.format(role=shown_name(role.name), provider=shown, model=named)
    return model, ClosedToAgents(said, said + (PICK_AN_OPEN_ONE if would.pick_from else "")), None


def carried(
    session: Session, role: Role, conversation: Conversation, past: Agent, tools: list[str]
) -> tuple[Would, str | None]:
    """Where an agent gone on with (`past`, its row) runs, and the tier it is given again
    (`tier_carried`) - where that tier still has a model for it (`Would.source` "tier"); else
    where a fresh agent of its role, given no tier, runs: never the conversation's model for a
    tier the user since emptied."""
    tier = tier_carried(role, past)
    would = would_run(session, role, conversation, tools=tools, tier=tier)
    if tier is not None and would.source != "tier":
        return would_run(session, role, conversation, tools=tools), None
    return would, tier


def tier_carried(role: Role, past: Agent) -> str | None:
    """The tier an agent gone on with (`past`, its row) is given again: the tier of the model it
    was opened on, where its role's rule still allows it and the role has no list of models of its
    own (which comes first where its opener gives no tier). None: what its role gives with none -
    also for a model its opener picked, which goes on as a pick, asked about (`_ran_on_before`)."""
    if past.chosen or not past.tier or role.models:
        return None
    try:
        return tier_for(role, past.tier)
    except ValueError:
        return None


def _tails(reported: str, listed: str) -> list[list[str]]:
    """Where a model name a provider reported holds a listed name whole, part by part, what
    follows it there: "tiny" in "brook-tiny-5-5" ([5, 5]), "tiny-5" in "tiny-5-20261001" - not
    "tiny" in "tinyer". Empty: it holds it nowhere."""
    split = re.compile(r"[-_:/@\s]+")
    have, want = split.split(reported.casefold()), split.split(listed.casefold())
    return [
        have[at + len(want) :]
        for at in range(len(have) - len(want) + 1)
        if have[at : at + len(want)] == want
    ]


def _dated(reported: str, listed: str) -> bool:
    """Whether a reported name is a listed one with at most a version or a date after it, in
    digits: "claude-haiku-4-5-20251001" for "haiku" - not "gpt-6-pro" or "gpt-6-mini" for
    "gpt-6", which are other models."""
    return any(all(part.isdigit() for part in tail) for tail in _tails(reported, listed))


def reported_off(provider: Provider | None, asked: str | None, reported: str) -> str | None:
    """What an agent's row says where its provider reported running on another model than the one
    asked for - a CLI's own swap, which no gate sees before the run: "Asked for tiny; Brook
    reported running on brook-vast-5-5." None where nothing was asked by name, the provider lists
    no models, or the name is a form of the one asked for ("brook-tiny-5-5" for "tiny",
    `_dated`) - not of another row, listed or not."""
    if provider is None or not asked or not provider.models or _dated(reported, asked):
        return None
    return ASKED_FOR.format(asked=asked, provider=shown_name(provider.name), model=reported)


def listed_as(entry: Entry, model: str | None, model_from: str | None) -> str | None:
    """The name on a provider's list (`entry`) that an earlier agent asks for again, from what its
    row says it ran on: the name as listed; Copilot's auto or fusion (what it asked for, not the
    model that picked; auto is fusion where the list has fusion and no auto); a name its CLI
    reported in a longer form of a listed one ("brook-tiny-5-5" for "tiny"), where it holds exactly
    one and only a version or a date follows it (`_dated`).
    None: no name of the list - one read from a CLI's own settings, the words that stand for its
    own default, or one the list does not hold.
    shortcut: the longer form is matched by its parts, not by a table of each CLI's names; add one
    if a CLI is seen reporting a listed model by a name that is not it with digits after."""
    routed = model_from in ("auto", "fusion")
    asked = model_from if routed else model
    if asked == "auto" and not entry.allows("auto") and entry.allows("fusion"):
        asked = "fusion"  # (its row became fusion's: migration 0215)
    if not asked or asked in NOT_A_MODEL or not (routed or model_from is None):
        return None
    if entry.allows(asked):
        return asked
    held = [name for name in entry.selectable() if _tails(asked, name)]
    return held[0] if len(held) == 1 and _dated(asked, held[0]) else None
