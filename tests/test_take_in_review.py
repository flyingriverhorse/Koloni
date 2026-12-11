"""0.1.14 take_in, after its security review: a call names one piece and never an older namesake,
a Stop cannot split a take-in from its record, tests that did not vouch for the work keep it
waiting, take_in is a plain chat turn's the user started, and waiting work outlives Undo. Each
written failing first (the review's probes, `fca4e2da`)."""

import asyncio
import re

from app.agent import take_in_gates, waiting
from app.agent.take_in_texts import ALREADY_IN, MAY_IF_ASKED, NOTHING_WAITS, WAITS, WAITS_FOR_USER
from tests.test_agy_agent import agy_app  # noqa: F401  (fixtures)
from tests.test_chat_flow import text
from tests.test_claude_native import claude_app  # noqa: F401
from tests.test_copilot_agent import copilot_native  # noqa: F401
from tests.test_native_agent import native_app  # noqa: F401
from tests.test_parallel import until
from tests.test_session_agent import session_app  # noqa: F401
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import edit, lines, start
from tests.test_take_in_tool import (
    CODER,
    LONG,
    SPAWN,
    again,
    merges,
    model_of,
    offered,
    result_of,
    run,
    take,
    taken,
)


def handles(system: str, name: str = "Coder") -> list[str]:
    """The names the waiting list gives the pieces of `name` ("Coder #3f2a91")."""
    return re.findall(rf"^- ({re.escape(name)} #[0-9a-f]+) \(", system, re.MULTILINE)


# --- 1: a call names exactly one piece ----------------------------------------------------


def test_a_second_take_in_of_a_name_never_takes_an_older_namesake(
    make_client, wait_run, project_dir
):
    (project_dir / "other.txt").write_bytes(b"a\nb\n")
    client, cid, _snap = run(make_client, project_dir, wait_run, [SPAWN, text("look first")])
    model = model_of(client)
    model.by_agent["Coder"] += [step(edit("a", "A-agent", id="e9", path="other.txt")), text("ok")]
    model.by_agent["Lead"] += [
        step(call("spawn_agent", {"role": "Coder", "task": "other file"}, "s2")),
        take(id="t1"),
        take(id="t2"),
        text("in"),
    ]
    snap = again(client, cid, "change other.txt and put that in", wait_run)
    assert result_of(model, "t1") == taken()
    assert result_of(model, "t2") == ALREADY_IN.format(name="Coder")
    assert lines(project_dir)[1] == "two"  # turn 1's piece still waits
    assert sorted(merges(snap)) == ["applied", "kept"]


def test_an_older_piece_is_taken_in_by_the_handle_the_waiting_list_gives_it(
    make_client, wait_run, project_dir
):
    client, cid, _snap = run(make_client, project_dir, wait_run, [SPAWN, text("look first")])
    model = model_of(client)
    model.by_agent["Lead"] += [text("noted")]
    again(client, cid, "what waits?", wait_run)
    system = model.calls_of["Lead"][-1][0]["content"]
    (handle,) = handles(system)
    assert f"- {handle} (change line two): " in system and MAY_IF_ASKED in system
    model.by_agent["Lead"] += [take(agent=handle, said="ok, take it", id="t3"), text("in")]
    again(client, cid, "ok, take it", wait_run)
    assert result_of(model, "t3") == taken(earlier=True)
    assert lines(project_dir)[1] == "TWO-agent"


def test_a_name_that_fits_two_waiting_pieces_is_refused_with_their_handles(
    make_client, wait_run, project_dir
):
    (project_dir / "other.txt").write_bytes(b"a\nb\n")
    client, cid, _snap = run(make_client, project_dir, wait_run, [SPAWN, text("look first")])
    model = model_of(client)
    model.by_agent["Coder"] += [step(edit("a", "A-agent", id="e9", path="other.txt")), text("ok")]
    model.by_agent["Lead"] += [
        step(call("spawn_agent", {"role": "Coder", "task": "other file"}, "s2")),
        text("look first"),
    ]
    again(client, cid, "change other.txt, I'll look", wait_run)
    model.by_agent["Lead"] += [take(id="t3"), text("which?")]
    snap = again(client, cid, "ok, take it", wait_run)
    answer = result_of(model, "t3")
    shown = handles(model.calls_of["Lead"][-1][0]["content"])
    assert len(shown) == 2 and answer.startswith("WAITS: ") and all(h in answer for h in shown)
    assert lines(project_dir)[1] == "two" and (project_dir / "other.txt").read_bytes() == b"a\nb\n"
    assert merges(snap) == ["kept", "kept"]


def test_a_handle_of_no_waiting_piece_takes_nothing(make_client, wait_run, project_dir):
    client, _cid, _snap = run(
        make_client, project_dir, wait_run, [SPAWN, take(agent="Coder #abcdef", id="t"), text("x")]
    )
    assert result_of(model_of(client), "t") == WAITS.format(
        why=NOTHING_WAITS.format(name="Coder #abcdef")
    )
    assert lines(project_dir)[1] == "two"


# --- 2: a Stop cannot split the take-in from its record -----------------------------------


def test_a_stop_during_a_kept_pieces_take_in_leaves_it_in_and_on_record(
    monkeypatch, make_client, wait_run, project_dir
):
    from app.agent import AgentRunner

    real, armed = AgentRunner._seen_by_watchers, []

    async def stopped_here(self, ctx, paths, copy=None):
        if armed and paths:
            armed.clear()
            for run_id in list(self._tasks):
                self.cancel(run_id)  # (what the Stop button's route calls)
            await asyncio.sleep(0.05)
        return await real(self, ctx, paths, copy)

    monkeypatch.setattr(AgentRunner, "_seen_by_watchers", stopped_here)
    client, cid, _snap = run(make_client, project_dir, wait_run, [SPAWN, text("ready")])
    model = model_of(client)
    model.by_agent["Lead"] += [take(id="t2", said="tamam, al"), text("in")]
    armed.append(1)
    snap = again(client, cid, "tamam, al", wait_run)
    assert lines(project_dir)[1] == "TWO-agent"
    (merge,) = snap["merges"]
    assert merge["status"] == "applied" and merge["taken"]["by"] == "orchestrator", merge
    pid = snap["conversation"]["project_id"]
    rows = client.get(f"/api/projects/{pid}/decisions").json()["rows"]
    assert [one["kind"] for one in rows].count("take_in") == 1


# --- 3: what the tests said, as true ------------------------------------------------------


def test_tests_that_did_not_vouch_for_the_work_are_said_so_and_keep_it_waiting():
    held = {"command": "pytest x", "state": "not_run", "note": "not run: declined on its card"}
    stale = {"command": "pytest x", "state": "passed", "stale": True}
    said_held, said_stale = waiting.tests_of(held), waiting.tests_of(stale)
    assert said_held == "not run: declined on its card"
    assert said_stale.startswith("stale")
    for tests in (said_held, said_stale):
        for level in ("full_auto", "auto_edit", "ask"):
            for same in (True, False):
                assert take_in_gates.ceiling(level, same, tests) == (False, WAITS_FOR_USER)
    assert (
        waiting.tests_of({"command": "", "state": "not_run", "note": "none of its own"}) == "none"
    )


def test_a_kept_branch_waits_for_the_users_card():
    for level in ("full_auto", "ask"):
        for same in (True, False):
            open_, may = take_in_gates.ceiling(level, same, "passed", branch=True)
            assert open_ is (level == "full_auto" and same)
            assert open_ or may == WAITS_FOR_USER


# --- 4: take_in is a plain chat turn's the user started -----------------------------------


def test_a_turn_the_user_did_not_start_has_no_take_in_and_its_work_goes_as_before(
    make_client, wait_run, project_dir
):
    """Not from the app's own page (`Run.by_user` False - as a To-do task's, a story's or a ☾ Away
    job's turn): no take_in, no facts, the work's card asks as 0.1.13's does at Ask."""
    client, _pid, cid, run_id = start(
        make_client, project_dir, CODER, lead=[SPAWN, take(id="t9"), text("done")]
    )
    wait_run(client, cid, run_id, timeout=LONG)
    model = model_of(client)
    assert "take_in" in offered(model)  # (the user's own turn)
    client.patch(f"/api/conversations/{cid}", json={"permission_mode": "ask"})
    model.by_agent["Coder"] = [step(edit("three", "THREE-agent")), text("done")]
    model.by_agent["Lead"] += [SPAWN, take(id="t10"), text("done")]
    later = client.post(  # (not from the app's own page: not the user's word - `Run.by_user`)
        f"/api/conversations/{cid}/messages",
        json={"content": "more"},
        headers={"Origin": ""},  # (says nothing of where it is from: allowed only at Ask)
    ).json()
    snap = until(client, cid, lambda s: "pending" in merges(s), timeout=LONG)
    assert "take_in" not in {one["function"]["name"] for one in model.tool_args[-1] or []}
    pending = next(m for m in snap["merges"] if m["status"] == "pending")
    assert client.post(f"/api/merges/{pending['id']}/approve").status_code == 200
    snap = wait_run(client, cid, later["run"]["id"], timeout=LONG)
    assert result_of(model, "t10").startswith("error:")  # (a call it was not offered: refused)
    assert lines(project_dir)[2] == "THREE-agent"


# --- 5: waiting work outlives Undo --------------------------------------------------------


def test_a_waiting_piece_outlives_its_turns_end_and_undo_of_that_turn_discards_it(
    make_client, wait_run, project_dir
):
    """The turn's end forgets its agents (`_forget_turn` drops what copies are left): a waiting
    piece is kept before that, its folder on disk. Undo of the turn then discards it - as it
    discards any kept copy of the turn, by its own word ("discard its kept working copies")."""
    import pathlib

    client, _cid, snap = run(make_client, project_dir, wait_run, [SPAWN, text("ready")])
    (merge,) = snap["merges"]
    assert merge["status"] == "kept" and pathlib.Path(merge["kept_in"]).exists()
    assert client.post(f"/api/runs/{snap['runs'][0]['id']}/undo").status_code == 200
    after = client.get(f"/api/conversations/{snap['conversation']['id']}").json()
    assert [m["status"] for m in after["merges"]] == ["rejected"]
