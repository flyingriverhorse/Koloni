"""D3 (0.1.11): one agent stopped - by the user from its box (`POST /api/agents/{id}/stop`) or by
the Orchestrator that opened it (`stop_agent`): its work so far kept for the user's Take in,
nothing of it in the project, its cards closed, the rest of the turn going on."""

import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import delete

from app.agent.words import (
    STOP_ASKED,
    STOP_DONE,
    STOP_DONE_HERE,
    STOP_DONE_NOTHING,
    STOP_DONE_UNSEEN,
    USER_STOPPED,
    YOU_STOPPED,
    YOU_STOPPED_BRANCH,
    YOU_STOPPED_NOTHING,
)
from app.db.models import Agent, ToolCall
from tests.conftest import Gate
from tests.test_agent_commands import cmd
from tests.test_background_spawn import bg, said_in, tool_result
from tests.test_chat_flow import text
from tests.test_claim_scenarios import agent, git_project, setup, write
from tests.test_copy_runner import began
from tests.test_parallel import statuses, until
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import LONG, needs_git, ready
from tests.test_wake_scenarios import settled, woken_one

ORIGIN = {"Origin": "http://127.0.0.1:8790"}


def stop(client, agent_id, headers=ORIGIN):
    return client.post(f"/api/agents/{agent_id}/stop", headers=headers)


def lines(snap):
    return [m["content"] for m in snap["messages"] if m["role"] == "koloni"]


def test_the_users_stop_ends_one_background_child_and_keeps_its_copy(
    make_client, wait_run, project_dir, monkeypatch
):
    git_project(project_dir, monkeypatch)  # (the Coder works on a branch of its own)
    a, b = Gate(), Gate()
    client, model, cid, run_id = setup(
        make_client,
        project_dir,
        {
            "Lead": [
                step(bg("Coder", "do A", "s1"), bg("Tester", "do B", "s2")),
                text("asked"),
                text("Coder stopped"),
                text("all read"),
                text("all read"),
            ],
            "Coder": [step(write("a.txt", "A")), a.step(text("A done"))],
            "Tester": [b.step(text("B done"))],
        },
    )
    # (each worktree is made before its agent starts: git's own time, past the gates' 5 s)
    began(client, cid, "write_file")
    until(client, cid, lambda s: statuses(s).get("Tester") == "running", timeout=LONG)
    a.wait_partial()
    b.wait_partial()
    # (on a branch each works on past its Lead's answer, which is over: a report wakes another)
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert agent(snap, "Coder")["copy"]["state"] == "own"  # (in its branch's worktree)
    assert stop(client, agent(snap, "Coder")["id"]).status_code == 204
    # (its stop commits its half work on its branch: git's own time)
    snap = until(client, cid, lambda s: statuses(s)["Coder"] == "cancelled", timeout=LONG)
    assert statuses(snap)["Tester"] == "running"  # the other goes on
    assert not (project_dir / "a.txt").exists()  # nothing reached the project
    assert agent(snap, "Coder")["error"] == "stopped by the user"
    b.release()
    a.release()
    # (the stopped Coder wakes nothing: the one woken answer is the Tester's report's - waited for
    # whole, as `settled` alone can fall between the Tester's end and that answer's start)
    woken_one(client, cid, LONG)
    snap = settled(client, cid, LONG)
    # Its opener's answer was over: KOLONİ's word is a note its next answer reads - the one the
    # Tester's report wakes (`stop_agent`'s `_adopt_notes`).
    assert said_in(model.calls_of["Lead"][2], USER_STOPPED.format(name="Coder")) == 1
    assert [r["status"] for r in snap["runs"]] == ["completed"] * len(snap["runs"]), snap["runs"]
    assert statuses(snap)["Tester"] == "completed"
    (kept,) = snap["merges"]  # kept for its Merge: its branch's card
    assert kept["status"] == "kept" and kept["kept_in"]
    assert kept["branch"]["name"].startswith("koloni/coder")
    assert [f["path"] for f in kept["files"]] == ["a.txt"]
    branch = YOU_STOPPED_BRANCH.format(name="Coder", branch=kept["branch"]["name"])
    assert branch in lines(snap), lines(snap)
    assert not (project_dir / "a.txt").exists()
    assert len(model.calls_of["Coder"]) == 2  # no step after its Stop
    slots = client.app.state.runner._slots.get(run_id)
    assert slots is None or slots._value == 2


STEERING = {"path": ".github/x.yml", "content": "on: push\n"}


def test_a_waited_child_stops_and_its_card_closes(make_client, wait_run, project_dir):
    client, model, cid, run_id = setup(
        make_client,
        project_dir,
        {
            "Lead": [
                step(call("spawn_agent", {"role": "Coder", "task": "run the tests"}, "s1")),
                text("it was stopped"),
            ],
            # (a secret asked for by its name, and again, which waits on its card - 0.2.1: a
            # command and a file tool's write wait on none)
            "Coder": [
                step(call("ask_secret", {"name": "API_KEY", "why": "tests"}, "w1")),
                step(call("ask_secret", {"name": "API_KEY", "why": "tests"}, "w2")),
                text("never"),
            ],
        },
        permission_mode="full_auto",
    )

    def asked(s):
        return [
            t for t in s["tool_calls"] if t["name"] == "ask_secret" and t["status"] == "pending"
        ]

    snap = until(client, cid, lambda s: statuses(s).get("Coder") == "waiting" and asked(s) and s)
    assert stop(client, agent(snap, "Coder")["id"]).status_code == 204
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert statuses(snap)["Coder"] == "cancelled" and not asked(snap)
    # Its opener's call came back with it - no try-again advice for a Stop.
    told = tool_result(model.calls_of["Lead"][1], "s1")
    assert "Coder failed: stopped by the user" in told and "another model" not in told
    assert len(model.calls_of["Coder"]) == 2


def test_stop_from_another_origin_is_403(make_client, wait_run, project_dir):
    a = Gate()
    client, model, cid, run_id = setup(
        make_client,
        project_dir,
        {
            "Lead": [step(bg("Coder", "do A", "s1")), text("asked"), text("read")],
            "Coder": [a.step(text("A done"))],
        },
    )
    snap = until(client, cid, lambda s: statuses(s).get("Coder") == "running")
    coder = agent(snap, "Coder")["id"]
    assert stop(client, coder, headers={"Origin": "http://evil.example"}).status_code == 403
    assert client.post(f"/api/agents/{coder}/stop", headers={"Origin": ""}).status_code == 403
    assert stop(client, "nobody").status_code == 404
    a.release()
    snap = wait_run(client, cid, run_id)
    assert statuses(snap)["Coder"] == "completed"
    assert stop(client, coder).status_code == 409  # its work is over


def test_stop_agent_only_its_own(make_client, wait_run, project_dir):
    gate = Gate()
    client, model, cid, run_id = setup(
        make_client,
        project_dir,
        {
            "Lead": [
                gate.step(
                    step(
                        call("stop_agent", {"name": "Reviewer"}, "x1"),
                        call("stop_agent", {"name": "Helper"}, "x2"),
                        call("stop_agent", {"name": "Writer"}, "x3"),
                        call("stop_agent", {"name": "Nobody"}, "x4"),
                        call("stop_agent", {"name": "Tester"}, "x5"),
                        call("stop_agent", {"name": "Earlier"}, "x6"),
                    )
                ),
                text("done"),
            ]
        },
    )
    gate.wait_partial()
    now = client.get(f"/api/conversations/{cid}").json()
    lead, asked = now["agents"][0]["id"], now["messages"][0]["id"]
    with client.app.state.session_factory() as session:

        def opened(name, parent, provider_call_id, depth=1, how="spawn_agent", status="completed"):
            made = ToolCall(
                run_id=run_id,
                agent_id=parent,
                message_id=asked,
                seq=0,
                provider_call_id=provider_call_id,
                name=how,
                arguments="{}",
                status="running",
            )
            session.add(made)
            session.flush()
            one = Agent(
                run_id=run_id,
                role_name=name,
                name=name,
                tools=[],
                depth=depth,
                status=status,
                parent_agent_id=parent,
                tool_call_id=made.id,
            )
            session.add(one)
            session.flush()
            return one.id

        opened(
            "Reviewer", lead, "koloni_proof_review_1", status="blocked"
        )  # KOLONİ's own look, alive (not terminal; the run still ends)
        opened("Tester", lead, "koloni_proof_test_1")  # a look that ended
        opened("Earlier", lead, "c-e", how="message_agent")  # gone on with
        planner = opened("Planner", lead, "c-t")
        opened("Helper", planner, "c-h", depth=2)  # the Planner's own
        opened("Writer", lead, "c-w")  # finished (all are: none holds the turn)
        session.commit()
    assert client.get(f"/api/conversations/{cid}").status_code == 200  # the seeded rows serialise
    gate.release()
    snap = wait_run(client, cid, run_id)
    results = {c["provider_call_id"]: c["result"] for c in snap["tool_calls"]}
    assert results["x1"] == "error: Reviewer is KOLONİ's own, not one you opened"
    assert results["x2"] == "error: Helper is not one you opened in this turn"
    assert results["x3"] == "error: Writer has finished"
    assert results["x4"] == "error: no agent named Nobody in this turn"
    assert results["x5"] == "error: Tester has finished"
    assert results["x6"] == "error: Earlier is not one you opened in this turn"


@pytest.mark.usefixtures("kept_roles")
def test_the_users_stop_reaches_an_agent_a_sub_agent_opened(make_client, wait_run, project_dir):
    # 0.2.1: with no team, any agent opened with spawn_agent - at any depth - has its own Stop on
    # the page (`canStop`), and the server takes it.
    gate = Gate()
    client, model, cid, run_id = setup(
        make_client,
        project_dir,
        {
            "Lead": [
                step(call("spawn_agent", {"role": "Planner", "task": "plan it"}, "s1")),
                text("led"),
            ],
            "Planner": [
                step(call("spawn_agent", {"role": "Coder", "task": "code it"}, "s2")),
                text("planned"),
            ],
            "Coder": [gate.step(text("never"))],
        },
    )
    gate.wait_partial()
    snap = until(client, cid, lambda s: statuses(s).get("Coder") == "running")
    coder = agent(snap, "Coder")
    assert (coder["depth"], coder["parent_agent_id"]) == (2, agent(snap, "Planner")["id"])
    assert stop(client, coder["id"]).status_code == 204
    gate.release()
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert statuses(snap) == {"Lead": "completed", "Planner": "completed", "Coder": "cancelled"}
    told = tool_result(model.calls_of["Planner"][1], "s2")
    assert "Coder failed: stopped by the user" in told


def test_the_orchestrators_stop_agent_stops_its_own(
    make_client, wait_run, project_dir, monkeypatch
):
    git_project(project_dir, monkeypatch)  # (the Coder works on a branch of its own)
    a, then = Gate(), Gate()
    client, model, cid, run_id = setup(
        make_client,
        project_dir,
        {
            "Lead": [
                step(bg("Coder", "do A", "s1")),
                then.step(step(call("stop_agent", {"name": "Coder"}, "x1"))),
                text("stopped it"),
            ],
            "Coder": [step(write("a.txt", "A")), a.step(text("A done"))],
        },
    )
    began(client, cid, "write_file")  # (its worktree is made before it starts: git's own time)
    a.wait_partial()  # (it wrote a.txt in its worktree)
    then.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    a.release()
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert statuses(snap)["Coder"] == "cancelled"
    assert agent(snap, "Coder")["error"] == "stopped by the Orchestrator"
    stopped = next(c for c in snap["tool_calls"] if c["provider_call_id"] == "x1")
    assert stopped["result"] == STOP_DONE.format(name="Coder")
    assert not (project_dir / "a.txt").exists()
    (kept,) = snap["merges"]
    assert kept["status"] == "kept" and kept["branch"]["name"].startswith("koloni/coder")
    assert [f["path"] for f in kept["files"]] == ["a.txt"]
    # Not the user's: neither the chat's line nor KOLONİ's word to it.
    assert YOU_STOPPED.format(name="Coder") not in lines(snap)
    assert not any(USER_STOPPED.format(name="Coder") in m["content"] for m in snap["messages"])
    # Offered to the Orchestrator, not to its agents.
    names = [t["function"]["name"] for t in model.tool_args[0]]
    assert "stop_agent" in names


READ = step(call("read_file", {"path": "lines.txt"}, "r1"))


# A test run that writes a file: a write no record of KOLONİ's sees (a command's, as a CLI's own).
WRITES = "def test_w():\n    open('made.txt', 'w').write('x')\n"
RUN_IT = cmd("python -m pytest -q -p no:cacheprovider test_w.py")


@needs_git
@pytest.mark.parametrize("did", ["wrote", "a command wrote", "only read"])
def test_a_branch_agent_you_stopped_is_said_as_its_work_stands(
    make_client, wait_run, project_dir, did, monkeypatch
):
    """Seen live: a Coder that had read files and written none, stopped, was said "committed on
    its branch ... waits on its card" - no branch held work of it, and no card came. The line
    goes by what its stop left on its branch - its card -, never by KOLONİ's record of writes,
    which misses a command's."""
    # (`python` in the shell: the one running these tests, which has pytest - not a CI runner's)
    monkeypatch.setenv(
        "PATH", os.pathsep.join([str(Path(sys.executable).parent), os.environ["PATH"]])
    )
    (project_dir / "test_w.py").write_text(WRITES, encoding="utf-8")
    ready(project_dir)  # (a repository: the Coder works on a branch of its own)
    a = Gate()
    first = {"wrote": step(write("a.txt", "A")), "a command wrote": RUN_IT}.get(did, READ)
    client, _model, cid, run_id = setup(
        make_client,
        project_dir,
        {
            "Lead": [step(bg("Coder", "do A", "s1")), text("asked"), text("heard"), text("read")],
            "Coder": [first, a.step(text("A done"))],
        },
    )
    a.wait_partial()
    snap = wait_run(client, cid, run_id)  # (its answer over: the Coder works on past it)
    assert stop(client, agent(snap, "Coder")["id"]).status_code == 204
    a.release()
    # (said once its stop is through: its work committed on its card, or let go - git's own time)
    snap = until(
        client, cid, lambda s: any("stopped Coder" in one for one in lines(s)), timeout=LONG
    )
    said = lines(snap)
    branch = YOU_STOPPED_BRANCH.split("{branch}")[0].format(name="Coder")
    if did != "only read":
        assert any(one.startswith(branch) for one in said), said
        assert YOU_STOPPED_NOTHING.format(name="Coder") not in said
        assert snap["merges"], snap["merges"]  # (its card)
    else:
        assert YOU_STOPPED_NOTHING.format(name="Coder") in said, said
        assert not any(one.startswith(branch) for one in said), said
        assert snap["merges"] == []  # (no card)


def test_the_orchestrators_stop_of_one_that_wrote_nothing_says_so(
    make_client, wait_run, project_dir, monkeypatch
):
    a, then = Gate(), Gate()
    (project_dir / "lines.txt").write_text("one\n", encoding="utf-8")
    git_project(project_dir, monkeypatch)  # (the Coder works on a branch of its own)
    client, _model, cid, run_id = setup(
        make_client,
        project_dir,
        {
            "Lead": [
                step(bg("Coder", "do A", "s1")),
                then.step(step(call("stop_agent", {"name": "Coder"}, "x1"))),
                text("stopped it"),
            ],
            "Coder": [READ, a.step(text("A done"))],
        },
    )
    began(client, cid, "read_file")  # (its worktree is made before it starts: git's own time)
    a.wait_partial()
    then.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    a.release()
    assert agent(snap, "Coder")["copy"]["state"] == "own"  # (it had its worktree)
    stopped = next(c for c in snap["tool_calls"] if c["provider_call_id"] == "x1")
    assert stopped["result"] == STOP_DONE_NOTHING.format(name="Coder")
    assert snap["merges"] == []


@pytest.mark.parametrize("wrote", [True, False], ids=["wrote", "only read"])
def test_the_orchestrators_stop_of_one_in_the_project_itself_says_so(
    make_client, wait_run, project_dir, wrote
):
    """With no repository an agent of 0.2.0 has no branch and works in the project itself: what
    it wrote is there; where KOLONİ's record holds no write of it, the line says only that."""
    a, then = Gate(), Gate()
    (project_dir / "lines.txt").write_text("one\n", encoding="utf-8")
    client, _model, cid, run_id = setup(
        make_client,
        project_dir,
        {
            "Lead": [
                step(bg("Coder", "do A", "s1")),
                then.step(step(call("stop_agent", {"name": "Coder"}, "x1"))),
                text("stopped it"),
            ],
            "Coder": [step(write("a.txt", "A")) if wrote else READ, a.step(text("A done"))],
        },
    )
    a.wait_partial()
    then.release()
    snap = wait_run(client, cid, run_id)
    a.release()
    stopped = next(c for c in snap["tool_calls"] if c["provider_call_id"] == "x1")
    said = STOP_DONE_HERE if wrote else STOP_DONE_UNSEEN
    assert stopped["result"] == said.format(name="Coder")
    assert (project_dir / "a.txt").exists() is wrote and snap["merges"] == []


def test_the_turns_stop_still_stops_everything_after_one_stop(
    make_client, wait_run, project_dir, monkeypatch
):
    git_project(project_dir, monkeypatch)  # (each Coder works on a branch of its own)
    a, b = Gate(), Gate()
    # (waited for: on a branch a spawn goes on past its Lead's answer by default - here the Lead
    # holds the turn while they work, as the background ones' did in the project itself)
    waited = [
        call("spawn_agent", {"role": "Coder", "task": task, "background": False}, id)
        for task, id in (("do A", "s1"), ("do B", "s2"))
    ]
    client, model, cid, run_id = setup(
        make_client,
        project_dir,
        {
            "Lead": [
                step(*waited),
                text("asked"),
                text("never"),
            ],
            "Coder": [step(write("a.txt", "A")), a.step(text("A done"))],
            "Coder 2": [step(write("b.txt", "B")), b.step(text("B done"))],
        },
    )
    # (each worktree is made before its agent starts: git's own time, past the gates' 5 s)
    began(client, cid, "write_file")
    began(client, cid, "write_file", "Coder 2")
    a.wait_partial()
    b.wait_partial()
    snap = until(client, cid, lambda s: statuses(s)["Lead"] == "waiting")
    assert stop(client, agent(snap, "Coder")["id"]).status_code == 204
    assert client.post(f"/api/runs/{run_id}/cancel").status_code == 202
    snap = wait_run(client, cid, run_id, timeout=LONG)
    a.release()
    b.release()
    assert snap["runs"][0]["status"] == "cancelled"
    assert statuses(snap) == {"Lead": "cancelled", "Coder": "cancelled", "Coder 2": "cancelled"}
    assert not (project_dir / "a.txt").exists() and not (project_dir / "b.txt").exists()
    # Each one's half work kept once, on its branch's card, for its Merge.
    snap = until(client, cid, lambda s: len(s["merges"]) == 2, timeout=LONG)
    assert sorted(m["status"] for m in snap["merges"]) == ["kept", "kept"], snap["merges"]
    assert all(m["branch"] for m in snap["merges"]), snap["merges"]
    kept = sorted(f["path"] for m in snap["merges"] for f in m["files"])
    assert kept == ["a.txt", "b.txt"], snap["merges"]


def test_tell_to_a_copilot_child_goes_to_the_orchestrator(make_client, wait_run, project_dir):
    a = Gate()
    client, model, cid, run_id = setup(
        make_client,
        project_dir,
        {
            "Lead": [
                step(call("spawn_agent", {"role": "Coder", "task": "do A"}, "s1")),
                text("read"),
            ],
            "Coder": [a.step(text("A done"))],
        },
    )
    snap = until(client, cid, lambda s: statuses(s).get("Coder") == "running")
    coder = agent(snap, "Coder")["id"]
    told = client.post(
        f"/api/agents/{coder}/tell", json={"words": "use blue", "to_lead": True}, headers=ORIGIN
    )
    assert told.status_code == 204
    a.release()
    snap = wait_run(client, cid, run_id)
    note = (
        "KOLONİ: the user's word to you about Coder, which can't hear messages while it works "
        "- their own word: "
    )
    assert said_in(model.calls_of["Lead"][-1], note) == 1
    assert said_in(model.calls_of["Coder"][-1], "use blue") == 0  # never the agent's


def test_a_word_to_the_orchestrator_about_an_agent_wakes_it_while_it_waits(
    make_client, wait_run, project_dir
):
    a = Gate()
    client, model, cid, run_id = setup(
        make_client,
        project_dir,
        {
            "Lead": [step(bg("Coder", "do A", "s1")), text("asked"), text("heard"), text("read")],
            "Coder": [a.step(text("A done"))],
        },
    )
    snap = until(client, cid, lambda s: statuses(s) == {"Lead": "waiting", "Coder": "running"})
    coder = agent(snap, "Coder")["id"]
    told = client.post(
        f"/api/agents/{coder}/tell", json={"words": "stop at A", "to_lead": True}, headers=ORIGIN
    )
    assert told.status_code == 204
    # It wakes for it - as for a word of the user's - while the Coder still works.
    until(client, cid, lambda s: len(model.calls_of["Lead"]) >= 3)
    assert said_in(model.calls_of["Lead"][2], "stop at A") == 1
    assert statuses(client.get(f"/api/conversations/{cid}").json())["Coder"] == "running"
    a.release()
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]


def test_one_with_no_work_under_way_yet_says_so_without_a_card(make_client, wait_run, project_dir):
    """The review's 4: an agent its Orchestrator opened that has no work of its own under way (its
    place or copy still being made, or answering a message) cannot be stopped this moment - and
    no card is named (0.2.1: none asks before an agent opens)."""
    from app.agent.ctx import Ctx
    from tests.test_spawn import begin, spawn

    client, _model = make_client([spawn("Coder"), text("c"), text("l")])
    cid, run_id = begin(client, project_dir)
    snap = wait_run(client, cid, run_id)
    lead, coder = snap["agents"]
    with client.app.state.session_factory() as session:  # (on record at work, no task of its own)
        session.get_one(Agent, coder["id"]).status = "running"
        session.commit()
    runner = client.app.state.runner
    by = Ctx(run_id=run_id, cid=cid, root=None, agent_id=lead["id"], role="Lead", tools=(), depth=0)
    said = client.portal.call(runner.stop_agent, coder["id"], by)
    assert said == STOP_ASKED.format(name="Coder")
    assert "card" not in said and "answering a message" in said


def test_a_blocked_agent_holds_the_answer_open_only_where_it_waits_for_something(
    make_client, wait_run, project_dir
):
    """For the computer, say, which is let go of; one that waits for nothing would hold it for
    good."""
    client, _model, cid, run_id = setup(make_client, project_dir, {"Lead": [text("done")]})
    lead = wait_run(client, cid, run_id)["agents"][0]["id"]
    runner = client.app.state.runner
    ctx = SimpleNamespace(run_id=run_id, agent_id=lead)
    computer = {"agent_id": "a", "agent_name": "Coder", "path": "the computer"}
    for waits, holds in ((None, None), (computer, "Tester blocked")):
        with client.app.state.session_factory() as session:
            session.execute(delete(Agent).where(Agent.name == "Tester"))
            tester = Agent(run_id=run_id, role_name="Tester", name="Tester", tools=[], depth=1)
            tester.status, tester.waiting_for = "blocked", waits
            session.add(tester)
            session.commit()
        assert runner._still_at_work(ctx) == holds
