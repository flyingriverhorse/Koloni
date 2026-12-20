"""A7 of the s3a fix round: KOLONİ's looks are quadratic on some lines (a 16 KB `a|a|a…` took ~8 s
in each, on the event loop - the page froze, no Stop). Its parsers read a line's first MOST_READ
characters, off the event loop; a longer line is told so (`unread`), asked, harms for all KOLONİ
can tell, and is never held to a pin it could not take (its "fine" does not run it)."""

import pytest

from app.agent.risk_judge_mixin import _first_look, _held
from app.judge import risk_judge
from app.shell import command_facts
from app.shell.command_runner import _gate_open
from tests.fakes import Script
from tests.test_agent_commands import cmd
from tests.test_chat_flow import text
from tests.test_full_auto_judge import (  # noqa: F401  (an autouse fixture)
    _no_python_path,
    go,
    said,
)
from tests.test_judge_scenarios import judging  # noqa: F401  (a fixture)

pytestmark = [pytest.mark.judge, pytest.mark.no_po]

LONG = "echo a" + " | cat" * 2000  # (12,006 characters; a harm past what is read would be unseen)


def test_a_line_too_long_to_read_whole_is_told_harms_and_holds_no_pin(tmp_path):
    (fact,) = command_facts.too_long(LONG)
    assert fact == ("unread", command_facts.TOO_LONG.format(length=len(LONG), most=4000))
    assert command_facts.too_long("ls") == []
    assert _first_look(LONG, ".", tmp_path, True, None, [])[1] is True
    held, _told = _held(tmp_path, LONG, ".", str(tmp_path))
    assert held["leads_at"] == risk_judge.TOO_MANY
    fine = {"verdict": "fine", **held}
    assert _gate_open(fine, tmp_path, LONG, ".", str(tmp_path)) == risk_judge.TOO_MANY_TO_PIN


def test_a_line_too_long_is_asked_and_a_fine_does_not_run_it(judging, wait_run, project_dir):
    client, _lead, judge, executor = judging(
        [cmd(LONG, id="k1"), text("left")], [said("fine")], [Script([])]
    )
    _, cid, run_id = go(client, project_dir)
    (ran,) = wait_run(client, cid, run_id)["commands"]
    assert len(judge.calls) == 1 and executor.started == []
    assert ran["status"] == "refused" and ran["judged"]["why"] == risk_judge.TOO_MANY_TO_PIN
    (prompt,) = (one[0]["content"] for one in judge.calls)
    assert command_facts.TOO_LONG.format(length=len(LONG), most=4000) in prompt
