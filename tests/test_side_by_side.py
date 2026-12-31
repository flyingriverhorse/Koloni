"""An Orchestrator on a CLI sends two finished agents on in one reply: both work at the same time,
as two it opens do, and their replies come to it as reports. (Measured 30 Dec 2026: each message was
answered only with its reply, and a CLI makes the calls of one reply one after another - so the
agents went on in turns, and a word of the user's waited for all of them.) Natively too, agents that
only look at the project look at it together. Stand-in CLIs and models only."""

import asyncio
from types import SimpleNamespace

import pytest

from app.agent.message_modes import on_a_cli
from app.llm.model_cli import CliStepClient
from app.toolbox.tools import message_schema
from app.toolbox.tools_at_work import REPLIES_LATER, REPLIES_WAITED, returns_at_once
from app.workspace import copies
from tests.conftest import Gate, scaled
from tests.kept_helpers import OWN
from tests.test_chat_flow import text
from tests.test_claim_scenarios import git_project
from tests.test_claude_native import claude_app  # noqa: F401  (a fixture)
from tests.test_claude_native import start as claude_start
from tests.test_native_agent import native_app  # noqa: F401  (a fixture)
from tests.test_native_agent import start as native_start
from tests.test_parallel import statuses, until
from tests.test_send_now import now
from tests.test_session_agent import _local, session_app  # noqa: F401  (a fixture)
from tests.test_session_agent import start as session_start
from tests.test_spawn import role_id
from tests.test_take_in_scenarios import needs_git

LONG = 60
LOOKED = "Looked again.\n\n## Findings\n- the total is wrong | kind: code | role: Coder | blocking"


@pytest.fixture(params=["session", "native"])
def cli(request):
    """An Orchestrator on a stand-in CLI: (its app, how a script's step calls KOLONİ, its start)."""
    app = request.getfixturevalue(f"{request.param}_app")
    if request.param == "session":
        return app, "call", session_start
    return app, "koloni", native_start


def once(client, cid, ready):
    """`until`, saying what the chat holds where it never comes."""
    seen = []
    try:
        return until(client, cid, lambda s: seen.append(s) or ready(s), timeout=LONG)
    except AssertionError as exc:
        said = [(m["role"], m["run_id"][:4], m["content"][:300]) for m in seen[-1]["messages"]]
        runs = [(r["id"][:4], r["status"], r["error"]) for r in seen[-1]["runs"]]
        raise AssertionError((str(exc)[:300], runs, said)) from None


def asks(verb, tool, **args):
    return {verb: tool, "args": args}


def sent_on(cli, project_dir, tmp_path, first_answer=()):
    """The Coder and the Reviewer (API models) finished their first task; then both are sent on in
    one reply of the CLI's. Both at work on it now: (client, cid, run_id, their gates)."""
    app, verb, start = cli
    done, coder, reviewer = tmp_path / "done", Gate(), Gate()
    sends = [
        asks(verb, "message_agent", to="Coder", message="mend this"),
        asks(verb, "message_agent", to="Reviewer", message="look again"),
        {"say": "Both are asked."},
    ]
    client, provider, _default = app(
        [
            asks(verb, "spawn_agent", role="Coder", task="do A"),
            asks(verb, "spawn_agent", role="Reviewer", task="review it"),
            *(first_answer or [{"wait_for": str(done)}]),
            *([] if first_answer else sends),
        ],
        default_steps={
            "Coder": [text("First: A done"), coder.step(text("A mended"))],
            "Reviewer": [text("First: fine"), reviewer.step(text(LOOKED))],
        },
        later_script=[{"say": "Read."}],  # (an answer their first reports wake)
        later_when="First:",
    )
    for role in ("Coder", "Reviewer"):
        there = client.patch(
            f"/api/roles/{role_id(client, role)}", json={"provider_id": _local(client)["id"]}
        )
        assert there.status_code == 200, there.text
    cid, run_id = start(client, project_dir, provider)
    both = {"Coder": "completed", "Reviewer": "completed"}
    once(client, cid, lambda s: both.items() <= statuses(s).items())
    if first_answer:  # (a later answer sends them on: agents of an earlier one)
        once(client, cid, lambda s: all(over(r) for r in s["runs"]))
        app.rescript(sends)
        said = client.post(f"/api/conversations/{cid}/messages", json={"content": "mend it"})
        run_id = said.json()["run"]["id"]
    done.touch()
    # (the Reviewer at work while the Coder still is)
    once(client, cid, lambda _s: all(one._partial_seen.is_set() for one in (coder, reviewer)))
    return client, cid, run_id, coder, reviewer


def over(run):
    return run["status"] not in ("running", "queued", "waiting")


def replies(snap):
    """The agents' words the Orchestrator was handed, as one text."""
    return str(
        [m["content"] for m in snap["messages"] if m["role"] == "agent" and m["delivered_at"]]
    )


def sent(snap):
    return [t for t in snap["tool_calls"] if t["name"] == "message_agent"]


@pytest.mark.parametrize(
    "earlier", [False, pytest.param(True, marks=needs_git)], ids=["this_answers", "an_earlier_ones"]
)
def test_two_sent_on_in_one_reply_work_at_the_same_time_and_their_replies_reach_it(
    cli, wait_run, project_dir, tmp_path, monkeypatch, earlier
):
    if earlier:
        git_project(project_dir, monkeypatch)
    first = [{"say": "Both are at work."}] if earlier else ()
    client, cid, run_id, coder, reviewer = sent_on(cli, project_dir, tmp_path, first)
    snap = once(client, cid, lambda s: "Both are asked." in str(s["messages"]))
    assert len(sent(snap)) == 2 and not over(next(r for r in snap["runs"] if r["id"] == run_id))
    app, _verb, _start = cli
    told = [r["content"][0]["text"] for r in app.record()["results"]][-2:]
    assert [one.split(",")[0] for one in told] == ["started: Coder", "started: Reviewer"]
    app.rescript([{"say": "Read both."}])
    coder.release()
    reviewer.release()
    both = lambda s: all(one in replies(s) for one in ("A mended", "Looked again."))  # noqa: E731
    snap = once(client, cid, lambda s: both(s) and all(over(r) for r in s["runs"]))
    assert [r["error"] for r in snap["runs"]] == [None] * len(snap["runs"])
    # Each reply is on record once as a note, read - with what KOLONİ says of its findings.
    notes = [m for m in snap["messages"] if m["role"] == "agent" and m["delivered_at"]]
    assert len([m for m in notes if "A mended" in m["content"]]) == 1
    (looked,) = [m for m in notes if "Looked again." in m["content"]]
    assert "mark_findings" in looked["content"], looked["content"]


def test_a_word_of_the_users_is_read_while_both_sent_on_still_work(cli, project_dir, tmp_path):
    client, cid, run_id, coder, reviewer = sent_on(cli, project_dir, tmp_path)
    once(client, cid, lambda s: statuses(s).get("Lead") == "waiting")
    cli[0].rescript([{"say": "I stop there."}])
    assert now(client, cid, "enough, finish").status_code < 300
    snap = once(client, cid, lambda s: "I stop there." in str(s["messages"]))
    assert {statuses(snap)[one] for one in ("Coder", "Reviewer")} == {"running"}
    assert "enough, finish" in cli[0].record()["stdin"]
    cli[0].rescript([{"say": "Read both."}])
    coder.release()
    reviewer.release()
    once(client, cid, lambda s: all(over(r) for r in s["runs"]))


def test_stop_ends_both_sent_on(cli, wait_run, project_dir, tmp_path):
    client, cid, run_id, coder, reviewer = sent_on(cli, project_dir, tmp_path)
    assert client.post(f"/api/runs/{run_id}/cancel").status_code == 202
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "cancelled"
    assert {statuses(snap)[one] for one in ("Coder", "Reviewer")} == {"cancelled"}
    assert not any(client.app.state.runner._later_work.values())


@needs_git
@pytest.mark.parametrize("alone", [False, True], ids=["everything", "that_one"])
def test_a_stop_after_the_answer_closes_the_call_that_sent_it_on(
    cli, project_dir, tmp_path, monkeypatch, alone
):
    """Stop everything left the Orchestrator's message_agent "running" for good (31 Dec 2026)."""
    git_project(project_dir, monkeypatch)
    first = [{"say": "Both are at work."}]
    client, cid, run_id, _coder, reviewer = sent_on(cli, project_dir, tmp_path, first)
    cli[0].rescript([{"say": "Read it."}])
    reviewer.release()  # (the answer waits for one that only looks, not for the Coder)
    snap = once(client, cid, lambda s: all(over(r) for r in s["runs"]))
    (coder,) = [a for a in snap["agents"] if a["run_id"] == run_id and a["name"] == "Coder"]
    assert coder["status"] == "running"
    stop = f"/api/agents/{coder['id']}/stop" if alone else "/api/hold"
    assert client.post(stop, headers=OWN).status_code in (200, 204)
    now_on = lambda s: next(a["status"] for a in s["agents"] if a["id"] == coder["id"])  # noqa: E731
    once(client, cid, lambda s: now_on(s) == "cancelled")
    snap = once(client, cid, lambda s: all(t["ended_at"] for t in s["tool_calls"]))
    (call,) = [t for t in sent(snap) if t["id"] == coder["tool_call_id"]]
    assert call["status"] == ("failed" if alone else "interrupted"), call


def test_stop_as_the_clis_answer_ends_still_ends_both(
    cli, wait_run, project_dir, tmp_path, monkeypatch
):
    """That moment's Stop was swallowed: the Orchestrator went on to wait for its agents (macOS)."""
    over, stopped = CliStepClient._turn_over, []

    async def stopped_here(self, *ending):
        if not stopped:  # (the Orchestrator's: its agents are on API models)
            stopped.append(self)
            asyncio.current_task().cancel()  # (what Stop does: `AgentRunner.cancel`)
        return await over(self, *ending)

    monkeypatch.setattr(CliStepClient, "_turn_over", stopped_here)
    client, cid, run_id, _coder, _reviewer = sent_on(cli, project_dir, tmp_path)
    snap = wait_run(client, cid, run_id)
    assert stopped and set(statuses(snap).values()) == {"cancelled"}, statuses(snap)


@pytest.mark.parametrize("kind", ["native", "session", None])
def test_only_an_orchestrator_on_a_cli_is_told_that_the_reply_comes_later(kind):
    model = SimpleNamespace(**{kind: True} if kind else {})
    lead = SimpleNamespace(depth=0, answering=False, discussion=False, model=model)
    assert on_a_cli(lead) == bool(kind)
    for other in ({"depth": 1}, {"answering": True}, {"discussion": True}):
        assert not on_a_cli(SimpleNamespace(**{**vars(lead), **other}))
    for one in (True, False):
        schemas = [message_schema([])]
        returns_at_once(model, schemas, one)
        said = schemas[0]["function"]["description"]
        later = bool(kind) and one
        assert (REPLIES_LATER in said, REPLIES_WAITED in said) == (later, not later)


@pytest.mark.parametrize("second", ["Security reviewer", "Tester", "Researcher"])
def test_two_that_only_look_work_together_in_the_project_and_nobody_waits_for_them(
    claude_app,  # noqa: F811
    project_dir,
    tmp_path,
    second,
):
    """Natively, in a folder no git holds: each in the chat's own project, as its Orchestrator is.
    What a command of one wrote there is not known to be anybody's; what the Orchestrator's own
    tool wrote meanwhile is its own."""
    go, on, starts = tmp_path / "go", tmp_path / "on", tmp_path / "record.json.starts"
    first = tmp_path / "first"
    junk = {"tool": "Bash", "input": {"command": "python try.py"}, "write": ["junk.txt", "x\n"]}
    new = {"file_path": f"{project_dir.as_posix()}/lead.txt", "content": "mine\n"}
    client, provider, _default = claude_app(
        [],
        timeout=int(scaled(LONG)),  # (they say nothing while the test holds them)
        sessions=["fake-session"],  # (a woken start goes on in it: one start, one script)
        at_start={
            "1": [
                {"koloni": "spawn_agent", "args": {"role": "Reviewer", "task": "look at it"}},
                {"wait_for": str(first)},  # (a start's script goes by its number)
                {"koloni": "spawn_agent", "args": {"role": second, "task": "look too"}},
                {"wait_for": str(on)},
                {"tool": "Write", "input": new, "write": ["lead.txt", "mine\n"]},
                {"say": "Both look at it."},
            ],
            "2": [{"wait_for": str(go)}, junk, {"say": "It holds."}],
            "3": [{"wait_for": str(go)}, {"say": "It holds."}],
            "4": [{"say": "I stop there."}],
            "5": [{"say": "Read both."}],
        },
    )
    cid, _run = claude_start(client, project_dir, provider, "full_auto")
    begun = lambda: len(starts.read_text(encoding="utf-8").splitlines()) if starts.exists() else 0  # noqa: E731
    once(client, cid, lambda _s: begun() >= 2)
    first.touch()
    once(client, cid, lambda _s: begun() >= 3)  # (all three CLIs run at once)
    on.touch()
    once(client, cid, lambda s: "Both look at it." in str(s["messages"]))
    once(client, cid, lambda s: statuses(s).get("Lead") == "waiting")
    assert now(client, cid, "enough, finish").status_code < 300
    snap = once(client, cid, lambda s: "I stop there." in str(s["messages"]))
    assert {statuses(snap)[one] for one in ("Reviewer", second)} == {"running"}
    go.touch()
    snap = once(client, cid, lambda s: "Read both." in str(s["messages"]))
    snap = once(client, cid, lambda s: all(over(r) for r in s["runs"]))
    assert [r["error"] for r in snap["runs"]] == [None] * len(snap["runs"])
    by = {a["id"]: a["name"] for a in snap["agents"]}
    seen = {(c["path"], c["origin"], by[c["agent_id"]]) for c in snap["file_changes"]}
    assert ("lead.txt", "cli", "Lead") in seen or ("lead.txt", "cli_told", "Lead") in seen, seen
    assert {origin for path, origin, _who in seen if path == "junk.txt"} == {"beside"}, seen


def test_what_one_that_only_looks_wrote_is_not_put_down_to_the_orchestrator_beside_it(
    claude_app,  # noqa: F811
    project_dir,
    tmp_path,
):
    """Its command wrote a file while the Orchestrator, which writes, works on: a look of the
    Orchestrator's finds it, and says it as not known whose."""
    done, on = tmp_path / "done", tmp_path / "on"
    junk = {"tool": "Bash", "input": {"command": "python try.py"}, "write": ["junk.txt", "x\n"]}
    own = {"tool": "Bash", "input": {"command": "dir"}, "result": "junk.txt"}
    client, provider, _default = claude_app(
        [],
        timeout=int(scaled(LONG)),  # (they say nothing while the test holds them)
        sessions=["fake-session"],  # (a woken start goes on in it: one start, one script)
        at_start={
            "1": [
                {"koloni": "spawn_agent", "args": {"role": "Reviewer", "task": "look at it"}},
                {"wait_for": str(on)},
                own,
                {"say": "It looks at it."},
            ],
            "2": [junk, {"say": "Tried it."}, {"wait_for": str(done)}, {"say": "It holds."}],
            "3": [{"say": "Read it."}],
        },
    )
    cid, _run = claude_start(client, project_dir, provider, "full_auto")
    once(client, cid, lambda s: "Tried it." in str(s["messages"]))
    on.touch()
    once(client, cid, lambda s: "It looks at it." in str(s["messages"]))
    done.touch()
    once(client, cid, lambda s: "Read it." in str(s["messages"]))
    snap = once(client, cid, lambda s: all(over(r) for r in s["runs"]))
    seen = [(c["path"], c["origin"]) for c in snap["file_changes"]]
    assert set(seen) == {("junk.txt", "beside")}, seen


@pytest.mark.parametrize("why", ["no_git", pytest.param("too_big", marks=needs_git)])
def test_one_that_writes_in_the_project_itself_is_still_waited_for(
    native_app,  # noqa: F811
    wait_run,
    project_dir,
    monkeypatch,
    why,
):
    """Both natively, git holding no branch: one such works there at a time, so the message's call
    waits for the reply - and the answer comes to its end."""
    if why == "too_big":
        git_project(project_dir, monkeypatch)
        monkeypatch.setattr(copies, "MAX_FILES", 0)
    client, provider, _default = native_app(
        [
            {"koloni": "spawn_agent", "args": {"role": "Coder", "task": "task-1"}},
            {"koloni": "message_agent", "args": {"to": "Coder", "message": "once more"}},
            {"say": "Done."},
        ],
        task_scripts={"once more": [{"say": "Mended."}], "task-1": [{"say": "Made."}]},
    )
    path = f"/api/providers/{provider['id']}"
    assert client.patch(path, json={"for_agents": True}, headers=OWN).status_code == 200
    cid, run_id = native_start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    (sent_on,) = sent(snap)
    assert sent_on["result"].startswith("Coder replied:") and "Mended." in sent_on["result"]
