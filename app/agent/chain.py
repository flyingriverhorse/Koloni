"""A message's chain, and what of KOLONİ is still at work.

A chain is the turn of the user's own message and the answers its agents' reports wake after it
(`Run.woken`): a limit on a message (the tokens it may use) and what the message said (the roles it
names, the clause take_in reads) count for all of them. Never the user's own word for a push: that
stays the turn's own (`Run.by_user`, `JudgeMixin._push_leave`)."""

from sqlalchemy import ColumnElement, literal_column, or_, select
from sqlalchemy.orm import Session, aliased

from app.agent.ctx import TERMINAL
from app.agent.words import AGENT_TERMINAL
from app.db.models import Agent, Run


def chain_of(session: Session, run_id: str) -> list[str]:
    """The turns a turn counts with, its head first: for the turn of the user's own message
    (`Run.by_user`), itself and the woken answers after it in its chat, up to their next message;
    for a woken answer, the chain of their newest message before it. Any other turn - a To-do
    task's, a plan's work, a job's, Fix it, a comparison -, a woken one with no message of theirs
    before it, or one not found: itself alone. Always holds `run_id`; never another chat's turn."""
    run = session.get(Run, run_id)
    if run is None or not (run.by_user or run.woken):
        return [run_id]
    rows = session.execute(
        select(Run.id, Run.by_user)
        .where(Run.conversation_id == run.conversation_id, or_(Run.by_user, Run.woken))
        .order_by(Run.created_at, literal_column("runs.rowid"))
    ).all()
    chain: list[str] = []
    for one, own in rows:
        if own and run_id in chain:
            break
        if own:  # (a woken answer Send now made the user's starts a chain of its own)
            chain = [one]
        elif chain:
            chain.append(one)
    return chain if run_id in chain else [run_id]


def busy_runs() -> ColumnElement[bool]:
    """Which turns are at work, as a condition on `Run`: one not over, or one an agent of which
    still is (an agent may go on after its answer ended)."""
    agent = aliased(Agent)
    living = select(agent.id).where(agent.run_id == Run.id, agent.status.not_in(AGENT_TERMINAL))
    return or_(Run.status.not_in(TERMINAL), living.exists())


# Why a chat or a project is refused while an agent outlived its answer (`outlived`).
STOP_IT_FIRST = "{name} is still at work: stop it first"


def outlived(session: Session, *where: ColumnElement[bool]) -> str | None:
    """Where an agent works on after its answer ended (`busy_runs`' second half), among the turns
    `where` picks: what to do first, naming it - its own Stop or Stop everything ends it. None:
    none does."""
    name = outliving(session, *where)
    return STOP_IT_FIRST.format(name=name) if name else None


def outliving(session: Session, *where: ColumnElement[bool]) -> str | None:
    """`outlived`'s agent, by its name."""
    found = session.execute(
        select(Agent.name, Agent.role_name)
        .join(Run, Run.id == Agent.run_id)
        .where(Run.status.in_(TERMINAL), Agent.status.not_in(AGENT_TERMINAL), *where)
        .order_by(Agent.created_at)
        .limit(1)
    ).first()
    return (found[0] or found[1]) if found else None
