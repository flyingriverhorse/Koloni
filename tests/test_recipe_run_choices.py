"""B-173 (live): the user's choice on a card - "Only with the Reviewer" - narrows an "all at once"
step to the roles it names; what answer chooses, and when. Out of `test_recipe_run_scenarios` (its
size), run as it is: under the team's lead (T1, `k-tarif-lider`)."""

from tests.conftest import ready_recipe as recipe_named
from tests.test_chat_flow import text
from tests.test_chat_teams_scenarios import teams_of
from tests.test_parallel import until
from tests.test_recipe_run_scenarios import FOUND, LEAD, NONE, answer, asked, by_call, made, row
from tests.test_recipes_scenarios import graph
from tests.test_recipes_scenarios import step as part
from tests.test_spawn import begin, call, opens, spawn, step


def test_the_users_choice_on_a_card_of_some_of_an_all_at_once_steps_roles_opens_only_those(
    make_client, wait_run, project_dir
):
    # B-173 (live): the user chose "Only with the Reviewer", and the Review only recipe's "all at
    # once" step still opened the Reviewer, the Security reviewer and the UI designer (≈42k tokens).
    client, _model = make_client(
        {
            # (the Orchestrator asks, then opens the lead: a lead running its recipe asks the
            # user nothing - B-202)
            "Lead": [
                step(
                    call(
                        "ask_user",
                        {
                            "question": "Who reviews cart.py?",
                            "options": ["Only with the Reviewer", "All three"],
                        },
                        "q1",
                    )
                ),
                *opens(LEAD),
            ],
            LEAD: [spawn("Reviewer", "review cart.py", "r1"), text("reviewed")],
            "Reviewer": [text(NONE)],
            "Security reviewer": [text(NONE)],
            "UI designer": [text(NONE)],
        }
    )
    web = teams_of(client)["Web app"]
    cid, run_id = begin(
        client,
        project_dir,
        mode="full_auto",
        spawn_approval="never",
        teams_mode="manual",
        teams=[{"team_id": web["id"], "recipe_id": recipe_named(client, "Review only")["id"]}],
    )
    answer(client, asked(until(client, cid, asked)), "Only with the Reviewer")
    snap = wait_run(client, cid, run_id)
    assert [a["role_name"] for a in snap["agents"] if a["depth"] == 2] == ["Reviewer"]
    assert not [c for c in by_call(snap) if c[0] == "failed"]
    # Done without the places the user left out: to its end, which reports - and says so, on the
    # strip and to the Lead (no silent ✓).
    assert row(snap)["status"] == "done"
    assert [s["left_out"] for s in row(snap)["steps"]] == [["Security review", "UI review"], []]
    told = next(t["result"] for t in snap["tool_calls"] if t["provider_call_id"] == "r1")
    assert "Left out by the user's choice: Security review, UI review." in told


def test_a_choice_that_names_a_role_not_opened_leaves_the_step_as_drawn(
    make_client, wait_run, project_dir
):
    # (B-173's limit: "not" is not read. "Without the UI designer" names only the UI designer - the
    # Reviewer opened is not of it: the step opens all its roles, never only the one left out.)
    client, _model = make_client(
        {
            "Lead": [
                step(
                    call(
                        "ask_user",
                        {
                            "question": "Who reviews cart.py?",
                            "options": ["Without the UI designer", "All three"],
                        },
                        "q1",
                    )
                ),
                *opens(LEAD),
            ],
            LEAD: [spawn("Reviewer", "review cart.py", "r1"), text("reviewed")],
            "Reviewer": [text(NONE)],
            "Security reviewer": [text(NONE)],
            "UI designer": [text(NONE)],
        }
    )
    web = teams_of(client)["Web app"]
    cid, run_id = begin(
        client,
        project_dir,
        mode="full_auto",
        spawn_approval="never",
        teams_mode="manual",
        teams=[{"team_id": web["id"], "recipe_id": recipe_named(client, "Review only")["id"]}],
    )
    answer(client, asked(until(client, cid, asked)), "Without the UI designer")
    snap = wait_run(client, cid, run_id)
    assert sorted(a["role_name"] for a in snap["agents"] if a["depth"] == 2) == [
        "Reviewer",
        "Security reviewer",
        "UI designer",
    ]
    assert row(snap)["status"] == "done"


# --- B-173's review: which answer chooses -----------------------------------------------------

CHOOSE = ["Only with the Reviewer", "All three"]


def choose(id="q1", options=CHOOSE):
    return step(call("ask_user", {"question": "Who reviews cart.py?", "options": options}, id))


def review_only(client, project_dir):
    web = teams_of(client)["Web app"]
    return begin(
        client,
        project_dir,
        mode="full_auto",
        spawn_approval="never",
        teams_mode="manual",
        teams=[{"team_id": web["id"], "recipe_id": recipe_named(client, "Review only")["id"]}],
    )


def reviewers(snap, depth=2):
    """The roles opened at `depth`, sorted: 2 under the team's lead."""
    return sorted(a["role_name"] for a in snap["agents"] if a["depth"] == depth)


ALL_THREE = ["Reviewer", "Security reviewer", "UI designer"]
EVERY_REVIEW = {
    "Reviewer": [text(NONE)],
    "Security reviewer": [text(NONE)],
    "UI designer": [text(NONE)],
}


def test_a_later_all_three_undoes_an_earlier_only_the_reviewer(make_client, wait_run, project_dir):
    client, _model = make_client(
        {
            "Lead": [
                choose("q1"),
                choose("q2"),
                *opens(LEAD),
            ],
            LEAD: [spawn("Reviewer", "review cart.py", "r1"), text("reviewed")],
            **EVERY_REVIEW,
        }
    )
    cid, run_id = review_only(client, project_dir)
    answer(client, asked(until(client, cid, asked)), "Only with the Reviewer")
    answer(
        client,
        asked(until(client, cid, lambda s: asked(s) and asked(s)["id"] != "q1" and asked(s))),
        "All three",
    )
    assert reviewers(wait_run(client, cid, run_id)) == ALL_THREE


def test_an_answer_the_lead_gave_for_the_user_does_not_narrow(make_client, wait_run, project_dir):
    from app.db.models import Question
    from tests.conftest import Gate

    held = Gate()
    client, _model = make_client(
        {
            "Lead": [
                choose(),
                *opens(LEAD),
            ],
            LEAD: [held.step(spawn("Reviewer", "review cart.py", "r1")), text("reviewed")],
            **EVERY_REVIEW,
        }
    )
    cid, run_id = review_only(client, project_dir)
    card = asked(until(client, cid, asked))
    answer(client, card, "Only with the Reviewer")
    held.wait_partial()
    # (As K-vekil-karar puts it on record when the Lead answers for the user, who was away.)
    with client.app.state.runner._factory() as session:
        session.get_one(Question, card["id"]).lead_why = "The user is away."
        session.commit()
    held.release()
    assert reviewers(wait_run(client, cid, run_id)) == ALL_THREE


def build_and_review(client):
    """Build it, then a Reviewer and a Security reviewer at once, back to the build at most once."""
    return made(
        client,
        "Build and review",
        graph(
            [
                part("build", "Build it", {"role": "Coder"}),
                part(
                    "code",
                    "Code review",
                    {"role": "Reviewer"},
                    group="reviews",
                    done_when="no_findings",
                ),
                part(
                    "security",
                    "Security review",
                    {"role": "Security reviewer"},
                    group="reviews",
                    done_when="no_findings",
                ),
            ],
            [("start", "build"), ("build", "reviews"), ("reviews", "end")],
            loops=[{"from": "reviews", "to": "build", "rounds": 1}],
            groups=[{"id": "reviews", "name": "Reviews"}],
            ends=[{"id": "end", "then": "report"}],
        ),
    )


def test_a_card_answered_before_the_step_was_come_to_does_not_narrow_it(
    make_client, wait_run, project_dir
):
    client, _model = make_client(
        {
            "Lead": [
                choose(options=["Only with the Reviewer", "Both"]),
                *opens(LEAD),
            ],
            LEAD: [
                spawn("Coder", "build it", "c1"),
                spawn("Reviewer", "review it", "r1"),
                text("done"),
            ],
            "Coder": [text("built")],
            "Reviewer": [text(NONE)],
            "Security reviewer": [text(NONE)],
        }
    )
    web = teams_of(client)["Web app"]
    cid, run_id = begin(
        client,
        project_dir,
        mode="full_auto",
        spawn_approval="never",
        teams_mode="manual",
        teams=[{"team_id": web["id"], "recipe_id": build_and_review(client)["id"]}],
    )
    # (Asked before the lead was opened, for the build, its first step: not a choice for the reviews.)
    answer(client, asked(until(client, cid, asked)), "Only with the Reviewer")
    assert reviewers(wait_run(client, cid, run_id)) == ["Coder", "Reviewer", "Security reviewer"]


def reviews_fix_check(client):
    """A Reviewer and a Security reviewer at once, then the fix, then a check - back to the
    reviews at most once."""
    return made(
        client,
        "Reviews, fix, check",
        graph(
            [
                part("code", "Code review", {"role": "Reviewer"}, group="reviews"),
                part("security", "Security review", {"role": "Security reviewer"}, group="reviews"),
                part("fix", "Fix it", {"role": "Coder"}),
                part("check", "Check it", {"role": "Tester"}, done_when="no_findings"),
            ],
            [("start", "reviews"), ("reviews", "fix"), ("fix", "check"), ("check", "end")],
            loops=[{"from": "check", "to": "reviews", "rounds": 1}],
            groups=[{"id": "reviews", "name": "Reviews"}],
            ends=[{"id": "end", "then": "report"}],
        ),
    )


def test_a_loop_round_back_to_the_step_does_not_keep_its_narrowing(
    make_client, wait_run, project_dir
):
    # (The card is answered at the row's first step, before its lead opens - a lead running its
    # recipe asks the user nothing, B-202; the loop comes back to that step as drawn.)
    client, _model = make_client(
        {
            "Lead": [choose(options=["Only with the Reviewer", "Both"]), *opens(LEAD)],
            LEAD: [
                spawn("Reviewer", "review it", "r1"),
                spawn("Coder", "fix it", "c1"),
                spawn("Tester", "check it", "t1"),
                step(
                    call("spawn_agent", {"role": "Reviewer", "task": "review it again"}, "r3"),
                    call("spawn_agent", {"role": "Security reviewer", "task": "again"}, "s1"),
                ),
                spawn("Coder", "fix it again", "c2"),
                spawn("Tester", "check it again", "t2"),
                text("done"),
            ],
            "Reviewer": [text(NONE)],
            "Coder": [text("fixed")],
            "Tester": [text(FOUND)],
            "Reviewer 2": [text(NONE)],
            "Security reviewer": [text(NONE)],
            "Coder 2": [text("fixed again")],
            "Tester 2": [text(NONE)],
        }
    )
    web = teams_of(client)["Web app"]
    cid, run_id = begin(
        client,
        project_dir,
        mode="full_auto",
        spawn_approval="never",
        teams_mode="manual",
        teams=[{"team_id": web["id"], "recipe_id": reviews_fix_check(client)["id"]}],
    )
    answer(client, asked(until(client, cid, asked)), "Only with the Reviewer")
    snap = wait_run(client, cid, run_id)
    # Round one, the Reviewer alone; round two, as drawn (its two opened at once: in no order).
    opened = [a["role_name"] for a in snap["agents"] if a["depth"] == 2]
    assert opened[:3] == ["Reviewer", "Coder", "Tester"], by_call(snap)
    assert sorted(opened[3:5]) == ["Reviewer", "Security reviewer"], by_call(snap)
    assert opened[5:] == ["Coder", "Tester"], by_call(snap)
    assert [s["left_out"] for s in row(snap)["steps"]] == [[], [], [], []]
