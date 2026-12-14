"""The clause the Orchestrator's take_in facts say - one, at every level and in every turn; the
user's words are the model's to read - and the fact beside it where the work's own tests do not
vouch for it (0.1.14).

Every Orchestrator takes work in itself, whatever its provider (the owner, 11 Dec 2026: a wrong
take-in shows on its card and git's revert takes it out - the model's to decide). Measured with
`scripts/measure_take_in.py` on the earlier texts (11-12 Dec 2026, a clause by level and turn):
Claude Code haiku took nothing in against a stated wish in two runs of 80 cases; Codex gpt-6-luna
sometimes did (a wish KOLONİ had only noted, a "merge it" inside a quoted block). The one clause
(`MAY`) is not measured yet.

The clause (`clause`): its own judgement, unless the user said they want to look first or that it
should not go in yet (`MAY`) - the same for red work and green. Tests that do not vouch for the
work (failed, not run, stale, a part copy's root file: `unvouched`) are a fact said beside it
(`TESTS_FACT`), never a lock: take_in wants the Orchestrator's reason for them (the owner, 12 Dec
2026). What closes a card whatever the model
says - a secret, a held file, a pull request's project - is the card's own `why`
(`WAITS_FOR_USER`)."""

from app.agent.take_in_texts import MAY, ROOT_OF_PART, STEER_MAY, TESTS_FACT, WAITS_FOR_USER

# The suite's switch: True - the Orchestrator takes work in (take_in); False - KOLONİ's own way in
# of 0.1.13, which To-do and story turns keep until their slices (`tests/conftest`).
ON = True
VOUCHED = ("passed", "none")  # (`waiting.tests_of`'s words where the tests vouch for the work)


def unvouched(tests: str, why: str | None) -> str | None:
    """What a take_in of the piece needs the Orchestrator's reason for - its own tests as
    `waiting.tests_of` says them where they do not vouch for it, or `ROOT_OF_PART` -; None where
    they do."""
    if tests not in VOUCHED:
        return tests
    return ROOT_OF_PART if why == ROOT_OF_PART else None


def clause(tests: str, why: str | None = None, steer: str | None = None) -> str:
    """What the piece's facts say of taking it in - the one place it is decided, so the line and
    the tool never disagree: `WAITS_FOR_USER` where its card is the user's alone (`why`, but a
    part copy's root file); else `MAY` - `STEER_MAY` where its only hold is an instruction file
    or a file under .github (`steer`: their paths as said, `waiting.steering`) -, and
    `TESTS_FACT` beside it where its tests do not vouch for it (`unvouched`)."""
    if why and why != ROOT_OF_PART:
        return WAITS_FOR_USER
    may = STEER_MAY.format(files=steer) if steer else MAY
    fact = unvouched(tests, why)
    return f"{may} {TESTS_FACT.format(tests=fact)}" if fact else may
