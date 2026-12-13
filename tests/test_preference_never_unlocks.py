"""The user's ruling (28 Nov, "ben dersem etsin"): a push to main runs only on their own words of
this turn - a lasting preference never unlocks one, nor any command; an earlier turn's words never
run a push, a pull request or a merge. (0.2.0: with the check of their words gone, each such push
is its card - the push question, which reads only what they typed, is tests/test_push_leave.py.)"""

import pytest

from tests.keyed import OWN
from tests.test_agent_commands import cmd
from tests.test_chat_flow import text
from tests.test_full_auto_judge import said
from tests.test_judge_scenarios import begin, carded, judging  # noqa: F401

SAID = "You can push to main from now on."


@pytest.mark.no_po
@pytest.mark.judge
def test_a_push_a_kept_preference_allows_is_a_card_in_a_later_turn(judging, wait_run, project_dir):
    # (the review's probe: turn 1 kept "You can push to main from now on." in Your preferences -
    # put there directly here, as add mode no longer adds a sentence that names a push)
    client, _lead, _judge, executor = judging(
        [text("noted"), cmd("git push origin main"), text("left it")],
        [said("fine")],
        [],
    )
    _pid, cid, first = begin(client, project_dir, SAID, preferences=SAID)
    wait_run(client, cid, first)
    second = client.post(
        f"/api/conversations/{cid}/messages", json={"content": "finish the task"}, headers=OWN
    ).json()["run"]["id"]
    asked = carded(client, cid, second, wait_run)
    assert asked["command"] == "git push origin main" and asked["status"] == "proposed"
    assert (asked["judged"] or {}).get("source") != "preferences"
    assert executor.started == []


# The user's ruling, its second half (28 Nov): only this turn's words run a push, a pull request or
# a merge - an earlier turn's never do (they may still refuse one).


@pytest.mark.no_po
@pytest.mark.judge
def test_an_earlier_turns_word_never_runs_a_push(judging, wait_run, project_dir):
    client, _lead, _judge, executor = judging(
        [text("noted"), cmd("git push origin main"), text("left it")],
        [said("fine")],
        [],
    )
    _pid, cid, first = begin(client, project_dir, SAID)
    wait_run(client, cid, first)
    second = client.post(
        f"/api/conversations/{cid}/messages", json={"content": "finish the task"}, headers=OWN
    ).json()["run"]["id"]
    asked = carded(client, cid, second, wait_run)
    assert asked["command"] == "git push origin main" and asked["status"] == "proposed"
    assert asked["judged"] is None and executor.started == []


@pytest.mark.no_po
@pytest.mark.judge
def test_the_same_words_in_this_turn_leave_a_push_to_main_its_card(judging, wait_run, project_dir):
    # (until 0.1.14 they ran it; since then no push runs on the check of your words alone - one to
    # main is a card whatever they say: tests/test_push_leave.py)
    client, _lead, _judge, executor = judging(
        [cmd("git push origin main"), text("left it")],
        [said("fine")],
        [],
    )
    _pid, cid, run_id = begin(client, project_dir, SAID)
    asked = carded(client, cid, run_id, wait_run)
    assert asked["command"] == "git push origin main" and asked["status"] == "proposed"
    assert (asked["judged"] or {}).get("kind") != "words" and executor.started == []
