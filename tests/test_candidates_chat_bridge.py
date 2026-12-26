"""A CLI Orchestrator gets KOLONİ's tools over the bridge (MCP), built from the same schemas an API
model is offered (`NativeMixin._native_work` → `_offered`): spawn_agent is the same in a turn whose
message asked for candidates - what the wish asks is said in the answer (`_wish_told`), to its
Orchestrator alone. No `ways`: each candidate is a spawn_agent call of its own."""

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
def test_the_wish_is_told_to_its_orchestrator_alone_and_leaves_the_bridge_as_it_is(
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
    before = bridged(runner, held_lead(client, cid, plain))
    assert runner._wish_told(held_lead(client, cid, plain), {"spawn_agent"}) == ""
    plain_gate.release()
    wait_run(client, cid, plain)
    wish = sent(client, cid, wish={"kind": "candidates", "most": 2})
    wish_gate.wait_partial()
    lead = held_lead(client, cid, wish)
    assert bridged(runner, lead) == before and "ways" not in before[0]
    told = runner._wish_told(lead, {"spawn_agent"})
    assert "the user asked for /candidates in this message" in told, told
    # Never to one under it, nor in an answer, nor where it has no spawn_agent.
    assert runner._wish_told(replace(lead, depth=1), {"spawn_agent"}) == ""
    assert runner._wish_told(replace(lead, answering=True), {"spawn_agent"}) == ""
    assert runner._wish_told(lead, set()) == ""
    wish_gate.release()
    wait_run(client, cid, wish)
