"""What is left of Claude Code's plan, asked of it with no model called (`get_usage`, measured on
2.1.358, 27 Dec 2026): read in the background as it is looked at, by Check now and by Read now -
and only Read now runs a short turn where it does not answer."""

import asyncio
import json
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

import app.llm.limits
from app.db.models import LimitReading, Provider
from app.llm.claude_usage import NO_LIMITS, SAYS_NOTHING, claude_usage, of_claude_usage
from app.llm.limits import CLI_HOMES, Limits, account, of_session
from app.llm.model_client import ModelUnavailable
from tests.conftest import scaled
from tests.test_limits_scenarios import ORIGIN, provider
from tests.test_model_cli import alive

pytestmark = pytest.mark.anyio

FAKE = [sys.executable, str(Path(__file__).with_name("fake_claude_native_cli.py"))]
CLAUDE = Provider(id="c", name="Claude Code", kind="claude_cli")
NOW = datetime.now(UTC).replace(microsecond=0)
SOON, WEEK = NOW + timedelta(hours=3), NOW + timedelta(days=3)


def window(used, resets, precise=None):
    return {
        "utilization": used,
        "utilization_precise": used if precise is None else precise,
        "resets_at": resets and resets.isoformat(),
    }


def usage(five=None, week=None, available=True):
    """`get_usage`'s answer in the measured shape."""
    return {
        "session": {"total_cost_usd": 0, "total_api_duration_ms": 0, "model_usage": {}},
        "account": "someone@example.com",
        "subscription_type": "max",
        "rate_limits_available": available,
        "rate_limits": {"five_hour": five, "seven_day": week, "seven_day_opus": None}
        if available
        else None,
        "limits": [{"kind": "weekly_scoped", "percent": 24}],
    }


READ = usage(window(5, SOON, 4.6), window(73, WEEK))
TURN = {"rateLimitType": "seven_day", "utilization": 0.4, "resetsAt": WEEK.timestamp()}


def used(reading):
    return {w["name"]: w["used_percent"] for w in reading["windows"]}


@pytest.fixture
def cli(tmp_path, monkeypatch):
    """The stand-in Claude Code; its starts to be asked."""
    planned, record = tmp_path / "plan.json", tmp_path / "record.json"
    monkeypatch.setenv("FAKE_CLI_PLAN", str(planned))

    def answers(usage):
        planned.write_text(json.dumps({"record": str(record), "usage": usage}), encoding="utf-8")

    def starts():
        kept = Path(f"{record}.usage")
        return [json.loads(line) for line in kept.read_text("utf-8").splitlines()]

    return answers, starts


@pytest.fixture
def asked(monkeypatch):
    """`claude_usage` and `claude_turn` stood in: what each is to say next, and who was asked."""
    said, seen = {"usage": [], "turn": []}, []

    def stand_in(way):
        async def one(executable, timeout, home=None):
            seen.append(way)
            given = said[way].pop(0)
            if isinstance(given, tuple):  # (not before the test says so)
                held, given = given
                await held.wait()
            if isinstance(given, Exception):
                raise given
            return given

        return one

    monkeypatch.setattr(app.llm.limits, "claude_usage", stand_in("usage"))
    monkeypatch.setattr(app.llm.limits, "claude_turn", stand_in("turn"))
    return said, seen


# --- asked of the CLI ------------------------------------------------------------------------


async def test_it_is_asked_with_no_message_and_only_its_limits_are_handed_on(cli):
    answers, starts = cli
    answers(READ)
    told = await claude_usage(None, scaled(20), launcher=FAKE)
    assert told == {"rate_limits_available": True, "rate_limits": READ["rate_limits"]}
    ((start),) = starts()
    argv = start["argv"]
    assert argv[argv.index("--tools") + 1] == argv[argv.index("--setting-sources") + 1] == ""
    assert {"--strict-mcp-config", "--no-session-persistence"} <= set(argv)
    assert not alive(start["pid"])


async def test_it_is_asked_in_the_providers_own_sign_in_folder(cli, tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "the user's own")
    answers, starts = cli
    answers(READ)
    folder = tmp_path / CLI_HOMES / "p1"
    await claude_usage(None, scaled(20), launcher=FAKE, home=folder)
    (start,) = starts()
    assert (start["folder"], start["key"]) == (str(folder), False)


@pytest.mark.parametrize(
    "says",
    [None, "die", {**READ, "rate_limits": None}, {}],
    ids=["unknown request", "exits", "could not read it", "another shape"],
)
async def test_one_that_does_not_say_is_no_reading(cli, says):
    answers, starts = cli
    answers(says)
    with pytest.raises(ModelUnavailable, match="what is left of its plan"):
        await claude_usage(None, scaled(20), launcher=FAKE)
    assert not alive(starts()[0]["pid"])


async def test_one_that_never_answers_is_ended_at_the_limit(cli):
    answers, starts = cli
    answers("hang")
    with pytest.raises(TimeoutError):
        await claude_usage(None, scaled(3), launcher=FAKE)
    assert not alive(starts()[0]["pid"])


# --- as it is shown --------------------------------------------------------------------------


def test_its_percents_are_shown_as_a_runs_are():
    shown = of_claude_usage(READ, NOW)
    assert (shown["read_at"], shown["source"]) == (NOW, None)
    assert [(w["minutes"], w["used_percent"], w["resets_at"]) for w in shown["windows"]] == [
        (300, 5, SOON),
        (10080, 73, WEEK),
    ]
    # Full only when it says so; a window not given is left out, one not begun is all there.
    assert used(of_claude_usage(usage(window(100, SOON, 99.6)), NOW)) == {"five_hour": 99}
    assert used(of_claude_usage(usage(window(100, SOON)), NOW)) == {"five_hour": 100}
    assert used(of_claude_usage(usage(window(0, None), window(73, WEEK)), NOW)) == {
        "five_hour": 0,
        "seven_day": 73,
    }
    assert of_claude_usage(usage(), NOW) == {"unknown": SAYS_NOTHING}


async def test_one_signed_out_or_on_an_api_key_says_so_and_no_turn_is_run_for_it(asked, client):
    said, seen = asked
    session_factory = client.app.state.session_factory
    none = usage(available=False)
    said["usage"] = [none, READ, none, none, READ]
    limits = Limits(session_factory)
    told = await limits.read(CLAUDE, short_run=True)
    assert (told["unknown"], told["windows"], told.get("failed")) == (NO_LIMITS, [], None)
    # On a plan, the plan is all that is said.
    good = await limits.read(CLAUDE)
    assert "unknown" not in good and used(good) == {"five_hour": 5, "seven_day": 73}
    # Signed out for a moment: what was read stays, with its time, after a restart too.
    told = await limits.read(CLAUDE, short_run=True)
    assert told == {**good, "failed": NO_LIMITS}
    limits._tried[account(CLAUDE)] -= app.llm.limits.AUTO_EVERY + 1
    await limits.refresh(CLAUDE)
    assert limits.last(CLAUDE) == {**good, "failed": NO_LIMITS}
    assert used(Limits(session_factory).last(CLAUDE)) == used(good)
    assert "failed" not in await limits.read(CLAUDE)
    assert seen == ["usage"] * 5


async def test_its_answer_is_whole_what_it_does_not_give_is_gone(asked):
    """Another account signed in, whose windows reset earlier: its numbers, not the last one's."""
    said, _seen = asked
    earlier = window(1, SOON - timedelta(hours=1)), window(10, WEEK - timedelta(days=1))
    said["usage"] = [READ, usage(*earlier), usage(None, window(11, WEEK)), usage()]
    limits = Limits()
    limits.said(account(CLAUDE), {**TURN, "rateLimitType": "seven_day_opus", "utilization": 0.2})
    await limits.read(CLAUDE)
    told = await limits.read(CLAUDE)
    # A window only runs name stays, with when it was said.
    assert used(told) == {"five_hour": 1, "seven_day": 10, "seven_day_opus": 20}
    opus = next(w for w in told["windows"] if w["name"] == "seven_day_opus")
    assert opus["read_at"] <= told["read_at"]  # (one tick of the clock may be both)
    assert used(await limits.read(CLAUDE)) == {"seven_day": 11, "seven_day_opus": 20}
    # One that names no window says nothing: what was read stays, with why.
    told = await limits.read(CLAUDE)
    assert (told["failed"], used(told)["seven_day"]) == (SAYS_NOTHING, 11)


# --- when it is asked, and what is kept ------------------------------------------------------


async def test_looking_asks_it_once_for_all_and_never_runs_a_turn(asked):
    said, seen = asked
    held = asyncio.Event()
    said["usage"] = [(held, READ), ModelUnavailable("Claude Code would not say"), TimeoutError()]
    limits = Limits()
    looks = [limits.refresh(CLAUDE) for _page in range(5)]
    await asyncio.sleep(0)
    assert seen == ["usage"] and len(set(looks)) == 1
    held.set()
    await looks[0]
    good = limits.last(CLAUDE)
    assert used(good) == {"five_hour": 5, "seven_day": 73}
    assert limits.refresh(CLAUDE) is None  # (read just now)
    for asks in (2, 3):  # ten minutes on, it does not answer: what was read stays, and no turn
        limits._tried[account(CLAUDE)] -= app.llm.limits.AUTO_EVERY + 1
        await limits.refresh(CLAUDE)
        assert seen == ["usage"] * asks and limits.last(CLAUDE) == good
        assert limits.refresh(CLAUDE) is None


async def test_only_read_now_runs_a_short_turn_where_it_does_not_answer(asked):
    said, seen = asked
    old = ModelUnavailable("Claude Code would not say what is left of its plan")
    said["usage"], said["turn"] = [old, old, old, old], [TURN, ModelUnavailable("not signed in")]
    limits = Limits()
    assert (await limits.read(CLAUDE))["unknown"] == str(old)  # Check now
    told = await limits.read(CLAUDE, short_run=True)
    assert (used(told), told["source"]) == ({"seven_day": 40}, app.llm.limits.SHORT_RUN)
    assert "failed" not in told and seen == ["usage", "usage", "turn"]
    # Check now says why beside what was read; so does a Read now whose turn fails.
    told = await limits.read(CLAUDE)
    assert (used(told), told["failed"]) == ({"seven_day": 40}, str(old))
    assert (await limits.read(CLAUDE, short_run=True))["failed"] == "not signed in"
    assert seen[3:] == ["usage", "usage", "turn"]


async def test_two_read_nows_and_a_look_under_way_run_one_turn(asked):
    said, seen = asked
    held = asyncio.Event()
    said["usage"], said["turn"] = [(held, TimeoutError())], [TURN]
    limits = Limits()
    limits.refresh(CLAUDE)
    both = [asyncio.ensure_future(limits.read(CLAUDE, short_run=True)) for _page in range(2)]
    await asyncio.sleep(0)
    held.set()
    assert [used(await one) for one in both] == [{"seven_day": 40}] * 2
    assert seen == ["usage", "turn"]


async def test_an_answer_that_names_no_window_runs_no_turn(asked):
    said, seen = asked
    said["usage"] = [usage()]
    assert (await Limits().read(CLAUDE, short_run=True))["unknown"] == SAYS_NOTHING
    assert seen == ["usage"]


@pytest.mark.parametrize("way", ["run", "session"])
async def test_what_was_said_while_it_was_asked_is_newer(asked, way):
    said, _seen = asked
    limits, held = Limits(), asyncio.Event()

    def keep(share):
        if way == "run":
            limits.said(account(CLAUDE), {**TURN, "utilization": share / 100})
        else:
            week = {"used_percentage": share, "resets_at": WEEK.timestamp()}
            limits.from_session(of_session({"seven_day": week}, datetime.now(UTC)))

    keep(74)
    for share, given in ((75, READ), (76, TimeoutError())):
        said["usage"].append((held, given))
        reading = asyncio.ensure_future(limits.read(CLAUDE, short_run=True))
        await asyncio.sleep(0.05)  # (a clock's step apart from the word before)
        keep(share)
        held.set()
        told = await reading
        # Nor is its failure said beside it, nor a turn run after it. The 5 hours, which nobody
        # else named, are the answer's.
        assert used(told) == {"seven_day": share, "five_hour": 5} and "failed" not in told
        held.clear()
    # Asked after it, the answer is the newest word.
    said["usage"] = [READ]
    assert used(await limits.read(CLAUDE)) == {"five_hour": 5, "seven_day": 73}


async def test_a_window_that_is_over_is_not_put_back_over_one_not_begun(asked):
    """The jar that said "Filled again since it was read" until Claude Code next ran."""
    said, _seen = asked
    said["usage"] = [usage(window(0, None))]
    limits = Limits()
    over = {"five_hour": {"used_percentage": 60, "resets_at": time.time() - 60}}
    limits.from_session(of_session(over, datetime.now(UTC)))
    assert limits.last(CLAUDE)["windows"][0]["stale"]
    assert used(await limits.read(CLAUDE)) == {"five_hour": 0}
    limits.from_session(of_session(over, datetime.now(UTC)))  # an idle session's old word
    assert used(limits.last(CLAUDE)) == {"five_hour": 0}


async def test_a_window_that_has_just_reset_is_asked_for_each_minute_until_it_is_new(asked):
    said, seen = asked
    resets = datetime.now(UTC) + timedelta(seconds=30)
    late, new = ModelUnavailable("not now"), usage(window(0, SOON), window(73, WEEK))
    said["usage"] = [usage(window(60, resets), window(73, WEEK)), late, new]
    limits = Limits()
    await limits.read(CLAUDE)
    assert limits.refresh(CLAUDE) is None
    of = account(CLAUDE)
    for w in limits._kept[of]["windows"]:  # (30 seconds later)
        w["resets_at"] -= timedelta(seconds=31)
    limits._tried[of] -= app.llm.limits.AFTER_RESET
    await limits.refresh(CLAUDE)
    # Asked, and not answered: not again at every look, but a minute on.
    assert limits.refresh(CLAUDE) is None and seen == ["usage", "usage"]
    limits._tried[of] -= app.llm.limits.AFTER_RESET
    await limits.refresh(CLAUDE)
    assert used(limits.last(CLAUDE)) == {"five_hour": 0, "seven_day": 73}
    limits._tried[of] -= app.llm.limits.AFTER_RESET
    assert limits.refresh(CLAUDE) is None and len(seen) == 3


async def test_what_is_read_of_an_account_nobody_is_on_any_more_is_not_kept(asked, client):
    said, _seen = asked
    factory, held = client.app.state.session_factory, asyncio.Event()
    said["usage"] = [(held, READ), READ]
    limits = Limits(factory)
    reading = limits.refresh(CLAUDE)
    await asyncio.sleep(0)
    with factory() as session:
        limits.forget(session, account(CLAUDE))
        session.commit()
    # (A provider added on it meanwhile is read anew.)
    assert used(await limits.read(CLAUDE)) == {"five_hour": 5, "seven_day": 73}
    with factory() as session:
        limits.forget(session, account(CLAUDE))
        session.commit()
    held.set()
    await reading
    assert limits.last(CLAUDE) == {"unknown": app.llm.limits.NOT_READ}
    with factory() as session:
        assert session.query(LimitReading).count() == 0


async def test_the_same_numbers_read_again_are_read_now(asked):
    said, _seen = asked
    said["usage"] = [READ]
    limits = Limits()
    limits.said(account(CLAUDE), {**TURN, "utilization": 0.73})
    before = limits.last(CLAUDE)["read_at"]
    await asyncio.sleep(0.05)
    told = await limits.read(CLAUDE)
    assert told["read_at"] > before and told["source"] is None


def test_the_page_has_it_read_by_looking_and_check_now_runs_no_turn(make_client, asked):
    from tests.test_chat_flow import text

    said, seen = asked
    said["usage"] = [READ, ModelUnavailable("an older one")]
    client, _model = make_client([text("x")])
    client.headers["Origin"] = ORIGIN
    url = f"/api/providers/{provider(client, 'claude_cli', 'Claude Code')}/limits"
    deadline = time.monotonic() + scaled(5)
    while not (shown := client.get(url).json())["windows"]:
        assert time.monotonic() < deadline, shown
        time.sleep(0.02)
    assert (used(shown), shown["source"]) == ({"five_hour": 5, "seven_day": 73}, None)
    assert "someone" not in json.dumps(shown)
    told = client.post(f"{url}/check").json()
    assert told["failed"] == "an older one" and seen == ["usage", "usage"]
    with client.app.state.session_factory() as session:
        assert session.query(LimitReading).count() == 1
