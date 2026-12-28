"""A message's chain (`app.agent.chain`): the turn of the user's own message and the answers its
agents' reports wake after it (`Run.woken`) count together for the token limit and the roles the
message names - and a woken answer is never the user's own word for a push. Any
other turn is its own chain. What is at work (`busy_runs`) counts an agent still at work after its
answer. Rows are written by hand: no agent outlives its answer yet."""

from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app.agent import AgentRunner
from app.agent.chain import branch_held, busy_runs, chain_of, roots_of
from app.agent.ctx import Ctx
from app.agent.judge_mixin import STARTED_ELSE
from app.agent.take_in_texts import MAY
from app.agent.words import WHY_NOT
from app.api.conversations import _kept_from_deleting, _users_own_message
from app.db.models import Agent, Conversation, Merge, Message, Project, Role, Run, new_chat, now
from app.toolbox.tools import ToolError


def _chat(session, project=None):
    chat = new_chat(session, project)
    session.add(chat)
    session.flush()
    return chat.id


def _turns(session, cid, kinds, at=None):
    """Turns of chat `cid`, one a kind - "you" (`by_user`, with its message), "woken" (woken by the
    last "you" of these, `woken_by`; none before it: by none), "todo" - all written at the same
    moment where `at` is given: their order is the order they are added."""
    ids, last = [], None
    for kind in kinds:
        run = Run(
            conversation_id=cid,
            status="completed",
            by_user=kind == "you",
            woken=kind == "woken",
            woken_by=last if kind == "woken" else None,
            task_id="t" if kind == "todo" else None,
            **({"created_at": at} if at else {}),
        )
        session.add(run)
        session.flush()
        if kind == "you":
            session.add(Message(conversation_id=cid, run_id=run.id, role="user", content="go"))
            last = run.id
        ids.append(run.id)
    session.flush()
    return ids


def _agent(session, run_id, spent=0, status="completed", name="Coder", depth=1):
    agent = Agent(
        run_id=run_id,
        name=name,
        role_name="Coder",
        tools=[],
        depth=depth,
        status=status,
        input_tokens_total=spent,
        output_tokens=0,
    )
    session.add(agent)
    session.flush()
    return agent


def _lead(run_id, cid):
    """The Orchestrator of a turn that may open agents, in a folder (take_in is offered so only)."""
    who = {"agent_id": "lead", "role": "Orchestrator", "tools": ("spawn_agent",), "depth": 0}
    return Ctx(run_id=run_id, cid=cid, root=".", **who)


def test_where_each_wake_leads_back_to():
    woke = {"c": "b", "b": "a", "d": "a", "f": "e", "y": "x", "x": "y", "z": "y"}
    back = {"b": "a", "c": "a", "d": "a", "f": "e", "x": None, "y": None, "z": None}
    assert roots_of(woke) == back  # (in any order; a loop leads nowhere)


def test_chain_starts_at_the_newest_message_of_yours(client):
    with client.app.state.session_factory() as session:
        cid, other = _chat(session), _chat(session)
        at = now()  # (one moment for all: the order is the rows')
        lone, a, w1, todo, w2 = _turns(session, cid, ["woken", "you", "woken", "todo", "woken"], at)
        (elsewhere,) = _turns(session, other, ["woken"], at)  # (another chat's, in between)
        b, w3 = _turns(session, cid, ["you", "woken"], at)
        assert chain_of(session, a) == [a, w1, w2]
        assert chain_of(session, w2) == chain_of(session, w1) == [a, w1, w2]
        assert chain_of(session, b) == chain_of(session, w3) == [b, w3]
        # Any other turn, a woken one with no message of yours before it, another chat's: alone.
        assert chain_of(session, todo) == [todo]
        assert chain_of(session, lone) == [lone]
        assert chain_of(session, elsewhere) == [elsewhere]
        assert chain_of(session, "gone") == ["gone"]


def test_findings_from_takes_the_newest_agent_of_that_name_in_the_chain(client):
    runner = client.app.state.runner
    with client.app.state.session_factory() as session:
        cid = _chat(session)
        a, w1, w2, b = _turns(session, cid, ["you", "woken", "woken", "you"])
        for run_id in (a, w1):
            found = {"what": f"seen in {run_id}", "kind": "code", "role": None, "blocking": True}
            _agent(session, run_id, name="Reviewer").findings = [found]
        coder = session.scalar(select(Role).where(Role.name == "Coder"))
        session.commit()
        (_id, handed), _, told = runner._findings_handed(
            _lead(w2, cid), "reviewer", coder, "Fix it"
        )
        assert f"seen in {w1}" in handed and f"seen in {a}" not in handed and not told
        # (A new one of a later answer looked again since - not one that an agent of it opened.)
        for name, depth in (("Reviewer 2", 1), ("Reviewer 3", 2)):
            _agent(session, w2, name=name, depth=depth).findings = []
        session.commit()
        *_, told = runner._findings_handed(_lead(w2, cid), "reviewer", coder, "Fix it")
        assert "Reviewer 2, opened after Reviewer, found nothing" in told
        # (...also where it found nothing: what the one before it found is not handed on)
        newest = _agent(session, w2, name="Reviewer")
        newest.findings = []
        session.commit()
        with pytest.raises(ToolError, match="Reviewer has no findings to hand on"):
            runner._findings_handed(_lead(w2, cid), "reviewer", coder, "Fix it")
        session.delete(newest)
        session.commit()
        with pytest.raises(ToolError, match="no agent of this turn is named"):  # (your next one)
            runner._findings_handed(_lead(b, cid), "reviewer", coder, "Fix it")
        # ...but one whose report your next answer was given: it waited for that one (you stopped).
        lead = _lead(b, cid)
        reviewer = session.scalar(select(Agent).where(Agent.run_id == w1, Agent.depth == 1))
        told = Message(conversation_id=cid, run_id=b, agent_id=None, role="agent")
        told.agent_id = _agent(session, b, name="Lead", depth=0).id
        told.content, told.from_agent_id = "It fails.", reviewer.id
        session.add(told)
        session.commit()
        (one, handed), *_ = runner._findings_handed(lead, "reviewer", coder, "Fix it")
        assert one == reviewer.id and f"seen in {w1}" in handed
        # ...not a note to another agent of this answer, nor one of another chat's agent.
        told.agent_id = _agent(session, b).id
        session.commit()
        with pytest.raises(ToolError, match="no agent of this turn is named"):
            runner._findings_handed(lead, "reviewer", coder, "Fix it")
        told.agent_id = _agent(session, b, name="Lead", depth=0).id
        session.get_one(Run, w1).conversation_id = _chat(session)
        session.commit()
        with pytest.raises(ToolError, match="no agent of this turn is named"):
            runner._findings_handed(lead, "reviewer", coder, "Fix it")


def test_token_limit_counts_the_whole_chain(client):
    with client.app.state.session_factory() as session:
        cid = _chat(session)
        a, w1, todo, b = _turns(session, cid, ["you", "woken", "todo", "you"])
        for run_id, spent in ((a, 100), (w1, 20), (todo, 5), (b, 7)):
            _agent(session, run_id, spent)
        assert AgentRunner._turn_spent(session, a)[0] == 120
        assert AgentRunner._turn_spent(session, w1)[0] == 120
        # A To-do task's turn counts itself, as before; a later message starts its own count.
        assert AgentRunner._turn_spent(session, todo)[0] == 5
        assert AgentRunner._turn_spent(session, b)[0] == 7


def _waiting_piece(session, run_id):
    """A piece of `run_id`'s Coder, kept for the Orchestrator's take_in; its tests said none."""
    agent = _agent(session, run_id)
    agent.task = "the CSV export"
    session.add(
        Merge(
            run_id=run_id,
            agent_id=agent.id,
            status="interrupted",
            files=[],
            kept_in="kept",
            taken={"waits": True},
        )
    )
    session.flush()


def test_a_woken_answer_and_a_later_message_list_an_earlier_piece_with_the_one_clause(client):
    """S3: the clause no longer hangs on the chain - a woken answer of the piece's own message and
    the turns of a later message are told the same `MAY`."""
    runner = client.app.state.runner
    with client.app.state.session_factory() as session:
        cid = _chat(session)
        a, _w1, w2 = _turns(session, cid, ["you", "woken", "woken"])
        (todo,) = _turns(session, cid, ["todo"])
        _waiting_piece(session, a)
        b, w3 = _turns(session, cid, ["you", "woken"])
        session.commit()
        assert runner._takes_in(w2) is True and runner._users_chain(w2) is True
        # (an old To-do task's turn takes in too - K1 - its agents waited for)
        assert runner._takes_in(todo) is True and runner._users_chain(todo) is False
        for run_id in (w2, b, w3):
            listed = runner._waiting_told(session, _lead(run_id, cid))
            assert MAY in listed, listed


def test_a_woken_answer_with_no_message_before_it_takes_in_and_waits_for_its_agents(client):
    """K1: no answer takes work in by itself - this one with take_in too; nothing of the user's
    message is its, so no agent of its outlives it (`_users_chain`)."""
    runner = client.app.state.runner
    with client.app.state.session_factory() as session:
        cid = _chat(session)
        (lone,) = _turns(session, cid, ["woken"])
        session.commit()
    assert runner._takes_in(lone) is True and runner._users_chain(lone) is False


def test_send_now_enters_a_woken_answer(client):
    runner = client.app.state.runner
    with client.app.state.session_factory() as session:
        cid = _chat(session)
        (w1,) = _turns(session, cid, ["woken"])
        session.get_one(Run, w1).status = "running"
        todo_chat = _chat(session)
        (todo,) = _turns(session, todo_chat, ["todo"])
        session.get_one(Run, todo).status = "running"
        session.commit()

    class Running:
        def done(self):
            return False

    runner._tasks[w1] = runner._tasks[todo] = Running()
    try:
        assert runner.takes_word(cid, None) == (w1, "")
        assert runner.takes_word(todo_chat, None) == (
            None,
            WHY_NOT.format(what="a To-do task's turn"),
        )
    finally:
        runner._tasks.pop(w1)
        runner._tasks.pop(todo)


def test_send_now_makes_the_woken_answer_yours(client):
    with client.app.state.session_factory() as session:
        cid = _chat(session)
        a, w1 = _turns(session, cid, ["you", "woken"])
        conversation = session.get_one(Conversation, cid)
        woken = session.get_one(Run, w1)
        assert woken.by_user is False
        _users_own_message(None, conversation, woken, "and the tests")
        session.flush()
        assert woken.by_user is True
        # Yours now - and still of the message whose agent woke it: what it spends counts there.
        assert chain_of(session, w1) == chain_of(session, a) == [a, w1]


def test_a_woken_answer_whose_head_start_is_gone_is_asked_as_one_koloni_started(client):
    # (the owner, 20 Dec 2026: not refused in code - the question says KOLONİ started it, so only
    # a standing word of theirs can cover a push)
    runner = client.app.state.runner
    with client.app.state.session_factory() as session:
        cid = _chat(session)
        a, w1 = _turns(session, cid, ["you", "woken"])
        session.add(
            Message(conversation_id=cid, run_id=a, role="user", content="Push it to origin.")
        )
        session.commit()
    with client.app.state.session_factory() as session:
        assert runner._push_turn(session, _lead(w1, cid)) is None
        assert runner._started_by(session, w1) == STARTED_ELSE


def test_a_todo_turn_is_its_own_chain(client):
    runner = client.app.state.runner
    with client.app.state.session_factory() as session:
        cid = _chat(session)
        a, todo, w1 = _turns(session, cid, ["you", "todo", "woken"])
        assert chain_of(session, todo) == [todo]
        assert chain_of(session, a) == [a, w1]
        session.commit()
    assert runner._users_chain(todo) is False  # (its agents waited for: its own chain)


def test_named_role_opens_from_the_chains_message(client):
    with client.app.state.session_factory() as session:
        cid = _chat(session)
        a, w1 = _turns(session, cid, ["you", "woken"])
        session.query(Message).filter(Message.run_id == a).one().content = "let the Tester check it"
        todo_chat = _chat(session)
        (todo,) = _turns(session, todo_chat, ["todo"])
        session.add(
            Message(
                conversation_id=todo_chat,
                run_id=todo,
                role="user",
                content="let the Tester check it",
            )
        )
        lone_chat = _chat(session)
        (lone,) = _turns(session, lone_chat, ["woken"])
        session.query(Role).filter(
            Role.name == "Tester"
        ).one().enabled = False  # (asked of those off)
        session.flush()
        assert "tester" in AgentRunner._named(session, a)
        assert "tester" in AgentRunner._named(session, w1)
        assert AgentRunner._named(session, todo) == frozenset()  # (not your message)
        assert AgentRunner._named(session, lone) == frozenset()


def test_busy_counts_an_agent_at_work_after_its_answer(client):
    factory = client.app.state.session_factory
    with factory() as session:
        project = Project(name="p", root_path=str(client.app.state.settings.runtime_root))
        session.add(project)
        session.flush()
        cid = _chat(session, project)
        (a,) = _turns(session, cid, ["you"])
        session.get_one(Run, a).ended_at = now() - timedelta(seconds=1)
        coder = _agent(session, a, status="running")
        conversation = session.get_one(Conversation, cid)
        conversation.archived_at = now()
        session.commit()
        busy = select(func.count()).select_from(Run).where(busy_runs())
        assert session.scalar(busy) == 1
        assert branch_held(session, project.id) is not None
        # (named, with what to do: S2 - `test_outlive_scenarios`)
        assert _kept_from_deleting(session, conversation) == "Coder is still at work: stop it first"
        assert client.get("/api/hold").json()["running"] == 1
        coder.status = "completed"
        session.commit()
        assert session.scalar(busy) == 0
        assert branch_held(session, project.id) is None
        assert client.get("/api/hold").json()["running"] == 0


def test_the_chain_is_who_woke_it_not_where_it_stands(client):
    with client.app.state.session_factory() as session:
        cid, other = _chat(session), _chat(session)
        a, b = _turns(session, cid, ["you", "you"])  # (a later message, a queued plan turn...)
        woken = Run(conversation_id=cid, status="completed", woken=True, woken_by=a)
        again = Run(conversation_id=cid, status="completed", woken=True)
        session.add_all([woken, again])
        session.flush()
        again.woken_by = woken.id  # (woken by an agent of the woken answer: still a's)
        (theirs,) = _turns(session, other, ["you"])
        stray = Run(conversation_id=cid, status="completed", woken=True, woken_by=theirs)
        session.add(stray)
        session.flush()
        assert chain_of(session, woken.id) == chain_of(session, a) == [a, woken.id, again.id]
        assert chain_of(session, b) == [b]  # (never its head: it woke nothing)
        assert chain_of(session, stray.id) == [stray.id]  # (another chat's turn: no head)


def test_send_now_into_a_woken_answer_keeps_what_the_chain_spent(client):
    with client.app.state.session_factory() as session:
        cid = _chat(session)
        a, w1 = _turns(session, cid, ["you", "woken"])
        _agent(session, a, 900)
        _agent(session, w1, 50)
        before = AgentRunner._turn_spent(session, w1)[0]
        _users_own_message(
            None, session.get_one(Conversation, cid), session.get_one(Run, w1), "and"
        )
        session.flush()
        assert before == AgentRunner._turn_spent(session, w1)[0] == 950


def test_a_woken_answer_keeps_no_preference(client, project_dir):
    from app.toolbox.tools import ToolError
    from app.toolbox.tools_at_work import NOT_THEIRS

    runner = client.app.state.runner
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    with client.app.state.session_factory() as session:
        cid = _chat(session, session.get_one(Project, pid))
        a, w1 = _turns(session, cid, ["you", "woken"])
        session.commit()
    ctx = Ctx(
        run_id=w1,
        cid=cid,
        root=str(project_dir),
        agent_id="l",
        role="Orchestrator",
        tools=(),
        depth=0,
    )
    quote = "From now on, answers stay short and plain."
    with pytest.raises(ToolError, match=NOT_THEIRS[:30]):
        runner._suggest_preference(ctx, {"quote": quote, "standing": True, "scope": "project"})
