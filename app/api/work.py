"""The Work page: who is at work in a project's chats, and what finished there - read from the
agents', merges' and watches' records, only while the page is open; it changes nothing."""

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import exists, func, or_, select, true
from sqlalchemy.orm import Session

from app.agent.words import AGENT_TERMINAL
from app.api.deps import get_session
from app.checked.proof import PROOF_CALL
from app.db.models import Agent, Conversation, FileChange, Merge, Project, Run, ToolCall, now
from app.db.turn_models import CiWatch
from app.nights import decisions
from app.shapes.schemas_notes import CiWatchOut
from app.shapes.schemas_work import WorkOut

router = APIRouter(prefix="/api/projects", tags=["work"])

DAYS = 7
MOST = 50  # finished rows, the newest
REPORT_MOST = 2000  # characters of a report a row shows
SENT = "pull_request"  # (a merge's commit: its branch went to GitHub, nothing into the project)


def _title(agent: Agent) -> str | None:
    """What an agent was asked, by its task's first line with words in it."""
    lines = (line.strip() for line in (agent.task or "").splitlines())
    return decisions.said(next((line for line in lines if line), None))


def _at_work(session: Session, project_id: str, runner) -> list[dict]:
    """The agents at work, oldest first - an Orchestrator only where no agent of its answer is: it
    waits for them."""
    found = session.execute(
        select(Agent, Conversation.id, Conversation.title, ToolCall)
        .join(Run, Run.id == Agent.run_id)
        .join(Conversation, Conversation.id == Run.conversation_id)
        .outerjoin(ToolCall, ToolCall.id == Agent.tool_call_id)
        .where(Conversation.project_id == project_id, Agent.status.not_in(AGENT_TERMINAL))
        .order_by(Agent.created_at)
    ).all()
    led = {agent.run_id for agent, *_ in found if agent.depth}
    return [
        {
            "id": agent.id,
            "run_id": agent.run_id,
            "conversation_id": cid,
            "chat": decisions.said(title) or "",
            "name": agent.name or agent.role_name,
            "depth": agent.depth,
            "task": _title(agent),
            "status": "waiting_approval" if runner.asking(agent.id) else agent.status,
            "model_id": agent.model_id,
            "started_at": agent.started_at,
            "stoppable": agent.depth == 0
            or call is not None
            and call.name == "spawn_agent"
            and not call.provider_call_id.startswith(PROOF_CALL),
        }
        for agent, cid, title, call in found
        if agent.depth or agent.run_id not in led
    ]


def _where(merge) -> str | None:
    """Where a merge's work is: "branch" or "copy" while its card waits; None: not known."""
    kept = merge.status == "interrupted" and merge.kept_in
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


def _finished(session: Session, project_id: str) -> tuple[list[dict], bool]:
    """The finished pieces of work (`WorkOut.finished`), and whether there were more."""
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
        select(Agent, Conversation.id, Conversation.title)
        .join(Run, Run.id == Agent.run_id)
        .join(Conversation, Conversation.id == Run.conversation_id)
        .where(Conversation.project_id == project_id, Agent.status.in_(AGENT_TERMINAL))
        .order_by(ended.desc())
    )
    standing = session.execute(of.where(Agent.id.in_(stands))).all()
    recent = session.execute(
        of.where(
            Agent.id.not_in(stands), Agent.depth > 0, ended >= now() - timedelta(days=DAYS)
        ).limit(MOST + 1)
    ).all()
    found = [*standing, *recent[:MOST]]
    ids = [agent.id for agent, *_ in found]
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
            .where(Merge.agent_id.in_(ids))
            .order_by(Merge.created_at)
        )
    }
    files = _files_of(session, [merge.id for merge in merges.values()])
    # What an agent with no copy of its own wrote in the project itself.
    wrote: dict[str, set[str]] = {}
    for agent_id, path in session.execute(
        select(FileChange.agent_id, FileChange.path)
        .where(
            FileChange.agent_id.in_(set(ids) - merges.keys()),
            FileChange.status == "applied",
            FileChange.origin != "beside",
        )
        .distinct()
    ):
        wrote.setdefault(agent_id, set()).add(path)
    rows = []
    for agent, cid, title in found:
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
        where = _where(merge) if merge else "project" if direct else None
        # (cut past what is shown first: a secret across the cut is masked whole)
        report = decisions.shown((agent.report or "")[: 2 * REPORT_MOST])[0]
        rows.append(
            {
                "agent_id": agent.id,
                "run_id": agent.run_id,
                "conversation_id": cid,
                "chat": decisions.said(title) or "",
                "name": agent.name or agent.role_name,
                "task": _title(agent),
                "status": agent.status,
                "ended_at": agent.ended_at or agent.created_at,
                "report": report[:REPORT_MOST] or None,
                "report_cut": len(report) > REPORT_MOST,
                "where": where,
                "merge_id": merge.id if merge else None,
                "by_orchestrator": taken.get("by") == "orchestrator",
                "commit": merge.commit if where in ("project", SENT) and merge else None,
                "files": held or direct,
            }
        )
    return rows, len(recent) > MOST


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
    direct = (
        select(func.count(func.distinct(Agent.id)))
        .join(FileChange, FileChange.agent_id == Agent.id)
        .join(Run, Run.id == Agent.run_id)
        .join(Conversation, Conversation.id == Run.conversation_id)
        .where(
            mine,
            Agent.depth > 0,
            Agent.ended_at >= since,
            FileChange.status == "applied",
            FileChange.origin != "beside",
            ~exists().where(Merge.agent_id == Agent.id),
        )
    )
    return (session.scalar(taken) or 0) + (session.scalar(direct) or 0)


@router.get("/{project_id}/work", response_model=WorkOut)
async def work(  # on the event loop: who asks is the runner's
    project_id: str,
    request: Request,
    since: datetime | None = None,
    session: Session = Depends(get_session),
):
    """A project's agents at work, GitHub's checks it watches, what finished in the last week or
    still waits on its branch - and how much of it went into the project since `since`."""
    if session.get(Project, project_id) is None:
        raise HTTPException(404, "project not found")
    landed = None
    if since is not None:
        try:
            moment = decisions.utc(since)
        except OverflowError:
            raise HTTPException(422, "since must be a time UTC can hold") from None
        landed = _landed(session, project_id, moment)
    finished, more = _finished(session, project_id)
    return {
        "at_work": _at_work(session, project_id, request.app.state.runner),
        "watches": [
            {**CiWatchOut.model_validate(watch).model_dump(), "chat": decisions.said(title) or ""}
            for watch, title in session.execute(
                select(CiWatch, Conversation.title)
                .join(Conversation, Conversation.id == CiWatch.conversation_id)
                .where(CiWatch.project_id == project_id, CiWatch.status == "watching")
                .order_by(CiWatch.created_at)
            )
        ],
        "finished": finished,
        "more": more,
        "landed": landed,
    }
