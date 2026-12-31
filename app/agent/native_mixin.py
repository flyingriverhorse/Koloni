"""How an agent that is a CLI working with its own tools (native) runs: its loop and its whole turn
(`_native_work`), where it may work and what it is refused, and the paths it names outside the
project - `NativeMixin`."""

import asyncio
import contextlib
import json
import uuid
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, cast

from sqlalchemy import func, select

from app import levels
from app.agent import asks_open
from app.agent.approvals_mixin import claude_off
from app.agent.cards import (
    _changes_nothing,
    _hands_back,
    _needs_its_tools,
    _only_looks,
    _sandboxed,
    own_links,
)
from app.agent.chain import busy_runs
from app.agent.ctx import Ctx, _Hold, _Transcript, _Watch, inside_key
from app.agent.words import (
    ANSWER_STEERED,
    IN_THE_PROJECT,
    NATIVE_NEEDS_A_FOLDER,
    NOTES_STEERED,
    OWN_STEERED,
    STEER_UNKNOWN,
    STEERED,
)
from app.db.models import Agent, Provider, Run, ToolCall, Topic
from app.db.settings_models import app_settings
from app.llm import codex_own
from app.llm.copilot_own_agents import copilot_tools, with_own_calls
from app.llm.delivery import UNKNOWN, Delivery
from app.llm.kept_sessions import forget_session, session_folder
from app.llm.limits import CLI_HOMES
from app.llm.model_client import ModelInfo, ModelUnavailable, ToolCallRequest, count_of
from app.llm.model_native import (
    USED_INSIDE,
    ClaudeNativeClient,
    CodexNativeClient,
    CopilotNativeClient,
    Steer,
    claude_tools,
    inside_name,
)
from app.llm.model_session import SessionResult
from app.shell.command_wait import (
    COMMAND_OUTPUT_SCHEMA,
    START_COMMAND_SCHEMA,
    START_SERVER_SCHEMA,
)
from app.teams.roles import (
    BROWSER,
    COMPUTER,
    DIAGRAM,
    WEB,
    can_change_things,
    closed,
    list_roles,
    shown_name,
    title_of,
)
from app.teams.team import NATIVE_NEEDS_TOOLS, closed_to_agents, not_listed, reads_only
from app.told.clis import COMMIT_IN_PROJECT, NO_COMMIT_IN_PROJECT, NO_COMMIT_ON_BRANCH
from app.told.everyone import FINDING_KINDS
from app.toolbox.arguments import arguments_of
from app.toolbox.tools import READ_TOOLS, STOP_COMMAND_SCHEMA, WRITE_TOOLS
from app.workspace import Outside, Workspace, WorkspaceError, copies, opened
from app.workspace.project_view import ProjectView

if TYPE_CHECKING:
    from app.agent import AgentRunner

# How long past the app's Longest command a command of a CLI's own may be at work before
# KOLONİ ends its turn (`CliStepClient.command_most`), in seconds.
OVER_LONGEST = 60.0
# What a turn of a CLI's used (`_Watch.spent`), in the order `_cut` takes it.
SPENT = ("input_tokens", "output_tokens", "cached_input_tokens", "cache_creation_input_tokens")
# What a CLI working with its own tools still needs KOLONİ for.
# notify as an API model's Orchestrator has it, over the same call (`_run_call`): only where the
# project has somewhere to send it (`_lead_tools`), at its limits.
COLLABORATION_TOOLS = (
    "spawn_agent",
    "add_skill",
    "ask_user",
    "message_agent",
    "discuss",
    "read_backlog",
    "add_task",
    "change_task",
    "assess_task",
    "notify",
    "post_note",
    "read_notes",
    "remember",
    "recall",
)

# The web tiles that open a page: either gives a CLI its own page read.
PAGES = ("http_request", "read_page")

NATIVE_NEEDS_THE_TOOLS = (
    "The {role} role cannot work on {provider}: there the CLI uses its own tools, which "
    "write files and run commands, and this role is not allowed to do both. Give the role "
    "another model, or the write and command tools."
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


def server_asked(arguments: str) -> str:
    """start_server's (start_command's) arguments as run_command's: everything of KOLONİ's that
    looks at, records or limits a command that keeps running then does so with this one."""
    try:
        given = json.loads(arguments)
    except ValueError:
        given = None
    given = given if isinstance(given, dict) else {}
    asked = {"command": given.get("command"), "keep_running": True}
    # (with no folder named, run_command's own: the part of the project it works in)
    return json.dumps({**asked, "cwd": given["folder"]} if given.get("folder") else asked)


def _web_off(off: frozenset[str]) -> bool:
    """Whether web access is switched off on the Tools page (as `web_off_reason`)."""
    return bool(off & {"web_search", "http_request"})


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
        queued, and as running once it has it.
        Each start of the CLI goes by the Tools page as it is now: an agent sent on after its report
        still has the tools it began with."""
        still = self._now(ctx)
        ctx = replace(ctx, tools=tuple(tool for tool in ctx.tools if tool in still))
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

    def _some_closed(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether agents may not use every model of this agent's provider: which of its rows a
        CLI's own name for a model ("opus") means, KOLONİ cannot tell."""
        with self._factory() as session:
            provider = session.get(Provider, ctx.provider_id) if ctx.provider_id else None
            return provider is not None and (
                bool(provider.only_listed)
                or closed_to_agents(provider, ctx.model_name)
                or any(closed_to_agents(provider, one["name"]) for one in provider.models or [])
            )

    def _native_refused(self: "AgentRunner", ctx: Ctx) -> str | None:
        """Why this agent cannot work as a CLI with tools of its own here, before anything is made
        for it; None where it can. Refused: a chat with no folder; a role not allowed both to write
        files and to run commands, for a CLI that looks at files only by running commands (unless it
        is started read-only for the role). A CLI that asks over its own protocol has its requests
        answered one by one (`_approve`)."""
        who = ctx.provider or "this CLI"
        if ctx.root is None:  # (a plain chat runs its talker: `_steps`; never in no folder)
            return NATIVE_NEEDS_A_FOLDER.format(provider=who)
        # Natively such a CLI writes files and runs commands whatever it is offered (or,
        # asking first, can look at nothing without running them): only an agent that is
        # allowed both may work that way - or one it is started read-only for.
        if _needs_its_tools(ctx.model, ctx.tools) and not all(
            tool in ctx.tools for tool in NATIVE_NEEDS_TOOLS
        ):
            return NATIVE_NEEDS_THE_TOOLS.format(role=title_of(ctx.role), provider=who)
        return None

    async def _native_place(self: "AgentRunner", ctx: Ctx) -> tuple[str, str | None]:
        """Where a CLI with tools of its own works, one at a time (`_native_loop`), as (chat id,
        agent id or None): the working copy of the agent it changes files in (`_copy_owner`), made
        now, where it changes things there and its commands stay in it (`_sandboxed`); the chat's
        project (None) otherwise, also where the copy could not be made or the agent is refused
        (`_native_refused`). So Coders each work at once in a copy of their own. An agent with no
        write tool (`_only_looks`: a Reviewer, a Tester, a Researcher), or that changes nothing
        (`_changes_nothing`), gets a place of its own in the project, its agent id, and waits for
        nobody: what is found changed there is not put
        down to it, nor, while it may run commands, to another at work beside it (`_Watch.shared`).
        shortcut: an unsandboxed one (agy) in the chat's place can still write into a sandboxed
        one's copy beside it; give it the copies' places too if that is seen."""
        owner = self._copy_place(ctx)
        made = owner and await self._working_copy(ctx, owner) is not None
        return self._place_of(ctx, owner if made else None)

    def _copy_place(self: "AgentRunner", ctx: Ctx) -> str | None:
        """`_native_place`: the owner of the copy it would work in, had there been one made."""
        works = _sandboxed(ctx.model) and can_change_things(ctx.tools)
        return self._copy_owner(ctx) if works and not self._native_refused(ctx) else None

    @staticmethod
    def _place_of(ctx: Ctx, owner: str | None) -> tuple[str, str | None]:
        """`_native_place`, its copy (`owner`'s) there, or none for it (None)."""
        alone = _only_looks(ctx) or _changes_nothing(ctx)
        return ctx.cid, owner or (ctx.agent_id if alone else None)  # (its id: no copy's here)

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
        as its description, its instructions, its tools (its tiles within the turn's, `_caps`) as
        the CLI's own and, on Claude Code, its model where it runs on this agent's provider and that
        provider may run it. Nothing else of the role's or the user's goes. A role with no tools is
        not given (it would get every tool of the CLI); nor one that runs commands where this
        agent's own run was started without them; nor, on Claude Code, one with web tools that run
        was started without; nor, where this agent's own writes are withheld
        (it has no write tool), one that would change things (its Bash would write in that agent's
        folder, past any diff); nor one whose model there - its own, else this agent's - is closed
        to agents (`closed_to_agents`): each is opened as an agent of KOLONİ's. Each is put on
        `watch` with its tools as `approve` is asked of them, and `_approve` holds it to those.
        An empty dict where spawn_agent is not among the tools offered, or could not go a level
        deeper.
        shortcut: of two roles offered by one name (`inside_name`) only the first is; the other is
        opened as an agent of KOLONİ's only.
        shortcut: its sub-agents count toward no limit of the turn's (`spawn_max_agents`, a role's
        steps and tokens): they are this agent's turn; count them if that is seen to matter."""
        if "spawn_agent" not in {tool["function"]["name"] for tool in offered}:
            return {}
        given: dict[str, dict] = {}
        with self._factory() as session:
            if ctx.depth + 1 > app_settings(session).spawn_max_depth:
                return {}
            named = self._named(session, ctx.run_id)
            lead = session.get(Provider, ctx.provider_id) if ctx.provider_id else None
            caps = self._caps(ctx)
            for role in list_roles(session):
                name = inside_name(role.name)
                capped = [t for t in role.tools if t in caps]
                if copilot:
                    tools, held = copilot_tools(capped, withheld)
                else:
                    tools = held = claude_tools(capped, withheld)
                # (No tools would be every tool to its CLI: such a role is not offered. Nor one
                # that runs commands where its opener's run was started without them, nor, under an
                # opener that cannot write, one that would change things: its Bash would write in
                # the opener's folder, past any diff - it is opened as KOLONİ's, with its tiles.)
                if (
                    not role.inside_cli
                    or not tools
                    or name in given
                    or closed(role, named)
                    or ("run" in withheld and "run_command" in capped)
                    or not copilot  # (inside Copilot no role has any)
                    and (
                        ("search" in withheld and "web_search" in capped)
                        or ("fetch" in withheld and {*PAGES} & {*capped})
                    )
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
                if lead is not None and closed_to_agents(lead, model or ctx.model_name):
                    continue
                given[name] = {
                    "description": role.description or shown_name(role.name),
                    "prompt": role.instructions or role.description or role.name,
                    "tools": tools,
                    **({"model": model} if model else {}),
                }
                watch.roles[name] = (shown_name(role.name), held)
        return given

    def _git_closed(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether its CLI's own sandbox keeps `.git` closed to its shell: a native Codex below
        Full access (there it has no sandbox)."""
        codex = ctx.own_check and getattr(ctx.model, "command", "") == "codex"
        return codex and not self._full_access(ctx)

    def _codex_limits(
        self: "AgentRunner",
        ctx: Ctx,
        copy: "copies.Copy | None",
        offered: list[dict],
        off: frozenset[str],
    ) -> str:
        """What a Codex on its own check is told of KOLONİ's limits: at Full auto nothing of it is
        asked of KOLONİ before it acts. There, too, who commits (`codex_own.NO_COMMIT_*`)."""
        said = codex_own.limits(self.settings.runtime_root, self.settings.port, _web_off(off))
        if self._git_closed(ctx):
            if copy is not None and copy.branch:
                return f"{NO_COMMIT_ON_BRANCH}\n\n{said}"
            if copy is None and any(one["function"]["name"] == "git" for one in offered):
                return f"{NO_COMMIT_IN_PROJECT}\n\n{said}"
        return said

    def _copilot_commits(
        self: "AgentRunner", ctx: Ctx, copy: "copies.Copy | None", offered: list[dict]
    ) -> bool:
        """Whether a Copilot on its own check works in the project itself with KOLONİ's git tool:
        told to commit with it (`told.clis.COMMIT_IN_PROJECT`)."""
        return (
            ctx.own_check
            and getattr(ctx.model, "command", "") == "copilot"
            and copy is None
            and any(one["function"]["name"] == "git" for one in offered)
            and not self._full_access(ctx)  # (no check of its own there)
        )

    async def _native_work(
        self: "AgentRunner", ctx: Ctx, info: ModelInfo, hold: "_Hold"
    ) -> tuple[str, str | None]:
        """Run an agent that is a CLI working with its own tools for one turn: ("completed", None),
        or ("failed", why) where it cannot start. A CLI that asks KOLONİ for leave before
        a tool of its own acts (`asks`) is answered request by request, held to its role's limits
        (`_approve`); what it does without asking (what its own settings allow) is recorded, not
        held. One that only reads runs for every role. KOLONİ writes down what the CLI does (a look
        at its folder after each command and at the end), and runs the collaboration tools the CLI
        asks KOLONİ for (`_native_work_call`). Every CLI's client is given the app's Longest command
        plus `OVER_LONGEST` seconds as the most a command of its own may be at work (`command_most`;
        none where no Longest command is set), but only Codex holds its commands to it: one past it
        ends its turn, failed."""
        self._schema_reports.pop(ctx.agent_id, None)  # (one handed back before is not this run's)
        who = ctx.provider or "this CLI"
        # A CLI that asks KOLONİ for leave before a tool of its own acts can be held to
        # the role's limits; one that does not, cannot (`_native_refused`, before it got here).
        asks = bool(getattr(ctx.model, "asks", False))
        # A CLI that itself refuses whatever would change something has nothing to be
        # asked about: it runs for every role.
        reads = bool(getattr(ctx.model, "reads", False))
        ro = reads_only(ctx.model, ctx.tools)  # (started read-only)
        with self._factory() as session:
            project = self._project(session, ctx.cid)
            pass_env = project.pass_env if project else None
            findings = self._tells_findings(session, ctx)
        # The level its answer goes at, never the chat's own word (a woken answer's is Full auto).
        level = levels.FULL_ACCESS if self._full_access(ctx) else "full_auto"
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
        # held to KOLONİ's rules where they run (`_ws`: its line's copy). One with no
        # web tool of its own (Copilot) is given KOLONİ's, run as in a session (`_run_from_cli`);
        # every one KOLONİ's browser, its computer tools, its drawer of diagrams and `show`.
        bridged = (
            COLLABORATION_TOOLS
            + tuple(READ_TOOLS | WRITE_TOOLS if ro and collaborates else ())
            + ((*BROWSER, *COMPUTER, *DIAGRAM) if collaborates else ())
            + (WEB if collaborates and not getattr(ctx.model, "own_web", True) else ())
        )
        given = [tool for tool in told.tools if tool in bridged]
        show = collaborates and not ctx.answering  # (as a session's: `_session_loop`)
        self._wish_read(ctx)
        offered = self._offered(ctx, given, always=True, show=show)
        offered += self._servers_offered(ctx)
        ctx.arguments.update(arguments_of(offered))
        off, codex = self._off(), getattr(ctx.model, "command", "") == "codex"
        withheld = tuple(
            what
            for what, has in (
                # A role with no write tool starts without its own writes (Claude Code).
                ("write", any(tool in ctx.tools for tool in WRITE_TOOLS)),
                ("run", "run_command" in ctx.tools),
                # Its own web tools, by the role's web tiles as this turn has them: its search, and
                # what opens a page (neither with Read pages off on the Tools page).
                ("search", "web_search" in ctx.tools),
                ("fetch", "read_page" not in off and bool({*PAGES} & {*ctx.tools})),
                # The network, for its own commands (Codex's older sandbox: `codex_own.elevated`).
                ("net", not codex or bool({*WEB} & {*ctx.tools}) and not _web_off(off)),
                # Started read-only (Codex in its read-only sandbox, Copilot with view only).
                ("read_only", not ro),
                # Nor its own sub-agents (Claude Code's Agent) where the role opens none, or where
                # they would run on its model and that is closed to agents - its one that reads a
                # page stays. (agy's: refused by KOLONİ's hook.)
                ("spawn", "spawn_agent" in ctx.tools),
                ("agents", not self._closed_here(ctx)),
                *((own, False) for own in sorted(claude_off(off))),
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
        assert ctx.root is not None  # (`_native_refused` turned away one with no folder)
        # A CLI in a part (`ctx.part`) starts at the root all the same, told in
        # its instructions to work in the part (`project_map.told`); KOLONİ's run_command over
        # its bridge runs there. `root` is where each also judges and allows paths, not only its
        # cwd: none is measured with a part's folder as its cwd.
        # shortcut: Claude Code - its project settings and the folder it may read unasked would
        # move with the cwd (another part's reads asked); start it there once measured.
        # shortcut: Codex - thread/start's cwd is its sandbox's writable root, and
        # `codex_own.not_as_asked` judges against it; move both once measured.
        # shortcut: agy - its KOLONİ home and hooks are laid out from `root`; same.
        root = str(copy.root) if copy is not None else ctx.root
        if copy is not None and owner:
            # Each run of it is a new process: told at its start, every time.
            self._told_copy.discard(ctx.agent_id)
            # (Its own Read is not KOLONİ's: it reads what a copy left out only over the bridge.)
            reads = any(tool in bridged for tool in READ_TOOLS & set(told.tools) - self._off())
            told = replace(
                told, instructions=told.instructions + self._told_of_copy(ctx, owner, reads)
            )
        if codex and not ro:
            said = self._codex_limits(ctx, copy, offered, off)
            told = replace(told, instructions=f"{told.instructions}\n\n{said}")
        if self._copilot_commits(ctx, copy, offered):
            said = COMMIT_IN_PROJECT
            told = replace(told, instructions=f"{told.instructions}\n\n{said}")
        transcript = _Transcript(self, ctx, held=False)
        self._native_work_notes(ctx, transcript, who, collaborates)
        view, watch = await self._native_work_watch(ctx, root, copy, transcript)
        watch.koloni = frozenset(schema["function"]["name"] for schema in offered)

        async def call_tool(name: str, arguments: str) -> tuple:
            return await self._native_work_call(ctx, transcript, watch, view, hold, name, arguments)

        # Only an agent that cannot be asked counts as one nothing can be asked of - and
        # one that only reads has nothing to be asked about.
        counted = 0 if asks or reads else 1
        self._native[ctx.cid] = self._native.get(ctx.cid, 0) + counted
        self._watches.setdefault(ctx.cid, []).append(watch)
        self._begins_beside(ctx, watch)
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
            # Claude Code is told of its skills by `run_native`, which knows how it gives them.
            claude = isinstance(model, ClaudeNativeClient) and model.command == "claude"
            # Roles as sub-agents of its own - Claude Code's, and Copilot's.
            copilot = isinstance(model, CopilotNativeClient)
            inside = (
                self._inside_roles(ctx, offered, withheld, watch, copilot)
                if claude or copilot
                else {}
            )
            history = self._history(told, offered, skills=not claude)
            keeps, kept = self._session_taken(ctx, model, history)
            self._slow(ctx, arm=True)  # (its model is asked until its run ends)
            # shortcut: only Codex's loop (`_overdue`) ends a command of its own past this; Claude
            # Code's, Copilot's and agy's are not (not measured how each reports one at work).
            most = self.commands.longest(ctx.cid)  # (a command of its own, at work longest)
            model.command_most = None if most is None else most + OVER_LONGEST
            model.runtime = self.settings.runtime_root if codex else None
            usage = await model.run_native(
                info.model_id,
                history,
                offered,
                root,
                call_tool,
                transcript.on_text,
                partial(self._observe, ctx, transcript, watch),
                withheld=withheld,
                linked=own_links(copy) if copy else (),
                # (Not in a copy: what the copy's agent writes there goes straight in.)
                # shortcut: what Codex writes in them is not on record (no look covers
                # them, no diff, no revert); watch them as the project is if that matters.
                # Never a folder to read in only: in one it is given a CLI may write unasked
                # (Claude Code where the project's own settings allow it). Claude Code asks
                # KOLONİ to read outside its folders, and is let read there (`_approve`).
                # Nor one that holds a place KOLONİ never opens (KOLONİ's own runtime, with
                # its keys): in it only KOLONİ's own tools work, each path judged.
                # Nor one that holds a folder to read in only: it would be open there too.
                also=() if copy or ro else self._add_dirs(ctx),
                git_env=partial(copies.git_env, copy.root) if copy else None,
                pass_env=pass_env,
                planted=self._planted(ctx.run_id),
                skills={skill.name: skill.folder for skill in self._skills(ctx)},
                skills_told=self._skills_told(told, watch.koloni) if claude else "",
                on_live=partial(self._native_work_door, ctx, transcript),
                on_end=lambda end: setattr(watch, "end", end),
                # Its findings come back in their schema, not to be read out of its words.
                **({"report_schema": REPORT_SCHEMA} if _hands_back(ctx) and findings else {}),  # pyrefly: ignore[bad-argument-type]  # (its own keyword)
                **({"effort": effort} if effort else {}),  # pyrefly: ignore[bad-argument-type]  # (its own keyword)
                **({"inside": inside} if inside else {}),  # pyrefly: ignore[bad-argument-type]  # (its own keyword)
                **(  # pyrefly: ignore[bad-argument-type]  # (its own keyword)
                    {"unbridged": partial(self._skills_unbridged, ctx, history)}
                    if getattr(model, "command", "") == "agy"
                    else {}
                ),
                session=kept if kept and self._whole(kept) else None,
                keep=keeps,
                level=level,
            )
            usage = with_own_calls(usage)  # (Copilot's own model calls' spend, its turn's)
            self._heard(ctx)  # (the words sent to it are heard)
            self._slow_off(ctx)  # (what follows may wait for the user)
            left = usage.session
            ended = True
            stored = self._session_left(ctx, keeps, usage)
        except ModelUnavailable:
            self._settle_session(ctx)
            raise
        except asyncio.CancelledError:
            watch.stopped = self._cut_off_by(ctx)
            raise
        finally:
            self._slow_off(ctx)
            with contextlib.suppress(Exception):
                self._reached(ctx, ended or transcript.opened > before)
            if not ended:
                with contextlib.suppress(Exception):  # (it says what it spent as a turn ends)
                    self._cut(ctx, *(count_of(watch.spent.get(key)) for key in SPENT))
            self._forget_unkept(kept, left, stored)
            self._native[ctx.cid] -= counted
            self._end_live(ctx)
            self._last_looks.append(watch)  # (its looks still wait for Take in's writes)
            self._watches[ctx.cid].remove(watch)
            try:
                if asks:
                    with contextlib.suppress(Exception):
                        # (agy alone was seen to end its turn well with steps it says no word of.)
                        agy = getattr(model, "command", "") == "agy"
                        await self._settle_watch(ctx, watch, ended and agy)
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
            list_cost=getattr(usage, "list_cost", None),
        )
        self._ran_on(ctx, usage.model, getattr(usage, "picked_why", None))
        return "completed", None

    def _session_taken(
        self: "AgentRunner", ctx: Ctx, model: object, history: list[dict]
    ) -> tuple[bool, dict | None]:
        """Whether its CLI, run natively or as a session, keeps the session its run leaves, and the
        one it may go on in now, taken off the record (`_cli_session`). Neither in a discussion,
        whose history is the shared place's. `history`: what its run is sent, built before (the
        notes handed with it are then the run's); what such a session has and lacks of it is
        marked (`_session_marks`)."""
        self._session_marks(ctx, history)
        keeps = getattr(model, "resumes", False) and not ctx.discussion
        return keeps, self._cli_session(ctx) if keeps else None

    def _session_left(
        self: "AgentRunner", ctx: Ctx, keeps: bool, usage: SessionResult
    ) -> dict | None:
        """Put the session its run left on its agent's record, for its topic's next answer to go on
        in, and return it - only a run that ended: one that failed or was stopped leaves none."""
        self._window_said(ctx, getattr(usage, "context_window", None))
        if not (keeps and usage.session):
            return None
        stored = {**usage.session, **self._session_mark(ctx)}
        self._set_agent(ctx.cid, ctx.agent_id, cli_session=stored)
        return stored

    def _window_said(self: "AgentRunner", ctx: Ctx, window: int | None) -> None:
        """Keep on the agent's record the context window its CLI's session says it is held to
        (Copilot's), where the user said none of its model - not the catalogue's, which may be
        far larger (`_idle_after`): KOLONİ compacts the history against it once the session
        starts anew. Nothing where the CLI said no window."""
        if window:
            self._set_agent(ctx.cid, ctx.agent_id, context_window=ctx.context_window or window)

    def _forget_unkept(
        self: "AgentRunner", kept: dict | None, left: dict | None, stored: dict | None
    ) -> None:
        """Forget the CLI sessions no turn will go on in: the one the run was handed (`kept`) and
        the one it left (`left`), unless `stored` is that same session: in the same folder of its
        own, where it has one (`session_folder`), else of the same id and sign-in folder."""
        homes = self.settings.runtime_root / CLI_HOMES

        def same(one: dict, other: dict) -> bool:
            if folder := session_folder(one, homes):
                return folder == session_folder(other, homes)
            return (one.get("id"), one.get("home")) == (other.get("id"), other.get("home"))

        for one in (kept, left):
            if one and not (stored and same(one, stored)):
                with contextlib.suppress(Exception):
                    forget_session(one, self.settings.runtime_root)

    def _forget_other_topics(self: "AgentRunner", run: Run) -> None:
        """Forget the sessions with a folder of their own (`session_folder`: Copilot's,
        agy's, Claude Code's as a session) and Codex threads the chat's agents kept in its other
        topics (those folders or rollout files, and the agents' record of them) as a turn starts in
        this one: a session goes on only within its topic (`topics.previous_lead`), and none is left
        to pile up once the user moved on (New topic, or back in an older one). Not those of a topic
        with a trigger, nor of a topic a turn is at work or waits in: it may be taking one. Claude
        Code's Native ones stay (they are in its sign-in folder, gone with the chat). On the user's
        own sign-in the record alone is forgotten (`forget_session`)."""
        if run.topic_id is None:
            return
        homes = self.settings.runtime_root / CLI_HOMES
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
                    session_folder(agent.cli_session, homes)
                    or agent.cli_session.get("cli") == "codex"
                ):
                    gone.append(agent.cli_session)
                    agent.cli_session = None
            session.commit()
        for one in gone:
            forget_session(one, self.settings.runtime_root)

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
            # would give none anyway (nobody watching); fold it in if that confuses.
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
            # reading agent's step among them, whose document then is only its report.
            self._note(
                ctx,
                transcript,
                "koloni_tools",
                {},
                "denied",
                f"{who} cannot open sub-agents or write with KOLONİ's tools here: it is "
                "handed none of them (the Models page says why)",
            )

    async def _native_work_watch(
        self: "AgentRunner",
        ctx: Ctx,
        root: str,
        copy: copies.Copy | None,
        transcript: "_Transcript",
    ) -> tuple[ProjectView, "_Watch"]:
        """The folder as it stands before the CLI starts (`ProjectView`) and the `_Watch` of its
        work: the project's standing files, and the git state at the start of the run (kept once).
        In a working copy a second view of the project itself is kept too, so that what changes in
        the project meanwhile is on record as by a maker not known: a hand change beside a CLI that
        keeps to its copy, or what a command of one whose commands no sandbox holds writes there."""
        assert ctx.root is not None  # (as `_native_work` has it)
        # What the folder's files held before it started, so its changes can be seen.
        shared = self._shared_with(ctx)  # (from before it is read: they write meanwhile)
        view = await asyncio.to_thread(ProjectView, root)
        watch = _Watch(view, copy)
        watch.shared = shared
        watch.ctx, watch.transcript = ctx, transcript
        await self._there_read(ctx)
        await self._git_read(ctx.run_id, Path(ctx.folder))
        if copy is not None:
            # What changes in the project while it works is on record, as by a maker not known
            # (else a hand change beside a CLI that keeps to its copy would be on none). Looked
            # at while it works - after each command, one look over the project - for one whose
            # commands can write there too: native agy, Claude Code and Copilot, whose
            # commands no sandbox holds (a file tool of its own is refused a write outside -
            # `_approve`), and Codex, whose sandbox holds none at Full access nor one its review
            # let out of it.
            watch.project = await asyncio.to_thread(ProjectView, ctx.root)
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
    ) -> tuple:
        """What the CLI asks KOLONİ for, answered as (whether it succeeded, text) - of a tool of
        KOLONİ's with the picture it took, if any (`_result_images`): which sub-agent
        of its own calls KOLONİ next (`USED_INSIDE`); leave for a tool of its own (`approve`,
        answered by `_approve`); and any other call as one of KOLONİ's collaboration tools, run on
        the agent's record. While KOLONİ works for it the CLI does nothing of its own, so another
        agent with tools of its own may work. Only with such a result do KOLONİ's notes for the
        agent reach the CLI while it works (`_deliver`); the user's words may also be steered into
        its turn (`_native_work_door`). Raises OwnStop where KOLONİ's own guard stops the agent."""
        asks_open.claim()  # (first: a question or read its CLI lets go of is KOLONİ's to decide)
        if name == USED_INSIDE:  # (no tool: which sub-agent of its own calls KOLONİ next)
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
                said = await self._approve(ctx, transcript, watch, arguments)
                # (whether it still goes at Full access: `_control`'s `checked`)
                said["full_access"] = self._full_access(ctx)
                return True, json.dumps(said)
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
        parent = watch.koloni_under(name, arguments)
        told_after = name == "start_command"  # (its end: `LongCommandMixin`)
        if name in ("start_server", "start_command") and name in watch.koloni:
            name, arguments = "run_command", server_asked(arguments)
        request = ToolCallRequest(f"cli_{uuid.uuid4().hex[:16]}", name, arguments)
        ((call_id, _payload),) = self._record_calls(
            ctx, transcript.take(), [request], parent=parent
        )
        if told_after:
            self.commands.tells[call_id] = partial(self._long_command_on, ctx)
        try:
            # While KOLONİ works for it the CLI does nothing of its own: another
            # agent with tools of its own - a sub-agent it opens, say - may work.
            async with hold.away():
                status, output = await self._run_from_cli(ctx, call_id, request)
        finally:
            self.commands.tells.pop(call_id, None)
            async with watch.looking:
                await asyncio.to_thread(view.changes)  # taken in, not reported
        # The only way anything reaches it while it works: with the result of a
        # tool it asked KOLONİ for. If it asks for none, it is handed nothing - and
        # is not told either that a fact it was given no longer stands.
        notes = (
            self._deliver(ctx)
            + self._no_longer_given(ctx)
            + self._heard_later.pop(ctx.agent_id, [])  # (KOLONİ's word to it: `_word_to`)
        )
        return status == "succeeded", "\n\n".join([output, *notes]), self._result_images(call_id)

    def _servers_offered(self: "AgentRunner", ctx: Ctx) -> list[dict]:
        """start_server (Codex, agy: start_command too), with the tools that read and stop what it
        started (`_serving_call`): of a native CLI that may run commands (not started read-only),
        the Orchestrator's at its own work in the project itself, and a sub-agent's, where a server
        ends with its work (`CommandRunner.end_with`)."""
        if (
            (not ctx.depth and self._works_in(ctx) is not None)
            or getattr(ctx.model, "reads", False)
            or reads_only(ctx.model, ctx.tools)
            or not getattr(ctx.model, "collaborates", True)
            or self._serving_not(ctx) is not None
            or "run_command" in self._off()
        ):
            return []
        longer = not ctx.depth and self._long_command_offered(ctx)
        told_after = [START_COMMAND_SCHEMA] if longer else []
        return [START_SERVER_SCHEMA, *told_after, COMMAND_OUTPUT_SCHEMA, STOP_COMMAND_SCHEMA]

    def _native_work_door(
        self: "AgentRunner", ctx: Ctx, transcript: "_Transcript", door: Steer | None
    ) -> None:
        """Called as the CLI's live door opens or closes (`on_live`): with a door the agent can be
        steered, words sent into its running turn, and a word whose delivery is still unknown at the
        turn's end (`app.llm.delivery`) is put on its record (`_steer_unknown`); with None the door
        is dropped."""
        if door is None:
            self._doors.pop(ctx.agent_id, None)
            self._on_way.pop(ctx.agent_id, None)  # (not shown taken by now: read later, as any)
            return

        async def steer(text: str) -> Delivery:
            sent = await door(text)
            sent.then(lambda outcome: self._steer_unknown(ctx, transcript, text, outcome))
            return sent

        self._doors[ctx.agent_id] = steer
        self._notes_now(ctx)  # (one left as its CLI started: unread, so not in what it was sent)

    def _steer_unknown(
        self: "AgentRunner", ctx: Ctx, transcript: "_Transcript", text: str, outcome: str
    ) -> None:
        """Put on the agent's last message that a word steered into its turn may not have been read,
        where its delivery came out unknown; nothing for any other outcome, nor for agents' notes:
        those are read later then (`_steer_notes`) - nor for the user's answer, which its question's
        result brings too."""
        words = text.removeprefix(f"{STEERED}\n\n")
        told_too = (OWN_STEERED, NOTES_STEERED, ANSWER_STEERED)
        if outcome == UNKNOWN and not words.startswith(told_too):
            said = STEER_UNKNOWN.format(name=title_of(ctx.name or ctx.role), words=words)
            # (on its last message: at its turn's end a new one would be an empty bubble)
            self._note(ctx, transcript, "steer", {}, "failed", said, transcript.said())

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
                shared=watch.shared,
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
        """A path a CLI working with its own tools names outside the project: None where its own
        check decides on it, or why not, for the CLI - KOLONİ's own places alone, as at Full
        access."""
        also = self._also_in(ctx, write=name in WRITE_TOOLS)
        try:  # (what Full auto never opens but KOLONİ's own - `never`'s `wide`)
            Workspace(ctx.folder, also=also, wide=True).resolve(str(opened(str(target), wide=True)))
        except Outside as exc:
            if why := self._kolonis_record(named, exc.folder):
                said = f"error: {why}"
                self._note(ctx, transcript, name, {"path": named}, "failed", said, parent=under)
                return why
        except (WorkspaceError, OSError) as exc:
            self._note(
                ctx, transcript, name, {"path": named}, "failed", f"error: {exc}", parent=under
            )
            return str(exc)
        return None
