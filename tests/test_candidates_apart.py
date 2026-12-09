"""Candidates work apart (seen live: a third candidate read a sibling's note "scored 100", did
nothing and asked the Lead to use that result). A candidate of a step - or a helper it opened - is
never given what another candidate of the same step, or that one's helper, wrote for others: its
notebook notes (handed at a next step, or read with read_notes), a message, a shared file - in any
round of the step. An earlier step's notes and KOLONİ's round note still reach it; the Lead, and a
team's lead that opened them, read everything. The texts asserted are written out here."""

from sqlalchemy import select

from app.agent import AgentRunner
from app.db.models import Memory
from app.teams import candidates_apart
from tests.conftest import Gate, scaled
from tests.test_candidates_chat import chat, sent, ways
from tests.test_candidates_contract import todo_ended, todo_turn
from tests.test_candidates_led_scenarios import MORE, WISH, led, plain, through
from tests.test_chat_flow import text
from tests.test_claim_scenarios import write
from tests.test_kept_candidates import Phased
from tests.test_kept_candidates import sent as kept_sent
from tests.test_kept_candidates_record import lead_chat, picked
from tests.test_parallel import until
from tests.test_recipe_evolve_rounds import rounds
from tests.test_recipe_evolve_scenarios import MEASURE, ONE, TWO, started
from tests.test_recipe_run_scenarios import row
from tests.test_recipes_scenarios import graph
from tests.test_recipes_scenarios import step as part
from tests.test_spawn import begin, call, spawn, step

EARLIER = "EARLIER: a.py is the file to change"
SIBLING = "SIBLING: scored 100 with python measure.py; pytest passed 5"
# What a candidate's post_note answers where only the Lead reads it among those at work.
NOTED = (
    "noted: 1 other agent at work sees this at its next step, if it takes one. The other "
    "candidates of your step never see it: each works apart. Nobody replies to a note; go on with "
    "your own work."
)
REFUSED = (
    "Coder 2 cannot be messaged by you: it is, or works for, another candidate of your step, and "
    "candidates work apart - none is given another's notes, messages or result. Report to the "
    "agent that opened you instead."
)


def note(words, id):
    return step(call("post_note", {"text": words}, id))


def reads(id):
    return step(call("read_notes", {}, id))


def said_to(model, name):
    """Everything `name` was given, over all its steps."""
    return "\n".join(str(m["content"]) for one in model.calls_of.get(name, []) for m in one)


def tools_of(model, name):
    """The tools `name` was offered at each of its steps, by their names."""
    found = []
    for messages, tools in zip(model.calls, model.tool_args, strict=True):
        named = str(messages[0]["content"]).split("Your name here is ", 1)
        if len(named) > 1 and named[1].split(".", 1)[0] == name:
            found.append({t["function"]["name"]: t["function"] for t in tools or []})
    return found


def result(snap, id):
    (one,) = [t for t in snap["tool_calls"] if t["provider_call_id"] == id]
    return one


def done(id):
    return lambda snap: any(
        t["provider_call_id"] == id and t["status"] == "succeeded" for t in snap["tool_calls"]
    )


def three(held: Gate, lead=None):
    """Coder, Coder 2 and Coder 3: Coder 2 leaves a note; Coder 3's first step is held until the
    test lets it go (after the note), then it reads the notebook."""
    return {
        **({"Lead": lead} if lead else {}),
        "Coder": [step(write("a.py", "x\n", id="w1")), text("built")],
        "Coder 2": [
            note(SIBLING, "n2"),
            step(write("a.py", "a longer one\n", id="w2")),
            text("ok"),
        ],
        "Coder 3": [held.step(step(write("a.py", "xy\n", id="w3"))), reads("r3"), text("built")],
    }


def apart(model, snap):
    """Coder 3 - opened beside Coder 2 and going on after Coder 2's note - and Coder were never
    given it; Coder 2 was told who reads it."""
    assert SIBLING not in said_to(model, "Coder 3"), said_to(model, "Coder 3")
    assert SIBLING not in result(snap, "r3")["result"]
    assert SIBLING not in said_to(model, "Coder")
    assert result(snap, "n2")["result"].startswith("noted: ")
    assert (
        "The other candidates of your step never see it: each works apart."
        in (result(snap, "n2")["result"])
    )


# --- a recipe's step --------------------------------------------------------------------------


def test_a_candidate_never_sees_a_siblings_note_but_an_earlier_steps(
    make_client, wait_run, project_dir
):
    drawn = graph(
        [
            part("look", "Look first", {"role": "Reviewer"}),
            part("build", "Build it", {"candidates": "Coder", "most": 3}),
        ],
        [("start", "look"), ("look", "build"), ("build", "end")],
    )
    held = Gate()
    lead = [
        spawn("Reviewer", "look at it", "s1"),
        step(*(call("spawn_agent", {"role": "Coder", "task": "write a.py"}, i) for i in "abc")),
        reads("lr"),
        text("done"),
    ]
    client, model = make_client(
        {**three(held, lead), "Reviewer": [note(EARLIER, "n0"), text("looked")]}
    )
    cid, run_id = started(client, project_dir, "full_auto", drawn=drawn)
    until(client, cid, done("n2"), timeout=60)
    held.release()
    snap = wait_run(client, cid, run_id, timeout=90)
    assert row(snap)["status"] == "in", row(snap)
    apart(model, snap)
    assert result(snap, "n2")["result"] == NOTED
    # An earlier step's note reaches every candidate.
    assert EARLIER in said_to(model, "Coder 3") and EARLIER in result(snap, "r3")["result"]
    # The Lead reads them all.
    assert EARLIER in result(snap, "lr")["result"] and SIBLING in result(snap, "lr")["result"]


def test_a_candidates_helper_is_heard_by_its_candidate_and_not_by_the_sibling(
    make_client, wait_run, project_dir
):
    held = Gate()
    client, model = make_client(
        {
            "Lead": [TWO, text("done")],
            # (A candidate opens only its step's role: its helper is Coder 3.)
            "Coder": [spawn("Coder", "check a.py", "h1"), step(write("a.py", "x\n")), text("ok")],
            "Coder 3": [note("HELPER: a.py needs a test", "hn"), text("checked")],
            "Coder 2": [
                held.step(step(write("a.py", "a longer one\n", id="w2"))),
                reads("r2"),
                text("built"),
            ],
        }
    )
    cid, run_id = started(client, project_dir, "full_auto", drawn=ONE)
    until(client, cid, done("hn"), timeout=60)
    held.release()
    snap = wait_run(client, cid, run_id, timeout=90)
    assert "HELPER" not in said_to(model, "Coder 2")
    assert "HELPER" not in result(snap, "r2")["result"]
    assert "HELPER: a.py needs a test" in said_to(model, "Coder")


def test_round_two_is_given_the_round_note_and_never_round_ones_own_notes(
    make_client, wait_run, project_dir
):
    """Every round of a step is one: what a next round is given is KOLONİ's round note (each
    candidate's score and first sentence) and the work kept - never a candidate's own notes, nor
    its report as the brief hands on the project's last agents on the work."""
    report = "Wrote a longer a.py. REPORT-REST: the measure scored 100, use mine."
    client, model = make_client(
        {
            "Lead": [TWO, TWO, text("done")],
            "Coder": [step(write("a.py", "x")), text("built")],
            "Coder 2": [note(SIBLING, "n2"), step(write("a.py", "a longer one\n")), text(report)],
            "Coder 3": [reads("r3"), step(write("a.py", "a longer one\nand more\n")), text("ok")],
            "Coder 4": [step(write("a.py", "short")), text("built")],
        }
    )
    cid, run_id = started(client, project_dir, "full_auto", drawn=rounds(most=1))
    snap = wait_run(client, cid, run_id, timeout=90)
    assert row(snap)["status"] == "in", row(snap)
    for name in ("Coder 3", "Coder 4"):
        assert SIBLING not in said_to(model, name), name
        assert "REPORT-REST" not in said_to(model, name), name
        assert "K-evrim round 1 of Tries: Coder 2 on Local went on" in said_to(model, name), name
    assert SIBLING not in result(snap, "r3")["result"]


def test_a_candidate_may_not_message_a_sibling_but_its_opener_and_the_lead_it(
    make_client, wait_run, project_dir
):
    held = Gate()
    client, model = make_client(
        {
            "Lead": [
                TWO,
                text("go on"),  # (its answer to Coder's message, taken while it waits)
                step(call("message_agent", {"to": "Coder 2", "message": "what did you do?"}, "lm")),
                text("done"),
            ],
            "Coder": [
                held.step(
                    step(
                        call("message_agent", {"to": "Coder 2", "message": "I scored 100"}, "m1"),
                        call("agents_at_work", {}, "aw"),
                    )
                ),
                step(call("message_agent", {"to": "Lead", "message": "nearly there"}, "m2")),
                step(write("a.py", "x\n")),
                text("built"),
            ],
            "Coder 2": [step(write("a.py", "a longer one\n")), text("built"), text("wrote a.py")],
        }
    )
    cid, run_id = started(client, project_dir, "full_auto", drawn=ONE)
    until(client, cid, lambda s: {"Coder", "Coder 2"} <= {a["name"] for a in s["agents"]}, 30)
    held.release()
    snap = wait_run(client, cid, run_id, timeout=90)
    refused = result(snap, "m1")
    assert refused["status"] == "failed" and refused["result"].startswith(f"error: {REFUSED}"), (
        refused
    )
    assert "I scored 100" not in said_to(model, "Coder 2")
    assert result(snap, "m2")["status"] == "succeeded", result(snap, "m2")
    # O2 (0.1.12): its work was picked - it takes no more, so the work picked does not change.
    told = result(snap, "lm")
    assert told["status"] == "failed", told["result"]
    assert "Coder 2's work was picked: open a new agent for more" in told["result"]
    # agents_at_work is the Orchestrator's: a candidate has none, before and since.
    assert result(snap, "aw")["status"] == "failed"
    # Whom message_agent says it reaches: never the sibling.
    for offered in tools_of(model, "Coder"):
        if "message_agent" in offered:
            assert "Coder 2" not in offered["message_agent"]["description"]


def test_candidates_of_two_steps_hear_each_other_as_any_agents_do(
    make_client, wait_run, project_dir
):
    """Step A's candidates are not step B's siblings: B's are given A's notes, as of an earlier
    step."""
    drawn = graph(
        [
            part("a", "Try A", {"candidates": "Coder", "most": 2}),
            part("b", "Try B", {"candidates": "Coder", "most": 2}),
        ],
        [("start", "a"), ("a", "b"), ("b", "end")],
    )
    client, model = make_client(
        {
            "Lead": [TWO, TWO, text("done")],
            "Coder": [
                note("STEP A: tried the short way", "na"),
                step(write("a.py", "x")),
                text("ok"),
            ],
            "Coder 2": [step(write("a.py", "a longer one\n")), text("built")],
            "Coder 3": [step(write("a.py", "a longer one\nand more\n")), text("built")],
            "Coder 4": [step(write("a.py", "short")), text("built")],
        }
    )
    cid, run_id = started(client, project_dir, "full_auto", drawn=drawn)
    wait_run(client, cid, run_id, timeout=90)
    for name in ("Coder 3", "Coder 4"):
        assert "STEP A: tried the short way" in said_to(model, name), name


# --- from the chat: /candidates -----------------------------------------------------------------


def test_the_chats_candidates_work_apart(make_client, wait_run, project_dir):
    held = Gate()
    client, model = make_client(three(held, [step(ways(3)), reads("lr"), text("tried")]))
    cid = chat(client, project_dir)
    run_id = sent(client, cid, "/candidates fix it", WISH)
    until(client, cid, done("n2"), timeout=60)
    held.release()
    snap = wait_run(client, cid, run_id, timeout=90)
    apart(model, snap)
    assert SIBLING in result(snap, "lr")["result"]


def test_a_led_teams_candidates_work_apart_and_their_lead_hears_them(
    make_client, wait_run, project_dir
):
    held = Gate()
    shared = call("write_shared", {"path": "web-app/how.md", "text": "scored 100"}, "ws")
    client, model = make_client(
        three(held, [step(ways(3, id="o1")), *MORE])
        | {
            "Web app lead": [step(plain("Coder", "c")), *MORE],
            "Coder": [step(shared), step(write("a.py", "x\n", id="w1")), text("built")],
        }
    )
    cid = led(client, project_dir)
    run_id = sent(client, cid, "/candidates build it", WISH)
    until(client, cid, done("n2"), timeout=60)
    held.release()
    _pick, snap = through(client, cid, run_id, wait_run)
    apart(model, snap)
    assert SIBLING in said_to(model, "Web app lead")
    # A shared file would reach the candidates beside it: a candidate is offered none to write.
    for name in ("Coder", "Coder 2", "Coder 3"):
        offered = tools_of(model, name)
        assert offered and all("write_shared" not in one for one in offered), name
        assert any("read_shared" in one for one in offered), name
    refused = result(snap, "ws")
    assert (
        refused["status"] == "failed" and "a candidate writes no shared file" in refused["result"]
    )
    assert not (project_dir / ".koloni" / "shared" / "web-app" / "how.md").exists()


# --- what a candidate keeps or hands on ---------------------------------------------------------

REAL = "REAL: the measure is python measure.py, run from the project folder"
FACT = "SIBLINGFACT: the measure score of the longer a.py is 100 with python measure.py."
NO_MEMORY = (
    "a candidate keeps nothing in the project's memory: the other candidates of your step would "
    "find it, and candidates work apart - say it in your report"
)


def remember(words, id):
    return step(call("remember", {"text": words, "about": "measure score"}, id))


def test_a_candidate_keeps_nothing_in_the_projects_memory(make_client, wait_run, project_dir):
    """Its note would be found by the candidate beside it (recall), and would retire an earlier
    note on its subject. The Orchestrator's own note, a non-candidate's, is kept as ever."""
    held = Gate()
    client, model = make_client(
        {
            "Lead": [remember(REAL, "lr"), TWO, text("done")],
            "Coder": [remember(FACT, "rm"), step(write("a.py", "x\n")), text("built")],
            "Coder 2": [
                held.step(step(call("recall", {"query": "measure score"}, "rc"))),
                step(write("a.py", "a longer one\n")),
                text("built"),
            ],
        }
    )
    cid, run_id = started(client, project_dir, "full_auto", drawn=ONE)
    until(
        client,
        cid,
        lambda s: any(
            t["provider_call_id"] == "rm" and t["status"] == "failed" for t in s["tool_calls"]
        ),
        timeout=60,
    )
    held.release()
    snap = wait_run(client, cid, run_id, timeout=90)
    assert result(snap, "lr")["status"] == "succeeded", result(snap, "lr")
    refused = result(snap, "rm")
    assert refused["status"] == "failed" and refused["result"] == f"error: {NO_MEMORY}", refused
    assert (
        "SIBLINGFACT" not in result(snap, "rc")["result"] and REAL in result(snap, "rc")["result"]
    )
    with client.app.state.runner._factory() as session:
        kept = {one.text: one.status for one in session.scalars(select(Memory))}
    assert kept == {REAL: "active"}, kept
    for name in ("Coder", "Coder 2"):
        offered = tools_of(model, name)
        assert offered and all("remember" not in one for one in offered), name


SIB_REPORT = """Wrote a.py.

## Findings
- SIBFINDING: a.py has no test | kind: code | role: Coder
"""
REVIEW = """Looked at it.

## Findings
- REVIEWFINDING: a.py is too short | kind: code | role: Coder
"""


def test_a_candidates_helper_is_never_handed_a_siblings_findings(
    make_client, wait_run, project_dir
):
    drawn = graph(
        [
            part("look", "Look first", {"role": "Reviewer"}),
            part("build", "Build it", {"candidates": "Coder", "most": 2}),
        ],
        [("start", "look"), ("look", "build"), ("build", "end")],
    )

    def helper(source, id):
        args = {"role": "Coder", "task": "fix what was found", "findings_from": source}
        return step(call("spawn_agent", args, id))

    held = Gate()
    client, model = make_client(
        {
            "Lead": [spawn("Reviewer", "look at it", "s1"), TWO, text("done")],
            "Reviewer": [text(REVIEW)],
            "Coder": [
                held.step(helper("Coder 2", "f1")),
                helper("Reviewer", "f2"),
                step(write("a.py", "x\n")),
                text("built"),
            ],
            "Coder 2": [step(write("a.py", "a longer one\n")), text(SIB_REPORT)],
            "Coder 3": [text("fixed")],
            "Coder 4": [text("fixed")],
        }
    )
    cid, run_id = started(client, project_dir, "full_auto", drawn=drawn)
    until(
        client,
        cid,
        lambda s: any(a["name"] == "Coder 2" and a["status"] == "completed" for a in s["agents"]),
        timeout=60,
    )
    held.release()
    snap = wait_run(client, cid, run_id, timeout=90)
    refused = result(snap, "f1")
    assert refused["status"] == "failed", refused
    assert refused["result"] == (
        "error: findings_from: Coder 2 is, or works for, another candidate of your step, and "
        "candidates work apart - none is given another's findings"
    )
    assert result(snap, "f2")["status"] == "succeeded", result(snap, "f2")
    helpers = said_to(model, "Coder 3") + said_to(model, "Coder 4")
    assert "REVIEWFINDING" in helpers and "SIBFINDING" not in helpers


def test_the_row_begun_again_in_the_turn_keeps_its_candidates_apart(
    make_client, wait_run, project_dir
):
    """The teams picked again while the candidates work: the new row's record names neither -
    what was seen of them before is kept for the turn."""
    held, after = Gate(), Gate()
    away = step(
        call("spawn_agent", {"role": "Coder", "task": "write a.py", "background": True}, "o1")
    )
    lead = Phased(one=[picked("p1"), away, picked("p2"), after.step(text("done")), text("done")])
    client, model = make_client(
        {
            "Lead": [lead.step() for _ in range(20)],
            "Coder": [note(SIBLING, "n1"), step(write("b.py", "y", id="w1")), text("built")]
            + [text("nothing more")] * 6,
            "Coder 2": [held.step(step(write("a.py", "x" * 30, id="w2"))), reads("r2")]
            + [text("built")]
            + [text("nothing more")] * 6,
        }
    )
    cid = lead_chat(client, project_dir)
    first = kept_sent(client, cid, "build it")
    assert after._partial_seen.wait(scaled(60)), "the Orchestrator never came past its second pick"
    until(client, cid, done("n1"), timeout=60)
    held.release()
    until(client, cid, done("r2"), timeout=60)
    after.release()
    snap = wait_run(client, cid, first, timeout=90)
    assert SIBLING not in result(snap, "r2")["result"]
    assert SIBLING not in said_to(model, "Coder 2")


def test_a_candidate_opened_in_the_reply_that_picks_the_teams_again_is_kept_apart(
    make_client, wait_run, project_dir
):
    """The Orchestrator opens the candidate and picks the teams again in one reply: nothing reads
    the rule between - the step's candidates are kept as they are opened."""
    held, after = Gate(), Gate()
    both = step(
        call("spawn_agent", {"role": "Coder", "task": "write a.py", "background": True}, "o1"),
        call(
            "pick_teams", {"teams": [{"team": "Web app", "recipe": "Try two", "why": "it"}]}, "p2"
        ),
    )
    lead = Phased(one=[picked("p1"), both, after.step(text("done")), text("done")])
    client, model = make_client(
        {
            "Lead": [lead.step() for _ in range(20)],
            "Coder": [note(SIBLING, "n1"), step(write("b.py", "y", id="w1")), text("built")]
            + [text("nothing more")] * 6,
            "Coder 2": [held.step(step(write("a.py", "x" * 30, id="w2"))), reads("r2")]
            + [text("built")]
            + [text("nothing more")] * 6,
        }
    )
    cid = lead_chat(client, project_dir)
    first = kept_sent(client, cid, "build it")
    assert after._partial_seen.wait(scaled(60)), "the Orchestrator never came past its second pick"
    until(client, cid, done("n1"), timeout=60)
    held.release()
    until(client, cid, done("r2"), timeout=60)
    after.release()
    snap = wait_run(client, cid, first, timeout=90)
    assert SIBLING not in result(snap, "r2")["result"]
    assert SIBLING not in said_to(model, "Coder 2")


def test_a_candidate_opened_in_a_failed_ones_place_is_kept_apart(
    make_client, wait_run, project_dir
):
    client, model = make_client(
        {
            "Lead": [TWO, spawn("Coder", "write a.py", "c3"), text("done")],
            "Coder": [RuntimeError("its model broke")],
            "Coder 2": [note(SIBLING, "n2"), step(write("a.py", "a longer one\n")), text("ok")],
            "Coder 3": [reads("r3"), step(write("a.py", "x\n")), text("built")],
        }
    )
    cid, run_id = started(client, project_dir, "full_auto", drawn=ONE)
    snap = wait_run(client, cid, run_id, timeout=90)
    assert result(snap, "r3")["status"] == "succeeded", result(snap, "r3")
    assert SIBLING not in result(snap, "r3")["result"]
    assert SIBLING not in said_to(model, "Coder 3")


def test_a_plain_turn_reads_no_agents_for_the_rule(make_client, wait_run, project_dir, monkeypatch):
    """No step of candidates in the turn: the rule looks no further than its rows."""
    asked = []
    own = AgentRunner._turn_parents
    monkeypatch.setattr(
        AgentRunner, "_turn_parents", lambda self, *a: asked.append(a) or own(self, *a)
    )
    client, model = make_client(
        {
            "Lead": [
                step(*(call("spawn_agent", {"role": "Coder", "task": "say hi"}, i) for i in "ab")),
                text("done"),
            ],
            "Coder": [note("PLAIN: hello from Coder", "p1"), reads("q1"), text("ok")],
            "Coder 2": [note("PLAIN: hello from Coder 2", "p2"), reads("q2"), text("ok")],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto", spawn_approval="never")
    wait_run(client, cid, run_id, timeout=60)
    assert asked == []


def test_a_todo_turns_notebook_holds_no_candidates_helpers_note(make_client, wait_run, project_dir):
    """In a job's turn read_notes gives the job's notebook too, read by every agent of the job: a
    candidate's helper's note reaches the sibling by neither notebook."""
    held = Gate()
    client, model = make_client(
        {
            "Lead": [TWO, text("done")],
            "Coder": [spawn("Coder", "check a.py", "h1"), step(write("a.py", "x\n")), text("ok")],
            "Coder 3": [note("HELPER: a.py needs a test", "hn"), text("checked")],
            "Coder 2": [
                held.step(step(write("a.py", "a longer one\n", id="w2"))),
                reads("r2"),
                text("built"),
            ],
        }
    )
    cid, pid = todo_turn(client, project_dir, measure=MEASURE)
    until(client, cid, done("hn"), timeout=60)
    held.release()
    todo_ended(client, wait_run, pid)
    snap = client.get(f"/api/conversations/{cid}").json()
    assert "HELPER" not in result(snap, "r2")["result"]
    assert "HELPER" not in said_to(model, "Coder 2")


# --- the rule, on states ------------------------------------------------------------------------


GROUP = graph(
    [
        part("build", "Build it", {"candidates": "Coder", "most": 3}, group="g"),
        part("docs", "Write docs", {"role": "Docs writer"}, group="g"),
    ],
    [("start", "g"), ("g", "end")],
    groups=[{"id": "g", "name": "Both"}],
)


def state(passes, here=(), drawn=None, run_id="t1"):
    return {
        "run_id": run_id,
        "graph": drawn or rounds(most=1),
        "passes": [{"part": p, "agents": list(a), "round": r} for p, a, r in passes],
        "here": [{"agent": a, "step": s} for a, s in here],
    }


def test_every_round_of_a_step_is_one_and_a_group_holds_its_candidates_alone():
    evolve = state([("build", "ab", 0), ("build", "cd", 1)])
    assert candidates_apart.steps([("web", evolve)], "t1") == {("web", "build"): set("abcd")}
    assert candidates_apart.steps([("web", evolve)], "another turn") == {}
    both = state([("g", "abw", 0)], [("a", "build"), ("b", "build"), ("w", "docs")], GROUP)
    assert candidates_apart.steps([("web", both)], "t1") == {("web", "g"): {"a", "b"}}
    plain_ = graph([part("b", "Build it", {"role": "Coder"})], [("start", "b"), ("b", "end")])
    assert candidates_apart.steps([("web", state([("b", "ab", 0)], drawn=plain_))], "t1") == {}


def test_a_candidate_stays_one_for_the_turn_once_seen():
    """A row begun again in the turn names none of them; one gone from its group's entries (Try
    again, its part over) is no longer at its step - each stays a candidate of its step."""
    record: dict = {}
    group = state([("g", "abcw", 0)], [(a, "build") for a in "abc"] + [("w", "docs")], GROUP)
    seen = candidates_apart.grown(record, candidates_apart.steps([("web", group)], "t1"))
    assert seen == [set("abc")]
    gone = state([("g", "abcw", 0)], [("b", "build"), ("c", "build"), ("w", "docs")], GROUP)
    for later in (gone, state([("g", "abcw", 0)], [], GROUP), {"run_id": "t1", "graph": GROUP}):
        groups = candidates_apart.grown(record, candidates_apart.steps([("web", later)], "t1"))
        assert groups == [set("abc")]
        assert candidates_apart.kept_from("b", groups, dict.fromkeys("abcw", "L")) == {"a", "c"}


def test_kept_from_a_candidate_its_siblings_and_their_helpers_and_nothing_else():
    # Lead L opened a and b (one row), x and y (another row's candidates), r (no candidate);
    # a opened helper h, b opened helper k, and h its own helper hh.
    parents = {"L": None, "a": "L", "b": "L", "x": "L", "y": "L", "r": "L"}
    parents |= {"h": "a", "k": "b", "hh": "h"}
    rows = [("web", state([("build", "ab", 0)])), ("docs", state([("build", "xy", 0)]))]
    groups = list(candidates_apart.steps(rows, "t1").values())
    assert candidates_apart.kept_from("a", groups, parents) == {"b", "k"}
    assert candidates_apart.kept_from("hh", groups, parents) == {"b", "k"}
    assert candidates_apart.kept_from("k", groups, parents) == {"a", "h", "hh"}
    assert candidates_apart.kept_from("x", groups, parents) == {"y"}
    for anyone in ("L", "r"):
        assert candidates_apart.kept_from(anyone, groups, parents) == set()
    assert candidates_apart.kept_from("a", [], parents) == set()
