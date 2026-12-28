"""Source Control's routes (0.1.11, `app.api.git`): the state the bar reads, stage and unstage, a
discard kept on record before the file is touched and brought back once, the user's own commit and
its undo, the identity - from the app's own page only, never while it would go under an agent's
work. The engine's own cases are `test_git_control`. Every repository is made by the test."""

import os
import sqlite3
import subprocess

import pytest
from alembic import command
from sqlalchemy import select

from app import git
from app.db.git_models import GitDiscard
from app.db.models import Agent, FileChange, Run
from tests.test_chat_flow import text
from tests.test_git_view import run
from tests.test_migration_0002 import _config
from tests.test_take_in_scenarios import ORIGIN, needs_git, repository

pytestmark = needs_git


@pytest.fixture
def repo(project_dir, monkeypatch):
    # (Nothing of the user's own git settings - a signing key, a hook - in these commits.)
    empty = project_dir.parent / "gitconfig"
    empty.write_text("")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    (project_dir / "a.txt").write_bytes(b"a\n")
    repository(project_dir)
    return project_dir


@pytest.fixture
def page(make_client, repo):
    """The app's own page on the project: (client, the project's git address)."""
    client, _model = make_client([text("done", 1, 1)])
    client.headers["Origin"] = ORIGIN
    pid = client.post("/api/projects", json={"root_path": str(repo)}).json()["id"]
    return client, f"/api/projects/{pid}/git"


def state(client, at):
    answer = client.get(f"{at}/state")
    assert answer.status_code == 200, answer.text
    return answer.json()


def rows(client):
    with client.app.state.session_factory() as session:
        return list(session.scalars(select(GitDiscard).order_by(GitDiscard.created_at)))


def at_work(client, at, wait_run):
    """An agent at work in a turn of the project, as the record would say it: no model is run."""
    pid = at.split("/")[3]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    run_id = client.post(f"/api/conversations/{cid}/messages", json={"content": "hi"}).json()[
        "run"
    ]["id"]
    wait_run(client, cid, run_id)
    with client.app.state.session_factory() as session:
        session.get_one(Run, run_id).status = "running"
        session.add(
            Agent(
                run_id=run_id, role_name="Coder", name="Coder", tools=[], depth=1, status="running"
            )
        )
        session.commit()
    return "Coder is at work — wait for the answer to end"


# --- the state -------------------------------------------------------------------------------


def test_the_state_is_the_repository_as_the_bar_shows_it(page, repo):
    client, at = page
    (repo / "a.txt").write_bytes(b"changed\n")
    (repo / "new.txt").write_bytes(b"new\n")
    (repo / ".env").write_bytes(b"TOKEN=made-up\n")
    run(repo, "mv", "hello.py", "hi.py")
    seen = state(client, at)
    assert (seen["branch"], seen["detached"], seen["under_way"], seen["busy"]) == (
        "main",
        False,
        None,
        None,
    )
    assert seen["staged"] == [
        {"path": "hi.py", "letter": "R", "was": "hello.py", "secret": False, "by": None}
    ]
    assert seen["changed"] == [
        {"path": "a.txt", "letter": "M", "was": None, "secret": False, "by": None}
    ]
    assert [(one["path"], one["secret"]) for one in seen["untracked"]] == [
        (".env", True),
        ("new.txt", False),
    ]
    assert seen["identity"] == {"name": "The User", "email": "user@example.com"}
    assert seen["discards"] == []


def test_a_project_that_is_no_repository_has_no_state(make_client, tmp_path):
    client, _model = make_client([])
    client.headers["Origin"] = ORIGIN
    (tmp_path / "plain").mkdir()
    pid = client.post("/api/projects", json={"root_path": str(tmp_path / "plain")}).json()["id"]
    assert client.get(f"/api/projects/{pid}/git/state").json() is None
    assert client.get("/api/projects/nope/git/state").status_code == 404


def test_a_file_says_the_last_agent_on_record_of_changing_it_in_the_project(page, repo, wait_run):
    client, at = page
    pid = at.split("/")[3]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    run_id = client.post(f"/api/conversations/{cid}/messages", json={"content": "hi"}).json()[
        "run"
    ]["id"]
    wait_run(client, cid, run_id)
    with client.app.state.session_factory() as session:
        coder = Agent(
            run_id=run_id, role_name="Coder", name="Coder 2", tools=[], depth=1, status="completed"
        )
        session.add(coder)
        session.flush()
        for path, status in (("a.txt", "applied"), ("new.txt", "rejected")):
            session.add(
                FileChange(
                    run_id=run_id,
                    agent_id=coder.id,
                    tool_call_id=None,
                    path=path,
                    kind="modify",
                    after_content="x",
                    after_sha="0" * 64,
                    status=status,
                )
            )
        session.commit()
    (repo / "a.txt").write_bytes(b"changed\n")
    (repo / "new.txt").write_bytes(b"new\n")
    seen = state(client, at)
    (changed,) = seen["changed"]
    assert (changed["by"]["agent"], changed["by"]["conversation_id"]) == ("Coder 2", cid)
    # (a change that was turned down is not in the project: nobody is named for the file)
    assert [one["by"] for one in seen["untracked"]] == [None]


# --- from the app's own page only --------------------------------------------------------------


def test_what_changes_something_is_taken_from_the_app_s_own_page_only(page, repo):
    """A request that does not say where it is from - a command an agent runs against the
    app's address - is not the user's click; one from another site is not either."""
    client, at = page
    (repo / "a.txt").write_bytes(b"changed\n")
    posts = [
        ("stage", {"paths": ["a.txt"]}),
        ("unstage", {"paths": ["a.txt"]}),
        ("discard", {"paths": ["a.txt"]}),
        ("discards/x/undo", None),
        ("commit", {"message": "m"}),
        ("commit/undo", None),
    ]
    for origin in (None, "http://evil.example"):
        client.headers.pop("Origin", None)
        if origin:
            client.headers["Origin"] = origin
        for path, body in posts:
            assert client.post(f"{at}/{path}", json=body).status_code == 403, (origin, path)
        answer = client.put(f"{at}/identity", json={"name": "Eve", "email": "eve@example.com"})
        assert answer.status_code == 403
    client.headers["Origin"] = ORIGIN
    seen = state(client, at)
    assert (seen["staged"], [one["path"] for one in seen["changed"]]) == ([], ["a.txt"])
    assert seen["identity"]["name"] == "The User"
    assert (repo / "a.txt").read_bytes() == b"changed\n"


# --- stage, unstage and the diff's two sides -------------------------------------------------


def test_stage_and_unstage_and_a_secret_is_asked_about_first(page, repo):
    client, at = page
    (repo / "a.txt").write_bytes(b"changed\n")
    (repo / ".env").write_bytes(b"TOKEN=made-up\n")
    answer = client.post(f"{at}/stage", json={"paths": ["a.txt", ".env"]})
    assert answer.status_code == 200 and answer.json() == {"left_out": [".env"], "marked": []}
    assert [one["path"] for one in state(client, at)["staged"]] == ["a.txt"]
    answer = client.post(f"{at}/stage", json={"paths": [".env"], "secrets_too": True})
    assert answer.json() == {"left_out": [], "marked": []}
    assert [one["path"] for one in state(client, at)["staged"]] == [".env", "a.txt"]
    assert client.post(f"{at}/unstage", json={"paths": [".env", "a.txt"]}).status_code == 204
    assert state(client, at)["staged"] == []


def test_what_the_engine_refuses_is_a_422_in_its_words(page, repo):
    client, at = page
    (repo / "src").mkdir()
    (repo / "src" / ".env").write_bytes(b"TOKEN=made-up\n")
    for body, why in (
        ({"paths": ["../out.txt"]}, git.NOT_A_PATH),
        ({"paths": ["src"]}, git.NOT_LISTED),  # (a folder: its secret would go along)
        ({"paths": ["a.txt"]}, git.NOT_LISTED),  # (nothing changed in it)
    ):
        answer = client.post(f"{at}/stage", json=body)
        assert answer.status_code == 422 and answer.json()["detail"].startswith(why), body
    assert client.post(f"{at}/stage", json={"paths": []}).status_code == 422
    assert client.post(f"{at}/stage", json={"paths": [""]}).status_code == 422
    assert state(client, at)["staged"] == []


def test_a_diff_has_a_side_and_a_secret_s_is_shown_as_any(page, repo):
    client, at = page
    changes = at.removesuffix("/git") + "/changes/diff"
    (repo / "a.txt").write_bytes(b"staged\n")
    client.post(f"{at}/stage", json={"paths": ["a.txt"]})
    (repo / "a.txt").write_bytes(b"staged\nand more\n")
    staged = client.get(changes, params={"path": "a.txt", "side": "staged"}).json()["diff"]
    worktree = client.get(changes, params={"path": "a.txt", "side": "worktree"}).json()["diff"]
    assert "+staged\n" in staged and "and more" not in staged
    assert "+and more\n" in worktree and "-a\n" not in worktree
    assert "+and more\n" in client.get(changes, params={"path": "a.txt"}).json()["diff"]
    (repo / "new.txt").write_bytes(b"new\n")
    new = client.get(changes, params={"path": "new.txt", "side": "worktree"}).json()["diff"]
    assert new.endswith("@@ -0,0 +1 @@\n+new")  # (untracked: all of it is added)
    assert client.get(changes, params={"path": "new.txt", "side": "staged"}).status_code == 404
    (repo / ".env").write_bytes(b"TOKEN=made-up\n")
    client.post(f"{at}/stage", json={"paths": [".env"], "secrets_too": True})
    for side, said in (("staged", True), ("worktree", False), ("head", True)):
        answer = client.get(changes, params={"path": ".env", "side": side})
        assert ("+TOKEN=made-up" in answer.json()["diff"]) is said, side
    assert client.get(changes, params={"path": "a.txt", "side": "sideways"}).status_code == 422


# --- discard, and bringing it back -----------------------------------------------------------


def test_a_discard_is_on_record_and_is_brought_back_once(page, repo):
    client, at = page
    (repo / "a.txt").write_bytes(b"my work\n")
    (repo / "new.txt").write_bytes(b"new\n")
    answer = client.post(f"{at}/discard", json={"paths": ["a.txt", "new.txt"]})
    assert answer.status_code == 200, answer.text
    done = answer.json()
    assert (done["stayed"], done["not_kept"]) == ([], [])
    assert [(one["path"], one["kind"]) for one in done["discarded"]] == [
        ("a.txt", "changed"),
        ("new.txt", "untracked"),
    ]
    assert (repo / "a.txt").read_bytes() == b"a\n" and not (repo / "new.txt").exists()
    shown = state(client, at)["discards"]
    assert {one["id"] for one in shown} == {one["id"] for one in done["discarded"]}
    by_path = {one["path"]: one["id"] for one in done["discarded"]}
    assert client.post(f"{at}/discards/{by_path['a.txt']}/undo").status_code == 204
    assert (repo / "a.txt").read_bytes() == b"my work\n"
    assert client.post(f"{at}/discards/{by_path['a.txt']}/undo").status_code == 404  # (once)
    assert client.post(f"{at}/discards/{by_path['new.txt']}/undo").status_code == 204
    assert (repo / "new.txt").read_bytes() == b"new\n"
    assert rows(client) == [] and state(client, at)["discards"] == []


def test_the_record_is_written_before_the_file_is_touched(page, repo, monkeypatch):
    """A discard cut short before it touched anything has its record all the same - pending -
    and bringing that back finds nothing was thrown away: the record just goes."""
    client, at = page
    (repo / "a.txt").write_bytes(b"my work\n")
    seen = []

    def cut_short(project, records, no_hooks):
        seen.extend((row.path, row.content, row.left) for row in rows(client))
        raise git.Refused("git restore failed: the disk is full")

    monkeypatch.setattr(git, "discard", cut_short)
    answer = client.post(f"{at}/discard", json={"paths": ["a.txt"]})
    assert answer.status_code == 422 and "the disk is full" in answer.json()["detail"]
    assert seen == [("a.txt", b"my work\n", git.PENDING)]
    (row,) = rows(client)
    assert (row.path, row.content, row.left) == ("a.txt", b"my work\n", git.PENDING)
    assert client.post(f"{at}/discards/{row.id}/undo").status_code == 204
    assert rows(client) == [] and (repo / "a.txt").read_bytes() == b"my work\n"


def test_a_discard_cut_short_after_the_file_went_is_brought_back_all_the_same(
    page, repo, monkeypatch
):
    """The server stopped between throwing the file away and writing down what that left."""
    client, at = page
    (repo / "a.txt").write_bytes(b"my work\n")
    (repo / "new.txt").write_bytes(b"new\n")

    def cut_short(project, records, no_hooks):
        run(repo, "restore", "a.txt")
        (repo / "new.txt").unlink()
        raise git.Refused("the server was stopped")

    monkeypatch.setattr(git, "discard", cut_short)
    assert client.post(f"{at}/discard", json={"paths": ["a.txt", "new.txt"]}).status_code == 422
    pending = {row.path: row for row in rows(client)}
    assert {row.left for row in pending.values()} == {git.PENDING}
    # (written in one moment: their order is not asked)
    assert sorted(one["path"] for one in state(client, at)["discards"]) == ["a.txt", "new.txt"]
    for row in pending.values():
        assert client.post(f"{at}/discards/{row.id}/undo").status_code == 204
    assert (repo / "a.txt").read_bytes() == b"my work\n"
    assert (repo / "new.txt").read_bytes() == b"new\n"
    assert rows(client) == []


def test_a_discard_git_called_failed_keeps_the_record_of_the_file_it_wrote(page, repo, monkeypatch):
    """git wrote the file and then failed (a hook, a filter): the file went, so its record
    stays, and it is brought back."""
    client, at = page
    (repo / "a.txt").write_bytes(b"my work\n")
    done = git._done

    def late(project, found, what, names, *args):
        done(project, found, what, names, *args)
        if what == "restore":
            raise git.Refused("git restore failed: a hook said no")

    monkeypatch.setattr(git, "_done", late)
    answer = client.post(f"{at}/discard", json={"paths": ["a.txt"]})
    assert answer.status_code == 200, answer.text
    (one,) = answer.json()["discarded"]
    assert (one["path"], answer.json()["stayed"]) == ("a.txt", [])
    assert (repo / "a.txt").read_bytes() == b"a\n"
    monkeypatch.setattr(git, "_done", done)
    assert client.post(f"{at}/discards/{one['id']}/undo").status_code == 204
    assert (repo / "a.txt").read_bytes() == b"my work\n"


def test_a_file_that_stayed_has_no_record_and_is_said(page, repo, monkeypatch):
    client, at = page
    (repo / "a.txt").write_bytes(b"my work\n")
    (repo / "new.txt").write_bytes(b"new\n")
    thrown = git.thrown

    def written_meanwhile(project, paths, for_good=False):
        records = thrown(project, paths, for_good)
        (repo / "a.txt").write_bytes(b"my work, and a line more\n")
        return records

    monkeypatch.setattr(git, "thrown", written_meanwhile)
    done = client.post(f"{at}/discard", json={"paths": ["a.txt", "new.txt"]}).json()
    assert done["stayed"] == ["a.txt"]
    assert [one["path"] for one in done["discarded"]] == ["new.txt"]
    assert [row.path for row in rows(client)] == ["new.txt"]
    assert (repo / "a.txt").read_bytes() == b"my work, and a line more\n"


def test_what_cannot_be_brought_back_is_asked_about_first(page, repo, monkeypatch):
    client, at = page
    monkeypatch.setattr(git, "DISCARD_MOST", 8)
    (repo / "a.txt").write_bytes(b"more than eight bytes\n")
    (repo / ".env").write_bytes(b"T=1\n")
    (repo / "new.txt").write_bytes(b"new\n")
    body = {"paths": ["a.txt", ".env", "new.txt"]}
    asked = client.post(f"{at}/discard", json=body).json()
    assert asked == {"discarded": [], "stayed": [], "not_kept": ["a.txt", ".env"]}
    assert (repo / "new.txt").exists() and rows(client) == []  # (nothing was touched)
    done = client.post(f"{at}/discard", json={**body, "for_good": True}).json()
    assert [(one["path"], one["id"] is not None) for one in done["discarded"]] == [
        ("a.txt", False),
        (".env", False),
        ("new.txt", True),
    ]
    # (no byte of what is not kept is on record: not the secret's, not the big file's)
    assert [(row.path, row.content) for row in rows(client)] == [("new.txt", b"new\n")]
    assert not (repo / ".env").exists() and (repo / "a.txt").read_bytes() == b"a\n"


def test_a_file_written_since_is_not_written_over_and_its_record_stays(page, repo):
    client, at = page
    (repo / "a.txt").write_bytes(b"my work\n")
    (one,) = client.post(f"{at}/discard", json={"paths": ["a.txt"]}).json()["discarded"]
    (repo / "a.txt").write_bytes(b"something newer\n")
    answer = client.post(f"{at}/discards/{one['id']}/undo")
    assert answer.status_code == 422 and answer.json()["detail"] == git.CHANGED_SINCE
    assert (repo / "a.txt").read_bytes() == b"something newer\n"
    assert [row.id for row in rows(client)] == [one["id"]]


def test_a_discard_of_one_project_is_not_brought_back_through_another(page, repo, tmp_path):
    client, at = page
    other = tmp_path / "other"
    other.mkdir()
    (other / "a.txt").write_bytes(b"the other project's own\n")
    repository(other)
    other_id = client.post("/api/projects", json={"root_path": str(other)}).json()["id"]
    (repo / "a.txt").write_bytes(b"my work\n")
    (one,) = client.post(f"{at}/discard", json={"paths": ["a.txt"]}).json()["discarded"]
    answer = client.post(f"/api/projects/{other_id}/git/discards/{one['id']}/undo")
    assert answer.status_code == 404
    assert (other / "a.txt").read_bytes() == b"the other project's own\n"
    assert len(rows(client)) == 1


def test_the_oldest_discards_go_as_new_ones_come(page, repo, monkeypatch):
    client, at = page
    monkeypatch.setattr(git, "DISCARDS_KEPT", 2)
    for at_step in range(3):
        (repo / "a.txt").write_bytes(f"work {at_step}\n".encode())
        client.post(f"{at}/discard", json={"paths": ["a.txt"]})
    assert sorted(row.content for row in rows(client)) == [b"work 1\n", b"work 2\n"]
    monkeypatch.setattr(git, "DISCARDS_BYTES", 10)
    (repo / "a.txt").write_bytes(b"work 3\n")
    client.post(f"{at}/discard", json={"paths": ["a.txt"]})
    assert [row.content for row in rows(client)] == [b"work 3\n"]


def test_one_request_never_loses_a_record_it_has_just_written(page, repo, monkeypatch):
    """More files at once than are kept: the ones past it are asked about first, and every id
    the answer gives does bring its file back."""
    client, at = page
    monkeypatch.setattr(git, "DISCARDS_KEPT", 2)
    (repo / "a.txt").write_bytes(b"older work\n")
    client.post(f"{at}/discard", json={"paths": ["a.txt"]})  # (an older record, to be pushed out)
    names = ["one.txt", "two.txt", "three.txt"]
    for name in names:
        (repo / name).write_bytes(name.encode())
    asked = client.post(f"{at}/discard", json={"paths": names}).json()
    assert asked == {"discarded": [], "stayed": [], "not_kept": ["three.txt"]}
    assert all((repo / name).exists() for name in names)
    done = client.post(f"{at}/discard", json={"paths": names, "for_good": True}).json()
    ids = {one["path"]: one["id"] for one in done["discarded"]}
    assert (ids["three.txt"], len(ids)) == (None, 3)
    assert sorted(row.path for row in rows(client)) == ["one.txt", "two.txt"]
    for name in ("one.txt", "two.txt"):
        assert client.post(f"{at}/discards/{ids[name]}/undo").status_code == 204
        assert (repo / name).read_bytes() == name.encode()


def test_a_record_that_names_git_s_own_folder_is_never_written(page, repo):
    """No route makes such a record; one planted in the database (a restored backup's) is
    refused by the path itself."""
    client, at = page
    pid = at.split("/")[3]
    with client.app.state.session_factory() as session:
        planted = GitDiscard(
            project_id=pid,
            path=".git/hooks/pre-commit",
            kind="untracked",
            content=b"#!/bin/sh\necho planted\n",
            mode=0o755,
            left=None,
        )
        session.add(planted)
        session.commit()
        planted_id = planted.id
    answer = client.post(f"{at}/discards/{planted_id}/undo")
    assert answer.status_code == 422 and answer.json()["detail"].startswith(git.NOT_A_PATH)
    assert not (repo / ".git" / "hooks" / "pre-commit").exists()


def test_a_hard_link_is_asked_about_before_it_is_staged(page, repo, tmp_path):
    client, at = page
    (tmp_path / "elsewhere.key").write_bytes(b"made-up key\n")
    try:
        os.link(tmp_path / "elsewhere.key", repo / "notes.txt")
    except OSError:
        pytest.skip("no hard links here")
    answer = client.post(f"{at}/stage", json={"paths": ["notes.txt"]})
    assert answer.json() == {"left_out": ["notes.txt"], "marked": []}
    assert state(client, at)["staged"] == []


def test_a_project_s_discards_go_with_it(page, repo):
    client, at = page
    (repo / "a.txt").write_bytes(b"my work\n")
    client.post(f"{at}/discard", json={"paths": ["a.txt"]})
    assert len(rows(client)) == 1
    assert client.delete(at.removesuffix("/git")).status_code == 204
    assert rows(client) == []


# --- not under an agent's work ---------------------------------------------------------------


def test_nothing_is_discarded_or_taken_back_while_an_agent_works_and_a_commit_asks(
    page, repo, wait_run
):
    client, at = page
    (repo / "a.txt").write_bytes(b"my work\n")
    (one,) = client.post(f"{at}/discard", json={"paths": ["a.txt"]}).json()["discarded"]
    (repo / "a.txt").write_bytes(b"half done\n")
    client.post(f"{at}/stage", json={"paths": ["a.txt"]})
    (repo / "new.txt").write_bytes(b"new\n")
    why = at_work(client, at, wait_run)
    assert state(client, at)["busy"] == why
    for path, body in (
        ("discard", {"paths": ["new.txt"]}),
        (f"discards/{one['id']}/undo", None),
        ("commit/undo", None),
    ):
        answer = client.post(f"{at}/{path}", json=body)
        assert answer.status_code == 409 and answer.json()["detail"] == why, path
    assert (repo / "new.txt").exists() and len(rows(client)) == 1
    asked = client.post(f"{at}/commit", json={"message": "too early?"}).json()
    assert asked == {"commit": None, "busy": why}
    assert run(repo, "rev-list", "--count", "HEAD") == "1"
    made = client.post(f"{at}/commit", json={"message": "I know", "anyway": True}).json()
    assert made == {"commit": run(repo, "rev-parse", "HEAD"), "busy": None}
    # (staging is the user's own index: it does not wait)
    assert client.post(f"{at}/stage", json={"paths": ["new.txt"]}).status_code == 200


# --- commit, its undo, the identity ----------------------------------------------------------


def test_a_commit_and_its_undo(page, repo):
    client, at = page
    (repo / "a.txt").write_bytes(b"x\n")
    assert client.post(f"{at}/commit", json={"message": "nothing staged"}).status_code == 422
    client.post(f"{at}/stage", json={"paths": ["a.txt"]})
    before = run(repo, "rev-parse", "HEAD")
    made = client.post(f"{at}/commit", json={"message": "Change a", "signoff": True}).json()
    assert made["commit"] == run(repo, "rev-parse", "HEAD") != before
    assert "Signed-off-by: The User" in run(repo, "log", "-1", "--format=%b")
    assert client.post(f"{at}/commit", json={"message": ""}).status_code == 422
    answer = client.post(f"{at}/commit/undo")
    assert answer.status_code == 200 and answer.json() == {"head": before}
    assert [one["path"] for one in state(client, at)["staged"]] == ["a.txt"]
    answer = client.post(f"{at}/commit/undo")
    assert answer.status_code == 422 and answer.json()["detail"] == git.FIRST_COMMIT


def test_a_commit_without_the_hooks_when_the_user_says_so(page, repo):
    client, at = page
    hook = repo / ".git" / "hooks" / "pre-commit"
    hook.parent.mkdir(exist_ok=True)
    hook.write_bytes(b"#!/bin/sh\necho 'the linter says no' >&2\nexit 1\n")
    hook.chmod(0o755)
    (repo / "a.txt").write_bytes(b"x\n")
    client.post(f"{at}/stage", json={"paths": ["a.txt"]})
    answer = client.post(f"{at}/commit", json={"message": "m"})
    assert answer.status_code == 422 and "the linter says no" in answer.json()["detail"]
    answer = client.post(f"{at}/commit", json={"message": "m", "hooks": False})
    assert answer.status_code == 200 and answer.json()["commit"] == run(repo, "rev-parse", "HEAD")


def test_the_identity_is_said_from_the_page_for_this_repository(page, repo):
    client, at = page
    run(repo, "config", "--unset", "user.email")
    assert state(client, at)["identity"] is None
    answer = client.put(f"{at}/identity", json={"name": "Ada L.", "email": "ada@example.com"})
    assert answer.status_code == 200 and answer.json() == {
        "name": "Ada L.",
        "email": "ada@example.com",
    }
    assert state(client, at)["identity"] == {"name": "Ada L.", "email": "ada@example.com"}
    answer = client.put(f"{at}/identity", json={"name": "Ada <x>", "email": "ada@example.com"})
    assert answer.status_code == 422


# --- the table -------------------------------------------------------------------------------


def test_the_discards_table_comes_and_goes(tmp_path):
    db = tmp_path / "fresh.db"
    cfg = _config(db)
    command.upgrade(cfg, "0199")

    def tables():
        with sqlite3.connect(db) as conn:
            return {row[0] for row in conn.execute("SELECT name FROM sqlite_master")}

    assert {"git_discards", "ix_git_discards_project_id"} <= tables()
    with sqlite3.connect(db) as conn:
        named = [row[1] for row in conn.execute("PRAGMA table_info(git_discards)")]
    assert named == ["id", "project_id", "path", "kind", "content", "mode", "left", "created_at"]
    command.downgrade(cfg, "0198")
    assert "git_discards" not in tables() and "runs" in tables()


def clash(repo, **files) -> None:
    """A merge begun and stopped over these files: each by its stem, with what both sides begin
    it with."""
    run(repo, "switch", "-q", "-c", "other")
    for side in ("theirs", "ours"):
        for stem, before in files.items():
            (repo / f"{stem}.txt").write_bytes(before + side.encode() + b"\n")
        run(repo, "add", ".")
        run(repo, "commit", "-q", "-m", side)
        if side == "theirs":
            run(repo, "switch", "-q", "main")
    assert subprocess.run(["git", "merge", "other"], cwd=repo, capture_output=True).returncode


def test_a_file_in_conflict_with_its_marks_still_in_it_is_asked_about_first(page, repo):
    client, at = page
    clash(repo, a=b"", b=b"", c=b"\0")
    assert b"<<<<<<< " in (repo / "a.txt").read_bytes()
    (repo / "b.txt").write_bytes(b"both\n")
    # a file that is not in conflict may say what it likes, as may one that is no text
    (repo / "plain.txt").write_bytes(b"<<<<<<< of mine\n")
    (repo / "c.txt").write_bytes(b"\0\n<<<<<<< not text\n")
    ask = {"paths": ["a.txt", "b.txt", "c.txt", "plain.txt"]}
    answer = client.post(f"{at}/stage", json=ask).json()
    assert answer == {"left_out": [], "marked": ["a.txt"]}
    seen = state(client, at)
    assert [one["path"] for one in seen["conflicted"]] == ["a.txt"]
    assert {"b.txt", "c.txt", "plain.txt"} <= {
        one["path"] for one in [*seen["staged"], *seen["changed"]]
    }
    # (only that one, still marked: nothing is staged, and nothing refused)
    assert client.post(f"{at}/stage", json={"paths": ["a.txt"]}).json()["marked"] == ["a.txt"]
    done = client.post(f"{at}/stage", json={"paths": ["a.txt"], "marks_too": True})
    assert done.json() == {"left_out": [], "marked": []}
    assert state(client, at)["conflicted"] == []


def test_nothing_is_staged_where_git_does_not_say_what_is_in_conflict(page, repo, monkeypatch):
    client, at = page
    clash(repo, a=b"")
    asked = git._in

    def silent(project, exe, *args, **more):
        return (1, b"", b"") if "ls-files" in args else asked(project, exe, *args, **more)

    monkeypatch.setattr(git, "_in", silent)
    assert client.post(f"{at}/stage", json={"paths": ["a.txt"]}).status_code == 422
    monkeypatch.undo()
    assert [one["path"] for one in state(client, at)["conflicted"]] == ["a.txt"]


def test_marks_are_looked_for_so_far_into_a_file_and_no_further(page, repo, monkeypatch):
    client, at = page
    clash(repo, a=b"")
    monkeypatch.setattr(git, "MARKS_LOOKED", 64)
    (repo / "a.txt").write_bytes(b"x\n" * 100 + b"<<<<<<< far\n")
    assert git.still_marked(repo, ["a.txt"]) == []
    (repo / "a.txt").write_bytes(b"x\r\n>>>>>>> near\r\n" + b"x\n" * 100)
    assert git.still_marked(repo, ["a.txt"]) == ["a.txt"]
    (repo / "a.txt").unlink()  # (settled by its deletion)
    assert client.post(f"{at}/stage", json={"paths": ["a.txt"]}).json()["marked"] == []


# --- fetch, pull, push -----------------------------------------------------------------------


@pytest.fixture
def origin(repo, tmp_path):
    """A bare origin the project's `main` is pushed to and follows."""
    bare = tmp_path / "origin.git"
    run(tmp_path, "init", "-q", "--bare", "-b", "main", str(bare))
    run(repo, "remote", "add", "origin", str(bare))
    run(repo, "push", "-q", "-u", "origin", "main")
    return bare


WHERE = ("branch", "head", "remote", "to")


def pushed(client, at, shown, status=200, **more):
    """A push from the page, which showed `shown` (its read of git: the branch and its last
    commit) or was asked about it (an answer of `ask`); what the server says."""
    keys = ("branch", "head", "upstream") if "upstream" in shown else WHERE
    named = {key: shown[key] for key in keys}
    answer = client.post(f"{at}/push", json={**named, **more})
    assert answer.status_code == status, answer.text
    return answer.json() if status == 200 else answer.json()["detail"]


def commit(repo, name: str) -> str:
    (repo / name).write_bytes(name.encode())
    run(repo, "add", name)
    run(repo, "commit", "-q", "-m", name)
    return run(repo, "rev-parse", "HEAD")


def test_a_push_is_asked_about_once_more_to_main_and_for_a_branch_not_on_the_remote(
    page, repo, origin
):
    client, at = page
    mine = commit(repo, "mine.txt")
    where = {"branch": "main", "remote": "origin", "to": "main", "head": mine, "count": 1}
    asked = pushed(client, at, state(client, at))
    assert asked == {"said": None, "ask": "protected", "there": None, **where}
    assert run(origin, "rev-parse", "main") != mine  # (nothing was sent)
    # a yes without the place it was asked about, or with another place, is no yes
    again = {**asked, "said": git.WAS_MOVED}
    assert pushed(client, at, state(client, at), 409, protected=True) == again
    assert pushed(client, at, asked, 409, protected=True, to="develop") == again
    assert run(origin, "rev-parse", "main") != mine
    done = pushed(client, at, asked, protected=True)
    assert done["ask"] is None and run(origin, "rev-parse", "main") == mine
    assert (state(client, at)["ahead"], state(client, at)["upstream"]) == (0, "origin/main")
    run(repo, "switch", "-q", "-c", "feat/halve")
    where = {"branch": "feat/halve", "remote": "origin", "to": "feat/halve", "head": mine}
    asked = pushed(client, at, state(client, at))
    assert asked == {"said": None, "ask": "publish", "there": None, "count": 0, **where}
    assert "feat/halve" not in run(origin, "branch", "--list")
    done = pushed(client, at, asked, publish=True)
    assert done["ask"] is None and run(origin, "rev-parse", "feat/halve") == mine
    assert state(client, at)["upstream"] == "origin/feat/halve"
    run(repo, "branch", "--unset-upstream")  # (there already, only not tracked: said so)
    asked = pushed(client, at, state(client, at))
    assert asked["ask"] == "publish" and asked["there"] == "origin/feat/halve"
    assert client.post(f"{at}/track", headers={"Origin": "http://evil.example"}).status_code == 403
    assert client.post(f"{at}/track").status_code == 200
    assert state(client, at)["upstream"] == "origin/feat/halve"
    assert client.post(f"{at}/track").status_code == 422  # (it tracks one)


def test_a_push_to_a_branch_of_another_name_is_asked_about(page, repo, origin):
    client, at = page
    run(repo, "push", "-q", "origin", "main:develop")
    run(repo, "fetch", "-q", "origin")
    run(repo, "switch", "-q", "-c", "feature", "--track", "origin/develop")
    mine = commit(repo, "mine.txt")
    asked = pushed(client, at, state(client, at))
    assert (asked["ask"], asked["branch"], asked["to"]) == ("elsewhere", "feature", "develop")
    assert run(origin, "rev-parse", "develop") != mine
    assert pushed(client, at, asked, elsewhere=True)["ask"] is None
    assert run(origin, "rev-parse", "develop") == mine


def test_a_yes_sends_the_commit_it_was_asked_about_not_one_that_came_since(page, repo, origin):
    client, at = page
    was = run(origin, "rev-parse", "main")
    commit(repo, "one.txt")
    asked = pushed(client, at, state(client, at))
    newer = commit(repo, "two.txt")  # (from a terminal, the question open)
    again = pushed(client, at, asked, 409, protected=True)
    assert run(origin, "rev-parse", "main") == was
    assert (again["said"], again["ask"]) == (git.WAS_MOVED, "protected")
    assert (again["head"], again["count"]) == (newer, 2)
    assert pushed(client, at, again, protected=True)["ask"] is None
    assert run(origin, "rev-parse", "main") == newer
    # the same of a branch's first push
    run(repo, "switch", "-q", "-c", "feat")
    asked = pushed(client, at, state(client, at))
    newer = commit(repo, "three.txt")
    again = pushed(client, at, asked, 409, publish=True)
    assert run(origin, "branch", "--list", "feat") == ""
    assert (again["ask"], again["head"], again["count"]) == ("publish", newer, 1)
    # ...and of a push that asks nothing: the page showed another commit than the last
    assert pushed(client, at, again, publish=True)["ask"] is None
    commit(repo, "four.txt")
    shown, newest = state(client, at), commit(repo, "five.txt")
    again = pushed(client, at, shown, 409)
    assert run(origin, "rev-parse", "feat") == newer
    assert (again["ask"], again["head"], again["count"]) == ("moved", newest, 2)
    assert pushed(client, at, again)["ask"] is None
    assert run(origin, "rev-parse", "feat") == newest and state(client, at)["ahead"] == 0


def test_a_yes_is_of_the_branch_and_the_place_it_was_asked_about(page, repo, origin, tmp_path):
    client, at = page
    was = run(origin, "rev-parse", "main")
    commit(repo, "one.txt")
    asked = pushed(client, at, state(client, at))
    fork = tmp_path / "fork.git"
    run(tmp_path, "init", "-q", "--bare", "-b", "main", str(fork))
    run(repo, "remote", "add", "fork", str(fork))
    run(repo, "config", "branch.main.pushRemote", "fork")
    again = pushed(client, at, asked, 409, protected=True)
    # (nothing is known here of what the fork holds: no number is made up)
    assert (again["ask"], again["remote"], again["count"]) == ("elsewhere", "fork", None)
    run(repo, "config", "--unset", "branch.main.pushRemote")
    # another branch, at the very same commit
    run(repo, "switch", "-q", "-c", "side")
    again = pushed(client, at, asked, 409, protected=True)
    assert (again["ask"], again["branch"]) == ("publish", "side")
    assert (run(origin, "rev-parse", "main"), run(fork, "branch")) == (was, "")
    # a request that does not say what it is of sends nothing
    assert client.post(f"{at}/push", json={"publish": True}).status_code == 422


def test_a_push_that_asks_nothing_goes_where_the_page_showed_or_is_asked_about(
    page, repo, origin, tmp_path
):
    client, at = page
    run(repo, "switch", "-q", "-c", "feat")
    run(repo, "push", "-q", "-u", "origin", "feat")
    other = tmp_path / "other.git"
    run(tmp_path, "init", "-q", "--bare", "-b", "main", str(other))
    run(repo, "remote", "add", "other", str(other))
    # as shown: sent, nothing asked
    one = commit(repo, "one.txt")
    assert pushed(client, at, state(client, at))["ask"] is None
    assert run(origin, "rev-parse", "feat") == one
    # the branch follows another remote's by now, of the same name
    commit(repo, "two.txt")
    shown = state(client, at)
    run(repo, "config", "branch.feat.remote", "other")
    again = pushed(client, at, shown, 409)
    assert (again["ask"], again["remote"], again["to"]) == ("moved", "other", "feat")
    assert (run(other, "branch"), run(origin, "rev-parse", "feat")) == ("", one)
    assert pushed(client, at, again)["ask"] is None
    assert run(other, "rev-parse", "feat") == again["head"]


def test_a_push_to_an_address_no_page_names_is_asked_about_without_its_password(
    page, repo, origin, tmp_path
):
    """`git push -u <address>` leaves the address in the remote's place: the page shows a branch
    that follows none."""
    client, at = page
    other = tmp_path / "other.git"
    run(tmp_path, "init", "-q", "--bare", "-b", "main", str(other))
    run(repo, "switch", "-q", "-c", "fresh")
    run(repo, "push", "-q", "-u", str(other), "fresh")
    was, mine = run(other, "rev-parse", "fresh"), commit(repo, "mine.txt")
    shown = state(client, at)
    assert shown["upstream"] is None
    again = pushed(client, at, shown, 409)
    assert (again["ask"], again["remote"], again["count"]) == ("moved", str(other), None)
    assert run(other, "rev-parse", "fresh") == was
    assert pushed(client, at, again)["ask"] is None
    assert run(other, "rev-parse", "fresh") == mine
    run(repo, "config", "branch.fresh.remote", "https://me:hun@ter2@elsewhere.test/x.git")
    again = pushed(client, at, state(client, at), 409)
    assert again["remote"] == "https://***@elsewhere.test/x.git"


def test_what_is_committed_while_a_push_is_being_made_stays_here(page, repo, origin, monkeypatch):
    """The look and git's own push are two moments: the commit sent is the one looked at - or,
    where the branch goes there by its name (its first push), it is looked at again."""
    client, at = page
    real = git.push

    def late(*args, **more):
        monkeypatch.setattr(git, "push", real)
        commit(repo, f"late {run(repo, 'branch', '--show-current')}.txt")
        return real(*args, **more)

    one = commit(repo, "one.txt")
    asked = pushed(client, at, state(client, at))
    monkeypatch.setattr(git, "push", late)
    assert pushed(client, at, asked, protected=True)["ask"] is None
    assert run(origin, "rev-parse", "main") == one
    assert state(client, at)["ahead"] == 1
    run(repo, "switch", "-q", "-c", "feat")
    asked = pushed(client, at, state(client, at))
    monkeypatch.setattr(git, "push", late)
    again = pushed(client, at, asked, 409, publish=True)
    assert (again["ask"], again["head"]) == ("publish", run(repo, "rev-parse", "HEAD"))
    assert run(origin, "branch", "--list", "feat") == ""


def test_a_fetch_and_a_pull_and_no_pull_under_an_agent_s_work(
    page, repo, origin, tmp_path, wait_run
):
    client, at = page
    clone = tmp_path / "other"
    run(tmp_path, "clone", "-q", str(origin), str(clone))
    (clone / "theirs.txt").write_bytes(b"theirs\n")
    run(clone, "add", "theirs.txt")
    run(
        clone,
        *(
            "-c",
            "user.name=Else",
            "-c",
            "user.email=else@example.com",
            "-c",
            "commit.gpgsign=false",
        ),
        *("commit", "-q", "-m", "theirs"),
    )
    run(clone, "push", "-q", "origin", "main")
    assert client.post(f"{at}/fetch").status_code == 200
    assert state(client, at)["behind"] == 1
    why = at_work(client, at, wait_run)
    answer = client.post(f"{at}/pull", json={})
    assert answer.status_code == 409 and answer.json()["detail"] == why
    assert not (repo / "theirs.txt").exists()
    # (a fetch and a push touch no file of the project: they do not wait)
    assert client.post(f"{at}/fetch").status_code == 200


def test_a_pull_steps_forward_and_what_git_refuses_is_a_422_in_its_words(page, repo, origin):
    client, at = page
    answer = client.post(f"{at}/pull", json={})
    assert answer.status_code == 200 and answer.json()["ask"] is None
    run(repo, "remote", "set-url", "origin", str(repo.parent / "not-there.git"))
    for path in ("fetch", "pull"):
        answer = client.post(f"{at}/{path}", json={})
        assert answer.status_code == 422 and answer.json()["detail"].startswith(
            f"git {path} failed"
        )


def test_fetch_pull_and_push_are_taken_from_the_app_s_own_page_only(page, repo, origin):
    client, at = page
    del client.headers["Origin"]
    for path in ("fetch", "pull", "push"):
        assert client.post(f"{at}/{path}", json={"protected": True}).status_code == 403, path


# --- stashes ---------------------------------------------------------------------------------


def test_what_changed_is_set_aside_listed_brought_back_and_dropped(page, repo):
    client, at = page
    assert client.get(f"{at}/stashes").json() == []
    (repo / "a.txt").write_bytes(b"my work\n")
    (repo / "new.txt").write_bytes(b"new\n")
    assert client.post(f"{at}/stash", json={"message": "for later"}).status_code == 200
    assert (repo / "a.txt").read_bytes() == b"a\n" and (repo / "new.txt").exists()
    (only,) = client.get(f"{at}/stashes").json()
    assert (only["index"], only["message"].endswith("for later")) == (0, True)
    assert state(client, at)["stashes"] == 1
    answer = client.post(f"{at}/stashes/apply", json={"sha": only["sha"]})
    assert answer.status_code == 200 and (repo / "a.txt").read_bytes() == b"my work\n"
    assert len(client.get(f"{at}/stashes").json()) == 1  # (applied: kept)
    assert client.post(f"{at}/stashes/drop", json={"sha": only["sha"]}).status_code == 204
    assert client.get(f"{at}/stashes").json() == []
    # a stash that is not there any more, and what is no commit's id
    answer = client.post(f"{at}/stashes/drop", json={"sha": only["sha"]})
    assert answer.status_code == 422 and answer.json()["detail"] == git.NO_SUCH_STASH
    for odd in ("stash@{0}", "--all", "0" * 39):
        assert client.post(f"{at}/stashes/drop", json={"sha": odd}).status_code == 422
    run(repo, "checkout", "--", "a.txt")
    assert client.post(f"{at}/stash", json={}).status_code == 422  # (nothing to set aside)


def test_stashes_are_the_user_s_own_and_not_made_under_an_agent_s_work(page, repo, wait_run):
    client, at = page
    (repo / "a.txt").write_bytes(b"my work\n")
    client.post(f"{at}/stash", json={})
    (only,) = client.get(f"{at}/stashes").json()
    (repo / "a.txt").write_bytes(b"more work\n")
    why = at_work(client, at, wait_run)
    for path, body in (("stash", {}), ("stashes/apply", {"sha": only["sha"]})):
        answer = client.post(f"{at}/{path}", json=body)
        assert answer.status_code == 409 and answer.json()["detail"] == why, path
    assert (repo / "a.txt").read_bytes() == b"more work\n"
    del client.headers["Origin"]
    for path, body in (
        ("stash", {}),
        ("stashes/apply", {"sha": only["sha"]}),
        ("stashes/drop", {"sha": only["sha"]}),
    ):
        assert client.post(f"{at}/{path}", json=body).status_code == 403, path
    client.headers["Origin"] = ORIGIN
    assert len(client.get(f"{at}/stashes").json()) == 1


# --- history ---------------------------------------------------------------------------------


def test_the_branch_s_last_commits_are_read_from_the_page(page, repo):
    client, at = page
    (repo / "a.txt").write_bytes(b"x\n")
    run(repo, "commit", "-q", "-am", "Change a")
    newest, oldest = client.get(f"{at}/log").json()
    assert (newest["subject"], newest["author"], newest["parents"]) == (
        "Change a",
        "The User",
        [oldest["sha"]],
    )
    assert sorted(newest["refs"]) == ["HEAD", "main"]
    assert len(client.get(f"{at}/log", params={"most": 1}).json()) == 1
    assert client.get(f"{at}/log", params={"most": "many"}).status_code == 422
