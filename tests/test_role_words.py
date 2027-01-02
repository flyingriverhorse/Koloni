"""What a role's agent is told, true for that role and for what runs it (0.2.3): a CLI that works
with its own shell is told to use that one, never KOLONİ's `run_command`; an agent with no writing
tool is not told to make changes; a role with no instructions sends its "What it does"."""

import json

import pytest

from app.agent.spawn_mixin import CHECK_BESIDE, NO_FILES
from app.computer import base as computer
from app.teams.roles import BUILTIN_ROLES
from app.told.everyone import BRIEF_PROMPT, HAND_ON_PROMPT, LEAVE_ONLY, LOOK_AT_IT, looked_at
from app.told.memory import MAP, PAGES
from app.told.orchestrator import CAN_OPEN_PAGES, FAULTS_YOURS, REVIEW_YOURS
from app.told.roles import RAN
from app.told.sub_agents import FINDINGS_PROMPT, OWN_TESTS, SCHEMA_FINDINGS_PROMPT
from app.workspace import project_map
from tests.kept_helpers import names, offered_to
from tests.test_agy_agent import agy_app  # noqa: F401  (a fixture)
from tests.test_agy_agent import start as start_agy
from tests.test_agy_hook_scenarios import hooked_app  # noqa: F401  (a fixture)
from tests.test_agy_session import agy_session  # noqa: F401  (a fixture)
from tests.test_chat_flow import text
from tests.test_claude_native import claude_app  # noqa: F401  (a fixture)
from tests.test_discussion import discuss
from tests.test_native_agent import native_app  # noqa: F401  (a fixture)
from tests.test_native_agent import start as start_on
from tests.test_session_agent import session_app  # noqa: F401  (a fixture)
from tests.test_spawn import begin, role_id, spawn
from tests.test_tools_switched_off import switch

pytestmark = pytest.mark.usefixtures("kept_roles")


@pytest.fixture(autouse=True)
def _a_computer_it_can_use(monkeypatch):
    """What an agent is told of its tools, the same on every system: as on Windows."""
    monkeypatch.setattr(computer, "supported", lambda: True)


KOLONIS = "Use run_command to run tests and builds and check your work."
ITS_OWN = "Use your own shell to run tests and builds and check your work."
CHANGES = "make the changes the user asks for"
WAIT = 60.0  # (each starts a stand-in CLI, a process of its own)


def _one_line(said: str) -> str:
    return " ".join(said.split())


def _told(request, wait_run, project_dir, runs: str, role: str) -> str:
    """The instructions a sub-agent of `role` is started with on what `runs` it."""
    lead = [spawn(role, "look at hello.py"), text("done")]
    if runs == "KOLONİ":
        client, model = request.getfixturevalue("make_client")({"Lead": lead, role: [text("ok")]})
        cid, run_id = begin(client, project_dir, mode="full_auto")
        wait_run(client, cid, run_id)
        return _one_line(model.calls_of[role][0][0]["content"])
    fixture = {"Codex": "native_app", "Claude": "claude_app", "Session": "session_app"}[runs]
    app = request.getfixturevalue(fixture)
    client, provider, _ = app([{"say": "ok"}], default_steps=lead)
    client.patch(f"/api/roles/{role_id(client, role)}", json={"provider_id": provider["id"]})
    cid, run_id = start_on(client, project_dir, None)
    wait_run(client, cid, run_id, WAIT)
    sent = app.record()["stdin"]
    document, _end = json.JSONDecoder().raw_decode(sent[sent.index('{"instructions"') :])
    return _one_line(document["instructions"])


@pytest.mark.parametrize("role", ["Reviewer", "Coder"])
@pytest.mark.parametrize("runs", ["KOLONİ", "Session", "Codex", "Claude"])
def test_an_agent_is_told_of_the_shell_it_has_and_of_changes_only_where_it_writes(
    request, wait_run, project_dir, runs, role
):
    told = _told(request, wait_run, project_dir, runs, role)
    mine, other = (ITS_OWN, KOLONIS) if runs in ("Codex", "Claude") else (KOLONIS, ITS_OWN)
    assert mine in told and other not in told
    assert ("Commands run on this machine" in told) == (mine == KOLONIS)  # (KOLONİ's shell)
    assert "check your work. A non-zero exit code" in told or mine == KOLONIS
    # K353: a refusal of its own shell was taken for one of the user's, and the product changed
    assert "own: no server you start or write listens on it. What your shell is refused," in told
    assert "may well work for the user: do not change the product for it, say what could" in told
    # (a Coder on a CLI is offered no write tool of KOLONİ's, and writes all the same)
    assert (CHANGES in told) == (role == "Coder")
    assert "Use the tools to inspect files before you answer questions about them" in told


@pytest.mark.parametrize("runs", ["KOLONİ", "Session", "Codex", "Claude"])
def test_a_role_that_runs_no_commands_is_told_of_none(request, wait_run, project_dir, runs):
    told = _told(request, wait_run, project_dir, runs, "Planner")
    assert "run_command" not in told.split("You are the Planner sub-agent.")[0]
    assert ITS_OWN not in told and "Commands run on this machine" not in told
    assert "exit code" not in told and "your shell is refused" not in told
    # (what stands before it and after it is as it was)
    assert "a command the user declined to run. When you are done, say briefly what you did" in told


@pytest.mark.parametrize(
    ("runs", "shell", "changes"),
    [("hooked_app", ITS_OWN, True), ("agy_session", KOLONIS, True), ("agy_app", None, False)],
    ids=["native", "session", "reading only"],
)
def test_agy_is_told_what_is_true_for_the_way_it_runs(
    request, wait_run, project_dir, runs, shell, changes
):
    app = request.getfixturevalue(runs)
    client, provider, *_ = app([{"say": "ok"}])
    cid, run_id = start_agy(client, project_dir, provider)
    wait_run(client, cid, run_id, WAIT)
    prompt = json.loads(app.record()["stdin"])["message"]["content"]
    document, _end = json.JSONDecoder().raw_decode(prompt[prompt.index('{"instructions"') :])
    told = _one_line(document["instructions"])
    assert [one for one in (KOLONIS, ITS_OWN) if one in told] == ([shell] if shell else [])
    assert ("Commands run on this machine" in told) == (shell == KOLONIS)
    assert (CHANGES in told) == changes


def test_a_speaker_in_a_discussion_that_can_run_nothing_is_told_of_no_command(
    make_client, wait_run, project_dir
):
    talk = discuss("which name?", ["Coder"], rounds=1)
    client, model = make_client(
        {"Lead": [talk, *[text("ok")] * 3], "Coder": [text("short"), text("PASS")]}
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    wait_run(client, cid, run_id)
    assert "Use run_command" not in model.calls_of["Coder"][0][0]["content"]


@pytest.mark.parametrize(
    ("role", "looks", "tests"),
    [("Coder", True, True), ("UI designer", True, False), ("Docs writer", False, False)]
    + [("Reviewer", False, False)],
)
def test_who_changes_something_is_told_to_look_at_it_where_it_can(
    request, wait_run, project_dir, role, looks, tests
):
    told = _told(request, wait_run, project_dir, "KOLONİ", role)
    words = looked_at(LOOK_AT_IT, ["browser_screenshot", *["computer_open"] * tests])
    assert told.count(words) == looks and (_one_line(OWN_TESTS) in told) == tests
    assert ("the paths of your pictures to the Orchestrator" in told) == looks
    assert "each fault you saw outside your task - you do not mend those" in told


@pytest.mark.parametrize(
    ("off", "word"),
    [(None, None), ("spawn_agent", REVIEW_YOURS), ("add_task", FAULTS_YOURS)],
    ids=["all on", "opens no agent", "adds no task"],
)
def test_the_orchestrator_is_told_to_look_and_what_it_has_no_tool_for_is_not_said(
    make_client, wait_run, project_dir, off, word
):
    client, model = make_client([text("ok")])
    if off:
        switch(client, off)
    cid, run_id = begin(client, project_dir, mode="full_auto")
    wait_run(client, cid, run_id)
    told = model.calls[0][0]["content"]
    assert told.count(LOOK_AT_IT) == 1 and "hold it against each thing asked for" in told
    assert "![Before](.koloni/browser/shots/" in told and "![After](.koloni/browser/shots/" in told
    # (what it says to the user names no files, and it has no Orchestrator to report to)
    assert "sentence per file" not in told and "of your pictures to the Orch" not in told
    assert [one for one in (REVIEW_YOURS, FAULTS_YOURS) if one not in told] == [word] * bool(word)
    # which of its roles can try a page, by what each has now: no Reviewer among them
    who = CAN_OPEN_PAGES.partition("{roles}")[0]
    can = told.partition(who)[2].partition(".")[0].split(", ")
    assert ("Tester" in can) == (off != "spawn_agent") and "Reviewer" not in can, can


def test_a_page_of_any_size_is_for_a_tester_and_what_was_not_checked_is_still_open():
    assert (
        "anything new that shows on the screen or on paper, be it one box or one list, once it is in "
        "the project, used by a " in (REVIEW_YOURS)
    )
    assert "A small edit needs neither" in REVIEW_YOURS
    assert "says it did not check, is still open" in BRIEF_PROMPT
    assert "give it to a role that can" in BRIEF_PROMPT


def test_a_security_look_is_for_work_that_carries_it_small_work_too_and_once():
    for carries in ("sign-in", "files or addresses others send", "reaches a command"):
        assert carries in REVIEW_YOURS
    assert "small work and your own too, once" in REVIEW_YOURS
    assert "The next step is always" not in REVIEW_YOURS and "An offline page" in REVIEW_YOURS


def test_when_the_looks_end_and_what_is_left_are_said_once(make_client, wait_run, project_dir):
    assert "Once a look finds nothing you judge blocking, you are through" in HAND_ON_PROMPT
    assert "left to mend" not in HAND_ON_PROMPT + REVIEW_YOURS
    assert "and open no new look" in HAND_ON_PROMPT
    for once in ("in one go", "until every look still open"):
        assert once in HAND_ON_PROMPT and once not in REVIEW_YOURS
    # Two rules on when one looks again had a finished program looked at four times more.
    assert "looks again" in REVIEW_YOURS and "one look" not in HAND_ON_PROMPT
    client, model = make_client([text("ok")])
    cid, run_id = begin(client, project_dir, mode="full_auto")
    wait_run(client, cid, run_id)
    told = model.calls[0][0]["content"]
    assert told.count(LEAVE_ONLY) == 1 and HAND_ON_PROMPT in told and REVIEW_YOURS in told


def test_a_finding_is_a_claim_the_orchestrator_judges_first_and_one_not_so_is_left_with_why():
    assert "its claims, yours to judge" in HAND_ON_PROMPT and "by looking" in HAND_ON_PROMPT
    assert "A security finding is not so only where you saw that yourself" in HAND_ON_PROMPT
    assert "else named as not settled" in HAND_ON_PROMPT
    # (Measured: "mend all, suggestions too" outweighed what is left, and 13 of 14 were mended.)
    assert "mend in one go what is so and would trouble them" in HAND_ON_PROMPT
    assert "mend all" not in HAND_ON_PROMPT and "suggestions too" not in HAND_ON_PROMPT
    assert "a wish for something nobody asked for, marked blocking too" in LEAVE_ONLY


def test_who_looks_writes_down_only_what_is_worth_mending():
    for told in (FINDINGS_PROMPT, SCHEMA_FINDINGS_PROMPT):
        assert "would really meet, each with its case" in told and "is untried, said so" in told
        assert "what they meet in ordinary use" in told
        assert "unless a result then comes out wrong with no sign" in told
        assert "taste and ideas: small work has few findings" in told
        assert "options nobody asked for, with the lines" in told
        assert "what was asked and not done" in told and "Nothing found is a good result" in told


def test_the_tester_plays_numbered_cases_and_still_looks_at_the_screen():
    tester = BUILTIN_ROLES["Tester"].instructions
    assert "number your cases, as many as the work needs" in tester and "wide and narrow" in tester
    assert "with your own eyes" in tester and "After each step" not in tester


@pytest.mark.parametrize("role", ["Coder", "Lead"])
def test_who_has_no_browser_is_told_to_look_but_not_with_which_tool(
    make_client, wait_run, project_dir, role
):
    client, model = make_client(
        {"Lead": [spawn("Coder", "x"), *[text("ok")] * 3], "Coder": [text("done")]}
    )
    switch(client, "browser_screenshot")
    cid, run_id = begin(client, project_dir, mode="full_auto")
    wait_run(client, cid, run_id)
    told = model.calls_of[role][0][0]["content"]
    assert looked_at(LOOK_AT_IT, ("computer_open",)) in told and "with width 1280" not in told
    assert ".koloni/browser/shots/" not in told


@pytest.mark.parametrize("off", [None, "computer", "computer_open"])
@pytest.mark.parametrize("role", ["Coder", "Lead", "UI designer"])
def test_the_computers_tools_are_named_only_to_who_is_given_them(
    make_client, wait_run, project_dir, role, off
):
    """(Seen live, 28 Dec 2026: haiku, told "A program: use it", ran the tests of the desktop
    program it wrote and never opened its window.)"""
    answers = {"Lead": [spawn(role, "x") if role != "Lead" else text("ok"), *[text("ok")] * 3]}
    client, model = make_client(answers | ({role: [text("done")]} if role != "Lead" else {}))
    if off:
        switch(client, off)
    cid, run_id = begin(client, project_dir, mode="full_auto")
    wait_run(client, cid, run_id)
    told = model.calls_of[role][0][0]["content"]
    given = names(model.tool_args[0]) if role == "Lead" else offered_to(model, role)
    offered = "computer_open" in given
    assert offered is (off is None and role != "UI designer")  # (it runs no command, so opens none)
    assert ("computer with computer_open" in told) == offered
    assert (". A program: use it." in told) != offered


@pytest.mark.parametrize("runs", ["session_app", "native_app", "claude_app"])
def test_an_orchestrator_on_a_cli_is_told_it_too(request, wait_run, project_dir, runs):
    app = request.getfixturevalue(runs)
    client, provider, _ = app([{"say": "ok"}])
    cid, run_id = start_on(client, project_dir, provider)
    wait_run(client, cid, run_id, WAIT)
    sent = app.record()["stdin"]
    document, _end = json.JSONDecoder().raw_decode(sent[sent.index('{"instructions"') :])
    told = document["instructions"]
    assert all(one in told for one in (LOOK_AT_IT, REVIEW_YOURS, FAULTS_YOURS))


def _made(client, **more) -> None:
    tools = more.pop("tools", ["read_file"])
    body = {"name": "Namer", "description": "Picks short names.", "instructions": "", **more}
    made = client.post("/api/roles", json={**body, "tools": tools})
    assert made.status_code == 201, made.text


@pytest.mark.parametrize("opens", ["spawn", "discuss"])
def test_a_role_with_no_instructions_sends_what_it_does(make_client, wait_run, project_dir, opens):
    first = spawn("Namer") if opens == "spawn" else discuss("which name?", ["Namer"], rounds=1)
    client, model = make_client(
        {"Lead": [first, *[text("ok")] * 3], "Namer": [text("tidy"), text("PASS")]}
    )
    _made(client)
    cid, run_id = begin(client, project_dir, mode="full_auto")
    wait_run(client, cid, run_id)
    told = model.calls_of["Namer"][0][0]["content"]
    assert "You are the Namer sub-agent. Picks short names.\nYour name here is" in told


def test_an_empty_orchestrator_is_told_what_it_does_only_where_another_opens_it(
    make_client, wait_run, project_dir
):
    client, model = make_client([spawn("Orchestrator"), text("r"), text("ok")])
    lead = f"/api/roles/{role_id(client, 'Lead')}"
    assert client.patch(lead, json={"instructions": ""}).status_code == 200
    cid, run_id = begin(client, project_dir, mode="full_auto")
    wait_run(client, cid, run_id)
    mine, opened = (call[0]["content"] for call in model.calls[:2])
    assert "You are the Orchestrator" not in mine and "Talks with the user" not in mine
    assert "You are the Orchestrator sub-agent. Talks with the user" in opened


def test_a_cli_in_a_copy_is_sent_what_an_empty_role_does_too(
    native_app,  # noqa: F811
    wait_run,
    project_dir,
):
    # (what KOLONİ adds of its copy stands in its instructions, so they are never empty there)
    client, provider, _ = native_app([{"say": "ok"}], default_steps=[spawn("Namer"), text("done")])
    _made(client, tools=["read_file", "write_file", "edit_file", "run_command"])
    client.patch(f"/api/roles/{role_id(client, 'Namer')}", json={"provider_id": provider["id"]})
    cid, run_id = start_on(client, project_dir, None)
    wait_run(client, cid, run_id, WAIT)
    assert "You are the Namer sub-agent. Picks short names." in native_app.record()["stdin"]


def test_a_role_with_instructions_sends_those_alone(make_client, wait_run, project_dir):
    client, model = make_client({"Lead": [spawn("Namer"), text("ok")], "Namer": [text("tidy")]})
    _made(client, instructions="Give three names.")
    cid, run_id = begin(client, project_dir, mode="full_auto")
    wait_run(client, cid, run_id)
    told = model.calls_of["Namer"][0][0]["content"]
    assert "You are the Namer sub-agent. Give three names.\n" in told
    assert "Picks short names." not in told


@pytest.mark.parametrize("role", ["Coder", "Reviewer"])
@pytest.mark.parametrize("name", [None, ".koloni/notes.txt", "src/app.py"])
def test_who_writes_is_told_of_a_project_with_no_files(
    make_client, wait_run, project_dir, role, name
):
    """(Seen live, 30 Dec 2026: two luna Coders took the empty folder for a fault.)"""
    (project_dir / "hello.py").unlink()
    if name:
        (project_dir / name).parent.mkdir()
        (project_dir / name).write_text("x")
    client, model = make_client({"Lead": [spawn(role), text("ok")], role: [text("done")]})
    cid, run_id = begin(client, project_dir, mode="full_auto")
    wait_run(client, cid, run_id)
    task = model.calls_of[role][0][-1]["content"]
    assert task.startswith("do the thing")
    assert (NO_FILES in task) == (role == "Coder" and name != "src/app.py"), task


def test_no_word_sent_to_every_agent_has_it_read_with_a_tool_only_some_have():
    for said in (
        CHECK_BESIDE,
        NO_FILES,
        project_map.DOCS_HEAD,
        MAP,
        PAGES,
    ):
        assert "read_file" not in said, said


def test_only_a_role_that_runs_commands_is_asked_to_list_them():
    for name, spec in BUILTIN_ROLES.items():
        assert "run_command" in spec.tools or '"ran:"' not in spec.instructions, name
    assert RAN in BUILTIN_ROLES["Reviewer"].instructions
