"""The run_checks tool: the Orchestrator asks for KOLONİ's checks while it answers - nothing runs
them by itself at an answer's end. It waits for them - a pass (`ProofMixin._proof_pass`), measuring
only: the tests and the types and style - no Reviewer (a review is an agent the Orchestrator opens
where it judges one is worth it). The answer's first line is green, red or not complete
(`checks_now.verdict`): a step the user tied to the tests ("if the tests pass, commit") is taken on
green alone; red is a fact for the Orchestrator to judge, nothing sent back. It is offered to the
Orchestrator at its own work in a project only, and to a CLI Orchestrator over KOLONİ's bridge as
any of its tools. `ChecksToolMixin` holds the offer, the schema and the call."""

import asyncio
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import literal_column, select

from app.agent.chain import chain_of
from app.agent.ctx import Ctx
from app.agent.proof_mixin import Proof
from app.agent.status_tool_mixin import StatusToolMixin
from app.agent.words import CHECKS_NO_TOOL, CHECKS_YOURS, REVIEW_YOURS, RUN_CHECKS_LEAD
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
    "user. Never assume the condition holds. Work still waiting on an agent's branch is not in the "
    "project, so run_checks does not test it: take_in says how to go about it.",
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
READYING = "another check of this turn runs now: call run_checks again once it ends"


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

    def _checks_schemas(self: "AgentRunner", ctx: Ctx) -> list[dict]:
        """`TalkMixin._offered`'s run_checks: its schema in a list, [] where it is not offered."""
        return [RUN_CHECKS_SCHEMA] if self._checks_offered(ctx) else []

    def _proof_lead(self: "AgentRunner", ctx: Ctx) -> str:
        """What the Orchestrator is told of the checks: the main check is its run_checks
        (`CHECKS_YOURS`; its agents, what they run: `ContextMixin._history_sub`'s `OWN_TESTS`)
        and that a review is a Reviewer it opens (`REVIEW_YOURS`) - and,
        where it has run_checks, that a step tied to a condition waits for its green."""
        offered = self._checks_offered(ctx)
        lead = (CHECKS_YOURS if offered else CHECKS_NO_TOOL) + " " + REVIEW_YOURS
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
        """The run_checks tool: a pass on the work as it stands, waited for. Each command runs
        until it ends (no time limit but the app's Longest command, where one is set), and no
        review is had (`ProofMixin._proof_pass`). What the model gets is the pass's answer
        (`_checks_answer`). It is told in an error that run_checks is not its
        (`NOT_HERE`), that one is already running in this turn (`GOING`), or that another check of
        the turn runs now (`READYING`: try_changes_together's): one at a time (`_readying`). The
        project's test commands the Orchestrator names (`tests`; null: none given) are kept first,
        and said on the pass's Checked (`_tests_named`)."""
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
            tests = (args or {}).get("tests")
            held.named_now = isinstance(tests, list) and any(
                isinstance(one, dict) and str(one.get("command") or "").strip() for one in tests
            )
            if tests is not None:
                held.rows += self._tests_named(ctx, tests)
            return await self._checks_asked(ctx, held)
        finally:
            self._readying.discard(ctx.run_id)
            held.asked_call = None
            if new and not held.passes:  # (nothing checked: no trace for the end to read)
                self._proofs.pop(ctx.run_id, None)

    async def _checks_asked(self: "AgentRunner", ctx: Ctx, held: Proof) -> str:
        """`_run_checks` while its call holds the turn's checks: a pass each call (one test run
        at a time: the slots, `SlotsMixin`); a call where nothing was due - the chat has no
        project now - runs no pass and answers not complete (`checks_now.NOTHING_TO_CHECK`). A new
        pass forgets the last one's answer and its Stop: a pass cut short is never read as the
        earlier green (`_tests_fact`), and an earlier Stop leaves this one running."""
        held.answered, held.stopped = None, False
        ran, said = await self._proof_pass(ctx)
        if ran is None:  # (no project now: no pass)
            return checks_now.answer(
                checks_now.NOT_COMPLETE, [], None, None, checks_now.NOTHING_TO_CHECK
            )
        return await self._checks_answer(ctx, held, said)

    async def _checks_answer(self: "AgentRunner", ctx: Ctx, held: Proof, said: str | None) -> str:
        """run_checks' answer from the pass's rows (`checks_now.answer`) - a copy: a review's rows
        are no part of it, and the test files the work deleted - on record
        (`proof.removed_tests`) or by a command (`Proof.gone_tests`) - are a note that names them
        (`proof.removed_row`): a fact, never red. The turn's own rows stay as they are (its
        Checked).
        It ends with where the checked work stands in git: in the agent's working copy where it
        works in one, else in its folder; git is asked off the event loop."""
        gone = [*held.gone_tests]
        gone += [path for path in proof.removed_tests(held.changes) if path not in gone]
        rows = [one for one in held.rows if one["kind"] not in ("review", "finding")]
        rows += proof.removed_row(gone)
        verdict = checks_now.verdict(rows, said, review=None)  # (S4: run_checks has no review)
        held.answered = (verdict, list(rows), gone, held.look)
        copy = self._copies.get(self._works_in(ctx) or "")
        folder = copy.root if copy is not None else Path(ctx.folder)
        where = await asyncio.to_thread(checks_now.git_line, folder)
        return checks_now.answer(verdict, rows, said, where)
