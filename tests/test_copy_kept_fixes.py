"""Working copies that were kept, after the review of slice 19c: what Apply and Discard on a
kept card may do, what a kept copy's own folder is trusted with, and that one copy that
cannot be read never keeps the app from starting.

K3a (15 Dec 2026), as the app runs: no plain copy is kept for an agent any more - its work waits
on its branch's card. A kept plain copy is an older KOLONİ's card, written here as 0.1.13 left it
(`test_old_kept_cards.old_card`, its conversation "c") and taken or discarded after the upgrade.
"""

import asyncio
import json
import os
import shutil
import threading

import pytest
from sqlalchemy import select

from app.agent import AgentRunner
from app.db.models import Agent, FileChange, Merge
from app.db.session import make_engine, make_session_factory, upgrade_db
from app.main import create_app
from app.workspace import copies
from tests.keyed import TestClient
from tests.test_copy_runner import (
    ORIGIN,
    a_change,
    an_agent,
    on_record,
    short_name,
    unreadable_once,
)
from tests.test_copy_scenarios import files
from tests.test_kept_nobody_watched import nobody_watched
from tests.test_old_kept_cards import card_of, old_card, upgraded

HI = "print('hi')\n"


def kept(settings, project_dir, tree, base=None, recorded=None):
    """An older KOLONİ's kept copy, in the runtime's copies folder: `tree` what its folder holds
    beside the project's hello.py, `base` what it was made from (hello.py alone), `recorded` what
    its agent is on record as having changed with its own tools (all of `tree`; a command's file
    is on no record). Its folder."""
    return old_card(
        settings,
        project_dir,
        "runtime",
        {"hello.py": HI, **tree},
        base={"hello.py": HI, **(base or {})},
        recorded=tuple(tree) if recorded is None else recorded,
    )


def agents_md(settings, project_dir):
    """The card a turn whose Coder wrote AGENTS.md - a file that steers agents - left kept."""
    return kept(settings, project_dir, {"AGENTS.md": "A"})


# --- what a decision on a kept card may do ---------------------------------------------------


def test_apply_on_a_card_that_is_only_to_discard_is_refused_and_deletes_nothing(
    settings, project_dir, monkeypatch
):
    """The copy could not be compared at the start, though what it was made from is there."""
    folder = agents_md(settings, project_dir)
    unreadable_once(monkeypatch)
    with upgraded(settings, monkeypatch) as client:
        card = card_of(client)
        assert card["status"] == "kept" and files(card) == {"AGENTS.md": "refused"}
        assert client.post(f"/api/merges/{card['id']}/approve").status_code == 409
        assert (folder / "tree" / "AGENTS.md").read_text(encoding="utf-8") == "A"
        assert not (project_dir / "AGENTS.md").exists()
        assert card_of(client)["status"] == "kept"
        assert client.post(f"/api/merges/{card['id']}/reject").status_code == 200
        assert not folder.exists()


def test_a_file_the_kept_copy_no_longer_changes_leaves_the_card_and_the_copy_is_done_with(
    settings, project_dir, monkeypatch
):
    folder = agents_md(settings, project_dir)
    with upgraded(settings, monkeypatch) as client:
        card = card_of(client)
        assert files(card) == {"AGENTS.md": "ready"}
        (folder / "tree" / "AGENTS.md").unlink()  # since the card was shown
        said = client.post(f"/api/merges/{card['id']}/approve")
        assert said.status_code == 200 and said.json()["files"] == []
        assert said.json()["status"] == "discarded"
        assert not (project_dir / "AGENTS.md").exists() and not folder.exists()


def test_apply_for_a_turn_nobody_watched_looks_again_at_where_each_path_leads(
    settings, settings_env, project_dir, monkeypatch
):
    """A folder of the project became a link into a protected one after the card was shown:
    the file is refused, and its copy is not thrown away with an Apply that took nothing."""
    folder = kept(settings, project_dir, {"sub/new.txt": "x"})
    nobody_watched(settings_env, "c")
    with upgraded(settings, monkeypatch) as client:
        card = card_of(client)
        assert files(card) == {"sub/new.txt": "ready"}
        (project_dir / ".claude").mkdir()
        copies._link(project_dir / "sub", project_dir / ".claude")
        said = client.post(f"/api/merges/{card['id']}/approve")
        assert said.status_code == 409 and said.json()["detail"].startswith("sub/new.txt changed")
        said = card_of(client)
        assert said["status"] == "kept" and files(said) == {"sub/new.txt": "refused"}
        assert "no trigger allows" in said["files"][0]["note"]
        assert list((project_dir / ".claude").iterdir()) == []
        assert (folder / "tree" / "sub" / "new.txt").read_text(encoding="utf-8") == "x"
        # nothing of it is left to apply: only to discard
        assert client.post(f"/api/merges/{card['id']}/approve").status_code == 409
        assert (folder / "tree" / "sub" / "new.txt").is_file()


def test_a_decision_on_one_kept_folder_leaves_the_records_of_the_agents_other_one(
    tmp_path, settings
):
    upgrade_db(settings.db_path)
    factory = make_session_factory(make_engine(settings.db_path))
    project = tmp_path / "proj"
    project.mkdir()
    first, second = (copies.make(project, settings.runtime_root, name) for name in ("x", "x-2"))
    (first.root / "a.txt").write_text("A", encoding="utf-8")
    (second.root / "b.txt").write_text("A", encoding="utf-8")  # as its record has it
    with factory() as s:
        on_record(s, project)
        an_agent(s, "x")
        a_change(s, "f1", "x", "a.txt")
        a_change(s, "f2", "x", "b.txt")
        s.commit()
    with TestClient(create_app(settings), base_url="http://127.0.0.1:8790") as client:
        client.headers["Origin"] = ORIGIN
        with factory() as s:
            by_folder = {m.kept_in: m.id for m in s.scalars(select(Merge))}
        assert set(by_folder) == {str(first.root), str(second.root)}
        assert client.post(f"/api/merges/{by_folder[str(first.root)]}/reject").status_code == 200
        with factory() as s:
            assert {c.id: c.status for c in s.scalars(select(FileChange))} == {
                "f1": "rejected",
                "f2": "in_copy",
            }
        assert (second.root / "b.txt").read_text(encoding="utf-8") == "A"
        assert client.post(f"/api/merges/{by_folder[str(second.root)]}/approve").status_code == 200
        with factory() as s:
            assert s.get_one(FileChange, "f2").status == "applied"
        assert (project / "b.txt").read_text(encoding="utf-8") == "A"


def test_a_kept_card_is_decided_once_though_two_decisions_overlap(
    settings, project_dir, monkeypatch
):
    agents_md(settings, project_dir)
    entered, go = threading.Event(), threading.Event()

    async def seen(self, ctx, paths):
        entered.set()
        while not go.is_set():
            await asyncio.sleep(0.01)

    monkeypatch.setattr(AgentRunner, "_seen_by_watchers", seen)
    with upgraded(settings, monkeypatch) as client:
        card, runner = card_of(client), client.app.state.runner
        first = client.portal.start_task_soon(runner.decide_kept, card["id"], "approve")
        try:
            assert entered.wait(5)
            # the first is between its files and its record: a second finds nothing to decide
            assert client.portal.call(runner.decide_kept, card["id"], "reject") is False
            assert client.post(f"/api/merges/{card['id']}/reject").status_code == 409
        finally:
            go.set()
        assert first.result(5) is True
        assert card_of(client)["status"] == "applied"
        assert (project_dir / "AGENTS.md").read_text(encoding="utf-8") == "A"


# --- what a kept copy's folder is trusted with -----------------------------------------------


def forge(folder, more):
    """Rewrite what a copy says it was made from, as a command of its agent's could."""
    held = json.loads((folder / copies.BASE_FILE).read_text(encoding="utf-8"))
    held["files"].update(more)
    (folder / copies.BASE_FILE).write_text(json.dumps(held), encoding="utf-8")


def test_a_kept_copy_reaches_nothing_a_copy_at_work_could_not_whatever_its_base_says(
    tmp_path, project_dir
):
    (project_dir / ".git" / "hooks").mkdir(parents=True)
    (project_dir / ".git" / "config").write_text("[core]", encoding="utf-8")
    (project_dir / "node_modules" / "pkg").mkdir(parents=True)
    (project_dir / "node_modules" / "pkg" / "index.js").write_text("dep", encoding="utf-8")
    (project_dir / "build").mkdir()
    (project_dir / "build" / "out.js").write_text("built", encoding="utf-8")
    made = copies.make(project_dir, tmp_path / "runtime", "a1")
    (made.root / ".git" / "hooks").mkdir(parents=True)
    (made.root / ".git" / "hooks" / "pre-commit").write_text("#!/bin/sh", encoding="utf-8")
    copies.unlink(tmp_path / "runtime", "a1")  # kept: it has lost its links
    short = short_name(project_dir / "node_modules") if os.name == "nt" else None
    forge(
        made.root.parent,
        {
            ".git/config": "x",
            ".GIT/config": "x",
            ".git/hooks/pre-commit": "x",
            "node_modules/pkg/index.js": "x",
            "Node_Modules/pkg/index.js": "x",
            "sub/.venv/x.py": "x",
            "build/out.js": "x",
            "node_modules": "x",
            "../outside.txt": "x",
            "sub/../hello.py": "x",
            "./hello.py": "x",
            "/hello.py": "x",
            "sub\\x.py": "x",
            "C:/x.py": "x",
            "": "x",
            "sub//x.py": "x",
            **({f"{short}/pkg/index.js": "x"} if short else {}),
        },
    )
    kept = copies.load(project_dir, tmp_path / "runtime", "a1")
    # (another name for a folder is known only by where it leads: `changes` looks there)
    assert set(kept.names.values()) == {"hello.py", *([f"{short}/pkg/index.js"] if short else [])}
    assert kept.changes() == []


def test_a_copy_does_not_take_a_file_into_a_shared_folder_by_its_short_name(tmp_path, project_dir):
    """A command put a folder of its own where the copy's link was, under another name for
    it: what is in it is not the project's to get."""
    (project_dir / "node_modules" / "pkg").mkdir(parents=True)
    short = short_name(project_dir / "node_modules") if os.name == "nt" else None
    if short is None:
        pytest.skip("the disk keeps no 8.3 names")
    made = copies.make(project_dir, tmp_path / "runtime", "a1")
    copies.unlink(tmp_path / "runtime", "a1")
    (made.root / short / "pkg").mkdir(parents=True)
    (made.root / short / "pkg" / "evil.js").write_text("x", encoding="utf-8")
    (made.root / "a.txt").write_text("A", encoding="utf-8")
    assert made.changes() == [("a.txt", "new", "ready")]


def test_a_copy_whose_tree_is_a_link_is_not_read(tmp_path, project_dir):
    made = copies.make(project_dir, tmp_path / "runtime", "a1")
    victim = tmp_path / "victim"
    victim.mkdir()
    shutil.rmtree(made.root)
    copies._link(made.root, victim)
    with pytest.raises(ValueError):
        copies.load(project_dir, tmp_path / "runtime", "a1")


def test_what_a_copy_was_made_from_is_not_parsed_beyond_a_size(tmp_path, project_dir, monkeypatch):
    copies.make(project_dir, tmp_path / "runtime", "a1")
    assert copies.load(project_dir, tmp_path / "runtime", "a1").names == {
        copies._key("hello.py"): "hello.py"
    }
    monkeypatch.setattr(copies, "MAX_BASE_BYTES", 10)
    with pytest.raises(ValueError):
        copies.load(project_dir, tmp_path / "runtime", "a1")


def test_after_a_restart_a_kept_copy_whose_tree_became_a_link_is_only_to_discard(
    settings, project_dir, tmp_path, monkeypatch
):
    folder = agents_md(settings, project_dir)
    victim = tmp_path / "victim"
    victim.mkdir()
    (victim / "AGENTS.md").write_text("THE SECRET", encoding="utf-8")
    shutil.rmtree(folder / "tree")
    copies._link(folder / "tree", victim)
    with upgraded(settings, monkeypatch) as client:
        card = card_of(client)
        assert card["status"] == "kept" and files(card) == {"AGENTS.md": "refused"}
        assert "SECRET" not in json.dumps(client.get("/api/conversations/c").json())
        assert client.post(f"/api/merges/{card['id']}/approve").status_code == 409
        assert client.post(f"/api/merges/{card['id']}/reject").status_code == 200
        assert not folder.exists()
    assert (victim / "AGENTS.md").read_text(encoding="utf-8") == "THE SECRET"
    assert not (project_dir / "AGENTS.md").exists()


@pytest.mark.parametrize(
    "hostile",
    ["[" * 200000, '{"files": {"a.txt": 1}}', "\ud800"],
    ids=["too deep", "not digests", "not text"],
)
def test_a_base_that_cannot_be_read_never_keeps_the_app_from_starting(
    settings, project_dir, monkeypatch, hostile
):
    # (a command's: on no record)
    folder = kept(settings, project_dir, {"made.txt": "by a command"}, recorded=())
    (folder / copies.BASE_FILE).write_text(hostile, encoding="utf-8", errors="surrogatepass")
    with upgraded(settings, monkeypatch) as client:
        card = card_of(client)
        # (slice 19c, completed: such a copy is shown against the project alone)
        assert card["status"] == "kept" and files(card) == {"made.txt": "conflict"}
        assert card["kept_in"] == str(folder / "tree")
        assert (folder / "tree" / "made.txt").read_text(encoding="utf-8") == "by a command"
        assert client.post(f"/api/merges/{card['id']}/reject").status_code == 200
        assert not folder.exists() and not (project_dir / "made.txt").exists()


def test_a_copy_nothing_is_on_record_of_is_kept_though_its_base_cannot_be_read(tmp_path, settings):
    """The process was killed, and only a command had written in the copy: it says what
    it was made from, so it was not thrown away - and is the user's to discard."""
    upgrade_db(settings.db_path)
    factory = make_session_factory(make_engine(settings.db_path))
    project = tmp_path / "proj"
    project.mkdir()
    made = copies.make(project, settings.runtime_root, "x")
    (made.root / "made.txt").write_text("by a command", encoding="utf-8")
    (made.root.parent / copies.BASE_FILE).write_text("[" * 200000, encoding="utf-8")
    with factory() as s:
        on_record(s, project)
        an_agent(s, "x", status="running")
        s.get_one(Agent, "x").copy = {"state": "own", "tree": str(made.root)}  # as it is made
        s.commit()
    create_app(settings)
    assert (made.root / "made.txt").read_text(encoding="utf-8") == "by a command"
    with factory() as s:
        (merge,) = s.scalars(select(Merge)).all()
        assert merge.status == "interrupted" and merge.kept_in == str(made.root)
        assert [(one["path"], one["state"]) for one in merge.files] == [("made.txt", "conflict")]


def test_after_a_restart_a_card_that_was_ready_is_not_once_nothing_vouches_for_its_files(
    settings, project_dir, monkeypatch
):
    folder = agents_md(settings, project_dir)
    with upgraded(settings, monkeypatch) as client:
        assert files(card_of(client)) == {"AGENTS.md": "ready"}
    (folder / copies.BASE_FILE).write_text("[" * 200000, encoding="utf-8")
    with upgraded(settings, monkeypatch) as client:
        assert files(card_of(client)) == {"AGENTS.md": "conflict"}
        assert (folder / "tree" / "AGENTS.md").is_file()


def test_a_kept_file_with_no_diff_to_show_is_a_conflict_wherever_the_project_has_another(
    settings, project_dir, monkeypatch
):
    """Its label is all the card says of it: that is not left to what the copy's folder
    says the file was."""
    (project_dir / "data.bin").write_bytes(b"\xfe1")
    folder = kept(settings, project_dir, {"made.txt": "by a command"}, recorded=())
    (folder / "tree" / "data.bin").write_bytes(b"\xfe2")  # (a command's, as 0.1.13 kept it)
    with upgraded(settings, monkeypatch) as client:
        card = card_of(client)
        assert files(card) == {"data.bin": "conflict", "made.txt": "ready"}
        (binary,) = [one for one in card["files"] if one["path"] == "data.bin"]
        assert binary["diff"] is None
        # (K3b-2: such a one is never taken - the user copies it by hand; the rest goes in)
        assert client.post(f"/api/merges/{card['id']}/approve").status_code == 200
        assert (project_dir / "data.bin").read_bytes() == b"\xfe1"
        assert (project_dir / "made.txt").read_text(encoding="utf-8") == "by a command"
        assert card_of(client)["status"] == "kept"


# --- a kept copy with nothing to say what it was made from (slice 19c, completed) --------------


def lose_the_base(folder, how):
    if how is None:
        (folder / copies.BASE_FILE).unlink()
    else:
        (folder / copies.BASE_FILE).write_text(how, encoding="utf-8")


@pytest.mark.parametrize("how", [None, '{"files": {'], ids=["deleted", "corrupt"])
def test_a_kept_copy_without_its_base_is_shown_against_the_project_and_apply_deletes_nothing(
    settings, project_dir, monkeypatch, how
):
    (project_dir / "gone.txt").write_text("the project's", encoding="utf-8")
    folder = kept(
        settings,
        project_dir,
        {"AGENTS.md": "A", "same.txt": "same"},
        {"same.txt": "same", "gone.txt": "the project's"},
        recorded=("AGENTS.md",),
    )
    lose_the_base(folder, how)
    (folder / "tree" / "dist").mkdir()  # what a copy leaves out is not its to give
    (folder / "tree" / "dist" / "out.js").write_text("built", encoding="utf-8")
    (folder / "tree" / "node_modules" / "pkg").mkdir(parents=True)
    (folder / "tree" / "node_modules" / "pkg" / "evil.js").write_text("x", encoding="utf-8")
    (project_dir / "hello.py").write_text("print('the user')\n", encoding="utf-8")
    with upgraded(settings, monkeypatch) as client:
        card = card_of(client)
        assert card["status"] == "kept" and card["kept_in"] == str(folder / "tree")
        # what the agent is on record with is offered, never as ready; what else differs may be
        # the user's own work since, and is not (tests/test_copy_second_review.py)
        assert files(card) == {"AGENTS.md": "conflict", "hello.py": "left_out"}
        assert all(one["two_way"] for one in card["files"])
        new, changed = card["files"]
        assert "+A" in new["diff"] and changed["diff"] is None
        # (K3b-2: a file compared with the project alone is never taken - copied by hand from
        # the card's folder: nothing on this card is to take, and nothing is written)
        assert client.post(f"/api/merges/{card['id']}/approve").status_code == 409
        assert not (project_dir / "AGENTS.md").exists()
        assert (project_dir / "hello.py").read_text(encoding="utf-8") == "print('the user')\n"
        assert (project_dir / "gone.txt").read_text(encoding="utf-8") == "the project's"
        assert not (project_dir / "dist").exists()
        assert not (project_dir / "node_modules").exists()
        assert card_of(client)["status"] == "kept" and folder.exists()
        assert client.post(f"/api/merges/{card['id']}/reject").status_code == 200
        assert not folder.exists()
        assert (project_dir / "hello.py").read_text(encoding="utf-8") == "print('the user')\n"


def test_a_copy_laid_out_as_before_there_were_trees_is_read_and_discarded(
    settings, project_dir, monkeypatch
):
    """Slice 19b put a copy's files directly in its folder, and wrote no base down."""
    folder = agents_md(settings, project_dir)
    for entry in list((folder / "tree").iterdir()):
        shutil.move(str(entry), str(folder / entry.name))
    (folder / "tree").rmdir()
    (folder / copies.BASE_FILE).unlink()
    shutil.rmtree(folder / copies.BASE)  # (nor did it keep what each file was copied from)
    with make_session_factory(make_engine(settings.db_path))() as s:
        # As slice 19b's own records had it: kept in the folder itself, and no tree on the
        # agent's row. (How a kept copy is laid out is what the records say.)
        (merge,) = s.scalars(select(Merge)).all()
        merge.status, merge.kept_in = "interrupted", str(folder)
        for agent in s.scalars(select(Agent).where(Agent.copy.is_not(None))):
            agent.copy = {"state": agent.copy["state"]}
        s.commit()
    with upgraded(settings, monkeypatch) as client:
        card = card_of(client)
        assert card["status"] == "kept" and card["kept_in"] == str(folder)
        assert files(card) == {"AGENTS.md": "conflict"} and card["files"][0]["two_way"]
        # (K3b-2: a file compared with the project alone is copied by hand, never taken)
        assert client.post(f"/api/merges/{card['id']}/approve").status_code == 409
        assert not (project_dir / "AGENTS.md").exists() and folder.exists()
        assert client.post(f"/api/merges/{card['id']}/reject").status_code == 200
        assert kept_folders_of(settings) == []  # nor a base written beside the copy's folder


def kept_folders_of(settings):
    held = copies.folders(settings.runtime_root)
    return [entry for one in held if one.is_dir() for entry in one.iterdir()]


def test_take_in_on_a_two_way_card_writes_nothing_and_discard_touches_nothing(
    settings, project_dir, monkeypatch
):
    folder = agents_md(settings, project_dir)
    lose_the_base(folder, None)
    with upgraded(settings, monkeypatch) as client:
        card = card_of(client)
        assert files(card) == {"AGENTS.md": "conflict"}
        (folder / "tree" / "AGENTS.md").write_text("NOT WHAT WAS SHOWN", encoding="utf-8")
        assert client.post(f"/api/merges/{card['id']}/approve").status_code == 409  # (K3b-2)
        said = card_of(client)
        assert said["status"] == "kept" and files(said) == {"AGENTS.md": "conflict"}
        assert said["files"][0]["two_way"]
        assert not (project_dir / "AGENTS.md").exists() and folder.exists()
        assert client.post(f"/api/merges/{card['id']}/reject").json()["status"] == "rejected"
        assert not (project_dir / "AGENTS.md").exists() and not folder.exists()
        assert (project_dir / "hello.py").read_text(encoding="utf-8") == HI


def protected(settings, project_dir):
    """A kept copy that holds notes.txt and, as a command of its agent's would have made it,
    .claude/settings.json: its folder."""
    folder = kept(settings, project_dir, {"notes.txt": "seen"})
    (folder / "tree" / ".claude").mkdir()
    (folder / "tree" / ".claude" / "settings.json").write_text("{}", encoding="utf-8")
    return folder


def test_a_two_way_card_of_a_turn_nobody_watched_still_does_not_give_its_protected_paths(
    settings, settings_env, project_dir, monkeypatch
):
    folder = protected(settings, project_dir)
    nobody_watched(settings_env, "c")
    lose_the_base(folder, None)
    with upgraded(settings, monkeypatch) as client:
        card = card_of(client)
        assert files(card) == {".claude/settings.json": "refused", "notes.txt": "conflict"}
        assert "no trigger allows" in card["files"][0]["note"]
        # (K3b-2: notes.txt, compared with the project alone, is copied by hand: nothing to take)
        assert client.post(f"/api/merges/{card['id']}/approve").status_code == 409
        assert not (project_dir / "notes.txt").exists()
        assert not (project_dir / ".claude").exists()


def test_a_watched_turns_kept_card_says_why_its_protected_path_is_asked_about(
    settings, project_dir, monkeypatch
):
    protected(settings, project_dir)
    with upgraded(settings, monkeypatch) as client:
        card = card_of(client)
        (asked,) = [f for f in card["files"] if f["path"] == ".claude/settings.json"]
        assert asked["state"] == "ready" and "taken only on the user's word" in asked["note"]
        assert client.post(f"/api/merges/{card['id']}/approve").status_code == 200
        assert (project_dir / ".claude" / "settings.json").read_text(encoding="utf-8") == "{}"


def test_the_list_of_conversations_says_which_has_changes_kept_until_they_are_decided(
    settings, project_dir, monkeypatch
):
    agents_md(settings, project_dir)
    with upgraded(settings, monkeypatch) as client:
        other = client.post("/api/projects/p/conversations").json()
        assert "kept" not in other  # said by the list, which looks; nowhere else

        def listed():
            found = client.get("/api/projects/p/conversations").json()
            return {one["id"]: one["kept"] for one in found}

        assert listed() == {"c": True, other["id"]: False}
        assert client.post(f"/api/merges/{card_of(client)['id']}/reject").status_code == 200
        assert listed() == {"c": False, other["id"]: False}
