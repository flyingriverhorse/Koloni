"""k-soru-2's review: a recipe's LAST step marked Ask the Orchestrator. Its row is done as the step
ends (as any row at its end), but the strip marks the step "asking the Orchestrator" till the lead's
question is over, and its role may be opened again - "write it again" - till the lead ends, though it
is in none of the chat's teams (seen: "the Spec writer role is neither in nor the lead of any of this
chat's teams", every step ✓ and no mark while the question waited). A marked step its lead went past
without asking says so in the row's why (`recipe_run.NOT_ASKED`)."""

from app.agent import ASK_ME_LAST
from app.db.models import ConversationTeam
from tests.conftest import Gate
from tests.test_chat_flow import text
from tests.test_chat_teams_scenarios import teams_of
from tests.test_claim_scenarios import write
from tests.test_parallel import until
from tests.test_question_to_orchestrator import when
from tests.test_recipe_run_scenarios import LEAD, approves, asks_approval, made, row, strip
from tests.test_recipes_scenarios import graph
from tests.test_recipes_scenarios import step as part
from tests.test_spawn import begin, spawn, step


def spec_last(client):
    return made(
        client,
        "Spec last",
        graph(
            [
                part("build", "Build it", {"role": "Coder"}),
                part("spec", "Write the spec", {"role": "Spec writer"}, ask_me=True),
            ],
            [("start", "build"), ("build", "spec"), ("spec", "end")],
        ),
    )


def run_it(client, project_dir, recipe):
    return begin(
        client,
        project_dir,
        mode="full_auto",
        spawn_approval="never",
        teams_mode="manual",
        teams=[{"team_id": teams_of(client)["Web app"]["id"], "recipe_id": recipe["id"]}],
    )


def at_question(held):
    """True once the lead's question waits with the Orchestrator; its row's strip then, kept."""

    def check():
        runner = held["client"].app.state.runner
        if not any(not one.future.done() for one in runner._to_lead.values()):
            return False
        if "strip" not in held:
            with held["client"].app.state.session_factory() as session:
                state = session.query(ConversationTeam).one().state or {}
            held["strip"] = (
                state.get("status"),
                [(s["id"], s["state"], s.get("asks")) for s in state.get("steps", [])],
            )
        return True

    return check


def lead_script(again: bool):
    return [
        spawn("Coder", "build it", "c1"),
        spawn("Spec writer", "write the spec", "s1"),
        asks_approval(),
        *([spawn("Spec writer", "write the spec again", "s2")] if again else []),
        text("done"),
    ]


def test_a_last_step_marked_shows_asking_and_is_done_again_when_not_approved(
    make_client, wait_run, project_dir
):
    held: dict = {}
    client, _model = make_client(
        {
            "Lead": [
                spawn(LEAD, "the user's message", "l1"),
                when(at_question(held), approves(words="Not approved: write it again.")),
                text("its lead goes on"),
                text("its lead reports"),
            ],
            LEAD: lead_script(again=True),
            "Spec writer": [text("the spec")],
            "Spec writer 2": [text("the spec again")],
            "Coder": [step(write("a.py", "a\n")), text("built")],
        }
    )
    held["client"] = client
    cid, run_id = run_it(client, project_dir, spec_last(client))
    snap = wait_run(client, cid, run_id, timeout=30)
    # (while its question waits: the last step marked, though the row is at its end)
    assert held["strip"] == (
        "done",
        [("build", "done", False), ("spec", "done", True), ("end", "done", False)],
    ), held["strip"]
    spec = next(t for t in snap["tool_calls"] if t["provider_call_id"] == "s1")
    assert ASK_ME_LAST.format(step="Write the spec") in spec["result"], spec["result"]
    # (written again: the role, in none of the chat's teams, opened - no step of the row's)
    again = next(t for t in snap["tool_calls"] if t["provider_call_id"] == "s2")
    assert again["status"] == "succeeded", again["result"]
    agents = {a["name"]: a["status"] for a in snap["agents"]}
    assert agents.get("Spec writer 2") == "completed", agents
    state = row(snap)
    assert (state["status"], state["why"]) == ("done", None), state
    assert [s.get("asks") for s in state["steps"]] == [False, False, False], state["steps"]


def test_a_last_step_approved_ends_its_row_done_with_no_mark_left(
    make_client, wait_run, project_dir
):
    held: dict = {}
    client, _model = make_client(
        {
            "Lead": [
                spawn(LEAD, "the user's message", "l1"),
                when(at_question(held), approves()),
                text("its lead goes on"),
                text("its lead reports"),
            ],
            LEAD: lead_script(again=False),
            "Spec writer": [text("the spec")],
            "Coder": [step(write("a.py", "a\n")), text("built")],
        }
    )
    held["client"] = client
    cid, run_id = run_it(client, project_dir, spec_last(client))
    snap = wait_run(client, cid, run_id, timeout=30)
    assert held["strip"][1][1] == ("spec", "done", True), held["strip"]
    state = row(snap)
    assert (state["status"], state["why"]) == ("done", None), state
    assert strip(state) == [("build", "done", 0), ("spec", "done", 0), ("end", "done", 0)]
    assert not any(s.get("asks") for s in state["steps"]), state["steps"]


def test_a_last_step_its_lead_never_asked_about_says_so_in_the_why(
    make_client, wait_run, project_dir
):
    client, _model = make_client(
        {
            "Lead": [spawn(LEAD, "the user's message", "l1"), text("done")],
            LEAD: [
                spawn("Coder", "build it", "c1"),
                spawn("Spec writer", "write the spec", "s1"),
                text("done, unasked"),
            ],
            "Spec writer": [text("the spec")],
            "Coder": [step(write("a.py", "a\n")), text("built")],
        }
    )
    cid, run_id = run_it(client, project_dir, spec_last(client))
    snap = wait_run(client, cid, run_id, timeout=30)
    state = row(snap)
    assert (state["status"], state["why"]) == (
        "done",
        "Write the spec: the Orchestrator was not asked",
    ), state
    assert not any(s.get("asks") for s in state["steps"]), state["steps"]


def test_a_stop_before_the_lead_asks_says_no_question_was_skipped(
    make_client, wait_run, project_dir
):
    # (Your Stop ended the work: the turn's end lets the approval go, and the row's why does not
    # read as the lead's omission - nobody went past the question.)
    gate = Gate()
    client, _model = make_client(
        {
            "Lead": [spawn(LEAD, "the user's message", "l1"), text("never")],
            LEAD: [
                spawn("Coder", "build it", "c1"),
                spawn("Spec writer", "write the spec", "s1"),
                gate.step(text("never")),
            ],
            "Spec writer": [text("the spec")],
            "Coder": [step(write("a.py", "a\n")), text("built")],
        }
    )
    cid, run_id = run_it(client, project_dir, spec_last(client))
    gate.wait_partial()
    done = until(client, cid, lambda s: (row(s) or {}).get("status") == "done", timeout=10)
    # (no mark before anyone asks: the lead has not asked yet)
    assert not any(s.get("asks") for s in row(done)["steps"]), row(done)["steps"]
    assert client.post(f"/api/runs/{run_id}/cancel").status_code == 202
    snap = wait_run(client, cid, run_id, timeout=30)
    gate.release()
    state = row(snap)
    assert not any(s.get("asks") for s in state["steps"]), (state["steps"], state["why"])
    assert "the Orchestrator was not asked" not in (state["why"] or ""), state
