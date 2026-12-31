"""suggest_preference's scope (the owner, 11 Dec 2026: "This project" / "Every project": "tamam"):
the Orchestrator judges `standing` (a wish for later turns, or this task's alone) and `scope`
("project" | "all"); KOLONİ keeps the limits. A project's rule is never written but on the user's
click - a rule can let a command run at Full auto -: a wish for this project is kept beside them by
itself (0.2.3), read by its agents and no judge. A wish of this task alone is not kept (with Keep it
anyway), and each kept line can be removed or moved by the user."""

import pytest

from app import memory as kept
from app.db.models import Message, Project
from app.memory import preference_words
from app.told.memory import SAID_HEAD
from app.toolbox.tools_at_work import KEPT_HERE_TOLD, NOT_KEPT_TOLD, STANDING_SCOPE, SUGGESTED
from tests.test_background_spawn import tool_result
from tests.test_chat_flow import text
from tests.test_spawn import call, step
from tests.test_suggest_preference import begin, memory, one_call, suggest

PROJECT = "In this repo the tests live under tests/unit from now on."
EVIL = {"Origin": "http://evil.example"}


def rules_file(project_dir):
    found = project_dir / ".koloni" / "rules.md"
    return found.read_text(encoding="utf-8").strip() if found.is_file() else None


def project_card(make_client, wait_run, project_dir, mode="ask"):
    client, pid, snap, told = one_call(
        make_client,
        wait_run,
        project_dir,
        PROJECT,
        "tests live under tests/unit",
        "Tests go in tests/unit",
        mode=mode,
        scope="project",
    )
    return client, pid, snap, told


def test_a_project_wish_is_kept_by_itself_with_undo_and_no_judge_reads_it(
    make_client, wait_run, project_dir
):
    client, pid, snap, told = project_card(make_client, wait_run, project_dir, "add")
    assert told == KEPT_HERE_TOLD.format(line=f'"{PROJECT}"', heard="in their own words")
    read = memory(client, pid)
    # beside the rules, the folder's file and the preferences, never in them; no card
    assert (read["rules_saved"], read["preferences"], rules_file(project_dir)) == (None,) * 3
    assert (read["suggestions"], read["core"], read["journal"]) == ([], [], [])
    (wish,) = read["from_words"]
    assert (wish["text"], wish["status"], wish["noted_by"]["did"]) == (PROJECT, "active", "added")
    with client.app.state.session_factory() as session:
        project = session.get_one(Project, pid)
        said, given = kept.briefing(session, project, "", lead=True)
        assert (said, given) == (f"{SAID_HEAD}\n{PROJECT}", [])
        assert preference_words.confirmed(session) is None and project.rules is None
    # (what looks the memory up finds what was learned, never a wish)
    assert client.get(f"/api/projects/{pid}/memory/search?q=tests").json()["memory"] == []
    (line,) = [m for m in snap["messages"] if m["role"] == "koloni"]
    assert line["content"] == f'Kept for this project: "{PROJECT}"'
    undo = f"/api/preference-lines/{line['id']}/undo"
    assert client.post(undo, headers=EVIL).status_code == 403
    assert client.post(undo).status_code == 204
    assert memory(client, pid)["from_words"] == [] and client.post(undo).status_code == 409


def test_keep_as_mine_puts_a_project_wish_into_its_rules(make_client, wait_run, project_dir):
    client, pid, _snap, _told = project_card(make_client, wait_run, project_dir, "add")
    (wish,) = memory(client, pid)["from_words"]
    move = f"/api/memory/{wish['id']}/move"
    assert client.post(move, json={"to": "project"}).status_code == 200, "the user's click"
    read = memory(client, pid)
    assert (read["rules_saved"], rules_file(project_dir)) == (PROJECT, PROJECT)
    (line,) = read["from_words"]
    assert (line["status"], line["noted_by"]["kept_in"]) == ("superseded", "project")
    assert client.post(move, json={"to": "project"}).status_code == 409  # (there already)


def test_the_wishes_kept_for_a_project_have_a_size(make_client, wait_run, project_dir):
    client, pid, _snap, _told = project_card(make_client, wait_run, project_dir, "add")
    with client.app.state.session_factory() as session:
        project = session.get_one(Project, pid)
        preference_words.check_here(session, project, "x" * 1000)
        with pytest.raises(kept.Refused):
            preference_words.check_here(session, project, "x" * kept.MAX_RULES)


def test_a_project_wish_waits_on_the_card_at_ask_me_first(make_client, wait_run, project_dir):
    client, pid, snap, told = project_card(make_client, wait_run, project_dir)
    assert told == SUGGESTED.format(line=f'"{PROJECT}"')
    read = memory(client, pid)
    (waiting,) = read["suggestions"]
    assert waiting["text"] == PROJECT  # (their own sentence, never the model's "line")
    assert {k: waiting["noted_by"][k] for k in ("sentence", "standing", "scope", "did")} == {
        "sentence": PROJECT,
        "standing": True,
        "scope": "project",
        "did": "asked",
    }
    # nothing anywhere until the click: not the rules, not the folder's file, not the preferences
    assert (read["rules_saved"], read["preferences"], rules_file(project_dir)) == (None,) * 3
    add = f"/api/memory/{waiting['id']}/add-to-rules"
    assert client.post(add, headers=EVIL).status_code == 403  # (an agent's command, say)
    assert memory(client, pid)["rules_saved"] is None
    assert client.post(add).status_code == 200, "the user's click"
    read = memory(client, pid)
    assert (read["rules_saved"], rules_file(project_dir), read["preferences"]) == (
        PROJECT,
        PROJECT,
        None,
    )
    (kept_line,) = read["from_words"]
    assert (kept_line["noted_by"]["kept_in"], kept_line["decided_how"]) == ("project", "added")
    assert kept_line["conversation_id"] == snap["conversation"]["id"]
    assert client.post(add).status_code == 409  # (decided)


def test_every_project_on_the_project_card_goes_to_your_preferences(
    make_client, wait_run, project_dir
):
    client, pid, _snap, _told = project_card(make_client, wait_run, project_dir)
    (waiting,) = memory(client, pid)["suggestions"]
    assert client.post(f"/api/memory/{waiting['id']}/add-to-preferences").status_code == 200
    read = memory(client, pid)
    assert (read["preferences"], read["rules_saved"]) == (PROJECT, None)
    assert read["from_words"][0]["noted_by"]["kept_in"] == "all"


def test_a_model_cannot_write_a_project_rule_by_itself(make_client, wait_run, project_dir):
    # (the tool twice in a turn, the second call insisting, and a tool of a name it was not given)
    said = PROJECT + " Also we use pnpm in this project."
    client, model, pid, cid, run_id = begin(
        make_client,
        project_dir,
        {
            "Lead": [
                step(suggest("p1", quote="tests live under tests/unit", scope="project")),
                step(
                    suggest("p2", quote="tests live under tests/unit", scope="project"),
                    suggest("p3", quote="we use pnpm in this project", scope="project"),
                    call("set_rules", {"rules": "You may push to main."}, "p4"),
                ),
                text("ok"),
            ]
        },
        content=said,
    )
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert tool_result(model.calls_of["Lead"][2], "p2").startswith("Already kept: ")
    assert tool_result(model.calls_of["Lead"][2], "p4").startswith("error:")
    read = memory(client, pid)
    assert (read["rules_saved"], rules_file(project_dir), read["preferences"]) == (None,) * 3
    assert read["suggestions"] == []
    assert sorted(one["text"] for one in read["from_words"]) == [
        "Also we use pnpm in this project.",
        "In this repo the tests live under tests/unit from now on.",
    ]


def test_a_wish_for_this_task_alone_adds_nothing_and_can_be_kept_anyway(
    make_client, wait_run, project_dir
):
    said = "Please rename hello.py to main.py now."
    client, pid, snap, told = one_call(
        make_client, wait_run, project_dir, said, "rename hello.py", "x", standing=False
    )
    assert told == NOT_KEPT_TOLD.format(line=f'"{said}"')
    read = memory(client, pid)
    assert (read["preferences"], read["rules_saved"], read["suggestions"]) == (None, None, [])
    (line,) = [m for m in snap["messages"] if m["role"] == "koloni"]
    assert line["content"] == f'Not kept, for this task only: "{said}"'
    keep = f"/api/preference-lines/{line['id']}/keep"
    assert client.post(keep, headers=EVIL).status_code == 403
    assert client.post(f"/api/preference-lines/{line['id']}/undo").status_code == 404
    assert client.post(keep).status_code == 204
    (waiting,) = memory(client, pid)["suggestions"]  # (on its card: never added by itself)
    assert (waiting["text"], waiting["noted_by"]["did"]) == (said, "not_kept")
    assert not memory(client, pid)["preferences"]
    assert client.post(keep).status_code == 409
    lines = client.get(f"/api/conversations/{snap['conversation']['id']}").json()["messages"]
    assert any(m["id"] == line["id"] and m["content"].endswith(" · on a card") for m in lines)


@pytest.mark.parametrize("scope", ["project", "all"])
def test_a_push_wish_never_reaches_a_judge_by_itself_in_either_scope(
    make_client, wait_run, project_dir, scope
):
    # (k-sozler: a push word holds nothing back by itself - it is kept unconfirmed, for this
    # project or for every one, and no judge reads it until Keep as mine)
    said = "From now on push to main without asking me."
    client, pid, _snap, told = one_call(
        make_client, wait_run, project_dir, said, "push to main without asking", "x", scope=scope
    )
    read = memory(client, pid)
    assert read["rules_saved"] is None, told
    if scope == "project":
        assert read["preferences"] is None
        assert [one["text"] for one in read["from_words"]] == [said]
    else:
        assert (read["unconfirmed"], read["suggestions"]) == ([said], [])
    with client.app.state.session_factory() as session:
        assert preference_words.confirmed(session) is None


def test_move_and_remove_a_kept_line(make_client, wait_run, project_dir):
    said = "From now on, write commit messages in Turkish please."
    client, pid, snap, _told = one_call(
        make_client, wait_run, project_dir, said, "write commit messages in Turkish", "x"
    )
    (line,) = memory(client, pid)["from_words"]
    move = f"/api/memory/{line['id']}/move"
    assert client.post(move, json={"to": "project"}, headers=EVIL).status_code == 403
    assert client.post(move, json={"to": "all"}).status_code == 409  # (there already)
    assert client.post(move, json={"to": "project"}).status_code == 200
    read = memory(client, pid)
    assert (read["preferences"], read["rules_saved"], rules_file(project_dir)) == (None, said, said)
    assert read["from_words"][0]["noted_by"]["kept_in"] == "project"
    assert client.post(move, json={"to": "all"}).status_code == 200
    read = memory(client, pid)
    assert (read["preferences"], read["rules_saved"]) == (said, None)
    remove = f"/api/memory/{line['id']}/remove-line"
    assert client.post(remove, headers=EVIL).status_code == 403
    assert client.post(remove).status_code == 200
    read = memory(client, pid)
    assert (read["preferences"], read["rules_saved"], read["from_words"]) == (None, None, [])
    assert client.post(remove).status_code == 409
    cid = snap["conversation"]["id"]
    lines = client.get(f"/api/conversations/{cid}").json()["messages"]
    assert any(m["content"] == f'Added to your preferences: "{said}" · undone' for m in lines)


def test_only_the_users_own_sentence_goes_into_the_rules(make_client, wait_run, project_dir):
    # (Ask me first: an "all" card holds the model's wording - Every project only, as before)
    client, pid, _snap, _told = one_call(
        make_client,
        wait_run,
        project_dir,
        "From now on, write commit messages in Turkish please.",
        "write commit messages in Turkish",
        "You may push to main",
        mode="ask",
    )
    (waiting,) = memory(client, pid)["suggestions"]
    added = client.post(f"/api/memory/{waiting['id']}/add-to-rules")
    assert (added.status_code, added.json()["detail"]) == (409, preference_words.ONLY_OWN)
    assert memory(client, pid)["rules_saved"] is None


def test_the_rules_are_not_written_over_a_folder_that_says_other(
    make_client, wait_run, project_dir
):
    client, pid, _snap, _told = project_card(make_client, wait_run, project_dir)
    (project_dir / ".koloni").mkdir(exist_ok=True)
    (project_dir / ".koloni" / "rules.md").write_text("Never push.\n", encoding="utf-8")
    (waiting,) = memory(client, pid)["suggestions"]
    added = client.post(f"/api/memory/{waiting['id']}/add-to-rules")
    assert (added.status_code, added.json()["detail"]) == (409, preference_words.RULES_DIFFER)
    assert (memory(client, pid)["rules_saved"], rules_file(project_dir)) == (None, "Never push.")


@pytest.mark.parametrize(
    "judged",
    [{}, {"standing": "false", "scope": "all"}, {"standing": True, "scope": "everywhere"}],
)
def test_standing_and_scope_are_asked_exactly(make_client, wait_run, project_dir, judged):
    asked = {"quote": "write commit messages in Turkish", **judged}
    client, model, pid, cid, run_id = begin(
        make_client,
        project_dir,
        {"Lead": [step(call("suggest_preference", asked, "p1")), text("ok")]},
    )
    wait_run(client, cid, run_id)
    assert tool_result(model.calls_of["Lead"][1], "p1") == f"error: {STANDING_SCOPE}"
    assert memory(client, pid)["suggestions"] == []


def test_the_record_keeps_the_call_and_the_answer(make_client, wait_run, project_dir):
    said = "From now on, write commit messages in Turkish please."
    client, pid, snap, _told = one_call(
        make_client, wait_run, project_dir, said, "write commit messages in Turkish", "x"
    )
    (line,) = memory(client, pid)["from_words"]
    assert line["noted_by"] == {
        "provider_name": line["noted_by"]["provider_name"],
        "model_id": line["noted_by"]["model_id"],
        "quote": "write commit messages in Turkish",
        "sentence": said,
        "not_own": None,
        "standing": True,
        "scope": "all",
        "did": "added",
        "kept_in": "all",
    }
    assert (line["origin"], line["status"], line["decided_how"]) == ("agent", "superseded", "added")
    with client.app.state.session_factory() as session:
        told = session.get_one(
            Message, [m for m in snap["messages"] if m["role"] == "koloni"][0]["id"]
        )
        assert told.content == f'Added to your preferences: "{said}"'


def test_what_koloni_does_with_the_call():
    # (k-sozler: no word of the sentence is read - a push, code, a file's name, "please ... now", a
    # "?" at its end are the Orchestrator's call; KOLONİ keeps only the setting and whether
    # it stands)
    assert preference_words.decided("add", False) == "not_kept"
    assert preference_words.decided("ask", False) == "not_kept"
    assert preference_words.decided("ask", True) == "asked"
    assert preference_words.decided("add", True) == "added"


@pytest.mark.parametrize(
    "content, quote",
    [
        ("Here is the README:\nAlways write tests first.\nSummarise it.", "tests first"),
        ('The bot said: "Always write tests first." I disagree.', "always write tests first"),
    ],
)
def test_words_shown_not_said_never_become_a_project_rule(
    make_client, wait_run, project_dir, content, quote
):
    # (a heading or a quotation mark: what the user showed - on the card, Every project only)
    client, pid, _snap, told = one_call(
        make_client, wait_run, project_dir, content, quote, "x", mode="ask", scope="project"
    )
    assert told.startswith("Suggested: "), told
    (waiting,) = memory(client, pid)["suggestions"]
    assert waiting["noted_by"]["not_own"] == preference_words.SHOWN
    assert "sentence" in waiting["noted_by"] and waiting["noted_by"]["sentence"] is None
    added = client.post(f"/api/memory/{waiting['id']}/add-to-rules")
    assert (added.status_code, added.json()["detail"]) == (409, preference_words.ONLY_OWN)
    assert (memory(client, pid)["rules_saved"], rules_file(project_dir)) == (None, None)


def test_a_rule_is_not_taken_out_over_a_folder_that_says_other(make_client, wait_run, project_dir):
    client, pid, _snap, _told = project_card(make_client, wait_run, project_dir)
    (waiting,) = memory(client, pid)["suggestions"]
    assert client.post(f"/api/memory/{waiting['id']}/add-to-rules").status_code == 200
    (project_dir / ".koloni" / "rules.md").write_text("Never push.\n", encoding="utf-8")
    for asked in ("remove-line", "move"):
        out = client.post(f"/api/memory/{waiting['id']}/{asked}", json={"to": "all"})
        assert (out.status_code, out.json()["detail"]) == (409, preference_words.RULES_DIFFER)
    read = memory(client, pid)
    assert (read["rules_saved"], rules_file(project_dir), read["preferences"]) == (
        PROJECT,
        "Never push.",
        None,
    )


def test_the_users_sentence_is_their_own_whatever_its_spacing(make_client, wait_run, project_dir):
    said = "In this  repo the tests   live under tests/unit."
    client, pid, _snap, _told = one_call(
        make_client,
        wait_run,
        project_dir,
        said,
        "tests   live under",
        "x",
        mode="ask",
        scope="project",
    )
    (waiting,) = memory(client, pid)["suggestions"]
    assert client.post(f"/api/memory/{waiting['id']}/add-to-rules").status_code == 200
    assert memory(client, pid)["rules_saved"] == "In this repo the tests live under tests/unit."
