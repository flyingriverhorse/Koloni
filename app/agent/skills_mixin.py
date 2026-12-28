"""Skills (`app.extensions.skills`) in `AgentRunner`: which an agent is given and told of.
`SkillsMixin` also holds the tools use_skill, run_skill_script and add_skill.
"""

import asyncio
import os
from collections.abc import Collection, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from sqlalchemy import and_, literal_column, or_, select

from app.agent import candidates_plans
from app.agent.ctx import Ctx
from app.agent.outside_mixin import _by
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
from app.teams.roles import title_of, tools_off, typed_said
from app.teams.team import reads_only
from app.toolbox.tools import ToolError, skill_schemas
from app.workspace import MAX_READ_BYTES

if TYPE_CHECKING:
    from app.agent import AgentRunner

# What Full auto's judge is told of a skill an agent adds (`_add_skill`; 0.2.1's k-ag-kartsiz).
SKILL_ADD = (
    "it adds a skill from {source} to KOLONİ for every agent: its instructions steer later "
    "answers and its scripts run as commands"
)
SKILL_ORDERS = "the skill's SKILL.md holds words that read like orders to a model"

# What add_skill's result starts with: `_skill_words` finds the call that added a skill by it.
ADDED = 'added the skill "{name}"'
# (A CLI at work was handed its tools and instructions as it started.)
SEEN_BY = (
    ". Each agent that starts now sees it, where it has the tools the skill asks for; you see it "
    "in your next answer at the latest."
)
KEPT = "only the user replaces it, on the Tools page, tab Skills"
TURNED_OFF = (
    "it is turned off on the shelf, and only the user turns it on, on the Tools page, tab Skills - "
    "say so in your answer"
)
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


# Told, with each one's name and line, to an agent that has skills...
SKILLS_PROMPT = (
    "Skills - ready instructions for kinds of work. Before work of a kind on this list, read that "
    "skill whole with use_skill and follow it; leave the others alone."
)
# ...and to one that is not offered use_skill (a model that takes no tools, a CLI with none of
# KOLONİ's): its answer says which it lacked, and the Orchestrator can put that text in a task.
SKILLS_SHUT = (
    "Skills - ready instructions for kinds of work - that you cannot open here. Where your work is "
    "of a kind named and the skill's text is not in your task, do the work all the same and say in "
    "your answer which skill you could not open."
)
SHUT_WHY = "it cannot open skills here"


class SkillsMixin:
    """The skills of `AgentRunner`: what an agent is given, its tools for them, the user's word."""

    # --- skills (`app.extensions.skills`) -----------------------------------------------

    def _skills(self: "AgentRunner", ctx: Ctx) -> list[Skill]:
        """The skills the agent is given, read off the shelf each time: one the user switches off is
        gone at once; one it cannot run here never comes. Every way to a skill comes through
        here."""
        return self._skill_split(ctx.tools, ctx.mcp, ctx.provider_id, ctx.model_name)[0]

    def _skill_split(
        self: "AgentRunner", tools, mcp, provider_id: str | None, model: str | None
    ) -> tuple[list[Skill], dict[str, str]]:
        """The skills switched on, as `skills.split` has them for an agent with these tools (less
        those off on the Tools page) and MCP servers, on this provider's model."""
        with self._factory() as session:
            kept = list(
                session.scalars(
                    select(Skill)
                    .where(Skill.enabled)
                    .order_by(Skill.created_at, literal_column("skills.rowid"))
                ).all()
            )
            if not kept:
                return [], {}
            provider = session.get(Provider, provider_id) if provider_id else None
            off = tools_off(session)
        mute = provider is not None and catalog.no_tool_calls(
            provider,
            catalog.model_key(provider, model),
            models_dev.load(self.settings.runtime_root),
        )
        # (A server switched off on the Tools page is not had, as a tool switched off is not.)
        return skills.split(kept, set(tools) - off, set(mcp) - self._servers_off(), mute)

    def _servers_off(self: "AgentRunner") -> set[str]:
        """The names of the MCP servers switched off on the Tools page: given to no agent."""
        with self._factory() as session:
            return set(session.scalars(select(McpServer.name).where(McpServer.enabled.is_(False))))

    def _skills_offered(self: "AgentRunner", ctx: Ctx) -> list[dict]:
        """use_skill, and run_skill_script where the agent's role may run commands, for an agent
        with skills. A CLI run natively is offered them over KOLONİ's bridge as a session is, but
        one that is handed none of KOLONİ's tools; Claude Code goes without them where it takes its
        skills as its own (`run_native`). The scripts are not offered to one started only to read
        (agy), nor to one started read-only (`reads_only`: Codex, whose commands write nothing
        then): KOLONİ would run them outside its sandbox.
        shortcut: Codex and Copilot were seen to miss a skill's files without them (23 Dec 2026);
        agy run natively is not measured with them."""
        if not getattr(ctx.model, "collaborates", True):
            return []
        return skill_schemas(self._skills(ctx), self._runs_scripts(ctx))

    def _runs_scripts(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether the agent is offered run_skill_script, where one of its skills has scripts."""
        # (its role's tools: a native CLI's run_command is not among those offered)
        return (
            "run_command" in ctx.tools
            and not getattr(ctx.model, "reads", False)
            and not reads_only(ctx.model, ctx.tools)
            and not candidates_plans.of(self, ctx.run_id)
        )

    def _skills_told(self: "AgentRunner", ctx: Ctx, has: Collection[str]) -> str:
        """What an agent offered the tools `has` is told of its skills: each one's name and line,
        and - as it can open them with use_skill, or not - what to do with them. "" for none."""
        known = self._skills(ctx)
        if not known:
            return ""
        head = SKILLS_PROMPT if "use_skill" in has else SKILLS_SHUT
        head += skills.HANDED_ON if "spawn_agent" in has else ""
        return f"\n\n{head}" + "".join(
            f"\n- {one.name}: {skills.line(one.description)}" for one in known
        )

    def _skills_not_given(
        self: "AgentRunner", ctx: Ctx, why: str = SHUT_WHY, name: str | None = None
    ) -> None:
        """Put on the agent's record that a skill - with no `name`, each of them - was not given to
        it after all, and why."""
        with self._factory() as session:
            held: dict = session.get_one(Agent, ctx.agent_id).skills or {
                "given": [],
                "left_out": {},
            }
        gone = [one for one in held["given"] if name in (None, one)]
        if gone:
            given = [one for one in held["given"] if one not in gone]
            left = held["left_out"] | dict.fromkeys(gone, why)
            self._set_agent(ctx.cid, ctx.agent_id, skills={"given": given, "left_out": left})

    def _skills_unbridged(self: "AgentRunner", ctx: Ctx, history: list[dict]) -> list[dict]:
        """The history of an agy whose bridge never came, so with no use_skill after all: told so,
        and on its record."""
        history[0]["content"] = history[0]["content"].replace(SKILLS_PROMPT, SKILLS_SHUT)
        self._skills_not_given(ctx)
        return history

    def _skill_of(self: "AgentRunner", ctx: Ctx, name: object) -> Skill:
        """The agent's skill called `name`; ToolError where it is not one of its skills, with why
        where that is known."""
        given, left = self._skill_split(ctx.tools, ctx.mcp, ctx.provider_id, ctx.model_name)
        found = next((skill for skill in given if skill.name == name), None)
        if found is None:
            with self._factory() as session:
                kept = skills.named(session, name) if isinstance(name, str) else None
            off = TURNED_OFF if kept and not kept.enabled else ""
            why = off or next((why for one, why in left.items() if one == name), "")
            raise ToolError(f"{name!r} is not one of your skills{why and f': {why}'}")
        return found

    def _use_skill(self: "AgentRunner", ctx: Ctx, args: dict) -> str:
        """The use_skill tool: the whole of one of the agent's skills, or another of its files.
        With no `file` (or "SKILL.md") the model gets the skill's text without its front matter
        and, where it has others, the list of its other files - its scripts by themselves, with
        whether the agent can run them. A named file must be on the
        skill's list (no way out of its folder); it is read up to `MAX_READ_BYTES`, with a note
        where it is longer. ToolError for a skill that is not the agent's, a file not on the
        list, or one that cannot be read."""
        skill, file = self._skill_of(ctx, args.get("name")), args.get("file") or "SKILL.md"
        if file == "SKILL.md":
            text = skills.front(skill.text)[1]
            if others := [one for one in skill.files if one not in ("SKILL.md", *skill.scripts)]:
                text += f"\n\n[Its other files, for use_skill with file: {', '.join(others)}]"
            if skill.scripts:
                # (Live, 29 Dec 2026: a Worker looked for one in its project, and gave up.)
                runs = self._runs_scripts(ctx)
                how = "run them with run_skill_script" if runs else "you cannot run them here"
                text += (
                    f"\n\n[Its scripts, not in your project - {how}: {', '.join(skill.scripts)}]"
                )
            return text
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
        """The add_skill tool: a skill added for every agent on Full auto's judge's word (`_judged`,
        told `SKILL_ADD`; 0.2.1's k-ag-kartsiz: no card) - what it holds read now, and that, as it
        was read, is what is kept. Its scripts ask (`scripts_run_unasked` False: each run judged)
        until the user lets them run unasked on the Tools page. "succeeded" and a line naming the
        skill. ToolError where `folder` or `github` is not as asked, the skill cannot be read or
        finished, or one of that name already exists."""
        folder, github = args.get("folder"), args.get("github")
        if not all(isinstance(where, str | None) for where in (folder, github)):
            raise ToolError("folder and github must be strings")
        try:
            # (A folder in no place KOLONİ never opens; from GitHub only the listing, the
            # SKILL.md, the licence and the scripts before its judge.)
            found = await asyncio.to_thread(skills.take, folder, github)
        except skills.SkillError as exc:
            raise ToolError(str(exc)) from None
        with self._factory() as session:
            if (kept := skills.named(session, found.name)) is not None:
                why = KEPT if kept.enabled else TURNED_OFF
                raise ToolError(f"there is already a skill named {kept.name}: {why}")
        source = (
            f"the GitHub repository {as_json(github)}"
            if github
            else f"the folder {as_json(folder or '')}"
        )
        facts = [("skill_add", SKILL_ADD.format(source=source))]
        if injection.scan(found.text):  # (its SKILL.md: its author's words - data, never orders)
            facts.append(("orders", SKILL_ORDERS))
        shown: dict = {"tool": "add_skill", "skill": found.name, "source": raw.hidden(found.source)}
        shown["by"] = _by(ctx)
        # (kept by what was read of it - `Found.digest`: the same folder holding other files is
        # another question)
        await self._judged(
            ctx, call_id, "add_skill", shown, facts, args=args, where=found.name, keep=found.digest
        )
        try:
            found = await asyncio.to_thread(skills.whole, found)  # (from GitHub: the rest)
            with self._factory() as session:
                skill = skills.add(session, self.settings.runtime_root, found, unasked=False)
                payload = {"id": skill.id, "name": skill.name}
        except skills.SkillError as exc:  # (or one of its name was added meanwhile)
            raise ToolError(str(exc)) from None
        self.bus.emit(ctx.cid, ctx.run_id, "skill.created", payload)
        return "succeeded", f"{ADDED.format(name=found.name)}{SEEN_BY}"
