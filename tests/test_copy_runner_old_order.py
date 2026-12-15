"""Parked here unchanged (K3a piece 2), in 0.1.13's order - the suite's switch still off in this
module - while findings of the new order are open (on a branch: a git project, take_in on). Each
moves back into `tests/test_copy_runner.py` once decided.

1. One PermissionError listing the agent's worktree (`copies.Copy.changes`, "Access is denied")
   fails the Coder AND its Orchestrator's turn - both end "failed" - where a plain copy that could
   not be read was kept and put before the user (a card, the copy left whole). The first three.
2. A worktree folder that could not be deleted (`copies.remove` failing) keeps the agent that goes
   on after its branch was merged from a worktree of its new branch: "No git branch here (git
   worktree add failed): Coder works in the project itself" - a plain copy took a free name.
3. A worktree a Stop left (its command could not be killed, `copies.remove` failing) is still on
   disk after the next start, though no card holds it - a plain copy left so was cleared there.
4. Not a finding: KOLONİ's own take-in of a plain copy (`_merge`, whose `_record_merge` fault keeps
   the copy) still runs - a candidate's winner into a lead that works in the project, a named
   branch git refuses -, and an old card's Take in all does not reach `_record_merge`: pinned here
   until that path goes (the last test).
"""

from app.agent import AgentRunner
from app.config import load_settings
from app.main import create_app
from app.workspace import copies
from tests.conftest import Gate
from tests.fakes import ScriptedModel
from tests.keyed import TestClient
from tests.test_chat_flow import text
from tests.test_claim_scenarios import agent, calls, setup, write
from tests.test_copy_later_scenarios import again
from tests.test_copy_runner import (
    ORIGIN,
    edit,
    here,
    kept_folders,
    merges,
    python,
    run,
    unreadable,
    unreadable_once,
)
from tests.test_copy_scenarios import files, one
from tests.test_parallel import until
from tests.test_spawn import call, step


def test_a_copy_that_cannot_be_read_is_kept_and_put_before_the_user(
    make_client, wait_run, project_dir, monkeypatch
):
    unreadable_once(monkeypatch)
    client, model, cid, run_id = one(
        make_client, project_dir, [step(write("a.txt", "A")), text("A done")]
    )
    snap = until(client, cid, lambda s: merges(s) == ["pending"])  # full auto, and asked
    (card,) = snap["merges"]
    assert files(card) == {"a.txt": "ready"}
    assert "could not be read: Access is denied" in card["files"][0]["note"]
    assert not (project_dir / "a.txt").exists()
    assert (here(client, snap) / "a.txt").read_text(encoding="utf-8") == "A"
    assert snap["file_changes"][0]["status"] == "in_copy"
    assert agent(snap, "Coder")["status"] == "completed"
    assert client.post(f"/api/merges/{card['id']}/approve").status_code == 200
    snap = wait_run(client, cid, run_id)
    assert merges(snap) == ["applied"] and snap["runs"][0]["status"] == "completed"
    assert (project_dir / "a.txt").read_text(encoding="utf-8") == "A"
    assert not here(client, snap).exists()


def test_a_copy_whose_listing_failed_still_shows_a_conflict_as_one(
    make_client, wait_run, project_dir, monkeypatch
):
    """Only the listing failed: each file on record is still compared, and shown."""
    unreadable_once(monkeypatch)
    held = Gate()
    client, model, cid, run_id = one(
        make_client,
        project_dir,
        [step(edit("hello.py", "hi", "from the copy")), held.step(text("A done"))],
    )
    held.wait_partial()
    (project_dir / "hello.py").write_text("THE USER'S OWN\n", encoding="utf-8")
    held.release()
    snap = until(client, cid, lambda s: merges(s) == ["pending"])
    (shown,) = snap["merges"][0]["files"]
    assert shown["state"] == "conflict"
    assert "-THE USER'S OWN" in (shown.get("clash") or shown["diff"])
    assert "could not be read" in shown["note"]
    assert (project_dir / "hello.py").read_text(encoding="utf-8") == "THE USER'S OWN\n"
    assert client.post(f"/api/merges/{snap['merges'][0]['id']}/reject").status_code == 200
    wait_run(client, cid, run_id)
    assert (project_dir / "hello.py").read_text(encoding="utf-8") == "THE USER'S OWN\n"


def test_a_copy_that_can_never_be_read_ends_with_what_was_taken_and_is_kept(
    make_client, wait_run, project_dir, monkeypatch
):
    """Nothing on the card is left to take and the copy still cannot be looked at: the turn
    goes on, and the copy stays - a command may have made files in it that no card listed."""
    unreadable(monkeypatch)
    client, model, cid, run_id = one(
        make_client,
        project_dir,
        [
            step(write("a.txt", "A")),
            step(python("open('made.txt','w').write('m')")),
            text("A done"),
        ],
    )
    snap = until(client, cid, lambda s: merges(s) == ["pending"])
    copy = here(client, snap)
    assert client.post(f"/api/merges/{snap['merges'][0]['id']}/approve").status_code == 200
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed"
    (merge,) = snap["merges"]
    assert merge["status"] == "kept" and files(merge) == {"a.txt": "applied"}
    assert merge["kept_in"] == str(copy)
    assert (project_dir / "a.txt").read_text(encoding="utf-8") == "A"
    assert [f["status"] for f in snap["file_changes"]] == ["applied"]
    assert (copy / "made.txt").read_text(encoding="utf-8") == "m"
    told = calls(snap, "Lead", "spawn_agent")[0][1]
    assert "could not be read" in told and str(copy) in told
    assert snap["claims"] == []


def test_a_folder_that_could_not_be_deleted_does_not_keep_the_agent_from_a_new_copy(
    make_client, wait_run, project_dir, monkeypatch
):
    monkeypatch.setattr(copies, "remove", lambda *given: None)
    client, model, cid, run_id = setup(
        make_client,
        project_dir,
        {
            "Lead": [
                step(call("spawn_agent", {"role": "Coder", "task": "A"}, "s")),
                step(call("message_agent", {"to": "Coder", "message": "one more"}, "m")),
                text("done"),
            ],
            "Coder": [
                step(write("a.txt", "A")),
                text("A done"),
                step(write("b.txt", "B", "w2")),
                text("B done"),
            ],
        },
    )
    snap = wait_run(client, cid, run_id)
    assert merges(snap) == ["applied", "applied"]
    assert agent(snap, "Coder")["copy"] == {"state": "own"}
    assert (project_dir / "b.txt").read_text(encoding="utf-8") == "B"


def test_a_copy_stop_threw_away_is_not_kept_at_the_next_start_though_its_folder_was_left(
    settings_env, project_dir, monkeypatch
):
    """Its command could not be killed, say: the folder is still there, and is no kept work."""
    monkeypatch.setattr(copies, "remove", lambda *given: None)
    held = Gate()
    app_ = create_app(
        load_settings(settings_env),
        model=ScriptedModel(
            {
                "Lead": [
                    step(call("spawn_agent", {"role": "Coder", "task": "do it"}, "s")),
                    text("done"),
                ],
                # (A command that changes nothing: since 6 Nov Stop keeps a copy with changes.)
                "Coder": [step(run("python -V")), held.step(text("A done"))],
            }
        ),
    )
    with TestClient(app_, base_url="http://127.0.0.1:8790") as client:
        client.headers["Origin"] = ORIGIN
        pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
        cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
        assert (
            client.patch(
                f"/api/conversations/{cid}",
                json={"permission_mode": "full_auto", "spawn_approval": "never"},
            ).status_code
            == 200
        )
        run_id = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}).json()[
            "run"
        ]["id"]
        held.wait_partial()
        assert client.post(f"/api/runs/{run_id}/cancel").status_code in (200, 202)
        until(client, cid, lambda s: s["runs"][0]["status"] == "cancelled")
        held.release()
        assert len(kept_folders(settings_env)) == 1
    monkeypatch.undo()
    with again(settings_env) as client:
        assert client.get(f"/api/conversations/{cid}").json()["merges"] == []
        assert kept_folders(settings_env) == []


def test_a_fault_while_the_changes_are_put_on_record_keeps_the_copy_without_its_links(
    make_client, wait_run, project_dir, monkeypatch
):
    (project_dir / "node_modules" / "pkg").mkdir(parents=True)

    def record(self, *given):
        raise RuntimeError("the database is locked")

    monkeypatch.setattr(AgentRunner, "_record_merge", record)
    client, model, cid, run_id = one(
        make_client,
        project_dir,
        [step(write("AGENTS.md", "A")), text("A done")],
        permission_mode="auto_edit",
    )
    snap = wait_run(client, cid, run_id)
    copy = here(client, snap)
    assert (copy / "AGENTS.md").read_text(encoding="utf-8") == "A"  # not thrown away
    assert not (copy / "node_modules").exists()  # and leads nowhere
    assert (project_dir / "node_modules" / "pkg").is_dir()
    assert not (project_dir / "AGENTS.md").exists()
    (merge,) = snap["merges"]
    assert merge["status"] == "kept" and merge["kept_in"] == str(copy)
    assert [f["status"] for f in snap["file_changes"]] == ["in_copy"]
    assert snap["claims"] == []
