"""The Work page's reading of a project (`app.api.work`): who is at work, and what finished."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.shapes.schemas import AgentStatus, MergeCommitOut
from app.shapes.schemas_notes import CiWatchOut


class WorkAgent(BaseModel):
    """An agent at work in one of the project's chats. `task` (its job's name, else its task's first
    line; an Orchestrator's: the user's message's) and `chat` are masked, on one line and cut, as a
    decision's words are (`decisions.said`)."""

    id: str
    run_id: str
    conversation_id: str
    chat: str
    name: str
    depth: int  # 0: the Orchestrator
    task: str | None
    status: AgentStatus | Literal["waiting_approval"]
    model_id: str | None
    started_at: datetime | None
    # Whether Stop stops it alone (`stop_agent`'s own rule); the Orchestrator's stops its answer.
    stoppable: bool


class WorkWatch(CiWatchOut):
    chat: str


class WorkFile(BaseModel):
    path: str
    # None: not known.
    additions: int | None = None
    deletions: int | None = None


class WorkDone(BaseModel):
    """A piece of work that finished: an agent, how it ended, and where what it changed is."""

    agent_id: str
    run_id: str
    conversation_id: str
    chat: str
    name: str
    depth: int  # 0: the Orchestrator, which wrote in the project itself
    task: str | None
    status: AgentStatus
    ended_at: datetime
    # "branch" and "copy" wait on the card `merge_id`; None: it changed nothing on record.
    where: Literal["project", "pull_request", "branch", "copy", "discarded"] | None
    merge_id: str | None
    # Whether the Orchestrator put it there; False: you did, or no record says who.
    by_orchestrator: bool
    commit: MergeCommitOut | None
    files: list[WorkFile]


class WorkReportOut(BaseModel):
    """What an agent said at its end, masked; `cut`: its chat has the rest."""

    report: str | None
    cut: bool


class WorkOut(BaseModel):
    at_work: list[WorkAgent]
    watches: list[WorkWatch]
    # What still stands on its branch or in its copy first, of any age; then the last week's,
    # newest first - `more` where there were more.
    finished: list[WorkDone]
    more: bool
    waiting_more: int  # (of those that still stand, how many are not in `finished`)
    # How many pieces of work went into the project since the moment asked; None: none was asked.
    landed: int | None


class McpInUseOut(BaseModel):
    """An MCP server with a call open right now, and the agents that made one."""

    server_id: str
    agents: list[str]


class McpLastUseOut(BaseModel):
    """The last call of an MCP server's tools on record."""

    agent: str
    at: datetime
