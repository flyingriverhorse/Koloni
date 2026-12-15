"""try_changes_together (0.1.11): before the user's Take in, the Orchestrator tries whether the work
two or more of its agents left waiting also works together - their changes brought, in the order
given, into a temporary copy of the project, file by file as Take in brings them, and the project's
own test commands run there. The project and the agents' copies stay as they were, the temporary
copy goes in every case, and a clash is named, never resolved."""

import asyncio
import json
import sys
import time
from pathlib import Path

import pytest
from sqlalchemy import select

from app.agent import take_in_gates, together
from app.agent.check_runs_mixin import YOU_STOPPED
from app.agent.merge import _as_branch
from app.agent.together import NO_RUN, WHERE
from app.agent.together_mixin import AGENTS, NOT_HERE, NOTHING, UNKNOWN
from app.checked import failures, ledger, proof
from app.db.models import Agent, Project
from app.llm.model_client import StepResult, ToolCallRequest, provider_call_id
from app.teams import handoff
from app.toolbox.tools_at_work import NOT_OPEN
from app.workspace import copies
from tests.conftest import Gate, scaled
from tests.fakes import Script, ScriptedExecutor
from tests.test_background_spawn import bg
from tests.test_chat_flow import text
from tests.test_claim_scenarios import git_project, two, write
from tests.test_copy_scenarios import copies_left
from tests.test_dal_takim import repo  # noqa: F401  (a fixture)
from tests.test_git_view import run as git
from tests.test_parallel import until
from tests.test_proof_end_scenarios import asked, begin
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import needs_git

ORIGIN = "http://127.0.0.1:8790"
TOOL = "try_changes_together"
COMMAND = f"{sys.executable} check.py"
BASE = "a = 1\nb = 2\nc = 3\nd = 4\ne = 5\n"
PASSED = Script(["===== 1 passed in 0.01s =====\n"])


@pytest.fixture(autouse=True)
def take_in_on(monkeypatch):
    monkeypatch.setattr(take_in_gates, "ON", True)


@pytest.fixture
def project_dir(project_dir, monkeypatch):
    """K3a, as the app runs: the project a git repository of one commit - each Coder the
    Orchestrator opens works on a branch of its own, in a worktree, and its work waits on its card
    for a take_in or the user's Merge: the work try_changes_together brings."""
    return git_project(project_dir, monkeypatch)


def check(wanted=None):
    """The project's own test command, the user's: it fails where a.txt and b.txt are both there,
    and where shared.py is there and not `wanted` - each agent's work alone passes it."""
    return (
        "import os, sys\n"
        "both = os.path.exists('a.txt') and os.path.exists('b.txt')\n"
        f"wanted = {wanted!r}\n"
        "here = os.path.exists('shared.py')\n"
        "shared = open('shared.py', encoding='utf-8').read() if here else None\n"
        "bad = both or (shared is not None and wanted is not None and shared != wanted)\n"
        "print('FAILED test_together.py::test_both - a and b do not go together' if bad else 'ok')\n"
        "print('===== 1 failed in 0.01s =====' if bad else '===== 1 passed in 0.01s =====')\n"
        "sys.exit(1 if bad else 0)\n"
    )


def tried(names=("Coder", "Coder 2"), id="t1"):
    return call(TOOL, {"agents": list(names)}, id)


def stops(*calls):
    """An agent's steps up to its role's limit (two): it stops with its work kept for Take in."""
    return [step(one) for one in calls] + [step(call("list_dir", {}, "l"))] * (2 - len(calls))


def kept_two(
    make_client,
    project_dir,
    coder,
    coder2,
    lead_after,
    executor=None,
    parts=None,
    mode="full_auto",
    lead_first=None,
    wanted=None,
    others=None,
    saved=None,
    ci=None,
    **settings,
):
    """Two Coders opened at once that each stop at their role's limit of two steps, their work
    kept for the user's Take in; then the Lead's `lead_after`. The project has `check.py` and the
    user's test command for its root (`parts`) - and `ci`, its CI lines, where given."""
    (project_dir / "check.py").write_text(check(wanted), encoding="utf-8")
    if (project_dir / ".git").exists() and git(project_dir, "status", "--porcelain", "check.py"):
        git(project_dir, "add", "check.py")  # (the project's own, committed: no work of the user's)
        git(project_dir, "commit", "-qm", "the check")
    client, model = make_client(
        {
            "Lead": [lead_first or two(), *lead_after],
            "Coder": coder,
            "Coder 2": coder2,
            **(others or {}),
        },
        executor=executor,
    )
    client.headers["Origin"] = ORIGIN
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    for path, command in ({"./": COMMAND} if parts is None else parts).items():
        put = client.put(f"/api/projects/{pid}/map/test", json={"path": path, "command": command})
        assert put.status_code == 200, put.text
    if saved or ci:  # (test commands KOLONİ saved, by folder; the CI's)
        with client.app.state.session_factory() as session:
            session.get_one(Project, pid).tests_found = saved or {}
            session.get_one(Project, pid).ci_commands = ci
            session.commit()
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    settings = {
        "permission_mode": mode,
        "spawn_approval": "never",
        "spawn_max_parallel": 2,
        **settings,
    }
    assert client.patch(f"/api/conversations/{cid}", json=settings).status_code == 200
    run = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}).json()["run"]
    return client, model, cid, run["id"]


def answers(snap):
    return [(one["status"], one["result"]) for one in snap["tool_calls"] if one["name"] == TOOL]


def offered(model, name="Lead"):
    """Whether each step of the agent `name` was offered the tool."""
    return [
        TOOL in [one["function"]["name"] for one in tools or []]
        for messages, tools in zip(model.calls, model.tool_args, strict=True)
        if f"Your name here is {name}." in str(messages[0]["content"])
        or (name == "Lead" and "Your name here is " not in str(messages[0]["content"]))
    ]


def temporary(settings_env):
    return [one for one in copies_left(settings_env) if one.name.startswith("together-")]


def kept(snap):
    held = [m for m in snap["merges"] if m["status"] == "kept"]
    assert all(m["branch"] for m in held), held  # (K3a: each agent's on a branch of its own)
    return sorted(f["path"] for m in held for f in m["files"])


def started(executor, seconds=10):
    """The folder the scripted executor's first command runs in, once it has started."""
    deadline = time.monotonic() + scaled(seconds)
    while not executor.started:
        assert time.monotonic() < deadline, "the test command never started"
        time.sleep(0.02)
    return executor.started[0][1]


# --- green, red, conflict ---------------------------------------------------------------------


def test_two_agents_changed_different_files_green_and_nothing_else_changes(
    make_client, wait_run, project_dir, settings_env
):
    client, model, cid, run_id = kept_two(
        make_client,
        project_dir,
        stops(write("a.py", "A = 1\n")),
        stops(write("b.py", "B = 2\n")),
        [step(tried()), text("both go together")],
    )
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    ((status, said),) = answers(snap)
    assert status == "succeeded" and said.startswith("TOGETHER: green\n"), said
    assert WHERE in said
    assert "Coder: 1 file of its work brought in" in said
    assert "Coder 2: 1 file of its work brought in" in said
    assert f"Tests passed: {COMMAND} - 1 passed in 0.01s" in said
    # Not offered before two agents' work waited; offered once it did.
    assert offered(model)[:2] == [False, True]
    # The project as it was; each agent's work still kept for its Take in; the copy gone.
    assert not (project_dir / "a.py").exists() and not (project_dir / "b.py").exists()
    assert kept(snap) == ["a.py", "b.py"]
    # (each on its branch's worktree, its work on its kept branch card)
    assert [a["copy"]["state"] for a in snap["agents"] if a["depth"] == 1] == ["own", "own"]
    assert all(m["branch"] for m in snap["merges"]), snap["merges"]
    assert temporary(settings_env) == []
    taken = next(m for m in snap["merges"] if m["files"][0]["path"] == "a.py")
    assert client.post(f"/api/merges/{taken['id']}/approve").status_code == 200
    assert (project_dir / "a.py").read_text(encoding="utf-8") == "A = 1\n"


@needs_git
def test_in_a_repository_the_copy_is_made_outside_it_and_git_sees_nothing(
    make_client,
    wait_run,
    repo,  # noqa: F811
    settings_env,
):
    (repo / "check.py").write_text(check(), encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "the check")
    before = git(repo, "status", "--porcelain")
    client, _model, cid, run_id = kept_two(
        make_client,
        repo,
        stops(write("a.py", "A = 1\n")),
        stops(write("b.py", "B = 2\n")),
        [step(tried()), text("both go together")],
    )
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    ((_status, said),) = answers(snap)
    assert said.startswith("TOGETHER: green\n"), said
    assert git(repo, "status", "--porcelain") == before
    assert not any("together-" in str(one) for one in repo.rglob("*"))
    assert (repo / ".venv" / "marker").read_text() == "the project's own"  # (linked, not removed)
    assert temporary(settings_env) == [] and kept(snap) == ["a.py", "b.py"]


def test_a_file_holding_a_secret_of_the_turn_is_not_brought_and_none_left_is_said(
    tmp_path, project_dir
):
    """As Take in refuses it: a file holding a secret given in the turn is not brought - and an
    agent none of whose work went in is named, its pass not complete (`unbrought`)."""
    runtime = tmp_path / "runtime"
    agent = copies.make(project_dir, runtime, "agent")
    agent.secrets = lambda: ["s3cret-given-on-a-card"]
    (agent.root / "conf.txt").write_text("key = s3cret-given-on-a-card\n", encoding="utf-8")
    temporary_copy = copies.make(project_dir, runtime, "together-x")
    got = together.bring(temporary_copy, agent, "Coder", {})
    assert got == together.Brought(0, ["conf.txt"], [])
    assert not (temporary_copy.root / "conf.txt").exists()
    assert together.unbrought([("Coder", got)]) == ["Coder"]
    said = together.answer("not complete", [("Coder", got)], [], note="why")
    assert "Coder: not brought, as Take in would not take them in: conf.txt" in said
    assert "s3cret" not in said


def same_file(make_client, project_dir, first, second, lead_after, **more):
    """Both Coders change shared.py: Coder 2 reads it and writes its own once the Coder's work is
    kept (KOLONİ holds a file one agent changes from another until then)."""
    (project_dir / "shared.py").write_text(BASE, encoding="utf-8")
    git(project_dir, "add", "shared.py")  # (the project's own: kept_two commits it with its check)
    gate = Gate()
    made = kept_two(
        make_client,
        project_dir,
        stops(write("shared.py", first)),
        [
            gate.step(step(call("read_file", {"path": "shared.py"}, "r"))),
            step(write("shared.py", second)),
        ],
        lead_after,
        **more,
    )
    until(made[0], made[2], lambda s: kept(s) == ["shared.py"], timeout=10)
    gate.release()
    return made


def test_different_lines_of_one_file_are_merged_and_tried_so(
    make_client, wait_run, project_dir, settings_env
):
    first, second = BASE.replace("a = 1", "a = 10"), BASE.replace("e = 5", "e = 50")
    client, _model, cid, run_id = same_file(
        make_client,
        project_dir,
        first,
        second,
        [step(tried()), text("merged")],
        # (the check passes only on the two together: each alone fails it)
        wanted=first.replace("e = 5", "e = 50"),
    )
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    ((_status, said),) = answers(snap)
    assert said.startswith("TOGETHER: green\n"), said
    assert "Coder: 1 file" in said and "Coder 2: 1 file" in said
    assert (project_dir / "shared.py").read_text(encoding="utf-8") == BASE
    assert kept(snap) == ["shared.py", "shared.py"] and temporary(settings_env) == []


def test_the_same_lines_are_a_conflict_named_and_no_test_runs(
    make_client, wait_run, project_dir, settings_env
):
    executor = ScriptedExecutor([])  # (any command started fails the test: none may be)
    client, _model, cid, run_id = same_file(
        make_client,
        project_dir,
        BASE.replace("a = 1", "a = 10"),
        BASE.replace("a = 1", "a = 20"),
        [step(tried()), text("they clash")],
        executor=executor,
    )
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    ((status, said),) = answers(snap)
    assert status == "succeeded" and said.startswith("TOGETHER: conflict\n"), said
    assert "Conflict in shared.py: Coder and Coder 2 - the same lines changed" in said
    assert NO_RUN in said and executor.started == []
    assert (project_dir / "shared.py").read_text(encoding="utf-8") == BASE
    assert kept(snap) == ["shared.py", "shared.py"] and temporary(settings_env) == []


def test_the_order_given_is_the_order_brought_in(make_client, wait_run, project_dir):
    """A clash is named in the order the work was brought in: the later agent last."""
    client, _model, cid, run_id = same_file(
        make_client,
        project_dir,
        BASE.replace("a = 1", "a = 10"),
        BASE.replace("a = 1", "a = 20"),
        [step(tried(("Coder 2", "Coder"))), text("they clash")],
        executor=ScriptedExecutor([]),
    )
    snap = wait_run(client, cid, run_id)
    ((_status, said),) = answers(snap)
    assert "Conflict in shared.py: Coder 2 and Coder - the same lines changed" in said, said


def test_together_the_tests_fail_red_with_the_end_of_their_output(
    make_client, wait_run, project_dir, settings_env
):
    client, _model, cid, run_id = kept_two(
        make_client,
        project_dir,
        stops(write("a.txt", "A")),
        stops(write("b.txt", "B")),
        [step(tried()), text("they do not go together")],
    )
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    ((_status, said),) = answers(snap)
    assert said.startswith("TOGETHER: red\n"), said
    assert f"Tests failed: {COMMAND}" in said
    # (as the end gate sends a failure back: what KOLONİ read of it, fenced, then the output's end)
    read, tail = said.split("The end of the failing output follows")
    assert failures.READ in read
    assert "test_together.py::test_both" in read.split(failures.READ)[1]
    assert "a and b do not go together" in tail
    assert temporary(settings_env) == [] and kept(snap) == ["a.txt", "b.txt"]
    # The run was aside: no record of the turn's work takes it - its last tests, a failed test
    # of the Orchestrator's, a run of an agent's that ran tests.
    lead = next(a["id"] for a in snap["agents"] if a["depth"] == 0)
    with client.app.state.session_factory() as session:
        assert "last tests" not in (ledger.of_turn(session, run_id) or "")
        assert ledger.failed_tests(session, lead) is None
        assert not ledger.ran_check(session, lead)
        (call,) = [c for c in snap["tool_calls"] if c["name"] == "run_command"]
        assert call["provider_call_id"].startswith(ledger.ASIDE_CALL)
    assert ledger.ASIDE_CALL.startswith(proof.PROOF_CALL)  # (KOLONİ's own: out of every history)


def test_the_ci_lines_the_user_approved_are_what_is_tried_together(
    make_client, wait_run, project_dir
):
    # (slice 3b: try_changes_together ran the user's map command, never the CI's - which the end
    # check runs alone where approved; both read the one list now, `proof.test_runs`)
    from app.checked import ci_commands

    (project_dir / ".github" / "workflows").mkdir(parents=True)
    (project_dir / ".github" / "workflows" / "ci.yml").write_text("on: push\n", encoding="utf-8")
    line = {"command": "python -m pytest -q", "cwd": "."}
    approved = {"hash": ci_commands.fingerprint(project_dir), "commands": [line]}
    executor = ScriptedExecutor([PASSED, PASSED])
    client, _model, cid, run_id = kept_two(
        make_client,
        project_dir,
        stops(write("a.txt", "A")),
        stops(write("b.txt", "B")),
        [step(tried()), text("both go together")],
        executor=executor,
        ci={"approved": approved},
    )
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    ((_status, said),) = answers(snap)
    assert said.startswith("TOGETHER: green\n") and "Tests passed: python -m pytest -q" in said, (
        said
    )
    (command, folder), *_end = executor.started
    assert command == "python -m pytest -q" and "together-" in folder, executor.started


# --- refused, not offered -----------------------------------------------------------------------


def test_refused_with_why(make_client, wait_run, project_dir):
    client, model, cid, run_id = kept_two(
        make_client,
        project_dir,
        stops(write("a.txt", "A")),
        [step(write("b.txt", "B")), step(tried(("Coder", "Coder 2"), "sub"))],
        [
            step(call("spawn_agent", {"role": "Tester", "task": "look"}, "s3")),
            step(
                tried(("Coder",), "one"),
                tried(("Coder", "Nobody"), "unknown"),
                tried(("Coder", "Tester"), "nothing"),
                tried(("Coder", "Coder"), "twice"),
            ),
            text("done"),
        ],
        executor=ScriptedExecutor([]),
        others={"Tester": [text("nothing to change")]},
    )
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    said = {
        one["provider_call_id"]: (one["status"], one["result"])
        for one in snap["tool_calls"]
        if one["name"] == TOOL
    }
    assert said["one"][0] == said["twice"][0] == "failed"
    assert AGENTS in said["one"][1] and AGENTS in said["twice"][1]
    assert said["unknown"][0] == "failed"
    assert UNKNOWN.format(name='"Nobody"') in said["unknown"][1]
    assert said["nothing"][0] == "failed" and NOTHING.format(name="Tester") in said["nothing"][1]
    # A sub-agent is never offered it, and is refused it.
    assert said["sub"][0] == "failed" and NOT_OPEN in said["sub"][1]
    assert not any(offered(model, "Coder 2"))


def test_not_offered_with_one_agents_work_waiting(make_client, wait_run, project_dir):
    client, model, cid, run_id = kept_two(
        make_client,
        project_dir,
        stops(write("a.txt", "A")),
        stops(call("list_dir", {}, "m")),  # (changed nothing)
        [step(tried()), text("done")],
        executor=ScriptedExecutor([]),
    )
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert kept(snap) == ["a.txt"] and not any(offered(model))
    ((status, said),) = answers(snap)
    assert status == "failed" and NOT_HERE in said


def test_not_offered_where_the_project_has_no_test_command_of_its_own(
    make_client, wait_run, project_dir
):
    client, model, cid, run_id = kept_two(
        make_client,
        project_dir,
        stops(write("a.txt", "A")),
        stops(write("b.txt", "B")),
        [text("done")],
        parts={},
        executor=ScriptedExecutor([]),
    )
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert kept(snap) == ["a.txt", "b.txt"] and not any(offered(model))


# --- the temporary copy goes in every case ---------------------------------------------------------


def test_a_test_command_that_does_not_start_leaves_no_copy(
    make_client, wait_run, project_dir, settings_env
):
    client, _model, cid, run_id = kept_two(
        make_client,
        project_dir,
        stops(write("a.txt", "A")),
        stops(write("b.txt", "B")),
        [step(tried()), text("not complete")],
        executor=ScriptedExecutor([Script(start_error="no such program")]),
    )
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    ((_status, said),) = answers(snap)
    assert said.startswith("TOGETHER: not complete\n"), said
    assert temporary(settings_env) == [] and kept(snap) == ["a.txt", "b.txt"]


def test_stop_while_the_tests_run_removes_the_copy(
    make_client, wait_run, project_dir, settings_env
):
    held = Gate()
    executor = ScriptedExecutor([Script(["running\n"], hold=held)])
    client, _model, cid, run_id = kept_two(
        make_client,
        project_dir,
        stops(write("a.txt", "A")),
        stops(write("b.txt", "B")),
        [step(tried()), text("never")],
        executor=executor,
    )
    where = started(executor, 60)  # (each Coder's worktree first: git's own time)
    # (it runs where both agents' work is: the temporary copy)
    assert "together-" in where
    assert all((Path(where) / name).is_file() for name in ("a.txt", "b.txt"))
    assert client.post(f"/api/runs/{run_id}/cancel").status_code in (200, 202)
    snap = wait_run(client, cid, run_id)
    held.release()
    assert snap["runs"][0]["status"] == "cancelled"
    assert executor.killed and kept(snap) == ["a.txt", "b.txt"]
    deadline = time.monotonic() + scaled(10)  # (its removal may end after the turn's record)
    while temporary(settings_env):
        assert time.monotonic() < deadline, temporary(settings_env)
        time.sleep(0.02)


# --- cards that wait ----------------------------------------------------------------------------


def test_work_waiting_on_take_in_cards_is_tried_and_the_cards_still_wait(
    make_client, wait_run, project_dir, settings_env
):
    """Two agents opened in the background each end with their Take in card waiting - each wrote a
    file that steers agents (AGENTS.md, CLAUDE.md: at Auto-edit the card's), beside a program of
    its own, taken in by itself: the Orchestrator, at work meanwhile, tries the two together, and
    the cards wait on for the user. Below Full auto the user's own test command, run where agents
    wrote programs Python imports (`_planted`), waits on its card as any command of KOLONİ's would
    there (the command gate's). (An agent's note comes once its card is decided: the Orchestrator
    meets the two cards at work - here a step held open.)"""
    lead = Gate()
    client, model, cid, run_id = kept_two(
        make_client,
        project_dir,
        [step(write("a.py", "A = 1\n")), step(write("AGENTS.md", "A", "w2")), text("A done")],
        [step(write("b.py", "B = 2\n")), step(write("CLAUDE.md", "B", "w2")), text("B done")],
        [
            lead.step(step(call("list_dir", {}, "l"))),
            step(tried()),
            text("both go together"),
            text("one read"),  # (a step for each agent's note, once its card is decided)
            text("two read"),
        ],
        mode="auto_edit",
        lead_first=step(bg("Coder", "do A", "s1"), bg("Coder", "do B", "s2")),
    )
    # (0.1.14: each on a branch of its own, its work kept on its card for take_in)
    until(client, cid, lambda s: [m["status"] for m in s["merges"]] == ["kept"] * 2, timeout=60)
    lead.release()
    snap = until(client, cid, lambda s: [c["status"] for c in s["commands"]] == ["proposed"])
    (card,) = snap["commands"]
    assert client.post(f"/api/commands/{card['id']}/approve", json={}).status_code == 200
    snap = until(client, cid, lambda s: any(result for _s, result in answers(s)), timeout=20)
    ((status, said),) = answers(snap)
    assert status == "succeeded" and said.startswith("TOGETHER: green\n"), said
    # (offered at the step after both cards came - not before)
    assert offered(model)[:3] == [False, False, True]
    assert [m["status"] for m in snap["merges"]] == ["kept"] * 2
    assert all(m["branch"] for m in snap["merges"]), snap["merges"]
    assert not (project_dir / "AGENTS.md").exists() and temporary(settings_env) == []
    for merge in snap["merges"]:
        assert client.post(f"/api/merges/{merge['id']}/reject").status_code == 200
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"


@pytest.mark.parametrize("together", ["green", "red"])
def test_run_checks_after_a_together_run_runs_its_own_tests_in_the_project(
    make_client, wait_run, project_dir, together
):
    """run_checks never takes a together run for the work in the project: the Lead changed a file,
    two agents' work waits, they are tried together, then run_checks runs the tests again - in the
    project."""
    first = PASSED if together == "green" else Script(["FAILED t.py::t\n1 failed\n"], exit_code=1)
    executor = ScriptedExecutor([first, PASSED])
    client, _model, cid, run_id = kept_two(
        make_client,
        project_dir,
        stops(write("a.txt", "A")),
        stops(write("b.txt", "B")),
        [step(write("lead.py", "L = 1\n", "w9")), step(tried()), asked(), text("done")],
        executor=executor,
        lead_hands_code=False,
    )
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert len(executor.started) == 2, executor.started
    assert "together-" not in executor.started[1][1]


# --- branches, and Stop this check --------------------------------------------------------------


@needs_git
def test_a_kept_branch_copy_is_brought_file_by_file_merged_from_its_branch(
    repo,  # noqa: F811
    tmp_path,
):
    """A branch agent's copy kept for the user, loaded as its Take in loads it (`_as_branch`): its
    file merges line by line from what the branch was made of (git's), with another agent's."""
    (repo / "a.txt").write_text("one\ntwo\nthree\n")
    git(repo, "commit", "-qam", "three")
    runtime = tmp_path / "runtime"
    branch = copies.make_branch(repo, runtime, "agent1", "Login form")
    (branch.root / "a.txt").write_text("one\ntwo\nthree-branch\n")
    record = {"branch": branch.branch, "start": branch.start, "snapshot": branch.snapshot_sha}
    plain = copies.make(repo, runtime, "agent2")
    (plain.root / "a.txt").write_text("ONE-plain\ntwo\nthree\n")
    kept_copy = _as_branch(copies.kept(repo, runtime, branch.name), record)
    temporary_copy = copies.make(repo, runtime, "together-y")
    touched: dict = {}
    first = together.bring(temporary_copy, plain, "Coder 2", touched)
    second = together.bring(temporary_copy, kept_copy, "Coder", touched)
    assert (first.files, second.files, second.clashes) == (1, 1, []), (first, second)
    together_now = (temporary_copy.root / "a.txt").read_bytes().replace(b"\r\n", b"\n")
    assert together_now == b"ONE-plain\ntwo\nthree-branch\n"


def test_stop_this_check_starts_no_further_command_of_the_tool(
    make_client, wait_run, project_dir, settings_env
):
    """The user's Stop this check stops the run going - and no further test command of the project
    starts in that call: the answer says it was not run."""
    held = Gate()
    (project_dir / "core").mkdir()
    (project_dir / "core" / "c.py").write_text("C = 1\n")
    executor = ScriptedExecutor([Script(["running\n"], hold=held)])
    client, _model, cid, run_id = kept_two(
        make_client,
        project_dir,
        stops(write("a.txt", "A")),
        stops(write("b.txt", "B")),
        [step(tried()), text("stopped")],
        executor=executor,
        saved={"core": {"command": "python core_check.py"}},
    )
    started(executor, 60)  # (each Coder's worktree first: git's own time)
    assert client.post(f"/api/runs/{run_id}/check/stop").status_code == 200
    snap = wait_run(client, cid, run_id)
    held.release()
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    ((_status, said),) = answers(snap)
    assert said.startswith("TOGETHER: not complete\n"), said
    assert len(executor.started) == 1, executor.started  # (the saved one never started)
    assert proof.NOT_RUN.format(why=YOU_STOPPED) in said and temporary(settings_env) == []


# --- runs aside on record (the review's findings) ------------------------------------------------

PYTEST = "python -m pytest -q"
FAILING = Script(
    ["FAILED tests/test_a.py::test_both - assert 1 == 2\n=== 1 failed, 3 passed in 0.1s ===\n"],
    exit_code=1,
)
PASSING = Script(["....\n===== 4 passed in 0.1s =====\n"])


def test_a_red_run_aside_is_on_no_record_of_the_turns_work(make_client, wait_run, project_dir):
    """A test runner's line, failing aside: no last tests of the turn, no failed test of the
    Orchestrator's, no check it ran, no last command in a later turn's hand-off."""
    client, _model, cid, run_id = kept_two(
        make_client,
        project_dir,
        stops(write("a.txt", "A")),
        stops(write("b.txt", "B")),
        [step(tried()), text("they do not go together")],
        parts={"./": PYTEST},
        executor=ScriptedExecutor([FAILING]),
    )
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    ((_status, said),) = answers(snap)
    assert said.startswith("TOGETHER: red\n"), said
    lead_id = next(a["id"] for a in snap["agents"] if a["depth"] == 0)
    with client.app.state.session_factory() as session:
        assert "last tests" not in (ledger.of_turn(session, run_id) or "")
        assert ledger.failed_tests(session, lead_id) is None
        assert not ledger.ran_check(session, lead_id)
        lead = session.get_one(Agent, lead_id)
        assert "last command" not in handoff.block(session, str(project_dir), lead, "go")


def test_run_checks_takes_the_orchestrators_own_run_not_one_aside_after_it(
    make_client, wait_run, project_dir
):
    """The Orchestrator ran the tests on its change and they passed; a together run of them failed
    after, aside. run_checks takes the Orchestrator's run (`proof.fresh`): the run aside neither
    stands for the work nor makes it run again (`_rewritten_after`)."""
    executor = ScriptedExecutor([PASSING, FAILING, PASSING])
    client, _model, cid, run_id = kept_two(
        make_client,
        project_dir,
        stops(write("a.txt", "A")),
        stops(write("b.txt", "B")),
        [
            step(write("lead.py", "L = 1\n", "w9")),
            step(call("run_command", {"command": PYTEST}, "r9")),
            step(tried()),
            asked(),
            text("done"),
        ],
        parts={"./": PYTEST},
        executor=executor,
        lead_hands_code=False,
    )
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    ((_status, said),) = answers(snap)
    assert said.startswith("TOGETHER: red\n"), said
    assert len(executor.started) == 2, executor.started  # (no run again for run_checks)
    rows = [r["text"] for m in snap["messages"] if m["role"] == "checked" for r in m["checked"]]
    assert any(one.startswith(f"Tests passed: {PYTEST}") for one in rows), rows


@pytest.mark.parametrize(
    "given", ["koloni-proof-aside-1", "KOLONI_proof_aside_x", "cli-x", "Koloni", "cli"]
)
def test_a_models_call_id_never_reads_as_one_of_kolonis_own(given):
    """SQL's LIKE reads `_` as any character and ASCII case alike: an id a model gives that starts
    as KOLONİ's own calls' (`koloni_proof_aside_`, `cli_`) with any character there is renamed."""
    assert provider_call_id(given).startswith("call_")
    assert provider_call_id("toolu_01Ab") == "toolu_01Ab"
    assert "ESCAPE" in str(ledger.calls_named(ledger.ASIDE_CALL))


def test_a_write_under_a_call_id_like_an_aside_one_is_still_a_change(
    make_client, wait_run, project_dir
):
    """The Orchestrator's tests passed, then a command of its - under an id a model gave that reads
    like one of KOLONİ's own made aside - rewrote a file: run_checks runs the tests again, never
    "Tests passed" on the run before it."""
    write_a = "python -c \"open('a.py', 'w').write('y = 2')\""
    executor = ScriptedExecutor([PASSING, Script([""]), PASSING])
    client, _model = make_client(
        [
            step(write("a.py", "x = 1\n")),
            step(call("run_command", {"command": PYTEST}, "r1")),
            step(call("run_command", {"command": write_a}, "koloni-proof-aside-1")),
            asked(),
            text("done"),
        ],
        executor=executor,
    )
    cid, run_id = begin(client, project_dir, parts={"./": PYTEST})
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    (wrote,) = [c for c in snap["tool_calls"] if write_a in json.loads(c["arguments"]).values()]
    assert wrote["provider_call_id"].startswith("call_")
    assert [line for line, _cwd in executor.started] == [PYTEST, write_a, PYTEST]


def test_stopping_a_together_run_leaves_run_checks_its_tests(make_client, wait_run, project_dir):
    """run_checks ran earlier in the turn; a together run is then stopped by the user: its Stop is
    that run's alone - run_checks' own row stays."""
    held = Gate()
    executor = ScriptedExecutor([PASSING, Script(["running\n"], hold=held), PASSING])
    client, _model, cid, run_id = kept_two(
        make_client,
        project_dir,
        stops(write("a.txt", "A")),
        stops(write("b.txt", "B")),
        [
            step(write("lead.py", "L = 1\n", "w9")),
            StepResult("", [ToolCallRequest("k1", "run_checks", "{}")], 1, 1),
            step(tried()),
            text("done"),
        ],
        parts={"./": PYTEST},
        executor=executor,
        lead_hands_code=False,
    )
    deadline = time.monotonic() + scaled(60)  # (each Coder's worktree first: git's own time)
    while len(executor.started) < 2:
        assert time.monotonic() < deadline, executor.started
        time.sleep(0.02)
    assert client.post(f"/api/runs/{run_id}/check/stop").status_code == 200
    snap = wait_run(client, cid, run_id)
    held.release()
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    rows = [r["text"] for m in snap["messages"] if m["role"] == "checked" for r in m["checked"]]
    assert any(one.startswith(f"Tests passed: {PYTEST}") for one in rows), rows
    assert not any(proof.NOT_RUN.format(why=YOU_STOPPED) in one for one in rows), rows


def test_one_agent_named_by_its_name_and_its_id_is_named_twice(make_client, wait_run, project_dir):
    holder: dict = {}

    async def both_ways(_on_delta):
        while "client" not in holder:
            await asyncio.sleep(0.01)
        with holder["client"].app.state.session_factory() as session:
            coder = session.scalar(select(Agent.id).where(Agent.name == "Coder"))
        return step(tried(("Coder", coder), "twice"))

    client, _model, cid, run_id = kept_two(
        make_client,
        project_dir,
        stops(write("a.txt", "A")),
        stops(write("b.txt", "B")),
        [both_ways, text("done")],
        executor=ScriptedExecutor([]),
    )
    holder["client"] = client
    snap = wait_run(client, cid, run_id)
    ((status, said),) = answers(snap)
    assert status == "failed" and AGENTS in said, said
