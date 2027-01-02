"""What the Orchestrator and the user put on a chat's Canvas: text, charts of a file (read by
`app.canvas_chart`), groups and arrows between them, beside the map of the work, which KOLONİ draws
from its records. Of a box of the work only where it stands is kept here, and whether it is folded
or marked: what it says is the record's.

`apply` is the one way anything of it changes, the tool's calls (`app.agent.canvas_tool`) and the
page's (`app.api.canvas`) alike; each change is a row (`CanvasRevision`), and Undo and Redo are rows
too. Called from the event loop's thread with no await between the read and the save, so two changes
at once are one after the other."""

import json
import re

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.canvas_models import CanvasRevision
from app.judge import masking

MOST_THINGS = 200
MOST_TEXT = 8_000  # characters of one text
MOST_TITLE = 200
MOST_OF_ALL = 500_000  # characters of the whole Canvas
FARTHEST = 100_000  # pixels
SIZES = (80, 4_000)  # pixels
# What a thing is, by the fields it has.
KINDS = {"text": {"text"}, "chart": {"chart"}, "group": {"title"}, "arrow": {"from", "to"}}
_CONTENT = {"text", "chart", "title", "from", "to"}
# How a chart draws its columns, and the most of them each way takes.
FORMS = {"line": 4, "bars": 1, "numbers": 8, "table": 8}
CHART_FILES = (".csv", ".tsv", ".jsonl")
_PLACE = {"in", "near", "at", "size"}
# What of a group is its alone: whose boxes it takes in by itself, as they stand; folded or not.
_GROUP = {"holds", "fold"}
HOLDS = ("waiting", "working", "done")
# What can be said of a box of the work; its id is its node's on the page: "step:<turn>:3".
_BOX = {"in", "at", "fold", "mark"}
_BOX_ID = re.compile(r"[a-z]+(:[\w.-]{1,80}){1,4}")
_OWN = {"by", "placed_by", "changed"}  # KOLONİ's alone: let go of wherever they come in
_ID = re.compile(r"[\w-]{1,40}")


class NotTaken(ValueError):
    """Why a change was not taken; nothing of it was."""


class Faults(list[str]):
    """All that is wrong with a change, to be told at once: a `with` of it keeps a NotTaken."""

    def __enter__(self) -> "Faults":
        return self

    def __exit__(self, _kind: object, exc: BaseException | None, _at: object) -> bool:
        if isinstance(exc, NotTaken):
            self.append(str(exc))
        return isinstance(exc, NotTaken)

    def tell(self) -> None:
        if self:
            raise NotTaken("; ".join(dict.fromkeys(self)))


def kind_of(thing: dict) -> str:
    """text, chart, group or arrow; box: one of the work's, only its place is here."""
    return next((kind for kind, fields in KINDS.items() if fields & thing.keys()), "box")


def apply(things: dict[str, dict], patch: dict, by: str) -> dict[str, dict]:
    """The things as `patch` leaves them, `things` itself untouched: `remove`, ids; `put`, things
    with their id - a new one, or only what changes of one that is there (null: that field goes).
    `laid` (the page's): where it had placed things that have no place of their own, kept so that
    they do not move as another does - nobody's doing, so `placed_by` stays. `by`, model or user:
    who the change is of, whatever the patch says. NotTaken: all of it is refused, each fault
    said."""
    now = {own: dict(one) for own, one in things.items()}
    faults, bad = Faults(), set()
    for own, at in (patch.get("laid") or {}).items():
        if own in now and "at" not in now[own] and kind_of(now[own]) != "arrow":
            with faults:
                now[own]["at"] = _pair(own, "at", at, -FARTHEST, FARTHEST)
    with faults:  # (after `laid`: what was in a group stays where that stood)
        _remove(now, _list(patch, "remove"))
    with faults:
        for one in _list(patch, "put"):
            known = len(faults)
            with faults:
                _put(now, one, by)
            if len(faults) > known and isinstance(one, dict):
                bad.add(str(one.get("id")))
    for own, one in [*now.items()]:
        # A group that fills itself takes no box by name: it has each that stands so.
        if kind_of(one) == "box" and "holds" in now.get(one.get("in", ""), {}):
            del one["in"]
            one.pop("at", None)
            _keep_box(now, own, one)
    _holds_together(now, faults, bad)
    faults.tell()
    if sum(kind_of(one) != "box" for one in now.values()) > MOST_THINGS:
        raise NotTaken(f"the Canvas holds {MOST_THINGS} things at most: remove what is over")
    if len(json.dumps(now, ensure_ascii=False)) > MOST_OF_ALL:
        raise NotTaken(f"the Canvas holds {MOST_OF_ALL:,} characters at most: remove what is over")
    return now


def _list(patch: dict, key: str) -> list:
    given = patch.get(key) or []
    if not isinstance(given, list):
        raise NotTaken(f"{key} is a list")
    return given


def _remove(now: dict[str, dict], gone: list) -> None:
    """Takes things off, and the arrows at them; what was in a group stays where it stood."""
    faults = Faults()
    for own in gone:
        if isinstance(own, str) and ":" in own:
            faults.append(f"{own} is of KOLONİ's record and stays: null gives up its place")
        elif not isinstance(own, str) or own not in now:
            faults.append(f"remove: nothing on the Canvas has the id {own!r}")
    faults.tell()
    for own in gone:
        was = now.pop(own, {})  # (gone already: an arrow at one before it)
        for other, one in [*now.items()]:
            if own in (one.get("from"), one.get("to")):
                del now[other]
            if one.get("near") == own:
                del one["near"]
            if one.get("in") == own:
                del one["in"]
                at = one.pop("at", None)
                if kind_of(one) == "box":
                    _keep_box(now, other, one)  # (back where the map has it)
                elif at and "at" in was:
                    one["at"] = [at[0] + was["at"][0], at[1] + was["at"][1]]


def _put(now: dict[str, dict], given: object, by: str) -> None:
    if not isinstance(given, dict):
        raise NotTaken("put: each thing is an object with its id")
    own = given.get("id")
    said = {key: value for key, value in given.items() if key not in {"id", *_OWN}}
    if isinstance(own, str) and _BOX_ID.fullmatch(own):
        return _put_box(now, own, said, by)
    if not isinstance(own, str) or not _ID.fullmatch(own):
        raise NotTaken(f"an id is 1 to 40 letters, digits, - or _, not {own!r:.60}")
    was, faults = now.get(own, {}), Faults()
    if other := said.keys() - _CONTENT - _PLACE - _GROUP:
        faults.append(f"{own}: there is no {', '.join(sorted(other))} here")
        said = {key: value for key, value in said.items() if key not in other}
    with faults:  # (by its fields alone, whatever is wrong in them)
        _is_one_kind(
            own, {k: v for k, v in (was | said).items() if v is not None and v is not False}
        )
    one = _with(own, was, said, faults)
    faults.tell()
    if by == "model":  # (the user's own words stay as typed; the model is shown them `masked`)
        one = masked(one)
    # The newest word on where it stands holds: beside another or in a group, or a place.
    if said.keys() & {"in", "near"} and "at" not in said:
        one.pop("at", None)
    if said.get("at") is not None and "near" not in said:
        one.pop("near", None)
    if any(one.get(key) != was.get(key) for key in _CONTENT):
        # `changed`: the user's words in place of the model's.
        if by == "user" and was.get("by") == "model":
            one["changed"] = True
        elif by == "model":
            one.pop("changed", None)
        one["by"] = by
    if any(one.get(key) != was.get(key) for key in said.keys() & _PLACE):
        one["placed_by"] = by
    now[own] = one


def _with(own: str, was: dict, said: dict, faults: Faults) -> dict:
    """What was, with what is said of it now: a field that is null, or no longer so, goes."""
    now = {}
    for key, value in said.items():
        with faults:
            now |= {} if value is None else {key: _value(own, key, value)}
    kept = {key: value for key, value in was.items() if key not in said}
    return kept | {key: value for key, value in now.items() if value is not False}


def _put_box(now: dict[str, dict], own: str, said: dict, by: str) -> None:
    """Where a box of the work stands, or how: nothing of what it says."""
    was, faults = now.get(own, {}), Faults()
    if other := said.keys() - _BOX:
        faults.append(
            f"{own}: what it says is KOLONİ's record, which nobody rewrites. Only "
            f"{', '.join(sorted(_BOX))} can be set, not {', '.join(sorted(other))}"
        )
    one = _with(own, was, {key: said[key] for key in said.keys() & _BOX}, faults)
    faults.tell()
    if "in" in said and "at" not in said:
        one.pop("at", None)
    if any(one.get(key) != was.get(key) for key in ("in", "at")):
        one["placed_by"] = by
    _keep_box(now, own, one)


def _keep_box(now: dict[str, dict], own: str, one: dict) -> None:
    """A box of which nothing is said any more is no entry."""
    if not one.keys() & {"in", "at"}:
        one.pop("placed_by", None)
    now[own] = one
    if not one:
        del now[own]


def _is_one_kind(own: str, one: dict) -> None:
    kinds = [kind for kind, fields in KINDS.items() if fields & one.keys()]
    if len(kinds) != 1:
        raise NotTaken(f"{own}: a thing is a text, a chart, a title (a group), or from and to")
    if kinds == ["arrow"] and not one.keys() >= {"from", "to"}:
        raise NotTaken(f"{own}: an arrow has from and to")
    if kinds == ["arrow"] and one.keys() & _PLACE:
        raise NotTaken(f"{own}: an arrow has no place of its own")
    if kinds != ["group"] and (other := one.keys() & _GROUP):
        raise NotTaken(f"{own}: only a group, or a box of the work, has {min(other)}")


def _value(own: str, key: str, value: object):
    """A field's value as it is kept."""
    if key == "at":
        return _pair(own, key, value, -FARTHEST, FARTHEST)
    if key == "size":
        return _pair(own, key, value, *SIZES)
    if key in ("fold", "mark"):
        if not isinstance(value, bool):
            raise NotTaken(f"{own}: {key} is true or false")
        return value
    if key == "holds" and value not in HOLDS:
        raise NotTaken(f"{own}: holds is {', '.join(HOLDS[:-1])} or {HOLDS[-1]}")
    if key == "chart":
        return _chart(own, value)
    if not isinstance(value, str) or not value.strip():
        raise NotTaken(f"{own}: {key} is words")
    most = {"text": MOST_TEXT, "title": MOST_TITLE}.get(key, MOST_TITLE)
    if len(value) > most:
        raise NotTaken(f"{own}: {key} has {len(value):,} characters, {most:,} at most")
    return value.strip("\r\n") if key == "text" else value


def _chart(own: str, value: object) -> dict:
    """What a chart is of: a file, and which of its columns are drawn how."""
    if not isinstance(value, dict) or (value.keys() - {"file", "as", "x", "y", "title"}):
        raise NotTaken(f"{own}: a chart has file, as and y, and x and title where wanted")
    now = {key: each for key, each in value.items() if each is not None}
    most, y, faults = FORMS.get(str(now.get("as"))), now.get("y"), Faults()
    if most is None:
        faults.append(f"{own}: a chart's as is {', '.join(FORMS)}")
    if not isinstance(y, list) or not 1 <= len(y) <= (most or len(y)):
        faults.append(f"{own}: y is a list of columns, {most or 8} at most for {now.get('as')}")
    of = y if isinstance(y, list) else []
    for words in (now.get("file"), *of, *(now[key] for key in ("x", "title") if key in now)):
        if not isinstance(words, str) or not words.strip() or len(words) > MOST_TITLE:
            faults.append(f"{own}: a chart's file, columns and title are words, {MOST_TITLE} long")
    if not str(now.get("file")).lower().endswith(CHART_FILES):
        faults.append(f"{own}: a chart's file is {', '.join(CHART_FILES)}")
    faults.tell()
    return now


def masked(one: dict) -> dict:
    """A thing with the secrets in its words masked."""
    if "title" in one.get("chart", {}):
        one = one | {"chart": masked(one["chart"])}
    how = {"text": masking.masked_lines, "title": masking.masked}
    return one | {key: how[key](one[key]) or "***" for key in how.keys() & one.keys()}


def _pair(own: str, key: str, value: object, least: int, most: int) -> list[int]:
    two = value if isinstance(value, list) and len(value) == 2 else []
    if key == "size":  # (one too small is as small as they come: the answer says so)
        two = [max(n, least) if type(n) in (int, float) else n for n in two]
    numbers = [n for n in two if type(n) in (int, float) and least <= n <= most]
    if len(numbers) != 2:
        raise NotTaken(f"{own}: {key} is two numbers from {least} to {most}")
    return [round(n) for n in numbers]


def _holds_together(now: dict[str, dict], faults: Faults, bad: set[str]) -> None:
    """Every thing one names is there, and what it can be (looked at once all are put: two things of
    one change may name each other). One of `bad`, refused itself, is no second fault."""
    for own, one in now.items():
        for key in ("from", "to", "near"):
            other = one.get(key)
            if other is None or other in bad:
                continue
            if other == own or kind_of(now.get(other, {})) in ("arrow", "box"):
                faults.append(f"{own}: {key} names another thing drawn here, which {other} is not")
        group = one.get("in")
        if group is not None and group not in bad and kind_of(now.get(group, {})) != "group":
            faults.append(f"{own}: in names a group drawn here, which {group} is not")
        if group is not None and kind_of(one) == "group":
            faults.append(f"{own}: a group is in no other group")
        if "from" in one and one["from"] == one["to"]:
            faults.append(f"{own}: an arrow goes from one thing to another")


# How small the page draws what has no size of its own (canvas.css, drawnChart.css, drawn.ts): it
# may be bigger, and then lies over more.
_LEAST = {"text": (120, 36), "chart": (322, 36), "group": (240, 120)}
_COLUMN, _FOLDED, _PAD, _HEAD = (302, 120), (240, 60), 16, 44


def over_each_other(things: dict[str, dict], of: list[str]) -> list[tuple[str, str]]:
    """Each of `of` and what it lies over or under, the lower one first: of what somebody gave a
    place, by the sizes known here. Not a box of the work, whose size only the page knows; nor what
    was set beside something, or stands where the page put it, which make way by themselves."""

    def rect(own: str) -> tuple[int, int, int, int]:
        one = things[own]
        (x, y), (wide, high) = one["at"], _LEAST[kind_of(one)]
        if "in" in one:
            x, y = max(x, _PAD), max(y, _HEAD)
        if one.get("fold"):
            return x, y, x + _FOLDED[0], y + _FOLDED[1]
        wide, high = one.get("size") or (_COLUMN if "holds" in one else (wide, high))
        for right, foot in (rect(each)[2:] for each in put if things[each].get("in") == own):
            wide, high = max(wide, right + _PAD), max(high, foot + _PAD)
        return x, y, x + wide, y + high

    put = [
        own
        for own, one in things.items()
        if one.keys() >= {"at", "placed_by"}
        and "near" not in one
        and kind_of(one) in _LEAST
        and "fold" not in things.get(one.get("in", ""), {})
    ]
    # (A group lies under all else; of two alike the later one is drawn on top.)
    put.sort(key=lambda own: kind_of(things[own]) != "group")
    pairs = []
    for at, low in enumerate(put):
        for top in put[at + 1 :]:
            a, b = rect(low), rect(top)
            if (
                {low, top} & {*of}
                and things[low].get("in") == things[top].get("in")
                and (a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3])
            ):
                pairs.append((low, top))
    return pairs


# --- What is kept of it -----------------------------------------------------------------


def standing(session: Session, cid: str) -> CanvasRevision | None:
    """The chat's newest row; None where nothing was ever drawn."""
    newest = select(CanvasRevision).where(CanvasRevision.conversation_id == cid)
    return session.scalar(newest.order_by(CanvasRevision.seq.desc()).limit(1))


def model_left(session: Session, cid: str) -> dict[str, dict]:
    """The things as the model's newest change left them; {} where it made none."""
    its = select(CanvasRevision.things).where(
        CanvasRevision.conversation_id == cid, CanvasRevision.by == "model"
    )
    return session.scalar(its.order_by(CanvasRevision.seq.desc()).limit(1)) or {}


def last_seq(session: Session, cid: str) -> int:
    """The number of the chat's newest row, by which a page knows that it has all; 0: none."""
    newest = select(func.max(CanvasRevision.seq)).where(CanvasRevision.conversation_id == cid)
    return session.scalar(newest) or 0


def change(session: Session, cid: str, patch: dict, by: str) -> int | None:
    """Apply `patch` to what stands now, and save it: the new row's number, None where it changes
    nothing. NotTaken as `apply`."""
    was = standing(session, cid)
    things = was.things if was else {}
    now = apply(things, patch, by)
    return None if now == things else _save(session, cid, by, now)


def _save(
    session: Session, cid: str, by: str, things: dict[str, dict], back_to: int | None = None
) -> int:
    seq = last_seq(session, cid) + 1
    session.add(CanvasRevision(conversation_id=cid, seq=seq, by=by, things=things, back_to=back_to))
    session.commit()
    return seq


def ways(session: Session, cid: str) -> dict[str, int | None]:
    """The change whose things an `undo` and a `redo` would put back (0: the empty Canvas); None:
    there is none. A change was made on what stood in the row before it; Undo goes back there, and
    Redo to the newest change made on what stands now."""
    of_chat = select(CanvasRevision.seq, CanvasRevision.back_to).where(
        CanvasRevision.conversation_id == cid
    )
    rows = {seq: back for seq, back in session.execute(of_chat)}

    def stood(seq: int) -> int:
        back = rows.get(seq)
        return seq if back is None else back

    here = stood(max(rows, default=0))
    on_it = (seq for seq, back in rows.items() if back is None and stood(seq - 1) == here)
    return {"undo": stood(here - 1) if here else None, "redo": max(on_it, default=None)}


def go(session: Session, cid: str, way: str, by: str) -> int:
    """`way`, undo or redo, as a row of its own; its number. NotTaken where there is none."""
    to = ways(session, cid)[way]
    if to is None:
        raise NotTaken(f"there is nothing to {way}")
    things = session.get_one(CanvasRevision, (cid, to)).things if to else {}
    return _save(session, cid, by, things, back_to=to)
