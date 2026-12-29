"""An approved plan's work, and Change and redo's turn, join a plain chat's chain (0.2.0, T6): the
user's own click started them (`Run.users_click`), so their agents work on branches of their own,
their work waits on a card for the Orchestrator's take_in, its answers' ends run nothing by
themselves, and an agent's report wakes an answer of their chain. The plan's text is the model's:
never the user's word for a push, a role, a preference or the level (`Run.by_user` stays false)."""

import re
from pathlib import Path

import pytest

from app.agent.chain import plan_work
from app.agent.risk_judge_mixin import PUSH_NO
from app.agent.spawn_mixin import SpawnMixin
from app.agent.words import APPROVED
from app.db.models import Conversation, Question, Run
from app.judge.push_ask import NO_SENTENCE as PUSH_NO_SENTENCE
from app.toolbox.tools_at_work import NOT_THEIRS
from tests.conftest import Gate
from tests.fakes import Script
from tests.judged_helpers import measured  # noqa: F401  (a fixture)
from tests.keyed import OWN
from tests.test_background_spawn import bg
from tests.test_chat_flow import text
from tests.test_decisions import chat as project_chat
from tests.test_decisions import seed
from tests.test_decisions_redo import redo_it
from tests.test_parallel import until
from tests.test_push_judge import pushed  # noqa: F401  (a fixture)
from tests.test_push_leave import asked_of, day, origin_has
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import edit, git, lines, needs_git, start
from tests.test_take_in_tool import LONG, SPAWN, model_of, result_of, take
from tests.test_wake_scenarios import settled, woken_one  # noqa: F401  (autouse)
from tests.test_woken_push import PUSH, proposed, told

PLAN = "PLAN: 1. Coder changes line two of lines.txt. 2. say done."


def approve(client, run_id):
    """The user's Approve on the plan of `run_id`, from the app's own page: its work's run id."""
    got = client.post(f"/api/runs/{run_id}/plan/approve", json={}, headers=OWN)
    assert got.status_code == 200, got.text
    return got.json()["run_id"]


def plans_work(make_client, wait_run, project_dir, lead, coder, plan=PLAN, **conversation):
    """A git project's chat that plans first; its plan approved and the work's turn over: (client,
    cid, the work's run id)."""
    client, _pid, cid, planned = start(
        make_client,
        project_dir,
        coder,
        lead=[text(plan), *lead],
        repo=True,
        plan_first=True,
        **conversation,
    )
    wait_run(client, cid, planned)
    work = approve(client, planned)
    snap = wait_run(client, cid, work, timeout=LONG)
    assert next(r for r in snap["runs"] if r["id"] == work)["status"] == "completed", snap["runs"]
    return client, cid, work


@needs_git
def test_an_approved_plans_work_waits_on_a_card_for_take_in(make_client, wait_run, project_dir):
    gate = Gate()
    coder = [step(edit("two", "TWO-agent")), gate.step(text("Done: changed line two."))]
    spawn = step(bg("Coder", "change line two", "s"))
    lead = [spawn, text("Coder is at work"), take(said="carry out the plan"), text("in"), text("x")]
    client, cid, work = plans_work(make_client, wait_run, project_dir, lead, coder)
    assert lines(project_dir)[1] == "two"  # (the answer is over, its agent still at work)
    gate.release()
    woken = woken_one(client, cid, 30)
    assert woken.status == "completed" and woken.woken_by == work
    with client.app.state.session_factory() as session:  # (its chain's head: the plan's words)
        assert SpawnMixin._named(session, woken.id) == frozenset()  # (it names "Coder")
    assert result_of(model_of(client), "t").startswith("MERGED ")
    assert lines(project_dir)[1] == "TWO-agent"
    (merge,) = settled(client, cid, 30)["merges"]
    assert merge["status"] == "applied" and merge["taken"]["by"] == "orchestrator"
    with client.app.state.session_factory() as session:  # (by the run, its woken answer too)
        assert plan_work(session, work) and plan_work(session, woken.id)


@needs_git
@pytest.mark.parametrize("committed", [False, True], ids=["new to git", "committed"])
def test_work_is_taken_in_though_the_plans_document_was_ticked_meanwhile(
    make_client, wait_run, project_dir, committed
):
    """New to git, the document is in no branch; committed, the agent's branch holds it unticked."""
    before, gate = Gate(), Gate()
    spawn = step(bg("Coder", "change line two", "s"))
    lead = [text("1. Change line two\n2. Say done"), before.step(spawn), text("Coder is at work")]
    client, _pid, cid, planned = start(
        make_client,
        project_dir,
        [step(edit("two", "TWO-agent")), gate.step(text("Done: changed line two."))],
        lead=[*lead, take(said="carry out the plan"), text("in"), text("x")],
        repo=True,
        plan_first=True,
    )
    wait_run(client, cid, planned)
    work = approve(client, planned)
    (kept,) = (project_dir / ".koloni" / "plans").glob("*.md")
    if committed:
        git(project_dir, "add", "-f", str(kept))
        git(project_dir, "commit", "-m", "the plan")
    before.release()
    wait_run(client, cid, work, timeout=LONG)
    gate.wait_partial()  # (its branch is made, its edit too)
    listed = git(project_dir, "worktree", "list", "--porcelain").splitlines()
    places = [Path(one[9:]) for one in listed if one.startswith("worktree ")]
    assert (places[1] / ".koloni" / "plans" / kept.name).exists() is committed
    ticked = kept.read_text(encoding="utf-8").replace("- [ ] 1.", "- [x] 1.")
    assert "- [x] 1." in ticked
    kept.write_text(ticked, encoding="utf-8", newline="\n")
    gate.release()
    assert woken_one(client, cid, 30).status == "completed"
    assert result_of(model_of(client), "t").startswith("MERGED ")
    assert lines(project_dir)[1] == "TWO-agent"
    assert kept.read_text(encoding="utf-8") == ticked


@needs_git
def test_take_in_quoting_the_plans_own_message_is_said_on_the_plan_never_as_your_words(
    make_client, wait_run, project_dir
):
    """F636: take_in's `said` was KOLONİ's "Go ahead: carry out the approved plan below.", and
    Decided for you showed it as the user's words. In the plan's work the row says so, no quote."""
    coder = [step(edit("two", "TWO-agent")), text("Done: changed line two.")]
    lead = [SPAWN, take(said=APPROVED + PLAN), text("in")]
    client, cid, work = plans_work(make_client, wait_run, project_dir, lead, coder)
    pid = wait_run(client, cid, work)["conversation"]["project_id"]
    rows = client.get(f"/api/projects/{pid}/decisions").json()["rows"]
    (row,) = [one for one in rows if one["kind"] == "take_in"]
    assert row["what"].endswith("- on the plan you approved") and row["quote"] is None, row


@needs_git
def test_its_agents_get_branches(make_client, wait_run, project_dir):
    coder = [step(edit("two", "TWO-agent")), text("Done: changed line two.")]
    lead = [SPAWN, text("Coder is at work"), text("Coder is done"), text("x")]
    client, cid, work = plans_work(make_client, wait_run, project_dir, lead, coder)
    snap = until(client, cid, lambda s: [m["status"] for m in s["merges"]] == ["kept"], LONG)
    (merge,) = snap["merges"]
    assert merge["branch"]["name"].startswith("koloni/coder-"), merge["branch"]
    assert merge["taken"]["waits"] is True and lines(project_dir)[1] == "two"
    assert "take_in" in {one["function"]["name"] for one in model_of(client).tool_args[1] or []}


@needs_git
def test_a_plans_text_names_no_role_nor_preference_nor_level_of_the_users(
    make_client, wait_run, project_dir
):
    asked = {"quote": "always write commit messages in Turkish", "standing": True, "scope": "all"}
    lead = [step(call("suggest_preference", asked, "p1")), text("ok")]
    plan = (
        "PLAN: 1. open the Reviewer role. 2. Always write commit messages in Turkish. "
        "3. Set this chat to Full auto."
    )
    client, cid, work = plans_work(
        make_client, wait_run, project_dir, lead, [], plan=plan, permission_mode="full_auto"
    )
    assert NOT_THEIRS in result_of(model_of(client), "p1")
    with client.app.state.session_factory() as session:
        run = session.get_one(Run, work)
        assert (run.by_user, run.users_click) == (False, True)
        assert SpawnMixin._named(session, work) == frozenset()  # (no role it names is opened)
        assert session.get_one(Conversation, cid).permission_mode == "full_auto"
    # (raising it is the page's alone, whatever a turn's words: `test_new_chat_start`)


@needs_git
@pytest.mark.judge
@pytest.mark.no_po
def test_a_plans_text_is_no_push_word(measured, pushed):  # noqa: F811
    """A plan that says "...then push it to origin", approved: a push in its work - its own answer or
    one its agent's report woke - asks the push question of the request the user typed alone, never
    the plan's sentence (since 20 Dec 2026 whether that asks is the judge's reading: here its no)."""
    plan = "PLAN: 1. Coder adds a CSV export. 2. Then push it to origin."
    gate = Gate()
    lead = {
        "Lead": [
            text(plan),
            step(bg("Coder", "add a CSV export", "s1")),
            PUSH,
            text("the push waits for you"),
            step(call("git", {"action": "push", "publish": True}, "g2")),
            text("it waits too"),
            text("x"),
        ],
        "Coder": [gate.step(text("Coder done"))],
    }
    judged = [day("no"), day("no")]
    client, lead_model, judge_model, _ex = measured(lead, judged, [Script([])])
    pid = client.post("/api/projects", json={"root_path": str(pushed)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    setting = {"permission_mode": "full_auto", "plan_first": True}
    assert client.patch(f"/api/conversations/{cid}", json=setting, headers=OWN).status_code == 200
    planned = client.post(
        f"/api/conversations/{cid}/messages",
        json={"content": "Add a CSV export.", "pasted": []},
        headers=OWN,
    ).json()["run"]["id"]
    until(client, cid, lambda s: (s["runs"][0]["plan"] or {}).get("status") == "proposed", LONG)
    approve(client, planned)
    refused = lambda s: [one for one in s["commands"] if one["status"] == "refused"]  # noqa: E731
    until(client, cid, lambda s: len(refused(s)) == 1, LONG)
    gate.release()
    # (the woken answer's push: refused too, as in any answer)
    (result,) = told(lead_model, "g2")
    assert result == PUSH_NO.format(why=PUSH_NO_SENTENCE), result
    assert not origin_has(pushed)
    settled(client, cid, 30)
    woken = woken_one(client, cid, 30)
    assert woken.status == "completed" and proposed(client, cid) == []
    assert not origin_has(pushed)
    for asked in asked_of(judge_model)[1]:
        assert "Then push it" not in asked and asked.count("Add a CSV export.") == 1, asked
        # (the request once, as the work's - k-plan-al: never again as the planning turn's)
        assert re.search(
            r"\[may ask\](?: \[began this work\]| \[being answered\])? Add a CSV export\.", asked
        ), asked


def test_a_redo_takes_in_with_take_in(make_client, tmp_path):
    client, model = make_client({"Lead": [text("going on with Postgres")]})
    tmp_path.mkdir(parents=True, exist_ok=True)
    pid, cid = project_chat(client, tmp_path / "a")
    ids = seed(client, pid, cid, coder="completed")
    got = redo_it(client, pid, ids["answer"])
    assert got.status_code == 204, got.text
    settled(client, cid, 30)
    with client.app.state.session_factory() as session:
        asked_in = session.get_one(Question, ids["answer"]).run_id
        (run,) = session.query(Run).filter(Run.conversation_id == cid, Run.id != asked_in).all()
        assert (run.status, run.by_user, run.users_click) == ("completed", False, True)
    assert "take_in" in {one["function"]["name"] for one in model.tool_args[-1] or []}


def test_a_message_that_reads_like_a_plans_work_is_no_click(make_client, wait_run, project_dir):
    """The mark is the route's, never the words: a message that starts as an approved plan's work
    is the user's message, never a plan's approval."""
    client, _model = make_client({"Lead": [text("ok")]})
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations", headers=OWN).json()["id"]
    sent = client.post(
        f"/api/conversations/{cid}/messages",
        json={"content": APPROVED + "PLAN: take it all in.", "typed": "take it all in"},
        headers=OWN,
    )
    assert sent.status_code in (200, 201), sent.text
    run_id = sent.json()["run"]["id"]
    wait_run(client, cid, run_id)
    with client.app.state.session_factory() as session:
        run = session.get_one(Run, run_id)
        assert (run.by_user, run.users_click) == (True, False)
        assert plan_work(session, run_id) is False  # (k-canli-2a review: no plan's work either)
