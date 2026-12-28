"""The files a line deletes that the agents of its chat wrote themselves, told to the judge
(`RiskJudgeMixin._risk_judging`): it reads an agent's last few steps alone, and took a page the
agent had written for a look for the user's own. Told only where the record leaves no doubt (a
fact that is wrong would let the user's work go); else the judge decides as before."""

import re
import stat
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.db.models import FileChange, Message, Run, ToolCall
from app.db.work_words import sent_into_work
from app.shell.commands import only_reads
from app.toolbox.tools import WRITE_TOOLS
from app.workspace import MAX_WRITE_BYTES, sha256_text

if TYPE_CHECKING:
    from app.agent.ctx import Ctx

MADE = (
    "KOLONİ's record: an agent of this chat wrote these files whole since the user's last message, "
    "and they hold what it wrote and nothing else: {names}."
)
MOST_FILES = 10
# A name as it is written and as it is read: no wildcard, variable or sign a shell takes out, and
# none that is shown otherwise than it is (a line separator, a combining mark).
_PLAIN = r"\w./\\-"
_FILE = rf"(?:'[ {_PLAIN}]+'|\"[ {_PLAIN}]+\"|[{_PLAIN}]+)"
_FLAG = r"(?:-(?:ErrorAction|EA)\s+\w+|-Confirm:\$false|--|-[A-Za-z]+)"
_DELETES = re.compile(r"\s*(rm|del|erase|ri|remove-item)(?![\w-])", re.I)
# (each word taken one way only, `(?>`: a long line that fits none is not tried in every way)
_PLAINLY = re.compile(
    r"\s*(?:rm|del|erase|ri|remove-item)"
    rf"((?>\s+{_FLAG}(?!\S)|\s+{_FILE}(?:\s*,\s*{_FILE})*(?!\S))++)\s*",
    re.I,
)
_ENDS = re.compile(r"[;\r\n]|&&|\|\|")  # (a bare \r ends a line too, to PowerShell)
MOST_LINE = 2000  # (characters: a longer line is not read, it would hold the app up)


def deleted(line: str, cwd: str) -> list[str]:
    """The files `line` deletes, as the project names them: where each delete on it names whole,
    plain files, and nothing before one does more than read (`cd x`, `mv drafts/* .`: another file
    by then). None where any does not."""
    parts = _ENDS.split(line) if len(line) <= MOST_LINE else []
    while parts and not _DELETES.match(parts[-1]):
        parts.pop()
    found: list[str] = []
    for part in parts:
        if not (deletes := _DELETES.match(part)):
            if part.strip() and not only_reads(part):
                return []
            continue
        # (a sign that only looks like a space may be a part of a name)
        odd = any(one.isspace() and one not in " \t\r" for one in part)
        if odd or not (plainly := _PLAINLY.fullmatch(part)):
            return []
        # (a flag's word is no file, a file named like a flag none a delete takes)
        names = re.sub(rf"(?<!\S){_FLAG}(?!\S)", " ", plainly[1])
        for name in (one.strip("'\"") for one in re.findall(_FILE, names)):
            # (`\\` is a folder's sign to PowerShell and cmd; bash, which has rm, takes it out)
            if "\\" in name and deletes[1].lower() == "rm":
                return []
            path = name.replace("\\", "/").removeprefix("./")
            if path.startswith("/") or ".." in path.split("/"):
                return []
            found.append(path if cwd in ("", ".") else f"{cwd.strip('/')}/{path}")
    return list(dict.fromkeys(found)) if len(found) <= MOST_FILES else []


def on_record(session: Session, ctx: "Ctx", files: list[str], in_copy: bool) -> dict[str, str]:
    """`files`, each with the digest of what it holds by the record, where it holds of all of them
    that KOLONİ's file tools alone wrote them since the user's last word: made new, and each change
    of what the one before left (else somebody else wrote in between). What this agent wrote where
    it works; in the project also what came in with a branch. Not another agent's "applied": a
    Take in from a copy of files writes its rows' "before" anew (`_apply_text`).
    shortcut: a file a CLI's own tool or a command made is not told of."""
    if not files:
        return {}
    said = (
        select(func.max(Message.created_at))
        .join(Run, Run.id == Message.run_id)
        .where(
            Message.conversation_id == ctx.cid,
            Message.role == "user",
            Message.agent_id.is_(None),
            or_(Run.by_user, sent_into_work()),
        )
    )
    mine = FileChange.agent_id == ctx.agent_id
    here = (
        mine & (FileChange.status == "in_copy")
        if in_copy
        else mine & (FileChange.status == "applied") | (FileChange.status == "merged")
    )
    rows = session.execute(
        select(
            FileChange.path,
            FileChange.kind,
            FileChange.before_sha,
            FileChange.after_sha,
            FileChange.origin,
            FileChange.created_at,
            ToolCall.name,
        )
        .join(Run, Run.id == FileChange.run_id)
        .outerjoin(ToolCall, ToolCall.id == FileChange.tool_call_id)
        .where(Run.conversation_id == ctx.cid, FileChange.path.in_(files), here)
        .order_by(FileChange.created_at)
    ).all()
    last, holds = session.scalar(said), dict[str, str | None]()
    for path, kind, before, after, origin, at, tool in rows:
        new = kind == "create" and before is None  # (also one deleted since and made again)
        ours = origin == "koloni" and tool in WRITE_TOOLS and last is not None and at >= last
        holds[path] = after if ours and (new or before and holds.get(path) == before) else None
    kept = {path: digest for path, digest in holds.items() if digest}
    return kept if len(kept) == len(files) else {}


def stand(root: Path, made: dict[str, str]) -> bool:
    """Whether each of `made` is there, by no link, with what the record says it holds.
    shortcut: looked at before and after the judge's answer, not in the moment between that and
    the run (as any delete the judge lets go) - hold `command_runner._gate_open` to it if met."""
    for path, digest in made.items():
        file = root / path
        try:
            if file.resolve() != root.resolve() / path or not stat.S_ISREG(file.lstat().st_mode):
                return False
            with file.open("rb") as held:
                data = held.read(MAX_WRITE_BYTES + 1)
            text = data.decode()
        except (OSError, ValueError, RuntimeError):  # (the last: a ring of links, before 3.13)
            return False
        # (git may have written its line ends anew as the branch came in)
        if digest not in (sha256_text(text), sha256_text(text.replace("\r\n", "\n"))):
            return False
    return True
