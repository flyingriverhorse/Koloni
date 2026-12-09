"""A question an agent put to the user from its CLI stays the user's when the CLI lets go of the call
(`app.agent.asks_open`). Seen live with Codex as the Orchestrator: it asked between a recipe's
rounds, ended its turn 179 s later with the call still open, KOLONİ closed the question, and its end
check started Codex again, which ran the rounds the user had been asked about. Now the turn waits
for the answer - no new CLI turn, no nudge, no agent opened - and the CLI is started again with it;
Stop and a restart close it and the chat says so. Order A: the CLI ends its turn with the call open
(Codex's stand-in, `pending`); order B: the CLI gives the call up and goes on (the session
stand-in's `cancel`)."""

import json

import pytest

from app.agent import asks_open
from app.config import load_settings
from app.db.models import Agent, Conversation, Message, Project, Question, Run, ToolCall
from app.db.session import make_engine, make_session_factory, upgrade_db
from app.main import create_app
from tests.fakes import ScriptedModel
from tests.keyed import TestClient
from tests.test_chat_flow import text
from tests.test_chat_teams_scenarios import teams_of
from tests.test_k_paralel import results
from tests.test_native_agent import _runs_of
from tests.test_native_agent import native_app as native_app  # noqa: F401  (a fixture)
from tests.test_native_agent import start as native_start
from tests.test_native_agent import wait_run as wait_run  # noqa: F401  (a fixture)
from tests.test_parallel import now_snap, until
from tests.test_recipe_run_scenarios import made, own_test
from tests.test_recipes_scenarios import graph
from tests.test_recipes_scenarios import step as part
from tests.test_session_agent import session_app as session_app  # noqa: F401  (a fixture)
from tests.test_session_agent import start as session_start
from tests.test_spawn import begin, role_id

OWN = {"Origin": "http://127.0.0.1:8790"}
ASKED = {"question": "Median or mean for the next rounds?", "options": ["median", "mean"]}
LEFT_OPEN = "Further rounds await your choice."


def lines(snap):
    """KOLONİ's own lines in the chat."""
    return [m["content"] for m in snap["messages"] if m["role"] == "koloni"]


def calls(snap):
    return [(t["name"], t["status"]) for t in snap["tool_calls"]]


def answer(client, question, word):
    said = client.post(
        f"/api/questions/{question['id']}/answer", json={"answer": word}, headers=OWN
    )
    assert said.status_code == 200, said.text


def codex_left_it_open(native_app, tmp_path, tool="ask_user", args=ASKED, later=None):  # noqa: F811
    """Codex asks over KOLONİ's bridge and ends its turn with the call open - once KOLONİ has it at
    work (`go`); started again, it follows `later` where its input holds the answer."""
    runs, go = tmp_path / "runs.log", tmp_path / "go"
    client, provider, _default = native_app(
        [
            {"koloni": tool, "args": args, "pending": True, "after": str(go)},
            {"say": LEFT_OPEN, "phase": "final_answer"},
        ],
        runs=str(runs),
        later_script=later or [{"say": "Going on with median.", "phase": "final_answer"}],
        later_when="came after your CLI had let go of the call",
    )
    return client, provider, runs, go


def waits_for_the_user(client, cid, runs):
    """Its CLI's turn over and its Orchestrator's loop in the wait for what is out - the point at
    which, before, the question was closed and the end check started the CLI again."""
    runner = client.app.state.runner
    return until(
        client,
        cid,
        lambda s: (
            _runs_of(runs) == ["start", "end"]
            and s["agents"]
            and runner._out.get(s["agents"][0]["id"])
        ),
        timeout=30,
    )


def test_a_question_codex_left_open_waits_and_codex_goes_on_with_the_answer(
    native_app,  # noqa: F811
    wait_run,  # noqa: F811
    project_dir,
    tmp_path,
):
    client, provider, runs, go = codex_left_it_open(native_app, tmp_path)
    cid, run_id = native_start(client, project_dir, provider)
    until(client, cid, lambda s: s["questions"], timeout=30)
    go.touch()
    snap = waits_for_the_user(client, cid, runs)
    (question,) = snap["questions"]
    # Still the user's: answerable, nothing closed, nothing said, no new turn of Codex's.
    assert question["status"] == "pending"
    assert calls(snap) == [("ask_user", "running")]
    assert snap["runs"][0]["status"] == "waiting_approval"
    assert lines(snap) == []
    assert _runs_of(runs) == ["start", "end"]
    answer(client, question, "median")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    # Started once more, with the answer in what it reads.
    assert _runs_of(runs) == ["start", "end", "start", "end"]
    told = native_app.record()["stdin"]
    assert "The user answered: median" in told and "Median or mean" in told
    assert calls(snap) == [("ask_user", "succeeded")]
    assert snap["questions"][0]["status"] == "answered"


def test_stop_while_a_left_question_waits_closes_it_and_the_chat_says_so(
    native_app,  # noqa: F811
    wait_run,  # noqa: F811
    project_dir,
    tmp_path,
):
    client, provider, runs, go = codex_left_it_open(native_app, tmp_path)
    cid, run_id = native_start(client, project_dir, provider)
    until(client, cid, lambda s: s["questions"], timeout=30)
    go.touch()
    waits_for_the_user(client, cid, runs)
    client.post(f"/api/runs/{run_id}/cancel", headers=OWN)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "cancelled"
    assert snap["questions"][0]["status"] == "cancelled"
    (call,) = snap["tool_calls"]
    # What a later turn reads of it: not answered, nothing decided - never a leave to go on.
    assert (call["status"], call["result"]) == ("interrupted", asks_open.UNANSWERED)
    assert lines(snap) == [
        asks_open.CLOSED.format(who="Orchestrator", what=json.dumps(ASKED["question"]))
    ]
    assert _runs_of(runs) == ["start", "end"]


def test_a_folder_codex_asked_for_and_left_open_waits_the_same(
    native_app,  # noqa: F811
    wait_run,  # noqa: F811
    project_dir,
    tmp_path,
):
    outside = tmp_path / "data"
    outside.mkdir()
    asked = {"path": str(outside), "access": "read", "why": "the measurements are there"}
    client, provider, runs, go = codex_left_it_open(native_app, tmp_path, "ask_folder", asked)
    cid, run_id = native_start(client, project_dir, provider)
    snap = until(
        client, cid, lambda s: s["tool_calls"] and s["tool_calls"][0]["status"] == "pending"
    )
    go.touch()
    snap = waits_for_the_user(client, cid, runs)
    (call,) = snap["tool_calls"]
    assert call["status"] == "pending" and _runs_of(runs) == ["start", "end"]
    said = client.post(
        f"/api/tool-calls/{call['id']}/approve", json={"scope": "folder"}, headers=OWN
    )
    assert said.status_code == 200, said.text
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert _runs_of(runs) == ["start", "end", "start", "end"]
    assert "approved: you may read in" in native_app.record()["stdin"]
    assert str(outside) in snap["conversation"]["read_in"]


def test_given_up_inside_its_turn_it_opens_nothing_until_the_answer(
    session_app,  # noqa: F811
    wait_run,  # noqa: F811
    project_dir,
    tmp_path,
):
    # Order B: the CLI gives the call up (as an MCP SDK does at its time limit) and goes on.
    go, runs = tmp_path / "go", tmp_path / "runs.log"
    open_coder = {"role": "Coder", "task": "build it"}
    client, provider, _default = session_app(
        [
            {"send": "ask_user", "args": ASKED},
            {"wait_for": str(go)},
            {"cancel": True},
            {"call": "spawn_agent", "args": open_coder},
            {"say": "Waiting for the user."},
        ],
        default_steps={"Coder": [text("built")]},
        later_script=[{"call": "spawn_agent", "args": open_coder}, {"say": "Done."}],
        later_when="came after your CLI had let go of the call",
        runs=str(runs),
    )
    local = client.get("/api/providers").json()[0]
    client.patch(f"/api/roles/{role_id(client, 'Coder')}", json={"provider_id": local["id"]})
    cid, run_id = session_start(client, project_dir, provider)
    until(client, cid, lambda s: s["questions"], timeout=30)
    go.touch()
    # Its spawn_agent is refused with why; the question is still the user's.
    until(client, cid, lambda s: ("spawn_agent", "denied") in calls(s), timeout=30)
    snap = now_snap(client, cid)
    (refused,) = [r["content"][0]["text"] for r in results(session_app, 1)]
    assert refused == asks_open.STILL_OPEN
    assert [a["role_name"] for a in snap["agents"]] == ["Lead"]
    (question,) = snap["questions"]
    assert question["status"] == "pending"
    answer(client, question, "median")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    # Answered, the refusal lifts: the Coder opens in the turn it is started again for.
    assert runs.read_text().split() == ["script", "later"]
    assert sorted(a["role_name"] for a in snap["agents"]) == ["Coder", "Lead"]
    assert calls(snap) == [
        ("ask_user", "succeeded"),
        ("spawn_agent", "denied"),
        ("spawn_agent", "succeeded"),
    ]


def test_a_secret_asked_and_left_open_reaches_its_agent_by_name_only(
    session_app,  # noqa: F811
    wait_run,  # noqa: F811
    project_dir,
    tmp_path,
):
    value = "sk-live-4711-never-on-record"
    client, provider, _default = session_app(
        [
            {"send": "ask_secret", "args": {"name": "STRIPE_API_KEY", "why": "to test payments"}},
            {"say": "Waiting for the key."},
        ],
        later_script=[{"say": "Thanks."}],
        later_when="came after your CLI had let go of the call",
    )
    cid, run_id = session_start(client, project_dir, provider)
    snap = until(
        client, cid, lambda s: s["tool_calls"] and s["tool_calls"][0]["status"] == "pending"
    )
    runner = client.app.state.runner
    until(client, cid, lambda s: runner._out.get(s["agents"][0]["id"]), timeout=30)
    call = snap["tool_calls"][0]
    said = client.post(f"/api/tool-calls/{call['id']}/secret", json={"value": value}, headers=OWN)
    assert said.status_code == 200, said.text
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    told = session_app.record()["stdin"]
    assert "STRIPE_API_KEY" in told and value not in told
    assert not [m for m in snap["messages"] if value in (m["content"] or "")]
    assert calls(snap) == [("ask_secret", "succeeded")]


def test_a_restart_closes_a_question_left_open_and_its_chat_says_so(tmp_path):
    settings = load_settings({"KOLONI_RUNTIME_ROOT": str(tmp_path / "rt")})
    upgrade_db(settings.db_path)
    with make_session_factory(make_engine(settings.db_path))() as s:
        for one in (
            Project(id="p", name="p", root_path=str(tmp_path)),
            Conversation(id="c", project_id="p"),
            Run(id="r", conversation_id="c", status="waiting_approval"),
            Agent(id="a", run_id="r", role_name="Lead", tools=[]),
            Message(id="m", conversation_id="c", run_id="r", role="assistant", content="asking"),
        ):
            s.add(one)
            s.flush()
        for one in (
            ToolCall(
                id="t",
                run_id="r",
                agent_id="a",
                message_id="m",
                seq=1,
                provider_call_id="t",
                name="ask_user",
                arguments=json.dumps(ASKED),
                status="running",
            ),
            Question(
                id="q",
                run_id="r",
                agent_id="a",
                tool_call_id="t",
                question=ASKED["question"],
                options=ASKED["options"],
            ),
        ):
            s.add(one)
            s.flush()
        s.commit()
    with TestClient(
        create_app(settings, model=ScriptedModel([])), base_url=OWN["Origin"]
    ) as client:
        snap = client.get("/api/conversations/c").json()
    assert snap["questions"][0]["status"] == "interrupted"
    assert lines(snap) == [asks_open.RESTARTED.format(what=json.dumps(ASKED["question"]))]


ROUNDS = graph(
    [part("one", "Round one", {"role": "Coder"}), part("two", "Round two", {"role": "Coder"})],
    [("start", "one"), ("one", "two"), ("two", "end")],
)
ROUND = {"role": "Coder", "task": "improve it"}


@pytest.mark.parametrize(
    ("word", "later", "opened"),
    [
        ("median", [{"call": "spawn_agent", "args": ROUND}, {"say": "Round two is open."}], 2),
        ("stop here", [{"say": "Stopping here, as you asked."}], 1),
    ],
)
def test_a_cli_orchestrator_asking_between_a_recipes_rounds_holds_them_till_the_answer(
    session_app,  # noqa: F811
    wait_run,  # noqa: F811
    project_dir,
    tmp_path,
    word,
    later,
    opened,
):
    # As live: round one done, the Orchestrator asks how to go on and ends its turn.
    runs = tmp_path / "runs.log"
    client, provider, _default = session_app(
        [
            {"call": "spawn_agent", "args": ROUND},
            {"send": "ask_user", "args": ASKED},
            {"say": LEFT_OPEN},
        ],
        default_steps={"Coder": [text("round one done")], "Coder 2": [text("round two done")]},
        later_script=later,
        later_when="came after your CLI had let go of the call",
        runs=str(runs),
    )
    local = client.get("/api/providers").json()[0]
    client.patch(f"/api/roles/{role_id(client, 'Coder')}", json={"provider_id": local["id"]})
    own_test(client, project_dir)
    recipe = made(client, "Rounds", ROUNDS)
    cid, run_id = begin(
        client,
        project_dir,
        mode="auto_edit",
        spawn_approval="never",
        teams_mode="manual",
        teams=[{"team_id": teams_of(client)["Web app"]["id"], "recipe_id": recipe["id"]}],
        provider_id=provider["id"],
        lead_hands_code=False,
    )
    runner = client.app.state.runner
    snap = until(
        client,
        cid,
        lambda s: (
            s["questions"]
            and [a["status"] for a in s["agents"] if a["role_name"] == "Coder"] == ["completed"]
            and runs.read_text().split() == ["script"]
            and runner._out.get(s["agents"][0]["id"])
        ),
        timeout=30,
    )
    # Round one is back and the question waits: no round two, no nudge, no new CLI turn.
    assert [a["name"] for a in snap["agents"]] == ["Lead", "Coder"]
    assert runs.read_text().split() == ["script"]
    assert snap["questions"][0]["status"] == "pending"
    answer(client, snap["questions"][0], word)
    snap = until(client, cid, lambda s: "later" in runs.read_text().split(), timeout=30)
    if opened == 2:  # (its next round opens once the user answered)
        until(
            client, cid, lambda s: len([a for a in s["agents"] if a["role_name"] == "Coder"]) == 2
        )
        client.post(f"/api/runs/{run_id}/cancel", headers=OWN)
    snap = wait_run(client, cid, run_id)
    assert len([a for a in snap["agents"] if a["role_name"] == "Coder"]) == opened
    if opened == 1:  # (after the answer, the end check still tells it the next step once)
        assert runs.read_text().split() == ["script", "later", "later"]
    assert snap["questions"][0]["status"] == "answered"
