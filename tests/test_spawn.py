"""Sub-agents: spawn_agent, create_role, the channel, limits and approval."""

import json
import os
import re
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.agent.rooms_mixin import KEEPS
from app.checked.ledger import NO_CHANGE
from app.llm.model_client import ModelUnavailable, StepResult, ToolCallRequest
from app.teams.roles import BUILTIN_ROLES, COMPUTER, effective_tools
from tests.fakes import Script, ScriptedExecutor, ScriptedModel
from tests.test_agent_writes import wait_status
from tests.test_chat_flow import text

pytestmark = pytest.mark.usefixtures("kept_roles")

READ = ["list_dir", "read_file", "search", "view_image"]  # (28e)
NOTEBOOK = ["post_note", "read_notes"]
MEMORY = ["remember", "recall"]
# An opened Reviewer: its role's tools - run_command among them, its tile (k-dokum-21).
REVIEWER = [*READ, "run_command", "ask_user", "message_agent", *NOTEBOOK, *MEMORY]
# What it is offered: show too, after the file tools - every agent's at its own work (slice 39) -
# and ask_secret, command_output and stop_command, which come with run_command.
OFFERED_REVIEWER = [
    *READ,
    "run_command",
    "show",
    "ask_user",
    "ask_secret",
    *REVIEWER[6:],
    "recall_output",
    "command_output",
    "stop_command",
]
# The roles a new database has: six, five more since 28a, nine since 43, one 33b, two 52, five and
# two experts of the user's own (K-takim-duzen, 0103), the Designer (K-belge-ciktilari), three for a
# site (K-site-roller): the built-in roles and 0103's two experts.
BUILT_IN = len(BUILTIN_ROLES) + 2


def call(name, args, id="c1"):
    return ToolCallRequest(id, name, json.dumps(args))


def step(*calls, content="", i=5, o=2):
    return StepResult(content, list(calls), i, o)


def spawn(role, task="do the thing", id="s1"):
    return step(call("spawn_agent", {"role": role, "task": task}, id))


def opens(lead):
    """The Orchestrator's steps where a team's lead (`lead`, its agent's name) runs the recipe's
    row (T1, `k-tarif-lider`; one team in the chat too): it opens the lead, then answers - a
    scenario of the Orchestrator running the row moves by `"Lead": opens(lead), lead: <its steps>`."""
    return [spawn(lead, "the user's message", "l1"), text("its lead reports")]


def under(lead, script):
    """`script` (steps by agent name) moved so: its "Lead" steps are the lead's (`opens`)."""
    return {**script, "Lead": opens(lead), lead: script["Lead"]}


def led_by(make_client, *leads):
    """`make_client` whose scripts (steps by agent name) are moved `under` the first of `leads` -
    a module's recipes run by a team's lead (T1, T2) - but where a script names one of them
    itself."""

    def made(script, *args, **more):
        if isinstance(script, dict) and "Lead" in script and not set(leads) & set(script):
            script = under(leads[0], script)
        return make_client(script, *args, **more)

    return made


def led(lead, *steps):
    """A scripted chat of one recipe row run by its lead (`under`): the lead opens `steps` (each a
    spawn step) in order, then reports."""
    return under(lead, {"Lead": [*steps, text("at its end")]})


def depths(snap):
    """Each agent by its name: (its depth, the name of its opener)."""
    names = {a["id"]: a["name"] for a in snap["agents"]}
    return {a["name"]: (a["depth"], names.get(a["parent_agent_id"])) for a in snap["agents"]}


def new_role(name, tools, id="r1", **more):
    return step(call("create_role", {"name": name, "tools": tools, **more}, id))


def begin(client, project_dir, mode="full_auto", content="please check my greeting", **settings):
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    # (a level is raised only from the app's own page: this request says it is from there)
    patched = client.patch(
        f"/api/conversations/{cid}",
        json={"permission_mode": mode, **settings},
        headers={"Origin": "http://127.0.0.1:8790"},
    )
    assert patched.status_code == 200, patched.text
    # (The user's own message, from the app's own page: a role it names is opened, slice 81b.)
    posted = client.post(
        f"/api/conversations/{cid}/messages",
        json={"content": content},
        headers={"Origin": "http://127.0.0.1:8790"},
    ).json()
    return cid, posted["run"]["id"]


def reported(result: str) -> str:
    """A spawn_agent result without its record line (K-kanit), asserted in
    `test_child_runs_with_a_clean_context_...`, and what it was only seen to change
    (`ledger.DID_SEEN`: `test_beside_readers`), nor the line on a role that writes and changed
    nothing (L1), asserted in `test_no_change`."""
    seen = r"KOLONİ only saw these [^\n]*"
    said = re.sub(rf"\n\n(What it did\b[^\n]*(\n{seen})?|{seen})", "", result)
    return said.replace(f"\n\n{NO_CHANGE}", "")


def names(tools):
    return [t["function"]["name"] for t in tools]


def chat_role(client, cid, name):
    from app.shapes.schemas import RoleOut
    from app.teams.roles import find_role

    with client.app.state.session_factory() as session:
        role = find_role(session, name, cid)
        assert role is not None and role.chat_id == cid
        return RoleOut.model_validate(role).model_dump(mode="json")


def role_id(client, name):
    return next(r["id"] for r in client.get("/api/roles").json() if r["name"] == name)


def say_window(client, window, provider_id=None, model=None):
    """The user's number for how much a model reads (left out: the first provider's own)."""
    provider = next(
        p for p in client.get("/api/providers").json() if provider_id in (None, p["id"])
    )
    asked = {
        "provider_id": provider["id"],
        "model_id": model or provider["default_model"] or "",
        "context_window": window,
    }
    said = client.put("/api/model-windows", json=asked, headers={"Origin": "http://127.0.0.1:8790"})
    assert said.status_code == 204, said.text


def reads_only(client, name="Reviewer"):
    """The role's tools with Run commands unticked: a role that only reads (the Reviewer was one
    as it came, before 0.2.1 gave it the tile)."""
    tools = next(r["tools"] for r in client.get("/api/roles").json() if r["name"] == name)
    return [tool for tool in tools if tool != "run_command"]


def test_a_step_loads_only_the_tool_calls_of_the_messages_it_sends(
    make_client, wait_run, project_dir, gate, monkeypatch
):
    """Each model step's history loaded every tool call of the chat - its sub-agents' too, which
    a Lead is never sent (`_history_calls`). Now only those of its messages, and what it is sent
    is the same."""
    from sqlalchemy import event, select

    from app.agent import AgentRunner
    from app.checked.proof import PROOF_CALL
    from app.db.models import Run, ToolCall

    client, _model = make_client(
        [
            spawn("Coder", "look around"),
            *[step(call("list_dir", {}, f"l{n}")) for n in range(3)],
            text("Looked."),
            text("The coder looked."),
            gate.step(text("Again.")),
        ]
    )
    cid, run_id = begin(client, project_dir, "full_auto")
    wait_run(client, cid, run_id)
    client.post(
        f"/api/conversations/{cid}/messages",
        json={"content": "again"},
        headers={"Origin": "http://127.0.0.1:8790"},
    )
    gate.wait_partial()  # (the Lead's step of the second turn, held)
    runner = client.app.state.runner
    lead = next(ctx for ctx in runner._ctxs.values() if ctx.depth == 0)

    def every_call(self, session, ids):  # the loader before: the whole chat's
        calls: dict = {}
        for one in session.scalars(
            select(ToolCall)
            .join(Run, Run.id == ToolCall.run_id)
            .where(Run.conversation_id == cid)
            .order_by(ToolCall.seq)
        ):
            if not one.provider_call_id.startswith(PROOF_CALL):
                calls.setdefault(one.message_id, []).append(one)
        return calls

    loaded: list[str] = []

    def history() -> tuple[list[dict], int]:
        loaded.clear()
        return client.portal.call(lambda: runner._history(lead, None, quiet=True)), len(loaded)

    def counted(target, _context):
        loaded.append(target.name)

    event.listen(ToolCall, "load", counted)
    try:
        sent, narrow = history()
        monkeypatch.setattr(AgentRunner, "_history_calls", every_call)
        before, wide = history()
    finally:
        event.remove(ToolCall, "load", counted)
    gate.release()
    assert sent == before and "spawn_agent" in str(sent)
    assert (narrow, wide) == (1, 4)  # (the Lead's spawn_agent; before, the Coder's 3 list_dir too)


# --- the child loop -----------------------------------------------------------


def test_child_runs_with_a_clean_context_and_its_report_returns(make_client, wait_run, project_dir):
    client, model = make_client(
        [
            step(call("read_file", {"path": "hello.py"}), content="Looking."),
            spawn("Reviewer", "Review hello.py for bugs"),
            text("No problems found."),
            text("The reviewer is happy."),
        ]
    )
    cid, run_id = begin(client, project_dir)
    snap = wait_run(client, cid, run_id)

    assert BUILTIN_ROLES["Lead"].instructions in model.calls[0][0]["content"]
    child = model.calls[2]
    assert [m["role"] for m in child] == ["system", "user"]
    assert "You are the Reviewer sub-agent" in child[0]["content"]
    assert BUILTIN_ROLES["Reviewer"].instructions in child[0]["content"]
    assert "Your task comes from the Orchestrator (your opener)" in child[0]["content"]
    assert child[1]["content"] == "Review hello.py for bugs"
    assert "greeting" not in json.dumps(child) and "Looking." not in json.dumps(child)

    back = model.calls[3][-1]
    assert back["role"] == "tool"
    # (K-kanit: what it did, counted by KOLONİ - none of it, beside a report that claims nothing;
    # and no word on how the task reads: its opener judges the task it wrote)
    assert back["content"] == (
        "Reviewer finished.\n\nNo problems found.\n\nWhat it did, from "
        "KOLONİ's record: read 0 files, wrote 0, ran 0 commands, 0 web."
    )

    lead, kid = snap["agents"]
    assert (lead["depth"], kid["depth"], kid["parent_agent_id"]) == (0, 1, lead["id"])
    assert (lead["status"], kid["status"]) == ("completed", "completed")
    assert (kid["role_name"], kid["task"], kid["report"]) == (
        "Reviewer",
        "Review hello.py for bugs",
        "No problems found.",
    )
    assert kid["started_at"] and kid["ended_at"]
    assert [
        (m["kind"], m["from_agent_id"], m["to_agent_id"], m["content"])
        for m in snap["channel_messages"]
    ] == [
        ("task", lead["id"], kid["id"], "Review hello.py for bugs"),
        (
            "report",
            kid["id"],
            lead["id"],
            "No problems found.\n\nWhat it did, from KOLONİ's "
            "record: read 0 files, wrote 0, ran 0 commands, 0 web.",
        ),
    ]
    spawned = next(t for t in snap["tool_calls"] if t["name"] == "spawn_agent")
    assert spawned["status"] == "succeeded" and spawned["agent_id"] == lead["id"]
    # the call that opened the sub-agent is on its record, so the chat can show it there
    assert (lead["tool_call_id"], kid["tool_call_id"]) == (None, spawned["id"])
    assert snap["messages"][-1]["content"] == "The reviewer is happy."


def test_the_name_given_a_job_is_kept_for_the_user(make_client, wait_run, project_dir):
    """K29: optional - nothing is refused for it, a long one is cut."""
    names = ["Add titleCase\nwith a test", " ", 7, "x" * 80, "Men\\u00fc sayfas\\u0131"]
    asked = [
        call("spawn_agent", {"role": "Scout", "task": "look", "job": name}, f"s{n}")
        for n, name in enumerate(names)
    ]
    client, _model = make_client({"Lead": [step(*asked), text("ok")], "Scout": [text("seen")] * 5})
    cid, run_id = begin(client, project_dir)
    snap = wait_run(client, cid, run_id)
    jobs = {agent["job"] for agent in snap["agents"] if agent["depth"]}
    assert jobs == {"Add titleCase with a test", None, "x" * 57 + "...", "Menü sayfası"}


def test_child_tools_are_the_intersection(make_client, wait_run, project_dir):
    client, model = make_client(
        [
            spawn("Reviewer"),
            step(call("write_file", {"path": "x.txt", "content": "x"})),
            text("done"),
            text("ok"),
        ]
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    assert names(model.tool_args[1]) == OFFERED_REVIEWER
    assert snap["agents"][1]["tools"] == REVIEWER
    written = next(t for t in snap["tool_calls"] if t["name"] == "write_file")
    assert written["status"] == "failed"
    assert "write_file is not available to the Reviewer role" in written["result"]
    assert not (project_dir / "x.txt").exists()


def test_a_grandchild_has_its_roles_tools_not_its_openers_nor_the_orchestrators(
    make_client, wait_run, project_dir
):
    # B-333: the Planner cannot write, the Coder it opens can; 0.2.1 (k-rol-2): the Lead's lack of
    # a tile is its own, not a cap on the agents under it.
    client, model = make_client(
        [spawn("Planner"), spawn("Coder", id="s2"), text("coded"), text("planned"), text("led")]
    )
    lead_tools = next(r for r in client.get("/api/roles").json() if r["name"] == "Lead")["tools"]
    client.patch(
        f"/api/roles/{role_id(client, 'Lead')}",
        json={"tools": [t for t in lead_tools if t != "run_command"]},
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    lead, planner, coder = snap["agents"]
    assert planner["tools"] == [
        *READ,
        "spawn_agent",
        "create_role",
        "ask_user",
        "message_agent",
        "discuss",
        *NOTEBOOK,
        *MEMORY,
    ]
    here = [tool for tool in BUILTIN_ROLES["Coder"].tools if tool not in COMPUTER]
    assert coder["tools"] == effective_tools(here, None)  # (no computer in the tests)
    assert {"write_file", "run_command"} <= set(coder["tools"])
    assert (coder["depth"], coder["parent_agent_id"]) == (2, planner["id"])
    assert "Your task comes from the Planner" in model.calls[2][0]["content"]
    assert [a["status"] for a in snap["agents"]] == ["completed"] * 3


def test_editing_a_role_does_not_change_an_agent_already_opened(
    make_client, wait_run, project_dir, gate
):
    client, model = make_client([spawn("Reviewer"), gate.step(text("r")), text("l")])
    cid, run_id = begin(client, project_dir)
    gate.wait_partial()  # (the Reviewer is open, at its first step)
    edited = client.patch(
        f"/api/roles/{role_id(client, 'Reviewer')}", json={"tools": [*READ, "ask_user"]}
    )
    assert edited.status_code == 200, edited.text
    gate.release()
    snap = wait_run(client, cid, run_id)
    assert snap["agents"][1]["tools"] == REVIEWER
    assert names(model.tool_args[1]) == OFFERED_REVIEWER


def test_unknown_role_and_empty_task_are_tool_errors(make_client, wait_run, project_dir):
    client, _ = make_client(
        [
            step(
                call("spawn_agent", {"role": "Nobody", "task": "x"}, "a"),
                call("spawn_agent", {"role": "Reviewer", "task": "   "}, "b"),
                call("spawn_agent", {"role": "reviewer"}, "c"),
            ),
            text("ok"),
        ]
    )
    cid, run_id = begin(client, project_dir)
    snap = wait_run(client, cid, run_id)
    unknown, empty, missing = snap["tool_calls"]
    assert unknown["status"] == empty["status"] == missing["status"] == "failed"
    assert "unknown role: Nobody" in unknown["result"] and "Reviewer" in unknown["result"]
    assert "Orchestrator" not in unknown["result"]  # (no second one of itself)
    assert "task" in empty["result"] and "task" in missing["result"]
    assert len(snap["agents"]) == 1 and snap["channel_messages"] == []
    assert snap["runs"][0]["status"] == "completed"


def test_the_lead_s_role_is_not_offered_and_still_taken_by_its_title(
    make_client, wait_run, project_dir
):
    client, model = make_client([spawn("Orchestrator"), text("r"), text("ok")])
    cid, run_id = begin(client, project_dir)
    snap = wait_run(client, cid, run_id)
    assert [agent["role_name"] for agent in snap["agents"]] == ["Lead", "Lead"], snap["agents"]
    listed = next(t for t in model.tool_args[0] if t["function"]["name"] == "spawn_agent")
    assert "\n- Coder — " in listed["function"]["description"]
    assert "- Orchestrator" not in listed["function"]["description"]
    assert "- Lead" not in listed["function"]["description"]


def test_a_finding_for_the_orchestrator_is_said_to_be_for_it(make_client, wait_run, project_dir):
    # (Live, haiku: told "Findings to hand on: Orchestrator (1)", it opened a second one, 3 times.)
    found = (
        "## Findings\n- the title is wrong | kind: code | role: Orchestrator | blocking\n"
        "- the total is wrong | kind: code | role: Coder | blocking"
    )
    client, model = make_client(
        {"Lead": [spawn("Reviewer"), text("ok")], "Reviewer": [text(found)]}
    )
    cid, run_id = begin(client, project_dir)
    wait_run(client, cid, run_id)
    told = model.calls_of["Lead"][1][-1]["content"]
    assert "Findings to hand on: Coder (1)\n" in told
    assert "Findings for you, to mend or to hand on in a task's words: 1" in told


def test_an_agent_s_name_given_as_a_role_points_to_message_agent(
    make_client, wait_run, project_dir
):
    # R154 (live): the Lead opened "Coder 2" and was told only "unknown role".
    client, _ = make_client(
        [
            spawn("Reviewer", id="s1"),
            text("r"),
            spawn("Reviewer", id="s2"),
            text("r2"),
            spawn("reviewer  2", id="s3"),
            text("ok"),
        ]
    )
    cid, run_id = begin(client, project_dir)
    snap = wait_run(client, cid, run_id)
    status, said = snap["tool_calls"][-1]["status"], snap["tool_calls"][-1]["result"]
    assert (
        status == "failed"
        and said
        == "error: Reviewer 2 is an agent of this turn, not a role: message_agent reaches it"
    )


TEMP = os.path.join(tempfile.gettempdir(), "koloni-cli-j1y3vywd")
# (A folder of the user's that only has the name in it is no CLI's temp folder.)
TASK = f"Project folder: {TEMP}\nRead `{TEMP.upper() if os.name == 'nt' else TEMP}{os.sep}calc.py` and D:{os.sep}koloni-cli-notes{os.sep}x."
# B-137 (live, session mode): "In the project folder (C:\\Users\\Murat\\AppData\\Local\\Temp\\koloni-cli-…" -
# its slashes doubled, as JSON escapes them.
DOUBLED = f"\nIn the project folder: {TEMP.replace(os.sep, os.sep * 2)}{os.sep * 2}hello.py"


class CliLead(ScriptedModel):
    """A CLI session for every agent, as Claude Code's (`session`): the Lead opens a Reviewer."""

    session = True

    def __init__(self):
        super().__init__([])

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
        if "Your name here is Reviewer" not in str(messages[0]["content"]):
            await call_tool("spawn_agent", json.dumps({"role": "Reviewer", "task": TASK + DOUBLED}))
        await on_text("done")
        return SimpleNamespace(input_tokens=5, output_tokens=1, model=None)


def test_a_cli_leads_temp_folder_in_a_task_is_the_folder_it_works_in(
    settings_env, make_client, wait_run, project_dir
):
    # B-81 (live, CC-S haiku): "Project folder: …\Temp\koloni-cli-j1y3vywd" in the Coder's task. Made
    # relative - the project's own path would lead an agent working in a copy out of it.
    from app.config import load_settings
    from app.main import create_app
    from tests.keyed import TestClient

    with TestClient(
        create_app(load_settings(settings_env), model=CliLead()), base_url="http://127.0.0.1:8790"
    ) as client:
        cid, run_id = begin(client, project_dir)
        task = wait_run(client, cid, run_id)["agents"][1]["task"]
    assert (
        task
        == f"Project folder: ./\nRead `calc.py` and D:{os.sep}koloni-cli-notes{os.sep}x.\nIn the project folder: hello.py"
    )
    # Opened by KOLONİ's own loop, which runs in no temp folder, a task is as it was written.
    client, _ = make_client([spawn("Reviewer", TASK), text("read"), text("done")])
    cid, run_id = begin(client, project_dir)
    assert wait_run(client, cid, run_id)["agents"][1]["task"] == TASK


def test_a_role_is_found_whatever_its_case(make_client, wait_run, project_dir):
    client, _ = make_client([spawn("reviewer"), text("r"), text("l")])
    cid, run_id = begin(client, project_dir)
    assert wait_run(client, cid, run_id)["agents"][1]["role_name"] == "Reviewer"


# --- limits -------------------------------------------------------------------


def test_depth_limit(make_client, wait_run, project_dir):
    client, _ = make_client(
        [spawn("Planner"), spawn("Researcher", id="s2"), text("planned"), text("led")]
    )
    cid, run_id = begin(client, project_dir, spawn_max_depth=1)
    snap = wait_run(client, cid, run_id)
    refused = snap["tool_calls"][1]
    assert refused["status"] == "failed" and "depth limit" in refused["result"]
    assert len(snap["agents"]) == 2
    assert snap["runs"][0]["status"] == "completed"


def test_agent_count_limit_counts_the_whole_tree(make_client, wait_run, project_dir):
    client, _ = make_client(
        [
            spawn("Planner"),
            spawn("Researcher", id="s2"),
            text("found"),
            text("planned"),
            spawn("Reviewer", id="s3"),
            text("led"),
        ]
    )
    cid, run_id = begin(client, project_dir, spawn_max_agents=2)
    snap = wait_run(client, cid, run_id)
    refused = snap["tool_calls"][2]
    assert refused["status"] == "failed"
    assert "limit of 2 sub-agents per turn" in refused["result"]
    assert len(snap["agents"]) == 3
    assert snap["runs"][0]["status"] == "completed"


def test_a_role_with_no_usable_tools_cannot_be_spawned(make_client, wait_run, project_dir):
    client, _ = make_client(
        [spawn("Reviewer"), spawn("Runner", id="s2"), text("reviewed"), text("led")]
    )
    client.patch(
        f"/api/roles/{role_id(client, 'Reviewer')}", json={"tools": [*READ, "spawn_agent"]}
    )
    # (Within the turn's tools: no notification while they are off - a new KOLONİ's - in a turn.)
    created = client.post("/api/roles", json={"name": "Runner", "tools": ["notify"]})
    assert created.status_code == 201
    cid, run_id = begin(client, project_dir)
    snap = wait_run(client, cid, run_id)
    refused = snap["tool_calls"][1]
    assert refused["status"] == "failed" and "no tools" in refused["result"]
    assert len(snap["agents"]) == 2


# --- approval -----------------------------------------------------------------


def test_no_card_asks_before_a_sub_agent_opens(make_client, wait_run, project_dir):
    """The owner, 22 Dec 2026: no card when an agent is opened - on its role's own model or not
    (test_model_choice_scenarios: a pick's reason is on its record), one that can change things
    too. A page from before that still answers a card is told so (410)."""
    for role in ("Reviewer", "Coder"):
        client, model = make_client([spawn(role), text("r"), text("l")])
        cid, run_id = begin(client, project_dir, mode="full_auto")
        snap = wait_run(client, cid, run_id)
        kid = snap["agents"][1]
        assert (kid["status"], kid["chosen"]) == ("completed", False), kid
        assert snap["questions"] == [] and len(model.calls) == 3
    for word in ("approve", "reject"):
        gone = client.post(f"/api/agents/{kid['id']}/{word}")
        assert gone.status_code == 410 and "no card asks" in gone.text, gone.text


# --- failure, waiting, stopping ----------------------------------------------


def test_child_failure_does_not_end_the_parent(make_client, wait_run, project_dir):
    client, model = make_client(
        [
            spawn("Reviewer"),
            ModelUnavailable("model server unreachable: refused"),
            text("I could not get a review."),
        ]
    )
    cid, run_id = begin(client, project_dir)
    snap = wait_run(client, cid, run_id)
    lead, kid = snap["agents"]
    assert kid["status"] == "failed" and "refused" in kid["error"]
    assert (lead["status"], snap["runs"][0]["status"]) == ("completed", "completed")
    assert snap["tool_calls"][0]["status"] == "failed"
    assert model.calls[2][-1]["content"].startswith(
        "Reviewer failed: model server unreachable: refused"
    )


def test_parent_waits_then_resumes(make_client, wait_run, project_dir, gate):
    client, _ = make_client([spawn("Reviewer"), gate.step(text("fine")), text("l")])
    cid, run_id = begin(client, project_dir)
    gate.wait_partial()
    snap = client.get(f"/api/conversations/{cid}").json()
    assert [a["status"] for a in snap["agents"]] == ["waiting", "running"]
    assert snap["runs"][0]["status"] == "running"
    gate.release()
    assert [a["status"] for a in wait_run(client, cid, run_id)["agents"]] == ["completed"] * 2


def test_stop_cancels_the_whole_tree(make_client, wait_run, project_dir, gate):
    executor = ScriptedExecutor([Script(["x\n"], hold=gate)])
    client, _ = make_client(
        [
            spawn("Coder"),
            spawn("Tester", id="s2"),
            step(call("run_command", {"command": "pytest"})),
        ],
        executor=executor,
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    for _ in range(250):
        snap = client.get(f"/api/conversations/{cid}").json()
        if snap["commands"] and snap["commands"][0]["status"] == "running":
            break
        time.sleep(0.02)
    assert [a["status"] for a in snap["agents"]] == ["waiting", "waiting", "running"]
    client.post(f"/api/runs/{run_id}/cancel")
    snap = wait_run(client, cid, run_id)
    assert snap["commands"][0]["status"] == "killed"
    assert snap["commands"][0]["agent_id"] == snap["agents"][2]["id"]
    assert [a["status"] for a in snap["agents"]] == ["cancelled"] * 3
    assert snap["runs"][0]["status"] == "cancelled"
    assert {t["status"] for t in snap["tool_calls"]} == {"interrupted"}


def test_child_file_requests_are_judged_as_the_leads(make_client, wait_run, project_dir):
    # (0.2.0: `project_dir` holds no git, so the child works in the project itself - its write of
    # .github/AGENTS.md, which steers agents, goes to Full auto's judge as the Lead's does - 0.2.1's
    # k-yol-kartsiz, no card; on a branch it waits in its worktree for take_in)
    from tests.judged_helpers import LineJudge, judge_on

    client, _ = make_client(
        [
            spawn("Coder"),
            step(call("write_file", {"path": ".github/AGENTS.md", "content": "new\n"})),
            text("written"),
            text("l"),
        ]
    )
    judge = judge_on(client, LineJudge(default="fine"))
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["agents"][1]["copy"] == {"state": "no_branch"}
    assert judge.asked == ["write_file .github/AGENTS.md"]
    (change,) = snap["file_changes"]
    assert change["status"] == "applied" and change["agent_id"] == snap["agents"][1]["id"]
    assert (project_dir / ".github/AGENTS.md").read_bytes() == b"new\n"
    assert snap["merges"] == []


def test_a_bug_inside_a_child_fails_only_the_child(make_client, wait_run, project_dir):
    async def broken(on_delta):
        raise RuntimeError("boom")

    client, model = make_client([spawn("Reviewer"), broken, text("carrying on")])
    cid, run_id = begin(client, project_dir)
    snap = wait_run(client, cid, run_id)
    assert snap["agents"][1]["status"] == "failed" and "boom" in snap["agents"][1]["error"]
    assert snap["runs"][0]["status"] == "completed"
    # the lead's own spawn call was answered, not swept up as unfinished
    assert snap["tool_calls"][0]["status"] == "failed"
    assert "Reviewer failed: internal error" in snap["tool_calls"][0]["result"]


# --- history and tokens -------------------------------------------------------


def test_next_turn_history_excludes_sub_agent_transcripts(make_client, wait_run, project_dir):
    client, model = make_client(
        [
            spawn("Reviewer", "look closely"),
            step(call("read_file", {"path": "hello.py"}), content="child thinking"),
            text("child report"),
            text("first answer"),
            text("second answer"),
        ]
    )
    cid, run_id = begin(client, project_dir)
    wait_run(client, cid, run_id)
    second = client.post(f"/api/conversations/{cid}/messages", json={"content": "and now?"}).json()
    wait_run(client, cid, second["run"]["id"])

    history = model.calls[-1]
    # (the blocks before the new message are KOLONİ's record of the turn before, with what its
    # sub-agent read (K-gecmis-zengin), and its note of it: G7)
    assert [m["role"] for m in history] == [
        "system",
        "user",
        "assistant",
        "tool",
        "assistant",
        "user",
        "user",
        "user",
    ]
    assert history[-3]["content"].endswith('- files read: "hello.py"')
    assert history[-2]["content"].endswith('- KOLONİ: "This turn is done. Done: Reviewer."')
    assert history[2]["tool_calls"][0]["function"]["name"] == "spawn_agent"
    assert reported(history[3]["content"]) == "Reviewer finished.\n\nchild report"
    assert "child thinking" not in json.dumps(history)
    assert "read_file" not in json.dumps(history[1:])


def test_tokens_are_kept_per_agent(make_client, wait_run, project_dir):
    client, _ = make_client(
        [
            step(call("spawn_agent", {"role": "Reviewer", "task": "t"}), i=5, o=2),
            text("r", 7, 4),
            text("l", 9, 1),
        ]
    )
    cid, run_id = begin(client, project_dir)
    snap = wait_run(client, cid, run_id)
    lead, kid = snap["agents"]
    assert (lead["input_tokens"], lead["output_tokens"]) == (9, 3)
    assert (kid["input_tokens"], kid["output_tokens"]) == (7, 4)
    run = snap["runs"][0]
    assert (run["input_tokens"], run["output_tokens"]) == (9, 3)


# --- create_role --------------------------------------------------------------


def test_an_agent_creates_a_role_and_uses_it_in_the_same_turn(make_client, wait_run, project_dir):
    """The role is made at once (its card went with Auto-edit, 0.2.1)."""
    client, model = make_client(
        [
            new_role(
                "  Documenter ",
                ["write_file", "read_file"],
                description="Writes the docs.",
                instructions="Keep it short.",
            ),
            spawn("Documenter", "document hello.py"),
            text("documented"),
            text("all done"),
        ]
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)

    assert "Documenter" not in [r["name"] for r in client.get("/api/roles").json()]
    role = chat_role(client, cid, "Documenter")
    assert role["created_by_agent"] is True and role["builtin"] is False
    assert (role["description"], role["instructions"]) == ("Writes the docs.", "Keep it short.")
    assert role["tools"] == ["read_file", "write_file"]
    created = snap["tool_calls"][0]
    assert created["status"] == "succeeded" and 'created role "Documenter"' in created["result"]

    def roles_offered(tools):
        return next(t for t in tools if t["function"]["name"] == "spawn_agent")["function"][
            "description"
        ]

    assert "Reviewer — Reviews changes" in roles_offered(model.tool_args[0])
    assert "Documenter" not in roles_offered(model.tool_args[0])
    assert "Documenter — Writes the docs." in roles_offered(model.tool_args[1])
    assert snap["agents"][1]["tools"] == ["read_file", "write_file"]
    assert "Keep it short." in model.calls[2][0]["content"]


def test_create_role_refuses_a_taken_name_and_unknown_tools(make_client, wait_run, project_dir):
    client, _ = make_client(
        [
            step(
                call("create_role", {"name": "reviewer", "tools": ["read_file"]}, "a"),
                call("create_role", {"name": "Pilot", "tools": ["fly"]}, "b"),
                call("create_role", {"name": "Idle", "tools": []}, "c"),
                call("create_role", {"name": " ", "tools": ["read_file"]}, "d"),
            ),
            text("ok"),
        ]
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    taken, unknown, empty, nameless = wait_run(client, cid, run_id)["tool_calls"]
    assert {taken["status"], unknown["status"], empty["status"], nameless["status"]} == {"failed"}
    assert "already a role named Reviewer" in taken["result"]
    assert "unknown tool: fly" in unknown["result"]
    assert "at least one tool" in empty["result"]
    assert "name" in nameless["result"]
    assert len(client.get("/api/roles").json()) == BUILT_IN


def test_a_role_without_create_role_cannot_create_roles(make_client, wait_run, project_dir):
    client, _ = make_client(
        [spawn("Coder"), new_role("Helper", ["read_file"]), text("c"), text("l")]
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    refused = snap["tool_calls"][1]
    assert refused["status"] == "failed"
    assert "create_role is not available to the Coder role" in refused["result"]
    assert len(client.get("/api/roles").json()) == BUILT_IN


def test_a_created_role_cannot_grant_more_than_its_maker_has(make_client, wait_run, project_dir):
    # (0.2.1, k-rol-2: an agent opened in a role is no longer capped by the Orchestrator's tiles -
    # so a role a model makes is held to its maker's role's tiles as it is made.)
    everything = [*READ, "write_file", "edit_file", "run_command", "spawn_agent", "create_role"]
    client, _ = make_client([spawn("Reviewer"), new_role("Omni", everything), text("r"), text("l")])
    client.patch(
        f"/api/roles/{role_id(client, 'Reviewer')}",
        json={"tools": [*READ, "spawn_agent", "create_role"]},
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    refused = next(t for t in snap["tool_calls"] if t["name"] == "create_role")
    assert refused["status"] == "failed", refused
    assert "has no write_file, edit_file, run_command" in refused["result"]
    assert "Omni" not in [r["name"] for r in client.get("/api/roles").json()]


# --- review fixes -------------------------------------------------------------


def test_a_completed_child_reports_only_its_final_answer(make_client, wait_run, project_dir):
    # Narration from an earlier step is not a report: the child ended without one.
    client, model = make_client(
        [
            spawn("Reviewer"),
            step(call("read_file", {"path": "hello.py"}), content="Let me read the file."),
            text(""),
            text("ok"),
        ]
    )
    cid, run_id = begin(client, project_dir)
    snap = wait_run(client, cid, run_id)
    kid = snap["agents"][1]
    assert (kid["status"], kid["report"]) == ("completed", None)
    assert (
        reported(model.calls[-1][-1]["content"])
        == "Reviewer finished.\n\n(it ended without a report)"
    )
    assert "Let me read the file." not in snap["channel_messages"][-1]["content"]


KEEP = call("remember", {"text": "hello.py prints hi.", "about": "hello.py"}, "k1")
READS = call("read_file", {"path": "hello.py"}, "r1")
FOUND = "## Done\nIt prints hi."


@pytest.mark.parametrize(
    "steps, report",
    [
        (
            [step(KEEP, content=FOUND), text("I changed no files.")],
            f"{FOUND}\n\nI changed no files.",
        ),
        ([step(KEEP, content=FOUND), text("")], FOUND),
        (
            [step(READS, content="Let me read."), step(KEEP, content=FOUND), text("That is all.")],
            f"{FOUND}\n\nThat is all.",
        ),
        ([step(READS, KEEP, content="One more look."), text(FOUND)], FOUND),
        ([step(KEEP, content=FOUND), text(f"All of it:\n{FOUND}")], f"All of it:\n{FOUND}"),
    ],
    ids=["a-word-after", "nothing-after", "not-the-step-before", "it-worked-on", "written-twice"],
)
def test_a_report_written_in_the_step_that_keeps_a_sentence_is_the_report(
    make_client, wait_run, project_dir, steps, report
):
    """Seen live (haiku, 26 Dec 2026): the report and `remember` in one step, then "I changed no
    files": that line alone was the report, and the job was done again."""
    client, model = make_client([spawn("Reviewer"), *steps, text("ok")])
    cid, run_id = begin(client, project_dir)
    snap = wait_run(client, cid, run_id)
    kid = snap["agents"][1]
    assert (kid["status"], kid["report"]) == ("completed", report)
    assert reported(model.calls[-1][-1]["content"]) == f"Reviewer finished.\n\n{report}"


def test_the_page_has_the_same_tools_that_only_keep_a_sentence():
    page = Path(__file__).parents[1] / "frontend" / "src" / "chat" / "splitTurn.ts"
    (names,) = re.findall(r"KEEPS = new Set\(\[(.*?)\]\)", page.read_text(encoding="utf-8"), re.S)
    assert set(re.findall(r"'(\w+)'", names)) == KEEPS


def test_a_failed_child_still_says_how_far_it_got(make_client, wait_run, project_dir):
    client, model = make_client(
        [
            spawn("Reviewer"),
            step(call("read_file", {"path": "hello.py"}), content="Halfway there."),
            ModelUnavailable("model server unreachable: refused"),
            text("ok"),
        ]
    )
    cid, run_id = begin(client, project_dir)
    snap = wait_run(client, cid, run_id)
    assert snap["agents"][1]["report"] == "Halfway there."
    assert "What it said last:\nHalfway there." in model.calls[-1][-1]["content"]


def test_stop_while_a_childs_card_waits_settles_everything(make_client, wait_run, project_dir):
    # (0.2.0: no git here - the child works in the project itself; its card - a secret asked for by
    # its name, since a file tool's write waits on none (0.2.1's k-yol-kartsiz), and asked for
    # again, which waits - closes at a Stop, and every call with it)
    client, _ = make_client(
        [
            spawn("Coder"),
            step(call("ask_secret", {"name": "API_KEY", "why": "the tests"}, "k")),
            step(call("ask_secret", {"name": "API_KEY", "why": "the tests"}, "again")),
            text("given"),
        ]
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_status(client, cid, "waiting_approval")
    assert snap["agents"][1]["copy"] == {"state": "no_branch"}
    client.post(f"/api/runs/{run_id}/cancel")
    snap = wait_run(client, cid, run_id)
    assert snap["merges"] == [] and snap["file_changes"] == []
    assert [a["status"] for a in snap["agents"]] == ["cancelled", "cancelled"]
    assert {t["name"]: t["status"] for t in snap["tool_calls"]} == {
        "spawn_agent": "interrupted",
        "ask_secret": "interrupted",
    }


def test_a_folder_in_a_task_is_made_relative_only_where_it_is_that_folder_whole():
    # (The review of B-129, S5: proj.bak was cut, /mnt/home/u/proj rewritten, and proj/../x led out.)
    from app.agent import _path_in_text, _relative

    proj = os.path.join("C:" if os.name == "nt" else "/", "work", "proj")
    found = _path_in_text(proj)
    sep = os.sep
    assert _relative(f"Edit {proj}{sep}a.py, see `{proj}`", found) == "Edit a.py, see `./`"
    assert _relative(f"Keep {proj}.bak and {proj}-2", found) == f"Keep {proj}.bak and {proj}-2"
    assert _relative(f"Not x{proj}{sep}a.py", found) == f"Not x{proj}{sep}a.py"
    assert _relative(f"Up {proj}{sep}..{sep}x", found) == f"Up {proj}{sep}..{sep}x"


def test_a_task_naming_the_copy_and_the_project_says_them_two_ways():
    # B-159 (live): "Project folder: ./ is NOT the project; … (the project is ./ …)" - both made "./".
    from app.agent import CLI_TEMP, _path_in_text, _said_from_here

    base = "C:" if os.name == "nt" else "/"
    proj, copy = (
        os.path.join(base, "work", "proj"),
        os.path.join(base, "runtime", "copies", "a1", "tree"),
    )
    in_copy = [
        (_path_in_text(copy), "./"),
        (_path_in_text(proj), "the project folder"),
        (CLI_TEMP, "the caller's own temp folder"),
    ]
    said = _said_from_here(
        f"Project folder: {copy} is NOT the project; edit README.md (the project is {proj} itself).",
        in_copy,
    )
    assert said == (
        "Project folder: ./ is NOT the project; edit README.md "
        "(the project is the project folder itself)."
    )
    assert proj not in said
    # The project named alone is still where the agent works (B-129), and a file under it relative.
    assert _said_from_here(f"Fix {proj}{os.sep}a.py in {proj}", in_copy) == "Fix a.py in ./"
    # (The review: in a command the project beside the copy stays a folder to run in, "./" - never words.)
    assert (
        _said_from_here(
            f"Work in {copy}; then cd {proj} && npm test, or `npm --prefix {proj} test`.", in_copy
        )
        == "Work in ./; then cd ./ && npm test, or `npm --prefix ./ test`."
    )
    # A CLI's temp folder beside the project (the Docs lead's "./ hayır, ./"): the project is "./".
    temp = os.path.join(tempfile.gettempdir(), "koloni-cli-j1y3vywd")
    assert _said_from_here(
        f"Proje klasörü: {temp} hayır, proje klasörü: {proj}",
        [(_path_in_text(proj), "the project folder"), (CLI_TEMP, "the caller's own temp folder")],
    ) == ("Proje klasörü: the caller's own temp folder hayır, proje klasörü: ./")


def test_the_projects_specs_and_plans_keep_their_full_path_in_a_task():
    # (0.2.2, live: made relative, an agent on a branch looked for the plan in its own copy)
    from app.agent import _path_in_text, _said_from_here
    from app.agent.spawn_mixin import _NOT_ITS_PLANS

    base = "C:" if os.name == "nt" else "/"
    proj = os.path.join(base, "work", "proj")
    copy = os.path.join(proj, ".koloni", "worktrees", "a1", "tree")
    folders = [
        (_path_in_text(copy), "./"),
        (_path_in_text(proj, _NOT_ITS_PLANS), "the project folder"),
    ]
    for sep in {os.sep, "/"}:
        at = proj.replace(os.sep, sep)
        plan, spec = (
            sep.join([at, ".koloni", one, "2026-12-23-a.md"]) for one in ("plans", "specs")
        )
        said = f"In {at}: read `{plan}` and {spec}, then fix "
        assert _said_from_here(f"{said}{at}{sep}src{sep}a.py", folders) == (
            f"In ./: read `{plan}` and {spec}, then fix src{sep}a.py"
        )
        for rest in (f".koloni{sep}rules.md", f".koloni{sep}plans.md", f"src{sep}plans{sep}a.md"):
            assert _said_from_here(f"Read {at}{sep}{rest}", folders) == f"Read {rest}"
        # (its opener's own copy is the one it works in: the plan there is said as any file of it)
        own = sep.join([copy.replace(os.sep, sep), ".koloni", "plans", "a.md"])
        assert _said_from_here(f"Read {own}", folders) == f"Read .koloni{sep}plans{sep}a.md"
    assert _said_from_here("Read .koloni/plans/a.md", folders) == "Read .koloni/plans/a.md"


def test_a_plan_named_by_a_relative_path_is_said_in_full_where_the_project_holds_it(tmp_path):
    # (0.2.2, live: models write it so half the time)
    from app.agent.spawn_mixin import _plans_in_full

    proj, copy = tmp_path / "proj", tmp_path / "copy"
    for held in (
        proj / ".koloni/plans/a.md",
        proj / ".koloni/specs/a.md",
        copy / ".koloni/plans/a.md",
    ):
        held.parent.mkdir(parents=True)
        held.write_text("x", encoding="utf-8")
    plan = proj / ".koloni" / "plans" / "a.md"
    for written, full in (
        (".koloni/plans/a.md", plan.as_posix()),
        ("./.koloni/plans/a.md", plan.as_posix()),
        (r".koloni\plans\a.md", str(plan)),
        (r".\.koloni\plans\a.md", str(plan)),
    ):
        for around in ("Read {}.", "Read `{}`; then go", "({}), step 1", "{}:12", "Plan: {}"):
            said = around.format(written)
            assert _plans_in_full(said, proj, None) == around.format(full)
            assert _plans_in_full(said, proj, copy) == said  # (its opener's own copy holds it)
    spec = (proj / ".koloni/specs/a.md").as_posix()
    assert _plans_in_full("Read .koloni/specs/a.md", proj, copy) == f"Read {spec}"
    for stays in (
        ".koloni/plans/b.md",
        "sub/.koloni/plans/a.md",
        "../.koloni/plans/a.md",
        str(plan),
        ".koloni/plans/../plans/a.md",
        "all of .koloni/plans/",
    ):
        assert _plans_in_full(stays, proj, None) == stays


def test_line_breaks_a_model_wrote_out_are_real_ones():
    # B-352 (live): a Lead's task read "...before judging.\n\nYour job: ..." in Talk.
    from app.agent import _lines_written_out

    assert _lines_written_out(r"Read it before judging.\n\nYour job:\n- review") == (
        "Read it before judging.\n\nYour job:\n- review"
    )
    # A path's stays: before a small letter, after a backslash (JSON-escaped); and a real break.
    assert _lines_written_out(r"Fix C:\notes\a.py.\n\nThen C:\\node_modules") == (
        "Fix C:\\notes\\a.py.\n\nThen C:\\\\node_modules"
    )
    assert _lines_written_out(r"Fix C:\notes\Next.py") == r"Fix C:\notes\Next.py"
    assert _lines_written_out("Two\nlines\\n\\nNo") == "Two\nlines\\n\\nNo"


def test_a_task_with_its_breaks_written_out_reaches_the_child_and_talk_with_real_ones(
    make_client, wait_run, project_dir
):
    client, model = make_client(
        [
            spawn("Reviewer", r"Read hello.py before judging.\n\nYour job: review it for bugs."),
            text("No problems found."),
            text("Done."),
        ]
    )
    cid, run_id = begin(client, project_dir)
    snap = wait_run(client, cid, run_id)
    task = "Read hello.py before judging.\n\nYour job: review it for bugs."
    assert model.calls[1][1]["content"] == task
    assert snap["channel_messages"][0]["content"] == task


# --- B-387: Codex's own tools, off one step at a time ------------------------------

REFUSED = "File reads were blocked because the tool host returned 'code-mode host is disabled'."


def test_an_end_saying_codex_s_own_tools_were_refused_is_told_once_to_use_koloni_s(
    make_client, wait_run, project_dir
):
    from app.agent import CODEX_TOOLS_OFF

    client, model = make_client(
        {
            "Lead": [spawn("Reviewer"), text("Reviewed.")],
            "Reviewer": [text(REFUSED), step(call("list_dir", {})), text("No problems found.")],
        }
    )
    model.command = "codex"  # (a Codex step client's; any other model is not told)
    cid, run_id = begin(client, project_dir)
    _lead, kid = wait_run(client, cid, run_id)["agents"]
    assert (kid["status"], kid["report"]) == ("completed", "No problems found.")
    assert model.calls_of["Reviewer"][1][-1] == {"role": "user", "content": CODEX_TOOLS_OFF}


def tried(*calls, content=""):
    """A Codex step whose stderr said its own tool was refused (`CodexCliClient.REFUSED`)."""
    return StepResult(content, list(calls), 5, 2, own_tools_refused=True)


def test_a_step_codex_s_own_tools_were_refused_in_is_told_once_and_goes_on(
    make_client, wait_run, project_dir
):
    from app.agent import CODEX_TOOLS_OFF

    client, model = make_client(
        {
            "Lead": [spawn("Reviewer"), text("Reviewed.")],
            "Reviewer": [
                tried(call("list_dir", {})),
                tried(call("list_dir", {}, "c2")),
                text("No problems found."),
            ],
        }
    )
    cid, run_id = begin(client, project_dir)
    _lead, kid = wait_run(client, cid, run_id)["agents"]
    # (tried again, but with KOLONİ's tools asked for: it goes on, told once)
    assert (kid["status"], kid["report"]) == ("completed", "No problems found.")
    told = [m for one in model.calls_of["Reviewer"] for m in one if m["content"] == CODEX_TOOLS_OFF]
    assert len(model.calls_of["Reviewer"][1]) > 2 and told and all(m == told[0] for m in told)
    assert sum(m["content"] == CODEX_TOOLS_OFF for m in model.calls_of["Reviewer"][-1]) == 1


def test_an_agent_that_used_koloni_s_tools_may_quote_the_words(make_client, wait_run, project_dir):
    client, model = make_client(
        {
            "Lead": [spawn("Reviewer"), text("Reviewed.")],
            "Reviewer": [step(call("list_dir", {})), text(REFUSED)],
        }
    )
    model.command = "codex"
    cid, run_id = begin(client, project_dir)
    _lead, kid = wait_run(client, cid, run_id)["agents"]
    assert (kid["status"], kid["report"]) == ("completed", REFUSED)


def test_a_lead_told_may_answer_from_what_it_knows(make_client, wait_run, project_dir):
    client, _model = make_client([tried(), text("Hello from what I know.")])
    cid, run_id = begin(client, project_dir)
    (lead,) = wait_run(client, cid, run_id)["agents"]
    assert lead["status"] == "completed"


FAILED = (
    "could not work: Codex kept trying its own tools, which are off when it runs one step at a "
    "time (in a discussion, or on a Codex version not measured with KOLONİ)."
)


def test_three_steps_in_a_row_that_tried_codex_s_own_tools_fail(make_client, wait_run, project_dir):
    from app.agent import CODEX_TOOLS_OFF

    client, model = make_client(
        {
            "Lead": [spawn("Reviewer"), text("It could not.")],
            "Reviewer": [
                tried(call("list_dir", {})),
                tried(content="I could not read the files."),
                tried(),
                tried(),
            ],
        }
    )
    cid, run_id = begin(client, project_dir)
    _lead, kid = wait_run(client, cid, run_id)["agents"]
    assert (kid["status"], kid["error"]) == ("failed", FAILED)
    # (tried again, told again: the third in a row with no call of KOLONİ's ends it)
    assert len(model.calls_of["Reviewer"]) == 4
    assert sum(m["content"] == CODEX_TOOLS_OFF for m in model.calls_of["Reviewer"][-1]) == 3


@pytest.mark.parametrize("asks", [step(call("list_dir", {})), tried(call("list_dir", {}))])
def test_a_step_with_a_call_of_koloni_s_starts_the_count_anew(
    asks, make_client, wait_run, project_dir
):
    client, model = make_client(
        {
            "Lead": [spawn("Reviewer"), text("Reviewed.")],
            "Reviewer": [tried(), tried(), asks, tried(), tried(), text("No problems found.")],
        }
    )
    cid, run_id = begin(client, project_dir)
    _lead, kid = wait_run(client, cid, run_id)["agents"]
    # (a refused step that asked for KOLONİ's tools too is no try counted)
    assert (kid["status"], kid["report"]) == ("completed", "No problems found.")


@pytest.mark.parametrize("then", [REFUSED, "I could not read the files."])
def test_said_again_or_no_tool_used_after_it_counts_as_a_try(
    then, make_client, wait_run, project_dir
):
    client, model = make_client(
        {
            "Lead": [spawn("Reviewer"), text("It could not.")],
            "Reviewer": [text(REFUSED), text(then), text(then)],
        }
    )
    model.command = "codex"
    cid, run_id = begin(client, project_dir)
    _lead, kid = wait_run(client, cid, run_id)["agents"]
    assert (kid["status"], kid["error"]) == ("failed", FAILED)


def test_told_to_go_on_in_the_same_turn_its_tries_start_anew(make_client, wait_run, project_dir):
    client, _model = make_client(
        {
            "Lead": [
                spawn("Reviewer"),
                step(call("message_agent", {"to": "Reviewer", "message": "go on"}, "m1")),
                text("Reviewed."),
            ],
            "Reviewer": [
                step(call("list_dir", {})),
                tried(),
                tried(),
                text("First look."),
                tried(),
                text("Second look."),
            ],
        }
    )
    cid, run_id = begin(client, project_dir)
    _lead, kid = wait_run(client, cid, run_id)["agents"]
    # (its two tries of the job before are not its job's now: the third would have failed it)
    assert (kid["status"], kid["report"]) == ("completed", "Second look.")


def test_an_answer_with_no_call_of_koloni_s_is_no_try(make_client, wait_run, project_dir):
    client, model = make_client(
        {
            "Lead": [spawn("Reviewer"), spawn("Coder", id="s2"), text("done")],
            "Reviewer": [tried(), tried(), tried(), text("It looked fine.")],
            "Coder": [
                step(call("message_agent", {"to": "Reviewer", "message": "How was it?"}, "m1")),
                text("coded"),
            ],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["agents"][1]["error"] == FAILED  # (told, and with no call of KOLONİ's)
    assert model.calls_of["Coder"][1][-1]["content"] == "Reviewer replied:\n\nIt looked fine."


def test_an_agent_given_nothing_has_an_empty_list_whatever_was_there(
    make_client, wait_run, project_dir
):
    from app.db.models import Agent
    from tests.conftest import Gate
    from tests.test_parallel import until

    # (Two opened at once under one place: the one in line is given something before it starts.)
    gate = Gate()
    both = step(
        call("spawn_agent", {"role": "Coder", "task": "c"}, "s1"),
        call("spawn_agent", {"role": "Reviewer", "task": "r"}, "s2"),
    )
    client, _model = make_client(
        {
            "Lead": [both, text("l")],
            "Coder": [gate.step(text("c"))],
            "Reviewer": [gate.step(text("r"))],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto", spawn_max_parallel=1)
    gate.wait_partial()
    # (the other, in line for the turn's one place, has not started)
    snap = until(
        client, cid, lambda s: any(a["depth"] and a["status"] == "queued" for a in s["agents"])
    )
    (kid,) = [a for a in snap["agents"] if a["depth"] and a["status"] == "queued"]
    with client.app.state.session_factory() as session:
        session.get_one(Agent, kid["id"]).facts_given = ["left-over"]
        session.commit()
    gate.release()
    snap = wait_run(client, cid, run_id)
    assert [a["facts_given"] for a in snap["agents"]] == [[], [], []]
