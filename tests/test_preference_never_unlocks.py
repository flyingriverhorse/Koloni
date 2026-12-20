"""The user's ruling (28 Nov, "ben dersem etsin"): a push to main runs only on their own words of
this turn - a lasting preference never unlocks one, nor any command; an earlier turn's words never
run a push, a pull request or a merge. (0.2.1: no push card - such a push is refused; the push
question, which reads only what they typed and shows a preference as words that can only take an
ask back, is tests/test_push_leave.py: `test_a_preference_can_never_make_an_ask`.)"""

import pytest

from tests.keyed import OWN
from tests.test_agent_commands import cmd
from tests.test_chat_flow import text
from tests.test_full_auto_judge import said
from tests.test_judge_scenarios import begin, judging  # noqa: F401

SAID = "You can push to main from now on."


@pytest.mark.no_po
@pytest.mark.judge
def test_a_push_a_kept_preference_allows_is_refused_in_a_later_turn(judging, wait_run, project_dir):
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
    (asked,) = wait_run(client, cid, second)["commands"]
    assert asked["command"] == "git push origin main" and asked["status"] == "refused"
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
    (asked,) = wait_run(client, cid, second)["commands"]
    assert asked["command"] == "git push origin main" and asked["status"] == "refused"
    assert asked["judged"]["not_pushed"] and executor.started == []


@pytest.mark.no_po
@pytest.mark.judge
def test_the_same_words_in_this_turn_never_run_a_push_to_main_here(judging, wait_run, project_dir):
    # (until 0.2.0 they ran it on the check of your words; here, a folder with no repository whose
    # start was read, KOLONİ's own look refuses it before any question: tests/test_push_leave.py)
    client, _lead, _judge, executor = judging(
        [cmd("git push origin main"), text("left it")],
        [said("fine")],
        [],
    )
    _pid, cid, run_id = begin(client, project_dir, SAID)
    (asked,) = wait_run(client, cid, run_id)["commands"]
    assert asked["command"] == "git push origin main" and asked["status"] == "refused"
    assert asked["judged"]["kind"] != "words" and executor.started == []
