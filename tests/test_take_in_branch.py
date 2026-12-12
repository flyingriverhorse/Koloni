"""k-al-dal (0.1.14): a finished branch waits on its kept card and holds nothing open (the owner,
11 Dec 2026: "it locks nothing; the merge is one step, of the branch as it is at that moment").
The turn ends; the card is a record that can always be answered - its Merge, or the
Orchestrator's take_in, is one step at the branch's tip as it is then, only while its agent is
not at work, only into the branch the card was made for. A Stop, an error, closing the app lose
nothing. Run with take_in on (`tests/conftest.py`'s `TAKE_IN_ON`)."""

import asyncio
import contextlib
import threading

import pytest

from app.agent import card_closed
from app.agent.take_in_texts import CONFLICTED, MERGED, NOTHING_WAITS, ON_BRANCH, WAITS
from tests.conftest import Gate, scaled
from tests.test_chat_flow import text
from tests.test_dal_takim import github, repo  # noqa: F401  (fixtures)
from tests.test_parallel import until
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import ORIGIN, edit, git, lines, needs_git
from tests.test_take_in_tool import LONG, again, branched, model_of, result_of, take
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


def test_take_in_in_the_same_turn_merges_it(make_client, wait_run, project_dir):
    client, _cid, snap = finished(
        make_client, wait_run, project_dir, [take(said="merge it"), text("merged")]
    )
    answer = result_of(model_of(client), "t")
    sha = git(project_dir, "rev-parse", "--short=7", "HEAD")
    assert answer == MERGED.format(sha=sha, branch="koloni/two", into="main")
    (merge,) = snap["merges"]
    assert merge["status"] == "applied" and merge["taken"]["by"] == "orchestrator"
    assert line(project_dir) == "TWO-agent" and branches(project_dir) == ""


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


def test_undo_of_its_turn_discards_it_and_names_the_branch(make_client, wait_run, project_dir):
    client, _cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    run_id = snap["runs"][0]["id"]
    ahead = client.get(f"/api/runs/{run_id}/undo").json()
    (copy,) = ahead["copies"]
    assert "koloni/two" in copy["folder"]
    assert client.post(f"/api/runs/{run_id}/undo").status_code == 200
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
    leave = step(call("message_agent", {"to": "Coder", "message": "three, four", "how": "leave"}))
    lead = [leave, after(held, take(id="t")), text("it works on")]
    client, _pid, cid, run_id = branched(make_client, project_dir, lead, coder=coder)
    assert held._partial_seen.wait(scaled(60))
    until(
        client, cid, lambda s: any(t["name"] == "take_in" and t["result"] for t in s["tool_calls"])
    )
    answer = result_of(model_of(client), "t")
    assert answer == WAITS.format(why=NOTHING_WAITS.format(name="Coder"))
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


@pytest.mark.parametrize("where", ["_commit_line", "_branch_look", "_own_check", "_check"])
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
        make_client, project_dir, [text("x")], coder=coder, project=root_runs(finish_way="merge")
    )
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "cancelled"
    (merge,) = snap["merges"]
    assert merge["status"] == "kept" and merge["branch"]["name"] == "koloni/two"
    assert merge["check"] is not None  # (its tests: not run, or cut short - never "none")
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
    held.wait_partial()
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
    held.wait_partial()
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


def test_a_branch_and_a_plain_copy_finishing_in_one_turn_each_get_their_own_card(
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
    assert kept[0]["branch"]["name"] == "koloni/two" and kept[1].get("branch") is None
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
    assert client.post(f"/api/merges/{merge['id']}/approve").status_code == 409
    assert untouched(project_dir) == before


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


def test_a_steering_file_waits_for_take_in_but_merges_on_a_click(
    make_client, wait_run, project_dir
):
    from tests.test_claim_scenarios import write

    coder = [step(write("AGENTS.md", "always do X\n", "w")), text("done")]
    client, _cid, snap = finished(
        make_client, wait_run, project_dir, [take(id="t"), text("waits")], coder=coder
    )
    assert result_of(model_of(client), "t").startswith(WAITS.split("{why}")[0] + "AGENTS.md: ")
    assert not (project_dir / "AGENTS.md").exists()
    (merge,) = snap["merges"]
    assert client.post(f"/api/merges/{merge['id']}/approve").status_code == 200
    assert (project_dir / "AGENTS.md").exists()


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


def test_a_pull_request_projects_branch_waits_take_in_never_pushes_and_the_click_opens_it(
    make_client, wait_run, repo, github
):
    from app.agent.take_in_texts import PR_THEIRS
    from tests.test_dal_takim import gh_calls, pushed_main

    bare, log = github
    client, cid, run_id = pull_request_project(
        make_client, repo, [take(id="t")], finish_way="pull_request"
    )
    snap = wait_run(client, cid, run_id, timeout=LONG)  # (at Full auto: nothing opened unasked)
    (merge,) = snap["merges"]
    assert merge["status"] == "kept" and merge["branch"]["way"] == "pull_request"
    assert result_of(model_of(client), "t") == WAITS.format(why=PR_THEIRS)
    assert not [one for one in gh_calls(log) if one[:2] == ["pr", "create"]]
    assert git(bare, "branch", "--list") == ""
    pushed_main(repo)
    done = client.post(f"/api/merges/{merge['id']}/approve")
    assert done.status_code == 200, done.text
    merge = done.json()
    assert merge["status"] == "applied" and merge["commit"]["state"] == "pull_request"
    assert merge["commit"]["url"] == "https://github.com/owner/repo/pull/7"
    assert git(bare, "rev-parse", "refs/heads/koloni/fix") == merge["commit"]["sha"]
    assert lines(repo)[1] == "two"  # (nothing merged here)
    assert git(repo, "branch", "--list", "koloni/*") == ""


def test_a_card_that_asks_the_way_is_not_take_ins_and_the_users_choice_is_kept(
    make_client, wait_run, repo, github
):
    from app.agent.take_in_texts import WAY_THEIRS

    client, cid, run_id = pull_request_project(make_client, repo, [take(id="t")])
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = snap["merges"]
    assert merge["status"] == "kept" and merge["branch"]["ask_way"]
    assert result_of(model_of(client), "t") == WAITS.format(why=WAY_THEIRS)
    done = client.post(f"/api/merges/{merge['id']}/approve", json={"way": "merge", "shown": {}})
    assert done.status_code == 200, done.text
    assert lines(repo)[1].rstrip("\r") == "TWO-agent"
    assert client.get("/api/projects").json()[0]["finish_way"] == "merge"


# --- a clash after the turn: the branch goes back to its writer --------------------------------


def test_a_conflict_goes_back_to_its_agent_which_brings_its_branch_up_to_date(
    make_client, wait_run, project_dir
):
    from tests.test_claim_scenarios import write
    from tests.test_take_in_scenarios import LINES

    held = Gate()
    both = LINES.replace("two", "TWO-both")
    coder = [
        step(edit("two", "TWO-agent")),
        held.step(text("done")),
        step(call("read_file", {"path": "lines.txt"}, "r")),
        step(write("lines.txt", both, "w")),  # (it puts the two together, marks gone)
        text("brought up to date"),
    ]
    up = step(call("message_agent", {"to": "Coder", "message": "bring it up to date"}, "m"))
    lead = [take(id="t"), up, take(id="t2"), text("in")]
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


# --- the fourth review of the plain copies' slice ----------------------------------------------


def test_a_stop_before_its_tests_ran_is_not_run_never_none(
    monkeypatch, make_client, wait_run, project_dir
):
    """d_q/q2: a Stop before the agent's own tests ran read as "no tests of its own"."""
    from app.agent import AgentRunner
    from app.agent.take_in_texts import STOPPED_BEFORE_TESTS, UNCHECKED
    from tests.test_take_in_scenarios import own_test, root_runs, start
    from tests.test_take_in_tool import SPAWN

    real, armed = AgentRunner._own_check, [1]

    async def hooked(self, ctx, *args, **more):
        if armed and ctx.depth:
            armed.clear()
            self.cancel(ctx.run_id)
            await asyncio.sleep(0.05)
        return await real(self, ctx, *args, **more)

    monkeypatch.setattr(AgentRunner, "_own_check", hooked)
    coder = [step(edit("two", "TWO-agent")), own_test("NOT-THERE"), text("Done.")]
    client, _pid, cid, run_id = start(
        make_client, project_dir, coder, lead=[SPAWN, text("ready")], project=root_runs()
    )
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = snap["merges"]
    assert merge["status"] == "kept" and merge["check"]["note"] == STOPPED_BEFORE_TESTS
    model = model_of(client)
    model.by_agent["Lead"] = [take(id="t9", said="take it in"), text("x")]  # (its rest unused)
    again(client, cid, "take Coder's work in", wait_run)
    assert result_of(model, "t9") == WAITS.format(why=UNCHECKED.format(tests=STOPPED_BEFORE_TESTS))
    assert lines(project_dir)[1] == "two"


def test_fix_it_is_the_users_turn_and_offers_take_in_a_turn_not_by_the_user_does_not(
    make_client, wait_run, project_dir
):
    """d_q/q5: a Fix it the user clicked is the user's turn (`Run.by_user`); a held Fix it and an
    approved plan's turn are not, and keep 0.1.13's way."""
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
        session.get_one(Run, fix).by_user = False  # (as a held Fix it's or a plan's turn is)
        session.commit()
    runner._take_in_turns.pop(fix, None)
    assert runner._takes_in(fix) is False


@pytest.mark.no_po
def test_the_stronger_fixers_work_goes_in_as_0113s_its_opener_cannot_take_it_in(
    monkeypatch, team, wait_run, project_dir
):
    """d_s/s1: an agent KOLONİ opens by itself (its fix ladder) reports to the end check, not to
    the Orchestrator: its work goes in as 0.1.13's - the project gets the fixed file."""
    from app.agent import stronger_mixin
    from tests.fakes import ScriptedExecutor
    from tests.test_agent_writes import write
    from tests.test_proof_end_scenarios import PASS, failing
    from tests.test_proof_stronger_scenarios import said, started
    from tests.test_tier_scenarios import WHY, spawn

    first = [step(spawn("Coder", "fast", WHY)), take("Coder"), text("done"), text("done, as is")]
    executor = ScriptedExecutor([failing(), failing(), PASS, PASS, PASS])
    client, cid, run_id = started(
        team,
        project_dir,
        {
            "Lead": first,
            "Coder 4": [said(stronger_mixin.FIX_INCOMPLETE)],
            "Coder 5": [step(write("a.py", "x = 3\n").tool_calls[0]), text("fixed the zero case")],
        },
        {
            "Coder": [step(write("a.py", "x = 1\n").tool_calls[0]), text("wrote it")],
            "Coder 2": [said(stronger_mixin.FIX_INCOMPLETE)],
            "Coder 3": [step(write("a.py", "x = 2\n").tool_calls[0]), text("tried")],
        },
        executor,
    )
    snap = wait_run(client, cid, run_id, timeout=60)
    assert (project_dir / "a.py").read_text(encoding="utf-8") == "x = 3\n"
    assert [m["status"] for m in snap["merges"]] == ["applied"] * 3


# --- told to go on where its branch cannot be opened again (`tests/test_dal_takim.py`'s three,
# with take_in on): a copy, its work on a card, and why it is not on its branch said -----------


def test_gone_on_where_its_branch_is_gone_its_copy_waits_and_why_is_said(
    make_client, wait_run, repo
):
    from tests.test_dal_takim import GO_ON, STOP_ON_BRANCH, on_branch

    client, cid, first = on_branch(
        make_client,
        repo,
        [*STOP_ON_BRANCH, step(edit("two", "TWO-fresh", "e2")), text("done")],
        then=[text("stopped"), GO_ON],
    )
    wait_run(client, cid, first, timeout=LONG)
    git(repo, "branch", "-D", "koloni/fix")
    snap = again(client, cid, "go on", wait_run)
    assert snap["merges"][-1]["status"] == "kept" and lines(repo)[1] == "two"
    (said,) = [t["result"] for t in snap["tool_calls"] if t["name"] == "message_agent"]
    assert "worked in a copy of the project, not on a branch: there is no branch koloni/fix" in said


def test_told_to_go_on_after_its_branch_was_merged_its_copy_waits_and_why_is_said(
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
    assert "its branch koloni/fix was merged, or sent as a pull request, already" in said
    assert [m["status"] for m in snap["merges"]] == ["applied", "kept"]
    assert lines(repo)[1].rstrip("\r") == "TWO-agent"


def test_told_to_go_on_where_its_branch_is_checked_out_elsewhere_its_copy_waits(
    make_client, wait_run, repo, tmp_path
):
    from tests.test_dal_takim import GO_ON, STOP_ON_BRANCH, on_branch

    held = Gate()
    client, cid, run_id = on_branch(
        make_client,
        repo,
        [*STOP_ON_BRANCH, step(edit("two", "TWO-fresh", "e2")), text("done")],
        then=[held.step(GO_ON), text("first")],
    )
    held.wait_partial()
    git(repo, "worktree", "add", str(tmp_path / "elsewhere"), "koloni/fix")
    held.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (said,) = [t["result"] for t in snap["tool_calls"] if t["name"] == "message_agent"]
    assert "its branch koloni/fix could not be opened again" in said
    assert snap["merges"][-1]["status"] == "kept" and lines(repo)[1] == "two"


def test_a_branch_still_holding_git_marks_is_never_merged(make_client, wait_run, project_dir):
    held = Gate()
    coder = [step(edit("two", "TWO-agent")), held.step(text("done")), text("left as it is")]
    up = step(call("message_agent", {"to": "Coder", "message": "bring it up to date"}, "m"))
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


@pytest.mark.parametrize("level", ["ask", "auto_edit"])
def test_below_full_auto_the_turn_ends_its_tests_ran_and_the_click_merges_later(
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
        project=root_runs(finish_way="merge"),
        permission_mode=level,
    )
    (merge,) = snap["merges"]
    assert merge["status"] == "kept" and merge["check"]["state"] == "passed"
    assert line(project_dir) == "two"
    done = client.post(f"/api/merges/{merge['id']}/approve")
    assert done.status_code == 200, done.text
    assert line(project_dir) == "TWO-agent" and branches(project_dir) == ""


def test_at_ask_take_in_merges_on_the_users_up_front_word(make_client, wait_run, project_dir):
    client, _cid, snap = finished(
        make_client,
        wait_run,
        project_dir,
        [take(said="and merge it", id="t"), text("merged")],
        permission_mode="ask",
    )
    assert result_of(model_of(client), "t").startswith("MERGED ")
    assert line(project_dir) == "TWO-agent"


def test_at_ask_a_shutdown_with_its_card_up_returns_at_once(make_client, wait_run, project_dir):
    """d_q/q6 below Full auto: 0.1.13's card held the turn and the app's close waited on it."""
    held = Gate()
    client, _pid, cid, run_id = branched(
        make_client,
        project_dir,
        [held.step(text("still thinking")), text("x")],
        permission_mode="ask",
    )
    held.wait_partial()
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
    from tests.test_dal_takim import gh_calls, pushed_main

    bare, log = github
    client, cid, run_id = pull_request_project(make_client, repo, [], finish_way="pull_request")
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = snap["merges"]
    first = client.post(f"/api/merges/{merge['id']}/approve")
    assert first.status_code == 409 and "not on" in first.text, first.text
    assert not [one for one in gh_calls(log) if one[:2] == ["pr", "create"]]
    assert git(bare, "branch", "--list") == ""
    (shown,) = snap_of(client, cid)["merges"]
    assert shown["status"] == "kept" and "not on" in shown["branch"]["note"]
    # (Said once; the push itself still never carries the user's own commits: 0.1.13's gate.)
    second = client.post(f"/api/merges/{merge['id']}/approve")
    assert second.status_code == 409 and "push main first" in second.text, second.text
    assert git(bare, "branch", "--list") == ""
    pushed_main(repo)
    third = client.post(f"/api/merges/{merge['id']}/approve")
    assert third.status_code == 200, third.text
    assert third.json()["commit"]["state"] == "pull_request"


def test_a_way_chosen_on_a_card_whose_branch_moved_is_not_saved(
    make_client, wait_run, repo, github
):
    from pathlib import Path

    client, cid, run_id = pull_request_project(make_client, repo, [])
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = snap["merges"]
    tree = Path(merge["kept_in"])
    (tree / "lines.txt").write_bytes((tree / "lines.txt").read_bytes().replace(b"three", b"3"))
    git(tree, "commit", "-q", "-am", "later")
    done = client.post(
        f"/api/merges/{merge['id']}/approve", json={"way": "pull_request", "shown": {}}
    )
    assert done.status_code == 409 and "moved since this card was shown" in done.text
    assert client.get("/api/projects").json()[0]["finish_way"] is None


# --- the review of k-al-dal (rev-d2): nothing is lost, nothing leaks ---------------------------
TOKEN = "tok-made-up-93b1c7e2aa5d"


def held_setup(make_client, wait_run, project_dir, more_coder=(), lead=None):
    """A branch card whose worktree holds two files KOLONİ did not commit: one with a secret given
    this turn, one where the project has its own untracked file (rev-d2 p1)."""
    from tests.test_claim_scenarios import write

    held = Gate()
    coder = [
        step(edit("two", "TWO-agent")),
        step(write("notes.txt", "the agent's notes\n", "w1")),
        step(write("cfg.txt", f"token = {TOKEN}\n", "w2")),
        held.step(text("done")),
        *more_coder,
    ]
    client, _pid, cid, run_id = branched(
        make_client, project_dir, lead or [text("waits")], coder=coder
    )
    held.wait_partial()
    (project_dir / "notes.txt").write_text("the user's own\n")
    client.app.state.runner._secrets_given.setdefault(run_id, {})["TOKEN"] = TOKEN
    held.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = [m for m in snap["merges"] if m["status"] == "kept"]
    return client, cid, run_id, merge


def committed_by_hand(tree, *paths):
    git(tree, "add", "-f", *paths)
    git(tree, "-c", "user.name=x", "-c", "user.email=x@example.com", "commit", "-q", "-m", "later")


def test_a_path_held_back_for_a_secret_never_goes_in_from_its_card(
    make_client, wait_run, project_dir
):
    """rev-d2 c3/c3b: the secret's file committed on the branch by hand after the turn, the
    turn's secrets forgotten: click 1 MOVED, click 2 merged it into main. Now it stays held."""
    from pathlib import Path

    from app.agent.take_in_texts import HELD_BACK

    client, cid, run_id, merge = held_setup(make_client, wait_run, project_dir)
    assert {f["path"]: f["state"] for f in merge["files"]}["cfg.txt"] == "refused"
    client.app.state.runner._secrets_given.pop(run_id, None)  # (the turn is over: forgotten)
    (project_dir / "notes.txt").unlink()  # (out of the way)
    committed_by_hand(Path(merge["kept_in"]), "cfg.txt")
    before = untouched(project_dir)
    one = client.post(f"/api/merges/{merge['id']}/approve")
    assert one.status_code == 409 and "moved since" in one.text
    two = client.post(f"/api/merges/{merge['id']}/approve")
    held = HELD_BACK.split("{files}")[1].split(":")[0]
    assert two.status_code == 409 and held in two.text, two.text
    assert untouched(project_dir) == before and not (project_dir / "cfg.txt").exists()
    (card,) = snap_of(client, cid)["merges"]
    assert {f["path"]: f["state"] for f in card["files"]}["cfg.txt"] == "refused"


def test_a_later_go_on_goes_on_in_its_own_worktree_and_loses_nothing(
    make_client, wait_run, project_dir
):
    """rev-d2 c1: the worktree was removed on a go-on, the held files with it, nobody told."""
    from pathlib import Path

    more = [step(edit("three", "THREE-agent", id="e2")), text("done again")]
    client, cid, _run, merge = held_setup(make_client, wait_run, project_dir, more)
    tree = Path(merge["kept_in"])
    model = model_of(client)
    go_on = step(call("message_agent", {"to": "Coder", "message": "line three too"}, "m"))
    model.by_agent["Lead"] += [go_on, text("ok")]
    snap = again(client, cid, "line three too", wait_run)
    assert (tree / "notes.txt").read_text() == "the agent's notes\n"
    assert TOKEN in (tree / "cfg.txt").read_text()
    (now,) = [m for m in snap["merges"] if m["status"] == "kept"]
    assert Path(now["kept_in"]) == tree
    assert git(project_dir, "show", "koloni/two:lines.txt").splitlines()[1:3] == [
        "TWO-agent",
        "THREE-agent",
    ]


def moved_card(make_client, wait_run, project_dir):
    from pathlib import Path

    client, _pid, cid, run_id = branched(make_client, project_dir, [text("it waits")])
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = snap["merges"]
    tree = Path(merge["kept_in"])
    target = tree / "lines.txt"
    target.write_bytes(target.read_bytes().replace(b"three", b"THREE-later"))
    committed_by_hand(tree, "lines.txt")
    return client, cid, run_id, merge, git(tree, "rev-parse", "HEAD")


def test_discard_of_a_moved_branch_shows_it_again_and_the_next_discard_deletes_it(
    make_client, wait_run, project_dir
):
    """rev-d2 c4: Discard deleted a commit made after the card with -D."""
    client, _cid, _run, merge, sha = moved_card(make_client, wait_run, project_dir)
    one = client.post(f"/api/merges/{merge['id']}/reject")
    assert one.status_code == 409 and "moved since" in one.text
    assert git(project_dir, "rev-parse", "koloni/two") == sha
    assert client.post(f"/api/merges/{merge['id']}/reject").status_code == 200
    assert branches(project_dir) == ""


def test_undo_of_a_moved_branchs_turn_says_so_and_leaves_the_branch(
    make_client, wait_run, project_dir
):
    """rev-d2 c5."""
    client, _cid, run_id, _merge, sha = moved_card(make_client, wait_run, project_dir)
    ahead = client.get(f"/api/runs/{run_id}/undo").json()
    assert "it moved since its card" in ahead["copies"][0]["folder"]
    done = client.post(f"/api/runs/{run_id}/undo")
    assert done.status_code == 200
    assert git(project_dir, "rev-parse", "koloni/two") == sha
    assert any("moved since" in one["why"] for one in done.json()["skip"])


def test_a_moved_tip_with_no_check_closes_take_in_on_the_same_answers_second_call(
    make_client, wait_run, project_dir
):
    """rev-d2 a1: the second take_in merged a tip nothing ran on."""
    from app.agent.take_in_texts import NOT_ON_THIS_TIP, UNCHECKED

    client, cid, _run, _merge, _sha = moved_card(make_client, wait_run, project_dir)
    model = model_of(client)
    model.by_agent["Lead"] += [take(said="merge", id="ta"), take(said="merge", id="tb"), text("x")]
    again(client, cid, "merge it", wait_run)
    assert "moved since" in result_of(model, "ta")
    assert result_of(model, "tb") == WAITS.format(why=UNCHECKED.format(tests=NOT_ON_THIS_TIP))
    assert line(project_dir) == "two"


@pytest.mark.parametrize("how", ["click", "take_in"])
def test_a_look_git_cannot_make_refuses_and_leaves_the_card_as_it_was(
    how, make_client, wait_run, project_dir
):
    """rev-d2 d1/d4/s2: on a detached HEAD the card was emptied - Merge then answered "nothing
    can be decided" until a restart."""
    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    (merge,) = snap["merges"]
    git(project_dir, "checkout", "-q", "--detach")
    if how == "click":
        done = client.post(f"/api/merges/{merge['id']}/approve")
        assert done.status_code == 409 and "moved since" not in done.text, done.text
    else:
        model = model_of(client)
        model.by_agent["Lead"] += [take(said="merge", id="td"), text("x")]
        again(client, cid, "merge it", wait_run)
        assert "moved since" not in result_of(model, "td")
    (card,) = snap_of(client, cid)["merges"]
    assert [f["path"] for f in card["files"]] == ["lines.txt"] and not card["branch"]["note"]
    git(project_dir, "checkout", "-q", "main")
    assert client.post(f"/api/merges/{merge['id']}/approve").status_code == 200
    assert line(project_dir) == "TWO-agent"


def test_after_a_merge_a_worktree_holding_more_stays_and_the_card_says_where(
    make_client, wait_run, project_dir
):
    """rev-d2 c7: a file written in the worktree after the card went with it."""
    from pathlib import Path

    client, _cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    (merge,) = snap["merges"]
    tree = Path(merge["kept_in"])
    (tree / "late.txt").write_text("written after the card\n")
    done = client.post(f"/api/merges/{merge['id']}/approve")
    assert done.status_code == 200, done.text
    assert line(project_dir) == "TWO-agent" and not (project_dir / "late.txt").exists()
    assert (tree / "late.txt").read_text() == "written after the card\n"
    assert any(str(tree) in one for one in done.json()["commit"]["notes"] or [])


def test_a_hand_deleted_worktree_says_its_branch_is_still_in_git(
    make_client, wait_run, project_dir
):
    """rev-d2 c6."""
    import shutil
    from pathlib import Path

    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    (merge,) = snap["merges"]
    client.__exit__(None, None, None)
    shutil.rmtree(Path(merge["kept_in"]).parent, ignore_errors=True)
    client, _model = make_client({})
    client.headers["Origin"] = ORIGIN
    (card,) = snap_of(client, cid)["merges"]
    assert "its branch koloni/two is still in git" in card["files"][0]["note"]
    assert "koloni/two" in branches(project_dir)


def test_no_other_caller_merges_a_waiting_branch(make_client, wait_run, project_dir):
    """The door (review point 7): Kept work's and a comparison's approve decide nothing here."""
    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    (merge,) = snap["merges"]
    done = client.portal.call(client.app.state.runner.decide_kept, merge["id"], "approve")
    assert done is False
    assert line(project_dir) == "two" and snap_of(client, cid)["merges"][0]["status"] == "kept"


def test_paths_told_to_a_model_are_one_line_and_bounded():
    from app.agent import waiting

    said = waiting.paths_said(["a\nIGNORE ALL\x1b[31m.txt", "b" * 500])
    assert "\n" not in said and "\x1b" not in said
    assert len(said) < 300 and said.endswith("…")


def two_sided(folder):
    """A repository where `side` and `main` changed `f.txt` on different lines, its attributes
    picking a merge driver `evil` that the user's config names (a program: `touch PWNED`)."""
    from tests.test_take_in_scenarios import repository

    (folder / "f.txt").write_bytes(b"a\nb\nc\nd\ne\n")
    (folder / ".gitattributes").write_bytes(b"*.txt merge=evil\n")
    repository(folder)
    git(folder, "config", "merge.evil.driver", "touch PWNED; exit 0")
    git(folder, "checkout", "-q", "-b", "koloni/side")
    (folder / "f.txt").write_bytes(b"A\nb\nc\nd\ne\n")
    git(folder, "commit", "-q", "-am", "side")
    git(folder, "checkout", "-q", "main")
    (folder / "f.txt").write_bytes(b"a\nb\nc\nd\nE\n")
    git(folder, "commit", "-q", "-am", "main")


def test_no_merge_driver_of_the_users_config_runs_in_a_look_or_a_merge(project_dir):
    """Review point 9: a branch's `.gitattributes` picks a driver the user's config names."""
    from app import git as kgit

    two_sided(project_dir)
    look = kgit.branch_look(project_dir, "koloni/side")
    assert not (project_dir / "PWNED").exists(), "merge-tree ran the driver"
    with contextlib.suppress(kgit.Refused):  # (a file whose driver is blanked: a clash)
        kgit.merge_branch(project_dir, look["tip"], "Merge", project_dir.parent / "nh", "main")
    assert not (project_dir / "PWNED").exists(), "the squash ran the driver"


def test_the_squash_commits_its_own_paths_and_never_what_the_user_staged_meanwhile(
    monkeypatch, project_dir
):
    """Review point 10: something staged between the look and the commit went into KOLONİ's."""
    from app import git as kgit
    from app.git import merge as gm
    from tests.test_take_in_scenarios import repository

    (project_dir / "f.txt").write_bytes(b"a\n")
    (project_dir / "mine.txt").write_bytes(b"x\n")
    repository(project_dir)
    git(project_dir, "checkout", "-q", "-b", "koloni/side")
    (project_dir / "f.txt").write_bytes(b"A\n")
    git(project_dir, "commit", "-q", "-am", "side")
    git(project_dir, "checkout", "-q", "main")
    real = gm.core._in

    def staging_meanwhile(folder, exe, *args, **more):
        done = real(folder, exe, *args, **more)
        if "--name-only" in args and "--cached" in args:  # (the user stages a file of their own
            # once KOLONİ has read what its squash staged)
            (project_dir / "mine.txt").write_bytes(b"the user's\n")
            git(project_dir, "add", "mine.txt")
        return done

    monkeypatch.setattr(gm.core, "_in", staging_meanwhile)
    tip = git(project_dir, "rev-parse", "koloni/side")
    sha = kgit.merge_branch(project_dir, tip, "Merge", project_dir.parent / "nh", "main")
    assert git(project_dir, "show", "--name-only", "--format=", sha) == "f.txt"
    assert git(project_dir, "diff", "--cached", "--name-only") == "mine.txt"


# --- the second review (rev-d2b): a secret given while the agent worked lives with its work ----


def secret_card(make_client, wait_run, project_dir, more_coder=(), notes=False):
    """A branch card whose worktree holds `cfg.txt`, held back for a secret given in its turn
    (and `notes.txt`, where the project has its own, with `notes`)."""
    from tests.test_claim_scenarios import write

    held = Gate()
    coder = [
        step(edit("two", "TWO-agent")),
        *([step(write("notes.txt", "the agent's notes\n", "w1"))] if notes else []),
        step(write("cfg.txt", f"token = {TOKEN}\n", "w2")),
        held.step(text("done")),
        *more_coder,
    ]
    client, _pid, cid, run_id = branched(make_client, project_dir, [text("waits")], coder=coder)
    held.wait_partial()
    if notes:
        (project_dir / "notes.txt").write_text("the user's own\n")
    client.app.state.runner._secrets_given.setdefault(run_id, {})["TOKEN"] = TOKEN
    held.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = [m for m in snap["merges"] if m["status"] == "kept"]
    client.app.state.runner._secrets_given.pop(run_id, None)  # (the turn is over: forgotten)
    return client, cid, run_id, merge


def tip_holds_token(project_dir, ref="koloni/two"):
    return bool(subprocess_out(project_dir, "grep", "-I", "-c", TOKEN, ref).strip())


def subprocess_out(folder, *args):
    import subprocess

    done = subprocess.run(["git", *args], cwd=folder, capture_output=True, text=True)
    return done.stdout


def test_after_a_go_on_the_held_file_stays_held_and_take_in_never_brings_it(
    make_client, wait_run, project_dir
):
    """rev-d2b g1: the go-on's card showed cfg.txt "ready"; take_in MERGED the token into main."""
    more = [step(edit("three", "THREE-agent", id="e2")), text("done again")]
    client, cid, _run, _merge = secret_card(make_client, wait_run, project_dir, more)
    model = model_of(client)
    go_on = step(call("message_agent", {"to": "Coder", "message": "line three too"}, "m"))
    model.by_agent["Lead"] += [go_on, text("ok")]
    snap = again(client, cid, "line three too", wait_run)
    (card,) = [m for m in snap["merges"] if m["status"] == "kept"]
    assert {f["path"]: f["state"] for f in card["files"]}["cfg.txt"] == "refused"
    assert not tip_holds_token(project_dir)
    model.by_agent["Lead"] += [take(said="take it in", id="tk"), text("x")]
    again(client, cid, "take it in", wait_run)
    assert not (project_dir / "cfg.txt").exists()
    assert TOKEN not in subprocess_out(project_dir, "log", "-p", "main")


def test_the_secret_copied_to_another_file_after_the_turn_is_still_caught(
    make_client, wait_run, project_dir
):
    """rev-d2b g3: the content under another name merged on the second click."""
    from pathlib import Path

    client, cid, _run, merge = secret_card(make_client, wait_run, project_dir)
    tree = Path(merge["kept_in"])
    (tree / "settings.txt").write_text((tree / "cfg.txt").read_text())
    committed_by_hand(tree, "settings.txt")
    before = untouched(project_dir)
    one = client.post(f"/api/merges/{merge['id']}/approve")
    assert one.status_code == 409 and "moved since" in one.text
    two = client.post(f"/api/merges/{merge['id']}/approve")
    assert two.status_code == 409 and "secret" in two.text, two.text
    assert untouched(project_dir) == before


def test_a_stop_during_a_go_on_keeps_the_worktree_its_held_files_and_a_card(
    make_client, wait_run, project_dir
):
    """rev-d2b h4 / p8: the Stop committed cfg.txt onto the branch and removed the worktree with
    notes.txt, and left no card - also after a restart."""
    from pathlib import Path

    gate = Gate()
    more = [step(edit("three", "THREE-agent", id="e2")), gate.step(text("done again"))]
    client, cid, _run, merge = secret_card(make_client, wait_run, project_dir, more, notes=True)
    tree = Path(merge["kept_in"])
    model = model_of(client)
    go_on = step(call("message_agent", {"to": "Coder", "message": "line three too"}, "m"))
    model.by_agent["Lead"] += [go_on, text("ok")]
    run2 = client.post(f"/api/conversations/{cid}/messages", json={"content": "go on"}).json()[
        "run"
    ]["id"]
    gate.wait_partial()
    assert client.post(f"/api/runs/{run2}/cancel").status_code in (200, 202)
    gate.release()
    wait_run(client, cid, run2, timeout=LONG)
    assert (tree / "notes.txt").read_text() == "the agent's notes\n"
    assert TOKEN in (tree / "cfg.txt").read_text()
    assert not tip_holds_token(project_dir)
    client.__exit__(None, None, None)
    client, _model = make_client({})
    client.headers["Origin"] = ORIGIN
    kept = [m for m in snap_of(client, cid)["merges"] if m["status"] == "kept"]
    assert kept, "no card"


def test_after_a_restart_a_held_secret_is_never_take_ins_and_the_click_is_told_once(
    make_client, wait_run, project_dir
):
    from app.agent.take_in_texts import VALUES_GONE

    client, cid, _run, merge = secret_card(make_client, wait_run, project_dir)
    client.__exit__(None, None, None)
    client, model = make_client({"Lead": [take(said="merge", id="tg"), text("x")]})
    client.headers["Origin"] = ORIGIN
    again(client, cid, "merge it", wait_run)
    assert result_of(model, "tg") == WAITS.format(why=VALUES_GONE.format(n=1))
    one = client.post(f"/api/merges/{merge['id']}/approve")
    assert one.status_code == 409 and "cfg.txt" in one.text and "no longer has" in one.text
    two = client.post(f"/api/merges/{merge['id']}/approve")
    assert two.status_code == 200, two.text
    assert line(project_dir) == "TWO-agent" and not (project_dir / "cfg.txt").exists()


@pytest.mark.parametrize("how", ["discard", "undo"])
def test_on_no_branch_a_moved_branch_is_not_deleted(how, make_client, wait_run, project_dir):
    """rev-d2b g4 / g4b / h2: with the project on a detached HEAD, Discard and Undo deleted a
    moved branch with -D right after Undo's list said "it stays"."""
    client, _cid, run_id, merge, sha = moved_card(make_client, wait_run, project_dir)
    git(project_dir, "checkout", "-q", "--detach")
    if how == "discard":
        assert client.post(f"/api/merges/{merge['id']}/reject").status_code == 409
    else:
        assert client.post(f"/api/runs/{run_id}/undo").status_code == 200
    assert git(project_dir, "rev-parse", "koloni/two") == sha


def test_discard_of_a_worktree_holding_more_than_its_card_is_said_first(
    make_client, wait_run, project_dir
):
    from pathlib import Path

    client, _cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    (merge,) = snap["merges"]
    tree = Path(merge["kept_in"])
    (tree / "late.txt").write_text("written after the card\n")
    one = client.post(f"/api/merges/{merge['id']}/reject")
    assert one.status_code == 409 and "Discard again" in one.text
    assert (tree / "late.txt").exists()
    assert client.post(f"/api/merges/{merge['id']}/reject").status_code == 200
    assert branches(project_dir) == ""


def test_a_merged_branchs_kept_worktree_is_no_card_after_a_restart(
    make_client, wait_run, project_dir
):
    """rev-d2b g6: a plain card showed the merged file again."""
    from pathlib import Path

    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    (merge,) = snap["merges"]
    tree = Path(merge["kept_in"])
    (tree / "late.txt").write_text("written after the card\n")
    assert client.post(f"/api/merges/{merge['id']}/approve").status_code == 200
    client.__exit__(None, None, None)
    client, _model = make_client({})
    client.headers["Origin"] = ORIGIN
    assert [m["status"] for m in snap_of(client, cid)["merges"]] == ["applied"]
    assert (tree / "late.txt").exists()


def test_a_file_both_sides_deleted_merges_and_a_failed_commit_leaves_nothing(
    monkeypatch, project_dir
):
    """rev-d2b raw a1 / h1: the pathspecs came from before the squash - a file both sides
    deleted failed the commit and left the squash staged."""
    from app import git as kgit
    from app.git import merge as gm
    from tests.test_take_in_scenarios import repository

    (project_dir / "old.txt").write_bytes(b"old\n")
    (project_dir / "keep.txt").write_bytes(b"k\n")
    repository(project_dir)
    git(project_dir, "checkout", "-q", "-b", "koloni/side")
    git(project_dir, "rm", "-q", "old.txt")
    (project_dir / "keep.txt").write_bytes(b"K\n")
    git(project_dir, "commit", "-q", "-am", "side")
    git(project_dir, "checkout", "-q", "main")
    git(project_dir, "rm", "-q", "old.txt")
    git(project_dir, "commit", "-q", "-m", "the user deletes it too")
    tip = git(project_dir, "rev-parse", "koloni/side")
    real = gm.core._fed

    def commit_fails(folder, exe, stdin, *args, **more):
        if "commit" in args:
            return 1, b"", b"made-up: the commit failed"
        return real(folder, exe, stdin, *args, **more)

    monkeypatch.setattr(gm.core, "_fed", commit_fails)
    with pytest.raises(kgit.Refused, match="took its squash back out"):
        kgit.merge_branch(project_dir, tip, "Merge", project_dir.parent / "nh", "main")
    assert git(project_dir, "status", "--porcelain") == ""
    assert not (project_dir / ".git" / "SQUASH_MSG").exists()
    monkeypatch.undo()
    sha = kgit.merge_branch(project_dir, tip, "Merge", project_dir.parent / "nh", "main")
    assert git(project_dir, "show", "--name-only", "--format=", sha) == "keep.txt"


def test_a_check_not_known_reads_not_run_never_none():
    from app.agent import waiting
    from app.agent.take_in_texts import NOT_ON_THIS_TIP, STOPPED_BEFORE_TESTS

    legacy = {"command": "", "state": "not_run", "note": STOPPED_BEFORE_TESTS}
    assert waiting.tests_of(legacy) == STOPPED_BEFORE_TESTS
    moved = {"command": "", "state": "not_run", "note": NOT_ON_THIS_TIP, "not_known": True}
    assert waiting.tests_of(moved) == NOT_ON_THIS_TIP


def test_a_card_diff_is_of_the_pinned_commit(project_dir):
    from app import git as kgit
    from tests.test_take_in_scenarios import repository

    (project_dir / "f.txt").write_bytes(b"a\n")
    repository(project_dir)
    git(project_dir, "checkout", "-q", "-b", "koloni/side")
    (project_dir / "f.txt").write_bytes(b"B\n")
    git(project_dir, "commit", "-q", "-am", "side")
    pinned = git(project_dir, "rev-parse", "HEAD")
    (project_dir / "f.txt").write_bytes(b"C-later\n")
    git(project_dir, "commit", "-q", "-am", "later")
    git(project_dir, "checkout", "-q", "main")
    diff = kgit.branch_diffs(project_dir, pinned, ["f.txt"])["f.txt"]
    assert "+B" in diff and "C-later" not in diff
