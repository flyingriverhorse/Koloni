"""The end check's fix rounds keep the change the user asked for (seen live, 9 Dec 2026, under the
fix ladder, gone in 0.1.14): asked to raise the bulk discount from 5 to 15 percent and to leave the
tests alone, no round starts; a round that puts 5 back is no pass, and nothing is taken back.
Scripted models (`tiered` where a Coder works on a tier) and a scripted executor; what needs no
model, plain."""

import json
import re
import time
from pathlib import Path

import pytest

from app.agent import TERMINAL
from app.agent import stronger_mixin as s11
from app.checked import request_kept
from tests.conftest import scaled, set_settings
from tests.fakes import Script, ScriptedExecutor
from tests.test_agent_writes import write
from tests.test_chat_flow import text
from tests.test_proof_end_scenarios import NUDGE, OWN, PASS, failing
from tests.test_proof_end_scenarios import run as run_cmd
from tests.test_run_checks_scenarios import asked as run_checks
from tests.test_spawn import begin, step
from tests.test_team import team  # noqa: F401  (a fixture)
from tests.test_tier_scenarios import WHY, spawn, tiered

pytestmark = pytest.mark.no_po

CHECK = "python check.py"  # (no Take in runs a narrowed part of it: the end check alone)
PRICING = "shop/pricing.py"
RAISED = "BULK_PERCENT = 15\n"
WAS = "BULK_PERCENT = 5\n"
ASKED = "Raise the bulk discount from 5 to 15 percent."
LEAVE = " Do not touch the tests, I will bring them up to date myself."
# The live diagnosis's shape: the verdict alone on its line, the question, the quote a paragraph on.
LIVE = (
    "Diagnosis: test-wrong\n"
    "Question: Should the six outdated expectations remain failing until you update the tests?\n\n"
    "Your request says: “{quote}”"
)
CASES = Path(__file__).parent / "data" / "tests_left_alone_cases.json"


def rows_of(snap, run_id):
    return [
        (r["kind"], r["state"], r["text"])
        for m in snap["messages"]
        if m["role"] == "checked" and m["run_id"] == run_id
        for r in m["checked"]
    ]


def said_in_chat(snap, role):
    return [m["content"] for m in snap["messages"] if m["role"] == role]


def shop(project_dir):
    (project_dir / "shop").mkdir()
    (project_dir / PRICING).write_bytes(WAS.encode())  # (its bytes as a command restores them)
    (project_dir / "tests").mkdir()
    (project_dir / "tests" / "test_pricing.py").write_text(
        "from shop.pricing import BULK_PERCENT\n\ndef test_bulk():\n    assert BULK_PERCENT == 5\n",
        encoding="utf-8",
    )
    return project_dir


def run_ladder(team, wait_run, project_dir, asked, strongest, scripts):  # noqa: F811
    """The live case: a Coder on the balanced tier raises the discount, one fix round goes back
    (the Orchestrator answers it with no change); `strongest`'s agents are never opened."""
    executor = ScriptedExecutor(scripts)
    lead = [step(spawn("Coder", "balanced", WHY)), text("done"), text("done, as it is")]
    client, default, _quick = team(
        {"Lead": lead, **strongest},
        {"Coder": [step(write(PRICING, RAISED).tool_calls[0]), text("raised it")]},
        executor=executor,
    )
    tiered(team, client)
    pid = client.post("/api/projects", json={"root_path": str(shop(project_dir))}).json()["id"]
    patched = client.patch(
        f"/api/projects/{pid}", json={"check_command": CHECK, "fix_rounds": 1}, headers=OWN
    )
    assert patched.status_code == 200, patched.text
    cid, run_id = begin(
        client, project_dir, mode="full_auto", content=asked, spawn_approval="never"
    )
    snap = wait_run(client, cid, run_id, timeout=60)
    return [one[2] for one in rows_of(snap, run_id)], snap, default


def test_asked_to_leave_the_tests_alone_no_round_starts(
    team,  # noqa: F811
    wait_run,
    project_dir,
):
    texts, snap, model = run_ladder(
        team,
        wait_run,
        project_dir,
        ASKED + LEAVE,
        {
            "Coder 2": [text(LIVE.format(quote=ASKED + LEAVE))],
            "Coder 3": [step(write(PRICING, WAS).tool_calls[0]), text("Restored 5%")],
        },
        [failing(), PASS, PASS],
    )
    assert (project_dir / PRICING).read_text(encoding="utf-8") == RAISED, texts
    assert s11.LEFT_ALONE_SAID in texts, texts
    assert not any(one.startswith(("Handed to", "Sent back", "Stopped after")) for one in texts)
    assert "Tests failed: python check.py - 1 failed, 3 passed" in texts, texts
    assert not any(NUDGE in str(m.get("content")) for call in model.calls for m in call)
    assert [a["name"] for a in snap["agents"]] == ["Lead", "Coder"]
    assert said_in_chat(snap, "koloni") == []


def test_until_it_passes_the_tests_left_alone_are_said_once(
    team,  # noqa: F811
    wait_run,
    project_dir,
):
    # (Until it passes, the default: no "Stopped after round 0" beside the line of why)
    executor = ScriptedExecutor([failing()])
    client, _default, _quick = team(
        {"Lead": [step(spawn("Coder", "balanced", WHY)), text("done")]},
        {"Coder": [step(write(PRICING, RAISED).tool_calls[0]), text("raised it")]},
        executor=executor,
    )
    tiered(team, client)
    pid = client.post("/api/projects", json={"root_path": str(shop(project_dir))}).json()["id"]
    assert client.patch(
        f"/api/projects/{pid}", json={"check_command": CHECK, "fix_rounds": None}, headers=OWN
    ).is_success
    cid, run_id = begin(
        client, project_dir, mode="full_auto", content=ASKED + LEAVE, spawn_approval="never"
    )
    texts = [one[2] for one in rows_of(wait_run(client, cid, run_id, timeout=60), run_id)]
    assert texts.count(s11.LEFT_ALONE_SAID) == 1, texts
    assert not any(one.startswith(("Stopped after", "Handed to")) for one in texts), texts


def own(client, root, content, mode="full_auto", **project):
    """A chat whose Lead writes itself, its first message the user's own from the app's page (what
    the user typed is read: `typed_of`); Fix rounds 2 unless `project` says."""
    pid = client.post("/api/projects", json={"root_path": str(root)}).json()["id"]
    set_settings(client, pid, **{"fix_rounds": 2, "check_command": CHECK, **project})
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    assert client.patch(
        f"/api/conversations/{cid}",
        json={"permission_mode": mode, "lead_hands_code": False},
        headers=OWN,
    ).is_success
    posted = client.post(
        f"/api/conversations/{cid}/messages", json={"content": content}, headers=OWN
    ).json()
    return cid, posted["run"]["id"]


def same_model(make_client, wait_run, project_dir, steps, scripts, content=ASKED, **project):
    """The Orchestrator writes itself; its fix round's steps follow its first answer."""
    executor = ScriptedExecutor(scripts)
    client, _model = make_client(steps, executor=executor)
    cid, run_id = own(client, shop(project_dir), content, **project)
    snap = wait_run(client, cid, run_id)
    return [one[2] for one in rows_of(snap, run_id)], snap


def files(snap):
    by = {a["id"]: a["name"] for a in snap["agents"]}
    return sorted((by.get(c["agent_id"]), c["path"], c["status"]) for c in snap["file_changes"])


def row_of(snap, text):
    (one,) = [
        r
        for m in snap["messages"]
        if m["role"] == "checked"
        for r in m["checked"]
        if r["text"] == text
    ]
    return one


UNDONE = s11.UNDONE.format(paths=PRICING, how="")
BACK = "Nothing of this answer is in the project now: shop/pricing.py changed back."


def test_p8_a_same_model_round_that_undoes_the_request_is_no_pass(
    make_client, wait_run, project_dir
):
    texts, snap = same_model(
        make_client,
        wait_run,
        project_dir,
        [write(PRICING, RAISED), text("raised it"), write(PRICING, WAS, "w2"), text("fixed")],
        [failing(), PASS],
    )
    assert UNDONE in texts, texts
    assert (project_dir / PRICING).read_text(encoding="utf-8") == WAS  # (nothing taken back)
    assert said_in_chat(snap, "koloni") == ["After the answer above: " + UNDONE]
    assert said_in_chat(snap, "landed") == [BACK]
    one = row_of(snap, UNDONE)
    assert (one["reason"], one["command"]) == ("undone", CHECK)


DOC_WAS = '"""Bulk: 5 percent."""\nBULK_PERCENT = 5\n'
DOC_NEW = '"""Bulk: 15 percent."""\nBULK_PERCENT = 15\n'


def test_p1_a_partial_undo_is_a_stated_limit_and_the_landed_line_is_true(
    make_client, wait_run, project_dir
):
    # (the value back to 5, the docstring kept at 15: no byte-for-byte return to the state before
    # the turn - not seen; the prompts carry the request against it. Said in the guide.)
    root = shop(project_dir)
    (root / PRICING).write_text(DOC_WAS, encoding="utf-8")
    part = DOC_NEW.replace("= 15", "= 5")
    executor = ScriptedExecutor([failing(), PASS])
    client, _model = make_client(
        [write(PRICING, DOC_NEW), text("raised it"), write(PRICING, part, "w2"), text("fixed")],
        executor=executor,
    )
    cid, run_id = own(client, root, ASKED)
    snap = wait_run(client, cid, run_id)
    texts = [one[2] for one in rows_of(snap, run_id)]
    assert not any(one.startswith("Not a pass") for one in texts), texts
    assert said_in_chat(snap, "landed") == ["In the project: shop/pricing.py (+1 −1)."]


def test_p2_a_command_that_puts_the_file_back_is_no_pass_either(make_client, wait_run, project_dir):
    back = Script(["restored\n"], writes={PRICING: WAS})
    texts, snap = same_model(
        make_client,
        wait_run,
        project_dir,
        [write(PRICING, RAISED), text("raised it"), run_cmd("python tools/sync.py"), text("fixed")],
        [failing(), back, PASS],
    )
    undone = s11.UNDONE.format(paths=PRICING, how=s11.BY_COMMAND)
    assert undone in texts, texts
    # (the records say +1 −1; the file is as before the turn: the landed line says what is true -
    # a change reached the project and was put back, never "no file change on record reached it")
    assert said_in_chat(snap, "landed") == [BACK]


def test_p17_the_undo_is_held_to_the_end_checks_first_failure_not_run_checks(
    make_client, wait_run, project_dir
):
    # (a first edit, run_checks green, THEN the request's change; the end check red; the fix round
    # puts 5 back - run_checks' own run anchored the look before the change: none was seen)
    texts, snap = same_model(
        make_client,
        wait_run,
        project_dir,
        [
            write("shop/notes.py", "NOTE = 1\n", "w0"),
            run_checks(),
            write(PRICING, RAISED),
            text("raised it"),
            write(PRICING, WAS, "w2"),
            text("fixed"),
        ],
        [PASS, failing(), PASS],
    )
    assert UNDONE in texts, texts
    assert said_in_chat(snap, "landed") == ["In the project: shop/notes.py (+1 −0)."]


def test_p18_whatever_rounds_did_since_nothing_is_taken_back(make_client, wait_run, project_dir):
    texts, snap = same_model(
        make_client,
        wait_run,
        project_dir,
        [
            write(PRICING, RAISED),
            text("raised it"),
            write(PRICING, "BULK_PERCENT = 10\n", "w2"),
            write(PRICING, WAS, "w3"),
            text("fixed"),
        ],
        [failing(), PASS],
    )
    assert UNDONE in texts, texts
    assert (project_dir / PRICING).read_text(encoding="utf-8") == WAS
    assert all(status == "applied" for _who, _path, status in files(snap)), files(snap)


def test_p14_a_round_that_restores_a_file_the_change_broke_is_asked_about_never_reverted(
    make_client, wait_run, project_dir
):
    # (the first change also broke cart.py; the round rightly restored it: said - put back as before
    # the request, true - and the user decides; KOLONİ leaves the fix where it is)
    root = shop(project_dir)
    fine = "def total(n):\n    return n\n"
    (root / "shop" / "cart.py").write_text(fine, encoding="utf-8")
    first = step(
        write(PRICING, RAISED).tool_calls[0],
        write("shop/cart.py", "def total(n):\n    return n +\n", "w9").tool_calls[0],
    )
    executor = ScriptedExecutor([failing(), PASS])
    client, _model = make_client(
        [first, text("raised it"), write("shop/cart.py", fine, "w2"), text("fixed")],
        executor=executor,
    )
    cid, run_id = own(client, root, ASKED)
    snap = wait_run(client, cid, run_id)
    texts = [one[2] for one in rows_of(snap, run_id)]
    assert s11.UNDONE.format(paths="shop/cart.py", how="") in texts, texts
    assert (root / "shop" / "cart.py").read_text(encoding="utf-8") == fine
    assert (root / PRICING).read_text(encoding="utf-8") == RAISED
    assert said_in_chat(snap, "landed") == ["In the project: shop/pricing.py (+1 −1)."]


def test_p16_at_ask_a_change_the_user_approved_is_never_reverted(
    make_client, wait_run, project_dir
):
    executor = ScriptedExecutor([failing(), PASS])
    client, _model = make_client(
        [write(PRICING, RAISED), text("raised it"), write(PRICING, WAS, "w2"), text("fixed")],
        executor=executor,
    )
    cid, run_id = own(client, shop(project_dir), ASKED, mode="ask")
    approved, deadline = [], time.monotonic() + scaled(30)
    while time.monotonic() < deadline:
        snap = client.get(f"/api/conversations/{cid}").json()
        if next(r for r in snap["runs"] if r["id"] == run_id)["status"] in TERMINAL:
            break
        for one in snap["file_changes"]:
            if one["status"] in ("pending", "proposed") and one["id"] not in approved:
                assert client.post(f"/api/file-changes/{one['id']}/approve", headers=OWN).is_success
                approved.append(one["id"])
        for one in snap.get("commands", []):
            if one["status"] in ("pending", "proposed"):
                client.post(
                    f"/api/commands/{one['id']}/approve", json={"remember": False}, headers=OWN
                )
        time.sleep(0.05)
    snap = wait_run(client, cid, run_id)
    texts = [one[2] for one in rows_of(snap, run_id)]
    assert len(approved) == 2 and UNDONE in texts, (approved, texts)
    assert (project_dir / PRICING).read_text(encoding="utf-8") == WAS  # (the user's yes stands)
    assert all(status == "applied" for _who, _path, status in files(snap)), files(snap)


def test_p7_run_checks_under_tests_left_alone_sends_no_fix_and_says_nothing_stale(
    make_client, wait_run, project_dir
):
    executor = ScriptedExecutor([failing(), PASS])
    client, model = make_client(
        [write(PRICING, RAISED), run_checks(), write(PRICING, WAS, "w2"), text("done")],
        executor=executor,
    )
    cid, run_id = own(client, shop(project_dir), ASKED + LEAVE)
    snap = wait_run(client, cid, run_id)
    texts = [one[2] for one in rows_of(snap, run_id)]
    (answer,) = [c["result"] for c in snap["tool_calls"] if c["name"] == "run_checks"]
    assert s11.LEFT_ALONE_TOLD.strip() in answer and "Fix what fails" not in answer, answer
    assert NUDGE not in answer and ASKED in answer and "change nothing for them" not in answer
    # (the put-back came right after the red run_checks, before the end check first failed: not
    # seen by the net - a stated limit, the guide's "not guarded" list; the landed line tells)
    assert not any(one.startswith("Not a pass") for one in texts), texts
    # (the end gate passed: no stale "left alone" line beside "Tests passed")
    assert not any(one.startswith("You asked that the tests be left alone") for one in texts), texts
    assert said_in_chat(snap, "landed") == [BACK]


def test_p7b_run_checks_carries_the_request_when_it_sends_the_model_to_fix(
    make_client, wait_run, project_dir
):
    executor = ScriptedExecutor([failing(), PASS])
    client, _model = make_client(
        [write(PRICING, RAISED), run_checks(), write(PRICING, WAS, "w2"), text("done")],
        executor=executor,
    )
    cid, run_id = own(client, shop(project_dir), ASKED)
    snap = wait_run(client, cid, run_id)
    (answer,) = [c["result"] for c in snap["tool_calls"] if c["name"] == "run_checks"]
    assert s11.KEEP_REQUEST in answer and ASKED in answer, answer
    assert said_in_chat(snap, "landed") == [BACK]


def test_the_first_models_fix_round_is_told_the_request_and_that_it_stays(
    make_client, wait_run, project_dir
):
    executor = ScriptedExecutor([failing(), PASS])
    client, model = make_client(
        [
            write(PRICING, RAISED),
            text("raised it"),
            write("shop/other.py", "X = 1\n", "w2"),
            text("ok"),
        ],
        executor=executor,
    )
    cid, run_id = own(client, shop(project_dir), ASKED)
    wait_run(client, cid, run_id)
    nudged = next(
        str(m["content"])
        for m in model.calls[-1]
        if m["role"] == "user" and NUDGE in str(m["content"])
    )
    assert s11.KEEP_REQUEST in nudged and ASKED in nudged, nudged


# --- what needs no model ------------------------------------------------------------------------

REQUEST = ASKED + LEAVE


@pytest.mark.parametrize("case", json.loads(CASES.read_text(encoding="utf-8")))
def test_the_users_words_on_the_tests(case):
    assert request_kept.tests_left_alone(case["text"]) is case["left_alone"], case["text"]


def test_the_case_file_has_both_kinds_and_the_live_sentence():
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    assert len(cases) >= 30
    assert sum(one["left_alone"] for one in cases) >= 12
    assert sum(not one["left_alone"] for one in cases) >= 12
    assert {"text": REQUEST, "left_alone": True} in cases
    turkish = [one for one in cases if re.search(r"[çğıöşüİ]|\btestler", one["text"], re.I)]
    assert sum(one["left_alone"] for one in turkish) >= 8
    assert sum(not one["left_alone"] for one in turkish) >= 5


def test_work_in_a_copy_whose_tests_were_left_alone_is_kept_out(make_client, monkeypatch):
    # (no round ran: failing work in a copy of the turn's own is still never taken in - said as
    # what it is, not "after its fix rounds")
    import asyncio

    from app.agent.proof_mixin import Proof
    from app.checked import proof
    from app.checked.proof import TestRun
    from tests.test_held_back import _held_at, _lead

    held = Proof(gated=True, most=2)
    held.rows = [proof.row("tests", "failed", "pytest: 1 failed", "pytest -q")]
    held.left_failing = [(TestRun("pytest -q", ".", True), "1 failed")]
    held.halted = s11.LEFT_ALONE
    runner, readied = _held_at(make_client, monkeypatch, held)
    asyncio.run(runner._held_after_rounds(_lead(), held))
    assert (runner._held_back.get("r"), readied) == (s11.LEFT_ALONE_KEPT, [])
    assert held.halted is None and held.end_read
    assert [r["text"] for r in held.rows if r["kind"] == "rounds"] == [s11.LEFT_ALONE_SAID]


def test_a_round_in_a_copy_that_undoes_the_request_keeps_the_work_out(make_client, monkeypatch):
    # (work in a copy of the turn's own: nothing is written back - it is not taken in, said)
    import asyncio

    from app.agent.proof_mixin import Proof
    from app.checked import proof
    from app.db.models import now
    from tests.test_held_back import _held_at, _lead

    held = Proof(gated=True, most=2)
    held.rows = [proof.row("tests", "passed", "pytest: 3 passed", "pytest -q")]
    held.rounds, held.failed_at = 1, now()
    runner, readied = _held_at(make_client, monkeypatch, held)
    said = []
    monkeypatch.setattr(
        type(runner), "_koloni_line", lambda _self, _cid, _run, text: said.append(text)
    )
    monkeypatch.setattr(request_kept, "undone", lambda *_args: {PRICING: True})
    asyncio.run(runner._held_after_rounds(_lead(), held))
    assert (runner._held_back.get("r"), readied) == (s11.UNDONE_KEPT, [])
    assert s11.UNDONE.format(paths=PRICING, how=s11.KEPT_OUT) in [r["text"] for r in held.rows]
    assert held.end_read and held.halted == s11.UNDONE_HALT
    # (said once: a second read of the end, as after Ready for you, looks no more)
    asyncio.run(runner._held_after_rounds(_lead(), held))
    assert len([r for r in held.rows if r.get("reason") == "undone"]) == 1 and len(said) == 1
    assert said == ["After the answer above: " + s11.UNDONE.format(paths=PRICING, how=s11.KEPT_OUT)]


# --- what the user typed: the one source of the request (review 9 Dec, finding 5) ----------------

AGENTS_QUESTION = "Should I leave the tests alone and change the code back?"


def typed(client, run_id):
    with client.app.state.session_factory() as session:
        return s11.typed_of(session, run_id)


def chat(client, project_dir):
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    return client.post(f"/api/projects/{pid}/conversations", headers=OWN).json()["id"]


def test_the_users_own_message_is_the_request_and_one_from_no_page_is_none(
    make_client, project_dir
):
    client, _model = make_client([text("ok"), text("ok"), text("ok")])
    cid = chat(client, project_dir)
    mine = client.post(f"/api/conversations/{cid}/messages", json={"content": REQUEST}, headers=OWN)
    assert typed(client, mine.json()["run"]["id"]) == REQUEST
    # (a script, an agent's command: no word of the user's - nothing left alone, nothing quoted)
    other = client.post(
        f"/api/conversations/{cid}/messages", json={"content": REQUEST}, headers={"Origin": None}
    )
    assert typed(client, other.json()["run"]["id"]) == ""
    # (the page's Fix it: KOLONİ's words around none of the user's)
    fix = "The tests KOLONİ ran at the end of the last turn failed: `pytest`. Fix what fails."
    page = client.post(
        f"/api/conversations/{cid}/messages", json={"content": fix, "typed": ""}, headers=OWN
    )
    assert typed(client, page.json()["run"]["id"]) == ""


@pytest.mark.parametrize(
    "composed",
    [
        s11.FIX_HELD.format(why=s11.HELD_WHY_TESTS, question=AGENTS_QUESTION, reply="go on"),
        "Go ahead: carry out the approved plan below.\n\nThe approved plan:\n2. Leave the tests "
        "alone; they will fail until updated.",
        'KOLONİ: the user changed your decision "keep the tests as they are" (decision d1): "fine".',
        'KOLONİ: the user decided: answered "May I leave the tests untouched?": "go on".',
    ],
)
def test_a_message_koloni_wrote_around_agent_words_is_no_request(
    make_client, project_dir, composed
):
    # (the probes' rows: each a turn KOLONİ starts - no page's own message: read as none)
    from app.db.models import Message, Run

    client, _model = make_client([])
    cid = chat(client, project_dir)
    with client.app.state.session_factory() as session:
        session.add(Run(id="k", conversation_id=cid, status="completed"))
        session.flush()
        session.add(Message(conversation_id=cid, run_id="k", role="user", content=composed))
        session.commit()
    assert request_kept.tests_left_alone(composed)  # (the words alone would have stopped it)
    assert typed(client, "k") == ""


def test_fix_it_on_held_work_reads_the_users_answer_alone(make_client, project_dir, monkeypatch):
    from app.db.models import Message, Run

    client, _model = make_client([text("ok")])
    cid = chat(client, project_dir)
    rows = [
        {
            "kind": "not_taken",
            "state": "failed",
            "text": "Not taken in",
            "command": None,
            "started_at": None,
            "merge_id": "m",
            "question": AGENTS_QUESTION,
        }
    ]
    with client.app.state.session_factory() as session:
        session.add(Run(id="h", conversation_id=cid, status="completed"))
        session.flush()
        session.add(Message(conversation_id=cid, run_id="h", role="checked", blocks={"rows": rows}))
        session.commit()
    runner = client.app.state.runner
    monkeypatch.setattr(type(runner), "held_fix", lambda *_args: None)
    monkeypatch.setattr(type(runner), "resume_on", lambda *_args: None)
    monkeypatch.setattr(type(runner), "start", lambda *_args: None)
    body = {"merge_id": "m", "reply": "  change the code  "}
    fixed = client.post("/api/runs/h/held/fix", json=body, headers=OWN)
    assert fixed.status_code == 202, fixed.text
    work = fixed.json()["run_id"]
    assert typed(client, work) == "change the code"  # (never the model's question)
    assert not request_kept.tests_left_alone(typed(client, work))


def test_an_approved_plans_work_reads_the_request_of_the_turn_that_planned_it(
    make_client, wait_run, project_dir
):
    client, _model = make_client([text("PLAN: 1. raise it."), text("done")])
    cid = chat(client, project_dir)
    assert client.patch(
        f"/api/conversations/{cid}", json={"plan_first": True}, headers=OWN
    ).is_success
    planned = client.post(
        f"/api/conversations/{cid}/messages", json={"content": ASKED}, headers=OWN
    ).json()["run"]["id"]
    wait_run(client, cid, planned)
    plan = "1. Raise BULK_PERCENT to 15.\n2. Leave the tests alone; they fail until updated."
    approved = client.post(f"/api/runs/{planned}/plan/approve", json={"text": plan}, headers=OWN)
    assert approved.status_code == 200, approved.text
    work = approved.json()["run_id"]
    assert typed(client, work) == ASKED  # (the plan is the agent's: its "leave the tests" none)
    assert not request_kept.tests_left_alone(typed(client, work))


# --- review round 2 (9 Dec): the words true whichever the tests are; typed held to the message ----


def test_t3_where_the_tests_are_the_spec_no_line_says_whose_they_are(
    make_client, wait_run, project_dir
):
    # (the user wants the code fixed to these tests: no round still - decision (c) - but no line
    # says they are the user's to update, nor tells anyone to change a test or stop fixing code)
    ask = "Fix the bulk discount so the failing tests pass, without changing the tests."
    executor = ScriptedExecutor([failing(), failing(), PASS])
    client, _model = make_client(
        [write(PRICING, "BULK_PERCENT = 7\n"), run_checks(), text("done")], executor=executor
    )
    cid, run_id = own(client, shop(project_dir), ask)
    snap = wait_run(client, cid, run_id)
    texts = [one[2] for one in rows_of(snap, run_id)]
    assert s11.LEFT_ALONE_SAID in texts, texts
    (answer,) = [c["result"] for c in snap["tool_calls"] if c["name"] == "run_checks"]
    said = [s11.LEFT_ALONE_SAID, answer]
    for one in said:
        lower = one.casefold()
        assert "yours" not in lower and "up to date" not in lower, one
        assert "change nothing for them" not in lower, one
    assert ask in answer and "do not change a test" in answer.casefold(), answer


def test_the_live_stale_case_still_reads_true():
    # (raise to 15, the tests expect 5: they still fail, no round was started - true; run_checks:
    # do not change a test, do not undo the request, a test that expects the change stays red)
    assert s11.LEFT_ALONE_SAID == (
        "You asked that the tests be left alone: they still fail, and no fix round was started - "
        "you decide (Fix it)"
    )
    assert "stays red - say so in your answer" in s11.LEFT_ALONE_TOLD
    assert "do not undo what the request asked for" in s11.LEFT_ALONE_TOLD


@pytest.mark.parametrize(
    ("content", "sent", "kept"),
    ids=["not-in-content", "longer", "a-part", "a-sentence", "page-words"],
    argvalues=[
        ("hello", "Do not touch the tests.", ""),  # (not in what was sent: none)
        ("hi", "x" * 5000, ""),  # (longer than the message: none)
        (
            "The last turn's work was not taken in. Q? My answer: keep 15 Fix it.",
            "keep 15",
            "keep 15",
        ),  # (a part of the message as sent: kept)
        ("Raise it. Do not touch the tests.", "Do not touch the tests.", "Do not touch the tests."),
        ("Fix what fails.", "", ""),  # (the page's own words: none)
    ],
)
def test_t4_typed_from_the_page_is_held_to_the_message(
    make_client, project_dir, content, sent, kept
):
    client, _model = make_client([text("ok")])
    cid = chat(client, project_dir)
    posted = client.post(
        f"/api/conversations/{cid}/messages", json={"content": content, "typed": sent}, headers=OWN
    )
    assert posted.status_code == 201, posted.text
    assert typed(client, posted.json()["run"]["id"]) == kept
