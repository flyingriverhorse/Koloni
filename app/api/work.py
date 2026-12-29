"""The Work page: who is at work in a project's chats, and what finished there - read from the
agents', merges' and watches' records, only while the page is open; it changes nothing."""

import asyncio
from datetime import datetime, timedelta
from pathlib import PurePosixPath, PureWindowsPath

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import exists, func, literal_column, or_, select, true
from sqlalchemy.orm import Session

from app.agent.words import AGENT_TERMINAL
from app.api.deps import get_session
from app.checked.proof import PROOF_CALL
from app.db.models import (
    Agent,
    Conversation,
    FileChange,
    Merge,
    Message,
    Project,
    Run,
    ToolCall,
    now,
)
from app.db.turn_models import CiWatch
from app.nights import decisions
from app.shapes.schemas_notes import CiWatchOut
from app.shapes.schemas_work import WorkOut, WorkReportOut

router = APIRouter(prefix="/api/projects", tags=["work"])

DAYS = 7
MOST = 50  # finished rows, the newest - and as many of those that wait
REPORT_MOST = 2000  # characters of a report a row shows
ASKED_READ = 2000  # characters of the user's message read for its first line
SENT = "pull_request"  # (a merge's commit: its branch went to GitHub, nothing into the project)


def _asked():
    """What the user asked of an Orchestrator's answer: the first of its message (an answer KOLONİ
    began on its own has none). NULL for any other agent, whose task says it."""
    return (
        select(func.substr(Message.content, 1, ASKED_READ))
        .where(Message.run_id == Agent.run_id, Message.role == "user", Agent.depth == 0)
        .order_by(Message.created_at, literal_column("messages.rowid"))
        .limit(1)
        .correlate(Agent)
        .scalar_subquery()
        .label("asked")
    )


def _title(task: str | None) -> str | None:
    """What an agent was asked: the name its job was given, else its task's (or the user's
    message's) first line with words in it."""
    lines = (line.strip() for line in (task or "").splitlines())
    return decisions.said(next((line for line in lines if line), None))


def _at_work(session: Session, project_id: str) -> list[dict]:
    """The agents at work, oldest first - an Orchestrator only where no agent of its answer is: it
    waits for them."""
    found = session.execute(
        select(Agent, Conversation.id, Conversation.title, ToolCall, _asked())
        .join(Run, Run.id == Agent.run_id)
        .join(Conversation, Conversation.id == Run.conversation_id)
        .outerjoin(ToolCall, ToolCall.id == Agent.tool_call_id)
        .where(Conversation.project_id == project_id, Agent.status.not_in(AGENT_TERMINAL))
        .order_by(Agent.created_at, literal_column("agents.rowid"))
    ).all()
    led = {agent.run_id for agent, *_ in found if agent.depth}
    return [
        {
            "id": agent.id,
            "run_id": agent.run_id,
            "conversation_id": cid,
            "chat": decisions.said(title) or "",
            "name": decisions.said(agent.name or agent.role_name) or "",
            "depth": agent.depth,
            "task": _title(agent.job or agent.task or asked),
            "status": agent.status,
            "model_id": agent.model_id,
            "started_at": agent.started_at,
            "stoppable": agent.depth == 0
            or call is not None
            and call.name == "spawn_agent"
            and not call.provider_call_id.startswith(PROOF_CALL),
        }
        for agent, cid, title, call, asked in found
        if agent.depth or agent.run_id not in led
    ]


def _where(merge, files: list[dict]) -> str | None:
    """Where a merge's work is: "branch" or "copy" while its card waits; None: not known, or a kept
    copy with no file, which has no card."""
    kept = merge.status == "interrupted" and merge.kept_in and files
    if merge.status == "pending" or kept:
        on_branch = merge.branch and (not kept or (merge.taken or {}).get("waits"))
        return "branch" if on_branch else "copy"
    if merge.status == "applied":
        return "pull_request" if (merge.commit or {}).get("state") == SENT else "project"
    return None if merge.status == "interrupted" else "discarded"


def _files_of(session: Session, merges: list[str]) -> dict[str, list[dict]]:
    """Each merge's files by its id: those taken where any was, else all it offered. (Their diffs
    stay in the database: the page reads this every few seconds.)"""
    each = func.json_each(Merge.files).table_valued("value", "type")
    found: dict[str, list[dict]] = {}
    for merge_id, state, path, additions, deletions in session.execute(
        select(
            Merge.id,
            *(
                func.json_extract(each.c.value, f"$.{name}")
                for name in ("state", "path", "additions", "deletions")
            ),
        )
        .join(each, true())
        .where(Merge.id.in_(merges), each.c.type == "object")
    ):
        if state not in ("left_out", "refused"):
            one = {"state": state, "path": path, "additions": additions, "deletions": deletions}
            found.setdefault(merge_id, []).append(one)
    return {
        merge_id: [one for one in files if one["state"] == "applied"] or files
        for merge_id, files in found.items()
    }


def _wrote(session: Session, *where) -> dict[str, set[str]]:
    """The files agents with no copy of their own wrote in the project itself, by agent: not one
    whose writer is not known ("beside"), nor an attached file a user's tick saved, before 0.2.4 -
    the user's -, nor one outside the project (its path is a full one)."""
    found: dict[str, set[str]] = {}
    for agent_id, path in session.execute(
        select(FileChange.agent_id, FileChange.path)
        .join(Agent, Agent.id == FileChange.agent_id)
        .join(Run, Run.id == Agent.run_id)
        .join(Conversation, Conversation.id == Run.conversation_id)
        .where(
            *where,
            FileChange.status == "applied",
            FileChange.origin != "beside",
            FileChange.after_from.is_(None) | FileChange.tool_call_id.is_not(None),
            ~exists().where(Merge.agent_id == Agent.id),
        )
        .distinct()
    ):
        if not (PureWindowsPath(path).is_absolute() or PurePosixPath(path).is_absolute()):
            found.setdefault(agent_id, set()).add(path)
    return found


def _finished(session: Session, project_id: str) -> tuple[list[dict], bool, int]:
    """The finished pieces of work (`WorkOut.finished`), whether there were more of the week's, and
    how many more that wait. An Orchestrator is one only where it wrote in the project itself, or in
    a copy (an older version's)."""
    mine = Conversation.project_id == project_id
    stands = select(Merge.agent_id).where(
        or_(
            Merge.status == "pending",
            (Merge.status == "interrupted")
            & Merge.kept_in.is_not(None)
            & (func.json_array_length(Merge.files) > 0),
        )
    )
    ended = func.coalesce(Agent.ended_at, Agent.created_at)
    of = (
        # (No report: read as its row is opened, `work_report`.)
        select(
            Agent.id,
            Agent.run_id,
            Agent.depth,
            Agent.name,
            Agent.role_name,
            Agent.task,
            Agent.job,
            _asked(),
            Agent.status,
            ended.label("ended_at"),
            Conversation.id.label("cid"),
            Conversation.title,
        )
        .join(Run, Run.id == Agent.run_id)
        .join(Conversation, Conversation.id == Run.conversation_id)
        .where(mine, Agent.status.in_(AGENT_TERMINAL))
        .order_by(ended.desc(), literal_column("agents.rowid").desc())
    )
    waits = of.where(Agent.id.in_(stands))
    standing = session.execute(waits.limit(MOST)).all()
    waiting = (
        session.scalar(select(func.count()).select_from(waits.order_by(None).subquery())) or 0
        if len(standing) == MOST
        else len(standing)
    )
    week = ended >= now() - timedelta(days=DAYS)
    wrote = _wrote(session, mine, week)
    recent = session.execute(
        of.where(
            Agent.id.not_in(stands),
            week,
            or_(Agent.depth > 0, Agent.id.in_(wrote.keys()), Agent.id.in_(select(Merge.agent_id))),
        ).limit(MOST + 1)
    ).all()
    found = [*standing, *recent[:MOST]]
    merges = {  # (the newest of each)
        merge.agent_id: merge
        for merge in session.execute(
            select(
                Merge.id,
                Merge.agent_id,
                Merge.status,
                Merge.kept_in,
                Merge.branch,
                Merge.taken,
                Merge.commit,
            )
            .where(Merge.agent_id.in_([agent.id for agent in found]))
            .order_by(Merge.created_at, literal_column("merges.rowid"))
        )
    }
    files = _files_of(session, [merge.id for merge in merges.values()])
    rows = []
    for agent in found:
        merge = merges.get(agent.id)
        held = files.get(merge.id, []) if merge else []
        taken = (merge.taken or {}) if merge else {}
        # (Its card was withdrawn as its agent went on with the work, `waiting.nothing_in`: a later
        # agent's row has it.)
        if (
            merge
            and merge.status == "discarded"
            and taken.get("waits")
            and not (held or merge.kept_in)
        ):
            continue
        direct = [{"path": path} for path in sorted(wrote.get(agent.id, ()))]
        where = _where(merge, held) if merge else "project" if direct else None
        rows.append(
            {
                "agent_id": agent.id,
                "run_id": agent.run_id,
                "conversation_id": agent.cid,
                "chat": decisions.said(agent.title) or "",
                "name": decisions.said(agent.name or agent.role_name) or "",
                "depth": agent.depth,
                "task": _title(agent.job or agent.task or agent.asked),
                "status": agent.status,
                "ended_at": agent.ended_at,
                "where": where,
                "merge_id": merge.id if merge else None,
                "by_orchestrator": taken.get("by") == "orchestrator",
                "commit": merge.commit if where in ("project", SENT) and merge else None,
                "files": held or direct,
            }
        )
    return rows, len(recent) > MOST, waiting - len(standing)


def _landed(session: Session, project_id: str, since: datetime) -> int:
    """How many pieces of work went into the project from `since` on: merges and copies taken in,
    and agents with no copy of their own that wrote in the project itself."""
    mine = Conversation.project_id == project_id
    taken = (
        select(func.count(Merge.id))
        .join(Run, Run.id == Merge.run_id)
        .join(Conversation, Conversation.id == Run.conversation_id)
        .where(
            mine,
            Merge.status == "applied",
            Merge.decided_at >= since,
            func.coalesce(func.json_extract(Merge.commit, "$.state"), "") != SENT,
        )
    )
    direct = _wrote(session, mine, Agent.ended_at >= since, Agent.status.in_(AGENT_TERMINAL))
    return (session.scalar(taken) or 0) + len(direct)


def _read(session: Session, project_id: str, moment: datetime | None) -> dict:
    """`WorkOut`, for a thread of its own; who asks the user now is the runner's (`work`)."""
    finished, more, waiting_more = _finished(session, project_id)
    return {
        "at_work": _at_work(session, project_id),
        "watches": [
            {**CiWatchOut.model_validate(watch).model_dump(), "chat": decisions.said(title) or ""}
            for watch, title in session.execute(
                select(CiWatch, Conversation.title)
                .join(Conversation, Conversation.id == CiWatch.conversation_id)
                .where(CiWatch.project_id == project_id, CiWatch.status == "watching")
                .order_by(CiWatch.created_at, literal_column("ci_watches.rowid"))
            )
        ],
        "finished": finished,
        "more": more,
        "waiting_more": waiting_more,
        "landed": None if moment is None else _landed(session, project_id, moment),
    }


@router.get("/{project_id}/work", response_model=WorkOut)
async def work(
    project_id: str,
    request: Request,
    since: datetime | None = None,
    session: Session = Depends(get_session),
):
    """A project's agents at work, GitHub's checks it watches, what finished in the last week or
    still waits on its branch - and how much of it went into the project since `since`."""
    if session.get(Project, project_id) is None:
        raise HTTPException(404, "project not found")
    try:
        moment = None if since is None else decisions.utc(since)
    except OverflowError:
        raise HTTPException(422, "since must be a time UTC can hold") from None
    told = await asyncio.to_thread(_read, session, project_id, moment)
    for agent in told["at_work"]:
        if request.app.state.runner.asking(agent["id"]):
            agent["status"] = "waiting_approval"
    return told


@router.get("/{project_id}/work/{agent_id}/report", response_model=WorkReportOut)
def work_report(project_id: str, agent_id: str, session: Session = Depends(get_session)):
    """What a finished agent said at its end, for its row once opened: its report, masked and cut -
    an Orchestrator's, which writes none, the last words of its answer."""
    agent = session.scalar(
        select(Agent)
        .join(Run, Run.id == Agent.run_id)
        .join(Conversation, Conversation.id == Run.conversation_id)
        .where(Agent.id == agent_id, Conversation.project_id == project_id)
    )
    if agent is None:
        raise HTTPException(404, "agent not found")
    text = agent.report
    if not text and agent.depth == 0:
        text = session.scalar(
            select(Message.content)
            .where(Message.agent_id == agent.id, Message.role == "assistant", Message.content != "")
            .order_by(Message.created_at.desc(), literal_column("messages.rowid").desc())
            .limit(1)
        )
    # (cut past what is shown first: a secret across the cut is masked whole)
    said = decisions.shown((text or "")[: 2 * REPORT_MOST])[0]
    return {"report": said[:REPORT_MOST] or None, "cut": len(said) > REPORT_MOST}
