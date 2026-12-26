"""agy run Native as the other CLIs are (0.2.3): a long command KOLONİ runs for it, what it is told
of its sandbox, a word sent while it works.

Against tests/fake_agy_cli.py."""

import asyncio
import json
import subprocess
import sys

from app.llm import agy_hook, agy_own
from app.llm.agy_words import Words
from app.llm.delivery import NOT_SENT, TAKEN, UNKNOWN
from tests.conftest import scaled
from tests.test_agy_agent import agy_app, start  # noqa: F401  (a fixture)
from tests.test_agy_session import koloni
from tests.test_long_command import notes, slow  # noqa: F401  (a fixture)
from tests.test_parallel import until
from tests.test_send_now import now
from tests.test_send_now_cli import TOLD, WORD, started
from tests.test_steer_at_work import at_work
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


# --- a word sent while it works (`agy_words`) ------------------------------------------------


def held(go, *after):
    """At a command till `go` is there, then doing `after`."""
    line = {"tool": "run_command", "parameters": {"CommandLine": "ping"}, "wait_for": str(go)}
    return [{"say": "working"}, line, *after]


def test_a_word_sent_now_is_read_in_the_same_answer_once(
    agy_app,  # noqa: F811
    wait_run,
    project_dir,
    tmp_path,
):
    go = tmp_path / "go"
    script = held(go, {"say": "blue it is"}, {"say": "done"})
    client, provider, _ = agy_app(script, mode="native")
    cid, run_id = started(client, project_dir, provider)
    at_work(client, cid, name="Lead")
    until(client, cid, lambda _s: agy_app.record().get("hooks"))  # (at its command)
    posted = now(client, cid, WORD)
    assert posted.json()["run"]["id"] == run_id and posted.json()["queued_why"] is None
    go.write_text("", encoding="utf-8")
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    seen = agy_app.record()
    assert seen["injected"] == [TOLD] and WORD not in prompt(agy_app) and seen["more"] == []
    # The hook that hands it over is asked before each call of its model, beside the one on tools.
    assert [bool(one["out"]) for one in seen["invoked"]] == [False, False, True, False]
    assert [json.loads(one["out"])["decision"] for one in seen["hooks"]] == ["allow"]
    assert client.app.state.runner._unheard.get(run_id) is None
    assert not [m for m in snap["messages"] if m["role"] == "koloni"]  # (taken: nothing to say)


def test_a_word_no_model_call_came_after_is_its_next_runs_input(
    agy_app,  # noqa: F811
    wait_run,
    project_dir,
    tmp_path,
):
    go = tmp_path / "go"
    client, provider, _ = agy_app([{"say": "first"}, {"wait_for": str(go)}], mode="native")
    cid, run_id = started(client, project_dir, provider)
    at_work(client, cid, name="Lead")
    until(client, cid, lambda _s: agy_app.record().get("invoked"))
    assert now(client, cid, WORD).json()["run"]["id"] == run_id
    agy_app.rescript([{"say": "read it"}])
    go.write_text("", encoding="utf-8")
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert agy_app.record()["injected"] == [] and WORD in prompt(agy_app)
    assert not [m for m in snap["messages"] if m["role"] == "koloni"]


def test_an_agy_older_than_the_one_measured_is_run_without_that_hook(
    agy_app,  # noqa: F811
    wait_run,
    project_dir,
):
    client, provider, _ = agy_app([{"say": "Done."}], mode="native", version="1.6.1")
    cid, run_id = start(client, project_dir, provider)
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
    hooks = json.loads(agy_app.record()["config"]["hooks.json"])
    assert list(hooks) == ["koloni"] and list(hooks["koloni"]) == ["PreToolUse"]


def test_each_word_is_handed_once_to_its_own_conversation_and_what_came_of_it_is_known():
    words = Words()
    one, two, three = (asyncio.run(words.steer(said)) for said in ("one", "two", "three"))
    asks = {"conversationId": "main", "initialNumSteps": 4}
    assert words.hand(asks, None) == {}  # (its conversation is not known yet)
    assert words.hand({**asks, "conversationId": "a sub-agent"}, "main") == {}
    given = {"injectSteps": [{"userMessage": said} for said in ("one", "two", "three")]}
    assert words.hand(asks, "main") == given and words.hand(asks, "main") == {}
    words.heard(3)  # (a step from before that model call)
    assert [one.outcome, two.outcome, three.outcome] == [None] * 3
    words.heard(4)
    assert [one.outcome, two.outcome, three.outcome] == [TAKEN] * 3
    handed = asyncio.run(words.steer("handed"))
    words.hand(asks, "main")
    waits = asyncio.run(words.steer("waits"))
    words.over()
    late = asyncio.run(words.steer("late"))
    assert [handed.outcome, waits.outcome, late.outcome] == [UNKNOWN, NOT_SENT, NOT_SENT]


def test_the_hook_that_brings_words_never_stops_agy_and_the_one_on_tools_still_does(tmp_path):
    def hook(*more):
        line = [sys.executable, "-I", agy_hook.__file__, str(tmp_path / "gone.json"), *more]
        done = subprocess.run(line, input=b"{}", capture_output=True, timeout=scaled(20))
        return done.returncode, json.loads(done.stdout)

    assert hook("words") == (0, {})
    code, said = hook()
    assert code == 1 and said["decision"] == "deny"
