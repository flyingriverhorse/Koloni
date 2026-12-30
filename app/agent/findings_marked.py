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
from app.toolbox.tools import ToolError

BECAME = ("mended", "left")
NUMBERED = "\n\nWhat it found, in its words, by number:\n{lines}"
SAY_IT = (
    "\nOnce you know what became of each, say it with mark_findings (name: {name}): mended, and by "
    "whom, or left, and why."
)
EACH = 'findings: each {"number": n, "became": "mended" or "left"}'


def _looks(session: Session, agent: Agent) -> list[ChannelMessage]:
    """The reports and replies that say what an agent found, the oldest first - those of the one it
    goes on from too. Their findings are numbered on from look to look: a number is never two of
    them."""
    ids, one = [agent.id], agent
    while one.continues_id and (before := session.get(Agent, one.continues_id)):
        ids.append(before.id)
        one = before
    rows = session.scalars(
        select(ChannelMessage)
        .where(ChannelMessage.from_agent_id.in_(ids))
        .order_by(ChannelMessage.created_at, literal_column("channel_messages.rowid"))
    )
    return [row for row in rows if row.findings]


def numbered(session: Session, agent_id: str, marks: bool) -> str:
    """An agent's newest look for the one that opened it, from the record: its report's words may
    not name them (Claude Code run natively hands them in apart). Each by its number, its words
    quoted, for whom it is and whether it must change; `marks`: mark_findings is that one's."""
    agent = session.get_one(Agent, agent_id)
    looks = [row.findings or [] for row in _looks(session, agent)]
    first = sum(map(len, looks[:-1])) + 1
    lines = [
        f"{n}. {quoted(one['what'])} - {one['kind']}, for {one['role'] or 'no role named'}, "
        + ("must change" if one.get("blocking", True) else "a suggestion")
        for n, one in enumerate(looks[-1], first)
    ]
    said = NUMBERED.format(lines="\n".join(lines))
    return said + (SAY_IT.format(name=agent.name) if marks else "")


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


def _finder(
    session: Session, said: object, agents: list[Agent]
) -> tuple[Agent, list[ChannelMessage]]:
    """The newest agent of that name that found something, and its looks. (An agent's name may be
    another's in a later answer.)"""
    name = " ".join(said.split()) if isinstance(said, str) else ""
    finders: dict[str, tuple[Agent, list[ChannelMessage]]] = {}
    for one in agents:
        if one.findings is None or one.name.casefold() in finders:
            continue
        if looks := _looks(session, one):
            finders[one.name.casefold()] = one, looks
    if name.casefold() not in finders:
        those = ", ".join(one.name for one, _ in finders.values()) or "none"
        raise ToolError(
            f"name: no agent of this chat named {quoted(name[:60])} found anything. Those that "
            f"did: {those}"
        )
    return finders[name.casefold()]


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
    agent, looks = _finder(session, args.get("name"), agents)
    places = [(row, at) for row in looks for at in range(len(row.findings or ()))]
    marks = _marks(args.get("findings"), agent.name, len(places), agents, line)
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
    return f"The user sees it beside what {agent.name} found - {told}.", [*changed.values()], newest
