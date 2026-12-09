"""An old chat's comparison (slice 54) after its ways in are gone: rows a comparison left in the
database still read, an open one can still be chosen or discarded, and the guards around it
hold. Every row is put into the database by hand - never through the POST that started a
comparison, nor the runtime that ran its sides - so these stay true once both are deleted."""

import hashlib
import os
import time
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.config import load_settings
from app.db.models import Agent, Compare, FileChange, Merge, Message, Run, Topic, now
from app.main import create_app
from app.workspace import copies
from tests.conftest import scaled
from tests.fakes import ScriptedModel
from tests.keyed import TestClient
from tests.test_chat_flow import text
from tests.test_copy_scenarios import seen

ORIGIN = {"Origin": "http://127.0.0.1:8790"}
ASKED = "make greeting.txt"
# (provider id, provider name, model, answer, what it wrote)
SIDES = (
    ("pa", "Alpha", "alpha-1", "Alpha made it.", b"alpha\n"),
    ("pb", "Beta", "beta-1", "Beta made it.", b"beta\n"),
)


def chat(client, project_dir) -> str:
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    return client.post(f"/api/projects/{pid}/conversations").json()["id"]


def _kept_copy(client, project_dir, agent_id: str, data: bytes) -> copies.Copy:
    """A side's copy as a comparison kept it: its file written, its links gone."""
    runtime = client.app.state.runner.settings.runtime_root
    made = copies.make(project_dir, runtime, copies.free(runtime, agent_id))
    (made.root / "greeting.txt").write_bytes(data)
    copies.unlink(runtime, made.name)
    made.save()
    return made


def _side(session, client, project_dir, cid, topic_id, compare_id, side, card) -> str:
    """One side's turn, as a finished side left it: the message, the Lead and its answer, and
    what it wrote - kept for the choice (`card` "kept"), taken ("applied"), thrown away
    ("rejected"), or nothing written (None)."""
    _pid, provider, model, answer, data = side
    began = now() - timedelta(minutes=1)
    run = Run(
        conversation_id=cid,
        topic_id=topic_id,
        status="completed",
        model_id=model,
        compare_id=compare_id,
        started_at=began,
        ended_at=began + timedelta(seconds=3),
    )
    session.add(run)
    session.flush()
    lead = Agent(
        run_id=run.id,
        role_name="Lead",
        name="Lead",
        tools=[],
        depth=0,
        status="completed",
        provider_name=provider,
        model_id=model,
        started_at=began,
        ended_at=began + timedelta(seconds=3),
    )
    session.add(lead)
    session.flush()
    session.add_all(
        [
            Message(conversation_id=cid, run_id=run.id, role="user", content=ASKED),
            Message(
                conversation_id=cid,
                run_id=run.id,
                agent_id=lead.id,
                role="assistant",
                content=answer,
            ),
        ]
    )
    if card is None:
        return run.id
    was = project_dir / "greeting.txt"  # (there already: the side changed it, from what it was)
    before = was.read_bytes() if was.exists() else None
    one = {"path": "greeting.txt", "kind": "new" if before is None else "changed", "state": "ready"}
    kept_in = None
    if card == "kept":
        made = _kept_copy(client, project_dir, lead.id, data)
        kept_in, one["shown"] = str(made.root), list(made.sides("greeting.txt"))
        lead.copy = {"state": "own", "tree": kept_in}
    session.add_all(
        [
            Merge(
                run_id=run.id,
                agent_id=lead.id,
                status="interrupted" if card == "kept" else card,
                files=[{**one, "state": "applied"} if card == "applied" else one],
                kept_in=kept_in,
            ),
            FileChange(
                run_id=run.id,
                agent_id=lead.id,
                path="greeting.txt",
                kind="create" if before is None else "modify",
                before_content=before and before.decode(),
                before_sha=before and hashlib.sha256(before).hexdigest(),
                after_content=data.decode(),
                after_sha=hashlib.sha256(data).hexdigest(),
                status="in_copy" if card == "kept" else card,
            ),
        ]
    )
    return run.id


def seeded(client, project_dir, cid=None, status="open", chosen=None, cards=("kept", "kept")):
    """A comparison of two sides in the chat `cid` (a new one in `project_dir`): its id, the
    chat's, and the sides' turns. `chosen`: the index of the side the user chose."""
    cid = cid or chat(client, project_dir)
    with client.app.state.session_factory() as session:
        topic = Topic(conversation_id=cid, title=ASKED)
        compare = Compare(conversation_id=cid, sides=[], status=status)
        session.add_all([topic, compare])
        session.flush()
        runs = [
            _side(session, client, project_dir, cid, topic.id, compare.id, side, card)
            for side, card in zip(SIDES, cards, strict=True)
        ]
        compare.sides = [
            {"provider_id": side[0], "model_id": None, "run_id": run_id}
            for side, run_id in zip(SIDES, runs, strict=True)
        ]
        if chosen is not None:
            compare.chosen_run_id = runs[chosen]
        session.commit()
        return compare.id, cid, runs


def merges_of(client, cid) -> dict[str, dict]:
    return {m["run_id"]: m for m in client.get(f"/api/conversations/{cid}").json()["merges"]}


def kept_folders(client, cid) -> list[str]:
    return [m["kept_in"] for m in merges_of(client, cid).values() if m["kept_in"]]


def test_an_old_decided_comparison_reads_with_both_sides_and_its_pick(make_client, project_dir):
    client, _model = make_client([])
    compare_id, cid, (alpha, beta) = seeded(
        client, project_dir, status="chosen", chosen=1, cards=("rejected", "applied")
    )
    seen = client.get(f"/api/compares/{compare_id}")
    assert seen.status_code == 200, seen.text
    seen = seen.json()
    assert (seen["conversation_id"], seen["status"], seen["chosen_run_id"]) == (cid, "chosen", beta)
    got = {
        side["run_id"]: (
            side["provider_id"],
            side["model_id"],
            side["status"],
            side["answer"],
            side["changed_files"],
            side["kept"],
        )
        for side in seen["sides"]
    }
    assert got == {
        alpha: ("pa", "alpha-1", "completed", "Alpha made it.", ["greeting.txt"], False),
        beta: ("pb", "beta-1", "completed", "Beta made it.", ["greeting.txt"], False),
    }
    assert all(side["seconds"] == 3 for side in seen["sides"])
    # Its turns are in the chat as they were, each with the comparison's id.
    runs = {r["id"]: r for r in client.get(f"/api/conversations/{cid}").json()["runs"]}
    assert {runs[alpha]["compare_id"], runs[beta]["compare_id"]} == {compare_id}
    assert client.get("/api/compares/no-such-one").status_code == 404


def test_later_turns_see_only_the_chosen_side_of_an_old_comparison(
    make_client, wait_run, project_dir
):
    client, model = make_client([text("Later.")])
    _compare_id, cid, (_alpha, _beta) = seeded(
        client, project_dir, status="chosen", chosen=1, cards=(None, None)
    )
    posted = client.post(
        f"/api/conversations/{cid}/messages", json={"content": "and now?"}, headers=ORIGIN
    )
    assert posted.status_code == 201, posted.text
    wait_run(client, cid, posted.json()["run"]["id"])
    later = "\n".join(str(m.get("content")) for m in model.calls[-1][1:])  # (not the prompt)
    assert "Beta made it." in later and "Alpha made it." not in later, later
    assert later.count(ASKED) == 1, later  # the chosen side's message, once


def test_an_old_open_comparison_can_be_chosen_and_the_other_side_is_thrown_away(
    make_client, project_dir
):
    client, _model = make_client([])
    compare_id, cid, (alpha, beta) = seeded(client, project_dir)
    folders = kept_folders(client, cid)
    assert len(folders) == 2
    seen = client.get(f"/api/compares/{compare_id}").json()
    assert seen["status"] == "ready" and all(side["kept"] for side in seen["sides"])
    assert not (project_dir / "greeting.txt").exists()

    chosen = client.post(
        f"/api/compares/{compare_id}/choose", json={"run_id": alpha}, headers=ORIGIN
    )
    assert chosen.status_code == 200, chosen.text
    assert (chosen.json()["status"], chosen.json()["chosen_run_id"]) == ("chosen", alpha)
    assert (project_dir / "greeting.txt").read_bytes() == b"alpha\n"
    after = merges_of(client, cid)
    assert (after[alpha]["status"], after[beta]["status"]) == ("applied", "rejected"), after
    assert not any(os.path.exists(folder) for folder in folders)
    with client.app.state.session_factory() as session:
        statuses = {change.run_id: change.status for change in session.scalars(select(FileChange))}
    assert statuses == {alpha: "applied", beta: "rejected"}
    # Chosen once: a second choice is refused and changes nothing.
    again = client.post(f"/api/compares/{compare_id}/choose", json={"run_id": beta}, headers=ORIGIN)
    assert again.status_code == 409 and "chosen already" in again.json()["detail"]
    assert (project_dir / "greeting.txt").read_bytes() == b"alpha\n"


def test_an_old_open_comparison_can_be_discarded(make_client, project_dir):
    client, _model = make_client([])
    compare_id, cid, (alpha, beta) = seeded(client, project_dir)
    folders = kept_folders(client, cid)
    thrown = client.post(f"/api/compares/{compare_id}/discard", headers=ORIGIN)
    assert thrown.status_code == 200, thrown.text
    assert thrown.json()["status"] == "discarded" and thrown.json()["chosen_run_id"] is None
    assert not (project_dir / "greeting.txt").exists()
    after = merges_of(client, cid)
    assert (after[alpha]["status"], after[beta]["status"]) == ("rejected", "rejected"), after
    assert not any(os.path.exists(folder) for folder in folders)
    # Only from the app's own page.
    other, _cid, _runs = seeded(client, project_dir)
    refused = client.post(
        f"/api/compares/{other}/discard", headers={"Origin": "http://elsewhere.example"}
    )
    assert refused.status_code == 403
    assert client.get(f"/api/compares/{other}").json()["status"] == "ready"


def test_a_sides_card_is_refused_outside_its_comparison(make_client, project_dir):
    client, _model = make_client([])
    _compare_id, cid, (alpha, _beta) = seeded(client, project_dir)
    card = merges_of(client, cid)[alpha]
    for decision, body in (("approve", {"choices": {}}), ("reject", None)):
        refused = client.post(f"/api/merges/{card['id']}/{decision}", json=body, headers=ORIGIN)
        assert refused.status_code == 409, (decision, refused.text)
        assert "one side of a comparison" in refused.json()["detail"]
    assert merges_of(client, cid)[alpha]["status"] == "kept"
    assert not (project_dir / "greeting.txt").exists()

    # Chosen, where throwing the other side away broke off: its card is only thrown away.
    _compare_id, cid, (_alpha, beta) = seeded(
        client, project_dir, status="chosen", chosen=0, cards=("applied", "kept")
    )
    loser = merges_of(client, cid)[beta]
    taken = client.post(f"/api/merges/{loser['id']}/approve", json={"choices": {}}, headers=ORIGIN)
    assert taken.status_code == 409 and "one side of a comparison" in taken.json()["detail"]
    thrown = client.post(f"/api/merges/{loser['id']}/reject", headers=ORIGIN)
    assert thrown.status_code == 200, thrown.text
    assert merges_of(client, cid)[beta]["status"] == "rejected"
    assert not (project_dir / "greeting.txt").exists()


def test_a_chat_with_an_open_comparison_is_not_moved_and_one_with_its_copies_is_not_deleted(
    make_client, project_dir, tmp_path
):
    """`conversations._left_in` names an open comparison when the chat's folder would change;
    deleting looks at the sides' kept copies (`_copy_waits`), not at the comparison itself."""
    client, _model = make_client([])
    other = tmp_path / "other"
    other.mkdir()
    there = client.post("/api/projects", json={"root_path": str(other)}).json()["id"]
    # Sides that changed nothing: only the comparison holds the chat.
    compare_id, cid, _runs = seeded(client, project_dir, cards=(None, None))
    moved = client.patch(f"/api/conversations/{cid}", json={"project_id": there}, headers=ORIGIN)
    assert moved.status_code == 409, moved.text
    assert "has a comparison waiting in" in moved.json()["detail"]
    assert client.post(f"/api/compares/{compare_id}/discard", headers=ORIGIN).status_code == 200
    moved = client.patch(f"/api/conversations/{cid}", json={"project_id": there}, headers=ORIGIN)
    assert moved.status_code == 200, moved.text

    # Sides whose copies wait for the choice: the archived chat is not deleted.
    compare_id, cid, _runs = seeded(client, project_dir)
    client.patch(f"/api/conversations/{cid}", json={"archived": True}, headers=ORIGIN)

    def delete():
        return client.post("/api/conversations/delete", json={"ids": [cid]}, headers=ORIGIN)

    refused = delete().json()
    assert refused["deleted"] == [], refused
    assert "still yours to take in or discard" in refused["refused"][0]["why"]
    assert client.post(f"/api/compares/{compare_id}/discard", headers=ORIGIN).status_code == 200
    assert delete().json()["deleted"] == [cid]


def test_undo_waits_for_an_open_comparisons_choice(make_client, project_dir):
    client, _model = make_client([])
    compare_id, _cid, (alpha, _beta) = seeded(client, project_dir)
    for method in (client.get, client.post):
        early = method(f"/api/runs/{alpha}/undo", headers=ORIGIN)
        assert early.status_code == 409, early.text
        assert "waits for your choice" in early.json()["detail"]
    chosen = client.post(
        f"/api/compares/{compare_id}/choose", json={"run_id": alpha}, headers=ORIGIN
    )
    assert chosen.status_code == 200, chosen.text
    assert (project_dir / "greeting.txt").read_bytes() == b"alpha\n"
    undone = client.post(f"/api/runs/{alpha}/undo", headers=ORIGIN)
    assert undone.status_code == 200 and undone.json()["revert"] == ["greeting.txt"], undone.text
    assert not (project_dir / "greeting.txt").exists()


def test_the_record_counts_old_comparisons_chosen(make_client, project_dir):
    client, _model = make_client([])
    _id, cid, _runs = seeded(
        client, project_dir, status="chosen", chosen=1, cards=("rejected", "applied")
    )
    seeded(client, project_dir, cid=cid, status="discarded", cards=(None, None))
    seeded(client, project_dir, cid=cid, cards=(None, None))  # open: not counted yet
    rows = {row["model_id"]: row for row in client.get("/api/record").json()["rows"]}
    assert rows["alpha-1"]["compared"] == {"chosen": 0, "not_chosen": 2}
    assert rows["beta-1"]["compared"] == {"chosen": 1, "not_chosen": 1}


NOTE = '[{"text": "The greeting is spelled merhaba.", "about": "greeting"}]'


@pytest.fixture
def beta_notes(settings_env):
    """An app whose provider "Beta" (the chosen side's) is its fast model too: the one asked for
    notes. Returns the client and Beta's model."""
    beta = ScriptedModel([text(NOTE)], model_id="beta-1")
    app = create_app(load_settings(settings_env), model=ScriptedModel([]), clients={"Beta": beta})
    with TestClient(app, base_url="http://127.0.0.1:8790", headers=ORIGIN) as client:
        made = client.post(
            "/api/providers",
            json={
                "name": "Beta",
                "kind": "openai_compat",
                "base_url": "http://127.0.0.1:9/v1",
                "model_id": "beta-1",
            },
        ).json()
        fast = {"for_agents": True, "models": [{"name": "beta-1", "tier": "fast"}]}
        assert client.patch(f"/api/providers/{made['id']}", json=fast).status_code == 200
        yield client, beta


def test_the_chosen_side_of_an_old_comparison_is_noted_at_the_choice(beta_notes, project_dir):
    client, beta = beta_notes
    compare_id, _cid, (_alpha, chosen) = seeded(client, project_dir)
    pid = client.get("/api/projects").json()[0]["id"]
    assert client.patch(f"/api/projects/{pid}", json={"auto_notes": True}).status_code == 200
    assert client.get(f"/api/projects/{pid}/memory").json()["journal"] == []
    picked = client.post(f"/api/compares/{compare_id}/choose", json={"run_id": chosen})
    assert picked.status_code == 200, picked.text
    deadline = time.monotonic() + scaled(5)
    while not (journal := client.get(f"/api/projects/{pid}/memory").json()["journal"]):
        assert time.monotonic() < deadline, client.get(f"/api/projects/{pid}").json()
        time.sleep(0.02)
    assert [note["text"] for note in journal] == ["The greeting is spelled merhaba."]
    asked = "\n".join(str(m.get("content")) for m in beta.calls[-1])
    assert "Beta made it." in asked and "Alpha made it." not in asked
    assert 'Files changed in the turn: "greeting.txt"' in asked  # taken in before it is asked


def test_a_clash_at_the_choice_of_an_old_comparison_leaves_the_chosen_card_kept(
    make_client, project_dir
):
    client, _model = make_client([])
    (project_dir / "greeting.txt").write_bytes(b"hi\n")  # what both sides' copies started from
    compare_id, cid, (alpha, beta) = seeded(client, project_dir)
    (project_dir / "greeting.txt").write_bytes(b"mine\n")  # the user's own, meanwhile
    chosen = client.post(
        f"/api/compares/{compare_id}/choose", json={"run_id": alpha}, headers=ORIGIN
    )
    assert chosen.status_code == 200, chosen.text
    assert chosen.json()["status"] == "chosen"
    sides = {side["run_id"]: side["kept"] for side in chosen.json()["sides"]}
    assert sides == {alpha: True, beta: False}  # the chosen side's card waits still
    assert (project_dir / "greeting.txt").read_bytes() == b"mine\n"  # nothing chosen for the user
    after = merges_of(client, cid)
    assert after[beta]["status"] == "rejected"
    left = after[alpha]
    assert left["status"] == "kept" and left["files"][0]["state"] == "conflict", left
    # ...decided on its own card, as any kept copy's.
    taken = client.post(
        f"/api/merges/{left['id']}/approve",
        json={"choices": {"greeting.txt": "agent"}, "shown": seen(left)},
        headers=ORIGIN,
    )
    assert taken.status_code == 200, taken.text
    assert (project_dir / "greeting.txt").read_bytes() == b"alpha\n"


def test_an_old_comparison_is_not_chosen_while_a_side_still_runs(make_client, project_dir):
    client, _model = make_client([])
    compare_id, cid, (alpha, beta) = seeded(client, project_dir, cards=(None, "kept"))
    with client.app.state.session_factory() as session:  # (no turn of it at work: a row only)
        run = session.get_one(Run, alpha)
        run.status, run.ended_at = "running", None
        session.commit()
    refused = client.post(
        f"/api/compares/{compare_id}/choose", json={"run_id": beta}, headers=ORIGIN
    )
    assert refused.status_code == 409, refused.text
    assert "both sides have to end first" in refused.json()["detail"]
    seen_now = client.get(f"/api/compares/{compare_id}").json()
    assert (seen_now["status"], seen_now["chosen_run_id"]) == ("running", None)
    assert {side["run_id"]: side["status"] for side in seen_now["sides"]} == {
        alpha: "running",
        beta: "completed",
    }
    assert merges_of(client, cid)[beta]["status"] == "kept"
    assert not (project_dir / "greeting.txt").exists()


def test_an_old_open_comparisons_turns_are_among_those_that_still_wait(make_client, project_dir):
    """A long chat's first page (`?turns=`) holds every older turn that still waits for the
    user (`conversations._waits_in`): an open comparison's sides, though they changed nothing."""
    client, _model = make_client([])
    compare_id, cid, (alpha, beta) = seeded(client, project_dir, cards=(None, None))
    with client.app.state.session_factory() as session:  # a later turn, made after them
        later = Run(conversation_id=cid, status="completed", started_at=now(), ended_at=now())
        session.add(later)
        session.flush()
        session.add(Message(conversation_id=cid, run_id=later.id, role="user", content="later"))
        session.commit()
        later_id = later.id

    def page():
        snap = client.get(f"/api/conversations/{cid}", params={"turns": 1}).json()
        return {r["id"] for r in snap["runs"]}, snap["older"], snap["messages"]

    runs, older, messages = page()
    assert (runs, older) == ({alpha, beta, later_id}, 2)  # (older: the two before the page)
    assert sorted(m["content"] for m in messages if m["role"] == "user") == sorted(
        [ASKED, ASKED, "later"]
    )
    assert client.post(f"/api/compares/{compare_id}/discard", headers=ORIGIN).status_code == 200
    runs, older, _messages = page()
    assert (runs, older) == ({later_id}, 2)  # decided: nothing of it waits any more
