"""A project's board: every conversation's agents at work, at one look - who runs, who
waits and for what, which files each holds, and where two conversations want one file.
Read from the agents' records and from who holds what now; it changes nothing."""

import asyncio
from datetime import UTC, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, literal_column, or_, select, true
from sqlalchemy.orm import Session, aliased

from app.agent import AGENT_TERMINAL, TERMINAL, _line_on_record
from app.agent.plan_wait import cut_at_limit
from app.api.deps import get_session
from app.checked.proof import ASKED_USER
from app.db.models import (
    Agent,
    BacklogTask,
    Conversation,
    FileChange,
    Merge,
    Message,
    Project,
    Question,
    Run,
    ToolCall,
    now,
)
from app.db.settings_models import app_settings
from app.nights import decisions
from app.shapes.schemas import BoardOut
from app.teams.roles import shown_name
from app.todo import backlog, topics
from app.workspace.changes import in_copy, made_by

router = APIRouter(prefix="/api", tags=["board"])

# Each copy's counts by its agent, with how many changes its line has in it and the last of
# them: the board is read every few seconds, and a copy is diffed again only once it changed.
_COUNTED: dict[str, tuple[tuple, dict]] = {}
MOST_COUNTED = 200
MOST_ASKED = 100  # a question's words as the bell and the chat list have them
# What is older - a question, work a plan's limit cut short - no longer waits for the user: the
# longest window a plan has.
STANDS = timedelta(days=7)


def _counted(session: Session, agent: Agent) -> dict:
    """What the agent's own working copy changed so far: files, lines added and
    removed. It diffs whole files: never on the event loop (`_copies_counted`)."""
    line = _line_on_record(session, agent.id)
    stamp = tuple(
        session.execute(
            select(func.count(FileChange.id), func.max(literal_column("file_changes.rowid"))).where(
                *made_by(line), FileChange.status == "in_copy"
            )
        ).one()
    )
    if (known := _COUNTED.get(agent.id)) and known[0] == stamp:
        return known[1]
    files = in_copy(session, line)
    counts = {
        "files": len(files),
        "additions": sum(one["additions"] for one in files),
        "deletions": sum(one["deletions"] for one in files),
    }
    if len(_COUNTED) >= MOST_COUNTED:
        _COUNTED.clear()
    _COUNTED[agent.id] = (stamp, counts)
    return counts


def _copies_counted(session: Session, project: Project | None) -> dict[str, dict]:
    """`_counted` of every agent at work in its own copy, of the project or of all: for a
    thread of its own."""
    mine = Conversation.project_id == project.id if project else true()
    return {
        agent.id: _counted(session, agent)
        for agent in session.scalars(
            select(Agent)
            .join(Run, Run.id == Agent.run_id)
            .join(Conversation, Conversation.id == Run.conversation_id)
            .where(mine, Agent.status.not_in(AGENT_TERMINAL))
        )
        if (agent.copy or {}).get("state") == "own"
    }


@router.get("/board", response_model=BoardOut)
async def board_everywhere(request: Request, session: Session = Depends(get_session)):
    """Every chat's board, of every folder and of none: what waits for the user anywhere."""
    changed = await asyncio.to_thread(_copies_counted, session, None)
    return board_of(session, None, request.app.state.runner, changed)


@router.get("/projects/{project_id}/board", response_model=BoardOut)
async def board(project_id: str, request: Request, session: Session = Depends(get_session)):
    """One project's board, with the count of what was decided for the user and waits for
    their OK (`decided`); 404 for an unknown project."""
    project = session.get(Project, project_id)
    if project is None:
        raise HTTPException(404, "project not found")
    changed = await asyncio.to_thread(_copies_counted, session, project)
    # What was decided for the user and waits for their OK - one count, the project's.
    decided = await asyncio.to_thread(decisions.unseen_count, session, project.id)
    return {**board_of(session, project, request.app.state.runner, changed), "decided": decided}


def unseen(talk: Conversation, turn: dict | None) -> bool:
    """Whether a chat is "done, not seen": its last turn ended - done, failed or stopped -
    after its page last had it on screen (`Conversation.seen_at`, set by `/looking`)."""
    ended = turn and turn["status"] in ("completed", "failed", "cancelled", "interrupted")
    end = turn["ended_at"] if turn else None
    return bool(ended and end and (talk.seen_at is None or end > talk.seen_at))


def _in_short(said: str) -> str:
    """A question's message on one line, cut: without the user's words it quotes (`> `)."""
    own = [line for line in said.splitlines() if not line.lstrip().startswith(">")]
    words = topics.one_line(" ".join(own) or said).replace("**", "").replace("`", "")
    return words if len(words) <= MOST_ASKED else words[: MOST_ASKED - 1].rstrip() + "…"


def _asked(session: Session, mine) -> dict[str, dict]:
    """By chat, the newest question its Orchestrator wrote in a message (tell_user) that the user
    has not answered: they wrote nothing there since, nor answered a card, nor stopped that answer.
    Not of a chat put away, nor an older one than `STANDS`."""
    later, its_run = aliased(Message), aliased(Run)
    wrote = select(later.id).where(
        later.conversation_id == Message.conversation_id,
        later.role == "user",
        later.created_at > Message.created_at,
    )
    answered = (
        select(Question.id)
        .join(its_run, its_run.id == Question.run_id)
        .where(
            its_run.conversation_id == Message.conversation_id,
            Question.status == "answered",
            Question.answered_at > Message.created_at,
        )
    )
    rows = session.execute(
        select(Message.conversation_id, Message.id, Message.content)
        .join(Conversation, Conversation.id == Message.conversation_id)
        .join(Run, Run.id == Message.run_id)
        .where(
            mine,
            Message.id.between(ASKED_USER, ASKED_USER + "~"),  # (by the key: no LIKE, no scan)
            Message.created_at > now() - STANDS,
            Conversation.archived_at.is_(None),
            Run.status != "cancelled",
            ~wrote.exists(),
            ~answered.exists(),
        )
        .order_by(Message.created_at)
    )
    return {cid: {"message_id": id, "words": _in_short(said)} for cid, id, said in rows}


def _at_limit(session: Session, runner, talk: Conversation, turn: dict | None) -> dict | None:
    """The plan whose limit holds the chat's work up (`BoardLimit`); None: none does."""
    if wait := runner.plan_wait(talk.id):
        return wait
    if talk.archived_at is not None or not turn or turn["status"] != "failed":
        return None
    if not (ended := turn["ended_at"]) or now() - ended.replace(tzinfo=UTC) > STANDS:
        return None
    cut = cut_at_limit(session, talk.id)
    return {"plan": shown_name(cut[1].provider_name or "The model"), "at": None} if cut else None


def waiting_in(conversation: dict) -> int:
    """What of a board's conversation waits for the user: the twin of the page's
    `waitCount` (frontend/src/board/waiting.ts), for what is said without the page."""
    # Each question and secret, or one for anything else the agent waits on.
    asking = sum(
        max(
            agent.get("questions", 0) + agent.get("secrets", 0),
            agent["status"] == "waiting_approval",
        )
        for agent in conversation["agents"]
    )
    turn = conversation.get("turn") or {}
    over = not conversation["agents"] and turn.get("status", "completed") in TERMINAL
    return (conversation["merges_pending"] if over else 0) + asking + bool(turn.get("plan_waits"))


def board_of(
    session: Session, project: Project | None, runner, changed: dict | None = None
) -> dict:
    """One project's board; None: every chat's, of every folder and of none
    - the same few queries either way, however many projects there are."""
    mine = Conversation.project_id == project.id if project else true()
    theirs = BacklogTask.project_id == project.id if project else true()
    talks = session.scalars(
        select(Conversation).where(mine).order_by(Conversation.updated_at.desc())
    ).all()
    # Only the agents whose work is going on; none of what they said or did is read.
    at_work = session.execute(
        select(Agent, Run.conversation_id)
        .join(Run, Run.id == Agent.run_id)
        .join(Conversation, Conversation.id == Run.conversation_id)
        .where(mine, Agent.status.not_in(AGENT_TERMINAL))
        .order_by(Agent.created_at, literal_column("agents.rowid"))
    ).all()
    # The conversation of each agent that is waited for: one whose own work is over
    # still holds what it changed in a working copy that is not taken in yet.
    home: dict[str, str] = {
        holder: cid
        for holder, cid in session.execute(
            select(Agent.id, Run.conversation_id)
            .join(Run, Run.id == Agent.run_id)
            .where(
                Agent.id.in_(
                    [agent.waiting_for["agent_id"] for agent, _cid in at_work if agent.waiting_for]
                )
            )
        )
    }
    # Pending questions and the subset asked by the agent itself (excluding KOLONİ's cards).
    asking = [agent.id for agent, _cid in at_work if runner.asking(agent.id)]
    questions, own = (
        dict(
            session.execute(
                select(Question.agent_id, func.count(Question.id))
                .where(Question.agent_id.in_(asking), Question.status == "pending", *also)
                .group_by(Question.agent_id)
            ).all()
        )
        for also in ((), (Question.leave.is_(False),))
    )
    # Their cards for a secret, which hold up nothing (the page's `asksSecret`).
    secrets: dict[str, int] = dict(
        session.execute(
            select(ToolCall.agent_id, func.count(ToolCall.id))
            .where(
                ToolCall.name == "ask_secret",
                ToolCall.status == "pending",
                ToolCall.started_at.is_not(None),
                ToolCall.agent_id.in_([agent.id for agent, _cid in at_work]),
            )
            .group_by(ToolCall.agent_id)
        ).all()
    )
    # The agents a tool runs for now: their quiet is measured against a longer time.
    in_tool = set(
        session.scalars(
            select(ToolCall.agent_id).where(
                ToolCall.status == "running",
                ToolCall.agent_id.in_([agent.id for agent, _cid in at_work]),
            )
        )
    )
    # Changes put before the user: the agent that made them may have ended its own work. And a
    # copy kept for Take in that holds a file, as the Work page counts it (`keptToTake`).
    pending: dict[str, int] = dict(
        session.execute(
            select(Run.conversation_id, func.count(Merge.id))
            .join(Run, Run.id == Merge.run_id)
            .join(Conversation, Conversation.id == Run.conversation_id)
            .where(
                mine,
                Merge.status == "interrupted",
                Merge.kept_in.is_not(None),
                func.json_array_length(Merge.files) > 0,
            )
            .group_by(Run.conversation_id)
        ).all()
    )
    # Each conversation's last turn: the one sent last (a message sent again after a restart
    # is the newest), else put on record last. A message taken back before its turn started
    # was never a turn (as `topics.latest_of_user` says).
    ranked = (
        select(
            Run.id,
            func.row_number()
            .over(
                partition_by=Run.conversation_id,
                order_by=(Run.created_at.desc(), literal_column("runs.rowid").desc()),
            )
            .label("at"),
        )
        .join(Conversation, Conversation.id == Run.conversation_id)
        .where(mine)
        .where(
            or_(
                Run.status != "cancelled",
                Run.started_at.is_not(None),
                # (work that never began, its plan waiting again: `chain.work_let_go`)
                Run.plan["status"].as_string() == "proposed",
            )
        )
        .subquery()
    )
    runs = session.execute(
        select(
            Run.conversation_id,
            Run.id,
            Run.status,
            Run.started_at,
            Run.ended_at,
            Run.input_tokens,
            Run.output_tokens,
            Run.plan,
        ).where(Run.id.in_(select(ranked.c.id).where(ranked.c.at == 1)))
    ).all()
    ran = [run.id for run in runs]
    # Its agents that started, and their tokens as the chat's turn summary adds them up
    # (`turnTokens`): known only where every one of them said its own.
    started = {
        rid: (n, sent, made) if n_sent == n and n_made == n else (n, None, None)
        for rid, n, sent, made, n_sent, n_made in session.execute(
            select(
                Agent.run_id,
                func.count(Agent.id),
                func.sum(Agent.input_tokens),
                func.sum(Agent.output_tokens),
                func.count(Agent.input_tokens),
                func.count(Agent.output_tokens),
            )
            .where(Agent.run_id.in_(ran), Agent.started_at.is_not(None))
            .group_by(Agent.run_id)
        )
    }
    # The model its Lead ran on: a turn keeps the model's name, only an agent its provider.
    lead = {
        rid: (provider, model)
        for rid, provider, model in session.execute(
            select(Agent.run_id, Agent.provider_name, Agent.model_id).where(
                Agent.run_id.in_(ran), Agent.depth == 0
            )
        )
    }
    turns = {}
    for run in runs:
        # No agent started: what the turn itself kept.
        n, sent, made = started.get(run.id, (0, run.input_tokens, run.output_tokens))
        provider, model = lead.get(run.id, (None, None))
        turns[run.conversation_id] = {
            "id": run.id,
            "status": run.status,
            "started_at": run.started_at,
            "ended_at": run.ended_at,
            "agents": n,
            "provider_name": provider,
            "model_id": model,
            "tokens": None if sent is None or made is None else sent + made,
            "plan_waits": run.status in TERMINAL and (run.plan or {}).get("status") == "proposed",
        }
    agents: dict[str, list[dict]] = {}
    conflicts: dict[tuple[str, str], dict] = {}
    for agent, cid in at_work:
        agents.setdefault(cid, []).append(
            {
                "id": agent.id,
                "name": agent.name,
                "status": "waiting_approval" if runner.asking(agent.id) else agent.status,
                "role": agent.role_name,
                "provider_name": agent.provider_name,
                "model_id": agent.model_id,
                "holds": runner.claims.held_by(agent.id),
                "copy": agent.copy,
                "changed": (changed or {}).get(agent.id),
                "waiting_for": agent.waiting_for,
                "sign": agent.sign,
                "last_event_at": agent.last_event_at,
                "in_tool": agent.id in in_tool,
                "questions": questions.get(agent.id, 0),
                "own_questions": own.get(agent.id, 0),
                "secrets": secrets.get(agent.id, 0),
            }
        )
        wanted = agent.waiting_for
        if not wanted or home.get(wanted["agent_id"], cid) == cid:
            continue
        # A file held in one conversation and waited for in another: one entry for the
        # file and its holder, with everyone of other conversations who waits for it.
        conflict = conflicts.setdefault(
            (wanted["path"], wanted["agent_id"]),
            {
                "path": wanted["path"],
                "holder": {
                    "conversation_id": home[wanted["agent_id"]],
                    "agent_name": wanted["agent_name"],
                },
                "waiting": [],
            },
        )
        conflict["waiting"].append({"conversation_id": cid, "agent_name": agent.name})
    asked = _asked(session, mine)
    return {
        # (The limit is KOLONİ's, every board's; at work: the project's, or in every project.)
        "limit": app_settings(session).max_agents,
        "running": runner.at_work(project.root_path)
        if project
        else sum(runner.at_work(root) for root in session.scalars(select(Project.root_path))),
        "conversations": [
            {
                "conversation_id": talk.id,
                "title": talk.title,
                "agents": agents.get(talk.id, []),
                "merges_pending": pending.get(talk.id, 0),
                "turn": turns.get(talk.id),
                "project_id": talk.project_id,
                "unseen": unseen(talk, turns.get(talk.id)),
                "asked": asked.get(talk.id),
                "at_limit": _at_limit(session, runner, talk, turns.get(talk.id)),
            }
            for talk in talks
        ],
        "conflicts": list(conflicts.values()),
        # (A task with a change waiting that is also in review counts twice: two things.)
        # (Counted here, not in SQL: a JSON column keeps None as JSON null.)
        "backlog_waiting": sum(
            (task.status == "review" or task.status == "proposed" and not backlog.declined(task))
            + (task.pending is not None)
            + (task.status == "todo" and backlog.unseen(task))  # ("Added for you": its OK)
            for task in session.scalars(select(BacklogTask).where(theirs))
        ),
    }
