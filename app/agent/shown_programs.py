"""What Full auto's judge is shown of the files a command runs: whether an agent wrote one
(`_agents`), its text and digest (`_program_read`), and those a line of several commands names
(`named_in`)."""

import hashlib
import re
from pathlib import Path
from typing import NamedTuple

from sqlalchemy import func, literal_column, select

from app.checked import ledger, proof
from app.db.models import Conversation, FileChange, Run
from app.judge import risk_judge
from app.shell import planted
from app.shell.commands import _PARTS
from app.workspace import is_secret


class Named(NamedTuple):
    """A file of an agent's a line names: where it is, as the judge is shown it, its digest."""

    path: Path
    shown: tuple[str, str, int]
    digest: str


def _writes(factory, cid: str, rel: str | None = None) -> list[tuple[str, str]]:
    """Every write on record of the project's agents (or of `rel` alone), of any answer: its path
    from the root and the digest of what was written."""
    of = [func.lower(FileChange.path) == rel.lower()] if rel is not None else []
    with factory() as session:
        found = session.execute(
            select(FileChange.path, FileChange.after_sha)
            .join(Run, Run.id == FileChange.run_id)
            .join(Conversation, Conversation.id == Run.conversation_id)
            .where(
                Conversation.project_id
                == select(Conversation.project_id).where(Conversation.id == cid).scalar_subquery(),
                FileChange.status.in_((*ledger.KEPT, proof.MERGED)),
                *of,
            )
            .order_by(FileChange.created_at, literal_column("file_changes.rowid"))
        )
        return [(path, digest) for path, digest in found]


def _agents(factory, cid: str, root: Path, path: Path) -> bool:
    """Whether `path` (in `root`) is as an agent wrote it - any of its writes on record, of any
    turn of the project's, still stands (`planted.still_written`: not only the newest - E
    written, committed on a branch, E2 written on another and the first checked out again is E,
    the agent's)."""
    rel = path.relative_to(root.resolve()).as_posix()
    return bool(planted.still_written(root, _writes(factory, cid, rel)))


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


def named_in(
    factory, cid: str, root: Path, line: str, but: Path | None = None
) -> tuple[Named, ...]:
    """The files as an agent wrote them whose name stands in a line of several commands (`but` the
    one known to be run), wherever a `cd` in it may lead: what a shell makes of the line is the
    judge's to read, never worked out here. Of one named like a secret, only its size. Blocking.
    shortcut: a name the line does not spell out (`node pack`, `python -m pack`, `*.cjs`) is not
    found; look at those too if a line is seen to hide a program so."""
    if not _PARTS.search(line):
        return ()
    said, home = re.sub("[\"'`^]", "", line).casefold(), root.resolve()
    stands = [
        (rel, digest)
        for rel, digest in _writes(factory, cid)
        if re.search(rf"(?<![\w.-]){re.escape(Path(rel).name.casefold())}(?![\w-]|\.\w)", said)
    ]
    found: dict[Path, Named] = {}
    for rel in sorted(planted.still_written(root, stands)):
        path = (root / rel).resolve()
        if path == but or path in found or not path.is_relative_to(home):
            continue
        (shown, text, left), digest = _program_read(path, root)
        hidden = is_secret(rel) or is_secret(shown)
        size = left + len(text.encode("utf-8", "replace"))
        found[path] = Named(path, (shown, "", size) if hidden else (shown, text, left), digest)
    return tuple(found.values())
