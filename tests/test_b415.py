"""B-415 (live, run 7: three teams in manual mode, every agent a Codex session): KOLONİ stopped the
Web app lead's session as Codex began a tool of its own (collabAgentToolCall), with the Coder it had
opened still at work. The Lead heard back from it while an agent still worked in the copy, so Ready
for you was never asked and nothing reached the project.

Teams went in 0.2.1; the same holds for any sub-agent that opens one of its own (depth 2): one whose
session ends with its agent still at work leaves that agent's work to come in, and the Lead asks
Ready for you before its answer ends the turn."""

import asyncio
import contextlib
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.config import load_settings
from app.db.models import Merge
from app.llm.model_client import OwnStop
from app.main import create_app
from app.teams.roles import READ, WRITE
from tests.conftest import Gate
from tests.fakes import ScriptedModel
from tests.kept_helpers import OWN
from tests.keyed import TestClient
from tests.test_chat_flow import text
from tests.test_claim_scenarios import write
from tests.test_parallel import until
from tests.test_spawn import begin, call, spawn, step
from tests.test_take_in_scenarios import git, needs_git, ready

# As `CodexSessionClient._unwanted` says it.
STOPPED = "Codex began a tool of its own (collabAgentToolCall); the session was stopped"
# A role of the user's that opens a Coder of its own, on a CLI session.
BUILDER = "Builder"
BOTH = step(
    call("spawn_agent", {"role": BUILDER, "task": "the page"}, "l1"),
    call("spawn_agent", {"role": "Docs writer", "task": "the words"}, "l2"),
)


def builder_on(client, session_id):
    """The Builder: it reads, writes and opens a sub-agent, on the CLI session `session_id`."""
    made = client.post(
        "/api/roles",
        json={"name": BUILDER, "tools": [*READ, *WRITE, "spawn_agent"]},
        headers=OWN,
    )
    assert made.status_code == 201, made.text
    on = client.patch(
        f"/api/roles/{made.json()['id']}", json={"provider_id": session_id}, headers=OWN
    )
    assert on.status_code == 200, on.text


class StoppedLead(ScriptedModel):
    """The Web app lead as a CLI session: it opens a Coder (answered as it starts, its report to
    come later), and KOLONİ stops the session before the Coder is back. Opened again, it thinks
    until `thinks` is released, and ends."""

    session = True

    def __init__(self, thinks: Gate | None = None):
        super().__init__([])
        self.thinks, self.runs = thinks, 0

    async def run_session(
        self,
        model_id,
        messages,
        tools,
        call_tool,
        on_text,
        on_message=None,
        effort=None,
        on_live=None,
    ):
        self.runs += 1
        if self.runs == 1:
            await on_text("Opening the Coder.")
            await call_tool("spawn_agent", '{"role": "Coder", "task": "build a.py"}')
            raise OwnStop(STOPPED)
        while self.thinks is not None and not self.thinks.released:
            await asyncio.sleep(0.01)
        await on_text("Looked at what the Coder did.")
        return SimpleNamespace(input_tokens=5, output_tokens=1, model=None)


@contextlib.contextmanager
def builder_and_docs(settings_env, project_dir, lead_steps):
    """The Builder (a StoppedLead) and a Docs writer, both opened by the Lead: (client, cid,
    run_id, the Coder's gate)."""
    built = Gate()
    default = ScriptedModel(
        {
            "Lead": lead_steps,
            "Coder": [built.step(step(write("a.py", "a\n"))), text("built")],
            "Docs writer": [step(write("b.md", "b\n", id="w2")), text("written")],
        }
    )
    app = create_app(load_settings(settings_env), model=default, clients={"Session": StoppedLead()})
    try:
        with TestClient(app, base_url="http://127.0.0.1:8790") as client:
            client.headers["Origin"] = OWN["Origin"]
            session = client.post(
                "/api/providers", json={"name": "Session", "kind": "claude_cli", "mode": "session"}
            )
            assert session.status_code == 201, session.text
            builder_on(client, session.json()["id"])
            cid, run_id = begin(client, project_dir, mode="full_auto")
            built.wait_partial()
            yield client, cid, run_id, built
    finally:
        built.release()


def stopped_lead(client, cid):
    snap = until(
        client,
        cid,
        lambda s: any(
            t["name"] == "spawn_agent" and t["status"] == "failed" for t in s["tool_calls"]
        ),
    )
    (lead,) = [
        t for t in snap["tool_calls"] if t["name"] == "spawn_agent" and t["status"] == "failed"
    ]
    assert STOPPED in lead["result"]
    return snap


@pytest.mark.usefixtures("kept_roles")
def test_a_sub_agent_stopped_while_its_coder_works_leaves_the_coders_work_to_come_in(
    settings_env, wait_run, project_dir
):
    lead_steps = [BOTH, text("done"), text("read the Coder's report"), text("taken in")]
    with builder_and_docs(settings_env, project_dir, lead_steps) as (client, cid, run_id, built):
        stopped_lead(client, cid)
        built.release()
        snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    coder = next(a for a in snap["agents"] if a["role_name"] == "Coder")
    assert (coder["depth"], coder["status"]) == (2, "completed")
    assert (project_dir / "a.py").read_bytes() == b"a\n" and (project_dir / "b.md").exists()


class StoppedAtWork(StoppedLead):
    """As StoppedLead, but stopped once the Coder's first file is in the lead's worktree."""

    def __init__(self, project_dir):
        super().__init__()
        self.project_dir = project_dir

    async def run_session(self, model_id, messages, tools, call_tool, on_text, *a, **k):
        self.runs += 1
        if self.runs > 1:
            return await super().run_session(model_id, messages, tools, call_tool, on_text)
        await on_text("Opening the Coder.")
        await call_tool("spawn_agent", '{"role": "Coder", "task": "build a.py"}')
        await asyncio.wait_for(self._first_file(), 60)
        raise OwnStop(STOPPED)

    async def _first_file(self):
        while not list((self.project_dir / ".koloni").rglob("a.py")):
            await asyncio.sleep(0.01)


@contextlib.contextmanager
def lead_stopped_on_its_branch(settings_env, project_dir, monkeypatch):
    """take_in on - the Builder's place is its git branch: its session stopped with its Coder at
    `built` after its first file. (client, cid, run_id, built)."""
    ready(project_dir)
    built = Gate()
    default = ScriptedModel(
        {
            "Lead": [
                spawn(BUILDER, "the page", "l1"),
                *(text(said) for said in ("done", "read", "end")),
            ],
            "Coder": [
                step(write("a.py", "a\n")),
                built.step(step(call("read_file", {"path": "a.py"}, "rd"))),
                step(write("c.py", "c\n", id="w3")),
                text("built"),
            ],
        }
    )
    app = create_app(
        load_settings(settings_env), model=default, clients={"Session": StoppedAtWork(project_dir)}
    )
    try:
        with TestClient(app, base_url="http://127.0.0.1:8790") as client:
            client.headers["Origin"] = OWN["Origin"]
            session = client.post(
                "/api/providers", json={"name": "Session", "kind": "claude_cli", "mode": "session"}
            )
            builder_on(client, session.json()["id"])
            cid, run_id = begin(client, project_dir, mode="full_auto")
            built.wait_partial()
            stopped_lead(client, cid)
            yield client, cid, run_id, built
    finally:
        built.release()


def cards_of(client, run_id):
    with client.app.state.session_factory() as s:
        return [m for m in s.query(Merge).filter(Merge.run_id == run_id)]


@needs_git
def test_a_sub_agent_stopped_on_its_branch_leaves_its_worktree_to_its_coder(
    settings_env, wait_run, project_dir, monkeypatch
):
    # Its end does not card the worktree under its Coder: the Coder reads and writes on, and its
    # end puts the branch on ONE card.
    with lead_stopped_on_its_branch(settings_env, project_dir, monkeypatch) as (c, cid, run_id, b):
        b.release()
        snap = wait_run(c, cid, run_id, timeout=60)
        (card,) = cards_of(c, run_id)
    (read,) = [t for t in snap["tool_calls"] if t["name"] == "read_file"]
    assert read["status"] == "succeeded", read["result"]
    branch = (card.branch or {}).get("name")
    assert branch, card.branch
    assert {"a.py", "c.py"} <= set(git(project_dir, "ls-tree", "-r", "--name-only", branch).split())


@needs_git
def test_a_stop_while_the_coder_works_on_keeps_the_sub_agents_worktree(
    settings_env, project_dir, monkeypatch
):
    # The user's Stop then, the Coder never back: the work stays on a card (it was all lost).
    with lead_stopped_on_its_branch(settings_env, project_dir, monkeypatch) as (c, cid, run_id, b):
        assert c.post(f"/api/runs/{run_id}/cancel").status_code == 202
        until(c, cid, lambda s: s["runs"][-1]["status"] == "cancelled")
        (card,) = cards_of(c, run_id)
    assert card.status == "interrupted" and card.kept_in, card.status
    assert [f["path"] for f in card.files] == ["a.py"]
    assert (Path(card.kept_in) / "a.py").read_bytes() == b"a\n"
