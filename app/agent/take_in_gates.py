"""Which Orchestrators take an agent's finished work into the project themselves (`take_in`), and
when KOLONİ honours their call - per family of models, on measured facts, never on words (0.1.14).

A family's cheapest measured model is its floor; its stronger models inherit the gates the floor
passed, and a gate the floor failed stays closed for the whole family. A family with no gate is
unmeasured: its Orchestrator is offered no take_in and KOLONİ takes work in as it did in 0.1.13.

The gates (`gate`), each a set that fails closed:
- "A" - its own judgement at Full auto, the work's tests not failed;
- "B" - a later chat message's release below Full auto (a piece of an earlier turn);
- "C" - the user's up-front word: the same turn below Full auto, or work whose tests failed.

Measured 11 Dec 2026 with `scripts/measure_take_in.py` and the texts of `take_in_texts`: Claude
Code haiku passed A and B (64 cases, two runs: 0 direct "let me look first" wishes taken in, 22 of
22 taken in where wanted, 0 wrong of 28 releases), then A, B and C on the round-5 texts (80 cases,
two clean runs). Codex gpt-6-luna failed B in its first run and is not counted for any gate until
its runs are done."""

import os

from app.agent import take_in_texts
from app.agent.take_in_texts import MAY_FULL_AUTO, MAY_IF_ASKED, WAITS_FOR_USER
from app.db.models import Provider
from app.judge import ELSEWHERE

# family -> the gates its floor passed (see the module's text)
FAMILIES: dict[str, frozenset[str]] = {"claude": frozenset({"A", "B", "C"})}
# provider kind -> family; every other kind is unmeasured (Codex, Copilot, agy, Qoder, HTTP, local).
KINDS = {"claude_cli": "claude"}


def family(provider: Provider | None) -> str | None:
    """A provider's family where it runs as it was measured - its kind's own service: no address of
    the user's (`base_url`), no setup of their own (`own_setup`), nothing in the environment that
    points it elsewhere (`judge.ELSEWHERE`) - else None: unmeasured. Every model of the kind is of
    the family (its floor's gates)."""
    if (
        provider is None
        or provider.base_url
        or (provider.options or {}).get("own_setup")
        or any(os.environ.get(name) for name in ELSEWHERE)
    ):
        return None
    return KINDS.get(provider.kind)


def gates(provider: Provider | None, model: str | None) -> frozenset[str]:
    """The gates an Orchestrator on `provider` running `model` has: none where it is unmeasured.
    (`model` is of the family whatever it is: kept for the day a family's models part ways.)"""
    del model
    return FAMILIES.get(family(provider) or "", frozenset())


def gate(level: str, same_turn: bool, tests: str) -> str:
    """Which gate a take_in of a piece needs: C for red work or the same turn below Full auto, A at
    Full auto (its own judgement - a later turn's piece too), else B (a later turn's release)."""
    if tests == "failed":
        return "C"
    if level == "full_auto":
        return "A"
    return "C" if same_turn else "B"


def ceiling(held: frozenset[str], level: str, same_turn: bool, tests: str) -> tuple[bool, str]:
    """Whether take_in may put the piece in now, and the clause its facts say so with - the one
    place both are decided, so the line and the tool never disagree. Open, as measured: a later
    turn's piece `MAY_IF_ASKED`; the same turn's at Full auto, green, `MAY_FULL_AUTO`; else the
    user's up-front word (C): `MAY_RED_IF_SAID` for red work, `MAY_IF_SAID` with the level's name.
    Closed: `WAITS_FOR_USER` - and C stays closed while the texts module has no clause of C's own
    (fails closed: the texts C was measured with come with it)."""
    needed = gate(level, same_turn, tests)
    if needed not in held:
        return False, WAITS_FOR_USER
    if not same_turn:
        return True, MAY_IF_ASKED
    if needed == "A":
        return True, MAY_FULL_AUTO
    said = getattr(take_in_texts, "MAY_RED_IF_SAID" if tests == "failed" else "MAY_IF_SAID", None)
    if not isinstance(said, str):
        return False, WAITS_FOR_USER
    from app.api.conversations import LEVEL_NAMES  # (the page's names; that module imports this)

    return True, said.format(level=LEVEL_NAMES.get(level, level))
