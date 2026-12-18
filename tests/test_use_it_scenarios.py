"""Slice 3b-C: the "Use it?" card - the card of a test command the Orchestrator named, where today's
would offer Always run: Use it made it the user's own on the project map (no rule of the chat's),
Not this turned it down until another line is named. The card lived only below Full auto and went
with Auto-edit files in 0.2.1 (its tests with it); what stays is a line turned down before: no
reader runs it, and it is said. (0.2.0: the card came with run_checks' run.)"""

import pytest

from app.agent import found_mixin
from app.checked import proof, test_found
from app.db.models import Project
from app.llm.model_client import StepResult, ToolCallRequest
from tests.conftest import TERMINAL
from tests.fakes import ScriptedExecutor
from tests.keyed import OWN
from tests.test_agent_writes import write
from tests.test_backlog_auto import until
from tests.test_chat_flow import text
from tests.test_found_scenarios import PYTEST, names, project
from tests.test_proof_end_scenarios import PASS, asked

pytestmark = pytest.mark.no_po  # (the Scout's own request would take a scripted step)

TURNED = proof.NOT_RUN.format(why=found_mixin.TURNED_DOWN.format(command=PYTEST, where=""))
ONE_TURN = [write("a.py", "x = 1\n"), asked(), text("done")]
TWO_TURNS = [*ONE_TURN, write("a.py", "x = 2\n", "w2"), asked("k2"), text("done")]


def named_here(client, project_dir, folder=".", command=PYTEST, **more) -> str:
    """The project of `project_dir`, where the Orchestrator named `command` for `folder`."""
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    with client.app.state.session_factory() as session:
        one = {"command": command, "from": "orchestrator", "at": "x", **more}
        session.get_one(Project, pid).tests_found = {folder: one}
        session.commit()
    return pid


def chat(client, project_dir, mode="full_auto") -> str:
    """A chat of the project at `mode`, its Lead writing itself."""
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    level = {"permission_mode": mode, "lead_hands_code": False}
    assert client.patch(f"/api/conversations/{cid}", json=level, headers=OWN).status_code == 200
    return cid


def say(client, cid, content="fix the greeting") -> str:
    """A message from the app's own page, as the page sends it: its turn's id."""
    sent = client.post(f"/api/conversations/{cid}/messages", json={"content": content}, headers=OWN)
    assert sent.status_code in (200, 201), sent.text
    return sent.json()["run"]["id"]


def taken(client, snap) -> None:
    """Every change the turn asks for (Ask), taken: the end's own card comes after."""
    for change in (c for c in snap["file_changes"] if c["status"] == "proposed"):
        client.post(f"/api/file-changes/{change['id']}/approve", headers=OWN)


def through(client, cid, run_id) -> dict:
    """The turn to its end - asking no command on the way."""

    def ended():
        snap = client.get(f"/api/conversations/{cid}").json()
        assert not [c for c in snap["commands"] if c["status"] == "proposed"], snap["commands"]
        taken(client, snap)
        return (
            snap
            if next(r for r in snap["runs"] if r["id"] == run_id)["status"] in TERMINAL
            else None
        )

    return until(ended)


def rows_of(snap, run_id) -> list[tuple[str, str]]:
    (rows,) = [
        m["checked"] for m in snap["messages"] if m["role"] == "checked" and m["run_id"] == run_id
    ]
    return [(row["text"], row["state"]) for row in rows if row["kind"] == "tests"]


# --- Not this --------------------------------------------------------------------------------


def test_a_part_turned_down_beside_your_passing_command_keeps_the_checks_not_complete(
    make_client, project_dir
):
    # (its folder is no part "none of the runs is for": no note, no question about it - and the
    # turned-down row keeps the pass from green)
    (project_dir / "web").mkdir()
    (project_dir / "web" / "package.json").write_text("{}", encoding="utf-8")
    checks = StepResult("", [ToolCallRequest("k1", "run_checks", "{}")], 1, 1)
    executor = ScriptedExecutor([PASS, PASS])
    client, model = make_client([TWO_TURNS[0], checks, text("done")], executor=executor)
    pid = named_here(client, project_dir, "web", "npm test", refused=True)
    mine = {"path": "./", "command": "python check.py"}
    assert client.put(f"/api/projects/{pid}/map/test", json=mine, headers=OWN).status_code == 200
    cid = chat(client, project_dir)
    run_id = say(client, cid)
    snap = through(client, cid, run_id)
    turned = found_mixin.TURNED_DOWN.format(command="npm test", where=" in web/")
    rows = rows_of(snap, run_id)
    assert sorted(state for _text, state in rows) == ["not_run", "passed"], rows
    assert (proof.NOT_RUN.format(why=turned), "not_run") in rows, rows  # (and no part's note)
    (answer,) = [c["result"] for c in snap["tool_calls"] if c["name"] == "run_checks"]
    assert answer.startswith("CHECKS: not complete"), answer
    assert [one for one, _cwd in executor.started] == ["python check.py"], executor.started
    assert len(model.calls) == 3


def test_a_part_turned_down_leaves_the_other_parts_said(make_client, project_dir):
    # (review of 3b-C: with web/'s line turned down and nothing run, api/ - no command of any kind
    # - was said no more; web/ itself is no part "none of the runs is for")
    for part in ("web", "api"):
        (project_dir / part).mkdir()
        (project_dir / part / "package.json").write_text("{}", encoding="utf-8")
    client, _model = make_client(ONE_TURN)
    named_here(client, project_dir, "web", "npm test", refused=True)
    cid = chat(client, project_dir)
    run_id = say(client, cid)
    rows = rows_of(through(client, cid, run_id), run_id)
    turned = found_mixin.TURNED_DOWN.format(command="npm test", where=" in web/")
    note = found_mixin.NO_PART_COMMAND.format(part="api/")
    assert sorted(rows) == sorted([(proof.NOT_RUN.format(why=turned), "not_run"), (note, "note")])


def test_the_same_line_named_again_stays_turned_down_and_another_runs(make_client, project_dir):
    # (0.2.1: the other line runs with no card at Full auto - its "Use it?" went with Auto-edit)
    other = "python -m pytest -q tests"
    executor = ScriptedExecutor([PASS, PASS])
    client, _model = make_client(
        [
            write("a.py", "x = 1\n"),
            names([{"command": PYTEST}]),
            text("done"),
            write("a.py", "x = 2\n", "w2"),
            names([{"command": other}], "k2"),
            text("done"),
        ],
        executor=executor,
    )
    named_here(client, project_dir, refused=True)
    cid = chat(client, project_dir)
    first = say(client, cid)
    snap = through(client, cid, first)
    (answer,) = [c["result"] for c in snap["tool_calls"] if c["name"] == "run_checks"]
    # (no "or none": the Orchestrator's "no tests" never replaces a line turned down - Forget it)
    said = (
        'Not taken as a test command: "python -m pytest -q" - the user turned it down on its card'
    )
    assert f"{said} (Not this): name another" in answer and "or none" not in answer, answer
    assert project(client, project_dir)["tests_found"]["."]["refused"] is True
    assert executor.started == [] and rows_of(snap, first) == [(TURNED, "not_run")]
    second = say(client, cid, "more")
    through(client, cid, second)
    kept = project(client, project_dir)["tests_found"]["."]
    assert kept["command"] == other and "refused" not in kept, kept


def test_forget_it_forgets_a_refusal(make_client, project_dir):
    client, _model = make_client(ONE_TURN, executor=ScriptedExecutor([]))
    pid = named_here(client, project_dir, refused=True)
    forgot = client.patch(f"/api/projects/{pid}", json={"forget_tests_found": True}, headers=OWN)
    assert forgot.status_code == 200 and project(client, project_dir)["tests_found"] == {}
    cid = chat(client, project_dir)
    run_id = say(client, cid)
    assert rows_of(through(client, cid, run_id), run_id) == [(proof.NO_COMMAND, "not_run")]


def test_a_run_refused_before_its_card_leaves_no_use_it_entry(
    make_client, project_dir, monkeypatch
):
    # (review of 3b-C: `_run_in_copy` refused it before `commands.run` - a place kept out, say)
    from app.agent.ctx import _GateRefused

    client, _model = make_client(ONE_TURN, executor=ScriptedExecutor([]))
    runner = client.app.state.runner

    async def refused(*_args, **_more):
        raise _GateRefused("a place you kept out")

    monkeypatch.setattr(runner, "_run_in_copy", refused)
    named_here(client, project_dir)
    cid = chat(client, project_dir)
    run_id = say(client, cid)
    rows = rows_of(through(client, cid, run_id), run_id)
    assert rows == [(proof.NOT_RUN.format(why="a place you kept out"), "not_run")], rows


# --- everywhere else: today's card --------------------------------------------------------------


def test_a_turned_down_entry_is_in_no_list_of_test_runs(tmp_path):
    # (the one list every reader calls: the end pass, Take in's check, try together, the
    # Reviewer, R3, a job, Full auto)
    (tmp_path / "web").mkdir()
    entry = {"from": "orchestrator", "at": "x"}
    project = Project(
        name="p",
        root_path=str(tmp_path),
        tests_found={
            ".": {**entry, "command": PYTEST, "refused": True},
            "web": {**entry, "command": "npm test"},
        },
        test_commands={},
        ci_commands={},
    )
    for also in ("", "empty", "own"):
        runs = proof.test_runs(project, None, (), also)
        assert [(run.command, run.cwd) for run in runs] == [("npm test", "web")], also
    assert list(test_found.saved(project.tests_found, False, refused=True)) == ["."]
    assert list(test_found.saved(project.tests_found, True, refused=True)) == []  # (root off)
