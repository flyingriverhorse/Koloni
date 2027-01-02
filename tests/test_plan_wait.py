"""An answer its Orchestrator's own plan cut short goes on by itself when the plan is back, or at
the user's press (`app.agent.plan_wait`, `app.api.go_on`). No CLI, no network; the clock is moved."""

import asyncio
import json
import time
from datetime import UTC, datetime, timedelta

import pytest

import app.llm.limits
from app.agent import plan_wait
from app.agent.ctx import Ctx
from app.db.models import Message, Run, now
from app.llm.model_client import ModelUnavailable
from app.told import orchestrator as told
from tests.conftest import Gate, scaled
from tests.fakes import ScriptedModel
from tests.test_chat_flow import text
from tests.test_claude_native import start
from tests.test_limits import REJECTED, native_claude  # noqa: F401
from tests.test_limits_scenarios import told_by_codex
from tests.test_outlive_scenarios import until_true
from tests.test_plan_take_in import approve
from tests.test_provider_limits_picks import reading
from tests.test_spawn import begin, call, step
from tests.test_take_in_scenarios import ready
from tests.test_team import team  # noqa: F401  (a fixture)
from tests.test_wake_scenarios import bg, settled

pytestmark = pytest.mark.no_po
LIMIT = ModelUnavailable("Codex reported an error: You've hit your usage limit.")
PAGE = {"Origin": "http://127.0.0.1:8790"}
LIST = {
    "steps": [
        {"step": "Read the letters", "status": "completed"},
        {"step": "Write the answers", "status": "in_progress"},
    ]
}


class Plan:
    """A chat whose Orchestrator runs on Codex: what its plan says when asked, and the clock."""

    def __init__(self, client, model, ids):
        self.client, self.model, self.ids = client, model, ids
        self.used, self.then, self.hours, self.credits = 100, None, 2.0, False
        self.cid = self.run_id = ""

    def says(self):
        if self.used is None:
            raise RuntimeError("it does not say")
        used = self.used
        if self.then is not None:  # (what it says from its next question on)
            self.used = self.then
        return told_by_codex(int(time.time() + self.hours * 3600), used, self.credits)

    def snap(self):
        return self.client.get(f"/api/conversations/{self.cid}").json()

    def wait(self):
        return self.snap()["plan_wait"]

    def look(self, hours=0.0, monkeypatch=None):
        """The wall clock's look, so many hours on."""
        runner = self.client.app.state.runner
        if monkeypatch is not None:
            monkeypatch.setattr(plan_wait, "now", lambda: now() + timedelta(hours=hours))
        self.client.portal.call(runner.look_at_waits)

    def go_on(self, **body):
        return self.client.post(f"{self.url}", json=body, headers=PAGE)

    @property
    def url(self):
        return f"/api/conversations/{self.cid}/go-on"

    def offers(self):
        return self.client.get(self.url).json()

    def lines(self):
        return [one["content"] for one in self.snap()["messages"] if one["role"] == "koloni"]

    def runs(self):
        return [(one["status"], one["woken"]) for one in self.snap()["runs"]]


@pytest.fixture
def plan(team, monkeypatch, wait_run, project_dir):  # noqa: F811
    def make(steps, used=100, hours=2.0, before=None, **chat):
        client, local, _fast = team([])
        ids = {name: one["id"] for name, one in team.providers.items()}
        client.headers["Origin"] = PAGE["Origin"]
        rows = {"models": [{"name": "astra", "tier": "strongest"}]}
        assert client.patch(f"/api/providers/{ids['Codex']}", json=rows).status_code == 200
        reading(client, ids["Codex"], 90)
        model = ScriptedModel(steps, model_id="astra")
        client.app.state.providers.named["Codex"] = model
        one = Plan(client, model, ids)
        one.used, one.hours, one.local = used, hours, local

        async def app_server(executable, timeout, home=None):
            return one.says()

        monkeypatch.setattr(app.llm.limits, "app_server", app_server)
        if before is not None:
            before(one)
        one.cid, one.run_id = begin(
            client, project_dir, provider_id=ids["Codex"], model_id="astra", **chat
        )
        wait_run(client, one.cid, one.run_id)
        settled(client, one.cid)
        return one

    return make


def strong(one, name, kind="copilot_cli", **more):
    """Another provider of the user's, with a model of their "Strongest"."""
    body = {"name": name, "kind": kind, "for_agents": True, **more}
    body["models"] = [{"name": f"{name.lower()}-best", "tier": "strongest"}]
    made = one.client.post("/api/providers", json=body)
    assert made.status_code == 201, made.text
    return made.json()["id"]


def full(one, used):
    """Codex's plan: so much used, as last read and as it says when asked."""
    one.used = used
    reading(one.client, one.ids["Codex"], used, resets_in=timedelta(hours=2))
    one.client.app.state.providers.limits._kept.clear()


WORKED = [step(call("update_plan", LIST, "p1")), LIMIT]


def test_the_cut_work_goes_on_once_when_the_plan_is_back(plan, monkeypatch):
    one = plan([*WORKED, text("all written")])
    wait = one.wait()
    assert (wait["cut"], wait["run_id"], wait["plan"]) == (True, one.run_id, "Codex")
    at = datetime.fromisoformat(wait["at"])
    assert abs(at - datetime.now(UTC) - timedelta(hours=2)) < timedelta(minutes=5)
    resets = one.client.app.state.runner._limit_waits[one.cid].resets
    assert at - resets == plan_wait.AFTER  # (the time said is when it is looked at, not the reset)
    one.look()
    assert len(one.runs()) == 1  # (not yet)
    keeps = one.client.app.state.awake.at_work
    assert keeps() and not one.client.app.state.runner.busy()  # (the computer stays awake for it)
    one.used = 3
    one.look(2.2, monkeypatch)
    one.look(2.3, monkeypatch)
    settled(one.client, one.cid)
    assert one.runs() == [("failed", False), ("completed", True)]
    snap = one.snap()
    assert snap["plan_wait"] is None and not keeps()
    assert snap["runs"][1]["woken_by"] == one.run_id
    assert "Codex's plan is back, so the work goes on." in one.lines()
    given = str(one.model.calls[-1])
    assert "there is room again" in given
    assert "Write the answers" in given
    # Nobody's words: no message of the user's is in it.
    with one.client.app.state.session_factory() as session:
        rows = session.query(Message).filter(Message.run_id == snap["runs"][1]["id"]).all()
        assert [row for row in rows if row.role == "user"] == []


def test_the_board_says_what_waits_for_the_plan_and_what_for_the_user(plan):
    one = plan([*WORKED, text("to your message")])

    def at_limit():
        (row,) = one.client.get("/api/board").json()["conversations"]
        return row["at_limit"]

    assert at_limit() == {"plan": "Codex", "at": one.wait()["at"]}
    one.client.delete(one.url)
    assert at_limit() == {"plan": "Codex", "at": None}
    for days, said in ((8, None), (6, {"plan": "Codex", "at": None})):  # (not for good)
        with one.client.app.state.session_factory() as session:
            session.get_one(Run, one.run_id).ended_at = now() - timedelta(days=days)
            session.commit()
        assert at_limit() == said
    one.client.patch(f"/api/conversations/{one.cid}", json={"archived": True})
    assert at_limit() is None
    one.client.patch(f"/api/conversations/{one.cid}", json={"archived": False})
    one.client.post(f"/api/conversations/{one.cid}/messages", json={"content": "how far?"})
    settled(one.client, one.cid)
    assert at_limit() is None


def test_still_full_it_waits_for_the_new_time(plan, monkeypatch):
    one = plan(WORKED)
    one.hours = 5.0
    one.look(2.2, monkeypatch)
    assert one.runs() == [("failed", False)]
    later = datetime.fromisoformat(one.wait()["at"]) - datetime.now(UTC)
    assert later > timedelta(hours=4)


def test_still_full_for_more_than_a_day_it_waits_no_more(plan, monkeypatch):
    one = plan(WORKED)
    one.hours = 60.0
    one.look(2.2, monkeypatch)
    assert (one.wait(), one.runs()) == (None, [("failed", False)])


def test_one_that_still_gives_the_old_time_is_tried(plan, monkeypatch):
    # (as Claude Code does for half a minute after a reset: full, until a time that is past)
    one = plan([*WORKED, text("all written")])
    one.hours = -0.01
    one.look(2.2, monkeypatch)
    settled(one.client, one.cid)
    assert one.runs() == [("failed", False), ("completed", True)]


def test_approved_work_goes_on_with_its_list_and_no_new_plan(plan, monkeypatch):
    steps = [text("1. Read the letters\n2. Write the answers"), *WORKED, text("all written")]
    one = plan(steps, plan_first=True)
    work = approve(one.client, one.run_id)
    until_true(lambda: one.wait() is not None, 10)
    assert one.wait()["run_id"] == work
    one.used = 3
    one.look(2.2, monkeypatch)
    snap = settled(one.client, one.cid)
    assert [run["status"] for run in snap["runs"]] == ["completed", "failed", "completed"]
    last = snap["runs"][-1]
    assert (last["woken_by"], last["plan_turn"], last["plan"]) == (work, False, None)
    assert "Write the answers" in str(one.model.calls[-1][0])


def test_credits_are_no_room(plan, monkeypatch):
    one = plan(WORKED)
    one.hours, one.credits = 4.0, True
    one.look(2.2, monkeypatch)
    assert one.runs() == [("failed", False)]
    assert one.wait() is not None


def test_a_plan_that_does_not_say_is_tried_once(plan, monkeypatch):
    one = plan([*WORKED, LIMIT])
    one.used = None
    one.look(2.2, monkeypatch)
    settled(one.client, one.cid)
    assert one.runs() == [("failed", False), ("failed", True)]
    assert one.wait() is None  # (it met the limit before any step: none more by itself)
    one.look(9, monkeypatch)
    assert len(one.runs()) == 2


def test_with_credits_a_plan_that_does_not_say_is_not_tried(plan, monkeypatch):
    """(It might be full still: the try would be paid from them.)"""
    one = plan([*WORKED, text("all written")], before=lambda one: setattr(one, "credits", True))
    assert one.wait() is not None
    one.used = None
    one.look(2.2, monkeypatch)
    settled(one.client, one.cid)
    assert one.runs() == [("failed", False)]
    assert one.wait() is None


def test_a_computer_that_slept_for_days_starts_nothing(plan, monkeypatch):
    one = plan([*WORKED, text("all written")])
    one.used = 3
    one.look(80, monkeypatch)
    settled(one.client, one.cid)
    assert one.runs() == [("failed", False)]
    assert one.wait() is None


def test_one_that_did_some_work_first_waits_again(plan, monkeypatch):
    one = plan([*WORKED, *WORKED])
    one.used, one.then, one.hours = 10, 100, 5.0
    one.look(2.2, monkeypatch)
    until_true(lambda: one.runs() == [("failed", False), ("failed", True)], 10)
    until_true(lambda: one.wait() is not None)
    assert one.wait()["run_id"] == one.snap()["runs"][1]["id"]


@pytest.mark.parametrize("hours", [30.0, None])
def test_no_time_near_enough_none_is_waited_for(plan, hours, monkeypatch):
    def unknown(one):
        if hours is None:
            one.used = None

    one = plan(WORKED, hours=hours or 2.0, before=unknown)
    if hours is not None:
        assert one.wait() is None
        assert one.offers()["same"] is False  # (it would only meet the limit again)
        assert one.go_on().status_code == 409
    else:  # (what was read before is all there is: 90% of it used)
        assert one.wait() is None
        assert one.offers()["same"] is True


@pytest.mark.parametrize("how", ["cancel", "message", "stop", "archive", "model"])
def test_what_ends_the_wait(plan, how, monkeypatch):
    one = plan([*WORKED, text("to your message")])
    assert one.wait() is not None
    one.used = 3
    if how == "cancel":
        stays_up = one.client.app.state.runner.stays_up
        assert stays_up() is True
        assert one.client.delete(one.url).status_code == 204
        assert stays_up() is False  # (this computer may sleep again)
    elif how == "message":
        said = {"content": "how far is it?"}
        one.client.post(f"/api/conversations/{one.cid}/messages", json=said)
        settled(one.client, one.cid)
    elif how == "stop":
        assert one.client.post("/api/hold").status_code == 200
    else:
        body = {"archived": True} if how == "archive" else {"provider_id": one.ids["Fast"]}
        assert one.client.patch(f"/api/conversations/{one.cid}", json=body).status_code == 200
    before = one.runs()
    assert one.wait() is None
    one.look(3, monkeypatch)
    assert one.runs() == before
    assert not any(woken for _status, woken in before)


def test_a_restart_forgets_the_wait_and_go_on_is_there(plan, monkeypatch):
    one = plan([*WORKED, text("all written")])
    one.client.app.state.runner._limit_waits.clear()  # (in memory alone)
    one.look(3, monkeypatch)
    assert one.runs() == [("failed", False)]
    full(one, 3)
    assert one.offers()["same"] is True
    assert one.go_on().status_code == 204
    settled(one.client, one.cid)
    assert one.runs() == [("failed", False), ("completed", True)]
    assert "You pressed Go on." in one.lines()
    assert "they pressed Go on" in str(one.model.calls[-1])


def test_go_on_while_it_is_still_full_waits_again(plan):
    one = plan(WORKED)
    one.client.delete(one.url)
    assert one.wait() is None
    assert one.go_on().status_code == 204
    assert one.wait()["cut"] is True
    assert one.runs() == [("failed", False)]


def test_go_on_with_another_model_changes_the_chats(plan):
    one = plan(WORKED, before=lambda one: one.ids.update(Pilot=strong(one, "Pilot")))
    pilot = ScriptedModel([text("taken up")], model_id="pilot-best")
    one.client.app.state.providers.named["Pilot"] = pilot
    first = one.offers()["first"]
    assert first == {"provider_id": one.ids["Pilot"], "provider": "Pilot", "model": "pilot-best"}
    refused = one.go_on(provider_id=one.ids["Pilot"], model="pilot-best", shown_level="full_auto")
    assert refused.status_code == 204, refused.text
    settled(one.client, one.cid)
    snap = one.snap()
    assert snap["conversation"]["provider_id"] == one.ids["Pilot"]
    assert snap["conversation"]["model_id"] == "pilot-best"
    assert (one.runs(), snap["plan_wait"]) == ([("failed", False), ("completed", True)], None)
    assert "You went on with Pilot · pilot-best." in one.lines()
    assert "Write the answers" in str(pilot.calls[0])


def unranked(one, name, kind, **more):
    made = one.client.post("/api/providers", json={"name": name, "kind": kind, **more})
    assert made.status_code == 201, made.text
    one.ids[name] = made.json()["id"]


def claude_full(one):
    """An install on which nothing is ranked: the chat's Codex is the one at its limit."""
    one.client.patch(f"/api/providers/{one.ids['Codex']}", json={"models": []})
    unranked(one, "Claude", "claude_cli")
    unranked(one, "Pilot", "copilot_cli")
    for name in ("Claude", "Pilot"):
        reading(one.client, one.ids[name], 10)


def test_with_nothing_ranked_a_clis_default_is_offered_and_its_known_models(plan):
    one = plan(WORKED, before=claude_full)
    claude = ScriptedModel([text("taken up")], model_id="sonnet")
    one.client.app.state.providers.named["Claude"] = claude
    offers = one.offers()
    first = {"provider_id": one.ids["Claude"], "provider": "Claude", "model": None}
    assert offers["first"] == first  # (what a new chat there runs, not its list's first)
    more = [(row["provider"], row["model"]) for row in offers["more"]]
    assert {("Claude", "opus"), ("Claude", "haiku"), ("Pilot", None)} <= set(more)
    # (Copilot's account was never asked what it offers: GitHub's catalogue is not its own)
    assert [model for name, model in more if name == "Pilot"] == [None]
    assert not {"Codex", "Fast", "Paid Api"} & {name for name, _model in more}
    assert one.go_on(provider_id=one.ids["Claude"], model="no-such").status_code == 409
    assert one.go_on(provider_id=one.ids["Claude"]).status_code == 204
    settled(one.client, one.cid)
    conversation = one.snap()["conversation"]
    assert (conversation["provider_id"], conversation["model_id"]) == (one.ids["Claude"], None)
    assert one.runs() == [("failed", False), ("completed", True)]
    assert "You went on with Claude." in one.lines()


def test_codex_and_copilot_with_claude_full(team, monkeypatch, wait_run, project_dir):  # noqa: F811
    client, _local, _fast = team([])
    one = Plan(client, None, {name: row["id"] for name, row in team.providers.items()})
    client.headers["Origin"] = PAGE["Origin"]
    unranked(one, "Claude", "claude_cli")
    unranked(one, "Pilot", "copilot_cli", default_model="auto")
    met = ModelUnavailable("You have hit your limit")
    met.failure = ("rate_limited", datetime.now(UTC) + timedelta(hours=2))
    client.app.state.providers.named["Claude"] = ScriptedModel([met])

    async def no_word(*_args, **_more):
        raise RuntimeError("it does not say")

    monkeypatch.setattr(app.llm.limits, "claude_usage", no_word)
    for name in ("Codex", "Pilot"):
        reading(client, one.ids[name], 10)
    one.cid, run_id = begin(client, project_dir, provider_id=one.ids["Claude"])
    wait_run(client, one.cid, run_id)
    offers = one.offers()
    assert (offers["first"]["provider"], offers["first"]["model"]) == ("Codex", None)
    more = [(row["provider"], row["model"]) for row in offers["more"]]
    assert ("Pilot", "auto") in more
    assert any(name == "Codex" for name, _model in more)  # (its catalogue's)
    client.patch(f"/api/providers/{one.ids['Codex']}", json={"enabled": False})
    assert one.offers()["first"]["model"] == "auto"
    reading(client, one.ids["Pilot"], 100, credits={"has_credits": True})
    client.app.state.providers.limits._kept.clear()
    assert one.offers()["first"] is None


def test_one_ranked_and_one_not(plan):
    def both(one):
        claude_full(one)
        one.ids["Ranked"] = strong(one, "Ranked", "agy_cli", mode="native")

    offers = plan(WORKED, before=both).offers()
    assert offers["first"]["model"] == "ranked-best"  # (the user's ranking goes first)
    assert offers["more"][0] == {**offers["more"][0], "provider": "Claude", "model": None}


def test_what_is_never_offered(plan):
    def others(one):
        one.ids["Codex two"] = strong(one, "Codex two", "codex_cli", sign_in="koloni")
        one.ids["Full"] = strong(one, "Full")
        reading(one.client, one.ids["Full"], 100, credits={"has_credits": True})
        paid = {"base_url": "https://api.example.com/v1", "api_key": "sk-x"}
        one.ids["Dear"] = strong(one, "Dear", "openai_compat", **paid)
        tiers = [{"name": "haiku", "tier": "fast"}]
        body = {"name": "Small", "kind": "claude_cli", "models": tiers}
        one.ids["Small"] = one.client.post("/api/providers", json=body).json()["id"]

    one = plan(WORKED, before=others)
    offers = one.offers()
    assert offers["first"] is None  # (no cheap one is put forward)
    given = {row["provider_id"] for row in offers["more"]}
    assert one.ids["Small"] in given
    for name in ("Codex", "Codex two", "Full", "Dear", "Fast", "Paid Api"):
        assert one.ids[name] not in given, name
    for name in ("Codex two", "Full", "Dear"):
        sent = one.go_on(provider_id=one.ids[name], model=f"{name.lower()}-best")
        assert sent.status_code == 409, name
    assert one.runs() == [("failed", False)]


def test_a_press_is_the_pages_and_at_the_level_it_showed(plan):
    one = plan(WORKED, mode="full_access")
    for send in (one.client.post, one.client.delete):
        extra = {"json": {}} if send == one.client.post else {}
        assert send(one.url, headers={"Origin": "http://evil.example"}, **extra).status_code == 403
    assert one.go_on(shown_level="full_auto").status_code == 409
    assert one.runs() == [("failed", False)]


def test_a_press_gives_no_leave(plan):
    one = plan([*WORKED, text("all written")])
    full(one, 3)
    assert one.go_on().status_code == 204
    settled(one.client, one.cid)
    with one.client.app.state.session_factory() as session:
        woken = session.get_one(Run, one.snap()["runs"][1]["id"])
        assert (woken.by_user, woken.users_click, woken.woken) == (False, False, True)
        lead = Ctx(
            run_id=woken.id,
            cid=one.cid,
            root=".",
            agent_id="x",
            role="Orchestrator",
            tools=(),
            depth=0,
        )
        assert one.client.app.state.runner._push_turn(session, lead) != woken.id


def test_another_failure_waits_for_nothing(plan):
    one = plan([step(call("update_plan", LIST, "p1")), ModelUnavailable("Codex exited: boom")])
    assert one.wait() is None
    assert one.offers() == {"same": False, "first": None, "more": []}
    assert one.go_on().status_code == 409


def test_one_paid_for_by_use_is_never_gone_on_with_by_itself(team, wait_run, project_dir):  # noqa: F811
    met = ModelUnavailable("model server returned 429")
    met.failure = ("rate_limited", datetime.now(UTC) + timedelta(hours=1))
    client, _local, _fast = team([], [met])
    fast = team.providers["Fast"]["id"]
    cid, run_id = begin(client, project_dir, provider_id=fast, model_id="quick")
    snap = wait_run(client, cid, run_id)
    (lead,) = snap["agents"]
    assert lead["failure"] == "rate_limited" and lead["failure_resets_at"]
    settled(client, cid)
    assert client.get(f"/api/conversations/{cid}").json()["plan_wait"] is None
    # (yours to press: the chat's own model is your choice)
    assert client.get(f"/api/conversations/{cid}/go-on").json()["same"] is True


def test_over_the_token_limit_it_does_not_go_on_and_says_so(plan, monkeypatch):
    one = plan(WORKED)
    one.used = 3
    monkeypatch.setattr(one.client.app.state.runner, "_wake_bound", lambda *_: "its token limit")
    one.look(2.2, monkeypatch)
    assert one.runs() == [("failed", False)]
    assert "The work did not go on by itself: it is over its token limit." in one.lines()


def test_reports_that_found_the_plan_full_wake_it_then(plan, monkeypatch, wait_run, project_dir):
    ready(project_dir)  # (a repository: its agent has a branch, and is not waited for)
    gate = Gate()
    one = plan([text("hello")])
    # (an agent outlives the answer of an API model; then the chat goes to Codex, which is full)
    lead = [step(bg("Coder", "do A", "s1")), text("at work")]
    one.local.by_agent = {"Lead": lead, "Coder": [gate.step(text("A is fine"))]}
    listed = one.client.get("/api/providers").json()
    (local,) = [row["id"] for row in listed if row["name"] == "Local"]
    chat = f"/api/conversations/{one.cid}"
    one.client.patch(chat, json={"provider_id": local})
    sent = one.client.post(f"{chat}/messages", json={"content": "do A"}).json()
    wait_run(one.client, one.cid, sent["run"]["id"])
    until_true(lambda: sent["run"]["id"] in one.client.app.state.runner._answer_over)
    one.client.patch(chat, json={"provider_id": one.ids["Codex"], "model_id": "astra"})
    full(one, 100)
    one.model.steps = [text("read it")]
    gate.release()
    until_true(lambda: one.wait() is not None)
    assert one.wait()["cut"] is False
    assert not any("Reports wait" in line for line in one.lines())  # (the page says it: the wait)
    one.used = 3
    one.look(2.2, monkeypatch)
    until_true(lambda: one.runs()[2:] == [("completed", True)], 10)
    assert "Codex's plan is back, so the work goes on." in one.lines()
    assert "Message from Coder (" in str(one.model.calls[-1])
    assert "there is room again" not in str(one.model.calls[-1])


def test_it_is_looked_at_again_and_again(client, monkeypatch):
    runner, looked = client.app.state.runner, []

    async def look():
        looked.append(1)

    async def watch():
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(runner.watch_plans(), scaled(0.3))

    monkeypatch.setattr(plan_wait, "LOOK_SECONDS", 0.01)
    monkeypatch.setattr(runner, "look_at_waits", look)
    asyncio.run(watch())
    assert len(looked) >= 2


def test_what_is_told_stays_short():
    assert all(len(one) <= 350 for one in told.LIMIT_OVER.values())


def test_claude_code_natively_goes_on_after_its_limit(
    native_claude,  # noqa: F811
    wait_run,
    project_dir,
    tmp_path,
    monkeypatch,
):
    event = {"type": "rate_limit_event", "rate_limit_info": REJECTED}
    client, claude = native_claude([{"emit": event}, {"fail": "You have hit your limit"}])

    async def no_word(*_args, **_more):
        raise RuntimeError("it does not say")

    monkeypatch.setattr(app.llm.limits, "claude_usage", no_word)
    cid, run_id = start(client, project_dir, claude, "full_auto")
    wait_run(client, cid, run_id, timeout=30)
    until_true(lambda: client.get(f"/api/conversations/{cid}").json()["plan_wait"])
    script = {"record": str(tmp_path / "r2.json"), "script": [{"say": "all written"}]}
    (tmp_path / "plan.json").write_text(json.dumps(script), encoding="utf-8")
    monkeypatch.setattr(plan_wait, "now", lambda: now() + timedelta(hours=1, minutes=2))
    client.portal.call(client.app.state.runner.look_at_waits)
    snap = settled(client, cid, 30)
    assert [(r["status"], r["woken"]) for r in snap["runs"]] == [
        ("failed", False),
        ("completed", True),
    ]
    assert "there is room again" in (tmp_path / "r2.json").read_text(encoding="utf-8")
