"""A7 of the s3a fix round: KOLONİ's looks are quadratic on some lines (a 16 KB `a|a|a…` took ~8 s
in each, on the event loop - the page froze, no Stop). Its parsers read a line's first MOST_READ
characters, off the event loop; a longer line is told so (`unread`) and asked - its "fine" runs
it, held to what its first 4,000 characters name. The judge is shown more of it than they read (29
Dec 2026: a reviewer's try-out of a copy of the project's server was refused for its length)."""

import pytest

from app.judge import risk_judge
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


BODY = "s = connect(('127.0.0.1', port)); print(s.recv(100))\n"
END = "print('THE END')\n'@; $s | python -"


def script(chars):
    """A line of about `chars` characters: a script in a here-string, as agents write them."""
    return "$s = @'\n" + BODY * ((chars - 40) // len(BODY)) + END


def test_an_ordinary_long_script_is_shown_whole(judging, wait_run, project_dir):
    line = script(7000)
    client, _lead, judge, _executor = judging(
        [cmd(line, id="k1"), text("left")], [said("fine")], [Script([])]
    )
    _, cid, run_id = go(client, project_dir)
    (ran,) = wait_run(client, cid, run_id)["commands"]
    ((prompt,),) = ([one["content"] for one in call] for call in judge.calls)
    assert ran["status"] == "exited" and "THE END" in prompt and "…cut" not in prompt
    assert risk_judge.GUIDANCE["cut"] not in prompt


@pytest.mark.parametrize("chars", [7000, 17_000])
@pytest.mark.parametrize("first", [said("risky"), text('Mine: {"verdict": "risky"}')])
def test_a_long_one_refused_is_not_asked_of_again(judging, wait_run, project_dir, chars, first):
    """A "fine" on less of the line would undo the "risky" on more of it."""
    client, _lead, judge, executor = judging(
        [cmd(script(chars), id="k1"), text("left")], [first, said("fine")], []
    )
    _, cid, run_id = go(client, project_dir)
    (row,) = wait_run(client, cid, run_id)["commands"]
    assert len(judge.calls) == 1 and row["status"] == "refused" and not executor.started


def test_a_judge_that_gives_no_verdict_on_the_long_one_is_asked_of_a_cut_one(
    judging, wait_run, project_dir
):
    """One of a small window fails on the longer text: unseen, the line would run."""
    line = script(7000)
    client, _lead, judge, executor = judging(
        [cmd(line, id="k1"), text("left")], [text("?"), said("risky")], []
    )
    _, cid, run_id = go(client, project_dir)
    (row,) = wait_run(client, cid, run_id)["commands"]
    whole, short = (one[0]["content"] for one in judge.calls)
    cut = risk_judge.CUT.format(length=len(line), most=4000)
    assert "THE END" in whole and cut not in whole
    assert "THE END" not in short and f"- {cut}" in short and risk_judge.GUIDANCE["cut"] in short
    # (what the shorter one does not show is not said to be shown)
    assert "as it is shown" in whole and "as it is shown" not in short
    assert row["status"] == "refused" and cut in row["judged"]["facts"] and not executor.started
