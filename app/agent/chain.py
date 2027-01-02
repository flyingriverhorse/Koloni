"""A message's chain, and what of KOLONİ is still at work.

A chain is the turn of the user's own message - or of their click with no words of theirs, an
approved plan's work (`Run.users_click`) - and the answers its agents'
reports wake (`Run.woken`, `Run.woken_by`): what the message said (the roles it names, whether its
turns have take_in) counts for all of them. A request is that chain and those of the user's later
messages that went into its work (`LivingMixin.work_joined`: `Run.woken_by` of a turn not
`Run.woken`): its list of steps, its plan and the tokens it may use are one (`request_of`).
Never the user's own word for a push: that stays the turn's own (`Run.by_user`,
`JudgeMixin._push_leave`); nor is a click's message ever the user's word (each reader asks
`Run.by_user` of the head) - only what they send into a plan's work is (`sent_into_work`)."""

from datetime import datetime

from sqlalchemy import ColumnElement, and_, literal_column, or_, select
from sqlalchemy.orm import Session, aliased

from app.agent.ctx import TERMINAL
from app.agent.words import AGENT_TERMINAL
from app.db.models import Agent, Conversation, Merge, Message, Run, now
from app.llm.limits import ACCOUNT_LIMITS
from app.teams.roles import title_of
from app.told.orchestrator import PLAN_GO


def chain_of(session: Session, run_id: str) -> list[str]:
    """The turns a turn counts with, its head first: for the turn of the user's own message
    (`Run.by_user`) or click (`Run.users_click`: an approved plan's work),
    itself and the answers its agents' reports woke (`Run.woken_by`, followed back to it, however
    many wakes deep); for a woken answer, the chain of the turn that woke it - by who woke it,
    never by where it stands in the chat (Send now making it the user's keeps it there). Any other
    turn - a To-do task's, a job's, Fix it -, a woken one whose waking turn is not
    found, neither the user's own nor their click's or of another chat, or a turn not found: itself
    alone. Always holds `run_id`; never another chat's turn. A later message of the user's heads its
    own: whose word a push or a role rests on is told by this, never by `request_of`."""
    return _users(session, run_id, answers_of(session, run_id, Run.woken.is_(True)))


def request_of(session: Session, run_id: str) -> list[str]:
    """`chain_of`, with the user's later messages that went into its work, and their answers."""
    return _users(session, run_id, answers_of(session, run_id))


def _users(session: Session, run_id: str, answers: list[str]) -> list[str]:
    head = session.get(Run, answers[0])
    return answers if head and (head.by_user or head.users_click) else [run_id]


def answers_of(session: Session, run_id: str, *of: ColumnElement[bool]) -> list[str]:
    """`request_of`, whoever's the head is: the answers the canvas draws as one request. `of`:
    which turns' `woken_by` counts."""
    run = session.get(Run, run_id)
    if run is None:
        return [run_id]
    woke: dict[str, str] = {
        one: by
        for one, by in session.execute(
            select(Run.id, Run.woken_by)
            .where(Run.conversation_id == run.conversation_id, Run.woken_by.is_not(None), *of)
            .order_by(Run.created_at, literal_column("runs.rowid"))
        )
        if by is not None
    }
    roots = roots_of(woke)
    head = roots.get(run_id, run_id)
    found = session.get(Run, head) if head else None
    if head is None or found is None or found.conversation_id != run.conversation_id:
        return [run_id]
    return [head, *(one for one in woke if roots[one] == head)]


def plan_work(session: Session, run_id: str) -> bool:
    """Whether a turn counts with an approved plan's work (`work_message`)."""
    return work_message(session, run_id) is not None


def work_message(session: Session, run_id: str) -> str | None:
    """The message an approved plan's work started with, where a turn counts with one: its request's
    head is the user's click (`Run.users_click`) whose message KOLONİ wrote as one
    (`approved_work`) - not any message that only reads like it. From
    the run, never from a model's words (k-canli-2a review: take_in's `said` could claim it)."""
    head = session.get(Run, request_of(session, run_id)[0])
    if head is None or not head.users_click:
        return None
    first = session.scalar(
        select(Message.content)
        .where(Message.run_id == head.id, Message.role == "user")
        .order_by(Message.created_at, literal_column("messages.rowid"))
        .limit(1)
    )
    return first if first and first.startswith(PLAN_GO) else None


def cut_short(session: Session, run_id: str, at: datetime, back: bool = True) -> str:
    """Why the work of the answer `run_id`, its request's newest begun, stopped before it was done,
    as it stood at `at` (a key of `CUT_BY`): the answer did not end well, or an agent was cut off
    after it began - often it had ended well itself. `back`: an answer that ended well to what the
    user wrote into cut work (a question, say) leaves it as cut as it was. "": neither, or it or an
    agent was still at work then. An agent's own Stop cuts nothing."""
    run = session.get_one(Run, run_id)
    if run.status not in TERMINAL or run.started_at is None:
        return ""
    its = Agent.run_id.in_(request_of(session, run_id))
    agents = session.scalars(select(Agent).where(its, Agent.depth > 0, Agent.created_at < at)).all()
    for one in agents:
        if one.ended_at > at if one.ended_at else one.status not in AGENT_TERMINAL:
            return ""
    if run.status in ("interrupted", "cancelled"):
        return run.status
    if run.status == "failed":
        lead = select(Agent.failure).where(Agent.run_id == run_id, Agent.depth == 0)
        return "limit" if session.scalar(lead) in ACCOUNT_LIMITS else "failed"
    late = [one for one in agents if one.ended_at and one.ended_at > run.started_at]
    if any(one.status == "interrupted" for one in late):
        return "interrupted"
    spent = any(one.status == "failed" and one.failure in ACCOUNT_LIMITS for one in late)
    if spent or run.woken or not (back and run.woken_by):
        return "limit" if spent else ""
    return cut_short(session, run.woken_by, at)


def work_let_go(session: Session, run: Run) -> Run | None:
    """The work `run`'s start_plan queued behind it, where it never begins, as `run` ends: stopped,
    a restart before its end, or the user took that work out of the queue. It is cancelled, and the
    plan waits for the user's word again, as its card had it - on that work's card, the chat's
    newest turn. None: there is no such work. Not committed."""
    plan = run.plan or {}
    if not plan.get("by_message"):
        return None
    work = session.scalar(
        select(Run)
        .where(Run.conversation_id == run.conversation_id, Run.created_at >= run.created_at)
        .where(Run.users_click, Run.started_at.is_(None))
        .order_by(Run.created_at, literal_column("runs.rowid"))
        .limit(1)
    )
    if work is None or work.status == "queued" and run.status not in ("cancelled", "interrupted"):
        return None
    if work.status == "queued":
        work.status, work.ended_at = "cancelled", now()
    was = {k: v for k, v in plan.items() if k not in ("proposed", "by_message", "changed")}
    work.plan, run.plan = {**was, "text": plan["proposed"], "status": "proposed"}, None
    return work


def plan_waits(session: Session, cid: str) -> str | None:
    """The chat's newest turn where its plan waits for the user's word on its card; else None. A
    turn after it leaves the plan behind (`api.runs.later_turn`), so none starts by itself."""
    newest = session.scalars(
        select(Run)
        .where(Run.conversation_id == cid)
        .order_by(Run.created_at.desc(), literal_column("runs.rowid").desc())
        .limit(1)
    ).first()
    waits = newest is not None and (newest.plan or {}).get("status") == "proposed"
    return newest.id if newest is not None and waits else None


def roots_of(woke: dict[str, str]) -> dict[str, str | None]:
    """By woken answer, where its wakes lead back to (`woken_by`, followed): None for a loop."""
    roots: dict[str, str | None] = {}
    for at in woke:
        way: dict[str, None] = {}
        while at in woke and at not in roots and at not in way:
            way[at] = None
            at = woke[at]
        roots.update(dict.fromkeys(way, None if at in way else roots.get(at, at)))
    return roots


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


def branch_held(
    session: Session,
    project_id: str,
    but_run: str | None = None,
    copies: bool = False,
    but_agent: str | None = None,
) -> tuple[str, str] | None:
    """Whose work a switch of the project's branch would go under: (who, why), the why a
    sentence saying what to wait for or do - an agent at work in a turn of the project that is
    not over (the deepest one; "a turn" where a turn is running with no agent at work), a Take in
    that waits, or a kept copy. None for none. `but_run`: a turn left out, the asking agent's
    own; there, with `copies`, an agent at work in a working copy of its own counts, and with
    `but_agent`, any agent but that one."""
    runs = (
        select(Run.id)
        .join(Conversation, Conversation.id == Run.conversation_id)
        .where(Conversation.project_id == project_id)
    )
    busy = runs.where(busy_runs(), Run.id != (but_run or ""))
    if late := outliving(session, Run.id.in_(busy)):  # (its answer ended: its Stop ends it)
        return late, STOP_IT_FIRST.format(name=late)
    whose_work = Agent.run_id.in_(busy)
    if copies:
        whose_work = or_(
            whose_work,
            and_(Agent.run_id == (but_run or ""), Agent.copy["state"].as_string() == "own"),
        )
    if but_agent:
        whose_work = or_(whose_work, and_(Agent.run_id == (but_run or ""), Agent.id != but_agent))
    found = session.execute(
        select(Agent.name, Agent.role_name)
        .where(whose_work, Agent.status.not_in(AGENT_TERMINAL))
        .order_by(Agent.depth.desc())
        .limit(1)
    ).first()
    if found or session.scalar(busy.limit(1)):
        whose = title_of(found.name or found.role_name) if found else "an answer"
        return whose, (
            f"{whose} is at work — wait for the answer to end"
            if found
            else "an answer in this project is running — wait for it to end"
        )
    # (Not a finished branch waiting on its card: its merge goes only into the branch it names
    # and says so - it holds nothing, the project's branch neither: `waiting_branch`.)
    from app.agent.take_in_mixin import waiting_branch  # (it reads this module)

    merge = next(
        (
            (one, agent)
            for one, agent in session.execute(
                select(Merge, Agent)
                .join(Agent, Agent.id == Merge.agent_id)
                .where(
                    Merge.run_id.in_(runs),
                    Merge.status == "interrupted",
                    Merge.kept_in.is_not(None),
                )
                .order_by(Merge.created_at.desc())
            ).tuples()
            if waiting_branch(one) is None
        ),
        None,
    )
    if merge:
        whose = title_of(merge[1].name or merge[1].role_name)
        # (Take in finishes only a card with a file ready to take; one whose files are all to be
        # copied by hand is finished by Discard alone.)
        ready = any(one.get("state") == "ready" for one in merge[0].files or [])
        act = (
            "Put it in or Throw it away first"
            if ready
            else "copy what you want from it, or Throw it away"
        )
        return whose, f"{whose}'s work is kept in its copy — {act}"
    return None
