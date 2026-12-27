"""Planning by the user's own words (0.2.3): agree_first puts the Orchestrator's plan on the card a
plan turn's waits on, or turns the chat's Spec and plan on. The model reads the words; KOLONİ holds
who may, and what an answer may do once its plan waits."""

import json
from types import SimpleNamespace

import pytest

from app.agent.planning_mixin import HELD, NOT_ASKED, ON_ITS_CARD, SPEC_ON, PlanningMixin
from app.agent.words import PLAN_GO, PLAN_LISTED
from app.db.models import Run
from app.toolbox.tools_at_work import AGREE_PROMPT, WAYS_PROMPT
from tests.test_agy_hook_scenarios import (  # noqa: F401  (a fixture)
    decisions,
    hooked_app,
    write_file,
)
from tests.test_browser import FAKE
from tests.test_chat_flow import text
from tests.test_claude_native import (
    WRITE,
    claude_app,  # noqa: F401  (a fixture)
    hello,
    hooked,
    reasons,
)
from tests.test_codex_app_server_scenarios import DECLINE, PATCH, RUN, answers
from tests.test_copilot_agent import copilot_native  # noqa: F401  (a fixture)
from tests.test_copilot_agent import start as copilot_start
from tests.test_native_agent import native_app, start  # noqa: F401  (a fixture)
from tests.test_outlive_scenarios import outlived
from tests.test_plain_chat_scenarios import plain, say
from tests.test_session_resume import (
    chat,  # noqa: F401  (a fixture)
    native,  # noqa: F401  (a fixture)
    users_home,  # noqa: F401  (a fixture)
)
from tests.test_spawn import begin, call, spawn, step
from tests.test_spec_and_plan import OWN, SAID, WAYS, switch
from tests.test_take_in_scenarios import needs_git, ready
from tests.test_wake_scenarios import LEAD, settled, woken_one

PLAN = "1. Add the export\n2. Test it"
CARD = {"way": "plan", "plan": PLAN}


def offered(model):
    return ["agree_first" in names for names in _names(model)]


def _names(model):
    return [[tool["function"]["name"] for tool in tools or []] for tools in model.tool_args]


def said_by(snap, name="agree_first"):
    return [(one["status"], one["result"]) for one in snap["tool_calls"] if one["name"] == name]


def test_way_plan_waits_on_the_card_and_the_answer_changes_nothing_more(
    make_client, wait_run, project_dir
):
    client, model = make_client(
        {
            "Lead": [
                step(call("agree_first", CARD, "a")),
                step(
                    call("write_file", {"path": "made.txt", "content": "x"}, "w"),
                    call("spawn_agent", {"role": "Coder", "task": "build it"}, "s"),
                    call("list_dir", {}, "l"),
                ),
                text("The plan is on its card."),
                step(call("write_file", {"path": "made.txt", "content": "x"}, "w2")),
                text("Done."),
            ]
        }
    )
    cid, run_id = begin(client, project_dir, content="add an export, but let me see a plan first")
    snap = wait_run(client, cid, run_id)
    (run,) = snap["runs"]
    assert (run["status"], run["plan_turn"]) == ("completed", False)
    assert (run["plan"]["text"], run["plan"]["status"]) == (PLAN, "proposed")
    assert run["plan"]["model_id"] == run["model_id"]
    assert said_by(snap) == [("succeeded", ON_ITS_CARD)]
    for name in ("write_file", "spawn_agent"):
        ((status, result),) = said_by(snap, name)
        assert status != "succeeded" and HELD in result, (name, status, result)
    assert said_by(snap, "list_dir")[0][0] == "succeeded"
    assert not (project_dir / "made.txt").exists()
    assert AGREE_PROMPT in model.calls[0][0]["content"]

    # Approved, as a plan turn's is: its work is a new answer that carries the plan, and may write.
    work = client.post(f"/api/runs/{run_id}/plan/approve", json={}, headers=OWN).json()["run_id"]
    snap = wait_run(client, cid, work)
    assert snap["runs"][0]["plan"]["status"] == "approved"
    assert PLAN in next(m["content"] for m in snap["messages"] if m["run_id"] == work)
    assert (project_dir / "made.txt").exists()
    # (a click started it, no words of the user's: told of it all the same - the prompt cache)
    assert offered(model) == [True] * 5
    assert model.calls[-1][0]["content"].count(AGREE_PROMPT) == 1


@pytest.mark.parametrize("details", ["Files: export.py", "## Details\n\nFiles: export.py"])
def test_its_details_stand_last_under_their_line_and_go_with_the_work(
    make_client, wait_run, project_dir, details
):
    client, model = make_client(
        [step(call("agree_first", {**CARD, "details": details}, "a")), text("Ok."), text("Done.")]
    )
    cid, run_id = begin(client, project_dir)
    whole = f"{PLAN}\n\n## Details\n\nFiles: export.py"
    assert wait_run(client, cid, run_id)["runs"][0]["plan"]["text"] == whole
    work = client.post(f"/api/runs/{run_id}/plan/approve", json={}, headers=OWN).json()["run_id"]
    snap = wait_run(client, cid, work)
    (sent,) = [m for m in snap["messages"] if m["run_id"] == work and m["role"] == "user"]
    assert sent["content"].endswith(f"\n\nThe approved plan:\n{whole}")
    # (only the plan's work is told of its steps, and its details are none)
    listed = PLAN_LISTED.format(steps="1. Add the export\n2. Test it")
    told = [listed in sent[0]["content"] for sent in model.calls]
    assert told == [False, False, True]


def test_way_spec_turns_spec_and_plan_on_and_says_how_at_once(make_client, wait_run, project_dir):
    client, model = make_client(
        [step(call("agree_first", {"way": "spec"}, "a")), text("What is it for?"), text("Fine.")]
    )
    cid, run_id = begin(client, project_dir, content="let's design this first")
    snap = wait_run(client, cid, run_id)
    assert snap["conversation"]["plan_first"] == "spec"
    ((status, result),) = said_by(snap)
    assert status == "succeeded" and result.startswith(SPEC_ON) and SAID in result
    assert (snap["runs"][0]["plan"], snap["runs"][0]["plan_turn"]) == (None, False)
    # From then on its instructions say it in place of when to ask for it; off, the other way.
    (first, second) = [sent[0]["content"] for sent in model.calls]
    assert (SAID in first, AGREE_PROMPT in first) == (False, True)
    assert (SAID in second, AGREE_PROMPT in second) == (True, False)
    assert switch(client, cid, "off").status_code == 200
    wait_run(client, cid, say(client, cid, "just do it, don't ask"))
    last = model.calls[-1][0]["content"]
    assert (SAID in last, AGREE_PROMPT in last) == (False, True)


@pytest.mark.parametrize(
    ("args", "why"),
    [
        ({"way": "off"}, "way: plan or spec"),
        ({"way": "plan"}, "plan: the whole plan"),
        ({"way": "plan", "plan": " \n"}, "plan: the whole plan"),
        ({"way": "plan", "plan": "x" * 20_001}, "plan: the whole plan"),
        ({"way": "plan", "plan": PLAN, "details": "x" * 20_001}, "details: at most"),
    ],
)
def test_what_is_neither_way_or_no_plan_is_refused(make_client, wait_run, project_dir, args, why):
    client, _model = make_client([step(call("agree_first", args, "a")), text("Well.")])
    cid, run_id = begin(client, project_dir)
    snap = wait_run(client, cid, run_id)
    ((status, result),) = said_by(snap)
    assert status == "failed" and why in result
    assert snap["runs"][0]["plan"] is None and snap["conversation"]["plan_first"] == "off"


def test_only_the_orchestrator_in_a_project_has_it(make_client, wait_run, project_dir):
    client, model = make_client(
        {"Lead": [spawn("Coder", "look"), text("Done."), text("Hi.")]}
        | {"Coder": [step(call("agree_first", CARD, "a")), text("Looked.")]}
    )
    cid, run_id = begin(client, project_dir)
    snap = wait_run(client, cid, run_id)
    ((status, _result),) = said_by(snap)
    assert status == "failed" and snap["runs"][0]["plan"] is None  # (a sub-agent named it)
    names = _names(model)
    assert ["agree_first" in one for one in names] == ["ask_advisor" in one for one in names]
    assert not any(AGREE_PROMPT in sent[0]["content"] for sent in model.calls_of["Coder"])
    # (nor with no folder)
    loose = plain(client)
    wait_run(client, loose, say(client, loose))
    assert "agree_first" not in _names(model)[-1]


@needs_git
def test_a_woken_answer_is_sent_the_same_and_refused(make_client, wait_run, project_dir):
    ready(project_dir)  # (a repository: the Coder outlives the answer on a branch of its own)
    ways = call("try_ways", {"kind": "candidates"}, "w")
    lead = [*LEAD[:2], step(call("agree_first", CARD, "a"), ways), text("Read.")]
    client, model, cid, _run_id, gate = outlived(make_client, wait_run, project_dir, lead=lead)
    gate.release()
    woken = woken_one(client, cid, 30)
    snap = settled(client, cid, 30)
    for name in ("agree_first", "try_ways"):
        ((status, result),) = said_by(snap, name)
        assert status == "failed" and NOT_ASKED.format(tool=name) in result, result
    assert woken.plan is None
    leads = [names for names in _names(model) if "ask_advisor" in names]
    assert all({"agree_first", "try_ways"} <= {*names} for names in leads) and len(leads) == 4
    leads = [sent[0]["content"] for sent in model.calls_of["Lead"]]
    assert all(one.count(AGREE_PROMPT) == one.count(WAYS_PROMPT) == 1 for one in leads)


@pytest.mark.parametrize(
    ("turn", "its"),
    [
        ({"by_user": True}, True),
        ({"by_user": True, "woken": True}, False),
        ({"by_user": True, "task_id": "t"}, False),
        ({"by_user": True, "plan_turn": True}, False),
        ({"users_click": True}, False),
        ({"woken": True}, False),
    ],
    ids=lambda one: " ".join(one) if isinstance(one, dict) else "",
)
def test_no_answer_but_the_messages_own_turns_planning_on(make_client, turn, its):
    client, _model = make_client([])
    session = SimpleNamespace(get_one=lambda _table, _id: Run(**turn))
    ctx = SimpleNamespace(
        run_id="r", root="/p", depth=0, answering=False, discussion=False, tools=["spawn_agent"]
    )
    assert client.app.state.runner._agree_open(session, ctx) is its


@WAYS
def test_every_cli_has_it_in_answer_to_the_users_words(chat, kind, native):  # noqa: F811
    told = json.dumps(AGREE_PROMPT)[1:-1]
    assert chat.stand.record()["stdin"].count(told) == 1
    chat.client.headers["Origin"] = OWN["Origin"]
    if (kind, native) != ("claude", True):  # (its stand-in makes no call to KOLONİ's server)
        way = "koloni" if kind == "codex" else "call"
        chat.stand.plan([{way: "agree_first", "args": CARD}, {"say": "It is on its card."}])
    snap = chat("show me a plan first")
    if (kind, native) != ("claude", True):
        assert said_by(snap) == [("succeeded", ON_ITS_CARD)]
        assert snap["runs"][-1]["plan"]["text"] == PLAN


def test_a_change_asked_for_before_the_plan_in_the_same_step_waits_too(
    make_client, wait_run, project_dir
):
    before = hello(project_dir)
    write = call("write_file", {"path": "hello.py", "content": "x\n"}, "w")
    look = call("read_file", {"path": "hello.py"}, "r")
    client, _model = make_client(
        [step(look, write, call("agree_first", CARD, "a")), text("On its card.")]
    )
    cid, run_id = begin(client, project_dir, content="a plan first", mode="full_access")
    snap = wait_run(client, cid, run_id)
    assert said_by(snap) == [("succeeded", ON_ITS_CARD)]
    ((status, result),) = said_by(snap, "write_file")
    assert status == "failed" and HELD in result, result
    assert [status for status, _result in said_by(snap, "read_file")] == ["succeeded"]
    assert hello(project_dir) == before


@pytest.mark.parametrize(
    ("kind", "native"), [("claude", False), ("codex", True), ("copilot", True), ("copilot", False)]
)
def test_what_a_cli_sends_before_its_plan_in_one_step_is_made(chat, kind, native):  # noqa: F811
    """Each of its calls reaches KOLONİ alone, and is run as it comes: none is known to be before a
    plan's. What comes after is held."""
    way = "koloni" if kind == "codex" else "call"
    chat.client.headers["Origin"] = OWN["Origin"]
    note = [{way: "post_note", "args": {"text": one}} for one in ("before", "after")]
    chat.stand.plan([note[0], {way: "agree_first", "args": CARD}, note[1], {"say": "x"}])
    snap = chat("show me a plan first")
    assert said_by(snap) == [("succeeded", ON_ITS_CARD)]
    before, after = said_by(snap, "post_note")
    assert before[0] == "succeeded" and after[0] != "succeeded" and HELD in after[1]


def test_what_only_reads_goes_on_while_the_plan_waits(
    make_client, wait_run, project_dir, monkeypatch
):
    monkeypatch.setenv("KOLONI_BROWSER_FAKE", FAKE)
    ready(project_dir)
    client, _model = make_client(
        [
            step(call("agree_first", CARD, "a")),
            step(
                call("command_output", {"id": "nope"}, "o"),
                call("git", {"action": "status"}, "g1"),
                call("git", {"action": "stage", "paths": ["hello.py"]}, "g2"),
                call("browser_screenshot", {}, "b1"),
                call("browser_screenshot", {"path": "shot.png"}, "b2"),
            ),
            text("On its card."),
        ]
    )
    cid, run_id = begin(client, project_dir, content="a plan first", mode="full_access")
    snap = wait_run(client, cid, run_id)
    ((_status, said),) = said_by(snap, "command_output")
    assert HELD not in said  # (there is no such command: its own words)
    status, stage = said_by(snap, "git")
    assert status[0] == "succeeded", status
    assert stage[0] != "succeeded" and HELD in stage[1]
    # A screenshot only reads, but not one saved into the project.
    looks, saves = said_by(snap, "browser_screenshot")
    assert looks[0] == "succeeded" and HELD in saves[1], (looks, saves)
    assert not (project_dir / "shot.png").exists()


def test_nothing_that_writes_sends_or_starts_is_among_what_only_reads():
    from app.agent.planning_mixin import GIT_READS, PLAN_READS
    from app.teams.roles import DIAGRAM, WRITE

    never = {*WRITE, *DIAGRAM, "run_command", "spawn_agent", "take_in", "remember", "post_note"}
    never |= {"http_request", "browser_open", "browser_click", "browser_type", "message_agent"}
    assert not PLAN_READS & (never | {"git", "stop_command", "start_server", "notify"})
    assert {"status", "log", "pr_comments"} == GIT_READS


def test_a_plan_that_is_refused_holds_nothing(make_client, wait_run, project_dir):
    write = call("write_file", {"path": "new.txt", "content": "x\n"}, "w")
    empty = call("agree_first", {"way": "plan", "plan": " "}, "a")
    client, _model = make_client([step(write, empty), text("Done.")])
    cid, run_id = begin(client, project_dir, content="write it", mode="full_access")
    snap = wait_run(client, cid, run_id)
    assert [status for status, _result in said_by(snap)] == ["failed"]
    assert [status for status, _result in said_by(snap, "write_file")] == ["succeeded"]
    assert (project_dir / "new.txt").exists()


@pytest.mark.parametrize("mode", ["full_auto", "full_access"])
def test_agree_first_itself_holds_a_clis_own_write(copilot_native, wait_run, project_dir, mode):  # noqa: F811
    before = hello(project_dir)
    write = {"write": "hello.py", "content": "x\n"}
    client, provider = copilot_native(
        [{"koloni": "agree_first", "args": CARD}, write, {"say": "x"}]
    )
    cid, run_id = copilot_start(client, project_dir, provider, mode=mode)
    snap = wait_run(client, cid, run_id)
    assert said_by(snap) == [("succeeded", ON_ITS_CARD)]
    assert [one["kind"] for one in copilot_native.record()["answers"]] == ["hook"]
    assert HELD in str(copilot_native.record()["answers"])
    assert hello(project_dir) == before


@pytest.fixture
def every_plan_waits(monkeypatch):
    """Every answer's plan waits: a stand-in that cannot call agree_first itself is held as if."""

    class Every(set):
        def __contains__(self, _run_id):
            return True

    monkeypatch.setattr(
        PlanningMixin, "_planning_init", lambda self: setattr(self, "_plan_waits", Every())
    )


@pytest.mark.usefixtures("every_plan_waits")
@pytest.mark.parametrize("mode", ["full_auto", "full_access"])
def test_a_claude_codes_own_write_is_refused_while_its_plan_waits(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
    mode,
):
    before = hello(project_dir)
    client, provider, _default = claude_app([WRITE, {"say": "On its card."}])
    cid, run_id = start(client, project_dir, provider, mode=mode)
    wait_run(client, cid, run_id)
    assert hooked(claude_app) == ["deny"] and HELD in reasons(claude_app)[0]
    assert hello(project_dir) == before


@pytest.mark.usefixtures("every_plan_waits")
@pytest.mark.parametrize("mode", ["full_auto", "full_access"])
def test_agys_own_write_is_refused_while_its_plan_waits(hooked_app, wait_run, project_dir, mode):  # noqa: F811
    client, provider = hooked_app([write_file("a.txt", "x"), {"say": "On its card."}])
    cid, run_id = start(client, project_dir, provider, mode=mode)
    snap = wait_run(client, cid, run_id)
    assert decisions(hooked_app) == ["deny"] and snap["file_changes"] == []
    assert not (project_dir / "a.txt").exists()


def test_codexs_own_steps_are_refused_at_full_access(native_app, wait_run, project_dir):  # noqa: F811
    """At Full auto it asks KOLONİ nothing (docs/use/plan-first.md says so)."""
    before = hello(project_dir)
    card = {"koloni": "agree_first", "args": CARD}
    steps = [{"write": "hello.py", "content": "x"}, {"run": "echo x", "touches": {"ran.txt": "x"}}]
    client, provider, _ = native_app([card, *steps, {"say": "On its card."}])
    cid, run_id = start(client, project_dir, provider, mode="full_access")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["plan"]["status"] == "proposed", snap["runs"][0]
    assert answers(native_app)[1:] == [(PATCH, DECLINE), (RUN, DECLINE)]  # (first: agree_first)
    assert hello(project_dir) == before and not (project_dir / "ran.txt").exists()


def test_a_long_plan_is_approved_with_a_step_left_out(make_client, wait_run, project_dir):
    client, _model = make_client([step(call("agree_first", CARD, "a")), text("Ok."), text("Done.")])
    cid, run_id = begin(client, project_dir)
    wait_run(client, cid, run_id)
    told = (
        f"{PLAN}\n\n{'x' * 20_000}\n\nDo not do these steps - the user left them out:\n- 2. Test it"
    )
    done = client.post(f"/api/runs/{run_id}/plan/approve", json={"text": told}, headers=OWN)
    assert done.status_code == 200, done.text
    work = done.json()["run_id"]
    snap = wait_run(client, cid, work)
    (sent,) = [m for m in snap["messages"] if m["run_id"] == work and m["role"] == "user"]
    assert sent["content"].startswith(PLAN_GO) and sent["content"].endswith(told)
