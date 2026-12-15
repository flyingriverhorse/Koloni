"""K3a: the tests of `test_take_in` left on the old order (take_in off: `tests/conftest`'s switch), unchanged -
each is about KOLONİ's own file-by-file take-in of a sub-agent's plain copy (0.1.13), which a turn under
take_in never makes (an agent's work is a branch, taken in whole by take_in or the user's Merge): the line
merge and its sides (the same change on both sides, the project's lines kept, a file one side deleted,
Windows line ends, git as a batch file), what went together on record, a kept plain card decided after a
restart with a side choice or a file that moved since, git files an agent planted, and Take in's own check
(on what the project changed meanwhile, what it writes in the copy, out of time, stopped, in a container,
where only commands are asked, none). The plain take-in still runs today (a candidate's winner into a lead
that works in the project, a named branch git refuses, an old card's Take in all) and these pin it; they
go with the plain take-in code (K3b) and with Take in's own check (its slice)."""

import pytest
from sqlalchemy import select

from app.config import load_settings
from app.db.models import FileChange, Merge, ToolCall
from app.main import create_app
from app.shell import command_runner
from tests.conftest import Gate
from tests.fakes import Script, ScriptedExecutor, ScriptedModel
from tests.keyed import TestClient
from tests.test_chat_flow import text
from tests.test_claim_scenarios import agent, calls, write
from tests.test_copy_later_scenarios import again
from tests.test_copy_runner import at_work, card_of, kept_folders
from tests.test_copy_scenarios import seen
from tests.test_parallel import until
from tests.test_spawn import call, step
from tests.test_take_in import (
    BY_MESSAGE,
    BY_NAME,
    NUMBERS,
    PLANTED_RAN,
    batch_git,  # noqa: F401, F811  (a fixture)
    folders,
    needs_batch,
    planted,
    run,
    with_,
)
from tests.test_take_in_scenarios import (
    CHECKED,
    LINES,
    LONG,
    ORIGIN,
    OWN,
    STEERS,
    card,
    edit,
    lines,
    meanwhile,
    needs_git,
    of,
    own_test,
    repository,
    root_runs,
    same,
    start,
    steers,
)
from tests.test_take_in_scenarios import git as in_repo


@needs_git
@needs_batch
def test_where_git_is_a_batch_file_a_file_is_asked_about_whole_and_no_commit_is_offered(
    make_client, wait_run, project_dir, batch_git
):
    """KOLONİ goes on as where there is no git: it says so, and offers what needs none."""
    repository(project_dir)
    held = Gate()
    client, _pid, cid, run_id = start(
        make_client,
        project_dir,
        [
            step(write(BY_NAME, "A")),
            step(edit("two", "TWO-agent", "e2")),
            held.step(text("A done")),
        ],
    )
    held.wait_partial()
    meanwhile(project_dir, "six", "SIX-user")
    held.release()
    merge = card(client, cid)
    assert of(merge)["whole"] is True and "git was not found" in of(merge)["note"]
    assert (
        client.post(
            f"/api/merges/{merge['id']}/approve",
            json={"choices": {"lines.txt": "agent"}, "shown": seen(merge)},
        ).status_code
        == 200
    )
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = snap["merges"]
    assert merge["status"] == "applied" and (project_dir / BY_NAME).read_bytes() == b"A"
    assert merge["commit"] is None
    assert (
        client.post(f"/api/merges/{merge['id']}/commit", json={"message": BY_MESSAGE}).status_code
        == 409
    )
    assert folders(project_dir) == [".git"]
    assert in_repo(project_dir, "log", "--format=%s") == "as it was"


@needs_git
def test_git_files_an_agent_plants_in_a_project_run_nothing_when_its_work_is_taken(
    make_client, wait_run, project_dir, tmp_path
):
    """The project is no repository (and since 0.2.0 no commit of what is taken is offered)."""
    (project_dir / "a.txt").write_bytes(b"A\n")
    plants = f"import shutil;shutil.copytree(r'{planted(tmp_path)}','.',dirs_exist_ok=True)"
    client, _pid, cid, run_id = start(
        make_client,
        project_dir,
        [step(run(f'python -c "{plants}"')), step(write("a.txt", "B\n")), text("A done")],
    )
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = snap["merges"]
    # all of it is in the project, as any file an agent made is - and is nothing to git
    assert merge["status"] == "applied" and (project_dir / "HEAD").exists()
    assert (project_dir / "a.txt").read_bytes() == b"B\n"
    assert merge["commit"] is None and not (project_dir / PLANTED_RAN).exists()
    assert (
        client.post(f"/api/merges/{merge['id']}/commit", json={"message": "take it"}).status_code
        == 409
    )
    assert not (project_dir / PLANTED_RAN).exists()


@needs_git
@pytest.mark.parametrize("choice", [None, "agent"])
def test_a_file_with_windows_line_ends_keeps_them(make_client, wait_run, project_dir, choice):
    dos = LINES.replace("\n", "\r\n").encode()
    (project_dir / "dos.txt").write_bytes(dos)
    held = Gate()
    client, _pid, cid, run_id = start(
        make_client,
        project_dir,
        [step(edit("two", "TWO-agent", path="dos.txt")), held.step(text("A done"))],
    )
    held.wait_partial()
    meanwhile(project_dir, "six", "SIX-user", path="dos.txt")
    wanted = dos.replace(b"two", b"TWO-agent").replace(b"six", b"SIX-user")
    if choice:  # the same line too: asked about
        meanwhile(project_dir, "two", "TWO-user", path="dos.txt")
    held.release()
    if choice:
        merge = card(client, cid)
        assert of(merge, "dos.txt")["whole"] is False
        assert (
            client.post(
                f"/api/merges/{merge['id']}/approve",
                json={"choices": {"dos.txt": choice}, "shown": seen(merge)},
            ).status_code
            == 200
        )
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert [m["status"] for m in snap["merges"]] == ["applied"]
    assert (project_dir / "dos.txt").read_bytes() == wanted


@needs_git
def test_the_same_change_on_both_sides_is_no_clash(make_client, wait_run, project_dir):
    held = Gate()
    client, _pid, cid, run_id = start(
        make_client,
        project_dir,
        [
            step(edit("two", "SAME", "e1")),
            step(edit("six", "SIX-agent", "e2")),
            held.step(text("A done")),
        ],
    )
    held.wait_partial()
    meanwhile(project_dir, "two", "SAME")
    meanwhile(project_dir, "four", "FOUR-user")
    held.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert [m["status"] for m in snap["merges"]] == ["applied"]  # nobody was asked
    assert lines(project_dir) == with_(two="SAME", four="FOUR-user", six="SIX-agent")


@needs_git
def test_what_went_together_is_one_record_and_the_agents_own_say_merged(
    make_client, wait_run, project_dir
):
    """The acceptance set reads the change's diff; this reads the records themselves."""
    held = Gate()
    client, _pid, cid, run_id = start(
        make_client,
        project_dir,
        [
            step(edit("two", "TWO-agent", "e1")),
            step(edit("three", "THREE-agent", "e2")),
            held.step(text("A done")),
        ],
    )
    held.wait_partial()
    meanwhile(project_dir, "six", "SIX-user")
    held.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    with client.app.state.session_factory() as session:
        rows = session.scalars(select(FileChange).where(FileChange.path == "lines.txt")).all()
        applied = [row for row in rows if row.status == "applied"]
        assert sorted(row.status for row in rows) == ["applied", "merged", "merged"]
        (one,) = applied
        assert "SIX-user" in one.before_content and "TWO-agent" not in one.before_content
        assert one.after_content.split("\n")[:-1] == with_(
            two="TWO-agent", three="THREE-agent", six="SIX-user"
        )
        # on record under the call that opened the agent, as what a command did is
        opened = session.get_one(ToolCall, one.tool_call_id)
        assert opened.name == "spawn_agent" and one.agent_id == agent(snap, "Coder")["id"]
    # the agent's own changes are not ones to revert: they are not what the project got
    merged = next(f for f in snap["file_changes"] if f["status"] == "merged")
    assert client.post(f"/api/file-changes/{merged['id']}/revert").status_code == 409
    assert lines(project_dir) == with_(two="TWO-agent", three="THREE-agent", six="SIX-user")


@needs_git
def test_keeping_the_projects_lines_is_told_to_the_agent_that_opened_it(
    make_client, wait_run, project_dir
):
    held = Gate()
    client, _pid, cid, run_id = start(
        make_client,
        project_dir,
        [
            step(edit("two", "TWO-agent", "e1")),
            step(edit("six", "SIX-agent", "e2")),
            held.step(text("I made line two TWO-agent")),
        ],
    )
    held.wait_partial()
    meanwhile(project_dir, "two", "TWO-user")
    held.release()
    merge = card(client, cid)
    assert (
        client.post(
            f"/api/merges/{merge['id']}/approve",
            json={"choices": {"lines.txt": "project"}, "shown": seen(merge)},
        ).status_code
        == 200
    )
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (file,) = snap["merges"][0]["files"]
    assert (file["state"], file["chose"]) == ("applied", "project")
    # the lead does not go on as if the Coder's line were there
    ((_status, told),) = calls(snap, "Lead", "spawn_agent")
    assert "In lines.txt the user kept the project's own lines where Coder had changed" in told
    assert lines(project_dir) == with_(two="TWO-user", six="SIX-agent")


@needs_git
@pytest.mark.parametrize("check", [False, True])
def test_the_lines_the_project_changed_meanwhile_are_told_as_not_the_agents(
    make_client, wait_run, project_dir, check
):
    """B-59: the Lead took the user's line 6 for the Coder's, after the check too. (Its lines
    in `.github/`, which steers agents: at Auto-edit the copy waits on its card.)"""
    held = Gate()
    steers(project_dir)
    client, _pid, cid, run_id = start(
        make_client,
        project_dir,
        [
            step(edit("two", "TWO-agent", path=STEERS)),
            *([own_test()] if check else []),
            held.step(text("I changed line 2")),
        ],
        project=root_runs() if check else None,
        permission_mode="auto_edit",
    )
    held.wait_partial()
    meanwhile(project_dir, "six", "SIX-user", STEERS)
    held.release()
    merge = card(client, cid)
    assert of(merge, STEERS)["state"] == "merged"
    if check:  # (it ran by itself before the card - slice 3b: there is no click to run it)
        until(client, cid, lambda s: s["merges"][0]["check"]["state"] == "passed", timeout=LONG)
    assert client.post(f"/api/merges/{merge['id']}/approve").status_code == 200
    snap = wait_run(client, cid, run_id, timeout=LONG)
    ((_status, told),) = calls(snap, "Lead", "spawn_agent")
    assert (
        f"In {STEERS} (line 6) the project's own changes made meanwhile were kept beside "
        "Coder's: they are not Coder's doing."
    ) in told, told
    assert lines(project_dir, STEERS) == with_(two="TWO-agent", six="SIX-user")


@needs_git
def test_keeping_the_projects_lines_where_nothing_else_was_changed_takes_nothing(
    make_client, wait_run, project_dir
):
    """The file would be the project's own, letter for letter: no change of it is put on
    record as applied, and the card and the lead say that it was not taken."""
    held = Gate()
    client, _pid, cid, run_id = start(
        make_client, project_dir, [step(edit("two", "TWO-agent")), held.step(text("A done"))]
    )
    held.wait_partial()
    meanwhile(project_dir, "two", "TWO-user")
    held.release()
    merge = card(client, cid)
    assert (
        client.post(
            f"/api/merges/{merge['id']}/approve",
            json={"choices": {"lines.txt": "project"}, "shown": seen(merge)},
        ).status_code
        == 200
    )
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = snap["merges"]
    assert merge["status"] == "discarded" and merge["kept_in"] is None
    assert (of(merge)["state"], of(merge)["chose"]) == ("refused", "project")
    assert "the user chose it" in of(merge)["note"]
    assert "not applied" in calls(snap, "Lead", "spawn_agent")[0][1]
    assert lines(project_dir) == with_(two="TWO-user")
    assert [f["status"] for f in snap["file_changes"]] == ["discarded"]


@needs_git
@pytest.mark.parametrize(
    "deleted_by, choice",
    [
        ("the project", "agent"),
        ("the project", "project"),
        ("the agent", "agent"),
        ("the agent", "project"),
    ],
)
def test_a_file_one_side_deleted_is_asked_about_whole(
    make_client, wait_run, project_dir, deleted_by, choice
):
    gone = "python -c \"import os;os.remove('lines.txt')\""
    coder = step(edit("two", "TWO-agent")) if deleted_by == "the project" else step(run(gone))
    held = Gate()
    client, _pid, cid, run_id = start(make_client, project_dir, [coder, held.step(text("done"))])
    held.wait_partial()
    if deleted_by == "the project":
        (project_dir / "lines.txt").unlink()
    else:
        meanwhile(project_dir, "six", "SIX-user")
    held.release()
    merge = card(client, cid)
    file = of(merge)
    assert file["state"] == "conflict" and file["whole"] is True and "deleted" in file["note"]
    # the side that has no file has no time, and neither is said to be newer
    side = "project" if deleted_by == "the project" else "agent"
    assert file["sides"][side]["changed_at"] is None and file["sides"]["newer"] is None
    assert (
        client.post(
            f"/api/merges/{merge['id']}/approve",
            json={"choices": {"lines.txt": choice}, "shown": seen(merge)},
        ).status_code
        == 200
    )
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = snap["merges"]
    there = (project_dir / "lines.txt").exists()
    if choice == "agent":
        assert merge["status"] == "applied" and there is (deleted_by == "the project")
        if there:
            assert lines(project_dir) == with_(two="TWO-agent")
    else:
        # the project's stays (even as no file): nothing is taken; the copy is done with, not kept
        assert there is (deleted_by == "the agent")
        assert merge["status"] == "discarded" and merge["kept_in"] is None
        assert of(merge)["state"] == "refused" and "user chose" in of(merge)["note"]
        assert "not applied" in calls(snap, "Lead", "spawn_agent")[0][1]
    assert snap["runs"][0]["status"] == "completed"


@needs_git
def test_a_kept_copy_is_decided_after_a_restart_with_the_users_choice(settings_env, project_dir):
    (project_dir / "lines.txt").write_bytes(LINES.encode())
    cid = at_work(
        settings_env,
        project_dir,
        [step(edit("two", "TWO-agent", "e1")), step(edit("six", "SIX-agent", "e2"))],
    )
    meanwhile(project_dir, "two", "TWO-user")  # while the app is closed
    meanwhile(project_dir, "four", "FOUR-user")
    with again(settings_env) as client:
        merge = card_of(client, cid)
        file = of(merge)
        assert merge["status"] == "kept" and file["state"] == "conflict"
        assert file["whole"] is False and "+TWO-agent" in file["clash"]
        assert file["sides"]["newer"] == "project"
        # nothing is chosen for the user here either (slice 3b: no check route to refuse)
        assert client.post(f"/api/merges/{merge['id']}/approve").status_code == 409
        assert lines(project_dir) == with_(two="TWO-user", four="FOUR-user")
        done = client.post(
            f"/api/merges/{merge['id']}/approve",
            json={"choices": {"lines.txt": "agent"}, "shown": seen(merge)},
        )
        assert done.status_code == 200 and done.json()["status"] == "applied"
        assert lines(project_dir) == with_(two="TWO-agent", four="FOUR-user", six="SIX-agent")
        assert kept_folders(settings_env) == []
        snap = client.get(f"/api/conversations/{cid}").json()
        assert sorted(f["status"] for f in snap["file_changes"]) == ["applied", "merged", "merged"]


@needs_git
def test_a_kept_copys_file_that_moved_since_its_card_is_shown_again_not_taken(
    settings_env, project_dir
):
    (project_dir / "lines.txt").write_bytes(LINES.encode())
    cid = at_work(settings_env, project_dir, [step(edit("two", "TWO-agent"))])
    meanwhile(project_dir, "six", "SIX-user")
    with again(settings_env) as client:
        merge = card_of(client, cid)
        assert of(merge)["state"] == "merged"
        meanwhile(project_dir, "two", "TWO-user")  # since the card: now the same line
        said = client.post(f"/api/merges/{merge['id']}/approve")
        assert said.status_code == 409 and said.json()["detail"].startswith("lines.txt changed")
        merge = card_of(client, cid)
        assert merge["status"] == "kept" and of(merge)["state"] == "conflict"
        assert lines(project_dir) == with_(two="TWO-user", six="SIX-user")


def test_nothing_of_a_kept_card_is_taken_once_a_file_of_it_moved_since(settings_env, project_dir):
    """B-56 on a kept copy: all of the card or none of it."""
    cid = at_work(
        settings_env, project_dir, [step(write("a.txt", "A")), step(write("b.txt", "B", "w2"))]
    )
    with again(settings_env) as client:
        merge = card_of(client, cid)
        seen = {f["path"]: f["shown"] for f in merge["files"]}
        (project_dir / "a.txt").write_text("mine", encoding="utf-8")
        said = client.post(f"/api/merges/{merge['id']}/approve", json={"shown": seen})
        assert said.status_code == 409 and said.json()["detail"].startswith("a.txt changed")
        assert not (project_dir / "b.txt").exists()
        merge = card_of(client, cid)
        assert merge["status"] == "kept" and of(merge, "a.txt")["state"] == "conflict"
        assert of(merge, "b.txt")["state"] == "ready"
        now = {f["path"]: f["shown"] for f in merge["files"]}
        done = client.post(
            f"/api/merges/{merge['id']}/approve", json={"shown": now, "choices": {"a.txt": "agent"}}
        )
        assert done.status_code == 200 and done.json()["status"] == "applied"
        assert (project_dir / "a.txt").read_text(encoding="utf-8") == "A"
        assert (project_dir / "b.txt").read_text(encoding="utf-8") == "B"


def test_a_kept_cards_file_the_project_keeps_rewriting_does_not_hold_up_the_rest(
    settings_env, project_dir
):
    cid = at_work(
        settings_env, project_dir, [step(write("a.txt", "A")), step(write("b.txt", "B", "w2"))]
    )
    with again(settings_env) as client:
        merge = card_of(client, cid)
        (project_dir / "a.txt").write_text("v1", encoding="utf-8")
        assert client.post(f"/api/merges/{merge['id']}/approve").status_code == 409
        merge = card_of(client, cid)
        assert of(merge, "a.txt")["state"] == "conflict"
        (project_dir / "a.txt").write_text("v2", encoding="utf-8")  # and again
        now = {f["path"]: f["shown"] for f in merge["files"]}
        done = client.post(
            f"/api/merges/{merge['id']}/approve",
            json={"shown": now, "choices": {"a.txt": "project"}},
        )
        assert done.status_code == 200 and done.json()["status"] == "applied"
        assert (project_dir / "a.txt").read_text(encoding="utf-8") == "v2"
        assert (project_dir / "b.txt").read_text(encoding="utf-8") == "B"


@needs_git
def test_a_kept_file_that_would_now_be_put_together_another_way_is_said_not_taken(
    settings_env, project_dir
):
    """The same digests, but its card asked about it another way (here: as whole files)."""
    (project_dir / "lines.txt").write_bytes(LINES.encode())
    cid = at_work(settings_env, project_dir, [step(edit("two", "TWO-agent"))])
    meanwhile(project_dir, "six", "SIX-user")
    with again(settings_env) as client:
        merge = card_of(client, cid)
        assert of(merge)["state"] == "merged"
        with client.app.state.session_factory() as session:
            row = session.get_one(Merge, merge["id"])
            row.files = [{**one, "state": "conflict", "whole": True} for one in row.files]
            session.commit()
        said = client.post(
            f"/api/merges/{merge['id']}/approve",
            json={"shown": {"lines.txt": of(merge)["shown"]}, "choices": {"lines.txt": "agent"}},
        )
        assert said.status_code == 409 and said.json()["detail"].startswith("lines.txt changed")
        assert of(card_of(client, cid))["state"] == "merged"
        assert lines(project_dir) == with_(six="SIX-user")


@needs_git
def test_two_sides_written_together_before_a_restart_are_still_one_change_to_undo(
    settings_env, project_dir
):
    """The check had the two written into the copy; the app was closed before Apply. (Its lines
    in `.github/`, which steers agents: at Auto-edit the copy waits on its card.)"""
    (project_dir / "lines.txt").write_bytes(LINES.encode())
    steers(project_dir)
    held = Gate()
    app_ = create_app(
        load_settings(settings_env),
        model=ScriptedModel(
            {
                "Lead": [
                    step(call("spawn_agent", {"role": "Coder", "task": "do it"}, "s")),
                    text("done"),
                ],
                "Coder": [
                    step(edit("two", "TWO-agent", path=STEERS)),
                    own_test(body="pass"),
                    held.step(text("A done")),
                ],
            }
        ),
    )
    with TestClient(app_, base_url="http://127.0.0.1:8790") as client:
        client.headers["Origin"] = ORIGIN
        pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
        assert client.patch(f"/api/projects/{pid}", json=root_runs()).status_code == 200
        cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
        assert (
            client.patch(
                f"/api/conversations/{cid}",
                json={"permission_mode": "auto_edit", "spawn_approval": "never"},
            ).status_code
            == 200
        )
        client.post(f"/api/conversations/{cid}/messages", json={"content": "go"})
        held.wait_partial()
        meanwhile(project_dir, "six", "SIX-user", STEERS)
        held.release()
        merge = card(client, cid)  # (its check ran by itself before it: no click - slice 3b)
        until(client, cid, lambda s: s["merges"][0]["check"]["state"] == "passed", timeout=LONG)
    before = (project_dir / STEERS).read_bytes()
    with again(settings_env) as client:
        merge = card_of(client, cid)
        # still said to be the two together, not a file of the agent's alone
        assert merge["status"] == "kept" and of(merge, STEERS)["state"] == "merged"
        done = client.post(f"/api/merges/{merge['id']}/approve")
        assert done.status_code == 200 and done.json()["status"] == "applied"
        assert lines(project_dir, STEERS) == with_(two="TWO-agent", six="SIX-user")
        snap = client.get(f"/api/conversations/{cid}").json()
        # (and the Coder's own test, taken with it: 0.1.7)
        assert sorted((f["path"], f["status"]) for f in snap["file_changes"]) == [
            (STEERS, "applied"),
            (STEERS, "merged"),
            (OWN, "applied"),
        ]
        (one,) = [
            f for f in snap["file_changes"] if f["status"] == "applied" and f["path"] == STEERS
        ]
        assert client.post(f"/api/file-changes/{one['id']}/revert").status_code == 200
        assert (project_dir / STEERS).read_bytes() == before


def test_the_check_sees_what_the_project_changed_meanwhile_in_files_the_agent_left_alone(
    make_client, wait_run, project_dir
):
    (project_dir / "other.txt").write_bytes(b"old")
    held = Gate()
    client, _pid, cid, run_id = start(
        make_client,
        project_dir,
        [
            step(write("a.txt", "A")),
            own_test(body="assert open('other.txt').read() == 'USER'"),
            held.step(text("A done")),
        ],
        project=root_runs(),
    )
    held.wait_partial()
    (project_dir / "other.txt").write_bytes(b"USER")
    held.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = snap["merges"]
    assert merge["check"]["state"] == "passed" and merge["status"] == "applied"
    assert [f["path"] for f in merge["files"]] == ["a.txt", OWN]  # other.txt is not the agent's
    # on record where commands are: one of the Coder's, run in its copy
    (ran,) = snap["commands"]
    assert ran["command"] == CHECKED and ran["agent_id"] == agent(snap, "Coder")["id"]
    assert (ran["status"], ran["exit_code"]) == ("exited", 0)


@pytest.mark.parametrize("ends", ["failed", "passed"])
def test_what_the_check_itself_writes_in_the_copy_is_neither_shown_nor_taken(
    make_client, wait_run, project_dir, ends
):
    """A report it leaves, a file of the agent's it rewrites, a file of the project's it
    changes or deletes: none of it is the agent's work, whether the check passes or not.
    (Below Full auto: there a failing check goes to the Lead first, K-fullauto-sorma 2. A
    passing one's card is AGENTS.md's, which steers agents: its own test went in by itself.)"""
    name, own = ("a.txt", "ready") if ends == "failed" else ("AGENTS.md", "applied")
    does = (
        "open('report.xml','w').write('x')\nopen('a.txt','w').write('REWRITTEN')\n"
        "open('lines.txt','a').write('more')\nos.remove('hello.py')"
    )
    if ends == "failed":
        does += "\nassert False"
    client, _pid, cid, run_id = start(
        make_client,
        project_dir,
        [step(write(name, "A")), own_test(body=does), text("A done")],
        project=root_runs(),
        permission_mode="auto_edit",
    )
    card(client, cid)  # (its check ran by itself before it - slice 3b: no click)
    snap = until(client, cid, lambda s: s["merges"][0]["check"]["state"] == ends, timeout=LONG)
    (merge,) = snap["merges"]
    # the card asks about what it asked about before, as it was: the result is of that
    assert {f["path"]: f["state"] for f in merge["files"]} == {name: "ready", OWN: own}
    assert "+A" in of(merge, name)["diff"] and merge["check"]["stale"] is False
    assert client.post(f"/api/merges/{merge['id']}/approve").status_code == 200
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = snap["merges"]  # and no second card for the rest
    assert merge["status"] == "applied" and sorted(f["path"] for f in merge["files"]) == [name, OWN]
    assert (project_dir / name).read_text(encoding="utf-8") == "A"
    assert not (project_dir / "report.xml").exists() and (project_dir / "hello.py").exists()
    assert lines(project_dir) == NUMBERS
    assert sorted(f["path"] for f in snap["file_changes"]) == [name, OWN]


def test_a_check_that_does_not_end_in_time_did_not_pass(
    make_client, wait_run, project_dir, monkeypatch
):
    monkeypatch.setattr(command_runner, "longest_seconds", lambda _project: 1)
    client, _pid, cid, run_id = start(
        make_client,
        project_dir,
        [step(write("a.txt", "A")), own_test(body="import time\ntime.sleep(60)"), text("A done")],
        project=root_runs(),
        permission_mode="auto_edit",
    )  # (at Full auto it would go to the Lead first)
    merge = card(client, cid)  # (its check ran by itself before it - slice 3b: no click)
    snap = until(client, cid, lambda s: s["merges"][0]["check"]["state"] == "failed", timeout=LONG)
    check = snap["merges"][0]["check"]
    assert (check["state"], check["exit_code"]) == ("failed", None)
    assert "timed out after 1 seconds" in check["note"]
    assert not (project_dir / "a.txt").exists()
    assert client.post(f"/api/merges/{merge['id']}/reject").status_code == 200
    wait_run(client, cid, run_id, timeout=LONG)


def test_stop_while_the_check_runs_ends_it_and_it_is_not_left_saying_that_it_runs(
    make_client, wait_run, project_dir, tmp_path
):
    # (B-355: by itself before the card, at once. Slice 3b, no button: again on the card where Take
    # in finds its result of an earlier state - the guard is pinned there - and runs long.)
    runs = (tmp_path / "runs").as_posix()
    client, _pid, cid, run_id = start(
        make_client,
        project_dir,
        [
            step(write("AGENTS.md", "A")),
            own_test(
                body=f"import pathlib, time\np = pathlib.Path('{runs}')\nn = p.exists()\n"
                "p.write_text('x')\ntime.sleep(60 * n)"
            ),
            text("A done"),
        ],
        project=root_runs(),
        permission_mode="auto_edit",
    )
    merge = card(client, cid)
    (project_dir / "AGENTS.md").write_text("THE USER'S", encoding="utf-8")
    assert client.post(f"/api/merges/{merge['id']}/approve").status_code == 409
    said = until(
        client, cid, lambda s: of(s["merges"][0], "AGENTS.md")["state"] == "conflict", timeout=LONG
    )["merges"][0]
    chose = {"choices": {"AGENTS.md": "agent"}, "shown": seen(said)}
    client.post(f"/api/merges/{merge['id']}/approve", json=chose)
    snap = until(
        client,
        cid,
        lambda s: [c["status"] for c in s["commands"]] == ["exited", "running"],
        timeout=LONG,
    )
    assert snap["merges"][0]["check"]["state"] == "running"
    # while it runs Apply and Discard are refused, not queued: each is told what they wait for
    for decision in ("approve", "reject"):
        refused = client.post(f"/api/merges/{merge['id']}/{decision}", json=chose)
        assert refused.status_code == 409
        assert "the check is still running" in refused.json()["detail"]
    assert client.post(f"/api/runs/{run_id}/cancel").status_code in (200, 202)
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = snap["merges"]
    assert merge["status"] == "kept"  # (6 Nov: nothing of it taken)
    assert (project_dir / "AGENTS.md").read_text(encoding="utf-8") == "THE USER'S"
    assert (merge["check"]["state"], merge["check"]["exit_code"]) == ("failed", None)
    assert "cut short" in merge["check"]["note"]
    assert [c["status"] for c in snap["commands"]] == ["exited", "killed"]


def test_in_a_project_whose_commands_run_in_a_container_the_check_runs_there_in_the_copy(
    make_client, wait_run, project_dir
):
    executor = ScriptedExecutor([Script(chunks=["all of it holds\n"], exit_code=0)])
    client, _model = make_client(
        {
            "Lead": [
                step(call("spawn_agent", {"role": "Coder", "task": "do it"}, "s")),
                text("done"),
            ],
            "Coder": [step(write("a.txt", "A")), own_test(), text("A done")],
        },
        executor=executor,
    )
    client.headers["Origin"] = ORIGIN
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    for change in (
        {"docker_image": "python:3.12"},
        {"exec_location": "docker", **root_runs("python -m pytest -q")},
    ):
        assert client.patch(f"/api/projects/{pid}", json=change).status_code == 200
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
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = snap["merges"]
    assert merge["status"] == "applied" and merge["check"]["state"] == "passed"
    assert merge["check"]["output"] == "all of it holds\n"
    # the project's own place for commands, given the copy and not the project folder
    assert executor.locations == ["docker"]
    ((ran, cwd),) = executor.started
    ((copy, _links),) = executor.copies
    assert ran == f"python -m pytest -q {OWN}" and copy is not None and same(cwd, copy)
    assert not same(cwd, project_dir)
    (on_record,) = snap["commands"]
    assert (on_record["location"], on_record["image"]) == ("docker", "python:3.12")


@pytest.mark.parametrize("words, passes", [("one", True), ("nine", False)])
def test_where_only_commands_are_asked_about_the_check_runs_by_itself_before_any_card(
    make_client, wait_run, project_dir, words, passes
):
    """Auto-edit takes a sub-agent's changes unasked - once its check passed, which runs by
    itself (B-355); one that fails brings the card, with what it said."""
    client, _pid, cid, run_id = start(
        make_client,
        project_dir,
        [step(write("a.txt", "A")), own_test(words), text("A done")],
        project=root_runs(),
        permission_mode="auto_edit",
    )
    if passes:
        snap = wait_run(client, cid, run_id, timeout=LONG)
        assert (project_dir / "a.txt").exists()
        assert [c["status"] for c in snap["commands"]] == ["exited"]
        return
    merge = card(client, cid)
    assert merge["check"]["state"] == "failed" and not (project_dir / "a.txt").exists()
    assert client.post(f"/api/merges/{merge['id']}/approve").status_code == 200
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["merges"][0]["status"] == "applied"


def test_without_a_check_command_the_card_has_no_check(make_client, wait_run, project_dir):
    coder = [step(write("AGENTS.md", "A")), text("A done")]  # (a file that steers agents: its card)
    client, _pid, cid, run_id = start(make_client, project_dir, coder, permission_mode="auto_edit")
    merge = card(client, cid)
    assert merge["check"] is None
    assert client.post(f"/api/merges/{merge['id']}/approve").status_code == 200
    wait_run(client, cid, run_id, timeout=LONG)
