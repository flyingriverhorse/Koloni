"""One message to two models side by side - the comparisons of old chats, read and decided: none
is started any more (a message's Candidates are the way to try a task several ways). Each side
is a turn of the conversation on a model of the user's choosing, at work in a
working copy of its own (`app.copies`): nothing of either reaches the project. When a side
is over, what it changed is kept as a kept copy is (`AgentRunner._set_aside`); the user's
choice takes the chosen one in - by the rules that take any kept copy in - and throws the
other away. The sides run one after the other, as two messages of the conversation do.
"""

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import git
from app.agent import (
    TERMINAL,
    AgentRunner,
    unchosen,
)
from app.api.deps import get_session, require_own_origin
from app.api.runs import stop
from app.api.usage import usage
from app.db.models import (
    Agent,
    Compare,
    FileChange,
    Merge,
    Run,
)
from app.shapes.schemas import CompareChoice, CompareOut
from app.workspace import in_trees

router = APIRouter(prefix="/api", tags=["compares"])


def _compare(session: Session, compare_id: str) -> Compare:
    """The comparison row, or 404."""
    compare = session.get(Compare, compare_id)
    if compare is None:
        raise HTTPException(404, "comparison not found")
    return compare


def cost_of(rows: list[dict]) -> list[dict] | None:
    """What a side cost, from what Usage says of each model it ran on, as the turn's summary
    adds it up: a sum for each currency (one is never added to another), "at least" where a
    part of it is not known (or a model of it has no price). None where nothing is priced."""
    costs = [row["cost"] for row in rows if row["cost"]]
    if not costs:
        return None
    unpriced = len(costs) < len(rows)
    sums = []
    for currency in dict.fromkeys(cost["currency"] for cost in costs):
        mine = [cost for cost in costs if cost["currency"] == currency]
        short = unpriced or any(cost.get("at_least") or cost.get("cache_unpriced") for cost in mine)
        sums.append(
            {
                "amount": round(sum(cost["amount"] for cost in mine), 6),
                "currency": currency,
                **({"at_least": True} if short else {}),
            }
        )
    return sums


def _kept(session: Session, run_id: str) -> Merge | None:
    """A side's kept copy while it waits for the user's choice."""
    return session.scalar(
        select(Merge).where(
            Merge.run_id == run_id, Merge.status == "interrupted", Merge.kept_in.is_not(None)
        )
    )


def _side(session: Session, side: dict) -> dict:
    """One side of a comparison: its turn's status, answer, changed files, tokens, cost and time."""
    run = session.get_one(Run, side["run_id"])
    lead = session.scalar(select(Agent.id).where(Agent.run_id == run.id, Agent.depth == 0).limit(1))
    answer = AgentRunner.last_answer(session, run.id, lead) if lead else None
    merge = session.scalar(
        select(Merge).where(Merge.run_id == run.id).order_by(Merge.created_at.desc()).limit(1)
    )
    # (Without a card: what is in its copy still - not what a stopped side's copy held.)
    recorded = session.scalars(
        select(FileChange.path).where(FileChange.run_id == run.id, FileChange.status == "in_copy")
    )
    changed = (
        [one["path"] for one in merge.files]
        if merge
        else sorted({path for path in recorded if not in_trees(path)})
    )
    spent = usage(run_id=run.id, session=session)
    total = spent["by_conversation"][0] if spent["by_conversation"] else {}
    return {
        "run_id": run.id,
        "provider_id": side["provider_id"],
        "model_id": run.model_id or side["model_id"],
        "status": run.status,
        "answer": answer.content if answer else "",
        "error": run.error,
        "changed_files": changed,
        "kept": _kept(session, run.id) is not None,
        "input_tokens": total.get("input_tokens"),
        "output_tokens": total.get("output_tokens"),
        "cost": cost_of(spent["by_model"]),
        "seconds": (run.ended_at - run.started_at).total_seconds()
        if run.ended_at and run.started_at
        else None,
    }


def compare_out(session: Session, compare: Compare) -> dict:
    """A comparison as the page shows it; an open one is "ready" once both sides are over,
    else "running"."""
    sides = [_side(session, side) for side in compare.sides]
    status = compare.status
    if status == "open":
        status = "ready" if all(side["status"] in TERMINAL for side in sides) else "running"
    return {
        "id": compare.id,
        "conversation_id": compare.conversation_id,
        "status": status,
        "chosen_run_id": compare.chosen_run_id,
        "sides": sides,
    }


@router.get("/compares/{compare_id}", response_model=CompareOut)
def get_compare(compare_id: str, session: Session = Depends(get_session)):
    """A comparison, with each side."""
    return compare_out(session, _compare(session, compare_id))


def _decided(session: Session, compare_id: str, ended: bool = True) -> Compare:
    """A comparison to decide on now: nothing decided yet - and, `ended`, both sides over."""
    compare = _compare(session, compare_id)
    if compare.status != "open":
        raise HTTPException(409, f"this comparison is {compare.status} already")
    runs = session.scalars(select(Run.status).where(Run.compare_id == compare.id))
    if ended and any(status not in TERMINAL for status in runs):
        raise HTTPException(409, "both sides have to end first")
    return compare


@router.post(
    "/compares/{compare_id}/choose",
    response_model=CompareOut,
    dependencies=[Depends(require_own_origin)],
)
async def choose(
    compare_id: str,
    body: CompareChoice,
    request: Request,
    session: Session = Depends(get_session),
):
    """Take the chosen side's changes into the project and throw the other's copy away.
    Where a file of the chosen side clashes with the project as it is now, nothing is chosen
    for the user: that side's kept card stays - the file is copied by hand from it, or Discarded."""
    compare = _decided(session, compare_id)
    if body.run_id not in [side["run_id"] for side in compare.sides]:
        raise HTTPException(422, "that answer is not a side of this comparison")
    # On record before anything is awaited: a second click is refused, not carried out.
    compare.status, compare.chosen_run_id = "chosen", body.run_id
    session.commit()
    runner, why = request.app.state.runner, None
    for side in compare.sides:
        merge = _kept(session, side["run_id"])
        if merge is None:
            continue  # it changed nothing
        if side["run_id"] != body.run_id:
            why = await _refused(runner, merge.id) or why
        elif not unchosen(merge.files, {}):
            why = await _refused(runner, merge.id, "approve") or why
    session.expire_all()
    if why:  # (a side's branch moved since its card: kept, shown again - `_discard_waiting`)
        raise HTTPException(409, why)
    return compare_out(session, compare)


@router.post(
    "/compares/{compare_id}/discard",
    response_model=CompareOut,
    dependencies=[Depends(require_own_origin)],
)
async def discard(compare_id: str, request: Request, session: Session = Depends(get_session)):
    """Throw both sides' copies away: nothing of either reaches the project. A side still at
    work, or queued, is stopped: a stopped side keeps nothing, and one that ends meanwhile
    sets nothing aside once this is on record (`AgentRunner.execute`)."""
    compare = _decided(session, compare_id, ended=False)
    compare.status = "discarded"
    session.commit()
    # The queued second first: the first's end would start it.
    for side in reversed(compare.sides):
        run = session.get_one(Run, side["run_id"])
        if run.status not in TERMINAL:
            stop(session, request, run)
    why = None
    for side in compare.sides:
        merge = _kept(session, side["run_id"])
        if merge is not None:
            why = await _refused(request.app.state.runner, merge.id) or why
    session.expire_all()
    if why:
        raise HTTPException(409, why)
    return compare_out(session, compare)


async def _refused(runner, merge_id: str, decision: str = "reject") -> str | None:
    """A side's kept card discarded, or taken in ("approve"); why not, where KOLONİ shows it again
    instead (a waiting branch that moved since its card, or whose worktree holds more, a card that
    changed: `git.Refused`)."""
    try:
        await runner.decide_kept(merge_id, decision)
    except git.Refused as exc:
        return str(exc)
    return None
