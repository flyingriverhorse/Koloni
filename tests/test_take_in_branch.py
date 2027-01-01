"""k-al-dal (0.2.0): a finished branch waits on its kept card and holds nothing open (the owner,
11 Dec 2026: "it locks nothing; the merge is one step, of the branch as it is at that moment").
The turn ends; the card is a record that can always be answered - its Merge, or the
Orchestrator's take_in, is one step at the branch's tip as it is then, only while its agent is
not at work, only into the branch the card was made for. A Stop, an error, closing the app lose
nothing."""

import asyncio
import os
import subprocess
import threading
from functools import partial
from pathlib import Path

import pytest
from sqlalchemy import select

from app import git as kgit
from app.agent import card_closed
from app.agent.take_in_texts import (
    COMMIT_FIRST,
    CONFLICTED,
    CONFLICTED_CARD,
    MERGED,
    MERGED_NOTHING,
    NOTHING_WAITS,
    ON_BRANCH,
    WAITS,
)
from app.db.models import Merge
from tests.conftest import Gate, scaled
from tests.test_chat_flow import text
from tests.test_dal_takim import github, repo  # noqa: F401  (fixtures)
from tests.test_parallel import until
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import LINES, ORIGIN, edit, git, lines, meanwhile, needs_git
from tests.test_take_in_tool import (
    LONG,
    again,
    branched,
    model_of,
    offered,
    result_of,
    started,
    take,
)
from tests.test_team import team  # noqa: F401  (a fixture)

pytestmark = needs_git


def finished(make_client, wait_run, project_dir, lead, **more):
    client, _pid, cid, run_id = branched(make_client, project_dir, lead, **more)
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    return client, cid, snap


def line(project_dir, n=1):
    return lines(project_dir)[n].rstrip("\r")


def branches(project_dir):
    return git(project_dir, "branch", "--list", "koloni/*")


def worktrees(project_dir):
    return len(git(project_dir, "worktree", "list").splitlines())


def snap_of(client, cid):
    return client.get(f"/api/conversations/{cid}").json()


def untouched(project_dir):
    """The project as git and the disk have it: HEAD, status, the file, no squash left half way."""
    return (
        git(project_dir, "rev-parse", "HEAD"),
        git(project_dir, "status", "--porcelain"),
        (project_dir / "lines.txt").read_bytes(),
        (project_dir / ".git" / "SQUASH_MSG").exists(),
    )


def changes(snap):
    return sorted(c["status"] for c in snap.get("file_changes", []))


def test_a_finished_branch_waits_on_its_card_and_the_turn_ends(make_client, wait_run, project_dir):
    client, _cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    (merge,) = snap["merges"]
    assert merge["status"] == "kept" and merge["taken"]["waits"] is True
    assert merge["branch"]["name"] == "koloni/two" and merge["branch"]["into"] == "main"
    assert line(project_dir) == "two" and "koloni/two" in branches(project_dir)
    assert git(project_dir, "show", "koloni/two:lines.txt").splitlines()[1] == "TWO-agent"
    assert ON_BRANCH.format(branch="koloni/two") in result_of(model_of(client), "s")


def test_merge_clicked_after_the_turn_makes_one_squash_commit_and_removes_the_branch(
    make_client, wait_run, project_dir
):
    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    (merge,) = snap["merges"]
    done = client.post(f"/api/merges/{merge['id']}/approve")
    assert done.status_code == 200, done.text
    merge = done.json()
    assert merge["status"] == "applied" and merge["commit"]["state"] == "committed"
    assert line(project_dir) == "TWO-agent"
    assert git(project_dir, "log", "-1", "--format=%s") == "Merge koloni/two: two"
    assert git(project_dir, "rev-list", "--count", "HEAD") == "2"  # (one commit, a squash)
    assert branches(project_dir) == "" and worktrees(project_dir) == 1
    assert set(changes(snap_of(client, cid))) == {"merged"}


def test_the_same_merge_works_after_a_restart(make_client, wait_run, project_dir):
    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    (merge,) = snap["merges"]
    client.__exit__(None, None, None)  # (a restart: nothing of the turn in memory)
    client, _model = make_client({})
    client.headers["Origin"] = ORIGIN
    (kept,) = snap_of(client, cid)["merges"]
    assert kept["status"] == "kept" and kept["branch"]["name"] == "koloni/two"
    done = client.post(f"/api/merges/{merge['id']}/approve")
    assert done.status_code == 200, done.text
    assert line(project_dir) == "TWO-agent"
    assert branches(project_dir) == "" and worktrees(project_dir) == 1


def test_after_a_restart_with_the_project_moved_the_card_still_shows_the_branch_and_merges(
    make_client, wait_run, project_dir
):
    """G55 (live): main changed another line of the branch's file, the app restarted - the card's
    file read "conflict" as a plain copy's whole file does, and the page lost its Merge; git merges
    it cleanly."""
    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    (merge,) = snap["merges"]
    meanwhile(project_dir, "six", "SIX-user")
    git(project_dir, "commit", "-q", "-am", "the user's own line")
    client.__exit__(None, None, None)
    client, model = make_client({"Lead": [text("noted")]})
    client.headers["Origin"] = ORIGIN
    (kept,) = snap_of(client, cid)["merges"]
    assert kept["branch"]["name"] == "koloni/two"
    assert {f["path"]: f["state"] for f in kept["files"]} == {"lines.txt": "ready"}, kept["files"]
    again(client, cid, "what is left?", wait_run)
    assert "clashes: none" in model.calls_of["Lead"][-1][0]["content"]  # (its waiting line)
    done = client.post(f"/api/merges/{merge['id']}/approve")
    assert done.status_code == 200, done.text
    assert (line(project_dir), line(project_dir, 5)) == ("TWO-agent", "SIX-user")


def test_a_waiting_card_an_older_restart_stamped_as_a_copys_still_merges_on_what_the_page_sends(
    make_client, wait_run, project_dir
):
    """G55: the live cards already hold "conflict" rows (with their `shown` digests) - the page
    shows them Merge now and sends those digests: git merges; and the Orchestrator's list says the
    clashes git says (none), not the stamped rows."""
    from app.db.models import Merge

    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    (merge,) = snap["merges"]
    shown = {"lines.txt": ["p1", "a1"]}
    with client.app.state.session_factory() as session:
        row = session.get_one(Merge, merge["id"])
        row.files = [
            {**one, "state": "conflict", "whole": True, "shown": shown[one["path"]]}
            for one in row.files
        ]
        session.commit()
    model = model_of(client)
    model.by_agent["Lead"] += [text("noted")]
    again(client, cid, "what is left?", wait_run)
    assert "clashes: none" in model.calls_of["Lead"][-1][0]["content"]
    done = client.post(f"/api/merges/{merge['id']}/approve", json={"shown": shown})
    assert done.status_code == 200, done.text
    assert line(project_dir) == "TWO-agent"


def test_a_take_in_of_another_name_says_the_users_kept_cards_never_that_nothing_waits():
    """G56: with no work waiting for take_in, the chat's kept cards of the user's are said - never
    "No work waits to be taken in now" while one waits."""
    from app.agent.waiting import (
        KEPT_NOW,
        NONE_WAITS,
        NOTHING_NAMED,
        TELL_KEPT,
        nothing_named,
        users_card,
    )

    card = users_card("Coder 2", [{"path": "a.txt"}, {"path": "b.txt"}], "/wt/tree")
    other = nothing_named("Tester", False, [], [], ([], [card]))
    assert other == NOTHING_NAMED.format(
        why=NOTHING_WAITS.format(name="Tester"), now=KEPT_NOW.format(cards=card)
    )
    assert NONE_WAITS not in other and "(2 files, in /wt/tree)" in card
    mine = nothing_named("Coder 2", False, [], [], ([card], []))
    assert mine == NOTHING_NAMED.format(why=card, now=TELL_KEPT)
    assert nothing_named("Tester", False, [], []).endswith(NONE_WAITS)


def test_after_a_crash_while_its_agent_worked_the_orchestrator_and_the_chat_hear_of_its_kept_card(
    make_client, wait_run, project_dir
):
    """G56 (live): KOLONİ died while a Coder worked; at the next start its work was a kept card
    of the user's - and take_in said "nothing named Coder waits ... No work waits to be taken in
    now", read_status "Cards: none.", and the chat said nothing of it. (Since 22 Dec 2026 only work
    of no branch - here - or that cannot be read is such a card: `test_cut_off`.)"""
    from app.agent.merge import CLOSED_KEPT
    from app.agent.take_in_texts import USERS_CARD, USERS_TAKES
    from app.agent.waiting import NONE_WAITS
    from app.db.models import Agent
    from app.workspace import copies

    client, cid, snap = finished(
        make_client, wait_run, project_dir, [text("ok")], coder=[text("nothing yet")]
    )
    (coder,) = [a for a in snap["agents"] if a["name"] == "Coder"]
    root = client.app.state.settings.runtime_root
    copy = copies.make(project_dir, root, coder["id"])  # (at work, on no branch: a crash)
    with client.app.state.session_factory() as session:
        agent = session.get_one(Agent, coder["id"])
        agent.copy = {"state": "own", "tree": str(copy.root)}
        agent.status, agent.ended_at = "running", None
        session.commit()
    meanwhile(copy.root, "two", "TWO-agent")
    (copy.root / "new.txt").write_bytes(b"new\n")
    client.__exit__(None, None, None)
    status = step(call("read_status", {}, "r"))
    client, model = make_client({"Lead": [take(id="t"), status, text("told")]})
    client.headers["Origin"] = ORIGIN
    (card,) = [m for m in snap_of(client, cid)["merges"] if m["status"] == "kept"]
    assert card["branch"] is None and not (card.get("taken") or {}).get("waits"), card
    folder = card["kept_in"]
    again(client, cid, "KOLONİ closed while Coder worked. Where is its work? Bring it in", wait_run)
    said = result_of(model, "t")
    told = USERS_CARD.format(name="Coder", files="2 files", folder=folder, offers=USERS_TAKES)
    assert told in said, said
    assert NONE_WAITS not in said and line(project_dir) == "two"
    read = result_of(model, "r")
    assert f'"Coder"\'s kept work (2 files, in {folder})' in read, read

    def closed(client):
        line_ = CLOSED_KEPT.format(name="Coder", folder=folder)
        return [m for m in snap_of(client, cid)["messages"] if m["content"] == line_]

    assert [m["role"] for m in closed(client)] == ["koloni"]
    client.__exit__(None, None, None)
    client, _model = make_client({})
    assert len(closed(client)) == 1  # (once a card, not at every start)


def test_a_kept_card_says_what_it_offers_and_its_folder_masked(monkeypatch):
    """k-canli-7's review, note 3: a card with nothing ready offers Discard alone - the Orchestrator
    and the chat say so, not "Take in"; the folder is masked as read_status masks it."""
    from app.agent import waiting
    from app.agent.take_in_texts import USERS_DISCARDS, USERS_TAKES
    from app.workspace import copies

    ready = [{"path": "a.txt", "state": "ready"}, {"path": "b", "note": copies.IGNORED}]
    held = [{"path": "a.txt", "state": "refused", "note": "kept in x"}]
    monkeypatch.setattr(waiting.masking, "masked", lambda text: text.replace("secret", "[masked]"))
    assert USERS_TAKES in waiting.users_card("Coder", ready, "/tmp/secret/tree")
    assert "1 file, in /tmp/[masked]/tree" in waiting.users_card("Coder", ready, "/tmp/secret/tree")
    assert USERS_DISCARDS in waiting.users_card("Coder", held, "x")
    assert not waiting.takes_in(held) and waiting.takes_in(ready)


def test_a_waiting_card_with_no_start_is_no_waiting_branch():
    """k-canli-7's review, note 2: as take_in's `waiting_branch` reads it - a refused commit's card,
    with no commit it began from, is no branch that waits (its Merge could only be refused)."""
    from app.agent.merge import _branch_waits
    from app.db.models import Merge

    no_start = {"name": "koloni/fix", "start": None}
    started = {"name": "koloni/fix", "start": ["main", "3f2a91c"]}
    assert not _branch_waits(Merge(taken={"waits": True}, branch=no_start))
    assert _branch_waits(Merge(taken={"waits": True}, branch=started))
    assert not _branch_waits(Merge(taken={}, branch=started))


def test_take_in_in_the_same_turn_merges_it(make_client, wait_run, project_dir):
    client, _cid, snap = finished(make_client, wait_run, project_dir, [take(), text("merged")])
    answer = result_of(model_of(client), "t")
    sha = git(project_dir, "rev-parse", "HEAD")[:12]  # (as the git tool's log and revert say one)
    assert answer == MERGED.format(sha=sha, branch="koloni/two", into="main")
    (merge,) = snap["merges"]
    assert merge["status"] == "applied" and merge["taken"]["by"] == "orchestrator"
    assert line(project_dir) == "TWO-agent" and branches(project_dir) == ""


def test_the_git_line_knows_the_worktree_koloni_opened(make_client, wait_run, project_dir):
    # G22: the turn's git line reads the worktree KOLONİ opened for the Coder off its record (as
    # git lists it) - no "A worktree was opened ... Not reported." of KOLONİ's own.
    import os

    from app import git as core

    client, _cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    trees, merged = client.app.state.runner._koloni_git(snap["runs"][0]["id"])
    seen = core.where(project_dir)
    before = {**seen, "worktrees": seen["worktrees"][:1]}
    listed = {core.folder_key(one["path"], project_dir) for one in seen["worktrees"][1:]}
    ours = {core.folder_key(one, project_dir) for one in [*trees, *map(os.path.realpath, trees)]}
    assert listed and listed <= ours and merged == {}, (listed, ours)
    assert "Not reported" in (core.turn_note(project_dir, before, seen, None, []) or "")
    koloni = ([*trees, *map(os.path.realpath, trees)], merged)
    assert core.turn_note(project_dir, before, seen, None, [], (), koloni) is None


def test_the_git_line_knows_the_branch_take_in_merged(make_client, wait_run, project_dir):
    # G21: a branch take_in merged (and removed) is on the record with its commit.
    client, _cid, snap = finished(
        make_client, wait_run, project_dir, [take(said="merge it"), text("merged")]
    )
    _trees, merged = client.app.state.runner._koloni_git(snap["runs"][0]["id"])
    assert merged == {"koloni/two": git(project_dir, "rev-parse", "HEAD")}, merged


def test_a_branch_merged_in_an_earlier_answer_is_no_branch_not_seen(
    make_client, wait_run, project_dir
):
    """K357 (live, 30 Dec 2026): the finished job said "Coder said branch …: said, not seen in git."
    twice, of a branch that had come into main and was deleted long before."""
    client, cid, _snap = finished(make_client, wait_run, project_dir, [take(), text("merged")])
    sha = git(project_dir, "rev-parse", "HEAD")[:12]
    model = model_of(client)
    model.command = "claude"  # (taken for a CLI: only those are offered report_git)
    # (its worktree was deleted with it)
    said = {"branch": "koloni/two", "worktree": ".koloni/worktrees/two", "why": "my work"}
    calls = [call("report_git", said, "r1"), call("report_git", {**said, "why": "again"}, "r2")]
    model.by_agent["Lead"] += [step(*calls), text("done")]
    again(client, cid, "and now?", wait_run)

    snap = until(client, cid, lambda now: any(m["role"] == "git" for m in now["messages"]))
    told = [m["content"] for m in snap["messages"] if m["role"] == "git"]
    assert told == [f"Lead said branch koloni/two: seen: merged ({sha})."]
    pid = snap["conversation"]["project_id"]
    (report,) = client.get(f"/api/projects/{pid}/git").json()["reports"]
    assert report["branch"] == "koloni/two" and report["seen"], report
    # (there again, it hides no worktree git does not show)
    git(project_dir, "branch", "koloni/two")
    (report,) = client.get(f"/api/projects/{pid}/git").json()["reports"]
    assert not report["seen"], report


def test_a_branch_name_used_again_is_as_its_newest_work_ended(make_client, wait_run, project_dir):
    client, _cid, snap = finished(make_client, wait_run, project_dir, [take(), text("merged")])
    merged = partial(client.app.state.runner._koloni_git, snap["runs"][0]["id"])
    assert list(merged()[1]) == ["koloni/two"]
    with client.app.state.session_factory() as session:  # (its later work thrown away)
        was = session.scalars(select(Merge)).one()
        later = {"run_id": was.run_id, "agent_id": was.agent_id, "branch": was.branch, "files": []}
        session.add(Merge(**later, status="discarded"))
        session.commit()
    assert merged()[1] == {}


def test_take_in_tells_the_sha_to_revert(make_client, wait_run, project_dir):
    # (no Undo turn since 0.2.0: what takes the merge out is git's revert of its commit, which
    # the git tool's revert does - the model is told which commit)
    client, _cid, _snap = finished(make_client, wait_run, project_dir, [take(), text("merged")])
    sha = git(project_dir, "rev-parse", "HEAD")[:12]  # (as the git tool's log and revert say one)
    answer = result_of(model_of(client), "t")
    assert answer == MERGED.format(sha=sha, branch="koloni/two", into="main"), answer
    assert f"git tool with action revert and sha {sha}" in answer and "Undo" not in answer


def test_the_git_tool_s_revert_of_the_said_sha_takes_the_merge_out(
    make_client, wait_run, project_dir
):
    """k-metin-geri: the user says to take it back out; the Orchestrator calls the git tool's
    revert with the sha MERGED gave - the project's files are as before the take-in, on one new
    commit of the project's branch, nothing else touched."""
    client, cid, _snap = finished(
        make_client, wait_run, project_dir, [take(said="merge it"), text("merged")]
    )
    model = model_of(client)
    assert "git" in offered(model)  # (MERGED names a tool the Orchestrator has)
    before = git(project_dir, "rev-parse", "HEAD~1")
    status = git(project_dir, "status", "--porcelain")  # (the test's untracked check.py)
    sha = result_of(model, "t").split()[1].rstrip(":")  # ("MERGED 3f2a91c: ...")
    revert = {"action": "revert", "sha": sha}
    model.by_agent["Lead"] += [step(call("git", revert, "g1")), text("taken out")]
    snap = again(client, cid, "take that back out", wait_run)
    assert result_of(model, "g1").startswith(f"Reverted {sha}"), result_of(model, "g1")
    assert (project_dir / "lines.txt").read_bytes() == LINES.encode()
    assert git(project_dir, "rev-parse", "HEAD^{tree}") == git(
        project_dir, "rev-parse", f"{before}^{{tree}}"
    )
    assert git(project_dir, "rev-list", "--count", "HEAD") == "3"  # (start, merge, its revert)
    assert git(project_dir, "rev-parse", "--abbrev-ref", "HEAD") == "main"
    assert git(project_dir, "status", "--porcelain") == status
    pid = snap["conversation"]["project_id"]
    rows = client.get(f"/api/projects/{pid}/decisions").json()["rows"]
    (row,) = [one for one in rows if one["kind"] == "take_in"]
    assert row["undo_reason"] == f"it is commit {sha}: ask the Orchestrator to revert it"


def test_a_squash_that_brings_nothing_names_no_commit_of_the_user_s(
    make_client, wait_run, project_dir
):
    """k-metin-geri: the user committed the agent's very change on main meanwhile; take_in's
    squash brings nothing - MERGED must not name the user's own commit as the one to revert."""
    client, cid, _snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    meanwhile(project_dir, "two", "TWO-agent")
    git(project_dir, "commit", "-q", "-am", "the user's own")
    users = git(project_dir, "rev-parse", "--short=7", "HEAD")
    model = model_of(client)
    model.by_agent["Lead"] += [take(said="ok, merge it", id="t2"), text("in")]
    snap = again(client, cid, "ok, merge it", wait_run)
    answer = result_of(model, "t2")
    assert answer == MERGED_NOTHING.format(branch="koloni/two", into="main"), answer
    assert git(project_dir, "rev-parse", "--short=7", "HEAD") == users  # (nothing committed)
    pid = snap["conversation"]["project_id"]
    rows = client.get(f"/api/projects/{pid}/decisions").json()["rows"]
    (row,) = [one for one in rows if one["kind"] == "take_in"]
    assert users not in row["undo_reason"], row["undo_reason"]
    (merge,) = snap["merges"]  # (the card records no commit as the work's: none was made)
    assert merge["status"] == "applied" and merge["commit"]["state"] == "committed"
    assert merge["commit"]["sha"] is None and merge["commit"]["holds"] is None, merge["commit"]


def test_the_user_s_merge_of_a_branch_that_brings_nothing_records_no_commit(
    make_client, wait_run, project_dir
):
    """k-metin-geri, the card's own door: the user's Merge of a branch whose change they had
    committed themselves records no commit as the merge's - never their own HEAD."""
    client, _cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    meanwhile(project_dir, "two", "TWO-agent")
    git(project_dir, "commit", "-q", "-am", "the user's own")
    users = git(project_dir, "rev-parse", "HEAD")
    (merge,) = snap["merges"]
    done = client.post(f"/api/merges/{merge['id']}/approve")
    assert done.status_code == 200, done.text
    merge = done.json()
    assert merge["status"] == "applied" and merge["commit"]["state"] == "committed"
    assert merge["commit"]["sha"] is None and merge["commit"]["holds"] is None, merge["commit"]
    assert git(project_dir, "rev-parse", "HEAD") == users and branches(project_dir) == ""


def test_take_in_of_a_later_turn_merges_the_waiting_branch(make_client, wait_run, project_dir):
    client, cid, _snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    model = model_of(client)
    model.by_agent["Lead"] += [take(said="ok, merge it", id="t2"), text("in")]
    again(client, cid, "ok, merge it", wait_run)
    assert result_of(model, "t2").startswith("MERGED ")
    assert line(project_dir) == "TWO-agent" and branches(project_dir) == ""


def test_discard_deletes_the_worktree_and_the_branch(make_client, wait_run, project_dir):
    client, _cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    (merge,) = snap["merges"]
    assert client.post(f"/api/merges/{merge['id']}/reject").status_code == 200
    assert line(project_dir) == "two"
    assert branches(project_dir) == "" and worktrees(project_dir) == 1


# --- told to go on ---------------------------------------------------------------------------


def after(gate, result):
    """A step given once `gate`'s agent is at its held step."""

    async def wait(_on_delta):
        while not gate._partial_seen.is_set():
            await asyncio.sleep(0.01)
        return result

    return wait


def test_go_on_then_take_in_nothing_waits_while_it_works_and_the_next_card_merges_all(
    make_client, wait_run, project_dir
):
    """The reviewers' m2: told to go on, its card is withdrawn; take_in while it works finds
    nothing; when it is done, its card merges TWO, THREE and FOUR."""
    held = Gate()
    coder = [
        step(edit("two", "TWO-agent")),
        text("done"),
        step(edit("three", "THREE-agent", id="e2")),
        held.step(step(edit("four", "FOUR-agent", id="e3"))),
        text("done again"),
    ]
    from app.agent.waiting import NONE_WAITS, NOTHING_NAMED, STILL_AT_WORK, WENT_ON
    from app.db.models import Merge

    made = []

    async def stale(_on_delta):
        # (G25, live: the card's old handle, from before the go-on that withdrew it)
        with made[0].app.state.session_factory() as session:
            (old,) = session.query(Merge).filter(Merge.status == "discarded").all()
        return take(agent=f"Coder #{old.id[:6]}", id="t0")

    leave = step(call("message_agent", {"to": "Coder", "message": "three, four", "how": "leave"}))
    lead = [leave, after(held, take(id="t")), stale, text("it works on")]
    client, _pid, cid, run_id = branched(make_client, project_dir, lead, coder=coder)
    made.append(client)
    assert held._partial_seen.wait(scaled(60))
    until(
        client,
        cid,
        lambda s: len([t for t in s["tool_calls"] if t["name"] == "take_in" and t["result"]]) == 2,
    )
    # G25: why nothing waits - it works on - and what does wait (nothing yet), never "it waits".
    busy = f"{STILL_AT_WORK.format(name='Coder')} {NONE_WAITS}"
    answer = result_of(model_of(client), "t")
    assert answer == NOTHING_NAMED.format(why=NOTHING_WAITS.format(name="Coder"), now=busy)
    gone = result_of(model_of(client), "t0")
    old = gone.removeprefix("WAITS: ").split("'s card")[0]
    assert old.startswith("Coder #"), gone
    assert gone == NOTHING_NAMED.format(why=WENT_ON.format(name=old), now=busy), gone
    held.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert line(project_dir) == "two"
    (kept,) = [m for m in snap["merges"] if m["status"] == "kept"]
    model = model_of(client)
    model.by_agent["Lead"] += [take(said="merge it", id="t2"), text("in")]
    again(client, cid, "merge it", wait_run)
    assert result_of(model, "t2").startswith("MERGED ")
    assert [line(project_dir, n) for n in (1, 2, 3)] == ["TWO-agent", "THREE-agent", "FOUR-agent"]


def test_go_on_in_a_later_turn_reopens_its_branch_from_the_freed_worktree(
    make_client, wait_run, project_dir
):
    coder = [
        step(edit("two", "TWO-agent")),
        text("done"),
        step(edit("three", "THREE-agent", id="e2")),
        text("done again"),
    ]
    client, cid, snap = finished(make_client, wait_run, project_dir, [text("waits")], coder=coder)
    (first,) = snap["merges"]
    model = model_of(client)
    go_on = step(call("message_agent", {"to": "Coder", "message": "line three too"}, "m"))
    model.by_agent["Lead"] += [go_on, take(said="and merge", id="t2"), text("in")]
    snap = again(client, cid, "line three too, and merge", wait_run)
    assert result_of(model, "t2").startswith("MERGED "), result_of(model, "t2")
    assert [line(project_dir, n) for n in (1, 2)] == ["TWO-agent", "THREE-agent"]
    by_id = {m["id"]: m for m in snap["merges"]}
    assert by_id[first["id"]]["status"] == "discarded"  # (withdrawn: its agent went on)
    assert branches(project_dir) == "" and worktrees(project_dir) == 1


# --- the project's branch ----------------------------------------------------------------------


def test_a_card_made_for_main_does_not_merge_into_the_branch_the_project_moved_to(
    make_client, wait_run, project_dir
):
    held = Gate()
    coder = [step(edit("two", "TWO-agent")), held.step(text("done"))]
    client, _pid, cid, run_id = branched(make_client, project_dir, [text("x")], coder=coder)
    held.wait_partial()
    git(project_dir, "checkout", "-q", "-b", "elsewhere")
    held.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = snap["merges"]
    assert merge["branch"]["into"] == "main"
    before = untouched(project_dir)
    done = client.post(f"/api/merges/{merge['id']}/approve")
    assert done.status_code == 409 and "elsewhere" in done.text
    assert untouched(project_dir) == before
    model = model_of(client)
    model.by_agent["Lead"] += [take(said="merge", id="t2"), text("waits")]
    again(client, cid, "merge it", wait_run)
    assert result_of(model, "t2").startswith(WAITS.split("{why}")[0])
    assert untouched(project_dir)[0] == before[0]
    git(project_dir, "checkout", "-q", "main")
    assert client.post(f"/api/merges/{merge['id']}/approve").status_code == 200
    assert (
        line(project_dir) == "TWO-agent" and git(project_dir, "branch", "--show-current") == "main"
    )


# --- Stop, shutdown, restart -------------------------------------------------------------------


@pytest.mark.parametrize("where", ["_commit_line", "_branch_look"])
def test_a_stop_at_each_await_of_its_finish_keeps_a_card_with_its_commit(
    where, monkeypatch, make_client, wait_run, project_dir
):
    from app.agent import AgentRunner
    from tests.test_take_in_scenarios import own_test, root_runs

    real, armed = getattr(AgentRunner, where), [1]

    async def hooked(self, *args, **more):
        if armed:
            armed.clear()
            for run_id in list(self._tasks):
                self.cancel(run_id)  # (what the Stop button's route calls)
            await asyncio.sleep(0.05)
        return await real(self, *args, **more)

    monkeypatch.setattr(AgentRunner, where, hooked)
    coder = [step(edit("two", "TWO-agent")), own_test("TWO-agent"), text("Done.")]
    client, _pid, cid, run_id = branched(
        make_client, project_dir, [text("x")], coder=coder, project=root_runs()
    )
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "cancelled"
    (merge,) = snap["merges"]
    assert merge["status"] == "kept" and merge["branch"]["name"] == "koloni/two"
    assert git(project_dir, "show", "koloni/two:lines.txt").splitlines()[1] == "TWO-agent"
    assert client.post(f"/api/merges/{merge['id']}/approve").status_code == 200
    assert line(project_dir) == "TWO-agent"


def test_a_stop_with_its_card_up_ends_the_turn_at_once_and_the_card_still_merges(
    make_client, wait_run, project_dir
):
    """The reviewers' n5b: one Stop ends the turn; nothing waits on the card."""
    held = Gate()
    client, _pid, cid, run_id = branched(
        make_client, project_dir, [held.step(text("still thinking")), text("x")]
    )
    started(held)  # (after its worktree is made: git's own time)
    assert client.post(f"/api/runs/{run_id}/cancel").status_code in (200, 202)
    held.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "cancelled"
    (merge,) = snap["merges"]
    assert merge["status"] == "kept"
    assert client.post(f"/api/merges/{merge['id']}/approve").status_code == 200
    assert line(project_dir) == "TWO-agent"


def test_shutdown_with_its_card_up_returns_at_once_and_the_card_waits_after(
    make_client, wait_run, project_dir
):
    """The reviewers' n5e: the app closing does not wait on the card."""
    held = Gate()
    client, _pid, cid, run_id = branched(
        make_client, project_dir, [held.step(text("still thinking")), text("x")]
    )
    started(held)  # (after its worktree is made: git's own time)
    runner = client.app.state.runner
    loop = runner._tasks[run_id].get_loop()
    done = threading.Event()

    def closing():
        asyncio.run_coroutine_threadsafe(runner.shutdown(), loop).result(timeout=scaled(15))
        done.set()

    thread = threading.Thread(target=closing)
    thread.start()
    held.release()
    thread.join(scaled(20))
    assert done.is_set(), "shutdown waited on the card"
    client.__exit__(None, None, None)
    client, _model = make_client({})
    client.headers["Origin"] = ORIGIN
    (merge,) = snap_of(client, cid)["merges"]
    assert merge["status"] == "kept" and merge["branch"]["name"] == "koloni/two"
    assert client.post(f"/api/merges/{merge['id']}/approve").status_code == 200
    assert line(project_dir) == "TWO-agent"


# --- more than one -----------------------------------------------------------------------------


def test_two_waiting_branches_merge_one_after_the_other(make_client, wait_run, project_dir):
    spawn2 = step(call("spawn_agent", {"role": "Coder", "task": "six", "on_branch": "six"}, "s2"))
    client, _pid, cid, run_id = branched(make_client, project_dir, [spawn2, text("both wait")])
    model_of(client).by_agent["Coder 2"] = [step(edit("six", "SIX-agent")), text("done")]
    snap = wait_run(client, cid, run_id, timeout=LONG)
    kept = [m for m in snap["merges"] if m["status"] == "kept"]
    assert sorted(m["branch"]["name"] for m in kept) == ["koloni/six", "koloni/two"]
    for merge in kept:
        done = client.post(f"/api/merges/{merge['id']}/approve")
        assert done.status_code == 200, done.text
    assert (line(project_dir), line(project_dir, 5)) == ("TWO-agent", "SIX-agent")
    assert git(project_dir, "rev-list", "--count", "HEAD") == "3"
    assert branches(project_dir) == "" and worktrees(project_dir) == 1


def test_a_named_branch_and_an_unasked_one_finishing_in_one_turn_each_get_their_own_card(
    make_client, wait_run, project_dir
):
    (project_dir / "other.txt").write_bytes(b"a\nb\n")
    plain = step(call("spawn_agent", {"role": "Coder", "task": "other"}, "s2"))
    client, _pid, cid, run_id = branched(make_client, project_dir, [plain, text("both wait")])
    model_of(client).by_agent["Coder 2"] = [
        step(edit("a", "A-agent", path="other.txt")),
        text("done"),
    ]
    snap = wait_run(client, cid, run_id, timeout=LONG)
    kept = sorted(snap["merges"], key=lambda m: not m.get("branch"))
    assert [m["status"] for m in kept] == ["kept", "kept"]
    named = sorted(one["branch"]["name"] for one in kept)
    assert named[0].startswith("koloni/coder-2-") and named[1] == "koloni/two", named
    for merge in kept:
        done = client.post(f"/api/merges/{merge['id']}/approve")
        assert done.status_code == 200, done.text
    assert line(project_dir) == "TWO-agent"
    assert (project_dir / "other.txt").read_bytes() == b"A-agent\nb\n"


# --- what does not merge -----------------------------------------------------------------------


def test_a_conflict_leaves_the_project_untouched_and_take_in_says_what_to_do(
    make_client, wait_run, project_dir
):
    held = Gate()
    coder = [step(edit("two", "TWO-agent")), held.step(text("done"))]
    client, _pid, cid, run_id = branched(
        make_client, project_dir, [take(id="t"), text("waits")], coder=coder
    )
    held.wait_partial()
    target = project_dir / "lines.txt"
    target.write_bytes(target.read_bytes().replace(b"two", b"TWO-user"))
    git(project_dir, "commit", "-q", "-am", "mine")
    before = untouched(project_dir)
    held.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = snap["merges"]
    assert merge["status"] == "kept" and merge["branch"]["conflicts"] == ["lines.txt"]
    why = CONFLICTED.format(files="lines.txt", name="Coder", into="main")
    assert result_of(model_of(client), "t") == WAITS.format(why=why)
    assert untouched(project_dir) == before
    clicked = client.post(f"/api/merges/{merge['id']}/approve")
    why = CONFLICTED_CARD.format(files="lines.txt", name="Coder", into="main")
    assert (clicked.status_code, clicked.json()["detail"]) == (409, why)
    assert untouched(project_dir) == before


def test_a_branch_with_a_clash_waits_for_the_user(make_client, wait_run, project_dir):
    """On a branch a clash is found at the merge step: take_in leaves it on its card and says
    why."""
    held = Gate()
    coder = [step(edit("two", "TWO-agent")), held.step(text("done"))]
    client, _pid, cid, run_id = branched(
        make_client, project_dir, [take(id="t"), text("waits")], coder=coder
    )
    held.wait_partial()
    target = project_dir / "lines.txt"
    target.write_bytes(target.read_bytes().replace(b"two", b"TWO-user"))
    git(project_dir, "commit", "-q", "-am", "mine")
    before = untouched(project_dir)
    held.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = snap["merges"]
    assert merge["status"] == "kept", merge
    answer = result_of(model_of(client), "t")
    why = CONFLICTED.format(files="lines.txt", name="Coder", into="main")
    assert answer == WAITS.format(why=why)
    assert untouched(project_dir) == before


def test_a_branch_card_runs_no_test_before_take_in(make_client, wait_run, project_dir):
    """0.2.0: a branch whose agent changed a test file waits on its card with no check of
    KOLONİ's - no command of its own on record, no command card at Auto-edit, `check` None - and
    take_in merges it."""
    from tests.test_take_in_scenarios import own_test, root_runs

    coder = [step(edit("two", "TWO-agent")), own_test("NEVER-THERE"), text("Done: 2 failed.")]
    client, _cid, snap = finished(
        make_client,
        wait_run,
        project_dir,
        [take(id="t"), text("in")],
        coder=coder,
        project=root_runs(),
        permission_mode="full_auto",
    )
    (merge,) = snap["merges"]
    assert merge["status"] == "applied", merge
    assert snap["commands"] == [], snap["commands"]
    with client.app.state.session_factory() as session:  # (no command card of KOLONİ's own)
        from app.db.models import ToolCall

        ran = session.query(ToolCall).filter(ToolCall.name == "run_command").all()
        assert not ran, [one.arguments for one in ran]
    assert result_of(model_of(client), "t").startswith("MERGED ")
    assert line(project_dir) == "TWO-agent"


def test_a_stopped_branch_says_the_user_stopped_it(make_client, wait_run, project_dir):
    """The user's Stop of an agent is a fact on its card's branch state (`by_user`): in its facts
    under its report and in a later turn's list of work that waits - not a lock."""
    from app.agent.waiting import BY_USER_FACT
    from app.db.models import Agent, Merge

    held = Gate()
    coder = [step(edit("two", "TWO-agent")), held.step(text("never")), text("x")]
    client, _pid, cid, run_id = branched(make_client, project_dir, [text("stopped")], coder=coder)
    started(held)  # (after its worktree is made: git's own time)
    with client.app.state.session_factory() as session:
        (coder_id,) = [one.id for one in session.query(Agent).filter(Agent.depth > 0)]
    assert (
        client.post(f"/api/agents/{coder_id}/stop", headers={"Origin": ORIGIN}).status_code == 204
    )
    held.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = snap["merges"]
    assert merge["status"] == "kept" and merge["branch"]["cut_short"] == "by_user", merge
    with client.app.state.session_factory() as session:
        assert (session.get_one(Merge, merge["id"]).branch or {}).get("by_user") is True
    model = model_of(client)
    assert f"; {BY_USER_FACT}." in result_of(model, "s"), result_of(model, "s")
    model.by_agent["Lead"] += [text("noted")]
    again(client, cid, "what is left?", wait_run)
    assert f"; {BY_USER_FACT}." in model.calls_of["Lead"][-1][0]["content"]


def test_work_the_answers_stop_cut_short_says_its_agent_stopped_before_it_finished(
    make_client, wait_run, project_dir
):
    """The answer's own Stop while its agent works (not the user's Stop of that agent): its
    branch waits on its card, and a later turn's list says the agent did not finish - a fact the
    Orchestrator cannot know otherwise; the clause stays its own judgement (`MAY`)."""
    from app.agent.take_in_texts import BEGAN_FACT, MAY
    from app.agent.waiting import BY_USER_FACT, UNFINISHED_FACT
    from app.db.models import Merge

    held = Gate()
    coder = [step(edit("two", "TWO-agent")), held.step(text("never")), text("x")]
    client, _pid, cid, run_id = branched(make_client, project_dir, [text("x")], coder=coder)
    started(held)
    assert client.post(f"/api/runs/{run_id}/cancel").status_code == 202
    held.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = snap["merges"]
    assert merge["status"] == "kept" and merge["branch"]["cut_short"] == "unfinished", merge
    # (the user reads where its work is, never the facts the Orchestrator reads)
    lines = [m for m in snap["messages"] if m["role"] in ("koloni", "landed")]
    assert [m["role"] for m in lines] == ["landed"], lines
    assert lines[0]["content"].startswith("Not in the project yet: lines.txt"), lines
    with client.app.state.session_factory() as session:
        state = session.get_one(Merge, merge["id"]).branch or {}
    assert state.get("unfinished") is True and not state.get("by_user"), state
    model = model_of(client)
    model.by_agent["Lead"] = [text("noted")]
    again(client, cid, "what is left?", wait_run)
    told = model.calls_of["Lead"][-1][0]["content"]
    # (the project's check.py is not committed here: the branch began from it)
    assert f"; {UNFINISHED_FACT}. {BEGAN_FACT} {MAY}" in told and BY_USER_FACT not in told, told[
        -1500:
    ]


def test_a_stop_during_a_refused_finish_still_stops_the_answer(
    monkeypatch, make_client, wait_run, project_dir
):
    """A Stop that came while the finish ran, on a way out other than the card of a ready branch
    (here git refused KOLONİ's commit: a branch card all the same, C19), lands once its card is
    kept: the answer ends as stopped."""
    from app import git as kgit
    from app.agent import AgentRunner

    armed = [1]

    async def refused(self, *args, **more):
        if armed:
            armed.clear()
            for one in list(self._tasks):
                self.cancel(one)  # (what the Stop button's route calls)
            await asyncio.sleep(0.05)
        raise kgit.Refused("made-up: the commit was refused")

    monkeypatch.setattr(AgentRunner, "_commit_line", refused)
    client, _pid, cid, run_id = branched(make_client, project_dir, [text("x")])
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "cancelled", snap["runs"][0]
    (merge,) = snap["merges"]
    assert merge["status"] == "kept" and merge["branch"]["name"] == "koloni/two", merge


def test_a_moved_tip_is_shown_again_not_merged_and_the_next_click_merges_what_it_shows(
    make_client, wait_run, project_dir
):
    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    (merge,) = snap["merges"]
    tree = merge["kept_in"]
    target = __import__("pathlib").Path(tree) / "lines.txt"
    target.write_bytes(target.read_bytes().replace(b"three", b"THREE-later"))
    git(tree, "commit", "-q", "-am", "later")
    before = untouched(project_dir)
    done = client.post(f"/api/merges/{merge['id']}/approve")
    assert done.status_code == 409 and "moved since this card was shown" in done.text
    assert untouched(project_dir) == before
    (shown,) = snap_of(client, cid)["merges"]
    assert shown["status"] == "kept" and card_closed.MOVED.split("(")[0].format(
        branch="koloni/two"
    ) in (shown["branch"]["note"] or "")
    assert client.post(f"/api/merges/{merge['id']}/approve").status_code == 200
    assert (line(project_dir), line(project_dir, 2)) == ("TWO-agent", "THREE-later")


def test_a_secret_given_in_the_turn_drops_the_branch_at_finish(
    monkeypatch, make_client, wait_run, project_dir
):
    from app.agent import story_branch_mixin

    forms = [b"TWO-agent", "TWO-agent".encode("utf-16-le")]  # (as given this turn)
    monkeypatch.setattr(story_branch_mixin, "_secret_forms", lambda *_a, **_m: forms)
    client, _cid, snap = finished(make_client, wait_run, project_dir, [text("x")])
    assert [m for m in snap["merges"] if m["status"] == "kept"] == []
    assert branches(project_dir) == "" and line(project_dir) == "two"
    assert "was deleted" in result_of(model_of(client), "s")


def test_a_steering_file_goes_in_on_take_in_as_any_file(make_client, wait_run, project_dir):
    """The owner, 18 Dec 2026: an instruction file on a branch is the Orchestrator's to take in
    on its own judgement, no words of the user's quoted - as his own session merges it."""
    from tests.test_claim_scenarios import write

    coder = [step(write("AGENTS.md", "always do X\n", "w")), text("done")]
    client, _cid, snap = finished(
        make_client, wait_run, project_dir, [take(id="t"), text("waits")], coder=coder
    )
    answer = result_of(model_of(client), "t")
    assert answer.startswith("MERGED"), answer
    assert (project_dir / "AGENTS.md").read_text(encoding="utf-8") == "always do X\n"
    (merge,) = snap["merges"]
    assert merge["status"] == "applied" and merge["taken"]["by"] == "orchestrator", merge


def test_a_click_and_take_in_at_once_decide_only_once(
    monkeypatch, make_client, wait_run, project_dir
):
    from app.agent import AgentRunner

    real, seen = AgentRunner._seen_by_watchers, {}

    async def click_lands(self, ctx, paths, copy=None):
        from app.db.models import Merge

        with self._factory() as session:
            merge = session.query(Merge).one_or_none()
            merge_id = merge.id if merge is not None and merge.id in self._deciding else None
        if "click" not in seen and merge_id:  # (the take_in's step is under way)
            seen["click"] = await self.decide_kept(merge_id, "approve", said={"click": True})
        return await real(self, ctx, paths, copy)

    monkeypatch.setattr(AgentRunner, "_seen_by_watchers", click_lands)
    client, _cid, snap = finished(make_client, wait_run, project_dir, [take(id="t"), text("in")])
    assert seen == {"click": False}  # (the take_in's step was under way: that is the decision)
    assert result_of(model_of(client), "t").startswith("MERGED ")
    assert git(project_dir, "rev-list", "--count", "HEAD") == "2"


def test_keep_this_branch_on_a_waiting_card_merges_and_leaves_the_branch(
    make_client, wait_run, project_dir
):
    client, _cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    (merge,) = snap["merges"]
    done = client.post(f"/api/merges/{merge['id']}/approve", json={"keep_branch": True})
    assert done.status_code == 200, done.text
    assert line(project_dir) == "TWO-agent"
    assert "koloni/two" in branches(project_dir) and worktrees(project_dir) == 1


# --- a pull request's project (the owner, 12 Dec 2026: in this release too) -------------------


def pull_request_project(make_client, repo, lead, **project):
    from tests.test_dal_takim import on_branch

    return on_branch(
        make_client,
        repo,
        [step(edit("two", "TWO-agent")), text("A done")],
        then=lead,
        project=project,
    )


def test_on_a_stored_pull_request_project_take_in_merges_locally_and_nothing_goes_up(
    make_client, wait_run, repo, github
):
    """0.2.0: a project that had chosen pull requests (a database from before) is told so in a
    sentence; take_in itself merges here - no push, no gh."""
    from tests.test_dal_takim import gh_calls

    bare, log = github
    client, cid, run_id = pull_request_project(
        make_client, repo, [take(id="t")], finish_way="pull_request"
    )
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = snap["merges"]
    assert result_of(model_of(client), "t").startswith("MERGED "), result_of(model_of(client), "t")
    assert merge["status"] == "applied" and merge["commit"]["state"] == "committed"
    assert lines(repo)[1].rstrip("\r") == "TWO-agent"
    assert git(bare, "for-each-ref") == "" and gh_calls(log) == []


def test_a_stored_pull_request_projects_card_opens_one_on_the_users_click(
    make_client, wait_run, repo, github
):
    from tests.test_dal_takim import PR, pushed_main

    bare, _log = github
    client, cid, run_id = pull_request_project(make_client, repo, [], finish_way="pull_request")
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = snap["merges"]
    assert merge["status"] == "kept" and merge["branch"]["pr_offered"]
    pushed_main(repo)
    done = client.post(f"/api/merges/{merge['id']}/approve", json=PR)
    assert done.status_code == 200, done.text
    merge = done.json()
    assert merge["status"] == "applied" and merge["commit"]["state"] == "pull_request"
    assert merge["commit"]["url"] == "https://github.com/owner/repo/pull/7"
    assert git(bare, "rev-parse", "refs/heads/koloni/fix") == merge["commit"]["sha"]
    assert lines(repo)[1] == "two"  # (nothing merged here)
    assert git(repo, "branch", "--list", "koloni/*") == ""


def test_take_in_merges_a_github_project_with_no_way_chosen(make_client, wait_run, repo, github):
    from tests.test_dal_takim import gh_calls

    bare, log = github
    client, cid, run_id = pull_request_project(make_client, repo, [take(id="t")])
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = snap["merges"]
    assert result_of(model_of(client), "t").startswith("MERGED ")
    assert merge["status"] == "applied" and lines(repo)[1].rstrip("\r") == "TWO-agent"
    assert git(bare, "for-each-ref") == "" and gh_calls(log) == []
    assert "finish_way" not in client.get("/api/projects").json()[0]


@pytest.mark.parametrize("stored", ["pull_request", "merge", None])
def test_a_stored_way_is_told_nothing(make_client, wait_run, repo, stored):
    """0.2.0 (K5) told a stored "pull_request" as a sentence; 0.2.1 (gate (c)) reads it no more -
    no screen showed it: the user's own message says how work goes out."""
    client, cid, run_id = pull_request_project(make_client, repo, [], finish_way=stored)
    wait_run(client, cid, run_id, timeout=LONG)
    system = model_of(client).calls_of["Lead"][0][0]["content"]
    assert "chose that this project's finished work goes in as pull requests" not in system


def test_a_click_where_git_does_not_say_its_config_reaches_neither_gh_nor_origin(
    make_client, wait_run, repo, github, monkeypatch
):
    """k-canli-7's review, note 1: a config digest git does not give (None) matched a card that
    stored none, and the click went on to origin and gh. Now it is said, and nothing goes up."""
    from app.agent.take_in_mixin import CONFIG_UNSAID
    from app.judge import push_judge
    from tests.test_dal_takim import PR, gh_calls, pushed_main

    bare, log = github
    client, cid, run_id = pull_request_project(make_client, repo, [], finish_way="pull_request")
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = snap["merges"]
    pushed_main(repo)
    before, asked = git(bare, "for-each-ref"), len(gh_calls(log))
    monkeypatch.setattr(push_judge, "config_digest", lambda *_args: None)
    went = client.post(f"/api/merges/{merge['id']}/approve", json=PR)
    assert went.status_code == 409 and CONFIG_UNSAID in went.text, went.text
    assert len(gh_calls(log)) == asked and git(bare, "for-each-ref") == before


def test_open_pull_request_stays_the_users_click(make_client, wait_run, repo, github):
    """Nothing but the user's click on the app's own page reaches the push: take_in of an old card
    that stored a pull request's way merges it here, and a click without the page's origin is
    refused - nothing goes up, gh is never called."""
    from app.db.models import Merge
    from tests.test_dal_takim import PR, gh_calls, pushed_main

    bare, log = github
    client, cid, run_id = pull_request_project(make_client, repo, [], finish_way="pull_request")
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = snap["merges"]
    pushed_main(repo)
    went = client.post(
        f"/api/merges/{merge['id']}/approve",
        json=PR,
        headers={"Origin": "http://elsewhere.example"},
    )
    assert went.status_code == 403, went.text
    own = client.headers.pop("Origin")  # (and one that says nothing of where it is from)
    went = client.post(f"/api/merges/{merge['id']}/approve", json=PR)
    client.headers["Origin"] = own
    assert went.status_code == 403, went.text
    with client.app.state.session_factory() as session:  # (a card made before 0.2.0)
        row = session.get_one(Merge, merge["id"])
        row.branch = {**row.branch, "way": "pull_request", "ask_way": True, "pr_off": None}
        session.commit()
    shown = client.get(f"/api/conversations/{cid}").json()["merges"][0]["branch"]
    assert shown["pr_offered"] is True and not {"way", "ask_way", "pr_off"} & set(shown)
    model_of(client).by_agent["Lead"] += [take(id="t"), text("in")]
    again(client, cid, "take it in", wait_run)
    assert result_of(model_of(client), "t").startswith("MERGED "), result_of(model_of(client), "t")
    assert lines(repo)[1].rstrip("\r") == "TWO-agent"
    assert git(bare, "branch", "--list", "koloni/*") == "" and gh_calls(log) == []
    # (merged here: the turn's git line counts it KOLONİ's merge, whatever the card stored)
    assert "koloni/fix" in client.app.state.runner._koloni_git(run_id)[1]


def test_a_sent_branch_is_not_counted_merged(make_client, wait_run, repo, github):
    """`record_mixin._koloni_git`: a card sent as a pull request merged nothing here - told by its
    commit's state, not by a way the card stored."""
    from tests.test_dal_takim import PR, pushed_main

    _bare, _log = github  # (origin on GitHub, gh faked)
    client, cid, run_id = pull_request_project(make_client, repo, [])
    (merge,) = wait_run(client, cid, run_id, timeout=LONG)["merges"]
    assert "way" not in merge["branch"]
    pushed_main(repo)
    done = client.post(f"/api/merges/{merge['id']}/approve", json=PR)
    assert done.status_code == 200 and done.json()["commit"]["state"] == "pull_request", done.text
    assert client.app.state.runner._koloni_git(run_id)[1] == {}


# --- a clash after the turn: the branch goes back to its writer --------------------------------


@pytest.mark.parametrize("how", ["reply", "leave"])
def test_a_conflict_goes_back_to_its_agent_which_brings_its_branch_up_to_date(
    make_client, wait_run, project_dir, how
):
    from tests.test_claim_scenarios import write

    held = Gate()
    both = LINES.replace("two", "TWO-both")
    coder = [
        step(edit("two", "TWO-agent")),
        held.step(text("done")),
        step(call("read_file", {"path": "lines.txt"}, "r")),
        step(write("lines.txt", both, "w")),  # (it puts the two together, marks gone)
        text("brought up to date"),
    ]
    up = {"to": "Coder", "message": "settle it", "bring_up": True, "how": how}
    sent = [text("sent back")] if how == "leave" else []  # (its reply comes as a note)
    lead = [take(id="t"), step(call("message_agent", up, "m")), *sent, take(id="t2"), text("in")]
    client, _pid, cid, run_id = branched(make_client, project_dir, lead, coder=coder)
    held.wait_partial()
    target = project_dir / "lines.txt"
    target.write_bytes(target.read_bytes().replace(b"two", b"TWO-user"))
    git(project_dir, "commit", "-q", "-am", "mine")
    held.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    model = model_of(client)
    assert snap["runs"][0]["status"] == "completed"
    why = CONFLICTED.format(files="lines.txt", name="Coder", into="main")
    assert result_of(model, "t") == WAITS.format(why=why)
    said = [str(m.get("content")) for m in model.calls_of["Coder"][-1]]
    assert any("now hold git's conflict marks" in one and "lines.txt" in one for one in said)
    assert result_of(model, "t2").startswith("MERGED "), result_of(model, "t2")
    assert line(project_dir) == "TWO-both"
    assert branches(project_dir) == "" and worktrees(project_dir) == 1


@pytest.mark.parametrize("later", [False, True], ids=["same turn", "later turn"])
@pytest.mark.parametrize("clashes", [True, False])
def test_an_agent_called_back_before_any_take_in_of_its_own_is_brought_up_to_date(
    make_client, wait_run, project_dir, clashes, later
):
    """Seen live (22 Dec 2026): the first piece taken in, the second's agent told to bring its branch
    up to date with no take_in of it before - its card was from before the first went in and said
    no clash, so nothing was brought into its copy and it was left to do git itself. Looked at
    afresh; where nothing clashes its branch is left as it is."""
    spawn2 = {"role": "Coder", "task": "more", "on_branch": "more", "background": False}
    opened = step(call("spawn_agent", spawn2, "s2"))
    up = step(
        call("message_agent", {"to": "Coder 2", "message": "settle it", "bring_up": True}, "m")
    )
    then = [take(id="t"), up, take(agent="Coder 2", id="t2"), text("in")]
    lead = [opened, text("both wait")] if later else [opened, *then]
    client, _pid, cid, run_id = branched(make_client, project_dir, lead)
    model = model_of(client)
    old, new = ("two", "TWO-other") if clashes else ("six", "SIX-other")
    both = LINES.replace("two", "TWO-both")
    settled = [step(call("write_file", {"path": "lines.txt", "content": both}, "w"))]
    model.by_agent["Coder 2"] = [
        step(edit(old, new)),
        text("done"),
        step(call("read_file", {"path": "lines.txt"}, "r")),
        *(settled if clashes else []),
        text("up to date"),
    ]
    snap = wait_run(client, cid, run_id, timeout=LONG)
    if later:
        assert [m["branch"]["conflicts"] for m in snap["merges"]] == [[], []]
        model.by_agent["Lead"] += then
        snap = again(client, cid, "take both in", wait_run)
    assert snap["runs"][-1]["status"] == "completed", snap["runs"][-1]["error"]
    assert result_of(model, "t").startswith("MERGED "), result_of(model, "t")
    read = result_of(model, "r", "Coder 2")
    said = [str(m.get("content")) for m in model.calls_of["Coder 2"][-1]]
    told = any("now hold git's conflict marks" in one and "lines.txt" in one for one in said)
    assert told is clashes and ("<<<<<<<" in read) is clashes, read
    assert clashes or "TWO-agent" not in read  # (nothing was merged into its copy)
    assert result_of(model, "t2").startswith("MERGED "), result_of(model, "t2")
    assert (line(project_dir), line(project_dir, 5)) == (
        ("TWO-both", "six") if clashes else ("TWO-agent", "SIX-other")
    )
    assert branches(project_dir) == "" and worktrees(project_dir) == 1


def test_a_clash_over_changes_not_committed_is_told_and_nothing_is_merged(
    make_client, wait_run, project_dir
):
    coder = [step(edit("two", "TWO-agent")), text("done"), text("on it")]
    client, cid, snap = finished(make_client, wait_run, project_dir, [text("waits")], coder=coder)
    listed = git(project_dir, "worktree", "list", "--porcelain").splitlines()
    tree = Path([one[9:] for one in listed if one.startswith("worktree ")][1])
    held = (tree / "lines.txt").read_bytes() + b"not committed\n"
    (tree / "lines.txt").write_bytes(held)
    target = project_dir / "lines.txt"
    target.write_bytes(target.read_bytes().replace(b"two", b"TWO-user"))
    git(project_dir, "commit", "-q", "-am", "mine")
    seen, runner = {}, client.app.state.runner
    real = runner._bring_up

    def bring_up(owner, copy, *more):
        real(owner, copy, *more)
        seen["held"] = (tree / "lines.txt").read_bytes()

    runner._bring_up = bring_up
    model = model_of(client)
    up = step(call("message_agent", {"to": "Coder", "message": "settle it", "bring_up": True}, "m"))
    model.by_agent["Lead"] += [up, text("ok")]
    again(client, cid, "go on", wait_run)
    said = [str(m.get("content")) for m in model.calls_of["Coder"][-1]]
    told = COMMIT_FIRST.format(branch="koloni/two", into="main")
    assert any(told in one for one in said), said[-3:]
    assert seen["held"] == held  # (its work as it was, no marks)


def test_a_go_on_that_breaks_off_leaves_no_link_in_a_waiting_cards_folder(
    make_client, wait_run, project_dir, monkeypatch
):
    from types import SimpleNamespace

    (project_dir / ".gitignore").write_text(".venv/\n", encoding="utf-8")
    (project_dir / ".venv").mkdir()
    client, _cid, snap = finished(make_client, wait_run, project_dir, [text("waits")])
    listed = git(project_dir, "worktree", "list", "--porcelain").splitlines()
    tree = Path([one[9:] for one in listed if one.startswith("worktree ")][1])

    def breaks(_root):
        raise RuntimeError("made-up")

    monkeypatch.setattr("app.judge.push_judge.at_start", breaks)
    coder = snap["merges"][0]["agent_id"]
    with pytest.raises(RuntimeError, match="made-up"):
        client.app.state.runner._waiting_back(
            SimpleNamespace(agent_id=coder, run_id="later"), coder
        )
    assert tree.is_dir() and not os.path.lexists(tree / ".venv")


# --- the fourth review of the plain copies' slice ----------------------------------------------


def test_fix_it_offers_take_in_and_a_turn_not_by_the_user_takes_in_too(
    make_client, wait_run, project_dir
):
    """d_q/q5: a Fix it the user clicked is the user's turn (`Run.by_user`). A held Fix it's is not
    - and takes in with take_in all the same (K1: no answer takes work in by itself), its agents
    waited for (`_users_chain`). (An approved plan's work takes in by the user's click, never as
    their word: `test_plan_take_in`.)"""
    from app.db.models import Run
    from tests.test_take_in_tool import SPAWN, run

    client, cid, _snap = run(make_client, project_dir, wait_run, [SPAWN, text("ready")])
    model = model_of(client)
    model.by_agent["Lead"] = [text("fixed")]
    before = len(model.tool_args)
    fix = client.post(
        f"/api/conversations/{cid}/messages",
        json={"content": "Fix what the check found: made-up", "typed": ""},
    ).json()["run"]["id"]
    wait_run(client, cid, fix, timeout=LONG)
    offered = [{t["function"]["name"] for t in (tools or [])} for tools in model.tool_args[before:]]
    assert any("take_in" in names for names in offered)
    runner = client.app.state.runner
    with runner._factory() as session:
        session.get_one(Run, fix).by_user = False  # (as a held Fix it's turn is)
        session.commit()
    runner._take_in_turns.pop(fix, None)
    runner._users_turns.discard(fix)
    assert runner._takes_in(fix) is True and runner._users_chain(fix) is False


# --- told to go on where its branch cannot be opened again (`tests/test_dal_takim.py`'s three,
# with take_in on): a copy, its work on a card, and why it is not on its branch said -----------


def test_told_to_go_on_after_its_branch_was_merged_it_goes_on_on_a_new_branch(
    make_client, wait_run, repo
):
    from tests.test_dal_takim import GO_ON, on_branch

    coder = [
        step(edit("two", "TWO-agent")),
        text("A done"),
        step(edit("TWO-agent", "TWO-again", "e2")),
        text("again"),
    ]
    client, cid, run_id = on_branch(make_client, repo, coder, then=[take(id="t"), GO_ON])
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert result_of(model_of(client), "t").startswith("MERGED ")
    (said,) = [t["result"] for t in snap["tool_calls"] if t["name"] == "message_agent"]
    # (`_goes_on_branch`: an agent the Orchestrator opens never goes on in a plain copy)
    assert " on koloni/coder-" in said and "koloni/fix" not in said, said
    statuses = [m["status"] for m in snap["merges"]]
    assert statuses[0] == "applied" and len(statuses) == 2, statuses
    assert snap["merges"][1]["branch"]["name"].startswith("koloni/coder-"), snap["merges"][1]
    assert lines(repo)[1].rstrip("\r") == "TWO-agent"


def test_a_branch_still_holding_git_marks_is_never_merged(make_client, wait_run, project_dir):
    held = Gate()
    coder = [step(edit("two", "TWO-agent")), held.step(text("done")), text("left as it is")]
    up = step(call("message_agent", {"to": "Coder", "message": "settle it", "bring_up": True}, "m"))
    client, _pid, cid, run_id = branched(
        make_client, project_dir, [take(id="t"), up, take(id="t2"), text("waits")], coder=coder
    )
    held.wait_partial()
    target = project_dir / "lines.txt"
    target.write_bytes(target.read_bytes().replace(b"two", b"TWO-user"))
    git(project_dir, "commit", "-q", "-am", "mine")
    before = untouched(project_dir)
    held.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    answer = result_of(model_of(client), "t2")
    assert "still holds git's conflict marks" in answer and answer.startswith("WAITS: ")
    assert untouched(project_dir) == before
    (merge,) = [m for m in snap["merges"] if m["status"] == "kept"]
    assert client.post(f"/api/merges/{merge['id']}/approve").status_code == 409
    assert untouched(project_dir) == before
    # Messaged again, for a question and to settle it: nothing is merged over the marks.
    why = step(call("message_agent", {"to": "Coder", "message": "why?"}, "m2"))
    model_of(client).by_agent["Lead"] += [why, up, take(id="t3"), text("in")]
    both = {"path": "lines.txt", "content": LINES.replace("two", "TWO-both")}
    reads = step(call("read_file", {"path": "lines.txt"}, "r"))
    settled = [reads, step(call("write_file", both, "w")), text("settled")]
    model_of(client).by_agent["Coder"] += [text("it was unclear"), *settled]
    again(client, cid, "ask why, then have it settled", wait_run)
    assert result_of(model_of(client), "r", "Coder").count("<<<<<<<") == 1
    answer = result_of(model_of(client), "t3")
    assert answer.startswith("MERGED ") and line(project_dir) == "TWO-both", answer


def test_a_waiting_branch_holds_nothing_the_projects_branch_can_be_switched_and_back(
    make_client, wait_run, project_dir
):
    """It locks nothing (the owner): with a branch waiting on its card the user switches the
    project's branch (the page's Switch to: 200); Merge and take_in refuse the other branch,
    saying why; switched back, it merges."""
    client, pid, cid, run_id = branched(make_client, project_dir, [text("it waits")])
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = snap["merges"]
    git(project_dir, "add", "-A")
    git(project_dir, "commit", "-q", "-m", "the user's own")  # (nothing unsaved: a switch asks)
    to = client.post(f"/api/projects/{pid}/git/switch", json={"name": "elsewhere", "new": True})
    assert to.status_code == 200, to.text
    before = untouched(project_dir)
    done = client.post(f"/api/merges/{merge['id']}/approve")
    assert done.status_code == 409 and "elsewhere" in done.text
    model = model_of(client)
    model.by_agent["Lead"] += [take(said="merge it", id="t2"), text("waits")]
    again(client, cid, "merge it", wait_run)
    assert "elsewhere" in result_of(model, "t2") and result_of(model, "t2").startswith("WAITS: ")
    assert untouched(project_dir) == before
    back = client.post(f"/api/projects/{pid}/git/switch", json={"name": "main", "new": False})
    assert back.status_code == 200, back.text
    assert client.post(f"/api/merges/{merge['id']}/approve").status_code == 200
    assert line(project_dir) == "TWO-agent"


# --- below Full auto (0.1.13 held the turn open on its card there) -----------------------------


@pytest.mark.parametrize("level", ["full_auto"])
def test_at_full_auto_the_turn_ends_and_the_click_merges_later(
    level, make_client, wait_run, project_dir
):
    from tests.test_take_in_scenarios import own_test, root_runs

    coder = [step(edit("two", "TWO-agent")), own_test("TWO-agent"), text("Done.")]
    client, cid, snap = finished(
        make_client,
        wait_run,
        project_dir,
        [text("it waits")],
        coder=coder,
        project=root_runs(),
        permission_mode=level,
    )
    (merge,) = snap["merges"]
    assert merge["status"] == "kept"
    assert line(project_dir) == "two"
    done = client.post(f"/api/merges/{merge['id']}/approve")
    assert done.status_code == 200, done.text
    assert line(project_dir) == "TWO-agent" and branches(project_dir) == ""


def test_at_full_auto_take_in_merges_on_the_users_up_front_word(make_client, wait_run, project_dir):
    client, _cid, snap = finished(
        make_client,
        wait_run,
        project_dir,
        [take(said="and merge it", id="t"), text("merged")],
        permission_mode="full_auto",
    )
    assert result_of(model_of(client), "t").startswith("MERGED ")
    assert line(project_dir) == "TWO-agent"


def test_at_full_auto_a_shutdown_with_its_card_up_returns_at_once(
    make_client, wait_run, project_dir
):
    """d_q/q6 below Full auto: 0.1.13's card held the turn and the app's close waited on it."""
    held = Gate()
    client, _pid, cid, run_id = branched(
        make_client,
        project_dir,
        [held.step(text("still thinking")), text("x")],
        permission_mode="full_auto",
    )
    started(held)  # (after its worktree is made: git's own time)
    runner = client.app.state.runner
    loop = runner._tasks[run_id].get_loop()
    done = threading.Event()

    def closing():
        asyncio.run_coroutine_threadsafe(runner.shutdown(), loop).result(timeout=scaled(15))
        done.set()

    thread = threading.Thread(target=closing)
    thread.start()
    held.release()
    thread.join(scaled(20))
    assert done.is_set(), "shutdown waited on the card"


def test_a_pull_requests_ask_is_said_on_the_card_and_nothing_goes_up_before_a_click_may(
    make_client, wait_run, repo, github
):
    """0.1.13's ask before a push (your commits origin does not have), at the click's moment: said
    on the card, nothing pushed; the push still waits for theirs, then a click opens it."""
    from tests.test_dal_takim import PR, gh_calls, pushed_main

    bare, log = github
    client, cid, run_id = pull_request_project(make_client, repo, [])
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = snap["merges"]
    first = client.post(f"/api/merges/{merge['id']}/approve", json=PR)
    assert first.status_code == 409 and "not on" in first.text, first.text
    assert not [one for one in gh_calls(log) if one[:2] == ["pr", "create"]]
    assert git(bare, "branch", "--list") == ""
    (shown,) = snap_of(client, cid)["merges"]
    assert shown["status"] == "kept" and "not on" in shown["branch"]["note"]
    # (Said once; the push itself still never carries the user's own commits: 0.1.13's gate.)
    second = client.post(f"/api/merges/{merge['id']}/approve", json=PR)
    assert second.status_code == 409 and "push main first" in second.text, second.text
    assert git(bare, "branch", "--list") == ""
    pushed_main(repo)
    third = client.post(f"/api/merges/{merge['id']}/approve", json=PR)
    assert third.status_code == 200, third.text
    assert third.json()["commit"]["state"] == "pull_request"


def test_a_second_branch_goes_in_where_git_knows_no_identity(project_dir, monkeypatch):
    """Two agents' branches from one commit, no `user.name` anywhere: the second merge is no
    fast-forward, and git asks `merge --squash` for a committer - KOLONİ's own, as its commit's."""
    empty = project_dir.parent / "gitconfig"
    empty.write_text("[user]\n\tuseConfigOnly = true\n")  # (no guess from the host's name)
    home = str(project_dir.parent)
    for name, value in (("GIT_CONFIG_GLOBAL", str(empty)), ("GIT_CONFIG_NOSYSTEM", "1")):
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("HOME", home)
    monkeypatch.setenv("XDG_CONFIG_HOME", home)
    for name in ("AUTHOR_NAME", "AUTHOR_EMAIL", "COMMITTER_NAME", "COMMITTER_EMAIL"):
        monkeypatch.delenv(f"GIT_{name}", raising=False)
    monkeypatch.delenv("EMAIL", raising=False)
    who = ("-c", "user.name=a", "-c", "user.email=a@example.com", "-c", "commit.gpgsign=false")
    git(project_dir, "init", "-q", "-b", "main")
    git(project_dir, *who, "commit", "-q", "--allow-empty", "-m", "start")
    tips = []
    for one in ("one", "two"):
        git(project_dir, "switch", "-q", "-c", f"koloni/{one}", "main")
        (project_dir / f"{one}.txt").write_text(one)
        git(project_dir, "add", f"{one}.txt")
        git(project_dir, *who, "commit", "-q", "-m", one)
        tips.append(git(project_dir, "rev-parse", "HEAD"))
        git(project_dir, "switch", "-q", "main")
    asked = subprocess.run(
        ["git", "var", "GIT_COMMITTER_IDENT"], cwd=project_dir, capture_output=True
    )
    assert asked.returncode != 0, asked.stdout
    for tip in tips:
        kgit.merge_branch(project_dir, tip, "Merge", project_dir.parent / "nh", "main")
    assert (project_dir / "two.txt").read_text() == "two"
    assert git(project_dir, "log", "-2", "--format=%ae %ce").split() == ["koloni@localhost"] * 4
