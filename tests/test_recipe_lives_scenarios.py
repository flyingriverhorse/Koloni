"""T3 (`k-tarif-yasar`, plan `2026-12-13-tursuz-adim9-plan.md` §4): a recipe's lead outlives the
Orchestrator's answer, as any agent the Orchestrator opens does. The answer ends while the recipe
runs; the lead's report wakes a new answer, which gets its branch card's facts and may take it in;
that answer is never the user's word. Stopping the answer leaves the recipe running; stopping the
lead stops it, its branch kept on its card."""

import asyncio
import contextlib
import json
import time

import pytest

from app.config import load_settings
from app.db.models import Merge, Message, Run
from app.llm.model_client import OwnStop
from app.main import create_app
from tests.conftest import Gate, scaled
from tests.fakes import ScriptedModel
from tests.keyed import TestClient
from tests.test_b415 import STOPPED
from tests.test_chat_flow import text
from tests.test_chat_teams_scenarios import OWN, teams_of
from tests.test_claim_scenarios import write
from tests.test_outlive_scenarios import gone, until_true
from tests.test_parallel import statuses, until
from tests.test_recipe_branch import LEAD, agent, cards, on_its_branch
from tests.test_recipe_run_scenarios import made, one_step, row
from tests.test_recipes_scenarios import graph
from tests.test_recipes_scenarios import step as part
from tests.test_spawn import begin, call, spawn, step
from tests.test_take_in_scenarios import LONG, git, needs_git, ready
from tests.test_take_in_tool import take
from tests.test_wake_scenarios import woken_one, woken_runs

pytestmark = needs_git
ORIGIN = {"Origin": "http://127.0.0.1:8790"}
ASKED = ("proposed", "waiting_approval")  # (an agent whose card waits for the user's yes)


def told(model):
    """What the woken answer's first step was handed, its messages' words as they are."""
    return "\n".join(str(one["content"]) for one in model.calls_of["Lead"][2])


def opens_lead(id="l1"):
    """The Orchestrator opens the lead as its spawn_agent goes by default - on, not waited for
    (`background` said None: the suite's scripted Orchestrator waits otherwise, `tests.fakes`)."""
    return step(call("spawn_agent", {"role": LEAD, "task": "the page", "background": None}, id))


def at_work(make_client, wait_run, project_dir, lead=None, ends=None, recipe=None, **more):
    """A chat of one recipe (Web app; one Build step, or `recipe`) whose Coder has written a.py in
    its lead's worktree and waits at its gate: the Orchestrator's answer is over, the lead and its
    Coder at work. `lead`: the Orchestrator's steps after its answer; `ends`: its lead's last.
    (client, model, cid, run_id, the Coder's gate)."""
    gate = Gate()
    client, model = make_client(
        {
            "Lead": [
                opens_lead(),
                text("the team is at work"),
                *(lead or [text("read the report")]),
            ],
            LEAD: [spawn("Coder", "build a.py", "c1"), ends or text("built: at its end")],
            "Coder": [step(write("a.py", "a\n")), gate.step(text("built"))],
            **more,
        }
    )
    web = teams_of(client)["Web app"]
    drawn = (recipe or one_step)(client, "Just build", "Coder")
    cid, run_id = on_its_branch(client, project_dir, (web, drawn))
    gate.wait_partial()
    snap = wait_run(client, cid, run_id, LONG)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    until_true(lambda: run_id in client.app.state.runner._answer_over)
    return client, model, cid, run_id, gate


def test_the_orchestrators_answer_ends_while_its_recipe_runs(make_client, wait_run, project_dir):
    client, model, cid, run_id, gate = at_work(make_client, wait_run, project_dir)
    snap = client.get(f"/api/conversations/{cid}").json()
    assert statuses(snap)["Lead"] == "completed", statuses(snap)
    assert statuses(snap)[LEAD] in ("running", "waiting"), statuses(snap)  # (on its Coder)
    assert row(snap)["status"] == "running", row(snap)  # (not stopped by the answer's end)
    assert len(model.calls_of["Lead"]) == 2  # (it did not wait for its lead)
    gate.release()
    until(client, cid, lambda s: row(s)["status"] == "done", timeout=LONG)
    gone(client, run_id)


def card_of(client, run_id):
    """The lead's one card of the turn, whatever became of it."""
    with client.app.state.session_factory() as session:
        found = session.query(Merge).filter(Merge.run_id == run_id).all()
        assert [one.agent_id for one in found] == [agent(client, LEAD).id], [
            (one.agent_id, one.status, one.branch) for one in found
        ]
        return found[0]


def handle_of(client, run_id):
    """The lead's card's handle, as the Orchestrator is told it ("Web app lead #3f2a91")."""
    return f"{LEAD} #{card_of(client, run_id).id[:6]}"


def test_the_leads_report_wakes_an_answer_that_takes_its_branch_in(
    make_client, wait_run, project_dir
):
    client, model, cid, run_id, gate = at_work(
        make_client, wait_run, project_dir, lead=[take(LEAD, id="t1"), text("taken in")]
    )
    gate.release()
    woken = woken_one(client, cid, seconds=LONG)
    assert woken.woken_by == run_id and woken.status == "completed", woken.error
    # Its first step had the lead's report and its card's facts - by the card's handle.
    first = told(model)
    assert "built: at its end" in first and handle_of(client, run_id) in first, first[-1500:]
    with client.app.state.session_factory() as session:
        (merge,) = session.query(Merge).filter(Merge.run_id == run_id).all()
        assert merge.status == "applied", merge.status
    assert (project_dir / "a.py").read_text(encoding="utf-8") == "a\n"
    gone(client, run_id)


def test_a_woken_answer_that_opens_a_reviewer_of_the_team_is_no_recipe_unused(
    make_client, wait_run, project_dir
):
    # (k-tarif-2: a woken answer is a turn of its own; it goes on with the recipe's own run - its
    # Reviewer is no "recipe not used". A message of the user's later is its own chain: said there.)
    client, _model, cid, run_id, gate = at_work(
        make_client,
        wait_run,
        project_dir,
        lead=[spawn("Reviewer", "a look at a.py", "r9"), text("reviewed")],
        Reviewer=[text("Looks fine.\n\nFindings: none")],
    )
    gate.release()
    woken = woken_one(client, cid, seconds=LONG)
    assert woken.woken_by == run_id and woken.status == "completed", woken.error
    snap = client.get(f"/api/conversations/{cid}").json()
    (reviewer,) = [a for a in snap["agents"] if a["name"] == "Reviewer"]
    assert (reviewer["run_id"], reviewer["status"]) == (woken.id, "completed"), reviewer
    said = [m["content"] for m in snap["messages"] if m["role"] == "koloni"]
    assert not [one for one in said if "was not used" in one], said
    gone(client, run_id)


def test_the_users_message_meanwhile_is_its_own_answer(make_client, wait_run, project_dir):
    client, model, cid, run_id, gate = at_work(
        make_client, wait_run, project_dir, lead=[text("still at work"), text("read the report")]
    )
    posted = client.post(
        f"/api/conversations/{cid}/messages", json={"content": "how is it going?"}, headers=ORIGIN
    ).json()
    snap = wait_run(client, cid, posted["run"]["id"], LONG)
    yours = next(r for r in snap["runs"] if r["id"] == posted["run"]["id"])
    assert (yours["status"], yours["by_user"], yours["woken"]) == ("completed", True, False)
    assert row(snap)["status"] == "running" and statuses(snap)[LEAD] in ("running", "waiting")
    gate.release()
    woken = woken_one(client, cid, seconds=LONG)
    assert woken.woken_by == run_id  # (the report's own chain: not your message's answer)
    gone(client, run_id)


def test_stopping_the_answer_leaves_the_recipe_running(make_client, wait_run, project_dir):
    hold, gate = Gate(), Gate()
    client, _model = make_client(
        {
            "Lead": [opens_lead(), hold.step(text("never said")), text("read the report")],
            LEAD: [spawn("Coder", "build a.py", "c1"), text("built: at its end")],
            "Coder": [step(write("a.py", "a\n")), gate.step(text("built"))],
        }
    )
    web = teams_of(client)["Web app"]
    cid, run_id = on_its_branch(client, project_dir, (web, one_step(client, "Just build", "Coder")))
    gate.wait_partial()
    hold.wait_partial()
    assert client.post(f"/api/runs/{run_id}/cancel", headers=ORIGIN).status_code == 202
    snap = wait_run(client, cid, run_id, LONG)
    assert snap["runs"][0]["status"] == "cancelled"
    hold.release()
    assert row(snap)["status"] == "running" and statuses(snap)[LEAD] in ("running", "waiting")
    gate.release()
    snap = until(client, cid, lambda s: row(s)["status"] == "done", timeout=LONG)
    gone(client, run_id)
    assert set(cards(client, run_id)) == {LEAD}


def test_stopping_the_lead_stops_the_recipe_and_keeps_its_branch(
    make_client, wait_run, project_dir
):
    # (The lead's own Stop - the API's, as the Orchestrator's stop_agent stops it.)
    client, _model, cid, run_id, gate = at_work(make_client, wait_run, project_dir)
    lead = agent(client, LEAD)  # (its Coder has written a.py in its worktree, and thinks on)
    assert client.post(f"/api/agents/{lead.id}/stop", headers=ORIGIN).status_code == 204
    snap = until(client, cid, lambda s: row(s)["status"] != "running", timeout=LONG)
    assert (row(snap)["status"], row(snap)["why"].split(";")[0]) == ("stopped", "Stopped by you")
    gone(client, run_id)
    gate.release()
    stopped_on_its_card(client, project_dir, run_id)
    assert not woken_runs(client, cid)  # (you stopped it: no answer woke for it)


def test_stop_everything_stops_a_living_recipe_by_your_word_and_wakes_nothing(
    make_client, wait_run, project_dir
):
    client, _model, cid, run_id, gate = at_work(make_client, wait_run, project_dir)
    assert client.post("/api/hold", headers=ORIGIN).status_code == 200
    snap = until(client, cid, lambda s: row(s)["status"] != "running", timeout=LONG)
    assert (row(snap)["status"], row(snap)["why"].split(";")[0]) == ("stopped", "Stopped by you")
    gone(client, run_id)
    assert client.post("/api/hold/resume", headers=ORIGIN).status_code == 200
    gate.release()
    stopped_on_its_card(client, project_dir, run_id)
    snap = client.get(f"/api/conversations/{cid}").json()
    assert statuses(snap)[LEAD] == "cancelled", statuses(snap)  # (G33: Stopped, never Failed)
    assert (card_of(client, run_id).branch or {}).get("by_user") is True  # (G38: yours)
    time.sleep(scaled(0.5))  # (a wake held by the hold would start at Resume)
    assert not woken_runs(client, cid)


def test_the_teams_stop_stops_a_recipe_whose_lead_outlived_the_answer(
    make_client, wait_run, project_dir
):
    # (The page's Stop on a recipe: its team's. Its lead stops at its next step, its branch kept.)
    client, model, cid, run_id, gate = at_work(
        make_client, wait_run, project_dir, lead=[text("read the report")]
    )
    team = teams_of(client)["Web app"]["id"]
    stopped = client.post(f"/api/conversations/{cid}/teams/{team}/stop", headers=ORIGIN)
    assert stopped.status_code == 200, stopped.text
    gate.release()
    snap = until(client, cid, lambda s: statuses(s)[LEAD] not in ("running", "waiting"), LONG)
    assert (row(snap)["status"], row(snap)["why"]) == ("stopped", "Stopped by you"), row(snap)
    gone(client, run_id)
    stopped_on_its_card(client, project_dir, run_id)
    # As the user's Stop on the lead itself: no answer wakes, and the Orchestrator's next answer
    # reads KOLONİ's word on record.
    from app.agent.words import USER_STOPPED

    assert not woken_runs(client, cid) and len(model.calls_of["Lead"]) == 2
    with client.app.state.session_factory() as session:
        words = [one.content for one in session.query(Message).filter(Message.role == "agent")]
    assert USER_STOPPED.format(name=LEAD) in words, words


def test_after_the_teams_stop_its_work_says_you_stopped_it_and_its_agents_read_stopped(
    make_client, wait_run, project_dir
):
    # G38 (live, F636): after the user stopped the team, the stopped branch's facts said only
    # "tests: not run" - the Orchestrator took the half-done branch in in the same answer. The facts
    # say the user stopped it (a fact, no lock: the clause is as it was). G33: the agents the team's
    # Stop ended read Stopped ("cancelled"), as the user's Stop on one agent leaves them - not Failed.
    from app.agent.waiting import BY_USER_FACT

    gate = Gate()
    client, model = make_client(
        {
            "Lead": [opens_lead(), text("the team is at work"), text("what waits?")],
            LEAD: [spawn("Coder", "build a.py", "c1"), text("built: at its end")],
            # (its write as its gate opens, then its next step - halted by the team's Stop)
            "Coder": [
                step(write("a.py", "a\n")),
                gate.step(step(write("b.py", "b\n", "w2"))),
                text("x"),
            ],
        }
    )
    web = teams_of(client)["Web app"]
    cid, run_id = on_its_branch(client, project_dir, (web, one_step(client, "Just build", "Coder")))
    gate.wait_partial()
    wait_run(client, cid, run_id, LONG)
    until_true(lambda: run_id in client.app.state.runner._answer_over)
    stopped = client.post(f"/api/conversations/{cid}/teams/{web['id']}/stop", headers=ORIGIN)
    assert stopped.status_code == 200, stopped.text
    gate.release()
    snap = until(client, cid, lambda s: statuses(s)[LEAD] not in ("running", "waiting"), LONG)
    gone(client, run_id)
    snap = client.get(f"/api/conversations/{cid}").json()
    # (the Coder, halted at its next step; its lead with it)
    assert (statuses(snap)[LEAD], statuses(snap)["Coder"]) == ("cancelled",) * 2, statuses(snap)
    card = card_of(client, run_id)
    assert (card.branch or {}).get("by_user") is True and card.check is None, card.branch
    # The next answer's list of work that waits says it.
    posted = client.post(
        f"/api/conversations/{cid}/messages", json={"content": "what is left?"}, headers=ORIGIN
    ).json()
    wait_run(client, cid, posted["run"]["id"], LONG)
    seen = "\n".join(str(one["content"]) for one in model.calls_of["Lead"][-1])
    assert f"; {BY_USER_FACT}." in seen, seen[-2000:]


def stopped_on_its_card(client, project_dir, run_id):
    """The lead's branch on its card, nothing of it in the project."""
    card = card_of(client, run_id)
    assert (card.status, (card.branch or {}).get("name", "")[:20]) == (
        "interrupted",
        "koloni/web-app-lead-",
    ), (card.status, card.branch, card.kept_in, card.taken, card.files)
    assert git(project_dir, "show", f"{card.branch['name']}:a.py") == "a"
    assert not (project_dir / "a.py").exists()


def asks_me(client, name, role):
    return made(
        client,
        name,
        graph(
            [part("do", "Build it", {"role": role}, ask_me=True)],
            [("start", "do"), ("do", "end")],
        ),
    )


def test_an_ask_me_step_holds_only_the_lead(make_client, wait_run, project_dir):
    # The drawn Ask me card waits for the user with the Orchestrator's answer over: it holds the
    # lead's call alone; the user's Looks good lets the lead go on to its end.
    client, _model, cid, run_id, gate = at_work(
        make_client, wait_run, project_dir, lead=[text("read the report")], recipe=asks_me
    )
    gate.release()
    snap = until(client, cid, lambda s: any(q["status"] == "pending" for q in s["questions"]))
    (asked,) = [q for q in snap["questions"] if q["status"] == "pending"]
    assert snap["runs"][0]["status"] == "completed" and len(snap["runs"]) == 1, snap["runs"]
    assert statuses(snap)[LEAD] in ("running", "waiting"), statuses(snap)
    answered = client.post(
        f"/api/questions/{asked['id']}/answer", json={"answer": asked["options"][0]}, headers=ORIGIN
    )
    assert answered.status_code == 200, answered.text
    until(client, cid, lambda s: row(s)["status"] == "done", timeout=LONG)
    woken_one(client, cid, seconds=LONG)
    gone(client, run_id)


def test_a_restart_mid_recipe_keeps_the_branch_card_from_its_ref(settings_env, project_dir):
    from app.config import load_settings
    from app.main import create_app
    from tests.fakes import ScriptedModel
    from tests.keyed import TestClient

    gate = Gate()
    model = ScriptedModel(
        {
            "Lead": [opens_lead(), text("the team is at work")],
            LEAD: [spawn("Coder", "build a.py", "c1"), text("never")],
            "Coder": [step(write("a.py", "a\n")), gate.step(text("never"))],
        }
    )
    client = TestClient(
        create_app(load_settings(settings_env), model=model), base_url="http://127.0.0.1:8790"
    )
    client.__enter__()
    try:
        web = teams_of(client)["Web app"]
        cid, run_id = on_its_branch(
            client, project_dir, (web, one_step(client, "Just build", "Coder"))
        )
        gate.wait_partial()
        until(client, cid, lambda s: s["runs"][0]["status"] == "completed", timeout=LONG)
    finally:
        client.__exit__(None, None, None)
        gate.release()
    again = ScriptedModel({"Lead": [text("never")]})
    client = TestClient(
        create_app(load_settings(settings_env), model=again), base_url="http://127.0.0.1:8790"
    )
    client.__enter__()
    try:
        snap = client.get(f"/api/conversations/{cid}").json()
        assert row(snap)["status"] == "interrupted", row(snap)
        card = cards(client, run_id)[LEAD]
        assert card.branch["name"].startswith("koloni/web-app-lead-"), card.branch
        assert git(project_dir, "show", f"{card.branch['name']}:a.py") == "a"
        time.sleep(scaled(0.5))
        assert [r["woken"] for r in client.get(f"/api/conversations/{cid}").json()["runs"]] == [
            False
        ]
    finally:
        client.__exit__(None, None, None)


def test_a_woken_answer_after_a_recipe_is_no_users_word_for_a_push(
    make_client, wait_run, project_dir, monkeypatch
):
    # The woken answer is no turn of the user's: a push in it may rest only on the words of the
    # message that started its chain - through that head's start of the repository, kept while its
    # lead worked (`_chain_git`) - never on the lead's report; with that start gone, on none.
    from app import judge
    from app.agent.ctx import Ctx
    from app.agent.judge_mixin import DAY_NOT_MEASURED, DAY_NOT_YOURS, PUSH_NOT_ASKED

    monkeypatch.setattr(judge, "DAY_MEASURED", frozenset({("claude_cli", "haiku")}))
    client, _model, cid, run_id, gate = at_work(make_client, wait_run, project_dir)
    runner = client.app.state.runner
    assert run_id in runner._chain_git  # (kept as the answer ended with its lead at work)
    gate.release()
    woken = woken_one(client, cid, seconds=LONG)
    lead = Ctx(
        run_id=woken.id, cid=cid, root=".", agent_id="x", role="Orchestrator", tools=(), depth=0
    )
    with client.app.state.session_factory() as session:
        assert not session.get_one(Run, woken.id).by_user
        assert runner._push_turn(session, lead) == run_id  # (the head's, by its kept start)
    left = asyncio.run(runner._push_leave(lead, {}))
    # (here the chat's judge is no model measured for the question: asked of none)
    assert left == (None, PUSH_NOT_ASKED.format(why=DAY_NOT_MEASURED), ""), left
    runner._chain_git.pop(run_id)
    with client.app.state.session_factory() as session:
        assert runner._push_turn(session, lead) is None
    left = asyncio.run(runner._push_leave(lead, {}))
    assert left == (None, PUSH_NOT_ASKED.format(why=DAY_NOT_YOURS), ""), left
    gone(client, run_id)


# --- a lead KOLONİ stopped while a helper of its line is still at work (B-415's way, now living) ---


class SessionLead(ScriptedModel):
    """A recipe's lead as a CLI session, whose spawns are not waited for: it opens a Coder, waits
    for its first file in its worktree, opens `then` (its card waiting for the user), and KOLONİ
    stops its session - as `test_b415.StoppedAtWork`, opened by an Orchestrator that went on."""

    session = True

    def __init__(self, project_dir, then=None, stops=True):
        super().__init__([])
        self.project_dir, self.then, self.stops = project_dir, then, stops

    async def run_session(self, model_id, messages, tools, call_tool, on_text, *args, **more):
        await on_text("Opening the Coder.")
        await call_tool("spawn_agent", '{"role": "Coder", "task": "build a.py"}')
        while not list((self.project_dir / ".koloni").rglob("a.py")):
            await asyncio.sleep(0.01)
        if self.then:
            await call_tool("spawn_agent", json.dumps({"role": self.then, "task": "test a.py"}))
        while not self.stops:  # (it thinks on, till it is stopped)
            await asyncio.sleep(0.01)
        raise OwnStop(STOPPED)


@contextlib.contextmanager
def session_lead(
    settings_env, project_dir, recipe=one_step, then=None, approval="never", stops=True
):
    """A chat of Web app (`recipe`), its lead a SessionLead: (client, model, cid, run_id, the
    Coder's gate, after its first file)."""
    gate = Gate()
    model = ScriptedModel(
        {
            "Lead": [opens_lead(), text("the team is at work"), text("read the reports")],
            "Coder": [step(write("a.py", "a\n")), gate.step(text("built"))],
        }
    )
    lead = SessionLead(project_dir, then, stops)
    app = create_app(load_settings(settings_env), model=model, clients={"Session": lead})
    ready(project_dir)
    try:
        with TestClient(app, base_url="http://127.0.0.1:8790") as client:
            client.headers["Origin"] = OWN["Origin"]
            session = client.post("/api/providers", json={"name": "Session", "kind": "claude_cli"})
            web = teams_of(client)["Web app"]
            client.patch(
                f"/api/roles/{web['lead']['id']}", json={"provider_id": session.json()["id"]}
            )
            drawn = recipe(client, "Just build", "Coder")
            cid, run_id = begin(
                client,
                project_dir,
                mode="full_auto",
                spawn_approval=approval,
                teams_mode="manual",
                teams=[{"team_id": web["id"], "recipe_id": drawn["id"]}],
            )
            yield client, model, cid, run_id, gate
    finally:
        gate.release()


def lead_failed(client, cid):
    return until(client, cid, lambda s: statuses(s).get(LEAD) == "failed", timeout=LONG)


def test_a_lead_stopped_while_its_coder_works_wakes_an_answer_with_its_cards_facts(
    settings_env, project_dir
):
    # (i) The Coder's end puts the lead's branch on its card; only then does the lead's report
    # wake an answer - which is told the card's facts, by its handle.
    with session_lead(settings_env, project_dir) as (client, model, cid, run_id, gate):
        gate.wait_partial()
        snap = lead_failed(client, cid)
        assert row(snap)["status"] == "running" and not woken_runs(client, cid), row(snap)
        gate.release()
        woken_one(client, cid, seconds=LONG)
        first = told(model)
        assert handle_of(client, run_id) in first, first[-1500:]
        card = card_of(client, run_id)
        assert git(project_dir, "show", f"{card.branch['name']}:a.py") == "a"
        assert row(client.get(f"/api/conversations/{cid}").json())["status"] == "done"
        gone(client, run_id)


def asks_first(client, name, role):
    return made(
        client,
        name,
        graph(
            [part("do", name, {"role": role})],
            [("start", "do"), ("do", "end")],
            ends=({"id": "end", "then": "in"},),
        ),
    )


def test_a_helper_declined_after_its_lead_failed_leaves_the_branch_on_its_card(
    settings_env, project_dir
):
    # (iii) The lead opened a Tester whose card waits, and failed; the user declines it: the
    # Tester never reaches `_take_in`, so the lead's own end puts its worktree on its card.
    with session_lead(settings_env, project_dir, then="Tester", approval="always") as (
        client,
        model,
        cid,
        run_id,
        gate,
    ):
        gate.release()  # (the Coder writes a.py and ends; its lead then opens the Tester)
        for name in (LEAD, "Coder"):
            snap = until(
                client,
                cid,
                lambda s, name=name: any(
                    a["name"] == name and a["status"] in ASKED for a in s["agents"]
                ),
                timeout=LONG,
            )
            (one,) = [a for a in snap["agents"] if a["name"] == name]
            assert client.post(f"/api/agents/{one['id']}/approve").status_code == 200
        snap = until(
            client,
            cid,
            lambda s: any(a["name"] == "Tester" and a["status"] in ASKED for a in s["agents"]),
            timeout=LONG,
        )
        (tester,) = [a for a in snap["agents"] if a["name"] == "Tester"]
        lead_failed(client, cid)
        assert client.post(f"/api/agents/{tester['id']}/reject").status_code == 200
        woken_one(client, cid, seconds=LONG)
        card = card_of(client, run_id)
        assert git(project_dir, "show", f"{card.branch['name']}:a.py") == "a"
        first = told(model)
        assert handle_of(client, run_id) in first, first[-1500:]
        gone(client, run_id)


def test_the_heads_secrets_stay_while_its_lead_works_and_reach_the_woken_answer(
    make_client, wait_run, project_dir
):
    # The answer's end lets nothing of its secrets go while its lead lives: its card counts them
    # (the user's then), and the answer its report wakes masks them as the head did.
    from tests.test_wake_scenarios import SECRET

    hold, last, gate = Gate(), Gate(), Gate()
    client, _model = make_client(
        {
            "Lead": [opens_lead(), hold.step(text("at work")), last.step(text("read"))],
            LEAD: [spawn("Coder", "build a.py", "c1"), text("built: at its end")],
            "Coder": [step(write("a.py", "a\n")), gate.step(text("built"))],
        }
    )
    web = teams_of(client)["Web app"]
    cid, run_id = on_its_branch(client, project_dir, (web, one_step(client, "Just build", "Coder")))
    hold.wait_partial()
    runner = client.app.state.runner
    runner._secrets_given.setdefault(run_id, {})["DEPLOY_KEY"] = SECRET  # (as a card gives it)
    hold.release()
    wait_run(client, cid, run_id, LONG)
    until_true(lambda: run_id in runner._answer_over)
    assert SECRET in runner.given_spellings(run_id)  # (kept: its lead still works)
    gate.release()
    last.wait_partial()
    woken = woken_one(client, cid, seconds=LONG, over=False)
    assert SECRET in runner.given_spellings(woken.id)
    assert (card_of(client, run_id).branch or {}).get("secrets", 0) >= 1
    last.release()
    gone(client, run_id)


def test_stop_everything_stops_a_cli_leads_helper_with_it(settings_env, project_dir):
    # The lead's CLI did not wait for its Coder: Stop everything stops the lead, and the Coder
    # below it stops with it - not left at work with nobody above it.
    with session_lead(settings_env, project_dir, stops=False) as (client, model, cid, run_id, gate):
        gate.wait_partial()
        assert client.post("/api/hold", headers=ORIGIN).status_code == 200
        snap = until(
            client,
            cid,
            lambda s: statuses(s)["Coder"] not in ("running", "waiting", "queued"),
            timeout=LONG,
        )
        assert statuses(snap)["Coder"] == "cancelled", statuses(snap)
        assert client.post("/api/hold/resume", headers=ORIGIN).status_code == 200
        gone(client, run_id)


def test_the_teams_stop_finds_its_recipe_beside_an_earlier_answers_lead(
    make_client, wait_run, project_dir
):
    # Web app's lead outlives the first answer; the second message opens Docs' lead: Docs' Stop
    # stops Docs' row, whichever answer's agents the chat holds first, and Web app runs on.
    web_at, docs_at = Gate(), Gate()
    docs = step(call("spawn_agent", {"role": "Docs lead", "task": "the words", "background": None}))
    client, model = make_client(
        {
            "Lead": [opens_lead(), text("web"), text("only web")],
            LEAD: [spawn("Coder", "build a.py", "c1"), text("web done")],
            "Docs lead": [spawn("Docs writer", "write b.md", "d1"), text("docs done")],
            "Coder": [step(write("a.py", "a\n")), web_at.step(text("built"))],
            "Docs writer": [step(write("b.md", "b\n", id="w2")), docs_at.step(text("written"))],
        }
    )
    teams = teams_of(client)
    rows = [
        (teams["Web app"], one_step(client, "Just build", "Coder")),
        (teams["Docs"], one_step(client, "Just write", "Docs writer")),
    ]
    cid, run_id = on_its_branch(client, project_dir, *rows)
    web_at.wait_partial()
    wait_run(client, cid, run_id, LONG)
    # (The second message's answer opens Docs' lead; later answers - woken ones - only read.)
    model.by_agent["Lead"][:] = [docs, *(text(said) for said in ("docs", "a", "b", "c", "d"))]
    posted = client.post(
        f"/api/conversations/{cid}/messages", json={"content": "the docs too"}, headers=ORIGIN
    ).json()
    docs_at.wait_partial()
    wait_run(client, cid, posted["run"]["id"], LONG)
    stopped = client.post(
        f"/api/conversations/{cid}/teams/{teams['Docs']['id']}/stop", headers=ORIGIN
    )
    assert stopped.status_code == 200, stopped.text
    snap = client.get(f"/api/conversations/{cid}").json()
    by_team = {one["state"]["team"]: one["state"] for one in snap["conversation"]["teams"]}
    assert by_team["Docs"]["status"] == "stopped" and by_team["Web app"]["status"] == "running"
    docs_at.release()
    web_at.release()
    until(client, cid, lambda s: row(s)["status"] == "done", timeout=LONG)
    gone(client, run_id)


def test_a_candidate_left_at_a_leads_end_is_its_own_lead_s(client):
    # (`_end_runs` at a lead's end keeps the copies of its own candidates whose pick never came -
    # not those of another lead that still outlives the answer.)
    from app.agent.ctx import Ctx

    runner = client.app.state.runner
    one = {"run_id": "r", "cid": "c", "root": ".", "tools": ()}
    made = {
        "o": Ctx(agent_id="o", role="Orchestrator", depth=0, **one),
        "l1": Ctx(agent_id="l1", role="Lead", depth=1, parent_id="o", **one),
        "l2": Ctx(agent_id="l2", role="Lead", depth=1, parent_id="o", **one),
        "a": Ctx(agent_id="a", role="Coder", depth=2, parent_id="l1", **one),
        "b": Ctx(agent_id="b", role="Coder", depth=2, parent_id="l2", **one),
    }
    runner._ctxs.update(made)
    runner._living["r"] = {"l2"}
    try:
        assert runner._left_at_end("a", "r", "l1")
        assert not runner._left_at_end("b", "r", "l1")  # (another lead's)
        assert not runner._left_at_end("b", "r", None)  # (its lead lives on)
        assert not runner._left_at_end("a", "other", "l1")
    finally:
        runner._living.pop("r", None)
        for name in made:
            runner._ctxs.pop(name, None)


@pytest.mark.parametrize("how", ["stop everything", "its limit", "your stop"])
def test_a_helper_left_at_work_by_a_failed_lead_still_stops_with_the_chain(
    settings_env, project_dir, how
):
    # The lead's CLI failed with its Coder at work: Stop everything, the turn's own limit (its
    # canary too: `_over_budget`) and your own Stop on the Coder - no lead or answer is left to
    # stop it through - reach that Coder; its work goes on the lead's card, and nothing wakes.
    with session_lead(settings_env, project_dir) as (client, model, cid, run_id, gate):
        gate.wait_partial()
        lead_failed(client, cid)
        coder = agent(client, "Coder")
        if how == "stop everything":
            assert client.post("/api/hold", headers=ORIGIN).status_code == 200
        elif how == "its limit":
            client.portal.call(client.app.state.runner._over_budget, run_id, "over its limit")
        else:
            stopped = client.post(f"/api/agents/{coder.id}/stop", headers=ORIGIN)
            assert stopped.status_code == 204, stopped.text
        snap = until(
            client,
            cid,
            lambda s: statuses(s)["Coder"] not in ("running", "waiting", "queued"),
            timeout=LONG,
        )
        assert statuses(snap)["Coder"] in ("cancelled", "failed"), statuses(snap)
        if how == "stop everything":
            assert client.post("/api/hold/resume", headers=ORIGIN).status_code == 200
        runner = client.app.state.runner
        snap = until(
            client,
            cid,
            lambda s: (
                run_id not in runner._living
                or any(q["status"] == "pending" for q in s["questions"])
            ),
            timeout=LONG,
        )
        if pending := [q for q in snap["questions"] if q["status"] == "pending"]:
            # (A step KOLONİ stopped failed: its card asks the user, the lead being gone - it holds
            # the Coder's call alone, and the lead's report waits for the answer.)
            assert not woken_runs(client, cid)
            answered = client.post(
                f"/api/questions/{pending[0]['id']}/answer", json={"answer": "Stop"}, headers=ORIGIN
            )
            assert answered.status_code == 200, answered.text
        gone(client, run_id)
        card = card_of(client, run_id)
        assert git(project_dir, "show", f"{card.branch['name']}:a.py") == "a"
        if how == "its limit":
            assert not woken_runs(client, cid)  # (the turn its limit stopped wakes nothing)


def test_opening_a_lead_again_while_it_runs_is_refused_and_its_recipe_goes_on(
    make_client, wait_run, project_dir
):
    # A row holds one run: the second answer is told the lead still works, its spawn of it is
    # refused saying how to reach it, and the first lead's drawn Ask me card is still asked.
    from app.agent.chat_rows_mixin import LEAD_AT_WORK

    client, model, cid, run_id, gate = at_work(
        make_client, wait_run, project_dir, lead=[], recipe=asks_me
    )
    model.by_agent["Lead"][:] = [opens_lead("l2"), *(text(said) for said in ("no", "a", "b"))]
    seen = len(model.calls)
    posted = client.post(
        f"/api/conversations/{cid}/messages", json={"content": "and b.py too"}, headers=ORIGIN
    ).json()
    snap = wait_run(client, cid, posted["run"]["id"], LONG)
    said = LEAD_AT_WORK.format(lead=LEAD, recipe="Just build")
    (again,) = [t for t in snap["tool_calls"] if t["provider_call_id"] == "l2"]
    assert said in again["result"], again["result"]
    offered = json.dumps(model.tool_args[seen], ensure_ascii=False)  # (spawn_agent says so)
    assert said in offered and f"open {LEAD} with" not in offered, offered[:2000]
    assert [a["name"] for a in snap["agents"]].count(LEAD) == 1
    gate.release()
    snap = until(client, cid, lambda s: any(q["status"] == "pending" for q in s["questions"]))
    assert row(snap)["run_id"] == run_id and row(snap)["status"] == "running", row(snap)
    (asked,) = [q for q in snap["questions"] if q["status"] == "pending"]
    answered = client.post(
        f"/api/questions/{asked['id']}/answer", json={"answer": asked["options"][0]}, headers=ORIGIN
    )
    assert answered.status_code == 200, answered.text
    until(client, cid, lambda s: row(s)["status"] == "done", timeout=LONG)
    gone(client, run_id)


def test_once_the_first_run_is_over_the_lead_opens_again(make_client, wait_run, project_dir):
    client, model, cid, run_id, gate = at_work(make_client, wait_run, project_dir)
    gate.release()
    until(client, cid, lambda s: row(s)["status"] == "done", timeout=LONG)
    gone(client, run_id)
    woken_one(client, cid, seconds=LONG)
    model.by_agent["Lead"][:] = [opens_lead("l2"), text("again"), text("read")]
    model.by_agent[LEAD][:] = [text("nothing more to build")]
    posted = client.post(
        f"/api/conversations/{cid}/messages", json={"content": "once more"}, headers=ORIGIN
    ).json()
    snap = wait_run(client, cid, posted["run"]["id"], LONG)
    (again,) = [t for t in snap["tool_calls"] if t["provider_call_id"] == "l2"]
    assert again["status"] == "succeeded" and "still runs" not in again["result"], again["result"]
    assert row(snap)["run_id"] == posted["run"]["id"], row(snap)
