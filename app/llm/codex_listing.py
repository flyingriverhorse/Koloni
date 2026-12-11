"""Codex's own two listings of MCP resources, which a Codex session lets through over KOLONİ's MCP
server alone (`Listed.let_through`, from `CodexSessionClient.run_session`) - at most `AT_MOST` in a
session; every other tool of its own, and anything here not understood, still ends the session.

Seen 11 Dec 2026 (gpt-6-luna, asked with no tools, scripts/probe_codex_own_tool.py: 4 of 20 asks
stopped): each an mcpToolCall item of server "codex", arguments {}, asking every MCP server Codex
has on - in a session KOLONİ's alone - `resources/list` / `resources/templates/list`, which KOLONİ's
server answers empty (`model_session.LISTED_EMPTY`). Over KOLONİ's server alone such a listing reads
nothing else and changes nothing; `read_mcp_resource` is not one of them.
"""

import logging
import re
import tomllib
from typing import Any

from app.llm.model_cli import _codex_config
from app.llm.model_session import SERVER

log = logging.getLogger(__name__)

# By their exact names.
LISTINGS = frozenset({"list_mcp_resources", "list_mcp_resource_templates"})
# A session's listings let through; the next ends it, as any tool of its own. Each counts no step
# and is no silence: without a limit a model could list for ever (measured asks listed 1-2 times).
AT_MOST = 3
# Its arguments as measured ({}), or naming KOLONİ's server: an empty list has no next page.
ARGUMENTS = ({}, {"server": SERVER})
# One setting of one MCP server on Codex's line (`mcp_servers.<name>.<key>=<value>`).
MCP_SETTING = re.compile(r"mcp_servers\.([A-Za-z0-9_-]+)\.(.+)", re.S)
KOLONIS_ON = f"mcp_servers.{SERVER}.enabled=true"  # (`CodexNativeClient._native_arguments`)


def a_listing(item: dict) -> bool:
    """Whether an item of Codex's own (as `_as_exec` hands it on) is exactly one of `LISTINGS`,
    Codex's own, with no arguments or KOLONİ's server named."""
    tool = item.get("tool")
    return (
        item.get("type") == "mcp_tool_call"
        and item.get("server") == "codex"
        and isinstance(tool, str)
        and tool in LISTINGS
        and item.get("arguments") in ARGUMENTS
    )


def _nested(document: dict) -> bool:
    """Whether `mcp_servers` is a key anywhere below the top of a parsed TOML document (a
    profile's, say). Walked, not recursed: a document may be nested deep."""
    below: list[object] = list(document.values())
    while below:
        one = below.pop()
        if isinstance(one, dict):
            if "mcp_servers" in one:
                return True
            below.extend(one.values())
        elif isinstance(one, list):
            below.extend(one)
    return False


def theirs(client: Any) -> list[str] | None:
    """The MCP servers of the user's Codex config, as this module reads it; None where it is not
    understood: a config that is there but not a readable file of TOML, `mcp_servers` anything but
    a table of tables of plain names, or an `mcp_servers` key anywhere else. No config: none. On a
    model server of the user's, none (its home is KOLONİ's: `CodexCliClient._own_mcp_servers`).
    shortcut: what Codex may load from places never measured here (another file it reads) is not
    seen; measure one before trusting it."""
    if client.server:
        return []
    config = _codex_config(client._env)
    if not config.exists():
        return []
    if not config.is_file():
        return None
    document = tomllib.loads(config.read_text(encoding="utf-8"))
    servers = document.get("mcp_servers", {})
    if not isinstance(servers, dict) or _nested(document):
        return None
    names = list(servers)
    plain = all(MCP_SETTING.fullmatch(f"mcp_servers.{name}.x") for name in names)
    return names if plain and all(isinstance(one, dict) for one in servers.values()) else None


def kolonis_alone(line: list[str], theirs: list[str] | None) -> bool:
    """Whether KOLONİ's is the only MCP server Codex's `line` leaves on: it switches KOLONİ's on,
    and of every other server - each of `theirs` (its user's Codex config; None: not understood,
    so not alone) and any the line names - it says `enabled=false` and nothing else, and it says
    nothing of MCP servers in any other form."""
    if theirs is None or KOLONIS_ON not in line:
        return False
    said: dict[str, set[str]] = {name: set() for name in theirs if name != SERVER}
    for one in line:
        if "mcp_servers" not in one:
            continue
        found = MCP_SETTING.fullmatch(one)
        if found is None:
            return False  # (a whole table, a quoted name, a profile's: not read here, not alone)
        if found[1] != SERVER:
            said.setdefault(found[1], set()).add(found[2])
    return all(one == {"enabled=false"} for one in said.values())


class Listed:
    """One session's listings: its line as sent (`line`, `_native_arguments`) and how many were
    let through."""

    def __init__(self) -> None:
        self.line: list[str] = []
        self.count = 0

    def let_through(self, client: Any, item: dict) -> bool:
        """Whether a tool of its own that ran in `client`'s Codex session is a listing let through
        - logged so (its item is in the raw stream): one of `a_listing`, under `AT_MOST`, on a
        line that leaves KOLONİ's server alone on with the user's config read again now (one
        added since is not on the line). Anything that goes wrong here is a no."""
        try:
            alone = (
                a_listing(item)
                and self.count < AT_MOST
                and kolonis_alone(self.line, theirs(client))
            )
        except Exception as exc:  # (a config unreadable, nested too deep, ...: not let through)
            log.warning("%s: a listing of its own not let through: %r", client.label, exc)
            return False
        if alone:
            self.count += 1
            log.info("%s as a session: its own %s let through", client.label, item["tool"])
        return alone
