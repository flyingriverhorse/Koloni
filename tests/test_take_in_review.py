"""0.2.0 take_in, after its two security reviews: a call names ONE card - by its handle, or by a
name that fits one takeable card and no other agent of this turn - an agent told to go on is no
card to take, a Stop never drops waiting work nor splits a take-in from its record, take_in is a
plain chat turn's the user started, and every Orchestrator kind is offered it (its sub-agents never). Each written failing first: the reviews'
probes (`scratchpad/rev-t1`, `rev-t1b`) on `fca4e2da` and `48ff7476`."""

import asyncio
import re
from functools import partial

import pytest

from app.agent.take_in_texts import (
    ALREADY_IN,
    CONFLICTED,
    GIT_IGNORES,
    HELD_NAMED,
    HELD_THEIRS,
    NOTHING_WAITS,
    TAKE_IN_SCHEMA,
    WAITS,
)
from tests.conftest import Gate
from tests.test_agy_agent import agy_app  # noqa: F401  (fixtures)
from tests.test_best_way import back, chat
from tests.test_chat_flow import not_the_users, text
from tests.test_claude_native import claude_app  # noqa: F401
from tests.test_copilot_agent import copilot_native  # noqa: F401
from tests.test_native_agent import native_app  # noqa: F401
from tests.test_parallel import until
from tests.test_plain_chat_scenarios import say
from tests.test_session_agent import session_app  # noqa: F401
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import (
    edit,
    git,
    lines,
    needs_git,
    repository,
    start,
)
from tests.test_take_in_tool import (
    CODER,
    LONG,
    SPAWN,
    again,
    merges,
    model_of,
    offered,
    plain,
    result_of,
    run,
    take,
    taken,
)

# Every agent of a plain chat's Orchestrator works on a git branch of its own (0.2.0).
start = partial(start, repo=True)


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
    assert plain(result_of(model, "t2")) == taken()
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
    repository(project_dir)
    client, _model = make_client({"Lead": [spawn, text("look first")], "Çoder": list(CODER)})
    client.headers["Origin"] = "http://127.0.0.1:8790"
    role(client, "Çoder")
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    settings = {"permission_mode": "full_auto"}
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
        said = result_of(model, f"t{i}")
        # (what does wait, by its handle: G25)
        assert said.startswith(f"WAITS: {NOTHING_WAITS.format(name=one)}, so nothing"), said
        assert said.endswith(f"take_in wants: Coder #{card[:6]}."), said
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
    assert plain(result_of(model, "t3")) == taken()
    assert (project_dir / "c.txt").read_bytes() == b"C\n"
    assert (project_dir / "b.txt").read_bytes() == b"b\n" and lines(project_dir)[1] == "two"


def test_two_agents_add_one_new_file_and_both_go_in(make_client, wait_run, project_dir):
    """K139, K140 (live, 27 Dec 2026): once the first piece was in, the second's NOTES.md read as the
    user's own file there though git tracks it by then: held back at every look, also once its agent
    had put the two together. And the agent that went on in an answer a report woke stood beside its
    earlier self: "Coder 2" named "more than one piece", with one listed."""
    gates = [Gate(), Gate()]

    def bg(name, id):
        given = {"role": "Coder", "task": f"notes of {name}", "background": True}
        return call("spawn_agent", given, id)

    def notes(words, id):
        return step(call("write_file", {"path": "NOTES.md", "content": words}, id))

    up = {"to": "Coder 2", "message": "bring your branch up to date", "bring_up": True}
    lead = [step(bg("one", "s1"), bg("two", "s2")), text("at work"), text("one is back")]
    lead += [take(id="t1"), take(agent="Coder 2", id="t2"), step(call("message_agent", up, "m"))]
    lead += [take(agent="Coder 2", id="t3"), text("both are in")]
    second = [
        *[notes("two\n", "w2"), gates[1].step(text("ok"))],
        *[step(call("read_file", {"path": "NOTES.md"}, "r")), notes("one\ntwo\n", "w3")],
        text("both stand in it"),
    ]
    first = [notes("one\n", "w1"), gates[0].step(text("ok"))]
    client, model = make_client({"Lead": lead, "Coder": first, "Coder 2": second})
    cid = chat(client, project_dir)
    wait_run(client, cid, say(client, cid, "both write a line into NOTES.md"), timeout=LONG)
    for at, gate in enumerate(gates, 1):
        gate.wait_partial()
        back(client, cid, gate, at)
    assert plain(result_of(model, "t1")) == taken(), result_of(model, "t1")
    clash = CONFLICTED.format(files="NOTES.md", name="Coder 2", into="main")
    assert result_of(model, "t2") == WAITS.format(why=clash), result_of(model, "t2")
    assert result_of(model, "t3").startswith("MERGED "), result_of(model, "t3")
    assert (project_dir / "NOTES.md").read_text() == "one\ntwo\n"


@pytest.mark.parametrize("name", ["NOTES.md", "notes.md"])
@pytest.mark.parametrize("git_has", ["tracked", "neither", "ignored", "tracked, ignored"])
def test_only_a_file_git_does_not_track_there_is_held_back(
    make_client, wait_run, project_dir, name, git_has
):
    """K139: the project got its NOTES.md while an agent made one. One git tracks is a clash as any;
    the user's own, which it does not, is never the branch's to write over - nor is one whose name
    differs in case alone, where the disk takes the two for one. Held once is not held for good.
    One git ignores is on no branch, so it holds nothing: the rest goes in, and its agent's report
    said already that it would not (K325)."""
    tracks, ignores = "tracked" in git_has, project_dir.parent / "ignores"
    held, theirs = Gate(), project_dir / "NOTES.md"

    def write(words, id):
        return step(call("write_file", {"path": name, "content": words}, id))

    coder = [step(edit("two", "TWO-agent")), write("agent's\n", "w1"), held.step(text("ok"))]
    coder += [step(call("read_file", {"path": name}, "r")), write("both\n", "w2"), text("both")]
    client, _pid, cid, run_id = start(
        make_client, project_dir, coder, lead=[SPAWN, take(id="t"), text("said")]
    )
    held.wait_partial()
    theirs.write_text("the user's\n")
    one = (project_dir / name).exists()  # (a disk that tells no case apart)
    git(project_dir, "config", "core.excludesFile", str(ignores))
    ignores.write_text("NOTES.md\n" if "ignored" in git_has else "")
    if tracks:
        git(project_dir, "add", "-f", "NOTES.md")
        git(project_dir, "commit", "-q", "-m", "the user's notes")
    held.release()
    wait_run(client, cid, run_id, timeout=LONG)
    model = model_of(client)
    said = result_of(model, "t")
    assert theirs.read_text() == "the user's\n", said
    if not one:
        return
    clash = CONFLICTED.format(files=name, name="Coder", into="main")
    if git_has == "tracked" and name == "NOTES.md":
        assert said == WAITS.format(why=clash)
        return
    if "ignored" in git_has:
        assert said.startswith("MERGED "), said
        assert GIT_IGNORES.format(files=name) in result_of(model, "s"), result_of(model, "s")
        return
    why = HELD_THEIRS.format(n=1, files=HELD_NAMED.format(files=name))
    assert said == WAITS.format(why=why), said
    if git_has == "neither" and name == "NOTES.md":  # the user has git track it; its agent goes on
        git(project_dir, "add", "NOTES.md")
        git(project_dir, "commit", "-q", "-m", "the user's notes")
        up = {"to": "Coder", "message": "bring your branch up to date", "bring_up": True}
        model.by_agent["Lead"] += [step(call("message_agent", up, "m")), take(id="t2"), text("ok")]
        again(client, cid, "git has my notes now, put the two together", wait_run)
        assert result_of(model, "t2") == WAITS.format(why=clash), result_of(model, "t2")


@pytest.mark.parametrize("how", ["deleted", "renamed", "the user has it tracked"])
def test_a_file_held_back_is_looked_at_again_though_its_agent_wrote_nothing(
    make_client, wait_run, project_dir, how
):
    held, gate, theirs = Gate(), Gate(), project_dir / "NOTES.md"
    notes = step(call("write_file", {"path": "NOTES.md", "content": "agent's\n"}, "w"))
    coder = [step(edit("two", "TWO-agent")), notes, held.step(text("ok")), gate.step(text("done"))]
    lead = [SPAWN, take(id="t"), text("said")]
    client, _pid, cid, run_id = start(make_client, project_dir, coder, lead=lead)
    held.wait_partial()
    theirs.write_text("the user's\n")
    held.release()
    wait_run(client, cid, run_id, timeout=LONG)
    model = model_of(client)
    why = HELD_THEIRS.format(n=1, files=HELD_NAMED.format(files="NOTES.md"))
    assert result_of(model, "t") == WAITS.format(why=why)
    if how == "the user has it tracked":
        git(project_dir, "add", "NOTES.md")
        git(project_dir, "commit", "-q", "-m", "the user's notes")
    right = step(call("message_agent", {"to": "Coder", "message": "put your NOTES.md right"}, "m"))
    model.by_agent["Lead"] += [right, take(id="t2"), text("ok")]
    run_id = say(client, cid, "its NOTES.md is in the way")
    gate.wait_partial()
    (copy,) = [one for one in client.app.state.runner._copies.values() if one is not None]
    if how == "deleted":
        (copy.root / "NOTES.md").unlink()
    elif how == "renamed":
        (copy.root / "NOTES.md").rename(copy.root / "AGENT_NOTES.md")
    gate.release()
    wait_run(client, cid, run_id, timeout=LONG)
    if how == "the user has it tracked":
        clash = CONFLICTED.format(files="NOTES.md", name="Coder", into="main")
        assert result_of(model, "t2") == WAITS.format(why=clash)
        return
    assert result_of(model, "t2").startswith("MERGED "), result_of(model, "t2")
    assert (project_dir / "AGENT_NOTES.md").exists() == (how == "renamed")
    assert theirs.read_text() == "the user's\n"


def test_an_agent_is_told_why_git_would_not_merge_and_can_settle_it(
    make_client, wait_run, project_dir
):
    """The user deleted the file it changed: git marks no lines of that, so bring_up merges nothing.
    Its branch made as the project's there, the rest of its work goes in."""
    held, gate = Gate(), Gate()
    more = step(call("write_file", {"path": "more.txt", "content": "new\n"}, "w"))
    coder = [step(edit("two", "TWO-agent")), more, held.step(text("ok")), gate.step(text("done"))]
    settle = {"to": "Coder", "message": "settle it", "bring_up": True}
    lead = [SPAWN, take(id="t"), step(call("message_agent", settle, "m")), take(id="t2")]
    client, _pid, cid, run_id = start(make_client, project_dir, coder, lead=[*lead, text("in")])
    held.wait_partial()
    git(project_dir, "rm", "-q", "lines.txt")
    git(project_dir, "commit", "-q", "-m", "the user deletes it")
    held.release()
    gate.wait_partial()
    (copy,) = [one for one in client.app.state.runner._copies.values() if one is not None]
    assert "TWO-agent" in (copy.root / "lines.txt").read_text()
    (copy.root / "lines.txt").unlink()
    gate.release()
    wait_run(client, cid, run_id, timeout=LONG)
    model = model_of(client)
    said = " ".join(str(m.get("content")) for m in model.calls_of["Coder"][-1])
    assert f"KOLONİ could not merge the project's main into your branch {copy.branch}: " in said
    assert "lines.txt clashes in no text lines (deleted on one side" in said, said[-900:]
    assert result_of(model, "t2").startswith("MERGED "), result_of(model, "t2")
    assert (project_dir / "more.txt").exists() and not (project_dir / "lines.txt").exists()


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
    answered (0.2.0's TAKEN) and its half-done edit went in. Its kept card is withdrawn as it goes on."""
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


# --- D: what the tool says is what it does ------------------------------------------------


def test_the_tool_offers_nothing_it_refuses():
    said = str(TAKE_IN_SCHEMA)
    assert "the recipe" not in said and "this turn" not in said
    # (0.2.1: a pull request and a discard are its own ways now - what it offers, it does)
    way = TAKE_IN_SCHEMA["function"]["parameters"]["properties"]["way"]
    assert way["enum"] == ["merge", "uncommitted", "pull_request", "discard", "back"]


# --- 4: take_in in every turn but a plan's (K1) --------------------------------------------


def test_a_turn_the_user_did_not_start_has_take_in_too_and_nothing_goes_in_by_itself(
    make_client, wait_run, project_dir
):
    """Not from the app's own page (`Run.by_user` False): take_in all the same (K1, 15 Dec 2026 -
    no answer takes work in by itself): its Coder works on a branch of its own, and the
    Orchestrator's take_in merges it - never KOLONİ by itself."""
    client, _pid, cid, run_id = start(
        make_client, project_dir, CODER, lead=[SPAWN, take(id="t9"), text("done")]
    )
    wait_run(client, cid, run_id, timeout=LONG)
    model = model_of(client)
    assert "take_in" in offered(model)  # (the user's own turn)
    client.patch(f"/api/conversations/{cid}", json={"permission_mode": "full_auto"})
    model.by_agent["Coder"] = [step(edit("three", "THREE-agent")), text("done")]
    model.by_agent["Lead"] += [SPAWN, take(id="t10"), text("done")]
    later = not_the_users(client, cid, "more")  # (not the user's word - `Run.by_user`)
    snap = wait_run(client, cid, later, timeout=LONG)
    assert "take_in" in {one["function"]["name"] for one in model.tool_args[-1] or []}
    assert "pending" not in merges(snap)
    assert result_of(model, "t10").startswith("MERGED ")  # (its branch, by take_in)
    assert lines(project_dir)[2] == "THREE-agent"
    (merge,) = [one for one in snap["merges"] if one["run_id"] == later]
    assert merge["taken"]["by"] == "orchestrator" and merge["branch"]["name"].startswith("koloni/")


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


# --- round 5: what went in, file by file; a part's root file -------------------------------


@needs_git
def test_a_part_agents_root_file_goes_in_with_its_branch_and_needs_no_reason(
    make_client, wait_run, tmp_path
):
    """A part's agent that changes a root file: once a part copy's file its part's check did not
    vouch for (a reason asked) - since K2 the agent works on a branch of the whole project, and
    the root file is on its card and merges with the rest, as any agent's."""
    from tests.test_claim_scenarios import write
    from tests.test_copy_part import parts_repo

    root = parts_repo(tmp_path / "repo")
    lead = [
        step(call("spawn_agent", {"role": "Coder", "task": "a note", "folder": "core/"}, "s")),
        take(id="t"),
        text("in"),
    ]
    coder = [step(write("notes.txt", "a root note\n", "w")), text("done")]
    client, _model = make_client({"Lead": lead, "Coder": coder})
    client.headers["Origin"] = "http://127.0.0.1:8790"
    pid = client.post("/api/projects", json={"root_path": str(root)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    settings = {"permission_mode": "full_auto"}
    client.patch(f"/api/conversations/{cid}", json=settings)
    snap = again(client, cid, "go", wait_run)
    went = result_of(model_of(client), "t")
    assert went.startswith("MERGED "), went
    assert (root / "notes.txt").read_text() == "a root note\n"
    (merge,) = snap["merges"]
    assert merge["status"] == "applied"
