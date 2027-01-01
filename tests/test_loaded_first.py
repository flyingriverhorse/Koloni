"""Claude Code keeps an MCP server's tools behind its own ToolSearch: until its model looks one up it
has the name alone. The few the user's plain words lead to are marked to be loaded from the start
(`LOADED_FIRST`) - for Claude Code; any other CLI is given its list as it always was. And Claude
Code cuts a long description: it is started so that it cuts none of KOLONİ's (`uncut`)."""

import json

import pytest

from app.llm import load_first
from app.llm.load_first import LOADED_FIRST, MOST, UNCUT, marked, uncut
from app.llm.model_session import ToolServer
from tests.test_chat_flow import text
from tests.test_claude_native import claude_app  # noqa: F401  (a fixture)
from tests.test_model_session import TOOLS
from tests.test_session_resume import (
    chat,  # noqa: F401  (a fixture)
    native,  # noqa: F401  (a fixture)
    users_home,  # noqa: F401  (a fixture)
)
from tests.test_spawn import begin, spawn
from tests.test_spec_and_plan import WAYS


def as_mcp(tools) -> list[dict]:
    """The tools as every CLI was given them before."""
    return [
        {
            "name": one["function"]["name"],
            "description": one["function"]["description"],
            "inputSchema": one["function"]["parameters"],
        }
        for one in tools
    ]


@pytest.fixture
def listed(monkeypatch):
    """Each answer to a CLI's tools/list, with the tools it was made from."""
    seen = []
    real = ToolServer._handle

    async def handle(self, method, params):
        answer = await real(self, method, params)
        if method == "tools/list":
            seen.append((json.dumps(answer), self._tools))
        return answer

    monkeypatch.setattr(ToolServer, "_handle", handle)
    return seen


@WAYS
def test_only_claude_code_is_told_which_to_load_first(listed, chat, kind, native):  # noqa: F811
    if kind == "codex":  # (its stand-in lists KOLONİ's tools as it calls one)
        chat.stand.plan([{"koloni": "recall", "args": {"query": "tests"}}, {"say": "None."}])
        chat("what do you know?")
    assert listed
    for answer, tools in listed:
        if kind != "claude":
            assert answer == json.dumps({"tools": as_mcp(tools)})
            continue
        given = json.loads(answer)["tools"]
        first = {one["name"] for one in given if one.get("_meta")}
        assert first == LOADED_FIRST & {one["name"] for one in given}
        assert {"spawn_agent", "ask_user", "remember"} <= first
        assert all(
            one.pop("_meta") == {"anthropic/alwaysLoad": True} for one in given if "_meta" in one
        )
        assert given == as_mcp(tools)


def test_no_other_cli_has_a_mark_and_with_the_set_empty_claude_code_neither(monkeypatch):
    spawn = {**TOOLS[0], "function": {**TOOLS[0]["function"], "name": "spawn_agent"}}
    for command in ("codex", "copilot", "agy", "claude"):
        if command == "claude":
            assert "_meta" in ToolServer(marked(command, [spawn]), None).describe()[0]
            monkeypatch.setattr(load_first, "LOADED_FIRST", frozenset())
        described = ToolServer(marked(command, [spawn, *TOOLS]), None).describe()
        assert json.dumps(described) == json.dumps(as_mcp([spawn, *TOOLS]))


def test_each_name_of_the_set_is_a_tool_koloni_has():
    from app.agent.native_mixin import COLLABORATION_TOOLS
    from app.agent.take_in_texts import TAKE_IN_SCHEMA
    from app.toolbox.tools_at_work import (
        AGREE_FIRST_SCHEMA,
        OPEN_FOLDER_SCHEMA,
        START_PLAN_SCHEMA,
        TELL_USER_SCHEMA,
        TRY_WAYS_SCHEMA,
    )

    its = (TAKE_IN_SCHEMA, AGREE_FIRST_SCHEMA, START_PLAN_SCHEMA, TRY_WAYS_SCHEMA)
    lead = {one["function"]["name"] for one in (*its, OPEN_FOLDER_SCHEMA, TELL_USER_SCHEMA)}
    # (use_skill: given to one that has skills, `tools.skill_schemas`)
    assert lead | set(COLLABORATION_TOOLS) | {"use_skill"} >= LOADED_FIRST


@pytest.mark.parametrize(("kind", "native"), [("claude", True), ("claude", False)])
def test_claude_code_cuts_no_description(listed, chat, kind, native):  # noqa: F811
    assert chat.stand.record()["env_descriptions"] == str(MOST)
    longest = max(len(one["description"]) for _answer, tools in listed for one in as_mcp(tools))
    assert longest < MOST / 5  # (room for many more providers and models)


def test_nor_in_a_sub_agent(claude_app, wait_run, project_dir):  # noqa: F811
    client, provider, _model = claude_app(
        [{"say": "Looks fine."}],
        default_steps=[spawn("Reviewer", "Review hello.py"), text("ok")],
    )
    roles = client.get("/api/roles").json()
    reviewer = next(role["id"] for role in roles if role["name"] == "Reviewer")
    client.patch(f"/api/roles/{reviewer}", json={"provider_id": provider["id"]})
    cid, run_id = begin(client, project_dir)
    wait_run(client, cid, run_id)
    assert claude_app.record()["env_descriptions"] == str(MOST)


@pytest.mark.parametrize(
    ("own", "sent"), [("", MOST), ("9000", MOST), ("all", MOST), ("90000", 90_000)]
)
def test_a_larger_number_of_the_users_stays(monkeypatch, own, sent):
    monkeypatch.setenv(UNCUT, own)
    assert uncut() == {UNCUT: str(sent)}
