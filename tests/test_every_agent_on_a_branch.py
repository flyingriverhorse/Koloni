"""Every agent the Orchestrator opens works on a git branch of its own (step 6, S2): in a plain chat
answer, unasked, `koloni/<role>-<6 of its id>`; where git holds none for it (no repository, HEAD
on no branch, no commit yet) it works in the project itself, as the owner's own Claude Code session
does in such a folder, and the Orchestrator is told the fact - never a plain copy. A candidate's, a recipe's, a job's and a To-do turn's agents keep the copy of
their kind (unchanged here)."""

import re
import subprocess

import pytest

from app.agent.take_in_mixin import NO_PLACE_TOLD
from app.db.models import Agent, Merge, Message
from tests.test_chat_flow import text
from tests.test_first_commit import hostile  # noqa: F401
from tests.test_outlive_scenarios import until_true
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import git, needs_git, ready, start
from tests.test_take_in_tool import edit, model_of

pytestmark = needs_git


CODER = [step(edit("two", "TWO-agent")), text("Done: changed lines.txt.")]
LEAD = [step(call("spawn_agent", {"role": "Coder", "task": "do it"}, "s")), text("done")]


def coder_of(client, cid):
    with client.app.state.session_factory() as session:
        return session.query(Agent).filter(Agent.role_name == "Coder").one()


def waiting_card(client, run_id):
    """The Coder's card, once it waits (its work committed on its branch)."""

    def card():
        with client.app.state.session_factory() as session:
            return session.query(Merge).filter(Merge.run_id == run_id).all()

    until_true(lambda: any(one.status == "interrupted" and one.branch for one in card()), 20)
    (merge,) = [one for one in card() if one.status == "interrupted"]
    return merge


def test_a_coder_gets_a_branch_unasked(make_client, wait_run, project_dir):
    ready(project_dir)
    client, _pid, cid, run_id = start(make_client, project_dir, CODER, lead=LEAD)
    wait_run(client, cid, run_id, 30)
    merge = waiting_card(client, run_id)
    coder = coder_of(client, cid)
    branch = f"koloni/coder-{coder.id[:6]}"
    assert merge.branch["name"] == branch and not merge.branch["dirty"], merge.branch
    assert branch in git(project_dir, "branch", "--list", branch)
    assert "two" in (project_dir / "lines.txt").read_text()  # (nothing in the project yet)


@pytest.mark.parametrize("written", ["full", "relative"])
def test_a_coder_on_a_branch_is_handed_the_plans_full_path_and_reads_it(
    make_client, wait_run, project_dir, written
):
    # (the plan is not committed: its branch does not hold it)
    ready(project_dir)
    plan = project_dir / ".koloni" / "plans" / "2026-12-23-a.md"
    plan.parent.mkdir(parents=True)
    plan.write_text("1. Change two.\n", encoding="utf-8")
    named = plan if written == "full" else plan.relative_to(project_dir)
    task = f"Do step 1 of {named} in {project_dir / 'lines.txt'}"
    lead = [step(call("spawn_agent", {"role": "Coder", "task": task}, "s")), text("done")]
    coder = [step(edit("two", "TWO-agent")), step(call("read_file", {"path": str(plan)}, "r"))]
    client, _pid, cid, run_id = start(make_client, project_dir, [*coder, text("Done.")], lead=lead)
    snap = wait_run(client, cid, run_id, 30)
    waiting_card(client, run_id)
    assert coder_of(client, cid).task == f"Do step 1 of {plan} in lines.txt"
    (read,) = [t for t in snap["tool_calls"] if t["name"] == "read_file"]
    assert read["status"] == "succeeded" and "Change two." in read["result"], read


def test_a_plan_written_after_the_coder_was_opened_is_named_in_full_in_a_message(
    make_client, wait_run, project_dir
):
    # (G168, live: the message said the relative path, and the Coder worked without the design)
    ready(project_dir)
    named = ".koloni/specs/2026-12-23-a.md"
    spec = (project_dir / named).as_posix()
    lead = [
        *LEAD[:1],
        step(call("write_file", {"path": named, "content": "Change two.\n"}, "w")),
        step(call("message_agent", {"to": "Coder", "message": f"The design is {named}."}, "m")),
        text("done"),
    ]
    coder = [*CODER, step(call("read_file", {"path": spec}, "r")), text("Read it.")]
    client, _pid, cid, run_id = start(make_client, project_dir, coder, lead=lead)
    snap = wait_run(client, cid, run_id, 30)
    waiting_card(client, run_id)
    with client.app.state.session_factory() as session:
        sent = session.query(Message).filter(Message.content.contains("The design is ")).all()
    assert [f"The design is {spec}." in one.content for one in sent] == [True], sent
    (read,) = [t for t in snap["tool_calls"] if t["name"] == "read_file"]
    assert read["status"] == "succeeded" and "Change two." in read["result"], read


def in_the_project(client, cid, run_id, project_dir, wait_run, why):
    """The Coder wrote in the project itself, nothing waits on a card, and its opener heard why."""
    snap = wait_run(client, cid, run_id, 30)
    (edited,) = [t for t in snap["tool_calls"] if t["name"] == "edit_file"]
    assert edited["status"] == "succeeded", edited
    assert "TWO-agent" in (project_dir / "lines.txt").read_text()
    (spawned,) = [t for t in snap["tool_calls"] if t["name"] == "spawn_agent"]
    head = NO_PLACE_TOLD.split("{why}")[0]
    assert head in spawned["result"] and why in spawned["result"], spawned["result"]
    assert "works in the project itself" in spawned["result"]
    with client.app.state.session_factory() as session:
        assert session.query(Merge).filter(Merge.run_id == run_id).count() == 0
        assert coder_of(client, cid).copy["state"] == "no_branch"


def test_a_project_with_no_repository_its_coder_writes_in_it_and_the_orchestrator_hears_why(
    make_client, wait_run, project_dir
):
    client, _pid, cid, run_id = start(make_client, project_dir, CODER, lead=LEAD)
    in_the_project(client, cid, run_id, project_dir, wait_run, "git repository")


def test_a_detached_head_its_coder_writes_in_the_project_and_the_orchestrator_hears_why(
    make_client, wait_run, project_dir
):
    ready(project_dir)
    git(project_dir, "checkout", "-q", "--detach")
    client, _pid, cid, run_id = start(make_client, project_dir, CODER, lead=LEAD)
    in_the_project(client, cid, run_id, project_dir, wait_run, "branch")


@pytest.mark.parametrize("named", [None, "fix-two"])
def test_a_whole_answer_stopped_mid_work_leaves_a_commit_and_a_waiting_card(
    make_client, wait_run, project_dir, named
):
    # (the work ends as a commit on its branch AND on a card the user sees - unasked or named)
    from tests.conftest import Gate

    held = Gate()
    ready(project_dir)
    coder = [step(edit("two", "TWO-agent")), held.step(text("still at it"))]
    spawn = {"role": "Coder", "task": "do it", **({"on_branch": named} if named else {})}
    lead = [step(call("spawn_agent", spawn, "s")), text("done")]
    client, _pid, cid, run_id = start(make_client, project_dir, coder, lead=lead)
    held.wait_partial()
    assert client.post(f"/api/runs/{run_id}/cancel").status_code == 202
    held.release()
    wait_run(client, cid, run_id, 30)
    branch = f"koloni/{named}" if named else f"koloni/coder-{coder_of(client, cid).id[:6]}"
    until_true(lambda: "TWO-agent" in git(project_dir, "show", f"{branch}:lines.txt"), 20)
    assert "TWO-agent" not in (project_dir / "lines.txt").read_text()
    merge = waiting_card(client, run_id)
    assert merge.branch["name"] == branch and merge.taken.get("waits"), (merge.branch, merge.taken)
    assert [one["path"] for one in merge.files] == ["lines.txt"], merge.files


def test_an_agent_on_a_new_branch_is_said_so_and_what_waits_on_others_is_named(
    make_client, wait_run, project_dir
):
    """Seen live (25 Dec 2026): "the one who wrote it shall repair it" - a new agent on a new branch
    beside the work's own found nothing to repair, and the work never came to the project."""
    ready(project_dir)
    first = {"role": "Coder", "task": "do it", "on_branch": "slugify", "background": False}
    second = {**first, "task": "repair it", "on_branch": "slugify-tests", "background": True}
    again = {"to": "Coder", "message": "repair it", "how": "leave"}
    lead = [step(call("spawn_agent", first, "s1")), step(call("spawn_agent", second, "r"))]
    lead += [step(call("message_agent", again, "m")), *[text("done")] * 5]
    coder = [*CODER, text("Repaired.")]
    client, _pid, cid, run_id = start(make_client, project_dir, coder, lead=lead)
    model_of(client).by_agent["Coder 2"] = [text("Nothing to repair.")]
    wait_run(client, cid, run_id, 30)
    into = git(project_dir, "branch", "--show-current").strip()
    heard = [m for m in model_of(client).calls_of["Lead"][-1] if m["role"] == "tool"]
    repairs, goes_on = [next(m["content"] for m in heard if m["tool_call_id"] == i) for i in "rm"]
    assert f"branch koloni/slugify-tests is new, started from {into}." in repairs, repairs
    assert re.search(r"waits on its branch: koloni/slugify \(Coder #\w+, 1 file\)\.", repairs)
    assert "is new" not in goes_on, goes_on  # (it goes on on its own)


def test_a_woken_answer_takes_a_living_coders_branch_in(make_client, wait_run, project_dir):
    from tests.conftest import Gate
    from tests.test_wake_scenarios import woken_one

    gate = Gate()
    ready(project_dir)
    lead = [
        step(call("spawn_agent", {"role": "Coder", "task": "do it", "background": True}, "s")),
        text("Coder is at work"),
        step(call("take_in", {"agent": "Coder"}, "t")),
        text("taken in"),
    ]
    coder = [step(edit("two", "TWO-agent")), gate.step(text("Done: changed lines.txt."))]
    client, _pid, cid, run_id = start(make_client, project_dir, coder, lead=lead)
    snap = wait_run(client, cid, run_id, 30)
    assert snap["runs"][0]["status"] == "completed"
    gate.release()
    woken = woken_one(client, cid, 30)
    assert woken.woken_by == run_id
    until_true(lambda: "TWO-agent" in (project_dir / "lines.txt").read_text(), 20)
    assert "koloni/coder-" in git(project_dir, "log", "-1", "--format=%s")


def test_a_coder_ended_by_an_error_leaves_its_work_on_a_waiting_card(
    make_client, wait_run, project_dir
):
    from app.llm.model_client import ModelUnavailable

    ready(project_dir)
    coder = [step(edit("two", "TWO-agent")), ModelUnavailable("model server unreachable: refused")]
    client, _pid, cid, run_id = start(make_client, project_dir, coder, lead=LEAD)
    wait_run(client, cid, run_id, 30)
    merge = waiting_card(client, run_id)
    assert merge.branch["name"].startswith("koloni/coder-") and merge.taken.get("waits"), (
        merge.taken
    )
    assert "TWO-agent" not in (project_dir / "lines.txt").read_text()


def test_after_a_repository_is_made_the_next_coder_gets_a_branch(
    make_client, wait_run, project_dir, hostile
):
    lead = [*LEAD, *LEAD]
    coder = [step(edit("two", "TWO-agent")), text("Done."), step(edit("three", "3")), text("Done.")]
    client, pid, cid, run_id = start(make_client, project_dir, coder, lead=lead)
    snap = wait_run(client, cid, run_id, 30)
    (spawned,) = [t for t in snap["tool_calls"] if t["name"] == "spawn_agent"]
    assert "works in the project itself" in spawned["result"]
    assert not (project_dir / ".git").exists()  # (KOLONİ makes none by itself)
    # (the user's click: “Make this a git repository”)
    assert client.post(f"/api/projects/{pid}/git-start").status_code == 200
    again = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"})
    wait_run(client, cid, again.json()["run"]["id"], 30)
    merge = waiting_card(client, again.json()["run"]["id"])
    assert merge.branch["name"].startswith("koloni/coder") and merge.taken.get("waits")
    assert "three" in (project_dir / "lines.txt").read_text()  # (on its card, not in the project)


# --- the work ends on its branch and on a card, however the agent ends -------------------------


def test_the_coders_own_stop_after_its_answer_leaves_a_commit_and_a_waiting_card(
    make_client, wait_run, project_dir
):
    from tests.conftest import Gate
    from tests.test_background_spawn import bg

    held = Gate()
    ready(project_dir)
    coder = [step(edit("two", "TWO-agent")), held.step(text("still at it"))]
    lead = [step(bg("Coder", "do it", "s")), text("Coder is at work")]
    client, _pid, cid, run_id = start(make_client, project_dir, coder, lead=lead)
    held.wait_partial()
    wait_run(client, cid, run_id, 30)  # (its answer over, the Coder at work on its branch)
    stopped = client.post(f"/api/agents/{coder_of(client, cid).id}/stop")
    assert stopped.status_code == 204, stopped.text
    held.release()
    merge = waiting_card(client, run_id)
    branch = f"koloni/coder-{coder_of(client, cid).id[:6]}"
    assert merge.branch["name"] == branch and merge.taken.get("waits"), merge.taken
    assert "TWO-agent" in git(project_dir, "show", f"{branch}:lines.txt")
    assert "TWO-agent" not in (project_dir / "lines.txt").read_text()


def test_a_shutdown_leaves_a_living_coders_work_committed_on_its_card(settings_env, project_dir):
    from app.config import load_settings
    from app.main import create_app
    from tests.conftest import Gate
    from tests.fakes import ScriptedModel
    from tests.keyed import TestClient
    from tests.test_background_spawn import bg
    from tests.test_spawn import begin

    gate = Gate()
    ready(project_dir)
    model = ScriptedModel(
        {
            "Lead": [step(bg("Coder", "do it", "s")), text("Coder is at work")],
            "Coder": [step(edit("two", "TWO-agent")), gate.step(text("done"))],
        }
    )
    app = create_app(load_settings(settings_env), model=model)
    client = TestClient(app, base_url="http://127.0.0.1:8790")
    client.__enter__()
    try:
        _cid, _run_id = begin(client, project_dir, mode="full_auto")
        gate.wait_partial()
    finally:
        client.__exit__(None, None, None)  # (KOLONİ closes under the living Coder)
        gate.release()
    with app.state.session_factory() as session:
        (coder,) = session.query(Agent).filter(Agent.name == "Coder").all()
        (merge,) = session.query(Merge).all()
        assert coder.status == "interrupted" and merge.status == "interrupted", merge.status
        branch = merge.branch["name"]
    assert branch == f"koloni/coder-{coder.id[:6]}"
    assert "TWO-agent" in git(project_dir, "show", f"{branch}:lines.txt")
    assert "TWO-agent" not in (project_dir / "lines.txt").read_text()


def test_a_worktree_holding_what_git_does_not_commit_stays_behind_its_card(
    make_client, wait_run, project_dir
):
    # (nothing is removed that was not looked at: a secret's file KOLONİ's commit held back)
    from pathlib import Path

    ready(project_dir)
    coder = [step(call("write_file", {"path": ".env", "content": "TOKEN=kept\n"}, "w")), text("ok")]
    client, _pid, cid, run_id = start(make_client, project_dir, coder, lead=LEAD)
    wait_run(client, cid, run_id, 30)
    merge = waiting_card(client, run_id)
    assert (Path(merge.kept_in) / ".env").read_text() == "TOKEN=kept\n", merge.kept_in
    assert not (project_dir / ".env").exists()


def test_a_branch_git_tells_nothing_of_still_leaves_its_work_in_sight(
    make_client, wait_run, project_dir, monkeypatch
):
    # (`_branch_ready` None: no start on record, or git did not say - never silence)
    from app.agent import AgentRunner

    async def says_nothing(self, owner, copy):
        return None

    monkeypatch.setattr(AgentRunner, "_branch_ready", says_nothing)
    ready(project_dir)
    client, _pid, cid, run_id = start(make_client, project_dir, CODER, lead=LEAD)
    wait_run(client, cid, run_id, 30)
    with client.app.state.session_factory() as session:
        cards = session.query(Merge).filter(Merge.run_id == run_id).all()
        assert [one.branch["name"][:13] for one in cards] == ["koloni/coder-"], cards


# --- where git holds no branch: in the project itself, said ------------------------------------


def test_a_repository_with_no_commit_yet_its_coder_writes_in_the_project(
    make_client, wait_run, project_dir
):
    git(project_dir, "init", "-q", "-b", "main")
    client, _pid, cid, run_id = start(make_client, project_dir, CODER, lead=LEAD)
    in_the_project(client, cid, run_id, project_dir, wait_run, "no commit")


def test_a_subfolder_of_a_repository_its_coder_writes_in_it(make_client, wait_run, project_dir):
    sub = project_dir / "sub"
    sub.mkdir()
    (sub / "keep.txt").write_text("x\n")
    ready(project_dir)  # (the repository's top is the folder above the project)
    client, _pid, cid, run_id = start(make_client, sub, CODER, lead=LEAD)
    in_the_project(client, cid, run_id, sub, wait_run, "subfolder")


def test_a_merge_under_way_its_coder_writes_in_the_project(make_client, wait_run, project_dir):
    ready(project_dir)
    git(project_dir, "checkout", "-q", "-b", "side")
    (project_dir / "check.py").write_text("print('side')\n")
    git(project_dir, "commit", "-q", "-am", "side")
    git(project_dir, "checkout", "-q", "main")
    (project_dir / "check.py").write_text("print('main')\n")
    git(project_dir, "commit", "-q", "-am", "main")
    subprocess.run(["git", "merge", "side"], cwd=project_dir, capture_output=True)
    assert (project_dir / ".git" / "MERGE_HEAD").exists()
    # (waited for: its answer would be over before its first write - then it is stopped, said)
    lead = [step(call("spawn_agent", {"role": "Coder", "task": "do it", "background": False}, "s"))]
    client, _pid, cid, run_id = start(make_client, project_dir, CODER, lead=[*lead, text("done")])
    in_the_project(client, cid, run_id, project_dir, wait_run, "a merge is under way")


# --- in the project itself, its rules are any in-project agent's -------------------------------


def test_in_the_project_its_edit_is_on_the_ledger(make_client, wait_run, project_dir):
    client, _pid, cid, run_id = start(make_client, project_dir, CODER, lead=LEAD)
    snap = wait_run(client, cid, run_id, 30)
    (change,) = [c for c in snap["file_changes"] if c["path"] == "lines.txt"]
    assert change["status"] == "applied", change


def test_in_the_project_reading_its_secret_file_is_judged_not_carded(make_client, project_dir):
    # (0.2.1's k-yol-kartsiz: Full auto's judge, told it is a secret - no judge model here: it ran
    # on the agent's own reading, and its row says so)
    from tests.test_parallel import until

    (project_dir / ".env").write_text("OPENAI_API_KEY=sk-koloni-test-not-a-real-key\n")
    coder = [step(call("read_file", {"path": ".env"}, "r")), text("read it")]
    client, _pid, cid, _run_id = start(make_client, project_dir, coder, lead=LEAD)
    snap = until(
        client,
        cid,
        lambda s: any(
            c["name"] == "read_file" and c["status"] == "succeeded" for c in s["tool_calls"]
        ),
    )
    (read,) = [c for c in snap["tool_calls"] if c["name"] == "read_file"]
    assert read["agent_id"] == coder_of(client, cid).id
    assert read["why_asked"].startswith('KOLONİ saw: it names a file named like a secret: [".env"]')


def test_a_second_stop_while_a_branch_holding_a_given_secret_is_saved_waits_and_leaves_nothing(
    make_client, wait_run, project_dir, monkeypatch
):
    """`_secret_branch_gone` on an agent's own branch (the story branch's test of it went with
    the story): a whole-answer Stop saves the branch - committed, then looked at for a secret
    given this turn -, a second Stop lands while that look runs, and the turn's end waits for it.
    A branch holding the secret is dropped whole: it is in no branch, on no card, and nothing is
    left of it."""
    import asyncio
    import threading

    from app.agent import AgentRunner
    from tests.conftest import Gate, scaled

    secret = "s3cr3t-given-4e1"
    saving, go, released = threading.Event(), threading.Event(), threading.Event()
    order: list[str] = []
    whole: list[bool] = []
    real_gone, real_release = AgentRunner._secret_branch_gone, AgentRunner._release_run

    async def slow_save(self, ctx, copy, look=None):
        saving.set()
        while not go.is_set():
            await asyncio.sleep(0.02)
        whole.append(copy.root.exists())
        order.append("saved")
        return await real_gone(self, ctx, copy, look)

    def release(self, run_id):
        order.append("released")
        released.set()
        return real_release(self, run_id)

    monkeypatch.setattr(AgentRunner, "_secret_branch_gone", slow_save)
    monkeypatch.setattr(AgentRunner, "_release_run", release)
    held = Gate()
    ready(project_dir)
    write = call("write_file", {"path": "deploy.cfg", "content": f"key={secret}\n"}, "w")
    named = call("write_file", {"path": ".env", "content": f"DEPLOY_KEY={secret}\n"}, "n")
    coder = [step(write), step(named), step(edit("two", "TWO-agent")), held.step(text("at it"))]
    lead = [step(call("spawn_agent", {"role": "Coder", "task": "do it", "background": False}, "s"))]
    client, _pid, cid, run_id = start(make_client, project_dir, coder, lead=[*lead, text("done")])
    try:  # (a failed assert never leaves the save spinning)
        held.wait_partial()
        client.app.state.runner._secrets_given.setdefault(run_id, {})["DEPLOY_KEY"] = secret
        # (the agent's own commit on its branch - git works there for it: KOLONİ's own commit
        # holds such a file back, so only a commit of the agent's brings the secret onto it)
        tree = coder_of(client, cid).copy["tree"]
        git(tree, "add", "deploy.cfg")
        git(tree, "commit", "-q", "-m", "mine")
        assert client.post(f"/api/runs/{run_id}/cancel").status_code == 202
        held.release()
        assert saving.wait(scaled(20))
        order.clear()
        assert client.post(f"/api/runs/{run_id}/cancel").status_code in (202, 409)  # (lands)
        released.wait(scaled(1))  # (before: the turn ended at once, under the save)
    finally:
        go.set()
        held.release()
    wait_run(client, cid, run_id, 30)
    until_true(lambda: "released" in order, 20)
    assert order[:2] == ["saved", "released"] and whole == [True], (order, whole)
    assert git(project_dir, "branch", "--list", "koloni/*") == ""  # (dropped whole: -D)
    assert secret not in git(project_dir, "log", "--all", "-p")
    with client.app.state.session_factory() as session:
        cards = session.query(Merge).filter(Merge.run_id == run_id).all()
        assert all(one.status not in ("pending", "interrupted") for one in cards), [
            (one.status, one.kept_in) for one in cards
        ]
        assert all(secret not in str(one.files) for one in cards)
    assert not (project_dir / "deploy.cfg").exists() and not (project_dir / ".env").exists()
