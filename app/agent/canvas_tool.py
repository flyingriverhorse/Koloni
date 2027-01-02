"""canvas: what the Orchestrator puts on the user's Canvas, and reads there (`app.canvas`)."""

import json
from typing import TYPE_CHECKING

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import canvas as drawn
from app.agent.ctx import Ctx
from app.db.canvas_models import CanvasRevision
from app.db.models import Run
from app.toolbox.tools import ToolError

if TYPE_CHECKING:
    from app.agent import AgentRunner

# In the Orchestrator's instructions where a turn began with something on the Canvas.
HOLDS = "Things stand on the user's Canvas: canvas reads them."
EMPTY = "Nothing is drawn on the Canvas."
# What a read answers besides, and a call that was not taken: the description has no room for it.
WRITTEN = """How a thing is written in `put`:
- a text: {"id": "offers", "text": "| Carrier | Price |\\n|---|---|\\n| Ak | 62 |"}. Markdown as \
in the chat: tables, lists, a ```mermaid block for a flow. At most 8,000 characters.
- a group: {"id": "shipping", "title": "Shipping"}. A text goes in it with "in": "shipping".
- an arrow: {"id": "a1", "from": "offers", "to": "choice"}.
- Places: with none, KOLONİ sets things side by side in the order you put them. "near": "offers" \
sets one right beside that one. A text is made as big as its words need. Only where KOLONİ's \
place or size will not do: "at": [x, y], in pixels (in a group from its corner), and "size": \
[width, height].
- To change a thing send its id and what changes; null takes a field away. An id is letters, \
digits, - and _. "in", "near", "from" and "to" name things drawn here, never a step or an agent."""
READ_WHOLE = 40_000  # characters of texts a read gives whole; the rest by their first words
FIRST_WORDS = 60


async def canvas(runner: "AgentRunner", call_id: str, ctx: Ctx, args: dict) -> str:
    """The tool. What it puts is kept in the call as it was taken: its secrets masked."""
    if other := args.keys() - {"put", "remove"}:
        raise ToolError(f"canvas takes put and remove, not {', '.join(sorted(other))}.\n{WRITTEN}")
    with runner._factory() as session:
        was, seq = drawn.standing(session, ctx.cid), None
        before = was.things if was else {}
        left = drawn.model_left(session, ctx.cid)
        if patch := {key: value for key, value in args.items() if value}:
            try:
                seq = drawn.change(session, ctx.cid, patch, "model")
            except drawn.NotTaken as exc:
                raise ToolError(f"nothing was changed: {exc}.\n{WRITTEN}") from None
        row = drawn.standing(session, ctx.cid)
        things = {own: drawn.masked(one) for own, one in (row.things if row else {}).items()}
    if not patch:
        return f"{said(things, READ_WHOLE)}\n\n{WRITTEN}"
    put = [one["id"] for one in patch.get("put", ())]
    if put:
        taken = [
            {key: things[one["id"]].get(key, value) for key, value in one.items()}
            for one in patch["put"]
        ]
        kept = json.dumps({**patch, "put": taken}, ensure_ascii=False)
        runner._set_call(ctx.cid, call_id, arguments=kept)
    if seq is not None:
        runner.bus.emit(ctx.cid, ctx.run_id, "canvas.changed", {"seq": seq})
    parts = ["Done; the user sees it." if seq else "That is how it stood already."]
    theirs = [own for own, one in before.items() if _users(one) != _users(left.get(own, {}))]
    for what, ids in (
        ("You put", put),
        ("The user changed since you last drew", [own for own in theirs if own not in put]),
    ):
        if lines := [_line(own, things[own]) for own in ids if own in things]:
            parts.append("\n".join([f"{what}:", *lines]))
    for what, gone in (
        ("Off the Canvas now", before.keys() - things.keys()),
        ("The user had taken off", left.keys() - before.keys() - things.keys()),
    ):
        if gone:
            parts.append(f"{what}: {', '.join(sorted(gone))}.")
    return "\n".join(parts)


def _users(one: dict) -> dict:
    """A thing as the user may have left it: not where the page alone had placed it."""
    return one if one.get("placed_by") == "user" else {k: v for k, v in one.items() if k != "at"}


def said(things: dict[str, dict], whole: int) -> str:
    """All that stands on the Canvas; `whole`: so many characters of the texts are given in full,
    each under its line."""
    lines = ["On the Canvas now:"] if things else [EMPTY]
    for own, one in things.items():
        words = one.get("text", "")
        full = 0 < len(words) <= whole
        lines.append(_line(own, one, full))
        if full:
            whole -= len(words)
            lines += [f"    {each}" for each in words.splitlines()]
    return "\n".join(lines)


def _line(own: str, one: dict, full: bool = False) -> str:
    """A thing in a line: its id and kind, what of it is the user's - before any words, which could
    say so too -, its place, and its first words where they do not follow in `full`."""
    theirs = [
        what
        for key, what in (
            ("by", "changed by the user" if one.get("changed") else "the user's"),
            ("placed_by", "the user placed it"),
        )
        if one.get(key) == "user"
    ]
    line = f"- {own}: {drawn.kind_of(one)}" + (f" ({'; '.join(theirs)})" if theirs else "")
    if "from" in one:
        line += f" {one['from']} → {one['to']}"
    line += "".join(f", {key} {one[key]}" for key in ("in", "near", "at", "size") if key in one)
    first = " ".join((one.get("text") or one.get("title", "")).split())
    if full or not first:
        return line + (":" if full else "")
    return f'{line} "{first[:FIRST_WORDS]}{"…" if len(first) > FIRST_WORDS else ""}"'


def told(session: Session, ctx: Ctx, has: set[str]) -> str:
    """`HOLDS`, where something stood on the Canvas as the turn began - the same all through it -,
    for one that has the tool; else ""."""
    if "canvas" not in has:
        return ""
    run = session.get_one(Run, ctx.run_id)
    began = select(CanvasRevision.things).where(
        CanvasRevision.conversation_id == ctx.cid,
        CanvasRevision.created_at <= (run.started_at or run.created_at),
    )
    return HOLDS if session.scalar(began.order_by(CanvasRevision.seq.desc()).limit(1)) else ""
