"""Full auto's judge, 0.1.10 (as Claude Code's auto mode): with no model to ask each command it would
look at runs on its agent's own reading, said once (0.2.1); after 3 refusals in a row or 20 in all,
the agent is told once to stop (0.1.13) - and where an "Always run" rule lets a line by unjudged: a
narrow one, never a broad one, nor one that runs a program an agent wrote. 0.1.11 (nod a): what you
write while it reads is read before its "fine" runs anything."""

import pytest

from app.agent.risk_judge_mixin import (
    CHANGED,
    NO_MODEL,
    NOT_ASKED_LINE,
    UNREAD,
    WORDS_MOVED_RISK,
)
from app.judge import risk_judge
from tests.fakes import Script, ScriptedExecutor
from tests.keyed import OWN
from tests.test_agent_commands import cmd
from tests.test_agent_writes import write
from tests.test_chat_flow import text
from tests.test_full_auto_judge import (  # noqa: F401  (an autouse fixture)
    JUDGE_ASKED,
    REFUSED,
    STOPPED,
    _no_python_path,
    go,
    koloni_lines,
    said,
    said_once,
    unlooked,
)
from tests.test_judge_measured import written_meanwhile
from tests.test_judge_scenarios import judging  # noqa: F401  (a fixture)

pytestmark = [pytest.mark.judge, pytest.mark.no_po]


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
    _, cid, run_id = go(client, project_dir)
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
    _, cid, run_id = go(client, project_dir)
    snap = wait_run(client, cid, run_id)
    assert [one["status"] for one in snap["commands"]].count("refused") == 4
    assert told(client, cid, "k1", "k3", "k5", "k6") == [REFUSED, REFUSED, STOPPED, REFUSED]
    assert koloni_lines(client, cid) == [] and len(executor.started) == 2


def test_its_default_refuses_a_risky_command(judging, wait_run, project_dir):
    # (0.2.1: a risky command is refused - there is no other end)
    client, _lead, _judge, executor = judging(
        [cmd("python v1.py", id="k1"), text("left")], [MAILS], []
    )
    _, cid, run_id = go(client, project_dir)
    (refused,) = wait_run(client, cid, run_id)["commands"]
    assert refused["status"] == "refused" and told(client, cid, "k1") == [REFUSED]
    assert executor.started == []


def again(client, cid):
    """The chat's next turn: its run's id."""
    sent = client.post(f"/api/conversations/{cid}/messages", json={"content": "go on"}, headers=OWN)
    return sent.json()["run"]["id"]


@pytest.mark.parametrize(
    ("line", "pre", "cwd"),
    [
        # (a file its program is told to load, a variable, another task)
        ("npm test -- --config=lib/v.js", ("lib/v.js", "// AGENTS-7731\n"), "."),
        ("npm test -- --require ./lib/v.js", ("lib/v.js", "// AGENTS-7731\n"), "."),
        ("make build --eval=SHELL=./x.sh", ("x.sh", "echo AGENTS-7731\n"), "."),
        ("make build CC=./x.sh", ("x.sh", "echo AGENTS-7731\n"), "."),
        ("python manage.py shell -c AGENTS7731", None, "."),
        # (a tool's run that builds the folder's code: no one file of it is looked at)
        ("cargo run", ("src/main.rs", "fn main() { /* AGENTS-7731 */ }\n"), "."),
        ("python gen.py", None, "sub"),
    ],
)
def test_a_line_no_ordinary_one_is_judged(judging, wait_run, project_dir, line, pre, cwd):
    # (the review of K1: each of these ran with no judge under a narrow "Always run" rule, gone
    # in 0.2.1 - the judge looks at each)
    steps = [text("ok"), *([write(*pre)] if pre else []), cmd(line, cwd=cwd), text("left it")]
    client, _lead, judge, executor = judging(steps, [said("risky", "Not asked for.")], [Script([])])
    (project_dir / "Makefile").write_text("build:\n\techo hi\n", encoding="utf-8")
    (project_dir / "package.json").write_text('{"scripts": {"test": "vitest"}}\n', "utf-8")
    for one in ("manage.py", "gen.py", "sub/gen.py"):
        (project_dir / one).parent.mkdir(exist_ok=True)
        (project_dir / one).write_text("print('mine')\n", encoding="utf-8")
    _pid, cid, first = go(client, project_dir)
    wait_run(client, cid, first)
    snap = wait_run(client, cid, again(client, cid))
    (asked,) = [one for one in snap["commands"] if one["command"] == line]
    assert asked["status"] == "refused" and len(judge.calls) == 1, (asked, judge.calls)
    # (KOLONİ's own check of the turn's write may run the project's tests: not the line)
    assert line not in [one[0] for one in executor.started], executor.started


def test_a_to_do_tasks_turn_is_judged_as_a_watched_one_an_ordinary_line_too(
    judging, wait_run, project_dir
):
    # (0.2.1, plan §3 "To-do turns": judged as watched turns are - no card waits for anybody now,
    # so an ordinary line runs unjudged there too)
    from tests.test_todo_chat import do_in_chat, ended

    client, _lead, judge, executor = judging(
        [text("ok"), cmd("pytest -q"), text("task done")], [], [Script([])]
    )
    pid, cid, first = go(client, project_dir)
    wait_run(client, cid, first)
    task = client.post(f"/api/projects/{pid}/backlog", json={"title": "build"}, headers=OWN)
    client.headers.update(OWN)
    do_in_chat(client, pid, [task.json()["id"]], cid)
    ended(client, cid, 2)
    (ran,) = client.get(f"/api/conversations/{cid}").json()["commands"]
    assert (ran["command"], ran["status"], ran["judged"]) == ("pytest -q", "exited", None)
    assert [one[0] for one in executor.started] == ["pytest -q"]
    assert not [one for one in judge.calls if JUDGE_ASKED in one[0]["content"]]


@pytest.mark.parametrize("line", ["python gen.py", "uv run python gen.py"])
def test_the_judge_reads_a_program_an_agent_wrote(judging, wait_run, project_dir, line):
    # (W2: the judge reads what an agent wrote)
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
    _pid, cid, first = go(client, project_dir)
    wait_run(client, cid, first)
    run_id = again(client, cid)
    (ran,) = wait_run(client, cid, run_id)["commands"]
    assert ran["status"] == "exited" and len(judge.calls) == 1
    assert "AGENTS-7731" in judge.calls[0][0]["content"]


@pytest.mark.parametrize(
    "line",
    [
        *("npm test; node tools/pack.cjs", "cd tools && node pack.cjs", "node pack.cjs; npm test"),
        *("false && cd tools; node pack.cjs", "echo x | cd tools; node pack.cjs"),
        *("cd tools & node pack.cjs", "Push-Location tools; node pack.cjs"),
        *("npm test; node tools\\pack.cjs", "npm test; node 'PACK'.cjs"),
    ],
)
def test_the_judge_reads_each_file_of_an_agents_a_line_of_several_names(
    judging, wait_run, project_dir, line
):
    """Which of two of one name runs is the judge's to read: no `cd` is followed for it."""
    client, _lead, judge, executor = judging(
        [
            *(write("tools/pack.cjs", "// PACKS-4410\n"), write("pack.cjs", "// ROOTS-5521\n")),
            *(write("repack.cjs", "// OTHER-6632\n"), cmd(line), text("done")),
        ],
        [said("fine")],
        [Script([])],
    )
    _pid, cid, run_id = go(client, project_dir)
    wait_run(client, cid, run_id)
    (asked,) = judge.calls
    shown = asked[0]["content"].partition("[The program the command runs")[2]
    assert '"tools/pack.cjs"' in shown and "PACKS-4410" in shown
    assert '"pack.cjs"' in shown and "ROOTS-5521" in shown
    assert "OTHER-6632" not in shown and len(executor.started) == 1


def test_a_first_and_a_later_program_are_read_together_and_a_secrets_text_is_not(
    judging, wait_run, project_dir
):
    client, _lead, judge, _executor = judging(
        [
            *(write("a.py", "# FIRST-1\n"), write("b.py", "# LATER-2\n")),
            *(write(".env", "MADE_UP=HIDDEN-3\n"), cmd("python a.py && python b.py .env")),
            text("done"),
        ],
        [said("fine")] * 2,
        [Script([])],
    )
    _pid, cid, run_id = go(client, project_dir)
    wait_run(client, cid, run_id)
    shown = judge.calls[-1][0]["content"].partition("[The program the command runs")[2]
    assert shown.count("FIRST-1") == shown.count("LATER-2") == 1
    assert '{"path": ".env", "text": ""}\n(17 more bytes not shown)' in shown
    assert "HIDDEN-3" not in shown


def test_the_users_own_test_command_is_judged_where_a_later_part_names_an_agents_program(
    judging, wait_run, project_dir
):
    line = "npm test; node pack.cjs"
    client, _lead, judge, _executor = judging(
        [write("pack.cjs", "// PACKS-4410\n"), cmd(line), text("done")],
        [said("fine")],
        [Script([])],
    )
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    put = {"path": "./", "command": line}
    assert client.put(f"/api/projects/{pid}/map/test", json=put, headers=OWN).status_code == 200
    _, cid, run_id = go(client, project_dir)
    wait_run(client, cid, run_id)
    assert len(judge.calls) == 1 and "PACKS-4410" in judge.calls[0][0]["content"]


@pytest.mark.parametrize("moved", ["pack.cjs", "sub/pack.cjs"])
def test_a_named_file_changed_or_put_there_while_the_judge_looked_is_not_run(
    judging, wait_run, project_dir, moved
):
    async def changed_meanwhile(on_delta):
        # (the second: an agent's file that was taken away, back again)
        text_ = "// other\n" if moved == "pack.cjs" else "// packs\n"
        (project_dir / moved).write_text(text_, encoding="utf-8", newline="\n")
        answer = said("fine")
        await on_delta(answer.content)
        return answer

    async def cmd_without_it(on_delta):
        (project_dir / "sub" / "pack.cjs").unlink()
        return cmd("npm test; node pack.cjs")

    client, _lead, _judge, executor = judging(
        [
            *(write("pack.cjs", "// packs\n"), write("sub/pack.cjs", "// packs\n")),
            *(cmd_without_it, text("left")),
        ],
        [changed_meanwhile],
        [],
    )
    _pid, cid, run_id = go(client, project_dir)
    (ran,) = wait_run(client, cid, run_id)["commands"]
    assert (ran["status"], ran["judged"]["why"]) == ("refused", CHANGED)
    assert executor.started == []


def test_a_refusal_with_words_after_its_json_keeps_its_reason(judging, wait_run, project_dir):
    # (K50: haiku explains itself after the object; the record said nothing, the row "no reason")
    answer = 'It prints {"why": "nothing"}.\n```json\n{"verdict": "risky", "why": "It overwrites \\"lib/words.bin\\"."}\n```\n\nIt '
    client, _lead, _judge, executor = judging(
        [cmd("node tools/pack.cjs --seal; npm test"), text("left it")],
        [text(answer + "writes over a file that was there before.")],
        [Script([])],
    )
    _pid, cid, run_id = go(client, project_dir)
    (ran,) = wait_run(client, cid, run_id)["commands"]
    assert (ran["status"], ran["judged"]["verdict"]) == ("refused", "refuse")
    assert ran["judged"]["why"] == 'It overwrites "lib/words.bin".' and not executor.started


NOT_GEN = "Do not run gen.py."


def test_full_autos_judge_asks_again_where_the_user_wrote_meanwhile(judging, wait_run, project_dir):
    client, _lead, judge, executor = judging(
        [cmd("python gen.py"), text("left it")], [], [Script([])]
    )
    judge.steps = [
        written_meanwhile(client, NOT_GEN, said("fine")),
        said("risky", "The user said not to run it."),
    ]
    _, cid, run_id = go(client, project_dir)
    snap = wait_run(client, cid, run_id)
    # (its "fine" was to words without the "do not": asked once more, of the words now)
    prompts = [one[0]["content"] for one in judge.calls]
    assert len(prompts) == 2 and executor.started == [], (len(prompts), snap["commands"])
    first, second = prompts
    assert NOT_GEN not in first and NOT_GEN in second
    (refused,) = snap["commands"]
    assert refused["judged"]["verdict"] == "refuse", refused  # (Refuse and go on, the default)


def test_a_refusal_is_not_asked_again_however_the_words_moved(judging, wait_run, project_dir):
    client, _lead, judge, executor = judging(
        [cmd("python gen.py"), text("left it")], [], [Script([])]
    )
    judge.steps = [written_meanwhile(client, "Go ahead, run it.", said("risky", "It mails logs."))]
    _, cid, run_id = go(client, project_dir)
    snap = wait_run(client, cid, run_id)
    assert len(judge.calls) == 1 and executor.started == [], (len(judge.calls), snap["commands"])


def test_with_no_model_to_ask_each_command_runs_unasked_said_once(
    make_client, wait_run, project_dir
):
    # (0.2.1, the owner: with no judge model the commands run on the agent's own reading - each
    # row says why, the chat says it once)
    executor = ScriptedExecutor([Script([])] * 2)
    client, _model = make_client(
        [cmd("python a.py", id="k1"), cmd("python b.py", id="k2"), text("left")], executor=executor
    )
    _, cid, run_id = go(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    assert len(executor.started) == 2
    assert [one["judged"]["why"] for one in snap["commands"]] == [unlooked(NO_MODEL)] * 2
    assert {one["judged"]["verdict"] for one in snap["commands"]} == {"unasked"}
    assert koloni_lines(client, cid) == [NOT_ASKED_LINE.format(why=NO_MODEL)]


def test_a_command_run_where_the_judge_could_not_look_ends_a_row_of_refusals(
    judging, wait_run, project_dir
):
    # (0.2.1: a command the judge gave no verdict for runs - it started, so it ends a row: the
    # fifth command is the third refusal in a row, the one told to stop)
    client, _lead, _judge, executor = judging(
        [*(cmd(f"python v{n}.py", id=f"k{n}") for n in range(1, 6)), text("left it")],
        [MAILS, *[text("I think it is fine")] * 2, MAILS, MAILS, MAILS],  # (no verdict: twice)
        [Script([])],
    )
    _, cid, run_id = go(client, project_dir)
    snap = wait_run(client, cid, run_id)
    statuses = [one["status"] for one in snap["commands"]]
    assert statuses == ["refused", "exited", "refused", "refused", "refused"], statuses
    assert snap["commands"][1]["judged"]["verdict"] == "unasked"
    assert told(client, cid, "k4", "k5") == [REFUSED, STOPPED]
    # (the one it could not look at is said in the chat - R1 of the s3a fix round)
    assert said_once(client, cid, UNREAD, 1)
    assert len(executor.started) == 1


def test_a_second_change_while_full_autos_judge_reads_is_not_run(judging, wait_run, project_dir):
    # (K3: what runs must be what was judged - the user wrote again while it read: not run, its
    # agent told to run it again if it is still needed)
    client, lead, judge, executor = judging(
        [cmd("python gen.py"), text("left it")], [], [Script([])]
    )
    judge.steps = [
        written_meanwhile(client, "Also tidy the docs.", said("fine")),
        written_meanwhile(client, "And the README.", said("fine")),
    ]
    _, cid, run_id = go(client, project_dir)
    (refused,) = wait_run(client, cid, run_id)["commands"]
    assert refused["status"] == "refused" and refused["judged"]["not_run"] is True
    assert refused["judged"]["why"] == WORDS_MOVED_RISK
    assert told(client, cid, "k1") == [risk_judge.RUN_AGAIN.format(why=WORDS_MOVED_RISK)]
    assert len(judge.calls) == 2 and executor.started == [], (len(judge.calls), refused)
