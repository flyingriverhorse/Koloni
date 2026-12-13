"""The run_checks tool: the Orchestrator asks for KOLONİ's checks in the middle of its turn.
It waits for them - the end gate's own pass (`ProofMixin._proof_pass`) run now, measuring only: the
tests and the types and style - no Reviewer (S4: a review is an agent the Orchestrator opens where
it judges one is worth it). The answer's first line is green, red or not complete
(`checks_now.verdict`): a step the user tied to the tests ("if the tests pass, commit") is taken on
green alone. Where a turn keeps its end gate (a recipe's, a plan's) it is an extra pass, never the
end's: a red answer is no fix round, and the end runs its own checks and review. It is offered to
the Orchestrator at its own work in a project only, and to a CLI Orchestrator over KOLONİ's bridge
as any of its tools. `ChecksToolMixin` holds the offer, the schema and the call."""

import asyncio
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import literal_column, select

from app.agent.chain import chain_of
from app.agent.ctx import Ctx
from app.agent.proof_mixin import Proof
from app.agent.status_tool_mixin import StatusToolMixin
from app.agent.words import (
    CHECKS_NO_TOOL,
    CHECKS_YOURS,
    PROOF_LEAD,
    REVIEW_YOURS,
    RUN_CHECKS_LEAD,
)
from app.checked import checks_now, proof
from app.db.models import Merge, Message, Run, ToolCall, now
from app.toolbox.tools import ToolError, _fn

if TYPE_CHECKING:
    from app.agent import AgentRunner

RUN_CHECKS_SCHEMA = _fn(
    "run_checks",
    "Run the project's checks now - its tests, its type and style checks - on the work as it "
    "stands in the project, and wait for the result. The first line of the answer is "
    "`CHECKS: green`, `CHECKS: red` or `CHECKS: not complete`. When the user tied a step to "
    'a condition ("if the tests pass" ... commit / push / merge), call this first, wait for its '
    "answer and take that step only on `CHECKS: green`; otherwise fix the work or tell the "
    "user. Never assume the condition holds.",
    {
        "tests": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"command": {"type": "string"}, "folder": {"type": "string"}},
                "required": ["command"],
            },
            "description": "the commands that run this project's tests, as you read them in the "
            'project (README, CI file, scripts) - [{"command": "...", "folder": "."}], at most 5; '
            "[] where the project has no tests. Give it once; KOLONİ keeps it.",
        }
    },
    [],
)
NOT_HERE = "run_checks is the Orchestrator's, at its own work in a project"
GOING = "run_checks is already running in this turn: wait for its answer"
READYING = (
    "KOLONİ's checks of Ready for you run in this turn now, or its card waits: call run_checks "
    "again once they end"
)


class ChecksToolMixin(StatusToolMixin):
    """The run_checks tool of `AgentRunner` (and, through `StatusToolMixin`, read_status)."""

    async def _own_tool(
        self: "AgentRunner", ctx: Ctx, call_id: str, name: str, args: dict | None = None
    ) -> str:
        """Run one of the Orchestrator's own tools, read_status or else run_checks.
        It is the one line of `AgentRunner`'s calls for both; the model gets that tool's answer."""
        if name == "read_status":
            return await self._read_status(ctx)
        return await self._run_checks(ctx, call_id, args)

    def _checks_offered(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether this agent is offered run_checks: the Orchestrator at its own work in a
        project (depth 0, a project root, with run_command) - not a sub-agent, a plan (no
        commands there), an answer, a discussion, nor a CLI that cannot be handed KOLONİ's
        tools. The same all through a turn: its tools and words stay the
        prompt cache's prefix.
        shortcut: a CLI waits for a tool of KOLONİ's as long as its own limit says - 24 hours set
        for Claude Code and Codex; Copilot's, agy's and Qoder's not measured: a long test run may
        outlast it there. Hold it back from such a CLI once its limit is measured short."""
        return bool(
            ctx.depth == 0
            and ctx.root
            and not ctx.answering
            and not ctx.discussion
            and "run_command" in ctx.tools
            and getattr(ctx.model, "collaborates", True)
        )

    def _answer_end_free(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether the Orchestrator's answer ends with nothing run by KOLONİ: a plain chat answer -
        the user's message from the page and the answers its work wakes (`_take_in_here`: not a
        recipe's copy, a To-do task's, a story's, a ☾ Away job's, a plan's or held Fix it's)."""
        # (S2, the owner, 12 Dec 2026: "each piece of work runs its own tests, the main test runs
        # last, as we do here". Off where take_in is off - the suite's older modules pin 0.1.13's
        # way in, `tests/conftest.TAKE_IN_ON`: the end check there as before.)
        return not (ctx.depth or ctx.answering or ctx.discussion) and self._take_in_here(ctx)

    def _checked_scope(self: "AgentRunner", session, run_id: str) -> tuple:
        """What run_checks checks with this answer's own changes (S2; the second session's G7: work
        taken in is on the record of the turn that made it): the other answers of its message's
        chain (`chain_of`), and the files of each card of another turn that went into the project
        while the chain ran - by `take_in` or the user's click, wholly or in part: its agent's
        changes to the paths its card shows taken (`ledger.of_turns`). Nothing else of that turn.
        Read anew each time: a card taken in since is in it."""
        runs = chain_of(session, run_id)
        head = session.get(Run, runs[0])
        cid = head.conversation_id if head is not None else None
        cards = session.scalars(
            select(Merge)
            .join(Run, Run.id == Merge.run_id)
            .where(
                Run.conversation_id == cid,
                Merge.run_id.not_in(runs),
                Merge.decided_at >= (head.created_at if head is not None else now()),
            )
        )
        taken = [
            (
                one.run_id,
                one.agent_id,
                tuple(f["path"] for f in one.files if f["state"] == "applied"),
            )
            for one in cards
        ]
        return (*sorted(set(runs) - {run_id}), *(one for one in taken if one[2]))

    def _said_scope(self: "AgentRunner", session, run_id: str) -> tuple:
        """What an answer's Checked section is of, besides its own changes: run_checks' scope, read
        anew (a card taken in after its pass is in it)."""
        return self._checked_scope(session, run_id)

    def _said_of(self: "AgentRunner", session, lead: Ctx) -> tuple:
        """`proof.changes`' sharing and other turns for an answer's Checked section."""
        return self._sharing(lead), self._said_scope(session, lead.run_id)

    def _gate_ran(self: "AgentRunner", run_id: str) -> bool:
        """Whether the turn's end gate ran (`Proof.gated`) - not run_checks alone, whose pass
        is no end: an answer after it with no call is still checked (`LoopMixin`). Nor while its
        question for a test command waits (`named_asked` is "asked"): the answer is read by the
        gate, once."""
        held = self._proofs.get(run_id)
        return held is not None and held.gated and held.named_asked != "asked"

    def _checks_schemas(self: "AgentRunner", ctx: Ctx) -> list[dict]:
        """`TalkMixin._offered`'s run_checks: its schema in a list, [] where it is not offered."""
        return [RUN_CHECKS_SCHEMA] if self._checks_offered(ctx) else []

    def _proof_lead(self: "AgentRunner", ctx: Ctx) -> str:
        """What an agent is told of the checks: at a plain chat answer (`_answer_end_free`, S2) the
        Orchestrator that the main check is its run_checks (`CHECKS_YOURS`; its agents, what they
        run: `ContextMixin._history_sub`'s `OWN_TESTS`) and, under Test and review, that a review
        is a Reviewer it opens (`REVIEW_YOURS`, S4); elsewhere what KOLONİ checks at the end
        (`PROOF_LEAD`) - and, where it has run_checks, that a step tied to a condition waits for
        its green."""
        free = self._answer_end_free(ctx)
        offered = self._checks_offered(ctx)
        if free:  # (`_checks_said`: the checks of the turn, read once by `_checks_told`)
            review = " " + REVIEW_YOURS if "review" in self._checks_said.get(ctx.run_id, ()) else ""
            lead = (CHECKS_YOURS if offered else CHECKS_NO_TOOL) + review
        else:
            lead = PROOF_LEAD
        return lead + (" " + RUN_CHECKS_LEAD if offered else "")

    def _proof_message(self: "AgentRunner", session, ctx: Ctx) -> str | None:
        """The message KOLONİ's own runs of a pass are on record under (its id).
        While run_checks asks, it is the message of that call (a CLI's call hangs off a message
        of its own); else this agent's last answer in the run. None: none on record."""
        held = self._proofs.get(ctx.run_id)
        if held is not None and held.asked_call is not None:
            return session.get_one(ToolCall, held.asked_call).message_id
        return session.scalar(
            select(Message.id)
            .where(
                Message.agent_id == ctx.agent_id,
                Message.run_id == ctx.run_id,
                Message.role == "assistant",
            )
            .order_by(Message.created_at.desc(), literal_column("messages.rowid").desc())
            .limit(1)
        )

    async def _run_checks(
        self: "AgentRunner", ctx: Ctx, call_id: str, args: dict | None = None
    ) -> str:
        """The run_checks tool: a pass of the end gate's on the work as it stands, waited for.
        Each command runs until it ends (no time limit but the app's Longest command, where one
        is set), none goes on after the answer, no fix round is spent (`Proof.asked_call` while
        it runs), and no review is had (`ProofMixin._proof_pass`). What the model gets is the
        pass's answer (`_checks_answer`). It is told in an error that run_checks is not its
        (`NOT_HERE`), that one is already running in this turn (`GOING`), or that Ready for
        you's checks run now or its card waits (`READYING`): one at a time, and never beside
        Ready for you's pass - none starts inside this one (`_readying`). The project's test
        commands the Orchestrator names (`tests`; null: none given) are kept first, and said on
        the pass's Checked (`_tests_named`).
        shortcut: an agent that ends meanwhile asks no Ready for you - the Orchestrator's answer
        does (`_ready_at_end`); ask it after the pass too if a CLI's turn is seen to miss it."""
        if not self._checks_offered(ctx):
            raise ToolError(NOT_HERE)
        if ctx.run_id in self._readying:
            raise ToolError(READYING)
        new = ctx.run_id not in self._proofs
        held = self._proofs.setdefault(ctx.run_id, Proof())
        if held.asked_call is not None:  # (a CLI may call twice at once)
            raise ToolError(GOING)
        held.asked_call = call_id
        self._readying.add(ctx.run_id)
        try:
            if (tests := (args or {}).get("tests")) is not None:
                held.rows += self._tests_named(ctx, tests)
            return await self._checks_asked(ctx, held)
        finally:
            self._readying.discard(ctx.run_id)
            held.asked_call = None
            if new and not held.passes:  # (nothing checked: no trace for the end to read)
                self._proofs.pop(ctx.run_id, None)

    async def _checks_asked(self: "AgentRunner", ctx: Ctx, held: Proof) -> str:
        """`_run_checks` while its call holds the turn's checks: a pass each call, at most Fix
        rounds + 1 a turn - past them, not complete (nothing run says the work is checked). A
        pass counts as it starts: one stopped half way (a CLI that gave up on the call) was paid
        for all the same, but a call where nothing was due runs no pass, is not counted, and
        answers not complete (`checks_now.NOTHING_TO_CHECK`)."""
        if held.asked_runs > held.most:
            capped = checks_now.CAPPED_ASKED.format(n=held.asked_runs)
            return checks_now.answer(checks_now.NOT_COMPLETE, [], None, None, capped)
        held.asked_runs += 1
        ran, said = await self._proof_pass(ctx, True)
        if ran is None:  # (nothing was due: no pass)
            held.asked_runs -= 1
            return checks_now.answer(
                checks_now.NOT_COMPLETE, [], None, None, checks_now.NOTHING_TO_CHECK
            )
        return await self._checks_answer(ctx, held, said)

    async def _checks_answer(self: "AgentRunner", ctx: Ctx, held: Proof, said: str | None) -> str:
        """run_checks' answer from the pass's rows (`checks_now.answer`) - a copy: a review's rows
        (an end gate's look of a holdout turn) are no part of it, and each test file the work
        deleted - on record (`proof.removed_tests`) or by a command (`Proof.gone_tests`) - is a
        failed "Test removed" row. The turn's own rows stay as they are (its Checked, Fix it).
        It ends with where the checked work stands in git: in the agent's working copy where it
        works in one, else in its folder; git is asked off the event loop."""
        gone = [*held.gone_tests]
        gone += [path for path in proof.removed_tests(held.changes) if path not in gone]
        rows = [one for one in held.rows if one["kind"] not in ("review", "finding")]
        rows += [proof.row("test", "failed", proof.TEST_REMOVED.format(path=one)) for one in gone]
        verdict = checks_now.verdict(
            rows,
            said,
            review=None,  # (S4: run_checks has no review)
            gone_tests=gone,
            loosened=held.loosened,
            halted=held.halted,
        )
        held.answered = (verdict, list(rows), len(gone), len(held.loosened), held.look)
        copy = self._copies.get(self._works_in(ctx) or "")
        folder = copy.root if copy is not None else Path(ctx.folder)
        where = await asyncio.to_thread(checks_now.git_line, folder)
        head = checks_now.FAILED if self._answer_end_free(ctx) else checks_now.SENT_BACK
        return checks_now.answer(verdict, rows, said, where, head=head)
