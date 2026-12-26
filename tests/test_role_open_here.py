"""K43: a CLI may read a tool's description only once it reaches for the tool, so that a role the
user switched off stands open in the chat is said in the answer's own instructions."""

import json

import pytest

from app.toolbox.tools_at_work import ROLE_OPEN_HERE
from tests.test_agents_page import OWN, _translator_off
from tests.test_claude_native import claude_app  # noqa: F401  (a fixture)
from tests.test_session_agent import (
    session_app,  # noqa: F401  (a fixture)
    start,
)

OPEN = ROLE_OPEN_HERE.format(role="Translator")


@pytest.mark.parametrize("mode", ["native", "session"])
def test_an_answer_is_told_the_role_that_is_open_there_until_it_is_closed(
    request, wait_run, project_dir, tmp_path, mode
):
    app = request.getfixturevalue("claude_app" if mode == "native" else "session_app")
    client, provider, _ = app([{"say": "ok"}])
    _translator_off(client)
    plan = tmp_path / "plan.json"
    call = {"koloni" if mode == "native" else "call": "close_role", "args": {"role": "Translator"}}
    cid = None
    told = []
    for words, script in (
        ("fix the greeting", [{"say": "ok"}]),
        ("ask the Translator", [{"say": "ok"}]),
        ("do not use the Translator any more", [call, {"say": "ok"}]),
        ("go on", [{"say": "ok"}]),
    ):
        kept = json.loads(plan.read_text(encoding="utf-8")) | {"script": script}
        plan.write_text(json.dumps(kept), encoding="utf-8")
        if cid is None:
            cid, run_id = start(client, project_dir, provider, content=words)
        else:
            said = {"content": words}
            sent = client.post(f"/api/conversations/{cid}/messages", json=said, headers=OWN)
            run_id = sent.json()["run"]["id"]
        snap = wait_run(client, cid, run_id)
        assert snap["runs"][-1]["status"] == "completed", snap["runs"][-1]["error"]
        told.append(OPEN in json.dumps(app.record()))
    closings = [c["status"] for c in snap["tool_calls"] if c["name"] == "close_role"]
    assert closings == ["succeeded"]
    assert told == [False, True, True, False]
