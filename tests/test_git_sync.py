"""Source Control's fetch, pull and push (0.1.11, `app.git.sync`): the user's own, to a remote that
is a folder on this machine - no network. Every repository here is made by the test, with real git."""

import subprocess

import pytest

from app import git
from tests.test_git_view import run
from tests.test_take_in_scenarios import needs_git, repository

pytestmark = needs_git


@pytest.fixture
def repo(tmp_path, monkeypatch):
    # (Nothing of the user's own git settings - a signing key, a hook - in these commits.)
    empty = tmp_path / "gitconfig"
    empty.write_text("")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    folder = tmp_path / "repo"
    folder.mkdir()
    (folder / "a.txt").write_bytes(b"a\n")
    repository(folder)
    return folder


@pytest.fixture
def origin(repo, tmp_path):
    """A bare origin the repository's `main` is pushed to and follows."""
    bare = tmp_path / "origin.git"
    run(tmp_path, "init", "-q", "--bare", "-b", "main", str(bare))
    run(repo, "remote", "add", "origin", str(bare))
    run(repo, "push", "-q", "-u", "origin", "main")
    return bare


@pytest.fixture
def other(origin, tmp_path):
    """Someone else's clone of the origin: `commit(name)` there puts a commit on origin's main."""
    clone = tmp_path / "other"
    run(tmp_path, "clone", "-q", str(origin), str(clone))
    for key, value in (("user.name", "Someone Else"), ("user.email", "else@example.com")):
        run(clone, "config", key, value)
    run(clone, "config", "commit.gpgsign", "false")

    def commit(name: str) -> str:
        run(clone, "pull", "-q", "--ff-only", "origin", "main")  # (what was pushed since)
        (clone / name).write_bytes(name.encode())
        run(clone, "add", name)
        run(clone, "commit", "-q", "-m", name)
        run(clone, "push", "-q", "origin", "main")
        return run(clone, "rev-parse", "HEAD")

    return commit


def refused(what, *args, **more) -> str:
    with pytest.raises(git.Refused) as told:
        what(*args, **more)
    return str(told.value)


def own(repo, name: str) -> str:
    (repo / name).write_bytes(name.encode())
    run(repo, "add", name)
    run(repo, "commit", "-q", "-m", name)
    return run(repo, "rev-parse", "HEAD")


def test_a_branch_that_follows_one_here_is_pulled_from_it_and_published_not_pushed(repo, origin):
    """What the page offers there: Pull brings the followed branch's commits, Publish puts it on the
    remote by its own name - asked for first - and follows it there from then on."""
    run(repo, "switch", "-q", "-c", "side", "--track", "main")
    run(repo, "switch", "-q", "main")
    newer = own(repo, "newer.txt")
    run(repo, "switch", "-q", "side")
    git.pull(repo)
    assert run(repo, "rev-parse", "HEAD") == newer
    to = git.target(repo)
    assert (to["remote"], to["to"], to["publish"]) == ("origin", "side", True)
    refused(git.push, repo)
    assert run(origin, "branch", "--list", "side") == ""
    git.push(repo, publish=True)
    assert run(origin, "rev-parse", "side") == newer
    seen = git.state(repo)
    assert (seen["upstream"], seen["upstream_here"]) == ("origin/side", False)


def test_a_fetch_says_how_far_behind_the_branch_is_and_touches_nothing_else(repo, other):
    theirs = other("theirs.txt")
    assert git.state(repo)["behind"] == 0  # (as git knows here: nothing was fetched)
    git.fetch(repo)
    seen = git.state(repo)
    assert (seen["ahead"], seen["behind"]) == (0, 1)
    assert run(repo, "rev-parse", "origin/main") == theirs
    assert not (repo / "theirs.txt").exists()


def test_a_pull_steps_the_branch_forward_and_only_forward(repo, other):
    theirs = other("theirs.txt")
    git.pull(repo)
    assert run(repo, "rev-parse", "HEAD") == theirs
    assert (repo / "theirs.txt").read_bytes() == b"theirs.txt"
    # two histories: no merge is made unasked
    other("more.txt")
    mine = own(repo, "mine.txt")
    assert refused(git.pull, repo).startswith("git pull failed:")
    assert run(repo, "rev-parse", "HEAD") == mine
    # with rebase, the user's commit goes onto theirs
    git.pull(repo, rebase=True)
    assert run(repo, "log", "--format=%s", "-3").splitlines() == [
        "mine.txt",
        "more.txt",
        "theirs.txt",
    ]
    assert git.state(repo)["under_way"] is None


def test_a_pull_is_not_started_while_something_is_under_way(repo, origin):
    (repo / ".git" / "rebase-merge").mkdir()
    assert "a rebase is under way" in refused(git.pull, repo)


def test_a_push_sends_the_branch_to_its_upstream_and_nothing_is_forced(repo, origin, other):
    mine = own(repo, "mine.txt")
    assert git.target(repo) == {
        "branch": "main",
        "remote": "origin",
        "to": "main",
        "publish": False,
        "protected": True,
        "elsewhere": False,
    }
    git.push(repo)
    assert run(origin, "rev-parse", "main") == mine
    assert git.state(repo)["ahead"] == 0
    # origin moved on meanwhile: the push is refused in git's words, origin keeps what it has
    theirs = other("theirs.txt")
    own(repo, "second.txt")
    assert refused(git.push, repo).startswith("git push failed:")
    assert run(origin, "rev-parse", "main") == theirs


def test_a_branch_that_is_on_no_remote_goes_up_only_when_it_is_published(repo, origin):
    run(repo, "switch", "-q", "-c", "feat/halve")
    mine = own(repo, "halve.txt")
    to = git.target(repo)
    assert (to["to"], to["publish"], to["protected"]) == ("feat/halve", True, False)
    assert refused(git.push, repo) == git.NO_UPSTREAM
    assert "feat/halve" not in run(origin, "branch", "--list")
    git.push(repo, publish=True)
    assert run(origin, "rev-parse", "feat/halve") == mine
    seen = git.state(repo)
    assert (seen["upstream"], seen["ahead"]) == ("origin/feat/halve", 0)
    assert git.target(repo)["publish"] is False


def test_a_branch_on_the_remote_that_tracks_none_is_there_not_on_no_remote(
    repo, origin, monkeypatch
):
    assert (git.there(repo), git.state(repo)["there"]) == ("", None)  # (it tracks origin/main)
    run(repo, "branch", "--unset-upstream")
    assert (git.there(repo), git.state(repo)["there"]) == ("origin/main", "origin/main")
    assert refused(git.push, repo) == git.NOT_TRACKED.format(there="origin/main")
    # (read with every state of a branch like it: two lookups more than of one that tracks)
    asked, real = [], git._in
    monkeypatch.setattr(git, "_in", lambda *a, **k: (asked.append(a[2:]), real(*a, **k))[1])
    git.state(repo)
    looked = len(asked)
    run(repo, "branch", "-q", "--set-upstream-to=origin/main")
    git.state(repo)
    assert looked - (len(asked) - looked) == 2, asked
    run(repo, "switch", "-q", "--no-track", "-c", "feat/halve")
    assert (git.there(repo), git.state(repo)["there"]) == ("", None)
    assert refused(git.push, repo) == git.NO_UPSTREAM


def test_what_a_branch_tracks_is_read_as_one_by_the_state_the_push_and_the_track(repo, origin):
    # `merge` set with no `remote`: the button was shown, and its press refused
    run(repo, "config", "--unset", "branch.main.remote")
    assert (git.state(repo)["there"], git.there(repo)) == ("origin/main", "origin/main")
    git.track(repo)
    assert git.state(repo)["upstream"] == "origin/main"
    # a branch that tracks one of this repository: on the remote all the same
    run(repo, "branch", "other")
    run(repo, "branch", "-q", "--set-upstream-to=other")
    assert refused(git.push, repo) == git.NOT_TRACKED.format(there="origin/main")
    git.track(repo)
    assert git.state(repo)["upstream"] == "origin/main"
    # one that goes to an address (`gh pr checkout` of a fork) tracks that
    run(repo, "config", "branch.main.remote", origin.as_uri())
    assert (git.state(repo)["there"], git.there(repo)) == (None, "")
    assert git.target(repo)["publish"] is False


def test_a_look_for_the_remotes_branch_that_git_does_not_answer_is_no_state(
    repo, origin, monkeypatch
):
    run(repo, "branch", "--unset-upstream")
    asked, real = [], git.run
    monkeypatch.setattr(git, "run", lambda *a, **k: (asked.append((a, k)), real(*a, **k))[1])
    assert git.state(repo)["there"] == "origin/main"
    # (a clone that lacks commits is not made to fetch them by a look)
    (looked,) = [(a, k) for a, k in asked if any("refs/remotes/" in one for one in a[0])]
    assert looked[1]["GIT_NO_LAZY_FETCH"] == "1" and looked[0][2] <= git.LOOK_SECONDS

    def late(argv, *args, **more):
        if any("refs/remotes/" in one for one in argv):
            raise git.Refused("git did not end within 1 seconds and was stopped")
        return real(argv, *args, **more)

    monkeypatch.setattr(git, "run", late)
    assert git.state(repo) is None


def test_a_switch_while_the_remotes_branch_is_looked_for_sets_no_other_branchs_upstream(
    repo, origin, monkeypatch
):
    run(repo, "branch", "--unset-upstream")
    run(repo, "branch", "--no-track", "feat/halve")
    real = git._there

    def switched(*args):
        run(repo, "switch", "-q", "feat/halve")
        return real(*args)

    monkeypatch.setattr(git, "_there", switched)
    git.track(repo)
    assert run(repo, "rev-parse", "--abbrev-ref", "main@{u}") == "origin/main"
    assert git.state(repo)["upstream"] is None


def test_a_branch_behind_the_remotes_of_its_name_is_tracked_and_then_pulled(repo, origin, other):
    """A push of it is refused and leaves it tracking none: following it needs no push."""
    theirs = other("theirs.txt")
    run(repo, "branch", "--unset-upstream")
    run(repo, "fetch", "-q", "origin")
    assert refused(git.push, repo, publish=True).startswith("git push failed:")
    assert git.state(repo)["upstream"] is None
    git.track(repo)
    seen = git.state(repo)
    assert (seen["upstream"], seen["behind"], seen["there"]) == ("origin/main", 1, None)
    git.pull(repo)
    assert run(repo, "rev-parse", "HEAD") == theirs
    assert refused(git.track, repo) == git.NOTHING_TO_TRACK  # (never moved off what it tracks)
    run(repo, "switch", "-q", "--no-track", "-c", "feat/halve")
    assert refused(git.track, repo) == git.NOTHING_TO_TRACK


def test_the_remote_s_own_default_branch_is_protected_whatever_its_name(repo, tmp_path):
    bare = tmp_path / "trunk.git"
    run(tmp_path, "init", "-q", "--bare", "-b", "trunk", str(bare))
    run(repo, "branch", "-m", "trunk")
    run(repo, "remote", "add", "origin", str(bare))
    run(repo, "push", "-q", "-u", "origin", "trunk")
    run(repo, "remote", "set-head", "origin", "trunk")
    assert git.target(repo)["protected"] is True
    run(repo, "switch", "-q", "-c", "side")
    assert git.target(repo)["protected"] is False


def test_nothing_is_pushed_from_no_branch_or_to_no_remote(repo):
    assert refused(git.target, repo) == git.NO_REMOTE
    assert refused(git.push, repo, publish=True) == git.NO_REMOTE
    run(repo, "checkout", "-q", "--detach")
    assert refused(git.target, repo) == git.NO_BRANCH
    assert refused(git.push, repo) == git.NO_BRANCH


def test_a_remote_that_would_run_a_program_is_not_reached(repo, tmp_path):
    """`ext::` runs a command as the transport: never, for a fetch or a push - not even where a
    setting of the repository allows it (`protocol.ext.allow`, which beats `protocol.allow`)."""
    marker = tmp_path / "ran.txt"
    # (as `ext::` spells a space inside a word: "% ")
    words = f"sh -c echo% ran% >% {marker.as_posix().replace(' ', '% ')}"
    run(repo, "remote", "add", "origin", f"ext::{words}")
    for allowed in (False, True):
        if allowed:
            run(repo, "config", "protocol.ext.allow", "always")
        assert refused(git.fetch, repo).startswith("git fetch failed:")
        assert refused(git.push, repo, publish=True).startswith("git push failed:")
        assert not marker.exists(), allowed


def test_the_guard_of_the_test_above_has_teeth(repo, tmp_path):
    """Plain git, with the setting, does run it: the spelling is one that would."""
    marker = tmp_path / "ran.txt"
    words = f"sh -c echo% ran% >% {marker.as_posix().replace(' ', '% ')}"
    run(repo, "config", "protocol.ext.allow", "always")
    subprocess.run(["git", "fetch", f"ext::{words}"], cwd=repo, capture_output=True)
    if not marker.exists():
        pytest.skip("this git or this system runs no ext:: program even when allowed")


def test_a_push_that_goes_elsewhere_than_a_plain_one_says_so(repo, origin, tmp_path):
    """An upstream of another name (plain `git push` refuses it), and a remote set for pushes."""
    run(repo, "push", "-q", "origin", "main:develop")
    run(repo, "fetch", "-q", "origin")
    run(repo, "switch", "-q", "-c", "feature", "--track", "origin/develop")
    to = git.target(repo)
    assert (to["to"], to["elsewhere"], to["publish"]) == ("develop", True, False)
    fork = tmp_path / "fork.git"
    run(tmp_path, "init", "-q", "--bare", "-b", "main", str(fork))
    run(repo, "remote", "add", "fork", str(fork))
    run(repo, "switch", "-q", "main")
    assert git.target(repo)["elsewhere"] is False
    run(repo, "config", "remote.pushDefault", "fork")
    to = git.target(repo)
    assert (to["remote"], to["to"], to["elsewhere"], to["protected"]) == (
        "fork",
        "main",
        True,
        True,
    )
    run(repo, "config", "--unset", "remote.pushDefault")
    run(repo, "config", "branch.main.pushRemote", "fork")
    assert git.target(repo)["remote"] == "fork"
    # and that is where the push goes: as git itself would send it
    mine = own(repo, "mine.txt")
    git.push(repo)
    assert run(fork, "rev-parse", "main") == mine
    assert run(origin, "rev-parse", "main") != mine


def test_a_tag_or_a_branch_of_a_like_name_does_not_change_what_a_push_is(repo, origin):
    """By full refs: `--short` says "heads/main" beside a tag named main, and
    "remotes/origin/main" beside a local branch named origin/main."""
    run(repo, "remote", "set-head", "origin", "main")
    run(repo, "tag", "main")
    run(repo, "branch", "origin/main", "HEAD")
    to = git.target(repo)
    assert (to["branch"], to["to"], to["publish"], to["protected"]) == ("main", "main", False, True)
    mine = own(repo, "mine.txt")
    git.push(repo)
    assert run(origin, "rev-parse", "refs/heads/main") == mine


def test_a_rebase_that_meets_a_conflict_is_aborted_and_the_branch_is_as_it_was(repo, other):
    theirs = other("a.txt")  # (their a.txt, another text than ours)
    (repo / "a.txt").write_bytes(b"ours\n")
    run(repo, "commit", "-q", "-am", "ours")
    mine = run(repo, "rev-parse", "HEAD")
    said = refused(git.pull, repo, rebase=True)
    assert said.startswith(git.ABORTED) and "git pull failed:" in said
    seen = git.state(repo)
    assert (seen["under_way"], seen["branch"], seen["conflicted"]) == (None, "main", [])
    assert run(repo, "rev-parse", "HEAD") == mine
    assert (repo / "a.txt").read_bytes() == b"ours\n"
    assert run(repo, "rev-parse", "origin/main") == theirs  # (what was fetched stays fetched)


def test_a_pull_stashes_nothing_whatever_the_repository_s_settings_say(repo, other):
    other("a.txt")
    run(repo, "config", "merge.autoStash", "true")
    run(repo, "config", "rebase.autoStash", "true")
    (repo / "a.txt").write_bytes(b"not committed\n")
    assert refused(git.pull, repo).startswith("git pull failed:")
    assert (repo / "a.txt").read_bytes() == b"not committed\n"
    assert git.state(repo)["stashes"] in (0, None)


def test_a_password_in_an_address_is_not_repeated(repo, tmp_path):
    gone = (tmp_path / "not-there.git").as_posix()
    run(repo, "remote", "add", "origin", f"file://user:made-up-token@{gone}")
    # (whether git repeats the address's sign-in part at all is the system's: only that the
    # token is not there is asked of the run - the mask itself: the test below)
    assert "made-up-token" not in refused(git.fetch, repo)


@pytest.mark.parametrize(
    "text, shown",
    [
        (
            "unable to access 'https://u:t@host/o/r.git/'",
            "unable to access 'https://***@host/o/r.git/'",
        ),
        ("https://u:t@host/r", "https://***@host/r"),
        ("https://u:p@ss@host/r", "https://***@host/r"),
        # (git goes to bad.example here: the host after the @ is none)
        ("https://bad.example?x@github.com/r", "https://***/r"),
        ("https://bad.example#x@github.com/r", "https://***/r"),
        ("https://u:p#s@host/r", "https://***/r"),
        ("nothing to push", "nothing to push"),
        ("git@host:r", "git@host:r"),
    ],
)
def test_an_address_is_shown_without_its_password_and_with_no_host_it_may_not_have(text, shown):
    assert git.without_login(text) == shown


def test_a_pull_leaves_a_rebase_it_did_not_start_as_it_is(repo, other):
    """The user's own rebase, a conflict resolved by hand and staged: a pull refuses, and
    aborts nothing."""
    theirs = other("a.txt")
    (repo / "a.txt").write_bytes(b"ours\n")
    run(repo, "commit", "-q", "-am", "ours")
    run(repo, "fetch", "-q", "origin")
    assert subprocess.run(
        ["git", "rebase", "origin/main"], cwd=repo, capture_output=True
    ).returncode
    (repo / "a.txt").write_bytes(b"resolved by hand\n")
    run(repo, "add", "a.txt")
    for rebase in (True, False):
        assert "a rebase is under way" in refused(git.pull, repo, rebase=rebase)
    seen = git.state(repo)
    assert seen["under_way"] == "a rebase" and [one["path"] for one in seen["staged"]] == ["a.txt"]
    assert (repo / "a.txt").read_bytes() == b"resolved by hand\n"
    assert run(repo, "rev-parse", "origin/main") == theirs


def test_a_remote_s_name_that_reads_like_an_option_is_a_name(repo, tmp_path):
    """The branch's remote is read from the repository's settings: it goes to git after `--`."""
    marker = tmp_path / "ran.txt"
    run(repo, "config", "branch.main.remote", f"--receive-pack=echo ran > {marker.as_posix()}")
    run(repo, "config", "branch.main.merge", "refs/heads/main")
    assert refused(git.push, repo).startswith("git push failed:")
    assert not marker.exists()


# --- another branch of the remote merged in (G181) ----------------------------------------------


@pytest.fixture
def behind(repo, origin, other):
    """A branch pushed to origin that changed a.txt, while main there changed it too and has a file
    more: a pull request of it conflicts."""
    run(repo, "switch", "-q", "-c", "feature")
    (repo / "a.txt").write_bytes(b"mine\n")
    run(repo, "commit", "-q", "-am", "mine")
    run(repo, "push", "-q", "-u", "origin", "feature")
    clone = origin.parent / "other"
    (clone / "a.txt").write_bytes(b"theirs\n")
    run(clone, "commit", "-q", "-am", "theirs")
    return other("more.txt")  # (pushes both)


def test_another_branch_is_merged_in_with_nothing_sent(repo, origin, other):
    run(repo, "switch", "-q", "-c", "feature")
    mine = own(repo, "mine.txt")
    theirs = other("theirs.txt")
    (repo / "a.txt").write_bytes(b"not committed\n")  # (not in the way: it stays as it is)
    run(repo, "config", "merge.ff", "only")  # (the user's: it would refuse every merge)
    git.pull(repo, of="main")
    assert run(repo, "log", "-1", "--format=%P").split() == [mine, theirs]
    assert (repo / "a.txt").read_bytes() == b"not committed\n"
    assert run(origin, "branch", "--list") == "* main"


def test_a_clash_stays_in_the_files_and_the_commit_ends_the_merge(repo, origin, behind):
    mine = run(repo, "rev-parse", "HEAD")
    with pytest.raises(git.Unfinished) as told:
        git.pull(repo, of="main")
    assert "In conflict: a.txt." in str(told.value) and "CONFLICT (content)" in str(told.value)
    marked = (repo / "a.txt").read_text()
    assert "<<<<<<<" in marked and "mine" in marked and "theirs" in marked
    assert "a merge is under way" in refused(git.pull, repo, of="main")
    (repo / "a.txt").write_bytes(b"mine and theirs\n")
    git.stage(repo, ["a.txt"])
    git.commit_own(repo, "Merge main")
    assert run(repo, "log", "-1", "--format=%P").split() == [mine, behind]
    assert (repo / "more.txt").is_file() and git.state(repo)["under_way"] is None
    assert run(origin, "rev-parse", "feature") == mine  # (nothing was pushed)


def test_a_merge_given_up_leaves_the_branch_as_it_was(repo, behind):
    mine = run(repo, "rev-parse", "HEAD")
    assert refused(git.give_up_merge, repo) == git.NO_MERGE
    (repo / "note.txt").write_bytes(b"yours\n")
    assert "In conflict: a.txt." in refused(git.pull, repo, of="main")
    # (a file it brought, changed since by whoever: git loses no such change)
    (repo / "more.txt").write_bytes(b"changed since\n")
    assert "more.txt" in refused(git.give_up_merge, repo)
    run(repo, "add", "more.txt")
    git.give_up_merge(repo)
    assert run(repo, "rev-parse", "HEAD") == mine and git.state(repo)["under_way"] is None
    assert (repo / "a.txt").read_bytes() == b"mine\n"
    assert (repo / "note.txt").read_bytes() == b"yours\n" and not (repo / "more.txt").exists()


@pytest.mark.parametrize("staged", [False, True])
def test_uncommitted_work_in_the_way_stops_a_merge_before_it_begins(repo, behind, staged):
    mine = run(repo, "rev-parse", "HEAD")
    (repo / "a.txt").write_bytes(b"unfinished\n")
    if staged:
        run(repo, "add", "a.txt")
    run(repo, "config", "merge.autoStash", "true")
    said = refused(git.pull, repo, of="main")
    assert said.startswith("git pull failed:") and "a.txt" in said
    assert (repo / "a.txt").read_bytes() == b"unfinished\n" and not (repo / "more.txt").exists()
    assert run(repo, "rev-parse", "HEAD") == mine and git.state(repo)["under_way"] is None
    assert run(repo, "stash", "list") == ""


def test_a_merge_needs_a_branch_there_one_open_here_and_a_name_to_commit_as(repo, origin):
    assert "nope" in refused(git.pull, repo, of="nope")
    run(repo, "config", "user.email", "")
    assert refused(git.pull, repo, of="main") == git.NO_IDENTITY
    run(repo, "switch", "-q", "--detach")
    assert refused(git.pull, repo, of="main") == git.NO_BRANCH


# --- a file git ignores where the remote has one (K134) ------------------------------------------

HOW = [{}, {"rebase": True}, {"of": "main"}]


def ignored(repo) -> None:
    """`local.cfg` in `repo` is the user's own, and git ignores it there."""
    (repo / ".git" / "info" / "exclude").write_text("/local.cfg\n")
    (repo / "local.cfg").write_bytes(b"the user's\n")


@pytest.mark.parametrize("how", HOW, ids=str)
@pytest.mark.parametrize("ahead", [False, True])
def test_a_pull_writes_over_no_file_git_ignores(repo, other, how, ahead):
    ignored(repo)
    other("local.cfg")
    if ahead:  # (two histories: a plain pull goes nowhere anyhow)
        own(repo, "mine.txt")
    mine = run(repo, "rev-parse", "HEAD")
    said = refused(git.pull, repo, **how)
    assert said == "local.cfg would be written over: move it aside first"
    assert (repo / "local.cfg").read_bytes() == b"the user's\n"
    assert run(repo, "rev-parse", "HEAD") == mine and git.state(repo)["under_way"] is None
    # moved aside, it goes on
    (repo / "local.cfg").rename(repo / "local.mine")
    if ahead and not how:
        assert refused(git.pull, repo).startswith("git pull failed:")
    else:
        git.pull(repo, **how)
        assert (repo / "local.cfg").read_bytes() == b"local.cfg"


def test_a_rebase_with_nothing_new_there_writes_nothing_and_is_not_held(repo, origin):
    """The user's own commits already stand on the remote's: git writes none of them anew."""
    own(repo, "local.cfg")
    run(repo, "rm", "-q", "--cached", "local.cfg")
    run(repo, "commit", "-q", "-m", "taken out")
    ignored(repo)
    mine = run(repo, "rev-parse", "HEAD")
    git.pull(repo, rebase=True)
    assert run(repo, "rev-parse", "HEAD") == mine
    assert (repo / "local.cfg").read_bytes() == b"the user's\n"


@pytest.mark.parametrize("theirs_too", [False, True])
def test_a_rebase_writes_over_no_file_taken_out_of_git_here(repo, origin, other, theirs_too):
    """Committed once, then taken out of git and ignored, as a .env is: a rebase writes it anew on
    its way - the remote's, or that of the user's own older commit - and takes it out again."""
    own(repo, "local.cfg")
    if theirs_too:
        run(repo, "push", "-q", "origin", "main")
    run(repo, "rm", "-q", "--cached", "local.cfg")
    run(repo, "commit", "-q", "-m", "taken out")
    ignored(repo)
    other("theirs.txt")
    mine = run(repo, "rev-parse", "HEAD")
    assert "local.cfg would be written over" in refused(git.pull, repo, rebase=True)
    assert (repo / "local.cfg").read_bytes() == b"the user's\n"
    assert run(repo, "rev-parse", "HEAD") == mine and git.state(repo)["under_way"] is None
    # (a merge never writes it: theirs is as it was where the two parted)
    git.pull(repo, of="main")
    assert (repo / "local.cfg").read_bytes() == b"the user's\n"


def test_a_file_both_sides_took_out_of_git_holds_no_pull(repo, origin, other):
    own(repo, "local.cfg")
    run(repo, "push", "-q", "origin", "main")
    other("theirs.txt")
    clone = origin.parent / "other"
    run(clone, "rm", "-q", "local.cfg")
    run(clone, "commit", "-q", "-m", "theirs took it out")
    run(clone, "push", "-q", "origin", "main")
    run(repo, "rm", "-q", "--cached", "local.cfg")
    run(repo, "commit", "-q", "-m", "taken out")
    ignored(repo)
    git.pull(repo, of="main")
    assert (repo / "local.cfg").read_bytes() == b"the user's\n" and (repo / "theirs.txt").is_file()


def test_the_first_pull_into_a_repository_with_no_commit(tmp_path, repo, other, origin):
    other("local.cfg")
    empty = tmp_path / "empty"
    empty.mkdir()
    run(empty, "init", "-q", "-b", "main")
    run(empty, "remote", "add", "origin", str(origin))
    run(empty, "config", "branch.main.remote", "origin")
    run(empty, "config", "branch.main.merge", "refs/heads/main")
    ignored(empty)
    assert "local.cfg" in refused(git.pull, empty)  # (git's own look: it writes over none there)
    assert (empty / "local.cfg").read_bytes() == b"the user's\n"
    (empty / "local.cfg").unlink()
    git.pull(empty)
    assert (empty / "a.txt").is_file()


def one_case(folder) -> bool:
    """Whether the disk takes two names that differ in case alone for one."""
    return (folder / "A.TXT").exists()


@pytest.mark.parametrize("how", HOW, ids=str)
@pytest.mark.parametrize("ahead", [False, True])
def test_a_name_whose_case_alone_changed_there_holds_no_pull(repo, origin, other, how, ahead):
    if ahead and not how:
        pytest.skip("two histories: a plain pull goes nowhere")
    other("theirs.txt")
    clone = origin.parent / "other"
    run(clone, "mv", "a.txt", "A.txt")
    run(clone, "commit", "-q", "-m", "another case")
    run(clone, "push", "-q", "origin", "main")
    if ahead:
        own(repo, "mine.txt")
    # an edit of the user's there is git's to guard
    (repo / "a.txt").write_bytes(b"the user's\n")
    assert "move it aside" not in refused(git.pull, repo, **how)
    assert (repo / "a.txt").read_bytes() == b"the user's\n"
    run(repo, "checkout", "--", "a.txt")
    git.pull(repo, **how)
    assert [one.name for one in repo.iterdir() if one.name.lower() == "a.txt"] == ["A.txt"]
    assert (repo / "A.txt").read_bytes() == b"a\n"


def test_a_case_the_user_changed_in_their_own_commits_holds_no_rebase(repo, other):
    (repo / "a.txt").write_bytes(b"mine\n")
    run(repo, "commit", "-q", "-a", "-m", "mine")
    run(repo, "mv", "a.txt", "A.txt")
    run(repo, "commit", "-q", "-m", "another case")
    other("theirs.txt")
    git.pull(repo, rebase=True)
    assert (repo / "A.txt").read_bytes() == b"mine\n" and (repo / "theirs.txt").is_file()


@pytest.mark.parametrize("how", HOW, ids=str)
def test_an_ignored_file_of_another_case_still_holds(repo, other, how):
    ignored(repo)
    other("LOCAL.cfg")
    if one_case(repo):
        assert "LOCAL.cfg would be written over" in refused(git.pull, repo, **how)
    else:
        git.pull(repo, **how)
    assert (repo / "local.cfg").read_bytes() == b"the user's\n"


# --- a file git is told to assume unchanged ------------------------------------------------------


@pytest.mark.parametrize("way", ["take in", "merge main in"])
@pytest.mark.parametrize("shape", ["changed", "renamed here", "another case"])
def test_no_merge_writes_over_a_file_marked_assume_unchanged(repo, other, tmp_path, way, shape):
    """git's merge begins, meets the edit it was told not to look for, and stops with the file as
    it was committed: the edit is in no object."""
    if shape == "another case" and way == "take in":
        pytest.skip("a branch that changes a name's case is refused before (_in_the_way)")
    other("theirs.txt")
    clone, name, body = tmp_path / "other", "a.txt", b"a\n" * 30
    (repo / name).write_bytes(body)
    run(repo, "commit", "-q", "-a", "-m", "long enough to be known by its lines")
    run(repo, "pull", "-q", "--no-rebase", "--no-edit", "origin", "main")
    run(repo, "push", "-q", "origin", "main")
    run(clone, "pull", "-q", "--ff-only", "origin", "main")
    if shape == "another case":
        run(clone, "mv", name, "A.txt")
    else:
        (clone / name).write_bytes(body + b"theirs\n")
    run(clone, "commit", "-q", "-a", "-m", "theirs")
    run(clone, "push", "-q", "origin", "main")
    if shape == "renamed here":
        run(repo, "mv", name, "b.txt")
        run(repo, "commit", "-q", "-m", "renamed")
        name = "b.txt"
    own(repo, "mine.txt")
    run(repo, "update-index", "--assume-unchanged", name)
    (repo / name).write_bytes(b"the user's\n")

    def merge():
        if way == "merge main in":
            return git.pull(repo, of="main")
        run(repo, "fetch", "-q", "origin")
        tip = run(repo, "rev-parse", "origin/main")
        return git.merge_branch(repo, tip, "m", tmp_path / "no-hooks", "main")

    mine = run(repo, "rev-parse", "HEAD")
    said = refused(merge)
    assert (repo / name).read_bytes() == b"the user's\n", said
    assert said == git.ASSUMED.format(files=name)
    assert run(repo, "rev-parse", "HEAD") == mine and git.state(repo)["under_way"] is None
    # what the words say lets it go on
    (repo / name).write_bytes(body)
    run(repo, "update-index", "--no-assume-unchanged", name)
    merge()
    assert run(repo, "rev-parse", "HEAD") != mine


@pytest.mark.parametrize("flag", ["--assume-unchanged", "--skip-worktree"])
def test_a_pull_explains_a_marked_file_git_will_not_overwrite(repo, other, flag):
    other("a.txt")
    run(repo, "update-index", flag, "a.txt")
    (repo / "a.txt").write_bytes(b"the user's\n")
    assert refused(git.pull, repo) == git.ASSUMED.format(files="a.txt")
    assert (repo / "a.txt").read_bytes() == b"the user's\n"


def test_a_file_marked_skip_worktree_is_gits_to_guard(repo, other, tmp_path):
    other("a.txt")
    own(repo, "mine.txt")
    run(repo, "update-index", "--skip-worktree", "a.txt")
    (repo / "a.txt").write_bytes(b"the user's\n")
    assert refused(git.pull, repo, of="main") == git.ASSUMED.format(files="a.txt")
    assert (repo / "a.txt").read_bytes() == b"the user's\n"
