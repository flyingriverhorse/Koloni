"""A chat's team rows and what each runs by: the rows of a chat with their teams and leads
(`_rows`), a row's recipe (`_recipe_of`, `_way`) and who fills its steps (`_slots_of`), what the
chat calls a role (`_title`, `_titled`), and a row's state saved and moved on (`_save_row`,
`_change_rows`) - `ChatRowsMixin`."""

import json
from collections.abc import Callable
from typing import TYPE_CHECKING

from sqlalchemy import func, select

from app.agent import candidates_pick, candidates_review, chat_candidates
from app.agent.ctx import Ctx
from app.agent.merge import _cli, keep_turn
from app.agent.words import SAME_MESSAGE
from app.db.models import (
    Conversation,
    ConversationTeam,
    Recipe,
    Role,
    RoleTeam,
    Run,
    Team,
)
from app.db.settings_models import app_settings
from app.memory import knowledge, knows
from app.shapes.schemas import (
    RecipeGraph,
    RecipeStep,
    WhoCandidates,
    WhoExperts,
    WhoRole,
    WhoTeam,
)
from app.shapes.serialize import conversation_out, run_out
from app.teams import candidates_chat, evolve, recipe_run
from app.teams.candidates_chat import CANDIDATES_TEAM
from app.teams.roles import (
    Door,
    chat_teams,
    find_agent_role,
    stage_roles,
    team_roles,
    title_of,
)

if TYPE_CHECKING:
    from app.agent import AgentRunner

# Till 0.1.14 the Orchestrator ran a recipe's row itself in a chat of one team (or its team's lead
# off). The suite's older recipe tests still script that way: `tests/conftest` turns this on for
# them. T1b (`k-tarif-test`) moves them to the lead and removes it, with the Orchestrator's arms.
ORCHESTRATOR_RUNS_ROW = False

LEADS_RUN = (
    "this chat's teams are run by their leads ({leads}): open only those the user's "
    f"message needs, with the work for each - {SAME_MESSAGE} - and they open their "
    "teams' roles; a message none of them is for, answer yourself; where two teams' "
    "work meets (one file, API or contract), say so in both leads' tasks: a team's "
    "coordinator writes the contract into the shared folder (contracts/) and asks the "
    "other team for its part with request_work"
)
# What the Orchestrator is told of a chat of one team whose recipe its lead runs (`_door`).
LEAD_RUNS_RECIPE = (
    "the {team} team works by its {recipe} recipe: open {lead} with the user's message and your "
    "brief; it runs the recipe's steps and reports at its end - do not open the steps' roles "
    "yourself; a message the team is not for, answer yourself"
)
# ... and opening a step's role itself all the same (`_to_its_lead`).
STEP_TO_LEAD = (
    "{role} is not yours to open: the {team} team's {recipe} recipe is run by its lead - open "
    "{lead} with spawn_agent, with the user's message and your brief, and it opens the steps' roles"
)
# A row whose team has no lead (none is made but with the team) is run by nobody (`_start_runs`).
NO_LEAD = (
    "the {team} team has no lead: the user deletes the team and makes it again on the Agents "
    "page, which gives it one"
)


class ChatRowsMixin:
    """The part of the agent runner for a chat's team rows: which there are, what each runs by,
    and its state saved."""

    # --- a chat team's recipe -------------------------------------------------------------
    def _recipe_of(
        self: "AgentRunner", session, row: ConversationTeam, team: Team
    ) -> tuple[str, RecipeGraph] | None:
        """What a row runs by, as it is saved now: its recipe, else its team's default; None:
        neither, or the user's No recipe. A run under way goes by its own copy of
        it (`recipe_run.begin`). The Candidates a message asked for: their step, on the turn - on
        the row of the role's team, in the turn that runs them there (`taken_by`)."""
        if row.team_id == CANDIDATES_TEAM:
            return candidates_chat.recipe_of(session, row)
        turn = self._wish_turns.get(row.conversation_id)
        if found := candidates_chat.taken_by(session, turn, row):
            return found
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
        that runs it (None: the Orchestrator runs it); none where the chat uses no teams. While a
        turn whose message asked for candidates runs, its Candidates row alone, whatever the chat's
        teams: they sit out that turn (`_wish_turns`) - unless a lead ran one of them as it began
        (`candidates_chat.row_of`): then the chat's own, one of them running the candidates."""
        turn = self._wish_turns.get(cid)
        if turn and chat_candidates.of_run(self, turn):
            return []  # (the user's candidates are ordinary agents: no row runs them)
        if turn and (wish := candidates_chat.row_of(session, cid, turn)):
            return [(*wish, None)]
        return self._own_rows(session, cid)

    def _own_rows(
        self: "AgentRunner", session, cid: str
    ) -> list[tuple[ConversationTeam, Team, Role | None]]:
        """`_rows` of the chat's own teams. A row with a recipe of its own (or its team's default)
        is run by its team's lead, one team in the chat too and its lead switched off (`lead_on` is
        for a team with No recipe) - not a step of candidates a turn put on it (`taken_by`): who
        runs a row does not change mid-turn."""
        conversation = session.get_one(Conversation, cid)
        if conversation.teams_mode == "none":
            return []
        several = len(conversation.teams) > 1
        found = []
        for row in conversation.teams:
            team = session.get_one(Team, row.team_id)
            led = (several and team.lead_on) or (
                not (ORCHESTRATOR_RUNS_ROW or row.no_recipe)
                and bool(row.recipe_id or team.default_recipe_id)
            )
            found.append((row, team, session.get(Role, team.lead_role_id or "") if led else None))
        return found

    def _door(self: "AgentRunner", session, ctx: Ctx) -> Door:
        """`chat_teams`, narrowed where this agent runs a recipe: to its step's roles (a row
        not started in this turn, to its first step's); for the Orchestrator, to the teams' leads
        where a lead runs a row - beside another team (`LEADS_RUN`), or running its one team's
        recipe (`LEAD_RUNS_RECIPE`). A row with no recipe adds its team's roles; one ended adds
        none."""
        door = chat_teams(session, session.get_one(Conversation, ctx.cid))
        rows = self._rows(session, ctx.cid)
        leads = [lead.name for _r, _t, lead in rows if lead] if ctx.depth == 0 else []
        one = self._live_state(rows[0][0], ctx.run_id) if len(rows) == 1 and leads else None
        if one and one["status"] in (recipe_run.IN, recipe_run.DONE):
            leads = []  # (its recipe has ended in this turn: a follow-up opens as with no recipe)
        allowed, said = {lead.casefold() for lead in leads}, []
        narrowed = bool(leads)
        for row, team in self._runs(session, ctx):
            state = self._live_state(row, ctx.run_id)
            if state is None:
                found = self._recipe_of(session, row, team)
                # shortcut: a row with no recipe (nor a team default) keeps its team's roles,
                # in no order KOLONİ holds; hold them to its stages' order if that is missed.
                if found is None:
                    allowed |= {name.casefold() for name in team_roles(session, team)}
                    continue
                state = recipe_run.begin(
                    found[1], ctx.run_id, found[0], self._slots_of(session, team, ctx.root, ctx.cid)
                )
            elif state["status"] in (recipe_run.IN, recipe_run.DONE):
                # Its recipe has ended in this turn - a small follow-up (seen live: a finding
                # it left) is opened outside it, by the chat's teams as without one.
                # shortcut: a Take in that left something out ends "stopped" and stays shut;
                # lift that too if a follow-up is wanted there.
                continue
            narrowed = True
            allowed |= recipe_run.allowed(state)
            said.append(self._where(team.name, state, _cli(ctx)))
        if len(rows) == 1 and one and one["status"] != recipe_run.RUNNING:
            # Stopped, failed, at Ready for you: said as where the recipe is, its lead not again.
            allowed, said = recipe_run.allowed(one), [self._where(rows[0][1].name, one)]
        elif len(rows) == 1 and leads:  # (one team: a lead runs only a recipe's row)
            found = self._recipe_of(session, rows[0][0], rows[0][1])
            said.append(
                LEAD_RUNS_RECIPE.format(
                    team=rows[0][1].name, recipe=found[0] if found else "own", lead=leads[0]
                )
            )
        elif leads:
            said.append(LEADS_RUN.format(leads=", ".join(leads)))
        return door._replace(step=(frozenset(allowed), "; ".join(said))) if narrowed else door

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
    def _save_row(row: ConversationTeam, team: Team, state: dict, session=None) -> None:
        """A row's state on record, with what the canvas shows of it: its team's name and its
        recipe's steps, skipped, done, now or next (`ChatTeamState`). The Candidates row, on its
        turn's entry (`session`: the caller's, which commits)."""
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
                # (An Evolve's rounds in all: its loop to itself, and the first.)
                "rounds": next(
                    (
                        (loop.rounds or 0) + 1
                        for s in recipe_run.steps_of(graph, part)
                        for loop in graph.loops
                        if isinstance(s.who, WhoCandidates) and loop.from_ == loop.to == s.id
                    ),
                    None,
                ),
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
                "best_said": evolve.best_said(state, part, best),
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
        state["judge_rounds"] = candidates_pick.on_canvas(state)
        state["look_rounds"] = candidates_review.on_canvas(state)
        # (A new value: a JSON column sees no change made in place.)
        row.state = json.loads(json.dumps(state))
        keep_turn(row)
        if session is not None:
            candidates_chat.save(session, row)

    def _change_rows(self: "AgentRunner", cid: str, run_id: str, how: Callable[..., bool]) -> None:
        """Each row of the chat run in this turn, as a copy `how` may change: one it says it
        changed is saved, and the chat's page is told. A turn's Candidates row is found by the
        turn, after it too (Take in, Discard)."""
        with self._factory() as session:
            changed = False
            for row, team, lead in self._rows_of_turn(session, cid, run_id):
                state = self._live_state(row, run_id)
                if state is not None and how(row, team, lead, state):
                    self._save_row(row, team, state, session)
                    self._saw_candidates([(row.team_id, state)], run_id)  # (as each is opened)
                    changed = True
            if changed:
                self._rows_changed(session, cid, run_id)

    def _rows_changed(self: "AgentRunner", session, cid: str, run_id: str) -> None:
        """The rows saved in `session`, committed, and the chat's page told - the turn's too where
        its message asked for candidates: the page draws those from the turn (`Run.teams`)."""
        session.commit()
        self.bus.emit(
            cid, None, "conversation.updated", conversation_out(session.get_one(Conversation, cid))
        )
        if candidates_chat.wish_of(run := session.get(Run, run_id)):
            self.bus.emit(cid, run_id, "run.updated", run_out(run))

    def _rows_here(
        self: "AgentRunner", session, ctx: Ctx
    ) -> list[tuple[ConversationTeam, Team, Role | None]]:
        """`_rows` for this agent's turn: a Candidates row only in the turn whose message asked
        for it - never run by another turn of the chat, whatever `_wish_turns` holds."""
        return [
            one
            for one in self._rows(session, ctx.cid)
            if one[0].team_id != CANDIDATES_TEAM or one[0].id == ctx.run_id
        ]

    def _rows_of_turn(
        self: "AgentRunner", session, cid: str, run_id: str
    ) -> list[tuple[ConversationTeam, Team, Role | None]]:
        """The rows of turn `run_id`, during it or after: its Candidates row alone where its message
        asked for candidates, else the chat's own (`_own_rows`)."""
        wish = candidates_chat.row_of(session, cid, run_id)
        return [(*wish, None)] if wish else self._own_rows(session, cid)

    # --- the Candidates a message asked for -----------------------------------------------

    def _wish_begins(self: "AgentRunner", session, run: Run, cid: str) -> None:
        """A turn starts: where its message asked for candidates, its world is fixed now, on its
        entry (`led`). Where no team of the chat is run by its lead (`candidates_chat.led`), the
        chat's rows are its Candidates row alone till it ends, and its Orchestrator is held to open
        them (`_picked`, as a pick of teams is: `_not_run`); where one is, the chat's own rows run
        as in any turn - not `_picked`, which would open every lead - and the candidates go on the
        row of the role's team (`_ways_taken`). Any other turn takes the chat's own rows back -
        set at each start, as the turn before may not have ended yet (`_wish_ends`). A wish of
        ordinary agents (`chat_candidates`): its turns - its message's and the answers its reports
        wake - have no rows, the chat's teams sitting them out."""
        if chat_candidates.begins(self, session, run):
            self._wish_turns[cid] = run.id
            return
        if not candidates_chat.wish_of(run):
            self._wish_turns.pop(cid, None)
            return
        led = bool(candidates_chat.led(session, session.get(Conversation, cid)))
        candidates_chat._write(run, {"led": led})
        session.commit()
        self._wish_turns[cid] = run.id
        if not led:
            self._picked.add(run.id)

    def _wish_ends(self: "AgentRunner", run_id: str, cid: str | None) -> None:
        """`_forget_turn`: the turn's picks let go, and its Candidates - unless a later turn of the
        chat has begun meanwhile. A turn that asked for them and completed with none opened says
        so in the chat: their step never set (`NOT_OPENED`), or set and no agent of its role
        opened - its lead answered without them, its lead or the team gone (`NONE_OPENED`)."""
        self._picked.discard(run_id)
        chat_candidates.ends(self, run_id)
        if cid is not None and self._wish_turns.get(cid) == run_id:
            del self._wish_turns[cid]
        for call_id in [key for key, (turn, _said) in self._ways_said.items() if turn == run_id]:
            del self._ways_said[call_id]
        said = None
        with self._factory() as session:
            run = session.get(Run, run_id)
            one = candidates_chat.wish_of(run) if run and run.status == "completed" else None
            if one is not None and not one.get("graph"):
                said = candidates_chat.NOT_OPENED
            elif one is not None and (role := self._role_unopened(session, run_id, one)):
                said = candidates_chat.NONE_OPENED.format(role=role)
        if cid is not None and said:
            self._koloni_line(cid, run_id, said)

    @staticmethod
    def _role_unopened(session, run_id: str, one: dict) -> str | None:
        """The role of the step of candidates kept on the entry `one`, where its step opened no
        agent in the turn `run_id` - by the turn's record of the row it ran on (`row`, else the
        entry itself; none: that row never began); None: it opened one, or the record is unread."""
        mine = one.get("row") or CANDIDATES_TEAM
        rows = [o for o in session.get_one(Run, run_id).teams or [] if o.get("team_id") == mine]
        if (recipe_run.step_agents(rows) if rows else set()) != set():
            return None
        return recipe_run.role_of(RecipeGraph.model_validate(one["graph"]).steps[0])

    def _wish_turn(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether this agent's turn is one whose message asked for candidates."""
        return self._wish_turns.get(ctx.cid) == ctx.run_id

    def _wish_open(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether spawn_agent's `ways` is this agent's: the Orchestrator at its own work, in a turn
        whose message asked for candidates (`_wish_turn`) - never a sub-agent, an answer, a
        discussion, nor another turn."""
        return self._wish_turn(ctx) and self._at_work_open(ctx)

    def _wish_told(self: "AgentRunner", ctx: Ctx) -> str:
        """What spawn_agent says of the user's wish till the candidates are opened; "" after."""
        with self._factory() as session:
            one = candidates_chat.wish_of(session.get(Run, ctx.run_id))
            if one is None or one.get("graph"):
                return ""
            settings = app_settings(session)
            most, rounds = settings.candidates_most, settings.evolve_rounds
        n = one["wish"]["most"]
        led = f". {candidates_chat.WISH_LED}" if candidates_chat.is_led(one) else ""
        return (
            candidates_chat.WISH_TOLD_PLANS if one.get("plans") else candidates_chat.WISH_TOLD
        ).format(
            how=candidates_chat.EVOLVE_HOW.format(
                rounds=rounds, target=candidates_chat.EVOLVE_TARGET
            )
            if one["wish"]["kind"] == "evolve"
            else "/candidates",
            count=f" = {n}, the user's number" if n else f" = how many, 2 to {most}",
        ) + led

    def _to_open(self: "AgentRunner", session, row: ConversationTeam, roles: list[str]) -> str:
        """What `_not_run` says to open of a row no lead runs: one of its team's roles - for the
        Candidates a message asked for, the role with `ways`, or their step's role once opened."""
        if row.team_id != CANDIDATES_TEAM:
            return f"one of its roles ({', '.join(roles)})"
        found = candidates_chat.recipe_of(session, row)
        return (
            candidates_chat.OPEN_WITH_WAYS
            if found is None
            else f"{recipe_run.role_of(found[1].steps[0])} (the user's candidates)"
        )
