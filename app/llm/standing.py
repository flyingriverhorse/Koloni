"""How a provider stands, in the page's five words (`State`): a CLI that is only installed is not
ready. Nothing is started here: whether a CLI is signed in is what was last read of it (`note`), or
what an agent on it met since."""

from datetime import datetime

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.db.models import Agent, Provider, now
from app.llm import catalog
from app.llm.providers import CLI_NAMES
from app.shapes.schemas_first import State


def reached_by(provider: Provider) -> tuple:
    """What a provider is reached by - its address, key, program and options: a reading of it
    is of these (`availability`; a change clears it, `patch_provider`)."""
    return provider.base_url, provider.api_key, provider.executable, provider.options


def _readings(session: Session) -> dict[str, tuple[tuple, bool | None, datetime]]:
    """Provider id -> what it was reached by, whether it was signed in, and when that was read:
    one for all the app's sessions (`app.main`), gone on a restart."""
    return session.info.setdefault("signed_in", {})


def note(session: Session, provider: Provider, signed_in: bool | None) -> None:
    _readings(session)[provider.id] = reached_by(provider), signed_in, now()


def signed_in(session: Session, provider: Provider) -> bool | None:
    """Whether a CLI is signed in, by the later of its last reading and its last agent that
    answered or was refused as signed out; None: neither says."""
    read_as, said, at = _readings(session).get(provider.id, (None, None, None))
    if read_as != reached_by(provider):
        said = at = None
    met = session.execute(
        select(Agent.failure, Agent.ended_at)
        .where(Agent.provider_name == provider.name, Agent.ended_at.is_not(None))
        .where(or_(Agent.status == "completed", Agent.failure == "signed_out"))
        .order_by(Agent.ended_at.desc())
        .limit(1)
    ).first()
    if met and (said is None or at is None or met.ended_at > at):
        return met.failure != "signed_out"
    return said


def state(session: Session, provider: Provider, answers: bool) -> State:
    """`answers`: what its own check said (`info`), which for a CLI only means it would start."""
    cli = provider.kind in CLI_NAMES
    if cli and not catalog.installed(provider.kind, provider.executable):
        return "not_installed"
    if not answers:
        return "down"
    if not cli or provider.base_url:  # (on a model server of the user's no sign-in is used)
        return "ready"
    signed = signed_in(session, provider)
    return "unknown" if signed is None else "ready" if signed else "signed_out"
