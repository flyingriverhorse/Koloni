"""shortcut: ☾ Away's parked rows are gone (0.1.14) - nothing parks a card any more, and the
`parked` table is only a record. `git_tool_mixin` (another writer's file now) still imports this:
take it out with that file's next change."""


def said(line: str, cwd: str | None) -> str:
    """Never reached (no command is parked any more): what an agent would be told of one."""
    at = f" in {cwd}" if cwd and cwd != "." else ""
    return f"KOLONİ did not run {line}{at}"
