"""The server-sent event stream of one conversation, and the page's word on whether it has
the chat on screen."""

import asyncio
import contextlib
import json

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_session, require_key, require_own_origin
from app.db.models import Conversation, now

router = APIRouter(prefix="/api/conversations", tags=["events"])

PING_SECONDS = 15


def frame(event_id: int | None, type: str, payload: dict) -> str:
    """One server-sent event as text: its id (where it has one), type and JSON payload."""
    head = f"id: {event_id}\n" if event_id is not None else ""
    return f"{head}event: {type}\ndata: {json.dumps(payload)}\n\n"


async def _until_closed(sub, closing: asyncio.Event, cursor: int):
    """A stream's events after its replay (those past `cursor`), a ping where none came for a
    while - until KOLONİ closes (`main.closing_server`; the server waits for this stream before
    its shutdown, and it ends then, not at the graceful time's end) or a new link is made."""
    shut = asyncio.ensure_future(closing.wait())
    item: asyncio.Future | None = None
    try:
        while True:
            item = asyncio.ensure_future(anext(sub))
            done, _ = await asyncio.wait(
                {item, shut}, timeout=PING_SECONDS, return_when=asyncio.FIRST_COMPLETED
            )
            if item not in done:
                item.cancel()  # (its queue keeps what came: none is lost)
                if shut in done:
                    return
                yield ": ping\n\n"
                continue
            event_id, type, payload = item.result()
            if event_id is not None:
                if event_id <= cursor:
                    continue
                cursor = event_id
            yield frame(event_id, type, payload)
    finally:  # (the page gone, or KOLONİ closing: nothing left waiting)
        shut.cancel()
        if item is not None:
            item.cancel()


class LookingIn(BaseModel):
    """What a page says of a chat it has open (`EventBus.look`)."""

    client: str = Field(min_length=1, max_length=64)  # the page's own id, as its stream gave it
    looking: bool  # on screen now: the chat's view shown, its tab seen, its window not elsewhere


@router.post(
    "/{conversation_id}/looking", status_code=204, dependencies=[Depends(require_own_origin)]
)
async def looking(
    conversation_id: str,
    body: LookingIn,
    request: Request,
    session: Session = Depends(get_session),
) -> None:
    """The page `client` says whether it has the chat on screen now - a notice that something
    waits, or that a background agent ended, is shown only where nobody does. On screen, from a
    page whose stream is open, the chat is seen (`seen_at`: not "done · not seen")."""
    held = request.app.state.bus.look(conversation_id, body.client, body.looking)
    # (Seen only by a page that has its stream open: it says so again as the stream opens.)
    if held and body.looking and (chat := session.get(Conversation, conversation_id)) is not None:
        chat.seen_at = now()
        session.commit()


@router.get("/{conversation_id}/events")
async def stream_events(
    conversation_id: str,
    request: Request,
    after: int | None = None,
    once: bool = False,
    client: str | None = None,
    looking: bool = True,
):
    """Server-sent events for one conversation.

    Replays persisted events after the cursor, then stays open. `once` closes the
    stream after the replay (for tests and debugging). `client`: the page's own id, and whether
    it has the chat on screen as it opens (`looking`; later by POST .../looking).
    """
    bus = request.app.state.bus
    runner = request.app.state.runner
    # (Taken before anything is sent: a new link made meanwhile ends this stream too - and one made
    # since the request was let in has put its own there: the key is asked again.)
    closing = request.app.state.closing
    require_key(request)
    cursor = after if after is not None else int(request.headers.get("last-event-id") or 0)

    async def generate():
        nonlocal cursor
        page = client[:64] if client else None
        async with bus.subscribe(conversation_id, page, looking) as sub:
            # Deltas are not persisted, so a reconnecting client is sent the full text
            # of anything still streaming. It is captured at subscribe time (deltas from
            # here on arrive through the subscription) and sent after the replay, once
            # the client knows the message it belongs to.
            live = runner.live_messages(conversation_id)
            outputs = runner.commands.live_outputs(conversation_id)
            shown = runner.live_agents(conversation_id)
            for event_id, type, payload in bus.replay(conversation_id, cursor):
                cursor = event_id
                yield frame(event_id, type, payload)
            for message_id, content in live.items():
                yield frame(None, "message.sync", {"message_id": message_id, "content": content})
            for command_id, output in outputs.items():
                yield frame(None, "command.sync", {"command_id": command_id, "output": output})
            for one in shown:  # (what agents' CLIs last said of their context and plan)
                yield frame(None, "agent.live", one)
            if once:
                return
            async with contextlib.aclosing(_until_closed(sub, closing, cursor)) as rest:
                async for chunk in rest:
                    yield chunk

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
