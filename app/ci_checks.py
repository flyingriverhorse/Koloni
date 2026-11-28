"""wait_for_ci (0.1.11): the API Orchestrator waits for GitHub's checks of a pull request and is
told what they say - the part KOLONİ cannot run here (e2e, other systems and Python versions, steps
with secrets). KOLONİ itself asks gh every POLL_SECONDS, with no model step between, until no check
is pending or the wait's minutes are over; on red it reads the end of at most MOST_LOGS failed
jobs' logs. gh is started with fixed arguments - a pull request's number, the branch's name git
gave, a job's id read as digits - never a model's words, never through a shell; the turn's Stop
kills it (`_gh`). Everything GitHub says is data: fenced, masked, marked where it reads like orders.
Measured by the main session (gh 2.91.0): `gh pr checks N --json name,state,bucket,workflow,link,
startedAt,completedAt` gives a JSON list, `bucket` one of pass / fail / pending / skipping /
cancel; it exits 8 while a check is pending; "no checks reported on the '<branch>' branch" where
there are none. An Actions job links to `https://github.com/<o>/<r>/actions/runs/<run>/job/<job>`;
others (SonarCloud) elsewhere, with an empty `workflow`.
shortcut: `gh run view --job=<id> --log-failed`'s answer (each line `job<TAB>step<TAB>time line`)
is not measured live; plain lines are read too (`_LOG_LINE` leaves them alone). Measure it once."""

import asyncio
import json
import re
import subprocess
import tempfile
import time
from datetime import datetime
from pathlib import Path

from app import checks_now, failures, git, injection
from app.commands import OutputMask

POLL_SECONDS = 30.0  # between two reads of the checks
MINUTE = 60.0  # (a test makes it short)
MOST_MINUTES = 30  # a call's wait, at most and by default
NONE_SECONDS = 60.0  # right after a push GitHub lists no check yet: "none" only after this
SECONDS = 30.0  # each gh command's own limit
MOST_ROWS = 30  # checks listed, then "+N more"
MOST_LOGS = 2  # failed jobs whose log is read
TAIL_CHARS = 4000  # of a failed job's log
READ_BYTES = 200_000  # of a log's end, before anything reads it
FIELDS = "name,state,bucket,workflow,link,startedAt,completedAt"

GREEN = "CI: green"
RED = "CI: red"
RUNNING = "CI: still running"
NONE = "CI: none"
SHOWN = {
    "pass": "passed",
    "fail": "failed",
    "pending": "running",
    "skipping": "skipped",
    "cancel": "cancelled",
}
COUNTED = ("failed", "cancelled", "running", "passed", "skipped")
FIX = (
    "You may fix what failed and push again - the push goes through the git tool and is asked "
    "about as always - then call wait_for_ci again."
)
NO_PR = (
    "no open pull request of the branch {branch} on {repo}: give its number, or open one (the "
    "git tool's pull_request)"
)
ODD_BRANCH = "the project's branch has a name gh is not given: give the pull request's number"
LOG = "The end of the failed steps' log of row {row} above:"
NO_LOG = "The log of row {row} above could not be read ({why})."

# An Actions job's address, whole: only its job's digits go on to gh.
_JOB = re.compile(
    r"https://github\.com/[A-Za-z0-9._-]+/[A-Za-z0-9._-]+/actions/runs/\d{1,20}/job/(\d{1,20})"
)
_BRANCH = re.compile(r"(?!.*\.\.)[A-Za-z0-9_][\w./-]*")  # (as the git tool's pull_request)
_LOG_LINE = re.compile(r"[^\t\n]*\t[^\t\n]*\t\ufeff?\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?Z ?")
_ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def _masked(text: str) -> str:
    return OutputMask(()).hide(text)


async def _gh(project: Path, *args: str) -> tuple[int, bytes, bytes]:
    """gh with fixed arguments in the project, its git hooks off (`git._gh_env`): its exit code,
    what it wrote and said. Killed, with what it started, at its time limit and at the turn's Stop.
    Refused where it is not installed or does not end in time."""
    command = git.gh()
    if command is None:
        raise git.Refused(git.NO_GH)
    with tempfile.TemporaryDirectory(prefix="no-hooks-") as empty:
        env = await asyncio.to_thread(git._gh_env, project, empty)
        process, job = git._started(
            [*command, *args], project, subprocess.DEVNULL, subprocess.PIPE, "gh", env
        )
        try:
            async with asyncio.timeout(SECONDS):
                out, said = await asyncio.to_thread(process.communicate)
        except TimeoutError:
            raise git.Refused(
                f"gh did not end within {SECONDS:.0f} seconds and was stopped"
            ) from None
        finally:
            if process.poll() is None:  # (its time, or Stop: the thread reading it ends with it)
                git._kill(process, job)
            elif job is not None:
                job.terminate()
    return process.returncode or 0, out, said


def checks(code: int, out: bytes, said: bytes) -> list[dict]:
    """`gh pr checks`' answer, a dict a check - whatever its exit code (8: one is pending); []
    where none is reported. Refused, with why, for anything else."""
    try:
        found = json.loads(out.decode("utf-8", "replace") or "null")
    except ValueError:
        found = None
    if isinstance(found, list):
        return [one for one in found if isinstance(one, dict)]
    if "no checks reported" in said.decode("utf-8", "replace").lower():
        return []
    if code:
        raise git.Refused(f"gh pr checks failed: {_masked(git._text(out, said))[-git.TAIL :]}")
    raise git.Refused("gh pr checks said no JSON")


def _shown(one: dict) -> str:
    """A check's result in words; one gh has no bucket for counts as running (not green)."""
    return SHOWN.get(str(one.get("bucket")), "running")


def verdict(rows: list[dict]) -> str:
    """The first line: none, still running (one is), red (one failed or was cancelled), green."""
    shown = {_shown(one) for one in rows}
    if not rows:
        return NONE
    if "running" in shown:
        return RUNNING
    return RED if shown & {"failed", "cancelled"} else GREEN


def ordered(rows: list[dict]) -> list[dict]:
    """Failed and cancelled first, then running, then the rest - each in gh's order."""
    return sorted(rows, key=lambda one: COUNTED.index(_shown(one)))


def _one(text: object, most: int = 120) -> str:
    said = " ".join(str(text or "").split())
    return said if len(said) <= most else said[: most - 1] + "…"


def _when(text: object) -> datetime | None:
    try:
        when = datetime.fromisoformat(str(text))
    except ValueError:
        return None
    return when if when.year > 1 else None  # (a check not ended: 0001-01-01)


def _took(one: dict) -> str:
    """How long a check ran, where both its times are known; "" where not."""
    start, end = _when(one.get("startedAt")), _when(one.get("completedAt"))
    if start is None or end is None or end < start:
        return ""
    seconds = int((end - start).total_seconds())
    hours, rest = divmod(seconds, 3600)
    if hours:
        return f"{hours}h {rest // 60}m"
    return f"{rest // 60}m {rest % 60}s" if rest >= 60 else f"{rest}s"


def rows_text(rows: list[dict]) -> list[str]:
    """A line a check (name · workflow · result · duration), at most MOST_ROWS, then the rest's
    count."""
    lines = [
        "- "
        + " · ".join(
            part
            for part in (
                _one(one.get("name")) or "?",
                _one(one.get("workflow")),
                _shown(one),
                _took(one),
            )
            if part
        )
        for one in rows[:MOST_ROWS]
    ]
    return lines + ([f"+{len(rows) - MOST_ROWS} more"] if len(rows) > MOST_ROWS else [])


def jobs(rows: list[dict]) -> list[tuple[int, str]]:
    """The failed Actions jobs whose log is read: each its row's number (1-based, in `rows`' order)
    and its job's id, at most MOST_LOGS, each once."""
    found: list[tuple[int, str]] = []
    for at, one in enumerate(rows[:MOST_ROWS], 1):
        link = _JOB.fullmatch(str(one.get("link") or ""))
        if _shown(one) == "failed" and link and link[1] not in {job for _at, job in found}:
            found.append((at, link[1]))
    return found[:MOST_LOGS]


def log_text(out: bytes) -> str:
    """A failed job's log as the project's tools wrote it: its end, each line's job, step and time
    taken off, its colours too - masked as a command's output is."""
    text = _ANSI.sub("", out[-READ_BYTES:].decode("utf-8", "replace"))
    lines = [
        line[found.end() :] if (found := _LOG_LINE.match(line)) else line
        for line in text.splitlines()
    ]
    return _masked("\n".join(lines))


def _log_said(row: int, log: str | None, why: str) -> str:
    """What KOLONİ read of the failures in one failed job's log, then its words and the log's
    end fenced - or why it could not be read."""
    if log is None:
        return NO_LOG.format(row=row, why=why)
    tail = log[-TAIL_CHARS:].replace("```", "'''")
    note = f"{injection.NOTE}\n" if injection.scan(tail, "agent") else ""
    read = failures.said([("", log)])
    return f"{read}{LOG.format(row=row)}\n```\n{note}{tail}\n```"


def answer(
    said: str, number: int, repo: str, rows: list[dict], logs: list[tuple[int, str | None, str]]
) -> str:
    """What the Orchestrator is told: KOLONİ's first line and counts, the checks fenced as data,
    each failed job's log read (`_log_said`), and on red that it may fix and push again."""
    counts = [_shown(one) for one in rows]
    counted = ", ".join(f"{counts.count(word)} {word}" for word in COUNTED if word in counts)
    head = f"{said} - pull request #{number} of {repo}" + (f": {counted}." if counted else ".")
    if not rows:
        return f"{head}\nGitHub reports no check for it."
    data = "\n".join(rows_text(rows)).replace("```", "'''")
    parts = [head, injection.noted(f"{checks_now.DATA}\n```\n{data}\n```", "agent")]
    parts += [_log_said(row, log, why) for row, log, why in logs]
    if said == RED:
        parts.append(FIX)
    return "\n".join(parts)


async def _of_branch(project: Path, repo: str) -> int:
    """The number of the open pull request of the branch the project is on (gh may name a closed
    or merged one of it: not taken). Refused, with why."""
    branch = (await asyncio.to_thread(git.target, project))["branch"]
    if not _BRANCH.fullmatch(branch):
        raise git.Refused(ODD_BRANCH)
    code, out, _said = await _gh(
        project, "pr", "view", branch, f"--repo={repo}", "--json=number,state"
    )
    try:
        found = json.loads(out.decode("utf-8", "replace")) if code == 0 else None
    except ValueError:
        found = None
    is_open = isinstance(found, dict) and found.get("state") == "OPEN"
    number = found.get("number") if is_open and isinstance(found, dict) else None
    if type(number) is not int:
        raise git.Refused(NO_PR.format(branch=branch, repo=repo))
    return number


async def waited(project: Path, number: int | None, minutes: int) -> str:
    """wait_for_ci's answer: the pull request `number` (None: the branch's) of the project's GitHub
    repository read until no check of it is pending, or for `minutes` at most. Refused, with why:
    gh not installed or logged in, origin not GitHub's repository, no pull request, gh failed.
    shortcut: a read that fails during the wait ends it with why; read on past one if gh is seen to
    fail now and then."""
    repo, why = await asyncio.to_thread(git.pr_ready, project)
    if repo is None:
        raise git.Refused(why or git.NO_ANSWER)
    if number is None:
        number = await _of_branch(project, repo)
    began = time.monotonic()
    until = began + minutes * MINUTE
    while True:
        rows = checks(
            *await _gh(project, "pr", "checks", str(number), f"--repo={repo}", f"--json={FIELDS}")
        )
        said = verdict(rows)
        early = not rows and time.monotonic() - began < NONE_SECONDS
        left = until - time.monotonic()
        if (said != RUNNING and not early) or left <= 0:
            break
        await asyncio.sleep(min(POLL_SECONDS, left))
    rows = ordered(rows)
    logs: list[tuple[int, str | None, str]] = []
    for row, job in jobs(rows) if said == RED else []:
        try:
            code, out, _gh_said = await _gh(
                project, "run", "view", f"--job={job}", "--log-failed", f"--repo={repo}"
            )
        except git.Refused as refused:
            logs.append((row, None, str(refused)))
            continue
        logs.append((row, log_text(out), "") if code == 0 else (row, None, "gh run view failed"))
    return answer(said, number, repo, rows, logs)
