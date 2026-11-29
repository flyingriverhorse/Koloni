"""Source Control's stashes (0.1.11, `app.git.shelf`): what is set aside, setting aside, bringing
back, dropping - a stash named by the commit it is, not by its place in the list. Real git."""

import subprocess

import pytest
from pydantic import ValidationError

from app import git
from app.shapes.schemas_git import GitStashPickIn
from tests.test_git_view import run
from tests.test_take_in_scenarios import needs_git, repository

pytestmark = needs_git


def marker(path, *, writes_to):
    """A program of the repository's (a hook, a signing program) that only leaves a mark wherever it
    runs - so a test sees whether it ran, and nothing real is started."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(f'#!/bin/sh\necho ran >> "{writes_to.as_posix()}"\n'.encode())
    path.chmod(0o755)
    return writes_to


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
    (folder / "b.txt").write_bytes(b"b\n")
    repository(folder)
    return folder


def refused(what, *args, **more) -> str:
    with pytest.raises(git.Refused) as told:
        what(*args, **more)
    return str(told.value)


def test_what_is_set_aside_is_listed_newest_first_and_the_folder_is_clean(repo):
    assert git.stashes(repo) == []
    (repo / "a.txt").write_bytes(b"first\n")
    git.stash_put(repo, "  the first\n one ")
    (repo / "b.txt").write_bytes(b"second\n")
    (repo / "new.txt").write_bytes(b"new\n")
    git.stash_put(repo, untracked=True)
    seen = git.state(repo)
    assert (seen["changed"], seen["untracked"], seen["stashes"]) == ([], [], 2)
    newest, oldest = git.stashes(repo)
    assert (newest["index"], oldest["index"]) == (0, 1)
    assert oldest["message"].endswith("the first one") and newest["message"].startswith(
        "WIP on main"
    )
    assert len(newest["sha"]) == 40 and isinstance(newest["at"], int)
    assert not (repo / "new.txt").exists()


def test_new_files_stay_unless_they_are_asked_for_and_nothing_is_no_stash(repo):
    (repo / "new.txt").write_bytes(b"new\n")
    assert refused(git.stash_put, repo) == git.NOTHING_TO_STASH
    assert (repo / "new.txt").exists() and git.stashes(repo) == []
    git.stash_put(repo, untracked=True)
    assert not (repo / "new.txt").exists()


def test_a_stash_is_brought_back_by_the_commit_it_is_and_popped_it_is_gone(repo):
    (repo / "a.txt").write_bytes(b"first\n")
    git.stash_put(repo, "first")
    (repo / "b.txt").write_bytes(b"second\n")
    git.stash_put(repo, "second")
    first = git.stashes(repo)[1]["sha"]
    git.stash_apply(repo, first)
    assert (repo / "a.txt").read_bytes() == b"first\n" and (repo / "b.txt").read_bytes() == b"b\n"
    assert len(git.stashes(repo)) == 2  # (applied: kept)
    run(repo, "checkout", "--", "a.txt")
    git.stash_apply(repo, first, pop=True)
    assert [one["message"].split(": ")[-1] for one in git.stashes(repo)] == ["second"]
    assert (repo / "a.txt").read_bytes() == b"first\n"


def test_a_stash_named_by_its_place_cannot_be_the_wrong_one(repo):
    """The list moves as stashes come and go: a drop of "the second" after a new one came would
    drop another. By its commit there is one stash it can be, or none."""
    (repo / "a.txt").write_bytes(b"keep me\n")
    git.stash_put(repo, "keep")
    (repo / "b.txt").write_bytes(b"drop me\n")
    git.stash_put(repo, "drop")
    drop = git.stashes(repo)[0]["sha"]
    (repo / "a.txt").write_bytes(b"a newer one\n")
    git.stash_put(repo, "newer")  # (the list moved: "drop" is the second now)
    git.stash_drop(repo, drop)
    assert [one["message"].split(": ")[-1] for one in git.stashes(repo)] == ["newer", "keep"]
    assert refused(git.stash_drop, repo, drop) == git.NO_SUCH_STASH
    assert refused(git.stash_apply, repo, "0" * 40) == git.NO_SUCH_STASH
    for odd in ("", "stash@{0}", "--all", "-q"):
        assert refused(git.stash_drop, repo, odd) == git.NO_SUCH_STASH
    assert len(git.stashes(repo)) == 2


def test_a_stash_that_meets_a_conflict_says_so_and_is_kept(repo):
    (repo / "a.txt").write_bytes(b"set aside\n")
    git.stash_put(repo, "mine")
    (repo / "a.txt").write_bytes(b"committed meanwhile\n")
    run(repo, "commit", "-q", "-am", "meanwhile")
    said = refused(git.stash_apply, repo, git.stashes(repo)[0]["sha"], pop=True)
    assert said.startswith(git.PARTLY_BACK)  # (said as it is: part of it is in the folder)
    assert len(git.stashes(repo)) == 1  # (a pop that met a conflict keeps the stash)
    assert [one["path"] for one in git.state(repo)["conflicted"]] == ["a.txt"]


def test_a_message_that_reads_like_an_option_is_a_message(repo):
    (repo / "a.txt").write_bytes(b"x\n")
    git.stash_put(repo, "--all --keep-index")
    (only,) = git.stashes(repo)
    assert only["message"].endswith("--all --keep-index")
    assert (repo / "a.txt").read_bytes() == b"a\n"


def test_a_folder_that_is_no_repository_has_no_stashes(tmp_path):
    assert git.stashes(tmp_path) is None


def test_a_row_that_is_no_stash_ends_the_list(repo, monkeypatch):
    """What git wrote is read as the format asked for: a row whose id is none (a program's words
    on the output) is not a stash, and nothing after it is trusted."""
    one, other = "a" * 40, "b" * 64
    rows = f"{one}\x1f1\x1fone\0gpg: Signature made\x1f2\x1ftwo\0{other}\x1f3\x1fthree\0"
    monkeypatch.setattr(git, "_said", lambda *args, **more: rows)
    assert [(found["sha"], found["message"]) for found in git.stashes(repo)] == [(one, "one")]


def test_a_stash_is_brought_back_by_its_commit_whatever_came_meanwhile(repo, monkeypatch):
    """Between the look and the deed another stash came: the one asked for is the one that
    comes back, not the one that now stands in its place."""
    (repo / "a.txt").write_bytes(b"the one asked for\n")
    git.stash_put(repo, "asked for")
    asked = git.stashes(repo)[0]["sha"]
    nth = git._nth

    def meanwhile(project, exe, sha):
        found = nth(project, exe, sha)
        (repo / "b.txt").write_bytes(b"another, meanwhile\n")
        run(repo, "stash", "push", "-q", "-m", "came meanwhile")
        return found

    monkeypatch.setattr(git, "_nth", meanwhile)
    git.stash_apply(repo, asked)
    assert (repo / "a.txt").read_bytes() == b"the one asked for\n"
    assert (repo / "b.txt").read_bytes() == b"b\n"


def came_meanwhile(repo, monkeypatch) -> list[str]:
    """Another stash comes in between the look at the list and the drop: its id, once it came."""
    came, nth = [], git._nth

    def meanwhile(project, exe, sha):
        found = nth(project, exe, sha)
        (repo / "b.txt").write_bytes(b"came meanwhile\n")
        run(repo, "stash", "push", "-q", "-m", "came meanwhile")
        came.append(run(repo, "rev-parse", "stash@{0}"))
        return found  # (the place it had: another stash stands there now)

    monkeypatch.setattr(git, "_nth", meanwhile)
    return came


def test_a_drop_that_hit_another_stash_puts_it_back_and_is_refused(repo, monkeypatch):
    """git drops by place: where a stash came in the moment between, what was dropped is held
    against what was asked for - another one is stored back, with what was said of it, and nothing
    is lost. git's own line is what is read: words in brackets after it change nothing."""
    (repo / "a.txt").write_bytes(b"to drop\n")
    git.stash_put(repo, "to drop")
    asked = git.stashes(repo)[0]["sha"]
    came_meanwhile(repo, monkeypatch)
    stash = git._stash

    def with_more_said(project, exe, *args, **more):
        code, out, err = stash(project, exe, *args, **more)
        return code, out + (b"(and a word in brackets)\n" if "drop" in args else b""), err

    monkeypatch.setattr(git, "_stash", with_more_said)
    assert refused(git.stash_drop, repo, asked) == git.NO_SUCH_STASH
    held = git.stashes(repo)
    assert asked in [one["sha"] for one in held] and len(held) == 2
    # (put back on top, as what it was: not a stash of another name)
    assert [one["message"] for one in held] == ["On main: came meanwhile", "On main: to drop"]
    git.stash_apply(repo, held[0]["sha"])
    assert (repo / "b.txt").read_bytes() == b"came meanwhile\n"


def test_a_stash_dropped_by_mistake_that_cannot_be_put_back_is_named(repo, monkeypatch):
    """Where git will not store the other stash again, its commit's id is said: it can still be
    brought back by it, and nothing is lost unsaid. Where git does not say which one it dropped,
    the drop is said to have failed, with what git said."""
    (repo / "a.txt").write_bytes(b"to drop\n")
    git.stash_put(repo, "to drop")
    asked = git.stashes(repo)[0]["sha"]
    came = came_meanwhile(repo, monkeypatch)
    stash = git._stash

    def no_store(project, exe, *args, **more):
        if "store" in args:
            return 1, b"", b"error: cannot lock ref 'refs/stash'"
        return stash(project, exe, *args, **more)

    monkeypatch.setattr(git, "_stash", no_store)
    said = refused(git.stash_drop, repo, asked)
    assert came[0] in said and "cannot lock ref" in said
    assert [one["sha"] for one in git.stashes(repo)] == [asked]
    monkeypatch.setattr(git, "_stash", lambda *args, **more: (0, b"Dropped it\n", b""))
    said = refused(git.stash_drop, repo, asked)
    assert "Dropped it" in said and said != git.NO_SUCH_STASH


def test_a_pop_whose_drop_is_refused_says_it_is_back_and_kept(repo, monkeypatch):
    (repo / "a.txt").write_bytes(b"set aside\n")
    git.stash_put(repo, "mine")
    sha = git.stashes(repo)[0]["sha"]
    stash = git._stash

    def dropped_meanwhile(project, exe, *args, **more):
        done = stash(project, exe, *args, **more)
        if "apply" in args:
            run(repo, "stash", "drop", "-q")
        return done

    monkeypatch.setattr(git, "_stash", dropped_meanwhile)
    said = refused(git.stash_apply, repo, sha, pop=True)
    assert said.startswith(git.BACK_NOT_DROPPED) and git.NO_SUCH_STASH in said
    assert (repo / "a.txt").read_bytes() == b"set aside\n"


def test_a_pop_and_a_drop_without_the_repository_s_hooks_run_none(repo, tmp_path):
    """The Orchestrator's tool brings back and drops with none of the repository's hooks (a
    `reference-transaction` hook runs where the last stash is dropped: the list's ref goes); the
    user's own click runs theirs."""
    (repo / "a.txt").write_bytes(b"one\n")
    git.stash_put(repo, "one")
    ran = marker(repo / ".git" / "hooks" / "reference-transaction", writes_to=tmp_path / "ran.txt")
    git.stash_drop(repo, git.stashes(repo)[0]["sha"])
    assert ran.exists()  # (the hook is there, and runs at such a drop)
    ran.unlink()
    no_hooks = tmp_path / "no-hooks"
    for said in (b"two\n", b"three\n"):
        (repo / "a.txt").write_bytes(said)
        git.stash_put(repo, said.decode().strip(), no_hooks=no_hooks)
        (only,) = git.stashes(repo)
        if said == b"two\n":
            git.stash_apply(repo, only["sha"], pop=True, no_hooks=no_hooks)
            assert (repo / "a.txt").read_bytes() == b"two\n"
            run(repo, "checkout", "--", "a.txt")
        else:
            git.stash_drop(repo, only["sha"], no_hooks)
    assert git.stashes(repo) == [] and not ran.exists()


def test_the_stashes_are_read_with_no_signing_program_run_and_in_utf_8(repo, tmp_path, monkeypatch):
    """A stash's commit may carry a signature, and the repository's settings may say to show one
    (`log.showSignature`, with a program of its own) and to write the list in another encoding:
    the list is read in UTF-8, with no program of the repository's run."""
    monkeypatch.setenv("GNUPGHOME", str(tmp_path / "gnupg"))  # (no gpg of the user's, ever)
    ran = marker(tmp_path / "fake-gpg", writes_to=tmp_path / "ran.txt")
    run(repo, "config", "gpg.program", (tmp_path / "fake-gpg").as_posix())
    (repo / "a.txt").write_bytes(b"x\n")
    git.stash_put(repo, "plain")
    head, _, said = run(repo, "cat-file", "commit", "stash@{0}").partition("\n\n")
    signature = " -----BEGIN PGP SIGNATURE-----\n \n iQEzBAABCAAd\n -----END PGP SIGNATURE-----"
    signed = f"{head}\ngpgsig{signature}\n\n{said}\n".encode()
    made = subprocess.run(
        ["git", "hash-object", "-t", "commit", "-w", "--stdin"],
        cwd=repo,
        input=signed,
        capture_output=True,
        check=True,
    )
    sha = made.stdout.decode().strip()
    run(repo, "stash", "store", "-m", "signed", sha)
    run(repo, "config", "log.showSignature", "true")
    subprocess.run(["git", "stash", "list"], cwd=repo, capture_output=True)
    assert ran.exists()  # (git itself would run it)
    ran.unlink()
    run(repo, "config", "i18n.logOutputEncoding", "UTF-16")
    assert [one["message"] for one in git.stashes(repo)] == ["signed", "On main: plain"]
    assert git._nth(repo, git.find(), sha)[0] == "stash@{0}"
    git.stash_drop(repo, sha)
    assert [one["message"] for one in git.stashes(repo)] == ["On main: plain"]
    assert not ran.exists()


def test_what_is_in_dot_koloni_is_never_set_aside(repo):
    """KOLONİ's own folder is not touched: a stash KOLONİ makes leaves `.koloni/` as it is - new
    files and changed ones - and says so. A file that stands where a stash's new file would come
    back stays as it is, and the stash is kept."""
    (repo / ".koloni").mkdir()
    (repo / ".koloni" / "settings.json").write_bytes(b"{}\n")
    run(repo, "add", ".koloni")
    run(repo, "commit", "-q", "-m", "settings")
    (repo / ".koloni" / "settings.json").write_bytes(b'{"mine": 1}\n')
    (repo / ".koloni" / "rules.md").write_bytes(b"my rules\n")
    assert refused(git.stash_put, repo, untracked=True).startswith(git.NOTHING_TO_STASH)
    (repo / "notes.md").write_bytes(b"notes\n")
    (repo / "a.txt").write_bytes(b"changed\n")
    said = git.stash_put(repo, untracked=True)
    assert git.KOLONI_STAYS in said and ".koloni/rules.md" in said
    assert (repo / ".koloni" / "rules.md").read_bytes() == b"my rules\n"
    assert (repo / ".koloni" / "settings.json").read_bytes() == b'{"mine": 1}\n'
    assert not (repo / "notes.md").exists() and (repo / "a.txt").read_bytes() == b"a\n"
    (only,) = git.stashes(repo)
    assert run(repo, "show", "--name-only", "--format=", f"{only['sha']}^3") == "notes.md"
    assert run(repo, "diff", "--name-only", f"{only['sha']}^1", only["sha"]) == "a.txt"
    (repo / "notes.md").write_bytes(b"written since\n")
    assert refused(git.stash_apply, repo, only["sha"], pop=True).startswith(git.PARTLY_BACK)
    assert (repo / "notes.md").read_bytes() == b"written since\n" and len(git.stashes(repo)) == 1


def as_it_is(repo) -> tuple:
    """The index, the folder and the stash list, as they are: a refusal leaves each as it was."""
    folder = sorted(
        (str(path.relative_to(repo)), path.read_bytes())
        for path in repo.rglob("*")
        if path.is_file() and ".git" not in path.relative_to(repo).parts
    )
    return run(repo, "ls-files", "-s"), folder, [one["sha"] for one in git.stashes(repo)]


def test_a_staged_change_of_dot_koloni_makes_the_stash_wait(repo):
    """A stash's trees are made of the whole index: a staged `.koloni/` change would go into it,
    and come back over KOLONİ's own later. The stash waits until it is unstaged - a rename out of
    the folder too -, and nothing is changed meanwhile."""
    (repo / ".koloni").mkdir()
    (repo / ".koloni" / "settings.json").write_bytes(b"{}\n")
    (repo / ".koloni" / "rules.md").write_bytes(b"rules\n")
    run(repo, "add", ".koloni")
    run(repo, "commit", "-q", "-m", "settings")
    (repo / ".koloni" / "settings.json").write_bytes(b'{"mine": 1}\n')
    run(repo, "add", ".koloni/settings.json")
    (repo / "a.txt").write_bytes(b"changed\n")
    before = as_it_is(repo)
    said = refused(git.stash_put, repo, "m")
    assert said.startswith(git.KOLONI_STAGED) and ".koloni/settings.json" in said
    assert as_it_is(repo) == before
    run(repo, "restore", "--staged", ".koloni/settings.json")
    run(repo, "mv", ".koloni/rules.md", "rules.md")
    before = as_it_is(repo)
    said = refused(git.stash_put, repo, "m", untracked=True)
    assert said.startswith(git.KOLONI_STAGED) and ".koloni/rules.md" in said
    assert as_it_is(repo) == before
    run(repo, "mv", "rules.md", ".koloni/rules.md")
    run(repo, "restore", "--staged", ".koloni/rules.md")
    git.stash_put(repo, "m")  # (unstaged, it stays as it is - and the rest is set aside)
    assert (repo / ".koloni" / "settings.json").read_bytes() == b'{"mine": 1}\n'
    assert (repo / "a.txt").read_bytes() == b"a\n" and len(git.stashes(repo)) == 1


def test_a_stash_that_holds_anything_of_dot_koloni_is_not_brought_back(repo):
    """KOLONİ does not write its own folder from a stash, whoever made it (`git stash -u` of the
    user's): an apply or a pop of one that holds a `.koloni/` file - changed, or new - is the
    user's to do with git, and nothing of it is applied."""
    (repo / ".koloni").mkdir()
    (repo / ".koloni" / "settings.json").write_bytes(b"{}\n")
    run(repo, "add", ".koloni")
    run(repo, "commit", "-q", "-m", "settings")
    (repo / ".koloni" / "settings.json").write_bytes(b'{"theirs": 1}\n')
    (repo / "a.txt").write_bytes(b"changed\n")
    run(repo, "stash", "push", "-q", "-m", "outside")
    (repo / ".koloni" / "recipes").mkdir()
    (repo / ".koloni" / "recipes" / "x.md").write_bytes(b"from the stash\n")
    run(repo, "stash", "push", "-q", "-u", "-m", "outside, new files")
    new_files, tracked = (one["sha"] for one in git.stashes(repo))
    before = as_it_is(repo)
    for sha, path in ((tracked, ".koloni/settings.json"), (new_files, ".koloni/recipes/x.md")):
        for pop in (False, True):
            said = refused(git.stash_apply, repo, sha, pop=pop)
            assert said.startswith(git.KOLONI_HELD) and path in said
            assert as_it_is(repo) == before


def test_a_repository_that_says_whitespace_is_an_error_still_has_its_stash(repo, monkeypatch):
    """git sets a stash's changes back by `git apply` (its pathspec's way): a repository's
    `apply.whitespace=error` met a committed line's trailing space there, after the stash was
    made. And where git fails after it made one, that is said: it is in the list, and the folder
    still holds the changes."""
    (repo / "ws.txt").write_bytes(b"one  \nthree\r\nfour\n")
    run(repo, "add", "ws.txt")
    run(repo, "commit", "-q", "-m", "ws")
    run(repo, "config", "apply.whitespace", "error")
    (repo / "ws.txt").write_bytes(b"one  \nchanged \t\r\nfour  \nfive\n")
    git.stash_put(repo, "mine")
    assert run(repo, "status", "--porcelain") == "" and len(git.stashes(repo)) == 1
    (repo / "ws.txt").write_bytes(b"one  \nchanged \t\r\nfour  \nfive\n")
    stash = git._stash

    def as_the_repository_says(project, exe, *args, **more):
        if "push" in args:  # (the repository's word over KOLONİ's: git fails after the stash)
            at = args.index("stash")
            args = (*args[:at], "-c", "apply.whitespace=error", *args[at:])
        return stash(project, exe, *args, **more)

    monkeypatch.setattr(git, "_stash", as_the_repository_says)
    said = refused(git.stash_put, repo, "again")
    assert git.STASH_MADE in said and "whitespace" in said
    assert len(git.stashes(repo)) == 2
    assert (repo / "ws.txt").read_bytes() == b"one  \nchanged \t\r\nfour  \nfive\n"


def test_dot_koloni_as_a_file_stays_and_no_stash_is_said_to_be_made_where_git_made_none(
    repo, monkeypatch
):
    (repo / ".koloni").write_bytes(b"a file\n")
    run(repo, "add", ".koloni")
    run(repo, "commit", "-q", "-m", "a file of that name")
    (repo / ".koloni").write_bytes(b"a file, changed\n")
    before = as_it_is(repo)
    said = refused(git.stash_put, repo, "m")
    assert said.startswith(git.NOTHING_TO_STASH) and git.KOLONI_STAYS in said
    assert as_it_is(repo) == before
    (repo / "a.txt").write_bytes(b"changed\n")
    stash = git._stash
    monkeypatch.setattr(  # (git answers "No local changes to save", and makes none)
        git,
        "_stash",
        lambda project, exe, *args, **more: (
            (0, b"No local changes to save\n", b"")
            if "push" in args
            else stash(project, exe, *args, **more)
        ),
    )
    assert refused(git.stash_put, repo, "m").startswith(git.NO_STASH_MADE)


def test_literal_pathspecs_in_the_environment_do_not_break_a_stash(repo, monkeypatch):
    """`GIT_LITERAL_PATHSPECS=1` where KOLONİ runs would read KOLONİ's own pathspec as a file's
    name: none would match, and with new files git would say there was nothing to set aside."""
    monkeypatch.setenv("GIT_LITERAL_PATHSPECS", "1")
    (repo / ".koloni").mkdir()
    (repo / ".koloni" / "rules.md").write_bytes(b"my rules\n")
    (repo / "a.txt").write_bytes(b"changed\n")
    git.stash_put(repo, "tracked")
    (repo / "b.txt").write_bytes(b"changed\n")
    (repo / "new.txt").write_bytes(b"new\n")
    git.stash_put(repo, "new files too", untracked=True)
    assert len(git.stashes(repo)) == 2 and not (repo / "new.txt").exists()
    assert (repo / ".koloni" / "rules.md").read_bytes() == b"my rules\n"
    assert (repo / "a.txt").read_bytes() == b"a\n" and (repo / "b.txt").read_bytes() == b"b\n"


def test_a_repository_of_sha_256_ids_has_its_stashes(tmp_path, repo):
    fresh = tmp_path / "sha256"
    made = subprocess.run(
        ["git", "init", "-q", "--object-format=sha256", "-b", "main", str(fresh)],
        capture_output=True,
    )
    if made.returncode != 0:
        pytest.skip("this git makes no repository of SHA-256 ids")
    (fresh / "a.txt").write_bytes(b"a\n")
    repository(fresh)
    (fresh / "a.txt").write_bytes(b"set aside\n")
    git.stash_put(fresh, "mine")
    (only,) = git.stashes(fresh)
    assert len(only["sha"]) == 64 and GitStashPickIn(sha=only["sha"]).sha == only["sha"]
    git.stash_apply(fresh, only["sha"], pop=True)
    assert git.stashes(fresh) == [] and (fresh / "a.txt").read_bytes() == b"set aside\n"
    for odd in ("a" * 41, "a" * 63, "A" * 64):
        with pytest.raises(ValidationError):
            GitStashPickIn(sha=odd)


def test_what_is_said_of_a_stash_is_one_cut_line(repo):
    (repo / "a.txt").write_bytes(b"x\n")
    git.stash_put(repo, "y" * 180)
    (only,) = git.stashes(repo)
    assert len(only["message"]) <= git.STASH_MESSAGE and "\n" not in only["message"]
