"""K1 (15 Dec 2026): a card an older KOLONİ kept - a sub-agent's plain copy on disk, waiting for the
user's Take in or Discard - is still theirs after the upgrade, and the slice that deletes the plain
copy path must keep it so. Its folder and its records are written here as 0.1.13 left them (its
`tree/`, `base/`, `base.json`; its turn, agent and card rows), never by today's runner, and the
app starts on them as after an upgrade: the card is taken in or discarded by the user's click; a
card whose folder is gone says so and deletes nothing; a file the copy held back for a secret is
never written. K3b-2 (`k-kopya-sil`): Take in all writes the files still as shown and leaves a
file changed since (a conflict, an older "merged" row) for the user to copy by hand; `files` or
`choices` sent are a 422. C18 and C19 came with K3b-1 (`k-kopya-yok`)."""

import hashlib
import json
import os
import shutil
import stat

import pytest
from sqlalchemy import select

from app.agent.words import SECRET_IN_COPY
from app.db.models import Agent, Conversation, FileChange, Merge, Message, Project, Run, ToolCall
from app.db.session import make_engine, make_session_factory, upgrade_db
from app.main import create_app
from app.workspace import copies
from tests.keyed import TestClient
from tests.test_chat_flow import text
from tests.test_take_in_branch import finished
from tests.test_take_in_scenarios import ORIGIN, lines, needs_git

# The agent's id names its copy's folder (`recover_copies` reads its records by it: no "-").
AGENT = "0ld0c0der0000000000000000000013"
BASE = {"hello.py": "print('hi')\n", "a.txt": "one\n"}
TREE = {"hello.py": "print('hi')\n", "a.txt": "ONE\n", "new.txt": "new\n"}


def old_card(
    settings,
    project,
    place="project",
    tree=TREE,
    secret_held=(),
    base=BASE,
    part=None,
    recorded=("new.txt",),
):
    """A sub-agent's kept copy and its card as 0.1.13 left them at its end, `place`: the project's
    own `.koloni/copies/` (a project with no git) or the runtime's copies folder; the copy's folder.
    `part`: a copy of that part of the project alone, as its agent's record says (`parts`).
    `recorded`: the paths its agent is on record as having changed in it (each as `tree` has it)."""
    for path, body in base.items():
        (project / path).parent.mkdir(parents=True, exist_ok=True)
        (project / path).write_bytes(body.encode())
    runtime = settings.runtime_root
    held = (
        copies.in_project(project, runtime, copies.FOLDER)
        if place == "project"
        else copies.folder(runtime)
    ) / AGENT
    for folder, files in ((held / "base", base), (held / "tree", tree)):
        for path, body in files.items():
            (folder / path).parent.mkdir(parents=True, exist_ok=True)
            (folder / path).write_bytes(body.encode())
    digests = {path: hashlib.sha256(body.encode()).hexdigest() for path, body in base.items()}
    said = {"files": digests, "joined": {}, "git": False, "left": [], "secret_held": [*secret_held]}
    (held / "base.json").write_text(json.dumps(said), encoding="utf-8")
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
        s.add(
            Agent(
                id=AGENT,
                run_id="r",
                role_name="Coder",
                name="Coder",
                tools=["write_file"],
                depth=1,
                status="completed",
                copy={
                    "state": "own",
                    "tree": str(held / "tree"),
                    **({"parts": {str(held / "tree"): part}} if part else {}),
                },
            )
        )
        s.flush()
        s.add(
            ToolCall(
                id="t",
                run_id="r",
                agent_id=AGENT,
                message_id="m",
                seq=1,
                provider_call_id="w",
                name="write_file",
                arguments="{}",
                status="succeeded",
            )
        )
        s.flush()
        for n, path in enumerate(recorded):
            after = tree.get(path, "new\n" if path == "new.txt" else "")
            s.add(
                FileChange(
                    id="f" if path == "new.txt" else f"f{n}",
                    run_id="r",
                    agent_id=AGENT,
                    tool_call_id="t",
                    path=path,
                    kind="modify" if path in base else "create",
                    after_content=after,
                    after_sha=hashlib.sha256(after.encode()).hexdigest(),
                    status="in_copy",
                )
            )
        shown = [
            {"path": path, "kind": "changed" if path in base else "new", "state": "ready"}
            for path in tree
            if tree[path] != base.get(path)
        ]
        s.add(
            Merge(
                run_id="r",
                agent_id=AGENT,
                status="interrupted",
                kept_in=str(held / "tree"),
                files=[{**one, "diff": None, "note": None} for one in shown],
            )
        )
        s.commit()
    return held


def upgraded(settings, monkeypatch):
    """The app started again on the old records - in a new process: no project known yet."""
    monkeypatch.setattr(copies, "_PROJECTS", {})
    client = TestClient(create_app(settings), base_url="http://127.0.0.1:8790")
    client.headers["Origin"] = ORIGIN
    return client


def card_of(client):
    (card,) = client.get("/api/conversations/c").json()["merges"]
    return card


def card_of_id(client, merge_id):
    (card,) = [
        m for m in client.get("/api/conversations/c").json()["merges"] if m["id"] == merge_id
    ]
    return card


def files(card):
    return {one["path"]: one["state"] for one in card["files"]}


def read(project, path):
    return (project / path).read_bytes().decode()


@pytest.mark.parametrize("place", ["project", "runtime"])
@pytest.mark.parametrize("decision", ["approve", "reject"])
def test_an_old_kept_copy_is_still_taken_or_discarded_after_the_upgrade(
    settings, project_dir, monkeypatch, place, decision
):
    held = old_card(settings, project_dir, place)
    with upgraded(settings, monkeypatch) as client:
        card = card_of(client)
        assert card["status"] == "kept" and card["kept_in"] == str(held / "tree")
        assert files(card) == {"a.txt": "ready", "new.txt": "ready"}
        said = client.post(f"/api/merges/{card['id']}/{decision}")
        assert said.status_code == 200, said.text
        if decision == "approve":
            assert said.json()["status"] == "applied"
            assert (read(project_dir, "a.txt"), read(project_dir, "new.txt")) == ("ONE\n", "new\n")
        else:
            assert said.json()["status"] == "rejected"
            assert read(project_dir, "a.txt") == "one\n" and not (project_dir / "new.txt").exists()
        assert not held.exists()  # (decided: its folder is done with)
        assert read(project_dir, "hello.py") == "print('hi')\n"


@pytest.mark.parametrize("decision", ["approve", "reject"])
def test_an_old_part_copys_card_is_still_taken_or_discarded_after_the_upgrade(
    settings, project_dir, monkeypatch, decision
):
    # (K2: no part copy is made any more - a part's agent works on a branch of the whole project.
    # A copy of core/ alone an older KOLONİ kept: the record's part still holds it to that part - a
    # file a command made in another part's folder there is shown, never taken; a file of another
    # part its note names - not in its tree - is no deletion.)
    base = {"a.txt": "one\n", "core/c.py": "c\n", "web/w.txt": "theirs\n"}
    tree = {"a.txt": "one\n", "core/c.py": "C\n", "core/new.py": "n\n", "web/made.py": "x\n"}
    held = old_card(settings, project_dir, "runtime", tree, base=base, part="core/")
    with upgraded(settings, monkeypatch) as client:
        card = card_of(client)
        assert card["status"] == "kept" and card["kept_in"] == str(held / "tree")
        assert files(card) == {
            "core/c.py": "ready",
            "core/new.py": "ready",
            "web/made.py": "left_out",
        }
        said = client.post(f"/api/merges/{card['id']}/{decision}")
        assert said.status_code == 200, said.text
        taken = decision == "approve"
        # (taken, the file it did not take keeps the card and its folder, as 0.1.13 left it)
        assert said.json()["status"] == ("kept" if taken else "rejected")
        assert held.exists() is taken
        assert read(project_dir, "core/c.py") == ("C\n" if taken else "c\n")
        assert (project_dir / "core" / "new.py").exists() is taken
        assert not (project_dir / "web" / "made.py").exists()
        assert read(project_dir, "web/w.txt") == "theirs\n"  # (another part's: never a deletion)


def test_an_old_kept_copy_never_writes_over_a_file_changed_in_the_project_since(
    settings, project_dir, monkeypatch
):
    held = old_card(settings, project_dir)
    (project_dir / "a.txt").write_bytes(b"THE USER'S OWN\n")  # (after 0.1.13)
    with upgraded(settings, monkeypatch) as client:
        card = card_of(client)
        assert card["status"] == "kept" and files(card)["new.txt"] == "ready"
        assert files(card)["a.txt"] != "ready"
        client.post(f"/api/merges/{card['id']}/approve")
        assert read(project_dir, "a.txt") == "THE USER'S OWN\n"
        assert (held / "tree" / "a.txt").read_bytes().decode() == "ONE\n"  # (kept)
        assert client.post(f"/api/merges/{card['id']}/reject").status_code == 200
        assert not held.exists() and read(project_dir, "a.txt") == "THE USER'S OWN\n"


def test_take_in_all_on_an_old_card_writes_what_is_unchanged_and_leaves_the_other(
    settings, project_dir, monkeypatch
):
    held = old_card(settings, project_dir)
    (project_dir / "a.txt").write_bytes(b"THE USER'S OWN\n")
    with upgraded(settings, monkeypatch) as client:
        card = card_of(client)
        said = client.post(f"/api/merges/{card['id']}/approve")
        assert said.status_code == 200, said.text
        assert read(project_dir, "new.txt") == "new\n"
        assert read(project_dir, "a.txt") == "THE USER'S OWN\n" and held.exists()


def test_an_old_kept_copy_whose_folder_is_gone_says_so_and_deletes_nothing(
    settings, project_dir, monkeypatch
):
    held = old_card(settings, project_dir)
    shutil.rmtree(held)  # (deleted by hand, or by a cleaner, before the upgrade)
    with upgraded(settings, monkeypatch) as client:
        card = card_of(client)
        assert card["status"] == "discarded" and card["kept_in"] is None
        assert {one["state"] for one in card["files"]} == {"refused"}
        assert all(
            "the folder its files were kept in is gone" in one["note"] for one in card["files"]
        )
    assert sorted(one.name for one in project_dir.iterdir()) == [".koloni", "a.txt", "hello.py"]
    assert (
        read(project_dir, "a.txt") == "one\n" and read(project_dir, "hello.py") == "print('hi')\n"
    )


def test_an_old_copys_held_secret_is_still_not_given(settings, project_dir, monkeypatch):
    # (0.1.13 wrote down the paths a copy held back for a secret given in its turn: `secret_held`)
    tree = {**TREE, "cfg.py": "KEY = 'made-up-old-value-5501'\n"}
    old_card(settings, project_dir, tree=tree, secret_held=("cfg.py",))
    with upgraded(settings, monkeypatch) as client:
        card = card_of(client)
        assert files(card)["cfg.py"] == "refused"
        (cfg,) = [one for one in card["files"] if one["path"] == "cfg.py"]
        assert cfg["note"] == SECRET_IN_COPY and cfg["diff"] is None
        client.post(f"/api/merges/{card['id']}/approve")
        assert read(project_dir, "a.txt") == "ONE\n"  # (the rest goes in)
        assert not (project_dir / "cfg.py").exists()
        with client.app.state.session_factory() as session:
            paths = session.scalars(select(FileChange.path).where(FileChange.status == "applied"))
            assert "cfg.py" not in set(paths)


# --- a waiting branch's card (made by today's runner: that path stays) ------------------------
# (One whose worktree is there merges after a restart: `test_take_in_branch.py`'s
# `test_the_same_merge_works_after_a_restart`, a module with take_in on.)


def _writable(func, path, _exc):
    os.chmod(path, stat.S_IWRITE)  # (git writes its objects read-only)
    func(path)


@needs_git
def test_a_waiting_branch_whose_worktree_is_gone_still_merges_from_its_ref(
    make_client, wait_run, project_dir
):
    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    (merge,) = snap["merges"]
    client.__exit__(None, None, None)
    shutil.rmtree(os.path.dirname(merge["kept_in"]), onexc=_writable)  # (deleted by hand)
    client, _model = make_client({})
    client.headers["Origin"] = ORIGIN
    (kept,) = client.get(f"/api/conversations/{cid}").json()["merges"]
    assert kept["status"] == "kept", kept
    done = client.post(f"/api/merges/{merge['id']}/approve")
    assert done.status_code == 200, done.text
    assert lines(project_dir)[1] == "TWO-agent"


@needs_git
def test_a_branch_whose_commit_was_refused_stays_a_branch_card(
    make_client, wait_run, project_dir, monkeypatch
):
    from app import git
    from app.agent import AgentRunner

    async def refused(self, owner, copy):
        raise git.Refused("a hook said no")

    monkeypatch.setattr(AgentRunner, "_branch_ready", refused)
    _client, _cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    (merge,) = snap["merges"]
    assert (merge["taken"] or {}).get("waits") is True, merge
    assert (merge["branch"] or {}).get("name") == "koloni/two", merge


@needs_git
def test_a_branch_in_the_way_of_an_old_cards_take_in_names_it_and_merges_after_its_commit(
    settings, project_dir, monkeypatch
):
    """`TAKEN_IN_FIRST` (moved from test_branch_snapshot, K3a): an old card's Take in all writes the
    project's a.txt, not committed; an agent of the next turn, on its branch, changes that very
    line - its kept card names the Take in in the way and asks; after the user's commit its Merge
    goes in."""
    from app.agent import BRANCH_ON_YOURS, TAKEN_IN_FIRST
    from app.shapes.schemas import COMMIT_GONE_ON_CARD
    from tests.fakes import ScriptedModel
    from tests.test_spawn import call, step
    from tests.test_take_in_scenarios import LONG, edit, git, repository

    empty = project_dir.parent / "gitconfig"
    empty.write_text("")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for path, body in BASE.items():
        (project_dir / path).write_bytes(body.encode())
    repository(project_dir)
    old_card(settings, project_dir)
    monkeypatch.setattr(copies, "_PROJECTS", {})
    model = ScriptedModel(
        {
            "Lead": [step(call("spawn_agent", {"role": "Coder", "task": "b"}, "s")), text("ok")],
            "Coder": [step(edit("ONE", "ONE-b", path="a.txt")), text("B done")],
        }
    )
    with TestClient(create_app(settings, model=model), base_url="http://127.0.0.1:8790") as client:
        client.headers["Origin"] = ORIGIN
        old = card_of(client)
        taken = client.post(f"/api/merges/{old['id']}/approve")
        assert taken.status_code == 200 and taken.json()["status"] == "applied", taken.text
        assert read(project_dir, "a.txt") == "ONE\n"  # (in the folder, not committed)
        settings_of_chat = {"permission_mode": "full_auto", "spawn_approval": "never"}
        assert client.patch("/api/conversations/c", json=settings_of_chat).status_code == 200
        client.post("/api/conversations/c/messages", json={"content": "go"})
        from tests.test_parallel import until

        snap = until(
            client,
            "c",
            lambda s: [m["status"] for m in s["merges"]] == ["applied", "kept"],
            timeout=LONG,
        )
        merge = snap["merges"][1]
        assert merge["branch"]["dirty"] == ["a.txt"], merge["branch"]
        # (its branch began from the folder with the Take in in it: the agent changed that)
        assert merge["branch"]["note"] == BRANCH_ON_YOURS.format(files="a.txt")
        said = TAKEN_IN_FIRST.format(files="a.txt", name="Coder")
        assert merge["branch"]["taken_in"] == said, merge["branch"]
        # (An old card - from before 0.2.0 - whose commit was offered and never made: read as not
        # offered, with why; its commit refused; the branch behind it told the same true sentence.)
        with client.app.state.session_factory() as session:
            session.get_one(Merge, old["id"]).commit = {
                "state": "offered",
                "message": "Coder: old",
                "sha": None,
            }
            session.commit()
        shown = card_of_id(client, old["id"])
        assert shown["commit"]["state"] == "not_offered", shown["commit"]
        assert shown["commit"]["message"] == COMMIT_GONE_ON_CARD
        refused = client.post(f"/api/merges/{old['id']}/commit", json={"message": "take it"})
        assert refused.status_code in (404, 405), refused.text  # (no commit step since 0.2.0)
        assert client.app.state.runner._taken_in("p", ["a.txt"]) == said
        git(project_dir, "add", "-A")
        git(project_dir, "commit", "-qm", "the Take in")
        done = client.post(f"/api/merges/{merge['id']}/approve")
        assert done.status_code == 200 and done.json()["status"] == "applied", done.text
        assert read(project_dir, "a.txt") == "ONE-b\n"


# --- K3a piece 3: what an old card's Take in all keeps after the plain take-in goes (A.3: only
# where both sides are still as shown) - re-homed from tests of 0.1.13's own kept copies


def shown_of(card):
    return {f["path"]: f["shown"] for f in card["files"] if f["state"] == "ready"}


def test_an_old_cards_file_changed_after_it_was_shown_is_shown_again_not_taken(
    settings, project_dir, monkeypatch
):
    """(From test_take_in's `..._kept_copys_file_that_moved_since_its_card_is_shown_again_not_taken`,
    whole files: an old card is never merged line by line.)"""
    old_card(settings, project_dir)
    with upgraded(settings, monkeypatch) as client:
        card = card_of(client)
        assert files(card)["a.txt"] == "ready"
        (project_dir / "a.txt").write_bytes(b"THE USER'S, SINCE THE CARD\n")
        said = client.post(f"/api/merges/{card['id']}/approve")
        assert said.status_code == 409 and said.json()["detail"].startswith("a.txt changed")
        card = card_of(client)
        assert card["status"] == "kept" and files(card)["a.txt"] == "conflict"
        assert read(project_dir, "a.txt") == "THE USER'S, SINCE THE CARD\n"


def test_an_old_cards_file_that_moved_from_what_the_page_showed_is_not_written_over(
    settings, project_dir, monkeypatch
):
    """(The "moved since it was shown" half of test_take_in's
    `..._nothing_of_a_kept_card_is_taken_once_a_file_of_it_moved_since`: the page sends what it
    showed. Its all-or-none half is not kept: K3b's Take in all writes the files still as shown -
    `test_take_in_all_on_an_old_card_writes_what_is_unchanged_and_leaves_the_other`.)"""
    old_card(settings, project_dir)
    with upgraded(settings, monkeypatch) as client:
        card = card_of(client)
        shown = shown_of(card)
        (project_dir / "a.txt").write_bytes(b"mine\n")
        said = client.post(f"/api/merges/{card['id']}/approve", json={"shown": shown})
        assert said.status_code == 409 and said.json()["detail"].startswith("a.txt changed")
        assert read(project_dir, "a.txt") == "mine\n"
        assert card_of(client)["status"] == "kept"


def test_an_old_cards_file_the_project_keeps_rewriting_is_never_written_over(
    settings, project_dir, monkeypatch
):
    """(The first half of test_take_in's `..._kept_cards_file_the_project_keeps_rewriting_...`:
    each Take in all looks again; its side choice that followed goes with the plain take-in. K3b-2:
    the file shown as a conflict is never taken, however it moves - the next Take in all takes the
    rest, and the card keeps it for the user to copy by hand.)"""
    old_card(settings, project_dir)
    with upgraded(settings, monkeypatch) as client:
        card = card_of(client)
        (project_dir / "a.txt").write_bytes(b"v1\n")
        assert client.post(f"/api/merges/{card['id']}/approve").status_code == 409
        assert files(card_of(client))["a.txt"] == "conflict"
        (project_dir / "a.txt").write_bytes(b"v2\n")  # and again
        assert client.post(f"/api/merges/{card['id']}/approve").status_code == 200
        assert read(project_dir, "a.txt") == "v2\n" and card_of(client)["status"] == "kept"
        assert read(project_dir, "new.txt") == "new\n"


def test_an_old_cards_take_in_all_with_a_file_that_cannot_be_written_takes_the_rest_and_keeps_the_card(
    settings, project_dir, monkeypatch
):
    """K3b-2 (plan §2.5): one file that cannot be written says why; the rest goes in, and the card
    and its folder stay for it."""
    from app.agent import AgentRunner

    real = AgentRunner._apply_file

    def apply_file(self, ctx, copy, ws, path, *more):
        return (
            "could not be written: held open"
            if path == "a.txt"
            else real(self, ctx, copy, ws, path, *more)
        )

    held = old_card(settings, project_dir)
    monkeypatch.setattr(AgentRunner, "_apply_file", apply_file)
    with upgraded(settings, monkeypatch) as client:
        card = card_of(client)
        said = client.post(f"/api/merges/{card['id']}/approve")
        assert said.status_code == 200, said.text
        assert said.json()["status"] == "kept" and held.exists()
        assert read(project_dir, "new.txt") == "new\n" and read(project_dir, "a.txt") == "one\n"
        (a,) = [one for one in said.json()["files"] if one["path"] == "a.txt"]
        assert a["state"] == "ready" and a["note"] == "could not be written: held open"
        assert files(said.json())["new.txt"] == "applied"


@needs_git
def test_git_files_planted_in_a_project_run_nothing_when_an_old_cards_work_is_taken(
    settings, project_dir, monkeypatch, tmp_path
):
    """(Re-homed from the parked take-in test `test_git_files_an_agent_plants_in_a_project_run_
    nothing_when_its_work_is_taken`, K3b-2: the plain take-in that went with it is gone; an old
    card's Take in all writes each file with no git, whatever a folder with no repository holds.)"""
    from tests.test_take_in import PLANTED_RAN, planted

    old_card(settings, project_dir, "runtime")
    shutil.copytree(planted(tmp_path), project_dir, dirs_exist_ok=True)
    with upgraded(settings, monkeypatch) as client:
        card = card_of(client)
        said = client.post(f"/api/merges/{card['id']}/approve")
        assert said.status_code == 200 and said.json()["status"] == "applied", said.text
        assert (read(project_dir, "a.txt"), read(project_dir, "new.txt")) == ("ONE\n", "new\n")
    assert (project_dir / "HEAD").exists() and not (project_dir / PLANTED_RAN).exists()


@needs_git
@pytest.mark.skipif(os.name != "nt", reason="a batch file is Windows' own")
def test_where_git_is_a_batch_file_an_old_cards_take_in_all_runs_nothing_of_it(
    settings, project_dir, monkeypatch, tmp_path
):
    """(Re-homed from the parked take-in test `test_where_git_is_a_batch_file_a_file_is_asked_
    about_whole_and_no_commit_is_offered`, K3b-2: `git.cmd` first on PATH is not git - an old
    card's Take in all goes on as where there is no git, and nothing is made in the project.)"""
    from tests.test_take_in_scenarios import git, repository

    for path, body in BASE.items():
        (project_dir / path).write_bytes(body.encode())
    repository(project_dir)
    old_card(settings, project_dir, "runtime")
    where = tmp_path / "wrapper"
    where.mkdir()
    (where / "git.cmd").write_text(f'@"{shutil.which("git")}" %*\r\n', encoding="utf-8")
    monkeypatch.setenv("PATH", str(where) + os.pathsep + os.environ["PATH"])
    with upgraded(settings, monkeypatch) as client:
        card = card_of(client)
        said = client.post(f"/api/merges/{card['id']}/approve")
        assert said.status_code == 200 and said.json()["status"] == "applied", said.text
        assert said.json()["commit"] is None
    assert read(project_dir, "a.txt") == "ONE\n"
    assert sorted(one.name for one in project_dir.iterdir() if one.is_dir()) == [".git"]
    assert git(project_dir, "log", "--format=%s") == "as it was"


@pytest.mark.parametrize(
    "body",
    [
        {"files": []},
        {"files": ["c.txt"]},
        {"files": ["new.txt"]},
        {"choices": {"a.txt": "agent"}},
    ],
)
def test_files_or_choices_sent_to_an_old_card_are_refused_not_ignored(
    settings, project_dir, monkeypatch, body
):
    """K3b-2 (C6): an old card is Take in all / Discard - `files` (from test_take_in_some's
    `test_files_that_are_not_the_cards_to_take_are_refused_not_ignored`) and `choices` sent with a
    Take in are a 422, and nothing is taken."""
    held = old_card(settings, project_dir)
    with upgraded(settings, monkeypatch) as client:
        card = card_of(client)
        refused = client.post(
            f"/api/merges/{card['id']}/approve", json={**body, "shown": shown_of(card)}
        )
        assert refused.status_code == 422, refused.text
        assert read(project_dir, "a.txt") == "one\n" and not (project_dir / "new.txt").exists()
        assert card_of(client)["status"] == "kept" and held.exists()


def test_an_old_rows_merged_file_and_joined_note_are_read_and_never_written(
    settings, project_dir, monkeypatch
):
    """K3b-2: a 0.1.13 card whose row says a file both sides changed went together ("merged", its
    `taken_sides`), its `base.json` naming it in "joined", its commit "offered": the app starts on
    it, Take in all writes the ready file alone - the "merged" one is the user's to copy by hand -
    and the card keeps its folder."""
    held = old_card(settings, project_dir)
    note = held / "base.json"
    said = json.loads(note.read_text(encoding="utf-8"))
    note.write_text(json.dumps({**said, "joined": {"a.txt": "0" * 64}}), encoding="utf-8")

    def as_0113(session):
        merge = session.scalars(select(Merge)).one()
        merge.files = [
            {**one, "state": "merged", "taken_sides": ["x", "y"]} if one["path"] == "a.txt" else one
            for one in merge.files
        ]
        merge.commit = {"state": "offered", "message": "Coder: old", "sha": None}
        session.commit()

    with make_session_factory(make_engine(settings.db_path))() as session:
        as_0113(session)
    with upgraded(settings, monkeypatch) as client:
        card = card_of(
            client
        )  # (the start looks at the folder again: the row is read, then made anew)
        with client.app.state.session_factory() as session:
            as_0113(session)  # (as a row the start could not look at again keeps it)
        said = client.post(f"/api/merges/{card['id']}/approve")
        assert said.status_code == 200, said.text
        assert said.json()["status"] == "kept" and held.exists()
        assert said.json()["commit"]["state"] == "not_offered"
        assert read(project_dir, "new.txt") == "new\n" and read(project_dir, "a.txt") == "one\n"


def test_an_old_cards_stored_check_is_still_shown(settings, project_dir, monkeypatch):
    """K4 (0.2.0): no check runs before a take-in any more, but a card from 0.1.13 that stored
    one still shows it as it was - and a development build's `taken` with `although` / `tests`
    loads as a plain take-in, those keys dropped."""
    old_card(settings, project_dir)
    check = {
        "command": "python -m pytest -q tests/test_a.py",
        "state": "failed",
        "exit_code": 1,
        "output": "1 failed",
        "note": None,
        "stale": False,
    }
    taken = {"waits": True, "although": "fine", "tests": "failed", "moved": "a.py (1 new commit)"}
    with make_session_factory(make_engine(settings.db_path))() as s:
        merge = s.scalars(select(Merge)).one()
        merge.check, merge.taken = check, taken
        s.commit()
    with upgraded(settings, monkeypatch) as client:
        card = card_of(client)
        assert card["check"]["command"] == check["command"]
        assert (card["check"]["state"], card["check"]["exit_code"]) == ("failed", 1)
        assert card["check"]["output"] == "1 failed"
        assert card["taken"] == {"waits": True, "by": None, "said": None}


def test_a_candidates_copy_left_before_the_upgrade_stays_on_disk_with_no_card(
    settings, project_dir, monkeypatch
):
    # (A recipe's candidate no pick took in, before 0.2.1: `left` on its agent's record, no card.
    # Its work is nowhere else - the restart's sweep keeps its folder and makes no card of it.)
    held = old_card(settings, project_dir, "runtime")
    with make_session_factory(make_engine(settings.db_path))() as s:
        s.execute(Merge.__table__.delete())
        agent = s.get_one(Agent, AGENT)
        agent.copy = {**agent.copy, "left": str(held / "tree")}
        s.commit()
    with upgraded(settings, monkeypatch) as client:
        assert client.get("/api/conversations/c").json()["merges"] == []
    assert read(held / "tree", "a.txt") == "ONE\n" and read(held / "tree", "new.txt") == "new\n"
