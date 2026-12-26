"""Task 10 (0.1.11): note_decision - the Orchestrator notes a decision it took for the user; it is a
row of Decided for you (who and when KOLONİ's, its words masked, cut, on one line), changes
nothing by itself, as many a turn as the Orchestrator notes; the user's OK and Change on it are
theirs alone."""

from sqlalchemy import select

from app.db.models import BacklogTask, Conversation, Question, Run
from app.toolbox import status_now
from tests.conftest import Gate
from tests.test_background_spawn import bg, said_in, tool_result
from tests.test_chat_flow import text
from tests.test_claim_scenarios import setup
from tests.test_parallel import statuses, until
from tests.test_spawn import call, step

KEY = "sk-ant-api03-" + "q" * 40
EVIL = {"Origin": "http://evil.example"}


def note(id, what="Use SQLite for the cart", why="One user, no server to run"):
    return call("note_decision", {"what": what, "why": why}, id)


def log(client, cid):
    pid = client.get(f"/api/conversations/{cid}").json()["conversation"]["project_id"]
    rows = client.get(f"/api/projects/{pid}/decisions", params={"unseen": True}).json()["rows"]
    return [row for row in rows if row["kind"] == "noted"]


def test_a_noted_decision_is_a_row_of_decided_for_you_and_changes_nothing(
    make_client, wait_run, project_dir
):
    long = f"Use SQLite; the key {KEY} stays.\nNo server. " + "x" * 300
    client, model, cid, run_id = setup(
        make_client,
        project_dir,
        {"Lead": [step(note("n1", what=long, why="It is\nsmall")), text("done")]},
    )
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    told = tool_result(model.calls_of["Lead"][1], "n1")
    assert told.startswith("Noted as decision ") and "changes nothing by itself" in told
    (row,) = log(client, cid)
    assert (row["who"], row["what"], row["seen"], row["undo"]) == (
        "orchestrator",
        "Decided",
        False,
        "change",
    )
    assert KEY not in row["quote"] and "***" in row["quote"]  # masked
    assert "\n" not in row["quote"] and len(row["quote"]) <= 200 and row["quote"].endswith("…")
    assert row["why"] == "It is small" and row["conversation_id"] == cid
    assert row["id"] == f"noted:{row['link']['id']}" and told.startswith(
        f"Noted as decision {row['link']['id']} "
    )
    # (no card, no task, no change of its own)
    with client.app.state.session_factory() as session:
        assert not session.scalars(select(Question)).all()
        assert not session.scalars(select(BacklogTask)).all()
    assert snap["file_changes"] == [] and snap["commands"] == []


def test_those_of_a_chat_with_no_project_are_read_and_seen_too(make_client, wait_run, project_dir):
    """K35: the log was a project's alone: a chat taken out of its folder, or one with none whose
    Orchestrator answered for the user before 0.2.1, kept rows that no page showed."""
    client, model, cid, run_id = setup(
        make_client, project_dir, {"Lead": [step(note("n1")), text("done"), text("again")]}
    )
    snap = wait_run(client, cid, run_id)
    pid = snap["conversation"]["project_id"]
    moved = client.patch(f"/api/conversations/{cid}", json={"project_id": None})
    assert moved.status_code == 200, moved.text
    assert client.get(f"/api/projects/{pid}/decisions").json()["rows"] == []
    with client.app.state.session_factory() as session:
        lead = snap["agents"][0]["id"]
        kept = {"question": "Which?", "options": ["a", "b"], "status": "answered", "answer": "a"}
        session.add(Question(run_id=run_id, agent_id=lead, leave=False, lead_why="it fits", **kept))
        session.commit()

    def unseen():
        rows = client.get("/api/decisions", params={"unseen": True}).json()["rows"]
        return {
            row["kind"]: (row["conversation_id"], row["undo"], row["link"]["id"]) for row in rows
        }

    found = unseen()
    assert {kind: row[:2] for kind, row in found.items()} == {
        "noted": (cid, "change"),
        "answer": (cid, "change_and_redo"),
    }
    assert client.post(f"/api/decisions/{found['noted'][2]}/ok").status_code == 204
    of_project = f"/api/projects/{pid}/decisions/{found['answer'][2]}/redo"
    assert client.post(of_project, json={"answer": "b"}).status_code == 404
    again = client.post(f"/api/decisions/{found['answer'][2]}/redo", json={"answer": "b"})
    assert again.status_code == 204, again.text
    newest = client.get(f"/api/conversations/{cid}").json()["runs"][-1]["id"]
    assert wait_run(client, cid, newest)["runs"][-1]["status"] == "completed"
    assert "the user changed your answer" in str(model.calls[-1])
    assert unseen() == {}
    rows = client.get("/api/decisions").json()["rows"]
    assert [row["kind"] for row in rows] == ["noted"]  # (it stays; the answer is the user's now)


def test_the_orchestrator_of_a_chat_with_no_folder_notes_its_decision_too(make_client, wait_run):
    client, _model = make_client([step(note("n1")), text("done")])
    cid = client.post("/api/conversations", json={}).json()["id"]
    sent = client.post(f"/api/conversations/{cid}/messages", json={"content": "hi"})
    snap = wait_run(client, cid, sent.json()["run"]["id"])
    assert [c["status"] for c in snap["tool_calls"]] == ["succeeded"], snap["tool_calls"]
    (row,) = client.get("/api/decisions").json()["rows"]
    assert (row["kind"], row["conversation_id"], row["undo"]) == ("noted", cid, "change")


def test_an_eleventh_note_in_a_turn_is_kept_too(make_client, wait_run, project_dir):
    # (Refused once: "note_decision was used 10 times in this turn".)
    client, model, cid, run_id = setup(
        make_client,
        project_dir,
        {"Lead": [step(*(note(f"n{i}", what=f"choice {i}") for i in range(11))), text("done")]},
    )
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    notes = [c for c in snap["tool_calls"] if c["name"] == "note_decision"]
    assert [c["status"] for c in notes] == ["succeeded"] * 11
    assert sorted(row["quote"] for row in log(client, cid)) == sorted(
        f"choice {i}" for i in range(11)
    )


def test_ok_is_the_users_own_and_marks_it_seen(make_client, wait_run, project_dir):
    client, model, cid, run_id = setup(
        make_client, project_dir, {"Lead": [step(note("n1")), text("done")]}
    )
    wait_run(client, cid, run_id)
    (row,) = log(client, cid)
    one = row["link"]["id"]
    assert client.post(f"/api/decisions/{one}/ok", headers=EVIL).status_code == 403
    assert (
        client.post(f"/api/decisions/{one}/change", json={"words": "x"}, headers=EVIL).status_code
        == 403
    )
    assert client.post("/api/decisions/nobody/ok").status_code == 404
    assert client.post(f"/api/decisions/{one}/ok").status_code == 204
    assert log(client, cid) == []  # (seen: Not seen no longer lists it)


def test_change_while_its_turn_works_goes_into_it_as_the_users_word(
    make_client, wait_run, project_dir
):
    a = Gate()
    client, model, cid, run_id = setup(
        make_client,
        project_dir,
        {
            "Lead": [
                step(note("n1"), bg("Coder", "do A", "s1")),
                text("noted"),
                text("heard the change"),
                text("coder back"),
                text("spare"),
            ],
            "Coder": [a.step(text("A done"))],
        },
    )
    until(client, cid, lambda s: statuses(s) == {"Lead": "waiting", "Coder": "running"})
    (row,) = log(client, cid)
    one = row["link"]["id"]
    changed = client.post(f"/api/decisions/{one}/change", json={"words": "use Postgres"})
    assert changed.status_code == 201, changed.text
    assert changed.json()["run"]["id"] == run_id and changed.json()["queued_why"] is None
    until(client, cid, lambda s: len(model.calls_of["Lead"]) >= 3)
    words = f"I change your decision {one}: use Postgres"
    assert said_in(model.calls_of["Lead"][2], words) == 1
    assert not any(
        "Use SQLite" in m["content"]
        for m in client.get(f"/api/conversations/{cid}").json()["messages"]
        if m["role"] == "user"
    )  # (no agent's word)
    a.release()
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert len(snap["runs"]) == 1


def test_change_after_its_turn_starts_a_turn_of_kolonis(make_client, wait_run, project_dir):
    client, model, cid, run_id = setup(
        make_client,
        project_dir,
        {"Lead": [step(note("n1", what="Use SQLite")), text("done"), text("changed it")]},
    )
    wait_run(client, cid, run_id)
    (row,) = log(client, cid)
    changed = client.post(f"/api/decisions/{row['link']['id']}/change", json={"words": "Postgres"})
    assert changed.status_code == 201, changed.text
    later = changed.json()["run"]["id"]
    assert later != run_id
    snap = wait_run(client, cid, later)
    assert snap["runs"][-1]["status"] == "completed", snap["runs"][-1]["error"]
    told = changed.json()["message"]["content"]
    assert told.startswith('KOLONİ: the user changed your decision "Use SQLite"')
    assert '"Postgres"' in told
    with client.app.state.session_factory() as session:
        assert session.get_one(Run, later).by_user is False  # (KOLONİ's: not read as the user's)


def test_read_status_names_a_noted_decision(make_client, wait_run, project_dir):
    # (read_status, the Orchestrator's look at its project, names it as the log does - kept from
    # the old night job's test, 0.2.0)
    client, _model, cid, run_id = setup(
        make_client, project_dir, {"Lead": [step(note("n1", what="Use SQLite")), text("done")]}
    )
    wait_run(client, cid, run_id)
    with client.app.state.session_factory() as session:
        pid = session.get_one(Conversation, cid).project_id
        assert 'the Orchestrator: Decided "Use SQLite"' in status_now.answer(session, pid)


def test_a_later_word_is_told_the_decisions_still_standing_and_one_noted_in_place_replaces_it(
    make_client, wait_run, project_dir
):
    # G101 (live): a question went on unanswered, the Orchestrator noted "Count the three dots
    # toward max"; the user came back and said the opposite, the code was changed - and the row
    # still said the old decision, unseen, with Change on it.
    from app.toolbox.tools_at_work import NOT_REPLACED, REPLACES, STANDING_NOTED

    client, model, cid, run_id = setup(
        make_client,
        project_dir,
        {"Lead": [step(note("n1", what="Count the three dots toward max")), text("done")]},
    )
    wait_run(client, cid, run_id)
    assert not [m for m in model.calls_of["Lead"][0] if "You noted these" in str(m["content"])]
    (row,) = log(client, cid)
    old = row["link"]["id"]
    model.by_agent["Lead"] += [
        step(call("note_decision", {"what": "x", "why": "y", "replaces": "nobody"}, "n2")),
        step(
            call(
                "note_decision",
                {"what": "Leave the dots out of max", "why": "The user said so", "replaces": old},
                "n3",
            )
        ),
        text("changed it"),
    ]
    later = client.post(f"/api/conversations/{cid}/messages", json={"content": "don't count them"})
    snap = wait_run(client, cid, later.json()["run"]["id"])
    assert snap["runs"][-1]["status"] == "completed", snap["runs"][-1]["error"]
    told = STANDING_NOTED.format(rows=f'decision {old}: "Count the three dots toward max"')
    calls = model.calls_of["Lead"][2:]  # (the first answer took two steps)
    assert told in calls[0][0]["content"] and told in calls[-1][0]["content"]  # (each step alike)
    refused = next(c for c in snap["tool_calls"] if c["provider_call_id"] == "n2")
    assert refused["status"] == "failed" and NOT_REPLACED.format(id='"nobody"') in refused["result"]
    replaced = next(c for c in snap["tool_calls"] if c["provider_call_id"] == "n3")
    assert replaced["result"].endswith(REPLACES.format(id=old)), replaced
    # (the old row: replaced, waits for no OK, no Change; the new one waits for the user's OK)
    assert [r["quote"] for r in log(client, cid)] == ["Leave the dots out of max"]
    pid = snap["conversation"]["project_id"]
    rows = client.get(f"/api/projects/{pid}/decisions").json()["rows"]
    (was,) = [r for r in rows if r["kind"] == "noted" and r["link"]["id"] == old]
    assert (was["seen"], was["undo"], was["undo_reason"]) == (
        True,
        "none",
        "replaced by a later decision",
    )
    changed = client.post(f"/api/decisions/{old}/change", json={"words": "count them"})
    assert changed.status_code == 409, changed.text
    with client.app.state.session_factory() as session:  # (read_status says it too)
        said = status_now.answer(session, pid)
    was_said = 'Decided "Count the three dots toward max"; why: "One user, no server to run"'
    assert f"{was_said} (replaced by a later decision)" in said, said


def test_a_decision_the_user_changed_on_the_page_can_be_replaced_by_the_one_noted_after(
    make_client, wait_run, project_dir
):
    # (the page's Change marks it seen and names its id to the Orchestrator: it notes the new one
    # in its place)
    client, model, cid, run_id = setup(
        make_client,
        project_dir,
        {"Lead": [step(note("n1", what="Use SQLite")), text("done")]},
    )
    wait_run(client, cid, run_id)
    (row,) = log(client, cid)
    old = row["link"]["id"]
    model.by_agent["Lead"] += [
        step(call("note_decision", {"what": "Use Postgres", "why": "Changed", "replaces": old})),
        text("changed it"),
    ]
    changed = client.post(f"/api/decisions/{old}/change", json={"words": "Postgres"})
    snap = wait_run(client, cid, changed.json()["run"]["id"])
    assert snap["runs"][-1]["status"] == "completed", snap["runs"][-1]["error"]
    noted = [c for c in snap["tool_calls"] if c["name"] == "note_decision"]
    assert noted[-1]["status"] == "succeeded", noted[-1]
    assert [r["quote"] for r in log(client, cid)] == ["Use Postgres"]
