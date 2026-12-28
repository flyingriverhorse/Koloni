"""The role and knowledge tools (`_create_role`, `_lookup`, `_learn`), the channel between agents
and a turn's last answer - `RoomsMixin`. The class
keeps the name of the rooms it once ran; there are none now: a discussion lets agents talk, and
sub-agents work at once."""

import asyncio
import contextlib
import itertools
import re
from collections.abc import Callable, Collection, Iterable
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

from pydantic import ValidationError
from sqlalchemy import Select, literal_column, or_, select, text
from sqlalchemy.orm import Session

from app import memory as kept
from app.agent import chat_roles, plan_document
from app.agent.ctx import Ctx
from app.agent.spawn_mixin import role_model
from app.agent.words import NOT_WORK
from app.api.usage import over_limit
from app.db.models import (
    ChannelMessage,
    Conversation,
    Message,
    ProjectKnowledge,
    Provider,
    Role,
    Run,
    ToolCall,
)
from app.db.settings_models import app_settings
from app.llm.model_client import ModelUnavailable
from app.llm.providers import NotListed, allowed, ask_once, mode_of, per_token
from app.memory import knowledge, knows
from app.shapes.schemas import Knowledge
from app.shapes.serialize import (
    channel_message_out,
    message_out,
)
from app.teams.roles import (
    LEAD,
    LEARN,
    LOOKUP,
    check_name,
    check_tools,
    find_role,
    free_name,
    grants,
    landing_kind,
    name_taken,
    title_of,
    tools_off,
)
from app.toolbox.tools import ToolError

if TYPE_CHECKING:
    from app.agent import AgentRunner

# The line, as the lead writes it: plain or in bold.
SAY_LINE = re.compile(r"^\*{0,2}Say:\*{0,2}\s*(.+)$")
# The most characters of it that are said (`_as_said`).
SAY_MOST = 1500
# A line at an answer's end that says nothing, or only waits for the rest of what the user is saying
# (`MAY_GO_ON`), as models write it: dots, a `Say:` line of dots or of nothing.
# The page has the same (`onlyWaits`, frontend/src/voice/speakable.ts).
_DOTS = re.compile(r"(?:\*{0,2}Say:\*{0,2} *)?(?:[\"'`*]{0,3}(?:\.\.|…)[.…]*[\"'`*]{0,3})?")
WAITS = "..."
# The tools that only write a sentence down and give nothing back to work with (`_last_text`).
# The page has the same (`answersOf`, frontend/src/chat/splitTurn.ts).
KEEPS = frozenset(
    {"post_note", "remember", "note_decision", "note_model", "suggest_preference", "suggest_role"}
)
_SENTENCE_END = re.compile(r"[.!?…][\"'”’)\]]*(?=\s)")


def _as_said(line: str, most: int = SAY_MOST) -> str:
    """A line to say, cut past `most` at the end of its last whole sentence, if it has one."""
    if len(line) <= most:
        return line
    ends = [found.end() for found in _SENTENCE_END.finditer(line[: most + 1])]
    return line[: ends[-1] if ends else most]


def _without_dots(answer: str) -> str:
    """`answer` without its end that only waits for the rest: "" where it is that alone; as it
    is where nothing of it does (`_DOTS`)."""
    lines = answer.rstrip().split("\n")
    kept = len(lines)
    while kept and _DOTS.fullmatch(lines[kept - 1].strip()):
        kept -= 1
    waits = any("." in line or "…" in line for line in lines[kept:])
    return "\n".join(lines[:kept]).rstrip() if waits else answer


def _waiting(session: Session, run_id: str, texts: list[Message]) -> list[Message]:
    """In a turn with words said aloud, those of its `texts` that waited for the rest: the dots
    are taken off what stands before them, and an answer that is they alone is `WAITS`."""
    said = session.scalars(select(Message).where(Message.run_id == run_id, Message.role == "user"))
    if not any(one.by_voice for one in said):
        return []
    found = [one for one in texts if _without_dots(one.content) != one.content]
    for message in found:
        message.content = _without_dots(message.content) or WAITS
    return found


def _unheard(session: Session, texts: list[Message]) -> list[str]:
    """The ids of those of a turn's `texts` that answer a first half the user went on after
    (`goes_on`) before anything was read to them, in order; [] in a turn where they did not.
    shortcut: "no wait, do not do that" does not take back a line already written - what is said
    is then as old as what stands in the chat; have the model say it all anew if that misleads."""
    ids = [one.id for one in texts]
    rows = select(Message).where(
        Message.run_id == texts[0].run_id, or_(Message.role == "user", Message.id.in_(ids))
    )
    found, goes_on = [], False
    for row in session.scalars(rows.order_by(Message.created_at, literal_column("messages.rowid"))):
        if row.goes_on:
            goes_on = True
        elif row.by_voice:  # (a new first half: what was before it was read, or stopped)
            found, goes_on = [], False
        elif row.role != "user":
            found.append(row.id)
    return found if goes_on else []


def _final_words(
    rows: Iterable[tuple[str, str]],
    calls_of: Callable[[str], set[str]],
    between: Collection[str],
) -> list[str]:
    """For `_last_text`, the parts of a finished agent's final answer, in order, read off its
    messages (id, words) from the last one back. `between`: those its CLI marked as said between its
    steps, passed over - with none of them an answer, the last of them. One that marks them marks
    its answer by that too: an empty message at the end is then no answer left out."""
    said: list[str] = []
    aside, passed = "", False
    for number, content in rows:
        calls = calls_of(number)
        works = bool(calls - KEEPS)
        if number in between:
            if said and works:
                break
            aside, passed = aside or content.strip(), True
            continue
        if said and (works or not calls and not passed):
            break
        passed = False
        if content or not between:
            said.insert(0, content.strip())
            if works and not content:
                break
    # (What a later part says whole is not said twice: a report written again after the call.)
    return [
        one
        for at, one in enumerate(said or [aside])
        if one and not any(one in later for later in said[at + 1 :])
    ]


def _answers(run_id: str, agent_id: str) -> Select[tuple[Message]]:
    """What the agent wrote in the turn's chat, the last first - not in a shared place (a
    discussion, a board or a room)."""
    return (
        select(Message)
        .where(
            Message.agent_id == agent_id,
            Message.run_id == run_id,
            Message.role == "assistant",
            Message.content != "",
            Message.discussion_id.is_(None),
            Message.board_post_id.is_(None),
            Message.room_post_id.is_(None),
        )
        .order_by(Message.created_at.desc(), literal_column("messages.rowid").desc())
    )


class RoomsMixin:
    """The part of the agent runner for the role and knowledge tools, the channel between agents
    and the last answer of a turn."""

    def _channel(
        self: "AgentRunner",
        ctx: Ctx,
        sender: str,
        receiver: str,
        kind: str,
        content: str,
        record: str | None = None,
    ) -> str:
        """Put a message on the channel between agents (from `sender` to `receiver`, of `kind`) and
        tell the chat; its id. `record`: `ledger.did`'s line, where KOLONİ appended it to `content`
        - its own word, drawn as its record (`ChannelMessage.record`); never an agent's."""
        with self._factory() as session:
            message = ChannelMessage(
                run_id=ctx.run_id,
                from_agent_id=sender,
                to_agent_id=receiver,
                kind=kind,
                content=content,
                record=record,
            )
            session.add(message)
            session.commit()
            payload = channel_message_out(message)
        self.bus.emit(ctx.cid, ctx.run_id, "channel.created", payload)
        return payload["id"]

    @staticmethod
    def last_answer(
        session, run_id: str, agent_id: str, between: Collection[str] = ()
    ) -> Message | None:
        """What the agent last wrote in the turn's chat (`_answers`); None: nothing. `between`: its
        messages said between its steps (`_commentary`), taken only where it wrote nothing else.
        shortcut: a plan and the `Say:` line are read so, in the turn itself. What reads the record
        later (recall, a comparison, what a candidate ended on, the page) takes the last message as
        it is: commentary where Codex ends on that, not seen live; mark the row (a migration) then.
        """
        texts = session.scalars(_answers(run_id, agent_id)).all()
        return next((one for one in texts if one.id not in between), texts[0] if texts else None)

    def _take_plan(self: "AgentRunner", run_id: str, ctx: Ctx, strongest: bool) -> None:
        """A plan turn's last answer is its plan, put before the user to decide on - or, where it
        is none by its shape (`is_plan`), the last before it that is (seen live, gpt-6-luna: asked
        on after its plan, it wrote that it could not change files, and that stood on the card).
        None written, there is nothing to approve: the turn ends as any other."""
        with self._factory() as session:
            run = session.get_one(Run, run_id)
            between = self._commentary.get(ctx.agent_id, ())
            message = self.last_answer(session, run_id, ctx.agent_id, between)
            if message is None:
                return
            texts = [message, *session.scalars(_answers(run_id, ctx.agent_id))]
            listed = (one for one in texts if plan_document.is_plan(one.content))
            run.plan = {
                "text": next(listed, message).content,
                "status": "proposed",
                "model_id": run.model_id,
                "strongest": strongest,
                "why": None,
            }
            session.commit()

    @staticmethod
    def _says_by_habit(session: Session, run: Run, lines: list[str]) -> bool:
        """Whether a last `Say:` line nobody asked for is the one the chat's model was asked for
        in an earlier turn - not one of a code block left open."""
        fences = sum(line.lstrip().startswith(("```", "~~~")) for line in lines)
        earlier = select(Message.id).where(
            Message.conversation_id == run.conversation_id, Message.spoken.is_not(None)
        )
        return fences % 2 == 0 and session.scalar(earlier.limit(1)) is not None

    def _take_say(self: "AgentRunner", run_id: str, ctx: Ctx) -> None:
        """In a turn whose message asked for it, the `Say:` line that ends the Orchestrator's last
        answer is taken off the written answer into the message's `spoken` (`_as_said`). Off its
        texts before that one too: nobody read those aloud. Where the user went on before they
        could be read (`_unheard`), they are said first.
        Not asked for, in a chat where one was taken before, a model goes on writing it: only the
        label goes, the words stay in the answer (nothing was said aloud).
        Only a last line: nothing is cut out of the middle, and an Orchestrator that wrote none
        leaves it empty. Not taken, it is not lost: the turn is over all the same, the line in the
        answer. One that only waits for the rest of what the user says has none (`_waiting`)."""
        with contextlib.suppress(Exception), self._factory() as session:
            run = session.get(Run, run_id)
            if run is None:
                return
            texts, says = list(session.scalars(_answers(run_id, ctx.agent_id))), {}
            taken = _waiting(session, run_id, texts)
            # (dots stand for no answer: the one before them is the turn's last)
            answers = [one for one in texts if not (one in taken and one.content == WAITS)]
            for message in texts:
                lines = message.content.rstrip().split("\n")
                said = SAY_LINE.match(lines[-1].strip())
                if said is None or not (run.spoken or self._says_by_habit(session, run, lines)):
                    continue
                line = said[1].strip()
                # (An Orchestrator that wrote that line alone: it is its answer, too.)
                if run.spoken:
                    message.content = "\n".join(lines[:-1]).rstrip() or line
                    says[message.id] = line
                else:
                    message.content = "\n".join([*lines[:-1], line])
                taken.append(message)
            if says:  # (what is said is cut, the last text's the last; the answers are not)
                between = self._commentary.get(ctx.agent_id, ())
                last = next((one for one in answers if one.id not in between), answers[0])
                own = _as_said(says.pop(last.id, ""))
                before = " ".join(says[one] for one in _unheard(session, texts) if one in says)
                before = _as_said(before, max(0, SAY_MOST - len(own) - 1))
                texts[0].spoken = " ".join(filter(None, (before, own))) or None
            session.commit()
            for message in reversed(texts):
                if message in taken or message.spoken:
                    self.bus.emit(ctx.cid, run_id, "message.completed", message_out(message))

    def _last_text(
        self: "AgentRunner", agent_id: str, final_only: bool, after: str | None = None
    ) -> str:
        """What an agent has to show for its work.

        For one that finished, its final answer and nothing else: what it said along
        the way is not a report. Its final answer begins where its work ended: what it wrote in a
        step whose only calls keep a sentence (`KEEPS`), with nothing but such steps after it, is
        of it (seen live, haiku: the report and `remember` in one step, then "I changed no
        files", which alone was the report). For one cut short, the last thing it said. With
        `after`, only what it wrote since that message counts.
        shortcut: a word before such a call ("Let me note that") stands over the report too; have
        the model hand its report back if that misleads.
        """
        query = select(Message.id, Message.role, Message.content).where(
            Message.agent_id == agent_id,
            # (what another agent wrote to it, too: an answer before it is not this one's)
            Message.role.in_(("assistant", "agent")),
            Message.discussion_id.is_(None),  # said to a discussion, not reported
        )
        with self._factory() as session:
            if after is not None:
                since = session.execute(
                    text("SELECT rowid FROM messages WHERE id = :id"), {"id": after}
                ).scalar_one()
                query = query.where(literal_column("messages.rowid") > since)
            found = session.execute(
                query.order_by(Message.created_at.desc(), literal_column("messages.rowid").desc())
            ).all()
            if not final_only:
                said = (row.content.strip() for row in found if row.role == "assistant")
                return next(filter(None, said), "")
            # (a note that came after its last words is passed by)
            its = itertools.dropwhile(lambda row: row.role == "agent", found)
            rows = [
                (row.id, row.content)
                for row in itertools.takewhile(lambda row: row.role != "agent", its)
            ]

            def calls_of(number: str) -> set[str]:
                return set(
                    session.scalars(select(ToolCall.name).where(ToolCall.message_id == number))
                )

            return "\n\n".join(_final_words(rows, calls_of, self._commentary.get(agent_id, ())))

    def _create_role(self: "AgentRunner", ctx: Ctx, args: dict) -> tuple[str, str]:
        """Create a role for this chat and record what it was given."""
        description, instructions = args.get("description", ""), args.get("instructions", "")
        if not isinstance(description, str) or not isinstance(instructions, str):
            raise ToolError("description and instructions must be strings")
        name, tools, known = self._create_role_args(args)
        with self._factory() as session:
            chat = session.get_one(Conversation, ctx.cid)
            project_id = chat.project_id
            if known and (needs := knowledge.web_tools(known) & tools_off(session)):
                raise ToolError(f"{', '.join(sorted(needs))} is switched off on the Tools page")
            if existing := name_taken(session, name, ctx.cid):
                raise ToolError(f"there is already a role named {existing.name}")
            name = free_name(session, name)
            if known and (taken := knows.folder_taken(session, project_id, known)):
                raise ToolError(taken)  # (and its knowledge's folder)
            role = Role(
                name=name,
                chat_id=ctx.cid,
                description=description.strip(),
                instructions=instructions.strip(),
                tools=tools,
                created_by_agent=True,
                kind=landing_kind(session, "plan") if known else landing_kind(session),
            )
            chat_roles.give(session, ctx, role, args, known)
            if args.get("model") is not None:
                role_model(session, role, chat, args["model"], self._caps(ctx))
            if known:
                row = ProjectKnowledge(project_id=project_id, **knows.columns_of(known))
                session.add(row)
                session.flush()
                role.knows = [{"knowledge_id": row.id, "mode": knows.FULL}]
            session.add(role)
            note = chat_roles.row(session, ctx, role)
            session.commit()
            payload = message_out(note)
            tools = role.tools
        self.bus.emit(ctx.cid, ctx.run_id, "message.completed", payload)
        return "succeeded", (
            f'created role "{name}" with tools: {", ".join(tools)}. '
            + ("It is an expert. " if known else "")
            + "Open a sub-agent in it with spawn_agent. Only this chat has it: once it did its "
            "job well and would help in other chats, or the user wants to keep it, propose it "
            "with suggest_role."
        )

    def _create_role_args(self: "AgentRunner", args: dict) -> tuple[str, list[str], dict | None]:
        """`_create_role`'s name, tools and what it knows (None: no expert), as they were checked;
        ToolError where one is refused."""
        try:
            name = check_name(args.get("name"))
            tools = check_tools(args.get("tools", []))
            # An expert - what it knows and where it reads it.
            known = (
                None
                if args.get("sources") is None and args.get("knows") is None
                else (
                    knowledge.checked(
                        Knowledge.model_validate(
                            {
                                "topic": args.get("knows") or name,
                                "sources": args.get("sources") or [],
                            }
                        ).model_dump()
                    )
                )
            )
        except ValidationError as exc:
            if not args.get("sources"):
                raise ToolError(
                    "sources: name at least one page or file it reads, or leave knows out"
                ) from None
            raise ToolError(f"knows and sources: {exc.errors()[0]['msg']}") from None
        except ValueError as exc:
            raise ToolError(str(exc)) from None
        works = set(tools) - NOT_WORK - {"notify"}  # (none: opening it would be refused)
        if not (works or known or args.get("servers")):
            raise ToolError("tools: give it at least one to work with, read_file for one")
        return name, tools, known

    def _knowledge_told(self: "AgentRunner", session: Session, ctx: Ctx, has: set[str]) -> str:
        """What an agent's instructions say of the project's knowledge: a sub-agent's own guide
        where its role is an expert here (`knowledge.brief`, as it is now: learned again a step ago,
        it is this one), and where every other is (`knows.map_of`). "" where nothing is learned."""
        role = find_role(session, ctx.role, ctx.cid)
        here, read_at = session.get_one(Conversation, ctx.cid).project_id, self._read_at(ctx)
        known = knows.known_here(session, role, here, read_at) if ctx.depth else None
        brief = known and knowledge.brief(ctx.root, known, LEARN in ctx.tools, ctx.tools)
        opens = [
            one for one in self._roles_open(session, ctx) if one is not role and one.name != LEAD
        ]
        others = knows.map_of(
            session,
            role,
            here,
            ctx.root,
            has,
            ctx.tools,
            read_at,
            known,
            opens if "spawn_agent" in has else None,
        )
        return "".join(f"\n\n{told}" for told in (brief, others) if told)

    def _read_at(self: "AgentRunner", ctx: Ctx) -> str | None:
        """The project's path, by which an agent in a working copy is told of a knowledge: nothing
        of it is put into the copy, and there it is read, never written - by KOLONİ's read tools
        (`Copy.left_out`) and a CLI's own (`_in_open_koloni`). None for one in the project."""
        return ctx.root if self._copy_of(ctx) is not None else None

    def _used(self: "AgentRunner", ctx: Ctx, mode: str | None = None) -> list[dict]:
        """The knowledge its role uses in `mode` (None: either) where it works, as dicts."""
        with self._factory() as session:
            role = find_role(session, ctx.role, ctx.cid)
            here = session.get_one(Conversation, ctx.cid).project_id
            read_at = self._read_at(ctx)
            return [
                knows.knowledge_of(row, read_at)
                for row in knows.used_here(session, role, here, mode)
            ]

    async def _lookup(self: "AgentRunner", ctx: Ctx, args: dict) -> str:
        """Answer the lookup tool: a question looked up in the pages of the knowledge its role uses
        here (`knows.looked_up`), as the role stands now - or in the one named by `topic`. ToolError
        where the role has no lookup tool, the question or topic is not text, or the role no longer
        uses any knowledge here."""
        if LOOKUP not in ctx.tools:  # (its tile is offered only where it uses a knowledge here)
            with self._factory() as session:
                role = find_role(session, ctx.role, ctx.cid)
                ticked = role is not None and LOOKUP in role.tools
            if not ticked:
                raise ToolError(f"lookup is not available to the {title_of(ctx.role)} role")
            none_here = f"the {title_of(ctx.role)} role uses no knowledge"
            raise ToolError(f"lookup is not available: {none_here} here")
        question, topic = args.get("question"), args.get("topic")
        if not isinstance(question, str) or not question.strip():
            raise ToolError("question: say what you want to know")
        if topic is not None and not isinstance(topic, str):
            raise ToolError("topic: a knowledge's topic, as text")
        if not (known := self._used(ctx)):
            raise ToolError(f"the {title_of(ctx.role)} role uses no knowledge here any more")
        # (In a thread: it reads every page each knowledge kept.)
        return await asyncio.to_thread(knows.looked_up, ctx.folder, known, question, topic)

    async def _learn(self: "AgentRunner", ctx: Ctx, args: dict) -> tuple[str, str]:
        """Run the learn tool: an expert reads its sources again and has its guide written - as
        Learn on its Knowledge tab, on the model it learns with, else its own. Returns
        ("succeeded", words); ToolError where the role has no sources to learn or learns only on the
        Memory page's sources, a web tool of its sources is switched off on the Tools page, it is
        learning already (`knowledge.begin`), it learned in this turn already on a model paid per
        token (`providers.per_token`; on any other as often as it is asked). Its plain GETs go on
        the user's leave for its sources (`app.memory.knowledge`; `_open_agent` gives it this only
        under an opener that makes web requests)."""
        with self._factory() as session:
            project = self._project(session, ctx.cid)
            role = find_role(session, ctx.role, ctx.cid)
            known = knows.known_here(session, role, project.id if project is not None else None)
            if known and role is not None and role.chat_id:
                maker = session.get(Role, role.maker_id)
                tools = grants(session, maker)[0] if maker else []
                if missing := knowledge.web_tools(known) - set(tools):
                    raise ToolError(f"the maker no longer has {', '.join(sorted(missing))}")
            if known is None:
                raise ToolError(f"the {title_of(ctx.role)} role has no sources to learn")
            # (Checked as it runs too: its sources may have changed since the step offered it.)
            if not knowledge.learns_itself(known):
                raise ToolError(
                    "this guide is learned only on the Memory page's sources: say yours is "
                    "old or not learned yet"
                )
            searching = knowledge.searching(app_settings(session))
            chosen, provider, model = self._learn_with(session, ctx, known)
            name, mode, key = provider.name, mode_of(provider), provider.api_key
            paid = per_token(provider)
        if switched := sorted(knowledge.web_tools(known) & self._off()):
            raise ToolError(
                f"nothing was learned: {', '.join(switched)} is switched off on the "
                "Tools page; only the user can switch it on"
            )
        try:
            added = knowledge.additions(args.get("add"))
        except ValueError as exc:
            raise ToolError(str(exc)) from None
        # On a model paid per token, once an answer (the owner, 18 Dec 2026, as for the advisor):
        # on a subscription, a plan or this machine as often as it is asked.
        once = (ctx.run_id, knowledge.folder_of(known))
        if paid and once in self._learned_now:
            raise ToolError("it learned in this turn already: answer from that guide")
        client = self.providers.client(provider, model) if chosen else self._model_of(ctx)
        try:
            knowledge.begin(ctx.folder, known)
        except knowledge.LearnError as exc:
            raise ToolError(str(exc)) from None
        if paid:
            self._learned_now.add(once)
        record = await self._learn_now(
            ctx, known, client, model, provider, name, mode, key, searching, added
        )
        return "succeeded", (
            f"{knowledge.said_of(record)}. Your guide, as written now, is in "
            "your instructions from your next step."
        )

    def _learn_with(
        self: "AgentRunner", session: Session, ctx: Ctx, known: dict
    ) -> tuple[dict | None, Provider, str | None]:
        """`_learn`'s model: the one chosen for its sources (and that provider), else its own - as
        (the choice or None, provider, model). ToolError where the provider is gone, or the chosen
        model is not listed or its provider is over its limit."""
        chosen = known.get("learn_with")
        provider = session.get(Provider, chosen["provider_id"] if chosen else ctx.provider_id or "")
        if provider is None:
            raise ToolError("the model it learns with is gone: the user chooses another")
        model = chosen["model_id"] if chosen else ctx.model_name
        if chosen:  # (a model of its own to learn with, held as the Knowledge tab holds it)
            try:
                allowed(provider, model)
            except NotListed as exc:
                raise ToolError(f"nothing was learned: {exc}") from None
            if over := over_limit(session, provider):
                raise ToolError(f"nothing was learned: the model it learns with is {over}")
        return chosen, provider, model

    async def _learn_now(
        self: "AgentRunner",
        ctx: Ctx,
        known: dict,
        client,
        model: str | None,
        provider: Provider,
        name: str,
        mode: str | None,
        key: str | None,
        searching,
        added,
    ):
        """`_learn`'s learning itself, begun by its caller: returns the record of what was learned.
        What its requests to the model spent is on this agent's record under the model asked.
        ToolError "nothing was learned" where learning fails or the model does not answer (the
        provider's key is hidden from the words); the learning is ended either way."""

        try:
            model = model or (await client.info()).model_id
            with self._factory() as session:  # (by the model that answers: a default too)
                price = knowledge.price_of(session, session.get_one(Provider, provider.id), model)
                write_in = kept.write_in(session, knowledge.GUIDE_KEPT)
                tree = knowledge.tree_limits(session)
            asking = SimpleNamespace(provider=name, provider_id=provider.id, model_name=model)

            async def ask(messages: list[dict]):
                answer = None
                try:
                    said, answer = await ask_once(
                        client, model, messages, **knowledge.most_written(client)
                    )
                    return said, answer
                finally:  # (what it spent is this agent's, under the model asked)
                    self._own_request(ctx, cast(Ctx, asking), mode, answer)

            # shortcut: written in the project, and its brief read there; in a working copy made
            # before it, `search` reads the parts as they were - read the copy's own
            # if that is met.
            record = await knowledge.learn(
                ctx.folder,
                known,
                ask,
                price,
                f"{name} · {model}",
                searching,
                added=added,
                # (nobody clicked: only what changed is written again)
                extend=False,
                write_in=write_in,
                tree=tree,
            )
        except knowledge.LearnError as exc:
            raise ToolError(f"nothing was learned: {exc}") from None
        except ModelUnavailable as exc:  # (one it may not run says why: `NotListed`)
            said = str(exc).replace(key, "[key]") if key else str(exc)
            knowledge.fail(ctx.folder, known, f"{name} isn't answering ({said})")
            raise ToolError(f"nothing was learned: {name} isn't answering ({said})") from None
        finally:
            knowledge.end(ctx.folder, known)
        return record
