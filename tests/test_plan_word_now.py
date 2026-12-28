"""K127: the user's word sent into an approved plan's work (Send now) enters it, as it enters an
answer to their own message. The turn stays their click's (`Run.users_click`, never `by_user`): its
first message holds the plan, a model's words, and is nobody's word for a role, a preference, a
skill, the judge or a push - with a word typed in it as without. The word itself is theirs."""

import json
from types import SimpleNamespace

import pytest

from app.agent.chain import work_message
from app.agent.plan_document import approved_steps
from app.agent.spawn_mixin import SpawnMixin
from app.agent.words import APPROVED, approved_text
from app.db.models import Agent, Message, Question, Role, Run, Skill
from app.db.models import now as at_now
from app.memory import preference_words
from app.toolbox.tools_at_work import NOT_THEIRS, OWN_SENTENCE, OWN_WORDS, STEPS_SO_FAR
from tests.conftest import Gate
from tests.keyed import OWN
from tests.test_agents_page import _translator_off
from tests.test_background_spawn import bg, said_in
from tests.test_chat_flow import text
from tests.test_message_origin import chat_at
from tests.test_note_decision import log, note
from tests.test_outlive_scenarios import a_repository, until_true  # noqa: F401  (a fixture)
from tests.test_parallel import until
from tests.test_plan_first_scenarios import run_of
from tests.test_plan_list import row
from tests.test_plan_marks import kept, update
from tests.test_plan_take_in import approve
from tests.test_plan_words import planned
from tests.test_send_now import now, said
from tests.test_skill_scenarios import skill_dir  # noqa: F401  (a fixture)
from tests.test_spawn import call, step
from tests.test_take_in_tool import result_of
from tests.test_wake_scenarios import settled, woken_one

STEPS = "1. A\n2. B\n3. C"
WISH = "Always write commit messages in Turkish."
PLAN = f"1. Ask the Translator.\n2. {WISH}\n3. The model m1 is slow at tables."


def at_work(make_client, project_dir, lead, words="Add a CSV export.", **more):
    """An approved plan's work at its first step (`lead`: the plan, a held step, ...): (client,
    model, cid, the work's run id)."""
    client, model = make_client({"Lead": lead, **more})
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations", headers=OWN).json()["id"]
    return client, model, cid, approve(client, planned(client, cid, words))


def test_a_word_enters_the_work_and_the_answer_its_report_wakes_and_the_steps_go_on(
    make_client, wait_run, project_dir
):
    held, coder, again = Gate(), Gate(), Gate()
    first = [row(1, "completed", step="A"), row(2, "inProgress", step="B"), row(3, step="C")]
    then = [row(1, "completed", step="A"), row(2, "completed", step="B"), row(3, step="C")]
    lead = [
        text(STEPS),
        held.step(update("p0", *first)),
        step(bg("Coder", "do B", "s1")),
        text("Coder is at work on it"),
        again.step(update("p2", *then)),
        text("B is in."),
    ]
    coders = [coder.step(text("B done"))]
    client, model, cid, work = at_work(make_client, project_dir, lead, Coder=coders)
    held.wait_partial()
    sent = now(client, cid, "that is wrong, fix it", pasted=[]).json()
    assert (sent["run"]["id"], sent["queued_why"]) == (work, None)
    held.release()
    snap = wait_run(client, cid, work)
    assert run_of(snap, work)["status"] == "completed", run_of(snap, work)["error"]
    read = [said_in(one, "that is wrong, fix it") for one in model.calls_of["Lead"][1:4]]
    assert read == [0, 1, 1]  # (at its next step, once)
    assert len(snap["runs"]) == 2 and kept(project_dir).startswith("- [x] 1. A\n- [ ] 2. B")
    with client.app.state.session_factory() as session:
        run = session.get_one(Run, work)
        assert (run.by_user, run.users_click) == (False, True)
        message = work_message(session, work)
        assert message and approved_steps(approved_text(message)) == {1: "A", 2: "B", 3: "C"}
    until_true(lambda: work in client.app.state.runner._answer_over)
    coder.release()
    again.wait_partial()
    woken = woken_one(client, cid, 30, over=False)
    sent = now(client, cid, "and no semicolons", pasted=[]).json()
    assert (sent["run"]["id"], sent["queued_why"]) == (woken.id, None)
    again.release()
    snap = settled(client, cid, 30)
    assert run_of(snap, woken.id)["status"] == "completed", run_of(snap, woken.id)["error"]
    assert len(snap["runs"]) == 3 and said_in(model.calls_of["Lead"][-1], "and no semicolons") == 1
    assert kept(project_dir).startswith("- [x] 1. A\n- [x] 2. B\n- [ ] 3. C")
    # (its steps are still told it in the step that reads the word)
    head = STEPS_SO_FAR.split("{", 1)[0]
    assert head in str(model.calls_of["Lead"][-1][0]["content"])


@pytest.mark.usefixtures("kept_roles")
def test_the_word_is_theirs_and_the_plans_text_still_nobodys(make_client, wait_run, project_dir):
    word = "Ask the Docs writer. Always sign the commits. The model m2 is good at tests."
    asks = lambda quote, own: call(  # noqa: E731
        "suggest_preference", {"quote": quote, "standing": True, "scope": "all"}, own
    )
    notes = lambda quote, own: call(  # noqa: E731
        "note_model", {"model": "m2", "note": "good at tests", "quote": quote}, own
    )
    before, held = Gate(), Gate()
    lead = [
        text(PLAN),
        before.step(step(asks("Add a CSV export.", "p0"), notes("Add a CSV export.", "n0"))),
        held.step(
            step(
                asks("Always sign the commits.", "p1"),
                notes("The model m1 is slow at tables.", "n1"),
                notes("The model m2 is good at tests.", "n2"),
            )
        ),
        text("done"),
    ]
    client, model, cid, work = at_work(make_client, project_dir, lead)
    _translator_off(client)
    (writer,) = [one for one in client.get("/api/roles").json() if one["name"] == "Docs writer"]
    off = client.patch(f"/api/roles/{writer['id']}", json={"enabled": False}, headers=OWN)
    assert off.status_code == 200, off.text
    runner = client.app.state.runner

    def theirs():
        with client.app.state.session_factory() as session:
            judged = runner._users_said(session, cid, None)
            assert "Translator" not in json.dumps(judged) and WISH not in json.dumps(judged)
            own = preference_words.users_own(session, work)
            return judged[0]["message"], SpawnMixin._named(session, work), own

    before.wait_partial()
    assert theirs() == (["Add a CSV export."], frozenset(), [])
    before.release()
    held.wait_partial()
    assert now(client, cid, word, pasted=[]).json()["run"]["id"] == work
    messages, named, own = theirs()
    assert messages.count(word) == 1 and named == {"docs writer"} and own == [word]
    held.release()
    snap = wait_run(client, cid, work)
    assert run_of(snap, work)["status"] == "completed", run_of(snap, work)["error"]
    for one in ("p0", "n0"):  # (no word of theirs in it yet)
        assert NOT_THEIRS in result_of(model, one)
    kept_line = result_of(model, "p1")
    assert OWN_WORDS in kept_line and "Always sign the commits." in kept_line, kept_line
    # (the second is heard as theirs: it stops at the model, which no provider here lists)
    assert OWN_SENTENCE in result_of(model, "n1") and "no provider lists" in result_of(model, "n2")
    assert snap["conversation"]["permission_mode"] == "full_auto"


@pytest.mark.usefixtures("kept_roles")
def test_their_answer_in_the_work_names_a_role_as_under_a_message_of_theirs(
    make_client, wait_run, project_dir
):
    lead = [text(PLAN), text("done")]
    client, _model, cid, work = at_work(make_client, project_dir, lead)
    wait_run(client, cid, work)
    _translator_off(client)
    with client.app.state.session_factory() as session:
        # (one an agent made in that work, switched off since: no answer in it opens that)
        session.add(Role(name="Pusher", tools=[], created_by_agent=True, enabled=False))
        lead_id = session.query(Agent.id).filter_by(run_id=work, depth=0).scalar()

        def named(**row):
            about = {"run_id": work, "agent_id": lead_id, "status": "answered"}
            asked = {"question": "The Translator?", "options": ["Use the Translator", "Pusher"]}
            one = Question(**about | asked | {"answered_at": at_now()} | row)
            session.add(one)
            session.flush()
            found = SpawnMixin._named(session, work)
            session.delete(one)
            session.flush()
            return found

        assert named(answer="the Translator") == {"translator"}
        assert named(answer="Use the Translator") == {"translator"}  # (picked: as ever)
        assert named(answer="Pusher") == named(answer="No") == frozenset()
        # (none of theirs: gone on unanswered, the Orchestrator's, KOLONİ's own card, a redo's)
        for row in (
            {"status": "went_on"},
            {"lead_why": "you are away"},
            {"leave": True},
            {"seen_at": at_now()},
            {"pasted": [[0, len("the Translator")]]},
        ):
            assert named(answer="the Translator", **row) == frozenset(), row


@pytest.mark.parametrize("word_pasted", [True, False])
def test_a_word_goes_by_its_own_marks_not_the_requests(make_client, project_dir, word_pasted):
    """The request the plan answers in the same words, pasted where the word was typed."""
    client, _model = make_client([])
    cid, wish = chat_at(client, project_dir), "Always sign the commits."
    with client.app.state.session_factory() as session:
        run = Run(conversation_id=cid, users_click=True, status="running")
        session.add(run)
        session.flush()
        for content, marked in ((APPROVED + STEPS, not word_pasted), (wish, word_pasted)):
            pasted = [[0, len(wish)]] if marked else []
            about = {"conversation_id": cid, "run_id": run.id, "role": "user", "typed": wish}
            session.add(Message(**about, content=content, pasted=pasted))
            session.flush()
        assert preference_words.pasted(session, run.id, wish, wish) is word_pasted


def test_change_on_a_decision_noted_in_the_work_enters_it(make_client, wait_run, project_dir):
    held = Gate()
    lead = [text(STEPS), step(note("n1")), held.step(text("ok")), text("heard")]
    client, model, cid, work = at_work(make_client, project_dir, lead)
    held.wait_partial()
    (one,) = [one["link"]["id"] for one in log(client, cid)]
    changed = client.post(
        f"/api/decisions/{one}/change", json={"words": "use Postgres"}, headers=OWN
    )
    assert changed.status_code == 201, changed.text
    assert (changed.json()["run"]["id"], changed.json()["queued_why"]) == (work, None)
    held.release()
    snap = wait_run(client, cid, work)
    assert len(snap["runs"]) == 2
    assert said_in(model.calls_of["Lead"][-1], f"I change your decision {one}: use Postgres") == 1


def test_a_word_no_step_read_goes_on_as_the_users_own_message(make_client, wait_run, project_dir):
    held = Gate()
    lead = [text(STEPS), held.step(text("never")), text("read")]
    client, _model, cid, work = at_work(make_client, project_dir, lead)
    held.wait_partial()
    assert now(client, cid, "do this instead", pasted=[]).json()["run"]["id"] == work
    assert client.post(f"/api/runs/{work}/cancel").status_code == 202
    held.release()
    snap = until(
        client, cid, lambda s: len(s["runs"]) == 3 and s["runs"][-1]["status"] == "completed"
    )
    (moved,) = said(snap, "do this instead")
    assert moved["run_id"] == snap["runs"][-1]["id"] != work
    with client.app.state.session_factory() as session:
        assert session.get_one(Run, moved["run_id"]).by_user is True


@pytest.mark.parametrize("asked_first", [True, False])
def test_a_skill_added_after_the_word_is_added_on_that_word_alone(
    make_client,
    wait_run,
    project_dir,
    skill_dir,  # noqa: F811
    asked_first,
):
    word = "Add the tidy skill too."
    before, after = Gate(), Gate()
    adds = step(call("add_skill", {"folder": str(skill_dir), "roles": ["Lead"]}, "k1"))
    lead = [text(PLAN), before.step(adds), after.step(text("added")), text("ok")]
    client, model, cid, work = at_work(make_client, project_dir, lead)
    for gate in (before, after):
        gate.wait_partial()
        if (gate is before) is asked_first:
            assert now(client, cid, word, pasted=[]).json()["run"]["id"] == work
        gate.release()
    wait_run(client, cid, work)
    with client.app.state.session_factory() as session:
        skill = session.query(Skill).one()
        ctx = SimpleNamespace(cid=cid)
        words = client.app.state.runner._skill_words(ctx, skill)
    assert words == (word if asked_first else None), result_of(model, "k1")
