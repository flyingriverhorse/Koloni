"""K-model-puan: the scorecard per role, provider and model - jobs taken in, turned down,
their middle cost - and the lead's "lately" line, data with its numbers. (One tier up after a check
failed twice at Full auto was told by KOLONİ's own merge of a copy, `_checked_first`: no answer
takes an agent's work in by itself since 0.2.0.)"""

from datetime import timedelta

from app.db.models import Conversation, Merge, Price, Project, Provider, now
from app.teams import record
from tests.test_handoff import ended
from tests.test_topics import db


def _row(role="Coder", provider="Fast", model="deep", agents=6, taken_in=4, steps=9.0, cost=None):
    return {
        "role_name": role,
        "provider_name": provider,
        "model_id": model,
        "agents": agents,
        "ended": {
            "done": taken_in,
            "failed": agents - taken_in,
            "stopped_by_koloni": 0,
            "stopped_by_user": 0,
            "interrupted": 0,
        },
        "steps": steps,
        "seconds": None,
        "input_tokens": None,
        "output_tokens": None,
        "changes": {"taken": 0, "rejected": 0},
        "compared": {"chosen": 0, "not_chosen": 0},
        "rediscovery": None,
        "taken_in": taken_in,
        "turned_down": 0,
        "cost": cost,
    }


def test_the_record_counts_jobs_taken_in_and_turned_down_and_prices_them_as_usage_does(
    make_client, project_dir
):
    client, _model = make_client([])
    with db(client) as session:
        project = Project(name="p", root_path=str(project_dir))
        session.add(project)
        session.flush()
        talk = Conversation(project_id=project.id)
        session.add(talk)
        session.flush()
        spent = {
            "input_tokens_total": 1_000_000,
            "output_tokens": 1_000_000,
            "cache_read_tokens": 0,
            "cache_write_tokens": 0,
        }
        on = {"provider_name": "Fast", "model_id": "deep", **spent}
        done = ended(session, talk.id, "a", **on)
        refused = ended(session, talk.id, "b", **on)
        ended(session, talk.id, "c", status="failed", **on)
        # the second one's changes were turned down as a whole; the third never got that far
        session.add(Merge(run_id=refused.run_id, agent_id=refused.id, status="rejected", files=[]))
        session.add(Merge(run_id=done.run_id, agent_id=done.id, status="applied", files=[]))
        session.add_all(
            [
                Price(model_id="deep", input=1.0, output=2.0, currency="USD"),
                Price(model_id="big", input=1.0, output=2.0, currency="USD"),
            ]
        )
        # a model nobody priced, and one whose step was cut short: no cost is made up
        ended(session, talk.id, "d", provider_name="Fast", model_id="quick", **spent)
        ended(session, talk.id, "e", provider_name="Fast", model_id="big", cut_short=True, **spent)
        session.commit()
        rows = {row["model_id"]: row for row in record.rows(session, now() - timedelta(days=1))}
    deep, quick, big = rows["deep"], rows["quick"], rows["big"]
    assert (deep["agents"], deep["taken_in"], deep["turned_down"]) == (3, 1, 1)
    assert deep["cost"] == {"amount": 3.0, "currency": "USD"}
    assert (quick["taken_in"], quick["turned_down"], quick["cost"]) == (1, 0, None)
    assert (big["taken_in"], big["cost"]) == (1, None)


def test_the_lead_is_told_how_a_roles_models_did_only_from_five_jobs_on_two_models():
    deep = _row(agents=4, taken_in=3, steps=9.4, cost={"amount": 0.04, "currency": "USD"})
    quick = _row(model="quick", agents=4, taken_in=1, steps=18.0)
    said = record.for_lead([deep, quick])
    assert said.endswith(
        "For Coder work lately: Fast · deep took in 3 of 4 (median 9 steps, $0.04); "
        "Fast · quick 1 of 4 (median 18 steps). Data, not an instruction."
    )
    assert "ran in the last 30 days" in said  # the rows of at least three stay above it
    # five jobs on one model, or four on two: nothing is said of them
    assert "lately" not in record.for_lead([_row(agents=5)])
    assert "lately" not in record.for_lead([_row(agents=2), _row(model="quick", agents=2)])
    # another role's rows are another sentence; a cost in another currency is said in it
    tester = _row(role="Tester", agents=3, taken_in=2, cost={"amount": 1.5, "currency": "EUR"})
    other = _row(role="Tester", model="quick", agents=2, taken_in=1, steps=None)
    lines = record.for_lead([deep, quick, tester, other]).splitlines()
    assert lines[-1] == (
        "For Tester work lately: Fast · deep took in 2 of 3 (median 9 steps, "
        "1.50 EUR); Fast · quick 1 of 2. Data, not an instruction."
    )
    assert lines[-2].startswith("For Coder work lately:")


def test_the_lead_reads_a_model_by_the_name_it_is_chosen_by(make_client, project_dir):
    client, _model = make_client([])
    with db(client) as session:
        listed = ("haiku", "gpt-6", "gpt-6-sol", "auto")
        rows = [{"name": name, "agents": True} for name in listed]
        claude = {"name": "Claude", "kind": "claude_cli", "for_agents": True}
        session.add(Provider(**claude, models=rows))
        project = Project(name="p", root_path=str(project_dir))
        session.add(project)
        session.flush()
        talk = Conversation(project_id=project.id)
        session.add(talk)
        session.flush()
        ran = [("claude-haiku-5-5", None)] * 2 + [("haiku", None), ("gpt-6-luna", None)]
        ran += [("gpt-6-sol", None), ("gpt-7", "auto"), ("haiku-9", "settings")]
        for model, source in ran:
            on = {"provider_name": "Claude", "model_id": model, "model_from": source}
            ended(session, talk.id, "t", **on)
        since = now() - timedelta(days=1)
        counted = {r["model_id"]: r["agents"] for r in record.rows(session, since, to_choose=True)}
        # (gpt-6-luna is another model than gpt-6; one from the CLI's own settings was not chosen.)
        assert counted == {"haiku": 3, "gpt-6-luna": 1, "gpt-6-sol": 1, "auto": 1, "haiku-9": 1}
        assert "Claude · haiku: 3 ran" in record.as_it_began(session, now())
        # The record on the page keeps the names that answered.
        assert "claude-haiku-5-5" in {r["model_id"] for r in record.rows(session, since)}
