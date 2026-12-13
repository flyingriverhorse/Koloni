"""Plan first with /candidates (0.2.0): the message's turn is a plan turn whose Orchestrator opens
the candidates as ordinary agents that only read - no branch, no copy, nothing written - and waits
for them in the same answer; KOLONİ says who reported, ranks and picks nothing. The Orchestrator's
own answer is the ONE plan, proposed as any Plan-first turn's, and approved as any plan. No
repository is needed: they change nothing. An older chat's row of the 0.1.12 pick card still
loads. The texts asserted are written out, not imported, so a change of them is seen."""

from app.agent import PLAN_TOOLS
from app.db.models import Agent, Message, Run
from tests.test_candidates_chat import chat, send, sent
from tests.test_chat_flow import text
from tests.test_claim_scenarios import write
from tests.test_spawn import call, names, step

OWN = {"Origin": "http://127.0.0.1:8790"}
WISH = {"kind": "candidates", "most": 2}
PLAN = "I take Coder 2's plan, the fuller one:\n1. Validate the form.\n2. Show the error."
REPORTED = "2 of 2 plan candidates reported: Coder, Coder 2."
APPROVED = "Go ahead: carry out the approved plan below."
# A plan candidate's own reads beside the plan turn's tools (`candidates_plans.OWN_READS`).
READS = {*PLAN_TOOLS, "show", "recall_output", "read_attachment"}


def opens_two():
    return step(
        call("spawn_agent", {"role": "Coder", "task": "plan the login form"}, "p1"),
        call("spawn_agent", {"role": "Coder", "task": "plan the login form"}, "p2"),
    )


def planning(client, project_dir):
    return chat(client, project_dir, mode="auto_edit", measure=None, plan_first=True)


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
    assert all(one.copy is None for one in agents), [one.copy for one in agents]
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
    cid = chat(client, project_dir, mode="auto_edit", measure=None)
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
