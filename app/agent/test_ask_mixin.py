"""Say what a turn did to its tests. Its Checked section names the tests it added or changed, and
each test it removed (a failed row). Since 0.1.14 no turn is asked for a test at its end: an agent
that writes and runs code is told, with the tests near its change, to add or update one or say why
none fits (`words.NEAR_TESTS`)."""

from typing import TYPE_CHECKING

from app.checked import proof
from app.checked.proof import Change, Row

if TYPE_CHECKING:
    from app.agent import AgentRunner
    from app.agent.proof_mixin import Proof

NAMED = 3  # files named in a line, then "+N more"


def named(paths: list[str]) -> str:
    """The first `NAMED` paths joined by commas, then " +N more" for the rest."""
    more = f" +{len(paths) - NAMED} more" if len(paths) > NAMED else ""
    return ", ".join(paths[:NAMED]) + more


class TestAskMixin:
    """The rows about tests of `AgentRunner`'s Checked section."""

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
        naming them comes first."""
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
        return rows
