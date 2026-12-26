"""The few of KOLONİ's tools Claude Code has its model see whole from the start. It gives an MCP
server's tools by name alone, behind its own ToolSearch, but those marked so in tools/list (read in
its exe, 26 Dec 2026): these are the ones the user's plain words lead to."""

# (To compare without them: LOADED_FIRST = frozenset().)
LOADED_FIRST = frozenset(
    {"spawn_agent", "try_ways", "agree_first", "ask_user", "take_in", "remember"}
)
MARK = {"_meta": {"anthropic/alwaysLoad": True}}


def marked(command: str, tools: list[dict] | None) -> list[dict]:
    """`tools` as the CLI `command`'s tool server is given them: for Claude Code those of
    `LOADED_FIRST` with what tools/list says of them besides (`ToolServer.describe`)."""
    return [
        {**one, "listed": MARK}
        if command == "claude" and one["function"]["name"] in LOADED_FIRST
        else one
        for one in tools or []
    ]
