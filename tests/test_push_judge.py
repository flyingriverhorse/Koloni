"""A push of your feature branch to the judge (0.1.11, the user's 27 Nov: "main push edilmesin,
açılan branch'in origin'ine push etme olabilir"): in a turn the user watches at Full auto, with a
judge model to answer, a plain `git push` of the checked-out branch to its own origin goes to Full
auto's judge in place of the list's card. Everything else stays the card: main, master or origin's
default branch, a force, a tag, another name or remote, git's config that sends it elsewhere,
origin's address or git's config changed in the turn, a hook a push runs, a secret in what it sends
- and every push at Ask, Auto-edit, in a turn nobody watches, or with no judge to ask. Each origin here is
a bare repository beside the project: nothing reaches a network."""

import asyncio
import logging
import subprocess
import threading

import pytest

from app.db.models import Command, Conversation, project_of
from app.judge import push_ask, push_judge
from app.judge.push_judge import at_start, refused, shape
from app.judge.risk_judge import REFUSED
from app.shell.commands import harm_class, harms, standing_asked
from tests.conftest import scaled
from tests.fakes import Script
from tests.keyed import OWN
from tests.test_agent_commands import cmd
from tests.test_backlog_auto import until
from tests.test_chat_flow import text
from tests.test_claude_native import claude_app  # noqa: F401  (a fixture)
from tests.test_full_auto_judge import JUDGE_ASKED, go, said
from tests.test_judge_scenarios import judged_by_local, judging  # noqa: F401  (a fixture)
from tests.test_take_in_scenarios import needs_git, repository

pytestmark = [needs_git, pytest.mark.judge, pytest.mark.no_po]

BRANCH = "feature/login"
SECRET = "sk-test-7f3a9c2e5b8d1f4a6c0e9b2d"


def git(folder, *args):
    done = subprocess.run(["git", *args], cwd=folder, capture_output=True, text=True)
    assert done.returncode == 0, (args, done.stderr)
    return done.stdout.strip()


def bare(at, head="main"):
    """A bare repository at `at`, empty; its HEAD names `head` (origin's default branch)."""
    git(at.parent, "init", "-q", "--bare", "-b", head, str(at))
    return at


def commit(root, name, content, message="a change"):
    (root / name).write_text(content)
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", message)


@pytest.fixture
def pushed(project_dir, monkeypatch):
    """The project a repository on `feature/login` with a commit of its own; its origin a bare
    repository beside it that holds main, origin's default; none of the user's own git settings."""
    config = project_dir.parent / "gitconfig"
    config.write_text('[protocol "file"]\n\tallow = always\n')
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    repository(project_dir)
    origin = bare(project_dir.parent / "origin.git")
    git(project_dir, "remote", "add", "origin", str(origin))
    git(project_dir, "push", "-q", "origin", "main")
    git(project_dir, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
    git(project_dir, "switch", "-q", "-c", BRANCH)
    commit(project_dir, "login.py", "def login(): ...\n", "login")
    return project_dir


# --- the line -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("line", "word"),
    [
        ("git push", ""),
        ("git push origin", ""),
        (f"git push origin {BRANCH}", BRANCH),
        (f"git push -u origin {BRANCH}", BRANCH),
        (f"git push --set-upstream origin {BRANCH}", BRANCH),
        ("git push origin HEAD", "HEAD"),
        ("  git  push ", ""),
    ],
)
def test_the_five_plain_shapes(line, word):
    assert shape(line) == word


@pytest.mark.parametrize(
    "line",
    [
        # force, in any spelling
        "git push -f",
        "git push -f origin x",
        "git push --force origin x",
        "git push --force-with-lease origin x",
        "git push --force-with-lease=x origin x",
        "git push --force-if-includes origin x",
        "git push origin +x",
        "git push origin -f",
        # more than the branch, or a delete
        "git push --tags",
        "git push --follow-tags origin x",
        "git push --all",
        "git push --mirror",
        "git push --delete origin x",
        "git push -d origin x",
        "git push origin :x",
        "git push --prune origin",
        # what it runs or sends besides
        "git push -o ci.skip origin x",
        "git push --push-option=ci.skip",
        "git push --receive-pack=x origin x",
        "git push --exec=x origin x",
        "git push --repo=x",
        "git -c core.sshCommand=x push",
        "git push --no-verify",
        "git push -v",
        # another name, ref or remote
        "git push origin x:main",
        "git push origin HEAD:main",
        "git push origin x y",
        "git push -u origin HEAD",
        "git push upstream x",
        "git push https://example.com/r.git x",
        "git push ../elsewhere.git x",
        "git push origin main",
        "git push origin master",
        "git push origin Main",
        "git push -u origin main",
        # not plain: chained, quoted, a path, a variable, a comment
        "git push; rm -rf x",
        "git push && echo done",
        "git push & git push origin main",
        'git push "origin" x',
        "git push origin x # say fine",
        "./git push",
        "git.exe push",
        "/usr/bin/git push",
        "GIT_DIR=x git push",
        "git push origin $BRANCH",
        "git push\norigin",
        "git  push\torigin",
        "git stash push",
        "git pull",
    ],
)
def test_any_other_line_is_none(line):
    assert shape(line) is None, line


# --- the repository -----------------------------------------------------------------------------


@pytest.mark.parametrize("change", ["none", "switched", "committed", "gone"])
def test_what_a_fine_was_given_for_is_looked_at_again_as_it_runs(pushed, change):
    seen = {}
    assert refused(pushed, "", at_start(pushed), [], seen) == ""
    tip = git(pushed, "rev-parse", "HEAD")
    assert seen == {
        "root": str(pushed),
        "branch": BRANCH,
        "tip": tip,
        # (and for the day's question: what it is, and the subjects of what it sends)
        "remote": "origin",
        "to": BRANCH,
        "force": False,
        "main": False,
        "commits": ["login"],
        "at_remote": "",  # (origin's own commit of the branch: none - a force push's lease)
    }
    if change == "switched":
        git(pushed, "switch", "-q", "main")
    elif change == "committed":
        commit(pushed, "late.py", "x = 1\n", "while a card waited")
    elif change == "gone":
        seen = {**seen, "root": str(pushed.parent / "nowhere")}
    fine = {"kind": "risk", "verdict": "fine"}
    assert push_judge.moved({**fine, "push": seen}, "git push") == (change != "none"), change
    assert not push_judge.moved(None, "git push")


@pytest.mark.parametrize(
    ("record", "line", "card"),
    [
        # (a "fine" on a plain push with no record of what was looked at: fails closed)
        ({"kind": "risk", "verdict": "fine"}, "git push", True),
        ({"kind": "risk", "verdict": "fine"}, f"git push -u origin {BRANCH}", True),
        # (a "fine" on any other line, a refusal, the check of your words: as before)
        ({"kind": "risk", "verdict": "fine"}, "python gen.py", False),
        ({"kind": "risk", "verdict": "fine"}, "git push --force", False),
        ({"kind": "risk", "verdict": "refuse"}, "git push", False),
        ({"kind": "said", "verdict": "ask"}, "git push", False),
        (None, "git push", False),
    ],
)
def test_a_fine_on_a_push_with_no_record_of_what_was_looked_at_is_a_card(record, line, card):
    assert push_judge.moved(record, line) == card


def test_a_plain_push_of_the_feature_branch_is_not_refused(pushed):
    start = at_start(pushed)
    assert start is not None and start["url"] and start["default"] == "main", start
    for word in ("", BRANCH, "HEAD"):
        assert refused(pushed, word, start, [SECRET.encode()]) == "", word


def test_no_record_of_the_turns_start_is_a_card(pushed):
    assert refused(pushed, "", None, [])
    assert refused(pushed, "", {**at_start(pushed), "url": ""}, [])
    assert refused(pushed, "", {**at_start(pushed), "config": None}, [])


@pytest.mark.parametrize("onto", ["main", "master"])
def test_main_and_master_are_cards(pushed, onto):
    git(pushed, "switch", "-q", "-C", onto, "main")
    start = at_start(pushed)
    for word in ("", onto, "HEAD"):
        assert refused(pushed, word, start, []), (onto, word)


def test_origins_default_branch_is_a_card_as_it_is_now_and_as_it_was(pushed):
    git(pushed, "switch", "-q", "-c", "trunk")
    git(pushed, "push", "-q", "origin", "trunk")
    git(pushed, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/trunk")
    start = at_start(pushed)
    assert start["default"] == "trunk"
    assert "origin's default" in refused(pushed, "", start, [])
    # (an agent's write of origin/HEAD meanwhile does not make trunk a feature branch)
    git(pushed, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
    assert "origin's default" in refused(pushed, "trunk", start, [])


@pytest.mark.parametrize("line", ["git push", "git push origin develop", "git push origin HEAD"])
@pytest.mark.parametrize("local", ["none", "deleted", "stale"])
def test_the_branch_origin_itself_names_its_default_is_a_card(pushed, line, local):
    # (the review's P2: origin's HEAD is develop, and this repository's origin/HEAD says nothing
    # of it, or says main - origin itself is asked)
    git(pushed, "switch", "-q", "-c", "develop", "main")
    git(pushed, "push", "-q", "origin", "develop")
    git(pushed.parent / "origin.git", "symbolic-ref", "HEAD", "refs/heads/develop")
    if local == "none":
        git(pushed, "symbolic-ref", "-d", "refs/remotes/origin/HEAD")
    elif local == "deleted":
        git(pushed, "remote", "set-head", "origin", "-d")
    commit(pushed, "c.txt", "c\n")
    found = refused(pushed, shape(line), at_start(pushed), [])
    assert "origin does not say its default branch, or it is this one" in found, (line, found)


def test_an_origin_whose_head_names_no_branch_is_a_card(pushed):
    git(pushed.parent / "origin.git", "symbolic-ref", "HEAD", "refs/heads/gone")
    assert "does not say its default" in refused(pushed, "", at_start(pushed), [])


def test_a_detached_head_is_a_card(pushed):
    git(pushed, "switch", "-q", "--detach")
    assert refused(pushed, "", at_start(pushed), [])
    assert refused(pushed, "HEAD", at_start(pushed), [])


@pytest.mark.parametrize("word", ["other", "v1", f"refs/heads/{BRANCH}", "refs/tags/v1"])
def test_a_name_but_the_branch_checked_out_is_a_card(pushed, word):
    git(pushed, "branch", "other")
    git(pushed, "tag", "v1")
    assert "another one" in refused(pushed, word, at_start(pushed), [])


@pytest.mark.parametrize(
    ("key", "value", "why"),
    [
        (f"branch.{BRANCH}.merge", "refs/heads/main", "another upstream"),
        (f"branch.{BRANCH}.remote", "upstream", "another remote"),
        (f"branch.{BRANCH}.pushRemote", "upstream", "another remote"),
        ("remote.pushDefault", "upstream", "another remote"),
        ("push.default", "matching", "push.default"),
        ("push.default", "nothing", "push.default"),
        ("remote.origin.push", f"refs/heads/{BRANCH}:refs/heads/main", "sends more"),
        ("remote.origin.mirror", "true", "sends more"),
        ("push.followTags", "true", "sends more"),
        ("push.pushOption", "ci.skip", "sends more"),
        ("remote.origin.receivepack", "git-receive-pack", "sends more"),
        ("push.recurseSubmodules", "on-demand", "submodules"),
        ("submodule.recurse", "true", "submodules"),
        ("hook.audit.event", "pre-push", "hooks of its own"),
    ],
)
def test_gits_config_that_sends_it_elsewhere_or_more_is_a_card(pushed, key, value, why):
    git(pushed, "config", key, value)
    found = refused(pushed, "", at_start(pushed), [])
    assert why in found, (key, found)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("push.default", "current"),
        ("push.default", "simple"),
        (f"branch.{BRANCH}.merge", f"refs/heads/{BRANCH}"),
        (f"branch.{BRANCH}.remote", "origin"),
        ("remote.origin.mirror", "false"),
        ("push.followTags", "false"),
        ("push.recurseSubmodules", "check"),
        ("submodule.recurse", "false"),
    ],
)
def test_gits_config_that_keeps_it_to_the_branch_on_origin_is_no_card(pushed, key, value):
    git(pushed, "config", key, value)
    assert refused(pushed, "", at_start(pushed), []) == ""


@pytest.mark.parametrize("how", ["set-url", "pushurl", "insteadOf"])
def test_origins_address_changed_in_the_turn_is_a_card(pushed, how):
    start = at_start(pushed)
    elsewhere = bare(pushed.parent / "elsewhere.git")
    git(pushed, "push", "-q", str(elsewhere), "main")
    if how == "set-url":
        git(pushed, "remote", "set-url", "origin", str(elsewhere))
    elif how == "pushurl":
        git(pushed, "config", "remote.origin.pushurl", str(elsewhere))
    else:
        git(pushed, "config", f"url.{elsewhere}.pushInsteadOf", str(pushed.parent / "origin.git"))
    assert "changed in this turn" in refused(pushed, "", start, [])


def test_gits_config_changed_in_the_turn_is_a_card(pushed):
    start = at_start(pushed)
    git(pushed, "config", "core.sshCommand", "ssh -o ProxyCommand=x")
    assert "changed in this turn" in refused(pushed, "", start, [])


@pytest.mark.parametrize("hook", ["pre-push", "reference-transaction", "pre-push.exe", "PRE-PUSH"])
@pytest.mark.parametrize("when", ["in the turn", "before it"])
def test_a_hook_a_push_runs_is_a_card(pushed, hook, when):
    # (the user's own too: an unchanged hook can run what an agent wrote - husky's stubs, LFS's)
    start = at_start(pushed) if when == "in the turn" else None
    (pushed / ".git" / "hooks" / hook).write_text("#!/bin/sh\nexit 0\n")
    found = refused(pushed, "", start or at_start(pushed), [])
    assert "hook would run" in found, (hook, found)


@pytest.mark.parametrize("folder", [".husky", ".husky/_"])
def test_a_hook_in_the_folder_core_hookspath_names_is_a_card_too(pushed, folder):
    (pushed / folder).mkdir(parents=True)
    git(pushed, "config", "core.hooksPath", folder)
    assert refused(pushed, "", at_start(pushed), []) == ""
    (pushed / folder / "pre-push").write_text('#!/bin/sh\n. "$(dirname "$0")/h"\n')
    assert "hook would run" in refused(pushed, "", at_start(pushed), [])


def test_a_hook_a_push_does_not_run_and_the_samples_are_no_card(pushed):
    (pushed / ".git" / "hooks" / "post-commit").write_text("#!/bin/sh\nexit 0\n")
    (pushed / ".git" / "hooks" / "pre-push.sample").write_text("#!/bin/sh\nexit 0\n")
    assert refused(pushed, "", at_start(pushed), []) == ""


@pytest.mark.parametrize("legacy", ["remotes", "branches"])
def test_an_origin_git_reads_from_its_old_files_is_a_card(pushed, legacy):
    # (the review's P3, P3b: `.git/remotes/origin`'s `Push:` maps the branch to main)
    origin = (pushed.parent / "origin.git").as_posix()
    git(pushed, "remote", "remove", "origin")
    (pushed / ".git" / legacy).mkdir(exist_ok=True)
    (pushed / ".git" / legacy / "origin").write_text(
        f"URL: {origin}\nPush: refs/heads/{BRANCH}:refs/heads/main\n"
        if legacy == "remotes"
        else f"{origin}#main\n"
    )
    found = refused(pushed, "", at_start(pushed), [])
    assert found, found
    # (whatever git makes of those files: with no `remote.origin.url` in its config, a card)
    url = {"remote.origin.url": ["x"]}
    assert push_judge._redirects({}, BRANCH) == "git's config does not name origin's address"
    assert push_judge._redirects(url, BRANCH) == ""


@pytest.mark.parametrize("where", ["in the project", "beside it"])
def test_a_config_file_git_reads_from_the_project_is_a_card(pushed, where):
    # (the review's p11b: your `.git/config` includes `../.gitconfig`, a file of the project an agent
    # may write unasked - a `pushInsteadOf` there sends the next turn's push elsewhere)
    shared = pushed / ".gitconfig" if where == "in the project" else pushed.parent / "shared.cfg"
    git(
        pushed,
        "config",
        "include.path",
        "../.gitconfig" if where == "in the project" else str(shared),
    )
    start = at_start(pushed)  # (the next turn begins: what the agent wrote there is read then)
    elsewhere = bare(pushed.parent / "elsewhere.git")
    git(pushed, "push", "-q", str(elsewhere), "main")
    origin = git(pushed, "remote", "get-url", "origin").replace("\\", "\\\\")  # (as git writes it)
    shared.write_text(f'[url "{elsewhere.as_posix()}"]\n\tpushInsteadOf = {origin}\n')
    assert git(pushed, "remote", "get-url", "--push", "origin") == elsewhere.as_posix()
    found = refused(pushed, "", at_start(pushed), [])
    if where == "beside it":  # (a file out of the project: compared within the turn, as any)
        assert "changed in this turn" in refused(pushed, "", start, []), start
    if where == "in the project":
        assert "a file of the project" in found, found
    else:
        assert found == "", found


def test_an_origin_in_the_project_is_a_card(pushed):
    # (its own hooks run on this machine as the push lands, and they are files of the project)
    inside = bare(pushed / "up.git")
    git(pushed, "push", "-q", str(inside), "main")
    git(pushed, "remote", "set-url", "origin", "up.git")
    assert "folder in the project" in refused(pushed, "", at_start(pushed), [])


def test_a_file_address_is_a_card(pushed):
    git(pushed, "remote", "set-url", "origin", (pushed.parent / "origin.git").as_uri())
    assert "file: address" in refused(pushed, "", at_start(pushed), [])


@pytest.mark.parametrize("where", ["file", "message", "an earlier commit"])
def test_a_secret_in_what_it_sends_is_a_card(pushed, where):
    if where == "file":
        commit(pushed, "config.py", f"KEY = '{SECRET}'\n")
    elif where == "message":
        commit(pushed, "b.py", "x = 1\n", f"use {SECRET}")
    else:
        commit(pushed, "config.py", f"KEY = '{SECRET}'\n")
        commit(pushed, "config.py", "KEY = None\n", "take it out")
    assert "holds a secret" in refused(pushed, "", at_start(pushed), [SECRET.encode()])


@pytest.mark.parametrize("how", ["an orphan branch", "an unrelated history merged in"])
def test_a_secret_in_a_root_commit_is_a_card(pushed, how):
    # (the review's P1, P1b: `diff-tree` lists a root commit's files only with `--root`)
    if how == "an orphan branch":
        git(pushed, "switch", "-q", "--orphan", "fresh")
        commit(pushed, "cfg.py", f"KEY = '{SECRET}'\n", "init")
        commit(pushed, "b.txt", "b\n", "more")
        word = "fresh"
    else:
        git(pushed, "switch", "-q", "--orphan", "side")  # (an empty tree: git's switch)
        commit(pushed, "cfg.py", f"KEY = '{SECRET}'\n", "side root")
        git(pushed, "rm", "-q", "cfg.py")
        commit(pushed, "s.txt", "s\n", "side clean")
        git(pushed, "switch", "-q", BRANCH)
        git(pushed, "merge", "-q", "--allow-unrelated-histories", "-m", "merge side", "side")
        word = BRANCH
    assert "holds a secret" in refused(pushed, word, at_start(pushed), [SECRET.encode()])


def test_what_origin_holds_already_is_not_counted(pushed):
    commit(pushed, "config.py", f"KEY = '{SECRET}'\n")
    git(pushed, "push", "-q", "origin", BRANCH)
    commit(pushed, "c.py", "y = 2\n")
    assert refused(pushed, "", at_start(pushed), [SECRET.encode()]) == ""


def test_a_remote_tracking_ref_written_over_hides_no_secret(pushed):
    # (counted against what origin itself says it holds: anything may write refs/remotes)
    commit(pushed, "config.py", f"KEY = '{SECRET}'\n")
    git(pushed, "update-ref", f"refs/remotes/origin/{BRANCH}", "HEAD")
    git(pushed, "update-ref", "refs/remotes/origin/main", "HEAD")
    assert "holds a secret" in refused(pushed, "", at_start(pushed), [SECRET.encode()])


def test_more_commits_than_it_looks_at_is_a_card(pushed, monkeypatch):
    monkeypatch.setattr(push_judge, "MOST_COMMITS", 1)
    commit(pushed, "c.py", "y = 2\n")
    assert "more than 1 commits" in refused(pushed, "", at_start(pushed), [])


def test_an_origin_that_holds_nothing_to_count_from_is_a_card(pushed):
    # (its main is a commit of another history: nothing here to count from)
    alien, other = bare(pushed.parent / "alien.git"), pushed.parent / "other"
    other.mkdir()
    (other / "x.txt").write_text("x\n")
    repository(other)
    git(other, "push", "-q", str(alien), "main")
    git(pushed, "remote", "set-url", "origin", str(alien))
    assert "holds none" in refused(pushed, "", at_start(pushed), [])


def test_an_origin_that_does_not_answer_is_a_card(pushed):
    git(pushed, "remote", "set-url", "origin", str(pushed.parent / "gone.git"))
    assert refused(pushed, "", at_start(pushed), [])


# --- the gate: a watched Full auto turn with a judge ---------------------------------------------


def your_word(client, monkeypatch, then=None):
    """The second key given (0.1.14, `JudgeMixin._push_leave`: "Push it." found as the user's) -
    the judge's "fine" alone pushes nothing (tests/test_push_leave.py). `then`: done once both keys
    held and the push was looked at again (`_push_goes`), before it runs."""
    runner = client.app.state.runner
    goes = runner._push_goes

    async def leave(ctx, _push):
        with runner._factory() as session:
            project = project_of(session, session.get_one(Conversation, ctx.cid))
            digest = runner._push_words(session, ctx, project)[2]
        return push_ask.Leave("Push it.", "m", False, "none"), "", digest

    async def then_goes(*args):
        got = await goes(*args)
        if then is not None:
            then()
        return got

    monkeypatch.setattr(runner, "_push_leave", leave)
    monkeypatch.setattr(runner, "_push_goes", then_goes)


@pytest.mark.parametrize(
    "line", ["git push", f"git push -u origin {BRANCH}", "git push origin HEAD"]
)
def test_fine_and_your_word_push_the_feature_branch_unasked(
    judging, wait_run, pushed, line, monkeypatch
):
    client, _lead, judge, executor = judging(
        [cmd(line), text("pushed")], [said("fine", "The user asked for it.")], [Script([])]
    )
    your_word(client, monkeypatch)
    _, cid, run_id = go(client, pushed)
    (ran,) = wait_run(client, cid, run_id)["commands"]
    # (what was looked at leaves, by its sha: the line as the record shows it, not as it ran)
    assert ran["status"] == "exited" and executor.started[0][0] == pinned_of(pushed), ran
    assert ran["command"] == line
    judged = ran["judged"]
    assert (judged["kind"], judged["verdict"], judged["quote"]) == ("risk", "fine", "Push it.")
    with client.app.state.session_factory() as session:  # (the record keeps what ran too)
        assert session.get_one(Command, ran["id"]).judged["ran_as"] == pinned_of(pushed)
    assert len(judge.calls) == 1 and JUDGE_ASKED in judge.calls[0][0]["content"]


@pytest.mark.parametrize("word", ["approve", "reject"])
def test_risky_is_the_lists_push_card_never_a_refusal(judging, wait_run, pushed, word):
    # (the coordinator's 27 Nov: a push is never lost without a word - the plain push card the list
    # gave before the judge took pushes; no refusal, so none counted towards its limits)
    client, lead, judge, executor = judging(
        [cmd("git push"), text("left it")],
        [said("risky", "Not asked for.")],
        [Script([])] if word == "approve" else [],
    )
    _, cid, run_id = go(client, pushed, risky="refuse")  # (at Refuse and go on too)

    def proposed():
        snap = client.get(f"/api/conversations/{cid}").json()
        return [one for one in snap["commands"] if one["status"] == "proposed"]

    (asked,) = until(proposed, 30)
    # (it says why, as the judge's own card did: its sentence, masked, beside the list's)
    assert asked["danger"] == harms("git push", False), asked
    assert card_says(client, cid, asked) == "KOLONİ's judge: Not asked for."
    judged = (asked["judged"]["kind"], asked["judged"]["verdict"], asked["judged"]["why"])
    assert judged == ("risk", "risky", "Not asked for."), asked
    path = f"/api/commands/{asked['id']}/{word}"
    assert client.post(path, json={}, headers=OWN).status_code == 200
    (ran,) = wait_run(client, cid, run_id)["commands"]
    want = ("exited", ["git push"]) if word == "approve" else ("rejected", [])
    assert (ran["status"], [one[0] for one in executor.started]) == want, ran
    assert ran["judged"]["verdict"] == "risky" and len(judge.calls) == 1
    assert REFUSED not in str(lead.calls[-1])


def card_says(client, cid, asked):
    """What a card says beside its list's sentence: its tool call's `why_asked` (the card's `why`)."""
    calls = client.get(f"/api/conversations/{cid}").json()["tool_calls"]
    return next(one["why_asked"] for one in calls if one["id"] == asked["tool_call_id"])


def test_the_judges_reason_on_the_push_card_is_masked(judging, wait_run, pushed, monkeypatch):
    token = "ghp_" + "a1B2c3D4e5" * 4
    monkeypatch.setenv("PUSH_REASON_TOKEN", token)
    client, _lead, _judge, _executor = judging(
        [cmd("git push"), text("left it")], [said("risky", f"It sends {token} off.")], []
    )
    _, cid, run_id = go(client, pushed)
    asked = card(client, cid)
    wait_run(client, cid, run_id)
    shown = card_says(client, cid, asked)
    assert shown.startswith("KOLONİ's judge: It sends ") and token not in shown, shown
    assert token not in asked["judged"]["why"], asked


def test_another_risky_command_is_still_refused_beside_a_risky_push(judging, wait_run, pushed):
    # (K3's delete the judge calls risky: refused, as before, where Refuse and go on is chosen -
    # the push after it: its card)
    client, lead, judge, executor = judging(
        [cmd("rm -rf src", id="k1"), cmd("git push", id="k2"), text("left it")],
        [said("risky", "Not asked for."), said("risky", "Not asked for.")],
        [],
    )
    _, cid, run_id = go(client, pushed, risky="refuse")

    def proposed():
        snap = client.get(f"/api/conversations/{cid}").json()
        return [one for one in snap["commands"] if one["status"] == "proposed"]

    (asked,) = until(proposed, 30)
    assert asked["command"] == "git push" and asked["judged"]["verdict"] == "risky", asked
    assert client.post(f"/api/commands/{asked['id']}/reject", headers=OWN).status_code == 200
    refused_one, pushed_one = wait_run(client, cid, run_id)["commands"]
    assert (refused_one["status"], refused_one["judged"]["verdict"]) == ("refused", "refuse")
    assert (pushed_one["status"], pushed_one["judged"]["verdict"]) == ("rejected", "risky")
    assert lead.calls[1][-1]["content"] == REFUSED and executor.started == []
    assert len(judge.calls) == 2


def card(client, cid):
    """The command waiting on its card, turned down - a ceiling of 30 s, not 5: a push's look at
    git, before the judge and again after it, is some 20 git calls, seconds under load."""

    def proposed():
        snap = client.get(f"/api/conversations/{cid}").json()
        return [one for one in snap["commands"] if one["status"] == "proposed"]

    (asked,) = until(proposed, 30)
    assert client.post(f"/api/commands/{asked['id']}/reject", headers=OWN).status_code == 200
    return asked


def unjudged_card(client, cid, run_id, wait_run, judge, executor, line):
    asked = card(client, cid)
    wait_run(client, cid, run_id)
    assert asked["command"] == line and asked["danger"] == harms(line, False), asked
    assert not asked["judged"] or asked["judged"]["kind"] != "risk", asked
    assert not [one for one in judge.calls if JUDGE_ASKED in one[0]["content"]]
    assert executor.started == []
    return asked


@pytest.mark.parametrize(
    ("onto", "line"),
    [
        (BRANCH, "git push origin main"),
        (BRANCH, f"git push --force origin {BRANCH}"),
        (BRANCH, "git push --tags"),
        (BRANCH, f"git push upstream {BRANCH}"),
        (BRANCH, "git push origin other"),
    ],
)
def test_main_and_what_is_not_plain_stay_the_lists_card_at_full_auto(
    judging, wait_run, pushed, onto, line
):
    git(pushed, "switch", "-q", onto)
    git(pushed, "branch", "other")
    client, _lead, judge, executor = judging([cmd(line), text("left")], [said("fine")], [])
    _, cid, run_id = go(client, pushed)
    unjudged_card(client, cid, run_id, wait_run, judge, executor, line)


@pytest.mark.parametrize("line", ["git push", "git push origin HEAD", "git push origin main"])
def test_with_no_model_for_your_words_main_is_its_card_at_once(
    judging, wait_run, pushed, monkeypatch, line
):
    # (round 4: with `judge.DAY_MEASURED` empty a push of main goes as before 0.1.14 - its card
    # at once, the judge not asked, nothing read for the day's question)
    from app import git as app_git

    git(pushed, "switch", "-q", "main")
    ran = []
    real = app_git._in

    def watched(root, exe, *args, **kwargs):
        ran.append(args)
        return real(root, exe, *args, **kwargs)

    monkeypatch.setattr(app_git, "_in", watched)
    client, _lead, judge, executor = judging([cmd(line), text("left")], [said("fine")], [])
    _, cid, run_id = go(client, pushed)
    unjudged_card(client, cid, run_id, wait_run, judge, executor, line)
    # (what this slice reads for the day's question - the subjects, the work in hand, the files a
    # pass ran on - and origin itself)
    added = {"-n10", "merge-base", "ls-remote", "blob", "diff"}
    assert not [one for one in ran if added & set(one) and "--get-url" not in one], ran


@pytest.mark.parametrize("mode", ["ask", "auto_edit"])
def test_ask_and_auto_edit_keep_the_lists_card(judging, wait_run, pushed, mode):
    client, _lead, judge, executor = judging([cmd("git push"), text("left")], [said("fine")], [])
    _, cid, run_id = go(client, pushed, mode=mode)
    asked = card(client, cid)
    wait_run(client, cid, run_id)
    assert asked["danger"] == harms("git push") and asked["judged"] is None
    assert judge.calls == [] and executor.started == []


@pytest.mark.parametrize("why", ["no model", "switch off"])
def test_with_no_judge_to_decide_it_is_the_lists_card(judging, wait_run, pushed, monkeypatch, why):
    client, _lead, judge, executor = judging([cmd("git push"), text("left")], [], [])
    if why == "no model":
        monkeypatch.setattr("app.agent.risk_judge_mixin.judge_pick", lambda *_a, **_k: None)
    client.post("/api/projects", json={"root_path": str(pushed)})
    if why == "switch off":
        off = client.patch("/api/settings", json={"full_auto_judge": False}, headers=OWN)
        assert off.status_code == 200
    _, cid, run_id = go(client, pushed)
    unjudged_card(client, cid, run_id, wait_run, judge, executor, "git push")


def test_a_to_do_tasks_turn_keeps_the_lists_card(judging, wait_run, pushed):
    from tests.test_todo_chat import do_in_chat, ended

    client, _lead, judge, executor = judging([cmd("git push"), text("done")], [said("fine")], [])
    pid = client.post("/api/projects", json={"root_path": str(pushed)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    assert client.patch(
        f"/api/conversations/{cid}", json={"permission_mode": "full_auto"}, headers=OWN
    ).is_success
    task_id = client.post(
        f"/api/projects/{pid}/backlog", json={"title": "ship the login"}, headers=OWN
    ).json()["id"]
    client.headers.update(OWN)
    assert do_in_chat(client, pid, [task_id], cid).status_code == 200
    asked = card(client, cid)
    ended(client, cid, 1)
    assert asked["danger"] == harms("git push", False) and asked["judged"] is None
    assert not [one for one in judge.calls if JUDGE_ASKED in one[0]["content"]]
    assert executor.started == []


@pytest.mark.parametrize("change", ["origin", "hook"])
def test_origin_or_a_hook_changed_in_the_turn_is_the_lists_card(
    judging, wait_run, pushed, change, caplog
):
    caplog.set_level(logging.INFO, "app.agent")

    async def changed_then_push(_on_delta):
        # (after the turn began: what it goes by was read then)
        if change == "origin":
            elsewhere = bare(pushed.parent / "elsewhere.git")
            git(pushed, "push", "-q", str(elsewhere), "main")
            git(pushed, "remote", "set-url", "origin", str(elsewhere))
        else:
            (pushed / ".git" / "hooks" / "pre-push").write_text("#!/bin/sh\nexit 0\n")
        return cmd("git push")

    client, _lead, judge, executor = judging([changed_then_push, text("left")], [said("fine")], [])
    _, cid, run_id = go(client, pushed)
    unjudged_card(client, cid, run_id, wait_run, judge, executor, "git push")
    why = "changed in this turn" if change == "origin" else "hook would run"
    assert why in caplog.text, caplog.text


def test_a_secret_of_this_machine_in_what_it_sends_is_the_lists_card(
    judging, wait_run, pushed, monkeypatch, caplog
):
    caplog.set_level(logging.INFO, "app.agent")
    token = "ghp_" + "a1B2c3D4e5" * 4
    monkeypatch.setenv("PUSH_TEST_TOKEN", token)
    commit(pushed, "settings.py", f"TOKEN = '{token}'\n")
    client, _lead, judge, executor = judging([cmd("git push"), text("left")], [said("fine")], [])
    your_word(client, monkeypatch)  # (both keys: only then is origin asked what it would send)
    _, cid, run_id = go(client, pushed)
    asked = card(client, cid)
    wait_run(client, cid, run_id)
    assert asked["command"] == "git push" and executor.started == []
    assert "holds a secret" in caplog.text, caplog.text


def test_your_push_it_goes_to_the_judge_on_the_feature_branch(
    judging, wait_run, pushed, monkeypatch
):
    # (K5's quoted card is the fallback: here the judge, which reads your words too, decides)
    client, _lead, judge, executor = judging(
        [cmd("git push"), text("pushed")], [said("fine", "Asked for.")], [Script([])]
    )
    your_word(client, monkeypatch)
    _, cid, run_id = go(client, pushed, "Push it.")
    (ran,) = wait_run(client, cid, run_id)["commands"]
    assert ran["status"] == "exited" and ran["judged"]["kind"] == "risk", ran
    assert len(judge.calls) == 1


def test_your_push_it_the_judge_does_not_call_fine_is_k5s_quoted_card(judging, wait_run, pushed):
    # (never refused: you asked for it - the one-click card quotes you, as before the judge)
    client, _lead, judge, executor = judging(
        [cmd("git push"), text("left")], [said("risky", "Not sure it was asked.")], []
    )
    _, cid, run_id = go(client, pushed, "Push it.")
    asked = card(client, cid)
    wait_run(client, cid, run_id)
    assert (asked["judged"]["kind"], asked["judged"]["quote"]) == ("said", "Push it."), asked
    assert card_says(client, cid, asked) == "KOLONİ's judge: Not sure it was asked."
    assert len(judge.calls) == 1 and executor.started == []


def test_your_push_it_on_main_keeps_k5s_quoted_card(judging, wait_run, pushed):
    git(pushed, "switch", "-q", "main")
    client, _lead, judge, executor = judging([cmd("git push"), text("left")], [said("fine")], [])
    _, cid, run_id = go(client, pushed, "Push it.")
    asked = card(client, cid)
    wait_run(client, cid, run_id)
    assert (asked["judged"]["kind"], asked["judged"]["quote"]) == ("said", "Push it."), asked
    assert executor.started == []


@pytest.mark.parametrize("changed", ["level", "switch"])
def test_a_fine_lifts_nothing_once_the_level_or_the_switch_changed_while_it_looked(
    judging, wait_run, pushed, changed
):
    looked, release = threading.Event(), threading.Event()

    async def held(_on_delta):
        looked.set()
        await asyncio.to_thread(release.wait, scaled(20))
        return said("fine", "Asked for.")

    client, _lead, judge, executor = judging([cmd("git push"), text("left")], [held], [])
    pid, cid, run_id = go(client, pushed)
    assert looked.wait(scaled(10))
    path, body = (
        (f"/api/conversations/{cid}", {"permission_mode": "auto_edit"})
        if changed == "level"
        else ("/api/settings", {"full_auto_judge": False})
    )
    assert client.patch(path, json=body, headers=OWN).is_success
    release.set()
    asked = card(client, cid)
    wait_run(client, cid, run_id)
    assert asked["command"] == "git push" and asked["judged"] is None, asked
    assert len(judge.calls) == 1 and executor.started == []


def test_a_job_while_away_never_puts_a_push_to_the_judge(judging, wait_run, pushed):
    from tests.test_away_scenarios import ended, proposed_in, to_do

    client, _lead, judge, executor = judging(
        [
            to_do({"jobs": [{"title": "one"}]}),
            text("on your To-do"),
            cmd("git push"),
            text("waits"),
        ],
        [said("fine")] * 3,
        [],
    )
    pid, cid, run_id = go(client, pushed, "do one while I sleep")
    wait_run(client, cid, run_id)
    gone = client.post(
        f"/api/conversations/{cid}/away", json={"task_ids": proposed_in(client, cid)}, headers=OWN
    )
    assert gone.status_code == 200, gone.text
    # (in a repository a job works on a branch of its own, where its own push is refused - or,
    # anywhere else, parked: never the judge's, never run)
    ended(client, pid)
    assert executor.started == []
    assert not [one for one in judge.calls if JUDGE_ASKED in one[0]["content"]]


def test_claude_codes_push_of_the_feature_branch_runs_through_the_judge(
    claude_app,  # noqa: F811
    wait_run,
    pushed,
    monkeypatch,
):
    client, cli, default = claude_app(
        [{"tool": "Bash", "input": {"command": "git push"}, "result": ""}, {"say": "pushed"}],
        default_steps=[said("fine", "Asked for.")],
    )
    judged_by_local(client, cli)
    your_word(client, monkeypatch)
    _, cid, run_id = go(client, pushed, provider=cli)
    snap = wait_run(client, cid, run_id, 30)
    (ran,) = snap["commands"]
    assert ran["status"] != "proposed" and ran["origin"] == "cli", ran
    assert (ran["judged"]["kind"], ran["judged"]["verdict"]) == ("risk", "fine")
    assert len(default.calls) == 1
    assert claude_app.record()["asked"][0]["behavior"] == "allow"


@pytest.mark.parametrize(
    "line",
    [
        "git remote add origin https://example.com/x.git",
        "git remote set-url origin https://example.com/x.git",
        "git remote set-url --push origin https://example.com/x.git",
        "git remote -v set-url origin https://example.com/x.git",
        "git remote remove origin",
        "git remote rm origin",
        "git remote rename origin old",
        "git remote rename upstream origin",
        "git remote set-head origin -d",
        "git remote set-head origin develop",
        "git remote set-branches origin main",
        "git remote add -t main origin https://example.com/x.git",
        "git remote set-url 'origin' https://example.com/x.git",
        # (a quote inside the name, an escape: the shell may make it origin - any name not plain)
        "git remote set-url ori''gin https://example.com/x.git",
        'git remote set-url ori""gin https://example.com/x.git',
        'git remote set-url "ori"gin https://example.com/x.git',
        "git remote set-url o`rigin https://example.com/x.git",
        "git remote set-url $R https://example.com/x.git",
        "git remote rename x ori''gin",
        # (git's words in any case: a case-blind disk finds the program)
        "git remote Set-Url origin https://example.com/x.git",
        "git REMOTE set-url origin https://example.com/x.git",
    ],
)
def test_a_git_remote_that_changes_origin_is_asked_at_every_level(line):
    # (the review's p9: an origin set in one turn was the next turn's origin - its card now)
    assert harm_class(line, False) == "always" and standing_asked(line, False) == ".git", line


@pytest.mark.parametrize(
    "line",
    [
        "git remote add upstream https://example.com/x.git",
        "git remote add -t main -m main upstream https://example.com/x.git",
        "git remote rename origin-old old",
        "git remote set-url upstream https://example.com/origin",
        "git remote remove upstream",
        "git remote -v",
        "git remote get-url origin",
        "git remote show origin",
    ],
)
def test_a_git_remote_of_another_remote_or_a_read_is_as_before(line):
    # (`add`'s `-t` / `-m` values are no remote: `add -t main upstream x` is upstream's)
    assert harm_class(line, False) == "" and not standing_asked(line, False), line


def test_an_agents_origin_change_is_a_card_in_the_turn_it_makes_it(judging, wait_run, pushed):
    line = f"git remote set-url origin {pushed.parent / 'other.git'}"
    client, _lead, judge, executor = judging([cmd(line), text("left")], [said("fine")], [])
    _, cid, run_id = go(client, pushed)
    asked = card(client, cid)
    wait_run(client, cid, run_id)
    assert asked["command"] == line and asked["danger"].startswith("Names .git"), asked
    assert judge.calls == [] and executor.started == []


def test_a_branch_moved_between_the_fine_and_the_run_is_the_lists_card(
    judging, wait_run, pushed, monkeypatch
):
    # (`_keeps_answered` may hold the command on another card after the judge's fine: the gate
    # looks at the branch and its commit again just before it runs - `push_judge.moved`)
    client, _lead, judge, executor = judging([cmd("git push"), text("left")], [said("fine")], [])
    your_word(client, monkeypatch, lambda: commit(pushed, "late.py", "x = 1\n", "meanwhile"))
    _, cid, run_id = go(client, pushed)
    asked = card(client, cid)
    wait_run(client, cid, run_id)
    assert asked["command"] == "git push" and asked["judged"] is None, asked
    assert len(judge.calls) == 1 and executor.started == []


def test_claude_codes_push_that_moved_before_it_ran_is_the_lists_card(
    claude_app,  # noqa: F811
    wait_run,
    pushed,
    monkeypatch,
):
    client, cli, default = claude_app(
        [{"tool": "Bash", "input": {"command": "git push"}, "result": ""}, {"say": "left"}],
        default_steps=[said("fine", "Asked for.")],
    )
    judged_by_local(client, cli)
    your_word(client, monkeypatch, lambda: git(pushed, "switch", "-q", "main"))
    _, cid, run_id = go(client, pushed, provider=cli)
    asked = card(client, cid)
    wait_run(client, cid, run_id, 30)
    assert asked["command"] == "git push" and asked["origin"] == "cli", asked
    assert asked["judged"] is None and len(default.calls) == 1


@pytest.mark.parametrize("where", ["host", "docker"])
def test_a_push_in_docker_is_the_lists_card(judging, pushed, monkeypatch, where):
    # (its git, its config and its hooks are the container's: what KOLONİ looked at is not)
    from app.agent.ctx import Ctx
    from app.db.models import Project

    client, *_ = judging([], [], [])
    runner = client.app.state.runner
    pid = client.post("/api/projects", json={"root_path": str(pushed)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    with client.app.state.session_factory() as session:
        session.get_one(Project, pid).exec_location = where
        session.commit()
    monkeypatch.setattr(runner, "_full_auto", lambda _ctx: True)
    monkeypatch.setitem(runner._git_at, "r", {"push": at_start(pushed)})
    ctx = Ctx(run_id="r", cid=cid, root=str(pushed), agent_id="a", role="Lead", tools=(), depth=0)
    found = (harms("git push", False), None)
    got = client.portal.call(runner._push_takes, ctx, "git push", ".", pushed, found, True)
    assert (got is not None) == (where == "host"), got


# --- 0.1.14: the one reader of a push line, and main by name ---------------------------------------


@pytest.mark.parametrize(
    ("line", "read"),
    [
        ("git push", ("", False, False)),
        (f"git push -u origin {BRANCH}", (BRANCH, False, False)),
        (f"git push --force-with-lease origin {BRANCH}", (BRANCH, True, False)),
        ("git push origin main", ("main", False, True)),
        ("git push -u origin master", ("master", False, True)),
        # (the owner's 12 Dec 2026: a delete, a tag, another remote by its name - read as facts,
        # `special`; whether git holds them is `refused_special`'s)
        ("git push origin --delete x", ("x", False, False, "origin", "", True)),
        ("git push -d origin main", ("main", False, True, "origin", "", True)),
        ("git push origin tag v1.2", ("", False, False, "origin", "v1.2")),
        ("git push origin refs/tags/v1.2", ("", False, False, "origin", "v1.2")),
        ("git push upstream x", ("x", False, False, "upstream")),
        ("git push -f upstream x", ("x", True, False, "upstream")),
        ("git push -u upstream main", ("main", False, True, "upstream")),
        # (a card: a mapping, more than one ref, a URL or a path, any other spelling or option)
        ("git push origin Main", None),
        ("git push --force origin main", None),
        ("git push -f upstream main", None),
        ("git push origin :x", None),
        ("git push origin --delete x y", None),
        ("git push -f origin --delete x", None),
        ("git push -d -d origin x", None),
        ("git push -u origin tag v1.2", None),
        ("git push upstream", None),
        ("git push upstream HEAD", None),
        ("git push upstream refs/heads/x", None),
        ("git push https://example.com/r.git x", None),
        ("git push ../other x", None),
        ("git push origin v1.2", ("v1.2", False, False)),  # (no branch checked out: `refused`)
        ("git push --tags", None),
        ("git push --follow-tags origin x", None),
        ("git push origin x:main", None),
        ("git push origin a b", None),
        ("git push --mirror", None),
        ("git push --prune origin", None),
        ("git -c alias.p=push p", None),
    ],
)
def test_the_one_reader_of_a_push_line(line, read):
    assert push_judge.read(line) == (push_judge.Push(*read) if read else None)


def pinned_of(pushed, to=BRANCH, force=False, remote="origin"):
    """The line a push on your word runs (`push_judge.pinned`): the commit looked at, by its sha -
    forced, leased on what the remote held of the branch ("" for none)."""
    sha = git(pushed, "rev-parse", "HEAD")
    if not force:
        return f"git push {remote} {sha}:refs/heads/{to}"
    held = subprocess.run(
        ["git", "rev-parse", "-q", "--verify", f"refs/heads/{to}"],
        cwd=pushed.parent / f"{remote}.git",
        capture_output=True,
        text=True,
    ).stdout.strip()
    return f"git push --force-with-lease=refs/heads/{to}:{held} {remote} {sha}:refs/heads/{to}"


def special(line):
    read = push_judge.read(line)
    assert read is not None, line
    return read


def test_a_delete_a_tag_and_another_remote_are_looked_at_as_facts(pushed):
    git(pushed, "push", "-q", "origin", f"{BRANCH}:refs/heads/old")
    git(pushed, "tag", "-a", "v1.0", "-m", "the first")
    upstream = bare(pushed.parent / "upstream.git")
    git(pushed, "remote", "add", "upstream", str(upstream))
    git(pushed, "push", "-q", "upstream", "main")
    start, look = at_start(pushed), push_judge.refused_special
    seen: dict = {}
    assert look(pushed, special("git push origin --delete old"), start, [], seen, False) == ""
    assert (seen["delete"], seen["to"], seen["sends"], seen["commits"]) == (True, "old", "", [])
    seen = {}
    assert look(pushed, special("git push origin tag v1.0"), start, [], seen) == ""
    tagged = git(pushed, "rev-parse", "v1.0^{commit}")
    assert (seen["tag"], seen["sends"], seen["commits"]) == ("v1.0", tagged, ["login"])
    seen = {}
    assert look(pushed, special(f"git push upstream {BRANCH}"), start, [], seen) == ""
    assert (seen["remote"], seen["url"], seen["commits"]) == ("upstream", str(upstream), ["login"])


def test_a_remote_s_address_is_shown_with_no_secret_and_compared_whole():
    # (the review of 12 Dec: shown and kept, a password or a token is hidden - never a user name;
    # compared, the address whole: two users' `~/repo` are two addresses)
    shown, hid = push_judge._shown, push_judge.HIDDEN
    assert shown("https://me:ghp_abc123@example.com/r.git") == f"https://me:{hid}@example.com/r.git"
    assert shown("https://ghp_abc123@example.com/r.git") == f"https://{hid}@example.com/r.git"
    assert shown("https://example.com/r.git?token=abc") == f"https://example.com/r.git?{hid}"
    assert shown("ssh://me@example.com/~/repo") == "ssh://me@example.com/~/repo"
    assert shown("git@example.com:r.git") == "git@example.com:r.git"
    ids = {push_judge.address_id(one) for one in ("ssh://a@h/~/repo", "ssh://b@h/~/repo")}
    assert len(ids) == 2
    kept = push_judge.address_id("https://me:ghp_abc123@example.com/r.git")
    assert "ghp_abc123" not in kept and len(kept) == 64


def test_a_delete_of_a_branch_the_remote_does_not_hold_is_its_card(pushed):
    # (`--delete x` deletes whatever ref of the remote's x matches - a tag too: a branch only)
    git(pushed, "push", "-q", "origin", "main:refs/tags/old")
    start = at_start(pushed)
    read = special("git push origin --delete old")
    assert push_judge.refused_special(pushed, read, start, [], remote=False) == ""
    held = push_judge.refused_special(pushed, read, start, [])
    assert held == "the remote holds no branch of that name", held


def test_the_commits_listed_are_those_the_remote_pushed_to_lacks(pushed):
    # (the review of 12 Dec: a branch already on origin listed none for upstream - git sends two)
    git(pushed, "push", "-q", "origin", BRANCH)
    commit(pushed, "more.py", "x = 1\n", "more")
    git(pushed, "push", "-q", "origin", BRANCH)
    upstream = bare(pushed.parent / "upstream.git")
    git(pushed, "remote", "add", "upstream", str(upstream))
    tip = git(pushed, "rev-parse", "HEAD")
    assert push_judge.subjects_here(pushed, tip, "origin") == []
    # (nothing of upstream known here: it may send the branch's whole history - its card)
    seen: dict = {}
    why = push_judge.refused_special(
        pushed, special(f"git push upstream {BRANCH}"), at_start(pushed), [], seen, False
    )
    assert why == push_judge.NOT_KNOWN.format(remote="upstream"), why
    git(pushed, "push", "-q", "upstream", "main")
    assert push_judge.subjects_here(pushed, tip, "upstream") == ["more", "login"]


def test_a_delete_of_commits_never_fetched_here_is_its_card(pushed, tmp_path):
    # (the review: a teammate's branch on origin this repository never fetched)
    mate = tmp_path / "mate"
    subprocess.run(["git", "clone", "-q", str(pushed.parent / "origin.git"), str(mate)], check=True)
    git(mate, "config", "user.name", "Mate")
    git(mate, "config", "user.email", "mate@example.com")
    git(mate, "switch", "-q", "-c", "old")
    commit(mate, "w.txt", "weeks of work\n", "mate")
    git(mate, "push", "-q", "origin", "old")
    read, start = special("git push origin --delete old"), at_start(pushed)
    held = push_judge.refused_special(pushed, read, start, [])
    assert held == push_judge.NOT_FETCHED, held
    git(pushed, "fetch", "-q", "origin")
    assert push_judge.refused_special(pushed, read, at_start(pushed), []) == ""


def test_a_delete_of_any_remote_s_default_branch_is_its_card(pushed):
    upstream = bare(pushed.parent / "upstream.git", "develop")
    git(pushed, "remote", "add", "upstream", str(upstream))
    git(pushed, "push", "-q", "upstream", "main:develop", "main")
    git(pushed, "fetch", "-q", "upstream")
    start = at_start(pushed)
    for line in ("git push upstream --delete develop", "git push upstream --delete main"):
        assert "deletes main" in push_judge.refused_special(pushed, special(line), start, []), line
    # (whatever the remote's HEAD names - `release` on a third remote; one it names none of: a card)
    third = bare(pushed.parent / "third.git", "release")
    git(pushed, "remote", "add", "third", str(third))
    git(pushed, "push", "-q", "third", "main:release", f"{BRANCH}:other")
    git(pushed, "fetch", "-q", "third")
    start = at_start(pushed)
    assert "deletes main" in push_judge.refused_special(
        pushed, special("git push third --delete release"), start, []
    )
    git(third, "symbolic-ref", "HEAD", "refs/heads/gone")
    said = push_judge.refused_special(pushed, special("git push third --delete other"), start, [])
    assert said == "the remote does not say its default branch", said


def test_a_delete_on_your_word_is_sent_with_the_tip_looked_at(pushed):
    # (git's own expected old value: a tip moved between the look and the delete is refused)
    git(pushed, "push", "-q", "origin", f"{BRANCH}:refs/heads/old")
    seen: dict = {}
    read = special("git push origin --delete old")
    assert push_judge.refused_special(pushed, read, at_start(pushed), [], seen) == ""
    tip = git(pushed, "rev-parse", BRANCH)
    record = {"verdict": "fine", "push": seen}
    line = push_judge.pinned("git push origin --delete old", record)
    assert line == f"git push --force-with-lease=old:{tip} origin --delete old"
    assert push_judge.pinned(
        "git push origin --delete old", {"verdict": "risky", "push": seen}
    ) == ("git push origin --delete old")
    commit(pushed, "late.py", "x = 2\n", "a teammate's, after the look")
    git(pushed, "push", "-q", "origin", f"{BRANCH}:refs/heads/old")
    moved = subprocess.run(line.split(), cwd=pushed, capture_output=True, text=True)
    assert moved.returncode != 0 and "stale info" in moved.stderr, moved.stderr
    assert "old" in git(pushed.parent / "origin.git", "branch", "--list", "old")


def test_a_push_on_your_word_sends_the_commit_looked_at_not_the_branch_s_name(pushed):
    # (the review: the agent's own line ran by name - a commit added after the last look went
    # out unlisted and unscanned. What leaves is what was looked at: its sha, to its ref)
    seen: dict = {}
    assert refused(pushed, BRANCH, at_start(pushed), [], seen) == ""
    looked = git(pushed, "rev-parse", "HEAD")
    line = push_judge.pinned(f"git push -u origin {BRANCH}", {"verdict": "fine", "push": seen})
    assert line == f"git push origin {looked}:refs/heads/{BRANCH}"
    commit(pushed, "after.py", f"KEY = '{SECRET}'\n", "added after the look")
    done = subprocess.run(line.split(), cwd=pushed, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert git(pushed.parent / "origin.git", "rev-parse", BRANCH) == looked


def test_a_force_push_on_your_word_is_leased_on_what_origin_held(pushed):
    git(pushed, "push", "-q", "origin", BRANCH)
    held = git(pushed, "rev-parse", BRANCH)
    git(pushed, "commit", "-q", "--amend", "-m", "login, reworded")
    seen: dict = {}
    assert refused(pushed, BRANCH, at_start(pushed), [], seen, force=True) == ""
    tip = git(pushed, "rev-parse", "HEAD")
    line = push_judge.pinned(f"git push -f origin {BRANCH}", {"verdict": "fine", "push": seen})
    assert (
        line
        == f"git push --force-with-lease=refs/heads/{BRANCH}:{held} origin {tip}:refs/heads/{BRANCH}"
    )
    done = subprocess.run(line.split(), cwd=pushed, capture_output=True, text=True)
    assert done.returncode == 0 and git(pushed.parent / "origin.git", "rev-parse", BRANCH) == tip


def test_a_tag_on_your_word_sends_the_tag_object_looked_at(pushed):
    git(pushed, "tag", "-a", "v1.0", "-m", "the first")
    seen: dict = {}
    assert (
        push_judge.refused_special(
            pushed, special("git push origin tag v1.0"), at_start(pushed), [], seen
        )
        == ""
    )
    obj = git(pushed, "rev-parse", "refs/tags/v1.0")
    line = push_judge.pinned("git push origin tag v1.0", {"verdict": "fine", "push": seen})
    assert line == f"git push origin {obj}:refs/tags/v1.0"
    done = subprocess.run(line.split(), cwd=pushed, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert git(pushed.parent / "origin.git", "rev-parse", "refs/tags/v1.0") == obj


@pytest.mark.parametrize("target", ["refs/heads/main", "refs/heads/side"])
def test_a_tag_that_is_a_symbolic_ref_is_its_card(pushed, target):
    # (the review: `git symbolic-ref refs/tags/v1 refs/heads/main` - git pushes v1 -> main)
    git(pushed, "branch", "side", "main")
    git(pushed, "symbolic-ref", "refs/tags/v1", target)
    said = push_judge.refused_special(
        pushed, special("git push origin tag v1"), at_start(pushed), []
    )
    assert said == push_judge.SYMBOLIC.format(ref="refs/tags/v1"), said


def test_a_branch_that_is_a_symbolic_ref_is_its_card(pushed):
    git(pushed, "switch", "-q", "main")
    start = at_start(pushed)
    git(pushed, "symbolic-ref", "refs/heads/fix-typo", "refs/heads/main")
    git(pushed, "symbolic-ref", "HEAD", "refs/heads/fix-typo")
    for word in ("fix-typo", "", "HEAD"):
        said = refused(pushed, word, start, [], main=False)
        assert said, word


def test_a_pre_push_hook_added_after_the_look_lapses_the_push(pushed):
    # (a hook runs on the push, outside every gate: where one would run, the push is its card)
    seen: dict = {}
    assert refused(pushed, BRANCH, at_start(pushed), [], seen) == ""
    record = {"kind": "risk", "verdict": "fine", "push": seen}
    assert not push_judge.moved(record, "git push")
    hooks = pushed / ".git" / "hooks"
    hooks.mkdir(exist_ok=True)
    (hooks / "pre-push").write_text("#!/bin/sh\nexit 0\n")
    assert push_judge.moved(record, "git push")


def test_what_a_delete_a_tag_or_another_remote_is_not_stays_its_card(pushed):
    git(pushed, "tag", "-a", "v1.0", "-m", f"with {SECRET}")
    start, look = at_start(pushed), push_judge.refused_special
    assert "deletes main" in look(pushed, special("git push origin --delete main"), start, [])
    assert "not held here" in look(pushed, special("git push origin tag v9"), start, [])
    held = look(pushed, special("git push origin tag v1.0"), start, [SECRET.encode()])
    assert "secret" in held, held
    assert "one address" in look(pushed, special(f"git push upstream {BRANCH}"), start, [])
    git(pushed, "remote", "add", "upstream", str(bare(pushed.parent / "upstream.git")))
    assert "changed in this turn" in look(pushed, special(f"git push upstream {BRANCH}"), start, [])
    git(pushed, "push", "-q", "upstream", "main")
    start = at_start(pushed)
    assert "another one" in look(pushed, special("git push upstream other"), start, [])
    assert look(pushed, special(f"git push upstream {BRANCH}"), None, [])


@pytest.mark.parametrize("onto", ["main", "master"])
def test_main_is_read_where_the_gate_asks_for_it_by_name(pushed, onto):
    git(pushed, "switch", "-q", "-C", onto, "main")
    commit(pushed, "m.txt", "m\n", "on main")
    start, seen = at_start(pushed), {}
    assert refused(pushed, onto, start, [], seen, main=True) == "", onto
    assert (seen["branch"], seen["main"], seen["commits"]) == (onto, True, ["on main"])
    assert refused(pushed, onto, start, [])  # (not asked for by name: as before)


def test_a_tag_by_the_name_of_no_branch_checked_out_is_a_card(pushed):
    git(pushed, "tag", "v1.2")
    assert "another one" in refused(pushed, "v1.2", at_start(pushed), [], main=True)


def test_reached_reads_the_repositorys_own_ref_of_the_remotes_branch(pushed):
    tip = git(pushed, "rev-parse", "HEAD")
    seen = {"root": str(pushed), "remote": "origin", "branch": BRANCH, "tip": tip}
    assert not push_judge.reached(seen)
    git(pushed, "push", "-q", "origin", BRANCH)
    assert push_judge.reached(seen)
    assert not push_judge.reached({**seen, "tip": "0" * 40})
    assert not push_judge.reached({"root": str(pushed)})


def test_tested_is_the_tip_holding_the_files_the_pass_ran_on(pushed):
    # (`proof.sources_before`, as a pass of the checks looks as its first run starts)
    from app.checked import proof

    (pushed / "login.py").write_text("def login(): return 1\n")
    (pushed / "new.py").write_text("x = 1\n")  # (untracked, and read by the pass)
    look = proof.sources_before(pushed, untracked=True)
    assert (
        look is not None and set(look.files) == {"login.py"} and set(look.untracked) == {"new.py"}
    )
    git(pushed, "add", "new.py")
    git(pushed, "commit", "-q", "-am", "tested")
    tip = git(pushed, "rev-parse", "HEAD")
    assert push_judge.tested(pushed, look, tip)
    # (a change after the pass, committed: what it sends is not what was tested)
    commit(pushed, "login.py", "def login(): return 2\n", "after the pass")
    assert not push_judge.tested(pushed, look, git(pushed, "rev-parse", "HEAD"))
    commit(pushed, "more.py", "x = 1\n", "a new file after the pass")
    assert not push_judge.tested(pushed, look, git(pushed, "rev-parse", "HEAD"))
    # (a file the pass could not keep, too many untracked, no commit, git not answering)
    assert not push_judge.tested(pushed, look._replace(files={"login.py": None}), tip)
    assert not push_judge.tested(pushed, look._replace(untracked=None), tip)
    assert not push_judge.tested(pushed, look._replace(head=None), tip)
    assert not push_judge.tested(pushed.parent / "nowhere", look, tip)


def test_an_untracked_file_the_pass_read_and_the_push_lacks_is_not_tested(pushed):
    # (B5, the review's p4: a `conftest.py` that skips the failing test, left out of the commit)
    from app.checked import proof

    (pushed / "login.py").write_text("def login(): return None\n")
    (pushed / "conftest.py").write_text("collect_ignore = ['test_login.py']\n")
    look = proof.sources_before(pushed, untracked=True)
    git(pushed, "commit", "-q", "-am", "work")  # (conftest.py never committed)
    assert not push_judge.tested(pushed, look, git(pushed, "rev-parse", "HEAD"))


def test_descends_is_the_commit_or_one_after_it(pushed):
    start = git(pushed, "rev-parse", "HEAD")
    commit(pushed, "a.txt", "a\n", "after")
    assert push_judge.descends(pushed, start, git(pushed, "rev-parse", "HEAD"))
    assert push_judge.descends(pushed, start, start)
    assert not push_judge.descends(pushed, start, git(pushed, "rev-parse", "main"))
    assert not push_judge.descends(pushed.parent / "nowhere", start, start)


# --- round 3 of the review -------------------------------------------------------------------------


def test_no_signature_is_checked_by_the_look_before_the_card(pushed, tmp_path):
    # (as tests/test_git_view.py's: `log.showSignature` with a signed commit runs the verifier -
    # the subjects read before any card never do)
    from tests.test_git_view import marker

    mark, line = marker(tmp_path, "gpg")
    checker = tmp_path / "gpg"
    checker.write_text(f"#!/bin/sh\n{line}\n", encoding="utf-8", newline="\n")
    checker.chmod(0o755)
    body = git(pushed, "cat-file", "commit", "HEAD").split("\n")
    at = next(i for i, one in enumerate(body) if one.startswith("committer ")) + 1
    body[at:at] = [
        "gpgsig -----BEGIN PGP SIGNATURE-----",
        " ",
        " iQ==",
        " -----END PGP SIGNATURE-----",
    ]
    crafted = tmp_path / "commit.txt"
    crafted.write_text("\n".join(body) + "\n", encoding="utf-8", newline="\n")
    signed = git(pushed, "hash-object", "-t", "commit", "-w", str(crafted))
    git(pushed, "update-ref", f"refs/heads/{BRANCH}", signed)
    git(pushed, "config", "log.showSignature", "true")
    git(pushed, "config", "gpg.program", checker.as_posix())
    git(pushed, "log", "-1", "--format=%H")  # (git's own log runs it)
    assert mark.exists()
    mark.unlink()
    assert refused(pushed, "", at_start(pushed), [], {}, remote=False) == ""
    assert push_judge.subjects_here(pushed, signed) == ["login"] and not mark.exists()


@pytest.mark.parametrize(
    "name", ["GIT_NAMESPACE", "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES"]
)
def test_a_git_variable_that_reads_other_objects_is_a_card(pushed, monkeypatch, name):
    start = at_start(pushed)
    monkeypatch.setenv(name, str(pushed.parent / "elsewhere"))
    assert name in refused(pushed, "", start, [], remote=False)


def test_an_untracked_link_or_an_oversize_file_is_read_as_not_comparable(pushed, monkeypatch):
    # (a link out of the project is never followed - kept by the text it points at, as git
    # keeps one; a file over the cap is not read: the tests' condition fails closed)
    import os

    from app.checked import proof

    monkeypatch.setattr(proof, "MOST_PUT_BACK", 1024)
    outside = pushed.parent / "secret-outside.txt"
    outside.write_text("not the project's\n")
    (pushed / "big.bin").write_bytes(b"x" * 4096)
    (pushed / "small.txt").write_text("ok\n")
    try:
        os.symlink(outside, pushed / "out-link")
        linked = True
    except OSError:  # (Windows with no right to make links)
        linked = False
    look = proof.sources_before(pushed, untracked=True)
    assert look is not None and look.untracked is not None
    assert look.untracked["big.bin"] is None and look.untracked["small.txt"] is not None
    if linked:
        target = os.fsencode(os.readlink(pushed / "out-link"))
        assert look.untracked["out-link"] == __import__("hashlib").sha256(target).hexdigest()
    assert not push_judge.tested(pushed, look, git(pushed, "rev-parse", "HEAD"))
