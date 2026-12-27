"""k-acilis-kart (16 Dec 2026, live): where many finished branches waited on their cards, KOLONİ took
minutes to start listening - its start looked at each waiting card's worktree as a kept copy's, file
by file, with git processes for each file (`cat-file -s`, `cat-file --filters`, ...), and kept of
the look only what it holds back for a turn nobody watched (G55: a waiting branch's card shows what
its branch changes). The count of git processes is pinned, not the time."""

import hashlib
import json
import os
import uuid

import pytest
from sqlalchemy import select

from app import git as git_package
from app.agent.merge import recover_copies
from app.db.models import Agent, Conversation, FileChange, Merge, Message, Project, Run, ToolCall
from app.db.session import make_engine, make_session_factory, upgrade_db
from app.main import create_app
from app.workspace import copies
from tests.keyed import TestClient
from tests.test_branch_snapshot_review import junction
from tests.test_chat_flow import text
from tests.test_take_in_branch import finished, snap_of
from tests.test_take_in_scenarios import ORIGIN, git, meanwhile, needs_git, repository

pytestmark = needs_git


def text_of(k: int, by: str = "") -> str:
    return "".join(f"line {j} of file {k}{by}\n" for j in range(10))


def _rows(s, n: int, aid: str, branch: str, tree, start: str, tip: str, files: int) -> None:
    """An agent's record, its write, its changes and its waiting card, as a finished turn leaves them."""
    s.add(
        Agent(
            id=aid,
            run_id="r",
            role_name="Coder",
            name=f"Coder {n}",
            tools=["write_file"],
            depth=1,
            status="completed",
            copy={
                "state": "own",
                "tree": str(tree),
                "on_branch": branch,
                "start": ["main", start],
                "snapshot": None,
                "shown": tip,
                "tip": tip,
            },
        )
    )
    s.flush()
    s.add(
        ToolCall(
            id=f"t{n}",
            run_id="r",
            agent_id=aid,
            message_id="m",
            seq=n + 1,
            provider_call_id=f"w{n}",
            name="write_file",
            arguments="{}",
            status="succeeded",
        )
    )
    s.flush()
    for k in range(files):
        after = text_of(k, f" by {n}")
        s.add(
            FileChange(
                id=f"f{n}-{k}",
                run_id="r",
                agent_id=aid,
                tool_call_id=f"t{n}",
                path=f"f{k}.txt",
                kind="modify",
                after_content=after,
                after_sha=hashlib.sha256(after.encode()).hexdigest(),
                status="in_copy",
            )
        )
    s.add(
        Merge(
            run_id="r",
            agent_id=aid,
            status="interrupted",
            kept_in=str(tree),
            taken={"waits": True, "why": None},
            branch={"name": branch, "tip": tip, "into": "main", "start": ["main", start]},
            files=[
                *(
                    {"path": f"f{k}.txt", "kind": "changed", "state": "ready", "note": None}
                    for k in range(files)
                ),
                {"path": "new.txt", "kind": "new", "state": "ready", "note": None},
            ],
        )
    )


def waiting_cards(settings, project, cards: int, files: int) -> None:
    """`cards` finished branches waiting on their cards in one project, each changing the same
    `files` files and making new.txt (its worktree, its branch's commit, its agent's record and its
    card, as a turn leaves them) - then main changes each of those files too, as the user's own
    work goes on."""
    for k in range(files):
        (project / f"f{k}.txt").write_bytes(text_of(k).encode())
    repository(project)
    start = git(project, "rev-parse", "HEAD")
    upgrade_db(settings.db_path)
    with make_session_factory(make_engine(settings.db_path))() as s:
        for row in (
            Project(id="p", name="p", root_path=str(project)),
            Conversation(id="c", project_id="p"),
            Run(id="r", conversation_id="c", status="completed", by_user=True),
            Message(id="m", conversation_id="c", run_id="r", role="assistant", content="done"),
        ):
            s.add(row)
            s.flush()
        for n in range(cards):
            aid, branch = uuid.uuid4().hex, f"koloni/c{n}"
            held = copies.in_project(project, settings.runtime_root, copies.WORKTREES) / aid
            tree = held / copies.TREE
            git(project, "worktree", "add", "-q", "-b", branch, str(tree), start)
            base = {
                path.relative_to(tree).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
                for path in tree.rglob("*")
                if path.is_file() and ".git" not in path.parts
            }
            (held / copies.BASE_FILE).write_text(json.dumps({"files": base, "git": True}))
            for k in range(files):
                (tree / f"f{k}.txt").write_bytes(text_of(k, f" by {n}").encode())
            (tree / "new.txt").write_text(f"new by {n}\n", encoding="utf-8")
            git(tree, "add", "-A")
            git(tree, "commit", "-qm", f"agent {n}")
            _rows(s, n, aid, branch, tree, start, git(tree, "rev-parse", "HEAD"), files)
        s.commit()
    for k in range(files):
        (project / f"f{k}.txt").write_bytes((text_of(k) + "main\n").encode())
    git(project, "commit", "-qam", "main went on")


def started(settings, monkeypatch) -> tuple[object, list[list[str]]]:
    """The app as a new process starts it, and the git processes its start ran."""
    monkeypatch.setattr(copies, "_PROJECTS", {})  # (a new process: nothing known yet)
    monkeypatch.setattr(git_package, "_VOUCHED", {})
    spawned: list[list[str]] = []
    real = git_package._started

    def counted(argv, *rest, **more):
        spawned.append(argv)
        return real(argv, *rest, **more)

    monkeypatch.setattr(git_package, "_started", counted)
    app = create_app(settings)
    monkeypatch.setattr(git_package, "_started", real)
    return app, spawned


def test_the_start_runs_no_git_for_each_file_of_a_waiting_card(settings, project_dir, monkeypatch):
    """4 waiting cards of 6 changed files and a new one each: the start's look ran 8 git processes
    for each changed file of each card, and none for the card itself (`Copy.state` twice a file ->
    `_ends_alone` -> `git.blob_at`) - 802 for 5 cards of 20 files on 17 Dec's code, minutes where
    20 cards waited on a loaded Windows machine. Now only the start's own two (`git.forget_worktrees`),
    none for any card. Each card is as it waited - Merge still offered."""
    waiting_cards(settings, project_dir, cards=4, files=6)
    app, spawned = started(settings, monkeypatch)
    assert len(spawned) <= 2, [argv[6:9] for argv in spawned]
    client = TestClient(app, base_url="http://127.0.0.1:8790")
    client.headers["Origin"] = ORIGIN
    cards = client.get("/api/conversations/c").json()["merges"]
    assert len(cards) == 4
    for card in cards:
        assert card["status"] == "kept" and card["taken"]["waits"] is True, card
        assert {one["path"]: one["state"] for one in card["files"]} == {
            **{f"f{k}.txt": "ready" for k in range(6)},
            "new.txt": "ready",
        }, card["files"]


def test_a_card_a_real_turn_left_is_not_looked_at_either(
    make_client, wait_run, project_dir, monkeypatch
):
    """The same of a card a turn made, not rows written here: main changed the very line the branch
    changes (G55's restart). 10 git processes at start on 17 Dec's code (the look's 8 for the
    file), the start's own 2 now; the card still shows the branch's file, ready to merge."""
    client, cid, _snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    meanwhile(project_dir, "two", "TWO-user")
    git(project_dir, "commit", "-q", "-am", "the user's own line")
    client.__exit__(None, None, None)
    spawned: list[list[str]] = []
    real = git_package._started

    def counted(argv, *rest, **more):
        spawned.append(argv)
        return real(argv, *rest, **more)

    monkeypatch.setattr(git_package, "_started", counted)
    client, _model = make_client({})
    monkeypatch.setattr(git_package, "_started", real)
    assert len(spawned) <= 2, [argv[6:9] for argv in spawned]
    client.headers["Origin"] = ORIGIN
    (kept,) = snap_of(client, cid)["merges"]
    assert kept["status"] == "kept" and kept["taken"]["waits"] is True, kept
    assert {one["path"]: one["state"] for one in kept["files"]} == {"lines.txt": "ready"}


def test_the_start_works_the_copies_folders_out_once_not_for_each_card(
    settings, project_dir, monkeypatch
):
    """(live, 26 Dec 2026: with 393 projects and 114 cards, 87 % of a 3 minutes' start was the real
    path of every project's two folders, for each card twice and for each project again)"""
    waiting_cards(settings, project_dir, cards=3, files=1)
    monkeypatch.setattr(copies, "_PROJECTS", {})
    copies.register(settings.runtime_root, project_dir)
    own = copies.in_project(project_dir, settings.runtime_root, copies.FOLDER)
    factory = make_session_factory(make_engine(settings.db_path))
    with factory() as s:
        # (projects an agent worked on a branch of: each is asked for stale records)
        for n in range(3):
            other = project_dir.parent / f"other{n}"
            other.mkdir()
            (other / "a.txt").write_text("a\n", encoding="utf-8")
            repository(other)
            s.add(Project(id=f"p{n}", name=f"p{n}", root_path=str(other)))
            s.flush()
            s.add(Conversation(id=f"c{n}", project_id=f"p{n}"))
            s.flush()
            s.add(Run(id=f"r{n}", conversation_id=f"c{n}", status="completed", by_user=True))
            s.flush()
            s.add(
                Agent(
                    id=uuid.uuid4().hex,
                    run_id=f"r{n}",
                    role_name="Coder",
                    name="Coder",
                    tools=[],
                    depth=1,
                    status="completed",
                    copy={"state": "merged", "on_branch": "koloni/gone"},
                )
            )
        s.commit()
    looks, real = [], os.path.realpath

    def looked(path, **more):
        looks.append(str(path))
        return real(path, **more)

    monkeypatch.setattr(os.path, "realpath", looked)
    recover_copies(factory, settings.runtime_root)
    # The sweep of the copies and the look at git's records work the folders out, once each, and
    # the second asks for each one's real path: however many cards and projects there are.
    assert looks.count(str(own)) == 3
    with factory() as s:
        assert len(s.scalars(select(Merge.id).where(Merge.status == "interrupted")).all()) == 3


def test_a_copy_whose_folder_leads_elsewhere_since_is_not_looked_for_there(
    settings, project_dir, tmp_path
):
    """The folders the start worked out before: one that is a link by now is not gone through."""
    copies.register(settings.runtime_root, project_dir)
    held = copies.in_project(project_dir, settings.runtime_root, copies.FOLDER)
    (held / "agent1").mkdir(parents=True)
    under = copies.folders(settings.runtime_root)
    assert copies.place(settings.runtime_root, "agent1", under) == held / "agent1"
    elsewhere = tmp_path / "elsewhere"
    held.parent.rename(elsewhere)
    if os.name == "nt":
        junction(held.parent, elsewhere)
    else:
        held.parent.symlink_to(elsewhere, target_is_directory=True)
    with pytest.raises(ValueError, match="leads elsewhere"):
        copies.place(settings.runtime_root, "agent1", under)
    assert (elsewhere / held.name / "agent1").is_dir()
