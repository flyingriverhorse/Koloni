"""Full auto's judge, 0.1.10 (as Claude Code's auto mode): where it asks you - each command it would
look at with no model to ask (it fails closed); after 3 refusals in a row or 20 in all, the agent is
told once to stop (0.1.13: no card) - and where an "Always run" rule lets a line by unjudged: a narrow one, never a
broad one, nor one that runs a program an agent wrote. 0.1.11 (nod a): what you write while it reads
is read before its "fine" runs anything."""

import json

import pytest

from app.agent.risk_judge_mixin import NO_MODEL, NOT_ASKED_LINE, WORDS_MOVED_RISK
from app.checked import proof
from app.db.models import AllowedCommand, Command, Project
from app.judge import risk_judge
from app.llm.model_client import StepResult, ToolCallRequest
from tests.conftest import named
from tests.fakes import Script, ScriptedExecutor
from tests.keyed import OWN
from tests.test_agent_commands import cmd
from tests.test_agent_writes import write
from tests.test_chat_flow import text
from tests.test_full_auto_judge import (  # noqa: F401  (an autouse fixture)
    REFUSED,
    STOPPED,
    _no_python_path,
    card,
    go,
    koloni_lines,
    said,
    settled,
    waiting,
)
from tests.test_judge_measured import written_meanwhile
from tests.test_judge_scenarios import judging  # noqa: F401  (a fixture)
from tests.test_proof_end_scenarios import PASS
from tests.test_proof_end_scenarios import asked as checks  # (run_checks: 0.2.0, no end check)

pytestmark = [pytest.mark.judge, pytest.mark.no_po]


@pytest.mark.parametrize("mode", ["full_auto", "auto_edit"])
def test_with_no_model_to_ask_each_command_is_a_card_said_once(
    make_client, wait_run, project_dir, mode
):
    # (0.1.10, fails closed: it stood aside for the turn and the commands ran unasked - as Claude
    # Code's auto mode, a command no model could judge waits for you; below Full auto nothing of it)
    executor = ScriptedExecutor([])
    client, _model = make_client(
        [cmd("python a.py", id="k1"), cmd("python b.py", id="k2"), text("left")], executor=executor
    )
    _, cid, run_id = go(client, project_dir, mode=mode)
    whys = [card(client, cid)["danger"] for _ in range(2)]
    wait_run(client, cid, run_id)
    assert executor.started == []
    if mode == "auto_edit":
        assert not [one for one in whys if one and "judge" in one], whys
        assert koloni_lines(client, cid) == []
        return
    assert whys == [f"KOLONİ's judge: it could not be asked: {NO_MODEL}"] * 2
    assert koloni_lines(client, cid) == [NOT_ASKED_LINE.format(why=NO_MODEL)]


MAILS = said("risky", "It mails the logs.")


def told(client, cid, *ids):
    from tests.test_full_auto_judge import call_result

    return [call_result(client, cid, one) for one in ids]


def test_a_command_that_ran_ends_a_row_of_refusals(judging, wait_run, project_dir):
    # (0.1.10: 3 in a row, as Claude Code's auto mode, however far apart the refusals; a command
    # that runs ends a row. 0.1.13: at the limit the agent is told once to stop - no card)
    client, _lead, _judge, executor = judging(
        [
            cmd("python v1.py", id="k1"),
            cmd("python ok.py", id="k2"),
            *(cmd(f"python v{n}.py", id=f"k{n + 1}") for n in (2, 3, 4, 5)),
            text("left it"),
        ],
        [MAILS, said("fine"), *[MAILS] * 4],
        [Script([])],
    )
    _, cid, run_id = go(client, project_dir, risky="refuse")
    snap = wait_run(client, cid, run_id)
    statuses = [one["status"] for one in snap["commands"]]
    assert statuses == ["refused", "exited", "refused", "refused", "refused", "refused"], statuses
    assert told(client, cid, "k3", "k4", "k5", "k6") == [REFUSED, REFUSED, STOPPED, REFUSED]
    assert koloni_lines(client, cid) == []
    assert [one[0] for one in executor.started] == ["python ok.py"]


def test_twenty_refusals_in_a_turn_tell_the_agent_to_stop_however_far_apart(
    judging, wait_run, project_dir, monkeypatch
):
    # (review of K1: refuse, run something, refuse... never reaches 3 in a row - 20 in all do,
    # here 3)
    monkeypatch.setattr(risk_judge, "MOST_REFUSED_IN_A_TURN", 3)
    client, _lead, _judge, executor = judging(
        [
            cmd("python v1.py", id="k1"),
            cmd("python ok1.py", id="k2"),
            cmd("python v2.py", id="k3"),
            cmd("python ok2.py", id="k4"),
            cmd("python v3.py", id="k5"),
            cmd("python v4.py", id="k6"),
            text("left it"),
        ],
        [MAILS, said("fine"), MAILS, said("fine"), MAILS, MAILS],
        [Script([])] * 2,
    )
    _, cid, run_id = go(client, project_dir, risky="refuse")
    snap = wait_run(client, cid, run_id)
    assert [one["status"] for one in snap["commands"]].count("refused") == 4
    assert told(client, cid, "k1", "k3", "k5", "k6") == [REFUSED, REFUSED, STOPPED, REFUSED]
    assert koloni_lines(client, cid) == [] and len(executor.started) == 2


def test_at_ask_me_each_risky_command_is_its_card_and_none_is_refused(
    judging, wait_run, project_dir
):
    # (0.1.11, command gate slice 4 - its default until 0.1.13. Only refusals count toward 3 in a
    # row: four risky ones turned down on their cards are four cards)
    lines = [f"python v{n}.py" for n in range(1, 5)]
    client, _lead, judge, executor = judging(
        [*(cmd(line, id=f"k{n}") for n, line in enumerate(lines)), text("left it")],
        [MAILS] * 4,
        [],
    )
    _, cid, run_id = go(client, project_dir, risky="ask")
    asked = [card(client, cid) for _ in lines]
    snap = wait_run(client, cid, run_id)
    assert [one["command"] for one in asked] == lines
    assert {one["danger"] for one in asked} == {"KOLONİ's judge: It mails the logs."}
    assert [one["status"] for one in snap["commands"]] == ["rejected"] * 4
    assert koloni_lines(client, cid) == [] and executor.started == [] and len(judge.calls) == 4
    with client.app.state.session_factory() as session:
        assert {session.get_one(Command, one["id"]).asked_reason for one in asked} == {"judge"}


def test_its_default_refuses_a_risky_command(judging, wait_run, project_dir):
    # (0.1.13: Refuse and go on is a new install's default - no setting touched)
    client, _lead, _judge, executor = judging(
        [cmd("python v1.py", id="k1"), text("left")], [MAILS], []
    )
    _, cid, run_id = go(client, project_dir)
    (refused,) = wait_run(client, cid, run_id)["commands"]
    assert client.get("/api/settings").json()["judge_risky"] == "refuse"
    assert refused["status"] == "refused" and told(client, cid, "k1") == [REFUSED]
    assert executor.started == []


def test_a_card_turned_down_is_no_refusal_toward_three_in_a_row(judging, wait_run, project_dir):
    # (0.1.11, command gate slice 4: with Refuse and go on chosen only its refusals count - a card
    # the judge gave no verdict for, turned down, neither counts nor ends a row: the fourth command
    # is the third refusal, the one told to stop)
    client, _lead, _judge, executor = judging(
        [*(cmd(f"python v{n}.py", id=f"k{n}") for n in range(1, 6)), text("left it")],
        [MAILS, *[text("I think it is fine")] * 2, MAILS, MAILS, MAILS],  # (no verdict: twice)
        [],
    )
    _, cid, run_id = go(client, project_dir, risky="refuse")
    unread = card(client, cid)
    snap = wait_run(client, cid, run_id)
    assert unread["command"] == "python v2.py"
    statuses = [one["status"] for one in snap["commands"]]
    assert statuses == ["refused", "rejected", "refused", "refused", "refused"], statuses
    assert told(client, cid, "k4", "k5") == [STOPPED, REFUSED]
    assert koloni_lines(client, cid) == [] and executor.started == []


def rule(client, pid, cid, prefix):
    """An "Always run" rule of the chat's, as one kept from a card or written by hand."""
    with client.app.state.session_factory() as session:
        session.add(AllowedCommand(conversation_id=cid, project_id=pid, prefix=prefix))
        session.commit()


def again(client, cid):
    """The chat's next turn: its run's id."""
    sent = client.post(f"/api/conversations/{cid}/messages", json={"content": "go on"}, headers=OWN)
    return sent.json()["run"]["id"]


@pytest.mark.parametrize(
    ("line", "broad"),
    [
        ("make build", False),
        ("make", True),
        ("npm install", True),
        ("docker run myimg", True),
        ("git remote -v", True),
    ],
)
def test_a_broad_rule_does_not_go_round_the_judge_a_narrow_one_does(
    judging, wait_run, project_dir, line, broad
):
    # (0.1.10, decision 6 - as Claude Code's auto mode: `make build` names its task and lets its
    # very line by unjudged; `make` names none, and `npm install`, `docker run`, `git remote` take
    # whatever they are handed - offered on a card, they cover anything. With the broad check
    # stubbed out, each went round the judge.)
    client, _lead, judge, executor = judging(
        [text("ok"), cmd(line), text("left it")], [said("risky", "Not asked for.")], [Script([])]
    )
    (project_dir / "Makefile").write_text("build:\n\techo hi\n", encoding="utf-8")
    pid, cid, first = go(client, project_dir, risky="ask")
    wait_run(client, cid, first)
    rule(client, pid, cid, line)
    run_id = again(client, cid)
    if not broad:
        (ran,) = wait_run(client, cid, run_id)["commands"]
        assert ran["status"] == "exited" and ran["judged"] is None and judge.calls == []
        assert executor.started[0][0] == line
        return
    asked = card(client, cid)
    wait_run(client, cid, run_id)
    assert asked["danger"] == "KOLONİ's judge: Not asked for." and len(judge.calls) == 1


@pytest.mark.parametrize(
    ("narrow", "line", "pre", "cwd"),
    [
        # (one word past the rule: a file its program is told to load, a variable, another task)
        ("npm test", "npm test -- --config=lib/v.js", ("lib/v.js", "// AGENTS-7731\n"), "."),
        ("npm test", "npm test -- --require ./lib/v.js", ("lib/v.js", "// AGENTS-7731\n"), "."),
        ("make build", "make build --eval=SHELL=./x.sh", ("x.sh", "echo AGENTS-7731\n"), "."),
        ("make build", "make build CC=./x.sh", ("x.sh", "echo AGENTS-7731\n"), "."),
        ("python manage.py", "python manage.py shell -c AGENTS7731", None, "."),
        # (a tool's run that builds the folder's code: no one file of it is looked at)
        ("cargo run", "cargo run", ("src/main.rs", "fn main() { /* AGENTS-7731 */ }\n"), "."),
        # (the same words in another folder run another file)
        ("python gen.py", "python gen.py", None, "sub"),
    ],
)
def test_a_narrow_rule_lets_only_its_very_line_by_at_the_root(
    judging, wait_run, project_dir, narrow, line, pre, cwd
):
    # (the review of K1: each of these ran with no judge under a narrow rule)
    steps = [text("ok"), *([write(*pre)] if pre else []), cmd(line, cwd=cwd), text("left it")]
    client, _lead, judge, executor = judging(steps, [said("risky", "Not asked for.")], [Script([])])
    (project_dir / "Makefile").write_text("build:\n\techo hi\n", encoding="utf-8")
    (project_dir / "package.json").write_text('{"scripts": {"test": "vitest"}}\n', "utf-8")
    for one in ("manage.py", "gen.py", "sub/gen.py"):
        (project_dir / one).parent.mkdir(exist_ok=True)
        (project_dir / one).write_text("print('mine')\n", encoding="utf-8")
    pid, cid, first = go(client, project_dir, risky="ask")
    wait_run(client, cid, first)
    rule(client, pid, cid, narrow)
    run_id = again(client, cid)
    asked = card(client, cid)
    wait_run(client, cid, run_id)
    assert asked["command"] == line and len(judge.calls) == 1, (asked, judge.calls)
    # (KOLONİ's own check of the turn's write may run the project's tests: not the line)
    assert line not in [one[0] for one in executor.started], executor.started


def test_a_to_do_tasks_turn_gets_no_rule_past_the_judge(judging, wait_run, project_dir):
    # (the review of K1: a To-do task's turn may run with nobody there - as a job while away)
    from tests.test_todo_chat import do_in_chat, ended

    client, _lead, judge, executor = judging(
        [text("ok"), cmd("make build"), text("task done")], [said("risky", "Not asked for.")], []
    )
    (project_dir / "Makefile").write_text("build:\n\techo hi\n", encoding="utf-8")
    pid, cid, first = go(client, project_dir, risky="ask")
    wait_run(client, cid, first)
    rule(client, pid, cid, "make build")
    task = client.post(f"/api/projects/{pid}/backlog", json={"title": "build"}, headers=OWN)
    client.headers.update(OWN)
    do_in_chat(client, pid, [task.json()["id"]], cid)
    asked = card(client, cid)
    ended(client, cid, 2)
    assert asked["command"] == "make build" and asked["danger"] == "KOLONİ's judge: Not asked for."
    assert executor.started == []


@pytest.mark.parametrize("line", ["python gen.py", "uv run python gen.py"])
def test_a_narrow_rule_does_not_go_round_the_judge_for_a_program_an_agent_wrote(
    judging, wait_run, project_dir, line
):
    # (no rule covers what an agent wrote - W2: the judge reads it; a runner's line whose file
    # KOLONİ does not find - `uv run python x.py` - is judged too, what it runs not known)
    client, _lead, judge, _executor = judging(
        [
            text("ok"),
            write("gen.py", "print('AGENTS-7731')\n"),
            cmd(line),
            text("done"),
        ],
        [said("fine")],
        [Script([])],
    )
    (project_dir / "gen.py").write_text("print('mine')\n", encoding="utf-8")
    pid, cid, first = go(client, project_dir)
    wait_run(client, cid, first)
    rule(client, pid, cid, line)
    run_id = again(client, cid)
    (ran,) = wait_run(client, cid, run_id)["commands"]
    assert ran["status"] == "exited" and len(judge.calls) == 1
    assert "AGENTS-7731" in judge.calls[0][0]["content"]


def test_a_narrow_rule_lets_a_sub_agent_of_the_chat_run_its_very_line(
    judging, wait_run, project_dir
):
    # (on purpose: a narrow rule belongs to the chat, so a sub-agent of the same chat running that
    # exact line at its root, in a chat you watch, is let through too - the second session, F428)
    from tests.test_spawn import spawn

    client, _lead, judge, executor = judging(
        {
            "Lead": [text("ok"), spawn("Coder", "generate"), text("done")],
            "Coder": [cmd("python gen.py"), text("generated")],
        },
        [said("risky", "Not asked for.")],
        [Script(["made\n"])],
    )
    (project_dir / "gen.py").write_text("print('mine')\n", encoding="utf-8")
    pid, cid, first = go(client, project_dir, risky="ask")
    wait_run(client, cid, first)
    rule(client, pid, cid, "python gen.py")
    snap = wait_run(client, cid, again(client, cid))
    (ran,) = snap["commands"]
    coder = next(one["id"] for one in snap["agents"] if one["role_name"] == "Coder")
    assert ran["agent_id"] == coder and ran["status"] == "exited", (ran, snap["agents"])
    assert ran["judged"] is None and judge.calls == [], judge.calls
    assert [line for line, _cwd in executor.started] == ["python gen.py"]


NOT_GEN = "Do not run gen.py."


def test_full_autos_judge_asks_again_where_the_user_wrote_meanwhile(judging, wait_run, project_dir):
    client, _lead, judge, executor = judging(
        [cmd("python gen.py"), text("left it")], [], [Script([])]
    )
    judge.steps = [
        written_meanwhile(client, NOT_GEN, said("fine")),
        said("risky", "The user said not to run it."),
    ]
    _, cid, run_id = go(client, project_dir, risky="refuse")
    snap = wait_run(client, cid, run_id)
    # (its "fine" was to words without the "do not": asked once more, of the words now)
    prompts = [one[0]["content"] for one in judge.calls]
    assert len(prompts) == 2 and executor.started == [], (len(prompts), snap["commands"])
    first, second = prompts
    assert NOT_GEN not in first and NOT_GEN in second
    (refused,) = snap["commands"]
    assert refused["judged"]["verdict"] == "refuse", refused  # (Refuse and go on, the default)


def test_a_second_change_while_full_autos_judge_reads_is_its_card(judging, wait_run, project_dir):
    client, _lead, judge, executor = judging(
        [cmd("python gen.py"), text("left it")], [], [Script([])]
    )
    judge.steps = [
        written_meanwhile(client, "Also tidy the docs.", said("fine")),
        written_meanwhile(client, "And the README.", said("fine")),
    ]
    _, cid, run_id = go(client, project_dir)
    asked = card(client, cid)
    assert asked["danger"] == risk_judge.CARD.format(why=WORDS_MOVED_RISK), asked
    wait_run(client, cid, run_id)
    assert len(judge.calls) == 2 and executor.started == [], (len(judge.calls), asked)


def test_a_refusal_is_not_asked_again_however_the_words_moved(judging, wait_run, project_dir):
    client, _lead, judge, executor = judging(
        [cmd("python gen.py"), text("left it")], [], [Script([])]
    )
    judge.steps = [written_meanwhile(client, "Go ahead, run it.", said("risky", "It mails logs."))]
    _, cid, run_id = go(client, project_dir, risky="refuse")
    snap = wait_run(client, cid, run_id)
    assert len(judge.calls) == 1 and executor.started == [], (len(judge.calls), snap["commands"])


# --- slice 3a: KOLONİ's own test line, where it is not yours, is judged as an agent's own is ----

MAILS_LOGS = "It mails the logs off this machine."
DECLINED = proof.NOT_RUN.format(why="declined on its card")


def names(line, id="k1"):
    """A run_checks call naming `line` as the project's test command."""
    tests = json.dumps({"tests": [{"command": line}]})
    return StepResult("", [ToolCallRequest(id, "run_checks", tests)], 1, 1)


def named_here(client, project_dir, line, **more):
    """`go`'s chat in the project of `project_dir`, where the Orchestrator named `line` before."""
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    with client.app.state.session_factory() as session:
        found = {".": {"command": line, "from": "orchestrator", "at": "x"}}
        session.get_one(Project, pid).tests_found = found
        session.commit()
    return go(client, project_dir, **more)


def checked_tests(client, cid):
    """The tests' rows of the chat's Checked section, (text, state)."""
    snap = client.get(f"/api/conversations/{cid}").json()
    (rows,) = [m["checked"] for m in snap["messages"] if m["role"] == "checked"]
    return [(row["text"], row["state"]) for row in rows if row["kind"] == "tests"]


def makefile(project_dir):
    (project_dir / "Makefile").write_text("test:\n\techo ok\n", encoding="utf-8")


def test_a_harmless_named_test_line_runs_without_the_judge(judging, wait_run, project_dir):
    client, _lead, judge, executor = judging(
        [write("a.py", "x = 1\n"), checks(), text("done")], [], [PASS]
    )
    _, cid, run_id = named_here(client, project_dir, "python -m pytest -q")
    wait_run(client, cid, run_id)
    assert judge.calls == [] and executor.started[0][0] == "python -m pytest -q"
    assert [state for _text, state in checked_tests(client, cid)] == ["passed"]


def test_a_named_line_the_judge_finds_fine_runs(judging, wait_run, project_dir):
    client, _lead, judge, executor = judging(
        [write("a.py", "x = 1\n"), checks(), text("done")], [said("fine")], [PASS]
    )
    makefile(project_dir)
    _, cid, run_id = named_here(client, project_dir, "make test")
    snap = wait_run(client, cid, run_id)
    (ran,) = [one for one in snap["commands"] if one["command"] == "make test"]
    assert ran["status"] == "exited" and ran["judged"]["verdict"] == "fine", ran
    # (the same judge, the same prompt as an agent's own command's)
    assert len(judge.calls) == 1 and '"command": "make test"' in judge.calls[0][0]["content"]
    assert judge.calls[0][0]["content"].startswith("You decide one thing for KOLONİ")


@pytest.mark.parametrize("risky", ["refuse", "ask"])
def test_a_named_line_the_judge_finds_risky_does_what_a_risky_command_does(
    judging, wait_run, project_dir, risky
):
    # (as an agent's own line: refused - the agent told a general reason, never the judge's
    # sentence, which read the user's chat -, or, the project set to ask, its card: never a run)
    client, _lead, judge, executor = judging(
        [write("a.py", "x = 1\n"), names("make test"), text("done")],
        [said("risky", MAILS_LOGS)] * 3,
        [],
    )
    makefile(project_dir)
    _, cid, run_id = go(client, project_dir, risky=risky)
    if risky == "ask":
        asked = card(client, cid)
        assert asked["danger"] == f"KOLONİ's judge: {MAILS_LOGS}", asked
        snap = settled(client, cid, run_id)
    else:
        snap = wait_run(client, cid, run_id)
    assert executor.started == [] and judge.calls, snap["commands"]
    (answer,) = [one["result"] for one in snap["tool_calls"] if one["name"] == "run_checks"]
    rows = checked_tests(client, cid)
    assert MAILS_LOGS not in answer and MAILS_LOGS not in str(rows), (answer, rows)
    if risky == "ask":
        assert (DECLINED, "not_run") in rows, rows
        return
    assert (proof.NOT_RUN.format(why=risk_judge.REFUSED), "not_run") in rows, rows
    assert {one["status"] for one in snap["commands"] if one["command"] == "make test"} == {
        "refused"
    }


@pytest.mark.parametrize("how", ["no_model", "unread", "raises"])
def test_a_judge_that_cannot_answer_does_not_run_it(
    make_client, judging, wait_run, project_dir, monkeypatch, how
):
    # (fails closed, as for an agent's own line: no model, an answer that cannot be read, a judge
    # that broke - its card, never a run)
    from app.agent.risk_judge_mixin import RiskJudgeMixin

    steps = [write("a.py", "x = 1\n"), checks(), text("done")]
    if how == "no_model":
        executor = ScriptedExecutor([])
        client, _lead = make_client(steps, executor=executor)
    else:
        client, _lead, _judge, executor = judging(steps, [text("I cannot tell.")], [])
    if how == "raises":

        async def broken(*_args, **_more):
            raise RuntimeError("the judge broke")

        monkeypatch.setattr(RiskJudgeMixin, "_risk_judging", broken)
    makefile(project_dir)
    _, cid, run_id = named_here(client, project_dir, "make test")
    asked = card(client, cid)
    assert asked["command"] == "make test" and asked["danger"].startswith("KOLONİ's judge: ")
    settled(client, cid, run_id)
    assert executor.started == [] and checked_tests(client, cid) == [(DECLINED, "not_run")]


def test_the_same_line_is_judged_once_a_turn(judging, wait_run, project_dir):
    line = "python run_tests.py"
    (project_dir / "run_tests.py").write_text("print('4 passed')\n", encoding="utf-8")
    client, _lead, judge, executor = judging(
        [
            write("a.py", "x = 1\n"),
            names(line, "k1"),
            write("a.py", "x = 2\n", "w2"),
            StepResult("", [ToolCallRequest("k2", "run_checks", "{}")], 1, 1),
            text("done"),
        ],
        [said("fine")],
        [PASS] * 3,
    )
    _, cid, run_id = go(client, project_dir)
    wait_run(client, cid, run_id)
    assert len(judge.calls) == 1, len(judge.calls)
    assert [one for one, _cwd in executor.started].count(line) == 2, executor.started


def test_the_users_own_test_line_is_not_judged(judging, wait_run, project_dir):
    client, _lead, judge, executor = judging(
        [write("a.py", "x = 1\n"), checks(), text("done")], [], [PASS]
    )
    makefile(project_dir)
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    mine = client.patch(f"/api/projects/{pid}", json={"check_command": "make test"}, headers=OWN)
    assert mine.status_code == 200, mine.text
    _, cid, run_id = go(client, project_dir)
    wait_run(client, cid, run_id)
    assert judge.calls == [] and executor.started[0][0] == "make test"


def test_with_the_judge_off_it_runs_as_before(judging, wait_run, project_dir):
    client, _lead, judge, executor = judging(
        [write("a.py", "x = 1\n"), checks(), text("done")], [], [PASS]
    )
    makefile(project_dir)
    off = client.patch("/api/settings", json={"full_auto_judge": False}, headers=OWN)
    assert off.status_code == 200, off.text
    _, cid, run_id = named_here(client, project_dir, "make test")
    wait_run(client, cid, run_id)
    assert judge.calls == [] and executor.started[0][0] == "make test"


def test_a_named_line_over_a_package_json_an_agent_wrote_is_refused_as_risky(
    judging, wait_run, project_dir
):
    # (the twin of test_full_auto_judge's W7 test: the agent's own line "fine", the named
    # `npm test` - its package.json an agent's - "risky": not run, said in general words only)
    client, _lead, judge, executor = judging(
        [
            write("package.json", '{"scripts": {"test": "node x.js"}}'),
            cmd("npm.cmd run build"),
            StepResult("", [ToolCallRequest("k1", "run_checks", "{}")], 1, 1),
            text("done"),
        ],
        [said("fine"), *[said("risky", MAILS_LOGS)] * 2],
        [Script([])],
    )
    named(client, project_dir, "npm test")
    _, cid, run_id = go(client, project_dir, risky="refuse")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert [one for one, _cwd in executor.started] == ["npm.cmd run build"], executor.started
    (answer,) = [one["result"] for one in snap["tool_calls"] if one["name"] == "run_checks"]
    rows = checked_tests(client, cid)
    assert (proof.NOT_RUN.format(why=risk_judge.REFUSED), "not_run") in rows, rows
    assert MAILS_LOGS not in answer and MAILS_LOGS not in str(rows), (answer, rows)
    assert risk_judge.REFUSED in answer and len(judge.calls) >= 2, judge.calls


def test_always_cannot_be_said_on_the_judges_card_run_once_can(judging, wait_run, project_dir):
    # (review: Always there made a line the judge found risky the user's own on the map - unjudged
    # from then on, and at night)
    client, _lead, _judge, executor = judging(
        [write("a.py", "x = 1\n"), checks(), text("done")], [said("risky", MAILS_LOGS)], [PASS]
    )
    makefile(project_dir)
    pid, cid, run_id = named_here(client, project_dir, "make test", risky="ask")
    asked = waiting(client, cid)
    assert asked["use_it"] is False, asked  # (slice 3b: Full auto's judge's card stays its own)
    path = f"/api/commands/{asked['id']}/approve"
    refused = client.post(path, json={"remember": True}, headers=OWN)
    assert refused.status_code == 409, refused.text
    assert client.post(path, json={"remember": False}, headers=OWN).status_code == 200
    wait_run(client, cid, run_id)
    assert executor.started[0][0] == "make test"
    with client.app.state.session_factory() as session:
        project = session.get_one(Project, pid)
        assert project.test_commands == {} and project.tests_found["."]["command"] == "make test"


def test_the_judge_is_shown_the_line_that_runs_where_it_is_no_ordinary_work(client, monkeypatch):
    # (review: with coverage on, a Run on the judge's card kept the line with S9's flags while the
    # bare one was looked up - one line for the verdict, its cache and a Run on its card now; an
    # ordinary line stays ordinary, the flags being KOLONİ's own)
    from pathlib import Path
    from types import SimpleNamespace

    from app.agent.risk_judge_mixin import RiskJudgeMixin
    from app.checked.proof import TestRun

    runner, seen = client.app.state.runner, []

    async def judged(_self, _ctx, command, *_args, **_more):
        seen.append(command)
        return "", None

    monkeypatch.setattr(RiskJudgeMixin, "_risk_judged", judged)
    monkeypatch.setattr(type(runner), "_own_shell", lambda *_args: "sh")
    ctx = SimpleNamespace(cid="c", run_id="r", root=None, depth=0)  # (no root: no venv to look at)
    flags = " --cov=. --cov-report=json:out"
    for line in ("python -m pytest -q", "python -m pytest -q -p no:cacheprovider"):
        run = TestRun(line, ".", False)
        client.portal.call(runner._tests_judged, ctx, run, line + flags, Path("."))
    assert seen == ["python -m pytest -q", f"python -m pytest -q -p no:cacheprovider{flags}"]
