"""R2 of the s3a fix round: with Full auto's judge switched off a command runs (the user's switch),
and its row says nothing was judged, with what KOLONİ saw - where the judge would have looked; a
plain line carries no record, as before."""

import pytest

from app.agent.risk_judge_mixin import JUDGE_OFF
from tests.fakes import Script
from tests.keyed import OWN
from tests.test_agent_commands import cmd
from tests.test_chat_flow import text
from tests.test_full_auto_judge import (  # noqa: F401  (an autouse fixture)
    _no_python_path,
    go,
)
from tests.test_judge_scenarios import judging  # noqa: F401  (a fixture)

pytestmark = [pytest.mark.judge, pytest.mark.no_po]


def test_with_the_judge_off_the_row_says_nothing_was_judged(judging, wait_run, project_dir):
    client, _lead, judge, executor = judging(
        [cmd("rm -rf ../other"), cmd("git status"), text("done")], [], [Script([])] * 2
    )
    assert client.patch("/api/settings", json={"full_auto_judge": False}, headers=OWN).is_success
    _, cid, run_id = go(client, project_dir)
    harm, plain = wait_run(client, cid, run_id)["commands"]
    assert [one[0] for one in executor.started] == ["rm -rf ../other", "git status"]
    assert (harm["judged"]["verdict"], harm["judged"]["why"]) == ("off", JUDGE_OFF)
    assert any(one.startswith("it names a path outside") for one in harm["judged"]["facts"])
    assert plain["judged"] is None and judge.calls == []
