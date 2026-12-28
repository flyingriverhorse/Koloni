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
_ENDS = re.compile(r"[;\n]|&&|\|\|")
# A line that goes elsewhere first: where its names lead is not worked out.
_GOES = re.compile(
    r"(?<![\w-])(?:cd|chdir|pushd|popd|sl|set-location|push-location|pop-location)(?![\w-])"
    r"|(?:^|[;\n&|])\s*(?:\.|source)\s",
    re.I,
)


def deleted(line: str, cwd: str) -> list[str]:
    """The files `line` deletes, as the project names them: where each delete on it names whole,
    plain files and nothing else. None where any does not."""
    found: list[str] = []
    if _GOES.search(line):
        return []
    parts = _ENDS.split(line)
    for n, part in enumerate(parts):
        if not (deletes := _DELETES.match(part)):
            continue
        # (a sign that only looks like a space may be a part of a name)
        odd = any(one.isspace() and one not in " \t\r" for one in part)
        if odd or not (plainly := _PLAINLY.fullmatch(part)):
            return []
        # (a flag's word is no file, a file named like a flag none a delete takes)
        names = re.sub(rf"(?<!\S){_FLAG}(?!\S)", " ", plainly[1])
        for name in (one.strip("'\"") for one in re.findall(_FILE, names)):
            # (`\\` is a folder's sign to PowerShell alone: another shell takes it out)
            if "\\" in name and deletes[1].lower() != "remove-item":
                return []
            path = name.replace("\\", "/").removeprefix("./")
            if path.startswith("/") or ".." in path.split("/"):
                return []
            # (`mv notes.md look.html; rm look.html`: another file by then)
            if any(path.rpartition("/")[2] in before for before in parts[:n]):
                return []
            found.append(path if cwd in ("", ".") else f"{cwd.strip('/')}/{path}")
    return list(dict.fromkeys(found)) if len(found) <= MOST_FILES else []


def on_record(session: Session, ctx: "Ctx", files: list[str], in_copy: bool) -> dict[str, str]:
    """`files`, each with the digest of what it holds by the record, where it holds of all of them
    that KOLONİ's file tools alone wrote them since the user's last word: made new, and each change
    of what the one before left (else somebody else wrote in between). In the project, what was
    written there or came in with a branch; in a working copy, what this agent wrote there.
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
    here = (
        (FileChange.status == "in_copy") & (FileChange.agent_id == ctx.agent_id)
        if in_copy
        else FileChange.status.in_(("applied", "merged"))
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
        new = path not in holds and kind == "create" and before is None
        ours = origin == "koloni" and tool in WRITE_TOOLS and last is not None and at >= last
        holds[path] = after if ours and (new or before and holds.get(path) == before) else None
    kept = {path: digest for path, digest in holds.items() if digest}
    return kept if len(kept) == len(files) else {}


def stand(root: Path, made: dict[str, str]) -> bool:
    """Whether each of `made` is there, by no link, with what the record says it holds."""
    for path, digest in made.items():
        file = root / path
        try:
            if file.resolve() != root.resolve() / path or not stat.S_ISREG(file.lstat().st_mode):
                return False
            with file.open("rb") as held:
                data = held.read(MAX_WRITE_BYTES + 1)
            text = data.decode()
        except (OSError, ValueError):
            return False
        # (git may have written its line ends anew as the branch came in)
        if digest not in (sha256_text(text), sha256_text(text.replace("\r\n", "\n"))):
            return False
    return True
