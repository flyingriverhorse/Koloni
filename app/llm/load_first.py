"""How Claude Code is given KOLONİ's tools: which it has its model see from the start, and none with
its description cut (`UNCUT`).

The few its model sees from the start: Claude Code gives an MCP
server's tools by name alone, behind its own ToolSearch, but those marked so in tools/list (read in
its exe, 26 Dec 2026): these are the ones the user's plain words lead to."""

import os

# (To compare without them: LOADED_FIRST = frozenset().)
LOADED_FIRST = frozenset(
    # (create_role: haiku, asked for "somebody to check this every month", did the round and
    # forgot the role it would have had to search for, 28 Dec 2026)
    {"spawn_agent", "create_role", "try_ways", "agree_first", "ask_user", "take_in", "remember"}
)
MARK = {"_meta": {"anthropic/alwaysLoad": True}}
# Claude Code cuts an MCP tool's description at 4096 characters: spawn_agent's, which names each
# role, may lose its last ones. shortcut: measured on 2.1.358 (26 Dec 2026); an
# older version may not know the variable, and cuts the end as before.
UNCUT = "CLAUDE_CODE_MAX_MCP_DESCRIPTION_LENGTH"
MOST = 50_000  # (characters: more than any of KOLONİ's)


def uncut() -> dict[str, str]:
    """The variable Claude Code is started with, so that it cuts none: a larger number the user has
    set stays."""
    own = os.environ.get(UNCUT, "")
    return {UNCUT: str(max(MOST, int(own) if own.isdecimal() else 0))}


def marked(command: str, tools: list[dict] | None) -> list[dict]:
    """`tools` as the CLI `command`'s tool server is given them: for Claude Code those of
    `LOADED_FIRST` with what tools/list says of them besides (`ToolServer.describe`)."""
    return [
        {**one, "listed": MARK}
        if command == "claude" and one["function"]["name"] in LOADED_FIRST
        else one
        for one in tools or []
    ]
