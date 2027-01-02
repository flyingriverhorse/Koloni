"""What the user sends from a chat's Canvas as a message of theirs ("Do this" on what they drew):
KOLONİ's sentence for the chat, and the drawing as numbers and words for the Orchestrator, kept
apart from what they typed (`Message.blocks["canvas"]`, never `Message.content`): words in a box may
be a model's or pasted, and are nobody's leave (`db.work_words.users_word`)."""

from typing import NamedTuple

from sqlalchemy.orm import Session

from app import canvas
from app.shapes.schemas_at_work import DrawnBox
from app.teams.team import quoted

MOST_BOXES = 80
MOST_DATA = 20_000  # characters of the drawing as it is handed over
GONE = "the Canvas changed meanwhile: look at the drawing, then press Do this again"
NOTHING = "nothing is drawn there: draw a box first"
TOO_MANY = (
    "{count:,} boxes are too many to make something from at once, {most} at most: pick a part of "
    "the drawing, then press Do this"
)
TOO_LONG = (
    "the drawing holds {count:,} characters, {most:,} at most: pick a part of it, or shorten the "
    "words in its boxes, then press Do this"
)


class Sent(NamedTuple):
    """`said`: KOLONİ's sentence, which the chat shows; `data`: the drawing, a line each."""

    said: str
    data: str


def drawing(session: Session, cid: str, boxes: list[DrawnBox]) -> Sent:
    """These things of the chat's Canvas, and the arrows between them. Their words are the record's,
    masked as the Orchestrator is shown them; only where each stands is the page's to say, which
    alone lays out what nobody placed. NotTaken with why, in plain words."""
    row = canvas.standing(session, cid)
    things = row.things if row else {}
    placed = {box.id: box for box in boxes}
    if not placed:
        raise canvas.NotTaken(NOTHING)
    if any(canvas.kind_of(things.get(own, {})) in ("box", "arrow") for own in placed):
        raise canvas.NotTaken(GONE)
    if len(placed) > MOST_BOXES:
        raise canvas.NotTaken(TOO_MANY.format(count=len(placed), most=MOST_BOXES))
    order = _reading_order([*placed.values()])
    left, top = min(box.at[0] for box in order), min(box.at[1] for box in order)
    number = {box.id: n for n, box in enumerate(order, 1)}
    lines = [
        f"{number[box.id]}. {_what(things[box.id])}, at {box.at[0] - left:.0f}, "
        f"{box.at[1] - top:.0f}, {box.size[0]:.0f} wide, {box.size[1]:.0f} high: "
        f"{_words(canvas.masked(things[box.id]))}"
        for box in order
    ]
    arrows = sorted(
        (number[one["from"]], number[one["to"]])
        for one in things.values()
        if one.get("from") in number and one.get("to") in number
    )
    if arrows:
        lines.append(f"Arrows: {'; '.join(f'{a} to {b}' for a, b in arrows)}")
    data = "\n".join(lines)
    if len(data) > MOST_DATA:
        raise canvas.NotTaken(TOO_LONG.format(count=len(data), most=MOST_DATA))
    counted = [_count(len(order), "box", "boxes")]
    counted += [_count(len(arrows), "arrow", "arrows")] if arrows else []
    return Sent(f"Make this from my drawing: {', '.join(counted)}.", data)


def _reading_order(boxes: list[DrawnBox]) -> list[DrawnBox]:
    """Row by row, each from left to right: drawn by hand, two are of one row where their tops are
    nearer than half the lower one of the two is high."""
    rows: list[list[DrawnBox]] = []
    for box in sorted(boxes, key=lambda one: (one.at[1], one.at[0], one.id)):
        first = rows[-1][0] if rows else None
        if first and box.at[1] - first.at[1] < min(box.size[1], first.size[1]) / 2:
            rows[-1].append(box)
        else:
            rows.append([box])
    return [box for row in rows for box in sorted(row, key=lambda one: (one.at[0], one.id))]


def _what(one: dict) -> str:
    """A thing's kind, and whose words it holds where they are not the user's."""
    kind = {"text": "box"}.get(canvas.kind_of(one), canvas.kind_of(one))
    return f"{kind} (words of the Orchestrator's)" if one.get("by") == "model" else kind


def _words(one: dict) -> str:
    if chart := one.get("chart"):
        return quoted(f"{', '.join(chart['y'])} in {chart['file']}")
    return quoted(one.get("text") or one["title"])


def _count(n: int, one: str, more: str) -> str:
    return f"{n} {one if n == 1 else more}"
