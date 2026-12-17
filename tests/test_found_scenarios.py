"""The test command the Orchestrator named (slice 3a; since slice 3b the only one KOLONİ keeps): kept
with the project, forgotten from the app's own page; a named line's card - Always makes it yours,
Run once keeps it named. (0.2.0: no answer's end asks for one - run_checks' `tests` names it.
0.2.1: at Full auto its card is the judge's, where Always is not said.)"""

import json

import pytest

from app.agent import found_mixin
from app.checked import proof
from app.db.models import Project
from app.llm.model_client import StepResult, ToolCallRequest
from tests.conftest import named
from tests.fakes import ScriptedExecutor
from tests.test_agent_writes import write
from tests.test_chat_flow import text
from tests.test_judge_scenarios import judging  # noqa: F401  (a fixture)
from tests.test_proof_end_scenarios import (
    OWN,
    PASS,
    asked,
    begin,
    checked,
    failing,
    run,
    texts,
)

pytestmark = pytest.mark.no_po  # (the Scout's own request would take a scripted step)


def project(client, project_dir) -> dict:
    return next(p for p in client.get("/api/projects").json() if p["root_path"] == str(project_dir))


def again(client, cid, wait_run, content="more"):
    posted = client.post(f"/api/conversations/{cid}/messages", json={"content": content}).json()
    snap = wait_run(client, cid, posted["run"]["id"])
    return [
        m["checked"]
        for m in snap["messages"]
        if m["role"] == "checked" and m["run_id"] == posted["run"]["id"]
    ][0]


def test_what_koloni_kept_can_be_forgotten_from_the_apps_own_page(client, project_dir):
    pid = named(client, project_dir, "pytest")
    assert (
        client.patch(
            f"/api/projects/{pid}", json={"forget_tests_found": True}, headers={"Origin": None}
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/projects/{pid}", json={"forget_tests_found": True}, headers=OWN
        ).status_code
        == 200
    )
    seen = next(p for p in client.get("/api/projects").json() if p["id"] == pid)
    assert seen["tests_found"] == {}


def test_forget_it_tells_each_chat_of_the_project_as_a_save_does(client, project_dir, monkeypatch):
    # (Every page with a chat of the project reads it again: Settings there drops the line.)
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cids = {client.post(f"/api/projects/{pid}/conversations").json()["id"] for _ in range(2)}
    sent = []
    monkeypatch.setattr(
        client.app.state.bus,
        "emit_transient",
        lambda cid, type, payload: sent.append((cid, type, payload)),
    )
    assert (
        client.patch(
            f"/api/projects/{pid}", json={"measure_command": "score"}, headers=OWN
        ).status_code
        == 200
    )
    assert sent == []  # (another setting: the page that set it has it)
    assert (
        client.patch(
            f"/api/projects/{pid}", json={"forget_tests_found": True}, headers=OWN
        ).status_code
        == 200
    )
    assert sorted(sent) == sorted((cid, "project.changed", {"project_id": pid}) for cid in cids)


def asked_for(client, cid):
    from tests.test_agent_writes import wait_status

    snap = wait_status(client, cid, "waiting_approval")
    return [c for c in snap["commands"] if c["status"] == "proposed"]


def test_an_agents_basetemp_outside_waits_on_its_card(make_client, wait_run, project_dir):
    # (K-okuyucu-3: pytest empties the folder given as --basetemp - outside the project it is a
    # delete, asked at every level, Full auto too.)
    from app.shell.commands import BASETEMP
    from tests.test_agent_writes import wait_status

    line = "python -m pytest --basetemp=../outside"
    client, _model = make_client(
        [write("a.py", "x = 1\n"), run(line), text("done")], executor=ScriptedExecutor([PASS, PASS])
    )
    cid, run_id = begin(client, project_dir)
    snap = wait_status(client, cid, "waiting_approval")
    (card,) = [c for c in snap["commands"] if c["status"] == "proposed"]
    (call,) = [c for c in snap["tool_calls"] if c["id"] == card["tool_call_id"]]
    assert card["command"] == line and BASETEMP in (call["why_asked"] or ""), (card, call)
    assert (
        client.post(
            f"/api/commands/{card['id']}/approve", json={"remember": False}, headers=OWN
        ).status_code
        == 200
    )
    snap = wait_run(client, cid, run_id)
    assert [c["status"] for c in snap["commands"] if c["command"] == line] == ["exited"]


def two_parts(project_dir) -> None:
    """web/ and api/, each a part of the map by its marker file."""
    for part, marker in (("web", "package.json"), ("api", "pom.xml")):
        (project_dir / part).mkdir()
        (project_dir / part / marker).write_text("{}", encoding="utf-8")


def test_a_part_none_of_the_runs_is_for_is_said_and_the_pass_stays_green(
    make_client, wait_run, project_dir
):
    # (slice 3b: its guess gone, a part's tests stop running - said as a note, never in silence;
    # the other part's counted pass is green all the same)
    two_parts(project_dir)
    client, _model = make_client(
        [write("web/a.js", "x\n"), asked(), text("done")], executor=ScriptedExecutor([PASS, PASS])
    )
    cid, run_id = begin(client, project_dir, parts={"web/": "npm test"})
    snap = wait_run(client, cid, run_id)
    (answer,) = [c["result"] for c in snap["tool_calls"] if c["name"] == "run_checks"]
    said = found_mixin.NO_PART_COMMAND.format(part="api/")
    assert answer.startswith("CHECKS: green\n") and said in answer, answer
    assert texts(snap).count(said) == 1, texts(snap)


def test_run_checks_runs_your_command_where_the_turns_map_is_not_made(client, project_dir):
    # (review of slice 3b part A: where the turn's map could not be made, `_map_made` None, the
    # user's map commands were not run and the Orchestrator was asked - the one list reads them
    # without the map, `proof.test_runs`)
    from types import SimpleNamespace

    from app.agent.proof_mixin import Proof

    two_parts(project_dir)
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    with client.app.state.session_factory() as session:
        session.get_one(Project, pid).test_commands = {"web/": "npm test", "api/": ""}
        session.commit()
    held, ctx = Proof(), SimpleNamespace(cid=cid, run_id="none")
    runs = client.portal.call(client.app.state.runner._runs_found, ctx, held, None)
    assert runs == [proof.TestRun("npm test", "web", True)], held.rows
    assert held.named_asked is None and held.rows == [], held.rows


def test_a_part_you_set_to_no_test_is_not_said(make_client, wait_run, project_dir):
    two_parts(project_dir)
    client, _model = make_client(
        [write("web/a.js", "x\n"), asked(), text("done")], executor=ScriptedExecutor([PASS])
    )
    cid, run_id = begin(client, project_dir, parts={"web/": "npm test", "api/": ""})
    rows = texts(wait_run(client, cid, run_id))
    assert rows and not any(one.startswith("No test command for") for one in rows), rows


PYTEST = "python -m pytest -q"


def names(tests, id="k1"):
    return StepResult("", [ToolCallRequest(id, "run_checks", json.dumps({"tests": tests}))], 1, 1)


def test_a_users_map_command_set_later_wins_over_no_tests(make_client, wait_run, project_dir):
    # (Review Focus 5: no Forget it needed - the user's own command stands in its folder)
    executor = ScriptedExecutor([PASS])
    client, _model = make_client(
        [write("a.py", "x = 1\n"), asked(), text("done")], executor=executor
    )
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    with client.app.state.session_factory() as session:
        none = {"command": "", "from": "orchestrator", "at": "x"}
        session.get_one(Project, pid).tests_found = {".": none}
        session.commit()
    cid, run_id = begin(client, project_dir, check_command="python check.py")
    snap = wait_run(client, cid, run_id)
    assert [command for command, _cwd in executor.started] == ["python check.py"]
    assert found_mixin.NAMED_NONE not in texts(snap), texts(snap)


# --- slice 3a: a named command's card - Always makes it yours, Run once keeps it named ---------


def named_project(client, project_dir, line=PYTEST) -> str:
    """The project of `project_dir`, where the Orchestrator named `line`."""
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    with client.app.state.session_factory() as session:
        named = {"command": line, "from": "orchestrator", "at": "x"}
        session.get(Project, pid).tests_found = {".": named}
        session.commit()
    return pid


def decided(client, cid, decision, line=PYTEST, **body):
    """The one card of the chat, decided from the app's own page."""
    (card,) = asked_for(client, cid)
    assert card["command"] == line, card
    said = client.post(f"/api/commands/{card['id']}/{decision}", json=body, headers=OWN)
    assert said.status_code == 200, said.text


# At Full auto a named line runs unasked where it is harmless (`python -m pytest -q`); one the judge
# is asked about (`make test`) and finds "risky" is a card where the user said Ask me (Always is
# not said there: test_full_auto_judge_asks).
MAKE = "make test"
RISKY = text(json.dumps({"verdict": "risky", "why": "It runs the tests."}), i=30, o=10)


def judged_named(client, project_dir):
    """The project of `project_dir`, with a Makefile, where the Orchestrator named `make test`."""
    (project_dir / "Makefile").write_text("test:\n\techo ok\n", encoding="utf-8")
    return named_project(client, project_dir, MAKE)


@pytest.mark.judge
def test_run_once_keeps_it_named(judging, wait_run, project_dir):
    client, _lead, _judge, _executor = judging(
        [write("a.py", "x = 1\n"), asked(), text("done")], [RISKY], [PASS]
    )
    judged_named(client, project_dir)
    cid, run_id = begin(client, project_dir, mode="full_auto", judge_risky="ask")
    decided(client, cid, "approve", MAKE, remember=False)
    assert checked(wait_run(client, cid, run_id))[0]["state"] == "passed"
    seen = project(client, project_dir)
    assert seen["test_commands"] == {} and seen["tests_found"]["."]["from"] == "orchestrator"


@pytest.mark.judge
def test_a_request_not_from_the_apps_own_page_cannot_say_always_to_a_named_commands_card(
    judging, wait_run, project_dir
):
    # (Review Focus 2: what this pins is the request's origin - only the app's own page answers a
    # command's card, so a request from anywhere else, an agent's own command's included, cannot
    # make its named line the user's. No Lead answers a command's card in KOLONİ at all: the card
    # endpoint is the only way to one.)
    client, _lead, _judge, _executor = judging(
        [write("a.py", "x = 1\n"), asked(), text("done")], [RISKY], []
    )
    judged_named(client, project_dir)
    cid, run_id = begin(client, project_dir, mode="full_auto", judge_risky="ask")
    (card,) = asked_for(client, cid)
    for origin in ({"Origin": None}, {"Origin": "http://localhost:3000"}):
        refused = client.post(
            f"/api/commands/{card['id']}/approve", json={"remember": True}, headers=origin
        )
        assert refused.status_code == 403, refused.text
    decided(client, cid, "reject", MAKE)
    wait_run(client, cid, run_id)
    seen = project(client, project_dir)
    assert seen["test_commands"] == {} and seen["tests_found"]["."]["from"] == "orchestrator"


# --- slice 3b, review: a map part with no test command is said ------------------------------------


@pytest.mark.parametrize("known", ["ci", "nothing"])
def test_no_part_is_said_where_ci_lines_run_alone_or_nothing_runs(
    make_client, wait_run, project_dir, known
):
    from app.checked import ci_commands

    two_parts(project_dir)
    client, _model = make_client(
        [write("web/a.js", "x\n"), asked(), text("done")], executor=ScriptedExecutor([PASS])
    )
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    if known == "ci":
        (project_dir / ".github" / "workflows").mkdir(parents=True)
        (project_dir / ".github" / "workflows" / "ci.yml").write_text(
            f"jobs:\n  test:\n    steps:\n      - run: {PYTEST}\n", encoding="utf-8"
        )
        with client.app.state.session_factory() as session:
            line = {"command": PYTEST, "cwd": ".", "step": "test"}
            mark = ci_commands.fingerprint(project_dir)
            session.get_one(Project, pid).ci_commands = {
                "approved": {"hash": mark, "commands": [line]}
            }
            session.commit()
    cid, run_id = begin(client, project_dir)
    rows = checked(wait_run(client, cid, run_id))
    assert not any(one["text"].startswith("No test command for") for one in rows), rows
    assert rows[0]["state"] == ("passed" if known == "ci" else "not_run"), rows


def parts(project_dir, *names) -> None:
    """Map parts of the project, each by its package.json."""
    for name in names:
        (project_dir / name).mkdir()
        (project_dir / name / "package.json").write_text("{}", encoding="utf-8")


def test_a_command_named_for_a_part_runs_in_that_pass_and_its_failure_is_red(
    make_client, wait_run, project_dir
):
    parts(project_dir, "frontend")
    client, _model = make_client(
        [
            write("a.py", "x = 1\n"),
            names([{"command": "npm test", "folder": "frontend"}]),
            text("I cannot fix it"),
        ],
        executor=ScriptedExecutor([PASS, failing(), failing(), failing(), failing()]),
    )
    cid, run_id = begin(client, project_dir, check_command=PYTEST)
    snap = wait_run(client, cid, run_id)
    (answer,) = [c["result"] for c in snap["tool_calls"] if c["name"] == "run_checks"]
    assert answer.startswith("CHECKS: red\n") and "npm test" in answer, answer
    assert project(client, project_dir)["tests_found"]["frontend"]["command"] == "npm test"
