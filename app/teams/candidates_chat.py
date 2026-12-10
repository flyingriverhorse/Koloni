"""Candidates a message asks for: the user's `/candidates` or `/evolve` on the app's own page sends
the message with a wish (`CandidatesWish`), never read from its text. The turn's own Run holds it,
as an entry of `Run.teams` (`entry`): no team and no row of the chat's. In that turn alone the
Orchestrator opens the candidates - the role, how many (the user's number kept) and the models its
own choice - with spawn_agent's `ways`; KOLONİ then builds the one step they run by (`graph_of`),
kept on the entry (`graph`). Where no team of the chat is run by its lead as the turn starts, the
chat's rows give the entry alone in that turn (`row_of`), with the step's run on it (`live`). Where
one is (`led`, fixed then), the turn keeps the chat's own rows and the step runs on the row of the
role's team (`row`, `taken_by`) - opened by that team's lead where it has one on. Everything here
is pure but `save` and `interrupted`, which write the Run."""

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
# A turn begun with the Candidates row alone, whose chat came to be run by its leads since.
WAYS_LEAD = (
    "this chat's teams came to be run by their leads after this turn began: their candidates are "
    "the leads' - tell the user to send the message again"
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
# Seen live (8 turns, one model): candidates given one task came out alike, once byte for byte.
APPROACHES = (
    "Where the request leaves room for more than one approach, open each candidate on a "
    "spawn_agent call of its own in that reply, a different approach to try said in each task: "
    "identical tasks give identical work"
)
WISH_TOLD = (
    "the user asked for candidates in this message ({how}): pick the role the task needs and "
    "open it once with spawn_agent and ways{count}; you may look first. KOLONİ opens the others "
    f"beside it, each in a copy of its own, and the best one's work goes on. {APPROACHES}. Say "
    "in your first words how many of which role you open"
)
# Where a team of the chat is run by its lead (`led`): who opens them, and what that lead is told.
WISH_LED = (
    "In this chat a role of a team run by its lead goes to that lead, who opens them: give "
    "spawn_agent the role and ways, never the lead"
)
LEAD_WISH_TASK = (
    "The user asked for candidates: {n} {role} each do the whole task their own way, in a copy "
    "of their own. Open {role} once with spawn_agent - KOLONİ opens the others beside it, and the "
    f"best one's work goes on. {APPROACHES}. {{said}}The task, as given (its quotes and escapes "
    "kept):\n{task}"
)
WISH_FIRST = (
    "the user asked for candidates in this message: give spawn_agent the role the task needs, "
    "with ways - KOLONİ hands it to that team's lead; open a lead plainly once they are opened"
)
WISH_LEAD_TWICE = (
    "{lead} is being opened with the user's candidates in this reply already: its report comes "
    "with that call's result"
)
WAYS_ROW_BUSY = (
    "{team} is at work in this turn already: candidates go to a team before its work starts in "
    "the turn - tell the user so"
)
TEAM_CHOSEN = (
    "{role} is in more than one of this chat's teams ({teams}): the candidates are {team}'s - "
    "{why}. "
)
CHOSEN_LED = "its lead runs it"
CHOSEN_FIRST = "the first of them in this chat"
NOT_OPENED = "Candidates were not opened in this turn: the Orchestrator answered without them."
NONE_OPENED = (
    "Candidates were not opened in this turn: their step was set, but no {role} was opened."
)
EVOLVE_HOW = "/evolve: round after round, up to {rounds} rounds, until one scores {target}"
# ... with Plan first on (`candidates_plans`): they write plans, and the user picks one.
WISH_TOLD_PLANS = (
    "the user asked for candidates in this message (/candidates, with Plan first on): pick the "
    "role the task needs and open it once with spawn_agent and ways{count}; you may look first. "
    "KOLONİ opens the others beside it; each writes a plan only, changing nothing, and the user "
    "picks one - its work starts in a new turn, as an approved plan's does: this turn only reads. "
    "Say in your first words how many of which role you open"
)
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


def entry(run_id: str, wish: CandidatesWish, plans: bool = False) -> dict:
    """The entry a wish message's Run holds before its step is opened: shown waiting (not drawn).
    `plans`: Plan first is on - its candidates write plans (`candidates_plans`)."""
    return {
        **({"plans": True} if plans else {}),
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
            "passes": [],  # (read as the turn's record of whom its steps opened: none yet)
        },
        "wish": wish.model_dump(),
    }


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


def is_led(one: dict | None) -> bool:
    """Whether the entry's turn began with a team of the chat run by its lead (`_wish_begins`)."""
    return bool(one) and one.get("led") is True


def taken_by(
    session: Session, run_id: str | None, row: ConversationTeam
) -> tuple[str, RecipeGraph] | None:
    """What a chat's row runs by in the turn `run_id` where the turn's candidates are its (a led
    entry whose `row` is the row's team): their step, named as the wish; None: any other."""
    one = wish_of(session.get(Run, run_id)) if run_id else None
    if one is None or not is_led(one) or not one.get("graph") or one.get("row") != row.team_id:
        return None
    return NAMES[one["wish"]["kind"]], RecipeGraph.model_validate(one["graph"])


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
    None: the turn's message asked for no candidates, or its chat's rows run them (`is_led`)."""
    one = wish_of(session.get(Run, run_id))
    if one is None or is_led(one):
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


def keep_graph(
    session: Session, run_id: str, graph: RecipeGraph, message_id: str, row: str | None = None
) -> None:
    """The step the Orchestrator opened, on the turn's entry: it is what the row runs by from
    here (`recipe_of`; `row`: the team of the chat's row it runs on, `taken_by`), and the sign
    that `ways` was given in this turn - in the reply `message_id`, whose other calls with `ways`
    are more of them. Not committed."""
    _write(
        session.get_one(Run, run_id),
        {"graph": graph.model_dump(mode="json", by_alias=True), "opened_in": message_id}
        | ({"row": row} if row else {}),
    )


def save(session: Session, row: ConversationTeam) -> None:
    """The Candidates row's state on its turn: the step's run (`live`), and what is drawn of it
    (`state`, as `keep_turn` keeps a chat row's) - through `recipe_run.kept_on`, as a chat row's,
    so no save takes back an agent the turn's record names. Not committed. Another row: nothing."""
    if row.team_id != CANDIDATES_TEAM or not row.state:
        return
    run = session.get_one(Run, row.state["run_id"])
    if (one := wish_of(run)) is None:
        return
    drawn = ChatTeamOut.model_validate(row).model_dump(mode="json")["state"]
    run.teams = recipe_run.kept_on(run.teams or [], {**one, "state": drawn, "live": row.state})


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
