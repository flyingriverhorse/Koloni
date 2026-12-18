"""k-tarif-3, the review's cases: where the row's record was still false after the row began to
follow its lead - a step that ran and was asked for changes passed over, a declined agent that
moved the row, a step it moved past refused at the door, a done row that lost what a stopped one
kept, a lead that opened nobody, two steps' roles in one reply, a step named twice after a loop."""

from app.db.models import BoardPost, ConversationTeam
from app.shapes.schemas import RecipeGraph
from app.teams import recipe_moves, recipe_run
from tests.keyed import OWN
from tests.test_chat_flow import text
from tests.test_chat_teams_scenarios import teams_of
from tests.test_claim_scenarios import write
from tests.test_parallel import until
from tests.test_recipe_row_follows import REPORT, feature, passes
from tests.test_recipe_run_scenarios import (
    LEAD,
    NONE,
    answer,
    asked,
    by_call,
    let_lead,
    made,
    manual,
    own_test,
    row,
    strip,
)
from tests.test_recipes_scenarios import graph
from tests.test_recipes_scenarios import step as part
from tests.test_spawn import begin, call, spawn, step


def saved_state(client):
    """The row's whole state on record (the page is served less of it)."""
    with client.app.state.session_factory() as session:
        return session.query(ConversationTeam).one().state


def asked_each(client, cid, run_id, reject=(), timeout=30):
    """At spawn_approval "always": each agent proposed is approved, those of `reject` (names)
    declined, until the turn is over."""
    seen = set()

    def next_one(s):
        if next(r for r in s["runs"] if r["id"] == run_id)["status"] not in (
            "running",
            "waiting_approval",
        ):
            return True
        return any(a["status"] == "proposed" and a["id"] not in seen for a in s["agents"])

    while True:
        snap = until(client, cid, next_one, timeout)
        proposed = [a for a in snap["agents"] if a["status"] == "proposed" and a["id"] not in seen]
        if not proposed:
            return
        for one in proposed:
            seen.add(one["id"])
            word = "reject" if one["name"] in reject else "approve"
            assert client.post(f"/api/agents/{one['id']}/{word}", headers=OWN).status_code == 200


def approving(client, project_dir, recipe):
    own_test(client, project_dir)
    return begin(
        client,
        project_dir,
        mode="full_auto",
        spawn_approval="always",
        teams_mode="manual",
        teams=[{"team_id": teams_of(client)["Web app"]["id"], "recipe_id": recipe["id"]}],
    )


def spec_build_ui(client):
    """Feature's shape with no Ask me: Write the spec → Build it → UI review."""
    return made(
        client,
        "Spec build ui",
        graph(
            [
                part("spec", "Write the spec", {"role": "Spec writer"}),
                part("build", "Build it", {"role": "Coder"}),
                part("ui", "UI review", {"role": "UI designer"}, done_when="no_findings"),
            ],
            [("start", "spec"), ("spec", "build"), ("build", "ui"), ("ui", "end")],
        ),
    )


# --- 1. a step that was worked is not passed over --------------------------------------------


def test_a_step_asked_for_changes_is_not_passed_over_and_keeps_the_users_words(
    make_client, wait_run, project_dir
):
    # (Review: the Spec writer ran, its Ask me was asked and answered "Ask for changes", which
    # empties the step's agents; the lead then opened the Coder and the row moved to Build it,
    # its why "Write the spec (its Ask me not asked) ... were not run as steps", the words lost.)
    client, _model = make_client(
        {
            "Lead": [spawn(LEAD, "the user's message", "l1"), text("done")],
            LEAD: [
                spawn("Spec writer", "write the spec", "s1"),
                spawn("Coder", "build it, the title blue", "c1"),
                *[text(REPORT)] * 3,
            ],
            "Spec writer": [text("the spec")],
            "Coder": [step(write("a.py", "a\n")), text("built")],
        }
    )
    cid, run_id = manual(client, project_dir, (teams_of(client)["Web app"], feature(client)))
    snap = until(client, cid, lambda s: asked(s) is not None)
    answer(client, asked(snap), "Ask for changes: make the title blue")  # (the user's own)
    snap = wait_run(client, cid, run_id)
    state, kept = row(snap), saved_state(client)
    assert passes(snap) == [("spec", ["Spec writer"])], state  # (the Coder: in no step)
    # (The user's words wait: the row stops, to carry them to the next turn - not "done".)
    assert kept["words"] == "make the title blue", kept
    assert state["status"] == "stopped", state
    assert state["why"] == (
        f"{LEAD} ended before its end: Write the spec was not finished as a step; Build it "
        "(Coder worked outside it) and UI review were not run as steps"
    ), state["why"]
    graph_ = recipe_run.graph_of(kept)
    carried = recipe_run.carried(kept, (kept["recipe"], graph_))
    assert carried == {"carried": ["spec", "make the title blue", "Write the spec"]}, carried


# --- 2. a declined agent does not move the row -------------------------------------------------


def test_a_declined_later_role_leaves_the_row_where_it_was(make_client, wait_run, project_dir):
    client, _model = make_client(
        {
            "Lead": [spawn(LEAD, "the user's message", "l1"), text("done")],
            LEAD: [
                spawn("Coder", "build it", "c1"),
                spawn("Spec writer", "write the spec then", "s1"),
                *[text("The spec is written; the user declined the Coder.")] * 3,
            ],
            "Spec writer": [text("the spec")],
        }
    )
    cid, run_id = approving(client, project_dir, spec_build_ui(client))
    let_lead(client, cid)
    asked_each(client, cid, run_id, reject=("Coder",))
    snap = wait_run(client, cid, run_id)
    state = row(snap)
    assert passes(snap) == [("spec", ["Spec writer"])], state
    assert strip(state) == [
        ("spec", "done", 0),
        ("build", "skipped", 0),
        ("ui", "skipped", 0),
        ("end", "done", 0),
    ]
    assert (state["status"], state["why"]) == (
        "done",
        "Build it and UI review were not run as steps",
    )
    declined = next(said for status, said in by_call(snap)[1:] if "Coder" in said)
    assert "at its Write the spec step" in declined, declined  # (told where the row is: not moved)


def test_a_declined_later_role_in_the_team_leaves_the_first_step_its_own(
    make_client, wait_run, project_dir
):
    drawn = graph(
        [
            part("look", "Look first", {"role": "Debugger"}),
            part("build", "Build it", {"role": "Coder"}),
            part("review", "Review it", {"role": "Reviewer"}, done_when="no_findings"),
        ],
        [("start", "look"), ("look", "build"), ("build", "review"), ("review", "end")],
    )
    client, _model = make_client(
        {
            "Lead": [spawn(LEAD, "the user's message", "l1"), text("done")],
            LEAD: [
                spawn("Coder", "build it", "c1"),
                spawn("Debugger", "look first then", "d1"),
                *[text("Looked; the Coder was declined.")] * 3,
            ],
            "Debugger": [text("looked")],
        }
    )
    cid, run_id = approving(client, project_dir, made(client, "Three", drawn))
    let_lead(client, cid)
    asked_each(client, cid, run_id, reject=("Coder",))
    snap = wait_run(client, cid, run_id)
    state = row(snap)
    assert passes(snap) == [("look", ["Debugger"])], state
    assert (state["status"], state["why"]) == (
        "done",
        "Build it and Review it were not run as steps",
    )


def test_a_declined_mover_is_undone_only_where_nothing_else_was_opened_there():
    drawn = RecipeGraph.model_validate(
        graph(
            [part("a", "A", {"role": "Debugger"}), part("b", "B", {"role": "Coder"})],
            [("start", "a"), ("a", "b"), ("b", "end")],
        )
    )
    state = recipe_run.begin(drawn, "r", "Two", lambda s: [(s.who.role,)])
    assert recipe_run.allowed(recipe_moves.moves(state, "Coder")) == {"coder"}
    entry = recipe_run.opened(state, "c1", "Coder")
    assert (state["at"], state["skipped"], entry["moved"]["from"]) == ("b", ["a"], "a")
    entry["gone"] = True
    recipe_moves.unmoved(state, entry)
    assert (state["at"], state["skipped"], state["passes"], state["here"]) == ("a", [], [], [])


# --- 3. a step it moved past is not refused at the door ----------------------------------------


def test_a_passed_steps_role_outside_the_teams_opens_after_the_row_moved_on(
    make_client, wait_run, project_dir
):
    # (Review: the Spec writer is in no team of the chat; before the row moved it opened as its
    # step's role - after, "neither in nor the lead of any of this chat's teams".)
    client, _model = make_client(
        {
            "Lead": [spawn(LEAD, "the user's message", "l1"), text("done")],
            LEAD: [
                spawn("Coder", "build it", "c1"),
                spawn("Spec writer", "now write the spec of what was built", "s1"),
                *[text(REPORT)] * 3,
            ],
            "Coder": [step(write("a.py", "a\n")), text("built")],
            "Spec writer": [text("the spec")],
        }
    )
    cid, run_id = manual(client, project_dir, (teams_of(client)["Web app"], spec_build_ui(client)))
    snap = wait_run(client, cid, run_id)
    opened = [(status, said[:120]) for status, said in by_call(snap)[1:]]
    assert [status for status, _ in opened] == ["succeeded", "succeeded"], opened
    state = row(snap)
    assert state["why"] == (
        "Write the spec (Spec writer worked outside it) and UI review were not run as steps"
    ), state["why"]


# --- 4. what a done row keeps of what a stopped one gave ---------------------------------------


def test_a_lead_that_opened_nobody_and_reported_still_ended_before_its_end(
    make_client, wait_run, project_dir
):
    client, _model = make_client(
        {
            "Lead": [spawn(LEAD, "the user's message", "l1"), text("done")],
            LEAD: [*[text("I could not do it: blocked, the API key is missing.")] * 3],
        }
    )
    cid, run_id = manual(client, project_dir, (teams_of(client)["Web app"], feature(client)))
    state = row(wait_run(client, cid, run_id))
    assert state["status"] == "stopped", state
    assert state["why"].startswith(f"{LEAD} ended before its end: Write the spec"), state["why"]


def test_the_next_turns_note_says_what_a_done_row_left_out(make_client, wait_run, project_dir):
    client, _model = make_client(
        {
            "Lead": [spawn(LEAD, "the user's message", "l1"), text("done")],
            LEAD: [spawn("Coder", "build it", "c1"), *[text(REPORT)] * 3],
            "Coder": [step(write("a.py", "a\n")), text("built")],
        }
    )
    cid, run_id = manual(client, project_dir, (teams_of(client)["Web app"], spec_build_ui(client)))
    wait_run(client, cid, run_id)
    with client.app.state.session_factory() as session:
        notes = [one.content for one in session.query(BoardPost).filter_by(run_id=run_id)]
    left = "Web app (Spec build ui: Write the spec and UI review were not run as steps)"
    assert any(left in one for one in notes), notes


def test_a_follow_up_gives_a_team_done_with_steps_left_out_its_work_again(
    make_client, wait_run, project_dir
):
    # (A new message is a new turn: its lead is opened again and runs the recipe anew - nothing
    # refuses it. "Now do the UI review too": the UI designer moves the new run to UI review.)
    client, _model = make_client(
        {
            "Lead": [
                spawn(LEAD, "the user's message", "l1"),
                text("done"),
                spawn(LEAD, "now do the UI review too", "l2"),
                text("reviewed"),
            ],
            LEAD: [
                spawn("Coder", "build it", "c1"),
                *[text(REPORT)] * 3,
                spawn("UI designer", "review the page", "u1"),
                *[text("The UI review found nothing.")] * 3,
            ],
            "Coder": [step(write("a.py", "a\n")), text("built")],
            "UI designer": [text(NONE)],
        }
    )
    cid, run_id = manual(client, project_dir, (teams_of(client)["Web app"], spec_build_ui(client)))
    assert row(wait_run(client, cid, run_id))["status"] == "done"
    then = client.post(
        f"/api/conversations/{cid}/messages",
        json={"content": "now do the UI review too"},
        headers={"Origin": "http://127.0.0.1:8790"},
    ).json()["run"]["id"]
    snap = wait_run(client, cid, then)
    state = row(snap)
    assert state["run_id"] == then and state["status"] == "done", state
    assert [status for status, _said in by_call(snap)[-2:]] == ["succeeded"] * 2, by_call(snap)
    assert state["why"] == "Write the spec and Build it were not run as steps", state["why"]


# --- 5. two steps' roles in one reply ----------------------------------------------------------


def test_two_steps_roles_in_one_reply_the_one_in_no_step_is_said(
    make_client, wait_run, project_dir
):
    # (Its reply's agents open at once, in no order: the first the row takes moves it - or not -
    # and the other is the row's agent in no step, said beside the step of its role.)
    client, _model = make_client(
        {
            "Lead": [spawn(LEAD, "the user's message", "l1"), text("done")],
            LEAD: [
                step(
                    call("spawn_agent", {"role": "Spec writer", "task": "spec"}, "s1"),
                    call("spawn_agent", {"role": "Coder", "task": "build"}, "c1"),
                ),
                *[text(REPORT)] * 3,
            ],
            "Spec writer": [text("the spec")],
            "Coder": [step(write("a.py", "a\n")), text("built")],
        }
    )
    cid, run_id = manual(client, project_dir, (teams_of(client)["Web app"], spec_build_ui(client)))
    snap = wait_run(client, cid, run_id)
    state, stepped = row(snap), {name for _part, names in passes(snap) for name in names}
    assert len(stepped) == 1, passes(snap)
    (other,) = {"Spec writer", "Coder"} - stepped
    assert f"{other} worked outside it" in state["why"], state["why"]
    if other == "Coder":  # (told so where Build it comes next - not only "open Coder")
        said = next(said for status, said in by_call(snap) if "Next: Build it" in said)
        assert "Coder already worked in its role, outside the step" in said, said


# --- 6. a step passed over twice is named once -------------------------------------------------


def test_a_step_passed_over_in_two_rounds_is_named_once():
    drawn = RecipeGraph.model_validate(
        graph(
            [
                part("a", "A", {"role": "Debugger"}),
                part("b", "B", {"role": "Coder"}),
                part("c", "C", {"role": "Reviewer"}, done_when="no_findings"),
                part("d", "D", {"role": "Tester"}),
            ],
            [("start", "a"), ("a", "b"), ("b", "c"), ("c", "d"), ("d", "end")],
            loops=[{"from": "c", "to": "a", "rounds": 2}],
        )
    )
    state = recipe_run.begin(drawn, "r", "Loop", lambda s: [(s.who.role,)])
    for agent, found in (("r1", True), ("r2", False)):
        recipe_moves.moves(state, "Reviewer")
        entry = recipe_run.opened(state, agent, "Reviewer")
        entry["ok"], entry["found"] = True, found
        recipe_run.advance(state)
    recipe_run.opened(state, "t1", "Tester")["ok"] = True
    recipe_run.advance(state)
    assert state["status"] == "done"
    assert state["why"] == "A and B were not run as steps", state["why"]


# --- 7. a step one agent of ran was not finished -----------------------------------------------


def test_a_step_its_lead_left_half_done_was_not_finished_as_a_step():
    drawn = RecipeGraph.model_validate(
        graph(
            [
                part("code", "Code review", {"role": "Reviewer"}, group="checks"),
                part("tests", "Test it", {"role": "Tester"}, group="checks"),
                part("ship", "Ship it", {"role": "Coder"}),
            ],
            [("start", "checks"), ("checks", "ship"), ("ship", "end")],
            groups=[{"id": "checks", "name": "Checks"}],
        )
    )
    state = recipe_run.begin(drawn, "r", "Half", lambda s: [(s.who.role,)])
    recipe_run.opened(state, "r1", "Reviewer")["ok"] = True
    recipe_run.reported(state)
    assert state["why"] == ("Checks was not finished as a step; Ship it was not run as a step"), (
        state["why"]
    )
