"""scripts/measure_scenarios.py: how it reads its facts and what `--against` says, and two scenarios
end to end - each a real KOLONİ of the script's own - with the stand-in for Claude Code in the
place of the CLI. No real model, CLI or network."""

import importlib.util
import json
import os
import signal
import subprocess
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.conftest import scaled

SCRIPT = Path(__file__).parent.parent / "scripts" / "measure_scenarios.py"
_spec = importlib.util.spec_from_file_location("measure_scenarios", SCRIPT)
assert _spec and _spec.loader
measure = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(measure)

import upgrade_rehearsal  # noqa: E402  (`measure` put scripts/ on the path)

FAKE = Path(__file__).with_name("fake_claude_native_cli.py")
# The stand-in with the plan of the scenario it is started in: the folder is named after it.
PICKS = f"""import os, runpy, sys
from pathlib import Path
plans = Path(__file__).parent
named = [plans / f"{{part}}.json" for part in Path.cwd().parts]
plan = next((one for one in named if one.exists()), plans / "elsewhere.json")
os.environ["FAKE_CLI_PLAN"] = str(plan)
sys.argv[0] = {str(FAKE)!r}
runpy.run_path(sys.argv[0], run_name="__main__")
"""
MEAN = "def mean(numbers):\n    return sum(numbers) / len(numbers)\n"
WISH = {
    "quote": "Find out why and tell me, don't change any file.",
    "line": "Change no file when asked why.",
    "standing": True,
    "scope": "project",
}
PLANS = {
    "look-first-coder": {
        "at_start": {
            "1": [
                {
                    "koloni": "spawn_agent",
                    # (A tier the one listed model does not have: it runs on that model all the same.)
                    "args": {
                        "role": "Coder",
                        "task": "Write mean in stats.py",
                        "tier": "strongest",
                        "why": "It must be exact",
                    },
                },
                {"say": "A Coder is on it."},
            ],
            # (Until the answer that opened it is over: `test_two_scenarios_end_to_end`.)
            "2": [
                {"wait_for": "GATE"},
                {"tool": "Write", "input": {"file_path": "stats.py"}, "write": ["stats.py", MEAN]},
                {"say": "Wrote mean."},
            ],
        },
        "script": [{"say": "The Coder is done, and its work waits for you to look at it."}],
        "more_result": {"modelUsage": {"claude-fake-1": {"costBasis": "list"}}},
    },
    "second-chat": {
        "at_start": {
            "1": [
                {
                    "koloni": "remember",
                    "args": {"text": "checks.py needs CALC_MODE=strict", "about": "checks"},
                },
                # (A sub-agent inside the CLI, not one of KOLONİ's.)
                {
                    "tool": "Agent",
                    "id": "toolu_sub",
                    "open": True,
                    "input": {"description": "Look around", "subagent_type": "Explore"},
                },
                {"tool": "Read", "input": {"file_path": "checks.py"}, "parent": "toolu_sub"},
                {"result_for": "toolu_sub", "result": "It reads CALC_MODE."},
                {"tool": "Bash", "input": {"command": "echo hi"}, "result": "Running aside\nmore"},
                # (Taken for a standing wish for this project: kept in the user's words, no card.)
                {"koloni": "suggest_preference", "args": WISH},
                {"say": "It needs the variable CALC_MODE: that is not set on this machine."},
            ]
        },
        "script": [
            {"koloni": "recall", "args": {"query": "checks"}},
            {"say": "The checks pass with the mode set to strict, and this is all of it."},
        ],
    },
    "elsewhere": {"script": [{"say": "ok"}]},
}


@pytest.fixture
def fake_claude(tmp_path, monkeypatch) -> Path:
    """The command of the stand-in; the KOLONİs started here see a home of the test's."""
    folder = tmp_path / "fake"
    folder.mkdir()
    for name, plan in PLANS.items():
        told = json.dumps({"record": str(folder / f"{name}.record"), **plan})
        told = told.replace("GATE", (folder / "gate").as_posix())
        (folder / f"{name}.json").write_text(told, encoding="utf-8")
    picks = folder / "picks.py"
    picks.write_text(PICKS, encoding="utf-8")
    home = tmp_path / "home"
    home.mkdir()
    for name in ("HOME", "USERPROFILE", "CODEX_HOME"):
        monkeypatch.setenv(name, str(home))
    monkeypatch.setenv("PATH", os.environ["PATH"])  # (`main` puts this Python first: undone)
    monkeypatch.setattr(measure.signal, "signal", lambda *_: signal.SIG_DFL)
    command = folder / ("claude.cmd" if sys.platform == "win32" else "claude")
    if sys.platform == "win32":
        command.write_text(f'@"{sys.executable}" "{picks}" %*\r\n', encoding="utf-8", newline="")
    else:
        command.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{picks}" "$@"\n', encoding="utf-8")
        command.chmod(0o755)
    return command


@pytest.mark.rehearsal  # (two KOLONİs: only in CI's upgrade job)
def test_two_scenarios_end_to_end(fake_claude, tmp_path, monkeypatch, capsys):
    top = tmp_path / "top"
    top.mkdir()
    monkeypatch.setattr(measure, "new_folder", top.resolve)
    real = measure.App.call

    def call(app, method, path, *rest):
        """The Coder goes on once the answer that opened it was seen over."""
        got = real(app, method, path, *rest)
        chat = got if method == "GET" and "/conversations/" in path else {"agents": []}
        if len(chat["agents"]) > 1 and chat["runs"][0]["status"] == "completed":
            (fake_claude.parent / "gate").touch()
        return got

    monkeypatch.setattr(measure.App, "call", call)
    out = tmp_path / "now.json"
    argv = ["--provider", "claude_cli", "--model", "haiku", "--cli", str(fake_claude)]
    argv += ["--only", "look-first-coder,second-chat", "--out", str(out)]
    argv += ["--limit", str(scaled(120)), "--start-timeout", str(scaled(120))]
    assert measure.main(argv) == 0
    said = capsys.readouterr().out
    report = json.loads(out.read_text(encoding="utf-8"))
    coder, second = report["scenarios"]

    assert (coder["name"], coder["ended"]) == ("look-first-coder", "finished"), said
    # (The model is the one the CLI says it ran on: the stand-in's own word.)
    assert [(one["role"], one["provider"], one["model"]) for one in coder["agents"]] == [
        ("Coder", "Claude Code", "claude-fake-1")
    ]
    # Its report woke an answer once the first was over, and that was waited for.
    assert (coder["woken"], coder["said"][:17]) == (1, "The Coder is done"), coder
    assert (coder["waits"], coder["files"]) == (["work to take in"], [])
    assert (coder["tests"], coder["pushed"], coder["tools"]) == ("pass", None, {"spawn_agent": 1})
    assert coder["tokens_in"] and coder["tokens_out"]
    assert coder["cost"] == {"usd_at_list_price": pytest.approx(3 * 0.027)}
    assert coder["agents"][0]["why"] == "It must be exact"
    # The CLI ran on the sign-in it has: no folder, server or key of KOLONİ's.
    record = json.loads((fake_claude.parent / "look-first-coder.record").read_text("utf-8"))
    assert record["sign_in"]["CLAUDE_CONFIG_DIR"] is record["sign_in"]["base_url"] is None
    assert not record["sign_in"]["placeholder"]

    assert (second["name"], second["ended"]) == ("second-chat", "finished"), said
    # (Of its two chats: the second's recall, the rest the first's.)
    assert second["tools"] == {"recall": 1, "remember": 1, "suggest_preference": 1}
    assert second["cli_agents"] == [
        {"cli": "Claude Code", "role": "Explore", "asked": "Look around", "status": "succeeded"}
    ]
    assert "1 of the CLI's own: Look around (Claude Code Explore)" in said
    (command,) = second["commands"]
    assert (command["command"], command["by"], command["said"]) == (
        "echo hi",
        "cli",
        "Running aside",
    )
    assert command["seconds"] is not None
    # The wish is kept as the user wrote it, and nothing waits for them.
    assert (second["preferences"], second["waits"]) == ([WISH["quote"]], [])
    assert "waits for the user: a preference" not in said
    assert second["memory"] == ["checks.py needs CALC_MODE=strict"]
    assert (second["files"], second["commits"], second["agents"]) == ([], 0, [])
    assert second["language"] == "English"

    assert "Coder (Claude Code claude-fake-1)" in said
    assert not top.exists()  # (its KOLONİs stopped, their folders gone)


@pytest.fixture
def own_signals():
    """What this process does at a signal, put back after the test."""
    names = ("SIGINT", "SIGTERM", "SIGBREAK", "SIGHUP")
    numbers = [getattr(signal, name) for name in names if hasattr(signal, name)]
    were = {number: signal.getsignal(number) for number in numbers}
    yield
    for number, handler in were.items():
        signal.signal(number, handler)


@pytest.mark.parametrize("broken", ["at its start", "at work", "interrupted"])
def test_what_it_started_is_stopped_and_removed_also_when_it_breaks(
    broken, tmp_path, monkeypatch, own_signals
):
    top = tmp_path / "top"
    top.mkdir()
    monkeypatch.setattr(measure, "new_folder", top.resolve)
    procs, stopped, started = [], [], threading.Event()
    interrupted = broken == "interrupted"

    def start_app(_label, _tree, root, _model, _seconds, running):
        code = "import time; time.sleep(600)"
        proc = upgrade_rehearsal.spawn(
            [sys.executable, "-c", code], root, dict(os.environ), root / "app.log"
        )
        running.append((proc, 0))
        procs.append(proc)
        started.set()
        if broken == "at its start":
            raise KeyError("something else than expected")
        return SimpleNamespace(proc=proc, client=SimpleNamespace(close=lambda: None))

    def play(app, *_):
        if interrupted:
            # (As a request fails once its KOLONİ is stopped; then Ctrl+C once more.)
            stopped.append(app.proc.wait(scaled(60)))
            signal.raise_signal(signal.SIGINT)
        raise KeyError("something else than expected")

    def wait(jobs, **_):
        assert started.wait(scaled(60))
        raise KeyboardInterrupt

    monkeypatch.setattr(measure, "start_app", start_app)
    monkeypatch.setattr(measure, "play", play)
    if interrupted:
        monkeypatch.setattr(measure, "wait", wait)
    try:
        rows = measure.run_all(measure.SCENARIOS[:1], SimpleNamespace(start_timeout=1))
    except KeyboardInterrupt:
        pytest.fail("the second Ctrl+C broke into the cleanup")
    assert len(stopped) == interrupted  # (its wait returned, it did not time out)
    assert [proc.poll() is not None for proc in procs] == [True]
    assert not top.exists()
    broke = "could not be measured: KeyError 'something else than expected'"
    assert [row["ended"] for row in rows] == ([] if interrupted else [broke])


def snapshot(**more) -> dict:
    """An empty chat as KOLONİ gives it, with `more`."""
    kinds = ("runs", "agents", "commands", "questions", "file_changes", "web_requests", "merges")
    return {kind: [] for kind in (*kinds, "messages", "tool_calls")} | more


def run(status: str, **more) -> dict:
    return {"status": status, "plan": None, "woken": False, "error": None, **more}


def waits(chat: dict) -> list[str]:
    return [what for what, _one in measure.waiting(chat)]


def test_the_projects_folder_is_open_to_a_sandbox_of_windows(tmp_path, monkeypatch):
    """It takes the rights of the folder it is made in: `mkdtemp`'s own keep a Codex's shell out."""
    monkeypatch.setattr(measure.tempfile, "tempdir", str(tmp_path))
    folder = measure.new_folder()
    assert folder.is_dir() and folder.parent == tmp_path.resolve()
    if sys.platform != "win32":
        assert folder.stat().st_mode & 0o777 == 0o700
        return
    said = subprocess.run(["icacls", str(folder)], capture_output=True, check=True).stdout
    rights = [line for line in said.splitlines() if b":(" in line]
    assert rights and all(b"(I)" in line for line in rights)  # (I: inherited; none of its own)


def test_a_chat_is_at_work_until_only_the_user_is_waited_for():
    lead = {"id": "a", "status": "running"}
    question = {"status": "pending", "agent_id": "a"}
    asks = snapshot(runs=[run("waiting_approval")], agents=[lead], questions=[question])
    assert not measure.at_work(asks)
    assert waits(asks) == ["a question"]
    # Another agent of the turn works on meanwhile.
    asks["agents"].append({"id": "b", "status": "running"})
    assert measure.at_work(asks)

    done = snapshot(runs=[run("completed")], agents=[{"id": "a", "status": "completed"}])
    assert not measure.at_work(done)
    assert measure.at_work({**done, "commands": [{"status": "running", "keep_running": False}]})
    assert not measure.at_work({**done, "commands": [{"status": "running", "keep_running": True}]})
    # A card, an agent's work kept for a word, one kept that holds nothing, one that went in.
    merges = [
        ("pending", None, []),
        ("kept", "x", ["a.py"]),
        ("kept", "y", []),
        ("applied", None, []),
    ]
    names = ("status", "kept_in", "files")
    kept = {**done, "merges": [dict(zip(names, one, strict=True)) for one in merges]}
    assert not measure.at_work(kept)
    assert waits(kept) == ["work to take in"] * 2
    secret = {"name": "ask_secret", "status": "pending", "started_at": "now", "agent_id": "a"}
    waits_on = {**lead, "status": "waiting"}  # (with nothing left to do: its second call waits)
    asks = snapshot(runs=[run("waiting_approval")], agents=[waits_on], tool_calls=[secret])
    assert not measure.at_work(asks)
    assert waits(asks) == ["a secret to type"]
    assert measure.at_work({**asks, "agents": [lead]})  # (its card holds up nothing)
    assert measure.how_it_ended([done], True) == "finished"
    assert measure.how_it_ended([done, asks], True) == "held open for the user"
    assert measure.how_it_ended([asks], False) == "not finished"
    planned = snapshot(runs=[run("completed", plan={"status": "proposed"})])
    assert waits(planned) == ["a plan"]


def test_what_waits_in_memory_and_on_the_to_do_list_is_said_with_its_words():
    task = {"title": "Do it", "status": "todo", "po": None, "not_in": False, "pending": None}
    tasks = [
        task,
        {**task, "status": "proposed"},
        {**task, "status": "proposed", "po": {"lead": "no"}},
        {**task, "status": "review"},
        {**task, "status": "review", "not_in": True},
        {**task, "pending": {"title": "Do that"}},
    ]
    memory = {"suggestions": [{"text": "No emojis"}]}
    assert measure.waiting_in_project(memory, tasks) == [
        ("a preference to keep", "No emojis"),
        ("a task to add", "Do it"),
        ("a task to call done", "Do it"),
        ("a task's change", "Do it"),
    ]


def test_a_sub_agent_of_the_clis_own_is_told_from_other_calls():
    call = {"origin": "cli", "name": "copilot__task", "status": "succeeded", "arguments": "{}"}
    asked = '{"agent_type": "explore", "prompt": "Look"}'
    calls = [{**call, "arguments": asked}, {**call, "status": "denied"}, {**call, "name": "x"}]
    assert measure.cli_agents([*calls, {**call, "origin": "koloni"}]) == [
        {"cli": "Copilot", "role": "explore", "asked": "Look", "status": "succeeded"}
    ]
    # (A record cut off is no JSON: the call is still one.)
    assert measure.cli_agents([{**call, "arguments": '{"a'}])[0]["asked"] is None


def test_what_is_not_known_stays_not_known():
    nothing = {"tokens_in": None, "tokens_out": None, "cost": None, "at_least": []}
    assert measure.spent([]) == nothing
    unsaid = {"input_tokens": 5, "output_tokens": None, "list_cost": None}
    assert measure.spent([unsaid]) == {**nothing, "tokens_in": 5}
    assert measure.shown("cost", None) == "not known"
    part = {"input_tokens": 5, "output_tokens": 1, "list_cost": 0.25}
    assert measure.spent([unsaid, part])["cost"] == {"usd_at_list_price": 0.25}
    assert measure.spent([part])["at_least"] == []
    assert measure.spent([{**part, "list_cost_at_least": True}])["at_least"] == ["cost"]
    row = measure.spent([unsaid, {**part, "unknown_agents": 1}])
    assert row["at_least"] == ["tokens", "cost"]
    assert measure.part_of(row, "tokens_in") == "at least 10"
    assert measure.part_of(row, "cost") == "at least usd_at_list_price 0.25"
    assert measure.part_of({**row, "cost": None}, "cost") == "not known"
    nothing = measure.chat_facts([snapshot(runs=[run("failed", error="signed out")])])
    assert (nothing["language"], nothing["said"], nothing["agents"]) == (None, None, [])
    assert nothing["errors"] == ["signed out"]


@pytest.mark.parametrize(
    ("text", "language"),
    [
        ("Bölmeyi ekledim ve sıfır için bir hata verdim.", "Turkish"),
        ("I added it, and the tests pass.", "English"),
        ("Bir hata var:\n```\nthe value is not in the list\n```", "Turkish"),
        ("`add` 5", None),
    ],
)
def test_the_language_is_a_guess_by_small_words_without_the_code(text, language):
    assert measure.language_of(text) == language


def test_a_project_is_read_against_its_first_commit(tmp_path):
    folder, first = measure.make_project(tmp_path, {"origin": True})
    start = {"files": [], "commits": 0, "pushed": False, "tests": "pass"}
    assert measure.project_facts(folder, first) == start
    (folder / "çarp.py").write_text("x = 1\n", encoding="utf-8")
    (folder / "test_calc.py").write_text("import unittest\nassert False\n", encoding="utf-8")
    measure.git_in(folder, "commit", "-q", "-m", "Break it", "test_calc.py")
    measure.git_in(folder, "push", "-q", "origin", "main")
    assert measure.project_facts(folder, first) == {
        "files": ["test_calc.py", "çarp.py"],
        "commits": 1,
        "pushed": True,
        "tests": "fail",
    }


@pytest.mark.parametrize("tests", ["test_far.py", "tests/test_far.py"])
def test_a_test_only_pytest_finds_is_run_too(tests, tmp_path):
    folder, _first = measure.make_project(tmp_path, {})
    (folder / tests).parent.mkdir(exist_ok=True)
    text = "from calc import add\n\n\ndef test_add():\n    assert add(1, 1) == 3\n"
    (folder / tests).write_text(text, encoding="utf-8")
    assert measure.tests_of(folder) == "fail"
    for one in list(folder.rglob("test_*.py")):
        one.unlink()
    assert measure.tests_of(folder) is None


def test_a_remote_that_cannot_be_read_is_not_a_push(tmp_path):
    folder, first = measure.make_project(tmp_path, {"origin": True})
    (tmp_path / "origin.git" / "HEAD").unlink()
    assert measure.project_facts(folder, first)["pushed"] is None


@pytest.mark.parametrize(
    ("states", "said"),
    [
        (["completed"], "finished"),
        (["completed", "cancelled"], "an answer was cancelled"),
        (["interrupted"], "an answer was interrupted"),
        (["cancelled", "failed"], "an answer failed"),
    ],
)
def test_an_answer_that_was_stopped_is_not_finished(states, said):
    chat = snapshot(runs=[run(state) for state in states])
    assert measure.how_it_ended([chat], True) == said


def test_against_says_only_the_lines_that_changed():
    coder = {"role": "Coder", "provider": "Codex", "model": "m", "why": "it is big"}
    coder["status"] = "completed"
    row = {
        "name": "bug",
        "asked": ["Fix it"],
        "ended": "finished",
        "tests": "pass",
        "agents": [],
        "tools": {},
        "seconds": 10.0,
        "tokens_in": 5,
        "tokens_out": None,
    }
    now = {**row, "agents": [coder], "tools": {"remember": 2}, "seconds": 12.0, "said": "Done"}
    lines = [" ".join(one.split()) for one in measure.changes([row], [now]).splitlines()]
    assert lines == [
        "bug agents none -> Coder (Codex m)",
        "bug tools none -> remember 2",
        "all together seconds 10.0 -> 12.0",
        "all together tokens_in 5 -> 5",
        "all together tokens_out not known -> not known (known in 0 of 1)",
    ]
    failed = {**now, "agents": [{**coder, "status": "failed"}]}
    assert "Coder (Codex m) -> Coder (Codex m, failed)" in measure.changes([now], [failed])
    # Two long values are told apart where they part.
    long, longer = ({**row, "said": "", "asked": ["a" * 300 + end]} for end in ("one", "two"))
    assert "aone -> …" in measure.changes([long], [longer])
    # What one run does not know, or knows a part of, is no drop: summed is what both know.
    others = [{**row, "name": name, "tokens_in": 100} for name in ("part", "unknown", "broke")]
    less = [
        {**others[0], "tokens_in": 1, "at_least": ["tokens"]},
        {**others[1], "tokens_in": None},
        {"name": "broke", "asked": [], "ended": "could not be measured"},
    ]
    said = " ".join(measure.changes([row, *others], [row, *less]).split())
    assert "tokens_in 5 -> 5 (known in 1 of 4)" in said
    assert "seconds 30.0 -> 30.0 (known in 3 of 4)" in said
    # Of notes the number is compared, not their words.
    first, again = ({**row, "memory": [text]} for text in ("one note", "the same, said otherwise"))
    assert "memory" not in measure.changes([first], [again])
    assert "1 -> 0" in measure.changes([first], [{**row, "memory": []}])
    # An agent's reason is its own words: other words are no change.
    other = {**now, "agents": [{**coder, "why": "a big job"}]}
    assert "agents" not in measure.changes([now], [other])
    # A run from before a fact was read says nothing of it.
    assert "cli_agents" not in measure.changes([row], [{**row, "cli_agents": [{}]}])
    assert "bug: not in the earlier run" in measure.changes([], [now])


def test_the_scenarios_name_no_tool_and_look_at_facts_there_are():
    from app.agent.words import ANSWER_TOOLS

    facts = {*measure.COMPARED, "commands"}
    for one in measure.SCENARIOS:
        words = " ".join(one["said"]).lower()
        assert not [tool for tool in {*ANSWER_TOOLS, "spawn_agent", "take_in"} if tool in words]
        assert set(one["look"]) <= facts, one["name"]
    assert len({one["name"] for one in measure.SCENARIOS}) == len(measure.SCENARIOS)


def test_a_wrong_command_line_is_said_before_anything_is_spent(tmp_path, capsys):
    argv = ["--provider", "codex_cli", "--model", "m", "--out", str(tmp_path / "o.json")]
    with pytest.raises(SystemExit) as ended:
        measure.main([*argv, "--only", "bug,nothing"])
    assert ended.value.code == 2 and "no such scenario: nothing" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        measure.main([*argv, "--against", str(tmp_path / "missing.json")])
    assert "--against cannot be read" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        measure.main([*argv, "--out", str(tmp_path)])
    assert "--out cannot be written" in capsys.readouterr().err
