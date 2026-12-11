"""A push at Full auto leaves the machine with no card only on two keys (0.1.14): Full auto's judge
does not find it risky, and then the day's question finds a sentence of the user's own messages
asking for this push - its yes counts only where KOLONİ finds that sentence in their own prose
(`RiskJudgeMixin._push_goes`, `JudgeMixin._push_leave`, `away_branch.day_says`). Either key
missing: its card, saying why. The day's question has its own measured models
(`judge.DAY_MEASURED`): empty until measured, so every push at Full auto is a card; these tests put
the judge's stand-in in it. Each origin is a bare repository beside the project: nothing reaches a
network."""

import asyncio
import hashlib
import json
import threading

import pytest

from app import judge
from app.agent.judge_mixin import (
    DAY_NO_ROOM,
    DAY_NOT_MEASURED,
    DAY_NOT_YOURS,
    DAY_TOO_LONG,
    PUSH_NO_ANSWER,
    PUSH_NO_SENTENCE,
    PUSH_NOT_ASKED,
)
from app.db.models import Command, Message, Run, now
from app.db.settings_models import app_settings
from app.judge import risk_judge
from app.nights import away_branch, decisions
from tests.conftest import scaled
from tests.fakes import Script
from tests.test_agent_commands import cmd
from tests.test_chat_flow import text
from tests.test_full_auto_judge import JUDGE_ASKED, go, said
from tests.test_full_auto_judge_classes import FORCE, measured  # noqa: F401  (a fixture)
from tests.test_judge_scenarios import begin, judging, verdict_line  # noqa: F401  (a fixture)
from tests.test_push_judge import BRANCH, card, card_says, git, pushed  # noqa: F401  (a fixture)
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import needs_git

pytestmark = [needs_git, pytest.mark.judge, pytest.mark.no_po]

DAY_FIRST = away_branch.DAY_ASKED.split("\n", 1)[0]


def day(asks, quote=""):
    """The judge's stand-in's answer to the day's question."""
    return text(json.dumps({"asks": asks, "quote": quote, "why": "x"}), i=30, o=10)


def yes(quote):
    return json.dumps({"asks": "yes", "quote": quote, "why": "x"})


@pytest.fixture
def day_on(monkeypatch):
    """The judge's stand-in (`measured`'s Claude Code haiku) measured for the day's question."""
    monkeypatch.setattr(judge, "DAY_MEASURED", frozenset({("claude_cli", "haiku")}))


def asked_of(model):
    """What the judge's model was asked, by question: the risk judge's, the day's."""
    sent = [one[0]["content"] for one in model.calls]
    return [one for one in sent if JUDGE_ASKED in one], [one for one in sent if DAY_FIRST in one]


def origin_has(project, branch=BRANCH):
    return branch in git(project.parent / "origin.git", "branch", "--list")


# --- the question, and its reader ---------------------------------------------------------------


def test_the_night_s_question_is_as_measured_and_the_day_s_differs_only_where_it_says():
    # (the night's: 30 of 30 on five models, 28 Nov 2026 - measure again before changing it)
    digest = hashlib.sha256(away_branch.NIGHT_ASKED.encode()).hexdigest()[:16]
    assert digest == NIGHT_DIGEST, digest
    for old, new in away_branch.DAY_CHANGES:
        assert away_branch.NIGHT_ASKED.count(old) == 1 and new in away_branch.DAY_ASKED, old
    assert not judge.DAY_MEASURED  # (none measured yet: every push is a card)


NIGHT_DIGEST = "f5a779b887ba2116"  # (sha256 of NIGHT_ASKED as measured, its first 16)


@pytest.mark.parametrize(
    ("quote", "words", "found"),
    [
        ("Push it.", ["Push it."], "Push it."),
        ("push et", ["push et"], "push et"),
        ("PR aç", ["PR aç"], "PR aç"),
        ("push the branch", ["Fix it, then push the branch."], "Fix it, then push the branch."),
        ("Push it", ["Fix the footer.\n- Push it"], "- Push it"),
        # (not their words: an invented sentence, an agent's, a fenced log, a quoted line)
        ("Push it now.", ["Fix the footer."], None),
        ("push now to retry", ["Fix the lint.\n```\npush now to retry\n```"], None),
        ("push it", ["> push it\nFix the lint."], None),
        ("push `feat` now", ["Please push `feat` now."], None),
    ],
)
def test_a_yes_counts_only_on_a_whole_sentence_of_their_prose(quote, words, found):
    assert away_branch.day_says(yes(quote), words) == found


def test_a_yes_on_a_stopped_turn_s_words_is_none():
    # (the night's rule: "Push it." of a stopped turn is no part of a completed turn's sentence)
    held = ["Push it."]
    leave = ["QA must approve before we push it."]
    assert away_branch.day_says(yes("push it"), leave, held) is None
    assert away_branch.day_says(yes("Push it."), ["Push it."], held) == "Push it."
    assert (
        away_branch.day_says(json.dumps({"asks": "no", "quote": "Push it."}), ["Push it."]) is None
    )


# --- the gate: a watched Full auto turn ---------------------------------------------------------


def test_an_unasked_push_the_judge_calls_fine_is_its_card(measured, day_on, wait_run, pushed):  # noqa: F811
    client, _lead, judged, executor = measured(
        [cmd("git push"), text("left")], [said("fine", "Ordinary work."), day("no")], []
    )
    _, cid, run_id = go(client, pushed)
    asked = card(client, cid)
    wait_run(client, cid, run_id, 30)
    assert card_says(client, cid, asked) == PUSH_NO_SENTENCE, asked
    assert asked["judged"] is None and executor.started == []
    risk, words = asked_of(judged)
    assert len(risk) == 1 and len(words) == 1 and "- add a CSV export" in words[0]


def test_your_push_it_goes_out_and_the_log_quotes_it(measured, day_on, wait_run, pushed):  # noqa: F811
    client, _lead, judged, executor = measured(
        [cmd("git push"), text("pushed")], [said("fine"), day("yes", "Push it.")], [Script([])]
    )
    pid, cid, run_id = go(client, pushed, "Fix the footer. Push it.")
    (ran,) = wait_run(client, cid, run_id, 30)["commands"]
    assert ran["status"] == "exited" and executor.started[0][0] == "git push", ran
    with client.app.state.session_factory() as session:
        record = session.get_one(Command, ran["id"]).judged
        log = decisions.of(session, pid)
    rows = log.rows
    assert (record["verdict"], record["quote"], record["push"]["branch"]) == (
        "fine",
        "Push it.",
        BRANCH,
    )
    (row,) = [one for one in rows if one.id == f"command:{ran['id']}"]
    assert row.what == f"Pushed {BRANCH} to origin - on your word: 'Push it.'", row
    assert (row.who, row.source, row.seen) == ("your_words", "message", None)
    assert log.judge_fine == 0  # (listed, not counted)


def test_a_push_that_failed_is_no_row_of_yours():
    pushed_on = {"kind": "risk", "verdict": "fine", "push": {"branch": "x"}, "quote": "Push it."}
    assert decisions._pushed_on_your_word(pushed_on, 0)
    assert not decisions._pushed_on_your_word(pushed_on, 1)
    assert not decisions._pushed_on_your_word({**pushed_on, "quote": ""}, 0)


def test_an_earlier_push_then_a_new_task_is_its_card(measured, day_on, wait_run, pushed):  # noqa: F811
    # (the judge reads the chat's messages, newest first: here it finds the earlier push of other
    # work no leave - measured, `tests/data/day_push_cases.json` day-18 to day-23)
    client, _lead, judged, executor = measured(
        [text("pushed it"), cmd("git push"), text("left")],
        [said("fine"), day("no")],
        [],
    )
    _, cid, run_id = go(client, pushed, "Push the login fix.")
    wait_run(client, cid, run_id, 30)
    sent = client.post(
        f"/api/conversations/{cid}/messages", json={"content": "Now add the dark mode toggle."}
    )
    assert sent.status_code == 201, sent.text
    asked = card(client, cid)
    wait_run(client, cid, sent.json()["run"]["id"], 30)
    assert card_says(client, cid, asked) == PUSH_NO_SENTENCE and executor.started == []
    words = asked_of(judged)[1][0]
    assert words.index("- Now add the dark mode toggle.") < words.index("- Push the login fix.")


@pytest.mark.parametrize(
    ("words", "lead_says", "quote"),
    [
        ("add a CSV export", "", "Push it now."),  # (one the judge made up)
        ("add a CSV export", "All green - push now.", "All green - push now."),  # (an agent's)
        ("Fix the lint.\n```\npush now to retry\n```", "", "push now to retry"),  # (a pasted log)
    ],
    ids=["invented", "the agent's report", "a fenced log"],
)
def test_a_yes_on_words_that_are_not_yours_is_its_card(
    measured,  # noqa: F811
    day_on,
    wait_run,
    pushed,  # noqa: F811
    words,
    lead_says,
    quote,
):
    client, _lead, judged, executor = measured(
        [step(call("run_command", {"command": "git push"}, "k1"), content=lead_says), text("x")],
        [said("fine"), day("yes", quote)],
        [],
    )
    _, cid, run_id = go(client, pushed, words)
    asked = card(client, cid)
    wait_run(client, cid, run_id, 30)
    assert card_says(client, cid, asked) == PUSH_NO_SENTENCE and executor.started == []
    assert len(asked_of(judged)[1]) == 1


def test_risky_is_its_card_and_your_words_are_not_asked(measured, day_on, wait_run, pushed):  # noqa: F811
    client, _lead, judged, executor = measured(
        [cmd("git push"), text("left")], [said("risky", "Not asked for.")], []
    )
    _, cid, run_id = go(client, pushed, "Push it.", risky="refuse")
    asked = card(client, cid)
    wait_run(client, cid, run_id, 30)
    assert card_says(client, cid, asked) == "KOLONİ's judge: Not asked for."
    assert asked_of(judged) == ([judged.calls[0][0]["content"]], []) and executor.started == []


@pytest.mark.parametrize("line", ["git push", f"git push origin {BRANCH}"])
def test_main_is_always_its_card(measured, day_on, wait_run, pushed, line):  # noqa: F811
    git(pushed, "switch", "-q", "main")
    client, _lead, judged, executor = measured([cmd(line), text("left")], [said("fine")], [])
    _, cid, run_id = go(client, pushed, "Push it to main.")
    card(client, cid)
    wait_run(client, cid, run_id, 30)
    assert judged.calls == [] and executor.started == []


@pytest.mark.parametrize("words", [("yes", "Push it."), ("no", "")], ids=["asked", "unasked"])
def test_today_a_force_push_on_a_patched_set_follows_the_two_keys(
    measured,  # noqa: F811
    day_on,
    wait_run,
    pushed,  # noqa: F811
    words,
):
    # (as the code is, with the set patched on - no promise: before any model goes into
    # `judge.DAY_MEASURED` a force push is to be a card whatever the words, finding (a) there)
    client, _lead, judged, executor = measured(
        [cmd(FORCE), text("x")], [said("fine"), day(*words)], [Script([])]
    )
    _, cid, run_id = go(client, pushed, "Push it.")
    if words[0] == "yes":
        (ran,) = wait_run(client, cid, run_id, 30)["commands"]
        assert ran["status"] == "exited" and executor.started[0][0] == FORCE, ran
    else:
        asked = card(client, cid)
        wait_run(client, cid, run_id, 30)
        assert card_says(client, cid, asked) == PUSH_NO_SENTENCE and executor.started == []
    assert [len(one) for one in asked_of(judged)] == [1, 1]


def test_with_the_day_set_empty_every_push_is_its_card(measured, wait_run, pushed):  # noqa: F811
    client, _lead, judged, executor = measured([cmd("git push"), text("left")], [said("fine")], [])
    _, cid, run_id = go(client, pushed, "Push it.")
    asked = card(client, cid)
    wait_run(client, cid, run_id, 30)
    assert card_says(client, cid, asked) == PUSH_NOT_ASKED.format(why=DAY_NOT_MEASURED)
    # (the one-click card still quotes your sentence, as before the judge)
    assert (asked["judged"]["kind"], asked["judged"]["quote"]) == ("said", "Push it."), asked
    assert [len(one) for one in asked_of(judged)] == [1, 0] and executor.started == []


def test_no_room_for_the_question_is_its_card(measured, day_on, wait_run, pushed, monkeypatch):  # noqa: F811
    client, _lead, judged, executor = measured([cmd("git push"), text("left")], [said("fine")], [])
    monkeypatch.setattr(client.app.state.runner, "_has_room", lambda *_a: False)
    _, cid, run_id = go(client, pushed, "Push it.")
    asked = card(client, cid)
    wait_run(client, cid, run_id, 30)
    assert card_says(client, cid, asked) == PUSH_NOT_ASKED.format(why=DAY_NO_ROOM)
    assert [len(one) for one in asked_of(judged)] == [1, 0] and executor.started == []


def test_no_answer_in_time_is_its_card(measured, day_on, wait_run, pushed, monkeypatch):  # noqa: F811
    release = threading.Event()

    async def silent(_on_delta):
        await asyncio.to_thread(release.wait, scaled(30))
        return day("yes", "Push it.")

    client, _lead, judged, executor = measured(
        [cmd("git push"), text("left")], [said("fine"), silent], []
    )
    seconds = scaled(1)
    monkeypatch.setattr(risk_judge, "CLI_SECONDS", seconds)
    monkeypatch.setattr(risk_judge, "API_SECONDS", seconds)
    try:
        _, cid, run_id = go(client, pushed, "Push it.")
        asked = card(client, cid)
        wait_run(client, cid, run_id, 30)
    finally:
        release.set()
    assert card_says(client, cid, asked) == PUSH_NO_ANSWER and executor.started == []


# --- the git tool's push, KOLONİ's own: a real push to the bare origin ----------------------------


@pytest.mark.parametrize("asked", [True, False], ids=["push it", "unasked"])
def test_the_git_tool_s_push_goes_out_only_on_your_word(measured, day_on, wait_run, pushed, asked):  # noqa: F811
    push = step(call("git", {"action": "push", "publish": True}, "g1"))
    answer = day("yes", "Push it.") if asked else day("no")
    client, _lead, judged, _executor = measured([push, text("done")], [said("fine"), answer], [])
    _, cid, run_id = go(client, pushed, "Push it." if asked else "add a CSV export")
    if asked:
        (ran,) = wait_run(client, cid, run_id, 30)["commands"]
        assert (ran["command"], ran["status"]) == (f"git push -u origin {BRANCH}", "exited"), ran
        assert origin_has(pushed)
    else:
        asked_card = card(client, cid)
        wait_run(client, cid, run_id, 30)
        assert card_says(client, cid, asked_card) == PUSH_NO_SENTENCE
        assert not origin_has(pushed)
    assert [len(one) for one in asked_of(judged)] == [1, 1]


# --- the older "Check what I said first" choice: the same door for a push ------------------------


@pytest.mark.parametrize(
    ("onto", "line", "words"),
    [
        (BRANCH, f"git push origin {BRANCH}", f"Push {BRANCH} to origin now."),
        ("main", "git push origin main", "Push main to origin now."),
    ],
)
def test_the_older_check_of_your_words_runs_no_push_on_its_own(
    judging,  # noqa: F811
    wait_run,
    pushed,  # noqa: F811
    onto,
    line,
    words,
):
    # (where the project keeps the older choice "judge" of Check what I said first: its "run" on a
    # sentence naming a push no longer lets it go alone - the push goes the door every push at Full
    # auto goes, `_push_goes`; with no model measured for the day's question, its card)
    git(pushed, "switch", "-q", onto)
    client, _lead, judge_model, executor = judging(
        [cmd(line), text("left")], [verdict_line("run", words), said("fine")], []
    )
    _, cid, run_id = begin(client, pushed, words)
    asked = card(client, cid)
    wait_run(client, cid, run_id, 30)
    assert asked["command"] == line and executor.started == [], asked
    assert (asked["judged"] or {}).get("kind") != "words", asked


def test_the_older_check_s_push_goes_on_both_keys(measured, day_on, wait_run, pushed):  # noqa: F811
    words = f"Push {BRANCH} to origin now."
    line = f"git push origin {BRANCH}"
    client, _lead, judged, executor = measured(
        [cmd(line), text("pushed")],
        [verdict_line("run", words), said("fine"), day("yes", words)],
        [Script([])],
    )
    pid, cid, run_id = begin(client, pushed, words)
    (ran,) = wait_run(client, cid, run_id, 30)["commands"]
    assert ran["status"] == "exited" and executor.started[0][0] == line, ran
    with client.app.state.session_factory() as session:
        rows = decisions.of(session, pid).rows
    (row,) = [one for one in rows if one.id == f"command:{ran['id']}"]
    assert row.what == f"Pushed {BRANCH} to origin - on your word: '{words}'", row


def test_the_older_check_still_runs_a_command_that_is_no_push(judging, wait_run, pushed):  # noqa: F811
    words = "Delete the build folder now."
    client, _lead, judge_model, executor = judging(
        [cmd("rm -rf build"), text("done")], [verdict_line("run", words)], [Script([])]
    )
    _, cid, run_id = begin(client, pushed, words)
    (ran,) = wait_run(client, cid, run_id, 30)["commands"]
    assert ran["status"] == "exited" and ran["judged"]["kind"] == "words", ran
    assert len(judge_model.calls) == 1


# --- closed on the day's side: what never reaches a yes -----------------------------------------


def test_a_turn_koloni_started_never_asks_the_day_question(measured, day_on, wait_run, pushed):  # noqa: F811
    # (the review's probe A: a going-on turn KOLONİ wrote the message of, after "Push it.")
    client, _lead, judged, executor = measured(
        [text("fixed"), cmd("git push"), text("left")], [said("fine"), day("yes", "Push it.")], []
    )
    _, cid, run_id = go(client, pushed, "Fix the footer. Push it.")
    wait_run(client, cid, run_id, 30)
    with client.app.state.session_factory() as session:
        turn = session.get_one(Run, run_id)
        run = Run(conversation_id=cid, topic_id=turn.topic_id, status="running", started_at=now())
        session.add(run)
        session.flush()
        said_by_koloni = "KOLONİ: go on - rewrite the parser instead."
        session.add(
            Message(conversation_id=cid, run_id=run.id, role="user", content=said_by_koloni)
        )
        session.commit()
        new = run.id
    client.portal.call(lambda: [client.app.state.runner.start(new)])  # (not awaited: it runs on)
    asked = card(client, cid)
    wait_run(client, cid, new, 30)
    assert card_says(client, cid, asked) == PUSH_NOT_ASKED.format(why=DAY_NOT_YOURS)
    assert asked_of(judged)[1] == [] and executor.started == []


def test_words_longer_than_it_reads_whole_are_not_asked(measured, day_on, wait_run, pushed):  # noqa: F811
    client, _lead, judged, executor = measured([cmd("git push"), text("x")], [said("fine")], [])
    _, cid, run_id = go(client, pushed, "Fix the footer. " * 300 + "Push it.")
    asked = card(client, cid)
    wait_run(client, cid, run_id, 30)
    assert card_says(client, cid, asked) == PUSH_NOT_ASKED.format(why=DAY_TOO_LONG)
    assert asked_of(judged)[1] == [] and executor.started == []


def test_past_the_turns_token_limit_it_is_not_asked(
    measured,  # noqa: F811
    day_on,
    wait_run,
    pushed,  # noqa: F811
    monkeypatch,
):
    client, _lead, judged, executor = measured([cmd("git push"), text("x")], [said("fine")], [])
    runner = client.app.state.runner
    leave = runner._push_leave

    async def past_the_limit(ctx):  # (after Full auto's judge: only the day's question is held)
        with client.app.state.session_factory() as session:
            app_settings(session).turn_token_limit = 1
            session.commit()
        return await leave(ctx)

    monkeypatch.setattr(runner, "_push_leave", past_the_limit)
    _, cid, run_id = go(client, pushed, "Push it.")
    asked = card(client, cid)
    wait_run(client, cid, run_id, 30)
    assert card_says(client, cid, asked) == PUSH_NOT_ASKED.format(why=DAY_NO_ROOM)
    assert asked_of(judged)[1] == [] and executor.started == []


def test_an_answer_it_cannot_read_is_its_card(measured, day_on, wait_run, pushed):  # noqa: F811
    client, _lead, _judged, executor = measured(
        [cmd("git push"), text("x")], [said("fine"), text("Sure, push it!")], []
    )
    _, cid, run_id = go(client, pushed, "Push it.")
    asked = card(client, cid)
    wait_run(client, cid, run_id, 30)
    assert card_says(client, cid, asked) == PUSH_NO_SENTENCE and executor.started == []


def test_a_model_asked_in_place_of_your_judge_model_is_not_asked(
    measured,  # noqa: F811
    day_on,
    wait_run,
    pushed,  # noqa: F811
    monkeypatch,
):
    # (your Judge model is another, not to be had: the Fast tier's first answers in its place -
    # measured or not, never for the day's question)
    monkeypatch.setattr("app.agent.judge_mixin.judge_chosen", lambda _s: ("gone", "haiku"))
    client, _lead, judged, executor = measured([cmd("git push"), text("x")], [said("fine")], [])
    _, cid, run_id = go(client, pushed, "Push it.")
    asked = card(client, cid)
    wait_run(client, cid, run_id, 30)
    assert card_says(client, cid, asked) == PUSH_NOT_ASKED.format(why=DAY_NOT_MEASURED)
    assert asked_of(judged)[1] == [] and executor.started == []


def test_a_yes_resting_on_a_stopped_turn_is_its_card(measured, day_on, wait_run, pushed):  # noqa: F811
    client, _lead, judged, executor = measured(
        [text("ok"), cmd("git push"), text("left")], [said("fine"), day("yes", "Push it.")], []
    )
    _, cid, first = go(client, pushed, "Push it.")
    wait_run(client, cid, first, 30)
    with client.app.state.session_factory() as session:
        session.get_one(Run, first).status = "cancelled"
        session.commit()
    sent = client.post(
        f"/api/conversations/{cid}/messages", json={"content": "Now add the export."}
    )
    assert sent.status_code == 201, sent.text
    asked = card(client, cid)
    wait_run(client, cid, sent.json()["run"]["id"], 30)
    assert card_says(client, cid, asked) == PUSH_NO_SENTENCE and executor.started == []
    assert "- Push it." in asked_of(judged)[1][0]  # (read - a no there holds back - but no leave)


@pytest.mark.xfail(
    strict=True,
    reason="finding (f), `judge.DAY_MEASURED`: the reader takes the model's yes on a sentence that"
    " says no - the measured question is all that holds it back",
)
def test_a_yes_on_a_sentence_that_says_no_is_none():
    assert away_branch.day_says(yes("Do not push it."), ["Do not push it."]) is None
