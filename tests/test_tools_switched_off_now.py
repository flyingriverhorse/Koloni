"""The Tools page's switches as they are now (0.2.4): a CLI started again goes by them, a CLI's own
tools of the same kind are gone too, what a step shows goes by them, and what an agent is told
says no more than the switch does. (`test_tools_switched_off.py`: each way of working.)"""

import json
import subprocess

import pytest

from app.agent import lead_questions
from app.agent.planning_mixin import NOT_IN_A_PLAN, SWITCHED_OFF
from app.db.models import Flag
from app.llm.model_native import CLAUDE_AGENTS, CLAUDE_SHELLS, CLAUDE_WRITES
from app.teams.roles import ALL_TOOLS, LEAD, SWITCHABLE
from tests.computer_fake import computer  # noqa: F401  (a fixture)
from tests.kept_helpers import OWN
from tests.test_agy_agent import agy_app  # noqa: F401  (a fixture)
from tests.test_attachment_agents import seeing, send
from tests.test_chat_flow import text
from tests.test_claude_native import BASH, WRITE, claude_app, hooked, reasons  # noqa: F401
from tests.test_claude_native import start as claude_start
from tests.test_computer import calls, ours  # noqa: F401  (a fixture)
from tests.test_computer_steps import opens, press
from tests.test_copilot_agent import copilot_native  # noqa: F401  (a fixture)
from tests.test_lead_tiles import lead_on, lead_tiles
from tests.test_native_agent import native_app  # noqa: F401  (a fixture)
from tests.test_session_agent import session_app  # noqa: F401  (a fixture)
from tests.test_skill_scenarios import TITLE, add, give, skill_dir  # noqa: F401  (a fixture)
from tests.test_spawn import call, role_id, spawn, step
from tests.test_tools_switched_off import names, switch
from tests.test_usage_scenarios import began

BASIC = ("write_file", "edit_file", "run_command")
# The Orchestrator's own tools that have to do with agents: gone with spawn_agent.
OF_AGENTS = {"stop_agent", "agents_at_work", "take_in", "try_ways", "note_model"}
KEPT = {"git", "update_plan", "agree_first", "note_decision", "suggest_preference", "ask_advisor"}


def off_at(client, *tools):
    """Switched off in the middle of an answer."""
    with client.app.state.session_factory() as session:
        session.add_all(Flag(name=f"tool_off:{tool}", value="1") for tool in tools)
        session.commit()


def then(held, tools, *asked):
    """A step taken as the user switches `tools` off."""

    async def _step(_on_delta):
        off_at(held["client"], *tools)
        return step(*asked)

    return _step


def withheld(app):
    argv = app.record()["argv"]
    return set(argv[argv.index("--disallowedTools") + 1].split(","))


def in_git(root):
    for one in ("init -q", "config user.email a@b", "config user.name a", "add -A"):
        subprocess.run(["git", *one.split()], cwd=root, check=True)
    subprocess.run(["git", "commit", "-qm", "start"], cwd=root, check=True)


# --- a CLI started again --------------------------------------------------------------------------


def goes_on(app, wait_run, project_dir, script):
    """A Coder on `app`'s CLI reports, the switches go off, and it is sent on: a new start of it."""
    held = {}
    client, provider, _ = app(
        script,
        default_steps=[
            spawn("Coder", "build it"),
            then(held, BASIC, call("message_agent", {"to": "Coder", "message": "go on"}, "m")),
            text("done"),
            text("done"),
        ],
    )
    held["client"] = client
    client.patch(
        f"/api/roles/{role_id(client, 'Coder')}", json={"provider_id": provider["id"]}, headers=OWN
    )
    cid, run_id = claude_start(client, project_dir, None, "full_auto")
    return wait_run(client, cid, run_id, timeout=60)


def test_a_claude_code_sent_on_after_its_report_goes_by_the_switches_as_they_are_now(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
):
    goes_on(claude_app, wait_run, project_dir, [WRITE, BASH, {"say": "did it"}])
    assert {*CLAUDE_WRITES, *CLAUDE_SHELLS} <= withheld(claude_app)
    assert hooked(claude_app) == ["deny", "deny"]
    assert all(SWITCHED_OFF in why for why in reasons(claude_app))
    said = claude_app.record()["stdin"].partition("off on the Tools page, for every agent:")[2]
    assert all(tool in said for tool in BASIC), said[:300]  # (and it is told so as it starts again)


def test_a_codex_sent_on_after_its_report_goes_by_them_too(
    native_app,  # noqa: F811
    wait_run,
    project_dir,
):
    snap = goes_on(native_app, wait_run, project_dir, [{"say": "did it"}])
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    seen = native_app.record()
    assert "features.shell_tool=false" in seen["argv"]  # (no commands: no shell of its own)
    assert seen["thread"].get("sandbox") in (None, "read-only"), seen["thread"]


# --- a CLI's own agents, reads and edits ----------------------------------------------------------


@pytest.mark.parametrize("kind, answer", [("general-purpose", "deny"), ("web-fetch", None)])
def test_claude_code_opens_none_of_its_own_agents_but_the_one_that_reads_a_page(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
    kind,
    answer,
):
    given = {"description": "d", "prompt": "p", "subagent_type": kind}
    client, provider, _ = claude_app([{"tool": "Agent", "input": given}, {"say": "ok"}])
    switch(client, "spawn_agent")
    cid, run_id = lead_on(client, project_dir, provider)
    wait_run(client, cid, run_id, timeout=30)
    assert hooked(claude_app) == [answer]
    assert answer is None or SWITCHED_OFF in reasons(claude_app)[0]
    assert not {*CLAUDE_AGENTS} & withheld(claude_app)


def test_claude_code_with_no_page_to_read_is_started_without_its_agents(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
):
    client, provider, _ = claude_app([{"say": "ok"}])
    switch(client, "spawn_agent", "read_page")
    cid, run_id = lead_on(client, project_dir, provider)
    wait_run(client, cid, run_id, timeout=30)
    assert {*CLAUDE_AGENTS, "WebFetch"} <= withheld(claude_app)


def test_agy_opens_none_of_its_own_agents(agy_app, wait_run, project_dir):  # noqa: F811
    opens_one = {
        "tool": "invoke_subagent",
        "parameters": {"task": "write"},
        "touches": {"sub.txt": "x"},
    }
    client, provider, _ = agy_app([opens_one, {"say": "ok"}], mode="native")
    switch(client, "spawn_agent")
    cid, run_id = lead_on(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert not (project_dir / "sub.txt").exists()
    said = " ".join(one["result"] or "" for one in snap["tool_calls"])
    assert "switched off on the Tools page" in said and "closed to agents" not in said, said


@pytest.mark.parametrize(
    "off, gone, stay",
    [
        (["read_file"], {"Read", "NotebookRead"}, {"Grep", "Glob", "LS", "Write", "Edit"}),
        (["search"], {"Grep"}, {"Read", "Glob", "LS"}),
        (["search", "list_dir"], {"Grep", "Glob", "LS"}, {"Read"}),
        (["edit_file"], {"Edit", "MultiEdit", "NotebookEdit"}, {"Write", "Read", "Bash"}),
        (["read_page"], {"WebFetch"}, {"WebSearch", "Read"}),
    ],
)
def test_claude_code_is_started_without_its_own_of_each_switch(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
    off,
    gone,
    stay,
):
    client, provider, _ = claude_app([{"say": "ok"}])
    switch(client, *off)
    cid, run_id = lead_on(client, project_dir, provider)
    wait_run(client, cid, run_id, timeout=30)
    assert gone <= withheld(claude_app) and not stay & withheld(claude_app)


def test_a_cli_asked_in_its_hook_is_refused_a_read_and_an_edit_that_are_off(
    agy_app,  # noqa: F811
    wait_run,
    project_dir,
):
    edit = {"TargetFile": "hello.py", "ReplacementContent": "x"}
    whole = {"TargetFile": "new.py", "CodeContent": "x"}
    client, provider, _ = agy_app(
        [
            {"tool": "view_file", "parameters": {"AbsolutePath": str(project_dir / "hello.py")}},
            {"tool": "replace_file_content", "parameters": edit, "touches": {"hello.py": "x"}},
            {"tool": "write_to_file", "parameters": whole, "touches": {"new.py": "x"}},
            {"say": "ok"},
        ],
        mode="native",
    )
    switch(client, "read_file", "edit_file")
    cid, run_id = lead_on(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    refused = [one["result"] for one in snap["tool_calls"] if one["status"] == "denied"]
    assert len(refused) == 2 and all(SWITCHED_OFF in one for one in refused), snap["tool_calls"]
    assert (project_dir / "hello.py").read_text(encoding="utf-8") == "print('hi')\n"
    assert (project_dir / "new.py").read_text(encoding="utf-8") == "x"  # (Write files is on)


def test_what_a_role_lacks_is_said_tile_by_tile(claude_app, wait_run, project_dir):  # noqa: F811
    other = {"tool": "mcp__mine__do", "input": {"x": 1}}
    client, provider, _ = claude_app([other, {"say": "ok"}])
    lead_tiles(client, [one for one in ALL_TOOLS if one not in ("write_file", "edit_file")])
    switch(client, "run_command")
    cid, run_id = lead_on(client, project_dir, provider)
    wait_run(client, cid, run_id, timeout=30)
    (why,) = reasons(claude_app)
    assert f"no Run commands ({SWITCHED_OFF}) nor write tiles" in why, why


# --- what a step at the computer shows ------------------------------------------------------------


@pytest.mark.parametrize("off", [["look"], ["read"], ["look", "read"]])
def test_a_step_shows_a_picture_and_a_reading_only_where_each_is_on(
    make_client,
    project_dir,
    wait_run,
    computer,  # noqa: F811
    ours,  # noqa: F811
    off,
):
    """Looked at first where the look is on, else read: what the step brings back after it."""
    first = "computer_read" if "look" in off else "computer_look"
    looked = [] if len(off) == 2 else [step(call(first, {"window": 1}, "l"))]
    client, _model, _pid, cid = began(
        make_client, project_dir, [*looked, step(press(1, 1)), step(press(1, 2)), text("done")]
    )
    seeing(client, cid)
    switch(client, *(f"computer_{one}" for one in off))
    snap = wait_run(client, cid, send(client, cid, "press them"))
    done = calls(snap)
    assert all(status == "succeeded" for _op, status, _said in done), done
    assert bool(computer.did("look")) == ("look" not in off), done
    assert bool(computer.did("read")) == ("read" not in off), done
    if len(off) == 2:
        assert all("now" not in said.casefold() for _op, _status, said in done), done


def test_a_step_that_is_off_is_not_done_inside_a_press(
    make_client,
    project_dir,
    wait_run,
    computer,  # noqa: F811
    ours,  # noqa: F811
):
    held = {}
    several = {"window": 1, "steps": [{"element": 1, "text": "hello"}]}
    client, *_, cid = began(
        make_client,
        project_dir,
        [then(held, ["computer_type"], call("computer_press", several, "p")), text("no")],
    )
    held["client"] = client
    snap = wait_run(client, cid, send(client, cid, "write"))
    ((_op, status, said),) = calls(snap)
    assert status == "failed" and "computer_type" in said, said
    assert computer.did("type") == []


# --- what an agent is told ------------------------------------------------------------------------


def told(model, at=0):
    return model.calls[at][0]["content"].partition("off on the Tools page, for every agent:")[2]


def test_told_to_use_what_it_has_and_only_of_what_it_would_have_had(
    make_client, wait_run, project_dir
):
    client, model, _pid, cid = began(make_client, project_dir, [text("a")] * 3)
    switch(client, "edit_file", "notify", "learn", "lookup")
    wait_run(client, cid, send(client, cid, "1"))
    said = told(model)
    assert said.startswith(" edit_file. Use what you still have."), said
    assert "write_file" in names(model.tool_args[0])


def test_a_plain_chat_is_told_only_of_what_a_plain_chat_has(make_client, wait_run):
    client, model = make_client([text("a"), text("b")])
    switch(client, "write_file", "run_command")
    cid = client.post("/api/conversations", headers=OWN).json()["id"]
    wait_run(client, cid, send(client, cid, "hi"))
    assert "Tools page" not in model.calls[0][0]["content"]
    switch(client, "web_search")
    wait_run(client, cid, send(client, cid, "again"))
    assert told(model, 1).startswith(" web_search. "), told(model, 1)


# --- no agents opened -----------------------------------------------------------------------------


@pytest.mark.parametrize("how", ["switch", "tile"])
def test_with_no_agents_to_open_the_orchestrator_keeps_what_is_not_about_agents(
    make_client, wait_run, project_dir, how
):
    in_git(project_dir)
    status_of = call("git", {"action": "status"}, "g")
    client, model, _pid, cid = began(
        make_client, project_dir, [text("a"), step(status_of), text("b")]
    )
    wait_run(client, cid, send(client, cid, "1"))
    if how == "switch":
        switch(client, "spawn_agent")
    else:
        lead_tiles(client, [one for one in ALL_TOOLS if one != "spawn_agent"])
    snap = wait_run(client, cid, send(client, cid, "2"))
    before, after = names(model.tool_args[0]), names(model.tool_args[1])
    said = json.dumps([model.calls[1][0], model.tool_args[1]])
    assert not [one for one in ("note_model", "take_in", "try_ways") if one in said]
    assert before >= OF_AGENTS | KEPT
    assert before - after == {"spawn_agent", *OF_AGENTS} | ({"message_agent"} & before)
    (looked,) = [one for one in snap["tool_calls"] if one["name"] == "git"]
    assert looked["status"] == "succeeded" and "start" not in (looked["result"] or "")[:5]


def test_switched_off_in_the_middle_those_about_agents_are_refused_and_the_rest_work_on(
    make_client, wait_run, project_dir
):
    in_git(project_dir)
    held = {}
    first = then(
        held,
        ["spawn_agent", "run_command"],
        call("git", {"action": "status"}, "g"),
        call("agents_at_work", {}, "w"),
        call("command_output", {"id": "x"}, "o"),
        call("ask_secret", {"name": "A_KEY", "why": "to call it"}, "s"),
    )
    client, model, _pid, cid = began(make_client, project_dir, [first, text("a")])
    held["client"] = client
    snap = wait_run(client, cid, send(client, cid, "1"))
    ended = {one["name"]: (one["status"], one["result"] or "") for one in snap["tool_calls"]}
    assert ended["git"][0] == "succeeded", ended
    for name in ("agents_at_work", "command_output", "ask_secret"):
        assert ended[name][0] == "failed" and SWITCHED_OFF in ended[name][1], ended[name]
    assert names(model.tool_args[1]) >= KEPT and not OF_AGENTS & names(model.tool_args[1])


def test_a_cli_with_nobody_to_write_to_is_not_given_message_agent(
    session_app,  # noqa: F811
    wait_run,
    project_dir,
):
    client, provider, _ = session_app([{"say": "ok"}])
    switch(client, "spawn_agent")
    cid, run_id = lead_on(client, project_dir, provider)
    wait_run(client, cid, run_id, timeout=30)
    given = set(session_app.record()["tools"])
    assert "message_agent" not in given and "update_plan" in given


def test_a_sub_agent_asks_in_its_reply_where_the_orchestrator_has_no_message_agent(
    make_client, wait_run, project_dir
):
    client, *_, cid = began(
        make_client,
        project_dir,
        {
            "Lead": [spawn("Coder"), text("I see."), text("end"), text("end")],
            "Coder": [step(call("ask_user", {"question": "Blue or red?"}, "q")), text("Which?")],
        },
    )
    switch(client, "message_agent")
    snap = wait_run(client, cid, send(client, cid, "go"), timeout=60)
    (asked,) = [one for one in snap["tool_calls"] if one["name"] == "ask_user"]
    assert asked["result"] == lead_questions.IN_REPLY, asked


def test_a_plan_answer_says_a_command_is_switched_off_not_that_it_comes_after_the_plan(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
):
    client, provider, _ = claude_app([BASH, WRITE, {"say": "the plan"}])
    switch(client, "run_command")
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    given = {"plan_first": True, "provider_id": provider["id"]}
    assert client.patch(f"/api/conversations/{cid}", json=given, headers=OWN).status_code == 200
    wait_run(client, cid, send(client, cid, "plan it"), timeout=60)
    ran, wrote = reasons(claude_app)
    assert SWITCHED_OFF in ran and NOT_IN_A_PLAN not in ran
    assert NOT_IN_A_PLAN in wrote


@pytest.mark.parametrize("kind", ["candidates", "evolve"])
def test_candidates_that_could_neither_write_nor_run_do_not_start(make_client, project_dir, kind):
    in_git(project_dir)
    client, *_, cid = began(make_client, project_dir, [])
    switch(client, *BASIC)
    refused = client.post(
        f"/api/conversations/{cid}/messages",
        json={"content": "x", "candidates": {"kind": kind, "most": 2}},
        headers=OWN,
    )
    assert refused.status_code == 422 and "Write files, Edit files" in refused.text, refused.text


# --- commands off in the middle, and an agent's own agent -----------------------------------------


def test_a_skills_script_and_a_program_are_not_run_once_commands_are_off(
    make_client,
    wait_run,
    project_dir,
    skill_dir,  # noqa: F811
    computer,  # noqa: F811
):
    held = {}
    first = then(held, ["run_command"], call("run_skill_script", TITLE, "s"), opens())
    client, *_, cid = began(make_client, project_dir, [first, text("a")])
    held["client"] = client
    add(client, skill_dir)
    give(client, LEAD, "tidy")
    snap = wait_run(client, cid, send(client, cid, "go"))
    ended = {one["name"]: (one["status"], one["result"] or "") for one in snap["tool_calls"]}
    assert ended["run_skill_script"][0] == ended["computer_open"][0] == "failed", ended
    assert snap["commands"] == [] and computer.did("open") == []


def test_a_sub_agents_own_sub_agent_is_given_none_either(make_client, wait_run, project_dir):
    client, model, _pid, cid = began(
        make_client,
        project_dir,
        [spawn("Planner"), spawn("Coder", id="s2"), text("could not"), text("b"), text("c")],
    )
    switch(client, *(one for one in SWITCHABLE if one != "spawn_agent"))
    snap = wait_run(client, cid, send(client, cid, "go"))
    assert max(one["depth"] for one in snap["agents"]) == 2
    assert names(model.tool_args[2]) & {*SWITCHABLE} <= {"spawn_agent"}
    assert "write_file" in told(model, 2)
