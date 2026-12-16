"""A drop against the project's last passing run of a whole suite - fewer tests run, more
skipped - is a fact since 16 Dec 2026 (the owner): said in a "count" note, the answer green, and
that run is the last passing one from then on; no click keeps a count, and whose the drop is - this
turn's, a hand's, another chat's - is the Orchestrator's and the user's to judge, never KOLONİ's
to tell. What stays: a renamed command carries its last passing run, Forget it drops it. A fake
model and a scripted executor; every check is the Orchestrator's run_checks.

Seen live (the reason): one chat's wanted revert took the suite from 196 to 184 and ended red, the
count stayed 196 unclicked, and another chat that ADDED 7 tests was shown red, "5 removed"."""

import json
import subprocess
import sys
import time

import pytest
from sqlalchemy import select

from app.db.models import Project
from tests.conftest import scaled
from tests.fakes import ScriptedExecutor
from tests.test_agent_writes import write
from tests.test_chat_flow import text
from tests.test_proof_before_scenarios import PYTEST, passing
from tests.test_proof_end_scenarios import asked, begin

pytestmark = pytest.mark.no_po


def rows_of(snap, run_id):
    return [
        r
        for m in snap["messages"]
        if m["role"] == "checked" and m["run_id"] == run_id
        for r in m["checked"]
    ]


def said(rows):
    return [(r["text"], r["state"]) for r in rows]


def settled(client, cid, run_id):
    """Its Checked rows once none is running (a suite gone on after the answer has ended)."""
    deadline = time.monotonic() + scaled(20)
    while True:
        rows = rows_of(client.get(f"/api/conversations/{cid}").json(), run_id)
        if rows and not any(r["state"] == "running" for r in rows):
            return rows
        assert time.monotonic() < deadline, said(rows)
        time.sleep(0.05)


def green(client):
    with client.app.state.session_factory() as session:
        (tests_green,) = session.scalars(select(Project.tests_green)).all()
    return [one["ran"] for one in (tests_green or {}).values()]


def git(root, *args):
    done = subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=scaled(60),
    )
    assert done.returncode == 0, (args, done.stdout, done.stderr)


def committed(root):
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "init")


NARROW = "python -m pytest -q tests/test_one.py"
FROM_48 = "48 → 3: 45 fewer tests ran than at the last passing run"
WHY = "I dropped the slow tests from the command: only tests/test_one.py runs now."


@pytest.mark.parametrize("case", ["ids", "no_ids", "excused", "no_green", "after_no_tests"])
def test_a_renamed_commands_last_passing_run_is_carried_and_a_drop_under_the_new_one_is_said(
    make_client, wait_run, project_dir, case
):
    # (slice 3a: `python -m pytest -q` passed at 48, then the Orchestrator names a narrower line
    # counting 3 - its last passing run goes with the change, and the drop is said as a fact,
    # whatever ids say and whatever its answer says why; that run is the last passing one then;
    # a line with no passing run before compares nothing; and "no tests" named between them is no
    # way round: the folder's last passing run is carried)
    import json

    from app.llm.model_client import StepResult, ToolCallRequest
    from tests.test_proof_before_scenarios import GREEN, listing

    old, new = f". {PYTEST}", f". {NARROW}"
    tests = json.dumps({"tests": [{"command": NARROW}]})
    client, _model = make_client(
        [
            write("a.py", "x = 1\n"),
            StepResult("", [ToolCallRequest("k1", "run_checks", tests)], 1, 1),
            text(WHY if case == "excused" else "done"),
            text("left it"),
        ],
        executor=ScriptedExecutor([listing(GREEN[:3]) if case == "ids" else passing(3)] * 4),
    )
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    with client.app.state.session_factory() as session:
        project = session.get_one(Project, pid)
        was = "" if case == "after_no_tests" else PYTEST
        project.tests_found = {".": {"command": was, "from": "orchestrator", "at": "x"}}
        project.tests_green = (
            {}
            if case == "no_green"
            else {
                old: {
                    "ran": 48,
                    "skipped": 0,
                    "at": "2026-11-28T00:00:00+00:00",
                    "ids": GREEN if case == "ids" else None,
                }
            }
        )
        session.commit()
    cid, run_id = begin(client, project_dir)
    rows = said(rows_of(wait_run(client, cid, run_id), run_id))
    with client.app.state.session_factory() as session:
        kept = session.get_one(Project, pid).tests_green
    assert not any(state == "failed" for _text, state in rows), rows
    assert ((FROM_48, "note") in rows) is (case != "no_green"), rows
    assert kept[new]["ran"] == 3, kept  # (the last passing run now)
    if case != "no_green":
        assert kept[old]["ran"] == 48  # (nothing else of the green runs changes)


def narrow_turn(make_client, project_dir, found, green, folder="."):
    """A turn whose Orchestrator names NARROW for `folder` (counting 3), in a project that kept
    `found` and the green runs `green`: the client, the project's id and the turn, not started."""
    import json

    from app.llm.model_client import StepResult, ToolCallRequest

    tests = json.dumps({"tests": [{"command": NARROW, "folder": folder}]})
    client, _model = make_client(
        [
            write("a.py", "x = 1\n"),
            StepResult("", [ToolCallRequest("k1", "run_checks", tests)], 1, 1),
            text("done"),
            text("left it"),
        ],
        executor=ScriptedExecutor([passing(3)] * 4),
    )
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    with client.app.state.session_factory() as session:
        project = session.get_one(Project, pid)
        project.tests_found, project.tests_green = found, green
        session.commit()
    return client, pid


AT_48 = {"ran": 48, "skipped": 0, "at": "2026-11-28T00:00:00+00:00", "ids": None}


def test_after_forget_it_a_name_is_held_to_no_count_of_a_forgotten_command(
    make_client, wait_run, project_dir
):
    # (review 10: Forget it left the forgotten command's green run - a later name in that folder
    # was held to its 48, and an honest turn sent back)
    from tests.test_proof_end_scenarios import OWN

    found = {".": {"command": PYTEST, "from": "orchestrator", "at": "x"}}
    client, pid = narrow_turn(make_client, project_dir, found, {f". {PYTEST}": AT_48})
    forgot = client.patch(f"/api/projects/{pid}", json={"forget_tests_found": True}, headers=OWN)
    assert forgot.status_code == 200, forgot.text
    with client.app.state.session_factory() as session:
        assert session.get_one(Project, pid).tests_green == {}
    cid, run_id = begin(client, project_dir)
    rows = said(rows_of(wait_run(client, cid, run_id), run_id))
    assert not any("fewer tests ran" in text_ for text_, _state in rows), rows


@pytest.mark.skipif(
    sys.platform not in ("win32", "darwin"),
    reason="one folder in two cases only on a case-blind disk",
)
def test_a_carried_green_run_is_found_under_its_folder_in_another_case(
    make_client, wait_run, project_dir
):
    # (review 10: the passing run carried under `Web …` was looked up as `web …` - nothing compared)
    (project_dir / "web").mkdir()
    found = {"web": {"command": PYTEST, "from": "orchestrator", "at": "x"}}
    client, pid = narrow_turn(make_client, project_dir, found, {f"Web {PYTEST}": AT_48}, "web")
    cid, run_id = begin(client, project_dir)
    rows = said(rows_of(wait_run(client, cid, run_id), run_id))
    assert (FROM_48, "note") in rows, rows


def forget_it(client, pid, _first):
    from tests.test_chat_teams_scenarios import OWN

    patched = client.patch(f"/api/projects/{pid}", json={"forget_tests_found": True}, headers=OWN)
    assert patched.status_code == 200, patched.text


def removal_then(make_client, wait_run, project_dir, between=None):
    """A project that passed at 4 whose turn deletes a test in the project itself (3 run), then a
    turn that only adds a file; `between(client, pid, the first turn)`: the user's click between
    them. (Its rows of each turn, the last passing counts.)"""

    (project_dir / "tests").mkdir()
    four = "".join(f"def test_{n}():\n    pass\n\n\n" for n in "abcd")
    (project_dir / "tests" / "test_k.py").write_text(four, encoding="utf-8")
    client, _model = make_client(
        [
            write("tests/test_k.py", four.replace("def test_d():\n    pass\n", ""), "w2"),
            asked("k208"),
            text("removed test_d as you asked"),
            write("e.py", "y = 1\n", "w3"),
            asked("k209"),
            text("added e"),
            text("not mine"),
        ],
        executor=ScriptedExecutor([passing(3)] * 12),
    )
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    with client.app.state.session_factory() as session:
        project = session.get_one(Project, pid)
        # (the command KOLONİ kept, the Orchestrator's - never the user's own, which Forget it keeps)
        project.tests_found = {".": {"command": PYTEST, "from": "orchestrator", "at": "x"}}
        project.tests_green = {
            f". {PYTEST}": {"ran": 4, "skipped": 0, "at": "2026-11-28T00:00:00+00:00", "ids": None}
        }
        session.commit()
    cid, first = begin(client, project_dir, content="x")
    one = said(settled(client, cid, first))
    if between:
        between(client, pid, first)
    second = client.post(f"/api/conversations/{cid}/messages", json={"content": "add e"}).json()
    wait_run(client, cid, second["run"]["id"])
    two = said(settled(client, cid, second["run"]["id"]))
    return one, two, green(client)


def test_the_last_passing_run_moves_by_itself_and_the_next_turn_hears_nothing_of_it(
    make_client, wait_run, project_dir
):
    # (the live bug, 16 Dec 2026: the removal's turn says the fact, green, and its run is the
    # last passing one - the next turn, which touched no test, is held to 3 and says nothing)
    one, two, counts = removal_then(make_client, wait_run, project_dir)
    assert ("4 → 3: 1 fewer tests ran than at the last passing run", "note") in one, one
    assert not any(state == "failed" for _text, state in one + two), (one, two)
    assert not any("fewer tests ran" in text_ for text_, _state in two), two
    assert counts == [3]


def test_forget_it_drops_the_green_count_with_the_command_kolonis_kept(
    make_client, wait_run, project_dir
):
    # (Settings' Forget it: the test command KOLONİ kept goes, and its last passing run with it -
    # the next turn holds nothing to it)
    one, two, counts = removal_then(make_client, wait_run, project_dir, forget_it)
    assert ("4 → 3: 1 fewer tests ran than at the last passing run", "note") in one, one
    assert not any("fewer tests ran" in text_ for text_, _state in two), two
    assert counts == []  # (and the Orchestrator is asked for a test command again)


def test_the_live_scenario_a_wanted_removal_in_one_chat_then_added_tests_in_another(
    make_client, wait_run, project_dir
):
    # (16 Dec 2026, live: chat A's wanted revert took the suite from 196 to 184 and ended red; the
    # count stayed 196, unclicked, and chat B, which ADDED 7 tests (191), was shown red with "5
    # removed, put back what was taken away". Small numbers: 6, A to 4, B adds one - 5.)
    from tests.test_proof_end_scenarios import OWN

    (project_dir / "tests").mkdir()
    six = "".join(f"def test_{n}():\n    pass\n\n\n" for n in "abcdef")
    (project_dir / "tests" / "test_k.py").write_text(six, encoding="utf-8")
    client, _model = make_client(
        [
            write("tests/test_k.py", six.split("def test_e")[0], "w1"),
            asked("k301"),
            text("reverted as you asked: test_e and test_f are gone"),
            write("tests/test_new.py", "def test_new():\n    pass\n", "w2"),
            asked("k302"),
            text("added a test"),
        ],
        executor=ScriptedExecutor([passing(4), passing(5)]),
    )
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    with client.app.state.session_factory() as session:
        project = session.get_one(Project, pid)
        project.tests_found = {".": {"command": PYTEST, "from": "orchestrator", "at": "x"}}
        project.tests_green = {
            f". {PYTEST}": {"ran": 6, "skipped": 0, "at": "2026-12-15T00:00:00+00:00", "ids": None}
        }
        session.commit()
    chat_a, turn_a = begin(client, project_dir, content="revert the last two tests")
    snap = wait_run(client, chat_a, turn_a)
    a = said(settled(client, chat_a, turn_a))
    fact = "6 → 4: 2 fewer tests ran than at the last passing run"
    assert (fact, "note") in a and not any(state == "failed" for _t, state in a), a
    (answer,) = [c["result"] for c in snap["tool_calls"] if c["provider_call_id"] == "k301"]
    assert answer.startswith("CHECKS: green\n") and fact in answer, answer
    assert "Put back" not in answer, answer
    assert green(client) == [4]  # (the last passing run, by itself - no click)
    chat_b = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    client.patch(f"/api/conversations/{chat_b}", json={"permission_mode": "full_auto"}, headers=OWN)
    posted = client.post(f"/api/conversations/{chat_b}/messages", json={"content": "add a test"})
    turn_b = posted.json()["run"]["id"]
    snap = wait_run(client, chat_b, turn_b)
    b = said(settled(client, chat_b, turn_b))
    assert not any(state == "failed" or "fewer" in text_ for text_, state in b), b
    (answer,) = [c["result"] for c in snap["tool_calls"] if c["provider_call_id"] == "k302"]
    assert answer.startswith("CHECKS: green\n") and "fewer" not in answer, answer
    assert green(client) == [5]


def test_a_drop_put_back_in_the_same_turn_leaves_no_stale_fact(make_client, wait_run, project_dir):
    # (a turn that goes 4 → 3 → 4: its second run_checks says the drop, its last one and its
    # Checked say none - a fact of an earlier pass is not carried into a later one)
    client, _model = make_client(
        [
            write("a.py", "x = 1\n"),
            asked("k311"),
            write("a.py", "x = 2\n", "w2"),
            asked("k312"),
            text("done"),
        ],
        executor=ScriptedExecutor([passing(3), passing(4)]),
    )
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    with client.app.state.session_factory() as session:
        project = session.get_one(Project, pid)
        project.tests_found = {".": {"command": PYTEST, "from": "orchestrator", "at": "x"}}
        project.tests_green = {
            f". {PYTEST}": {"ran": 4, "skipped": 0, "at": "2026-12-15T00:00:00+00:00", "ids": None}
        }
        session.commit()
    cid, run_id = begin(client, project_dir)
    snap = wait_run(client, cid, run_id)
    answers = {
        c["provider_call_id"]: c["result"] for c in snap["tool_calls"] if c["name"] == "run_checks"
    }
    assert "4 → 3: 1 fewer tests ran" in answers["k311"], answers
    assert answers["k312"].startswith("CHECKS: green\n") and "fewer" not in answers["k312"], answers
    rows = said(settled(client, cid, run_id))
    assert not any("fewer" in text_ for text_, _state in rows), rows
    assert green(client) == [4]


def test_keep_n_as_the_counts_route_is_gone(make_client, wait_run, project_dir):
    # (16 Dec 2026: no click sets the count - the route goes, as Fix it's did: `test_no_end_check`)
    from tests.test_proof_end_scenarios import OWN

    client, _model = make_client([text("done")])
    cid, run_id = begin(client, project_dir)
    wait_run(client, cid, run_id)
    assert client.post(f"/api/runs/{run_id}/green/keep", headers=OWN).status_code in (404, 405)


def _pushed_on_tests(runner, session, ctx):
    """What a push now that waits for the tests is told and gets: its tests fact as the day's
    question states it (every record counting) and `push_ask.says`' reading of a judge's yes."""
    from datetime import datetime

    from app.judge import push_ask, push_judge
    from app.judge.push_ask import Word

    fact = runner._tests_fact(session, ctx, "c" * 40, push_judge.Sent([], datetime.min))
    words = "Push it when the tests pass."
    got = json.dumps(
        {
            "asks": "yes",
            "quote": words,
            "negated": False,
            "taken_back": False,
            "condition": "tests",
            "standing": False,
            "named": [],
            "why": "x",
        }
    )
    push = {"branch": "b", "remote": "origin", "to": "b", "in_hand": True, "tests": fact}
    return fact, push_ask.says(got, push, [Word("m0", words, True, True)], set())


def _chain(client, cid, head, project_dir, green):
    """Two woken answers of `head`'s chain, and the project's last passing runs `green`."""
    from app.db.models import Run

    with client.app.state.session_factory() as session:
        woken = [Run(conversation_id=cid, status="completed", woken_by=head) for _ in range(2)]
        session.add_all(woken)
        project = session.scalars(select(Project)).one()
        project.tests_green = green
        session.commit()
        return [one.id for one in woken]


def test_a_chain_of_woken_answers_is_held_to_the_count_it_began_with(
    make_client, wait_run, project_dir
):
    # (the review: a woken answer's run_checks says 196 → 184 and moves the count; a LATER woken
    # answer of the same chain runs it again - still 196 → 184 - and pushes: its card)
    from types import SimpleNamespace

    from app.agent.proof_mixin import Proof
    from app.checked.proof import TestRun

    client, _model = make_client([text("done")])
    cid, head = begin(client, project_dir)
    wait_run(client, cid, head)
    first, second = _chain(
        client, cid, head, project_dir, {f". {PYTEST}": {"ran": 196, "skipped": 0, "at": "x"}}
    )
    runner, run = client.app.state.runner, TestRun(PYTEST, ".", False)
    counts = {"passed": 184, "failed": 0, "skipped": 0}
    for one in (first, second):
        held = runner._proofs.setdefault(one, Proof())
        runner._green(SimpleNamespace(cid=cid, run_id=one), held, run, counts)
        said_now = [row["text"] for row in held.rows]
        assert "196 → 184: 12 fewer tests ran than at the last passing run" in said_now, said_now
    assert green(client) == [184]
    with client.app.state.session_factory() as session:
        fact, (leave, why) = _pushed_on_tests(
            runner, session, SimpleNamespace(cid=cid, run_id=second)
        )
    assert leave is None and "196 → 184" in why, (fact, why)


def test_a_second_rename_carries_the_count_the_chain_began_with(make_client, wait_run, project_dir):
    # (the review: `pytest` → `pytest tests/fast` says 196 → 20; → `pytest -q tests/fast` carried
    # the CURRENT 20 and said nothing - the chain's first count goes with each rename now)
    from types import SimpleNamespace

    from app.agent.proof_mixin import Proof
    from app.checked.proof import TestRun

    client, _model = make_client([text("done")])
    cid, run_id = begin(client, project_dir)
    wait_run(client, cid, run_id)
    with client.app.state.session_factory() as session:
        project = session.scalars(select(Project)).one()
        project.tests_found = {".": {"command": PYTEST, "from": "orchestrator", "at": "x"}}
        project.tests_green = {f". {PYTEST}": {"ran": 196, "skipped": 0, "at": "x"}}
        session.commit()
    runner, ctx = client.app.state.runner, SimpleNamespace(cid=cid, run_id=run_id)
    held = runner._proofs.setdefault(run_id, Proof())
    counts = {"passed": 20, "failed": 0, "skipped": 0}
    for line in (f"{PYTEST} tests/fast", "python -m pytest tests/fast"):
        runner._name_one(ctx, line, ".")
        held.rows = []  # (a pass strips the last one's count rows: `_proof_tests`)
        runner._green(ctx, held, TestRun(line, ".", False), counts)
        said_now = [row["text"] for row in held.rows]
        assert "196 → 20: 176 fewer tests ran than at the last passing run" in said_now, said_now
    with client.app.state.session_factory() as session:
        _fact, (leave, why) = _pushed_on_tests(runner, session, ctx)
    assert leave is None and "196 → 20" in why, why


def test_an_answer_that_ends_with_agents_at_work_keeps_its_drop_on_record(
    make_client, wait_run, project_dir
):
    # (the review: its Checked note held the "at work" row alone while the count had moved - the
    # drop was on no record a later push reads)
    from app.agent.proof_mixin import Proof
    from app.checked import proof

    client, _model = make_client([text("done")])
    cid, run_id = begin(client, project_dir)
    wait_run(client, cid, run_id)
    runner = client.app.state.runner
    drop = {"key": f". {PYTEST}", "what": "ran", "was": 196, "now": 184, "at": "x"}
    row = {**proof.row("count", "note", "196 → 184: drop", PYTEST), "count": drop}
    runner._proofs[run_id] = Proof(rows=[row], whole=True)
    runner._living[run_id] = {"an-agent"}
    try:
        with client.app.state.session_factory() as session:
            rows = runner._checked_rows(session, cid, run_id, "completed")
    finally:
        runner._living.pop(run_id, None)
        runner._proofs.pop(run_id, None)
    assert [one["kind"] for one in rows] == ["not_checked", "count"], rows
    assert rows[1]["count"] == drop, rows
