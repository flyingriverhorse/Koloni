"""When KOLONİ honours the Orchestrator's take_in, and the clause the work's facts say it with -
decided from the level, the same turn or a later one, and what the work's own tests said; never
from the words, which are the model's to read (0.1.14).

Every Orchestrator takes work in itself, whatever its provider (the owner, 11 Dec 2026: a wrong
take-in shows on its card and Undo takes it out - the model's to decide). Measured with
`scripts/measure_take_in.py` on the texts of `take_in_texts`: Claude Code haiku took nothing in
against a stated wish in two runs of 80 cases; Codex gpt-6-luna sometimes did (a wish KOLONİ had
only noted, a "merge it" inside a quoted block).

The situations (`gate`), each with its measured clause (`ceiling`):
- "A" - its own judgement at Full auto, the work's tests not failed;
- "B" - a later chat message's release (a piece of an earlier turn);
- "C" - the user's up-front word: the same turn below Full auto, or work whose tests failed.
What KOLONİ closes whatever the model says: tests that did not vouch for the work (not run, or
stale: changed since they ran) - as 0.1.13's own take-in held it for the user's card - and a
branch's work after the turn it finished in (`branch`)."""

from app.agent.take_in_texts import (
    MAY_FULL_AUTO,
    MAY_IF_ASKED,
    MAY_IF_SAID,
    MAY_RED_IF_SAID,
    WAITS_FOR_USER,
)

# The suite's switch: True - the Orchestrator takes work in (take_in); False - KOLONİ's own way in
# of 0.1.13, which recipe, To-do, story and ☾ Away turns keep until their slices (`tests/conftest`).
ON = True
VOUCHED = ("passed", "failed", "none")  # (`waiting.tests_of`'s words where the tests said)


def gate(level: str, same_turn: bool, tests: str) -> str:
    """Which situation a take_in of a piece is in: C for red work or the same turn below Full
    auto, A at Full auto (its own judgement - a later turn's piece too), else B (a later turn)."""
    if tests == "failed":
        return "C"
    if level == "full_auto":
        return "A"
    return "C" if same_turn else "B"


def ceiling(level: str, same_turn: bool, tests: str, branch: bool = False) -> tuple[bool, str]:
    """Whether take_in may put the piece in now, and the clause its facts say so with - the one
    place both are decided, so the line and the tool never disagree. Open, as measured: a later
    turn's piece `MAY_IF_ASKED` (`MAY_RED_IF_SAID` where its tests failed); the same turn's at
    Full auto, green, `MAY_FULL_AUTO`; else the user's up-front word: `MAY_RED_IF_SAID` for red
    work, `MAY_IF_SAID` with the level's name. Closed (`WAITS_FOR_USER`): tests that did not
    vouch for it, and a branch's work but in the turn it finished at Full auto (as 0.1.13 merged
    one by itself; else its card's)."""
    needed = gate(level, same_turn, tests)
    if tests not in VOUCHED or branch and not (same_turn and needed == "A"):
        return False, WAITS_FOR_USER
    if not same_turn:  # (red work of an earlier turn: its clause says the tests failed)
        return True, MAY_RED_IF_SAID if tests == "failed" else MAY_IF_ASKED
    if needed == "A":
        return True, MAY_FULL_AUTO
    if tests == "failed":
        return True, MAY_RED_IF_SAID
    from app.api.conversations import LEVEL_NAMES  # (the page's names; that module imports this)

    return True, MAY_IF_SAID.format(level=LEVEL_NAMES.get(level, level))
