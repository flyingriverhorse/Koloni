"""A call of a CLI's let go of while the agent it opened, or sent on, hangs on it (live, 22 Dec 2026,
Codex as the Orchestrator: its spawn_agent of a Researcher, in line for one of the turn's two
places, was let go of; the Researcher stood "queued" with nobody seeing it through, the turn stayed
open and the user's next message got no answer). That agent ends with the call - in line, its
branch being made or at work, whose work the call took with it too - and says why, its opener is
told, and the turn goes on to its end. A call answered at once (0.2.5: a message to one not at work,
a Researcher, which now works beside its opener) holds nobody: letting go of it ends nothing. The
stand-in CLIs let go as the real ones do: MCP's notifications/cancelled, or the turn over with the
call open (a session's tool server closes)."""

import asyncio

import pytest

from app.agent import AgentRunner
from app.agent.living_mixin import USERS_STOP
from app.agent.words import (
    CALL_LET_GO,
    CUT_TOLD,
    END_UNREAD,
    UNFINISHED,
    USER_STOPPED,
    YOU_STOPPED_NOTHING,
)
from app.llm.model_native import CodexNativeClient
from tests.conftest import Gate, scaled
from tests.test_chat_flow import text
from tests.test_claim_scenarios import agent, git_project, setup, write
from tests.test_native_agent import native_app  # noqa: F401  (a fixture)
from tests.test_native_agent import start as native_start
from tests.test_parallel import statuses, until
from tests.test_session_agent import session_app, start  # noqa: F401  (a fixture)
from tests.test_spawn import call, role_id, step
from tests.test_stop_agent import stop
from tests.test_take_in_scenarios import LONG, needs_git
from tests.test_wake_scenarios import settled, woken_one
from tests.turn_helpers import until as look_until

OWN = {"Origin": "http://127.0.0.1:8790"}
CUT = ("cancelled", CALL_LET_GO)


def until_true(check, what):
    return look_until(check, what, scaled(LONG))  # (`until` and `settled` scale theirs)


def changed(client, path, **fields):
    said = client.patch(path, json=fields, headers=OWN)
    assert said.status_code == 200, said.text


def on_the_other(client, provider, *roles):
    """These roles run on the scripted model, not on the Orchestrator's CLI. Its provider."""
    other = next(p for p in client.get("/api/providers").json() if p["id"] != provider["id"])
    for role in roles:
        changed(client, f"/api/roles/{role_id(client, role)}", provider_id=other["id"])
    return other


def last(snap, name):
    return [a for a in snap["agents"] if a["name"] == name][-1]


def ended(one):
    assert one["ended_at"], one
    return one["status"], one["error"]


def said(snap):
    """The Orchestrator's words, in their order."""
    lead = [a["id"] for a in snap["agents"] if a["name"] == "Lead"]
    return [
        m["content"]
        for m in snap["messages"]
        if m["agent_id"] in lead and m["role"] == "assistant" and m["content"]
    ]


def nothing_left(client):
    """No agent, place, line, wait or work of the turns is left in the runner. (Looked at together:
    an answer a report wakes may start between two looks.)"""
    held = ("ctxs", "placed", "line_up", "away", "slots", "out", "later_work", "own_work", "copies")
    held += ("told_lead", "word", "answers_out", "saving")
    runner = client.app.state.runner
    until_true(lambda: not any(getattr(runner, f"_{one}") for one in held), "all given back")


def answers_the_next(client, cid):
    """The user's next message is answered: what the bug kept for ever."""
    said = client.post(f"/api/conversations/{cid}/messages", json={"content": "and?"}, headers=OWN)
    next_id = said.json()["run"]["id"]

    def over(snap):
        return {r["id"]: r["status"] for r in snap["runs"]}[next_id] == "completed"

    return until(client, cid, over, timeout=60)


async def held_way(runner, project_dir):
    """The project's one way in, taken as by another branch being made."""
    way = runner._way_in(str(project_dir))
    await way.acquire()
    return way


async def let(way):
    way.release()


@pytest.mark.parametrize("at_once", [2, 3], ids=["in_line", "at_work"])
def test_the_live_one_waited_for_beside_two_coders(
    native_app,  # noqa: F811
    project_dir,
    tmp_path,
    at_once,
):
    """As it was live: Codex, Native, opens one on Codex too that works in the Orchestrator's own
    place and is waited for in the call - with both places taken. (Live a Researcher; one that
    writes, in a folder no git holds, since those that only look are waited for no more.)"""
    go, coders = tmp_path / "go", Gate()

    def spawn(role, task, **more):
        return {"koloni": "spawn_agent", "args": {"role": role, "task": task}, **more}

    client, provider, _model = native_app(
        [
            spawn("Coder", "do A"),
            spawn("Coder", "do B"),
            spawn("Worker", "LOOKUP", pending=True),
            {"wait_for": str(go)},
            {"cancel": True},
            {"say": "Went on."},
        ],
        default_steps={
            "Coder": [coders.step(text("A done"))],
            "Coder 2": [coders.step(text("B done"))],
        },
        task_scripts={"LOOKUP": [{"say": "Looking."}, {"hang": True}]},
    )
    changed(client, f"/api/providers/{provider['id']}", for_agents=True)
    changed(client, "/api/settings", spawn_max_parallel=at_once)
    on_the_other(client, provider, "Coder")
    cid, _run = native_start(client, project_dir, provider)
    stands = {"Lead": "waiting", "Coder": "running", "Coder 2": "running"}
    stands["Worker"] = "queued" if at_once == 2 else "running"
    until(client, cid, lambda s: statuses(s) == stands, timeout=60)
    if at_once == 3:
        # ("running" before its CLI has read its script: on a slow machine that read the next one,
        # said "Read." and was completed, never cancelled - macOS CI, twice.)
        until(client, cid, lambda s: "Looking." in [m["content"] for m in s["messages"]], LONG)
    native_app.rescript([{"say": "Read."}])  # (its next runs: no second script of spawns)
    go.touch()
    snap = until(client, cid, lambda s: last(s, "Worker")["status"] == "cancelled", timeout=30)
    assert ended(last(snap, "Worker")) == CUT
    assert [t["result"] for t in snap["tool_calls"] if t["status"] == "interrupted"] == [UNFINISHED]
    runner, worker = client.app.state.runner, last(snap, "Worker")["id"]
    assert worker not in runner._placed and worker not in runner._own_work
    assert not any(slots._waiters for slots in runner._slots.values())  # (its place in line)
    # The two at work are never touched by it: they end as they do.
    assert (statuses(snap)["Coder"], statuses(snap)["Coder 2"]) == ("running", "running")
    coders.release()
    snap = until(
        client,
        cid,
        lambda s: (
            all(r["status"] == "completed" for r in s["runs"])
            and statuses(s)["Coder"] == statuses(s)["Coder 2"] == "completed"
        ),
        timeout=LONG,
    )
    told = [m for m in snap["messages"] if m["content"] == CUT_TOLD.format(name="Worker")]
    assert len(told) == 1, snap["messages"]
    answers_the_next(client, cid)
    nothing_left(client)


@needs_git
def test_one_whose_branch_is_being_made(
    native_app,  # noqa: F811
    project_dir,
    tmp_path,
    monkeypatch,
):
    git_project(project_dir, monkeypatch)
    go = tmp_path / "go"
    client, provider, _model = native_app(
        [
            {
                "koloni": "spawn_agent",
                "args": {"role": "Coder", "task": "do A"},
                "pending": True,
            },
            {"wait_for": str(go)},
            {"cancel": True},
            {"say": "Went on."},
        ],
        default_steps={},
    )
    on_the_other(client, provider, "Coder")
    runner = client.app.state.runner
    way = client.portal.call(held_way, runner, project_dir)
    cid, _run = native_start(client, project_dir, provider)
    until(client, cid, lambda s: statuses(s).get("Coder") == "queued", timeout=60)
    until_true(lambda: way._waiters, "its branch in line for the way in")
    native_app.rescript([{"say": "Read."}])
    go.touch()
    snap = until(client, cid, lambda s: statuses(s)["Coder"] == "cancelled", timeout=30)
    client.portal.call(let, way)
    assert ended(agent(snap, "Coder")) == CUT and agent(snap, "Coder")["started_at"] is None
    until(client, cid, lambda s: s["runs"][0]["status"] == "completed", timeout=60)
    nothing_left(client)
    assert snap["merges"] == []  # (no worktree - `nothing_left` -, no card)


@pytest.mark.parametrize("drop", [[{"cancel": True}], []], ids=["cancelled", "closed"])
@pytest.mark.parametrize("stands", ["turn_full", "provider_full", "at_work"])
@pytest.mark.parametrize("how", ["gone_on_with", "sent_on"])
def test_one_a_message_goes_on_with(
    session_app,  # noqa: F811
    project_dir,
    tmp_path,
    how,
    stands,
    drop,
):
    """message_agent to one of an earlier turn, opened again (a go-on), or to one that finished in
    this turn, sent on: answered at once, in line for a place or not. So its CLI's letting
    go of the call ends nothing: it goes on, and its reply is read."""
    go, sent, other, again = tmp_path / "go", tmp_path / "sent", Gate(), Gate()
    opens = {"call": "spawn_agent", "args": {"role": "Coder", "task": "do A"}}
    drops = [
        {"call": "spawn_agent", "args": {"role": "Tester", "task": "do T"}},
        {"send": "message_agent", "args": {"to": "Coder", "message": "once more"}},
        {"wait_for": str(go)},
        *drop,
        {"say": "Went on."},
    ]
    client, provider, _model = session_app(
        [opens, {"wait_for": str(sent)}, *(drops if how == "sent_on" else [{"say": "Open."}])],
        default_steps={
            "Coder": [text("A done"), again.step(text("done again"))],
            "Tester": [other.step(text("T done"))],
        },
    )
    default = on_the_other(client, provider, "Coder", "Tester")
    if stands == "provider_full":
        changed(client, f"/api/providers/{default['id']}", max_running=1)
    changed(client, "/api/settings", spawn_max_parallel=1 if stands == "turn_full" else 3)
    cid, _run = start(client, project_dir, provider)
    until(client, cid, lambda s: statuses(s).get("Coder") == "completed", timeout=60)
    if how == "gone_on_with":
        session_app.rescript([{"say": "Read."}])  # (its step reading the report)
        sent.touch()
        until(client, cid, lambda s: s["runs"][0]["status"] == "completed", timeout=60)
        session_app.rescript(drops)
        client.post(f"/api/conversations/{cid}/messages", json={"content": "more"}, headers=OWN)
    else:
        sent.touch()

    runner = client.app.state.runner

    def hangs(snap):
        one = last(snap, "Coder")
        if not any(t["name"] == "message_agent" for t in snap["tool_calls"]):
            return False
        if stands == "at_work":
            return one["status"] == "running"
        if how == "sent_on" and stands == "turn_full":  # (in line for the turn's: not said so)
            return any(one._waiters for one in runner._slots.values())
        return one["status"] == "queued"

    until(client, cid, hangs, timeout=60)
    if how == "gone_on_with":  # (the Tester's call and its own answered)
        until_true(lambda: sum(map(len, runner._later_work.values())) == 2, "it is said to go on")
    session_app.rescript([{"say": "Read."}])  # (what it is sent next: no second script of calls)
    go.touch()
    until(client, cid, lambda s: "Went on." in said(s), timeout=60)
    snap = client.get(f"/api/conversations/{cid}").json()
    assert "interrupted" not in [t["status"] for t in snap["tool_calls"]], snap["tool_calls"]
    assert last(snap, "Tester")["status"] == "running"
    other.release()
    until_true(again._partial_seen.is_set, "the Coder at work again")
    again.release()
    settled(client, cid, LONG)
    snap = client.get(f"/api/conversations/{cid}").json()
    assert last(snap, "Tester")["status"] == "completed"
    assert ended(last(snap, "Coder")) == ("completed", None)
    read = [m for m in snap["messages"] if m["role"] == "agent" and "done again" in m["content"]]
    assert len(read) == 1 and read[0]["delivered_at"], snap["messages"]
    answers_the_next(client, cid)
    nothing_left(client)


@needs_git
def test_one_sent_on_works_on_and_its_branchs_card_has_what_it_wrote(
    session_app,  # noqa: F811
    project_dir,
    tmp_path,
    monkeypatch,
):
    """Its opener's CLI lets go of the message that has it go on: answered by then, it holds
    nobody."""
    git_project(project_dir, monkeypatch)
    go, first, held = tmp_path / "go", Gate(), Gate()
    client, provider, _model = session_app(
        [{"call": "spawn_agent", "args": {"role": "Coder", "task": "do A"}}, {"say": "Open."}],
        default_steps={
            "Coder": [
                first.step(text("A done")),
                step(write("a.txt", "A")),
                held.step(text("A mended")),
            ]
        },
        later_script=[{"say": "Read."}],
        later_when="A done",
    )
    on_the_other(client, provider, "Coder")
    cid, _run = start(client, project_dir, provider)
    until(client, cid, lambda s: s["runs"][0]["status"] == "completed", timeout=LONG)
    first.release()  # (it outlives the answer: its report wakes one)
    woken_one(client, cid, LONG)
    settled(client, cid, LONG)
    nothing_left(client)
    session_app.rescript(
        [
            {"send": "message_agent", "args": {"to": "Coder", "message": "once more"}},
            {"wait_for": str(go)},
            {"cancel": True},
            {"say": "Went on."},
        ]
    )
    client.post(f"/api/conversations/{cid}/messages", json={"content": "more"}, headers=OWN)
    until_true(held._partial_seen.is_set, "the Coder at work again, its file written")
    session_app.rescript([{"say": "Read."}])
    go.touch()
    snap = until(client, cid, lambda s: "Went on." in said(s), timeout=LONG)
    assert last(snap, "Coder")["status"] == "running"
    held.release()
    until(client, cid, lambda s: said(s)[-1] == "Read." and s["merges"], timeout=LONG)
    settled(client, cid, LONG)
    snap = client.get(f"/api/conversations/{cid}").json()
    assert ended(last(snap, "Coder")) == ("completed", None)
    (card,) = snap["merges"]
    assert [f["path"] for f in card["files"]] == ["a.txt"], card
    assert not (project_dir / "a.txt").exists()
    answers_the_next(client, cid)
    until_true(lambda: not client.app.state.runner._ctxs, "the turns tidied away")


def test_the_reply_of_one_that_ended_while_its_opener_is_in_line_is_left_for_it(
    native_app,  # noqa: F811
    project_dir,
    tmp_path,
):
    """A message that is waited for (both CLIs write in the one folder), let go of once its reply is
    there and its sender stands in line for its own place again: the reply is its note."""
    go, done, line = tmp_path / "go", tmp_path / "done", tmp_path / "in_line"
    again, other = tmp_path / "again", Gate()

    def koloni(tool, *more, **args):
        return {"koloni": tool, "args": args} | dict(more)

    client, provider, _model = native_app(
        [
            koloni("spawn_agent", role="Worker", task="FIRSTTASK"),
            {"wait_for": str(done)},
            koloni(
                "message_agent",
                ("pending", True),
                ("after", str(line)),
                to="Worker",
                message="ONCEMORE",
            ),
            koloni("spawn_agent", role="Coder", task="do B"),
            {"wait_for": str(go)},
            {"cancel": True},
            {"say": "The Worker is at work."},
        ],
        default_steps={"Coder": [other.step(text("B done"))]},
        task_scripts={
            "ONCEMORE": [{"say": "Working."}, {"wait_for": str(again)}, {"say": "done again"}],
            "FIRSTTASK": [{"say": "made"}],
        },
    )
    changed(client, f"/api/providers/{provider['id']}", for_agents=True)
    changed(client, "/api/settings", spawn_max_parallel=1)
    on_the_other(client, provider, "Coder")
    cid, _run = native_start(client, project_dir, provider)
    runner = client.app.state.runner

    def one_in_line():
        return sum(len(one._waiters or ()) for one in runner._slots.values()) == 1

    until(client, cid, lambda s: statuses(s).get("Worker") == "completed", timeout=LONG)
    done.touch()
    until(client, cid, lambda s: "Working." in str(s["messages"]), timeout=LONG)
    line.touch()
    until_true(one_in_line, "the Coder in line")
    again.touch()
    until_true(other._partial_seen.is_set, "the Coder at work")
    until_true(one_in_line, "the Orchestrator in line for its own place")
    native_app.rescript([{"say": "Read."}])
    go.touch()
    until(client, cid, lambda s: said(s)[-1:] == ["Read."], timeout=LONG)
    other.release()
    snap = until(client, cid, lambda s: s["runs"][-1]["status"] == "completed", timeout=LONG)
    left = [m for m in snap["messages"] if m["role"] == "agent" and "done again" in m["content"]]
    assert len(left) == 1 and left[0]["delivered_at"], snap["messages"]
    answers_the_next(client, cid)
    nothing_left(client)


async def sets(event):
    event.set()


@needs_git
@pytest.mark.parametrize(
    ("of", "let_go"),
    [("this_answer", "once"), ("an_earlier_one", "once"), ("an_earlier_one", "twice")],
)
def test_what_one_waited_for_had_written_waits_on_its_branchs_card(
    native_app,  # noqa: F811
    project_dir,
    tmp_path,
    monkeypatch,
    of,
    let_go,
):
    """A CLI no sandbox holds in its worktree (agy, run Native) sent on by another run Native: such
    a message is still waited for. `twice`: the Orchestrator's CLI crashes, the call cut with it,
    while the commit of the first let-go is still being made: the second waits for it."""
    git_project(project_dir, monkeypatch)
    monkeypatch.setattr(CodexNativeClient, "sandboxed", False, raising=False)
    commits, committed = [], asyncio.Event()

    async def held_commit(self, *args, real=AgentRunner._branch_ready, **more):
        commits.append("begun")
        await committed.wait()
        try:
            return await real(self, *args, **more)
        finally:
            commits.append("over")

    go, done, crash = tmp_path / "go", tmp_path / "done", tmp_path / "crash"
    send = {"koloni": "message_agent", "args": {"to": "Coder", "message": "ONCEMORE"}}
    # (it crashes once the commit is begun: a crash close behind the let-go was one cancel with it)
    crashes = [{"wait_for": str(crash)}, {"exit": 3, "stderr": "crashed"}]
    opens = {"koloni": "spawn_agent", "args": {"role": "Coder", "task": "FIRSTTASK"}}
    sends = [
        {**send, "pending": True},
        {"wait_for": str(go)},
        {"cancel": True},
        *([{"say": "Went on."}] if let_go == "once" else crashes),
    ]
    mends = {"ONCEMORE": [{"write": "a.txt", "content": "A"}, {"say": "Written."}, {"hang": True}]}
    here = of == "this_answer"
    client, provider, _model = native_app(
        [opens, {"wait_for": str(done)}, *sends] if here else [opens, {"say": "Open."}],
        task_scripts=mends | {"FIRSTTASK": [{"say": "made"}]},
    )
    changed(client, f"/api/providers/{provider['id']}", for_agents=True)
    cid, _run = native_start(client, project_dir, provider)
    until(client, cid, lambda s: statuses(s).get("Coder") == "completed", timeout=LONG)
    if here:
        done.touch()
    else:
        until(client, cid, lambda s: s["runs"][0]["status"] == "completed", timeout=LONG)
        native_app.rescript(sends, task_scripts=mends)
        client.post(f"/api/conversations/{cid}/messages", json={"content": "more"}, headers=OWN)
    until(client, cid, lambda s: "Written." in str(s["messages"]), timeout=LONG)
    native_app.rescript([{"say": "Read."}])
    if let_go == "twice":
        monkeypatch.setattr(AgentRunner, "_branch_ready", held_commit)
    go.touch()
    if let_go == "twice":
        try:
            until_true(lambda: commits, "the commit begun")
            crash.touch()
            until(client, cid, lambda s: UNFINISHED in str(s["tool_calls"]), timeout=LONG)
        finally:  # (never held past the test)
            client.portal.call(sets, committed)
    snap = until(client, cid, lambda s: last(s, "Coder")["status"] == "cancelled", timeout=LONG)
    assert ended(last(snap, "Coder")) == CUT
    how = "completed" if let_go == "once" else "failed"
    snap = until(client, cid, lambda s: s["runs"][-1]["status"] == how, timeout=LONG)
    (card,) = snap["merges"]
    assert (card["status"], [f["path"] for f in card["files"]]) == ("kept", ["a.txt"]), card
    if let_go == "twice":  # (one at a time)
        assert commits == ["begun", "over"] * (len(commits) // 2), commits
    assert not (project_dir / "a.txt").exists()
    answers_the_next(client, cid)
    until_true(lambda: not client.app.state.runner._ctxs, "the turns tidied away")


def test_one_that_stands_in_line_is_stopped_by_its_button(make_client, wait_run, project_dir):
    """What 409 "cannot be stopped this moment" was not: an ordinary wait for a place."""
    first = Gate()
    client, _model, cid, run_id = setup(
        make_client,
        project_dir,
        {
            "Lead": [
                step(
                    call("spawn_agent", {"role": "Coder", "task": "do A"}, "s1"),
                    call("spawn_agent", {"role": "Tester", "task": "do B"}, "s2"),
                ),
                text("read"),
                text("read"),
            ],
            "Coder": [first.step(text("A done"))],
            "Tester": [text("B done")],
        },
        spawn_max_parallel=1,
    )
    first.wait_partial()
    snap = until(client, cid, lambda s: statuses(s).get("Tester") == "queued")
    tester, runner = agent(snap, "Tester")["id"], client.app.state.runner
    # ("queued" from its opening on: in line for the place a moment later)
    until_true(lambda: tester in runner._own_work, "the Tester in line")
    assert stop(client, tester).status_code == 204
    snap = until(client, cid, lambda s: statuses(s)["Tester"] == "cancelled")
    first.release()
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert USER_STOPPED.format(name="Tester") in [m["content"] for m in snap["messages"]]


@pytest.mark.usefixtures("kept_roles")
def test_the_helper_a_stopped_agent_waited_for_ends_with_it(make_client, wait_run, project_dir):
    """The same lock by another way in: an agent stopped alone while it waits for one it opened."""
    held = Gate()
    client, _model, cid, run_id = setup(
        make_client,
        project_dir,
        {
            "Lead": [
                step(call("spawn_agent", {"role": "Planner", "task": "plan it"}, "s1")),
                text("read"),
                text("read"),
            ],
            "Planner": [step(call("spawn_agent", {"role": "Coder", "task": "code it"}, "s2"))],
            "Coder": [held.step(text("never"))],
        },
    )
    held.wait_partial()
    snap = until(client, cid, lambda s: statuses(s).get("Planner") == "waiting")
    assert stop(client, agent(snap, "Planner")["id"]).status_code == 204
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    ends = {"Lead": "completed", "Planner": "cancelled", "Coder": "cancelled"}
    assert statuses(snap) == ends
    held.release()


def waited_for(native_app, project_dir, tmp_path, *drop):  # noqa: F811
    """A Coder on its opener's own CLI at work in the project itself (no git), waited for in the
    call: then `drop`, and the CLI's last word, that it is at work. (the client, the chat, its
    turn)"""
    go = tmp_path / "go"
    client, provider, _model = native_app(
        [
            {
                "koloni": "spawn_agent",
                "args": {"role": "Coder", "task": "WORK"},
                "pending": True,
            },
            {"wait_for": str(go)},
            *drop,
            {"say": "The Coder is at work."},
        ],
        default_steps={},
        task_scripts={"WORK": [{"say": "Working."}, {"hang": True}]},
    )
    changed(client, f"/api/providers/{provider['id']}", for_agents=True)
    cid, run_id = native_start(client, project_dir, provider)
    # ("running" comes before its CLI has read its script: macOS CI, twice)
    until(client, cid, lambda s: "Working." in str(s["messages"]), timeout=60)
    native_app.rescript([{"say": "Read."}])
    go.touch()
    return client, cid, run_id


def test_its_opener_reads_that_it_ended_before_the_answer_does(
    native_app,  # noqa: F811
    project_dir,
    tmp_path,
):
    client, cid, _run = waited_for(native_app, project_dir, tmp_path, {"cancel": True})
    snap = until(client, cid, lambda s: s["runs"][0]["status"] == "completed", timeout=60)
    assert ended(last(snap, "Coder")) == CUT
    at_work, read = said(snap)[-2:]  # (with KOLONİ's word of a call its CLI did not wait for)
    assert at_work.startswith("The Coder is at work.") and read == "Read.", said(snap)
    (told,) = [m for m in snap["messages"] if m["content"] == CUT_TOLD.format(name="Coder")]
    assert told["delivered_at"], told
    nothing_left(client)


def test_the_turns_stop_before_its_opener_read_it(
    native_app,  # noqa: F811
    project_dir,
    tmp_path,
):
    client, cid, run_id = waited_for(
        native_app, project_dir, tmp_path, {"cancel": True}, {"hang": True}
    )
    until(client, cid, lambda s: statuses(s)["Coder"] == "cancelled", timeout=60)
    assert client.post(f"/api/runs/{run_id}/cancel", headers=OWN).status_code == 202
    snap = until(client, cid, lambda s: s["runs"][0]["status"] == "cancelled", timeout=60)
    lines = [m["content"] for m in snap["messages"] if m["role"] == "koloni"]
    assert lines.count(END_UNREAD.format(name="Coder")) == 1, lines
    answers_the_next(client, cid)
    nothing_left(client)


def test_the_users_own_stop_stays_why_it_ended(
    native_app,  # noqa: F811
    project_dir,
    tmp_path,
    monkeypatch,
):
    """You stop it and, before it is through, its opener's CLI lets go of its call too."""
    go, stopping = tmp_path / "go", []

    async def held_look(self, ctx, *args, real=AgentRunner._native_work_last_look, **more):
        if ctx.depth and not stopping:
            stopping.append(ctx.agent_id)
            await asyncio.Event().wait()  # (till the call that waits for it is cut)
        return await real(self, ctx, *args, **more)

    client, provider, _model = native_app(
        [
            {
                "koloni": "spawn_agent",
                "args": {"role": "Coder", "task": "WORK"},
                "pending": True,
            },
            {"wait_for": str(go)},
            {"cancel": True},
            {"say": "Went on."},
        ],
        default_steps={},
        task_scripts={"WORK": [{"say": "Working."}, {"hang": True}]},
    )
    changed(client, f"/api/providers/{provider['id']}", for_agents=True)
    cid, _run = native_start(client, project_dir, provider)
    until(client, cid, lambda s: "Working." in str(s["messages"]), timeout=60)
    monkeypatch.setattr(AgentRunner, "_native_work_last_look", held_look)
    snap = client.get(f"/api/conversations/{cid}").json()
    assert stop(client, last(snap, "Coder")["id"]).status_code == 204
    until_true(lambda: stopping, "its stop under way")
    native_app.rescript([{"say": "Read."}])
    go.touch()
    snap = until(client, cid, lambda s: s["runs"][0]["status"] == "completed", timeout=60)
    assert ended(last(snap, "Coder")) == ("cancelled", USERS_STOP)
    words = [m["content"] for m in snap["messages"]]
    assert words.count(USER_STOPPED.format(name="Coder")) == 1, words
    assert CUT_TOLD.format(name="Coder") not in words
    nothing_left(client)


def test_the_report_of_one_that_finished_is_left_for_its_opener(
    native_app,  # noqa: F811
    project_dir,
    tmp_path,
):
    """It finished, and its opener stood in line for its own place again as its CLI let go."""
    go, first, second = tmp_path / "go", Gate(), Gate()

    def spawn(role, task, **more):
        return {"koloni": "spawn_agent", "args": {"role": role, "task": task}, **more}

    client, provider, _model = native_app(
        [
            spawn("Coder", "do A"),
            spawn("Worker", "LOOKUP", pending=True, after=str(tmp_path / "in_line")),
            spawn("Coder", "do B"),
            {"wait_for": str(go)},
            {"cancel": True},
            {"say": "The Worker is at work."},
        ],
        default_steps={
            "Coder": [first.step(text("A done"))],
            "Coder 2": [second.step(text("B done"))],
        },
        task_scripts={"LOOKUP": [{"say": "The finding is 42."}]},
    )
    changed(client, f"/api/providers/{provider['id']}", for_agents=True)
    changed(client, "/api/settings", spawn_max_parallel=1)
    on_the_other(client, provider, "Coder")
    cid, _run = native_start(client, project_dir, provider)
    runner = client.app.state.runner

    def in_line(many):
        return lambda: sum(len(one._waiters or ()) for one in runner._slots.values()) == many

    until(client, cid, lambda s: statuses(s).get("Worker") == "queued", timeout=60)
    until_true(in_line(1), "the Worker in line")
    (tmp_path / "in_line").touch()
    until_true(in_line(2), "the second Coder in line behind it")
    first.release()
    until_true(second._partial_seen.is_set, "the second Coder at work")
    until_true(in_line(1), "the Orchestrator in line for its own place")
    native_app.rescript([{"say": "Read."}])
    go.touch()
    # (It reads it at once: with the one place taken, in no line for it.)
    snap = until(client, cid, lambda s: said(s)[-1:] == ["Read."], timeout=60)
    first_said, then = said(snap)[-2:]
    assert first_said.startswith("The Worker is at work.") and then == "Read."
    assert ended(last(snap, "Worker")) == ("completed", None)
    assert statuses(snap)["Coder 2"] == "running"
    left = [m for m in snap["messages"] if m["role"] == "agent" and "finding is 42" in m["content"]]
    assert len(left) == 1 and left[0]["delivered_at"], snap["messages"]
    second.release()
    settled(client, cid, LONG)
    nothing_left(client)


@needs_git
def test_the_helper_of_one_that_outlives_its_answer_ends_with_it(
    make_client, project_dir, monkeypatch
):
    """Stopped alone, its answer over, while it waits for a helper: what it wrote is on its card."""
    git_project(project_dir, monkeypatch)
    held = Gate()
    client, _model, cid, _run = setup(
        make_client,
        project_dir,
        {
            "Lead": [
                step(
                    call("spawn_agent", {"role": "Coder", "task": "do A", "background": True}, "s1")
                ),
                text("It works on."),
                text("read"),
            ],
            "Coder": [
                step(write("a.txt", "A")),
                step(call("spawn_agent", {"role": "Tester", "task": "test it"}, "s2")),
            ],
            "Tester": [held.step(text("never"))],
        },
    )
    until_true(held._partial_seen.is_set, "the Tester at work")
    until(client, cid, lambda s: s["runs"][0]["status"] == "completed", timeout=60)
    coder = agent(client.get(f"/api/conversations/{cid}").json(), "Coder")["id"]
    assert stop(client, coder).status_code == 204
    snap = until(client, cid, lambda s: "You stopped Coder." in str(s["messages"]), timeout=60)
    assert (statuses(snap)["Coder"], statuses(snap)["Tester"]) == ("cancelled", "cancelled")
    assert YOU_STOPPED_NOTHING.format(name="Coder") not in [m["content"] for m in snap["messages"]]
    (card,) = snap["merges"]
    assert (card["status"], [f["path"] for f in card["files"]]) == ("kept", ["a.txt"]), card
    held.release()
    nothing_left(client)
