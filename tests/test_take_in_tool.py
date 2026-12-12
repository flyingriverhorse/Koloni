"""0.1.14: an agent's finished work waits for the Orchestrator, which takes it in through take_in -
every Orchestrator, whatever its provider, in a plain chat turn the user started (the suite's own
"openai_compat" stand-in here; `test_take_in_review` has each CLI kind)."""

import re

import pytest

from app.agent import take_in_texts
from app.agent.take_in_texts import (
    ALREADY_IN,
    FILES_ONE,
    IN_COPY,
    MAY_FULL_AUTO,
    MAY_IF_ASKED,
    NOTHING_WAITS,
    TAKE_IN_SCHEMA,
    TAKEN,
    TAKEN_EARLIER,
    TAKEN_ON_REASON,
    WAITING_HEAD,
    WAITING_LINE,
    WAITS,
    WAITS_FACTS,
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
TAIL_OF = WAITS_FACTS.split("{name}")[1].split(" - ")[0]  # "'s work is not in the project"


def plain(said: str) -> str:
    """What the Orchestrator was told, each piece's handle ("Coder #3f2a91") left out."""
    return re.sub(r" #[0-9a-f]{6}(?='s )", "", said)


WAITS_HEAD, WAITS_TAIL = WAITS.split("{why}")
CODER = [step(edit("two", "TWO-agent")), text("Done: changed lines.txt.")]
SPAWN = step(call("spawn_agent", {"role": "Coder", "task": "change line two"}, "s"))


def facts(clause, files=FILES_ONE, place=IN_COPY, tests="none", clashes="none"):
    return WAITS_FACTS.format(
        name="Coder", files=files, place=place, tests=tests, clashes=clashes, may=clause
    )


def taken(name="Coder", files=FILES_ONE, earlier=False):
    return (TAKEN_EARLIER if earlier else TAKEN).format(name=name, files=files)


def take(agent="Coder", said=None, id="t", although=None):
    words = {"said": said, "although": although}
    return step(call("take_in", {"agent": agent, **{k: v for k, v in words.items() if v}}, id))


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


def test_the_suites_own_orchestrator_is_offered_take_in_and_nothing_goes_in_by_itself(
    make_client, wait_run, project_dir
):
    """0.1.14 (the owner): every Orchestrator, not one family - the suite's "openai_compat" too."""
    client, _cid, snap = run(make_client, project_dir, wait_run, [SPAWN, text("ready")])
    assert merges(snap) == ["kept"]
    assert lines(project_dir)[1] == "two"
    assert "take_in" in offered(model_of(client))


# --- the work waits, the Orchestrator takes it in -----------------------------------------


def test_at_full_auto_the_work_waits_with_its_facts_and_take_in_puts_it_in(
    make_client, wait_run, project_dir
):
    client, _cid, snap = run(
        make_client, project_dir, wait_run, [SPAWN, take(said="ok, take it"), text("done")]
    )
    model = model_of(client)
    assert TAKE_IN_SCHEMA["function"]["name"] in offered(model)
    said = result_of(model, "s")
    assert facts(MAY_FULL_AUTO) in plain(said)
    assert result_of(model, "t") == taken()
    assert lines(project_dir)[1] == "TWO-agent"
    (merge,) = snap["merges"]
    assert merge["status"] == "applied"
    assert merge["taken"] == {"waits": False, "by": "orchestrator", "said": "ok, take it"}


def test_left_alone_the_turn_ends_the_work_waits_on_its_card_and_the_next_turn_lists_it(
    make_client, wait_run, project_dir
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
    (merge,) = snap["merges"]
    line = WAITING_LINE.format(
        name=f"Coder #{merge['id'][:6]}",
        task="change line two",
        files=FILES_ONE,
        place=IN_COPY,
        tests="none",
        clashes="none",
        may=MAY_IF_ASKED,
    )
    assert line in system


def test_a_later_turns_take_in_closes_the_standing_card_as_answered(
    make_client, wait_run, project_dir
):
    client, cid, _snap = run(make_client, project_dir, wait_run, [SPAWN, text("ready")])
    model = model_of(client)
    model.by_agent["Lead"] += [take(said="tamam, al", id="t2"), text("in")]
    snap = again(client, cid, "tamam, al", wait_run)
    assert result_of(model, "t2") == taken(earlier=True)
    assert lines(project_dir)[1] == "TWO-agent"
    (merge,) = snap["merges"]  # the standing card itself, not a second one
    assert merge["status"] == "applied"
    assert merge["taken"]["by"] == "orchestrator" and merge["taken"]["said"] == "tamam, al"


def test_at_ask_a_later_turns_take_in_goes_in_where_the_family_has_gate_b(
    make_client, wait_run, project_dir
):
    client, cid, _snap = run(
        make_client, project_dir, wait_run, [SPAWN, text("ready")], permission_mode="ask"
    )
    model = model_of(client)
    model.by_agent["Lead"] += [take(said="ok, put it in", id="t2"), text("in")]
    again(client, cid, "ok, put it in", wait_run)
    assert result_of(model, "t2") == taken(earlier=True)
    assert lines(project_dir)[1] == "TWO-agent"


@needs_git
def test_a_clash_with_the_users_own_change_waits_with_its_reason(
    make_client, wait_run, project_dir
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


def test_a_steering_file_waits(make_client, wait_run, project_dir):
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
    make_client, wait_run, project_dir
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


def test_two_agents_are_each_taken_in_on_their_own(make_client, wait_run, project_dir):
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
    make_client, wait_run, project_dir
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
    assert "quoting words it gave as yours" in row["what"]


def test_undo_turn_after_taken_takes_it_out_again(make_client, wait_run, project_dir):
    client, cid, snap = run(make_client, project_dir, wait_run, [SPAWN, take(), text("in")])
    assert lines(project_dir)[1] == "TWO-agent"
    run_id = snap["runs"][0]["id"]
    assert client.post(f"/api/runs/{run_id}/undo").status_code == 200
    assert lines(project_dir) == LINES.split("\n")[:-1]


def test_told_to_go_on_its_work_waits_again_and_nothing_goes_in_behind_the_model(
    make_client, wait_run, project_dir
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
    assert FACTS_OF in plain(result_of(model, "m"))
    assert lines(project_dir)[1:3] == ["two", "three"]
    assert merges(snap) == ["discarded", "kept"]  # (withdrawn as it went on, kept as it ended)


def test_a_stop_while_work_waits_keeps_it_on_its_card(make_client, wait_run, project_dir):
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
        later_when=TAIL_OF,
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
    run_id = client.post(
        f"/api/conversations/{cid}/messages", json={"content": "go"}, headers=OWN
    ).json()["run"]["id"]
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert lines(project_dir)[1] == "two"
    assert merges(snap) == ["kept"]
    told = [plain(m["content"] or "") for m in snap["messages"]]
    told += [plain(t["result"] or "") for t in snap["tool_calls"]]
    told = [one for one in told if FACTS_OF in one]
    assert any(MAY_FULL_AUTO in one for one in told), told


# --- gate C: the user's up-front word (the same turn below Full auto, or red work) ----------


def test_with_gate_c_at_ask_the_same_turn_take_in_goes_in_on_the_users_word(
    make_client, wait_run, project_dir
):
    client, _cid, snap = run(
        make_client,
        project_dir,
        wait_run,
        [SPAWN, take(said="and put it in"), text("in")],
        permission_mode="ask",
    )
    model = model_of(client)
    clause = take_in_texts.MAY_IF_SAID.format(level="Ask before changes")
    assert facts(clause) in plain(result_of(model, "s"))
    assert result_of(model, "t") == taken()
    assert lines(project_dir)[1] == "TWO-agent"
    (merge,) = snap["merges"]
    assert merge["status"] == "applied" and merge["taken"]["said"] == "and put it in"


def test_with_gate_c_and_no_such_word_the_model_leaves_it_and_it_waits(
    make_client, wait_run, project_dir
):
    """take_in cannot know whether the user asked: code opens gate C for the family, puts the
    clause in the facts and records `said` as given; leaving the piece is the model's (measured:
    0 wrong on the wait side). Played here as the model that leaves it."""
    client, _cid, snap = run(
        make_client, project_dir, wait_run, [SPAWN, text("ready for you")], permission_mode="ask"
    )
    clause = take_in_texts.MAY_IF_SAID.format(level="Ask before changes")
    assert facts(clause) in plain(result_of(model_of(client), "s"))
    assert lines(project_dir)[1] == "two"
    assert merges(snap) == ["kept"]


RED = [step(edit("two", "TWO-agent")), own_test("NEVER-THERE"), text("Done.")]
REASON = "the failing test asks for the old line two, which the user asked to change"


def red_facts(clause: str) -> str:
    """Red work's facts: the level's clause, then the fact beside it (`take_in_gates.clause`)."""
    fact = take_in_texts.TESTS_FACT.format(tests="failed")
    return facts(f"{clause} {fact}", files="2 files", tests="failed")


def test_red_work_needs_a_reason_and_takes_none_without_it(make_client, wait_run, project_dir):
    """Full auto, the Coder's own test failed: the facts say the level's clause and the fact; a
    take_in with no reason takes nothing and says the fact - every time: KOLONİ keeps no memory
    of the first call."""
    lead = [SPAWN, take(id="t"), take(id="t2", although="  "), text("it waits")]
    client, _cid, snap = run(
        make_client, project_dir, wait_run, lead, coder=RED, project=root_runs()
    )
    model = model_of(client)
    assert red_facts(MAY_FULL_AUTO) in plain(result_of(model, "s"))
    for one in ("t", "t2"):
        assert result_of(model, one) == take_in_texts.NEEDS_WHY.format(tests="failed")
    assert lines(project_dir)[1] == "two" and merges(snap) == ["kept"]


def test_red_work_taken_in_with_a_reason_records_it_on_the_card(make_client, wait_run, project_dir):
    lead = [SPAWN, take(although=REASON), text("in")]
    client, _cid, snap = run(
        make_client, project_dir, wait_run, lead, coder=RED, project=root_runs()
    )
    fact = TAKEN_ON_REASON.format(fact="its own tests failed")
    assert result_of(model_of(client), "t") == taken(files="2 files") + fact
    assert lines(project_dir)[1] == "TWO-agent"
    (merge,) = snap["merges"]
    assert merge["taken"] == {
        "waits": False,
        "by": "orchestrator",
        "said": None,
        "tests": "failed",
        "although": REASON,
    }
    assert merge["check"]["state"] == "failed"  # (taken in, still red: the card's own fact)
    pid = snap["conversation"]["project_id"]
    rows = client.get(f"/api/projects/{pid}/decisions").json()["rows"]
    (row,) = [one for one in rows if one["kind"] == "take_in"]
    assert row["what"] == (
        "Took Coder's work into the project (2 files) although its own tests failed - on its own "
        "judgement"
    )
    assert row["why"] == REASON
    with client.app.state.session_factory() as session:  # (red work moves no test count)
        from app.db.models import Project

        assert not session.get_one(Project, pid).tests_green


def test_below_full_auto_red_work_still_reads_the_users_word_clause(
    make_client, wait_run, project_dir
):
    """Red work is no easier than green: at Ask its facts hold the same clause as green work's -
    the user's up-front word - and the fact beside it; never Full auto's."""
    client, _cid, snap = run(
        make_client,
        project_dir,
        wait_run,
        [SPAWN, text("it waits")],
        coder=RED,
        project=root_runs(),
        permission_mode="ask",
    )
    told = plain(result_of(model_of(client), "s"))
    clause = take_in_texts.MAY_IF_SAID.format(level="Ask before changes")
    assert red_facts(clause) in told and MAY_FULL_AUTO not in told
    assert lines(project_dir)[1] == "two" and merges(snap) == ["kept"]


def test_the_clause_of_red_work_is_green_works_and_the_fact():
    from app.agent import take_in_gates

    for level in ("full_auto", "auto_edit", "ask"):
        for same in (True, False):
            green = take_in_gates.clause(level, same, "passed")
            assert take_in_gates.clause(level, same, "none") == green
            for tests in ("failed", "not run: declined on its card", waiting_stale()):
                fact = take_in_texts.TESTS_FACT.format(tests=tests)
                assert take_in_gates.clause(level, same, tests) == f"{green} {fact}"
            root = take_in_gates.clause(level, same, "passed", take_in_texts.ROOT_OF_PART)
            assert (
                root
                == f"{green} {take_in_texts.TESTS_FACT.format(tests=take_in_texts.ROOT_OF_PART)}"
            )
    held = take_in_texts.HELD_THEIRS.format(n=1)
    for why in (
        held,
        take_in_texts.SECRET_THEIRS,
        take_in_texts.PR_THEIRS,
        take_in_texts.WAY_THEIRS,
    ):
        for tests in ("passed", "failed"):
            assert (
                take_in_gates.clause("full_auto", True, tests, why) == take_in_texts.WAITS_FOR_USER
            )


def waiting_stale() -> str:
    from app.agent import waiting

    return waiting.tests_of({"command": "pytest x", "state": "passed", "stale": True})


def test_the_reason_is_masked_like_the_quote(make_client, wait_run, project_dir):
    from app.agent.waiting import SAID_MOST

    key = "sk-ant-api03-" + "A1b2C3d4" * 6
    long = f"the old test is wrong {key} " + "and more " * 80
    lead = [SPAWN, take(although=long), text("in")]
    client, _cid, snap = run(
        make_client, project_dir, wait_run, lead, coder=RED, project=root_runs()
    )
    (merge,) = snap["merges"]
    kept = merge["taken"]["although"]
    assert key not in kept and kept.startswith("the old test is wrong") and len(kept) <= SAID_MOST
    pid = snap["conversation"]["project_id"]
    rows = client.get(f"/api/projects/{pid}/decisions").json()["rows"]
    (row,) = [one for one in rows if one["kind"] == "take_in"]
    assert key not in (row["why"] or "") and row["why"].startswith("the old test is wrong")


def test_a_secret_card_stays_the_users_whatever_the_reason(
    monkeypatch, make_client, wait_run, project_dir
):
    """Red work with a file that holds a secret given this turn: a reason never opens it - the
    closure is said first, and no reason is asked for."""
    from app.agent import merge
    from app.agent.words import SECRET_NOT_SHOWN
    from tests.test_claim_scenarios import write

    secret = "made-up-turn-value-5150"
    forms = [secret.encode("utf-8"), secret.encode("utf-16-le")]
    monkeypatch.setattr(merge, "_secret_forms", lambda *_args, **_more: forms)
    coder = [step(write("key.txt", f"K={secret}\n", "w")), *RED]
    lead = [SPAWN, take(id="t"), take(id="t2", although=REASON), text("it waits")]
    client, _cid, snap = run(
        make_client, project_dir, wait_run, lead, coder=coder, project=root_runs()
    )
    model = model_of(client)
    for one in ("t", "t2"):
        assert result_of(model, one) == WAITS.format(why=SECRET_NOT_SHOWN), result_of(model, one)
    assert lines(project_dir)[1] == "two" and not (project_dir / "key.txt").exists()
    assert merges(snap) == ["kept"]


@needs_git
@pytest.mark.parametrize("closed", ["steering", "clash"])
def test_red_work_with_a_steering_file_or_a_clash_waits_whatever_the_reason(
    closed, make_client, wait_run, project_dir
):
    """A reason opens only the tests' fact: a steering file, or a clash with the user's own change,
    keeps red work on its card all the same - said first, no reason asked for."""
    from tests.conftest import Gate
    from tests.test_claim_scenarios import write

    held = Gate()
    first = [step(write("AGENTS.md", "always do X\n", "w"))] if closed == "steering" else []
    coder = [*first, *RED[:-1], held.step(text("Done."))]
    lead = [SPAWN, take(id="t"), take(id="t2", although=REASON), text("it waits")]
    client, _pid, cid, run_id = start(
        make_client, project_dir, coder, lead=lead, project=root_runs()
    )
    held.wait_partial()
    if closed == "clash":
        meanwhile(project_dir, "two", "TWO-user")
    held.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    model = model_of(client)
    where = "AGENTS.md: " if closed == "steering" else "lines.txt: "
    for one in ("t", "t2"):
        answer = result_of(model, one)
        assert answer.startswith(f"{WAITS_HEAD}{where}") and answer.endswith(WAITS_TAIL), answer
    assert lines(project_dir)[1] == ("TWO-user" if closed == "clash" else "two")
    assert not (project_dir / "AGENTS.md").exists() and merges(snap) == ["kept"]


# --- branches, a secret, and Undo in a later turn ------------------------------------------


def branched(
    make_client, project_dir, lead, coder=CODER, project=None, origin=None, **conversation
):
    """A git project whose Lead opens its Coder on koloni/two; its turn's ids. `origin`: a remote's
    address."""
    from tests.test_take_in_scenarios import git

    (project_dir / "lines.txt").write_bytes(LINES.encode())
    repository(project_dir)
    if origin:
        git(project_dir, "remote", "add", "origin", origin)
    spawn = step(call("spawn_agent", {"role": "Coder", "task": "two", "on_branch": "two"}, "s"))
    return start(
        make_client,
        project_dir,
        coder,
        lead=[spawn, *lead],
        project=project or {"finish_way": "merge"},
        **conversation,
    )


def branch_gone(project_dir):
    from tests.test_take_in_scenarios import git

    return git(project_dir, "branch", "--list", "koloni/two") == ""


def test_a_file_with_a_secret_waits_and_is_not_named(
    monkeypatch, make_client, wait_run, project_dir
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


def test_undo_of_the_later_turn_that_took_a_piece_in(make_client, wait_run, project_dir):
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
    monkeypatch, make_client, wait_run, project_dir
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
