"""A message's wish for candidates at send (`post_message`): it fans out agent runs, so it is taken
only from the app's own page, never read from the message's text, and refused - before anything is
written - where it cannot run. The runner holds it (`chat_candidates`), never the message's words;
with Plan first on, `/best` is a plan turn whose candidates write the plans
(`candidates_plans`)."""

from sqlalchemy import func, select

from app.agent import chat_candidates
from app.db.models import Message, Role, Run
from tests.keyed import NO_ORIGIN
from tests.test_candidates_chat import OWN, chat, send, sent
from tests.test_chat_candidates import chat as git_chat
from tests.test_chat_candidates import said
from tests.test_chat_flow import text
from tests.test_outlive_scenarios import until_true
from tests.test_take_in_scenarios import needs_git

WISH = {"most": None}


def counted(client):
    """How many turns and messages there are: nothing is written by a refused message."""
    with client.app.state.runner._factory() as session:
        return session.scalar(select(func.count(Run.id))), session.scalar(
            select(func.count(Message.id))
        )


def test_the_wish_needs_the_apps_own_page(make_client, project_dir):
    client, _model = make_client({"Lead": [text("done")]})
    cid = chat(client, project_dir, mode="full_auto")
    before = counted(client)
    for headers in (NO_ORIGIN, {"Origin": "http://evil.example"}):
        refused = send(client, cid, wish=WISH, headers=headers)
        assert refused.status_code == 403, (headers, refused.text)
    assert counted(client) == before
    # (Nor is the same message without the wish: a message is the page's alone, 0.2.0.)
    assert send(client, cid, headers=NO_ORIGIN).status_code == 403


def test_refused_without_a_folder_with_now_or_an_orchestrator_that_opens_no_agents(
    make_client, project_dir
):
    client, _model = make_client({"Lead": [text("done")] * 3})
    plain = client.post("/api/conversations", json={}, headers=OWN).json()["id"]
    cid = chat(client, project_dir)
    before = counted(client)
    no_folder = send(client, plain, wish=WISH)
    assert (no_folder.status_code, no_folder.json()["detail"]) == (
        422,
        chat_candidates.NEEDS_A_FOLDER,
    )
    now = send(client, cid, wish=WISH, now=True)
    assert (now.status_code, now.json()["detail"]) == (422, chat_candidates.NOT_NOW)
    with client.app.state.runner._factory() as session:
        lead = session.scalars(select(Role).where(Role.name == "Lead")).one()
        lead.tools = [tool for tool in lead.tools if tool != "spawn_agent"]
        session.commit()
    no_spawn = send(client, cid, wish=WISH)
    assert (no_spawn.status_code, no_spawn.json()["detail"]) == (422, chat_candidates.NO_SPAWN)
    assert counted(client) == before


@needs_git
def test_a_number_above_settings_at_most_is_refused_at_send(make_client, wait_run, project_dir):
    client, _model = make_client({"Lead": [text("done")] * 6})
    cid = git_chat(client, project_dir)
    above = send(client, cid, wish={"most": 4})
    assert (above.status_code, above.json()["detail"]) == (
        422,
        "You asked for 4: Settings › Limits and money allows 3 - change it there",
    )
    for wrong in (1, 6, "3", True, 3.5):  # (the field's own bounds: 2 to 5, a whole number)
        assert send(client, cid, wish={"most": wrong}).status_code == 422
    for more in ({"role": "Coder"}, {"kind": "evolve"}):  # (nothing is taken and left out)
        assert send(client, cid, wish={"most": 2, **more}).status_code == 422
    assert (
        client.patch("/api/settings", json={"candidates_most": 5}, headers=OWN).status_code == 200
    )
    run_id = sent(client, cid, wish={"most": 4})
    wait_run(client, cid, run_id)
    # (Taken: its answer opened none of them, and the chat says so - as the turn is let go.)
    until_true(lambda: chat_candidates.NOT_OPENED in said(client, cid), 10)


@needs_git
def test_the_wish_is_no_word_of_the_message(make_client, wait_run, project_dir):
    client, _model = make_client({"Lead": [text("done")] * 3})
    cid = git_chat(client, project_dir)
    posted = send(client, cid, "/best make it fast", {"most": 2})
    assert posted.status_code == 201, posted.text
    wait_run(client, cid, posted.json()["run"]["id"])
    # The message reads as typed: nothing of the wish is put in its words.
    snap = client.get(f"/api/conversations/{cid}").json()
    assert [m["content"] for m in snap["messages"] if m["role"] == "user"] == ["/best make it fast"]


def test_a_plan_first_chat_has_its_candidates_write_plans_in_a_plan_turn(
    make_client, wait_run, project_dir
):
    client, _model = make_client({"Lead": [text("done")] * 3})
    cid = chat(client, project_dir, plan_first=True)
    posted = send(client, cid, wish=WISH)
    assert posted.status_code == 201, posted.text
    # (0.2.0: a plan turn as any message's there)
    assert posted.json()["run"]["plan_turn"] is True
    plain = send(client, cid, "plan this")
    assert plain.json()["run"]["plan_turn"] is True  # (a message with no wish is, as ever)


def test_best_is_a_reserved_command_name(make_client):
    client, _model = make_client({})
    for name in ("best", "BEST"):
        made = client.post("/api/own-commands", json={"name": name, "template": "t"}, headers=OWN)
        assert made.status_code == 422, made.text
        assert made.json()["detail"] == f"/{name} is the message box's own command"
