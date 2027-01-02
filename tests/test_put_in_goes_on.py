"""The user puts finished work in while steps of the Orchestrator's list are left: the steps go on in
one new answer, no message needed (`PlanWaitMixin.put_in`). No CLI, no network."""

from datetime import timedelta

import pytest

from app.db.models import Agent, Merge, Run
from app.told.orchestrator import WORK_PUT_IN
from tests.test_chat_flow import text
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import edit, needs_git
from tests.test_take_in_tool import CODER, LONG, again, model_of, start
from tests.test_wake_scenarios import settled

pytestmark = [pytest.mark.no_po, needs_git]
FILES = ("lines.txt", "b.txt", "c.txt")


def listed(*marks, id="p"):
    steps = [{"step": f"Step {n}", "status": one} for n, one in enumerate(marks, 1)]
    return call("update_plan", {"steps": steps}, id)


OPEN = listed("completed", "pending", "pending", "pending")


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
        return said["steps"], said["others"]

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
    assert one.after() == (3, 0)
    one.press()
    (woken,) = one.woken()
    assert (woken["status"], woken["woken_by"]) == ("completed", one.run_id)
    assert woken["by_user"] is False  # (a press, no words of theirs: leave for nothing)
    told = one.model.calls_of["Lead"][-1][0]["content"]
    assert WORK_PUT_IN.format(whose="Coder's") in told
    assert "- Step 2 (pending)" in told and "have sent their reports" not in told
    assert "You put Coder's work in, so the 3 steps left go on." in one.lines()


def test_three_cards_start_one_answer_after_the_last(work):
    one = work(many=3, more=[text("all in"), text("never")])
    assert [one.after(n) for n in range(3)] == [(3, 2)] * 3
    one.press(1)
    one.press(0)
    assert one.woken() == [] and one.after(2) == (3, 0)
    one.press(2)
    assert len(one.woken()) == 1
    said = "You put Coder 2's, Coder's and Coder 3's work in, so the 3 steps left go on."
    assert said in one.lines()


def test_a_question_between_does_not_end_the_work(work):
    """They ask what is in it before they say yes: that answer has no list of its own."""
    one = work(more=[text("one line"), text("gone on")])
    again(one.client, one.cid, "what does it change?", one.wait_run)
    assert one.after() == (3, 0)
    one.press()
    (woken,) = one.woken()
    assert woken["woken_by"] == one.run_id


@pytest.mark.parametrize("first", [0, 1])
def test_an_older_requests_card_is_waited_for_in_any_order(work, project_dir, first):
    opens = call("spawn_agent", {"role": "Coder", "task": "more"}, "s9")
    newer = [step(opens), step(listed("completed", "pending", id="p9")), text("It waits.")]
    one = work(shown=None, more=[*newer, text("gone on"), text("never")])
    one.model.by_agent["Coder"] += [step(edit("a", "A", path="b.txt")), text("done")]
    snap = again(one.client, one.cid, "now b.txt", one.wait_run)
    one.cards += [card["id"] for card in snap["merges"] if card["id"] not in one.cards]
    assert (one.after(0), one.after(1)) == ((0, 0), (1, 1))
    one.press(first)
    assert one.woken() == []
    assert one.after(1 - first) == (1, 0)
    one.press(1 - first)
    (woken,) = one.woken()
    assert woken["woken_by"] == snap["runs"][-1]["id"]
    assert "You put Coder's work in, so the step left goes on." in one.lines()


@pytest.mark.parametrize(
    "shown", [None, listed("completed", "completed"), listed("completed", "left_out"), "one"]
)
def test_with_no_step_left_nothing_starts(work, shown):
    one = work(shown=listed("pending") if shown == "one" else shown)
    assert one.after() == (0, 0)
    one.press()
    assert one.woken() == []


def test_a_later_requests_list_is_the_chats_now(work):
    one = work(more=[step(listed("pending", "pending", id="p2")), text("something else")])
    again(one.client, one.cid, "leave that, do something else", one.wait_run)
    assert one.after() == (0, 0)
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
        one.client.app.state.runner.put_in(one.cards[0])
    else:
        assert one.after() == (0, 0)
        one.press()
    assert one.woken() == []


def test_thrown_away_it_starts_nothing(work):
    one = work()
    one.press(decision="reject")
    assert one.woken() == []


def test_over_the_budget_nothing_starts_and_the_chat_says_why(work, monkeypatch):
    from app.api import usage

    one = work()
    monkeypatch.setattr(usage, "over_budget", lambda session, conversation: "its monthly budget")
    assert one.after() == (0, 0)
    one.press()
    assert one.woken() == []
    assert "The work did not go on by itself: it is over its monthly budget." in one.lines()


def test_what_the_orchestrator_takes_in_itself_starts_nothing(work):
    one = work(more=[step(call("take_in", {"agent": "Coder"}, "t")), text("in")])
    again(one.client, one.cid, "put it in", one.wait_run)
    assert one.woken() == []


def test_while_something_is_at_work_it_goes_on_there(work):
    from tests.conftest import Gate
    from tests.test_take_in_tool import started

    held = Gate()
    one = work(more=[held.step(text("an answer"))])
    url = f"/api/conversations/{one.cid}/messages"
    one.client.post(url, json={"content": "what does it change?"})
    started(held)
    assert one.after() == (0, 0)
    one.press()
    held.release()
    assert one.woken() == []


def test_what_is_told_stays_short():
    assert len(WORK_PUT_IN) <= 370
