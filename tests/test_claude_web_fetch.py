"""Claude Code run Native has no WebFetch of its own any more (2.1.358): it opens a page with its
own sub-agent type `web-fetch`, whose only tool that is. A role that holds a page-reading tile may
start that one and no other; what it opens is looked at as a page the role opens itself."""

import json

import pytest

from app.agent.approvals_mixin import CLAUDE_WEB_OF
from app.agent.planning_mixin import SWITCHED_OFF
from app.config import load_settings
from app.llm.claude_skills import WEB_FETCH
from tests.test_chat_flow import text
from tests.test_claude_native import (  # noqa: F401  (a fixture)
    CHECKER,
    MEASURED,
    NOTIFIED,
    agents_given,
    claude_app,
    hooked,
    reasons,
    start,
)
from tests.test_lead_tiles import OWN
from tests.test_spawn import role_id, spawn

URL = "https://example.com/csv"
INSIDE = {"parent": "toolu_sub", "agent_type": "web-fetch"}
WAIT = 60.0


def opens(kind="web-fetch", **more):
    given = {"description": "Read the page", "prompt": f"Read {URL}", "subagent_type": kind}
    return {"tool": "Agent", "id": "toolu_sub", "input": {**given, **more}, "result": "It is csv."}


def fetches(url=URL):
    return {"tool": "WebFetch", "input": {"url": url, "prompt": "p"}, "result": "csv", **INSIDE}


def asked_by(claude_app, wait_run, project_dir, script, tools=None, off=None, version=MEASURED):  # noqa: F811
    """The rows of a Researcher (`tools`: with these alone) run on Claude Code by `script`."""
    client, provider, _ = claude_app(
        [*script, {"say": "done"}],
        default_steps=[spawn("Researcher", "look it up"), text("ok")],
        version=version,
    )
    change = {"provider_id": provider["id"], **({"tools": tools} if tools else {})}
    patched = client.patch(f"/api/roles/{role_id(client, 'Researcher')}", json=change, headers=OWN)
    assert patched.status_code == 200, patched.text
    if off:
        client.put(f"/api/builtin-tools/{off}", json={"on": False}, headers=OWN)
    cid, run_id = start(client, project_dir, None, "full_auto")
    snap = wait_run(client, cid, run_id, WAIT)
    return [one for one in snap["tool_calls"] if one["name"].startswith("claude__")]


def test_the_researcher_opens_a_page_with_claude_codes_own_web_agent(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
):
    outer, inner = asked_by(claude_app, wait_run, project_dir, [opens(), fetches(), NOTIFIED])
    assert hooked(claude_app) == [None, None], reasons(claude_app)
    assert (outer["name"], outer["status"]) == ("claude__Agent", "succeeded")
    assert json.loads(outer["arguments"])["description"] == "Read the page"
    assert (inner["name"], inner["parent_call_id"]) == ("claude__WebFetch", outer["id"])


# How a sub-agent of its own gives its report back (2.1.358, live on 26 Dec 2026).
def hands_back(report, **inside):
    return {"tool": "SubagentHandback", "input": {"message": report}, "result": "ok", **inside}


@pytest.mark.parametrize("report", ["It is csv.", f"file_path: /etc/x, see {URL}"])
def test_it_gives_its_report_back(claude_app, wait_run, project_dir, report):  # noqa: F811
    script = [opens(), fetches(), hands_back(report, **INSIDE), NOTIFIED]
    rows = asked_by(claude_app, wait_run, project_dir, script)
    assert hooked(claude_app) == [None, None, None], reasons(claude_app)
    assert {one["status"] for one in rows} == {"succeeded"}, rows


def test_a_role_run_inside_claude_code_gives_its_report_back(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
):
    inside = {"parent": "toolu_sub", "agent_type": "koloni-checker"}
    client, provider, _ = claude_app(
        [opens("koloni-checker"), hands_back("Fine.", **inside), NOTIFIED, {"say": "done"}],
        version=MEASURED,
    )
    assert client.post("/api/roles", json=CHECKER, headers=OWN).status_code == 201
    cid, run_id = start(client, project_dir, provider, "full_auto")
    wait_run(client, cid, run_id, WAIT)
    assert hooked(claude_app) == [None, None], reasons(claude_app)


def test_kolonis_own_address_is_refused_inside_it_too(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
    settings_env,
):
    page = f"http://127.0.0.1:{load_settings(settings_env).port}/api/settings"
    _outer, inner = asked_by(claude_app, wait_run, project_dir, [opens(), fetches(page)])
    assert hooked(claude_app) == [None, "deny"]
    assert (inner["name"], inner["status"]) == ("claude__WebFetch", "denied")


@pytest.mark.parametrize(
    ("agent", "tools", "why"),
    [
        (opens("general-purpose"), None, "has no Run commands tile nor write tiles"),
        (opens("Web-Fetch"), None, "has no Run commands tile nor write tiles"),
        (opens("koloni:web-fetch"), None, "has no Run commands tile nor write tiles"),
        # (it would work elsewhere, or in a worktree)
        (opens(isolation="remote"), None, "without isolation"),
        # (it only searches: no page)
        (opens(), ["read_file", "web_search"], "opens no web pages: tick Web requests or"),
    ],
)
def test_no_other_sub_agent_and_none_for_a_role_that_opens_no_page(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
    agent,
    tools,
    why,
):
    (row,) = asked_by(claude_app, wait_run, project_dir, [agent], tools)
    assert (hooked(claude_app), row["status"]) == (["deny"], "denied")
    assert why in row["result"] and why in reasons(claude_app)[0]


def test_a_run_is_given_kolonis_own_web_agent_and_no_role(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
):
    rows = asked_by(claude_app, wait_run, project_dir, [])
    given = agents_given(claude_app.record()["argv"])
    assert given == {"web-fetch": WEB_FETCH} and WEB_FETCH["tools"] == ["WebFetch"]
    assert rows == []  # (nothing of it is said in the chat)


@pytest.mark.parametrize(
    "more, why",
    [({"off": "http_request"}, SWITCHED_OFF), ({"version": "2.1.310"}, "no page is opened here")],
)
def test_a_run_with_no_web_fetch_or_an_older_claude_code_is_given_none(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
    more,
    why,
):
    (row,) = asked_by(claude_app, wait_run, project_dir, [opens()], **more)
    assert agents_given(claude_app.record()["argv"]) is None
    assert (hooked(claude_app), row["status"]) == (["deny"], "denied")
    assert why in row["result"]


def test_the_switch_off_lets_no_role_without_the_tile_open_a_page(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
):
    # (The run was given KOLONİ's web agent, and the switch went off after: nothing is let through.)
    client, provider, _ = claude_app(
        [opens(), {"tool": "WebFetch", "input": {"url": URL, "prompt": "p"}, "result": "csv"}]
        + [{"say": "done"}],
        default_steps=[spawn("Researcher", "look it up"), text("ok")],
        version=MEASURED,
    )
    change = {"provider_id": provider["id"], "tools": ["read_file", "web_search"]}
    role = role_id(client, "Researcher")
    assert client.patch(f"/api/roles/{role}", json=change, headers=OWN).status_code == 200
    from app.db.models import Flag

    runner = client.app.state.runner
    approve = runner._approve

    async def off_first(*args, **kwargs):
        with client.app.state.session_factory() as session:
            session.merge(Flag(name="tool_off:http_request", value="1"))
            session.commit()
        return await approve(*args, **kwargs)

    runner._approve = off_first
    cid, run_id = start(client, project_dir, None, "full_auto")
    snap = wait_run(client, cid, run_id, WAIT)
    assert agents_given(claude_app.record()["argv"]) == {"web-fetch": WEB_FETCH}
    assert hooked(claude_app) == ["deny", "deny"]
    rows = [one for one in snap["tool_calls"] if one["name"].startswith("claude__")]
    assert all(SWITCHED_OFF in one["result"] for one in rows) and len(rows) == 2


def test_the_tiles_that_open_a_page_are_these():
    assert {one for one, tool in CLAUDE_WEB_OF.items() if tool == "WebFetch"} == {
        "http_request",
        "read_page",
    }
