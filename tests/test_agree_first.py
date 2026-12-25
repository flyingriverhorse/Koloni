"""Planning by the user's own words (0.2.3): agree_first puts the Orchestrator's plan on the card a
plan turn's waits on, or turns the chat's Spec and plan on. The model reads the words; KOLONİ holds
who may, and what an answer may do once its plan waits."""

import json
from types import SimpleNamespace

import pytest

from app.agent.planning_mixin import HELD, ON_ITS_CARD, SPEC_ON, PlanningMixin
from app.db.models import Agent, Run
from app.toolbox.tools_at_work import AGREE_PROMPT
from tests.test_chat_flow import text
from tests.test_claude_native import (
    WRITE,
    claude_app,  # noqa: F401  (a fixture)
    hello,
    hooked,
    reasons,
)
from tests.test_native_agent import start
from tests.test_plain_chat_scenarios import plain, say
from tests.test_session_resume import (
    chat,  # noqa: F401  (a fixture)
    native,  # noqa: F401  (a fixture)
    users_home,  # noqa: F401  (a fixture)
)
from tests.test_spawn import begin, call, spawn, step
from tests.test_spec_and_plan import OWN, SAID, WAYS, switch

PLAN = "1. Add the export\n2. Test it"
CARD = {"way": "plan", "plan": PLAN}


def offered(model):
    return ["agree_first" in names for names in _names(model)]


def _names(model):
    return [[tool["function"]["name"] for tool in tools or []] for tools in model.tool_args]


def said_by(snap, name="agree_first"):
    return [(one["status"], one["result"]) for one in snap["tool_calls"] if one["name"] == name]


def test_way_plan_waits_on_the_card_and_the_answer_changes_nothing_more(
    make_client, wait_run, project_dir
):
    client, model = make_client(
        {
            "Lead": [
                step(call("agree_first", CARD, "a")),
                step(
                    call("write_file", {"path": "made.txt", "content": "x"}, "w"),
                    call("spawn_agent", {"role": "Coder", "task": "build it"}, "s"),
                    call("list_dir", {}, "l"),
                ),
                text("The plan is on its card."),
                step(call("write_file", {"path": "made.txt", "content": "x"}, "w2")),
                text("Done."),
            ]
        }
    )
    cid, run_id = begin(client, project_dir, content="add an export, but let me see a plan first")
    snap = wait_run(client, cid, run_id)
    (run,) = snap["runs"]
    assert (run["status"], run["plan_turn"]) == ("completed", False)
    assert (run["plan"]["text"], run["plan"]["status"]) == (PLAN, "proposed")
    assert run["plan"]["model_id"] == run["model_id"]
    assert said_by(snap) == [("succeeded", ON_ITS_CARD)]
    for name in ("write_file", "spawn_agent"):
        ((status, result),) = said_by(snap, name)
        assert status != "succeeded" and HELD in result, (name, status, result)
    assert said_by(snap, "list_dir")[0][0] == "succeeded"
    assert not (project_dir / "made.txt").exists()
    assert AGREE_PROMPT in model.calls[0][0]["content"]

    # Approved, as a plan turn's is: its work is a new answer that carries the plan, and may write.
    work = client.post(f"/api/runs/{run_id}/plan/approve", json={}, headers=OWN).json()["run_id"]
    snap = wait_run(client, cid, work)
    assert snap["runs"][0]["plan"]["status"] == "approved"
    assert PLAN in next(m["content"] for m in snap["messages"] if m["run_id"] == work)
    assert (project_dir / "made.txt").exists()
    # (a click started it: no words of the user's to read a wish to plan in)
    assert offered(model) == [True, True, True, False, False]
    assert AGREE_PROMPT not in model.calls[-1][0]["content"]


def test_way_spec_turns_spec_and_plan_on_and_says_how_at_once(make_client, wait_run, project_dir):
    client, model = make_client(
        [step(call("agree_first", {"way": "spec"}, "a")), text("What is it for?"), text("Fine.")]
    )
    cid, run_id = begin(client, project_dir, content="let's design this first")
    snap = wait_run(client, cid, run_id)
    assert snap["conversation"]["plan_first"] == "spec"
    ((status, result),) = said_by(snap)
    assert status == "succeeded" and result.startswith(SPEC_ON) and SAID in result
    assert (snap["runs"][0]["plan"], snap["runs"][0]["plan_turn"]) == (None, False)
    # From then on its instructions say it in place of when to ask for it; off, the other way.
    (first, second) = [sent[0]["content"] for sent in model.calls]
    assert (SAID in first, AGREE_PROMPT in first) == (False, True)
    assert (SAID in second, AGREE_PROMPT in second) == (True, False)
    assert switch(client, cid, "off").status_code == 200
    wait_run(client, cid, say(client, cid, "just do it, don't ask"))
    last = model.calls[-1][0]["content"]
    assert (SAID in last, AGREE_PROMPT in last) == (False, True)


@pytest.mark.parametrize(
    ("args", "why"),
    [
        ({"way": "off"}, "way: plan or spec"),
        ({"way": "plan"}, "plan: the whole plan"),
        ({"way": "plan", "plan": " \n"}, "plan: the whole plan"),
        ({"way": "plan", "plan": "x" * 20_001}, "plan: the whole plan"),
    ],
)
def test_what_is_neither_way_or_no_plan_is_refused(make_client, wait_run, project_dir, args, why):
    client, _model = make_client([step(call("agree_first", args, "a")), text("Well.")])
    cid, run_id = begin(client, project_dir)
    snap = wait_run(client, cid, run_id)
    ((status, result),) = said_by(snap)
    assert status == "failed" and why in result
    assert snap["runs"][0]["plan"] is None and snap["conversation"]["plan_first"] == "off"


def test_with_an_agent_at_work_no_plan_waits_on_a_card(make_client, wait_run, project_dir):
    """Its report would start an answer after this one, whose plan could not be approved then."""
    client, _model = make_client([text("Hi."), step(call("agree_first", CARD, "a")), text("Well.")])
    cid, run_id = begin(client, project_dir)
    wait_run(client, cid, run_id)
    with client.app.state.session_factory() as session:
        lead = session.query(Agent).filter(Agent.run_id == run_id).one()
        at_work = {"run_id": run_id, "parent_agent_id": lead.id, "depth": 1, "status": "running"}
        session.add(Agent(name="Coder", role_name="Coder", tools=lead.tools, **at_work))
        session.commit()
    snap = wait_run(client, cid, say(client, cid, "a plan first, please"))
    ((status, result),) = said_by(snap)
    assert status == "failed" and result.startswith("error: Coder at work in this chat"), result
    assert snap["runs"][-1]["plan"] is None


def test_only_an_answer_to_the_users_own_message_in_a_project_has_it(
    make_client, wait_run, project_dir
):
    client, model = make_client(
        {"Lead": [spawn("Coder", "look"), text("Done."), text("Hi.")]}
        | {"Coder": [step(call("agree_first", CARD, "a")), text("Looked.")]}
    )
    cid, run_id = begin(client, project_dir)
    snap = wait_run(client, cid, run_id)
    ((status, _result),) = said_by(snap)
    assert status == "failed" and snap["runs"][0]["plan"] is None  # (a sub-agent named it)
    names = _names(model)
    assert ["agree_first" in one for one in names] == ["ask_advisor" in one for one in names]
    assert not any(AGREE_PROMPT in sent[0]["content"] for sent in model.calls_of["Coder"])
    # (nor with no folder)
    loose = plain(client)
    wait_run(client, loose, say(client, loose))
    assert "agree_first" not in _names(model)[-1]


@pytest.mark.parametrize(
    ("turn", "its"),
    [
        ({"by_user": True}, True),
        ({"by_user": True, "woken": True}, False),
        ({"by_user": True, "task_id": "t"}, False),
        ({"by_user": True, "plan_turn": True}, False),
        ({"users_click": True}, False),
        ({"woken": True}, False),
    ],
    ids=lambda one: " ".join(one) if isinstance(one, dict) else "",
)
def test_no_answer_but_the_messages_own_turns_planning_on(make_client, turn, its):
    client, _model = make_client([])
    session = SimpleNamespace(get_one=lambda _table, _id: Run(**turn))
    ctx = SimpleNamespace(
        run_id="r", root="/p", depth=0, answering=False, discussion=False, tools=["spawn_agent"]
    )
    assert client.app.state.runner._agree_open(session, ctx) is its


@WAYS
def test_every_cli_has_it_in_answer_to_the_users_words(chat, kind, native):  # noqa: F811
    told = json.dumps(AGREE_PROMPT)[1:-1]
    assert chat.stand.record()["stdin"].count(told) == 1
    chat.client.headers["Origin"] = OWN["Origin"]
    if (kind, native) != ("claude", True):  # (its stand-in makes no call to KOLONİ's server)
        way = "koloni" if kind == "codex" else "call"
        chat.stand.plan([{way: "agree_first", "args": CARD}, {"say": "It is on its card."}])
    snap = chat("show me a plan first")
    if (kind, native) != ("claude", True):
        assert said_by(snap) == [("succeeded", ON_ITS_CARD)]
        assert snap["runs"][-1]["plan"]["text"] == PLAN


def test_a_clis_own_write_is_refused_while_its_plan_waits(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
    monkeypatch,
):
    class Every(set):  # (its stand-in cannot call agree_first itself: every answer's plan waits)
        def __contains__(self, _run_id):
            return True

    monkeypatch.setattr(
        PlanningMixin, "_planning_init", lambda self: setattr(self, "_plan_waits", Every())
    )
    before = hello(project_dir)
    client, provider, _default = claude_app([WRITE, {"say": "On its card."}])
    cid, run_id = start(client, project_dir, provider)
    wait_run(client, cid, run_id)
    assert hooked(claude_app) == ["deny"] and HELD in reasons(claude_app)[0]
    assert hello(project_dir) == before
