"""What became of an agent's findings, in the Orchestrator's word (`mark_findings`): kept on each
finding of the look that found it (`ChannelMessage.findings`: "became", "by", "why"). Its word and
no more: nothing here checks it, asks for it or decides by it."""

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
NUMBERED = "\n\nWhat it found, in its words, by number:\n{lines}"
SAY_IT = (
    "\nOnce you know what became of each, say it with mark_findings (name: {name}): mended, and by "
    "whom, or left, and why."
)
EACH = 'findings: each {"number": n, "became": "mended" or "left"}'


def on_record(session: Session, agent_id: str) -> list[dict]:
    """What an agent's newest look found, as found: what became of it was said of that look."""
    findings = session.get_one(Agent, agent_id).findings or []
    return [
        {key: one[key] for key in one if key not in ("became", "by", "why")} for one in findings
    ]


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


def numbered(session: Session, cid: str, agent_id: str, marks: bool) -> str:
    """An agent's newest look for the one that opened it, from the record: its report's words may
    not name them (Claude Code run natively hands them in apart). Each by its number, its words
    quoted, for whom it is and whether it must change; `marks`: mark_findings is that one's."""
    name = session.get_one(Agent, agent_id).name
    looks = _named(_looks(session, cid), name)
    newest = max(i for i, row in enumerate(looks) if row.from_agent_id == agent_id)
    first = sum(len(row.findings or ()) for row in looks[:newest]) + 1
    lines = [
        f"{n}. {quoted(one['what'])} - {one['kind']}, for {one['role'] or 'no role named'}, "
        + ("must change" if one.get("blocking", True) else "a suggestion")
        for n, one in enumerate(looks[newest].findings or (), first)
    ]
    said = NUMBERED.format(lines="\n".join(lines))
    return said + (SAY_IT.format(name=title_of(name)) if marks else "")


def framed(said: str, what: str, name: str) -> str:
    """An agent's report as data, KOLONİ's own sentence about its findings (`SAY_IT`) after it.
    shortcut: found by its words: a report that holds that very sentence has it moved out too, and
    nothing else of it; keep it apart on the message if that sentence ever does more than ask."""
    before, own, after = said.rpartition(SAY_IT.format(name=name))
    return web.framed(before + after, what) + own


def _by(said: object, agents: list[Agent]) -> str:
    """Who mended it, as the chat's record names them: an agent, by its name or else its role; the
    Orchestrator itself where nobody is said."""
    name = " ".join(said.split()) if isinstance(said, str) else ""
    asked = name.casefold().removeprefix("the ")
    if not asked or asked == ORCHESTRATOR.casefold():
        return ORCHESTRATOR
    for named in (lambda one: one.name, lambda one: title_of(one.role_name)):
        if found := next((one for one in agents if named(one).casefold() == asked), None):
            return found.name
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
        marks[n] = {
            "became": one["became"],
            "by": _by(one.get("by"), agents) if mended else None,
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
