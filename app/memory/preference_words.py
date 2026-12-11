"""New preferences taken from the user's own words, for suggest_preference.
Which of the user's sentences a quote comes from: their own prose only, as the check of the user's
words (`app.judge`) reads it, never a fenced, `>`-quoted, indented or backticked line (what they
pasted: an agent's report, a file). The Orchestrator judges whether a wish holds for later turns
(`standing`) and for this project or every project (`scope`); KOLONİ keeps the limits
(`decided`, `adds_alone`, `own_sentence`), the record and the ways back: Undo of a line that was
added, Keep it anyway of one that was not, and a kept line's Remove and Move between Your
preferences and this project's rules."""

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app import judge
from app import memory as kept
from app.db.models import Memory, Message, Project, UserPreferences, now
from app.db.turn_models import Flag
from app.judge import masking
from app.workspace import koloni

FLAG = "preferences_from_words"
MODES = ("add", "ask")  # Add them, tell me (the default, the user's) · Ask me first
LINE_MOST = 300  # characters of what is kept
ADDED = "Added to your preferences: {line}"  # KOLONİ's line in the chat, with Undo on the page
UNDONE = " · undone"
NOT_KEPT = "Not kept, for this task only: {line}"  # ...with Keep it anyway on the page
ON_A_CARD = " · on a card"  # (Keep it anyway was pressed: the card asks where it goes)
ONLY_OWN = (
    "only your own sentence, as KOLONİ found it in your words, goes into this project's rules "
    "this way: write it there yourself"
)
RULES_DIFFER = (
    "the folder's .koloni/rules.md says other than the rules saved here: settle that on the "
    "Memory page first"
)


def mode(session: Session) -> str:
    """The user's setting: "add" unless they chose "ask"."""
    row = session.get(Flag, FLAG)
    return row.value if row is not None and row.value in MODES else "add"


def choose(session: Session, value: str) -> None:
    """Store `value` as the user's setting, as given (not committed)."""
    row = session.get(Flag, FLAG)
    if row is None:
        session.add(Flag(name=FLAG, value=value))
    else:
        row.value = value


def plain(text: str) -> str:
    """Words as a quote is compared: case, spacing and quotation marks do not count."""
    return " ".join(text.casefold().replace("“", '"').replace("”", '"').split()).strip(" \"'")


def sentences(text: str) -> list[str]:
    """A message's sentences of the user's own prose, as written: only its lines that are not code,
    a quote or an indented block (`judge._prose`), list marks taken off, split into sentences as
    the check of the user's words splits them, and none that holds a backtick."""
    found = []
    for line in judge._prose(text):
        if line is None or not line.strip():
            continue
        for one in judge.SENTENCE.split(judge.LIST_MARK.sub("", line.strip())):
            if one.strip() and "`" not in one:
                found.append(judge._BIDI.sub("", one.strip()))
    return found


def sentence_of(messages: list[str], quote: str) -> tuple[str, str] | None:
    """The user's own sentence that holds `quote` (`messages` newest first: the newest decides),
    as they wrote it, and its message; None where none of their prose holds it."""
    wanted = plain(quote)
    for message in messages:
        for one in reversed(sentences(message)):
            if wanted in plain(one):
                return message, one
    return None


# The Orchestrator judges, with the tool, whether a wish holds for later turns (`standing`) and
# for this project or every project (`scope`); KOLONİ keeps the limits below, records the call and
# shows it.
SCOPES = ("project", "all")
QUOTE_MARKS = "\"'“”‘’«»„"
QUOTING = '"“”«»„'  # (within a sentence too: the marks that quote, not an apostrophe)
NAMES_GIT = "it names a push, a pull request or a merge, which is the user's word each time"
SHOWN = "it is under a heading or in quotes: words they showed, not said"


def adds_alone(message: str, sentence: str) -> str | None:
    """Why the user's `sentence` (of `message`) may not be added without a click; None where it may:
    it names no push, pull request or merge (`judge.MENTIONS`: those are the user's word each time),
    opens with no quotation mark, quotes nothing and is under no heading ("The bot said:")."""
    said = judge._plain(sentence)
    if any(one.search(said) for one in judge.MENTIONS.values()):
        return NAMES_GIT
    if (
        sentence.lstrip()[:1] in QUOTE_MARKS
        or any(mark in sentence for mark in QUOTING)
        or any(head and sentence in line for line, _p, head in judge._headed(message))
    ):
        return SHOWN
    return None


def decided(
    setting: str, standing: bool, scope: str, message: str, sentence: str
) -> tuple[str, str | None]:
    """What KOLONİ does with a suggestion the Orchestrator judged, and `adds_alone`'s why (None
    where it has none: the caller keeps words shown, not said, out of the rules by it): "not_kept"
    for a wish of this task alone; "asked", a card - always for this project's rules (a rule can let
    a command run at Full auto: it is never written but on the user's click), at the user's "Ask me
    first" `setting`, and where `adds_alone` says why not; else "added"."""
    why = adds_alone(message, sentence)
    if not standing:
        return "not_kept", why
    if scope == "project" or setting == "ask" or why:
        return "asked", why
    return "added", None


def kept_line(text: str) -> str:
    """What is kept of a line or a quote: secrets masked, on one line, cut to `LINE_MOST`
    characters with an ellipsis."""
    shown = masking.masked(text)
    return shown if len(shown) <= LINE_MOST else shown[: LINE_MOST - 1] + "…"


def own_sentence(record: Memory) -> bool:
    """Whether a suggestion's line is the user's own sentence, as the Orchestrator's quote was found
    in their words (`noted_by.sentence`): only such a line goes into a project's rules by a click
    here - never the summariser's, a line a model worded, nor words the user showed (quoted, under
    a heading: kept as `noted_by.shown` instead)."""
    return record.origin == "agent" and (record.noted_by or {}).get("sentence") == record.text


def kept_in(record: Memory) -> str | None:
    """Where a suggestion's line is kept: "all" (Your preferences - also each line added before
    its scope was kept) or "project" (the project's rules); None where it is not kept."""
    if (
        record.tier != "preference"
        or record.status != "superseded"
        or record.decided_how != "added"
    ):
        return None
    return (record.noted_by or {}).get("kept_in", "all")


def kept_lines(session: Session, project: Project) -> list[Memory]:
    """This project's suggestions whose line is kept and still there, oldest first - for the
    Memory page, with where each came from, Remove and Move. shortcut: one said in another
    project is listed on that project's page only; list them all if that is missed."""
    held = {
        "all": {kept.text_key(one) for one in (kept.preferences(session) or "").splitlines()},
        "project": {kept.text_key(one) for one in (project.rules or "").splitlines()},
    }
    rows = session.scalars(
        select(Memory)
        .where(
            Memory.project_id == project.id,
            Memory.tier == "preference",
            Memory.status == "superseded",
            Memory.decided_how == "added",
        )
        .order_by(Memory.decided_at, Memory.id)
    )
    return [one for one in rows if kept.text_key(one.text) in held.get(kept_in(one) or "", set())]


def save_rules(project: Project, rules: object) -> None:
    """The project's rules as the user's Save writes them: tidied, and into the folder's
    `.koloni/rules.md` too where what is in effect changes. Not committed."""
    tidy = kept.check_rules(rules)
    try:
        if tidy != kept.rules_in_effect(project):
            koloni.save_rules(project.root_path, tidy)
    except koloni.Refused as refused:
        raise kept.Refused(str(refused), refused.status) from None
    kept.change_rules(project, rules)


def _same_rules(project: Project) -> None:
    """Refused where the folder's rules.md says other than the saved rules: a write here would
    copy it in unread, or write over it."""
    folder = kept.rules_file(project.root_path)[0]
    if folder is not None and (folder or None) != project.rules:
        raise kept.Refused(RULES_DIFFER, 409)


def _rules_with(project: Project, line: str) -> str:
    """The project's saved rules with `line` at their end; Refused where the folder's rules.md
    says other (`_same_rules`), they hold it already, or it does not fit."""
    _same_rules(project)
    if any(kept.text_key(one) == kept.text_key(line) for one in (project.rules or "").splitlines()):
        raise kept.Refused("this project's rules hold this line already", 409)
    return kept.check_rules("\n".join(filter(None, [project.rules, line]))) or ""


def _preferences_with(session: Session, line: str) -> str:
    """Your preferences with `line` at their end; Refused where they hold it already or it does
    not fit."""
    held = kept.preferences(session)
    if any(kept.text_key(one) == kept.text_key(line) for one in (held or "").splitlines()):
        raise kept.Refused("the preferences hold this line already", 409)
    return kept.check_rules("\n".join(filter(None, [held, line])), "preferences") or ""


def add_to_rules(session: Session, project: Project, record: Memory) -> Memory:
    """The user's This project on a suggestion's card (`project` is the record's): its line into
    the project's rules - only the user's own sentence (`own_sentence`). Committed."""
    if record.tier != "preference" or record.status != "proposed":
        raise kept.Refused("this record is not a suggestion waiting for a decision", 409)
    if not own_sentence(record):
        raise kept.Refused(ONLY_OWN, 409)
    save_rules(project, _rules_with(project, record.text))
    kept._retire(record, "superseded", "user", "added")
    record.noted_by = {**(record.noted_by or {}), "kept_in": "project"}
    session.commit()
    return record


def _take_out(session: Session, project: Project, where: str, text: str) -> None:
    """Exactly the line `text` out of Your preferences ("all") - written only over what was read,
    so an edit of the user's meanwhile is never overwritten - or of the project's rules."""
    key = kept.text_key(text)
    if where == "project":
        _same_rules(project)
        lines = (project.rules or "").splitlines()
        at = next((n for n, one in enumerate(lines) if kept.text_key(one) == key), None)
        if at is None:
            raise kept.Refused("this project's rules no longer hold this line", 409)
        save_rules(project, "\n".join(lines[:at] + lines[at + 1 :]))
        return
    row = session.get(UserPreferences, 1)
    lines = (row.text if row is not None and row.text else "").splitlines()
    at = next((n for n, one in enumerate(lines) if kept.text_key(one) == key), None)
    if row is None or at is None:
        raise kept.Refused("your preferences no longer hold this line", 409)
    tidy = kept.check_rules("\n".join(lines[:at] + lines[at + 1 :]), "preferences")
    written = session.execute(
        update(UserPreferences)
        .where(UserPreferences.id == 1, UserPreferences.text == row.text)
        .values(text=tidy, changed_at=now())
    )
    if getattr(written, "rowcount", 0) != 1:
        raise kept.Refused("your preferences changed meanwhile: look at them again", 409)


def remove(session: Session, project: Project, record: Memory) -> Memory:
    """A kept line's Remove: exactly it out of where it is kept, its record set aside ("removed"),
    and the chat's line that added it marked undone. Not committed."""
    where = kept_in(record)
    if where is None:
        raise kept.Refused("this line is not kept: nothing to remove", 409)
    _take_out(session, project, where, record.text)
    kept._retire(record, "rejected", "user", "removed")
    record.noted_by = {**(record.noted_by or {}), "kept_in": None}
    told = session.get(Message, (record.noted_by or {}).get("line_id") or "")
    if told is not None and _added(told) and not told.content.endswith(UNDONE):
        told.content += UNDONE
    return record


def move(session: Session, project: Project, record: Memory, to: str) -> Memory:
    """A kept line's Move (`project` is the record's): out of where it is, into `to` - the user's
    click either way; into the rules only the user's own sentence. Each check is made before
    anything is written. Committed."""
    where = kept_in(record)
    if where is None or to not in SCOPES or to == where:
        raise kept.Refused("this line is not kept, or is there already", 409)
    if to == "project" and not own_sentence(record):
        raise kept.Refused(ONLY_OWN, 409)
    if to == "project":
        rules = _rules_with(project, record.text)
        _take_out(session, project, where, record.text)
        save_rules(project, rules)
    else:
        preferences = _preferences_with(session, record.text)
        _take_out(session, project, where, record.text)
        kept.change_preferences(session, preferences)
    record.decided_by, record.decided_at = "user", now()
    record.noted_by = {**(record.noted_by or {}), "kept_in": to}
    session.commit()
    return record


def _added(message: Message) -> bool:
    """Whether `message` is KOLONİ's "Added to your preferences" line."""
    return message.role == "koloni" and message.content.startswith(ADDED.format(line=""))


def _of_line(session: Session, message: Message) -> Memory:
    """The suggestion KOLONİ's chat line `message` tells of; Refused 404 where it tells of none."""
    record = session.scalar(
        select(Memory).where(func.json_extract(Memory.noted_by, "$.line_id") == message.id)
    )
    if message.role != "koloni" or record is None:
        raise kept.Refused("no line of your preferences was added by that", 404)
    return record


def undo(session: Session, message: Message) -> Memory:
    """Undo on KOLONİ's "Added to your preferences" line in the chat: the line `remove`d from
    wherever it is kept now, the chat's line marked undone, the record returned. Raises
    `kept.Refused` where `message` added no such line (404), it was undone already, it is no longer
    there, or the text changed meanwhile (409). Not committed."""
    record = _of_line(session, message)
    if not _added(message):
        raise kept.Refused("no line of your preferences was added by that", 404)
    if message.content.endswith(UNDONE):
        raise kept.Refused("it was undone already", 409)
    return remove(session, session.get_one(Project, record.project_id), record)


def keep_anyway(session: Session, message: Message) -> Memory:
    """Keep it anyway on KOLONİ's "Not kept, for this task only" line: the suggestion waits on its
    card again (`kept.restore`) - never added by itself - and the line says so. Committed."""
    record = _of_line(session, message)
    if (record.noted_by or {}).get("did") != "not_kept" or message.content.endswith(ON_A_CARD):
        raise kept.Refused("that line was not set aside, or is on a card already", 409)
    message.content += ON_A_CARD
    return kept.restore(session, record)
