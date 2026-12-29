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
from app.db.models import Message, Project, ProjectKnowledge
from app.llm.model_client import ModelUnavailable
from app.memory import addresses, knowledge, knows, learning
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
UNNAMED = (
    "{text} is no source: name a file or folder that is in the project by its path, an address in "
    "full (https://…; a GitHub repository's too), a folder on this computer by its full path, or a "
    "topic as research: <topic>"
)
OVER = (
    "nothing was learned: KOLONİ is {over}. Tell the user so: they raise it in Settings › Limits "
    "and money, or learn it over the budget themselves on Memory › Sources"
)
LEARNING = (
    "KOLONİ is learning {topic} in the background, from {source}. Go on with work that does not "
    "need it, or end your answer: when it ends, the result comes to you as a note or starts a new "
    "answer. Until then, never say that it is learned."
)
AGAIN = " It was learned before, under this name: only what changed is read and written anew."
ANEW = ". Learn again in Memory › Sources, the user's click, has the whole guide written anew"
ENDED = "KOLONİ, of your learn_source: {topic}"
CLOSED = "KOLONİ closed while it was learning"
ANSWER_STOPPED = "KOLONİ stopped the answer that asked for it"
EVERY = 1.0  # seconds between two looks at how many pages are read
SOURCE_MOST = 2000  # characters (`Knowledge.sources`)


class AtWork(NamedTuple):
    """A learning at work: the answer that asked for it, what it learns, what its last learning
    wrote down (`knowledge.learned`; None for a first one), and its task."""

    run_id: str
    root: str
    known: dict
    before: dict | None
    task: asyncio.Task


def cut_off_said(session) -> None:
    """As KOLONİ starts: a line still learning was cut off by KOLONİ's own end. It says so, and a
    note tells the next answer (`KOLONIS_CUT`); none is woken."""
    at_work = Message.blocks["learning"]["status"].as_string() == "learning"
    for line in session.scalars(select(Message).where(Message.role == "koloni", at_work)).all():
        mark = line.blocks["learning"]
        line.content = f"Not learned: {CLOSED}"
        line.blocks = {"learning": _ended(session, mark, "failed")}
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


def _ended(session, mark: dict, status: str) -> dict:
    """A learning's mark on its line as it ends, however it did. One that made its source is stamped
    as that stands now: Undo takes it out while it stands so (`learning.stamp`)."""
    ended = {**mark, "status": status}
    row = session.get(ProjectKnowledge, mark["knowledge_id"]) if ended.pop("made", None) else None
    project = session.get(Project, row.project_id or "") if row else None
    if row and project:
        ended["stamp"] = learning.stamp(project.root_path, row)
    return ended


def _taken_over(session, cid: str, root: str, row: ProjectKnowledge) -> Message | None:
    """The line of this chat that made `row` and can still take it out (`learning.stamp`), though
    it was never learned: its Undo goes to the line of the learning that tries again."""
    mark = Message.blocks["learning"]
    line = session.scalar(
        select(Message).where(
            Message.conversation_id == cid,
            mark["knowledge_id"].as_string() == row.id,
            mark["stamp"].as_string() == learning.stamp(root, row),
        )
    )
    if line is not None:
        kept = {key: one for key, one in line.blocks["learning"].items() if key != "stamp"}
        line.blocks = {"learning": kept}
    return line


def _unchanged(before: dict | None, record: dict) -> bool:
    """Whether learning a source again found nothing of it changed (the project's code: no file
    read again, and as many as before)."""
    if before is None:
        return False
    if "scanned_again" in record:
        return not record["scanned_again"] and record["guide_from"] == before.get("guide_from")
    return record.get("changed") == 0


def _asked(args: dict, root: str) -> tuple[str, str]:
    """What a call of learn_source asks to have learned: the source, and its topic - its own name
    where none is given. ToolError where it names none outright (`learning.named`)."""
    text, topic = args.get("source"), args.get("topic") or ""
    if not isinstance(text, str) or not text.strip():
        raise ToolError("missing required argument: source")
    if len(text) > SOURCE_MOST or not isinstance(topic, str):
        raise ToolError(f"source and topic: words, the source at most {SOURCE_MOST} characters")
    source = learning.named(text, root)
    if source is None:
        raise ToolError(NOTHING.format(why=UNNAMED.format(text=" ".join(text.split())[:200])))
    named = learning.one_line(topic)[: learning.TOPIC_MOST]
    return source, named or learning.topic_of(source, root)


def _local(source: str) -> str:
    """The folder of a "folder: <path>" source; "" for another."""
    return source[len(knowledge.LOCAL) :].strip() if source.startswith(knowledge.LOCAL) else ""


def _checked(ws: Workspace, root: str, source: str, topic: str) -> dict:
    """What will be learned, as it is kept (`knowledge.checked`). A folder outside the project is
    held to what was let through (`ws`) before anything of it is looked at on disk - `_outside`
    leaves a network path to its tool, and a look would dial the host -, and once more by where it
    leads. ValueError or WorkspaceError says why not."""
    if folder := _local(source):
        ws.resolve(folder)
    sent = Knowledge(topic=topic, sources=[source]).model_dump()
    known = knowledge.checked(sent, root=root)
    if folder := _local(known["sources"][0]):
        ws.resolve(folder)
    return known


def _count(known: dict, record: dict) -> str:
    """How much of its source a learning read."""
    read = sum(1 for one in record["pages"] if one["read"])
    what = "page" if knowledge.reads_web(known) and not knowledge.is_repo(known) else "file"
    return f"{read} {what}{'' if read == 1 else 's'}"


def _said(one: AtWork) -> tuple[str, str]:
    """How a learning that ended well is said: on its line, and to the Orchestrator."""
    topic, record = one.known["topic"], knowledge.learned(one.root, one.known) or {"pages": []}
    guide = f"{knowledge.told_at(one.root, one.known)}/{knowledge.GUIDE}"
    if _unchanged(one.before, record):
        text = f"{topic}: nothing changed since it was learned"
        told = " - nothing of it changed since it was learned, and its guide stands"
    else:
        again = "" if one.before is None else " again"
        text = f"Learned {topic}{again}, {_count(one.known, record)}"
        told = f" - {knowledge.said_of(record)}"
    anew = "" if one.before is None or knowledge.is_code(one.known) else ANEW
    return text, f"{told}{anew}. Its guide: {guide}"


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
        """The learn_source tool: a source named outright (`learning.named`: the model knows which
        it means, and nobody sees a guess), let through as reading it by hand would be, a folder
        outside the project of the whole of it (`_outside`), and learned - again, where the project
        has it already, only what changed: nobody clicked. It learns with this Orchestrator's model
        where it has none of its own (`learning.learner`). ToolError says why nothing is, and then
        nothing is kept."""
        if not self._learn_offered(ctx):
            raise ToolError(NOT_HERE)
        root = ctx.folder
        source, topic = _asked(args, root)
        ws = self._ws(ctx)
        if folder := _local(source):
            ws = await self._outside(ctx, call_id, ws, "learn_source", {"path": folder})
        try:
            model = ctx.model_name or (await self._model_of(ctx).info()).model_id
        except ModelUnavailable as exc:
            raise ToolError(NOTHING.format(why=exc)) from None
        lead = {"provider_id": ctx.provider_id, "model_id": model}
        with self._factory() as session:
            project = self._project(session, ctx.cid)
            if project is None:
                raise ToolError(NOT_HERE)
            if over := over_month(session):  # (over it only on the user's own click)
                raise ToolError(OVER.format(over=over))
            try:
                known = _checked(ws, root, source, topic)
                row, before, earlier = learning.known_as(session, project.id, known), None, None
                if row is not None:  # (all its sources are read, not the named one alone)
                    known = knows.knowledge_of(row)
                    if (before := knowledge.learned(root, known)) is None:
                        earlier = _taken_over(session, ctx.cid, root, row)
                made = earlier is not None
                self._web_held(ctx, known)
                if row is None:
                    made = not os.path.lexists(
                        Path(root, koloni.FOLDER, knowledge.folder_of(known))
                    )
                    row = ProjectKnowledge(project_id=project.id, **knows.columns_of(known))
                    row.learn_with = lead
                    session.add(row)
                    session.flush()
                    known = knows.knowledge_of(row)
                mark = {"knowledge_id": row.id, "topic": row.topic, "agent_id": ctx.agent_id}
                line = Message(
                    conversation_id=ctx.cid,
                    run_id=ctx.run_id,
                    role="koloni",
                    content=f"Learning {row.topic}{'' if before is None else ' again'}",
                    blocks={"learning": {**mark, "status": "learning", "made": made}},
                )
                session.add(line)
                session.flush()
                task = learning.start(
                    self.providers,
                    self._factory,
                    session,
                    row,
                    project,
                    run_id=ctx.run_id,
                    lead=lead,
                    extend=before is None,
                    held=lambda now: self._over_tokens(now, ctx.run_id),
                )
            except (ValueError, OSError, WorkspaceError, knowledge.LearnError) as exc:
                raise ToolError(NOTHING.format(why=exc)) from None  # (none of it kept)
            session.commit()
            payloads = [message_out(shown) for shown in (line, earlier) if shown is not None]
            one = AtWork(ctx.run_id, root, known, before, task)
        line_id = payloads[0]["id"]
        self._learnings[line_id] = one
        for payload in payloads:
            self.bus.emit(ctx.cid, payload["run_id"], "message.completed", payload)
        self._telling.add(watch := asyncio.create_task(self._learning(ctx, line_id, one)))
        watch.add_done_callback(self._telling.discard)
        said = LEARNING.format(topic=known["topic"], source=", ".join(known["sources"]))
        return said + (AGAIN if before is not None else "")

    def _web_held(self: "AgentRunner", ctx: Ctx, known: dict) -> None:
        """ToolError where a source of `known` is the web's and this Orchestrator could not look
        there itself: its role's tiles, the Tools page's switches."""
        has = self._now(ctx)
        if "read_page" in has:  # (a plain GET, as the learning's are)
            has |= {"http_request"}
        if lacks := knowledge.web_tools(known) - has:
            why = self._not_its_role(ctx, lacks) or "the Orchestrator's role does not have it"
            raise ToolError(NOTHING.format(why=f"{', '.join(sorted(lacks))}: {why}"))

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
        again = "" if one.before is None else " again"
        try:
            while not one.task.done():
                await asyncio.wait({one.task}, timeout=EVERY)
                read = learning.pages_read(one.root, one.known)
                if read and read != said:
                    said, (done, most) = read, read
                    text = f"Learning {topic}{again} · {done} of {most} pages"
                    await _till_done(lambda text=text: self._learning_line(ctx, line_id, text))
            if self._closing:
                return
            why = knowledge.failed(one.root, one.known)
            if why is None and one.task.cancelled():
                stopped = f"{topic}: stopped by you"
                await _till_done(lambda: self._learning_line(ctx, line_id, stopped, "stopped"))
                return
            if why is not None:
                text, status = f"Not learned{again}: {why}", "failed"
                told = f" was not learned{again}: {addresses.told(why)}"
            else:
                status, (text, told) = "learned", _said(one)
            await _till_done(lambda: self._learning_line(ctx, line_id, text, status))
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
    ) -> None:
        """Its line in the chat, as it stands now."""
        with self._factory() as session:
            line = session.get(Message, line_id)
            if line is None:  # (its chat is deleted)
                return
            line.content, mark = text, (line.blocks or {})["learning"]
            if status != "learning":
                line.blocks = {"learning": _ended(session, mark, status)}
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
