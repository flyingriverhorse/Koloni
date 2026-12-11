"""The hand-off to a stronger model when the fix rounds are spent and a test still fails.
KOLONİ hands the fix to the next stronger tier on the Models page (fast, balanced, strongest):
the same role on that tier's model, for the same Fix rounds, each tier once a turn, always said.
What is not this turn's was told apart already (flaky, failing before). The stronger model
first says what is wrong, read-only, in a line of its own (fix-incomplete, test-wrong,
approach-wrong), then fixes as that allows - a test-wrong only with the request's own words, else
nothing more is changed. Failing work is never taken in (`_held_back`, said in `_not_taken_row`).
The change the user asked for is kept at every level: a request that the tests be left alone
starts no round (`LEFT_ALONE`), and a round that undoes the request is no pass (`_request_undone`).
`StrongerMixin` does this; the module's functions read the diagnosis and which files steer the
tests."""

import asyncio
import json
import logging
import re
import uuid
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import literal_column, or_, select

from app.agent.ctx import Ctx
from app.api.usage import over_limit, over_month
from app.checked import proof, proof_before, request_kept
from app.checked.proof import Row
from app.checked.proof_related import PYTEST_FILES
from app.checked.request_kept import quotes_request
from app.db.models import Agent, Conversation, FileChange, Merge, Message, Provider, Run, now
from app.db.settings_models import app_settings
from app.judge import injection
from app.llm.model_client import ToolCallRequest
from app.shapes.serialize import merge_out
from app.teams import recipe_run
from app.teams.roles import effective_tools, find_role
from app.teams.team import TIERS, tier_of, would_run
from app.workspace import WorkspaceError, copies

if TYPE_CHECKING:
    from app.agent import AgentRunner
    from app.agent.proof_mixin import Proof

log = logging.getLogger(__name__)

FIX_INCOMPLETE, TEST_WRONG, APPROACH_WRONG = "fix-incomplete", "test-wrong", "approach-wrong"
# (possessive spaces and stars: one run of spaces was tried split between each `\s*`)
DIAGNOSIS = re.compile(
    r"^\s*+(?:#+\s*+|[-*]\s++)?\**+\s*+Diagnosis\W*(fix-incomplete|test-wrong|"
    r"approach-wrong)\b\W*(.*)$",
    re.IGNORECASE,
)
QUESTION = re.compile(r"^\s*+(?:#+\s*+|[-*]\s++)?\**+\s*+Question\W*(.+)$", re.IGNORECASE)
CODER = "Coder"  # (where the Orchestrator itself wrote the work: the role that writes code)
MOST_SAID = 300
HANDED = "Handed to {model} ({tier}) after {n} by {by}"
DIAGNOSED = "{model} says {verdict}: {why}"
NO_DIAGNOSIS = "{model} gave no diagnosis line: it goes on as fix-incomplete"
# A test-wrong is the model's word that the code is right: never "fix the code" then - it would
# change code it holds right until the old tests pass (the request undone, seen live).
NOT_QUOTED = (
    "{model} said test-wrong without the request's words: nothing more is changed - you decide. "
    "Its question: “{question}”"
)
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
# the user decides; KOLONİ takes nothing back by itself (the round's own change has its Undo).
UNDONE = "Not a pass: a fix round put {paths} back as it was before your request{how} - you decide"
BY_COMMAND = " (a command did it, with no record of the change)"
KEPT_OUT = ", and the work stays out of the project"
UNDONE_HALT = "a fix round undid your request"
UNDONE_KEPT = "a fix round put back what your request changed"
NOT_LOOKED = "Not checked for an undo of your request: {why}"
AFTER_ANSWER = (
    "After the answer above, KOLONİ's fix ladder handed the tests to {models}: it changed {what}"
)
IN_PROJECT = (
    "approach-wrong, but the work is in the project, not a copy of its own: it goes on "
    "from the work as it is"
)
TEST_CHANGED = "Test changed: {why}"
SKIPPED = "{tier} skipped: {why}"
NONE_HANDED = "No stronger model tried: {why}"
OVER_ITS_LIMIT = "over its limit"
TURN_LIMIT = "the turn's token limit is reached"
TESTS_TOUCHED = (
    "Not a pass: {model} changed a test without leave ({paths}) - its diagnosis was not test-wrong"
)
TEST_HELD = "Not a pass: the Reviewer held {model}'s test change"
TEST_UNREAD = "Not a pass: the Reviewer did not read {model}'s test change ({why})"
NO_LOOK = "no look"
# What steers which tests run, besides the tests: a test changed too, under the same leave.
# (pytest's own, as `proof_related` reads them: pytest.toml first in pytest 9)
TEST_CONFIGS = frozenset(
    {"conftest.py", *PYTEST_FILES, "noxfile.py", "package.json", "Makefile", "makefile"}
)
TEST_CONFIG = re.compile(
    r"(?:vitest|vite|jest|playwright|cypress)\.config\.|vitest\.(?:workspace|projects)\.|"
    r"jest\.setup\.|karma\.conf\.|\.mocharc\.|GNUmakefile$"
)
# ...and a file in a tests folder that is no test module itself - its `__init__.py`, a plugin, a
# helper a conftest loads (pytest_collection_modifyitems, collect_ignore), the data a parametrize
# reads (`tests/data/cases.json`): conservative.
_IN_TESTS = re.compile(r"(?:^|/)tests?/(?:[^/]+/)*[^/]+$")
NO_VERDICT = "Not handed further: the tests gave no verdict after its round (not run or not ended)"
# Its round's work failed Take in's own check - kept out.
FIX_KEPT_OUT = (
    "Not taken in: {model}'s round - the project's check failed on it before Take in; "
    "it waits in its copy, on its card"
)
STARTED_OVER = "Started over in a fresh copy: {why}"
NOT_STARTED_OVER = "approach-wrong, but {why}: it goes on from the work as it is"
BRANCH_COPY = "the work is on a branch of its own, which KOLONİ does not start over"
NOT_COPIED = "the project could not be copied again"
NOT_HANDED = "Not handed to {model}: {why}"
# Until it passes, a stronger model's rounds stopped short of a pass.
STRONGER_HALTED = "{model}'s rounds stopped: {why}"
STILL_HANDED = "Still failing after rounds by {by}: you decide (Fix it)"
NOT_PASSED_HANDED = "Not a pass after rounds by {by}: you decide (Fix it)"
DIAGNOSE_TASK = (
    "KOLONİ ran this project's tests after the work below, and they still fail after {n} fix "
    "rounds by {by}. Before anything more is changed, say what is wrong: read the code and the "
    "tests, change nothing.\n\nYour answer's first line, on its own, is one of:\n"
    "Diagnosis: fix-incomplete - the fix is not finished; say what is missing.\n"
    "Diagnosis: test-wrong - the test asks for what the request does not; quote the request's "
    "own words that show it, in quotation marks.\n"
    "Diagnosis: approach-wrong - this way of doing it cannot pass; say what was tried and why "
    "it fails, in two sentences.\n"
    "Then a line `Question: ...` - the one question you would ask the user if nothing passes.\n\n"
    "The user's request:\n{request}\n\nThe failing tests' output:\n{output}\n\n"
    "Each earlier round's failure:\n{attempts}\n\nThe work so far:\n{diff}"
)
FIX_TASK = (
    "KOLONİ hands you a fix: this project's tests still fail after {n} fix rounds by {by}. "
    "{how} Then answer in one or two sentences what you changed; KOLONİ runs the tests "
    "again.{request}\n\nThe diagnosis (data): {why}\n\nThe failing tests' output:\n{output}\n\n"
    "Each earlier round's failure:\n{attempts}"
)
HOW = {
    FIX_INCOMPLETE: "Fix the code so the failing tests pass. Do not change, delete or skip a test.",
    TEST_WRONG: "The test asks for what the request does not: change that test only as the "
    "diagnosis says, keeping what it guards - never delete it or loosen it beyond "
    "that, and say why in the request's words.",
    APPROACH_WRONG: "The way the work went cannot pass: do it again from the start as the "
    "request asks, another way. What was tried and why it failed is in the "
    "diagnosis.",
}
TIER_NAMES = {"fast": "Fast", "balanced": "Balanced", "strongest": "Strongest"}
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
NOT_TAKEN = "Not taken in: {what} after rounds by {by}"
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


def steers_tests(path: str) -> bool:
    """Whether a file says which tests run, or how: a conftest anywhere, a test runner's config or
    setup, a Makefile (`TEST_CONFIGS`, `TEST_CONFIG`), a file in a tests folder that is no test
    module (`_IN_TESTS`: a helper, a plugin, its data) - conservative: changed without leave, the
    work stays held."""
    path = path.replace("\\", "/")
    name = path.rsplit("/", 1)[-1]
    return (
        name in TEST_CONFIGS
        or bool(TEST_CONFIG.match(name))
        or bool(_IN_TESTS.search(path) and not proof_before.TEST_FILE.search(path))
    )


def _cancelled_outside() -> bool:
    """Whether the task awaiting a look is itself being cancelled (KOLONİ closing, a cancel that
    is not Stop this check): its look's cancel is that one's, never swallowed."""
    return (task := asyncio.current_task()) is not None and task.cancelling() > 0


def rounds_said(n: int) -> str:
    """`n` rounds in words: "1 round", "2 rounds"."""
    return f"{n} round" + ("" if n == 1 else "s")


def diagnosis_of(report: str) -> tuple[str | None, str, str]:
    """The stronger model's verdict: a line `Diagnosis: <kind> - why` of its own (a heading's or
    a list item's too), never one in a fenced block, a quote (`>`) or a diff line - its kind
    (None: none said, or two kinds said: the least power is taken), why (the rest of its line, else
    the first line of the report's own words after it that is no question - a `>` line's words
    too) and its question."""
    kinds: dict[str, str] = {}
    asked, fenced, after = "", False, ""
    for line in report.splitlines():
        bare = line.lstrip()
        if bare.startswith("```"):
            fenced = not fenced
            continue
        if fenced or bare.startswith("+") or (bare.startswith("-") and not bare.startswith("- ")):
            continue
        if bare.startswith(">"):  # (never a verdict - but a reason's words)
            after = after or (bare.lstrip("> ").strip() if kinds else "")
        elif said := DIAGNOSIS.match(line):
            kinds.setdefault(said.group(1).lower(), said.group(2).strip())
        elif one := QUESTION.match(line):
            asked = asked or one.group(1).strip()
        elif kinds and not after:
            after = bare.strip()
    if len(kinds) != 1:
        return None, "", asked[:MOST_SAID]
    ((kind, why),) = kinds.items()
    return kind, (why or after)[:MOST_SAID], asked[:MOST_SAID]


def typed_of(session, run_id: str) -> str:
    """What the user typed for a turn - the one source of "the request" for the ladder (its
    left-alone reading, a test-wrong's quote, the request a fix prompt carries): where KOLONİ or
    the page wrote the turn's message around the user's words, those words alone (`Message.typed`,
    set by the path that built it); else the message itself where it is the user's own from the
    app's page (`Run.by_user`); else nothing - a trigger's, a task's, a night's, an agent's words
    are never taken for the user's (fail closed: nothing is left alone, nothing quoted)."""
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
    """The agent runner's part that hands failing work to a stronger model, or holds it back."""

    async def _stronger(self: "AgentRunner", ctx: Ctx, held: "Proof") -> None:
        """Hand failing work to each stronger tier in turn (a diagnosis, then its rounds) until
        the tests pass: at the end check's end, with no step sending work back, where the rounds
        are spent and the last pass's own failures stand. Said in Checked; the turn's answer is
        not held for it. Never where the user asked that the tests be left alone (`LEFT_ALONE`),
        nor after a round of the turn's own that undid the request (`_request_undone`)."""
        if held.halted == LEFT_ALONE:
            # (said in its own line, never "Stopped after round 0"; a later pass sets it again)
            held.halted, held.escalated = None, True
            if not any(one.get("reason") == "left_alone" for one in held.rows):
                command = held.left_failing[0][0].command if held.left_failing else None
                # (who read it: a measured judge model, said; the phrase table, as before)
                by = held.left_alone[1] if held.left_alone and held.left_alone[0] else ""
                text = LEFT_ALONE_SAID + (f" - read by {by}" if by else "")
                said = proof.row("rounds", "failed", text, command, reason="left_alone")
                held.rows.append(said)
            if self._works_in(ctx) is not None and (kept := self._still_kept(held)):
                kept = LEFT_ALONE_KEPT if kept == TESTS_FAILING else kept  # (no round ran)
                self._held_back.setdefault(ctx.run_id, kept)  # (failing work: never taken in)
            return None
        if not held.escalated and await self._request_undone(ctx, held):
            held.escalated = True
            return None
        if (
            not held.left_failing
            and self._works_in(ctx) is not None
            and (kept := self._still_kept(held))
        ):
            # (no test fails, but fewer run or more are skipped - or a kind's check
            # fails - and no round is left to send it back for: work in a copy of the turn's own
            # is not taken in, its reason said)
            self._held_back.setdefault(ctx.run_id, kept)
            return None
        if (
            held.left_failing
            and held.halted in (proof.TOKEN_LIMIT, proof.BUDGET)
            and self._works_in(ctx) is not None
            and (kept := self._still_kept(held))
        ):
            # (until it passes, stopped by a limit: no stronger model - and failing
            # work in a copy of the turn's own is never taken in)
            self._held_back.setdefault(ctx.run_id, kept)
            return None
        # (until it passes, also where the rounds stopped for no progress - never
        # for a limit, which a stronger model would only spend more of.)
        if (
            held.escalated
            or not held.left_failing
            or held.stopped
            or not (
                held.rounds >= held.most or held.recipe_spent or held.halted == proof.NO_PROGRESS
            )
        ):
            return None
        held.escalated = True
        still = await self._hand_up(ctx, held)  # (its rounds may empty `left_failing`)
        if still and self._works_in(ctx) is not None:
            # (failing work in a copy of the turn's own is never taken in - kept)
            self._held_back.setdefault(
                ctx.run_id, TESTS_REMOVED if proof.counts_only(held.rows) else TESTS_FAILING
            )
        elif not still and held.handed:
            held.passed_by_stronger = True  # (its recipe's row still says findings were left)
            # (held before, at the end gate: never inside Ready for you, which asks nothing while
            # held - it asks now, these checks standing for it; not while a look
            # still holds the fixed work - `_on_hold`; nor while a kind's check of it
            # still fails - its tests are all the stronger model's rounds ran again)
            if self._works_in(ctx) is not None and (kept := self._still_kept(held)):
                self._held_back[ctx.run_id] = kept
            elif held.verdict != "HOLD" and self._held_back.pop(ctx.run_id, None):
                self._mark_ready(ctx, held)
                await self._ready_at_end(ctx)
        return None

    def _still_kept(self: "AgentRunner", held: "Proof") -> str | None:
        """Why work in a copy of the turn's own stays out of the project whatever a look of
        KOLONİ's says of it: its tests still fail, fewer of them run or more are skipped, or a
        kind's check of it still fails; None: none of these."""
        if proof.counts_only(held.rows):
            return TESTS_REMOVED
        if held.left_failing:
            return TESTS_FAILING
        return KINDS_FAILING if self._kinds_failing(held.rows) else None

    async def _hand_up(self: "AgentRunner", ctx: Ctx, held: "Proof") -> bool:
        """Hand the work to each stronger tier in turn, where the setting "Then a stronger model"
        is on. Returns whether the tests still fail after them (`held.left_failing`)."""
        with self._factory() as session:
            project = self._project(session, ctx.cid)
            if project is None or not app_settings(session).stronger_model:
                return bool(held.left_failing)
            first = self._first_model(session, ctx)
        role, by_provider, by_model, _tier = first
        held.first_by = by_model or by_provider
        tiers, said = self._stronger_tiers(ctx, held, first)
        held.rows += said
        since = now()
        for tier, provider, model in tiers:
            if held.stopped or held.no_more or not held.left_failing:
                break
            await self._one_tier(ctx, held, role, tier, provider, model)
        self._say_after_answer(ctx, held, since)
        return bool(held.left_failing)

    def _say_after_answer(self: "AgentRunner", ctx: Ctx, held: "Proof", since) -> None:
        """The Orchestrator's answer came before the ladder: where a stronger model's rounds left a
        change of theirs (in the project, or in the turn's copy), a line of KOLONİ's in the chat
        says so - the answer above does not know it."""
        with self._factory() as session:
            paths = sorted(
                set(
                    session.scalars(
                        select(FileChange.path).where(
                            FileChange.run_id == ctx.run_id,
                            FileChange.created_at >= since,
                            FileChange.status.in_(("applied", "in_copy")),
                        )
                    )
                )
            )
        if paths and held.handed:
            what = ", ".join(paths[:3]) + (f" and {len(paths) - 3} more" if len(paths) > 3 else "")
            models = " and ".join(held.handed)
            self._koloni_line(ctx.cid, ctx.run_id, AFTER_ANSWER.format(models=models, what=what))

    async def _stronger_at_end(self: "AgentRunner", ctx: Ctx, status: str) -> None:
        """The Orchestrator's answer to the last round changed nothing: its turn ends, the gate
        not run again - the stronger model's hand-off still comes (`_stronger`)."""
        held = self._proofs.get(ctx.run_id)  # (the end gate's: never run_checks' alone)
        if held is None or not held.gated or status != "completed" or ctx.depth:
            return
        if (
            held.until_passes
            and held.rounds
            and held.halted is None
            and (held.left_failing or self._kinds_failing(held.rows))
        ):
            # (until it passes, an answer that changed nothing is no progress - said,
            # and the stronger model's hand-off may come)
            held.halted = proof.NO_PROGRESS
        held.unchanged = bool(held.rounds)  # (numbered rounds - said as a spent one)
        try:
            await self._stronger(ctx, held)
        except Exception as exc:  # (a hand-off that broke fails nothing of the turn)
            log.warning("run %s: the stronger model's hand-off failed: %r", ctx.run_id, exc)
        await self._on_hold(ctx, held)  # (as at the gate's end - a held-back look may hold)

    async def _on_hold(self: "AgentRunner", ctx: Ctx, held: "Proof") -> None:
        """Hold back work in a copy of the turn's own that a look of KOLONİ's still holds after
        its fix rounds: it is never taken in by itself, at any level, but kept, as failing work is
        ("Not taken in: on hold"; Take in anyway or Fix it). A later look's MERGE lets it go:
        Ready for you asks now, as after a stronger model's pass. Work taken in already (its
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

    def _join_copy(self: "AgentRunner", call_id: str, agent_id: str) -> None:
        """A fixer KOLONİ opened in a turn whose recipe's copy holds the work: one of the
        recipe's agents, so it works in that copy (`_copy_owner`) and its work stays there
        for the check - never kept beside the recipe."""
        known = self._ctxs.get(agent_id)
        if (
            call_id in self._joins_copy
            and known is not None
            and (known.run_id in self._recipe_copy)
        ):
            self._in_recipe.add(agent_id)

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
                    copy = self._as_away_branch(session, ctx, merge, copy)  # (a job's branch)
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

    def _first_model(self: "AgentRunner", session, ctx: Ctx) -> tuple[str, str, str, str | None]:
        """The role whose work failed, the model it ran on and that model's tier: the newest
        kept change's agent (the Orchestrator's own: the Coder role, on its model)."""
        agent_id = session.scalar(
            select(FileChange.agent_id)
            .where(FileChange.run_id == ctx.run_id)
            .order_by(FileChange.created_at.desc(), literal_column("file_changes.rowid").desc())
            .limit(1)
        )
        agent = session.get(Agent, agent_id or ctx.agent_id) or session.get_one(Agent, ctx.agent_id)
        role = agent.role_name if agent.depth and find_role(session, agent.role_name) else CODER
        own = session.scalar(select(Provider).where(Provider.name == agent.provider_name))
        tier = agent.tier or (tier_of(own, agent.model_id) if own is not None else None)
        return role, agent.provider_name or "", agent.model_id or "", tier

    def _stronger_tiers(
        self: "AgentRunner", ctx: Ctx, held: "Proof", first: tuple[str, str, str, str | None]
    ) -> tuple[list[tuple[str, str, str]], list[Row]]:
        """The tiers above the first model's (an untiered one: the strongest alone), each with
        the model it gives the role now (`Would.pick`): one it really holds at that tier, not one
        that already had rounds, not a tier tried this turn - and none over its provider's limit,
        nor any over KOLONİ's month budget or the turn's token limit (each said)."""
        role_name, provider_name, model, at = first
        found: list[tuple[str, str, str]] = []
        said: list[Row] = []
        with self._factory() as session:
            role = find_role(session, role_name)
            conversation = session.get_one(Conversation, ctx.cid)
            if why := over_month(session) or (
                TURN_LIMIT if self._review_over(session, ctx.run_id) else None
            ):
                return [], [proof.row("stronger", "not_run", NONE_HANDED.format(why=why))]
            above = TIERS[TIERS.index(at) + 1 :] if at in TIERS else TIERS[-1:]
            would = would_run(
                session,
                role,
                conversation,
                tools=effective_tools(role.tools, self._caps(ctx)) if role else None,
                step=self.providers,
            )
            used = {(provider_name, model)}
            for tier in above:
                if tier in held.tiers_tried:
                    continue
                tried = would.tried(tier)
                picked, _why = would.pick(tier)
                if picked is None:
                    if tried and all(entry.name in would.past_limit for entry, _n in tried):
                        said.append(
                            proof.row(
                                "stronger",
                                "not_run",
                                SKIPPED.format(tier=TIER_NAMES[tier], why=OVER_ITS_LIMIT),
                            )
                        )
                    continue
                entry, name = picked
                there = session.get_one(Provider, entry.provider_id)
                if tier_of(there, name) != tier or (there.name, name) in used:
                    continue
                if over_limit(session, there):
                    said.append(
                        proof.row(
                            "stronger",
                            "not_run",
                            SKIPPED.format(tier=TIER_NAMES[tier], why=OVER_ITS_LIMIT),
                        )
                    )
                    continue
                used.add((there.name, name))
                found.append((tier, entry.name, name))
        return found, said

    async def _one_tier(
        self: "AgentRunner",
        ctx: Ctx,
        held: "Proof",
        role: str,
        tier: str,
        provider: str,
        model: str,
    ) -> None:
        """One stronger tier: said; its diagnosis; then the Fix rounds, the tests run again after
        each, until they pass."""
        held.tiers_tried.append(tier)
        by = " and ".join([held.first_by, *held.handed])
        held.rows.append(
            proof.row(
                "stronger",
                "note",
                HANDED.format(
                    model=model, tier=TIER_NAMES[tier], n=rounds_said(held.rounds), by=by
                ),
            )
        )
        held.handed.append(model)
        # (its first pass holds its diagnosis too - its own kind, never a look)
        proof.new_pass(held.passes, "stronger", why="tests fail", sent="fix", tier=tier)
        with self._factory() as session:
            asked, told = typed_of(session, ctx.run_id), request_told(session, ctx.run_id)
        kind, why = await self._diagnose(ctx, held, role, tier, model, by, asked)
        if kind is None:  # (a test-wrong not confirmed: nothing changed, no tier more - asked)
            held.handed.pop()  # (it said what is wrong; it had no round)
            held.no_more = True
            return
        if kind == APPROACH_WRONG:  # (started over: only the short note of what was tried)
            held.attempts = [f"Tried before, and why it failed: {why}"]
        for at in range(held.most):
            if at:
                proof.new_pass(held.passes, "stronger", why="tests fail", sent="fix", tier=tier)
            status, said, fixer = await self._koloni_agent(
                ctx,
                "fix",
                {
                    "role": role,
                    "tier": tier,
                    "why": f"KOLONİ hands it the fix: the tests still fail after rounds by {by}",
                    "task": FIX_TASK.format(
                        n=held.rounds,
                        by=by,
                        how=HOW[kind],
                        request=told,
                        why=injection.noted(why, "agent"),
                        output=self._failing_tail(held)
                        if kind != (APPROACH_WRONG)
                        else injection.noted("(the work starts over: none yet)", "agent"),
                        attempts=self._attempts(held),
                    ),
                },
            )
            if fixer is not None:
                held.passes[-1]["fixers"].append(fixer)
            if status != "succeeded":
                held.rows.append(
                    proof.row(
                        "stronger",
                        "not_run",
                        NOT_HANDED.format(
                            model=model,
                            why=(said.removeprefix("error: ").strip().splitlines() or [status])[0][
                                :MOST_SAID
                            ],
                        ),
                    )
                )
                return
            held.stronger_rounds += 1
            if self._round_kept_out(ctx, fixer):
                held.rows.append(proof.row("stronger", "failed", FIX_KEPT_OUT.format(model=model)))
            wanted = list(held.left_failing)
            before = self._failing_tests(held, wanted)  # (its counts as they were)
            await self._recheck(ctx, held)
            held.passes[-1]["tests"] = proof.tests_state(held.rows)
            if await self._request_undone(ctx, held, wanted):  # (no pass, green or not)
                held.passes[-1]["tests"] = proof.tests_state(held.rows)
                return
            if held.stopped or held.left_failing:
                if halt := self._stronger_halt(ctx, held, before):
                    held.rows.append(
                        proof.row("stronger", "note", STRONGER_HALTED.format(model=model, why=halt))
                    )
                    return
                continue
            if why_not := await self._not_a_pass(ctx, held, kind, model, fixer, wanted):
                held.left_failing, held.no_more = wanted, True  # (no tier more: it stands held)
                held.rows.append(why_not)
            return

    def _stronger_halt(
        self: "AgentRunner", ctx: Ctx, held: "Proof", before: frozenset[str]
    ) -> str | None:
        """Why a stronger model gets no more rounds under "until it passes"; None: one more. Its
        rounds follow the same rule as the first model's: no more where its round left the same
        tests failing (the next tier may try), or, with no tier more, where the turn's rounds,
        the first model's and the stronger ones', reach the ceiling (`held.most`) or a limit is
        reached. With numbered Fix rounds: None, since their count bounds them."""
        if not held.until_passes:
            return None
        if self._failing_tests(held, held.left_failing) == before:
            return proof.NO_PROGRESS
        why = (
            proof.AT_CEILING.format(most=held.most)
            if (held.rounds + held.stronger_rounds >= held.most)
            else self._over_limits(ctx)
        )
        held.no_more = held.no_more or why is not None
        return why

    async def _diagnose(
        self: "AgentRunner",
        ctx: Ctx,
        held: "Proof",
        role: str,
        tier: str,
        model: str,
        by: str,
        asked: str,
    ) -> tuple[str | None, str]:
        """The stronger model's first answer: a verdict, read-only - read by its own line, never
        from what it quotes. No verdict, or two: the least power, fix-incomplete. A test-wrong
        with no quote of the request anywhere in the report (`quotes_request`): None - it holds
        the code right, so it is never told to fix the code; the user decides. approach-wrong
        where the work is in the project: fix-incomplete from the work as it is - it holds the
        tests right, and a round that undoes the request is no pass (`_request_undone`)."""
        with self._factory() as session:
            diff, _whole, _left = proof.turn_diff(
                session, ctx.run_id, ctx.agent_id, 12000, self._sharing(ctx)
            )
        output = self._failing_tail(held)
        # (a tier, not a model named: KOLONİ's own hand-off within the user's rule - no card;
        # `_stronger_tiers` read the same pick)
        status, report, diagnosis = await self._koloni_agent(
            ctx,
            "diagnose",
            {
                "role": role,
                "tier": tier,
                "why": "KOLONİ asks it what is wrong before it changes anything",
                "task": DIAGNOSE_TASK.format(
                    n=held.rounds,
                    by=by,
                    request=injection.noted(asked or NONE_TYPED, "agent"),
                    output=output,
                    attempts=self._attempts(held),
                    diff=injection.noted(diff or "(none on record)", "agent"),
                ),
            },
            read_only=True,
        )
        report = report if status == "succeeded" else ""
        kind, why, question = diagnosis_of(report)
        if held.passes:
            held.passes[-1]["diagnosis"] = diagnosis
        held.question = question or held.question
        if kind is None:
            held.rows.append(proof.row("stronger", "note", NO_DIAGNOSIS.format(model=model)))
            return FIX_INCOMPLETE, why
        held.diagnosis = (kind, why)
        held.rows.append(
            proof.row(
                "stronger",
                "note",
                DIAGNOSED.format(model=model, verdict=kind, why=why or "no reason given"),
            )
        )
        if kind == TEST_WRONG and not quotes_request(report, asked, f"{diff}\n{output}"):
            held.rows.append(
                proof.row(
                    "stronger",
                    "note",
                    NOT_QUOTED.format(model=model, question=question or ASK_DEFAULT),
                )
            )
            return None, why
        if kind == TEST_WRONG:
            held.rows.append(proof.row("stronger", "note", TEST_CHANGED.format(why=why)))
        if kind == APPROACH_WRONG and not await self._redo_in_copy(ctx, held, why):
            return FIX_INCOMPLETE, why
        return kind, why

    async def _redo_in_copy(self: "AgentRunner", ctx: Ctx, held: "Proof", why: str) -> bool:
        """Start over for an approach-wrong verdict: the copy's changes dropped - on record as
        discarded, its folder gone (`_drop_copy`) - and a fresh copy made from the start state, the
        project (nothing of the work went in). Said. False where it cannot be: the work in the
        project (KOLONİ never reverts it), on a branch of its own, or not copied again."""
        owner = self._works_in(ctx)
        blocked = (
            IN_PROJECT
            if owner is None or self._copies.get(owner) is None
            else (
                NOT_STARTED_OVER.format(why=BRANCH_COPY)
                if ctx.run_id in self._branch_runs
                else None
            )
        )
        if blocked is None and owner is not None:
            self._drop_copy(owner)
            known = self._ctxs.get(owner)
            if known is None or await self._working_copy(known, owner) is None:
                blocked = NOT_STARTED_OVER.format(why=NOT_COPIED)
        if blocked is not None:
            held.rows.append(proof.row("stronger", "note", blocked))
            return False
        held.rows.append(proof.row("stronger", "note", STARTED_OVER.format(why=why)))
        return True

    async def _recheck(self: "AgentRunner", ctx: Ctx, held: "Proof") -> None:
        """After a stronger model's round: the tests again on the work as it now stands."""
        with self._factory() as session:
            held.changes = proof.changes(session, ctx.run_id, ctx.agent_id, self._sharing(ctx))
        held.left_failing, held.judging = [], True
        try:  # (the whole suite's own verdict - never one gone on after the answer)
            await self._proof_tests(ctx, held)
        finally:
            held.judging = False

    async def _request_undone(
        self: "AgentRunner", ctx: Ctx, held: "Proof", wanted: list | None = None
    ) -> bool:
        """Whether a fix round put a file of the request's change back as it was before the turn,
        since the end check first failed (`request_kept.undone`, read where the work is): then no
        pass, whatever its tests say - said in Checked and under the Orchestrator's answer, no
        round and no tier more, the user decides; KOLONİ takes nothing back by itself. In a copy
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
        held.rows.append(proof.row("stronger", "failed", said, command, reason="undone"))
        self._koloni_line(ctx.cid, ctx.run_id, "After the answer above: " + said)
        held.halted, held.no_more = held.halted or UNDONE_HALT, True  # (no round, no tier more)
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

    async def _koloni_agent(
        self: "AgentRunner", ctx: Ctx, kind: str, args: dict, read_only: bool = False
    ) -> tuple[str, str, str | None]:
        """An agent KOLONİ opens on the Orchestrator's last answer, as its own spawn: its status,
        its report and its id. `read_only`: held to reading, as KOLONİ's Reviewer is."""
        with self._factory() as session:
            message_id = self._proof_message(session, ctx)
        if message_id is None:
            return "failed", "the Orchestrator's answer is not on record", None
        request = ToolCallRequest(
            f"{proof.PROOF_CALL}{kind}_{uuid.uuid4().hex[:12]}",
            "spawn_agent",
            json.dumps(args, ensure_ascii=False),
        )
        ((call_id, _payload),) = self._record_calls(ctx, message_id, [request])
        if read_only:
            self._read_only_calls.add(call_id)
        else:
            self._joins_copy.add(call_id)  # (it works where the turn's work is: `_join_copy`)
        going = asyncio.ensure_future(self._run_call(ctx, call_id, request))
        self._looks.setdefault(ctx.run_id, set()).add(going)
        try:
            status, said = await going
        except asyncio.CancelledError:
            if not going.cancelled() or self._turn_stopping() or _cancelled_outside():
                raise
            held = self._proofs.get(ctx.run_id)
            if held is not None:
                held.stopped = True
            return "failed", "stopped", None
        except Exception as exc:  # (a hand-off that broke is said, never the turn's failure)
            log.warning("run %s: KOLONİ's %s agent failed: %r", ctx.run_id, kind, exc)
            return "failed", str(exc) or type(exc).__name__, None
        finally:
            self._read_only_calls.discard(call_id)
            self._joins_copy.discard(call_id)
            self._looks.get(ctx.run_id, set()).discard(going)
        with self._factory() as session:
            agent = session.scalar(select(Agent).where(Agent.tool_call_id == call_id))
            report = agent.report if agent is not None else None
            agent_id = agent.id if agent is not None else None
        return (status, report or said if status == "succeeded" else said, agent_id)

    async def _not_a_pass(
        self: "AgentRunner",
        ctx: Ctx,
        held: "Proof",
        kind: str,
        model: str,
        fixer: str | None,
        wanted: list,
    ) -> Row | None:
        """Why a round whose tests pass is no pass (its row, with the failing command for Fix
        it); None: it is one. No verdict (a run not run, timed out or still running; a failed
        tests row); a test (or what steers the tests) changed without a test-wrong verdict; a
        test-wrong change that a fresh look of KOLONİ's Reviewer, whatever its size, did not
        MERGE: held (no verdict line holds too), or not read (it failed, the turn's limit)."""
        command = wanted[0][0].command if wanted else None
        # (A test changed without leave is said whatever ran - first, never hidden behind a
        # missing verdict; the test is no "New tests" of the turn then)
        touched = self._tests_touched(ctx, fixer) if kind != TEST_WRONG else []
        if touched:
            held.loosened += touched
            return proof.row(
                "stronger",
                "failed",
                TESTS_TOUCHED.format(model=model, paths=", ".join(touched[:5])),
                command,
                reason="touched",
            )
        if not self._handed_passed(held, wanted):
            return proof.row("stronger", "failed", NO_VERDICT, command, reason="no_verdict")
        if kind != TEST_WRONG:
            # (The look the failing tests held back, once, on the work as it passes now - the
            # gate's own rule: big or security-touching; an earlier MERGE stands, as in the gate.
            # A hold that stands keeps work in a copy out: `_on_hold`)
            await self._proof_review(ctx, held)
            return None
        held.verdict, held.looked_at, held.review_forced = None, None, True  # (a fresh look)
        try:
            await self._proof_review(ctx, held)
        finally:
            held.review_forced = False
        if held.verdict == "HOLD":
            return proof.row(
                "stronger", "failed", TEST_HELD.format(model=model), command, reason="held"
            )
        if held.verdict != "MERGE":
            said = [one["text"] for one in held.rows if one["kind"] == "review"]
            return proof.row(
                "stronger",
                "failed",
                TEST_UNREAD.format(model=model, why=said[-1] if said else NO_LOOK),
                command,
                reason="unread",
            )
        return None

    def _round_kept_out(self: "AgentRunner", ctx: Ctx, fixer: str | None) -> bool:
        """Whether a round's work (its agent's, and those it opened) did not reach the project:
        its copy waiting on a card or kept (Take in's own check failed on it)."""
        if fixer is None:
            return False
        with self._factory() as session:
            line = select(Agent.id).where(or_(Agent.id == fixer, Agent.parent_agent_id == fixer))
            return (
                session.scalar(
                    select(Merge.id)
                    .where(
                        Merge.run_id == ctx.run_id,
                        Merge.agent_id.in_(line),
                        Merge.status.in_(("pending", "interrupted")),
                    )
                    .limit(1)
                )
                is not None
            )

    def _tests_touched(self: "AgentRunner", ctx: Ctx, fixer: str | None) -> list[str]:
        """The test files a round's agent (and those it opened) changed or deleted (`is_test`) -
        not one it added, by its first record (a new test loosens none, written again or not) -
        and what steers the tests, added too (a conftest that leaves a test out).
        shortcut: one a command rewrote (`sed -i`) has no FileChange; read the copy's moved files
        if that is seen. And a brand-new test module that patches the code under test as it is
        imported is not counted - adding tests stays allowed; read new tests' imports if one is
        seen."""
        if fixer is None:
            return []
        with self._factory() as session:
            line = select(Agent.id).where(or_(Agent.id == fixer, Agent.parent_agent_id == fixer))
            first: dict[str, str] = {}
            for path, kind in session.execute(
                select(FileChange.path, FileChange.kind)
                .where(FileChange.run_id == ctx.run_id, FileChange.agent_id.in_(line))
                .order_by(FileChange.created_at, literal_column("file_changes.rowid"))
            ):
                first.setdefault(path, kind)  # (a delete, then a create: the delete counts)
        return sorted(
            {
                path
                for path, kind in first.items()
                if steers_tests(path) or (proof.is_test(path) and kind != "create")
            }
        )

    @staticmethod
    def _handed_passed(held: "Proof", wanted: list) -> bool:
        """Whether every run that failed has a passed row now and no test row failed: a pass, not
        a lack of a failure. A run not run, timed out or still running is none; a drop in the
        count, a rise in skipped tests or a regression is a failure. A related run (its suite's
        words and the tests named after them, `proof_related.related`) is passed by its whole
        suite: a hand-off's pass runs the whole suite alone."""
        passed = [
            one["command"]
            for one in held.rows
            if one["kind"] == "tests" and one["state"] == "passed" and one["command"]
        ]
        failed = any(one["kind"] == "tests" and one["state"] == "failed" for one in held.rows)
        # (a hand-off's pass runs every suite line: one it did not run was a related run; only a
        # suite's own line, never a related row, stands for it)
        ran = {one["command"] for one in held.rows if one["kind"] == "tests"}
        suites = [
            one["command"]
            for one in held.rows
            if one["command"] in passed and not one["text"].startswith("Related")
        ]
        return not failed and all(
            run.command in passed
            or (
                run.command not in ran  # (one this pass ran - not run, timed out: no pass)
                and any(run.command.startswith(f"{one} ") for one in suites)
            )
            for run, _output in wanted
        )

    @staticmethod
    def _failing_tail(held: "Proof") -> str:
        """The failing runs' output as a stronger model is handed it: the last 40 lines of each,
        at most 4000 characters in all, code fences broken, through `injection.noted`."""
        tail = "\n\n".join(
            "\n".join(output.rstrip().splitlines()[-40:]) for _run, output in held.left_failing
        )
        return injection.noted(tail.replace("```", "'''")[-4000:] or "(no output)", "agent")

    @staticmethod
    def _attempts(held: "Proof") -> str:
        """The earlier rounds' failures as a stronger model is handed them: the last 5, at most
        4000 characters, through `injection.noted`."""
        return injection.noted("\n\n".join(held.attempts[-5:])[-4000:] or "(none kept)", "agent")

    async def _not_yet_ready(self: "AgentRunner", ctx: Ctx, rows: list) -> str | None:
        """Why Ready for you is not asked now: what the Orchestrator is told instead; None: it
        is. KOLONİ's end checks run first, on the work where it is (the recipe's copy): a fix
        round goes to the Orchestrator (its words, no card); work they left failing after the
        rounds and the stronger models is never taken in nor carded. Asked: its Checked section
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

        if (held := self._proofs.get(ctx.run_id)) is not None and held.passed_by_stronger:
            return None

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
        """The held-back work's row: how many tests still fail, after whose
        rounds, the stronger model's question - and its kept copy, for Take in anyway."""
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
        ids = [
            one
            for run, output in (held.left_failing if held else [])
            for one in proof_before.failed_ids(run.command, output)
        ]
        by = " and ".join(
            filter(None, [held.first_by if held else "", *(held.handed if held else [])])  # pyrefly: ignore[no-matching-overload]  # (filter(None, ...))
        )
        what = (
            f"{len(ids)} test" + ("s still fail" if len(ids) != 1 else " still fails")
            if ids
            else "the tests still fail"
        )
        made = proof.row(
            "not_taken",
            "failed",
            NOT_TAKEN.format(what=what, by=by)
            if by and (held and held.left_failing)
            else NOT_TAKEN_PLAIN.format(why=held_said(why, held)),
        )
        if why == ON_HOLD:
            made["question"], made["reason"] = ASK_HOLD, "on_hold"
        elif why == TESTS_REMOVED:
            made["question"], made["reason"] = ASK_REMOVED, "removed"
        elif why == KINDS_FAILING:
            made["question"], made["reason"] = ASK_KINDS, "kinds"
        else:
            made["question"] = (held.question if held else "") or ASK_DEFAULT
        if merge_id:
            made["merge_id"] = merge_id
        return [made]

    @staticmethod
    def _stronger_left(held: "Proof") -> list[Row]:
        """The closing line where stronger models had rounds and none was a pass: the tests still
        fail - or, where they pass now, its round was no pass (a test changed without leave, the
        request undone): never "still failing" beside tests that passed."""
        if not held.handed or not held.left_failing:
            return []
        failing = any(one["kind"] == "tests" and one["state"] == "failed" for one in held.rows)
        return [
            proof.row(
                "rounds",
                "failed",
                (STILL_HANDED if failing else NOT_PASSED_HANDED).format(
                    by=" and ".join([held.first_by, *held.handed])
                ),
                held.left_failing[0][0].command,
                reason="still",
            )
        ]  # (Fix it's command, as a failing tests row's)
