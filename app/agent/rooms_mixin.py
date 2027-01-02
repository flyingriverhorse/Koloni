"""What an agent is told the project has learned, the channel between agents
and a turn's last answer - `RoomsMixin`. The class
keeps the name of the rooms it once ran; there are none now: a discussion lets agents talk, and
sub-agents work at once."""

import contextlib
import itertools
import re
from collections.abc import Callable, Collection, Iterable
from typing import TYPE_CHECKING

from sqlalchemy import Select, literal_column, or_, select, text
from sqlalchemy.orm import Session

from app.agent import plan_document
from app.agent.ctx import Ctx
from app.db.models import (
    ChannelMessage,
    Conversation,
    Message,
    Run,
    ToolCall,
)
from app.memory import knows
from app.shapes.serialize import (
    channel_message_out,
    message_out,
)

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
    {
        *("post_note", "remember", "note_decision", "note_model", "suggest_preference"),
        *("mark_findings", "tell_user"),
    }
)
# The tools one of which it takes to read a guide where it is (`_knowledge_told`).
OPENS_FILES = {"read_file", "search", "run_command"}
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


def _answers(run_id: str, agent_id: str) -> Select[Message]:
    """What the agent wrote in the turn's chat, the last first - not in a shared place (a
    discussion or a board)."""
    return (
        select(Message)
        .where(
            Message.agent_id == agent_id,
            Message.run_id == run_id,
            Message.role == "assistant",
            Message.content != "",
            Message.discussion_id.is_(None),
            Message.board_post_id.is_(None),
        )
        .order_by(Message.created_at.desc(), literal_column("messages.rowid").desc())
    )


class RoomsMixin:
    """The part of the agent runner for the knowledge tools, the channel between agents
    and the last answer of a turn."""

    def _channel(
        self: "AgentRunner",
        ctx: Ctx,
        sender: str,
        receiver: str,
        kind: str,
        content: str,
        record: str | None = None,
        added: tuple[str, str] | None = None,
        findings: list[dict] | None = None,
    ) -> str:
        """Put a message on the channel between agents (from `sender` to `receiver`, of `kind`) and
        tell the chat; its id. `record`: `ledger.did`'s line, where KOLONİ appended it to `content`
        - its own word, drawn as its record (`ChannelMessage.record`); never an agent's. `added`:
        what KOLONİ wrote around the sender's words in it (`ChannelMessage.koloni_added`).
        `findings`: what the look it reports on found."""
        with self._factory() as session:
            message = ChannelMessage(
                run_id=ctx.run_id,
                from_agent_id=sender,
                to_agent_id=receiver,
                kind=kind,
                content=content,
                record=record,
                koloni_added=added and {"before": added[0], "after": added[1]},
                findings=findings,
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
        later (recall, what a way ended on, the page) takes the last message as
        it is: commentary where Codex ends on that, not seen live; mark the row (a migration) then.
        """
        texts = session.scalars(_answers(run_id, agent_id)).all()
        return next((one for one in texts if one.id not in between), texts[0] if texts else None)

    def _take_plan(self: "AgentRunner", run_id: str, ctx: Ctx, strongest: bool) -> None:
        """A plan turn's last answer that is a plan, by the sign it is asked for (`is_plan`), is put
        before the user to decide on. (Seen live: gpt-6-luna, asked on after its plan, wrote that it
        could not change files; Sonnet wrote only that it cannot build in this turn: both stood on
        the card.) None written, there is nothing to approve: the turn ends as any other - and so
        where the user's message approved the plan that waited (`PlanningMixin._start_plan`)."""
        with self._factory() as session:
            run = session.get_one(Run, run_id)
            if run.plan:
                return
            between = self._commentary.get(ctx.agent_id, ())
            message = self.last_answer(session, run_id, ctx.agent_id, between)
            if message is None:
                return
            texts = [message, *session.scalars(_answers(run_id, ctx.agent_id))]
            written = next((one for one in texts if plan_document.is_plan(one.content)), None)
            if written is None:
                return
            run.plan = {
                "text": written.content,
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

    def _knowledge_told(self: "AgentRunner", session: Session, ctx: Ctx, has: set[str]) -> str:
        """What an agent's instructions say of the project's knowledge: where each guide is
        (`knows.map_of`) - to one that can open a file: by its role's tools (a CLI's own are not in
        `has`), on a model that takes tools (`has` is empty for one that takes none). "" where
        nothing is learned."""
        if not (OPENS_FILES & set(ctx.tools) and (has or getattr(ctx.model, "native", False))):
            return ""
        here = session.get_one(Conversation, ctx.cid).project_id
        told = knows.map_of(session, here, ctx.root, "recall" in has, "spawn_agent" in has)
        return f"\n\n{told}" if told else ""
