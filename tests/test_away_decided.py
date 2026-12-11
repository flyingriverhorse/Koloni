"""A night's own count and report ("While you were away …: 3 decided for you", `away.decided`) and
Decided for you (`decisions.of`) say the same of a night: the cards the Orchestrator answered, the
commands the user's words let run, and - since 0.1.14 - the commands that ran with no judge asked,
every judge out of room (`verdict` "unasked"), one row a turn in the decision log's own words."""

from sqlalchemy import select

from app.db.models import Agent, AwayRun, Command, Question
from app.judge import no_room
from app.nights import away, decisions
from tests.test_away_night import at, turn
from tests.test_decisions import chat


def command(session, run, agent, line, judged, minute, status="exited"):
    session.add(
        Command(
            run_id=run.id,
            agent_id=agent.id,
            command=line,
            location="host",
            status=status,
            timeout_seconds=60,
            judged=judged,
            created_at=at(minute),
        )
    )


def unasked(names):
    return {"kind": "risk", "verdict": "unasked", "why": "no room", "names": names}


def test_a_nights_count_and_report_hold_its_unasked_commands_as_decided_for_you(client, tmp_path):
    pid, cid = chat(client, tmp_path / "a")
    with client.app.state.session_factory() as session:
        card = AwayRun(
            project_id=pid,
            conversation_id=cid,
            run_id="r",
            status="ended",
            started_at=at(0),
            ended_at=at(240),
        )
        session.add(card)
        run = turn(session, cid, 10, 60)
        lead = Agent(run_id=run.id, role_name="Lead", name="Lead", tools=[], status="completed")
        session.add(lead)
        session.flush()
        session.add(
            Question(
                run_id=run.id,
                agent_id=lead.id,
                question="Which database?",
                options=["SQLite", "Postgres"],
                status="answered",
                answer="SQLite",
                created_at=at(20),
                answered_at=at(20),
                lead_why="the tests make one",
            )
        )
        words = {"kind": "words", "verdict": "run", "source": "message", "quote": "clean build"}
        command(session, run, lead, "rm -rf build", words, 25)
        command(session, run, lead, "python gen.py", unasked(["Claude Code"]), 30)
        command(session, run, lead, "node gen.js", unasked(["Claude Code", "Codex"]), 35)
        # (one refused for another reason - an agent's program, nobody to ask - is in neither)
        command(session, run, lead, "python x.py", unasked(["Codex"]), 40, status="refused")
        # (after the night ended - its turn began in it: Decided for you's night has it not, nor this)
        command(session, run, lead, "node late.js", unasked(["Codex"]), 300)
        session.commit()

        card = session.scalars(select(AwayRun)).one()
        said = away.decided(session, card)
        log = decisions.of(session, pid, card.started_at, card.ended_at, undo=False, every=True)
        line = away.line(session, card)
    shown = no_room.unasked_said([at(30), at(35)], ["Claude Code", "Codex"], 2)
    assert said == ['"Which database?": SQLite', 'ran "rm -rf build" (your words)', shown], said
    assert "3 decided for you" in line, line
    assert sorted(row.kind for row in log.rows) == ["answer", "command", "unasked"], log.rows
    assert [row.what for row in log.rows if row.kind == "unasked"] == [shown]
    assert len(said) == len(log.rows)
