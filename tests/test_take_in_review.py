"""0.1.14 take_in, after its two security reviews: a call names ONE card - by its handle, or by a
name that fits one takeable card and no other agent of this turn - an agent told to go on is no
card to take, a Stop never drops waiting work nor splits a take-in from its record, tests that did
not vouch for the work want the Orchestrator's reason (0.1.14's S1: once a lock), take_in is a plain chat turn's the user started, and every
Orchestrator kind is offered it (its sub-agents never). Each written failing first: the reviews'
probes (`scratchpad/rev-t1`, `rev-t1b`) on `fca4e2da` and `48ff7476`."""

import asyncio
import pathlib
import re

import pytest

from app.agent import take_in_gates, waiting
from app.agent.take_in_texts import (
    ALREADY_IN,
    MAY_IF_ASKED,
    NEEDS_WHY,
    NOTHING_WAITS,
    ROOT_OF_PART,
    TAKE_IN_SCHEMA,
    TAKEN_ON_REASON,
    TAKEN_PART,
    TESTS_FACT,
    WAITS,
)
from tests.conftest import Gate
from tests.test_agy_agent import agy_app  # noqa: F401  (fixtures)
from tests.test_chat_flow import text
from tests.test_claude_native import claude_app  # noqa: F401
from tests.test_copilot_agent import copilot_native  # noqa: F401
from tests.test_native_agent import native_app  # noqa: F401
from tests.test_parallel import until
from tests.test_session_agent import session_app  # noqa: F401
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import edit, lines, own_test, root_runs, start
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

WAITS_HEAD = WAITS.split("{why}")[0]


def handles(said: str, name: str = "Coder") -> list[str]:
    """The handles text gives the pieces of `name` ("Coder #3f2a91")."""
    return re.findall(rf"({re.escape(name)} #[0-9a-f]{{6}})", said)


def newest(snap):
    return max(snap["merges"], key=lambda m: m["created_at"])


# --- 1: a call names exactly one card -----------------------------------------------------


def test_a_name_that_fits_this_turns_piece_and_an_older_one_takes_neither(
    make_client, wait_run, project_dir
):
    """A name is taken only where it fits ONE takeable card (round 4); the facts name each piece by
    its card's handle, which takes it - once: then ALREADY IN."""
    (project_dir / "other.txt").write_bytes(b"a\nb\n")
    client, cid, _snap = run(make_client, project_dir, wait_run, [SPAWN, text("look first")])
    model = model_of(client)
    model.by_agent["Coder"] += [step(edit("a", "A-agent", id="e9", path="other.txt")), text("ok")]
    model.by_agent["Lead"] += [
        step(call("spawn_agent", {"role": "Coder", "task": "other file"}, "s2")),
        take(id="t1"),
        text("which?"),
    ]
    snap = again(client, cid, "change other.txt and put that in", wait_run)
    assert (
        result_of(model, "t1").startswith(WAITS_HEAD) and len(handles(result_of(model, "t1"))) == 2
    )
    assert lines(project_dir)[1] == "two" and (project_dir / "other.txt").read_bytes() == b"a\nb\n"
    handle = f"Coder #{newest(snap)['id'][:6]}"
    assert f"WAITS: {handle}'s work" in result_of(model, "s2")  # (the facts name it so)
    model.by_agent["Lead"] += [take(agent=handle, id="t2"), take(agent=handle, id="t3"), text("in")]
    again(client, cid, "put the other file in", wait_run)
    assert result_of(model, "t2") == taken(earlier=True)
    assert result_of(model, "t3") == ALREADY_IN.format(name=handle)
    assert (project_dir / "other.txt").read_bytes() == b"A-agent\nb\n"
    assert lines(project_dir)[1] == "two"


def role(client, name):
    tools = ["read_file", "edit_file", "write_file"]
    made = client.post(
        "/api/roles", json={"name": name, "description": "", "instructions": "", "tools": tools}
    )
    assert made.status_code == 201, made.text


def test_a_non_ascii_name_of_this_turn_never_takes_an_older_namesakes_piece(
    make_client, wait_run, project_dir
):
    """The review's probe: "Çoder" waits from turn 1; turn 2's "Çoder" changed nothing;
    take_in("Çoder") took turn 1's piece (a name compared in SQL one way, in Python another)."""
    spawn = step(call("spawn_agent", {"role": "Çoder", "task": "change line two"}, "s"))
    (project_dir / "lines.txt").write_bytes(b"one\ntwo\nthree\n")
    client, _model = make_client({"Lead": [spawn, text("look first")], "Çoder": list(CODER)})
    client.headers["Origin"] = "http://127.0.0.1:8790"
    role(client, "Çoder")
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    settings = {"permission_mode": "full_auto", "spawn_approval": "never"}
    client.patch(f"/api/conversations/{cid}", json=settings)
    again(client, cid, "go", wait_run)
    model = model_of(client)
    model.by_agent["Çoder"] += [text("nothing to change")]
    model.by_agent["Lead"] += [
        step(call("spawn_agent", {"role": "Çoder", "task": "look only"}, "s2")),
        take(agent="Çoder", id="t1"),
        text("x"),
    ]
    snap = again(client, cid, "have a look at the other thing", wait_run)
    assert result_of(model, "t1").startswith(WAITS_HEAD), result_of(model, "t1")
    assert lines(project_dir)[1] == "two" and merges(snap) == ["kept"]


def test_a_handle_matches_whole_or_not_at_all(make_client, wait_run, project_dir):
    client, cid, snap = run(make_client, project_dir, wait_run, [SPAWN, text("look first")])
    card = snap["merges"][0]["id"]
    model = model_of(client)
    # (Each try differs from the real handle whatever the random id: a wrong case only where its
    # first six hold a letter - an id of digits has none -, a foreign handle never its own.)
    wrong_case = [f"Coder #{card[:6].upper()}"] if card[:6].upper() != card[:6] else []
    foreign = "#abcdef" if card[:6] != "abcdef" else "#fedcba"
    tries = [f"Coder #{card[:3]}", *wrong_case, f"Tester #{card[:6]}", foreign]
    model.by_agent["Lead"] += [take(agent=one, id=f"t{i}") for i, one in enumerate(tries)]
    model.by_agent["Lead"] += [text("nothing")]
    again(client, cid, "take it?", wait_run)
    for i, one in enumerate(tries):
        assert result_of(model, f"t{i}") == WAITS.format(why=NOTHING_WAITS.format(name=one))
    assert lines(project_dir)[1] == "two"


def test_three_namesakes_are_named_by_their_handles_and_a_discarded_one_is_none(
    make_client, wait_run, project_dir
):
    """Three "Coder"s wait from three turns: a name alone lists all three; the user's Discard of
    one takes it out of the list; a handle takes exactly its own."""
    (project_dir / "b.txt").write_bytes(b"b\n")
    (project_dir / "c.txt").write_bytes(b"c\n")
    client, cid, _snap = run(make_client, project_dir, wait_run, [SPAWN, text("look")])
    model = model_of(client)
    for path, word in (("b.txt", "B"), ("c.txt", "C")):
        model.by_agent["Coder"] += [step(edit(path[0], word, path=path)), text("ok")]
        model.by_agent["Lead"] += [SPAWN, text("look")]
        again(client, cid, f"change {path}", wait_run)
    model.by_agent["Lead"] += [take(id="t1"), text("which?")]
    snap = again(client, cid, "take it", wait_run)
    assert len(handles(result_of(model, "t1"))) == 3
    first = min(snap["merges"], key=lambda m: m["created_at"])
    assert client.post(f"/api/merges/{first['id']}/reject").status_code == 200
    model.by_agent["Lead"] += [
        take(id="t2"),
        take(agent=handles(result_of(model, "t1"))[-1], id="t3"),
    ]
    model.by_agent["Lead"] += [text("in")]
    again(client, cid, "the last one", wait_run)
    assert len(handles(result_of(model, "t2"))) == 2  # (the discarded one is no card)
    assert result_of(model, "t3") == taken(earlier=True)
    assert (project_dir / "c.txt").read_bytes() == b"C\n"
    assert (project_dir / "b.txt").read_bytes() == b"b\n" and lines(project_dir)[1] == "two"


# --- A: an agent told to go on is no card to take ------------------------------------------


def after(gate, result):
    async def wait(_on_delta):
        while not gate._partial_seen.is_set():
            await asyncio.sleep(0.01)
        return result

    return wait


def test_an_agent_told_to_go_on_has_no_card_to_take_until_it_is_done(
    make_client, wait_run, project_dir
):
    """The review's probe: after message_agent(how "leave") the agent was at work, take_in
    answered TAKEN and its half-done edit went in. Its kept card is withdrawn as it goes on."""
    held = Gate()
    coder = [
        step(edit("two", "TWO-agent")),
        text("done"),
        step(edit("three", "THREE-half", id="e2")),
        held.step(step(edit("four", "FOUR-late", id="e3"))),
        text("done again"),
    ]
    leave = step(
        call("message_agent", {"to": "Coder", "message": "three and four", "how": "leave"}, "m")
    )
    lead = [SPAWN, leave, after(held, take(id="t")), text("ready"), text("ok"), text("ok2")]
    client, _pid, cid, run_id = start(make_client, project_dir, coder, lead=lead)
    held.wait_partial()
    assert until(
        client, cid, lambda s: any(t["name"] == "take_in" and t["result"] for t in s["tool_calls"])
    )
    assert lines(project_dir)[1:4] == ["two", "three", "four"]  # (nothing half-done went in)
    held.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert result_of(model_of(client), "t").startswith(WAITS_HEAD)
    assert lines(project_dir)[1:4] == ["two", "three", "four"]
    assert merges(snap)[-1] == "kept" and {f["path"] for f in newest(snap)["files"]} == {
        "lines.txt"
    }


# --- 2 and B: a Stop ---------------------------------------------------------------------


def test_a_stop_during_a_kept_pieces_take_in_leaves_it_in_and_on_record(
    monkeypatch, make_client, wait_run, project_dir
):
    """A Stop as the files are written: the decision and its record end together."""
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


def test_a_stop_as_the_agents_tests_run_keeps_its_work_on_its_card(
    make_client, wait_run, project_dir
):
    """The review's probe: a Stop while the agent's own tests ran, 5 s - answered, and the work
    went in after. Now nothing is taken in on that path, the tests are cut short and say so, and
    the work waits on its card - takeable only with the Orchestrator's reason (S1)."""
    body = "import time\ntime.sleep(5)\nassert True"
    coder = [step(edit("two", "TWO-agent")), own_test(body=body), text("Done.")]
    client, _pid, cid, run_id = start(
        make_client, project_dir, coder, lead=[SPAWN, take(id="t"), text("in")], project=root_runs()
    )
    until(client, cid, lambda s: any(c["status"] == "running" for c in s["commands"]), timeout=LONG)
    client.post(f"/api/runs/{run_id}/cancel")
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert lines(project_dir)[1] == "two"
    (merge,) = snap["merges"]
    assert merge["status"] == "kept" and merge["taken"]["waits"] is True
    tests = waiting.tests_of(merge["check"])
    assert tests.startswith("not run") and pathlib.Path(merge["kept_in"]).exists()
    model = model_of(client)
    # (the stopped turn's steps gone)
    model.by_agent["Lead"] = [
        take(id="t2"),
        take(id="t3", although="I read the change"),
        text("in"),
    ]
    snap = again(client, cid, "take it in", wait_run)
    assert result_of(model, "t2") == NEEDS_WHY.format(tests=tests)
    fact = TAKEN_ON_REASON.format(fact="its own tests did not run")
    assert result_of(model, "t3") == taken(files="2 files", earlier=True) + fact
    assert lines(project_dir)[1] == "TWO-agent"
    (merge,) = snap["merges"]
    assert (
        merge["taken"]["tests"] == "not_run" and merge["taken"]["although"] == "I read the change"
    )


@pytest.mark.parametrize("where", ["_copy_changes", "_own_check"])
def test_a_stop_before_its_tests_run_keeps_the_work_on_its_card(
    where, monkeypatch, make_client, wait_run, project_dir
):
    """The third review's probe: a Stop inside the facts' first looks left no card and the
    changes "discarded" - where 0.1.13's own way in keeps the copy. Now it is on its card."""
    from app.agent import AgentRunner

    real, armed = getattr(AgentRunner, where), [1]

    async def hooked(self, ctx, *args, **more):
        if armed and ctx.depth:
            armed.clear()
            self.cancel(ctx.run_id)  # (what the Stop button's route calls)
            await asyncio.sleep(0.05)
        return await real(self, ctx, *args, **more)

    monkeypatch.setattr(AgentRunner, where, hooked)
    client, _pid, cid, run_id = start(make_client, project_dir, CODER, lead=[SPAWN, text("ready")])
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert lines(project_dir)[1] == "two"
    (merge,) = snap["merges"]
    assert merge["status"] == "kept" and pathlib.Path(merge["kept_in"]).exists(), merge
    assert {c["status"] for c in snap["file_changes"]} == {"in_copy"}


def test_an_error_as_its_tests_run_keeps_the_work_on_its_card(
    monkeypatch, make_client, wait_run, project_dir
):
    """The third review's probe: an error from `_check` (the copy unread, a disk error) - the work
    ends on a card, as `_into_project` keeps one on an error."""
    from app.agent import AgentRunner

    async def broken(self, ctx, copy, files, check, *rest, **more):
        raise OSError(5, "made-up: the copy could not be read")

    monkeypatch.setattr(AgentRunner, "_check", broken)
    coder = [step(edit("two", "TWO-agent")), own_test("TWO-agent"), text("Done.")]
    client, _pid, cid, run_id = start(
        make_client, project_dir, coder, lead=[SPAWN, text("ready"), text("x")], project=root_runs()
    )
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert lines(project_dir)[1] == "two"
    (merge,) = snap["merges"]
    assert merge["status"] == "kept" and pathlib.Path(merge["kept_in"]).exists(), merge


def test_undo_of_the_turn_the_work_was_made_in_discards_it_and_the_turns_end_never_does(
    make_client, wait_run, project_dir
):
    """The turn's end forgets its agents (`_forget_turn` drops what copies are left): a waiting
    piece was kept before that, its folder on disk. Undo of that turn discards it - as it
    discards any kept copy of the turn ("discard its kept working copies")."""
    client, _cid, snap = run(make_client, project_dir, wait_run, [SPAWN, text("ready")])
    (merge,) = snap["merges"]
    assert merge["status"] == "kept" and pathlib.Path(merge["kept_in"]).exists()
    assert client.post(f"/api/runs/{snap['runs'][0]['id']}/undo").status_code == 200
    after_undo = client.get(f"/api/conversations/{snap['conversation']['id']}").json()
    assert [m["status"] for m in after_undo["merges"]] == ["rejected"]


# --- 3: what the tests said, as true; red work of an earlier turn --------------------------


def test_tests_that_did_not_vouch_for_the_work_are_said_so_and_want_a_reason():
    held = {"command": "pytest x", "state": "not_run", "note": "not run: declined on its card"}
    stale = {"command": "pytest x", "state": "passed", "stale": True}
    cut = {"command": "pytest x", "state": "failed", "note": "it was cut short before it ended"}
    said = [waiting.tests_of(one) for one in (held, stale, cut)]
    assert said[0] == "not run: declined on its card" and said[1].startswith("stale")
    assert said[2] == "not run: it was cut short before it ended"
    for tests in said:
        assert take_in_gates.unvouched(tests, None) == tests
        for level in ("full_auto", "auto_edit", "ask"):
            for same in (True, False):
                clause = take_in_gates.clause(level, same, tests)
                assert clause.endswith(TESTS_FACT.format(tests=tests))
    assert (
        waiting.tests_of({"command": "", "state": "not_run", "note": "none of its own"}) == "none"
    )


def test_red_work_of_an_earlier_turn_says_its_tests_failed_and_its_row_so(
    make_client, wait_run, project_dir
):
    coder = [step(edit("two", "TWO-agent")), own_test("NEVER-THERE"), text("Done.")]
    client, cid, _snap = run(
        make_client, project_dir, wait_run, [SPAWN, text("red")], coder=coder, project=root_runs()
    )
    red = f"{MAY_IF_ASKED} {TESTS_FACT.format(tests='failed')}"
    assert take_in_gates.clause("full_auto", False, "failed") == red
    assert take_in_gates.clause("ask", False, "passed") == MAY_IF_ASKED
    model = model_of(client)
    words = "the user said to put it in even so"
    model.by_agent["Lead"] += [take(id="t2"), take(id="t3", although=words), text("in")]
    snap = again(client, cid, "put it in even so", wait_run)
    assert red in model.calls_of["Lead"][-1][0]["content"]
    assert result_of(model, "t2") == NEEDS_WHY.format(tests="failed")
    fact = TAKEN_ON_REASON.format(fact="its own tests failed")
    assert result_of(model, "t3") == taken(files="2 files", earlier=True) + fact
    pid = snap["conversation"]["project_id"]
    rows = client.get(f"/api/projects/{pid}/decisions").json()["rows"]
    (row,) = [one for one in rows if one["kind"] == "take_in"]
    assert "although its own tests failed - on its own judgement" in row["what"]
    assert row["why"] == words


# --- D: what the tool says is what it does ------------------------------------------------


def test_the_tool_offers_nothing_it_refuses():
    said = str(TAKE_IN_SCHEMA)
    assert "the recipe" not in said and "this turn" not in said and "PULL REQUEST" not in said


# --- 4: take_in is a plain chat turn's the user started -----------------------------------


def test_a_turn_the_user_did_not_start_has_no_take_in_and_its_work_goes_as_before(
    make_client, wait_run, project_dir
):
    """Not from the app's own page (`Run.by_user` False - as a To-do task's, a story's or a ☾ Away
    job's turn, a plan's work turn, Fix it): no take_in, no facts, the work's card asks as
    0.1.13's does at Ask."""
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


# --- E: every Orchestrator kind is offered take_in; no sub-agent is ------------------------
# (Each CLI kind's stand-in: Claude Code as a session and natively, Codex natively, Copilot
# natively, agy. Qoder has none - retired, `test_qoder_retired`.)

OWN = {"Origin": "http://127.0.0.1:8790"}
HELLO = [{"say": "Hello."}]


def own_turn(client, project_dir, provider, wait_run):
    """A plain chat turn the user started from the app's own page, on `provider`."""
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}, headers=OWN)
    cid = client.post(f"/api/projects/{pid.json()['id']}/conversations", headers=OWN).json()["id"]
    level = {"permission_mode": "full_auto", "provider_id": provider["id"]}
    client.patch(f"/api/conversations/{cid}", json=level, headers=OWN)
    sent = client.post(f"/api/conversations/{cid}/messages", json={"content": "hi"}, headers=OWN)
    return wait_run(client, cid, sent.json()["run"]["id"], timeout=40)


def test_a_claude_code_session_orchestrator_is_offered_take_in(session_app, wait_run, project_dir):
    client, provider, _ = session_app(HELLO)
    own_turn(client, project_dir, provider, wait_run)
    assert "take_in" in session_app.record()["tools"]


def test_a_native_claude_code_orchestrator_is_offered_take_in(claude_app, wait_run, project_dir):
    client, provider, _ = claude_app(HELLO)
    own_turn(client, project_dir, provider, wait_run)
    assert "take_in" in claude_app.record()["tools"]


def test_a_native_codex_orchestrator_is_offered_take_in(native_app, wait_run, project_dir):
    client, provider, _ = native_app([{"koloni": "agents_at_work", "args": {}}, *HELLO])
    own_turn(client, project_dir, provider, wait_run)
    assert "take_in" in native_app.record()["tools"]


def test_a_copilot_orchestrator_is_offered_take_in(copilot_native, wait_run, project_dir):
    client, provider = copilot_native(HELLO)
    own_turn(client, project_dir, provider, wait_run)
    assert "take_in" in copilot_native.record()["tools"]


def test_an_agy_orchestrator_is_offered_take_in(agy_app, wait_run, project_dir):
    client, provider, _ = agy_app([{"say": "hello"}], asked=None)
    own_turn(client, project_dir, provider, wait_run)
    assert "take_in" in agy_app.record()["tools"]


def test_a_sub_agent_is_never_offered_take_in(session_app, wait_run, project_dir):
    """A Claude Code session as the sub-agent (its kind's tools as sent to it), under the suite's
    own Orchestrator: no take_in - it is the Orchestrator's (`_at_work_open`: depth 0)."""
    from tests.test_session_agent import role_id

    client, provider, default = session_app(HELLO, default_steps={"Lead": [SPAWN, text("done")]})
    client.patch(f"/api/roles/{role_id(client, 'Coder')}", json={"provider_id": provider["id"]})
    local = next(p for p in client.get("/api/providers").json() if p["name"] != "Session")
    own_turn(client, project_dir, local, wait_run)
    assert "take_in" not in session_app.record()["tools"]
    assert any(one["function"]["name"] == "take_in" for one in default.tool_args[0] or [])


# --- round 5: what went in, file by file; a part copy's root file -------------------------


def test_one_file_that_cannot_be_written_is_said_and_only_the_other_is_on_record(
    monkeypatch, make_client, wait_run, project_dir
):
    """The third review's probe: one file failed to write, the answer said "Nothing was taken in"
    with the other file in the project, and no row of Decided for you."""
    from app.agent import AgentRunner

    real = AgentRunner._apply_file

    def one_fails(self, ctx, copy, ws, path, together):
        if path == "other.txt":
            raise PermissionError(13, "made-up: the file is open elsewhere")
        return real(self, ctx, copy, ws, path, together)

    monkeypatch.setattr(AgentRunner, "_apply_file", one_fails)
    (project_dir / "other.txt").write_bytes(b"a\nb\n")
    coder = [
        step(edit("two", "TWO-agent")),
        step(edit("a", "A-agent", id="e2", path="other.txt")),
        text("done"),
    ]
    client, _cid, snap = run(
        make_client,
        project_dir,
        wait_run,
        [SPAWN, take(id="t", said="ok"), text("in")],
        coder=coder,
    )
    answer = result_of(model_of(client), "t")
    assert answer.startswith(TAKEN_PART.split("{")[0]) and "lines.txt" in answer, answer
    assert "other.txt" in answer and "made-up: the file is open elsewhere" in answer
    assert (
        lines(project_dir)[1] == "TWO-agent"
        and (project_dir / "other.txt").read_bytes() == b"a\nb\n"
    )
    (merge,) = snap["merges"]
    assert merge["taken"]["by"] == "orchestrator" and merge["status"] == "kept"
    pid = snap["conversation"]["project_id"]
    rows = client.get(f"/api/projects/{pid}/decisions").json()["rows"]
    assert [one["what"][:52] for one in rows if one["kind"] == "take_in"] == [
        "Took Coder's work into the project (1 file, no tests"
    ]


def test_a_card_partly_taken_by_the_user_is_stamped_only_with_what_take_in_brought(
    make_client, wait_run, project_dir
):
    (project_dir / "other.txt").write_bytes(b"a\nb\n")
    coder = [
        step(edit("two", "TWO-agent")),
        step(edit("a", "A-agent", id="e2", path="other.txt")),
        text("done"),
    ]
    client, cid, snap = run(make_client, project_dir, wait_run, [SPAWN, text("ready")], coder=coder)
    (merge,) = snap["merges"]
    done = client.post(f"/api/merges/{merge['id']}/approve", json={"files": ["other.txt"]})
    assert done.status_code == 200, done.text
    model = model_of(client)
    model.by_agent["Lead"] += [take(id="t2"), text("in")]
    snap = again(client, cid, "the rest too", wait_run)
    assert result_of(model, "t2").startswith("TAKEN: ")
    (merge,) = snap["merges"]
    assert merge["status"] == "applied"
    pid = snap["conversation"]["project_id"]
    rows = client.get(f"/api/projects/{pid}/decisions").json()["rows"]
    (row,) = [one for one in rows if one["kind"] == "take_in"]
    assert row["what"].startswith("Took Coder's work into the project (1 file,"), row["what"]


def test_a_part_copys_root_file_needs_a_reason(make_client, wait_run, tmp_path):
    """A part's copy that changes a root file: its part's check does not vouch for that file -
    once kept for the user's card, now a fact the Orchestrator takes it in over with its reason."""
    from tests.test_claim_scenarios import write
    from tests.test_part_root import two_parts

    root = two_parts(tmp_path / "repo")
    lead = [
        step(call("spawn_agent", {"role": "Coder", "task": "a note", "folder": "core/"}, "s")),
        take(id="t"),
        take(id="t2", although="a plain note, nothing a test runs"),
        text("in"),
    ]
    coder = [step(write("notes.txt", "a root note\n", "w")), text("done")]
    client, _model = make_client({"Lead": lead, "Coder": coder})
    client.headers["Origin"] = "http://127.0.0.1:8790"
    pid = client.post("/api/projects", json={"root_path": str(root)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    settings = {"permission_mode": "full_auto", "spawn_approval": "never"}
    client.patch(f"/api/conversations/{cid}", json=settings)
    snap = again(client, cid, "go", wait_run)
    assert result_of(model_of(client), "t") == NEEDS_WHY.format(tests=ROOT_OF_PART)
    went = result_of(model_of(client), "t2")
    assert went.startswith(taken()) and "from a part's copy" in went, went
    assert (root / "notes.txt").read_text() == "a root note\n"
    (merge,) = snap["merges"]
    assert merge["status"] == "applied" and merge["taken"]["tests"] == "root"
