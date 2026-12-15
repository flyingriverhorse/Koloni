"""S1 and its review (MEDIUM-2), a team's branch: what KOLONİ commits on it and pushes with a pull
request is looked at for one set of secrets (`secret_set.checked`) - the turn's, the environment's
and those KOLONİ keeps (`raw.known`), and the token or password each holds alone (M-B). KOLONİ's own
commit leaves a file holding one out, the card says why, and the rest goes as the pull request; one
KOLONİ cannot read as a secret by its name - an ordinary MCP value - stays readable in a kept
reason (L-2)."""

import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest

from app import git
from app.agent import NAMED_HELD, PR_NAMED_SECRET, AgentRunner, merge, take_in_gates
from app.agent.take_in_texts import HELD_CARD, SECRET_CARD
from app.db.models import McpServer
from app.git.pr_words import origin_name, team_pr_body, titled
from app.judge import masking
from app.llm import raw
from app.shell import secret_set
from app.shell.commands import OutputMask
from tests.conftest import Gate
from tests.test_agent_writes import write
from tests.test_chat_flow import text
from tests.test_claim_scenarios import write as write_file  # (as a call: `step`)
from tests.test_dal_takim import (
    gh_calls,
    github,  # noqa: F401  (a fixture)
    on_branch,
    own_test,
    pr_run,
    pushed_main,
    repo,  # noqa: F401  (a fixture)
    run,
)
from tests.test_outlive_scenarios import until_true
from tests.test_parallel import until
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import (
    CHECK,
    LINES,
    LONG,
    card,
    edit,
    needs_git,
    root_runs,
    start,
)


@pytest.fixture(autouse=True)
def take_in_on(monkeypatch):
    monkeypatch.setattr(take_in_gates, "ON", True)


pytestmark = needs_git
KEY = "sk-saved-provider-key-0123456789abcdef"
PASSED = "pv-0123456789abcdef-passed"
TOKEN = "tok-0123456789abcdef-mcp-value"


def clicked(client, cid):
    """The user's Merge on the kept card of a pull-request project's branch (0.1.14: its work waits
    there; the click opens the pull request): the card as the click left it."""
    merge = card(client, cid, "kept")
    done = client.post(f"/api/merges/{merge['id']}/approve")
    if done.status_code == 409:  # (a card that held a file back asks once more, `HELD_CARD`)
        assert done.json()["detail"] == HELD_CARD.format(n=1), done.text
        done = client.post(f"/api/merges/{merge['id']}/approve")
    assert done.status_code == 200, done.text
    return done.json()


def left_out_of_the_pull_request(make_client, repo, bare, secret):
    """A Coder writes `secret` into keys.txt beside its work, which goes as a pull request: what
    went up to `bare`, once its card said the file was left out."""
    client, cid, _run_id = pr_run(
        make_client,
        repo,
        lambda: pushed_main(repo),
        tests=[write("keys.txt", f"k = {secret}\n", "w2"), own_test("TWO-agent")],
    )
    until(client, cid, lambda s: "holds a secret KOLONİ knows" in str(s["merges"]), timeout=LONG)
    clicked(client, cid)
    until(client, cid, lambda _s: run(bare, "for-each-ref", "refs/heads/koloni/"), timeout=LONG)
    return run(bare, "log", "--all", "-p")


def test_a_secret_koloni_knows_never_goes_up_with_a_teams_pull_request(
    make_client, repo, github, monkeypatch
):
    bare, _log = github
    monkeypatch.setattr(raw, "_known", lambda fresh=False: raw.spellings([KEY]))
    pushed = left_out_of_the_pull_request(make_client, repo, bare, KEY)
    assert KEY not in pushed and "TWO-agent" in pushed


def test_an_environment_secret_never_goes_up_with_a_teams_pull_request(
    make_client, repo, github, monkeypatch
):
    # (MEDIUM-2: what a project passes to its commands - pass_env - is of the environment)
    bare, _log = github
    monkeypatch.setenv("DEPLOY_TOKEN", PASSED)
    pushed = left_out_of_the_pull_request(make_client, repo, bare, PASSED)
    assert PASSED not in pushed and "TWO-agent" in pushed


def test_a_word_in_the_environment_leaves_nothing_out(client, monkeypatch):
    # (M-B: pass_env=NODE_ENV, NODE_ENV=production - config.py was left out of the commit)
    monkeypatch.setenv("NODE_ENV", "production")
    raw.read_again()
    assert "production" not in secret_set.checked()


@pytest.fixture
def environment(monkeypatch):
    """The process's environment as given; nothing KOLONİ keeps."""

    def use(env):
        monkeypatch.setattr(secret_set.os, "environ", dict(env))
        monkeypatch.setattr(raw, "known", lambda: [])

    return use


def left_out(tmp_path, text, secrets) -> bool:
    """Whether KOLONİ's own commit leaves a file holding `text` out, `secrets` checked."""
    (tmp_path / "f.txt").write_text(text, encoding="utf-8")
    copy = SimpleNamespace(
        here=lambda path: tmp_path / path, every_secret=lambda: secrets, secrets=lambda: []
    )
    return bool(merge._secret_in(copy, "f.txt", True))


def test_an_addresss_password_and_a_token_in_a_longer_value_are_checked_alone(
    environment, tmp_path
):
    # (M-B: only the whole value was - a settings.py with the password, an .npmrc with the token
    # went into the commit)
    token = "ghp_" + "Q1" * 18
    environment(
        {
            "DATABASE_URL": "postgres://app:Sup3rS3cret%21@db:5432/app",
            "GIT_REMOTE": f"https://x-access-token:{token}@github.com/o/r.git",
            "LOCAL_DB": "postgres://postgres:postgres@db:5432/app",
        }
    )
    got = secret_set.checked()
    assert {"Sup3rS3cret%21", "Sup3rS3cret!", token} <= set(got)
    assert "postgres://postgres:postgres@db:5432/app" in got and "postgres" not in got
    assert left_out(tmp_path, "DATABASES = {'PASSWORD': 'Sup3rS3cret!', 'HOST': 'x'}\n", got)
    assert left_out(tmp_path, f"//npm.pkg.github.com/:_authToken={token}\n", got)
    assert not left_out(tmp_path, "psycopg2-binary  # the driver\n", got)


def test_a_token_in_an_mcp_servers_value_is_checked_alone(client):
    token = "ghp_" + "Z9" * 18
    with client.app.state.session_factory() as session:
        session.add(McpServer(name="srv", command=["x"], env={"ARGS": f"--token {token} -v"}))
        session.commit()
    raw.read_again()
    assert token in secret_set.checked()


def test_a_word_under_a_secrets_name_stays_a_secret(environment, tmp_path):
    # (the user's decision: `POSTGRES_PASSWORD=postgres` - a file holding it is left out of
    # KOLONİ's commit, never deleted; an ordinary value by an ordinary name is no secret)
    environment({"POSTGRES_PASSWORD": "postgres", "NODE_ENV": "production"})
    got = secret_set.checked()
    assert "postgres" in got and "production" not in got
    assert left_out(tmp_path, "psycopg2-binary  # postgresql driver\n", got)


@pytest.mark.parametrize(
    "token",
    [
        "glpat-" + "a1" * 10,
        "AIza" + "B" * 35,
        "hf_" + "Cc1" * 12,
        "npm_" + "Dd1" * 12,
        "sk_live_" + "Ee1" * 8,
    ],
)
def test_more_tokens_are_known_by_their_shape(token):
    # (GitLab's, Google's, Hugging Face's, npm's and Stripe's: masked, and checked by any name)
    assert OutputMask([]).hide(f"use {token} now") == f"use {raw.HIDDEN} now"
    assert secret_set.values({"SOME_SETTING": f"x={token}"}) == [f"x={token}", token]


def test_a_secrets_shape_is_checked_whatever_its_name(client, monkeypatch):
    # (M-B: GH=ghp_…, a DATABASE_URL with its password, GH_PAT, MY_TOKEN_FILE=ghp_…)
    ghp, pat, address = "ghp_" + "H" * 36, "ghp_" + "D" * 36, "postgresql://u:p4ssw0rd@db/x"
    with client.app.state.session_factory() as session:
        session.add(McpServer(name="db", command=["x"], env={"GH": ghp, "DATABASE_URL": address}))
        session.add(
            McpServer(name="web", command=["x"], env={"API_BASE": "https://api.github.com"})
        )
        session.commit()
    raw.read_again()
    assert {ghp, address} <= set(raw.known())
    assert "https://api.github.com" not in raw.known()
    assert secret_set.values({"GH_PAT": pat, "MY_TOKEN_FILE": ghp, "NODE_ENV": "production"}) == [
        pat,
        ghp,
    ]


def test_claude_codes_token_is_a_secret_and_its_other_handles_are_not():
    # (M-A: HANDLE holds CLAUDE_CODE_.*, which dropped CLAUDE_CODE_OAUTH_TOKEN)
    token = "sk-ant-oat01-" + "A" * 30
    env = {
        "CLAUDE_CODE_OAUTH_TOKEN": token,
        "CLAUDE_CODE_ENTRYPOINT": "cli-entrypoint",
        "VSCODE_GIT_ASKPASS_NONCE": "n0nce-" + "C" * 20,
    }
    assert secret_set.values(env) == [token]


def test_a_teams_pull_request_body_fences_what_an_agent_wrote():
    # (L-3: its notes went in as they were - an @mention or "Fixes #1" there acted on GitHub; the
    # check and the role's name too)
    check = "`x`` @me Fixes #3`: passed"
    body = team_pr_body("t", "Co`der @me", "koloni/x", {"a.py": "M"}, check, "Fixes #1 @me", [])
    assert "```\nFixes #1 @me\n```" in body and "```\na.py (M)\n```" in body
    assert f"```\n{check}\n```" in body and "### `` Co`der @me ``'s notes" in body
    assert (
        titled("Fixes #12, closes o/r#3 - see #5") == "Fixes #\u200d12, closes o/r#\u200d3 - see #5"
    )


def test_a_secret_where_the_notes_are_cut_is_masked_whole():
    # (masked, then cut: its head went up before)
    secret = "tok-0123456789abcdef-notes"
    body = team_pr_body("t", "Coder", "koloni/x", {}, "c", "n" * 3990 + secret, [secret])
    assert secret[:8] not in body and body.count(raw.HIDDEN) == 1


@pytest.mark.parametrize(
    ("said", "shown"),
    [
        ("Fixes https://github.com/o/r/issues/8", "Fixes https://github.com/o/r/issues/\u200d8"),
        ("Fixes GH-9", "Fixes GH-\u200d9"),
        ("_fixes #10", "_fixes #\u200d10"),
        ("fixes\t#11", "fixes#\u200d11"),
        ("Closes\u00a0#16", "Closes\u00a0#\u200d16"),
        ("fix #1\u200b7", "fix #\u200d17"),
        ("prefixes #3, see #5", "prefixes #3, see #5"),
    ],
)
def test_no_closing_keyword_closes_an_issue(said, shown):
    # (L-3's review: an issue's link, GH-9, a keyword after `_`, a tab dropped - `fixes#11`)
    assert titled(said) == shown


def test_an_ordinary_mcp_value_stays_readable_in_a_kept_reason(client):
    # (L-2: masked where text is shown - the raw stream -, never in a reason KOLONİ keeps)
    with client.app.state.session_factory() as session:
        session.add(McpServer(name="srv", command=["x"], env={"NODE_ENV": "production"}))
        session.add(McpServer(name="gh", command=["x"], env={"GITHUB_TOKEN": TOKEN}))
        session.commit()
    raw.read_again()
    assert masking.masked("deploy to production") == "deploy to production"
    assert raw.hidden("deploy to production") == f"deploy to {raw.HIDDEN}"
    assert TOKEN not in masking.masked(f"use {TOKEN}")


def test_a_known_secret_an_agent_committed_stops_the_merge_and_never_deletes_the_branch(
    make_client, wait_run, repo, monkeypatch
):
    # (HIGH-1 at the team merge's site: refused, shown, and the branch kept - never dropped whole
    # as a secret given in the turn is. MEDIUM-2: a value the project passes. Since 0.1.14 the turn
    # is over while the work waits on its card: no Stop is left to keep it through.)
    monkeypatch.setenv("DEPLOY_TOKEN", PASSED)
    commit = call("run_command", {"command": "git add token.txt && git commit -q -m mine"}, "c")
    client, cid, run_id = on_branch(
        make_client,
        repo,
        [step(write_file("token.txt", f"{PASSED}\n")), step(commit), text("A done")],
    )
    merge = card(client, cid, "kept")
    assert "holds a secret KOLONİ knows" in merge["branch"]["note"]
    said = client.post(f"/api/merges/{merge['id']}/approve")  # (asked again, 0.1.14)
    assert said.status_code == 409 and said.json()["detail"] == SECRET_CARD, said.text
    assert not (repo / "token.txt").exists()  # (nothing merged: still asked)
    # (its turn is over by now - its work waits on the card; the branch stays, never dropped whole)
    wait_run(client, cid, run_id, timeout=LONG)
    assert run(repo, "branch", "--list", "koloni/*") != ""
    assert card(client, cid, "kept")["id"] == merge["id"]


def test_a_title_holding_a_secret_is_masked_before_a_mention_is_neutralised():
    # (R2: a joiner after the @ of p@ssw0rd would split the secret, and it would go up whole)
    secret = "p@ssw0rd-0123456789"
    assert titled(f"deploy with {secret} @octocat", [secret]) == "deploy with *** @\u200doctocat"


def test_a_path_or_a_session_by_a_secrets_name_is_no_secret_a_scan_stops_on():
    # (HIGH-1's class from another source: what a command is not given is what is looked for)
    env = {
        "GOOGLE_APPLICATION_CREDENTIALS": "C:/keys/gcp.json",
        "SSH_KEY_FILE": "~/.ssh/id_rsa",
        "GIT_ASKPASS": "C:/tools/askpass.exe",
        "WT_SESSION": "abcdef12-3456-7890",
        "CREDENTIAL_HELPER": "manager-core",
        "GITHUB_TOKEN": TOKEN,
    }
    assert secret_set.values(env) == [TOKEN]


def test_a_file_named_as_a_secret_never_goes_into_a_teams_pull_request(make_client, repo, github):
    # (W-1's review, 0.1.10: token.json - Google's OAuth refresh token - went to GitHub unasked at
    # Full auto, its checks passed: `is_secret` did not know its name)
    bare, log = github
    client, cid, _run_id = pr_run(
        make_client,
        repo,
        lambda: pushed_main(repo),
        tests=[write("token.json", '{"refresh_token": "1//0g-x"}\n', "w2"), own_test("TWO-agent")],
    )
    # (since 0.1.14's second review KOLONİ's own commit never takes a file named as a secret: it
    # stays in the worktree - the pull request opens WITHOUT it, and nothing pushed holds it)
    clicked(client, cid)
    until_true(lambda: [one for one in gh_calls(log) if one[:2] == ["pr", "create"]], LONG)
    assert "token.json" not in run(bare, "log", "--all", "--name-only", "--format=").split()
    assert "TWO-agent" in run(bare, "show", "koloni/fix:lines.txt")  # (the rest went)

    # (its card's row of it: held back, by name, why said)
    def rows(snap):
        return [one for m in snap["merges"] for one in m["files"] if one["path"] == "token.json"]

    snap = until(client, cid, rows, timeout=LONG)
    assert [(one["state"], one["note"]) for one in rows(snap)] == [("refused", NAMED_HELD)]


def test_a_file_named_as_a_secret_for_a_push_is_said_before_a_teams_pull_request_takes_it(
    make_client, wait_run, repo, github
):
    """K-yeni-duzen F12: credentials.py is code a branch's commit takes, but a name a push asks
    about (`secret_in_push`). The user's first click opens no pull request: the card says the
    file's name (`PR_NAMED_SECRET`), nothing goes up; the second click opens it - theirs to say."""
    bare, log = github
    client, cid, run_id = pr_run(
        make_client,
        repo,
        lambda: pushed_main(repo),
        tests=[write("credentials.py", "KEY = 'x'\n", "w2"), own_test("TWO-agent")],
    )
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    coder = next(a for a in snap["agents"] if a["name"] == "Coder")
    assert coder["copy"]["state"] == "own", coder["copy"]
    merge = card(client, cid, "kept")
    named = PR_NAMED_SECRET.format(files="credentials.py")
    first = client.post(f"/api/merges/{merge['id']}/approve")
    assert first.status_code == 409 and first.json()["detail"] == named, first.text
    assert card(client, cid, "kept")["branch"]["note"] == named
    assert [one for one in gh_calls(log) if one[:2] == ["pr", "create"]] == []
    assert "credentials.py" not in run(bare, "log", "--all", "--name-only", "--format=").split()
    again = client.post(f"/api/merges/{merge['id']}/approve")
    assert again.status_code == 200, again.text
    assert [one for one in gh_calls(log) if one[:2] == ["pr", "create"]]
    assert "credentials.py" in run(bare, "log", "--all", "--name-only", "--format=").split()


SHAPED = "ghp_" + "A1b2" * 9


def test_a_title_masks_a_secret_by_its_shape_alone():
    # (W-1's review, 0.1.10: a token no record of KOLONİ's holds went up in a commit's subject)
    assert titled("use ghp_" + "a" * 36) == "use ***"
    assert titled(f"rotate {SHAPED} now") == "rotate *** now"
    assert titled("db https://u:hunter2hunter2@h/x") == "db https://u:***@\u200dh/x"


def test_a_token_by_its_shape_never_goes_up_in_a_teams_commit_or_its_title(
    make_client, wait_run, repo, github
):
    bare, log = github
    (repo / "lines.txt").write_bytes(LINES.encode())
    (repo / "check.py").write_bytes(CHECK.encode())
    run(repo, "add", "-A")
    run(repo, "commit", "-qm", "lines")
    task = {"role": "Coder", "task": f"fix two with {SHAPED}", "on_branch": "fix"}
    held = Gate()
    coder = [step(edit("two", "TWO-agent")), own_test("TWO-agent"), held.step(text("A done"))]
    client, _pid, cid, run_id = start(
        make_client,
        repo,
        coder,
        lead=[step(call("spawn_agent", task, "s")), text("done")],
        project=root_runs(finish_way="pull_request"),
    )
    held.wait_partial()
    pushed_main(repo)
    held.release()
    wait_run(client, cid, run_id, timeout=LONG)
    clicked(client, cid)
    (create,) = [one for one in gh_calls(log) if one[:2] == ["pr", "create"]]
    assert "--title=fix two with ***" in create and SHAPED not in str(create), create
    assert SHAPED not in run(bare, "log", "--all", "--format=%B")


def test_a_pull_request_with_no_test_of_its_own_says_none_ran_not_that_the_project_has_none(
    make_client, wait_run, repo, github
):
    # (The project has a check command - `root_runs` -; the Coder wrote no test file.)
    _bare, log = github
    client, cid, run_id = pr_run(make_client, repo, lambda: pushed_main(repo))
    wait_run(client, cid, run_id, timeout=LONG)
    clicked(client, cid)
    body = log.with_name("gh.log.body").read_text(encoding="utf-8")
    assert "### Check\n```\nnone ran: this branch has no test file of its own to run\n```" in body


def test_a_branch_whose_start_is_not_known_is_not_kept_and_no_secret_is_blamed():
    copy = SimpleNamespace(start=None, branch="koloni/fix")
    told = asyncio.run(AgentRunner._keep_branch(None, copy, {"keep_branch": True}, "tip"))
    assert told == ["The branch koloni/fix was not kept: what it was made from is not known"]


# (moved from ☾ Away's push tests in 0.1.14: a task's line and origin's name, as any push says them)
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


def test_origin_is_named_github_only_where_a_push_goes_to_github(monkeypatch):  # D2
    for url, named in [
        ("https://github.com/o/r.git", "GitHub"),
        ("git@github.com:o/r", "GitHub"),
        ("C:/x/origin.git", "origin"),
        ("https://evilgithub.com/o/r", "origin"),
        ("https://gitlab.com/github.com/r", "origin"),
    ]:
        monkeypatch.setattr(git, "push_address", lambda _project, url=url: url)
        assert origin_name(Path(".")) == named, url
