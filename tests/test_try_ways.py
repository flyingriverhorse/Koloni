"""Candidates and Evolve in the user's plain words (0.2.3): try_ways starts, in the answer at work,
the round their command starts - the same checks, the same wish. The model reads the words; KOLONİ
holds which answer may start it, and how many."""

import json
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.agent import chat_candidates
from app.agent.words import APPROVED
from app.db.models import Conversation, Role, Run
from app.toolbox.tools_at_work import AGREE_PROMPT, WAYS_PROMPT
from tests.conftest import Gate, set_settings
from tests.test_agree_first import PLAN, said_by
from tests.test_candidates_evidence import _this_python_first  # noqa: F401  (a fixture: autouse)
from tests.test_chat_candidates import OWN, back, cards, coder, lead_saw, opened, said, send
from tests.test_chat_candidates import chat as in_git
from tests.test_chat_flow import text
from tests.test_outlive_scenarios import until_true
from tests.test_plain_chat_scenarios import plain, say
from tests.test_session_resume import (
    chat,  # noqa: F401  (a fixture)
    native,  # noqa: F401  (a fixture)
    users_home,  # noqa: F401  (a fixture)
)
from tests.test_spawn import begin, call, spawn, step
from tests.test_spec_and_plan import SAID, WAYS, switch
from tests.test_take_in_scenarios import needs_git


def ways(kind="candidates", count=None, id="w"):
    return call("try_ways", {"kind": kind, **({"count": count} if count is not None else {})}, id)


@needs_git
@pytest.mark.parametrize("kind", ["candidates", "evolve"])
@pytest.mark.parametrize("by", ["command", "words"])
def test_started_in_words_it_is_the_round_the_command_starts(
    make_client, wait_run, project_dir, by, kind
):
    gates = [Gate(), Gate()]
    client, model = make_client(
        {
            "Lead": [
                *([step(ways(kind, 2))] if by == "words" else []),
                opened(2),
                *[text("at work"), text("one back"), text("both back")],
            ],
            "Coder": coder(5, gates[0]),
            "Coder 2": coder(30, gates[1]),
        }
    )
    cid = in_git(client, project_dir)
    set_settings(client, evolve_rounds=3)
    run_id = say(client, cid, "try it two ways") if by == "words" else send(client, cid, kind, 2)
    snap = wait_run(client, cid, run_id, 30)
    (wish,) = chat_candidates._wishes(client.app.state.runner).values()
    rounds, target = (3, chat_candidates.TARGET) if kind == "evolve" else (1, None)
    assert (wish.kind, wish.most, wish.rounds, wish.target, wish.plans, len(wish.opened)) == (
        *(kind, 2, rounds, target, False, 2),
    )
    if by == "words":
        ((status, result),) = said_by(snap, "try_ways")
        assert status == "succeeded" and "2 (the user's number)" in result, result
        assert "with spawn_agent" in result and chat_candidates.NO_MEASURE_SET not in result
    for at, gate in enumerate(gates, 1):
        gate.wait_partial()
        back(client, cid, gate, at)
    assert "1. Coder 2 (score 30" in lead_saw(model)
    lines = said(client, cid)
    what = "Evolve" if kind == "evolve" else "Candidates"
    assert lines.count(f"{what} started by the Orchestrator.") == (by == "words")
    assert chat_candidates.ONE_ROUND_SAID not in lines
    assert any(line.startswith("KOLONİ's order of the 2 candidates") for line in lines), lines
    assert all(card.taken["measured"] for card in cards(client, cid).values())
    until_true(lambda: not chat_candidates._wishes(client.app.state.runner))  # (an evolve's too)


@needs_git
def test_with_no_measure_command_evolve_is_one_round_and_the_command_is_the_users_to_set(
    make_client, wait_run, project_dir
):
    client, _model = make_client([step(ways("evolve")), text("Shall I?")])
    cid = in_git(client, project_dir, measure=None)
    snap = wait_run(client, cid, say(client, cid, "keep at it until it is fast"), 30)
    ((status, result),) = said_by(snap, "try_ways")
    assert status == "succeeded" and chat_candidates.ONE_ROUND in result, result
    assert result.endswith(chat_candidates.NO_MEASURE_SET)
    assert said(client, cid)[:2] == [
        "Evolve started by the Orchestrator.",
        chat_candidates.ONE_ROUND_SAID,
    ]
    # (it opened none after all: the chat says so, as after the command)
    until_true(lambda: chat_candidates.NOT_OPENED in said(client, cid))
    until_true(lambda: not chat_candidates._wishes(client.app.state.runner))


@needs_git
@pytest.mark.parametrize(
    ("args", "why"),
    [
        ({"kind": "compare"}, "kind: candidates or evolve"),
        ({"kind": "candidates", "count": 1}, "count: a whole number, 2 or more"),
        ({"kind": "candidates", "count": True}, "count: a whole number, 2 or more"),
        ({"kind": "candidates", "count": "3"}, "count: a whole number, 2 or more"),
        ({"kind": "candidates", "count": 4}, chat_candidates.ABOVE_SETTINGS.format(n=4, most=3)),
    ],
)
def test_a_wrong_kind_or_number_starts_nothing(make_client, wait_run, project_dir, args, why):
    client, _model = make_client([step(call("try_ways", args, "w")), text("Well.")])
    cid = in_git(client, project_dir)
    snap = wait_run(client, cid, say(client, cid), 30)
    ((status, result),) = said_by(snap, "try_ways")
    assert status == "failed" and why in result, result
    assert said(client, cid) == [] and not chat_candidates._wishes(client.app.state.runner)


@needs_git
def test_a_second_start_in_one_answer_starts_nothing(make_client, wait_run, project_dir):
    client, _model = make_client([step(ways()), step(ways("evolve", id="w2")), text("Well.")])
    cid = in_git(client, project_dir)
    snap = wait_run(client, cid, say(client, cid), 30)
    ((first, _), (second, result)) = said_by(snap, "try_ways")
    assert (first, second) == ("succeeded", "succeeded") and "already" in result, result
    assert sum("started by the Orchestrator." in line for line in said(client, cid)) == 1


def test_a_folder_git_holds_no_branch_for_is_said(make_client, wait_run, project_dir):
    client, _model = make_client([step(ways()), text("Well.")])
    cid, run_id = begin(client, project_dir)
    snap = wait_run(client, cid, run_id)
    ((status, result),) = said_by(snap, "try_ways")
    assert status == "failed" and chat_candidates.NO_GIT in result, result


def test_only_the_orchestrator_in_a_project_has_it(make_client, wait_run, project_dir):
    client, model = make_client(
        {
            "Lead": [spawn("Coder", "look"), text("Done."), text("Hi."), text("Hi.")],
            "Coder": [step(ways()), text("Looked.")],
        }
    )
    cid, run_id = begin(client, project_dir)
    snap = wait_run(client, cid, run_id)
    ((status, _result),) = said_by(snap, "try_ways")  # (a sub-agent named it)
    assert status == "failed" and not chat_candidates._wishes(client.app.state.runner)
    names = [[tool["function"]["name"] for tool in tools or []] for tools in model.tool_args]
    assert ["try_ways" in one for one in names] == ["ask_advisor" in one for one in names]
    lead = [sent[0]["content"] for sent in model.calls_of["Lead"]]
    assert all(one.count(WAYS_PROMPT) == 1 for one in lead)
    assert not any(WAYS_PROMPT in sent[0]["content"] for sent in model.calls_of["Coder"])
    # With Spec and plan on it stands beside that text, which takes the place of when to plan.
    assert switch(client, cid, "spec").status_code == 200
    wait_run(client, cid, say(client, cid))
    told = model.calls[-1][0]["content"]
    assert (SAID in told, AGREE_PROMPT in told, WAYS_PROMPT in told) == (True, False, True)
    loose = plain(client)
    wait_run(client, loose, say(client, loose))
    assert WAYS_PROMPT not in model.calls[-1][0]["content"]


@pytest.mark.parametrize(
    ("turn", "its"),
    [
        ({"by_user": True}, True),
        ({"by_user": True, "woken": True}, False),
        ({"by_user": True, "task_id": "t"}, False),
        ({"by_user": True, "plan_turn": True}, False),
        ({"users_click": True}, False),  # (Change and redo's: no plan's work)
        ({"woken": True}, False),
    ],
    ids=lambda one: " ".join(one) if isinstance(one, dict) else "",
)
def test_no_answer_but_the_messages_own_starts_it(make_client, project_dir, turn, its):
    client, _model = make_client([])
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    ctx = SimpleNamespace(
        run_id="r", root="/p", depth=0, answering=False, discussion=False, tools=["spawn_agent"]
    )
    with client.app.state.session_factory() as session:
        session.add(Run(id="r", conversation_id=cid, status="completed", **turn))
        session.commit()
        assert client.app.state.runner._ways_open(session, ctx) is its


@needs_git
def test_the_work_of_an_approved_plan_may_start_it(make_client, wait_run, project_dir):
    """The user approved the plan that says "three ways": its work is no message of theirs."""
    card = call("agree_first", {"way": "plan", "plan": PLAN}, "a")
    client, model = make_client([step(card), text("On its card."), step(ways()), text("Done.")])
    cid = in_git(client, project_dir)
    run_id = say(client, cid, "try it three ways, a plan first")
    wait_run(client, cid, run_id, 30)
    work = client.post(f"/api/runs/{run_id}/plan/approve", json={}, headers=OWN).json()["run_id"]
    snap = wait_run(client, cid, work, 30)
    assert any(m["content"].startswith(APPROVED) for m in snap["messages"] if m["run_id"] == work)
    ((status, result),) = said_by(snap, "try_ways")
    assert status == "succeeded" and "with spawn_agent" in result, result
    assert "Candidates started by the Orchestrator." in said(client, cid)


def test_an_orchestrator_that_opens_no_agents_is_refused_as_the_command_is(
    make_client, project_dir
):
    client, _model = make_client([])
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    with client.app.state.session_factory() as session:
        lead = session.scalars(select(Role).where(Role.name == "Lead")).one()
        lead.tools = [tool for tool in lead.tools if tool != "spawn_agent"]
        session.commit()
        here = session.get_one(Conversation, cid)
        assert chat_candidates.refused(session, here, None) == chat_candidates.NO_SPAWN


@needs_git
def test_two_in_one_step_start_one_round(make_client, wait_run, project_dir):
    both = step(ways("candidates", 2, "w1"), ways("evolve", 2, "w2"))
    client, _model = make_client([both, text("x")])
    cid = in_git(client, project_dir)
    snap = wait_run(client, cid, say(client, cid), 30)
    done = said_by(snap, "try_ways")
    assert [status for status, _result in done] == ["succeeded"] * 2, done
    again = next(result for _status, result in done if "started: " not in result)
    assert again.startswith("The round is open in this answer already: "), again
    assert "with spawn_agent" in again, again
    assert sum("started by the Orchestrator." in line for line in said(client, cid)) == 1


@needs_git
@pytest.mark.parametrize("kind", ["candidates", "evolve"])
def test_called_after_the_users_own_command_it_is_a_quiet_yes(
    make_client, wait_run, project_dir, kind
):
    # Live (26 Dec 2026): luna and fusion call it after /candidates, and the chat showed a failure.
    client, _model = make_client([step(ways(kind, 2)), text("x")])
    cid = in_git(client, project_dir)
    snap = wait_run(client, cid, send(client, cid, kind, 2), 30)
    ((status, result),) = said_by(snap, "try_ways")
    assert status == "succeeded", result
    assert "open 2 (the user's number) of it at once with spawn_agent" in result, result
    assert not any("started by the Orchestrator" in line for line in said(client, cid))


@WAYS
def test_every_cli_has_it_and_is_told_why_not(chat, kind, native):  # noqa: F811
    told = json.dumps(WAYS_PROMPT)[1:-1]
    assert chat.stand.record()["stdin"].count(told) == 1
    if (kind, native) != ("claude", True):  # (its stand-in makes no call to KOLONİ's server)
        way = "koloni" if kind == "codex" else "call"
        args = {"kind": "candidates"}
        chat.stand.plan([{way: "try_ways", "args": args}, {"say": "It cannot be."}])
        ((status, result),) = said_by(chat("try it two ways"), "try_ways")
        assert status == "failed" and chat_candidates.NO_GIT in result, result
