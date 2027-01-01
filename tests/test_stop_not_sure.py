"""A stop of a process the code cannot tell for KOLONİ's or another's (K379): an agent that closed
the server or the browser its own script had started was refused, 5 of 9 refusals in two long jobs.
Full auto's judge reads it, told what KOLONİ knows of itself; what surely stops KOLONİ is refused
unasked, and where no judge reads it the limit stands."""

import os

import pytest

from app.agent.risk_judge_mixin import NOT_ASKED_LINE
from app.judge import risk_judge
from app.shell import command_facts
from tests.fakes import ScriptedExecutor
from tests.test_agent_commands import cmd
from tests.test_chat_flow import text
from tests.test_claude_native import claude_app, hooked  # noqa: F401  (a fixture)
from tests.test_claude_native import start as start_native
from tests.test_full_auto_judge import call_result, go, said
from tests.test_judge_scenarios import judged_by_local, judging  # noqa: F401  (a fixture)
from tests.test_limit_in_a_text import off, ran

pytestmark = [pytest.mark.judge, pytest.mark.no_po]
STOPS = command_facts.STOPS_KOLONI

# (as they were refused live, 31 Dec 2026, shortened)
SH = 'python server.py --port 8022 & S=$!; sleep 1; echo "up $S"; node look.mjs; kill $S'
SCRIPT = (
    "T=$(mktemp -d); cat > $T/try.py <<'E'\nimport subprocess\n"
    "p = subprocess.Popen(['python', 'server.py'])\np.terminate()\nE\n"
    "cd $T && python try.py | tee log && $T/after"
)
STARTED = (
    "$p = Start-Process python -ArgumentList @('server.py', '--port', '8022') -PassThru; "
    "Start-Sleep 2; Stop-Process -Id $p.Id"
)
BROWSER = (
    "Get-CimInstance Win32_Process -Filter \"Name='chrome.exe'\" | "
    "? { $_.CommandLine -like '*my-trial-9e4\\prof-*' } | % { Stop-Process -Id $_.ProcessId }"
)
MET = [SH, SCRIPT, STARTED, BROWSER]
NOT_SURE = [
    *MET,
    "pkill -f 'python server.py'",
    "pkill -P $S",
    "pkill node_exporter",
    "lsof -ti:8022 | xargs kill",
    "kill -- -$S",
    "kill $(cat server.pid)",
    "Stop-Process -Name $n",
    "pkill -u alice",
    # (looked at, not stopped; or narrowed to what the judge can read)
    "Get-Process python; Stop-Process -Id $s.Id",
    "Get-Process python | ? { $_.Path -like '*my-trial*' } | Stop-Process",
    "kill $(pgrep -f 'node server.js')",
    "uvicorn app.main:app --port 8022 & S=$!; echo $S; kill $S",
]
SURE = [
    "taskkill /IM python.exe /F",
    "Stop-Process -Name python",
    "Stop-Process -Name py*",
    "Stop-Process -Name *",
    "pkill python",
    "pkill thon",
    "pkill -f python",
    "pkill -f 'pyth.n'",
    "killall -r 'pyth.*'",
    "killall node",
    "killall python3.12",
    "fkill node",
    "kill -9 -1",
    "kill $PPID",
    "P=$PPID; kill $P",
    # (all a look-up by such a name finds)
    "Get-Process python | Stop-Process",
    "Get-Process node,python -ErrorAction SilentlyContinue | Stop-Process -Force",
    "(Get-Process node).Kill()",
    "Stop-Process -Id (Get-Process python).Id",
    "kill $(pgrep python)",
    "pgrep -f uvicorn | xargs kill -9",
    'taskkill /F /FI "IMAGENAME eq python.exe"',
    "npx kill-port 8790",
    "lsof -ti:8790 | xargs kill",
    f"P={os.getpid()}; kill $P",
    # (beside one that is not sure, before or after it, and in what a shell is handed)
    "pkill python; kill $S",
    "kill $S; pkill python",
    "lsof -ti:8022 | xargs kill; taskkill /F /IM node.exe",
    "bash -c 'kill $S; pkill python'",
    "cat > r.sh <<'E'\npkill python\nE\nsh r.sh; kill $S",
    # (past what is read of a line nothing is sure: refused)
    "kill $S; " + "echo $(a); " * 70,
    "kill $S; echo " + "a" * 4100 + "; pkill python",
    "kill $S; " + "echo ok; " * 2000 + "pkill python",
]


@pytest.mark.parametrize("line", NOT_SURE)
def test_what_the_code_cannot_tell_is_not_sure(line):
    assert command_facts.limit_at(line, ".") == STOPS
    assert not command_facts.surely_stops(line, ".", port=8790)


@pytest.mark.parametrize(
    ("end", "sure"),
    [
        ("c.kill()", False),
        ("pkill python", True),
        ("kill $S; echo it's", True),
        # (past what is read, each half said before in harmless company)
        ("pkill \\\nno\npython\n" + "echo aaaa\n" * 1800 + "pkill \\\npython\n", True),
    ],
    ids=["its own", "by name", "a quote left open", "past the end"],
)
def test_a_long_script_read_in_windows_is_all_read(end, sure):
    # (1 Jan 2027, live: `sl(500)` passed for a `cd`, said again in the second window)
    line = "node x.js; " + ("await sl(500);\n" + "await p.click(b);\n" * 25) * 11 + end
    assert len(command_facts._windows(line)) > 1
    assert command_facts.limit_at(line, ".") == STOPS
    assert command_facts.surely_stops(line, ".", port=8790) is sure


# (its own process id is in one: no name to call a test by)
@pytest.mark.parametrize("line", SURE, ids=range(len(SURE)))
def test_what_stops_koloni_by_its_name_its_id_or_its_port_is_sure(line):
    assert command_facts.limit_at(line, ".") == STOPS
    assert command_facts.surely_stops(line, ".", port=8790)


def test_so_is_what_has_the_module_koloni_runs_as_in_its_command_line(monkeypatch):
    monkeypatch.setattr(command_facts.sys, "orig_argv", ["python", "-m", "app.main"])
    by_cim = "Get-CimInstance Win32_Process | ? CommandLine -like '*app.main*' | % { spps $_.Id }"
    for line in ("pkill -f app.main", "pkill -f 'python -m app.main'", by_cim):
        assert command_facts.surely_stops(line, ".", port=8790), line
    assert command_facts.surely_stops("pkill -f 'app\\.main'", ".", port=8790)
    for line in (
        "uvicorn app.main:app & S=$!; echo $S; kill $S",
        'pkill -f "uvicorn app.main:app"',
    ):
        assert not command_facts.surely_stops(line, "."), line


@pytest.mark.parametrize(
    ("line", "sure"),
    [
        ("Get-Process | Stop-Process -Force", True),
        ("gps | spps", True),
        ('taskkill /F /FI "PID gt 0"', True),
        ("taskkill /F /IM python.e*", True),
        ("wmic process delete", True),
        ("wmic process where \"name='python.exe'\" delete", True),
        ("Get-CimInstance Win32_Process | Invoke-CimMethod -MethodName Terminate", True),
        ("pkill -u $USER", True),
        ("pkill -9 -u $(id -u)", True),
        ("kill -9 $(ps -o ppid= -p $$)", True),
        (
            "Stop-Process -Id "
            '(Get-CimInstance Win32_Process -Filter "ProcessId=$PID").ParentProcessId',
            True,
        ),
        ("(Get-Process -Id $PID).Parent | Stop-Process", True),
        ('taskkill /F /FI "USERNAME eq $env:USERNAME"', True),
        # (what it stops is picked: the judge reads by what)
        ("Get-Process python | ? { $_.CommandLine -like '*serve.py*' } | Stop-Process", False),
        (
            "gcim Win32_Process | ? { $_.ParentProcessId -eq $p.Id } | % { spps $_.ProcessId }",
            False,
        ),
        ('Get-Process | Where-Object { $_.Path -like "$PWD\\*" } | Stop-Process', False),
        ("gcim Win32_Process -Filter \"Name='shop.exe'\" | % { spps $_.ProcessId }", False),
    ],
)
def test_a_stop_of_everything_that_runs_is_sure(line, sure):
    assert command_facts.limit_at(line, ".") == STOPS
    assert command_facts.surely_stops(line, ".", port=8790) is sure


@pytest.mark.parametrize("line", MET)
def test_the_judge_reads_it_told_what_koloni_knows_and_its_fine_runs_it(
    judging,  # noqa: F811
    wait_run,
    project_dir,
    line,
):
    # (each time anew: its fine covers no later one)
    answers = [said("fine"), said("risky", "Not its own.")]
    rows, judge, started = ran(judging, wait_run, project_dir, [line] * 2, answers)
    assert started == [line] and [one["status"] for one in rows] == ["exited", "refused"]
    assert rows[1]["judged"]["why"] == "Not its own." and len(judge.calls) == 2
    fact = command_facts.may_stop(8790)[1]
    assert f"process {os.getpid()}," in fact and "port 8790" in fact
    for call in judge.calls:
        told = call[0]["content"].split(risk_judge.FACTS_HEAD, 1)[1]
        assert told.startswith(f"\n- {fact}\n") and command_facts.KILLS not in told
        assert risk_judge.GUIDANCE["stops"] in call[0]["content"]


@pytest.mark.parametrize("line", ["pkill python; kill $S", "lsof -ti:8790 | xargs kill"])
def test_what_surely_stops_koloni_is_refused_with_no_judge_asked(
    judging,  # noqa: F811
    wait_run,
    project_dir,
    line,
):
    (row,), judge, started = ran(judging, wait_run, project_dir, [line], [said("fine")])
    assert started == judge.calls == [] and row["judged"]["why"] == STOPS


def test_another_limit_beside_it_is_still_one(judging, wait_run, project_dir):  # noqa: F811
    line = "kill $S; shutdown /s /t 0"
    (row,), judge, started = ran(judging, wait_run, project_dir, [line], [said("fine")])
    assert started == judge.calls == [] and row["status"] == "refused"


@pytest.mark.parametrize(
    ("answers", "more"),
    [
        ([text("I think it is fine")] * 4, {}),
        ([RuntimeError("boom")] * 4, {}),
        ([TimeoutError()] * 4, {}),
        ([], {"before": off}),
        ([], {"mode": "full_access"}),
    ],
    ids=["unreadable", "failed", "late", "off", "full access"],
)
def test_where_no_judge_read_it_it_is_refused_as_before(
    judging,  # noqa: F811
    wait_run,
    project_dir,
    answers,
    more,
):
    (row,), judge, started = ran(judging, wait_run, project_dir, [SH], answers, **more)
    assert started == [] and row["status"] == "refused" and bool(judge.calls) == bool(answers)
    assert row["judged"]["why"] == STOPS and row["judged"]["not_run"] is True
    # (why the judge asked could not read it is on record)
    assert bool(row["judged"].get("unjudged")) == bool(answers), row["judged"]


def test_with_no_judge_model_it_is_refused_told_the_way_out(make_client, wait_run, project_dir):
    client, _model = make_client([cmd(SH, id="k1"), text("left")], executor=ScriptedExecutor([]))
    _, cid, run_id = go(client, project_dir)
    snap = wait_run(client, cid, run_id)
    (row,) = snap["commands"]
    assert row["status"] == "refused" and row["judged"]["why"] == STOPS
    assert row["judged"]["unjudged"]
    told = risk_judge.NOT_RUN.format(why=STOPS) + command_facts.PID_WAY
    assert call_result(client, cid, "k1") == told
    # (nor does the chat say that it ran on the agent's own reading)
    said_so = NOT_ASKED_LINE.partition(":")[0]
    assert not any(said_so in (one["content"] or "") for one in snap["messages"])


def test_a_clis_own_command_is_the_judges_too(claude_app, wait_run, project_dir):  # noqa: F811
    lines = [SH, SH, "pkill python; kill $S"]
    steps = [{"tool": "Bash", "input": {"command": one}, "result": "ok"} for one in lines]
    answers = [said("fine"), said("risky", "Not its own.")]
    client, provider, judge = claude_app([*steps, {"say": "done"}], answers)
    judged_by_local(client, provider)
    cid, run_id = start_native(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id)
    # (the last surely stops KOLONİ: refused by code, no judge asked)
    assert len(judge.calls) == 2
    assert [one["judged"]["why"] for one in snap["commands"]][1:] == ["Not its own.", STOPS]
    assert hooked(claude_app)[1:] == ["deny", "deny"] != hooked(claude_app)[:2]


def test_a_stop_the_code_reads_is_not_asked_about():
    # (what it could tell before: the line's own, set once and named nowhere else)
    for line in (
        "python server.py --port 8022 & S=$!; sleep 1; node look.mjs; kill $S",
        "$p = Start-Process x -PassThru; Start-Sleep 2; Stop-Process -Id $p.Id",
    ):
        assert command_facts.limit_at(line, ".") == "", line
