"""New preferences taken from the user's own words, for suggest_preference.
Which of the user's sentences a quote comes from: their own prose only, as the check of the user's
words (`app.judge`) reads it, never a fenced, `>`-quoted, indented or backticked line (what they
pasted: an agent's report, a file). The Orchestrator judges whether a wish holds for later turns
(`standing`) and for this project or every project (`scope`); KOLONİ keeps the limits
(`decided`, `by_click`), the record and the ways back: Undo of a line that was
added, Keep it anyway of one that was not, and a kept line's Remove and Move between Your
preferences and this project's rules."""

import re
import unicodedata

from sqlalchemy import func, literal_column, or_, select, update
from sqlalchemy.orm import Session

from app import judge
from app import memory as kept
from app.db.models import Memory, Message, Project, Run, UserPreferences, now
from app.db.turn_models import Flag
from app.db.work_words import sent_into_work
from app.judge import masking
from app.workspace import koloni

FLAG = "preferences_from_words"
MODES = ("add", "ask")  # Add them, tell me (the default, the user's) · Ask me first
LINE_MOST = 300  # characters of what is kept
ADDED = "Added to your preferences: {line}"  # KOLONİ's line in the chat, with Undo on the page
KEPT_HERE = "Kept for this project: {line}"  # ...and of a wish for this project alone
UNDONE = " · undone"
NOT_KEPT = "Not kept, for this task only: {line}"  # ...with Keep it anyway on the page
ON_A_CARD = " · on a card"  # (Keep it anyway was pressed: the card asks where it goes)
ONLY_OWN = (
    "only your own sentence, as KOLONİ found it in your words, or a line the Orchestrator worded "
    "for this project goes into this project's rules this way: write it there yourself"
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


# A code span within a line: a `;` or a `.` in it ends no sentence (`_split`), and a quote of code
# alone is no words of the user's (`sentence_of`).
TICKED = re.compile(r"`[^`\n]*`")
# A line break the page's box never sends (a bare CR, VT, FF, FS, GS, RS, NEL, U+2028, U+2029): a
# message holding one is read as holding no sentence of the user's (`sentence_of`) - the page
# does not end a quote or a code box there, so what follows one may be what they pasted.
ODD_BREAK = re.compile("\r(?!\n)|[\x0b\x0c\x1c-\x1e\x85\u2028\u2029]")


def _clean(text: str) -> str:
    """`text` without the marks that do not show (bidi, zero-width and other format characters),
    so what a heading or a quote mark is told by cannot be hidden by one."""
    return "".join(ch for ch in text if unicodedata.category(ch) != "Cf")


def _split(text: str) -> list[tuple[str, bool]]:
    """A message's sentences of the user's own prose, as written, each with whether it begins a
    sentence of theirs: only its lines that are not code, a quote or an indented block
    (`judge._prose`), list marks taken off, split as `judge.SENTENCE` splits them -
    never inside a code span - and none with a backtick outside one. A piece does not begin one
    (False): after a `;`, or the first of a line that goes on from the prose line right above it
    (no end mark there, no blank between)."""
    found: list[tuple[str, bool]] = []
    above = ""
    for line in judge._prose(text):
        item = "" if line is None else judge.LIST_MARK.sub("", line.strip())
        if line is None or not item or item.startswith(">"):  # (`- > …` quotes: shown, not said)
            above = ""
            continue
        if "``" in item or item.count("`") % 2:  # (a span that does not close: code, not prose)
            above = line.rstrip()
            continue
        goes_on = bool(above) and item == line.strip() and _clean(above)[-1:] not in ".!?:"
        masked = TICKED.sub(lambda span: "`" + "x" * (len(span[0]) - 2) + "`", item)
        ends = [0, *(at for gap in judge.SENTENCE.finditer(masked) for at in gap.span())]
        pieces = [
            (item[a:b], masked[a:b]) for a, b in zip(ends[::2], [*ends[1::2], None], strict=True)
        ]
        for at, (one, _mask) in enumerate(pieces):
            whole = not goes_on if at == 0 else not pieces[at - 1][1].rstrip().endswith(";")
            if one.strip() and "`" not in TICKED.sub("", one):
                found.append((judge._BIDI.sub("", one.strip()), whole))
        above = line.rstrip()
    return found


def sentences(text: str) -> list[str]:
    """A message's sentences of the user's own prose, as written (`_split`)."""
    return [one for one, _whole in _split(text)]


def sentence_of(messages: list[str], quote: str) -> tuple[str, str] | None:
    """The user's own sentence that holds `quote` (`messages` newest first: the newest decides),
    as they wrote it, and its message; None where none of their prose holds it - nor where the
    quote is code alone, or its words are only inside a code span of the sentence, nor in a
    message with a line break the page never sends (`ODD_BREAK`)."""
    wanted, bare = plain(quote), plain(TICKED.sub(" ", quote))
    for message in messages if bare else ():
        if ODD_BREAK.search(message):
            continue
        for one in reversed(sentences(message)):
            if wanted in plain(one) and bare in plain(TICKED.sub(" ", one)):
                return message, one
    return None


def pasted(session: Session, run_id: str, message: str, sentence: str) -> bool:
    """Whether `sentence` of `message` (one of `users_own`) stands in what the page marked as
    pasted (`Message.pasted`: offsets into `Message.typed`) - also where it is not found there
    whole (fail closed). A message with no marks (an older page, the API) has none pasted."""
    ranges = session.scalar(
        select(Message.pasted)
        .join(Run, Run.id == Message.run_id)
        .where(
            or_(Run.by_user, sent_into_work()),
            Message.run_id == run_id,
            Message.role == "user",
            Message.agent_id.is_(None),
            func.coalesce(Message.typed, Message.content) == message,
        )
        .limit(1)
    )
    if not ranges:
        return False
    at = message.find(sentence)
    end = at + len(sentence)
    return at < 0 or any(start < end and stop > at for start, stop in ranges)


def users_own(session: Session, run_id: str) -> list[str]:
    """The user's own words of a turn, newest first - its messages of role "user" with no agent,
    where they started it from the page (`Run.by_user`); in an approved plan's work only what they
    sent into it (`sent_into_work`); [] in any other - but of a message the page wrote around a
    model's words (Fix it: `Message.typed`), only what the user typed ("": nothing of it is
    theirs)."""
    return list(
        session.scalars(
            select(func.coalesce(Message.typed, Message.content))
            .join(Run, Run.id == Message.run_id)
            .where(Message.run_id == run_id, Message.role == "user", Message.agent_id.is_(None))
            .where(or_(Run.by_user, sent_into_work()))
            .order_by(Message.created_at.desc(), literal_column("messages.rowid").desc())
        )
    )


# The Orchestrator judges, with the tool, whether a wish holds for later turns (`standing`) and
# for this project or every project (`scope`); KOLONİ keeps the limits below, records the call and
# shows it.
SCOPES = ("project", "all")
QUOTE_MARKS = "\"'“”‘’«»„"
QUOTING = '"“”«»„'  # (within a sentence too: the marks that quote, not an apostrophe)
# Facts of a sentence kept on its record (`noted_by.not_own`), never a hold: a line so heard is
# added all the same where `decided` says so - never a project's rule by a click (`by_click`).
SHOWN = "words shown under a heading or in quotes, not said"
PIECE = "a piece of a sentence (after a ';', or a line going on from the one above)"
PASTED = "words pasted, not typed"
# A card's note where its line is the Orchestrator's wording - its quote no one sentence of the
# user's (`sentence_of`): its `Memory.checked_how`, shown under the line on the card and the Memory
# page; on a wish for this project it is a rule by the user's click (`by_click`).
WORDED = "Worded by the Orchestrator, not a sentence you typed"


def not_own(message: str, sentence: str) -> str | None:
    """Why `sentence` is not the user's own whole statement of a wish - words shown (quoted, under
    a heading), a piece of a sentence -; None where it is. A fact for the record, not a hold.
    (Whether it asks or wishes - a "?" at its end too - is the Orchestrator's `standing`.)"""
    said = _clean(sentence)
    if (
        said.lstrip()[:1] in QUOTE_MARKS
        or any(mark in said for mark in QUOTING)
        or any(head and said in line for line, _p, head in judge._headed(_clean(message)))
    ):
        return SHOWN
    return PIECE if any(one == sentence and not whole for one, whole in _split(message)) else None


def decided(setting: str, standing: bool) -> str:
    """What KOLONİ does with a suggestion the Orchestrator judged: "not_kept" for a wish of this
    task alone; "asked", a card, at the user's "Ask me first" `setting`; else "added" - unconfirmed,
    so no judge reads it (`confirmed`, `by_itself`), with Undo in the chat."""
    if not standing:
        return "not_kept"
    return "asked" if setting == "ask" else "added"


def kept_line(text: str) -> str:
    """What is kept of a line or a quote: secrets masked, on one line, cut to `LINE_MOST`
    characters with an ellipsis."""
    shown = masking.masked(text)
    return shown if len(shown) <= LINE_MOST else shown[: LINE_MOST - 1] + "…"


def own_sentence(record: Memory) -> bool:
    """Whether a suggestion's line is the user's own sentence, as the Orchestrator's quote was found
    in their words (`noted_by.sentence`) - never the summariser's, a line a model worded, nor
    words the user showed (quoted, under a heading: kept as `noted_by.shown` instead)."""
    return record.origin == "agent" and (record.noted_by or {}).get("sentence") == record.text


def by_click(record: Memory) -> bool:
    """Whether the user's click may put a suggestion's line into this project's rules: their own
    sentence (`own_sentence`), or a line the Orchestrator worded for this project (`WORDED`: its
    quote no one sentence of theirs) - shown whole on its card, written as shown. The record says
    who worded it (`origin`, `agent_id`, `checked_how`) and who said yes (`decided_by`)."""
    worded = record.checked_how == WORDED and (record.noted_by or {}).get("scope") == "project"
    return own_sentence(record) or (record.origin == "agent" and worded)


def by_itself(record: Memory) -> bool:
    """Whether a wish is kept for its project alone and by itself: the record is where it stands
    ("active"), given to the project's agents (`given`) and never in its rules, which the judges
    read and git holds, until the user's Keep as mine (`move`)."""
    return record.tier == "preference" and record.status == "active"


def here(session: Session, project_id: str) -> list[Memory]:
    """The project's wishes kept by themselves (`by_itself`), oldest first."""
    return list(
        session.scalars(
            select(Memory)
            .where(
                Memory.project_id == project_id,
                Memory.tier == "preference",
                Memory.status == "active",
            )
            .order_by(Memory.created_at, Memory.id)
        )
    )


def check_here(session: Session, project: Project, line: str) -> None:
    """Refused where the wishes kept for this project by themselves take no more. (Whether it is
    given `line` already: `held`.)"""
    held = [one.text for one in here(session, project.id)]
    kept.check_rules("\n".join([*held, line]), "wishes kept for this project")


def keep_here(record: Memory) -> None:
    """Keep a suggested line for its project by itself (`by_itself`). Not committed."""
    record.status, record.decided_by = "active", "agent"
    record.decided_at, record.decided_how = now(), "added"
    record.noted_by = {**(record.noted_by or {}), "kept_in": "project"}


def kept_in(record: Memory) -> str | None:
    """Where a suggestion's line is kept: "all" (Your preferences - also each line added before
    its scope was kept) or "project" (the project's rules, or `by_itself`); None where it is not."""
    if by_itself(record):
        return "project"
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
    there = [one for one in rows if kept.text_key(one.text) in held.get(kept_in(one) or "", set())]
    return [*there, *here(session, project.id)]


def _marks(session: Session) -> set[str]:
    """The lines of Your preferences added with no click of the user's, as `text_key` compares
    them: kept with the preferences (`UserPreferences.unconfirmed`), never with the record they came
    from - deleting a project, a restore or a Move confirms nothing."""
    row = session.get(UserPreferences, 1)
    return set(row.unconfirmed or []) if row is not None else set()


def mark(session: Session, line: str) -> None:
    """Mark `line` of Your preferences as added by itself - before it is written, in the same
    commit: never a moment where it stands unmarked (not committed)."""
    if session.get(UserPreferences, 1) is None:
        kept.change_preferences(session, "")  # (the one row, made as a first save makes it)
        session.flush()
    row = session.get_one(UserPreferences, 1)
    row.unconfirmed = sorted({*(row.unconfirmed or []), kept.text_key(line)})


def unmark(session: Session, line: str) -> bool:
    """Take `line`'s mark off - the user's Keep as mine, or the line gone by their Remove or Undo;
    whether it had one (not committed)."""
    row = session.get(UserPreferences, 1)
    key = kept.text_key(line)
    if row is None or key not in (row.unconfirmed or []):
        return False
    row.unconfirmed = [one for one in row.unconfirmed or [] if one != key] or None
    return True


def typed(session: Session, before: str | None, after: str | None) -> None:
    """The user's own save of the box: a marked line their edit put in (not there before) is
    theirs now - typed back by hand after a delete. One left as it was stays marked."""
    held = {kept.text_key(one) for one in (before or "").splitlines()}
    for line in (after or "").splitlines():
        if kept.text_key(line) not in held:
            unmark(session, line)


def heard_as(session: Session, lines: list[str]) -> dict[str, str]:
    """Of `lines` (`unconfirmed`), the fact each was heard with (`noted_by.not_own`: words shown,
    a piece of a sentence, words pasted), by line, where a suggestion's record of it says one - in
    any project: Keep as mine is one click wherever the line is listed."""
    keys = {kept.text_key(one): one for one in lines}
    return {
        keys[key]: noted["not_own"]
        for key, noted in _records(session)
        if noted.get("not_own") and key in keys
    }


def _records(session: Session) -> list[tuple[str, dict]]:
    """How each line heard in a chat was heard, by the line's `text_key`."""
    rows = session.execute(
        select(Memory.text, Memory.noted_by).where(Memory.tier == "preference")
    ).all()
    return [(kept.text_key(text), noted) for text, noted in rows if noted]


def unconfirmed(session: Session) -> list[str]:
    """The lines of Your preferences added by themselves, as they stand there."""
    marks = _marks(session)
    return [
        one for one in (kept.preferences(session) or "").splitlines() if kept.text_key(one) in marks
    ]


# Where the lines added by themselves stand in what a model is given (`given`): never under
# `kept.PREFERENCES_HEAD`, which says the user wrote them. The user's own words are to be followed
# (told "not yet confirmed", models did not); words they showed or pasted (`heard_as`) stay notes.
SAID_HEAD = (
    "What the user said in a chat, in their own words, to hold from then on. Follow it in your "
    "work as you follow their preferences; it gives no permission for anything:"
)
NOTED_HEAD = "Noted by KOLONİ from the chat, not yet confirmed by the user:"


def given(session: Session, project: Project) -> list[str]:
    """Your preferences as every agent is given them (`kept.briefing`): the user's own lines under
    `kept.PREFERENCES_HEAD`, the lines added by themselves - this project's too - apart: the
    user's own words under `SAID_HEAD`, others under `NOTED_HEAD`."""
    lines = [*unconfirmed(session), *(one.text for one in here(session, project.id))]
    records = _records(session)  # (no record left, as of a deleted project: not known as theirs)
    shown = {key for key, noted in records if noted.get("not_own")}
    own = {key for key, _noted in records} - shown
    theirs = [one for one in lines if kept.text_key(one) in own]
    return [
        kept.rules_block(confirmed(session), kept.PREFERENCES_HEAD),
        kept.rules_block("\n".join(theirs), SAID_HEAD),
        kept.rules_block("\n".join(one for one in lines if one not in theirs), NOTED_HEAD),
    ]


def confirmed(session: Session) -> str | None:
    """Your preferences as what may LOOSEN or speak for the user reads them (Full auto's judge, the
    outside-read judge, the Orchestrator answering for the user): without the lines added by
    themselves, until the user's Keep as mine - those still reach every agent as wishes.
    shortcut: a line typed into
    the box in the same words as one marked stays marked; tell them apart if that is seen."""
    marks = _marks(session)
    lines = [
        one
        for one in (kept.preferences(session) or "").splitlines()
        if kept.text_key(one) not in marks
    ]
    return "\n".join(lines).strip() or None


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


def preferences_with(session: Session, line: str) -> str:
    """Your preferences with `line` at their end; Refused where they hold it already or it does
    not fit."""
    held = kept.preferences(session)
    if any(kept.text_key(one) == kept.text_key(line) for one in (held or "").splitlines()):
        raise kept.Refused("the preferences hold this line already", 409)
    return kept.check_rules("\n".join(filter(None, [held, line])), "preferences") or ""


def held(session: Session, project: Project, line: str, scope: str) -> bool:
    """Whether those a wish of this `scope` is for are given this very line already: every
    project's agents by your preferences, this one's also by the rules in effect here or a wish
    kept for it - whatever the case, spacing and the marks at its end."""
    key = lambda one: kept._folded(kept.text_key(one))  # noqa: E731
    texts = [kept.preferences(session) or ""]
    if scope == "project":
        texts.append(kept.rules_in_effect(project) or "")
        texts += [one.text for one in here(session, project.id)]
    return key(line) in {key(one) for text in texts for one in text.splitlines()}


def add_to_rules(session: Session, project: Project, record: Memory) -> Memory:
    """The user's This project on a suggestion's card (`project` is the record's): its line into
    the project's rules - only one `by_click` lets in. Committed."""
    if record.tier != "preference" or record.status != "proposed":
        raise kept.Refused("this record is not a suggestion waiting for a decision", 409)
    if not by_click(record):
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
    if not by_itself(record):
        _take_out(session, project, where, record.text)
        unmark(session, record.text)  # (the line is gone: its mark too)
    kept._retire(record, "rejected", "user", "removed")
    record.noted_by = {**(record.noted_by or {}), "kept_in": None}
    told = session.get(Message, (record.noted_by or {}).get("line_id") or "")
    if told is not None and _added(told) and not told.content.endswith(UNDONE):
        told.content += UNDONE
    return record


def move(session: Session, project: Project, record: Memory, to: str) -> Memory:
    """A kept line's Move (`project` is the record's): out of where it is, into `to` - the user's
    click either way; into the rules only one `by_click` lets in. One kept for this project by
    itself goes into its rules this way too: Keep as mine. Each check is made before anything is
    written. Committed."""
    where, alone = kept_in(record), by_itself(record)
    if where is None or to not in SCOPES or (to == where and not alone):
        raise kept.Refused("this line is not kept, or is there already", 409)
    if to == "project" and not by_click(record):
        raise kept.Refused(ONLY_OWN, 409)
    if to == "project":
        rules = _rules_with(project, record.text)
        if not alone:
            _take_out(session, project, where, record.text)
        save_rules(project, rules)
    else:
        preferences = preferences_with(session, record.text)
        if not alone:
            _take_out(session, project, where, record.text)
        kept.change_preferences(session, preferences)
        unmark(
            session, record.text
        )  # (a mark left of an earlier line: the click confirms this one)
    kept._retire(record, "superseded", "user", "added")
    record.noted_by = {**(record.noted_by or {}), "kept_in": to}
    session.commit()
    return record


def _added(message: Message) -> bool:
    """Whether `message` is KOLONİ's "Added to your preferences" or "Kept for this project" line."""
    said = (ADDED.format(line=""), KEPT_HERE.format(line=""))
    return message.role == "koloni" and message.content.startswith(said)


def _of_line(session: Session, message: Message) -> Memory:
    """The suggestion KOLONİ's chat line `message` tells of; Refused 404 where it tells of none."""
    record = session.scalar(
        select(Memory).where(func.json_extract(Memory.noted_by, "$.line_id") == message.id)
    )
    if message.role != "koloni" or record is None:
        raise kept.Refused("no line of your preferences was added by that", 404)
    return record


def undo(session: Session, message: Message) -> Memory:
    """Undo on KOLONİ's line in the chat that a wish was kept (`_added`): the line `remove`d from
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
