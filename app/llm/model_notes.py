"""A word of the user's on a model, kept from the chat as that model's note for agents (the
Orchestrator's note_model), and its way back: Undo on KOLONİ's line, which holds the note before."""

from sqlalchemy.orm import Session

from app.db.models import Message, now
from app.llm.providers import MAX_MODEL_NOTE, _line, list_providers
from app.memory import preference_words
from app.teams.roles import shown_name
from app.teams.team import guide, quoted

# (The page knows it by its first words: `KoloniLine.tsx`.)
NOTED = "Noted on {model} ({where}): {note}, from your words {said}"
IN_PLACE_OF = ", in place of {was}"  # (what the note held before, where it held another)


class Changed(ValueError):
    """The note is not the one the line wrote any more."""


def write(session: Session, model: str, note: str, sentence: str) -> tuple[str, dict, str]:
    """`note`, from the user's `sentence`, as the note of `model` on every provider that lists it.
    Returns KOLONİ's line for the chat, what its Undo needs (`Message.blocks`) and the other notes
    it took the place of, each once ("": none) - all empty where it stands already, word for word.
    ValueError says why not. Not committed."""
    kept = _line(preference_words.kept_line(note), MAX_MODEL_NOTE, "a model's note")
    if kept is None:
        raise ValueError("the note is empty")
    before, where, gone = {}, [], {}
    providers = list_providers(session)
    stands = True
    for one in providers:
        for row in one.models or []:
            if row["name"] == model:
                # (Said again, the same note: Undo takes it away, it does not put it back.)
                before[one.id] = None if row.get("note") == kept else row.get("note")
                stands = stands and row.get("note") == kept
                where.append(shown_name(one.name))
                if before[one.id]:
                    gone.setdefault(quoted(before[one.id]), []).append(where[-1])
    if not before:
        names = {name for entry in guide(providers) for name, _note in entry.models}
        listed = ", ".join(quoted(name) for name in sorted(names)) or "none"
        raise ValueError(
            f"no provider lists a model named {quoted(model)}. Listed for agents: {listed}. One "
            "that is not there is added first, by the user, on the Models page"
        )
    if stands:  # (said again, everywhere the same: nothing to write, or to undo)
        return "", {}, ""
    _put(session, model, dict.fromkeys(before, kept))
    line = NOTED.format(
        model=model,
        where=" and ".join(where),
        note=quoted(kept),
        said=quoted(preference_words.kept_line(sentence)),
    )
    was = " and ".join(
        old if len(gone) == 1 else f"{old} ({', '.join(names)})" for old, names in gone.items()
    )
    line += IN_PLACE_OF.format(was=was) if was else ""
    return line, {"model_note": {"model": model, "note": kept, "before": before}}, was


def undo(session: Session, message: Message) -> None:
    """The note before `message`'s, on each provider that still lists the model. LookupError: the
    line noted nothing; `Changed`: undone already, or the note was changed since. Not committed."""
    kept = (message.blocks or {}).get("model_note")
    if message.role != "koloni" or not kept:
        raise LookupError("no note of a model was written by that")
    if message.content.endswith(preference_words.UNDONE):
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
    message.content += preference_words.UNDONE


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
