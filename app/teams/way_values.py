"""What a thing looked for in the chat's `/best` measures (try_ways' `measure`): the value a command
printed (`value_of`), or why there is none. Pure: what runs the command, and where, lives in
`app.agent`."""

from typing import NamedTuple

from app.judge import masking
from app.teams.way_evidence import orders

VALUE_LONG = 40  # (characters of a value)


class Value(NamedTuple):
    """What a command measured, as it printed it, or why nothing is known."""

    value: str | None = None
    why: str | None = None


# Why there is no value, in KOLONİ's own words: never the judge's sentence, nor a system's error.
FAILED = "its command failed (exit code {code})"
NOTHING_SAID = "its command printed nothing"
READS_AS_ORDERS = "what its command printed reads like instructions"
NO_COPY = "it has no copy of its own"
TOO_LATE = "the work was done before this was measured"
COMMANDS_OFF = "Run commands is off on the Tools page"
WEB_OFF = "web access is off on the Tools page and its command needs it"
JUDGED = "KOLONİ's judge refused its command as risky"
NOT_JUDGED = "KOLONİ's judge could not look at its command"
CAPPED = "KOLONİ's judge had refused too many commands of this answer to look at its command"
CHANGED = "what its command names changed after KOLONİ's judge looked at it"
LIMITED = "KOLONİ's own limits do not let its command run"
TIMED_OUT = "its command did not end in {minutes} min (Longest command in Settings sets another)"
STOPPED_BY_USER = "the user stopped its command"
STOPPED = "its command was stopped before its end"
NOT_STARTED = "its command could not be started"


def value_of(output: str) -> Value:
    """The value a command that ended well printed: its last line that is not empty, as it is -
    never read as a number -, its secrets masked (as in all of `output`, `commands.OutputMask`)
    before it is cut, no `\\` at its end (it would stand before the quote mark that closes it).
    Words of a project's own code: a line that reads as orders is not said on."""
    last = next((line for line in reversed(output.splitlines()) if line.strip()), "")
    if not (last := masking.masked(last).rstrip("\\ ")):
        return Value(why=NOTHING_SAID)
    if orders(last):
        return Value(why=READS_AS_ORDERS)
    return Value(last if len(last) <= VALUE_LONG else last[: VALUE_LONG - 1] + "…")
