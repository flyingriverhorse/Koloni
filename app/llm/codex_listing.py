"""Codex's own two listings of MCP resources, which a Codex session lets through over KOLONİ's MCP
server alone (`let_through`, from `CodexSessionClient.run_session`); every other tool of its own
still ends the session.

Seen 11 Dec 2026 (gpt-6-luna, asked with no tools, scripts/probe_codex_own_tool.py: 4 of 20 asks
stopped): each an mcpToolCall item of server "codex", arguments {}, asking every MCP server Codex
has on - in a session KOLONİ's alone - `resources/list` / `resources/templates/list`, which KOLONİ's
server answers empty (`model_session.LISTED_EMPTY`). Over KOLONİ's server alone such a listing reads
nothing else and changes nothing; `read_mcp_resource` is not one of them.
"""

import asyncio
import logging
import re
from typing import Any

from app.llm.model_cli import CodexCliClient
from app.llm.model_client import OwnStop
from app.llm.model_session import SERVER

log = logging.getLogger(__name__)

# By their exact names.
LISTINGS = frozenset({"list_mcp_resources", "list_mcp_resource_templates"})
ARGUMENTS = frozenset({"server", "cursor"})  # (one server's listing, a page of it)
# One setting of one MCP server on Codex's line (`mcp_servers.<name>.<key>=<value>`).
MCP_SETTING = re.compile(r"mcp_servers\.([A-Za-z0-9_-]+)\.(.+)", re.S)


def a_listing(item: dict) -> bool:
    """Whether an item of Codex's own (as `_as_exec` hands it on) is exactly one of `LISTINGS`,
    Codex's own, of no server named but KOLONİ's."""
    arguments = item.get("arguments")
    return (
        item.get("type") == "mcp_tool_call"
        and item.get("server") == "codex"
        and item.get("tool") in LISTINGS
        and isinstance(arguments, dict)
        and set(arguments) <= ARGUMENTS
        and arguments.get("server", SERVER) == SERVER
    )


def kolonis_alone(line: list[str], theirs: list[str]) -> bool:
    """Whether KOLONİ's is the only MCP server Codex's `line` leaves on: of every other server -
    each of `theirs` (its user's Codex config) and any the line names - the line says
    `enabled=false` and nothing else, and it says nothing of MCP servers in any other form."""
    said: dict[str, set[str]] = {name: set() for name in theirs if name != SERVER}
    for one in line:
        if not one.startswith("mcp_servers"):
            continue
        found = MCP_SETTING.fullmatch(one)
        if found is None:
            return False  # (a whole table, a quoted name: not read here, so not alone)
        if found[1] != SERVER:
            said.setdefault(found[1], set()).add(found[2])
    return all(one == {"enabled=false"} for one in said.values())


async def let_through(client: Any, item: dict, line: list[str]) -> bool:
    """Whether a tool of its own that ran in `client`'s Codex session is one of its listings over
    KOLONİ's MCP server alone - logged so (its item is in the raw stream): on its line as sent
    (`line`, `_native_arguments`), every server of its user's Codex config - read again now: one
    added since is not on it - switched off, KOLONİ's alone on.
    shortcut: a server Codex takes from elsewhere (a profile not chosen; a project's .codex - its
    folder is KOLONİ's empty one; apps and plugins are off) is not seen here; it would be listed."""
    if not a_listing(item):
        return False
    reader = CodexCliClient(env=client._env, server=client.server)
    try:
        theirs = await asyncio.to_thread(reader._own_mcp_servers)
    except OwnStop:  # (its config unreadable, or a server it cannot switch off)
        return False
    if not kolonis_alone(line, theirs):
        return False
    log.info("%s as a session: its own %s let through", client.label, item["tool"])
    return True
