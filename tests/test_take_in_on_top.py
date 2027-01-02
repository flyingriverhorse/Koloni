"""K48: an agent's finished work put into the folder on top of what the user has not committed, with
no commit - the card's button, take_in's way uncommitted, and Undo. The files themselves:
`test_git_ontop`."""

import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from app import git as app_git
from app.agent import on_top, waiting
from app.agent.merge import prune_commit_sides
from app.agent.on_top import REPLACED
from app.agent.own_stage import THEIRS
from app.agent.take_in_texts import (
    STAGED_NOT_YOURS,
    STAGED_OWN_FIRST,
    TOP_CANNOT,
    TOP_IN,
    TOP_MAY,
)
from app.db.models import now
from tests.conftest import scaled
from tests.test_chat_flow import text, until
from tests.test_claim_scenarios import write
from tests.test_spawn import call, step
from tests.test_take_in_branch import branches, changes, snap_of, worktrees
from tests.test_take_in_scenarios import (
    LINES,
    ORIGIN,
    edit,
    git,
    lines,
    meanwhile,
    needs_git,
    repository,
    start,
)
from tests.test_take_in_tool import CODER, LONG, model_of, result_of
from tests.test_take_in_way import said_later, take
from tests.test_wake_scenarios import settled

pytestmark = needs_git
MAY = TOP_MAY[:60]


@pytest.fixture
def mine(project_dir):
    """A project whose lines.txt the user has changed since their last commit (`start` writes it
    anew over what is committed here), a file of theirs staged."""
    (project_dir / "lines.txt").write_bytes(b"committed\n")
    (project_dir / "own.txt").write_bytes(b"committed\n")
    repository(project_dir)
    (project_dir / "own.txt").write_bytes(b"staged by the user\n")
    git(project_dir, "add", "own.txt")
    return project_dir


def finished(make_client, wait_run, folder, then):
    """A chat whose Coder finished on koloni/two, begun from the folder as it was."""
    spawn = step(call("spawn_agent", {"role": "Coder", "task": "two", "on_branch": "two"}, "s"))
    client, _pid, cid, run_id = start(make_client, folder, CODER, lead=[spawn, *then])
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    return client, cid, snap


def merges(snap):
    return snap["merges"]


def state(folder):
    return (
        git(folder, "rev-parse", "HEAD"),
        git(folder, "stash", "list"),
        git(folder, "diff", "--cached"),
    )


def press(client, merge, what="approve", body=None):
    return client.post(f"/api/merges/{merge['id']}/{what}", json=body)


UNCOMMITTED = {"way": "uncommitted"}


def test_the_button_puts_it_in_with_no_commit_and_undo_takes_it_out(make_client, wait_run, mine):
    then = [text("it waits"), text("nothing is left"), text("never")]
    client, cid, snap = finished(make_client, wait_run, mine, then)
    (merge,) = merges(snap)
    assert merge["branch"]["on_top"] == "" and "lines.txt" in merge["branch"]["dirty"]
    assert MAY not in result_of(model_of(client), "s")  # (told where a merge is refused)
    was, held, name = state(mine), (mine / "lines.txt").read_bytes(), merge["branch"]["name"]
    assert press(client, merge).status_code == 409  # (Merge waits, as before)
    done = press(client, merge, body=UNCOMMITTED)
    assert done.status_code == 200, done.text
    assert done.json()["status"] == "applied" and done.json()["commit"]["state"] == "put_in"
    assert lines(mine)[1] == "TWO-agent" and state(mine) == was
    assert name in branches(mine) and worktrees(mine) == 1
    snap = settled(client, cid, LONG)
    assert [one["woken"] for one in snap["runs"]] == [False, True]
    assert changes(snap) == ["merged"]
    assert any("In the project: lines.txt" in str(m["content"]) for m in snap["messages"])
    # (not offered again as waiting, and undone once)
    assert press(client, merge, body=UNCOMMITTED).status_code == 409
    back = press(client, merge, "undo")
    assert back.status_code == 200, back.text
    assert (mine / "lines.txt").read_bytes() == held and state(mine) == was
    again = back.json()
    assert again["status"] == "kept" and again["taken"]["waits"] is True
    assert again["commit"] is None and again["branch"]["on_top"] == ""
    assert again["branch"]["taken_out"] == "you took it back out (Undo)"
    assert changes(snap_of(client, cid)) == ["in_copy"]
    assert press(client, merge, "undo").status_code == 409
    # ...and it can go in again, and be discarded after another Undo
    assert press(client, merge, body=UNCOMMITTED).status_code == 200
    assert press(client, merge, "undo").status_code == 200
    assert press(client, merge, "reject").status_code == 200
    # (...which the Orchestrator was told of once: no Undo, nor what follows it, starts it again)
    snap = settled(client, cid, LONG)
    assert [one["status"] for one in snap["runs"]] == ["completed"] * 2
    assert not [one for one in snap["messages"] if one["content"].startswith("You threw")]
    assert name not in branches(mine) and (mine / "lines.txt").read_bytes() == held


def test_the_put_in_and_its_undo_outlive_a_restart(make_client, wait_run, mine):
    client, cid, snap = finished(make_client, wait_run, mine, [text("it waits")])
    (merge,) = merges(snap)
    held = (mine / "lines.txt").read_bytes()
    assert press(client, merge, body=UNCOMMITTED).status_code == 200
    client.__exit__(None, None, None)
    client, _model = make_client([text("x")])
    client.headers["Origin"] = ORIGIN
    (card,) = merges(snap_of(client, cid))
    assert (card["status"], card["commit"]["state"]) == ("applied", "put_in")
    assert lines(mine)[1] == "TWO-agent"
    assert press(client, merge, "undo").status_code == 200
    assert (mine / "lines.txt").read_bytes() == held
    client.__exit__(None, None, None)
    client, _model = make_client([text("x")])
    client.headers["Origin"] = ORIGIN
    (card,) = merges(snap_of(client, cid))
    assert card["status"] == "kept" and card["taken"]["waits"] and card["branch"]["on_top"] == ""
    assert press(client, merge, body=UNCOMMITTED).status_code == 200
    assert lines(mine)[1] == "TWO-agent"


def test_a_put_in_cut_off_before_its_card_said_so_is_taken_back_at_the_next_start(
    make_client, wait_run, mine, monkeypatch
):
    """KOLONİ died between the files and the card: the user's own file must not be lost."""
    client, cid, snap = finished(make_client, wait_run, mine, [text("it waits")])
    (merge,) = merges(snap)
    held, put = (mine / "lines.txt").read_bytes(), app_git.put_on_top

    def dies(*args):
        put(*args)
        raise RuntimeError("cut off")

    with monkeypatch.context() as patch, pytest.raises(RuntimeError, match="cut off"):
        patch.setattr(app_git, "put_on_top", dies)
        press(client, merge, body=UNCOMMITTED)
    assert lines(mine)[1] == "TWO-agent"  # (in the folder, and no card says it)
    client.__exit__(None, None, None)
    client, _model = make_client([text("x")])
    client.headers["Origin"] = ORIGIN
    assert (mine / "lines.txt").read_bytes() == held
    assert merges(snap_of(client, cid))[0]["status"] == "kept"
    assert press(client, merge, body=UNCOMMITTED).status_code == 200
    assert press(client, merge, "undo").status_code == 200
    assert (mine / "lines.txt").read_bytes() == held


def restarted(make_client, client):
    client.__exit__(None, None, None)
    client, _model = make_client([text("x")])
    client.headers["Origin"] = ORIGIN
    return client


def test_a_file_saved_after_a_put_in_was_cut_off_is_told_on_the_card(
    make_client, wait_run, mine, monkeypatch
):
    client, cid, snap = finished(make_client, wait_run, mine, [text("it waits")])
    (merge,) = merges(snap)
    held, put = (mine / "lines.txt").read_bytes(), app_git.put_on_top

    def dies(*args):
        put(*args)
        raise RuntimeError("cut off")

    with monkeypatch.context() as patch, pytest.raises(RuntimeError, match="cut off"):
        patch.setattr(app_git, "put_on_top", dies)
        press(client, merge, body=UNCOMMITTED)
    meanwhile(mine, "TWO-agent", "TWO-agent and the user")
    client = restarted(make_client, client)
    (card,) = merges(snap_of(client, cid))
    said = card["branch"]["note"]
    assert "broke off half way: lines.txt changed since" in said
    kept = client.app.state.runner.settings.runtime_root / "put-in" / merge["id"]
    assert said.endswith(f"is in {kept}") and (kept / "0-lines.txt").read_bytes() == held
    refused = press(client, merge, body=UNCOMMITTED)
    assert refused.status_code == 409 and "broke off half way" in refused.text
    assert lines(mine)[1] == "TWO-agent and the user"
    (card,) = merges(snap_of(client, cid))
    assert "broke off half way" in card["branch"]["on_top"]  # (no button, and the true reason)


@pytest.mark.parametrize("closed", [False, True])
def test_a_put_in_cut_off_as_its_card_was_closed_has_a_way_back(
    make_client, wait_run, mine, monkeypatch, closed
):
    client, cid, snap = finished(make_client, wait_run, mine, [text("it waits")])
    (merge,) = merges(snap)
    held, runner = (mine / "lines.txt").read_bytes(), type(client.app.state.runner)
    closes = runner._kept_closed

    def dies(*args):
        if closed:  # (its records are closed, in one commit with what Undo has to know)
            closes(*args)
        raise RuntimeError("cut off")

    with monkeypatch.context() as patch, pytest.raises(RuntimeError, match="cut off"):
        patch.setattr(runner, "_kept_closed", dies)
        press(client, merge, body=UNCOMMITTED)
    client = restarted(make_client, client)
    if closed:  # (Undo is there)
        assert press(client, merge, "undo").status_code == 200
    snap = snap_of(client, cid)
    (card,) = merges(snap)
    assert card["status"] == "kept" and card["commit"] is None
    assert [one["status"] for one in snap["file_changes"]] == ["in_copy"]
    assert (mine / "lines.txt").read_bytes() == held
    assert press(client, merge, body=UNCOMMITTED).status_code == 200


def test_what_an_undo_left_behind_never_takes_a_merge_back(
    make_client, wait_run, mine, monkeypatch
):
    """The kept folder would not go; the user commits theirs and merges; KOLONİ starts again."""
    client, cid, snap = finished(make_client, wait_run, mine, [text("it waits")])
    (merge,) = merges(snap)
    assert press(client, merge, body=UNCOMMITTED).status_code == 200
    with monkeypatch.context() as patch:
        patch.setattr(app_git, "drop", lambda _kept: None)
        assert press(client, merge, "undo").status_code == 200
    git(mine, "commit", "-qam", "mine")
    assert press(client, merge).status_code == 200
    client = restarted(make_client, client)
    assert lines(mine)[1] == "TWO-agent" and "lines" not in git(mine, "status", "--porcelain")
    assert merges(snap_of(client, cid))[0]["commit"]["state"] == "committed"


def test_what_an_undo_left_behind_never_takes_the_users_commit_back(
    make_client, wait_run, mine, monkeypatch
):
    """As above, the card still waiting: the user writes the agent's lines and commits them."""
    client, cid, snap = finished(make_client, wait_run, mine, [text("it waits")])
    (merge,) = merges(snap)
    assert press(client, merge, body=UNCOMMITTED).status_code == 200
    agents = (mine / "lines.txt").read_bytes()
    with monkeypatch.context() as patch:
        patch.setattr(app_git, "drop", lambda _kept: None)
        assert press(client, merge, "undo").status_code == 200
    (mine / "lines.txt").write_bytes(agents)
    git(mine, "commit", "-qam", "mine")
    client = restarted(make_client, client)
    assert (mine / "lines.txt").read_bytes() == agents
    (card,) = merges(snap_of(client, cid))
    assert card["status"] == "kept" and "broke off" not in str(card["branch"])


@pytest.mark.parametrize("edited", [False, True])
def test_an_undo_cut_off_before_its_card_said_so_is_undone_again(
    make_client, wait_run, mine, monkeypatch, edited
):
    client, cid, snap = finished(make_client, wait_run, mine, [text("it waits")])
    (merge,) = merges(snap)
    held, runner = (mine / "lines.txt").read_bytes(), type(client.app.state.runner)
    assert press(client, merge, body=UNCOMMITTED).status_code == 200

    async def dies(*_args):
        raise RuntimeError("cut off")

    with monkeypatch.context() as patch, pytest.raises(RuntimeError, match="cut off"):
        patch.setattr(runner, "_seen_by_watchers", dies)
        press(client, merge, "undo")
    assert (mine / "lines.txt").read_bytes() == held
    if edited:
        held += b"the user went on\n"
        (mine / "lines.txt").write_bytes(held)
    client = restarted(make_client, client)
    assert press(client, merge, "undo").status_code == 200
    (card,) = merges(snap_of(client, cid))
    assert card["status"] == "kept" and card["commit"] is None
    assert (mine / "lines.txt").read_bytes() == held


def test_an_odd_record_neither_stops_a_start_nor_goes(
    make_client, wait_run, mine, monkeypatch, caplog
):
    client, cid, snap = finished(make_client, wait_run, mine, [text("it waits")])
    (merge,) = merges(snap)
    kept = client.app.state.runner.settings.runtime_root / "put-in" / merge["id"]
    kept.mkdir(parents=True)
    (kept / app_git.RECORD).write_text("[]", encoding="utf-8")
    client = restarted(make_client, client)
    assert "no longer kept" in merges(snap_of(client, cid))[0]["branch"]["note"]
    assert str(kept) in caplog.text

    def odd(*_args):
        raise KeyError("odd")

    monkeypatch.setattr(app_git, "half_back", odd)
    caplog.clear()
    client = restarted(make_client, client)
    assert merges(snap_of(client, cid))[0]["status"] == "kept"
    assert str(kept) in caplog.text and (kept / app_git.RECORD).exists()


def test_undo_ends_on_its_card_where_git_does_not_answer_then(
    make_client, wait_run, mine, monkeypatch
):
    client, _cid, snap = finished(make_client, wait_run, mine, [text("it waits")])
    (merge,) = merges(snap)
    held = (mine / "lines.txt").read_bytes()
    assert press(client, merge, body=UNCOMMITTED).status_code == 200

    def silent(*_args):
        raise app_git.Refused("git does not answer in this folder")

    with monkeypatch.context() as patch:
        patch.setattr(app_git, "held_by_head", silent)
        back = press(client, merge, "undo")
    assert back.status_code == 200 and (mine / "lines.txt").read_bytes() == held
    assert back.json()["status"] == "kept"
    assert back.json()["branch"]["note"] == "git does not answer in this folder"
    assert press(client, merge, body=UNCOMMITTED).status_code == 200


@pytest.mark.parametrize("path", [".husky/pre-commit", ".github/.gitattributes"])
def test_what_take_in_leaves_to_the_user_it_does_not_put_in_either(
    make_client, wait_run, mine, path
):
    spawn = step(call("spawn_agent", {"role": "Coder", "task": "two", "on_branch": "two"}, "s"))
    coder = [step(edit("two", "TWO-agent"), write(path, "X=1\n", "w")), text("done")]
    lead = [spawn, take(way="uncommitted", id="t"), text("it waits")]
    client, _pid, cid, run_id = start(make_client, mine, coder, lead=lead)
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert result_of(model_of(client), "t").startswith("WAITS: "), result_of(model_of(client), "t")
    assert lines(mine)[1] == "two" and not (mine / path).exists()
    assert [one["status"] for one in merges(snap)] == ["kept"]


def test_with_nothing_uncommitted_it_goes_in_the_same_way(make_client, wait_run, project_dir):
    spawn = step(call("spawn_agent", {"role": "Coder", "task": "two"}, "s"))
    lead = [spawn, take(way="uncommitted", id="t"), text("in")]
    client, _pid, cid, run_id = start(make_client, project_dir, CODER, lead=lead, repo=True)
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert result_of(model_of(client), "t").startswith("PUT IN, with no commit: lines.txt")
    assert lines(project_dir)[1] == "TWO-agent"
    assert merges(snap)[0]["commit"]["state"] == "put_in"


def test_a_card_looked_at_again_knows_of_a_commit_made_by_hand(
    make_client, wait_run, mine, monkeypatch
):
    """K60: "Your uncommitted changes are in the way" stood until Merge was pressed."""
    monkeypatch.setattr(on_top, "LOOK_EVERY", 0.0)
    client, cid, snap = finished(make_client, wait_run, mine, [text("ok")])
    (card,) = merges(snap)
    assert "lines.txt" in card["branch"]["dirty"] and card["branch"]["on_top"] is not None
    at = f"/api/merges/{card['id']}"
    assert client.post(f"{at}/look").status_code == 204  # (nothing changed: the card as it was)
    assert merges(snap_of(client, cid)) == [card]
    git(mine, "commit", "-q", "-am", "by hand")
    assert client.post(f"{at}/look").status_code == 204
    (now,) = merges(snap_of(client, cid))
    assert now["branch"]["dirty"] == [] and "on_top" not in now["branch"]
    assert "until you commit yours" not in (now["branch"]["note"] or "")
    assert now["files"] == card["files"] and now["status"] == "kept"
    done = client.post(f"{at}/approve", json={})
    assert done.status_code == 200, done.text
    # decided since, and no such card
    assert client.post(f"{at}/look").status_code == 204
    assert merges(snap_of(client, cid))[0]["status"] == "applied"
    assert client.post("/api/merges/none/look").status_code == 404


def test_a_card_is_looked_at_once_in_a_while_and_not_while_a_merge_runs(
    make_client, wait_run, mine, monkeypatch
):
    client, cid, snap = finished(make_client, wait_run, mine, [text("ok")])
    (card,) = merges(snap)
    runner, looks = client.app.state.runner, []
    kind, real = type(runner), type(runner)._branch_look

    async def counted(self, copy):
        looks.append(copy)
        return await real(self, copy)

    monkeypatch.setattr(kind, "_branch_look", counted)
    at = f"/api/merges/{card['id']}/look"
    with monkeypatch.context() as merging:
        merging.setattr(kind, "_way_in", lambda *_: SimpleNamespace(locked=lambda: True))
        assert client.post(at).status_code == 204 and not looks
    runner._card_looks.clear()
    monkeypatch.setattr(on_top, "LOOK_EVERY", scaled(2.0))
    assert client.post(at).status_code == 204 and len(looks) == 1
    git(mine, "commit", "-q", "-am", "by hand")
    # asked for again and again too soon: one look, by itself, as the time is over
    assert [client.post(at).status_code for _ in range(3)] == [204] * 3
    assert until(lambda: merges(snap_of(client, cid))[0]["branch"]["dirty"] == [])
    assert len(looks) == 2


def test_undo_refuses_where_a_file_is_not_as_it_was_put_in(make_client, wait_run, mine):
    client, cid, snap = finished(make_client, wait_run, mine, [text("it waits")])
    (merge,) = merges(snap)
    assert press(client, merge, body=UNCOMMITTED).status_code == 200
    meanwhile(mine, "TWO-agent", "TWO-agent and the user")
    refused = press(client, merge, "undo")
    assert refused.status_code == 409 and "lines.txt changed since it was put in" in refused.text
    assert lines(mine)[1] == "TWO-agent and the user"
    assert merges(snap_of(client, cid))[0]["status"] == "applied"


def test_undo_after_the_user_committed_it_says_their_commit_holds_it(make_client, wait_run, mine):
    client, _cid, snap = finished(make_client, wait_run, mine, [text("it waits")])
    (merge,) = merges(snap)
    assert press(client, merge, body=UNCOMMITTED).status_code == 200
    git(mine, "commit", "-qam", "all of it")
    back = press(client, merge, "undo")
    assert back.status_code == 200, back.text
    assert lines(mine)[1] == "two" and "TWO-agent" in git(mine, "show", "HEAD:lines.txt")
    assert "commits still hold its changes to lines.txt" in back.json()["branch"]["taken_out"]


def test_undo_with_its_branch_gone_loses_nothing(make_client, wait_run, mine):
    client, _cid, snap = finished(make_client, wait_run, mine, [text("it waits")])
    (merge,) = merges(snap)
    assert press(client, merge, body=UNCOMMITTED).status_code == 200
    git(mine, "branch", "-D", merge["branch"]["name"])
    refused = press(client, merge, "undo")
    assert refused.status_code == 409 and "is gone" in refused.text
    assert lines(mine)[1] == "TWO-agent"


def test_a_file_changed_since_puts_nothing_in_and_the_card_names_it(make_client, wait_run, mine):
    client, cid, snap = finished(make_client, wait_run, mine, [text("it waits")])
    (merge,) = merges(snap)
    meanwhile(mine, "one", "ONE-user")
    held = (mine / "lines.txt").read_bytes()
    refused = press(client, merge, body=UNCOMMITTED)
    assert (
        refused.status_code == 409 and "lines.txt changed in the project's folder" in refused.text
    )
    assert (mine / "lines.txt").read_bytes() == held
    (merge,) = merges(snap_of(client, cid))
    assert merge["status"] == "kept" and "lines.txt changed" in merge["branch"]["on_top"]
    assert merge["branch"]["note"] is None  # (said once)


def test_take_in_is_told_of_the_way_and_takes_it(make_client, wait_run, mine):
    client, cid, _snap = finished(make_client, wait_run, mine, [text("it waits")])
    model_of(client).by_agent["Lead"] += [
        take("merge", id="t1"),
        take("uncommitted", id="t2"),
        take("uncommitted", id="t3"),
        text("in"),
    ]
    was = state(mine)
    snap = wait_run(client, cid, said_later(client, cid, "take it in"), timeout=LONG)
    first = result_of(model_of(client), "t1")
    assert first.startswith("WAITS") and MAY in first and "commit them first" not in first
    assert result_of(model_of(client), "t2").startswith(TOP_IN.format(files="lines.txt"))
    # (the user's own change was in that file: said, never "as it was")
    replaced = REPLACED.format(files="lines.txt")
    assert replaced in result_of(model_of(client), "t2") and "beside" not in TOP_IN
    assert replaced in merges(snap)[0]["commit"]["notes"]
    assert result_of(model_of(client), "t3").startswith("ALREADY IN")
    assert lines(mine)[1] == "TWO-agent" and state(mine) == was
    (merge,) = merges(snap)
    assert merge["taken"]["by"] == "orchestrator" and merge["commit"]["state"] == "put_in"
    # The user's Undo, and the next turn's Orchestrator hears of it.
    assert press(client, merge, "undo").status_code == 200
    model_of(client).by_agent["Lead"] += [text("I see")]
    wait_run(client, cid, said_later(client, cid, "and now?"), timeout=LONG)
    assert "the user took it back out of the project" in str(model_of(client).calls[-1])


def test_take_in_hears_why_not_and_the_choices(make_client, wait_run, mine):
    client, cid, _snap = finished(make_client, wait_run, mine, [text("it waits")])
    meanwhile(mine, "one", "ONE-user")
    model_of(client).by_agent["Lead"] += [take("merge", id="t1"), take("uncommitted"), text("no")]
    wait_run(client, cid, said_later(client, cid, "take it in"), timeout=LONG)
    why = "lines.txt changed in the project's folder since the agent began"
    assert TOP_CANNOT.format(why=why) in result_of(model_of(client), "t1")
    assert result_of(model_of(client), "t").startswith(f"WAITS: {why}")


@pytest.mark.parametrize("users_own", [False, True])
@pytest.mark.parametrize("way", ["committed", "uncommitted"])
def test_the_other_waiting_card_learns_what_went_in_and_came_out(
    make_client, wait_run, project_dir, way, users_own
):
    """F999: with nothing uncommitted two cards wait clear; one put in is in the other's way at
    once, not only as its Merge is pressed - and taken back out no more. What the user changed
    themselves (`users_own`) still is."""
    (project_dir / "mine.txt").write_bytes(b"as it was\n")
    spawned = step(
        call("spawn_agent", {"role": "Coder", "task": "first", "on_branch": "one"}, "s1"),
        call("spawn_agent", {"role": "Coder", "task": "second", "on_branch": "two"}, "s2"),
    )
    client, _pid, cid, run_id = start(
        *(make_client, project_dir, [step(edit("two", "A")), text("ok")]),
        lead=[spawned, text("ok")],
        repo=True,
    )
    model_of(client).by_agent["Coder 2"] = [
        step(edit("two", "B", "e2"), edit("as it was", "the agent's", "e3", "mine.txt")),
        text("ok"),
    ]
    snap = wait_run(client, cid, run_id, timeout=LONG)
    names = {agent["id"]: agent["name"] for agent in snap["agents"]}
    by = {names[merge["agent_id"]]: merge for merge in merges(snap)}
    first, second = by["Coder"], by["Coder 2"]
    assert not first["branch"]["dirty"] and not second["branch"]["dirty"]
    in_the_way = "conflicts" if way == "committed" else "dirty"
    own = ["mine.txt"] if users_own else []
    if users_own:
        meanwhile(project_dir, "as it was", "the user's", "mine.txt")
        if way == "committed":
            git(project_dir, "commit", "-q", "-am", "the user's own")
    done = press(client, first, body=UNCOMMITTED if way == "uncommitted" else None)
    assert done.status_code == 200, done.text

    def other():
        return next(m for m in merges(snap_of(client, cid)) if m["id"] == second["id"])

    def stands(paths):
        return until(lambda: sorted(other()["branch"][in_the_way]) == paths)

    assert stands(["lines.txt", *own]), other()
    back = press(client, first, "undo")
    assert back.status_code == 200, back.text
    assert stands(own), other()
    assert other()["status"] == "kept"


def test_a_second_agents_work_on_the_same_file_is_refused_and_told_whose(
    make_client, wait_run, mine
):
    lead = [
        step(
            call("spawn_agent", {"role": "Coder", "task": "first"}, "s1"),
            call("spawn_agent", {"role": "Coder", "task": "second"}, "s2"),
        ),
        step(call("take_in", {"agent": "Coder", "way": "uncommitted"}, "t1")),
        step(call("take_in", {"agent": "Coder 2", "way": "uncommitted"}, "t2")),
        step(call("take_in", {"agent": "Coder 2", "way": "merge"}, "t3")),
        text("done"),
    ]
    client, _pid, cid, run_id = start(
        make_client, mine, [step(edit("two", "TWO-agent")), text("ok")], lead=lead
    )
    model_of(client).by_agent["Coder 2"] = [step(edit("two", "TWO-second", "e2")), text("ok")]
    snap = wait_run(client, cid, run_id, timeout=LONG)
    names = {agent["id"]: agent["name"] for agent in snap["agents"]}
    model = model_of(client)
    assert result_of(model, "t1").startswith("PUT IN")
    assert "lines.txt changed in the project's folder" in result_of(model, "t2")
    told = result_of(model, "t3")
    assert "Coder's work is in your folder, not committed" in told
    waits = [names[m["agent_id"]] for m in snap["merges"] if m["status"] == "kept"]
    assert waits == ["Coder 2"]


def test_the_next_agent_begins_from_the_folder_with_it_and_goes_in_too(make_client, wait_run, mine):
    client, cid, snap = finished(make_client, wait_run, mine, [text("it waits")])
    (first,) = merges(snap)
    assert press(client, first, body=UNCOMMITTED).status_code == 200
    model = model_of(client)
    model.by_agent["Lead"] += [
        step(call("spawn_agent", {"role": "Coder", "task": "more"}, "s9")),
        step(call("take_in", {"agent": "Coder", "way": "uncommitted"}, "t9")),
        text("done"),
    ]
    model.by_agent["Coder"] += [step(edit("TWO-agent", "TWO-both", "e9")), text("ok")]
    wait_run(client, cid, said_later(client, cid, "go on"), timeout=LONG)
    assert result_of(model, "t9").startswith("PUT IN") and lines(mine)[1] == "TWO-both"
    # The first's Undo would take the second's change with it: refused; the second's goes first.
    assert press(client, first, "undo").status_code == 409
    second = next(m for m in merges(snap_of(client, cid)) if m["id"] != first["id"])
    assert press(client, second, "undo").status_code == 200 and lines(mine)[1] == "TWO-agent"
    assert press(client, first, "undo").status_code == 200 and lines(mine)[1] == "two"


def test_its_agent_told_to_go_on_after_an_undo_has_its_branch_again(make_client, wait_run, mine):
    client, cid, snap = finished(make_client, wait_run, mine, [text("it waits")])
    (merge,) = merges(snap)
    assert press(client, merge, body=UNCOMMITTED).status_code == 200
    assert press(client, merge, "undo").status_code == 200
    model = model_of(client)
    model.by_agent["Lead"] += [
        step(call("message_agent", {"to": "Coder", "message": "go on"}, "m")),
        text("sent"),
        text("fine"),
    ]
    model.by_agent["Coder"] += [step(edit("TWO-agent", "TWO-more", "e5")), text("ok")]
    wait_run(client, cid, said_later(client, cid, "go on"), timeout=LONG)
    kept = [m for m in merges(snap_of(client, cid)) if m["status"] == "kept"]
    assert [m["branch"]["name"] for m in kept] == [merge["branch"]["name"]]
    assert "TWO-more" in git(mine, "show", f"{merge['branch']['name']}:lines.txt")


def test_a_question_to_its_agent_leaves_the_users_undo_said(make_client, wait_run, mine):
    client, cid, snap = finished(make_client, wait_run, mine, [text("it waits")])
    (merge,) = merges(snap)
    assert press(client, merge, body=UNCOMMITTED).status_code == 200
    assert press(client, merge, "undo").status_code == 200
    (was,) = merges(snap_of(client, cid))
    asks = step(call("message_agent", {"to": "Coder", "message": "why so?"}, "m"))
    for _ in range(2):  # (its worktree went as it was put in: a new one, then that one again)
        model_of(client).by_agent["Lead"] += [asks, text("asked")]
        model_of(client).by_agent["Coder"] += [text("because")]
        wait_run(client, cid, said_later(client, cid, "ask it why"), timeout=LONG)
        (now,) = merges(snap_of(client, cid))
        assert (now["id"], now["status"]) == (was["id"], "kept") and Path(now["kept_in"]).is_dir()
        assert waiting.TAKEN_OUT_FACT in result_of(model_of(client), "m")
    assert press(client, now, body=UNCOMMITTED).status_code == 200  # (it goes in as before)


def test_a_secret_on_the_branch_is_not_put_in(make_client, wait_run, mine, monkeypatch):
    """The branch's own commit is looked through - a merge's look finds nothing where it clashes."""
    client, _cid, snap = finished(make_client, wait_run, mine, [text("it waits")])
    (merge,) = merges(snap)
    seen = []
    monkeypatch.setattr(
        app_git, "holding", lambda _p, commit, paths, forms: seen.append(commit) or paths
    )
    refused = press(client, merge, body=UNCOMMITTED)
    assert refused.status_code == 409 and lines(mine)[1] == "two"
    assert set(seen) == {git(mine, "rev-parse", merge["branch"]["name"])}


def test_a_start_leaves_what_another_koloni_is_looking_at(tmp_path):
    """A second one started beside the first: its sweep runs before it finds the port taken."""
    now, old, gone = (tmp_path / "put-in" / name for name in ("top-now", "top-old", "card"))
    for folder in (now, old, gone):
        folder.mkdir(parents=True)
    os.utime(old, (0, 0))
    prune_commit_sides(tmp_path, SimpleNamespace(get=lambda *_: None))
    assert [one.name for one in (tmp_path / "put-in").iterdir()] == ["top-now"]


# --- whose it is then (30 December 2026, live twice in one job): the chat's own ------------------


def git_step(id, **args):
    return step(call("git", args, id))


def commits_said(client, cid, folder, head):
    """KOLONİ's line under an answer that began at `head`, by what is recorded."""
    factory = client.app.state.runner._factory
    began = (now(), {"lines.txt", "new.txt"})
    return waiting.commits_not_yours(factory, cid, folder, head, set(), began=began)


@pytest.mark.parametrize(("autocrlf", "ends"), [("false", "lf"), ("true", "lf"), ("true", "crlf")])
def test_what_was_put_in_is_the_chats_own_alone_and_with_its_edit_on_top(
    make_client, wait_run, project_dir, autocrlf, ends
):
    # (live: "the commit 125134d also holds uncommitted changes" - of its own Coder's work, which
    # KOLONİ had put there)
    (project_dir / "lines.txt").write_bytes(LINES.encode())
    repository(project_dir)
    git(project_dir, "config", "core.autocrlf", autocrlf)
    head = git(project_dir, "rev-parse", "HEAD")

    async def begins(_on_delta):  # (its line ends as an editor, or git's checkout, left them)
        held = LINES if ends == "lf" else LINES.replace("\n", "\r\n")
        (project_dir / "lines.txt").write_bytes(held.encode())
        return step(call("spawn_agent", {"role": "Coder", "task": "two"}, "s"))

    lead = [
        begins,
        take("uncommitted", id="t"),
        step(edit("five", "FIVE-lead", "e5")),
        git_step("g1", action="stage", paths=["lines.txt", "new.txt"]),
        git_step("g2", action="commit", message="Two and five"),
        text("done"),
    ]
    coder = [step(edit("two", "TWO-agent"), write("new.txt", "new\n", "w")), text("ok")]
    client, _pid, cid, run_id = start(make_client, project_dir, coder, lead=lead)
    snap = wait_run(client, cid, run_id, timeout=3 * LONG)
    told = {one: result_of(model_of(client), one) for one in ("t", "g1", "g2")}
    assert told["t"].startswith("PUT IN"), told
    assert told["g1"] == "Staged 2: lines.txt, new.txt", told
    assert told["g2"].startswith("Committed ") and "\n" not in told["g2"], told
    assert "have no record" not in told["g2"] and "git reset" not in told["g2"], told
    assert commits_said(client, cid, project_dir, head) is None
    assert not [one["content"] for one in snap["messages"] if one["role"] == "koloni"]
    # (a line of the user's own after that is theirs)
    meanwhile(project_dir, "seven", "SEVEN-user")
    git(project_dir, "add", "lines.txt")
    factory = client.app.state.runner._factory
    assert waiting.not_yours(factory, cid, project_dir, ["lines.txt"]) == [("lines.txt", "theirs")]


@pytest.mark.parametrize("when", ["before", "after"])
def test_a_line_of_the_users_in_a_file_put_in_is_told_as_theirs(
    make_client, wait_run, project_dir, when
):
    held = LINES.replace("seven", "SEVEN-old") if when == "before" else LINES
    (project_dir / "lines.txt").write_bytes(held.encode())  # (`start` writes the user's over it)
    repository(project_dir)
    head = git(project_dir, "rev-parse", "HEAD")

    async def stages(_on_delta):
        if when == "after":
            meanwhile(project_dir, "seven", "SEVEN-user")
        return git_step("g1", action="stage", paths=["lines.txt"])

    lead = [
        step(call("spawn_agent", {"role": "Coder", "task": "two"}, "s")),
        take("uncommitted", id="t"),
        stages,
        git_step("g2", action="unstage", paths=["lines.txt"]),
        git_step("g3", action="stage", paths=["lines.txt"], own=True),
        git_step("g4", action="commit", message="Two"),
        text("done"),
    ]
    coder = [step(edit("two", "TWO-agent")), text("ok")]
    client, _pid, cid, run_id = start(make_client, project_dir, coder, lead=lead)
    wait_run(client, cid, run_id, timeout=3 * LONG)
    told = {one: result_of(model_of(client), one) for one in ("t", "g1", "g3", "g4")}
    assert told["t"].startswith("PUT IN"), told
    mixed = STAGED_NOT_YOURS.format(files="lines.txt") + STAGED_OWN_FIRST.format(files="lines.txt")
    assert told["g1"] == "Staged 1: lines.txt" + mixed, told
    # (its own alone: the agent's line, not the user's)
    assert told["g3"].startswith("Staged your own changes in lines.txt"), told
    committed = git(project_dir, "show", "HEAD:lines.txt")
    assert "TWO-agent" in committed and ("SEVEN-old" if when == "before" else "seven") in committed
    # (all of it in a commit made otherwise: said)
    git(project_dir, "reset", "-q", "--soft", head)
    git(project_dir, "commit", "-qam", "All")
    assert "lines.txt" in (commits_said(client, cid, project_dir, head) or "")


@pytest.mark.parametrize("whose", ["users new file", "users line", "own"])
def test_a_file_renamed_with_the_users_uncommitted_work_in_it_is_not_the_chats(
    make_client, wait_run, project_dir, whose
):
    # (review: by its path alone the new name is a file the agent made, the user's whole text in it)
    old = "lines.txt" if whose == "users line" else "notes/draft.txt"
    held = LINES.replace("seven", "SEVEN-old") if whose == "users line" else LINES
    (project_dir / "lines.txt").write_bytes(held.encode())  # (`start` writes the user's over it)
    repository(project_dir)
    (project_dir / "notes").mkdir()
    if whose == "users new file":
        (project_dir / old).write_bytes(b"the user's draft\n")

    async def renames(_on_delta):
        listed = git(project_dir, "worktree", "list", "--porcelain").splitlines()
        tree = Path([one[9:] for one in listed if one.startswith("worktree ")][-1])
        (tree / "final.txt").write_bytes((tree / old).read_bytes() + b"agent\n")
        (tree / old).unlink()
        return text("ok")

    first = [step(write(old, "the chat's draft\n", "w"))] if whose == "own" else []
    lead = [
        *first,
        step(call("spawn_agent", {"role": "Coder", "task": "rename it"}, "s")),
        take("uncommitted", id="t"),
        git_step("g1", action="stage", paths=["final.txt"], own=True),
        git_step("g2", action="unstage", paths=["final.txt"]),
        git_step("g3", action="stage", paths=["final.txt"]),
        text("done"),
    ]
    client, _pid, cid, run_id = start(make_client, project_dir, [renames], lead=lead)
    wait_run(client, cid, run_id, timeout=3 * LONG)
    told = {one: result_of(model_of(client), one) for one in ("t", "g1", "g3")}
    assert told["t"].startswith("PUT IN") and not (project_dir / old).exists(), told
    if whose == "own":
        assert told["g1"] == told["g3"] == "Staged 1: final.txt", told
        return
    assert told["g1"] == THEIRS.format(path="final.txt"), told
    assert told["g3"] == "Staged 1: final.txt" + STAGED_NOT_YOURS.format(files="final.txt"), told


def test_whose_a_put_in_is_reads_its_texts_only_where_its_digests_do_not_say(
    make_client, wait_run, project_dir, monkeypatch
):
    (project_dir / "lines.txt").write_bytes(LINES.encode())
    repository(project_dir)
    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    (merge,) = merges(snap)
    assert press(client, merge, body=UNCOMMITTED).status_code == 200
    git(project_dir, "add", "lines.txt")
    factory, read = client.app.state.runner._factory, waiting._put_text
    asked = []
    monkeypatch.setattr(waiting, "_put_text", lambda *args: asked.append(args) or read(*args))
    assert waiting.not_yours(factory, cid, project_dir, ["lines.txt"]) == [] and not asked
    meanwhile(project_dir, "seven", "SEVEN-user")
    git(project_dir, "add", "lines.txt")
    mixed = [("lines.txt", "mixed")]
    assert waiting.not_yours(factory, cid, project_dir, ["lines.txt"]) == mixed and asked


def test_what_the_button_put_in_is_that_chats_alone_until_its_undo(
    make_client, wait_run, project_dir
):
    (project_dir / "lines.txt").write_bytes(LINES.encode())
    repository(project_dir)
    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    (merge,) = merges(snap)
    factory = client.app.state.runner._factory
    other = client.post(f"/api/projects/{_pid_of(client)}/conversations").json()["id"]
    assert waiting.own_writes(factory, cid) == {}
    assert press(client, merge, body=UNCOMMITTED).status_code == 200
    git(project_dir, "add", "lines.txt")
    assert waiting.not_yours(factory, cid, project_dir, ["lines.txt"]) == []
    theirs = [("lines.txt", "theirs")]
    assert waiting.not_yours(factory, other, project_dir, ["lines.txt"]) == theirs
    git(project_dir, "reset", "-q")
    assert press(client, merge, "undo").status_code == 200
    assert waiting.own_writes(factory, cid) == {}
    assert waiting.own_texts(factory, cid, "lines.txt") == []


def _pid_of(client):
    (project,) = client.get("/api/projects").json()
    return project["id"]
