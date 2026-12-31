"""Slice 70: the project's git, read only - the top bar's status, the map's branches and
worktrees, a turn's branch switch said in the chat, and what a CLI reports with report_git
held against what git shows. Every repository here is made by the test, in its own folder."""

import contextlib
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app import git
from app.agent import record_mixin
from app.agent.git_words import GIT_NAMELESS, git_prompt
from app.db.models import ToolCall
from app.teams.team import quoted
from app.told.everyone import GIT_IN_PROJECT, GIT_ON_BRANCH, GIT_TAKE_IN
from tests.conftest import Gate
from tests.test_backlog_auto import until
from tests.test_chat_flow import text
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import ORIGIN, needs_git, repository

pytestmark = needs_git


def run(folder, *args):
    done = subprocess.run(["git", *args], cwd=folder, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


@pytest.fixture
def repo(tmp_path, monkeypatch):
    # (Nothing of the user's own git settings - a signing key, a hook - in these commits.)
    empty = tmp_path / "gitconfig"
    empty.write_text("")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    folder = tmp_path / "repo"
    folder.mkdir()
    (folder / "a.txt").write_text("a\n")
    repository(folder)
    return folder


@pytest.fixture
def own_git(project_dir, monkeypatch):
    """`project_dir`, git told nothing of the machine's own settings - a signing key, a hook - in
    any commit made there: for a test that makes its repository later (`start(..., repo=True)`)."""
    empty = project_dir.parent / "gitconfig"
    empty.write_text("")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    return project_dir


def commit(folder, name):
    (folder / name).write_text(name)
    run(folder, "add", name)
    run(folder, "commit", "-q", "-m", name)


def test_status_says_the_branch_and_how_many_files_are_not_committed(repo):
    seen = git.look(repo)
    assert (seen["branch"], seen["changed"], seen["branches"]) == ("main", 0, [])
    assert seen["worktrees"] == [
        {"path": seen["worktrees"][0]["path"], "branch": "main", "locked": False, "here": True}
    ]
    (repo / "a.txt").write_text("changed\n")
    (repo / "new.txt").write_text("new\n")
    assert git.look(repo)["changed"] == 2
    (repo / "new").mkdir()
    for name in ("one", "two"):
        (repo / "new" / name).write_text(name)
    (repo / ".koloni" / "tmp").mkdir(parents=True, exist_ok=True)
    (repo / ".koloni" / "tmp" / "ours").write_text("private")
    assert git.look(repo)["changed"] == 4


def test_other_branches_are_ahead_behind_and_joined_or_not(repo):
    run(repo, "switch", "-q", "-c", "fix-login")
    commit(repo, "one")
    commit(repo, "two")
    run(repo, "switch", "-q", "main")
    run(repo, "branch", "docs")  # nothing of its own: it is in main already
    commit(repo, "three")
    branches = {one["name"]: one for one in git.look(repo)["branches"]}
    assert (branches["fix-login"]["ahead"], branches["fix-login"]["behind"]) == (2, 1)
    assert branches["fix-login"]["joined"] is False
    assert (branches["docs"]["ahead"], branches["docs"]["behind"], branches["docs"]["joined"]) == (
        0,
        1,
        True,
    )
    assert branches["docs"]["last_at"]


def test_branches_say_their_last_commit_and_remote_tracking_ones_are_listed_too(repo):
    # K-dallar: as last fetched - nothing is fetched; origin/HEAD only points at another.
    run(repo, "switch", "-q", "-c", "feature")
    commit(repo, "feature work")
    run(repo, "update-ref", "refs/remotes/origin/feature", "HEAD")
    run(repo, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/feature")
    run(repo, "switch", "-q", "main")
    seen = git.look(repo)
    branches = {one["ref"]: one for one in seen["branches"]}
    assert sorted(branches) == ["refs/heads/feature", "refs/remotes/origin/feature"]
    remote = branches["refs/remotes/origin/feature"]
    assert (remote["name"], remote["remote"], remote["ahead"], remote["subject"]) == (
        "origin/feature",
        True,
        1,
        "feature work",
    )
    assert remote["sha"] == run(repo, "rev-parse", "--short", "feature")
    assert branches["refs/heads/feature"]["remote"] is False
    assert (seen["current"]["name"], seen["current"]["subject"]) == ("main", "as it was")


def test_a_worktree_is_listed_with_its_branch(repo, tmp_path):
    run(repo, "worktree", "add", "-q", "-b", "side", str(tmp_path / "side"))
    seen = git.look(repo)
    assert [(one["branch"], one["here"]) for one in seen["worktrees"]] == [
        ("main", True),
        ("side", False),
    ]
    assert os.path.samefile(seen["branches"][0]["worktree"], tmp_path / "side")


def test_a_branch_name_is_never_taken_for_an_option(repo, tmp_path):
    # git refuses such a name itself; one an agent wrote by hand is compared as a ref.
    run(repo, "update-ref", "refs/heads/--output=x", "HEAD")
    names = [one["name"] for one in git.look(repo)["branches"]]
    assert "--output=x" in names
    assert not (repo / "x").exists()


def test_a_folder_that_is_no_repository_shows_no_git(tmp_path, repo):
    plain = tmp_path / "plain"
    plain.mkdir()
    assert git.look(plain) is None and git.where(plain) is None
    inside = repo / "sub"
    inside.mkdir()
    assert git.look(inside) is None  # (a subfolder of one: shortcut, no git shown)


@pytest.mark.parametrize("finds_it", [True, False])
def test_git_that_does_not_answer_in_time_shows_no_git(repo, tmp_path, monkeypatch, finds_it):
    # A stand-in for git that hangs - at once, or once it has said where the repository is.
    where = tmp_path / "slow"
    where.mkdir()
    top, folder = (
        run(repo, "rev-parse", "--show-toplevel"),
        run(repo, "rev-parse", "--absolute-git-dir"),
    )
    (where / "git.py").write_text(
        "import sys, time\n"
        f"if {finds_it} and 'rev-parse' in sys.argv: print({top!r}); print({folder!r}); "
        "sys.exit(0)\n"
        "time.sleep(30)\n",
        encoding="utf-8",
    )
    if sys.platform == "win32":
        program = where / "git.cmd"
        program.write_text(f'@"{sys.executable}" "{where / "git.py"}" %*\r\n')
    else:
        program = where / "git"
        program.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{where / "git.py"}" "$@"\n')
        program.chmod(0o755)
    monkeypatch.setattr(git, "find", lambda: str(program))
    monkeypatch.setattr(git, "LOOK_SECONDS", 1.0)
    began = time.monotonic()
    assert git.look(repo) is None and git.where(repo) is None
    assert time.monotonic() - began < 10  # (each of the two stopped at its limit, not at 15 s)


# --- a turn's start and end ----------------------------------------------------------------

BEFORE = {
    "branch": "main",
    "head": "h1",
    "names": ["main"],
    "worktrees": [{"path": "/p", "branch": "main"}],
}


def test_a_branch_switch_is_said_with_the_cli_and_not_reported(tmp_path):
    after = {**BEFORE, "branch": "fix-login", "names": ["main", "fix-login"]}
    assert git.turn_note(tmp_path, BEFORE, after, "Codex", []) == (
        "Codex switched the project to branch fix-login during this answer (it was on main). "
        "Not reported."
    )
    # Several CLIs, or none: nobody is named.
    said = [("Coder", {"branch": "fix-login", "why": "asked"})]
    assert git.turn_note(tmp_path, BEFORE, after, None, said) == (
        "The project was switched to branch fix-login during this answer (it was on main)."
    )
    # A switch KOLONİ's own `git` tool made on an agent's call: the call is the report.
    assert git.turn_note(tmp_path, BEFORE, after, "Claude Code", [], ["fix-login"]) == (
        "Claude Code switched the project to branch fix-login during this answer (it was on main)."
    )
    assert git.turn_note(tmp_path, BEFORE, after, "Claude Code", [], ["other"]).endswith(
        "Not reported."
    )


def test_a_new_worktree_is_said_and_what_was_said_but_not_seen(tmp_path):
    after = {
        **BEFORE,
        "worktrees": [*BEFORE["worktrees"], {"path": str(tmp_path / "wt"), "branch": "side"}],
    }
    said = [
        ("Coder", {"branch": "nowhere", "commits": 2, "why": "x"}),
        ("Coder", {"commits": 1, "why": "y"}),
    ]
    # (Commits said of another branch are not looked for: its HEAD is not the project's.)
    assert git.turn_note(tmp_path, BEFORE, after, "Codex", said).splitlines() == [
        f"Codex opened a worktree at {tmp_path / 'wt'} on branch side during this answer. "
        "Not reported.",
        "Coder said branch nowhere: said, not seen in git.",
        "Coder said 1 commits: said, not seen in git.",
    ]
    assert git.turn_note(tmp_path, BEFORE, BEFORE, "Codex", []) is None


def test_what_koloni_did_itself_is_neither_unreported_nor_unseen(tmp_path):
    # G21, G22 (seen live): a Coder reported its branch; take_in merged it and removed it - the
    # git line said "said, not seen in git". And the worktree KOLONİ opened for an agent was
    # "Not reported". KOLONİ's own acts are on its record: said as what they are.
    tree = str(tmp_path / ".koloni" / "worktrees" / "abc" / "coder" / "tree")
    branch = "koloni/coder-27c82d"
    opened = {**BEFORE, "worktrees": [*BEFORE["worktrees"], {"path": tree, "branch": branch}]}
    said = [("Coder", {"branch": branch, "worktree": tree, "why": "my work"})]
    gone = {**BEFORE}  # (merged: the branch and its worktree are gone at the answer's end)
    assert git.turn_note(tmp_path, BEFORE, opened, None, [], (), ([tree], {})) is None
    assert git.turn_note(tmp_path, BEFORE, gone, None, said, (), ([tree], {branch: "0" * 40})) == (
        f"Coder said branch {branch}: seen: merged ({'0' * 12})."
    )
    # (What a model's own command did is still said: a worktree of no agent of KOLONİ's.)
    assert git.turn_note(tmp_path, BEFORE, opened, None, []).endswith("Not reported.")
    assert git.turn_note(tmp_path, BEFORE, gone, None, said) == (
        f"Coder said branch {branch}, a worktree at {tree}: said, not seen in git."
    )


def test_the_git_section_of_a_clis_instructions():
    # Only what is so where it works (G98, live: an Orchestrator told "Don't ... commit - KOLONİ
    # does that. If you must, ask first with ask_user" asked the user for leave to commit its own
    # edit; no commit is made for it).
    said = git_prompt("main", in_copy=True, reports=True)
    assert "on branch “main”" in said or 'on branch "main"' in said
    assert "a copy of it, which is not a git repository" in said
    assert "report_git" in said
    assert "report_git" not in git_prompt("", in_copy=False, reports=False)
    lead = git_prompt("main", in_copy=False, reports=True, takes_in=True)
    assert GIT_IN_PROJECT + GIT_TAKE_IN in lead
    branch = git_prompt("main", in_copy=True, reports=False, own="koloni/coder")
    assert GIT_ON_BRANCH.format(own=quoted("koloni/coder")) in branch
    assert GIT_TAKE_IN not in git_prompt("main", in_copy=False, reports=False)
    # Whoever commits in the project itself asks for a name git has not; on a branch it is KOLONİ's.
    assert "ask the user which name and e-mail" in lead and "an account's" in lead
    assert "an account's" not in branch and "an account's" not in said
    for one in (said, lead, branch):
        assert "KOLONİ does that" not in one and "ask first" not in one and "ask_user" not in one
    assert "no branch" in git_prompt("", in_copy=False, reports=False)


def test_a_commit_in_a_repository_with_no_name_and_no_remote_is_kolonis_unasked(repo):
    """Live, 30 Dec 2026: with no name one run asked a workshop's owner which to write, and another
    left a whole app uncommitted without saying so."""
    assert not git.nameless(repo)
    for key in ("name", "email"):
        run(repo, "config", "--unset", f"user.{key}")
    assert git.nameless(repo)
    lead = git_prompt("main", False, True, takes_in=True, nameless=True)
    assert GIT_NAMELESS + GIT_TAKE_IN in lead and "ask the user which name" not in lead
    line = re.search(r"git -c .*? commit(?=\.)", lead)[0]
    assert "stays uncommitted, say so" in lead and "own name in Source Control" in lead
    (repo / "b.txt").write_text("b\n")
    run(repo, "add", "b.txt")
    run(repo, *line.split()[1:], "-m", "x")
    who = ["git", "log", "-1", "--format=%an %ae"]
    said = subprocess.run(who, cwd=repo, capture_output=True).stdout.decode("utf-8").strip()
    assert said == "KOLONİ koloni@localhost" and git.nameless(repo)  # (for that commit alone)
    # (with a remote the name goes out: the user is asked, as ever)
    run(repo, "remote", "add", "origin", "https://example.com/x.git")
    assert not git.nameless(repo)


@pytest.mark.parametrize("remote", [False, True])
def test_a_cli_orchestrator_is_told_the_one_that_holds(make_client, wait_run, repo, remote):
    for key in ("name", "email"):
        run(repo, "config", "--unset", f"user.{key}")
    if remote:
        run(repo, "remote", "add", "origin", "https://example.com/x.git")
    client, model, cid = cli_chat(
        make_client, repo, [step(call("list_dir", {"path": "."}, "a")), text("done")]
    )
    sent = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"})
    wait_run(client, cid, sent.json()["run"]["id"])
    first, second = (one[0]["content"] for one in model.calls[:2])
    assert (GIT_NAMELESS in first, GIT_IN_PROJECT in first) == (not remote, remote)
    assert first == second  # (the prompt cache: the same at each step)


def test_a_turn_that_switches_the_branch_is_said_in_the_chat_with_what_the_cli_said(
    make_client, wait_run, repo
):
    held = Gate()
    client, model = make_client(
        [
            step(call("report_git", {"branch": "gone", "merge_into": "main", "why": "a fix"}, "r")),
            held.step(text("done")),
            text("again"),
        ]
    )
    model.command = "claude"  # (taken for a CLI: what it is told, and offered)
    client.headers["Origin"] = ORIGIN
    pid = client.post("/api/projects", json={"root_path": str(repo)}).json()["id"]
    assert client.get(f"/api/projects/{pid}/git").json()["branch"] == "main"
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    run_id = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}).json()[
        "run"
    ]["id"]
    held.wait_partial()
    run(repo, "switch", "-q", "-c", "fix-login")  # (as a CLI's own command would)
    held.release()
    wait_run(client, cid, run_id)
    # (Said once the turn is over: looked for till it is.)
    deadline = time.monotonic() + 10
    while True:
        snap = client.get(f"/api/conversations/{cid}").json()
        if any(m["role"] == "git" for m in snap["messages"]):
            break
        assert time.monotonic() < deadline, "no git line"
        time.sleep(0.05)
    system = model.calls[0][0]["content"]
    assert "Git: the project is a git repository, on branch" in system
    # (Claude Code says of the empty folder a Session starts in: "Is a git repository: false")
    assert "an empty folder KOLONİ started you in, never the project" in system
    assert "report_git" in system
    # (the Orchestrator commits its own work unasked; other agents' work comes in with take_in)
    assert GIT_IN_PROJECT + GIT_TAKE_IN in system and "KOLONİ does that" not in system
    assert any(one["function"]["name"] == "report_git" for one in model.tool_args[0])
    said = [m["content"] for m in snap["messages"] if m["role"] == "git"]
    # The one CLI of the turn is named by its provider (as "Codex switched ...").
    assert said == [
        "Local switched the project to branch fix-login during this answer (it was "
        "on main). Not reported.\nLead said branch gone: said, not seen in git."
    ]
    # The map shows what was said, and that git does not.
    seen = client.get(f"/api/projects/{pid}/git").json()
    assert seen["branch"] == "fix-login"
    assert [(r["agent"], r["branch"], r["merge_into"], r["seen"]) for r in seen["reports"]] == [
        ("Lead", "gone", "main", False)
    ]
    # No agent is given KOLONİ's line: the next turn's Lead does not see it.
    run_id = client.post(f"/api/conversations/{cid}/messages", json={"content": "and?"}).json()[
        "run"
    ]["id"]
    wait_run(client, cid, run_id)
    assert "switched the project" not in str(model.calls[-1])


def git_lines(client, cid):
    """The chat's lines of KOLONİ's about git, once the turn's is there (said after its end)."""

    def said():
        messages = client.get(f"/api/conversations/{cid}").json()["messages"]
        return [m["content"] for m in messages if m["role"] == "git"]

    return until(said)


def with_the_git_tool(make_client, repo, steps):
    """A turn of an Orchestrator that is a CLI seeing KOLONİ's tools, at Full auto."""
    client, model = make_client(steps)
    model.command = "claude"
    client.headers["Origin"] = ORIGIN
    pid = client.post("/api/projects", json={"root_path": str(repo)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    assert client.patch(
        f"/api/conversations/{cid}", json={"permission_mode": "full_auto"}
    ).is_success
    run_id = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}).json()[
        "run"
    ]["id"]
    return client, cid, run_id


def test_a_switch_made_by_koloni_s_own_git_tool_is_reported_by_its_call(
    make_client, wait_run, repo
):
    made = step(call("git", {"action": "branch", "name": "fix-login", "new": True}, "g1"))
    client, cid, run_id = with_the_git_tool(make_client, repo, [made, text("done")])
    snap = wait_run(client, cid, run_id)
    assert [(t["name"], t["status"]) for t in snap["tool_calls"]] == [("git", "succeeded")], snap
    assert run(repo, "branch", "--show-current") == "fix-login"
    assert git_lines(client, cid) == [
        "Local switched the project to branch fix-login during this answer (it was on main)."
    ]


def test_a_switch_past_the_git_tool_s_own_is_still_not_reported(make_client, wait_run, repo):
    # (The tool made fix-login; its call for a branch that is not there failed, and a command of
    # the agent's own made that one and switched to it, unsaid.)
    held = Gate()
    client, cid, run_id = with_the_git_tool(
        make_client,
        repo,
        [
            step(call("git", {"action": "branch", "name": "fix-login", "new": True}, "g1")),
            step(call("git", {"action": "branch", "name": "other"}, "g2")),
            held.step(text("done")),
        ],
    )
    held.wait_partial()
    run(repo, "switch", "-q", "-c", "other")
    held.release()
    snap = wait_run(client, cid, run_id)
    assert sorted(t["status"] for t in snap["tool_calls"]) == ["failed", "succeeded"], snap
    assert git_lines(client, cid) == [
        "Local switched the project to branch other during this answer (it was on main). "
        "Not reported."
    ]


def test_only_the_git_tool_s_last_switch_is_its_report(make_client, wait_run, repo):
    # (The tool made fix-login and went back to main; a command of the agent's own then switched
    # to fix-login, unsaid: the tool's earlier call is no report of that.)
    held = Gate()
    client, cid, run_id = with_the_git_tool(
        make_client,
        repo,
        [
            step(call("git", {"action": "branch", "name": "fix-login", "new": True}, "g1")),
            step(call("git", {"action": "branch", "name": "main"}, "g2")),
            held.step(text("done")),
        ],
    )
    held.wait_partial()
    run(repo, "switch", "-q", "fix-login")
    held.release()
    snap = wait_run(client, cid, run_id)
    assert [t["status"] for t in snap["tool_calls"]] == ["succeeded"] * 2, snap
    assert git_lines(client, cid) == [
        "Local switched the project to branch fix-login during this answer (it was on main). "
        "Not reported."
    ]
    # A later call of that name which is a CLI's own tool, not KOLONİ's, reports nothing.
    runner = client.app.state.runner
    with client.app.state.session_factory() as session:
        last = session.scalars(select(ToolCall).order_by(ToolCall.seq.desc())).first()
        session.add(
            ToolCall(
                run_id=run_id,
                agent_id=last.agent_id,
                message_id=last.message_id,
                seq=last.seq + 1,
                provider_call_id="cli_1",
                name="git",
                arguments='{"action": "branch", "name": "fix-login"}',
                status="succeeded",
                origin="cli",
            )
        )
        session.commit()
    assert runner._switched_by_tool(run_id) == {"main"}


def test_the_git_line_is_said_where_the_tool_s_calls_cannot_be_read(
    make_client, wait_run, repo, monkeypatch
):
    def broken(_text):
        raise RecursionError("too deep")

    monkeypatch.setattr(record_mixin, "json", SimpleNamespace(loads=broken))
    made = step(call("git", {"action": "branch", "name": "fix-login", "new": True}, "g1"))
    client, cid, run_id = with_the_git_tool(make_client, repo, [made, text("done")])
    wait_run(client, cid, run_id)
    # (Nothing of its calls counts as a report then: the line is there, with "Not reported.")
    assert git_lines(client, cid) == [
        "Local switched the project to branch fix-login during this answer (it was on main). "
        "Not reported."
    ]


# --- a working copy as its work goes on -----------------------------------------------------


def test_a_working_copy_says_what_it_changed_so_far_once_per_file(
    make_client, wait_run, own_git, monkeypatch
):
    from app.api import agents as agents_api
    from tests.test_take_in_scenarios import edit, start

    project_dir = own_git  # (a git project: its copy is its branch's worktree, 0.2.0)
    held = Gate()
    client, pid, cid, run_id = start(
        make_client,
        project_dir,
        [
            step(edit("two", "TWO", "e1")),
            step(edit("TWO", "TWO again", "e2")),
            held.step(text("done")),
        ],
        repo=True,
    )
    # (its branch's worktree is made before its first step: its edits, waited for, then the gate)
    until(
        lambda: (
            [t["name"] for t in client.get(f"/api/conversations/{cid}").json()["tool_calls"]].count(
                "edit_file"
            )
            == 2
        )
    )
    held.wait_partial()
    coder = next(
        a for a in client.get(f"/api/conversations/{cid}").json()["agents"] if a["name"] == "Coder"
    )
    copy = client.get(f"/api/agents/{coder['id']}/copy").json()
    # Two edits of one file: one file, from what it held to what it holds now.
    assert [(f["path"], f["kind"], f["additions"], f["deletions"]) for f in copy["files"]] == [
        ("lines.txt", "modify", 1, 1)
    ]
    assert "+TWO again" in copy["files"][0]["diff"]
    assert copy["agent_id"] == coder["id"] and os.path.isdir(copy["folder"])
    assert coder["copy"]["state"] == "own"  # (its branch's worktree)
    board = client.get(f"/api/projects/{pid}/board").json()
    row = next(a for c in board["conversations"] for a in c["agents"] if a["name"] == "Coder")
    assert row["changed"] == {"files": 1, "additions": 1, "deletions": 1}
    # Open folder: the copy's own folder, never one a request names; only from the app's page.
    opened = []
    monkeypatch.setattr(agents_api, "open_folder", opened.append)
    assert (
        client.post(
            f"/api/agents/{coder['id']}/copy/open", headers={"Origin": "http://evil.example"}
        ).status_code
        == 403
    )
    assert client.post(f"/api/agents/{coder['id']}/copy/open").status_code == 204
    assert [str(one) for one in opened] == [copy["folder"]]
    lead = next(
        a for a in client.get(f"/api/conversations/{cid}").json()["agents"] if a["name"] == "Lead"
    )
    assert client.get(f"/api/agents/{lead['id']}/copy").status_code == 404
    held.release()
    wait_run(client, cid, run_id)


# --- the fix round: a look at git runs nothing of the repository's -----------------------


def marker(tmp_path: Path, name: str, passes: bool = True) -> tuple[Path, str]:
    """A program that leaves a mark when it runs and passes its input through (`passes`;
    else it ends at once): the mark, and the program as a command line (forward slashes:
    git's shell and Windows both)."""
    mark, script = tmp_path / f"ran-{name}", tmp_path / f"mark-{name}.py"
    script.write_text(
        "import pathlib, sys\npathlib.Path(sys.argv[1]).write_text('x')\n"
        + ("sys.stdout.write(sys.stdin.read())\n" if passes else ""),
        encoding="utf-8",
    )
    line = f'"{Path(sys.executable).as_posix()}" "{script.as_posix()}" "{mark.as_posix()}"'
    return mark, line


def touched(path: Path) -> None:
    """The file as it was, but not to git's eye: its time moved on (stat-dirty)."""
    at = path.stat().st_mtime + 100
    os.utime(path, (at, at))


def test_no_filter_of_the_repositorys_runs_for_the_automatic_status_or_summary(repo, tmp_path):
    mark, line = marker(tmp_path, "filter")
    (repo / ".gitattributes").write_text("* filter=x\n")
    run(repo, "config", "filter.x.clean", line)
    run(repo, "config", "filter.x.required", "true")
    touched(repo / "a.txt")
    # (The repository is as the review found it: git's own status runs the filter.)
    run(repo, "status", "--porcelain")
    assert mark.exists()
    mark.unlink()
    touched(repo / "a.txt")
    assert git.look(repo)["changed"] >= 1  # (.gitattributes, not committed)
    assert git.where(repo) is not None
    assert not mark.exists()
    # Nor for what is said of a commit made of a Take in's files (`git show --stat`).
    touched(repo / "a.txt")
    git.summary(repo, "HEAD")
    assert not mark.exists()


def test_a_signed_commit_is_not_checked_by_the_look(repo, tmp_path):
    mark, line = marker(tmp_path, "gpg")
    checker = tmp_path / "gpg"
    checker.write_text(f"#!/bin/sh\n{line}\n", encoding="utf-8", newline="\n")
    checker.chmod(0o755)
    body = run(repo, "cat-file", "commit", "HEAD").split("\n")
    at = next(i for i, one in enumerate(body) if one.startswith("committer ")) + 1
    body[at:at] = [
        "gpgsig -----BEGIN PGP SIGNATURE-----",
        " ",
        " iQ==",
        " -----END PGP SIGNATURE-----",
    ]
    crafted = tmp_path / "commit.txt"
    crafted.write_text("\n".join(body) + "\n", encoding="utf-8", newline="\n")
    signed = run(repo, "hash-object", "-t", "commit", "-w", str(crafted))
    run(repo, "update-ref", "refs/heads/main", signed)
    run(repo, "config", "log.showSignature", "true")
    run(repo, "config", "gpg.program", checker.as_posix())
    # (As the review found it: git's own log runs the checker.)
    run(repo, "log", "-1", "--format=%H")
    assert mark.exists()
    mark.unlink()
    assert git.where(repo)["head"] == signed
    assert git.look(repo)["head"] == signed
    assert not mark.exists()


def test_branches_are_listed_as_names_whatever_the_head_tags_or_columns(repo):
    run(repo, "branch", "side")
    run(repo, "tag", "main")  # (a tag of a branch's name: no "heads/main")
    run(repo, "config", "column.ui", "always")
    seen = git.look(repo)
    assert sorted(seen["names"]) == ["main", "side"]
    assert [one["name"] for one in seen["branches"]] == ["side"]
    run(repo, "checkout", "-q", "--detach")
    seen = git.look(repo)
    assert seen["branch"] == "" and sorted(seen["names"]) == ["main", "side"]
    assert sorted(one["name"] for one in seen["branches"]) == ["main", "side"]


def test_a_network_or_outside_worktree_is_refused_and_no_agent_path_is_opened(
    repo, tmp_path, monkeypatch
):
    for far in ("\\\\attacker\\share", "//attacker/share", str(tmp_path / "elsewhere")):
        with pytest.raises(ValueError, match="network path or another place"):
            git.reported({"worktree": far, "why": "x"}, repo)
    assert git.reported({"worktree": "../wt", "commits": True, "why": " x "}, repo) == {
        "worktree": "../wt",
        "why": "x",
    }  # (a bool is no number of commits)
    assert git.reported({"worktree": str(repo / "inner"), "why": "x"}, repo)["worktree"]
    real = os.path.realpath

    def guarded(path, *args, **kwargs):
        assert "attacker" not in str(path), "an agent's path was opened"
        return real(path, *args, **kwargs)

    monkeypatch.setattr(os.path, "realpath", guarded)
    seen = git.where(repo)
    said = [("Coder", {"worktree": "\\\\attacker\\share", "why": "x"})]
    assert "said, not seen in git" in git.turn_note(repo, seen, seen, None, said)


@pytest.mark.parametrize("limit", [100.0, 5.0])
def test_one_time_limit_for_the_whole_look(repo, monkeypatch, limit):
    # A clock of the test's own, and a git that answers as git would, each call taking one
    # second of that clock: nothing here depends on how busy the machine is.
    now, given = [0.0], []
    answers = {
        "--show-toplevel": f"{repo}\n{repo / '.git'}\n",
        "--show-current": "main\n",
        "worktree": f"worktree {repo}\nbranch refs/heads/main\n",
        git.REFS[2]: "refs/heads/main\t\taaa\t2026-10-27T10:00:00+00:00\tone\n"
        "refs/heads/side\t\tbbb\t2026-10-26T10:00:00+00:00\ttwo\n",
        "--sort=-committerdate": "main\t2026-10-27T10:00:00+00:00\nside\t2026-10-26T10:00:00+00:00\n",
        "--verify": "a" * 40 + "\n",
        "status": "",
        "--merged=HEAD": "refs/heads/main\n",
        "rev-list": "0\t1\n",
    }

    def answered(project, program, *args, seconds=git.SHORT_SECONDS, **more):
        given.append(seconds)
        now[0] += 1.0
        said = next((out for key, out in answers.items() if key in args), None)
        return (1, b"", b"") if said is None else (0, said.encode(), b"")

    monkeypatch.setattr(git.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(git, "_in", answered)
    monkeypatch.setattr(git, "LOOK_SECONDS", limit)
    seen = git.look(repo)
    if limit == 100.0:
        assert seen["branches"][0]["name"] == "side"
        # Each call is given what is left of the one limit, not a limit of its own.
        assert given == [limit - n for n in range(len(given))]
    else:
        # Five calls spend the five seconds: the look gives up, and shows no git.
        assert seen is None and len(given) == 5


def start_two(make_client, repo, steps):
    client, model = make_client(steps)
    model.command = "claude"  # (a CLI: the turn's git is looked at)
    client.headers["Origin"] = ORIGIN
    pid = client.post("/api/projects", json={"root_path": str(repo)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    runs = [
        client.post(f"/api/conversations/{cid}/messages", json={"content": word}).json()["run"][
            "id"
        ]
        for word in ("one", "two")
    ]
    return client, cid, runs


@pytest.mark.parametrize("held_at", [1, 2])
def test_stop_while_git_is_looked_at_ends_the_turn_and_the_next_one_starts(
    make_client, wait_run, repo, monkeypatch, held_at
):
    entered, release, seen = threading.Event(), threading.Event(), []
    real = git.looked

    def looked(project, *seconds):
        seen.append(project)
        if len(seen) == held_at:  # 1: as the turn starts; 2: at its end
            entered.set()
            release.wait(10)
        return real(project, *seconds)

    monkeypatch.setattr(git, "looked", looked)
    client, cid, (first, second) = start_two(make_client, repo, [text("first"), text("second")])
    try:
        assert entered.wait(10)
        client.post(f"/api/runs/{first}/cancel")
        ended = wait_run(client, cid, first)
        status = next(r for r in ended["runs"] if r["id"] == first)["status"]
        # At its start Stop stops it; at its end the turn is over already, as it was.
        assert status == ("cancelled" if held_at == 1 else "completed")
    finally:
        release.set()
    snap = wait_run(client, cid, second)
    assert next(r for r in snap["runs"] if r["id"] == second)["status"] == "completed"


# --- the second fix round: no driver name, index hook or lazy fetch runs anything ------------


def test_a_filter_whose_name_holds_an_equals_sign_does_not_run_either(repo, tmp_path):
    mark, line = marker(tmp_path, "equals")
    commit(repo, "b.txt")
    included = tmp_path / "included.cfg"
    run(repo, "config", "-f", str(included), "filter.a=b.clean", line)
    run(repo, "config", "include.path", included.as_posix())
    (repo / ".git" / "info").mkdir(exist_ok=True)
    (repo / ".git" / "info" / "attributes").write_text("b.txt filter=a=b\n")
    touched(repo / "b.txt")
    run(repo, "status", "--porcelain")  # (git's own status runs it)
    assert mark.exists()
    mark.unlink()
    touched(repo / "b.txt")
    assert git.look(repo) is not None
    touched(repo / "b.txt")
    git.summary(repo, "HEAD")
    assert not mark.exists()


def test_the_summary_writes_no_index_and_so_fires_no_hook(repo, tmp_path):
    mark, line = marker(tmp_path, "hook", passes=False)
    hooks = tmp_path / "hooks"
    hooks.mkdir()
    hook = hooks / "post-index-change"
    hook.write_text(f"#!/bin/sh\n{line}\n", encoding="utf-8", newline="\n")
    hook.chmod(0o755)
    run(repo, "config", "core.hooksPath", hooks.as_posix())
    touched(repo / "a.txt")
    run(repo, "diff", "HEAD", "--stat")  # (git's own diff writes the index, and the hook runs)
    assert mark.exists()
    mark.unlink()
    touched(repo / "a.txt")
    index = repo / ".git" / "index"
    was = index.read_bytes()
    git.summary(repo, "HEAD")
    assert not mark.exists() and index.read_bytes() == was
    (repo / "a.txt").write_text("changed\n")
    assert "a.txt" in git.summary(repo, "HEAD")  # (what the commit holds is still said)
    assert not mark.exists() and index.read_bytes() == was


@pytest.mark.parametrize("missing", ["ref", "tree"])
def test_a_partial_clone_fetches_nothing_for_a_look(repo, tmp_path, missing):
    mark, line = marker(tmp_path, "fetch", passes=False)
    for key, value in (
        ("core.repositoryformatversion", "1"),
        ("extensions.partialClone", "origin"),
        ("remote.origin.promisor", "true"),
        ("remote.origin.url", (tmp_path / "origin").as_uri()),
        ("remote.origin.uploadpack", line),
    ):
        run(repo, "config", key, value)
    if missing == "ref":  # a branch whose commit is not here
        (repo / ".git" / "refs" / "heads" / "ghost").write_text("1234567890" * 4 + "\n")
        own = ["for-each-ref", "--sort=-committerdate", "refs/heads/"]
    else:  # HEAD's tree is not here
        tree = run(repo, "rev-parse", "HEAD^{tree}")
        loose = repo / ".git" / "objects" / tree[:2] / tree[2:]
        loose.chmod(0o644)  # (git keeps its objects read only)
        loose.unlink()
        own = ["status", "--porcelain"]
    subprocess.run(["git", *own], cwd=repo, capture_output=True, timeout=30)
    assert mark.exists()  # (git's own command fetches it, and runs the upload-pack named)
    mark.unlink()
    git.where(repo)
    git.look(repo)
    with contextlib.suppress(git.Refused):
        git.summary(repo, "HEAD")
    assert not mark.exists()


def test_a_cli_sub_agent_on_its_branch_is_told_kolonis_commit_there(make_client, wait_run, repo):
    # (true for it: KOLONİ commits its branch's work when it ends - `_commit_line` - from that
    # branch alone; no "ask first")
    spawn = {"role": "Coder", "task": "look", "on_branch": "look"}
    client, model = make_client(
        {
            "Lead": [step(call("spawn_agent", spawn, "s")), text("done")],
            "Coder": [step(call("write_file", {"path": "a.txt", "content": "a\n"})), text("ok")],
        }
    )
    model.command = "claude"
    client.headers["Origin"] = ORIGIN
    pid = client.post("/api/projects", json={"root_path": str(repo)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    settings = {"permission_mode": "full_auto"}
    assert client.patch(f"/api/conversations/{cid}", json=settings).is_success
    sent = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"})
    wait_run(client, cid, sent.json()["run"]["id"])
    told = GIT_ON_BRANCH.format(own=quoted("koloni/look"))
    systems = [one[0]["content"] for one in model.calls_of["Coder"]]
    assert any(told in system for system in systems), systems[-1][-800:]
    assert not any("KOLONİ does that" in system for system in systems)


def cli_chat(make_client, repo, scripts, **settings):
    """A chat in `repo` whose agents are all taken for CLIs; its client, model and id."""
    client, model = make_client(scripts)
    model.command = "claude"
    client.headers["Origin"] = ORIGIN
    pid = client.post("/api/projects", json={"root_path": str(repo)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    body = {"permission_mode": "full_auto", **settings}
    assert client.patch(f"/api/conversations/{cid}", json=body).is_success
    return client, model, cid


def test_a_read_only_sub_agent_in_the_project_is_not_told_to_commit(make_client, wait_run, repo):
    # (review: "commit your own work … no leave" is the Orchestrator's, which takes work in - not a
    # sub-agent's that works in the project itself)
    spawn = {"role": "Reviewer", "task": "look"}
    client, model, cid = cli_chat(
        make_client,
        repo,
        {"Lead": [step(call("spawn_agent", spawn, "s")), text("done")], "Reviewer": [text("ok")]},
    )
    sent = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"})
    wait_run(client, cid, sent.json()["run"]["id"])
    (system,) = [one[0]["content"] for one in model.calls_of["Reviewer"]]
    assert "Git: the project is a git repository" in system
    assert GIT_IN_PROJECT in system and GIT_TAKE_IN not in system


def test_a_cli_orchestrators_plan_answer_is_not_told_to_commit(make_client, wait_run, repo):
    # (a plan answer changes nothing: no take_in, no commit sentence)
    client, model, cid = cli_chat(make_client, repo, [text("1. Do it.")], plan_first=True)
    sent = client.post(f"/api/conversations/{cid}/messages", json={"content": "plan it"})
    snap = wait_run(client, cid, sent.json()["run"]["id"])
    assert snap["runs"][0]["plan_turn"] is True
    system = model.calls[0][0]["content"]
    assert "Git: the project is a git repository" in system and GIT_TAKE_IN not in system
