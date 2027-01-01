"""How agents talk to each other: message_agent and its delivery, into a CLI's turn too.
`TalkMixin` also holds which agents an agent can reach, the tools an
agent is offered at each step, the notes and files handed on with a message, report_git,
command_output and stop_command, and the turn's shared notebook (post_note; read_notes is
`AttachmentsMixin`'s).
"""

import asyncio
import contextlib
import os
import re
from collections.abc import Collection, Sequence
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import func, literal_column, or_, select, update

from app import git
from app.agent import asks_open, best_way_plans, lead_questions, message_modes
from app.agent.cards import _cannot_write
from app.agent.ctx import Ctx, announce
from app.agent.summary import _ById, _lines_written_out
from app.agent.take_in_mixin import HANDLE, _is
from app.agent.words import (
    AGENT_TERMINAL,
    ANSWER_TOOLS,
    CANT_UNDO,
    FROM,
    NOT_HEARD,
    NOTES_STEERED,
    OF_THE_USER,
    OWN_STEERED,
    MarkedNote,
)
from app.db.models import (
    Agent,
    BoardPost,
    FileChange,
    Merge,
    Message,
    Run,
    ShownFile,
    now,
)
from app.extensions import mcp_client
from app.judge import injection
from app.llm import models_dev
from app.llm.delivery import NOT_SENT, TAKEN, UNKNOWN, Delivery
from app.llm.providers import list_providers
from app.shapes.serialize import board_post_out, file_change_out, message_out
from app.shell import command_wait
from app.shell.command_runner import longest_seconds
from app.shell.command_wait import COMMAND_OUTPUT_SCHEMA
from app.teams import board
from app.teams.discussion import MEMORY_HEAD
from app.teams.roles import (
    closed,
    find_role,
    list_roles,
    off_told,
    on_record_as,
    title_of,
    tools_off,
)
from app.teams.team import guide, quoted
from app.todo import backlog, topics
from app.toolbox.arguments import arguments_of
from app.toolbox.attached import (
    ATTACHMENTS_PROPERTY,
    ATTACHMENTS_UNREAD,
    READ_ATTACHMENT_SCHEMA,
    SAVE_ATTACHMENT_SCHEMA,
)
from app.toolbox.tools import (
    CAN,
    FOLDER_PROPERTY,
    MAX_MESSAGE_CHARS,
    ON_BRANCH_PROPERTY,
    RECALL_OUTPUT_SCHEMA,
    REPORT_GIT_SCHEMA,
    STOP_COMMAND_SCHEMA,
    ToolError,
    capped,
    discuss_schema,
    earlier_line,
    tool_schemas_for,
    who_line,
)
from app.toolbox.tools_at_work import returns_at_once
from app.workspace import Workspace, WorkspaceError, copies, project_map, views
from app.workspace.changes import DELETED_SHA

if TYPE_CHECKING:
    from app.agent import AgentRunner
    from app.agent.context_mixin import _Said

# Under read_backlog's answer, for an agent that has change_task: a native Claude Code finds that
# tool only by a search, and did a whole list without ticking a task (live, 27 Dec 2026: 3 of 3).
TICK = (
    "\n\nIf you work on these: with change_task, mark a task doing as you begin it and done, with "
    "its evidence, as you finish it, before you go on to the next."
)
# ...and while it plans: the work reads the plan, not this list, and a native haiku ticked nothing.
TICK_LATER = (
    "\n\nIf your plan is for these, write among its details, with each task's id: with "
    "change_task, mark a task doing as it is begun and done, with its evidence, as it is finished."
)
# add_task's, change_task's and assess_task's words scanned for orders (`injection.scan`): the task
# is added or changed all the same, marked (`backlog`), and the warning says where they were.
PROPOSAL_WORDS = ("title", "detail", "criteria", "story", "evidence")
WHERE = {
    "add_task": "a task added to the To-do list",
    "change_task": "a change to a task of the To-do list",
    "assess_task": "an assessment of a task of the To-do list",
}


# A message of the agent it works for, into a CLI's turn (a user line): not the user's.
AGENT_STEERED = "{message}\n\n(An agent's words, passed on by KOLONİ - not the user's.)"
NO_REPLY = (
    "It does not reply unless it messages you; go on with your own work. Its report comes to you "
    "by itself when it is done: asking it how far it is stops it and leaves its work half done."
)
SENT_WHILE_IT_WORKS = (
    "sent while it works: written to {name} as it works - not yet known that it took it; "
    "you are told once it is. " + NO_REPLY
)
# What came of a message written into a CLI's turn, once its CLI shows it: its tool's result
# where it is known by then (`_steer_message`), else KOLONİ's note to its sender (`_message_went`).
# KOLONİ never sends one again.
MESSAGE_WENT = {
    TAKEN: "{name} took your message ({words}): it reads it as it works",
    NOT_SENT: (
        "your message ({words}) did not reach {name} while it worked: it is handed to {name} at "
        "its next step, if it takes one"
    ),
    UNKNOWN: (
        "{name} finished before it showed it took your message ({words}): it may not have "
        "read it; it is not sent again"
    ),
}

# ...and as the chat says it where the answer that sent it is over by then.
MESSAGE_LATE = {
    NOT_SENT: (
        "The Orchestrator's message ({words}) did not reach {name} while it worked: it is handed "
        "to {name} at its next step, if it takes one."
    ),
    UNKNOWN: (
        "{name} finished before it showed it took the Orchestrator's message ({words}): it may "
        "not have read it. It is not sent again."
    ),
}

# A Claude Code's or Codex's door that did not take it: its turn is over, or about to be.
TURN_ENDING = "{name} is finishing; try again once it has finished"

# A line that may move files, or by which git (gh) takes out of the folder what it still holds: none
# of them is deleted.
# shortcut: not seen - a script or program that renames (`os.rename`); its file counts as deleted.
MOVES = re.compile(
    r"\b(git|gh)\b[^\r\n;|&]{0,200}\b(checkout|switch|stash|reset|rebase|merge|pull|bisect)\b"
    r"|(?<![\w.-])(mv|move|ren|rename|move-item|rename-item)(?![\w.-])",
    re.I,
)


def _named(name: str) -> str:
    """A sub-agent's name as To-do keeps it beside what it did: KOLONİ's name of it - its role's,
    which a model may have chosen (up to 0.2.3) -, on one line and cut; "a sub-agent" where it
    reads like orders."""
    name = " ".join(name.split())[:80]
    return "a sub-agent" if injection.scan(name) else name


def _bears(one: Ctx, to: str) -> bool:
    return one.name.casefold() == to.casefold()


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
        them, not with KOLONİ's. Not by the Tools page as it is now: what runs already can still
        be read and stopped once Run commands is switched off."""
        if "run_command" not in ctx.tools:
            its = self._not_its_role(ctx, {"run_command"})
            return f"without run_command: {its}" if its else f"to the {title_of(ctx.role)} role"
        if ctx.answering:
            return "while answering a message"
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
            raise ToolError(f"{name} is not available {why}")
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
        whose = ctx.agent_id if ctx.depth else None
        command = self.commands.server(ctx.cid, command_id.strip(), whose)
        if name == "stop_command":
            return await self.commands.stop_own(command, ctx.agent_id, ctx.depth == 0)
        # Read again only where recall_output would give its command's output again: not one
        # read for that once (a line that names a secret file), nor another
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
        serving = self._serving_offered(ctx, tools)
        with self._factory() as session:
            # What the user switched off on the Tools page, read at every step.
            off = tools_off(session)
            if "run_command" not in ctx.tools:
                off |= {"computer_open"}  # (it is a command: `ComputerMixin._program_opened`)
            tools = [tool for tool in tools if tool not in off]
            # (and what is offered by its tools: its skills' scripts, the Orchestrator's own)
            ctx = replace(ctx, tools=tuple(tool for tool in ctx.tools if tool not in off))
            roles = []
            if "spawn_agent" in tools:
                # Only those it may open now: on, or named.
                named = self._named(session, ctx.run_id)
                roles = [role for role in list_roles(session) if not closed(role, named)]
            # Read at every step, like the roles: what the user unticks is gone at once.
            team = (
                guide(list_providers(session), models_dev.load(self.settings.runtime_root))
                if "spawn_agent" in tools
                else []
            )
            files = self._files_of(session, ctx)
            # (what run_command's schema says is its most - the app's longest command)
            cap = longest_seconds(session)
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
        schemas = tool_schemas_for(
            tools,
            roles,
            reachable,
            # (an Orchestrator that opens nobody has only those there are now)
            always and (ctx.depth > 0 or "spawn_agent" in tools),
            team,
            others,
            earlier,
            show and "show" not in off,
            self._caps(ctx),
        )
        schemas = [capped(s, cap) if s["function"]["name"] == "run_command" else s for s in schemas]
        schemas = lead_questions.offered(ctx, schemas)  # (a sub-agent's ask_user)
        if "spawn_agent" in off:  # (it invites those there are)
            schemas = [
                discuss_schema(others, opens=False) if s["function"]["name"] == "discuss" else s
                for s in schemas
            ]
        # (with the To-do list's tools: the jobs go onto it)
        at = next(
            (i + 1 for i, s in enumerate(schemas) if s["function"]["name"] == "assess_task"),
            len(schemas),
        )
        # (and read_status)
        schemas[at:at] = self._status_schemas(ctx)
        if self._reports_git(ctx):
            schemas = [*schemas, REPORT_GIT_SCHEMA]
        if files:
            schemas = self._offered_files(ctx, schemas, off)
        if ctx.part or ctx.depth == 0 and project_map.parts_told(self._map_told(ctx)):
            # spawn_agent's folder: only with parts to name (the Orchestrator's brief lists
            # them); a project of one part is offered spawn_agent without it.
            for spawn in (s["function"] for s in schemas if s["function"]["name"] == "spawn_agent"):
                spawn["parameters"]["properties"]["folder"] = FOLDER_PROPERTY
        if self._no_branch_here(ctx) is None:
            # spawn_agent's on_branch: only where it can be had - not offered elsewhere.
            for spawn in (s["function"] for s in schemas if s["function"]["name"] == "spawn_agent"):
                spawn["parameters"]["properties"]["on_branch"] = ON_BRANCH_PROPERTY
        returns_at_once(ctx.model, schemas, message_modes.on_a_cli(ctx))
        self._offer_bring(ctx, schemas)
        self._at_work_offered(ctx, schemas)  # (background, stop_agent)
        if (
            getattr(ctx.model, "collaborates", True)
            and not ctx.answering
            and ("recall_output" not in off)
        ):
            # At its own work, as show is; always, not only once something was cut: the tools
            # are the cache's first part.
            schemas = [*schemas, RECALL_OUTPUT_SCHEMA]
        schemas += serving
        # (A turn of plans' agents: its allow-list alone - `best_way_plans.allowed`.)
        offered = best_way_plans.offered(
            self,
            ctx,
            schemas
            + [mcp_client.schema(server.name, tool) for server, tool in self._mcp(ctx).values()]
            + self._skills_offered(ctx),
        )
        ctx.arguments.update(arguments_of(offered))
        return offered

    def _offered_files(
        self: "AgentRunner", ctx: Ctx, schemas: list[dict], off: frozenset[str]
    ) -> list[dict]:
        """The schemas where the user attached files: spawn_agent and message_agent take
        `attachments` (its unread form where read_attachment is switched off), and
        read_attachment is added unless it is switched off, save_attachment to an agent that may
        write files (`_may_save`)."""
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
        if self._may_save(ctx, off):
            schemas = [*schemas, SAVE_ATTACHMENT_SCHEMA]
        return schemas

    def _off_told(self: "AgentRunner", session, ctx: Ctx, run: Run | None, off) -> str:
        """`roles.off_told` of the tools in `off` this agent would have now: a plain chat, a plan
        answer and a reply have fewer than the role's tiles."""
        from app.agent import PLAN_TOOLS  # (it imports this module)

        may = {*self._caps(ctx, frozenset())}
        if run is not None and run.plan_turn and not ctx.depth:
            may &= {*PLAN_TOOLS}
        if ctx.answering or ctx.discussion:
            may &= ANSWER_TOOLS
        return off_told(session, ctx.role, off & may)

    def _earlier(self: "AgentRunner", ctx: Ctx, one: str | None = None) -> list[topics.Earlier]:
        """The agents of earlier turns of the topic that this agent can go on with, read off the
        record each time: for the Orchestrator at its own work, the ones `topics.continuable`
        finds; [] for anyone else. Going on with an agent is opening one: an Orchestrator whose
        role may not open agents (no spawn_agent) is offered none and reaches none."""
        if ctx.depth != 0 or ctx.answering or "spawn_agent" not in self._now(ctx):
            return []
        with self._factory() as session:
            return topics.continuable(session, ctx.run_id, one)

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
        quote: bool = False,
        koloni: bool = False,
    ) -> str:
        """A message from another agent as its receiver reads it. A note - nobody waits
        for an answer to it - also says how to answer, when its sender can be reached. `quote`:
        its words `quoted()`, for a line that would else carry the user's authority (`steer`).
        `koloni`: KOLONİ wrote it, though in the sender's name (`Message.by_koloni`)."""
        how = ""
        if (
            message_id in self._notes
            and "message_agent" in self._now(ctx)
            and any(other.agent_id == sender for other, _kind in self._reachable(ctx))
        ):
            how = f'; reply with message_agent(to="{name}")'
        # (What comes from elsewhere is KOLONİ's own words, and what the agent it works for
        # says is its word: neither is looked at.)
        # Nor what KOLONİ gives a member to keep of a discussion: it holds the user's words too.
        said = quoted(content) if quote else content
        if (
            sender
            and relation not in ("elsewhere", "above")
            and not self._is_above(sender, ctx)
            and not (koloni and content.startswith(MEMORY_HEAD))
            and injection.scan(content, "agent")
        ):
            said = f"{injection.NOTE}\n{said}"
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

    def _works_for(self: "AgentRunner", agent_id: str, ctx: Ctx) -> bool:
        """Whether a message of `ctx` to the agent is one of the agent it works for: `ctx` opened it
        or is above it, or is an Orchestrator of its chat, whichever answer's, and it is one of
        those that outlive their own (`_living_in`)."""
        if (other := self._ctxs.get(agent_id)) is None:
            return False
        later = not ctx.depth and agent_id in self._living_in(ctx.cid)
        return later or self._is_above(ctx.agent_id, other)

    @staticmethod
    def _leads(session, ctx: Ctx) -> set[str]:
        """The Orchestrators of this sub-agent's chat, its own answer's and the others': what they
        send it is an instruction, never read as a report - but of an answer the user stopped."""
        rows = select(Agent.id).join(Run, Run.id == Agent.run_id)
        led = (Run.conversation_id == ctx.cid, Agent.depth == 0, Run.status != "cancelled")
        return set(session.scalars(rows.where(*led))) if ctx.depth else set()

    def _reachable(self: "AgentRunner", ctx: Ctx) -> list[tuple[Ctx, str]]:
        """The agents this one can message now, each with how the message reaches it:
        "continue" (a finished agent below it works on, where it may open agents), "answer" (a
        finished one replies once, changing nothing), "note" (one at work - waiting for its
        sub-agents too - is handed it at its next step) or "steer" (written into the turn of a CLI
        that works for it and has a door). [] while this agent answers a message."""
        if ctx.answering:
            return []
        # (the Orchestrator reaches its chat's agents at work past their answer too, as
        # agents_at_work lists them: a note at their next step)
        living = [] if ctx.depth else self._living_in(ctx.cid)
        with self._factory() as session:
            rows = session.execute(
                select(Agent.id, Agent.status)
                .where(or_(Agent.run_id == ctx.run_id, Agent.id.in_(living)))
                # (its own answer's first)
                .order_by(
                    Agent.run_id != ctx.run_id, Agent.created_at, literal_column("agents.rowid")
                )
            ).all()
        found: list[tuple[Ctx, str]] = []
        for agent_id, status in rows:
            other = self._ctxs.get(agent_id)
            if other is None or agent_id == ctx.agent_id:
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
                if kind == "continue" and "spawn_agent" not in self._now(ctx):
                    continue  # (sent on, it works again: as opening it, `_earlier`)
            elif status == "waiting" and getattr(other.model, "native", False):
                continue  # (a CLI with tools of its own waits on a call: no door measured then)
            elif status in ("running", "queued", "blocked", "waiting"):
                # One that waits - for its sub-agents, a reply, its turn in a discussion - is at
                # work too: the message is handed to it at its next step, in its work, with all its
                # tools (the owner, 15 Dec 2026; F640: a read-only side answer of a lead's was
                # taken for the lead's own state). Never a second turn of it beside its work.
                if agent_id in self._halted:  # (it was stopped - no next step)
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
                    kind == "note" and agent_id in self._doors and self._works_for(agent_id, ctx)
                ):
                    continue
                kind = "steer"
            found.append((other, kind))
        return found

    def _addressed(self: "AgentRunner", ctx: Ctx, to: str) -> str | None:
        match = HANDLE.match(to)
        if not match:
            return None
        name, prefix = match.groups()
        with self._factory() as session:
            agents = session.scalars(
                select(Agent)
                .join(Run, Run.id == Agent.run_id)
                .where(
                    Run.conversation_id == ctx.cid,
                    or_(
                        Agent.id.startswith(prefix),
                        Agent.id.in_(select(Merge.agent_id).where(Merge.id.startswith(prefix))),
                    ),
                )
            )
            ids = [agent.id for agent in agents if _is(agent, name.casefold())]
            return topics.newest(session, ids[0]) if len(ids) == 1 else None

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
            # (G81, live: a cheap model sent the name as `name`, four times - the error says where)
            named = " - the agent's name goes in to, not in name" if "name" in args else ""
            raise ToolError("missing required argument: to" + named)
        if not isinstance(body, str) or not body.strip():
            raise ToolError("missing required argument: message")
        to, body = " ".join(to.split()), _lines_written_out(body.strip())
        # An agent told of the Orchestrator may write to it by that title.
        to = on_record_as(to)
        if len(body) > MAX_MESSAGE_CHARS:
            raise ToolError(f"a message has at most {MAX_MESSAGE_CHARS} characters")
        if to.casefold() == ctx.name.casefold():
            raise ToolError("you cannot message yourself")
        body = self._plans_said(ctx, body)
        handed_files = self._named_files(ctx, args.get("attachments"))
        addressed = self._addressed(ctx, to)
        # (a name is one answer's: this one's own agent has it, out of reach now too, before one of
        # an earlier answer at work still - that one by its id)
        mine = any(c.run_id == ctx.run_id and _bears(c, to) for c in self._ctxs.values())
        given = lead_questions.answered(self, ctx, to, body, handed_files, addressed, mine)
        if given is not None:
            return "succeeded", given  # (its answer to a question it read, which waits for it)
        reachable = self._reachable(ctx)
        within = [*reachable, *message_modes.doorless(self, ctx)]
        named = [m for m in within if m[0].agent_id == addressed or _bears(m[0], to)]
        match = next((m for m in named if m[0].run_id == ctx.run_id or not mine), None)
        how, told = message_modes.how_of(self, ctx, args.get("how"))
        if (lead := self._lead_later(ctx, to, match)) is not None:  # (it outlives its answer)
            return "succeeded", told + self._to_lead_later(ctx, lead, body, handed_files)
        if match is None:
            status, result = await self._message_unknown(
                ctx, call_id, to, body, reachable, args, addressed
            )
            earlier = message_modes.EARLIER.format(how=how) if how != "reply" else ""
            return status, told + earlier + result
        target, kind = match
        target = replace(target, bring_up=args.get("bring_up") is True)
        # (one at work past its earlier answer: the plan turn's allow-list does not hold it)
        if target.run_id != ctx.run_id and best_way_plans.of(self, ctx.run_id):
            raise ToolError(best_way_plans.EARLIER_AGENT.format(name=target.name))
        self._on_step(ctx, target, args)
        how = message_modes.sent_as(self, ctx, target, kind, how)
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
        """Deliver a message sent with `how` "reply", once its caller checked its reach:
        steered into a CLI's turn or left as a note for one at work (no reply is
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
                f"noted: {title_of(target.name)} is at work and is handed this at its next step, "
                "if it takes one. It does not reply unless it messages you; go on with your "
                "own work."
            )
        return await self._message_turn(ctx, call_id, target, body)

    async def _message_unknown(
        self: "AgentRunner",
        ctx: Ctx,
        call_id: str,
        to: str,
        body: str,
        reachable,
        args: dict,
        addressed: str | None = None,
    ) -> tuple[str, str]:
        """A message to a name the sender cannot reach now. An agent of an earlier turn of the
        topic goes on with it, and its reply is returned; otherwise a ToolError says why not
        and, but for a lead not at work yet, who can be reached."""
        here = [c for c in self._ctxs.values() if c.run_id == ctx.run_id]
        # (and, for the Orchestrator, its chat's agents at work past their answer: `_reachable`)
        here += [] if ctx.depth else [self._ctxs[one] for one in self._living_in(ctx.cid)]
        known = next((c for c in here if c.agent_id == addressed or _bears(c, to)), None)
        # Found by its name, among the agents `_earlier` finds and nowhere else:
        # nothing an agent writes here names an agent of another topic.
        before = [] if known is not None else self._earlier(ctx)
        earlier = next(
            (e for e in before if e.agent_id == addressed or e.name.casefold() == to.casefold()),
            None,
        )
        if earlier is None and known is None and addressed:  # (one of its name since hides it)
            earlier = next(iter(self._earlier(ctx, addressed)), None)
        if earlier is not None and best_way_plans.of(self, ctx.run_id):  # (it opens one again)
            raise ToolError(best_way_plans.EARLIER_AGENT.format(name=earlier.name))
        if earlier is not None:  # (one gone on with is below it: its reply is looked at)
            went = await self._go_on(ctx, call_id, earlier, body, args)
            status, result = self._reply_read(ctx, call_id, *went)
            return status, ("" if addressed else topics.namesake_told(earlier)) + result
        names = [title_of(other.name) for other, _kind in reachable]
        listed = ", ".join([*names, *(e.name for e in before)])
        can = f"You can reach: {listed}." if listed else "Right now nobody can be reached."
        if known is None:
            raise ToolError(f"there is no agent named {title_of(to)} you can message. {can}")
        why = self._message_why_not(ctx, known)
        raise ToolError(f"{title_of(known.name)} cannot be messaged by you now: {why}. {can}")

    def _message_why_not(self: "AgentRunner", ctx: Ctx, known: Ctx) -> str:
        """Why an agent of this turn, or one at work past its answer, cannot be messaged now, as its
        sender is told."""
        with self._factory() as session:
            status = session.get_one(Agent, known.agent_id).status
        over = status in ("completed", "failed")
        native = getattr(known.model, "native", False)
        if known.agent_id in self._halted:
            why = "it was stopped, and it takes no next step"
        elif over and self._is_above(ctx.agent_id, known) and "spawn_agent" not in self._now(ctx):
            its = self._not_its_role(ctx, {"spawn_agent"}) or "your role does not have it"
            why = f"it has finished, and is not sent back to work without spawn_agent: {its}"
        elif over and known.run_id != ctx.run_id:  # (left for it at work past its answer)
            why = "it has finished"
        elif not getattr(known.model, "collaborates", True):
            # A CLI with none of KOLONİ's tools: nothing reaches it while it works.
            why = (
                "it works on its own and cannot be handed a note, so only the agent it "
                "works for can carry on with it, once it has finished"
            )
        elif native and status not in AGENT_TERMINAL and self._works_for(known.agent_id, ctx):
            why = (
                "it is at work with tools of its own, and its CLI takes no message now: it may not "
                "be reached before it has finished"
            )
        elif native:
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
        is checked again after the wait: the receiver may now be at work (a
        note), reached through its CLI's door, or out of reach (ToolError)."""
        async with (
            self._kept_if_cut(ctx, target.agent_id) as came,
            self._handing_over(ctx),
            self._turn_of(target.agent_id),
        ):
            # Things may have moved while this waited its turn with the receiver.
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
                        f"noted: {title_of(target.name)} is at work again and is handed this at "
                        "its next step, if it takes one. It does not reply unless it messages you."
                    ),
                )
            elif now_kind is None:
                raise ToolError(f"{title_of(target.name)} can no longer be messaged by you")
            else:
                try:
                    status, result = await lead_questions.reply_turn(
                        self, ctx, call_id, target, now_kind, body
                    )
                except asyncio.CancelledError:
                    with contextlib.suppress(Exception):
                        await self._cut_with_call(ctx, target.agent_id)
                    raise
                if not self._is_above(target.agent_id, ctx):
                    status, result = self._reply_read(ctx, call_id, status, result)
                came.append(("succeeded", result))  # (its words say where it could not reply)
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
            message=self._from(target, "", ctx.agent_id, title_of(ctx.name), "above", quoted(body))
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
        sender = self._ctxs.get(sender_id)
        if sender is None or (not sender.depth and sender.run_id in self._door_shut):
            if outcome != TAKEN:
                self._late_word(sender_id, target, body, outcome)
            return
        went = (
            f"KOLONİ: {MESSAGE_WENT[outcome].format(name=target.name, words=quoted(body[:200]))}."
        )
        if outcome == TAKEN:
            self._nudge(sender, went)
        else:  # (a note, read as it comes: it may act on it)
            self._send(sender, sender, went, delivered=False, koloni=True)

    def _late_word(
        self: "AgentRunner", sender_id: str, target: Ctx, body: str, outcome: str
    ) -> None:
        """`_message_went` where the answer of the Orchestrator that sent it is over: the chat says
        it - not where that answer was stopped, nor of a sub-agent's message."""
        with self._factory() as session:
            sender = session.get(Agent, sender_id)
            run = session.get(Run, sender.run_id) if sender else None
            if sender is None or run is None or sender.depth or run.status == "cancelled":
                return
        said = MESSAGE_LATE[outcome].format(name=target.name, words=quoted(body[:200]))
        self._koloni_line(target.cid, run.id, said)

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

    def _send(
        self: "AgentRunner",
        ctx: Ctx,
        target: Ctx,
        body: str,
        delivered: bool,
        koloni: bool = False,
        record: str | None = None,
        by_koloni: bool = False,
        blocks: dict | None = None,
    ) -> str:
        """Put a message from one agent into another's conversation and return its id. It goes
        into the receiver's turn: the two are of one turn, except where KOLONİ tells of a file
        held by an agent of another conversation. With `koloni` it is KOLONİ's own word (from
        nobody), read as it is. `record`: `ledger.did`'s line where KOLONİ appended it to `body`
        (`Message.record`), never an agent's. `by_koloni`: KOLONİ wrote `body` itself, sent in
        `ctx`'s name (`Message.by_koloni`) - never where the body is an agent's own.
        `blocks`: what the page alone reads of it (`Message.question`)."""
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
                blocks=blocks,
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

    def _history_note(self: "AgentRunner", h: "_Said", row: Message) -> None:
        """`_history_agent_row`, its message known by its row's id: what a CLI took into its turn is
        not sent to its session again (`_session_marks`)."""
        before = len(h.messages)
        self._history_agent_row(h, row)
        if len(h.messages) > before:
            h.messages[-1] = note = _ById(h.messages[-1])
            note.message_id = row.id

    def _senders(
        self: "AgentRunner", session, ctx: Ctx, notes: Sequence[Message]
    ) -> tuple[dict[str, str], set[str], dict[str, str | None], set[str]]:
        """Whom `notes` for this agent are from: the names of its chat's agents, those of them that
        are of another answer, the names of those of another conversation, and those whose word is
        an instruction to it: its `_leads` and the sub-agents above it."""
        # (its chat's: a report adopted from an earlier answer is not far)
        rows = session.execute(
            select(Agent.id, Agent.name, Agent.run_id, Agent.depth)
            .join(Run, Run.id == Agent.run_id)
            .where(Run.conversation_id == ctx.cid)
        ).all()
        names = {one: title_of(name) for one, name, _run, _depth in rows}
        # (an earlier answer's agent's report: handed as data, framed - `_adopt_notes`)
        earlier = {one for one, _name, run_id, _depth in rows if run_id != ctx.run_id}
        # (a sub-agent that opened this one is above it too, as `_history` reads its note)
        above = {one for one, _name, _run, depth in rows if depth and self._is_above(one, ctx)}
        # One from an agent that is not of this turn: of another conversation.
        far: dict[str, str | None] = {
            m.from_agent_id: title_of(
                session.scalar(select(Agent.name).where(Agent.id == m.from_agent_id)) or ""
            )
            for m in notes
            if m.from_agent_id and m.from_agent_id not in names
        }
        return names, earlier, far, self._leads(session, ctx) | above

    def _note_read(
        self: "AgentRunner",
        ctx: Ctx,
        note: tuple[str, str | None, str, str],
        earlier: set[str],
        far: dict[str, str | None],
        leads: set[str],
        quote: bool = False,
    ) -> str:
        """A note (its id, sender, the sender's name, its words) as this agent reads it."""
        message_id, sender, name, content = note
        if sender is None:  # (from nobody: KOLONİ's own word, `_send(koloni=True)`, as it is)
            return content
        # As its conversation says it later (`_history`): one of its sub-agents is "below".
        below = self._ctxs.get(sender)
        relation = (
            "elsewhere"
            if sender in far
            else "below"
            if below is not None and self._is_above(ctx.agent_id, below)
            else "above"
            if sender in leads
            else "other"
        )
        if sender in earlier and relation != "above":
            content = self._framed(content, sender, name)
        return self._from(
            ctx, message_id, sender, far.get(sender) or name, relation, content, quote
        )

    def _unread_notes(self: "AgentRunner", session, ctx: Ctx) -> list[Message]:
        """The notes left for this agent in its turn that it has not read, oldest first."""
        waiting = session.scalars(
            select(Message)
            .where(Message.agent_id == ctx.agent_id, Message.role == "agent")
            .where(Message.delivered_at.is_(None), Message.run_id == ctx.run_id)
            .order_by(Message.created_at, literal_column("messages.rowid"))
        )
        # (a message left is its own work's to read)
        aside = self._left.get(ctx.run_id, ()) if ctx.answering or ctx.discussion else ()
        return [one for one in waiting if one.id not in aside]

    def _notes_now(self: "AgentRunner", ctx: Ctx) -> None:
        """A note was left for an agent at work: into its CLI's turn at once, where that has a door
        (a CLI with tools of its own: its whole answer is one step of KOLONİ's, and it may call no
        KOLONİ tool to be handed the note with). Any other reads it as before (`_deliver`) - so does
        a Claude Code that shows nothing of what it takes (`echoes`): it would read it twice."""
        if ctx.agent_id in self._doors and getattr(ctx.model, "echoes", True):
            self._telling.add(task := asyncio.ensure_future(self._steer_notes(ctx)))
            task.add_done_callback(self._telling.discard)

    async def _steer_notes(self: "AgentRunner", ctx: Ctx) -> None:
        """The unread notes of an agent at work in its CLI's turn, written into that turn
        (`_steer_sent`): agents' as data, KOLONİ's own apart from them, as KOLONİ's. On their way
        (`_on_way`) no KOLONİ result hands them too; read, on record so, once its CLI shows it took
        them (`_deliver`) - also only after its result, in the turn more it then takes. Not taken:
        unread still, read as any note, or waking an answer."""
        while ctx.agent_id in self._changing:  # (one at a time: the user's Send now, say)
            await asyncio.sleep(0.05)
        if ctx.agent_id not in self._doors:
            return
        on_way = self._on_way.setdefault(ctx.agent_id, set())
        with self._factory() as session:
            waiting = [*self._adoptable(session, ctx), *self._unread_notes(session, ctx)]
            notes = [
                one for one in waiting if one.id not in on_way and not asks_open.an_answer(one)
            ]
            if not notes:
                return
            ids = {one.id for one in notes}
            names, earlier, far, leads = self._senders(session, ctx, notes)
            own: list[str] = []
            theirs: list[str] = []
            for one in notes:
                name = names.get(one.from_agent_id or "", "another agent")
                note = (one.id, one.from_agent_id, name, one.content)
                said = self._note_read(ctx, note, earlier, far, leads, quote=True)
                (theirs if one.from_agent_id else own).append(said)
            parts = [OWN_STEERED, *own] if own else []
            parts += [NOTES_STEERED, *theirs] if theirs else []
        on_way |= ids

        def went(outcome: str) -> None:
            if outcome == TAKEN:
                self._steered_ids.setdefault(ctx.cid, set()).update(ids)  # (its session has them)
                self._deliver(ctx, ids)
            if outcome != UNKNOWN:  # (that: till the run ends)
                on_way.difference_update(ids)

        sent = await self._steer_sent(ctx, "\n\n".join(parts), kept=True)
        if isinstance(sent, Delivery):
            sent.then(went)
        else:
            went(NOT_SENT)

    def _deliver(
        self: "AgentRunner", ctx: Ctx, taken: set[str] | None = None, marks: bool = False
    ) -> list[str]:
        """Hand an agent the notes left for it and what is new to it on the turn's notebook;
        returns them as it will read them. `taken`: only these notes, which its CLI took into its
        turn already (`_steer_notes`); else none on its way there. `marks`: for a CLI told of
        a mark (`_session_loop`), those that go under it as a `MarkedNote`.
        shortcut: an answer turn of the Orchestrator's (to an agent's message) is handed its notes
        too - a word of the user's about an agent (`to_lead`) is then read there, and no step of
        its own answers the user; keep that note for its own step if that is seen.
        The API Orchestrator of a chat's answer takes the notes earlier answers left unread - their
        agents' reports (`_adopt_notes`)."""
        self._adopt_notes(ctx, taken)
        on_way = self._on_way.get(ctx.agent_id, ())
        with self._factory() as session:
            # Not in a turn taken to answer or to speak: the notebook waits for its own work.
            handed = [] if ctx.answering or taken else self._hand_notes(session, ctx)
            waiting = [
                one
                for one in self._unread_notes(session, ctx)
                if (one.id in taken if taken else one.id not in on_way)
            ]
            if not waiting and not handed:
                return []
            names, earlier, far, leads = self._senders(session, ctx, waiting)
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
            users = {
                m.id for m in waiting if not m.from_agent_id and (m.blocks or {}).get(OF_THE_USER)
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
                    names.get(m.from_agent_id, "another agent") if m.from_agent_id else None,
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
                if sender
                and sender not in far
                and not self._is_above(sender, ctx)
                and sender not in leads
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
        read: list[str] = []
        for one in notes:
            lead = marks and one[1] in leads
            said = self._note_read(ctx, one, earlier, far, leads, quote=lead)
            said = AGENT_STEERED.format(message=said) if lead else said
            read.append(MarkedNote(said) if lead or (marks and one[0] in users) else said)
        return read + from_notebook

    @staticmethod
    def _note_from(ctx: Ctx, writer: str | None, post: BoardPost) -> str:
        """Who a note on the notebook is from, to the agent handed it. The agent that
        opened it is the one it works for - and its note is still no task."""
        return (
            board.FROM_ABOVE.format(whom="every agent of this turn")
            if (writer and writer == ctx.parent_id)
            else FROM["other"]
        )

    def _hand_notes(self: "AgentRunner", session, ctx: Ctx) -> list[Message]:
        """Write the notebook's notes this agent has not seen into its conversation, and
        move its mark past them - in the caller's transaction, which commits both. Its
        own notes are passed over (its mark moves past them too), and KOLONİ's of the turn's end
        (`board.of_its_end`). The mark only moves from where it was read: were two deliveries to
        the same agent ever under way, the second hands over nothing."""
        seen = session.scalar(select(Agent.board_seen).where(Agent.id == ctx.agent_id)) or 0
        found = session.scalars(
            select(BoardPost)
            .where(BoardPost.run_id == ctx.run_id, BoardPost.seq > seen)
            .order_by(BoardPost.seq)
        )
        posts = [post for post in found if not board.of_its_end(post)]
        if not posts:
            return []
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
            if post.agent_id != ctx.agent_id
        ]
        session.add_all(rows)
        return rows

    # --- the shared notebook ---------------------------------------------------

    def _write_note(
        self: "AgentRunner",
        run_id: str,
        cid: str,
        agent_id: str | None,
        content: str,
        koloni: bool = False,
    ) -> dict:
        """Put a note on a turn's notebook (an agent's; KOLONİ's own with `koloni`);
        ToolError when the note does not fit the notebook's room (`board.room`: every agent is
        handed all of it). No count of notes: G51, live - one answer of two teams ran out of 40 (the
        message limit's family, gone too).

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
            if written + len(content) > board.room(self.settings.context_char_budget):
                raise ToolError(board.no_room())
            post = BoardPost(
                run_id=run_id,
                conversation_id=cid,
                agent_id=agent_id,
                content=content,
                seq=last + 1,
                koloni=koloni,
            )
            session.add(post)
            session.commit()
            payload = board_post_out(post)
        self.bus.emit(cid, run_id, "board.posted", payload)
        return payload

    def _backlog(self: "AgentRunner", ctx: Ctx, name: str, args: dict) -> str:
        """read_backlog, add_task, change_task or assess_task on the backlog of the
        conversation's project (`app.todo.backlog`, whose functions bear the tools' names)."""
        # Words that read like orders: the task is added or changed all the same, marked on it
        # (`orders`: the page and read_backlog show it) - and the user warned. (An assessment too:
        # later agents read it with the task.)
        words = ("text",) if name == "assess_task" else PROPOSAL_WORDS
        orders = (
            injection.scan("\n".join(str(args.get(key) or "") for key in words))
            if name != "read_backlog"
            else []
        )
        by = backlog.ORCHESTRATOR if not ctx.depth else _named(ctx.name or ctx.role)
        with self._factory() as session:
            try:
                project_id = backlog.project_of(session, ctx.cid)
                said = (
                    backlog.add_task(session, project_id, args, ctx.cid, orders, by)
                    if name == "add_task"
                    else backlog.change_task(session, project_id, args, by, ctx.cid, orders)
                    if name == "change_task"
                    else backlog.assess_task(session, project_id, args, orders)
                    if name == "assess_task"
                    else backlog.read_backlog(session, project_id, args)
                )
            except backlog.Refused as exc:
                raise ToolError(str(exc)) from None
            run, lead = session.get(Run, ctx.run_id), find_role(session, ctx.role)
            has = set(lead.tools if lead else ()) - tools_off(session)
            plans = bool(run and run.plan_turn and not ctx.depth and "change_task" in has)
            session.commit()
        if orders:
            injection.warn(
                self._factory,
                self.bus,
                ctx.cid,
                ctx.run_id,
                ctx.agent_id,
                orders,
                "agent",
                WHERE[name],
            )
        if name != "read_backlog":
            announce(self._factory, self.bus, project_id, "backlog.changed")
        elif "change_task" in self._now(ctx):
            said += TICK
        elif plans:
            said += TICK_LATER
        return said

    def _post_note(self: "AgentRunner", ctx: Ctx, args: dict) -> str:
        """An agent writes on the turn's notebook; nobody is waited for."""
        note = board.plan_note(args)
        self._write_note(ctx.run_id, ctx.cid, ctx.agent_id, note)
        at_work = sum(
            1
            for agent_id, known in self._who(ctx.run_id).items()
            if agent_id != ctx.agent_id and known[2] in ("running", "queued", "waiting", "blocked")
        )
        # No promise that it is read: an agent that takes no further step, or a CLI at
        # work with its own tools that asks KOLONİ for nothing, is never handed it.
        if not at_work:
            return (
                "noted: nobody else is at work right now; an agent that starts or goes on "
                "later in this turn sees it if it takes a step."
            )
        who = (
            "1 other agent at work sees this at its next step, if it takes one"
            if at_work == 1
            else f"{at_work} other agents at work see this at their next step, if they take one"
        )
        return f"noted: {who}. Nobody replies to a note; go on with your own work."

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
        if _cannot_write(ctx):  # (what changed beside it, at work at once: not its)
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
        # (nearest the project's top first, as `_record_found`: not a library's own templates)
        wanted = [rel for rel in paths if rel not in had and views.made_here(rel)]
        wanted.sort(key=lambda rel: (rel.count("/"), rel))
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

    async def _record_deleted(
        self: "AgentRunner", ctx: Ctx, root: Path, copy: copies.Copy | None, line: str
    ) -> None:
        """Put on record as deleted the files this agent made new in this answer that are gone after
        its command `line` (a trial page it tidied away), as a CLI's own deletion is: else they
        count as changed files, and as its outputs, for good. Under no call: the command's row stays
        a command's.
        shortcut: not after a line that may only move files (`MOVES`), nor an attached file's
        copy (its record holds no text to put back): those still count as changed."""
        if MOVES.search(line):
            return
        status = "in_copy" if copy is not None else "applied"
        with self._factory() as session:
            rows = session.execute(
                select(FileChange.id, FileChange.path, FileChange.kind, FileChange.after_from)
                .where(
                    FileChange.run_id == ctx.run_id,
                    FileChange.agent_id == ctx.agent_id,
                    FileChange.status == status,
                )
                .order_by(FileChange.created_at, literal_column("file_changes.rowid"))
            ).all()
        first, last = {}, {}
        for row in rows:
            first.setdefault(row.path, row)
            last[row.path] = row
        made = [
            row
            for path, row in last.items()
            if first[path].kind == "create" and row.kind != "delete" and not row.after_from
        ]
        gone = await asyncio.to_thread(
            lambda: [row.id for row in made if not os.path.lexists(root / row.path)]
        )
        for change_id in gone:
            with self._factory() as session:
                was = session.get_one(FileChange, change_id)
                change = FileChange(
                    run_id=ctx.run_id,
                    agent_id=ctx.agent_id,
                    path=was.path,
                    kind="delete",
                    before_content=was.after_content,
                    after_content="",
                    before_sha=was.after_sha,
                    after_sha=DELETED_SHA,
                    status=status,
                    decided_at=None if copy is not None else now(),
                )
                session.add(change)
                session.commit()
                payload = file_change_out(change)
            self.bus.emit(ctx.cid, ctx.run_id, "file_change.created", payload)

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
