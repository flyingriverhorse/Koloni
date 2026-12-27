"""Settings › Your data, Discard all (27 Dec 2026): the kept copies the user was asked about go, each
as its own Discard discards it; one at work, being decided or refused stays with why, and no other is
touched."""

import asyncio
import os
import shutil
import threading
from pathlib import Path

import pytest
from fastapi import HTTPException

from app import git as app_git
from app.agent import AgentRunner
from app.api import merges
from app.db.models import Agent, Merge, now
from app.workspace import copies
from tests.conftest import Gate, scaled
from tests.keyed import OWN
from tests.test_chat_flow import text
from tests.test_claim_scenarios import git_project, write
from tests.test_copy_scenarios import LONG, began, kept_cards, one, worktrees
from tests.test_old_kept_cards import AGENT, old_card, upgraded
from tests.test_parallel import until
from tests.test_spawn import step
from tests.test_take_in_branch import finished
from tests.test_take_in_branch_review import committed_by_hand
from tests.test_take_in_scenarios import git, needs_git
from tests.test_take_in_tool import branched

URL = "/api/merges/discard-all"


@pytest.fixture
def three(settings, project_dir, monkeypatch):
    """KOLONİ started on three kept copies of three agents: the client, and by card the folder."""
    first = old_card(settings, project_dir, "runtime")
    with upgraded(settings, monkeypatch) as client:
        with client.app.state.session_factory() as s:
            card = s.query(Merge).one()
            folders = {card.id: first}
            for n in ("1", "2"):
                held = first.with_name(AGENT[:-1] + n)
                shutil.copytree(first, held)
                was = s.get_one(Agent, AGENT)
                s.add(
                    Agent(
                        id=held.name,
                        run_id="r",
                        role_name="Coder",
                        name=f"Coder {n}",
                        tools=was.tools,
                        depth=1,
                        status="completed",
                        copy={"state": "own", "tree": str(held / "tree")},
                    )
                )
                s.flush()
                more = Merge(
                    run_id="r",
                    agent_id=held.name,
                    status="interrupted",
                    kept_in=str(held / "tree"),
                    files=card.files,
                    created_at=now(),
                )
                s.add(more)
                s.flush()
                folders[more.id] = held
            s.commit()
        yield client, folders


def listed(client) -> set[str]:
    return {one["merge_id"] for one in client.get("/api/storage").json()["kept"]}


def test_all_that_were_asked_about_go_and_the_project_is_as_it_was(three, project_dir):
    client, folders = three
    assert listed(client) == set(folders)
    said = client.post(URL, json={"merge_ids": [*folders, *folders]})  # (named twice: once)
    assert said.json() == {"discarded": 3, "left": []}
    assert listed(client) == set() and not any(one.exists() for one in folders.values())
    assert (project_dir / "a.txt").read_text() == "one\n"
    assert not (project_dir / "new.txt").exists()
    with client.app.state.session_factory() as s:
        assert {one.status for one in s.query(Merge)} == {"rejected"}  # (as its own Discard says)
    # Pressed twice: what is gone is nothing that failed.
    assert client.post(URL, json={"merge_ids": [*folders]}).json() == {"discarded": 0, "left": []}


@needs_git
def test_a_branchs_worktree_goes_as_its_own_discard_takes_it(
    make_client, wait_run, project_dir, monkeypatch
):
    """What is kept since 0.2.0: a branch, its worktree in the project's own `.koloni/`."""
    git_project(project_dir, monkeypatch)
    first = Gate()
    client, _model, cid, run_id = one(
        make_client,
        project_dir,
        [step(write("a.txt", "A")), first.step(text("A done"))],
    )
    until(client, cid, lambda s: began(s, "write_file"), timeout=LONG)
    first.wait_partial()
    assert client.post(f"/api/runs/{run_id}/cancel").status_code == 202
    wait_run(client, cid, run_id)
    first.release()
    (kept,) = kept_cards(client, cid)["merges"]
    branch = kept["branch"]["name"]
    assert listed(client) == {kept["id"]} and len(worktrees(project_dir)) == 1
    assert branch in git(project_dir, "branch", "--list", branch)
    said = client.post(URL, json={"merge_ids": [kept["id"]]}, headers=OWN)
    assert said.json() == {"discarded": 1, "left": []}
    assert listed(client) == set() and worktrees(project_dir) == []
    assert not git(project_dir, "branch", "--list", branch).strip()
    assert not (project_dir / "a.txt").exists()


@needs_git
def test_work_that_waits_while_its_chats_turn_runs_on_is_left_for_the_orchestrator(
    make_client, wait_run, project_dir
):
    """Its agent is done and its card waits, but the Orchestrator may still take it in."""
    lead = Gate()
    client, _pid, cid, run_id = branched(make_client, project_dir, [lead.step(text("it waits"))])
    lead.wait_partial()
    (card,) = until(client, cid, lambda s: s["merges"], timeout=LONG)["merges"]
    assert card["taken"]["waits"] and listed(client) == {card["id"]}
    said = client.post(URL, json={"merge_ids": [card["id"]]}, headers=OWN).json()
    assert said == {
        "discarded": 0,
        "left": [{"merge_id": card["id"], "why": "its chat is still at work"}],
    }
    assert git(project_dir, "branch", "--list", "koloni/two")
    lead.release()
    wait_run(client, cid, run_id, timeout=LONG)
    said = client.post(URL, json={"merge_ids": [card["id"]]}, headers=OWN).json()
    assert said == {"discarded": 1, "left": []}
    assert not git(project_dir, "branch", "--list", "koloni/two")


@needs_git
@pytest.mark.parametrize("holds", ["a commit", "a file", "a commit, no folder"])
def test_what_a_card_does_not_show_is_never_discarded_with_the_others(
    make_client, wait_run, project_dir, holds
):
    """The card's own Discard refuses it once and then deletes it, as its user has seen it by then.
    From Settings nobody has: refused each time, and the card's own Discard still says it first."""
    client, _cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    (card,) = snap["merges"]
    tree = Path(card["kept_in"])
    (tree / "later.txt").write_text("made after its card")
    if holds != "a file":
        committed_by_hand(tree, "later.txt")
    tip = git(project_dir, "rev-parse", "koloni/two")
    if holds == "a commit, no folder":
        shutil.rmtree(tree, onexc=lambda _do, path, _why: (os.chmod(path, 0o700), os.unlink(path)))
    for _press in range(3):
        said = client.post(URL, json={"merge_ids": [card["id"]]}, headers=OWN).json()
        assert said["discarded"] == 0, said
        assert "open its chat to look at it first" in said["left"][0]["why"]
        assert git(project_dir, "rev-parse", "koloni/two") == tip
        assert tree.exists() == (holds != "a commit, no folder")
    own = f"/api/merges/{card['id']}/reject"
    assert client.post(own, headers=OWN).status_code == 409
    if holds != "a commit":  # (shown by now to who pressed there, not to who presses here)
        said = client.post(URL, json={"merge_ids": [card["id"]]}, headers=OWN).json()
        assert said["discarded"] == 0, said
    assert client.post(own, headers=OWN).status_code == 200
    assert not git(project_dir, "branch", "--list", "koloni/two")


def answers_meanwhile(client, monkeypatch, where, slow, ids) -> list[bool]:
    """Discard all of `ids` with each call of `where.slow` held until the server answered another
    request: whether it did, for each."""
    began, answered, waited = threading.Event(), threading.Event(), []
    does = getattr(where, slow)

    def held(*args, **more):
        began.set()
        waited.append(answered.wait(scaled(10)))
        return does(*args, **more)

    monkeypatch.setattr(where, slow, held)
    asked = {"json": {"merge_ids": ids}, "headers": OWN}
    pressed = threading.Thread(target=client.post, args=(URL,), kwargs=asked)
    pressed.start()
    try:
        assert began.wait(scaled(10))
        assert client.get("/api/storage").status_code == 200
    finally:
        answered.set()
        pressed.join()
    return waited


def test_the_server_answers_while_a_large_copy_is_deleted(three, monkeypatch):
    client, folders = three
    assert answers_meanwhile(client, monkeypatch, copies, "remove", [*folders]) == [True] * 3
    assert listed(client) == set()


@needs_git
def test_the_server_answers_while_git_drops_a_branch(
    make_client, wait_run, project_dir, monkeypatch
):
    client, _cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    (card,) = snap["merges"]
    assert answers_meanwhile(client, monkeypatch, app_git, "drop_branch", [card["id"]]) == [True]
    assert listed(client) == set() and not git(project_dir, "branch", "--list", "koloni/two")


def test_one_that_came_since_is_not_touched(three):
    client, folders = three
    first, second, since = folders
    said = client.post(URL, json={"merge_ids": [first, second, "no-such-card"]}).json()
    assert said == {"discarded": 2, "left": []}
    assert listed(client) == {since} and folders[since].is_dir()


def test_one_that_is_no_kept_copy_is_passed_over(three):
    client, folders = three
    first, *_ = folders
    with client.app.state.session_factory() as s:
        s.get_one(Merge, first).kept_in = None  # (an old card with no copy: its own Discard's)
        s.commit()
    assert client.post(URL, json={"merge_ids": [first]}).json() == {"discarded": 0, "left": []}
    assert folders[first].is_dir()


@pytest.mark.parametrize("status", ["queued", "running", "waiting", "blocked"])
def test_one_whose_agent_is_at_work_stays_and_says_so(three, status):
    client, folders = three
    first, *others = folders
    with client.app.state.session_factory() as s:
        s.get_one(Agent, s.get_one(Merge, first).agent_id).status = status
        s.commit()
    said = client.post(URL, json={"merge_ids": [*folders]}).json()
    assert said["discarded"] == 0
    whys = {one["merge_id"]: one["why"] for one in said["left"]}
    assert "Coder is at work" in whys[first]
    # (the others are of its chat, whose Orchestrator hears of it when it is done)
    assert {whys[one] for one in others} == {"its chat is still at work"}
    assert listed(client) == set(folders) and all(one.is_dir() for one in folders.values())


def test_one_another_agent_works_in_stays(three):
    client, folders = three
    first, *_ = folders
    runner = client.app.state.runner
    tree = folders[first] / "tree"
    runner._copies["somebody"] = copies.Copy(tree, tree, {}, {}, {}, git=False)
    try:
        said = client.post(URL, json={"merge_ids": [first]}).json()
    finally:
        del runner._copies["somebody"]
    assert said["discarded"] == 0 and "at work" in said["left"][0]["why"]
    assert tree.is_dir()


def test_one_being_taken_in_is_not_deleted(three, project_dir, monkeypatch):
    client, folders = three
    first, *_ = folders
    entered, go = threading.Event(), threading.Event()

    async def seen(self, ctx, paths):
        entered.set()
        while not go.is_set():
            await asyncio.sleep(0.01)

    monkeypatch.setattr(AgentRunner, "_seen_by_watchers", seen)
    taking = client.portal.start_task_soon(client.app.state.runner.decide_kept, first, "approve")
    try:
        assert entered.wait(30)
        said = client.post(URL, json={"merge_ids": [*folders]}).json()
        assert folders[first].is_dir()
    finally:
        go.set()
    assert taking.result(30) is True
    assert said["discarded"] == 2 and [one["merge_id"] for one in said["left"]] == [first]
    assert "deciding it" in said["left"][0]["why"]
    assert (project_dir / "new.txt").exists()  # (taken in whole)


@pytest.mark.parametrize(
    ("fails", "why"),
    [
        (HTTPException(409, "its branch moved"), "its branch moved"),
        (RuntimeError("boom"), "KOLONİ's log says why"),
    ],
)
def test_one_that_fails_stops_none_of_the_others(three, monkeypatch, fails, why):
    client, folders = three
    first, *_ = folders
    decide = merges._decide

    async def broken(merge_id, *rest, **more):
        if merge_id == first:
            raise fails
        return await decide(merge_id, *rest, **more)

    monkeypatch.setattr(merges, "_decide", broken)
    said = client.post(URL, json={"merge_ids": [*folders]}).json()
    assert said["discarded"] == 2
    (left,) = said["left"]
    assert left["merge_id"] == first and why in left["why"] and "boom" not in left["why"]
    assert listed(client) == {first} and folders[first].is_dir()


def test_two_presses_at_once_discard_each_once(three):
    client, folders = three
    answers: list[dict] = []
    presses = [
        threading.Thread(
            target=lambda: answers.append(client.post(URL, json={"merge_ids": [*folders]}).json())
        )
        for _ in range(2)
    ]
    for press in presses:
        press.start()
    for press in presses:
        press.join()
    assert sum(one["discarded"] for one in answers) == 3, answers
    assert listed(client) == set()


def test_only_the_apps_own_page_and_only_cards_it_names(three):
    client, folders = three
    elsewhere = {"Origin": "http://evil.example"}
    assert client.post(URL, json={"merge_ids": [*folders]}, headers=elsewhere).status_code == 403
    for body in ({}, {"merge_ids": []}, {"merge_ids": [*folders], "all": True}):
        assert client.post(URL, json=body).status_code == 422
    assert listed(client) == set(folders)
