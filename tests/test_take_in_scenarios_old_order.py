"""K3a: the tests of `test_take_in_scenarios` left on the old order (take_in off: `tests/conftest`'s switch),
unchanged - each is about KOLONİ's own way in of a sub-agent's plain copy (0.1.13), which a turn under take_in
never takes: the line-by-line merge of a file both sides changed and its side choices, a file merged whole,
the copy's instruction files at Full auto, Take in's own check before the card (run on the joined state,
sent back to the Lead at Full auto, asked about where it deletes, declined), the commit an old row asked
for after a take-in, a new file git ignores on the plain card. The plain take-in still runs today (a
candidate's winner into a lead that works in the project, a named branch git refuses, an old card's Take
in all), and these pin it. They go with the plain take-in code (K3b) and with Take in's own check (its
slice); the module keeps the helpers (`card`, `start`, `repository`, `lines` ...) others import."""

import json

import pytest

from app.db.settings_models import app_settings
from app.shell.commands import BASETEMP
from tests.conftest import Gate
from tests.test_copy_scenarios import seen
from tests.test_take_in_scenarios import (
    CHECK,
    GO_ON,
    HARMS,
    LINES,
    LONG,
    OWN,
    RUNS,
    STEERS,
    asked_command,
    call,
    card,
    edit,
    git,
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
    step,
    text,
    until,
    write,
)


@needs_git
def test_different_lines_of_one_file_go_together_and_it_is_one_change_that_can_be_undone(
    make_client, wait_run, project_dir
):
    held = Gate()
    client, _pid, cid, run_id = start(
        make_client, project_dir, [step(edit("two", "TWO-agent")), held.step(text("A done"))]
    )
    held.wait_partial()
    meanwhile(project_dir, "six", "SIX-user")
    held.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert [m["status"] for m in snap["merges"]] == ["applied"]  # nobody had to be asked
    assert lines(project_dir) == ["one", "TWO-agent", "three", "four", "five", "SIX-user", "seven"]
    # on record as one change, from what the project had to what it has now
    (change,) = [
        f for f in snap["file_changes"] if f["path"] == "lines.txt" and f["status"] == "applied"
    ]
    # (the snapshot carries a change's diff, not its texts) the agent's line is what this
    # record changed; the user's line was the project's already and is no part of it
    assert "+TWO-agent" in change["diff"] and "-two" in change["diff"]
    assert "+SIX-user" not in change["diff"] and "-six" not in change["diff"]
    assert (change["additions"], change["deletions"]) == (1, 1)
    assert client.post(f"/api/file-changes/{change['id']}/revert").status_code == 200
    assert lines(project_dir) == ["one", "two", "three", "four", "five", "SIX-user", "seven"]


@needs_git
def test_where_the_user_is_asked_a_file_that_went_together_says_so(
    make_client, wait_run, project_dir
):
    held = Gate()
    steers(project_dir)  # (its lines in `.github/`, which steers agents: the card at Auto-edit)
    client, _pid, cid, run_id = start(
        make_client,
        project_dir,
        [step(edit("two", "TWO-agent", path=STEERS)), held.step(text("A done"))],
        permission_mode="auto_edit",
    )
    held.wait_partial()
    meanwhile(project_dir, "six", "SIX-user", STEERS)
    held.release()
    merge = card(client, cid)
    assert of(merge, STEERS)["state"] == "merged" and merge["check"] is None  # no check command
    assert "SIX-user" in (project_dir / STEERS).read_text(encoding="utf-8")
    assert client.post(f"/api/merges/{merge['id']}/approve").status_code == 200
    wait_run(client, cid, run_id, timeout=LONG)
    done = lines(project_dir, STEERS)
    assert done[1] == "TWO-agent" and done[5] == "SIX-user"


@needs_git
@pytest.mark.parametrize("choice, second", [("agent", "TWO-agent"), ("project", "TWO-user")])
def test_the_same_lines_are_asked_about_and_the_rest_of_both_sides_is_kept(
    make_client, wait_run, project_dir, choice, second
):
    held = Gate()
    client, _pid, cid, run_id = start(
        make_client,
        project_dir,
        [
            step(edit("two", "TWO-agent", "e1")),
            step(edit("six", "SIX-agent", "e2")),
            held.step(text("A done")),
        ],
    )
    held.wait_partial()
    meanwhile(project_dir, "two", "TWO-user")
    meanwhile(project_dir, "four", "FOUR-user")
    held.release()
    merge = card(client, cid)  # asked, even in full auto
    file = of(merge)
    assert file["state"] == "conflict" and file["whole"] is False
    shown = json.dumps(file)
    assert "TWO-agent" in shown and "TWO-user" in shown  # both sides of what clashes
    sides = file["sides"]
    assert sides["project"]["changed_at"] and sides["agent"]["changed_at"]
    assert sides["newer"] == "project"  # the user's came last here
    assert sides["project"]["changed_at"] >= sides["agent"]["changed_at"]
    # nothing is chosen for the user: without their word nothing is taken
    assert client.post(f"/api/merges/{merge['id']}/approve").status_code in (409, 422)
    assert lines(project_dir)[1] == "TWO-user" and lines(project_dir)[5] == "six"
    assert (
        client.post(
            f"/api/merges/{merge['id']}/approve",
            json={"choices": {"lines.txt": choice}, "shown": seen(merge)},
        ).status_code
        == 200
    )
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["merges"][0]["status"] == "applied"
    # the choice is for what clashes; what each side changed elsewhere stays
    assert lines(project_dir) == ["one", second, "three", "FOUR-user", "five", "SIX-agent", "seven"]


@pytest.mark.parametrize("why", ["no git", "not text"])
def test_a_file_that_cannot_be_merged_line_by_line_is_asked_about_whole(
    make_client, wait_run, project_dir, monkeypatch, tmp_path, why
):
    if why == "no git":
        monkeypatch.setenv("PATH", str(tmp_path / "nothing-is-here"))
        coder, path = step(edit("two", "TWO-agent")), "lines.txt"
    else:
        (project_dir / "blob.bin").write_bytes(b"\x00\x01base\x00")
        coder = step(
            call(
                "run_command",
                {"command": ("python -c \"open('blob.bin','wb').write(bytes([0,2,65,0]))\"")},
                "c",
            )
        )
        path = "blob.bin"
    held = Gate()
    client, _pid, cid, run_id = start(make_client, project_dir, [coder, held.step(text("A done"))])
    held.wait_partial()
    if why == "no git":
        meanwhile(project_dir, "six", "SIX-user")
    else:
        (project_dir / "blob.bin").write_bytes(b"\x00\x03user\x00")
    held.release()
    merge = card(client, cid)
    file = of(merge, path)
    assert file["state"] == "conflict" and file["whole"] is True and file["note"]
    if why == "no git":
        assert "git" in file["note"]  # why it is the whole file, said
    assert (
        client.post(
            f"/api/merges/{merge['id']}/approve",
            json={"choices": {path: "agent"}, "shown": seen(merge)},
        ).status_code
        == 200
    )
    wait_run(client, cid, run_id, timeout=LONG)
    if why == "no git":  # the agent's file, whole: as it is today
        assert lines(project_dir) == ["one", "TWO-agent", "three", "four", "five", "six", "seven"]
    else:
        assert (project_dir / "blob.bin").read_bytes() == bytes([0, 2, 65, 0])


@needs_git
def test_the_check_runs_on_the_joined_state_in_the_copy_before_anything_is_taken(
    make_client, wait_run, project_dir
):
    held = Gate()
    client, _pid, cid, run_id = start(
        make_client,
        project_dir,
        [
            step(edit("two", "TWO-agent")),
            own_test("TWO-agent", "SIX-user"),
            held.step(text("A done")),
        ],
        project=root_runs(f"{RUNS} -s"),  # (-s: what check.py prints is in its output)
    )
    held.wait_partial()
    meanwhile(project_dir, "six", "SIX-user")
    held.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    (merge,) = snap["merges"]
    check = merge["check"]
    # it passed: it saw the agent's line and the user's together - that is the joined state
    assert (check["state"], check["exit_code"]) == ("passed", 0), check
    assert check["command"] == f"{RUNS} -s {OWN}"
    where = next(line for line in check["output"].splitlines() if line.startswith("CWD="))[4:]
    assert not same(where.strip(), project_dir)  # in the copy, not the project
    assert merge["status"] == "applied"  # full auto: taken once it passed
    assert lines(project_dir)[1] == "TWO-agent" and lines(project_dir)[5] == "SIX-user"


@pytest.mark.parametrize(
    "path, mode, carded",
    [
        ("AGENTS.md", "full_auto", False),
        ("docs/CLAUDE.md", "full_auto", False),
        (".claude/settings.json", "full_auto", True),
        ("AGENTS.md", "auto_edit", True),
    ],
)
def test_a_copys_instruction_file_goes_in_at_full_auto_and_the_rest_still_waits(
    make_client, wait_run, project_dir, path, mode, carded
):
    """B-328 (K-fullauto-sorma 2.5 at Take in): a Coder's copy changing AGENTS.md at Full auto
    is taken in like any file; `.claude` (and every other standing name) still waits on the
    card, and below Full auto the instruction file does too."""
    client, _pid, cid, run_id = start(
        make_client, project_dir, [step(write(path, "x")), text("done")], permission_mode=mode
    )
    if not carded:
        snap = wait_run(client, cid, run_id, timeout=LONG)
        (merge,) = snap["merges"]
        assert merge["status"] == "applied" and of(merge, path)["state"] == "applied"
        assert (project_dir / path).read_text(encoding="utf-8") == "x"
        return
    merge = card(client, cid)
    assert "taken only on the user's word" in (of(merge, path)["note"] or "")
    assert not (project_dir / path).exists()
    assert client.post(f"/api/merges/{merge['id']}/reject").status_code == 200
    wait_run(client, cid, run_id, timeout=LONG)
    assert not (project_dir / path).exists()


def test_at_full_auto_a_failing_check_goes_back_to_the_lead_and_the_fix_is_taken_in(
    make_client, wait_run, project_dir
):
    """K-fullauto-sorma 2: told the check failed (with its output's end), the Lead has the Coder
    go on in its own copy (B-322); passing then, the work goes in with no card."""
    client, _pid, cid, run_id = start(
        make_client,
        project_dir,
        [
            step(write("a.txt", "A")),
            own_test("TWO"),
            text("A done"),
            step(edit("two", "TWO")),
            text("fixed"),
        ],
        project=root_runs(),
        lead=[
            step(call("spawn_agent", {"role": "Coder", "task": "do it"}, "s")),
            GO_ON,
            text("done"),
        ],
    )
    snap = wait_run(client, cid, run_id, timeout=LONG)
    told = next(t["result"] for t in snap["tool_calls"] if t["name"] == "spawn_agent")
    assert "did not pass" in told and "tell Coder to go on" in told and "CWD=" in told
    assert (project_dir / "a.txt").read_text(encoding="utf-8") == "A" and "TWO" in lines(
        project_dir
    )
    assert "applied" in [m["status"] for m in snap["merges"]]
    assert not [m for m in snap["merges"] if m["status"] in ("pending", "kept")]


def test_at_full_auto_a_check_that_keeps_failing_is_the_users_after_two_rounds(
    make_client, wait_run, project_dir
):
    client, _pid, cid, run_id = start(
        make_client,
        project_dir,
        [
            step(write("a.txt", "A")),
            own_test("NEVER-THERE"),
            text("A done"),
            text("tried"),
            text("tried again"),
        ],
        project=root_runs(),
        lead=[
            step(call("spawn_agent", {"role": "Coder", "task": "do it"}, "s")),
            GO_ON,
            step(call("message_agent", {"to": "Coder", "message": "fix it"}, "m2")),
            text("done"),
        ],
    )
    snap = until(
        client, cid, lambda s: "pending" in [m["status"] for m in s["merges"]], timeout=LONG
    )
    told = [
        t["result"] or ""
        for t in snap["tool_calls"]
        if t["name"] in ("spawn_agent", "message_agent")
    ]
    assert sum("did not pass" in said for said in told) == 2  # twice to the Lead, then the card
    merge = next(m for m in snap["merges"] if m["status"] == "pending")
    assert (merge["check"]["state"], merge["check"]["exit_code"]) == ("failed", 1)
    assert not (project_dir / "a.txt").exists()
    assert client.post(f"/api/merges/{merge['id']}/approve").status_code == 200
    wait_run(client, cid, run_id, timeout=LONG)
    assert (project_dir / "a.txt").read_text(encoding="utf-8") == "A"


def test_where_commands_are_asked_about_the_check_runs_before_the_card(
    make_client, wait_run, project_dir
):
    client, _pid, cid, run_id = start(
        make_client,
        project_dir,
        [step(write("AGENTS.md", "A")), own_test("one"), text("A done")],
        project=root_runs(),
        permission_mode="auto_edit",
    )
    merge = card(client, cid)
    snap = client.get(f"/api/conversations/{cid}").json()
    # B-355: the user's own check, in the copy, ran by itself before the card - nobody asked
    assert merge["check"]["state"] == "passed" and len(snap["commands"]) == 1
    # (slice 3b: Run the test - and its click, the page's own - is gone; nothing runs it again)
    assert merge["status"] == "pending" and not (project_dir / "AGENTS.md").exists()
    assert client.post(f"/api/merges/{merge['id']}/approve").status_code == 200
    wait_run(client, cid, run_id, timeout=LONG)
    assert (project_dir / "AGENTS.md").exists()


@pytest.mark.parametrize("mode", ["auto_edit"])
def test_koloni_asks_before_its_own_check_that_deletes_and_declined_it_is_said(
    make_client, wait_run, project_dir, mode
):
    client, _pid, cid, run_id = start(
        make_client,
        project_dir,
        [step(write("a.txt", "A")), own_test("one"), text("A done")],
        project=root_runs(HARMS),
        permission_mode=mode,
    )
    # B-355's check by itself asks first, with why; declined, it did not run - no failure.
    one, why = asked_command(client, cid)
    assert why == BASETEMP
    assert client.post(f"/api/commands/{one['id']}/reject").status_code == 200
    merge = card(client, cid)
    assert merge["check"]["state"] == "not_run"
    assert merge["check"]["note"] == f"not run: declined on its card - {BASETEMP}"
    # (slice 3b: the user's click that ran it after is gone; Take in adds it, said "not run")
    assert client.post(f"/api/merges/{merge['id']}/approve").status_code == 200
    wait_run(client, cid, run_id, timeout=LONG)
    assert (project_dir / "a.txt").exists()


def test_at_full_auto_a_check_declined_on_its_card_sends_no_work_back(
    make_client, wait_run, project_dir
):
    client, _pid, cid, run_id = start(
        make_client,
        project_dir,
        [step(write("a.txt", "A")), own_test("one"), text("A done")],
        project=root_runs(HARMS),
    )
    one, why = asked_command(client, cid)  # (once: no second card)
    assert why == BASETEMP
    assert client.post(f"/api/commands/{one['id']}/reject").status_code == 200
    merge = card(client, cid)  # (not taken unchecked: the user's card)
    assert merge["check"]["state"] == "not_run"
    assert client.app.state.runner._check_rounds.get(run_id, 0) == 0
    assert client.post(f"/api/merges/{merge['id']}/approve").status_code == 200
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert [c["status"] for c in snap["commands"]] == ["rejected"]
    spawned = next(t for t in snap["tool_calls"] if t["name"] == "spawn_agent")
    assert "did not pass" not in spawned["result"] and (project_dir / "a.txt").exists()


@needs_git
@pytest.mark.parametrize("case", ["the top of the repository", "not the top of the repository"])
def test_old_settings_with_git_commit_load(make_client, wait_run, tmp_path, case):
    """0.2.0: Save each sub-agent's work as a git commit is gone. An old row with it on: the app
    reads it, GET says nothing of it, and no commit is offered after a take-in - nor one made."""
    top = tmp_path / "repo"
    project_dir = top if case == "the top of the repository" else top / "part"
    project_dir.mkdir(parents=True)
    (project_dir / "hello.py").write_bytes(b"print('hi')\n")
    (project_dir / "lines.txt").write_bytes(LINES.encode())
    (project_dir / "check.py").write_bytes(CHECK.encode())
    repository(top)
    client, _pid, cid, run_id = start(
        make_client,
        project_dir,
        [step(write("AGENTS.md", "A")), text("A done")],
        permission_mode="auto_edit",
    )
    with client.app.state.session_factory() as session:
        app_settings(session).git_commit = True  # (as an old database keeps it: read by nothing)
        session.commit()
    got = client.get("/api/settings")
    assert got.status_code == 200 and "git_commit" not in got.json(), got.text
    merge = card(client, cid)
    assert client.post(f"/api/merges/{merge['id']}/approve").status_code == 200
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["merges"][0]["commit"] is None, snap["merges"][0]["commit"]
    assert (
        client.post(f"/api/merges/{merge['id']}/commit", json={"message": "take it"}).status_code
        == 409
    )
    assert git(top, "log", "--format=%s") == "as it was"


@needs_git
def test_a_new_file_git_ignores_is_a_row_not_offered_and_its_copy_is_not_kept(
    make_client, wait_run, project_dir, tmp_path
):
    # B-189 (live): a generated data/clean.csv in .gitignore was taken in, and two teams' clashed.
    from app.workspace import copies
    from tests.test_copy_scenarios import one

    (project_dir / ".gitignore").write_text("*.log" + chr(10), encoding="utf-8")
    repository(project_dir)
    client, _model, cid, run_id = one(
        make_client,
        project_dir,
        [step(write("run.log", "made")), step(write("a.py", "x = 1" + chr(10))), text("done")],
    )
    snap = wait_run(client, cid, run_id)
    assert (project_dir / "a.py").exists() and not (project_dir / "run.log").exists()
    ((merge,),) = [snap["merges"]]
    assert merge["status"] == "applied"
    assert {f["path"]: (f["state"], f["note"]) for f in merge["files"]}["run.log"] == (
        "left_out",
        copies.IGNORED,
    )
    # (Not kept: no copy waits for the user's word, nor is one left on disk.)
    assert not [m for m in snap["merges"] if m["status"] == "kept"]
    assert (
        not any(place.iterdir())
        if (place := copies.folder(client.app.state.settings.runtime_root)) and place.exists()
        else True
    )
    told = next(t["result"] for t in snap["tool_calls"] if t["name"] == "spawn_agent")
    assert f"run.log ({copies.IGNORED})" in told
