"""What KOLONİ's own end cut off - closed, or its process killed, while agents worked - is held as a
Stop leaves it (0.2.1, live 22 Dec 2026): on the agent's branch, on a card the Orchestrator can take
in, send its agent on from or discard. Until then a killed KOLONİ's work was a kept card of the
user's alone, and "go on" ended with nothing in the project."""

import asyncio
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.agent import AgentRunner
from app.agent.take_in_texts import CARD_CHANGED, DISCARDED, USERS_CARD, USERS_TAKES, WAITS
from app.agent.waiting import CUT_OFF_FACT
from tests.conftest import Gate, scaled
from tests.test_chat_flow import text
from tests.test_hidden_secret_scenarios import asked, give, waits
from tests.test_parallel import until
from tests.test_spawn import begin, call, step
from tests.test_take_in_branch import branches, line, snap_of, worktrees
from tests.test_take_in_scenarios import ORIGIN, edit, git, meanwhile, needs_git, ready, start
from tests.test_take_in_tool import SPAWN, again, result_of, started, take

pytestmark = needs_git

ENDS = pytest.mark.parametrize("end", ["closed", "killed"])
TWO, THREE = edit("two", "TWO-agent"), edit("three", "THREE-agent", id="e2")


@pytest.fixture
def cut_off(make_client, project_dir):
    """`cut_off(*coder)`: a chat whose Coder did `coder` and is at work as KOLONİ ends -
    `closed`, or `killed`: its process gone with nothing done (the first app is left standing, held,
    and a second opens on the same data) -, then `starts(lead, coder)`: KOLONİ started again."""
    held = Gate()

    def ended(*coder, wait=True):
        client, _pid, cid, _run = start(
            make_client,
            project_dir,
            [*coder, held.step(text("done"))],
            lead=[SPAWN, text("x")],
            repo=True,
        )
        if wait:
            started(held)
        return client, cid

    def starts(before, end, lead=(), coder=()):
        if end == "closed":
            before.__exit__(None, None, None)
        client, model = make_client({"Lead": list(lead), "Coder": list(coder)})
        client.headers["Origin"] = ORIGIN
        return client, model

    ended.starts = starts
    return ended


def tree_of(client, cid, project_dir):
    """The Coder's worktree."""
    (coder,) = snap_of(client, cid)["agents"][1:]
    return next((project_dir / ".koloni" / "worktrees").glob(f"*/{coder['id']}/tree"))


def cards(client, cid):
    return [m for m in snap_of(client, cid)["merges"] if m["status"] == "kept"]


def waiting_in(snap):
    return [m for m in snap["merges"] if (m["taken"] or {}).get("waits")]


def settled(client, cid):
    """The chat's one card, once its work is on its branch."""
    snap = until(client, cid, waiting_in)
    (card,) = [m for m in snap["merges"] if m["status"] == "kept"]
    return card


def said(client, cid, words):
    return [m["content"] for m in snap_of(client, cid)["messages"] if words in m["content"]]


WENT_ON = "Coder went on with this work in a later answer."
HALF_DONE = 'may be half done. Write "go on" to have it finished.'


def told_plainly(client, cid, who):
    """The user reads it once, in the answer's own line of where its work is - never the facts
    the Orchestrator reads (live, 30 Dec 2026: "WAITS: Coder #163462's work is not in ...")."""
    (line_,) = [m for m in snap_of(client, cid)["messages"] if HALF_DONE in m["content"]]
    assert line_["role"] == "landed" and "Not in the project yet: " in line_["content"], line_
    assert f"KOLONİ closed while {who} at work: " in line_["content"], line_
    assert not said(client, cid, "WAITS: ") and not said(client, cid, CUT_OFF_FACT)


@ENDS
def test_what_was_cut_off_waits_on_its_branch_and_take_in_brings_it_in(
    cut_off, project_dir, wait_run, end
):
    client, cid = cut_off(step(TWO))
    status = step(call("read_status", {}, "r"))
    client, model = cut_off.starts(client, end, [status, take(), text("in")])
    card = settled(client, cid)
    assert card["branch"]["cut_short"] == "cut_off"
    told_plainly(client, cid, "Coder was")
    # (asked at once: its answer begins once the work is on its card)
    snap = again(client, cid, "Go on where it stopped and finish it", wait_run)
    assert result_of(model, "t").startswith("MERGED "), result_of(model, "t")
    assert line(project_dir) == "TWO-agent" and branches(project_dir) == ""
    assert [m["status"] for m in snap["merges"]] == ["applied"]
    system = model.calls_of["Lead"][0][0]["content"]
    assert CUT_OFF_FACT in system and CUT_OFF_FACT in result_of(model, "r")
    assert not said(client, cid, HALF_DONE)  # (in the project now: nothing of it is asked)


@ENDS
def test_told_to_go_on_its_agent_works_on_in_the_same_copy(cut_off, project_dir, wait_run, end):
    client, cid = cut_off(step(TWO))
    go_on = step(call("message_agent", {"to": "Coder", "message": "finish it"}, "m"))
    look = step(call("read_file", {"path": "lines.txt"}, "l"))
    lead = [go_on, take(), text("in")]
    client, model = cut_off.starts(client, end, lead, [look, step(THREE), text("done")])
    folder = settled(client, cid)["kept_in"]
    snap = again(client, cid, "go on", wait_run)
    assert "TWO-agent" in result_of(model, "l", "Coder")
    assert result_of(model, "t").startswith("MERGED "), result_of(model, "t")
    assert [line(project_dir, n) for n in (1, 2)] == ["TWO-agent", "THREE-agent"]
    assert not os.path.exists(folder) and branches(project_dir) == ""
    assert not [m for m in snap["merges"] if m["status"] == "kept"]
    # (the old answer's line no longer says that it waits, nor asks for a "go on")
    first = snap["runs"][0]["id"]
    lines = [
        m["content"] for m in snap["messages"] if (m["run_id"], m["role"]) == (first, "landed")
    ]
    assert lines == [WENT_ON] and not said(client, cid, HALF_DONE)


@ENDS
def test_an_agent_sent_on_and_cut_off_again_waits_again(cut_off, project_dir, wait_run, end):
    """The one sent on in a later answer works in the folder of the agent it goes on from."""
    client, cid = cut_off(step(TWO))
    held = Gate()
    go_on = step(call("message_agent", {"to": "Coder", "message": "finish it"}, "m"))
    coder = [step(THREE), held.step(text("done"))]
    client, model = cut_off.starts(client, end, [go_on, text("x")], coder)
    folder = settled(client, cid)["kept_in"]
    client.post(f"/api/conversations/{cid}/messages", json={"content": "go on"})
    started(held)
    client, model = cut_off.starts(client, end, [take(), text("in")])
    card = settled(client, cid)
    assert card["kept_in"] == folder and [f["path"] for f in card["files"]] == ["lines.txt"]
    until(client, cid, lambda _snap: said(client, cid, HALF_DONE))
    assert len(said(client, cid, HALF_DONE)) == len(said(client, cid, WENT_ON)) == 1
    again(client, cid, "take it in", wait_run)
    assert result_of(model, "t").startswith("MERGED "), result_of(model, "t")
    assert [line(project_dir, n) for n in (1, 2)] == ["TWO-agent", "THREE-agent"]


@ENDS
def test_the_orchestrator_discards_it_and_nothing_ran_before_it_was_asked(
    cut_off, project_dir, wait_run, end
):
    client, cid = cut_off(step(TWO))
    runs = snap_of(client, cid)["runs"]
    drop = step(call("take_in", {"agent": "Coder", "way": "discard"}, "t"))
    client, model = cut_off.starts(client, end, [drop, text("left")])
    folder = settled(client, cid)["kept_in"]
    time.sleep(1)  # (what would be woken by its card is, by now)
    assert model.calls_of == {} and len(snap_of(client, cid)["runs"]) == len(runs)
    again(client, cid, "drop it", wait_run)
    assert result_of(model, "t").startswith(DISCARDED.split("{name}")[0]), result_of(model, "t")
    # (its worktree goes, its branch stays: `LEFT_ON_BRANCH` - as of any work it discards)
    assert "koloni/coder-" in branches(project_dir) and not os.path.exists(folder)
    assert line(project_dir) == "two" and cards(client, cid) == []


@ENDS
def test_the_users_discard_deletes_it(cut_off, project_dir, end):
    client, cid = cut_off(step(TWO))
    client, _model = cut_off.starts(client, end)
    (card,) = cards(client, cid)
    # (a click before the work is on its branch waits for it)
    assert client.post(f"/api/merges/{card['id']}/reject").status_code == 200
    assert branches(project_dir) == "" and worktrees(project_dir) == 1
    assert line(project_dir) == "two" and not os.path.exists(card["kept_in"])


@ENDS
@pytest.mark.parametrize("dirty", [False, True])
def test_an_agent_with_nothing_written_leaves_no_card_and_no_branch(
    cut_off, project_dir, end, dirty
):
    """...where it began from the user's uncommitted work too: its branch is at a commit of its own
    (the snapshot), no work of the agent's."""
    if dirty:
        ready(project_dir)
        (project_dir / "notes.txt").write_text("the user's own\n")
    look = step(call("run_command", {"command": "git status"}, "c"))
    client, cid = cut_off(look)
    assert "koloni/coder-" in branches(project_dir)
    client, _model = cut_off.starts(client, end)
    assert cards(client, cid) == [] and branches(project_dir) == ""
    assert worktrees(project_dir) == 1 and not said(client, cid, "KOLONİ closed")


@ENDS
def test_with_nothing_but_what_git_ignores_written_its_files_stay_on_the_users_card(
    cut_off, project_dir, end
):
    """Nothing of it can be committed: its folder is all there is of it, the user's to look at."""
    (project_dir / ".gitignore").write_text("*.log\n")
    write = call("write_file", {"path": "made.log", "content": "x\n"}, "w")
    client, cid = cut_off(step(write))
    tree = tree_of(client, cid, project_dir)
    for _start in range(2):
        client, _model = cut_off.starts(client, end)
        until(client, cid, lambda s: any("KOLONİ closed" in m["content"] for m in s["messages"]))
        (card,) = cards(client, cid)
        # (closed: its branch's card, which says that there is nothing to put in; killed: a kept one)
        assert (card["branch"] or {"only_ignored": card["taken"] is None})["only_ignored"]
        assert (tree / "made.log").read_text() == "x\n"
    assert client.post(f"/api/merges/{card['id']}/reject").status_code == 200
    assert not tree.exists()


def held_settling(monkeypatch):
    """The settling of what was cut off held until `.set()`: as slow as a big project's is."""
    go, real = threading.Event(), AgentRunner._cut_off_one

    async def slow(self, merge_id):
        while not go.is_set():
            await asyncio.sleep(0.02)
        return await real(self, merge_id)

    monkeypatch.setattr(AgentRunner, "_cut_off_one", slow)
    return go


def clicked(client, card, decision, go):
    """A click on a card made before its work was settled, answered once it is (`go`)."""
    with ThreadPoolExecutor(1) as pool:
        answer = pool.submit(client.post, f"/api/merges/{card['id']}/{decision}")
        runner = client.app.state.runner
        end = time.monotonic() + scaled(10)
        while card["id"] not in runner._deciding and time.monotonic() < end:
            time.sleep(0.02)
        assert card["id"] in runner._deciding and not answer.done()
        go.set()
        return answer.result(timeout=scaled(60))


def test_take_in_clicked_before_it_was_on_its_branch_is_asked_again(
    cut_off, project_dir, monkeypatch
):
    """(Review: a `.env` its branch card names first went into main's history on such a click.)"""
    env = call("write_file", {"path": ".env", "content": "TOKEN=abc123456789\n"}, "w")
    client, cid = cut_off(step(TWO, env))
    head = git(project_dir, "rev-parse", "HEAD")
    go = held_settling(monkeypatch)
    client, _model = cut_off.starts(client, "killed")
    (card,) = cards(client, cid)
    answer = clicked(client, card, "approve", go)
    assert (answer.status_code, answer.json()["detail"]) == (409, CARD_CHANGED)
    assert git(project_dir, "rev-parse", "HEAD") == head and line(project_dir) == "two"
    assert settled(client, cid)["id"] == card["id"]


def test_discard_clicked_before_it_was_on_its_branch_is_carried_out(
    cut_off, project_dir, monkeypatch
):
    client, cid = cut_off(step(TWO))
    go = held_settling(monkeypatch)
    client, _model = cut_off.starts(client, "killed")
    (card,) = cards(client, cid)
    assert clicked(client, card, "reject", go).status_code == 200
    assert not cards(client, cid) and line(project_dir) == "two"


def test_an_empty_branch_checked_out_elsewhere_stays(cut_off, project_dir, tmp_path):
    client, cid = cut_off(step(call("run_command", {"command": "git status"}, "c")))
    name = branches(project_dir).strip("+* \n")
    git(project_dir, "worktree", "add", "-q", "--force", str(tmp_path / "mine"), name)
    client, _model = cut_off.starts(client, "killed")
    assert name in branches(project_dir) and worktrees(project_dir) == 2
    assert git(tmp_path / "mine", "rev-parse", "HEAD") == git(project_dir, "rev-parse", name)


def test_a_branch_with_its_agents_own_commit_is_never_taken_as_empty(cut_off, project_dir):
    client, cid = cut_off(step(TWO))
    (first,) = snap_of(client, cid)["agents"][1:]
    tree = next((project_dir / ".koloni" / "worktrees").glob(f"*/{first['id']}/tree"))
    git(tree, "commit", "-qam", "mine")
    meanwhile(project_dir, "two", "TWO-agent")  # (the project holds the same: nothing to show)
    cut_off.starts(client, "killed")
    assert "koloni/coder-" in branches(project_dir)


def test_a_second_restart_says_it_once_and_keeps_it(cut_off, project_dir, wait_run):
    client, cid = cut_off(step(TWO))
    client, _model = cut_off.starts(client, "killed")
    first = settled(client, cid)
    tip = git(project_dir, "rev-parse", first["branch"]["name"])
    client, model = cut_off.starts(client, "closed", [take(), text("in")])
    second = settled(client, cid)
    assert second["id"] == first["id"] and second["files"] == first["files"]
    assert git(project_dir, "rev-parse", second["branch"]["name"]) == tip
    told_plainly(client, cid, "Coder was")
    again(client, cid, "take it in", wait_run)
    assert result_of(model, "t").startswith("MERGED ") and line(project_dir) == "TWO-agent"


def test_ended_again_before_it_was_on_its_branch_the_next_start_puts_it_there(
    cut_off, project_dir, monkeypatch
):
    from app.agent import AgentRunner

    client, cid = cut_off(step(TWO))
    with monkeypatch.context() as off:
        off.setattr(AgentRunner, "settle_cut_off", lambda self: None)
        client, _model = cut_off.starts(client, "killed")
        assert not cards(client, cid)[0]["taken"]
    client, _model = cut_off.starts(client, "killed")
    assert settled(client, cid)["branch"]["name"].startswith("koloni/coder-")
    told_plainly(client, cid, "Coder was")


def test_the_project_moved_meanwhile(cut_off, project_dir, wait_run):
    client, cid = cut_off(step(TWO))
    (project_dir / "other.txt").write_text("the user's\n")
    git(project_dir, "add", "other.txt")
    git(project_dir, "commit", "-qm", "the user's own")
    client, model = cut_off.starts(client, "killed", [take(), text("in")])
    again(client, cid, "take it in", wait_run)
    assert result_of(model, "t").startswith("MERGED "), result_of(model, "t")
    assert line(project_dir) == "TWO-agent" and (project_dir / "other.txt").exists()


def test_a_known_secret_in_it_is_held_as_on_a_stop(cut_off, project_dir, wait_run):
    """A provider's key: not committed, its card the user's alone."""
    from app.db.models import Provider

    key = "sk-made-up-0123456789abcdef0123456789"
    write = call("write_file", {"path": "made.txt", "content": "nothing yet\n"}, "w")
    client, cid = cut_off(step(TWO, write))
    (coder,) = snap_of(client, cid)["agents"][1:]
    tree = next((project_dir / ".koloni" / "worktrees").glob(f"*/{coder['id']}/tree"))
    (tree / "made.txt").write_text(f"{key}\n")
    with client.app.state.session_factory() as session:
        session.query(Provider).first().api_key = key
        session.commit()
    client, model = cut_off.starts(client, "killed", [take(), text("it waits")])
    card = settled(client, cid)
    again(client, cid, "take it in", wait_run)
    assert result_of(model, "t").startswith(WAITS.split("{why}")[0]), result_of(model, "t")
    assert key not in git(project_dir, "log", "-p", card["branch"]["name"])
    assert (tree / "made.txt").exists() and line(project_dir) == "two"


def test_where_a_secret_was_given_on_a_card_it_stays_the_users(cut_off, project_dir, wait_run):
    """Its value went with the process: nothing can look for it, so nothing is committed."""
    client, cid = cut_off(*waits(), step(TWO), wait=False)
    give(client, asked(client, cid)["id"])
    until(client, cid, lambda s: any(c["status"] == "in_copy" for c in s["file_changes"]))
    tip = git(project_dir, "rev-parse", branches(project_dir).strip("+ "))
    client, model = cut_off.starts(client, "killed", [take(), text("it waits")])
    again(client, cid, "take it in", wait_run)
    (card,) = cards(client, cid)
    assert not (card["taken"] or {}).get("waits") and card["branch"] is None
    assert git(project_dir, "rev-parse", branches(project_dir).strip("+ ")) == tip
    assert "its changes so far are kept on a card" in said(client, cid, "KOLONİ closed")[0]
    folder, offers = card["kept_in"], USERS_TAKES
    told = USERS_CARD.format(name="Coder", files="1 file", folder=folder, offers=offers)
    assert told in result_of(model, "t")


def test_with_its_projects_folder_away_koloni_starts_and_the_card_stays(cut_off, project_dir):
    client, cid = cut_off(*waits(), step(TWO), wait=False)  # (a kept card, the user's)
    give(client, asked(client, cid)["id"])
    until(client, cid, lambda s: any(c["status"] == "in_copy" for c in s["file_changes"]))
    client, _model = cut_off.starts(client, "killed")
    (card,) = cards(client, cid)
    client.__exit__(None, None, None)
    away = project_dir.with_name("away")
    project_dir.rename(away)
    client, _model = cut_off.starts(client, "killed")
    assert [one["id"] for one in cards(client, cid)] == [card["id"]]
    away.rename(project_dir)
    client, _model = cut_off.starts(client, "killed")
    assert [one["id"] for one in cards(client, cid)] == [card["id"]]


def test_a_refused_commit_is_the_users_card_as_on_a_stop(cut_off, project_dir, wait_run):
    client, cid = cut_off(step(TWO))
    (coder,) = snap_of(client, cid)["agents"][1:]
    tree = next((project_dir / ".koloni" / "worktrees").glob(f"*/{coder['id']}/tree"))
    git(tree, "switch", "-qc", "elsewhere")
    client, model = cut_off.starts(client, "killed", [take(), text("it waits")])
    again(client, cid, "take it in", wait_run)
    assert "could not be committed" in result_of(model, "t"), result_of(model, "t")
    assert CUT_OFF_FACT in model.calls_of["Lead"][0][0]["content"]
    (card,) = cards(client, cid)
    assert card["branch"]["cut_short"] == "cut_off" and "committed" in card["branch"]["note"]
    assert len(said(client, cid, HALF_DONE)) == 1 and not said(client, cid, "WAITS: ")
    assert (tree / "lines.txt").exists() and line(project_dir) == "two"


@ENDS
@pytest.mark.parametrize("both", [True, False])
def test_two_cut_off_together_are_said_once_and_go_in(
    make_client, project_dir, wait_run, end, both
):
    held, other = Gate(), Gate()
    spawns = step(
        call("spawn_agent", {"role": "Coder", "task": "two"}, "s1"),
        call("spawn_agent", {"role": "Coder", "task": "made"}, "s2"),
    )
    ready(project_dir)
    write = call("write_file", {"path": "made.txt", "content": "made\n"}, "w")
    client, _model = make_client(
        {
            "Lead": [spawns, text("x")],
            "Coder": [step(TWO), held.step(text("done"))],
            "Coder 2": [*([step(write)] if both else []), other.step(text("done"))],
        }
    )
    client.headers["Origin"] = ORIGIN
    cid, _run = begin(client, project_dir, mode="full_auto", spawn_max_parallel=2)
    started(held)
    started(other)
    if end == "closed":
        client.__exit__(None, None, None)
    first = step(call("take_in", {"agent": "Coder"}, "t1"))
    lead = [first, text("one in"), take("Coder 2", id="t2"), text("in")]
    client, model = make_client({"Lead": lead})
    client.headers["Origin"] = ORIGIN
    until(client, cid, lambda s: len(waiting_in(s)) == 1 + both)
    told_plainly(client, cid, "Coder and Coder 2 were")
    again(client, cid, "Go on where it stopped and finish it", wait_run)
    assert result_of(model, "t1").startswith("MERGED "), result_of(model, "t1")
    if both:  # (the one whose work is in is no longer named)
        told_plainly(client, cid, "Coder 2 was")
    again(client, cid, "and the other", wait_run)
    assert result_of(model, "t2").startswith("MERGED ") is both, result_of(model, "t2")
    assert line(project_dir) == "TWO-agent" and (project_dir / "made.txt").exists() is both
    assert branches(project_dir) == ""
