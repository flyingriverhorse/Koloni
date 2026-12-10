"""The one gate between an agent KOLONİ starts and the user's list of models for agents.

A provider whose models are listed (the Models page) starts an agent only on a model of that
list that agents may use ("Agents may use") and that is switched on (`on_list`). No model at
all - a CLI's own default, which KOLONİ does not choose and cannot see - is not on it: the
list's model of the agent's tier is taken (`Would.tried`, the tier's order the user set), and
where the list has none the agent is not started and its opener is told so (`for_agent`). A
provider with no list runs as before. The Orchestrator's own model - the chat's, the user's
pick - is no agent's and is not held here; nor is a model the user chose for KOLONİ's judges
or for learning."""

import json
import re
from dataclasses import replace

from app.db.models import Agent, Provider, Role
from app.llm.providers import CLI_KINDS, ClosedToAgents, NotListed
from app.teams.roles import shown_name
from app.teams.team import CLOSED_TO_AGENTS, PICK_AN_OPEN_ONE, Entry, Would, guide, tier_for
from app.toolbox.tools import NOT_A_MODEL

# Said where a provider would run on its own default, which its list does not hold.
NO_MODEL_LISTED = (
    "{role} can't open: {provider} would run on its own default model, which is not on its list "
    'of models for agents, and that list has no {tier}model for it. Tick "Agents may use" for '
    "one on the Models page."
)
# On an agent's row (`Agent.effort_note`) where its provider reported another model
# (`reported_off`).
ASKED_FOR = "Asked for {asked}; {provider} reported running on {model}."


def on_list(provider: Provider, model: str | None) -> bool:
    """Whether an agent may be started on this model of this provider: the provider lists no
    models, or this one is on its list, open to agents and switched on - or it is the provider's
    Default model, set by the user, which no row of the list closes (as the team guide offers it,
    `Entry.allows`). None (a CLI's own default, which KOLONİ does not know) is on no list."""
    rows = provider.models or []
    if not rows:
        return True
    if model is None:
        # shortcut: a model server given no name serves its own, as before (`stand_in` names one
        # for a CLI alone); hold it here too if a server is seen serving one off the list.
        return provider.kind not in CLI_KINDS
    row = next((one for one in rows if one["name"] == model), None)
    if row is None:
        return model == provider.default_model
    return bool(row.get("agents", True) and row.get("enabled", True))


def for_agent(
    would: Would,
    role: Role | None,
    provider: Provider,
    model: str | None,
    tier: str | None = None,
    refused: NotListed | None = None,
) -> tuple[str | None, NotListed | None]:
    """The model an agent of `role` is started on at `provider`, and why it may not be (None: it
    may). Called by everything that starts an agent, just before its client is made. `model`: what
    it would be started on; None, the CLI's own default, becomes the list's first model of `tier`
    (the opener's, else the role's own by `tier_for`). `refused`: a reason found before, kept."""
    if refused is not None or role is None or on_list(provider, model):
        return model, refused
    try:
        wanted = tier_for(role, tier)
    except ValueError:  # (a tier its rule no longer allows: the role's own)
        wanted = tier_for(role)
    if model is None and wanted:
        listed = replace(would, pick_from=guide([provider])).tried(wanted, blocked_too=True)
        if listed:
            return listed[0][1], None
    shown = shown_name(provider.name)
    said = (
        CLOSED_TO_AGENTS.format(
            role=shown_name(role.name),
            what=f"{shown}'s {json.dumps(model, ensure_ascii=False)} is not",
        )
        if model
        else NO_MODEL_LISTED.format(
            role=shown_name(role.name), provider=shown, tier=f"{wanted} " if wanted else ""
        )
    )
    return model, ClosedToAgents(said, said + (PICK_AN_OPEN_ONE if would.pick_from else ""))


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


def _holds(reported: str, listed: str) -> bool:
    """Whether a model name a provider reported holds a listed name whole, part by part: "tiny" in
    "brook-tiny-5-5", "tiny-5" in "tiny-5-20261001" - not "tiny" in "tinyer"."""
    split = re.compile(r"[-_:/@\s]+")
    have, want = split.split(reported.casefold()), split.split(listed.casefold())
    return any(have[at : at + len(want)] == want for at in range(len(have) - len(want) + 1))


def reported_off(provider: Provider | None, asked: str | None, reported: str) -> str | None:
    """What an agent's row says where its provider reported running on another model than the one
    asked for, and one that holds no name its list lets agents use - a CLI's own swap, which no
    gate sees before the run: "Asked for tiny; Brook reported running on brook-vast-5-5." None
    where nothing was asked by name, the provider lists no models, or the name is a form of a
    listed one ("brook-tiny-5-5" for "tiny", `_holds`)."""
    if provider is None or not asked or reported == asked or not provider.models:
        return None
    names = [one["name"] for one in provider.models if on_list(provider, one["name"])]
    if any(_holds(reported, name) for name in [*names, asked]):
        return None
    return ASKED_FOR.format(asked=asked, provider=shown_name(provider.name), model=reported)


def listed_as(entry: Entry, model: str | None, model_from: str | None) -> str | None:
    """The name on a provider's list (`entry`) that an earlier agent asks for again, from what its
    row says it ran on: the name as listed; Copilot's auto or fusion (what it asked for, not the
    model that picked); a name its CLI reported in a longer form of a listed one ("brook-tiny-5-5"
    for "tiny"), where it holds exactly one. None: no name of the list - one read from a CLI's own
    settings, the words that stand for its own default, or one the list does not hold.
    shortcut: the longer form is matched by its parts, not by a table of each CLI's names; add one
    if a CLI is seen reporting a name that holds none of its listed one."""
    routed = model_from in ("auto", "fusion")
    asked = model_from if routed else model
    if not asked or asked in NOT_A_MODEL or not (routed or model_from is None):
        return None
    if entry.allows(asked):
        return asked
    held = [name for name in entry.selectable() if _holds(asked, name)]
    return held[0] if len(held) == 1 else None
