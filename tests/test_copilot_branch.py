"""A native GitHub Copilot agent the Orchestrator opens works on a git branch of its own, in a
worktree, as a Claude Code or Codex one does (k-dal-copilot; measured with the real CLI on 13 Dec
2026): its work waits on a card until it is taken in, the answer may end while it works and its
report wakes the Orchestrator, and it may be a recipe's step. Where git holds no branch it works in
the project itself and is waited for, as every agent. Its own file tool's write outside its worktree
is refused as Claude Code's is. Only the stand-in (`fake_copilot_headless.py`) runs here."""

import os
from pathlib import Path

import pytest

from app.llm.model_native import CopilotNativeClient
from app.teams.team import NATIVE_NEEDS_TOOLS, only_in_project
from tests.test_background_spawn import bg
from tests.test_chat_flow import text
from tests.test_copilot_agent import copilot_native  # noqa: F401  (a fixture)
from tests.test_copilot_headless_scenarios import P4, REJECT, hello
from tests.test_native_copies import begin
from tests.test_outlive_scenarios import until_true
from tests.test_parallel import statuses, until
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import git, needs_git, repository
from tests.test_wake_scenarios import woken_one

pytestmark = needs_git

# (held until the test answers it: the stand-in waits on KOLONİ's ask_user over the bridge)
ASKED = {"koloni": "ask_user", "args": {"question": "which greeting?", "options": ["hello", "hey"]}}
# (a Copilot asks first only on protocol 4 - `P4`)
ASKS = "full_auto"
# (its apply_patch at protocol 4's hook: its create and edit there write nothing in the stand-in)
PATCH = {
    "patch": "*** Begin Patch\n*** Update File: hello.py\n@@\n-print('hi')\n+print('hello')\n*** End Patch"
}


def same(a, b):
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def pending(snap):
    return [q for q in snap["questions"] if q["status"] == "pending"]


def answer(client, snap):
    (question,) = pending(snap)
    done = client.post(f"/api/questions/{question['id']}/answer", json={"answer": "hello"})
    assert done.status_code == 200, done.text


def test_copilot_works_in_its_worktree(copilot_native, wait_run, project_dir):  # noqa: F811
    from tests.test_question_to_orchestrator import asked, when

    repository(project_dir)
    holder: dict = {}
    lead = [
        step(bg("Coder", "Change the greeting", "s1")),
        # (k-soru: its question goes to the Orchestrator, which reads it and leaves it to the user)
        when(asked(holder), text("Coder is at work on it.")),
        text("Its question is yours."),
        step(call("take_in", {"agent": "Coder"}, "t")),
        text("Taken in."),
    ]
    client, provider = copilot_native(
        [ASKED, PATCH, {"say": "Changed the greeting."}], default_steps=lead, **P4
    )
    holder["runner"] = client.app.state.runner
    cid, run_id = begin(client, project_dir, provider, mode=ASKS)
    # The answer ends while the Copilot Coder works (its question waits for the user).
    snap = until(
        client, cid, lambda s: s["runs"][0]["status"] == "completed" and pending(s), timeout=30
    )
    assert statuses(snap)["Coder"] != "completed"
    worked_in = copilot_native.record()["create"]["workingDirectory"]
    assert not same(worked_in, project_dir), worked_in  # (its worktree, not the project)
    answer(client, snap)
    # Its report wakes the Orchestrator, whose take_in merges its branch.
    woken = woken_one(client, cid, 30)
    assert (woken.status, woken.woken_by) == ("completed", run_id)
    until_true(lambda: hello(project_dir) == "print('hello')\n", 20)
    assert "koloni/coder-" in git(project_dir, "log", "-1", "--format=%s")


def test_where_git_holds_no_branch_copilot_works_in_the_project_and_is_waited_for(
    copilot_native,  # noqa: F811
    wait_run,
    project_dir,
):
    lead = [step(bg("Coder", "Change the greeting", "s1")), *[text("The Coder is done.")] * 4]
    client, provider = copilot_native(
        [ASKED, PATCH, {"say": "Changed the greeting."}], default_steps=lead, **P4
    )
    cid, run_id = begin(client, project_dir, provider, mode=ASKS)
    snap = until(client, cid, pending, timeout=30)
    assert snap["runs"][0]["status"] != "completed"  # (waited for: no branch of its own)
    assert same(copilot_native.record()["create"]["workingDirectory"], project_dir)
    answer(client, snap)
    snap = wait_run(client, cid, run_id, 30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert statuses(snap)["Coder"] == "completed" and len(snap["runs"]) == 1
    assert hello(project_dir) == "print('hello')\n" and snap["merges"] == []


def test_a_copilot_agent_may_be_a_recipes_step():
    copilot = CopilotNativeClient()
    assert copilot.own_copy and not only_in_project(copilot, list(NATIVE_NEEDS_TOOLS))


def outside(project_dir, how):
    """A write of Copilot's own file tool to the project's hello.py, by its whole path."""
    path = str(project_dir / "hello.py")
    if how == "patch":  # (its apply_patch: non-Claude models' file tool, 1.0.105)
        return {
            "patch": f"*** Begin Patch\n*** Update File: {path}\n@@\n-print('hi')\n"
            "+print('straight in')\n*** End Patch"
        }
    if how == "hook":  # (protocol 4: its create, asked at KOLONİ's hook)
        return {
            "tool_call": "create",
            "args": {"path": path, "file_text": "print('straight in')\n"},
        }
    return {"write": path, "content": "print('straight in')\n"}


@pytest.mark.parametrize(
    ("how", "more"),
    [
        pytest.param("write", {}, id="its-write-request"),
        pytest.param("hook", {"protocol": 4, "version": "1.0.114"}, id="its-create-at-its-hook"),
        pytest.param("patch", {}, id="its-apply-patch"),
        pytest.param(
            "patch", {"protocol": 4, "version": "1.0.114"}, id="its-apply-patch-at-its-hook"
        ),
    ],
)
def test_copilots_own_write_outside_its_worktree_is_refused(
    copilot_native,  # noqa: F811
    wait_run,
    project_dir,
    how,
    more,
):
    repository(project_dir)
    client, provider = copilot_native(
        [outside(project_dir, how), {"say": "I could not."}],
        default_steps=[step(bg("Coder", "Change the greeting", "s1")), text("asked")],
        **more,
    )
    cid, run_id = begin(client, project_dir, provider)
    wait_run(client, cid, run_id, 30)
    snap = until(client, cid, lambda s: statuses(s).get("Coder") == "completed", timeout=30)
    (said,) = copilot_native.record()["answers"]
    assert said["result"]["kind"] == REJECT, said
    # (as Claude Code's Write is told: test_native_copies)
    assert "outside your working copy" in said["result"]["feedback"], said
    assert hello(project_dir) == "print('hi')\n"
    assert not [f for f in snap["file_changes"] if f["status"] == "applied"], snap["file_changes"]


INSIDE = {  # (its own file tools at protocol 4's hook, each naming a file by its whole path)
    "create": {"tool_call": "create", "args": {"path": "{cwd}/new.py", "file_text": "x\n"}},
    "edit": {
        "tool_call": "edit",
        "args": {"path": "{cwd}/hello.py", "old_str": "hi", "new_str": "hello"},
    },
    "patch": {"patch": PATCH["patch"].replace("File: hello.py", "File: {cwd}/hello.py")},
}


@pytest.mark.parametrize("how", list(INSIDE))
def test_copilots_own_write_into_its_worktree_by_its_whole_path_is_a_write_in_its_copy(
    copilot_native,  # noqa: F811
    wait_run,
    project_dir,
    how,
):
    # (Seen live, 13 Dec 2026: a whole-path apply_patch into its worktree was declined.)
    repository(project_dir)
    client, provider = copilot_native(
        [INSIDE[how], {"say": "Done."}],
        default_steps=[step(bg("Coder", "Change the greeting", "s1")), text("asked")],
        **P4,
    )
    cid, run_id = begin(client, project_dir, provider)
    wait_run(client, cid, run_id, 30)
    until(client, cid, lambda s: statuses(s).get("Coder") == "completed", timeout=30)
    (said,) = copilot_native.record()["answers"]
    assert said["result"]["kind"] != REJECT, said
    worked_in = copilot_native.record()["create"]["workingDirectory"]
    assert not same(worked_in, project_dir), worked_in
    if how == "patch":  # (the stand-in writes only its patch's files)
        assert (Path(worked_in) / "hello.py").read_text("utf-8") == "print('hello')\n"
    assert hello(project_dir) == "print('hi')\n"
