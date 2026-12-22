"""Which answers of a Full access chat go at Full access (3 of the Full access fix round, the
owner): only an answer the user started - their own message on the page (`Run.by_user`: a
message, Send again), an approved plan's work, which carries what they typed (`Message.typed`).
Never one KOLONİ starts or goes on with by itself: a woken answer (an agent's report), a click's
(Change, redo on Decided for you), a To-do task's or an unattended one's - nor the user's own once
the Orchestrator went on without them (its question let go unanswered, Settings' "When you're
away": `Question.status` "went_on"). Those go at Full auto, judged. An agent that outlives its
answer is the caller's (`RiskJudgeMixin._full_access`: the answer over)."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Message, Question, Run


def users_own(session: Session, run: Run) -> bool:
    """Whether `run` is an answer the user started and is still there for (above)."""
    if run.unattended or run.task_id or run.woken:
        return False
    typed = session.scalar(
        select(Message.id).where(
            Message.run_id == run.id, Message.role == "user", Message.typed.is_not(None)
        )
    )
    if not (run.by_user or typed is not None):
        return False
    went_on = session.scalar(
        select(Question.id).where(Question.run_id == run.id, Question.status == "went_on")
    )
    return went_on is None
