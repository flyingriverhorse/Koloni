"""Working copies' acceptance set (slice 19b): each sub-agent works in a copy of its own.

Written before the code. The user's rule: agents that work in different places get a working
copy each. A sub-agent's changes are made in its copy, where its commands run too; the
project gets them when its work is over - asked for once per agent where the user is asked,
never over what changed in the project meanwhile, and not at all after Stop. File claims
(slice 19a) go on holding across the copies.

K3a (15 Dec 2026), as the app runs: an agent the Orchestrator opens works on a branch of a git
project, in a worktree - its place - and its work waits on one card until a take_in or the user's
Merge takes it in; nothing goes in by itself. The helpers below (`one`, `run`, `files`, `seen`,
`copies_left`, `looping`) are other modules' too: as they were.
"""

import pytest

pytest.importorskip("app.workspace.copies")  # written before the code: skipped until it exists

from app.config import load_settings  # noqa: E402
from app.workspace import copies  # noqa: E402
from tests.conftest import Gate  # noqa: E402
from tests.test_chat_flow import text  # noqa: E402
from tests.test_claim_scenarios import agent, calls, git_project, setup, two, write  # noqa: E402
from tests.test_parallel import until  # noqa: E402
from tests.test_spawn import call, step  # noqa: E402

# (At Full auto its python runs through the shell unasked: the one running these tests.)
pytestmark = pytest.mark.usefixtures("this_python_first")


ORIGIN = "http://127.0.0.1:8790"
LONG = 20.0  # (a worktree made and its commit: git's own time, as `start(repo=True)` waits)


def run(command, id="c"):
    return call("run_command", {"command": command}, id)


def exists(path):
    return run(f"python -c \"import os;print('THERE' if os.path.exists('{path}') else 'ABSENT')\"")


def files(merge):
    return {f["path"]: f["state"] for f in merge["files"]}


def seen(merge):
    """What the card shows of each file it asks about: Apply sends it back."""
    return {
        f["path"]: f["shown"]
        for f in merge["files"]
        if f["state"] in ("ready", "merged", "conflict")
    }


def one(make_client, project_dir, coder, lead=None, **conversation):
    """A lead that opens one Coder."""
    return setup(
        make_client,
        project_dir,
        {
            "Lead": lead
            or [step(call("spawn_agent", {"role": "Coder", "task": "do it"}, "s")), text("done")],
            "Coder": coder,
        },
        **conversation,
    )


def statuses(snap):
    return sorted(m["status"] for m in snap["merges"])


def kept_cards(client, cid, count=1):
    """The chat once `count` cards wait as kept (a branch's, for a take_in or the user's Merge)."""
    return until(client, cid, lambda s: statuses(s) == ["kept"] * count, timeout=LONG)


def worktrees(project_dir):
    """The worktrees KOLONİ holds for the project's branches (`.koloni/worktrees/<key>/<name>`)."""
    return [one for one in project_dir.glob(".koloni/worktrees/*/*") if one.is_dir()]


def began(snap, tool):
    """Whether the Coder has called `tool` (its worktree is made before it starts)."""
    return any(a["name"] == "Coder" for a in snap["agents"]) and bool(calls(snap, "Coder", tool))


def test_where_the_user_is_asked_there_is_one_card_for_an_agent(
    make_client, wait_run, project_dir, monkeypatch
):
    git_project(project_dir, monkeypatch)
    client, model, cid, run_id = one(
        make_client,
        project_dir,
        [
            step(write("AGENTS.md", "A")),
            step(write("CLAUDE.md", "B", "w2")),
            text("A done"),
        ],
        permission_mode="full_auto",
    )
    (card,) = kept_cards(client, cid)["merges"]
    assert files(card) == {"AGENTS.md": "ready", "CLAUDE.md": "ready"}
    snap = wait_run(client, cid, run_id)
    # nothing was asked change by change, and nothing is in the project yet
    assert not [f for f in snap["file_changes"] if f["status"] == "proposed"]
    assert not (project_dir / "AGENTS.md").exists()
    assert client.post(f"/api/merges/{card['id']}/approve").status_code == 200
    snap = client.get(f"/api/conversations/{cid}").json()
    assert snap["runs"][0]["status"] == "completed"
    assert (project_dir / "AGENTS.md").read_text(encoding="utf-8") == "A"
    assert (project_dir / "CLAUDE.md").read_text(encoding="utf-8") == "B"
    assert snap["merges"][0]["status"] == "applied" and snap["claims"] == []


def test_a_card_that_is_turned_down_leaves_the_project_as_it_was(
    make_client, wait_run, project_dir, monkeypatch
):
    git_project(project_dir, monkeypatch)
    client, model, cid, run_id = one(
        make_client,
        project_dir,
        [
            step(write("GEMINI.md", "Y", "e")),
            step(write("AGENTS.md", "A")),
            text("A done"),
        ],
        permission_mode="full_auto",
    )
    (card,) = kept_cards(client, cid)["merges"]
    assert client.post(f"/api/merges/{card['id']}/reject").status_code == 200
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed"
    assert not (project_dir / "GEMINI.md").exists()
    assert not (project_dir / "AGENTS.md").exists()
    assert snap["merges"][0]["status"] == "rejected" and snap["claims"] == []
    # the lead is told: it does not go on as if the change were there
    assert "is not in the project" in calls(snap, "Lead", "spawn_agent")[0][1]


def copies_left(settings_env):
    # (K-koloni-alan: wherever they were made - a project with no git has them in its .koloni/)
    held = copies.folders(load_settings(settings_env).runtime_root)
    return [one for place in held if place.is_dir() for one in place.iterdir()]


@pytest.mark.parametrize("how", ["stop", "stop_everything"])
@pytest.mark.parametrize("mode", ["full_auto"])
def test_stop_keeps_an_unfinished_agents_work_for_the_user_and_nothing_in_the_project(
    make_client, wait_run, project_dir, monkeypatch, mode, how
):
    """6 Nov (the user's word): Stop, or Stop everything, mid-work keeps a sub-agent's half
    work on its branch behind a kept card, at every level - the project gets it only at the
    user's Take in."""
    git_project(project_dir, monkeypatch)
    first = Gate()
    client, model, cid, run_id = one(
        make_client,
        project_dir,
        [
            step(write("a.txt", "A")),
            first.step(text("A done")),
        ],
        permission_mode=mode,
    )
    until(client, cid, lambda s: began(s, "write_file"), timeout=LONG)
    first.wait_partial()
    if how == "stop":
        assert client.post(f"/api/runs/{run_id}/cancel").status_code in (200, 202)
    else:
        assert client.post("/api/hold").json()["held"] is True
    snap = wait_run(client, cid, run_id)
    first.release()
    assert snap["runs"][0]["status"] in ("cancelled", "interrupted")
    assert not (project_dir / "a.txt").exists()
    assert snap["claims"] == []
    (kept,) = kept_cards(client, cid)["merges"]
    assert files(kept) == {"a.txt": "ready"} and len(worktrees(project_dir)) == 1
    assert client.post(f"/api/merges/{kept['id']}/approve").status_code == 200
    assert (project_dir / "a.txt").read_text(encoding="utf-8") == "A"
    assert worktrees(project_dir) == []


def test_stop_drops_the_copy_of_an_agent_that_changed_nothing(
    make_client, wait_run, project_dir, monkeypatch
):
    git_project(project_dir, monkeypatch)
    first = Gate()
    client, model, cid, run_id = one(
        make_client,
        project_dir,
        [
            step(call("list_dir", {}, "l")),
            first.step(text("A done")),
        ],
    )
    until(client, cid, lambda s: began(s, "list_dir"), timeout=LONG)
    first.wait_partial()
    assert agent(client.get(f"/api/conversations/{cid}").json(), "Coder")["copy"]["state"] == "own"
    assert client.post(f"/api/runs/{run_id}/cancel").status_code in (200, 202)
    snap = wait_run(client, cid, run_id)
    first.release()
    assert snap["runs"][0]["status"] == "cancelled"
    assert snap["merges"] == [] and worktrees(project_dir) == []


@pytest.mark.parametrize("how", ["stop", "stop_everything"])
def test_stop_while_a_finished_agents_card_waits_keeps_its_work_for_the_user(
    make_client, wait_run, project_dir, monkeypatch, how
):
    """6 Nov: Stop must not lose work - a finished agent's card that waits stays a kept card, the
    project untouched until the user takes it in."""
    git_project(project_dir, monkeypatch)
    held = Gate()
    client, model, cid, run_id = one(
        make_client,
        project_dir,
        [
            step(write("AGENTS.md", "A")),
            text("A done"),
        ],
        lead=[
            step(call("spawn_agent", {"role": "Coder", "task": "do it"}, "s")),
            held.step(text("done")),
        ],
        permission_mode="full_auto",
    )
    (card,) = kept_cards(client, cid)["merges"]
    held.wait_partial()  # (the turn is still on as its card waits)
    if how == "stop":
        assert client.post(f"/api/runs/{run_id}/cancel").status_code in (200, 202)
    else:
        assert client.post("/api/hold").json()["held"] is True
    snap = wait_run(client, cid, run_id)
    held.release()
    assert snap["runs"][0]["status"] in ("cancelled", "interrupted")
    (kept,) = snap["merges"]
    assert kept["id"] == card["id"] and kept["status"] == "kept"
    assert files(kept) == {"AGENTS.md": "ready"} and snap["claims"] == []
    assert not (project_dir / "AGENTS.md").exists() and len(worktrees(project_dir)) == 1
    assert client.post(f"/api/merges/{kept['id']}/approve").status_code == 200
    assert (project_dir / "AGENTS.md").read_text(encoding="utf-8") == "A"
    assert worktrees(project_dir) == []


def test_kept_copies_are_listed_in_your_data_with_what_they_take_and_go_only_on_discard(
    make_client, wait_run, project_dir, monkeypatch
):
    """Kept copies have no cap - a trigger over its budget keeps one a firing - and KOLONİ deletes
    none unasked: Settings › Your data lists them, what they take, and each one's
    Discard."""
    git_project(project_dir, monkeypatch)
    first = Gate()
    client, model, cid, run_id = one(
        make_client,
        project_dir,
        [step(write("a.txt", "A" * 300_000)), first.step(text("A done"))],
    )
    until(client, cid, lambda s: began(s, "write_file"), timeout=LONG)
    first.wait_partial()
    assert client.post(f"/api/runs/{run_id}/cancel").status_code == 202
    wait_run(client, cid, run_id)
    first.release()
    snap = kept_cards(client, cid)
    (kept,) = snap["merges"]
    said = client.get("/api/storage").json()
    title, coder = snap["conversation"]["title"], agent(snap, "Coder")
    (listed,) = said["kept"]
    assert listed | {"kept_at": None} == {
        "merge_id": kept["id"],
        "conversation_id": cid,
        "title": title,
        "agent": coder["name"] or "Coder",
        "kept_at": None,
    }
    assert listed["kept_at"]  # (two of one chat told apart: by the agent, and when)
    assert said["kept_mb"] >= 0.3 and said["kept_mb"] <= said["copies_mb"]
    assert client.post(f"/api/merges/{kept['id']}/reject").status_code == 200
    said = client.get("/api/storage").json()
    assert (said["kept"], said["kept_mb"], worktrees(project_dir)) == ([], 0.0, [])


def looping(tag):
    """The agent stops unfinished, with what it had changed: its model fails at its next step.
    (Until 0.2.0 the step limit ended it here - 25 steps; no step is counted since.)"""
    return [RuntimeError(f"the model went away ({tag})")]


@pytest.mark.parametrize("mode", ["full_auto"])
def test_agents_that_stop_unfinished_keep_their_work_and_do_not_hold_up_the_lead(
    make_client, wait_run, project_dir, monkeypatch, mode
):
    """B-322 (live): two Coders stopped at the step limit with half-done work, and the Lead's
    calls waited on their Take in cards for 20 minutes. The Lead hears at once that each one
    stopped and which files wait for the user; the turn ends with nobody's word, and the work
    is neither lost nor in the project before the user takes it in."""
    git_project(project_dir, monkeypatch)
    client, model, cid, run_id = setup(
        make_client,
        project_dir,
        {
            "Lead": [two(), text("done")],
            "Coder": [step(write("a.txt", "A")), *looping("a"), text("never said")],
            "Coder 2": [step(write("b.txt", "B")), *looping("b"), text("never said")],
        },
        permission_mode=mode,
    )
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed"
    told = {
        result.split(" failed: ")[0]: result
        for _status, result in calls(snap, "Lead", "spawn_agent")
    }
    for name in ("Coder", "Coder 2"):
        assert "is not in the project" in told.get(name, ""), told
    kept = {m["files"][0]["path"]: m for m in kept_cards(client, cid, 2)["merges"]}
    assert sorted(kept) == ["a.txt", "b.txt"]
    assert all(m["status"] == "kept" and m["kept_in"] for m in kept.values())
    assert not (project_dir / "a.txt").exists() and not (project_dir / "b.txt").exists()
    # the user's Take in, after the turn
    assert client.post(f"/api/merges/{kept['a.txt']['id']}/approve").status_code == 200
    assert (project_dir / "a.txt").read_text(encoding="utf-8") == "A"


GO_ON = [
    step(call("spawn_agent", {"role": "Coder", "task": "A"}, "s")),
    step(call("message_agent", {"to": "Coder", "message": "go on"}, "m")),
    text("done"),
]


def a_txt(snap):
    return [f["status"] for f in snap["file_changes"] if f["path"] == "AGENTS.md"]


def test_an_agent_that_goes_on_after_it_stopped_gets_its_kept_copy_back(
    make_client, wait_run, project_dir, monkeypatch
):
    """B-322: told to go on, the Coder is in its own worktree again - it reads and changes what it
    wrote there - and the project gets its work once, through the one Merge."""
    git_project(project_dir, monkeypatch)
    client, model, cid, run_id = one(
        make_client,
        project_dir,
        [
            step(write("AGENTS.md", "A")),
            *looping("a"),
            step(call("read_file", {"path": "AGENTS.md"}, "r")),
            step(
                call("edit_file", {"path": "AGENTS.md", "old_string": "A", "new_string": "A2"}, "e")
            ),
            text("A2 done"),
        ],
        lead=GO_ON,
        permission_mode="full_auto",
    )
    snap = until(
        client,
        cid,
        lambda s: (
            statuses(s) == ["discarded", "kept"]
            and s["runs"][0]["status"] not in ("queued", "running", "waiting_approval")
        ),
        timeout=LONG,
    )
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert [status for status, _said in calls(snap, "Coder", "read_file")] == ["succeeded"]
    assert [status for status, _said in calls(snap, "Coder", "edit_file")] == ["succeeded"]
    # the kept card is withdrawn: one card holds all of it, and nothing is in the project yet
    assert not any(m["files"] for m in snap["merges"] if m["status"] == "discarded")
    assert not (project_dir / "AGENTS.md").exists()
    card = next(m for m in snap["merges"] if m["status"] == "kept")
    assert client.post(f"/api/merges/{card['id']}/approve").status_code == 200
    assert (project_dir / "AGENTS.md").read_text(encoding="utf-8") == "A2"
    snap = client.get(f"/api/conversations/{cid}").json()
    assert "kept" not in statuses(snap)  # nothing kept after
    # (both its changes - before it stopped and after - went in with the one merge)
    assert a_txt(snap) == ["merged", "merged"]


def test_stop_while_a_stopped_agent_goes_on_keeps_its_work_for_the_user(
    make_client, wait_run, project_dir, monkeypatch
):
    """B-322: its worktree given back, the card is withdrawn - a Stop then does not throw away
    what the card held: it is kept for the user again."""
    git_project(project_dir, monkeypatch)
    gate = Gate()
    client, model, cid, run_id = one(
        make_client,
        project_dir,
        [
            step(write("a.txt", "A")),
            *looping("a"),
            gate.step(text("never said")),
        ],
        lead=GO_ON,
    )
    # (its card is withdrawn as it goes on in its worktree: git's own time, then its step)
    until(client, cid, lambda s: "discarded" in statuses(s), timeout=LONG)
    gate.wait_partial()
    assert client.post(f"/api/runs/{run_id}/cancel").status_code in (200, 202)
    wait_run(client, cid, run_id)
    gate.release()
    snap = until(client, cid, lambda s: "kept" in statuses(s), timeout=LONG)
    (kept,) = [m for m in snap["merges"] if m["status"] == "kept"]
    assert files(kept) == {"a.txt": "ready"} and kept["kept_in"]
    assert client.post(f"/api/merges/{kept['id']}/approve").status_code == 200
    assert (project_dir / "a.txt").read_text(encoding="utf-8") == "A"


def gated_go_on(make_client, project_dir, coder):
    """A Coder that writes AGENTS.md and CLAUDE.md and stops; the Lead waits to tell it to go on."""
    gate = Gate()
    client, model, cid, run_id = one(
        make_client,
        project_dir,
        [
            step(write("AGENTS.md", "A"), write("CLAUDE.md", "B", "w1")),
            *looping("a"),
            *coder,
        ],
        lead=[GO_ON[0], gate.step(GO_ON[1]), GO_ON[2]],
        permission_mode="full_auto",
    )
    (kept,) = kept_cards(client, cid)["merges"]  # (git's own time, before the Lead's next step)
    gate.wait_partial()
    return client, cid, run_id, gate, kept


def test_after_the_user_discarded_its_kept_card_a_stopped_agent_can_go_on(
    make_client, wait_run, project_dir, monkeypatch
):
    """B-322: its card turned down, the Coder goes on in a new place - and may write the file
    again, which is not "as it last read it" any more."""
    git_project(project_dir, monkeypatch)
    client, cid, run_id, gate, kept = gated_go_on(
        make_client, project_dir, [step(write("AGENTS.md", "A2", "w2")), text("A2 done")]
    )
    assert client.post(f"/api/merges/{kept['id']}/reject").status_code == 200
    gate.release()
    snap = until(client, cid, lambda s: statuses(s) == ["kept", "rejected"], timeout=LONG)
    status, _said = calls(snap, "Coder", "write_file")[-1]
    assert status == "succeeded"
    card = next(m for m in snap["merges"] if m["status"] == "kept")
    assert files(card) == {
        "AGENTS.md": "ready"
    }  # (its earlier CLAUDE.md went with the card turned down)
    assert client.post(f"/api/merges/{card['id']}/approve").status_code == 200
    wait_run(client, cid, run_id)
    assert (project_dir / "AGENTS.md").read_text(encoding="utf-8") == "A2"
    assert not (project_dir / "CLAUDE.md").exists()


@pytest.mark.parametrize("mode", ["full_auto"])
def test_a_copy_holding_a_file_that_stands_over_later_turns_is_asked_about(
    make_client, wait_run, project_dir, monkeypatch, mode
):
    """`.claude/` waits on the card for the user, at every level: the Orchestrator's take_in does
    not take it in; the user's Merge does."""
    from tests.test_take_in_tool import result_of, take

    git_project(project_dir, monkeypatch)
    client, model, cid, run_id = one(
        make_client,
        project_dir,
        [
            step(write("notes.txt", "seen")),
            step(write(".claude/x", "{}", "w2")),
            text("A done"),
        ],
        lead=[
            step(call("spawn_agent", {"role": "Coder", "task": "do it"}, "s")),
            take(),
            text("done"),
        ],
        permission_mode=mode,
    )
    wait_run(client, cid, run_id, timeout=LONG)
    (card,) = kept_cards(client, cid)["merges"]
    # (take_in is refused, naming the file: it is taken only on the user's click)
    answer = result_of(model, "t")
    assert answer.startswith("WAITS: .claude/x: .claude: ") and "Nothing was done with it" in answer
    assert files(card) == {".claude/x": "ready", "notes.txt": "ready"}
    (asked,) = [f for f in card["files"] if f["path"] == ".claude/x"]
    assert "taken only on the user's word" in asked["note"]
    assert not (project_dir / ".claude").exists() and not (project_dir / "notes.txt").exists()
    assert client.post(f"/api/merges/{card['id']}/approve").status_code == 200
    assert (project_dir / ".claude" / "x").read_text(encoding="utf-8") == "{}"
    assert (project_dir / "notes.txt").read_text(encoding="utf-8") == "seen"


def test_a_linked_folder_is_the_projects_own_and_outlives_the_copy(
    make_client, wait_run, project_dir, monkeypatch
):
    git_project(project_dir, monkeypatch, ignore="node_modules/\n")
    (project_dir / "node_modules" / "pkg").mkdir(parents=True)
    (project_dir / "node_modules" / "pkg" / "index.js").write_text("x", encoding="utf-8")
    client, model, cid, run_id = one(
        make_client,
        project_dir,
        [
            step(write("a.txt", "A")),
            step(exists("node_modules/pkg/index.js")),
            step(write("node_modules/pkg/mine.js", "y", "w2")),
            text("A done"),
        ],
    )
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed"
    assert "THERE" in calls(snap, "Coder", "run_command")[0][1]
    # the agent's file tools do not write into what is shared with the project
    assert [status for status, _ in calls(snap, "Coder", "write_file")] == ["succeeded", "failed"]
    (card,) = kept_cards(client, cid)["merges"]
    assert client.post(f"/api/merges/{card['id']}/approve").status_code == 200
    # the worktree is gone; what the link pointed at is not
    assert worktrees(project_dir) == []
    assert (project_dir / "node_modules" / "pkg" / "index.js").read_text(encoding="utf-8") == "x"
    assert not (project_dir / "node_modules" / "pkg" / "mine.js").exists()
    assert (project_dir / "a.txt").read_text(encoding="utf-8") == "A"


def test_a_project_too_big_to_copy_is_worked_in_as_before(
    make_client, wait_run, project_dir, monkeypatch
):
    import app.workspace.copies

    git_project(project_dir, monkeypatch)
    monkeypatch.setattr(app.workspace.copies, "MAX_FILES", 0)
    first = Gate()
    client, model, cid, run_id = one(
        make_client,
        project_dir,
        [
            step(write("a.txt", "A")),
            first.step(text("A done")),
        ],
    )
    first.wait_partial()
    snap = until(client, cid, lambda s: agent(s, "Coder")["copy"] == {"state": "too_big"})
    assert (project_dir / "a.txt").read_text(encoding="utf-8") == "A"  # in the project at once
    first.release()
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed" and snap["merges"] == []


def test_a_venv_an_agent_made_in_its_copy_is_said_to_stay_out_and_a_linked_one_is_not(
    make_client, wait_run, project_dir, monkeypatch
):
    # B-383 (live): Take in left the Coder's .venv out, as it should, and nobody said so.
    git_project(project_dir, monkeypatch, ignore="node_modules/\n.venv/\n")
    (project_dir / "node_modules").mkdir()
    client, model, cid, run_id = one(
        make_client,
        project_dir,
        [
            step(write("a.txt", "A")),
            step(run("python -c \"import os;os.makedirs('.venv/Lib')\"")),
            text("A done"),
        ],
    )
    snap = wait_run(client, cid, run_id, timeout=LONG)
    ((status, said),) = calls(snap, "Lead", "spawn_agent")
    assert (
        status == "succeeded"
        and (
            "The .venv made in the copy stays out of the project: make it there with "
            "`python -m venv .venv`."
        )
        in said
    ), said
    assert "node_modules" not in said  # (the project's own, linked in)
    (card,) = kept_cards(client, cid)["merges"]
    assert client.post(f"/api/merges/{card['id']}/approve").status_code == 200
    assert (project_dir / "a.txt").exists() and not (project_dir / ".venv").exists()
    # (R184: the Lead did not pass it on - the user reads it in KOLONİ's own line, once.)
    assert [m["content"] for m in snap["messages"] if m["role"] == "koloni"] == [
        "The .venv made in the copy stays out of the project: make it there with "
        "`python -m venv .venv`."
    ]


def test_the_folders_left_in_a_copy_are_named_three_at_most(tmp_path):
    from app.workspace.copies import left_in

    for name in ("venv", "dist", "node_modules", "build", "__pycache__", "src"):
        (tmp_path / name).mkdir()
    assert left_in(tmp_path) == (
        "The build, dist, node_modules made in the copy stay out of the project: make them "
        "there with its build and `npm install`."
    )
    assert left_in(tmp_path / "nowhere") == ""


def test_a_build_folder_git_tracks_is_not_said_to_stay_out(tmp_path, monkeypatch):
    """Live, 30 Dec 2026: a site's new build went in, and its user read three times that it did not."""
    from app.workspace.copies import left_in

    tree = tmp_path / "tree"
    (tree / "dist").mkdir(parents=True)
    (tree / "dist" / "app.js").write_text("1")
    git_project(tree, monkeypatch)
    (tree / "build").mkdir()
    assert left_in(tree) == (
        "The build made in the copy stays out of the project: make it there with its build."
    )
