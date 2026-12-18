"""The Orchestrator's reason for a card it answered for the user is kept masked (`raw.hidden`) - as
the judge's sentence is - so that Decided for you and the decision log never show a secret it wrote.
(Its word on a Scout's proposal at Full auto went in 0.2.0.)"""

from app.llm import raw
from tests.test_agent_writes import wait_status
from tests.test_chat_flow import text
from tests.test_lead_decides import CODER, ask, fire, held, lead_timers, says, until_answered
from tests.test_spawn import begin
from tests.test_team import team  # noqa: F401  (a fixture)

KEY = "lead-why-secret-0123456789"


def known(monkeypatch):
    monkeypatch.setattr(raw, "_known", lambda fresh=False: raw.spellings([KEY]))


def test_the_reason_for_a_card_the_orchestrator_answered_is_kept_masked(
    make_client, wait_run, project_dir, monkeypatch
):
    known(monkeypatch)
    why = f"The key {KEY} sorts by date."
    client, _model = make_client(
        [CODER, ask(), says("By date", why=why), text("Sorted by date."), text("done")]
    )
    clock = held(client)
    # (0.2.1: a sub-agent's question is the Orchestrator's at once - its timer held till fired)
    cid, run_id = begin(client, project_dir, mode="full_auto")
    wait_status(client, cid, "waiting_approval")
    (timer,) = lead_timers(clock, 0.0)
    fire(client, timer)
    question = until_answered(client, cid)  # (QuestionOut, as the chat reads it)
    assert (question["answer"], question["lead_why"]) == ("by date", "The key *** sorts by date.")
    wait_run(client, cid, run_id)
