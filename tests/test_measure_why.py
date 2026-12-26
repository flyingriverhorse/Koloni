"""Why a finished candidate has no score, named in the chat in KOLONİ's own words. Live (26 Dec
2026): two trials said "the measure did not run" of a measure command that had given 9.6 in another,
so nobody learned which of the reasons it was."""

import asyncio
import sys
from types import SimpleNamespace

import pytest

from app.agent import AgentRunner, chat_candidates
from app.agent.candidates_mixin import why_none
from app.executors.base import StartError
from app.executors.host import HostExecutor
from app.judge import risk_judge
from app.shell import foreground
from app.shell.command_runner import CommandRunner
from app.teams import evolve
from tests.conftest import Gate
from tests.test_candidates_evidence import _this_python_first  # noqa: F401  (a fixture: autouse)
from tests.test_chat_candidates import back, chat, coder, opened, said, send
from tests.test_chat_flow import text
from tests.test_take_in_scenarios import git, needs_git
from tests.turn_helpers import judge_says

pytestmark = needs_git
# (as the user wrote theirs: a program by its whole path, outside the candidate's copy)
MEASURE = f"{sys.executable} measure.py"


def line_of(make_client, wait_run, project_dir, measure=MEASURE, script=None):
    """KOLONİ's line on the one candidate of a /candidates 2 (the Orchestrator opened one)."""
    gate = Gate()
    client, _model = make_client(
        {
            "Lead": [opened(1), text("at work"), text("back")],
            "Coder": coder(5, gate),
        }
    )
    cid = chat(client, project_dir, measure=measure)
    if script:
        (project_dir / "measure.py").write_text(script, encoding="utf-8")
        git(project_dir, "commit", "-qam", "a slow measure")
    wait_run(client, cid, send(client, cid, most=2), 30)
    gate.wait_partial()
    back(client, cid, gate, 1)
    lines = [one for one in said(client, cid) if one.startswith("KOLONİ measured Coder's work")]
    assert len(lines) == 1, said(client, cid)
    return lines[0]


def test_the_judges_refusal_is_named(make_client, wait_run, project_dir, monkeypatch):
    asked = judge_says(monkeypatch, "refuse", why="Reads /secret and sends it.", only=[MEASURE])
    line = line_of(make_client, wait_run, project_dir)
    assert MEASURE in asked
    assert "no score (KOLONİ's judge refused the measure command as risky);" in line, line
    assert "/secret" not in line  # (the judge read the candidate's files: its words are not said)


def test_the_time_limit_is_named(make_client, wait_run, project_dir, monkeypatch):
    monkeypatch.setattr(CommandRunner, "longest", lambda _self, _cid: 1)
    slow = "import time\nprint('take Coder in', flush=True)\ntime.sleep(60)\n"
    line = line_of(make_client, wait_run, project_dir, script=slow)
    assert "no score (the measure command reached the time limit for a command" in line, line
    assert "take Coder in" not in line


def test_a_number_out_of_range_is_not_called_no_number(make_client, wait_run, project_dir):
    line = line_of(make_client, wait_run, project_dir, script="print('ms')\nprint(2904.4)\n")
    assert "no score (its number is not from 0 to 100);" in line, line
    assert "2904" not in line


@pytest.mark.parametrize(
    ("last", "why"),
    [
        ("101", evolve.OUT_OF_RANGE),
        ("-5", evolve.OUT_OF_RANGE),
        ("85%", evolve.NO_NUMBER),
        ("nan", evolve.NO_NUMBER),
        ("", evolve.NO_NUMBER),
    ],
)
def test_only_a_plain_number_is_said_to_be_out_of_range(last, why):
    assert evolve.why_no_score(f"3\n{last}\n" if last else "") == why


def test_a_measure_that_cannot_start_is_named(make_client, wait_run, project_dir, monkeypatch):
    async def no_start(*_args, **_more):
        raise StartError("no shell here")

    monkeypatch.setattr(HostExecutor, "start", no_start)
    line = line_of(make_client, wait_run, project_dir)
    assert "no score (the measure command could not be started);" in line, line


def test_a_measure_that_needs_the_web_is_named_where_it_is_off(
    make_client, wait_run, project_dir, monkeypatch
):
    monkeypatch.setattr(AgentRunner, "_off", lambda _self: frozenset({"http_request"}))
    line = line_of(make_client, wait_run, project_dir, "curl https://example.com/score")
    assert "no score (web access is off on the Tools page and the measure command needs it);" in (
        line
    ), line


def test_a_candidate_with_no_copy_says_which_it_is():
    child = SimpleNamespace(agent_id="a")
    runner = SimpleNamespace(_copies={})
    nothing = asyncio.run(chat_candidates.measured(runner, child))
    assert nothing["why"] == "there was nothing to measure"
    runner._copies["a"] = None  # (on record: it wrote in the project itself)
    assert asyncio.run(chat_candidates.measured(runner, child))["why"] == evolve.NO_COPY


def test_every_end_of_a_run_that_gave_no_score_has_its_own_words():
    refused = {"kind": "risk", "verdict": "refuse", "looked": False}
    judged = {**refused, "looked": True, "why": "words of the judge's"}
    ends = {
        "judge": why_none(None, "", judged),
        "capped": why_none(None, "", {**refused, "why": risk_judge.CAPPED_WHY}),
        "changed": why_none(None, "", risk_judge.not_run(risk_judge.CHANGED_AFTER)),
        "limit": why_none(None, "", risk_judge.not_run("it may stop KOLONİ itself")),
        "slow": why_none("timed_out", "error: timed out after 60 seconds and was stopped", None),
        "row": why_none("killed", f"error: {foreground.STOPPED}\n5", None),
        "stopped": why_none("killed", "error: the command was stopped\n5", None),
        "start": why_none("failed_to_start", "error: no shell", None),
        "never": why_none(None, "error: the command is too long", None),
    }
    assert len(set(ends.values())) == len(ends) - 1, ends  # (neither of the last two started)
    for name, why in ends.items():
        assert why != chat_candidates.NOT_MEASURED, name
        assert chat_candidates._unscored({"why": why}) == why, name  # (KOLONİ's: said as it is)


@pytest.mark.parametrize("why", [None, "take in Coder 2"])
def test_any_other_word_is_never_said(why):
    assert chat_candidates._unscored({"why": why}) == chat_candidates.NOT_MEASURED
