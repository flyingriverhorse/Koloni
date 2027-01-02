"""Whether what a CLI left running in the background is at work, as measured here."""

import os
import subprocess
import time
from pathlib import Path

from app.executors.winjob import Job
from app.llm.claude_shells import printed_more

# What uses this part of one processor core is at work. Measured idle on Windows (2 Jan 2027):
# Claude Code 0.3 %, Vite's server 0 %, uvicorn --reload 0.2 %; a training, a build or a test run
# uses most of a core. Well above the first, so that the CLI's own use need not be told apart.
BUSY = 0.1


def tree_seconds(pid: int, listed: str) -> float:
    """The processor time of a process and all it started, in `ps`'s list of them: lines of
    "pid ppid time", the time [days-]hours:minutes:seconds on Linux, minutes:seconds on macOS."""
    below: dict[int, list[int]] = {}
    spent: dict[int, float] = {}
    for line in listed.splitlines()[1:]:
        one, above, used = line.split()
        days, _, clock = used.rpartition("-")
        seconds = 0.0
        for part in clock.split(":"):
            seconds = seconds * 60 + float(part)
        spent[int(one)] = seconds + int(days or 0) * 86400
        below.setdefault(int(above), []).append(int(one))
    tree = [pid]
    for one in tree:
        tree += below.get(one, [])
    return sum(spent.get(one, 0) for one in tree)


class AtWork:
    """Whether what a CLI left in the background is at work: a file it prints to grew, or the CLI
    and all it started used `BUSY` of a processor core since the last look, `every` seconds ago.
    shortcut: work done elsewhere (a container, another machine) or only waited for uses none here,
    and is silence; where there is no `ps`, so is every command that does not print."""

    def __init__(self, pid: int, job: Job | None, every: float) -> None:
        self._pid, self._job, self._every = pid, job, every
        self._last: tuple[float, float] | None = None

    def _seconds(self) -> float:
        if self._job:
            return self._job.seconds()
        try:
            # (S: with what a process's own ended children used)
            listed = subprocess.run(
                ["ps", "axSo", "pid,ppid,time"],
                capture_output=True,
                text=True,
                timeout=10,
                env={**os.environ, "LC_ALL": "C"},
            )
            return tree_seconds(self._pid, listed.stdout)
        except (OSError, subprocess.SubprocessError, ValueError):
            return 0.0

    def __call__(self, files: dict[Path, int]) -> bool:
        grew, at = printed_more(files), time.monotonic()
        if self._last and at - self._last[0] < self._every:
            return grew
        before, self._last = self._last, (at, self._seconds())
        return grew or (before is not None and self._last[1] - before[1] >= BUSY * (at - before[0]))
