"""Signs of being stuck, counted from an agent's own tool calls in its turn - no model.
Two things are counted, each for one call (the tool and its arguments, in a fixed order):
the call failing the same way (a failed call, or a command that exited other than 0), and
a reading call returning the same. What differs every time in an error does not tell two
failures apart: a clock time, a duration, a process number (`_NOISE`); every other digit
does - another test, another count, another exit code is another failure. A change of the
agent's own that went on record (0.1.11: not a sibling's), a command of the agent's that
succeeded, a sub-agent opened or a message sent starts every count again: something moved, and
trying again is a new try. What is counted is a fact, said as one; nothing here judges. An
agent going round in circles (`going_round`) - every agent since 0.1.11, the Orchestrator,
which counts no steps, and each sub-agent - is told once, then stopped: the same failure
STOP_AT times, or IDLE_STOP calls in a row that each repeat a call with the result it had since
something last moved. For that count less moves (`moved`): a change of its own on record, an
agent opened, a message to one it had not written to of late - not a command that succeeded,
which is judged by what it said like any call."""

import json
import os
import re

SIGN_AT = 3  # the agent, the one who opened it and the user are told from here on
STOP_AT = 5  # the same failure this often: told once, then stopped (`going_round`)
# B-413: an agent's calls in a row that brought nothing new, which stop it -
# twice STOP_AT: it is told of a repeat from SIGN_AT on, and has calls left to change course.
IDLE_STOP = 10
# A message to one of the last this many it wrote to is no move.
RECENT = 3
IDLE = (
    "its last {count} calls each repeated one it had made, with the same result, with no "
    "change of this turn on record and no command of its own succeeding in between."
)
FAILED = "failed {count} times with the same arguments and the same error"
SAME = "returned the same result {count} times with the same arguments"
# 0.1.11: an agent's own message, written again with nothing new between (`Counts.said`).
SAID = "wrote the same message {count} times with nothing new between"
# What a sign that stood before something moved is said with, from then on.
EARLIER = "Earlier in its work: "
# G4.2: edit_file failed this often on one file in the turn, whatever it was given.
EDIT_MISSES = (
    "\n\n[KOLONİ: edit_file failed {count} times on {path} in this turn. Read the "
    "file again with read_file and copy its lines exactly, or write it whole with "
    "write_file.]"
)
# A clock time, a duration (KOLONİ's own "exit code 1 (0.3s)" too) and a process number.
# (A number is tried from its first digit only: tried from each, a long run of digits held the
# loop for seconds - every tool result comes here.)
_NOISE = re.compile(r"(?<!\d)(?:\d+:\d+(?::\d+)?(?:\.\d+)?|\d+(?:\.\d+)?\s*m?s\b)|\bpid \d+")


def _canonical(arguments: str) -> str:
    """A call's arguments as one comparable text: JSON with sorted keys, or the text as it is."""
    try:
        return json.dumps(json.loads(arguments), sort_keys=True, ensure_ascii=False)
    except ValueError:
        return arguments


def same_error(error: str) -> str:
    """An error as it is compared with the one before it."""
    return _NOISE.sub("#", error)


def sign(kind: str, tool: str, count: int) -> dict:
    """The sign of a count that reached `SIGN_AT`: its kind, how often, and what is said of it -
    "same_message" (no `tool`) as its stop says it (`going_round`)."""
    if kind == "same_message":
        return {"kind": kind, "count": count, "text": f"it {SAID.format(count=count)}."}
    said = (FAILED if kind == "same_failure" else SAME).format(count=count)
    return {
        "kind": kind,
        "count": count,
        # Only what the records show: a change made outside KOLONİ is not seen.
        "text": f"{tool} {said}, with no change of this turn on record and no command of "
        "its own succeeding in between.",
    }


def stopped(text: str) -> str:
    """Why the work of an agent in a turn nobody watches ended."""
    return f"stopped: {text} Nobody watches this turn, so this agent's work ends here."


CIRCLING = "stopped going round in circles: "


def circling(text: str) -> str:
    """Why the work of the Orchestrator, which counts no steps, ended."""
    return f"{CIRCLING}{text}"


class Counts:
    """One agent's counts in its turn."""

    def __init__(self) -> None:
        # (kind, tool, arguments) -> (what it said last, how often in a row)
        self._seen: dict[tuple[str, str, str], tuple[str, int]] = {}
        # The sign that stands now: reached, and nothing has moved since.
        self._standing: dict | None = None
        # How the turn's changes stood on record at the last count (the caller's to set).
        self.stamp: tuple | None = None
        # path -> how often edit_file failed on it in the turn
        self._misses: dict[str, int] = {}
        # B-413: (tool, arguments, what it said) of its calls since something last moved, and
        # how many of its calls in a row were one of them; those of the step at hand (a key
        # counts once in one step: a fan-out of the same call is one); whom it wrote to last.
        self._heard: set[tuple[str, str, str]] = set()
        self.idle = 0
        self._step: object = None
        self._in_step: dict[tuple[str, str, str], bool] = {}
        self._wrote_to: list[str] = []
        # The commands (their arguments) that failed and have not passed since.
        self._failing: set[str] = set()
        # 0.1.11: its last message (its words, however spaced) and how often in a row it was
        # written since something moved or a call brought something new (`said`).
        self._said: tuple[str, int] = ("", 0)

    def passed(self, arguments: str, failed: bool) -> bool:
        """A command came back: whether it passed where it had failed before."""
        key = _canonical(arguments)
        if failed:
            self._failing.add(key)
            return False
        if key in self._failing:
            self._failing.discard(key)
            return True
        return False

    def heard(self, tool: str, arguments: str, said: str, step: object = None) -> bool:
        """A call's result: one that repeats a call and its result since something moved adds
        to `idle`; a call already heard in this `step` leaves it as it is; any other sets it back
        to 0. Whether it was new - not heard since something moved; one heard in this `step`
        already says what its first said."""
        key = (tool, _canonical(arguments), same_error(said))
        if step != self._step:
            self._step, self._in_step = step, {}
        if step is not None and key in self._in_step:
            return self._in_step[key]
        new = self._in_step[key] = key not in self._heard
        self.idle = 0 if new else self.idle + 1
        self._said = ("", 0) if new else self._said
        self._heard.add(key)
        return new

    def moved(self) -> None:
        """Something moved: every call is new again."""
        self._heard.clear()
        self.idle = 0
        self._said = ("", 0)

    def said(self, text: str) -> dict | None:
        """The agent's message as it is kept: the same words again (however spaced), with
        nothing new between - nothing moved, no call heard as new - add to its count; another
        message starts a count of its own, and an empty one is not counted. The sign once the
        count reaches `SIGN_AT`, else None."""
        words = " ".join(text.split())
        if not words:
            return None
        last, count = self._said
        count = count + 1 if words == last else 1
        self._said = (words, count)
        if count < SIGN_AT:
            return None
        self._standing = sign("same_message", "", count)
        return self._standing

    def wrote_to(self, arguments: str) -> None:
        """A message sent (message_agent's `arguments`): a move where it went to one not among
        the last RECENT."""
        try:
            name = str(json.loads(arguments).get("to") or "")
        except (ValueError, AttributeError):
            name = ""
        if name not in self._wrote_to:
            self.moved()
        self._wrote_to = [*(one for one in self._wrote_to if one != name), name][-RECENT:]

    def going_round(self, found: dict | None) -> str | None:
        """Why the agent goes round in circles, from the sign its call just reached (`found`) and
        its counts: the same failure STOP_AT times, IDLE_STOP calls in a row that brought
        nothing new since something moved, or its same message STOP_AT times (`said`); None
        where it does not."""
        if found is not None and found["kind"] == "same_failure" and found["count"] >= STOP_AT:
            return found["text"]
        if self.idle >= IDLE_STOP:
            return IDLE.format(count=self.idle)
        count = self._said[1]
        return sign("same_message", "", count)["text"] if count >= STOP_AT else None

    def same_failure(self) -> bool:
        """Whether a call failed the same way STOP_AT times since its count last started."""
        return any(k[0] == "same_failure" and n >= STOP_AT for k, (_s, n) in self._seen.items())

    def missed_edit(self, arguments: str) -> str:
        """An edit_file that failed, counted by its file: from the third, what to do
        instead (EDIT_MISSES); else ""."""
        try:
            path = json.loads(arguments).get("path")
        except (ValueError, AttributeError):
            return ""
        if not isinstance(path, str):
            return ""
        # (one file by any spelling: sub/../a.py, A.PY on Windows)
        key = os.path.normcase(os.path.normpath(path))
        count = self._misses[key] = self._misses.get(key, 0) + 1
        return EDIT_MISSES.format(count=count, path=path) if count >= SIGN_AT else ""

    def changed(self) -> dict | None:
        """Every count starts again. The sign that stood, said as an earlier one; or None."""
        self._seen.clear()
        stood, self._standing = self._standing, None
        return {**stood, "text": EARLIER + stood["text"]} if stood else None

    def failed(self, tool: str, arguments: str, error: str) -> dict | None:
        """Count a failed call (`error` as `same_error` has it); the sign it reaches, or None."""
        return self._count("same_failure", tool, arguments, same_error(error))

    def read(self, tool: str, arguments: str, result: str) -> dict | None:
        """Count a reading call and its `result`; the sign it reaches, or None."""
        return self._count("same_result", tool, arguments, result)

    def _count(self, kind: str, tool: str, arguments: str, said: str) -> dict | None:
        """Count one more of `kind` for a call; the sign once it reaches `SIGN_AT`, else None."""
        key = (kind, tool, _canonical(arguments))
        last, count = self._seen.get(key, (None, 0))
        count = count + 1 if last == said else 1
        self._seen[key] = (said, count)
        if count < SIGN_AT:
            return None
        self._standing = sign(kind, tool, count)
        return self._standing
