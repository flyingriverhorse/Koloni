"""tell_user: the Orchestrator's words to the user while its work goes on, word for word.

A CLI may hand on what a model writes between its tool calls shortened (Claude Code, 31 Dec 2026):
an answer lost its quote, a question its options. A tool's input comes whole."""

import re
from typing import TYPE_CHECKING

from sqlalchemy import func, literal_column, or_, select

from app.agent.ctx import Ctx
from app.checked.proof import TOLD_USER
from app.db.models import Message, Run, new_id
from app.db.work_words import sent_into_work
from app.judge import whole
from app.shapes.serialize import message_out
from app.toolbox.tools import ToolError

if TYPE_CHECKING:
    from app.agent import AgentRunner

SHOWN = "The user has it before them. Go on with the work."
QUOTE_MOST = 120  # characters of theirs that are shown
_MARKS = re.compile(r"([\\`*_\[\]<>()#~|&!:@+-])")  # (what Markdown would read in their words)


async def tell(runner: "AgentRunner", ctx: Ctx, args: dict) -> str:
    """The tool: `words` as a message of the Orchestrator's, under the user's words it `answers`
    (`_quote`). As what a CLI says between its steps, never its report (`_commentary`)."""
    words, answers = args.get("words"), args.get("answers")
    if not isinstance(words, str) or not words.strip():
        raise ToolError("missing required argument: words")
    with runner._factory() as session:
        quote = _quote(session, ctx.cid, answers) if isinstance(answers, str) else ""
        message = Message(
            id=TOLD_USER + new_id()[len(TOLD_USER) :],
            conversation_id=ctx.cid,
            run_id=ctx.run_id,
            agent_id=ctx.agent_id,
            role="assistant",
            content=quote + whole(words.strip()),
        )
        session.add(message)
        session.commit()
        payload = message_out(message)
    runner._commentary.setdefault(ctx.agent_id, set()).add(payload["id"])
    runner.bus.emit(ctx.cid, ctx.run_id, "message.completed", payload)
    return SHOWN


def _quote(session, cid: str, answers: str) -> str:
    """The user's words `answers` names, as they wrote them in this chat (the newest message that
    holds them; case and white space aside), as a Markdown quote of one line; "" where none does.
    Only what they typed: never a plan or a model's words in a message the page wrote."""
    # (the start is enough to find them by: no more than that is shown)
    wanted = " ".join(answers.split())[: 2 * QUOTE_MOST].split()
    if not wanted:
        return ""
    held = re.compile(r"\s+".join(map(re.escape, wanted)), re.IGNORECASE)
    typed = session.scalars(
        select(func.coalesce(Message.typed, Message.content))
        .join(Run, Run.id == Message.run_id)
        .where(Message.conversation_id == cid, Message.role == "user", Message.agent_id.is_(None))
        .where(or_(Run.by_user, sent_into_work()))
        .order_by(Message.created_at.desc(), literal_column("messages.rowid").desc())
    )
    found = next(filter(None, map(held.search, typed)), None)
    if found is None:
        return ""
    line = " ".join(found[0].split())
    if len(line) > QUOTE_MOST:
        line = line[: QUOTE_MOST - 1].rstrip() + "…"
    return "> " + _MARKS.sub(r"\\\1", line) + "\n\n"
