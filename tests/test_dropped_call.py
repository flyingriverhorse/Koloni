"""A call of a CLI's let go of while the agent it opened, or sent on, hangs on it (live, 22 Dec 2026,
Codex as the Orchestrator: its spawn_agent of a Researcher, in line for one of the turn's two
places, was let go of; the Researcher stood "queued" with nobody seeing it through, the turn stayed
open and the user's next message got no answer). That agent ends with the call - in line, its
branch being made or at work, whose work the call took with it too - and says why, its opener is
told, and the turn goes on to its end. The stand-in CLIs let go as the real ones do: MCP's
notifications/cancelled, or the turn over with the call open (a session's tool server closes)."""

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


async def sets(event):
    event.set()


@needs_git
@pytest.mark.parametrize("at_once", [2, 3], ids=["in_line", "at_work"])
def test_the_live_one_a_researcher_beside_two_coders(
    native_app,  # noqa: F811
    project_dir,
    tmp_path,
    monkeypatch,
    at_once,
):
    """As it was live: Codex, Native, opens a Researcher on Codex too - it changes nothing, so it
    works in the Orchestrator's own place and is waited for in the call - with both places taken."""
    git_project(project_dir, monkeypatch)
    go, coders = tmp_path / "go", Gate()

    def spawn(role, task, **more):
        return {"koloni": "spawn_agent", "args": {"role": role, "task": task}, **more}

    client, provider, _model = native_app(
        [
            spawn("Coder", "do A"),
            spawn("Coder", "do B"),
            spawn("Researcher", "LOOKUP", pending=True),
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
    stands["Researcher"] = "queued" if at_once == 2 else "running"
    until(client, cid, lambda s: statuses(s) == stands, timeout=60)
    if at_once == 3:
        # ("running" before its CLI has read its script: on a slow machine that read the next one,
        # said "Read." and was completed, never cancelled - macOS CI, twice.)
        until(client, cid, lambda s: "Looking." in [m["content"] for m in s["messages"]], LONG)
    native_app.rescript([{"say": "Read."}])  # (its next runs: no second script of spawns)
    go.touch()
    snap = until(client, cid, lambda s: last(s, "Researcher")["status"] == "cancelled", timeout=30)
    assert ended(last(snap, "Researcher")) == CUT
    assert [t["result"] for t in snap["tool_calls"] if t["status"] == "interrupted"] == [UNFINISHED]
    runner, researcher = client.app.state.runner, last(snap, "Researcher")["id"]
    assert researcher not in runner._placed and researcher not in runner._own_work
    assert not any(slots._waiters for slots in runner._slots.values())  # (its place in line)
    # The two at work are never touched by it: they end as they do.
    assert (statuses(snap)["Coder"], statuses(snap)["Coder 2"]) == ("running", "running")
    # Its CLI has said its last word: it reads that the Researcher ended - in no line for a place,
    # with both taken - and its answer ends beside the two.
    read = until(client, cid, lambda s: s["runs"][0]["status"] == "completed", timeout=60)
    assert said(read)[-1] == "Read."
    assert (statuses(read)["Coder"], statuses(read)["Coder 2"]) == ("running", "running")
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
    told = [m for m in snap["messages"] if m["content"] == CUT_TOLD.format(name="Researcher")]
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
    """message_agent, whose call waits for the agent: one of an earlier turn opened again (a
    go-on), or one that finished in this turn sent on - which, never begun again, is what it was."""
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
    session_app.rescript([{"say": "Read."}])  # (what it is sent next: no second script of calls)
    go.touch()

    def let_go_of(snap):
        (sent_on,) = [t for t in snap["tool_calls"] if t["name"] == "message_agent"]
        return sent_on["status"] == "interrupted" and last(snap, "Coder")["ended_at"]

    snap = until(client, cid, let_go_of, timeout=30)
    if how == "sent_on" and stands != "at_work":
        assert ended(last(snap, "Coder")) == ("completed", None)
    else:
        assert ended(last(snap, "Coder")) == CUT
    assert last(snap, "Tester")["status"] == "running"
    other.release()
    snap = until(client, cid, lambda s: s["runs"][-1]["status"] == "completed", timeout=60)
    assert last(snap, "Tester")["status"] == "completed"
    answers_the_next(client, cid)
    nothing_left(client)


@needs_git
@pytest.mark.parametrize("let_go", ["once", "twice"])
def test_what_one_at_work_had_written_waits_on_its_branchs_card(
    session_app,  # noqa: F811
    project_dir,
    tmp_path,
    monkeypatch,
    let_go,
):
    """`twice`: its CLI's turn is over, the call closed with it, while the commit of the first
    let-go is still being made: the second waits for it."""
    git_project(project_dir, monkeypatch)
    commits, committed = [], asyncio.Event()

    async def held_commit(self, *args, real=AgentRunner._branch_ready, **more):
        commits.append("begun")
        await committed.wait()
        try:
            return await real(self, *args, **more)
        finally:
            commits.append("over")

    go, first, held = tmp_path / "go", Gate(), Gate()

    def let_go_of(snap):
        return [t["status"] for t in snap["tool_calls"] if t["name"] == "message_agent"] == [
            "interrupted"
        ]

    client, provider, _model = session_app(
        [{"call": "spawn_agent", "args": {"role": "Coder", "task": "do A"}}, {"say": "Open."}],
        default_steps={
            "Coder": [
                first.step(text("A done")),
                step(write("a.txt", "A")),
                held.step(text("never")),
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
    if let_go == "twice":
        monkeypatch.setattr(AgentRunner, "_branch_ready", held_commit)
    go.touch()
    if let_go == "twice":
        try:
            until(client, cid, let_go_of, timeout=60)
        finally:  # (never held past the test)
            client.portal.call(sets, committed)
    snap = until(client, cid, lambda s: last(s, "Coder")["status"] == "cancelled", timeout=LONG)
    assert ended(last(snap, "Coder")) == CUT
    snap = until(client, cid, lambda s: s["runs"][-1]["status"] == "completed", timeout=LONG)
    (card,) = snap["merges"]
    assert (card["status"], [f["path"] for f in card["files"]]) == ("kept", ["a.txt"]), card
    if let_go == "twice":  # (one at a time)
        assert commits and commits == ["begun", "over"] * (len(commits) // 2), commits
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


def sent_on(session_app, project_dir, tmp_path, *drop):  # noqa: F811
    """The Coder, finished, at work again on a message whose call waits for it, nobody else out:
    then `drop`, and the CLI's last word, that it is at work. (the client, the chat, its turn)"""
    go, sent, held = tmp_path / "go", tmp_path / "sent", Gate()
    client, provider, _model = session_app(
        [
            {"call": "spawn_agent", "args": {"role": "Coder", "task": "do A"}},
            {"wait_for": str(sent)},
            {"send": "message_agent", "args": {"to": "Coder", "message": "once more"}},
            {"wait_for": str(go)},
            *drop,
            {"say": "The Coder is at work."},
        ],
        default_steps={"Coder": [text("A done"), held.step(text("never"))]},
    )
    on_the_other(client, provider, "Coder")
    cid, run_id = start(client, project_dir, provider)
    until(client, cid, lambda s: statuses(s).get("Coder") == "completed", timeout=60)
    sent.touch()
    until_true(held._partial_seen.is_set, "the Coder at work again")
    session_app.rescript([{"say": "Read."}])
    go.touch()
    return client, cid, run_id


@pytest.mark.parametrize("drop", [[{"cancel": True}], []], ids=["cancelled", "closed"])
def test_its_opener_reads_that_it_ended_before_the_answer_does(
    session_app,  # noqa: F811
    project_dir,
    tmp_path,
    drop,
):
    client, cid, _run = sent_on(session_app, project_dir, tmp_path, *drop)
    snap = until(client, cid, lambda s: s["runs"][0]["status"] == "completed", timeout=60)
    assert ended(last(snap, "Coder")) == CUT
    assert said(snap)[-2:] == ["The Coder is at work.", "Read."]
    (told,) = [m for m in snap["messages"] if m["content"] == CUT_TOLD.format(name="Coder")]
    assert told["delivered_at"], told
    nothing_left(client)


def test_the_turns_stop_before_its_opener_read_it(
    session_app,  # noqa: F811
    project_dir,
    tmp_path,
):
    client, cid, run_id = sent_on(
        session_app, project_dir, tmp_path, {"cancel": True}, {"hang": True}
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
                "args": {"role": "Researcher", "task": "LOOKUP"},
                "pending": True,
            },
            {"wait_for": str(go)},
            {"cancel": True},
            {"say": "Went on."},
        ],
        default_steps={},
        task_scripts={"LOOKUP": [{"say": "Looking."}, {"hang": True}]},
    )
    changed(client, f"/api/providers/{provider['id']}", for_agents=True)
    cid, _run = native_start(client, project_dir, provider)
    until(client, cid, lambda s: "Looking." in str(s["messages"]), timeout=60)
    monkeypatch.setattr(AgentRunner, "_native_work_last_look", held_look)
    snap = client.get(f"/api/conversations/{cid}").json()
    assert stop(client, last(snap, "Researcher")["id"]).status_code == 204
    until_true(lambda: stopping, "its stop under way")
    native_app.rescript([{"say": "Read."}])
    go.touch()
    snap = until(client, cid, lambda s: s["runs"][0]["status"] == "completed", timeout=60)
    assert ended(last(snap, "Researcher")) == ("cancelled", USERS_STOP)
    words = [m["content"] for m in snap["messages"]]
    assert words.count(USER_STOPPED.format(name="Researcher")) == 1, words
    assert CUT_TOLD.format(name="Researcher") not in words
    nothing_left(client)


@needs_git
def test_the_report_of_one_that_finished_is_left_for_its_opener(
    native_app,  # noqa: F811
    project_dir,
    tmp_path,
    monkeypatch,
):
    """It finished, and its opener stood in line for its own place again as its CLI let go."""
    git_project(project_dir, monkeypatch)
    go, first, second = tmp_path / "go", Gate(), Gate()

    def spawn(role, task, **more):
        return {"koloni": "spawn_agent", "args": {"role": role, "task": task}, **more}

    client, provider, _model = native_app(
        [
            spawn("Coder", "do A"),
            spawn("Researcher", "LOOKUP", pending=True, after=str(tmp_path / "in_line")),
            spawn("Coder", "do B"),
            {"wait_for": str(go)},
            {"cancel": True},
            {"say": "The Researcher is at work."},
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

    until(client, cid, lambda s: statuses(s).get("Researcher") == "queued", timeout=60)
    until_true(in_line(1), "the Researcher in line")
    (tmp_path / "in_line").touch()
    until_true(in_line(2), "the second Coder in line behind it")
    first.release()
    until_true(second._partial_seen.is_set, "the second Coder at work")
    until_true(in_line(1), "the Orchestrator in line for its own place")
    native_app.rescript([{"say": "Read."}])
    go.touch()
    # (It reads it at once: with the one place taken, in no line for it.)
    snap = until(client, cid, lambda s: s["runs"][0]["status"] == "completed", timeout=60)
    first_said, then = said(snap)[-2:]
    assert first_said.startswith("The Researcher is at work.") and then == "Read."
    assert ended(last(snap, "Researcher")) == ("completed", None)
    assert statuses(snap)["Coder 2"] == "running"
    left = [m for m in snap["messages"] if m["role"] == "agent" and "finding is 42" in m["content"]]
    assert len(left) == 1 and left[0]["delivered_at"], snap["messages"]
    second.release()
    settled(client, cid, LONG)
    nothing_left(client)


@pytest.mark.parametrize("how", ["gone_on_with", "sent_on"])
def test_the_reply_of_one_sent_on_is_left_for_its_sender(
    session_app,  # noqa: F811
    project_dir,
    tmp_path,
    how,
):
    """The same for a message: its reply came, the sender in line for its own place again."""
    go, sent, again, other = tmp_path / "go", tmp_path / "sent", Gate(), Gate()
    opens = {"call": "spawn_agent", "args": {"role": "Coder", "task": "do A"}}
    drops = [
        {"send": "message_agent", "args": {"to": "Coder", "message": "once more"}},
        {"wait_for": str(tmp_path / "on")},
        {"call": "spawn_agent", "args": {"role": "Tester", "task": "do T"}},
        {"wait_for": str(go)},
        {"cancel": True},
        {"say": "The Coder is at work."},
    ]
    client, provider, _model = session_app(
        [opens, {"wait_for": str(sent)}, *(drops if how == "sent_on" else [{"say": "Open."}])],
        default_steps={
            "Coder": [text("A done"), again.step(text("done again"))],
            "Tester": [other.step(text("T done"))],
        },
    )
    on_the_other(client, provider, "Coder", "Tester")
    changed(client, "/api/settings", spawn_max_parallel=1)
    cid, _run = start(client, project_dir, provider)
    until(client, cid, lambda s: statuses(s).get("Coder") == "completed", timeout=60)
    if how == "gone_on_with":
        session_app.rescript([{"say": "Read it."}])  # (its step reading the report)
    sent.touch()
    if how == "gone_on_with":
        until(client, cid, lambda s: s["runs"][0]["status"] == "completed", timeout=60)
        session_app.rescript(drops)
        client.post(f"/api/conversations/{cid}/messages", json={"content": "more"}, headers=OWN)
    until_true(again._partial_seen.is_set, "the Coder at work again")
    (tmp_path / "on").touch()
    runner = client.app.state.runner

    def one_in_line():
        return [len(one._waiters or ()) for one in runner._slots.values()] == [1]

    until_true(one_in_line, "the Tester in line")
    again.release()
    until_true(other._partial_seen.is_set, "the Tester at work")
    until_true(one_in_line, "the Orchestrator in line for its own place")
    session_app.rescript([{"say": "Read."}])
    go.touch()
    snap = until(client, cid, lambda s: said(s)[-1:] == ["Read."], timeout=60)
    assert statuses(snap)["Tester"] == "running"
    left = [m for m in snap["messages"] if m["role"] == "agent" and "done again" in m["content"]]
    assert len(left) == 1 and left[0]["delivered_at"], snap["messages"]
    other.release()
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
