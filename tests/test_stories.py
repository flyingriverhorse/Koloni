"""0.1.8 To-do in a chat: goals hold stories, stories hold tasks and bugs (`app.stories`). A
story's state comes from its tasks, a goal's progress from its stories; links stay within a
project; deleting a goal or a story keeps what was under it, deleting the project takes all."""

from datetime import datetime

import pytest
from sqlalchemy import select

from app.db.models import Agent, BacklogTask, Run, Story
from app.todo import backlog, stories
from app.todo.stories import goal_progress, story_state
from tests.test_backlog import ORIGIN, agent, setup


def story(closed: bool = False) -> Story:
    return Story(title="s", closed_at=datetime(2026, 11, 24) if closed else None)


def t(status: str, place: int | None = None, id: str | None = None) -> BacklogTask:
    return BacklogTask(id=id, title="t", status=status, flow={"place": place} if place else None)


def test_a_storys_state_comes_from_its_tasks():
    assert story_state(story(), [], ()) == "todo"
    # (at work: a task whose own turn is - `stories.at_work`; doing alone is a label)
    assert story_state(story(), [t("done"), t("doing", id="w")], {"w"}) == "running"
    assert story_state(story(), [t("done"), t("doing")], ()) == "todo"
    assert story_state(story(), [t("done"), t("blocked")], ()) == "stuck"
    assert story_state(story(), [t("done"), t("done")], ()) == "done?"
    assert story_state(story(closed=True), [t("todo")], ()) == "done"
    assert story_state(story(), [t("proposed")], ()) == "todo"
    assert (
        story_state(story(), [t("done"), t("proposed")], ()) == "done?"
    )  # (a proposal is not one)
    # (each waiting at "done?" for the user's word: the story's done? too)
    assert story_state(story(), [t("done"), t("review")], ()) == "done?"
    assert story_state(story(), [t("review"), t("todo")], ()) == "todo"


def test_goal_progress_counts_closed_stories():
    assert goal_progress(["done", "done?", "running"]) == (1, 3)
    assert goal_progress([]) == (0, 0)


def tree(client, pid):
    return client.get(f"/api/projects/{pid}/stories").json()


def test_a_goal_and_a_story_are_added_listed_and_linked(client, project_dir):
    pid, (task,) = setup(client, project_dir, "find the bug")
    goal = client.post(f"/api/projects/{pid}/goals", json={"title": "Login holds"})
    assert goal.status_code == 201, goal.text
    goal = goal.json()
    made = client.post(
        f"/api/projects/{pid}/stories", json={"title": "Fix login", "goal_id": goal["id"]}
    )
    assert made.status_code == 201, made.text
    story_id = made.json()["id"]
    changed = client.patch(f"/api/backlog/{task}", json={"story_id": story_id, "kind": "bug"})
    assert changed.status_code == 200, changed.text
    assert (changed.json()["story_id"], changed.json()["kind"]) == (story_id, "bug")
    # a task added with its story at once
    added = client.post(
        f"/api/projects/{pid}/backlog", json={"title": "add a test", "story_id": story_id}
    )
    assert added.status_code == 201 and added.json()["kind"] == "task"
    listed = tree(client, pid)
    ((g,),) = [listed["goals"]]
    assert (g["title"], g["stories_done"], g["stories_all"], g["created_by"]) == (
        "Login holds",
        0,
        1,
        "user",
    )
    ((s,),) = [listed["stories"]]
    assert (s["title"], s["goal_id"], s["state"], s["notes"], s["closed_at"]) == (
        "Fix login",
        goal["id"],
        "todo",
        [],
        None,
    )
    # Closed only once each of its tasks is done (review T1: the page offers it only then).
    refused = client.patch(f"/api/stories/{story_id}", json={"closed": True})
    assert refused.status_code == 409, refused.text
    assert "2 of them are not" in refused.json()["detail"]
    for one in client.get(f"/api/projects/{pid}/backlog").json():
        client.patch(f"/api/backlog/{one['id']}", json={"status": "done"})
    # closed by the user: done, and the goal counts it
    closed = client.patch(f"/api/stories/{story_id}", json={"closed": True})
    assert closed.status_code == 200 and closed.json()["state"] == "done"
    assert tree(client, pid)["goals"][0]["stories_done"] == 1
    reopened = client.patch(f"/api/stories/{story_id}", json={"closed": False, "title": "Login"})
    assert (reopened.json()["state"], reopened.json()["title"]) == ("done?", "Login")
    renamed = client.patch(f"/api/goals/{goal['id']}", json={"title": "Sign-in holds"})
    assert renamed.status_code == 200 and renamed.json()["title"] == "Sign-in holds"


def test_close_the_story_only_closes_it(client, project_dir):
    """0.1.14: no story branch, no Close turn - a story an earlier version left on its branch (on
    its Orchestrator's record) closes at once, no turn started; the branch stays in git, untouched."""
    pid, (one,) = setup(client, project_dir, "one")
    story_id = client.post(f"/api/projects/{pid}/stories", json={"title": "s"}).json()["id"]
    client.patch(f"/api/backlog/{one}", json={"story_id": story_id, "status": "done"})
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    with client.app.state.session_factory() as session:
        run = Run(conversation_id=cid, task_id=one, status="completed")
        session.add(run)
        session.flush()
        run_id, held = run.id, {"on_branch": "koloni/s-abcd"}
        session.add(
            Agent(run_id=run.id, role_name="Lead", name="Lead", tools=[], depth=0, copy=held)
        )
        session.commit()
    closed = client.patch(f"/api/stories/{story_id}", json={"closed": True})
    assert closed.status_code == 200 and closed.json()["state"] == "done", closed.text
    with client.app.state.session_factory() as session:
        assert list(session.scalars(select(Run.id).where(Run.conversation_id == cid))) == [run_id]


def test_only_the_apps_own_page_writes_them(client, project_dir):
    pid, _ = setup(client, project_dir)
    del client.headers["Origin"]
    assert client.post(f"/api/projects/{pid}/goals", json={"title": "g"}).status_code == 403
    assert client.post(f"/api/projects/{pid}/stories", json={"title": "s"}).status_code == 403
    assert client.get(f"/api/projects/{pid}/stories").status_code == 200  # (reading is open)


def test_a_task_is_unlinked_with_null(client, project_dir):
    pid, (task,) = setup(client, project_dir, "a")
    story_id = client.post(f"/api/projects/{pid}/stories", json={"title": "s"}).json()["id"]
    client.patch(f"/api/backlog/{task}", json={"story_id": story_id})
    unlinked = client.patch(f"/api/backlog/{task}", json={"story_id": None})
    assert unlinked.status_code == 200 and unlinked.json()["story_id"] is None
    # a story's goal goes the same way
    goal_id = client.post(f"/api/projects/{pid}/goals", json={"title": "g"}).json()["id"]
    client.patch(f"/api/stories/{story_id}", json={"goal_id": goal_id})
    assert (
        client.patch(f"/api/stories/{story_id}", json={"goal_id": None}).json()["goal_id"] is None
    )


def test_links_across_projects_are_refused(client, project_dir, tmp_path):
    pid, (task,) = setup(client, project_dir, "a")
    other_dir = tmp_path / "other"
    other_dir.mkdir()
    other = client.post("/api/projects", json={"root_path": str(other_dir)}).json()["id"]
    theirs = client.post(f"/api/projects/{other}/stories", json={"title": "theirs"}).json()["id"]
    their_goal = client.post(f"/api/projects/{other}/goals", json={"title": "g"}).json()["id"]
    mine = client.post(f"/api/projects/{pid}/stories", json={"title": "mine"}).json()["id"]
    assert client.patch(f"/api/backlog/{task}", json={"story_id": theirs}).status_code == 422
    added = client.post(f"/api/projects/{pid}/backlog", json={"title": "b", "story_id": theirs})
    assert added.status_code == 422
    assert client.patch(f"/api/stories/{mine}", json={"goal_id": their_goal}).status_code == 422
    made = client.post(f"/api/projects/{pid}/stories", json={"title": "x", "goal_id": their_goal})
    assert made.status_code == 422
    assert client.patch(f"/api/backlog/{task}", json={"story_id": "nope"}).status_code == 422
    assert [t["title"] for t in client.get(f"/api/projects/{pid}/backlog").json()] == ["a"]


def test_deleting_a_story_or_goal_keeps_what_was_under_it(client, project_dir):
    pid, (task,) = setup(client, project_dir, "a")
    goal_id = client.post(f"/api/projects/{pid}/goals", json={"title": "g"}).json()["id"]
    story_id = client.post(
        f"/api/projects/{pid}/stories", json={"title": "s", "goal_id": goal_id}
    ).json()["id"]
    client.patch(f"/api/backlog/{task}", json={"story_id": story_id})
    assert client.delete(f"/api/goals/{goal_id}").status_code == 204
    assert tree(client, pid)["stories"][0]["goal_id"] is None
    assert client.delete(f"/api/stories/{story_id}").status_code == 204
    assert tree(client, pid) == {"goals": [], "stories": []}
    (left,) = client.get(f"/api/projects/{pid}/backlog").json()
    assert (left["title"], left["story_id"]) == ("a", None)
    assert client.delete(f"/api/stories/{story_id}").status_code == 404


def test_deleting_a_project_deletes_its_goals_and_stories(client, project_dir):
    pid, (task,) = setup(client, project_dir, "a")
    goal_id = client.post(f"/api/projects/{pid}/goals", json={"title": "g"}).json()["id"]
    story_id = client.post(
        f"/api/projects/{pid}/stories", json={"title": "s", "goal_id": goal_id}
    ).json()["id"]
    client.patch(f"/api/backlog/{task}", json={"story_id": story_id})
    assert client.delete(f"/api/projects/{pid}", headers=ORIGIN).status_code == 204
    from app.db.models import Goal

    with client.app.state.session_factory() as session:
        assert session.query(Goal).count() == 0 and session.query(Story).count() == 0


def test_a_storys_name_is_one_in_its_project_whatever_its_case(client, project_dir, tmp_path):
    """Review T2: an agent names a story by its title, whatever its case - so the project has one
    story of a name, open or closed (another project may have its own)."""
    pid, _ = setup(client, project_dir)
    first = client.post(f"/api/projects/{pid}/stories", json={"title": "Login"}).json()["id"]
    again = client.post(f"/api/projects/{pid}/stories", json={"title": " LOGIN "})
    assert again.status_code == 422 and "“Login”" in again.json()["detail"]
    other = client.post(f"/api/projects/{pid}/stories", json={"title": "Reset"}).json()["id"]
    assert client.patch(f"/api/stories/{other}", json={"title": "login"}).status_code == 422
    # (its own name in another case is no other story's)
    assert client.patch(f"/api/stories/{first}", json={"title": "LOGIN"}).status_code == 200
    tree_in = {"stories": [{"title": "login", "tasks": [{"title": "t"}]}], "tasks": []}
    assert client.post(f"/api/projects/{pid}/backlog/tree", json=tree_in).status_code == 422
    twice = {
        "stories": [
            {"title": "New", "tasks": [{"title": "a"}]},
            {"title": "NEW", "tasks": [{"title": "b"}]},
        ],
        "tasks": [],
    }
    assert client.post(f"/api/projects/{pid}/backlog/tree", json=twice).status_code == 422
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    theirs = client.post("/api/projects", json={"root_path": str(elsewhere)}).json()["id"]
    assert (
        client.post(f"/api/projects/{theirs}/stories", json={"title": "Login"}).status_code == 201
    )
    assert [s["title"] for s in tree(client, pid)["stories"]] == ["LOGIN", "Reset"]


def test_a_name_with_the_turkish_dotted_i_is_the_same_name(client, project_dir):
    """T2b: casefold makes İ an i with a dot of its own - LOGİN, LOGIN, login and logın are one."""
    pid, _ = setup(client, project_dir)
    first = client.post(f"/api/projects/{pid}/stories", json={"title": "zz135 Login"})
    assert first.status_code == 201, first.text
    for title in ("ZZ135 LOGİN", "ZZ135 LOGIN", "zz135 login", "zz135 logın"):
        again = client.post(f"/api/projects/{pid}/stories", json={"title": title})
        assert again.status_code == 422 and "“zz135 Login”" in again.json()["detail"], title
    twins = {
        "stories": [
            {"title": "Giriş İşi", "tasks": [{"title": "a"}]},
            {"title": "giriş işi", "tasks": [{"title": "b"}]},
        ],
        "tasks": [],
    }
    assert client.post(f"/api/projects/{pid}/backlog/tree", json=twins).status_code == 422
    with client.app.state.session_factory() as session:
        for title in ("ZZ135 LOGİN", "zz135 logın", "ZZ135 LOGIN"):
            assert stories.story_named(session, pid, title).id == first.json()["id"], title


def test_a_name_in_another_unicode_form_or_with_what_nobody_sees_is_the_same_name(
    client, project_dir
):
    """L6: NFKC, what nobody sees left out - a decomposed é, a zero width, a fullwidth letter."""
    pid, _ = setup(client, project_dir)
    for first, again in (
        ("Caf\u00e9", "Cafe\u0301"),
        ("Login", "Login\u200b"),
        ("\uff32eport", "report"),
        # (K1: an i with a dot above of its own - 'LOG\u0130N'.lower() in Python, toLowerCase() in JS)
        ("zz147 login", "zz147 logi\u0307n"),
        # (K2: two spaces or a tab show as one)
        ("zz148 login", "zz148  login"),
        ("zz149 login", "zz149\t\u200b LOGIN"),
    ):
        made = client.post(f"/api/projects/{pid}/stories", json={"title": first})
        assert made.status_code == 201, made.text
        twin = client.post(f"/api/projects/{pid}/stories", json={"title": again})
        assert twin.status_code == 422, (first, again)
    assert stories.name_key("LOGI\u0307N") == stories.name_key("login")  # (İ decomposed)
    assert stories.name_key("log\u0131\u0307n") == "login"


def test_a_name_nobody_can_see_is_refused(client, project_dir):
    """K3: a name of what nobody sees alone - a zero width, a braille blank - is a story nobody
    sees on the page nor can name; refused wherever a story is named."""
    pid, _ = setup(client, project_dir)
    for title in ("\u200b", "\u2800\u200b", " \ufe0f "):
        made = client.post(f"/api/projects/{pid}/stories", json={"title": title})
        assert made.status_code == 422 and made.json()["detail"] == stories.NO_NAME, title
    sid = client.post(f"/api/projects/{pid}/stories", json={"title": "Seen"}).json()["id"]
    assert client.patch(f"/api/stories/{sid}", json={"title": "\u200b"}).status_code == 422
    drawn = {"stories": [{"title": "\u200b", "tasks": [{"title": "t"}]}], "tasks": []}
    added = client.post(f"/api/projects/{pid}/backlog/tree", json=drawn)
    assert added.status_code == 422 and added.json()["detail"] == stories.NO_NAME
    with pytest.raises(backlog.Refused, match=stories.NO_NAME):
        agent(client, pid, "add_task", title="t", story="\u200b")
    assert [s["title"] for s in tree(client, pid)["stories"]] == ["Seen"]
    assert client.get(f"/api/projects/{pid}/backlog").json() == []


def test_a_blank_looking_character_in_a_name_is_a_blank():
    # (review of k-story-kucuk2: a braille blank shows as a space, so it is one)
    assert (
        stories.name_key("Login\u2800Page")
        == stories.name_key("Login Page")
        != stories.name_key("LoginPage")
    )
    assert stories.name_key("\u2800\u3164") == ""


def test_a_name_two_stories_of_an_older_store_share_is_the_exact_ones_or_refused(
    client, project_dir
):
    """Codex P2-1: two open stories made before 0.1.9, their names apart only by a run of blanks
    or a case, are one name now - an agent's task goes to the one of exactly its title; where
    neither is, which one is meant is the agent's to say, never the first's by chance."""
    pid, _ = setup(client, project_dir)
    with client.app.state.session_factory() as session:
        first = stories.add_story(session, pid, "Batch  Alpha", None, "user")
        second = stories.add_story(session, pid, "Batch Alpha", None, "user")
        session.commit()
        ids = first.id, second.id
    agent(client, pid, "add_task", title="t1", story="Batch Alpha")
    (task,) = client.get(f"/api/projects/{pid}/backlog").json()
    assert task["story_id"] == ids[1]
    with client.app.state.session_factory() as session:
        assert stories.story_named(session, pid, "Batch  Alpha").id == ids[0]
        assert stories.story_named(session, pid, "Batch Alpha").id == ids[1]
    with pytest.raises(backlog.Refused, match='"Batch  Alpha", "Batch Alpha" - give the exact'):
        agent(client, pid, "add_task", title="t2", story="BATCH ALPHA")
    assert [task["title"] for task in client.get(f"/api/projects/{pid}/backlog").json()] == ["t1"]


def test_a_goal_name_nobody_can_see_is_refused(client, project_dir):
    """S1: as a story's (K3) - wherever a goal is named: added, renamed, drafted. (An agent's
    add_task takes no goal since 0.1.10: the goal level is hidden.)"""
    pid, _ = setup(client, project_dir)
    for title in ("\u200b", "\u2800\u200b", " \ufe0f "):
        made = client.post(f"/api/projects/{pid}/goals", json={"title": title})
        assert made.status_code == 422 and made.json()["detail"] == stories.NO_GOAL_NAME, title
    gid = client.post(f"/api/projects/{pid}/goals", json={"title": "Seen"}).json()["id"]
    renamed = client.patch(f"/api/goals/{gid}", json={"title": "\u200b"})
    assert renamed.status_code == 422 and renamed.json()["detail"] == stories.NO_GOAL_NAME
    drawn = {"goal": "\u200b", "stories": [{"title": "S", "tasks": [{"title": "t"}]}], "tasks": []}
    added = client.post(f"/api/projects/{pid}/backlog/tree", json=drawn)
    assert added.status_code == 422 and added.json()["detail"] == stories.NO_GOAL_NAME
    assert [goal["title"] for goal in tree(client, pid)["goals"]] == ["Seen"]
    assert tree(client, pid)["stories"] == []
    assert client.get(f"/api/projects/{pid}/backlog").json() == []
    # An agent's goal, from an older prompt, is not taken: its new story goes under none.
    agent(client, pid, "add_task", title="t", story="New", goal="\u2800")
    with client.app.state.session_factory() as session:
        assert [(s.title, s.goal_id) for s in session.query(Story).all()] == [("New", None)]
    assert [goal["title"] for goal in tree(client, pid)["goals"]] == ["Seen"]
