"""An old chat's comparison once the code that ran its sides is gone: what `test_compare.py` and
`test_compare_scenarios.py` (which ran live sides) asserted of reading and deciding one, and
`test_compare_old_rows.py` does not. Every row is put in by hand (`test_compare_old_rows.seeded`)."""

from sqlalchemy import update

from app.api.compares import cost_of
from app.db.models import Agent, Run
from tests.test_compare_old_rows import ORIGIN, merges_of, seeded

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
