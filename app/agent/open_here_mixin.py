"""What the user's own words in a chat name (`OpenHereMixin`): a role that is off, open there until
the Orchestrator closes it again (close_role)."""

import itertools
import json
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import literal_column, or_, select

from app.agent import lead_questions
from app.agent.chain import chain_of, plan_work
from app.agent.ctx import Ctx
from app.agent.words import KOLONIS
from app.db.models import Message, Question, Role, Run, ToolCall
from app.db.work_words import sent_into_work, users_word
from app.teams.roles import (
    BROWSER,
    LEAD,
    ORCHESTRATOR,
    closed,
    find_role,
    list_roles,
    names_said,
    title_of,
    typed_said,
)
from app.told.orchestrator import CAN_OPEN_PAGES, REVIEW_YOURS
from app.toolbox.tools import ToolError
from app.toolbox.tools_at_work import CLOSED_AGAIN

if TYPE_CHECKING:
    from app.agent import AgentRunner


# An answer's place among its chat's, in the order they were asked for.
RUN_PLACE = literal_column("runs.rowid")


def _role_said(arguments: str) -> str:
    """The role a close_role call names, "" where none can be read in it."""
    try:
        given = json.loads(arguments)
    except ValueError:
        return ""
    return str(given.get("role") or "").casefold() if isinstance(given, dict) else ""


class OpenHereMixin:
    @staticmethod
    def _named(session, run_id: str, until: datetime | None = None) -> frozenset[str]:
        """The roles the user's own words name in this chat, opened there though they are off
        (`_said_in_chat`) - until the Orchestrator closes one again (`_close_role`), which holds
        for all said up to then: named later, in that answer or a next one, it is open again.
        `until`: as it stood then."""
        said = OpenHereMixin._said_in_chat(session, run_id, until)
        if not said:
            return frozenset()
        shut = {
            _role_said(arguments): (place, at)
            for arguments, place, at in session.execute(
                select(ToolCall.arguments, RUN_PLACE, ToolCall.ended_at)
                .join(Run, Run.id == ToolCall.run_id)
                .where(
                    Run.conversation_id == session.get_one(Run, run_id).conversation_id,
                    ToolCall.name == "close_role",
                    ToolCall.origin == "koloni",  # (a CLI's own tool of that name closes nothing)
                    ToolCall.status == "succeeded",
                    ToolCall.ended_at.is_not(None),
                )
                .order_by(RUN_PLACE, ToolCall.ended_at)
            )
            if until is None or at <= until
        }
        return frozenset(one for one, last in said.items() if one not in shut or last > shut[one])

    @staticmethod
    def _said_in_chat(session, run_id: str, until=None) -> dict[str, tuple[int, datetime]]:
        """The roles that are off and the user's own words name in the chat of `run_id`, each with
        the place of the last answer they did, and when (`_users_words`): never one of theirs from
        before they switched the role off (`Role.off_at`)."""
        roles = session.scalars(select(Role.name)).all()
        off = {
            name.casefold(): at
            for name, at in session.execute(
                select(Role.name, Role.off_at).where(Role.enabled.is_(False))
            )
        }
        if not off:
            return {}
        found: dict[str, tuple[int, datetime]] = {}
        for place, at, told in OpenHereMixin._users_words(session, run_id):
            if until is not None and at > until:
                continue
            for name in names_said(roles, told) & off.keys():
                if (shut := off[name]) is None or at > shut:
                    found[name] = max((place, at), found.get(name, (place, at)))
        return found

    @staticmethod
    def _users_words(session, run_id: str) -> list[tuple]:
        """The user's own words in the chat of `run_id`, each with its answer's place and when it
        was said: of a message from the app's own page (`Run.by_user`) what they typed
        (`typed_said`), and their answers to the Orchestrator's own questions (G115), in an approved
        plan's work too. A message sent into an answer at work (Send now) counts only where the page
        marked what of it was pasted: else whose words it holds is not known. Of such a work's
        messages only those (`sent_into_work`). Never an agent's words."""
        here = Run.conversation_id == session.get_one(Run, run_id).conversation_id
        words: dict[str, list[tuple]] = {}
        into_work: list[tuple] = []  # (apart: `words` says when a message of theirs began)
        begun: set[str] = set()
        for run, woken, click, place, at, said, typed, pasted in session.execute(
            select(
                *(Run.id, Run.woken, Run.users_click, RUN_PLACE, Message.created_at),
                *(users_word(), Message.typed, Message.pasted),
            )
            .join(Message, Message.run_id == Run.id)
            .where(here, or_(Run.by_user, sent_into_work()), Message.role == "user")
            .order_by(RUN_PLACE, Message.created_at, literal_column("messages.rowid"))
        ):
            # (no message of theirs began a woken answer or a work: each in it was sent into it)
            sent_in = woken or click or run in begun
            begun.add(run)
            if typed is None and said.startswith(f"{KOLONIS}:"):
                continue  # (its own, in an answer Send now made the user's: an agent's words)
            marked = typed is not None and pasted is not None
            if sent_in and not marked:
                continue
            told = typed_said(typed, pasted) if marked else said
            (into_work if click else words.setdefault(run, [])).append((place, at, told))
        answered = select(Question.run_id, RUN_PLACE).join(Run, Run.id == Question.run_id)
        answers = []
        for run, place in session.execute(answered.where(here).distinct()):
            head = chain_of(session, run)[0]
            if head in words:
                began = words[head][0][1]
            elif plan_work(session, head):
                began = session.get_one(Run, head).created_at
            else:
                continue
            answers += [
                (place, at or began, told) for at, told in lead_questions.answers_at(session, [run])
            ]
        return [*into_work, *itertools.chain.from_iterable(words.values()), *answers]

    def _close_role(self: "AgentRunner", ctx: Ctx, call_id: str, args: dict) -> str:
        """The close_role tool: a role that is off, open in this chat as the user named it there,
        closed in it again. Its record is the call itself, which `_named` reads. ToolError for a
        role no word of theirs opened."""
        with self._factory() as session:
            role = find_role(session, str(args.get("role") or ""))
            open_here = self._said_in_chat(session, ctx.run_id)
        if role is None or role.name.casefold() not in open_here:
            raise ToolError("role: one that is off, and that the user named in this chat")
        self._set_call(ctx.cid, call_id, arguments=json.dumps({"role": role.name}))
        return CLOSED_AGAIN.format(role=role.name)

    def _roles_to_open(self: "AgentRunner", session, ctx: Ctx) -> str:
        """`_open_roles` as an opener is told them: without the Orchestrator's own."""
        return ", ".join(r for r in self._open_roles(session, ctx) if r != ORCHESTRATOR)

    def _open_roles(self: "AgentRunner", session, ctx: Ctx) -> list[str]:
        """The roles an agent of this turn may be opened in, by the names agents are shown: those
        that are on, and those the user's message names (`_named`)."""
        return [title_of(role.name) for role in self._roles_open(session, ctx.run_id)]

    def _roles_open(self: "AgentRunner", session, run_id: str) -> list[Role]:
        """`_open_roles`' roles."""
        named = self._named(session, run_id)
        return [role for role in list_roles(session) if not closed(role, named)]

    def _review_told(self: "AgentRunner", session, ctx: Ctx) -> str:
        """`REVIEW_YOURS`, with the roles open in this answer that can open a page, if any."""
        given = {*BROWSER} & {*self._caps(ctx)}
        roles = [
            title_of(role.name)
            for role in self._roles_open(session, ctx.run_id)
            if role.name != LEAD and given & {*role.tools}
        ]
        pages = f" {CAN_OPEN_PAGES.format(roles=', '.join(roles))}" if roles else ""
        return f"\n\n{REVIEW_YOURS}{pages}"
