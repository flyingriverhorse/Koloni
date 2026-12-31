"""What a CLI says of its context, its tokens and its cost stays on its agent's record after its turn
(k-token), in the shapes measured on 22 Dec 2026 with one short turn of each real CLI."""

import asyncio
import json
from dataclasses import replace
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from app.agent import AgentRunner
from app.api.usage import month_spend
from app.db.models import Agent
from app.db.settings_models import app_settings
from app.llm.context_fill import KEPT_TOTALS, claude_since, last_fill, list_cost, list_made
from app.llm.model_native import CodexNativeClient
from app.llm.model_session import SessionResult
from tests.test_claude_native import claude_app  # noqa: F401  (a fixture)
from tests.test_claude_native import start as claude_start
from tests.test_copilot_agent import copilot_native  # noqa: F401  (a fixture)
from tests.test_copilot_agent import start as copilot_start
from tests.test_native_agent import native_app  # noqa: F401  (a fixture)
from tests.test_native_agent import start as codex_start
from tests.test_questions import OWN
from tests.test_usage import usage

# Copilot's: a checkpoint with no accountingSnapshot, each call's own usage, its session's size.
CHECKPOINT = {
    "totalNanoAiu": 602273000,
    "totalPremiumRequests": 1,
    "modelCacheState": {},
    "promptCacheBreakState": {},
}
CALL = {
    "inputTokens": 8850,
    "outputTokens": 54,
    "cacheReadTokens": 3236,
    "cacheWriteTokens": 5611,
    "reasoningTokens": 40,
    "cost": 1.0,
}
SIZE = {"tokenLimit": 272000, "currentTokens": 8942}
# Claude Code's: its answer to `get_context_usage`, and its result.
FILL = {"totalTokens": 21235, "maxTokens": 400000, "rawMaxTokens": 400000, "percentage": 5}
HAIKU = {"costUSD": 0.00180781, "contextWindow": 400000, "costBasis": "list"}
COST = {"total_cost_usd": 0.00180781, "modelUsage": {"claude-haiku-5-5": HAIKU}}


@pytest.fixture
def wait_run(wait_run):
    """Every turn here starts a stand-in CLI: more than the usual five seconds under load."""
    return lambda client, cid, run_id, timeout=30.0: wait_run(client, cid, run_id, timeout)


def the_lead(snap):
    assert snap["runs"][-1]["status"] == "completed", snap["runs"][-1]["error"]
    return snap["agents"][-1]


def held(agent):
    return agent["cli_context_used"], agent["cli_context_window"]


def opened(client, run_id, **more):
    """One more agent of the turn on record, that has said nothing."""
    with client.app.state.session_factory() as session:
        agent = Agent(run_id=run_id, role_name="Old", tools=[], **more)
        session.add(agent)
        session.commit()
        return agent.id


def test_copilots_tokens_and_context_are_on_record_with_no_snapshot_a_turn_at_a_time(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider = copilot_native(
        [{"event": "assistant.usage", "data": CALL}, {"say": "OK"}],
        usage=[CHECKPOINT],
        call_usage=CALL,
        usage_info=[SIZE],
    )
    cid, run_id = copilot_start(client, project_dir, provider)
    lead = the_lead(wait_run(client, cid, run_id))
    assert (lead["input_tokens"], lead["output_tokens"]) == (17700, 108)  # (its two calls')
    assert (lead["cache_read_tokens"], lead["cache_write_tokens"]) == (6472, 11222)
    assert (lead["nano_aiu"], lead["premium_requests"]) == (602273000, 1)
    assert held(lead) == (8942, 272000) and lead["context_window"] == 272000
    # its one spend, said in both units, is counted in one
    (row,) = usage(client)["by_model"]
    assert (row["nano_aiu"], row["premium_requests"]) == (602273000, None)
    # an API's Orchestrator that goes on from it takes no size from its added up tokens in
    runner = client.app.state.runner
    later = SimpleNamespace(agent_id=opened(client, run_id), continues_id=lead["id"])
    assert runner._sent_before(later) is None
    with client.app.state.session_factory() as session:
        session.get_one(Agent, lead["id"]).provider_mode = "step"
        session.commit()
    assert runner._sent_before(later) == 17700  # (one step's: what it held)
    with client.app.state.session_factory() as session:
        session.get_one(Agent, lead["id"]).provider_mode = "native"
        session.delete(session.get_one(Agent, later.agent_id))
        session.commit()
    # the same session goes on: its calls of this turn alone
    sent = client.post(f"/api/conversations/{cid}/messages", json={"content": "again"}).json()
    lead = the_lead(wait_run(client, cid, sent["run"]["id"]))
    assert (lead["input_tokens"], lead["output_tokens"]) == (17700, 108)


def test_codexs_context_is_on_record_after_its_turn_and_not_as_the_window_koloni_compacts_against(
    native_app,
    wait_run,
    project_dir,  # noqa: F811
    monkeypatch,
):
    # (Its session kept nowhere, as on a model server of the user's own: the case that lost it.)
    monkeypatch.setattr(CodexNativeClient, "resumes", False)
    client, provider, _ = native_app([{"context": 12457, "window": 258400}, {"say": "done"}])
    cid, run_id = codex_start(client, project_dir, provider)
    lead = the_lead(wait_run(client, cid, run_id))
    assert held(lead) == (12457, 258400)
    assert lead["context_window"] is None
    assert lead["list_cost"] is None  # (it says no amount: none is made up)


def test_a_cli_that_says_nothing_of_its_context_leaves_it_unknown(
    native_app,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider, _ = native_app([{"say": "done"}])
    cid, run_id = codex_start(client, project_dir, provider)
    assert held(the_lead(wait_run(client, cid, run_id))) == (None, None)


def test_claude_codes_context_and_its_own_amount_are_on_record_and_in_no_budget(
    claude_app,
    wait_run,
    project_dir,  # noqa: F811
):
    # (One step with no pause: its result comes before any answer about its context is read. As the
    # real one it stays after it, waiting on its input.)
    client, provider, _ = claude_app([{"say": "OK"}], context=FILL, more_result=COST, linger=True)
    cid, run_id = claude_start(client, project_dir, provider, "full_auto")
    lead = the_lead(wait_run(client, cid, run_id))
    assert held(lead) == (21235, 400000)
    assert lead["list_cost"] == pytest.approx(0.00180781)
    told = usage(client)
    (row,) = told["by_model"]
    assert (row["list_cost"], row["list_cost_at_least"]) == (pytest.approx(0.00180781), False)
    price = {"model_id": row["model_id"], "input": 3, "output": 15, "currency": "USD"}
    assert client.put("/api/prices", json=price, headers=OWN).status_code == 200
    with client.app.state.session_factory() as session:
        app_settings(session).monthly_budget = 0.001
        session.commit()
        month = month_spend(session)
    assert (month["spent"], month["over"]) == (0, False)
    # called back and cut short: what it said first is the least it cost
    with client.app.state.session_factory() as session:
        session.get_one(Agent, lead["id"]).cut_short = True
        session.commit()
    assert usage(client)["by_model"][0]["list_cost_at_least"] is True
    with client.app.state.session_factory() as session:
        session.get_one(Agent, lead["id"]).cut_short = False
        session.commit()
    # one of before this was kept: the sum is then the least; a model of which none said any too, but
    # not another provider's, which says none ever
    ran = {"provider_mode": "native", "started_at": datetime.now(UTC)}
    opened(client, run_id, provider_name="Claude", model_id="silent", **ran)
    opened(client, run_id, provider_name="Codex", model_id="gpt", **ran)
    least = {one["model_id"]: one["list_cost_at_least"] for one in usage(client)["by_model"]}
    assert least == {row["model_id"]: False, "silent": True, "gpt": False}
    opened(client, run_id, provider_name="Claude", model_id=row["model_id"], **ran)
    told = usage(client)
    assert told["by_model"][0]["cost"] is None and told["by_day"][0]["cost"] is None
    assert told["by_model"][0]["list_cost_at_least"] is True


@pytest.mark.parametrize(
    "result",
    [
        {},
        {"total_cost_usd": 0.027},  # (filled in for a local model too: no word of whose prices)
        {**COST, "modelUsage": {"m": HAIKU, "n": {**HAIKU, "costBasis": "guess"}}},
        {**COST, "total_cost_usd": 0},
        {**COST, "total_cost_usd": True},
        {**COST, "total_cost_usd": float("nan")},
        {**COST, "total_cost_usd": "0.1"},
    ],
)
def test_an_amount_not_said_to_be_by_list_prices_is_none(result):
    assert list_cost(result) is None
    assert list_cost(COST) == 0.00180781


def costs(turns, spent=None):
    """What each turn of one session costs: (total said, output its models wrote, output of it this
    run's) a turn, each told what the one before it kept (`spent`: the first; None: a new session)."""
    found = []
    for total, made, own in turns:
        left = SessionResult(1, own, session={"id": "s"}, list_cost=total, list_made=(made, own))
        result = claude_since(left, spent)
        # not kept (its turn outran a call): its cost is its own all the same
        unkept = claude_since(replace(left, session=None), spent)
        assert (unkept.list_cost, unkept.session) == (result.list_cost, None)
        found.append(result.list_cost)
        spent = json.loads(json.dumps(result.session))["spent"]  # (as its agent's record has it)
    return found


@pytest.mark.parametrize(
    ("turns", "own"),
    [
        # Two live chats (Opus, Session; the tokens are made up): the third carries the first alone.
        ([(0.1652, 50, 50), (0.3003, 90, 40), (0.2460, 80, 30)], [0.1652, 0.1351, 0.0808]),
        ([(0.4500, 50, 50), (0.9426, 90, 40), (0.6302, 80, 30)], [0.4500, 0.4926, 0.1802]),
        # and one after it that carries the third, with what that carried
        (
            [(0.1652, 50, 50), (0.3003, 90, 40), (0.2460, 80, 30), (0.3460, 100, 20)],
            [0.1652, 0.1351, 0.0808, 0.1],
        ),
        # Measured 31 Dec 2026 on haiku, three processes: each carries all before it.
        ([(0.41949, 12, 12), (0.45772, 20, 8), (0.47685, 24, 4)], [0.41949, 0.03823, 0.01913]),
        # Nothing carried, as most live ones; equal answers and equal totals too.
        ([(0.1, 6, 6), (0.05, 6, 6), (0.1, 6, 6)], [0.1, 0.05, 0.1]),
        # Two wrote as much: which is carried is not said - the lesser is taken off, never too much.
        ([(0.1, 6, 6), (0.05, 6, 6), (0.2, 10, 4)], [0.1, 0.05, 0.15]),
        # Compacted in the turn (its tokens in no `usage`): alone its total is its own; one that
        # carries too keeps what it carried; the next takes off that turn's whole total.
        ([(0.1, 50, 50), (0.4785, 940, 40)], [0.1, 0.4785]),
        ([(0.1, 50, 50), (0.5785, 990, 40), (0.6, 995, 5)], [0.1, 0.5785, 0.0215]),
        # A total under the one it seems to carry carries it not: never below nothing.
        ([(0.4, 4, 4), (0.3, 8, 4)], [0.4, 0.3]),
        # What one turn did not say is not known; nor is the next's, where it may carry that.
        ([(0.4, 4, 4), (None, None, 4), (0.5, 8, 4), (0.7, 99, 4)], [0.4, None, 0.1, None]),
        ([(0.4, None, 4), (0.5, None, 4), (0.6, 9, None)], [0.4, None, None]),
    ],
)
def test_a_turn_costs_its_total_less_the_earlier_one_it_carries(turns, own):
    assert costs(turns) == [None if one is None else pytest.approx(one) for one in own]


@pytest.mark.parametrize("kept", [{}, {"list_cost": 0.4, "made": 4}])
def test_in_a_session_kept_with_no_totals_only_a_turn_that_carries_nothing_is_known(kept):
    # (As one kept before KOLONİ kept them. Later turns may carry those before too.)
    told = [(0.5, 9, 4), (0.2, 4, 4), (0.6, 13, 4), (0.9, 40, 4)]
    assert costs(told, kept) == [None, 0.2, pytest.approx(0.1), None]


def test_a_long_session_keeps_its_last_totals_and_that_there_were_more():
    result, spent = SessionResult(1, 1, session={"id": "s"}), None
    for number in range(1, KEPT_TOTALS + 20):
        said = replace(result, list_cost=float(number), list_made=(number * 10, number * 10))
        spent = claude_since(said, spent).session["spent"]
    assert len(spent["totals"]) == KEPT_TOTALS + 1 and spent["totals"].count([None, None]) == 1
    # one carrying a total no longer kept: not known; one still kept: its part
    lost = replace(result, list_cost=2.0, list_made=(11, 1))
    assert claude_since(lost, spent).list_cost is None
    last = replace(result, list_cost=KEPT_TOTALS + 20.0, list_made=((KEPT_TOTALS + 19) * 10 + 1, 1))
    assert claude_since(last, spent).list_cost == 1


def test_the_tokens_behind_a_total_are_all_its_models_or_not_known():
    models = {"m": {"outputTokens": 4}, "n": {"outputTokens": 3}}
    assert list_made({"modelUsage": models}) == 7
    assert list_made({"modelUsage": {**models, "o": {}}}) is None
    assert list_made({}) is None


@pytest.mark.anyio
async def test_a_cli_that_ends_or_answers_nothing_of_its_context_holds_nothing_up():
    said = []

    async def send(message):
        said.append(message)

    async def on_item(_phase, item):
        raise AssertionError(item)

    ended, silent = asyncio.StreamReader(), asyncio.StreamReader()
    ended.feed_data(b'not json\n{"type": "control_response", "response": 3}\n')
    ended.feed_eof()
    replies: dict[str, asyncio.Future] = {}
    await last_fill(ended, send, replies, "context_last", on_item)
    await asyncio.wait_for(last_fill(silent, send, replies, "context_last", on_item), 30)
    await asyncio.sleep(0)  # (its ask is let go of)
    assert len(said) == 2 and replies == {}


def test_only_the_fill_goes_on_record_never_a_plan_alone():
    runner, kept = AgentRunner.__new__(AgentRunner), []
    runner._set_agent = lambda *_args, **fields: kept.append(fields)
    ctx = type("C", (), {"cid": "c", "agent_id": "a"})()
    runner._keep_fill(ctx, None)
    assert kept == []
    runner._keep_fill(ctx, {"used": 0, "window": 10})
    assert kept == [{"cli_context_used": 0, "cli_context_window": 10}]
