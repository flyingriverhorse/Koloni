"""0.2.0: a project added that is in no git repository is made one, with KOLONİ's first commit of
it (`git.first_commit`) - what it holds is what a branch's snapshot would take: no secret, no link,
nothing of `.koloni/`, no dependencies where there is no .gitignore. Never in a folder inside a
bigger repository, nor in a place KOLONİ does not open; a project of before gets the Project page's
button, nothing by itself. Every repository is made in the test's folder, with git settings of the
test's own (a hostile one: a hook, a signing key that cannot sign, another identity)."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import select

from app import git
from app.api import projects
from app.db.models import Project
from tests.test_chat_flow import text
from tests.test_take_in_scenarios import ORIGIN, needs_git

pytestmark = needs_git

HOOK = '#!/bin/sh\necho ran > "{marker}"\n'
# Every hook git runs on the way to a first commit - `git init`'s ref update too.
HOOKS = (
    "pre-commit",
    "prepare-commit-msg",
    "commit-msg",
    "post-commit",
    "post-index-change",
    "reference-transaction",
)


def run(folder: Path, *args: str) -> str:
    done = subprocess.run(["git", *args], cwd=folder, capture_output=True)
    assert done.returncode == 0, done.stderr
    return done.stdout.decode("utf-8").strip()


def made(folder: Path, files: dict[str, str]) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(content, encoding="utf-8")
    return folder


def hook(folder: Path, name: str, marker: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(HOOK.format(marker=marker.as_posix()), newline="\n")
    (folder / name).chmod(0o755)


@pytest.fixture
def hostile(tmp_path, monkeypatch):
    """Git settings of the test's own, as a user's could be: another name, signing on with a program
    that is not there, a hook in every repository (`core.hooksPath`) and in each new one
    (`init.templateDir`). HOME and XDG_CONFIG_HOME are the test's: no ignore file of the machine's."""
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    marks = tmp_path / "marks"
    marks.mkdir()
    for name in HOOKS:
        hook(tmp_path / "hooks", name, marks / f"global-{name}")
        hook(tmp_path / "template" / "hooks", name, marks / f"template-{name}")
    config = tmp_path / "gitconfig"
    config.write_text(
        "[user]\n\tname = The User\n\temail = user@example.com\n"
        f"[commit]\n\tgpgsign = true\n[gpg]\n\tprogram = {(tmp_path / 'no-gpg').as_posix()}\n"
        f"[core]\n\thooksPath = {(tmp_path / 'hooks').as_posix()}\n"
        f"[init]\n\ttemplateDir = {(tmp_path / 'template').as_posix()}\n\tdefaultBranch = main\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / ".config"))
    return {"config": config, "marks": marks, "no_hooks": tmp_path / "no-hooks"}


def sha(folder: Path) -> str:
    return run(folder, "rev-parse", "--short", "HEAD")


def tracked(folder: Path) -> list[str]:
    return sorted(run(folder, "ls-files").splitlines())


def first(folder: Path, hostile) -> str | None:
    return git.first_commit(folder, hostile["no_hooks"])


# --- what the first commit holds -----------------------------------------------------------


def test_a_plain_folder_becomes_a_repository_with_one_commit_of_its_files_by_koloni(
    tmp_path, hostile
):
    folder = made(tmp_path / "folder", {"a.txt": "a\n", "src/b.py": "b = 1\n", "c.md": "# c\n"})
    config = hostile["config"].read_bytes()

    said = first(folder, hostile)

    # No hook of the user's ran - neither the one every repository gets nor a template's - before the
    # test's own git commands below (`git status` writes the index: its hook would run).
    assert sorted(os.listdir(hostile["marks"])) == []
    assert run(folder, "rev-list", "--count", "HEAD") == "1"
    assert tracked(folder) == [".gitignore", "a.txt", "c.md", "src/b.py"]
    assert run(folder, "status", "--porcelain") == ""
    assert run(folder, "log", "-1", "--format=%an <%ae>|%cn <%ce>|%s|%G?") == (
        "KOLONİ <koloni@localhost>|KOLONİ <koloni@localhost>|KOLONİ: this folder's first commit|N"
    )
    assert said == (
        "KOLONİ made this folder a git repository and committed 4 files as its first commit "
        f"({sha(folder)}).{git.OWN_IGNORED}"
    )
    # (and their settings are as they were)
    assert not (folder / ".git" / "hooks" / "pre-commit").exists()  # (no template copied in)
    assert hostile["config"].read_bytes() == config
    assert "user." not in (folder / ".git" / "config").read_text(encoding="utf-8")


def test_a_gitignore_is_honoured_and_then_nothing_more_is_left_out_by_kind(tmp_path, hostile):
    folder = made(
        tmp_path / "folder",
        {".gitignore": "*.log\n", "a.log": "x\n", "keep.txt": "k\n", "node_modules/x.js": "x\n"},
    )

    said = first(folder, hostile)

    assert tracked(folder) == [".gitignore", "keep.txt", "node_modules/x.js"]
    assert run(folder, "status", "--porcelain") == ""
    assert said and "left untracked" not in said


def test_a_secret_is_left_untracked_and_said_and_a_file_holding_one_is_not_named(
    tmp_path, hostile, monkeypatch
):
    token = "kolonitestsecret-7d1f0a9c2b"
    monkeypatch.setenv("MY_SERVICE_TOKEN", token)
    folder = made(
        tmp_path / "folder",
        {
            "main.py": "print('hi')\n",
            ".env": "A=1\n",
            "keys/id_rsa": "-----\n",
            "credentials.json": "{}\n",
            "settings.py": f"KEY = '{token}'\n",
            "wide.txt": "",
        },
    )
    (folder / "wide.txt").write_bytes(token.encode("utf-16-le"))

    said = first(folder, hostile)

    assert tracked(folder) == [".gitignore", "main.py"]
    assert said is not None
    assert said.removesuffix(git.OWN_IGNORED).endswith(
        "; left untracked: .env, credentials.json, keys/id_rsa (a secret by its name; kept out in "
        ".git/info/exclude); 2 files holding a secret KOLONİ knows, or named with one: not named."
    ), said
    assert "settings.py" not in said and token not in said
    # A secret by its name is kept out by the repository's own exclude file; a file holding one stays
    # in sight, untracked - it is the user's code.
    exclude = (folder / ".git" / "info" / "exclude").read_text(encoding="utf-8")
    assert "/.env\n" in exclude and "/keys/id_rsa\n" in exclude and "settings.py" not in exclude
    assert sorted(run(folder, "status", "--porcelain").splitlines()) == [
        "?? settings.py",
        "?? wide.txt",
    ]
    # Never an object of theirs in the git folder either: the commit, its tree, .gitignore's
    # and main.py's.
    assert len(run(folder, "cat-file", "--batch-all-objects", "--batch-check").splitlines()) == 4


def test_a_secret_by_its_name_in_an_installed_folder_is_left_out_too(tmp_path, hostile):
    """A copy never takes node_modules or a venv, so its secret rules pass them by; a first commit
    takes them where a .gitignore does not leave them out - and a venv not named as one (`env/`)
    where there is none."""
    kept = made(
        tmp_path / "kept",
        {".gitignore": "*.log\n", "node_modules/.env": "A=1\n", "node_modules/pkg/i.js": "x\n"},
    )
    plain = made(
        tmp_path / "plain",
        {
            "main.py": "m\n",
            "env/Lib/site-packages/id_rsa": "k\n",
            "env/Lib/site-packages/a.py": "a\n",
        },
    )

    first(kept, hostile)
    first(plain, hostile)

    assert tracked(kept) == [".gitignore", "node_modules/pkg/i.js"]
    assert tracked(plain) == [".gitignore", "env/Lib/site-packages/a.py", "main.py"]


def test_kolonis_own_folder_is_left_untracked_and_said(tmp_path, hostile):
    folder = made(
        tmp_path / "folder",
        {"a.txt": "a\n", ".koloni/rules.md": "mine\n", ".koloni/tmp/scratch.txt": "s\n"},
    )

    said = first(folder, hostile)

    assert tracked(folder) == [".gitignore", "a.txt"]
    assert said and said.endswith(f"({sha(folder)}).{git.OWN_IGNORED}")
    assert run(folder, "status", "--porcelain") == ""
    exclude = (folder / ".git" / "info" / "exclude").read_text("utf-8").splitlines()
    assert "/.koloni/worktrees/" in exclude and "/.koloni/tries/" in exclude
    # (The line taken out, rules.md is git's to take: nothing else keeps it out.)
    assert "/.koloni" not in exclude
    (folder / ".gitignore").write_text("")
    run(folder, "add", "-A")
    assert ".koloni/rules.md" in tracked(folder)


@pytest.mark.parametrize(
    ("had", "then"),
    [
        (b"*.log\n", b"*.log\n.koloni/\n"),
        (b"*.log\r\nout/\r\n", b"*.log\r\nout/\r\n.koloni/\r\n"),
        (b"*.log", b"*.log\n.koloni/"),
        (b"*.log\r\nout/", b"*.log\r\nout/\r\n.koloni/"),
        (b"", b".koloni/\n"),
        (b"# not .koloni\n", b"# not .koloni\n.koloni/\n"),
        (b"*\n!*/\n!.gitignore\n!*.txt\n", b"*\n!*/\n!.gitignore\n!*.txt\n.koloni/\n"),
        # (the user's own word on it stands)
        (b".koloni/\n", b".koloni/\n"),
        (b"/.koloni\n", b"/.koloni\n"),
        (b".koloni/*\n!.koloni/rules.md\n", b".koloni/*\n!.koloni/rules.md\n"),
        (b"*.log\n!.koloni/\n", b"*.log\n!.koloni/\n"),
    ],
)
@pytest.mark.parametrize("there", [False, True])
def test_a_gitignore_gets_kolonis_folder_as_one_more_line(tmp_path, hostile, had, then, there):
    folder = made(tmp_path / "folder", {"a.txt": "a\n"})
    (folder / ".gitignore").write_bytes(had)
    if there:
        made(folder, {".koloni/rules.md": "mine\n"})

    said = first(folder, hostile)

    assert (folder / ".gitignore").read_bytes() == then
    assert tracked(folder) == [".gitignore", "a.txt"]
    shown = subprocess.run(["git", "show", "HEAD:.gitignore"], cwd=folder, capture_output=True)
    assert shown.stdout == then
    assert run(folder, "diff", "HEAD", "--name-only") == ""
    assert said and said.endswith(git.OWN_IGNORED) == (had != then), said


def test_a_gitignore_that_keeps_the_dependencies_in_still_does(tmp_path, hostile):
    """Whether there is a .gitignore is asked before KOLONİ's line is in it."""
    kept = made(tmp_path / "kept", {".gitignore": "", "node_modules/a.js": "x\n"})
    plain = made(tmp_path / "plain", {"node_modules/a.js": "x\n"})

    first(kept, hostile)
    first(plain, hostile)

    assert tracked(kept) == [".gitignore", "node_modules/a.js"]
    assert tracked(plain) == [".gitignore"]


@pytest.mark.parametrize("how", ["link", "dangling", "hard link", "folder", "token", "utf-16"])
def test_a_gitignore_koloni_cannot_add_to_is_left_as_it_is(tmp_path, hostile, how):
    folder = made(tmp_path / "folder", {"a.txt": "a\n", ".koloni/rules.md": "mine\n"})
    at, elsewhere = folder / ".gitignore", tmp_path / "elsewhere"
    elsewhere.write_bytes(b"*.log\n")
    if how in ("link", "dangling"):
        try:
            at.symlink_to(elsewhere if how == "link" else tmp_path / "nowhere")
        except OSError:
            pytest.skip("no right to make a link here")
    elif how == "hard link":
        os.link(elsewhere, at)
    elif how == "folder":
        at.mkdir()
    elif how == "token":
        at.write_bytes(b"# ghp_" + b"a1B2c3D4e5" * 4 + b"\n")
    else:
        at.write_bytes("*.log\n".encode("utf-16"))
    was = at.read_bytes() if how in ("token", "utf-16") else None

    try:
        said = first(folder, hostile)
    except git.Refused as exc:
        # (git itself opens no linked .gitignore where a file can be opened without following one)
        assert how in ("link", "dangling") and ".gitignore" in str(exc)
        assert at.is_symlink() and not (folder / ".git").exists()
        return

    assert said and git.OWN_IGNORED not in said and ".koloni/ (KOLONİ's own folder" in said, said
    assert elsewhere.read_bytes() == b"*.log\n" and not (tmp_path / "nowhere").exists()
    assert was is None or at.read_bytes() == was
    assert "a.txt" in tracked(folder) and ".koloni/rules.md" not in tracked(folder)


def test_a_gitignore_changed_since_it_was_read_is_left_to_the_user(tmp_path, hostile, monkeypatch):
    folder = made(tmp_path / "folder", {".gitignore": "*.log\n"})
    scanned = git._first_scanned

    def then_changed(*args, **more):
        found = scanned(*args, **more)
        (folder / ".gitignore").write_bytes(b"*.tmp\n")
        return found

    monkeypatch.setattr(git, "_first_scanned", then_changed)

    first(folder, hostile)

    assert (folder / ".gitignore").read_bytes() == b"*.tmp\n"
    assert run(folder, "show", "HEAD:.gitignore") == "*.log"


@pytest.mark.parametrize("had", [None, b"*.log\r\n"])
def test_a_commit_that_fails_leaves_the_gitignore_as_it_was(tmp_path, hostile, monkeypatch, had):
    """(Left there, a second try took the folder for one with a .gitignore: node_modules went in.)"""
    folder = made(tmp_path / "folder", {"a.txt": "a\n", "node_modules/a.js": "x\n"})
    if had is not None:
        (folder / ".gitignore").write_bytes(had)
    with monkeypatch.context() as patched, pytest.raises(git.Refused):
        patched.setattr(git, "KOLONI_ID", dict.fromkeys(git.KOLONI_ID, ""))  # (no name: refused)
        first(folder, hostile)

    at = folder / ".gitignore"
    assert (at.read_bytes() if at.exists() else None) == had

    (folder / ".git").rename(tmp_path / "failed")
    first(folder, hostile)

    assert ("node_modules/a.js" in tracked(folder)) == (had is not None)
    assert at.read_bytes() == (had or b"") + (b".koloni/\r\n" if had else b".koloni/\n")
    assert run(folder, "status", "--porcelain") == ""


def test_a_folder_refused_gets_no_gitignore(tmp_path, hostile, monkeypatch):
    folder = made(tmp_path / "folder", {"a.txt": "a\n"})
    monkeypatch.setattr(git, "_first_owned", lambda project: False)

    with pytest.raises(git.Refused):
        first(folder, hostile)

    assert sorted(os.listdir(folder)) == ["a.txt"]


def test_dependencies_and_build_output_with_no_gitignore_go_to_the_exclude_file_only(
    tmp_path, hostile
):
    folder = made(
        tmp_path / "folder",
        {
            "main.py": "print('hi')\n",
            "node_modules/pkg/index.js": "x\n",
            "web/node_modules/y.js": "y\n",
            "dist/out.js": "o\n",
            "src/__pycache__/m.pyc": "c\n",
        },
    )

    said = first(folder, hostile)

    assert tracked(folder) == [".gitignore", "main.py"]
    assert run(folder, "status", "--porcelain") == ""
    assert (folder / ".gitignore").read_bytes() == b".koloni/\n"
    exclude = (folder / ".git" / "info" / "exclude").read_text(encoding="utf-8")
    assert "node_modules/\n" in exclude and "dist/\n" in exclude
    assert said and said.removesuffix(git.OWN_IGNORED).endswith(
        "; left untracked: dist/, node_modules/, src/__pycache__/ and 1 more (dependencies or build "
        "output; kept out in .git/info/exclude)."
    ), said


def test_a_file_over_the_bound_is_left_untracked(tmp_path, hostile, monkeypatch):
    monkeypatch.setattr(git, "FIRST_MOST", 10)
    folder = made(tmp_path / "folder", {"small.txt": "s\n", "big.bin": "x" * 11})

    said = first(folder, hostile)

    assert tracked(folder) == [".gitignore", "small.txt"]
    assert said and "big.bin (over 50 MB; kept out in .git/info/exclude)" in said
    assert run(folder, "status", "--porcelain") == ""


def test_a_link_is_left_untracked(tmp_path, hostile):
    folder = made(tmp_path / "folder", {"a.txt": "a\n"})
    outside = made(tmp_path / "outside", {"secret.txt": "s\n"})
    try:
        (folder / "out").symlink_to(outside, target_is_directory=True)
    except OSError:
        if sys.platform != "win32":
            raise
        import _winapi  # (a junction, which Git for Windows walks as a folder: no rights needed)

        _winapi.CreateJunction(str(outside), str(folder / "out"))

    said = first(folder, hostile)

    assert tracked(folder) == [".gitignore", "a.txt"]
    assert said and "out (a link, or in one" in said
    assert not (outside / ".git").exists()


def test_an_empty_folder_gets_a_first_commit_of_its_gitignore_alone(tmp_path, hostile):
    folder = made(tmp_path / "folder", {})

    said = first(folder, hostile)

    assert tracked(folder) == [".gitignore"]
    assert run(folder, "rev-list", "--count", "HEAD") == "1"
    assert said == (
        "KOLONİ made this folder a git repository and committed 1 file as its first commit "
        f"({sha(folder)}).{git.OWN_IGNORED}"
    )


@pytest.mark.parametrize("staged", [False, True])
def test_a_repository_with_no_commit_is_left_exactly_as_it_is(tmp_path, hostile, staged):
    """A `.git` that is there is the user's, whatever its index holds - nothing, or work staged: a
    file staged then deleted, a staged version unlike the file, an ignored file added with -f, a
    mode set in the index. KOLONİ makes no commit there, and touches neither its index nor HEAD."""
    folder = made(
        tmp_path / "folder",
        {".gitignore": "*.log\n", "gone.txt": "only staged\n", "diff.txt": "v1\n", "x.log": "f\n"},
    )
    (folder / "run.sh").write_text("echo\n")
    run(folder, "init", "-q")
    if staged:
        run(folder, "add", "gone.txt", "diff.txt", "run.sh")
        run(folder, "add", "-f", "x.log")
        run(folder, "update-index", "--chmod=+x", "run.sh")
        (folder / "gone.txt").unlink()
        (folder / "diff.txt").write_text("v2 on disk\n")
    index = (folder / ".git" / "index").read_bytes() if staged else None
    git_files = sorted(os.listdir(folder / ".git"))

    with pytest.raises(git.Refused, match="has no commit yet: make its first commit yourself"):
        first(folder, hostile)
    with pytest.raises(git.Refused, match="has no commit yet"):
        git.first_wanted(folder)

    assert sorted(os.listdir(folder / ".git")) == git_files
    assert ((folder / ".git" / "index").read_bytes() if staged else None) == index
    assert subprocess.run(["git", "rev-parse", "-q", "--verify", "HEAD"], cwd=folder).returncode


def test_an_orphan_branch_of_a_repository_with_history_is_no_first_commit(tmp_path, hostile):
    folder = made(tmp_path / "folder", {"a.txt": "a\n"})
    run(folder, "init", "-q")
    run(folder, "add", "-A")
    run(folder, "-c", "commit.gpgsign=false", "commit", "-qm", "mine", "--no-verify")
    run(folder, "checkout", "-q", "--orphan", "fresh")

    assert git.first_wanted(folder) is False
    assert first(folder, hostile) is None
    assert run(folder, "diff", "--cached", "--name-only") == "a.txt"  # (staged as it was)


def test_a_folder_inside_a_bigger_repository_is_left_as_it_is(tmp_path, hostile):
    outer = made(tmp_path / "outer", {"top.txt": "t\n"})
    run(outer, "init", "-q")
    run(outer, "add", "-A")
    run(outer, "-c", "commit.gpgsign=false", "commit", "-qm", "outer", "--no-verify")
    inner = made(outer / "inner", {"a.txt": "a\n"})

    assert git.first_wanted(inner) is False
    assert first(inner, hostile) is None
    assert not (inner / ".git").exists()
    assert run(outer, "rev-list", "--count", "HEAD") == "1"


def test_a_place_koloni_never_opens_is_never_made_a_repository(tmp_path, hostile):
    for place in (Path(tmp_path.anchor), Path.home()):
        with pytest.raises(git.Refused, match="KOLONİ does not work there"):
            first(place, hostile)
    assert not (Path.home() / ".git").exists()


def test_after_it_an_agent_can_be_put_on_a_branch(tmp_path, hostile):
    folder = made(tmp_path / "folder", {"a.txt": "a\n"})

    first(folder, hostile)

    # (What `_no_branch_here` reads: a repository's top folder, on a branch, with a commit.)
    seen = git.look(folder)
    assert seen and seen["branch"] == "main" and seen["head"]
    assert git._on_a_branch(folder)[2] == "main"


# --- the project is added; the page's button for one of before ---------------------------------


def added(make_client, folder: Path):
    client, _model = make_client([text("done", 1, 1)])
    client.headers["Origin"] = ORIGIN
    answer = client.post("/api/projects", json={"root_path": str(folder)})
    assert answer.status_code == 201, answer.text
    return client, answer.json()


def test_adding_a_folder_makes_it_a_repository_and_the_answer_says_so(
    make_client, tmp_path, hostile
):
    folder = made(tmp_path / "folder", {"a.txt": "a\n", ".env": "A=1\n"})

    client, project = added(make_client, folder)

    assert project["git_start"] == (
        "KOLONİ made this folder a git repository and committed 2 files as its first commit "
        f"({sha(folder)}); left untracked: .env (a secret by its name; kept out in "
        f".git/info/exclude).{git.OWN_IGNORED}"
    )
    assert client.get(f"/api/projects/{project['id']}").json()["git_start"] == project["git_start"]
    offered = client.get(f"/api/projects/{project['id']}/git-start").json()
    assert offered == {"offered": False, "why_not": None}


def test_adding_a_repository_with_commits_changes_nothing_in_it(make_client, tmp_path, hostile):
    folder = made(tmp_path / "folder", {"a.txt": "a\n"})
    run(folder, "init", "-q")
    run(folder, "add", "-A")
    run(folder, "-c", "commit.gpgsign=false", "commit", "-qm", "mine", "--no-verify")
    head = run(folder, "rev-parse", "HEAD")
    (folder / "a.txt").write_text("changed\n")
    run(folder, "add", "a.txt")
    git_files = sorted(os.listdir(folder / ".git"))

    _client, project = added(make_client, folder)

    assert project["git_start"] is None
    assert run(folder, "rev-parse", "HEAD") == head
    assert run(folder, "diff", "--cached", "--name-only") == "a.txt"
    assert sorted(os.listdir(folder / ".git")) == git_files  # (no exclude file written)


def test_a_project_of_before_is_left_at_the_start_and_made_one_by_the_button(
    make_client, tmp_path, hostile, monkeypatch
):
    folder = made(tmp_path / "folder", {"a.txt": "a\n"})
    monkeypatch.setattr(projects, "FIRST_ON_ADD", False)  # (added before 0.2.0)
    _client, project = added(make_client, folder)
    monkeypatch.setattr(projects, "FIRST_ON_ADD", True)
    assert project["git_start"] is None

    client, _model = make_client([text("done", 1, 1)])  # (KOLONİ started again)
    client.headers["Origin"] = ORIGIN

    assert not (folder / ".git").exists()
    at = f"/api/projects/{project['id']}/git-start"
    assert client.get(at).json() == {"offered": True, "why_not": None}
    answer = client.post(at)
    assert answer.status_code == 200, answer.text
    assert answer.json()["git_start"].startswith(
        "KOLONİ made this folder a git repository and committed 2 files"
    )
    assert tracked(folder) == [".gitignore", "a.txt"]
    assert client.get(at).json() == {"offered": False, "why_not": None}
    # (Only from the app's own page.)
    assert client.post(at, headers={"Origin": "http://evil.example"}).status_code == 403


def standin_git(folder: Path) -> None:
    """A git that fails: on Windows a batch file, which KOLONİ never runs as git (found as none);
    elsewhere a script that exits 1."""
    folder.mkdir()
    if sys.platform == "win32":
        (folder / "git.cmd").write_text("@exit /b 1\r\n")
    else:
        (folder / "git").write_text("#!/bin/sh\nexit 1\n")
        (folder / "git").chmod(0o755)


def test_git_failing_adds_the_project_as_before_and_says_why(
    make_client, tmp_path, hostile, monkeypatch
):
    folder = made(tmp_path / "folder", {"a.txt": "a\n"})
    client, _model = make_client([text("done", 1, 1)])
    client.headers["Origin"] = ORIGIN
    standin_git(tmp_path / "standin")
    monkeypatch.setenv("PATH", str(tmp_path / "standin"))

    answer = client.post("/api/projects", json={"root_path": str(folder)})

    assert answer.status_code == 201, answer.text
    why = git.NOT_FOUND if sys.platform == "win32" else "git init failed"
    assert answer.json()["git_start"].startswith(
        f"KOLONİ made no first commit in this folder: {why}"
    )
    assert not (folder / ".git").exists()


def test_a_commit_that_fails_leaves_its_git_folder_and_says_it_is_the_users_now(
    make_client, tmp_path, hostile, monkeypatch
):
    folder = made(tmp_path / "folder", {"a.txt": "a\n"})
    monkeypatch.setattr(git, "KOLONI_ID", dict.fromkeys(git.KOLONI_ID, ""))  # (no name: refused)

    client, project = added(make_client, folder)

    assert project["git_start"].startswith(
        "KOLONİ made no first commit in this folder: git commit failed"
    )
    assert not project["git_start"].endswith(projects.TRY_AGAIN)  # (true: the button cannot)
    assert (folder / ".git").is_dir()  # (never deleted)
    offered = client.get(f"/api/projects/{project['id']}/git-start").json()
    assert offered == {"offered": False, "why_not": git.FIRST_NO_COMMIT}


def test_a_refusal_is_kept_on_one_line_and_cut(make_client, tmp_path, hostile, monkeypatch):
    def refused(*_args):
        raise git.Refused("git said\r\nthis\x07 " + "x" * 900)

    monkeypatch.setattr(git, "first_commit", refused)
    folder = made(tmp_path / "folder", {"a.txt": "a\n"})

    _client, project = added(make_client, folder)

    said = project["git_start"]
    assert said.startswith("KOLONİ made no first commit in this folder: git said this ")
    assert said.isprintable() and len(said) < 700


def test_the_button_refuses_a_place_koloni_never_opens(make_client, tmp_path, hostile):
    """A project of before whose folder is one KOLONİ no longer opens (its home folder): no git."""
    client, _model = make_client([text("done", 1, 1)])
    client.headers["Origin"] = ORIGIN
    home = Path.home()
    home.mkdir(parents=True, exist_ok=True)
    with client.app.state.session_factory() as session:
        session.add(Project(name="home", root_path=str(home)))
        session.commit()
        pid = session.scalar(select(Project.id).where(Project.name == "home"))

    assert client.get(f"/api/projects/{pid}/git-start").json()["offered"] is False
    said = client.post(f"/api/projects/{pid}/git-start").json()["git_start"]

    assert said.startswith("KOLONİ made no first commit in this folder: KOLONİ does not work")
    assert not said.endswith(projects.TRY_AGAIN)
    assert not (home / ".git").exists()


# --- the review's cases (12 Dec): what goes in, what is made before it is refused ----------------

PEM = "-----BEGIN OPENSSH PRIVATE KEY-----\nb3BlbnNzaC1rZXktdjEAAAAA\n-----END OPENSSH PRIVATE KEY-----\n"
SHAPED = "ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8"


def test_a_file_shaped_like_a_key_or_a_token_is_left_untracked_and_named(tmp_path, hostile):
    """Names the rules do not know: what their content looks like leaves them out (a private key's
    first line, a token's shape). Data is data: a dump, a compose file and a password list go in."""
    folder = made(
        tmp_path / "folder",
        {
            "main.py": "print(1)\n",
            "deploy_key": PEM,
            "id_rsa_work": PEM,
            "id_rsa.bak": PEM,
            "config.py": f"GITHUB = '{SHAPED}'\n",
            "firebase-adminsdk-abc.json": '{"private_key": "-----BEGIN PRIVATE KEY-----\\nMIIE\\n"}\n',
            "passwords.txt": "bank: hunter2\n",
            "dump.sql": "INSERT INTO users VALUES ('pw');\n",
            "docker-compose.yml": "x: postgres://app:app@db/app\n",
        },
    )

    said = first(folder, hostile)

    assert tracked(folder) == [
        ".gitignore",
        *("docker-compose.yml", "dump.sql", "main.py", "passwords.txt"),
    ]
    assert (
        said
        and (
            "config.py, deploy_key, firebase-adminsdk-abc.json and 2 more (looks like a key or a token)"
        )
        in said
    ), said
    assert sorted(run(folder, "status", "--porcelain").splitlines())[0] == "?? config.py"


def test_what_is_committed_is_the_bytes_that_were_read(tmp_path, hostile, monkeypatch):
    """A file replaced after the scan - by bytes of the same size, its time put back - is in the
    commit as it was read; the disk's new bytes are not, and show as a change."""
    folder = made(tmp_path / "folder", {"a.txt": "a-1\n", "b.txt": "b\n"})
    scanned = git._first_scanned

    def then_replaced(*args, **more):
        found = scanned(*args, **more)
        was = os.stat(folder / "a.txt")
        (folder / "a.txt").write_text("a-2\n")
        os.utime(folder / "a.txt", ns=(was.st_atime_ns, was.st_mtime_ns))
        return found

    monkeypatch.setattr(git, "_first_scanned", then_replaced)

    said = first(folder, hostile)

    assert said and said.startswith(
        "KOLONİ made this folder a git repository and committed 3 files"
    )
    assert run(folder, "show", "HEAD:a.txt") == "a-1"
    assert run(folder, "show", "HEAD:b.txt") == "b"
    assert "a-2" not in run(folder, "cat-file", "--batch-all-objects", "--batch-check")


def test_too_big_a_folder_is_refused_before_any_git_folder_is_made(tmp_path, hostile, monkeypatch):
    from app.workspace import copies

    monkeypatch.setattr(copies, "MAX_FILES", 2)
    folder = made(tmp_path / "folder", {"a.txt": "a\n", "b.txt": "b\n", "c.txt": "c\n"})

    with pytest.raises(git.Refused, match="too big for KOLONİ to commit"):
        first(folder, hostile)

    assert not (folder / ".git").exists()
    assert git.first_wanted(folder / "a" if (folder / "a").exists() else folder) is True


def test_another_users_folder_is_refused_before_any_git_folder_is_made(
    tmp_path, hostile, monkeypatch
):
    """A folder the user KOLONİ runs as does not own gets no `git init` - whatever git's
    safe.directory says: it is not read. Asked by git's own switch for it here."""
    assert git._first_owned(tmp_path)  # (the test's own folder)
    monkeypatch.setenv("GIT_TEST_ASSUME_DIFFERENT_OWNER", "1")
    folder = made(tmp_path / "folder", {"a.txt": "a\n"})

    with pytest.raises(git.Refused, match="belongs to another user"):
        first(folder, hostile)
    assert not (folder / ".git").exists()

    with hostile["config"].open("a", encoding="utf-8") as config:
        config.write("[safe]\n\tdirectory = *\n")
    with pytest.raises(git.Refused, match="belongs to another user"):
        first(folder, hostile)
    assert not (folder / ".git").exists()


def linked(link: Path, target: Path) -> None:
    try:
        link.symlink_to(target, target_is_directory=True)
    except OSError:
        if sys.platform != "win32":
            raise
        import _winapi

        _winapi.CreateJunction(str(target), str(link))


def test_a_folder_that_now_leads_elsewhere_is_refused(make_client, tmp_path, hostile):
    """A project of before whose folder was made a link (or a junction) to the home folder: the
    button looks at where it leads now, as adding it would."""
    client, _model = make_client([text("done", 1, 1)])
    client.headers["Origin"] = ORIGIN
    Path.home().mkdir(parents=True, exist_ok=True)
    (Path.home() / "a.txt").write_text("a\n")
    linked(tmp_path / "proj-link", Path.home())
    with client.app.state.session_factory() as session:
        session.add(Project(name="was", root_path=str(tmp_path / "proj-link")))
        session.commit()
        pid = session.scalar(select(Project.id).where(Project.name == "was"))

    said = client.post(f"/api/projects/{pid}/git-start").json()["git_start"]

    assert "leads elsewhere" in said
    assert not (Path.home() / ".git").exists()


def test_one_first_commit_at_a_time_and_the_second_click_keeps_the_first_ones_word(
    make_client, tmp_path, hostile, monkeypatch
):
    folder = made(tmp_path / "folder", {"a.txt": "a\n"})
    monkeypatch.setattr(projects, "FIRST_ON_ADD", False)
    client, project = added(make_client, folder)
    key = os.path.normcase(os.path.realpath(folder))
    busy = git._FIRST_LOCKS.setdefault(key, __import__("threading").Lock())
    busy.acquire()  # (another click's, under way)
    try:
        answer = client.post(f"/api/projects/{project['id']}/git-start")
    finally:
        busy.release()

    assert answer.status_code == 409
    assert git.FIRST_BUSY in answer.text
    assert client.get(f"/api/projects/{project['id']}").json()["git_start"] is None
    assert not (folder / ".git").exists()


def test_the_button_waits_only_for_a_running_turn(make_client, tmp_path, hostile, monkeypatch):
    from app.db.models import Conversation, Run

    folder = made(tmp_path / "folder", {"a.txt": "a\n"})
    monkeypatch.setattr(projects, "FIRST_ON_ADD", False)
    client, project = added(make_client, folder)
    with client.app.state.session_factory() as session:
        talk = Conversation(project_id=project["id"], title="t")
        session.add(talk)
        session.flush()
        turn = Run(conversation_id=talk.id, status="running")
        session.add(turn)
        session.commit()
        turn_id = turn.id
    at = f"/api/projects/{project['id']}/git-start"

    assert client.post(at).status_code == 409
    with client.app.state.session_factory() as session:
        session.get_one(Run, turn_id).status = "completed"
        session.commit()
    assert client.post(at).status_code == 200
    assert tracked(folder) == [".gitignore", "a.txt"]


def test_a_name_with_a_known_secret_is_counted_never_named(tmp_path, hostile, monkeypatch):
    token = "kolonitestsecret-5e2a7c9d"
    monkeypatch.setenv("MY_SERVICE_TOKEN", token)
    folder = made(tmp_path / "folder", {"a.txt": "a\n", f"notes-{token}.pem": "x\n"})

    said = first(folder, hostile)

    assert said and token not in said
    held = "1 file holding a secret KOLONİ knows, or named with one: not named."
    assert said.endswith(held + git.OWN_IGNORED)
    assert token not in (folder / ".git" / "info" / "exclude").read_text("utf-8")
    assert run(folder, "status", "--porcelain") == f"?? notes-{token}.pem"


@pytest.mark.skipif(sys.platform == "win32", reason="a Windows name holds no line break")
def test_a_name_with_a_line_break_writes_no_line_to_the_exclude_file(tmp_path, hostile):
    folder = made(tmp_path / "folder", {"a.txt": "a\n", "x\nsrc.pem": "k\n"})

    said = first(folder, hostile)

    assert said and "x src.pem (a secret by its name" in said and said.isprintable()
    assert "src" not in (folder / ".git" / "info" / "exclude").read_text("utf-8")
    assert tracked(folder) == [".gitignore", "a.txt"]
    assert run(folder, "status", "--porcelain") == '?? "x\\nsrc.pem"'


@pytest.mark.parametrize("name", ["x\nsrc.pem", "a/x\nsrc.pem", "x\r\nsrc.pem", "x\n.env"])
def test_a_name_with_a_line_break_is_a_secret_by_its_name_on_every_platform(tmp_path, name):
    # (the case above where a name can hold a line break; its name is weighed here everywhere -
    # a regex's `.` took none, and `x\nsrc.pem` was committed on Linux and macOS)
    assert git._first_left(tmp_path, name, {}) == (git.LEFT_SECRET, name)


def test_a_git_folder_git_cannot_read_is_said(tmp_path, hostile):
    folder = made(tmp_path / "folder", {"a.txt": "a\n"})
    (folder / ".git").mkdir()

    with pytest.raises(git.Refused, match="not a repository git can read here"):
        git.first_wanted(folder)
