"""Files the agents of a chat wrote themselves in the work now going on: what KOLONİ's record holds
of them, told to the judge where a line that harms names one (`RiskJudgeMixin._risk_judging`). It
reads an agent's last few steps alone, and took a page the agent had written for a look, and then
deleted, for the user's own."""

import re
from collections.abc import Mapping
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import FileChange, Run, ToolCall
from app.toolbox.tools import WRITE_TOOLS

MADE = (
    "KOLONİ's record: these files were not there before the user's last message; an agent of this "
    "chat wrote them since, all of what they hold: {names}."
)
# A line that goes elsewhere first: where its names lead is not worked out.
_GOES = re.compile(
    r"(?<![\w-])(?:cd|chdir|pushd|sl|set-location|push-location|git\s+-C)(?![\w-])", re.I
)


def _even(text: str) -> str:
    return text.replace("\r\n", "\n")


def _named(path: str, line: str) -> bool:
    """Whether `line` names `path` whole: not as the end of a longer path, nor a part of a name."""
    return bool(re.search(rf"(?<![\w./*?~$-])(?:\./)?{re.escape(path)}(?![\w/*?~$-]|\.\w)", line))


def written(session: Session, conversation_id: str) -> dict[str, str]:
    """The files made since the user's last message, each with the text KOLONİ's record holds of it.
    shortcut: by KOLONİ's own file tools alone - a file a command or a CLI's own tool made may hold
    what was the user's (`mv`), and one they changed since is left out."""
    asked = select(func.max(Run.created_at)).where(
        Run.conversation_id == conversation_id, Run.woken.is_(False)
    )
    rows = session.execute(
        select(FileChange, ToolCall.name)
        .join(Run, Run.id == FileChange.run_id)
        .outerjoin(ToolCall, ToolCall.id == FileChange.tool_call_id)
        .where(
            Run.conversation_id == conversation_id,
            FileChange.created_at >= asked.scalar_subquery(),
        )
        .order_by(FileChange.created_at)
    )
    made: dict[str, str] = {}
    others: set[str] = set()
    for change, tool in rows:
        if change.kind != "delete" and made.get(change.path) == change.after_content:
            continue  # (the same text again: the branch that brought it into the project)
        ours = change.origin == "koloni" and tool in WRITE_TOOLS and change.status != "rejected"
        if not ours or change.path not in made and change.kind != "create":
            others.add(change.path)
        made[change.path] = change.after_content
    return {path: text for path, text in made.items() if path not in others}


def named_in(line: str, made: Mapping[str, str], root: Path, cwd: str) -> list[str]:
    """Of `made`, the files `line` names that still hold what the agent wrote. Reads files."""
    line = line.replace("\\", "/")
    if _GOES.search(line):
        return []
    here = "" if cwd in ("", ".") else cwd.strip("/") + "/"
    found = []
    for path, text in made.items():
        if not path.startswith(here) or not _named(path[len(here) :], line):
            continue
        file = root / path
        try:
            if file.is_symlink() or file.stat().st_size > 2 * len(text.encode()) + 1:
                continue
            if _even(file.read_bytes().decode()) == _even(text):
                found.append(path)
        except (OSError, ValueError):
            continue
    return found
