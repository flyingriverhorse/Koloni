"""agy run Native as the other CLIs are (0.2.3): a long command KOLONİ runs for it, what it is told
of its sandbox.

Against tests/fake_agy_cli.py."""

import json
import sys

from app.llm import agy_own
from tests.test_agy_agent import agy_app, start  # noqa: F401  (a fixture)
from tests.test_agy_session import koloni
from tests.test_long_command import notes, slow  # noqa: F401  (a fixture)
from tests.test_wake_scenarios import settled, woken_one


def prompt(app) -> str:
    return json.loads(app.record()["stdin"].splitlines()[0])["message"]["content"]


def test_a_long_command_goes_on_and_its_end_wakes_the_orchestrator(
    agy_app,  # noqa: F811
    wait_run,
    project_dir,
    slow,  # noqa: F811
):
    step = slow()
    step = koloni("start_command", **step["args"])
    client, provider, _ = agy_app([step, {"say": "I will tell you."}], mode="native")
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert "start it with KOLONİ's start_command" in prompt(agy_app)
    assert [c["status"] for c in snap["commands"]] == ["running"]
    agy_app.rescript([{"say": "It ended."}])
    slow.go()
    assert woken_one(client, cid, 30).woken_by == run_id
    settled(client, cid, 30)
    ((note, read),) = notes(client, cid)
    assert "41 checks passed" in note and read is not None
    assert "41 checks passed" in prompt(agy_app)


def test_it_is_told_of_its_sandbox_only_where_it_works_in_one(agy_app, wait_run, project_dir):  # noqa: F811
    client, provider, _ = agy_app([{"say": "Done."}], mode="native")
    for level in ("full_auto", "full_access"):
        cid, run_id = start(client, project_dir, provider, level)
        wait_run(client, cid, run_id)
        sandboxed = level == "full_auto" and sys.platform == "win32"
        assert (agy_own.IN_SANDBOX in prompt(agy_app)) is sandboxed, level
