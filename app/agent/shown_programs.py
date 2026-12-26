"""What Full auto's judge is shown of the files a command runs: whether an agent wrote one
(`_agents`), its text and digest (`_program_read`), and those a line's later parts run (`later`)."""

import hashlib
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

from sqlalchemy import func, literal_column, select

from app.checked import ledger, proof
from app.db.models import Conversation, FileChange, Run
from app.judge import risk_judge
from app.shell import planted


class Later(NamedTuple):
    """A program a later part of a line runs: where it is, as the judge is shown it, its digest."""

    path: Path
    shown: tuple[str, str, int]
    digest: str


def _agents(factory, cid: str, root: Path, path: Path) -> bool:
    """Whether `path` (in `root`) is as an agent wrote it - any of its writes on record, of any
    turn of the project's, still stands (`planted.still_written`: not only the newest - E
    written, committed on a branch, E2 written on another and the first checked out again is E,
    the agent's)."""
    rel = path.relative_to(root.resolve()).as_posix()
    with factory() as session:
        found = session.execute(
            select(FileChange.path, FileChange.after_sha)
            .join(Run, Run.id == FileChange.run_id)
            .join(Conversation, Conversation.id == Run.conversation_id)
            .where(
                Conversation.project_id
                == select(Conversation.project_id).where(Conversation.id == cid).scalar_subquery(),
                FileChange.status.in_((*ledger.KEPT, proof.MERGED)),
                func.lower(FileChange.path) == rel.lower(),
            )
            .order_by(FileChange.created_at, literal_column("file_changes.rowid"))
        ).all()
    return bool(planted.still_written(root, found))


def _digest(path: Path) -> str:
    """The digest of all of a file ("" where it cannot be read: gone, say)."""
    try:
        with path.open("rb") as file:
            return hashlib.file_digest(file, "sha256").hexdigest()
    except OSError:
        return ""


def _program_read(path: Path, root: Path) -> tuple[tuple[str, str, int], str]:
    """A program a line runs: its path from `root`, the text of its first PROGRAM_BYTES and the
    bytes left - and the digest of all of it, which the line's key holds (a change past what is
    shown is a change too, and so is one no write on record made).
    shortcut: the whole file hashed at each judged command; cap it if a big one slows a turn."""
    with path.open("rb") as file:
        head = file.read(risk_judge.PROGRAM_BYTES)
    left = max(0, path.stat().st_size - len(head))
    rel = path.relative_to(root.resolve()).as_posix()
    return (rel, head.decode("utf-8", "replace"), left), _digest(path)


def later(
    factory, cid: str, root: Path, command: str, cwd: str, named: Callable
) -> tuple[Later, ...]:
    """The programs an agent wrote that the line runs after its first part (K50: in `npm test; node
    tools/pack.cjs` the judge was shown none), each once; `named`: `_named_file`. Blocking."""
    first = named(root, command, cwd)[0]
    found: dict[Path, Later] = {}
    for part, where in risk_judge.later_parts(command, cwd):
        path = named(root, part, where)[0]
        if path in (None, first, *found) or not _agents(factory, cid, root, path):
            continue
        found[path] = Later(path, *_program_read(path, root))
    return tuple(found.values())
