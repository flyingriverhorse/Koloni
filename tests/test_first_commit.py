"""0.1.14: a project added that is in no git repository is made one, with KOLONİ's first commit of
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
    for name in ("pre-commit", "commit-msg", "post-commit"):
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

    assert run(folder, "rev-list", "--count", "HEAD") == "1"
    assert tracked(folder) == ["a.txt", "c.md", "src/b.py"]
    assert run(folder, "status", "--porcelain") == ""
    assert run(folder, "log", "-1", "--format=%an <%ae>|%cn <%ce>|%s|%G?") == (
        "KOLONİ <koloni@localhost>|KOLONİ <koloni@localhost>|KOLONİ: this folder's first commit|N"
    )
    assert said == (
        "KOLONİ made this folder a git repository and committed 3 files as its first commit "
        f"({sha(folder)})."
    )
    # No hook of the user's ran - neither the one every repository gets nor the template's copied in
    # - and their settings are as they were.
    assert sorted(os.listdir(hostile["marks"])) == []
    assert (folder / ".git" / "hooks" / "pre-commit").exists()  # (the template's: copied, not run)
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

    assert tracked(folder) == ["main.py"]
    assert said is not None
    assert said.endswith(
        "; left untracked: .env, credentials.json, keys/id_rsa (a secret by its name; kept out in "
        ".git/info/exclude); 2 files holding a secret KOLONİ knows, not named."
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
    # Never an object of theirs in the git folder either: the commit, its tree and main.py's.
    assert len(run(folder, "cat-file", "--batch-all-objects", "--batch-check").splitlines()) == 3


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
    assert tracked(plain) == ["env/Lib/site-packages/a.py", "main.py"]


def test_kolonis_own_folder_is_left_untracked_and_said(tmp_path, hostile):
    folder = made(
        tmp_path / "folder",
        {"a.txt": "a\n", ".koloni/rules.md": "mine\n", ".koloni/tmp/scratch.txt": "s\n"},
    )

    said = first(folder, hostile)

    assert tracked(folder) == ["a.txt"]
    assert said and ".koloni/ (KOLONİ's own folder" in said
    assert "/.koloni/worktrees/" in (folder / ".git" / "info" / "exclude").read_text("utf-8")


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

    assert tracked(folder) == ["main.py"]
    assert run(folder, "status", "--porcelain") == ""
    assert not (folder / ".gitignore").exists()
    exclude = (folder / ".git" / "info" / "exclude").read_text(encoding="utf-8")
    assert "node_modules/\n" in exclude and "dist/\n" in exclude
    assert said and said.endswith(
        "; left untracked: dist/, node_modules/, src/__pycache__/ and 1 more (dependencies or build "
        "output; kept out in .git/info/exclude)."
    ), said


def test_a_file_over_the_bound_is_left_untracked(tmp_path, hostile, monkeypatch):
    monkeypatch.setattr(git, "FIRST_MOST", 10)
    folder = made(tmp_path / "folder", {"small.txt": "s\n", "big.bin": "x" * 11})

    said = first(folder, hostile)

    assert tracked(folder) == ["small.txt"]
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

    assert tracked(folder) == ["a.txt"]
    assert said and "out (a link, or in one" in said
    assert not (outside / ".git").exists()


def test_an_empty_folder_gets_an_empty_first_commit(tmp_path, hostile):
    folder = made(tmp_path / "folder", {})

    said = first(folder, hostile)

    assert tracked(folder) == []
    assert run(folder, "rev-list", "--count", "HEAD") == "1"
    assert said == (
        "KOLONİ made this folder a git repository and committed 0 files as its first commit "
        f"({sha(folder)})."
    )


def test_a_repository_with_no_commit_gets_one_and_what_was_staged_is_weighed_again(
    tmp_path, hostile
):
    folder = made(tmp_path / "folder", {"a.txt": "a\n", ".env": "A=1\n"})
    run(folder, "init", "-q")
    run(folder, "add", "-A")  # (a .env staged by the user)

    said = first(folder, hostile)

    assert tracked(folder) == ["a.txt"]
    assert said and said.startswith("KOLONİ committed 1 file as this repository's first commit")
    assert run(folder, "status", "--porcelain") == ""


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
        "KOLONİ made this folder a git repository and committed 1 file as its first commit "
        f"({sha(folder)}); left untracked: .env (a secret by its name; kept out in "
        ".git/info/exclude)."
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
    monkeypatch.setattr(projects, "FIRST_ON_ADD", False)  # (added before 0.1.14)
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
        "KOLONİ made this folder a git repository and committed 1 file"
    )
    assert tracked(folder) == ["a.txt"]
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
        f"KOLONİ did not make this folder a git repository: {why}"
    )
    assert not (folder / ".git").exists()


def test_a_commit_that_fails_leaves_its_git_folder_for_the_button_to_finish(
    make_client, tmp_path, hostile, monkeypatch
):
    folder = made(tmp_path / "folder", {"a.txt": "a\n"})
    own = git.KOLONI_ID
    monkeypatch.setattr(
        git, "KOLONI_ID", dict.fromkeys(own, "")
    )  # (git refuses a commit by no name)

    client, project = added(make_client, folder)

    assert project["git_start"].startswith(
        "KOLONİ did not make this folder a git repository: git commit failed"
    )
    assert (folder / ".git").is_dir()  # (never deleted)
    monkeypatch.setattr(git, "KOLONI_ID", own)
    answer = client.post(f"/api/projects/{project['id']}/git-start")
    assert answer.json()["git_start"].startswith("KOLONİ committed 1 file as this repository's")
    assert tracked(folder) == ["a.txt"]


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

    assert said.startswith("KOLONİ did not make this folder a git repository: KOLONİ does not work")
    assert not (home / ".git").exists()
