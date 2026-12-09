"""Candidates a message asks for: the user's `/candidates` or `/evolve` on the app's own page sends
the message with a wish (`CandidatesWish`), never read from its text. The turn's own Run holds it,
as an entry of `Run.teams` (`entry`): no team and no row of the chat's. In that turn alone the
Orchestrator opens the candidates - the role, how many (the user's number kept) and the models its
own choice - with spawn_agent's `ways`; KOLONİ then builds the one step they run by (`graph_of`),
kept on the entry (`graph`) with the step's run (`live`), and the chat's rows give it alone in that
turn (`row_of`). Everything here is pure but `save` and `interrupted`, which write the Run."""

import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Conversation, ConversationTeam, Role, Run, Team
from app.shapes.schemas import ChatTeamOut, RecipeGraph
from app.shapes.schemas_at_work import CandidatesWish
from app.teams import recipe_run

# The entry's team: none of the user's (a team's id is 32 hex characters: never this).
CANDIDATES_TEAM = "koloni-candidates"
TEAM_NAME = "Candidates"
# What the canvas, the line over the box and Ready for you call it, by the wish.
NAMES = {"candidates": TEAM_NAME, "evolve": "Evolve"}
EVOLVE_TARGET = 80
STEP = "try"

# Refused at send, before anything is written (the field fans out agent runs).
NEEDS_A_FOLDER = "Candidates need a project folder: each works in a copy of it"
NOT_NOW = "Candidates start a turn of their own: send it without Send now"
ABOVE_SETTINGS = "You asked for {n}: Settings › Limits and money allows {most} - change it there"
NO_SPAWN = "Candidates need an Orchestrator that opens agents: this chat's has no spawn_agent"
# A chat whose teams are run by their leads: a team's candidates are its lead's to open (not yet).
LEADS_NOT_YET = (
    "Candidates are not yet for a chat whose teams are run by their leads ({teams}): each lead "
    "will open its own team's - that comes next. Send it as a plain message, or turn the leads off"
)
TURNED_PLAIN = (
    "This chat's teams are run by their leads now: the message runs as a plain one - candidates "
    "there are a lead's to open, which is not here yet."
)
WAYS_LEAD = (
    "this chat's teams are run by their leads: their roles' candidates are a lead's to open, which "
    "is not here yet - give the task to the lead without ways, and tell the user so"
)

# What the Orchestrator is told, and why its `ways` is refused.
WAYS_PROPERTY = {
    "type": "integer",
    "minimum": 2,
    "maximum": 5,
    "description": (
        "Only in this turn, whose message asked for candidates: how many agents of this role "
        "each do the whole task their own way, in a copy of their own. Give it on one call: "
        "KOLONİ opens the others beside it, and the best one's work goes on"
    ),
}
WISH_TOLD = (
    "the user asked for candidates in this message ({how}): pick the role the task needs and "
    "open it once with spawn_agent and ways{count}; you may look first. KOLONİ opens the others "
    "beside it, each in a copy of its own, and the best one's work goes on. Say in your first "
    "words how many of which role you open"
)
EVOLVE_HOW = "/evolve: round after round, up to {rounds} rounds, until one scores {target}"
WAYS_NOT_HERE = (
    "ways is the Orchestrator's, and only in a turn whose message asked for candidates (the "
    "user's /candidates or /evolve): open one agent without it"
)
WAYS_TWICE = "Candidates are open in this turn already: open {role} with spawn_agent, without ways"
WAYS_BOUNDS = "ways is 2 to {most} (Settings › Limits and money)"
WAYS_WRONG = "these candidates cannot run: {why} - give ways with a role that can"
WAYS_OFF = (
    "the {role} role is off: candidates are only of a role that is on - the user turns it on on "
    "the Agents page"
)
WAYS_NO_TEAM = (
    "the {role} role is in none of this chat's teams ({teams}): candidates are of a role one of "
    "them holds - give ways with one of theirs"
)
USERS_NUMBER = "The user asked for {n}: {n} are opened. "
SETTINGS_NOW = "Settings › Limits and money allows {n} now: {n} are opened. "
# The step not opened when the turn would end (`_not_run`): what to open.
OPEN_WITH_WAYS = "the role the task needs, with ways (the user asked for candidates),"
NO_PICK_HERE = "this message is the user's Candidates: open the role with spawn_agent and ways"


def led(session: Session, conversation: Conversation | None) -> list[str]:
    """The chat's teams run by their leads, by name, as the runner reads them (`_own_rows`: two
    teams or more, the team's lead on and there); none in a chat with no teams."""
    if conversation is None or conversation.teams_mode == "none" or len(conversation.teams) < 2:
        return []
    teams = [session.get(Team, row.team_id) for row in conversation.teams]
    return [
        team.name
        for team in teams
        if team and team.lead_on and session.get(Role, team.lead_role_id or "") is not None
    ]


def entry(run_id: str, wish: CandidatesWish) -> dict:
    """The entry a wish message's Run holds before its step is opened: shown waiting (not drawn)."""
    return {
        "team_id": CANDIDATES_TEAM,
        "recipe_id": None,
        "no_recipe": False,
        "picked_by": "user",
        "why": None,
        "state": {
            "run_id": run_id,
            "team": NAMES[wish.kind],
            "recipe": "",
            "status": recipe_run.WAITING,
        },
        "wish": wish.model_dump(),
    }


def without(run: Run) -> list[dict]:
    """The Run's entries but its Candidates one (a wish turned plain holds none)."""
    return [one for one in run.teams or [] if one["team_id"] != CANDIDATES_TEAM]


def wish_of(run: Run | None) -> dict | None:
    """The Run's Candidates entry; None: its message asked for none."""
    return next(
        (one for one in (run.teams if run else None) or [] if one["team_id"] == CANDIDATES_TEAM),
        None,
    )


def graph_of(role: str, most: int, kind: str, rounds: int) -> RecipeGraph:
    """The one step the candidates run by: "Try it N ways"; Evolve: "Evolve it", a loop to itself
    of `rounds - 1` back (rounds in all) and a target of `EVOLVE_TARGET`."""
    evolve = kind == "evolve"
    return RecipeGraph.model_validate(
        {
            "steps": [
                {
                    "id": STEP,
                    "name": "Evolve it" if evolve else f"Try it {most} ways",
                    "who": {"candidates": role, "most": most}
                    | ({"target": EVOLVE_TARGET} if evolve else {}),
                }
            ],
            "ends": [{"id": "end", "then": "in"}],
            "arrows": [{"from": "start", "to": STEP}, {"from": STEP, "to": "end"}],
            "loops": [{"from": STEP, "to": STEP, "rounds": rounds - 1}] if evolve else [],
        }
    )


def recipe_of(session: Session, row: ConversationTeam) -> tuple[str, RecipeGraph] | None:
    """What the Candidates row runs by: its step, once the Orchestrator opened it (`ways`); None
    before. Its name is the wish's."""
    one = wish_of(session.get(Run, row.id))
    if one is None or not one.get("graph"):
        return None
    return NAMES[one["wish"]["kind"]], RecipeGraph.model_validate(one["graph"])


def row_of(session: Session, cid: str, run_id: str) -> tuple[ConversationTeam, Team] | None:
    """The Candidates row of the turn `run_id` and its team, made for the runner to read and move
    on - never added to a session: none is a row of the chat's, nor a team of the user's. Its
    `id` is the turn's; its state the step's run where it began, else the entry's waiting one.
    None: the turn's message asked for no candidates."""
    one = wish_of(session.get(Run, run_id))
    if one is None:
        return None
    row = ConversationTeam(
        id=run_id,
        conversation_id=cid,
        team_id=CANDIDATES_TEAM,
        recipe_id=None,
        no_recipe=False,
        picked_by="user",
        why=None,
        position=0,
        state=json.loads(json.dumps(one.get("live") or one["state"])),
    )
    team = Team(
        id=CANDIDATES_TEAM,
        name=NAMES[one["wish"]["kind"]],
        lead_role_id=None,
        lead_on=False,
        lead_may_pick=False,
        default_recipe_id=None,
    )
    return row, team


def _write(run: Run, changed: dict) -> None:
    """The Run's Candidates entry with `changed` on it (a new list: a JSON column sees no change
    made in place)."""
    run.teams = [
        {**one, **changed} if one["team_id"] == CANDIDATES_TEAM else one for one in run.teams or []
    ]


def keep_graph(session: Session, run_id: str, graph: RecipeGraph, message_id: str) -> None:
    """The step the Orchestrator opened, on the turn's entry: it is what the row runs by from
    here (`recipe_of`), and the sign that `ways` was given in this turn - in the reply
    `message_id`, whose other calls with `ways` are more of them. Not committed."""
    _write(
        session.get_one(Run, run_id),
        {"graph": graph.model_dump(mode="json", by_alias=True), "opened_in": message_id},
    )


def save(session: Session, row: ConversationTeam) -> None:
    """The Candidates row's state on its turn: the step's run (`live`), and what is drawn of it
    (`state`, as `keep_turn` keeps a chat row's). Not committed. Any other row: nothing."""
    if row.team_id != CANDIDATES_TEAM or not row.state:
        return
    drawn = ChatTeamOut.model_validate(row).model_dump(mode="json")["state"]
    _write(session.get_one(Run, row.state["run_id"]), {"state": drawn, "live": row.state})


def interrupted(session: Session) -> None:
    """A restart: every Candidates step still open says so, as a chat row's does
    (`merge._recover_teams`); its next turn is the user's. Not committed."""
    for run in session.scalars(select(Run).where(Run.teams.is_not(None))):
        one = wish_of(run)
        live = one.get("live") if one else None
        if one and live and live.get("status") in recipe_run.OPEN:
            live = {**live, "status": recipe_run.INTERRUPTED, "why": recipe_run.RESTARTED}
            state = {**one["state"], "status": recipe_run.INTERRUPTED, "why": recipe_run.RESTARTED}
            _write(run, {"live": live, "state": state})
