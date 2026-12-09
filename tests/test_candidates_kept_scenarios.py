"""A candidate nobody picked is never taken in by a later turn's kept-work card: where a pick never
came (Stop at the pick card, the turn cancelled there), each candidate's copy stays a kept card of
its own - the user's Take in or Discard - and the next turn that opens the team's lead is not asked
to "take it in and go on" with one of them. Work a pick did keep is still offered as before."""

import json

from sqlalchemy import select

from app.db.models import Merge
from tests.test_candidates_chat import OWN, sent, turn, ways
from tests.test_candidates_lead_scenarios import led_candidates_chat
from tests.test_candidates_led_scenarios import WISH, card, led, plain
from tests.test_chat_flow import text
from tests.test_claim_scenarios import write
from tests.test_parallel import until
from tests.test_recipe_run_scenarios import answer, asked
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


def setup(make_client, first_lead_call):
    """The Orchestrator: turn 1 `first_lead_call`; turn 2 opens Web app's lead, and answers a
    kept-work card (at Full auto) with Take it in and go on. Web app's lead opens Coder once a turn;
    each Coder writes a.py in turn 1."""
    lead = Phased(one=[step(first_lead_call)], two=[step(plain("Web app lead", "l2")), GO_ON])
    web = Phased(one=[step(plain("Coder", "c"))], two=[step(plain("Coder", "c2"))])
    coder = {
        name: [step(write("a.py", "x" * size, id=f"w{size}")), text("built"), *FILL]
        for name, size in (("Coder", 5), ("Coder 2", 30))
    }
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


def test_a_led_wishs_candidates_not_picked_are_not_the_next_turns_kept_work(
    make_client, project_dir
):
    client, lead, web = setup(make_client, ways(2, id="o1"))
    cid = led(client, project_dir)
    first = sent(client, cid, "/candidates build it", WISH)
    answer(client, card(client, cid, "Which candidate"), "Stop")
    until(client, cid, lambda s: turn(s, first)["status"] == "completed", 60)
    assert len(kept_cards(client, first)) == 2  # (each candidate's copy, kept)
    _second, snap = next_turn(client, cid, first, lead, web)
    assert kept_asked(snap) == [], kept_asked(snap)
    assert not (project_dir / "a.py").exists()
    assert len(kept_cards(client, first)) == 2  # (still the user's to take in or discard)


def test_a_led_wish_cancelled_at_the_pick_leaves_its_candidates_to_the_user(
    make_client, project_dir
):
    client, lead, web = setup(make_client, ways(2, id="o1"))
    cid = led(client, project_dir)
    first = sent(client, cid, "/candidates build it", WISH)
    card(client, cid, "Which candidate")
    assert client.post(f"/api/runs/{first}/cancel", headers=OWN).status_code == 202
    until(client, cid, lambda s: turn(s, first)["status"] == "cancelled", 60)
    _second, snap = next_turn(client, cid, first, lead, web)
    assert kept_asked(snap) == [], kept_asked(snap)
    assert not (project_dir / "a.py").exists()


def test_a_recipes_candidates_not_picked_under_a_lead_are_not_the_next_turns_kept_work(
    make_client, project_dir
):
    client, lead, web = setup(make_client, plain("Web app lead", "l1"))
    cid = led_candidates_chat(client, project_dir)
    first = sent(client, cid, "build the page")
    answer(client, card(client, cid, "Which candidate"), "Stop")
    until(client, cid, lambda s: turn(s, first)["status"] == "completed", 60)
    _second, snap = next_turn(client, cid, first, lead, web)
    assert kept_asked(snap) == [], kept_asked(snap)
    assert not (project_dir / "a.py").exists()


def test_the_picked_candidates_work_kept_is_still_the_next_turns_to_take_in(
    make_client, project_dir
):
    """Picked, then the turn cancelled at Ready for you: the recipe's copy holds the pick's work,
    and the next turn's kept-work card offers it as before."""
    client, lead, web = setup(make_client, plain("Web app lead", "l1"))
    cid = led_candidates_chat(client, project_dir)
    first = sent(client, cid, "build the page")
    answer(client, card(client, cid, "Which candidate"), "Coder 2")
    card(client, cid, "Ready for you")
    assert client.post(f"/api/runs/{first}/cancel", headers=OWN).status_code == 202
    until(client, cid, lambda s: turn(s, first)["status"] == "cancelled", 60)
    _second, snap = next_turn(client, cid, first, lead, web)
    snap = until(
        client, cid, lambda s: kept_asked(s) and kept_asked(s)[0]["status"] != "pending", 60
    )
    assert kept_asked(snap)[0]["answer"] == "Take it in and go on", kept_asked(snap)
    assert (project_dir / "a.py").read_text(encoding="utf-8") == "x" * 30
