"""A push of your feature branch to the judge (0.1.11, the user's 27 Nov: "main push edilmesin,
açılan branch'in origin'ine push etme olabilir"): in a turn the user watches at Full auto, with a
judge model to answer, a plain `git push` of the checked-out branch to its own origin goes to Full
auto's judge in place of the list's card. Everything else stays the card: main, master or origin's
default branch, a force, a tag, another name or remote, git's config that sends it elsewhere,
origin's address or git's config changed in the turn, a hook a push runs, a secret in what it sends
- and every push at Ask, Auto-edit, in a turn nobody watches, or with no judge to ask. Each origin here is
a bare repository beside the project: nothing reaches a network."""

import asyncio
import json
import subprocess
import threading
import time

import pytest

from app.agent import risk_judge_mixin
from app.agent.judge_mixin import Asked
from app.db.models import Agent, Command, Conversation, now, project_of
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
        # (the address git resolves, whole, as a digest: read again as it runs - `moved`)
        "address": push_judge.address_id(str(pushed.parent / "origin.git")),
        # (and as the question and the record show it: k-push review 3)
        "url": push_judge._shown(str(pushed.parent / "origin.git")),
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
    assert "changed in this answer" in refused(pushed, "", start, [])


def test_gits_config_changed_in_the_turn_is_a_card(pushed):
    start = at_start(pushed)
    git(pushed, "config", "core.sshCommand", "ssh -o ProxyCommand=x")
    assert "changed in this answer" in refused(pushed, "", start, [])


@pytest.mark.parametrize("hook", ["pre-push", "reference-transaction"])
def test_a_hook_in_the_repository_runs_with_the_push_as_in_your_own_session(pushed, hook):
    # (the owner's "sadeleştir", 12 Dec 2026: a hook was a card; a push on your word now runs with
    # the repository's hooks, as a card's Run always did and as a push in Claude Code does)
    (pushed / ".git" / "hooks" / hook).write_text("#!/bin/sh\nexit 0\n")
    seen: dict = {}
    assert refused(pushed, "", at_start(pushed), [], seen) == ""
    git(pushed, "config", "core.hooksPath", ".husky")
    (pushed / ".husky").mkdir()
    (pushed / ".husky" / "pre-push").write_text("#!/bin/sh\nexit 0\n")
    assert not push_judge.moved({"kind": "risk", "verdict": "fine", "push": seen}, "git push")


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
        assert "changed in this answer" in refused(pushed, "", start, []), start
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
    said = refused(pushed, "", at_start(pushed), [])
    assert said == push_judge.ORIGIN_AHEAD.format(name="main"), said


def origin_ahead(pushed):
    """origin's main one commit ahead of the project, pushed from another clone - never fetched
    here (k-push-2 G105, live: "Push it to main." was refused saying origin holds no main)."""
    other = pushed.parent / "clone"
    git(pushed.parent, "clone", "-q", str(pushed.parent / "origin.git"), str(other))
    git(other, "config", "user.email", "o@x.y")
    git(other, "config", "user.name", "other")
    commit(other, "theirs.txt", "theirs\n", "theirs")
    git(other, "push", "-q", "origin", "main")


def test_an_origin_ahead_on_main_is_said_as_it_is_for_a_push_of_main(pushed):
    git(pushed, "switch", "-q", "main")
    commit(pushed, "mine.txt", "mine\n", "mine")
    start = at_start(pushed)
    origin_ahead(pushed)
    said = refused(pushed, "main", start, [], main=True)
    assert said == push_judge.ORIGIN_AHEAD.format(name="main"), said


def test_a_new_branch_where_origins_main_is_ahead_says_so(pushed):
    # (the branch is not on origin: nothing it holds is here to count from but main, ahead)
    start = at_start(pushed)
    origin_ahead(pushed)
    said = refused(pushed, "", start, [])
    assert said == push_judge.ORIGIN_AHEAD.format(name="main"), said


def test_an_origin_diverged_but_fetched_is_counted_and_git_refuses_the_push_itself(pushed):
    # (what it sends is counted from origin's main, here once fetched: KOLONİ holds nothing -
    # git's own non-fast-forward refusal sends nothing)
    git(pushed, "switch", "-q", "main")
    commit(pushed, "mine.txt", "mine\n", "mine")
    origin_ahead(pushed)
    git(pushed, "fetch", "-q", "origin")
    assert refused(pushed, "main", at_start(pushed), [], main=True) == ""
    done = subprocess.run(["git", "push", "origin", "main"], cwd=pushed, capture_output=True)
    assert done.returncode != 0, done.stderr


def test_an_origin_that_does_not_answer_is_a_card(pushed):
    git(pushed, "remote", "set-url", "origin", str(pushed.parent / "gone.git"))
    assert refused(pushed, "", at_start(pushed), [])


# --- the gate: a watched Full auto turn, one key (0.2.1) -----------------------------------------


def your_word(client, monkeypatch, then=None):
    """The push question's yes given (`JudgeMixin._push_leave`: "Push it." found as the user's - its
    own suite: tests/test_push_leave.py). `then`: done once it held and the push was looked at again
    (`_push_goes`), before it runs."""
    runner = client.app.state.runner
    goes = runner._push_goes

    async def leave(ctx, _push):
        with runner._factory() as session:
            project = project_of(session, session.get_one(Conversation, ctx.cid))
            digest = runner._push_words(session, ctx, project)[1]
        return Asked(leave=push_ask.Leave("Push it.", False, "Asked."), digest=digest)

    async def then_goes(*args):
        got = await goes(*args)
        if then is not None:
            then()
        return got

    monkeypatch.setattr(runner, "_push_leave", leave)
    monkeypatch.setattr(runner, "_push_goes", then_goes)


def day(asks, quote="", **more):
    """The judge model's answer to the push question (`push_ask.says`)."""
    fields = {"negated": False, "taken_back": False, "condition": "none", "standing": False}
    said_ = {"asks": asks, "quote": quote, **fields, "named": [], "why": "x", **more}
    return text(json.dumps(said_), i=30, o=10)


@pytest.mark.parametrize(
    "line", ["git push", f"git push -u origin {BRANCH}", "git push origin HEAD"]
)
def test_your_word_pushes_the_feature_branch_and_the_risk_judge_never_looks(
    judging, wait_run, pushed, line, monkeypatch
):
    client, _lead, judge, executor = judging([cmd(line), text("pushed")], [], [Script([])])
    your_word(client, monkeypatch)
    _, cid, run_id = go(client, pushed)
    (ran,) = wait_run(client, cid, run_id)["commands"]
    # (what was looked at leaves, by its sha, run by KOLONİ's own git - no shell: the line as the
    # record shows it, and what ran beside it)
    assert ran["status"] == "exited" and executor.started == [] and ran["command"] == line, ran
    assert git(pushed.parent / "origin.git", "rev-parse", BRANCH) == git(
        pushed, "rev-parse", "HEAD"
    )
    judged = ran["judged"]
    assert (judged["kind"], judged["verdict"], judged["quote"]) == ("risk", "fine", "Push it.")
    assert judged["why"] == "Asked."
    with client.app.state.session_factory() as session:  # (the record keeps what ran too)
        assert session.get_one(Command, ran["id"]).judged["ran_as"] == pinned_of(pushed)
    assert judge.calls == []  # (the one key: no risk judge for a push)


def card_says(client, cid, asked):
    """What a card says beside its list's sentence: its tool call's `why_asked` (the card's `why`)."""
    calls = client.get(f"/api/conversations/{cid}").json()["tool_calls"]
    return next(one["why_asked"] for one in calls if one["id"] == asked["tool_call_id"])


def test_the_judges_why_on_a_push_s_record_is_masked(judging, wait_run, pushed, monkeypatch):
    token = "ghp_" + "a1B2c3D4e5" * 4
    monkeypatch.setenv("PUSH_REASON_TOKEN", token)
    client, _lead, _judge, _executor = judging(
        [cmd("git push"), text("pushed")],
        [day("yes", "Push it.", why=f"They asked; it sends {token} off.")],
        [Script([])],
    )
    _, cid, run_id = go(client, pushed, "Push it.")
    (ran,) = wait_run(client, cid, run_id)["commands"]
    assert ran["status"] == "exited" and ran["judged"]["why"].startswith("They asked; it sends ")
    assert token not in ran["judged"]["why"], ran


def test_a_risky_command_and_a_push_the_question_says_no_to_are_both_refused(
    judging, wait_run, pushed
):
    # (K3's delete the judge calls risky: refused, as before; the push after it: the push
    # question's no - refused too, told why and the user's way out, never a card)
    from app.agent.judge_mixin import PUSH_NO_SENTENCE

    client, lead, judge, executor = judging(
        [cmd("rm -rf src", id="k1"), cmd("git push", id="k2"), text("left it")],
        [said("risky", "Not asked for."), day("no")],
        [],
    )
    _, cid, run_id = go(client, pushed, risky="refuse")
    refused_one, pushed_one = wait_run(client, cid, run_id)["commands"]
    assert (refused_one["status"], refused_one["judged"]["verdict"]) == ("refused", "refuse")
    assert (pushed_one["status"], pushed_one["judged"]["why"]) == ("refused", PUSH_NO_SENTENCE)
    assert lead.calls[1][-1]["content"] == REFUSED and executor.started == []
    assert lead.calls[2][-1]["content"] == risk_judge_mixin.PUSH_NO.format(why=PUSH_NO_SENTENCE)
    assert len(judge.calls) == 2


def card(client, cid):
    """The command waiting on its card, turned down - a ceiling of 30 s, not 5: a push's look at
    git, before the question and again after it, is some 20 git calls, seconds under load."""

    def proposed():
        snap = client.get(f"/api/conversations/{cid}").json()
        return [one for one in snap["commands"] if one["status"] == "proposed"]

    (asked,) = until(proposed, 30)
    assert client.post(f"/api/commands/{asked['id']}/reject", headers=OWN).status_code == 200
    return asked


def refused_unasked(client, cid, run_id, wait_run, judge, executor, line):
    """The one command of the turn, refused with no card and no model asked: its row."""
    (ran,) = wait_run(client, cid, run_id, 30)["commands"]
    assert (ran["command"], ran["status"]) == (line, "refused"), ran
    assert ran["judged"]["not_pushed"] and ran["judged"]["model"] == "", ran
    assert judge.calls == [] and executor.started == []
    return ran


@pytest.mark.parametrize(
    "line",
    [
        "git push origin main",  # (main by name, another branch checked out)
        "git push --tags",
        f"git push upstream {BRANCH}",  # (no such remote)
        "git push origin other",
    ],
)
def test_what_kolonis_look_holds_is_refused_before_anyone_is_asked(judging, wait_run, pushed, line):
    git(pushed, "branch", "other")
    client, _lead, judge, executor = judging([cmd(line), text("left")], [], [])
    _, cid, run_id = go(client, pushed)
    ran = refused_unasked(client, cid, run_id, wait_run, judge, executor, line)
    assert ran["judged"]["why"], ran


def test_with_no_judge_model_a_push_goes_on_the_orchestrators_reading(
    judging, wait_run, pushed, monkeypatch
):
    # (the owner, 19 Dec 2026: where the judge cannot look, the Orchestrator's own reading of the
    # user's words stands - said plainly on its record and its row)
    from app.agent.judge_mixin import NO_JUDGE

    client, _lead, judge, executor = judging([cmd("git push"), text("pushed")], [], [Script([])])
    monkeypatch.setattr("app.agent.judge_mixin.judge_pick", lambda *_a, **_k: None)
    _, cid, run_id = go(client, pushed, "Push it.")
    (ran,) = wait_run(client, cid, run_id)["commands"]
    assert ran["status"] == "exited" and sent_on_word(pushed), ran
    assert (ran["judged"]["unjudged"], ran["judged"].get("quote", "")) == (NO_JUDGE, "")
    assert judge.calls == [] and executor.started == []


def test_with_the_judge_switched_off_a_push_goes_on_the_push_question_all_the_same(
    judging, wait_run, pushed
):
    # (0.2.1: the push question is a push's own key, never Full auto's judge's - no card)
    client, _lead, judge, executor = judging(
        [cmd("git push"), text("pushed")], [day("yes", "Push it.")], [Script([])]
    )
    client.post("/api/projects", json={"root_path": str(pushed)})
    off = client.patch("/api/settings", json={"full_auto_judge": False}, headers=OWN)
    assert off.status_code == 200
    _, cid, run_id = go(client, pushed, "Push it.")
    (ran,) = wait_run(client, cid, run_id)["commands"]
    assert ran["status"] == "exited" and ran["judged"]["quote"] == "Push it.", ran
    assert len(judge.calls) == 1 and executor.started == [] and sent_on_word(pushed)


def test_a_to_do_tasks_answer_is_asked_saying_who_started_it(judging, wait_run, pushed):
    # (the owner, 20 Dec 2026: no longer refused in code - the question says first that KOLONİ
    # started the answer, so only a standing word of theirs can cover the push)
    from app.agent.judge_mixin import PUSH_NO_SENTENCE
    from app.judge import push_ask
    from tests.test_todo_chat import do_in_chat, ended

    client, _lead, judge, executor = judging([cmd("git push"), text("done")], [day("no")], [])
    pid = client.post("/api/projects", json={"root_path": str(pushed)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    assert client.patch(
        f"/api/conversations/{cid}", json={"permission_mode": "full_auto"}, headers=OWN
    ).is_success
    task_id = client.post(
        f"/api/projects/{pid}/backlog", json={"title": "ship the login"}, headers=OWN
    ).json()["id"]
    client.headers.update(OWN)
    do_in_chat(client, pid, [task_id], cid)
    ended(client, cid, 1)
    (ran,) = client.get(f"/api/conversations/{cid}").json()["commands"]
    assert (ran["status"], ran["judged"]["why"]) == ("refused", PUSH_NO_SENTENCE), ran
    (asked,) = [one[0]["content"] for one in judge.calls]
    assert push_ask.STARTED_FACT.format(what="a To-do task's work") in asked, asked
    assert executor.started == []


def test_origin_changed_in_the_turn_is_refused(judging, wait_run, pushed):
    async def changed_then_push(_on_delta):
        # (after the turn began: what it goes by was read then)
        elsewhere = bare(pushed.parent / "elsewhere.git")
        git(pushed, "push", "-q", str(elsewhere), "main")
        git(pushed, "remote", "set-url", "origin", str(elsewhere))
        return cmd("git push")

    client, _lead, judge, executor = judging([changed_then_push, text("left")], [], [])
    _, cid, run_id = go(client, pushed)
    ran = refused_unasked(client, cid, run_id, wait_run, judge, executor, "git push")
    assert "changed in this answer" in ran["judged"]["why"], ran


def test_a_secret_of_this_machine_in_what_it_sends_is_refused(
    judging, wait_run, pushed, monkeypatch
):
    token = "ghp_" + "a1B2c3D4e5" * 4
    monkeypatch.setenv("PUSH_TEST_TOKEN", token)
    commit(pushed, "settings.py", f"TOKEN = '{token}'\n")
    client, _lead, judge, executor = judging([cmd("git push"), text("left")], [], [])
    your_word(client, monkeypatch)  # (its yes: only then is origin asked what it would send)
    _, cid, run_id = go(client, pushed)
    (ran,) = wait_run(client, cid, run_id)["commands"]
    assert (ran["command"], ran["status"]) == ("git push", "refused") and executor.started == []
    assert "holds a secret" in ran["judged"]["why"], ran


def test_your_push_it_goes_on_the_push_questions_yes(judging, wait_run, pushed):
    client, _lead, judge, executor = judging(
        [cmd("git push"), text("pushed")], [day("yes", "Push it.", why="Asked for.")], [Script([])]
    )
    _, cid, run_id = go(client, pushed, "Push it.")
    (ran,) = wait_run(client, cid, run_id)["commands"]
    assert ran["status"] == "exited" and ran["judged"]["quote"] == "Push it.", ran
    assert len(judge.calls) == 1 and JUDGE_ASKED not in judge.calls[0][0]["content"]


def test_your_push_it_the_question_says_no_to_is_refused(judging, wait_run, pushed):
    from app.agent.judge_mixin import PUSH_NO_SENTENCE

    client, lead, judge, executor = judging([cmd("git push"), text("left")], [day("no")], [])
    _, cid, run_id = go(client, pushed, "Push it.")
    (ran,) = wait_run(client, cid, run_id)["commands"]
    assert (ran["status"], ran["judged"]["why"]) == ("refused", PUSH_NO_SENTENCE), ran
    assert lead.calls[1][-1]["content"] == risk_judge_mixin.PUSH_NO.format(why=PUSH_NO_SENTENCE)
    assert len(judge.calls) == 1 and executor.started == []


def test_your_push_it_on_main_is_told_to_the_judge_as_main(judging, wait_run, pushed):
    # (a bare "push it" while on main: the question names main and says a plain "push it" asks
    # for no push to main - the judge's reading, no code comparing kinds since 20 Dec 2026)
    from app.agent.judge_mixin import PUSH_NO_SENTENCE

    git(pushed, "switch", "-q", "main")
    client, _lead, judge, executor = judging([cmd("git push"), text("left")], [day("no")], [])
    _, cid, run_id = go(client, pushed, "Push it.")
    (ran,) = wait_run(client, cid, run_id)["commands"]
    assert ran["status"] == "refused" and executor.started == [], ran
    assert ran["judged"]["why"] == PUSH_NO_SENTENCE, ran
    (asked,) = [one[0]["content"] for one in judge.calls]
    assert 'a plain "push it" asks for no push to main - then answer "no"' in asked


def test_with_the_switch_turned_off_while_it_looked_the_yes_still_holds(judging, wait_run, pushed):
    looked, release = threading.Event(), threading.Event()

    async def held(_on_delta):
        looked.set()
        await asyncio.to_thread(release.wait, scaled(20))
        return day("yes", "Push it.")

    client, _lead, judge, executor = judging([cmd("git push"), text("left")], [held], [Script([])])
    _pid, cid, run_id = go(client, pushed, "Push it.")
    assert looked.wait(scaled(10))
    assert client.patch("/api/settings", json={"full_auto_judge": False}, headers=OWN).is_success
    release.set()
    (ran,) = wait_run(client, cid, run_id)["commands"]
    # (the switch is Full auto's judge's, no part of the push's key: the yes runs it)
    assert ran["status"] == "exited" and ran["judged"]["quote"] == "Push it.", ran
    assert len(judge.calls) == 1 and executor.started == [] and sent_on_word(pushed)


def test_claude_codes_own_push_is_refused_and_told_to_use_kolonis_git_tool(
    claude_app,  # noqa: F811
    wait_run,
    pushed,
):
    # (the re-check of 12 Dec: a CLI's own shell runs its push by name - KOLONİ cannot run what was
    # looked at in its place: refused, told the way that works)
    client, cli, default = claude_app(
        [{"tool": "Bash", "input": {"command": "git push"}, "result": ""}, {"say": "left"}],
        default_steps=[],
    )
    judged_by_local(client, cli)
    _, cid, run_id = go(client, pushed, "Push it.", provider=cli)
    (ran,) = wait_run(client, cid, run_id, 30)["commands"]
    assert (ran["command"], ran["origin"], ran["status"]) == ("git push", "cli", "refused"), ran
    assert ran["judged"]["why"] == risk_judge_mixin.CLI_PUSH and default.calls == []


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


def test_a_branch_moved_between_the_yes_and_the_run_is_refused(
    judging, wait_run, pushed, monkeypatch
):
    # (the gate looks at the branch and its commit again just before it runs - `push_judge.moved`:
    # what was looked at is what leaves, else nothing; refused, no card)
    client, lead, judge, executor = judging([cmd("git push"), text("left")], [], [])
    your_word(client, monkeypatch, lambda: commit(pushed, "late.py", "x = 1\n", "meanwhile"))
    _, cid, run_id = go(client, pushed)
    (ran,) = wait_run(client, cid, run_id)["commands"]
    assert (ran["status"], ran["judged"]["why"]) == ("refused", push_judge.MOVED_PUSH), ran
    assert lead.calls[1][-1]["content"] == push_judge.PUSH_AGAIN.format(
        why=push_judge.MOVED_PUSH.rstrip(". ")
    )
    assert judge.calls == [] and executor.started == []


def test_a_plain_push_at_the_projects_top_is_the_push_questions_to_take(
    judging, pushed, monkeypatch
):
    from app.agent.ctx import Ctx

    client, *_ = judging([], [], [])
    runner = client.app.state.runner
    pid = client.post("/api/projects", json={"root_path": str(pushed)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    monkeypatch.setitem(runner._git_at, "r", {"push": at_start(pushed)})
    ctx = Ctx(run_id="r", cid=cid, root=str(pushed), agent_id="a", role="Lead", tools=(), depth=0)
    found = (harms("git push", False), None)
    got = client.portal.call(runner._push_takes, ctx, "git push", ".", pushed, found, True)
    assert isinstance(got, dict) and got["branch"] == BRANCH, got


# --- 0.2.0: the one reader of a push line, and main by name ---------------------------------------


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


def sent_on_word(pushed, to=BRANCH, remote="origin"):
    """Whether KOLONİ's own git sent the commit looked at (HEAD's) to `to` on `remote`'s bare
    repository - a push on your word runs no command of the agent's (`push_judge.run_pinned`)."""
    there = subprocess.run(
        ["git", "rev-parse", "-q", "--verify", f"refs/heads/{to}"],
        cwd=pushed.parent / f"{remote}.git",
        capture_output=True,
        text=True,
    ).stdout.strip()
    return there == git(pushed, "rev-parse", "HEAD")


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
    # (before the remote is asked no commit list is kept: the question reads this repository's
    # own - `JudgeMixin._push_described`)
    assert (seen["delete"], seen["to"], seen["sends"], "commits" in seen) == (
        True,
        "old",
        "",
        False,
    )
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
    args = push_judge.pinned({"verdict": "fine", "push": seen})
    assert args == (f"--force-with-lease=old:{tip}", "origin", "--delete", "old")
    assert push_judge.pinned({"verdict": "risky", "push": seen}) is None
    commit(pushed, "late.py", "x = 2\n", "a teammate's, after the look")
    git(pushed, "push", "-q", "origin", f"{BRANCH}:refs/heads/old")
    code, said = push_judge.run_pinned(pushed, args)
    assert code != 0 and "stale info" in said, said
    assert "old" in git(pushed.parent / "origin.git", "branch", "--list", "old")


def test_a_push_on_your_word_sends_the_commit_looked_at_not_the_branch_s_name(pushed):
    # (the review: the agent's own line ran by name - a commit added after the last look went
    # out unlisted and unscanned. What leaves is what was looked at: its sha, to its ref)
    seen: dict = {}
    assert refused(pushed, BRANCH, at_start(pushed), [], seen) == ""
    looked = git(pushed, "rev-parse", "HEAD")
    args = push_judge.pinned({"verdict": "fine", "push": seen})
    assert args == ("origin", f"{looked}:refs/heads/{BRANCH}")
    commit(pushed, "after.py", f"KEY = '{SECRET}'\n", "added after the look")
    code, said = push_judge.run_pinned(pushed, args)
    assert code == 0, said
    assert git(pushed.parent / "origin.git", "rev-parse", BRANCH) == looked


def test_a_force_push_on_your_word_is_leased_on_what_origin_held(pushed):
    git(pushed, "push", "-q", "origin", BRANCH)
    held = git(pushed, "rev-parse", BRANCH)
    git(pushed, "commit", "-q", "--amend", "-m", "login, reworded")
    seen: dict = {}
    assert refused(pushed, BRANCH, at_start(pushed), [], seen, force=True) == ""
    tip = git(pushed, "rev-parse", "HEAD")
    args = push_judge.pinned({"verdict": "fine", "push": seen})
    lease = f"--force-with-lease=refs/heads/{BRANCH}:{held}"
    assert args == (lease, "origin", f"{tip}:refs/heads/{BRANCH}")
    code, said = push_judge.run_pinned(pushed, args)
    assert code == 0 and git(pushed.parent / "origin.git", "rev-parse", BRANCH) == tip, said


def test_a_tag_on_your_word_sends_the_tag_object_looked_at(pushed):
    git(pushed, "tag", "-a", "v1.0", "-m", "the first")
    seen: dict = {}
    read = special("git push origin tag v1.0")
    assert push_judge.refused_special(pushed, read, at_start(pushed), [], seen) == ""
    obj = git(pushed, "rev-parse", "refs/tags/v1.0")
    args = push_judge.pinned({"verdict": "fine", "push": seen})
    assert args == ("origin", f"{obj}:refs/tags/v1.0")
    code, said = push_judge.run_pinned(pushed, args)
    assert code == 0, said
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


def test_what_a_delete_a_tag_or_another_remote_is_not_stays_its_card(pushed):
    git(pushed, "tag", "-a", "v1.0", "-m", f"with {SECRET}")
    start, look = at_start(pushed), push_judge.refused_special
    assert "deletes main" in look(pushed, special("git push origin --delete main"), start, [])
    assert "not held here" in look(pushed, special("git push origin tag v9"), start, [])
    held = look(pushed, special("git push origin tag v1.0"), start, [SECRET.encode()])
    assert "secret" in held, held
    assert "one address" in look(pushed, special(f"git push upstream {BRANCH}"), start, [])
    git(pushed, "remote", "add", "upstream", str(bare(pushed.parent / "upstream.git")))
    assert "changed in this answer" in look(
        pushed, special(f"git push upstream {BRANCH}"), start, []
    )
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


# --- 0.2.1: one key - what code still holds of a push ------------------------------------------


def test_a_pull_request_s_record_is_never_pinned_nor_moved_and_a_refusal_is_masked():
    # (take_in's push is KOLONİ's own `git.push_one`: its record holds no pin - gate (e))
    pr = {"kind": "risk", "verdict": "fine", "pr": {"branch": "koloni/x", "into": "main"}}
    assert push_judge.pinned(pr) is None and not push_judge.moved(pr, "git push origin koloni/x")
    assert push_judge.settled(pr) and not push_judge.settled({"kind": "risk", "verdict": "fine"})
    held = push_judge.refusal("origin said: https://me:ghp_" + "a1B2c3D4e5" * 4 + "@h/r.git\nx")
    assert held["verdict"] == "refuse" and held["not_pushed"] and not held["looked"], held
    assert "ghp_" not in held["why"] and "\n" not in held["why"], held
    assert (
        held["told"].startswith("KOLONİ did not push: origin said: ") and "ghp_" not in held["told"]
    )
    assert not push_judge.moved(held, "git push")  # (a refusal is settled as it is)


def answer_start(runner, monkeypatch, run_id, start):
    """Put `start` in as the answer `run_id`'s start of the git, as while it runs - once the
    answer's own cleanup (`_forget_run`: it pops `_git_at`, and runs AFTER the run row says
    completed - on Python 3.13 / 3.14 a while after) has run, or it would pop this one."""
    deadline = time.monotonic() + scaled(20)
    while run_id in runner._git_at and time.monotonic() < deadline:
        time.sleep(0.01)
    assert run_id not in runner._git_at, ("the answer's cleanup did not run", runner._git_at.keys())
    monkeypatch.setitem(runner._git_at, run_id, start)


def answer_began(runner, pushed, monkeypatch, run_id):
    """The answer `run_id`'s start of the project's git as `_git_start` reads it (its run over: a
    live answer keeps it while it runs)."""
    from app import git as app_git

    start = {**app_git.where(pushed), "push": at_start(pushed)}
    answer_start(runner, monkeypatch, run_id, start)


def copy_of(runner, pushed, monkeypatch, branch="koloni/sub"):
    """A sub-agent's branch worktree of `pushed` (as `copies.make_branch` makes one), with what a
    push from it goes by read in it (`Copy.push_at`), its owner "a"'s copy."""
    from app.workspace import copies

    root = pushed.parent / "sub-copy"
    git(pushed, "worktree", "add", "-q", "-b", branch, str(root))
    commit(root, "sub.txt", "sub\n", "the sub-agent's work")
    made = copies.Copy(pushed, root, {}, {}, {}, branch=branch, push_at=at_start(root))
    monkeypatch.setitem(runner._copies, "a", made)
    monkeypatch.setattr(runner, "_works_in", lambda _ctx: "a")
    return made


@pytest.mark.parametrize("asks", ["yes", "no"])
def test_a_sub_agents_push_from_its_worktree_is_asked_as_any_push(
    judging,  # noqa: F811
    wait_run,
    pushed,  # noqa: F811
    monkeypatch,
    asks,
):
    # (the owner, 20 Dec 2026: asked the same question as the Orchestrator's - its pin, its config's
    # look and what it sends read in ITS worktree, the record and the row naming it)
    from functools import partial

    from app.agent.ctx import Ctx
    from app.nights import decisions

    answer = day("yes", "Push it.") if asks == "yes" else day("no")
    client, _lead, judge, _executor = judging([text("ok")], [answer], [])
    runner = client.app.state.runner
    _pid, cid, run_id = go(client, pushed, "Push it.")
    wait_run(client, cid, run_id)
    answer_began(runner, pushed, monkeypatch, run_id)
    made = copy_of(runner, pushed, monkeypatch)
    with client.app.state.session_factory() as session:  # (its usage is kept on an agent's row)
        agent = session.query(Agent).filter_by(run_id=run_id).first().id
    ctx = Ctx(
        run_id=run_id, cid=cid, root=str(pushed), agent_id=agent, role="Coder", tools=(), depth=1
    )
    line = "git push -u origin koloni/sub"
    # (its way in at `_command_call`: a push line KOLONİ reads is no reason of the worktree's own -
    # it reaches the push question, not a card; any other git beyond its work there still asks)
    assert runner._branch_asks(ctx, line, True) == ""
    assert runner._branch_asks(ctx, "git stash", True), "a stash in its worktree is asked"
    found = (harms(line, False), None)
    judged = partial(runner._risk_judged, exempt=False, cli=False)
    why, record = client.portal.call(judged, ctx, line, ".", made.root, found)
    (asked,) = [one[0]["content"] for one in judge.calls]
    assert 'branch: "koloni/sub"' in asked and "the sub-agent's work" in asked, asked
    assert "in hand: yes - " in asked, asked  # (its worktree's branch is its own work, by making)
    if asks == "no":
        assert why == "" and record["verdict"] == "refuse" and record["not_pushed"], record
        assert "Do not try this push again in this answer" in record["told"]
        return
    tip = git(made.root, "rev-parse", "HEAD")
    assert (record["push"]["root"], record["push"]["branch"]) == (str(made.root), "koloni/sub")
    assert record["by"] == "Coder", record
    assert record["ran_as"] == f"git push origin {tip}:refs/heads/koloni/sub", record
    code, said_ = push_judge.run_pinned(made.root, push_judge.pinned(record))
    assert code == 0, said_
    assert git(pushed.parent / "origin.git", "rev-parse", "koloni/sub") == tip
    row = decisions._pushed_row("c1", record, decisions.utc(now()), (cid, "chat"), ("exited", 0))
    assert row.what.startswith(
        "Pushed koloni/sub to origin (by Coder) - on KOLONİ's judge's reading"
    ), row.what


def _sub_agent(client, runner, pushed, monkeypatch, run_id, cid):
    from app.agent.ctx import Ctx

    with client.app.state.session_factory() as session:
        agent = session.query(Agent).filter_by(run_id=run_id).first().id
    return Ctx(
        run_id=run_id, cid=cid, root=str(pushed), agent_id=agent, role="Coder", tools=(), depth=1
    )


def test_a_copy_made_after_origin_was_re_pointed_in_the_answer_pushes_nothing(
    judging,  # noqa: F811
    wait_run,
    pushed,  # noqa: F811
    monkeypatch,
):
    # (k-push review 3, p4: the answer begins, origin's pushurl is set to another repository, THEN
    # the copy is made - its own start reads the changed config: the project's, as the answer
    # began, holds it. A plain push's record shows origin's address)
    from functools import partial

    client, _lead, judge, _executor = judging([text("ok")], [day("yes", "Push it.")] * 2, [])
    runner = client.app.state.runner
    _pid, cid, run_id = go(client, pushed, "Push it.")
    wait_run(client, cid, run_id)
    answer_began(runner, pushed, monkeypatch, run_id)
    other = bare(pushed.parent / "other.git")
    git(pushed, "push", "-q", str(other), "main")
    git(pushed, "config", "remote.origin.pushurl", str(other))
    made = copy_of(runner, pushed, monkeypatch)
    ctx = _sub_agent(client, runner, pushed, monkeypatch, run_id, cid)
    line = "git push -u origin koloni/sub"
    judged = partial(runner._risk_judged, exempt=False, cli=False)
    why, record = client.portal.call(judged, ctx, line, ".", made.root, (harms(line, False), None))
    assert record["verdict"] == "refuse" and record["why"] == push_judge.CONFIG_MOVED, record
    assert judge.calls == [], "refused before the question"
    assert "koloni/sub" not in git(other, "branch", "--list")
    assert "in this answer" in record["told"] and "turn" not in record["told"], record


def test_a_copys_push_of_another_branch_is_not_in_hand_by_making(
    judging,  # noqa: F811
    wait_run,
    pushed,  # noqa: F811
    monkeypatch,
):
    # (k-push review 3, point 9: only the copy's own branch is its work by making)
    from functools import partial

    git(pushed, "branch", "old-work", "main")
    client, _lead, judge, _executor = judging([text("ok")], [day("no")], [])
    runner = client.app.state.runner
    _pid, cid, run_id = go(client, pushed, "Push it.")
    wait_run(client, cid, run_id)
    answer_began(runner, pushed, monkeypatch, run_id)
    made = copy_of(runner, pushed, monkeypatch)
    git(made.root, "switch", "-q", "old-work")
    commit(made.root, "old.txt", "x\n", "older, other work")
    ctx = _sub_agent(client, runner, pushed, monkeypatch, run_id, cid)
    line = "git push -u origin old-work"
    judged = partial(runner._risk_judged, exempt=False, cli=False)
    client.portal.call(judged, ctx, line, ".", made.root, (harms(line, False), None))
    (asked,) = [one[0]["content"] for one in judge.calls]
    assert 'branch: "old-work"' in asked and "in hand: no - " in asked, asked


def test_a_push_from_a_copy_git_holds_nothing_of_and_a_clis_own_are_refused(
    judging,  # noqa: F811
    pushed,  # noqa: F811
    monkeypatch,
):
    # (mechanics: a copy not made yet, or one of files with no branch, has no work of its own in
    # git to push; a CLI's own push passes no judge - each refused before anything else)
    from functools import partial

    from app.agent.ctx import Ctx
    from app.workspace import copies

    client, *_ = judging([], [], [])
    runner = client.app.state.runner
    pid = client.post("/api/projects", json={"root_path": str(pushed)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    ctx = Ctx(run_id="r", cid=cid, root=str(pushed), agent_id="a", role="Coder", tools=(), depth=1)
    monkeypatch.setattr(runner, "_works_in", lambda _ctx: "a")
    found = (harms("git push", False), None)
    files = copies.Copy(pushed, pushed.parent / "files", {}, {}, {})
    for copy, cli, held in (
        (None, False, risk_judge_mixin.COPY_NOT_MADE),
        (files, False, risk_judge_mixin.COPY_NO_GIT),
        (None, True, risk_judge_mixin.CLI_PUSH),
        (files, True, risk_judge_mixin.CLI_PUSH),
    ):
        if copy is None:
            runner._copies.pop("a", None)
        else:
            monkeypatch.setitem(runner._copies, "a", copy)
        judged = partial(runner._risk_judged, exempt=True, cli=cli)
        why, record = client.portal.call(judged, ctx, "git push", ".", pushed, found)
        assert why == "" and record["why"] == held, record
        # (k-push-2 G106: a CLI's own push is told the way to send it - never "do not push
        # another way" beside it; a copy with no branch is a hold)
        told = push_judge.PUSH_AGAIN if cli else risk_judge_mixin.PUSH_HELD
        assert record["told"] == told.format(why=held)


def test_made_from_is_no_fact_after_a_rename_and_reads_branch_names_by_lf_alone(pushed):
    # (k-push review 4, p17: a branch there as the answer began and renamed in it is no branch
    # made in this answer; a name holding U+2028 / U+0085 / U+2029 is one name, never "main".
    # Review 5, O2: one renamed at main's own commit is git's state of one made from main - that
    # one keeps the made-from fact, so this one holds work of its own)
    git(pushed, "switch", "-q", "-c", "old-work", "main")
    commit(pushed, "old.txt", "x\n", "old work")
    git(pushed, "switch", "-q", BRANCH)
    start = at_start(pushed)
    git(pushed, "branch", "-m", "old-work", "hotfix")
    tip = git(pushed, "rev-parse", "refs/heads/hotfix")
    assert push_judge.made_from(pushed, tip, start["tips"]) is None
    main = git(pushed, "rev-parse", "refs/heads/main")
    for at, sep in enumerate(("\u2028", "\x85", "\u2029")):
        odd = f"main{sep}x"
        git(pushed, "branch", odd, "main")
        git(pushed, "switch", "-q", odd)
        commit(pushed, f"o{at}.txt", "x\n", "other work, never asked")
        git(pushed, "switch", "-q", BRANCH)
        start = at_start(pushed)
        assert start["tips"]["main"] == main and odd in start["tips"], sorted(start["tips"])
        git(pushed, "switch", "-q", "-c", f"fix{at}", odd)
        commit(pushed, f"f{at}.txt", "x\n", "the fix")
        made = push_judge.made_from(pushed, git(pushed, "rev-parse", "HEAD"), start["tips"])
        assert made == [odd], made
        git(pushed, "switch", "-q", BRANCH)


# --- k-push-2 G106: a line not read is told how to send it, never "do not push another way" ------


@pytest.mark.parametrize(
    ("line", "word", "remote"),
    [
        ("git push origin feat", "feat", "origin"),
        ("git push -u origin feat", "feat", "origin"),
        ("git push origin main", "main", "origin"),
        ("git push --force-with-lease origin feat", "feat", "origin"),
        ("git push -f origin feat", "feat", "origin"),
        ("git push --force-with-lease=feat origin feat", "feat", "origin"),
        ("git push --force-with-lease=feat:0123abcd origin feat", "feat", "origin"),
        ("git push --force-with-lease=refs/heads/feat:0123abcd origin feat", "feat", "origin"),
        ("git push -u mirror feat", "feat", "mirror"),
        ("git push --force-with-lease=feat:0123abcd mirror feat", "feat", "mirror"),
        ("git push mirror --delete feat", "feat", "mirror"),
        ("git push mirror tag v1", "", "mirror"),
    ],
)
def test_the_forms_the_unread_refusal_names_are_read(line, word, remote):
    # (NOT_READ_PUSH says these, exactly: a lease's value on the branch it pushes is read as the
    # plain lease - KOLONİ's own push leases on what origin holds as it looks, `pinned`)
    read = push_judge.read(line)
    assert read is not None and (read.word, read.remote) == (word, remote), (line, read)
    assert read.force == ("force" in line or " -f " in line), (line, read)


@pytest.mark.parametrize(
    "line",
    [
        # (the live line of G106: a force push of main is read in no form - the user pushes it)
        "git push --force-with-lease=refs/heads/main:0123abcd origin main:refs/heads/main",
        "git push --force origin main",
        "git push --force-with-lease=main:0123abcd origin main",
        "git push --force-with-lease=other:0123abcd origin feat",  # (a lease of another ref)
        "git push --force-with-lease=feat:0123abcd --force-with-lease=feat origin feat",
        "git push --force-with-lease=feat:0123abcd origin feat; rm -rf x",
        "git push --force-with-lease=feat:zz origin feat",  # (no sha)
    ],
)
def test_what_the_unread_refusal_says_is_not_read_is_not(line):
    assert push_judge.read(line) is None, line


def test_a_line_not_read_is_told_how_to_send_it_and_a_hold_not_to_push_another_way():
    refused = risk_judge_mixin.RiskJudgeMixin._push_refused
    for why in (
        risk_judge_mixin.NOT_READ_PUSH,
        risk_judge_mixin.CLI_PUSH,
        risk_judge_mixin.WORDS_MOVED_PUSH,
        push_judge.MOVED_PUSH,
        push_judge.OTHER_UPSTREAM,
        push_judge.CONFIG_MOVED,
        push_judge.ORIGIN_AHEAD.format(name="main"),
    ):
        told = refused(why)[1]["told"]
        assert told == push_judge.PUSH_AGAIN.format(why=why.rstrip(". ")), told
        assert "another way" not in told, told
    for why in ("a commit it sends holds a secret", risk_judge_mixin.COPY_NO_GIT):
        assert refused(why)[1]["told"] == push_judge.PUSH_HELD.format(why=why), why
    # (the judge's no stays the judge's: never "send it as said")
    no = refused(push_ask.NO_SENTENCE, "m", no=True)[1]["told"]
    assert no.startswith(push_judge.PUSH_NO.split("{why}")[0]), no
    assert refused(risk_judge_mixin.WORDS_MOVED_PUSH, pr=True)[1]["told"].startswith(
        push_judge.PR_AGAIN.split("{why}")[0]
    )
