"""agy run Native as the other CLIs are (0.2.3): a long command KOLONİ runs for it, what it is told
of its sandbox, a word sent while it works.

Against tests/fake_agy_cli.py."""

import asyncio
import json
import subprocess
import sys

import pytest

from app.agent.words import NOT_HEARD
from app.llm import agy_home, agy_hook
from app.llm.agy_home import git_identity
from app.llm.agy_words import Words
from app.llm.delivery import NOT_SENT, TAKEN, UNKNOWN
from app.llm.model_agy import AgyClient
from app.told.clis import IN_SANDBOX
from tests.conftest import scaled
from tests.test_agy_agent import FAKE, agy_app, start  # noqa: F401  (a fixture)
from tests.test_agy_session import koloni
from tests.test_long_command import notes, slow  # noqa: F401  (a fixture)
from tests.test_outlive_scenarios import until_true
from tests.test_parallel import until
from tests.test_report_in_turn import HEAD, over, reports_on
from tests.test_report_in_turn import at_work as with_agents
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
        assert (IN_SANDBOX in prompt(agy_app)) is sandboxed, level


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


def test_an_agents_report_is_read_in_the_same_answer_too(agy_app, project_dir, tmp_path):  # noqa: F811
    go = tmp_path / "go"
    opens = koloni("spawn_agent", role="Coder", task="do your part")
    script = [opens, *held(go, {"say": "read it"}, {"say": "done"})]
    client, cid, run_id, gates = with_agents(agy_app, project_dir, script, mode="native")
    runner = client.app.state.runner
    # (At its command: at spawn_agent already, the report could be read before anyone looks.)
    until(client, cid, lambda _s: "ping" in json.dumps(agy_app.record().get("hooks")))
    gates["Coder"].release()
    until_true(lambda: any(runner._on_way.values()), 30)
    go.write_text("", encoding="utf-8")
    until(client, cid, lambda s: s["runs"][0]["status"] == "completed", 30)
    snap = over(client, cid)
    (told,) = agy_app.record()["injected"]
    assert told.startswith(HEAD) and "A done" in told, told
    ((_said, read, where),) = reports_on(client, cid)
    assert (read, where, len(snap["runs"])) == (True, run_id, 1)


def test_an_older_agy_at_work_says_it_hears_nothing_and_send_now_waits_for_its_run(
    agy_app,  # noqa: F811
    wait_run,
    project_dir,
    tmp_path,
):
    go = tmp_path / "go"
    client, provider, _ = agy_app(held(go), mode="native", version="1.6.1")
    cid, run_id = started(client, project_dir, provider)
    seen = tmp_path / "record.json"
    until(client, cid, lambda _s: seen.exists() and agy_app.record().get("hooks"))
    lead = client.app.state.runner._lead_of(run_id)
    why = client.portal.call(client.app.state.runner.steer, lead, "use blue")
    assert why == NOT_HEARD.format(name="Orchestrator")
    assert now(client, cid, WORD).json()["run"]["id"] == run_id
    agy_app.rescript([{"say": "read it"}])
    go.write_text("", encoding="utf-8")
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert WORD in prompt(agy_app)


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


# --- the user's name for git -----------------------------------------------------------------


@pytest.mark.parametrize("named", ["in the user's own settings", "in the project", "nowhere"])
def test_its_commit_carries_the_users_name_and_nothing_else_of_their_settings(
    tmp_path, project_dir, monkeypatch, named
):
    theirs = tmp_path / "gitconfig"
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(theirs))
    who = "" if named == "nowhere" else "[user]\n\tname = Ada\n\temail = ada@example.com\n"
    theirs.write_text(f'{who}[http]\n\textraheader = "x: tok"\n', encoding="utf-8")
    assert git_identity(project_dir) == {}  # (no repository)
    git = ["git", "-C", str(project_dir)]
    subprocess.run([*git, "init", "-q"], check=True, timeout=scaled(20))
    if named == "in the project":  # (agy's git reads that by itself)
        subprocess.run([*git, "config", "user.name", "Bo"], check=True, timeout=scaled(20))
    ada = {"NAME": "Ada", "EMAIL": "ada@example.com"}
    # (each of the two the repository does not set itself)
    lacks = {"nowhere": (), "in the project": ("EMAIL",)}.get(named, tuple(ada))
    wanted = {f"GIT_{by}_{key}": ada[key] for by in ("AUTHOR", "COMMITTER") for key in lacks}
    assert git_identity(project_dir) == wanted


def test_agy_is_started_with_that_name_in_the_project(
    agy_app,  # noqa: F811
    wait_run,
    project_dir,
    monkeypatch,
):
    monkeypatch.setattr(agy_home, "git_identity", lambda root: {"GIT_AUTHOR_NAME": root.name})
    client, provider, _ = agy_app([{"say": "Done."}], mode="native")
    cid, run_id = start(client, project_dir, provider)
    wait_run(client, cid, run_id)
    assert agy_app.record()["env"]["GIT_AUTHOR_NAME"] == project_dir.name


# --- its models, once each with their levels -------------------------------------------------


def test_a_model_it_lists_once_a_level_is_offered_once_and_takes_the_level_chosen(
    agy_app,  # noqa: F811
    tmp_path,
):
    levels = ("low", "medium", "high")
    names = [f"gemini-4-hydrogen-{level}" for level in levels]
    listed = [*names, "gemini-3.1-pro-high", "claude-sonnet-4.6", "gemini-3.8-flash-medium"]
    saved = {"models": [{"name": names[2]}]}
    client, provider, _ = agy_app(
        [], mode="native", provider=saved, models=[[name, name] for name in listed]
    )
    offered = client.get(f"/api/providers/{provider['id']}/models").json()["models"]
    # (one saved with its level stays; one listed at a single level is taken as it is named)
    alone = ["gemini-3.1-pro-high", "claude-sonnet-4.6", "gemini-3.8-flash-medium"]
    assert sorted(offered) == sorted([names[2], "gemini-4-hydrogen", *alone])
    fake = {"launcher": FAKE, "env": {"FAKE_AGY_PLAN": str(tmp_path / "plan.json")}}
    cli = AgyClient(None, "gemini-4-hydrogen", reads=False, **fake)
    assert asyncio.run(cli.info()).efforts == (*levels, "xhigh")
    line = cli._leveled(cli._agy_arguments(), "high")
    assert line[line.index("--effort") + 1] == "high"
    assert AgyClient(None, names[2], reads=False).efforts == ()
