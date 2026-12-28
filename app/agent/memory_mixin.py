"""The project's memory (`app.memory`): what an agent is briefed with and what it no longer
is given, remember / recall; and, beside them in the runner, the user's note on a turn's
notebook (`note_from_user`) and an agent's turn on a message (`_reply_turn`) - `MemoryMixin`.
"""

import asyncio
import contextlib
import re
from dataclasses import replace
from typing import TYPE_CHECKING

from sqlalchemy import func, literal_column, select
from sqlalchemy.orm import Session

from app import memory as kept
from app.agent import chat_candidates
from app.agent.ctx import TERMINAL, Ctx, announce_memory
from app.agent.summary import _hand_on
from app.agent.words import (
    ANSWER_TOOLS,
    runs_commands,
)
from app.db.models import (
    Agent,
    Conversation,
    Memory,
    Message,
    Project,
    Run,
    ToolCall,
    now,
    project_of,
)
from app.judge import injection
from app.memory import earlier, knows, learned
from app.shapes.serialize import message_out
from app.teams import handoff
from app.teams.roles import LEARN, LOOKUP, find_role, title_of
from app.teams.team import quoted
from app.toolbox.tools import ToolError, parse_arguments
from app.workspace import Workspace, WorkspaceError, koloni, project_map

if TYPE_CHECKING:
    from app.agent import AgentRunner

# Told to an agent of a check role that is sent on by a message, before FINDINGS_PROMPT: its newest
# look is what stands on record (`_found`), and a question to it is no look.
LOOK_AGAIN = (
    "You reported on this work before. Where the message has you look at it again, end your report "
    "with all that is wrong now, also what you found before and is not mended: it takes the place "
    "of your earlier findings. Where it only asks you something, answer it with no Findings "
    "section, not even `Findings: none`: then what you found before stands."
)


class MemoryMixin:
    """The project's memory in the runner: briefing, remember, recall; the user's note on a
    notebook; a turn on a message."""

    # --- the project's memory ---------------------------------------------------

    def _project(self: "AgentRunner", session, cid: str) -> Project | None:
        """The project of chat `cid`; None for a chat with none."""
        return session.scalar(
            select(Project)
            .join(Conversation, Conversation.project_id == Project.id)
            .where(Conversation.id == cid)
        )

    def _work_of(self: "AgentRunner", session: Session, ctx: Ctx) -> str | None:
        """What an agent is on: its task; the Orchestrator's is the user's message of the turn."""
        return (
            ctx.task
            if ctx.depth > 0
            else session.scalar(
                select(Message.content)
                .where(Message.run_id == ctx.run_id, Message.role.in_(("user", "trigger")))
                .order_by(Message.created_at, literal_column("messages.rowid"))
                .limit(1)
            )
        )

    def _briefing(self: "AgentRunner", ctx: Ctx, can_recall: bool) -> tuple[str, list[str] | None]:
        """What the project's memory adds to this agent's instructions, and the facts given in
        it: returns (text, facts). The text holds, in order: for the Orchestrator, or an agent in
        a part, the folder's own instructions (AGENTS.md, else CLAUDE.md), with a list of the
        project's documents for an Orchestrator that can read files and, for an agent in a part,
        the part's instructions and where it works; then the user's rules and what the project
        learned - the Orchestrator the newest of it, another agent what its work names the subject
        of (`kept.briefing`); what the project's last agents
        on this work did and left (`handoff`; for an Orchestrator, in a new conversation only, with
        the project's last commits read off git). Its work is its task and role for a sub-agent; the
        Orchestrator's is the user's message of the turn. Looking the rest up is spoken of only to
        an agent that is offered `recall` in that request (`can_recall`). It is read when the agent
        takes its first step and the same from then on, so that the prompt's cache holds and what is
        learned meanwhile is the next answer's; the facts come back only the first time -
        for `_briefed_with`, once the request they are in has been built - and are None
        after that."""
        if ctx.agent_id in self._briefed:
            return self._briefed[ctx.agent_id], None
        with self._factory() as session:
            project = self._project(session, ctx.cid)
            if project is None:
                return "", []
            work = self._work_of(session, ctx)
            # (a sub-agent's role names the work too, so that the user's words at
            # a card on a role's work reach its next agent - "feedback: Reviewer".)
            said, given = kept.briefing(
                session,
                project,
                f"{ctx.role} {work or ''}" if ctx.depth > 0 else work or "",
                can_recall,
                lead=ctx.depth == 0,
            )
            handed, from_ids = "", []
            # (Not to a speaker in a discussion: it has no task of its own there.)
            if (
                not ctx.continues_id
                and not ctx.discussion
                and (
                    ctx.depth > 0
                    or session.scalar(
                        select(Run.id)
                        .where(Run.conversation_id == ctx.cid, Run.id != ctx.run_id)
                        .limit(1)
                    )
                    is None
                )
            ):
                # What the project's last agents on this work did and left, after the user's
                # rules and the memory's facts (data after instructions); a new conversation's
                # Orchestrator gets the last of them whatever they did. Not to an agent that
                # goes on from itself: its chain has it.
                handed, from_ids = handoff.earlier_on(
                    session,
                    project,
                    work if ctx.depth > 0 else None,
                    ctx.part,
                    handoff.paths_in(work or ""),
                    ctx.cid,
                )
                if ctx.depth == 0:
                    # ...and the project's last commits, read off git (no git: nothing).
                    handed = "\n\n".join(
                        p for p in (handed, handoff.commits(project.root_path)) if p
                    )
            self._handed_from[ctx.agent_id] = from_ids
            said = "\n\n".join(p for p in (said, handed) if p)
            if ctx.depth == 0 or ctx.part:
                # The Orchestrator is given the folder's AGENTS.md or CLAUDE.md, read only;
                # an agent in a part of the project map that too, then the part's, and where it is.
                # shortcut: a CLI that reads the file itself is given it twice; leave it out
                # for that CLI if the doubled size is met.
                # shortcut: a part's test command is the map's only once the turn's map is made
                # (an Orchestrator's first step does not wait for it), else "none known"; wait for
                # it if Orchestrators in a part miss it.
                # The Orchestrator is told which documents there are, to read on need;
                # a sub-agent has its task's context. (Their headings are the repository's.)
                docs = (
                    project_map.documents(project.root_path)
                    if (ctx.depth == 0 and "read_file" in ctx.tools)
                    else ""
                )
                said = "\n\n".join(
                    p
                    for p in (
                        koloni.instructions(project.root_path),
                        injection.noted(docs, "agent") if docs else "",
                        *(
                            (
                                koloni.instructions(project.root_path, ctx.part),
                                project_map.told(
                                    ctx.part,
                                    self._map_now(ctx),
                                    runs_commands(ctx.model, ctx.tools),
                                    chat=ctx.depth == 0,
                                ),
                            )
                            if ctx.part
                            else ()
                        ),
                        said,
                    )
                    if p
                )
            return said, given

    def _briefed_with(self: "AgentRunner", ctx: Ctx, said: str, given: list[str]) -> None:
        """The briefing is in a request for this agent: from here on it is what the agent
        was given, and its record says so - also when that is nothing, whatever the
        record said before."""
        self._briefed[ctx.agent_id] = said
        self._given[ctx.agent_id] = list(given)
        handed = self._handed_from.get(ctx.agent_id) or None
        with self._factory() as session:
            on_record = session.execute(
                select(Agent.facts_given, Agent.handed_from).where(Agent.id == ctx.agent_id)
            ).first()
        if on_record is None or tuple(on_record) != (given, handed):
            self._set_agent(ctx.cid, ctx.agent_id, facts_given=given, handed_from=handed)

    def _no_longer_given(self: "AgentRunner", ctx: Ctx) -> list[str]:
        """A briefing does not stay true by default, and neither does what `recall`
        returned. Before each step of an agent, the facts it was given and the records it
        looked up are looked at again - those and no others; nothing new is ever added to
        work that has begun. For each that no longer stands (its source changed, the
        user removed it) the agent is told so, once: the words go into its conversation
        and are returned as it will read them."""
        watched = self._given.get(ctx.agent_id) or []
        looked_up = self._looked_up.get(ctx.agent_id) or {}
        if not watched and not looked_up:
            return []
        with self._factory() as session:
            project = self._project(session, ctx.cid)
            # Looked at where the agent works: in its working copy, once it has one.
            told = (
                kept.withdrawn(session, project, watched, looked_up, self._ws(ctx).root)
                if project
                else {}
            )
            if not told:
                return []
            rows = [
                Message(
                    conversation_id=ctx.cid,
                    run_id=ctx.run_id,
                    agent_id=ctx.agent_id,
                    role="memory",
                    content=words,
                    status="complete",
                    delivered_at=now(),
                )
                for words in told.values()
            ]
            session.add_all(rows)
            session.commit()
            payloads = [message_out(row) for row in rows]
        if watched:
            self._given[ctx.agent_id] = [fact for fact in watched if fact not in told]
        for record_id in told:
            looked_up.pop(record_id, None)
        for payload in payloads:
            self.bus.emit(ctx.cid, ctx.run_id, "message.created", payload)
        return list(told.values())

    def _has_read(
        self: "AgentRunner", session, ctx: Ctx, ws: Workspace, source: "kept.Source"
    ) -> bool:
        """Whether read_file showed this agent these lines of the file in this turn."""
        seen: set[int] = set()
        for arguments, result in session.execute(
            select(ToolCall.arguments, ToolCall.result).where(
                ToolCall.agent_id == ctx.agent_id,
                ToolCall.run_id == ctx.run_id,
                ToolCall.name == "read_file",
                ToolCall.status == "succeeded",
                ToolCall.origin == "koloni",
            )
        ):
            try:
                path = ws.rel(ws.resolve(parse_arguments(arguments).get("path") or ""))
            except (ToolError, WorkspaceError, OSError, ValueError):
                continue
            shown = re.search(
                r"\[showing lines (\d+)-(\d+) of \d+\]\s*(?:\[the file: [^\]]*\]\s*)?"
                r"(?:\[(?:Counted by )?KOLONİ: [^\]]*\]\s*)*$",
                result or "",
            )
            if shown and path.casefold() == source.path.casefold():
                seen.update(range(int(shown[1]), int(shown[2]) + 1))
        return all(line in seen for line in range(source.start, source.end + 1))

    def _remember(self: "AgentRunner", ctx: Ctx, ws: Workspace, args: dict) -> str:
        """An agent writes down what it learned; returns what it is told. The model's part is the
        words, the subject, the kind and the lines; who, when, in which turn and the digest are
        KOLONİ's, and secrets are masked. No card: the chat says "Learned: …", with See and Undo.
        A sentence that rests on lines of a file names them as they read where the agent works
        (`ws`: its copy, if it has one) and says how they were checked (`checked_how`): read with
        read_file in this turn, changed in it, or not seen by KOLONİ. While they read differently in
        the project - work not taken in yet - it is given to nobody unasked (`learned.stands`).
        ToolError where refused. Nothing here waits (no await): checked and written in one go."""
        try:
            asked = kept.plan_remember(args)
            source, checked = None, None
            with self._factory() as session:
                project = project_of(session, session.get_one(Conversation, ctx.cid))
                if project is None:
                    raise ToolError("this chat has no project to remember anything of")
                project_id = project.id
                if asked.file is not None:
                    source = kept.read_source(
                        str(ws.root), asked.file, asked.start or 1, asked.end or asked.start or 1
                    )
                    # (What a CLI reads with its own tools KOLONİ does not see, nor lines no
                    # read_file of this agent showed in this turn: kept, marked not seen.)
                    checked = (
                        kept.CHANGED_HERE
                        if kept.changed_in_turn(session, ctx.folder, ctx.run_id, source.path)
                        or not learned.same_in(ctx.folder, source)
                        else kept.READ_HERE
                        if self._has_read(session, ctx, ws, source)
                        else kept.NOT_SEEN
                    )
                asked = learned.hidden(asked, project.pass_env)
                if args.get("again") is not True:
                    gone = learned.removed(session, project_id, asked)
                    if gone is not None:
                        raise ToolError(gone)
                note = kept.keep_note(
                    session,
                    project_id,
                    asked,
                    agent_id=ctx.agent_id,
                    run_id=ctx.run_id,
                    conversation_id=ctx.cid,
                    source=source,
                    checked_how=checked,
                )
                told = learned.told(session, note, ctx.folder)
                # (KOLONİ's own facts of the candidates it speaks of, by code: `around.Around.ways`)
                ways = chat_candidates.tried(self, session, ctx, asked.kind, asked.about_key)
                told += chat_candidates.KEPT_TOLD if ways else ""
                # (a Windows path as it is written: not each `\\` twice)
                line = "Learned: " + quoted(note.text).replace("\\\\", "\\")
                note_id = note.id
        except kept.Refused as exc:
            raise ToolError(str(exc)) from None
        said = {"memory": [note_id], **({"ways": ways} if ways else {})}
        self._koloni_line(ctx.cid, ctx.run_id, line, said)
        self.bus.emit(ctx.cid, ctx.run_id, "memory.changed", {"project_id": project_id})
        announce_memory(self._factory, self.bus, project_id, but=ctx.cid)
        return told

    def _recall(self: "AgentRunner", ctx: Ctx, args: dict) -> tuple[str, list[str], bool]:
        """An agent looks in the project's memory (and the linked projects'), and in what was
        said in the project's earlier turns (`app.memory.earlier`: the turns that are over, so
        never this one) - not there where it opens one sentence by its id. What it gets back is
        data - and a record of the memory is watched from here on like what the agent was given
        when it started (`_no_longer_given`). Returns it, the ids of the records in it, and whether
        it was one opened by its id."""
        try:
            query = kept.plan_recall(args)
        except kept.Refused as exc:
            raise ToolError(str(exc)) from None
        with self._factory() as session:
            project = self._project(session, ctx.cid)
            if project is None:
                return kept.NOTHING, [], False
            # The linked projects too.
            also = kept.also(session, project)
            # (the agent's work orders what is found, among equals; it never matches.)
            found, shown = kept.looked_up(
                session, project, query, self._work_of(session, ctx) or "", also
            )
            opened = learned.by_id(session, [project.id, *also.linked], query) is not None
            if not opened:
                found += "\n\n" + earlier.told(session, project.id, query, also)
        # As it was shown last. What the briefing gave is watched already.
        given = self._given.get(ctx.agent_id) or []
        self._looked_up.setdefault(ctx.agent_id, {}).update(
            {record: state for record, state in shown.items() if record not in given}
        )
        return found, list(shown), opened

    def _from_memory(self: "AgentRunner", ctx: Ctx, ids: list[str]) -> None:
        """KOLONİ's line in the chat on the sentences the Orchestrator looked up, with See on the
        page: once an answer for the same ones."""
        with self._factory() as session:
            found = session.scalars(select(Memory).where(Memory.id.in_(ids)))
            rows = {one.id: one for one in learned.clean(session, list(found))}
            named = [kept.one_line(rows[one].about or rows[one].text) for one in ids if one in rows]
        if named:
            said = ", ".join(quoted(one) for one in named)
            self._koloni_line(ctx.cid, ctx.run_id, f"{learned.FROM_MEMORY}{said}", {"memory": ids})

    async def _look_up(self: "AgentRunner", ctx: Ctx, name: str, args: dict) -> str:
        """One look-up for the agent: recall looks in what the agent holds - the project's memory
        and its earlier turns (`_recall`) where its role has recall, then the pages of the
        knowledge its role uses (`_lookup`, its
        `topic`) where it has lookup. Called as lookup (the tool's earlier name) it looks in
        those pages alone, as it did. ToolError where neither is available to the role.
        shortcut: a later turn is shown such a recall as counts (`memory.looked_up_earlier`), its
        pages' "- " lines counted as excerpts; count the pages apart if that misleads."""
        query = args.get("query", args.get("question"))
        memory = name == "recall" and "recall" in ctx.tools
        pages = LOOKUP in self._now(ctx) or name == LOOKUP  # (lookup: its own refusal where none)
        if not (memory or pages):
            raise ToolError(f"recall is not available to the {ctx.role} role here")
        said = []
        if memory:
            # (In a thread: it reads the memory and the index of earlier turns.)
            found, ids, opened = await asyncio.to_thread(self._recall, ctx, {"query": query})
            said.append(found)
            if ids and ctx.depth == 0:
                self._from_memory(ctx, ids)
            pages = pages and not opened
        if pages:
            try:
                said.append(
                    await self._lookup(ctx, {"question": query, "topic": args.get("topic")})
                )
            except ToolError as exc:  # (what the memory found stands: the pages' refusal after it)
                if not said:
                    raise
                said.append(f"Your knowledge's pages: {exc}")
        return "\n\n".join(said)

    def note_from_user(self: "AgentRunner", run_id: str, content: str) -> dict | str:
        """The user writes on a turn's notebook; the reason, when the turn is not one
        that can be written on. ToolError when the note does not fit the notebook's room."""
        with self._factory() as session:
            run = session.get_one(Run, run_id)
            cid, status = run.conversation_id, run.status
        if status in TERMINAL:
            return "this work is over: its notebook is closed"
        if status == "queued":
            return "this work has not started yet"
        return self._write_note(run_id, cid, None, content)

    async def _reply_turn(
        self: "AgentRunner",
        ctx: Ctx,
        target: Ctx,
        kind: str,
        body: str,
        koloni: bool = False,
        left: str | None = None,
        let_go: bool = False,
    ) -> tuple[str, str]:
        """Run `target`'s turn on a message from `ctx`: it goes on with its work (`kind`
        "continue") or answers ("answer"); returns (status, result) as the sender is told it.
        `koloni`: the words are KOLONİ's own (a Go on), not the opener's - told as a nudge, no
        message between agents, not counted against the turn's. `left`: the id of the note it was
        left (`app.agent.message_modes`), its message - read in this turn, once. `let_go`: the
        Orchestrator's wait for it is let go by a question (`lead_questions.reply_turn`), so it can
        hear one asked in it."""
        with self._factory() as session:
            record = session.get_one(Agent, target.agent_id)
            previous = record.status
            # (an expert's web search is for answering - its only work.)
            searches = bool(
                (
                    knows.known_here(
                        session,
                        find_role(session, target.role, target.cid),
                        (session.get_one(Conversation, target.cid).project_id),
                    )
                    or {}
                ).get("search_answering")
            )
            last_call = session.scalar(
                select(func.max(ToolCall.seq)).where(ToolCall.run_id == ctx.run_id)
            )
            # (Its reply: what it says after its last message so far.)
            inbound_id = (
                session.scalar(
                    select(Message.id)
                    .where(Message.agent_id == target.agent_id)
                    .order_by(Message.created_at.desc(), literal_column("messages.rowid").desc())
                    .limit(1)
                )
                if koloni or left is not None
                else None
            )
            looks = kind == "continue" and self._tells_findings(session, target)
        now_on = self._role_now(target)
        if looks:
            now_on = replace(now_on, instructions=f"{now_on.instructions}\n\n{LOOK_AGAIN}")
        inbound_id = self._reply_turn_send(ctx, target, body, koloni, inbound_id, left)

        turn = replace(now_on, calls_from=last_call or 0, in_turn=True)
        if kind == "answer":
            turn = replace(
                turn,
                answering=True,
                own_calls=set(),
                # (learn too: its cost is held by `_learn`'s own checks and the token limits)
                tools=tuple(
                    t
                    for t in target.tools
                    if t in ANSWER_TOOLS or t == LEARN or searches and t == "web_search"
                ),
            )
        if kind == "answer":
            self._answering[target.agent_id] = previous
        # The sender goes nowhere until the turn is over (`app.workspace.claims`).
        self.claims.awaiting(ctx.agent_id, target.agent_id)
        # (the Orchestrator waits in it and hears no question of it now: `lead_questions.hears`)
        waited = left is None and not ctx.depth and not let_go
        if waited:
            self._waited_on.add(target.agent_id)
        began, found = False, None
        try:
            async with self._working(turn):
                began = True
                self._reply_turn_start(ctx, target, kind)
                self._in_reply.add(target.agent_id)
                status, error = await self._run_child(turn)
            reply = self._last_text(
                target.agent_id, final_only=status == "completed", after=inbound_id
            )
            left_out = ""
            if kind == "continue":
                done: dict = {"status": status, "error": error, "ended_at": now()}
                if reply:
                    done["report"] = reply
                # (Its newest look stands; one cut short, or no look at all, takes nothing back.)
                found = self._found(turn, reply) if status == "completed" else None
                done |= {} if found is None else {"findings": found}
                # What it changed in this turn is taken into the project like the rest.
                left_out = await self._take_in(
                    target, status, lambda: self._set_agent(ctx.cid, target.agent_id, **done)
                )
        except asyncio.CancelledError:
            # Its own calls in this turn, as a session's end closes them (`_settle_session`):
            # cut off from above too (its opener's call given up on), when no Stop closes them.
            with contextlib.suppress(Exception):
                self._interrupt_open_calls(
                    turn.run_id, turn.cid, turn.agent_id, turn.calls_from, turn.own_calls
                )
            if kind == "continue" and not began:  # (cut in line for its place: over, as it was)
                self._set_agent(ctx.cid, target.agent_id, status=previous)
            raise
        finally:
            self._in_reply.discard(target.agent_id)
            if waited:
                self._waited_on.discard(target.agent_id)
            self.claims.returned(ctx.agent_id, target.agent_id)
            if kind == "answer":
                # It only answered: it is what it was, also when Stop cut the answer short.
                self._answering.pop(target.agent_id, None)
                self._set_agent(ctx.cid, target.agent_id, status=previous)
        if left_out:
            reply = f"{reply}\n\n{left_out}" if reply else left_out

        status, result = self._reply_turn_result(ctx, target, kind, status, error, reply)
        return status, result + _hand_on(found)

    def _reply_turn_send(
        self: "AgentRunner", ctx: Ctx, target: Ctx, body: str, koloni: bool, inbound_id, left=None
    ):
        """`_reply_turn`: the words handed to it - KOLONİ's as a nudge, else a message between
        agents (its id: where its reply begins) - the note it was `left`, handed now."""
        if koloni:
            self._nudge(target, body)
        else:
            if left is None:
                inbound_id = self._send(ctx, target, body, delivered=True)
            else:  # (handed now: last in its history, its reply what it says after its last row)
                with self._factory() as session:
                    note = session.get_one(Message, left)
                    note.delivered_at = note.created_at = now()
                    session.commit()
                self._left.get(ctx.run_id, set()).discard(left)  # (its turn's row: counted now)
            self._channel(ctx, ctx.agent_id, target.agent_id, "message", body)
            # Read by it in its turn, with the note (`_from`): the user is told here -
            # but not of the word of the agent it works for.
            if not self._is_above(ctx.agent_id, target):
                self._orders(target, "agent", f"a message from {title_of(ctx.name)}", body)
        return inbound_id

    def _reply_turn_start(self: "AgentRunner", ctx: Ctx, target: Ctx, kind: str) -> None:
        """`_reply_turn`, in its place: it is at work - going on, with its copy given back
        first where one is kept for it."""
        if kind == "continue":
            self._set_agent(ctx.cid, target.agent_id, status="running", error=None, ended_at=None)
            # (Only its own: a sub-agent leaves its Orchestrator's be.)
            owner = self._copy_owner(target) or target.agent_id
            if owner == target.agent_id and owner not in self._copies:
                if back := self._give_back(owner):
                    self._copies[owner] = back  # (before it reads anything)
                    self._given_back.add(owner)
                else:
                    self._goes_on_branch(target, owner)  # (its branch, or a new one)
        else:
            self._set_agent(ctx.cid, target.agent_id, status="running")

    def _reply_turn_result(
        self: "AgentRunner", ctx: Ctx, target: Ctx, kind: str, status: str, error, reply
    ) -> tuple[str, str]:
        """`_reply_turn`: its reply as its sender is told it - or why there is none."""
        if status == "completed":
            said = reply or "(it gave no answer)"
            self._channel(ctx, target.agent_id, ctx.agent_id, "reply", said)
            return "succeeded", f"{title_of(target.name)} replied:\n\n{said}"
        result = f"{title_of(target.name)} could not reply: {self._told(target.agent_id, error)}"
        if reply:
            result += f"\n\nWhat it said last:\n{reply}"
        if kind == "continue":
            result += self._room(target)
        self._channel(ctx, target.agent_id, ctx.agent_id, "reply", result)
        return "failed", result
