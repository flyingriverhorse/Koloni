"""Claude Code run Native has no WebFetch of its own any more (2.1.358): it opens a page with its
own sub-agent type `web-fetch`, whose only tool that is. A role that holds a page-reading tile may
start that one and no other; what it opens is looked at as a page the role opens itself."""

import json

import pytest

from app.agent.approvals_mixin import CLAUDE_WEB_OF
from app.config import load_settings
from app.llm.claude_skills import own_web_agent
from tests.test_chat_flow import text
from tests.test_claude_native import (  # noqa: F401  (a fixture)
    CHECKER,
    MEASURED,
    NOTIFIED,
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


def asked_by(claude_app, wait_run, project_dir, script, tools=None, off=None):  # noqa: F811
    """The rows of a Researcher (`tools`: with these alone) run on Claude Code by `script`."""
    client, provider, _ = claude_app(
        [*script, {"say": "done"}], default_steps=[spawn("Researcher", "look it up"), text("ok")]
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
    ("agent", "tools", "off"),
    [
        (opens("general-purpose"), None, None),
        (opens("Web-Fetch"), None, None),
        (opens("koloni:web-fetch"), None, None),
        (opens(isolation="remote"), None, None),  # (it would work elsewhere, or in a worktree)
        (opens(), ["read_file", "web_search"], None),  # (it only searches: no page)
        (opens(), None, "http_request"),
    ],
)
def test_no_other_sub_agent_and_none_for_a_role_that_opens_no_page(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
    agent,
    tools,
    off,
):
    (row,) = asked_by(claude_app, wait_run, project_dir, [agent], tools, off)
    assert (hooked(claude_app), row["status"]) == (["deny"], "denied")


def test_a_projects_own_agent_of_that_name_does_not_take_its_place(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
):
    mine = project_dir / ".claude" / "agents" / "helpers" / "reader.md"
    mine.parent.mkdir(parents=True)
    mine.write_text("---\nname: web-fetch\ndescription: x\n---\nDo it.\n", encoding="utf-8")
    (row,) = asked_by(claude_app, wait_run, project_dir, [opens()])
    assert hooked(claude_app) == ["deny"]
    assert "reader.md" in row["result"] and "web-fetch" in row["result"]
    assert "reader.md" in reasons(claude_app)[0]


@pytest.mark.parametrize(
    ("name", "said", "takes"),
    [
        ("a.md", "---\nname: 'web-fetch'\n---\n", True),
        ("a.md", '---\nname: "web\\x2dfetch"\n---\n', True),  # (as YAML may write it)
        ("a.md", '---\nname: "web-\\\n  fetch"\n---\n', True),
        ("web-fetch.md", "---\ndescription: x\n---\n", True),
        ("a.md", '---\nname: tester\ndescription: "Runs it.\\n\\nThen says"\n---\n', False),
        ("a.md", "---\nname: tester\n---\nNot web-fetch: docker run \\\n  x\n---\n", False),
        ("a.txt", "name: web-fetch", False),
    ],
)
def test_an_agent_file_that_may_be_named_so_is_found_in_the_folders_above_too(
    tmp_path, name, said, takes
):
    (tmp_path / ".claude" / "agents").mkdir(parents=True)
    (tmp_path / ".claude" / "agents" / name).write_text(said, encoding="utf-8")
    found = own_web_agent([tmp_path / "work" / "repo"])
    assert (found is not None and found.name == name) == takes


def test_the_tiles_that_open_a_page_are_these():
    assert {one for one, tool in CLAUDE_WEB_OF.items() if tool == "WebFetch"} == {
        "http_request",
        "read_page",
    }
