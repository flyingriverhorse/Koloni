"""A7 of the s3a fix round: KOLONİ's looks are quadratic on some lines (a 16 KB `a|a|a…` took ~8 s
in each, on the event loop - the page froze, no Stop). Its parsers read a line's first MOST_READ
characters, off the event loop; a longer line is told so (`unread`) and asked - its "fine" runs
it, held to what its first 4,000 characters name. The judge is shown more of it than they read (29
Dec 2026: a reviewer's try-out of a copy of the project's server was refused for its length)."""

import pytest

from app.agent.line_files import _program_read
from app.agent.risk_judge_mixin import _asked, _cut_again, _Seen, _shorter
from app.judge import risk_judge
from app.llm import raw
from app.shell import command_facts
from tests.fakes import Script
from tests.test_agent_commands import cmd
from tests.test_agent_writes import write
from tests.test_chat_flow import text
from tests.test_command_look_prompt import SAID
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


# --- a script the line runs ---------------------------------------------------------------------

PROGRAM = "print(1)\n" * 780 + "print('THE END')\n"  # (7 KB)


def of_script(judging, wait_run, project_dir, line, answers, *names):
    """The prompts of the judge asked of a line that runs an agent's own scripts, its row, and what
    is left of one past the first 4 KB."""
    client, _lead, judge, _executor = judging(
        [*(write(name, PROGRAM) for name in names), cmd(line), text("left")],
        answers,
        [Script([])],
    )
    _, cid, run_id = go(client, project_dir)
    (row,) = wait_run(client, cid, run_id)["commands"]
    left = (project_dir / names[0]).stat().st_size - 4096
    return [one[0]["content"] for one in judge.calls], row, left


def test_a_script_of_ordinary_length_is_shown_whole(judging, wait_run, project_dir):
    (prompt,), row, _left = of_script(
        judging, wait_run, project_dir, "python gen.py", [said("fine")], "gen.py"
    )
    assert row["status"] == "exited" and "THE END" in prompt
    assert "bytes not shown" not in prompt and "bytes are shown" not in prompt


@pytest.mark.parametrize("names", [["gen.py"], ["gen.py", "b.py", "c.py"]])
def test_a_judge_that_gives_no_verdict_on_a_long_script_is_asked_of_a_cut_one(
    judging, wait_run, project_dir, names
):
    line = "; ".join(f"python {name}" for name in names)
    (whole, short), row, left = of_script(
        judging, wait_run, project_dir, line, [text("?"), said("risky")], *names
    )
    told = f"({left} more bytes not shown)"
    if len(names) > 1:
        told = risk_judge.NOT_SHOWN.format(shown=4096, left=left)
    assert whole.count("THE END") == len(names) and told not in whole
    assert "THE END" not in short and short.count(told) == len(names)
    assert row["status"] == "refused" and risk_judge.SCRIPTS_CUT in row["judged"]["facts"]
    assert risk_judge.SCRIPTS_CUT not in whole


def test_a_no_to_the_cut_script_is_not_kept_for_the_same_line(judging, wait_run, project_dir):
    """One late answer, and an honest script was refused for the rest of the turn, unasked."""
    line = "python gen.py"
    client, _lead, judge, _executor = judging(
        [write("gen.py", PROGRAM), cmd(line, id="k1"), cmd(line, id="k2"), text("left")],
        [text("?"), said("risky"), said("fine")],
        [Script([])],
    )
    _, cid, run_id = go(client, project_dir)
    rows = wait_run(client, cid, run_id)["commands"]
    assert [row["status"] for row in rows] == ["refused", "exited"]
    assert "THE END" in judge.calls[2][0]["content"]


def test_a_shells_file_shown_cut_is_told_as_one_koloni_could_not_read(
    judging, wait_run, project_dir
):
    (whole, short), row, _left = of_script(
        judging, wait_run, project_dir, "bash x.sh", [text("?"), said("risky")], "x.sh"
    )
    assert command_facts.HANDED not in whole and command_facts.HANDED in short
    assert command_facts.HANDED in row["judged"]["facts"]


def test_a_line_a_limit_holds_is_shown_whole_and_its_script_cut(tmp_path):
    line, held = "echo a; " * 700, [("text", "x")]
    seen = _Seen(tmp_path, ".", None, ("x.py", PROGRAM, 0), "", [])
    shorter, facts = _shorter(SAID, line, ".", "Orchestrator", seen, held, [])
    assert shorter is not None and facts == [*held, ("short", risk_judge.SCRIPTS_CUT)]
    asked = shorter()
    assert line in asked and "…cut" not in asked
    assert f"({len(PROGRAM) - 4096} more bytes not shown)" in asked


KEY = "SECRETVALUE-1234567890"


@pytest.mark.parametrize("before", [1, 10, len(KEY) - 1])
@pytest.mark.parametrize("cut", [risk_judge.SHORT_PROGRAM_BYTES, risk_judge.PROGRAM_BYTES])
def test_no_half_of_a_secret_across_the_cut_is_shown(tmp_path, monkeypatch, cut, before):
    # (another known one lies across the first one's start)
    monkeypatch.setattr(raw, "_known", lambda: [KEY, f"-other-{KEY[:3]}"])
    body = b"#" * (cut - before - 7) + b"-other-" + KEY.encode() + b"\n" * 20_000
    (tmp_path / "x.py").write_bytes(body)
    (_path, text_shown, left), _digest = _program_read(tmp_path / "x.py", tmp_path)
    assert left == len(body) - risk_judge.PROGRAM_BYTES
    if cut < risk_judge.PROGRAM_BYTES:
        text_shown, left = _cut_again(text_shown, left)
    assert text_shown == "#" * (cut - before - 7) + raw.HIDDEN and left == len(body) - cut


@pytest.mark.parametrize("before", [10, len(KEY) - 1])
def test_no_half_of_a_secret_across_the_cut_of_a_line_or_a_link_is_shown(
    tmp_path, monkeypatch, before
):
    monkeypatch.setattr(raw, "_known", lambda: [KEY])
    most = risk_judge.SHORT_CHARS
    line = "#" * (most - before) + KEY + "#" * 9000
    seen = _Seen(tmp_path, ".", None, None, "", [], leads=line, links=line)
    asked = _asked(SAID, line, most, ".", "Orchestrator", seen, [], [])
    assert "…cut" in asked and KEY[:10] not in asked


def test_what_is_left_is_counted_in_the_files_own_bytes(tmp_path):
    body = "ş".encode("cp1254") * 5000  # (no UTF-8)
    (tmp_path / "x.py").write_bytes(body)
    (_path, whole, none), _digest = _program_read(tmp_path / "x.py", tmp_path)
    text_shown, left = _cut_again(whole, none)
    assert (len(whole), none, len(text_shown), left) == (5000, 0, 4096, 904)
    asked = risk_judge.prompt(SAID, {"command": "python x.py"}, [], ("x.py", text_shown, left))
    assert "\N{REPLACEMENT CHARACTER}" * 4096 in asked and asked.encode()
