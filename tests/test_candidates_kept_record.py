"""A message's Candidates and the kept-work card, in both worlds (no lead runs a team: the turn's
own Candidates row; one does: the row of the role's team). A candidate's own copy - one that
failed, one no pick brought on, a pick stopped, cancelled or cut by a restart - goes into the
project only by the step's pick or by the user's own Take in on its card: a later turn's kept-work
card, which the Orchestrator answers at Full auto, never offers it (`_kept_offerable`, by the
turn's record of whom its steps opened - `Run.teams`, kept through `recipe_run.kept_on`). That
record reads cleanly at every stage of a wish's turn, so its real rows' kept work is still offered."""

import json

import pytest
from sqlalchemy import select

from app.db.models import ConversationTeam, Merge, Run, Team
from app.teams import candidates_chat, recipe_run
from tests.conftest import Gate
from tests.test_candidates_chat import OWN, chat, sent, turn, ways
from tests.test_candidates_led_scenarios import WISH, card, led, plain
from tests.test_chat_flow import text
from tests.test_chat_teams_scenarios import teams_of
from tests.test_claim_scenarios import write
from tests.test_kept_candidates import LEFTOVER, Phased, kept, users_discard, users_take_in
from tests.test_parallel import until
from tests.test_recipe_evolve_scenarios import MEASURE
from tests.test_recipe_run_scenarios import answer, asked, made
from tests.test_recipes_scenarios import graph
from tests.test_recipes_scenarios import step as part
from tests.test_spawn import call, step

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


@pytest.mark.parametrize("which", ["led", "synthetic"])
@pytest.mark.parametrize("by_koloni", [True, False], ids=["koloni-picks", "user-picks"])
def test_a_wishs_failed_candidate_is_not_the_next_turns_kept_work(
    make_client, project_dir, wait_run, which, by_koloni
):
    # (Before, led: turn 2's kept card, answered by the Orchestrator at Full auto, took the failed
    # Coder's b.py in - never measured, never picked, no end check.)
    two = [step(plain("Web app lead" if which == "led" else "Coder", "l2")), GO_ON]
    client, _model, lead, web = setup(make_client, [step(ways(2, id="o1"))], two, fails=True)
    mode, measure = ("full_auto", MEASURE) if by_koloni else ("auto_edit", None)
    cid = world(client, project_dir, which, mode, measure)
    first = sent(client, cid, "/candidates build it", WISH)
    if not by_koloni:
        pick = card(client, cid, "Which candidate")
        assert pick["options"] == ["Coder 2", "Stop"]
        assert record(client, first) >= {"Coder", "Coder 2"}  # (after the failure, at the pick)
        answer(client, pick, "Coder 2")
        answer(client, card(client, cid, "Ready for you"), "Take in")
    wait_run(client, cid, first, timeout=90)
    assert (project_dir / "a.py").read_text(encoding="utf-8") == "x" * 30
    assert not (project_dir / "b.py").exists()
    assert list(kept(client, first)) == ["Coder"] and offered(client, first) == set()
    assert record(client, first) >= {"Coder", "Coder 2"}
    second, _snap = later(client, cid, (lead, web), topic=topic_of(client, cid, first))
    snap = ended(client, cid, second)
    assert kept_asked(snap) == [] and not (project_dir / "b.py").exists()
    (leftover,) = kept(client, first).values()  # (still the user's card)
    users_take_in(client, leftover)
    assert (project_dir / "b.py").read_text(encoding="utf-8") == LEFTOVER


def test_a_led_wish_cut_at_ready_offers_the_picked_work_and_not_the_failed_ones(
    make_client, project_dir
):
    two = [step(plain("Web app lead", "l2")), GO_ON]
    client, _model, lead, web = setup(make_client, [step(ways(2, id="o1"))], two, fails=True)
    cid = led(client, project_dir)
    first = sent(client, cid, "/candidates build it", WISH)
    answer(client, card(client, cid, "Which candidate"), "Coder 2")
    card(client, cid, "Ready for you")
    assert client.post(f"/api/runs/{first}/cancel", headers=OWN).status_code == 202
    ended(client, cid, first)
    assert sorted(kept(client, first)) == ["Coder", "Lead"]  # (the recipe's copy is the Lead's)
    assert record(client, first) >= {"Coder", "Coder 2"}
    second, _snap = later(client, cid, (lead, web), topic=topic_of(client, cid, first))
    snap = ended(client, cid, second)
    (asked_,) = kept_asked(snap)
    assert asked_["answer"] == "Take it in and go on"
    assert (project_dir / "a.py").read_text(encoding="utf-8") == "x" * 30
    assert not (project_dir / "b.py").exists() and list(kept(client, first)) == ["Coder"]


# --- another team's row of the same turn, still naming it later -----------------------------------


@pytest.mark.parametrize("level", ["full_auto", "auto_edit"])
def test_a_led_wishs_candidates_stay_out_of_another_rows_kept_card_turns_later(
    make_client, project_dir, level
):
    """Web app (no recipe) runs the candidates, Docs' lead (by a recipe) works in the same turn;
    Stop at the pick. Turn 2 opens Web app's lead alone, so Docs' row still names turn 1; turn 3
    opens Docs' lead: no card offers a candidate's copy (before: Coder 2's a.py landed)."""
    lead = Phased(
        one=[step(ways(2, id="o1"), plain("Docs lead", "dl"))],
        two=[step(plain("Web app lead", "l2"))],
        three=[step(plain("Docs lead", "l3")), GO_ON],
    )
    web = Phased(one=[step(plain("Coder", "c"))], two=[text("nothing")], three=[text("nothing")])
    docs = Phased(one=[step(plain("Docs writer", "dw"))], three=[text("nothing")])
    client, _model = make_client(
        {
            "Lead": [lead.step() for _ in range(20)],
            "Web app lead": [web.step() for _ in range(8)],
            "Web app lead 2": [web.step() for _ in range(8)],
            "Docs lead": [docs.step() for _ in range(8)],
            "Docs lead 2": [docs.step() for _ in range(8)],
            "Docs writer": [text("looked, wrote nothing"), *FILL],
            **coder("Coder", 5),
            **coder("Coder 2", 30),
        }
    )
    docs_one = made(
        client,
        "Docs one",
        graph([part("w", "Write it", {"role": "Docs writer"})], [("start", "w"), ("w", "end")]),
    )
    ids = teams_of(client)
    with client.app.state.runner._factory() as session:
        for name in ("Web app", "Docs"):
            session.get_one(Team, ids[name]["id"]).lead_on = True
        session.commit()
    rows = [
        {"team_id": ids["Web app"]["id"], "no_recipe": True},
        {"team_id": ids["Docs"]["id"], "recipe_id": docs_one["id"]},
    ]
    cid = chat(client, project_dir, mode="auto_edit", measure=None, teams_mode="manual", teams=rows)
    first = sent(client, cid, "/candidates build it", WISH)
    answer(client, card(client, cid, "Which candidate"), "Stop")
    snap = until(client, cid, lambda s: asked(s) or turn(s, first)["status"] in DONE, 60)
    if asked(snap):  # (Docs' Ready for you)
        answer(client, asked(snap), "Take in")
    ended(client, cid, first)
    assert record(client, first) >= {"Coder", "Coder 2"}  # (another team's lead opened beside)
    assert sorted(kept(client, first)) == ["Coder", "Coder 2"]
    topic = topic_of(client, cid, first)
    second, _snap = later(client, cid, (lead, web), "auto_edit", "go on with the web app", topic)
    ended(client, cid, second)
    lead.on = web.on = docs.on = "three"
    patched = client.patch(
        f"/api/conversations/{cid}", json={"permission_mode": level}, headers=OWN
    )
    assert patched.status_code == 200
    third = sent(client, cid, "and the docs", None, topic_id=topic)
    snap = until(client, cid, lambda s: asked(s) or turn(s, third)["status"] in DONE, 60)
    assert kept_asked(snap) == [], kept_asked(snap)
    assert not (project_dir / "a.py").exists()
    assert sorted(kept(client, first)) == ["Coder", "Coder 2"]


# --- Stop, cancel or a restart at the pick ---------------------------------------------------------


@pytest.mark.parametrize("which", ["led", "synthetic"])
@pytest.mark.parametrize("how", ["stop", "cancel"])
def test_a_wish_stopped_or_cancelled_at_the_pick_leaves_both_cards_to_the_user(
    make_client, project_dir, which, how
):
    two = [step(plain("Web app lead" if which == "led" else "Coder", "l2")), GO_ON]
    client, _model, lead, web = setup(make_client, [step(ways(2, id="o1"))], two)
    cid = world(client, project_dir, which)
    first = sent(client, cid, "/candidates build it", WISH)
    pick = card(client, cid, "Which candidate")
    assert record(client, first) >= {"Coder", "Coder 2"}  # (at the pick)
    if how == "stop":
        answer(client, pick, "Stop")
    else:
        assert client.post(f"/api/runs/{first}/cancel", headers=OWN).status_code == 202
    ended(client, cid, first)
    assert record(client, first) >= {"Coder", "Coder 2"}  # (after it)
    assert sorted(kept(client, first)) == ["Coder", "Coder 2"] and offered(client, first) == set()
    second, _snap = later(client, cid, (lead, web), topic=topic_of(client, cid, first))
    snap = ended(client, cid, second)
    assert kept_asked(snap) == [] and not (project_dir / "a.py").exists()
    left = kept(client, first)
    users_take_in(client, left["Coder 2"])
    users_discard(client, left["Coder"])
    assert (project_dir / "a.py").read_text(encoding="utf-8") == "x" * 30
    assert kept(client, first) == {}


@pytest.mark.parametrize("which", ["led", "synthetic"])
def test_a_restart_at_a_wishs_pick_leaves_both_cards_to_the_user(settings_env, project_dir, which):
    from app.config import load_settings
    from app.main import create_app
    from tests.fakes import ScriptedModel
    from tests.keyed import TestClient

    first_steps = {
        "Lead": [step(ways(2, id="o1")), *FILL],
        "Web app lead": [step(plain("Coder", "c")), *FILL],
        **coder("Coder", 5),
        **coder("Coder 2", 30),
    }
    app_ = create_app(load_settings(settings_env), model=ScriptedModel(first_steps))
    with TestClient(app_, base_url="http://127.0.0.1:8790") as client:
        cid = world(client, project_dir, which)
        first = sent(client, cid, "/candidates build it", WISH)
        card(client, cid, "Which candidate")  # (KOLONİ stops while it waits here)
    again = {
        "Lead": [step(plain("Web app lead" if which == "led" else "Coder", "l2")), GO_ON, *FILL],
        "Web app lead": [text("done"), *FILL],
        "Coder": [text("done"), *FILL],
    }
    app_ = create_app(load_settings(settings_env), model=ScriptedModel(again))
    with TestClient(app_, base_url="http://127.0.0.1:8790") as client:
        assert record(client, first) >= {"Coder", "Coder 2"}  # (after the restart)
        assert sorted(kept(client, first)) == ["Coder", "Coder 2"]
        second = sent(client, cid, "go on with it", None, topic_id=topic_of(client, cid, first))
        snap = until(client, cid, lambda s: asked(s) or turn(s, second)["status"] in DONE, 60)
        assert kept_asked(snap) == [] and not (project_dir / "a.py").exists()
        left = kept(client, first)
        users_take_in(client, left["Coder 2"])
        users_discard(client, left["Coder"])
        assert (project_dir / "a.py").read_text(encoding="utf-8") == "x" * 30


# --- the record at every stage, and what may change it inside the turn --------------------------


@pytest.mark.parametrize("which", ["led", "synthetic"])
def test_a_wish_turns_record_reads_at_every_stage(make_client, project_dir, wait_run, which):
    gate, hold = Gate(), Gate()
    client, _model = make_client(
        {
            "Lead": [gate.step(text("first")), step(ways(2, id="o1")), *FILL],
            "Web app lead": [step(plain("Coder", "c")), *FILL],
            "Coder": [hold.step(step(write("a.py", "x" * 5, id="w5"))), text("built"), *FILL],
            **coder("Coder 2", 30),
        }
    )
    cid = world(client, project_dir, which)
    first = sent(client, cid, "first")
    gate.wait_partial()
    wish = sent(client, cid, "/candidates build it", WISH)
    assert record(client, wish) == set()  # (taken, waiting)
    gate.release()
    wait_run(client, cid, first)
    hold.wait_partial()
    assert record(client, wish) is not None  # (its candidates opening)
    hold.release()
    pick = card(client, cid, "Which candidate")
    assert record(client, wish) >= {"Coder", "Coder 2"}
    answer(client, pick, "Coder 2")
    answer(client, card(client, cid, "Ready for you"), "Take in")
    wait_run(client, cid, wish, timeout=60)
    assert record(client, wish) >= {"Coder", "Coder 2"}  # (its end)


def test_the_teams_picked_again_in_a_wish_turn_are_refused_and_its_record_stands(
    make_client, project_dir, wait_run
):
    """In a chat whose Orchestrator picks the teams: no pick of teams in a wish's turn - its world
    is fixed as it begins - so no row begins anew under its candidates."""
    client, _model = make_client(
        {
            "Lead": [
                step(ways(2, id="o1")),
                step(call("pick_teams", {"teams": [{"team": "Docs"}]}, "pt")),
                *FILL,
            ],
            "Web app lead": [step(plain("Coder", "c")), *FILL],
            **coder("Coder", 5),
            **coder("Coder 2", 30),
        }
    )
    ids = teams_of(client)
    cid = chat(client, project_dir, mode="auto_edit", measure=None, teams_mode="lead")
    with client.app.state.runner._factory() as session:  # (the rows an earlier pick left)
        for at, name in enumerate(("Web app", "Docs")):
            session.get_one(Team, ids[name]["id"]).lead_on = True
            session.add(
                ConversationTeam(
                    conversation_id=cid, team_id=ids[name]["id"], picked_by="lead", position=at
                )
            )
        session.commit()
    run_id = sent(client, cid, "/candidates build it", WISH)
    answer(client, card(client, cid, "Which candidate"), "Coder 2")
    answer(client, card(client, cid, "Ready for you"), "Take in")
    snap = wait_run(client, cid, run_id, timeout=60)
    (picked,) = [t for t in snap["tool_calls"] if t["provider_call_id"] == "pt"]
    assert picked["result"] == f"error: {candidates_chat.NO_PICK_HERE}"
    assert record(client, run_id) >= {"Coder", "Coder 2"}
    with client.app.state.runner._factory() as session:
        assert candidates_chat.is_led(candidates_chat.wish_of(session.get_one(Run, run_id)))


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


@pytest.mark.parametrize("which", ["led", "synthetic"])
def test_after_a_wish_stopped_at_its_pick_the_orchestrator_is_told_what_is_true(
    make_client, project_dir, wait_run, which
):
    from app.agent.candidates_mixin import KEPT_CANDIDATES, KEPT_WISH
    from app.agent.spawn_mixin import KEPT_RECIPES

    two = [step(plain("Web app lead" if which == "led" else "Coder", "l2"))]
    client, model, lead, web = setup(make_client, [step(ways(2, id="o1"))], two)
    cid = world(client, project_dir, which)
    first = sent(client, cid, "/candidates build it", WISH)
    answer(client, card(client, cid, "Which candidate"), "Stop")
    wait_run(client, cid, first, timeout=60)
    second, _snap = later(client, cid, (lead, web), "auto_edit", topic=topic_of(client, cid, first))
    ended(client, cid, second)
    said = told(model)
    heads = [one.split(":")[0] for one in (KEPT_CANDIDATES, KEPT_WISH, KEPT_RECIPES)]
    if which == "synthetic":  # (its row is none of the chat's: nothing is said of it later)
        assert not [head for head in heads if head in said], said[-2000:]
        return
    rows = "Web app (Candidates): stopped - Stopped by the user"  # (`recipe_run.told`)
    assert KEPT_WISH.format(rows=rows) in said, said[-2000:]
    assert heads[0] not in said and heads[2] not in said


def test_a_save_of_the_turns_own_candidates_row_never_takes_back_whom_it_opened(
    make_client, project_dir, wait_run
):
    """The Candidates entry is saved as a chat row is (`recipe_run.kept_on`): a later save whose
    state names nobody (as a row begun anew would) keeps the names an earlier one recorded."""
    client, _model, _lead, _web = setup(make_client, [step(ways(2, id="o1"))])
    cid = world(client, project_dir, "synthetic")
    run_id = sent(client, cid, "/candidates build it", WISH)
    answer(client, card(client, cid, "Which candidate"), "Coder 2")
    answer(client, card(client, cid, "Ready for you"), "Take in")
    wait_run(client, cid, run_id, timeout=60)
    was = record(client, run_id)
    assert was >= {"Coder", "Coder 2"}
    with client.app.state.runner._factory() as session:
        row, _team = candidates_chat.row_of(session, cid, run_id)
        row.state = {**row.state, "passes": []}
        candidates_chat.save(session, row)
        session.commit()
    assert record(client, run_id) == was
