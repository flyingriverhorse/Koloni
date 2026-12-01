"""Slice 4-D (0.1.11): in a ☾ Away job at Full auto, a plain delete or throw-away inside the job's own
copy - the night's list parks it - goes to Full auto's judge as it does in a turn you watch: "fine"
runs it, "risky" parks it with the judge's reason, anything else parks it with the list's own
sentence. Everything else the night parks stays parked, and the judge is never asked of it: a push,
a stop by name, a send, an install or a wrapper, a file that steers an agent, a secret, `.git`, all
of the folder or a path out of it, a recursive delete in a copy with linked dependency folders,
git that reaches a branch worktree's shared repository, a line that is not plain; a job not at
Full auto, the chat the user went away from, a To-do task's turn and a side of a comparison."""

import asyncio
import json
import os
import threading

import pytest
from sqlalchemy import select

from app.agent.ctx import Ctx
from app.db.away_models import Parked
from app.db.judge_models import JudgeAllowed
from app.db.models import Command
from app.judge import risk_judge
from app.nights import parked
from app.shell.commands import DELETES_THROUGH_LINKS, KILLS_BY_NAME, SHARED_GIT
from tests.conftest import scaled
from tests.fakes import Script
from tests.keyed import OWN
from tests.test_agent_commands import cmd
from tests.test_agent_writes import edit, write
from tests.test_away_branch_scenarios import repo  # noqa: F401  (a fixture)
from tests.test_away_park import call_result, commands_in
from tests.test_away_scenarios import ended, night, proposed_in, to_do
from tests.test_away_waiting import decide, waiting
from tests.test_backlog_auto import until
from tests.test_chat_flow import text
from tests.test_claude_native import claude_app  # noqa: F401  (a fixture)
from tests.test_full_auto_judge import JUDGE_ASKED, card, go, said
from tests.test_full_auto_judge_list import link, unlink
from tests.test_judge_scenarios import judged_by_local, judging  # noqa: F401  (a fixture)
from tests.test_take_in_scenarios import needs_git

pytestmark = [pytest.mark.judge, pytest.mark.no_po]

ONE = {"jobs": [{"title": "zebra-cleanup"}]}
GONE_WORDS = "I'm going out. Work through the To-do list while I'm away."
RISKY = "It deletes the build output the user did not ask to remove."


@pytest.fixture(autouse=True)
def _no_python_path(monkeypatch):
    monkeypatch.delenv("PYTHONPATH", raising=False)


def lines(*commands):
    """One job's steps: a write first (a job's copy is made as it starts; the write is work on
    record), then each line, each its own call."""
    return [edit(), *(cmd(line, id=f"k{at}") for at, line in enumerate(commands))]


def away_night(
    judging,
    wait_run,
    project_dir,
    steps,
    verdicts,
    scripts=(),
    mode="full_auto",
    later=(),
    off=False,
):
    """A chat at `mode` puts one job on To-do and the user goes away: the job plays `steps`, then
    says it is done (`later`: its going-on turn's). (client, judge, executor, the night, the job)
    once the night is over."""
    client, _lead, judge, executor = judging(
        [to_do(ONE), text("on your To-do"), *steps, text("one done"), *later],
        verdicts,
        list(scripts),
    )
    if off:  # (Full auto's judge switched off)
        assert client.patch(
            "/api/settings", json={"full_auto_judge": False}, headers=OWN
        ).is_success
    pid, cid, run_id = go(client, project_dir, GONE_WORDS, mode=mode)
    wait_run(client, cid, run_id)
    gone = client.post(
        f"/api/conversations/{cid}/away", json={"task_ids": proposed_in(client, cid)}, headers=OWN
    )
    assert gone.status_code == 200, gone.text
    done = ended(client, pid)
    return client, judge, executor, done, done["jobs"][0]


def asked_of(judge):
    """What Full auto's judge was asked (the Scout's looks ask the same model of other things)."""
    return [one[0]["content"] for one in judge.calls if JUDGE_ASKED in one[0]["content"]]


def parked_rows(client):
    with client.app.state.session_factory() as session:
        return list(session.scalars(select(Parked).where(Parked.kind == "command")))


def judged_record(client, line):
    with client.app.state.session_factory() as session:
        return session.scalars(select(Command.judged).where(Command.command == line)).one()


def all_parked_unjudged(client, judge, executor, job, commands):
    """Each line parked with the list's own reason, none run, the judge asked of none."""
    rows = parked_rows(client)
    assert sorted(row.what for row in rows) == sorted(commands), [r.what for r in rows]
    assert all(row.data["reason"] != "judge" and row.data["judge"] is None for row in rows)
    assert asked_of(judge) == [] and executor.started == []
    assert (job["state"], job["why"]) == ("waits", f"{len(commands)} parked")
    return rows


def whys(client, job):
    """Why each command of the job's was asked (its call's reason, as its card shows it)."""
    calls = client.get(f"/api/conversations/{job['conversation_id']}").json()["tool_calls"]
    return {one["why_asked"] for one in calls if one["name"] == "run_command"}


# --- fine runs, risky waits with its reason, anything else waits with the list's sentence ------


def test_a_full_auto_jobs_plain_delete_in_its_copy_runs_on_the_judges_fine(
    judging, wait_run, project_dir
):
    client, judge, executor, _done, job = away_night(
        judging,
        wait_run,
        project_dir,
        lines("rm -rf docs"),
        [said("fine", "Old docs.")] * 4,
        [Script([])],
    )
    assert [(r.what, r.data) for r in parked_rows(client)] == [] and job["state"] == "done"
    ((line, cwd),) = executor.started
    assert line == "rm -rf docs" and os.path.realpath(cwd) != os.path.realpath(project_dir)
    record = judged_record(client, "rm -rf docs")
    assert (record["verdict"], record["looked"]) == ("fine", True)
    # (it read the words of the chat the user went away from, not the task's own)
    (prompt,) = asked_of(judge)
    assert GONE_WORDS in prompt and "zebra-cleanup" not in prompt


def test_the_judges_risky_parks_it_with_the_judges_reason_and_the_job_goes_on(
    judging, wait_run, project_dir
):
    client, judge, executor, done, job = away_night(
        judging, wait_run, project_dir, lines("rm -rf docs"), [said("risky", RISKY)] * 4
    )
    assert (job["state"], job["why"]) == ("waits", "1 parked") and executor.started == []
    # (the Waiting row: the line, the judge's sentence as a judge-asked line's, the list's beside it)
    (row,) = parked_rows(client)
    assert (row.what, row.data["judge"]) == ("rm -rf docs", f"KOLONİ's judge: {RISKY}")
    (shown,) = waiting(client, done["id"])
    assert (shown["what"], shown["why"]) == ("rm -rf docs", f"KOLONİ's judge: {RISKY}")
    assert shown["danger"] == "Deletes files or disks."
    record = judged_record(client, "rm -rf docs")
    assert (record["verdict"], record["why"], record["looked"]) == ("risky", RISKY, True)
    cid = job["conversation_id"]
    assert call_result(client, cid, "k0").startswith(parked.said("rm -rf docs", "."))
    run = client.get(f"/api/conversations/{cid}").json()["runs"][0]
    assert run["status"] == "completed" and len(asked_of(judge)) == 1


@pytest.mark.parametrize("why", ["no answer", "switch off", "no model"])
def test_no_answer_parks_it_with_the_lists_own_sentence(
    judging, wait_run, project_dir, monkeypatch, why
):
    if why == "no model":
        monkeypatch.setattr("app.agent.risk_judge_mixin.judge_pick", lambda *_a, **_k: None)
    verdicts = [text("I cannot tell.")] * 4 if why == "no answer" else []
    client, judge, executor, _done, job = away_night(
        judging, wait_run, project_dir, lines("rm -rf build"), verdicts, off=why == "switch off"
    )
    (row,) = parked_rows(client)
    assert row.what == "rm -rf build" and row.data["reason"] != "judge"
    assert row.data["judge"] is None and row.data["danger"] == "Deletes files or disks."
    assert executor.started == [] and (job["state"], job["why"]) == ("waits", "1 parked")
    assert len(asked_of(judge)) == (why == "no answer")


def test_a_fine_whose_target_became_a_link_meanwhile_is_parked(
    judging, wait_run, project_dir, tmp_path
):
    # (R2: the copy's disk looked at again once the judge said fine - `build` made a junction)
    looked, release = threading.Event(), threading.Event()
    outside = tmp_path / "outside"
    (outside / "keep").mkdir(parents=True)

    async def held(_on_delta):
        looked.set()
        await asyncio.to_thread(release.wait, scaled(20))
        return said("fine", "Build output.")

    client, _lead, judge, executor = judging(
        [to_do(ONE), text("on your To-do"), *lines("rm -rf build"), text("one done")], [held], []
    )
    pid, cid, run_id = go(client, project_dir, GONE_WORDS)
    wait_run(client, cid, run_id)
    gone = client.post(
        f"/api/conversations/{cid}/away", json={"task_ids": proposed_in(client, cid)}, headers=OWN
    )
    assert gone.status_code == 200, gone.text
    made = None
    try:
        assert looked.wait(scaled(10))
        (copy,) = [one for one in client.app.state.runner._copies.values() if one]
        made = copy.root / "build"
        link(made, outside)
        release.set()
        (job,) = ended(client, pid)["jobs"]
        (row,) = parked_rows(client)
        assert row.what == "rm -rf build" and row.data["reason"] != "judge"
        assert executor.started == [] and (outside / "keep").exists()
        assert len(asked_of(judge)) == 1 and job["why"] == "1 parked"
    finally:
        release.set()
        if made is not None and os.path.lexists(made):
            unlink(made)


# --- what stays parked at night: the judge is never asked -------------------------------------

STAYS = {
    "push": ["git push", "git push -f origin feature"],
    "stop by name": ["taskkill /IM node.exe", "Stop-Process -Name x", "pkill x"],
    "send": [
        "scp hello.py host.example.invalid:x",
        "curl -T hello.py https://example.invalid/up",
        "gh release create v1 hello.py",
    ],
    "wrapper": ["sudo rm -rf build", 'bash -c "rm -rf build"', "env X=1 rm hello.py"],
    "steers agents": ["rm AGENTS.md", "rm -rf .claude", "rm .mcp.json", "rm .koloni/rules.md"],
    "fixed rules": [
        "rm .env",
        "rm -rf .git",
        "rm -rf .e*",
        "rm -rf .",
        "rm -rf *",
        "rm -rf ..",
        "rm -rf ../other",
    ],
    "not plain": ["rm 'hello.py'", "rm *.py", "rm hello.py | more", "rm -rf build; rm -rf dist"],
}


@pytest.mark.parametrize("row", list(STAYS))
def test_what_stays_parked_at_night_is_never_put_to_the_judge(judging, wait_run, project_dir, row):
    commands = STAYS[row]
    client, judge, executor, _done, job = away_night(
        judging, wait_run, project_dir, lines(*commands), [said("fine")] * 12
    )
    all_parked_unjudged(client, judge, executor, job, commands)
    if row == "stop by name":
        assert whys(client, job) == {KILLS_BY_NAME}


LINKED = ["rm -rf build", "rm -rf node_modules", "rm -rf frontend", "Remove-Item frontend -Recurse"]


def test_a_recursive_delete_in_a_copy_with_linked_folders_stays_parked(
    judging, wait_run, project_dir
):
    # (a recursive delete may go through a junction into the project's own node_modules)
    (project_dir / "node_modules" / "pkg").mkdir(parents=True)
    (project_dir / "node_modules" / "pkg" / "index.js").write_text("// the project's own\n")
    (project_dir / "frontend").mkdir()
    client, judge, executor, _done, job = away_night(
        judging, wait_run, project_dir, lines(*LINKED), [said("fine")] * 8
    )
    all_parked_unjudged(client, judge, executor, job, LINKED)
    assert whys(client, job) == {DELETES_THROUGH_LINKS}
    assert (project_dir / "node_modules" / "pkg" / "index.js").exists()


SHARED = [
    "git reset --hard",
    "git clean -fd",
    "git stash drop",
    "git stash clear",
    "git branch -D x",
    "git tag -d x",
    "git checkout other",
]


@needs_git
def test_git_that_reaches_a_worktrees_shared_repository_stays_parked(
    judging,
    wait_run,
    repo,  # noqa: F811
):
    client, judge, executor, _done, job = away_night(
        judging, wait_run, repo, lines(*SHARED), [said("fine")] * 12
    )
    assert job["mode"] in ("branch", "push"), job
    all_parked_unjudged(client, judge, executor, job, SHARED)
    assert whys(client, job) == {SHARED_GIT}


@needs_git
def test_a_throw_away_of_a_worktrees_own_file_is_the_judges(
    judging,
    wait_run,
    repo,  # noqa: F811
):
    client, judge, executor, _done, job = away_night(
        judging,
        wait_run,
        repo,
        lines("git checkout -- hello.py"),
        [said("fine", "Its own edit.")] * 4,
        [Script([])],
    )
    assert parked_rows(client) == [] and job["mode"] in ("branch", "push")
    assert [line for line, _cwd in executor.started] == ["git checkout -- hello.py"]
    assert len(asked_of(judge)) == 1


@needs_git
@pytest.mark.parametrize("line", ["git checkout -- .", "git restore ."])
def test_a_revert_of_all_of_a_worktree_is_the_judges_as_by_day(
    judging,
    wait_run,
    repo,  # noqa: F811
    line,
):
    # (the job's own uncommitted work in its own worktree: K3 reads this one by day too)
    client, judge, executor, _done, _job = away_night(
        judging, wait_run, repo, lines(line), [said("fine", "Its own edit.")] * 4, [Script([])]
    )
    assert parked_rows(client) == [] and [one for one, _cwd in executor.started] == [line]
    assert len(asked_of(judge)) == 1


@pytest.mark.parametrize("verdict", ["fine", "risky"])
def test_a_cli_jobs_delete_in_its_copy_is_judged_as_koloni_s_own(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
    verdict,
):
    # (`ask_for` has no `where`: a CLI's line in its copy went by its gate already - the same answer)
    (project_dir / "docs").mkdir()
    client, provider, default = claude_app(
        [
            {"tool": "Bash", "input": {"command": "rm -rf docs"}, "result": ""},
            {"say": "done"},
        ],
        default_steps=[to_do(ONE), text("on your To-do"), *[said(verdict, RISKY)] * 6],
    )
    judged_by_local(client, provider)
    pid, cid, run_id = go(client, project_dir, GONE_WORDS)
    wait_run(client, cid, run_id)
    assert client.patch(
        f"/api/conversations/{cid}", json={"provider_id": provider["id"]}, headers=OWN
    ).is_success
    gone = client.post(
        f"/api/conversations/{cid}/away", json={"task_ids": proposed_in(client, cid)}, headers=OWN
    )
    assert gone.status_code == 200, gone.text
    (job,) = ended(client, pid)["jobs"]
    asked = [one for one in claude_app.record()["asked"] if "rm -rf docs" in json.dumps(one)]
    rows = parked_rows(client)
    if verdict == "fine":
        assert rows == [] and job["state"] == "done", [r.data for r in rows]
        assert [one["behavior"] for one in asked] == ["allow"]
    else:
        (row,) = rows
        assert (row.what, row.data["judge"]) == ("rm -rf docs", f"KOLONİ's judge: {RISKY}")
        assert job["why"] == "1 parked"
    assert len(asked_of(default)) == 1


# --- the turns it does not touch ------------------------------------------------------------


def test_a_job_at_auto_edit_keeps_the_nights_list(judging, wait_run, project_dir):
    client, judge, executor, _done, job = away_night(
        judging, wait_run, project_dir, lines("rm -rf build"), [said("fine")] * 4, mode="auto_edit"
    )
    all_parked_unjudged(client, judge, executor, job, ["rm -rf build"])


def gate(client, monkeypatch, run_id="r"):
    """The runner with a job's run `run_id` at Full auto in its own copy - the gate's facts set."""
    runner = client.app.state.runner
    monkeypatch.setitem(runner._away_jobs, run_id, "a")
    monkeypatch.setattr(runner, "_away_full_auto", lambda _ctx: True)
    monkeypatch.setattr(runner, "_in_its_copy", lambda _ctx, _root: True)
    return runner


FOUND = ("Deletes files or disks.", None)


def ctx_of(run_id="r"):
    return Ctx(run_id=run_id, cid="c", root=None, agent_id="a", role="Lead", tools=(), depth=0)


def test_the_gate_takes_a_jobs_line_only_as_written_here(judging, monkeypatch, project_dir):
    client, *_ = judging([], [], [])
    runner = gate(client, monkeypatch)
    takes = runner._risk_takes
    assert takes(ctx_of(), "rm -rf build", ".", project_dir, FOUND, True)
    # (no push of any kind at night, a file that steers, the job not at Full auto, not in its copy)
    assert not takes(ctx_of(), "git push", ".", project_dir, FOUND, True, push=True)
    assert not takes(ctx_of(), "rm AGENTS.md", ".", project_dir, FOUND, True)
    monkeypatch.setattr(runner, "_in_its_copy", lambda _ctx, _root: False)
    assert not takes(ctx_of(), "rm -rf build", ".", project_dir, FOUND, True)
    monkeypatch.setattr(runner, "_in_its_copy", lambda _ctx, _root: True)
    monkeypatch.setattr(runner, "_away_full_auto", lambda _ctx: False)
    assert not takes(ctx_of(), "rm -rf build", ".", project_dir, FOUND, True)


def test_the_chat_gone_away_from_keeps_its_card(judging, monkeypatch, project_dir):
    # (a turn of the chat the user went away from - no job's: today's answer, its live card)
    client, *_ = judging([], [], [])
    runner = client.app.state.runner
    monkeypatch.setattr(runner, "_full_auto", lambda _ctx: True)
    monkeypatch.setattr(runner, "_away_full_auto", lambda _ctx: True)
    monkeypatch.setattr(runner, "_in_its_copy", lambda _ctx, _root: True)
    monkeypatch.setattr("app.agent.risk_judge_mixin.away.gone_from", lambda *_: object())
    assert not runner._risk_takes(ctx_of(), "rm -rf build", ".", project_dir, FOUND, True)


@pytest.mark.parametrize("where", ["todo", "side"])
def test_a_todo_turn_and_a_side_are_unchanged(judging, monkeypatch, project_dir, where):
    client, *_ = judging([], [], [])
    runner = gate(client, monkeypatch)
    if where == "todo":
        monkeypatch.setattr(runner, "_todo_turns", {"r"})
    else:
        monkeypatch.setitem(runner._sides, "r", "a")
    assert not runner._risk_takes(ctx_of(), "rm -rf build", ".", project_dir, FOUND, True)


# --- the morning and the going-on turn ------------------------------------------------------


def test_the_mornings_run_of_a_row_the_judge_parked_runs_it_once_and_keeps_nothing(
    judging, wait_run, project_dir
):
    client, judge, executor, done, job = away_night(
        judging,
        wait_run,
        project_dir,
        lines("rm -rf docs"),
        [said("risky", RISKY)] * 4,
        [Script([])],
        later=[text("went on")],
    )
    (row,) = waiting(client, done["id"])
    assert decide(client, done["id"], row["id"], "run").status_code == 200
    pid = client.get(f"/api/conversations/{job['conversation_id']}").json()["conversation"][
        "project_id"
    ]
    until(lambda: night(client, pid)["jobs"][0]["state"] == "done")
    assert [line for line, _cwd in executor.started] == ["rm -rf docs"]
    runner = client.app.state.runner
    with client.app.state.session_factory() as session:
        assert session.scalars(select(JudgeAllowed)).all() == []
    assert not [k for one in runner._risk_cache.values() for k, v in one.items() if v == "approved"]
    assert len(asked_of(judge)) == 1


def test_a_going_on_turn_after_the_night_is_judged_and_its_risky_is_a_live_card(
    judging, wait_run, project_dir
):
    client, _lead, judge, executor = judging(
        [
            to_do(ONE),
            text("on your To-do"),
            *lines("rm -rf docs"),
            text("one done, the delete waits"),
            cmd("rm -rf dist", id="k9"),
            text("went on"),
        ],
        [said("risky", RISKY)] * 6,  # (the Scout's looks take some: one sentence for all)
        [],
    )
    pid, cid, run_id = go(client, project_dir, GONE_WORDS)
    wait_run(client, cid, run_id)
    gone = client.post(
        f"/api/conversations/{cid}/away", json={"task_ids": proposed_in(client, cid)}, headers=OWN
    )
    assert gone.status_code == 200, gone.text
    done = ended(client, pid)
    (row,) = waiting(client, done["id"])
    assert decide(client, done["id"], row["id"], "reject").status_code == 200
    job_cid = done["jobs"][0]["conversation_id"]
    # (no night now - nothing parks: the judge's risky is a card the user decides live)
    asked = card(client, job_cid, seconds=20)
    assert asked["command"] == "rm -rf dist" and asked["danger"] == "Deletes files or disks."
    assert (asked["judged"]["verdict"], asked["judged"]["why"]) == ("risky", RISKY)
    until(lambda: night(client, pid)["jobs"][0]["state"] == "done")
    assert executor.started == [] and len(parked_rows(client)) == 1
    assert ["rm -rf dist" in one for one in asked_of(judge)] == [False, True]


# --- a job's turn still at work after the night ended ----------------------------------------
# (I'm back, or a message of the user's, ends the night but not the job's turn: no night, no
# going-on turn - its commands are judged all the same, and a card is the user's, not parked)

GEN = "python gen.py"
RUNS_IT = "It runs a script an agent wrote."


def back_mid_job(judging, wait_run, project_dir, gate, verdicts, scripts=(), **more):
    """A chat at `mode` (Full auto) puts one job on To-do and the user goes away; the job writes
    gen.py, and its next step - `line` (`GEN`) - is held while the user comes back (`by`: "back",
    I'm back; "message", a message of theirs in the chat they went away from), then let go: its
    command comes after the night. `off`: Full auto's judge switched off first; `risky`: what
    the judge's "risky" does ("refuse": Refuse and go on). (client, judge, executor, pid, the
    job's chat)."""
    line, by = more.get("line", GEN), more.get("by", "back")
    steps = [to_do(ONE), text("on your To-do"), write("gen.py", "print(1)\n")]
    steps += [gate.step(cmd(line, id="k1")), *([text("welcome back")] if by == "message" else [])]
    client, _lead, judge, executor = judging([*steps, text("one done")], verdicts, list(scripts))
    if more.get("off"):
        assert client.patch(
            "/api/settings", json={"full_auto_judge": False}, headers=OWN
        ).is_success
    mode, risky = more.get("mode", "full_auto"), more.get("risky")
    pid, cid, run_id = go(client, project_dir, GONE_WORDS, mode=mode, risky=risky)
    wait_run(client, cid, run_id)
    gone = client.post(
        f"/api/conversations/{cid}/away", json={"task_ids": proposed_in(client, cid)}, headers=OWN
    )
    assert gone.status_code == 200, gone.text
    gate.wait_partial()
    found = night(client, pid)
    assert found["status"] == "running", found
    if by == "back":
        back = client.post(f"/api/away/{found['id']}/back", headers=OWN)
        assert back.status_code == 200, back.text
    else:
        later = client.post(
            f"/api/conversations/{cid}/messages", json={"content": "I'm here"}, headers=OWN
        )
        assert later.status_code in (200, 201), later.text
        wait_run(client, cid, later.json()["run"]["id"])
    assert night(client, pid)["status"] == "ended"
    gate.release()
    return client, judge, executor, pid, found["jobs"][0]["conversation_id"]


def row_of(client, job_cid, line):
    """The job's command of `line`, once it is on record and no longer only approved."""
    return until(
        lambda: next(
            (
                one
                for one in commands_in(client, job_cid)
                if one["command"] == line and one["status"] != "approved"
            ),
            None,
        )
    )


def asked_about(judge, line):
    return [one for one in asked_of(judge) if f'"command": "{line}"' in one]


@pytest.mark.parametrize("by", ["back", "message"])
def test_a_jobs_line_after_the_night_is_judged_and_its_risky_is_the_users_card(
    judging, wait_run, project_dir, gate, by
):
    client, judge, executor, pid, job_cid = back_mid_job(
        judging, wait_run, project_dir, gate, [said("risky", RUNS_IT)] * 6, by=by
    )
    row = row_of(client, job_cid, GEN)
    assert (row["status"], (row["judged"] or {}).get("verdict")) == ("proposed", "risky"), row
    assert row["judged"]["why"] == RUNS_IT and row["danger"] == f"KOLONİ's judge: {RUNS_IT}"
    (prompt,) = asked_about(judge, GEN)
    assert "print(1)" in prompt  # (the program the agent wrote, shown to it)
    assert parked_rows(client) == [] and executor.started == []  # (a live card: not parked)
    assert client.post(f"/api/commands/{row['id']}/reject", headers=OWN).status_code == 200
    until(lambda: night(client, pid)["jobs"][0]["state"] == "done")
    assert executor.started == [] and len(asked_about(judge, GEN)) == 1


def test_a_jobs_risky_after_the_night_is_never_refused(judging, wait_run, project_dir, gate):
    # (Refuse and go on is for a turn the user watches: a job's risky is the user's card)
    client, judge, executor, pid, job_cid = back_mid_job(
        judging, wait_run, project_dir, gate, [said("risky", RUNS_IT)] * 6, risky="refuse"
    )
    assert client.get("/api/settings").json()["judge_risky"] == "refuse"
    row = row_of(client, job_cid, GEN)
    assert (row["status"], (row["judged"] or {}).get("verdict")) == ("proposed", "risky"), row
    assert parked_rows(client) == [] and executor.started == []
    assert client.post(f"/api/commands/{row['id']}/reject", headers=OWN).status_code == 200
    until(lambda: night(client, pid)["jobs"][0]["state"] == "done")
    told = call_result(client, job_cid, "k1")
    assert risk_judge.REFUSED not in told and not told.startswith(parked.said(GEN, ".")), told
    assert executor.started == [] and len(asked_about(judge, GEN)) == 1


def test_a_jobs_line_after_the_night_runs_on_the_judges_fine(judging, wait_run, project_dir, gate):
    client, judge, executor, pid, job_cid = back_mid_job(
        judging, wait_run, project_dir, gate, [said("fine", RUNS_IT)] * 6, [Script([])]
    )
    until(lambda: night(client, pid)["jobs"][0]["state"] == "done")
    ((line, cwd),) = executor.started
    assert line == GEN and os.path.realpath(cwd) != os.path.realpath(project_dir)
    (row,) = [one for one in commands_in(client, job_cid) if one["command"] == GEN]
    assert row["status"] == "exited" and (row["judged"] or {}).get("verdict") == "fine", row
    assert len(asked_about(judge, GEN)) == 1 and parked_rows(client) == []


def test_a_jobs_line_after_the_night_at_ask_is_its_levels_card_unjudged(
    judging, wait_run, project_dir, gate
):
    client, judge, executor, pid, job_cid = back_mid_job(
        judging, wait_run, project_dir, gate, [said("fine")] * 6, mode="ask"
    )
    row = row_of(client, job_cid, GEN)
    assert (row["status"], row["judged"]) == ("proposed", None), row
    assert asked_about(judge, GEN) == [] and executor.started == []
    assert client.post(f"/api/commands/{row['id']}/reject", headers=OWN).status_code == 200
    until(lambda: night(client, pid)["jobs"][0]["state"] == "done")
    assert asked_about(judge, GEN) == []


def test_a_jobs_plain_delete_after_the_night_keeps_the_lists_card_unjudged(
    judging, wait_run, project_dir, gate
):
    # (the judge decides a job's delete in its copy only while its night runs, or in its going-on
    # turn: after the night the list's card stays, now the user's)
    client, judge, executor, pid, job_cid = back_mid_job(
        judging, wait_run, project_dir, gate, [said("fine")] * 6, line="rm -rf docs"
    )
    row = row_of(client, job_cid, "rm -rf docs")
    assert (row["status"], row["judged"]) == ("proposed", None), row
    assert row["danger"] == "Deletes files or disks." and parked_rows(client) == []
    assert asked_of(judge) == [] and executor.started == []
    assert client.post(f"/api/commands/{row['id']}/reject", headers=OWN).status_code == 200
    until(lambda: night(client, pid)["jobs"][0]["state"] == "done")
    assert asked_of(judge) == []


def test_a_jobs_line_after_the_night_with_the_judge_off_runs_unjudged(
    judging, wait_run, project_dir, gate
):
    client, judge, executor, pid, _job_cid = back_mid_job(
        judging, wait_run, project_dir, gate, [said("risky")] * 6, [Script([])], off=True
    )
    until(lambda: night(client, pid)["jobs"][0]["state"] == "done")
    assert [line for line, _cwd in executor.started] == [GEN] and asked_of(judge) == []
