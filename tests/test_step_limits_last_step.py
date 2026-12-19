"""Step limits, slice 2, Task 4 (0.1.11): an agent the loop guard stops takes one last step, with no
tools and a time limit, to say what it did and what is left - in KOLONİ's loop and in a CLI session.
None after the idle clock's stop, a Stop, a limit, its provider's failure, nor for a native CLI or
the Orchestrator. However its last step goes, it ends as the stop says: failed, with why."""

import asyncio
import json
from types import SimpleNamespace

from app.agent import limits_mixin
from app.agent.limits_mixin import LAST_STEP, ROLE_TOKENS, TRY_ANOTHER_WAY
from app.agent.living_mixin import USERS_STOP
from app.config import load_settings
from app.llm.model_client import ModelUnavailable, OwnStop
from app.main import create_app
from app.toolbox import signs
from tests.conftest import Gate
from tests.fakes import ScriptedModel
from tests.kept_helpers import agent
from tests.keyed import TestClient
from tests.test_b413 import GONE, fails, lead_heard
from tests.test_backlog_auto import until as until_true
from tests.test_chat_flow import text
from tests.test_parallel import until
from tests.test_spawn import begin, call, role_id, spawn, step
from tests.test_stuck import quiet, quiet_spell  # noqa: F401  (`quiet`: a fixture)

OWN = {"Origin": "http://127.0.0.1:8790"}
SAID = "I read gone.py ten times and it is not there; left: find where it went."
TOLD = "KOLONİ stopped you: "  # (LAST_STEP's first words)


def of_the(model, name):
    """(what was sent, the tools offered) of each request of the agent named `name`."""
    return [
        (sent, tools)
        for sent, tools in zip(model.calls, model.tool_args, strict=True)
        if f"Your name here is {name}." in str(sent[0]["content"])
    ]


def circling_coder(make_client, project_dir, last):
    client, model = make_client(
        {"Lead": [spawn("Coder"), text("the Coder could not")], "Coder": [*fails(10), last]}
    )
    return client, model, *begin(client, project_dir, mode="full_auto", spawn_approval="never")


# --- KOLONİ's own loop ---------------------------------------------------------------------------


def test_its_last_step_has_no_tools_and_what_it_says_is_its_last_word(
    make_client, wait_run, project_dir
):
    client, model, cid, run_id = circling_coder(make_client, project_dir, text(SAID))
    snap = wait_run(client, cid, run_id, timeout=30)
    coder = agent(snap, "Coder")
    assert (coder["status"], coder["error"].startswith(signs.CIRCLING)) == ("failed", True), coder
    asked = of_the(model, "Coder")
    assert len(asked) == 2 * signs.STOP_AT + 1
    (sent, tools) = asked[-1]
    assert tools is None and all(one is not None for _sent, one in asked[:-1])
    assert LAST_STEP.format(why=coder["error"]) in str(sent)
    assert f"What it said last:\n{SAID}" in lead_heard(model)


def test_a_call_in_its_last_step_is_not_run(make_client, wait_run, project_dir):
    write = step(call("write_file", {"path": "left.txt", "content": "x"}, "w"), content=SAID)
    client, model, cid, run_id = circling_coder(make_client, project_dir, write)
    snap = wait_run(client, cid, run_id, timeout=30)
    assert agent(snap, "Coder")["status"] == "failed"
    assert [t["name"] for t in snap["tool_calls"] if t["name"] == "write_file"] == []
    assert not (project_dir / "left.txt").exists()
    assert f"What it said last:\n{SAID}" in lead_heard(model)


def test_a_last_step_that_hangs_leaves_the_stop_as_it_was(
    make_client, wait_run, project_dir, monkeypatch
):
    monkeypatch.setattr(limits_mixin, "LAST_STEP_SECONDS", 0.2)  # (60 s: no test waits that)

    async def hangs(on_delta):
        await asyncio.sleep(3600)

    client, model, cid, run_id = circling_coder(make_client, project_dir, hangs)
    snap = wait_run(client, cid, run_id, timeout=30)
    coder = agent(snap, "Coder")
    assert (coder["status"], coder["error"].startswith(signs.CIRCLING)) == ("failed", True), coder
    assert lead_heard(model).startswith("Coder failed: stopped going round in circles")
    assert snap["runs"][0]["status"] == "completed"


def test_none_where_its_roles_tokens_are_spent(make_client, wait_run, project_dir):
    client, model = make_client(
        {
            "Lead": [spawn("Coder"), text("the Coder could not")],
            "Coder": [step(GONE, i=95, o=5) for _ in range(10)] + [text("never said")],
        }
    )
    assert (
        client.patch(
            f"/api/roles/{role_id(client, 'Coder')}", json={"max_tokens": 1000}, headers=OWN
        ).status_code
        == 200
    )
    cid, run_id = begin(client, project_dir, mode="full_auto", spawn_approval="never")
    snap = wait_run(client, cid, run_id, timeout=30)
    assert agent(snap, "Coder")["error"].startswith(signs.CIRCLING)  # (the guard's stop, at 1000)
    assert len(of_the(model, "Coder")) == 10 and TOLD not in str(model.calls)


def test_none_after_its_providers_failure(make_client, wait_run, project_dir):
    client, model = make_client(
        {
            "Lead": [spawn("Coder"), text("no")],
            "Coder": [ModelUnavailable("model server unreachable: refused"), text("never said")],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto", spawn_approval="never")
    wait_run(client, cid, run_id, timeout=30)
    assert len(of_the(model, "Coder")) == 1 and TOLD not in str(model.calls)


def stopped_at_work(make_client, wait_run, project_dir, by_lead):
    held = Gate()
    client, model = make_client(
        {"Lead": [spawn("Coder"), text("stopped it")], "Coder": [held.step(text("never"))]}
    )
    cid, run_id = begin(client, project_dir, mode="full_auto", spawn_approval="never")
    held.wait_partial()
    runner = client.app.state.runner
    coder = next(c for c in runner._ctxs.values() if c.run_id == run_id and c.depth)
    lead = next(c for c in runner._ctxs.values() if c.run_id == run_id and not c.depth)

    async def stop():
        return await runner.stop_agent(coder.agent_id, by=lead if by_lead else None)

    assert client.portal.call(stop) is None
    held.release()
    wait_run(client, cid, run_id, timeout=30)
    return model


def test_none_after_the_users_stop(make_client, wait_run, project_dir):
    model = stopped_at_work(make_client, wait_run, project_dir, by_lead=False)
    assert len(of_the(model, "Coder")) == 1 and TOLD not in str(model.calls)


def test_none_after_the_orchestrators_stop(make_client, wait_run, project_dir):
    model = stopped_at_work(make_client, wait_run, project_dir, by_lead=True)
    assert len(of_the(model, "Coder")) == 1 and TOLD not in str(model.calls)


def test_none_after_the_idle_clocks_stop(quiet, wait_run):  # noqa: F811
    client, cli, cid, run_id, coder = quiet(("list_dir", {}))
    quiet_spell(client, coder)  # (told)
    quiet_spell(client, coder)  # (stopped: its task cancelled from outside)
    snap = wait_run(client, cid, run_id, timeout=30)
    assert agent(snap, "Coder")["status"] == "failed"
    assert not any(TOLD in said for said in cli.results), cli.results


def test_who_takes_one(client):
    runner = client.app.state.runner
    why = f"{signs.CIRCLING}read_file failed 5 times"
    runner._koloni_stopped.update({"a1": why, "a2": why, "a3": why})

    def ctx(agent_id, depth=1, native=False):
        model = SimpleNamespace(native=native)
        return SimpleNamespace(
            agent_id=agent_id, run_id="r1", depth=depth, model=model, role_tokens=None
        )

    assert runner._last_step_due(ctx("a1"), ("failed", why))  # (the guard's stop, just made)
    assert not runner._last_step_due(ctx("a2", depth=0), ("failed", why))  # (the Orchestrator)
    assert not runner._last_step_due(ctx("a3", native=True), ("failed", why))  # (native CLI)
    assert not runner._last_step_due(ctx("a4"), ("failed", why))  # (not KOLONİ's stop)
    assert not runner._last_step_due(ctx("a1"), ("failed", "asked the same 5 times"))
    assert not runner._last_step_due(ctx("a1"), ("completed", None))
    # (the message's token limit: none where the turn has spent it already)
    client.headers.update(OWN)
    assert client.patch("/api/settings", json={"turn_token_limit": 100}).status_code == 200
    runner._turn_spent = lambda session, run_id: (99, False)
    assert runner._last_step_due(ctx("a1"), ("failed", why))
    runner._turn_spent = lambda session, run_id: (100, False)
    assert not runner._last_step_due(ctx("a1"), ("failed", why))
    runner._koloni_stopped.clear()


# --- a CLI session -------------------------------------------------------------------------------


class Circling(ScriptedModel):
    """A CLI session for every agent: the Lead opens a Coder, and once it is back answers; the Coder
    reads gone.py again and again - and once a result tells it it was stopped, writes what it did,
    then `then`: "ends" its session, "calls" once more, or "hangs"."""

    session = True

    def __init__(self, then):
        super().__init__([])
        self.then, self.results = then, []
        self.lead_heard = ""

    async def run_session(
        self,
        model_id,
        messages,
        tools,
        call_tool,
        on_text,
        on_message=None,
        effort=None,
        on_live=None,
    ):
        done = SimpleNamespace(input_tokens=5, output_tokens=1, model=None)
        if "Your name here is" in str(messages[0]["content"]):  # (the Coder)
            for _ in range(20):
                said = (await call_tool("read_file", json.dumps({"path": "gone.py"})))[1]
                self.results.append(said)
                if TOLD in said:
                    break
            await on_text(SAID)
            if self.then == "calls":
                await call_tool("write_file", json.dumps({"path": "left.txt", "content": "x"}))
            elif self.then == "hangs":
                await asyncio.sleep(3600)
            return done
        if not self.lead_heard and "Coder" in str(messages[1:]) and "failed" in str(messages[1:]):
            self.lead_heard = str(messages)
            await on_text("the Coder could not")
            return done
        await call_tool("spawn_agent", json.dumps({"role": "Coder", "task": "read gone.py"}))
        await on_text("opened the Coder")
        return done


def session_turn(settings_env, wait_run, project_dir, then):
    cli = Circling(then)
    with TestClient(
        create_app(load_settings(settings_env), model=cli), base_url="http://127.0.0.1:8790"
    ) as client:
        client.headers["Origin"] = OWN["Origin"]
        cid, run_id = begin(client, project_dir, mode="full_auto", spawn_approval="never")
        snap = wait_run(client, cid, run_id, timeout=30)
    return cli, snap


def test_a_session_is_told_with_the_stopping_calls_result_and_its_word_is_its_last(
    settings_env, wait_run, project_dir
):
    cli, snap = session_turn(settings_env, wait_run, project_dir, "ends")
    coder = agent(snap, "Coder")
    assert (coder["status"], coder["error"].startswith(signs.CIRCLING)) == ("failed", True), coder
    assert len(cli.results) == 2 * signs.STOP_AT  # (its 10th result carries the word)
    assert LAST_STEP.format(why=coder["error"]) in cli.results[-1]
    assert SAID in cli.lead_heard, cli.lead_heard  # (what it said last)


def test_a_sessions_call_after_its_last_word_ends_it_not_run(settings_env, wait_run, project_dir):
    cli, snap = session_turn(settings_env, wait_run, project_dir, "calls")
    coder = agent(snap, "Coder")
    assert (coder["status"], coder["error"].startswith(signs.CIRCLING)) == ("failed", True), coder
    assert [t["name"] for t in snap["tool_calls"] if t["name"] == "write_file"] == []
    assert not (project_dir / "left.txt").exists()


def test_a_session_that_says_nothing_more_ends_at_its_seconds(
    settings_env, wait_run, project_dir, monkeypatch
):
    monkeypatch.setattr(limits_mixin, "LAST_STEP_SECONDS", 0.2)  # (60 s: no test waits that)
    cli, snap = session_turn(settings_env, wait_run, project_dir, "hangs")
    coder = agent(snap, "Coder")
    assert (coder["status"], coder["error"].startswith(signs.CIRCLING)) == ("failed", True), coder
    assert snap["runs"][0]["status"] == "completed"


# --- review of 1 Dec: its last word is no step, no limit's stop, no card ------------------------


def test_a_session_stopped_at_its_last_step_ends_as_the_guard_said(settings_env, project_dir):
    # (the guard stops it at its 10th call, its 10th step: its last word would be an 11th. Its
    # role's tokens are spent by then - the app's step limit was this test's other case until
    # 0.2.0 - held as `_hold_to_role` holds a step: once before it starts, then at each message)
    cli = Circling("ends")
    with TestClient(
        create_app(load_settings(settings_env), model=cli), base_url="http://127.0.0.1:8790"
    ) as client:
        client.headers["Origin"] = OWN["Origin"]
        runner = client.app.state.runner
        held, counted = runner._hold_to_role, {}

        def spent(ctx):
            if ctx.depth:
                counted[ctx.agent_id] = counted.get(ctx.agent_id, 0) + 1
                if counted[ctx.agent_id] > 2 * signs.STOP_AT + 1:  # (the start, then 10 messages)
                    raise OwnStop(ROLE_TOKENS.format(limit=1000, used=1000))
            held(ctx)

        runner._hold_to_role = spent
        cid, run_id = begin(client, project_dir, mode="full_auto", spawn_approval="never")

        def settled(snap):
            pending = [q for q in snap["questions"] if q["status"] == "pending"]
            coder = [a for a in snap["agents"] if a["name"] == "Coder"]
            return pending or (coder and coder[0]["status"] in ("failed", "completed"))

        snap = until(client, cid, settled, timeout=30)
        coder = agent(snap, "Coder")
        assert [q["question"] for q in snap["questions"] if q["status"] == "pending"] == []
        assert coder["status"] == "failed" and coder["error"].startswith(signs.CIRCLING), coder
        assert len(cli.results) == 2 * signs.STOP_AT and TOLD in cli.results[-1], cli.results
        # (no "you have N steps left" beside it: its last step is no step of any limit)
        assert "before you are stopped" not in cli.results[-1], cli.results[-1]
        until_true(lambda: cli.lead_heard)
        assert SAID in cli.lead_heard, cli.lead_heard  # (its word: what it said last)
        until(client, cid, lambda s: s["runs"][0]["status"] == "completed", timeout=30)
        assert len(cli.results) == 2 * signs.STOP_AT  # (no more work of it)


def test_a_sessions_last_word_is_held_to_the_turns_own_limit(settings_env, project_dir):
    # (the turn's token limit - and through it a night's time and money - holds it as any step;
    # met there, the turn ends as that limit ends any turn)
    over = "the work on this message used 101 tokens, over the limit of 100"
    cli = Circling("ends")
    with TestClient(
        create_app(load_settings(settings_env), model=cli), base_url="http://127.0.0.1:8790"
    ) as client:
        client.headers["Origin"] = OWN["Origin"]
        runner = client.app.state.runner
        held = runner._hold_to_limit

        def spent(ctx):
            if ctx.depth and ctx.agent_id in runner._koloni_stopped:  # (by its last word)
                runner._over_budget(ctx.run_id, over)
                raise asyncio.CancelledError
            held(ctx)

        runner._hold_to_limit = spent
        cid, run_id = begin(client, project_dir, mode="full_auto", spawn_approval="never")
        snap = until(client, cid, lambda s: s["runs"][0]["status"] in ("completed", "failed"), 30)
        assert (snap["runs"][0]["status"], snap["runs"][0]["error"]) == ("failed", over)
        assert [q for q in snap["questions"] if q["status"] == "pending"] == []
        assert len(cli.results) == 2 * signs.STOP_AT and TOLD in cli.results[-1], cli.results
        assert agent(snap, "Coder")["status"] != "completed"


def test_an_agent_the_user_halted_takes_no_last_step(make_client, wait_run, project_dir):
    held = Gate()
    client, model = make_client(
        {
            "Lead": [spawn("Coder"), text("the Coder could not")],
            "Coder": [*fails(2 * signs.STOP_AT - 1), held.step(step(GONE)), text("never said")],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto", spawn_approval="never")
    held.wait_partial()  # (its 10th step: the one whose call the guard stops it at)
    runner = client.app.state.runner
    coder = next(c for c in runner._ctxs.values() if c.run_id == run_id and c.depth)
    # (what the user's Stop of it does first - `stop_agent`; till 0.2.1 a team's Stop too)
    runner._halt(run_id, [coder.agent_id], USERS_STOP)
    held.release()
    wait_run(client, cid, run_id, timeout=30)
    assert len(of_the(model, "Coder")) == 2 * signs.STOP_AT and TOLD not in str(model.calls)
    assert TRY_ANOTHER_WAY not in lead_heard(model)  # (B-373: no try-again advice after a halt)


def test_the_users_stop_in_its_last_step_is_told_as_a_stop(make_client, wait_run, project_dir):
    held = Gate()
    client, model = make_client(
        {
            "Lead": [spawn("Coder"), text("the Coder could not")],
            "Coder": [*fails(2 * signs.STOP_AT), held.step(text("never said"))],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto", spawn_approval="never")
    held.wait_partial()  # (its last step is under way)
    runner = client.app.state.runner
    coder = next(c for c in runner._ctxs.values() if c.run_id == run_id and c.depth)

    async def stop():
        return await runner.stop_agent(coder.agent_id)

    assert client.portal.call(stop) is None
    snap = wait_run(client, cid, run_id, timeout=30)
    held.release()
    assert agent(snap, "Coder")["status"] == "cancelled"
    heard = lead_heard(model)
    assert heard.startswith("Coder failed: stopped by the user") and TRY_ANOTHER_WAY not in heard
