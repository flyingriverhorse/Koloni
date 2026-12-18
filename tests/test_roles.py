import pytest

from app.teams.roles import (
    ALL_TOOLS,
    BROWSER,
    BUILTIN_ROLES,
    DIAGRAM,
    can_change_things,
    effective_tools,
    title_of,
)

READ = ["list_dir", "read_file", "search", "view_image"]  # (28e: view_image)
NOTEBOOK = ["post_note", "read_notes"]
MEMORY = ["remember", "recall"]


def test_effective_tools_is_the_intersection_in_a_fixed_order():
    assert effective_tools(["search", "write_file", "list_dir"], None) == [
        "list_dir",
        "search",
        "write_file",
    ]
    assert effective_tools(ALL_TOOLS, READ) == READ
    assert effective_tools(["write_file", "run_command"], READ) == []
    assert effective_tools(["read_file", "teleport"], None) == ["read_file"]


def test_can_change_things():
    assert can_change_things(["read_file", "edit_file"]) is True
    assert can_change_things(["run_command"]) is True
    assert can_change_things(READ + ["spawn_agent", "create_role"]) is False


def test_built_in_roles_match_the_design():
    tools = {name: list(spec.tools) for name, spec in BUILTIN_ROLES.items()}
    assert list(tools) == [
        "Lead",
        "Planner",
        "Coder",
        "Tester",
        "Reviewer",
        "Researcher",
        # slice 28a
        "Debugger",
        "Architect",
        "Security reviewer",
        "Docs writer",
        "Refactorer",
        # slice 43
        "UI designer",
        "Data analyst",
        "DevOps",
        "Spec writer",
        "Performance engineer",
        "Database engineer",
        "Dependency keeper",
        "Translator",
        "Summarizer",
        # slice 52
        "Hive keeper",
        "Scout",
        # K-takim-duzen
        "Data engineer",
        "ML engineer",
        "Data scientist",
        "Model evaluator",
        "MLOps engineer",
        # K-belge-ciktilari
        "Designer",
        # K-site-roller
        "SEO specialist",
        "Copywriter",
        "Accessibility reviewer",
        # the candidates' Judge: asked in one request, it opens and reads nothing
        "Judge",
    ]
    assert tools["Judge"] == []
    assert tools["Lead"] == list(ALL_TOOLS)
    assert tools["Planner"] == READ + [
        "spawn_agent",
        "create_role",
        "ask_user",
        "ask_folder",
        "message_agent",
        "discuss",
        *NOTEBOOK,
        *MEMORY,
    ]
    # (slice 51: the roles that try a page get the browser after their commands or web)
    # (K-drawio: who writes documents, designs or code draws diagrams, after its file tools)
    assert tools["Coder"] == READ + [
        "write_file",
        "edit_file",
        *DIAGRAM,
        "run_command",
        *BROWSER,
        "spawn_agent",
        "ask_user",
        "message_agent",
        *NOTEBOOK,
        *MEMORY,
    ]
    assert tools["Tester"] == READ + [
        "run_command",
        *BROWSER,
        "ask_user",
        "message_agent",
        *NOTEBOOK,
        *MEMORY,
    ]
    # (k-dokum-21: a Reviewer's commands are its run_command tile)
    assert tools["Reviewer"] == READ + [
        "run_command",
        "ask_user",
        "message_agent",
        *NOTEBOOK,
        *MEMORY,
    ]
    # the Researcher also looks things up on the web (slice 18c)
    assert tools["Researcher"] == READ + [
        "web_search",
        "http_request",
        "read_page",
        *BROWSER,
        "ask_user",
        "message_agent",
        *NOTEBOOK,
        *MEMORY,
    ]
    # slice 28a: who may write, who may run a command, and the tier each asks for
    talk = ["ask_user", "message_agent", *NOTEBOOK, *MEMORY]
    # K-spawn-roller (R121): six more roles open helpers; the ones that read and judge do not
    assert tools["Debugger"] == READ + [
        "write_file",
        "edit_file",
        "run_command",
        *BROWSER,
        "spawn_agent",
        *talk,
    ]
    assert tools["Architect"] == READ + ["spawn_agent", *talk]
    assert tools["Security reviewer"] == READ + ["run_command", *talk]
    assert tools["Docs writer"] == READ + ["write_file", "edit_file", *DIAGRAM, *talk]
    assert tools["Refactorer"] == READ + ["write_file", "edit_file", "run_command", *talk]
    # slice 43: the nine new roles, each with only what its work needs
    write, run = ["write_file", "edit_file"], ["run_command"]
    assert tools["UI designer"] == READ + write + ["show", *DIAGRAM, *BROWSER, *talk]
    assert tools["Data analyst"] == READ + write + ["show", *run, *talk]
    assert tools["DevOps"] == READ + write + run + ["web_search", "spawn_agent", *talk]
    assert tools["Dependency keeper"] == READ + write + run + ["web_search", *talk]
    # B-190: they write the document asked for (docs/...), as the Docs writer does
    assert tools["Spec writer"] == READ + write + ["spawn_agent", *talk]
    assert tools["Performance engineer"] == tools["Database engineer"] == tools["Refactorer"]
    assert tools["Translator"] == READ + write + talk  # (the Docs writer's, but diagrams)
    assert tools["Summarizer"] == READ + write + ["message_agent", *NOTEBOOK, *MEMORY]
    # slice 52: they keep the backlog, and change nothing in the project
    backlog = ["read_backlog", "add_task", "change_task", "assess_task"]
    assert tools["Hive keeper"] == READ + [
        "spawn_agent",
        "ask_user",
        "message_agent",
        *backlog,
        *NOTEBOOK,
        *MEMORY,
    ]
    assert tools["Scout"] == READ + [
        "ask_user",
        "message_agent",
        *backlog,
        *NOTEBOOK,
        *MEMORY,
    ]

    # K-takim-duzen: each takes an existing role's tools as they are - slice 51's browser aside,
    # which only the six roles that try a page hold, and K-drawio's diagrams, the five's
    def without_browser(name):
        return [tool for tool in tools[name] if tool not in (*BROWSER, *DIAGRAM)]

    assert tools["Data engineer"] == tools["ML engineer"] == without_browser("Coder")
    assert tools["Data scientist"] == without_browser("Researcher")
    assert tools["Model evaluator"] == without_browser("Tester")
    assert tools["MLOps engineer"] == tools["DevOps"]
    assert set(tools["Designer"]) == set(tools["UI designer"])  # K-belge-ciktilari
    # K-site-roller: the two who write change files and look at the page; the reviewer only looks
    assert tools["SEO specialist"] == tools["Copywriter"] == READ + write + [*BROWSER, *talk]
    assert tools["Accessibility reviewer"] == READ + [*BROWSER, *talk]
    # slice 81b: no tier (the Lead picks one for each job), and the group each is drawn in
    assert {name: spec.kind for name, spec in BUILTIN_ROLES.items()} == {
        "Lead": "plan",
        "Planner": "plan",
        "Coder": "build",
        "Tester": "check",
        "Reviewer": "check",
        "Researcher": "plan",
        "Debugger": "build",
        "Architect": "plan",
        "Security reviewer": "check",
        "Docs writer": "write",
        "Refactorer": "build",
        "UI designer": "build",
        "Data analyst": "check",
        "DevOps": "ops",
        "Spec writer": "write",
        "Performance engineer": "check",
        "Database engineer": "data",
        "Dependency keeper": "ops",
        "Translator": "write",
        "Summarizer": "write",
        "Hive keeper": "plan",
        "Scout": "plan",
        # K-takim-duzen: the Data, ML and Ops categories; the Model evaluator checks
        "Data engineer": "data",
        "ML engineer": "ml",
        "Data scientist": "ml",
        "Model evaluator": "check",
        "MLOps engineer": "ops",
        "Designer": "build",
        "SEO specialist": "build",
        "Copywriter": "build",
        "Accessibility reviewer": "check",
        "Judge": "plan",  # (never "check": it is no one who checks at "Who checks?")
    }


def roles(client):
    return {r["name"]: r for r in client.get("/api/roles").json()}


def test_built_in_roles_exist_after_startup(client):
    listed = client.get("/api/roles").json()
    # (Then migration 0103's two experts: the user's own roles.)
    assert [r["name"] for r in listed] == [*BUILTIN_ROLES, "MLflow expert", "Databricks expert"]
    assert len(BUILTIN_ROLES) == 32
    assert all(r["builtin"] and not r["created_by_agent"] for r in listed[:32])
    assert roles(client)["Reviewer"]["tools"] == [
        *READ,
        "run_command",
        "ask_user",
        "message_agent",
        *NOTEBOOK,
        *MEMORY,
    ]
    assert roles(client)["Reviewer"]["description"]


def test_create_edit_and_delete_a_role(client):
    created = client.post(
        "/api/roles",
        json={
            "name": " Documenter ",
            "description": "Writes docs",
            "instructions": "Write clearly.",
            "tools": ["write_file", "read_file"],
        },
    )
    assert created.status_code == 201
    role = created.json()
    assert (role["name"], role["tools"], role["builtin"]) == (
        "Documenter",
        ["read_file", "write_file"],
        False,
    )

    patched = client.patch(
        f"/api/roles/{role['id']}",
        json={"name": "Doc writer", "description": "Docs", "tools": ["read_file"]},
    )
    assert (patched.json()["name"], patched.json()["tools"]) == ("Doc writer", ["read_file"])
    assert patched.json()["instructions"] == "Write clearly."

    assert client.delete(f"/api/roles/{role['id']}").status_code == 204
    assert "Doc writer" not in roles(client)
    assert client.delete(f"/api/roles/{role['id']}").status_code == 404


@pytest.mark.parametrize(
    "body, status, message",
    [
        (
            {"name": "  ", "description": "d", "instructions": "", "tools": ["read_file"]},
            422,
            "name is empty",
        ),
        (
            {"name": "x" * 61, "description": "d", "instructions": "", "tools": ["read_file"]},
            422,
            "at most 60",
        ),
        (
            {"name": "Flyer", "description": "d", "instructions": "", "tools": ["teleport"]},
            422,
            "unknown tool: teleport",
        ),
        (
            {"name": "reviewer", "description": "d", "instructions": "", "tools": ["read_file"]},
            409,
            "already a role named Reviewer",
        ),
        (
            {"name": "Idle", "description": "d", "instructions": "", "tools": []},
            422,
            "at least one tool",
        ),
    ],
)
def test_invalid_roles_are_refused_with_a_reason(client, body, status, message):
    r = client.post("/api/roles", json=body)
    assert r.status_code == status and message in r.json()["detail"]


def test_built_in_roles_can_be_edited_and_reset_but_not_renamed_or_deleted(client):
    reviewer = roles(client)["Reviewer"]
    edited = client.patch(
        f"/api/roles/{reviewer['id']}",
        json={"tools": [*READ, "run_command"], "instructions": "Be strict."},
    )
    assert edited.json()["tools"] == [*READ, "run_command"]

    renamed = client.patch(f"/api/roles/{reviewer['id']}", json={"name": "Critic"})
    assert (
        renamed.status_code == 422 and "built-in roles keep their name" in renamed.json()["detail"]
    )
    deleted = client.delete(f"/api/roles/{reviewer['id']}")
    assert deleted.status_code == 409 and "cannot be deleted" in deleted.json()["detail"]

    reset = client.post(f"/api/roles/{reviewer['id']}/reset")
    assert reset.json()["tools"] == [
        *READ,
        "run_command",
        "ask_user",
        "message_agent",
        *NOTEBOOK,
        *MEMORY,
    ]
    assert reset.json()["instructions"] == BUILTIN_ROLES["Reviewer"].instructions


def test_only_built_in_roles_can_be_reset(client):
    role = client.post(
        "/api/roles",
        json={"name": "Temp", "description": "d", "instructions": "", "tools": ["read_file"]},
    ).json()
    r = client.post(f"/api/roles/{role['id']}/reset")
    assert r.status_code == 409 and "only built-in roles" in r.json()["detail"]


def test_role_changes_need_an_allowed_origin(client):
    r = client.post(
        "/api/roles",
        headers={"Origin": "http://evil.example"},
        json={"name": "X", "description": "d", "instructions": "", "tools": ["read_file"]},
    )
    assert r.status_code == 403


def test_no_role_can_be_named_so_that_it_reads_as_the_user():
    import pytest as _pytest

    from app.teams.roles import check_name

    for name in ("You", "the  user", "User", "KOLONI"):
        with _pytest.raises(ValueError, match="cannot be a role's name"):
            check_name(name)
    assert check_name("User tester") == "User tester"


def test_two_old_names_that_read_alike_open_neither_in_the_others_place(tmp_path):
    from sqlalchemy.orm import Session

    from app.db.models import Role
    from app.db.session import make_engine, upgrade_db
    from app.teams.roles import find_role

    db = tmp_path / "r.db"
    upgrade_db(db)
    with Session(make_engine(db)) as session:
        zero_width, bidi = chr(0x200B), chr(0x202E)
        session.add(
            Role(name=f"Co{zero_width}der", description="", instructions="", tools=["read_file"])
        )
        session.commit()
        # one old name reads as "Co der": it is found by what agents are shown
        assert find_role(session, "co der").name == f"Co{zero_width}der"
        session.add(
            Role(name=f"Co{bidi}der", description="", instructions="", tools=["write_file"])
        )
        session.commit()
        assert find_role(session, "Co der") is None


CORE_ROLES = ("Coder", "Tester", "Reviewer", "Debugger", "Security reviewer")


def test_every_tool_of_a_built_in_role_is_the_users(client):
    # (0.2.1, the user: what a role can do is its tiles alone - the five roles KOLONİ's ready
    # recipes use, locked till then (Karar 5), are no exception.)
    from tests.test_chat_teams_scenarios import OWN

    tester = roles(client)["Tester"]
    assert "locked_tools" not in tester
    kept = [one for one in tester["tools"] if one != "run_command"]
    taken = client.patch(f"/api/roles/{tester['id']}", json={"tools": kept}, headers=OWN)
    assert taken.status_code == 200, taken.text
    assert roles(client)["Tester"]["tools"] == kept
    # Its other tools are the user's too: one taken away, one given.
    browser_off = [one for one in kept if one not in BROWSER] + ["web_search"]
    changed = client.patch(f"/api/roles/{tester['id']}", json={"tools": browser_off}, headers=OWN)
    assert changed.status_code == 200, changed.text
    assert "web_search" in changed.json()["tools"] and "browser_open" not in changed.json()["tools"]
    coder = roles(client)["Coder"]
    only = client.patch(f"/api/roles/{coder['id']}", json={"tools": ["read_file"]}, headers=OWN)
    assert only.status_code == 200, only.text
    assert only.json()["tools"] == ["read_file"]


def test_each_built_in_role_but_the_lead_and_the_planner_can_be_switched_off(client):
    from tests.test_chat_teams_scenarios import OWN

    # (On, as it is: no change, no refusal - the page's form sends it unchanged.)
    reviewer = roles(client)["Reviewer"]
    assert (
        client.patch(
            f"/api/roles/{reviewer['id']}",
            json={"enabled": True, "instructions": "Be strict."},
            headers=OWN,
        ).status_code
        == 200
    )
    for name in CORE_ROLES:
        role = roles(client)[name]
        assert role["enabled"] is True
        off = client.patch(f"/api/roles/{role['id']}", json={"enabled": False}, headers=OWN)
        assert off.status_code == 200, off.text
        assert roles(client)[name]["enabled"] is False
    # The Lead and the Planner stay always there (`roles.ALWAYS`).
    planner = roles(client)["Planner"]
    refused = client.patch(f"/api/roles/{planner['id']}", json={"enabled": False}, headers=OWN)
    assert refused.status_code == 422 and "always there" in refused.json()["detail"]


def test_reset_of_a_built_in_role_gives_its_tools_back(client):
    from tests.test_chat_teams_scenarios import OWN

    debugger = roles(client)["Debugger"]
    client.patch(
        f"/api/roles/{debugger['id']}", json={"instructions": "Mine.", "tools": READ}, headers=OWN
    )
    reset = client.post(f"/api/roles/{debugger['id']}/reset", headers=OWN)
    assert reset.status_code == 200, reset.text
    assert reset.json()["tools"] == list(BUILTIN_ROLES["Debugger"].tools)


def test_a_users_role_and_a_built_in_one_that_is_no_core_one_are_the_users(client):
    from tests.test_chat_teams_scenarios import OWN

    mine = client.post(
        "/api/roles",
        json={
            "name": "Checker",
            "description": "d",
            "instructions": "",
            "tools": ["read_file", "run_command"],
        },
        headers=OWN,
    ).json()
    assert (
        client.patch(
            f"/api/roles/{mine['id']}", json={"tools": ["read_file"]}, headers=OWN
        ).status_code
        == 200
    )
    assert (
        client.patch(f"/api/roles/{mine['id']}", json={"enabled": False}, headers=OWN).status_code
        == 200
    )
    analyst = roles(client)["Data analyst"]
    assert (
        client.patch(
            f"/api/roles/{analyst['id']}", json={"enabled": False}, headers=OWN
        ).status_code
        == 200
    )


def test_a_ready_recipe_whose_role_is_off_is_refused_with_why_as_it_starts(
    make_client, wait_run, project_dir
):
    """With the Debugger off, the ready Bugfix cannot open its first step: the spawn call that
    would start it fails and says why, and where the user changes it - no new check, the recipe's
    own (`AgentRunner._start_runs`)."""
    from tests.conftest import ready_recipe
    from tests.test_chat_flow import text
    from tests.test_chat_teams_scenarios import OWN, teams_of
    from tests.test_recipe_run_scenarios import LEAD, by_call, manual
    from tests.test_spawn import opens

    client, _model = make_client({"Lead": opens(LEAD), LEAD: [text("could not")]})
    bugfix = ready_recipe(client, "Bugfix")
    debugger = roles(client)["Debugger"]
    assert (
        client.patch(
            f"/api/roles/{debugger['id']}", json={"enabled": False}, headers=OWN
        ).status_code
        == 200
    )
    cid, run_id = manual(client, project_dir, (teams_of(client)["Web app"], bugfix))
    snap = wait_run(client, cid, run_id)
    ((status, said),) = by_call(snap)
    assert status == "failed", said
    assert "the Bugfix recipe of Web app cannot run" in said, said
    assert "no role that is on to open" in said and "Agents page" in said, said
    # (Its row never started: no step strip, only the Orchestrator's failed call and its answer.)
    assert snap["conversation"]["teams"][0]["state"] is None


def test_where_the_lead_decides_its_picks_are_no_fence_for_a_built_in_role():
    """The user, 26 Nov: in a chat the Orchestrator picks the teams of, any built-in role opens
    beside them; a role of the user's own keeps to them, none opens only in teams it may not
    pick, and Manual keeps to the teams as before."""
    from app.db.models import Role, Team
    from app.teams.roles import Door, closed

    web, quality = (
        Team(name="Web app", lead_may_pick=True),
        Team(name="Quality", lead_may_pick=True),
    )
    docs = Team(name="Docs", lead_may_pick=False)

    def role(name, builtin, *teams):
        return Role(name=name, builtin=builtin, enabled=True, teams=list(teams))

    def why(one, door):
        said = closed(one, door, frozenset())
        return said and said.split(" (")[0].split(" role ")[1]

    picked, unpicked, manual = Door([web], lead=True), Door([], lead=True), Door([web])
    only = "is only in teams the Orchestrator may not pick"
    outside = "is neither in nor the lead of any of this chat's teams"
    cases = [  # (picked, before the pick, Manual)
        (role("Coder", True, web, quality), [None, None, None]),
        (role("Architect", True), [None, None, outside]),
        (role("Security reviewer", True, quality), [None, None, outside]),
        (role("Translator", True, docs), [only, only, outside]),
        (role("Forager", False, quality), [outside, None, outside]),
        (role("Helper", False), [outside, None, outside]),
        (role("Scribe", False, docs), [only, only, outside]),
        (role("Pair", False, web), [None, None, None]),
    ]
    for one, wanted in cases:
        assert [why(one, door) for door in (picked, unpicked, manual)] == wanted, one.name
    # Named in the user's message, any role opens - whatever its teams.
    assert closed(role("Scribe", False, docs), picked, frozenset({"scribe"})) is None
    # A team's lead is no member of its team, but its own (G27, live: "the Backend / API lead role
    # is in none of this chat's teams (Web app, Backend / API)").
    lead = Role(id="r-web-lead", name="Web app lead", builtin=False, enabled=True, teams=[])
    web.lead_role_id = lead.id
    assert [why(lead, door) for door in (picked, manual)] == [None, None]


def test_title_of_names_the_lead_and_a_teams_lead_for_people_only():
    # K-isimler: the role's own name stays "Lead"; a team's lead reads by its team.
    assert title_of("Lead") == "Orchestrator"
    assert title_of("Docs lead", "Docs") == "Docs lead"
    assert title_of("Docs lead") == "Docs lead"
    assert title_of("Coder 2") == "Coder 2"
    assert title_of("Lead", "Web app") == "Web app lead"


def test_a_tester_without_run_commands_at_a_ready_recipes_test_step_passes_on_reading(
    make_client, wait_run, project_dir
):
    """Its tile is the user's: unticked, KOLONİ does not hold the Tester to a test run of its own
    (`_held_to_run`) - it is not told a pass needs one, nor held by "ran no test"; nothing else
    marks it either (the guide says so: docs/agents/roles.md, Tools)."""
    from app.agent.words import RAN_NOTHING, RUN_TO_PASS
    from tests.fakes import ScriptedExecutor
    from tests.test_chat_flow import text
    from tests.test_chat_teams_scenarios import OWN
    from tests.test_recipe_proof_scenarios import (
        BACKEND,
        NONE,
        PASSED,
        REPRO,
        WEB,
        agent,
        bugfix_run,
        opened,
        scripts,
    )
    from tests.test_recipe_run_scenarios import by_call
    from tests.test_spawn import led_by

    client, _model = led_by(make_client, BACKEND, WEB)(
        scripts([text(NONE)]), executor=ScriptedExecutor([REPRO, PASSED])
    )
    tester = roles(client)["Tester"]
    without = [one for one in tester["tools"] if one != "run_command"]
    assert (
        client.patch(f"/api/roles/{tester['id']}", json={"tools": without}, headers=OWN).status_code
        == 200
    )
    cid, run_id = bugfix_run(client, project_dir)
    snap = wait_run(client, cid, run_id)
    assert opened(snap) == ["Debugger", "Coder", "Tester", "Reviewer"], by_call(snap)
    assert RUN_TO_PASS not in agent(snap, "Tester")["task"]
    assert RAN_NOTHING not in (agent(snap, "Tester")["findings"] or [])
    assert snap["conversation"]["teams"][0]["state"]["status"] == "done"
