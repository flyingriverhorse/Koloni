"""Ask for a test when a turn changed source and added none, and say what came of it.
A turn that changed source and no test is asked, once, for a test - for a bug fix, one that
fails without the fix first - or one line of why none can be written; and its Checked section
names the tests it added, a test it removed, or that line. `TestAskMixin._proof_test_ask` comes
after the project's tests, the review and the live try (only the question for parts with no test
command follows it), so that no check of KOLONİ's own ever waits behind this nudge - an answer to
a nudge with no tool call ends the turn."""

from typing import TYPE_CHECKING

from sqlalchemy import literal_column, select

from app.agent.ctx import Ctx
from app.agent.stronger_mixin import LEFT_ALONE
from app.agent.words import TEST_ASKED
from app.checked import proof, proof_kinds
from app.checked.proof import Change, Row
from app.db.models import Message

if TYPE_CHECKING:
    from app.agent import AgentRunner
    from app.agent.proof_mixin import Proof

NAMED = 3  # files named in a line, then "+N more"
MOST_SAID = 120  # characters of the Orchestrator's line quoted
TEST_OFF = proof_kinds.NOT_CHECKED_KIND.format(kind="a test for the change")


def named(paths: list[str]) -> str:
    """The first `NAMED` paths joined by commas, then " +N more" for the rest."""
    more = f" +{len(paths) - NAMED} more" if len(paths) > NAMED else ""
    return ", ".join(paths[:NAMED]) + more


class TestAskMixin:
    """The test nudge of `AgentRunner`'s end-of-turn gate, and its rows for the Checked section."""

    async def _proof_test_ask(self: "AgentRunner", ctx: Ctx, held: "Proof") -> str | None:
        """The nudge asking for a test, or None when none is due.
        Where the turn changed source in the project and no test (`proof.untested`), the
        Orchestrator is asked once a turn (`asked_test`) - model-side, so after every check of
        KOLONİ's; the nudge is not counted as one of the turn's Fix rounds - where the project
        ticked A test for the change (off unless ticked; `Checks.ask_test`). None where it was
        already asked this turn, the box is off or no changed source lacks a test. Its rows are
        made with the Checked section (`_test_rows`). None where the user asked that the tests be
        left alone and they fail (`LEFT_ALONE`): nothing is changed, they decide."""
        if (
            held.halted == LEFT_ALONE
            or held.asked_test
            or not held.checks.ask_test
            or not (missing := proof.untested(held.changes))
        ):
            return None
        held.asked_test = True
        return TEST_ASKED.format(files=named(missing))

    def _test_rows(
        self: "AgentRunner",
        session,
        run_id: str,
        lead_id: str | None,
        found: list[Change],
        held: "Proof",
    ) -> list[Row]:
        """The Checked rows about tests, from the turn's changes as they stand at its end.
        Each test the turn removed that was there before is a failed row, and so is one a command
        deleted (read off git, in `held.gone_tests`); a removed test on the turn's record also
        has the Reviewer look the change over, however small. If the turn added or changed tests
        (except those in `held.loosened`, tests a stronger model changed without leave) a note
        naming them comes first. Where it was asked and wrote none, a note carries the first line
        of the Orchestrator's last answer - its reason (an answer with no tool call ended the
        turn: no pass after it). Where it would have been asked but the project's box is off, a
        note says it was not."""
        removed = proof.removed_tests(found)
        # (and each a command deleted - on no record, read off git)
        removed += [path for path in held.gone_tests if path not in removed]
        rows = [
            proof.row("test", "failed", proof.TEST_REMOVED.format(path=path)) for path in removed
        ]
        # (a test a stronger model changed without leave is said as no pass)
        if new := [one for one in proof.new_tests(found) if one.path not in held.loosened]:
            return [
                proof.row(
                    "test", "note", proof.NEW_TESTS.format(files=named([one.path for one in new]))
                ),
                *rows,
            ]
        if held.asked_test:
            rows.append(
                proof.row(
                    "test",
                    "note",
                    proof.NO_NEW_TEST.format(line=self._last_line(session, run_id, lead_id)),
                )
            )
        elif "tests" in held.checks.on and not held.checks.ask_test and proof.untested(found):
            # (off unless ticked - said as a kind switched off is)
            rows.append(proof.row("test", "note", TEST_OFF))
        return rows

    @staticmethod
    def _last_line(session, run_id: str, lead_id: str | None) -> str:
        """The first non-empty line of the Orchestrator's last words in the turn, cut to
        `MOST_SAID` characters with a closing "…"; "" where it said nothing."""
        said = (
            session.scalar(
                select(Message.content)
                .where(
                    Message.run_id == run_id,
                    Message.agent_id == lead_id,
                    Message.role == "assistant",
                    Message.content != "",
                )
                .order_by(Message.created_at.desc(), literal_column("messages.rowid").desc())
                .limit(1)
            )
            or ""
        )
        line = next((one.strip() for one in said.splitlines() if one.strip()), "")
        return line if len(line) <= MOST_SAID else line[: MOST_SAID - 1] + "…"
