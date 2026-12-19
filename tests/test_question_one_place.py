"""k-soru-2: Ask the Orchestrator where the Orchestrator and its team's lead are both a CLI working with
its own tools (the stand-in Codex of `fake_codex_app_server.py`, no real CLI). The lead changes
nothing itself, so it works in the Orchestrator's own place (`_native_place`): the Orchestrator's
spawn waits for it - and a question of its line lets that wait go (`lead_questions.one_place`), as a
held spawn's, never `IN_REPLY` (seen: "it was told to ask in its reply", the row done unapproved)."""

import json

from app.agent.lead_questions import IN_REPLY, LEAD_ANSWER
from app.teams.team import quoted
from tests.test_chat_flow import text
from tests.test_chat_teams_scenarios import teams_of
from tests.test_claim_scenarios import write
from tests.test_dal_takim import repo  # noqa: F401 (a fixture)
from tests.test_native_agent import native_app  # noqa: F401 (its fixture)
from tests.test_parallel import until
from tests.test_question_to_orchestrator import lines
from tests.test_recipe_run_scenarios import LEAD, OWN, made, own_test, row, strip
from tests.test_recipes_scenarios import graph
from tests.test_recipes_scenarios import step as part
from tests.test_spawn import role_id, step
from tests.test_take_in_scenarios import needs_git

ASKS = "Is the spec approved?"


def asked_one_place(native_app, project_dir, answer, lead_script, orchestrator_does=()):
    """A native Orchestrator opens a native lead of a recipe whose first step is marked Ask the
    Orchestrator; the lead asks at it, and the Orchestrator answers `answer` with message_agent at
    once - in the same session, as its spawn_agent's answer tells it who asks. The chat, settled."""
    client, provider, _default = native_app(
        [
            {
                "koloni": "spawn_agent",
                "args": {"role": LEAD, "task": "LEADTASK the user's message"},
            },
            *orchestrator_does,
            {"koloni": "message_agent", "args": {"to": LEAD, "message": answer}},
            {"say": "At work."},
        ],
        default_steps={
            "Spec writer": [text("the spec")],
            "Spec writer 2": [text("the spec again")],
            "Coder": [step(write("a.py", "a\n")), text("built")],
        },
        task_scripts={"LEADTASK": lead_script},
        # (its step reading the lead's report: no second answer)
        later_script=[{"say": "Done."}],
        later_when=f"Message from {LEAD}",
    )
    opened = client.patch(
        f"/api/providers/{provider['id']}", json={"for_agents": True}, headers=OWN
    )
    assert opened.status_code == 200, opened.text
    local = next(p for p in client.get("/api/providers").json() if p["id"] != provider["id"])
    for name in ("Spec writer", "Coder"):
        client.patch(
            f"/api/roles/{role_id(client, name)}", json={"provider_id": local["id"]}, headers=OWN
        )
    recipe = made(
        client,
        "Spec first",
        graph(
            [
                part("spec", "Write the spec", {"role": "Spec writer"}, ask_me=True),
                part("build", "Build it", {"role": "Coder"}),
            ],
            [("start", "spec"), ("spec", "build"), ("build", "end")],
        ),
    )
    own_test(client, project_dir)
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}, headers=OWN).json()
    cid = client.post(f"/api/projects/{pid['id']}/conversations").json()["id"]
    patched = client.patch(
        f"/api/conversations/{cid}",
        json={
            "permission_mode": "full_auto",
            "provider_id": provider["id"],
            "lead_hands_code": False,
            "spawn_approval": "never",
            "teams_mode": "manual",
            "teams": [{"team_id": teams_of(client)["Web app"]["id"], "recipe_id": recipe["id"]}],
        },
        headers=OWN,
    )
    assert patched.status_code == 200, patched.text
    client.post(f"/api/conversations/{cid}/messages", json={"content": "build it"}, headers=OWN)
    # (Over once the Orchestrator read the lead's report - in its answer, or in one woken for it
    # where the lead outlived it, as in a git project: never a snapshot of the gap between.)
    return until(client, cid, read_the_report, timeout=60)


OVER = ("completed", "failed", "cancelled", "interrupted", "rejected")


def read_the_report(snap) -> bool:
    return (
        any(m["content"] == "Done." for m in snap["messages"])
        and all(r["status"] in OVER for r in snap["runs"])
        and all(a["status"] in OVER for a in snap["agents"])
    )


ASKS_THEN_BUILDS = [
    {"koloni": "spawn_agent", "args": {"role": "Spec writer", "task": "write the spec"}},
    {"koloni": "ask_user", "args": {"question": ASKS}},
    {"koloni": "spawn_agent", "args": {"role": "Coder", "task": "build it"}},
    {"say": "lead done"},
]


def calls(snap, name):
    return [t for t in snap["tool_calls"] if t["name"] == name]


def answered(snap, words):
    """The lead's ask_user had the Orchestrator's own answer - not IN_REPLY, no line of KOLONİ's."""
    (asked,) = calls(snap, "ask_user")
    seen = (asked["result"], lines(snap), [r["status"] for r in snap["runs"]])
    assert asked["result"] == LEAD_ANSWER.format(answer=quoted(words)), seen
    assert IN_REPLY not in asked["result"] and not any("ask in its reply" in one for one in seen[1])
    assert snap["questions"] == []  # (a sub-agent's question is no card)


def test_a_native_lead_in_the_orchestrators_place_asks_it_and_goes_on_as_answered(
    native_app, project_dir
):
    snap = asked_one_place(native_app, project_dir, "Approved - go on.", ASKS_THEN_BUILDS)
    answered(snap, "Approved - go on.")
    (to_lead,) = calls(snap, "message_agent")
    assert to_lead["result"] == f"answered: {LEAD} has your answer and goes on.", to_lead
    state = row(snap)
    seen = (state, [(a["name"], a["status"]) for a in snap["agents"]])
    assert (state["status"], strip(state)) == (
        "done",
        [("spec", "done", 0), ("build", "done", 0), ("end", "done", 0)],
    ), seen
    assert state["why"] is None, seen  # (asked: nothing said of it)


def test_a_native_lead_told_to_write_it_again_has_the_step_done_again(native_app, project_dir):
    again = [
        *ASKS_THEN_BUILDS[:2],
        {"koloni": "spawn_agent", "args": {"role": "Spec writer", "task": "write the spec again"}},
        *ASKS_THEN_BUILDS[2:],
    ]
    snap = asked_one_place(native_app, project_dir, "Not approved: write it again.", again)
    answered(snap, "Not approved: write it again.")
    writers = [a for a in snap["agents"] if a["name"].startswith("Spec writer")]
    assert [a["status"] for a in writers] == ["completed", "completed"], snap["agents"]
    assert row(snap)["status"] == "done", row(snap)


def test_the_released_orchestrators_own_write_is_on_its_record_not_the_leads(
    native_app, project_dir
):
    # While the lead waits on its question, away from the place, the Orchestrator works there: a
    # command of its own writes a file no item reports - found by its own look, put down to it.
    writes = {"run": "make orch.txt", "touches": {"orch.txt": "mine\n"}}
    snap = asked_one_place(native_app, project_dir, "Approved - go on.", ASKS_THEN_BUILDS, [writes])
    answered(snap, "Approved - go on.")
    names = {a["id"]: a["name"] for a in snap["agents"]}
    (found,) = [f for f in snap["file_changes"] if f["path"] == "orch.txt"]
    assert names[found["agent_id"]] == "Lead", (found, names)
    assert (project_dir / "orch.txt").read_text(encoding="utf-8") == "mine\n"


@needs_git
def test_in_a_git_project_too_the_native_leads_question_reaches_the_orchestrator(
    native_app,
    repo,  # noqa: F811
):
    snap = asked_one_place(native_app, repo, "Approved - go on.", ASKS_THEN_BUILDS)
    answered(snap, "Approved - go on.")
    assert row(snap)["status"] == "done", json.dumps(row(snap))[:400]
