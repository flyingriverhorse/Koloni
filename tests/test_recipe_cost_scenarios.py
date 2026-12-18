"""Tarif maliyeti T0: how many agents each recipe opens, from its drawing - the fewest, where no
review finds a problem (`recipe_run.least`), and the most, every loop's rounds spent
(`recipe_run.cap`) - is on every recipe the list gives (`RecipeOut.agents`). The ready recipes'
numbers and a 2-line fix through the ready Bugfix are pinned: a budget a recipe change meets on
CI. T1 thinned Bugfix to Reproduce it -> Fix it -> Checks; T3 (0195) thinned Feature to Write the
spec -> Build it -> UI review, Model change and Pipeline change to their own checks. (T2: KOLONİ's
fix round and the user's Ask for changes at a recipe's end are gone, with `recipe_run.back_to`.)
A fake model and a scripted executor."""

import json

import pytest

from app.shapes.schemas import RecipeGraph
from app.teams import recipe_run
from app.teams.recipes import KEPT
from tests.conftest import naming
from tests.fakes import ScriptedExecutor
from tests.test_chat_flow import text
from tests.test_chat_teams_scenarios import OWN, former, teams_of
from tests.test_claim_scenarios import write
from tests.test_recipe_proof_scenarios import (
    PASSED,
    PYTEST,
    REPRO,
    REPRODUCES,
    bugfix_run,
    opened,
)
from tests.test_recipe_run_scenarios import approves, asks_approval, by_call, row
from tests.test_recipes_scenarios import SMALL, graph, listed
from tests.test_recipes_scenarios import step as part
from tests.test_spawn import begin, call, opens, spawn, step

BACKEND, WEB = "Backend / API lead", "Web app lead"  # (they run their teams' recipes: T1)

# Each ready recipe's (least, most), from the migrated drawings - a team's experts step one.
COUNTS = {
    "Feature": (3, 7),
    "Bugfix": (2, 2),
    "Review only": (3, 3),
    "Integration": (5, 9),
    "Quality check": (3, 8),
    "Model change": (4, 10),
    "Pipeline change": (2, 6),
    "Infra change": (4, 10),
    "Docs": (2, 6),
    "Research": (2, 2),
    "Spec": (2, 2),
    "Analysis": (2, 2),
    "Upkeep": (2, 7),
    "Evolve": (3, 12),
}


# The Orchestrator's way through the thin Bugfix: Reproduce it, Fix it, then its answer.
THIN = [
    spawn("Debugger", "reproduce the crash", "d1"),
    spawn("Coder", "fix it", "c0"),
    text("done"),
]


def fixed(body="def calc(x):\n    return 1 / x if x else 0\n"):
    return [step(write("calc.py", body)), text("fixed")]


def every_ready(client) -> dict:
    """Each ready recipe as the list gives it, by name: the ones a fresh install leaves out (0209)
    added first."""
    assert client.post("/api/recipes/ready", headers=OWN).status_code == 200
    return {r["name"]: r for r in listed(client)["recipes"] if r["ready"]}


def test_every_ready_recipe_says_the_fewest_and_most_agents_it_opens(make_client):
    client, _model = make_client([])
    # (Those not here yet say theirs as More ready recipes lists them.)
    gone = {r["name"]: r["agents"] for r in listed(client)["ready_gone"]}
    ready = {name: r["agents"] for name, r in every_ready(client).items()}
    assert ready == {name: {"least": a, "most": b} for name, (a, b) in COUNTS.items()}
    assert gone == {name: ready[name] for name in COUNTS if name not in KEPT}


def test_least_counts_a_role_step_once_and_leaves_out_empty_slots_and_problem_steps():
    drawn = RecipeGraph.model_validate(
        graph(
            [
                part("build", "Build it", {"role": "Coder", "most": 3}),
                part("check", "Check it", {"role": "Tester"}, done_when="no_findings"),
                part("fix", "Fix it", {"role": "Debugger"}, when="problem"),
                part("look", "Look", {"role": "Reviewer"}),
                part("talk", "Talk", {"room": ["Coder", "Reviewer"]}),
            ],
            [
                ("start", "build"),
                ("build", "check"),
                ("check", "fix"),
                ("fix", "look"),
                ("look", "talk"),
                ("talk", "end"),
            ],
        )
    )
    slots = recipe_run.slot_map(drawn, recipe_run.drawn)
    # (Build it may split its work in three, or not; Fix it runs only on a problem.)
    assert (recipe_run.least(drawn, slots), recipe_run.cap(drawn, slots)) == (5, 8)
    # The Reviewer switched off (an empty slot) and nobody to fill Talk (no slot): none of theirs.
    off = {**slots, "look": [["look", []]], "talk": []}
    assert (recipe_run.least(drawn, off), recipe_run.cap(drawn, off)) == (2, 5)


def test_a_folder_recipe_that_leads_nowhere_has_no_count(make_client, project_dir):
    client, _model = make_client([])
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    folder = project_dir / ".koloni" / "recipes"
    folder.mkdir(parents=True)
    nowhere = {**SMALL, "arrows": [{"from": "start", "to": "a"}]}  # (read, never checked to run)
    for name, drawn in (("small", SMALL), ("nowhere", nowhere)):
        (folder / f"{name}.json").write_text(
            json.dumps({"name": name, "graph": drawn}), encoding="utf-8"
        )
    mine = {r["id"]: r["agents"] for r in listed(client, project_id=pid)["recipes"] if r["file"]}
    assert mine == {"small": {"least": 2, "most": 6}, "nowhere": None}


@pytest.mark.no_po  # (the Scout's request would be one more call)
def test_a_two_line_fix_through_bugfix_opens_two_agents_and_asks_the_lead_three_times(
    make_client, wait_run, project_dir
):
    # The budget (T1: before, 4 agents and 5 calls). (T2: no end check of KOLONİ's at a recipe's
    # end - its tests ran by the Debugger and the Coder.)
    make_client = naming(make_client, project_dir, PYTEST)
    # (and Take in's check of the Debugger's own test, tests/test_repro.py - 0.1.7; a fourth run
    # would find no script)
    executor = ScriptedExecutor([REPRO, PASSED, PASSED])
    client, model = make_client(
        {"Lead": opens(BACKEND), BACKEND: THIN, "Debugger": list(REPRODUCES), "Coder": fixed()},
        executor=executor,
    )
    cid, run_id = bugfix_run(client, project_dir, ready=True)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert opened(snap, 2) == ["Debugger", "Coder"], by_call(snap)
    assert len(snap["agents"]) == 4, by_call(snap)  # (the Lead, its team's lead and its two)
    assert len(model.calls_of[BACKEND]) == 3  # (two spawn_agent calls, then the answer)
    assert len(model.calls_of["Lead"]) == 2  # (it opens the lead, then answers)
    assert row(snap)["status"] == "done"


# --- KOLONİ's own look at the thin Bugfix's end (review of T1: once, as PR #24 has it) ---------

BIG = "".join(f"x{i} = {i}\n" for i in range(90))
BIG2 = "".join(f"y{i} = {i}\n" for i in range(90))


@pytest.mark.no_po
def test_a_steps_suggestions_reach_the_next_step_by_findings_from(
    make_client, wait_run, project_dir
):
    # (CL-345: the thin Bugfix's Lead handing the Debugger's findings to Fix it was refused -
    # "left suggestions only - they are the user's": no step's brief carries a step's report on,
    # so a recipe step's findings, suggestions too, are its handoff to the next - those for the
    # next step's role or for none, never another role's)
    from tests.test_spawn import call

    make_client = naming(make_client, project_dir, PYTEST)
    said = (
        "Reproduced: calc(2) crashes.\n\n## Findings\n"
        "- calc.py:2 divides by x with no check for 0 | kind: code | role: Coder | suggestion\n"
        "- the crash shows only with 0 | kind: code | role: none | suggestion\n"
        "- the README's example is wrong | kind: docs | role: Tester | suggestion"
    )
    lead = [
        spawn("Debugger", "reproduce the crash", "d1"),
        step(
            call(
                "spawn_agent",
                {"role": "Coder", "task": "fix it", "findings_from": "Debugger"},
                "c0",
            )
        ),
        text("done"),
    ]
    client, model = make_client(
        {
            "Lead": opens(BACKEND),
            BACKEND: lead,
            "Debugger": [*REPRODUCES[:2], text(said)],
            "Coder": fixed(),
        },
        # (and Take in's check of the Debugger's own test, tests/test_repro.py - 0.1.7)
        executor=ScriptedExecutor([REPRO, PASSED, PASSED]),
    )
    cid, run_id = bugfix_run(client, project_dir, ready=True)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert opened(snap, 2) == ["Debugger", "Coder"], by_call(snap)
    first = model.calls_of["Coder"][0][1]["content"]
    assert "divides by x with no check for 0" in first, first[-600:]
    assert "the crash shows only with 0" in first and "README" not in first, first[-600:]


@pytest.mark.no_po
def test_a_steps_suggestions_reach_no_step_its_arrow_does_not_go_to(
    make_client, wait_run, project_dir
):
    # (B-192 outside the handoff: a Reviewer's step before the Debugger's - its suggestions are
    # the user's, never Fix it's, the step after the next)
    from tests.test_recipe_run_scenarios import made
    from tests.test_spawn import begin, call

    said = (
        "Looked.\n\n## Findings\n"
        "- rename calc to divide | kind: code | role: Coder | suggestion\n\nVerdict: MERGE"
    )
    lead = [
        spawn("Reviewer", "look first", "r1"),
        spawn("Debugger", "trace it", "d1"),
        step(
            call(
                "spawn_agent",
                {"role": "Coder", "task": "fix it", "findings_from": "Reviewer"},
                "c0",
            )
        ),
        spawn("Coder", "fix it", "c1"),
        text("done"),
    ]
    client, model = make_client(
        {
            "Lead": opens(BACKEND),
            BACKEND: lead,
            "Reviewer": [text(said)],
            "Debugger": [text("reproduced")],
            "Coder": [text("fixed")],
        }
    )
    recipe = made(
        client,
        "Look, reproduce, fix",
        {
            **graph(
                [
                    part("look", "Look first", {"role": "Reviewer"}),
                    part("trace", "Trace it", {"role": "Debugger"}),
                    part("fix", "Fix it", {"role": "Coder"}),
                ],
                [("start", "look"), ("look", "trace"), ("trace", "fix"), ("fix", "end")],
            ),
            "checks": {"tests": False, "review": False},
        },
    )
    backend = former(client, "Backend / API")["Backend / API"]  # (a ready team until 0.1.10)
    cid, run_id = begin(
        client,
        project_dir,
        mode="full_auto",
        spawn_approval="never",
        teams_mode="manual",
        teams=[{"team_id": backend["id"], "recipe_id": recipe["id"]}],
    )
    snap = wait_run(client, cid, run_id)
    refused = [result for status, result in by_call(snap) if "findings_from" in (result or "")]
    assert refused and "left suggestions only" in refused[0], by_call(snap)
    assert all("rename calc" not in call[1]["content"] for call in model.calls_of["Coder"])


# --- the thin Feature (T3, 0195): Write the spec -> Build it -> UI review -> Checks -----------------

LOOKED = "Looked at its screens.\n\nChecked: read calc.py\n\nFindings: none"


def built(body="def calc(x):\n    return 1 / x if x else 0\n"):
    """The Coder's change with a test of it (KOLONİ asks for none - it is on in this module)."""
    test = "from calc import calc\n\n\ndef test_zero():\n    assert calc(0) == 0\n"
    return [step(write("calc.py", body), write("tests/test_calc.py", test, "w2")), text("built")]


def feature_lead(*more):
    """Its team lead's way through the thin Feature at Full auto - it asks the Orchestrator to
    approve the spec (Write the spec is marked Ask the Orchestrator) - then `more`, then its
    answer."""
    return [
        spawn("Spec writer", "write the spec", "s1"),
        asks_approval(),
        spawn("Coder", "build it", "c0"),
        spawn("UI designer", "look at its screens", "u0"),
        *more,
        text("done"),
    ]


def feature_run(client, project_dir):
    """The Web app team by its default, the ready Feature, at Full auto."""
    web = teams_of(client)["Web app"]
    return begin(
        client,
        project_dir,
        mode="full_auto",
        spawn_approval="never",
        teams_mode="manual",
        teams=[{"team_id": web["id"], "recipe_id": None}],
    )


# (it opens the lead, answers its question, ends its steps, then reads the lead's report)
LEAD_CALLS = 4


@pytest.mark.no_po
def test_a_small_feature_opens_three_agents_and_asks_the_lead_five_times(
    make_client, wait_run, project_dir
):
    # (Before T3 the same work opened six: its four reviews at once.)
    make_client = naming(make_client, project_dir, PYTEST)
    client, model = make_client(
        {
            # (k-soru-2: the lead's question for approval is the Orchestrator's to answer)
            "Lead": [*opens(WEB)[:1], approves(to=WEB), text("its lead goes on"), *opens(WEB)[1:]],
            WEB: feature_lead(),
            "Spec writer": [text("the spec")],
            "Coder": built(),
            "UI designer": [text(LOOKED)],
        },
        executor=ScriptedExecutor([PASSED] * 2),
    )
    cid, run_id = feature_run(client, project_dir)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert row(snap)["recipe"] == "Feature"
    assert opened(snap, 2) == ["Spec writer", "Coder", "UI designer"], by_call(snap)
    assert len(snap["agents"]) == 5, by_call(snap)  # (the Lead, its team's lead, its three)
    assert len(model.calls_of[WEB]) == 5  # (three spawn_agent calls, its question, its answer)
    assert len(model.calls_of["Lead"]) == LEAD_CALLS, model.calls_of["Lead"][-1][-1]
    assert row(snap)["status"] == "done"


LABEL = "Looked.\n\n## Findings\n- the button has no label | kind: code | role: Coder\n"


def look_lead(*more):
    """Build it, UI review (it finds), Build it again, UI review (it finds again): its one round
    spent; then `more`, then the Orchestrator's answer."""
    return [
        spawn("Coder", "build it", "c0"),
        spawn("UI designer", "look at it", "u0"),
        step(
            call(
                "spawn_agent",
                {"role": "Coder", "task": "fix it", "findings_from": "UI designer"},
                "c1",
            )
        ),
        spawn("UI designer", "look again", "u1"),
        *more,
        text("done"),
    ]


def look_run(client, project_dir, mode="full_auto"):
    """The Web app team by Build it -> UI review, back once - its Checks the tests and a review."""
    from tests.test_recipe_run_scenarios import made

    drawn = graph(
        [
            part("build", "Build it", {"role": "Coder"}),
            part("ui", "UI review", {"role": "UI designer"}, done_when="no_findings"),
        ],
        [("start", "build"), ("build", "ui"), ("ui", "end")],
        loops=[{"from": "ui", "to": "build", "rounds": 1}],
    )
    recipe = made(client, "Build and look", {**drawn, "checks": {"tests": True, "review": True}})
    return begin(
        client,
        project_dir,
        mode=mode,
        spawn_approval="never",
        teams_mode="manual",
        teams=[{"team_id": teams_of(client)["Web app"]["id"], "recipe_id": recipe["id"]}],
    )
