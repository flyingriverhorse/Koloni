"""How an agent opens sub-agents (`SpawnMixin`): spawn_agent and its checks - no card asks first
(the owner, 22 Dec 2026): what it runs on is on record and told -, a sub-agent's whole run
(`_run_child`), those
KOLONİ opens beside (leads, a group, ways, a branch's next step), going on with an agent of
an earlier turn, and what the opener is told of how it ended (ways: `best_way_mixin`)."""

import asyncio
import contextlib
import os
import re
import tempfile
from collections.abc import Callable, Coroutine
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from sqlalchemy import func, literal_column, select

from app import git
from app import memory as kept
from app.agent import asks_open, best_way, findings_marked, lead_questions
from app.agent.cards import _in_its_chat, _needs_its_tools, _then, _writes_by_command
from app.agent.chain import chain_of
from app.agent.ctx import Ctx, _through_stops
from app.agent.git_tool_mixin import NOT_IN_TIME
from app.agent.model_gate import carried, for_agent, listed_as, on_list
from app.agent.open_here_mixin import OpenHereMixin
from app.agent.summary import (
    _SLASH,
    _agent_named,
    _carried,
    _hand_on,
    _lines_written_out,
    _path_in_text,
    _reported_as,
)
from app.agent.take_in_mixin import NO_PLACE_WHY
from app.agent.waiting import new_branch_said
from app.agent.words import (
    MAX_WHY,
    NOT_WORK,
    PAID_SWITCH,
    PAID_TOLD,
    STOPPED_BY,
    TURN_ANSWERED,
)
from app.api.usage import over_limit, past_its_limit
from app.checked import ledger
from app.db.models import (
    Agent,
    Conversation,
    Provider,
    Role,
    now,
)
from app.db.settings_models import app_settings
from app.llm import not_on_plan
from app.llm.model_client import EFFORTS, ModelClient, ModelUnavailable, ToolCallRequest
from app.llm.providers import (
    TIERS,
    NotListed,
    allowed,
    list_providers,
    per_token,
    stand_in,
)
from app.teams import handoff
from app.teams.roles import (
    closed,
    effective_tools,
    find_role,
    named_role,
    shown_name,
    title_of,
)
from app.teams.team import (
    ClosedToAgents,
    Entry,
    Would,
    cannot_pick,
    choose,
    is_named,
    not_listed,
    outside_rule,
    quoted,
    settled,
    tier_for,
    tier_of,
    tier_range,
    would_run,
)
from app.teams.team import find as find_entry
from app.todo import topics
from app.toolbox.tools import NOT_A_MODEL, WRITE_TOOLS, ToolError, job_name
from app.workspace import project_map

if TYPE_CHECKING:
    from app.agent import AgentRunner

CLI_TEMP = _path_in_text(tempfile.gettempdir(), _SLASH + r"koloni-cli-[A-Za-z0-9_]+")


# The project's specs, plans and knowledge, after its path: said in full, for a copy of it may not
# hold them. To one that works in the project itself too: its full path opens there as well.
_NOT_ITS_PLANS = rf"(?!{_SLASH}\.koloni{_SLASH}(?:specs|plans|knowledge)(?![\w.-]))"


# One of them by a relative path (`.koloni/plans/a.md`, `./` before it): no longer path's tail, and
# not the full stop after it.
_ITS_PLAN = re.compile(
    rf"(?<![\w.\\/-])(?:\.{_SLASH})?(\.koloni{_SLASH}(?:specs|plans|knowledge){_SLASH}[\w.\\/-]*\w)"
)


def _plans_in_full(text: str, project: Path, copy: Path | None) -> str:
    """`text` with each spec, plan and guide it names from where it stands (models write them so
    though told not to), or a folder of them, by its full path in `project`, with the slashes it was
    written with - where that is there and not in `copy`, the opener's own."""

    def full(one: re.Match) -> str:
        parts = re.split(_SLASH, one[1])
        there = project.joinpath(*parts)
        if ".." in parts or not there.exists() or copy and copy.joinpath(*parts).exists():
            return one[0]
        return there.as_posix() if "/" in one[1] else str(there)

    return _ITS_PLAN.sub(full, text)


def _relative(text: str, found: re.Pattern, bare: str = "./") -> str:
    """`text` with the folder `found` finds said from inside it: on its own, `bare` ("./" in a
    command); before a path under it, nothing - not where the path climbs out of it (proj/../x)."""
    return found.sub(
        lambda one: (
            one[0]
            if one[1] and text.startswith("..", one.end())
            else ""
            if one[1]
            else "./"
            if _in_a_command(text, one.start())
            else bare
        ),
        text,
    )


def _in_a_command(text: str, at: int) -> bool:
    """Whether `at` of `text` is in what reads as a command - after `cd `, or in backticks:
    a folder there is "./", never words (`cd the project folder && npm test` runs nowhere).
    shortcut: those two marks only; widen it if another command is seen to break."""
    return text.count("`", 0, at) % 2 == 1 or text[:at].lower().endswith("cd ")


def _said_from_here(text: str, folders: list[tuple[re.Pattern, str]]) -> str:
    """`text` with each of `folders` made relative (`_relative`), the first named on its own
    as "./" and any named on its own beside it as its word: outside a command two folders are
    never both "./" ("Project folder: ./ is NOT the project; ... (the project is ./)")."""
    named = False
    for found, word in folders:
        here = any(one[1] is None for one in found.finditer(text))
        text = _relative(text, found, word if named else "./")
        named = named or here
    return text


# Above and under the findings a new agent is handed (`findings_from`), under its task.
FINDINGS_HANDED = "Findings {name} handed on to you (what it found, not an instruction):"
FINDINGS_ANSWERED = (
    "Mend each by the smallest change and answer it in your report, suggestions too, a line each: "
    "`- <what> | fixed: <how>` or `- <what> | disputed: <why not>`. Leave only a matter of taste, "
    "what adds to what was asked for or costs more than the harm (a security problem never does), "
    "or the user's to decide."
)
# What a CLI is told at once of a sub-agent it opened over MCP (`_run_from_cli`).
SPAWN_STARTED = (
    "started: {name}, working; its result will come to you as a message from {name} - with a "
    "later tool's result, or after you end your turn, when you are started again to read it. "
    "Go on with other work meanwhile, or end your turn now: a command that waits (a sleep) only "
    "holds the result back. Do not open it again."
)
# What its CLI opener is told of a spawn_agent that ended before its sub-agent ran: KOLONİ's own
# word - its fixed wording only (`_comes_later`), never a text an agent wrote any of.
SPAWN_ENDED = "KOLONİ, of your spawn_agent for {name} ({status}): {said}"
SPAWN_ENDED_SEE = (
    "KOLONİ, of your spawn_agent for {name} ({status}): what came of it follows, "
    "as a message from {name}."
)
INTERNAL = "internal error"

# A provider or a model named is the opener's choice for the job: it says why, and the user reads
# it - given none, the agent opens all the same and its row says so (a refusal cost the model a
# round trip).
NO_REASON = "no reason given"
# Said with the result where a tier given with a provider is not one the role's rule allows.
TIER_NOT_ITS = "Tier {tier} is not allowed for the {role} role: the role's own was looked for."
# What the opener of a sub-agent is told last where it gave a tier and no model of it could
# be had.
TIER_FOUND_NOTHING = (
    "tier {tier} changed nothing: no model of that tier may be picked for this role now, so "
    "it ran where it would without one."
)
# ...and where it named none and gave no tier, though the user gave the role's tier to a model.
NO_TIER_MODEL = (
    "No {tier} model may be picked for this role now, so it ran on {where}: name one of your list "
    "if the job needs another."
)
# Said where the model its opener chose itself is on a provider past the user's limit.
PASSED_OVER = "{provider} is {over}, so it was opened on {to} instead."
# Said with the result where the level asked for a sub-agent was above what its role may
# be given (`capped_effort`), or was not sent at all.
EFFORT_LOWERED = "effort {asked} was lowered to {given}: the most the {role} role may be given"
WITHOUT_SAY = " without the user's say"
EFFORT_UNSENT = "effort {asked}: its model takes no levels: none is sent."
# Auto (a role with no start level) never turns thinking off: Off is the user's to set.
EFFORT_NO_OFF = (
    "effort off: only the user sets Off for the {role} role; none was sent, so its "
    "model's own level ran."
)
# On the sub-agent's record (`Agent.effort_note`): the level its opener picked, and why.
EFFORT_PICKED = "Thinking {level}, picked by the {opener}{why}."
SHOWN_LEVEL = {"xhigh": "XHigh"}  # (the others: capitalised, as the app shows them)
# Auto's most where the user set none.
AUTO_MOST = "high"
# Auto's level where the opener gives none (seen live: Copilot and Codex openers gave none),
# under the role's most as any pick is (`capped_effort`).
AUTO_START = "medium"
# ...and for a role that checks (`Role.kind`): measured 29 Dec 2026, a Tester on gpt-6-luna at
# Medium stopped with at most 1 of 8 cases done, 9 runs of 9; at High it did 3 to 8 of them.
# Sending no level is no answer: the CLI then uses the user's own setting or the model's
# default (luna: medium).
AUTO_START_CHECK = "high"


def capped_effort(asked: str | None, role: Role) -> str | None:
    """The level a sub-agent that asked for `asked` gets: never above the most the user gave its
    role. With no most: never above the role's own (start) level - a higher one costs more,
    and is the user's to give - and with no start either (Auto), High. Auto never picks Off
    itself: only where the user's most is Off (no thinking, their choice). None: none asked,
    or Off asked under Auto."""
    if not asked:
        return None
    top = role.max_effort or role.effort or AUTO_MOST
    given = asked if EFFORTS.index(asked) <= EFFORTS.index(top) else top
    return None if given == "off" and role.effort is None and top != "off" else given


def _spawn_args(args: dict) -> tuple[Any, Any, Any, Any, Any, Any, Any]:
    """spawn_agent's provider, model, why, findings_from, tier, effort and user_named, "" (and a
    blank why) read as left out. ToolError: one not a string or blank, or not among its values."""
    # Empty counts as left out: models often send "" for what they do not use.
    picked, picked_model = args.get("provider") or None, args.get("model") or None
    why = args.get("why") or None
    if isinstance(why, str) and not why.strip():
        why = None  # only spaces: no reason was given
    source = args.get("findings_from") or None
    for key, value in (
        ("provider", picked),
        ("model", picked_model),
        ("why", why),
        ("findings_from", source),
    ):
        if value is not None and (not isinstance(value, str) or not value.strip()):
            raise ToolError(f"argument {key} must be a string")
    tier = args.get("tier") or None
    if tier is not None and tier not in TIERS:
        raise ToolError(f"tier is one of: {', '.join(TIERS)}")
    asked = args.get("effort") or None
    if asked is not None and asked not in EFFORTS:
        raise ToolError(f"effort is one of: {', '.join(EFFORTS)}")
    users = args.get("user_named") or None
    if users not in (None, "model", "provider"):
        raise ToolError("user_named is one of: model, provider")
    return picked, picked_model, why, source, tier, asked, users


def _untiered(role: Role | None, tier: Any) -> str | None:
    """`_spawn_one`: why `role` may not be given `tier` - its rule; None: it may."""
    untiered = None  # (why the role is given no tier: its rule)
    if role is not None:
        try:
            if tier is not None and role.provider_id:
                raise ValueError(
                    f"the {title_of(role.name)} role runs on its own model, which "
                    "the user set: leave tier out"
                )
            tier_for(role, tier)
        except ValueError as exc:
            untiered = str(exc)
    return untiered


def _first_for(session, role: Role, would: Would) -> list[Entry]:
    """The entries a model named alone is looked for in, in order: the role's own providers, then
    those that can be had now, a plan before one paid per token; else the user's order."""
    own = {role.provider_id, *(one["provider_id"] for one in role.models or [])}

    def after(entry: Entry) -> tuple[bool, ...]:
        return (
            entry.provider_id not in own,
            entry.name in would.cannot_pick or entry.name in would.past_limit,
            entry.name in would.down,
            per_token(session.get_one(Provider, entry.provider_id)),
        )

    return sorted(would.pick_from, key=after)


def _past_limit(
    session, role: Role, conversation, tools: list[str], provider: Provider, model: str | None
) -> tuple[Would, str] | None:
    """Where an agent runs whose opener chose a model past its provider's limit, as one picked by
    tier does (`would_run`), and those words; None: it is under it, or nothing else can be had."""
    if not (over := over_limit(session, provider)):
        return None
    its = tier_of(provider, model)
    would = would_run(
        session,
        role,
        conversation,
        tools=tools,
        tier=its if its in tier_range(role) and not role.models else None,
        sub=True,
    )
    if would.source not in ("tier", "role") or would.refused or over_limit(session, would.provider):
        return None
    to = " · ".join(filter(None, (shown_name(would.provider.name), would.model_id)))
    said = PASSED_OVER.format(provider=shown_name(provider.name), over=over, to=to)
    return replace(would, moved=None), said


def _tier_had_none(session, would: Would) -> bool:
    """Whether the tier a role runs on with none given had no model to pick, though the user gave
    it to one (a list with no tiers at all lost nothing)."""
    return (
        would.tier is not None
        and would.source in ("conversation", "default")
        and any(
            m.get("tier") == would.tier for p in list_providers(session) for m in p.models or []
        )
    )


def _refused_there(session, picked: Any, model: Any) -> str | None:
    """Why a model an opener named is not in its list, where its CLI refused it as not on the
    account (`not_on_plan`): the row's own reason, not that there is no such model."""
    for one in list_providers(session):
        if not (one.for_agents and model and (picked is None or is_named(one, picked))):
            continue
        if not_on_plan.off_said(one, model) and (why := not_listed(one, model)):
            return why.to_agent
    return None


def _agents_pick(
    session,
    role: Role | None,
    would: Would,
    picked: Any,
    picked_model: Any,
    provider: Provider,
    model_name: str | None,
    chosen: bool,
    not_to_be_had: str | None,
) -> tuple[Provider, str | None, bool, str | None]:
    """`_spawn_one`: the provider and model the opener picked, held to the guide - or why it
    may not have them (`not_to_be_had`); what it had where it picked nothing new."""
    named = picked_model.strip() if picked_model else None
    # Naming what the role would get anyway is no choice at all: it passes
    # whatever may be picked for the role, and no reason is asked for it.
    if picked is not None and not (
        is_named(provider, picked)
        and (named or provider.default_model or stand_in(provider)) == model_name
    ):
        # Checked against the guide as it is now - the same entries it was shown,
        # less what its role does not let be picked.
        try:
            entry, entry_model = choose(would.pick_from, picked, named)
        except ValueError as exc:
            exc = _refused_there(session, picked, named) or exc
            not_to_be_had = str(exc)
            if role is not None and role.pick_from is not None:
                # A provider the tool lists is not there for this role: said why.
                not_to_be_had = f"for the {title_of(role.name)} role: {exc}"
        else:
            if (entry.provider_id, entry_model) != (provider.id, model_name):
                provider = session.get_one(Provider, entry.provider_id)
                model_name, chosen = entry_model, True
    return provider, model_name, chosen, not_to_be_had


FOLDER_SKIPPED = (
    "\n\nThe task names the part {part}: pass it as folder next time, so the "
    "agent works in that part."
)

# Whose Stop a halted agent ends "cancelled" by (`_run_child`), as `stop_agent` words them.
WHO_STOPS = ("the user", "the Orchestrator")

# Seen live: a Reviewer opened beside the Coders read the project, where their work was not yet -
# once refused; but a finished one's branch is there to read (G41, live: refused a Reviewer of a
# finished way's branch while the other worked on). The fact, in the check's task: no refusal.
CHECK_BESIDE = (
    "KOLONİ: {names} - still at work, each in a place of its own: that work is not in the project "
    "files you read. A finished agent's work that waits on its card is in its branch's worktree: "
    "read its files under .koloni/worktrees/ - or in the project once taken in."
)

# Seen live (30 Dec 2026): two Codex luna Coders took the empty folder for a fault, and one ended
# with nothing done. The fact, in the task of one that may write.
NO_FILES = "KOLONİ: The project has no files yet: you make the first ones."


def _no_files(root: Path) -> bool:
    """Whether a folder holds no file, git's and KOLONİ's own aside; False where it is not known (a
    part of it that cannot be read)."""
    unread: list[OSError] = []
    for _folder, folders, files in os.walk(root, onerror=unread.append):
        if set(files) - {".git"}:  # (a worktree's is a file)
            return False
        folders[:] = [name for name in folders if name not in (".git", ".koloni")]
    return not unread


def _looked_after(session, runs: list[str], agent: Agent) -> str:
    """What is said of the last agent of these turns opened after `agent` by the same one, in its
    role, on the same step (or both on none), whose report said what it found: "Tester 2, opened
    after Tester, found nothing"; "" where there is none. (Seen live: a new Tester looks again, more
    often than the first is asked to. Two at once are said too: whoever reads it judges.)"""
    same = session.scalars(
        select(Agent)
        .where(
            Agent.run_id.in_({*runs, agent.run_id}),
            Agent.role_name == agent.role_name,
            Agent.step.is_not_distinct_from(agent.step),
            # (An Orchestrator is an agent of its own in each answer of a chain.)
            Agent.depth == 1
            if agent.depth == 1
            else Agent.parent_agent_id == agent.parent_agent_id,
        )
        .order_by(Agent.created_at, literal_column("agents.rowid"))
    ).all()
    later = [one for one in same[same.index(agent) + 1 :] if one.findings is not None]
    if not later:
        return ""
    found = len(later[-1].findings) or "nothing"
    return f"{later[-1].name}, opened after {agent.name}, found {found}"


class SpawnMixin(OpenHereMixin):
    async def _run_child(self: "AgentRunner", ctx: Ctx) -> tuple[str, str | None]:
        """A sub-agent's whole life, on its own model. Its failure is a result for its
        parent, not the end of the turn; only Stop (a cancellation) passes through."""
        try:
            self._agent_moved(ctx, arm=True)  # (its own clock, from its work's start)
            self._still_allowed(ctx)
            if ctx.agent_id in self._on_branch:
                # Its branch made - or opened again: what it reads is its earlier work there, not
                # the project (`_branch_again`) - before its first step, or why it is not (git
                # holds none here: it works in the project itself, as its opener hears).
                await self._working_copy(ctx, ctx.agent_id)
            info = await self._model_of(ctx).info()
            if ctx.agent_id in self._took:
                self._took[ctx.agent_id] = info.efforts or ()
            # A turn on a message: a name its CLI reported itself is what ran, and
            # neither "not reported" nor the name KOLONİ asked for is put over it. A name
            # nobody reported is brought up to date: the server may serve another model now.
            kept = ctx.in_turn and (ctx.agent_id in self._reported or info.model_id in NOT_A_MODEL)
            if not kept:
                self._set_agent(
                    ctx.cid, ctx.agent_id, model_id=info.model_id, model_from=info.model_from
                )
            return await self._loop(ctx, info)
        except NotListed as exc:
            with self._factory() as session:
                provider = session.get(Provider, ctx.provider_id or "")
                off = provider and not_on_plan.off_said(provider, ctx.model_name)
            if off:  # (refused to an agent opened beside it, before this one began: `_moved_on`)
                self._failed[ctx.agent_id] = (off, "other", None, True)
                return "failed", off
            # The record tells the user what to change; another agent is told only that
            # it cannot be had.
            self._for_agents[ctx.agent_id] = exc.to_agent
            return "failed", str(exc)
        except ModelUnavailable as exc:
            return ("cancelled" if self._halted_by_stop(ctx) else "failed"), self._why(ctx, exc)
        except Exception as exc:
            # Its calls are closed, and so is any sub-agent it leaves behind at work.
            self._settle_session(ctx)
            return "failed", f"internal error: {exc!r}"

    def _halted_by_stop(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether a Stop of the user's or the Orchestrator's halted it - its own, or the agent
        it works for's: it ends Stopped ("cancelled"), as that agent's own Stop leaves it, never
        Failed (G33) - on KOLONİ's loop (`_run_child`), a CLI session's (`_Transcript._begin`)."""
        stops = tuple(STOPPED_BY.format(who=who) for who in WHO_STOPS)
        return ctx.agent_id in self._halted and self._halt_why.get(ctx.agent_id) in stops

    # --- sub-agents ----------------------------------------------------------

    async def _run_from_cli(
        self: "AgentRunner", ctx: Ctx, call_id: str, request: ToolCallRequest
    ) -> tuple[str, str]:
        """A call a CLI made over MCP (`_cli_call`). One its CLI no longer waits for - given up
        on (MCP's notifications/cancelled: `ToolServer`), its session over (its tool server
        closes with the call open), or Stop - is closed "interrupted" with what hangs on it, as
        Stop closes it: in a turn that completes no Stop comes (seen 20 Nov, Codex as the
        Orchestrator: its run_command and message_agent stayed "running") - an agent that hangs on
        it too (`_cut_with_call`: 22 Dec, one in line stayed "queued" for good). Not a
        question or a read's card, which stays the user's (`asks_open`); meanwhile it only reads."""
        if (refused := asks_open.refused(self, ctx, call_id, request.name)) is not None:
            return "denied", refused
        if request.name in asks_open.HELD:  # (in an answer or a discussion: closed if let go)
            return await asks_open.held(self, ctx, call_id, request)
        try:
            return await self._cli_call(ctx, call_id, request)
        except asyncio.CancelledError:
            with contextlib.suppress(Exception):
                self._interrupt_open_calls(ctx.run_id, ctx.cid, ctx.agent_id, only={call_id})
            with contextlib.suppress(Exception):
                self._at_work_again(ctx)
            with contextlib.suppress(Exception):  # (the agent it was opening, or going on with)
                with self._factory() as session:
                    opened = session.scalar(select(Agent.id).where(Agent.tool_call_id == call_id))
                if opened is not None:
                    await self._cut_with_call(ctx, opened)
            raise

    def _at_work_again(self: "AgentRunner", ctx: Ctx) -> None:
        """`_run_from_cli`: an agent whose wait in a call its CLI gave up on (`_handing_over`,
        `_users_word`, a file another agent holds) is at work again - "waiting" or "blocked" no
        more - its CLI goes on; not while the turn is being stopped, nor while it waits for
        anything else.
        shortcut: without the place it gave up for the wait (`_step_aside`), which it takes at
        its next wait's end (`_settle`): meanwhile the turn may have one more at work than the
        chat's setting. Take one here, without waiting, if that is seen to matter.
        shortcut: one given up on while it stood in line for its place again (`_settle`) stays
        "queued" until its next change - another call of it may stand there still; tell them
        apart if that is seen."""
        task = self._tasks.get(ctx.run_id)
        if (task is not None and task.cancelling()) or self._waits(ctx.agent_id):
            return
        with self._factory() as session:
            waiting = session.get_one(Agent, ctx.agent_id).status in ("waiting", "blocked")
        if waiting:
            self._set_agent(ctx.cid, ctx.agent_id, status="running")

    async def _stopped_in_copy(
        self: "AgentRunner", child: Ctx, look: Callable[[], None] = lambda: None
    ) -> None:
        """Stop - the turn's, Stop everything's, its budget's - while an agent works on a branch of
        its own: what it changed is committed there and its branch waits on its card, as where it
        stops unfinished by itself (`_into_project`; one holding a secret given in the turn is
        deleted instead: `_secret_branch_gone`); said in the chat, since its opener is stopped too.
        Nothing of it reaches the project unasked (a copy on no branch - none since K3b-2 but a
        way's - is kept whole: `_into_project`). Not a
        way's or a job's: the turn's end keeps those (`_end_runs`, `_lead_taken`). Not as the
        app closes: its copy is kept on disk then (`_drop_copy`) - but a branch that waits for the
        Orchestrator's take_in, committed and on its card. The turn's end waits for it before its
        copies go (`_saved`), however many Stops come meanwhile. `look`: called just before the
        worktree is put away, which it leaves with the agent where it raises."""
        copy = self._copies.get(child.agent_id)
        owner = self._ctxs.get(child.agent_id, child)
        if copy is None or self._closing and not (copy.branch and self._held_for_lead(owner, copy)):
            return
        with contextlib.suppress(Exception):  # (kept as a kept copy there: `_into_project`)
            ended = "interrupted" if self._closing else "cancelled"
            self._left_said(child, await self._into_project(owner, copy, ended, look))

    async def _through_any_stop(self: "AgentRunner", run_id: str, work: Coroutine) -> Any:
        """`work`, which saves what a Stop would lose, run to its end whatever Stops
        come - the turn's end waits for it before its copies go (`_saved`). Its result."""
        saving = asyncio.ensure_future(work)
        self._saving.setdefault(run_id, set()).add(saving)
        return await asyncio.shield(saving)

    async def _saved(self: "AgentRunner", run_id: str) -> tuple[list[tuple], bool]:
        """The turn's copies' work being saved on a Stop (`_stopped_in_copy`), waited for
        before the turn's end deletes its copies (`_release_run`, `_forget_turn`) - a second
        Stop, which has no guard, neither cuts it nor leaves the worktree to go under its
        commit. First the sub-agents CLI openers did not wait for are stopped - the
        Orchestrator's are already (`_loop_end`); a failed sub-opener's are not - and waited
        for: their own saving begins as they end. Returns them, for `_stopped_later`, and
        whether a Stop came meanwhile, for the turn to end as stopped."""
        ending = self._cancel_later(run_id)
        stopped = False
        for task in [one[3] for one in ending]:
            stopped = await _through_stops(task) or stopped
        for saving in self._saving.pop(run_id, ()):
            stopped = await _through_stops(saving) or stopped
        return ending, stopped

    async def _spawn(self: "AgentRunner", ctx: Ctx, call_id: str, args: dict) -> tuple[str, str]:
        """Open a sub-agent, wait for it, and return its report as the tool result."""
        return await self._spawn_one(ctx, call_id, args)

    async def _spawn_where(
        self: "AgentRunner", ctx: Ctx, args: dict
    ) -> tuple[Any, str | None, Any]:
        """`_spawn_one`'s folder (and the part it names) and on_branch, checked."""
        # The part it works in, by the map as it is now; left out, its opener's.
        folder, part = args.get("folder") or None, ctx.part
        if folder is not None:
            if not isinstance(folder, str):
                raise ToolError("argument folder must be a string")
            try:
                part = await asyncio.to_thread(project_map.part_of, ctx.folder, folder)
            except ValueError as exc:
                raise ToolError(str(exc)) from None
        # The git branch of its own its line works on, by a short name.
        on_branch = args.get("on_branch") or None
        # (An agent on a branch, named or not: git is looked at again if it did not answer yet -
        # with none named, once a turn.)
        if not ctx.depth and (on_branch or ctx.run_id not in self._git_still_slow):
            await self._git_look_again(ctx)
        if on_branch is not None:
            if not isinstance(on_branch, str):
                raise ToolError("argument on_branch must be a string")
            # (With folder too: its branch holds the whole project, its commands run in the part.)
            if refused := self._no_branch_here(ctx):
                raise ToolError(refused)
            if self._git_unread(ctx.run_id):
                raise ToolError(NOT_IN_TIME.format(what="a branch: leave on_branch out"))
            try:
                on_branch = git.branch_name(on_branch)
            except ValueError as exc:
                raise ToolError(str(exc)) from None
        return folder, part, on_branch

    async def _spawn_one(  # noqa: C901
        self: "AgentRunner", ctx: Ctx, call_id: str, args: dict
    ) -> tuple[str, str]:
        """Open a sub-agent, wait for it, and return its report as the tool result."""
        wanted, task = args.get("role"), args.get("task")
        if not isinstance(wanted, str) or not wanted.strip():
            raise ToolError("missing required argument: role")
        # (Named wrong, no agent is opened.)
        handed_files = self._named_files(ctx, args.get("attachments"))
        picked, picked_model, why, source, tier, asked, users = _spawn_args(args)
        named_model = bool(picked or picked_model)
        gave_tier = tier is not None
        # (`why` stays the opener's: the on_branch check once rebound it to None.)
        folder, part, on_branch = await self._spawn_where(ctx, args)
        chosen, not_to_be_had, shut, unmoved, fell = False, None, None, "", None
        with self._factory() as session:
            role = named_role(session, wanted)
            conversation = session.get_one(Conversation, ctx.cid)
            named = self._named(session, ctx.run_id)
            untiered = _untiered(role, tier)
            if untiered and named_model and role is not None:
                # (The role's rule is on tiers: its own is taken there, and a role with a model
                # of its own has none - the provider or model named instead of it holds.)
                if not picked_model and not role.provider_id:
                    unmoved = "\n\n" + TIER_NOT_ITS.format(tier=tier, role=title_of(role.name))
                    tier = tier_for(role)
                untiered = None
            early = (
                self._not_in_yet(session, ctx) if role is not None and role.kind == "check" else []
            )
            known = self._roles_to_open(session, ctx)
            if role is not None:
                shut = closed(role, named) or untiered
            # The sub-agent's own model (its role's choice, else the tier, else the
            # conversation's), and what may be picked for it instead: what the table of who
            # uses what shows - for this turn, and for the tools this opener leaves it.
            would = would_run(
                session,
                role,
                conversation,
                tools=effective_tools(role.tools, self._caps(ctx)) if role else None,
                tier=None if shut or named_model else tier,
                sub=True,
            )
            provider, model_name = would.provider, would.model_id
            if named_model and role is not None:
                try:
                    picked, picked_model, taken = settled(
                        _first_for(session, role, would),
                        picked,
                        picked_model and picked_model.strip(),
                        tier,
                    )
                except ValueError as exc:
                    refusal = _refused_there(session, None, picked_model.strip())
                    raise ToolError(refusal or str(exc)) from None
                unmoved += f"\n\n{taken}" if taken else ""
                tier = None
            provider, model_name, chosen, not_to_be_had = _agents_pick(
                session,
                role,
                would,
                picked,
                picked_model,
                provider,
                model_name,
                chosen,
                not_to_be_had,
            )
            if chosen and role is not None:
                # A model named is held to the role's tier rule as a tier is.
                shut = shut or outside_rule(role, provider, model_name)
            took = None
            # (The user's word holds also where the role runs on what they named already.)
            whose = users or (named_model and "own")
            if chosen and whose == "own" and not shut and role is not None:
                tools = effective_tools(role.tools, self._caps(ctx))
                if went := _past_limit(session, role, conversation, tools, provider, model_name):
                    would, fell = went
                    provider, model_name, chosen = would.provider, would.model_id, False
                    unmoved += f"\n\n{fell}"
            if tier is not None and would.source != "tier":
                # Said with the result: the opener is not left to think it was heeded.
                unmoved += "\n\n" + TIER_FOUND_NOTHING.format(tier=tier)
            if not_to_be_had is None:
                # The role's own model (as the table of who uses what says it) or the
                # agent's pick: no sub-agent is opened, and nobody is asked, for a model
                # its provider may not run.
                refused = not_listed(provider, model_name) if chosen else would.refused
                model_name, refused, took = for_agent(
                    would, role, provider, model_name, tier, refused
                )
                not_to_be_had = refused.to_agent if refused else None
                if tier is None and not named_model and _tier_had_none(session, would):
                    # (Its own is closed to agents: another of its provider's, by its name.)
                    its = "default provider" if would.source == "default" else "chat"
                    open_one = model_name if would.model_id is None else None
                    where = f"{open_one}, open to agents" if open_one else f"the {its}'s model"
                    unmoved += "\n\n" + NO_TIER_MODEL.format(tier=would.tier, where=where)
                    fell = None if would.moved else f"no {would.tier} model to pick: {where}"
                if isinstance(refused, ClosedToAgents) and role is not None:
                    self._closed_said.setdefault(ctx.run_id, {})[role.name] = str(refused)
            # Whatever it came from - the role's own model, the agent's pick, or the
            # conversation's where no model of the tier had room - none opens past its
            # provider's limit.
            not_to_be_had = not_to_be_had or past_its_limit(session, provider)
            model = _in_its_chat(ctx, self.providers.client(provider, model_name))
        if role is None:
            # Seen live: the Orchestrator opened "Coder 2", an agent's name, and found message_agent
            # only after a bare "unknown role".
            with self._factory() as session:
                agent = _agent_named(session, ctx.run_id, wanted)
                if agent is not None:
                    raise ToolError(
                        f"{agent.name} is an agent of this turn, not a role: "
                        "message_agent reaches it"
                    )
            raise ToolError(f"unknown role: {wanted}. Available roles: {known}")
        if shut:
            raise ToolError(f"{shut}. Available roles: {known}")
        if tier is not None and len(why or "") > MAX_WHY:
            raise ToolError(f"why has at most {MAX_WHY} characters: one sentence")
        if not isinstance(task, str) or not task.strip():
            raise ToolError(
                "task is required: write everything the sub-agent needs to know, "
                "it sees nothing else"
            )
        task, handed = _lines_written_out(task.strip()), None
        task = self._task_paths(ctx, task)
        if early:
            task += "\n\n" + CHECK_BESIDE.format(names=" and ".join(early))
        writes = ctx.root and WRITE_TOOLS & set(effective_tools(role.tools, self._caps(ctx)))
        # (no thread: agents opened in one reply are to open in its order; the first file ends it)
        if writes and _no_files(self._ws(ctx).root):
            task += f"\n\n{NO_FILES}"
        # Opened without folder for a task that names a part (once: a whole copy's root
        # install): said with its report - the opener chooses the part, not KOLONİ.
        skipped = project_map.named(self._map_now(ctx), task, part) if folder is None else None
        if source is not None:
            handed, task, later = self._findings_handed(ctx, source, role, task)
            unmoved += later
        effort = capped_effort(asked, role)
        # Under Auto (no start level) an opener that gives no level gets KOLONİ's own.
        auto = not asked and role.effort is None
        if auto:
            effort = capped_effort(AUTO_START_CHECK if role.kind == "check" else AUTO_START, role)
        # Why the tier's model is not its first one, said after the opener's why.
        moved = _then((would.moved if not chosen else None) or "", took) or fell
        said = kept.one_line(why) if why else ""
        said = _then(said, moved)[:MAX_WHY] if moved else said
        best_way.held(self, ctx, role, args)
        child, paid = self._propose(
            ctx,
            call_id,
            role,
            task,
            provider,
            model_name,
            model,
            chosen,
            not_to_be_had,
            why=said,
            effort=effort,
            tiered=gave_tier or named_model or bool(asked) or moved is not None,
            tier=tier,
            job=job_name(args.get("job")),
        )
        self._on_step(ctx, child, args, opened=True)
        if asked and effort:  # (the opener's pick, and its reason, after what its record says)
            self._effort_note(
                child,
                EFFORT_PICKED.format(
                    level=SHOWN_LEVEL.get(effort, effort.capitalize()),
                    opener=title_of(ctx.role),
                    why=f": “{kept.one_line(why)[:MAX_WHY]}”" if why else "",
                ),
            )
        elif auto and effort:  # (said at its first step, with what is really sent: `_effort_sent`)
            self._auto_effort.add(child.agent_id)
        if folder is not None:
            child = self._ctxs[child.agent_id] = replace(child, part=part)
        # shortcut: a CLI that works in the project itself (`only_in_project`) gets no copy,
        # so no branch, unsaid; refuse on_branch for it here if that is ever used.
        # (A Reviewer looks at the work where it is: no branch of its own, named or not.)
        on_branch = None if child.agent_id in self._review_commands else on_branch
        if on_branch and not self._takes_in(child.run_id):
            self._on_branch[child.agent_id] = on_branch
        elif on_branch or self._gets_branch(child):  # (step 6: every agent it opens is on one)
            self._branch_unasked(child, on_branch)  # (a named one refused: one of its own)
        child = best_way.joins(self, ctx, child, args)  # (a way of the user's /best)
        self._hand_files(ctx, handed_files, child.agent_id)
        if handed:
            self._channel(ctx, handed[0], child.agent_id, "findings", handed[1])
        if asked:
            self._took[child.agent_id] = None
        if whose:
            self._named_there[child.agent_id] = whose
        try:
            await self._start_with_others(call_id)
            await self._bring(ctx, call_id, child, args.get("bring"))
            status, result = await self._see_through(ctx, child)
        finally:
            takes = self._took.pop(child.agent_id, None)
            self._named_there.pop(child.agent_id, None)
        unmoved = self._said_with_result(
            child,
            role,
            unmoved + self._paid_told(child, provider, paid) + self._left_behind(child),
            status=status,
            asked=asked,
            takes=takes,
            effort=effort,
            skipped=skipped,
        )
        return status, result + unmoved

    def _task_paths(self: "AgentRunner", ctx: Ctx, task: str) -> str:
        """`_spawn_one`'s task with the paths in it said from where the sub-agent works."""
        if ctx.root is not None:
            # The project's path in a task once led one working in the recipe's copy to ask
            # "path mismatch, which is the real project?": its working folder is said one way,
            # and the project beside it in words - never as a path to work in.
            copy = self._copy_of(ctx)  # (its own copy, theirs too)
            folders = ([(_path_in_text(str(copy.root)), "./")] if copy is not None else []) + [
                (_path_in_text(ctx.root, _NOT_ITS_PLANS), "the project folder")
            ]
            if getattr(ctx.model, "native", False) or getattr(ctx.model, "session", False):
                # A CLI opener runs in a temp folder of its own and writes that into its
                # tasks: as a path relative to wherever the sub-agent works - the project's
                # own path would lead one working in a copy out of it.
                # shortcut: the temp folder as Python names it - not its 8.3 short name nor
                # one reached by a link - and only in a spawn task, not a message or a
                # discussion's topic; widen it if another spelling is seen there.
                folders.append((CLI_TEMP, "the caller's own temp folder"))
            task = _said_from_here(task, folders)
            task = self._plans_said(ctx, task)
        return task

    def _plans_said(self: "AgentRunner", ctx: Ctx, text: str) -> str:
        """`text` of `ctx` to another agent - a task, a message - with the project's specs, plans
        and knowledge by full paths: that one's copy may not hold them (`_plans_in_full`)."""
        if ctx.root is None:
            return text
        copy = self._copy_of(ctx)
        return _plans_in_full(text, Path(ctx.root), copy.root if copy is not None else None)

    def _findings_handed(
        self: "AgentRunner", ctx: Ctx, source: str, role: Role, task: str
    ) -> tuple[tuple[str, str], str, str]:
        """`_spawn_one`'s findings_from: the agent's id and the findings it hands on, checked, the
        task with them under it, and what its opener is told of a later look (`_looked_after`)."""
        with self._factory() as session:
            # (of an answer a report woke, the earlier answers' of its message too: newest first)
            chain = chain_of(session, ctx.run_id)
            found = next(
                (one for run in reversed(chain) if (one := _agent_named(session, run, source))),
                None,
            ) or _reported_as(
                session, ctx, chain, source
            )  # (a report it was given after your Stop)
            if found is None:
                raise ToolError(f"findings_from: no agent of this turn is named {source[:60]}")
            later = _looked_after(session, chain, found)
            if not found.findings:
                # (Once a Tester opened findings_from the Debugger that fixed its tests.)
                raise ToolError(
                    f"findings_from: {found.name} has no findings to hand on"
                    f"{later and f' ({later})'} - open "
                    f"{role.name} again without findings_from, and say in its task what "
                    f"{found.name} did"
                )
            handed = found.id, _carried(found.findings, role.name)
            if not handed[1]:
                raise ToolError(
                    f"findings_from: {found.name} has no findings for {role.name} or for no "
                    f"role to hand on - open {role.name} again without findings_from"
                )
            later = later and f"{later}: check that each of these still stands."
            above = f"{FINDINGS_HANDED.format(name=found.name)}\n{later and f'{later}\n'}"
            task += f"\n\n{above}{handed[1]}\n\n{FINDINGS_ANSWERED}"
            told = later and f"\n\n{found.name}'s findings were handed on. {later}"
        return handed, task, told

    def _said_with_result(
        self: "AgentRunner",
        child: Ctx,
        role: Role,
        unmoved: str,
        *,
        status: str,
        asked: str | None,
        takes: tuple[str, ...] | None,
        effort: str | None,
        skipped: str | None,
    ) -> str:
        """`_spawn_one`'s words under the sub-agent's result: `unmoved`, with what more is
        said there."""
        # Said with the result where it matters: a level its model never takes, or one lowered.
        if asked and takes == ():
            unmoved += "\n\n" + EFFORT_UNSENT.format(asked=asked)
        elif asked and effort is None:  # (only Off under Auto: `capped_effort`)
            unmoved += "\n\n" + EFFORT_NO_OFF.format(role=role.name)
        elif asked and effort != asked:
            unmoved += (
                "\n\n"
                + EFFORT_LOWERED.format(
                    asked=asked,
                    given=effort,
                    role=role.name,
                )
                + ("" if role.max_effort else WITHOUT_SAY)
                + "."
            )
        if skipped:
            unmoved += FOLDER_SKIPPED.format(part=quoted(skipped))
        return unmoved

    async def _go_on(
        self: "AgentRunner",
        ctx: Ctx,
        call_id: str,
        earlier: topics.Earlier,
        body: str,
        args: dict,
    ) -> tuple[str, str]:
        """Go on with an agent that ended in an earlier turn of the topic: open a new agent of that
        name in this turn, which starts with what the earlier one did and said, give it the message,
        and return its report. This is opening an agent, and goes the way `_spawn` goes from here
        (`_propose`, `_see_through`): the same limits, no card. What it may do is what its role may
        do now, within the turn's tools (`_caps`); where it runs is where the earlier one ran only
        if this agent could give it that model today, and otherwise where its role runs now.
        ToolError, among them: its role is gone, or shut to this turn - a stop last time is no
        refusal."""
        with self._factory() as session:
            role = find_role(session, earlier.role)
            if role is None:
                raise ToolError(
                    f"{earlier.name} cannot be gone on with: its role, {earlier.role}, no longer "
                    "exists - it will not come back: open a sub-agent in a role that exists with "
                    "spawn_agent and tell it what it needs to know."
                )
            conversation = session.get_one(Conversation, ctx.cid)
            # Going on with an agent opens one: the same door as spawn_agent's.
            shut = closed(role, self._named(session, ctx.run_id))
            if shut:
                raise ToolError(f"{earlier.name} cannot be gone on with: {shut}")
            past = session.get_one(Agent, earlier.agent_id)  # (the agent gone on with)
            # On the tier it was opened on, as a fresh agent of its role given that tier.
            tools = effective_tools(role.tools, self._caps(ctx))
            would, tier = carried(session, role, conversation, past, tools)
            provider, model_name, chosen = would.provider, would.model_id, False
            before = self._ran_on_before(
                session,
                ctx,
                earlier,
                role,
                provider,
                would.pick_from,
            )
            if before is not None and before != (provider.id, model_name):
                provider, model_name = session.get_one(Provider, before[0]), before[1]
                chosen = True
            refused = not_listed(provider, model_name) if chosen else would.refused
            model_name, refused, _took = for_agent(would, role, provider, model_name, tier, refused)
            if isinstance(refused, ClosedToAgents):  # (the user's, at the end)
                self._closed_said.setdefault(ctx.run_id, {})[role.name] = str(refused)
            not_to_be_had = (refused.to_agent if refused else None) or past_its_limit(
                session, provider
            )
            model = _in_its_chat(ctx, self.providers.client(provider, model_name))
            # The level it had, as its role lets it be given now.
            had = past.effort
            body += findings_marked.found_before(session, ctx.cid, earlier.name)
        child, paid = self._propose(
            ctx,
            call_id,
            role,
            body,
            provider,
            model_name,
            model,
            chosen,
            not_to_be_had,
            earlier=earlier,
            effort=capped_effort(had, role),
        )
        self._on_step(ctx, child, args, opened=True)
        ran: list[bool] = []
        self._goes_on_branch(child, earlier.agent_id)  # (on its branch, or a new one)
        try:
            if let := self._may_bring.get(earlier.agent_id):
                if child.agent_id in self._copies:
                    self._may_bring[child.agent_id] = let.copy()
                else:
                    await self._bring(ctx, call_id, child, list(let), let)
            # (A spawn call too, of a reply's several: opened, it says so - else its siblings
            # would wait until this one's work is over, `_opened_with`.)
            await self._start_with_others(call_id)
            best_way.goes_on(self, child, earlier.agent_id)
            status, result = await self._see_through(ctx, child, started=lambda: ran.append(True))
        finally:
            if not ran:  # (stopped before it started: no copy, so no branch, for it)
                for held in (self._on_branch, self._left_on):
                    held.pop(child.agent_id, None)
        said = self._paid_told(child, provider, paid) + self._left_behind(child)
        return status, result + said

    def _ran_on_before(
        self: "AgentRunner",
        session,
        ctx: Ctx,
        earlier: topics.Earlier,
        role: Role,
        today: Provider,
        may_pick: list[Entry],
    ) -> tuple[str, str | None] | None:
        """The provider (its id) and model an earlier agent ran on, when the agent going on with
        it could give a sub-agent that model today; None when its role's choice of today is what
        it gets. A model other than its role's own is an agent's pick, here as in `spawn_agent`:
        it has to be in the team guide as that stands now and among what its role lets be picked
        (`may_pick`), within the role's tier rule, its provider has to be allowed to run it, and
        a CLI working with tools of its own has to be able to work here. The earlier agent is
        known by its provider's name, which is all that is on record (a rename on the Models page
        takes the records along, `_rename`): one whose record names no provider now is not found,
        and one that took its name is taken for it."""
        if not earlier.provider:
            return None
        same = earlier.provider.casefold() in (
            today.name.casefold(),
            shown_name(today.name).casefold(),
        )
        if same and not earlier.chosen:
            return None
        entry = find_entry(may_pick, earlier.provider)
        if entry is None:
            return None
        try:  # (the name as listed, also where its CLI reported a longer one: `listed_as`)
            named = listed_as(entry, earlier.model, earlier.model_from)
            entry, model_name = choose([entry], entry.name, named)
            provider = session.get_one(Provider, entry.provider_id)
            allowed(provider, model_name)
        except (ValueError, NotListed):
            return None
        # Outside the role's tier rule now, or off the user's list for agents - with no model
        # named, the CLI's own default: where its role runs today, on the tier it was opened on.
        if outside_rule(role, provider, model_name) or not on_list(provider, model_name):
            return None
        model = _in_its_chat(ctx, self.providers.client(provider, model_name))
        tools = effective_tools(role.tools, self._caps(ctx))
        if cannot_pick(_needs_its_tools(model, tools), provider.name, tools, role.name):
            return None
        return provider.id, model_name

    def _propose(
        self: "AgentRunner",
        ctx: Ctx,
        call_id: str,
        role: Role,
        task: str,
        provider: Provider,
        model_name: str | None,
        model: ModelClient,
        chosen: bool,
        not_to_be_had: str | None,
        earlier: topics.Earlier | None = None,
        why: str = "",
        effort: str | None = None,
        tiered: bool = False,
        tier: str | None = None,
        job: str | None = None,
    ) -> tuple[Ctx, str | None]:
        """The last checks between an agent and a sub-agent it asks for, then the sub-agent on
        record, `queued` until it has its place - no card asks first (the owner, 22 Dec 2026).
        Returns it, and PAID_SWITCH's fact where it runs on a provider paid per token that its
        role's first model is not on (`Agent.paid`, on its record too; its opener is told it:
        `_paid_told`), else None.
        `earlier`: it goes on from that agent of an earlier turn, and passes every check here like
        any other. `why`: the opener's reason for a model of its own choosing - `NO_REASON` on
        record where it gave none (a go-on needs none).
        `tier`: the one its opener gave the job (PAID_SWITCH's first model is that tier's).
        ToolError, among them: the turn answered already, a limit. Nothing here waits (no await):
        two asked for at once cannot both be the last a limit allows."""
        # (once: Reviewer 4 opened after the last answer - not by one that outlives it)
        if ctx.run_id in self._answered and not self._lives_on(ctx.agent_id):
            raise ToolError(TURN_ANSWERED)
        with self._factory() as session:
            conversation = session.get_one(Conversation, ctx.cid)
            own = app_settings(session)
            max_depth, max_agents = own.spawn_max_depth, own.spawn_max_agents
            opened = self._opened_this_turn(session, ctx.run_id)
            caps = self._caps(ctx)
            tools = effective_tools(role.tools, caps)
            # PAID_SWITCH: KOLONİ's move of it, or its opener's pick, onto a provider paid per
            # token - a fact on its record and told, nobody asked.
            paid = self._paid_for(session, ctx, role, conversation, provider, tools, tier)
        self._propose_within(ctx, role, tools, max_depth, opened, max_agents, not_to_be_had)
        # (By the same rule as the table of who uses what says a pick cannot be had now.)
        cannot = chosen and cannot_pick(
            _needs_its_tools(model, tools), provider.name, tools, role.name
        )
        if cannot:
            raise ToolError(cannot)
        if chosen and earlier is None:
            # Last, for a pick that could be had: the user reads the reason in its window.
            why = why or NO_REASON
            if len(why) > MAX_WHY:
                raise ToolError(f"why has at most {MAX_WHY} characters: one sentence")
        child = self._open_agent(
            ctx.run_id,
            ctx.cid,
            ctx.root,
            ctx.agent_id,
            role.name,
            tools,
            task,
            ctx.depth + 1,
            status="queued",
            instructions=role.instructions or role.description,
            parent_role=ctx.role,
            call_id=call_id,
            provider_name=provider.name,
            model=model,
            model_name=model_name,
            chosen=chosen,
            provider_id=provider.id,
            continues=(earlier.agent_id, earlier.name) if earlier else None,
            # What was no choice has no reason, whatever was said. A tier the opener gave
            # the job is its choice within the user's rule (`tiered`): kept.
            # PAID_SWITCH's words first, so MAX_WHY never cuts them.
            chosen_why=(why or None) if (chosen or tiered) and earlier is None else None,
            effort=effort,
            paid=paid,
            job=job,
        )
        self._channel(ctx, ctx.agent_id, child.agent_id, "task", task)
        if self._looks_in_place(role):  # (a built-in Reviewer: where the work is, `_copy_owner`)
            # shortcut: kept in memory - a living Reviewer woken after KOLONİ restarts gets a
            # copy of its own at its first command, as any agent; keep it on the agent if met.
            self._review_commands.add(child.agent_id)
        return child, paid

    def _opened_this_turn(self: "AgentRunner", session, run_id: str) -> int:
        """The sub-agents a turn's limit (`spawn_max_agents`, where set) counts. (One declined on
        its card before 0.2.1 is of an earlier turn: a restart ended every turn it could be
        in.)"""
        return (
            session.scalar(
                select(func.count())
                .select_from(Agent)
                .where(Agent.run_id == run_id, Agent.depth > 0)
            )
            or 0
        )

    def _propose_within(
        self: "AgentRunner",
        ctx: Ctx,
        role: Role,
        tools: list[str],
        max_depth: int,
        opened: int,
        max_agents: int | None,
        not_to_be_had: str | None,
    ) -> None:
        """`_propose`'s limits: how deep, how many, with what tools - and what cannot be had."""
        if ctx.depth + 1 > max_depth:
            raise ToolError(
                f"depth limit reached: sub-agents may be at most {max_depth} level(s) below "
                "the Orchestrator. Do this part yourself."
            )
        if max_agents is not None and opened >= max_agents:
            raise ToolError(
                f"limit of {max_agents} sub-agents per turn reached. Do the rest yourself."
            )
        if not set(tools) - NOT_WORK:
            raise ToolError(
                f"the {title_of(role.name)} role would have no tools here: none of its tools are "
                "had in this turn (a chat with no folder, a plan's turn)"
            )
        if not_to_be_had:
            raise ToolError(not_to_be_had)

    async def _see_through(
        self: "AgentRunner",
        ctx: Ctx,
        child: Ctx,
        started: Callable[[], None] | None = None,
    ) -> tuple[str, str]:
        """A sub-agent's way from its record: its work, and its report as the result of the call
        that opened it. `started`: called once it may start (a go-on keeps its branch only then).
        A CLI's call over MCP (`_run_from_cli`) is answered before that - "started" once it may
        start - and its opener goes on: it keeps its place
        and is not `waiting`. Not where both are CLIs working with tools of their own in one
        place (`_native_place`: its copy is made now, and one that could not be made is the
        chat's): one such agent works at a time there, so its opener waits for the result - the
        Orchestrator till a question of its line comes (`lead_questions.one_place`).
        shortcut: a native sub-agent of such a sub-agent that is in the chat's place waits
        for the native opener that went on to step away, and that opener's next KOLONİ call
        then for it; answer the opener at once only where nothing under it can need its place.
        shortcut: a CLI opener working with tools of its own, beside a sub-agent of KOLONİ's
        loop in its working copy, writes there unasked: a file the sub-agent holds can change
        under it (said to the holder: `_changed_under`); KOLONİ's own write tools are refused
        it (`HELD_BELOW`). Hold such an opener's own writes too if that is seen."""
        told = await self._see_through_told(ctx, child)
        if told is not None:
            self._went_on.add(child.agent_id)
        if started is not None:
            started()
        await self._place_then_told(child, told)
        async with (
            self._kept_if_cut(ctx, child.agent_id) as came,
            contextlib.nullcontext() if told is not None else self._handing_over(ctx),
        ):
            # Until it is back its opener goes nowhere: a file the opener holds is not
            # one the sub-agent's work may come to hang on, by whatever way round. (An
            # opener that goes on is refused a file its sub-agent holds: `_claim`.)
            self.claims.awaiting(ctx.agent_id, child.agent_id)
            let_go = lead_questions.waits_on(self, ctx, child.agent_id, told is None)
            try:
                child, status, error, moved = await self._until_it_runs(ctx, child)
                report = self._last_text(child.agent_id, final_only=status == "completed")
                # (Only those are told the format, `FINDINGS_PROMPT`.)
                found = self._found(child, report) if status == "completed" else None
                # Its opener hears back when what it changed is in the project, or is
                # known not to be: the user may be asked first.
                # Its reads before its first write, counted once it is over -
                # None on a CLI whose reads KOLONİ does not see (`handoff.READS_SEEN`).
                # shortcut: counted here only, at a spawned sub-agent's end; an orphaned
                # agent's stays None - count it in `_set_agent` if that is missed.
                with self._factory() as session:
                    reads = (
                        handoff.rediscovery(session, child.agent_id)
                        if handoff.counted_on(child.model)
                        else None
                    )
                left_out = await self._take_in(
                    child,
                    status,
                    lambda: self._set_agent(
                        ctx.cid,
                        child.agent_id,
                        status=status,
                        error=error,
                        report=report or None,
                        findings=found,
                        ended_at=now(),
                        rediscovery=reads,
                    ),
                )
                looked = moved
            except asyncio.CancelledError:
                # (A way of the user's /best cancelled before it was measured: its
                # round's order is still said, without it.)
                self._way_cut(ctx, child)
                raise
            finally:
                self.claims.returned(ctx.agent_id, child.agent_id)
                let_go()
            came.append(
                self._see_through_said(ctx, child, status, error, report, found, left_out, looked)
            )
        return came[0]

    def _see_through_said(
        self: "AgentRunner",
        ctx: Ctx,
        child: Ctx,
        status: str,
        error: str | None,
        report: str,
        found: list[dict] | None,
        left_out: str | None,
        looked: str,
    ) -> tuple[str, str]:
        """`_see_through`'s result, once its work is over: what the call that opened it says."""
        # (A way of the user's /best: KOLONİ's measure - the last, its order.)
        looked += best_way.after(self, child, status == "completed")
        counted = self._sign_of(child.agent_id)
        if counted and error and counted.split(": ", 1)[1] in error:
            counted = ""  # (its stop says it already)
        # What it did, beside what it says it did.
        # shortcut: a spawn's and a go-on's result only; a reply message_agent gets from an agent
        # still at work has none - add it there if replies are seen to claim what was not done.
        with self._factory() as session:
            seen, by_command = handoff.counted_on(child.model), _writes_by_command(child)
            did = ledger.did(session, child.agent_id, seen, by_command)
            beside = ledger.did_beside(session, child.agent_id, by_command)
        if said := [one for one in (did, beside) if one]:  # (apart from the report's own words)
            counted += "\n\n" + "\n".join(said)
        self._did[child.agent_id] = did  # (and as data for a note left for it: `_comes_later`)
        if status == "completed":
            before = self._said_unchanged(ctx, child, left_out)
            return self._see_through_finished(
                ctx, child, before, report, counted, left_out, found, looked, did
            )
        return self._see_through_failed(ctx, child, error, report, counted, left_out, looked, did)

    async def _place_then_told(
        self: "AgentRunner", child: Ctx, told: asyncio.Future | None
    ) -> None:
        """`_see_through`'s start: an agent on a branch has its place - its worktree, or, git
        holding none, the project itself - before its opener hears it began (`told`, with that
        fact: one in the project is waited for, `_outlives`; and where it runs on a provider paid
        per token, that: before it spends, not with its result - `_paid_told`). A new branch is
        told so too (`new_branch_said`)."""
        named, made = self._on_branch.get(child.agent_id, ""), None
        if named:
            made = await self._working_copy(child, child.agent_id)
        left = best_way.no_round(self, child, self._bring_said(child))
        self._unsaid[child.agent_id] = left
        if told is not None and not told.done():
            here = self._no_place_told(child, child, keep=True)
            with self._factory() as session:
                paid = session.get_one(Agent, child.agent_id).paid
                here = here or new_branch_said(session, child.cid, named, made)
                step = self._step_said(session, child)
            said = PAID_TOLD.format(name=child.name, said=paid).strip() if paid else ""
            told.set_result(
                " ".join(
                    filter(None, [SPAWN_STARTED.format(name=child.name), step, here, left, said])
                )
            )

    def _paid_told(self: "AgentRunner", child: Ctx, opened_on: Provider, paid: str | None) -> str:
        """What a sub-agent's opener is told with its result of a provider paid per token it was
        opened on (`PAID_TOLD`): "" where it opened on none, where its opener heard it when told it
        began (`_place_then_told`, `_cli_call`), or where it moved since - its move's words say
        where it runs now (`_moved_on`)."""
        if not paid or child.agent_id in self._heard_started:
            return ""
        with self._factory() as session:
            now_on = session.get_one(Agent, child.agent_id).provider_name
        return PAID_TOLD.format(name=child.name, said=paid) if now_on == opened_on.name else ""

    def _said_unchanged(self: "AgentRunner", ctx: Ctx, child: Ctx, left_out: str | None) -> str:
        """A sub-agent whose role writes that finished with no file changed on
        record (`ledger.changed_nothing`), nothing of it left out either, is marked so on its card,
        and its report goes to its opener after KOLONİ's word of it (`ledger.NO_CHANGE`), returned
        ("": none). A role that only reads is never marked. One that worked in the project itself,
        git holding no branch for it, left nothing out: what it is told besides is only where it
        worked."""
        if not WRITE_TOOLS & set(child.tools):
            return ""
        with self._factory() as session:
            copy = session.get_one(Agent, child.agent_id).copy or {}
            in_project = copy.get("state") in ("no_branch", *NO_PLACE_WHY)
            if left_out and not in_project or not ledger.changed_nothing(session, child.agent_id):
                return ""
        self._set_agent(ctx.cid, child.agent_id, changed_nothing=True)
        return f"{ledger.NO_CHANGE}\n\n"

    async def _see_through_told(self: "AgentRunner", ctx: Ctx, child: Ctx) -> asyncio.Future | None:
        """`_see_through`: the answer a CLI's call over MCP waits for (`_run_from_cli`) where
        its opener goes on - None where it waits for the result."""
        told = None
        if self._opening:
            with self._factory() as session:
                call = (
                    session.scalar(select(Agent.tool_call_id).where(Agent.id == child.agent_id))
                    or ""
                )
            told = self._opening.get(call)
            if (
                told is not None
                and getattr(ctx.model, "native", False)
                and getattr(child.model, "native", False)
                and (await self._native_place(child) == await self._native_place(ctx))
            ):
                # One such CLI works there at a time (`_native_loop`'s lock): its opener waits -
                # the Orchestrator's own call let go by a question too (`lead_questions.one_place`).
                if ctx.depth or call not in self._one_place:
                    told = None
                else:
                    self._one_place[call] = True
        return told

    def _see_through_finished(
        self: "AgentRunner",
        ctx: Ctx,
        child: Ctx,
        before: str,
        report: str,
        counted: str,
        left_out: str | None,
        found: list[dict] | None,
        looked: str,
        did: str | None,
    ) -> tuple[str, str]:
        """`_see_through`'s result for a sub-agent that finished: its report, to its opener, between
        what KOLONİ says `before` it and after it."""
        after = counted + (f"\n\n{left_out}" if left_out else "")
        before += "" if report else "(it ended without a report)"
        said = before + report + after
        added = (before, after)
        self._channel(ctx, child.agent_id, ctx.agent_id, "report", said, did, added, found)
        on = _hand_on(found) + self._numbered(ctx, child.agent_id, found)
        return "succeeded", f"{child.name} finished.\n\n{said}{on}{looked}"

    def _see_through_failed(
        self: "AgentRunner",
        ctx: Ctx,
        child: Ctx,
        error: str | None,
        report: str,
        counted: str,
        left_out: str | None,
        looked: str,
        did: str | None,
    ) -> tuple[str, str]:
        """`_see_through`'s result for a sub-agent that did not finish: why, to its opener."""
        # A halt (`_halt`: a Stop of it with its helpers) is no failure: no try-again advice.
        halted = child.agent_id in self._halted
        before = f"{child.name} failed: {self._told(child.agent_id, error)}"
        if report:
            before += "\n\nWhat it said last:\n"
        after = counted + (f"\n\n{left_out}" if left_out else "")
        after += ("" if halted else self._room(child, looked) + self._one_tier_up(child)) + looked
        result = before + report + after
        self._channel(ctx, child.agent_id, ctx.agent_id, "report", result, did, (before, after))
        return "failed", result

    def _paid_for(
        self: "AgentRunner",
        session,
        ctx: Ctx,
        role: Role,
        conversation: Conversation,
        provider: Provider,
        tools: list[str],
        tier: str | None = None,
    ) -> str | None:
        """PAID_SWITCH's words where an agent of `role` opened on `provider` is KOLONİ's move,
        or its opener's pick, off the role's first model: of its list where no `tier` (its
        opener's) is given, else its own model, else the tier's ladder, else where it would run
        (the conversation's provider). None: it is no such move."""
        first = (
            session.get(Provider, role.models[0]["provider_id"])
            if (tier is None and role.models)
            else None
        )
        if first is None and role.provider_id and tier is None:
            first = session.get(Provider, role.provider_id)  # (its own model: a pick off it)
        if first is None:  # (also a list whose first provider is gone: the ladder's first)
            would = would_run(session, role, conversation, tools=tools, tier=tier, sub=True)
            found = would.tried(would.tier, blocked_too=True) if would.tier else []
            first = session.get(Provider, found[0][0].provider_id) if found else would.provider
        return self._paid_switch(role, first, provider)

    @staticmethod
    def _paid_switch(role: Role, before: Provider | None, to: Provider) -> str | None:
        """PAID_SWITCH's words where a move of an agent of `role` off `before` onto `to` is on
        record and told: onto a provider paid per token the role does not name, from one that
        is not. None: it is not."""
        named = {role.provider_id, *(one["provider_id"] for one in role.models or [])}
        if before is None or to.id in named or not per_token(to) or per_token(before):
            return None
        return PAID_SWITCH.format(to=shown_name(to.name), from_=shown_name(before.name))

    def _sign_of(self: "AgentRunner", agent_id: str) -> str:
        """What was last counted of an agent's calls, for the one who opened it."""
        with self._factory() as session:
            sign = session.get_one(Agent, agent_id).sign
        return f"\n\nCounted by KOLONİ of its calls: {sign['text']}" if sign else ""
