"""A role of one chat, from the first tool call to the user's choice."""

from dataclasses import replace

import pytest
from fastapi import HTTPException
from sqlalchemy import select
from starlette.requests import Request

from app.agent import chat_roles
from app.agent.ctx import Ctx
from app.agent.lead_tools_mixin import LINE_MOST
from app.agent.words import OWN_ROLES, ROLE_TO_KEEP
from app.api.conversations import _delete_for_good, _remove
from app.api.roles import keep_role
from app.api.roles import new_role as new_lasting
from app.db.models import Agent, Conversation, Flag, McpServer, Project, Provider, Role, Run, Skill
from app.shapes.schemas import RoleIn
from app.teams.roles import find_role, grants, lasting_job, list_roles, named_role
from app.teams.team import would_run
from app.toolbox.tools import ToolError
from tests.kept_helpers import OWN
from tests.test_chat_flow import text
from tests.test_conversation_delete import delete
from tests.test_plain_chat_scenarios import plain, say
from tests.test_spawn import begin, call, names, new_role, spawn, step

CHECK = {"name": "Checker", "tools": ["read_file"]}
PROPOSE = {"role": "Checker", "why": "It spotted the missing tests."}


def asked_on(app):
    return Request({"type": "http", "app": app, "headers": []})


@pytest.fixture
def lead(app):
    with app.state.session_factory() as session:
        session.add_all([Conversation(id="here"), Conversation(id="away")])
        session.flush()
        session.add(Run(id="turn", conversation_id="here"))
        session.commit()
        maker = find_role(session, "Lead")
        return Ctx("turn", "here", None, "lead", "Lead", tuple(maker.tools), 0)


def test_numbers_only_hidden_collisions_and_leaves_existing_agents_alone(app, lead):
    runner = app.state.runner
    runner._create_role(lead, CHECK)
    with app.state.session_factory() as session:
        session.add(Run(id="other", conversation_id="away"))
        session.commit()
        other = replace(lead, cid="away", run_id="other")
        assert "Checker" not in runner._open_roles(session, other)
        with pytest.raises(ToolError, match="neither an agent"):
            runner._discuss_role(session, other, "Checker", {}, "", frozenset())
        _, said = runner._create_role(other, CHECK)
        assert 'created role "Checker 2"' in said
        saved = new_lasting(session, asked_on(app), RoleIn(**CHECK))
        session.commit()
        assert saved.name == "Checker 3"
        assert named_role(session, "Checker", lead.cid).name == "Checker"
        assert named_role(session, "Checker", other.cid) is None
        assert named_role(session, "Checker 2", lead.cid) is None
        assert named_role(session, "Checker 3", other.cid) == saved


@pytest.mark.anyio
async def test_scoped_lookup_proposal_and_keep(app, lead):
    runner = app.state.runner
    runner._create_role(lead, CHECK)
    with pytest.raises(ToolError, match="already"):
        runner._create_role(lead, CHECK)
    with app.state.session_factory() as session:
        role = named_role(session, "CHECKER", "here")
        assert role.chat_id == "here" and role not in list_roles(session, "away")
        assert named_role(session, "Checker", "away") is None
        assert find_role(session, "Checker") is None
        # (one no agent worked in may be proposed: its maker did the first round itself)
        assert chat_roles.ready(session, "here") == [role]
        with pytest.raises(HTTPException) as exc:
            await keep_role(role.id, asked_on(app), session)
        assert exc.value.status_code == 409
        assert "suggest_role" in names(runner._offered(lead, lead.tools))
        child = replace(lead, role=role.name, depth=1, tools=("read_file",))
        assert "suggest_role" not in names(runner._offered(child, child.tools))
        with pytest.raises(ToolError):
            runner._as_offered(child, "suggest_role")
        assert not chat_roles.ready(session, "away")
        with pytest.raises(ToolError):
            runner._refuse_call(lead, "k", call("keep_role", {"role": role.name}))
        note = chat_roles.suggest(session, lead, PROPOSE)
        session.commit()
        assert not chat_roles.ready(session, "here")
        with pytest.raises(ToolError):
            chat_roles.suggest(session, lead, PROPOSE)
        maker = find_role(session, "Lead")
        maker.tools = ["create_role"]
        session.commit()
        await keep_role(role.id, asked_on(app), session)
        assert not role.tools and not runner._bounded(child).tools
        # (its line says what was kept, not what was shown before)
        assert note.chat_role["tools"] == [] and note.chat_role["why"] == PROPOSE["why"]
        assert await keep_role(role.id, asked_on(app), session) == role
        assert note.chat_role["kept"] and find_role(session, "Checker", "away") == role
        _delete_for_good(session, ["here"])
        session.commit()
        assert find_role(session, "Checker") == role


def test_only_enabled_grants_and_models_and_no_inherited_access_after_revocation(app, lead):
    runner = app.state.runner
    with app.state.session_factory() as session:
        maker = find_role(session, "Lead")
        maker.mcp, maker.skills = ["docs"], ["checks"]
        session.add(McpServer(name="docs", command=["unused"]))
        session.add(
            Skill(
                name="checks",
                source="test",
                text="test",
                folder="checks",
                files=[],
                size=0,
                scripts=[],
                hashes={},
            )
        )
        session.add(
            Provider(
                name="Paid",
                kind="openai_compat",
                for_agents=False,
                default_model="gold",
                models=[{"name": "gold"}],
            )
        )
        session.add(
            Provider(
                name="Other",
                kind="openai_compat",
                for_agents=True,
                models=[{"name": "quick"}, {"name": "off", "agents": False}],
            )
        )
        session.add(Flag(name="tool_off:edit_file", value="1"))
        session.commit()
        lead = replace(lead, mcp=("docs",))
        schemas = [one["function"] for one in runner._offered(lead, lead.tools)]
        create = next(one for one in schemas if one["name"] == "create_role")
        assert "edit_file" not in create["parameters"]["properties"]["tools"]["description"]
        for key, value, missing in [
            ("servers", ["unknown"], "unknown"),
            ("skills", ["missing"], "missing"),
            ("model", "gold", "gold"),
            ("model", "off", "off"),
            ("tools", ["edit_file"], "edit_file"),
            # Seen live: made, then refused as it was opened, its line left in the chat.
            ("tools", ["notify"], "give it at least one"),
            ("sources", [], "at least one page or file"),
        ]:
            with pytest.raises(ToolError, match=missing):
                runner._create_role(lead, {**CHECK, key: value})
        args = {**CHECK, "servers": ["docs"], "skills": ["checks"], "model": "quick"}
        runner._create_role(lead, args)
        role = find_role(session, "Checker", lead.cid)
        assert (role.mcp, role.skills, role.model_id) == (["docs"], ["checks"], "quick")
        assert would_run(session, role, session.get(Conversation, lead.cid)).model_id == "quick"
        parent = runner._open_agent("turn", "here", None, None, "Lead", ["read_file"], None, 0)
        child = runner._open_agent(
            "turn", "here", None, parent.agent_id, role.name, ["read_file"], "test", 1
        )
        assert child.mcp == ("docs",) and child.tools == ("read_file",)
        assert [skill.name for skill in runner._skills(child)] == ["checks"]
        session.get(Provider, role.provider_id).for_agents = False
        session.scalar(select(McpServer).where(McpServer.name == "docs")).enabled = False
        session.scalar(select(Skill).where(Skill.name == "checks")).enabled = False
        session.commit()
        assert not runner._skills(child)
        assert would_run(session, role, session.get(Conversation, lead.cid)).refused
        for key in ("servers", "skills"):
            with pytest.raises(ToolError, match=args[key][0]):
                runner._create_role(lead, {**CHECK, "name": "Again", key: args[key]})
        switch = Flag(name="tool_off:read_file", value="1")
        session.add(switch)
        session.commit()
        assert "read_file" not in names(runner._offered(child, child.tools))
        session.delete(switch)
        maker.tools, maker.skills, maker.mcp = ["create_role"], [], []
        session.commit()
        assert grants(session, role) == ([], [], [])
        now = runner._bounded(child)
        assert not now.tools and not now.mcp and not runner._now(child)
        _delete_for_good(session, [lead.cid])
        session.commit()
        assert not find_role(session, "Checker", lead.cid)


@pytest.mark.anyio
async def test_the_page_shows_all_that_is_kept_and_no_web_the_maker_lost(app, lead):
    with app.state.session_factory() as session:
        does = {"description": "Reads the API.", "instructions": "Say what changed."}
        source = "https://example.com/api"
        app.state.runner._create_role(lead, {**CHECK, **does, "sources": [source]})
        role = find_role(session, "Checker", lead.cid)
        role_id = role.id
        assert "learn" in role.tools
        session.add(
            Agent(run_id="turn", role_name="Checker", tools=[], depth=1, status="completed")
        )
        session.commit()
        shown = chat_roles.suggest(session, lead, PROPOSE).chat_role
        assert {**shown, **does, "sources": [source]} == shown
        maker = find_role(session, "Lead")
        maker.tools = [one for one in maker.tools if one != "http_request"]
        session.commit()
    with app.state.session_factory() as session:
        kept = await keep_role(role_id, asked_on(app), session)
        assert "learn" not in kept.tools and {"lookup", "read_file"} <= set(kept.tools)


def test_a_role_made_by_a_role_of_the_chat_keeps_an_experts_own_tiles(app, lead):
    runner = app.state.runner
    with app.state.session_factory() as session:
        maker = find_role(session, "Lead")
        maker.tools = ["read_file", "create_role"]
        session.commit()
        runner._create_role(lead, {"name": "Head", "tools": ["read_file", "create_role"]})
        head = replace(lead, role="Head", depth=1, tools=("read_file", "create_role"))
        runner._create_role(head, {**CHECK, "sources": ["hello.py"]})
        tools = grants(session, find_role(session, "Checker", lead.cid))[0]
        assert {*tools} == {"read_file", "ask_user", "learn", "lookup"}


def test_a_chats_role_hides_no_job_of_another_chat(app, lead):
    with app.state.session_factory() as session:
        session.add(Run(id="old", conversation_id="away"))
        session.flush()
        session.add(Agent(run_id="old", role_name="Checker", tools=[], depth=1, status="completed"))
        session.commit()
        app.state.runner._create_role(lead, CHECK)
        session.add(
            Agent(run_id="turn", role_name="Checker", tools=[], depth=1, status="completed")
        )
        session.commit()
        jobs = session.scalars(select(Agent.run_id).where(lasting_job(), Agent.depth == 1))
        assert jobs.all() == ["old"]


def test_removing_the_project_takes_its_conversations_experts(app, lead, tmp_path):
    with app.state.session_factory() as session:
        project = Project(name="Example", root_path=str(tmp_path))
        session.add(project)
        session.flush()
        session.get_one(Conversation, lead.cid).project_id = project.id
        session.commit()
        app.state.runner._create_role(lead, {**CHECK, "sources": ["hello.py"]})
        role = find_role(session, "Checker", lead.cid)
        assert role.chat_id == lead.cid and role.knows
        _remove(session, Project.__table__, Project.id == project.id)
        session.commit()
        assert not session.scalar(select(Role).where(Role.name == "Checker"))


def test_another_chat_cannot_see_open_or_invite_it_and_gets_a_number(make_client, wait_run):
    client, model = make_client(
        [
            new_role(**CHECK),
            step(call("spawn_agent", {"role": "Checker", "task": "Review", "background": False})),
            text("reviewed"),
            text("made"),
            spawn("Checker"),
            step(call("message_agent", {"to": "Checker", "message": "Review"}, "m")),
            step(call("discuss", {"with": ["Checker"], "topic": "Review"}, "d")),
            new_role(**CHECK),
            text("done"),
        ]
    )
    first = plain(client)
    wait_run(client, first, say(client, first))
    other = plain(client)
    snap = wait_run(client, other, say(client, other))
    assert "Checker" not in str(model.tool_args[4])
    opened, messaged, invited, made = snap["tool_calls"]
    assert "no agent named" in messaged["result"]
    assert "unknown role" in opened["result"]
    assert "neither an agent" in invited["result"]
    assert 'created role "Checker 2"' in made["result"]
    assert not any(r["name"].startswith("Checker") for r in client.get("/api/roles").json())
    saved = client.post("/api/roles", headers=OWN, json={**CHECK, "description": "d"})
    assert saved.status_code == 201 and saved.json()["name"] == "Checker 3"


def test_who_may_make_a_role_is_told_when_one_is_to_be_kept(make_client, wait_run, project_dir):
    client, model = make_client(
        {"Lead": [spawn("Coder"), text("ok"), text("ok")], "Coder": [text("done")]}
    )
    cid, run_id = begin(client, project_dir)
    wait_run(client, cid, run_id)
    assert ROLE_TO_KEEP in model.calls_of["Lead"][0][0]["content"]
    assert ROLE_TO_KEEP not in model.calls_of["Coder"][0][0]["content"]
    with client.app.state.session_factory() as session:
        session.add(Flag(name="tool_off:create_role", value="1"))
        session.commit()
    wait_run(client, cid, say(client, cid))
    assert ROLE_TO_KEEP not in model.calls_of["Lead"][2][0]["content"]


def test_the_users_own_roles_are_said_to_be_there_for_their_work(
    make_client, wait_run, project_dir
):
    """Those of every chat, while they are on; not a built-in one, nor one that came with KOLONİ
    before 0.2.4 and stayed as the user had changed it - but one they made by such a name."""
    client, model = make_client({"Lead": [text("ok")] * 4})
    cid, run_id = begin(client, project_dir)
    wait_run(client, cid, run_id)
    long = "Checks a month's\nmenus. " + "x" * LINE_MOST
    menus = {"name": "Menu checker", "description": long, "tools": ["search"]}
    made = client.post("/api/roles", json=menus)
    assert made.status_code == 201, made.text
    wait_run(client, cid, say(client, cid))
    client.patch(f"/api/roles/{made.json()['id']}", json={"enabled": False})
    wait_run(client, cid, say(client, cid))
    before, with_it, off = (call[0]["content"] for call in model.calls_of["Lead"])
    told = OWN_ROLES.format(
        roles="- Menu checker: " + " ".join(long.split())[: LINE_MOST - 1] + "…"
    )
    assert told in with_it
    assert OWN_ROLES[:40] not in before and OWN_ROLES[:40] not in off
    with client.app.state.session_factory() as session:
        session.add(Role(name="Debugger", description="Mends.", tools=["search"], came_with=True))
        session.commit()
    words = {"name": "Translator", "description": "Knows our words.", "tools": ["search"]}
    assert client.post("/api/roles", json=words).status_code == 201
    wait_run(client, cid, say(client, cid))
    told = OWN_ROLES.format(roles="- Translator: Knows our words.")
    assert told in model.calls_of["Lead"][-1][0]["content"]


def test_offer_after_completion_once_and_only_the_page_keeps_it(make_client, wait_run):
    client, model = make_client(
        [
            new_role(**CHECK),
            step(call("spawn_agent", {"role": "Checker", "task": "Review", "background": False})),
            text("reviewed"),
            step(call("suggest_role", PROPOSE, "p")),
            step(call("keep_role", PROPOSE, "k")),
            text("done"),
        ]
    )
    cid = plain(client)
    snap = wait_run(client, cid, say(client, cid))
    offered = [names(tools) for tools in model.tool_args]
    assert [i for i, tools in enumerate(offered) if "suggest_role" in tools] == [0, 1, 3, 4, 5]
    assert all("keep_role" not in tools for tools in offered)
    assert snap["tool_calls"][-1]["status"] == "failed"
    made, proposal = [m for m in snap["messages"] if m.get("chat_role")]
    assert made["content"] == "Made a role for this chat: Checker"
    assert proposal["chat_role"]["why"] == PROPOSE["why"]
    url = f"/api/roles/{proposal['chat_role']['id']}/keep"
    assert client.post(url, headers={"Origin": "http://other.example"}).status_code == 403
    assert client.post(url).status_code == 403
    for _ in range(2):
        assert client.post(url, headers=OWN).status_code == 200
    assert "Checker" in [r["name"] for r in client.get("/api/roles").json()]


@pytest.mark.parametrize("checks", [True, False])
def test_one_made_to_check_is_asked_for_findings_that_are_kept_and_handed_on(
    make_client, wait_run, project_dir, checks
):
    # (Until 0.2.4 every role an agent made was in Build: 4 of 4 checkers made live lost theirs.)
    client, model = make_client(
        {
            "Lead": [
                new_role(**CHECK, **({"checks": True} if checks else {})),
                spawn("Checker", "Look at the list"),
                step(
                    call(
                        "spawn_agent",
                        {"role": "Coder", "task": "Mend them", "findings_from": "Checker"},
                        "s2",
                    )
                ),
                text("done"),
            ],
            "Checker": [text("## Findings\n- row 3 is added up wrong | kind: data | role: Coder")],
            "Coder": [text("mended")],
        }
    )
    cid, run_id = begin(client, project_dir)
    snap = wait_run(client, cid, run_id)
    asked = "| kind:" in model.calls_of["Checker"][0][0]["content"]
    found = next(a for a in snap["agents"] if a["role_name"] == "Checker")["findings"]
    told = snap["tool_calls"][0]["result"]
    assert asked == checks == ("ends its report with findings" in told)
    if checks:
        assert [one["what"] for one in found] == ["row 3 is added up wrong"]
        assert "row 3 is added up wrong" in model.calls_of["Coder"][0][1]["content"]
    else:
        assert found is None and "Coder" not in model.calls_of  # (nothing to hand on: refused)


@pytest.mark.anyio
async def test_one_made_to_check_stands_in_check_also_once_kept(app, lead):
    runner = app.state.runner
    with pytest.raises(ToolError, match="checks must be true or false"):
        runner._create_role(lead, {**CHECK, "checks": "yes"})
    runner._create_role(lead, {**CHECK, "checks": True, "sources": ["hello.py"]})
    with app.state.session_factory() as session:
        session.add(
            Agent(run_id="turn", role_name="Checker", tools=[], depth=1, status="completed")
        )
        session.commit()
        chat_roles.suggest(session, lead, PROPOSE)
        session.commit()
        role = find_role(session, "Checker", lead.cid)
        assert (await keep_role(role.id, asked_on(app), session)).kind == "check"


def test_a_server_that_is_not_there_is_refused_with_those_that_are(app, lead):
    # (Live: "your role has no enabled servers named koloni" and the role was given up.)
    runner = app.state.runner
    wrong = {**CHECK, "servers": ["koloni"]}
    with pytest.raises(ToolError, match="named koloni. It has none: leave servers out"):
        runner._create_role(lead, wrong)
    with app.state.session_factory() as session:
        session.add_all([McpServer(name=one, command=["unused"]) for one in ("docs", "db")])
        find_role(session, "Lead").mcp = ["docs", "db"]
        session.commit()
    with pytest.raises(ToolError, match="named koloni. It has db, docs"):
        runner._create_role(replace(lead, mcp=("docs", "db")), wrong)


@pytest.mark.parametrize("project", [True, False])
def test_deleting_a_chat_or_project_removes_its_expert(project, make_client, wait_run, project_dir):
    client, _ = make_client([new_role(**CHECK, knows="Gaps", sources=["hello.py"]), text("ok")])
    cid, run = begin(client, project_dir)
    snap = wait_run(client, cid, run)
    with client.app.state.session_factory() as session:
        assert find_role(session, "Checker", cid).knows
    if project:
        pid = snap["conversation"]["project_id"]
        assert client.delete(f"/api/projects/{pid}", headers=OWN).status_code == 204
    else:
        client.headers.update(OWN)
        client.patch(f"/api/conversations/{cid}", json={"archived": True})
        delete(client, cid)
    with client.app.state.session_factory() as session:
        assert not session.scalar(select(Role).where(Role.name == "Checker"))
