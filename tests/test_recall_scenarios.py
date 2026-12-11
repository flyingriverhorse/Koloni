"""Slice 22a's acceptance set: memory that recalls. Written before the code.

`recall` also looks in what was said in the project's earlier turns - the user's messages,
the lead's answers, agents' reports - and says whose words they are; never in what a tool
returned, never in another project. Until 0.1.14, where the user switched it on, a fast model
noted what a finished turn found; what it wrote still loads.
"""

from tests.fakes import PREFERENCE_ONLY
from tests.test_chat_flow import text
from tests.test_spawn import call, step
from tests.test_team import team  # noqa: F401  (a fixture)
from tests.test_tier_scenarios import tiered

ORIGIN = "http://127.0.0.1:8790"
NOTES = "# notes\n\nThe greeting is spelled merhaba.\nIt is printed by hello.py at start.\n\nend\n"


def project(client, folder):
    made = client.post("/api/projects", json={"root_path": str(folder)})
    assert made.status_code in (200, 201), made.text
    return made.json()["id"]


def turn(client, wait_run, pid, said, cid=None):
    """One finished turn in a conversation of the project (a new one unless `cid`)."""
    if cid is None:
        cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
        assert (
            client.patch(
                f"/api/conversations/{cid}",
                json={"permission_mode": "full_auto", "spawn_approval": "never"},
            ).status_code
            == 200
        )
    posted = client.post(f"/api/conversations/{cid}/messages", json={"content": said})
    assert posted.status_code in (200, 201, 202), posted.text
    snap = wait_run(client, cid, posted.json()["run"]["id"], timeout=15)
    assert snap["runs"][-1]["status"] == "completed", snap["runs"][-1]["error"]
    return cid, snap


def recalled(snap):
    return [t["result"] or "" for t in snap["tool_calls"] if t["name"] == "recall"]


def memory(client, pid):
    got = client.get(f"/api/projects/{pid}/memory")
    assert got.status_code == 200, got.text
    return got.json()


# --- recall looks in earlier turns ------------------------------------------------------------


def test_what_was_said_in_an_earlier_turn_is_found_from_another_conversation(
    make_client, wait_run, project_dir, tmp_path
):
    (project_dir / "aside.txt").write_text(
        "ONLY-A-TOOL-SAW-THIS beside the turnip\n", encoding="utf-8"
    )
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    client, _model = make_client(
        {
            "Lead": [
                step(call("read_file", {"path": "aside.txt"}, "rd")),
                step(call("spawn_agent", {"role": "Coder", "task": "look at the parser"}, "sp")),
                text("PINEAPPLE-ANSWER: the ledger keeps it."),  # first turn
                text("ok"),  # the other project
                step(call("recall", {"query": "password rotation"}, "r1")),  # third turn
                step(call("recall", {"query": "PINEAPPLE-ANSWER"}, "r2")),
                step(call("recall", {"query": "parser lexer"}, "r3")),
                step(call("recall", {"query": "ONLY-A-TOOL-SAW-THIS"}, "r4")),
                text("done"),
            ],
            "Coder": [text("CODER-REPORT: the parser is in lexer.py.")],
        }
    )
    client.headers["Origin"] = ORIGIN
    here, there = project(client, project_dir), project(client, elsewhere)
    first, _ = turn(client, wait_run, here, "The deploy password rotation happens every Tuesday.")
    turn(client, wait_run, there, "The deploy password rotation happens every Friday.")
    _, snap = turn(client, wait_run, here, "What do we know?")
    users, leads, coders, tools = recalled(snap)
    # whose words they are is said, and that they come from earlier turns
    assert "every Tuesday" in users and "You" in users and "earlier turns" in users
    assert "the ledger keeps it" in leads and "Lead" in leads
    assert "the parser is in lexer.py" in coders and "Coder" in coders
    assert "Friday" not in users  # another project's turns are not this one's
    assert "turnip" not in tools  # what a tool returned is nobody's word here
    # the user finds what an agent would, on the Memory page
    found = client.get(f"/api/projects/{here}/memory/search", params={"q": "password rotation"})
    assert found.status_code == 200, found.text
    (said,) = found.json()["turns"]
    assert (said["who"], said["conversation_id"]) == ("You", first)
    assert "every Tuesday" in said["excerpt"] and said["at"]


def test_how_a_word_is_spelled_does_not_hide_what_was_said(make_client, wait_run, project_dir):
    client, _model = make_client(
        {
            "Lead": [
                text("ok"),
                step(call("recall", {"query": "sepetin toplami VERGIYLE hesaplanir"}, "r1")),
                step(call("recall", {"query": "zebra unicorn"}, "r2")),
                text("done"),
            ]
        }
    )
    client.headers["Origin"] = ORIGIN
    pid = project(client, project_dir)
    turn(client, wait_run, pid, "Sepetin toplamı vergiyle hesaplanır; indirim sonra uygulanır.")
    _, snap = turn(client, wait_run, pid, "ne biliyoruz?")
    found, nothing = recalled(snap)
    assert "vergiyle hesaplanır" in found  # capitals and Turkish letters evened out
    assert "hesaplanır" not in nothing


# --- notes made by themselves, gone in 0.1.14: what they left still loads --------------------

# What 0.1.13 wrote with automatic notes on, its fields copied from the rows a real turn left
# (`memory.note_by_itself`, `AgentRunner._note_what_it_found`): a note and a suggested preference
# of the summariser's, and how it went on the project.
BY = {"provider_name": "Fast", "model_id": "quick"}
AUTO_NOTE = {
    "tier": "note",
    "text": "The greeting is spelled merhaba.",
    "about": "greeting",
    "about_key": "greeting",
    "origin": "auto",
    "noted_by": BY,
    "agent_id": None,
    "status": "active",
    "wants_core": False,
    "unattended": False,
}
AUTO_PREFERENCE = {
    **AUTO_NOTE,
    "tier": "preference",
    "text": "the user wants answers in Turkish",
    "about": "language",
    "about_key": "language",
    "status": "proposed",
}
LAST_AUTO = '{{"run_id": "{run}", "noted": 2, "skipped": 0, "note": null}}'


def test_automatic_notes_switched_on_before_0_1_14_ask_no_model(
    team,
    wait_run,
    project_dir,  # noqa: F811
):
    """A settings row saved with automatic notes on, and a project with how its last turn was
    noted: the settings and the Memory page load without them, a turn ends and nobody is asked."""
    from sqlalchemy import text as sql

    client, _default, fast = team(
        [text("The greeting is merhaba."), text("Still merhaba.")],
        [text('[{"text": "The greeting is merhaba."}]')],
    )
    tiered(team, client)
    pid = project(client, project_dir)
    cid, snap = turn(client, wait_run, pid, "how is the greeting spelled?")
    with client.app.state.session_factory() as session:
        session.execute(sql("UPDATE app_settings SET auto_notes = 1"))
        session.execute(
            sql("UPDATE projects SET last_auto = :last WHERE id = :p"),
            {"last": LAST_AUTO.format(run=snap["runs"][-1]["id"]), "p": pid},
        )
        session.commit()
    shown = client.get("/api/settings")
    assert shown.status_code == 200 and "auto_notes" not in shown.json()
    assert client.patch("/api/settings", json={"search_order": "cli"}).status_code == 200
    assert client.patch("/api/settings", json={"auto_notes": True}).status_code == 422
    turn(client, wait_run, pid, "and now?", cid)
    assert fast.calls == []  # (0.1.13 asked it after each turn here)
    kept = memory(client, pid)
    assert "last_auto" not in kept and kept["journal"] == []


def test_a_note_and_a_preference_the_summariser_wrote_are_read_and_decided_as_before(
    make_client,
    wait_run,
    project_dir,  # noqa: F811
):
    from app.db.models import Memory

    client, _model = make_client({"Lead": [text("Hello.")]})
    client.headers["Origin"] = ORIGIN  # (from the app's own page)
    pid = project(client, project_dir)
    cid, snap = turn(client, wait_run, pid, "hello")
    where = {"project_id": pid, "run_id": snap["runs"][-1]["id"], "conversation_id": cid}
    with client.app.state.session_factory() as session:
        note, wish = Memory(**AUTO_NOTE, **where), Memory(**AUTO_PREFERENCE, **where)
        session.add_all([note, wish])
        session.commit()
        note_id, wish_id = note.id, wish.id
    kept = memory(client, pid)
    (shown,) = kept["journal"]
    assert (shown["id"], shown["origin"], shown["text"]) == (note_id, "auto", AUTO_NOTE["text"])
    assert shown["noted_by"] == {**BY, **PREFERENCE_ONLY}
    (waiting,) = kept["suggestions"]
    assert (waiting["id"], waiting["origin"]) == (wish_id, "auto")
    # decided as before: into the preferences on the user's Add, and back
    added = client.post(f"/api/memory/{wish_id}/add-to-preferences")
    assert added.status_code == 200, added.text
    assert memory(client, pid)["preferences"] == "the user wants answers in Turkish"
    # the note is found, signed as the summariser's
    found = client.get(f"/api/projects/{pid}/memory/search", params={"q": "greeting"})
    assert found.status_code == 200 and [one["id"] for one in found.json()["memory"]] == [note_id]
