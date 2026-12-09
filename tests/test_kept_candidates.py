"""A candidate's own copy - one that failed, one no pick brought on, a turn stopped or cut at its
pick - goes into the project only by its step's pick or by the user's own Take in on its card. A
later turn's kept-work card, which the Orchestrator answers at Full auto with no end check on what
lands, never offers it (`_kept_offerable`): not after a pick emptied the row's part, a later run of
the row, a change of the chat's teams or a restart. Its card stays the user's: Take in and Discard
work, and nothing waits on it."""

import json

import pytest
from sqlalchemy import select

from app.db.models import Agent, Conversation, Merge, Run
from tests.test_chat_flow import text
from tests.test_chat_teams_scenarios import teams_of
from tests.test_claim_scenarios import write
from tests.test_parallel import until
from tests.test_recipe_evolve_scenarios import MEASURE, SCRIPT
from tests.test_recipe_run_scenarios import answer, asked, made
from tests.test_recipes_scenarios import graph
from tests.test_recipes_scenarios import step as part
from tests.test_spawn import call, step

OWN = {"Origin": "http://127.0.0.1:8790"}
TRY = graph(
    [part("try", "Try it", {"candidates": "Coder", "most": 2})], [("start", "try"), ("try", "end")]
)
BUILD = graph(
    [part("build", "Build it", {"role": "Coder"})], [("start", "build"), ("build", "end")]
)
# The Orchestrator's own answer to a card at Full auto (`_lead_answers`), as a model gives it.
GO_ON = text(json.dumps({"answer": "Take it in and go on", "why": "the earlier work is good"}))
KEPT = "an earlier turn's work waits as a kept copy"
LEFTOVER = "the failed candidate's leftover"
FILL = [text("nothing more")] * 6


class Phased:
    """A model's steps by turn: each step taken is the next of the turn that is on."""

    def __init__(self, **phases):
        self.phases, self.on = phases, next(iter(phases))

    def step(self):
        async def take(on_delta):
            left = self.phases[self.on]
            result = left.pop(0) if left else text("nothing more")
            if callable(result):  # (a Gate's held step)
                return await result(on_delta)
            await on_delta(result.content)
            return result

        return take


def spawn(role, id):
    return step(call("spawn_agent", {"role": role, "task": "write a.py"}, id))


def scripts(coder, lead_two=(), web_two=()):
    """Turn one: the Orchestrator opens Web app's lead, which opens one Coder - KOLONİ the step's
    other (`_candidates_beside`). Turn two: `lead_two`, `web_two`. Coder 2 writes a.py (30)."""
    lead = Phased(one=[spawn("Web app lead", "o1")], two=[*lead_two])
    web = Phased(one=[spawn("Coder", "c")], two=[*web_two])
    steps = {
        "Lead": [lead.step() for _ in range(20)],
        "Web app lead": [web.step() for _ in range(10)],
        "Coder": coder,
        "Coder 2": [step(write("a.py", "x" * 30, id="w2")), text("built"), *FILL],
    }
    return steps, (lead, web)


def failing():
    return [step(write("b.py", LEFTOVER, id="w1")), RuntimeError("its model broke")]


def chat(client, project_dir, mode="auto_edit", measure=None, drawn=TRY):
    """A Manual chat of Web app (by `drawn`) and Docs (no recipe), both leads on."""
    (project_dir / "measure.py").write_text(SCRIPT, encoding="utf-8")
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    if measure:
        patched = client.patch(
            f"/api/projects/{pid}", json={"measure_command": measure}, headers=OWN
        )
        assert patched.status_code == 200, patched.text
    recipe = made(client, "Try two", drawn)
    ids = teams_of(client)
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    rows = [
        {"team_id": ids["Web app"]["id"], "recipe_id": recipe["id"]},
        {"team_id": ids["Docs"]["id"], "no_recipe": True},
    ]
    patched = client.patch(
        f"/api/conversations/{cid}",
        json={
            "permission_mode": mode,
            "spawn_approval": "never",
            "teams_mode": "manual",
            "teams": rows,
        },
        headers=OWN,
    )
    assert patched.status_code == 200, patched.text
    return cid


def sent(client, cid, content):
    posted = client.post(
        f"/api/conversations/{cid}/messages", json={"content": content}, headers=OWN
    )
    assert posted.status_code == 201, posted.text
    return posted.json()["run"]["id"]


def mode(client, cid, level):
    patched = client.patch(
        f"/api/conversations/{cid}", json={"permission_mode": level}, headers=OWN
    )
    assert patched.status_code == 200, patched.text


def card(client, cid, run_id, words):
    def found(snap):
        one = asked(snap)
        return one is not None and one["run_id"] == run_id and words in one["question"]

    return asked(until(client, cid, found, timeout=60))


def kept(client, run_id):
    """Each kept copy of the turn - (its agent's name, its id) - as the user's cards show them."""
    with client.app.state.runner._factory() as session:
        return {
            name: merge
            for merge, name in session.execute(
                select(Merge.id, Agent.name)
                .join(Agent, Agent.id == Merge.agent_id)
                .where(
                    Merge.run_id == run_id,
                    Merge.status == "interrupted",
                    Merge.kept_in.is_not(None),
                )
            )
        }


def kept_cards(snap, run_id):
    return [q for q in snap["questions"] if q["run_id"] == run_id and KEPT in q["question"]]


def passes(client, run_id):
    """The agents the turn's rows opened for a step, as the turn kept them (`Run.teams`: each
    entry's `passes`, and those an earlier save of it carried, `step_agents`)."""
    with client.app.state.runner._factory() as session:
        teams = session.get_one(Run, run_id).teams or []
    return {
        a for one in teams for p in (one["state"] or {}).get("passes", []) for a in p["agents"]
    } | {a for one in teams for a in one.get("step_agents", [])}


def names(snap, ids):
    return sorted(a["name"] for a in snap["agents"] if a["id"] in ids)


def failed_then_picked(make_client, project_dir, wait_run, by_koloni):
    """Turn one: Coder writes b.py and its model fails; Coder 2 is picked - by KOLONİ's measure
    at Full auto, or by the user's word, then the user's Take in - and its a.py is in."""
    steps, (lead, web) = scripts(failing(), [spawn("Web app lead", "l2"), GO_ON], [text("done")])
    client, _model = make_client(steps)
    if by_koloni:
        cid = chat(client, project_dir, "full_auto", MEASURE)
        first = sent(client, cid, "build it")
    else:
        cid = chat(client, project_dir)
        first = sent(client, cid, "build it")
        pick = card(client, cid, first, "Which candidate's work goes on?")
        assert pick["options"] == ["Coder 2", "Stop"]
        answer(client, pick, "Coder 2")
        answer(client, card(client, cid, first, "Ready for you"), "Take in")
    snap = wait_run(client, cid, first, timeout=60)
    assert (project_dir / "a.py").read_text(encoding="utf-8") == "x" * 30
    assert not (project_dir / "b.py").exists()
    assert list(kept(client, first)) == ["Coder"]  # (the failed one's, kept at its failure)
    assert names(snap, passes(client, first)) == ["Coder", "Coder 2"]
    lead.on = web.on = "two"
    return client, cid, first


def second_turn(client, cid, wait_run, level="full_auto", content="go on with it"):
    mode(client, cid, level)
    second = sent(client, cid, content)
    return second, wait_run(client, cid, second, timeout=60)


def users_take_in(client, merge_id):
    taken = client.post(f"/api/merges/{merge_id}/approve", json={"choices": {}}, headers=OWN)
    assert taken.status_code == 200, taken.text


def users_discard(client, merge_id):
    thrown = client.post(f"/api/merges/{merge_id}/reject", headers=OWN)
    assert thrown.status_code == 200, thrown.text


@pytest.mark.parametrize("by_koloni", [True, False], ids=["koloni-picks", "user-picks"])
def test_a_failed_candidates_leftover_is_not_taken_in_by_a_later_turns_kept_card(
    make_client, project_dir, wait_run, by_koloni
):
    # Found by a review (A5x / A6x): turn 2's kept card, answered by the Orchestrator at Full auto,
    # took the failed Coder's b.py in - never measured, never picked, no end check.
    client, cid, first = failed_then_picked(make_client, project_dir, wait_run, by_koloni)
    second, snap = second_turn(client, cid, wait_run)
    assert next(r for r in snap["runs"] if r["id"] == second)["status"] == "completed"
    assert not (project_dir / "b.py").exists()
    assert kept_cards(snap, second) == []
    (leftover,) = kept(client, first).values()  # still the user's card
    users_take_in(client, leftover)
    assert (project_dir / "b.py").read_text(encoding="utf-8") == LEFTOVER


def test_the_picked_work_of_a_turn_cut_at_ready_is_still_offered_and_the_failed_ones_is_not(
    make_client, project_dir, wait_run
):
    # (A2x: the failed one's file landed and the picked work clashed and stayed out.)
    steps, (lead, web) = scripts(failing(), [spawn("Web app lead", "l2"), GO_ON], [text("done")])
    client, _model = make_client(steps)
    cid = chat(client, project_dir)
    first = sent(client, cid, "build it")
    answer(client, card(client, cid, first, "Which candidate's work goes on?"), "Coder 2")
    card(client, cid, first, "Ready for you")
    assert client.post(f"/api/runs/{first}/cancel", headers=OWN).status_code == 202
    wait_run(client, cid, first, timeout=60)
    assert sorted(kept(client, first)) == ["Coder", "Lead"]  # the recipe's copy is the Lead's
    lead.on = web.on = "two"
    second, snap = second_turn(client, cid, wait_run)
    (offered,) = kept_cards(snap, second)
    assert offered["question"] == (
        "Web app: an earlier turn's work waits as a kept copy, not in the project. Take it in "
        "and go on from it, or start again without it? Some of it is unfinished: an agent "
        "stopped before it finished its work."
    )  # (as before: the recipe's copy of a turn cut short)
    assert offered["answer"] == "Take it in and go on" and offered["lead_why"]
    assert (project_dir / "a.py").read_text(encoding="utf-8") == "x" * 30
    assert not (project_dir / "b.py").exists() and list(kept(client, first)) == ["Coder"]


def test_after_stop_at_the_pick_neither_candidate_is_offered_and_both_cards_are_the_users(
    make_client, project_dir, wait_run
):
    # (G1 / F1b: Stop at the pick card, then a later turn's kept card took one candidate in.)
    coder = [step(write("b.py", LEFTOVER, id="w1")), text("built"), *FILL]
    steps, (lead, web) = scripts(coder, [spawn("Web app lead", "l2"), GO_ON], [text("done")])
    client, _model = make_client(steps)
    cid = chat(client, project_dir)
    first = sent(client, cid, "build it")
    pick = card(client, cid, first, "Which candidate's work goes on?")
    assert sorted(pick["options"]) == ["Coder", "Coder 2", "Stop"]
    answer(client, pick, "Stop")
    wait_run(client, cid, first, timeout=60)
    assert sorted(kept(client, first)) == ["Coder", "Coder 2"]
    lead.on = web.on = "two"
    second, snap = second_turn(client, cid, wait_run)
    assert next(r for r in snap["runs"] if r["id"] == second)["status"] == "completed"
    assert not (project_dir / "a.py").exists() and not (project_dir / "b.py").exists()
    assert kept_cards(snap, second) == []
    left = kept(client, first)
    assert sorted(left) == ["Coder", "Coder 2"]
    users_take_in(client, left["Coder 2"])
    users_discard(client, left["Coder"])
    assert (project_dir / "a.py").read_text(encoding="utf-8") == "x" * 30
    assert not (project_dir / "b.py").exists() and kept(client, first) == {}


@pytest.mark.parametrize("between", ["run-again", "teams-patched"])
def test_a_failed_candidate_stays_out_after_its_rows_state_is_replaced(
    make_client, project_dir, wait_run, between
):
    client, cid, first = failed_then_picked(make_client, project_dir, wait_run, by_koloni=False)
    if between == "run-again":  # (the row run in turn two: its state is that turn's)
        second, snap = second_turn(client, cid, wait_run, "auto_edit")
        assert kept_cards(snap, second) == []
        with client.app.state.runner._factory() as session:
            assert all(
                (row.state or {}).get("run_id") != first
                for row in session.get_one(Conversation, cid).teams
            )
    else:  # (the user's change of the chat's teams: every row's state is gone)
        teams = client.get(f"/api/conversations/{cid}").json()["conversation"]["teams"]
        rows = [{"team_id": one["team_id"], "recipe_id": one["recipe_id"]} for one in teams]
        rows[1] = {"team_id": rows[1]["team_id"], "no_recipe": True}
        patched = client.patch(f"/api/conversations/{cid}", json={"teams": rows}, headers=OWN)
        assert patched.status_code == 200, patched.text
    third, snap = second_turn(client, cid, wait_run, content="and once more")
    assert not (project_dir / "b.py").exists() and kept_cards(snap, third) == []
    runner = client.app.state.runner
    with runner._factory() as session:  # (by the turn's own record, whatever the rows hold now)
        offered = session.scalars(
            select(Merge.id).where(
                runner._kept_offerable(session, {first}),
                Merge.status == "interrupted",
                Merge.kept_in.is_not(None),
            )
        )
        assert set(offered) == set() and list(kept(client, first)) == ["Coder"]


def test_a_failed_candidate_stays_out_after_a_restart(settings_env, project_dir, wait_run):
    from app.config import load_settings
    from app.main import create_app
    from tests.fakes import ScriptedModel
    from tests.keyed import TestClient

    steps, _phases = scripts(failing())
    app_ = create_app(load_settings(settings_env), model=ScriptedModel(steps))
    with TestClient(app_, base_url="http://127.0.0.1:8790") as client:
        cid = chat(client, project_dir)
        first = sent(client, cid, "build it")
        answer(client, card(client, cid, first, "Which candidate's work goes on?"), "Coder 2")
        answer(client, card(client, cid, first, "Ready for you"), "Take in")
        wait_run(client, cid, first, timeout=60)
    again = {
        "Lead": [spawn("Web app lead", "l2"), GO_ON, *FILL],
        "Web app lead": [text("done"), *FILL],
    }
    app_ = create_app(load_settings(settings_env), model=ScriptedModel(again))
    with TestClient(app_, base_url="http://127.0.0.1:8790") as client:
        second, snap = second_turn(client, cid, wait_run)
        assert next(r for r in snap["runs"] if r["id"] == second)["status"] == "completed"
        assert not (project_dir / "b.py").exists() and kept_cards(snap, second) == []
        (leftover,) = kept(client, first).values()
        users_take_in(client, leftover)
        assert (project_dir / "b.py").read_text(encoding="utf-8") == LEFTOVER


def test_a_plain_steps_kept_work_is_still_offered_as_before(make_client, project_dir, wait_run):
    # Unchanged: a plain step's agent works in the recipe's copy, kept in the Orchestrator's name -
    # offered by the kept card, and taken in at Full auto by the Orchestrator's word.
    coder = [step(write("a.py", "built\n", id="w1")), text("built"), *FILL]
    steps, (lead, web) = scripts(coder, [spawn("Web app lead", "l2"), GO_ON], [text("done")])
    client, _model = make_client(steps)
    cid = chat(client, project_dir, drawn=BUILD)
    first = sent(client, cid, "build it")
    card(client, cid, first, "Ready for you")
    assert client.post(f"/api/runs/{first}/cancel", headers=OWN).status_code == 202
    snap = wait_run(client, cid, first, timeout=60)
    assert list(kept(client, first)) == ["Lead"] and names(snap, passes(client, first)) == ["Coder"]
    lead.on = web.on = "two"
    second, snap = second_turn(client, cid, wait_run)
    (offered,) = kept_cards(snap, second)
    assert offered["answer"] == "Take it in and go on"
    assert (project_dir / "a.py").read_text(encoding="utf-8") == "built\n"
