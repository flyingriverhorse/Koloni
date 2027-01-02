"""Claude Code run natively, a command of its own Bash in the background (`run_in_background`).
Measured on 2.1.358 (24 Dec 2026): its tool returns at once and the turn ends with a first result;
with stdin open a task_notification says how the command ended, and it takes one more turn on that,
with its own result. The answer stays open till then - never for ever (a server), and never shut to
the user's word or Stop. Measured too (25 Dec): one over in the middle of a turn is spoken of in
that turn, after its next tool result; with none after it, in one turn more, 1.7 to 2.8 s later."""

import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.agent.observe_mixin import CUT_WITH_ANSWER
from app.executors.host import SUSPENDED
from app.executors.winjob import Job, resume
from app.llm import at_work, model_native
from app.llm.at_work import from_proc, from_ps, processes, tree_seconds
from app.llm.claude_shells import in_background as in_shells
from app.llm.claude_shells import output_file
from tests.conftest import scaled
from tests.keyed import OWN
from tests.test_claude_native import (
    FIRST,
    LAUNCHED,
    NOTIFIED,
    calls_by_name,
    claude_app,  # noqa: F401  (a fixture)
    start,
)
from tests.test_parallel import until
from tests.test_send_now import now
from tests.test_send_now_cli import TOLD, WORD, started

SERVE = {
    "tool": "Bash",
    "id": "toolu_bg",
    "input": {"command": "npm test", "run_in_background": True},
    "open": True,
}


def in_background(use_id="toolu_bg", task="b9wk1tvuj"):
    """The events of its launch, in their order, as measured."""
    listed = [{"task_id": task, "task_type": "local_bash"}]
    begun = {"task_id": task, "tool_use_id": use_id, "is_backgrounded": True}
    begun |= {"subtype": "task_started", "task_type": "local_bash"}
    return [
        {"system": {"subtype": "background_tasks_changed", "tasks": listed}},
        {"system": begun},
        {"result_for": use_id, "result": f"Command running in background with ID: {task}."},
    ]


def command_over(status="completed", said="completed (exit code 0)", use_id="toolu_bg"):
    """How it says the command ended, then what is left at work: nothing."""
    summary = f'Background command "exit code 7 is fine" {said}'
    ended = {"subtype": "task_notification", "task_id": "b9wk1tvuj", "tool_use_id": use_id}
    return [
        {"system": {**ended, "status": status, "summary": summary}},
        {"system": {"subtype": "background_tasks_changed", "tasks": []}},
    ]


TURN = {"tool": "Read", "id": "toolu_read", "input": {"file_path": "PROJECT/hello.py"}}


def koloni_lines(snap):
    return [m["content"] for m in snap["messages"] if m["role"] == "koloni"]


def said_of(snap):
    return "".join(m["content"] or "" for m in snap["messages"] if m["role"] == "assistant")


@pytest.mark.parametrize(
    "status, said, code",
    [("completed", "completed (exit code 0)", 0), ("failed", "failed with exit code 3", 3)],
)
def test_a_command_in_the_background_holds_the_answer_till_it_ended(
    claude_app, wait_run, project_dir, tmp_path, monkeypatch, status, said, code
):
    monkeypatch.setattr(model_native, "LATE_SECONDS", 600.0)  # (its turn more came: no wait)
    gate = tmp_path / "ended"
    client, provider, _ = claude_app(
        [
            SERVE,
            *in_background(),
            {"say": "The tests run."},
            FIRST,
            {"wait_for": str(gate)},
            *command_over(status, said),
            {"say": "They are over."},
        ],
        linger=True,
    )
    cid, run_id = start(client, project_dir, provider, "full_auto")
    snap = until(client, cid, lambda s: "The tests run." in said_of(s), 20)
    assert (snap["commands"][0]["status"], snap["runs"][0]["status"]) == ("running", "running")
    if code:  # (it changed a file: a step of its own, and what is said on it a new message)
        (project_dir / "report.txt").write_text("3 failed\n")
    gate.write_text("x")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    said = [m["content"] for m in snap["messages"] if m["role"] == "assistant" and m["content"]]
    apart = ["The tests run.", "They are over."]
    assert said == (apart if code else ["\n\n".join(apart)])
    (row,) = snap["commands"]
    assert (row["command"], row["status"], row["exit_code"]) == ("npm test", "exited", code)
    assert calls_by_name(snap)["run_command"]["result"].startswith(f"exit code {code}")
    assert snap["runs"][0]["input_tokens"] == 700  # (both turns')


@pytest.mark.parametrize("ends", ["it is silent", "it is gone", "another ending", "off its list"])
def test_a_command_never_said_to_have_ended_is_not_known_and_the_answer_stands(
    claude_app, wait_run, project_dir, ends
):
    over = {
        "it is silent": [{"hang": True}],  # (a dev server: past the CLI's silence)
        "it is gone": [{"die": 0}],
        "another ending": command_over("killed", "was stopped"),
        "off its list": command_over()[1:],
    }[ends]
    client, provider, _ = claude_app(
        [SERVE, *in_background(), {"say": "The server runs."}, FIRST, *over],
        timeout=scaled(3) if ends == "it is silent" else 30,  # (its start is held to it too)
    )
    cid, run_id = start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id, timeout=60)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert "The server runs." in said_of(snap)
    (row,), call = snap["commands"], calls_by_name(snap)["run_command"]
    if ends == "it is silent":  # (KOLONİ ended it: said so, on its row and in the chat)
        assert (row["status"], row["exit_code"], call["status"]) == ("killed", None, "interrupted")
        assert call["result"].startswith(CUT_WITH_ANSWER)
        (line,) = koloni_lines(snap)
        assert "KOLONİ ended the command" in line and "in the background" in line
        assert "next to no processor time was used here" in line
    else:
        assert (row["status"], row["exit_code"], call["status"]) == ("unknown", None, "unknown")
        assert not koloni_lines(snap)


def test_a_command_over_before_its_tool_returned_ends_once_as_it_was_said(
    claude_app, wait_run, project_dir
):
    *launched, returned = in_background()
    client, provider, _ = claude_app(
        [SERVE, *launched, *command_over("failed", "failed with exit code 3"), returned]
    )
    cid, run_id = start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert [(c["status"], c["exit_code"]) for c in snap["commands"]] == [("exited", 3)]


def test_a_command_it_stops_itself_is_not_said_to_be_ended_by_koloni(
    claude_app, wait_run, project_dir, monkeypatch
):
    # (measured on 2.1.358, 25 Dec 2026: both come before its TaskStop's result)
    monkeypatch.setattr(model_native, "LATE_SECONDS", 600.0)
    stop = {"tool": "TaskStop", "id": "toolu_stop", "input": {"task_id": "b9wk1tvuj"}, "open": True}
    task = {"task_id": "b9wk1tvuj", "tool_use_id": "toolu_bg"}
    over = {"subtype": "task_notification", "status": "stopped", "summary": "Run the tests", **task}
    client, provider, _ = claude_app(
        [
            SERVE,
            *in_background(),
            stop,
            {"system": {"subtype": "task_updated", "patch": {"status": "killed"}, **task}},
            {"system": over},
            {"result_for": "toolu_stop", "result": "Successfully stopped task: b9wk1tvuj"},
            {"say": "I stopped it."},
        ],
        linger=True,
    )
    cid, run_id = start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    (row,), call = snap["commands"], calls_by_name(snap)["run_command"]
    assert (row["status"], row["exit_code"], call["status"]) == ("unknown", None, "unknown")
    assert CUT_WITH_ANSWER not in call["result"] and not koloni_lines(snap)


def test_a_cli_that_says_nothing_of_a_background_command_ends_as_before(
    claude_app, wait_run, project_dir
):
    client, provider, _ = claude_app([SERVE, in_background()[2], {"say": "It runs."}])
    cid, run_id = start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert [c["status"] for c in snap["commands"]] == ["exited"]


@pytest.mark.parametrize("by_itself", [False, True])
def test_you_can_write_and_stop_while_a_command_in_the_background_holds_the_answer(
    claude_app, wait_run, project_dir, by_itself
):
    # (measured: one it cuts off as its input closes, it says to have failed)
    over = command_over() if by_itself else command_over("failed", "failed with exit code 1")
    client, provider, _ = claude_app(
        [
            SERVE,
            *in_background(),
            {"say": "The server runs."},
            FIRST,
            {"await_steer": 60},
            {"say": "Yes, it still runs."},
            FIRST,
            {"hang": True},
        ],
        version="2.1.358",
        on_interrupt=[{"type": "system", **one["system"]} for one in over],
    )
    cid, run_id = started(client, project_dir, provider)
    until(client, cid, lambda s: "The server runs." in said_of(s), 20)
    now(client, cid, "does it run?")
    snap = until(client, cid, lambda s: "Yes, it still runs." in said_of(s), 30)
    assert [r["status"] for r in snap["runs"]] == ["running"]  # (read in the answer at work)
    assert client.post(f"/api/runs/{run_id}/cancel", headers=OWN).status_code == 202
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "cancelled"
    (command,) = snap["commands"]
    (call,) = [one for one in snap["tool_calls"] if one["name"] == "run_command"]
    if by_itself:  # (over before the Stop, and said after it)
        assert (command["status"], command["exit_code"]) == ("exited", 0)
        assert call["status"] == "succeeded"
    else:
        assert command["status"] == "killed"
        assert (call["status"], call["result"]) == ("interrupted", "stopped by the user")
    assert snap["runs"][0]["input_tokens"] == 400  # (of its two turns that ended)


def test_a_cli_cut_off_with_no_stop_on_record_names_nobody(claude_app):
    client, _provider, _ = claude_app([])
    ctx = SimpleNamespace(run_id="r", agent_id="a")
    assert client.app.state.runner._cut_off_by(ctx) == "its CLI was stopped"


def test_a_command_in_the_background_says_koloni_closed_where_that_ended_it(
    claude_app, project_dir
):
    client, provider, _ = claude_app(
        [SERVE, *in_background(), {"say": "The server runs."}, FIRST, {"hang": True}],
        version="2.1.358",
    )
    cid, _run_id = started(client, project_dir, provider)
    until(client, cid, lambda s: "The server runs." in said_of(s), 20)
    client.portal.call(client.app.state.runner.shutdown)
    snap = client.get(f"/api/conversations/{cid}").json()
    assert [one["status"] for one in snap["commands"]] == ["killed"]
    (call,) = [one for one in snap["tool_calls"] if one["name"] == "run_command"]
    assert call["result"] == "KOLONİ closed while it ran"


def test_you_can_write_while_a_sub_agent_of_its_own_works_in_the_background(
    claude_app, wait_run, project_dir
):
    script = [*LAUNCHED, {"say": "It is at work."}, FIRST, {"await_steer": 60}]
    script += [{"say": "It looks still."}, FIRST, NOTIFIED, {"say": "It prints hi."}]
    client, provider, _ = claude_app(script, version="2.1.358")
    cid, run_id = started(client, project_dir, provider)
    until(client, cid, lambda s: "It is at work." in said_of(s), 20)
    now(client, cid, "how far is it?")
    snap = wait_run(client, cid, run_id, timeout=60)
    assert [r["status"] for r in snap["runs"]] == ["completed"], snap["runs"][0]["error"]
    assert "It looks still." in said_of(snap) and "It prints hi." in said_of(snap)
    assert calls_by_name(snap)["claude__Agent"]["status"] == "succeeded"


def test_one_over_as_the_last_words_are_written_gets_the_turn_the_cli_takes_on_it(
    claude_app, wait_run, project_dir
):
    client, provider, _ = claude_app(
        [
            SERVE,
            *in_background(),
            *command_over("failed", "failed with exit code 3"),
            {"say": "The tests run."},
            FIRST,
            {"sleep": 2},
            {"say": "They failed."},
        ]
    )
    cid, run_id = start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert "They failed." in said_of(snap)
    assert snap["runs"][0]["input_tokens"] == 700  # (both turns')


def test_one_over_before_a_tool_of_the_same_turn_ended_is_waited_for_no_more(
    claude_app, wait_run, project_dir, monkeypatch
):
    monkeypatch.setattr(model_native, "LATE_SECONDS", 600.0)
    client, provider, _ = claude_app(
        [SERVE, *in_background(), *command_over(), TURN, {"say": "All done."}], linger=True
    )
    cid, run_id = start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]


@pytest.mark.parametrize("asked", [None, False, True])
@pytest.mark.parametrize("backgrounded", [{}, {"is_backgrounded": False}])
def test_a_long_command_in_the_foreground_is_none_in_the_background(
    claude_app, wait_run, project_dir, monkeypatch, asked, backgrounded
):
    # (measured: past ~3 s it too gets task_started, and a task_notification before its result)
    monkeypatch.setattr(model_native, "LATE_SECONDS", 600.0)
    begun, over = in_background()[1]["system"], command_over()[0]
    begun = {k: v for k, v in begun.items() if k != "is_backgrounded"} | backgrounded
    given = {"command": "npm test"} | ({} if asked is None else {"run_in_background": asked})
    client, provider, _ = claude_app(
        [
            {**SERVE, "input": given},
            {"system": begun},
            over,
            {"result_for": "toolu_bg", "result": "10 passed"},
            {"say": "All pass."},
        ],
        linger=True,
    )
    cid, run_id = start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    (row,) = snap["commands"]
    assert (row["status"], row["output"]) == ("exited", "10 passed")


def test_a_command_started_on_a_word_read_late_holds_the_answer_too(
    claude_app, wait_run, project_dir, tmp_path, monkeypatch
):
    monkeypatch.setattr(model_native, "LATE_SECONDS", scaled(1))
    again, words = tmp_path / "again", "run the tests"

    def echo(text):
        return {
            "emit": {
                "type": "user",
                "isReplay": True,
                "message": {"content": TOLD.replace(WORD, text)},
            }
        }

    client, provider, _ = claude_app(
        [
            {"say": "Working."},
            {"await_steer": 60},
            FIRST,
            echo(words),  # (it takes one turn more on it, and runs a command there)
            SERVE,
            *in_background(),
            {"say": "They run."},
            FIRST,
            {"sleep": 4},
            {"say": "Still at it."},
            FIRST,
            {"wait_for": str(again)},
            echo("how far?"),
            *command_over(),
            {"say": "They passed."},
        ],
        version="2.1.358",
        echo="none",
    )
    cid, run_id = started(client, project_dir, provider)
    until(client, cid, lambda s: "Working." in said_of(s), 20)
    now(client, cid, words)
    until(client, cid, lambda s: "Still at it." in said_of(s), 30)
    now(client, cid, "how far?")  # (its door is open again)
    again.write_text("x")
    snap = wait_run(client, cid, run_id, timeout=60)
    assert [r["status"] for r in snap["runs"]] == ["completed"], snap["runs"][0]["error"]
    assert "They passed." in said_of(snap)
    assert snap["commands"][0]["exit_code"] == 0
    assert not koloni_lines(snap)


@pytest.fixture
def printed():
    """The file a command in the background prints to, under this machine's temporary folder."""
    folder = Path(tempfile.mkdtemp(prefix="claude-"))
    (folder / "tasks").mkdir()
    yield folder / "tasks" / "b9wk1tvuj.output"
    shutil.rmtree(folder, ignore_errors=True)


def launched(path):
    return {"type": "user", "tool_use_result": {"backgroundOutputPath": str(path)}}


def test_a_command_that_prints_is_not_silent(claude_app, wait_run, project_dir, tmp_path, printed):
    gate, limit = tmp_path / "ended", scaled(3)
    *begun, returned = in_background()
    client, provider, _ = claude_app(
        [SERVE, *begun, returned, {"emit": launched(printed)}, {"say": "The tests run."}, FIRST]
        + [{"wait_for": str(gate)}, *command_over(), {"say": "They are over."}],
        timeout=limit,
    )
    cid, run_id = start(client, project_dir, provider, "full_auto")
    until(client, cid, lambda s: "The tests run." in said_of(s), 20)
    ends = time.monotonic() + 2 * limit
    while time.monotonic() < ends:  # (well past the silence it is ended after)
        with printed.open("a") as out:
            out.write("test_x PASSED\n")
        time.sleep(0.2)
    gate.write_text("x")
    snap = wait_run(client, cid, run_id)
    assert "They are over." in said_of(snap)
    assert snap["commands"][0]["exit_code"] == 0


# Half a processor core, without a word (it is ended with its CLI, or ends by itself).
BUSY_CHILD = """import time
end = time.monotonic() + 180
while time.monotonic() < end:
    begun = time.process_time()
    while time.process_time() - begun < 0.05:
        pass
    time.sleep(0.05)"""


def test_a_command_at_work_without_a_word_is_not_silent(
    claude_app, wait_run, project_dir, tmp_path
):
    # (live, K501: a training that wrote to a file of its own was ended after 15 minutes)
    gate, limit = tmp_path / "ended", scaled(3)
    client, provider, _ = claude_app(
        [SERVE, *in_background(), {"python": BUSY_CHILD}, {"say": "It trains."}, FIRST]
        + [{"wait_for": str(gate)}, *command_over(), {"say": "It is trained."}],
        timeout=limit,
    )
    cid, run_id = start(client, project_dir, provider, "full_auto")
    until(client, cid, lambda s: "It trains." in said_of(s), 20)
    time.sleep(2 * limit)  # (well past the silence an idle one is ended after)
    gate.write_text("x")
    snap = wait_run(client, cid, run_id)
    assert "It is trained." in said_of(snap), koloni_lines(snap)
    assert snap["commands"][0]["exit_code"] == 0


# Its children end one after another, each after a short burst; then it waits.
SHORT_CHILDREN = """import subprocess, sys
burst = "import time\\nwhile time.process_time() < 0.4: pass"
for _ in range(4):
    subprocess.run([sys.executable, "-c", burst], stdin=subprocess.DEVNULL)
print("done", flush=True)
sys.stdin.read()"""


def test_what_short_children_used_before_they_ended_is_counted():
    with subprocess.Popen(
        [sys.executable, "-c", SHORT_CHILDREN],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        **SUSPENDED,
    ) as parent:
        job = None
        if sys.platform == "win32":
            job = Job.for_process(int(parent._handle))
            resume(int(parent._handle))
        assert parent.stdout.readline() == "done\n"
        used = job.seconds() if job else tree_seconds(parent.pid, processes())
        parent.stdin.close()
    assert used is not None and 1.5 <= used < 30  # (more: read in the wrong unit)


def test_the_processor_time_counted_is_the_clis_and_all_it_started():
    linux = {
        1: "1 (init) S 0 1 1 0 -1 0 0 0 0 0 900 900 0 0 20 0",
        10: "10 (node) S 1 10 10 0 -1 0 0 0 0 0 100 50 30 20 20 0",
        11: "11 (a) S (b 2) R 10 10 10 0 -1 0 0 0 0 0 300 0 0 0 20 0",
        20: "20 (other) R 1 20 20 0 -1 0 0 0 0 0 5000 0 0 0 20 0",
    }
    assert tree_seconds(10, from_proc(linux, 100)) == 2 + 3
    macos = "  PID  PPID      TIME\n    1     0 540:00.00\n   10     1   0:02.00\n   11    10 1441:05.50\n"
    macos += "what is this\n   20     1 300:00.00\n"
    assert tree_seconds(10, from_ps(macos)) == 2 + 1441 * 60 + 5.5
    assert tree_seconds(10, {10: (11, 1.0), 11: (10, 2.0)}) == 3  # (an id used again: no end)
    assert tree_seconds(99, from_ps(macos)) is None


def test_a_reading_that_failed_is_none(monkeypatch):
    said = iter([{}, {7: (1, 50.0)}, {}, {7: (1, 50.0)}, {7: (1, 90.0)}])
    monkeypatch.setattr(at_work, "processes", lambda: next(said))
    look = at_work.AtWork(7, None, 0)
    assert [look({}) for _ in range(5)] == [False, False, False, False, True]


def test_the_id_its_start_gave_a_command_stays(printed):
    use, shells = {"name": "Bash", "id": "toolu_bg", "input": {"command": "npm test"}}, {}
    in_shells(in_background(task="first")[1]["system"], use, set(), shells)
    in_shells(launched(printed), use, set(), shells)
    assert shells == {"toolu_bg": {"command": "npm test", "task": "first"}}


@pytest.mark.parametrize("names", ["its task", "its file"])
def test_a_command_claude_code_moved_to_the_background_itself_holds_the_answer_too(
    claude_app, wait_run, project_dir, tmp_path, monkeypatch, printed, names
):
    # (live, K504: past its own time limit; the answer ended, and the command with it)
    monkeypatch.setattr(model_native, "LATE_SECONDS", 600.0)
    gate = tmp_path / "ended"
    begun = {k: v for k, v in in_background()[1]["system"].items() if k != "is_backgrounded"}
    said = "Command did not complete within its 120s timeout and was moved to the background"
    told = {"backgroundTaskId": "b9wk1tvuj"}
    if names == "its file":
        told = {"backgroundOutputPath": str(printed)}
    result = {"type": "tool_result", "tool_use_id": "toolu_bg", "content": said}
    moved = {"type": "user", "message": {"content": [result]}, "tool_use_result": told}
    client, provider, _ = claude_app(
        [{**SERVE, "input": {"command": "npm test"}}, {"system": begun}, {"emit": moved}]
        + [{"say": "The tests run."}, FIRST, {"wait_for": str(gate)}]
        + [*command_over("failed", "failed with exit code 3"), {"say": "They failed."}],
        linger=True,
    )
    cid, run_id = start(client, project_dir, provider, "full_auto")
    snap = until(client, cid, lambda s: "The tests run." in said_of(s), 20)
    assert (snap["commands"][0]["status"], snap["runs"][0]["status"]) == ("running", "running")
    gate.write_text("x")
    snap = wait_run(client, cid, run_id)
    assert "They failed." in said_of(snap)
    assert [(c["status"], c["exit_code"]) for c in snap["commands"]] == [("exited", 3)]


def test_only_the_clis_own_file_in_the_temporary_folder_is_looked_at(printed):
    assert output_file(launched(printed)) == printed.resolve()
    temporary = Path(tempfile.gettempdir())
    for path in (
        Path.home() / "claude" / "tasks" / "x.output",
        temporary / "other" / "tasks" / "x.output",
        printed.parent / ".." / ".." / "other" / "x.output",
        printed.with_suffix(".txt"),
        "\\\\host\\claude\\x.output",
        "claude/x.output",
        "a\0b.output",
    ):
        assert output_file(launched(path)) is None, path
    for told in (None, {}, {"backgroundOutputPath": 7}):
        assert output_file({"type": "user", "tool_use_result": told}) is None


# What it says first as its session goes on, of a command that one left at work (measured on
# 2.1.358, 2 Jan 2027): a result of a turn no model took. The user's message is read only then.
LEFT_AT_WORK = [
    {
        "system": {
            "subtype": "task_notification",
            "task_id": "b9wk1tvuj",
            "tool_use_id": "toolu_gone",
            "status": "stopped",
            "reason": "unfinished_at_resume",
            "summary": "Background shell command didn't finish before the previous session ended",
        }
    },
    {"system": {"subtype": "init", "model": "claude-opus-5-6", "permissionMode": "auto"}},
    {
        "emit": {
            "type": "result",
            "subtype": "success",
            "is_error": False,
            "result": "",
            "num_turns": 0,
            "origin": {"kind": "task-notification"},
            "usage": {"input_tokens": 0, "output_tokens": 0},
        }
    },
]


def test_what_is_said_of_a_command_left_at_work_is_not_the_answer(
    claude_app, wait_run, project_dir
):
    client, provider, _ = claude_app(
        [*LEFT_AT_WORK, *LEFT_AT_WORK, {"say": "3 times 14 is 42."}], linger=True
    )
    cid, run_id = start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert (snap["runs"][0]["status"], said_of(snap)) == ("completed", "3 times 14 is 42."), snap[
        "runs"
    ][0]["error"]


def test_where_nothing_follows_it_the_answer_fails_in_sight(claude_app, wait_run, project_dir):
    client, provider, _ = claude_app([*LEFT_AT_WORK, {"die": 0}])
    cid, run_id = start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "failed" and snap["runs"][0]["error"]
