"""How agents talk to each other: message_agent and its delivery, into a CLI's turn too.
`TalkMixin` also holds which agents an agent can reach and which team it works in, the tools an
agent is offered at each step, the notes and files handed on with a message, report_git,
command_output and stop_command, and the turn's shared notebook (post_note; read_notes is
`AttachmentsMixin`'s).
"""

import asyncio
import logging
from collections.abc import Callable, Collection
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import func, literal_column, or_, select, update

from app import git
from app.agent import candidates_plans, message_modes
from app.agent.cards import _changes_nothing
from app.agent.ctx import Ctx, announce
from app.agent.summary import _lines_written_out
from app.agent.words import CANT_UNDO, FROM, HANDED, LEADS_LATER, NOT_HEARD
from app.api.recipes import agents_of
from app.db.models import (
    Agent,
    BoardPost,
    ChannelMessage,
    Conversation,
    Message,
    Recipe,
    Role,
    Run,
    ShownFile,
    now,
)
from app.extensions import mcp_client
from app.judge import injection
from app.llm import models_dev
from app.llm.delivery import NOT_SENT, TAKEN, UNKNOWN
from app.llm.providers import list_providers
from app.memory import knows
from app.shapes.schemas import RecipeAgents, RecipeGraph
from app.shapes.serialize import board_post_out, message_out
from app.shell import command_wait
from app.shell.command_runner import longest_seconds
from app.shell.command_wait import COMMAND_OUTPUT_SCHEMA
from app.teams import board, candidates, candidates_apart, recipe_run, team_requests
from app.teams.discussion import MEMORY_HEAD
from app.teams.roles import LEAD, ORCHESTRATOR, closed, list_roles, pickable, team_roles, tools_off
from app.teams.team import guide, quoted
from app.todo import backlog, stories, topics
from app.toolbox import web
from app.toolbox.tools import (
    ATTACHMENTS_PROPERTY,
    ATTACHMENTS_UNREAD,
    CAN,
    FOLDER_PROPERTY,
    MAX_MESSAGE_CHARS,
    ON_BRANCH_PROPERTY,
    READ_ATTACHMENT_SCHEMA,
    RECALL_OUTPUT_SCHEMA,
    REPORT_GIT_SCHEMA,
    STOP_COMMAND_SCHEMA,
    ToolError,
    capped,
    earlier_line,
    pick_schema,
    skill_schemas,
    tool_schemas_for,
    who_line,
)
from app.workspace import Workspace, WorkspaceError, copies, views

if TYPE_CHECKING:
    from app.agent import AgentRunner

# The turn's steps of candidates and its agents' openers (`TalkMixin._candidates_of_turn`).
Turn = tuple[list[set[str]], dict[str, str | None]]

# A message of the agent it works for, into a CLI's turn (a user line): not the user's.
# add_task's and change_task's words scanned for orders (`injection.scan`), and where the warning
# says they were.
PROPOSAL_WORDS = ("title", "detail", "criteria", "story", "evidence")
WHERE = "a task proposed for the To-do list"
CHANGED = "a change to a task of the To-do list"
ASSESSED = "an assessment of a task of the To-do list"


AGENT_STEERED = "{message}\n\n(An agent's words, passed on by KOLONİ - not the user's.)"
NO_REPLY = "It does not reply unless it messages you; go on with your own work."
SENT_WHILE_IT_WORKS = (
    "sent while it works: written into {name}'s current turn - not yet known that it took it; "
    "you are told once it is. " + NO_REPLY
)
# What came of a message written into a CLI's turn, once its CLI shows it: its tool's result
# where it is known by then (`_steer_message`), else KOLONİ's note to its sender (`_message_went`).
# KOLONİ never sends one again.
MESSAGE_WENT = {
    TAKEN: "{name} took your message ({words}) into its turn: it is read in its turn",
    NOT_SENT: (
        "your message ({words}) did not reach {name}'s turn: it is handed to {name} at its next "
        "step, if it takes one"
    ),
    UNKNOWN: (
        "{name}'s turn ended before it showed it took your message ({words}): it may not have "
        "read it; it is not sent again"
    ),
}

# A Claude Code's or Codex's door that did not take it: its turn is over, or about to be.
TURN_ENDING = "{name}'s turn is ending; try again once it has finished"


def _named(name: str) -> str:
    """A sub-agent's name as To-do keeps it beside what it did: KOLONİ's name of it - its role's,
    which a model may have chosen (create_role) -, on one line and cut; "a sub-agent" where it reads
    like orders."""
    name = " ".join(name.split())[:80]
    return "a sub-agent" if injection.scan(name) else name


# What a recipe's runner is told with where its recipe is (else an Orchestrator asks mid-recipe
# whether to copy the work into the project, then ends its turn). (Seen live: in Manual an
# Orchestrator reviewed the work itself instead of running the chosen recipe.)
RECIPE_RULES = (
    "Work a chosen team's recipe covers runs through the recipe: open its step's "
    "roles - never do a step's work (writing, reviewing, testing) yourself in its "
    "place. "
    "While a recipe runs, do not ask the user yourself (no ask_user): the recipe "
    "asks at its Ask me steps. Its work waits on its lead's branch card, for the "
    "Orchestrator's take_in or the user's Merge - never offer to copy it in another way. "
    "Go on step by step to its end. With findings left it goes back along its loop by "
    "itself: open the step it names - never end your turn to ask the user what to do "
    "with them; your report says them and the Orchestrator decides. A role the step "
    "does not name is refused: the way on is the step's own role, or the user's Finish "
    "now or Stop on the team - never offer the user a way round the recipe (you or another role "
    "doing the step's work). When the user says to stop, open no other agent"
)

MAX_MESSAGES_PER_TURN = 30

log = logging.getLogger(__name__)
# The stored recipes that no longer read, each said once (read at every Orchestrator step).
_UNREAD: set[str] = set()


def _counted(name: str, graph: dict) -> tuple[str, RecipeAgents | None] | None:
    """A recipe as pick_teams lists it: its name and its agents (`agents_of`). None where its
    stored drawing no longer reads: it is left out and logged once, so one old recipe fails no
    turn."""
    try:
        return name, agents_of(RecipeGraph.model_validate(graph))
    except Exception as exc:  # (a stored row is untrusted here: whatever it breaks)
        if name not in _UNREAD:
            _UNREAD.add(name)
            log.warning("recipe %r is not offered to pick_teams: %s", name, exc)
        return None


class TalkMixin:
    """The agent runner's part that lets agents message each other and share a notebook."""

    # --- agents talking to each other ----------------------------------------

    def _git_of(self: "AgentRunner", ctx: Ctx) -> dict | None:
        """The project's git as the turn began, for an agent that is a CLI: what it is told of
        and asked to report. None for any other agent, and with no git."""
        return self._git_at.get(ctx.run_id) if getattr(ctx.model, "command", "") else None

    def _reports_git(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether a CLI is offered report_git: one that sees KOLONİ's tools, at its own work
        (not answering a message). Not agy or Codex working with tools of their own: for them,
        what git shows is all that is said."""
        model = ctx.model
        return (
            bool(self._git_of(ctx))
            and not ctx.answering
            and getattr(model, "collaborates", True)
            and not (
                getattr(model, "native", False)
                and getattr(model, "command", "") in ("codex", "agy")
            )
        )

    def _report_git(self: "AgentRunner", ctx: Ctx, args: dict) -> str:
        """report_git: keep what a CLI says it did in git for the turn's end, where it is
        compared with what git shows (`git.turn_note`). Its call's record is what the git map
        shows as said by the CLI: text only, and no folder that is not to be looked at
        (`git.reported`; what that refuses is a ToolError)."""
        try:
            said = git.reported(args, Path(ctx.root or "."))
        except ValueError as exc:
            raise ToolError(str(exc)) from None
        self._git_said.setdefault(ctx.run_id, []).append((ctx.name, said))
        return (
            "Noted. The user sees it on the project's git map, and KOLONİ compares it "
            "with git at the end of the turn."
        )

    def _serving_not(self: "AgentRunner", ctx: Ctx) -> str | None:
        """Why command_output and stop_command are not this agent's; None when they are. They
        are for an agent that may run commands, at its own work, in a turn the user watches:
        where keep_running itself runs, a To-do task's turn too, since its server's card was the
        user's. It goes by the role's tools: a CLI with tools of its own runs its commands with
        them, not with KOLONİ's."""
        if "run_command" not in ctx.tools or ctx.agent_id in self._review_commands:
            return f"not to the {ctx.role} role"
        if ctx.answering:
            return "not while answering a message"
        return None

    def _serving_offered(self: "AgentRunner", ctx: Ctx, tools) -> list[dict]:
        """The schemas of command_output and stop_command, offered beside KOLONİ's run_command
        where `_serving_not` allows them; [] otherwise. They are offered whether or not anything
        keeps running now: the tools are the prompt cache's first part, and a CLI session is
        given its tools once, before it starts any. A call is refused where its id names neither
        a background command of this agent's turn (`_command_later_of`) nor a command of this
        conversation that keeps running or did (`commands.server`). command_output reads one
        that ended; stop_command refuses a server that ended, and says of a background command
        that ended that there is nothing to stop."""
        if "run_command" not in tools or self._serving_not(ctx) is not None:
            return []
        return [COMMAND_OUTPUT_SCHEMA, STOP_COMMAND_SCHEMA]

    async def _serving_call(self: "AgentRunner", ctx: Ctx, name: str, args: dict) -> str:
        """Run command_output or stop_command, held to what `_serving_offered` offers: a CLI keeps
        the tools it was given at its start, and a model may name one it was not given."""
        if (why := self._serving_not(ctx)) is not None:
            raise ToolError(f"{name} is not available: {why}")
        command_id = args.get("id")
        if not isinstance(command_id, str) or not command_id.strip():
            raise ToolError("missing required argument: id")
        waits = command_wait.until_of(args) if name == "command_output" else None
        since = args.get("since")
        if (
            name == "command_output"
            and since is not None
            and (isinstance(since, bool) or not isinstance(since, int) or since < 0)
        ):
            raise ToolError("argument since must be a whole number, 0 or more")
        if (later := self._command_later_of(ctx, command_id.strip())) is not None:
            return await self._command_later_call(ctx, name, later, since, waits)
        command = self.commands.server(ctx.cid, command_id.strip())
        if name == "stop_command":
            return await self.commands.stop_own(command, ctx.agent_id)
        # Read again only where recall_output would give its command's output again: not one
        # read on the user's word for that once (a line that names a secret file), nor another
        # topic's, nor - below the lead - another line's.
        if command.tool_call_id is None:
            raise ToolError("no earlier output of this conversation has that id")
        self._recallable_call(ctx, command.tool_call_id)
        if waits is None:
            return self.commands.output_of(command, since)
        seen = await command_wait.waited(  # (in what it may read: kept, its secrets hidden)
            lambda: self.commands.live_outputs(ctx.cid).get(command.id),
            *waits,
            since,
            lambda: command_wait.kept_output(self._factory, command.id),
        )
        return seen + self.commands.output_of(self.commands.server(ctx.cid, command.id), since)

    def _offered(
        self: "AgentRunner", ctx: Ctx, tools, always: bool = False, show: bool = False
    ) -> list[dict]:
        """The schemas of `tools` for this agent, as things stand right now."""
        if self._hands_code(ctx):  # (kept in ctx.tools: a sub-agent's are capped by them)
            tools = [tool for tool in tools if tool not in HANDED]
        door, running = None, False
        with self._factory() as session:
            # What the user switched off on the Tools page, read at every step.
            off = tools_off(session) | self._kept_from_candidates(session, ctx)
            tools = [tool for tool in tools if tool not in off]
            conversation = session.get_one(Conversation, ctx.cid)
            roles = []
            if "spawn_agent" in tools:
                # Only those it may open now: on, in the chat's teams (its recipe's step), or
                # named; and the teams' leads beside each other.
                door = self._door(session, ctx)
                # A recipe it runs is at work (or starts with its next agent).
                running = any(
                    state["status"] == recipe_run.RUNNING
                    if (state := self._live_state(row, ctx.run_id))
                    else self._recipe_of(session, row, team) is not None
                    for row, team in self._runs(session, ctx)
                )
                named = self._names_past(session, ctx)
                roles = [role for role in list_roles(session) if not closed(role, door, named)] + [
                    lead for _r, _t, lead in self._rows(session, ctx.cid) if lead and not ctx.depth
                ]
            # Orchestrator decides: the Orchestrator at its own work picks the chat's teams.
            may = [] if self._no_pick(ctx, conversation) else pickable(session)
            pick = (
                [
                    pick_schema(
                        [(team, team_roles(session, team)) for team in may],
                        [  # (each with its agents, as the Recipes list says them)
                            one
                            for name, graph in session.execute(
                                select(Recipe.name, Recipe.graph).order_by(Recipe.created_at)
                            )
                            if (one := _counted(name, graph)) is not None
                        ],
                    )
                ]
                if may
                else []
            )
            # Read at every step, like the roles: what the user unticks is gone at once.
            team = (
                guide(list_providers(session), models_dev.load(self.settings.runtime_root))
                if "spawn_agent" in tools
                else []
            )
            files = self._files_of(session, ctx)
            # (what run_command's schema says is its most - the app's longest command)
            cap = longest_seconds(session)
            # (No team's tools for KOLONİ's Reviewer: it reads, `_review_refuses`.)
            between = (
                []
                if ctx.agent_id in (self._read_only_agents)
                else team_requests.schemas(self, session, ctx)
            )
            apart = self._candidates_apart(session, ctx.cid, ctx.run_id, ctx.agent_id)
        also = [] if ctx.depth else self._living_in(ctx.cid)
        facts = self._who(ctx.run_id, also) if {"message_agent", "discuss"} & set(tools) else {}
        reachable = (
            [
                who_line(other.name, other.role, *facts[other.agent_id], CAN[kind])
                for other, kind in self._reachable(ctx)
            ]
            + self._lead_reach(ctx, facts)
            if "message_agent" in tools
            else []
        )
        others = (
            [
                who_line(other.name, other.role, *known)
                for agent_id, known in facts.items()
                if agent_id != ctx.agent_id
                and agent_id not in apart
                and (other := self._ctxs.get(agent_id))
                and known[2] in ("running", "queued", "waiting", "blocked", "completed", "failed")
            ]
            if "discuss" in tools
            else []
        )
        earlier = (
            [
                earlier_line(
                    before.name,
                    before.role,
                    before.provider,
                    # (One Copilot's auto or fusion picked goes on with that: `_ran_on_before`.)
                    before.model_from
                    if before.model_from in ("auto", "fusion")
                    else None
                    if before.model_from == "settings"
                    else before.model,
                    before.status,
                    before.task,
                    before.turn,
                )
                for before in self._earlier(ctx)
            ]
            if "message_agent" in tools
            else []
        )
        # shortcut: a CLI working with its own tools is given its skills whole in its
        # instructions (`_skills_told`), not use_skill; measure the CLIs' own skill folders
        # with the real CLIs.
        known = [] if getattr(ctx.model, "native", False) else self._skills(ctx)
        schemas = tool_schemas_for(
            tools,
            roles,
            reachable,
            always,
            team,
            others,
            earlier,
            show and ctx.agent_id not in self._read_only_agents,
        )
        schemas = [capped(s, cap) if s["function"]["name"] == "run_command" else s for s in schemas]
        if ctx.agent_id not in self._read_only_agents:  # (KOLONİ's Reviewer: lookup, no memory)
            schemas = knows.one_look_up(schemas)  # (one look-up tool)
        # (with the To-do list's tools: the jobs go onto it)
        at = next(
            (i + 1 for i, s in enumerate(schemas) if s["function"]["name"] == "assess_task"),
            len(schemas),
        )
        # (and run_checks, read_status)
        schemas[at:at] = self._checks_schemas(ctx) + self._status_schemas(ctx)
        if door is not None and door.step and door.step[1]:
            self._offered_step(ctx, schemas, door.step, running)
        if self._reports_git(ctx):
            schemas = [*schemas, REPORT_GIT_SCHEMA]
        if files:
            schemas = self._offered_files(schemas, off)
        if ctx.part or ctx.depth == 0 and self._map_told(ctx):
            # spawn_agent's folder: only with parts to name (the Orchestrator's brief lists
            # them); a project of one part is offered spawn_agent without it.
            for spawn in (s["function"] for s in schemas if s["function"]["name"] == "spawn_agent"):
                spawn["parameters"]["properties"]["folder"] = FOLDER_PROPERTY
        if self._no_branch_here(ctx) is None:
            # spawn_agent's on_branch: only where it can be had - not offered elsewhere.
            for spawn in (s["function"] for s in schemas if s["function"]["name"] == "spawn_agent"):
                spawn["parameters"]["properties"]["on_branch"] = ON_BRANCH_PROPERTY
        self._at_work_offered(ctx, schemas)  # (background, stop_agent)
        if (
            getattr(ctx.model, "collaborates", True)
            and not ctx.answering
            and ("recall_output" not in off)
        ):
            # At its own work, as show is; always, not only once something was cut: the tools
            # are the cache's first part.
            schemas = [*schemas, RECALL_OUTPUT_SCHEMA]
        schemas += self._serving_offered(ctx, tools)
        # (A turn of plans' candidates: its allow-list alone - `candidates_plans.allowed`.)
        return candidates_plans.offered(
            self,
            ctx,
            schemas
            + between
            + [mcp_client.schema(server.name, tool) for server, tool in self._mcp(ctx).values()]
            + skill_schemas(
                known, "run_command" in tools and ctx.agent_id not in (self._review_commands)
            )
            + pick,
        )  # (a skill's script: not for KOLONİ's Reviewer)

    def _offered_step(
        self: "AgentRunner",
        ctx: Ctx,
        schemas: list[dict],
        step: tuple[frozenset[str], str],
        running: bool,
    ) -> None:
        """In a recipe's step (`Door.step`), tell spawn_agent where the recipe is: the step now,
        the roles refused in this turn that the step does not name, and, while the recipe runs,
        its rules (`RECIPE_RULES`)."""
        # Where the chat's recipes are, read at every step as the roles are - and the roles
        # refused in this turn, else one of them is asked for again first.
        refused = sorted(
            role
            for role in self._refused_roles.get(ctx.run_id, ())
            if role.casefold() not in step[0]
        )
        for spawn in (s["function"] for s in schemas if s["function"]["name"] == "spawn_agent"):
            spawn["description"] += (
                f"\nNow: {step[1]}."
                + (
                    f"\nRefused in this turn, and no role of this step either: "
                    f"{', '.join(refused)}. Do not ask for {'it' if len(refused) == 1 else 'them'}"
                    " again here: open the step's own roles."
                    if refused
                    else ""
                )
                + (f"\n{RECIPE_RULES}." if running else "")
            )

    def _offered_files(self: "AgentRunner", schemas: list[dict], off: frozenset[str]) -> list[dict]:
        """The schemas where the user attached files: spawn_agent and message_agent take
        `attachments` (its unread form where read_attachment is switched off), and
        read_attachment is added unless it is switched off."""
        # The files the user attached: read, and handed on by their names.
        for one in (
            s["function"]
            for s in schemas
            if s["function"]["name"] in ("spawn_agent", "message_agent")
        ):
            one["parameters"]["properties"]["attachments"] = (
                ATTACHMENTS_PROPERTY if ("read_attachment" not in off) else ATTACHMENTS_UNREAD
            )
        if "read_attachment" not in off:
            schemas = [*schemas, READ_ATTACHMENT_SCHEMA]
        return schemas

    def _earlier(self: "AgentRunner", ctx: Ctx) -> list[topics.Earlier]:
        """The agents of earlier turns of the topic that this agent can go on with, read off the
        record each time: for the Orchestrator at its own work, the ones `topics.continuable`
        finds; [] for anyone else. Going on with an agent is opening one: an Orchestrator whose
        role may not open agents (no spawn_agent) is offered none and reaches none."""
        if ctx.depth != 0 or ctx.answering or "spawn_agent" not in ctx.tools:
            return []
        with self._factory() as session:
            return topics.continuable(session, ctx.run_id)

    def _who(
        self: "AgentRunner", run_id: str, also: list[str] | None = None
    ) -> dict[str, tuple[str | None, str | None, str, str | None]]:
        """Each agent of a turn by id, oldest first - and the agents `also` (the chat's at work
        past their answer, `_reachable`): where it runs (provider, model), its state and its task.
        One answering a message keeps, for everyone else, the state it had."""
        with self._factory() as session:
            rows = session.execute(
                select(Agent.id, Agent.provider_name, Agent.model_id, Agent.status, Agent.task)
                .where(or_(Agent.run_id == run_id, Agent.id.in_(also or [])))
                .order_by(Agent.created_at, literal_column("agents.rowid"))
            ).all()
        # One that is answering somebody is, for everyone else, still what it was.
        return {
            agent_id: (provider, model, self._answering.get(agent_id, status), task)
            for agent_id, provider, model, status, task in rows
        }

    def _from(
        self: "AgentRunner",
        ctx: Ctx,
        message_id: str,
        sender: str | None,
        name: str,
        relation: str,
        content: str,
    ) -> str:
        """A message from another agent as its receiver reads it. A note - nobody waits
        for an answer to it - also says how to answer, when its sender can be reached."""
        how = ""
        if (
            message_id in self._notes
            and "message_agent" in ctx.tools
            and any(other.agent_id == sender for other, _kind in self._reachable(ctx))
        ):
            how = f'; reply with message_agent(to="{name}")'
        # (What comes from elsewhere is KOLONİ's own words, and what the agent it works for
        # says is its word: neither is looked at.)
        # Nor what a member keeps of a discussion: it holds the user's words too.
        said = (
            injection.noted(content, "agent")
            if sender
            and relation not in ("elsewhere", "above")
            and not self._is_above(sender, ctx)
            and not (content.startswith(MEMORY_HEAD))
            else content
        )
        return f"Message from {name} ({FROM[relation]}{how}):\n\n{said}"

    def _is_above(self: "AgentRunner", agent_id: str, other: Ctx) -> bool:
        """Whether the agent is somewhere in the chain that opened `other`."""
        walk = other.parent_id
        while walk is not None:
            if walk == agent_id:
                return True
            parent = self._ctxs.get(walk)
            walk = parent.parent_id if parent else None
        return False

    def _reachable(self: "AgentRunner", ctx: Ctx) -> list[tuple[Ctx, str]]:
        """The agents this one can message now, each with how the message reaches it:
        "continue" (a finished agent below it works on), "answer" (read-only), "note" (one at
        work is handed it at its next step) or "steer" (written into the turn of a CLI below it
        that has a door). [] while this agent answers a message."""
        if ctx.answering:
            return []
        # (the Orchestrator reaches its chat's agents at work past their answer too, as
        # agents_at_work lists them: a note at their next step)
        living = [] if ctx.depth else self._living_in(ctx.cid)
        with self._factory() as session:
            rows = session.execute(
                select(Agent.id, Agent.status)
                .where(or_(Agent.run_id == ctx.run_id, Agent.id.in_(living)))
                .order_by(Agent.created_at, literal_column("agents.rowid"))
            ).all()
            apart = self._candidates_apart(session, ctx.cid, ctx.run_id, ctx.agent_id)
        found: list[tuple[Ctx, str]] = []
        for agent_id, status in rows:
            other = self._ctxs.get(agent_id)
            if other is None or agent_id == ctx.agent_id or agent_id in apart:
                continue
            # One that is answering somebody is, for everyone else, still what it was.
            status = self._answering.get(agent_id, status)
            # One that waits for the user's word alone is shown "waiting", but for a message it
            # is at work as before - a note for its next step, or steered through a CLI's door;
            # "answer" would leave an Orchestrator on a CLI out of reach while it asks.
            if status == "waiting" and self._asks.get(agent_id) and not self._out.get(agent_id):
                status = "running"
            if status in ("completed", "failed"):
                kind = "continue" if self._is_above(ctx.agent_id, other) else "answer"
            elif status == "waiting":
                kind = "answer"
            elif status in ("running", "queued", "blocked"):
                if agent_id in self._halted:  # (its team was stopped - no next step)
                    continue
                # One that waits for a file is at work: it takes its next step when the
                # file is its own.
                kind = "note"
            else:
                continue
            # A CLI working with its own tools cannot be held to reading, and there is
            # no telling when, if ever, a note would reach it - but for the agent it works for,
            # into its turn, where its CLI has a door ("steer", `_steer_message`).
            if kind != "continue" and getattr(other.model, "native", False):
                if not (
                    kind == "note"
                    and agent_id in self._doors
                    and self._is_above(ctx.agent_id, other)
                ):
                    continue
                kind = "steer"
            found.append((other, kind))
        return found

    async def _message(self: "AgentRunner", ctx: Ctx, call_id: str, args: dict) -> tuple[str, str]:
        """message_agent: give another agent a turn on a message, and return its reply. A name
        that no agent of this turn has may be that of an agent of an earlier turn of the topic:
        the Orchestrator goes on with it (`_go_on`), which is opening an agent. With `how`
        "leave" or "now", where it is offered (`message_modes.how_of`: an Orchestrator on an API
        model), the sender goes on with its work and the reply comes later as a note; elsewhere,
        and for an earlier turn's agent, it is sent as a reply. One of an agent that outlives its
        answer to its Orchestrator is left for it and wakes an answer (`_to_lead_later`)."""
        to, body = args.get("to"), args.get("message")
        if not isinstance(to, str) or not to.strip():
            raise ToolError("missing required argument: to")
        if not isinstance(body, str) or not body.strip():
            raise ToolError("missing required argument: message")
        to, body = " ".join(to.split()), _lines_written_out(body.strip())
        # An agent told of the Orchestrator may write to it by that title.
        # shortcut: a team's coordinator is not mapped back to its lead's name; add it if seen.
        if to.casefold() == ORCHESTRATOR.casefold():
            to = LEAD
        if len(body) > MAX_MESSAGE_CHARS:
            raise ToolError(f"a message has at most {MAX_MESSAGE_CHARS} characters")
        if to.casefold() == ctx.name.casefold():
            raise ToolError("you cannot message yourself")
        handed_files = self._named_files(ctx, args.get("attachments"))
        reachable = self._reachable(ctx)
        match = next((m for m in reachable if m[0].name.casefold() == to.casefold()), None)
        how, told = message_modes.how_of(self, ctx, args.get("how"))
        if (lead := self._lead_later(ctx, to, match)) is not None:  # (it outlives its answer)
            self._within_limit(ctx)
            return "succeeded", told + self._to_lead_later(ctx, lead, body, handed_files)
        if match is None:
            status, result = await self._message_unknown(ctx, call_id, to, body, reachable)
            earlier = message_modes.EARLIER.format(how=how) if how != "reply" else ""
            return status, told + earlier + result
        target, kind = match
        with self._factory() as session:  # (before `how`: leave and now are refused too)
            rows = self._rows_of_turn(session, ctx.cid, ctx.run_id)
            states = [self._live_state(row, ctx.run_id) or {} for row, _team, _lead in rows]
        if candidates.picked_work(states, target.agent_id):
            raise ToolError(candidates.WORK_PICKED.format(name=target.name))
        self._within_limit(ctx)
        if how != "reply":
            return await message_modes.left(
                self, ctx, call_id, target, kind, body, handed_files, how
            )
        status, result = await self._message_to(ctx, call_id, target, kind, body, handed_files)
        return status, told + result

    async def _message_to(
        self: "AgentRunner",
        ctx: Ctx,
        call_id: str,
        target: Ctx,
        kind: str,
        body: str,
        handed_files: list,
    ) -> tuple[str, str]:
        """Deliver a message sent with `how` "reply", once its caller checked its reach and the
        turn's limit: steered into a CLI's turn or left as a note for one at work (no reply is
        waited for), else taken in a turn of the receiver's, whose reply is returned."""
        if kind == "steer":  # (its files only once its CLI took the message)
            return await self._steer_message(ctx, target, body, handed_files)
        # shortcut: not with an earlier turn's agent gone on with (`_go_on`); hand them there
        # too if a Lead is seen to do it.
        self._hand_files(ctx, handed_files, target.agent_id)
        if kind == "note":
            # It is at work: the message is left for its next step, and nobody waits. No
            # promise that it is read: one that takes no further step is never handed it.
            self._send(ctx, target, body, delivered=False)
            self._channel(ctx, ctx.agent_id, target.agent_id, "note", body)
            return "succeeded", (
                f"noted: {target.name} is at work and is handed this at its next step, if "
                "it takes one. It does not reply unless it messages you; go on with your "
                "own work."
            )
        return await self._message_turn(ctx, call_id, target, body)

    async def _message_unknown(
        self: "AgentRunner", ctx: Ctx, call_id: str, to: str, body: str, reachable
    ) -> tuple[str, str]:
        """A message to a name the sender cannot reach now. An agent of an earlier turn of the
        topic goes on with it, and its reply is returned; otherwise a ToolError says why not
        and, but for a lead not at work yet, who can be reached."""
        known = next(
            (
                c
                for c in self._ctxs.values()
                if c.run_id == ctx.run_id and c.name.casefold() == to.casefold()
            ),
            None,
        )
        # Found by its name, among the agents `_earlier` finds and nowhere else:
        # nothing an agent writes here names an agent of another topic.
        before = [] if known is not None else self._earlier(ctx)
        earlier = next((e for e in before if e.name.casefold() == to.casefold()), None)
        if earlier is not None:  # (one gone on with is below it: its reply is looked at)
            return self._reply_read(ctx, call_id, *await self._go_on(ctx, call_id, earlier, body))
        listed = ", ".join([other.name for other, _kind in reachable] + [e.name for e in before])
        can = f"You can reach: {listed}." if listed else "Right now nobody can be reached."
        if known is None:
            with self._factory() as session:
                if self._a_lead(session, ctx.cid, to):
                    raise ToolError(f"{to} is not at work yet: {LEADS_LATER}")
            raise ToolError(f"there is no agent named {to} in this turn. {can}")
        with self._factory() as session:
            if known.agent_id in self._candidates_apart(session, ctx.cid, ctx.run_id, ctx.agent_id):
                raise ToolError(
                    f"{candidates_apart.NOT_TO_A_SIBLING.format(name=known.name)}. {can}"
                )
        why = self._message_why_not(known)
        raise ToolError(f"{known.name} cannot be messaged by you now: {why}. {can}")

    def _message_why_not(self: "AgentRunner", known: Ctx) -> str:
        """Why an agent of this turn cannot be messaged now, as its sender is told."""
        with self._factory() as session:
            state = session.get_one(Agent, known.agent_id).status
        if state in ("proposed", "rejected"):
            why = "it never ran"
        elif known.agent_id in self._halted:
            why = "its team was stopped, and it takes no next step"
        elif not getattr(known.model, "collaborates", True):
            # A CLI with none of KOLONİ's tools: nothing reaches it while it works.
            why = (
                "it works on its own and cannot be handed a note, so only the agent it "
                "works for can carry on with it, once it has finished"
            )
        elif getattr(known.model, "native", False):
            # (agy reading only: it is given KOLONİ's tools, and it is held to reading.)
            held = (
                "" if getattr(known.model, "reads", False) else (" that cannot be held to reading")
            )
            why = (
                f"it works with tools of its own{held}, so only the agent it works for "
                "can message it"
            )
        else:
            why = "it is not at work, waiting or finished"
        return why

    async def _message_turn(
        self: "AgentRunner", ctx: Ctx, call_id: str, target: Ctx, body: str
    ) -> tuple[str, str]:
        """The receiver's turn on a message, taken once it is the sender's to give. Its reach
        and the limit are checked again after the wait: the receiver may now be at work (a
        note), reached through its CLI's door, or out of reach (ToolError)."""
        async with self._handing_over(ctx), self._turn_of(target.agent_id):
            # Things may have moved while this waited its turn with the receiver.
            self._within_limit(ctx)
            now_kind = next(
                (k for other, k in self._reachable(ctx) if other.agent_id == target.agent_id),
                None,
            )
            if now_kind == "steer":  # (its files are handed already)
                return await self._steer_message(ctx, target, body, [])
            if now_kind == "note":
                self._send(ctx, target, body, delivered=False)
                self._channel(ctx, ctx.agent_id, target.agent_id, "note", body)
                status, result = (
                    "succeeded",
                    (
                        f"noted: {target.name} is at work again and is handed this at its "
                        "next step, if it takes one. It does not reply unless it messages you."
                    ),
                )
            elif now_kind is None:
                raise ToolError(f"{target.name} can no longer be messaged by you")
            else:
                status, result = await self._reply_turn(ctx, target, now_kind, body)
                if status == "succeeded":
                    await self._add_to_guide(ctx, target, call_id, result)
                if not self._is_above(target.agent_id, ctx):
                    return self._reply_read(ctx, call_id, status, result)
        return status, result

    async def _steer_message(
        self: "AgentRunner", ctx: Ctx, target: Ctx, body: str, files: list
    ) -> tuple[str, str]:
        """Write a message of the agent a CLI works for into the CLI's turn while it works (kind
        "steer", through its CLI's door: `_reachable`). It is written as that agent's words,
        `quoted()`, never as the user's, and is on record in the CLI's conversation, with its
        `files`, once the door wrote it into the CLI's turn, before it may be known whether the
        CLI took it. Its sender is told what came of it: in this result where
        that is known by now, else once it is (`_message_went`). It is never sent again."""
        said = AGENT_STEERED.format(
            message=self._from(target, "", ctx.agent_id, ctx.name, "above", quoted(body))
        )
        sent = await self._steer_sent(target, said, kept=True)
        if isinstance(sent, str):
            raise ToolError(
                f"{target.name} cannot be messaged by you now: "
                f"{self._not_taken(target, sent, door=True)}"
            )
        self._hand_files(ctx, files, target.agent_id)
        note = self._send(ctx, target, body, delivered=True)
        self._channel(ctx, ctx.agent_id, target.agent_id, "note", body)
        if sent is not None and sent.outcome is not None:  # (known by now: Codex answers at once)
            went = MESSAGE_WENT[sent.outcome].format(name=target.name, words=quoted(body[:200]))
            return "succeeded", f"{went}. {NO_REPLY}"
        if sent is not None:
            sent.then(lambda outcome: self._message_went(ctx.agent_id, target, body, note, outcome))
        return "succeeded", SENT_WHILE_IT_WORKS.format(name=target.name)

    def _message_went(
        self: "AgentRunner", sender_id: str, target: Ctx, body: str, note: str, outcome: str
    ) -> None:
        """Tell the agent that sent a message steered into a CLI's turn what came of it, once
        known, while the sender is at work: it is never left believing the message was acted on.
        Taken is only said from the sender's next step on (`_nudge`): a note would wake it for a
        step of its own. Not sent (the CLI's no after STEER_SECONDS): the message's `note` is put
        back (`_put_back`)."""
        if outcome == NOT_SENT:
            self._put_back(target, note)
        if (sender := self._ctxs.get(sender_id)) is None:
            return
        went = (
            f"KOLONİ: {MESSAGE_WENT[outcome].format(name=target.name, words=quoted(body[:200]))}."
        )
        if outcome == TAKEN:
            self._nudge(sender, went)
        else:  # (a note, read as it comes: it may act on it)
            self._send(sender, sender, went, delivered=False, koloni=True)

    @staticmethod
    def _not_taken(ctx: Ctx, why: str, door: bool) -> str:
        """Why a steered message did not reach the CLI, as its sender is told. Where it had a
        `door` that did not take it, its turn is ending (a Claude Code's or Codex's): it is not a
        CLI that hears nothing. Otherwise the reason `why`, without CANT_UNDO before it."""
        name = ctx.name or ctx.role
        ending = door and why == NOT_HEARD.format(name=name)
        return TURN_ENDING.format(name=name) if ending else why.removeprefix(CANT_UNDO)

    def _reply_read(
        self: "AgentRunner", ctx: Ctx, call_id: str, status: str, result: str
    ) -> tuple[str, str]:
        """Another agent's reply as the agent that messaged it reads it: after the injection note
        where it reads like orders. Not called for a reply of the agent the sender works for."""
        if self._orders(ctx, "agent", "another agent's reply", result, call_id):
            result = f"{injection.NOTE}\n{result}"
        return status, result

    def _within_limit(self: "AgentRunner", ctx: Ctx, room: int = 1) -> None:
        """Refused (ToolError) where the turn's messages between agents leave no `room` under
        MAX_MESSAGES_PER_TURN. A message left takes two, its note and the turn it may start; that
        turn is counted while it is still to come (`_left`)."""
        with self._factory() as session:
            sent = session.scalar(
                select(func.count())
                .select_from(ChannelMessage)
                .where(
                    ChannelMessage.run_id == ctx.run_id,
                    ChannelMessage.kind.in_(("message", "note")),
                )
            )
        if (sent or 0) + len(self._left.get(ctx.run_id, ())) + room > MAX_MESSAGES_PER_TURN:
            raise ToolError(
                f"limit of {MAX_MESSAGES_PER_TURN} messages between agents per turn "
                "reached. Go on with what you know."
            )

    def _send(
        self: "AgentRunner",
        ctx: Ctx,
        target: Ctx,
        body: str,
        delivered: bool,
        koloni: bool = False,
        record: str | None = None,
        by_koloni: bool = False,
    ) -> str:
        """Put a message from one agent into another's conversation and return its id. It goes
        into the receiver's turn: the two are of one turn, except where KOLONİ tells of a file
        held by an agent of another conversation. With `koloni` it is KOLONİ's own word (from
        nobody), read as it is. `record`: `ledger.did`'s line where KOLONİ appended it to `body`
        (`Message.record`), never an agent's. `by_koloni`: KOLONİ wrote `body` itself, sent in
        `ctx`'s name (`Message.by_koloni`) - never where an agent's words are the body."""
        with self._factory() as session:
            inbound = Message(
                conversation_id=target.cid,
                run_id=target.run_id,
                agent_id=target.agent_id,
                from_agent_id=None if koloni else ctx.agent_id,
                role="agent",
                content=body,
                status="complete",
                delivered_at=now() if delivered else None,
                record=record,
                by_koloni=by_koloni or None,
            )
            session.add(inbound)
            session.commit()
            inbound_id, payload = inbound.id, message_out(inbound)
        if not delivered:
            self._notes[inbound_id] = target.run_id
        self.bus.emit(target.cid, target.run_id, "message.created", payload)
        return inbound_id

    def _put_back(self: "AgentRunner", ctx: Ctx, note: str) -> None:
        """Mark a message undelivered again: on its record as delivered, but its CLI's turn said
        no to it after STEER_SECONDS. It is handed at the CLI's next step, or with its next KOLONİ
        tool result (`_deliver`)."""
        with self._factory() as session:
            session.get_one(Message, note).delivered_at = None
            session.commit()
        self._notes[note] = ctx.run_id

    def _deliver(self: "AgentRunner", ctx: Ctx) -> list[str]:
        """Hand an agent the notes left for it and what is new to it on the turn's notebook;
        returns them as it will read them.
        shortcut: an answer turn of the Orchestrator's (to an agent's message) is handed its notes
        too - a word of the user's about an agent (`to_lead`) is then read there, and no step of
        its own answers the user; keep that note for its own step if that is seen.
        The API Orchestrator of a chat's answer takes the notes earlier answers left unread - their
        agents' reports (`_adopt_notes`)."""
        self._adopt_notes(ctx)
        with self._factory() as session:
            # Not in a turn taken to answer or to speak: the notebook waits for its own work.
            handed = [] if ctx.answering else self._hand_notes(session, ctx)
            waiting = session.scalars(
                select(Message)
                .where(Message.agent_id == ctx.agent_id, Message.role == "agent")
                .where(Message.delivered_at.is_(None), Message.run_id == ctx.run_id)
                .order_by(Message.created_at, literal_column("messages.rowid"))
            ).all()
            if ctx.answering or ctx.discussion:  # (a message left is its own work's to read)
                waiting = [one for one in waiting if one.id not in self._left.get(ctx.run_id, ())]
            if not waiting and not handed:
                return []
            # (its chat's: a report adopted from an earlier answer is not far)
            rows = session.execute(
                select(Agent.id, Agent.name, Agent.run_id)
                .join(Run, Run.id == Agent.run_id)
                .where(Run.conversation_id == ctx.cid)
            ).all()
            names = {one: name for one, name, _run in rows}
            # (an earlier answer's agent's report: handed as data, framed - `_adopt_notes`)
            earlier = {one for one, _name, run_id in rows if run_id != ctx.run_id}
            for message in waiting:
                message.delivered_at = now()
            # One commit: the notes in its conversation and the mark of how far it has
            # read are both on record, or neither is.
            session.commit()
            payloads = [message_out(message) for message in waiting]
            notes = [
                (
                    m.id,
                    m.from_agent_id,
                    names.get(m.from_agent_id or "", "another agent"),
                    m.content,
                )
                for m in waiting
            ]
            # One from an agent that is not of this turn: of another conversation.
            far = {
                m.from_agent_id: session.scalar(
                    select(Agent.name).where(Agent.id == m.from_agent_id)
                )
                for m in waiting
                if m.from_agent_id and m.from_agent_id not in names
            }
            new = [message_out(message) for message in handed]
            of = {
                post.id: post
                for post in session.scalars(
                    select(BoardPost).where(BoardPost.id.in_([m.board_post_id for m in handed]))
                )
            }
            from_notebook = [
                board.handed(
                    board.labelled(names.get(m.from_agent_id, "another agent"), of[m.board_post_id])
                    if m.from_agent_id
                    else None,
                    self._note_from(ctx, m.from_agent_id, of[m.board_post_id]),
                    m.content,
                    of[m.board_post_id].koloni,
                )
                for m in handed
            ]
            # Other agents' words (not KOLONİ's, from elsewhere or on the notebook): their
            # note to the agent is where it reads them (`_from`, `board.handed`).
            heard = [
                (f"a message from {name}", content)
                for _id, sender, name, content in notes
                if sender and sender not in far and not self._is_above(sender, ctx)
            ] + [
                (f"a note from {names.get(m.from_agent_id, 'another agent')}", m.content)
                for m in handed
                if m.from_agent_id
                and not of[m.board_post_id].koloni
                and m.from_agent_id != ctx.parent_id
            ]
        for payload in payloads:
            self.bus.emit(ctx.cid, ctx.run_id, "message.completed", payload)
        for payload in new:
            self.bus.emit(ctx.cid, ctx.run_id, "message.created", payload)
        for where, content in heard:
            self._orders(ctx, "agent", where, content)

        def relation(sender: str) -> str:
            # As its conversation says it later (`_history`): one of its sub-agents is "below".
            if sender in far:
                return "elsewhere"
            below = self._ctxs.get(sender)
            return "below" if below is not None and self._is_above(ctx.agent_id, below) else "other"

        return [
            # (From nobody: KOLONİ's own word, `_send(koloni=True)`, read as it is.)
            content
            if sender is None
            else self._from(
                ctx,
                message_id,
                sender,
                far.get(sender) or name,
                relation(sender),
                web.framed(content, self._framed_as(sender, name))
                if sender in earlier
                else content,
            )
            for message_id, sender, name, content in notes
        ] + from_notebook

    @staticmethod
    def _note_from(ctx: Ctx, writer: str | None, post: BoardPost) -> str:
        """Who a note on the notebook is from, to the agent handed it. The agent that
        opened it is the one it works for - and its note is still no task."""
        return (
            board.FROM_ABOVE.format(
                whom="your team"
                if post.team_id and not post.everyone
                else "every agent of this turn"
            )
            if (writer and writer == ctx.parent_id)
            else FROM["other"]
        )

    def _hand_notes(self: "AgentRunner", session, ctx: Ctx) -> list[Message]:
        """Write the notebook's notes this agent has not seen into its conversation, and
        move its mark past them - in the caller's transaction, which commits both. Its
        own notes are passed over, and another team's (its mark moves past them too). The
        mark only moves from where it was read: were two deliveries to the same agent ever
        under way, the second hands over nothing."""
        seen = session.scalar(select(Agent.board_seen).where(Agent.id == ctx.agent_id)) or 0
        posts = session.scalars(
            select(BoardPost)
            .where(BoardPost.run_id == ctx.run_id, BoardPost.seq > seen)
            .order_by(BoardPost.seq)
        ).all()
        if not posts:
            return []
        reads = self._reader(session, ctx)
        moved = session.execute(
            update(Agent)
            .where(Agent.id == ctx.agent_id, Agent.board_seen == seen)
            .values(board_seen=posts[-1].seq)
        )
        if moved.rowcount != 1:
            session.rollback()
            return []
        rows = [
            Message(
                conversation_id=ctx.cid,
                run_id=ctx.run_id,
                agent_id=ctx.agent_id,
                from_agent_id=post.agent_id,
                role="agent",
                content=post.content,
                status="complete",
                delivered_at=now(),
                board_post_id=post.id,
            )
            for post in posts
            if post.agent_id != ctx.agent_id and reads(post)
        ]
        session.add_all(rows)
        return rows

    def _team_of(
        self: "AgentRunner", session, cid: str, run_id: str, agent_id: str
    ) -> tuple[str, str] | None:
        """The team an agent of a turn works in, as (id, name), by the rule the canvas frames its
        agents by. Where a row of the chat's teams ran in the turn: the row whose agents it is
        among. Otherwise by roles: the team whose lead opened it or an agent above it; else the
        first of the chat's teams that has its role or is led by it; else the same for the agent
        that opened it. So a Coder that Backend's lead opened, and its helper, are Backend's,
        though the Web app team comes first and has a Coder too. None: the Orchestrator, an agent
        of no team, a chat with no teams.
        shortcut: where a row ran, an agent in none (one kept beside a recipe) is of no team, and
        every team reads its notes; give it its opener's team if that is met."""
        rows = self._rows(session, cid)
        if not rows:
            return None
        ran = [
            (row.state or {}, team)
            for row, team, _lead in rows
            if (row.state or {}).get("run_id") == run_id
        ]
        if ran:
            return next(
                (
                    (team.id, team.name)
                    for state, team in ran
                    if agent_id in state.get("agents", ())
                ),
                None,
            )
        roles = self._chat_roles(session, rows)
        led = {lead.name: team for _row, team, lead in rows if lead}
        walk = session.get(Agent, agent_id)
        while walk is not None and walk.depth > 0:  # (what a lead opened, and all under it)
            opener = session.get(Agent, walk.parent_agent_id or "")
            if opener is not None and opener.role_name in led:
                return led[opener.role_name].id, led[opener.role_name].name
            walk = opener
        while agent_id:
            agent = session.get(Agent, agent_id)
            if agent is None or agent.depth == 0:
                return None
            found = next(
                (team for _row, team, _lead in rows if agent.role_name in roles[team.id]), None
            )
            if found is not None:
                return found.id, found.name
            agent_id = agent.parent_agent_id or ""
        return None

    @staticmethod
    def _chat_roles(session, rows) -> dict[str, set[str]]:
        """Each of the chat's teams' roles by the team's id: those that are on, and its lead."""
        return {
            team.id: {
                *team_roles(session, team),
                *session.scalars(select(Role.name).where(Role.id == team.lead_role_id)),
            }
            for _row, team, _lead in rows
        }

    def _between(
        self: "AgentRunner", session, ctx: Ctx, roles: list[str], agents: list[str]
    ) -> list[str]:
        """The names of the teams a discussion's members come from (these `roles`, and these
        `agents` of the turn), where no one of the chat's teams holds them all: a discussion
        between teams. [] within one team, or in a chat with no teams. A role is of each team
        that has it or is led by it; an agent is of its team (`_team_of`); one of no team holds
        nobody back."""
        rows = self._rows(session, ctx.cid)
        if not rows:
            return []
        of = self._chat_roles(session, rows)
        held = [{team for team, names in of.items() if role in names} for role in roles] + [
            {found[0]}
            for agent in agents
            if (found := self._team_of(session, ctx.cid, ctx.run_id, agent))
        ]
        held = [one for one in held if one]
        if len(held) < 2 or set.intersection(*held):
            return []
        order = [team.id for _row, team, _lead in rows]
        named = {min(one, key=order.index) for one in held}  # (the first of the chat's it is in)
        return [team.name for _row, team, _lead in rows if team.id in named]

    def _leads_teams(self: "AgentRunner", session, ctx: Ctx) -> bool:
        """Whether this agent may bring teams together (a discussion, a note for every team): the
        Lead, or the lead of one of the chat's teams that runs it beside another (`_rows`)."""
        return ctx.depth == 0 or any(
            lead is not None and lead.name == ctx.role
            for _row, _team, lead in self._rows(session, ctx.cid)
        )

    def _reader(
        self: "AgentRunner", session, ctx: Ctx, turn: Turn | None = None
    ) -> Callable[[BoardPost], bool]:
        """Which notes an agent reads: the Lead every team's; any other its own team's, the
        whole turn's (a note of no team) and one for every team - but none by an agent it is kept
        apart from (`_candidates_apart`: a candidate beside it; `turn`, where read already)."""
        if ctx.depth == 0:
            return lambda _post: True
        team = self._team_of(session, ctx.cid, ctx.run_id, ctx.agent_id)
        mine = team[0] if team else None
        apart = self._candidates_apart(session, ctx.cid, ctx.run_id, ctx.agent_id, turn)
        return lambda post: (
            post.agent_id not in apart
            and (post.team_id is None or post.everyone or post.team_id == mine)
        )

    def _candidates_apart(
        self: "AgentRunner", session, cid: str, run_id: str, agent_id: str, turn: Turn | None = None
    ) -> set[str]:
        """The agents of the turn kept apart from this one, each way (no note, message or talk):
        the other candidates of its step and their helpers (`candidates_apart`); none for an agent
        that is no candidate's. `turn`: `_candidates_of_turn`, where the caller read it already."""
        groups, parents = turn or self._candidates_of_turn(session, cid, run_id)
        return candidates_apart.kept_from(agent_id, groups, parents)

    def _a_candidate(
        self: "AgentRunner", session, cid: str, run_id: str, agent_id: str, turn: Turn | None = None
    ) -> bool:
        """Whether this agent is a candidate of a step, or a helper of one - before the others
        beside it are on record too."""
        groups, parents = turn or self._candidates_of_turn(session, cid, run_id)
        return candidates_apart.candidate_of(agent_id, set().union(*groups), parents) is not None

    def _candidates_of_turn(self: "AgentRunner", session, cid: str, run_id: str) -> Turn:
        """The turn's steps of candidates as seen so far (`candidates_apart.grown`), and each agent
        of the turn with the one that opened it - ([], {}) in a turn with none, its agents unread.
        shortcut: what was seen is kept on the runner for the turn (`_apart_seen`), so a restart
        forgets a step whose row began again; keep it on the turn's record if that is met."""
        rows = [
            (row.team_id, row.state or {})
            for row, _team, _lead in self._rows_of_turn(session, cid, run_id)
        ]
        groups = self._saw_candidates(rows, run_id)
        if not groups:
            return [], {}
        return groups, self._turn_parents(session, run_id)

    def _saw_candidates(self: "AgentRunner", rows: list[tuple[str, dict]], run_id: str) -> list:
        """What is seen of the turn's steps of candidates in these rows (each its team's id and
        its state), added to what was seen before (`_apart_seen`, the one place that holds it):
        as each is opened (`_change_rows`) and as the rule is read. Kept only while the turn is
        at work - a turn over, or one with none, holds nothing."""
        held = self.__dict__.setdefault("_apart_seen", {})
        live = any(one.run_id == run_id for one in self._ctxs.values())
        groups = candidates_apart.grown(
            held.setdefault(run_id, {}) if live else {},
            candidates_apart.steps(rows, run_id),
        )
        if not groups:
            held.pop(run_id, None)
        return groups

    def _turn_parents(self: "AgentRunner", session, run_id: str) -> dict[str, str | None]:
        """Each agent of the turn by its id, with the agent that opened it."""
        return dict(
            session.execute(
                select(Agent.id, Agent.parent_agent_id).where(Agent.run_id == run_id)
            ).all()
        )

    def _kept_from_candidates(self: "AgentRunner", session, ctx: Ctx) -> frozenset[str]:
        """The tools a candidate, or a helper of one, is not offered: none of what it keeps in the
        project's memory may reach the candidates beside it (`candidates_apart.NO_MEMORY`)."""
        mine = self._a_candidate(session, ctx.cid, ctx.run_id, ctx.agent_id)
        return frozenset({"remember"} if mine else ())

    def _forget_apart(self: "AgentRunner", run_id: str) -> None:
        """The turn is over: what was seen of its candidates goes (`_candidates_of_turn`)."""
        self.__dict__.get("_apart_seen", {}).pop(run_id, None)

    # --- the shared notebook ---------------------------------------------------

    def _write_note(
        self: "AgentRunner",
        run_id: str,
        cid: str,
        agent_id: str | None,
        content: str,
        team: tuple[str, str] | None = None,
        everyone: bool = False,
        koloni: bool = False,
    ) -> dict:
        """Put a note on a turn's notebook (the user's, with no agent; KOLONİ's own with
        `koloni`) - on its team's (id, name), or for every team; ToolError when the notebook
        is full.

        Nothing here waits (no await), and it is only ever called on the event loop: a
        note's place in the order is taken and written in one go, so no note can land
        behind the mark of an agent that has already read past it. `_deliver` relies on
        the same."""
        with self._factory() as session:
            last, written = session.execute(
                select(func.max(BoardPost.seq), func.sum(func.length(BoardPost.content))).where(
                    BoardPost.run_id == run_id
                )
            ).one()
            last, written = last or 0, written or 0
            if last >= board.MAX_NOTES_PER_TURN:
                raise ToolError(board.full())
            if written + len(content) > board.room(self.settings.context_char_budget):
                raise ToolError(board.no_room())
            post = BoardPost(
                run_id=run_id,
                conversation_id=cid,
                agent_id=agent_id,
                content=content,
                seq=last + 1,
                team_id=team[0] if team else None,
                team=team[1] if team else None,
                everyone=everyone,
                koloni=koloni,
            )
            session.add(post)
            session.commit()
            payload = board_post_out(post)
        self.bus.emit(cid, run_id, "board.posted", payload)
        return payload

    def _into_notebook(
        self: "AgentRunner", run_id: str, by: str, content: str, agent: bool = True
    ) -> str | None:
        """Put a note for the whole turn (no team's, or for every team) into the job's notebook
        too, in a job's turn: a story's, a To-do task's or a night job's (`stories.from_board`).
        Returns what its writer is told of that; None in a plain chat's turn."""
        with self._factory() as session:
            run = session.get_one(Run, run_id)
            said = stories.from_board(session, run, by, content, agent)
            if said is None:
                return None
            project_id = session.get_one(Conversation, run.conversation_id).project_id
            session.commit()
        if project_id:
            announce(self._factory, self.bus, project_id, "backlog.changed")
        return said

    def _backlog(self: "AgentRunner", ctx: Ctx, name: str, args: dict) -> str:
        """read_backlog, add_task, change_task or assess_task on the backlog of the
        conversation's project (`app.todo.backlog`, whose functions bear the tools' names)."""
        # A task whose words read like orders is proposed on a card marked so, a change of such
        # words not made - and the user warned either way.
        # (an assessment too: later agents read it with the task)
        words = ("text",) if name == "assess_task" else PROPOSAL_WORDS
        orders = (
            injection.scan("\n".join(str(args.get(key) or "") for key in words))
            if name != "read_backlog"
            else []
        )
        if orders and name != "add_task":
            where = ASSESSED if name == "assess_task" else CHANGED
            injection.warn(
                self._factory, self.bus, ctx.cid, ctx.run_id, ctx.agent_id, orders, "agent", where
            )
            raise ToolError(backlog.NOT_CHANGED)
        by = backlog.ORCHESTRATOR if not ctx.depth else _named(ctx.name or ctx.role)
        with self._factory() as session:
            try:
                project_id = backlog.project_of(session, ctx.cid)
                said = (
                    backlog.add_task(session, project_id, args, ctx.cid, orders, ctx.run_id, by)
                    if name == "add_task"
                    else backlog.change_task(session, project_id, args, by, ctx.cid)
                    if name == "change_task"
                    else getattr(backlog, name)(session, project_id, args)
                )
            except backlog.Refused as exc:
                raise ToolError(str(exc)) from None
            session.commit()
        if orders:
            injection.warn(
                self._factory, self.bus, ctx.cid, ctx.run_id, ctx.agent_id, orders, "agent", WHERE
            )
        if name != "read_backlog":
            announce(self._factory, self.bus, project_id, "backlog.changed")
        return said

    def _post_note(self: "AgentRunner", ctx: Ctx, args: dict) -> str:
        """An agent writes on the notebook - its team's, where it works in one; nobody is
        waited for. A team's lead may write for every team (`everyone`)."""
        note, everyone = board.plan_note(args)
        with self._factory() as session:
            team = self._team_of(session, ctx.cid, ctx.run_id, ctx.agent_id)
            if everyone and team is not None and not self._leads_teams(session, ctx):
                raise ToolError(board.NOT_A_LEAD)
            turn = self._candidates_of_turn(session, ctx.cid, ctx.run_id)
            apart = self._candidates_apart(session, ctx.cid, ctx.run_id, ctx.agent_id, turn)
            alone = self._a_candidate(session, ctx.cid, ctx.run_id, ctx.agent_id, turn)
        payload = self._write_note(
            ctx.run_id, ctx.cid, ctx.agent_id, note, team, everyone and team is not None
        )
        # (Not a candidate's: the job's notebook is read by every agent of the job.)
        kept = (
            self._into_notebook(ctx.run_id, ctx.name or ctx.role, note)
            if (team is None or everyone) and not alone
            else None
        )
        also = f" {kept[0].upper()}{kept[1:]}." if kept else ""
        with self._factory() as session:
            post = session.get_one(BoardPost, payload["id"])
            # (Those that read it: not another team's, nor a candidate beside it.)
            at_work = sum(
                1
                for agent_id, known in self._who(ctx.run_id).items()
                if agent_id != ctx.agent_id
                and agent_id not in apart
                and known[2] in ("running", "queued", "waiting", "blocked")
                and (
                    agent_id not in self._ctxs
                    or self._reader(session, self._ctxs[agent_id], turn)(post)
                )
            )
        # No promise that it is read: an agent that takes no further step, or a CLI at
        # work with its own tools that asks KOLONİ for nothing, is never handed it.
        if not at_work:
            return (
                candidates_apart.NOTED_NONE_APART
                if alone
                else "noted: nobody else is at work right now; an agent that starts or goes on "
                "later in this turn sees it if it takes a step."
            ) + also
        who = (
            "1 other agent at work sees this at its next step, if it takes one"
            if at_work == 1
            else f"{at_work} other agents at work see this at their next step, if they take one"
        )
        but = f" {candidates_apart.NOTED_APART}" if alone else ""
        return f"noted: {who}.{but} Nobody replies to a note; go on with your own work.{also}"

    async def _record_made(
        self: "AgentRunner", ctx: Ctx, root: Path, paths: Collection[str], copy: copies.Copy | None
    ) -> None:
        """Put beside the chat, as this agent's outputs, the files one of its commands made that no
        change record holds (a docx, a pdf, a picture: written only by a command), as if it had
        shown them (`_show`): only of a made kind (`views.made_here`), and only what `show`
        would put there. In a working copy, only what the copy itself changed: what it was made
        with, or another agent's work brought into it (`Copy.refresh`), is not this command's.
        shortcut: at most `views.MOST_MADE` an agent, the rest left out (a report a command
        writes again and again); and each path once a conversation - the agent that made it
        first keeps it (not another whose look finds it taken in, or put back), made again it
        keeps its first place in the list. Not from `_look_at_project` (a CLI in a copy
        writing the project by its path): look there too if such outputs are missed."""
        if _changes_nothing(ctx):  # (what changed beside it, at work at once: not its)
            return
        owner = (
            None
            if copy is None
            else next((one for one, held in self._copies.items() if held is copy), None)
        )
        ws = copy.workspace() if copy is not None else Workspace(str(root))
        with self._factory() as session:
            had = set(
                session.scalars(select(ShownFile.path).where(ShownFile.conversation_id == ctx.cid))
            )
            left = views.MOST_MADE - session.scalar(
                select(func.count()).where(
                    ShownFile.conversation_id == ctx.cid, ShownFile.agent_id == ctx.agent_id
                )
            )
        wanted = sorted(rel for rel in paths if rel not in had and views.made_here(rel))
        if left <= 0 or not wanted:
            return

        def vetted() -> list[str]:  # (each reads the disk: off the loop)
            out: list[str] = []
            for rel in wanted:
                if copy is not None and copy.state(rel) is None:
                    continue
                try:
                    rel = views.check_shown(ws, rel)
                except WorkspaceError:
                    continue  # (gone, a hard link, a secret, by a link out of it)
                if rel not in had and rel not in out:
                    out.append(rel)
                    if len(out) >= left:
                        break
            return out

        found = await asyncio.to_thread(vetted)
        with self._factory() as session:
            rows = [
                ShownFile(
                    conversation_id=ctx.cid, agent_id=ctx.agent_id, path=rel, copy_owner=owner
                )
                for rel in found
            ]
            session.add_all(rows)
            session.commit()
            payloads = [
                {"id": row.id, "path": row.path, "agent_id": ctx.agent_id, "note": None}
                for row in rows
            ]
        for payload in payloads:
            self.bus.emit(ctx.cid, ctx.run_id, "view.shown", payload)

    def _show(self: "AgentRunner", ctx: Ctx, ws: Workspace, args: dict) -> str:
        """Put a file of the project - or of the agent's working copy - before the user, in
        the view beside the chat (`app.workspace.views`). It only reads: nobody is asked."""
        path, note = args.get("path"), args.get("note")
        if not isinstance(path, str):
            raise ToolError("missing required argument: path")
        if note is not None and not isinstance(note, str):
            raise ToolError("argument note must be a string")
        try:
            rel = views.check_shown(ws, path)
        except WorkspaceError as exc:
            raise ToolError(str(exc)) from None
        note = " ".join((note or "").split())[: views.MAX_NOTE_CHARS] or None
        # Shown from a working copy: served from there while it is (`copy_workspace`).
        owner = self._copy_owner(ctx) if self._copy_of(ctx) is not None else None
        with self._factory() as session:
            row = ShownFile(
                conversation_id=ctx.cid,
                agent_id=ctx.agent_id,
                path=rel,
                note=note,
                copy_owner=owner,
            )
            session.add(row)
            session.commit()
            payload = {"id": row.id, "path": rel, "agent_id": ctx.agent_id, "note": note}
        self.bus.emit(ctx.cid, ctx.run_id, "view.shown", payload)
        return f"shown: {rel} is in the view beside the chat"
