"""A story's tasks and topics as chats from before 0.2.0 left them on record (To-do ran its tasks
in chats itself then): what is whose, and what a lead is told of them. The rows are set here."""

from datetime import timedelta

import pytest

from app.db.models import Agent, BacklogTask, Run, Story, Topic, now
from app.teams.team import quoted
from app.todo import backlog, stories, topics
from app.told.memory import EARLIER_TOPICS
from tests.test_backlog import setup
from tests.test_chat_flow import text


def db(client):
    return client.app.state.session_factory()


@pytest.fixture
def story(client, project_dir):
    """A project with a story of four tasks, a chat, and the story's topic in it; (session, story,
    topic, tasks by title)."""
    pid, _ = setup(client, project_dir)
    sid = client.post(f"/api/projects/{pid}/stories", json={"title": "Login düzelt"}).json()["id"]
    ids = {
        title: client.post(
            f"/api/projects/{pid}/backlog", json={"title": title, "story_id": sid}
        ).json()["id"]
        for title in ("t1", "t2", "t3", "t4")
    }
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    with db(client) as session:
        topic = Topic(conversation_id=cid, title="Login düzelt", story_id=sid)
        session.add(topic)
        session.commit()
        yield (
            session,
            session.get_one(Story, sid),
            topic,
            {title: session.get_one(BacklogTask, one) for title, one in ids.items()},
        )


def turn_of(session, topic, task=None, ago=timedelta(minutes=5), ended=True, **lead):
    """A turn of `task` (None: the user's own) in `topic`, started `ago`, with its Lead."""
    started = now() - ago
    one = Run(
        conversation_id=topic.conversation_id,
        topic_id=topic.id,
        task_id=task.id if task else None,
        status="completed" if ended else "running",
        started_at=started,
        ended_at=started + timedelta(minutes=1) if ended else None,
    )
    session.add(one)
    session.flush()
    session.add(Agent(run_id=one.id, role_name="Lead", name="Lead", tools=[], depth=0, **lead))
    session.flush()
    return one


def test_earlier_topics_are_told_by_name_a_storys_too(story):
    session, s, topic, t = story
    cid = topic.conversation_id
    lone = Topic(conversation_id=cid, title="Footer’daki yıl yanlış")
    plain = Topic(conversation_id=cid, title="Just a question")
    here = Topic(conversation_id=cid, title="Now")
    session.add_all([lone, plain, here])
    session.flush()
    turn_of(session, topic, t["t1"], ago=timedelta(minutes=9))
    loose = BacklogTask(
        project_id=s.project_id, title="year", position=9, created_by="user", status="blocked"
    )
    session.add(loose)
    session.flush()
    turn_of(session, lone, loose, ago=timedelta(minutes=8))
    turn_of(session, plain, ago=timedelta(minutes=7))
    now_ = turn_of(session, here, ended=False)
    titles = [one.title for one in topics.earlier_topics(session, now_)]
    assert titles == ["Login düzelt", "Footer’daki yıl yanlış", "Just a question"]
    assert topics.titles_line(session, now_, quoted) == EARLIER_TOPICS.format(
        titles=", ".join(map(quoted, titles))
    )


def test_a_task_whose_story_is_another_projects_is_of_no_story(make_client, project_dir, tmp_path):
    """LOW 3 (To-do C re-review): a story's id on a task is no key - set by hand to another
    project's story, the task has no story."""
    client, _model = make_client([text("ok")])
    pid, (tid,) = setup(client, project_dir, "lone")
    other = tmp_path / "other"
    other.mkdir()
    elsewhere = client.post("/api/projects", json={"root_path": str(other)}).json()["id"]
    theirs = client.post(f"/api/projects/{elsewhere}/stories", json={"title": "Theirs zq"})
    with db(client) as session:
        session.get_one(BacklogTask, tid).story_id = theirs.json()["id"]
        session.commit()
    (row,) = client.get(f"/api/projects/{pid}/backlog").json()
    assert row["story_title"] is None
    with db(client) as session:
        task = session.get_one(BacklogTask, tid)
        assert stories.story_of(session, task.story_id, task.project_id) is None


def test_another_projects_story_on_a_task_row_is_not_waited_for_adopted_nor_tidied(
    client, project_dir, tmp_path
):
    """A story's id on a task row is no key: another project's story there, set outside KOLONİ -
    Approve does not make it the user's, and turning down the task's proposal does not delete it."""
    pid, (mine,) = setup(client, project_dir, "mine")
    other = tmp_path / "other"
    other.mkdir()
    elsewhere = client.post("/api/projects", json={"root_path": str(other)}).json()["id"]
    with db(client) as session:
        theirs = stories.add_story(session, elsewhere, "Theirs zq", None, "agent")
        task = session.get_one(BacklogTask, mine)
        task.story_id = theirs.id
        task.status = "proposed"
        backlog.decide(session, task, approve=True)
        assert theirs.created_by == "agent"
        task.status = "proposed"
        assert backlog.decide(session, task, approve=False) is None
        assert session.get(Story, theirs.id) is not None
        session.rollback()


def test_a_task_row_of_another_project_naming_the_story_is_none_of_its_tasks(
    story, client, tmp_path
):
    """L2: a story's id on a row of another project (set outside KOLONİ) does not make that row
    one of the story's tasks: not listed, not counted."""
    session, s, topic, t = story
    other = tmp_path / "other"
    other.mkdir()
    elsewhere = client.post("/api/projects", json={"root_path": str(other)}).json()["id"]
    theirs_chat = client.post(f"/api/projects/{elsewhere}/conversations").json()["id"]
    planted = backlog.add(session, elsewhere, {"title": "Theirs zq", "story_id": s.id}, "user")
    planted.status, planted.conversation_id = "blocked", theirs_chat
    session.flush()
    assert [one.id for one in stories.tasks_of(session, s.id)] == [one.id for one in t.values()]
    assert stories.not_closable(session, s) == 4
    session.rollback()
