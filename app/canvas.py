"""What the Orchestrator and the user put on a chat's Canvas: text, groups and arrows between them,
beside the map of the work, which KOLONİ draws from its records and nothing here touches.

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
KINDS = {"text": {"text"}, "group": {"title"}, "arrow": {"from", "to"}}
_CONTENT = {"text", "title", "from", "to"}
_PLACE = {"in", "near", "at", "size"}
_OWN = {"by", "placed_by", "changed"}  # KOLONİ's alone: let go of wherever they come in
_ID = re.compile(r"[\w-]{1,40}")


class NotTaken(ValueError):
    """Why a change was not taken; nothing of it was."""


def kind_of(thing: dict) -> str:
    """text, group or arrow."""
    return next(kind for kind, fields in KINDS.items() if fields & thing.keys())


def apply(things: dict[str, dict], patch: dict, by: str) -> dict[str, dict]:
    """The things as `patch` leaves them, `things` itself untouched: `remove`, ids; `put`, things
    with their id - a new one, or only what changes of one that is there (null: that field goes).
    `laid` (the page's): where it had placed things that have no place of their own, kept so that
    they do not move as another does - nobody's doing, so `placed_by` stays. `by`, model or user:
    who the change is of, whatever the patch says. NotTaken: all of it is refused."""
    now = {own: dict(one) for own, one in things.items()}
    for own, at in (patch.get("laid") or {}).items():
        if own in now and "at" not in now[own] and kind_of(now[own]) != "arrow":
            now[own]["at"] = _pair(own, "at", at, -FARTHEST, FARTHEST)
    _remove(now, _list(patch, "remove"))  # (after it: what was in a group stays where that stood)
    for one in _list(patch, "put"):
        _put(now, one, by)
    _holds_together(now)
    if len(now) > MOST_THINGS:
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
    for own in gone:
        if not isinstance(own, str) or own not in now:
            raise NotTaken(f"remove: nothing on the Canvas has the id {own!r}")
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
                if at and "at" in was:
                    one["at"] = [at[0] + was["at"][0], at[1] + was["at"][1]]


def _put(now: dict[str, dict], given: object, by: str) -> None:
    if not isinstance(given, dict):
        raise NotTaken("put: each thing is an object with its id")
    own = given.get("id")
    if not isinstance(own, str) or not _ID.fullmatch(own):
        raise NotTaken(f"an id is 1 to 40 letters, digits, - or _, not {own!r:.60}")
    said = {key: value for key, value in given.items() if key not in {"id", *_OWN}}
    if other := said.keys() - _CONTENT - _PLACE:
        raise NotTaken(f"{own}: there is no {', '.join(sorted(other))} here")
    was = now.get(own, {})
    one = {key: value for key, value in was.items() if key not in said}
    one |= {key: _value(own, key, value) for key, value in said.items() if value is not None}
    if by == "model":  # (the user's own words stay as typed; the model is shown them `masked`)
        one = masked(one)
    # The newest word on where it stands holds: beside another or in a group, or a place.
    if said.keys() & {"in", "near"} and "at" not in said:
        one.pop("at", None)
    if said.get("at") is not None and "near" not in said:
        one.pop("near", None)
    _is_one_kind(own, one)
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


def _is_one_kind(own: str, one: dict) -> None:
    kinds = [kind for kind, fields in KINDS.items() if fields & one.keys()]
    if len(kinds) != 1:
        raise NotTaken(f"{own}: a thing is a text, a title (a group), or from and to (an arrow)")
    if kinds == ["arrow"] and not one.keys() >= {"from", "to"}:
        raise NotTaken(f"{own}: an arrow has from and to")
    if kinds == ["arrow"] and one.keys() & _PLACE:
        raise NotTaken(f"{own}: an arrow has no place of its own")


def _value(own: str, key: str, value: object):
    """A field's value as it is kept."""
    if key == "at":
        return _pair(own, key, value, -FARTHEST, FARTHEST)
    if key == "size":
        return _pair(own, key, value, *SIZES)
    if not isinstance(value, str) or not value.strip():
        raise NotTaken(f"{own}: {key} is words")
    most = {"text": MOST_TEXT, "title": MOST_TITLE}.get(key, MOST_TITLE)
    if len(value) > most:
        raise NotTaken(f"{own}: {key} has {len(value):,} characters, {most:,} at most")
    return value.strip("\r\n") if key == "text" else value


def masked(one: dict) -> dict:
    """A thing with the secrets in its words masked."""
    how = {"text": masking.masked_lines, "title": masking.masked}
    return one | {key: how[key](one[key]) or "***" for key in how.keys() & one.keys()}


def _pair(own: str, key: str, value: object, least: int, most: int) -> list[int]:
    two = value if isinstance(value, list) and len(value) == 2 else []
    numbers = [n for n in two if type(n) in (int, float) and least <= n <= most]
    if len(numbers) != 2:
        raise NotTaken(f"{own}: {key} is two numbers from {least} to {most}")
    return [round(n) for n in numbers]


def _holds_together(now: dict[str, dict]) -> None:
    """Every thing one names is there, and what it can be (looked at once all are put: two things of
    one change may name each other)."""
    for own, one in now.items():
        for key in ("from", "to", "near"):
            other = one.get(key)
            if other is None:
                continue
            if other == own or other not in now or kind_of(now[other]) == "arrow":
                raise NotTaken(f"{own}: {key} names another thing drawn here, which {other} is not")
        group = one.get("in")
        if group is not None and (group not in now or kind_of(now[group]) != "group"):
            raise NotTaken(f"{own}: in names a group drawn here, which {group} is not")
        if group is not None and kind_of(one) == "group":
            raise NotTaken(f"{own}: a group is in no other group")
        if "from" in one and one["from"] == one["to"]:
            raise NotTaken(f"{own}: an arrow goes from one thing to another")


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
