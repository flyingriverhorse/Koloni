"""Plan first with /candidates (0.2.0): the message's turn is a plan turn whose Orchestrator opens
the candidates as ordinary agents that only read - no branch, no copy, nothing written - and waits
for them in the same answer; KOLONİ says who reported, ranks and picks nothing. The Orchestrator's
own answer is the ONE plan, proposed as any Plan-first turn's, and approved as any plan. No
repository is needed: they change nothing. An older chat's row of the 0.1.12 pick card still
loads. The texts asserted are written out, not imported, so a change of them is seen."""

from app.agent import PLAN_TOOLS, candidates_plans
from app.agent.ctx import Ctx
from app.db.models import Agent, Message, Run
from tests.test_background_spawn import tool_result
from tests.test_candidates_chat import chat, send, sent
from tests.test_chat_flow import text
from tests.test_claim_scenarios import write
from tests.test_dal_takim import repo  # noqa: F401  (a fixture)
from tests.test_spawn import call, names, step
from tests.test_take_in_scenarios import needs_git

OWN = {"Origin": "http://127.0.0.1:8790"}
WISH = {"kind": "candidates", "most": 2}
PLAN = "I take Coder 2's plan, the fuller one:\n1. Validate the form.\n2. Show the error."
REPORTED = "2 of 2 plan candidates reported: Coder, Coder 2."
APPROVED = "Go ahead: carry out the approved plan below."
# A plan candidate's own reads beside the plan turn's tools (`candidates_plans.OWN_READS`), and
# the web's that only read (`WEB_READS`).
READS = {*PLAN_TOOLS, "show", "recall_output", "read_attachment", "web_search", "read_page"}


def opens_two():
    return step(
        call("spawn_agent", {"role": "Coder", "task": "plan the login form"}, "p1"),
        call("spawn_agent", {"role": "Coder", "task": "plan the login form"}, "p2"),
    )


def planning(client, project_dir):
    return chat(client, project_dir, mode="full_auto", measure=None, plan_first=True)


def asked(client, cid):
    return sent(client, cid, "/candidates 2 fix the login form", WISH)


def files(project_dir):
    return sorted(p.relative_to(project_dir).as_posix() for p in project_dir.rglob("*"))


def offered_to(model, name):
    """The tool names each step of `name`'s was offered."""
    found = []
    for messages, tools in zip(model.calls, model.tool_args, strict=True):
        said = str(messages[0]["content"]).split("Your name here is ", 1)
        if (said[1].split(".", 1)[0] if len(said) > 1 else "Lead") == name:
            found.append(set(names(tools or [])))
    return found


def test_plan_candidates_are_read_only_agents_and_the_user_approves_one_plan(
    make_client, wait_run, project_dir
):
    client, model = make_client(
        {
            "Lead": [opens_two(), text(PLAN), text("Done as planned.")],
            "Coder": [text("PLAN A: add a cache.")],
            "Coder 2": [text("PLAN B: validate the form, show the error.")],
        }
    )
    runner = client.app.state.runner
    cid = planning(client, project_dir)
    before = files(project_dir)
    run_id = asked(client, cid)
    snap = wait_run(client, cid, run_id, 60)
    run = next(one for one in snap["runs"] if one["id"] == run_id)
    assert run["status"] == "completed", run["error"]
    assert run["plan_turn"] is True
    # The ONE plan: the Orchestrator's answer, proposed as any plan turn's.
    assert run["plan"]["status"] == "proposed" and run["plan"]["text"] == PLAN
    # Their reports and KOLONİ's fact came back to it in the same answer.
    lead = [m for m in model.calls if "Your name here is" not in str(m[0]["content"])]
    saw = "\n".join(str(one.get("content")) for one in lead[1])
    assert "PLAN A" in saw and "PLAN B" in saw and REPORTED in saw, saw
    with client.app.state.session_factory() as session:
        agents = session.query(Agent).filter(Agent.run_id == run_id, Agent.depth == 1).all()
        lines = [m.content for m in session.query(Message).filter(Message.role == "koloni")]
        teams = session.get_one(Run, run_id).teams
    assert sorted(one.name for one in agents) == ["Coder", "Coder 2"]
    assert all(one.copy is None and not one.mcp for one in agents), [one.copy for one in agents]
    assert not {one.id for one in agents} & set(runner._on_branch)
    for name in ("Coder", "Coder 2"):
        assert all(tools <= READS for tools in offered_to(model, name)), offered_to(model, name)
    assert REPORTED in lines and teams is None
    assert run_id not in runner._recipe_copy and files(project_dir) == before
    # Approved, its work starts in a new turn, as any approved plan's.
    approved = client.post(f"/api/runs/{run_id}/plan/approve", json={}, headers=OWN)
    assert approved.status_code == 200, approved.text
    work = approved.json()["run_id"]
    snap = wait_run(client, cid, work, 30)
    assert next(one for one in snap["runs"] if one["id"] == work)["status"] == "completed"
    first = next(m for m in snap["messages"] if m["run_id"] == work and m["role"] == "user")
    assert first["content"].startswith(APPROVED) and PLAN in first["content"]


def test_a_plan_candidate_cannot_write(make_client, wait_run, project_dir):
    client, _model = make_client(
        {
            "Lead": [opens_two(), text(PLAN)],
            "Coder": [step(write("a.py", "x", id="w1")), text("PLAN A")],
            "Coder 2": [
                step(call("run_command", {"command": "python -c \"open('b.py','w')\""}, "r1")),
                text("PLAN B"),
            ],
        }
    )
    cid = planning(client, project_dir)
    run_id = asked(client, cid)
    snap = wait_run(client, cid, run_id, 60)
    assert not (project_dir / "a.py").exists() and not (project_dir / "b.py").exists()
    refused = {
        t["name"]: t for t in snap["tool_calls"] if t["name"] in ("write_file", "run_command")
    }
    assert set(refused) == {"write_file", "run_command"}, snap["tool_calls"]
    for one in refused.values():
        assert "is not available" in (one["result"] or ""), one


def test_plan_candidates_need_no_repository(make_client, wait_run, project_dir):
    client, _model = make_client(
        {"Lead": [opens_two(), text(PLAN)], "Coder": [text("A")], "Coder 2": [text("B")]}
    )
    assert not (project_dir / ".git").exists()
    cid = chat(client, project_dir, mode="full_auto", measure=None)
    refused = send(client, cid, "/candidates 2 fix it", WISH)
    assert refused.status_code == 422 and "git repository" in refused.text, refused.text
    patched = client.patch(f"/api/conversations/{cid}", json={"plan_first": True}, headers=OWN)
    assert patched.status_code == 200, patched.text
    run_id = asked(client, cid)
    snap = wait_run(client, cid, run_id, 60)
    assert next(one for one in snap["runs"] if one["id"] == run_id)["plan"]["text"] == PLAN


def test_an_old_chats_plan_candidates_row_still_loads(make_client, wait_run, project_dir):
    client, _model = make_client({"Lead": [text("hi")]})
    cid = chat(client, project_dir, measure=None)
    run_id = sent(client, cid, "hello")
    wait_run(client, cid, run_id)
    # The entry a 0.1.12 / 0.1.13 Plan-first /candidates turn left on its Run, its plans' tabs too.
    old = {
        "plans": True,
        "team_id": "koloni-candidates",
        "recipe_id": None,
        "no_recipe": False,
        "picked_by": "user",
        "why": None,
        "graph": {
            "steps": [
                {"id": "try", "name": "Try it 2 ways", "who": {"candidates": "Coder", "most": 2}}
            ]
        },
        "state": {
            "run_id": run_id,
            "team": "Candidates",
            "recipe": "",
            "status": "done",
            "why": "the user picked Coder 2: its work starts in a new turn",
            "passes": [],
            "plans": {
                "a1": {"state": "written", "text": "PLAN A", "cut": False, "name": "Coder"},
                "a2": {
                    "state": "written",
                    "text": "PLAN B",
                    "cut": False,
                    "name": "Coder 2",
                    "picked": True,
                },
            },
        },
        "wish": {"kind": "candidates", "most": 2},
    }
    with client.app.state.session_factory() as session:
        run = session.get_one(Run, run_id)
        run.teams = [old]
        run.plan = {
            "text": "PLAN B",
            "status": "approved",
            "model_id": "m",
            "strongest": False,
            "why": None,
            "picked": "Coder 2",
        }
        session.commit()
    loaded = client.get(f"/api/conversations/{cid}")
    assert loaded.status_code == 200, loaded.text
    run = next(one for one in loaded.json()["runs"] if one["id"] == run_id)
    assert run["plan"]["text"] == "PLAN B"
    assert [one["team_id"] for one in run["teams"]] == ["koloni-candidates"]


def test_a_background_spawn_in_a_plan_turn_is_still_waited_for_in_its_answer(
    make_client, wait_run, project_dir
):
    """No agent outlives a plan turn's answer (`_takes_in` is no plan turn's): asked for in the
    background, its report still comes back before the answer's plan is taken."""
    opens = step(
        call("spawn_agent", {"role": "Coder", "task": "plan it", "background": True}, "b1"),
        call("spawn_agent", {"role": "Coder", "task": "plan it", "background": True}, "b2"),
    )
    client, model = make_client(
        {
            "Lead": [opens, text(PLAN)],
            "Coder": [text("PLAN A")],
            "Coder 2": [text("PLAN B")],
        }
    )
    cid = planning(client, project_dir)
    run_id = asked(client, cid)
    snap = wait_run(client, cid, run_id, 60)
    run = next(one for one in snap["runs"] if one["id"] == run_id)
    assert run["status"] == "completed", run["error"]
    assert run["plan"]["text"] == PLAN and not run.get("outlived")
    lead = [m for m in model.calls if "Your name here is" not in str(m[0]["content"])]
    saw = "\n".join(str(one.get("content")) for one in lead[-1])
    assert "PLAN A" in saw and "PLAN B" in saw, saw


def test_candidates_opened_one_reply_at_a_time_are_all_candidates(
    make_client, wait_run, project_dir
):
    """Each spawn is waited for: the first is back before the second is opened - both are the
    user's candidates, and KOLONİ says who reported each time all opened so far are back."""
    client, _model = make_client(
        {
            "Lead": [
                step(call("spawn_agent", {"role": "Coder", "task": "plan it"}, "o1")),
                step(call("spawn_agent", {"role": "Coder", "task": "plan it"}, "o2")),
                text(PLAN),
            ],
            "Coder": [text("PLAN A")],
            "Coder 2": [text("PLAN B")],
        }
    )
    cid = planning(client, project_dir)
    run_id = asked(client, cid)
    snap = wait_run(client, cid, run_id, 60)
    lines = [m["content"] for m in snap["messages"] if m["role"] == "koloni"]
    assert "1 of 1 plan candidates reported: Coder." in lines, lines
    assert REPORTED in lines, lines
    assert not client.app.state.runner.__dict__.get("_chat_wishes")  # (let go at its end)


def test_the_next_plan_turn_has_the_candidates_reports(make_client, wait_run, project_dir):
    """ "Use the first one": the chat's next message plans again, its Orchestrator going on from the
    one that read the candidates' reports."""
    client, model = make_client(
        {
            "Lead": [opens_two(), text(PLAN), text("PLAN A, written out")],
            "Coder": [text("PLAN A")],
            "Coder 2": [text("PLAN B")],
        }
    )
    cid = planning(client, project_dir)
    wait_run(client, cid, asked(client, cid), 60)
    later = sent(client, cid, "use the first one")
    snap = wait_run(client, cid, later, 60)
    assert next(one for one in snap["runs"] if one["id"] == later)["plan"]["text"] == (
        "PLAN A, written out"
    )
    lead = [m for m in model.calls if "Your name here is" not in str(m[0]["content"])]
    saw = "\n".join(str(one.get("content")) for one in lead[-1])
    assert "PLAN A" in saw and "PLAN B" in saw and "use the first one" in saw, saw


def registry():
    """Every tool KOLONİ has, as far as its own lists and its dispatcher name them: the schemas,
    the roles' tools, the turn's tools, every name `_run_call` dispatches on - and an MCP tool."""
    import re
    from pathlib import Path

    from app.teams.roles import ALL_TOOLS, LEARN, LOOKUP
    from app.toolbox import tools, tools_at_work

    found = {s["function"]["name"] for s in tools.TOOL_SCHEMAS}
    for group in (tools.BACKLOG_SCHEMAS, tools.WEB_SCHEMAS):
        found |= {
            s["function"]["name"] for s in (group.values() if isinstance(group, dict) else group)
        }
    found |= set(ALL_TOOLS) | set(tools_at_work.AT_WORK_TOOLS)
    # (Dispatched through constants, not by a literal name: `_tool_call_4`'s, the look-ups.)
    found |= set(tools.SERVING_TOOLS) | set(tools.BROWSER_TOOLS) | {LEARN, LOOKUP}
    for source in Path(candidates_plans.__file__).parent.glob("*.py"):
        code = source.read_text(encoding="utf-8")
        found |= set(re.findall(r'request\.name == "(\w+)"', code))
        for listed in re.findall(r"request\.name in \(([^)]*)\)", code):
            found |= set(re.findall(r'"(\w+)"', listed))
    return found | {"write_shared", "read_shared", "request_work", "wait_for_team", "srv__tool"}


def test_every_tool_off_the_allow_list_is_refused_for_every_agent_of_such_a_turn(make_client):
    client, _model = make_client({"Lead": [text("hi")]})
    runner = client.app.state.runner
    runner.__dict__.setdefault("_plans_turns", set()).add("r")  # (a plan turn that opens them)
    lead = Ctx("r", "c", ".", "lead", "Lead", (), 0)
    candidate = Ctx("r", "c", ".", "cand", "Coder", (), 1, parent_id="lead")
    # (Spelled out, not read from the constants checked: a wider list fails here.)
    plan_tools = (
        "list_dir",
        "read_file",
        "search",
        "view_image",
        "ask_user",
        "read_notes",
        "recall",
    )
    own_reads = ("show", "recall_output", "read_attachment")
    opens = ("spawn_agent", "stop_agent", "agents_at_work", "message_agent")
    web = ("web_search", "read_page")  # (never http_request: it can POST)
    assert (plan_tools, own_reads, opens, web) == (
        PLAN_TOOLS,
        candidates_plans.OWN_READS,
        candidates_plans.OPENS,
        candidates_plans.WEB_READS,
    )
    reads = {*plan_tools, *own_reads}
    walked = registry()
    # (A floor: every tool KOLONİ had when it was counted - 62 since 0.2.1, run_checks and
    # try_changes_together gone - so a walk that stops finding the dispatcher's names fails here;
    # a tool removed lowers it, a tool added need not raise it.)
    assert len(walked) >= 62 and {"git", "write_shared", "write_file", "run_command"} <= walked
    for ctx, allowed in ((lead, reads | set(opens)), (candidate, reads | set(web))):
        assert set(candidates_plans.allowed(runner, ctx)) == allowed, ctx.role
        for tool in walked - allowed:
            assert candidates_plans.refuses(runner, ctx, tool), (ctx.role, tool)
        for tool in allowed:
            assert candidates_plans.refuses(runner, ctx, tool) is None, (ctx.role, tool)
    # (Any other turn - a plain plan turn too: nothing is refused here.)
    assert candidates_plans.refuses(runner, Ctx("r2", "c", ".", "l", "Lead", (), 0), "git") is None


def git_now(repo):
    from tests.test_git_view import run

    return (
        run(repo, "rev-parse", "HEAD"),
        run(repo, "status", "--porcelain"),
        run(repo, "stash", "list"),
        run(repo, "branch", "--list"),
        (repo / "a.txt").read_text(encoding="utf-8"),
    )


@needs_git
def test_the_orchestrators_git_is_refused_and_the_repository_unchanged(make_client, wait_run, repo):
    (repo / "a.txt").write_text("the user's uncommitted work\n", encoding="utf-8")
    calls = (
        ("g1", {"action": "stage", "paths": ["a.txt"]}),
        ("g2", {"action": "stash", "what": "push"}),
        ("g3", {"action": "commit", "message": "sneaked in a plan turn"}),
        ("g4", {"action": "branch", "name": "evil", "create": True}),
    )
    client, model = make_client(
        {
            "Lead": [*(step(call("git", args, id)) for id, args in calls), opens_two(), text(PLAN)],
            "Coder": [text("PLAN A")],
            "Coder 2": [text("PLAN B")],
        }
    )
    cid = planning(client, repo)
    before = git_now(repo)  # (the chat's own measure.py written: the user's folder as it is now)
    run_id = asked(client, cid)
    wait_run(client, cid, run_id, 60)
    lead = [m for m in model.calls if "Your name here is" not in str(m[0]["content"])]
    for at, (id, _args) in enumerate(calls):
        said = tool_result(lead[at + 1], id)
        assert said.startswith("error: git is not available: this turn plans"), said
    assert not any("git" in one for one in offered_to(model, "Lead"))
    assert git_now(repo) == before


def test_a_cli_koloni_cannot_hold_to_reading_is_no_plan_candidate(
    make_client, wait_run, project_dir
):
    client, _model = make_client({"Lead": [opens_two(), text(PLAN)]})
    runner = client.app.state.runner
    runner._cannot_be_held = lambda model, provider=None: True  # (as a CLI's own tools are)
    cid = planning(client, project_dir)
    run_id = asked(client, cid)
    snap = wait_run(client, cid, run_id, 60)
    said = [t["result"] or "" for t in snap["tool_calls"] if t["name"] == "spawn_agent"]
    assert len(said) == 2 and all("cannot be held to reading" in one for one in said), said
    lines = [m["content"] for m in snap["messages"] if m["role"] == "koloni"]
    assert (
        "None of the 2 plan candidates reported. Coder, Coder 2 ended before its plan was done."
        in (lines)
    ), lines
