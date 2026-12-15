"""The chat list (`GET /api/conversations`) asks the database a fixed number of times, however
many chats there are: each chat's waiting reports are counted in one query for all of them
(`reports_waiting`), as `_waiting_notes` finds them one chat at a time. The list asked once per
chat before (853 ms at 450 chats against 29 ms in 0.1.13): the page waited behind it."""

from datetime import timedelta

from sqlalchemy import event, select

from app.agent.living_mixin import LivingMixin, reports_waiting
from app.db.models import (
    Agent,
    BacklogTask,
    Conversation,
    ConversationTeam,
    Merge,
    Message,
    Project,
    Run,
    Team,
    now,
)


def _chat(session, project=None, **run):
    """A chat whose one turn ended, with its Orchestrator and a sub-agent; (chat, run, lead, sub)."""
    chat = Conversation(project_id=project.id if project else None, title="chat")
    session.add(chat)
    session.flush()
    turn = Run(
        conversation_id=chat.id,
        **{"status": "completed", "by_user": True, "ended_at": now() - timedelta(hours=1), **run},
    )
    session.add(turn)
    session.flush()
    lead = Agent(run_id=turn.id, role_name="Lead", name="Lead", tools=[], depth=0)
    session.add(lead)
    session.flush()
    sub = Agent(
        run_id=turn.id,
        role_name="Coder",
        name="Coder",
        tools=[],
        depth=1,
        parent_agent_id=lead.id,
    )
    session.add(sub)
    session.flush()
    return chat, turn, lead, sub


def _report(session, chat, turn, to, sender, after=True, delivered=False):
    """A report from `sender` left for `to`: after its turn ended (`after`) or as it did."""
    session.add(
        Message(
            conversation_id=chat.id,
            run_id=turn.id,
            agent_id=to.id,
            from_agent_id=sender.id,
            role="agent",
            content="done",
            delivered_at=now() if delivered else None,
            created_at=turn.ended_at + timedelta(minutes=1 if after else -1),
        )
    )


def _seed(session, chats: int) -> None:
    """`chats` chats, of a project or none; some with waiting reports, a team, a To-do task at
    work or a kept working copy - each of what the list shows of a chat."""
    project = Project(name=f"zz project {chats}", root_path=f"/zz/{now().timestamp()}-{chats}")
    team = Team(name=f"zz team {chats}")
    session.add_all([project, team])
    session.flush()
    for at in range(chats):
        chat, turn, lead, sub = _chat(session, project if at % 2 else None)
        if at % 3 == 0:
            for _ in range(1 + at % 4):
                _report(session, chat, turn, lead, sub)
        if at % 2:
            chat.teams = [ConversationTeam(team_id=team.id, picked_by="user", position=0)]
            session.add(
                BacklogTask(
                    project_id=project.id,
                    title=f"task {at}",
                    status="doing" if at % 4 == 1 else "review",
                    position=at,
                    conversation_id=chat.id,
                    created_by="user",
                )
            )
        if at % 5 == 0:
            session.add(
                Merge(run_id=turn.id, agent_id=sub.id, status="interrupted", files=[], kept_in="x")
            )
    session.commit()


def _counted(client):
    """GET /api/conversations: its body and how many statements its own session sent."""
    factory = client.app.state.session_factory
    engine = factory.kw["bind"]
    ours, sent = set(), []

    def begun(_session, _transaction, connection):
        ours.add(connection)

    def counted(conn, _cursor, statement, *_rest):
        if conn in ours:
            sent.append(statement)

    def made():
        session = factory()
        event.listen(session, "after_begin", begun)
        return session

    client.app.state.session_factory = made  # (only the request's session: never the runner's)
    event.listen(engine, "before_cursor_execute", counted)
    try:
        response = client.get("/api/conversations")
    finally:
        event.remove(engine, "before_cursor_execute", counted)
        client.app.state.session_factory = factory
    assert response.status_code == 200, response.text
    return response.json(), sent


def test_the_list_asks_the_same_number_of_times_for_5_chats_and_for_25(client):
    with client.app.state.session_factory() as session:
        _seed(session, 5)
    few, sent_few = _counted(client)
    with client.app.state.session_factory() as session:
        _seed(session, 20)
    many, sent_many = _counted(client)
    assert (len(few), len(many)) == (5, 25)
    assert sum(one["reports"] for one in many) > sum(one["reports"] for one in few) > 0
    for key in ("kept", "teams", "backlog_task"):  # (each shown: each a part of the count)
        assert any(one[key] for one in few), key
    assert len(sent_many) == len(sent_few), (len(sent_few), len(sent_many), sent_many)


def test_each_chats_count_is_what_waiting_notes_finds(client, tmp_path):
    factory = client.app.state.session_factory
    with factory() as session:
        one = Project(name="zz project 1", root_path=str(tmp_path / "zz1"))
        two = Project(name="zz project 2", root_path=str(tmp_path / "zz2"))
        session.add_all([one, two])
        session.flush()
        bare = Conversation(project_id=one.id, title="no agents")  # (no turn, no agent)
        session.add(bare)
        session.flush()

        # Read: delivered.
        chat, turn, lead, sub = _chat(session, one)
        _report(session, chat, turn, lead, sub, delivered=True)
        # Unread, after the turn ended; and one as it ended, from its sub-agent; two turns.
        chat, turn, lead, sub = _chat(session, two)
        _report(session, chat, turn, lead, sub)
        _report(session, chat, turn, lead, sub, after=False)
        later = Run(conversation_id=chat.id, status="failed", woken=True, ended_at=turn.ended_at)
        session.add(later)
        session.flush()
        lead2 = Agent(run_id=later.id, role_name="Lead", name="Lead", tools=[], depth=0)
        session.add(lead2)
        session.flush()
        _report(session, chat, later, lead2, lead2)
        both = chat.id
        # Put away (archived): its report still waits - it wakes nothing, the list says it.
        chat, turn, lead, sub = _chat(session, one)
        chat.archived_at = now()
        _report(session, chat, turn, lead, sub)
        # From deeper down as the turn ended: only where an agent outlived the answer.
        for outlived in (False, True):
            chat, turn, lead, sub = _chat(session, two, outlived=outlived)
            deep = Agent(
                run_id=turn.id, role_name="Helper", tools=[], depth=2, parent_agent_id=sub.id
            )
            session.add(deep)
            session.flush()
            _report(session, chat, turn, lead, deep, after=False)
        # Never counted: a turn still at work, a task's, a plan's, a trigger's, a note to a
        # sub-agent, a note from no agent of the turn as it ended.
        for run in (
            {"status": "running"},
            {"task_id": "t1"},
            {"plan_turn": True},
            {"by_user": False},
        ):
            chat, turn, lead, sub = _chat(session, one, **run)
            _report(session, chat, turn, lead, sub)
        chat, turn, lead, sub = _chat(session, two)
        _report(session, chat, turn, sub, lead)  # (to a sub-agent)
        _report(session, chat, turn, lead, lead, after=False)  # (its own, as it ended)
        # A plain chat's, by the user's click (an approved plan's work).
        chat, turn, lead, sub = _chat(session, None, by_user=False, users_click=True)
        _report(session, chat, turn, lead, sub)
        # In chat A, of a turn of chat B: neither A's nor B's (the turn is the message's chat's).
        a, _turn, _lead, _sub = _chat(session, one)
        _b, turn, lead, sub = _chat(session, two)
        _report(session, a, turn, lead, sub)
        # Not an agent's message (a line of KOLONİ's in an agent's name): none.
        chat, turn, lead, sub = _chat(session, one)
        _report(session, chat, turn, lead, sub)
        session.flush()
        session.query(Message).filter(Message.conversation_id == chat.id).update({"role": "koloni"})
        session.commit()

        ids = list(session.scalars(select(Conversation.id)))
        counts = reports_waiting(session, ids)
        each = {cid: len(LivingMixin._waiting_notes(session, cid, None)) for cid in ids}
        assert {cid: counts.get(cid, 0) for cid in ids} == each
        assert sorted(each.values()) == [0] * 11 + [1, 1, 1, 3], each
        # (`None`: no turn left out - an answer at work leaves its own reports out, `_adopt_notes`)
        assert len(LivingMixin._waiting_notes(session, both, later.id)) == 2

    listed = {row["id"]: row["reports"] for row in client.get("/api/conversations").json()}
    assert listed == each
