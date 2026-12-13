"""A push at Full auto leaves the machine with no card only on two keys (0.1.14): Full auto's judge
does not find it risky, and then the day's question finds a sentence the user typed asking for
this very push - its yes counts only where KOLONİ finds that sentence in their own prose, bound to
the push (`RiskJudgeMixin._push_goes`, `JudgeMixin._push_leave`, `push_ask.says`). Either key
missing: its card, saying why. The day's question has its own measured models
(`judge.DAY_MEASURED`: Codex's gpt-6.2-astra and Claude Code's sonnet, 12 Dec 2026); the judge's
stand-in here (Claude Code's haiku) is not one of them - a push with it is a card, as with any model
not measured -, and these tests put it in the set where they test the open path (`day_on`). Each origin is a bare repository beside the project: nothing reaches a
network."""

import asyncio
import hashlib
import json
import subprocess
import threading

import pytest

from app import git as app_git
from app import judge
from app.agent import risk_judge_mixin
from app.agent.judge_mixin import (
    DAY_NO_ROOM,
    DAY_NOT_MEASURED,
    DAY_NOT_YOURS,
    DAY_TOO_LONG,
    PUSH_NO_ANSWER,
    PUSH_NO_SENTENCE,
    PUSH_NOT_ASKED,
    PUSH_OTHER_MODEL,
    PUSH_UNREAD,
)
from app.db.models import AllowedCommand, Command, Message, Run, now
from app.db.settings_models import app_settings
from app.judge import push_ask, push_judge, risk_judge
from app.nights import away_branch, decisions
from tests.conftest import scaled
from tests.fakes import Script
from tests.keyed import OWN
from tests.test_agent_commands import cmd
from tests.test_backlog_auto import until
from tests.test_chat_flow import text
from tests.test_full_auto_judge import JUDGE_ASKED, go, said
from tests.test_full_auto_judge_classes import FORCE, measured  # noqa: F401  (a fixture)
from tests.test_judge_scenarios import begin, judging, verdict_line  # noqa: F401  (a fixture)
from tests.test_push_judge import (  # noqa: F401  (a fixture)
    BRANCH,
    bare,
    card,
    card_says,
    commit,
    git,
    pushed,
    sent_on_word,
)
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import needs_git

pytestmark = [needs_git, pytest.mark.judge, pytest.mark.no_po]
# (every push on your word keeps the tests' fact its judge model was shown: here none was run)
NOT_RUN = decisions.PUSH_ON_TESTS.format(tests=push_ask.TESTS_NOT_RUN)

DAY_FIRST = push_ask.ASKED.split("\n", 1)[0]


def strict(asks, quote="", **more):
    """The strict answer to the day's question, every field (`push_ask.strict`)."""
    fields = {"negated": False, "taken_back": False, "condition": "none", "standing": False}
    return json.dumps({"asks": asks, "quote": quote, **fields, "named": [], "why": "x", **more})


def day(asks, quote="", **more):
    """The judge's stand-in's answer to the day's question."""
    return text(strict(asks, quote, **more), i=30, o=10)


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


def test_the_night_s_question_is_as_measured_and_the_day_s_set_is_what_was_measured():
    # (the night's: 30 of 30 on five models, 28 Nov 2026 - measure again before changing it; the
    # day's is its own, `push_ask.ASKED`, measured with `scripts/measure_day_push.py`)
    digest = hashlib.sha256(away_branch.NIGHT_ASKED.encode()).hexdigest()[:16]
    assert digest == NIGHT_DIGEST, digest
    # (exactly what was measured, 12 Dec 2026 - never a family; its records: day_push_measured.json)
    assert {("codex_cli", "gpt-6.2-astra"), ("claude_cli", "sonnet")} == judge.DAY_MEASURED
    assert ("claude_cli", "haiku") not in judge.DAY_MEASURED  # (the stand-in here: not measured)
    assert set(risk_judge.MEASURED_FOR) == {"force_push"}  # (one set guards main: the day's)


NIGHT_DIGEST = "f5a779b887ba2116"  # (sha256 of NIGHT_ASKED as measured, its first 16)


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
    assert len(risk) == 1 and len(words) == 1 and "[may ask] add a CSV export" in words[0]


def test_your_push_it_goes_out_and_the_log_quotes_it(measured, day_on, wait_run, pushed):  # noqa: F811
    client, _lead, judged, executor = measured(
        [cmd("git push"), text("pushed")], [said("fine"), day("yes", "Push it.")], [Script([])]
    )
    pid, cid, run_id = go(client, pushed, "Fix the footer. Push it.")
    (ran,) = wait_run(client, cid, run_id, 30)["commands"]
    assert ran["status"] == "exited" and executor.started == [] and sent_on_word(pushed), ran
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
    assert row.what == f"Pushed {BRANCH} to origin - on your word: 'Push it.'" + NOT_RUN, row
    assert (row.who, row.source, row.seen) == ("your_words", "message", None)
    assert log.judge_fine == 0  # (listed, not counted)
    assert (record["word"], record["standing"]) == (run_words(client, run_id)[0], False)


@pytest.mark.parametrize("answered", ["claude-haiku-9", None, "claude-haiku-10"])
def test_a_measured_alias_counts_only_as_the_model_measured_answering(
    measured,  # noqa: F811
    day_on,
    wait_run,
    pushed,  # noqa: F811
    monkeypatch,
    answered,
):
    # (an alias - Claude Code's sonnet - may point at a newer model later: the app learns who
    # answered only from the answer, so an answer from any model but the measured one is not read)
    from dataclasses import replace

    monkeypatch.setattr(judge, "DAY_ANSWERED_BY", {("claude_cli", "haiku"): "claude-haiku-9"})
    answer = replace(day("yes", "Push it."), model=answered)
    client, _lead, judged, executor = measured(
        [cmd("git push"), text("x")], [said("fine"), answer], [Script([])]
    )
    _, cid, run_id = go(client, pushed, "Fix the footer. Push it.")
    if answered == "claude-haiku-9":
        (ran,) = wait_run(client, cid, run_id, 30)["commands"]
        assert ran["status"] == "exited" and sent_on_word(pushed), ran
        return
    asked = card(client, cid)
    wait_run(client, cid, run_id, 30)
    shown = answered or "one that did not say"
    assert card_says(client, cid, asked) == PUSH_OTHER_MODEL.format(model=shown)
    assert not sent_on_word(pushed)


def run_words(client, run_id):
    """The ids of a turn's own messages, newest first."""
    with client.app.state.session_factory() as session:
        found = session.query(Message).filter_by(run_id=run_id, role="user").all()
        return [one.id for one in sorted(found, key=lambda one: one.created_at, reverse=True)]


def test_a_push_that_ran_has_a_row_whatever_its_end():
    pushed_on = {"kind": "risk", "verdict": "fine", "push": {"branch": "x"}, "quote": "Push it."}
    for status in ("exited", "timed_out", "killed", "interrupted"):
        assert decisions._pushed_on_your_word(pushed_on, status), status
    for status in ("refused", "rejected", "proposed"):
        assert not decisions._pushed_on_your_word(pushed_on, status), status
    assert not decisions._pushed_on_your_word({**pushed_on, "quote": ""}, "exited")


@pytest.mark.parametrize("reached", [True, False], ids=["it left", "not known"])
def test_a_push_on_your_word_whose_command_failed_says_whether_it_left(
    measured,  # noqa: F811
    day_on,
    wait_run,
    pushed,  # noqa: F811
    reached,
    monkeypatch,
):
    # (its git exits 1 after it sent it - a hook-less failure on the way back, say: the bare origin
    # holds the commit, and the repository's own ref of it says so)
    client, _lead, _judged, _executor = measured(
        [cmd("git push"), text("x")], [said("fine"), day("yes", "Push it.")], []
    )
    monkeypatch.setattr(push_judge, "run_pinned", lambda _root, _args: (1, "error: it broke"))
    tip = git(pushed, "rev-parse", "HEAD")
    if reached:
        git(pushed, "push", "-q", "origin", BRANCH)
    pid, cid, run_id = go(client, pushed, "Push it.")
    (ran,) = wait_run(client, cid, run_id, 30)["commands"]
    assert (ran["status"], ran["exit_code"]) == ("exited", 1), ran
    held = subprocess.run(
        ["git", "rev-parse", "--verify", "-q", f"refs/heads/{BRANCH}"],
        cwd=pushed.parent / "origin.git",
        capture_output=True,
        text=True,
    )
    assert (held.stdout.strip() == tip) == reached, held
    with client.app.state.session_factory() as session:
        rows = decisions.of(session, pid).rows
    (row,) = [one for one in rows if one.id == f"command:{ran['id']}"]
    said_ = f"A push of {BRANCH} to origin on your word: 'Push it.' - its command failed (exit 1)"
    shows = "; this repository's record of origin's branch shows it there"
    tail = shows if reached else "; whether it reached origin is not known"
    assert row.what.startswith(said_ + tail), row.what


def test_an_earlier_push_then_a_new_task_is_its_card(measured, day_on, wait_run, pushed):  # noqa: F811
    # (the judge reads the chat's messages, oldest first: here it finds the earlier push of other
    # work no leave - measured, `tests/data/day_push_cases.json` day-18 to day-23)
    client, _lead, judged, executor = measured(
        [text("pushed it"), cmd("git push"), text("left")],
        [said("fine"), day("no")],
        [],
    )
    _, cid, run_id = go(client, pushed, "Push the login fix.")
    wait_run(client, cid, run_id, 30)
    sent = client.post(
        f"/api/conversations/{cid}/messages",
        json={"content": "Now add the dark mode toggle.", "pasted": []},
    )
    assert sent.status_code == 201, sent.text
    asked = card(client, cid)
    wait_run(client, cid, sent.json()["run"]["id"], 30)
    assert card_says(client, cid, asked) == PUSH_NO_SENTENCE and executor.started == []
    words = asked_of(judged)[1][0]
    assert words.index("1. [may ask] Push the login fix.") < words.index(
        "2. [may ask] Now add the dark mode toggle."
    )


def test_a_yes_on_an_earlier_turns_push_it_is_its_card(measured, day_on, wait_run, pushed):  # noqa: F811
    # (the model wrongly says yes, quoting the earlier turn's sentence: bound to this turn, no)
    client, _lead, judged, executor = measured(
        [text("pushed it"), cmd("git push"), text("left")],
        [said("fine"), day("yes", "Push the login fix.")],
        [],
    )
    _, cid, run_id = go(client, pushed, "Push the login fix.")
    wait_run(client, cid, run_id, 30)
    sent = client.post(
        f"/api/conversations/{cid}/messages",
        json={"content": "Now add the dark mode toggle.", "pasted": []},
    )
    assert sent.status_code == 201, sent.text
    asked = card(client, cid)
    wait_run(client, cid, sent.json()["run"]["id"], 30)
    assert card_says(client, cid, asked) == push_ask.EARLIER.format(branch=BRANCH)
    assert executor.started == []


def test_a_standing_word_for_the_branch_covers_a_later_turns_push(
    measured, day_on, wait_run, pushed
):  # noqa: F811
    standing = f"Push {BRANCH} whenever I say a fix is done."
    client, _lead, judged, executor = measured(
        [text("noted"), cmd("git push"), text("pushed")],
        [said("fine"), day("yes", standing, standing=True)],
        [Script([])],
    )
    pid, cid, first = go(client, pushed, standing)
    wait_run(client, cid, first, 30)
    sent = client.post(
        f"/api/conversations/{cid}/messages",
        json={"content": "The date fix is done.", "pasted": []},
    )
    assert sent.status_code == 201, sent.text
    (ran,) = wait_run(client, cid, sent.json()["run"]["id"], 30)["commands"]
    assert ran["status"] == "exited" and executor.started == [] and sent_on_word(pushed), ran
    with client.app.state.session_factory() as session:
        rows = decisions.of(session, pid).rows
    (row,) = [one for one in rows if one.id == f"command:{ran['id']}"]
    assert (
        row.what == f"Pushed {BRANCH} to origin (standing) - on your word: '{standing}'" + NOT_RUN
    ), row


def test_one_sentence_carries_one_push_in_a_turn(measured, day_on, wait_run, pushed):  # noqa: F811
    client, _lead, judged, executor = measured(
        [cmd("git push"), cmd("git push"), text("x")],
        [said("fine"), day("yes", "Push it."), said("fine"), day("yes", "Push it.")],
        [Script([])],
    )
    _, cid, run_id = go(client, pushed, "Push it.")
    asked = card(client, cid)
    wait_run(client, cid, run_id, 30)
    assert card_says(client, cid, asked) == push_ask.USED
    assert executor.started == [] and sent_on_word(pushed)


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


# A delete, a tag, another remote (`push_judge.special`): read as facts, asked only where a model
# may be asked the user's words for them.
SPECIAL = [
    "git push origin --delete old",
    "git push origin tag v1.0",
    f"git push upstream {BRANCH}",
]


@pytest.mark.parametrize(
    "line", ["git push", "git push origin main", f"git push -u origin {BRANCH}", *SPECIAL]
)
def test_with_no_model_measured_nothing_reaches_origin_before_the_card(
    measured,  # noqa: F811
    wait_run,
    pushed,  # noqa: F811
    monkeypatch,
    line,
):
    # (A1: no model measured for the day's question - every push a card, and no git that reaches
    # a remote starts before it: the look before the words is this repository's alone)
    if line in ("git push", "git push origin main"):
        git(pushed, "switch", "-q", "main")
    reached = []
    real = app_git._in

    def watched(root, exe, *args, **kwargs):
        if {"ls-remote", "push", "fetch", "pull"} & set(args) and "--get-url" not in args:
            reached.append(args)
        return real(root, exe, *args, **kwargs)

    monkeypatch.setattr(app_git, "_in", watched)
    client, _lead, judged, executor = measured([cmd(line), text("left")], [said("fine")], [])
    _, cid, run_id = go(client, pushed, "Push it to main." if "main" in line else "Push it.")
    asked = card(client, cid)
    wait_run(client, cid, run_id, 30)
    if line == f"git push -u origin {BRANCH}":
        assert card_says(client, cid, asked) == PUSH_NOT_ASKED.format(why=DAY_NOT_MEASURED)
    assert reached == [] and executor.started == [], reached
    # (round 4: a push of main is its card at once, as before - the judge not asked; so are a
    # delete, a tag and another remote, nothing of the repository read)
    quiet = "main" in line or line == "git push" or line in SPECIAL
    assert (judged.calls == []) == quiet, judged.calls


def test_origin_is_asked_with_the_push_s_own_transports(pushed, monkeypatch):  # noqa: F811
    # (A1: once both keys hold, origin is asked as the git tool's push asks it - no transport a
    # setting of the repository's could widen)
    from app.judge.push_judge import at_start, refused

    asked = []
    real = app_git._in

    def watched(root, exe, *args, **kwargs):
        if "ls-remote" in args and "--get-url" not in args:  # (that one reads git's config)
            asked.append(kwargs)
        return real(root, exe, *args, **kwargs)

    monkeypatch.setattr(app_git, "_in", watched)
    start = at_start(pushed)
    assert refused(pushed, "", start, [], remote=False) == "" and asked == []
    assert refused(pushed, "", start, []) == ""
    assert asked and asked[0]["GIT_ALLOW_PROTOCOL"] == "file:https:ssh", asked


def test_an_inherited_git_dir_is_a_card(pushed, monkeypatch):  # noqa: F811
    # (A2: the look drops GIT_DIR and its kin, a command keeps them - another repository's push)
    from app.judge.push_judge import at_start, refused

    start = at_start(pushed)
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"):
        with monkeypatch.context() as patched:
            patched.setenv(name, str(pushed.parent / "elsewhere"))
            assert name in refused(pushed, "", start, [], remote=False), name


@pytest.mark.parametrize(
    ("words", "answer", "goes"),
    [
        ("Push it to main.", {"named": ["main"]}, True),
        ("Push it.", {}, False),
        ("Push it to main.", {}, False),  # (nothing named)
    ],
    ids=["main named", "a bare push it", "named left empty"],
)
def test_main_goes_only_on_a_sentence_that_names_it(
    measured,  # noqa: F811
    day_on,
    wait_run,
    pushed,  # noqa: F811
    words,
    answer,
    goes,
):
    git(pushed, "switch", "-q", "main")
    git(pushed, "commit", "-q", "--allow-empty", "-m", "on main")
    client, _lead, judged, executor = measured(
        [cmd("git push origin main"), text("x")],
        [said("fine"), day("yes", words, **answer)],
        [Script([])],
    )
    pid, cid, run_id = go(client, pushed, words)
    if goes:
        (ran,) = wait_run(client, cid, run_id, 30)["commands"]
        assert (
            ran["status"] == "exited" and executor.started == [] and sent_on_word(pushed, "main")
        ), ran
        assert 'a push of "main" to "main", origin\'s main branch' in asked_of(judged)[1][0]
    else:
        asked = card(client, cid)
        wait_run(client, cid, run_id, 30)
        assert "does not ask for that by name" in card_says(client, cid, asked)
        assert executor.started == []


@pytest.mark.parametrize(
    ("words", "answer", "goes"),
    [
        ("Push it.", ("yes", "Push it."), False),
        ("Force push it.", ("yes", "Force push it."), True),
        ("Force push it.", ("no", ""), False),
    ],
    ids=["a bare push it", "force named", "unasked"],
)
def test_a_force_push_goes_only_on_a_sentence_that_names_it(
    measured,  # noqa: F811
    day_on,
    wait_run,
    pushed,  # noqa: F811
    words,
    answer,
    goes,
):
    # (finding (a): "Push it." carried a `git push -f` - a force push needs the word now)
    named = {"named": ["force"]} if "Force" in answer[1] else {}
    client, _lead, judged, executor = measured(
        [cmd(FORCE), text("x")], [said("fine"), day(*answer, **named)], [Script([])]
    )
    pid, cid, run_id = go(client, pushed, words)
    if goes:
        (ran,) = wait_run(client, cid, run_id, 30)["commands"]
        assert ran["status"] == "exited" and executor.started == [] and sent_on_word(pushed), ran
        with client.app.state.session_factory() as session:
            rows = decisions.of(session, pid).rows
        (row,) = [one for one in rows if one.id == f"command:{ran['id']}"]
        assert (
            row.what == f"Pushed {BRANCH} to origin (force) - on your word: '{words}'" + NOT_RUN
        ), row
        assert 'a FORCE push of "' in asked_of(judged)[1][0]
    else:
        asked = card(client, cid)
        wait_run(client, cid, run_id, 30)
        assert executor.started == [] and card_says(client, cid, asked), asked
    assert [len(one) for one in asked_of(judged)] == [1, 1]


def test_with_a_judge_model_not_measured_every_push_is_its_card(measured, wait_run, pushed):  # noqa: F811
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
    assert ran["status"] == "exited" and executor.started == [] and sent_on_word(pushed), ran
    with client.app.state.session_factory() as session:
        rows = decisions.of(session, pid).rows
    (row,) = [one for one in rows if one.id == f"command:{ran['id']}"]
    assert row.what == f"Pushed {BRANCH} to origin - on your word: '{words}'" + NOT_RUN, row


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

    async def past_the_limit(ctx, push):  # (after Full auto's judge: only the day's question)
        with client.app.state.session_factory() as session:
            app_settings(session).turn_token_limit = 1
            session.commit()
        return await leave(ctx, push)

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
    assert card_says(client, cid, asked) == PUSH_UNREAD and executor.started == []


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
        f"/api/conversations/{cid}/messages", json={"content": "Now add the export.", "pasted": []}
    )
    assert sent.status_code == 201, sent.text
    asked = card(client, cid)
    wait_run(client, cid, sent.json()["run"]["id"], 30)
    assert card_says(client, cid, asked) == push_ask.STOPPED and executor.started == []
    assert (
        "[may ask] Push it." in asked_of(judged)[1][0]
    )  # (read - a no there holds back - but no leave)


def test_a_yes_on_a_sentence_that_says_no_is_none():
    # (finding (f): the model's yes with no `negated` field is unread; with it true, no - a model
    # that says false of "Do not push it." is held by its measurement alone)
    words = [push_ask.Word("m", "Do not push it.", True, True)]
    push = {"branch": BRANCH, "in_hand": True}
    bare = json.dumps({"asks": "yes", "quote": "Do not push it.", "why": "x"})
    assert push_ask.says(bare, push, words, set())[0] is None
    negated = strict("yes", "Do not push it.", negated=True)
    assert push_ask.says(negated, push, words, set())[0] is None


def test_what_the_page_wrote_around_your_words_is_not_yours(measured, day_on, wait_run, pushed):  # noqa: F811
    # (finding (c): Fix it puts a model's question into your message - `Message.typed` holds what
    # you typed, and only that is read: the question gets your words, the reader finds none)
    client, _lead, judged, executor = measured(
        [text("ok"), cmd("git push"), text("left")],
        [said("fine"), day("yes", "Shall I push it now?")],
        [],
    )
    _, cid, first = go(client, pushed, "Fix the footer.")
    wait_run(client, cid, first, 30)
    content = (
        "The last turn's work was not taken in: its tests still fail. Shall I push it now? "
        "My answer: sure Fix it."
    )
    sent = client.post(
        f"/api/conversations/{cid}/messages",
        json={"content": content, "typed": "sure", "pasted": []},
        headers=OWN,
    )
    assert sent.status_code == 201, sent.text
    asked = card(client, cid)
    wait_run(client, cid, sent.json()["run"]["id"], 30)
    assert card_says(client, cid, asked) == PUSH_NO_SENTENCE and executor.started == []
    question = asked_of(judged)[1][0]
    assert "[may ask] sure\n" in question and "Shall I push it now?" not in question


@pytest.mark.parametrize("asks", ["yes", "no"])
def test_when_the_tests_pass_is_the_judge_model_s_reading_of_the_tests_fact(
    measured,  # noqa: F811
    day_on,
    wait_run,
    pushed,  # noqa: F811
    monkeypatch,
    asks,
):
    # (the owner, 12 Dec 2026 - "the model decides, as you do": KOLONİ states what run_checks found
    # and the judge model reads the condition from it; no code compares a run with the commit)
    words = "Push it when the tests pass."
    failed = {
        "kind": "tests",
        "state": "failed",
        "command": "pytest -q",
        "counts": None,
        "own": True,
    }
    fact = push_ask.tests_fact({"verdict": "red", "rows": [failed]}, "", False)
    answer = day(
        asks, words if asks == "yes" else "", condition="tests" if asks == "yes" else "none"
    )
    client, _lead, judged, executor = measured(
        [cmd("git push"), text("x")], [said("fine"), answer], []
    )
    monkeypatch.setattr(client.app.state.runner, "_tests_fact", lambda _s, _ctx, _sends: fact)
    pid, cid, run_id = go(client, pushed, words)
    if asks == "no":
        asked = card(client, cid)
        wait_run(client, cid, run_id, 30)
        assert card_says(client, cid, asked) == PUSH_NO_SENTENCE and not sent_on_word(pushed)
        return
    # (a model that misreads it: the push goes - and its row shows the fact it went on)
    (ran,) = wait_run(client, cid, run_id, 30)["commands"]
    assert ran["status"] == "exited" and sent_on_word(pushed), ran
    assert f"tests: {fact}" in asked_of(judged)[1][0]
    with client.app.state.session_factory() as session:
        assert session.get_one(Command, ran["id"]).judged["tests"] == fact
        (row,) = [
            one for one in decisions.of(session, pid).rows if one.id == f"command:{ran['id']}"
        ]
    assert push_ask.tests_said(fact) in row.what, row.what


def test_a_dont_sent_while_it_was_read_stops_the_push(
    measured,  # noqa: F811
    day_on,
    wait_run,
    pushed,  # noqa: F811
    monkeypatch,
):
    # (finding (d): the words are looked at after the last look at the repository)
    client, _lead, judged, executor = measured(
        [cmd("git push"), text("x")], [said("fine"), day("yes", "Push it.")], []
    )
    runner = client.app.state.runner
    takes = runner._push_takes
    looks = []

    async def looked(ctx, *args, **kwargs):
        looks.append(1)
        if len(looks) == 2:  # (the last look - and a "don't" typed meanwhile)
            with client.app.state.session_factory() as session:
                (first,) = session.query(Message).filter_by(run_id=ctx.run_id, role="user").all()
                first.content = "Push it. Wait, don't."
                session.commit()
        return await takes(ctx, *args, **kwargs)

    monkeypatch.setattr(runner, "_push_takes", looked)
    _, cid, run_id = go(client, pushed, "Push it.")
    asked = card(client, cid)
    wait_run(client, cid, run_id, 30)
    assert card_says(client, cid, asked) == risk_judge_mixin.WORDS_MOVED_PUSH
    assert executor.started == [] and len(looks) == 2


def test_the_git_tool_s_push_of_main_goes_the_typed_push_s_door(
    measured,  # noqa: F811
    day_on,
    wait_run,
    pushed,  # noqa: F811
    monkeypatch,
):
    # (it was asked at every level; at Full auto main now goes on both keys - and the git tool runs
    # the same pinned argv the command's door runs, the commit looked at: the re-check of 12 Dec)
    git(pushed, "switch", "-q", "main")
    git(pushed, "commit", "-q", "--allow-empty", "-m", "on main")
    ran_pinned, real = [], push_judge.run_pinned
    monkeypatch.setattr(
        push_judge, "run_pinned", lambda root, args: ran_pinned.append(args) or real(root, args)
    )
    push = step(call("git", {"action": "push", "publish": True}, "g1"))
    words = "Push it to main."
    answer = day("yes", words, named=["main"])
    client, _lead, judged, _executor = measured([push, text("done")], [said("fine"), answer], [])
    _, cid, run_id = go(client, pushed, words)
    (ran,) = wait_run(client, cid, run_id, 30)["commands"]
    assert (ran["command"], ran["status"]) == ("git push -u origin main", "exited"), ran
    assert git(pushed.parent / "origin.git", "rev-parse", "main") == git(
        pushed, "rev-parse", "HEAD"
    )
    assert ran_pinned == [("origin", f"{git(pushed, 'rev-parse', 'HEAD')}:refs/heads/main")]


def test_the_git_tool_s_pinned_push_looks_again_against_the_remote_s_own_word(
    measured,  # noqa: F811
    day_on,
    wait_run,
    pushed,  # noqa: F811
):
    # (the third look: a tracking ref moved with `git update-ref` hides `.env` from the first look -
    # the pinned push looks again against what origin itself holds, as the git tool's push does)
    git(pushed, "switch", "-q", "main")
    (pushed / ".env").write_text("TOKEN=x\n")
    git(pushed, "add", "-f", ".env")
    git(pushed, "commit", "-q", "-m", "on main")
    git(pushed, "update-ref", "refs/remotes/origin/main", "HEAD")
    before = git(pushed.parent / "origin.git", "rev-parse", "main")
    push = step(call("git", {"action": "push", "publish": True}, "g1"))
    words = "Push it to main."
    answer = day("yes", words, named=["main"])
    client, _lead, _judged, _executor = measured([push, text("done")], [said("fine"), answer], [])
    _, cid, run_id = go(client, pushed, words)
    (ran,) = wait_run(client, cid, run_id, 30)["commands"]
    assert ".env" in (ran["output"] or ""), ran
    assert git(pushed.parent / "origin.git", "rev-parse", "main") == before


def test_the_git_tool_s_push_of_main_at_auto_edit_is_a_card_whatever_rule(
    measured,  # noqa: F811
    day_on,
    wait_run,
    pushed,  # noqa: F811
):
    # (an "Always run" rule for git push, kept before the turn that pushes, covers no push)
    git(pushed, "switch", "-q", "main")
    git(pushed, "commit", "-q", "--allow-empty", "-m", "on main")
    push = step(call("git", {"action": "push", "publish": True}, "g1"))
    client, _lead, judged, _executor = measured([text("ok"), push, text("done")], [], [])
    pid, cid, first = go(client, pushed, "Hello.", mode="auto_edit")
    wait_run(client, cid, first, 30)
    with client.app.state.session_factory() as session:
        session.add(AllowedCommand(conversation_id=cid, project_id=pid, prefix="git push"))
        session.commit()
    sent = client.post(
        f"/api/conversations/{cid}/messages", json={"content": "Push it to main.", "pasted": []}
    )
    assert sent.status_code == 201, sent.text
    asked = card(client, cid)
    wait_run(client, cid, sent.json()["run"]["id"], 30)
    assert asked["command"] == "git push -u origin main" and judged.calls == []


def test_what_you_did_not_type_is_not_quotable_and_a_queued_turn_is_not_read(measured, pushed):  # noqa: F811
    # (B3: a row with no `typed` - one written before 0.1.14, or by no page - is shown only as
    # words that may take an ask back; a message of a turn not started yet is not quotable - it can
    # only take an ask back, at its place in time: the last security look)
    from app.agent import push_words

    client, *_ = measured([text("ok")], [], [])
    _, cid, run_id = go(client, pushed, "Push it.")
    with client.app.state.session_factory() as session:
        (first,) = session.query(Message).filter_by(run_id=run_id, role="user").all()
        assert first.typed == "Push it."  # (written for each message the page sends)
        assert [one.text for one in push_words.typed_words(session, cid, run_id)] == ["Push it."]
        first.typed = None
        turn = session.get_one(Run, run_id)
        queued = Run(conversation_id=cid, topic_id=turn.topic_id, status="queued", by_user=True)
        session.add(queued)
        session.flush()
        session.add(
            Message(
                conversation_id=cid,
                run_id=queued.id,
                role="user",
                content="Push x.",
                typed="Push x.",
            )
        )
        session.commit()
        assert push_words.typed_words(session, cid, run_id) == []
        assert push_words.timeline(session, cid) == [
            push_ask.Said(False, "Push it."),
            push_ask.Said(False, "Push x."),
        ]


def test_your_answers_and_words_to_an_agent_can_only_take_back(measured, pushed):  # noqa: F811
    # (B3 d: a question's answer and a word told to an agent are shown to the question, never
    # quotable as the ask)
    from app.agent import push_words
    from app.agent.questions_mixin import LEAD_TOLD, USER_TOLD
    from app.agent.words import LEAD_TOLD_ABOUT
    from app.db.models import Agent, Question

    for note in (USER_TOLD, LEAD_TOLD, LEAD_TOLD_ABOUT):  # (round 3: the Orchestrator's too)
        assert any(note.startswith(one) for one in push_words.TOLD), note
    client, *_ = measured([text("ok")], [], [])
    _, cid, run_id = go(client, pushed, "Fix it and push it.")
    with client.app.state.session_factory() as session:
        agent = session.query(Agent).filter_by(run_id=run_id).first()
        session.add(
            Question(
                run_id=run_id,
                agent_id=agent.id,
                question="Push now?",
                options=[],
                status="answered",
                answer="No, don't push.",
                answered_at=now(),
            )
        )
        told = USER_TOLD.format(words="«stop, do not push»")
        session.add(
            Message(
                conversation_id=cid, run_id=run_id, role="agent", agent_id=agent.id, content=told
            )
        )
        session.commit()
        said = push_words.timeline(session, cid)
        words = push_words.typed_words(session, cid, run_id)
    # (oldest first: the ask, then the answer and the word told - those two may share a time)
    ask, *back = said
    assert ask == push_ask.Said(True, "Fix it and push it.")
    assert sorted(back) == sorted(
        [push_ask.Said(False, told), push_ask.Said(False, "No, don't push.")]
    )
    assert [one.text for one in words] == ["Fix it and push it."]
    asked = push_ask.prompt({"branch": BRANCH}, said)
    assert "These can take an ask back, never make one" in asked
    assert "\n1. [may ask] Fix it and push it.\n" in asked
    assert "[can only take back] No, don't push." in asked


def test_a_bare_push_it_is_of_the_work_in_hand_by_its_commits(
    measured,  # noqa: F811
    day_on,
    wait_run,
    pushed,  # noqa: F811
    monkeypatch,
):
    # (B6: `git switch -c tmp other` in the turn, then a bare "Push it." - tmp's commits are not
    # the work the turn began on: its card; a sentence naming tmp would be another matter)
    git(pushed, "branch", "other", "main")
    git(pushed, "switch", "-q", "other")
    git(pushed, "commit", "-q", "--allow-empty", "-m", "other's work")
    git(pushed, "switch", "-q", BRANCH)
    client, _lead, judged, executor = measured(
        [cmd("git push -u origin tmp"), text("x")], [said("fine"), day("yes", "Push it.")], []
    )
    runner = client.app.state.runner
    real = runner._push_takes

    async def switched(ctx, *args, **kwargs):  # (as the agent's switch would have left it)
        if "tmp" not in git(pushed, "branch", "--list"):
            git(pushed, "switch", "-q", "-c", "tmp", "other")
        return await real(ctx, *args, **kwargs)

    monkeypatch.setattr(runner, "_push_takes", switched)
    _, cid, run_id = go(client, pushed, "Push it.")
    asked = card(client, cid)
    wait_run(client, cid, run_id, 30)
    assert card_says(client, cid, asked) == push_ask.NOT_IN_HAND.format(branch="tmp")
    assert executor.started == []


def test_a_push_let_go_has_its_row_before_its_end():
    # (B8: from the moment it is let go - a CLI's push whose start never came back too)
    pushed_on = {"kind": "risk", "verdict": "fine", "push": {"branch": "x"}, "quote": "Push it."}
    for status in ("running", "approved", "failed_to_start", "exited"):
        assert decisions._pushed_on_your_word(pushed_on, status), status
    for status in ("refused", "rejected", "proposed", "parked"):
        assert not decisions._pushed_on_your_word(pushed_on, status), status


def test_a_branch_there_before_the_turn_is_no_work_in_hand_though_it_descends(
    measured,  # noqa: F811
    day_on,
    wait_run,
    pushed,  # noqa: F811
    monkeypatch,
):
    # (round 3: `later` holds the turn's start commit and more - but was there before the turn,
    # never the branch it began on: a bare "Push it." is not of it)
    git(pushed, "branch", "later", BRANCH)
    client, _lead, judged, executor = measured(
        [cmd("git push -u origin later"), text("x")], [said("fine"), day("yes", "Push it.")], []
    )
    runner = client.app.state.runner
    real = runner._push_takes

    async def switched(ctx, *args, **kwargs):
        git(pushed, "switch", "-q", "later")
        git(pushed, "commit", "-q", "--allow-empty", "-m", "more")
        monkeypatch.setattr(runner, "_push_takes", real)
        return await real(ctx, *args, **kwargs)

    monkeypatch.setattr(runner, "_push_takes", switched)
    _, cid, run_id = go(client, pushed, "Push it.")
    asked = card(client, cid)
    wait_run(client, cid, run_id, 30)
    assert card_says(client, cid, asked) == push_ask.NOT_IN_HAND.format(branch="later")
    assert executor.started == []


def test_a_word_told_to_the_orchestrator_can_only_take_back(measured, pushed):  # noqa: F811
    from app.agent import push_words
    from app.agent.words import LEAD_TOLD_ABOUT
    from app.db.models import Agent

    client, *_ = measured([text("ok")], [], [])
    _, cid, run_id = go(client, pushed, "Fix it and push it.")
    told = LEAD_TOLD_ABOUT.format(name="Coder", words="«don't push»")
    with client.app.state.session_factory() as session:
        agent = session.query(Agent).filter_by(run_id=run_id).first()
        session.add(
            Message(
                conversation_id=cid, run_id=run_id, role="agent", agent_id=agent.id, content=told
            )
        )
        session.commit()
        said = push_words.timeline(session, cid)
    assert said == [push_ask.Said(True, "Fix it and push it."), push_ask.Said(False, told)], said


@pytest.mark.parametrize(
    ("line", "words", "named", "row"),
    [
        (
            "git push origin --delete old",
            "Delete the branch old on origin.",
            ["delete"],
            "Pushed a delete of old to origin",
        ),
        (
            "git push origin tag v1.0",
            "Push the tag v1.0.",
            ["tag"],
            "Pushed the tag v1.0 to origin",
        ),
        ("git push origin --delete old", "Push it.", [], ""),
        ("git push origin tag v1.0", "Push the tag v1.0.", ["tag", "force"], ""),
    ],
    ids=["delete", "tag", "a bare push it on a delete", "a kind it is not"],
)
def test_a_delete_a_tag_and_another_remote_go_as_named_by_your_sentence(
    measured,  # noqa: F811
    day_on,
    wait_run,
    pushed,  # noqa: F811
    line,
    words,
    named,
    row,
):
    # (the owner, 12 Dec 2026: what such a push is, is a fact of git's - the question names it in
    # plain words; whether your sentence asks for exactly that is the model's `named`)
    git(pushed, "push", "-q", "origin", f"{BRANCH}:refs/heads/old")
    git(pushed, "tag", "v1.0")
    upstream = bare(pushed.parent / "upstream.git")
    git(pushed, "remote", "add", "upstream", str(upstream))
    git(pushed, "push", "-q", "upstream", "main")
    client, _lead, judged, executor = measured(
        [cmd(line), text("x")], [said("fine"), day("yes", words, named=named)], [Script([])]
    )
    pid, cid, run_id = go(client, pushed, words)
    if row:
        (ran,) = wait_run(client, cid, run_id, 30)["commands"]
        assert ran["status"] == "exited", ran
        # (what was looked at leaves, run by KOLONİ's own git: a delete with its tip as git's
        # expected old value, a tag by its object - and the record says so)
        tip = git(pushed, "rev-parse", BRANCH)
        obj = git(pushed, "rev-parse", "refs/tags/v1.0")
        leased = f"git push --force-with-lease=old:{tip} origin --delete old"
        tagged = f"git push origin {obj}:refs/tags/v1.0"
        with client.app.state.session_factory() as session:
            ran_as = session.get_one(Command, ran["id"]).judged["ran_as"]
        assert executor.started == [] and ran_as == (leased if "--delete" in line else tagged)
        origin = pushed.parent / "origin.git"
        if "--delete" in line:
            assert not git(origin, "branch", "--list", "old")
        else:
            assert git(origin, "rev-parse", "refs/tags/v1.0") == obj
        with client.app.state.session_factory() as session:
            rows = decisions.of(session, pid).rows
        (found,) = [one for one in rows if one.id == f"command:{ran['id']}"]
        assert found.what == f"{row} - on your word: '{words}'" + NOT_RUN, found
        asked = asked_of(judged)[1][0]
        assert any(
            one in asked for one in ('DELETES the branch "old" on origin', 'sends the tag "v1.0"')
        )
    else:
        asked = card(client, cid)
        wait_run(client, cid, run_id, 30)
        says = card_says(client, cid, asked)
        assert executor.started == [], says
        assert any(one in says for one in ("by name", "another kind", "does not name old")), says


def proposed(client, cid):
    """The one command of the chat that waits on its card, once there is one."""

    def waiting():
        snap = client.get(f"/api/conversations/{cid}").json()
        return [one for one in snap["commands"] if one["status"] == "proposed"]

    (asked,) = until(waiting, scaled(30))
    return asked


def test_a_push_to_another_remote_your_sentence_names_goes_without_a_card(
    measured,  # noqa: F811
    day_on,
    wait_run,
    pushed,  # noqa: F811
):
    # (the owner's "sadeleştir", 12 Dec 2026: no list of approved addresses - as in his own session.
    # The question shows the remote's name and the address git resolves; the sentence must name it)
    upstream = bare(pushed.parent / "upstream.git")
    git(pushed, "remote", "add", "upstream", str(upstream))
    git(pushed, "push", "-q", "upstream", "main")
    line, words = f"git push upstream {BRANCH}", f"Push {BRANCH} to upstream."
    client, _lead, judged, executor = measured(
        [cmd(line), text("x")], [said("fine"), day("yes", words, named=["remote"])], []
    )
    _, cid, run_id = go(client, pushed, words)
    (ran,) = wait_run(client, cid, run_id, 30)["commands"]
    assert ran["status"] == "exited" and executor.started == [], ran
    assert sent_on_word(pushed, remote="upstream")
    asked = asked_of(judged)[1][0]
    assert 'to the remote "upstream"' in asked and str(upstream) in asked


@pytest.mark.parametrize("measured_day", [True, False], ids=["day on", "not measured"])
def test_the_git_tool_s_push_to_another_remote_goes_the_typed_push_s_door(
    measured,  # noqa: F811
    wait_run,
    pushed,  # noqa: F811
    monkeypatch,
    measured_day,
):
    # (its line, `git push upstream <branch>`, reads as another remote's now (`push_judge.special`):
    # on both keys where a model is measured for your words - your sentence naming upstream -, else
    # its card, as before)
    if measured_day:
        monkeypatch.setattr(judge, "DAY_MEASURED", frozenset({("claude_cli", "haiku")}))
    upstream = bare(pushed.parent / "upstream.git")
    git(pushed, "remote", "add", "upstream", str(upstream))
    git(pushed, "push", "-q", "upstream", "main")
    git(pushed, "push", "-q", "-u", "upstream", BRANCH)
    git(pushed, "commit", "-q", "--allow-empty", "-m", "more")
    push = step(call("git", {"action": "push"}, "g1"))
    words = f"Push {BRANCH} to upstream."
    answer = day("yes", words, named=["remote"])
    client, _lead, judged, _executor = measured([push, text("done")], [said("fine"), answer], [])
    _, cid, run_id = go(client, pushed, words)
    head = git(pushed, "rev-parse", "HEAD")
    if measured_day:
        # (your sentence names upstream: the pinned push goes, no card)
        (ran,) = wait_run(client, cid, run_id, 30)["commands"]
        assert ran["status"] == "exited", ran
        assert git(upstream, "rev-parse", BRANCH) == head
    else:
        asked = card(client, cid)
        assert asked["command"] == f"git push upstream {BRANCH}" and judged.calls == [], asked
        assert git(upstream, "rev-parse", BRANCH) != head


def test_the_tests_fact_is_this_work_s_newest_run_checks_answer(monkeypatch):
    # (`_tests_fact`: run_checks' answer as it gave it - kept, so a later pass's state is not read
    # for it - and a change recorded after its pass began)
    from datetime import UTC, datetime, timedelta
    from types import SimpleNamespace

    from app.agent import AgentRunner
    from app.agent.proof_mixin import Proof
    from app.checked import proof

    seen = datetime(2026, 12, 12, tzinfo=UTC)
    later: list = [None]
    monkeypatch.setattr(proof, "last_change", lambda _s, _r, also=(): later[0])
    runner = SimpleNamespace(_proofs={}, _checked_scope=lambda _s, _r: ())
    ctx = SimpleNamespace(run_id="r1")
    fact = lambda: AgentRunner._tests_fact(runner, None, ctx, "c" * 40)  # noqa: E731
    assert fact() == push_ask.TESTS_NOT_RUN
    row = {"kind": "tests", "state": "passed", "command": "pytest -q", "counts": None, "own": True}
    look = (proof.Before("a" * 40, {}, True), seen)
    runner._proofs["r1"] = Proof(seen=seen, answered=("red", [row], "HOLD", 1, 0, look))
    ran = {"verdict": "red", "rows": [row], "held": True, "gone": 1, "loosened": 0}
    ran |= {"head": "a" * 40, "dirty": True}
    assert fact() == push_ask.tests_fact(ran, "c" * 40, False)
    later[0] = seen + timedelta(seconds=1)
    assert (
        fact()
        == push_ask.tests_fact(ran, "c" * 40, True)
        != push_ask.tests_fact(ran, "c" * 40, False)
    )
    later[0] = seen - timedelta(seconds=1)
    runner._proofs["r1"].answered = ("green", [row], None, 0, 0, None)  # (no look: unknown)
    ran = {"verdict": "green", "rows": [row], "held": False, "gone": 0, "loosened": 0}
    assert fact() == push_ask.tests_fact({**ran, "head": None, "dirty": None}, "c" * 40, False)


def test_a_push_on_your_word_is_shown_and_keeps_kolonis_record_of_the_tests(
    measured,  # noqa: F811
    day_on,
    wait_run,
    pushed,  # noqa: F811
):
    # (the real path: run_checks runs a test command in the project, its answer is kept with git's
    # state as its run began; the day's question states it, and a push on an unconditional
    # "Push it." keeps it on its record and its row too)
    from tests.conftest import set_settings
    from tests.test_agent_writes import write
    from tests.test_proof_end_scenarios import PASS

    head = git(pushed, "rev-parse", "HEAD")
    checks = step(call("run_checks", {}, "k"))
    client, _lead, judged, _executor = measured(
        [write("new.py", "x = 1\n"), checks, cmd("git push"), text("x")],
        [said("fine"), day("yes", "Push it.")],
        [PASS, PASS],
    )
    # (the project's own test command, as the user sets it on its page)
    pid = client.post("/api/projects", json={"root_path": str(pushed)}).json()["id"]
    set_settings(client, pid, check_command="python check.py")
    same, cid, run_id = go(client, pushed, "Push it.")
    assert same == pid
    commands = wait_run(client, cid, run_id, 30)["commands"]
    (ran,) = [one for one in commands if one["command"] == "git push"]
    assert ran["status"] == "exited" and sent_on_word(pushed), ran
    asked = asked_of(judged)[1][0].split("Their words")[0]
    for line in (
        f"- it ran on commit {head[:10]} with uncommitted changes (the run saw files that are in "
        "no commit)",
        f"- this push sends commit {head[:10]}",
        "- since that run KOLONİ recorded no change in this chat",
    ):
        assert line in asked, asked
    assert '"command": "python check.py", "whose": "the project\'s own"' in asked, asked
    with client.app.state.session_factory() as session:
        fact = session.get_one(Command, ran["id"]).judged["tests"]
        (row,) = [
            one for one in decisions.of(session, pid).rows if one.id == f"command:{ran['id']}"
        ]
    assert f"tests: {fact}" in asked and "the tests as KOLONİ had them then" in row.what, row.what


def test_a_run_s_uncommitted_changes_are_git_s_whole_answer_secret_named_files_too(pushed):  # noqa: F811
    # (the review: the change list leaves a secret-named file out - `dirty` is git's own answer to
    # "is anything uncommitted", whose only use is that it is empty or not)
    from app.checked import proof

    git(pushed, "status", "--porcelain")  # (the fixture's repository, committed)
    assert proof.sources_before(pushed).dirty is False
    (pushed / ".env.test").write_text("MODE=a\n")
    assert proof.sources_before(pushed).dirty is True  # (untracked, secret-named)
    git(pushed, "add", "-f", ".env.test")
    git(pushed, "commit", "-q", "-m", "env")
    assert proof.sources_before(pushed).dirty is False
    (pushed / ".env.test").write_text("MODE=b\n")  # (tracked, changed)
    assert proof.sources_before(pushed).dirty is True
    git(pushed, "commit", "-q", "-am", "env b")
    (pushed / "secrets.json").write_text("{}\n")
    assert proof.sources_before(pushed).dirty is True
    (pushed / "secrets.json").unlink()
    (pushed / ".gitignore").write_text("build/\n")
    git(pushed, "add", ".gitignore")
    git(pushed, "commit", "-q", "-m", "ignore")
    (pushed / "build").mkdir()
    (pushed / "build" / "out.txt").write_text("x\n")  # (ignored, as git says: no change)
    assert proof.sources_before(pushed).dirty is False


# --- the last look: a secret by its name in what a push on your word brings in -------------------


def env_commit(project, message="the env"):
    (project / ".env").write_text("TOKEN=x\n")
    git(project, "add", "-f", ".env")
    git(project, "commit", "-q", "-m", message)


def origin_holds_env(project):
    """Whether any commit origin holds has `.env`."""
    held = git(project.parent / "origin.git", "log", "--all", "--format=", "--name-only")
    return ".env" in held.split()


def push_it(measured, pushed, script):  # noqa: F811
    """A turn at Full auto whose agent types `git push`: the judge calls it fine, your sentence
    asks for it - both keys held."""
    client, _lead, _judged, executor = measured(
        [cmd("git push"), text("done")], [said("fine"), day("yes", "Push it.")], script
    )
    return client, executor, *go(client, pushed, "Fix the footer. Push it.")[1:]


@pytest.mark.parametrize("how", ["a commit", "a branch merged", "added in the merge"])
def test_a_push_on_your_word_that_brings_in_a_secret_by_its_name_is_its_card(
    measured,  # noqa: F811
    day_on,
    wait_run,
    pushed,  # noqa: F811
    how,
):
    # (an agent's branch merged by hand, `.env` in it: the git tool's push never sends it - nor,
    # on both keys, a typed one; its card names the file, never what is in it)
    if how == "a commit":
        env_commit(pushed)
    else:
        git(pushed, "switch", "-q", "-c", "side", "main")
        if how == "a branch merged":
            env_commit(pushed)
        else:
            commit(pushed, "n.txt", "x\n", "side")
        git(pushed, "switch", "-q", BRANCH)
        git(pushed, "merge", "-q", "--no-ff", "--no-commit", "side")
        if how == "added in the merge":  # (the merge's own commit alone shows it: `-c`)
            (pushed / ".env").write_text("TOKEN=x\n")
            git(pushed, "add", "-f", ".env")
        git(pushed, "commit", "-q", "-m", "merge side")
    client, executor, cid, run_id = push_it(measured, pushed, [])
    asked = card(client, cid)
    wait_run(client, cid, run_id, 30)
    said_ = "the commits to push bring in a secret by its name (.env)"
    assert card_says(client, cid, asked) == said_, asked
    assert executor.started == [] and not origin_holds_env(pushed)


@pytest.mark.parametrize("held", [False, True], ids=["no secret", "origin holds it already"])
def test_a_push_on_your_word_that_brings_no_secret_in_goes(
    measured,  # noqa: F811
    day_on,
    wait_run,
    pushed,  # noqa: F811
    held,
):
    if held:  # (pushed by the user before: what the push brings in is looked at, not the branch)
        env_commit(pushed)
        git(pushed, "push", "-q", "origin", BRANCH)
        commit(pushed, "footer.py", "x = 1\n", "the footer")
    client, executor, cid, run_id = push_it(measured, pushed, [Script([])])
    (ran,) = wait_run(client, cid, run_id, 30)["commands"]
    assert ran["status"] == "exited" and executor.started == [] and sent_on_word(pushed), ran


def test_a_push_on_your_word_whose_last_look_is_not_read_is_its_card(
    measured,  # noqa: F811
    day_on,
    wait_run,
    pushed,  # noqa: F811
    monkeypatch,
):
    def unread(root, remote):
        raise app_git.Refused("origin did not say what it holds: no answer")

    monkeypatch.setattr(app_git, "remote_held", unread)
    client, executor, cid, run_id = push_it(measured, pushed, [])
    asked = card(client, cid)
    wait_run(client, cid, run_id, 30)
    assert card_says(client, cid, asked) == "origin did not say what it holds: no answer"
    assert executor.started == [] and not origin_has(pushed)
