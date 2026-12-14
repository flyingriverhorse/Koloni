"""A candidate nobody picked is never taken in by a later turn: since T4 a loser's copy stays on
disk with no card; one that broke before its end is kept for the user as any stopped agent's, and a
later turn's Orchestrator is never told of it as an earlier recipe's kept work (`_kept_offerable`,
`_kept_told`) - not after a restart leaves it "interrupted" either."""

import json
from types import SimpleNamespace

from sqlalchemy import select

from app.db.models import Merge
from tests.test_candidates_chat import OWN, sent, turn
from tests.test_candidates_lead_scenarios import led_candidates_chat
from tests.test_candidates_led_scenarios import plain
from tests.test_chat_flow import text
from tests.test_claim_scenarios import write
from tests.test_parallel import until
from tests.test_recipe_run_scenarios import asked
from tests.test_spawn import step

FILL = [text("ok")] * 8
GO_ON = text(json.dumps({"answer": "Take it in and go on", "why": "the earlier work is good"}))


class Phased:
    """A model's steps by phase: each step it takes is the next of the phase that is on."""

    def __init__(self, **phases):
        self.phases, self.on = phases, next(iter(phases))

    def step(self):
        async def take(on_delta):
            left = self.phases[self.on]
            result = left.pop(0) if left else text("nothing more")
            await on_delta(result.content)
            return result

        return take


def setup(make_client, first_lead_call, fails=False):
    """The Orchestrator: turn 1 `first_lead_call`; turn 2 opens Web app's lead, and answers a
    kept-work card (at Full auto) with Take it in and go on. Web app's lead opens Coder once a turn;
    each Coder writes a.py in turn 1 - or, ails, Coder writes b.py and its model breaks."""
    lead = Phased(one=[step(first_lead_call)], two=[step(plain("Web app lead", "l2")), GO_ON])
    web = Phased(one=[step(plain("Coder", "c"))], two=[step(plain("Coder", "c2"))])
    coder = {
        name: [step(write("a.py", "x" * size, id=f"w{size}")), text("built"), *FILL]
        for name, size in (("Coder", 5), ("Coder 2", 30))
    }
    if fails:
        coder["Coder"] = [step(write("b.py", "leftover\n", id="wb")), RuntimeError("it broke")]
    client, _model = make_client(
        {
            "Lead": [lead.step() for _ in range(14)],
            "Web app lead": [web.step() for _ in range(8)],
            "Web app lead 2": [web.step() for _ in range(8)],
            **coder,
        }
    )
    return client, lead, web


def kept_cards(client, run_id):
    with client.app.state.runner._factory() as session:
        return list(
            session.scalars(
                select(Merge).where(
                    Merge.run_id == run_id,
                    Merge.status == "interrupted",
                    Merge.kept_in.is_not(None),
                )
            )
        )


def next_turn(client, cid, first, lead, web):
    """Turn 2 of the same topic at Full auto, to its end (or its first card)."""
    snap = client.get(f"/api/conversations/{cid}").json()
    topic = turn(snap, first)["topic_id"]
    lead.on = web.on = "two"
    patched = client.patch(
        f"/api/conversations/{cid}", json={"permission_mode": "full_auto"}, headers=OWN
    )
    assert patched.status_code == 200
    second = sent(client, cid, "go on with it", None, topic_id=topic)
    snap = until(
        client,
        cid,
        lambda s: asked(s) or turn(s, second)["status"] in ("completed", "failed", "cancelled"),
        60,
    )
    return second, snap


def kept_asked(snap):
    return [q for q in snap["questions"] if "kept copy" in q["question"]]


def test_a_recipes_candidates_not_picked_under_a_lead_are_not_the_next_turns_kept_work(
    make_client, project_dir
):
    client, lead, web = setup(make_client, plain("Web app lead", "l1"), fails=True)
    cid = led_candidates_chat(client, project_dir)
    first = sent(client, cid, "build the page")
    # (T4: no pick card - Coder 2 goes on. Coder broke before its end: its copy is kept for the
    # user as any stopped agent's - a step's agent's, which a later turn's kept-work card, answered
    # by the Orchestrator at Full auto, never offers: `_kept_offerable`.)
    until(client, cid, lambda s: turn(s, first)["status"] == "completed", 60)
    held = session_merges(client, first)
    assert len(held) == 1, held  # (Coder's, kept for the user as any stopped agent's)
    # (A restart leaves such a copy "interrupted", as `recover_copies` does: a later turn's
    # Orchestrator is told of an earlier recipe's kept work - never of a candidate's own copy.)
    runner = client.app.state.runner
    with runner._factory() as session:
        for one in session.scalars(select(Merge).where(Merge.run_id == first)):
            one.status = "interrupted"
        session.commit()
        told = runner._kept_recipes(session, SimpleNamespace(cid=cid, run_id="a later turn"))
    assert told == "", told
    _second, snap = next_turn(client, cid, first, lead, web)
    assert kept_asked(snap) == [], kept_asked(snap)
    assert not (project_dir / "b.py").exists()  # (never taken in for the user)


def session_merges(client, run_id):
    with client.app.state.runner._factory() as session:
        found = list(
            session.scalars(select(Merge).where(Merge.run_id == run_id, Merge.kept_in.is_not(None)))
        )
        session.expunge_all()
    return found
