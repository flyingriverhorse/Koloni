import pytest

from app.teams.roles import (
    ALL_TOOLS,
    BROWSER,
    BUILTIN_ROLES,
    COMPUTER,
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
    ]
    web = ["web_search", "http_request", "read_page"]
    assert tools["Lead"] == list(ALL_TOOLS)
    assert tools["Planner"] == READ + [
        "spawn_agent",
        "create_role",
        "ask_user",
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
        "show",
        *DIAGRAM,
        "run_command",
        *web,
        *BROWSER,
        *COMPUTER,
        "spawn_agent",
        "ask_user",
        "message_agent",
        *NOTEBOOK,
        *MEMORY,
    ]
    assert tools["Tester"] == READ + [
        "run_command",
        *BROWSER,
        *COMPUTER,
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
        *COMPUTER,
        "ask_user",
        "message_agent",
        *NOTEBOOK,
        *MEMORY,
    ]
    # slice 28a: who may write, who may run a command, and the tier each asks for
    talk = ["ask_user", "message_agent", *NOTEBOOK, *MEMORY]
    # K-spawn-roller (R121): six more roles open helpers; the ones that read and judge do not (0.2.4:
    # and each that writes and runs commands)
    assert tools["Debugger"] == READ + [
        "write_file",
        "edit_file",
        "run_command",
        *web,
        *BROWSER,
        *COMPUTER,
        "spawn_agent",
        *talk,
    ]
    assert tools["Architect"] == READ + ["spawn_agent", *talk]
    assert tools["Security reviewer"] == READ + ["run_command", *talk]
    assert tools["Docs writer"] == READ + ["write_file", "edit_file", *DIAGRAM, *talk]
    # slice 43: the nine new roles, each with only what its work needs (0.2.4: and the web with the
    # commands, as an empty tile closes a Native CLI's own)
    write, run = ["write_file", "edit_file"], ["run_command", *web]
    assert tools["Refactorer"] == READ + write + run + ["spawn_agent", *talk]
    assert tools["UI designer"] == READ + write + ["show", *DIAGRAM, *BROWSER, *COMPUTER, *talk]
    assert tools["Data analyst"] == READ + write + ["show", *run, "spawn_agent", *talk]
    assert tools["DevOps"] == tools["Refactorer"]
    assert tools["Dependency keeper"] == tools["Refactorer"]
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
    # which only the six roles that try a page hold, and K-drawio's diagrams, the five's; the Coder's show
    def without_browser(name):
        return [tool for tool in tools[name] if tool not in (*BROWSER, *COMPUTER, *DIAGRAM, "show")]

    assert tools["Data engineer"] == tools["ML engineer"] == without_browser("Coder")
    assert tools["Data scientist"] == without_browser("Researcher")
    assert tools["Model evaluator"] == without_browser("Tester")
    assert tools["MLOps engineer"] == tools["DevOps"]
    assert set(tools["Designer"]) == set(tools["UI designer"])  # K-belge-ciktilari
    # K-site-roller: the two who write change files and look at the page; the reviewer only looks
    assert (
        tools["SEO specialist"]
        == tools["Copywriter"]
        == READ + write + [*BROWSER, *COMPUTER, *talk]
    )
    assert tools["Accessibility reviewer"] == READ + [*BROWSER, *COMPUTER, *talk]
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
        "Data analyst": "data",
        "DevOps": "ops",
        "Spec writer": "write",
        "Performance engineer": "build",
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
    }


def roles(client):
    return {r["name"]: r for r in client.get("/api/roles").json()}


def test_built_in_roles_exist_after_startup(client):
    listed = client.get("/api/roles").json()
    # (Then migration 0103's two experts: the user's own roles.)
    assert [r["name"] for r in listed] == [*BUILTIN_ROLES, "MLflow expert", "Databricks expert"]
    assert len(BUILTIN_ROLES) == 31
    assert all(r["builtin"] and not r["created_by_agent"] for r in listed[:31])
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
    from tests.kept_helpers import OWN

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


def test_each_built_in_role_but_the_lead_can_be_switched_off(client):
    from tests.kept_helpers import OWN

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
    # k-uzman-kutucuk: the Planner too, as any role; the Lead stays always there (`roles.ALWAYS`).
    planner = roles(client)["Planner"]
    off = client.patch(f"/api/roles/{planner['id']}", json={"enabled": False}, headers=OWN)
    assert off.status_code == 200, off.text
    assert roles(client)["Planner"]["enabled"] is False
    lead = roles(client)["Lead"]
    refused = client.patch(f"/api/roles/{lead['id']}", json={"enabled": False}, headers=OWN)
    assert refused.status_code == 422 and "always there" in refused.json()["detail"]


def test_reset_of_a_built_in_role_gives_its_tools_back(client):
    from tests.kept_helpers import OWN

    debugger = roles(client)["Debugger"]
    client.patch(
        f"/api/roles/{debugger['id']}", json={"instructions": "Mine.", "tools": READ}, headers=OWN
    )
    reset = client.post(f"/api/roles/{debugger['id']}/reset", headers=OWN)
    assert reset.status_code == 200, reset.text
    assert reset.json()["tools"] == list(BUILTIN_ROLES["Debugger"].tools)


def test_a_users_role_and_any_other_built_in_one_are_the_users(client):
    from tests.kept_helpers import OWN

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


def test_a_role_that_is_off_opens_only_where_the_users_message_names_it():
    """The user, 26 Nov (0.2.1: no teams): any role that is on opens; one that is off only where
    the chat's user named it; the Lead always (the Planner as any role, k-uzman-kutucuk)."""
    from app.db.models import Role
    from app.teams.roles import closed

    def role(name, enabled=True, builtin=True):
        return Role(name=name, builtin=builtin, enabled=enabled)

    off = (
        "the Scribe role is off: it is opened only in a chat where the user named it, in a "
        "message or in their answer to a question of yours"
    )
    assert closed(role("Coder"), frozenset()) is None
    assert closed(role("Scribe", False, False), frozenset()) == off
    assert closed(role("Scribe", False, False), frozenset({"scribe"})) is None
    assert closed(role("Planner", False), frozenset()) is not None
    assert closed(role("Planner", False), frozenset({"planner"})) is None
    assert closed(role("Lead", False), frozenset()) is None


def test_title_of_names_the_lead_for_people_only():
    # K-isimler: the role's own name stays "Lead".
    assert title_of("Lead") == "Orchestrator"
    assert title_of("Docs lead") == "Docs lead"
    assert title_of("Coder 2") == "Coder 2"
