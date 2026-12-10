"""An old chat's comparison once the code that ran its sides is gone: what `test_compare.py` and
`test_compare_scenarios.py` (which ran live sides) asserted of reading and deciding one, and
`test_compare_old_rows.py` does not. Every row is put in by hand (`test_compare_old_rows.seeded`)."""

import pytest
from sqlalchemy import select, update

from app.agent import OLD_SIDE_TURN
from app.agent.merge import recover_interrupted
from app.api.compares import cost_of
from app.config import load_settings
from app.db.models import Agent, Compare, FileChange, Message, Run, Topic, now
from app.main import create_app
from app.workspace import copies
from tests.fakes import ScriptedModel
from tests.keyed import TestClient
from tests.test_agent_writes import write
from tests.test_chat_flow import text
from tests.test_compare_old_rows import ASKED, ORIGIN, chat, merges_of, seeded

ELSEWHERE = {"Origin": "http://elsewhere.example"}


def test_a_sides_cost_adds_up_the_priced_models_as_the_turns_summary_does():
    one = {"amount": 0.5, "currency": "USD"}
    assert cost_of([{"cost": one}, {"cost": {"amount": 0.25, "currency": "USD"}}]) == [
        {"amount": 0.75, "currency": "USD"}
    ]
    # a model of it with no price, or a part not known: at least that much
    assert cost_of([{"cost": one}, {"cost": None}]) == [
        {"amount": 0.5, "currency": "USD", "at_least": True}
    ]
    assert cost_of([{"cost": {**one, "cache_unpriced": True}}])[0]["at_least"] is True
    # two currencies: a sum of each, never one added to the other (B-09)
    assert cost_of(
        [
            {"cost": one},
            {"cost": {"amount": 1, "currency": "EUR"}},
            {"cost": {"amount": 0.25, "currency": "USD", "at_least": True}},
        ]
    ) == [{"amount": 0.75, "currency": "USD", "at_least": True}, {"amount": 1, "currency": "EUR"}]
    assert cost_of([{"cost": None}]) is None and cost_of([]) is None


def test_a_sides_tokens_read_and_no_price_is_no_cost(make_client, project_dir):
    client, _model = make_client([])
    compare_id, _cid, (alpha, _beta) = seeded(client, project_dir, cards=(None, None))
    with client.app.state.session_factory() as session:
        session.execute(
            update(Agent)
            .where(Agent.run_id == alpha)
            .values(input_tokens_total=20, output_tokens=8)
        )
        session.commit()
    sides = {s["run_id"]: s for s in client.get(f"/api/compares/{compare_id}").json()["sides"]}
    side = sides[alpha]
    assert (side["input_tokens"], side["output_tokens"], side["cost"]) == (20, 8, None), side


def test_nobody_starts_one_and_an_old_one_is_chosen_only_from_the_apps_own_page(
    make_client, project_dir
):
    client, _model = make_client([])
    compare_id, cid, (alpha, _beta) = seeded(client, project_dir)
    sides = [{"provider_id": "pa"}, {"provider_id": "pb"}]
    gone = client.post(
        f"/api/conversations/{cid}/compare",
        json={"content": "x", "sides": sides},
        headers=ORIGIN,
    )
    assert gone.status_code in (404, 405), gone.text
    url = f"/api/compares/{compare_id}/choose"
    refused = client.post(url, json={"run_id": alpha}, headers=ELSEWHERE)
    assert refused.status_code == 403
    assert client.get(f"/api/compares/{compare_id}").json()["status"] == "ready"
    assert not (project_dir / "greeting.txt").exists()
    assert client.post(url, json={"run_id": alpha}, headers=ORIGIN).status_code == 200


def test_discard_ends_a_side_left_running_or_queued_and_keeps_nothing(make_client, project_dir):
    """Rows only, no turn at work (a database a crash left so): Discard settles each."""
    client, _model = make_client([])
    compare_id, cid, (alpha, beta) = seeded(client, project_dir, cards=("kept", None))
    with client.app.state.session_factory() as session:
        for run_id, status in ((alpha, "running"), (beta, "queued")):
            run = session.get_one(Run, run_id)
            run.status, run.ended_at = status, None
        session.commit()
    assert client.get(f"/api/compares/{compare_id}").json()["status"] == "running"
    thrown = client.post(f"/api/compares/{compare_id}/discard", headers=ORIGIN)
    assert thrown.status_code == 200, thrown.text
    seen = client.get(f"/api/compares/{compare_id}").json()
    assert seen["status"] == "discarded"
    assert {s["run_id"]: s["status"] for s in seen["sides"]} == {
        alpha: "interrupted",
        beta: "cancelled",
    }
    assert merges_of(client, cid)[alpha]["status"] == "rejected"
    assert not (project_dir / "greeting.txt").exists()


@pytest.fixture
def pair(settings_env):
    """An app with providers Alpha and Beta whose scripted models would write greeting.txt and
    answer, the app's own model answering an ordinary message: (client, provider ids, models)."""
    alpha = ScriptedModel(
        [write("greeting.txt", "alpha\n"), text("Alpha made it.")], model_id="alpha-1"
    )
    beta = ScriptedModel(
        [write("greeting.txt", "beta\n"), text("Beta made it.")], model_id="beta-1"
    )
    own = ScriptedModel([text("Later.")])
    app = create_app(load_settings(settings_env), model=own, clients={"Alpha": alpha, "Beta": beta})
    with TestClient(app, base_url="http://127.0.0.1:8790", headers=ORIGIN) as client:
        ids = [
            client.post(
                "/api/providers",
                json={
                    "name": name,
                    "kind": "openai_compat",
                    "base_url": "http://127.0.0.1:9/v1",
                    "model_id": model_id,
                },
            ).json()["id"]
            for name, model_id in (("Alpha", "alpha-1"), ("Beta", "beta-1"))
        ]
        yield client, ids, (alpha, beta, own)


def waiting_sides(client, project_dir, ids, first: str) -> tuple[str, str, list[str]]:
    """An old comparison whose first side is `first` ("queued" or "running": it never ran;
    "completed": it ended), its second queued - and the user's own message queued behind them, in
    a chat at Full auto: the comparison's id, the chat's, and the three turns."""
    cid = chat(client, project_dir)
    client.patch(f"/api/conversations/{cid}", json={"permission_mode": "full_auto"})
    with client.app.state.session_factory() as session:
        topic = Topic(conversation_id=cid, title=ASKED)
        compare = Compare(conversation_id=cid, sides=[])
        session.add_all([topic, compare])
        session.flush()
        runs = []
        for status, compare_id, said in (
            (first, compare.id, ASKED),
            ("queued", compare.id, ASKED),
            ("queued", None, "and now?"),
        ):
            run = Run(conversation_id=cid, topic_id=topic.id, status=status, compare_id=compare_id)
            run.started_at = now() if status in ("running", "completed") else None
            run.ended_at = now() if status == "completed" else None
            session.add(run)
            session.flush()
            session.add(Message(conversation_id=cid, run_id=run.id, role="user", content=said))
            runs.append(run.id)
        compare.sides = [
            {"provider_id": provider_id, "model_id": model_id, "run_id": run_id}
            for provider_id, model_id, run_id in zip(ids, ("alpha-1", "beta-1"), runs, strict=False)
        ]
        session.commit()
        return compare.id, cid, runs


@pytest.mark.parametrize("entry", ["start_next", "start"])
def test_a_run_with_a_compare_id_is_never_begun(pair, project_dir, wait_run, entry):
    """No side of a comparison runs any more: one that reaches the runner - queued in its chat,
    or started - ends interrupted before anything of it is opened or asked of a model."""
    client, ids, (alpha, beta, own) = pair
    runner = client.app.state.runner
    first = "queued" if entry == "start_next" else "running"
    compare_id, cid, (side_a, side_b, later) = waiting_sides(client, project_dir, ids, first)
    if entry == "start_next":
        client.portal.call(runner.start_next, cid)
    else:
        client.portal.call(lambda: [runner.start(side_a)])  # (not awaited: it runs on)
    snap = wait_run(client, cid, later)
    runs = {run["id"]: run for run in snap["runs"]}
    for side in (side_a, side_b):
        assert (runs[side]["status"], runs[side]["error"]) == ("interrupted", OLD_SIDE_TURN)
    assert runs[later]["status"] == "completed", runs[later]  # the user's message goes on
    assert alpha.calls == [] and beta.calls == [] and own.calls
    assert {agent["run_id"] for agent in snap["agents"]} == {later}  # no agent of a side
    assert snap["merges"] == [] and not (project_dir / "greeting.txt").exists()
    made = copies.folders(client.app.state.runner.settings.runtime_root)
    assert not [one for one in made if one.exists() and any(one.iterdir())], made
    with client.app.state.session_factory() as session:
        assert session.scalars(select(FileChange.id)).all() == []
    # ...and its comparison is there to decide, as one a restart cut off.
    assert client.get(f"/api/compares/{compare_id}").json()["status"] == "ready"
    assert client.post(f"/api/compares/{compare_id}/discard").status_code == 200


def test_an_old_side_that_ended_is_left_as_it_was_if_started(pair, project_dir, wait_run):
    client, ids, (alpha, beta, _own) = pair
    runner = client.app.state.runner
    _compare_id, cid, (side_a, side_b, later) = waiting_sides(client, project_dir, ids, "completed")
    with client.app.state.session_factory() as session:
        ended = session.get_one(Run, side_a).ended_at
    client.portal.call(lambda: [runner.start(side_a)])  # (not awaited: it runs on)
    runs = {run["id"]: run for run in wait_run(client, cid, later)["runs"]}
    assert (runs[side_a]["status"], runs[side_a]["error"]) == ("completed", None)
    assert runs[side_b]["status"] == "interrupted" and runs[later]["status"] == "completed"
    assert alpha.calls == [] and beta.calls == []
    with client.app.state.session_factory() as session:
        assert session.get_one(Run, side_a).ended_at == ended


def interrupted_side(client, project_dir) -> tuple[str, str, str, str]:
    """An old open comparison whose first side a restart cut off (`recover_interrupted`, as the
    app runs it at start) and whose second ended with its work kept: (compare, chat, the two)."""
    compare_id, cid, (alpha, beta) = seeded(client, project_dir, cards=(None, "kept"))
    with client.app.state.session_factory() as session:
        run = session.get_one(Run, alpha)
        run.status, run.ended_at = "running", None
        session.commit()
    recover_interrupted(client.app.state.session_factory)
    seen = client.get(f"/api/compares/{compare_id}").json()
    assert {s["run_id"]: s["status"] for s in seen["sides"]} == {
        alpha: "interrupted",
        beta: "completed",
    }
    assert seen["status"] == "ready"
    return compare_id, cid, alpha, beta


def test_an_old_comparison_with_an_interrupted_side_can_still_be_decided(make_client, project_dir):
    client, _model = make_client([])
    # The ended side chosen: its kept work is taken in.
    compare_id, cid, _alpha, beta = interrupted_side(client, project_dir)
    chosen = client.post(
        f"/api/compares/{compare_id}/choose", json={"run_id": beta}, headers=ORIGIN
    )
    assert chosen.status_code == 200, chosen.text
    assert (chosen.json()["status"], chosen.json()["chosen_run_id"]) == ("chosen", beta)
    assert (project_dir / "greeting.txt").read_bytes() == b"beta\n"
    assert merges_of(client, cid)[beta]["status"] == "applied"
    (project_dir / "greeting.txt").unlink()
    # The cut-off side chosen: nothing of it to take, the other's kept work thrown away.
    compare_id, cid, alpha, beta = interrupted_side(client, project_dir)
    chosen = client.post(
        f"/api/compares/{compare_id}/choose", json={"run_id": alpha}, headers=ORIGIN
    )
    assert chosen.status_code == 200, chosen.text
    assert merges_of(client, cid)[beta]["status"] == "rejected"
    assert not (project_dir / "greeting.txt").exists()
    # Or both discarded.
    compare_id, cid, _alpha, beta = interrupted_side(client, project_dir)
    thrown = client.post(f"/api/compares/{compare_id}/discard", headers=ORIGIN)
    assert thrown.status_code == 200 and thrown.json()["status"] == "discarded", thrown.text
    assert merges_of(client, cid)[beta]["status"] == "rejected"
    assert not (project_dir / "greeting.txt").exists()
