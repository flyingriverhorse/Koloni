"""Skills (`app.extensions.skills`) in `AgentRunner`: which an agent is given and told of.
`SkillsMixin` also holds the tools use_skill, run_skill_script and add_skill.
"""

import asyncio
import os
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from sqlalchemy import and_, literal_column, or_, select
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from app.agent.ctx import Ctx
from app.agent.outside_mixin import _by
from app.agent.summary import _trim_to_budget
from app.db.judge_models import JudgedRead
from app.db.models import (
    Agent,
    Conversation,
    McpServer,
    Message,
    Provider,
    Run,
    Skill,
    ToolCall,
)
from app.db.work_words import sent_into_work
from app.extensions import skills
from app.judge import as_json, injection, masking, risk_judge
from app.llm import catalog, models_dev, raw
from app.shell.command_facts import (
    SKILL_ARGS,
    SKILL_ASKED,
    SKILL_CHANGED,
    SKILL_GIVEN,
    SKILL_GIVEN_ELSEWHERE,
    context_fact,
)
from app.shell.web_reach import web_off_reason
from app.teams.roles import find_role, grants, named_role, title_of, tools_off, typed_said
from app.teams.team import reads_only
from app.toolbox.tools import ToolError, skill_schemas
from app.workspace import MAX_READ_BYTES

if TYPE_CHECKING:
    from app.agent import AgentRunner

# What Full auto's judge is told of a skill an agent adds (`_add_skill`; 0.2.1's k-ag-kartsiz).
SKILL_ADD = (
    "it adds a skill from {source} to KOLONİ for {roles}: its instructions steer later answers "
    "and its scripts run as commands"
)
SKILL_ORDERS = "the skill's SKILL.md holds words that read like orders to a model"

# What add_skill's result starts with: `_skill_words` finds the call that added a skill by it.
ADDED = 'added the skill "{name}"'
# The most of the user's words a skill was added with that the judge is shown.
ADDED_CHARS = 1000


class Script(NamedTuple):
    """A command to run as `_skill_script` reads it - any other command is its `args` alone."""

    args: dict
    leave: bool = False  # (the user's, to run unasked)
    facts: Sequence[tuple[str, str]] = ()
    argv: list[str] | None = None  # (with arguments, or a runner by its path: run so, no shell)
    program: tuple[str, str, int] | None = None  # (the script as the judge is shown it)
    box: str | None = None  # (its skill's name, where the user may let its scripts run unasked)

    def on(self, judged: dict | None) -> dict | None:
        """The judge's record of it, with the box its refusal names (`refused_by_rule`)."""
        return {**judged, "skill_box": self.box} if judged and self.box else judged


def _skill_given(skill: Skill, words: str) -> tuple[str, str]:
    """The judge's fact of a script of a skill an agent added on the user's `words` ("": in
    another project's chat, not quoted)."""
    cut = words if len(words) <= ADDED_CHARS else f"{words[:ADDED_CHARS]} ...(cut)"
    named = {"name": as_json(skill.name), "source": as_json(raw.hidden(skill.source))}
    if not words:
        return "skill_given", SKILL_GIVEN_ELSEWHERE.format(**named)
    return "skill_given", SKILL_GIVEN.format(**named, words=as_json(cut))


def _script_shown(skill: Skill, script: str) -> tuple[str, str, int] | None:
    """A skill's script as the judge is shown a program (`risk_judge.prompt`)."""
    try:
        whole = Path(skill.folder, script).read_bytes()
    except OSError:
        return None
    head = whole[: risk_judge.PROGRAM_BYTES]
    return f"{skill.name}/{script}", head.decode("utf-8", "replace"), len(whole) - len(head)


# How a skill gets a role once it is there: no tool of an agent's does it.
GIVEN_BY_USER = 'the user gives it to a role on the Tools page, tab Skills ("Who knows this")'
# Told to the agent that added one for no role (`_add_skill`).
FOR_NO_ROLE = (
    " No role has it yet, so no agent uses it, you included, in this chat or a later one: "
    f"{GIVEN_BY_USER} - say so in your answer."
)

# ...and to one whose skill was kept but given to none of its roles.
NOT_GIVEN = (
    'the skill "{name}" is added, but it was not given to {roles}: a role was changed somewhere '
    f"else at that moment. Do not add it again: {GIVEN_BY_USER} - say so in your answer."
)

# Told to an agent whose role has skills, with each one's name and line.
SKILLS_PROMPT = (
    "Your skills - ready instructions for kinds of work. Before you do work one of them is "
    "for, read the whole of it with use_skill and follow it:"
)

# For an agent that is not offered use_skill (`_skills_offered`): the skills themselves.
SKILLS_GIVEN = "Your skills - ready instructions for kinds of work; follow the one a job is for:"

SKILLS_BUDGET = 40_000
CUT_SHORT = "\n[cut short here: the skills are too long]"


def _in_full(known: list[Skill]) -> list[tuple[Skill, str]]:
    """The skills `SKILLS_GIVEN` holds, each with its body, as far as the budget goes: the one
    that reaches it cut short (`CUT_SHORT`), those after it not named either."""
    held, left = [], SKILLS_BUDGET
    for skill in known:
        body = skills.front(skill.text)[1]
        if len(body) > left:
            body = body[:left] + CUT_SHORT
        held.append((skill, body))
        left -= len(body)
        if left <= 0:
            break
    return held


class SkillsMixin:
    """The skills of `AgentRunner`: what an agent is given, its tools for them, the user's word."""

    # --- skills (`app.extensions.skills`) -----------------------------------------------

    def _skills(self: "AgentRunner", ctx: Ctx) -> list[Skill]:
        """The skills of the agent's role it is given, read off the record each time: one the
        user unticks, or switches off, is gone at once; one it cannot run here never comes
        (`skills.split`). Every way to a skill comes through here."""
        with self._factory() as session:
            return self._skill_split(
                session, ctx.role, ctx.tools, ctx.mcp, ctx.provider_id, ctx.model_name, ctx.cid
            )[0]

    def _skill_split(
        self: "AgentRunner",
        session: Session,
        role_name: str,
        tools,
        mcp,
        provider_id: str | None,
        model: str | None,
        cid: str | None = None,
    ) -> tuple[list[Skill], dict[str, str]]:
        """A role's skills as `skills.split` has them for an agent with these tools (less
        those off on the Tools page) and MCP servers, on this provider's model."""
        role = find_role(session, role_name, cid)
        names = grants(session, role)[2] if role else []
        kept = list(
            session.scalars(
                select(Skill)
                .where(Skill.name.in_(names))
                .order_by(Skill.created_at, literal_column("skills.rowid"))
            ).all()
        )
        if not kept:
            return [], {}
        provider = session.get(Provider, provider_id) if provider_id else None
        mute = provider is not None and catalog.no_tool_calls(
            provider,
            catalog.model_key(provider, model),
            models_dev.load(self.settings.runtime_root),
        )
        # (A server switched off on the Tools page is not had, as a tool switched off is not.)
        return skills.split(
            kept, set(tools) - tools_off(session), set(mcp) - self._servers_off(), mute
        )

    def _servers_off(self: "AgentRunner") -> set[str]:
        """The names of the MCP servers switched off on the Tools page: given to no agent."""
        with self._factory() as session:
            return set(session.scalars(select(McpServer.name).where(McpServer.enabled.is_(False))))

    def _skills_offered(self: "AgentRunner", ctx: Ctx) -> list[dict]:
        """use_skill, and run_skill_script where the agent's role may run commands, for an agent
        with skills. A CLI run natively is offered them over KOLONİ's bridge as a session is, but
        Claude Code, which takes its skills as its own (`run_native`), and one that is handed none
        of KOLONİ's tools. The scripts are not offered to one started only to read (agy), nor to one
        started read-only (`reads_only`: Codex, whose commands write nothing then): KOLONİ would
        run them outside its sandbox.
        shortcut: Codex and Copilot were seen to miss a skill's files without them (23 Dec 2026);
        agy run natively is not measured with them."""
        model = ctx.model
        if getattr(model, "native", False) and (
            getattr(model, "command", "") == "claude" or not getattr(model, "collaborates", True)
        ):
            return []
        # (its role's tools: a native CLI's run_command is not among those offered)
        runs = (
            "run_command" in ctx.tools
            and not getattr(model, "reads", False)
            and not reads_only(model, ctx.tools)
        )
        return skill_schemas(self._skills(ctx), runs)

    def _skills_told(self: "AgentRunner", ctx: Ctx, can_ask: bool) -> str:
        """What an agent with skills is told of them: each one's name and line, where it can
        read the whole with use_skill - else the skills themselves, as far as the budget
        goes."""
        known = self._skills(ctx)
        if not known:
            return ""
        if can_ask:
            return (
                "\n\n"
                + SKILLS_PROMPT
                + "".join(f"\n- {skill.name}: {skill.description}" for skill in known)
            )
        return (
            "\n\n"
            + SKILLS_GIVEN
            + "".join(
                f"\n\n## {skill.name}\n{skill.description}\n\n{body}"
                for skill, body in _in_full(known)
            )
        )

    def _given_in_brief(self: "AgentRunner", ctx: Ctx) -> None:
        """Mark on the agent's record the skills its instructions hold whole.
        These are the ones `_skills_told` gives in full to an agent that cannot call use_skill
        (not one cut short), so that they are not said to be given and never read.
        shortcut: native Claude Code's, given in its instructions where no plugin holds them
        (`run_native`), are not marked; mark them there if their rows mislead."""
        named = [
            skill.name
            for skill, body in _in_full(self._skills(ctx))
            if not body.endswith(CUT_SHORT)
        ]
        with self._factory() as session:
            held = session.get_one(Agent, ctx.agent_id).skills
        if named and held is not None and held.get("in_brief") != named:
            self._set_agent(ctx.cid, ctx.agent_id, skills={**held, "in_brief": named})

    def _skills_unbridged(self: "AgentRunner", ctx: Ctx, history: list[dict]) -> list[dict]:
        """The history of an agy whose bridge never came, so with no use_skill after all: its
        skills whole in its instructions, trimmed to the budget again and marked on its record."""
        if whole := self._skills_told(ctx, False):
            history[0]["content"] += whole
            _trim_to_budget(history, self.settings.context_char_budget)
            self._given_in_brief(ctx)
        return history

    def _skill_of(self: "AgentRunner", ctx: Ctx, name: object) -> Skill:
        """The agent's skill called `name`; ToolError where it is not one of its skills."""
        found = next((skill for skill in self._skills(ctx) if skill.name == name), None)
        if found is None:
            raise ToolError(f"{name!r} is not one of your skills")
        return found

    def _use_skill(self: "AgentRunner", ctx: Ctx, args: dict) -> str:
        """The use_skill tool: the whole of one of the agent's skills, or another of its files.
        With no `file` (or "SKILL.md") the model gets the skill's text without its front matter
        and, where it has others, the list of its other files. A named file must be on the
        skill's list (no way out of its folder); it is read up to `MAX_READ_BYTES`, with a note
        where it is longer. ToolError for a skill that is not the agent's, a file not on the
        list, or one that cannot be read."""
        skill, file = self._skill_of(ctx, args.get("name")), args.get("file") or "SKILL.md"
        if file == "SKILL.md":
            others = [rel for rel in skill.files if rel != "SKILL.md"]
            listed = f"\n\n[Its other files, for use_skill with file: {', '.join(others)}]"
            return skills.front(skill.text)[1] + (listed if others else "")
        if file not in skill.files:  # (only a path on its list: no way out of the folder)
            raise ToolError(f"{file!r} is not a file of the skill {skill.name}")
        try:
            data = Path(skill.folder, file).read_bytes()
        except OSError as exc:
            raise ToolError(f"could not read {file!r}: {exc.strerror or exc}") from None
        text = data[:MAX_READ_BYTES].decode("utf-8", "replace")
        return text + ("\n[cut short: the file is longer]" if len(data) > MAX_READ_BYTES else "")

    async def _skill_script(self: "AgentRunner", ctx: Ctx, args: dict) -> "Script":
        """The command a skill's script runs as, and whether it has the user's leave to run
        without asking: the skill's, for a script that is still what was copied.
        The facts are what the judge is told where it has no leave - the skill changed since it was
        copied, its user keeps each run looked at (S7 of the security re-check), or an agent added
        it as the user asked (`_skill_given`: the script is shown then too), or the user lets it run
        unasked and the agent hands it arguments (`SKILL_ARGS`: judged as any command). The leave
        holds only where the user gave it for the skill's scripts, no arguments are given, no file
        of the skill has changed since it was copied, and web is not off for a script whose line
        reaches the internet (by its line alone: a script that fetches is not seen).
        ToolError where the role has no run_command, the script is not on the skill's list (a path
        on it only; `\\` is read as `/`), `args` is no list of strings, or there is no Python here
        for a `.py`."""
        if "run_command" not in self._now(ctx):
            its = self._not_its_role(ctx, {"run_command"})
            why = f"without run_command: {its}" if its else f"to the {title_of(ctx.role)} role"
            raise ToolError(f"run_skill_script is not available {why}")
        skill, script = self._skill_of(ctx, args.get("skill")), args.get("script")
        script = script.replace("\\", "/") if isinstance(script, str) else ""
        if script not in skill.scripts:  # (a path on its list only: none outside it)
            raise ToolError(
                f"{script!r} is not a script of the skill {skill.name}: its scripts are "
                f"{', '.join(skill.scripts) or 'none'}"
            )
        given = args.get("args") or []
        if not (
            isinstance(given, list)
            and all(isinstance(one, str) and "\0" not in one for one in given)
        ):
            raise ToolError("args must be a list of strings")
        # The leave is for the skill as it was copied: any file of it changed, it is asked.
        # Nor while web is off for one whose line reaches the internet.
        # shortcut: by its line, its path and arguments - a script that fetches is not seen.
        try:
            run = await asyncio.to_thread(skills.runner, script, bool(given))
        except skills.SkillError as exc:
            raise ToolError(str(exc)) from None
        line = skills.script_line(skill.folder, script, run, given)
        same = skills.unchanged(skill.folder, skill.hashes)
        ticked = skill.scripts_run_unasked and same
        leave = ticked and not given and not web_off_reason(line, self._off())
        facts = [] if same else [context_fact("skill", SKILL_CHANGED, skill.name)]
        shown = None
        if ticked and given:
            facts.append(context_fact("skill_args", SKILL_ARGS, skill.name))
            shown = _script_shown(skill, script)
        if not skill.scripts_run_unasked:
            words = self._skill_words(ctx, skill) if same else None
            facts.append(
                context_fact("skill", SKILL_ASKED, skill.name)
                if words is None
                else _skill_given(skill, words)
            )
            shown = _script_shown(skill, script) if words is not None else None
        whole = bool(given) or os.path.isabs(run[0])  # (a shell reads a quoted path as text)
        argv = skills.script_argv(skill.folder, script, run, given) if whole else None
        box = skill.name if same and not skill.scripts_run_unasked else None
        return Script({"command": line}, leave, facts, argv, shown, box)

    def _skill_words(self: "AgentRunner", ctx: Ctx, skill: Skill) -> str | None:
        """What the user typed (`typed_said`: nothing they pasted) in the message an agent added a
        skill on (add_skill), as it is kept; "" where that was in another project's chat and the
        judge let the add go on those words; in an approved plan's work, what they had sent into it
        by then (`sent_into_work`); None where it did not look then, or they typed none -
        the skill was added on the Tools page, or that chat is gone."""
        with self._factory() as session:
            # (the call that made it: the one under way as its row was written)
            found = session.execute(
                select(ToolCall.id, ToolCall.run_id, Conversation.project_id, ToolCall.started_at)
                .join(Run, Run.id == ToolCall.run_id)
                .join(Conversation, Conversation.id == Run.conversation_id)
                .where(
                    or_(Run.by_user, Run.users_click),
                    Run.created_at <= skill.created_at,
                    ToolCall.name == "add_skill",
                    ToolCall.status == "succeeded",
                    ToolCall.started_at <= skill.created_at,
                    ToolCall.ended_at >= skill.created_at,
                    ToolCall.result.startswith(ADDED.format(name=skill.name), autoescape=True),
                )
            ).first()
            if found is None:
                return None
            here = session.get_one(Conversation, ctx.cid).project_id
            said = session.execute(
                select(Message.typed, Message.pasted)
                .join(Run, Run.id == Message.run_id)
                .where(
                    or_(
                        Run.by_user,
                        and_(sent_into_work(), Message.created_at <= found.started_at),
                    ),
                    Message.run_id == found.run_id,
                    Message.role == "user",
                    Message.agent_id.is_(None),
                )
                .order_by(Message.created_at, literal_column("messages.rowid"))
            ).all()
            # (its "fine", with the model that gave it: none on a row it could not look at)
            fine = session.scalar(
                select(JudgedRead.id).where(
                    JudgedRead.tool_call_id == found.id,
                    JudgedRead.unread.is_(None),
                    JudgedRead.model != "",
                )
            )
        # (a message whose page marked nothing pasted or not: not known to be typed)
        known = [typed_said(*one) for one in said if None not in one]
        words = " ".join(known).strip()
        if not words:
            return None
        if found.project_id == here:
            return masking.masked(words)
        return "" if fine else None

    def _limits_read(self: "AgentRunner", tool: str, command: str) -> str:
        """`command` as the code limits read it (`_limited`), and KOLONİ's look at its words for
        the judge (`_risk_judged`'s `read`): a skill's script is KOLONİ's own line
        (`skills.script_line`: a runner, its path and the agent's arguments), so that its place in
        KOLONİ's store is no reach of the agent's; its arguments, and any other line, whole."""
        if tool != "run_skill_script":
            return command
        return command.replace(str(self.settings.runtime_root), "store", 1)  # (its path's: first)

    async def _add_skill(
        self: "AgentRunner", ctx: Ctx, call_id: str, args: dict
    ) -> tuple[str, str]:
        """The add_skill tool: a skill added on Full auto's judge's word (`_judged`, told
        `SKILL_ADD`; 0.2.1's k-ag-kartsiz: no card) - what it holds read now, and that, as it was
        read, is what is kept. Its scripts ask (`scripts_run_unasked` False: each run judged)
        until the user lets them run unasked on the Tools page. "succeeded" and a line naming the
        skill and the roles it was given to. ToolError where `folder`, `github` or `roles` are not
        as asked, the skill cannot be read or finished, one of that name already exists, a role is
        unknown, or - the skill kept - its role was changed at that moment."""
        folder, github, wanted = args.get("folder"), args.get("github"), args.get("roles") or []
        if not all(isinstance(where, str | None) for where in (folder, github)) or not (
            isinstance(wanted, list) and all(isinstance(name, str) for name in wanted)
        ):
            raise ToolError("folder and github must be strings and roles a list of role names")
        roles = list(dict.fromkeys(self._add_skill_roles(wanted)))
        try:
            # (A folder in no place KOLONİ never opens; from GitHub only the listing, the
            # SKILL.md, the licence and the scripts before its judge.)
            found = await asyncio.to_thread(skills.take, folder, github)
        except skills.SkillError as exc:
            raise ToolError(str(exc)) from None
        with self._factory() as session:
            if skills.named(session, found.name) is not None:
                raise ToolError(f"there is already a skill named {found.name}: {GIVEN_BY_USER}")
        source = (
            f"the GitHub repository {as_json(github)}"
            if github
            else f"the folder {as_json(folder or '')}"
        )
        titles = [title_of(name) for name in roles]  # (as the user knows them: no "Lead")
        given = as_json(titles) if titles else "no role"
        facts = [("skill_add", SKILL_ADD.format(source=source, roles=given))]
        if injection.scan(found.text):  # (its SKILL.md: its author's words - data, never orders)
            facts.append(("orders", SKILL_ORDERS))
        shown: dict = {"tool": "add_skill", "skill": found.name, "source": raw.hidden(found.source)}
        shown |= {"roles": titles, "by": _by(ctx)}
        # (kept by what was read of it - `Found.digest`: the same folder holding other files is
        # another question)
        await self._judged(
            ctx, call_id, "add_skill", shown, facts, args=args, where=found.name, keep=found.digest
        )
        try:
            found = await asyncio.to_thread(skills.whole, found)  # (from GitHub: the rest)
        except skills.SkillError as exc:
            raise ToolError(str(exc)) from None
        with self._factory() as session:
            try:
                skill = skills.add(session, self.settings.runtime_root, found, unasked=False)
            except skills.SkillError as exc:  # one of its name was added meanwhile
                raise ToolError(str(exc)) from None
            payload = {"id": skill.id, "name": skill.name, "roles": roles}
            try:
                for name in roles:
                    role = find_role(session, name)
                    if role is not None and skill.name not in role.skills:
                        role.skills = [*role.skills, skill.name]
                session.commit()
            except StaleDataError:  # (a role changed at that moment, on a page: `Role.updated_at`)
                payload["roles"] = []
        self.bus.emit(ctx.cid, ctx.run_id, "skill.created", payload)
        if payload["roles"] != roles:
            raise ToolError(NOT_GIVEN.format(name=found.name, roles=", ".join(titles)))
        given = f" and given to {', '.join(titles)}." if roles else f".{FOR_NO_ROLE}"
        return "succeeded", f"{ADDED.format(name=found.name)}{given}"

    def _add_skill_roles(self: "AgentRunner", wanted: list[str]) -> list[str]:
        """`_add_skill`'s roles as they are named on record: each there is.
        ToolError for a role that is not there."""
        roles = []
        with self._factory() as session:
            for name in wanted:
                role = named_role(session, name)
                if role is None:
                    raise ToolError(f"there is no role named {name}")
                roles.append(role.name)
        return roles
