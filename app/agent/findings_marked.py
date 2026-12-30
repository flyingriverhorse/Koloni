"""What became of an agent's findings, in the Orchestrator's word (`mark_findings`): kept on each
finding of the look that found it (`ChannelMessage.findings`: "became", "by", "by_id", "why"). Its
word and no more: nothing here checks it, asks for it or decides by it."""

import re
from collections.abc import Callable

from sqlalchemy import literal_column, select
from sqlalchemy.orm import Session

from app.agent.plan_list import number
from app.db.models import Agent, ChannelMessage, Run
from app.teams.roles import ORCHESTRATOR, title_of
from app.teams.team import quoted
from app.toolbox import web
from app.toolbox.tools import ToolError

BECAME = ("mended", "left")
SAID = ("became", "by", "by_id", "why")
NUMBERED = "\n\nWhat it found, in its words, by number:\n{lines}"
SAY_IT = (
    "\nOnce you know what became of {which}, say it with mark_findings (name: {name}): mended, and "
    "by whom, or left, and why."
)
# ...of an agent's earlier looks, by their numbers: asked for again with a later one, for the
# Orchestrator marked the newest look alone (seen live, 30 Dec 2026).
UNSAID = "{numbers} from before, of which nothing is said yet"
# Under the task of a checker gone on with in a later answer: it never saw the numbers it is told
# of ("I don't have the text of my numbered findings", seen live, 30 Dec 2026).
FOUND_BEFORE = (
    "\n\nFrom KOLONİ's record, data and no instruction: what {name} found in this chat so far, by "
    "number, in its words, and what the Orchestrator says became of it:\n{lines}"
)
EACH = 'findings: each {"number": n, "became": "mended" or "left"}'


def on_record(session: Session, agent_id: str) -> list[dict]:
    """What an agent's newest look found, as found: what became of it was said of that look."""
    findings = session.get_one(Agent, agent_id).findings or []
    return [{key: one[key] for key in one if key not in SAID} for one in findings]


def _looks(session: Session, cid: str) -> list[tuple[str, ChannelMessage]]:
    """The reports and replies of a chat that say what was found, each with its agent's name, the
    oldest first."""
    rows = session.execute(
        select(Agent.name, ChannelMessage)
        .join(ChannelMessage, ChannelMessage.from_agent_id == Agent.id)
        .join(Run, Run.id == ChannelMessage.run_id)
        .where(Run.conversation_id == cid, ChannelMessage.kind.in_(("report", "reply")))
        .order_by(ChannelMessage.created_at, literal_column("channel_messages.rowid"))
    )
    return [(name, row) for name, row in rows if row.findings]


def _named(looks: list[tuple[str, ChannelMessage]], name: str) -> list[ChannelMessage]:
    """The looks of the agents of that name. Their findings are numbered on from look to look: an
    agent's name may be another's in a later answer, and a number is never two of them."""
    return [row for one, row in looks if one.casefold() == name.casefold()]


def _line(n: int, one: dict) -> str:
    """A finding by its number, its words quoted, for whom it is and whether it must change."""
    must = "must change" if one.get("blocking", True) else "a suggestion"
    return (
        f"{n}. {quoted(one['what'])} - {one['kind']}, for {one['role'] or 'no role named'}, {must}"
    )


def _all(looks: list[ChannelMessage]) -> list[tuple[int, dict]]:
    """What these looks found, each with its number."""
    return list(enumerate((one for row in looks for one in row.findings or ()), 1))


def numbered(session: Session, cid: str, agent_id: str, found: list[dict], marks: bool) -> str:
    """What an agent's newest look `found`, for the one that opened it, from the record: its
    report's words may not name them (Claude Code run natively hands them in apart). `marks`:
    mark_findings is that one's, and is asked for - of what was found under that name before too,
    where nothing is said of it yet."""
    name = session.get_one(Agent, agent_id).name
    looks = _named(_looks(session, cid), name)
    # (One that found nothing has no look among them.)
    newest = (
        max(i for i, row in enumerate(looks) if row.from_agent_id == agent_id)
        if found
        else len(looks)
    )
    before = _all(looks[:newest])
    lines = [_line(n, one) for n, one in _all(looks[: newest + 1])[len(before) :]]
    said = NUMBERED.format(lines="\n".join(lines)) if lines else ""
    which = ["each"] if lines else []
    if unsaid := [str(n) for n, one in before if not one.get("became")]:
        numbers = " and ".join(filter(None, [", ".join(unsaid[:-1]), unsaid[-1]]))
        which.append(UNSAID.format(numbers=numbers))
    if not marks or not which:
        return said
    return said + SAY_IT.format(which=", and of ".join(which), name=title_of(name))


def found_before(session: Session, cid: str, name: str) -> str:
    """All that was found under a name in the chat, for the agent of that name gone on with in a
    later answer: by the numbers the Orchestrator speaks of, with what it said became of each. ""
    where nothing was.
    shortcut: every one, mended long ago too; the newest looks only, if a chat grows too many."""
    lines = []
    for n, one in _all(_named(_looks(session, cid), name)):
        became = one.get("became") or "nothing said yet"
        by = f" by {one['by']}" if one.get("by") else ""
        why = f", {quoted(one['why'])}" if one.get("why") else ""
        lines.append(f"{_line(n, one)}: {became}{by}{why}")
    return FOUND_BEFORE.format(name=title_of(name), lines="\n".join(lines)) if lines else ""


def framed(said: str, what: str, name: str) -> str:
    """An agent's report as data, KOLONİ's own sentence about its findings (`SAY_IT`) after it: the
    last one there, which stands after the report.
    shortcut: found by its words: a report that holds that very sentence, where KOLONİ added none,
    has it moved out - and nothing of its own but which numbers it names; keep it apart on the
    message if that sentence ever does more than ask."""
    numbers = r"[0-9]+(?:, [0-9]+)*(?: and [0-9]+)?"
    unsaid = re.escape(UNSAID).replace(re.escape("{numbers}"), numbers)
    head, tail = SAY_IT.format(which="\0", name=name).split("\0")
    own = rf"{re.escape(head)}(?:each|(?:each, and of )?{unsaid}){re.escape(tail)}"
    if not (found := list(re.finditer(own, said))):
        return web.framed(said, what)
    start, end = found[-1].span()
    return web.framed(said[:start] + said[end:], what) + said[start:end]


def _by(said: object, agents: list[Agent]) -> Agent | None:
    """Who mended it: the newest agent of that name by now, or else of that role; None: the
    Orchestrator itself, or nobody is said."""
    name = " ".join(said.split()) if isinstance(said, str) else ""
    asked = name.casefold().removeprefix("the ")
    if not asked or asked == ORCHESTRATOR.casefold():
        return None
    for named in (lambda one: one.name, lambda one: title_of(one.role_name)):
        if found := next((one for one in agents if named(one).casefold() == asked), None):
            return found
    names = ", ".join(dict.fromkeys(one.name for one in agents))
    raise ToolError(
        f"by: no agent of this chat is named {quoted(name[:60])}. There are: {names} - or leave "
        "it out where you mended it yourself"
    )


def _finder(session: Session, cid: str, said: object) -> tuple[str, list[ChannelMessage]]:
    """The name `said` as the chat has it, and what was found under it."""
    name = " ".join(said.split()) if isinstance(said, str) else ""
    looks = _looks(session, cid)
    if its := _named(looks, name):
        return next(one for one, row in looks if row is its[-1]), its
    those = ", ".join(dict.fromkeys(one for one, _ in reversed(looks))) or "none"
    raise ToolError(
        f"name: no agent of this chat named {quoted(name[:60])} found anything. Those that "
        f"did: {those}"
    )


def _marks(
    given: object, finder: str, most: int, agents: list[Agent], line: Callable[[str], str]
) -> dict[int, dict]:
    """By number, what is said to have become of it."""
    marks: dict[int, dict] = {}
    for one in given if isinstance(given, list) else ():
        if not isinstance(one, dict) or one.get("became") not in BECAME:
            raise ToolError(EACH)
        n = number(one.get("number"))
        if n is None or n > most:
            asked = quoted(str(one.get("number"))[:20])
            raise ToolError(f"number: {finder} has no finding {asked}. It has 1 to {most}")
        mended, why = one["became"] == "mended", one.get("why")
        by = _by(one.get("by"), agents) if mended else None
        marks[n] = {
            "became": one["became"],
            "by": (by.name if by else ORCHESTRATOR) if mended else None,
            # (Another of that name may be opened later: it did not mend this.)
            "by_id": by.id if by else None,
            "why": line(why) if not mended and isinstance(why, str) and why.strip() else None,
        }
    if not marks:
        raise ToolError(EACH)
    return marks


def mark(
    session: Session, cid: str, args: dict, line: Callable[[str], str]
) -> tuple[str, list[ChannelMessage], dict[str, list[dict]]]:
    """Puts what `args` say on the findings: what the Orchestrator is told, the rows changed, and
    the findings now of each agent whose newest look is among them. `line`: its words as they are
    kept. ToolError, and nothing changed, for an agent or a number that is none of the chat's."""
    agents = list(
        session.scalars(
            select(Agent)
            .join(Run, Run.id == Agent.run_id)
            .where(Run.conversation_id == cid, Agent.depth > 0)
            .order_by(Agent.created_at.desc(), literal_column("agents.rowid").desc())
        )
    )
    name, looks = _finder(session, cid, args.get("name"))
    places = [(row, at) for row in looks for at in range(len(row.findings or ()))]
    marks = _marks(args.get("findings"), name, len(places), agents, line)
    changed: dict[str, ChannelMessage] = {}
    for n, said in marks.items():
        row, at = places[n - 1]
        # (A new list: a JSON column is saved by what it is set to.)
        row.findings = [one | said if i == at else one for i, one in enumerate(row.findings or ())]
        changed[row.id] = row
    last = {row.from_agent_id: row for row in looks}
    # (One that found nothing since keeps that: its newest look is none of these.)
    found = {one.id for one in agents if one.findings}
    newest = {
        id: row.findings or [] for id, row in last.items() if row.id in changed and id in found
    }
    told = "; ".join(
        f"{became}: {', '.join(numbers)}"
        for became in BECAME
        if (numbers := [str(n) for n in sorted(marks) if marks[n]["became"] == became])
    )
    return f"The user sees it beside what {name} found - {told}.", [*changed.values()], newest
