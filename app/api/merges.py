"""Routes for an agent's changes waiting to be taken into the project (a Take in card): the
user's approve, reject, resolve, continue and commit. Taking changes in is the user's to decide,
on the app's own page: a request that does not say where it is from is not taken for the user."""

import asyncio

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app import git
from app.agent import as_shown, not_as_seen, unchosen, writes_nothing
from app.agent.words import OPEN, SOME_NOT_HERE
from app.api.deps import get_session, require_own_origin
from app.checked import proof_before
from app.db.models import Compare, Merge, Run
from app.shapes.schemas import MergeChoices, MergeCommitIn, MergeOut
from app.shapes.serialize import merge_out, message_out

# Taking an agent's changes into the project is the user's to decide, on the app's own
# page: a request that does not say where it is from is not taken for the user. And so
# is whose side is taken where two clash, and the commit (it writes into the user's
# repository).
router = APIRouter(
    prefix="/api/merges", tags=["merges"], dependencies=[Depends(require_own_origin)]
)

DECISION_TIMEOUT = 5.0
NOT_AS_SEEN = "{files} changed since you looked: nothing was taken in. Check the card again"
PARTLY_AS_SEEN = (
    "{taken} taken in; {files} changed since you looked and {was} not. Check the card again"
)
OLD_CARD = "Reload the page: this card is from before an update"


def _some(merge: Merge, decision: str, only: list[str], card: dict[str, dict]) -> list[str]:
    """A Take in of some of a card's files - the open ones of it alone, never none, not of
    a branch (merged whole): 409 says why. The card's other open files, which stay on it."""
    open_ = [path for path, one in card.items() if one["state"] in OPEN]
    if decision != "approve" or merge.branch:
        raise HTTPException(409, SOME_NOT_HERE)
    if not only:
        raise HTTPException(409, "choose at least one file to take in")
    if other := sorted(set(only) - set(open_)):
        raise HTTPException(409, f"not on this card to take: {', '.join(other[:20])}")
    return [path for path in open_ if path not in only]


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
    merge: Merge,
    decision: str,
    choices: dict[str, str],
    request: Request,
    session: Session,
    only: list[str] | None = None,
    said: dict | None = None,
) -> None:
    # A copy kept over a restart: no agent task waits, the decision is carried out here.
    """Carry out a decision on a copy kept over a restart: no agent task waits, so it is
    carried out here; 409 where nothing of it can be decided so."""
    try:
        done = await request.app.state.runner.decide_kept(
            merge.id, decision, choices, only, {**(said or {}), "click": True}
        )
    except git.Refused as exc:  # (some files of a branch's copy; a waiting branch not merged)
        raise HTTPException(409, str(exc)) from None
    if not done:
        raise HTTPException(409, "nothing of these changes can be decided like this")
    session.refresh(merge)


async def _acted(session: Session, merge: Merge, decided) -> None:
    # The agent task acts on the decision; answer once it has. (It may still be pending:
    # a file that changed since the card was shown is shown again, and nothing is taken.)
    """Wait until the agent task has acted on the decision (`decided_at` moves) or 5 s pass."""
    deadline = asyncio.get_running_loop().time() + DECISION_TIMEOUT
    while True:
        await asyncio.sleep(0.01)
        session.refresh(merge)
        if merge.decided_at != decided or asyncio.get_running_loop().time() > deadline:
            return


async def _decide(
    merge_id: str,
    decision: str,
    request: Request,
    session: Session,
    body: MergeChoices | None = None,
) -> dict:
    """Pass the user's decision on a Take in card on. 409 for choices sent from a page that did
    not say what its card showed (an old card: reload), for a file that is not as the card showed
    it (nothing is taken in and it is shown again), for a decision with a clashing file whose
    side is not chosen, for resolving where no agent can, while the card's check is still
    running, and where the card is no longer waiting for a decision. Where the card was a
    comparison's side, 409: choose there."""
    merge = _to_decide(session, merge_id, decision)
    choices: dict[str, str] = dict(body.choices) if body else {}
    if decision == "approve" and choices and body and body.shown is None:
        # Choices from a page that does not say what its card showed: they may be of
        # another file than the one there now.
        raise HTTPException(409, OLD_CARD)
    card = {one["path"]: one for one in merge.files}
    # What the card the user said yes to showed; of a Take in that shows no files, what
    # the card was last shown with.
    seen = body.shown if body and body.shown is not None else as_shown(card)
    before, taken_before = as_shown(card, how=True), _taken(merge.files)
    keep = [path for path, one in card.items() if writes_nothing(one, choices)]
    if (only := body.files if body else None) is not None:
        keep += _some(merge, decision, only, card)  # (what stays on the card is not asked about)

    def as_seen(after: bool = False) -> None:
        # (A file not as it was seen: nothing of the card is taken, and it is shown again.)
        if decision != "approve" or merge.status not in ("pending", "interrupted"):
            return
        moved = (
            not_as_seen(merge.files, before, keep, how=True)
            if after
            else (not_as_seen(merge.files, seen, keep))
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

    as_seen()
    left = [
        path
        for path in (unchosen(merge.files, choices) if decision != "reject" else [])
        if only is None or path in only
    ]
    if left:
        # Nothing is chosen for the user, and nothing is taken (or checked) without it.
        raise HTTPException(409, f"say whose side is taken of: {', '.join(left[:20])}")
    if decision == "resolve" and not (
        merge.status == "pending" and (merge.branch or {}).get("resolve")
    ):
        raise HTTPException(409, "no agent can resolve conflicts on these changes")
    decided = merge.decided_at
    said = {"keep_branch": body.keep_branch, "way": body.way, "only": only} if body else None
    if merge.status == "interrupted":  # (the user's click: only here, `click`)
        await _decide_kept(merge, decision, choices, request, session, only, said)
        as_seen(after=True)
        return _taken_in(request, session, merge, decision)
    if not request.app.state.runner.decide_merge(merge_id, decision, choices, said):
        if merge.status == "pending" and (merge.check or {}).get("state") == "running":
            # Nothing is asked while its check runs: the card asks again with the result.
            raise HTTPException(409, "the check is still running: decide when it is over")
        raise HTTPException(409, "these changes are no longer waiting for a decision")
    await _acted(session, merge, decided)
    as_seen(after=True)
    return _taken_in(request, session, merge, decision)


def _taken_in(request: Request, session: Session, merge: Merge, decision: str) -> dict:
    """The card as it stands; where this click took the whole card in (every file applied - a
    file left out, or a discard, keeps nothing: the drop's row speaks of all of it), the user's
    word on a drop in tests that held it moves the project's last green state
    (`proof_before.green_taken_in`), said on its turn's Checked row."""
    whole = merge.status == "applied" and all(one["state"] == "applied" for one in merge.files)
    if decision == "approve" and whole and (note := proof_before.green_taken_in(session, merge)):
        session.commit()
        request.app.state.bus.emit(
            note.conversation_id, note.run_id, "message.completed", message_out(note)
        )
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
    """Take the card's changes in, with the user's choices where files clash."""
    return await _decide(merge_id, "approve", request, session, body)


@router.post("/{merge_id}/reject", response_model=MergeOut)
async def reject(merge_id: str, request: Request, session: Session = Depends(get_session)):
    """Throw the card's changes away."""
    return await _decide(merge_id, "reject", request, session)


@router.post("/{merge_id}/continue", status_code=202)
async def go_on(merge_id: str, request: Request, session: Session = Depends(get_session)):
    """Continue on the kept card of an agent that stopped at a step limit - it
    gets the project's `continue_steps` more and goes on in its kept copy; the card is
    withdrawn as it does (events say so). 409 with why it cannot."""
    if session.get(Merge, merge_id) is None:
        raise HTTPException(404, "merge not found")
    if why := await request.app.state.runner.continue_kept(merge_id):
        raise HTTPException(409, why)


@router.post("/{merge_id}/resolve", response_model=MergeOut)
async def resolve(merge_id: str, request: Request, session: Session = Depends(get_session)):
    """An agent puts the files a branch clashes on together, in the branch's
    worktree; the card asks again with what came of it."""
    return await _decide(merge_id, "resolve", request, session)


@router.post("/{merge_id}/commit", response_model=MergeOut)
async def commit(
    merge_id: str,
    body: MergeCommitIn,
    request: Request,
    session: Session = Depends(get_session),
):
    """Commit the files that were taken, they alone, with this message: once."""
    merge = session.get(Merge, merge_id)
    if merge is None:
        raise HTTPException(404, "merge not found")
    try:
        await request.app.state.runner.commit_taken(merge_id, body.message, body.hooks)
    except git.Refused as exc:
        raise HTTPException(409, f"not committed: {exc}") from None
    session.refresh(merge)
    return merge_out(merge)
