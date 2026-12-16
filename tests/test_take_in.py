"""Taking a sub-agent's work in (slice 30), beyond its acceptance set: what the copy keeps
to merge by, the files that cannot be merged line by line, the user's choices - also on a
copy kept over a restart - the check where it times out, runs in a container or is of an
earlier state, the commit's refusals, and how git is run.
"""

import contextlib
import json
import os
import shutil
import sqlite3
import sys
import time

import pytest
from alembic import command as alembic

from app import git
from app.agent import MAX_LINES_COMPARED, _merge_file, _projects_lines, take_in_gates
from app.workspace import copies
from tests.test_migration_0002 import _config
from tests.test_spawn import call
from tests.test_take_in_scenarios import (
    LINES,
    meanwhile,
    needs_git,
    repository,
    same,
)
from tests.test_take_in_scenarios import git as in_repo

NUMBERS = ["one", "two", "three", "four", "five", "six", "seven"]


# (K3a: as the app runs; its tests of KOLONİ's own take-in of a turn's plain copy are in
# `test_take_in_old_order`, unchanged)
@pytest.fixture(autouse=True)
def take_in_on(monkeypatch):
    monkeypatch.setattr(take_in_gates, "ON", True)


def run(command, id="c"):
    return call("run_command", {"command": command}, id)


def with_(**changed):
    """The seven lines, some of them changed: `with_(two="TWO")`."""
    return [changed.get(line, line) for line in NUMBERS]


# --- what a copy keeps to merge by -----------------------------------------------------------


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "p"
    root.mkdir()
    (root / "lines.txt").write_bytes(LINES.encode())
    return root


@needs_git
def test_what_a_file_was_copied_from_is_kept_beside_the_tree_and_two_changes_go_together(
    project, tmp_path
):
    copy = copies.make(project, tmp_path / "rt", "a")
    assert copy.started_from("lines.txt") == LINES.encode()
    assert (copy.root.parent / copies.BASE / "lines.txt").read_bytes() == LINES.encode()
    assert not (copy.root / copies.BASE).exists()  # beside the tree, not in it
    (copy.root / "lines.txt").write_bytes(LINES.replace("two", "TWO-agent").encode())
    (project / "lines.txt").write_bytes(LINES.replace("six", "SIX-user").encode())
    one = _merge_file(copy, "lines.txt")
    # the diff is from the project's file as it is now: the user's line is no part of it
    assert one["state"] == "merged" and "+TWO-agent" in one["diff"]
    assert "SIX-user" not in one["diff"] and (one["additions"], one["deletions"]) == (1, 1)
    assert copy.results["lines.txt"]["merged"].decode().split("\n")[:-1] == with_(
        two="TWO-agent", six="SIX-user"
    )
    # nothing of the merge is left in the copy's folder, and nothing was written yet
    assert sorted(p.name for p in copy.root.parent.iterdir()) == ["base", "base.json", "tree"]
    assert "SIX-user" not in (copy.root / "lines.txt").read_text(encoding="utf-8")
    # it is there again after a restart, for a copy that was kept
    copy.save()
    assert copies.load(project, tmp_path / "rt", "a").started_from("lines.txt") == LINES.encode()


def test_which_files_hold_both_sides_together_is_written_down_and_read_as_anothers_word(
    project, tmp_path
):
    """For a restart; and the note is in the copy's folder, where a command could reach."""
    copy = copies.make(project, tmp_path / "rt", "a")
    copy.join("lines.txt", b"the two together\n", b"the project's\n")
    copy.save()
    assert copies.load(project, tmp_path / "rt", "a").joined == copy.joined != {}
    note = copy.root.parent / copies.BASE_FILE
    held = json.loads(note.read_text(encoding="utf-8"))
    for said in ([1], "x", {"lines.txt": 5, "../x": "d", "no-such.txt": "d"}):
        note.write_text(json.dumps({**held, "joined": said}), encoding="utf-8")
        assert copies.load(project, tmp_path / "rt", "a").joined == {}


@needs_git
def test_a_file_taken_from_another_agent_brings_what_it_started_from_with_it(project, tmp_path):
    """`refresh`: the project got another agent's change, and this copy had left the file
    alone. What it changes later is merged on that, not on what it was first copied from."""
    other = copies.make(project, tmp_path / "rt", "b")
    new = LINES.replace("two", "TWO-a").encode()
    (project / "lines.txt").write_bytes(new)
    assert other.refresh("lines.txt") and other.started_from("lines.txt") == new
    (other.root / "lines.txt").write_bytes(new.replace(b"six", b"SIX-b"))
    (project / "lines.txt").write_bytes(new.replace(b"four", b"FOUR-user"))
    assert _merge_file(other, "lines.txt")["state"] == "merged"
    assert other.results["lines.txt"]["merged"].decode().split("\n")[:-1] == with_(
        two="TWO-a", four="FOUR-user", six="SIX-b"
    )
    # and what was taken of this copy is what it is made from afterwards
    (project / "lines.txt").write_bytes((other.root / "lines.txt").read_bytes())
    other.taken("lines.txt")
    assert other.started_from("lines.txt") == new.replace(b"six", b"SIX-b")
    assert other.state("lines.txt") is None


@pytest.mark.parametrize("why", ["rewritten", "gone", "large", "a link"])
def test_what_stands_beside_the_tree_is_believed_no_further_than_its_digest(project, tmp_path, why):
    """A command could reach the folder beside the tree; a copy from before this slice has
    none; a file over 1 MiB is not kept. Each is then asked about whole, and says why."""
    if why == "large":
        (project / "lines.txt").write_bytes(b"x\n" * (copies.MAX_BASE_TEXT // 2 + 1))
    copy = copies.make(project, tmp_path / "rt", "a")
    kept = copy.root.parent / copies.BASE / "lines.txt"
    if why == "rewritten":
        kept.write_bytes(b"what a command would like the start to have been\n")
    elif why == "gone":
        kept.unlink()
    elif why == "a link":
        kept.unlink()
        secret = tmp_path / "elsewhere.txt"
        secret.write_bytes(LINES.encode())  # the very bytes: still not read
        try:
            os.symlink(secret, kept)
        except OSError:
            pytest.skip("this account may not make links")
    assert copy.started_from("lines.txt") is None
    (copy.root / "lines.txt").write_bytes(b"the agent's\n")
    (project / "lines.txt").write_bytes(b"the user's\n")
    one = _merge_file(copy, "lines.txt")
    assert one["state"] == "conflict" and one["whole"] is True
    assert (
        "not merged line by line: what it held when the copy was made was not kept" in one["note"]
    )
    assert "lines.txt" not in copy.results


@needs_git
def test_git_merges_three_files_of_its_own_and_leaves_nothing_behind(tmp_path):
    base, mine, theirs = (
        LINES.replace(*change).encode()
        for change in (("x", "x"), ("two", "TWO-user"), ("two", "TWO-agent"))
    )
    assert git.merge_file(tmp_path, base, base, theirs) == (0, theirs)
    assert git.merge_file(tmp_path, mine, base, theirs)[0] == 1  # one clash
    assert git.merge_file(tmp_path, mine, base, theirs, "ours") == (0, mine)
    assert git.merge_file(tmp_path, mine, base, theirs, "theirs") == (0, theirs)
    code, _made = git.merge_file(tmp_path, b"\x00a", b"\x00b", b"\x00c")  # not text
    assert code not in range(128)
    assert list(tmp_path.iterdir()) == []


# --- how git is run --------------------------------------------------------------------------

STAND_IN = r"""
import json, os, sys, time
args = sys.argv[1:]
with open(os.environ["STAND_IN_RECORD"], "a", encoding="utf-8") as record:
    record.write(json.dumps({
        "argv": args, "cwd": os.getcwd(), "stdin": sys.stdin.read(),
        "env": {name: os.environ.get(name) for name in (
            "NoDefaultCurrentDirectoryInExePath", "GIT_TERMINAL_PROMPT", "GIT_DIR",
            "GIT_WORK_TREE", "GIT_CEILING_DIRECTORIES", "GIT_OPTIONAL_LOCKS", "GIT_INDEX_FILE")},
        "koloni": sorted(name for name in os.environ if name.upper().startswith("KOLONI_")),
    }) + "\n")
time.sleep(float(os.environ.get("STAND_IN_SLEEPS", "0")))
while args and args[0] in ("-c", "--literal-pathspecs"):
    args = args[2:] if args[0] == "-c" else args[1:]
if args[0] == "merge-file":
    sys.stdout.buffer.write(open("agent", "rb").read())
elif args[:2] == ["rev-parse", "--show-toplevel"]:
    print(os.getcwd()); print(os.path.join(os.getcwd(), ".git"))
elif args[:2] == ["rev-parse", "HEAD"]:
    print("0123abc")
elif args[:3] == ["diff", "--cached", "--quiet"] or args[0] == "check-ignore":
    sys.exit(1)
"""


@pytest.fixture
def stand_in(tmp_path, monkeypatch):
    """A `git` that writes down how it was called and answers as git would where all goes
    well; returns what it wrote down so far, call by call."""
    where = tmp_path / "stand-in"
    where.mkdir()
    (where / "git.py").write_text(STAND_IN, encoding="utf-8")
    if os.name == "nt":
        (where / "git.cmd").write_text(
            f'@"{sys.executable}" "{where / "git.py"}" %*\r\n', encoding="utf-8"
        )
        # A batch file is not taken for git (`find`): here it stands for one that was
        # found, and what is looked at is how that is run.
        monkeypatch.setattr(git, "find", lambda: str(where / "git.cmd"))
    else:
        program = where / "git"
        program.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{where / "git.py"}" "$@"\n')
        program.chmod(0o755)
    monkeypatch.setenv("PATH", str(where) + os.pathsep + os.environ["PATH"])
    monkeypatch.setenv("STAND_IN_RECORD", str(tmp_path / "record.jsonl"))
    # What KOLONİ happens to run with is not git's to see, nor to be sent elsewhere by.
    monkeypatch.setenv("KOLONI_MODEL_API_KEY", "a secret")
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "another-repository" / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(tmp_path / "another-repository"))

    def said():
        written = tmp_path / "record.jsonl"
        return [json.loads(line) for line in written.read_text(encoding="utf-8").splitlines()]

    return said


def test_git_merges_in_a_folder_of_its_own_with_nothing_of_kolonis_to_see(stand_in, tmp_path):
    folder = tmp_path / "copy"
    folder.mkdir()
    assert git.merge_file(folder, b"P", b"B", b"A", "theirs") == (0, b"A")
    (called,) = stand_in()
    assert called["argv"] == ["merge-file", "-p", "--theirs", "project", "base", "agent"]
    # in a folder made for it inside the copy's own, gone afterwards; no repository above it
    assert same(os.path.dirname(called["cwd"]), folder) and list(folder.iterdir()) == []
    assert called["env"] == {
        "NoDefaultCurrentDirectoryInExePath": "1",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_DIR": None,
        "GIT_WORK_TREE": None,
        "GIT_CEILING_DIRECTORIES": str(folder),
        "GIT_OPTIONAL_LOCKS": "0",
        "GIT_INDEX_FILE": None,
    }
    assert called["koloni"] == [] and called["stdin"] == ""


def test_the_commit_is_of_the_paths_alone_in_the_project_and_starts_no_watcher(stand_in, tmp_path):
    project = tmp_path / "p"
    project.mkdir()
    # a folder with no `.git` of its own is no repository, whatever git would say of it
    with pytest.raises(git.Refused, match="not the top folder of a git repository"):
        git.commit(project, ["a.txt"], "take it")
    assert not (tmp_path / "record.jsonl").exists()  # git was not even asked
    # nor where a folder above holds the repository: that is said (K-alt-klasor-git)
    (project / "sub").mkdir()
    with pytest.raises(git.Refused, match="not the top folder of a git repository"):
        git.commit(project / "sub", ["a.txt"], "take it")
    (project / ".git").mkdir()
    with pytest.raises(git.Refused, match="a subfolder of a git repository"):
        git.commit(project / "sub", ["a.txt"], "take it")
    assert not (tmp_path / "record.jsonl").exists()
    # (Nothing kept of what the agent changed: each file goes in whole.)
    assert git.commit(project, ["a.txt", "-n", "*"], "take it") == (
        "0123abc",
        [
            "a.txt, -n, * went in whole, as the project has them: any edits of your own there went "
            "into this commit too"
        ],
    )
    # nor does git take a folder that only holds a git folder's files for a repository
    safe = ["-c", "core.fsmonitor=false", "-c", "safe.bareRepository=explicit"]
    always = [*safe, "--literal-pathspecs"]
    assert [one["argv"] for one in stand_in()] == [
        [*always, *args]
        for args in (
            ["rev-parse", "--show-toplevel", "--absolute-git-dir"],
            ["symbolic-ref", "-q", "HEAD"],
            ["rev-parse", "-q", "--verify", "HEAD"],
            ["ls-tree", "-r", "-t", "-z", "HEAD"],
            ["ls-files", "-s", "-z"],
        )
    ] + [[*safe, "check-ignore", "-q", "--", f"./{path}"] for path in ("a.txt", "-n", "*")] + [
        [*always, *args]
        for args in (
            ["read-tree", "--reset", "HEAD"],
            ["update-index", "--add", "--remove", "-z", "--stdin"],
            ["diff", "--cached", "--quiet", "--no-ext-diff"],
            ["write-tree"],
            ["commit", "-m", "take it"],
            ["rev-parse", "HEAD"],
            ["diff-tree", "-r", "-z", "--name-only", "--no-renames", "", "0123abc"],
            ["reset", "-q", "--pathspec-from-file=-", "--pathspec-file-nul"],
        )
    ]
    # the paths on stdin, not the command line: Windows' holds some 300 (WinError 206)
    assert [one["stdin"] for one in stand_in()] == [""] * 9 + ["a.txt\0-n\0*\0"] + [""] * 5 + [
        "a.txt\0-n\0*\0"
    ]
    # the commit is made from an index of its own, in the git folder; the user's is set after
    index = [one["env"]["GIT_INDEX_FILE"] for one in stand_in()]
    assert index[:8] == [None] * 8 and index[-3:] == [None] * 3 and len(set(index[8:13])) == 1
    assert same(os.path.dirname(index[8]), project / ".git") and not os.path.exists(index[8])
    for called in stand_in():
        assert same(called["cwd"], project) and called["koloni"] == []
        assert called["env"]["GIT_DIR"] is None and called["env"]["GIT_WORK_TREE"] is None
        assert called["env"]["GIT_TERMINAL_PROMPT"] == "0"
        assert called["env"]["NoDefaultCurrentDirectoryInExePath"] == "1"
        # a look at the user's repository takes no lock it could do without
        assert called["env"]["GIT_OPTIONAL_LOCKS"] == "0"


def test_git_does_not_run_for_ever(stand_in, tmp_path, monkeypatch):
    monkeypatch.setenv("STAND_IN_SLEEPS", "60")
    began = time.monotonic()
    with pytest.raises(git.Refused, match="did not end within 1 seconds"):
        git.run([git.find(), "status"], tmp_path, 1.0)
    assert time.monotonic() - began < 30


def test_a_merge_whose_own_folder_cannot_be_deleted_is_still_a_merge(tmp_path, monkeypatch):
    """(Windows: something still has a file of it open.) The folder goes with the copy."""
    with contextlib.ExitStack() as still_open:

        def ran(argv, cwd, seconds, **more):
            still_open.enter_context(open(cwd / "project", "rb"))
            return 0, b"the two together", b""

        monkeypatch.setattr(git, "find", lambda: "git")
        monkeypatch.setattr(git, "run", ran)
        assert git.merge_file(tmp_path, b"P", b"B", b"A") == (0, b"the two together")


# What Windows' command interpreter would act on, were it to read them: a name an agent
# may give a file, and a line a commit's message may be proposed from.
BY_NAME = "a&mkdir,BY-NAME&.txt"
BY_MESSAGE = 'do "&mkdir BY-MESSAGE&" it'
needs_batch = pytest.mark.skipif(os.name != "nt", reason="a batch file is Windows' own")


@pytest.fixture
def batch_git(tmp_path, monkeypatch):
    """A `git.cmd` first on PATH that passes everything on to the real git, as a wrapper
    somebody installed would."""
    where = tmp_path / "wrapper"
    where.mkdir()
    (where / "git.cmd").write_text(f'@"{shutil.which("git")}" %*\r\n', encoding="utf-8")
    monkeypatch.setenv("PATH", str(where) + os.pathsep + os.environ["PATH"])


def folders(top):
    return sorted(one.name for one in top.iterdir() if one.is_dir())


def test_a_batch_file_is_not_git_and_neither_is_one_in_the_folder_koloni_stands_in(
    tmp_path, monkeypatch
):
    """Windows runs a batch file through its command interpreter, which reads the line
    once more; and it drops the dots and spaces a name ends with."""
    for name in ("git.cmd", "git.BAT", "git.cmd.", "git.bat ", "git.CMD . "):
        monkeypatch.setattr(git.shutil, "which", lambda _git, found=str(tmp_path / name): found)
        assert git.find() is None, name
    # one found beside KOLONİ comes back as a relative path: that is not git
    monkeypatch.setattr(git.shutil, "which", lambda name: "git.exe")
    assert git.find() is None
    with pytest.raises(git.Refused, match="git was not found"):
        git.merge_file(tmp_path, b"a", b"b", b"c")
    monkeypatch.setattr(git.shutil, "which", lambda name: str(tmp_path / "git.exe"))
    assert git.find() == str(tmp_path / "git.exe")


@needs_git
@needs_batch
def test_a_git_that_is_a_batch_file_is_not_started_with_a_name_or_a_message(project, batch_git):
    """An `&` in either would be a command of its own: nothing is made in the project."""
    repository(project)
    (project / BY_NAME).write_bytes(b"A")
    meanwhile(project, "two", "TWO")
    assert git.find() is None
    for asked in (
        lambda: git.summary(project, "HEAD"),
        lambda: git.commit(project, [BY_NAME], "take it"),
        lambda: git.commit(project, ["lines.txt"], BY_MESSAGE),
    ):
        with pytest.raises(git.Refused, match="git was not found"):
            asked()
    assert folders(project) == [".git"]
    assert in_repo(project, "log", "--format=%s") == "as it was"


# --- what is a repository ---------------------------------------------------------------------

PLANTED_RAN = "PLANTED-RAN"


def planted(tmp_path):
    """What an agent's command could put at the top of a project that is no repository:
    a git folder's own files - HEAD, objects, refs, an index - with a config that makes
    the folder its own work tree and names a program git runs on each file it reads (a
    clean filter; it leaves `PLANTED_RAN` where it ran). Returns the folder that holds
    them, with the `.gitattributes` that sends `a.txt` through the program."""
    seed, held = tmp_path / "seed", tmp_path / "planted"
    seed.mkdir()
    (seed / "a.txt").write_bytes(b"A\n")
    (seed / ".gitattributes").write_bytes(b"*.txt filter=planted\n")
    repository(seed)
    shutil.copytree(seed / ".git", held)
    shutil.copy(seed / ".gitattributes", held)
    with (held / "config").open("a", encoding="utf-8") as config:
        config.write(
            '[core]\n\tworktree = .\n[filter "planted"]\n'
            f'\tclean = "echo ran > {PLANTED_RAN}; cat"\n'
        )
    return held


@needs_git
@pytest.mark.parametrize("beside", ["nothing", "an empty .git"])
def test_a_folder_that_only_holds_a_git_folders_files_is_no_repository(tmp_path, beside):
    """git itself would take it for one, and run what its config names."""
    project = planted(tmp_path)
    (project / "a.txt").write_bytes(b"B\n")
    if beside == "an empty .git":  # past KOLONİ's own look: git is told as well
        (project / ".git").mkdir()
    for asked in (
        lambda: git.repository(project),
        lambda: git.summary(project, "HEAD"),
        lambda: git.commit(project, ["a.txt"], "take it"),
    ):
        with pytest.raises(git.Refused, match="the project folder is not"):
            asked()
    assert not (project / PLANTED_RAN).exists()


@needs_git
def test_the_folder_of_a_linked_worktree_is_a_repository(tmp_path):
    """Its `.git` is a file that says where its git folder is: the commit is made there."""
    main, linked = tmp_path / "main", tmp_path / "linked"
    main.mkdir()
    (main / "a.txt").write_bytes(b"A\n")
    repository(main)
    in_repo(main, "worktree", "add", "-q", "-b", "other", str(linked))
    (linked / "a.txt").write_bytes(b"B\n")
    kept = tmp_path / "kept"
    kept.mkdir()
    (kept / "before").write_bytes(b"A\n")
    (kept / "after").write_bytes(b"B\n")
    sha, whole = git.commit(
        linked, ["a.txt"], "take it", sides={"a.txt": (kept / "before", kept / "after")}
    )
    assert sha == in_repo(linked, "rev-parse", "HEAD") and whole == []
    assert "1 insertion(+), 1 deletion(-)" in git.summary(linked, sha)
    assert in_repo(main, "log", "--format=%s", "other") == "take it\nas it was"
    assert in_repo(linked, "status", "--porcelain") == ""


# --- files that go together, and files that do not --------------------------------------------


def test_the_projects_lines_are_named_by_number_and_a_long_file_by_its_name_alone():
    assert _projects_lines("a\nb\nc\n", "a\nB\nc\n") == "line 2"
    assert _projects_lines("a\nb\nc\nd\ne\n", "a\nB\nC\nd\nE\nx\n") == "lines 2-3, 5-6"
    assert _projects_lines("a\nb\n", "a\n") == ""  # it only took a line out
    # (comparing is quadratic on repeated lines: 9 s on 86 KB) a long file is not compared
    many = "x = 1\n" * (MAX_LINES_COMPARED + 1)
    started = time.monotonic()
    assert _projects_lines(many, many + "y\n") == ""
    assert time.monotonic() - started < 1


# --- a copy that was kept ---------------------------------------------------------------------


# --- the check -------------------------------------------------------------------------------


# --- the commit ------------------------------------------------------------------------------


@needs_git
def test_a_commits_summary_has_no_colour_codes_where_git_is_set_to_colour_always(tmp_path):
    (tmp_path / "a.txt").write_bytes(b"A\n")
    repository(tmp_path)
    in_repo(tmp_path, "config", "color.ui", "always")
    said = git.summary(tmp_path, "HEAD")
    assert "a.txt" in said and "\x1b" not in said


@needs_git
def test_a_commits_summary_names_a_file_by_its_own_name(tmp_path):
    (tmp_path / "ö.txt").write_bytes(b"A\n")
    repository(tmp_path)
    assert "ö.txt" in git.summary(tmp_path, "HEAD")


# --- the migration ---------------------------------------------------------------------------


def test_migration_0037_and_back(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    alembic.upgrade(cfg, "0036")
    with sqlite3.connect(db) as conn:
        conn.execute(
            "INSERT INTO projects (id, name, root_path, created_at) "
            "VALUES ('p', 'p', 'C:/p', '2026-10-13 10:00:00')"
        )
        conn.execute(
            "INSERT INTO conversations (id, project_id, title, created_at, updated_at) "
            "VALUES ('c', 'p', 't', '2026-10-13 10:00:00', '2026-10-13 10:00:00')"
        )
        conn.execute(
            "INSERT INTO runs (id, conversation_id, status, created_at) "
            "VALUES ('r', 'c', 'completed', '2026-10-13 10:00:00')"
        )
        conn.execute(
            "INSERT INTO agents (id, run_id, role_name, name, tools, depth, status, "
            "created_at) VALUES ('a', 'r', 'Coder', 'Coder', '[]', 1, 'completed', "
            "'2026-10-13 10:00:00')"
        )
        conn.execute(
            "INSERT INTO merges (id, run_id, agent_id, status, files, created_at) "
            "VALUES ('m', 'r', 'a', 'applied', '[]', '2026-10-13 10:00:00')"
        )
    alembic.upgrade(cfg, "0037")
    with sqlite3.connect(db) as conn:
        # nothing is made up for what was there: no check, nothing offered for a commit
        assert conn.execute("SELECT check_command, git_commit FROM projects").fetchall() == [
            (None, 0)
        ]
        assert conn.execute("SELECT check_state, commit_state FROM merges").fetchall() == [
            (None, None)
        ]
        conn.execute("UPDATE projects SET check_command = 'pytest -q', git_commit = 1")
    alembic.downgrade(cfg, "0036")
    with sqlite3.connect(db) as conn:
        assert [row[1] for row in conn.execute("PRAGMA table_info(projects)")].count(
            "check_command"
        ) == 0
        assert "check_state" not in [row[1] for row in conn.execute("PRAGMA table_info(merges)")]
        assert conn.execute("SELECT id, status FROM merges").fetchall() == [("m", "applied")]


def test_a_kept_copy_is_not_told_to_press_run_which_its_card_has_not():
    # B-355's note is for a card that can run the check; a kept copy's cannot.
    from types import SimpleNamespace

    from app.agent import _check_is_over

    # (slice 3b: the card's Run the test is gone; its note on a card stored before still goes)
    note = "below Full auto it runs only when you say: press Run the test before you Take in"
    merge = SimpleNamespace(check={"command": "pytest", "state": "not_run", "note": note})
    _check_is_over(merge)
    assert merge.check == {"command": "pytest", "state": "not_run", "note": None}


def test_a_kept_copy_stored_before_take_in_was_its_word_loses_the_old_note_too():
    from types import SimpleNamespace

    from app.agent import _check_is_over
    from app.agent.merge import CHECK_PRESS_RUN_WAS

    assert CHECK_PRESS_RUN_WAS.endswith("before you Apply")
    merge = SimpleNamespace(
        check={"command": "pytest", "state": "not_run", "note": CHECK_PRESS_RUN_WAS}
    )
    _check_is_over(merge)
    assert merge.check == {"command": "pytest", "state": "not_run", "note": None}
