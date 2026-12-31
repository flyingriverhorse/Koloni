"""An agent a CLI Orchestrator sent back to work, and what comes while it works: a second message to
it is never lost, it can be stopped alone, a check opened beside it is told, and each reply wakes the
Orchestrator as it comes. (An independent review of the calls answered at once, 31 Dec 2026.)
Stand-in CLIs and models only."""

from types import SimpleNamespace

import pytest

from app.agent import AgentRunner
from app.agent.message_modes import LEFT_AT_WORK, sent_as
from app.agent.spawn_mixin import CHECK_BESIDE
from app.checked import ledger
from tests.conftest import Gate
from tests.test_chat_flow import text
from tests.test_claim_scenarios import git_project, write
from tests.test_dropped_call import changed, last, on_the_other, said, until_true
from tests.test_native_agent import native_app  # noqa: F401  (a fixture)
from tests.test_native_agent import start as native_start
from tests.test_parallel import statuses, until
from tests.test_question_to_orchestrator import ask, begin, bg, finished, made, tell, when
from tests.test_session_agent import session_app  # noqa: F401  (a fixture)
from tests.test_session_agent import start as session_start
from tests.test_side_by_side import LONG, asks, cli, over, replies, sent, sent_on  # noqa: F401
from tests.test_spawn import call, step
from tests.test_stop_agent import stop
from tests.test_take_in_scenarios import needs_git

READ = [{"say": "Read."}]


def all_over(snap):
    return all(over(r) for r in snap["runs"])


@pytest.mark.parametrize("at", ["opened", "sent_on"])
def test_a_message_to_one_on_its_last_step_is_taken_up_once_its_work_ends(
    cli,  # noqa: F811
    project_dir,
    tmp_path,
    at,
):
    """Its work ends before it takes another step: "handed this at its next step, if it takes one"
    lost the message, and nobody was told."""
    app, verb, start = cli
    done, second, held = tmp_path / "done", tmp_path / "second", Gate()
    first = [
        {"wait_for": str(done)},
        asks(verb, "message_agent", to="Coder", message="MENDONE"),
    ]
    client, provider, model = app(
        [
            asks(verb, "spawn_agent", role="Coder", task="do A"),
            *(first if at == "sent_on" else []),
            {"wait_for": str(second)},
            asks(verb, "message_agent", to="Coder", message="MENDTWO"),
            {"say": "Asked."},
        ],
        default_steps={
            "Coder": [
                *([text("made")] if at == "sent_on" else []),
                held.step(text("first over")),
                text("second mended"),
            ]
        },
    )
    on_the_other(client, provider, "Coder")
    cid, _run = start(client, project_dir, provider)
    if at == "sent_on":
        until(client, cid, lambda s: statuses(s).get("Coder") == "completed", timeout=LONG)
        done.touch()
    until_true(held._partial_seen.is_set, "the Coder on its last step")
    second.touch()
    snap = until(client, cid, lambda s: "Asked." in str(said(s)), timeout=LONG)
    assert sent(snap)[-1]["result"] == LEFT_AT_WORK.format(name="Coder")
    app.rescript(READ)
    held.release()
    snap = until(client, cid, lambda s: all_over(s) and "second mended" in replies(s), timeout=LONG)
    (message,) = [m for m in snap["messages"] if m["content"] == "MENDTWO"]
    assert message["delivered_at"] and "MENDTWO" in str(model.calls_of["Coder"][-1])


@pytest.mark.parametrize("role", ["Reviewer", pytest.param("Coder", marks=needs_git)])
def test_two_messages_in_one_reply_to_one_on_the_same_cli_both_reach_it(
    native_app,  # noqa: F811
    project_dir,
    tmp_path,
    monkeypatch,
    role,
):
    """Its CLI, just started, takes no message yet: the second was refused, "cannot be messaged by
    you now"."""
    if role == "Coder":  # (on its branch: with no git it is waited for)
        git_project(project_dir, monkeypatch)
    done = tmp_path / "done"
    client, provider, _model = native_app(
        [
            asks("koloni", "spawn_agent", role=role, task="FIRSTTASK"),
            {"wait_for": str(done)},
            asks("koloni", "message_agent", to=role, message="MENDONE"),
            asks("koloni", "message_agent", to=role, message="MENDTWO"),
            {"say": "Asked."},
        ],
        task_scripts={
            "MENDTWO": [{"say": "looked at two"}],
            "MENDONE": [{"say": "looked at one"}],
            "FIRSTTASK": [{"say": "made"}],
        },
    )
    changed(client, f"/api/providers/{provider['id']}", for_agents=True)
    cid, _run = native_start(client, project_dir, provider)
    until(client, cid, lambda s: statuses(s).get(role) == "completed", timeout=LONG)
    done.touch()
    snap = until(client, cid, lambda s: "Asked." in str(said(s)), timeout=LONG)
    assert [one["status"] for one in sent(snap)] == ["succeeded"] * 2, sent(snap)
    until(client, cid, all_over, timeout=LONG)
    snap = client.get(f"/api/conversations/{cid}").json()
    read = [m["delivered_at"] for m in snap["messages"] if m["content"] in ("MENDONE", "MENDTWO")]
    assert len(read) == 2 and all(read), snap["messages"]
    assert "looked at two" in replies(snap)  # (or both in its one turn, where they came together)


@pytest.mark.parametrize("who", ["orchestrator", "user"])
@pytest.mark.parametrize("of", ["this_answer", pytest.param("an_earlier_one", marks=needs_git)])
def test_one_sent_on_can_be_stopped_alone(
    session_app,  # noqa: F811
    project_dir,
    tmp_path,
    monkeypatch,
    of,
    who,
):
    """By its Orchestrator's stop_agent and by the user's Stop, whichever answer's agent it is; what
    it wrote is kept on its branch's card."""
    git_project(project_dir, monkeypatch)
    done, second, held = tmp_path / "done", tmp_path / "second", Gate()
    opens = asks("call", "spawn_agent", role="Coder", task="do A")
    sends = [
        asks("call", "message_agent", to="Coder", message="mend it"),
        {"wait_for": str(second)},
        *([asks("call", "stop_agent", name="Coder")] if who == "orchestrator" else []),
        {"say": "Asked."},
    ]
    here = of == "this_answer"
    client, provider, _model = session_app(
        [opens, {"wait_for": str(done)}, *sends] if here else [opens, {"say": "Open."}],
        default_steps={
            "Coder": [text("ZMADEZ"), step(write("b.txt", "B")), held.step(text("never"))]
        },
        **({} if here else {"later_script": READ, "later_when": "ZMADEZ"}),
    )
    on_the_other(client, provider, "Coder")
    cid, _run = session_start(client, project_dir, provider)
    until(client, cid, lambda s: statuses(s).get("Coder") == "completed", timeout=LONG)
    if here:
        done.touch()
    else:
        until(client, cid, lambda s: "Read." in said(s) and all_over(s), timeout=LONG)
        session_app.rescript(sends)
        client.post(f"/api/conversations/{cid}/messages", json={"content": "mend"})
    until_true(held._partial_seen.is_set, "the Coder at work again, its file written")
    if who == "user":
        coder = last(client.get(f"/api/conversations/{cid}").json(), "Coder")
        (row,) = client.get(f"/api/projects/{_project(client, cid)}/work").json()["at_work"]
        assert (row["name"], row["stoppable"]) == ("Coder", True)
        assert stop(client, coder["id"]).status_code == 204
        until(client, cid, lambda s: last(s, "Coder")["status"] == "cancelled", timeout=LONG)
    second.touch()
    until(client, cid, lambda s: "Asked." in str(said(s)), timeout=LONG)
    session_app.rescript(READ)
    snap = until(client, cid, lambda s: all_over(s) and s["merges"], timeout=LONG)
    assert last(snap, "Coder")["status"] == "cancelled"
    assert [f["path"] for m in snap["merges"] for f in m["files"]] == ["b.txt"], snap["merges"]
    if who == "orchestrator":
        (told,) = [t for t in snap["tool_calls"] if t["name"] == "stop_agent"]
        assert told["status"] == "succeeded" and "Coder" in told["result"], told
        assert "may not have" not in str(snap["messages"])  # (it stopped it: no run more to say so)


def _project(client, cid):
    return client.get(f"/api/conversations/{cid}").json()["conversation"]["project_id"]


@pytest.mark.parametrize("who", ["orchestrator", "user"])
def test_stopping_one_sent_on_that_waits_for_its_helper_ends_the_helper_and_the_answer(
    session_app,  # noqa: F811
    project_dir,
    tmp_path,
    who,
):
    """The helper stood "running" with nobody working it, and the answer never ended."""
    done, second, held = tmp_path / "done", tmp_path / "second", Gate()
    client, provider, _model = session_app(
        [
            asks("call", "spawn_agent", role="Coder", task="do A"),
            {"wait_for": str(done)},
            asks("call", "message_agent", to="Coder", message="mend it"),
            {"wait_for": str(second)},
            *([asks("call", "stop_agent", name="Coder")] if who == "orchestrator" else []),
            {"say": "Asked."},
        ],
        default_steps={
            "Coder": [text("made"), step(call("spawn_agent", {"role": "Tester", "task": "try"}))],
            "Tester": [held.step(text("never"))],
        },
    )
    on_the_other(client, provider, "Coder", "Tester")
    cid, _run = session_start(client, project_dir, provider)
    until(client, cid, lambda s: statuses(s).get("Coder") == "completed", timeout=LONG)
    done.touch()
    until_true(held._partial_seen.is_set, "the Coder's helper at work")
    if who == "user":
        coder = last(client.get(f"/api/conversations/{cid}").json(), "Coder")
        assert stop(client, coder["id"]).status_code == 204
    second.touch()
    until(client, cid, lambda s: "Asked." in str(said(s)), timeout=LONG)
    session_app.rescript(READ)
    try:
        snap = until(client, cid, all_over, timeout=LONG)
    finally:
        held.release()
    assert {last(snap, one)["status"] for one in ("Coder", "Tester")} == {"cancelled"}


@pytest.mark.usefixtures("kept_roles")
def test_stopping_one_whose_reply_the_orchestrator_let_go_of_ends_the_answer(
    make_client, project_dir
):
    """An API model's: its wait for the reply was let go by a question, then the asker stopped."""
    holder, held = {}, Gate()
    script = {
        "Lead": [
            step(bg("Coder", "plan", "s1")),
            when(finished(holder, "Coder"), tell("Coder", "One more thing.", id="m0")),
            tell("Coder", "Strict."),
            *[text("done")] * 4,
        ],
        "Coder": [text("Lenient."), ask(), held.step(text("never"))],
    }
    client, _model = made(make_client, script, holder)
    cid, _run = begin(client, project_dir)
    until_true(held._partial_seen.is_set, "the Coder at work on the answer")
    coder = last(client.get(f"/api/conversations/{cid}").json(), "Coder")
    assert stop(client, coder["id"]).status_code == 204
    try:
        snap = until(client, cid, all_over, timeout=LONG)
    finally:
        held.release()
    assert last(snap, "Coder")["status"] == "cancelled"


@needs_git
@pytest.mark.parametrize("of", ["this_answer", "an_earlier_one"])
def test_a_report_wakes_the_orchestrator_while_one_sent_on_still_works(
    session_app,  # noqa: F811
    project_dir,
    tmp_path,
    monkeypatch,
    of,
):
    """The report of an agent that may outlive its answer - this answer's, or an earlier one's -
    waited for the mend's end."""
    git_project(project_dir, monkeypatch)
    done, coder, tester = tmp_path / "done", Gate(), Gate()
    opens = [asks("call", "spawn_agent", role="Coder", task="do A"), {"wait_for": str(done)}]
    tries = asks("call", "spawn_agent", role="Tester", task="try")
    sends = [asks("call", "message_agent", to="Coder", message="mend it")]
    here = of == "this_answer"
    client, provider, _model = session_app(
        [*opens, *sends, tries, {"say": "Asked."}] if here else [tries, {"say": "Open."}],
        default_steps={
            "Coder": [text("made"), coder.step(text("A mended"))],
            "Tester": [tester.step(text("tests pass"))],
        },
    )
    on_the_other(client, provider, "Coder", "Tester")
    cid, _run = session_start(client, project_dir, provider)
    try:
        if not here:
            until(client, cid, lambda s: "Open." in said(s) and all_over(s), timeout=LONG)
            session_app.rescript([*opens, *sends, {"say": "Asked."}])
            client.post(f"/api/conversations/{cid}/messages", json={"content": "do A"})
        until(client, cid, lambda s: statuses(s).get("Coder") == "completed", timeout=LONG)
        done.touch()
        until_true(tester._partial_seen.is_set, "the Tester at work")
        until_true(coder._partial_seen.is_set, "the Coder at work again")
        until(
            client,
            cid,
            lambda s: "Asked." in said(s) and last(s, "Lead")["status"] == "waiting",
            timeout=LONG,
        )
        session_app.rescript(READ)
        tester.release()
        snap = until(client, cid, lambda s: "Read." in said(s), timeout=LONG)
        assert "tests pass" in replies(snap) and last(snap, "Coder")["status"] == "running"
    finally:
        tester.release()
        coder.release()
    until(client, cid, all_over, timeout=LONG)


def test_each_reply_wakes_the_orchestrator_while_another_still_works(
    cli,  # noqa: F811
    project_dir,
    tmp_path,
):
    client, cid, _run, coder, reviewer = sent_on(cli, project_dir, tmp_path)
    until(client, cid, lambda s: statuses(s).get("Lead") == "waiting", timeout=LONG)
    cli[0].rescript([{"say": "Read the first."}])
    coder.release()
    snap = until(client, cid, lambda s: "Read the first." in str(said(s)), timeout=LONG)
    assert "A mended" in replies(snap) and statuses(snap)["Reviewer"] == "running"
    cli[0].rescript([{"say": "Read the second."}])
    reviewer.release()
    snap = until(client, cid, lambda s: "Read the second." in str(said(s)), timeout=LONG)
    until(client, cid, all_over, timeout=LONG)


@needs_git
@pytest.mark.parametrize("wrote", [True, False], ids=["wrote", "just_begun"])
def test_a_check_opened_beside_a_mend_is_told_the_mend_is_not_in_the_project(
    session_app,  # noqa: F811
    project_dir,
    tmp_path,
    monkeypatch,
    wrote,
):
    git_project(project_dir, monkeypatch)
    done, second, held = tmp_path / "done", tmp_path / "second", Gate()
    mends = [step(write("b.txt", "B"))] if wrote else []
    client, provider, _model = session_app(
        [
            asks("call", "spawn_agent", role="Coder", task="do A"),
            {"wait_for": str(done)},
            asks("call", "message_agent", to="Coder", message="mend it"),
            {"wait_for": str(second)},
            asks("call", "spawn_agent", role="Reviewer", task="look at it"),
            {"say": "Asked."},
        ],
        default_steps={
            "Coder": [
                step(write("a.txt", "A")),
                text("ZMADEZ"),
                *mends,
                held.step(text("ZMENDZ")),
            ],
            "Reviewer": [text("fine")],
        },
    )
    on_the_other(client, provider, "Coder", "Reviewer")
    cid, _run = session_start(client, project_dir, provider)
    until(client, cid, lambda s: statuses(s).get("Coder") == "completed", timeout=LONG)
    done.touch()
    until_true(held._partial_seen.is_set, "the Coder mending")
    second.touch()
    snap = until(client, cid, lambda s: statuses(s).get("Reviewer") == "completed", timeout=LONG)
    assert CHECK_BESIDE.format(names="Coder") in last(snap, "Reviewer")["task"]
    session_app.rescript(READ)
    held.release()
    until(client, cid, all_over, timeout=LONG)


@needs_git
def test_a_file_its_command_made_beside_a_checker_stays_the_orchestrators(
    native_app,  # noqa: F811
    project_dir,
    tmp_path,
    monkeypatch,
):
    """The Reviewer's look at the same folder saw it too, and it became nobody's. What the user saves
    while only the Reviewer looks is not the Orchestrator's; what they save as its own CLI works is
    told as with no Reviewer there: on its record, only seen to change."""
    git_project(project_dir, monkeypatch)
    on, go = tmp_path / "on", tmp_path / "go"
    client, provider, _model = native_app(
        [
            asks("koloni", "spawn_agent", role="Reviewer", task="LOOKTASK"),
            {"wait_for": str(on)},
            {"run": "make built", "touches": {"built.txt": "b\n"}},
            {"say": "Built."},
        ],
        task_scripts={
            "LOOKTASK": [
                {"say": "Looking."},
                {"wait_for": str(go)},
                {"run": "dir", "output": "x"},
                {"say": "It holds."},
            ]
        },
        later_script=READ,
        later_when="It holds.",
    )
    changed(client, f"/api/providers/{provider['id']}", for_agents=True)
    cid, run_id = native_start(client, project_dir, provider)
    until(client, cid, lambda s: "Looking." in str(s["messages"]), timeout=LONG)
    (project_dir / "early.txt").write_text("my own\n", encoding="utf-8")
    on.touch()
    until(client, cid, lambda s: statuses(s)["Lead"] == "waiting", timeout=LONG)  # (its turn over)
    (project_dir / "mine.txt").write_text("my own\n", encoding="utf-8")
    go.touch()
    until(client, cid, lambda s: all_over(s) and "Read." in said(s), timeout=LONG)
    snap = client.get(f"/api/conversations/{cid}").json()
    by = {a["id"]: a["name"] for a in snap["agents"]}
    rows = {(by[c["agent_id"]], c["path"], c["origin"]) for c in snap["file_changes"]}
    ours = {("Lead", "built.txt", "cli"), ("Lead", "early.txt", "cli")}
    assert rows == {*ours, ("Reviewer", "mine.txt", "beside")}
    with client.app.state.session_factory() as session:
        told = ledger.of_turn(session, run_id)
    assert f'"early.txt" (+1 -0; {ledger.ONLY_SEEN})' in told, told
    (landed,) = [m["content"] for m in snap["messages"] if m["role"] == "landed"]
    assert "built.txt" in landed.split("by whom is not known: mine.txt")[0], landed


@pytest.mark.parametrize("writes", [True, False])
def test_a_message_waits_where_the_two_clis_work_in_one_place(writes):
    """Asked as the turns there are taken: an Orchestrator whose write tools are off still works in
    the project with its commands (its message was answered "started" while its agent waited)."""

    def one(depth, tools):
        model = SimpleNamespace(native=True)
        who = SimpleNamespace(depth=depth, answering=False, discussion=False, model=model)
        return SimpleNamespace(**vars(who), tools=tools, cid="c", agent_id=f"a{depth}")

    runner = SimpleNamespace(_place_of=AgentRunner._place_of, _copy_place=lambda _target: None)
    lead, worker = one(0, ("run_command",)), one(1, ("write_file",) if writes else ("run_command",))
    way = sent_as(runner, lead, worker, "continue", "reply")
    assert way == ("reply" if writes else "leave")
