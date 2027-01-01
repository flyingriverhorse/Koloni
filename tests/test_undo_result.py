"""Undo on the line "README.md went into your folder." (0.2.5): one commit that reverts the one that
brought the work in, so the files are as they were before - the history keeps both. Where it would
touch what the user has not committed, or meets a later change, nothing at all is changed and it
says why."""

import pytest

from app.agent import AgentRunner
from app.agent.on_top import OTHER_BRANCH
from app.git import control
from tests.conftest import Gate
from tests.test_chat_flow import text
from tests.test_claim_scenarios import write
from tests.test_parallel import until
from tests.test_spawn import call, step
from tests.test_take_in_branch import snap_of
from tests.test_take_in_scenarios import LINES, git, lines, needs_git
from tests.test_take_in_tool import CODER, LONG, branched, result_of
from tests.test_take_in_way import card, model_of, said_later, take

pytestmark = needs_git
NEW = [step(write("notes/new.md", "new\n")), text("Done: notes/new.md.")]
GONE = [step(call("run_command", {"command": "git rm -q lines.txt"}, "d")), text("Deleted it.")]


@pytest.fixture
def looked_after(monkeypatch):
    """The answers whose last look at the project's git is over: it comes after their end, and a
    revert made before it is over is taken for the answer's."""
    real, over = AgentRunner._git_after, []

    async def after(self, run_id, cid, root):
        await real(self, run_id, cid, root)
        over.append(run_id)

    monkeypatch.setattr(AgentRunner, "_git_after", after)
    return over


@pytest.fixture
def taken_in(make_client, wait_run, project_dir, looked_after):
    """A chat whose Coder's work the Orchestrator took in; how to press Undo, and its commit."""

    def begun(coder=CODER):
        lead = [text("it waits")]
        client, _pid, cid, run_id = branched(make_client, project_dir, lead, coder)
        wait_run(client, cid, run_id, timeout=LONG)
        model_of(client).by_agent["Lead"] += [take("merge"), text("in")]
        run_id = said_later(client, cid, "take it in")
        wait_run(client, cid, run_id, timeout=LONG)
        snap = until(client, cid, lambda _now: run_id in looked_after)
        merge = card(snap)
        assert (merge["commit"] or {}).get("state") == "committed", result_of(model_of(client), "t")
        undo = f"/api/merges/{merge['id']}/undo"
        return client, cid, merge["commit"]["sha"], lambda: client.post(undo)

    return begun


def test_undo_is_a_commit_that_reverts_it_later_commits_and_own_changes_stay(taken_in, project_dir):
    client, cid, sha, undo = taken_in()
    assert lines(project_dir)[1].startswith("TWO-agent")
    (project_dir / "later.txt").write_bytes(b"later\n")
    git(project_dir, "add", "later.txt", "check.py")
    git(project_dir, "commit", "-q", "-m", "a later one")
    later = git(project_dir, "rev-parse", "HEAD")
    (project_dir / "check.py").write_bytes(b"mine, not committed\n")
    (project_dir / "mine.txt").write_bytes(b"mine, new\n")

    done = undo()
    assert done.status_code == 200, done.text
    assert done.json()["commit"] == {**done.json()["commit"], "undone": True, "sha": sha}
    assert [one.rstrip("\r") for one in lines(project_dir)] == LINES.split()
    assert git(project_dir, "rev-parse", "HEAD~1") == later
    assert f"This reverts commit {sha}" in git(project_dir, "log", "-1", "--format=%b")
    assert git(project_dir, "status", "--porcelain").split() == ["M", "check.py", "??", "mine.txt"]
    assert (project_dir / "check.py").read_bytes() == b"mine, not committed\n"
    assert card(snap_of(client, cid))["commit"]["undone"] is True
    # (once)
    assert undo().status_code == 409
    assert git(project_dir, "rev-parse", "HEAD~1") == later


def test_a_new_file_is_out_of_the_folder_again(taken_in, project_dir):
    client, cid, _sha, undo = taken_in(NEW)
    assert (project_dir / "notes" / "new.md").exists()
    assert undo().status_code == 200
    assert not (project_dir / "notes").exists()
    assert git(project_dir, "status", "--porcelain") == "?? check.py"  # (the user's, as it was)
    said = [str(one["content"]) for one in snap_of(client, cid)["messages"]]
    assert any("Nothing of this answer is in the project now" in one for one in said), said


def test_deleted_files_come_back_and_what_a_shell_took_back_is_not_taken_twice(
    taken_in, project_dir
):
    client, cid, sha, undo = taken_in(GONE)
    assert not (project_dir / "lines.txt").exists()
    git(project_dir, "revert", "--no-edit", sha)
    assert undo().json()["detail"] == f"Not undone: {control.NOTHING_LEFT}"
    assert not (project_dir / ".git" / "REVERT_HEAD").exists()
    git(project_dir, "reset", "-q", "--hard", sha)
    assert not (project_dir / ".git" / "MERGE_MSG").exists()  # (the user's next commit's words)
    # (another branch checked out, that holds it too: the work would stay on the one it went into)
    git(project_dir, "switch", "-q", "-c", "other")
    refused = OTHER_BRANCH.format(now="other", into="main")
    assert undo().json()["detail"] == f"Not undone: {refused}"
    git(project_dir, "checkout", "-q", "--detach")
    assert undo().status_code == 409 and git(project_dir, "rev-parse", "HEAD") == sha
    git(project_dir, "switch", "-q", "main")
    # (pushed: a revert is one more commit)
    bare = project_dir.parent / "bare.git"
    git(project_dir, "init", "-q", "--bare", str(bare))
    git(project_dir, "remote", "add", "origin", str(bare))
    git(project_dir, "push", "-q", "-u", "origin", "main")
    # (while an agent works too: it has a branch of its own)
    gate = Gate()
    more = [step(call("spawn_agent", {"role": "Coder", "task": "more", "on_branch": "more"}, "m"))]
    model_of(client).by_agent["Lead"] += [*more, text("on it")]
    model_of(client).by_agent["Coder"] = model_of(client).by_agent["Coder 2"] = [
        gate.step(text("Done."))
    ]
    said_later(client, cid, "and more")
    gate.wait_partial()
    done = undo()
    gate.release()
    assert done.status_code == 200, done.text
    assert [one.rstrip("\r") for one in lines(project_dir)] == LINES.split()
    assert git(project_dir, "rev-parse", "HEAD~1", "origin/main").split() == [sha, sha]


def test_own_uncommitted_change_in_that_file_or_a_clash_changes_nothing(taken_in, project_dir):
    client, cid, _sha, undo = taken_in()
    held = (project_dir / "lines.txt").read_bytes()

    def refused(why):
        was = git(project_dir, "rev-parse", "HEAD"), git(project_dir, "status", "--porcelain")
        now = (project_dir / "lines.txt").read_bytes()
        said = undo()
        assert said.status_code == 409, said.text
        assert said.json()["detail"] == f"Not undone: {why.format(files='lines.txt')}"
        assert (project_dir / "lines.txt").read_bytes() == now
        after = git(project_dir, "rev-parse", "HEAD"), git(project_dir, "status", "--porcelain")
        assert after == was
        assert not (project_dir / ".git" / "REVERT_HEAD").exists()
        assert "undone" not in card(snap_of(client, cid))["commit"]

    (project_dir / "lines.txt").write_bytes(held + b"mine, not committed\n")
    refused(control.YOURS_IN_IT)
    (project_dir / "lines.txt").write_bytes(held.replace(b"TWO-agent", b"TWO-mine"))
    git(project_dir, "commit", "-q", "-am", "the same line since")
    refused(control.NOT_CLEAN)


@pytest.mark.parametrize("way", ["git tool", "shell"])
def test_the_orchestrators_own_revert_marks_the_card_as_undo_does(
    taken_in, project_dir, monkeypatch, way
):
    client, cid, sha, undo = taken_in()
    looked, runner = [], client.app.state.runner
    monkeypatch.setattr(runner, "others_looked_at", lambda *of: looked.append(of[0]))
    gate, model = Gate(), model_of(client)
    if way == "git tool":
        model.by_agent["Lead"].append(step(call("git", {"action": "revert", "sha": sha[:12]}, "g")))
    model.by_agent["Lead"].append(gate.step(text("taken out")))
    said_later(client, cid, "take that back")
    gate.wait_partial()
    if way == "shell":
        git(project_dir, "revert", "--no-edit", sha)
    assert f"This reverts commit {sha}" in git(project_dir, "log", "-1", "--format=%b")
    gate.release()
    merge = card(until(client, cid, lambda now: card(now)["commit"].get("undone")))
    assert merge["status"] == "applied" and merge["commit"]["sha"] == sha
    until(client, cid, lambda _now: looked == [merge["id"]])
    said = [str(one["content"]) for one in snap_of(client, cid)["messages"]]
    assert any("Nothing of this answer is in the project now" in one for one in said), said
    assert undo().status_code == 409


def test_a_revert_of_another_commit_or_on_another_branch_leaves_the_card(
    taken_in, project_dir, looked_after
):
    client, cid, sha, _undo = taken_in()

    def answer(*does):
        gate = Gate()
        model_of(client).by_agent["Lead"].append(gate.step(text("done")))
        run_id = said_later(client, cid, "go on")
        gate.wait_partial()
        for one in does:
            git(project_dir, *one)
        gate.release()
        until(client, cid, lambda _now: run_id in looked_after)
        assert "undone" not in card(snap_of(client, cid))["commit"]

    empty = ("commit", "-q", "--allow-empty", "-m")
    another = ("add", "check.py"), ("commit", "-q", "-m", "another")
    answer(*another, ("revert", "--no-edit", "HEAD"))
    answer((*empty, f"after {sha}, which stays"))
    answer(("switch", "-q", "-c", "other"), ("revert", "--no-edit", sha))
    answer(("switch", "-q", "main"))
