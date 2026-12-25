"""Slice 56: a project's day counted from the record (Usage › Today), and the numbers said in
words by a model, on the user's own click. (Its summary sent at a time the user set is gone since
0.2.0: a settings row that still holds that time is read by nothing - below.)"""

from datetime import UTC, date, datetime

from app.api import day as day_api
from app.api.board import waiting_in
from app.db.models import FileChange, Project
from app.db.settings_models import app_settings
from app.llm.model_client import ModelUnavailable
from app.toolbox import web
from tests.test_agent_writes import write
from tests.test_chat_flow import text
from tests.test_usage_scenarios import ORIGIN, began, turn

# Once for the file: what is counted from it may only be of later (a run over midnight
# counts more, never less).
MIDNIGHT = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)


def day_of(client, pid):
    return client.get(f"/api/projects/{pid}/day", params={"since": MIDNIGHT.isoformat()}).json()


def words(client, pid, cid):
    return client.post(
        f"/api/projects/{pid}/day/words",
        json={"since": MIDNIGHT.isoformat(), "conversation_id": cid},
    )


def test_a_cost_is_said_only_when_every_model_has_one_in_one_currency(
    make_client, wait_run, project_dir, monkeypatch
):
    client, _model, pid, cid = began(make_client, project_dir, [text("a", 1_000_000, 500_000)])
    turn(client, wait_run, cid)
    price = {"model_id": "fake-model", "input": 3, "output": 15, "currency": "USD"}
    assert client.put("/api/prices", json=price).status_code == 200
    seen = day_of(client, pid)
    assert (seen["cost"]["amount"], seen["cost"]["currency"]) == (10.5, "USD")

    # two models, priced in two currencies: never a sum of the two
    def two(**_asked):
        row = {"input_tokens": 1, "output_tokens": 1, "unknown_agents": 0}
        return {
            "by_model": [
                {**row, "cost": {"amount": 1.0, "currency": "USD"}},
                {**row, "cost": {"amount": 1.0, "currency": "EUR"}},
            ]
        }

    monkeypatch.setattr(day_api, "usage", two)
    assert day_of(client, pid)["cost"] is None


def test_only_what_reached_the_project_is_a_changed_file(make_client, wait_run, project_dir):
    client, _model, pid, cid = began(
        make_client, project_dir, [write("a.txt", "one\n"), text("made a")]
    )
    run = turn(client, wait_run, cid, "make a")
    agent = client.get(f"/api/conversations/{cid}").json()["agents"][0]["id"]
    with client.app.state.session_factory() as session:
        for status in ("proposed", "rejected", "in_copy", "discarded", "merged"):
            session.add(
                FileChange(
                    run_id=run["id"],
                    agent_id=agent,
                    path=f"{status}.txt",
                    kind="create",
                    after_content="x",
                    after_sha="0",
                    status=status,
                )
            )
        session.commit()
    assert day_of(client, pid)["changed_files"] == ["a.txt", "merged.txt"]


def test_at_most_20_paths_are_said():
    said = day_api._first([f"{i}.txt" for i in range(23)])
    assert len(said) == 21 and said[-1] == "and 3 more"
    assert day_api._first(["a.txt"]) == ["a.txt"]


def test_what_waits_is_counted_as_the_page_counts_it():
    # the same cases as `waitCount`'s in frontend/src/shell/seen.test.tsx
    board = {
        "merges_pending": 2,
        "agents": [{"status": "proposed"}, {"status": "waiting_approval"}, {"status": "running"}],
    }
    # (work to take in waits only once no agent and no answer is at work)
    assert waiting_in(board) == 1
    kept = {"merges_pending": 2, "agents": []}
    assert waiting_in(kept | {"turn": {"status": "running"}}) == 0
    assert waiting_in(kept | {"turn": {"status": "completed"}}) == 2
    # (an agent "proposed" before 0.2.1 waits for nothing: no card asks before one opens)
    assert waiting_in({"merges_pending": 0, "agents": [{"status": "proposed"}]}) == 0
    assert (
        waiting_in(
            {
                "merges_pending": 0,
                "agents": [
                    {"status": "waiting_approval"},
                    {"status": "waiting_approval"},
                    {"status": "proposed"},
                ],
            }
        )
        == 2
    )
    # a plan that waits for a yes is one thing more (K-60b-kalan)
    assert waiting_in({"merges_pending": 1, "agents": [], "turn": {"plan_waits": True}}) == 2
    # an agent that asks two questions at once, and a change, is three things (K-38f2)
    assert (
        waiting_in(
            {
                "merges_pending": 0,
                "agents": [{"status": "waiting_approval", "questions": 2, "changes_to_approve": 1}],
            }
        )
        == 3
    )


def test_the_numbers_said_in_words_by_the_conversations_model(make_client, wait_run, project_dir):
    client, model, pid, cid = began(
        make_client, project_dir, [text("done"), text("One turn. Nothing failed. Quiet day.")]
    )
    turn(client, wait_run, cid)
    del client.headers["Origin"]
    assert words(client, pid, cid).status_code == 403
    client.headers["Origin"] = ORIGIN
    before = len(model.calls)
    said = words(client, pid, cid)
    assert said.status_code == 200, said.text
    assert said.json()["text"] == "One turn. Nothing failed. Quiet day."
    # whose words they are: the model's, named - with no fast model, the Lead's own
    assert said.json()["provider_name"] and said.json()["model_id"] == "fake-model"
    # the numbers went to the model as data, never more than once
    assert len(model.calls) == before + 1
    assert '"turns": 1' in str(model.calls[-1])


def test_the_words_go_to_a_fast_model_when_there_is_one(make_client, project_dir):
    client, _model, pid, cid = began(make_client, project_dir, [text("A quiet day.")])
    local = client.get("/api/providers").json()[0]
    assert (
        client.patch(
            f"/api/providers/{local['id']}", json={"models": [{"name": "quick", "tier": "fast"}]}
        ).status_code
        == 200
    )
    said = words(client, pid, cid)
    assert said.status_code == 200, said.text
    assert said.json()["model_id"] == "quick"


def test_a_model_that_may_not_run_is_said_to_the_user(make_client, project_dir):
    client, model, pid, cid = began(make_client, project_dir, [text("never")])
    local = client.get("/api/providers").json()[0]
    assert (
        client.patch(
            f"/api/providers/{local['id']}",
            json={"models": [{"name": "other"}], "only_listed": True},
        ).status_code
        == 200
    )
    said = words(client, pid, cid)
    assert said.status_code == 409
    assert "Models page" in said.json()["detail"]
    assert "Only the user can change that" not in said.json()["detail"]
    assert model.calls == []


def test_a_failure_never_repeats_the_key(make_client, project_dir):
    key = "sk-day-test-0000"
    client, _model, pid, cid = began(
        make_client, project_dir, [ModelUnavailable(f"401: the key {key} is not valid")]
    )
    local = client.get("/api/providers").json()[0]
    assert client.patch(f"/api/providers/{local['id']}", json={"api_key": key}).status_code == 200
    said = words(client, pid, cid)
    assert said.status_code == 502
    assert key not in said.text and "[key]" in said.json()["detail"]


def test_over_the_budget_the_words_wait_for_the_users_word(make_client, wait_run, project_dir):
    client, model, pid, cid = began(
        make_client, project_dir, [text("a", 1_000_000, 500_000), text("A costly day.")]
    )
    turn(client, wait_run, cid)
    client.put(
        "/api/prices", json={"model_id": "fake-model", "input": 3, "output": 15, "currency": "USD"}
    )
    assert client.patch(f"/api/projects/{pid}", json={"monthly_budget": 10}).status_code == 200
    before = len(model.calls)
    refused = words(client, pid, cid)
    assert refused.status_code == 409
    assert refused.json()["detail"].startswith("KOLONİ is over this month's budget")
    assert len(model.calls) == before  # nothing was asked
    going = client.post(
        f"/api/projects/{pid}/day/words",
        json={"since": MIDNIGHT.isoformat(), "conversation_id": cid, "over_budget": True},
    )
    assert going.status_code == 200, going.text
    assert going.json()["text"] == "A costly day."


def test_a_model_that_does_not_answer_says_whose_and_what_to_do(
    make_client, wait_run, project_dir, monkeypatch
):
    from app.llm.model_client import ModelUnavailable

    client, _model, pid, cid = began(make_client, project_dir, [text("done")])
    turn(client, wait_run, cid)

    async def down(*_args, **_kwargs):
        raise ModelUnavailable("model server unreachable: All connection attempts failed")

    monkeypatch.setattr("app.llm.providers.ask_once", down)
    said = words(client, pid, cid)
    assert said.status_code == 502
    told = said.json()["detail"]
    assert "isn't answering" in told and "fast tier on the Models page" in told


def test_a_summary_time_stored_before_0_1_14_loads_and_sends_nothing(
    make_client, wait_run, project_dir, monkeypatch
):
    """A project of the old shape: the day its summary last went, as the clock wrote it (the
    settings' time it was sent at is gone since 0235)."""
    client, _model, pid, cid = began(make_client, project_dir, [text("hi", 3, 1)])
    with client.app.state.session_factory() as session:
        own = app_settings(session)
        own.notify_desktop = True
        session.get_one(Project, pid).day_note_sent = date(2026, 6, 1)
        session.commit()
    turn(client, wait_run, cid)
    sent: list[str] = []

    async def post(title, message):
        sent.append(title)

    monkeypatch.setattr(web, "show", post)
    shown = client.get("/api/settings")
    assert shown.status_code == 200 and "day_note_at" not in shown.json()
    assert day_of(client, pid)["turns"] == 1  # (Today counts it as before)
    assert sent == []
    refused = client.patch("/api/settings", json={"day_note_at": "18:00"})
    assert refused.status_code == 422  # (a name it no longer has)
