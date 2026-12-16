"""Candidates from the chat, through the real runner with the fake model: only the wish field of
the app's own page (`MessageIn.candidates`) starts them, never words; the chat's teams sit out the
wish's turn. The runs themselves: `tests/test_chat_candidates.py` and, with Plan first on,
`tests/test_plan_candidates.py`; the helpers here are shared by the suite's tests of a recipe's
pick."""

import time

from sqlalchemy import select

from app.agent import chat_candidates
from app.db.models import ConversationTeam, Run
from app.teams import candidates_chat
from tests.test_chat_flow import text
from tests.test_chat_teams_scenarios import teams_of
from tests.test_claim_scenarios import write
from tests.test_recipe_evolve_scenarios import MEASURE, SCRIPT
from tests.test_recipe_run_scenarios import one_step
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import needs_git, repository

OWN = {"Origin": "http://127.0.0.1:8790"}


def ways(n, role="Coder", task="write a.py", id="c1", **more):
    return call("spawn_agent", {"role": role, "task": task, "ways": n, **more}, id)


def coders(*sizes):
    """Coder, Coder 2, ... each writes a.py of `sizes[i]` characters, then answers."""
    names = ["Coder", *(f"Coder {n}" for n in range(2, len(sizes) + 1))]
    return {
        name: [step(write("a.py", "x" * size, id=f"w{i}")), text("built")]
        for i, (name, size) in enumerate(zip(names, sizes, strict=True))
    }


def chat(client, project_dir, mode="full_auto", measure=MEASURE, **patch):
    """A project chat at `mode`, the measure script in the folder (and as the project's measure
    command where `measure`)."""
    (project_dir / "measure.py").write_text(SCRIPT, encoding="utf-8")
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    if measure:
        patched = client.patch(
            f"/api/projects/{pid}", json={"measure_command": measure}, headers=OWN
        )
        assert patched.status_code == 200, patched.text
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    patched = client.patch(
        f"/api/conversations/{cid}",
        json={"permission_mode": mode, "spawn_approval": "never", **patch},
        headers=OWN,
    )
    assert patched.status_code == 200, patched.text
    return cid


def send(client, cid, content="fix the login form", wish=None, headers=OWN, **more):
    body = {"content": content, **more}
    if wish is not None:
        body["candidates"] = wish
    return client.post(f"/api/conversations/{cid}/messages", json=body, headers=headers)


def sent(client, cid, content="fix the login form", wish=None, **more):
    posted = send(client, cid, content, wish, **more)
    assert posted.status_code == 201, posted.text
    return posted.json()["run"]["id"]


def turn(snap, run_id):
    return next(run for run in snap["runs"] if run["id"] == run_id)


def drawn(snap, run_id):
    """The turn's Candidates entry as the page draws it (`RunOut.teams`)."""
    (one,) = [t for t in turn(snap, run_id)["teams"] or [] if t["team_id"] == "koloni-candidates"]
    return one["state"]


def held(client, run_id):
    """The turn's Candidates entry as the Run holds it (extra keys and all)."""
    with client.app.state.runner._factory() as session:
        return candidates_chat.wish_of(session.get_one(Run, run_id))


def offered(model, name="Lead"):
    """Each step of `name`'s: its spawn_agent schema's properties, and its description."""
    found = []
    for messages, tools in zip(model.calls, model.tool_args, strict=True):
        system = str(messages[0]["content"])
        said = system.split("Your name here is ", 1)
        if (said[1].split(".", 1)[0] if len(said) > 1 else "Lead") != name:
            continue
        spawn = next(
            (t["function"] for t in tools or [] if t["function"]["name"] == "spawn_agent"), None
        )
        found.append((spawn["parameters"]["properties"], spawn["description"]) if spawn else None)
    return found


def ended(client, cid, run_id, seconds=90):
    """The turn of a Plan first wish run to its end: its plans' card - the user's at every level -
    answered Stop whenever it waits. The chat as it is then."""
    from tests.conftest import scaled

    deadline = time.monotonic() + scaled(seconds)
    while True:
        snap = client.get(f"/api/conversations/{cid}").json()
        if turn(snap, run_id)["status"] not in ("queued", "running", "waiting_approval"):
            return snap
        assert time.monotonic() < deadline, turn(snap, run_id)["status"]
        for one in (q for q in snap["questions"] if q["status"] == "pending"):
            client.post(f"/api/questions/{one['id']}/answer", json={"answer": "Stop"}, headers=OWN)
        time.sleep(0.05)


def spawns(snap):
    return [t for t in snap["tool_calls"] if t["name"] == "spawn_agent"]


# --- the run ---------------------------------------------------------------------------------


# --- the Orchestrator never starts it by itself ---------------------------------------------


def test_a_message_that_says_candidates_in_words_starts_none(make_client, wait_run, project_dir):
    """Words alone never start candidates: only the field of the app's own page does - no entry,
    no wish held, and spawn_agent says nothing of one."""
    client, model = make_client({"Lead": [text("done")]})
    cid = chat(client, project_dir)
    run_id = sent(client, cid, "/candidates 2 x")
    snap = wait_run(client, cid, run_id)
    assert turn(snap, run_id)["teams"] is None
    assert not chat_candidates._wishes(client.app.state.runner)
    assert "the user asked for" not in offered(model)[0][1]


# --- the user's number is kept -------------------------------------------------------------


# --- what the Orchestrator is told -----------------------------------------------------------


# --- the chat's own teams, the turn, the page ------------------------------------------------


@needs_git
def test_the_chats_own_teams_sit_out_the_wish_turn_and_run_at_the_next_message(
    make_client, wait_run, project_dir
):
    # (A wish of ordinary agents, `chat_candidates`: its turn has no row - none ran here.)
    client, _model = make_client(
        {
            "Lead": [
                text("none opened"),
                # (the next message: its team's lead runs the recipe - T1)
                step(call("spawn_agent", {"role": "Web app lead", "task": "the spec"}, "l1")),
                text("specced"),
            ],
            "Web app lead": [
                step(call("spawn_agent", {"role": "Spec writer", "task": "the spec"}, "s1")),
                text("its spec"),
            ],
            "Spec writer": [step(write("spec.md", "the spec\n", id="ws")), text("written")],
        }
    )
    spec = one_step(client, "Spec it", "Spec writer")
    web = teams_of(client)["Web app"]["id"]
    cid = chat(
        client,
        project_dir,
        teams_mode="manual",
        teams=[{"team_id": web, "recipe_id": spec["id"]}],
    )
    repository(project_dir)
    before = client.get(f"/api/conversations/{cid}").json()["conversation"]["teams"]
    first = sent(client, cid, wish={"kind": "candidates", "most": 2})
    snap = wait_run(client, cid, first, timeout=90)
    # Their row, byte for byte as it was; no Candidates row in the chat's teams, ever.
    assert snap["conversation"]["teams"] == before
    assert not turn(snap, first)["teams"]
    with client.app.state.runner._factory() as session:
        assert session.scalars(select(ConversationTeam.team_id)).all() == [web]
    # The next message: the chat's own team works, its recipe on that turn.
    second = sent(client, cid, "write the spec")
    snap = wait_run(client, cid, second, timeout=60)
    (row,) = snap["conversation"]["teams"]
    assert (row["state"]["run_id"], row["state"]["recipe"]) == (second, "Spec it"), row
    assert [t["team_id"] for t in turn(snap, second)["teams"]] == [web]


@needs_git
def test_pick_teams_is_refused_in_a_wish_turn(make_client, wait_run, project_dir):
    client, model = make_client(
        {
            "Lead": [
                step(call("pick_teams", {"teams": [{"team": "Web app", "why": "it is"}]}, "p1")),
                text("one"),
                text("two"),
                text("three"),
            ]
        }
    )
    cid = chat(client, project_dir, teams_mode="lead")
    repository(project_dir)
    run_id = sent(client, cid, wish={"kind": "candidates", "most": None})
    snap = wait_run(client, cid, run_id)
    (picked,) = [t for t in snap["tool_calls"] if t["name"] == "pick_teams"]
    assert picked["result"] == f"error: {chat_candidates.NO_PICK_HERE}"
    assert snap["conversation"]["teams"] == []
    first_tools = model.tool_args[0]
    assert "pick_teams" not in [t["function"]["name"] for t in first_tools]
    # (and, in Lead mode with no team, never "you picked no team": the user's candidates are)
    said = [str(m["content"]) for c in model.calls_of["Lead"] for m in c]
    assert not any("you picked no team" in one for one in said)
