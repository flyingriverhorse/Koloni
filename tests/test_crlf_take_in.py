"""T1: a branch in a repository git checks out with CRLF (`core.autocrlf=true`, git's Windows
default) where the project's files are LF: git stores the two alike (`copies._stored_alike`), so
the project's file is not "changed on both sides". A chat's agent on its branch: its card's Merge
brings in the line it changed, never the whole file's line ends - a file of CRLF lines arrives
byte for byte - and a real change of the project's meanwhile is still in the way.
(`core.autocrlf` is read on every platform: a checkout with it true writes CRLF on Linux too.)"""

import subprocess
from types import SimpleNamespace

import pytest

from app import git
from app.agent import take_in_gates
from app.workspace import copies
from tests.test_branch_snapshot import needs_merge_base
from tests.test_chat_flow import text
from tests.test_copy_scenarios import seen
from tests.test_dal_takim import repo  # noqa: F401  (a fixture)
from tests.test_git_view import run as git_run
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import CHECK, LINES, ORIGIN, card, edit, needs_git, start

pytestmark = needs_git


@pytest.fixture(autouse=True)
def take_in_on(monkeypatch):
    monkeypatch.setattr(take_in_gates, "ON", True)


LF = LINES.encode()
CRLF = LINES.replace("\n", "\r\n").encode()


def merged(make_client, wait_run, repo, autocrlf, held, meanwhile=None):
    """notes.txt committed as `held`, git's `core.autocrlf` as given; a chat's Coder on its branch
    `koloni/fix` changes its line two, and the user presses the card's Merge - after `meanwhile`
    (what they do before it; then Discard, as the card still waits): (the Merge's answer, what
    notes.txt holds as the turn is over). Its branch waits on its card: no take_in here."""
    (repo / "notes.txt").write_bytes(held)
    (repo / "lines.txt").write_bytes(LF)  # (as `start` writes them: nothing of yours uncommitted)
    (repo / "check.py").write_bytes(CHECK.encode())
    git_run(repo, "add", "-A")
    git_run(repo, "commit", "-qm", "notes")
    git_run(repo, "config", "core.autocrlf", autocrlf)
    assert git_run(repo, "status", "--porcelain") == ""
    lead = [
        step(call("spawn_agent", {"role": "Coder", "task": "fix two", "on_branch": "fix"}, "s")),
        text("done"),
    ]
    coder = [step(edit("two", "TWO-agent", path="notes.txt")), text("A done")]
    client, _pid, cid, run_id = start(
        make_client, repo, coder, lead=lead, permission_mode="auto_edit"
    )
    merge = card(client, cid, "kept")  # (its branch waits for a take_in, or the user's Merge)
    if meanwhile is not None:
        meanwhile(repo)
    went = client.post(f"/api/merges/{merge['id']}/approve")
    (shown,) = client.get(f"/api/conversations/{cid}").json()["merges"]  # (as its Merge left it)
    if meanwhile is not None:
        assert client.post(f"/api/merges/{merge['id']}/reject").status_code == 200
    else:
        assert went.status_code == 200, went.text
    wait_run(client, cid, run_id)
    return went, (repo / "notes.txt").read_bytes(), shown


@pytest.mark.parametrize(
    ("autocrlf", "held"),
    [("true", LF), ("false", LF), ("false", CRLF)],
    ids=["autocrlf_true_lf", "autocrlf_false_lf", "autocrlf_false_crlf"],
)
def test_line_ends_alone_are_no_change_of_the_projects_and_merge_keeps_them(
    make_client, wait_run, repo, autocrlf, held
):
    went, after, _shown = merged(make_client, wait_run, repo, autocrlf, held)
    merge = went.json()
    assert merge["status"] == "applied" and merge["branch"]["dirty"] == [], merge
    # (one line changed: never the whole file's line ends, in the card or in git's commit)
    assert (merge["files"][0]["additions"], merge["files"][0]["deletions"]) == (1, 1), merge
    stored = subprocess.run(["git", "show", "HEAD:notes.txt"], cwd=repo, capture_output=True)
    assert stored.stdout == held.replace(b"two", b"TWO-agent")
    if autocrlf == "false":  # (byte for byte: a file of CRLF lines keeps them)
        assert after == held.replace(b"two", b"TWO-agent")
    # (with autocrlf on, git's merge writes the file as git checks it out - CRLF - as a `git merge`
    # of yours would: as git keeps it, nothing of it is changed)
    assert git_run(repo, "status", "--porcelain") == ""


def test_a_real_change_of_the_projects_is_still_in_the_way(make_client, wait_run, repo):
    mine = LF.replace(b"five", b"five-mine")
    went, after, shown = merged(
        make_client, wait_run, repo, "true", LF, lambda repo: (repo / "notes.txt").write_bytes(mine)
    )
    # (its Merge is refused while yours is in the way, says so, and the card shows it)
    assert went.status_code == 409 and "(notes.txt)" in went.json()["detail"], went.text
    assert shown["status"] == "kept" and shown["branch"]["dirty"] == ["notes.txt"], shown
    assert after == mine  # (nothing merged over yours)


def kept(make_client, wait_run, repo, autocrlf, meanwhile=None):
    """hello.txt committed with LF lines, git's `core.autocrlf` as given; an agent's branch copy
    (`koloni/x`, its worktree as git checks it out) whose hello.txt it changed, kept over a crash -
    its card has no branch and goes in file by file, `_apply` - and the user's Take in of it, after
    `meanwhile` (what they do first): (the client, the chat, the card after it)."""
    from app.agent import recover_copies
    from app.db.models import Agent

    (repo / "hello.txt").write_bytes(b"one\ntwo\n")
    git_run(repo, "add", "hello.txt")
    git_run(repo, "commit", "-qm", "hello")
    git_run(repo, "config", "core.autocrlf", autocrlf)
    client, _model = make_client([text("hi")])
    client.headers["Origin"] = ORIGIN
    pid = client.post("/api/projects", json={"root_path": str(repo)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    run_id = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}).json()
    (lead,) = wait_run(client, cid, run_id["run"]["id"])["agents"]
    root = client.app.state.settings.runtime_root
    copy = copies.make_branch(repo, root, lead["id"], "x")
    with client.app.state.session_factory() as session:
        session.get_one(Agent, lead["id"]).copy = {
            "state": "own",
            "tree": str(copy.root),
            "on_branch": copy.branch,
            "start": list(copy.start),
            "snapshot": copy.snapshot_sha,
        }
        session.commit()
    there = copy.root / "hello.txt"  # (CRLF where autocrlf is on: KOLONİ's edit keeps them)
    there.write_bytes(there.read_bytes().replace(b"two", b"TWO-agent"))
    recover_copies(client.app.state.session_factory, root)
    (card,) = client.get(f"/api/conversations/{cid}").json()["merges"]
    assert card["status"] == "kept" and card["branch"] is None, card
    if meanwhile is not None:
        meanwhile(repo)
    client.post(f"/api/merges/{card['id']}/approve", json={"shown": seen(card)})
    (card,) = client.get(f"/api/conversations/{cid}").json()["merges"]
    return client, cid, card


@needs_merge_base
@pytest.mark.parametrize("autocrlf", ["true", "false"])
def test_line_ends_alone_are_no_change_of_the_projects_and_take_in_keeps_them(
    make_client, wait_run, repo, autocrlf
):
    _client, _cid, card = kept(make_client, wait_run, repo, autocrlf)
    assert [(f["path"], f["state"]) for f in card["files"]] == [("hello.txt", "applied")], card
    assert (repo / "hello.txt").read_bytes() == b"one\nTWO-agent\n"  # (LF, as the project's was)


@needs_merge_base
def test_a_real_change_of_the_projects_is_still_a_conflict(make_client, wait_run, repo):
    mine = b"one\ntwo\nmine\n"
    _client, _cid, card = kept(
        make_client, wait_run, repo, "true", lambda repo: (repo / "hello.txt").write_bytes(mine)
    )
    assert (repo / "hello.txt").read_bytes() == mine  # (shown again: nothing taken)
    assert {f["path"]: f["state"] for f in card["files"]} == {"hello.txt": "conflict"}, card


@pytest.mark.parametrize(
    ("autocrlf", "project", "agents", "taken"),
    [
        ("false", "a\r\nb\r\n", "a\nb\nc\n", "a\nb\nc\n"),  # (git records the change: kept)
        ("true", "a\nb\n", "a\r\nb\r\nc\r\n", "a\nb\nc\n"),  # (git stores the two alike)
    ],
    ids=["autocrlf_false_kept", "autocrlf_true_turned"],
)
def test_line_ends_are_turned_only_where_git_stores_them_alike(
    tmp_path, autocrlf, project, agents, taken
):
    # (L-1: an agent's own change of a file's line ends, which git records, is never undone -
    # a CRLF file it rewrote as LF, with core.autocrlf=false; KOLONİ's write tool keeps a file's
    # line ends, so only a command of the agent's makes one)
    repo = tmp_path / "r"
    repo.mkdir()
    git_run(repo, "init", "-q")
    git_run(repo, "config", "core.autocrlf", autocrlf)
    copy = SimpleNamespace(branch="koloni/x", project=repo, names={})
    assert copies.Copy.ends_kept(copy, "f.txt", project, agents, []) == (project, taken)


def test_where_git_says_nothing_the_texts_are_not_alike(tmp_path, monkeypatch):
    # (the review: git timed out or did not start - `Refused` reached Take in's look)
    repo = tmp_path / "r"
    repo.mkdir()
    git_run(repo, "init", "-q")

    def refused(*_args, **_kwargs):
        raise git.Refused("git did not answer")

    monkeypatch.setattr(git, "_fed", refused)
    assert copies._stored_alike(repo, "f.txt", b"a\n", b"a\r\n") is False
