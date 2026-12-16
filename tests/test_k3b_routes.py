"""K3b-1 (`k-kopya-yok`): in a turn that takes work in, no agent's work is kept in a plain copy and
nothing goes into the project unasked. Every finished line waits on a branch card - or works in the
project where git holds no branch - and only take_in or the user's click takes it in. A candidate's
copy no pick took in (a loser, one that stopped, a winner where its lead works in the project) is
left on disk with no card, and a restart keeps it. Each test was red on `8ceabd0d` (the plan's
routes (a)-(g), `tasarim/plans/2026-12-16-k3b-plan.md` §1)."""

import os
from pathlib import Path

import pytest
from sqlalchemy import select

from app.agent import take_in_gates
from app.agent.candidates_pick import LEFT
from app.agent.take_in_texts import WAITS_FACTS
from app.db.models import Agent, Merge
from app.llm.model_client import ModelUnavailable
from app.teams.team import only_in_project
from app.workspace import copies
from tests.conftest import Gate, scaled
from tests.test_agy_agent import agy_app  # noqa: F401  (a fixture)
from tests.test_chat_flow import text
from tests.test_claim_scenarios import write
from tests.test_recipe_evolve_scenarios import LEAD_OF_WEB, scripts
from tests.test_recipe_evolve_scenarios import started as evolve_started
from tests.test_spawn import call, led_by, step
from tests.test_take_in_scenarios import LINES, ORIGIN, edit, git, needs_git, ready
from tests.test_take_in_tool import result_of, take
from tests.turn_helpers import until

LONG = 90.0  # (a branch's worktree takes 10-45 s on a loaded machine: measured 15 Dec)


@pytest.fixture(autouse=True)
def take_in_on(monkeypatch):
    """Production's order: every answer but a plan's takes work in (`tests/conftest.py`'s switch)."""
    monkeypatch.setattr(take_in_gates, "ON", True)


ARCHITECT = {"role": "Architect", "task": "design it, a Coder writes it", "background": False}


def turn(make_client, project_dir, script, **conversation):
    """A turn of the user's at Full auto (spawn approval never) on `script` (steps by agent name);
    the client, the conversation's id and the run's."""
    client, _model = make_client(script)
    client.headers["Origin"] = ORIGIN
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    said = {"permission_mode": "full_auto", "spawn_approval": "never", **conversation}
    assert client.patch(f"/api/conversations/{cid}", json=said).status_code == 200
    run = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}).json()["run"]
    return client, cid, run["id"]


def agent_named(client, name) -> Agent:
    with client.app.state.session_factory() as session:
        (one,) = session.scalars(select(Agent).where(Agent.name == name)).all()
        return one


def cards(client) -> list[Merge]:
    with client.app.state.session_factory() as session:
        return list(session.scalars(select(Merge)).all())


def branches(project_dir) -> str:
    return git(project_dir, "branch", "--list", "koloni/*")


def worktrees(project_dir) -> int:
    return len(git(project_dir, "worktree", "list").splitlines())


def reached(held: Gate, seconds: float = LONG) -> None:
    """A held step that comes after a worktree is made (git's work first: `test_take_in_tool`)."""
    until(held._partial_seen.is_set, "the held model step", scaled(seconds))


def said_anywhere(snap) -> str:
    return "\n".join(t["result"] or "" for t in snap["tool_calls"])


def koloni_lines(snap) -> list[str]:
    """KOLONİ's own lines in the chat - what the user reads there."""
    return [m["content"] for m in snap["messages"] if m["role"] == "koloni"]


# --- route (d): an agent that only reads opens a writer --------------------------------------------


@needs_git
def test_a_coder_an_architect_opens_works_on_the_architects_branch(
    make_client, wait_run, project_dir
):
    """[Q1] The Architect writes nothing: it gets no worktree at its spawn. Its Coder's first write
    makes the Architect's own branch, lazily; the Coder writes there, the work waits on the
    Architect's card, and take_in("Architect") merges it. Red on `8ceabd0d`: a PLAIN copy of the
    Architect's, its spawn result "in its copy", take_in's TAKEN file by file."""
    ready(project_dir)
    first = Gate()
    script = {
        "Lead": [step(call("spawn_agent", ARCHITECT, "a")), take("Architect"), text("led")],
        "Architect": [step(call("spawn_agent", {"role": "Coder", "task": "x"}, "c")), text("ok")],
        "Coder": [first.step(step(write("x.txt", "x\n", "w1"))), text("coded")],
    }
    client, cid, run_id = turn(make_client, project_dir, script)
    reached(first, 30)  # (no worktree before the Coder's first write)
    assert branches(project_dir) == "" and worktrees(project_dir) == 1
    assert (agent_named(client, "Architect").copy or {}).get("on_branch") is None
    first.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    architect = agent_named(client, "Architect")
    branch = (architect.copy or {}).get("on_branch") or ""
    assert branch.startswith("koloni/architect-"), architect.copy
    spawned = next(t for t in snap["tool_calls"] if t["provider_call_id"] == "a")
    assert WAITS_FACTS.split("{name}")[0] + "Architect #" in spawned["result"], spawned["result"]
    assert f"on {branch}" in spawned["result"], spawned["result"]
    model = client.app.state.runner.providers.override
    assert result_of(model, "t").startswith("MERGED "), result_of(model, "t")
    assert (project_dir / "x.txt").read_text() == "x\n"


@needs_git
def test_a_read_only_architect_with_no_writer_gets_no_worktree(make_client, wait_run, project_dir):
    """A lazy branch costs nothing to an agent that only reads (green on `8ceabd0d` too: a guard)."""
    ready(project_dir)
    script = {
        "Lead": [step(call("spawn_agent", ARCHITECT, "a")), text("led")],
        "Architect": [step(call("read_file", {"path": "lines.txt"}, "r")), text("it is fine")],
    }
    client, cid, run_id = turn(make_client, project_dir, script)
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert (agent_named(client, "Architect").copy or {}).get("state") is None
    assert branches(project_dir) == "" and worktrees(project_dir) == 1 and cards(client) == []


# --- route (e): a writer opened by an agent that works only in the project ------------------------


EXPLORER = ["read_file", "run_command", "spawn_agent"]


@needs_git
def test_a_coder_an_only_in_project_cli_opens_waits_on_a_card(
    agy_app,  # noqa: F811
    wait_run,
    project_dir,
):
    """Route (e): agy reading (`only_in_project` on a role with run_command) opens a Coder at Full
    auto. The Coder's finished work waits on its own branch's card; nothing is in the project till
    the Orchestrator's take_in. Red on `8ceabd0d`: x.txt was IN the project at the Coder's end - its
    plain copy went in by `_merge` with no take_in and no click."""
    ready(project_dir)
    held = Gate()
    client, provider, _default = agy_app(
        [
            {"koloni": "spawn_agent", "args": {"role": "Coder", "task": "write x.txt"}},
            {"say": "It is written."},
        ],
        default_steps={
            "Lead": [
                step(call("spawn_agent", {"role": "Explorer", "task": "x", "background": False})),
                held.step(take("Coder")),
                text("done"),
            ],
            "Coder": [step(write("x.txt", "x\n", "w1")), text("coded")],
        },
    )
    client.headers["Origin"] = ORIGIN
    role = {"name": "Explorer", "tools": EXPLORER, "provider_id": provider["id"]}
    assert client.post("/api/roles", json=role).status_code == 201
    assert only_in_project(agy_app.cli, EXPLORER)
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    said = {"permission_mode": "full_auto", "spawn_approval": "never"}
    assert client.patch(f"/api/conversations/{cid}", json=said).status_code == 200
    run_id = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}).json()[
        "run"
    ]["id"]
    reached(held)  # (the Explorer is over: its Coder's end came first)
    assert not (project_dir / "x.txt").exists()
    (card,) = cards(client)
    coder = agent_named(client, "Coder")
    assert card.agent_id == coder.id and (card.taken or {}).get("waits"), card.taken
    assert (card.branch or {}).get("name", "").startswith("koloni/coder-"), card.branch
    held.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert (project_dir / "x.txt").read_text() == "x\n"  # (take_in's merge)


# --- route (b): a named branch git refuses ----------------------------------------------------------


@needs_git
def test_a_named_branch_git_refuses_gets_a_new_branch_of_its_own(
    make_client, wait_run, project_dir, monkeypatch
):
    """Route (b). shortcut: the brief's setup (`koloni/two` checked out elsewhere) never refuses -
    `git.add_worktree` takes `koloni/two-2` (git/copies.py) - so git's refusal of the named branch is
    made here. Red on `8ceabd0d`: a PLAIN copy, the work on a plain card."""
    from app.agent import living_mixin
    from app.git import Refused

    real = copies.make_branch

    def refuses_two(project, runtime, name, short, *more, **kw):
        if short == "two":
            raise Refused("git worktree add failed: fatal: 'koloni/two' is already used")
        return real(project, runtime, name, short, *more, **kw)

    monkeypatch.setattr(copies, "make_branch", refuses_two)
    ready(project_dir)
    spawn = {"role": "Coder", "task": "two", "on_branch": "two", "background": False}
    script = {
        "Lead": [step(call("spawn_agent", spawn, "s")), text("done")],
        "Coder": [step(edit("two", "TWO-agent")), text("Done.")],
    }
    client, cid, run_id = turn(make_client, project_dir, script)
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    coder = agent_named(client, "Coder")
    assert (coder.copy or {}).get("on_branch", "").startswith("koloni/coder-"), coder.copy
    (card,) = cards(client)
    assert card.branch["name"] == coder.copy["on_branch"] and card.taken.get("waits")
    spawned = next(t for t in snap["tool_calls"] if t["provider_call_id"] == "s")
    told = living_mixin.NEW_BRANCH.format(new=coder.copy["on_branch"])
    assert told in spawned["result"] and "koloni/two" in spawned["result"], spawned["result"]
    assert "TWO-agent" not in (project_dir / "lines.txt").read_text()


# --- nothing to merge: the branch goes with no card, never by `_merge_branch` ----------------------


@needs_git
def test_a_branch_with_nothing_to_merge_goes_with_no_card_and_no_merge_branch(
    make_client, wait_run, project_dir, monkeypatch
):
    """Red on `8ceabd0d`: `_branch_ready` said None and `_into_project` went on to 0.1.13's
    `_merge_branch` to drop it."""
    from app.agent import AgentRunner

    async def never(self, *args, **kw):
        raise AssertionError("_merge_branch is 0.1.13's: no take-in turn reaches it")

    monkeypatch.setattr(AgentRunner, "_merge_branch", never)
    ready(project_dir)
    script = {
        "Lead": [step(call("spawn_agent", {"role": "Coder", "task": "x"}, "s")), text("done")],
        # (a change, then the same change taken back: its branch is made, and holds nothing)
        "Coder": [
            step(edit("two", "TWO-agent", "e1")),
            step(edit("TWO-agent", "two", "e2")),
            text("nothing to change after all"),
        ],
    }
    client, cid, run_id = turn(make_client, project_dir, script)
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    until(lambda: agent_named(client, "Coder").status == "completed", "the Coder's end", LONG)
    made = (agent_named(client, "Coder").copy or {}).get("on_branch") or ""
    assert made.startswith("koloni/coder-"), agent_named(client, "Coder").copy  # (it had one)
    until(lambda: branches(project_dir) == "", "its branch gone", scaled(30))
    assert cards(client) == [] and worktrees(project_dir) == 1
    assert (project_dir / "lines.txt").read_text() == LINES


# --- C19: a refused commit keeps a waiting branch card --------------------------------------------


@needs_git
def test_a_refused_commits_card_merges_what_is_committed_and_keeps_the_worktree(
    make_client, wait_run, project_dir, monkeypatch
):
    """C19: KOLONİ's commit is refused after a part of the work is committed - the card is a
    WAITING BRANCH card (red on `8ceabd0d`: a plain kept card, taken file by file). Its Merge takes
    what is committed; the file not committed stays in the worktree, which is not removed."""
    from app import git as kgit
    from app.agent import AgentRunner

    real = AgentRunner._commit_line

    async def refused_after(self, owner, copy, first):
        await real(self, owner, copy, first)
        (copy.root / "later.txt").write_text("not committed\n")
        raise kgit.Refused("a hook said no")

    monkeypatch.setattr(AgentRunner, "_commit_line", refused_after)
    ready(project_dir)
    script = {
        "Lead": [step(call("spawn_agent", {"role": "Coder", "task": "x"}, "s")), text("done")],
        "Coder": [step(edit("two", "TWO-agent")), text("Done.")],
    }
    client, cid, run_id = turn(make_client, project_dir, script)
    wait_run(client, cid, run_id, timeout=LONG)
    until(lambda: cards(client), "the Coder's card", scaled(LONG))
    (card,) = cards(client)
    assert (card.taken or {}).get("waits"), (card.taken, card.branch)
    assert card.branch["name"].startswith("koloni/coder-"), card.branch
    assert "a hook said no" in (card.branch.get("note") or ""), card.branch
    assert [one["path"] for one in card.files] == ["lines.txt"], card.files
    tree = Path(card.kept_in)
    merged = client.post(f"/api/merges/{card.id}/approve")
    assert merged.status_code == 200 and merged.json()["status"] == "applied", merged.text
    assert "TWO-agent" in (project_dir / "lines.txt").read_text()
    assert (tree / "later.txt").read_text() == "not committed\n"  # (kept: git did not commit it)
    assert not (project_dir / "later.txt").exists()


# --- candidates: left on disk, with no card -------------------------------------------------------


@needs_git
def test_a_stopped_candidate_is_left_on_disk_with_no_card(make_client, wait_run, project_dir):
    """[Q3] Route (g). Red on `8ceabd0d`: a PLAIN kept card whose Take in wrote the candidate's copy
    (seeded with its lead's work) into the project."""
    ready(project_dir)
    led = led_by(make_client, LEAD_OF_WEB)
    script = {
        **scripts("x", "ab\n"),
        "Coder": [step(write("a.py", "x")), ModelUnavailable("broke")],
    }
    client, _model = led(script)
    cid, run_id = evolve_started(client, project_dir, "full_auto")
    snap = wait_run(client, cid, run_id, timeout=LONG)
    stopped = agent_named(client, "Coder")
    assert stopped.status != "completed", stopped.status
    assert [one for one in cards(client) if one.agent_id == stopped.id] == []
    tree = Path(stopped.copy["tree"])
    assert (tree / "a.py").read_text() == "x"
    assert LEFT.format(name="Coder", path=tree).strip() in said_anywhere(snap), said_anywhere(snap)
    assert LEFT.format(name="Coder", path=tree).strip() in koloni_lines(snap)  # (the user's too)
    assert not (project_dir / "a.py").exists()


def test_a_candidates_winner_is_left_on_disk_where_the_lead_works_in_the_project(
    make_client, wait_run, project_dir
):
    """[Q2] Route (a), a folder with no git: the winner is not taken in by KOLONİ; it is left on
    disk as a loser is, and the Orchestrator is told where and why. Red on `8ceabd0d`: the
    winner's files were written into the project unasked (`_into_project` → `_merge`)."""
    led = led_by(make_client, LEAD_OF_WEB)
    client, _model = led(scripts("x\n", "a longer one\n"))
    cid, run_id = evolve_started(client, project_dir, "full_auto")
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert not (project_dir / "a.py").exists()
    from app.agent.candidates_pick import NO_GIT_TAKES_NONE  # (K3b-1's words)

    winner = agent_named(client, "Coder 2")
    tree = Path(winner.copy["tree"])
    assert (tree / "a.py").read_text() == "a longer one\n"
    said = said_anywhere(snap)
    assert LEFT.format(name="Coder 2", path=tree).strip() in said, said
    assert LEFT.format(name="Coder 2", path=tree).strip() in koloni_lines(snap)  # (the user's too)
    assert NO_GIT_TAKES_NONE in said, said
    assert cards(client) == []


def test_left_candidate_copies_stay_on_disk_after_a_restart_with_no_card(
    make_client, wait_run, project_dir
):
    """Step 9: a restart's sweep (`copies.clear`) keeps a left candidate's folder - it holds work
    that never reached the project - and makes no card of it. Red on `8ceabd0d`: the restart made
    a kept card of the loser's folder (`recover_copies`)."""
    led = led_by(make_client, LEAD_OF_WEB)
    client, _model = led(scripts("x\n", "a longer one\n"))
    cid, run_id = evolve_started(client, project_dir, "full_auto")
    wait_run(client, cid, run_id, timeout=LONG)
    loser = agent_named(client, "Coder")
    tree = Path(loser.copy["tree"])
    assert (tree / "a.py").read_text() == "x\n"
    client.__exit__(None, None, None)
    again, _model = make_client({})
    again.headers["Origin"] = ORIGIN
    assert (tree / "a.py").read_text() == "x\n" and os.path.isdir(tree)
    assert [one for one in cards(again) if one.agent_id == loser.id] == []
    assert again.get(f"/api/conversations/{cid}").json()["merges"] == []


@needs_git
def test_an_asked_about_first_command_makes_the_architects_branch_only_once_it_may_run(
    make_client, wait_run, project_dir
):
    """Moved from test_steering_cards_old_order (K3b-1) onto the Architect line's lazy branch: a
    first command that waits on its card makes nothing; refused, nothing either; let run, it makes
    the Architect's branch there, and the work waits on the Architect's card."""
    from tests.test_copy_runner import commands, python
    from tests.test_parallel import until as snap_until

    ready(project_dir)
    made = "open('notes.txt','w').write('m')"
    script = {
        "Lead": [step(call("spawn_agent", ARCHITECT, "a")), text("led")],
        "Architect": [step(call("spawn_agent", {"role": "Coder", "task": "x"}, "c")), text("ok")],
        "Coder": [step(python("print('no')", "c1")), step(python(made, "c2")), text("A done")],
    }
    client, cid, run_id = turn(make_client, project_dir, script, permission_mode="auto_edit")
    snap = snap_until(client, cid, lambda s: [st for _c, st in commands(s)] == ["proposed"], LONG)
    assert branches(project_dir) == "" and worktrees(project_dir) == 1  # (proposed: nothing made)
    assert client.post(f"/api/commands/{snap['commands'][0]['id']}/reject").status_code == 200
    snap = snap_until(
        client, cid, lambda s: [st for _c, st in commands(s)] == ["rejected", "proposed"], LONG
    )
    assert branches(project_dir) == "" and worktrees(project_dir) == 1  # (refused: nothing)
    approved = client.post(f"/api/commands/{snap['commands'][1]['id']}/approve", json={})
    assert approved.status_code == 200, approved.text
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    branch = (agent_named(client, "Architect").copy or {}).get("on_branch") or ""
    assert branch.startswith("koloni/architect-"), agent_named(client, "Architect").copy
    (card,) = cards(client)
    assert card.branch["name"] == branch and card.taken.get("waits"), (card.branch, card.taken)
    assert not (project_dir / "notes.txt").exists()


# --- the advisor's checks: the Architect with no git, F3b-4b, C18 moved, C19 named --------------


def test_an_architect_in_a_folder_with_no_git_its_coder_writes_in_the_project(
    make_client, wait_run, project_dir
):
    """No git: the Architect line's lazy branch is refused, so its Coder works in the project itself,
    as any agent there (the folder's own Revert on each write) - waited for, never stopped
    unfinished, nothing on a card."""
    (project_dir / "lines.txt").write_bytes(LINES.encode())
    script = {
        "Lead": [step(call("spawn_agent", {"role": "Architect", "task": "x"}, "a")), text("led")],
        "Architect": [step(call("spawn_agent", {"role": "Coder", "task": "x"}, "c")), text("ok")],
        "Coder": [step(write("x.txt", "x\n", "w1")), text("coded")],
    }
    client, cid, run_id = turn(make_client, project_dir, script)
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    until(lambda: agent_named(client, "Architect").status == "completed", "its end", LONG)
    coder = agent_named(client, "Coder")
    assert coder.status == "completed", (coder.status, coder.error)
    assert (project_dir / "x.txt").read_text() == "x\n" and cards(client) == []
    assert (agent_named(client, "Architect").copy or {}).get("state") == "no_branch"


@needs_git
def test_a_card_whose_worktree_and_branch_are_both_gone_closes_when_take_in_looks(
    make_client, wait_run, project_dir
):
    """F3b-4b: its worktree and its branch deleted by hand while the app runs - take_in of its name
    closes the card, saying why, and finds nothing to take; nothing else is deleted."""
    import shutil

    from app.agent.waiting import GONE_WHOLE
    from tests.test_take_in_branch import finished

    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    (merge,) = snap["merges"]
    git(project_dir, "worktree", "remove", "--force", "--force", merge["kept_in"])
    shutil.rmtree(os.path.dirname(merge["kept_in"]), ignore_errors=True)
    git(project_dir, "branch", "-D", "koloni/two")
    model = client.app.state.runner.providers.override
    model.by_agent["Lead"] += [take("Coder", id="tg"), text("ok")]
    again = client.post(f"/api/conversations/{cid}/messages", json={"content": "take it"})
    wait_run(client, cid, again.json()["run"]["id"], timeout=LONG)
    said = result_of(model, "tg")
    assert "names more than one piece" not in said and not said.startswith("MERGED"), said
    with client.app.state.session_factory() as session:
        card = session.get_one(Merge, merge["id"])
        assert card.status == "discarded" and card.kept_in is None, card.status
        assert {one["note"] for one in card.files} == {GONE_WHOLE.format(branch="koloni/two")}
    assert (project_dir / "lines.txt").read_text().splitlines()[1] == "two"


@needs_git
def test_a_gone_worktrees_card_whose_branch_moved_since_merges_nothing(
    make_client, wait_run, project_dir
):
    """C18: merged from its branch only at the tip its card shows - moved since, shown again (409),
    the project untouched."""
    import shutil

    from tests.test_take_in_branch import finished

    client, cid, snap = finished(make_client, wait_run, project_dir, [text("it waits")])
    (merge,) = snap["merges"]
    client.__exit__(None, None, None)
    git(project_dir, "worktree", "remove", "--force", "--force", merge["kept_in"])
    shutil.rmtree(os.path.dirname(merge["kept_in"]), ignore_errors=True)
    git(project_dir, "branch", "-f", "koloni/two", "main")  # (moved by hand)
    again, _model = make_client({})
    again.headers["Origin"] = ORIGIN
    (kept,) = again.get(f"/api/conversations/{cid}").json()["merges"]
    assert kept["status"] == "kept", kept
    before = git(project_dir, "rev-parse", "HEAD")
    refused = again.post(f"/api/merges/{merge['id']}/approve")
    assert refused.status_code == 409 and "moved since this card was shown" in refused.text, (
        refused.text
    )
    assert git(project_dir, "rev-parse", "HEAD") == before
    assert (project_dir / "lines.txt").read_text().splitlines()[1] == "two"


@needs_git
def test_a_refused_commits_card_names_a_secret_its_agent_committed_first(
    make_client, wait_run, project_dir, monkeypatch
):
    """C19: the agent's own commit holds `.env` (named as a secret); KOLONİ's commit is then
    refused - the card says the named file first, and take_in leaves it to the user."""
    from app import git as kgit
    from app.agent import AgentRunner

    real = AgentRunner._commit_line

    async def refused_after(self, owner, copy, first):
        (copy.root / ".env").write_text("TOKEN=made-up\n")
        git(copy.root, "add", "-f", ".env")
        git(copy.root, "commit", "-qm", "mine")
        await real(self, owner, copy, first)
        raise kgit.Refused("a hook said no")

    monkeypatch.setattr(AgentRunner, "_commit_line", refused_after)
    ready(project_dir)
    script = {
        "Lead": [step(call("spawn_agent", {"role": "Coder", "task": "x"}, "s")), text("done")],
        "Coder": [step(edit("two", "TWO-agent")), text("Done.")],
    }
    client, cid, run_id = turn(make_client, project_dir, script)
    wait_run(client, cid, run_id, timeout=LONG)
    until(lambda: cards(client), "the Coder's card", scaled(LONG))
    (card,) = cards(client)
    assert card.branch["named"] == [".env"] and ".env" in card.branch["note"], card.branch
    assert card.branch["note"].index(".env") < card.branch["note"].index("a hook said no")
    assert not (project_dir / ".env").exists()


@needs_git
def test_a_refused_commit_with_a_secret_given_this_turn_on_the_branch_drops_it(
    make_client, wait_run, project_dir, monkeypatch
):
    """C19 and a secret given this turn (Fable review): the agent's own commit holds the value, then
    KOLONİ's commit is refused - the branch is dropped whole, as `_branch_ready` drops it, and its
    opener told: no card a later click could merge once the value is gone from memory."""
    from app import git as kgit
    from app.agent import AgentRunner

    secret = "s3cr3t-given-c19"

    async def refused_after(self, owner, copy, first):
        self._secrets_given.setdefault(owner.run_id, {})["DEPLOY_KEY"] = secret
        (copy.root / "deploy.cfg").write_text(f"key={secret}\n")
        git(copy.root, "add", "deploy.cfg")
        git(copy.root, "commit", "-qm", "mine")
        raise kgit.Refused("a hook said no")

    monkeypatch.setattr(AgentRunner, "_commit_line", refused_after)
    ready(project_dir)
    script = {
        "Lead": [step(call("spawn_agent", {"role": "Coder", "task": "x"}, "s")), text("done")],
        "Coder": [step(edit("two", "TWO-agent")), text("Done.")],
    }
    client, cid, run_id = turn(make_client, project_dir, script)
    snap = wait_run(client, cid, run_id, timeout=LONG)
    until(lambda: branches(project_dir) == "", "its branch dropped", scaled(LONG))
    assert cards(client) == [] or all(one.status != "interrupted" for one in cards(client))
    spawned = next(t for t in snap["tool_calls"] if t["provider_call_id"] == "s")
    assert "its branch koloni/coder-" in spawned["result"] and "was deleted" in spawned["result"]
    assert secret not in git(project_dir, "log", "--all", "-p")
    assert not (project_dir / "deploy.cfg").exists()


@needs_git
def test_a_refused_commits_card_that_cannot_be_made_keeps_the_work_whole(
    make_client, wait_run, project_dir, monkeypatch
):
    """C19's card cannot be made - git's look fails after KOLONİ's commit was refused (Fable
    review): the work is kept whole on a kept card, its worktree and its uncommitted file still
    there after the turn's end, never deleted with the turn's copies."""
    from app import git as kgit
    from app.agent import AgentRunner

    async def refused(self, owner, copy, first):
        raise kgit.Refused("a hook said no")

    async def broken(self, copy):
        raise RuntimeError("git's look broke")

    monkeypatch.setattr(AgentRunner, "_commit_line", refused)
    monkeypatch.setattr(AgentRunner, "_branch_look", broken)
    ready(project_dir)
    script = {
        "Lead": [step(call("spawn_agent", {"role": "Coder", "task": "x"}, "s")), text("done")],
        "Coder": [step(edit("two", "TWO-agent")), text("Done.")],
    }
    client, cid, run_id = turn(make_client, project_dir, script)
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    until(lambda: cards(client), "its kept card", scaled(LONG))
    (card,) = cards(client)
    assert card.status == "interrupted" and card.kept_in, (card.status, card.kept_in)
    assert "TWO-agent" in Path(card.kept_in, "lines.txt").read_text()  # (kept, not deleted)
    assert "TWO-agent" not in (project_dir / "lines.txt").read_text()
