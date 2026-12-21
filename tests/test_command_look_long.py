"""A7 of the s3a fix round: KOLONİ's looks are quadratic on some lines (a 16 KB `a|a|a…` took ~8 s
in each, on the event loop - the page froze, no Stop). Its parsers read a line's first MOST_READ
characters, off the event loop; a longer line is told so (`unread`) and asked - its "fine" runs
it, held to what its first 4,000 characters name, as the judge was shown them."""

import pytest

from app.shell import command_facts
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


def test_a_line_too_long_to_read_whole_is_told(tmp_path):
    (fact,) = command_facts.too_long(LONG)
    assert fact == ("unread", command_facts.TOO_LONG.format(length=len(LONG), most=4000))
    assert command_facts.too_long("ls") == []
    assert command_facts.read_cut(LONG) == LONG[:4000]


def test_a_line_too_long_is_asked_and_its_fine_runs_it(judging, wait_run, project_dir):
    client, _lead, judge, executor = judging(
        [cmd(LONG, id="k1"), text("left")], [said("fine")], [Script([])]
    )
    _, cid, run_id = go(client, project_dir)
    (ran,) = wait_run(client, cid, run_id)["commands"]
    assert len(judge.calls) == 1 and ran["status"] == "exited"
    assert [one[0] for one in executor.started] == [LONG]
    (prompt,) = (one[0]["content"] for one in judge.calls)
    assert command_facts.TOO_LONG.format(length=len(LONG), most=4000) in prompt
