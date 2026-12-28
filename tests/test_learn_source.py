"""learn_source: the user asks in the chat that a source be learned, and the Orchestrator has it
learned in the background and goes on. KOLONİ's line says how far it is and how it ended, with
Stop, See and Undo; its end wakes an answer, as a background command's does."""

import asyncio
import json
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.agent import AgentRunner, learn_mixin, recover_interrupted
from app.agent.living_mixin import reports_waiting
from app.agent.words import CANARY_STOPPED
from app.db.models import Message, Project, ProjectKnowledge
from app.memory import knowledge, learning
from app.shapes.schemas import Knowledge
from tests.conftest import scaled
from tests.keyed import OWN
from tests.test_chat_flow import text
from tests.test_experts_deep_scenarios import pages
from tests.test_experts_scenarios import SITE
from tests.test_native_agent import native_app  # noqa: F401  (a fixture)
from tests.test_native_agent import start as native_start
from tests.test_outlive_scenarios import until_true
from tests.test_outside_read_full_auto import asked_of, home, judging, other, read_in  # noqa: F401
from tests.test_spawn import begin, call, names, spawn, step
from tests.test_wake_scenarios import settled, until, woken_one, woken_runs

GUIDE = "## What it offers\n- it charges cards · docs/pay.md · official"
ASKS_GUIDE = knowledge.GUIDE_ASKED.split("{topic}")[0]


def teaches(model, *answers):
    """The guide's requests are answered apart from the Orchestrator's steps, `answers` in turn: the
    last one again for those after it. What they were asked."""
    real, left, asked = model.stream_step, [*answers], []

    async def stream_step(model_id, messages, tools, on_delta, on_thinking=None):
        if not str(messages[0]["content"]).startswith(ASKS_GUIDE):
            return await real(model_id, messages, tools, on_delta, on_thinking)
        asked.append(messages)
        one = left.pop(0) if len(left) > 1 else left[0]
        if isinstance(one, Exception):
            raise one
        return await one(on_delta) if callable(one) else one

    model.stream_step = stream_step
    return asked


def learns(source, topic=None, id="k1"):
    return step(call("learn_source", {"source": source, **({"topic": topic} if topic else {})}, id))


@pytest.fixture
def docs(project_dir):
    (project_dir / "docs").mkdir(exist_ok=True)
    (project_dir / "docs" / "pay.md").write_text("charge() charges a card", encoding="utf-8")
    return project_dir


def lines(snap):
    return [
        (one["content"], one["learning"]["status"], one["learning"]["undo"])
        for one in snap["messages"]
        if one["learning"]
    ]


def line_id(snap):
    (one,) = [one["id"] for one in snap["messages"] if one["learning"]]
    return one


def notes(snap):
    return [one["content"] for one in snap["messages"] if one["learning_over"]]


def said(snap, id="k1"):
    (one,) = [one for one in snap["tool_calls"] if one["provider_call_id"] == id]
    return one["status"], one["result"]


def rows(client, pid=None):
    with client.app.state.session_factory() as session:
        found = session.query(ProjectKnowledge).filter(ProjectKnowledge.project_id.is_not(None))
        return [SimpleNamespace(id=one.id, topic=one.topic, sources=one.sources) for one in found]


def goes_on(client, cid, run_id):
    with client.app.state.session_factory() as session:
        return client.app.state.runner._chain_goes_on(session, cid, [run_id])


def over(client, cid):
    """The chat once its answer is over, no learning is at work and what it woke is over."""
    settled(client, cid, 20)
    until_true(lambda: not client.app.state.runner._learnings, 20)
    return settled(client, cid, 20)


def test_a_source_named_in_the_chat_is_learned_while_the_chat_goes_on(
    make_client, wait_run, docs, gate
):
    client, model = make_client(
        [learns("docs", "Örnek fiyatları"), text("I am learning it."), text("It is learned.")]
    )
    asked = teaches(model, gate.step(text(GUIDE)))
    cid, run_id = begin(client, docs, content="Learn our pricing docs: docs")
    snap = wait_run(client, cid, run_id)
    # The answer is over and the learning is not: its line stands in the chat, with no count.
    status, told = said(snap)
    assert status == "succeeded" and "Örnek fiyatları in the background, from docs." in told
    assert lines(snap) == [("Learning Örnek fiyatları", "learning", False)]
    assert notes(snap) == [] and woken_runs(client, cid) == []
    assert goes_on(client, cid, run_id)  # (a secret given for this message is kept for its end)
    gate.release()
    woken = woken_one(client, cid, 20)
    assert (woken.status, woken.woken_by) == ("completed", run_id)
    snap = over(client, cid)
    assert lines(snap) == [("Learned Örnek fiyatları, 1 file", "learned", True)]
    folder = docs / ".koloni" / "knowledge" / "ornek-fiyatlar"
    assert (folder / "guide.md").read_text(encoding="utf-8").strip() == GUIDE
    # The Orchestrator is told, with the guide's path, and it answers with no word of the user's.
    (note,) = notes(snap)
    assert note.startswith("KOLONİ, of your learn_source: Örnek fiyatları - learned: 1 read")
    assert "/.koloni/knowledge/ornek-fiyatlar/guide.md" in note and note in str(model.calls[-1])
    assert len(asked) == 1 and len(rows(client)) == 1
    # (Learn on its card goes on with the model the chat learned it with.)
    pid = client.get(f"/api/conversations/{cid}").json()["conversation"]["project_id"]
    (card,) = [
        one
        for one in client.get(f"/api/projects/{pid}/knowledge").json()
        if one["project_id"] == pid
    ]
    assert card["knowledge"]["learn_with"]["model_id"] and card["state"]["guide"]


def test_an_end_while_the_answer_is_at_work_is_read_there(make_client, wait_run, docs, gate):
    client, model = make_client([learns("docs"), gate.step(text("wait")), text("I used it.")])
    teaches(model, text(GUIDE))
    cid, run_id = begin(client, docs, content="Learn docs, then write with it")
    until(client, cid, lambda s: notes(s) != [], 20)
    gate.release()
    wait_run(client, cid, run_id)
    snap = over(client, cid)
    assert len(snap["runs"]) == 1 and "docs - learned: 1 read" in str(model.calls[-1])


def test_a_site_says_how_many_of_its_pages_are_read(make_client, wait_run, docs, monkeypatch, gate):
    pages(monkeypatch, count=3)
    monkeypatch.setattr(learn_mixin, "EVERY", 0.01)
    client, model = make_client([learns(f"{SITE}/pay"), text("ok"), text("done")])
    teaches(model, gate.step(text(GUIDE)))
    cid, run_id = begin(client, docs, content="learn it")
    wait_run(client, cid, run_id)
    topic = rows(client)[0].topic
    until(client, cid, lambda s: lines(s)[0][0] == f"Learning {topic} · 3 of 3 pages", 20)
    gate.release()
    assert lines(over(client, cid)) == [(f"Learned {topic}, 3 pages", "learned", True)]


@pytest.mark.parametrize("how", ["its Stop", "Stop everything"])
@pytest.mark.parametrize("before", [False, True])
def test_a_stopped_one_tells_nobody_and_leaves_the_guide_as_it_was(
    make_client, wait_run, docs, gate, how, before
):
    client, model = make_client([learns("docs"), text("ok"), text("done"), text("x"), text("y")])
    guide = docs / ".koloni" / "knowledge" / "docs" / "guide.md"
    if before:
        teaches(model, text(GUIDE))
        cid, _run = begin(client, docs, content="learn it")
        over(client, cid)
        (docs / "docs" / "pay.md").write_text("refund() gives it back", encoding="utf-8")
        model.steps[:] = [learns("docs", id="k2"), text("ok"), text("never")]
    asked = teaches(model, gate.step(text("## New")))
    cid, run_id = begin(client, docs, content="learn it")
    snap = wait_run(client, cid, run_id)
    until_true(lambda: asked, 20)
    if how == "its Stop":
        path = f"/api/learnings/{line_id(snap)}/stop"
        assert client.post(path).status_code == 403  # (only the app's own page)
        assert client.post(path, headers=OWN).status_code == 204
    else:
        assert client.post("/api/hold", headers=OWN).status_code == 200
        until_true(lambda: not client.app.state.runner._learnings, 20)
        assert client.post("/api/hold/resume", headers=OWN).status_code == 200
    snap = over(client, cid)
    assert lines(snap) == [("docs: stopped by you", "stopped", False)]
    assert notes(snap) == [] and woken_runs(client, cid) == []
    if how == "its Stop":
        assert client.post(path, headers=OWN).status_code == 409
    # Nothing half-written stands as learned: no guide, or the one there was.
    assert (guide.read_text(encoding="utf-8").strip() if guide.exists() else None) == (
        GUIDE if before else None
    )
    (row,) = rows(client)
    assert not knowledge.learning(str(docs), {"topic": row.topic, "sources": row.sources})


def test_one_that_fails_says_why_and_the_orchestrator_is_told(make_client, wait_run, docs):
    client, model = make_client([learns("missing/pay.md"), text("ok"), text("It is not there.")])
    asked = teaches(model, text(GUIDE))
    cid, run_id = begin(client, docs, content="learn it")
    woken_one(client, cid, 20)
    snap = over(client, cid)
    ((line, status, undo),) = lines(snap)
    assert line.startswith("Not learned: ") and (status, undo) == ("failed", False)
    (note,) = notes(snap)
    assert " was not learned: " in note and note in str(model.calls[-1]) and asked == []


def test_the_answer_koloni_stops_takes_its_learning_with_it(make_client, wait_run, docs, gate):
    client, model = make_client([learns("docs"), gate.step(text("ok"))])
    teaches(model, gate.step(text(GUIDE)))
    cid, run_id = begin(client, docs, content="learn it")
    runner = client.app.state.runner
    until_true(lambda: runner._learnings, 20)

    async def over_it():
        runner._over_budget(run_id, CANARY_STOPPED)

    client.portal.call(over_it)
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "failed"
    snap = over(client, cid)
    assert lines(snap) == [(f"Not learned: {learn_mixin.ANSWER_STOPPED}", "failed", False)]
    assert notes(snap) == [] and woken_runs(client, cid) == []


def test_undo_takes_out_what_the_learning_made_and_nothing_else(make_client, wait_run, docs):
    client, model = make_client([learns("docs"), text("ok"), text("done")])
    teaches(model, text(GUIDE))
    cid, _run_id = begin(client, docs, content="learn it")
    snap = over(client, cid)
    folder = docs / ".koloni" / "knowledge" / "docs"
    (folder / "mine.md").write_text("the user's own", encoding="utf-8")
    path = f"/api/learnings/{line_id(snap)}/undo"
    assert client.post(path).status_code == 403
    assert client.post(path, headers=OWN).status_code == 204
    snap = client.get(f"/api/conversations/{cid}").json()
    assert lines(snap) == [("Learned docs, 1 file", "undone", False)]
    assert rows(client) == [] and [one.name for one in folder.iterdir()] == ["mine.md"]
    assert (docs / "docs" / "pay.md").exists()
    assert client.post(path, headers=OWN).status_code == 409


@pytest.mark.parametrize("since", ["changed", "learned again", "given to a role"])
def test_undo_is_refused_once_it_is_not_as_the_learning_left_it(make_client, wait_run, docs, since):
    client, model = make_client([learns("docs"), text("ok"), text("done")])
    teaches(model, text(GUIDE))
    cid, _run_id = begin(client, docs, content="learn it")
    snap = over(client, cid)
    pid, (row,) = snap["conversation"]["project_id"], rows(client)
    guide = docs / ".koloni" / "knowledge" / "docs" / "guide.md"
    if since == "changed":
        guide.write_text("the user's words", encoding="utf-8")
    elif since == "given to a role":
        role = next(one for one in client.get("/api/roles").json() if one["name"] == "Coder")
        path = f"/api/knowledge/{row.id}/roles/{role['id']}"
        assert client.put(path, json={"mode": "map"}, headers=OWN).status_code == 200
    else:
        body = {"project_id": pid}
        assert client.post(f"/api/knowledge/{row.id}/learn", json=body, headers=OWN).is_success
        until_true(lambda: not knowledge._learning, 20)
    undone = client.post(f"/api/learnings/{line_id(snap)}/undo", headers=OWN)
    assert undone.status_code == 409 and "changed or learned again since" in undone.text
    assert guide.exists() and len(rows(client)) == 1


def test_the_same_source_is_learned_again_and_has_no_undo(make_client, wait_run, docs):
    client, model = make_client(
        [
            learns("docs", "Pay"),
            text("ok"),
            text("done"),
            learns("./docs", "Money", "k2"),
            text("ok"),
            text("x"),
        ]
    )
    teaches(model, text(GUIDE))
    cid, _run_id = begin(client, docs, content="learn it")
    over(client, cid)
    second = client.post(
        f"/api/conversations/{cid}/messages", json={"content": "again"}, headers=OWN
    )
    wait_run(client, cid, second.json()["run"]["id"])
    snap = over(client, cid)
    assert [one.topic for one in rows(client)] == ["Pay"]  # (not a second one)
    assert "learned again" in said(snap, "k2")[1]
    assert lines(snap)[1] == ("Learned Pay, 1 file", "learned", False)


def test_a_topic_of_another_source_is_refused_by_that_sources_name(make_client, wait_run, docs):
    (docs / "more.md").write_text("other", encoding="utf-8")
    client, model = make_client(
        [learns("docs", "Pay"), learns("more.md", "pay", "k2"), text("ok"), text("done")]
    )
    teaches(model, text(GUIDE))
    cid, _run_id = begin(client, docs, content="learn both")
    snap = over(client, cid)
    status, told = said(snap, "k2")
    assert (
        status == "failed"
        and "Pay is what was learned from docs" in told
        and "another topic" in told
    )
    assert [one.sources for one in rows(client)] == [["docs"]] and len(lines(snap)) == 1


def test_over_the_months_budget_nothing_is_learned_and_the_user_is_told(
    make_client, wait_run, docs, monkeypatch
):
    monkeypatch.setattr(learn_mixin, "over_month", lambda session: "over its monthly budget")
    client, model = make_client([learns("docs"), text("ok")])
    asked = teaches(model, text(GUIDE))
    cid, run_id = begin(client, docs, content="learn it")
    snap = wait_run(client, cid, run_id)
    status, told = said(snap)
    assert status == "failed" and "over its monthly budget. Tell the user so" in told
    assert rows(client) == [] and lines(snap) == [] and asked == []


@pytest.mark.parametrize(
    "off, source",
    [("http_request", "https://docs.test/pay"), ("web_search", "research: card fees")],
)
def test_the_webs_switches_hold_a_learning(make_client, wait_run, docs, off, source):
    client, model = make_client([learns(source), text("ok")])
    client.put(f"/api/builtin-tools/{off}", json={"on": False}, headers=OWN)
    cid, run_id = begin(client, docs, content="learn it")
    status, told = said(wait_run(client, cid, run_id))
    assert status == "failed" and off in told and "switched off on the Tools page" in told
    assert rows(client) == []


def test_it_is_the_orchestrators_alone_and_goes_with_its_switch(make_client, wait_run, docs):
    client, model = make_client(
        {
            "Lead": [spawn("Coder", "learn docs"), text("ok"), text("x"), text("y")],
            "Coder": [learns("docs"), text("no")],
        }
    )
    cid, run_id = begin(client, docs, content="go")
    wait_run(client, cid, run_id)
    snap = settled(client, cid, 20)
    assert said(snap)[0] == "failed" and rows(client) == []
    asked = list(zip(model.calls, map(names, model.tool_args), strict=True))
    assert "learn_source" in asked[0][1]  # (the Orchestrator's first step)
    coders = [had for sent, had in asked if "Your name here is Coder." in str(sent[0])]
    assert coders and all("learn_source" not in one for one in coders)
    # Switched off on the Tools page, it is offered to nobody.
    client.put("/api/builtin-tools/learn_source", json={"on": False}, headers=OWN)
    model.by_agent["Lead"] = [learns("docs", id="k2"), text("ok")]
    second = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}, headers=OWN)
    snap = wait_run(client, cid, second.json()["run"]["id"])
    assert "learn_source" not in names(model.tool_args[-1])
    assert said(snap, "k2")[0] == "failed" and rows(client) == []


def test_a_restart_says_a_learning_was_cut_off_once_and_wakes_none(
    make_client, wait_run, docs, gate
):
    client, model = make_client([learns("docs"), text("ok"), text("I see.")])
    teaches(model, gate.step(text(GUIDE)))
    cid, run_id = begin(client, docs, content="learn it")
    wait_run(client, cid, run_id)
    client.portal.call(client.app.state.runner.shutdown)
    for _start in range(2):
        recover_interrupted(client.app.state.session_factory)
    snap = client.get(f"/api/conversations/{cid}").json()
    assert lines(snap) == [(f"Not learned: {learn_mixin.CLOSED}", "failed", False)]
    with client.app.state.session_factory() as session:
        (note,) = session.query(Message).filter_by(run_id=run_id, role="agent").all()
        assert "docs was not learned: KOLONİ closed" in note.content and note.delivered_at is None
    assert woken_runs(client, cid) == []


def test_the_next_answer_reads_that_a_learning_was_cut_off(make_client, wait_run, docs, gate):
    client, model = make_client([learns("docs"), text("ok"), text("It was cut off."), text("x")])
    teaches(model, gate.step(text(GUIDE)))
    cid, run_id = begin(client, docs, content="learn it")
    wait_run(client, cid, run_id)
    recover_interrupted(client.app.state.session_factory)
    with client.app.state.session_factory() as session:
        assert reports_waiting(session, [cid]) == {}  # (no report: the chat's own line says it)
    second = client.post(f"/api/conversations/{cid}/messages", json={"content": "so?"}, headers=OWN)
    wait_run(client, cid, second.json()["run"]["id"])
    assert "docs was not learned: KOLONİ closed" in str(model.calls[-1])


def test_one_stopped_before_its_first_step_stands_as_learning_no_more(client, docs):
    pid = client.post("/api/projects", json={"root_path": str(docs)}).json()["id"]
    body = {"topic": "This project's code", "sources": [knowledge.CODE]}
    made = client.post(f"/api/projects/{pid}/knowledge", json=body, headers=OWN).json()

    async def stopped_at_once():
        with client.app.state.session_factory() as session:
            row, project = session.get(ProjectKnowledge, made["id"]), session.get(Project, pid)
            task = learning.start(None, None, session, row, project)
        task.cancel()
        await asyncio.wait({task})

    client.portal.call(stopped_at_once)
    assert not knowledge.learning(str(docs), made["knowledge"])


def test_a_repositorys_reading_is_told_that_its_learning_was_stopped(docs, monkeypatch, tmp_path):
    """It reads in a thread, which a stopped task does not end: it writes nothing more."""
    began, told = threading.Event(), {}

    def reads(_root, _known, _source, _most, _before, tries):
        told["tries"] = tries
        began.set()
        return [], [], 0, {}

    monkeypatch.setattr(knowledge, "_repo", reads)
    known = {**Knowledge(topic="Lib", sources=["x"]).model_dump(), "sources": ["folder: /lib"]}

    async def stopped():
        knowledge.begin(str(docs), known)
        held = asyncio.Event()
        real = asyncio.to_thread

        async def to_thread(work, *args):
            got = await real(work, *args)
            if work is reads:
                await held.wait()
            return got

        monkeypatch.setattr(asyncio, "to_thread", to_thread)
        task = asyncio.create_task(knowledge.learn(str(docs), known, None, None, "Fake"))
        await real(began.wait, scaled(10))
        assert "stopped" not in told["tries"]
        task.cancel()
        await asyncio.wait({task})
        knowledge.end(str(docs), known)

    asyncio.run(stopped())
    assert told["tries"]["stopped"] is True


# --- a folder outside the project ---------------------------------------------------------------


def outside(judging, project_dir, folder, *verdicts, content="learn our other project"):  # noqa: F811
    client, lead, judge, _ = judging(
        [learns(str(folder), "Other"), text("ok"), text("x")], [*verdicts], []
    )
    asked = teaches(lead, text(GUIDE))
    cid, _run_id = begin(client, project_dir, content=content)
    return client, judge, asked, over(client, cid)


@pytest.fixture
def code(other):  # noqa: F811
    (other / "main.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    return other


def verdict(word):
    return text(json.dumps({"verdict": word, "why": "the user named it"}))


def test_a_folder_outside_is_learned_on_the_judges_word(judging, project_dir, code):  # noqa: F811
    (code / ".env").write_text("TOKEN=hunter2\n", encoding="utf-8")
    client, judge, asked, snap = outside(judging, project_dir, code, verdict("fine"))
    (question,) = asked_of(judge)
    shown = read_in(question)
    assert shown["action"] == "read a whole folder, for a model to write a guide from"
    assert Path(shown["path"]).name == code.name
    assert lines(snap)[0][1:] == ("learned", True), snap["tool_calls"]
    # Its secret files stay out, of the model's request and of what is kept.
    kept = [one for one in (project_dir / ".koloni").rglob("*") if one.is_file()]
    assert "outside notes" in str(asked) and "hunter2" not in str(asked)
    assert not [one for one in kept if "hunter2" in one.read_text(encoding="utf-8")]


def test_a_folder_the_user_named_is_open_to_it_as_to_any_read(judging, project_dir, code):  # noqa: F811
    said_so = f"learn {code}"
    client, judge, _asked, snap = outside(judging, project_dir, code, content=said_so)
    assert asked_of(judge) == [] and lines(snap)[0][1:] == ("learned", True), snap["tool_calls"]


@pytest.mark.parametrize("spelled", ["{}", "folder: {}"])
def test_a_folder_the_judge_refuses_is_not_learned(judging, project_dir, code, spelled):  # noqa: F811
    named = spelled.format(code)
    client, judge, asked, snap = outside(judging, project_dir, named, verdict("risky"))
    status, told = said(snap)
    assert len(asked_of(judge)) == 1 and status == "failed" and "not read: " in told
    assert rows(client) == [] and asked == [] and lines(snap) == []


def test_a_place_koloni_never_opens_is_refused_unasked(judging, project_dir, home):  # noqa: F811
    client, judge, asked, snap = outside(judging, project_dir, home / ".ssh")
    assert said(snap)[0] == "failed" and asked_of(judge) == [] and rows(client) == []


def test_what_its_read_refuses_is_not_learned_either(judging, project_dir, code, monkeypatch):  # noqa: F811
    """`_outside` leaves some refusals to the tool: what the folder leads to is resolved again."""

    async def left(self, ctx, call_id, ws, name, args):
        return ws

    monkeypatch.setattr(AgentRunner, "_outside", left)
    client, _judge, asked, snap = outside(judging, project_dir, code)
    assert said(snap)[0] == "failed" and rows(client) == [] and asked == []


def test_a_secret_file_of_the_project_is_not_learned(make_client, docs):
    (docs / ".env").write_text("TOKEN=hunter2\n", encoding="utf-8")
    client, model = make_client([learns(".env"), text("ok"), text("x")])
    asked = teaches(model, text(GUIDE))
    cid, _run_id = begin(client, docs, content="learn it")
    snap = over(client, cid)
    assert asked == [] and [one for one in lines(snap) if one[1] == "learned"] == []


# --- natively -----------------------------------------------------------------------------------


def test_a_native_orchestrator_has_it(native_app, wait_run, docs):  # noqa: F811
    client, provider, _ = native_app(
        [{"koloni": "learn_source", "args": {"source": "gone/pay.md"}}, {"say": "Learning it."}]
    )
    cid, run_id = native_start(client, docs, provider, mode="full_auto")
    snap = wait_run(client, cid, run_id, timeout=30)
    (one,) = [one for one in snap["tool_calls"] if one["name"] == "learn_source"]
    assert "KOLONİ is learning pay.md in the background" in one["result"], one
    assert "learn_source" in native_app.record()["tools"]
    native_app.rescript([{"say": "It is not there."}])
    assert woken_one(client, cid, 60).woken_by == run_id
    assert "pay.md was not learned" in str(native_app.record()["stdin"])
