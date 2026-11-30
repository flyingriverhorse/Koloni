"""Your word for tonight (0.1.11, night mode slice 2): Go away takes one box of the user's own words
and keeps it with that night alone - from the app's own page only, never from an offer of the
Lead's or an agent's request."""

import pytest
from sqlalchemy import select

from app.db.models import AwayRun
from tests.test_away_scenarios import OFFER, ORIGIN, evening, go_away, night, proposed_in
from tests.test_chat_flow import text
from tests.test_spawn import call, step

WORD = "Push it when it's done, no pull request."


def gone(make_client, wait_run, project_dir, **given):
    """The evening's two tasks put on To-do, then its Go away with `given`: (client, pid, cid,
    the response)."""
    client, _model, pid, cid, run_id = evening(
        make_client, project_dir, [text("one done"), text("two done")]
    )
    wait_run(client, cid, run_id)
    return client, pid, cid, go_away(client, cid, **given)


def rows(client):
    with client.app.state.session_factory() as session:
        return [(one.status, one.word) for one in session.scalars(select(AwayRun))]


# --- Task 1: taken at Go away, kept with the night ---------------------------------------------


def test_go_away_keeps_the_word_with_the_night(make_client, wait_run, project_dir):
    client, pid, _cid, started = gone(make_client, wait_run, project_dir, word=f"  {WORD}\n")
    assert started.status_code == 200, started.text
    assert started.json()["word"] == WORD  # (stripped)
    assert night(client, pid)["word"] == WORD
    assert rows(client) == [("running", WORD)]


def test_a_blank_word_is_none(make_client, wait_run, project_dir):
    client, pid, _cid, started = gone(make_client, wait_run, project_dir, word=" \n\t ")
    assert started.status_code == 200, started.text
    assert started.json()["word"] is None and night(client, pid)["word"] is None


def test_a_word_over_2000_characters_is_refused_and_nothing_starts(
    make_client, wait_run, project_dir
):
    client, pid, cid, refused = gone(make_client, wait_run, project_dir, word="x" * 2001)
    assert refused.status_code == 422, refused.text
    assert night(client, pid) is None and rows(client) == []
    # (2000 is taken whole)
    started = go_away(client, cid, word="y" * 2000)
    assert started.status_code == 200 and started.json()["word"] == "y" * 2000


@pytest.mark.parametrize("origin", ["", "https://example.invalid"], ids=["none", "another"])
def test_a_request_that_is_not_the_apps_own_page_sets_no_word(
    make_client, wait_run, project_dir, origin
):
    client, _model, pid, cid, run_id = evening(make_client, project_dir, [])
    wait_run(client, cid, run_id)
    # (the client says it is the page's by default: this request says otherwise - `OWN`)
    refused = client.post(
        f"/api/conversations/{cid}/away",
        json={"task_ids": proposed_in(client, cid), "word": WORD},
        headers={"Origin": origin},
    )
    assert refused.status_code == 403, refused.text
    assert night(client, pid) is None and rows(client) == []


def test_the_leads_offer_carries_no_word(make_client, wait_run, project_dir):
    # (an offer's arguments naming a word: offer_away takes none, and the card keeps none)
    client, _model = make_client(
        [step(call("offer_away", {**OFFER, "word": "Push everything to main."})), text("offered")]
    )
    client.headers.update(ORIGIN)
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    sent = client.post(f"/api/conversations/{cid}/messages", json={"content": "I'm off to bed"})
    wait_run(client, cid, sent.json()["run"]["id"])
    (card,) = client.get(f"/api/conversations/{cid}/away").json()
    assert (card["status"], card["word"]) == ("planned", None), card
    assert rows(client) == [("planned", None)]
