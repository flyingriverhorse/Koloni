"""A Take in or "Merge into" card whose copy stops being a live copy while the card's own wait still
stands: one copy can have two cards at once (its agent went on after its first card -
`message_agent` - and its later turn asked again). The copy's end ends every wait on its cards
(`Closed`), and each opener is told what became of the work (`_into_project`) - dropped
(`_drop_copy`: the other card decided, the call of that later turn given up on, a Stop) or kept on a
card for the user (`_keep_copy`: the agent told to go on stopped unfinished, a Stop or a call given
up on in a plain copy, a file a take-in could not take). A word on one card closes the other at
once (`decide`): one card of a copy is taken at a time. Live 10 Dec 2026: a CLI Lead's spawn_agent
waited 25 minutes on a card no longer there, its turn `waiting_approval` with nothing to answer.
A branch's card merges only the tip it showed (`moved`): an older card's yes once merged the newer
card's commits too, unseen (review, 11 Dec 2026)."""

import asyncio
from collections.abc import Sequence
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.ctx import Ctx
from app.agent.merge import _check_is_over
from app.db.models import Merge, now
from app.shapes.serialize import merge_out
from app.workspace import copies

if TYPE_CHECKING:
    from app.agent import AgentRunner

# What became of it, by the status of the agent's card decided since this one was made.
WENT = {
    "applied": "its work went in by another card of {name}'s (merged, or sent as a pull request)",
    "rejected": "the user turned down another card of {name}'s: nothing of it went in",
    # (its copy kept: `_keep_copy`, `kept_on_record`)
    "interrupted": (
        "its work is kept on a card for the user to take in or discard; this card took nothing in"
    ),
}
# (None decided: Stop, a call given up on, the turn's end - nothing taken. git keeps a branch with
# work not merged; one holding a secret given this turn is deleted, said in the chat: `_said_gone`.)
LEFT = "nothing of it was taken in"
ON_BRANCH = "; its branch {branch} stays with its commits, unless it held a secret given this turn"
# A yes or a no on a branch's card whose branch is no longer at the tip the card showed (`moved`).
MOVED = (
    "{branch} moved since this card was shown ({old} → {new}): nothing was merged or discarded - "
    "look again at what it holds now"
)
WORDS = ("approve", "reject")  # (a resolve always shows the card again)


class Closed(Exception):
    """A card's wait ended by its copy's end, not by a word on it: `became` is the status of the
    agent's card decided since (`WENT`), or None."""

    def __init__(self, became: str | None) -> None:
        super().__init__(became)
        self.became = became

    def told(self, name: str, branch: str | None) -> str:
        """What the card's opener is told of it."""
        went = WENT.get(self.became or "")
        why = went.format(name=name) if went else LEFT
        kept = ON_BRANCH.format(branch=branch) if branch and not went else ""
        return f"{name}'s card was closed without a word on it: {why}{kept}."


def _discard(merge: Merge) -> None:
    merge.status, merge.decided_at = "discarded", now()
    _check_is_over(merge)


def _became(session: Session, owner: str, since: datetime) -> str | None:
    """The status of `owner`'s card decided last since `since` that says what became of its work."""
    return session.scalar(
        select(Merge.status)
        .where(Merge.agent_id == owner, Merge.status.in_(WENT), Merge.decided_at >= since)
        .order_by(Merge.decided_at.desc())
        .limit(1)
    )


def _waiting(waits: dict[str, asyncio.Future[str]], session: Session, owner: str) -> list[Merge]:
    """`owner`'s cards whose wait still stands."""
    standing = [key for key, wait in waits.items() if not wait.done()]
    if not standing:
        return []
    return list(
        session.scalars(select(Merge).where(Merge.agent_id == owner, Merge.id.in_(standing)))
    )


def close(
    waits: dict[str, asyncio.Future[str]],
    session: Session,
    cards: Sequence[Merge],
    owner: str,
    became: str | None = None,
) -> None:
    """`owner`'s copy ends: its `cards` still pending are "discarded" - not one with a word on it
    whose wait has not woken yet, that is its own (`word`) - and every wait still standing on a card
    of `owner`'s is ended with `Closed`, a card closed by a word on the other (`decide`) too.
    `became`: what became of the copy, else the card decided since (`WENT`)."""
    for merge in cards:
        if not ((wait := waits.get(merge.id)) and wait.done()):
            _discard(merge)
    waiting = _waiting(waits, session, owner)
    if not waiting:
        return
    became = became or _became(session, owner, min(one.created_at for one in waiting))
    for one in waiting:
        waits[one.id].set_exception(Closed(became))


def kept(
    waits: dict[str, asyncio.Future[str]], session: Session, owner: str, merge: Merge | None
) -> list[Merge]:
    """`owner`'s copy kept on a card (`_keep_copy`; `merge`: that card, `kept_on_record`): its other
    cards still pending are closed, and every wait on them and on it ended (`close`) - committed.
    The cards to show again."""
    others = session.scalars(
        select(Merge).where(Merge.agent_id == owner, Merge.status == "pending")
    ).all()
    close(waits, session, others, owner, "interrupted")
    session.commit()
    return [one for one in (merge, *others) if one is not None]


def decide(
    runner: "AgentRunner",
    merge_id: str,
    decision: str,
    choices: dict[str, str] | None,
    said: dict | None,
) -> bool:
    """`decide_merge`: the word on a card that waits for it - False where none does. The copy's
    other card that waits is closed at once ("discarded"; its wait ends with the copy: `close`):
    one card of a copy is taken at a time (both answered in one moment took it in twice)."""
    future = runner._merge_decisions.get(merge_id)
    if future is None or future.done():
        return False
    with runner._factory() as session:
        merge = session.get(Merge, merge_id)
        if merge is None or merge.status != "pending":  # (closed by the other card's word)
            return False
        others = [
            one
            for one in _waiting(runner._merge_decisions, session, merge.agent_id)
            if one.id != merge_id
        ]
        for one in others:
            _discard(one)
        known = runner._ctxs.get(merge.agent_id)
        session.commit()
        shown = [merge_out(one) for one in others]
    if known is not None:
        for payload in shown:
            runner.bus.emit(known.cid, known.run_id, "merge.updated", payload)
    runner._merge_choices[merge_id] = dict(choices or {})
    runner._branch_said[merge_id] = dict(said or {})
    future.set_result(decision)
    return True


def moved(
    branch: str, decision: str, merge_id: str | None, shown: str | None, look: dict
) -> tuple[str | None, str]:
    """What is merged or discarded is what the card showed: a yes or a no on a branch's card
    (`merge_id`) whose branch is no longer at the tip that card showed (`shown`) - its agent went
    on, another agent committed there, a rebase or an amend moved it - merges, pushes and deletes
    nothing, nor saves the way it chose; the card is shown again as the branch is now, saying why
    (`MOVED`), and the next word decides (`_merge_branch`). Why, and the word that stands ("" where
    it was such a word)."""
    tip = look["tip"]  # (`_branch_look`'s)
    if decision not in WORDS or merge_id is None or tip == shown:
        return None, decision
    return MOVED.format(branch=branch, old=(shown or "none")[:7], new=(tip or "none")[:7]), ""


async def went_on(
    runner: "AgentRunner", copy: copies.Copy, decision: str, shown: str | None
) -> bool:
    """`moved`'s look as the user's word comes, before it acts (a Discard, or the way it chose
    saved): whether the branch is no longer at the tip its card showed."""
    return decision in WORDS and (await runner._branch_look(copy))["tip"] != shown


async def checked_again(
    runner: "AgentRunner", ctx: Ctx, copy: copies.Copy, merge_id: str | None, files: dict
) -> tuple[list, dict | None]:
    """What a branch's card merges moved (a resolve, a tip not the one shown: `moved`): its own
    tests run again on it, each line by its rule, before the card shows it (`_merge_branch`) -
    meanwhile with `files` (those it is about to show; none after a resolve)."""
    owns, check = await runner._own_check(ctx, copy)
    if check and owns:
        await runner._check(ctx, copy, files, check, {}, merge_id, owns)
        check["checked"] = None  # (of the branch's commit, which does not move)
    return owns, check


async def word(
    runner: "AgentRunner",
    ctx: Ctx,
    copy: copies.Copy,
    merge_id: str,
    future: asyncio.Future[str],
) -> str:
    """The user's word on a card of `copy`'s (`_users_word`) - `Closed`, nothing taken, where the
    copy is not its agent's live one before the wait or once it wakes: kept or dropped another way
    meanwhile (a word on the other card, a Stop, the agent told to go on stopped). The card, unless
    it is the kept one now, is "discarded". None waits while take_in puts the work in
    (`TakeInMixin._taking`): the card is kept for the user at once, and take_in answers WAITS."""
    if ctx.agent_id in runner._taking:
        future.cancel()  # (nobody waits on it: no word is left unread)
        runner._wait_for_lead(ctx.agent_id)
    if runner._copies.get(ctx.agent_id) is copy:
        decision = await runner._users_word(ctx, future)
        if runner._copies.get(ctx.agent_id) is copy:
            return decision
    with runner._factory() as session:
        merge = session.get_one(Merge, merge_id)
        if merge.status == "pending":
            _discard(merge)
        became = _became(session, ctx.agent_id, merge.created_at)
        session.commit()
        shown = merge_out(merge)
    runner.bus.emit(ctx.cid, ctx.run_id, "merge.updated", shown)
    raise Closed(became)
