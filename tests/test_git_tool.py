"""The Orchestrator's `git` tool (0.1.11): one action a call, each that changes something held as a
command is - the line KOLONİ writes for it on a card at Ask, local ones unasked at Auto-edit, a
push to main asked at every level - and done by Source Control's engine. What no word opens: a
secret is not staged, committed or pushed by it. Real git, a remote that is a folder; no model."""

import json
import subprocess
import sys

import pytest
from sqlalchemy import select

from app import git
from app.agent.git_tool_mixin import THE_USERS
from app.db.models import Command
from tests.test_agent_writes import wait_status
from tests.test_background_spawn import tool_result
from tests.test_chat_flow import text
from tests.test_claim_scenarios import setup
from tests.test_dal_takim import repo  # noqa: F401  (a fixture)
from tests.test_git_view import run
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import needs_git

pytestmark = needs_git


def acts(*actions):
    """The Orchestrator's script: one `git` call a step (ids g1, g2, ...), then its answer."""
    return {
        "Lead": [
            *(step(call("git", action, f"g{at}")) for at, action in enumerate(actions, 1)),
            text("done"),
        ]
    }


def told(model, at):
    return tool_result(model.calls_of["Lead"][at], f"g{at}")


def commands(client):
    with client.app.state.session_factory() as session:
        rows = session.scalars(select(Command).order_by(Command.created_at, Command.id))
        return [(row.command, row.status, row.exit_code, row.origin) for row in rows]


def offered(model):
    return [[tool["function"]["name"] for tool in tools or []] for tools in model.tool_args]


@pytest.fixture
def origin(repo, tmp_path):  # noqa: F811
    bare = tmp_path / "origin.git"
    run(tmp_path, "init", "-q", "--bare", "-b", "main", str(bare))
    run(repo, "remote", "add", "origin", str(bare))
    run(repo, "push", "-q", "-u", "origin", "main")
    return bare


def test_status_reads_the_repository_and_asks_nobody(make_client, wait_run, repo):  # noqa: F811
    (repo / "a.txt").write_text("changed\n")
    (repo / "new.txt").write_text("new\n")
    (repo / ".env").write_text("TOKEN=made-up\n")
    client, model, cid, run_id = setup(
        make_client, repo, acts({"action": "status"}), permission_mode="ask"
    )
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
    said = told(model, 1)
    assert said.startswith("On main, on no remote yet.")
    assert "Changed, not staged (1):\n  M a.txt" in said
    assert "  ? .env (a secret by its name)" in said and "  ? new.txt" in said
    assert commands(client) == []


def test_at_ask_each_action_is_a_card_with_the_line_koloni_wrote(make_client, wait_run, repo):  # noqa: F811
    (repo / "new file.txt").write_text("new\n")
    client, model, cid, run_id = setup(
        make_client,
        repo,
        acts(
            {"action": "stage", "paths": ["new file.txt"]},
            {"action": "commit", "message": "Add a file; rm -rf / `whoami` $(id)\n\nAnd why."},
        ),
        permission_mode="ask",
    )
    snap = wait_status(client, cid, "waiting_approval")
    (card,) = snap["commands"]
    assert (card["command"], card["status"], card["cwd"]) == (
        "git add -- 'new file.txt'",
        "proposed",
        ".",
    )
    assert git.state(repo)["staged"] == []  # (nothing is done before the yes)
    client.post(f"/api/commands/{card['id']}/approve", json={})
    snap = wait_status(client, cid, "waiting_approval")
    card = snap["commands"][-1]
    # (the message's first line, what could read as anything but text taken out: shown, not run)
    assert card["command"] == "git commit -m 'Add a file; rm -rf / ?whoami? ?(id)'"
    client.post(f"/api/commands/{card['id']}/approve", json={})
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
    assert told(model, 1) == "Staged 1: new file.txt"
    assert told(model, 2).startswith("Committed ")
    # the whole message is the commit's, as given
    assert run(repo, "log", "-1", "--format=%B").strip() == (
        "Add a file; rm -rf / `whoami` $(id)\n\nAnd why."
    )
    assert [(status, code, by) for _line, status, code, by in commands(client)] == [
        ("exited", 0, "koloni"),
        ("exited", 0, "koloni"),
    ]


def test_a_no_on_the_card_does_nothing_and_the_orchestrator_is_told(make_client, wait_run, repo):  # noqa: F811
    (repo / "new.txt").write_text("new\n")
    client, model, cid, run_id = setup(
        make_client, repo, acts({"action": "stage", "paths": ["new.txt"]}), permission_mode="ask"
    )
    card = wait_status(client, cid, "waiting_approval")["commands"][0]
    client.post(f"/api/commands/{card['id']}/reject", json={})
    snap = wait_run(client, cid, run_id)
    assert git.state(repo)["staged"] == []
    assert "rejected" in told(model, 1)
    (done,) = [one for one in snap["tool_calls"] if one["name"] == "git"]
    assert done["status"] == "denied"


def test_at_auto_edit_what_stays_on_the_machine_is_not_asked_and_a_push_is(
    make_client,
    wait_run,
    repo,  # noqa: F811
    origin,
):
    run(repo, "switch", "-q", "-c", "feat/halve")
    (repo / "new.txt").write_text("new\n")
    client, model, cid, run_id = setup(
        make_client,
        repo,
        acts(
            {"action": "stage", "paths": ["new.txt"]},
            {"action": "commit", "message": "Add new", "signoff": True},
            {"action": "push", "publish": True},
        ),
        permission_mode="auto_edit",
    )
    snap = wait_status(client, cid, "waiting_approval")
    assert [(one["command"], one["status"]) for one in snap["commands"]] == [
        ("git add -- new.txt", "exited"),
        ("git commit --signoff -m 'Add new'", "exited"),
        ("git push -u origin feat/halve", "proposed"),
    ]
    assert "feat/halve" not in run(origin, "branch", "--list")
    client.post(f"/api/commands/{snap['commands'][-1]['id']}/approve", json={})
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
    assert run(origin, "rev-parse", "feat/halve") == run(repo, "rev-parse", "HEAD")
    assert "Signed-off-by: The User" in run(repo, "log", "-1", "--format=%b")


def test_a_push_to_main_is_asked_about_at_full_auto_too(make_client, wait_run, repo, origin):  # noqa: F811
    (repo / "a.txt").write_text("changed\n")
    run(repo, "commit", "-q", "-am", "mine")
    client, model, cid, run_id = setup(make_client, repo, acts({"action": "push"}))
    card = wait_status(client, cid, "waiting_approval")["commands"][0]
    assert (card["command"], card["status"]) == ("git push origin main", "proposed")
    assert run(origin, "rev-parse", "main") != run(repo, "rev-parse", "HEAD")
    client.post(f"/api/commands/{card['id']}/reject", json={})
    wait_run(client, cid, run_id)
    assert run(origin, "rev-parse", "main") != run(repo, "rev-parse", "HEAD")


def test_a_push_that_goes_to_a_branch_of_another_name_is_asked_about_at_full_auto_too(
    make_client,
    wait_run,
    repo,  # noqa: F811
    origin,
):
    run(repo, "push", "-q", "origin", "main:develop")
    run(repo, "fetch", "-q", "origin")
    run(repo, "switch", "-q", "-c", "feature", "--track", "origin/develop")
    (repo / "a.txt").write_text("changed\n")
    run(repo, "commit", "-q", "-am", "mine")
    client, model, cid, run_id = setup(make_client, repo, acts({"action": "push"}))
    card = wait_status(client, cid, "waiting_approval")["commands"][0]
    assert (card["command"], card["status"]) == ("git push origin feature:develop", "proposed")
    client.post(f"/api/commands/{card['id']}/approve", json={})
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
    assert run(origin, "rev-parse", "develop") == run(repo, "rev-parse", "HEAD")


def test_a_secret_is_not_staged_committed_or_pushed_by_the_tool(
    make_client, wait_run, repo, origin
):  # noqa: F811
    run(repo, "switch", "-q", "-c", "feat/keys")
    (repo / ".env").write_text("TOKEN=made-up\n")
    (repo / "plain.txt").write_text("plain\n")
    client, model, cid, run_id = setup(
        make_client, repo, acts({"action": "stage", "paths": [".env", "plain.txt"]})
    )
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
    assert told(model, 1).startswith("Staged 1: plain.txt\nLeft out")
    assert THE_USERS in told(model, 1)
    assert [one["path"] for one in git.state(repo)["staged"]] == ["plain.txt"]
    # The user staged the secret themselves (or an agent's command did): no commit by the tool.
    subprocess.run(["git", "add", "-f", ".env"], cwd=repo, check=True)
    client, model, cid, run_id = setup(
        make_client, repo, acts({"action": "commit", "message": "with a secret staged"})
    )
    wait_run(client, cid, run_id)
    assert "a secret by its name is staged (.env)" in told(model, 1)
    assert run(repo, "rev-parse", "HEAD") == run(repo, "rev-parse", "main")
    # Committed by the user: the tool does not push what brings it in - and asks nobody to.
    run(repo, "commit", "-q", "-m", "the user's own commit of it")
    client, model, cid, run_id = setup(make_client, repo, acts({"action": "push", "publish": True}))
    wait_run(client, cid, run_id)
    assert "bring in a secret by its name (.env)" in told(model, 1)
    assert "feat/keys" not in run(origin, "branch", "--list")
    assert not any("push" in line for line, *_rest in commands(client))  # (nobody was asked)


def test_what_git_refuses_fails_the_call_in_its_words_and_is_on_record(make_client, wait_run, repo):  # noqa: F811
    client, model, cid, run_id = setup(
        make_client,
        repo,
        acts(
            {"action": "commit", "message": "nothing is staged"},
            {"action": "stage", "paths": ["--force", "../out.txt"]},
            {"action": "push"},
            {"action": "sideways"},
        ),
    )
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed"
    assert told(model, 1) == git.NOTHING_STAGED
    assert git.NOT_A_PATH in told(model, 2)
    assert git.NO_REMOTE in told(model, 3)
    assert "action: one of status, stage" in told(model, 4)
    assert commands(client)[0] == ("git commit -m 'nothing is staged'", "exited", 1, "koloni")


def test_only_the_orchestrator_of_a_repository_is_given_the_tool(
    make_client,
    wait_run,
    repo,  # noqa: F811
    tmp_path,
):
    client, model, cid, run_id = setup(make_client, repo, acts({"action": "status"}))
    wait_run(client, cid, run_id)
    assert all("git" in one for one in offered(model))
    plain = tmp_path / "plain"
    plain.mkdir()
    client, model, cid, run_id = setup(make_client, plain, acts({"action": "status"}))
    wait_run(client, cid, run_id)
    assert not any("git" in one for one in offered(model))
    assert "unknown tool" in told(model, 1) or "not available" in told(model, 1)


# --- pull_request ------------------------------------------------------------------------------

FAKE_GH = """import json, os, sys
args = sys.argv[1:]
with open(os.environ["FAKE_GH_LOG"], "a", encoding="utf-8") as f:
    f.write(json.dumps(args) + "\\n")
if args[:2] == ["auth", "status"]:
    sys.exit(0)
if args[:2] == ["repo", "view"]:
    print("owner/repo")
    sys.exit(0)
if args[:2] == ["pr", "create"]:
    print("https://github.com/owner/repo/pull/7")
    sys.exit(0)
sys.exit(2)
"""


@pytest.fixture
def on_github(repo, tmp_path, monkeypatch):  # noqa: F811
    """A stand-in gh (never the network), an origin on github.com, and the branch feat/halve as
    if it were pushed there: the gh log's path."""
    fake = tmp_path / "fake_gh.py"
    fake.write_text(FAKE_GH)
    log = tmp_path / "gh.log"
    monkeypatch.setattr(git, "gh", lambda: [sys.executable, str(fake)])
    monkeypatch.setenv("FAKE_GH_LOG", str(log))
    run(repo, "remote", "add", "origin", "https://github.com/owner/repo.git")
    run(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    run(repo, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
    run(repo, "switch", "-q", "-c", "feat/halve")
    (repo / "a.txt").write_text("halved\n")
    run(repo, "commit", "-q", "-am", "Add halve")
    run(repo, "update-ref", "refs/remotes/origin/feat/halve", "HEAD")
    run(repo, "config", "branch.feat/halve.remote", "origin")
    run(repo, "config", "branch.feat/halve.merge", "refs/heads/feat/halve")
    return log


def gh_calls(log):
    return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []


def test_a_pull_request_is_a_card_at_ask_and_opened_with_the_users_gh(
    make_client,
    wait_run,
    repo,  # noqa: F811
    on_github,
):
    body = "What it does.\n\n`rm -rf /` is only text here."
    client, model, cid, run_id = setup(
        make_client,
        repo,
        acts({"action": "pull_request", "title": "Add  halve(x)\n", "body": body}),
        permission_mode="ask",
    )
    card = wait_status(client, cid, "waiting_approval")["commands"][0]
    assert card["command"] == "gh pr create --head feat/halve --base main --title 'Add halve(x)'"
    assert not [one for one in gh_calls(on_github) if one[:2] == ["pr", "create"]]
    client.post(f"/api/commands/{card['id']}/approve", json={})
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
    assert told(model, 1) == "Opened https://github.com/owner/repo/pull/7"
    (made,) = [one for one in gh_calls(on_github) if one[:2] == ["pr", "create"]]
    assert made[2:6] == [
        "--repo=owner/repo",
        "--head=feat/halve",
        "--base=main",
        "--title=Add halve(x)",
    ]
    assert made[6].startswith("--body-file=")  # (the body from a file: never a word of a line)


def test_no_pull_request_of_what_is_not_pushed_or_goes_nowhere(
    make_client,
    wait_run,
    repo,  # noqa: F811
    on_github,
):
    (repo / "a.txt").write_text("one more\n")
    run(repo, "commit", "-q", "-am", "not pushed yet")
    client, model, cid, run_id = setup(
        make_client,
        repo,
        acts(
            {"action": "pull_request", "title": "Add halve(x)"},
            {"action": "pull_request", "title": ""},
            {"action": "pull_request", "title": "x", "into": "--repo=evil/other"},
            {"action": "pull_request", "title": "x", "into": "feat/halve"},
        ),
    )
    wait_run(client, cid, run_id)
    assert "push it first" in told(model, 1)
    assert "title: the pull request's title" in told(model, 2)
    run(repo, "update-ref", "refs/remotes/origin/feat/halve", "HEAD")
    client, model, cid, run_id = setup(
        make_client,
        repo,
        acts(
            {"action": "pull_request", "title": "x", "into": "--repo=evil/other"},
            {"action": "pull_request", "title": "x", "into": "feat/halve"},
        ),
    )
    wait_run(client, cid, run_id)
    assert "into: the branch the pull request asks to go into" in told(model, 1)
    assert "into itself" in told(model, 2)
    assert not [one for one in gh_calls(on_github) if one[:2] == ["pr", "create"]]
