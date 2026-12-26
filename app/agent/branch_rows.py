"""A branch taken in (`TakeInMixin._branch_in`) brings in what its agents' commands made too: a
file the merge holds that no change record of its line names gets one, as a plain copy's Take in
wrote one for it (B-324). The chat's Changes and a
command's check of what an agent planted go by these records."""

import asyncio
import logging
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import select

from app import git
from app.agent.merge import MOST_BRANCH_DIFFS, _line_on_record
from app.db.models import Agent, FileChange
from app.workspace import MAX_WRITE_BYTES, secret_in_branch, sha256_text
from app.workspace.changes import DELETED_SHA

if TYPE_CHECKING:
    from app.agent import AgentRunner
    from app.agent.ctx import Ctx

log = logging.getLogger(__name__)


def _text(data: bytes | None) -> tuple[bool, str | None]:
    """A side of the file as a record holds it: (whether it can, its text - None for none)."""
    if data is None:
        return True, None
    try:
        return True, data.decode("utf-8")
    except UnicodeDecodeError:
        return False, None


def _sides(
    project: Path, commits: tuple[str, str], path: str, letter: str
) -> tuple[str | None, str | None] | None:
    """What the file held in the first of `commits` and in the second; None where a record
    cannot hold a side (not text, over `MAX_WRITE_BYTES`, or git did not say). For a thread."""
    try:
        before = None if letter == "A" else git.blob_at(project, commits[0], path, MAX_WRITE_BYTES)
        after = None if letter == "D" else git.blob_at(project, commits[1], path, MAX_WRITE_BYTES)
    except git.Refused:
        return None
    if (before is None) != (letter == "A") or (after is None) != (letter == "D"):
        return None  # (there, but not read: too big, or git did not say)
    (fits, was), (fits_too, now) = _text(before), _text(after)
    return (was, now) if fits and fits_too else None


async def written(
    runner: "AgentRunner",
    ctx: "Ctx",
    project: Path,
    commits: tuple[str, str],
    letters: dict[str, str],
) -> None:
    """`_written`, which never fails the merge it follows: the merge commit is made and on its card,
    the records are bookkeeping - one that cannot be written is said in the log, no more."""
    try:
        await _written(runner, ctx, project, commits, letters)
    except Exception:
        log.warning(
            "agent %s: the records of its merge %s not written",
            ctx.agent_id,
            commits[1],
            exc_info=True,
        )


async def _written(
    runner: "AgentRunner",
    ctx: "Ctx",
    project: Path,
    commits: tuple[str, str],
    letters: dict[str, str],
) -> None:
    """A record, as its line's own are before they are closed ("in_copy"), of each file changed
    between `commits` - a merge's parent and it, or, put in with no commit, what the agent began
    from and its branch - (`letters`: path -> git's letter) that none of the line's open records
    names - never of one named as a secret (`secret_in_branch`, as its card names them): its text
    is never on record. shortcut: one a record cannot hold (not text, too big) stays on none, as
    at Take in; and only the first `MOST_BRANCH_DIFFS` of them are read (two git calls each), as
    the card's diffs are - read more if a branch's commands are seen to make more."""
    with runner._factory() as session:
        line = _line_on_record(session, ctx.agent_id)
        named = set(
            session.scalars(
                select(FileChange.path).where(
                    FileChange.agent_id.in_(line), FileChange.status == "in_copy"
                )
            )
        )
    missing = dict(
        [
            (path, one)
            for path, one in letters.items()
            if path not in named and not secret_in_branch(path)
        ][:MOST_BRANCH_DIFFS]
    )
    found = {
        path: await asyncio.to_thread(_sides, project, commits, path, letter)
        for path, letter in missing.items()
    }
    with runner._factory() as session:
        call = session.get_one(Agent, ctx.agent_id).tool_call_id
        for path, sides in found.items():
            if sides is None:
                continue
            was, now = sides
            session.add(
                FileChange(
                    run_id=ctx.run_id,
                    agent_id=ctx.agent_id,
                    tool_call_id=call,
                    path=path,
                    kind="delete" if now is None else "create" if was is None else "modify",
                    before_content=was,
                    after_content=now or "",
                    before_sha=sha256_text(was),
                    after_sha=sha256_text(now) or DELETED_SHA,
                    status="in_copy",
                )
            )
        session.commit()
