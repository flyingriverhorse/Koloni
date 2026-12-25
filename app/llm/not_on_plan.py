"""A model its CLI says this account cannot use: read in its own words, and its row switched off
on the provider's list with why (`off_why`), so that no agent is offered it or begins with it.
Never for a used-up plan, an outage or a name nobody knows: only these words are read."""

import re

from sqlalchemy.orm import Session

from app.db.models import Provider, now
from app.llm.copilot_offers import LISTED_REFUSED, offered
from app.llm.limits import account
from app.llm.providers import list_providers
from app.teams.roles import shown_name

# Copilot's words (B-396, live) and Codex's (its turn's error, live 26 Dec 2026), wherever they
# stand: a step's failure says them after its CLI's name.
# shortcut: Claude Code's "may not exist or you may not have access to it" says a wrong name too,
# and agy's words were not seen: neither is read; add one that says the account alone.
_SAID = {
    "copilot_cli": re.compile(
        r'Error: Model "([^"]+)" from --model flag is not available'
        r"|Copilot can't use (\S+) on your account"
    ),
    "codex_cli": re.compile(
        r"The '([^']+)' model is not supported when using Codex with a ChatGPT account"
    ),
}
# Why a model was switched off, on its row on the Models page.
REFUSED_OFF = "Not on your plan: {provider} refused it"
# ...on Codex, whose list is its app's and not the account's (`again`).
TRY_AGAIN = "; Check lets it be tried again"
# ...where it was the one model of the list still on: the provider is in no tier from then on.
REFUSED_LAST = " - it was this provider's only model, so no tier uses it now"


def refused(provider: Provider, model: str | None, said: str) -> bool:
    """Whether `said` is the provider's CLI refusing `model` (its default where none was named) as
    not on the account."""
    named = model or provider.default_model
    found = _SAID[provider.kind].search(said) if provider.kind in _SAID else None
    return bool(named and found and named in found.groups())


def switch_off(session: Session, provider: Provider, model: str) -> None:
    """`model` switched off, as the Models page's On does, on every provider of this account: the
    user may switch it back on, and Check does (`again`). Committed.
    shortcut: a provider with no list has no row to switch off: its default is tried again."""
    for one in list_providers(session):
        rows = one.models or []
        if account(one) != account(provider) or not any(
            m["name"] == model and m.get("enabled", True) for m in rows
        ):
            continue
        # (Refused though its account listed it: Copilot's list does not switch it on again.)
        listed = one.offers is not None and offered(model, one.offers)
        last = not any(m["name"] != model and m.get("enabled", True) for m in rows)
        why = REFUSED_OFF.format(provider=shown_name(one.name))
        why += TRY_AGAIN if one.kind == "codex_cli" else LISTED_REFUSED if listed else ""
        why += REFUSED_LAST if last else ""
        one.models = [
            {**m, "enabled": False, "off_why": why} if m["name"] == model else m for m in rows
        ]
        one.updated_at = now()
    session.commit()


def again(session: Session, provider: Provider) -> None:
    """The user's Check read Codex's own list again: what it refused may be tried again, on every
    provider of this account (Copilot's list says itself what it offers: `switched`). Committed."""
    if provider.kind != "codex_cli":
        return
    for one in list_providers(session):
        rows = [
            {k: v for k, v in m.items() if k not in ("enabled", "off_why")}
            if (m.get("off_why") or "").startswith(REFUSED_OFF.split("{")[0])
            else m
            for m in one.models or []
        ]
        if account(one) == account(provider) and rows != (one.models or []):
            one.models, one.updated_at = rows, now()
    session.commit()
