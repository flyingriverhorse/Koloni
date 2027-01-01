"""What a role's empty tile closes on a CLI run Native (0.2.4), which works with its own tools: its
web search and page reads, and the agents it opens itself, as the Tools page's switches close them.
Stand-in CLIs only: what the real ones do with their switches is measured apart."""

import pytest

from app.llm.model_native import CLAUDE_AGENTS
from app.teams.roles import ALL_TOOLS, WEB
from tests.test_agy_hook_scenarios import calls, decisions, hooked_app  # noqa: F401  (a fixture)
from tests.test_chat_flow import text
from tests.test_claude_native import (  # noqa: F401  (a fixture)
    CHECKER,
    MEASURED,
    NOTIFIED,
    claude_app,
    hooked,
    offered,
    reasons,
    start,
)
from tests.test_full_auto_judge import said
from tests.test_judge_scenarios import judged_by_local
from tests.test_lead_tiles import OWN, lead_on, lead_tiles
from tests.test_native_agent import native_app  # noqa: F401  (a fixture)
from tests.test_native_agent import start as codex_start
from tests.test_skill_scenarios import skill_dir  # noqa: F401  (a fixture)
from tests.test_spawn import role_id, spawn

WAIT = 60.0
WORKS = ("write_file", "edit_file", "run_command")
SEARCH = {"tool": "WebSearch", "input": {"query": "x"}, "result": "r"}
FETCH = {"tool": "WebFetch", "input": {"url": "https://example.com/", "prompt": "p"}, "result": "r"}


def agent(kind, **more):
    given = {"description": "d", "prompt": "p", "subagent_type": kind, **more}
    return {"tool": "Agent", "id": "toolu_sub", "input": given, "result": "r"}


def coder(app, script, tools, project_dir, wait_run, **more):
    """A Coder with these tiles alone runs `script` on `app`'s CLI, opened by an API model."""
    client, provider, *_ = app(
        script, default_steps=[spawn("Coder", "do it"), text("ok"), text("ok")], **more
    )
    client.patch(f"/api/providers/{provider['id']}", json={"for_agents": True}, headers=OWN)
    done = client.patch(
        f"/api/roles/{role_id(client, 'Coder')}",
        json={"provider_id": provider["id"], "tools": list(tools)},
        headers=OWN,
    )
    assert done.status_code == 200, done.text
    cid, run_id = codex_start(client, project_dir, None)
    snap = wait_run(client, cid, run_id, WAIT)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    return snap


def without(claude_app):  # noqa: F811
    argv = claude_app.record()["argv"]
    return set(argv[argv.index("--disallowedTools") + 1].split(","))


# --- the web and the agents of its own ------------------------------------------------------------


def test_claude_code_is_started_without_the_web_and_its_agents_and_refused_them_all_the_same(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
):
    used = [SEARCH, FETCH, agent("web-fetch"), agent("general-purpose"), NOTIFIED, {"say": "ok"}]
    coder(claude_app, used, WORKS, project_dir, wait_run, version=MEASURED)
    assert {"WebSearch", "WebFetch", *CLAUDE_AGENTS} <= without(claude_app)
    assert hooked(claude_app) == ["deny"] * 4, reasons(claude_app)
    search, *pages, opens = reasons(claude_app)
    assert "tick Search the web on it" in search
    assert all("tick Web requests or Read pages on it" in why for why in pages)
    assert "tick Open sub-agents on it" in opens


@pytest.mark.parametrize("page", ["http_request", "read_page"])
def test_claude_code_keeps_its_web_agent_where_a_page_tile_is_there_and_opens_no_other(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
    page,
):
    used = [agent("web-fetch"), agent("Explore"), agent("web-fetch", isolation="worktree"), SEARCH]
    script = [*used, NOTIFIED, {"say": "ok"}]
    coder(claude_app, script, (*WORKS, page), project_dir, wait_run, version=MEASURED)
    assert "WebSearch" in without(claude_app)
    assert not {"WebFetch", *CLAUDE_AGENTS} & without(claude_app)
    assert hooked(claude_app) == [None, "deny", "deny", "deny"], reasons(claude_app)
    assert "without isolation" in reasons(claude_app)[1]


def test_claude_code_has_them_all_where_the_tiles_are_there(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
):
    used = [SEARCH, agent("web-fetch"), agent("general-purpose"), NOTIFIED, {"say": "ok"}]
    tools = (*WORKS, *WEB, "spawn_agent")
    coder(claude_app, used, tools, project_dir, wait_run, version=MEASURED)
    assert not {"WebSearch", "WebFetch", *CLAUDE_AGENTS} & without(claude_app)
    assert hooked(claude_app) == [None] * 3, reasons(claude_app)


@pytest.mark.parametrize(
    "tools, search",
    [(WORKS, False), ((*WORKS, "web_search"), True), ((*WORKS, *WEB), True)],
)
def test_codex_is_started_without_its_search_and_never_with_the_accounts_connectors(
    native_app,  # noqa: F811
    wait_run,
    project_dir,
    tools,
    search,
):
    coder(native_app, [{"say": "ok"}], tools, project_dir, wait_run)
    argv = native_app.record()["argv"]
    assert ("web_search='disabled'" not in argv) == search
    assert argv[argv.index("features.apps=false") - 1] == "-c"


AGY_USES = [
    {"tool": "search_web", "parameters": {"query": "x"}, "output": "told"},
    {"tool": "read_url_content", "parameters": {"Url": "https://example.com/"}, "output": "told"},
    {"tool": "browser_subagent", "parameters": {"Task": "look"}},
    {"tool": "invoke_subagent", "parameters": {"Task": "x"}},
    {"say": "ok"},
]


@pytest.mark.parametrize(
    "tools, said",
    [
        (WORKS, ["deny"] * 4),
        ((*WORKS, *WEB), ["allow", "allow", "deny", "deny"]),
        ((*WORKS, "spawn_agent"), ["deny", "deny", "deny", "allow"]),
        ((*WORKS, *WEB, "spawn_agent"), ["allow"] * 4),
        # One that only reads, as the Researcher: its web tiles let agy's own search and page read
        # through, and nothing else of agy's that KOLONİ does not know.
        (("read_file", *WEB), ["allow", "allow", "deny", "deny"]),
        (("read_file", "web_search"), ["allow", "deny", "deny", "deny"]),
        (("read_file",), ["deny"] * 4),
    ],
)
def test_agy_is_held_to_the_tiles_in_its_hook(
    hooked_app,  # noqa: F811
    wait_run,
    project_dir,
    tools,
    said,
):
    snap = coder(hooked_app, AGY_USES, tools, project_dir, wait_run)
    assert decisions(hooked_app) == said, [one["result"] for one in calls(snap)]


def test_a_role_that_reads_the_web_is_not_run_inside_an_agent_without_it(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
):
    # (Claude Code is started without its web tools, its sub-agents too: opened as KOLONİ's own
    # agent, the role has them.)
    client, provider, _ = claude_app([{"say": "ok"}], version=MEASURED)
    reads = {**CHECKER, "name": "Looker", "tools": ["read_file", "read_page"]}
    for role in (CHECKER, reads):
        assert client.post("/api/roles", json=role, headers=OWN).status_code == 201
    cid, run_id = lead_on(client, project_dir, provider)
    wait_run(client, cid, run_id, WAIT)
    assert offered(claude_app) == ["koloni-checker", "koloni-looker"]
    lead_tiles(client, [one for one in ALL_TOOLS if one not in WEB])
    cid, run_id = lead_on(client, project_dir, provider)
    wait_run(client, cid, run_id, WAIT)
    assert offered(claude_app) == ["koloni-checker"]


# --- a model closed to agents still opens a page --------------------------------------------------


def test_claude_code_on_a_model_closed_to_agents_opens_a_page_and_no_agent(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
):
    client, provider, _ = claude_app(
        [agent("web-fetch"), agent("general-purpose"), NOTIFIED, {"say": "ok"}], version=MEASURED
    )
    closed = client.patch(
        f"/api/providers/{provider['id']}", json={"for_agents": False}, headers=OWN
    )
    assert closed.status_code == 200, closed.text
    cid, run_id = start(client, project_dir, provider, "full_auto")
    wait_run(client, cid, run_id, WAIT)
    assert not {*CLAUDE_AGENTS} & without(claude_app)
    assert hooked(claude_app) == [None, "deny"], reasons(claude_app)
    assert "closed to agents" in reasons(claude_app)[0]


def closed_with_checker(client, provider, its, **shut):
    """The Checker runs inside the CLI on a model of its own, `its`; then the user closes the
    provider, or rows of its list, to agents."""
    role = {**CHECKER, "provider_id": provider["id"], "model_id": its}
    made = client.post("/api/roles", json=role, headers=OWN)
    assert made.status_code == 201, made.text
    done = client.patch(f"/api/providers/{provider['id']}", json=shut, headers=OWN)
    assert done.status_code == 200, done.text


ROWS = [{"name": "open", "agents": True}, {"name": "shut", "agents": False}]


# (The Orchestrator is on the provider's default model.)
@pytest.mark.parametrize(
    "its, shut, inside, said",
    [
        ("opus", {"for_agents": False}, [], "deny"),
        ("shut", {"models": ROWS, "default_model": "open"}, [], None),
        ("open", {"models": ROWS, "default_model": "shut"}, ["koloni-checker"], None),
    ],
)
def test_a_role_whose_model_is_closed_to_agents_is_not_run_inside_claude_code(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
    its,
    shut,
    inside,
    said,
):
    client, provider, _ = claude_app(
        [agent("koloni-checker"), NOTIFIED, {"say": "ok"}], version=MEASURED
    )
    closed_with_checker(client, provider, its, **shut)
    cid, run_id = start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id, WAIT)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert offered(claude_app) == inside
    # (On an open model any agent of its own may be opened; Claude Code knows none by this name.)
    assert hooked(claude_app) == [said], reasons(claude_app)


@pytest.mark.parametrize(
    "its, shut, opens_it",
    [
        # (A role set to a provider with no list still opens there: "What Agents may use does not
        # cover" in the guide.)
        ("opus", {"for_agents": False}, True),
        ("shut", {"models": ROWS, "default_model": "open"}, False),
    ],
)
@pytest.mark.parametrize("word", [False, True])
def test_spawn_agent_holds_such_a_role_as_any_other_named_by_the_user_or_not(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
    its,
    shut,
    opens_it,
    word,
):
    named = {"provider": "Claude", "model": its, "user_named": "model"} if word else {}
    opens = {"koloni": "spawn_agent", "args": {"role": "Checker", "task": "Look.", **named}}
    client, provider, _ = claude_app(
        [opens, {"say": "ok"}], version=MEASURED, at_start={"2": [{"say": "Fine."}]}
    )
    closed_with_checker(client, provider, its, **shut)
    cid, run_id = start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id, WAIT)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    # (The Lead stands there twice where the Checker's report woke it before the look: macOS CI.)
    held = [(one["role_name"], one["provider_name"]) for one in snap["agents"]]
    opened = [one for one in held if one[0] != "Lead"]
    assert opened == ([("Checker", "Claude")] if opens_it else [])
    if not opens_it:
        assert "is not open to agents" in snap["tool_calls"][0]["result"]


OPEN = [{"name": "ours", "agents": True}, {"name": "its", "agents": True}]


# (KOLONİ cannot tell which row "opus" is: one closed, off or unlisted holds them all.)
@pytest.mark.parametrize(
    "held, shut",
    [
        (True, {"models": [{"name": "ours", "agents": False}, OPEN[1]]}),
        (True, {"models": [*OPEN, {"name": "third", "agents": False}]}),
        (True, {"models": [*OPEN, {"name": "third", "agents": True, "enabled": False}]}),
        (True, {"models": OPEN, "only_listed": True}),
        (False, {"models": OPEN}),
    ],
    ids=["its own closed", "another closed", "another off", "only these", "all open"],
)
def test_a_model_named_for_an_agent_of_its_own_does_not_get_round_the_users_list(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
    held,
    shut,
):
    used = [
        agent("web-fetch", model="opus"),
        agent("koloni-checker", model="opus"),
        agent("web-fetch"),
        agent("koloni-checker"),
    ]
    client, provider, _ = claude_app([*used, NOTIFIED, {"say": "ok"}], version=MEASURED)
    # (The Checker's model is open: it still runs inside.)
    closed_with_checker(client, provider, "its", default_model="ours", **shut)
    cid, run_id = start(client, project_dir, provider, "full_auto")
    wait_run(client, cid, run_id, WAIT)
    assert hooked(claude_app) == (["deny"] * 2 if held else [None] * 2) + [None] * 2
    assert all("leave model out" in why for why in reasons(claude_app))


# --- New skills -----------------------------------------------------------------------------------


@pytest.mark.judge
@pytest.mark.parametrize("verdict, ended", [("fine", "succeeded"), ("risky", "denied")])
def test_a_native_orchestrator_adds_a_skill_kolonis_judge_looked_at(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
    skill_dir,  # noqa: F811
    verdict,
    ended,
):
    client, provider, judge = claude_app(
        [{"koloni": "add_skill", "args": {"folder": str(skill_dir)}}, {"say": "ok"}],
        default_steps=[said(verdict)],
    )
    judged_by_local(client, provider)
    cid, run_id = start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id, WAIT)
    assert "add_skill" in claude_app.record()["tools"]
    (added,) = [one for one in snap["tool_calls"] if one["name"] == "add_skill"]
    assert (len(judge.calls), added["status"]) == (1, ended), added
    kept = [one["name"] for one in client.get("/api/skills").json()]
    assert kept == (["tidy"] if verdict == "fine" else [])
