"""Every one of KOLONİ's own tools has a switch on the Tools page (0.2.4): off, no agent is given
it, whatever its role lists - an API model, a CLI session or a CLI Native, which loses its own of
the same kind as with the role's tile unticked - nor told to use it."""

import pytest

from app.agent.context_mixin import (
    ASK_PROMPT,
    HAND_ON_PROMPT,
    MESSAGE_PROMPT,
    NO_WRITES_PROMPT,
    SYSTEM_PROMPT,
)
from app.agent.planning_mixin import SWITCHED_OFF
from app.agent.talk_mixin import TICK
from app.computer import base as computer
from app.db.models import Flag
from app.llm.model_native import CLAUDE_SHELLS, CLAUDE_WRITES
from app.teams.roles import (
    ALL_TOOLS,
    COMPUTER,
    GOES_WITH,
    OFF_ASKING,
    OFF_TOLD,
    SWITCHABLE,
    tools_off,
)
from tests.kept_helpers import OWN
from tests.test_agy_agent import agy_app  # noqa: F401  (a fixture)
from tests.test_attachment_agents import send, step
from tests.test_chat_flow import text
from tests.test_claude_native import BASH, WRITE, claude_app, hooked  # noqa: F401  (a fixture)
from tests.test_copilot_agent import copilot_native  # noqa: F401  (a fixture)
from tests.test_lead_tiles import lead_on, lead_tiles
from tests.test_native_agent import native_app  # noqa: F401  (a fixture)
from tests.test_session_agent import session_app  # noqa: F401  (a fixture)
from tests.test_spawn import spawn
from tests.test_usage_scenarios import began

# What a CLI has tools of its own for, and KOLONİ's that go over its bridge.
BASIC = ("write_file", "edit_file", "run_command", "spawn_agent", "ask_user", "show", "recall")


def names(tools):
    return {tool["function"]["name"] for tool in tools or []}


def switch(client, *tools, on=False):
    for name in tools:
        put = client.put(f"/api/builtin-tools/{name}", json={"on": on}, headers=OWN)
        assert put.status_code == 200, (name, put.text)
    return {one["name"]: one for one in put.json()}


def off_now(client):
    with client.app.state.session_factory() as session:
        return tools_off(session)


def test_each_switch_takes_its_tool_and_those_that_go_with_it(make_client, project_dir):
    client, *_ = began(make_client, project_dir, [])
    none = off_now(client)
    assert none == set(COMPUTER)  # (no computer in the tests)
    for name in SWITCHABLE:
        shown = switch(client, name)
        with_it = {tool for tool, others in GOES_WITH.items() if name in others} - none
        assert off_now(client) - none == {name, *with_it}
        assert {one for one in shown if not shown[one]["on"]} == {name, *with_it}
        assert {one: shown[one]["held_by"] for one in with_it} == dict.fromkeys(with_it, name)
        switch(client, name, on=True)
    # every tile has one, but the Scout's assess_task, which has no tile to see
    assert {*ALL_TOOLS} - {*SWITCHABLE} == {*COMPUTER, "assess_task"}


def test_the_computers_tools_have_one_each_and_one_for_all(make_client, project_dir, monkeypatch):
    client, *_ = began(make_client, project_dir, [])
    monkeypatch.setattr(computer, "supported", lambda: True)
    switch(client, "computer_type")
    assert off_now(client) == {"computer_type"}
    # a program is opened as a command is: not with commands off
    shown = switch(client, "run_command")
    assert off_now(client) == {"computer_type", "run_command", "computer_open"}
    assert shown["computer_open"]["held_by"] == "run_command"
    shown = switch(client, "computer")
    assert set(COMPUTER) <= off_now(client)
    assert {shown[name]["held_by"] for name in COMPUTER} == {"computer"}


def test_with_every_switch_off_neither_the_orchestrator_nor_its_agent_is_given_one(
    make_client, wait_run, project_dir
):
    client, model, _pid, cid = began(
        make_client, project_dir, [spawn("Coder"), text("built"), text("done"), text("alone")]
    )
    switch(client, *(name for name in SWITCHABLE if name != "spawn_agent"))
    wait_run(client, cid, send(client, cid, "first"))
    lead, coder = model.tool_args[0], model.tool_args[1]
    assert names(lead) & {*SWITCHABLE} == {"spawn_agent"}
    assert names(coder) & {*SWITCHABLE} == {"spawn_agent"}
    for told in (model.calls[0][0]["content"], model.calls[1][0]["content"]):
        for gone in (ASK_PROMPT, MESSAGE_PROMPT, NO_WRITES_PROMPT, "Use run_command to"):
            assert gone not in told
        assert told.endswith(OFF_ASKING)
        said = told.rpartition("for every agent in every project: ")[2]
        assert "write_file, edit_file" in said and "ask_user" in said and "computer" not in said
    # (what its role lacks is not said to it)
    assert (
        "add_skill"
        not in model.calls[1][0]["content"].rpartition("for every agent in every project: ")[2]
    )

    # It opens no agents: it works alone, and candidates cannot start.
    switch(client, "spawn_agent")
    wait_run(client, cid, send(client, cid, "second"))
    assert not names(model.tool_args[-1]) & {*SWITCHABLE}
    assert HAND_ON_PROMPT not in model.calls[-1][0]["content"]
    refused = client.post(
        f"/api/conversations/{cid}/messages",
        json={"content": "x", "best": {"most": 2}},
        headers=OWN,
    )
    assert refused.status_code == 422 and "Open sub-agents" in refused.text, refused.text


def test_left_on_nobody_is_told_of_a_switch(make_client, wait_run, project_dir):
    client, model, _pid, cid = began(make_client, project_dir, [text("hi")])
    wait_run(client, cid, send(client, cid, "hello"))
    assert OFF_TOLD.partition("{")[0].strip() not in model.calls[0][0]["content"]
    assert SYSTEM_PROMPT.partition("\n")[2][:200] in model.calls[0][0]["content"]


def test_one_switched_off_while_it_works_is_offered_and_run_no_more(
    make_client, wait_run, project_dir
):
    async def off_then_write(on_delta):
        with client.app.state.session_factory() as session:
            session.add(Flag(name="tool_off:write_file", value="1"))
            session.commit()
        return step("write_file", {"path": "made.txt", "content": "x"}, "w1")

    client, model, _pid, cid = began(make_client, project_dir, [off_then_write, text("could not")])
    wait_run(client, cid, send(client, cid, "write it"))
    assert "write_file" in names(model.tool_args[0])
    assert "write_file" not in names(model.tool_args[1])
    assert model.calls[1][-1]["content"] == f"error: write_file is not available: {SWITCHED_OFF}"
    assert not (project_dir / "made.txt").exists()


def test_the_list_says_to_tick_its_tasks_only_where_a_task_can_be_changed(
    make_client, wait_run, project_dir
):
    client, model, pid, cid = began(
        make_client,
        project_dir,
        [step("read_backlog", {}), text("read"), step("read_backlog", {}), text("read")],
    )
    client.post(f"/api/projects/{pid}/backlog", json={"title": "Export as CSV"})
    wait_run(client, cid, send(client, cid, "do the list"))
    assert "Export as CSV" in model.calls[1][-1]["content"]
    assert model.calls[1][-1]["content"].endswith(TICK)
    switch(client, "change_task")
    wait_run(client, cid, send(client, cid, "and again"))
    assert "Export as CSV" in model.calls[-1][-1]["content"]
    assert TICK not in model.calls[-1][-1]["content"]


def test_a_cli_session_is_not_given_them(session_app, wait_run, project_dir):  # noqa: F811
    client, provider, _ = session_app([{"say": "ok"}])
    switch(client, *BASIC)
    cid, run_id = lead_on(client, project_dir, provider)
    wait_run(client, cid, run_id, timeout=30)
    given = set(session_app.record()["tools"])
    assert "read_file" in given and not given & {*BASIC}


def test_claude_code_native_loses_its_own_writes_and_commands(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
):
    client, provider, _ = claude_app([WRITE, BASH, {"say": "I could not."}])
    switch(client, *BASIC)
    cid, run_id = lead_on(client, project_dir, provider)
    snap = wait_run(client, cid, run_id, timeout=30)
    seen = claude_app.record()
    argv = seen["argv"]
    withheld = set(argv[argv.index("--disallowedTools") + 1].split(","))
    assert {*CLAUDE_WRITES, *CLAUDE_SHELLS} <= withheld
    assert not set(seen["tools"]) & {*BASIC}
    # Were it to use one all the same, it is refused, and told by what.
    assert hooked(claude_app) == ["deny", "deny"]
    refused = [call["result"] for call in snap["tool_calls"] if call["status"] == "denied"]
    assert len(refused) == 2 and all(SWITCHED_OFF in said for said in refused), refused
    assert (project_dir / "hello.py").read_text(encoding="utf-8") == "print('hi')\n"


def test_codex_native_starts_as_for_a_role_with_the_same_tiles_unticked(
    native_app,  # noqa: F811
    wait_run,
    project_dir,
):
    def started():
        write = {"write": "hello.py", "content": "x\n"}
        native_app.rescript([{"koloni": "read_notes"}, write, {"say": "I could not."}])
        cid, run_id = lead_on(client, project_dir, provider)
        snap = wait_run(client, cid, run_id, timeout=30)
        assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
        (refused,) = [call for call in snap["tool_calls"] if call["name"] == "edit_file"]
        return refused, native_app.record()

    client, provider, _ = native_app([])
    switch(client, *BASIC)
    refused, off = started()
    assert refused["status"] == "denied" and SWITCHED_OFF in refused["result"]
    assert not set(off["tools"]) & {*BASIC}
    assert "write_file" in off["stdin"].rpartition("for every agent in every project: ")[2]
    switch(client, *BASIC, on=True)
    lead_tiles(client, [tool for tool in ALL_TOOLS if tool not in BASIC])
    refused, unticked = started()
    assert refused["status"] == "denied" and SWITCHED_OFF not in refused["result"]
    assert set(off["tools"]) == set(unticked["tools"]) - {"show"}  # (every agent's, no tile's)
    assert off["thread"].get("sandbox") == unticked["thread"].get("sandbox")


def test_copilot_native_is_given_neither_its_own_nor_kolonis(
    copilot_native,  # noqa: F811
    wait_run,
    project_dir,
):
    def given():
        cid, run_id = lead_on(client, project_dir, provider)
        assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
        return set(copilot_native.record()["create"]["tools"]["availableTools"])

    client, provider = copilot_native([{"say": "ok"}])
    before = given()
    switch(client, *BASIC)
    off = given()
    assert not {f"koloni-{name}" for name in BASIC if name not in ("write_file", "edit_file")} & off
    assert before - off and off < before | {f"koloni-{name}" for name in ALL_TOOLS}
    switch(client, *BASIC, on=True)
    lead_tiles(client, [tool for tool in ALL_TOOLS if tool not in BASIC])
    assert off == given() - {"koloni-show"}


def test_agy_native_is_refused_its_own(agy_app, wait_run, project_dir):  # noqa: F811
    write = {"TargetFile": "hello.py", "CodeContent": "x"}
    shell = {"CommandLine": "python hello.py"}
    client, provider, _ = agy_app(
        [
            {"tool": "write_to_file", "parameters": write, "touches": {"hello.py": "x"}},
            {"tool": "run_command", "parameters": shell, "touches": {"hello.py": "y"}},
            {"say": "I could not."},
        ],
        mode="native",
    )
    switch(client, *BASIC)
    cid, run_id = lead_on(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert (project_dir / "hello.py").read_text(encoding="utf-8") == "print('hi')\n"
    done = [call["name"] for call in snap["tool_calls"] if call["status"] != "denied"]
    assert not {"write_file", "edit_file", "run_command"} & {*done}, snap["tool_calls"]


def test_with_the_computers_tools_alone_off_a_tester_is_told_that_nothing_else_is(
    make_client, wait_run, project_dir, monkeypatch
):
    """K351 (live, 30 Dec 2026): it wrote "browser tools are switched off in the Tools page"."""
    monkeypatch.setattr(computer, "supported", lambda: True)
    client, model, _pid, cid = began(
        make_client, project_dir, [spawn("Tester"), text("tried it"), text("done")]
    )
    switch(client, "computer")
    wait_run(client, cid, send(client, cid, "go"))
    told = model.calls[1][0]["content"].rpartition("for every agent in every project: ")[2]
    off, _, rest = told.partition(". ")
    assert off.split(", ") == list(COMPUTER)
    assert rest.startswith("No other tool of yours is off: use them for the work, but never get")
    assert "browser_open" in names(model.tool_args[1])


@pytest.mark.parametrize("role", ["Coder", "Reviewer"])
def test_a_role_named_for_what_is_off_is_told_so_in_its_own_words(
    make_client, wait_run, project_dir, role
):
    client, model, _pid, cid = began(
        make_client, project_dir, [spawn(role), text("could not"), text("done")]
    )
    switch(client, "run_command", "write_file", "edit_file")
    wait_run(client, cid, send(client, cid, "go"))
    told = model.calls[1][0]["content"]
    has = "write_file, edit_file, run_command" if role == "Coder" else "run_command"
    assert told.endswith(OFF_TOLD.format(tools=has))
