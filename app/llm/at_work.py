"""Whether what a CLI left running in the background is at work, as measured here."""

import contextlib
import ctypes
import math
import os
import subprocess
import sys
import time
from pathlib import Path

from app.executors.winjob import Job
from app.llm.claude_shells import printed_more

# What uses this part of one processor core is at work. Measured idle on Windows (2 Jan 2027):
# Claude Code 0.3 %, Vite's server 0 %, uvicorn --reload 0.2 %; a training, a build or a test run
# uses most of a core. Well above the first, so that the CLI's own use need not be told apart.
BUSY = 0.1


# A process's parent, and the processor time it and its ended children used, by its id.
Table = dict[int, tuple[int, float]]


def from_proc(stats: dict[int, str], tick: int) -> Table:
    """Linux's /proc/<pid>/stat of each process (its name, in brackets, may hold anything)."""
    table: Table = {}
    for pid, stat in stats.items():
        after = stat.rpartition(")")[2].split()
        table[pid] = int(after[1]), sum(map(int, after[11:15])) / tick
    return table


def from_ps(listed: str) -> Table:
    """macOS's `ps`: lines of "pid ppid minutes:seconds"; one that reads otherwise is left out."""
    table: Table = {}
    for line in listed.splitlines():
        try:
            pid, above, used = line.split()
            minutes, seconds = used.split(":")
            table[int(pid)] = int(above), int(minutes) * 60 + float(seconds)
        except ValueError:
            continue
    return table


class _MachTicks(ctypes.Structure):
    _fields_ = (("numer", ctypes.c_uint32), ("denom", ctypes.c_uint32))


def _with_ended(table: Table) -> Table:
    """macOS's table with what each process's own ended children used: its `ps` has no way to say it
    (-S adds nothing, measured). Of a process of another user it is not told."""
    system, tick = ctypes.CDLL(None), _MachTicks()
    system.mach_timebase_info(ctypes.byref(tick))
    used = (ctypes.c_uint64 * 18)()  # (rusage_info_v1: 12 and 13 are its children's, in ticks)
    whole: Table = {}
    for pid, (above, seconds) in table.items():
        known = system.proc_pid_rusage(pid, 1, ctypes.byref(used)) == 0
        ended = (used[12] + used[13]) * tick.numer / tick.denom / 1e9 if known else 0.0
        whole[pid] = above, seconds + ended
    return whole


def tree_seconds(pid: int, table: Table) -> float | None:
    """The processor time of a process and all it started; None where it is not in the table."""
    if pid not in table:
        return None
    below: dict[int, list[int]] = {}
    for one, (above, _) in table.items():
        below.setdefault(above, []).append(one)
    tree = [pid]
    for one in tree:
        tree += below.pop(one, [])
    return sum(table[one][1] for one in set(tree))


def processes() -> Table:
    """This machine's processes; empty where they cannot be read (and on Windows: `Job.seconds`)."""
    if sys.platform == "linux":
        stats = {}
        for file in Path("/proc").glob("[0-9]*/stat"):
            with contextlib.suppress(OSError):  # (ended meanwhile)
                stats[int(file.parent.name)] = file.read_text(errors="replace")
        return from_proc(stats, os.sysconf("SC_CLK_TCK"))
    if sys.platform != "darwin":
        return {}
    try:
        listed = subprocess.run(
            ["ps", "axo", "pid,ppid,time"],
            capture_output=True,
            text=True,
            timeout=10,
            env={**os.environ, "LC_ALL": "C"},
        )
        return _with_ended(from_ps(listed.stdout))
    except (OSError, subprocess.SubprocessError):
        return {}


class AtWork:
    """Whether what a CLI left in the background is at work: a file it prints to grew, or the CLI
    and all it started used `BUSY` of a processor core since the last look, `every` seconds ago.
    shortcut: work done elsewhere (a container, another machine) or only waited for uses none here,
    and is silence; so is a command that does not print, where the time cannot be read."""

    def __init__(self, pid: int, job: Job | None, every: float) -> None:
        self._pid, self._job, self._every = pid, job, every
        self._next, self._last = 0.0, (0.0, math.inf)  # (the last reading: when, and how much)

    def __call__(self, files: dict[Path, int]) -> bool:
        grew, at = printed_more(files), time.monotonic()
        if at < self._next:
            return grew
        self._next = at + self._every
        # (0 of a whole job: Windows did not say)
        used = self._job.seconds() or None if self._job else tree_seconds(self._pid, processes())
        if used is None:
            return grew
        before, self._last = self._last, (at, used)
        return grew or used - before[1] > BUSY * (at - before[0])
