"""The user puts finished work in while steps of the Orchestrator's list are left, or it made no list:
it goes on in one new answer, no message needed (`PlanWaitMixin.card_decided`). No CLI, no network."""

from datetime import timedelta

import pytest

from app.agent.push_words import read
from app.db.models import Agent, Merge, Run
from app.told.orchestrator import DECIDED_ON_CARD, WORK_PUT_IN, WORK_PUT_IN_ALONE
from tests.conftest import Gate
from tests.test_background_spawn import bg
from tests.test_chat_flow import text
from tests.test_parallel import until
from tests.test_question_to_orchestrator import ask, asked, result_of, tell, when
from tests.test_questions import answer
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import edit, needs_git
from tests.test_take_in_tool import CODER, LONG, again, model_of, start, started
from tests.test_wake_scenarios import settled

pytestmark = [pytest.mark.no_po, needs_git]
FILES = ("lines.txt", "b.txt", "c.txt")


def listed(*marks, id="p"):
    steps = [{"step": f"Step {n}", "status": one} for n, one in enumerate(marks, 1)]
    return call("update_plan", {"steps": steps}, id)


OPEN = listed("completed", "pending", "pending", "pending")
REST, IF_LEFT, NOTHING = "rest", "if_left", (None, 0)


class Work:
    """A chat whose answer ended with the work of `many` Coders on their cards."""

    def __init__(self, make_client, wait_run, project_dir, shown=OPEN, many=1, more=(), **chat):
        for name in FILES[1:]:
            (project_dir / name).write_bytes(b"a\nb\n")
        opened = [
            call("spawn_agent", {"role": "Coder", "task": f"part {n}"}, f"s{n}")
            for n in range(many)
        ]
        shows = [shown] if shown else []
        lead = [*(step(one) for one in opened), step(*shows), text("It waits."), *more]
        if not shows:
            lead.pop(many)
        self.client, self.pid, self.cid, run_id = start(
            make_client, project_dir, CODER, lead=lead, **chat
        )
        self.model, self.wait_run = model_of(self.client), wait_run
        for n in range(1, many):
            coder = [step(edit("a", "A", path=FILES[n])), text("done")]
            self.model.by_agent[f"Coder {n + 1}"] = coder
        snap = wait_run(self.client, self.cid, run_id, timeout=LONG)
        self.run_id, self.cards = run_id, [one["id"] for one in snap["merges"]]
        assert [one["status"] for one in snap["merges"]] == ["kept"] * many, snap["merges"]

    def press(self, card=0, decision="approve", **body):
        url = f"/api/merges/{self.cards[card]}/{decision}"
        done = self.client.post(url, json=body or None)
        assert done.status_code == 200, done.text
        return done.json()

    def after(self, card=0):
        # (As a browser asks: it says no origin where it only reads.)
        origin = self.client.headers.pop("Origin")
        url = f"/api/conversations/{self.cid}/go-on/after/{self.cards[card]}"
        said = self.client.get(url).json()
        self.client.headers["Origin"] = origin
        return said["goes_on"], said["others"]

    def woken(self):
        """What the presses started, once the chat is at rest (an answer is on record before the
        press is answered)."""
        snap = settled(self.client, self.cid, LONG)
        return [one for one in snap["runs"] if one["woken"]]

    def lines(self):
        snap = self.client.get(f"/api/conversations/{self.cid}").json()
        return [one["content"] for one in snap["messages"] if one["role"] == "koloni"]

    def change(self, kind, id, **values):
        with self.client.app.state.session_factory() as session:
            row = session.get_one(kind, id)
            for key, value in values.items():
                setattr(row, key, value)
            session.commit()


@pytest.fixture
def work(make_client, wait_run, project_dir):
    return lambda **more: Work(make_client, wait_run, project_dir, **more)


def test_put_in_with_steps_left_they_go_on_by_themselves(work):
    one = work(more=[text("Steps 2 to 4 are done.")])
    assert one.after() == (REST, 0)
    one.press()
    (woken,) = one.woken()
    assert (woken["status"], woken["woken_by"]) == ("completed", one.run_id)
    assert woken["by_user"] is False  # (a press, no words of theirs: leave for nothing)
    told = one.model.calls_of["Lead"][-1][0]["content"]
    assert WORK_PUT_IN.format(whose="Coder's") in told
    assert "- Step 2 (pending)" in told and "have sent their reports" not in told
    assert "You put Coder's work in, so the rest goes on." in one.lines()


def test_three_cards_start_one_answer_after_the_last(work):
    one = work(many=3, more=[text("all in"), text("never")])
    assert [one.after(n) for n in range(3)] == [(REST, 2)] * 3
    one.press(1)
    one.press(0)
    assert one.woken() == [] and one.after(2) == (REST, 0)
    one.press(2)
    assert len(one.woken()) == 1
    said = "You put Coder 2's, Coder's and Coder 3's work in, so the rest goes on."
    assert said in one.lines()


def test_a_question_between_does_not_end_the_work(work):
    """They ask what is in it before they say yes: that answer has no list of its own."""
    one = work(more=[text("one line"), text("gone on")])
    again(one.client, one.cid, "what does it change?", one.wait_run)
    assert one.after() == (REST, 0)
    one.press()
    (woken,) = one.woken()
    assert woken["woken_by"] == one.run_id


@pytest.mark.parametrize("older", [None, "approve", "reject"])
def test_an_older_requests_card_holds_nothing_back_and_starts_nothing(work, older):
    opens = call("spawn_agent", {"role": "Coder", "task": "more"}, "s9")
    newer = [step(opens), step(listed("completed", "pending", id="p9")), text("It waits.")]
    one = work(shown=None, more=[*newer, text("gone on"), text("never")])
    one.model.by_agent["Coder"] += [step(edit("a", "A", path="b.txt")), text("done")]
    snap = again(one.client, one.cid, "now b.txt", one.wait_run)
    one.cards += [card["id"] for card in snap["merges"] if card["id"] not in one.cards]
    assert (one.after(0), one.after(1)) == (NOTHING, (REST, 0))
    if older:
        one.press(0, older)
        assert one.woken() == [] and one.after(1) == (REST, 0)
    one.press(1)
    (woken,) = one.woken()
    assert woken["woken_by"] == snap["runs"][-1]["id"]
    assert "You put Coder's work in, so the rest goes on." in one.lines()
    if older is None:
        one.press(0, "reject")  # (after it: the chat says nothing of it)
        assert len(one.woken()) == 1 and not [o for o in one.lines() if "threw" in o]


@pytest.mark.parametrize(
    "shown", [listed("completed", "completed"), listed("completed", "left_out")]
)
def test_with_no_step_left_nothing_starts(work, shown):
    one = work(shown=shown)
    assert one.after() == NOTHING
    one.press()
    assert one.woken() == []


def test_a_later_requests_list_is_the_chats_now(work):
    one = work(more=[step(listed("pending", "pending", id="p2")), text("something else")])
    again(one.client, one.cid, "leave that, do something else", one.wait_run)
    assert one.after() == NOTHING
    one.press()
    assert one.woken() == []


@pytest.mark.parametrize("how", ["answer", "agent", "another", "archived", "held", "pr", "thrown"])
def test_what_the_user_stopped_or_refused_does_not_go_on(work, how):
    one = work(many=2 if how == "thrown" else 1)
    with one.client.app.state.session_factory() as session:
        card = session.get_one(Merge, one.cards[0])
        agent_id, branch = card.agent_id, dict(card.branch)
        ended = session.get_one(Run, one.run_id).ended_at
    if how == "answer":
        one.change(Run, one.run_id, status="cancelled")
    elif how == "agent":  # (stopped while it worked: its card says so)
        one.change(Merge, one.cards[0], branch={**branch, "by_user": True})
    elif how == "another":  # (stopped after the answer, which went on without it)
        late = ended + timedelta(seconds=1)
        one.change(Agent, agent_id, status="cancelled", ended_at=late)
    elif how == "archived":
        url = f"/api/conversations/{one.cid}"
        assert one.client.patch(url, json={"archived": True}).status_code == 200
    elif how == "held":
        assert one.client.post("/api/hold").status_code == 200
    elif how == "thrown":
        one.press(1, "reject")
    if how == "pr":  # (sent, not in the project)
        commit = {"state": "pull_request", "message": "m", "url": "https://github.com/o/r/pull/1"}
        one.change(Merge, one.cards[0], status="applied", commit=commit)
        one.client.app.state.runner.card_decided(one.cards[0])
    else:
        assert one.after() == NOTHING
        one.press()
    assert one.woken() == []


def threw(whose):
    return (
        f"You threw {whose} work away, so nothing goes on by itself. "
        "Write “go on” if something is left."
    )


@pytest.mark.parametrize("shown", [OPEN, None])
def test_thrown_away_it_starts_nothing_and_the_chat_says_so(work, shown):
    one = work(shown=shown)
    one.press(decision="reject")
    assert one.woken() == []
    assert one.lines().count(threw("Coder's")) == 1


@pytest.mark.parametrize("shown", [None, listed("pending")])
def test_with_no_list_what_is_left_is_the_orchestrators_to_judge(work, shown):
    """A list of one step is none, as on the page."""
    one = work(shown=shown, more=[text("the link is in"), text("never")])
    assert one.after() == (IF_LEFT, 0)
    one.press()
    (woken,) = one.woken()
    assert (woken["status"], woken["woken_by"]) == ("completed", one.run_id)
    assert woken["by_user"] is False  # (leave for nothing)
    told = one.model.calls_of["Lead"][-1][0]["content"]
    assert WORK_PUT_IN_ALONE.format(whose="Coder's") in told and "list of steps" not in told
    line = "You put Coder's work in, so the Orchestrator looks whether something is left."
    assert one.lines().count(line) == 1


def test_with_no_list_two_cards_start_one_answer_after_the_last(work):
    one = work(shown=None, many=2, more=[text("both in"), text("never")])
    assert one.after(0) == one.after(1) == (IF_LEFT, 1)
    one.press(0)
    assert one.woken() == [] and one.after(1) == (IF_LEFT, 0)
    one.press(1)
    assert len(one.woken()) == 1


def test_with_no_list_a_question_between_does_not_end_the_work(work):
    one = work(shown=None, more=[text("one line"), text("gone on")])
    again(one.client, one.cid, "what does it change?", one.wait_run)
    assert one.after() == (IF_LEFT, 0)
    one.press()
    assert len(one.woken()) == 1


def test_with_no_list_a_card_of_an_older_request_starts_nothing(work):
    opens = call("spawn_agent", {"role": "Coder", "task": "more"}, "s9")
    one = work(shown=None, more=[step(opens), text("It waits."), text("never")])
    one.model.by_agent["Coder"] += [step(edit("a", "A", path="b.txt")), text("done")]
    again(one.client, one.cid, "now b.txt", one.wait_run)
    assert one.after() == NOTHING
    one.press()
    assert one.woken() == []


@pytest.mark.parametrize("how", ["came_later", "undone"])
def test_with_no_list_only_a_card_that_waited_as_the_answer_ended_counts(work, how):
    one = work(shown=None)
    with one.client.app.state.session_factory() as session:
        branch = dict(session.get_one(Merge, one.cards[0]).branch)
        ended = session.get_one(Run, one.run_id).ended_at
    if how == "undone":
        one.change(Merge, one.cards[0], branch={**branch, "taken_out": "you took it back out"})
    else:
        one.change(Merge, one.cards[0], created_at=ended + timedelta(seconds=1))
    assert one.after() == NOTHING
    one.press()
    assert one.woken() == []


@pytest.mark.parametrize(
    "first, shown", [("approve", OPEN), ("reject", OPEN), ("approve", None), ("reject", None)]
)
def test_part_of_the_work_thrown_away_the_chat_says_that_nothing_goes_on(work, first, shown):
    one = work(many=2, shown=shown)
    one.press(0, first)
    assert not [said for said in one.lines() if "threw" in said]
    one.press(1, "reject" if first == "approve" else "approve")
    assert one.woken() == []
    whose = "Coder 2's" if first == "approve" else "Coder's"
    assert one.lines().count(threw(whose)) == 1


def test_over_the_budget_nothing_starts_and_the_chat_says_why(work, monkeypatch):
    from app.api import usage

    one = work()
    monkeypatch.setattr(usage, "over_budget", lambda session, conversation: "its monthly budget")
    assert one.after() == NOTHING
    one.press()
    assert one.woken() == []
    assert "The work did not go on by itself: it is over its monthly budget." in one.lines()


def test_what_the_orchestrator_takes_in_itself_starts_nothing(work):
    one = work(more=[step(call("take_in", {"agent": "Coder"}, "t")), text("in")])
    again(one.client, one.cid, "put it in", one.wait_run)
    assert one.woken() == []


def busy(work, *more, lists=()):
    """A chat whose next answer is at work as the card of the one before is put in."""
    held = Gate()
    one = work(more=[*lists, held.step(text("an answer")), *more])
    url = f"/api/conversations/{one.cid}/messages"
    sent = one.client.post(url, json={"content": "what does it change?"})
    assert sent.status_code == 201, sent.text
    started(held)
    assert one.after() == NOTHING
    one.press()
    return one, held


def test_put_in_while_an_answer_is_at_work_they_go_on_once_it_ends(work):
    one, held = busy(work, text("gone on"), text("never"))
    held.release()
    (woken,) = one.woken()
    assert woken["status"] == "completed"
    assert one.lines().count("You put Coder's work in, so the rest goes on.") == 1


def test_put_in_before_the_answer_that_did_the_work_ends(make_client, wait_run, project_dir):
    """The card can be pressed as soon as its agent ends: "may I put it in?" is still written."""
    held = Gate()
    opens = call("spawn_agent", {"role": "Coder", "task": "part"}, "s0")
    lead = [step(opens), step(OPEN), held.step(text("Your yes?")), text("gone on"), text("never")]
    client, _pid, cid, run_id = start(make_client, project_dir, CODER, lead=lead)
    started(held)
    (card,) = until(client, cid, lambda s: [m["status"] for m in s["merges"]] == ["kept"])["merges"]
    assert client.post(f"/api/merges/{card['id']}/approve").status_code == 200
    held.release()
    snap = settled(client, cid, LONG)
    (woken,) = [one for one in snap["runs"] if one["woken"]]
    assert (woken["status"], woken["woken_by"]) == ("completed", run_id)


def test_put_in_while_another_agent_is_at_work_it_counts_once_that_ones_is_put_in(
    make_client, wait_run, project_dir
):
    """The press is not forgotten as the other's report wakes an answer, whose end is after it."""
    (project_dir / "b.txt").write_bytes(b"a\nb\n")
    first, held = Gate(), Gate()  # (each ends after the answer that opened it)
    opens = [bg("Coder", f"part {n}", f"s{n}") for n in range(2)]
    texts = ["both at work", "one is done", "both are done", "gone on", "never"]
    lead = [*(step(one) for one in opens), step(OPEN), *map(text, texts)]
    ends = [first.step(CODER[0]), *CODER[1:]]
    client, _pid, cid, run_id = start(make_client, project_dir, ends, lead=lead)
    coder = [held.step(step(edit("a", "A", path="b.txt"))), text("done")]
    model_of(client).by_agent["Coder 2"] = coder
    wait_run(client, cid, run_id, timeout=LONG)

    def press(count):
        """The newest card, once `count` are there and no answer is at work."""
        snap = until(
            client,
            cid,
            lambda s: (
                len(s["merges"]) == count
                and s["merges"][-1]["status"] == "kept"
                and len(s["runs"]) == count + 1
                and {r["status"] for r in s["runs"]} == {"completed"}
            ),
            timeout=LONG,
        )
        url = f"/api/merges/{snap['merges'][-1]['id']}/approve"
        assert client.post(url).status_code == 200

    first.release()
    press(1)
    held.release()
    press(2)
    said = [one["content"] for one in settled(client, cid, LONG)["messages"]]
    assert [one for one in said if one.startswith("You put")] == [
        "You put Coder's and Coder 2's work in, so the rest goes on."
    ]


@pytest.mark.parametrize("how", ["stopped", "done", "wrote"])
def test_put_in_while_an_answer_is_at_work_they_do_not_go_on_after(work, how):
    """Not after Stop, nor where that answer did the steps, nor where they wrote since."""
    done = [step(listed(*["completed"] * 4, id="p2"))] if how == "done" else []
    one, held = busy(work, text("to their word"), text("never"), lists=done)
    url = f"/api/conversations/{one.cid}"
    if how == "wrote":
        sent = one.client.post(f"{url}/messages", json={"content": "leave the rest"})
        assert sent.status_code == 201, sent.text
    if how == "stopped":
        (at_work,) = [r for r in one.client.get(url).json()["runs"] if r["status"] == "running"]
        assert one.client.post(f"/api/runs/{at_work['id']}/cancel").status_code in (200, 202)
    held.release()
    assert one.woken() == []


def waiting(client, cid):
    """The chat once its Orchestrator's question waits for the user."""
    return until(
        client, cid, lambda s: [q["status"] for q in s["questions"]] == ["pending"], timeout=LONG
    )


@pytest.mark.parametrize(
    "decision, did",
    [
        ("approve", "put Coder's work into the project"),
        ("reject", "threw Coder's work away"),
    ],
)
@pytest.mark.parametrize("goes_on", [True, False])
def test_decided_while_the_orchestrator_asks_it_is_told_so_at_once(
    make_client, wait_run, project_dir, decision, did, goes_on
):
    """Its question ends with the fact, no words of theirs on record - and whether it goes on with
    the steps is its own to judge: no second answer starts."""
    opens = call("spawn_agent", {"role": "Coder", "task": "part"}, "s0")
    done = [step(listed(*["completed"] * 4, id="p2"))] if goes_on else []
    lead = [step(opens), step(OPEN), ask("May I put it in?", ["Yes", "No"]), *done]
    client, _pid, cid, run_id = start(
        make_client, project_dir, CODER, lead=[*lead, text("gone on"), text("never")]
    )
    (card,) = waiting(client, cid)["merges"]
    assert client.post(f"/api/merges/{card['id']}/{decision}").status_code == 200
    wait_run(client, cid, run_id, timeout=LONG)
    snap = settled(client, cid, LONG)
    assert [(r["id"], r["status"]) for r in snap["runs"]] == [(run_id, "completed")]
    assert result_of(snap, "q1")["result"] == DECIDED_ON_CARD.format(did=did)
    (question,) = snap["questions"]
    assert (question["status"], question["answer"]) == ("on_card", None)
    assert not [m for m in snap["messages"] if m["content"].startswith(("You did not", "You th"))]
    with client.app.state.session_factory() as session:
        assert "put it in?" not in str(read(session, cid, "")[0])  # (no word that allows a push)


def test_a_question_about_something_else_waits_on_and_the_steps_go_on_after(work):
    one = work(more=[ask(), text("Strict."), text("gone on"), text("never")])
    url = f"/api/conversations/{one.cid}/messages"
    assert one.client.post(url, json={"content": "now another thing"}).status_code == 201
    (question,) = waiting(one.client, one.cid)["questions"]
    one.press()
    (still,) = one.client.get(f"/api/conversations/{one.cid}").json()["questions"]
    assert still["status"] == "pending"
    assert answer(one.client, question["id"], "strict").status_code == 200
    assert len(one.woken()) == 1


def test_a_sub_agents_question_is_not_ended_by_a_card(make_client, wait_run, project_dir):
    (project_dir / "b.txt").write_bytes(b"a\nb\n")
    holder, held = {}, Gate()
    opens = call("spawn_agent", {"role": "Coder", "task": "part"}, "s0")
    there = when(lambda: holder and asked(holder)(), step(call("list_dir", {"path": "."}, "l1")))
    lead = [step(opens), step(bg("Coder", "more", "s1")), there]
    lead += [held.step(tell("Coder 2", "Strict.")), text("told")]
    client, _pid, cid, run_id = start(make_client, project_dir, CODER, lead=lead)
    holder["runner"] = client.app.state.runner
    model_of(client).by_agent["Coder 2"] = [ask(), text("Done.")]
    started(held)
    (card,) = until(client, cid, lambda s: [m["status"] for m in s["merges"]] == ["kept"])["merges"]
    assert client.post(f"/api/merges/{card['id']}/approve").status_code == 200
    assert asked(holder)()
    held.release()
    wait_run(client, cid, run_id, timeout=LONG)
    snap = settled(client, cid, LONG)
    assert "Strict." in result_of(snap, "q1")["result"]


def test_what_is_told_stays_short():
    assert len(WORK_PUT_IN) <= 370 and len(WORK_PUT_IN_ALONE) <= 480
