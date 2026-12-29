"""3 of the Full access fix round, live: in a Full access chat an answer an agent's report wakes is
no answer the user started - it works at Full auto, its push put to the push question as in any
woken answer (`full_access.users_own`)."""

import pytest

from app.agent.risk_judge_mixin import PUSH_NO
from app.judge.push_ask import NO_SENTENCE as PUSH_NO_SENTENCE
from tests.judged_helpers import measured  # noqa: F401  (a fixture)
from tests.test_push_judge import BRANCH, pushed  # noqa: F401  (a fixture)
from tests.test_push_leave import day, origin_has
from tests.test_take_in_scenarios import needs_git
from tests.test_wake_scenarios import (  # noqa: F401  (autouse)
    settled,
    woken_one,
    woken_runs,
)
from tests.test_woken_push import commands_of, over, told, woken_chat

pytestmark = [needs_git, pytest.mark.judge, pytest.mark.no_po]


def test_a_woken_answer_in_a_full_access_chat_is_asked_the_push_question(measured, pushed):  # noqa: F811
    client, model, _judged, cid, _run_id, (gate,) = woken_chat(
        measured, pushed, "Add a CSV export.", [day("no")], mode="full_access"
    )
    gate.release()
    (result,) = told(model)
    assert result == PUSH_NO.format(why=PUSH_NO_SENTENCE), result
    woken = over(client, cid)
    assert woken.status == "completed" and not origin_has(pushed)
    (row,) = commands_of(client, woken.id)
    assert (row.status, row.command) == ("refused", f"git push -u origin {BRANCH}"), row.status
