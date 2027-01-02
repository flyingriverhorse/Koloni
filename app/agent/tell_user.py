"""tell_user: the Orchestrator's words to the user while its work goes on, word for word.

A CLI may hand on what a model writes between its tool calls shortened (Claude Code, 31 Dec 2026):
an answer lost its quote, a question its options. A tool's input comes whole."""

from typing import TYPE_CHECKING

from app.agent.ctx import Ctx
from app.checked.proof import ASKED_USER, TOLD_USER
from app.db.models import Message, new_id
from app.judge import whole
from app.shapes.serialize import message_out
from app.toolbox.tools import ToolError

if TYPE_CHECKING:
    from app.agent import AgentRunner

SHOWN = "The user has it before them. Go on with the work."


async def tell(runner: "AgentRunner", ctx: Ctx, args: dict) -> str:
    """The tool: `words` as a message of the Orchestrator's. As what a CLI says between its steps,
    never its report (`_commentary`). One that asks (`question`) says so in its id: the board shows
    that it waits (`app.api.board`)."""
    words = args.get("words")
    if not isinstance(words, str) or not words.strip():
        raise ToolError("missing required argument: words")
    kind = ASKED_USER if args.get("question") is True else TOLD_USER
    with runner._factory() as session:
        message = Message(
            id=kind + new_id()[len(kind) :],
            conversation_id=ctx.cid,
            run_id=ctx.run_id,
            agent_id=ctx.agent_id,
            role="assistant",
            content=whole(words.strip()),
        )
        session.add(message)
        session.commit()
        payload = message_out(message)
    runner._commentary.setdefault(ctx.agent_id, set()).add(payload["id"])
    runner.bus.emit(ctx.cid, ctx.run_id, "message.completed", payload)
    return SHOWN
