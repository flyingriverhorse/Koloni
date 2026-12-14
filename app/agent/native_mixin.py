"""How an agent that is a CLI working with its own tools (native) runs: its loop and its whole turn
(`_native_work`), where it may work and what it is refused, and the paths it names outside the
project - `NativeMixin`."""

import asyncio
import contextlib
import json
import time
import uuid
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, cast

from sqlalchemy import func, select

from app.agent import asks_open
from app.agent.cards import (
    _asked_about,
    _changes_nothing,
    _hands_back,
    _links_in_copy,
    _needs_its_tools,
    _sandboxed,
    needs_full_auto,
    sandbox_denied,
)
from app.agent.chain import busy_runs
from app.agent.ctx import Ctx, _Hold, _NobodyToAsk, _Transcript, _Watch, inside_key
from app.agent.merge import _git_parts, _put_back
from app.agent.not_done_mixin import UNDER_A_CLIS_OWN
from app.agent.summary import compact_at
from app.agent.words import (
    FINDING_KINDS,
    IN_THE_PROJECT,
    NATIVE_NEEDS_A_FOLDER,
    STEER_UNKNOWN,
    STEERED,
)
from app.db.models import Agent, Conversation, Provider, Run, ToolCall, Topic, now
from app.db.settings_models import app_settings
from app.llm.copilot_own_agents import copilot_tools, with_own_calls
from app.llm.delivery import UNKNOWN, Delivery
from app.llm.limits import CLI_HOMES
from app.llm.model_client import ModelInfo, ModelUnavailable, OwnStop, ToolCallRequest
from app.llm.model_native import (
    COPILOT_SESSIONS,
    PATCH_MAY_RUN,
    SESSION_FULL,
    SESSION_UNSIZED,
    USED_INSIDE,
    ClaudeNativeClient,
    CodexNativeClient,
    CopilotNativeClient,
    Steer,
    claude_tools,
    copilot_home,
    forget_session,
    inside_name,
)
from app.llm.model_session import SessionResult
from app.teams.roles import LEARN, LOOKUP, WEB, can_change_things, closed, list_roles, shown_name
from app.teams.team import NATIVE_NEEDS_TOOLS, closed_to_agents, not_listed, reads_only
from app.toolbox.tools import READ_TOOLS, WRITE_TOOLS
from app.workspace import Outside, Workspace, WorkspaceError, copies, koloni, opened
from app.workspace.project_view import ProjectView
from app.workspace.project_view import standing as standing_files

if TYPE_CHECKING:
    from app.agent import AgentRunner

# How long past the app's Longest command a command of a CLI's own may be at work before
# KOLONİ ends its turn (`CliStepClient.command_most`), in seconds.
OVER_LONGEST = 60.0
# What a CLI working with its own tools still needs KOLONİ for.
# shortcut: not add_skill - a native CLI Orchestrator proposes no skill; add it here (and to its
# rules' words) when one should.
# notify as an API model's Orchestrator has it, over the same call (`_run_call`): only where the
# project has somewhere to send it (`_lead_tools`), at its limits.
COLLABORATION_TOOLS = (
    "spawn_agent",
    "create_role",
    "ask_user",
    "ask_folder",
    "message_agent",
    "discuss",
    "read_backlog",
    "add_task",
    "change_task",
    "assess_task",
    "notify",
    LEARN,
    LOOKUP,
    "post_note",
    "read_notes",
    "remember",
    "recall",
)

NATIVE_NEEDS_THE_TOOLS = (
    "The {role} role cannot work on {provider}: there the CLI uses its own tools, which "
    "write files and run commands, and this role is not allowed to do both. Give the role "
    "another model, or the write and command tools."
)

# A CLI that writes unasked, below an agent whose copy has the project's dependency folders
# linked in (`_links_in_copy`).
NO_LINKED_COPY = (
    "{provider} cannot work in this working copy: it was made with the project's "
    "dependency folders linked in, and what {provider} writes there would go into the "
    "project's own unasked. Have the Orchestrator open a new agent for it, or switch it to reads "
    "only on the Models page."
)

# The same report as Claude Code hands it back (`--json-schema`): only what a report is
# read for, read as it is (`_handed_findings`); its `report` is the words shown.
_TEXT = {"type": "string"}
REPORT_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["report", "findings"],
    "properties": {
        "report": _TEXT,
        "checked": _TEXT,
        "failing_before": {"type": "array", "items": _TEXT},
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["what", "kind", "role", "blocking"],
                "properties": {
                    "what": _TEXT,
                    "kind": {"enum": list(FINDING_KINDS)},
                    "role": _TEXT,
                    "blocking": {"type": "boolean"},
                },
            },
        },
    },
}

# How a native Orchestrator ends where its loop guard stopped it after its work landed.
LANDED_NATIVE = "stopped going round in circles after this answer's work was in the project"


class NativeMixin:
    """The part of the agent runner that runs an agent that is a CLI with tools of its own: its
    place, its turn, what it is refused and the paths it names outside the project."""

    async def _native_loop(
        self: "AgentRunner", ctx: Ctx, info: ModelInfo
    ) -> tuple[str, str | None]:
        """Run an agent that is a CLI with tools of its own, one at a time in its place
        (`_native_place`): what such an agent did is found by looking at its files, and two of them
        there could not be told apart. Returns `_native_work`'s result, or ("failed", why) where
        `_native_refused` gives a reason. An agent that has to wait for the place is shown as
        queued, and as running once it has it."""
        if refused := self._native_refused(ctx):
            return "failed", refused
        self._hold_to_limit(ctx)  # (before its copy is made, too)
        lock = self._native_turn.setdefault(await self._native_place(ctx), asyncio.Lock())
        waited = lock.locked()
        if waited:
            # `_give` and `_take` themselves, which is the same as `_step_aside` and
            # `_settle` here: the agent has made no call yet, so no other call of its
            # waits for anything or takes the place back meanwhile.
            self._give(ctx)
            self._set_agent(ctx.cid, ctx.agent_id, status="queued")
        hold = _Hold(lock)
        await hold.take()
        try:
            if waited:
                await self._take(ctx)
                self._set_agent(ctx.cid, ctx.agent_id, status="running")
            # Here, not before the wait: the one it waited for has reported by now.
            self._hold_to_limit(ctx)
            return await self._native_work(ctx, info, hold)
        finally:
            hold.give()

    def _closed_here(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether this agent's own model is one the user closed to agents: a CLI's own sub-agents
        would run on it."""
        with self._factory() as session:
            provider = session.get(Provider, ctx.provider_id) if ctx.provider_id else None
            return provider is not None and closed_to_agents(provider, ctx.model_name)

    def _native_refused(self: "AgentRunner", ctx: Ctx) -> str | None:
        """Why this agent cannot work as a CLI with tools of its own here, before anything is made
        for it; None where it can. Refused: a chat with no folder; a role not allowed both to write
        files and to run commands, for a CLI that neither asks first nor only reads, or that looks
        at files only by running commands (unless it is started read-only for the role); and, for a
        CLI that neither asks KOLONİ before a tool of its own nor only reads, any permission level
        below Full auto (`needs_full_auto`). A CLI that asks over its own protocol is not held to
        the level here: its requests are answered one by one (`_approve`)."""
        who = ctx.provider or "this CLI"
        if ctx.root is None:  # (a plain chat runs its talker: `_steps`; never in no folder)
            return NATIVE_NEEDS_A_FOLDER.format(provider=who)
        # Natively such a CLI writes files and runs commands whatever it is offered (or,
        # asking first, can look at nothing without running them): only an agent that is
        # allowed both may work that way - or one it is started read-only for.
        if _needs_its_tools(ctx.model, ctx.tools) and not all(
            tool in ctx.tools for tool in NATIVE_NEEDS_TOOLS
        ):
            return NATIVE_NEEDS_THE_TOOLS.format(role=ctx.role, provider=who)
        # (One that asks does so over its own protocol: `call_tool("approve", ...)`.)
        if getattr(ctx.model, "asks", False):
            return None
        with self._factory() as session:
            level = session.get_one(Conversation, ctx.cid).permission_mode
        needs = needs_full_auto(ctx.model, level)
        return needs.format(provider=who) if needs else None

    async def _native_place(self: "AgentRunner", ctx: Ctx) -> tuple[str, str | None]:
        """Where a CLI with tools of its own works, one at a time (`_native_loop`), as (chat id,
        agent id or None): the working copy of the agent it changes files in (`_copy_owner`), made
        now, where it changes things there and its commands stay in it (`_sandboxed`); the chat's
        project (None) otherwise, also where the copy could not be made or the agent is refused
        (`_native_refused`). So Coders each work at once in a copy of their own. An agent that
        changes nothing and whose commands no sandbox holds (native agy) gets a place of its own,
        its agent id, and waits for nobody.
        shortcut: an unsandboxed one (agy) in the chat's place can still write into a sandboxed
        one's copy beside it; give it the copies' places too if that is seen."""
        if _changes_nothing(ctx):  # (its id is no copy's: one that changes nothing makes none)
            return ctx.cid, ctx.agent_id
        owner = self._copy_owner(ctx)
        if (
            owner is None
            or not _sandboxed(ctx.model)
            or not can_change_things(ctx.tools)
            or self._native_refused(ctx)
        ):
            return ctx.cid, None
        return ctx.cid, owner if await self._working_copy(ctx, owner) is not None else None

    def _inside_roles(
        self: "AgentRunner",
        ctx: Ctx,
        offered: list[dict],
        withheld: tuple[str, ...],
        watch: "_Watch",
        copilot: bool = False,
    ) -> dict[str, dict]:
        """The roles the user lets run inside the CLI (`Role.inside_cli`: Claude Code, or, where
        `copilot`, GitHub Copilot CLI), as the CLI takes them (`--agents` for Claude Code), by name.
        Of the roles this agent may open now (as spawn_agent lists them: `_offered`) each is given
        as its description, its instructions, its tools (capped by this agent's) as the CLI's own
        and, on Claude Code, its model where it runs on this agent's provider and that provider may
        run it. Nothing else of the role's or the user's goes. A role with no tools is not given (it
        would get every tool of the CLI); nor, where this agent's own writes are withheld (it hands
        code on, or has no write tool), one that would change things (its Bash would write in that
        agent's folder, past any diff); nor one given no model here where this agent's own model is
        closed to agents (`_closed_here`): each is opened as an agent of KOLONİ's. Each is put on
        `watch` with its tools as `approve` is asked of them, and `_approve` holds it to those.
        Copilot's is also given `asks`: whether it is asked about before it opens, judged as its
        task comes (`_inside_asks`, `OwnAgents.gate`).
        An empty dict where spawn_agent is not among the tools offered, where a spawn_agent of this
        agent's would be asked about every time, or could not go a level deeper.
        shortcut: of two roles offered by one name (`inside_name`) only the first is; the other is
        opened as an agent of KOLONİ's only.
        shortcut: its sub-agents count toward no limit of the turn's (`spawn_max_agents`, a role's
        steps and tokens): they are this agent's turn; count them if that is seen to matter."""
        if "spawn_agent" not in {tool["function"]["name"] for tool in offered}:
            return {}
        given: dict[str, dict] = {}
        with self._factory() as session:
            own = app_settings(session)
            always = own.spawn_approval == "always"
            if always or self._level(ctx) + 1 > own.spawn_max_depth:
                return {}
            door, named = self._door(session, ctx), self._names_past(session, ctx)
            closed_here = self._closed_here(ctx)
            lead = session.get(Provider, ctx.provider_id) if ctx.provider_id else None
            for role in list_roles(session):
                name = inside_name(role.name)
                capped = [t for t in role.tools if t in ctx.tools]
                if copilot:
                    tools, held = copilot_tools(capped, withheld)
                else:
                    tools = held = claude_tools(capped, withheld)
                # (No tools would be every tool to its CLI: such a role is not offered. Nor, under
                # an Orchestrator that hands code on, one that would change things: its Bash would
                # write in the Orchestrator's folder, past any diff - it is opened as KOLONİ's.)
                if (
                    not role.inside_cli
                    or not tools
                    or name in given
                    or closed(role, door, named)
                    or ("write" in withheld and can_change_things(capped))
                ):
                    continue
                # shortcut: a model on a provider not its opener's is not given; its opener's is.
                # (Nor any on Copilot: `OwnAgents`.)
                model = (
                    role.model_id
                    if role.provider_id
                    and role.provider_id == ctx.provider_id
                    and not copilot
                    # (Held as everywhere: not one of "-x", outside "Only these models", off.)
                    and lead is not None
                    and not_listed(lead, role.model_id) is None
                    else None
                )
                if model is None and closed_here:
                    continue  # (it would run on its opener's model, closed to agents)
                given[name] = {
                    "description": role.description or shown_name(role.name),
                    "prompt": role.instructions or role.description or role.name,
                    "tools": tools,
                    **({"model": model} if model else {}),
                    **({"asks": partial(self._inside_asks, ctx, capped)} if copilot else {}),
                }
                watch.roles[name] = (shown_name(role.name), held)
        return given

    def _inside_asks(self: "AgentRunner", ctx: Ctx, tools: list[str]) -> bool:
        """Whether a role with these tools, run inside Copilot (`_inside_roles`), is asked about
        before it opens - as spawn_agent's is (`_asked_about`), at the app's `spawn_approval`
        setting and the chat's permission level as its task comes, not as the turn began: a card at
        Ask for one that changes things."""
        with self._factory() as session:
            conversation = session.get_one(Conversation, ctx.cid)
            approval = app_settings(session).spawn_approval
            return _asked_about(approval, conversation.permission_mode, tools)

    async def _native_work(
        self: "AgentRunner", ctx: Ctx, info: ModelInfo, hold: "_Hold"
    ) -> tuple[str, str | None]:
        """Run an agent that is a CLI working with its own tools for one turn: ("completed", None),
        or ("failed", why) where it cannot start (`needs_full_auto`, or a working copy made with the
        project's dependency folders linked in, which this CLI may not work in). A CLI that asks
        KOLONİ for leave before a tool of its own acts (`asks`) is answered request by request, held
        to its role's limits and the permission level (`_approve`); what it does without asking
        (what its own settings allow) is recorded, not held. One that neither asks nor only reads
        runs only at Full auto (`needs_full_auto`); one that only reads runs at every permission
        level and for every role. KOLONİ writes down what the CLI does (a look at its folder after
        each command and at the end), and runs the collaboration tools the CLI asks KOLONİ for
        (`_native_work_call`). What it wrote of the project's standing files unnamed is put back at
        the end. Every CLI's client is given the app's Longest command plus `OVER_LONGEST` seconds
        as the most a command of its own may be at work (`command_most`; none where no Longest
        command is set), but only Codex holds its commands to it: one past it ends its turn,
        failed."""
        self._schema_reports.pop(ctx.agent_id, None)  # (one handed back before is not this run's)
        who = ctx.provider or "this CLI"
        # A CLI that asks KOLONİ for leave before a tool of its own acts can be held to
        # the role's limits and to the permission level; one that does not, cannot
        # (`_native_refused`, before it got here).
        asks = bool(getattr(ctx.model, "asks", False))
        # A CLI that itself refuses whatever would change something has nothing to be
        # asked about: it runs at every permission level and for every role.
        reads = bool(getattr(ctx.model, "reads", False))
        ro = reads_only(ctx.model, ctx.tools)  # (started read-only)
        with self._factory() as session:
            level = session.get_one(Conversation, ctx.cid).permission_mode
            project = self._project(session, ctx.cid)
            pass_env = project.pass_env if project else None
            # (A chat with no folder hides them always: Off is for a folder.)
            hide = app_settings(session).hide_secrets if project else True
            findings = self._tells_findings(session, ctx)
        # A CLI that cannot be handed KOLONİ's tools is offered none, and what it is
        # told does not speak of any.
        collaborates = getattr(ctx.model, "collaborates", True)
        told = (
            ctx
            if collaborates
            else replace(
                ctx, tools=tuple(tool for tool in ctx.tools if tool not in COLLABORATION_TOOLS)
            )
        )
        # Read-only it reads and writes with KOLONİ's file tools too, over the bridge:
        # held to KOLONİ's rules where they run (`_ws`: its line's copy, a recipe's). One with no
        # web tool of its own (Copilot) is given KOLONİ's, run as in a session (`_run_from_cli`).
        bridged = (
            COLLABORATION_TOOLS
            + tuple(READ_TOOLS | WRITE_TOOLS if ro and collaborates else ())
            + (WEB if collaborates and not getattr(ctx.model, "own_web", True) else ())
        )
        offered = self._offered(ctx, [tool for tool in told.tools if tool in bridged], always=True)
        # (One that asks does so over its own protocol: `call_tool("approve", ...)` below.)
        if not asks and (needs := needs_full_auto(ctx.model, level)):
            return "failed", needs.format(provider=who)
        off = self._off()
        withheld = tuple(
            what
            for what, has in (
                # An Orchestrator that hands code on starts without its own writes (Claude Code).
                # Copilot ignores what is withheld, and Codex keeps its sandbox: what they
                # ask leave to write is refused in `_approve`; what a command of theirs
                # wrote is kept, on record as its own command's, and it is told.
                # shortcut: Codex is not started read-only for it - measured (codex 0.164.0,
                # Windows) to block the write, but it would also refuse its tests' caches;
                # start it so if such writes are seen often.
                (
                    "write",
                    any(tool in ctx.tools for tool in WRITE_TOOLS) and not self._hands_code(told),
                ),
                ("run", "run_command" in ctx.tools),
                # Its own web tools, where KOLONİ's are switched off on the Tools page.
                ("search", "web_search" not in off),
                ("fetch", "http_request" not in off),
                # Started read-only (Codex in its read-only sandbox, Copilot with view only).
                ("read_only", not ro),
                # Nor its own sub-agents (Claude Code's Agent), which would run on
                # its model, where that is closed to agents. (agy's are refused anyway: AGY_NOT_YET)
                ("agents", not self._closed_here(ctx)),
            )
            if not has
        )
        # A sub-agent that can change things is started in a working copy, made now: what
        # it writes cannot be seen beforehand, so there is no first change to wait for.
        # (One that only reads gets none - and reads its line's copy, where there is one.)
        owner = self._copy_owner(ctx)
        if owner and can_change_things(ctx.tools):
            await self._working_copy(ctx, owner)
        copy = self._copy_of(ctx)
        if copy is not None and copy.links and not _links_in_copy(ctx.model):
            # The copy of an agent above it, made with the project's dependency folders
            # linked in: what it writes there would go into the project's own, unasked.
            return "failed", NO_LINKED_COPY.format(provider=who)
        assert ctx.root is not None  # (`_native_refused` turned away one with no folder)
        # A CLI in a part (`ctx.part`) starts at the root all the same, told in
        # its instructions to work in the part (`project_map.told`); KOLONİ's run_command over
        # its bridge runs there. `root` is where each also judges and allows paths, not only its
        # cwd: none is measured with a part's folder as its cwd.
        # shortcut: Claude Code - its project settings and the folder it may read unasked would
        # move with the cwd (another part's reads asked); start it there once measured.
        # shortcut: Codex - thread/start's cwd is its sandbox's writable root, and
        # `_not_as_asked` judges against it; move both once measured.
        # shortcut: Copilot - its sandbox's paths are laid out from `root`; same.
        # shortcut: agy - its KOLONİ home and hooks are laid out from `root`; same.
        root = str(copy.root) if copy is not None else ctx.root
        denied = await self._native_work_denied(ctx, root, hide)
        if copy is not None and owner:
            # Each run of it is a new process: told at its start, every time.
            self._told_copy.discard(ctx.agent_id)
            # (Its own Read is not KOLONİ's: it reads what a copy left out only over the bridge.)
            reads = any(tool in bridged for tool in READ_TOOLS & set(told.tools) - self._off())
            told = replace(
                told, instructions=told.instructions + self._told_of_copy(ctx, owner, reads)
            )
        transcript = _Transcript(self, ctx, held=False)
        self._native_work_notes(ctx, transcript, who, collaborates)
        await self._native_work_scratch(ctx, copy, root, ro)
        view, watch = await self._native_work_watch(ctx, root, copy, transcript, hold)

        async def call_tool(name: str, arguments: str) -> tuple[bool, str]:
            return await self._native_work_call(ctx, transcript, watch, view, hold, name, arguments)

        # Only an agent that cannot be asked counts as one nothing can be asked of - and
        # one that only reads has nothing to be asked about.
        counted = 0 if asks or reads else 1
        self._native[ctx.cid] = self._native.get(ctx.cid, 0) + counted
        self._watches.setdefault(ctx.cid, []).append(watch)
        self._native_looks(ctx.root, 1)  # (to its last look, below)
        effort = self._effort_sent(ctx, info)  # as a session's (`_session_loop`)
        self._set_agent(ctx.cid, ctx.agent_id, effort=effort)
        ended, before = False, transcript.opened
        kept: dict | None = None  # (the session it was handed, and the one it leaves)
        left: dict | None = None  # (the one its run returned, kept or not)
        stored: dict | None = None
        try:
            # shortcut: its pictures go once, with no retry without them as a step's
            # (`_sent_with_files`): a refusal fails the run; add one if that is seen.
            model = cast(CodexNativeClient, self._model_of(ctx))
            # Claude Code's skills go in its instructions as `run_native` gives them.
            claude = isinstance(model, ClaudeNativeClient) and model.command == "claude"
            # Roles as sub-agents of its own - Claude Code's, and Copilot's.
            copilot = isinstance(model, CopilotNativeClient)
            inside = (
                self._inside_roles(ctx, offered, withheld, watch, copilot)
                if claude or copilot
                else {}
            )
            # The session it may go on in, and keeps the one it leaves (not in a
            # discussion, whose history is the shared place's).
            keeps = getattr(model, "resumes", False) and not ctx.discussion
            history = self._history(told, offered, skills=not claude)
            self._steered_marks(ctx, history)  # (not sent again to a session it goes on in)
            kept = self._cli_session(ctx) if keeps else None  # (after it: notes handed now)
            self._slow(ctx, arm=True)  # (its model is asked until its run ends)
            # shortcut: only Codex's loop (`_overdue`) ends a command of its own past this; Claude
            # Code's, Copilot's and agy's are not (not measured how each reports one at work).
            most = self.commands.longest(ctx.cid)  # (a command of its own, at work longest)
            model.command_most = None if most is None else most + OVER_LONGEST
            usage = await model.run_native(
                info.model_id,
                history,
                offered,
                root,
                call_tool,
                transcript.on_text,
                partial(self._observe, ctx, transcript, watch),
                withheld=withheld,
                linked=tuple(str(real) for real in copy.links.values()) if copy else (),
                # (Not in a copy: what the copy's agent writes there goes straight in. A
                # CLI that does not ask writes there unasked: only at Full auto, then.)
                # shortcut: what Codex writes in them is not on record (no look covers
                # them, no diff, no revert); watch them as the project is if that matters.
                # Never a folder to read in only: in one it is given a CLI may write unasked
                # (Claude Code where the project's own settings allow it). Claude Code asks
                # KOLONİ to read outside its folders, and is let read there (`_approve`).
                # Nor one that holds a place KOLONİ never opens (KOLONİ's own runtime, with
                # its keys): in it only KOLONİ's own tools work, each path judged.
                # Nor one that holds a folder to read in only: it would be open there too.
                also=()
                if copy or ro or not (asks or level == "full_auto")
                else self._add_dirs(ctx),
                git_env=partial(copies.git_env, copy.root) if copy else None,
                pass_env=pass_env,
                denied=denied,
                planted=self._planted(ctx.run_id),
                skills={skill.name: skill.folder for skill in self._skills(ctx)},
                skills_told=self._skills_told(told, False) if claude else "",
                on_live=partial(self._native_work_door, ctx, transcript),
                on_end=lambda end: setattr(watch, "end", end),
                # Its findings come back in their schema, not to be read out of its words.
                **({"report_schema": REPORT_SCHEMA} if _hands_back(ctx) and findings else {}),  # pyrefly: ignore[bad-argument-type]  # (its own keyword)
                **({"effort": effort} if effort else {}),  # pyrefly: ignore[bad-argument-type]  # (its own keyword)
                **({"inside": inside} if inside else {}),  # pyrefly: ignore[bad-argument-type]  # (its own keyword)
                session=kept if kept and self._whole(kept) else None,
                keep=keeps,
                level=level,
            )
            usage = with_own_calls(usage)  # (Copilot's own sub-agents' spend, its turn's)
            self._heard(ctx)  # (the words sent to it are heard)
            self._slow_off(ctx)  # (what follows may wait for the user)
            left = usage.session
            self._window_said(ctx, model, usage.context_window)
            mark = self._kept_mark(ctx, transcript, model, usage) if keeps else {}
            # (Its last command may have been after its last request: looked at once more, and
            # its turn is over once the user has said whether to keep what was taken back.)
            await self._standing_look(ctx, transcript, watch)
            await self._keeps_answered(ctx, own=True)
            ended = True
            if mark:  # (only a turn that ended so: one stopped before leaves none)
                stored = {**cast(dict, usage.session), **mark}
                self._set_agent(ctx.cid, ctx.agent_id, cli_session=stored)
        except ModelUnavailable:
            self._settle_session(ctx)
            raise
        finally:
            self._slow_off(ctx)
            await self._native_work_puts_back(ctx, transcript, watch)
            with contextlib.suppress(Exception):
                self._reached(ctx, ended or transcript.opened > before)
            if not ended:
                with contextlib.suppress(Exception):
                    self._cut(ctx)  # it says what it spent only at its end
            self._forget_unkept(kept, left, stored)
            self._native[ctx.cid] -= counted
            self._end_live(ctx)
            self._last_looks.append(watch)  # (its looks still wait for Take in's writes)
            self._watches[ctx.cid].remove(watch)
            try:
                if asks:
                    with contextlib.suppress(Exception):
                        await self._settle_watch(ctx, watch)
                await self._native_work_last_look(ctx, transcript, watch, view, copy)
            finally:
                self._last_looks.remove(watch)
        self._count_tokens(
            ctx,
            usage.input_tokens,
            usage.output_tokens,
            # (A result that has no word of a cache: not known.)
            read=getattr(usage, "cache_read", None),
            written=getattr(usage, "cache_write", None),
            nano_aiu=getattr(usage, "nano_aiu", None),
            premium=getattr(usage, "premium_requests", None),
        )
        self._ran_on(ctx, usage.model, getattr(usage, "picked_why", None))
        return "completed", None

    def _window_said(
        self: "AgentRunner", ctx: Ctx, model: CodexNativeClient, window: int | None
    ) -> None:
        """Keep on the agent's record the context window its CLI's session says it is held to
        (Copilot's), where its role sets none - not the catalogue's, which may be far larger
        (`_idle_after`) - at most the CLI's `session_cap`: KOLONİ compacts the history against it
        once the session starts anew. Nothing where the CLI said no window."""
        if window:
            held = min(window, model.session_cap or window)
            self._set_agent(ctx.cid, ctx.agent_id, context_window=ctx.context_window or held)

    def _kept_mark(
        self: "AgentRunner",
        ctx: Ctx,
        transcript: "_Transcript",
        model: CodexNativeClient,
        usage: SessionResult,
    ) -> dict:
        """What the agent's session is kept with for the topic's next turn (`_session_mark`); {}
        where none is kept: the run left no session, or its CLI has a `session_cap` (the most a kept
        session may hold before KOLONİ goes on in it no more: Copilot's price step, past which a
        request costs more; Codex's, the size a thread was measured to reach before Codex compacts
        it itself with a summary KOLONİ cannot read) and the session reached the share of its window
        set by Summarise a long context at (%) - the role's window, else the one the CLI said, at
        most the cap - or did not say its size. Such a session is said on the agent's record, and
        its next turn starts anew, sent the history KOLONİ keeps and compacts."""
        if not usage.session:
            return {}
        if cap := model.session_cap:
            used = usage.context_used
            # (A role's window lowers the bound, never lifts it past the price step.)
            window = min(ctx.context_window or usage.context_window or cap, cap)
            with self._factory() as session:
                share = compact_at(session)
            if used is None or used >= window * share / 100:
                said = (
                    SESSION_FULL.format(label=model.label, used=used, at=share, window=window)
                    if used is not None
                    else SESSION_UNSIZED.format(label=model.label)
                )
                self._note(ctx, transcript, f"{model.command}__session", {}, "succeeded", said)
                return {}
        return self._session_mark(ctx)

    def _forget_unkept(
        self: "AgentRunner", kept: dict | None, left: dict | None, stored: dict | None
    ) -> None:
        """Forget the CLI sessions no turn will go on in: the one the run was handed (`kept`) and
        the one it left (`left`), unless `stored` is that same session. Copilot's sessions are told
        apart by their home as well as their id: a new session of its is in a new home."""
        for one in (kept, left):
            if one and (
                stored is None
                or (stored["id"], stored.get("home")) != (one.get("id"), one.get("home"))
            ):
                with contextlib.suppress(Exception):
                    forget_session(one, self.settings.runtime_root)

    def _forget_other_topics(self: "AgentRunner", run: Run) -> None:
        """Forget the Copilot sessions and Codex threads the chat's agents kept in its other topics
        (their homes or rollout files, and the agents' record of them) as a turn starts in this one:
        a session goes on only within its topic (`topics.previous_lead`), and none is left to pile
        up once the user moved on (New topic, or back in an older one). Not those of a topic with a
        trigger, nor of a topic a turn is at work or waits in: it may be taking one. Claude Code's
        stay (they are in its sign-in folder, gone with the chat)."""
        if run.topic_id is None:
            return
        homes = self.settings.runtime_root / CLI_HOMES / COPILOT_SESSIONS
        gone = []
        # (Nor one of a topic a turn is at work in or waits in: it may be taking it.)
        busy = select(Run.topic_id).where(
            Run.conversation_id == run.conversation_id,
            Run.id != run.id,
            busy_runs(),
            Run.topic_id.is_not(None),
        )
        with self._factory() as session:
            for agent in session.scalars(
                select(Agent)
                .join(Run, Run.id == Agent.run_id)
                .join(Topic, Topic.id == Run.topic_id)
                .where(
                    Run.conversation_id == run.conversation_id,
                    Run.topic_id != run.topic_id,
                    Run.topic_id.not_in(busy),
                    Topic.trigger_id.is_(None),
                    Agent.cli_session.is_not(None),
                )
            ):
                if agent.cli_session and (
                    copilot_home(agent.cli_session, homes)
                    or agent.cli_session.get("cli") == "codex"
                ):
                    gone.append(agent.cli_session)
                    agent.cli_session = None
            session.commit()
        for one in gone:
            forget_session(one, self.settings.runtime_root)

    async def _native_work_denied(
        self: "AgentRunner", ctx: Ctx, root: str, hide: bool
    ) -> tuple[str, ...] | None:
        """What Copilot's sandbox is to keep its commands from (`sandbox_denied`), where secret
        files are hidden (`hide`); None for any other CLI or where they are not hidden."""
        assert ctx.root is not None  # (as `_native_work` has it)
        denied = None
        if hide and getattr(ctx.model, "command", "") == "copilot":
            # shortcut: a folder it also works in (`also`, its sandbox's readwritePaths) is
            # not walked: its secret files are open to the commands; walk them too if needed.
            denied = await asyncio.to_thread(
                sandbox_denied,
                Path(root),
                Path(ctx.root),
                self.settings.db_path.parent,
                self.settings.runtime_root / "agy-home",  # (as `providers` names it for agy)
                self.settings.runtime_root / CLI_HOMES,
            )
        return denied

    def _native_work_notes(
        self: "AgentRunner", ctx: Ctx, transcript: "_Transcript", who: str, collaborates: bool
    ) -> None:
        """Say in the transcript what a CLI that is handed none of KOLONİ's tools was not given: the
        tools of the role's MCP servers (those not switched off on the Tools page), which reach a
        CLI only as KOLONİ's own, and KOLONİ's tools themselves. Nothing for a CLI that is handed
        them."""
        # (A server switched off on the Tools page is given to nobody: not named as withheld.)
        servers = list(ctx.mcp) if ctx.mcp and not collaborates else []
        if servers:
            off = self._servers_off()
            servers = [name for name in servers if name not in off]
        if servers:
            # A server's tools reach a CLI only as KOLONİ's own (`_mcp`).
            # (Said once a run, as a skill not given is: `_observe`.)
            # shortcut: on a message of its own before agy speaks, and said also where `_mcp`
            # would give none anyway (Docker, nobody watching); fold it in if that confuses.
            self._note(
                ctx,
                transcript,
                "use_mcp_server",
                {"servers": servers},
                "denied",
                f"the tools of the MCP server{'s' if len(servers) > 1 else ''} "
                f"{', '.join(servers)} were not given to {who}: it is handed none of "
                "KOLONİ's tools, and a server's tools reach a CLI only through them",
            )
        if not collaborates:
            # An agy older than the one measured with KOLONİ's tools (`cli_surface`).
            # shortcut: its version is known only once it runs, so it can still be picked - a
            # reading Spec writer's step among them, whose document then is only its report.
            self._note(
                ctx,
                transcript,
                "koloni_tools",
                {},
                "denied",
                f"{who} cannot open sub-agents or write with KOLONİ's tools here: it is "
                "handed none of them (the Models page says why)",
            )

    async def _native_work_scratch(
        self: "AgentRunner", ctx: Ctx, copy: copies.Copy | None, root: str, ro: bool
    ) -> None:
        """Make the folder where Codex's commands keep their temporary files (`koloni.SCRATCH`),
        where it is not started read-only. In the project it is made with its ignore file
        (`koloni.scratch`); in a copy the folder alone, as an ignore file there would be one more of
        its files to take in."""
        if getattr(ctx.model, "command", "") == "codex" and not ro:
            # Where its commands keep their temporary files (`run_native`) - KOLONİ's
            # own making, before the folder is looked at. In a copy the folder alone: an ignore
            # file there would be one more of its files to take in.
            if copy is None:
                await asyncio.to_thread(koloni.scratch, root)
            else:
                with contextlib.suppress(OSError):
                    (Path(root) / koloni.SCRATCH).mkdir(parents=True, exist_ok=True)

    async def _native_work_watch(
        self: "AgentRunner",
        ctx: Ctx,
        root: str,
        copy: copies.Copy | None,
        transcript: "_Transcript",
        hold: "_Hold",
    ) -> tuple[ProjectView, "_Watch"]:
        """The folder as it stands before the CLI starts (`ProjectView`) and the `_Watch` of its
        work: the project's standing files, and the git state at the start of the run (kept once).
        In a working copy a second view of the project itself is kept too, so that what changes in
        the project meanwhile is on record as by a maker not known: a hand change beside a CLI that
        keeps to its copy, or what a command of one whose commands no sandbox holds writes there."""
        assert ctx.root is not None  # (as `_native_work` has it)
        # What the folder's files held before it started, so its changes can be seen.
        view = await asyncio.to_thread(ProjectView, root)
        watch = _Watch(view, copy)
        watch.ctx, watch.transcript, watch.hold = ctx, transcript, hold
        watch.since = time.monotonic()
        watch.standing = await asyncio.to_thread(standing_files, ctx.folder)
        self._git_at_start.setdefault(ctx.run_id, _git_parts(watch.standing, Path(ctx.folder)))
        if copy is not None:
            # What changes in the project while it works is on record, as by a maker not known
            # (else a hand change beside a CLI that keeps to its copy would be on none). Looked
            # at while it works - after each command, one look over the project - for one whose
            # commands can write there too: native agy, Claude Code, whose commands no sandbox
            # holds (a file tool of its own is refused a write outside - `_approve`), and
            # Copilot until its session says it has a sandbox (`_Watch.unheld`).
            watch.project = await asyncio.to_thread(ProjectView, ctx.root)
            watch.unboxed = not _sandboxed(ctx.model)
            watch.held = getattr(ctx.model, "commands_held", True)
        return view, watch

    async def _native_work_call(
        self: "AgentRunner",
        ctx: Ctx,
        transcript: "_Transcript",
        watch: "_Watch",
        view: ProjectView,
        hold: "_Hold",
        name: str,
        arguments: str,
    ) -> tuple[bool, str]:
        """What the CLI asks KOLONİ for, answered as (whether it succeeded, text): whether a patch
        Codex runs as a command is asked about as that patch (`PATCH_MAY_RUN`); which sub-agent of
        its own calls KOLONİ next (`USED_INSIDE`); leave for a tool of its own (`approve`, answered
        by `_approve`); and any other call as one of KOLONİ's collaboration tools, run on the
        agent's record. While KOLONİ works for it the CLI does nothing of its own, so another agent
        with tools of its own may work. Only with such a result do KOLONİ's notes for the agent
        reach the CLI while it works (`_deliver`); the user's words may also be steered into its
        turn (`_native_work_door`). Raises OwnStop where KOLONİ's own guard stops the agent."""
        asks_open.claim()  # (first: a question or read its CLI lets go of is KOLONİ's to decide)
        if name == PATCH_MAY_RUN:  # (nor this: Codex's patch run as a command)
            return True, json.dumps(await self._runs_as_patch(ctx, watch, arguments))
        if name == USED_INSIDE:  # (nor this: which sub-agent of its own calls KOLONİ next)
            said = json.loads(arguments)
            watch.koloni_inside.setdefault(inside_key(said["tool"], said["input"]), []).append(
                said["id"]
            )
            return True, "{}"
        if name == "approve":
            # Not a tool the agent uses: the CLI asking leave for one of its own.
            with self._factory() as session:
                before = (
                    session.scalar(
                        select(func.max(ToolCall.seq)).where(ToolCall.run_id == ctx.run_id)
                    )
                    or 0
                )
            try:
                return True, json.dumps(await self._approve(ctx, transcript, watch, arguments))
            except asyncio.CancelledError:
                # The CLI no longer waits for this answer (Claude Code's
                # control_cancel_request), or the turn stops: what it opened is closed as
                # Stop closes it, never as a yes.
                # shortcut: the agent's other open cards and commands go with it (a change,
                # a question, a command are not told apart by call here); tell them apart
                # if a CLI that asks about two at once is seen to withdraw only one.
                self._interrupt_open_calls(ctx.run_id, ctx.cid, ctx.agent_id, after_call=before)
                raise
        # What the CLI changed itself goes on record first; what the tool (a
        # sub-agent, say) changes is that tool's doing and is already on record.
        await self._look(ctx, transcript, watch, "changed by the CLI")
        request = ToolCallRequest(f"cli_{uuid.uuid4().hex[:16]}", name, arguments)
        parent, contested = watch.koloni_under(name, arguments)
        ((call_id, _payload),) = self._record_calls(
            ctx, transcript.take(), [request], parent=parent
        )
        # (a sub-agent of the CLI's own calls, or one may: never on its Lead's allowance)
        under = UNDER_A_CLIS_OWN.set(parent is not None or contested)
        try:
            # While KOLONİ works for it the CLI does nothing of its own: another
            # agent with tools of its own - a sub-agent it opens, say - may work.
            async with hold.away():
                status, output = await self._run_from_cli(ctx, call_id, request)
        finally:
            UNDER_A_CLIS_OWN.reset(under)
            async with watch.looking:
                await asyncio.to_thread(view.changes)  # taken in, not reported
        if ctx.agent_id in self._stuck and (end := await self._circled(ctx)) is not None:
            # (A stop of KOLONİ's own: the CLI's session ends with it.) shortcut: a native
            # Orchestrator's guard stop after its work landed still ends failed (KOLONİ's
            # line says so, `_circled`); end it completed too if that is seen.
            raise OwnStop(end[1] or LANDED_NATIVE)
        # The only way anything reaches it while it works: with the result of a
        # tool it asked KOLONİ for. If it asks for none, it is handed nothing - and
        # is not told either that a fact it was given no longer stands.
        notes = self._deliver(ctx) + self._no_longer_given(ctx)
        return status == "succeeded", "\n\n".join([output, *notes])

    def _native_work_door(
        self: "AgentRunner", ctx: Ctx, transcript: "_Transcript", door: Steer | None
    ) -> None:
        """Called as the CLI's live door opens or closes (`on_live`): with a door the agent can be
        steered, words sent into its running turn, and a word whose delivery is still unknown at the
        turn's end (`app.llm.delivery`) is put on its record (`_steer_unknown`); with None the door
        is dropped."""
        if door is None:
            self._doors.pop(ctx.agent_id, None)
            return

        async def steer(text: str) -> Delivery:
            sent = await door(text)
            sent.then(lambda outcome: self._steer_unknown(ctx, transcript, text, outcome))
            return sent

        self._doors[ctx.agent_id] = steer

    def _steer_unknown(
        self: "AgentRunner", ctx: Ctx, transcript: "_Transcript", text: str, outcome: str
    ) -> None:
        """Put on the agent's last message that a word steered into its turn may not have been read,
        where its delivery came out unknown; nothing for any other outcome."""
        if outcome == UNKNOWN:
            words = text.removeprefix(f"{STEERED}\n\n")
            said = STEER_UNKNOWN.format(name=ctx.name or ctx.role, words=words)
            # (on its last message: at its turn's end a new one would be an empty bubble)
            self._note(ctx, transcript, "steer", {}, "failed", said, transcript.said())

    async def _native_work_puts_back(
        self: "AgentRunner", ctx: Ctx, transcript: "_Transcript", watch: "_Watch"
    ) -> None:
        """The end of `_native_work`, first: what the CLI wrote unnamed is taken back, whether it
        ended, was stopped or failed. A standing file of the project (one that tells later turns
        what they may do or runs by itself) found written though no yes of the user's named it is
        put back, with no card now, and a keep-or-take-back card of this agent still open is
        cancelled. It is done off the event loop and to its end whatever comes: a second Stop does
        not cut it short."""
        # Stopped, or failed: what it wrote unnamed is taken back all the same - with no card
        # now, as is one still open. (Off the event loop, and to its end whatever comes: a
        # second Stop must not cut the rest of this short.)
        with contextlib.suppress(Exception, asyncio.CancelledError):
            for card, _theirs, whose, _run in list(self._keeps.get(ctx.folder, {}).values()):
                if whose == ctx.agent_id:
                    card.cancel()
            putting = asyncio.ensure_future(
                asyncio.to_thread(
                    _put_back,
                    Path(ctx.folder),
                    watch.standing,
                    watch.named,
                    frozenset(),
                    watch.since,
                    self._taken_folder(ctx),
                )
            )

            def said(done: asyncio.Future) -> None:
                # (Once it is done - also where a second Stop cut the wait for it short.)
                with contextlib.suppress(Exception):
                    if taken := done.result()[0]:
                        self._taken_back(ctx, taken, transcript.take(), ask=False)
                        if self._closing:  # (after `shutdown`: no task it would not end)
                            return
                        # (Kept, as `shutdown` ends it: the loop holds a task weakly.)
                        self._telling.add(
                            standing := asyncio.ensure_future(
                                self._stand_in_watches(ctx.folder, watch.standing, taken)
                            )
                        )
                        standing.add_done_callback(self._telling.discard)

            putting.add_done_callback(said)
            await asyncio.shield(putting)

    async def _native_work_last_look(
        self: "AgentRunner",
        ctx: Ctx,
        transcript: "_Transcript",
        watch: "_Watch",
        view: ProjectView,
        copy: copies.Copy | None,
    ) -> None:
        """The end of `_native_work`, last: the agent's last look at its folder (and, in a copy, at
        the project), putting on record what it changed and did not report - or changed just before
        it was stopped - then the end of its transcript. A failed look does not cost the transcript
        its ending."""
        try:
            # Whatever it changed and did not report - or changed just before it
            # was stopped - is on record too.
            self._record_found(
                ctx,
                transcript,
                await watch.look(view.changes),
                "changed by the CLI",
                copy=copy,
            )
            if watch.project is not None:
                # Before its copy is taken in: that is not its doing in the project.
                self._record_found(
                    ctx, transcript, await watch.look(watch.project.changes), IN_THE_PROJECT
                )
        except Exception:  # the last look must not cost the transcript its ending
            pass
        finally:
            transcript.end()
            self._native_looks(ctx.root, -1)

    async def _native_outside(
        self: "AgentRunner",
        ctx: Ctx,
        transcript: "_Transcript",
        under: str | None,
        name: str,
        named: str,
        target: Path,
    ) -> str | None:
        """A path a CLI working with its own tools names outside the project: None where
        it may go there now - a folder the project or the conversation also works in, or
        one the user allows on the card, as for KOLONİ's own tools - else why not, for
        the CLI. What KOLONİ never opens is refused, nobody asked. A change in a folder
        to read in only is asked about, as for KOLONİ's own tools."""
        also = self._also_in(ctx, write=name in WRITE_TOOLS)
        try:
            real = Workspace(ctx.folder, also=also).resolve(str(opened(str(target))))
            over = self._read_only_over(ctx, real) if name in WRITE_TOOLS else None
            if over is None:
                return None
            folder = real.parent  # in a folder to read in only that a folder to write in holds
        except Outside as exc:
            folder = exc.folder
        except (WorkspaceError, OSError) as exc:
            self._note(
                ctx, transcript, name, {"path": named}, "failed", f"error: {exc}", parent=under
            )
            return str(exc)
        call_id = self._note(ctx, transcript, name, {"path": named}, None, None, parent=under)
        try:
            await self._ask_outside(
                ctx, call_id, named, folder, "write" if name in WRITE_TOOLS else "read"
            )
        except _NobodyToAsk as exc:
            self._set_call(ctx.cid, call_id, status="denied", result=str(exc), ended_at=now())
            return str(exc)
        self._set_call(
            ctx.cid,
            call_id,
            status="succeeded",
            ended_at=now(),
            result=f"allowed: {named}, outside the project",
        )
        return None
