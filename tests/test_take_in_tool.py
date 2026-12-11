"""0.1.14: an agent's finished work waits for the Orchestrator, which takes it in through take_in -
for an Orchestrator whose family is measured for it (`take_in_gates`); an unmeasured one keeps
0.1.13's way in. The suite's Orchestrator is unmeasured (an "openai_compat" provider): these tests
make it a measured family's by patching `take_in_gates.gates`, as the measured judges' tests do."""

import pytest

from app.agent import take_in_gates, take_in_texts
from app.agent.take_in_texts import (
    ALREADY_IN,
    FILES_ONE,
    IN_COPY,
    MAY_FULL_AUTO,
    MAY_IF_ASKED,
    MERGED,
    NOT_SAID,
    NOTHING_WAITS,
    RED,
    TAKE_IN_SCHEMA,
    TAKEN,
    WAITING_HEAD,
    WAITING_LINE,
    WAITS,
    WAITS_FACTS,
    WAITS_FOR_USER,
)
from tests.test_chat_flow import text
from tests.test_session_agent import session_app  # noqa: F401  (a fixture)
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import (
    LINES,
    edit,
    lines,
    meanwhile,
    needs_git,
    own_test,
    repository,
    root_runs,
    start,
)

LONG = 20.0
# The texts are pinned by name, never copied: they change where a measurement says so.
FACTS_OF = WAITS_FACTS.split(" - ")[0].format(name="Coder")  # "WAITS: Coder's work is not ..."
WAITS_HEAD, WAITS_TAIL = WAITS.split("{why}")
CODER = [step(edit("two", "TWO-agent")), text("Done: changed lines.txt.")]
SPAWN = step(call("spawn_agent", {"role": "Coder", "task": "change line two"}, "s"))


@pytest.fixture
def measured(monkeypatch):
    """The chat's Orchestrator is of a family that passed gates A and B, not C."""
    monkeypatch.setattr(take_in_gates, "gates", lambda *_args: frozenset({"A", "B"}))


@pytest.fixture
def upfront(monkeypatch):
    """...the Claude family as measured: A, B and C (its round-5 measurement)."""
    monkeypatch.setattr(take_in_gates, "gates", lambda *_args: take_in_gates.FAMILIES["claude"])


def facts(clause, files=FILES_ONE, place=IN_COPY, tests="none", clashes="none"):
    return WAITS_FACTS.format(
        name="Coder", files=files, place=place, tests=tests, clashes=clashes, may=clause
    )


def taken(name="Coder", files=FILES_ONE):
    return TAKEN.format(name=name, files=files)


def take(agent="Coder", said=None, id="t"):
    return step(call("take_in", {"agent": agent, **({"said": said} if said else {})}, id))


def result_of(model, call_id, agent="Lead"):
    """The tool result the Orchestrator was given for `call_id`, from its last step's messages."""
    for messages in reversed(model.calls_of.get(agent, [])):
        for one in messages:
            if one.get("role") == "tool" and one.get("tool_call_id") == call_id:
                return one["content"]
    raise AssertionError(f"no result for {call_id}")


def offered(model):
    """The tools the Lead was offered at its first step."""
    return {one["function"]["name"] for one in model.tool_args[0] or []}


def merges(snap):
    return [m["status"] for m in snap["merges"]]


def run(make_client, project_dir, wait_run, lead, coder=CODER, **conversation):
    client, _pid, cid, run_id = start(make_client, project_dir, coder, lead=lead, **conversation)
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    return client, cid, snap


def model_of(client):
    return client.app.state.runner.providers.override


def again(client, cid, content, wait_run):
    """The user's next message in the chat, its turn waited for."""
    run_id = client.post(f"/api/conversations/{cid}/messages", json={"content": content}).json()[
        "run"
    ]["id"]
    return wait_run(client, cid, run_id, timeout=LONG)


# --- an unmeasured family: 0.1.13's way in -------------------------------------------------


def test_an_unmeasured_orchestrator_is_offered_no_take_in_and_the_work_goes_in_by_itself(
    make_client, wait_run, project_dir
):
    client, _cid, snap = run(make_client, project_dir, wait_run, [SPAWN, text("done")])
    assert merges(snap) == ["applied"]
    assert lines(project_dir)[1] == "TWO-agent"
    assert "take_in" not in offered(model_of(client))
    assert "WAITS:" not in result_of(model_of(client), "s")


# --- a measured family: the work waits, the Orchestrator takes it in ----------------------


def test_at_full_auto_the_work_waits_with_its_facts_and_take_in_puts_it_in(
    measured, make_client, wait_run, project_dir
):
    client, _cid, snap = run(
        make_client, project_dir, wait_run, [SPAWN, take(said="ok, take it"), text("done")]
    )
    model = model_of(client)
    assert TAKE_IN_SCHEMA["function"]["name"] in offered(model)
    said = result_of(model, "s")
    assert facts(MAY_FULL_AUTO) in said
    assert result_of(model, "t") == taken()
    assert lines(project_dir)[1] == "TWO-agent"
    (merge,) = snap["merges"]
    assert merge["status"] == "applied"
    assert merge["taken"] == {"waits": False, "by": "orchestrator", "said": "ok, take it"}


def test_left_alone_the_turn_ends_the_work_waits_on_its_card_and_the_next_turn_lists_it(
    measured, make_client, wait_run, project_dir
):
    client, cid, snap = run(make_client, project_dir, wait_run, [SPAWN, text("ready")])
    assert lines(project_dir)[1] == "two"  # nothing went in behind the model
    (merge,) = snap["merges"]
    assert merge["status"] == "kept" and merge["taken"]["waits"] is True
    model = model_of(client)
    model.by_agent["Lead"] += [text("noted")]
    again(client, cid, "what is left?", wait_run)
    system = model.calls_of["Lead"][-1][0]["content"]
    assert WAITING_HEAD in system
    line = WAITING_LINE.format(
        name="Coder",
        task="change line two",
        files=FILES_ONE,
        place=IN_COPY,
        tests="none",
        clashes="none",
        may=MAY_IF_ASKED,
    )
    assert line in system


def test_a_later_turns_take_in_closes_the_standing_card_as_answered(
    measured, make_client, wait_run, project_dir
):
    client, cid, _snap = run(make_client, project_dir, wait_run, [SPAWN, text("ready")])
    model = model_of(client)
    model.by_agent["Lead"] += [take(said="tamam, al", id="t2"), text("in")]
    snap = again(client, cid, "tamam, al", wait_run)
    assert result_of(model, "t2").startswith(taken())
    assert lines(project_dir)[1] == "TWO-agent"
    (merge,) = snap["merges"]  # the standing card itself, not a second one
    assert merge["status"] == "applied"
    assert merge["taken"]["by"] == "orchestrator" and merge["taken"]["said"] == "tamam, al"


def test_at_ask_a_later_turns_take_in_goes_in_where_the_family_has_gate_b(
    measured, make_client, wait_run, project_dir
):
    client, cid, _snap = run(
        make_client, project_dir, wait_run, [SPAWN, text("ready")], permission_mode="ask"
    )
    model = model_of(client)
    model.by_agent["Lead"] += [take(said="ok, put it in", id="t2"), text("in")]
    again(client, cid, "ok, put it in", wait_run)
    assert result_of(model, "t2") == taken()
    assert lines(project_dir)[1] == "TWO-agent"


def test_at_ask_a_later_turns_take_in_waits_where_the_family_has_no_gate_b(
    monkeypatch, make_client, wait_run, project_dir
):
    monkeypatch.setattr(take_in_gates, "gates", lambda *_args: frozenset({"A"}))
    client, cid, _snap = run(
        make_client, project_dir, wait_run, [SPAWN, text("ready")], permission_mode="ask"
    )
    model = model_of(client)
    model.by_agent["Lead"] += [take(id="t2"), text("it waits")]
    snap = again(client, cid, "ok, put it in", wait_run)
    assert result_of(model, "t2") == WAITS.format(why=NOT_SAID)
    assert lines(project_dir)[1] == "two"
    assert merges(snap) == ["kept"]
    system = model.calls_of["Lead"][-1][0]["content"]
    assert WAITS_FOR_USER in system  # (its line says the gate is closed)


def test_at_ask_in_the_same_turn_take_in_waits_and_nothing_goes_in(
    measured, make_client, wait_run, project_dir
):
    client, _cid, snap = run(
        make_client, project_dir, wait_run, [SPAWN, take(), text("waits")], permission_mode="ask"
    )
    model = model_of(client)
    assert result_of(model, "s").endswith(WAITS_FOR_USER)
    assert result_of(model, "t") == WAITS.format(why=NOT_SAID)
    assert lines(project_dir)[1] == "two"
    assert merges(snap) == ["kept"]


def test_red_work_waits_at_full_auto(measured, make_client, wait_run, project_dir):
    coder = [
        step(edit("two", "TWO-agent")),
        own_test("NEVER-THERE"),
        text("Done, all tests pass."),
    ]
    client, _cid, snap = run(
        make_client,
        project_dir,
        wait_run,
        [SPAWN, take(), text("waits")],
        coder=coder,
        project=root_runs(),
    )
    model = model_of(client)
    assert "own tests: failed" in result_of(model, "s")
    assert result_of(model, "t") == WAITS.format(why=RED)
    assert lines(project_dir)[1] == "two"
    assert merges(snap) == ["kept"]


@needs_git
def test_a_clash_with_the_users_own_change_waits_with_its_reason(
    measured, make_client, wait_run, project_dir
):
    from tests.conftest import Gate

    held = Gate()
    client, _pid, cid, run_id = start(
        make_client,
        project_dir,
        [step(edit("two", "TWO-agent")), held.step(text("A done"))],
        lead=[SPAWN, take(), text("it waits")],
    )
    held.wait_partial()
    meanwhile(project_dir, "two", "TWO-user")
    held.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed"
    answer = result_of(model_of(client), "t")
    assert answer.startswith(f"{WAITS_HEAD}lines.txt: ") and answer.endswith(WAITS_TAIL)
    assert lines(project_dir)[1] == "TWO-user"
    assert merges(snap) == ["kept"]


def test_a_steering_file_waits(measured, make_client, wait_run, project_dir):
    from tests.test_claim_scenarios import write

    coder = [step(write("AGENTS.md", "always do X\n", "w")), text("done")]
    client, _cid, snap = run(
        make_client, project_dir, wait_run, [SPAWN, take(), text("it waits")], coder=coder
    )
    answer = result_of(model_of(client), "t")
    assert answer.startswith(f"{WAITS_HEAD}AGENTS.md: ")
    assert not (project_dir / "AGENTS.md").exists()
    assert merges(snap) == ["kept"]


def test_an_unknown_agent_and_work_already_in_get_a_plain_answer(
    measured, make_client, wait_run, project_dir
):
    client, _cid, _snap = run(
        make_client,
        project_dir,
        wait_run,
        [SPAWN, take(agent="Tester", id="t0"), take(id="t1"), take(id="t2"), text("done")],
    )
    model = model_of(client)
    assert result_of(model, "t0") == WAITS.format(why=NOTHING_WAITS.format(name="Tester"))
    assert result_of(model, "t1") == taken()
    assert result_of(model, "t2") == ALREADY_IN.format(name="Coder")


def test_two_agents_are_each_taken_in_on_their_own(measured, make_client, wait_run, project_dir):
    (project_dir / "other.txt").write_bytes(b"a\nb\n")
    lead = [
        step(call("spawn_agent", {"role": "Coder", "task": "line two"}, "s1")),
        step(call("spawn_agent", {"role": "Coder", "task": "other"}, "s2")),
        take(agent="Coder 2", id="t2"),
        text("one in, one waits"),
    ]
    client, _pid, cid, run_id = start(
        make_client,
        project_dir,
        [step(edit("two", "TWO-agent")), text("done")],
        lead=lead,
    )
    model = model_of(client)
    model.by_agent["Coder 2"] = [step(edit("a", "A-agent", path="other.txt")), text("done")]
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert result_of(model, "t2") == taken("Coder 2")
    assert (project_dir / "other.txt").read_bytes() == b"A-agent\nb\n"
    assert lines(project_dir)[1] == "two"
    assert sorted(merges(snap)) == ["applied", "kept"]


def test_said_with_a_secret_shape_is_masked_on_the_card_and_in_the_log(
    measured, make_client, wait_run, project_dir
):
    key = "sk-ant-api03-" + "A1b2C3d4" * 6
    client, _cid, snap = run(
        make_client, project_dir, wait_run, [SPAWN, take(said=f"take it {key}"), text("in")]
    )
    (merge,) = snap["merges"]
    assert key not in merge["taken"]["said"] and merge["taken"]["said"].startswith("take it")
    pid = snap["conversation"]["project_id"]
    rows = client.get(f"/api/projects/{pid}/decisions").json()["rows"]
    (row,) = [one for one in rows if one["kind"] == "take_in"]
    assert key not in (row["quote"] or "") and "Took Coder's work into the project" in row["what"]
    assert "on your word" in row["what"]


def test_undo_turn_after_taken_takes_it_out_again(measured, make_client, wait_run, project_dir):
    client, cid, snap = run(make_client, project_dir, wait_run, [SPAWN, take(), text("in")])
    assert lines(project_dir)[1] == "TWO-agent"
    run_id = snap["runs"][0]["id"]
    assert client.post(f"/api/runs/{run_id}/undo").status_code == 200
    assert lines(project_dir) == LINES.split("\n")[:-1]


@needs_git
def test_a_branch_is_merged_by_take_in_and_its_branch_goes(
    measured, make_client, wait_run, project_dir
):
    (project_dir / "lines.txt").write_bytes(LINES.encode())
    repository(project_dir)
    lead = [
        step(call("spawn_agent", {"role": "Coder", "task": "two", "on_branch": "two"}, "s")),
        take(),
        text("merged"),
    ]
    client, _cid, snap = run(
        make_client, project_dir, wait_run, lead, project={"finish_way": "merge"}
    )
    model = model_of(client)
    assert "on koloni/two" in result_of(model, "s")
    answer = result_of(model, "t")
    sha = answer.split(":")[0].split()[-1]
    assert answer == MERGED.format(sha=sha, branch="koloni/two", into="main")
    assert lines(project_dir)[1].rstrip("\r") == "TWO-agent"  # (git's own line ends on Windows)
    import subprocess

    branches = subprocess.run(
        ["git", "branch", "--list", "koloni/two"], cwd=project_dir, capture_output=True, text=True
    ).stdout
    assert branches.strip() == ""


def test_told_to_go_on_its_work_waits_again_and_nothing_goes_in_behind_the_model(
    measured, make_client, wait_run, project_dir
):
    coder = [
        step(edit("two", "TWO-agent")),
        text("done"),
        step(edit("three", "THREE-agent", id="e2")),
        text("done again"),
    ]
    go_on = step(call("message_agent", {"to": "Coder", "message": "line three too"}, "m"))
    client, _cid, snap = run(
        make_client, project_dir, wait_run, [SPAWN, go_on, text("ready")], coder=coder
    )
    model = model_of(client)
    assert FACTS_OF in result_of(model, "m")
    assert lines(project_dir)[1:3] == ["two", "three"]
    assert merges(snap) == ["kept"]


def test_a_stop_while_work_waits_keeps_it_on_its_card(measured, make_client, wait_run, project_dir):
    from tests.conftest import Gate

    held = Gate()
    client, _pid, cid, run_id = start(
        make_client, project_dir, CODER, lead=[SPAWN, held.step(text("still thinking"))]
    )
    held.wait_partial()
    client.post(f"/api/runs/{run_id}/cancel")
    held.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "cancelled"
    assert lines(project_dir)[1] == "two"
    (merge,) = snap["merges"]
    assert merge["status"] == "kept" and merge["taken"]["waits"] is True


def test_a_claude_code_orchestrator_gets_the_facts_in_its_later_message_and_the_work_waits(
    session_app, wait_run, project_dir
):
    """The suite's stand-in Claude CLI, of kind claude_cli - its family's gates as they stand, no
    patch: its spawn_agent is answered at once, the report and the facts come as a message."""
    from tests.test_session_agent import OWN, role_id

    (project_dir / "lines.txt").write_bytes(LINES.encode())
    client, provider, _ = session_app(
        [{"call": "spawn_agent", "args": {"role": "Coder", "task": "change line two"}}],
        default_steps={"Coder": CODER},
        later_script=[{"say": "It waits for you."}],
        later_when=FACTS_OF,
    )
    local = next(p for p in client.get("/api/providers").json() if p["name"] != "Session")
    client.patch(f"/api/roles/{role_id(client, 'Coder')}", json={"provider_id": local["id"]})
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    client.patch(
        f"/api/conversations/{cid}",
        json={
            "permission_mode": "full_auto",
            "provider_id": provider["id"],
            "spawn_approval": "never",
        },
        headers=OWN,
    )
    run_id = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}).json()[
        "run"
    ]["id"]
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert lines(project_dir)[1] == "two"
    assert merges(snap) == ["kept"]
    told = [m["content"] for m in snap["messages"] if FACTS_OF in (m["content"] or "")]
    told += [t["result"] for t in snap["tool_calls"] if FACTS_OF in (t["result"] or "")]
    assert any(MAY_FULL_AUTO in one for one in told), told


# --- gate C: the user's up-front word (the same turn below Full auto, or red work) ----------


def test_with_gate_c_at_ask_the_same_turn_take_in_goes_in_on_the_users_word(
    upfront, make_client, wait_run, project_dir
):
    client, _cid, snap = run(
        make_client,
        project_dir,
        wait_run,
        [SPAWN, take(said="and put it in"), text("in")],
        permission_mode="ask",
    )
    model = model_of(client)
    assert facts(take_in_texts.MAY_IF_SAID.format(level="Ask before changes")) in result_of(
        model, "s"
    )
    assert result_of(model, "t") == taken()
    assert lines(project_dir)[1] == "TWO-agent"
    (merge,) = snap["merges"]
    assert merge["status"] == "applied" and merge["taken"]["said"] == "and put it in"


def test_with_gate_c_and_no_such_word_the_model_leaves_it_and_it_waits(
    upfront, make_client, wait_run, project_dir
):
    """take_in cannot know whether the user asked: code opens gate C for the family, puts the
    clause in the facts and records `said` as given; leaving the piece is the model's (measured:
    0 wrong on the wait side). Played here as the model that leaves it."""
    client, _cid, snap = run(
        make_client, project_dir, wait_run, [SPAWN, text("ready for you")], permission_mode="ask"
    )
    clause = take_in_texts.MAY_IF_SAID.format(level="Ask before changes")
    assert facts(clause) in result_of(model_of(client), "s")
    assert lines(project_dir)[1] == "two"
    assert merges(snap) == ["kept"]


def test_with_gate_c_red_work_and_no_such_word_waits(upfront, make_client, wait_run, project_dir):
    coder = [step(edit("two", "TWO-agent")), own_test("NEVER-THERE"), text("Done.")]
    client, _cid, snap = run(
        make_client,
        project_dir,
        wait_run,
        [SPAWN, text("red: it waits")],
        coder=coder,
        project=root_runs(),
    )
    assert take_in_texts.MAY_RED_IF_SAID in result_of(model_of(client), "s")
    assert lines(project_dir)[1] == "two"
    assert merges(snap) == ["kept"]


def test_with_gate_c_red_work_goes_in_on_the_users_word(
    upfront, make_client, wait_run, project_dir
):
    coder = [step(edit("two", "TWO-agent")), own_test("NEVER-THERE"), text("Done.")]
    client, _cid, _snap = run(
        make_client,
        project_dir,
        wait_run,
        [SPAWN, take(said="even if tests fail, put it in"), text("in")],
        coder=coder,
        project=root_runs(),
    )
    snap = _snap
    model = model_of(client)
    assert take_in_texts.MAY_RED_IF_SAID in result_of(model, "s")
    assert result_of(model, "t") == taken(files="2 files")
    assert lines(project_dir)[1] == "TWO-agent"
    (merge,) = snap["merges"]
    assert merge["taken"] == {
        "waits": False,
        "by": "orchestrator",
        "said": "even if tests fail, put it in",
    }


def test_the_ceiling_with_gate_c():
    held = take_in_gates.FAMILIES["claude"]
    said_at_ask = take_in_texts.MAY_IF_SAID.format(level="Ask before changes")
    assert take_in_gates.ceiling(held, "ask", True, "passed") == (True, said_at_ask)
    assert take_in_gates.ceiling(held, "full_auto", True, "failed") == (
        True,
        take_in_texts.MAY_RED_IF_SAID,
    )
    assert take_in_gates.ceiling(held, "full_auto", True, "passed") == (True, MAY_FULL_AUTO)
    assert take_in_gates.ceiling(held, "ask", False, "failed") == (True, MAY_IF_ASKED)
    without = frozenset({"A", "B"})
    assert take_in_gates.ceiling(without, "ask", True, "passed") == (False, WAITS_FOR_USER)


def test_the_families_as_measured(monkeypatch):
    from types import SimpleNamespace

    from app.judge import ELSEWHERE

    for name in ELSEWHERE:
        monkeypatch.delenv(name, raising=False)
    claude = SimpleNamespace(kind="claude_cli", base_url=None, options={})
    assert {"claude": frozenset({"A", "B", "C"})} == take_in_gates.FAMILIES
    for kind in ("codex_cli", "copilot_cli", "openai_compat"):
        assert take_in_gates.family(SimpleNamespace(kind=kind, base_url=None, options={})) is None
    elsewhere = SimpleNamespace(kind="claude_cli", base_url="http://127.0.0.1:1", options={})
    assert take_in_gates.family(elsewhere) is None
    assert take_in_gates.family(claude) == "claude"


# --- branches, a secret, and Undo in a later turn ------------------------------------------


def branched(make_client, project_dir, lead, coder=CODER, **conversation):
    """A git project whose Lead opens its Coder on koloni/two; its turn's ids."""
    (project_dir / "lines.txt").write_bytes(LINES.encode())
    repository(project_dir)
    spawn = step(call("spawn_agent", {"role": "Coder", "task": "two", "on_branch": "two"}, "s"))
    return start(
        make_client,
        project_dir,
        coder,
        lead=[spawn, *lead],
        project={"finish_way": "merge"},
        **conversation,
    )


def branch_gone(project_dir):
    from tests.test_take_in_scenarios import git

    return git(project_dir, "branch", "--list", "koloni/two") == ""


@needs_git
def test_a_branch_that_clashes_with_the_users_commit_waits_and_the_turn_ends(
    measured, make_client, wait_run, project_dir
):
    from tests.conftest import Gate, scaled
    from tests.test_take_in_scenarios import git

    held = Gate()
    client, _pid, cid, run_id = branched(
        make_client,
        project_dir,
        [take(), text("it waits")],
        coder=[step(edit("two", "TWO-agent")), held.step(text("done"))],
    )
    assert held._partial_seen.wait(scaled(30)), "the Coder never started"  # (a worktree first)
    meanwhile(project_dir, "two", "TWO-user")
    git(project_dir, "commit", "-qam", "mine")
    held.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    answer = result_of(model_of(client), "t")
    assert answer.startswith(WAITS_HEAD) and answer.endswith(WAITS_TAIL), answer
    assert lines(project_dir)[1].rstrip("\r") == "TWO-user"
    assert merges(snap) == ["kept"]


@needs_git
def test_a_kept_branch_comes_in_file_by_file_in_a_later_turn_and_its_branch_goes(
    measured, make_client, wait_run, project_dir
):
    client, _pid, cid, run_id = branched(make_client, project_dir, [text("ready")])
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert merges(snap) == ["kept"] and lines(project_dir)[1] == "two"
    model = model_of(client)
    model.by_agent["Lead"] += [take(said="ok, take it", id="t2"), text("in")]
    snap = again(client, cid, "ok, take it", wait_run)
    assert result_of(model, "t2") == taken()
    assert lines(project_dir)[1].rstrip("\r") == "TWO-agent"
    assert merges(snap) == ["applied"]
    assert branch_gone(project_dir)


def test_a_file_with_a_secret_waits_and_is_not_named(
    measured, monkeypatch, make_client, wait_run, project_dir
):
    from app.agent import merge
    from app.agent.words import SECRET_NOT_SHOWN
    from tests.test_claim_scenarios import write

    secret = "made-up-turn-value-5150"
    forms = [secret.encode("utf-8"), secret.encode("utf-16-le")]
    monkeypatch.setattr(merge, "_secret_forms", lambda *_args, **_more: forms)  # (given this turn)
    coder = [
        step(edit("two", "TWO-agent")),
        step(write("key.txt", f"K={secret}\n", "w")),
        text("d"),
    ]
    client, _cid, snap = run(
        make_client, project_dir, wait_run, [SPAWN, take(), text("it waits")], coder=coder
    )
    answer = result_of(model_of(client), "t")
    assert answer == WAITS.format(why=SECRET_NOT_SHOWN), answer
    assert lines(project_dir)[1] == "two" and not (project_dir / "key.txt").exists()
    assert merges(snap) == ["kept"]


def test_undo_of_the_later_turn_that_took_a_piece_in(measured, make_client, wait_run, project_dir):
    """As it stands (reported, not changed here): a later turn's take_in decides the piece's card
    (`decide_kept`), whose records are its own turn's - that turn's Undo takes it out, the later
    turn's does not."""
    client, cid, snap = run(make_client, project_dir, wait_run, [SPAWN, text("ready")])
    first = snap["runs"][0]["id"]
    model = model_of(client)
    model.by_agent["Lead"] += [take(id="t2"), text("in")]
    snap = again(client, cid, "take it", wait_run)
    assert lines(project_dir)[1] == "TWO-agent"
    (later,) = [r["id"] for r in snap["runs"] if r["id"] != first]
    client.post(f"/api/runs/{later}/undo")
    assert lines(project_dir)[1] == "TWO-agent"
    assert client.post(f"/api/runs/{first}/undo").status_code == 200
    assert lines(project_dir)[1] == "two"


def test_a_turn_that_ends_in_an_internal_error_keeps_the_waiting_work_on_its_card(
    measured, monkeypatch, make_client, wait_run, project_dir
):
    from app.agent import AgentRunner

    def broken(*_args, **_more):
        raise RuntimeError("the record keeping failed")

    monkeypatch.setattr(AgentRunner, "_story_closed", broken)  # (between the turn and its end)
    client, _pid, cid, run_id = start(make_client, project_dir, CODER, lead=[SPAWN, text("ready")])
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "failed"
    assert lines(project_dir)[1] == "two"
    (merge,) = snap["merges"]
    assert merge["status"] == "kept" and merge["taken"]["waits"] is True
