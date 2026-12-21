"""Step 8, S4 (0.2.0): with ☾ Away gone, work left running is an agent that works on after its
answer - and the two settings that held a night's job (Settings › Limits: "minutes with nothing
moving", "hours at most") hold it now. Its idle clock is Settings' minutes, kept past the answer;
at the hours KOLONİ stops it, its copy kept - a native CLI's too, which has no idle clock - but
not while its card waits for the user. No new setting, no new kind of clock."""

import asyncio
from dataclasses import replace
from types import SimpleNamespace

from app.agent.limits_mixin import LIVED_TOO_LONG
from tests.conftest import Gate
from tests.keyed import OWN
from tests.test_background_spawn import bg
from tests.test_chat_flow import text
from tests.test_outlive_scenarios import (
    a_repository,  # noqa: F401  (a fixture: a branch needs one)
    coder_of,
)
from tests.test_parallel import statuses, until
from tests.test_spawn import begin, step
from tests.turn_helpers import HeldClock


class Held(HeldClock):
    """Holds only an agent's own clocks - its idle minutes, its hours: the rest is the loop's."""

    def __init__(self):
        super().__init__(agents=True)

    def __call__(self, delay, callback, *args):
        if getattr(callback, "__name__", "") not in ("_agent_due", "_living_ceiling"):
            return asyncio.get_running_loop().call_later(delay, callback, *args)
        return super().__call__(delay, callback, *args)


def living(make_client, project_dir, coder=None, mode="full_auto", **limits):
    """A chat whose answer ended while its background Coder works on (held by a gate, or doing
    `coder`), every clock held: (client, the clock, cid, the Coder's id, the gate)."""
    gate = Gate()
    client, _model = make_client(
        {
            "Lead": [step(bg("Coder", "do A", "s1")), text("Coder is at work on it"), text("ok")],
            "Coder": coder or [gate.step(text("A done"))],
        }
    )
    client.headers.update(OWN)
    if limits:
        assert client.put("/api/unattended", json=limits).status_code == 200
    clock = client.app.state.runner.call_later = Held()
    cid, _run_id = begin(client, project_dir, mode=mode)
    # (a ceiling as wait_run's: its branch's worktree is made first - 2-4 s alone here, past 5 under load)
    snap = until(
        client,
        cid,
        # (its Coder at work - or at its card already, where its first step asks: "waiting")
        lambda s: (
            s["runs"][0]["status"] == "completed"
            and statuses(s).get("Coder") in ("running", "waiting")
        ),
        timeout=20.0,
    )
    return client, clock, cid, coder_of(snap)["id"], gate


def timers(clock, delay):
    return [one for one in clock.set if one.delay == delay and not one.cancelled]


def stopped(client, cid):
    ended = until(client, cid, lambda s: statuses(s).get("Coder") not in ("running",), timeout=20.0)
    return coder_of(ended)


def test_a_living_agent_stops_at_turn_hours(make_client, project_dir):
    client, clock, cid, _coder, gate = living(make_client, project_dir, turn_hours=2)
    (ceiling,) = timers(clock, 2 * 3600.0)
    client.portal.call(ceiling.fire)
    ended = stopped(client, cid)
    assert ended["status"] == "failed", ended
    assert LIVED_TOO_LONG.format(hours=2, s="s") in (ended["error"] or "") + str(ended)
    gate.release()


def test_a_native_cli_living_agent_stops_at_turn_hours(make_client, project_dir):
    # (a native CLI has no idle clock of its own - `_agent_moved` - so the hours alone hold it:
    # the living Coder is made one by its model, as a CLI's is)
    client, clock, cid, coder, gate = living(make_client, project_dir, turn_hours=1)
    runner = client.app.state.runner
    native = replace(runner._ctxs[coder], model=SimpleNamespace(native=True))
    runner._ctxs[coder] = native
    runner._agent_clock_off(coder)
    client.portal.call(lambda: runner._agent_moved(native, arm=True))
    assert coder not in runner._agent_clocks  # (no idle clock for it)
    (ceiling,) = timers(clock, 3600.0)
    client.portal.call(ceiling.fire)
    assert stopped(client, cid)["status"] == "failed"
    gate.release()


def test_no_ceiling_set_is_no_clock(make_client, project_dir):
    client, clock, _cid, _coder, gate = living(make_client, project_dir, turn_hours=None)
    assert [one.delay for one in clock.set if one.delay >= 3600.0] == []
    gate.release()


def test_a_living_agent_idles_by_settings_minutes(make_client, project_dir):
    client, clock, _cid, coder, gate = living(make_client, project_dir, stuck_minutes=45)
    runner = client.app.state.runner
    assert runner._agent_minutes(runner._ctxs[coder]) == 45
    # (its first spell too: the clock set as it started is set again at Settings' minutes)
    assert timers(clock, 45 * 60.0) and not timers(clock, 10 * 60.0)
    gate.release()


def test_a_living_agent_keeps_its_idle_clock_after_its_answer(make_client, project_dir):
    client, clock, _cid, coder, gate = living(make_client, project_dir)
    runner = client.app.state.runner
    assert coder in runner._agent_clocks  # (its answer ended: its own clock did not)
    assert timers(clock, 30 * 60.0)  # (Settings' minutes, 30 unless changed)
    gate.release()


def test_its_ceiling_goes_as_it_ends(make_client, project_dir):
    client, clock, cid, coder, gate = living(make_client, project_dir, turn_hours=3)
    (ceiling,) = timers(clock, 3 * 3600.0)
    gate.release()
    until(client, cid, lambda s: statuses(s).get("Coder") == "completed")
    runner = client.app.state.runner
    assert ceiling.cancelled and coder not in runner._away_timers


def test_one_whose_card_waits_for_you_is_spared_and_looked_at_a_minute_later(
    make_client, project_dir
):
    # (a card of KOLONİ's for it waits on the user - a CLI's leave, as one is put on record; 0.2.1:
    # a command's never waits, and a Coder in its copy has no other card of its own)
    from app.db.models import Agent, Question

    client, clock, cid, coder, gate = living(make_client, project_dir, turn_hours=1)
    with client.app.state.session_factory() as session:
        run_id = session.get_one(Agent, coder).run_id
        session.add(
            Question(run_id=run_id, agent_id=coder, question="Leave?", options=[], leave=True)
        )
        session.commit()
    (ceiling,) = timers(clock, 3600.0)
    client.portal.call(ceiling.fire)
    assert timers(clock, 60.0) and statuses(client.get(f"/api/conversations/{cid}").json())[
        "Coder"
    ] in ("running", "waiting")
    gate.release()


def test_a_living_agent_quiet_once_more_after_its_word_is_stopped(make_client, project_dir):
    # (18 Dec 2026: the one idle stop that stays - nobody may watch an agent that works on after
    # its answer; a watched one is only told: tests/test_stuck.py)
    from app.agent.limits_mixin import AGENT_IDLE
    from app.db.models import Agent

    client, _clock, cid, coder, gate = living(make_client, project_dir, stuck_minutes=45)
    runner = client.app.state.runner
    runner._agent_busy = lambda *args, **kwargs: False  # (its held step is no work under way)
    client.portal.call(lambda: runner._agent_due(runner._ctxs[coder], True))  # (told before)
    ended = stopped(client, cid)
    assert (ended["status"], ended["error"]) == ("failed", AGENT_IDLE.format(minutes=45)), ended
    with client.app.state.session_factory() as session:
        assert session.get_one(Agent, coder).stopped_by_koloni  # (KOLONİ's stop, on record)
    # (its opener hears it as of any agent that failed: its report wakes an answer that reads it)
    heard = f"Coder failed: {AGENT_IDLE.format(minutes=45)}"
    until(client, cid, lambda s: any(heard in (m["content"] or "") for m in s["messages"]))
    gate.release()
