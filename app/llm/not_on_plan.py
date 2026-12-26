"""A model its CLI says this account cannot use: read in its own words, and its row switched off
on the provider's list with why (`off_why`), so that no agent is offered it or begins with it.
Only these words are read: a used-up plan, an outage or a name nobody knows, said in others, marks
nothing. That Codex says them only of the account is not known: it refused, one day, models it had
run before."""

import re
from datetime import timedelta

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
TRY_AGAIN = "; tried again after a day, or once you press Check"
# How long Codex's refusal holds: its words name no time, and models it refused one day had run
# before (live, 26 Dec 2026). One try after that settles it: refused, it is off again.
HOLDS = timedelta(days=1)
# ...where it was the one model of the list still on: the provider is in no tier from then on.
REFUSED_LAST = " - it was this provider's last model still on, so no tier uses it now"


def refused(provider: Provider, model: str | None, said: str) -> bool:
    """Whether `said` is the provider's CLI refusing `model` (its default where none was named) as
    not on the account."""
    named = model or provider.default_model
    found = _SAID[provider.kind].search(said) if provider.kind in _SAID else None
    return bool(named and found and named in found.groups())


def _marked(row: dict) -> bool:
    return row.get("enabled") is False and (row.get("off_why") or "").startswith(
        REFUSED_OFF.split("{")[0]
    )


def off_said(provider: Provider, model: str | None) -> str | None:
    """Why `model` is off, where that is a refusal `switch_off` kept; None: it is not."""
    named = model or provider.default_model
    whys = (m["off_why"] for m in provider.models or [] if m["name"] == named and _marked(m))
    why = next(whys, None)
    return why and f"{named}: {why}"


def switch_off(session: Session, provider: Provider, model: str) -> None:
    """`model` switched off, as the Models page's On does: the user may switch it back on, and
    Codex's Check does (`again`), so Codex's is on every provider of its account - Copilot's on this
    one alone (`account` does not tell two Copilot tokens apart). Committed.
    shortcut: a provider with no list has no row to switch off: its default is tried again."""
    for one in list_providers(session):
        rows = one.models or []
        same = one.kind == "codex_cli" and account(one) == account(provider)
        on = any(m["name"] == model and m.get("enabled", True) for m in rows)
        if not on or not (same or one.id == provider.id):
            continue
        # (Refused though its account listed it: Copilot's list does not switch it on again.)
        listed = one.offers is not None and offered(model, one.offers)
        last = not any(m["name"] != model and m.get("enabled", True) for m in rows)
        why = REFUSED_OFF.format(provider=shown_name(one.name))
        why += TRY_AGAIN if one.kind == "codex_cli" else LISTED_REFUSED if listed else ""
        why += REFUSED_LAST if last else ""
        off = {"enabled": False, "off_why": why, "refused_at": now().isoformat()}
        one.models = [{**m, **off} if m["name"] == model else m for m in rows]
        one.updated_at = now()
    session.commit()


def again(session: Session, provider: Provider | None = None) -> None:
    """What Codex refused may be tried again, on every provider of `provider`'s account: the user's
    Check read its list again. With none given: on every account, what it refused over a day ago
    (`HOLDS`). Not Copilot's, whose list says itself what it offers (`switched`). Committed."""
    before = (now() - HOLDS).isoformat()
    for one in list_providers(session):
        if one.kind != "codex_cli" or (provider and account(one) != account(provider)):
            continue
        rows = [
            {k: v for k, v in m.items() if k not in ("enabled", "off_why", "refused_at")}
            if _marked(m) and (provider or m.get("refused_at", "") < before)
            else m
            for m in one.models or []
        ]
        if rows != (one.models or []):
            one.models, one.updated_at = rows, now()
    session.commit()
