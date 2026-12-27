"""K-degisenler: the Workspace's Changes tab - what git says is changed in the project, each
file with one letter, and one file's diff against HEAD; null where the project shows no git.
Every repository here is made by the test, in its own folder."""

import os
import subprocess

import pytest

from app import git
from tests.test_git_view import run
from tests.test_take_in_scenarios import needs_git, repository

pytestmark = needs_git


@pytest.fixture
def repo(project_dir, monkeypatch):
    # (Nothing of the user's own git settings - a signing key, a hook - in these commits.)
    empty = project_dir.parent / "gitconfig"
    empty.write_text("")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    (project_dir / "src").mkdir()
    (project_dir / "src" / "keep.txt").write_text("keep\n")
    (project_dir / "gone.txt").write_text("gone\n")
    (project_dir / "rm.txt").write_text("rm\n")
    (project_dir / "pic.png").write_bytes(b"\x89PNG\x00\x01")
    repository(project_dir)
    return project_dir


def _project(client, folder):
    return client.post("/api/projects", json={"root_path": str(folder)}).json()["id"]


def test_the_changed_files_are_listed_by_path_with_gits_letter(client, repo):
    assert git.changes(repo) == []
    (repo / "hello.py").write_text("print('bye')\n")
    (repo / "added.txt").write_text("added\n")
    run(repo, "add", "added.txt")
    (repo / "gone.txt").unlink()
    (repo / "new.txt").write_text("new\n")
    run(repo, "mv", "src/keep.txt", "src/kept.txt")
    (repo / "pic.png").write_bytes(b"\x89PNG\x00\x02")
    (repo / ".env").write_text("TOKEN=s3cr3t-value\n")  # (a secret: the tree hides it too)
    listed = client.get(f"/api/projects/{_project(client, repo)}/changes").json()
    assert listed == [
        {"path": "added.txt", "status": "A"},
        {"path": "gone.txt", "status": "D"},
        {"path": "hello.py", "status": "M"},
        {"path": "new.txt", "status": "?"},
        {"path": "pic.png", "status": "M"},
        {"path": "src/kept.txt", "status": "R"},
    ]


def test_a_folder_with_no_git_lists_null(client, project_dir):
    assert client.get(f"/api/projects/{_project(client, project_dir)}/changes").json() is None


def test_one_files_diff_against_head_whole_an_untracked_one_all_added(client, repo):
    (repo / "hello.py").write_text("print('bye')\n")
    (repo / "new.txt").write_text("new\n")
    (repo / "gone.txt").unlink()
    run(repo, "rm", "-q", "rm.txt")  # (staged: in neither the index nor the working tree)
    (repo / "pic.png").write_bytes(b"\x89PNG\x00\x02")
    pid = _project(client, repo)
    diff = lambda path: client.get(f"/api/projects/{pid}/changes/diff", params={"path": path})  # noqa: E731
    assert diff("hello.py").json()["diff"].splitlines()[-2:] == ["-print('hi')", "+print('bye')"]
    assert diff("new.txt").json()["diff"].splitlines()[-2:] == ["@@ -0,0 +1 @@", "+new"]
    assert diff("gone.txt").json()["diff"].splitlines()[-1] == "-gone"
    assert diff("rm.txt").json()["diff"].splitlines()[-1] == "-rm"
    # (one not changed: git has no textual difference to show)
    assert diff("src/keep.txt").json() == {"diff": ""}
    assert (diff("pic.png").status_code, diff("pic.png").json()["detail"]) == (
        415,
        "not text: there is no diff to show",
    )
    assert diff("src").status_code == 404
    assert diff("not-there.txt").status_code == 404


def test_a_path_out_of_the_project_or_a_secret_is_refused_as_the_file_endpoints_do(
    client,
    repo,
    tmp_path,
):
    (repo / ".env").write_text("TOKEN=s3cr3t-value\n")
    # (A hard link to a key, added to git: its other name is never read through the diff.)
    key = tmp_path / "id_rsa"
    key.write_text("s3cr3t-key\n")
    os.link(key, repo / "notes.txt")
    run(repo, "add", "notes.txt")
    pid = _project(client, repo)
    for path, status in (
        ("../gitconfig", 400),
        ("C:/Windows/win.ini", 400),
        (".env", 404),
        ("notes.txt", 404),
    ):
        answer = client.get(f"/api/projects/{pid}/changes/diff", params={"path": path})
        assert answer.status_code == status, path
        assert "s3cr3t" not in answer.text
    # No git: there is no diff of a file against HEAD.
    plain = tmp_path / "plain"
    plain.mkdir()
    (plain / "hello.py").write_text("print('hi')\n")
    assert (
        client.get(
            f"/api/projects/{_project(client, plain)}/changes/diff", params={"path": "hello.py"}
        ).status_code
        == 404
    )


def test_a_branch_is_read_without_switching_to_it_and_no_secret_of_it_is_shown(client, repo):
    # K-dallar: Look in the git map - the Workspace on another branch, read from git only.
    run(repo, "switch", "-q", "-c", "feature")
    (repo / "src" / "keep.txt").write_text("keep\nmore\n")
    (repo / "added.txt").write_text("added\n")
    (repo / ".env").write_text("TOKEN=s3cr3t-value\n")
    run(repo, "add", "-A")
    run(repo, "commit", "-q", "-m", "feature")
    run(repo, "switch", "-q", "main")
    base, ref = f"/api/projects/{_project(client, repo)}", "refs/heads/feature"

    def get(what, **params):
        return client.get(f"{base}/{what}", params={"ref": ref, **params})

    assert [(one["name"], one["kind"]) for one in get("files").json()] == [
        ("src", "dir"),
        ("added.txt", "file"),
        ("gone.txt", "file"),
        ("hello.py", "file"),
        ("pic.png", "file"),
        ("rm.txt", "file"),
    ]
    assert get("files", path="src").json()[0]["name"] == "keep.txt"
    assert get("file", path="src/keep.txt").json()["text"] == "keep\nmore\n"
    assert get("file", path="pic.png").json()["binary"] is True
    assert get("changes").json() == [
        {"path": "added.txt", "status": "A"},
        {"path": "src/keep.txt", "status": "M"},
    ]
    assert "+more" in get("changes/diff", path="src/keep.txt").json()["diff"]
    for what in ("file", "changes/diff"):
        answer = get(what, path=".env")
        assert answer.status_code == 404 and "s3cr3t" not in answer.text
    assert get("file", path="../gitconfig").status_code == 400
    assert get("file", path="nothing.txt").status_code == 404
    # Only a branch git lists, by its full name: never a word handed to git as it is.
    for wrong in ("feature", "--output=x", "HEAD", "refs/heads/feature:src"):
        assert (
            client.get(f"{base}/file", params={"ref": wrong, "path": "added.txt"}).status_code
            == 404
        ), wrong
    # Nothing was checked out, nothing written.
    assert git.where(repo)["branch"] == "main" and not (repo / "added.txt").exists()
    assert git.changes(repo) == []


def test_a_folder_named_to_a_diff_brings_none_of_its_files_a_secret_least(client, repo):
    # (git takes the path for a pathspec: a folder - gone from disk too - is no one file)
    (repo / "cfg").mkdir()
    (repo / "cfg" / "id_rsa").write_text("s3cr3t-key\n")
    (repo / "src" / ".env").write_text("SECRET=s3cr3t\n")
    run(repo, "add", "-f", "cfg", "src/.env")
    run(repo, "commit", "-q", "-m", "secrets")
    run(repo, "switch", "-q", "-c", "other")
    (repo / "cfg" / "id_rsa").write_text("s3cr3t-key2\n")
    (repo / "src" / ".env").write_text("SECRET=s3cr3t2\n")
    (repo / "src" / "keep.txt").write_text("other\n")
    blob = run(repo, "hash-object", "-w", "--stdin")  # (a link, as git keeps one: no disk link)
    run(repo, "update-index", "--add", "--cacheinfo", f"120000,{blob},src/link")
    run(repo, "commit", "-q", "-am", "other")
    run(repo, "switch", "-q", "main")
    base = f"/api/projects/{_project(client, repo)}"
    ref = {"ref": "refs/heads/other"}
    assert client.get(f"{base}/changes", params=ref).json() == [
        {"path": "src/keep.txt", "status": "M"}
    ]
    for path in ("src", "cfg", "src/link", ""):
        answer = client.get(f"{base}/changes/diff", params={**ref, "path": path})
        assert answer.status_code in (400, 404) and "s3cr3t" not in answer.text, path
    # The project's own: a tracked folder deleted from disk.
    for gone in ("src/.env", "src/keep.txt", "cfg/id_rsa"):
        (repo / gone).unlink()
    (repo / "src").rmdir()
    (repo / "cfg").rmdir()
    for path in ("src", "cfg"):
        answer = client.get(f"{base}/changes/diff", params={"path": path})
        assert answer.status_code == 404 and "s3cr3t" not in answer.text, path
    assert (
        "-keep"
        in client.get(f"{base}/changes/diff", params={"path": "src/keep.txt"}).json()["diff"]
    )


def test_a_commit_shows_what_it_changed_a_merge_what_it_brought(client, repo):
    first = run(repo, "rev-parse", "HEAD").strip()
    run(repo, "switch", "-q", "-c", "feature")
    (repo / "src" / "keep.txt").write_text("keep\nmore\n")
    (repo / "gone.txt").unlink()
    (repo / ".env").write_text("TOKEN=s3cr3t-value\n")
    run(repo, "add", "-f", "-A")
    run(repo, "commit", "-q", "-m", "more")
    second = run(repo, "rev-parse", "HEAD").strip()
    run(repo, "switch", "-q", "main")
    (repo / "main.txt").write_text("main\n")
    run(repo, "add", "main.txt")
    run(repo, "commit", "-q", "-m", "on main")
    run(repo, "merge", "-q", "--no-ff", "-m", "merge", "feature")
    merge = run(repo, "rev-parse", "HEAD").strip()
    (repo / "hello.py").write_text("not committed\n")
    base = f"/api/projects/{_project(client, repo)}"

    def get(what, ref, **params):
        return client.get(f"{base}/{what}", params={"ref": ref, **params})

    brought = [{"path": "gone.txt", "status": "D"}, {"path": "src/keep.txt", "status": "M"}]
    assert get("changes", second).json() == brought == get("changes", merge).json()
    for commit in (second, merge):
        diff = get("changes/diff", commit, path="src/keep.txt").json()["diff"]
        assert "+more" in diff and " keep" in diff
        secret = get("changes/diff", commit, path=".env")
        assert secret.status_code == 404 and "s3cr3t" not in secret.text
    # The first one: all of it is new.
    assert {one["status"] for one in get("changes", first).json()} == {"A"}
    assert "+keep" in get("changes/diff", first, path="src/keep.txt").json()["diff"]
    assert get("changes/diff", first, path="pic.png").status_code == 415
    # Only a commit's whole id (an annotated tag's is its commit's): never a word handed to git as it is,
    # no tree, none not there.
    tree = run(repo, "rev-parse", f"{first}^{{tree}}").strip()
    for wrong in (
        first[:7],
        f"{first}^",
        f"{first} ",
        first.upper() + "\n",
        tree,
        "0" * 40,
        "--all",
    ):
        for what in ("changes", "changes/diff"):
            assert get(what, wrong, path="gone.txt").status_code == 404, (what, wrong)


@pytest.mark.parametrize("to_file", [True, False])
def test_a_file_in_a_folders_place_brings_none_of_the_folders_lines(client, repo, to_file):
    # (git takes the one name for a pathspec: the folder's files come with it, a secret least)
    def as_folder():
        (repo / "a").mkdir()
        (repo / "a" / ".env").write_text("TOKEN=s3cr3t\n")

    def as_file():
        (repo / "a").write_text("a file\n")

    (as_folder if to_file else as_file)()
    run(repo, "add", "-f", "-A")
    run(repo, "commit", "-q", "-m", "one")
    run(repo, "switch", "-q", "-c", "other")
    run(repo, "rm", "-r", "-q", "a")
    (as_file if to_file else as_folder)()
    run(repo, "add", "-f", "-A")
    run(repo, "commit", "-q", "-m", "two")
    sha = run(repo, "rev-parse", "HEAD").strip()
    run(repo, "switch", "-q", "main")
    base = f"/api/projects/{_project(client, repo)}"
    for ref in (sha, "refs/heads/other"):
        answer = client.get(f"{base}/changes/diff", params={"ref": ref, "path": "a"})
        assert answer.status_code == 404 and "s3cr3t" not in answer.text, ref
        assert "folder of the same name" in answer.json()["detail"], ref


def test_a_small_change_in_a_large_file_is_shown_by_its_parts(client, repo, monkeypatch):
    lines = [f"line {n} of a file over the limit\n" for n in range(12_000)]
    (repo / "big.txt").write_text("".join(lines))
    run(repo, "add", "big.txt")
    run(repo, "commit", "-q", "-m", "big")
    run(repo, "switch", "-q", "-c", "other")
    lines[100], lines[9_000] = "first change\n", "second change\n"
    (repo / "big.txt").write_text("".join(lines))
    base = f"/api/projects/{_project(client, repo)}/changes/diff"
    asked = []
    said = git._said
    monkeypatch.setattr(git, "_said", lambda *a, **k: asked.append(a) or said(*a, **k))

    def shown(**at):
        answer = client.get(base, params={"path": "big.txt", **at})
        assert answer.status_code == 200, (at, answer.text)
        heads = [one for one in answer.json()["diff"].splitlines() if one.startswith("@@")]
        assert [one.split(" @@")[0] for one in heads] == ["@@ -98,7 +98,7", "@@ -8998,7 +8998,7"]
        assert "+second change" in answer.json()["diff"]

    shown()
    shown(side="worktree")
    run(repo, "add", "big.txt")
    shown(side="staged")
    run(repo, "commit", "-q", "-m", "small change")
    sha = run(repo, "rev-parse", "HEAD").strip()
    run(repo, "switch", "-q", "main")
    shown(ref=sha)
    shown(ref="refs/heads/other")
    # Under the limit: whole, and asked for once.
    (repo / "hello.py").write_text("print('bye')\n")
    asked.clear()
    assert client.get(base, params={"path": "hello.py"}).status_code == 200
    assert len([a for a in asked if "diff" in a]) == 1
    # All of it changed: too large by its parts too. So is a new one git does not have.
    (repo / "big.txt").write_text("".join(f"other {one}" for one in lines))
    (repo / "new.txt").write_text("".join(lines))
    for path in ("big.txt", "new.txt"):
        answer = client.get(base, params={"path": path})
        assert (answer.status_code, answer.json()["detail"]) == (
            413,
            "too large to show: over 256 KB",
        )


def test_a_name_that_is_no_plain_text_is_refused_in_words_not_an_empty_diff(client, repo):
    blob = run(repo, "rev-parse", "HEAD:hello.py").strip()
    stream = (
        "commit refs/heads/odd\ncommitter a <a@a> 1 +0000\ndata 3\nodd\nfrom refs/heads/main\n"
        f'M 100644 {blob} "by\\377te.txt"\n\n'
    )
    subprocess.run(
        ["git", "fast-import", "--quiet"], cwd=repo, input=stream.encode(), check=True, timeout=60
    )
    base, ref = f"/api/projects/{_project(client, repo)}", {"ref": "refs/heads/odd"}
    (one,) = client.get(f"{base}/changes", params=ref).json()
    answer = client.get(f"{base}/changes/diff", params={**ref, "path": one["path"]})
    assert answer.status_code == 404 and "cannot be read" in answer.json()["detail"]


def test_the_last_commit_of_a_shallow_copy_is_not_taken_for_the_first(client, repo, tmp_path):
    (repo / "hello.py").write_text("print('bye')\n")
    run(repo, "commit", "-q", "-am", "second")
    shallow = tmp_path / "shallow"
    run(repo, "clone", "-q", "--depth", "1", repo.as_uri(), str(shallow))
    sha = run(shallow, "rev-parse", "HEAD").strip()
    answer = client.get(f"/api/projects/{_project(client, shallow)}/changes", params={"ref": sha})
    assert answer.status_code == 404, answer.text
    assert "not in this copy of the project" in answer.json()["detail"]


def test_only_kolonis_own_in_koloni_is_no_change_listed(repo):
    # (0.2.2: agents write in `.koloni/` as anywhere, and `git add -A` takes it: all else shows.
    # KOLONİ's own is left out by its place, no .gitignore there yet)
    for name in ("browser/profile-a/Cookies", "copies/c/a.py", "tools/run.sh", "rules.md"):
        (repo / ".koloni" / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / ".koloni" / name).write_text("x")
    assert [one["path"] for one in git.changes(repo)] == [
        ".koloni/rules.md",
        ".koloni/tools/run.sh",
    ]


def test_a_tracked_recipe_deleted_since_0_2_1_shows_and_stages(repo):
    # (0.2.1 reads no recipe file: a project's own is the user's to delete and commit so.)
    (repo / ".koloni" / "recipes").mkdir(parents=True)
    (repo / ".koloni" / "recipes" / "fix.json").write_text("{}")
    run(repo, "add", ".koloni/recipes/fix.json")
    run(repo, "commit", "-q", "-m", "a recipe")
    (repo / ".koloni" / "recipes" / "fix.json").unlink()
    assert git.changes(repo) == [{"path": ".koloni/recipes/fix.json", "status": "D"}]
    assert git.stage(repo, [".koloni/recipes/fix.json"]) == []
    assert "D  .koloni/recipes/fix.json" in run(repo, "status", "--porcelain")


def test_kolonis_own_files_are_listed_whatever_their_case(repo):
    # (review: on Windows `.koloni/Rules.md` is the rules file)
    (repo / ".koloni").mkdir()
    (repo / ".koloni" / "Rules.md").write_text("Answer briefly.\n")
    assert [one["path"] for one in git.changes(repo)] == [".koloni/Rules.md"]
