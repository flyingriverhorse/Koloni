"""A word of the user's on a model, kept from the chat as that model's note for agents (the
Orchestrator's note_model), and its way back: Undo on KOLONİ's line, which holds the note before."""

from sqlalchemy.orm import Session

from app.db.models import Message, now
from app.llm.providers import MAX_MODEL_NOTE, _line, list_providers
from app.memory.preference_words import UNDONE, kept_line
from app.teams.roles import shown_name
from app.teams.team import guide, quoted

# (The page knows it by its first words: `KoloniLine.tsx`.)
NOTED = "Noted on {model} ({where}): {note}, from your words {said}"


class Changed(ValueError):
    """The note is not the one the line wrote any more."""


def write(session: Session, model: str, note: str, sentence: str) -> tuple[str, dict]:
    """`note`, from the user's `sentence`, as the note of `model` on every provider that lists it.
    Returns KOLONİ's line for the chat and what its Undo needs (`Message.blocks`). ValueError says
    why not. Not committed."""
    kept = _line(kept_line(note), MAX_MODEL_NOTE, "a model's note")
    if kept is None:
        raise ValueError("the note is empty")
    before, where = {}, []
    providers = list_providers(session)
    for one in providers:
        for row in one.models or []:
            if row["name"] == model:
                # (Said again, the same note: Undo takes it away, it does not put it back.)
                before[one.id] = None if row.get("note") == kept else row.get("note")
                where.append(shown_name(one.name))
    if not before:
        names = {name for entry in guide(providers) for name, _note in entry.models}
        listed = ", ".join(quoted(name) for name in sorted(names)) or "none"
        raise ValueError(
            f"no provider lists a model named {quoted(model)}. Listed for agents: {listed}. One "
            "that is not there is added first, by the user, on the Models page"
        )
    _put(session, model, dict.fromkeys(before, kept))
    line = NOTED.format(
        model=model, where=" and ".join(where), note=quoted(kept), said=quoted(kept_line(sentence))
    )
    return line, {"model_note": {"model": model, "note": kept, "before": before}}


def undo(session: Session, message: Message) -> None:
    """The note before `message`'s, on each provider that still lists the model. LookupError: the
    line noted nothing; `Changed`: undone already, or the note was changed since. Not committed."""
    kept = (message.blocks or {}).get("model_note")
    if message.role != "koloni" or not kept:
        raise LookupError("no note of a model was written by that")
    if message.content.endswith(UNDONE):
        raise Changed("it was undone already")
    rows = [
        row
        for one in list_providers(session)
        if one.id in kept["before"]
        for row in one.models or []
        if row["name"] == kept["model"]
    ]
    if not rows or any(row.get("note") != kept["note"] for row in rows):
        raise Changed("the note was changed since: change it on the Models page")
    _put(session, kept["model"], kept["before"])
    message.content += UNDONE


def _put(session: Session, model: str, notes: dict[str, str | None]) -> None:
    """The note of `model` on each provider of `notes`. (A new list, so the JSON column is seen to
    change; `updated_at`, so an open window of the provider's shows it.)"""
    for one in list_providers(session):
        if one.id in notes:
            one.models = [
                {**row, "note": notes[one.id]} if row["name"] == model else row
                for row in one.models or []
            ]
            one.updated_at = now()
