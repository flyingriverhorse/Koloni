"""k-soru-2: a question to the Orchestrator where the Orchestrator and its sub-agent are both a CLI
working with its own tools (the stand-in Codex of `fake_codex_app_server.py`, no real CLI). A
sub-agent that writes in the project itself (here a Coder, no git) works in the Orchestrator's own
place (`_native_place`): the Orchestrator's spawn waits for it - and a question of its line lets that
wait go (`lead_questions.one_place`), as a held spawn's, never `IN_REPLY` (seen: "it was told to ask
in its reply"). One with no write tool (a Planner) works beside it, and is not waited for. (Until
0.2.1 a team's lead asked at a recipe's step marked Ask the Orchestrator.)"""

import pytest

from app.agent.lead_questions import IN_REPLY, LEAD_ANSWER
from app.teams.team import quoted
from tests.kept_helpers import OWN
from tests.test_chat_flow import text
from tests.test_dal_takim import repo  # noqa: F401 (a fixture)
from tests.test_native_agent import native_app  # noqa: F401 (its fixture)
from tests.test_parallel import until
from tests.test_question_to_orchestrator import lines
from tests.test_spawn import role_id
from tests.test_take_in_scenarios import needs_git

pytestmark = pytest.mark.usefixtures("kept_roles")

ASKS = "Is the spec approved?"
# (in the Orchestrator's own place, and in one of its own beside it)
ASKERS = pytest.mark.parametrize("asker", ["Coder", "Planner"])


def asked_one_place(native_app, project_dir, answer, asker, orchestrator_does=()):
    """A native Orchestrator opens a native `asker`, which asks it, and the Orchestrator answers
    `answer` with message_agent once it did - in the same session, as its spawn_agent's answer, or a
    word of KOLONİ's, tells it who asks. The chat, settled."""
    asked = project_dir.parent / "asked"
    client, provider, _default = native_app(
        [
            {
                "koloni": "spawn_agent",
                "args": {"role": asker, "task": "ASKERTASK the user's message"},
            },
            # (the question: into its turn as it works, or in its spawn_agent's answer)
            *([{"await_steer": True}] if asker == "Planner" else []),
            {"wait_for": str(asked)},
            *orchestrator_does,
            {"koloni": "message_agent", "args": {"to": asker, "message": answer}},
            {"say": "At work."},
        ],
        default_steps={
            "Spec writer": [text("the spec")],
        },
        task_scripts={"ASKERTASK": ASKS_THEN_REPORTS},
        # (its step reading the asker's report: no second answer)
        later_script=[{"say": "Done."}],
        later_when="asker done",
    )
    opened = client.patch(
        f"/api/providers/{provider['id']}", json={"for_agents": True}, headers=OWN
    )
    assert opened.status_code == 200, opened.text
    local = next(p for p in client.get("/api/providers").json() if p["id"] != provider["id"])
    client.patch(
        f"/api/roles/{role_id(client, 'Spec writer')}",
        json={"provider_id": local["id"]},
        headers=OWN,
    )
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}, headers=OWN).json()
    cid = client.post(f"/api/projects/{pid['id']}/conversations").json()["id"]
    patched = client.patch(
        f"/api/conversations/{cid}",
        json={
            "permission_mode": "full_auto",
            "provider_id": provider["id"],
        },
        headers=OWN,
    )
    assert patched.status_code == 200, patched.text
    client.post(f"/api/conversations/{cid}/messages", json={"content": "build it"}, headers=OWN)
    until(client, cid, read_the_question, timeout=60)
    asked.touch()
    # (Over once the Orchestrator read the asker's report - in its answer, or in one woken for
    # it where the asker outlived it, as in a git project: never a snapshot of the gap between.)
    return until(client, cid, read_the_report, timeout=60)


OVER = ("completed", "failed", "cancelled", "interrupted", "rejected")


def read_the_question(snap) -> bool:
    return any(m["question"] and m["delivered_at"] for m in snap["messages"])


def read_the_report(snap) -> bool:
    return (
        any(m["content"] == "Done." for m in snap["messages"])
        and all(r["status"] in OVER for r in snap["runs"])
        and all(a["status"] in OVER for a in snap["agents"])
    )


ASKS_THEN_REPORTS = [
    {"koloni": "spawn_agent", "args": {"role": "Spec writer", "task": "write the spec"}},
    {"koloni": "ask_user", "args": {"question": ASKS}},
    {"say": "asker done"},
]


def calls(snap, name):
    return [t for t in snap["tool_calls"] if t["name"] == name]


def answered(snap, words):
    """The sub-agent's ask_user had the Orchestrator's own answer - not IN_REPLY, no line of
    KOLONİ's."""
    (asked,) = calls(snap, "ask_user")
    seen = (asked["result"], lines(snap), [r["status"] for r in snap["runs"]])
    assert asked["result"] == LEAD_ANSWER.format(answer=quoted(words)), seen
    assert IN_REPLY not in asked["result"] and not any("ask in its reply" in one for one in seen[1])
    assert snap["questions"] == []  # (a sub-agent's question is no card)


@ASKERS
def test_a_native_sub_agent_in_the_orchestrators_place_asks_it_and_goes_on_as_answered(
    native_app, project_dir, asker
):
    snap = asked_one_place(native_app, project_dir, "Approved - go on.", asker)
    answered(snap, "Approved - go on.")
    (to_asker,) = calls(snap, "message_agent")
    assert to_asker["result"] == f"answered: {asker} has your answer and goes on.", to_asker
    statuses = {a["name"]: a["status"] for a in snap["agents"]}
    assert statuses[asker] == statuses["Spec writer"] == "completed", statuses


@ASKERS
def test_the_released_orchestrators_own_write_is_on_its_record_not_the_sub_agents(
    native_app, project_dir, asker
):
    # While its sub-agent waits on its question, away from the place, the Orchestrator works there: a
    # command of its own writes a file no item reports - found by its own look, put down to it.
    writes = {"run": "make orch.txt", "touches": {"orch.txt": "mine\n"}}
    snap = asked_one_place(native_app, project_dir, "Approved - go on.", asker, [writes])
    answered(snap, "Approved - go on.")
    names = {a["id"]: a["name"] for a in snap["agents"]}
    (found,) = [f for f in snap["file_changes"] if f["path"] == "orch.txt"]
    assert names[found["agent_id"]] == "Lead", (found, names)
    assert (project_dir / "orch.txt").read_text(encoding="utf-8") == "mine\n"


@needs_git
def test_in_a_git_project_too_the_native_sub_agents_question_reaches_the_orchestrator(
    native_app,
    repo,  # noqa: F811
):
    snap = asked_one_place(native_app, repo, "Approved - go on.", "Planner")
    answered(snap, "Approved - go on.")
    statuses = {a["name"]: a["status"] for a in snap["agents"]}
    assert statuses["Planner"] == "completed", statuses
