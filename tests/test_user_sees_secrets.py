"""A file named like a secret (`.env`, a key) is the user's own: the Workspace lists, finds and
opens it, and What changed and Source control show its changes, at the project and on a branch.
KOLONİ's own secrets, git's folder, links and hard links stay hidden there - and what a model is
given holds none of it, as before."""

import json
import os
from pathlib import Path

import pytest

from app import git
from app.api import attachments
from app.memory import code_map, knowledge
from app.workspace import Workspace, WorkspaceError, koloni, project_files, project_map, views
from tests.test_git_view import (
    repo,  # noqa: F401  (a fixture)
    run,
)
from tests.test_project_files import _short
from tests.test_take_in_scenarios import needs_git

MADE_UP = "TOKEN=s3cr3t-value\n"
REF = "refs/heads/feature"
# Hidden from the user's page too: KOLONİ's own (another install's), `.koloni/`'s and git's.
OWN = [
    "copy/koloni.db",
    "copy/page/koloni.key",
    "copy/cli-homes/auth.json",
    "copy/page/agy-home/x/auth.json",
    "copy/page/server-homes/y/.env",
    ".koloni/browser/Login Data",
    ".koloni/worktrees/a/b/tree/.env",
    ".koloni/.env",
]


def put(root: Path, *names: str, holding: str = MADE_UP) -> None:
    for name in names:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(holding, encoding="utf-8")


@pytest.fixture
def ask(client, repo):  # noqa: F811
    """GET of the project's routes."""
    pid = client.post("/api/projects", json={"root_path": str(repo)}).json()["id"]
    return lambda what, **params: client.get(f"/api/projects/{pid}/{what}", params=params)


def names(answer) -> dict[str, bool]:
    return {one["name"]: one["secret"] for one in answer.json()}


# --- the user's page ---------------------------------------------------------------------------


@needs_git
def test_the_workspace_lists_finds_opens_and_shows_what_changed_in_it(ask, repo):  # noqa: F811
    put(repo, ".env", "keys/server.pem", ".ssh/config")
    listed = names(ask("files"))
    assert (listed[".env"], listed[".ssh"], listed["keys"]) == (True, True, False)
    assert names(ask("files", path="keys")) == {"server.pem": True}
    assert names(ask("files", path=".ssh")) == {"config": True}
    assert ask("files/find", name="SERVER").json()["paths"] == ["keys/server.pem"]
    read = ask("file", path=".env")
    assert read.json()["text"] == MADE_UP and read.headers["cache-control"] == "no-store"
    changes = {one["path"]: one["status"] for one in ask("changes").json()}
    assert changes == {".env": "?", ".ssh/config": "?", "keys/server.pem": "?"}
    diff = ask("changes/diff", path=".env")
    assert diff.json()["diff"].splitlines()[-1] == "+TOKEN=s3cr3t-value"
    assert diff.headers["cache-control"] == "no-store"
    assert ask("file-history", path=".env").status_code == 200


@needs_git
def test_source_control_shows_each_side_of_it_deleted_and_renamed_too(ask, repo):  # noqa: F811
    put(repo, ".env")
    put(repo, "plain.txt", holding="PLAIN=one\n")
    run(repo, "add", "-f", ".env", "plain.txt")
    staged = ask("changes/diff", path=".env", side="staged").json()["diff"]
    assert "+TOKEN=s3cr3t-value" in staged
    run(repo, "commit", "-q", "-m", "both")
    # (from a secret's name, and to one)
    run(repo, "mv", ".env", "settings.txt")
    run(repo, "mv", "plain.txt", "prod.env")
    seen = {one["path"]: (one["from"], one["secret"]) for one in git.state(repo)["staged"]}
    # (marked by either name, so Tick all leaves both out)
    assert seen == {"settings.txt": (".env", True), "prod.env": ("plain.txt", True)}
    # (and the name it had is told, for lines of it asked about)
    assert ask("changes").json() == [
        {"path": "prod.env", "status": "R", "was": "plain.txt"},
        {"path": "settings.txt", "status": "R", "was": ".env"},
    ]
    for path, line in (("settings.txt", "+TOKEN=s3cr3t-value"), ("prod.env", "+PLAIN=one")):
        assert line in ask("changes/diff", path=path, side="staged").json()["diff"], path
    assert "-TOKEN=s3cr3t-value" in ask("changes/diff", path=".env").json()["diff"]


@needs_git
def test_a_branch_and_a_commit_show_it_too(ask, repo):  # noqa: F811
    run(repo, "switch", "-q", "-c", "feature")
    put(repo, ".env", "keys/server.pem")
    run(repo, "add", "-f", "-A")
    run(repo, "commit", "-q", "-m", "keys")
    commit = run(repo, "rev-parse", "HEAD")
    run(repo, "switch", "-q", "main")
    assert names(ask("files", ref=REF))[".env"] is True
    assert names(ask("files", ref=REF, path="keys")) == {"server.pem": True}
    assert ask("file", ref=REF, path=".env").json()["text"] == MADE_UP
    for ref in (REF, commit):
        assert {one["path"] for one in ask("changes", ref=ref).json()} == {
            ".env",
            "keys/server.pem",
        }
        said = ask("changes/diff", ref=ref, path=".env").json()["diff"]
        assert "+TOKEN=s3cr3t-value" in said


@needs_git
def test_kolonis_own_and_gits_stay_hidden(ask, repo):  # noqa: F811
    put(repo, *OWN)
    run(repo, "remote", "add", "origin", "https://user:s3cr3t-value@example.com/x.git")
    run(repo, "switch", "-q", "-c", "feature")
    run(repo, "add", "-f", "-A")
    run(repo, "commit", "-q", "-m", "own")
    run(repo, "switch", "-q", "main")
    put(repo, *OWN)  # (untracked again: the switch took them)
    for path in (*OWN, ".git/config", ".GIT/config"):
        for what in ("file", "changes/diff", "file-history"):
            answer = ask(what, path=path)
            assert answer.status_code == 404 and "s3cr3t" not in answer.text, (what, path)
        for what in ("file", "changes/diff"):
            answer = ask(what, path=path, ref=REF)
            assert answer.status_code == 404 and "s3cr3t" not in answer.text, (what, path)
    assert "config" not in names(ask("files", path=".git"))
    for ref in ({}, {"ref": REF}):
        assert names(ask("files", path="copy", **ref)) == {"page": False}
        for folder, holds in (("", {"agy-home", "server-homes"}), ("/agy-home/x", set())):
            assert set(names(ask("files", path=f"copy/page{folder}", **ref))) == holds
        assert ask("changes", **ref).json() == []
    assert ask("files/find", name="koloni.").json()["paths"] == []


def refused_by_its_short_name(root, *paths):
    for path in paths:
        for read in (project_files.text_of, project_files.listing):
            with pytest.raises(views.Refused):
                read(str(root), path, True)
        with pytest.raises(views.Refused):
            project_files.diff_of(str(root), path)


def test_a_secret_by_a_short_name_is_not_shown_unmarked(tmp_path, monkeypatch):
    # (the disk's own short names made up: `ENV~1` really is `.env`)
    really = {
        "ENV~1": ".env",
        "SSH~1": ".ssh",
        "DOCKER~1": ".docker",
        "LONGNA~1.TXT": "long name.txt",
    }
    put(tmp_path, "ENV~1", "SSH~1/notes.txt", "DOCKER~1/config.json", "LONGNA~1.TXT", ".ssh/a.txt")
    resolve = Path.resolve

    def resolved(path, strict=False):
        real = resolve(path, strict)
        return Path(*(really.get(part, part) for part in real.parts))

    monkeypatch.setattr(Path, "resolve", resolved)
    refused_by_its_short_name(tmp_path, "ENV~1", "SSH~1", "SSH~1/notes.txt", "DOCKER~1/config.json")
    for shown in ("LONGNA~1.TXT", ".ssh/a.txt"):
        assert project_files.text_of(str(tmp_path), shown, True)["text"] == MADE_UP


def test_a_secret_by_the_disks_own_short_name_is_not_shown_unmarked(tmp_path):
    put(tmp_path, ".env", ".ssh/config")
    env, ssh = _short(tmp_path / ".env"), _short(tmp_path / ".ssh")
    if not env or not ssh:
        pytest.skip("this volume makes no 8.3 short names")
    refused_by_its_short_name(tmp_path, env, ssh, f"{ssh}/config")


def test_the_env_of_kolonis_own_checkout_stays_hidden(tmp_path, monkeypatch):
    put(tmp_path, ".env", "app/.env")
    monkeypatch.setattr(project_files, "REPO_ROOT", tmp_path)
    assert [one["name"] for one in project_files.listing(str(tmp_path), "", True)] == ["app"]
    with pytest.raises(views.Refused):
        project_files.text_of(str(tmp_path), ".env", True)


@needs_git
def test_a_hard_link_to_a_key_stays_hidden_whatever_its_name(ask, repo, tmp_path):  # noqa: F811
    put(tmp_path, "id_rsa")
    os.link(tmp_path / "id_rsa", repo / ".env")
    for what in ("file", "changes/diff"):
        answer = ask(what, path=".env")
        assert answer.status_code == 404 and "s3cr3t" not in answer.text


# --- lines of it asked about: the user's act, masked as a file they attach ----------------------


@pytest.fixture
def quoted(client):
    own = {"Origin": client.app.state.settings.allowed_origins[0]}

    def ask(text, path=".env", part=False, **more):
        body = {"path": path, "text": text, "part": part, **more}
        answer = client.post("/api/quote", json=body, headers=own)
        assert answer.status_code == 200, answer.text
        return answer.json()["text"]

    return ask


@pytest.mark.parametrize(
    ("line", "said"),
    [
        ("DB_PASS=hunter2", "DB_PASS=***"),
        ("PASSWORD=correct horse battery", "PASSWORD=***"),
        ("export API_KEY='a=b'", "export API_KEY=***"),
        ("  password: short", "  password: ***"),
        ('region = "eu"', "region = ***"),
        ("", ""),
        ("# OLD_PASS=hunter2", "***"),
        ("machine example.com login me password hunter2", "***"),
        ("postgres://user:hunter2@db/x", "***"),
        ("db.host:5432:shop:user:hunter2", "***"),
        ('"private_key_id": "0123456789abcdef"', "***"),
        ("sk_live_51Habcdef", "***"),
        # (the end of a key's base64, which looks like a name with no value)
        ("wJalrXUtnFEMIabc=", "***"),
        ("wJalrXUtnFEMIab==", "***"),
    ],
)
def test_a_line_quoted_from_it_says_its_name_and_never_its_value(quoted, line, said):
    assert quoted(line) == said
    assert quoted(f"A=1\r\n{line}\nB=2") == f"A=***\n{said}\nB=***"
    # (picked inside a line: what stands before a `=` there may be the value's)
    assert quoted(line, part=True) == ("***" if line else "")


def test_a_commit_quote_must_account_for_every_line_by_file():
    def given(files):
        body = attachments.QuoteIn(path=None, part=False, text=text, files=files)
        return attachments.quoted(body)["text"]

    plain = {"path": "shop.js", "text": "a=1\nb=2"}
    secret = {"path": ".env", "text": "KEY=abc"}
    text = "a=1\nb=2\nKEY=abc"
    assert given([plain, secret]) == "a=1\nb=2\nKEY=***"
    renamed = {**secret, "path": "shop.txt", "was": "secrets.txt"}
    assert given([plain, renamed]) == "a=1\nb=2\n***"
    for files in (
        [plain],
        [secret, plain],
        [plain, {"text": secret["text"]}],
        [plain, {"path": "x"}],
        [plain, {**secret, "path": " "}],
        [plain, {**secret, "text": "KEY=other"}],
    ):
        assert given(files) == "a=***\nb=***\nKEY=***"


def test_whose_lines_are_quoted_so(quoted):
    line = "API_KEY=abcdef1234567890"
    for more in (
        {"path": "keys/.env.local"},
        {"path": None},  # (of several files of a commit)
        {"path": "settings.txt", "was": ".env"},
    ):
        assert quoted(line, **more) == "API_KEY=***", more
    for more in ({"path": "src/a.py"}, {"path": "b.txt", "was": "a.txt"}):
        assert quoted(line, **more) == line, more
    # (a short name of a secret's is no path of the user's page: `refused_by_its_short_name`)
    assert quoted(line, path="notes~2.md") == line
    # (free notes: `hunter2 = my wifi`)
    for more in ({"path": "secrets.txt"}, {"path": "a.txt", "was": "secrets.txt"}):
        assert quoted(f"{line}\n\n# a", **more) == "***\n\n***", more
    big = "x" * 400_000  # (no size is refused: the page quotes the first lines)
    assert quoted(big, path="src/a.py") == big


# --- what a model is given: nothing of it, as before --------------------------------------------


def test_what_is_read_for_a_model_lists_and_reads_none_of_it(project_dir):
    put(project_dir, ".env", ".ssh/notes.md", "credentials.py", "docs/api_keys.md")
    root = str(project_dir)
    assert "secret" not in json.dumps([one["name"] for one in project_files.listing(root, "")])
    assert {one["name"] for one in project_files.listing(root, "")} == {"docs", "hello.py"}
    for path in (".env", ".ssh/notes.md", "credentials.py", "docs/api_keys.md"):
        for read in (
            lambda path: project_files.text_of(root, path),
            lambda path: project_files.bytes_of(root, path, 1000),
            lambda path: project_files.raw(root, path),
            lambda path: views.read_file(Workspace(project_dir), path),
            lambda path: project_files._where(project_dir.resolve(), path),
        ):
            with pytest.raises(views.Refused):
                read(path)
        assert koloni._text(root, path)[0] is None
    # The code map, a folder's knowledge, the project's documents.
    assert code_map._walk(root)[0] == ["hello.py"]
    assert knowledge._walk(root, ".", 100) == ["hello.py"]
    assert "api_keys" not in project_map.documents(root)
    with pytest.raises(WorkspaceError):
        views.check_shown(Workspace(project_dir), "docs/api_keys.md")


@needs_git
def test_a_branchs_diffs_for_its_card_and_reviewer_leave_it_out(repo):  # noqa: F811
    run(repo, "switch", "-q", "-c", "feature")
    put(repo, ".env", "plain.txt")
    run(repo, "add", "-f", "-A")
    run(repo, "commit", "-q", "-m", "work")
    run(repo, "switch", "-q", "main")
    assert set(git.branch_diffs(repo, "feature", [".env", "plain.txt"])) == {"plain.txt"}
