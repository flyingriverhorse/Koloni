"""canvas: what the Orchestrator puts on the user's Canvas and reads there (`app.canvas`), and the
places it takes the user's view to."""

import asyncio
import json
import re
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import literal_column, select
from sqlalchemy.orm import Session

from app import canvas as drawn
from app import canvas_chart
from app.agent.chain import answers_of
from app.agent.ctx import Ctx
from app.db.canvas_models import CanvasRevision
from app.db.models import Agent, Run, ToolCall
from app.judge import masking
from app.toolbox.tools import ToolError
from app.workspace import (
    Workspace,
    WorkspaceError,
    is_secret,
    project_files,
    stray_in_koloni,
    views,
)

if TYPE_CHECKING:
    from app.agent import AgentRunner

# In the Orchestrator's instructions where a turn began with something on the Canvas.
HOLDS = "Things stand on the user's Canvas: canvas reads them."
EMPTY = "Nothing is drawn on the Canvas."
# What a read answers besides, and a call that was not taken: the description has no room for it.
WRITTEN = """How a thing is written in `put`:
- a text: {"id": "offers", "text": "| Carrier | Price |\\n|---|---|\\n| Ak | 62 |"}. Markdown as \
in the chat: tables, lists, a ```mermaid block for a flow. At most 8,000 characters. A "title" \
sent with it becomes its heading.
- a chart of a file: {"id": "loss", "chart": {"file": "training/log.csv", "as": "line", "x": \
"epoch", "y": ["train", "held_out"], "title": "Loss by epoch"}}. KOLONİ reads the file by itself \
as it grows: send the chart once, before the file is there if you like, and write no number \
yourself. The file is the job's own: its program adds a row each round and flushes it (an empty \
cell where it has no number), CSV or TSV with the columns' names first, or JSONL, 5 MB at most. \
Give its path in the project: the working copies of your agents are looked in too, so tell the \
agent that path. "as": "line", at most 4 of y; "bars", one y, a bar for each of the last 24 rows, \
named by x (for counts that change, its program writes the whole file anew); "numbers", the \
last of each y; "table", the last 12 rows. With no x, rows are numbered.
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
digits, - and _. "in", "near", "from" and "to" name things drawn here, never a step or an agent.
How a place is written in `show`: [{"id": "offers", "say": "Ak is cheapest, but slow."}]. The id \
is of a thing drawn here, "step:2", "agent:Coder", "file:" and a path in the project, or \
"changes": all that changed in the project. say is one plain sentence on what to see there. The \
user walks several with Back and Next, 12 at most."""
# Of a group that fills itself, in its line.
FILLS = "fills itself with what is"
READ_WHOLE = 40_000  # characters of texts a read gives whole; the rest by their first words
FIRST_WORDS = 60
MOST_PLACES = 12  # of one `show`
MOST_PAIRS = 6  # that lie over each other, named in one answer
MOST_SAID = 300  # characters of the sentence beside a place
TAKEN = "The user is taken there; one who is busy has a button that goes there."
NOBODY = "Nobody has the chat open, so nobody was taken there: say in your answer where to look."


async def canvas(runner: "AgentRunner", call_id: str, ctx: Ctx, args: dict) -> str:
    """The tool. What it puts is kept in the call as it was taken: its secrets masked."""
    faults = drawn.Faults()
    if other := args.keys() - {"put", "remove", "show"}:
        faults.append(f"canvas takes put, remove and show, not {', '.join(sorted(other))}")
    args = _headed({key: value for key, value in args.items() if key not in other})
    patch = {key: value for key, value in args.items() if value and key != "show"}
    show, seq, stops = args.get("show") or [], None, []
    with runner._factory() as session:
        was, boxes = drawn.standing(session, ctx.cid), _boxes(session, ctx.cid)
        before = _called(was.things if was else {}, boxes)
        left = _called(drawn.model_left(session, ctx.cid), boxes)
        if patch or show or faults:
            seq, stops = _done(session, ctx, patch, show, boxes, faults)
        row = drawn.standing(session, ctx.cid)
        things = _called(row.things if row else {}, boxes)
        things = {own: drawn.masked(one) for own, one in things.items()}
    if show:
        kept = [
            {"id": one["id"], "say": stop["say"]} for one, stop in zip(show, stops, strict=True)
        ]
        args = args | {"show": kept}
        if not patch:
            runner._set_call(ctx.cid, call_id, arguments=json.dumps(args, ensure_ascii=False))
            return _take(runner, ctx.cid, stops)
    put = [*dict.fromkeys(one["id"] for one in patch.get("put", ()))]
    facts = _facts(patch, things, put)
    reads = await asyncio.to_thread(_reads, runner, ctx.cid, put or [*things])
    things |= {own: things[own] | {"read": said} for own, said in reads.items()}
    if not patch:
        return f"{said(things, READ_WHOLE)}\n\n{WRITTEN}"
    if put:
        taken = [
            {key: things.get(one["id"], {}).get(key, value) for key, value in one.items()}
            for one in patch["put"]
        ]
        args = args | {"put": taken}
    if put or show:
        runner._set_call(ctx.cid, call_id, arguments=json.dumps(args, ensure_ascii=False))
    if seq is not None:
        runner.bus.emit(ctx.cid, ctx.run_id, "canvas.changed", {"seq": seq})
    if not show:
        _offer(
            runner,
            ctx.cid,
            {own: things[own] for own in put if own in things and own not in before},
        )
    taken_there = [_take(runner, ctx.cid, stops)] if show else []
    parts = ["Done; the user sees it." if seq else "That is how it stood already.", *taken_there]
    return "\n".join([*parts, *facts, *_touched(things, before, left, put)])


def _facts(patch: dict, things: dict[str, dict], put: list[str]) -> list[str]:
    """What the call may not have meant, measured, and no refusal: a size made the least there is,
    and what lies over what."""
    facts = [
        f"{one['id']}: its size is {things[one['id']]['size']}, {drawn.SIZES[0]} is the least."
        for one in patch.get("put", ())
        if one.get("size") and min(one["size"]) < drawn.SIZES[0]
        if "size" in things.get(one["id"], {})  # (not where a later word on it took that away)
    ]
    if pairs := drawn.over_each_other(things, put):
        said = "; ".join(f"{low} lies under {top}" for low, top in pairs[:MOST_PAIRS])
        more = len(pairs) - MOST_PAIRS
        facts.append(f"Measured: {said}{f'; and {more} more such pairs' if more > 0 else ''}.")
    return facts


def _headed(args: dict) -> dict:
    """The call with each text that came with a title, as models write them, under that title as its
    heading: a title of its own makes a group."""

    def headed(one: object) -> object:
        if not isinstance(one, dict):
            return one
        text, title = one.get("text"), one.get("title")
        if not isinstance(text, str) or not isinstance(title, str) or not text.strip():
            return one
        title, first = " ".join(title.split()), text.strip().splitlines()[0].strip("#* ")
        if title and first != title:
            text = f"### {title}\n\n{text}"
        return {key: value for key, value in one.items() if key != "title"} | {"text": text}

    put = args.get("put")
    return args | {"put": [headed(one) for one in put]} if isinstance(put, list) else args


def _done(
    session: Session,
    ctx: Ctx,
    patch: dict,
    show: list,
    boxes: dict[str, str],
    faults: drawn.Faults,
) -> tuple[int | None, list[dict]]:
    """The change saved - its number, None where it changes nothing - and the places to show. Each
    place is looked at before anything is saved: where one is wrong, nothing is done, and all that
    is wrong (`faults`: known already) is told at once."""
    was = drawn.standing(session, ctx.cid)
    then, stops = was.things if was else {}, []
    try:
        meant = _meant(patch, boxes, ctx.root, faults)
        before = len(faults)
        with faults:
            then = drawn.apply(then, meant, "model")
        if len(faults) > before:  # (a place it would have put is no second fault)
            then = then | _as_if(meant)
        with faults:
            stops = _stops(show, then, boxes, ctx.root)
        faults.tell()
        return drawn.change(session, ctx.cid, meant, "model"), stops
    except drawn.NotTaken as exc:
        why = str(exc)
        for called, own in boxes.items():
            why = why.replace(own, called)
        raise ToolError(f"nothing was changed: {why}.\n{WRITTEN}") from None


def _as_if(meant: dict) -> dict[str, dict]:
    """What a refused change would have put, for the places it shows."""
    put = meant.get("put")
    named = [one for one in put if isinstance(one, dict)] if isinstance(put, list) else []
    return {str(one.get("id")): {"from": ""} if "from" in one else {"text": ""} for one in named}


def _touched(things: dict, before: dict, left: dict, put: list[str]) -> list[str]:
    """What a change touched, and what the user had done since the one before it."""
    parts = []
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
    return parts


def _offer(runner: "AgentRunner", cid: str, new: dict[str, dict]) -> None:
    """New drawings nobody is taken to: one may lie out of the user's sight, and the page then says
    so, with a button."""
    places = [{"id": f"drawn:{own}", "say": _name(one)} for own, one in new.items() if _stands(one)]
    if places:
        payload = {"places": places[:MOST_PLACES], "drawn": True}
        runner.bus.emit_transient(cid, "canvas.show", payload)


def _take(runner: "AgentRunner", cid: str, stops: list[dict]) -> str:
    """Hands the places to the pages that have the chat open, which know whether their user is busy.
    It is kept nowhere: nothing opens by itself after a reload, or for an old message."""
    if not runner.bus.watching(cid):
        return NOBODY
    runner.bus.emit_transient(cid, "canvas.show", {"places": stops})
    return TAKEN


def _stops(
    show: object, things: dict[str, dict], boxes: dict[str, str], root: str | None
) -> list[dict]:
    """The places of a `show` as the page knows them, each with its sentence: nothing but what is
    in the chat - its Canvas, its agents and steps, its project's files."""
    if not isinstance(show, list) or len(show) > MOST_PLACES:
        raise drawn.NotTaken(f"show is a list of {MOST_PLACES} places at most")
    stops, faults = [], drawn.Faults()
    for one in show:
        own = one.get("id") if isinstance(one, dict) else None
        if not isinstance(own, str) or one.keys() - {"id", "say"}:
            faults.append("show: each place is an object with its id, and say")
            continue
        say = one.get("say") or ""
        if not isinstance(say, str) or len(say) > MOST_SAID:
            faults.append(f"{own:.60}: say is one sentence, {MOST_SAID} characters at most")
            say = ""
        with faults:
            place, name = _stop(own, things, boxes, root)
            stops.append({"id": place, "say": masking.masked(" ".join(say.split())) or name})
    faults.tell()
    return stops


def _stop(own: str, things: dict, boxes: dict[str, str], root: str | None) -> tuple[str, str]:
    """One place's id on the page, and its name."""
    if own in things and ":" not in own:
        if not _stands(things[own]):
            raise drawn.NotTaken(f"show: {own} is an arrow: show what it is between")
        return f"drawn:{own}", _name(drawn.masked(things[own]))
    if own != "changes" and not own.startswith("file:"):
        if own in boxes:
            return boxes[own], own
        there = ", ".join([*(each for each in things if ":" not in each), *boxes]) or "none yet"
        raise drawn.NotTaken(
            f"show: there is no {own!r:.60}. There are: {there}; and file:<its path in the "
            "project>, and changes"
        )
    if root is None:
        raise drawn.NotTaken(f"{own:.60}: this chat has no folder, so no files or changes")
    if own == "changes":
        return own, "What changed"
    try:
        rel = views.check_shown(Workspace(root), own.removeprefix("file:"))
        project_files._where(Path(root).resolve(), rel)  # (and what the Workspace itself reads)
    except (WorkspaceError, project_files.Refused, OSError, ValueError) as exc:
        raise drawn.NotTaken(f"show: {exc}") from None
    if stray_in_koloni(rel):
        raise drawn.NotTaken(f"show: {rel} is KOLONİ's own: give the path as it is in the project")
    return f"file:{rel}", rel


def _stands(one: dict) -> bool:
    """Whether it has a place of its own to go to: an arrow has none."""
    return drawn.kind_of(one) in ("text", "chart", "group")


def _name(one: dict) -> str:
    """What a drawn thing is called where it is not seen: its title, or its first words."""
    name = one.get("title") or one.get("chart", {}).get("title") or one.get("text") or ""
    name = " ".join(re.sub(r"```\w*|[|#*`>]+|-{2,}", " ", name).split())
    return name[:FIRST_WORDS] or one.get("chart", {}).get("file", "A drawing")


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


def _reads(runner: "AgentRunner", cid: str, ids: list[str]) -> dict[str, str]:
    """What KOLONİ finds in the file of each chart among these things, for the Orchestrator."""
    out = {}
    with runner._factory() as session:
        row = drawn.standing(session, cid)
        among = canvas_chart.places(runner, session, cid)
        for own in ids:
            if row is None or not (chart := row.things.get(own, {}).get("chart")):
                continue
            read = canvas_chart.look(session, cid, own, chart, among)
            said = "its file is not there yet"
            if read["read_at"]:
                said = f"{read['total']:,} rows read"
                said += f" in {runner._name_of(read['owner'])}'s copy" if read["owner"] else ""
            if read["passed"]:
                said += f"; {read['passed']:,} more passed over: more cells than the header has"
            if read["open"]:
                said += "; its last line has no line break, so it is left out as half written"
            if read["why"]:
                said += f"; not read now: {read['why']}"
            if read["missing"]:
                there = masking.masked(", ".join(read["columns"]))
                said += f"; no column {', '.join(read['missing'])}, it has: {there}"
            out[own] = said
    return out


def _in_project(own: str, chart: dict, root: str | None) -> dict:
    """The chart with its file's path in the project, which need not be there yet."""
    if root is None:
        raise drawn.NotTaken(f"{own}: a chart is of a file, and this chat has no folder")
    ws, file = Workspace(root), chart["file"]
    try:
        rel = ws.rel(ws.resolve(file))
    except (WorkspaceError, OSError, ValueError):
        rel = ""
    if not rel or Path(rel).is_absolute() or is_secret(rel) or stray_in_koloni(rel):
        raise drawn.NotTaken(
            f"{own}: {file!r:.200} is a secret, or not in the project. Give the path as it is in "
            "the project; the agents' copies are looked in by the same path"
        )
    return chart | {"file": rel}


def _meant(patch: dict, boxes: dict[str, str], root: str | None, faults: drawn.Faults) -> dict:
    """The change with the boxes of the work by their nodes' ids, a chart's file by its path; what
    has none of these goes on as it is, for its other faults."""
    if not isinstance(patch.get("put"), list):
        return patch
    put, unknown = [], []
    for one in patch["put"]:
        own = one.get("id") if isinstance(one, dict) else None
        if isinstance(own, str) and ":" in own:
            if own not in boxes:
                unknown.append(f"{own!r:.60}")
            one = one | {"id": boxes.get(own) or re.sub(r"[^\w:.-]", "-", own)}
        chart = one.get("chart") if isinstance(one, dict) else None
        if isinstance(chart, dict) and isinstance(chart.get("file"), str):
            with faults:
                one = one | {"chart": _in_project(str(own), chart, root)}
        put.append(one)
    if unknown:
        names, there = ", ".join(dict.fromkeys(unknown)), ", ".join(boxes) or "none yet"
        faults.append(f"the work has no box {names}. Its boxes: {there}")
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
    if chart := one.get("chart"):
        line += f", {chart['as']} of {', '.join(chart['y'])} in {chart['file']}"
        line += f" ({one['read']})" if "read" in one else ""
    line += "".join(f", {key} {one[key]}" for key in ("in", "near", "at", "size") if key in one)
    line += f", {FILLS} {one['holds']}" if "holds" in one else ""
    line += "".join(f", {key}ed" for key in ("fold", "mark") if key in one)
    first = one.get("text") or one.get("title") or one.get("chart", {}).get("title", "")
    first = " ".join(first.split())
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
