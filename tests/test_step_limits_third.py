"""Step limits, slice 2, Task 3 (0.1.11): a role whose agents KOLONİ stopped twice in a turn -
going round in circles or moving nothing - is opened a third time only on the user's word: on the
spawn's own card, which the Lead never answers for them; where nobody can be asked, not at all."""

import asyncio
from collections import Counter
from types import SimpleNamespace

import pytest

from app.agent.limits_mixin import THIRD_ASKED, THIRD_REFUSED
from app.db import models
from app.toolbox import signs
from app.toolbox.tools import ToolError
from tests.conftest import Gate
from tests.test_b413 import fails
from tests.test_backlog_auto import until as until_true
from tests.test_chat_flow import text
from tests.test_lead_decides import held, lead_timers
from tests.test_parallel import until
from tests.test_spawn import begin, call, spawn, step
from tests.test_stuck import quiet  # noqa: F401  (a fixture)
from tests.test_team_requests_scenarios import agent

OWN = {"Origin": "http://127.0.0.1:8790"}


def circling():  # (stopped by the loop guard, then its last step)
    return [*fails(2 * signs.STOP_AT), text("read_file kept failing on gone.py")]


def spawned(snap, call_id):
    (found,) = [t for t in snap["tool_calls"] if t["provider_call_id"] == call_id]
    return found


def proposed(snap):
    return [a for a in snap["agents"] if a["status"] == "proposed"]


def test_the_third_opening_is_asked_on_its_card_and_a_yes_starts_the_count_again(
    make_client, wait_run, project_dir
):
    client, model = make_client(
        {
            "Lead": [
                spawn("Coder", id="s1"),  # (stopped)
                spawn("Coder", id="s2"),  # (one stop so far: opened, no card - stopped)
                spawn("Reviewer", id="s3"),  # (another role: no card)
                spawn("Coder", id="s4"),  # (the third: asked)
                spawn("Coder", id="s5"),  # (after the yes, its count starts again: no card)
                text("done"),
            ],
            "Coder": circling(),
            "Coder 2": circling(),
            "Reviewer": [text("looked: fine")],
            "Coder 3": [text("three")],
            "Coder 4": [text("four")],
        }
    )
    clock = held(client)  # (the Lead's timers for a card, held: none may be armed for this one)
    cid, run_id = begin(
        client,
        project_dir,
        mode="auto_edit",
        spawn_approval="never",
        when_away="lead",
        away_minutes=10,
    )
    snap = until(client, cid, lambda s: s["runs"][-1]["status"] == "waiting_approval", timeout=30)
    client.portal.call(asyncio.sleep, 0)  # (the card's own step is over: a Lead's timer is set)
    assert lead_timers(clock, 600.0) == []  # (the Lead never answers it for the user)
    (card,) = proposed(snap)
    assert card["name"] == "Coder 3" and card["chosen_why"] == THIRD_ASKED.format(role="Coder")
    assert agent(snap, "Reviewer")["status"] == "completed"
    assert client.post(f"/api/agents/{card['id']}/approve", headers=OWN).status_code == 200
    snap = wait_run(client, cid, run_id, timeout=30)
    assert [agent(snap, name)["status"] for name in ("Coder 3", "Coder 4")] == ["completed"] * 2
    assert spawned(snap, "s5")["status"] == "succeeded"


def test_its_card_keeps_the_reason_it_has_besides(make_client, wait_run, project_dir):
    paid = "X is paid per token, Y is not: the user says whether it is used"
    client, model = make_client(
        {
            "Lead": [spawn("Coder", id="s1"), spawn("Coder", id="s2"), spawn("Coder", id="s3")]
            + [text("done")],
            "Coder": circling(),
            "Coder 2": circling(),
            "Coder 3": [text("three")],
        }
    )
    runner = client.app.state.runner

    def paid_for(session, ctx, *_rest):  # (KOLONİ's move onto a paid provider: the third's)
        return paid if runner._stopped_roles.get(ctx.run_id, Counter())["coder"] >= 2 else None

    runner._paid_for = paid_for
    cid, run_id = begin(client, project_dir, mode="full_auto", spawn_approval="auto")
    snap = until(client, cid, proposed, timeout=30)
    (card,) = proposed(snap)
    assert card["chosen_why"] == f"{THIRD_ASKED.format(role='Coder')} {paid}"
    assert client.post(f"/api/agents/{card['id']}/approve", headers=OWN).status_code == 200
    assert agent(wait_run(client, cid, run_id, timeout=30), "Coder 3")["status"] == "completed"


def test_a_role_stopped_twice_is_not_opened_a_third_time_where_nobody_is_there(
    make_client, wait_run, project_dir
):
    third, last = Gate(), Gate()
    client, model = make_client(
        {
            "Lead": [
                spawn("Coder", id="s1"),
                spawn("Coder", id="s2"),
                third.step(spawn("Coder", id="s3")),
                last.step(text("did the rest myself")),
            ],
            "Coder": circling(),
            "Coder 2": circling(),
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto", spawn_approval="never")
    third.wait_partial()
    runner = client.app.state.runner
    lead = next(c for c in runner._ctxs.values() if c.run_id == run_id and not c.depth)
    # (a job nobody watches - a night's - for this one opening; its end is a turn's as any)
    runner._away_jobs[run_id] = lead.agent_id
    third.release()
    last.wait_partial()
    runner._away_jobs.pop(run_id)
    last.release()
    snap = wait_run(client, cid, run_id, timeout=30)
    third = spawned(snap, "s3")
    refused = f"error: {THIRD_REFUSED.format(role='Coder')}"
    assert (third["status"], third["result"]) == ("failed", refused)
    assert [a["name"] for a in snap["agents"]] == ["Lead", "Coder", "Coder 2"]  # (none parked)
    assert snap["questions"] == []


def test_the_count_is_the_turns_alone(make_client, wait_run, project_dir):
    client, model = make_client(
        {
            "Lead": [spawn("Coder", id="s1"), spawn("Coder", id="s2"), text("one")]
            + [spawn("Coder", id="s3"), text("two")],
            "Coder": [*circling(), text("a new turn's Coder")],  # (its name again, a new turn)
            "Coder 2": circling(),
        }
    )
    runner = client.app.state.runner
    cid, first = begin(client, project_dir, mode="full_auto", spawn_approval="never")
    wait_run(client, cid, first, timeout=30)
    # (gone with it - and every agent's stamp of its own clock)
    until_true(
        lambda: not (runner._stopped_roles or runner._koloni_stopped or runner._agent_stamps)
    )
    second = client.post(
        f"/api/conversations/{cid}/messages", json={"content": "again"}, headers=OWN
    )
    snap = wait_run(client, cid, second.json()["run"]["id"], timeout=30)
    third = spawned(snap, "s3")
    assert third["status"] == "succeeded" and not proposed(snap), (
        third["result"],
        [(a["name"], a["status"], a["error"]) for a in snap["agents"]],
    )


def test_who_is_asked_where(client):
    runner = client.app.state.runner
    lead = SimpleNamespace(run_id="r1", agent_id="a1")
    runner._stopped_roles["r1"] = Counter({"coder": 2, "tester": 1})
    assert runner._third_opening(lead, "c1", "Coder", recipe=False) == THIRD_ASKED.format(
        role="Coder"
    )
    assert runner._third_opening(lead, "c1", "Tester", recipe=False) == ""  # (once)
    assert runner._third_opening(lead, "c1", "Coder", recipe=True) == ""  # (a recipe's step)
    runner._away_jobs["r1"] = "a1"
    with pytest.raises(ToolError, match="not opened a third time while nobody is here"):
        runner._third_opening(lead, "c1", "Coder", recipe=False)
    runner._away_jobs.pop("r1")
    runner._stopped_roles.pop("r1")


# --- review of 1 Dec ----------------------------------------------------------------------------

PAID = "X is paid per token, Y is not: the user says whether it is used"


def test_a_no_to_the_third_opening_is_no_no_to_its_paid_provider(
    make_client, wait_run, project_dir
):
    # (L3: a no is the user's word on the provider only where nothing else asked the card)
    last = Gate()
    client, model = make_client(
        {
            "Lead": [spawn("Coder", id="s1"), spawn("Coder", id="s2"), spawn("Coder", id="s3")]
            + [last.step(text("done"))],
            "Coder": circling(),
            "Coder 2": circling(),
        }
    )
    runner = client.app.state.runner

    def paid_for(session, ctx, *_rest):
        return PAID if runner._stopped_roles.get(ctx.run_id, Counter())["coder"] >= 2 else None

    runner._paid_for = paid_for
    cid, run_id = begin(client, project_dir, mode="full_auto", spawn_approval="auto")
    (card,) = proposed(until(client, cid, proposed, timeout=30))
    assert card["chosen_why"] == f"{THIRD_ASKED.format(role='Coder')} {PAID}"
    assert client.post(f"/api/agents/{card['id']}/reject", headers=OWN).status_code == 200
    last.wait_partial()  # (the Lead heard the no; the turn goes on)
    words = dict(runner._paid_word)
    last.release()
    wait_run(client, cid, run_id, timeout=30)
    assert False not in words.values(), words


def test_one_stop_counts_once_and_kolonis_own_look_not_at_all(quiet):  # noqa: F811
    client, _cli, cid, run_id, coder = quiet()
    runner = client.app.state.runner
    why = f"{signs.CIRCLING}read_file failed 5 times"
    runner._koloni_stop(cid, coder, why)
    runner._koloni_stop(cid, coder, why)  # (a call beside the first, stopped again)
    assert runner._stopped_roles[run_id]["coder"] == 1
    with runner._factory() as session:  # (now KOLONİ's own look - a review - opened it)
        call_id = session.get_one(models.Agent, coder).tool_call_id
        session.get_one(models.ToolCall, call_id).provider_call_id = "koloni_proof_review"
        session.commit()
    runner._koloni_stopped.pop(coder)
    runner._koloni_stop(cid, coder, why)
    assert runner._stopped_roles[run_id]["coder"] == 1
    client.post(f"/api/runs/{run_id}/cancel")


def test_only_a_yes_to_the_third_openings_own_card_starts_its_count_again(client):
    runner = client.app.state.runner
    coder = SimpleNamespace(run_id="r1", role="Coder")
    runner._stopped_roles["r1"] = Counter({"coder": 2})
    runner._third_heard(coder, True, None)  # (a card asked for something else, approved later)
    runner._third_heard(coder, True, "the opener's own why")
    runner._third_heard(coder, False, THIRD_ASKED.format(role="Coder"))
    assert runner._stopped_roles["r1"]["coder"] == 2
    runner._third_heard(coder, True, f"{THIRD_ASKED.format(role='Coder')} {PAID}")
    assert runner._stopped_roles["r1"]["coder"] == 0
    runner._stopped_roles.pop("r1")


def test_the_turns_count_is_dropped_however_its_door_shuts(client):
    runner = client.app.state.runner
    runner._stopped_roles["r1"] = Counter({"coder": 2})

    def fails_here(run_id):
        raise RuntimeError("a note could not be read")

    runner._told_lead_unread = fails_here
    runner._shut_door("r1", None)  # (it never raises: its failure is logged)
    assert "r1" not in runner._stopped_roles


def test_an_agent_messaged_on_and_stopped_again_counts_again(make_client, wait_run, project_dir):
    # (second review: set to work again by a message, its next stop is a new one - not the first
    # one's double)
    client, model = make_client(
        {
            "Lead": [
                spawn("Coder", id="s1"),  # (stopped: 1)
                step(call("message_agent", {"to": "Coder", "message": "try again"}, "m1")),
                spawn("Coder", id="s3"),  # (stopped again on its reply turn: 2 - asked)
                text("done"),
            ],
            "Coder": [*circling(), *circling()],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto", spawn_approval="never")
    (card,) = proposed(until(client, cid, proposed, timeout=30))
    assert card["chosen_why"] == THIRD_ASKED.format(role="Coder"), card
    assert client.post(f"/api/agents/{card['id']}/reject", headers=OWN).status_code == 200
    snap = wait_run(client, cid, run_id, timeout=30)
    replied = spawned(snap, "m1")
    assert replied["result"].startswith("Coder could not reply: stopped going round"), replied
