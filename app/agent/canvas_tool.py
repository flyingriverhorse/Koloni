"""canvas: what the Orchestrator puts on the user's Canvas, and reads there (`app.canvas`)."""

import json
from typing import TYPE_CHECKING

from sqlalchemy import literal_column, select
from sqlalchemy.orm import Session

from app import canvas as drawn
from app.agent.chain import answers_of
from app.agent.ctx import Ctx
from app.db.canvas_models import CanvasRevision
from app.db.models import Agent, Run, ToolCall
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
- a group that fills itself: {"id": "over", "title": "Done", "holds": "done"}. KOLONİ puts the \
box of every step and agent that stands so in it, and moves it on as that changes: send it once, \
and put no box in it. holds is "waiting" (not begun, or waits for the user), "working" or "done" \
(one that failed or was stopped too: its box says so). To show the work by how it stands, one of \
each.
- a box of the work: {"id": "step:3", "in": "shipping"}; an agent's is "agent:Coder 2", but one \
that works on a step stands in that step's box: name the step. Yours are only "in", "at" ([x, y] \
from the Orchestrator's box, in a group from its corner), "fold": true and "mark": true. "in" and \
"at" null: it goes back to its own place, or into the group that takes in what stands as it does; \
with a place of its own, by you or the user, it stays there.
- "fold": true on a group shows only its title, and of its boxes those at work or waiting for \
the user.
- Places: with none, KOLONİ sets things side by side in the order you put them. "near": "offers" \
sets one right beside that one. A text is made as big as its words need. Only where KOLONİ's \
place or size will not do: "at": [x, y], in pixels (in a group from its corner), and "size": \
[width, height].
- To change a thing send its id and what changes; null takes a field away. An id is letters, \
digits, - and _. "in", "near", "from" and "to" name things drawn here, never a step or an agent."""
# Of a group that fills itself, in its line.
FILLS = "fills itself with what is"
READ_WHOLE = 40_000  # characters of texts a read gives whole; the rest by their first words
FIRST_WORDS = 60


async def canvas(runner: "AgentRunner", call_id: str, ctx: Ctx, args: dict) -> str:
    """The tool. What it puts is kept in the call as it was taken: its secrets masked."""
    if other := args.keys() - {"put", "remove"}:
        raise ToolError(f"canvas takes put and remove, not {', '.join(sorted(other))}.\n{WRITTEN}")
    with runner._factory() as session:
        was, seq, boxes = drawn.standing(session, ctx.cid), None, _boxes(session, ctx.cid)
        before = _called(was.things if was else {}, boxes)
        left = _called(drawn.model_left(session, ctx.cid), boxes)
        if patch := {key: value for key, value in args.items() if value}:
            try:
                seq = drawn.change(session, ctx.cid, _meant(patch, boxes), "model")
            except drawn.NotTaken as exc:
                why = str(exc)
                for called, own in boxes.items():
                    why = why.replace(own, called)
                raise ToolError(f"nothing was changed: {why}.\n{WRITTEN}") from None
        row = drawn.standing(session, ctx.cid)
        things = _called(row.things if row else {}, boxes)
        things = {own: drawn.masked(one) for own, one in things.items()}
    if not patch:
        return f"{said(things, READ_WHOLE)}\n\n{WRITTEN}"
    put = [one["id"] for one in patch.get("put", ())]
    if put:
        taken = [
            {key: things.get(one["id"], {}).get(key, value) for key, value in one.items()}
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
        # (A box of the work given its own place back is on the map still.)
        if ids := sorted(own for own in gone if ":" not in own):
            parts.append(f"{what}: {', '.join(ids)}.")
    return "\n".join(parts)


def _boxes(session: Session, cid: str) -> dict[str, str]:
    """What the Orchestrator calls each box of the work, and the id of its node on the page: the
    steps of the chat's newest list (planMap.ts `stepId`) and its agents, of those of one name the
    newest."""
    rowid = literal_column("agents.rowid")
    agents = select(Agent.name, Agent.role_name, Agent.id).join(Run, Run.id == Agent.run_id)
    of_chat = agents.where(Run.conversation_id == cid, Agent.depth > 0).order_by(rowid)
    boxes = {
        f"agent:{name or role}": f"agent:{own}" for name, role, own in session.execute(of_chat)
    }
    lists = session.execute(
        select(Run, ToolCall.arguments)
        .join(ToolCall, ToolCall.run_id == Run.id)
        .join(Agent, Agent.id == ToolCall.agent_id)
        .where(
            Run.conversation_id == cid,
            Agent.depth == 0,
            ToolCall.name == "update_plan",
            ToolCall.status == "succeeded",
        )
        .order_by(literal_column("tool_calls.rowid").desc())
    )
    # (A plan that waits has its steps on its card.)
    shown = next((one for one in lists if not (one[0].plan or one[0].plan_turn)), None)
    steps = json.loads(shown[1])["steps"] if shown else []
    # shortcut: an approved plan of one or two steps is drawn too (planMap.ts `drawn`), and its
    # boxes have no name here; read the plan if that is missed.
    if shown and len(steps) > 2:
        head = answers_of(session, shown[0].id)[0]
        boxes |= {f"step:{one['id']}": f"step:{head}:{one['id']}" for one in steps if "id" in one}
    return boxes


def forget_steps(runner: "AgentRunner", ctx: Ctx) -> None:
    """The request has a new list of steps (`plan_list.begun_anew`): its numbers are other steps'
    now, and what was said of the old ones' boxes goes."""
    with runner._factory() as session:
        row = drawn.standing(session, ctx.cid)
        old = f"step:{answers_of(session, ctx.run_id)[0]}:"
        none = {"in": None, "at": None, "fold": None, "mark": None}
        gone = [{"id": own} | none for own in (row.things if row else {}) if own.startswith(old)]
        seq = drawn.change(session, ctx.cid, {"put": gone}, "koloni") if gone else None
    if seq is not None:
        runner.bus.emit(ctx.cid, ctx.run_id, "canvas.changed", {"seq": seq})


def _meant(patch: dict, boxes: dict[str, str]) -> dict:
    """The change with the boxes of the work by their nodes' ids."""
    if not isinstance(patch.get("put"), list):
        return patch
    put = []
    for one in patch["put"]:
        own = one.get("id") if isinstance(one, dict) else None
        if isinstance(own, str) and ":" in own:
            if own not in boxes:
                there = ", ".join(boxes) or "none yet"
                raise drawn.NotTaken(f"the work has no box {own!r:.60}. Its boxes: {there}")
            one = one | {"id": boxes[own]}
        put.append(one)
    return patch | {"put": put}


def _called(things: dict[str, dict], boxes: dict[str, str]) -> dict[str, dict]:
    """The things as the Orchestrator calls them; of the work's boxes those it can name."""
    names = {own: called for called, own in boxes.items()}
    return {
        names.get(own, own): one for own, one in things.items() if ":" not in own or own in names
    }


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
    kind = {"box": "box of the work"}.get(drawn.kind_of(one), drawn.kind_of(one))
    line = f"- {own}: {kind}" + (f" ({'; '.join(theirs)})" if theirs else "")
    if "from" in one:
        line += f" {one['from']} → {one['to']}"
    line += "".join(f", {key} {one[key]}" for key in ("in", "near", "at", "size") if key in one)
    line += f", {FILLS} {one['holds']}" if "holds" in one else ""
    line += "".join(f", {key}ed" for key in ("fold", "mark") if key in one)
    first = " ".join((one.get("text") or one.get("title", "")).split())
    if full or not first:
        return line + (":" if full else "")
    return f'{line} "{first[:FIRST_WORDS]}{"…" if len(first) > FIRST_WORDS else ""}"'


def told(session: Session, ctx: Ctx, has: set[str]) -> str:
    """`HOLDS`, where something was drawn on the Canvas as the turn began - the same all through it
    -, for one that has the tool; else "". (A box of the work the user dragged is no drawing.)"""
    if "canvas" not in has:
        return ""
    run = session.get_one(Run, ctx.run_id)
    began = select(CanvasRevision.things).where(
        CanvasRevision.conversation_id == ctx.cid,
        CanvasRevision.created_at <= (run.started_at or run.created_at),
    )
    things = session.scalar(began.order_by(CanvasRevision.seq.desc()).limit(1)) or {}
    return HOLDS if any(drawn.kind_of(one) != "box" for one in things.values()) else ""
