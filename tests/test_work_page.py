"""The Work page's reading of a project (`app.api.work`): who is at work, what finished and where
its work is, and how much went into the project since a moment."""

from datetime import timedelta

from app.db.models import Agent, FileChange, Merge, Message, Run, ToolCall, now
from app.db.turn_models import CiWatch
from tests.test_decisions import chat
from tests.test_team import SECRET


def file(path, state="ready", **over):
    return {"path": path, "kind": "new", "state": state, "diff": "+x", "additions": 3} | over


class Turn:
    """An answer of a chat on record, with agents added to it."""

    def __init__(self, session, cid):
        self.session = session
        run = Run(conversation_id=cid, status="completed")
        session.add(run)
        session.flush()
        self.run = run.id
        self.lead = self.agent("Lead", depth=0).id

    def agent(self, name, days=0.0, **over):
        ended = now() - timedelta(days=days)
        status = over.pop("status", "completed")
        one = Agent(
            **{"run_id": self.run, "role_name": name, "name": name, "tools": [], "depth": 1}
            | {"status": status, "started_at": ended, "created_at": ended}
            | {"ended_at": ended if status == "completed" else None}
            | over
        )
        self.session.add(one)
        self.session.flush()
        return one

    def merge(self, agent, status, **over):
        one = Merge(
            **{"run_id": self.run, "agent_id": agent.id, "status": status, "files": []} | over
        )
        self.session.add(one)
        self.session.flush()
        return one.id


KEPT = {"kept_in": "x", "taken": {"waits": True}}  # (a branch's work waiting on its card)


def wrote(agent, path, **over):
    """A file an agent wrote in the project itself, on record."""
    return FileChange(
        **{"run_id": agent.run_id, "agent_id": agent.id, "path": path, "kind": "new"}
        | {"after_content": "", "after_sha": "s", "status": "applied"}
        | over
    )


def work(client, pid, **asked):
    got = client.get(f"/api/projects/{pid}/work", params=asked)
    assert got.status_code == 200, got.text
    return got.json()


def test_a_row_says_what_the_job_was(client, tmp_path):
    """K29: the name an agent's opener gave its job, not its brief's first line; an Orchestrator's
    own row, what you asked. An answer KOLONİ began has no message: its chat says it."""
    pid, cid = chat(client, tmp_path / "shop")
    with client.app.state.session_factory() as session:
        turn = Turn(session, cid)
        brief = "Project folder: /shop\nAdd titleCase"
        turn.agent("Coder", task=brief, job="Add titleCase with a test")
        turn.agent("Tester", task=brief)
        session.add(wrote(session.get_one(Agent, turn.lead), "a.py"))
        asked = [f"\nAdd titleCase, the key is {SECRET}\nand a test", "also the docs"]
        for n, said in enumerate(asked):
            at = now() + timedelta(seconds=n)
            session.add(
                Message(
                    conversation_id=cid, run_id=turn.run, role="user", content=said, created_at=at
                )
            )
        by_itself = Turn(session, cid)
        session.add(wrote(session.get_one(Agent, by_itself.lead), "b.py"))
        busy = Turn(session, cid)
        session.get_one(Agent, busy.lead).status = "running"
        session.add(
            Message(conversation_id=cid, run_id=busy.run, role="user", content="Tidy the docs")
        )
        session.commit()
        lead, alone = turn.lead, by_itself.lead
    told = work(client, pid)
    done = {one["agent_id"]: one["task"] for one in told["finished"]}
    assert done[lead].startswith("Add titleCase, the key is ") and SECRET not in done[lead]
    assert done[alone] is None
    named = {one["name"]: one["task"] for one in told["finished"] if one["depth"]}
    assert named == {"Coder": "Add titleCase with a test", "Tester": "Project folder: /shop"}
    assert [one["task"] for one in told["at_work"]] == ["Tidy the docs"]


def test_each_finished_piece_says_where_its_work_is(client, tmp_path):
    pid, cid = chat(client, tmp_path / "shop")
    branch = {"name": "koloni/coder", "into": "main", "conflicts": [], "dirty": [], "note": None}
    with client.app.state.session_factory() as session:
        turn = Turn(session, cid)
        old = turn.agent("Old", days=30, task="\nAddress book\nfor the checkout")
        waits = turn.merge(old, "interrupted", **KEPT, branch=branch, files=[file("a.py")])
        landed = turn.agent("Coder", days=1, report=f"Done. The key is {SECRET}")
        turn.merge(
            landed,
            "applied",
            files=[file("in.py", "applied", deletions=1), file("out.py", "left_out")],
            commit={"state": "committed", "message": "Cart", "sha": "3f2a91c"},
            taken={"by": "orchestrator"},
            decided_at=now(),
        )
        sent = turn.agent("Sender", days=2)
        turn.merge(
            sent,
            "applied",
            files=[file("p.py", "applied")],
            commit={"state": "pull_request", "message": "PR", "url": "https://x/1"},
            decided_at=now(),
        )
        thrown = turn.agent("Coder 3", days=3)
        turn.merge(thrown, "discarded", files=[file("d.py")], decided_at=now())
        went_on = turn.agent("Went on", days=3)
        turn.merge(went_on, "discarded", taken={"waits": True}, branch=branch)
        turn.agent("Reviewer", days=4, status="failed", report="x" * 5000)
        direct = turn.agent("Direct", days=5)
        for path, origin in (("w.py", "koloni"), ("yours.py", "beside")):
            session.add(wrote(direct, path, origin=origin))
        # What the Orchestrator wrote in the project itself is a piece too; a line of an answer
        # alone, an attachment saved and a file written elsewhere are none.
        alone = Turn(session, cid)
        lead = session.get(Agent, alone.lead)
        lead.name, lead.ended_at = f"Lead {SECRET}", now() - timedelta(days=5, hours=1)
        for path, over in (
            ("own.py", {}),
            ("mine.txt", {"after_from": "x"}),
            ("C:/elsewhere.txt", {}),
            ("/elsewhere.txt", {}),
        ):
            session.add(wrote(lead, path, **over))
        session.add(
            Message(conversation_id=cid, run_id=alone.run, agent_id=lead.id, role="assistant")
        )
        session.add(
            Message(
                **{"conversation_id": cid, "run_id": alone.run, "agent_id": lead.id}
                | {"role": "assistant", "content": "Renamed it."}
            )
        )
        # ...and so is what an older version kept in a copy of its own, once taken in.
        copied = Turn(session, cid)
        lead = session.get(Agent, copied.lead)
        lead.name, lead.ended_at = "Lead of a copy", now() - timedelta(days=6, hours=1)
        turn.merge(
            lead, "applied", files=[file("c.py", "applied")], decided_at=now() - timedelta(days=7)
        )
        # A kept copy with no file has no card: it does not wait.
        empty = turn.agent("Empty copy", days=6)
        turn.merge(empty, "interrupted", kept_in=str(tmp_path / "copy"))
        turn.agent("Too old", days=8)
        session.commit()
    told = work(client, pid)
    by = {one["name"]: one for one in told["finished"]}
    own = next(name for name, one in by.items() if one["depth"] == 0)
    assert SECRET not in own
    assert [(one["name"], one["where"]) for one in told["finished"]] == [
        ("Old", "branch"),  # (what waits for the user first, however old)
        ("Coder", "project"),
        ("Sender", "pull_request"),
        ("Coder 3", "discarded"),
        ("Reviewer", None),
        ("Direct", "project"),
        (own, "project"),
        ("Empty copy", None),
        ("Lead of a copy", "project"),
    ]
    assert [one["path"] for one in by[own]["files"]] == ["own.py"]
    assert (by["Old"]["task"], by["Old"]["merge_id"]) == ("Address book", waits)
    assert by["Coder"]["files"] == [{"path": "in.py", "additions": 3, "deletions": 1}]
    assert by["Coder"]["commit"]["sha"] == "3f2a91c"
    assert [name for name, one in by.items() if one["by_orchestrator"]] == ["Coder"]

    def report(name):
        got = client.get(f"/api/projects/{pid}/work/{by[name]['agent_id']}/report")
        return got.json()["report"], got.json()["cut"]

    said, cut = report("Coder")
    assert SECRET not in said and said.startswith("Done.") and not cut
    assert report("Reviewer") == ("x" * 2000, True)
    assert report("Direct") == (None, False)
    assert report(own) == ("Renamed it.", False)
    assert client.get(f"/api/projects/{pid}/work/none/report").status_code == 404
    assert by["Direct"]["files"] == [{"path": "w.py", "additions": None, "deletions": None}]
    assert (told["more"], told["waiting_more"], told["landed"]) == (False, 0, None)
    # What went in since a moment: the merge - not the pull request nor the discarded one -, and
    # what an agent wrote in the project itself.
    since = (now() - timedelta(hours=1)).isoformat()
    assert work(client, pid, since=since)["landed"] == 1
    since = (now() - timedelta(days=6)).isoformat()
    assert work(client, pid, since=since)["landed"] == 3
    assert work(client, pid, since=(now() + timedelta(hours=1)).isoformat())["landed"] == 0


def test_more_that_wait_than_the_page_lists_are_counted(client, tmp_path, monkeypatch):
    monkeypatch.setattr("app.api.work.MOST", 2)
    pid, cid = chat(client, tmp_path / "shop")
    with client.app.state.session_factory() as session:
        turn = Turn(session, cid)
        for name in ("One", "Two", "Three", "Four", "Five"):
            turn.merge(turn.agent(name), "interrupted", **KEPT, files=[file("a.py")])
        session.commit()
    told = work(client, pid)
    assert (len(told["finished"]), told["waiting_more"], told["more"]) == (2, 3, False)


def test_who_is_at_work_and_what_github_checks_are_watched(client, tmp_path):
    pid, cid = chat(client, tmp_path / "shop")
    other, talk = chat(client, tmp_path / "other")
    with client.app.state.session_factory() as session:
        turn = Turn(session, cid)
        said = Message(conversation_id=cid, run_id=turn.run, agent_id=turn.lead, role="assistant")
        session.add(said)
        session.flush()
        call = ToolCall(
            run_id=turn.run,
            agent_id=turn.lead,
            message_id=said.id,
            seq=0,
            provider_call_id="1",
            name="spawn_agent",
            arguments="{}",
        )
        session.add(call)
        session.flush()
        session.get(Agent, turn.lead).status = "waiting"
        turn.agent("Coder", status="running", tool_call_id=call.id, task="Payment form")
        turn.agent("Look", status="queued")
        alone = Turn(session, cid)
        session.get(Agent, alone.lead).status = "running"
        Turn(session, talk).agent("Elsewhere", status="running")
        session.add_all(
            CiWatch(
                **{"conversation_id": cid, "run_id": turn.run, "agent_id": turn.lead}
                | {"project_id": pid, "repo": "o/r", "pull_request": number, "branch": "b"}
                | {"commit": "c", "status": status, "done": 31, "total": 49}
            )
            for number, status in ((12, "watching"), (11, "green"))
        )
        session.commit()
    told = work(client, pid)
    # (The Orchestrator that waits for its agents is not a row of its own; one at work alone is.)
    assert {one["name"]: (one["task"], one["stoppable"]) for one in told["at_work"]} == {
        "Coder": ("Payment form", True),
        "Look": (None, False),
        "Lead": (None, True),
    }
    assert [(one["what"], one["done"], one["total"]) for one in told["watches"]] == [
        ("#12", 31, 49)
    ]
    assert told["finished"] == []
    assert [one["name"] for one in work(client, other)["at_work"]] == ["Elsewhere"]
    assert client.get("/api/projects/none/work").status_code == 404
