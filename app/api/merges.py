"""Routes for an agent's changes waiting to be taken into the project (a Take in card): the
user's approve and reject. Taking changes in is the user's to decide, on the app's own page: a
request that does not say where it is from is not taken for the user. (0.2.0: no side choice, no
Take in of some files, no resolve, no commit step - a card is Take in all or Discard.)"""

import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app import git
from app.agent import as_shown, not_as_seen
from app.api.deps import get_session, require_own_origin
from app.db.models import Compare, Merge, Run
from app.shapes.schemas import MergeChoices, MergeOut
from app.shapes.schemas_git import DiscardAllIn, DiscardedAllOut
from app.shapes.serialize import merge_out

# Taking an agent's changes into the project is the user's to decide, on the app's own
# page: a request that does not say where it is from is not taken for the user.
router = APIRouter(
    prefix="/api/merges", tags=["merges"], dependencies=[Depends(require_own_origin)]
)

log = logging.getLogger(__name__)

DECISION_TIMEOUT = 5.0
NOT_AS_SEEN = "{files} changed since you looked: nothing was taken in. Check the card again"
PARTLY_AS_SEEN = (
    "{taken} taken in; {files} changed since you looked and {was} not. Check the card again"
)


def _to_decide(session: Session, merge_id: str, decision: str) -> Merge:
    """The card a decision is about; 404 where there is none, 409 where it is a comparison's."""
    merge = session.get(Merge, merge_id)
    if merge is None:
        raise HTTPException(404, "merge not found")
    compare_id = session.get_one(Run, merge.run_id).compare_id
    compare = session.get_one(Compare, compare_id) if compare_id else None
    if (
        compare is not None
        and compare.chosen_run_id != merge.run_id
        and (compare.status == "open" or decision != "reject")
    ):
        # A side of a comparison is taken in, or thrown away, by the user's choice of one:
        # afterwards the chosen side's card is decided here (what clashed), and any other
        # only thrown away - where that broke off at the choice, its copy is not stuck.
        raise HTTPException(409, "these changes are one side of a comparison: choose there")
    return merge


async def _decide_kept(
    merge: Merge, decision: str, request: Request, session: Session, said: dict | None = None
) -> None:
    """Carry out a decision on a kept card: no agent task waits, so it is carried out here; 409
    where nothing of it can be decided so."""
    try:
        done = await request.app.state.runner.decide_kept(
            merge.id, decision, {**(said or {}), "click": True}
        )
    except git.Refused as exc:  # (a waiting branch not merged, or a card that changed: why)
        raise HTTPException(409, str(exc)) from None
    if not done:
        raise HTTPException(409, "nothing of these changes can be decided like this")
    session.refresh(merge)


async def _decide(
    merge_id: str,
    decision: str,
    request: Request,
    session: Session,
    body: MergeChoices | None = None,
    unseen: bool = False,
) -> dict:
    """Pass the user's decision on a Take in card on - a kept card's, carried out here. 409 for a
    file that is not as the card showed it (nothing is taken in and it is shown again), and where
    the card is no longer waiting for a decision. Where the card was a comparison's side, 409:
    choose there. A card from before 0.2.0 that is still "pending" is no longer waited for: 409.
    `unseen`: Discard all's (`_waiting_decided`)."""
    merge = _to_decide(session, merge_id, decision)
    card = {one["path"]: one for one in merge.files}
    # What the card the user said yes to showed; of a Take in that shows no files, what
    # the card was last shown with.
    seen = body.shown if body and body.shown is not None else as_shown(card)
    before, taken_before = as_shown(card, how=True), _taken(merge.files)

    def as_seen(after: bool = False) -> None:
        # (A file not as it was seen: nothing of the card is taken, and it is shown again.)
        if decision != "approve" or merge.status != "interrupted":
            return
        moved = (
            not_as_seen(merge.files, before, how=True) if after else not_as_seen(merge.files, seen)
        )
        if not moved:
            return
        files, taken = ", ".join(moved[:20]), sorted(_taken(merge.files) - taken_before)
        raise HTTPException(
            409,
            PARTLY_AS_SEEN.format(
                taken=", ".join(taken[:20]),
                files=files,
                was="was" if len(moved) == 1 else "were",
            )
            if taken
            else NOT_AS_SEEN.format(files=files),
        )

    if merge.status != "interrupted":
        raise HTTPException(409, "these changes are no longer waiting for a decision")
    as_seen()
    said = {"keep_branch": body.keep_branch, "way": body.way} if body else {"unseen": unseen}
    await _decide_kept(merge, decision, request, session, said)
    as_seen(after=True)
    return merge_out(merge)


def _taken(files: list[dict]) -> set[str]:
    """The paths of the card's files that were taken in."""
    return {one["path"] for one in files if one["state"] == "applied"}


@router.post("/{merge_id}/approve", response_model=MergeOut)
async def approve(
    merge_id: str,
    request: Request,
    body: MergeChoices | None = None,
    session: Session = Depends(get_session),
):
    """Take the card's changes in: each file still as the card showed it (Take in)."""
    return await _decide(merge_id, "approve", request, session, body)


@router.post("/{merge_id}/undo", response_model=MergeOut)
async def undo(merge_id: str, request: Request, session: Session = Depends(get_session)):
    """Take work put in with no commit back out: every file as it was before, only where each is
    still as it was put in; else 409, naming the one that is not."""
    if (merge := session.get(Merge, merge_id)) is None:
        raise HTTPException(404, "merge not found")
    try:
        await request.app.state.runner.undo_put_in(merge_id)
    except git.Refused as exc:
        raise HTTPException(409, str(exc)) from None
    session.refresh(merge)
    return merge_out(merge)


@router.post("/{merge_id}/look", status_code=204)
async def look(merge_id: str, request: Request, session: Session = Depends(get_session)):
    """Look again at what is in a waiting card's way; the card, changed, comes as its event."""
    if session.get(Merge, merge_id) is None:
        raise HTTPException(404, "merge not found")
    await request.app.state.runner.look_again(merge_id)


@router.post("/{merge_id}/reject", response_model=MergeOut)
async def reject(merge_id: str, request: Request, session: Session = Depends(get_session)):
    """Throw the card's changes away."""
    return await _decide(merge_id, "reject", request, session)


@router.post("/discard-all", response_model=DiscardedAllOut)
async def discard_all(
    body: DiscardAllIn, request: Request, session: Session = Depends(get_session)
):
    """Discard the kept copies the user was asked about (Settings › Your data), one after another,
    each as its own Discard does. One that is at work, whose chat is, that holds what its card does
    not show (each time: the user has not seen the card), or is refused, stays with why; the others
    go on. One that is no kept copy any more is passed over."""
    discarded, left = 0, []
    for merge_id in dict.fromkeys(body.merge_ids):
        session.rollback()  # (each is read as it is now)
        merge = session.get(Merge, merge_id)
        if merge is None or merge.status != "interrupted" or not merge.kept_in:
            continue
        try:
            if (why := request.app.state.runner.not_now(merge_id)) is None:
                await _decide(merge_id, "reject", request, session, unseen=True)
                discarded += 1
        except HTTPException as exc:
            why = str(exc.detail)  # pyrefly: ignore[unnecessary-type-conversion]
        except Exception:
            log.exception("kept copy %s was not discarded", merge_id)
            why = "it could not be discarded: KOLONİ's log says why"
        if why is not None:
            left.append({"merge_id": merge_id, "why": why})
    return {"discarded": discarded, "left": left}
