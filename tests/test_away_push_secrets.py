"""S1's review, a night's job on its branch (HIGH-1, MEDIUM-3): an MCP server's value no secret's
name holds (`NODE_ENV=production`, `HOME`, an address) and a value that reads as a word
(`not-needed`) stop and delete nothing; a real token is left out of KOLONİ's commit - the rest of
the work goes on, and the row and the chat say which file -; a secret in a file's name never goes
up. Nothing of a job's work is ever deleted for a secret KOLONİ knows."""

import asyncio
import sys
from types import SimpleNamespace

import pytest

from app import git
from app.agent.away_branch_mixin import AwayBranchMixin, _push_words
from app.db.models import McpServer
from app.llm import raw
from app.nights.away_branch import titled
from app.shell import secret_set
from tests.test_agent_writes import write
from tests.test_away_branch_scenarios import (
    ONE,
    name_of,
    origin_of,
    repo,  # noqa: F401  (a fixture)
)
from tests.test_away_push import push, row_now
from tests.test_away_scenarios import ended, evening, go_away
from tests.test_away_waiting import waiting
from tests.test_chat_flow import text
from tests.test_git_view import run
from tests.test_take_in_scenarios import needs_git

pytestmark = needs_git
TOKEN = "tok-0123456789abcdef-mcp-value"


def night(make_client, wait_run, repo, steps, env, before=True, plan=ONE):
    """An Away night in `repo` with an origin whose one job plays `steps`, an MCP server with `env`
    saved before it (or, not `before`, after it), `plan` the Scout's: (client, the night, the job,
    its push row, origin)."""
    origin = origin_of(repo)
    client, _model, pid, cid, run_id = evening(
        make_client,
        repo,
        steps,
        plan=plan,
        check_command=f"{sys.executable} check.py",
        lead_work="itself",
    )
    wait_run(client, cid, run_id)

    def saved():
        with client.app.state.session_factory() as session:
            session.add(McpServer(name="srv", command=["some-mcp"], env=env))
            session.commit()
        raw.read_again()

    if before:
        saved()
    assert go_away(client, cid).status_code == 200
    done = ended(client, pid)
    if not before:
        saved()
    rows = [one for one in waiting(client, done["id"]) if one["kind"] == "push"]
    return client, done, done["jobs"][0], (rows or [None])[0], origin


def ran(client, done, row):
    """Run on a push row, Run anyway past what it notes: the row after."""
    answered = push(client, done, row)
    if answered.status_code == 409:
        answered = push(client, done, row, seen=answered.json()["detail"]["notes"])
    assert answered.status_code == 200, answered.text
    return row_now(client, done)


def at_origin(origin, job) -> str:
    """Every path and content of the job's branch on origin."""
    ref = f"refs/heads/{name_of(job)}"
    return run(origin, "ls-tree", "-r", "--name-only", ref) + run(origin, "log", "-p", ref)


TITLE = "zz152 A1 push [x](http://evil.example/t) @octocat `tick` <b>b</b>\x1b[31m\u202e"


def test_a_task_name_mentions_nobody_in_what_goes_up():
    # (R2: the Scout writes task names - a mention there would reach a stranger on GitHub)
    said = titled(TITLE)
    assert "@\u200doctocat" in said and "@octocat" not in said
    assert not any(ord(ch) < 32 or ch == "\u202e" for ch in said)
    assert said.startswith("zz152 A1 push [x](http://evil.example/t) @") and "`tick`" in said


@pytest.mark.parametrize("secrets", [["abc12345", "xyzabc12345"], ["abc12345", "xyzabc12"]])
def test_a_task_name_holding_two_secrets_that_overlap_goes_up_with_nothing_of_either(secrets):
    # (a turn's first, KOLONİ's after: `copy.every_secret`'s order, not by length)
    assert titled("greet xyzabc12345 now", secrets) == "greet *** now"


@pytest.mark.parametrize("secrets", [["abc12345", "xyzabc12345"], ["abc12345", "xyzabc12"]])
def test_a_jobs_notes_holding_two_secrets_that_overlap_go_up_with_nothing_of_either(
    monkeypatch, secrets
):
    # (its pull request's words: the environment's secrets first, KOLONİ's after)
    monkeypatch.setattr(secret_set, "checked", lambda given=(): secrets)
    said = _push_words("greet xyzabc12345", "Coder", "notes xyzabc12345 end")
    assert (said["title"], said["notes"]) == ("greet ***", "notes *** end")


@pytest.mark.parametrize("secrets", [["abc12345", "xyzabc12345"], ["abc12345", "xyzabc12"]])
def test_a_changed_files_name_holding_two_secrets_that_overlap_goes_up_with_nothing_of_either(
    monkeypatch, tmp_path, secrets
):
    # (its pull request's body: the list of the files it changed)
    bodies = []
    monkeypatch.setattr(git, "pr_ready", lambda project: ("owner/repo", None))
    monkeypatch.setattr(git, "open_pr", lambda *args: bodies.append(args[5]) or "https://x/pull/1")
    copy = SimpleNamespace(every_secret=lambda: secrets, branch="koloni/one-3f2a", project=tmp_path)
    look = {"files": {"src/xyzabc12345.py": "A"}, "into": "main"}
    what = {"title": "one", "name": "Coder", "notes": ""}
    runner = SimpleNamespace(settings=SimpleNamespace(runtime_root=tmp_path))
    done = asyncio.run(AwayBranchMixin._push_pr(runner, copy, look, {}, what, "0" * 40))
    (body,) = bodies
    assert done["state"] == "pull_request" and "src/***.py (A)" in body, body
    assert "xyz" not in body and "345" not in body, body


def test_a_secret_where_the_jobs_commit_subject_is_cut_is_masked_whole(
    make_client, wait_run, repo, monkeypatch
):
    # (masked, then cut at 72 characters: its head went into the job's commit before)
    monkeypatch.setenv("NIGHT_TOKEN", TOKEN)
    plan = {"jobs": [{"title": "t" * 60 + " " + TOKEN}], "kept_out": []}
    steps = [write("out.txt", "work\n", "w1"), text("one done")]
    night(make_client, wait_run, repo, steps, {}, plan=plan)
    (branch,) = run(repo, "for-each-ref", "--format=%(refname:short)", "refs/heads/koloni/").split()
    subject = run(repo, "log", "-1", "--format=%s", branch)
    assert TOKEN[:8] not in subject and "t" * 60 in subject, subject


def test_a_branch_never_takes_its_name_from_a_title_that_holds_a_secret(monkeypatch):
    # (0.1.10: a task's title that began with a secret put its head into the branch's name - and
    # the name goes to origin with its push)
    monkeypatch.setenv("NIGHT_TOKEN", TOKEN)
    assert git.task_branch(f"{TOKEN} rotate it", "c0ffee00") == "task-c0ff"
    assert git.task_branch(f"rotate {TOKEN}", "c0ffee00") == "task-c0ff"
    # (W-1's re-review: in another case, or spelt as a branch's name spells it)
    assert git.task_branch(f"{TOKEN.upper()} now", "c0ffee00") == "task-c0ff"
    assert git.task_branch(TOKEN.replace("-", " ") + " now", "c0ffee00") == "task-c0ff"
    assert git.task_branch("ghp_" + "A1" * 18 + " leaked", "c0ffee00") == "task-c0ff"
    assert git.task_branch("Rotate the key", "c0ffee00") == "rotate-the-key-c0ff"
