"""The clause the Orchestrator's take_in facts say - decided from the level and the same turn or a
later one, never from the words, which are the model's to read - and the fact beside it where the
work's own tests do not vouch for it (0.1.14).

Every Orchestrator takes work in itself, whatever its provider (the owner, 11 Dec 2026: a wrong
take-in shows on its card and Undo takes it out - the model's to decide). Measured with
`scripts/measure_take_in.py` on the texts of `take_in_texts`: Claude Code haiku took nothing in
against a stated wish in two runs of 80 cases; Codex gpt-6-luna sometimes did (a wish KOLONİ had
only noted, a "merge it" inside a quoted block).

The clause (`clause`): its own judgement at Full auto (`MAY_FULL_AUTO`); the user's up-front word
the same turn below it (`MAY_IF_SAID`); a later chat message's release (`MAY_IF_ASKED`) - the same
for red work and green. Tests that do not vouch for the work (failed, not run, stale, a part copy's
root file: `unvouched`) are a fact said beside it (`TESTS_FACT`), never a lock: take_in wants the
Orchestrator's reason for them (the owner, 12 Dec 2026). What closes a card whatever the model
says - a secret, a held file, a pull request's project - is the card's own `why`
(`WAITS_FOR_USER`)."""

from app.agent.take_in_texts import (
    MAY_FULL_AUTO,
    MAY_IF_ASKED,
    MAY_IF_SAID,
    ROOT_OF_PART,
    TESTS_FACT,
    WAITS_FOR_USER,
)

# The suite's switch: True - the Orchestrator takes work in (take_in); False - KOLONİ's own way in
# of 0.1.13, which recipe, To-do, story and ☾ Away turns keep until their slices (`tests/conftest`).
ON = True
# Step 6 (S2a, 12 Dec 2026): True - every agent the Orchestrator opens works on a branch of its own
# (`TakeInMixin._gets_branch`), and where git holds none it changes nothing; False - the plain copy
# of 0.1.13. Off until S2b turns it on with the page's and the e2e specs' branch cards (13 tests of
# 6 specs read the plain copy's card today); on in the modules that prove it.
BRANCH_ALWAYS = False
VOUCHED = ("passed", "none")  # (`waiting.tests_of`'s words where the tests vouch for the work)


def unvouched(tests: str, why: str | None) -> str | None:
    """What a take_in of the piece needs the Orchestrator's reason for - its own tests as
    `waiting.tests_of` says them where they do not vouch for it, or `ROOT_OF_PART` -; None where
    they do."""
    if tests not in VOUCHED:
        return tests
    return ROOT_OF_PART if why == ROOT_OF_PART else None


def clause(level: str, same_turn: bool, tests: str, why: str | None = None) -> str:
    """What the piece's facts say of taking it in - the one place it is decided, so the line and
    the tool never disagree: `WAITS_FOR_USER` where its card is the user's alone (`why`, but a
    part copy's root file); else the level's clause - `MAY_IF_ASKED` for a later turn's piece,
    `MAY_FULL_AUTO` the same turn at Full auto, else `MAY_IF_SAID` with the level's name - and
    `TESTS_FACT` where its tests do not vouch for it (`unvouched`)."""
    if why and why != ROOT_OF_PART:
        return WAITS_FOR_USER
    if not same_turn:
        may = MAY_IF_ASKED
    elif level == "full_auto":
        may = MAY_FULL_AUTO
    else:
        from app.api.conversations import LEVEL_NAMES  # (the page's names; that imports this)

        may = MAY_IF_SAID.format(level=LEVEL_NAMES.get(level, level))
    fact = unvouched(tests, why)
    return f"{may} {TESTS_FACT.format(tests=fact)}" if fact else may
