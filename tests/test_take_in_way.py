"""k-take-in-way (0.2.1): take_in's `way` - merge, pull_request, discard - does what the card's
Merge, Open pull request and Discard do, as the Orchestrator's decision on record. Its discard
destroys nothing that holds work: the branch stays in git at its tip, only the worktree folder
goes; a folder holding what git does not, or a project with no git, keeps its folder. Its pull
request goes the git tool's own way: its push and its `gh pr create` go on one answer of the push
question (0.2.1: no card) - its yes runs both, its no refuses them and the card waits. The question
itself is `test_push_leave`'s: here its answer is set (`push_said`)."""

import asyncio
import threading
from pathlib import Path

import pytest

from app.agent import AgentRunner
from app.agent.judge_mixin import Asked
from app.agent.take_in_mixin import HANDLE_LEN
from app.agent.take_in_texts import (
    DISCARDED,
    IN_THE_WAY,
    IN_THE_WAY_BOTH,
    IN_THE_WAY_MIXED,
    IN_THE_WAY_YOURS,
    LEFT_BOTH,
    LEFT_IN_FOLDER,
    LEFT_OFF_BRANCH,
    LEFT_ON_BRANCH,
    NONE_LEFT,
    NOT_BACK,
    SENT,
    STAYS_HERE,
    STAYS_LEFT,
    WAITS,
)
from app.agent.words import YOU_STOPPED_BRANCH, YOU_STOPPED_NOTHING
from app.judge import masking
from app.judge.push_ask import NO_SENTENCE as PUSH_NO_SENTENCE
from app.judge.push_ask import Leave
from app.judge.push_judge import PR_NO
from tests.conftest import Gate, scaled
from tests.test_chat_flow import text
from tests.test_dal_takim import github, on_branch, repo  # noqa: F401  (fixtures)
from tests.test_parallel import until
from tests.test_spawn import call, step
from tests.test_take_in_branch import branches, finished, line, worktrees
from tests.test_take_in_scenarios import ORIGIN, edit, git, lines, needs_git
from tests.test_take_in_tool import LONG, model_of, result_of

pytestmark = needs_git


def take(way, id="t", said=None):
    return step(
        call("take_in", {"agent": "Coder", "way": way, **({"said": said} if said else {})}, id)
    )


def said_later(client, cid, content):
    """The user's next message; its run's id (not waited for)."""
    sent = client.post(f"/api/conversations/{cid}/messages", json={"content": content})
    return sent.json()["run"]["id"]


def card(snap):
    (merge,) = snap["merges"]
    return merge


QUOTE = "Open a pull request for it."
YES = Asked(leave=Leave(QUOTE, False, "They asked for a pull request."), digest="d")


@pytest.fixture
def push_said(monkeypatch):
    """The push question's answer for take_in's pull request (`JudgeMixin._push_leave`, asked in
    `test_push_leave`): `answer` (a yes on `QUOTE` unless set), each push it was asked of in
    `asked`; with `hold` set, it waits until that is cleared (`entered` set as it waits)."""
    said: dict = {
        "answer": YES,
        "asked": [],
        "hold": threading.Event(),
        "entered": threading.Event(),
    }

    async def leave(_self, _ctx, push):
        said["asked"].append(push)
        said["entered"].set()
        while said["hold"].is_set():
            await asyncio.sleep(0.01)
        return said["answer"]

    monkeypatch.setattr(AgentRunner, "_push_leave", leave)
    monkeypatch.setattr(AgentRunner, "_push_words_still", lambda _self, _ctx, _digest: True)
    return said


# --- discard ---------------------------------------------------------------------------------


def test_the_orchestrators_discard_leaves_the_branch_at_its_tip_and_removes_only_the_worktree(
    make_client, wait_run, project_dir
):
    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    folder = Path(card(snap)["kept_in"])
    tip = git(project_dir, "rev-parse", "koloni/two")
    model_of(client).by_agent["Lead"] += [take("discard", said="drop it"), text("left")]
    run_id = said_later(client, cid, "drop it")
    snap = wait_run(client, cid, run_id, timeout=LONG)
    where = LEFT_ON_BRANCH.format(branch="koloni/two", tip=tip[:12])
    assert result_of(model_of(client), "t") == DISCARDED.format(name="Coder", where=where)
    assert git(project_dir, "rev-parse", "koloni/two") == tip  # (git keeps it, at its tip)
    assert not folder.exists() and worktrees(project_dir) == 1
    assert line(project_dir) == "two"  # (nothing of it in the project)
    merge = card(snap)
    assert merge["status"] == "discarded" and merge["kept_in"] is None
    assert merge["taken"] == {
        "waits": False,
        "by": "orchestrator",
        "said": "drop it",
        "run": run_id,
    }
    assert {one["status"] for one in snap["file_changes"]} == {"discarded"}


def gone_on(client, cid, wait_run) -> dict:
    """The discarded Coder is asked something, and changes nothing: its new agent's `copy`."""
    model_of(client).by_agent["Lead"] += [
        step(call("message_agent", {"to": "Coder", "message": "end here"}, "m")),
        text("back"),
    ]
    model_of(client).by_agent["Coder"] += [text("as it was")]
    snap = wait_run(client, cid, said_later(client, cid, "bring it back"), timeout=LONG)
    return next(a["copy"] or {} for a in snap["agents"][::-1] if a["name"] == "Coder")


def discarded(make_client, wait_run, project_dir):
    """Coder's finished work, waiting, then discarded by the Orchestrator in a later answer."""
    client, cid, _snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    model_of(client).by_agent["Lead"] += [take("discard"), text("left")]
    snap = wait_run(client, cid, said_later(client, cid, "drop it"), timeout=LONG)
    assert card(snap)["status"] == "discarded"
    return client, cid, git(project_dir, "rev-parse", "koloni/two")


def test_a_question_to_its_agent_leaves_discarded_work_discarded(
    make_client, wait_run, project_dir
):
    client, cid, tip = discarded(make_client, wait_run, project_dir)
    for _ in range(2):  # (its second question goes to the agent that answered the first)
        gone_on(client, cid, wait_run)
        merge = card(client.get(f"/api/conversations/{cid}").json())
        assert merge["status"] == "discarded"
        assert git(project_dir, "rev-parse", "koloni/two") == tip and worktrees(project_dir) == 1
        handle = f"Coder #{merge['id'][:HANDLE_LEN]}"
        assert STAYS_LEFT.format(name=handle) in result_of(model_of(client), "m")


def test_a_question_to_its_agent_leaves_a_waiting_card_as_it_was(
    make_client, wait_run, project_dir
):
    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    was = card(snap)
    for _ in range(2):
        gone_on(client, cid, wait_run)
        now = card(client.get(f"/api/conversations/{cid}").json())
        for one in ("id", "agent_id", "status", "files", "kept_in", "taken", "decided_at"):
            assert now[one] == was[one], one
        assert "nothing of it changed" not in result_of(model_of(client), "m")
        assert f"WAITS: Coder #{was['id'][:HANDLE_LEN]}" in result_of(model_of(client), "m")
    # (by its name alone: the ones that answered hold nothing)
    model_of(client).by_agent["Lead"] += [take("merge", "in"), text("in")]
    snap = wait_run(client, cid, said_later(client, cid, "put it in"), timeout=LONG)
    assert result_of(model_of(client), "in").startswith("MERGED")
    assert line(project_dir) == "TWO-agent" and card(snap)["status"] == "applied"


@pytest.mark.parametrize("waits", [True, False])
def test_an_agent_you_stop_at_a_question_is_said_as_its_work_stands(
    make_client, wait_run, project_dir, waits
):
    if waits:
        client, cid, _snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    else:
        client, cid, _tip = discarded(make_client, wait_run, project_dir)
    gate = Gate()
    asks = step(call("message_agent", {"to": "Coder", "message": "why so?"}, "m"))
    model_of(client).by_agent["Lead"] += [asks, text("ok")]
    model_of(client).by_agent["Coder"] += [gate.step(text("because"))]
    run_id = said_later(client, cid, "ask Coder why")
    gate.wait_partial()
    snap = client.get(f"/api/conversations/{cid}").json()
    (asked,) = [a for a in snap["agents"] if a["name"] == "Coder" and a["status"] == "running"]
    assert client.post(f"/api/agents/{asked['id']}/stop").status_code == 204
    wait_run(client, cid, run_id, timeout=LONG)
    line = YOU_STOPPED_BRANCH if waits else YOU_STOPPED_NOTHING
    line = line.format(name="Coder", branch="koloni/two")
    until(client, cid, lambda s: line in [m["content"] for m in s["messages"]])


@pytest.mark.parametrize("how", ["stopped", "closed"])
def test_an_agent_cut_short_at_a_question_goes_on_with_its_work(
    make_client, wait_run, project_dir, how
):
    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    was, gate = card(snap), Gate()
    handle = f"Coder #{was['id'][:HANDLE_LEN]}"
    asks = step(call("message_agent", {"to": "Coder", "message": "why so?"}, "m"))
    model_of(client).by_agent["Lead"] += [asks]
    model_of(client).by_agent["Coder"] += [gate.step(text("because"))]
    run_id = said_later(client, cid, "ask Coder why")
    gate.wait_partial()
    if how == "stopped":
        assert client.post(f"/api/runs/{run_id}/cancel").status_code == 202
        wait_run(client, cid, run_id, timeout=LONG)
    else:
        client.__exit__(None, None, None)
        client, _model = make_client({"Lead": [], "Coder": []})
        client.headers["Origin"] = ORIGIN
    for at, to in enumerate(["Coder", handle]):  # (a question, then work)
        goes = step(call("message_agent", {"to": to, "message": "go on"}, f"g{at}"))
        model_of(client).by_agent["Lead"][:] = [goes, text("ok")]
        more = [step(edit("three", "THREE-agent", "e3"))] if at else []
        model_of(client).by_agent["Coder"][:] = [*more, text("went on")]
        snap = wait_run(client, cid, said_later(client, cid, "go on"), timeout=LONG)
        assert "went on" in result_of(model_of(client), f"g{at}")
        (kept,) = [m for m in snap["merges"] if m["status"] == "kept"]
        assert (kept["id"] == was["id"]) is not bool(at)
    held = git(project_dir, "show", "koloni/two:lines.txt")
    assert "TWO-agent" in held and "THREE-agent" in held


@pytest.mark.parametrize(
    "wrote",
    [
        "nothing",
        "stopped",
        "the merge taken back",
        "the clash put right",
        "a file of the user's",
    ],
)
def test_kolonis_own_merge_for_a_question_goes_again_where_nothing_was_written(
    make_client, wait_run, project_dir, wrote
):
    """Live, 31 Dec 2026: its branch was brought up to date for the answer, and the merge, with its
    conflict marks, was committed over the work that waited."""
    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    was, tip = card(snap), git(project_dir, "rev-parse", "koloni/two")
    theirs = (project_dir / "lines.txt").read_bytes().replace(b"two", b"TWO-user")
    (project_dir / "lines.txt").write_bytes(theirs)
    git(project_dir, "commit", "-qam", "the user's own")
    gate, file = Gate(), Path(was["kept_in"], "lines.txt")
    asks = step(call("message_agent", {"to": "Coder", "message": "why so?"}, "m"))
    model_of(client).by_agent["Lead"] += [asks, text("ok")]
    model_of(client).by_agent["Coder"] += [gate.step(text("because"))]
    run_id = said_later(client, cid, "ask Coder why")
    gate.wait_partial()
    assert b"<<<<<<<" in file.read_bytes()  # (its agent sees the clash, as before)
    if wrote == "the clash put right":
        file.write_bytes(theirs.replace(b"TWO-user", b"TWO-both"))
    elif wrote == "the merge taken back":
        git(file.parent, "merge", "--abort")
    elif wrote == "stopped":
        assert client.post(f"/api/runs/{run_id}/cancel").status_code == 202
    elif wrote != "nothing":
        file.with_name("mine.txt").write_text("the user's, meanwhile")
    gate.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    on_branch = git(project_dir, "show", "koloni/two:lines.txt")
    assert "<<<<<<<" not in on_branch
    if wrote in ("nothing", "stopped", "the merge taken back"):
        now = card(snap)
        for one in ("id", "agent_id", "status", "files", "kept_in", "taken", "decided_at"):
            assert now[one] == was[one], one
        assert git(project_dir, "rev-parse", "koloni/two") == tip
        assert "TWO-agent" in file.read_text() and "<<<<<<<" not in file.read_text()
        assert git(file.parent, "status", "--porcelain") == ""
        return
    (kept,) = [m for m in snap["merges"] if m["status"] == "kept"]
    assert kept["id"] != was["id"] and git(project_dir, "rev-parse", "koloni/two") != tip
    if wrote == "the clash put right":
        assert "TWO-both" in on_branch and not kept["branch"]["conflicts"]
    else:
        assert "meanwhile" in git(project_dir, "show", "koloni/two:mine.txt")
        assert "TWO-agent" in on_branch and kept["branch"]["conflicts"] == ["lines.txt"]


def test_what_the_user_changed_in_its_folder_before_a_question_comes_on_its_card(
    make_client, wait_run, project_dir
):
    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    file = Path(card(snap)["kept_in"], "lines.txt")
    file.write_bytes(file.read_bytes().replace(b"TWO-agent", b"TWO-user"))
    gone_on(client, cid, wait_run)
    model_of(client).by_agent["Lead"] += [take("merge", "in"), text("in")]
    wait_run(client, cid, said_later(client, cid, "put it in"), timeout=LONG)
    assert result_of(model_of(client), "in").startswith("MERGED")
    assert line(project_dir) == "TWO-user"


def test_a_handle_reaches_the_one_that_went_on_last(make_client, wait_run, project_dir):
    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    handle = f"Coder #{card(snap)['id'][:HANDLE_LEN]}"
    for at in range(3):
        asks = step(call("message_agent", {"to": handle, "message": "why?"}, f"q{at}"))
        model_of(client).by_agent["Lead"] += [asks, text("ok")]
        model_of(client).by_agent["Coder"] += [text(f"because {at}")]
        wait_run(client, cid, said_later(client, cid, "ask it"), timeout=LONG)
        assert f"because {at}" in result_of(model_of(client), f"q{at}")


@pytest.mark.parametrize("waits", [False, True])
@pytest.mark.parametrize(
    ("made", "counts"),
    [
        ("outputs/model.txt", True),
        ("__pycache__/lines.cpython-312.pyc", False),
        (".pytest_cache/v/lastfailed", False),
        ("outputs/__pycache__/model.pyc", False),
    ],
)
def test_what_git_ignores_is_work_of_its_agent_and_a_cache_is_not(
    make_client, wait_run, project_dir, made, counts, waits
):
    if waits:
        client, cid, _snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    else:
        client, cid, _tip = discarded(make_client, wait_run, project_dir)
    (project_dir / ".git" / "info" / "exclude").write_text("outputs/\n.pytest_cache/\n")
    before = card(client.get(f"/api/conversations/{cid}").json())
    gate = Gate()
    model_of(client).by_agent["Lead"] += [
        step(call("message_agent", {"to": "Coder", "message": "train it"}, "m")),
        text("ok"),
    ]
    model_of(client).by_agent["Coder"] += [gate.step(text("trained"))]
    run_id = said_later(client, cid, "train it")
    gate.wait_partial()
    (copy,) = [one for one in client.app.state.runner._copies.values() if one is not None]
    file = copy.root / made
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text("hours of training")
    gate.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    if not counts:
        assert card(snap)["status"] == before["status"] and card(snap)["id"] == before["id"]
        return
    (kept,) = [m for m in snap["merges"] if m["status"] == "kept"]
    assert Path(kept["kept_in"], made).read_text() == "hours of training"
    assert "nothing of it changed" not in result_of(model_of(client), "m")


def test_back_keeps_why_a_card_is_the_users(make_client, wait_run, project_dir, monkeypatch):
    """Git refused KOLONİ's commit: its work lies in the folder alone, and take_in merges none."""
    from app import git as app_git
    from app.db.models import Merge

    def why_of(client):
        with client.app.state.session_factory() as session:
            return (session.query(Merge).one().taken or {}).get("why")

    def refused(*_args, **_more):
        raise app_git.Refused("no identity")

    with monkeypatch.context() as patch:
        patch.setattr(app_git, "commit_branch", refused)
        client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    why, folder = why_of(client), Path(card(snap)["kept_in"])
    assert "no identity" in why
    ways = [take("discard", "d"), take("back", "b"), take("merge", "in"), text("it waits")]
    model_of(client).by_agent["Lead"] += ways
    snap = wait_run(client, cid, said_later(client, cid, "drop it, no, back"), timeout=LONG)
    assert result_of(model_of(client), "b").startswith("BACK ON ITS CARD")
    assert result_of(model_of(client), "in") == WAITS.format(why=why)
    assert card(snap)["status"] == "kept" and why_of(client) == why
    assert (folder / "lines.txt").read_text().splitlines()[1] == "TWO-agent"
    assert {one["status"] for one in snap["file_changes"]} == {"in_copy"}


def test_discarded_work_its_agent_changes_waits_on_a_card_again(make_client, wait_run, project_dir):
    client, cid, tip = discarded(make_client, wait_run, project_dir)
    snap = wait_run(client, cid, changed_on(client, cid), timeout=LONG)
    kept = [m for m in snap["merges"] if m["status"] == "kept"]
    assert [m["branch"]["name"] for m in kept] == ["koloni/two"]
    assert git(project_dir, "rev-parse", "koloni/two") != tip


def changed_on(client, cid) -> str:
    """The user's message on which the discarded Coder goes on and changes its file; its run."""
    model_of(client).by_agent["Lead"] += [
        step(call("message_agent", {"to": "Coder", "message": "end it with 2"}, "m")),
        text("it changed it"),
    ]
    model_of(client).by_agent["Coder"] += [step(edit("TWO-agent", "TWO-2", "e2")), text("changed")]
    return said_later(client, cid, "let it end with 2")


@pytest.mark.parametrize("asked_first", [False, True])
def test_way_back_puts_discarded_work_on_its_card_again_and_opens_no_agent(
    make_client, wait_run, project_dir, asked_first
):
    client, cid, tip = discarded(make_client, wait_run, project_dir)
    before = card(client.get(f"/api/conversations/{cid}").json())
    if asked_first:
        gone_on(client, cid, wait_run)
    agents = len(client.get(f"/api/conversations/{cid}").json()["agents"])
    model_of(client).by_agent["Lead"] += [take("back", "b"), text("it waits again")]
    snap = wait_run(client, cid, said_later(client, cid, "bring it back"), timeout=LONG)
    answer = result_of(model_of(client), "b")
    assert answer.startswith("BACK ON ITS CARD") and "koloni/two" in answer, answer
    merge = card(snap)  # (its own card, no second one)
    assert merge["status"] == "kept" and merge["taken"]["waits"] is True
    assert git(project_dir, "rev-parse", "koloni/two") == tip and merge["decided_at"] is None
    assert Path(merge["kept_in"], "lines.txt").read_text().splitlines()[1] == "TWO-agent"
    assert len(snap["agents"]) == agents + 1  # (the answer's Orchestrator alone)
    assert merge["agent_id"] == before["agent_id"] and merge["files"] == before["files"]
    assert {one["status"] for one in snap["file_changes"]} == {"in_copy"}
    assert not [m for m in snap["messages"] if m["role"] == "git"]  # (KOLONİ's own worktree)
    assert line(project_dir) == "two"
    if asked_first:
        model_of(client).by_agent["Lead"] += [take("merge", "in"), text("in")]
        snap = wait_run(client, cid, said_later(client, cid, "put it in"), timeout=LONG)
        assert result_of(model_of(client), "in").startswith("MERGED")
        assert not {one["status"] for one in snap["file_changes"]} & {"in_copy", "discarded"}
        return
    # It is a card as any: its agent goes on in it, and it is taken in.
    snap = wait_run(client, cid, changed_on(client, cid), timeout=LONG)
    (kept,) = [m for m in snap["merges"] if m["status"] == "kept"]
    assert kept["branch"]["name"] == "koloni/two"
    assert git(project_dir, "rev-parse", "koloni/two") != tip
    model_of(client).by_agent["Lead"] += [take("merge", "in"), text("in")]
    wait_run(client, cid, said_later(client, cid, "put it in"), timeout=LONG)
    assert result_of(model_of(client), "in").startswith("MERGED") and line(project_dir) == "TWO-2"


def test_way_back_with_nothing_discarded_by_that_name_does_nothing(
    make_client, wait_run, project_dir
):
    client, cid, _snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    model_of(client).by_agent["Lead"] += [take("back", "b"), text("none")]
    snap = wait_run(client, cid, said_later(client, cid, "bring it back"), timeout=LONG)
    why = NONE_LEFT.format(name="Coder")
    assert result_of(model_of(client), "b") == NOT_BACK.format(why=why)
    assert card(snap)["status"] == "kept"


def test_a_discard_keeps_a_worktree_that_holds_what_git_does_not(
    make_client, wait_run, project_dir
):
    from app.agent.merge import recover_copies

    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    folder = Path(card(snap)["kept_in"])
    (folder / "later.txt").write_text("written after its card\n")
    tip = git(project_dir, "rev-parse", "koloni/two")
    model_of(client).by_agent["Lead"] += [take("discard"), text("left")]
    snap = wait_run(client, cid, said_later(client, cid, "drop it"), timeout=LONG)
    on = {"branch": "koloni/two", "tip": tip[:12], "folder": masking.masked(str(folder))}
    answer = result_of(model_of(client), "t")
    assert answer == DISCARDED.format(name="Coder", where=LEFT_BOTH.format(**on)), answer
    assert (folder / "later.txt").read_text() == "written after its card\n"
    assert git(project_dir, "rev-parse", "koloni/two") == tip
    merge = card(snap)
    assert merge["status"] == "discarded" and merge["taken"]["left"] == str(folder)
    # (as LEFT_BOTH says: git has that branch checked out there)
    assert gone_on(client, cid, wait_run).get("on_branch") != "koloni/two"
    # (a start keeps the folder as it is, with no card: `recover_copies`, the agent's "left")
    runner = client.app.state.runner
    recover_copies(runner._factory, runner.settings.runtime_root)
    assert (folder / "later.txt").exists()
    assert [m["status"] for m in client.get(f"/api/conversations/{cid}").json()["merges"]] == [
        "discarded"
    ]
    # Way back: on its card again in that very folder, what git does not hold in it too.
    model_of(client).by_agent["Lead"] += [take("back", "b"), text("it waits again")]
    snap = wait_run(client, cid, said_later(client, cid, "bring it back"), timeout=LONG)
    assert result_of(model_of(client), "b").startswith("BACK ON ITS CARD")
    assert card(snap)["status"] == "kept" and card(snap)["kept_in"] == str(folder)
    recover_copies(runner._factory, runner.settings.runtime_root)
    assert (folder / "later.txt").exists() and git(project_dir, "rev-parse", "koloni/two") == tip
    # ...and its agent goes on there, the one asked something meanwhile or not.
    snap = wait_run(client, cid, changed_on(client, cid), timeout=LONG)
    (kept,) = [m for m in snap["merges"] if m["status"] == "kept"]
    assert kept["kept_in"] == str(folder) and kept["branch"]["name"] == "koloni/two"
    assert (folder / "lines.txt").read_text().splitlines()[1] == "TWO-2"


def test_in_a_project_with_no_git_the_orchestrators_discard_keeps_the_folder(
    settings, project_dir, monkeypatch
):
    from app.agent.ctx import Ctx
    from app.db.models import Merge
    from tests.test_old_kept_cards import AGENT, card_of, old_card, upgraded

    held = old_card(settings, project_dir)  # (a plain copy in the project's own .koloni)
    with upgraded(settings, monkeypatch) as client:
        merge_id = card_of(client)["id"]
        with client.app.state.session_factory() as session:
            session.get_one(Merge, merge_id).taken = {"waits": True}  # (a card take_in finds)
            session.commit()
        runner = client.app.state.runner
        lead = Ctx("r", "c", str(project_dir), "lead", "Lead", (), 0, name="Lead")
        answer = client.portal.call(runner._take_kept, lead, merge_id, None, "discard")
        where = LEFT_IN_FOLDER.format(folder=masking.masked(str(held / "tree")))
        assert answer == DISCARDED.format(name="Coder", where=where), answer
        assert (held / "tree" / "new.txt").read_text() == "new\n"
        merge = card_of(client)
        assert merge["status"] == "discarded" and merge["taken"]["by"] == "orchestrator"
        with client.app.state.session_factory() as session:
            from app.db.models import Agent

            assert session.get_one(Agent, AGENT).copy["left"] == str(held / "tree")
    with upgraded(settings, monkeypatch) as client:  # (a start: the folder stays, no card)
        assert (held / "tree" / "new.txt").exists()
        assert card_of(client)["status"] == "discarded"


def test_the_users_own_discard_still_deletes_the_branch(make_client, wait_run, project_dir):
    client, _cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    assert client.post(f"/api/merges/{card(snap)['id']}/reject").status_code == 200
    assert branches(project_dir) == "" and worktrees(project_dir) == 1


# --- merge: the holds that stay -------------------------------------------------------------


def test_a_clash_still_waits(make_client, wait_run, project_dir):
    from app.agent.take_in_texts import CONFLICTED

    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    (project_dir / "lines.txt").write_bytes(
        (project_dir / "lines.txt").read_bytes().replace(b"two", b"TWO-user")
    )
    git(project_dir, "commit", "-qam", "the user's own")
    model_of(client).by_agent["Lead"] += [take("merge"), text("waits")]
    wait_run(client, cid, said_later(client, cid, "take it in"), timeout=LONG)
    answer = result_of(model_of(client), "t")
    assert answer.startswith("WAITS: ") and CONFLICTED.split("{files}")[0] in answer, answer
    assert lines(project_dir)[1].rstrip("\r") == "TWO-user"


@pytest.mark.parametrize(
    "shape",
    [
        "yours",
        "theirs",
        "both",
        "changed_again",
        "users_before",
        "own_committed",
        "sub_agent_later",
    ],
)
def test_uncommitted_files_in_the_way_are_said_as_whose_they_are(
    make_client, wait_run, project_dir, shape
):
    # G98 (live): the Orchestrator's own edit of this chat was told as "the user's uncommitted
    # changes", and it asked the user for leave to commit its own change. KOLONİ's record says
    # whose: a file whose every uncommitted change is the Orchestrator's own writes of this chat is
    # its own to commit; one the user changed again since, or had changed before its first write
    # (review: else it commits the user's work in progress), holds both (G109); the rest the user's. A
    # sub-agent's write of the same file in its worktree stands in for nothing.
    from tests.test_take_in_scenarios import edit, meanwhile

    async def users_edit_then_take(_on_delta):
        meanwhile(project_dir, "FIVE-lead", "FIVE-user")  # (the user's edit over the Lead's)
        return take("merge")

    client, cid, first = finished(make_client, wait_run, project_dir, [text("it waits")])
    taking = take("merge")
    lead = model_of(client).by_agent["Lead"]
    if shape in ("users_before", "own_committed"):  # (their hunk before the Orchestrator's)
        meanwhile(project_dir, "seven", "SEVEN-user")
    if shape != "theirs":  # (the Orchestrator's own edit of a file the branch changes)
        lead.append(step(edit("five", "FIVE-lead", "e5")))
    if shape == "own_committed":  # (its own alone, by the git tool: what is left is the user's)
        own = {"action": "stage", "paths": ["lines.txt"], "own": True}
        lead.append(step(call("git", own, "g1")))
        lead.append(step(call("git", {"action": "commit", "message": "Five"}, "g2")))
    if shape == "sub_agent_later":  # (a later write of the same file, in its own worktree)
        three = {"role": "Coder", "task": "three", "on_branch": "three", "background": False}
        lead.append(step(call("spawn_agent", three, "s3")))
        model_of(client).by_agent["Coder 2"] = [
            step(edit("seven", "SEVEN-agent", "c7")),
            text("three done"),
        ]
        # (two cards of a Coder now: the first one's, by its handle)
        handle = f"Coder #{card(first)['id'][:HANDLE_LEN]}"
        taking = step(call("take_in", {"agent": handle, "way": "merge"}, "t"))
    if shape in ("theirs", "both"):  # (the user's staged file: git merges nothing over it)
        (project_dir / "notes.txt").write_text("mine\n")
        git(project_dir, "add", "notes.txt")
    lead += [users_edit_then_take if shape == "changed_again" else taking, text("waits")]
    wait_run(client, cid, said_later(client, cid, "take it in"), timeout=LONG)
    answer = result_of(model_of(client), "t")
    said = {
        "yours": IN_THE_WAY_YOURS.format(files="lines.txt"),
        "theirs": IN_THE_WAY.format(files="notes.txt"),
        "both": IN_THE_WAY_BOTH.format(yours="lines.txt", theirs="notes.txt"),
        # (G109: its own lines and the user's in one file - said as they are, not "the user's")
        "changed_again": IN_THE_WAY_MIXED.format(files="lines.txt", holds="holds"),
        "users_before": IN_THE_WAY_MIXED.format(files="lines.txt", holds="holds"),
        # (review: told to commit its own there, its stage found none left, round and round)
        "own_committed": IN_THE_WAY.format(files="lines.txt"),
        "sub_agent_later": IN_THE_WAY_YOURS.format(files="lines.txt"),
    }[shape]
    assert answer.startswith("WAITS: ") and said in answer, answer
    assert lines(project_dir)[1].rstrip("\r") == "two"  # (nothing merged)


@pytest.mark.parametrize("whose", ["the user's tick", "the agent"])
def test_an_attached_file_in_the_way_is_whose_doing_put_it_there(
    make_client, wait_run, project_dir, whose
):
    # (review of G98: before 0.2.4 the user's own tick saved it, on record as the Orchestrator's
    # change with no call - still the user's; one the agent puts there is the agent's own work)
    from app.db.models import FileChange
    from tests.test_attachments import PNG, attach

    client, cid, _snap = finished(make_client, wait_run, project_dir, [text("it waits")])

    async def stage_then_take(_on_delta):
        git(project_dir, "add", "logo.png")  # (staged: in the way)
        if whose == "the user's tick":
            with client.app.state.session_factory() as session:
                session.query(FileChange).filter_by(path="logo.png").one().tool_call_id = None
                session.commit()
        return take("merge")

    save = step(call("save_attachment", {"name": "logo.png", "path": "logo.png"}, "a"))
    model_of(client).by_agent["Lead"] += [save, stage_then_take, text("waits")]
    logo = attach(client, cid, "logo.png", PNG).json()
    sent = client.post(
        f"/api/conversations/{cid}/messages",
        json={"content": "use it, take it in", "attachments": [logo["id"]]},
    )
    assert sent.status_code == 201, sent.text
    wait_run(client, cid, sent.json()["run"]["id"], timeout=LONG)
    answer = result_of(model_of(client), "t")
    said = IN_THE_WAY if whose == "the user's tick" else IN_THE_WAY_YOURS
    assert said.format(files="logo.png") in answer, answer


def test_a_secret_named_file_on_the_branch_is_told_once_then_the_orchestrators_to_decide(
    make_client, wait_run, project_dir
):
    # (the owner, 21 Dec 2026; k-push-2 (6): KOLONİ's commit takes id_rsa as any file - take_in's
    # first call names it and takes nothing in, the next is the Orchestrator's own: here a discard)
    from app.agent.take_in_texts import NAMED_TOLD
    from tests.test_claim_scenarios import write

    coder = [
        step(write("id_rsa", "-----BEGIN KEY-----\n", "w"), edit("two", "TWO-agent")),
        text("x"),
    ]
    client, cid, snap = finished(
        make_client, wait_run, project_dir, [text("it waits")], coder=coder
    )
    lead = [take("merge"), take("discard", id="d"), text("no")]
    model_of(client).by_agent["Lead"] += lead
    snap = wait_run(client, cid, said_later(client, cid, "take it in"), timeout=LONG)
    first = result_of(model_of(client), "t")
    assert NAMED_TOLD.split("{files}")[0] + "id_rsa" in first, first
    assert result_of(model_of(client), "d").startswith("DISCARDED"), snap
    assert not (project_dir / "id_rsa").exists() and line(project_dir) == "two"
    assert snap["commands"] == []


# --- pull request ----------------------------------------------------------------------------


def test_the_orchestrators_pull_request_goes_on_one_answer_of_the_push_question(
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
    push_said,
):
    from tests.test_dal_takim import gh_calls, pushed_main

    bare, log = github
    client, cid, run_id = on_branch(
        make_client, repo, [step(edit("two", "TWO-agent")), text("A done")]
    )
    wait_run(client, cid, run_id, timeout=LONG)
    pushed_main(repo)
    tip = git(repo, "rev-parse", "koloni/fix")
    model_of(client).by_agent["Lead"] += [take("pull_request"), text("sent")]
    run_id = said_later(client, cid, "open a pull request for it")
    snap = wait_run(client, cid, run_id, timeout=LONG)
    # (one question, of what is sent: KOLONİ's one commit titled as sent, into main - gate (e):
    # never a pinned push of the line's branch; the work in hand, the card's)
    (asked,) = push_said["asked"]
    assert (asked["branch"], asked["pr"], asked["commits"]) == ("koloni/fix", "main", ["fix two"])
    assert (asked["tip"], asked["in_hand"], asked["github"]) == (tip, True, [])
    push, gh = snap["commands"][-2:]
    assert push["command"] == "git push origin koloni/fix", push
    # (9: what runs - the repository, the title, the body's length - as the git tool's own line)
    line_ = "gh pr create --repo=owner/repo --head koloni/fix --base main '--title=fix two' "
    assert gh["command"].startswith(line_) and gh["command"].endswith(" characters, shown below)'")
    # (on record on both rows: the sentence it went on and the judge's why; no pin to the line)
    for one in (push, gh):
        assert (one["status"], one["exit_code"]) == ("exited", 0), one
        judged = one["judged"]
        assert (judged["verdict"], judged["quote"], judged["why"]) == (
            "fine",
            QUOTE,
            "They asked for a pull request.",
        ), judged
    # (f: gh's row keeps its title and body as they were sent)
    assert gh["danger"].startswith("It reaches beyond this machine (gh) and opens this pull")
    assert "\nfix two\n\n" in gh["danger"], gh["danger"]
    url = "https://github.com/owner/repo/pull/7"
    told = SENT.format(url=url, branch="koloni/fix", into="main")
    assert result_of(model_of(client), "t") == f"{told} {STAYS_HERE}"
    # (4: the note says it is kept here - the user did not ask, as their checkbox would)
    assert card(snap)["commit"]["notes"] == ["The branch koloni/fix is kept here"]
    # (8: the model's pull request keeps its branch here at its tip - origin holds one squash)
    assert git(repo, "rev-parse", "koloni/fix") == tip
    merge = card(snap)
    assert merge["status"] == "applied" and merge["commit"]["state"] == "pull_request"
    assert merge["commit"]["body"] == gh["danger"].split("\nfix two\n\n", 1)[1]  # (f: as sent)
    assert merge["taken"]["by"] == "orchestrator"
    assert git(bare, "rev-parse", "refs/heads/koloni/fix") == merge["commit"]["sha"]
    assert lines(repo)[1] == "two"  # (nothing merged here)
    assert len([one for one in gh_calls(log) if one[:2] == ["pr", "create"]]) == 1


def test_a_refused_push_sends_nothing_and_the_card_still_waits(
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
    push_said,
):
    from tests.test_dal_takim import gh_calls, pushed_main

    push_said["answer"] = Asked(no=PUSH_NO_SENTENCE, model="haiku")
    bare, log = github
    client, cid, run_id = on_branch(make_client, repo, [step(edit("two", "TWO-agent")), text("A")])
    wait_run(client, cid, run_id, timeout=LONG)
    pushed_main(repo)
    model_of(client).by_agent["Lead"] += [take("pull_request"), text("not sent")]
    run_id = said_later(client, cid, "open a pull request for it")
    snap = wait_run(client, cid, run_id, timeout=LONG)
    answer = result_of(model_of(client), "t")
    # (the push question's no: refused, no card - told why and the user's way out, R4; in a pull
    # request's words, k-push review point 7)
    told = PR_NO.format(why=PUSH_NO_SENTENCE).rstrip(".")
    assert answer.startswith(f"WAITS: git push origin koloni/fix was not run - {told}"), answer
    assert answer.endswith(WAITS.split("{why}")[1])
    (push,) = snap["commands"]
    assert push["status"] == "refused" and push["judged"]["not_pushed"], push
    assert push["judged"]["why"] == PUSH_NO_SENTENCE
    assert git(bare, "branch", "--list") == "main" and gh_calls(log) == []
    assert card(snap)["status"] == "kept"


def test_a_pull_request_where_origin_is_not_on_github_waits_and_asks_nobody(
    make_client, wait_run, project_dir
):
    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    model_of(client).by_agent["Lead"] += [take("pull_request"), text("no")]
    snap = wait_run(client, cid, said_later(client, cid, "a pull request"), timeout=LONG)
    answer = result_of(model_of(client), "t")
    assert answer.startswith("WAITS: a pull request cannot be opened"), answer
    assert snap["commands"] == [] and card(snap)["status"] == "kept"


def test_a_steering_files_row_says_the_fact_and_a_claude_settings_row_the_users_word(
    make_client, wait_run, project_dir
):
    """G63 (live, 0.2.1): an AGENTS.md row said "taken only on the user's word" though the
    Orchestrator takes it in on its own judgement - now the fact alone; `.claude/` keeps it."""
    from app.agent.words import STEERS_NOTE, USERS_WORD_ONLY
    from app.workspace import NOT_WRITTEN_UNATTENDED
    from tests.test_claim_scenarios import write

    coder = [step(write("AGENTS.md", "x\n", "w"), write(".claude/settings.json", "{}\n", "w2"))]
    client, _cid, snap = finished(
        make_client,
        wait_run,
        project_dir,
        [text("it waits")],
        coder=[*coder, text("done")],
        permission_mode="full_auto",
    )
    notes = {one["path"]: one["note"] for one in card(snap)["files"]}
    what = NOT_WRITTEN_UNATTENDED["agents.md"]
    assert notes["AGENTS.md"] == STEERS_NOTE.format(name="agents.md", what=what), notes
    assert notes[".claude/settings.json"] == USERS_WORD_ONLY.format(name=".claude"), notes


def test_a_pull_request_the_cards_own_question_holds_is_told_before_any_ask(
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
):
    """3: origin lacks the user's own commit (no `pushed_main`), as this repository last fetched
    it: take_in is told so before anyone is asked to Run a card, at every call - nothing goes up,
    gh is not asked either."""
    from tests.test_dal_takim import gh_calls

    bare, log = github
    client, cid, run_id = on_branch(make_client, repo, [step(edit("two", "TWO-agent")), text("A")])
    wait_run(client, cid, run_id, timeout=LONG)
    for n in (1, 2):
        model_of(client).by_agent["Lead"] += [take("pull_request", id=f"p{n}"), text("waits")]
        snap = wait_run(client, cid, said_later(client, cid, "a pull request"), timeout=LONG)
        answer = result_of(model_of(client), f"p{n}")
        assert answer.startswith("WAITS: ") and "origin" in answer, (n, answer)
    assert snap["commands"] == [] and gh_calls(log) == []
    assert git(bare, "branch", "--list") == "" and card(snap)["status"] == "kept"


def approve_all(client, cid, run_id, wait_run):
    """Run each card the turn asks, until it ends; the commands Run."""
    import time

    ran, deadline = [], time.monotonic() + scaled(60)
    while time.monotonic() < deadline:
        snap = client.get(f"/api/conversations/{cid}").json()
        if snap["runs"][-1]["status"] not in ("waiting_approval", "running", "queued"):
            break
        waiting = [one for one in snap["commands"] if one["status"] == "proposed"]
        for one in waiting:
            ran.append(one["command"])
            client.post(f"/api/commands/{one['id']}/approve", json={})
        time.sleep(0.05)
    return wait_run(client, cid, run_id, timeout=LONG), ran


def test_a_pull_request_off_the_cards_branch_waits_before_any_ask(
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
):
    """1: made from main, the project on release now - no card says `--base main` for a request
    gh would open into release: it waits, as a merge does, and nobody is asked."""
    from tests.test_dal_takim import gh_calls, pushed_main

    bare, log = github
    client, cid, run_id = on_branch(make_client, repo, [step(edit("two", "TWO-agent")), text("A")])
    wait_run(client, cid, run_id, timeout=LONG)
    pushed_main(repo)
    git(repo, "checkout", "-q", "-b", "release")
    model_of(client).by_agent["Lead"] += [take("pull_request"), text("waits")]
    snap = wait_run(client, cid, said_later(client, cid, "a pull request"), timeout=LONG)
    answer = result_of(model_of(client), "t")
    assert answer.startswith("WAITS: made from main, the project is on release now"), answer
    assert snap["commands"] == [] and gh_calls(log) == []


def test_a_push_that_went_is_told_and_the_next_call_only_opens_the_request(
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
    tmp_path,
    monkeypatch,
    push_said,
):
    """2: the push goes, `gh pr create` fails once: the answer says it was pushed, the push's row
    closes 0 and gh's 1; the next call has gh alone and opens it - no second push. (j: its pushed
    commit keeps the first title - here the same, so nothing more is said.)"""
    from app.agent.take_in_texts import PUSHED_ONLY
    from tests.test_dal_takim import gh_calls, pushed_main

    bare, log = github
    once = tmp_path / "fail-once"
    once.write_text("x")
    monkeypatch.setenv("FAKE_GH_FAIL_ONCE", str(once))
    client, cid, run_id = on_branch(make_client, repo, [step(edit("two", "TWO-agent")), text("A")])
    wait_run(client, cid, run_id, timeout=LONG)
    pushed_main(repo)
    model_of(client).by_agent["Lead"] += [take("pull_request"), text("half")]
    snap, ran = approve_all(client, cid, said_later(client, cid, "a pull request"), wait_run)
    answer = result_of(model_of(client), "t")
    sha = git(bare, "rev-parse", "refs/heads/koloni/fix")
    assert answer.startswith(
        PUSHED_ONLY.split("{why}")[0].format(sha=sha[:12], branch="koloni/fix")
    )
    assert answer.count("pushed to origin") == 1 and "no pull request was opened:" not in answer
    assert [(c["command"].split()[:2], c["exit_code"]) for c in snap["commands"]] == [
        (["git", "push"], 0),
        (["gh", "pr"], 1),
    ]
    model_of(client).by_agent["Lead"] += [take("pull_request", id="p2"), text("sent")]
    snap, _ran = approve_all(client, cid, said_later(client, cid, "again"), wait_run)
    assert [one["command"].split()[:2] for one in snap["commands"][2:]] == [["gh", "pr"]]
    assert result_of(model_of(client), "p2").startswith("PULL REQUEST ")
    assert "first try" not in result_of(model_of(client), "p2")
    assert git(bare, "rev-parse", "refs/heads/koloni/fix") == sha
    assert len([one for one in gh_calls(log) if one[:2] == ["pr", "create"]]) == 2


def test_a_retry_with_another_title_says_the_title_its_pushed_commit_kept(
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
    tmp_path,
    monkeypatch,
    push_said,
):
    """j (0.2.1): a retry reuses what was pushed - the commit keeps the first call's title: the
    answer says so, and the card keeps it beside the pull request's own title and body as sent."""
    from app.agent.take_in_texts import KEPT_TITLE
    from tests.test_dal_takim import pushed_main

    bare, _log = github
    once = tmp_path / "fail-once"
    once.write_text("x")
    monkeypatch.setenv("FAKE_GH_FAIL_ONCE", str(once))
    client, cid, run_id = on_branch(make_client, repo, [step(edit("two", "TWO-agent")), text("A")])
    wait_run(client, cid, run_id, timeout=LONG)
    pushed_main(repo)
    model_of(client).by_agent["Lead"] += [take("pull_request"), text("half")]
    wait_run(client, cid, said_later(client, cid, "a pull request"), timeout=LONG)
    sha = git(bare, "rev-parse", "refs/heads/koloni/fix")
    again = call(
        "take_in", {"agent": "Coder", "way": "pull_request", "message": "Fix two, now"}, "p2"
    )
    model_of(client).by_agent["Lead"] += [step(again), text("sent")]
    snap = wait_run(client, cid, said_later(client, cid, "again"), timeout=LONG)
    answer = result_of(model_of(client), "p2")
    assert answer.startswith("PULL REQUEST ") and KEPT_TITLE.format(title="fix two") in answer
    commit = card(snap)["commit"]
    assert (commit["message"], commit["pushed_title"]) == ("Fix two, now", "fix two"), commit
    assert commit["body"] and git(bare, "rev-parse", "refs/heads/koloni/fix") == sha


def test_with_the_project_on_the_cards_branch_its_pull_request_waits_before_any_ask(
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
    push_said,
    monkeypatch,
):
    """Gate (e) of 0.2.1: with the project checked out on the agent's own branch, its pull
    request is off the branch the card was made for - it waits before the push question is asked,
    nothing pushed, no pinned push run. (Where it asks, the question is of `git.push_one`'s own
    commit, never a pinned push of the line's branch: `test_the_orchestrators_pull_request_goes_on
    _one_answer_of_the_push_question`.)"""
    from app.judge import push_judge
    from tests.test_dal_takim import gh_calls, pushed_main

    pinned_ran: list = []
    monkeypatch.setattr(push_judge, "run_pinned", lambda *a: pinned_ran.append(a) or (1, "x"))
    bare, log = github
    client, cid, run_id = on_branch(make_client, repo, [step(edit("two", "TWO-agent")), text("A")])
    wait_run(client, cid, run_id, timeout=LONG)
    pushed_main(repo)
    # (git keeps a branch to one worktree: the user would have to force it - as here)
    git(repo, "switch", "-q", "--ignore-other-worktrees", "koloni/fix")
    model_of(client).by_agent["Lead"] += [take("pull_request"), text("x")]
    snap = wait_run(client, cid, said_later(client, cid, "open a pull request"), timeout=LONG)
    assert result_of(model_of(client), "t").startswith("WAITS: "), result_of(model_of(client), "t")
    assert push_said["asked"] == [] and pinned_ran == [] and snap["commands"] == []
    assert git(bare, "branch", "--list") == "main" and gh_calls(log) == []


def test_a_push_of_a_workflow_file_is_named_to_the_push_question(
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
    push_said,
):
    """6 (gate (d) of 0.2.1): nothing enters the local project by a pull request, so a workflow file
    is pushed - the push question is told so, as a fact (GitHub may run it by itself), no card."""
    from tests.test_claim_scenarios import write
    from tests.test_dal_takim import pushed_main

    coder = [
        step(write(".github/workflows/ci.yml", "on: push\n", "w"), edit("two", "TWO-x")),
        text("A"),
    ]
    client, cid, run_id = on_branch(make_client, repo, coder)
    wait_run(client, cid, run_id, timeout=LONG)
    pushed_main(repo)
    model_of(client).by_agent["Lead"] += [take("pull_request"), text("x")]
    run_id = said_later(client, cid, "a pull request")
    wait_run(client, cid, run_id, timeout=LONG)
    (asked,) = push_said["asked"]
    assert asked["github"] == [".github/workflows/ci.yml"], asked
    assert result_of(model_of(client), "t").startswith("PULL REQUEST ")


# (credentials.py: only a push's own check names it; id_rsa and token.json: names KOLONİ's own
# commit on the branch held back before k-push-2's (6) - committed now, told the same way, S5)
@pytest.mark.parametrize("name", ["credentials.py", "id_rsa", "token.json"])
def test_a_file_named_like_a_secret_for_a_push_is_told_once_then_shown_to_the_judge(
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
    push_said,
    name,
):
    """The owner, 21 Dec 2026: a file named as a secret on the branch is the Orchestrator's to
    decide - take_in's first pull request call tells it the names and asks nothing
    (`take_in_mixin._told_once`); its next goes to the push question, which is shown the names as
    a typed push's (`"secrets"`)."""
    from app.agent.take_in_texts import NAMED_TOLD
    from tests.test_claim_scenarios import write
    from tests.test_dal_takim import pushed_main

    coder = [step(write(name, "KEY = 'x'\n", "w"), edit("two", "TWO-x")), text("A")]
    client, cid, run_id = on_branch(make_client, repo, coder)
    wait_run(client, cid, run_id, timeout=LONG)
    pushed_main(repo)
    lead = [take("pull_request"), take("pull_request", id="t2"), text("x")]
    model_of(client).by_agent["Lead"] += lead
    run_id = said_later(client, cid, "a pull request")
    wait_run(client, cid, run_id, timeout=LONG)
    first = result_of(model_of(client), "t")
    assert NAMED_TOLD.split("{files}")[0] + name in first, first
    (asked,) = push_said["asked"]
    assert asked["secrets"] == [name], asked
    assert result_of(model_of(client), "t2").startswith("PULL REQUEST ")


def test_with_no_judge_model_take_ins_pull_request_keeps_the_names_on_its_records_and_rows(
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
    monkeypatch,
):
    # (k-push review 7, 1 and 3: nobody could look, so the record is the only place the user learns
    # what went - each command's, the pull request's row and take_in's)
    from app.db.models import Command, Project
    from app.nights import decisions
    from tests.test_claim_scenarios import write
    from tests.test_dal_takim import pushed_main

    monkeypatch.setattr("app.agent.judge_mixin.judge_pick", lambda *_a, **_k: None)
    coder = [step(write("credentials.py", "KEY = 'x'\n", "w"), edit("two", "TWO-x")), text("A")]
    client, cid, run_id = on_branch(make_client, repo, coder)
    wait_run(client, cid, run_id, timeout=LONG)
    pushed_main(repo)
    lead = [take("pull_request"), take("pull_request", id="t2"), text("x")]
    model_of(client).by_agent["Lead"] += lead
    wait_run(client, cid, said_later(client, cid, "Open a pull request."), timeout=LONG)
    assert result_of(model_of(client), "t2").startswith("PULL REQUEST ")
    with client.app.state.session_factory() as session:
        sent = [one.judged or {} for one in session.query(Command).all()]
        pid = session.query(Project).one().id
        rows = [one.what for one in decisions.of(session, pid).rows]
    assert sent and all(one.get("secrets") == ["credentials.py"] for one in sent), sent
    mark = "(files named like secrets: credentials.py)"
    assert [one for one in rows if one.startswith("Opened a pull request") and mark in one], rows
    assert [one for one in rows if one.startswith("Sent Coder") and mark in one], rows


def test_a_discard_keeps_a_worktree_whose_head_is_a_commit_on_no_branch(
    make_client, wait_run, project_dir
):
    """4: a detached HEAD with a commit no branch holds - the discard never drops it."""
    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    folder = Path(card(snap)["kept_in"])
    git(folder, "checkout", "-q", "--detach")
    (folder / "extra.txt").write_text("x\n")
    git(folder, "add", "extra.txt")
    git(folder, "-c", "user.name=a", "-c", "user.email=a@b", "commit", "-qm", "off branch")
    sha = git(folder, "rev-parse", "HEAD")
    tip = git(project_dir, "rev-parse", "koloni/two")
    model_of(client).by_agent["Lead"] += [take("discard"), text("left")]
    snap = wait_run(client, cid, said_later(client, cid, "drop it"), timeout=LONG)
    assert folder.exists() and git(folder, "rev-parse", "HEAD") == sha
    # (7: the true reason - its HEAD, not files left uncommitted)
    on = {"branch": "koloni/two", "tip": tip[:12], "folder": masking.masked(str(folder))}
    where = LEFT_OFF_BRANCH.format(**on)
    assert result_of(model_of(client), "t") == DISCARDED.format(name="Coder", where=where)
    assert card(snap)["taken"]["left"] == str(folder)
    gone_on(client, cid, wait_run)  # (on its branch, free to check out: as it was, it says)
    assert "work stays discarded" in result_of(model_of(client), "m")


def test_a_discard_whose_folder_could_not_be_deleted_says_what_the_next_start_leaves(
    make_client, wait_run, project_dir, monkeypatch
):
    """7c: the folder held nothing of its own, its delete failed: the answer and the card say what
    is true after the next start's sweep - the branch, no folder."""
    from app.agent.merge import recover_copies
    from app.workspace import copies

    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    folder = Path(card(snap)["kept_in"])
    tip = git(project_dir, "rev-parse", "koloni/two")

    def held_open(*_args, **_more):
        raise OSError("held open")

    monkeypatch.setattr(copies, "remove", held_open)
    model_of(client).by_agent["Lead"] += [take("discard"), text("left")]
    snap = wait_run(client, cid, said_later(client, cid, "drop it"), timeout=LONG)
    where = LEFT_ON_BRANCH.format(branch="koloni/two", tip=tip[:12])
    assert result_of(model_of(client), "t") == DISCARDED.format(name="Coder", where=where)
    assert "left" not in card(snap)["taken"]
    monkeypatch.undo()
    runner = client.app.state.runner
    # Way back: not while that folder is there, then as any.
    model_of(client).by_agent["Lead"] += [take("back", "b1"), text("not yet")]
    snap = wait_run(client, cid, said_later(client, cid, "bring it back"), timeout=LONG)
    assert result_of(model_of(client), "b1").startswith("NOT BACK: ")
    assert card(snap)["status"] == "discarded"
    recover_copies(runner._factory, runner.settings.runtime_root)
    assert not folder.exists() and git(project_dir, "rev-parse", "koloni/two") == tip
    model_of(client).by_agent["Lead"] += [take("back", "b2"), text("it waits again")]
    snap = wait_run(client, cid, said_later(client, cid, "bring it back"), timeout=LONG)
    assert result_of(model_of(client), "b2").startswith("BACK ON ITS CARD")
    assert card(snap)["status"] == "kept"


@pytest.mark.parametrize(
    ("since", "left"),
    [
        ("nothing", False),
        ("the project went on", False),
        ("kept", True),
        ("kept, and merged in another project of the same history", True),
        ("a commit more", True),
        ("git reset --hard", True),
        ("undo of the last commit", True),
        ("the branch it went into is gone", True),
    ],
)
def test_a_merged_branch_whose_folder_could_not_be_deleted_goes_with_it_at_the_next_start(
    make_client, wait_run, project_dir, monkeypatch, since, left
):
    """Only at the commit its merge took in, not where the user kept it - and not where that merge
    was taken back since: the branch is then all that holds its commits."""
    from app.agent.merge import recover_copies
    from app.db.models import Agent, Conversation, Merge, Project, Run
    from app.git import undo_commit
    from app.workspace import copies

    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    folder = Path(card(snap)["kept_in"])

    def held_open(*_args, **_more):
        raise OSError("held open")

    monkeypatch.setattr(copies, "remove", held_open)
    body = {"keep_branch": since.startswith("kept")}
    at = f"/api/merges/{card(snap)['id']}/approve"
    assert client.post(at, json=body).status_code == 200
    snap = client.get(f"/api/conversations/{cid}").json()
    assert card(snap)["status"] == "applied" and folder.exists()
    assert "koloni/two" in branches(project_dir)
    if since == "the project went on":
        (project_dir / "lines.txt").write_text("another text\n", encoding="utf-8")
    if since.startswith("kept, "):
        with client.app.state.runner._factory() as session:
            ours = session.get_one(Merge, card(snap)["id"])
            session.add(Project(id="p2", name="twin", root_path=str(project_dir) + "-twin"))
            session.flush()
            session.add(Conversation(id="c2", project_id="p2"))
            session.flush()
            session.add(Run(id="r2", conversation_id="c2", status="completed"))
            session.flush()
            session.add(Agent(id="a2", run_id="r2", role_name="Coder", tools=[]))
            session.flush()
            told = {**ours.commit, "notes": []}
            session.add(
                Merge(
                    run_id="r2",
                    agent_id="a2",
                    files=[],
                    status="applied",
                    branch=ours.branch,
                    commit=told,
                )
            )
            session.commit()
    if since == "a commit more":
        git(folder, "commit", "-q", "--allow-empty", "-m", "since")
    if since == "git reset --hard":
        git(project_dir, "reset", "-q", "--hard", "HEAD~1")
    if since == "undo of the last commit":
        undo_commit(project_dir)
    if since == "the branch it went into is gone":  # (git cannot say)
        git(project_dir, "branch", "-m", "elsewhere")
    monkeypatch.undo()
    runner = client.app.state.runner
    recover_copies(runner._factory, runner.settings.runtime_root)
    assert not folder.exists()
    assert ("koloni/two" in branches(project_dir)) is left


def test_a_second_call_is_told_what_was_done_not_that_it_is_in(make_client, wait_run, project_dir):
    """5: after a discard, a second discard and a merge are told it was discarded - never that the
    work is in the project."""
    from app.agent.take_in_texts import ALREADY_DISCARDED

    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    lead = [take("discard"), take("discard", id="d2"), take("merge", id="m"), text("x")]
    model_of(client).by_agent["Lead"] += lead
    wait_run(client, cid, said_later(client, cid, "drop it"), timeout=LONG)
    for one in ("d2", "m"):
        assert result_of(model_of(client), one) == ALREADY_DISCARDED.format(name="Coder")


def test_a_discard_of_a_card_kept_for_a_reason_but_a_secret_goes(
    make_client, wait_run, project_dir
):
    """11 (the owner's decision): only the three secret kinds keep a card from take_in's discard;
    a branch whose commit git refused, or with no start, may be discarded - nothing is destroyed."""
    from app.db.models import Merge

    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    with client.app.state.runner._factory() as session:
        merge = session.get_one(Merge, card(snap)["id"])
        merge.taken = {"waits": True, "why": "its branch koloni/two could not be committed: x"}
        session.commit()
    model_of(client).by_agent["Lead"] += [take("discard"), text("x")]
    snap = wait_run(client, cid, said_later(client, cid, "drop it"), timeout=LONG)
    assert result_of(model_of(client), "t").startswith("DISCARDED: ")
    assert card(snap)["status"] == "discarded" and "koloni/two" in branches(project_dir)


def test_a_pull_request_or_a_discard_is_never_stamped_as_the_plans(monkeypatch):
    """10: "on the plan you approved" only of a merge - a plan names the work it takes in, never
    a push or a discard."""
    from app.agent import take_in_ways
    from app.agent.ctx import Ctx
    from app.db.models import Merge

    monkeypatch.setattr(take_in_ways, "plan_work", lambda *_args: "plan")
    lead = Ctx("r", "c", None, "lead", "Lead", (), 0)
    merge = Merge(taken={"waits": True})
    assert take_in_ways._by_lead(None, lead, merge, None, ["a.txt"], merged=True)["plan"] is True
    assert "plan" not in take_in_ways._by_lead(None, lead, merge, None, [])


def test_decided_for_you_says_a_discard_and_a_pull_request_by_what_was_done(
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
    push_said,
):
    """13: the decision rows of the model's pull request and discard - its text as sent too (f)."""
    from tests.test_dal_takim import pushed_main

    client, cid, run_id = on_branch(make_client, repo, [step(edit("two", "TWO-agent")), text("A")])
    wait_run(client, cid, run_id, timeout=LONG)
    pushed_main(repo)
    model_of(client).by_agent["Lead"] += [take("pull_request", said="open a PR"), text("x")]
    approve_all(client, cid, said_later(client, cid, "open a PR"), wait_run)
    pid = client.get("/api/projects").json()[0]["id"]
    (row,) = [
        r
        for r in client.get(f"/api/projects/{pid}/decisions").json()["rows"]
        if r["kind"] == "take_in"
    ]
    url = "https://github.com/owner/repo/pull/7"
    assert row["what"].startswith(
        f'Sent Coder\'s work as a pull request ({url}), titled "fix two", its text "'
    ), row["what"]
    assert row["what"].endswith('" - quoting your words'), row["what"]
    assert row["undo_reason"] == "the pull request is on GitHub: close it there"


def test_decided_for_you_says_a_discard_left_the_branch(make_client, wait_run, project_dir):
    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    model_of(client).by_agent["Lead"] += [take("discard"), text("left")]
    wait_run(client, cid, said_later(client, cid, "drop it"), timeout=LONG)
    pid = client.get("/api/projects").json()[0]["id"]
    (row,) = [
        r
        for r in client.get(f"/api/projects/{pid}/decisions").json()["rows"]
        if r["kind"] == "take_in"
    ]
    assert (
        row["what"] == "Threw away Coder's work, left on branch koloni/two - on its own judgement"
    )
    # (G69: said as it was then - its agent may go on there, and merge it, later)
    assert row["undo_reason"] == "it was left on branch koloni/two when it was thrown away"


def test_a_stop_while_the_push_question_is_asked_sends_nothing(
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
    push_said,
):
    """12 (0.2.1: both rows go on one answer, nothing waits between them): a Stop while the push
    question is asked - no row is let go, nothing is sent, the card still waits."""
    from tests.test_dal_takim import gh_calls, pushed_main

    bare, log = github
    client, cid, run_id = on_branch(make_client, repo, [step(edit("two", "TWO-agent")), text("A")])
    wait_run(client, cid, run_id, timeout=LONG)
    pushed_main(repo)
    model_of(client).by_agent["Lead"] += [take("pull_request"), text("x")]
    push_said["hold"].set()
    run_id = said_later(client, cid, "a pull request")
    assert push_said["entered"].wait(scaled(30)), "the push question was never asked"
    client.post(f"/api/runs/{run_id}/cancel")
    snap = wait_run(client, cid, run_id, timeout=LONG)
    push_said["hold"].clear()
    assert [one for one in snap["commands"] if one["status"] not in ("refused",)] == []
    assert git(bare, "branch", "--list") == "main" and gh_calls(log) == []
    assert card(snap)["status"] == "kept"


def test_a_refused_merge_after_a_push_that_went_says_why_the_merge_waits(
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
    tmp_path,
    monkeypatch,
    push_said,
):
    """2nd re-check, 1: the push went, gh failed (PUSHED); the user then commits a clashing change
    and the model merges: its own WAITS, never "PUSHED ... call pull_request again"."""
    from app.agent.take_in_texts import CONFLICTED
    from tests.test_dal_takim import pushed_main

    _bare, _log = github
    once = tmp_path / "fail-once"
    once.write_text("x")
    monkeypatch.setenv("FAKE_GH_FAIL_ONCE", str(once))
    client, cid, run_id = on_branch(make_client, repo, [step(edit("two", "TWO-agent")), text("A")])
    wait_run(client, cid, run_id, timeout=LONG)
    pushed_main(repo)
    model_of(client).by_agent["Lead"] += [take("pull_request"), text("half")]
    approve_all(client, cid, said_later(client, cid, "a pull request"), wait_run)
    assert result_of(model_of(client), "t").startswith("PUSHED ")
    (repo / "lines.txt").write_bytes((repo / "lines.txt").read_bytes().replace(b"two", b"TWO-user"))
    git(repo, "commit", "-qam", "the user's own")
    model_of(client).by_agent["Lead"] += [take("merge", id="m"), text("x")]
    approve_all(client, cid, said_later(client, cid, "just merge it"), wait_run)
    answer = result_of(model_of(client), "m")
    assert answer.startswith("WAITS: ") and CONFLICTED.split("{files}")[0] in answer, answer


def test_a_steering_file_beside_claude_settings_does_not_hold_the_pull_request(
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
    push_said,
):
    """2nd re-check, 2: a pull request brings nothing into the project - only the secret kinds
    hold it; AGENTS.md beside .claude/settings.json is sent on the push question's yes."""
    from tests.test_claim_scenarios import write
    from tests.test_dal_takim import pushed_main

    writes = step(write("AGENTS.md", "x\n", "w"), write(".claude/settings.json", "{}\n", "w2"))
    client, cid, run_id = on_branch(make_client, repo, [writes, text("A")])
    wait_run(client, cid, run_id, timeout=LONG)
    pushed_main(repo)
    model_of(client).by_agent["Lead"] += [take("pull_request"), text("x")]
    approve_all(client, cid, said_later(client, cid, "a pull request"), wait_run)
    answer = result_of(model_of(client), "t")
    assert answer.startswith("PULL REQUEST "), answer


def test_a_hold_read_from_the_last_fetch_says_so(
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
):
    """2nd re-check, 3: origin holds the user's commit, this repository never fetched it - the
    look before the asks reads only what was fetched, and its sentence says so."""
    bare, _log = github
    client, cid, run_id = on_branch(make_client, repo, [step(edit("two", "TWO-agent")), text("A")])
    wait_run(client, cid, run_id, timeout=LONG)
    # (origin takes the commits itself: after a push from the project by origin's address the
    # look found nothing unpushed on GitHub's runners - most likely their newer git moved
    # refs/remotes/origin/main, as moving it by hand does here)
    git(bare, "fetch", "-q", str(repo), "main:main")
    unfetched = (git(repo, "for-each-ref", "refs/remotes/origin/"), git(bare, "rev-parse", "main"))
    assert unfetched == ("", git(repo, "rev-parse", "main")), unfetched
    model_of(client).by_agent["Lead"] += [take("pull_request"), text("x")]
    snap = wait_run(client, cid, said_later(client, cid, "a pull request"), timeout=LONG)
    answer = result_of(model_of(client), "t")
    fetched = (
        "That is as this repository last fetched origin: only if you judge that fetch may be old"
    )
    assert answer.startswith("WAITS: ") and fetched in answer and snap["commands"] == [], answer
    # (G72: the way out for the user last - a model obeys the last order alone)
    way_out = (
        "Else the user can push them first, or press Open pull request on its card, which shows "
        "its files. Nothing was done with it: it waits on its card - say why and what can be done "
        "next: by you where its reason says so, else by the user."
    )
    assert answer.endswith(way_out), answer


def test_a_card_the_user_discarded_while_the_asks_waited_is_told_as_decided(
    make_client,
    wait_run,
    repo,
    github,  # noqa: F811
    push_said,
):
    """2nd re-check, 9: the user's own Discard while the push question was asked."""
    from app.agent.take_in_texts import DECIDED
    from tests.test_dal_takim import pushed_main

    bare, _log = github
    client, cid, run_id = on_branch(make_client, repo, [step(edit("two", "TWO-agent")), text("A")])
    snap = wait_run(client, cid, run_id, timeout=LONG)
    pushed_main(repo)
    model_of(client).by_agent["Lead"] += [take("pull_request"), text("x")]
    push_said["hold"].set()
    run_id = said_later(client, cid, "a pull request")
    assert push_said["entered"].wait(scaled(30)), "the push question was never asked"
    assert client.post(f"/api/merges/{card(snap)['id']}/reject").status_code == 200
    push_said["hold"].clear()
    wait_run(client, cid, run_id, timeout=LONG)
    answer = result_of(model_of(client), "t")
    assert answer == DECIDED.format(name="Coder", how="discarded"), answer
    assert git(bare, "branch", "--list") == "main"
