"""A question an agent put to the user from its CLI stays the user's when the CLI lets go of the call
(`app.agent.asks_open`). Seen live with Codex as the Orchestrator: it asked between a recipe's
rounds, ended its turn 179 s later with the call still open, KOLONİ closed the question, and its end
check started Codex again, which ran the rounds the user had been asked about. Now the turn waits
for the answer - no new CLI turn, no nudge, no agent opened - and the CLI is started again with it;
Stop and a restart close it and the chat says so. Order A: the CLI ends its turn with the call open
(Codex's stand-in, `pending`); order B: the CLI gives the call up and goes on (the session
stand-in's `cancel`)."""

import asyncio
import json
from pathlib import Path

import pytest
from sqlalchemy import select

import app.toolbox.web
from app.agent import AgentRunner, asks_open
from app.agent.words import UNFINISHED
from app.config import load_settings
from app.db.judge_models import JudgedRead
from app.db.models import Agent, Conversation, Message, Project, Question, Run, ToolCall
from app.db.session import make_engine, make_session_factory, upgrade_db
from app.llm.model_client import StepResult, ToolCallRequest
from app.llm.model_native import CodexNativeClient
from app.llm.model_session import ClaudeSessionClient, ToolServer
from app.main import create_app
from tests.conftest import Gate, scaled
from tests.fakes import ScriptedModel
from tests.keyed import TestClient
from tests.test_chat_flow import text
from tests.test_chat_teams_scenarios import teams_of
from tests.test_k_paralel import results
from tests.test_native_agent import FAKE as FAKE_CODEX
from tests.test_native_agent import _runs_of
from tests.test_native_agent import native_app as native_app  # noqa: F401  (a fixture)
from tests.test_native_agent import start as native_start
from tests.test_native_agent import wait_run as wait_run  # noqa: F401  (a fixture)
from tests.test_parallel import now_snap, until
from tests.test_recipe_run_scenarios import made, own_test
from tests.test_recipes_scenarios import graph
from tests.test_recipes_scenarios import step as part
from tests.test_session_agent import FAKE as FAKE_SESSION
from tests.test_session_agent import session_app as session_app  # noqa: F401  (a fixture)
from tests.test_session_agent import start as session_start
from tests.test_spawn import begin, role_id
from tests.test_web_tool_scenarios import Net

OWN = {"Origin": "http://127.0.0.1:8790"}
ASKED = {"question": "Median or mean for the next rounds?", "options": ["median", "mean"]}
LEFT_OPEN = "Further rounds await your choice."
AGAIN = "give the whole of it again"  # (`context_mixin.ANSWER_AGAIN`)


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
        later_when="after your CLI had let go of it",
    )
    return client, provider, runs, go


def taken(monkeypatch, tool, path):
    """`path` is made once KOLONİ's tool server has `tool`'s call from the bridge (in line for its
    turn or at work): the stand-in ends its turn after that (`wait_for`), not after a pause a slow
    runner outlasts (Linux CI: the turn ended first, the call never came)."""
    real = ToolServer._call

    async def call(self, params):
        if params.get("name") == tool:
            path.touch()
        return await real(self, params)

    monkeypatch.setattr(ToolServer, "_call", call)
    return str(path)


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
    # ...and is not told to give its last answer again, as a wake by a report is (below).
    assert AGAIN not in told
    assert calls(snap) == [("ask_user", "succeeded")]
    assert snap["questions"][0]["status"] == "answered"


def test_an_answer_that_comes_while_the_turn_waits_for_another_call_is_not_wasted(
    settings_env,
    wait_run,  # noqa: F811
    project_dir,
    tmp_path,
    monkeypatch,
):
    # Live (gpt-6.1-sol, the base code): Codex ended its turn with its question open and another
    # call of KOLONİ's behind it; the turn waited for that call, the answer went to a Codex whose
    # turn was over, and the run completed seconds after it with nothing done on it. Now the
    # question is let go of as the turn ends, the call behind it is refused (the question is
    # open), and the answer starts Codex again - whose work the run then waits for to its end.
    plan, runs, go, done = (tmp_path / n for n in ("plan.json", "runs.log", "go", "done"))
    home = tmp_path / "h"
    home.mkdir()
    script = [
        {"koloni": "ask_user", "args": ASKED, "pending": True, "after": str(go)},
        {"koloni": "run_checks", "args": {}, "pending": True},
        {"wait_for": taken(monkeypatch, "run_checks", tmp_path / "taken")},
        {"say": LEFT_OPEN, "phase": "final_answer"},
    ]
    told = {
        "record": str(tmp_path / "record.json"),
        "script": script,
        "runs": str(runs),
        "later_script": [
            {"wait_for": str(done)},  # (its work, started again: the test says when it is over)
            {"say": "Going on with median.", "phase": "final_answer"},
        ],
        "later_when": "after your CLI had let go of it",
    }
    plan.write_text(json.dumps(told), encoding="utf-8")
    codex = CodexNativeClient(
        launcher=FAKE_CODEX, timeout=30, env={"FAKE_CLI_PLAN": str(plan), "CODEX_HOME": str(home)}
    )
    app = create_app(
        load_settings(settings_env),
        model=ScriptedModel([]),
        clients={"Codex": codex},
    )
    with TestClient(app, base_url=OWN["Origin"]) as client:
        provider = client.post(
            "/api/providers", json={"name": "Codex", "kind": "codex_cli", "mode": "native"}
        ).json()
        cid, run_id = native_start(client, project_dir, provider)
        until(client, cid, lambda s: s["questions"], timeout=30)
        go.touch()
        snap = waits_for_the_user(client, cid, runs)
        assert calls(snap) == [("ask_user", "running"), ("run_checks", "denied")]
        answer(client, snap["questions"][0], "median")
        # Started again: the run is not over under its work.
        until(client, cid, lambda s: _runs_of(runs) == ["start", "end", "start"], timeout=30)
        assert now_snap(client, cid)["runs"][0]["status"] == "running"
        done.touch()
        snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    # Started again with the answer, and the run ended with that run - not under it.
    assert _runs_of(runs) == ["start", "end", "start", "end"]
    assert (
        "The user answered: median" in json.loads((tmp_path / "record.json").read_text())["stdin"]
    )


def late_in_line(monkeypatch):
    """The call in line takes its next step late once the tool server's turn is handed to it (a
    busy loop, CI 10 Dec) - while the end of Codex's turn looks every 0.1 s for what it outran."""

    class Late(asyncio.Lock):
        handed = 0

        async def acquire(self):
            got = await super().acquire()
            self.handed += 1
            if self.handed == 2:  # (the first was the card's)
                await asyncio.sleep(scaled(0.3))
            return got

    real = ToolServer.__init__

    def init(self, *args, **kwargs):
        real(self, *args, **kwargs)
        self._turn = Late()

    monkeypatch.setattr(ToolServer, "__init__", init)


@pytest.mark.parametrize("late", [False, True])
def test_a_question_in_line_behind_a_card_as_the_turn_ends_is_asked_when_its_turn_comes(
    native_app,  # noqa: F811
    wait_run,  # noqa: F811
    project_dir,
    tmp_path,
    monkeypatch,
    late,
):
    # The review's probe: create_role's card held the tool server's turn, ask_user stood in line
    # behind it, and Codex ended its turn - the question in line was let go of before it was ever
    # asked. Now it is let go of only once it has its turn: asked then, and handed on. `late`: the
    # turn's end once closed the tool server as the card ended, the question still on its way to
    # its turn - cut unasked, the Orchestrator completed (CI, three times on 10 Dec).
    if late:
        late_in_line(monkeypatch)
    runs, go = tmp_path / "runs.log", tmp_path / "go"
    role = {"name": "Zed", "tools": ["read_file"], "prompt": "Reads."}
    client, provider, _default = native_app(
        [
            {"koloni": "create_role", "args": role, "pending": True, "after": str(go)},
            {"koloni": "ask_user", "args": ASKED, "pending": True},
            {"wait_for": taken(monkeypatch, "ask_user", tmp_path / "taken")},
            {"say": LEFT_OPEN, "phase": "final_answer"},
        ],
        runs=str(runs),
        later_script=[{"say": "Going on with median.", "phase": "final_answer"}],
        later_when="after your CLI had let go of it",
    )
    cid, run_id = native_start(client, project_dir, provider, mode="ask")
    card = until(client, cid, lambda s: s["tool_calls"], timeout=30)["tool_calls"][0]
    go.touch()
    until(client, cid, lambda s: _runs_of(runs) == ["start", "end"], timeout=30)
    approved = client.post(f"/api/tool-calls/{card['id']}/approve", headers=OWN)
    assert approved.status_code == 200, approved.text
    waits_for_the_user(client, cid, runs)
    # (Asked as its turn came: the loop may wait for it before its ask has put it on record.)
    (question,) = until(client, cid, lambda s: s["questions"], timeout=30)["questions"]
    assert question["status"] == "pending"
    answer(client, question, "median")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert _runs_of(runs) == ["start", "end", "start", "end"]
    assert calls(snap) == [("create_role", "succeeded"), ("ask_user", "succeeded")]


@pytest.mark.parametrize("late", [False, True])
def test_a_second_question_in_line_as_the_turn_ends_is_refused_on_record_not_cut(
    native_app,  # noqa: F811
    wait_run,  # noqa: F811
    project_dir,
    tmp_path,
    monkeypatch,
    late,
):
    # Codex asked twice and ended its turn, the second question in line behind the first: once
    # the first is handed on, the second gets its turn and is refused (one question at a time),
    # on record - `late`: the turn's end once closed the tool server first, and the second call
    # was gone from the record.
    if late:
        late_in_line(monkeypatch)
    runs, go = tmp_path / "runs.log", tmp_path / "go"
    second = {"question": "And how many bins?", "options": ["10", "20"]}
    client, provider, _default = native_app(
        [
            {"koloni": "ask_user", "args": ASKED, "pending": True, "after": str(go)},
            {"koloni": "ask_user", "args": second, "pending": True},
            {"wait_for": taken(monkeypatch, "ask_user", tmp_path / "taken")},
            {"say": LEFT_OPEN, "phase": "final_answer"},
        ],
        runs=str(runs),
        later_script=[{"say": "Going on with median.", "phase": "final_answer"}],
        later_when="after your CLI had let go of it",
    )
    cid, run_id = native_start(client, project_dir, provider)
    until(client, cid, lambda s: s["questions"], timeout=30)
    go.touch()
    waits_for_the_user(client, cid, runs)
    snap = until(client, cid, lambda s: len(s["tool_calls"]) >= 2, timeout=10)
    assert calls(snap) == [("ask_user", "running"), ("ask_user", "denied")]
    (question,) = snap["questions"]
    answer(client, question, "median")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert _runs_of(runs) == ["start", "end", "start", "end"]


def test_a_cli_woken_by_a_report_is_still_told_to_give_its_answer_again(
    session_app,  # noqa: F811
    wait_run,  # noqa: F811
    project_dir,
    tmp_path,
):
    held = Gate()  # (its report comes after its opener's turn: it is woken for it)
    client, provider, _default = session_app(
        [
            {"call": "spawn_agent", "args": {"role": "Coder", "task": "build it"}},
            {"say": "Opened."},
        ],
        default_steps={"Coder": [held.step(text("built it"))]},
        later_script=[{"say": "Coder built it."}],
        later_when="built it",
        runs=str(tmp_path / "runs.log"),
    )
    local = client.get("/api/providers").json()[0]
    client.patch(f"/api/roles/{role_id(client, 'Coder')}", json={"provider_id": local["id"]})
    cid, run_id = session_start(client, project_dir, provider)
    runner = client.app.state.runner
    until(client, cid, lambda s: s["agents"] and runner._out.get(s["agents"][0]["id"]), timeout=30)
    held.release()
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert (tmp_path / "runs.log").read_text().split() == ["script", "later"], snap["agents"]
    assert AGAIN in session_app.record()["stdin"]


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
    # (Not right in tmp_path: the tests' home is tmp_path/home, so a folder beside it reads as
    # another user's home - too wide to ask for, as `outside_read.too_wide` has it since 0.1.12.)
    outside = tmp_path / "work" / "data"
    outside.mkdir(parents=True)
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


def test_given_up_inside_its_turn_it_only_reads_until_the_answer(
    session_app,  # noqa: F811
    wait_run,  # noqa: F811
    project_dir,
    tmp_path,
):
    # Order B: the CLI gives the call up (as an MCP SDK does at its time limit) and goes on - at
    # Full auto, where nothing else would stop a write or a command.
    go, runs = tmp_path / "go", tmp_path / "runs.log"
    open_coder = {"role": "Coder", "task": "build it"}
    acts = [
        {"call": "write_file", "args": {"path": "made.txt", "content": "x"}},
        {"call": "run_command", "args": {"command": "git version"}},
        {"call": "spawn_agent", "args": open_coder},
    ]
    (project_dir / "seen.txt").write_text("there\n", encoding="utf-8")
    client, provider, _default = session_app(
        [
            {"send": "ask_user", "args": ASKED},
            {"wait_for": str(go)},
            {"cancel": True},
            *acts,
            {"call": "run_checks", "args": {}},
            {"call": "post_note", "args": {"text": "round two next"}},
            {"call": "ask_user", "args": {"question": "Or shall I go on?"}},
            {"call": "read_file", "args": {"path": "seen.txt"}},
            {"say": "Waiting for the user."},
        ],
        default_steps={"Coder": [text("built")]},
        later_script=[*acts, {"say": "Done."}],
        later_when="after your CLI had let go of it",
        runs=str(runs),
    )
    local = client.get("/api/providers").json()[0]
    client.patch(f"/api/roles/{role_id(client, 'Coder')}", json={"provider_id": local["id"]})
    cid, run_id = session_start(client, project_dir, provider)
    until(client, cid, lambda s: s["questions"], timeout=30)
    go.touch()
    # All it may do now is read: the rest is refused with why; the question is still the user's.
    said = [r["content"][0]["text"] for r in results(session_app, 7)]
    assert said[:6] == [asks_open.STILL_OPEN] * 6 and "there" in said[6]
    snap = now_snap(client, cid)
    assert not (project_dir / "made.txt").exists() and snap["commands"] == []
    assert [a["role_name"] for a in snap["agents"]] == ["Lead"]
    (question,) = snap["questions"]
    assert question["status"] == "pending"
    answer(client, question, "median")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    # Answered, the refusal lifts in the turn it is started again for.
    assert runs.read_text().split() == ["script", "later"]
    assert (project_dir / "made.txt").read_text(encoding="utf-8") == "x"
    assert sorted(a["role_name"] for a in snap["agents"]) == ["Coder", "Lead"]
    assert calls(snap) == [
        ("ask_user", "succeeded"),
        *[(name, "denied") for name in ("write_file", "run_command", "spawn_agent")],
        ("run_checks", "denied"),
        ("post_note", "denied"),
        ("ask_user", "denied"),
        ("read_file", "succeeded"),
        *[(name, "succeeded") for name in ("write_file", "run_command", "spawn_agent")],
    ]


def test_given_up_inside_its_turn_codexs_own_command_and_patch_are_refused_too(
    native_app,  # noqa: F811
    wait_run,  # noqa: F811
    project_dir,
    tmp_path,
):
    # Its own tools ask KOLONİ first (`_approve`): while its question waits they only read.
    runs, go = tmp_path / "runs.log", tmp_path / "go"
    write = {"write": "made.txt", "content": "x"}
    client, provider, _default = native_app(
        [
            {"koloni": "ask_user", "args": ASKED, "pending": True, "after": str(go)},
            {"cancel": True},
            {"run": "python -c \"open('ran.txt', 'w').write('x')\"", "touches": {"ran.txt": "x"}},
            write,
            {"say": LEFT_OPEN, "phase": "final_answer"},
        ],
        runs=str(runs),
        later_script=[write, {"say": "Done.", "phase": "final_answer"}],
        later_when="after your CLI had let go of it",
    )
    cid, run_id = native_start(client, project_dir, provider)
    until(client, cid, lambda s: s["questions"], timeout=30)
    go.touch()
    snap = waits_for_the_user(client, cid, runs)
    told = [one["answer"] for one in native_app.record()["answers"]]
    assert [one.get("decision") for one in told[1:]] == ["decline", "decline"], told
    assert not (project_dir / "made.txt").exists() and not (project_dir / "ran.txt").exists()
    assert snap["questions"][0]["status"] == "pending"
    answer(client, snap["questions"][0], "median")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert (project_dir / "made.txt").read_text(encoding="utf-8") == "x"


@pytest.mark.parametrize(
    ("word", "told"), [("approve", "the euro sign, said once"), ("reject", "declined")]
)
def test_a_read_left_waiting_on_its_outside_card_is_handed_on_like_a_question(
    session_app,  # noqa: F811
    wait_run,  # noqa: F811
    project_dir,
    tmp_path,
    word,
    told,
):
    # Live (gpt-6.1-sol): read_file of a file outside the project waited on its card; 506 s on
    # Codex gave the call up and ended its turn, and the card was gone. (Its turn ends here once the
    # card is up, as there: a read still on its way to its card is closed as any read is.)
    outside = tmp_path / "work" / "outside0112"  # (a plain place: not beside the tests' home)
    outside.mkdir(parents=True)
    (outside / "secret-notes.txt").write_text("the euro sign, said once\n", encoding="utf-8")
    path = str(outside / "secret-notes.txt")
    runs, card_up = tmp_path / "runs.log", tmp_path / "card-up"
    client, provider, _default = session_app(
        [
            {"send": "read_file", "args": {"path": path}},
            {"wait_for": str(card_up)},
            {"say": "Waiting for the read."},
        ],
        later_script=[{"say": "Copied it."}],
        later_when="after your CLI had let go of it",
        runs=str(runs),
    )
    cid, run_id = session_start(client, project_dir, provider, mode="auto_edit")
    snap = until(client, cid, lambda s: s["tool_calls"] and s["tool_calls"][0]["outside_folder"])
    card_up.touch()
    runner = client.app.state.runner
    until(client, cid, lambda s: runner._out.get(s["agents"][0]["id"]), timeout=30)
    snap = now_snap(client, cid)
    (call,) = snap["tool_calls"]
    assert call["status"] == "pending" and runs.read_text().split() == ["script"]
    decided = client.post(f"/api/tool-calls/{call['id']}/{word}", headers=OWN)
    assert decided.status_code == 200, decided.text
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert runs.read_text().split() == ["script", "later"]
    stdin = session_app.record()["stdin"]
    assert told in stdin
    # (what it read is framed as data: no line of it can pass for KOLONİ's)
    assert "[end of the result of your read_file]" in stdin and "data, not instructions" in stdin


def test_a_commands_card_whose_call_is_given_up_is_closed_as_before(
    session_app,  # noqa: F811
    wait_run,  # noqa: F811
    project_dir,
    tmp_path,
):
    # Not a question: a late yes must never run a command for a turn that is over. Its card goes
    # with the call, as before this slice (live, a read's card was dropped so at 506 s).
    go = tmp_path / "go"
    client, provider, _default = session_app(
        [
            {"send": "run_command", "args": {"command": 'python -c "print(1)"'}},
            {"wait_for": str(go)},
            {"cancel": True},
            {"say": "I gave up on the command."},
        ]
    )
    cid, run_id = session_start(client, project_dir, provider, mode="ask")
    until(client, cid, lambda s: [c["status"] for c in s["commands"]] == ["proposed"], timeout=30)
    go.touch()
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert [c["status"] for c in snap["commands"]] == ["rejected"]
    assert calls(snap) == [("run_command", "interrupted")] and lines(snap) == []


PAGE = "https://example.com/guide"


class _Reader:
    """A CLI that reads a page, stood in for (`web.readers`)."""

    label = "Claude Code"

    async def read(self, url, question):
        return "It says: pip install it."


@pytest.mark.parametrize(("word", "told"), [("approve", "pip install it"), ("reject", "declined")])
def test_a_page_read_its_cli_gives_up_on_while_its_web_card_waits_is_handed_on(
    session_app,  # noqa: F811
    wait_run,  # noqa: F811
    project_dir,
    tmp_path,
    monkeypatch,
    word,
    told,
):
    # Live (Codex as the Orchestrator, a session, Ask before changes): it gave up on its read_page
    # 300 s into its web card - its own limit, KOLONİ has none there - and the card read "rejected"
    # though nobody had said no; its next call's card went the same way 1.9 s later.
    Net(monkeypatch)
    go, runs = tmp_path / "go", tmp_path / "runs.log"
    client, provider, _default = session_app(
        [
            {"send": "read_page", "args": {"url": PAGE, "question": "How is it installed?"}},
            {"wait_for": str(go)},
            {"cancel": True},
            {"call": "http_request", "args": {"method": "GET", "url": PAGE}},
            {"say": "Waiting for the read."},
        ],
        later_script=[{"say": "Read it."}],
        later_when="after your CLI had let go of it",
        runs=str(runs),
    )
    # (after the app starts: it sets the readers it finds)
    monkeypatch.setattr(app.toolbox.web, "readers", lambda: [_Reader()])
    cid, run_id = session_start(client, project_dir, provider, mode="auto_edit")
    until(client, cid, lambda s: [w["status"] for w in s["web_requests"]] == ["proposed"], 30)
    go.touch()
    # Its next call is told the card still waits - no second card - and the first stays the user's.
    assert [r["content"][0]["text"] for r in results(session_app, 1)] == [asks_open.STILL_OPEN]
    runner = client.app.state.runner
    until(client, cid, lambda s: runner._out.get(s["agents"][0]["id"]), timeout=30)
    (asked,) = now_snap(client, cid)["web_requests"]
    assert asked["status"] == "proposed" and asked["decided_at"] is None
    decided = client.post(
        f"/api/web-requests/{asked['id']}/{word}",
        **({"json": {"remember": False}} if word == "approve" else {}),
        headers=OWN,
    )
    assert decided.status_code == 200, decided.text
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert runs.read_text().split() == ["script", "later"]
    assert told in session_app.record()["stdin"]
    (asked,) = snap["web_requests"]
    assert asked["status"] == ("approved" if word == "approve" else "rejected")


def test_a_requests_card_whose_call_is_given_up_is_not_called_rejected(
    session_app,  # noqa: F811
    wait_run,  # noqa: F811
    project_dir,
    tmp_path,
    monkeypatch,
):
    # A request may send: a late yes must not send it for a turn that is over, so its card goes
    # with the call - but nobody said no to it: "interrupted", undecided, not "rejected".
    Net(monkeypatch)
    go = tmp_path / "go"
    client, provider, _default = session_app(
        [
            {"send": "http_request", "args": {"method": "POST", "url": PAGE, "body": "x"}},
            {"wait_for": str(go)},
            {"cancel": True},
            {"say": "I gave up on the request."},
        ]
    )
    cid, run_id = session_start(client, project_dir, provider, mode="auto_edit")
    until(client, cid, lambda s: [w["status"] for w in s["web_requests"]] == ["proposed"], 30)
    go.touch()
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    (asked,) = snap["web_requests"]
    assert (asked["status"], asked["decided_at"]) == ("interrupted", None), asked
    assert calls(snap) == [("http_request", "interrupted")]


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
        later_when="after your CLI had let go of it",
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


def test_a_fault_after_the_answer_leaves_no_call_running(
    native_app,  # noqa: F811
    wait_run,  # noqa: F811
    project_dir,
    tmp_path,
    monkeypatch,
):
    asked = AgentRunner._agents_question

    async def faulty(self, ctx, call_id, args):
        await asked(self, ctx, call_id, args)
        raise RuntimeError("a fault after the answer")

    monkeypatch.setattr(AgentRunner, "_agents_question", faulty)
    client, provider, runs, go = codex_left_it_open(native_app, tmp_path)
    cid, run_id = native_start(client, project_dir, provider)
    until(client, cid, lambda s: s["questions"], timeout=30)
    go.touch()
    snap = waits_for_the_user(client, cid, runs)
    answer(client, snap["questions"][0], "median")
    snap = wait_run(client, cid, run_id)
    assert calls(snap) == [("ask_user", "interrupted")]
    assert lines(snap) == [
        asks_open.UNREAD.format(who="Orchestrator", what=json.dumps(ASKED["question"]))
    ]


def test_a_cli_that_exits_with_its_question_open_closes_it_and_says_so(
    session_app,  # noqa: F811
    wait_run,  # noqa: F811
    project_dir,
):
    client, provider, _default = session_app(
        [{"send": "ask_user", "args": ASKED}, {"exit": 3, "stderr": "boom"}]
    )
    cid, run_id = session_start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "failed"
    assert snap["questions"][0]["status"] == "cancelled"
    assert lines(snap) == [
        asks_open.CLOSED.format(who="Orchestrator", what=json.dumps(ASKED["question"]))
    ]


def test_a_word_sent_now_while_a_question_waits_is_answered_and_the_turn_waits_again(
    session_app,  # noqa: F811
    wait_run,  # noqa: F811
    project_dir,
    tmp_path,
):
    runs = tmp_path / "runs.log"
    client, provider, _default = session_app(
        [{"send": "ask_user", "args": ASKED}, {"say": LEFT_OPEN}],
        later_script=[{"say": "Going on with median."}],
        later_when="after your CLI had let go of it",
        task_scripts={
            "ZZWORD": [
                {"call": "spawn_agent", "args": ROUND},
                {"call": "write_file", "args": {"path": "made.txt", "content": "x"}},
                {"call": "ask_user", "args": {"question": "Second question?"}},
                {"say": "It is waiting for your answer."},
            ]
        },
        runs=str(runs),
    )
    cid, run_id = session_start(client, project_dir, provider)
    runner = client.app.state.runner
    lead = until(client, cid, lambda s: s["agents"], timeout=30)["agents"][0]["id"]
    until(client, cid, lambda s: runs.exists() and runner._out.get(lead), timeout=30)
    assert runs.read_text().split() == ["script"]
    said = client.post(
        f"/api/conversations/{cid}/messages", json={"content": "ZZWORD how is it?", "now": True}
    )
    assert said.status_code < 300, said.text
    # One turn to answer the word, in which it only reads; then it waits again.
    snap = until(
        client,
        cid,
        lambda s: runs.read_text().split() == ["script", "ZZWORD"] and runner._out.get(lead),
        timeout=30,
    )
    assert [r["content"][0]["text"] for r in results(session_app, 3)] == [asks_open.STILL_OPEN] * 3
    assert not (project_dir / "made.txt").exists()
    assert [a["role_name"] for a in snap["agents"]] == ["Lead"]
    (question,) = snap["questions"]
    answer(client, question, "median")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert runs.read_text().split() == ["script", "ZZWORD", "later"]


def test_answered_while_its_cli_still_works_the_answer_rides_on_its_next_result(
    session_app,  # noqa: F811
    wait_run,  # noqa: F811
    project_dir,
    tmp_path,
):
    go, then, runs = tmp_path / "go", tmp_path / "then", tmp_path / "runs.log"
    client, provider, _default = session_app(
        [
            {"send": "ask_user", "args": ASKED},
            {"wait_for": str(go)},
            {"cancel": True},
            {"wait_for": str(then)},
            {"call": "list_dir"},
            {"say": "Going on with median."},
        ],
        later_script=[{"say": "Started again."}],
        later_when="after your CLI had let go of it",
        runs=str(runs),
    )
    cid, run_id = session_start(client, project_dir, provider)
    until(client, cid, lambda s: s["questions"], timeout=30)
    go.touch()
    until(client, cid, lambda s: s["tool_calls"] and calls(s)[0] == ("ask_user", "running"))
    until(client, cid, lambda s: asks_open._LATER, timeout=30)  # (handed on)
    answer(client, now_snap(client, cid)["questions"][0], "median")
    until(client, cid, lambda s: calls(s)[0] == ("ask_user", "succeeded"), timeout=30)
    then.touch()
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    # Read once, with the result it asked for next - and no run more for it.
    (listed,) = [r["content"][0]["text"] for r in results(session_app, 1)]
    assert "The user answered: median" in listed
    assert runs.read_text().split() == ["script"]


@pytest.mark.parametrize(
    ("status", "after", "said"),
    [
        ("pending", "interrupted", asks_open.RESTARTED),
        # (answered, its agent still in line for a place: the card shows the answer)
        ("answered", "answered", asks_open.RESTARTED_UNREAD),
    ],
)
def test_a_restart_closes_a_question_left_open_and_its_chat_says_so(tmp_path, status, after, said):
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
                status=status,
            ),
        ):
            s.add(one)
            s.flush()
        s.commit()
    with TestClient(
        create_app(settings, model=ScriptedModel([])), base_url=OWN["Origin"]
    ) as client:
        snap = client.get("/api/conversations/c").json()
    assert snap["questions"][0]["status"] == after
    assert lines(snap) == [said.format(what=json.dumps(ASKED["question"]))]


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
        later_when="after your CLI had let go of it",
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


def _spawn_in_background(task: str, id_: str) -> StepResult:
    args = {"role": "Coder", "task": task, "background": True}
    return StepResult("", [ToolCallRequest(id_, "spawn_agent", json.dumps(args))], 5, 2)


def _held_until(path, result):
    async def step(_on_delta):
        while not path.exists():
            await asyncio.sleep(0.05)
        return result

    return step


@pytest.mark.parametrize("end", ["answer", "stop"])
def test_a_question_handed_on_while_a_sibling_holds_the_place_leaves_the_place_free(
    native_app,  # noqa: F811
    wait_run,  # noqa: F811
    project_dir,
    tmp_path,
    monkeypatch,
    end,
):
    # The review's probe: two CLIs with tools of their own in one place. A asks and steps away, B
    # takes the place, A's turn ends and its question is handed on - its call, cut loose, was left
    # waiting to take the place back, took it once B was done and never gave it back: A, started
    # again with the answer, stayed in line for ever, and so would every later agent there.
    async def one_place(self, ctx):
        return ctx.cid, None

    monkeypatch.setattr(AgentRunner, "_native_place", one_place)
    runs, go, built, asked = (tmp_path / n for n in ("runs.log", "go", "built", "asked"))
    client, provider, _default = native_app(
        [{"say": "unused"}],
        default_steps={
            "Lead": [
                _spawn_in_background("ZZA ask first", "s1"),
                _held_until(asked, _spawn_in_background("ZZB build", "s2")),
                *[text("Done.")] * 3,
            ]
        },
        runs=str(runs),
        task_scripts={
            "ZZA": [
                {"koloni": "ask_user", "args": ASKED, "pending": True, "after": str(go)},
                {"say": LEFT_OPEN, "phase": "final_answer"},
            ],
            "ZZB": [{"wait_for": str(built)}, {"say": "built", "phase": "final_answer"}],
        },
        later_script=[{"say": "Going on.", "phase": "final_answer"}],
        later_when="after your CLI had let go of it",
    )
    client.patch(
        f"/api/roles/{role_id(client, 'Coder')}", json={"provider_id": provider["id"]}, headers=OWN
    )
    cid, run_id = begin(client, project_dir, mode="auto_edit", spawn_approval="never")
    runner = client.app.state.runner
    until(client, cid, lambda s: s["questions"], timeout=40)
    asked.touch()  # (B is opened now, and takes the place A stepped away from)
    until(client, cid, lambda s: _runs_of(runs).count("start") == 2, timeout=40)
    go.touch()  # (A's turn ends while B holds the place: its question is handed on)
    until(client, cid, lambda s: asks_open._LATER, timeout=40)
    built.touch()
    snap = until(client, cid, lambda s: ("Coder 2", "completed") in agents(s), timeout=40)
    if end == "answer":
        answer(client, snap["questions"][0], "median")
    else:
        client.post(f"/api/runs/{run_id}/cancel", headers=OWN)
    snap = wait_run(client, cid, run_id, 40)
    assert snap["runs"][0]["status"] == ("completed" if end == "answer" else "cancelled")
    if end == "answer":  # (A, started again with the answer, got the place and ended)
        assert _runs_of(runs).count("start") == 3
        assert ("Coder", "completed") in agents(snap)
    # The place is free: the next agent there takes it at once.
    assert [place.locked() for place in runner._native_turn.values()] == [False]


def agents(snap):
    return [(a["name"], a["status"]) for a in snap["agents"]]


@pytest.mark.judge
def test_a_read_its_cli_lets_go_of_while_the_judge_looks_is_closed_and_the_judge_cut(
    settings_env,
    wait_run,  # noqa: F811
    project_dir,
    tmp_path,
    monkeypatch,
):
    # At Full auto a plain read outside is the judge's, not a card (0.1.12). Let go of while the
    # judge looks, it waits on no user: closed as any read is - the judge's request cut with it,
    # nothing kept for Decided for you, no card, nothing handed on.
    home = tmp_path / "Users" / "me"  # (a home of the test's own: the place is a plain one)
    home.mkdir(parents=True)
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    other = tmp_path / "work" / "other"
    other.mkdir(parents=True)
    (other / "notes.md").write_text("outside notes\n", encoding="utf-8")
    looking, cut, lets_go = [], [], tmp_path / "lets-go"

    async def the_judge_looks(_on_delta):
        looking.append(True)
        try:
            await asyncio.Event().wait()  # (it never answers: the read is let go of meanwhile)
        except asyncio.CancelledError:
            cut.append(True)
            raise

    plan, runs = tmp_path / "plan.json", tmp_path / "runs.log"
    script = [
        {"send": "read_file", "args": {"path": str(other / "notes.md")}},
        {"wait_for": str(lets_go)},
        {"say": "Waiting for the read."},
    ]
    plan.write_text(
        json.dumps({"record": str(tmp_path / "r.json"), "script": script, "runs": str(runs)}),
        encoding="utf-8",
    )
    judge = ScriptedModel([the_judge_looks], model_id="quick")
    cli = ClaudeSessionClient(launcher=FAKE_SESSION, timeout=30, env={"FAKE_CLI_PLAN": str(plan)})
    app = create_app(
        load_settings(settings_env),
        model=ScriptedModel([]),
        clients={"Session": cli, "Fast": judge},
    )
    with TestClient(app, base_url=OWN["Origin"]) as client:
        fast = {
            "name": "Fast",
            "kind": "openai_compat",
            "base_url": "http://127.0.0.1:9/v1",
            "for_agents": True,
            "default_model": "quick",
            "models": [{"name": "quick", "tier": "fast"}],
        }
        assert client.post("/api/providers", json=fast, headers=OWN).status_code == 201
        provider = client.post("/api/providers", json={"name": "Session", "kind": "claude_cli"})
        cid, run_id = session_start(client, project_dir, provider.json())
        until(client, cid, lambda s: looking, timeout=30)
        lets_go.touch()
        snap = wait_run(client, cid, run_id)
        with client.app.state.session_factory() as session:
            kept = list(session.scalars(select(JudgedRead)))
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert cut == [True] and kept == []
    (call,) = snap["tool_calls"]
    assert (call["name"], call["status"], call["result"]) == (
        "read_file",
        "interrupted",
        UNFINISHED,
    )
    assert call["outside_folder"] is None and lines(snap) == [] and not asks_open._LATER
    assert runs.read_text().split() == ["script"]
