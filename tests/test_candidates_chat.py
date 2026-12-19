"""Candidates from the chat, through the real runner with the fake model: only the wish field of
the app's own page (`MessageIn.candidates`) starts them, never words; the chat's teams sit out the
wish's turn. The runs themselves: `tests/test_chat_candidates.py` and, with Plan first on,
`tests/test_plan_candidates.py`; the helpers here are shared by the suite's tests of a recipe's
pick."""

import time

from app.agent import chat_candidates
from tests.kept_helpers import MEASURE, SCRIPT
from tests.test_chat_flow import text
from tests.test_claim_scenarios import write
from tests.test_spawn import call, step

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
    """Words alone never start candidates: only the field of the app's own page does - no
    wish held, and spawn_agent says nothing of one."""
    client, model = make_client({"Lead": [text("done")]})
    cid = chat(client, project_dir)
    run_id = sent(client, cid, "/candidates 2 x")
    wait_run(client, cid, run_id)
    assert not chat_candidates._wishes(client.app.state.runner)
    assert "the user asked for" not in offered(model)[0][1]


# --- the user's number is kept -------------------------------------------------------------


# --- what the Orchestrator is told -----------------------------------------------------------
