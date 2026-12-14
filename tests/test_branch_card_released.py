"""A branch's "Merge into" card closed while its agent's spawn_agent waits on it (live, 10 Dec
2026: a CLI Lead's turn stayed `waiting_approval` for 25 minutes with nothing to answer, both
merge rows "discarded" by nobody's click) - the wait is let go and its opener is told."""

from pathlib import Path

import pytest

from tests.conftest import Gate
from tests.test_chat_flow import text
from tests.test_dal_takim import github, repo, runtime  # noqa: F401  (fixtures)
from tests.test_git_view import run
from tests.test_parallel import until
from tests.test_session_agent import OWN, role_id, session_app  # noqa: F401  (a fixture)
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import (
    CHECK,
    LINES,
    LONG,
    STEERS,
    card,
    edit,
    needs_git,
    of,
    own_test,
    root_runs,
    start,
    steers,
)

pytestmark = needs_git

SPAWN = {"role": "Coder", "task": "fix two", "on_branch": "fix"}
PLAIN = {key: value for key, value in SPAWN.items() if key != "on_branch"}
KEPT_SAID = "card was closed without a word on it: its work is kept on a card"
TOLD = {"to": "Coder", "message": "and more"}
MOVED = (
    "koloni/fix moved since this card was shown ({old} → {new}): nothing was merged or "
    "discarded - "
    "look again at what it holds now"
)


def lines_of(spawn):
    """Where the Coder's line two is: in a plain copy, `.github/lines.txt` - a folder that steers
    agents, so its copy waits on its card at Auto-edit (0.2.0), where `lines.txt` would go in by
    itself; on a branch, `lines.txt` (a branch's card waits whatever it holds)."""
    return "lines.txt" if "on_branch" in spawn else STEERS


def coder(spawn=SPAWN):
    return [
        step(edit("two", "TWO-agent", path=lines_of(spawn))),
        text("A done"),
        text("nothing more"),
    ]


def committed(repo):
    (repo / "lines.txt").write_bytes(LINES.encode())
    steers(repo)
    (repo / "check.py").write_bytes(CHECK.encode())
    run(repo, "add", "-A")
    run(repo, "commit", "-qm", "lines")


def statuses(snap):
    return sorted(m["status"] for m in snap["merges"])


def given_up(session_app, wait_run, repo, tmp_path, spawn=SPAWN):
    """The tester's turn: a CLI Lead opens a Coder (answered at once, it goes on); the Coder's
    card asks; the Lead messages the Coder (a second card), then gives that call up (its tool
    timeout). The client, and the snapshot once the turn is over."""
    committed(repo)
    one, two = tmp_path / "one", tmp_path / "two"
    client, provider, _ = session_app(
        [
            {"call": "spawn_agent", "args": spawn},
            {"wait_for": str(one)},
            {"send": "message_agent", "args": TOLD},
            {"wait_for": str(two)},
            {"cancel": True},
            {"say": "Opened the pull request myself."},
        ],
        default_steps={"Coder": coder(spawn)},
        later_script=[{"say": "Read it."}],
        later_when="card was closed",
    )
    local = next(p for p in client.get("/api/providers").json() if p["name"] != "Session")
    client.patch(f"/api/roles/{role_id(client, 'Coder')}", json={"provider_id": local["id"]})
    pid = client.post("/api/projects", json={"root_path": str(repo)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    client.patch(
        f"/api/conversations/{cid}",
        json={
            "permission_mode": "auto_edit",
            "provider_id": provider["id"],
            "spawn_approval": "never",
        },
        headers=OWN,
    )
    run_id = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}).json()[
        "run"
    ]["id"]
    card(client, cid)
    one.touch()
    until(client, cid, lambda s: statuses(s) == ["pending", "pending"], timeout=LONG)
    two.touch()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", (snap["runs"][0], snap["merges"])
    return client, snap


def test_a_cli_leads_message_given_up_on_lets_the_spawns_card_go_and_the_turn_ends(
    session_app, wait_run, repo, tmp_path
):
    # Both cards closed with the branch's copy - the spawn's wait was never let go.
    _client, snap = given_up(session_app, wait_run, repo, tmp_path)
    assert statuses(snap) == ["discarded", "discarded"]
    (spawned,) = [t for t in snap["tool_calls"] if t["name"] == "spawn_agent"]
    assert spawned["status"] == "succeeded", spawned
    assert "card was closed without a word on it: nothing of it was taken in" in spawned["result"]
    assert "its branch koloni/fix stays" in spawned["result"], spawned["result"]
    assert run(repo, "branch", "--list", "koloni/fix").strip().endswith("koloni/fix")
    # (Its commit is titled by its branch, not by the task line its Lead wrote: that is below.)
    said = run(repo, "log", "-1", "--format=%s%n%b", "koloni/fix").splitlines()
    assert said[0] == "Coder: fix" and "fix two" in said and "Koloni-Agent: Coder" in said, said
    assert run(repo, "rev-parse", "--abbrev-ref", "HEAD") == "main"


def spawned_then_told(make_client, repo, spawn=SPAWN, **conversation):
    """An API Lead that opens a Coder on `koloni/fix` (or, `spawn`, in a plain copy) in the
    background and - once the test lets it, the Coder's card up - messages it to go on: a second
    card for the same copy."""
    committed(repo)
    held = Gate()
    lead = [
        step(call("spawn_agent", {**spawn, "background": True}, "s")),
        held.step(step(call("message_agent", TOLD, "m"))),
        text("done"),
        text("read its report"),
    ]
    client, _pid, cid, run_id = start(make_client, repo, coder(spawn), lead=lead, **conversation)
    card(client, cid)
    held.release()
    snap = until(client, cid, lambda s: statuses(s) == ["pending", "pending"], timeout=LONG)
    return client, cid, run_id, snap


@pytest.mark.parametrize(
    ("older", "decision", "became"),
    [(True, "approve", "applied"), (False, "approve", "applied"), (False, "reject", "rejected")],
)
def test_either_card_of_one_branch_decided_ends_the_other_and_the_turn(
    make_client, wait_run, repo, older, decision, became
):
    client, cid, run_id, snap = spawned_then_told(make_client, repo, permission_mode="auto_edit")
    cards = sorted(snap["merges"], key=lambda m: m["created_at"])
    mine = cards[0] if older else cards[1]
    assert client.post(f"/api/merges/{mine['id']}/{decision}").status_code == 200
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert statuses(snap) == sorted([became, "discarded"])


def test_a_plain_copys_two_take_in_cards_one_taken_ends_the_other_and_the_turn(
    make_client, wait_run, repo
):
    client, cid, run_id, snap = spawned_then_told(
        make_client, repo, PLAIN, permission_mode="auto_edit"
    )
    newer = max(snap["merges"], key=lambda m: m["created_at"])
    assert newer["branch"] is None
    assert client.post(f"/api/merges/{newer['id']}/approve").status_code == 200
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert statuses(snap) == ["applied", "discarded"]
    (told,) = [m for m in snap["messages"] if "card was closed" in (m["content"] or "")]
    assert "went in by another card of Coder's" in told["content"], told["content"]


def kept_then_taken(client, repo, snap):
    """A plain copy's work kept on a card as the turn ended: nothing of it in the project, its
    opener told so, and the kept card still answered - Take in takes it."""
    assert "TWO-agent" not in (repo / STEERS).read_text(), snap["merges"]
    said = [m["content"] or "" for m in snap["messages"]]
    spawned = [t["result"] or "" for t in snap["tool_calls"] if t["name"] == "spawn_agent"]
    assert any(KEPT_SAID in one for one in [*said, *spawned]), (said, spawned)
    (kept,) = [m for m in snap["merges"] if m["status"] == "kept"]
    assert client.post(f"/api/merges/{kept['id']}/approve", headers=OWN).status_code == 200
    assert "TWO-agent" in (repo / STEERS).read_text()


def test_a_cli_leads_message_given_up_on_keeps_a_plain_copys_work_and_the_turn_ends(
    session_app, wait_run, repo, tmp_path
):
    # In a plain copy the second card's Stop keeps the copy for the user's Take in
    # (`_stopped_in_copy`): the spawn's wait on the first card ends with it (review, 11 Dec 2026).
    client, snap = given_up(session_app, wait_run, repo, tmp_path, PLAIN)
    assert statuses(snap) == ["discarded", "kept"]
    (spawned,) = [t for t in snap["tool_calls"] if t["name"] == "spawn_agent"]
    assert KEPT_SAID in spawned["result"], spawned["result"]
    kept_then_taken(client, repo, snap)


def test_a_plain_copys_go_on_turn_failing_ends_its_waiting_cards_wait(make_client, wait_run, repo):
    # The first card waits; the Coder told to go on fails: its copy is kept (`_keep_stopped`), the
    # waiting card turned into the kept card - its wait was never let go (review, 11 Dec 2026).
    committed(repo)
    held = Gate()
    lead = [
        step(call("spawn_agent", {**PLAIN, "background": True}, "s")),
        held.step(step(call("message_agent", TOLD, "m"))),
        text("done"),
        text("read its report"),
        text("more"),
        text("more"),
    ]
    coder = [step(edit("two", "TWO-agent", path=STEERS)), text("A done"), RuntimeError("boom")]
    client, _pid, cid, run_id = start(
        make_client, repo, coder, lead=lead, permission_mode="auto_edit"
    )
    card(client, cid)
    held.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", (snap["runs"][0], snap["merges"])
    assert statuses(snap) == ["kept"]
    kept_then_taken(client, repo, snap)


def test_a_copy_kept_while_both_its_cards_wait_ends_both_waits(make_client, wait_run, repo):
    # Kept as a card's own take-in keeps it (a file it could not take, its check sent back, a copy
    # it cannot read: `_merge`'s `_keep_copy`) while the other card waits.
    client, cid, run_id, snap = spawned_then_told(
        make_client, repo, PLAIN, permission_mode="auto_edit"
    )
    owner = snap["merges"][0]["agent_id"]
    client.portal.call(client.app.state.runner._keep_copy, owner, "it holds files not taken")
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", (snap["runs"][0], snap["merges"])
    assert statuses(snap) == ["discarded", "kept"]
    kept_then_taken(client, repo, snap)


def test_a_word_on_its_way_as_the_copy_is_kept_takes_nothing_in(make_client, wait_run, repo):
    # Take in given, and the copy kept by another way before that wait wakes: no yes on a copy
    # that is no longer live - its work stays on the kept card.
    client, cid, run_id, snap = spawned_then_told(
        make_client, repo, PLAIN, permission_mode="auto_edit"
    )
    runner, one = client.app.state.runner, snap["merges"][0]

    def both():
        assert runner.decide_merge(one["id"], "approve")
        runner._keep_copy(one["agent_id"], "it holds files not taken")

    client.portal.call(both)
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", (snap["runs"][0], snap["merges"])
    assert statuses(snap) == ["discarded", "kept"]
    kept_then_taken(client, repo, snap)


def test_a_word_on_its_way_as_the_copy_is_dropped_takes_nothing_in(make_client, wait_run, repo):
    # Take in given, and the copy dropped (a Stop of its later turn) before that wait wakes: the
    # yes is not carried out on a copy that is gone - nothing reaches the project, no card waits.
    client, cid, run_id, snap = spawned_then_told(
        make_client, repo, PLAIN, permission_mode="auto_edit"
    )
    runner, one = client.app.state.runner, snap["merges"][0]

    def both():
        assert runner.decide_merge(one["id"], "approve")
        runner._drop_copy(one["agent_id"])

    client.portal.call(both)
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", (snap["runs"][0], snap["merges"])
    assert statuses(snap) == ["discarded", "discarded"]
    assert "TWO-agent" not in (repo / STEERS).read_text()
    said = [m["content"] or "" for m in snap["messages"]]
    assert any("card was closed without a word on it: nothing" in one for one in said), said


@pytest.mark.parametrize("spawn", [SPAWN, PLAIN], ids=["branch", "plain"])
def test_both_cards_decided_at_once_take_the_work_in_once(make_client, wait_run, repo, spawn):
    # Both words given before either wait wakes: the first closes the other card - nothing taken
    # twice, nothing from a copy that is gone.
    client, cid, run_id, snap = spawned_then_told(
        make_client, repo, spawn, permission_mode="auto_edit"
    )
    runner = client.app.state.runner
    one, two = (m["id"] for m in snap["merges"])
    heard = client.portal.call(
        lambda: [runner.decide_merge(one, "approve"), runner.decide_merge(two, "approve")]
    )
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", (snap["runs"][0], snap["merges"], heard)
    assert statuses(snap) == ["applied", "discarded"], heard
    assert (repo / lines_of(spawn)).read_text().count("TWO-agent") == 1
    if spawn is SPAWN:
        merged = run(repo, "log", "--format=%s", "main").splitlines()
        assert len([one for one in merged if one.startswith("Merge koloni/fix")]) == 1, merged
    assert heard == [True, False]


def reshown(client, cid, merge_id, ready=lambda merge: True):
    """The card `merge_id` shown again as its branch is now, saying it moved (`MOVED`)."""

    def moved(snap):
        (merge,) = [m for m in snap["merges"] if m["id"] == merge_id]
        said = (merge["branch"] or {}).get("note") or ""
        return merge["status"] == "pending" and "moved since this card" in said and ready(merge)

    snap = until(client, cid, moved, timeout=LONG)
    return next(m for m in snap["merges"] if m["id"] == merge_id)


def went_on(make_client, repo):
    """Card 1 waits; the Coder told to go on commits more on its branch (card 2). The client, the
    conversation's and the run's ids, card 1's, and the branch's tip card 1 showed and its tip now."""
    committed(repo)
    held = Gate()
    lead = [
        step(call("spawn_agent", {**SPAWN, "background": True}, "s")),
        held.step(step(call("message_agent", TOLD, "m"))),
        text("done"),
        text("read its report"),
    ]
    steps = [*coder()[:2], step(edit("five", "FIVE-agent", "f")), text("B done")]
    client, _pid, cid, run_id = start(
        make_client, repo, steps, lead=lead, permission_mode="auto_edit"
    )
    first, shown = card(client, cid)["id"], run(repo, "rev-parse", "koloni/fix")
    held.release()
    until(client, cid, lambda s: statuses(s) == ["pending", "pending"], timeout=LONG)
    tip = run(repo, "rev-parse", "koloni/fix")
    assert tip != shown
    return client, cid, run_id, first, shown, tip


def test_the_older_card_merges_only_what_it_showed_after_its_agent_went_on(
    make_client, wait_run, repo
):
    # Card 1 waits, the Coder told to go on commits more (card 2): Merge on card 1 merged the
    # branch as it was then - card 2's work too, never shown on card 1 (review, 11 Dec 2026).
    client, cid, run_id, first, shown, tip = went_on(make_client, repo)
    main = run(repo, "rev-parse", "main")
    assert client.post(f"/api/merges/{first}/approve").status_code == 200
    again = reshown(client, cid, first)
    assert again["branch"]["note"] == MOVED.format(old=shown[:7], new=tip[:7])
    assert "+FIVE-agent" in of(again)["diff"]  # (as the branch is now)
    assert run(repo, "rev-parse", "main") == main
    assert "TWO-agent" not in (repo / "lines.txt").read_text()
    tree = run(repo, "rev-parse", "koloni/fix^{tree}")
    assert client.post(f"/api/merges/{first}/approve").status_code == 200
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", (snap["runs"][0], snap["merges"])
    assert statuses(snap) == ["applied", "discarded"]
    assert run(repo, "rev-parse", "main^{tree}") == tree  # (exactly what the card showed)


def worktree_of(repo, branch="koloni/fix"):
    blocks = run(repo, "worktree", "list", "--porcelain").split("\n\n")
    (found,) = [one for one in blocks if f"branch refs/heads/{branch}" in one]
    return Path(found.splitlines()[0].removeprefix("worktree "))


@pytest.mark.parametrize("mode", ["auto_edit", "full_auto"])
def test_a_branch_moved_with_no_second_card_is_asked_again_and_checked_again(
    make_client, wait_run, repo, mode
):
    # A commit on the branch behind KOLONİ's back: any tip that is not the shown one asks again.
    # At Full auto the card asks as its check failed: Merge is the user's word there too (no
    # Orchestrator answers a Merge card: `questions_mixin.DELEGABLE`, `FULL_AUTO_CARDS`).
    committed(repo)
    lead = [step(call("spawn_agent", SPAWN, "s")), text("done")]
    steps = [step(edit("two", "TWO-agent")), own_test("TWO-agent", "behind"), text("A done")]
    client, _pid, cid, run_id = start(
        make_client, repo, steps, project=root_runs(), lead=lead, permission_mode=mode
    )
    merge = card(client, cid)
    assert merge["check"]["state"] == "failed", merge["check"]
    shown, main = run(repo, "rev-parse", "koloni/fix"), run(repo, "rev-parse", "main")
    there = worktree_of(repo)
    (there / "lines.txt").write_bytes((there / "lines.txt").read_bytes() + b"behind\n")
    run(there, "commit", "-qam", "behind")
    tip = run(repo, "rev-parse", "koloni/fix")
    said = client.post(f"/api/merges/{merge['id']}/approve")
    assert said.status_code == 200, said.json()
    again = reshown(client, cid, merge["id"], lambda m: m["check"]["state"] == "passed")
    assert again["branch"]["note"] == MOVED.format(old=shown[:7], new=tip[:7])
    assert run(repo, "rev-parse", "main") == main
    tree = run(repo, "rev-parse", "koloni/fix^{tree}")
    assert client.post(f"/api/merges/{merge['id']}/approve").status_code == 200
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", (snap["runs"][0], snap["merges"])
    assert statuses(snap) == ["applied"]
    assert run(repo, "rev-parse", "main^{tree}") == tree


def test_a_no_on_the_older_card_discards_nothing_it_did_not_show(make_client, wait_run, repo):
    # Discard on card 1 force-deleted the branch with card 2's commits, never shown on it - and
    # card 2 went with the word on card 1 (review, 11 Dec 2026).
    client, cid, run_id, first, shown, tip = went_on(make_client, repo)
    assert client.post(f"/api/merges/{first}/reject").status_code == 200
    again = reshown(client, cid, first)
    assert again["branch"]["note"] == MOVED.format(old=shown[:7], new=tip[:7])
    assert run(repo, "rev-parse", "koloni/fix") == tip
    run(repo, "merge-base", "--is-ancestor", shown, tip)  # (both commits still there)
    assert client.post(f"/api/merges/{first}/reject").status_code == 200
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", (snap["runs"][0], snap["merges"])
    assert statuses(snap) == ["discarded", "rejected"]
    assert run(repo, "branch", "--list", "koloni/fix") == ""


def test_the_way_chosen_on_a_word_that_only_shows_the_card_again_is_not_saved(
    make_client, wait_run, repo, github
):
    # The first finished branch on GitHub asks which way (at Full auto too): a yes on a moved
    # branch merges nothing, and the way it chose is not the project's yet.
    committed(repo)
    lead = [step(call("spawn_agent", SPAWN, "s")), text("done")]
    client, pid, cid, run_id = start(make_client, repo, coder()[:2], lead=lead)
    merge = card(client, cid)
    assert merge["branch"]["ask_way"]
    there = worktree_of(repo)
    (there / "lines.txt").write_bytes((there / "lines.txt").read_bytes() + b"behind\n")
    run(there, "commit", "-qam", "behind")
    yes = {"way": "merge", "shown": {}}
    assert client.post(f"/api/merges/{merge['id']}/approve", json=yes).status_code == 200
    reshown(client, cid, merge["id"])
    assert client.get(f"/api/projects/{pid}").json()["finish_way"] is None
    assert client.post(f"/api/merges/{merge['id']}/approve", json=yes).status_code == 200
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert statuses(snap) == ["applied"], snap["merges"]
    assert client.get(f"/api/projects/{pid}").json()["finish_way"] == "merge"
    assert "behind" in (repo / "lines.txt").read_text()
