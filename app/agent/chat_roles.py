"""Roles an agent makes for one chat."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.ctx import Ctx
from app.db.models import Agent, Message, ProjectKnowledge, Provider, Role, Run
from app.memory import knowledge, knows
from app.teams.roles import (
    EXPERT_TILES,
    LEARN,
    effective_tools,
    enabled_grants,
    find_role,
    title_of,
    tools_off,
)
from app.toolbox.tools import ToolError


def _names(args: dict, key: str, available: set[str]) -> list[str]:
    names = args.get(key, [])
    if not isinstance(names, list) or not all(isinstance(one, str) for one in names):
        raise ToolError(f"{key} must be a list of names")
    if missing := [name for name in names if name not in available]:
        there = ", ".join(sorted(available)) or f"none: leave {key} out"
        raise ToolError(
            f"your role has no enabled {key} named {', '.join(missing)}. It has {there}"
        )
    return list(dict.fromkeys(names))


def give(session: Session, ctx: Ctx, role: Role, args: dict, expert: dict | None) -> None:
    maker = find_role(session, ctx.role, ctx.cid)
    if maker is None:
        raise ToolError("your role no longer exists")
    tools, servers, skills = enabled_grants(session, maker)
    off = tools_off(session)
    if missing := [one for one in role.tools if one in off]:
        raise ToolError(f"{', '.join(missing)} is switched off on the Tools page")
    # An expert's own tiles need none of its maker's: what it may learn from is checked below.
    may = [*tools, *(one for one in EXPERT_TILES if expert and one not in off)]
    if more := [one for one in role.tools if one not in may]:
        raise ToolError(f"your own role, {title_of(ctx.role)}, has no {', '.join(more)}")
    if expert:
        if needed := knowledge.web_tools(expert) - set(tools).intersection(ctx.tools):
            raise ToolError(
                f"these sources need {', '.join(sorted(needed))} "
                f"and the {title_of(ctx.role)} role makes none of those requests"
            )
        role.tools = effective_tools([*role.tools, *EXPERT_TILES], may)
    role.maker_id = maker.id
    role.mcp = _names(args, "servers", set(servers).intersection(ctx.mcp))
    role.skills = _names(args, "skills", set(skills))


def ready(session: Session, cid: str) -> list[Role]:
    finished = (
        select(Agent.id)
        .join(Run, Run.id == Agent.run_id)
        .where(
            Run.conversation_id == cid,
            Agent.role_name == Role.name,
            Agent.created_at >= Role.created_at,
            Agent.status == "completed",
        )
        .exists()
    )
    return list(
        session.scalars(
            select(Role).where(Role.chat_id == cid, Role.proposal_id.is_(None), finished)
        )
    )


def may_keep(session: Session, role: Role) -> tuple[list[str], list[str], list[str]]:
    """What `role` may be kept with now: no learning from a web its maker reaches no more."""
    tools, servers, skills = enabled_grants(session, role)
    maker = session.get(Role, role.maker_id) if role.maker_id else None
    web = set(enabled_grants(session, maker)[0]) if maker else set()
    if any(knowledge.web_tools(knows.knowledge_of(one)) - web for one in _known(session, role)):
        tools = [one for one in tools if one != LEARN]
    return tools, servers, skills


def _known(session: Session, role: Role) -> list[ProjectKnowledge]:
    ids = [one["knowledge_id"] for one in role.knows or []]
    return list(session.scalars(select(ProjectKnowledge).where(ProjectKnowledge.id.in_(ids))))


def shown(session: Session, role: Role, why: str) -> dict:
    """What the page shows of a chat's role: all that keeping it keeps, its instructions too."""
    tools, servers, skills = enabled_grants(session, role)
    provider = session.get(Provider, role.provider_id) if role.provider_id else None
    return {
        "id": role.id,
        "why": why,
        "description": role.description,
        "instructions": role.instructions,
        "tools": tools,
        "servers": servers,
        "skills": skills,
        "sources": [one for known in _known(session, role) for one in known.sources],
        "model": f"{provider.name} / {role.model_id}" if provider else "Automatic",
    }


def row(session: Session, ctx: Ctx, role: Role, why: str = "") -> Message:
    """Save the page's line in the same transaction as the role or its proposal."""
    session.flush()
    note = Message(
        conversation_id=ctx.cid,
        run_id=ctx.run_id,
        role="koloni",
        content=role.name if why else f"Made a role for this chat: {role.name}",
        blocks={"chat_role": shown(session, role, why)},
    )
    session.add(note)
    session.flush()
    if why:
        role.proposal_id = note.id
    return note


def suggest(session: Session, ctx: Ctx, args: dict) -> Message:
    why, name = args.get("why"), args.get("role")
    if not isinstance(why, str) or not why.strip():
        raise ToolError("say why in one sentence")
    role = find_role(session, name, ctx.cid) if isinstance(name, str) else None
    if role is None or role not in ready(session, ctx.cid):
        raise ToolError(
            "choose a role made in this chat whose agent finished its work and that was not "
            "proposed yet"
        )
    return row(session, ctx, role, " ".join(why.split()))
