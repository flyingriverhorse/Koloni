"""What a piece of an agent's work carries, and the small state objects around a turn.

`Ctx` (the agent the work is done for), the refusals a gate raises, a turn's live transcript
(`_Transcript`), the watch over a copy (`_Watch`, `_Hold`), `TERMINAL`, `announce` /
`announce_memory`, which tell the page what changed, and `sent_effort` (the thinking level a
step's model is sent).
A leaf: at run time it imports nothing else of `app.agent` (`app.nights.clock` takes
`announce` from `app.agent` at its top).
"""

import asyncio
import contextlib
import json
import time
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from sqlalchemy import select

from app.db.models import Conversation, Message
from app.llm.model_client import EFFORTS, ModelClient, ModelInfo, OwnStop
from app.llm.model_session import SessionStop
from app.shapes.serialize import message_out
from app.toolbox.tools import ToolError
from app.workspace import copies
from app.workspace.project_view import ProjectView

if TYPE_CHECKING:
    from app.agent import AgentRunner

TERMINAL = frozenset({"completed", "failed", "cancelled", "interrupted"})
FLUSH_SECONDS = 0.5


def joined(content: str, text: str) -> str:
    """A streamed answer with its next piece: `content` and `text` put together.
    An emoji's surrogate pair a model split between two pieces (its high half last in one, its
    low half first in the next) is one character again. A half alone stays until the answer is
    kept (`RecordMixin._save_message`: U+FFFD there)."""
    if content and text and "\ud800" <= content[-1] <= "\udbff" and "\udc00" <= text[0] <= "\udfff":
        pair = (content[-1] + text[0]).encode("utf-16-le", "surrogatepass").decode("utf-16-le")
        return content[:-1] + pair + text[1:]
    return content + text


NO_FOLDER = (
    "this chat has no folder: nothing in it changes files or runs commands, and a file is "
    "read only by its full path, on the user's word. The user can pick a folder with the "
    "folder button at the top of the chat."
)


@dataclass(frozen=True)
class Ctx:
    """The agent a piece of work is being done for."""

    run_id: str
    cid: str
    # The project folder; None in a plain chat (slice 86a): no tool that needs one.
    root: str | None
    agent_id: str
    role: str
    tools: tuple[str, ...]
    depth: int
    instructions: str = ""
    task: str | None = None  # None for the lead
    parent_role: str | None = None
    # Where this agent's model steps go; fixed when it starts.
    model: ModelClient | None = None
    provider: str | None = None
    # What other agents call it, and the agent that opened it.
    name: str = ""
    parent_id: str | None = None
    # A turn taken to answer another agent: read-only, and nothing of the agent's own
    # unfinished work may be touched. `calls_from` is the last tool call before the turn.
    answering: bool = False
    calls_from: int = 0
    # A turn taken on another agent's message (to answer it, or to carry on): the sender
    # holds this agent's turn for as long as it lasts.
    in_turn: bool = False
    # Speaking in a discussion: which one, and the messages written in this speech (they
    # belong to the shared place, not to the agent's own conversation).
    discussion: str | None = None
    speech_ids: list | None = None
    # Fewer steps than a whole job gets, when this is a short turn.
    max_steps: int | None = None
    # The tool calls made in an answer turn, so that only they are settled if it fails.
    own_calls: set | None = None
    # The provider and the model name its client was built for, so that each new turn
    # of the agent can be held to what that provider may run now.
    provider_id: str | None = None
    model_name: str | None = None
    # The agent of an earlier turn of the topic it goes on from (`app.todo.topics`): what
    # that one did and said, and the ones before it, is where its history begins.
    continues_id: str | None = None
    # How far its role lets one agent go, as the role stood when it was opened: model
    # steps, and tokens as its model reports them. None: no limit of the role's.
    role_steps: int | None = None
    role_tokens: int | None = None
    # The MCP servers (their names) whose tools it may use: its role's, and for a
    # sub-agent never one the agent that opened it has not.
    mcp: tuple[str, ...] = ()
    # How hard its model is asked to think (of EFFORTS); None: the model's own. Sent
    # only to a model that says it takes that level.
    effort: str | None = None
    # How many tokens its model reads at most, as its role sets it; None: as found.
    context_window: int | None = None
    # K-buyuk-proje: the part of the project it works in, as the map has it ("core/"): its
    # commands run there unless they say, and it is told the part's AGENTS.md. None: the whole.
    part: str | None = None

    @property
    def folder(self) -> str:
        """Its root, where what it does needs one.
        Raises `ToolError` (`NO_FOLDER`) in a plain chat, which has none."""
        if self.root is None:
            raise ToolError(NO_FOLDER)
        return self.root


class _GateRefused(ToolError):
    """KOLONİ's own run of a project command that did not run.
    A gate keeps it from running unasked, or the user declined it on its card (`_run_in_copy`)."""


class _NobodyToAsk(ToolError):
    """Refused where nobody can be asked (a night's job; a To-do task's chat, for a site), or by
    the user's no on a card (a path outside the project, a secret, a site, an action on a page);
    on record as denied, not as failed."""


@dataclass
class _Slow:
    """A watched turn's Orchestrator while its model is asked (`AgentRunner._slow`).
    It holds its clock (None: off), the card about it, and how many cards since its model said
    anything."""

    agent_id: str
    timer: asyncio.TimerHandle | None = None
    card: asyncio.Future | None = None
    waited: int = 0

    def off(self) -> None:
        """No clock, and its card closed (it ends by itself); the count of waits starts over."""
        for left in (self.timer, self.card):
            if left is not None:
                left.cancel()
        self.timer, self.waited = None, 0


class _Transcript:
    """What a CLI that keeps its own loop says, kept as assistant messages.

    Text goes into the message that is open; a tool call closes it and hangs off it
    (off an empty message, when the CLI called without saying anything first).

    A step is one message of the model with whatever calls it carries, as for a model
    asked step by step: where a session's stream says which message of the model it is
    writing (`of`), the further calls of that message hang off the same message here,
    and what it carries is counted once.
    """

    def __init__(self, runner: "AgentRunner", ctx: Ctx, held: bool, opened: int = 0):
        self._runner, self._ctx, self._held = runner, ctx, held
        self._open: str | None = None
        self._said: str | None = None  # the last message closed
        self.opened = opened  # (the steps it took: from those it took before, told to go on)
        self.last_word = False  # (0.1.11: its last step after the loop guard's stop - no step)
        # The message of the model that is being written, as its stream names it, and
        # the message here its calls hang off: None until the first of them.
        self._theirs: object = None
        self._calls: str | None = None
        self._last_flush = time.monotonic()

    def of(self, theirs: object) -> None:
        """What follows in a session's stream belongs to this message of the model."""
        if theirs != self._theirs:
            self._theirs, self._calls = theirs, None

    def _begin(self) -> str:
        """Open a streaming assistant message and return its id; for a session's step, first
        count it against the step limits (`SessionStop` where one is reached)."""
        runner, ctx = self._runner, self._ctx
        # (More text after a call, in one message of the model: counted with the call. Its last
        # word after the loop guard stopped it: not counted, nor held to a step or its role's
        # limits - only to the turn's own, as any step: `_last_word`.)
        if self._calls is None and self.last_word:
            runner._hold_to_limit(ctx)
        elif self._calls is None:
            if self._held:
                # A session's messages are steps KOLONİ counts: held to the app's own
                # limit and to its role's. (With its own tools - no limit here - they
                # are not.) Read again at each: a recipe's runner's grows (R147).
                limit = ctx.max_steps or runner._step_limit(ctx)
                if limit is not None and self.opened >= limit:
                    runner._stopped_by_koloni(ctx)
                    raise SessionStop(runner._given_limit(ctx))
                try:
                    runner._hold_to_role(ctx, self.opened)
                except OwnStop as stop:
                    raise SessionStop(str(stop)) from None
            runner._hold_to_limit(ctx)
            self.opened += 1
            if self._held:
                # B-382: what it has left after this one, by the nearer limit, as `_steps` keeps
                # it - told with its next tool result once that is few (`_near_a_limit`).
                most = ctx.max_steps or runner._step_limit(ctx)
                if (
                    not ctx.max_steps
                    and ctx.agent_id not in runner._given_steps
                    and (ctx.role_steps)
                ):
                    role = ctx.role_steps - runner._role_before(ctx)
                    most = role if most is None else min(most, role)
                runner._steps_left[ctx.agent_id] = None if most is None else most - self.opened
        with runner._factory() as session:
            message = Message(
                conversation_id=ctx.cid,
                run_id=ctx.run_id,
                agent_id=ctx.agent_id,
                role="assistant",
                content="",
                status="streaming",
                discussion_id=ctx.discussion,
            )
            session.add(message)
            session.commit()
            self._open, payload = message.id, message_out(message)
        if ctx.speech_ids is not None:
            ctx.speech_ids.append(self._open)
        runner.bus.emit(ctx.cid, ctx.run_id, "message.created", payload)
        runner._live[self._open] = (ctx.cid, "")
        return self._open

    def end(self) -> None:
        """Close the open message, keeping whatever was written into it."""
        if self._open is None:
            return
        runner, ctx = self._runner, self._ctx
        content = runner._live.pop(self._open)[1]
        payload = runner._save_message(self._open, content, "complete")
        runner.bus.emit(ctx.cid, ctx.run_id, "message.completed", payload)
        if self._held:  # (0.1.11: a session's - not a native CLI's, whose own results go unseen)
            runner._said_counted(ctx, content)
        self._said, self._open = self._open, None

    def take(self) -> str:
        """The id of the message a tool call belongs to; that message is closed."""
        message_id = self._open or self._calls or self._begin()
        self.end()
        if self._theirs is not None:
            self._calls = message_id
        return message_id

    def said(self) -> str:
        """The message a note at its end belongs to: the one open, else the last one said -
        not an empty one of its own, which would be its last word, its report."""
        return self.take() if self._open or not self._said else self._said

    async def on_text(self, text: str) -> None:
        """Add a streamed piece of text to the open message (one is opened if none is), tell the
        page at once, and save it at most every `FLUSH_SECONDS`."""
        runner, ctx = self._runner, self._ctx
        message_id = self._open or self._begin()
        content = joined(runner._live[message_id][1], text)
        runner._live[message_id] = (ctx.cid, content)
        runner.bus.emit_transient(
            ctx.cid, "message.delta", {"message_id": message_id, "text": text}
        )
        if time.monotonic() - self._last_flush >= FLUSH_SECONDS:
            self._last_flush = time.monotonic()
            runner._save_message(message_id, content, "streaming")
        runner._touch(ctx)


# A call made inside a sub-agent of a CLI's own that KOLONİ saw no start of (`koloni_under`).
UNSEEN_SUB = "unseen-sub-agent"


def inside_key(name: str, arguments: object) -> str:
    """A call of KOLONİ's tool by its name and input, the same however its JSON is spaced."""
    try:
        given = json.loads(arguments) if isinstance(arguments, str) else arguments
    except ValueError:
        given = arguments
    return f"{name}\n{json.dumps(given, sort_keys=True)}"


class _Watch:
    """What KOLONİ keeps while it watches a native agent: the folder it works in as
    KOLONİ last saw it - the project, or for a sub-agent started in one its working
    copy (`copy`) - the agent's commands that are still running, and a lock so that
    two looks at the folder never overlap. Where the agent works is what its watch
    says, from its start to its end: `view.root`, and `copy` for what that means."""

    def __init__(self, view: ProjectView, copy: copies.Copy | None = None):
        self.view = view
        self.copy = copy
        # For an agent in a copy, the project as KOLONİ last saw it: what its CLI changes
        # there all the same, by a path outside its copy, is seen with what was before.
        self.project: ProjectView | None = None
        self.straight: set[str] = set()  # the project's files it was found to have changed
        # Its CLI is held to no folder (`_sandboxed`: native agy), as set at its start; and whether
        # something holds its commands' writes (`commands_held`; Copilot's own session says so,
        # `_observe`'s "commands_held"): `unheld`.
        self.unboxed = False
        self.held = True
        # B-310: its CLI (agy) never took KOLONİ's bridge, so it runs the old way: with none of
        # KOLONİ's tools, a Lead that hands code on cannot, and writes itself.
        self.unbridged = False
        # K-yazma-denetimi: the project's standing files (`standing_files`) as they were let
        # stand - in the project, wherever it works - since `since` (monotonic), the paths of
        # them the user's yes to a write of its named (casefolded), and its commands the user
        # said yes to, by item id (what they name stands at the look after them): any other
        # change there is put back (`_standing_look`).
        self.standing: dict[str, bytes] = {}
        self.since = 0.0
        self.named: set[str] = set()
        self.approved: set[str] = set()
        # K-48: a Lead whose own writes are refused was told what its command changed.
        self.told_hands_on = False
        self.commands: dict[str, tuple[str, str]] = {}  # item id -> (call id, command id)
        # Ends its CLI's turn, with why (`run_native`'s `on_end`): Stop on one of its commands.
        self.end: Callable[[BaseException], None] | None = None
        self.looking = asyncio.Lock()
        # Whose work is being watched, and where it is written down.
        self.ctx: Ctx | None = None
        self.transcript: _Transcript | None = None
        # Its place among the agents with tools of their own: stepped away from while
        # a request of its CLI waits for a file another agent holds.
        self.hold: _Hold | None = None
        # For a CLI that asks leave first, by the id of its tool use: a change that was
        # approved (call id, change id), another tool that was allowed (call id), and
        # what was refused - which must not be written down as done when it reports.
        self.asked: dict[str, tuple[str, str]] = {}
        self.asked_other: dict[str, str] = {}
        self.denied: set[str] = set()
        # The tool uses the CLI has said it wants: leave is given for these and no others.
        self.announced: set[str] = set()
        # The CLI's own sub-agents: the call each is on record as, by the id of the tool
        # use that started it; the ones still at work; and for a tool use made inside
        # one, which one.
        self.subs: dict[str, str] = {}
        self.at_work: set[str] = set()
        self.inside: dict[str, str] = {}
        # ...and one of KOLONİ's own tools that one of them is about to call, by its name and
        # input (`inside_key`): the id of that tool use (`USED_INSIDE`).
        self.koloni_inside: dict[str, str] = {}
        # 89g: the roles offered to its CLI as sub-agents of its own, by the name each is
        # offered by: the role's name, and the CLI's tools it may use.
        self.roles: dict[str, tuple[str, list[str]]] = {}

    @property
    def unheld(self) -> bool:
        """For a CLI in a copy: its CLI is held to no folder (`unboxed`), or its commands are not
        (`held`: Claude Code's never; Copilot's not until its own session says it has a
        sandbox - none where this machine has none, or secrets are not hidden; said for this watch
        alone, never on the client every chat shares): a command of it can write in the project
        without a path being named, so the project is looked at after each. False where no view
        of the project is kept (`project` is None)."""
        return self.project is not None and (self.unboxed or not self.held)

    def under(self, use_id: str) -> str | None:
        """The call of the sub-agent this tool use was made in, if it was made in one."""
        return self.subs.get(self.inside.get(use_id, ""))

    def koloni_under(self, name: str, arguments: str) -> str | None:
        """The call of the sub-agent a call of KOLONİ's own tool comes from, where its hook
        said it does (`USED_INSIDE`); None for the agent's own. Failing closed: one the hook
        said is a sub-agent's is never the agent's own - its use's sub-agent, else one at work,
        else any seen, else `UNSEEN_SUB` (the chat shows it as the agent's; ☾ Away's offer
        leaves it out).
        shortcut: its tool use may not be read off the stream yet - then the sub-agent at work
        (any, where two are) stands in; tell two apart if one is seen under the other's call."""
        use_id = self.koloni_inside.pop(inside_key(name, arguments), None)
        if use_id is None:
            return None
        return (
            self.under(use_id)
            or next((self.subs[one] for one in self.at_work), None)
            or (next(iter(self.subs.values()), UNSEEN_SUB))
        )

    async def look(self, changes: Callable[[], list]) -> list:
        """A whole look at a folder it watches (`view.changes`, `project.changes`): no other
        overlaps it, and it walks every file in a thread - the server goes on meanwhile - to
        its end (`to_its_end`)."""

        async def locked() -> list:
            async with self.looking:
                return await asyncio.to_thread(changes)

        return await to_its_end(locked())


async def _through_stops(task: asyncio.Future) -> bool:
    """Wait for `task` to end, however many Stops cancel the waiter meanwhile - never raising
    what it raised. The result is whether a Stop came: the waiter's cancel is taken back, for
    its caller to end as stopped."""
    stopped = False
    while not task.done():
        try:
            await asyncio.wait({task})
        except asyncio.CancelledError:
            stopped = True
            if (me := asyncio.current_task()) is not None:
                me.uncancel()
    return stopped


async def _through_all_stops(tasks: Iterable[asyncio.Future]) -> None:
    """`_through_stops` for each of `tasks`, one after another."""
    for task in tasks:
        await _through_stops(task)


async def to_its_end[T](work: Awaitable[T]) -> T:
    """`work` awaited to its end: a Stop that comes meanwhile does not cut it short, and lands
    at the next wait after it - as it did when the work held the event loop."""
    job = asyncio.ensure_future(work)
    if await _through_stops(job) and (me := asyncio.current_task()) is not None:
        me.cancel()
    return job.result()


class _Hold:
    """The one place for an agent working with tools of its own, held by an agent that
    can step away from it - while KOLONİ runs a tool for it - and come back."""

    def __init__(self, lock: asyncio.Lock):
        self._lock, self._held, self._away = lock, False, 0

    async def take(self) -> None:
        """Wait for the place, and hold it."""
        await self._lock.acquire()
        self._held = True

    def give(self) -> None:
        """Let the place go, where it is held."""
        if self._held:
            self._held = False
            self._lock.release()

    @contextlib.asynccontextmanager
    async def away(self):
        """A context in which the agent steps away from its place: it is given up on the first
        entry (nested uses count), and waited for and taken again when the last one leaves."""
        self._away += 1
        if self._away == 1:
            self.give()
        try:
            yield
        finally:
            self._away -= 1
            if self._away == 0:
                await self.take()


def announce_memory(session_factory, bus, project_id: str, but: str | None = None) -> None:
    """Tell whoever is watching a conversation of the project that its memory changed.
    Not kept with any conversation: the memory is the project's, and is read again. `but` is a
    conversation that is not told."""
    announce(session_factory, bus, project_id, "memory.changed", but)


def announce(
    session_factory, bus, project_id: str | None, event: str, but: str | None = None
) -> None:
    """Tell whoever is watching a conversation of the project that something of the
    project's changed (its memory, its backlog): not kept, it is read again. `event` names
    what changed and `but` is a conversation that is not told; a chat with no project tells
    nobody."""
    if project_id is None:  # (no project: `== None` would name every plain chat)
        return
    with session_factory() as session:
        watching = list(
            session.scalars(select(Conversation.id).where(Conversation.project_id == project_id))
        )
    for cid in watching:
        if cid != but:
            bus.emit_transient(cid, event, {"project_id": project_id})


def sent_effort(ctx: "Ctx", info: ModelInfo) -> str | None:
    """The level that goes with an agent's model's work: its own, where its model takes it,
    else the nearest lower one it takes (a sub-agent moved to another model, whose levels
    differ); none where there is none below, or where no level was asked (the model's own).
    Off goes only where Off itself was asked."""
    asked, takes = ctx.effort, info.efforts or ()
    if asked is None or asked == "off":
        return asked if asked in takes else None
    below = EFFORTS[EFFORTS.index(asked) : 0 : -1]  # (from it down to Low: never Off)
    return next((level for level in below if level in takes), None)
