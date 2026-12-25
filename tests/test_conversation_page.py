"""A long chat opens on its newest turns (`GET /api/conversations/{id}?turns=N`): ~600 turns were
~15 MB in one answer, sent again at every dropped event stream. Older turns come a page at a time
(`before=`); one that still waits for the user comes with the first page, whatever its age. Without
`turns` the answer is the whole chat, as before."""

from datetime import timedelta

from app.db.models import (
    Agent,
    Command,
    FileChange,
    Merge,
    Message,
    Question,
    Run,
    ToolCall,
    WebRequest,
    now,
)

ORIGIN = "http://127.0.0.1:8790"


def chat_of(client, project_dir, turns: int) -> tuple[str, list[str]]:
    """A chat of `turns` turns, a minute apart, each with its question and its answer; the run ids,
    oldest first."""
    client.headers["Origin"] = ORIGIN
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    ids = []
    start = now() - timedelta(days=1)
    with client.app.state.session_factory() as session:
        for n in range(turns):
            at = start + timedelta(minutes=n)
            run = Run(conversation_id=cid, status="completed", created_at=at, by_user=True)
            session.add(run)
            session.flush()
            lead = Agent(run_id=run.id, role_name="Lead", name="Lead", tools=[], status="completed")
            session.add(lead)
            session.flush()
            session.add_all(
                [
                    Message(conversation_id=cid, run_id=run.id, role="user", content=f"ask {n}"),
                    Message(
                        conversation_id=cid,
                        run_id=run.id,
                        agent_id=lead.id,
                        role="assistant",
                        content=f"answer {n}",
                    ),
                ]
            )
            ids.append(run.id)
        session.commit()
    return cid, ids


def lead_of(client, run_id: str) -> str:
    with client.app.state.session_factory() as session:
        return session.query(Agent.id).filter(Agent.run_id == run_id).scalar()


def test_a_long_chat_opens_on_its_newest_turns_and_reads_older_ones_a_page_at_a_time(
    client, project_dir
):
    cid, ids = chat_of(client, project_dir, 12)
    page = client.get(f"/api/conversations/{cid}", params={"turns": 5}).json()
    assert [run["id"] for run in page["runs"]] == ids[7:]
    assert [m["content"] for m in page["messages"]][:2] == ["ask 7", "answer 7"]
    assert len(page["messages"]) == 10 and {a["run_id"] for a in page["agents"]} == set(ids[7:])
    assert (page["older"], page["older_from"]) == (7, ids[7])
    earlier = client.get(
        f"/api/conversations/{cid}", params={"turns": 5, "before": page["older_from"]}
    ).json()
    assert [run["id"] for run in earlier["runs"]] == ids[2:7]
    assert (earlier["older"], earlier["older_from"]) == (2, ids[2])
    first = client.get(
        f"/api/conversations/{cid}", params={"turns": 5, "before": earlier["older_from"]}
    ).json()
    assert [run["id"] for run in first["runs"]] == ids[:2]
    assert (first["older"], first["older_from"]) == (0, None)
    # Whole, as before, where no page is asked for.
    whole = client.get(f"/api/conversations/{cid}").json()
    assert len(whole["runs"]) == 12 and (whole["older"], whole["older_from"]) == (0, None)
    assert (
        client.get(f"/api/conversations/{cid}", params={"before": "nope", "turns": 5}).status_code
        == 404
    )


def test_an_old_turn_that_still_waits_comes_with_the_first_page(client, project_dir):
    cid, ids = chat_of(client, project_dir, 12)
    with client.app.state.session_factory() as session:
        # A copy kept for Take in, and an answer the Orchestrator gave for you not OK'd yet.
        session.add(
            Merge(run_id=ids[1], agent_id=lead_of(client, ids[1]), status="interrupted", files=[])
        )
        session.add(
            Question(
                run_id=ids[3],
                agent_id=lead_of(client, ids[3]),
                question="which?",
                options=["a", "b"],
                status="answered",
                answer="a",
                lead_why="your rules say so",
            )
        )
        # And a message not sent before a restart, still to Send.
        unsent = session.get_one(Run, ids[4])
        unsent.status, unsent.started_at = "interrupted", None
        session.commit()
    page = client.get(f"/api/conversations/{cid}", params={"turns": 5}).json()
    assert [run["id"] for run in page["runs"]] == [ids[1], ids[3], ids[4], *ids[7:]]
    assert [m["status"] for m in page["merges"]] == ["interrupted"]
    assert len(page["questions"]) == 1
    assert (page["older"], page["older_from"]) == (4, ids[7])


def test_a_page_holds_every_answer_of_a_message_it_shows_one_of(client, project_dir):
    """A message's picture on the canvas is all of its answers: the one to it and those its agents'
    reports woke (`Run.woken_by`), however far back they began."""
    cid, ids = chat_of(client, project_dir, 12)
    with client.app.state.session_factory() as session:
        for one, by in ((ids[4], ids[1]), (ids[9], ids[4])):
            woke = session.get_one(Run, one)
            woke.by_user, woke.woken, woke.woken_by = False, True, by
        session.commit()
    page = client.get(f"/api/conversations/{cid}", params={"turns": 5}).json()
    assert [run["id"] for run in page["runs"]] == [ids[1], ids[4], *ids[7:]]
    assert [run["woken_by"] for run in page["runs"][:3]] == [None, ids[1], None]
    # What is left out: neither of the two is.
    assert (page["older"], page["older_from"]) == (5, ids[7])
    earlier = client.get(
        f"/api/conversations/{cid}", params={"turns": 5, "before": page["older_from"]}
    ).json()
    assert {*ids[2:7]} <= {run["id"] for run in earlier["runs"]}
    # (ids[1] came with the first page: only ids[0] is left)
    assert (earlier["older"], earlier["older_from"]) == (1, ids[1])


def test_a_long_request_leaves_out_only_the_answers_before_it(client, project_dir):
    """A page that brings all of a long request begins the next page before it, not inside it."""
    cid, ids = chat_of(client, project_dir, 12)
    with client.app.state.session_factory() as session:
        for one, by in zip(ids[3:], ids[2:], strict=False):  # one request of 10 answers
            woke = session.get_one(Run, one)
            woke.by_user, woke.woken, woke.woken_by = False, True, by
        session.commit()
    page = client.get(f"/api/conversations/{cid}", params={"turns": 4}).json()
    assert [run["id"] for run in page["runs"]] == ids[2:]
    assert (page["older"], page["older_from"]) == (2, ids[2])
    first = client.get(
        f"/api/conversations/{cid}", params={"turns": 4, "before": page["older_from"]}
    ).json()
    assert [run["id"] for run in first["runs"]] == ids[:2]
    assert (first["older"], first["older_from"]) == (0, None)


def test_another_chat_read_by_its_newest_turn_alone_has_every_card_ready_for_you_draws(
    client, project_dir
):
    """Ready for you reads each other chat where something waits as `?turns=1` (the opening read
    25 such chats 40 turns each: megabytes a chat). Every card of an older turn comes with it as
    with the whole chat - each kind, its agents (who asks) and the calls it names (`why_asked`)."""
    cid, ids = chat_of(client, project_dir, 12)
    with client.app.state.session_factory() as session:
        sub = [
            Agent(run_id=ids[n], role_name="Coder", name="Coder", tools=[], depth=1)
            for n in range(1, 7)
        ]
        session.add_all(sub)
        session.flush()
        said = Message(conversation_id=cid, run_id=ids[2], agent_id=sub[1].id, role="assistant")
        session.add(said)
        session.flush()
        calls = [
            ToolCall(
                run_id=ids[n],
                agent_id=sub[n - 1].id,
                message_id=said.id,
                seq=n,
                provider_call_id=f"c{n}",
                name=name,
                arguments="{}",
                status="pending",
                why_asked="a secret file" if name == "run_command" else None,
                started_at=now() if name == "read_file" else None,
            )
            for n, name in ((2, "run_command"), (3, "web_search"), (6, "read_file"))
        ]
        session.add_all(calls)
        session.flush()
        session.add_all(
            [
                Question(run_id=ids[1], agent_id=sub[0].id, question="which?", options=["a", "b"]),
                Command(
                    run_id=ids[2],
                    agent_id=sub[1].id,
                    tool_call_id=calls[0].id,
                    command="python check.py",
                    location="host",
                    timeout_seconds=60,
                ),
                WebRequest(
                    run_id=ids[3],
                    agent_id=sub[2].id,
                    tool_call_id=calls[1].id,
                    kind="search",
                    target="made-up words",
                ),
                FileChange(
                    run_id=ids[4],
                    agent_id=sub[3].id,
                    tool_call_id=None,
                    path="a.py",
                    kind="modify",
                    before_content="a\n",
                    after_content="b\n",
                    after_sha="1" * 64,
                ),
                Merge(
                    run_id=ids[5],
                    agent_id=sub[4].id,
                    status="interrupted",
                    kept_in=str(project_dir),
                    files=[{"path": "b.py", "kind": "changed", "state": "ready"}],
                ),
                Agent(
                    run_id=ids[6],
                    role_name="Tester",
                    tools=[],
                    depth=1,
                    parent_agent_id=sub[5].id,
                    status="proposed",
                ),
            ]
        )
        last = session.get_one(Run, ids[-1])
        last.plan = {"text": "1. go", "status": "proposed", "model_id": None, "strongest": False}
        session.commit()
    light = client.get(f"/api/conversations/{cid}", params={"turns": 1}).json()
    whole = client.get(f"/api/conversations/{cid}").json()
    assert [run["id"] for run in light["runs"]] == [*ids[1:7], ids[-1]]
    assert light["runs"][-1]["plan"]["status"] == "proposed"
    for kind in ("questions", "commands", "web_requests", "file_changes", "merges", "agents"):
        assert light[kind] == [one for one in whole[kind] if one["run_id"] in ids[1:7] + ids[-1:]]
    assert {(one["run_id"], one["status"]) for one in light["agents"]} >= {(ids[6], "proposed")}
    assert {call["id"] for call in light["tool_calls"]} == {call.id for call in calls}
    assert len(light["messages"]) < len(whole["messages"])


def test_an_old_record_of_the_words_check_waits_for_nothing(client, project_dir):
    """A record of the check of the user's words (gone in 0.2.0), never OK'd, has no row left to OK
    it: its old turn does not come with the first page as one that waits. Nor does a refusal of the
    judge's (0.2.1: "Not done this turn" is gone - its row and the answer say it)."""
    cid, ids = chat_of(client, project_dir, 12)
    with client.app.state.session_factory() as session:
        for at, judged in (
            (1, {"kind": "words", "verdict": "run", "quote": "Delete build/.", "source": "rules"}),
            (2, {"kind": "", "verdict": "refuse", "quote": "Never push.", "source": "message"}),
            (
                3,
                {"kind": "risk", "verdict": "refuse", "why": "It sends .env away.", "looked": True},
            ),
        ):
            row = Command(run_id=ids[at], agent_id=lead_of(client, ids[at]), command="git push")
            session.add(row)
            row.location, row.status, row.judged = "host", "refused", judged
            row.timeout_seconds = 60
        session.commit()
    page = client.get(f"/api/conversations/{cid}", params={"turns": 5}).json()
    assert [run["id"] for run in page["runs"]] == ids[7:]


def test_an_old_command_that_ran_on_an_allow_on_not_done_still_reads_as_it_was(client, project_dir):
    """Not done's Allow went in 0.2.1; a command that ran on it before keeps its record, served
    whole ("allowed", by you, done), and waits for nothing."""
    cid, ids = chat_of(client, project_dir, 3)
    judged = {"kind": "risk", "verdict": "allowed", "by": "you", "why": "", "done": True}
    with client.app.state.session_factory() as session:
        row = Command(run_id=ids[0], agent_id=lead_of(client, ids[0]), command="curl x.io")
        session.add(row)
        row.location, row.status, row.judged, row.timeout_seconds = "host", "exited", judged, 60
        session.commit()
    page = client.get(f"/api/conversations/{cid}").json()
    (old,) = [one for one in page["commands"] if one["command"] == "curl x.io"]
    assert (old["judged"]["verdict"], old["judged"]["by"]) == ("allowed", "you")
