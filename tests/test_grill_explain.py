"""/grill and /explain (0.2.3), and /onboarding where there is a project (0.2.5): two ways to talk, told the Orchestrator of every answer of its own,
whatever runs it, with Spec and plan on too; the message goes as it was typed. And how it talks with
the user (`TALK_PROMPT`), told once, in every one of its answers, never to a sub-agent."""

import json

import pytest

from app.told.orchestrator import ONBOARDING_PROMPT, TALK_PROMPT, TALKS_PROMPT
from app.told.sub_agents import DONE_PROMPT
from tests.test_chat_flow import text
from tests.test_plain_chat_scenarios import plain, say
from tests.test_session_resume import (
    chat,  # noqa: F401  (a fixture)
    native,  # noqa: F401  (a fixture)
    users_home,  # noqa: F401  (a fixture)
)
from tests.test_spawn import begin, spawn
from tests.test_spec_and_plan import SAID, WAYS


@pytest.mark.parametrize("plan_first", ["off", "spec", "plan"])
def test_the_orchestrator_is_told_and_no_other(make_client, wait_run, project_dir, plan_first):
    lead = [text("1. Look.")] if plan_first == "plan" else [spawn("Coder", "look"), text("Done.")]
    client, model = make_client({"Lead": lead, "Coder": [text("Looked.")]})
    cid, run_id = begin(client, project_dir, plan_first=plan_first)
    wait_run(client, cid, run_id)
    told = [sent[0]["content"] for sent in model.calls_of["Lead"]]
    assert all(one.count(TALK_PROMPT) == 1 for one in told)
    # (a plan answer has its own job)
    assert told and all(one.count(TALKS_PROMPT) == (plan_first != "plan") for one in told)
    assert all(one.count(ONBOARDING_PROMPT) == one.count(TALKS_PROMPT) for one in told)
    assert all((SAID in one) == (plan_first == "spec") for one in told)
    coder = [sent[0]["content"] for sent in model.calls_of.get("Coder", [])]
    assert not any(TALKS_PROMPT in one or TALK_PROMPT in one for one in coder)
    # How a job is closed is said once to each: plainly to the user, in full to who opened it.
    assert all(DONE_PROMPT in one for one in coder) and not any(DONE_PROMPT in one for one in told)


def test_in_a_chat_with_no_folder_too(make_client, wait_run):
    client, model = make_client([text("1. What for?")])
    cid = plain(client)
    wait_run(client, cid, say(client, cid, "/grill a trip to Rome"))
    assert model.calls[0][0]["content"].count(TALKS_PROMPT) == 1
    assert ONBOARDING_PROMPT not in model.calls[0][0]["content"]
    assert model.calls[0][-1]["content"].endswith("/grill a trip to Rome")


@WAYS
def test_every_cli_is_told_and_gets_the_command_as_typed(chat, kind, native):  # noqa: F811
    told = json.dumps(TALKS_PROMPT)[1:-1]
    assert chat.stand.record()["stdin"].count(told) == 1
    chat("/grill a dark mode")
    sent = chat.stand.record()["stdin"]
    assert sent.count(told) == 1 and "/grill a dark mode" in sent
