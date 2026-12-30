"""KOLONİ's commit on a job's branch (`git.commit_branch`) holds the files it is given and nothing
else: a file an agent staged itself in the branch's worktree stays staged, out of the commit.
Every repository here is made by the test, in its own folder."""

import os
import subprocess
import sys
import unicodedata

import pytest

from app import git
from app.workspace import copies
from tests.test_git_view import run
from tests.test_take_in_scenarios import needs_git, repository

pytestmark = needs_git

ODD = ["with space.txt", "-dash.txt", "çiçek ü.txt", "new/deep/file.txt"]


@pytest.fixture
def copy(tmp_path, monkeypatch):
    """A branch worktree of a repository made here; nothing of the user's own git settings."""
    empty = tmp_path / "gitconfig"
    empty.write_text("")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    project = tmp_path / "project"
    project.mkdir()
    (project / "a.txt").write_text("one\n")
    (project / "gone.txt").write_text("going\n")
    repository(project)
    return copies.make_branch(project, tmp_path / "runtime", "agent1", "x")


@pytest.fixture
def no_hooks(tmp_path):
    return tmp_path / "runtime" / "no-hooks"


def said(copy, *args):
    """What git says, read as UTF-8 (`run` reads it in the locale's code page on Windows)."""
    done = subprocess.run(["git", *args], cwd=copy.root, capture_output=True)
    assert done.returncode == 0, done.stderr
    return done.stdout.decode("utf-8")


def spelled(name):
    """A name as the file system keeps it apart: macOS's takes an NFD name for its NFC twin."""
    return unicodedata.normalize("NFC", name) if sys.platform == "darwin" else name


def names(copy, *args):
    """The paths git names, as it spells them (NUL-ended: no quoting)."""
    listed = said(copy, *args, "-z").split("\0")
    return {spelled(one) for one in listed if one}


def in_head(copy):
    return names(copy, "show", "--name-only", "--format=")


def staged(copy):
    return names(copy, "diff", "--cached", "--name-only")


def agent_stages_a_stranger(copy):
    (copy.root / "stranger.txt").write_text("a command made me\n")
    run(copy.root, "add", "--", "stranger.txt")


def test_a_file_an_agent_staged_itself_is_not_in_kolonis_commit_and_stays_staged(copy, no_hooks):
    (copy.root / "a.txt").write_text("one\nTWO\n")
    agent_stages_a_stranger(copy)
    assert git.commit_branch(copy.root, copy.branch, ["a.txt"], "Coder: a", no_hooks)
    assert in_head(copy) == {"a.txt"}
    assert staged(copy) == {"stranger.txt"}
    assert (
        said(copy, "log", "-1", "--format=%an %ae %s").strip() == "KOLONİ koloni@localhost Coder: a"
    )


def test_what_git_ignores_there_is_left_out_and_the_rest_committed(copy, no_hooks):
    """Seen live (29 Dec 2026): a branch's own new rule for its server's key refused the whole."""
    (copy.root / ".gitignore").write_text("gizli/\n*.key\na.txt\n")
    (copy.root / "gizli").mkdir()
    (copy.root / "gizli/anahtar.bin").write_bytes(b"\0key")
    (copy.root / "server.key").write_text("key\n")
    (copy.root / "a.txt").write_text("one\nTWO\n")  # (tracked: the rule is not for it)
    (copy.root / "gone.txt").unlink()
    paths = [".gitignore", "a.txt", "gizli/anahtar.bin", "gone.txt", "server.key"]
    assert git.commit_branch(copy.root, copy.branch, paths, "m", no_hooks)
    assert in_head(copy) == {".gitignore", "a.txt", "gone.txt"}
    assert (copy.root / "gizli/anahtar.bin").read_bytes() == b"\0key"
    assert staged(copy) == set()
    # Only such files changed: nothing to commit, as where nothing did
    (copy.root / "server.key").write_text("another\n")
    assert not git.commit_branch(copy.root, copy.branch, paths, "m", no_hooks)


def test_a_file_its_agent_untracked_and_ignores_is_not_added_again(copy, no_hooks):
    (copy.root / ".gitignore").write_text("a.txt\n")
    run(copy.root, "rm", "-q", "--cached", "a.txt")
    (copy.root / "a.txt").write_text("a key now\n")
    assert git.commit_branch(copy.root, copy.branch, [".gitignore", "a.txt"], "m", no_hooks)
    # (that git stops tracking it is committed, never what it holds)
    assert in_head(copy) == {".gitignore", "a.txt"} and staged(copy) == set()
    assert "a.txt" not in names(copy, "ls-tree", "-r", "--name-only", "HEAD")
    assert (copy.root / "a.txt").read_text() == "a key now\n"
    assert "a key now" not in said(copy, "log", "-p")


def test_an_untracked_file_is_not_added_again_beside_what_else_is_staged(copy, no_hooks):
    (copy.root / ".gitignore").write_text("a.txt\n")
    run(copy.root, "rm", "-q", "--cached", "a.txt")
    (copy.root / "a.txt").write_text("a key now\n")
    agent_stages_a_stranger(copy)
    assert git.commit_branch(copy.root, copy.branch, [".gitignore", "a.txt"], "m", no_hooks)
    assert in_head(copy) == {".gitignore"} and staged(copy) == {"a.txt", "stranger.txt"}
    # Nothing else of the job's: no commit, and no error
    assert not git.commit_branch(copy.root, copy.branch, ["a.txt"], "m", no_hooks)
    assert "a key now" not in said(copy, "log", "-p")


def test_a_tracked_file_under_a_folder_the_branch_ignores_now_is_committed(copy, no_hooks):
    """`git add -A` refuses such a file, changed or gone, and everything given with it."""
    (copy.root / "conf").mkdir()
    for name in ("changed", "gone", "same"):
        (copy.root / f"conf/{name}.json").write_text("1\n")
    run(copy.root, "add", "conf")
    run(copy.root, "commit", "-qm", "conf")
    (copy.root / ".gitignore").write_text("conf/\n")
    (copy.root / "conf/changed.json").write_text("2\n")
    (copy.root / "conf/gone.json").unlink()
    (copy.root / "conf/new.key").write_text("a key\n")
    paths = [".gitignore", "conf/changed.json", "conf/gone.json", "conf/new.key"]
    assert git.commit_branch(copy.root, copy.branch, paths, "m", no_hooks)
    assert in_head(copy) == {".gitignore", "conf/changed.json", "conf/gone.json"}
    assert names(copy, "ls-files", "conf") == {"conf/changed.json", "conf/same.json"}
    assert staged(copy) == set() and (copy.root / "conf/new.key").exists()


@pytest.mark.parametrize("name", ['say "x".key', "a\tb.key", "a\nb.key", ":x.key", "ü.key"])
def test_an_odd_name_git_ignores_is_known_for_ignored(copy, name):
    """Asked by name alone, on disk or not: Windows has none of the first four."""
    (copy.root / ".gitignore").write_text("*.key\n")
    assert git.ignored(copy.root, ["a.txt", name, "b.key"]) == {name, "b.key"}


def test_nothing_of_its_files_changed_is_no_commit_whatever_else_is_staged(copy, no_hooks):
    before = run(copy.root, "rev-parse", "HEAD")
    agent_stages_a_stranger(copy)
    assert not git.commit_branch(copy.root, copy.branch, ["a.txt"], "m", no_hooks)
    assert run(copy.root, "rev-parse", "HEAD") == before
    assert staged(copy) == {"stranger.txt"}


def test_made_changed_and_gone_go_in_one_commit_whatever_their_names(copy, no_hooks):
    (copy.root / "a.txt").write_text("one\nTWO\n")
    (copy.root / "gone.txt").unlink()
    for path in ODD:
        (copy.root / path).parent.mkdir(parents=True, exist_ok=True)
        (copy.root / path).write_text(f"{path}\n")
    agent_stages_a_stranger(copy)
    paths = ["a.txt", "gone.txt", *ODD]
    assert git.commit_branch(copy.root, copy.branch, paths, "m", no_hooks)
    assert in_head(copy) == set(paths)
    assert names(copy, "show", "--name-only", "--diff-filter=D", "--format=") == {"gone.txt"}
    assert staged(copy) == {"stranger.txt"}
    assert run(copy.root, "status", "--porcelain", "--untracked-files=no") == "A  stranger.txt"


def test_a_name_git_would_read_as_a_pattern_is_that_file_alone(copy, no_hooks):
    (copy.root / "[ab].txt").write_text("brackets\n")
    (copy.root / "a.txt").write_text("one\nTWO\n")
    run(copy.root, "add", "--", "a.txt")  # (the agent's own: a pattern [ab].txt would match)
    assert git.commit_branch(copy.root, copy.branch, ["[ab].txt"], "m", no_hooks)
    assert in_head(copy) == {"[ab].txt"}
    assert staged(copy) == {"a.txt"}


@pytest.mark.skipif(sys.platform == "linux", reason="a file system that tells A.TXT from a.txt")
def test_a_name_spelled_in_another_case_than_the_index_is_left_out_and_the_rest_goes_in(
    copy, no_hooks
):
    (copy.root / "a.txt").write_text("one\nTWO\n")
    (copy.root / "b.txt").write_text("new\n")
    assert git.commit_branch(copy.root, copy.branch, ["A.TXT", "b.txt"], "m", no_hooks)
    assert in_head(copy) == {"b.txt"}


def merging(copy):
    """The user's branch merged into the job's worktree, clashing on a.txt (D2's `merge_in`);
    other.txt comes in from it cleanly, staged by git."""
    project = copy.project
    (project / "a.txt").write_text("one\nUSER\n")
    (project / "other.txt").write_text("the user's\n")
    run(project, "add", "-A")
    run(project, "commit", "-qm", "user")
    (copy.root / "a.txt").write_text("one\nAGENT\n")
    (copy.root / "gone.txt").write_text("going\nJOB\n")  # (the job's side alone changed it)
    run(copy.root, "commit", "-qam", "agent")
    done = subprocess.run(["git", "merge", "-q", "main"], cwd=copy.root, capture_output=True)
    assert done.returncode == 1, done.stderr
    (copy.root / "a.txt").write_text("one\nUSER and AGENT\n")
    return run(copy.root, "rev-parse", "HEAD")


def concluded(copy, tip):
    """The merge is committed, on the job's tip and the user's branch, holding what it brought."""
    assert run(copy.root, "log", "-1", "--format=%P").split() == [
        tip,
        run(copy.project, "rev-parse", "main"),
    ]
    # (lines: a text file written on Windows ends them with CRLF)
    assert said(copy, "show", "HEAD:other.txt").splitlines() == ["the user's"]
    assert said(copy, "show", "HEAD:a.txt").splitlines() == ["one", "USER and AGENT"]
    assert not (copy.root / run(copy.root, "rev-parse", "--git-path", "MERGE_HEAD")).exists()


def test_a_merge_being_concluded_is_committed_whole_with_its_two_parents(copy, no_hooks):
    tip = merging(copy)
    assert git.commit_branch(copy.root, copy.branch, ["a.txt"], "Coder: put together", no_hooks)
    concluded(copy, tip)
    assert staged(copy) == set() and run(copy.root, "status", "--porcelain") == ""


def test_a_new_file_an_agent_staged_while_a_merge_is_concluded_stays_in_the_folder_only(
    copy, no_hooks
):
    tip = merging(copy)
    (copy.root / ".env").write_text("TOKEN=made-up\n")  # (held out of the job's commit)
    run(copy.root, "add", "-A")  # (an agent marks its clash put together)
    assert git.commit_branch(copy.root, copy.branch, ["a.txt"], "Coder: put together", no_hooks)
    concluded(copy, tip)
    assert ".env" not in names(copy, "ls-tree", "-r", "--name-only", "HEAD")
    assert (copy.root / ".env").read_text() == "TOKEN=made-up\n" and staged(copy) == set()


def test_a_held_file_of_the_job_s_own_side_an_agent_staged_in_a_merge_stays_out_of_it(
    copy, no_hooks
):
    tip = merging(copy)
    (copy.root / "gone.txt").write_text("going\nJOB\nTOKEN='made-up'\n")
    run(copy.root, "add", "--", "gone.txt")
    assert git.commit_branch(copy.root, copy.branch, ["a.txt"], "m", no_hooks)
    concluded(copy, tip)
    assert said(copy, "show", "HEAD:gone.txt").splitlines() == ["going", "JOB"]
    assert (copy.root / "gone.txt").read_text() == "going\nJOB\nTOKEN='made-up'\n"
    assert staged(copy) == set()


def test_a_tag_named_merge_head_is_no_merge_under_way(copy, no_hooks):
    (copy.root / "secret.txt").write_text("anything\n")
    run(copy.root, "add", "secret.txt")
    holding = run(copy.root, "commit-tree", run(copy.root, "write-tree"), "-p", "HEAD", "-m", "x")
    run(copy.root, "tag", "MERGE_HEAD", holding)
    (copy.root / "secret.txt").write_text("TOKEN=made-up\n")
    run(copy.root, "add", "secret.txt")
    (copy.root / "a.txt").write_text("one\nTWO\n")
    assert git.commit_branch(copy.root, copy.branch, ["a.txt"], "m", no_hooks)
    assert in_head(copy) == {"a.txt"} and staged(copy) == {"secret.txt"}


def test_a_cherry_pick_under_way_is_refused_and_nothing_of_it_is_committed(copy, no_hooks):
    project = copy.project
    (project / "a.txt").write_text("one\nUSER\n")
    (project / "gone.txt").write_text("going\nUSER\n")
    run(project, "commit", "-qam", "user")
    (copy.root / "a.txt").write_text("one\nAGENT\n")
    run(copy.root, "commit", "-qam", "agent")
    done = subprocess.run(["git", "cherry-pick", "main"], cwd=copy.root, capture_output=True)
    assert done.returncode != 0, done.stdout  # (a.txt clashes; gone.txt is picked, staged)
    (copy.root / "a.txt").write_text("one\nBOTH\n")
    run(copy.root, "add", "a.txt")
    (copy.root / "b.txt").write_text("the job's\n")
    tip = run(copy.root, "rev-parse", "HEAD")
    with pytest.raises(git.Refused, match="a cherry-pick is under way in its worktree"):
        git.commit_branch(copy.root, copy.branch, ["b.txt"], "m", no_hooks)
    assert run(copy.root, "rev-parse", "HEAD") == tip
    assert staged(copy) == {"a.txt", "gone.txt"}  # (b.txt not staged by KOLONİ either)


def test_a_revert_under_way_is_refused_and_left_under_way(copy, no_hooks):
    (copy.root / "a.txt").write_text("one\nAGENT\n")
    (copy.root / "gone.txt").write_text("going\nAGENT\n")
    run(copy.root, "commit", "-qam", "agent")
    first = run(copy.root, "rev-parse", "HEAD")
    (copy.root / "a.txt").write_text("one\nAGENT AGAIN\n")
    run(copy.root, "commit", "-qam", "again")
    done = subprocess.run(["git", "revert", "--no-edit", first], cwd=copy.root, capture_output=True)
    assert done.returncode != 0, done.stdout  # (a.txt clashes; gone.txt is reverted, staged)
    revert_head = copy.root / run(copy.root, "rev-parse", "--git-path", "REVERT_HEAD")
    assert revert_head.exists()
    (copy.root / "b.txt").write_text("the job's\n")
    tip = run(copy.root, "rev-parse", "HEAD")
    with pytest.raises(git.Refused, match="a revert is under way in its worktree"):
        git.commit_branch(copy.root, copy.branch, ["b.txt"], "m", no_hooks)
    assert run(copy.root, "rev-parse", "HEAD") == tip and revert_head.exists()
    assert "b.txt" not in staged(copy)


@pytest.mark.parametrize("job_first", [True, False], ids=["job-older", "user-older"])
def test_where_the_branches_met_twice_the_merge_keeps_all_the_user_s_branch_brought(
    copy, no_hooks, job_first
):
    """A criss-cross: two merge bases. The user's branch set gone.txt back as it was after both
    had merged the job's change of it; `HEAD...MERGE_HEAD` reads one base - which, the commits'
    dates decide - and from the user's (U1) gone.txt is no change of the user's branch."""
    project = copy.project

    def committed(folder, *args, at):
        when = f"{at} +0000"
        env = {**os.environ, "GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when}
        subprocess.run(["git", *args], cwd=folder, env=env, check=True, capture_output=True)

    job_at, user_at = (1_700_000_100, 1_700_000_200)[:: 1 if job_first else -1]
    (copy.root / "gone.txt").write_text("m\n")
    run(copy.root, "add", "gone.txt")
    committed(copy.root, "commit", "-qm", "J1", at=job_at)
    (project / "u.txt").write_text("u\n")
    run(project, "add", "u.txt")
    committed(project, "commit", "-qm", "U1", at=user_at)
    committed(project, "merge", "-q", "--no-edit", copy.branch, at=1_700_000_300)
    committed(copy.root, "merge", "-q", "--no-edit", "main~1", at=1_700_000_300)
    (project / "gone.txt").write_text("going\n")
    (project / "a.txt").write_text("one\nUSER\n")
    run(project, "add", "-A")
    committed(project, "commit", "-qm", "U3", at=1_700_000_400)
    (copy.root / "a.txt").write_text("one\nAGENT\n")
    committed(copy.root, "commit", "-qam", "J3", at=1_700_000_400)
    assert len(run(copy.root, "merge-base", "--all", "HEAD", "main").split()) == 2
    tip = run(copy.root, "rev-parse", "HEAD")
    done = subprocess.run(["git", "merge", "-q", "main"], cwd=copy.root, capture_output=True)
    assert done.returncode == 1, done.stderr
    (copy.root / "a.txt").write_text("one\nUSER and AGENT\n")
    assert git.commit_branch(copy.root, copy.branch, ["a.txt"], "m", no_hooks)
    assert run(copy.root, "log", "-1", "--format=%P").split() == [
        tip,
        run(project, "rev-parse", "main"),
    ]
    assert said(copy, "show", "HEAD:gone.txt").splitlines() == ["going"]
    assert said(copy, "show", "HEAD:u.txt").splitlines() == ["u"]
    assert staged(copy) == set()


def test_an_nfd_twin_an_agent_staged_is_not_the_job_s_nfc_file(copy, no_hooks):
    nfc, nfd = "é.txt", "é.txt"
    (copy.root / nfc).write_text("the job's\n")
    (copy.root / nfd).write_text("TOKEN=made-up\n")
    if (copy.root / nfc).read_text() != "the job's\n":
        pytest.skip("this file system takes the NFD name for the NFC one")
    run(copy.root, "add", "--", nfd)
    assert git.commit_branch(copy.root, copy.branch, [nfc], "m", no_hooks)
    assert in_head(copy) == {nfc} and staged(copy) == {nfd}


def test_a_file_the_agent_committed_itself_is_no_commit_of_koloni_s(copy, no_hooks):
    (copy.root / "a.txt").write_text("one\nTWO\n")
    run(
        copy.root,
        "-c",
        "user.name=Agent",
        "-c",
        "user.email=agent@example.invalid",
        "commit",
        "-qam",
        "own",
    )
    own = run(copy.root, "rev-parse", "HEAD")
    agent_stages_a_stranger(copy)
    assert not git.commit_branch(copy.root, copy.branch, ["a.txt"], "m", no_hooks)
    assert run(copy.root, "rev-parse", "HEAD") == own
    assert staged(copy) == {"stranger.txt"}


# --- a job's file an agent took out with git itself (git rm, git mv) --------------------------


def gone_in_head(copy):
    return names(copy, "show", "--name-only", "--no-renames", "--diff-filter=D", "--format=")


def made_in_head(copy):
    return names(copy, "show", "--name-only", "--no-renames", "--diff-filter=A", "--format=")


def test_a_file_an_agent_took_out_with_git_rm_is_committed_gone(copy, no_hooks):
    run(copy.root, "rm", "-q", "--", "gone.txt")
    assert git.commit_branch(copy.root, copy.branch, ["gone.txt"], "m", no_hooks)
    assert gone_in_head(copy) == {"gone.txt"} and staged(copy) == set()


def test_a_file_an_agent_renamed_with_git_mv_is_committed_renamed(copy, no_hooks):
    run(copy.root, "mv", "--", "gone.txt", "moved.txt")
    assert git.commit_branch(copy.root, copy.branch, ["gone.txt", "moved.txt"], "m", no_hooks)
    assert gone_in_head(copy) == {"gone.txt"} and made_in_head(copy) == {"moved.txt"}
    assert staged(copy) == set()


def test_a_git_mv_to_a_name_not_the_job_s_commits_the_old_one_gone_and_leaves_the_new_staged(
    copy, no_hooks
):
    run(copy.root, "mv", "--", "gone.txt", "moved.txt")  # (moved.txt: held, say - a secret's name)
    assert git.commit_branch(copy.root, copy.branch, ["gone.txt"], "m", no_hooks)
    assert in_head(copy) == {"gone.txt"} and gone_in_head(copy) == {"gone.txt"}
    assert staged(copy) == {"moved.txt"} and (copy.root / "moved.txt").exists()


def test_a_git_rm_cached_of_a_file_still_in_the_folder_is_no_change(copy, no_hooks):
    run(copy.root, "rm", "-q", "--cached", "--", "gone.txt")
    tip = run(copy.root, "rev-parse", "HEAD")
    assert not git.commit_branch(copy.root, copy.branch, ["gone.txt"], "m", no_hooks)
    assert run(copy.root, "rev-parse", "HEAD") == tip and staged(copy) == set()


def test_a_path_found_nowhere_is_passed_over_and_the_rest_goes_in(copy, no_hooks):
    """Not in HEAD, the index or the folder: one an agent committed gone itself, say."""
    tip = run(copy.root, "rev-parse", "HEAD")
    assert not git.commit_branch(copy.root, copy.branch, ["nowhere.txt"], "m", no_hooks)
    assert run(copy.root, "rev-parse", "HEAD") == tip
    (copy.root / "a.txt").write_text("one\nTWO\n")
    assert git.commit_branch(copy.root, copy.branch, ["nowhere.txt", "a.txt"], "m", no_hooks)
    assert in_head(copy) == {"a.txt"}


def test_a_deletion_the_agent_committed_itself_is_no_commit_of_koloni_s(copy, no_hooks):
    run(copy.root, "rm", "-q", "--", "gone.txt")
    run(copy.root, "commit", "-qm", "own")
    own = run(copy.root, "rev-parse", "HEAD")
    assert not git.commit_branch(copy.root, copy.branch, ["gone.txt"], "m", no_hooks)
    assert run(copy.root, "rev-parse", "HEAD") == own


def test_a_git_rm_while_a_merge_is_concluded_goes_into_the_merge(copy, no_hooks):
    tip = merging(copy)
    run(copy.root, "rm", "-q", "--", "gone.txt")
    assert git.commit_branch(copy.root, copy.branch, ["a.txt", "gone.txt"], "m", no_hooks)
    concluded(copy, tip)
    assert "gone.txt" not in names(copy, "ls-tree", "-r", "--name-only", "HEAD")
    assert staged(copy) == set()


def test_a_git_mv_to_a_name_not_the_job_s_while_a_merge_is_concluded_leaves_it_in_the_folder(
    copy, no_hooks
):
    tip = merging(copy)
    run(copy.root, "mv", "--", "gone.txt", "moved.txt")
    assert git.commit_branch(copy.root, copy.branch, ["a.txt", "gone.txt"], "m", no_hooks)
    concluded(copy, tip)
    tracked = names(copy, "ls-tree", "-r", "--name-only", "HEAD")
    assert "gone.txt" not in tracked and "moved.txt" not in tracked
    assert (copy.root / "moved.txt").exists() and staged(copy) == set()


def test_a_deletion_named_in_another_case_than_the_index_is_refused_never_passed_over(
    copy, no_hooks
):
    """The index holds Docs/a.md and docs/b.md, one folder on a file system that folds case; the
    job deletes Docs/b.md, as its copy names it. `add` cannot match that: said, not False."""
    (copy.root / "Docs").mkdir()
    (copy.root / "Docs" / "a.md").write_text("a\n")
    run(copy.root, "add", "--", "Docs/a.md")
    blob = (
        subprocess.run(
            ["git", "hash-object", "-w", "--stdin"],
            cwd=copy.root,
            input=b"b\n",
            capture_output=True,
        )
        .stdout.decode()
        .strip()
    )
    run(copy.root, "update-index", "--add", "--cacheinfo", f"100644,{blob},docs/b.md")
    run(copy.root, "commit", "-qm", "own")
    run(copy.root, "checkout", "-q", "--", ".")
    if not (copy.root / "Docs" / "b.md").exists():
        pytest.skip("this file system keeps Docs and docs apart")
    (copy.root / "Docs" / "b.md").unlink()
    tip = run(copy.root, "rev-parse", "HEAD")
    with pytest.raises(git.Refused, match="did not match"):
        git.commit_branch(copy.root, copy.branch, ["Docs/b.md"], "m", no_hooks)
    assert run(copy.root, "rev-parse", "HEAD") == tip


def test_a_file_a_folder_of_its_name_took_the_place_of_is_committed_gone_and_the_folder_in(
    copy, no_hooks
):
    (copy.root / "gone.txt").unlink()
    (copy.root / "gone.txt").mkdir()
    (copy.root / "gone.txt" / "x").write_text("x\n")
    assert git.commit_branch(copy.root, copy.branch, ["gone.txt", "gone.txt/x"], "m", no_hooks)
    assert gone_in_head(copy) == {"gone.txt"} and made_in_head(copy) == {"gone.txt/x"}
    assert staged(copy) == set()


def test_a_folder_a_file_of_its_name_took_the_place_of_is_committed_gone_and_the_file_in(
    copy, no_hooks
):
    (copy.root / "d").mkdir()
    (copy.root / "d" / "x").write_text("x\n")
    run(copy.root, "add", "--", "d/x")
    run(copy.root, "commit", "-qm", "own")
    (copy.root / "d" / "x").unlink()
    (copy.root / "d").rmdir()
    (copy.root / "d").write_text("a file now\n")
    assert git.commit_branch(copy.root, copy.branch, ["d/x", "d"], "m", no_hooks)
    assert gone_in_head(copy) == {"d/x"} and made_in_head(copy) == {"d"}
    assert staged(copy) == set()


def test_a_file_a_folder_took_the_place_of_while_a_merge_is_concluded_goes_into_the_merge(
    copy, no_hooks
):
    tip = merging(copy)
    (copy.root / "gone.txt").unlink()
    (copy.root / "gone.txt").mkdir()
    (copy.root / "gone.txt" / "x").write_text("x\n")
    paths = ["a.txt", "gone.txt", "gone.txt/x"]
    assert git.commit_branch(copy.root, copy.branch, paths, "m", no_hooks)
    concluded(copy, tip)
    tracked = names(copy, "ls-tree", "-r", "--name-only", "HEAD")
    assert "gone.txt/x" in tracked and "gone.txt" not in tracked and staged(copy) == set()
