"""A chat's team rows and what each runs by: the rows of a chat with their teams and leads
(`_rows`), a row's recipe (`_recipe_of`, `_way`) and who fills its steps (`_slots_of`), what the
chat calls a role (`_title`, `_titled`), and a row's state saved and moved on (`_save_row`,
`_change_rows`) - `ChatRowsMixin`."""

import json
from collections.abc import Callable
from typing import TYPE_CHECKING

from sqlalchemy import func, select

from app.agent.merge import keep_turn
from app.db.models import Conversation, ConversationTeam, Recipe, Role, RoleTeam, Team
from app.memory import knowledge, knows
from app.shapes.schemas import (
    RecipeGraph,
    RecipeStep,
    WhoCandidates,
    WhoExperts,
    WhoRole,
    WhoTeam,
)
from app.shapes.serialize import conversation_out
from app.teams import evolve, recipe_run
from app.teams.roles import find_agent_role, stage_roles, team_roles, title_of

if TYPE_CHECKING:
    from app.agent import AgentRunner


class ChatRowsMixin:
    """The part of the agent runner for a chat's team rows: which there are, what each runs by,
    and its state saved."""

    # --- a chat team's recipe -------------------------------------------------------------
    @staticmethod
    def _recipe_of(session, row: ConversationTeam, team: Team) -> tuple[str, RecipeGraph] | None:
        """What a row runs by, as it is saved now: its recipe, else its team's default; None:
        neither, or the user's No recipe. A run under way goes by its own copy of
        it (`recipe_run.begin`)."""
        recipe = (
            None
            if row.no_recipe
            else session.get(Recipe, row.recipe_id or team.default_recipe_id or "")
        )
        return (recipe.name, RecipeGraph.model_validate(recipe.graph)) if recipe else None

    def _way(self: "AgentRunner", session, row: ConversationTeam, root: str | None) -> str:
        """A row's recipe in a line, for the Orchestrator: its steps in order with their roles."""
        team = session.get_one(Team, row.team_id)
        found = self._recipe_of(session, row, team)
        if found is None:
            return ""
        name, graph = found
        now, way = (
            {
                "slots": recipe_run.slot_map(
                    graph, self._slots_of(session, team, root, row.conversation_id)
                )
            },
            recipe_run.strip(graph),
        )
        parts = [
            f"{recipe_run.name_of(graph, part)} "
            + (
                f"skipped: {recipe_run.unfilled(graph, part)}"
                if now["slots"].get(part) == []
                else f"({', '.join(recipe_run.roles_at(now, part))})"
                + (
                    " only if a problem was found"
                    if any(s.when for s in recipe_run.steps_of(graph, part))
                    else ""
                )
            )
            for part in way[:-1]
        ]
        return f"{team.name} by {name}: {' → '.join([*parts, recipe_run.name_of(graph, way[-1])])}"

    @staticmethod
    def _slots_of(session, team: Team, root: str | None, cid: str) -> recipe_run.Slots:
        """A step's slots, of roles that are on: its role; a team's stages, a slot each; "the
        Orchestrator picks": one of the row's team's roles; the team's experts, one slot each:
        all for "all", those that learn and whose guide in the folder `root` is to be learned for
        "stale", those that learned there (a guide and its record, not a guide file the project
        came with) for "learned". An empty slot: none can be opened; no slot (no expert): skipped.
        shortcut: "learned" opens every learned expert of the team, however many; cap it at two
        if a team is seen with more.
        shortcut: one opened so whose source is a weekly research topic, its guide a week old, is
        offered learn and told to learn first (`knowledge.brief`) - the recipe then learns after
        all; hold `learn` back at a "learned" step if such an expert is put in a team."""
        project_id = session.get_one(Conversation, cid).project_id

        def slots(step: RecipeStep) -> list[tuple[str, ...]]:
            if isinstance(step.who, WhoExperts):
                experts = [
                    (role, known)
                    for role in session.scalars(
                        select(Role)
                        .join(RoleTeam, RoleTeam.role_id == Role.id)
                        .where(RoleTeam.team_id == team.id, Role.enabled)
                        .order_by(Role.name)
                    )
                    if (known := knows.known_here(session, role, project_id)) is not None
                ]
                if step.who.experts == "learned":
                    return [
                        (role.name,)
                        for role, known in experts
                        if root is not None
                        and knowledge.guide(root, known) is not None
                        and knowledge.learned(root, known) is not None
                    ]
                # (One never given learn is not opened to learn: its turn would learn nothing.)
                return [
                    (role.name,)
                    for role, known in experts
                    if step.who.experts == "all"
                    or (
                        root is not None
                        and knowledge.learns_itself(known)
                        and knowledge.stale(root, known)
                    )
                ]
            if isinstance(step.who, WhoRole | WhoCandidates):
                names = [
                    step.who.candidates if isinstance(step.who, WhoCandidates) else step.who.role
                ]
                return [
                    (role.name,)
                    if (role := find_agent_role(session, name)) is not None and role.enabled
                    else ()
                    for name in names
                ]
            if isinstance(step.who, WhoTeam):
                named = session.scalar(
                    select(Team).where(func.lower(Team.name) == step.who.team.lower())
                )
                if named is None:  # (`problems` says why)
                    return [()]
                stages = [roles for _name, roles in stage_roles(session, named)]
                return [one for one in stages if one] or [tuple(team_roles(session, named))]
            return [tuple(team_roles(session, team))]

        return slots

    def _rows(
        self: "AgentRunner", session, cid: str
    ) -> list[tuple[ConversationTeam, Team, Role | None]]:
        """The chat's rows, each with its team and - beside another team, its lead on - the lead
        that runs it (None: the Orchestrator runs it); none where the chat uses no teams."""
        conversation = session.get_one(Conversation, cid)
        if conversation.teams_mode == "none":
            return []
        several = len(conversation.teams) > 1
        found = []
        for row in conversation.teams:
            team = session.get_one(Team, row.team_id)
            lead = session.get(Role, team.lead_role_id or "") if several and team.lead_on else None
            found.append((row, team, lead))
        return found

    def _a_lead(self: "AgentRunner", session, cid: str, name: str) -> bool:
        """Whether `name` is a team's lead of the chat, by its role or its title."""
        wanted = " ".join(name.split()).casefold()
        return any(
            lead and wanted in (lead.name.casefold(), title_of(lead.name, team.name).casefold())
            for _row, team, lead in self._rows(session, cid)
        )

    def _title(self: "AgentRunner", session, cid: str, name: str) -> str:
        """What the chat calls a role of that name (`app.teams.roles.title_of`): Lead is the
        Orchestrator, a lead running a row of the chat its team's coordinator, others their name."""
        return title_of(
            name,
            next(
                (
                    team.name
                    for _r, team, lead in self._rows(session, cid)
                    if lead and lead.name == name
                ),
                None,
            ),
        )

    def _titled(self: "AgentRunner", session, cid: str, role: str, what: str) -> str:
        """How an agent is told who it is - its title, the role's name where that differs, then
        `what` ("Orchestrator (the role 'Lead') agent") - so it maps the tools' role names to it."""
        title = self._title(session, cid, role)
        return f"{title}" + (f" (the role {role!r})" if title != role else "") + f" {what}"

    @staticmethod
    def _save_row(row: ConversationTeam, team: Team, state: dict) -> None:
        """A row's state on record, with what the canvas shows of it: its team's name and its
        recipe's steps, skipped, done, now or next (`ChatTeamState`)."""
        graph = recipe_run.graph_of(state)
        over = state["status"] in (recipe_run.IN, recipe_run.DONE)
        state["team"] = team.name
        # (Passed as no problem was found - and not come to again since, by a loop.)
        unmet = {part: why for part, why in state.get("unmet", {}).items() if part in state["done"]}
        state["steps"] = [
            {
                "id": part,
                "name": recipe_run.name_of(graph, part),
                "state": (
                    shown := "skipped"
                    if part in state.get("skipped", ()) or part in unmet
                    else "done"
                    if part in state["done"] or (over and part == state["at"])
                    else "now"
                    if part == state["at"]
                    else "next"
                ),
                "branches": recipe_run.branch_strip(state, graph, part, shown),
                "round": recipe_run.round_at(state, graph, part),
                "own_check": any(
                    s.id in state.get("own", ()) for s in recipe_run.steps_of(graph, part)
                ),
                "left_out": recipe_run.left_out_of(state, part),
                "group": recipe_run.is_group(graph, part),
                "unmet": unmet.get(part),
                "draws": {
                    recipe_run.role_of(s): s.who.most
                    for s in recipe_run.steps_of(graph, part)
                    if isinstance(s.who, WhoRole | WhoCandidates) and (s.who.most or 1) > 1
                }
                or None,
                # (The work kept is what goes in; before a pick, the best measured.)
                "best": (
                    best := state.get("kept_best", {})
                    .get(part, {})
                    .get(
                        "score",
                        max(
                            (
                                one["score"]
                                for one in state.get("scores", {}).values()
                                if one["part"] == part and one["score"] is not None
                            ),
                            default=None,
                        ),
                    )
                ),
                # (Its rounds over, the target not reached - the best went on.)
                "missed": next(
                    (
                        s.who.target
                        for s in recipe_run.steps_of(graph, part)
                        if isinstance(s.who, WhoCandidates)
                        and s.who.target is not None
                        and part in state["done"]
                        and best is not None
                        and best < s.who.target
                    ),
                    None,
                ),
                "scores": evolve.measured(
                    state.get("scores", {}), part, recipe_run.round_at(state, graph, part)
                ),
            }
            for part in recipe_run.strip(graph)
        ]
        # (A new value: a JSON column sees no change made in place.)
        row.state = json.loads(json.dumps(state))
        keep_turn(row)

    def _change_rows(self: "AgentRunner", cid: str, run_id: str, how: Callable[..., bool]) -> None:
        """Each row of the chat run in this turn, as a copy `how` may change: one it says it
        changed is saved, and the chat's page is told."""
        with self._factory() as session:
            changed = False
            for row, team, lead in self._rows(session, cid):
                state = self._live_state(row, run_id)
                if state is not None and how(row, team, lead, state):
                    self._save_row(row, team, state)
                    changed = True
            if not changed:
                return
            session.commit()
            payload = conversation_out(session.get_one(Conversation, cid))
        self.bus.emit(cid, None, "conversation.updated", payload)
