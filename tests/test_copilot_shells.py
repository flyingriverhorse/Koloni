"""Native Copilot headless (slice 89c), its shells: a command in a shell it starts anew runs at the
project (k-copilot-cd), judged there as any line at Full auto (0.2.1: no command card); where its
shell is not known to start there, a line that works in the scratch may change `.koloni` and is not
run. (Moved out of tests/test_copilot_headless_scenarios.py, at its size.)"""

import pytest

import app.llm.model_native
from app.judge.risk_judge import NOT_RUN
from app.shell.command_facts import KOLONI_WRITE
from tests.conftest import scaled
from tests.test_claim_scenarios import git_project
from tests.test_claude_native import nothing_was_asked
from tests.test_codex_app_server_scenarios import watched
from tests.test_copilot_agent import copilot_native, start  # noqa: F401  (a fixture)
from tests.test_copilot_headless_scenarios import APPROVE, P4, REJECT, answers, judged, refused

# --- 13. A command in a shell it starts anew runs at the project (k-copilot-cd) ---------------
# (Copilot 1.0.67: a call that names no shellId gets a new shell at the session's folder.)

SCRATCH_LINE = "cd .koloni/tmp/w2; python a.py"
SCRATCH_DELETE = "Remove-Item -Recurse -Force .koloni/tmp/w2"
CONTROL = "cd .koloni/tmp/w2; python b.py"  # (each test's control: from a new shell, it runs)
# (A version whose shell was measured, `model_native.SHELL_READ`, and that runs natively: its
# protocol-3 version measured, `cli_surface.json`.)
READ = "1.0.105"


def scratch(project_dir):
    (project_dir / ".koloni" / "tmp" / "w2").mkdir(parents=True)


def judged_but_control(client):
    """The judge, its "fine" for the control alone (a program in the scratch: judged, 0.2.1)."""
    return judged(client, {CONTROL: "fine"})


def control_ran(snap, judge, line):
    """The control ran from a new shell at the project's root, on the judge's fine; `line` was
    judged after it and refused."""
    assert [(c["command"], c["cwd"], c["status"]) for c in snap["commands"][:1]] == [
        (CONTROL, ".", "exited")
    ]
    assert judge.asked == [CONTROL, line]
    return refused(snap, line)


def not_run_in_scratch(snap, judge):
    """SCRATCH_LINE where its shell is not known to start at the project: where its `cd` lands is
    not known. S3a: a line that stays in `.koloni/tmp` is no code limit - it goes to the judge like
    any line (the limit is being narrowed; today: NOT_RUN, KOLONI_WRITE, the judge never asked -
    each test that comes here is marked xfail until the merge flips it)."""
    (row,) = [c for c in snap["commands"] if c["command"] == SCRATCH_LINE]
    told = next(t for t in snap["tool_calls"] if t["id"] == row["tool_call_id"])["result"]
    assert told != NOT_RUN.format(why=KOLONI_WRITE), (row, told)
    assert row["cwd"] is None and SCRATCH_LINE in judge.asked, judge.asked
    return row


@pytest.mark.parametrize(
    "args",
    [{}, {"description": "Run it", "mode": "sync", "initial_wait": 30, "detach": False}],
    ids=["its-command-alone", "as-a-model-calls-it"],
)
def test_at_full_auto_work_in_the_scratch_from_a_new_shell_runs_unasked(
    args,
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    scratch(project_dir)
    client, provider = copilot_native(
        [{"shell": SCRATCH_LINE, "args": args}, {"say": "ok"}], version=READ
    )
    statuses = watched(client)
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert answers(copilot_native) == [("shell", APPROVE)]
    nothing_was_asked(snap, statuses)
    assert [(c["command"], c["cwd"], c["status"]) for c in snap["commands"]] == [
        (SCRATCH_LINE, ".", "exited")
    ]


@pytest.mark.judge
def test_from_a_new_shell_a_delete_in_the_scratch_is_still_judged(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    # (Never let by unjudged: 1.0.67 has no sandbox, and a junction a script makes there after
    # the look is followed by the delete - `commands.scratch_delete_only`.)
    scratch(project_dir)
    client, provider = copilot_native(
        [{"shell": CONTROL}, {"shell": SCRATCH_DELETE}, {"say": "ok"}], version=READ
    )
    judge = judged_but_control(client)
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    asked = control_ran(snap, judge, SCRATCH_DELETE)
    assert (asked["cwd"], asked["danger"]) == (".", "Deletes files or disks.")
    assert answers(copilot_native) == [("shell", APPROVE), ("shell", REJECT)]


@pytest.mark.xfail(strict=True, reason="S3a: .koloni/tmp is free - the limit is being narrowed")
@pytest.mark.judge
def test_a_new_shell_is_kolonis_own_word_never_one_copilot_or_its_model_sends(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    # S3a, should (flip at the merge): the line goes to the judge, told where it runs is not
    # known; its fine runs it (not here: risky, REJECT stays), its risky refuses it. Today: NOT_RUN, KOLONI_WRITE.
    # (A "new_shell" in its request is not read, nor one in its model's arguments: a key not
    # known, its shell not known to be new - `_permit` writes KOLONİ's own last.)
    scratch(project_dir)
    client, provider = copilot_native(
        [
            {
                "ask": {
                    "kind": "shell",
                    "fullCommandText": SCRATCH_LINE,
                    "shellType": "powershell",
                    "new_shell": True,
                    "at_root": True,
                },
                "tool": "powershell",
                "args": {"command": SCRATCH_LINE, "new_shell": True, "at_root": True},
            },
            {"say": "ok"},
        ],
        version=READ,
    )
    judge = judged(client)
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    asked = not_run_in_scratch(snap, judge)
    assert asked["danger"].startswith("Climbs out of .koloni/tmp")
    assert answers(copilot_native) == [("shell", REJECT)]


@pytest.mark.xfail(strict=True, reason="S3a: .koloni/tmp is free - the limit is being narrowed")
@pytest.mark.parametrize(
    "steps",
    [
        [{"shell": SCRATCH_LINE, "args": {"shellId": "1"}}],
        [{"shell": "pytest -q", "args": {"shellId": "2"}}, {"shell": SCRATCH_LINE}],
        [{"shell": SCRATCH_LINE, "args": {"shell_id": "1"}}],
        [{"shell": SCRATCH_LINE, "args": {"session": "1"}}],
        [{"shell": SCRATCH_LINE, "start": "after"}],
        [{"shell": SCRATCH_LINE, "start": "none"}],
        [{"shell": SCRATCH_LINE, "parent": "call_x"}],
    ],
    ids=[
        "names-its-shell",
        "an-earlier-call-named-one",
        "named-another-way",
        "a-key-not-known",
        "start-after-the-request",
        "no-start",
        "in-a-sub-agent",
    ],
)
@pytest.mark.judge
def test_where_its_shell_is_not_known_to_be_new_work_in_the_scratch_is_not_run(
    steps,
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    # S3a, should (flip at the merge): the line goes to the judge, told where it runs is not
    # known; its fine runs it (here its default fine: the last answer APPROVE, not REJECT), its risky refuses it. Today: NOT_RUN, KOLONI_WRITE.
    scratch(project_dir)
    client, provider = copilot_native([{"shell": CONTROL}, *steps, {"say": "ok"}], version=READ)
    judge = judged(client, default="fine")
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    asked = not_run_in_scratch(snap, judge)
    assert asked["danger"].startswith("Climbs out of .koloni/tmp")
    assert answers(copilot_native) == [("shell", APPROVE)] * len(steps) + [("shell", REJECT)]
    assert snap["commands"][0]["command"] == CONTROL and snap["commands"][0]["status"] == "exited"
    assert CONTROL in judge.asked


@pytest.mark.judge
@pytest.mark.parametrize(
    "line", ["cd ..; Remove-Item -Recurse x", "cd .claude; Set-Content settings.json x"]
)
def test_from_a_new_shell_a_cd_out_of_the_project_or_into_a_protected_folder_is_still_judged(
    line,
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    scratch(project_dir)
    client, provider = copilot_native(
        [{"shell": CONTROL}, {"shell": line}, {"say": "ok"}], version=READ
    )
    judge = judged_but_control(client)
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    asked = control_ran(snap, judge, line)
    assert asked["cwd"] == "." and judge.facts[line], judge.facts
    assert answers(copilot_native) == [("shell", APPROVE), ("shell", REJECT)]


@pytest.mark.xfail(strict=True, reason="S3a: .koloni/tmp is free - the limit is being narrowed")
@pytest.mark.judge
@pytest.mark.parametrize("told", [{"version": "1.0.103"}, {}], ids=["an-earlier-one", "another"])
def test_on_a_copilot_whose_shell_was_not_read_work_in_the_scratch_is_not_run(
    told,
    copilot_native,
    wait_run,
    project_dir,
    monkeypatch,  # noqa: F811
):
    # S3a, should (flip at the merge): the line goes to the judge, told where it runs is not
    # known; its fine runs it (not here: risky, REJECT stays; judge.asked == [] below goes), its risky refuses it. Today: NOT_RUN, KOLONI_WRITE.
    # (By its own `status.get`; one that does not say runs the old way, `test_cli_surface`.
    # Before the run its version is waited for, VERSION_SECONDS, a fake's start with it: at 1 s a
    # loaded CI runner went past it, ran the old way and was let run - three times in two days.)
    monkeypatch.setattr(app.llm.model_native, "VERSION_SECONDS", scaled(10.0))
    scratch(project_dir)
    client, provider = copilot_native([{"shell": SCRATCH_LINE}, {"say": "ok"}], **told)
    judge = judged(client)
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    asked = not_run_in_scratch(snap, judge)
    assert asked["danger"].startswith("Climbs out of .koloni/tmp")
    assert judge.asked == [] and answers(copilot_native) == [("shell", REJECT)]


@pytest.mark.judge
@pytest.mark.parametrize(
    "told",
    [
        pytest.param(
            {"version": READ},
            marks=pytest.mark.xfail(
                strict=True, reason="S3a: .koloni/tmp is free - the limit is being narrowed"
            ),
        ),
        P4,
    ],
    ids=["its-own-new-shell", "kolonis-prefix-at-its-hook"],
)
def test_in_a_working_copy_a_command_is_judged_at_its_root_only_where_kolonis_prefix_put_it(
    told,
    copilot_native,
    wait_run,
    project_dir,
    monkeypatch,  # noqa: F811
):
    # S3a, should (flip at the merge): the line goes to the judge, told where it runs is not
    # known; its fine runs it (protocol 3 here: its default fine, APPROVE, not REJECT), its risky refuses it. Today: NOT_RUN, KOLONI_WRITE.
    # (Protocol 4: KOLONİ's prefix puts it at the worktree's root, judged there as a Claude Code
    # Bash's in its worktree - judged there, its "fine" runs it. Protocol 3: its own new shell was
    # read in the project only, so in a worktree where it runs is not known - not run, KOLONİ's
    # limit. K3a: the Coder works on a branch of a git project; where git holds none it works in the
    # project.)
    from tests.test_native_copies import LEAD, begin

    git_project(project_dir, monkeypatch)
    scratch(project_dir)
    client, provider = copilot_native(
        [{"shell": SCRATCH_LINE}, {"say": "ok"}], default_steps=LEAD, **told
    )
    judge = judged(client, default="fine")
    cid, run_id = begin(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    if told is P4:
        assert next(a for a in snap["agents"] if a["name"] == "Coder")["copy"]["state"] == "own"
        assert answers(copilot_native) == [("hook", APPROVE)] and judge.asked == [SCRATCH_LINE]
        assert [(c["command"], c["cwd"]) for c in snap["commands"]] == [(SCRATCH_LINE, ".")]
        return
    asked = not_run_in_scratch(snap, judge)
    assert asked["danger"].startswith("Climbs out of .koloni/tmp")
    assert answers(copilot_native) == [("shell", REJECT)]
