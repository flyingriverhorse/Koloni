"""learn_source: the Orchestrator has a source learned in the background, as Learn on Memory's
sources does (`app.memory.learning`), and goes on. A line of KOLONİ's in the chat says how far it
is, with Stop, and how it ended, with See and Undo (`app.api.learnings`). Its end is a note of
KOLONİ's for the Orchestrator, left and woken for as a long command's is (`LongCommandMixin`)."""

import asyncio
import os
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from sqlalchemy import select

from app.agent.ci_watch_mixin import _till_done
from app.agent.ctx import Ctx
from app.api.usage import over_month
from app.db.models import Message, ProjectKnowledge
from app.llm.model_client import ModelUnavailable
from app.memory import knowledge, knows, learning
from app.shapes.schemas import Knowledge
from app.shapes.serialize import message_out
from app.toolbox.tools import ToolError
from app.workspace import Workspace, WorkspaceError, koloni

if TYPE_CHECKING:
    from app.agent import AgentRunner

NOT_HERE = (
    "learn_source is the Orchestrator's in an answer to the user's message, or one that woke for "
    "it, in a chat with a project folder"
)
NOTHING = "nothing was learned: {why}"
OVER = (
    "nothing was learned: KOLONİ is {over}. Tell the user so: they raise it in Settings › Limits "
    "and money, or learn it over the budget themselves on Memory › Sources"
)
LEARNING = (
    "KOLONİ is learning {topic} in the background, from {source}. Go on with other work or end "
    "your answer: when it ends, the result comes to you as a note or starts a new answer. Until "
    "then, never say that it is learned."
)
AGAIN = " The project had it already, under this name: it is learned again."
ENDED = "KOLONİ, of your learn_source: {topic}"
CLOSED = "KOLONİ closed while it was learning"
ANSWER_STOPPED = "KOLONİ stopped the answer that asked for it"
EVERY = 1.0  # seconds between two looks at how many pages are read
SOURCE_MOST = 2000  # characters (`Knowledge.sources`)


class AtWork(NamedTuple):
    """A learning at work: the answer that asked for it, what it learns, and its task."""

    run_id: str
    root: str
    known: dict
    knowledge_id: str
    made: bool
    task: asyncio.Task


def cut_off_said(session) -> None:
    """As KOLONİ starts: a line still learning was cut off by KOLONİ's own end. It says so, and a
    note tells the next answer (`KOLONIS_CUT`); none is woken."""
    at_work = Message.blocks["learning"]["status"].as_string() == "learning"
    for line in session.scalars(select(Message).where(Message.role == "koloni", at_work)).all():
        mark = line.blocks["learning"]
        line.content = f"Not learned: {CLOSED}"
        line.blocks = {"learning": {**mark, "status": "failed"}}
        session.add(
            Message(
                conversation_id=line.conversation_id,
                run_id=line.run_id,
                agent_id=mark["agent_id"],
                role="agent",
                content=f"{ENDED.format(topic=mark['topic'])} was not learned: {CLOSED}.",
                blocks={"learning_cut": mark["topic"]},
            )
        )


def _local(source: str) -> str:
    """The folder of a "folder: <path>" source; "" for another."""
    return source[len(knowledge.LOCAL) :].strip() if source.startswith(knowledge.LOCAL) else ""


def _count(known: dict, record: dict) -> str:
    """How much of its source a learning read."""
    read = sum(1 for one in record["pages"] if one["read"])
    what = "page" if knowledge.reads_web(known) and not knowledge.is_repo(known) else "file"
    return f"{read} {what}{'' if read == 1 else 's'}"


class LearnMixin:
    """`AgentRunner`'s part for learn_source."""

    def _learn_init(self: "AgentRunner") -> None:
        """`_lead_tools_init`'s part."""
        self._learnings: dict[str, AtWork] = {}  # (by its line's message)

    def _learn_offered(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether learn_source is this Orchestrator's: in a chat with a folder, in a turn whose end
        a note may wake an answer after (`_users_chain`; not an agy that only reads:
        `_lead_wakes`), and not switched off on the Tools page."""
        return (
            ctx.root is not None
            and not getattr(ctx.model, "reads", False)
            and self._users_chain(ctx.run_id)
            and "learn_source" not in self._off()
        )

    async def _learn_source(self: "AgentRunner", ctx: Ctx, call_id: str, args: dict) -> str:
        """The learn_source tool: the source read off what was named (`learning.source_of`), let
        through as reading it by hand would be (`_may_learn`), and learned as Learn on its card
        does - again, where the project has it already. One with no model of its own to learn with,
        that no role uses, learns with this Orchestrator's. ToolError says why nothing is."""
        if not self._learn_offered(ctx):
            raise ToolError(NOT_HERE)
        text, topic = args.get("source"), args.get("topic") or ""
        if not isinstance(text, str) or not text.strip():
            raise ToolError("missing required argument: source")
        if len(text) > SOURCE_MOST or not isinstance(topic, str):
            raise ToolError(f"source and topic: words, the source at most {SOURCE_MOST} characters")
        root = ctx.folder
        source = learning.source_of(text, root)
        ws = await self._may_learn(ctx, call_id, source)
        try:
            model = ctx.model_name or (await self._model_of(ctx).info()).model_id
        except ModelUnavailable as exc:
            raise ToolError(NOTHING.format(why=exc)) from None
        topic = " ".join(topic.split())[: learning.TOPIC_MOST] or learning.topic_of(source, root)
        with self._factory() as session:
            project = self._project(session, ctx.cid)
            if project is None:
                raise ToolError(NOT_HERE)
            if over := over_month(session):  # (over it only on the user's own click)
                raise ToolError(OVER.format(over=over))
            try:
                sent = Knowledge(topic=topic, sources=[source]).model_dump()
                known = knowledge.checked(sent, by_user=True, root=root)
                if folder := _local(known["sources"][0]):
                    ws.resolve(folder)  # (the folder it leads to is the one let through)
                row = learning.known_as(session, project.id, known)
                again = row is not None
                at = Path(root, koloni.FOLDER, knowledge.folder_of(known))
                made = not again and not os.path.lexists(at)
                if row is None:
                    row = ProjectKnowledge(project_id=project.id, **knows.columns_of(known))
                    session.add(row)
                    session.flush()
                if not row.learn_with and not learning.users(session, row):
                    row.learn_with = {"provider_id": ctx.provider_id, "model_id": model}
                known = knows.knowledge_of(row)
                mark = {"knowledge_id": row.id, "topic": row.topic, "agent_id": ctx.agent_id}
                line = Message(
                    conversation_id=ctx.cid,
                    run_id=ctx.run_id,
                    role="koloni",
                    content=f"Learning {row.topic}",
                    blocks={"learning": {**mark, "status": "learning"}},
                )
                session.add(line)
                session.flush()
                task = learning.start(self.providers, self._factory, session, row, project)
            except (ValueError, WorkspaceError, knowledge.LearnError) as exc:  # (none of it kept)
                raise ToolError(NOTHING.format(why=exc)) from None
            session.commit()
            payload = message_out(line)
            one = AtWork(ctx.run_id, root, known, row.id, made, task)
        self._learnings[payload["id"]] = one
        self.bus.emit(ctx.cid, ctx.run_id, "message.completed", payload)
        self._telling.add(watch := asyncio.create_task(self._learning(ctx, payload["id"], one)))
        watch.add_done_callback(self._telling.discard)
        said = LEARNING.format(topic=known["topic"], source=known["sources"][0])
        return said + (AGAIN if again else "")

    async def _may_learn(self: "AgentRunner", ctx: Ctx, call_id: str, source: str) -> Workspace:
        """A source held as this Orchestrator's own look at it is: the web's by its web tools (its
        role's tiles, the Tools page's switches), a folder outside the project as any read there -
        of the whole folder, sent to a model (`_outside`): what may be read, that folder with it
        where it was let through. ToolError where it is refused."""
        has = self._now(ctx)
        if "read_page" in has:  # (a plain GET, as the learning's are)
            has |= {"http_request"}
        if lacks := knowledge.web_tools({"sources": [source]}) - has:
            why = self._not_its_role(ctx, lacks) or "the Orchestrator's role does not have it"
            raise ToolError(NOTHING.format(why=f"{', '.join(sorted(lacks))}: {why}"))
        ws = self._ws(ctx)
        if folder := _local(source):
            return await self._outside(ctx, call_id, ws, "learn_source", {"path": folder})
        return ws

    def stop_learning(self: "AgentRunner", line_id: str) -> bool:
        """The user's Stop of one learning, by its line; whether it was at work."""
        one = self._learnings.get(line_id)
        return one is not None and one.task.cancel()

    def end_learnings(self: "AgentRunner", of: str | None = None) -> None:
        """Stop everything, or KOLONİ's stop of the turn `of`: they are stopped with the answers,
        and none wakes one later."""
        for one in self._learnings.values():
            if one.task.done() or of not in (None, one.run_id):
                continue
            if of is not None:
                knowledge.fail(one.root, one.known, ANSWER_STOPPED)
            one.task.cancel()

    async def _learning(self: "AgentRunner", ctx: Ctx, line_id: str, one: AtWork) -> None:
        """A learning watched to its end: its line says how many pages are read, where that is
        known, then how it ended. Ended by itself, the Orchestrator is told: a note left and an
        answer woken for it. Stopped, it is told nobody, as a command the user stops."""
        said, topic = None, one.known["topic"]
        try:
            while not one.task.done():
                await asyncio.wait({one.task}, timeout=EVERY)
                read = learning.pages_read(one.root, one.known)
                if read and read != said:
                    said, (done, most) = read, read
                    text = f"Learning {topic} · {done} of {most} pages"
                    await _till_done(lambda text=text: self._learning_line(ctx, line_id, text))
            if self._closing:
                return
            why = knowledge.failed(one.root, one.known)
            if why is None and one.task.cancelled():
                stopped = f"{topic}: stopped by you"
                await _till_done(lambda: self._learning_line(ctx, line_id, stopped, "stopped"))
                return
            if why is not None:
                text, status, told = f"Not learned: {why}", "failed", f" was not learned: {why}."
            else:
                record = knowledge.learned(one.root, one.known) or {"pages": []}
                text, status = f"Learned {topic}, {_count(one.known, record)}", "learned"
                guide = f"{knowledge.told_at({**one.known, 'read_at': one.root})}/{knowledge.GUIDE}"
                told = f" - {knowledge.said_of(record)}. Its guide: {guide}"
            made = one.made and status == "learned"
            await _till_done(lambda: self._learning_line(ctx, line_id, text, status, made))
            if one.task.cancelled():
                return
            note = ENDED.format(topic=topic) + told
            left: list[dict] = []
            await _till_done(lambda: left.extend(self._learning_note(ctx, line_id, topic, note)))
            for payload in left:
                self.bus.emit(ctx.cid, ctx.run_id, "message.created", payload)
                await _till_done(lambda: self._wake(ctx.cid, ctx.run_id))
        finally:
            self._learnings.pop(line_id, None)
            if not self._closing:
                self._let_go_secrets()

    def _learning_line(
        self: "AgentRunner",
        ctx: Ctx,
        line_id: str,
        text: str,
        status: str = "learning",
        made: bool = False,
    ) -> None:
        """Its line in the chat, as it stands now; `made`: this learning made all of it, and Undo
        takes that out while it stands so (`learning.stamp`)."""
        with self._factory() as session:
            line = session.get(Message, line_id)
            if line is None:  # (its chat is deleted)
                return
            mark = {**(line.blocks or {})["learning"], "status": status}
            row = session.get(ProjectKnowledge, mark["knowledge_id"]) if made else None
            if row is not None:
                mark["stamp"] = learning.stamp(ctx.folder, row)
            line.content, line.blocks = text, {"learning": mark}
            session.commit()
            payload = message_out(line)
        self.bus.emit(ctx.cid, line.run_id, "message.completed", payload)

    def _learning_note(
        self: "AgentRunner", ctx: Ctx, line_id: str, topic: str, text: str
    ) -> list[dict]:
        """KOLONİ's note of its end for the Orchestrator that asked, written once, as the page has
        it; [] where the chat is gone."""
        with self._factory() as session:
            if session.get(Message, line_id) is None:
                return []
            note = session.scalar(  # (there already: tried again after a failure past the commit)
                select(Message).where(
                    Message.run_id == ctx.run_id,
                    Message.blocks["learning_id"].as_string() == line_id,
                )
            )
            if note is None:
                note = Message(
                    conversation_id=ctx.cid,
                    run_id=ctx.run_id,
                    agent_id=ctx.agent_id,
                    role="agent",
                    content=text,
                    blocks={"learning_over": topic, "learning_id": line_id},
                )
                session.add(note)
                session.commit()
            return [message_out(note)]
