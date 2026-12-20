"""A CLI Orchestrator gets KOLONİ's tools over the bridge (MCP), built from the same schemas an API
model is offered (`NativeMixin._native_work` → `_offered`): spawn_agent says what the user's wish asks
in a turn whose message asked for candidates (`chat_candidates.told`), and in no other - as
`background` is added per agent. No `ways`: each candidate is a spawn_agent call of its own."""

from dataclasses import replace
from types import SimpleNamespace

from app.agent.native_mixin import COLLABORATION_TOOLS
from tests.conftest import Gate
from tests.kept_helpers import OWN
from tests.test_chat_candidates import chat, needs_git
from tests.test_chat_flow import text

# A CLI working with tools of its own, as the bridge sees it (no process is started here).
CLI = SimpleNamespace(native=True, collaborates=True, asks=True, reads=False)


def bridged(runner, ctx):
    """What the bridge would hand this Orchestrator's CLI: its spawn_agent's properties."""
    tools = [tool for tool in ctx.tools if tool in COLLABORATION_TOOLS]
    schemas = runner._offered(replace(ctx, model=CLI), tools, always=True)
    (spawn,) = [s["function"] for s in schemas if s["function"]["name"] == "spawn_agent"]
    return spawn["parameters"]["properties"], spawn["description"]


def sent(client, cid, content="fix the login form", wish=None):
    """The user's message, with its wish where given; its turn's id."""
    body = {"content": content, **({"candidates": wish} if wish else {})}
    posted = client.post(f"/api/conversations/{cid}/messages", json=body, headers=OWN)
    assert posted.status_code == 201, posted.text
    return posted.json()["run"]["id"]


def held_lead(client, cid, run_id):
    runner = client.app.state.runner
    return next(c for c in runner._ctxs.values() if c.run_id == run_id and not c.depth)


@needs_git
def test_the_bridge_carries_the_wish_in_a_wish_turn_and_not_otherwise(
    make_client, wait_run, project_dir
):
    plain_gate, wish_gate = Gate(), Gate()
    client, _model = make_client(
        {"Lead": [plain_gate.step(text("plain")), wish_gate.step(text("wish")), *[text("x")] * 4]}
    )
    runner = client.app.state.runner
    cid = chat(client, project_dir)
    plain = sent(client, cid, "/candidates 2 in words only")
    plain_gate.wait_partial()
    properties, description = bridged(runner, held_lead(client, cid, plain))
    assert "ways" not in properties and "the user asked for" not in description
    plain_gate.release()
    wait_run(client, cid, plain)
    wish = sent(client, cid, wish={"kind": "candidates", "most": 2})
    wish_gate.wait_partial()
    lead = held_lead(client, cid, wish)
    properties, description = bridged(runner, lead)
    assert "ways" not in properties
    assert "the user asked for /candidates in this message" in description, description
    # Never to one under it, nor in an answer.
    assert "the user asked for" not in bridged(runner, replace(lead, depth=1))[1]
    assert "the user asked for" not in bridged(runner, replace(lead, answering=True))[1]
    wish_gate.release()
    wait_run(client, cid, wish)
