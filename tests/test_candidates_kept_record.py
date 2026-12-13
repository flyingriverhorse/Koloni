"""A message's Candidates and the kept-work card, in both worlds (no lead runs a team: the turn's
own Candidates row; one does: the row of the role's team). A candidate's own copy - one that
failed, one no pick brought on, a pick stopped, cancelled or cut by a restart - goes into the
project only by the step's pick or by the user's own Take in on its card: a later turn's kept-work
card, which the Orchestrator answers at Full auto, never offers it (`_kept_offerable`, by the
turn's record of whom its steps opened - `Run.teams`, kept through `recipe_run.kept_on`). That
record reads cleanly at every stage of a wish's turn, so its real rows' kept work is still offered."""

import json

from sqlalchemy import select

from app.db.models import Merge, Run
from app.teams import recipe_run
from tests.conftest import Gate
from tests.test_candidates_chat import OWN, chat, sent, turn, ways
from tests.test_candidates_led_scenarios import WISH, led, plain
from tests.test_chat_flow import text
from tests.test_claim_scenarios import write
from tests.test_kept_candidates import LEFTOVER, Phased
from tests.test_parallel import until
from tests.test_recipe_run_scenarios import answer, asked
from tests.test_spawn import step

FILL = [text("ok")] * 8
GO_ON = text(json.dumps({"answer": "Take it in and go on", "why": "the earlier work is good"}))
KEPT = "an earlier turn's work waits as a kept copy"
DONE = ("completed", "failed", "cancelled", "interrupted")


def coder(name, size, fails=False):
    """`name` writes a.py of `size` characters - or b.py, the leftover, and then its model fails."""
    if fails:
        return {name: [step(write("b.py", LEFTOVER, id="w1")), RuntimeError("its model broke")]}
    return {name: [step(write("a.py", "x" * size, id=f"w{size}")), text("built"), *FILL]}


def setup(make_client, first, two=(), fails=False, more=None):
    """The Orchestrator: turn one `first`; a later turn `two`. Web app's lead opens Coder once in
    turn one. Coder writes a.py (5) - or b.py and fails -, Coder 2 a.py (30)."""
    lead = Phased(one=list(first), two=list(two))
    web = Phased(one=[step(plain("Coder", "c"))], two=[text("done")])
    client, model = make_client(
        {
            "Lead": [lead.step() for _ in range(20)],
            "Web app lead": [web.step() for _ in range(10)],
            **coder("Coder", 5, fails),
            **coder("Coder 2", 30),
            **(more or {}),
        }
    )
    return client, model, lead, web


def world(client, project_dir, which, mode="auto_edit", measure=None):
    if which == "led":
        return led(client, project_dir, mode=mode, measure=measure)
    return chat(client, project_dir, mode=mode, measure=measure, teams_mode="none")


def record(client, run_id) -> set[str] | None:
    """The names the turn's record says its steps opened; None where it cannot be read."""
    with client.app.state.runner._factory() as session:
        run = session.get_one(Run, run_id)
        found, cid = recipe_run.step_agents(run.teams), run.conversation_id
    if found is None:
        return None
    names = {a["id"]: a["name"] for a in client.get(f"/api/conversations/{cid}").json()["agents"]}
    return {names[one] for one in found}


def offered(client, run_id) -> set[str]:
    """What a later turn's kept-work card may offer of the turn's kept copies."""
    runner = client.app.state.runner
    with runner._factory() as session:
        return set(
            session.scalars(
                select(Merge.id).where(
                    runner._kept_offerable(session, {run_id}),
                    Merge.status == "interrupted",
                    Merge.kept_in.is_not(None),
                )
            )
        )


def later(client, cid, phases, mode="full_auto", content="go on with it", topic=None):
    """A later turn at `mode`: its id, and the chat once it asks or ends."""
    for one in phases:
        one.on = "two" if "two" in one.phases else one.on
    patched = client.patch(f"/api/conversations/{cid}", json={"permission_mode": mode}, headers=OWN)
    assert patched.status_code == 200
    run_id = sent(client, cid, content, None, **({"topic_id": topic} if topic else {}))
    return run_id, until(client, cid, lambda s: asked(s) or turn(s, run_id)["status"] in DONE, 60)


def kept_asked(snap):
    return [q for q in snap["questions"] if KEPT in q["question"]]


def topic_of(client, cid, run_id):
    return turn(client.get(f"/api/conversations/{cid}").json(), run_id)["topic_id"]


def ended(client, cid, run_id):
    return until(client, cid, lambda s: turn(s, run_id)["status"] in DONE, 60)


# --- a candidate that failed, beside one picked --------------------------------------------------


# --- another team's row of the same turn, still naming it later -----------------------------------


# --- Stop, cancel or a restart at the pick ---------------------------------------------------------


# --- the record at every stage, and what may change it inside the turn --------------------------


def test_the_users_teams_saved_while_a_led_wishs_candidates_work_keep_them_on_record(
    make_client, project_dir
):
    hold = Gate()
    client, _model = make_client(
        {
            "Lead": [step(ways(2, id="o1")), *FILL],
            "Web app lead": [step(plain("Coder", "c")), *FILL],
            "Coder": [hold.step(step(write("a.py", "x" * 5, id="w5"))), text("built"), *FILL],
            **coder("Coder 2", 30),
        }
    )
    cid = led(client, project_dir)
    run_id = sent(client, cid, "/candidates build it", WISH)
    hold.wait_partial()
    teams = client.get(f"/api/conversations/{cid}").json()["conversation"]["teams"]
    rows = [{"team_id": one["team_id"], "no_recipe": True} for one in teams]
    saved = client.patch(f"/api/conversations/{cid}", json={"teams": rows}, headers=OWN)
    hold.release()
    snap = until(client, cid, lambda s: asked(s) or turn(s, run_id)["status"] in DONE, 60)
    if asked(snap):
        answer(client, asked(snap), "Stop")
    ended(client, cid, run_id)
    assert saved.status_code == 200, saved.text  # (not refused while a turn runs)
    assert record(client, run_id) >= {"Coder", "Coder 2"}
    assert offered(client, run_id) == set()


# --- what the Orchestrator is told of them later ---------------------------------------------------


def told(model):
    return "\n".join(str(m.get("content")) for c in model.calls_of["Lead"] for m in c)
