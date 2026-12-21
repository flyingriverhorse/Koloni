"""Native Copilot headless (slice 89c), its shells: a command in a shell it starts anew runs at the
project (k-copilot-cd), judged there as any line at Full auto (0.2.1: no command card); where its
shell is not known to start there, its line is judged with no folder known (its row's cwd None). (Moved out of tests/test_copilot_headless_scenarios.py, at its size.)"""

import pytest

import app.llm.model_native
from tests.conftest import scaled
from tests.test_claim_scenarios import git_project
from tests.test_claude_native import nothing_was_asked
from tests.test_codex_app_server_scenarios import watched
from tests.test_copilot_agent import copilot_native, start  # noqa: F401  (a fixture)
from tests.test_copilot_headless_scenarios import APPROVE, P4, REJECT, answers, judged, refused

# --- 13. A command in a shell it starts anew runs at the project (k-copilot-cd) ---------------
# (Copilot 1.0.67: a call that names no shellId gets a new shell at the session's folder.)

WORK_LINE = "cd w2; python a.py"
CONTROL = "cd w2; python b.py"  # (each test's control: from a new shell, it runs)
# (A version whose shell was measured, `model_native.SHELL_READ`, and that runs natively: its
# protocol-3 version measured, `cli_surface.json`.)
READ = "1.0.105"


def work_folder(project_dir):
    (project_dir / "w2").mkdir(parents=True)


def judged_but_control(client):
    """The judge, its "fine" for the control alone (a program it runs: judged, 0.2.1)."""
    return judged(client, {CONTROL: "fine"})


def control_ran(snap, judge, line):
    """The control ran from a new shell at the project's root, on the judge's fine; `line` was
    judged after it and refused."""
    assert [(c["command"], c["cwd"], c["status"]) for c in snap["commands"][:1]] == [
        (CONTROL, ".", "exited")
    ]
    assert judge.asked == [CONTROL, line]
    return refused(snap, line)


def judged_not_known(snap, judge):
    """WORK_LINE where its shell is not known to start at the project: its row's folder not known,
    and the judge asked."""
    (row,) = [c for c in snap["commands"] if c["command"] == WORK_LINE]
    assert row["cwd"] is None and WORK_LINE in judge.asked, judge.asked
    return row


@pytest.mark.parametrize(
    "args",
    [{}, {"description": "Run it", "mode": "sync", "initial_wait": 30, "detach": False}],
    ids=["its-command-alone", "as-a-model-calls-it"],
)
def test_at_full_auto_work_from_a_new_shell_runs_unasked(
    args,
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    work_folder(project_dir)
    client, provider = copilot_native(
        [{"shell": WORK_LINE, "args": args}, {"say": "ok"}], version=READ
    )
    statuses = watched(client)
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert answers(copilot_native) == [("shell", APPROVE)]
    nothing_was_asked(snap, statuses)
    assert [(c["command"], c["cwd"], c["status"]) for c in snap["commands"]] == [
        (WORK_LINE, ".", "exited")
    ]


@pytest.mark.judge
def test_a_new_shell_is_kolonis_own_word_never_one_copilot_or_its_model_sends(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    # (A "new_shell" in its request is not read, nor one in its model's arguments: a key not
    # known, its shell not known to be new - `_permit` writes KOLONİ's own last.)
    work_folder(project_dir)
    client, provider = copilot_native(
        [
            {
                "ask": {
                    "kind": "shell",
                    "fullCommandText": WORK_LINE,
                    "shellType": "powershell",
                    "new_shell": True,
                    "at_root": True,
                },
                "tool": "powershell",
                "args": {"command": WORK_LINE, "new_shell": True, "at_root": True},
            },
            {"say": "ok"},
        ],
        version=READ,
    )
    judge = judged(client)
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    judged_not_known(snap, judge)
    assert answers(copilot_native) == [("shell", REJECT)]


@pytest.mark.parametrize(
    "steps",
    [
        [{"shell": WORK_LINE, "args": {"shellId": "1"}}],
        [{"shell": "pytest -q", "args": {"shellId": "2"}}, {"shell": WORK_LINE}],
        [{"shell": WORK_LINE, "args": {"shell_id": "1"}}],
        [{"shell": WORK_LINE, "args": {"session": "1"}}],
        [{"shell": WORK_LINE, "start": "after"}],
        [{"shell": WORK_LINE, "start": "none"}],
        [{"shell": WORK_LINE, "parent": "call_x"}],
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
def test_where_its_shell_is_not_known_to_be_new_its_line_is_judged_with_no_folder(
    steps,
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    work_folder(project_dir)
    client, provider = copilot_native([{"shell": CONTROL}, *steps, {"say": "ok"}], version=READ)
    judge = judged(client, default="fine")
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    judged_not_known(snap, judge)
    # (its judge's "fine": the line runs too)
    assert answers(copilot_native) == [("shell", APPROVE)] * (len(steps) + 1)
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
    work_folder(project_dir)
    client, provider = copilot_native(
        [{"shell": CONTROL}, {"shell": line}, {"say": "ok"}], version=READ
    )
    judge = judged_but_control(client)
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    asked = control_ran(snap, judge, line)
    assert asked["cwd"] == "." and judge.facts[line], judge.facts
    assert answers(copilot_native) == [("shell", APPROVE), ("shell", REJECT)]


@pytest.mark.judge
@pytest.mark.parametrize("told", [{"version": "1.0.103"}, {}], ids=["an-earlier-one", "another"])
def test_on_a_copilot_whose_shell_was_not_read_its_line_is_judged_with_no_folder(
    told,
    copilot_native,
    wait_run,
    project_dir,
    monkeypatch,  # noqa: F811
):
    # (By its own `status.get`; one that does not say runs the old way, `test_cli_surface`.
    # Before the run its version is waited for, VERSION_SECONDS, a fake's start with it: at 1 s a
    # loaded CI runner went past it, ran the old way and was let run - three times in two days.)
    monkeypatch.setattr(app.llm.model_native, "VERSION_SECONDS", scaled(10.0))
    work_folder(project_dir)
    client, provider = copilot_native([{"shell": WORK_LINE}, {"say": "ok"}], **told)
    judge = judged(client)
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    judged_not_known(snap, judge)
    assert answers(copilot_native) == [("shell", REJECT)]


@pytest.mark.judge
@pytest.mark.parametrize(
    "told",
    [
        {"version": READ},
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
    # (Protocol 4: KOLONİ's prefix puts it at the worktree's root, judged there as a Claude Code
    # Bash's in its worktree - judged there, its "fine" runs it. Protocol 3: its own new shell was
    # read in the project only, so in a worktree where it runs is not known - judged with no folder
    # known, its "fine" runs it. K3a: the Coder works on a branch of a git project; where git holds none it works in the
    # project.)
    from tests.test_native_copies import LEAD, begin

    git_project(project_dir, monkeypatch)
    work_folder(project_dir)
    client, provider = copilot_native(
        [{"shell": WORK_LINE}, {"say": "ok"}], default_steps=LEAD, **told
    )
    judge = judged(client, default="fine")
    cid, run_id = begin(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    if told is P4:
        assert next(a for a in snap["agents"] if a["name"] == "Coder")["copy"]["state"] == "own"
        assert answers(copilot_native) == [("hook", APPROVE)] and judge.asked == [WORK_LINE]
        assert [(c["command"], c["cwd"]) for c in snap["commands"]] == [(WORK_LINE, ".")]
        return
    judged_not_known(snap, judge)
    assert answers(copilot_native) == [("shell", APPROVE)]
