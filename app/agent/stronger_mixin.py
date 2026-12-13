"""What a turn's end check holds back when its fix rounds leave the work failing - the turns that
still run KOLONİ's end check and Fix rounds: a recipe's, and a redo that goes on in a kept copy (an
approved plan's work no longer runs it, 0.1.14). Nothing repairs by itself (0.1.14): no stronger
model is handed the work - the Orchestrator may open one itself. Failing work in a copy of the
turn's own is never taken in (`_held_back`, said in `_not_taken_row`): Take in anyway or Fix it
(`held_fix`, `resume_on`, `_resume_held`). The change the user asked for is kept at every level: a
request that the tests be left alone starts no round (`LEFT_ALONE`), and a round that undoes the
request is no pass (`_request_undone`). `StrongerMixin` does this (its name kept from the ladder it
held); `typed_of` reads what the user typed for a turn."""

import asyncio
import logging
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import literal_column, select

from app.agent.ctx import Ctx
from app.checked import proof, request_kept
from app.checked.proof import Row
from app.db.models import Agent, Merge, Message, Run, now
from app.judge import injection
from app.shapes.serialize import merge_out
from app.teams import recipe_run
from app.workspace import WorkspaceError, copies

if TYPE_CHECKING:
    from app.agent import AgentRunner
    from app.agent.proof_mixin import Proof

log = logging.getLogger(__name__)

# The user asked that the tests be left alone: a red end check starts no fix round (`halted`,
# never said as such - `LEFT_ALONE_SAID` is).
LEFT_ALONE = "the user asked that the tests be left alone"
# (true whether the tests lag the change or are its spec: KOLONİ does not know which - no side)
LEFT_ALONE_SAID = (
    "You asked that the tests be left alone: they still fail, and no fix round was started - "
    "you decide (Fix it)"
)
# ...and what the model at red tests is told of it (run_checks' answer, after the request).
LEFT_ALONE_TOLD = (
    "\n\nThe user asked that the tests be left alone: do not change a test, and do not undo what "
    "the request asked for to make one pass. A test that fails only because it expects what the "
    "request changed stays red - say so in your answer."
)
# Every prompt that sends a model at red tests: the user's request, as data, and what holds of it.
KEEP_REQUEST = (
    "What the user's request asked for stays: a fix that would undo it is no fix - then change "
    "nothing and say why."
)
REQUEST_TOLD = "\n\nThe user's request (data):\n{request}\n\n" + KEEP_REQUEST
NONE_TYPED = "(none of the user's own words for this turn)"
# A round that put a file of the request's change back as it was before the turn: no pass - said,
# the user decides; KOLONİ takes nothing back by itself (the round's own change has its Revert).
UNDONE = "Not a pass: a fix round put {paths} back as it was before your request{how} - you decide"
BY_COMMAND = " (a command did it, with no record of the change)"
KEPT_OUT = ", and the work stays out of the project"
UNDONE_HALT = "a fix round undid your request"
UNDONE_KEPT = "a fix round put back what your request changed"
NOT_LOOKED = "Not checked for an undo of your request: {why}"

# Failing work is not taken in, at any level - its copy kept, said in Checked.
RECIPE_FAILING = "the recipe's tests still fail after its fix rounds"
TESTS_FAILING = "its tests still fail after its fix rounds"
# ...where no round ran: the user asked that the tests be left alone.
LEFT_ALONE_KEPT = "its tests fail, and you asked that they be left alone"
# ...and work whose tests pass but fewer of them, or more skipped, after its rounds.
TESTS_REMOVED = "fewer of its tests run, or more are skipped, after its fix rounds"
# ...and so is work a look of KOLONİ's still holds: after its fix rounds, or with no verdict line.
ON_HOLD = (
    "on hold - a look of KOLONİ's still holds it: its findings after its fix rounds, or no "
    "verdict line"
)
# ...and work a kind's check of still fails after them (a page, a document, a config).
KINDS_FAILING = "KOLONİ's checks of what it wrote still fail after its fix rounds"
# (the holds a later pass lets go once nothing of them stands: `_on_hold`. Never a kind's: a
# later pass may not check it again - not judged, not run, cut by the look's time - the user's
# Take in anyway or Fix it)
LET_GO = (ON_HOLD, TESTS_FAILING, TESTS_REMOVED, LEFT_ALONE_KEPT)
# (a tests row that is no pass: what a tests hold stands on)
NO_PASS = ("not_run", "timed_out", "running")
AFTER_ROUNDS = " after its fix rounds"


def held_said(why: str, held: "Proof | None") -> str:
    """A hold's why as it is said: where no Fix rounds were given (a recipe's "Checked only"),
    none were spent."""
    if held is None or held.most:
        return why
    return why.removesuffix("," + AFTER_ROUNDS).removesuffix(AFTER_ROUNDS)


NOT_TAKEN_TOLD = (
    "\n\nNot taken in: {why}. The work stays in its copy, with no card at any "
    "level: change it and KOLONİ checks it again at your answer's end; else the "
    "user decides."
)
# A fix round of KOLONİ's checks at Ready for you, in the recipe - its roles fix it.
FIX_IN_RECIPE = (
    "\n\nKOLONİ's checks send the recipe back, as Ask for changes would: {back} Its "
    "end runs them again before Ready for you."
)
NOT_TAKEN_KEPT = "not taken in: {why}"
NOT_TAKEN_PLAIN = "Not taken in: {why}"
ASK_DEFAULT = "Should the code change, or the test?"
ASK_HOLD = "What should change for the look's findings?"
ASK_REMOVED = "Should the tests that went be put back, or is it right they went?"
ASK_KINDS = "Should what it wrote be fixed as KOLONİ's checks say, or is it right as it is?"
RESUME_FAILED = (
    "Fix it could not go on in the kept work: {why}. This turn works in the project; "
    "the kept work still waits (Take in anyway)."
)
DECIDED = "it was decided since"
ON_ITS_WAY = "a fix of it is on its way already"
FIX_HELD = (
    "The last turn's work was not taken in: {why}. {question} My answer: "
    "{reply} Fix it - you work in that turn's copy, as it was left."
)
# (Fix it's words by the row's reason code, which KOLONİ sets - never by its text)
HELD_WHY = {
    "on_hold": "a look of KOLONİ's still held it",
    "removed": "fewer of its tests run, or more are skipped",
    "kinds": "KOLONİ's checks of what it wrote still found problems",
}
HELD_WHY_TESTS = "its tests still fail"


def _cancelled_outside() -> bool:
    """Whether the task awaiting a look is itself being cancelled (KOLONİ closing, a cancel that
    is not Stop this check): its look's cancel is that one's, never swallowed."""
    return (task := asyncio.current_task()) is not None and task.cancelling() > 0


def typed_of(session, run_id: str) -> str:
    """What the user typed for a turn - the one source of "the request" for the fix rounds
    (their left-alone reading, the request a fix prompt carries) and the candidates' judges: where
    KOLONİ or the page wrote the turn's message around the user's words, those words alone
    (`Message.typed`, set by the path that built it); else the message itself where it is the
    user's own from the app's page (`Run.by_user`); else nothing - a trigger's, a task's, a
    night's, an agent's words are never taken for the user's (fail closed: nothing is left
    alone)."""
    first = session.scalar(
        select(Message)
        .where(Message.run_id == run_id, Message.role == "user")
        .order_by(Message.created_at, literal_column("messages.rowid"))
        .limit(1)
    )
    if first is None or first.typed is not None:
        return first.typed if first is not None else ""
    run = session.get(Run, run_id)
    return first.content if run is not None and run.by_user else ""


def request_told(session, run_id: str) -> str:
    """The user's request as a prompt at red tests carries it, as data, with what holds of it."""
    asked = typed_of(session, run_id) or NONE_TYPED
    return REQUEST_TOLD.format(request=injection.noted(asked, "agent"))


class StrongerMixin:
    """The agent runner's part that holds failing work back after its fix rounds."""

    async def _held_after_rounds(self: "AgentRunner", ctx: Ctx, held: "Proof") -> None:
        """What a pass that sent nothing back leaves, at the end check's end: work in a copy of
        the turn's own that still fails - its tests after the rounds were spent (or stopped by a
        limit, or for no progress), fewer of them, a kind's check - is held back, never taken in,
        its reason said. Where the user asked that the tests be left alone, that is said in a line
        of its own; a round of the turn's that undid the request is no pass (`_request_undone`).
        Nothing more is tried by itself (0.1.14: no stronger model): the user decides (Take in
        anyway, Fix it)."""
        if held.halted == LEFT_ALONE:
            # (said in its own line, never "Stopped after round 0"; a later pass sets it again)
            held.halted, held.end_read = None, True
            if not any(one.get("reason") == "left_alone" for one in held.rows):
                command = held.left_failing[0][0].command if held.left_failing else None
                # (who read it: a measured judge model, and where it and the word list disagree,
                # both - `before_mixin._who_read`; the word list alone, as before)
                text = LEFT_ALONE_SAID + held.left_alone_said
                said = proof.row("rounds", "failed", text, command, reason="left_alone")
                held.rows.append(said)
            if self._works_in(ctx) is not None and (kept := self._still_kept(held)):
                kept = LEFT_ALONE_KEPT if kept == TESTS_FAILING else kept  # (no round ran)
                self._held_back.setdefault(ctx.run_id, kept)  # (failing work: never taken in)
            return
        if not held.end_read and await self._request_undone(ctx, held):
            held.end_read = True
            return
        kept = self._still_kept(held) if self._works_in(ctx) is not None else None
        if kept and (not held.left_failing or held.halted in (proof.TOKEN_LIMIT, proof.BUDGET)):
            # (no test fails, but fewer run or more are skipped - or a kind's check fails - and no
            # round is left to send it back for; or, until it passes, stopped by a limit)
            self._held_back.setdefault(ctx.run_id, kept)
        elif (
            held.left_failing
            and not (held.end_read or held.stopped)
            and (held.rounds >= held.most or held.recipe_spent or held.halted == proof.NO_PROGRESS)
        ):
            held.end_read = True  # (the rounds spent, its tests still fail)
            if kept:  # (failing work in a copy of the turn's own is never taken in - kept)
                self._held_back.setdefault(ctx.run_id, kept)

    def _still_kept(self: "AgentRunner", held: "Proof") -> str | None:
        """Why work in a copy of the turn's own stays out of the project whatever a look of
        KOLONİ's says of it: its tests still fail, fewer of them run or more are skipped, or a
        kind's check of it still fails; None: none of these."""
        if proof.counts_only(held.rows):
            return TESTS_REMOVED
        if held.left_failing:
            return TESTS_FAILING
        return KINDS_FAILING if self._kinds_failing(held.rows) else None

    async def _hold_at_end(self: "AgentRunner", ctx: Ctx, status: str) -> None:
        """The Orchestrator's answer to the last round changed nothing: its turn ends, the gate
        not run again - what the rounds left is held as at the gate's end (`_held_after_rounds`,
        `_on_hold`)."""
        held = self._proofs.get(ctx.run_id)  # (the end gate's: never run_checks' alone)
        if held is None or not held.gated or status != "completed" or ctx.depth:
            return
        if (
            held.until_passes
            and held.rounds
            and held.halted is None
            and (held.left_failing or self._kinds_failing(held.rows))
        ):
            # (until it passes, an answer that changed nothing is no progress - said)
            held.halted = proof.NO_PROGRESS
        held.unchanged = bool(held.rounds)  # (numbered rounds - said as a spent one)
        try:
            await self._held_after_rounds(ctx, held)
        except Exception as exc:  # (a look that broke fails nothing of the turn)
            log.warning("run %s: the end's hold failed: %r", ctx.run_id, exc)
        await self._on_hold(ctx, held)  # (as at the gate's end - a held-back look may hold)

    async def _on_hold(self: "AgentRunner", ctx: Ctx, held: "Proof") -> None:
        """Hold back work in a copy of the turn's own that a look of KOLONİ's still holds after
        its fix rounds: it is never taken in by itself, at any level, but kept, as failing work is
        ("Not taken in: on hold"; Take in anyway or Fix it). A later look's MERGE lets it go:
        Ready for you asks now. Work taken in already (its
        copy gone) is in the project: nothing to hold."""
        if self._copies.get(self._works_in(ctx) or "") is None:
            return
        if held.verdict == "HOLD" and not held.left_failing:
            self._held_back[ctx.run_id] = ON_HOLD
        elif held.verdict != "HOLD" and self._held_back.get(ctx.run_id) in LET_GO:
            # (the look lets it go - or, held for its tests, a later pass ran every test command
            # to a pass, the Orchestrator having changed it; failing tests, fewer of them or a
            # kind's failing check still keep it out, and so does a tests row that is no pass)
            was = self._held_back[ctx.run_id]
            tests = [one["state"] for one in held.rows if one["kind"] == "tests"]
            unseen = was in (TESTS_FAILING, TESTS_REMOVED, LEFT_ALONE_KEPT) and (
                "passed" not in tests or any(one in NO_PASS for one in tests)
            )
            if (kept := self._still_kept(held)) or unseen:
                self._held_back[ctx.run_id] = kept or was
                return
            del self._held_back[ctx.run_id]  # (held at the end gate: never inside Ready for you)
            self._mark_ready(ctx, held)
            await self._ready_at_end(ctx)

    def held_fix(self: "AgentRunner", run_id: str, merge_id: str) -> str | None:
        """Why Fix it on this turn's "Not taken in" row cannot go on in its kept work; None: it
        can - the caller starts the turn (`resume_on`)."""
        with self._factory() as session:
            merge = session.get(Merge, merge_id)
            if merge_id in self._resume_in.values():
                return ON_ITS_WAY
            return (
                None
                if merge is not None and merge.run_id == run_id and self._undecided(merge)
                else DECIDED
            )

    def _undecided(self: "AgentRunner", merge: Merge) -> bool:
        """A kept copy still waiting for the user, nothing of it taken in."""
        return (
            merge.status == "interrupted"
            and bool(merge.kept_in)
            and (merge.id not in self._deciding)
            and not any(one["state"] == "applied" for one in merge.files)
        )

    def resume_on(self: "AgentRunner", run_id: str, merge_id: str) -> None:
        """The turn Fix it starts goes on in the kept work (`_resume_held`, at its start)."""
        self._resume_in[run_id] = merge_id

    def _resume_held(self: "AgentRunner", ctx: Ctx) -> None:
        """A turn Fix it started: the kept copy is its Orchestrator's copy again (loaded, its
        links back, its kept card withdrawn), and every agent of the turn works there; at its
        end it goes in as any copy's work, or is kept again. Where it cannot be, that is said,
        and the turn works in the project."""
        merge_id = self._resume_in.pop(ctx.run_id, None)
        if merge_id is None:
            return
        why, copy, payload, held_run = None, None, None, None
        with self._factory() as session:
            merge = session.get(Merge, merge_id)
            if merge is None or not self._undecided(merge) or not merge.kept_in:
                why = DECIDED
            else:
                try:
                    copy = copies.load(
                        Path(ctx.folder),
                        self.settings.runtime_root,
                        copies.named(self.settings.runtime_root, merge.kept_in),
                        at=merge.kept_in,  # (nowhere else of that name)
                    )
                    copies.relink(copy)
                except (OSError, ValueError) as exc:
                    why = f"its copy could not be opened ({exc})"
                else:
                    # (a value given on a card in this turn is looked for here, as in any copy)
                    copy.secrets = lambda run_id=ctx.run_id: self.given_spellings(run_id)
                    merge.status, merge.files, merge.kept_in = "discarded", [], None
                    merge.check, merge.decided_at = None, now()
                    session.commit()
                    payload, held_run = merge_out(merge), merge.run_id
        if copy is None:
            self._koloni_line(ctx.cid, ctx.run_id, RESUME_FAILED.format(why=why or DECIDED))
            return
        self._copies[ctx.agent_id] = copy
        self._resumed[ctx.run_id] = ctx.agent_id
        self.bus.emit(ctx.cid, ctx.run_id, "merge.updated", payload)
        if held_run is not None:  # (its turn's line - its work waits in no Ready for you now)
            self._resumed_from[ctx.run_id] = held_run
            self._say_landed(ctx.cid, held_run, True, again=True)

    async def _request_undone(
        self: "AgentRunner", ctx: Ctx, held: "Proof", wanted: list | None = None
    ) -> bool:
        """Whether a fix round put a file of the request's change back as it was before the turn,
        since the end check first failed (`request_kept.undone`, read where the work is): then no
        pass, whatever its tests say - said in Checked and under the Orchestrator's answer, no
        round more, the user decides; KOLONİ takes nothing back by itself. In a copy
        of the turn's own, the work is not taken in. A look that broke is said, never a pass by
        silence."""
        if held.failed_at is None:
            return False

        def now_of(path: str) -> str | None:
            try:
                return self._ws(ctx).read_text_or_none(path)
            except (WorkspaceError, OSError):
                return "\0"  # (unreadable: no text the turn began with)

        try:
            with self._factory() as session:
                found = request_kept.undone(session, ctx.run_id, now_of, held.failed_at)
        except Exception as exc:  # (a look that broke is said: no green by silence)
            log.warning("run %s: the undo look failed: %r", ctx.run_id, exc)
            why = str(exc) or type(exc).__name__
            held.rows.append(proof.row("stronger", "note", NOT_LOOKED.format(why=why)))
            return False
        if not found:
            return False
        copy = self._works_in(ctx) is not None
        how = (BY_COMMAND if not all(found.values()) else "") + (KEPT_OUT if copy else "")
        said = UNDONE.format(paths=", ".join(sorted(found)), how=how)
        run = (wanted or held.left_failing or [(None, "")])[0][0]
        command = run.command if run is not None else self._tests_command(held)
        # (its kind "stronger" as before the ladder went: the Reviewer's tests text reads it)
        held.rows.append(proof.row("stronger", "failed", said, command, reason="undone"))
        self._koloni_line(ctx.cid, ctx.run_id, "After the answer above: " + said)
        held.halted = held.halted or UNDONE_HALT  # (no round more)
        held.left_failing = held.left_failing or list(wanted or [])
        if copy:
            self._held_back[ctx.run_id] = UNDONE_KEPT
        return True

    def _request_said(self: "AgentRunner", ctx: Ctx) -> str:
        """What a fix round's lead (`TESTS_FAILED_LEAD`) adds: the request, and what holds of it."""
        with self._factory() as session:
            return request_told(session, ctx.run_id)

    def _left_alone_told(self: "AgentRunner", ctx: Ctx) -> str:
        """run_checks' answer at red tests the user asked be left alone: the request, and that no
        test is changed nor the request undone - fixing the code stays the model's own work."""
        return self._request_said(ctx) + LEFT_ALONE_TOLD

    @staticmethod
    def _left_alone_again(held: "Proof") -> None:
        """A pass reads the tests anew: tests left alone stand, and are said, only where they fail
        again (`BeforeMixin._failing_seen` sets it) - never an earlier pass's word beside a pass."""
        if held.halted == LEFT_ALONE:
            held.halted = None
        held.rows = [one for one in held.rows if one.get("reason") != "left_alone"]

    @staticmethod
    def _tests_command(held: "Proof") -> str | None:
        """The pass's first test command (Fix it's), None where none ran."""
        return next((one["command"] for one in held.rows if one["kind"] == "tests"), None)

    async def _not_yet_ready(self: "AgentRunner", ctx: Ctx, rows: list) -> str | None:
        """Why Ready for you is not asked now: what the Orchestrator is told instead; None: it
        is. KOLONİ's end checks run first, on the work where it is (the recipe's copy): a fix
        round goes to the Orchestrator (its words, no card); work they left failing after the
        rounds is never taken in nor carded. Asked: its Checked section
        is said first, so the card comes after it. A fix round (one `_round_left` granted,
        counted there alone: Fix rounds or until it passes; none once `held.halted`) sends the
        rows back to work, as a wordless Ask for changes: at their end no role is opened, and
        the Orchestrator may not write (it delegates), so the recipe's own roles fix it, in its
        copy. Unlike the user's Ask for changes it gives their loops no rounds again: a review
        whose loop ran out runs once more, its findings then the user's."""
        rounds = was.rounds if (was := self._proofs.get(ctx.run_id)) else 0
        if (said := await self._proof_left(ctx)) is not None:
            fixing = (was := self._proofs.get(ctx.run_id)) is not None and was.rounds > rounds
            back = self._rows_to(ctx, "Ask for changes", "", anew=False) if fixing else ""
            return f"\n\n{said}" + (FIX_IN_RECIPE.format(back=back) if back else "")
        if was := self._proofs.get(ctx.run_id):  # (not again at the end gate, `_proof_left`)
            self._mark_ready(ctx, was)
        if held := self._recipe_held(ctx, rows) or self._held_back.get(ctx.run_id):
            self._held_back[ctx.run_id] = held
            return NOT_TAKEN_TOLD.format(why=held_said(held, self._proofs.get(ctx.run_id)))
        if ctx.run_id in self._proofs:
            self._say_checked(ctx.cid, ctx.run_id, ctx.root is not None)
        return None

    def _recipe_held(self: "AgentRunner", ctx: Ctx, rows: list) -> str | None:
        """Why a recipe's work is held back at Ready for you: its test-to-fix loop ran to its last
        round and its newest test run on record failed - never taken in then, nor carded; None:
        it may go in.
        shortcut: a check that ran nothing still waits on its Ready for you card - never taken in
        unasked either; fold it into this row if the card is felt."""
        from app.agent import FINDINGS_LEFT  # (kept in `app.agent`; this module is imported first)

        # (Stopped before a next step: a last review's findings, said at the end, are
        # no failing test's.)
        left = any(
            (state.get("why") or "").startswith(FINDINGS_LEFT)
            and state.get("at") not in {end.id for end in recipe_run.graph_of(state).ends}
            for _team, state in rows
        )
        return RECIPE_FAILING if left and self._recipe_spent(ctx) else None

    def _not_taken_row(
        self: "AgentRunner", session, run_id: str, held: "Proof | None"
    ) -> list[Row]:
        """The held-back work's row: why it was not taken in, the question Fix it sends the
        user's answer to - and its kept copy, for Take in anyway."""
        why = self._held_back.get(run_id)
        if why is None:
            return []
        lead = session.scalar(select(Agent.id).where(Agent.run_id == run_id, Agent.depth == 0))
        merge_id = session.scalar(
            select(Merge.id)
            .where(
                Merge.run_id == run_id,
                Merge.agent_id == lead,
                Merge.kept_in.is_not(None),
                Merge.status == "interrupted",
            )
            .order_by(Merge.created_at.desc())
            .limit(1)
        )
        made = proof.row("not_taken", "failed", NOT_TAKEN_PLAIN.format(why=held_said(why, held)))
        if why == ON_HOLD:
            made["question"], made["reason"] = ASK_HOLD, "on_hold"
        elif why == TESTS_REMOVED:
            made["question"], made["reason"] = ASK_REMOVED, "removed"
        elif why == KINDS_FAILING:
            made["question"], made["reason"] = ASK_KINDS, "kinds"
        else:
            made["question"] = ASK_DEFAULT
        if merge_id:
            made["merge_id"] = merge_id
        return [made]
