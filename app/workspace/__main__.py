"""`python -m app.workspace`: a search apart from KOLONİ's process (`Workspace.search`)."""

import json
import sys
from pathlib import Path

from app.workspace import Workspace, WorkspaceError


def _search_apart() -> None:
    """The process a search is made in (`Workspace.search`): what to look for comes in,
    as JSON, and what was found - or why nothing could be - goes out."""
    asked = json.loads(sys.stdin.buffer.read())
    ws = Workspace(
        asked["root"],
        {at: Path(to) for at, to in asked["links"].items()},
        [Path(folder) for folder in asked["also"]],
        judged=asked.get("judged", False),
        wide=asked.get("wide", False),
    )
    try:
        matches, truncated, secrets, big = ws._search_here(
            asked["pattern"], asked["rel"], asked["glob"]
        )
        said: dict = {"matches": matches, "truncated": truncated, "secrets": secrets, "big": big}
    except WorkspaceError as exc:
        said = {"error": str(exc)}
    except OSError as exc:
        said = {"error": f"file system error: {exc.strerror or exc}"}
    sys.stdout.buffer.write(json.dumps(said).encode())


_search_apart()
