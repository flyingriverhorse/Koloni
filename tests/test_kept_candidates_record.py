"""The turn's record of whom its recipe's steps opened (`Run.teams`: `passes`, and `step_agents`
carried by `recipe_run.kept_on`) is never taken back inside the turn - not by the teams picked again
(`pick_teams`), a "waiting" save of a row begun anew (`_mark_not_run`), nor the user's save of the
chat's teams while it runs - so a later turn's kept-work card never offers a candidate's copy. A
turn whose record cannot be read offers nothing of it there (`_kept_offerable`); and the
Orchestrator is told of that card only where one will come (`_kept_recipes`)."""

from sqlalchemy import select

from app.db.models import Merge, Run
from app.teams import recipe_run
from tests.conftest import Gate, scaled
from tests.test_chat_flow import text
from tests.test_claim_scenarios import write
from tests.test_kept_candidates import (
    BUILD,
    FILL,
    GO_ON,
    LEFTOVER,
    MEASURE,
    OWN,
    SCRIPT,
    TRY,
    Phased,
    card,
    chat,
    failing,
    kept,
    kept_cards,
    names,
    passes,
    scripts,
    second_turn,
    sent,
    spawn,
    users_take_in,
)
from tests.test_parallel import until
from tests.test_recipe_run_scenarios import answer, made
from tests.test_spawn import call, step

# What the Orchestrator is told where a kept card will come (`KEPT_RECIPES`).
ASKED_FIRST = "Opening its team again, the user is asked first"
# ... and where only candidates' own copies wait (`KEPT_CANDIDATES`).
LEFT_TOLD = "An earlier turn's candidates no pick took in wait for the user"


def coders():
    return {
        "Coder": [*failing(), text("built"), *FILL],
        "Coder 2": [step(write("a.py", "x" * 30, id="w2")), text("built"), *FILL],
        "Coder 3": [step(write("a.py", "x" * 40, id="w3")), text("built"), *FILL],
        "Coder 4": [step(write("a.py", "x" * 50, id="w4")), text("built"), *FILL],
    }


def again(size):
    return [step(write("a.py", "y" * size, id=f"v{size}")), text("built"), *FILL]


def picked(id):
    return step(
        call("pick_teams", {"teams": [{"team": "Web app", "recipe": "Try two", "why": "it"}]}, id)
    )


def lead_chat(client, project_dir):
    """A chat whose Orchestrator picks its teams ("Lead decides"), at Full auto, with a measure."""
    (project_dir / "measure.py").write_text(SCRIPT, encoding="utf-8")
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    patched = client.patch(f"/api/projects/{pid}", json={"measure_command": MEASURE}, headers=OWN)
    assert patched.status_code == 200, patched.text
    made(client, "Try two", TRY)
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    patched = client.patch(
        f"/api/conversations/{cid}",
        json={"permission_mode": "full_auto", "spawn_approval": "never", "teams_mode": "lead"},
        headers=OWN,
    )
    assert patched.status_code == 200, patched.text
    return cid


def stays_out(client, cid, project_dir, wait_run, first, leftovers):
    """Turn two at Full auto opens the team again: no kept card, and no leftover (path: what the
    candidate wrote there) in the project; then the failed Coder's is still the user's to take in."""
    second, snap = second_turn(client, cid, wait_run)
    for path, said in leftovers.items():
        assert not (project_dir / path).exists() or (project_dir / path).read_text() != said, path
    assert kept_cards(snap, second) == []
    users_take_in(client, kept(client, first)["Coder"])
    assert (project_dir / "b.py").read_text(encoding="utf-8") == LEFTOVER


def test_the_teams_picked_again_in_the_turn_keep_its_candidates_on_record(
    make_client, project_dir, wait_run
):
    # (Before: the second pick_teams began the row anew in the same turn; its save took
    # Coder and Coder 2 off the turn's record, and turn 2's kept card took the failed Coder's b.py in.)
    lead = Phased(
        one=[picked("p1"), spawn("Coder", "o1"), picked("p2"), spawn("Coder", "o2"), text("done")],
        two=[spawn("Coder", "l2"), GO_ON, text("done")],
    )
    client, _model = make_client({"Lead": [lead.step() for _ in range(20)], **coders()})
    cid = lead_chat(client, project_dir)
    first = sent(client, cid, "build it")
    snap = wait_run(client, cid, first, timeout=90)
    assert names(snap, passes(client, first)) == ["Coder", "Coder 2", "Coder 3", "Coder 4"]
    assert list(kept(client, first)) == ["Coder"]
    (drawn,) = next(r for r in snap["runs"] if r["id"] == first)["teams"]  # (the page's: as it ran)
    drawn_passes = {a for one in drawn["state"]["passes"] for a in one["agents"]}
    assert "step_agents" not in drawn and names(snap, drawn_passes) == ["Coder 3", "Coder 4"]
    lead.on = "two"
    stays_out(client, cid, project_dir, wait_run, first, {"b.py": LEFTOVER})


def test_the_teams_picked_again_while_its_candidates_work_keep_them_on_record(
    make_client, project_dir, wait_run
):
    # (Before: the candidates ended with no row to pick them, the turn's end saved the new
    # row "waiting" and took them off the record; turn 2 took both copies in with no pick at all.)
    held, after = Gate(), Gate()
    away = step(
        call("spawn_agent", {"role": "Coder", "task": "write a.py", "background": True}, "o1")
    )
    lead = Phased(
        one=[picked("p1"), away, picked("p2"), after.step(text("done")), text("done")],
        two=[spawn("Coder", "l2"), GO_ON, text("done")],
    )
    steps = {
        "Lead": [lead.step() for _ in range(20)],
        # (Turn two's Coder and Coder 2 write a.py too: its pick has a measure to go by.)
        "Coder": [step(write("b.py", LEFTOVER, id="w1")), held.step(text("built")), *again(5)],
        "Coder 2": [step(write("a.py", "x" * 30, id="w2")), held.step(text("built")), *again(6)],
    }
    client, _model = make_client(steps)
    cid = lead_chat(client, project_dir)
    first = sent(client, cid, "build it")
    assert after._partial_seen.wait(scaled(60)), "the Orchestrator never came past its second pick"
    held.release()
    until(
        client,
        cid,
        lambda s: (
            sorted(a["name"] for a in s["agents"] if a["status"] == "completed" and a["depth"])
            == ["Coder", "Coder 2"]
        ),
        timeout=60,
    )
    after.release()
    snap = wait_run(client, cid, first, timeout=90)
    assert names(snap, passes(client, first)) == ["Coder", "Coder 2"]
    assert sorted(kept(client, first)) == ["Coder", "Coder 2"]
    lead.on = "two"
    stays_out(client, cid, project_dir, wait_run, first, {"a.py": "x" * 30, "b.py": LEFTOVER})


def test_the_users_save_of_the_teams_mid_turn_keeps_its_candidates_on_record(
    make_client, project_dir, wait_run
):
    # (Before: the same rows saved while the turn ran, the lead opened again: the record
    # named only its new candidates.)
    held = Gate()
    lead = Phased(
        one=[spawn("Web app lead", "o1"), held.step(spawn("Web app lead", "o2")), text("done")],
        two=[spawn("Web app lead", "l2"), GO_ON, text("done")],
    )
    web = Phased(one=[spawn("Coder", "c"), text("done")], two=[text("done")])
    steps = {
        "Lead": [lead.step() for _ in range(20)],
        "Web app lead": [web.step() for _ in range(12)],
        "Web app lead 2": [spawn("Coder", "c3"), *[text("done")] * 6],
        **coders(),
    }
    client, _model = make_client(steps)
    cid = chat(client, project_dir, "full_auto", MEASURE)
    first = sent(client, cid, "build it")
    assert held._partial_seen.wait(scaled(60)), "the Orchestrator never came to its second step"
    teams = client.get(f"/api/conversations/{cid}").json()["conversation"]["teams"]
    rows = [
        {"team_id": one["team_id"], "recipe_id": one["recipe_id"], "no_recipe": one["no_recipe"]}
        for one in teams
    ]
    saved = client.patch(f"/api/conversations/{cid}", json={"teams": rows}, headers=OWN)
    assert saved.status_code == 200, saved.text
    held.release()
    snap = wait_run(client, cid, first, timeout=90)
    assert {"Coder", "Coder 2", "Coder 3", "Coder 4"} <= set(names(snap, passes(client, first)))
    assert list(kept(client, first)) == ["Coder"]
    lead.on = web.on = "two"
    stays_out(client, cid, project_dir, wait_run, first, {"b.py": LEFTOVER})


def offered(client, run_id):
    runner = client.app.state.runner
    with runner._factory() as session:
        return list(
            session.scalars(
                select(Merge.id).where(
                    runner._kept_offerable(session, {run_id}),
                    Merge.status == "interrupted",
                    Merge.kept_in.is_not(None),
                )
            )
        )


def test_a_turn_whose_record_cannot_be_read_offers_nothing(make_client, project_dir, wait_run):
    # Fail closed: every turn that keeps a copy saved its rows on its record (`keep_turn`); one
    # with none, or one that cannot be read, may hide a candidate - nothing of it is offered.
    coder = [step(write("a.py", "built\n", id="w1")), text("built"), *FILL]
    steps, _phases = scripts(coder)
    client, _model = make_client(steps)
    cid = chat(client, project_dir, drawn=BUILD)
    first = sent(client, cid, "build it")
    card(client, cid, first, "Ready for you")
    assert client.post(f"/api/runs/{first}/cancel", headers=OWN).status_code == 202
    wait_run(client, cid, first, timeout=60)
    (lead,) = offered(client, first)  # the recipe's copy, the Orchestrator's
    with client.app.state.runner._factory() as session:
        good = session.get_one(Run, first).teams
    state = {"run_id": first, "status": "stopped"}
    for bad in (
        None,
        [],
        [{}],
        [{**good[0], "state": None}],
        [{**good[0], "state": {}}],
        [{**good[0], "state": {**state, "passes": "x"}}],
        [{**good[0], "state": {**state, "passes": [{"part": "build", "agents": None}]}}],
        [{**good[0], "state": {**state, "passes": [None]}}],
        [{**good[0], "step_agents": [1]}],
        [{**good[0], "step_agents": "Coder"}],
        [{**good[0], "step_agents": None}],  # (an earlier save that could not be read, `kept_on`)
        "teams",
        [*good, {"state": None}],
    ):
        with client.app.state.runner._factory() as session:
            session.get_one(Run, first).teams = bad
            session.commit()
        assert offered(client, first) == [], bad
    with client.app.state.runner._factory() as session:
        session.get_one(Run, first).teams = good
        session.commit()
    assert offered(client, first) == [lead]


def told(model):
    """All the Orchestrator was sent, its system prompt too."""
    return "\n".join(str(m.get("content")) for call in model.calls_of["Lead"] for m in call)


def test_the_orchestrator_is_told_of_a_kept_card_only_where_one_comes(
    make_client, project_dir, wait_run
):
    # (Before: where only candidates' copies waited it was told "the user is asked first";
    # no card came, and the recipe started again at once.)
    coder = [step(write("b.py", LEFTOVER, id="w1")), text("built"), *FILL]
    steps, (lead, web) = scripts(coder, [spawn("Web app lead", "l2")], [text("done")])
    client, model = make_client(steps)
    cid = chat(client, project_dir)
    first = sent(client, cid, "build it")
    answer(client, card(client, cid, first, "Which candidate's work goes on?"), "Stop")
    wait_run(client, cid, first, timeout=60)
    lead.on = web.on = "two"
    second, snap = second_turn(client, cid, wait_run, "auto_edit")
    assert kept_cards(snap, second) == []
    said = told(model)
    assert ASKED_FIRST not in said and LEFT_TOLD in said, said[-3000:]
    # (Another row's own kept copy may still bring its card: nothing is asked about these.)
    assert "opening its team again asks nothing about them: its recipe starts again" in said


def test_the_orchestrator_is_still_told_of_the_card_where_the_recipes_copy_waits(
    make_client, project_dir, wait_run
):
    steps, (lead, web) = scripts(failing(), [spawn("Web app lead", "l2"), GO_ON], [text("done")])
    client, model = make_client(steps)
    cid = chat(client, project_dir)
    first = sent(client, cid, "build it")
    answer(client, card(client, cid, first, "Which candidate's work goes on?"), "Coder 2")
    card(client, cid, first, "Ready for you")
    assert client.post(f"/api/runs/{first}/cancel", headers=OWN).status_code == 202
    wait_run(client, cid, first, timeout=60)
    lead.on = web.on = "two"
    second, snap = second_turn(client, cid, wait_run)
    assert len(kept_cards(snap, second)) == 1
    said = told(model)
    assert ASKED_FIRST in said and LEFT_TOLD not in said


def test_a_save_of_the_turns_record_keeps_every_earlier_saves_step_agents():
    def entry(team, agents, run="r1", **more):
        return {
            "team_id": team,
            "state": {"run_id": run, "passes": [{"part": "a", "agents": agents}]},
            **more,
        }

    teams = [entry("docs", ["Writer"])]
    for agents in (["Coder", "Coder 2"], ["Coder 3"], []):  # (begun anew twice, then "waiting")
        teams = recipe_run.kept_on(teams, entry("web", agents))
    assert [one["team_id"] for one in teams] == [
        "docs"
    ]  # (a team not on it yet: keep_turn adds it)
    teams = [*teams, kept := entry("web", [])]
    for agents in (["Coder", "Coder 2"], ["Coder 3"], []):
        teams = recipe_run.kept_on(teams, kept := entry("web", agents))
    assert teams[0] == entry("docs", ["Writer"]) and teams[1] is kept
    assert kept["step_agents"] == ["Coder", "Coder 2", "Coder 3"]
    assert recipe_run.step_agents(teams) == {"Writer", "Coder", "Coder 2", "Coder 3"}
    gone = [entry("docs", ["Writer"]), {"team_id": "web", "state": None}]
    assert recipe_run.kept_on(gone, kept := entry("web", ["Coder"]))[1]["step_agents"] is None
    assert recipe_run.step_agents([kept]) is None
