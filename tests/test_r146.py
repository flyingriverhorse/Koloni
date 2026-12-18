"""K-r146: REA's R146 - once a recipe has ended in a turn, its lead may open an agent outside it
for a small follow-up (a finding the recipe left). (T2: no Ready for you card at its end - its Take
in and Fix the findings are gone.)"""

from tests.test_chat_flow import text
from tests.test_chat_teams_scenarios import teams_of
from tests.test_claim_scenarios import write
from tests.test_dal_takim import repo  # noqa: F401  (a fixture)
from tests.test_recipe_run_scenarios import FOUND, build_review_ship, by_call, manual, row
from tests.test_spawn import call, spawn, step, under
from tests.test_take_in_scenarios import LONG
from tests.test_take_in_tool import take

LEAD = "Web app lead"


SCRIPTS = {
    "Coder": [step(write("greet.py", "print('Helo')\n")), text("built")],
    "Coder 2": [text("still Helo")],
    "Coder 3": [step(write("greet.py", "print('Hello')\n")), text("fixed")],
    "Reviewer": [text(FOUND)],
    "Reviewer 2": [text(FOUND)],
}
RECIPE = [
    spawn("Coder", "build", "c1"),
    spawn("Reviewer", "review", "r1"),
    step(call("spawn_agent", {"role": "Coder", "task": "fix", "findings_from": "Reviewer"}, "c2")),
    spawn("Reviewer", "review", "r2"),
]


def test_after_its_recipe_ends_the_lead_opens_a_coder_outside_it(
    make_client,
    wait_run,
    repo,  # noqa: F811
):
    # R146 (live): "the recipe has ended and Coder is not offered in this step" - Ask for changes
    # was the only way to a one-line finding.
    # (a git project: the lead works on its branch, every agent it opens in its worktree, and the
    # Orchestrator takes the lead's work in once it reports)
    lead = [*RECIPE, spawn("Coder", "fix the finding left in greet.py", "c3"), text("done")]
    orchestrator = [spawn(LEAD, "the user's message", "l1"), take(LEAD), text("in")]
    client, _model = make_client({"Lead": orchestrator, LEAD: lead, **SCRIPTS})
    cid, run_id = manual(client, repo, (teams_of(client)["Web app"], build_review_ship(client)))
    snap = wait_run(client, cid, run_id, timeout=3 * LONG)
    assert row(snap)["status"] == "done"
    status, said = by_call(snap)[-1]
    assert status == "succeeded" and "not in the project" not in said, said
    taken = next(t for t in snap["tool_calls"] if t["name"] == "take_in")
    assert taken["status"] == "succeeded" and taken["result"].startswith("MERGED"), taken
    # (its work is its lead's, as every step's: one card, the lead's branch's)
    coder = next(a for a in snap["agents"] if a["name"] == "Coder 3")
    assert coder["copy"]["state"] == "parent"  # (in its lead's worktree)
    assert (repo / "greet.py").read_text() == "print('Hello')\n"
    assert [m["status"] for m in snap["merges"]] == ["applied"]


def test_a_role_its_step_does_not_name_opens_outside_the_step_and_the_strip_shows_so(
    make_client, wait_run, project_dir
):
    # (Until k-tarif a running recipe's step was the door: "the Reviewer role is not one of its
    # roles now". Now the recipe is the lead's instructions - the Reviewer opens, as the row's agent
    # in no step, with the reason the lead gave in its task; the steps run on, the strip and its
    # passes as they ran.)
    lead = [
        spawn("Reviewer", "a first look before the build, to know the code", "r0"),
        *RECIPE[:2],
        step(
            call(
                "spawn_agent", {"role": "Coder", "task": "fix", "findings_from": "Reviewer 2"}, "c2"
            )
        ),
        RECIPE[3],
    ]
    scripts = {
        **SCRIPTS,
        "Reviewer": [text("Looks fine.\n\nFindings: none")],
        "Reviewer 2": [text(FOUND)],
        "Reviewer 3": [text(FOUND)],
    }
    client, model = make_client({**under(LEAD, {"Lead": [*lead, text("done")]}), **scripts})
    cid, run_id = manual(
        client, project_dir, (teams_of(client)["Web app"], build_review_ship(client))
    )
    snap = wait_run(client, cid, run_id)
    first = by_call(snap)[1]  # (the lead's first: the Orchestrator's opened it)
    assert first[0] == "succeeded" and "not one of its roles" not in first[1], first
    names = {a["id"]: a["name"] for a in snap["agents"]}
    away = next(a for a in snap["agents"] if a["name"] == "Reviewer")
    assert "to know the code" in away["task"]  # (the lead's reason, on its record)
    state = row(snap)
    assert away["id"] in state["agents"]  # (the row's agent...)
    assert all(away["id"] not in one["agents"] for one in state["passes"])  # (...of no step)
    assert [(p["part"], [names[a] for a in p["agents"]]) for p in state["passes"]] == [
        ("build", ["Coder"]),
        ("review", ["Reviewer 2"]),
        ("build", ["Coder 2"]),
        ("review", ["Reviewer 3"]),
    ]
    assert [one["id"] for one in state["steps"]] == ["build", "review", "ship", "end"]
    told = next(
        t["function"]["description"]
        for t in model.tool_args[1]
        if t["function"]["name"] == "spawn_agent"
    )
    assert "a role the step does not name" in told and "say what and why" in told


def test_steps_done_out_of_order_run_off_step_and_a_later_ask_me_is_not_asked(
    make_client, wait_run, project_dir
):
    # k-tarif, what the strip can and cannot follow: the lead leaves Build it unopened and opens
    # Review it's and Ship it's roles in turn. The row stays at Build it - those agents are the
    # row's, in no step -, the strip draws the three skipped when the lead ends, and Ship it's
    # drawn Ask me is never asked: nothing opened it as its step. (Reported to the owner: a
    # departure past an Ask me step goes by it.)
    from tests.test_recipe_run_scenarios import made
    from tests.test_recipes_scenarios import graph
    from tests.test_recipes_scenarios import step as part

    lead = [
        spawn("Reviewer", "review", "r1"),
        spawn("Tester", "ship", "t1"),
        text("done: no build was needed"),
        text("done: no build was needed"),  # (told the recipe's next step once, it ends)
    ]
    client, _model = make_client(
        {
            **under(LEAD, {"Lead": lead}),
            "Reviewer": [text("Looks fine.\n\nFindings: none")],
            "Tester": [text("shipped")],
        }
    )
    drawn = graph(
        [
            part("build", "Build it", {"role": "Coder"}),
            part("review", "Review it", {"role": "Reviewer"}),
            part("ship", "Ship it", {"role": "Tester"}, ask_me=True),
        ],
        [("start", "build"), ("build", "review"), ("review", "ship"), ("ship", "end")],
    )
    cid, run_id = manual(
        client, project_dir, (teams_of(client)["Web app"], made(client, "Out", drawn))
    )
    snap = wait_run(client, cid, run_id)
    state = row(snap)
    assert state["passes"] == [], state
    assert [s["state"] for s in state["steps"]] == ["skipped", "skipped", "skipped", "next"]
    assert (
        "Build it and Review it and Ship it (its Ask me not asked) were not run as steps"
        in state["why"]
    ), state["why"]
    assert not [q for q in snap["questions"] if "Ship it" in q["question"]]  # (not asked)
    # (Its lead was told which step is the user's approval, and how to leave the order past it.)
    lead_task = next(a["task"] for a in snap["agents"] if a["name"] == LEAD)
    assert "Ship it (Tester) · Ask me: the user approves its work before it goes on" in lead_task
    told = next(
        t["function"]["description"]
        for t in _model.tool_args[1]
        if t["function"]["name"] == "spawn_agent"
    )
    assert "An Ask me step is the user's own approval" in told
