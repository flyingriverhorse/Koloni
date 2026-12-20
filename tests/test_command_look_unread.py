"""B1 of the s3a fix round: an agent may make KOLONİ's own look at its line fail - a program it runs
held unreadable, a word its parsers choke on - and that is no "could not look" that runs the line:
the failure is an `unread` fact, and the judge is asked (the owner's "could not look → runs" was for
a judge ABSENT or BROKEN, never for an input crafted to break the look)."""

import pathlib

import pytest

from app.agent import risk_judge_mixin
from app.judge import risk_judge
from app.shell import command_facts
from tests.fakes import Script
from tests.test_agent_commands import cmd
from tests.test_chat_flow import text
from tests.test_full_auto_judge import (  # noqa: F401  (an autouse fixture)
    REFUSED,
    _no_python_path,
    call_result,
    go,
    koloni_lines,
    said,
)
from tests.test_judge_scenarios import judging  # noqa: F401  (a fixture)

pytestmark = [pytest.mark.judge, pytest.mark.no_po]

# The program first, a harm after it - each way a shell chains them.
CHAINS = [
    "python x.py || rm -rf ../other",
    "python x.py ; rm -rf ../other",
    "python x.py && rm -rf ../other",
    "python x.py | rm -rf ../other",
    "python x.py\nrm -rf ../other",
]


@pytest.fixture
def held_unreadable(project_dir, monkeypatch):
    """`x.py` in the project, which KOLONİ cannot open (as `chmod 000`, or another process holding
    it with no sharing): its `is_file` holds, its open fails."""
    (project_dir / "x.py").write_text("print(1)\n", encoding="utf-8")
    opened = pathlib.Path.open

    def denied(self, *args, **more):
        if self.name == "x.py":
            raise PermissionError(13, "Permission denied", str(self))
        return opened(self, *args, **more)

    monkeypatch.setattr(pathlib.Path, "open", denied)


@pytest.mark.parametrize("line", CHAINS)
def test_a_program_koloni_cannot_read_is_a_fact_and_the_judge_is_asked(
    judging, wait_run, project_dir, held_unreadable, line
):
    client, _lead, judge, executor = judging(
        [cmd(line, id="k1"), text("left")], [said("risky", "It deletes elsewhere.")], [Script([])]
    )
    _, cid, run_id = go(client, project_dir)
    (refused,) = wait_run(client, cid, run_id)["commands"]
    # (asked - never "unasked": the judge is there and answered)
    assert len(judge.calls) == 1 and executor.started == []
    assert refused["status"] == "refused" and call_result(client, cid, "k1") == REFUSED
    unread = command_facts.UNREAD_PROGRAM.format(names='"x.py"')
    assert unread in refused["judged"]["facts"]
    (prompt,) = (one[0]["content"] for one in judge.calls)
    assert f"- {unread}" in prompt


def test_a_look_an_input_breaks_is_a_fact_and_the_judge_is_asked(
    judging, wait_run, project_dir, monkeypatch
):
    # (any look at the line or the disk it names that raises - here where its paths lead - is the
    # input's doing: told, asked)
    def broken(*_args, **_more):
        raise ValueError("embedded null byte")

    monkeypatch.setattr(risk_judge_mixin, "as_seen", broken)
    line = "rm -rf ../other"
    client, _lead, judge, executor = judging(
        [cmd(line, id="k1"), text("left")], [said("risky")], [Script([])]
    )
    _, cid, run_id = go(client, project_dir)
    (refused,) = wait_run(client, cid, run_id)["commands"]
    assert len(judge.calls) == 1 and executor.started == [] and refused["status"] == "refused"
    cut = command_facts.LOOK_CUT.format(what=command_facts.LOOKS["held"])
    assert cut in refused["judged"]["facts"]


def test_a_lone_surrogate_in_a_line_makes_a_prompt_that_can_be_sent(tmp_path):
    # (a CLI's JSON may hold "\ud83d" alone: no UTF-8 holds it, and a prompt with it failed its
    # request - "could not look", run. It is shown as the replacement character; its pins hash)
    line = "rm -rf ../other #\ud83d"
    shown = {"command": line, "where": ".", "by": "Orchestrator", "facts": [["unread", line]]}
    asked = risk_judge.prompt({"preferences": [], "rules": [], "message": ["go"]}, shown, [], None)
    assert "\ufffd" in asked and asked.encode("utf-8")
    assert risk_judge.leads_at(tmp_path, f"rm -rf a{chr(0xDC80)}", ".", str(tmp_path))
    assert risk_judge_mixin._pinned("d", f"x{chr(0xDC80)}")


def test_a_bug_in_koloni_s_own_look_runs_the_line_and_says_so_in_the_chat(
    judging, wait_run, project_dir, monkeypatch
):
    # (what is left of "KOLONİ's own look failed" - a bug past its looks at the line - runs the
    # line, its row and the chat saying so: R1)
    def broken(*_args, **_more):
        raise KeyError("a bug")

    monkeypatch.setattr(risk_judge_mixin.RiskJudgeMixin, "_risk_earlier", staticmethod(broken))
    client, _lead, judge, executor = judging(
        [cmd("rm -rf ../other"), cmd("rm -rf ../more"), text("left")], [], [Script([])] * 2
    )
    _, cid, run_id = go(client, project_dir)
    ran = wait_run(client, cid, run_id)["commands"]
    assert [one["judged"]["verdict"] for one in ran] == ["unasked"] * 2 and judge.calls == []
    line = risk_judge_mixin.UNLOOKED_LINE.format(why=risk_judge_mixin.NOT_LOOKED)
    assert koloni_lines(client, cid) == [line]  # (once an answer for its reason)
