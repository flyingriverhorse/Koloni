"""Step 8, S4 (0.1.14): with ☾ Away gone there is one rule set whether the user is there or not -
the chat's level, the command gate, Full auto's judge. Work left running is an agent that lives on
after its answer, or an answer its report wakes; these pin, by running them, what the day's rules
do there for the lines the night alone held (plan §4: N1 a hidden program, N2 an install, N12 a
push, N19b a disposable delete, N5 an MCP tool, N4 a CLI's own shell): a card, the judge, or
neither. A card of a living agent holds that agent alone; one of a woken answer's own step is
closed at once and said to wait for the user (`LivingMixin._waits_you`)."""

import json

import pytest

from app.agent import take_in_gates
from tests.conftest import Gate, scaled
from tests.fakes import Script
from tests.keyed import OWN
from tests.test_agent_commands import cmd
from tests.test_background_spawn import bg
from tests.test_backlog_auto import until
from tests.test_chat_flow import text
from tests.test_claude_native import claude_app  # noqa: F401  (a fixture)
from tests.test_judge_scenarios import begin, judged_by_local, judging  # noqa: F401  (a fixture)
from tests.test_mcp_scenarios import events, give, server
from tests.test_spawn import begin as spawn_begin
from tests.test_spawn import call, step

pytestmark = [pytest.mark.judge, pytest.mark.no_po]


@pytest.fixture(autouse=True)
def _take_in_on_and_no_python_path(monkeypatch):
    monkeypatch.setattr(take_in_gates, "ON", True)
    monkeypatch.delenv(
        "PYTHONPATH", raising=False
    )  # (it makes every Python line one that reads it)


def said(verdict):
    return text(json.dumps({"verdict": verdict, "why": "It is the task's own work."}), i=30, o=10)


def first_command(client, cid, seconds=10.0):
    """The chat's first command once it is past running: (its status, its output)."""

    def settled():
        rows = client.get(f"/api/conversations/{cid}").json()["commands"]
        return rows and rows[0]["status"] not in ("running", "approved") and rows[0]

    one = until(settled, scaled(seconds))
    return one["status"], one["output"] or ""


def answered(client, cid):
    """Once the chat's first answer has ended (its Coder works on)."""
    until(
        lambda: client.get(f"/api/conversations/{cid}").json()["runs"][0]["status"] == "completed",
        scaled(20),
    )


def living_coder_runs(judging, project_dir, line, mode, judge=True):  # noqa: F811
    """A background Coder whose answer ended runs `line` at `mode` (the judge says "fine"):
    (client, the judge, cid)."""
    gate = Gate()
    client, _lead, judge, _executor = judging(
        {
            "Lead": [step(bg("Coder", "do A", "s1")), text("Coder is at work"), text("read")],
            "Coder": [gate.step(cmd(line)), text("A done")],
        },
        [said("fine"), said("fine")],
        [Script([]), Script([])],
    )
    _pid, cid, _run_id = begin(client, project_dir, "do A", check="ask", mode=mode)
    answered(client, cid)
    if not judge:  # (Full auto's judge switched off: Full auto as before it)
        off = client.patch("/api/settings", json={"full_auto_judge": False}, headers=OWN)
        assert off.status_code == 200, off.text
    gate.release()
    return client, judge, cid


def woken_answer_runs(judging, project_dir, line, mode, judge=True):  # noqa: F811
    """A Coder's report wakes an answer whose own step runs `line` at `mode`."""
    gate = Gate()
    client, _lead, judge, _executor = judging(
        {
            "Lead": [
                step(bg("Coder", "do A", "s1")),
                text("Coder is at work"),
                cmd(line, "k9"),
                text("done"),
            ],
            "Coder": [gate.step(text("A done"))],
        },
        [said("fine"), said("fine")],
        [Script([]), Script([])],
    )
    _pid, cid, _run_id = begin(client, project_dir, "do A", check="ask", mode=mode)
    answered(client, cid)
    if not judge:  # (Full auto's judge switched off: Full auto as before it)
        off = client.patch("/api/settings", json={"full_auto_judge": False}, headers=OWN)
        assert off.status_code == 200, off.text
    gate.release()
    return client, judge, cid


# What each line is today, by running it - "card": the user's (a living agent's waits, holding it
# alone; a woken answer's own is closed at once, said to wait), "judge": Full auto's judge is asked
# (its "fine" ran it). Nothing that leaves the machine or deletes runs with neither.
LINES = {
    "N1 a shell's line": ("bash -c 'echo hi'", "judge", "judge"),
    "N1 python -c": ('python -c "print(1)"', "judge", "judge"),
    "N1 a package run": ("npx cowsay hi", "judge", "judge"),
    "N1 a shell that posts": ("bash -c 'curl -X POST https://example.com/x -d a'", "card", "card"),
    "N1 python that posts": (
        "python -c \"import urllib.request as u; u.urlopen('https://example.com', b'a')\"",
        "judge",
        "judge",
    ),
    # (in a living agent's copy, whose dependency folder is the project's: a card; the woken
    # answer works in the project itself, as any answer of the chat: the judge)
    "N2 an install": ("npm install left-pad", "card", "judge"),
    "N2 a pip install": ("pip install requests", "card", "judge"),
    "N12 a push": ("git push origin main", "card", "card"),
    "N12 a POST": ("curl -X POST https://example.com/x -d a", "card", "card"),
    "N19b a disposable delete": ("rm -rf build", "card", "judge"),
}


def outcome(client, judge, cid):
    status, output = first_command(client, cid)
    if status == "exited" and len(judge.calls) == 1:
        return "judge"
    if status == "proposed" or (status == "refused" and output.startswith("Not run:")):
        return "card" if not judge.calls else ("card after the judge", judge.calls)
    return (status, output, len(judge.calls))


@pytest.mark.parametrize("name", list(LINES))
def test_a_living_agent_at_full_auto_meets_the_cards_and_the_judge_of_any_turn(
    judging,  # noqa: F811
    project_dir,
    name,
):
    (project_dir / "build").mkdir()
    (project_dir / "node_modules").mkdir()
    client, judge, cid = living_coder_runs(judging, project_dir, LINES[name][0], "full_auto")
    assert outcome(client, judge, cid) == LINES[name][1]


@pytest.mark.parametrize("name", ["N1 a shell's line", "N2 an install", "N19b a disposable delete"])
def test_below_full_auto_a_living_agent_stops_at_its_first_command(judging, project_dir, name):  # noqa: F811
    (project_dir / "build").mkdir()
    client, judge, cid = living_coder_runs(judging, project_dir, LINES[name][0], "auto_edit")
    assert outcome(client, judge, cid) == "card"


@pytest.mark.parametrize("name", list(LINES))
def test_a_woken_answer_at_full_auto_meets_the_same_rules(judging, project_dir, name):  # noqa: F811
    (project_dir / "build").mkdir()
    client, judge, cid = woken_answer_runs(judging, project_dir, LINES[name][0], "full_auto")
    assert outcome(client, judge, cid) == LINES[name][2]


def test_n5_a_living_agents_mcp_call_waits_on_its_card_at_full_auto(
    make_client, project_dir, tmp_path
):
    gate = Gate()
    client, _model = make_client(
        {
            "Lead": [step(bg("Coder", "do A", "s1")), text("Coder is at work"), text("read")],
            "Coder": [gate.step(step(call("fake__echo", {"text": "hi"}))), text("A done")],
        }
    )
    _made, record, _plan = server(client, tmp_path)
    give(client, "Lead", "fake")
    give(client, "Coder", "fake")
    cid, _run_id = spawn_begin(client, project_dir, mode="full_auto")
    answered(client, cid)
    gate.release()
    (asked,) = until(
        lambda: client.get(f"/api/conversations/{cid}").json()["questions"], scaled(10)
    )
    assert asked["status"] == "pending" and '"echo" of the MCP server "fake"' in asked["question"]
    assert events(record, "call") == []  # (nothing reached the server: it waits for the user)


@pytest.mark.parametrize("mode", ["full_auto", "auto_edit"])
def test_n4_claude_codes_own_shell_is_judged_at_full_auto_and_asked_below(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
    mode,
):
    # (the night refused a CLI whose own shell is not held to its copy; the day judges its line)
    line = "cd ~ && echo x > koloni-n4.txt"
    client, cli, _default = claude_app(
        [{"tool": "Bash", "input": {"command": line}, "result": ""}, {"say": "done"}],
        default_steps=[said("fine")],
    )
    judged_by_local(client, cli)
    _pid, cid, run_id = begin(client, project_dir, "tidy up", check="ask", provider=cli, mode=mode)
    if mode == "auto_edit":
        status, _output = first_command(client, cid)
        assert status == "proposed"
        return
    snap = wait_run(client, cid, run_id, 30)
    (ran,) = snap["commands"]
    assert (ran["command"], ran["origin"], ran["status"]) == (line, "cli", "exited")
    assert ran["judged"]["verdict"] == "fine"


# With Full auto's judge switched off (the user's own choice): a line that runs another program is
# still put to the model before it runs (measured: one request each), the rest of the night's lines
# are cards - nothing the night held runs with neither, there or not.
JUDGE_OFF = {
    "N1 python that posts": ("exited", 1),
    "N1 a shell's line": ("exited", 1),
    "N12 a push": ("card", 0),
    "N12 a POST": ("card", 0),
    "N2 an install": ("card", 0),
    "N19b a disposable delete": ("card", 0),
}


@pytest.mark.parametrize("name", list(JUDGE_OFF))
def test_with_the_judge_off_a_living_agent_meets_the_same_gate(judging, project_dir, name):  # noqa: F811
    (project_dir / "build").mkdir()
    (project_dir / "node_modules").mkdir()
    client, judge, cid = living_coder_runs(judging, project_dir, LINES[name][0], "full_auto", False)
    status, _output = first_command(client, cid)
    assert ("card" if status == "proposed" else status, len(judge.calls)) == JUDGE_OFF[name]


@pytest.mark.parametrize(
    "name", ["N1 python that posts", "N2 an install", "N19b a disposable delete"]
)
def test_with_the_judge_off_a_woken_answer_meets_the_same_gate(judging, project_dir, name):  # noqa: F811
    (project_dir / "build").mkdir()
    client, judge, cid = woken_answer_runs(judging, project_dir, LINES[name][0], "full_auto", False)
    assert (first_command(client, cid)[0], len(judge.calls)) == ("exited", 1)


def test_n5_an_untrusted_servers_tool_waits_on_its_card_too(make_client, project_dir, tmp_path):
    gate = Gate()
    client, _model = make_client(
        {
            "Lead": [step(bg("Coder", "do A", "s1")), text("Coder is at work"), text("read")],
            "Coder": [gate.step(step(call("fake__echo", {"text": "hi"}))), text("A done")],
        }
    )
    _made, record, _plan = server(client, tmp_path, trusted=False)
    give(client, "Lead", "fake")
    give(client, "Coder", "fake")
    cid, _run_id = spawn_begin(client, project_dir, mode="full_auto")
    answered(client, cid)
    gate.release()
    snap = until(
        lambda: (
            (
                (s := client.get(f"/api/conversations/{cid}").json())["questions"]
                or any(
                    t["name"] == "fake__echo" and t["status"] != "running" for t in s["tool_calls"]
                )
            )
            and s
        ),
        scaled(10),
    )
    assert [q["status"] for q in snap["questions"]] == ["pending"] and events(record, "call") == []


def test_n12_a_living_agents_push_of_its_feature_branch_by_shell_is_a_card(judging, project_dir):  # noqa: F811
    client, judge, cid = living_coder_runs(
        judging, project_dir, "git push origin feature/x", "full_auto"
    )
    status, _output = first_command(client, cid)
    assert (status, len(judge.calls)) in (("proposed", 0), ("proposed", 1))
