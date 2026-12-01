"""Slice 3b-C: the "Use it?" card - the card of a test command the Orchestrator named, where today's
would offer Always run: Use it makes it the user's own on the project map (no rule of the chat's),
Not this - the user's own click on it alone - turns it down until another line is named. No reader
runs a line turned down, nobody asks about it again, and nothing but the app's own page answers
the card. Everywhere else the card is today's."""

import pytest
from sqlalchemy import select

from app.agent import found_mixin
from app.checked import proof, test_found
from app.db.models import AllowedCommand, Command, Project
from app.llm.model_client import StepResult, ToolCallRequest
from app.shell import cards
from app.shell.commands import suggest_prefix
from tests.conftest import TERMINAL, scaled
from tests.fakes import Script, ScriptedExecutor
from tests.keyed import NO_ORIGIN, OWN
from tests.test_agent_writes import write
from tests.test_backlog_auto import until
from tests.test_chat_flow import text
from tests.test_found_scenarios import PYTEST, QUESTION, asks, names, project  # noqa: F401
from tests.test_proof_end_scenarios import PASS

pytestmark = pytest.mark.no_po  # (the Scout's own request would take a scripted step)

TURNED = proof.NOT_RUN.format(why=found_mixin.TURNED_DOWN.format(command=PYTEST, where=""))
TWO_TURNS = [write("a.py", "x = 1\n"), text("done"), write("a.py", "x = 2\n", "w2"), text("done")]


def named_here(client, project_dir, folder=".", command=PYTEST, **more) -> str:
    """The project of `project_dir`, where the Orchestrator named `command` for `folder`."""
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    with client.app.state.session_factory() as session:
        one = {"command": command, "from": "orchestrator", "at": "x", **more}
        session.get_one(Project, pid).tests_found = {folder: one}
        session.commit()
    return pid


def chat(client, project_dir, mode="auto_edit") -> str:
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


def the_card(client, cid) -> dict:
    """The one command card the turn waits on, once it does."""

    def asked():
        snap = client.get(f"/api/conversations/{cid}").json()
        taken(client, snap)
        return [c for c in snap["commands"] if c["status"] == "proposed"]

    (card,) = until(asked)
    return card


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


def reason_of(client, command_id) -> str | None:
    with client.app.state.session_factory() as session:
        return session.get_one(Command, command_id).asked_reason


def asked_ever(model) -> bool:
    """Whether the Orchestrator was asked which command runs the tests (slice 3a)."""
    return any(QUESTION in str(m["content"]) for one in model.calls for m in one)


# --- the card, and Use it ------------------------------------------------------------------------


@pytest.mark.parametrize("mode", ["ask", "auto_edit"])
def test_use_it_makes_the_named_line_yours_with_no_rule_and_the_next_turn_asks_nothing(
    make_client, project_dir, mode
):
    # (no count in its output: green only as the user's own - slice 1)
    executor = ScriptedExecutor([Script(["all good\n"]), PASS])
    client, _model = make_client(TWO_TURNS, executor=executor)
    named_here(client, project_dir)
    cid = chat(client, project_dir, mode)
    first = say(client, cid)
    card = the_card(client, cid)
    shown = (card["command"], card["use_it"], card["suggested_prefix"], card["danger"])
    assert shown == (PYTEST, True, "", ""), card
    assert reason_of(client, card["id"]) == cards.USE_IT
    # (no Decided for you: nothing judged it)
    assert client.post(f"/api/commands/{card['id']}/seen", headers=OWN).status_code == 404
    used = client.post(f"/api/commands/{card['id']}/approve", json={"remember": True}, headers=OWN)
    assert used.status_code == 200, used.text
    ((said, state),) = rows_of(through(client, cid, first), first)
    assert state == "passed" and test_found.NO_COUNT not in said, said  # (yours in this pass)
    seen = project(client, project_dir)
    assert (seen["test_commands"], seen["tests_found"]) == ({"./": PYTEST}, {}), seen
    with client.app.state.session_factory() as session:
        assert session.scalars(select(AllowedCommand)).all() == []  # (no rule of the chat's)
    second = say(client, cid, "more")
    ((_said, state),) = rows_of(through(client, cid, second), second)
    assert state == "passed" and len(executor.started) == 2, executor.started


def test_use_it_in_a_part_puts_the_line_on_that_part(make_client, project_dir):
    (project_dir / "web").mkdir()
    (project_dir / "web" / "package.json").write_text("{}", encoding="utf-8")
    client, _model = make_client(TWO_TURNS[:2], executor=ScriptedExecutor([PASS]))
    named_here(client, project_dir, "web", "npm test")
    cid = chat(client, project_dir)
    first = say(client, cid)
    card = the_card(client, cid)
    assert (card["command"], card["cwd"], card["use_it"]) == ("npm test", "web", True), card
    client.post(f"/api/commands/{card['id']}/approve", json={"remember": True}, headers=OWN)
    through(client, cid, first)
    seen = project(client, project_dir)
    assert (seen["test_commands"], seen["tests_found"]) == ({"web/": "npm test"}, {}), seen


# --- Not this --------------------------------------------------------------------------------


def test_not_this_turns_it_down_and_no_later_turn_runs_or_asks_it(make_client, project_dir, asks):
    executor = ScriptedExecutor([])
    client, model = make_client(TWO_TURNS, executor=executor)
    named_here(client, project_dir)
    cid = chat(client, project_dir)
    first = say(client, cid)
    card = the_card(client, cid)
    assert client.post(f"/api/commands/{card['id']}/reject", headers=OWN).status_code == 200
    assert rows_of(through(client, cid, first), first) == [(TURNED, "not_run")]
    kept = project(client, project_dir)["tests_found"]["."]
    assert (kept["command"], kept["refused"]) == (PYTEST, True), kept
    second = say(client, cid, "more")
    # (one row, never green, not the kept "no tests"; no card, no run, no question)
    assert rows_of(through(client, cid, second), second) == [(TURNED, "not_run")]
    assert executor.started == [] and len(model.calls) == 4 and not asked_ever(model)


def test_a_part_turned_down_beside_your_passing_command_keeps_the_checks_not_complete(
    make_client, project_dir, asks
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
    assert len(model.calls) == 3 and not asked_ever(model)


def test_a_part_turned_down_leaves_the_other_parts_asked_about(make_client, project_dir, asks):
    # (review of 3b-C: with web/'s line turned down and nothing run, api/ - no command of any kind
    # - was said and asked about no more; web/ itself is never asked about)
    for part in ("web", "api"):
        (project_dir / part).mkdir()
        (project_dir / part / "package.json").write_text("{}", encoding="utf-8")
    client, model = make_client([*TWO_TURNS[:2], text("I could not find one.")])
    named_here(client, project_dir, "web", "npm test", refused=True)
    cid = chat(client, project_dir)
    run_id = say(client, cid)
    rows = rows_of(through(client, cid, run_id), run_id)
    turned = found_mixin.TURNED_DOWN.format(command="npm test", where=" in web/")
    note = found_mixin.NO_PART_COMMAND.format(part="api/")
    assert sorted(rows) == sorted([(proof.NOT_RUN.format(why=turned), "not_run"), (note, "note")])
    told = [str(m["content"]) for one in model.calls for m in one if m["role"] == "user"]
    asked = found_mixin.NAME_PARTS.format(parts="api/", how=found_mixin.HOW_TOOL)
    assert asked in told and not asked_ever(model), told[-1]
    assert len(model.calls) == 3, model.calls[-1]


def test_the_same_line_named_again_stays_turned_down_and_another_asks_once_more(
    make_client, project_dir
):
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
    card = the_card(client, cid)
    assert (card["command"], card["use_it"]) == (other, True), card
    once = client.post(f"/api/commands/{card['id']}/approve", json={"remember": False}, headers=OWN)
    assert once.status_code == 200, once.text
    through(client, cid, second)
    kept = project(client, project_dir)["tests_found"]["."]
    assert kept["command"] == other and "refused" not in kept, kept


def test_forget_it_forgets_a_refusal_and_the_orchestrator_is_asked_again(
    make_client, project_dir, asks
):
    client, model = make_client(
        [*TWO_TURNS[:2], text("I could not find one.")], executor=ScriptedExecutor([])
    )
    pid = named_here(client, project_dir, refused=True)
    forgot = client.patch(f"/api/projects/{pid}", json={"forget_tests_found": True}, headers=OWN)
    assert forgot.status_code == 200 and project(client, project_dir)["tests_found"] == {}
    cid = chat(client, project_dir)
    run_id = say(client, cid)
    assert rows_of(through(client, cid, run_id), run_id) == [(found_mixin.NAMED_NOTHING, "not_run")]
    assert asked_ever(model)


def used_seen(monkeypatch, runner) -> list[str]:
    """The calls whose card `_used` read (what the user said on it), as it reads them."""
    seen, real = [], runner._used

    def used(ctx, held, run, call_id):
        seen.append(call_id)
        return real(ctx, held, run, call_id)

    monkeypatch.setattr(runner, "_used", used)
    return seen


@pytest.mark.parametrize("how", ["stopped", "not_from_the_page", "away", "koloni_no"])
def test_a_card_closed_any_other_way_than_the_users_click_marks_nothing(
    make_client, wait_run, project_dir, monkeypatch, how
):
    # (Review Focus 5: no model answers this card - the turn stopped with it open, a request that
    # does not come from the app's own page (an agent's command against its address), the user
    # gone away - the Lead answers for them what it may: never a command's card -, a no of
    # KOLONİ's own that reaches the end pass as the user's would. Each reaches `_used`, which
    # reads the card - a stop too: there it keeps what the user did say)
    client, _model = make_client(TWO_TURNS[:2], executor=ScriptedExecutor([]))
    seen = used_seen(monkeypatch, client.app.state.runner)
    named_here(client, project_dir)
    cid = chat(client, project_dir)
    run_id = say(client, cid)
    card = the_card(client, cid)
    if how == "not_from_the_page":
        for origin in (NO_ORIGIN, {"Origin": "http://localhost:3000"}):
            for answer, body in (("reject", None), ("approve", {"remember": True})):
                sent = client.post(
                    f"/api/commands/{card['id']}/{answer}", json=body, headers=origin
                )
                assert sent.status_code == 403, sent.text
    if how == "away":
        client.portal.call(client.app.state.runner.away_now, cid)
        still = client.get(f"/api/conversations/{cid}").json()["commands"]
        assert [c["status"] for c in still if c["id"] == card["id"]] == ["proposed"], still
    if how == "koloni_no":  # (as Stop all turns down a server's card: no page answered it)
        assert client.portal.call(client.app.state.runner.commands.decide, card["id"], "reject")
    else:
        assert client.post(f"/api/runs/{run_id}/cancel").status_code == 202
    wait_run(client, cid, run_id)
    with client.app.state.session_factory() as session:
        row = session.get_one(Command, card["id"])
        assert (row.status, row.decided_at) == ("rejected", None)  # (KOLONİ's no, not yours)
    assert seen == [card["tool_call_id"]], seen
    kept = project(client, project_dir)
    assert kept["tests_found"] == {".": {"command": PYTEST, "from": "orchestrator", "at": "x"}}
    assert kept["test_commands"] == {}


@pytest.mark.parametrize("answer", ["approve", "reject"])
def test_a_stop_after_the_users_answer_keeps_it(
    make_client, wait_run, project_dir, monkeypatch, answer
):
    # (review of 3b-C: Use it, then Stop while its run goes on - or Not this, then a Stop before the
    # pass read it: the answer was lost, and the card came back)
    import asyncio
    import threading

    client, _model = make_client(TWO_TURNS[:2], executor=ScriptedExecutor([PASS]))
    runner, reached = client.app.state.runner, threading.Event()
    real = runner.commands.run

    async def run_then_wait(*args, **more):
        said = await real(*args, **more)
        reached.set()
        await asyncio.Event().wait()  # (the turn is stopped here, after the user's answer)
        return said

    monkeypatch.setattr(runner.commands, "run", run_then_wait)
    named_here(client, project_dir)
    cid = chat(client, project_dir)
    run_id = say(client, cid)
    card = the_card(client, cid)
    body = {"remember": True} if answer == "approve" else None
    sent = client.post(f"/api/commands/{card['id']}/{answer}", json=body, headers=OWN)
    assert sent.status_code == 200, sent.text
    assert reached.wait(scaled(20)), "the run never came back"
    assert client.post(f"/api/runs/{run_id}/cancel").status_code == 202
    wait_run(client, cid, run_id)
    kept = project(client, project_dir)
    if answer == "approve":
        assert (kept["test_commands"], kept["tests_found"]) == ({"./": PYTEST}, {}), kept
    else:
        assert kept["tests_found"]["."]["refused"] is True and kept["test_commands"] == {}, kept


def test_a_run_refused_before_its_card_leaves_no_use_it_entry(
    make_client, project_dir, monkeypatch
):
    # (review of 3b-C: `_run_in_copy` refused it before `commands.run` - a place kept out, say)
    from app.agent.ctx import _GateRefused

    client, _model = make_client(TWO_TURNS[:2], executor=ScriptedExecutor([]))
    runner = client.app.state.runner

    async def refused(*_args, **_more):
        raise _GateRefused("a place you kept out")

    monkeypatch.setattr(runner, "_run_in_copy", refused)
    named_here(client, project_dir)
    cid = chat(client, project_dir)
    run_id = say(client, cid)
    rows = rows_of(through(client, cid, run_id), run_id)
    assert rows == [(proof.NOT_RUN.format(why="a place you kept out"), "not_run")], rows
    assert runner.commands.use_it == {}


# --- everywhere else: today's card --------------------------------------------------------------


@pytest.mark.parametrize(
    ("command", "folder"),
    [
        (PYTEST, "lib"),  # (a folder the map has no part for)
        (f"{PYTEST} && echo done", "."),  # (a line no rule could cover: no Always run today)
    ],
)
def test_where_the_map_has_no_part_or_no_rule_could_cover_it_the_card_is_todays(
    make_client, project_dir, command, folder
):
    (project_dir / "lib").mkdir()
    client, _model = make_client(TWO_TURNS[:2], executor=ScriptedExecutor([]))
    named_here(client, project_dir, folder, command)
    cid = chat(client, project_dir)
    run_id = say(client, cid)
    card = the_card(client, cid)
    shown = (card["use_it"], card["suggested_prefix"], reason_of(client, card["id"]))
    assert shown == (False, suggest_prefix(command), "rule"), card
    assert client.post(f"/api/commands/{card['id']}/reject", headers=OWN).status_code == 200
    through(client, cid, run_id)
    assert "refused" not in project(client, project_dir)["tests_found"][folder]  # (Reject: kept)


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
