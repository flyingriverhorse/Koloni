"""agy's own tools as KOLONİ knows them: what each does, how it names its files and commands, how it
names a tool of KOLONİ's server, and what KOLONİ is asked about one call of them (`asked_as`)."""

import os
import re
from collections.abc import Collection
from pathlib import Path

from app.llm.model_session import SERVER
from app.workspace import far_or_device

# Its own tools, by what they do (the others only look). 1.6.2's model says it has read_file,
# write_file, edit_file and run_command of these (`edit_file` with "Path", its hook and its stream
# alike: measured, 22 Dec 2026); the others are older versions' and its init's.
AGY_RUNS = ("run_command",)
# Input to a command at work: judged as a command of its own (its "Input").
AGY_INPUT = "send_command_input"
AGY_WRITES = (
    "write_file",
    "edit_file",
    "write_to_file",
    "replace_file_content",
    "multi_replace_file_content",
    "sed_file",
    "notebook_edit",
    "edit_notebook",
)
# Its steps that change nothing and run nothing - a running command's output read, the end
# of its turn: let through, and not stopped at if its hook was not called for them.
AGY_INERT = ("command_status", "finish", "task_boundary")
# Its tools that run code or start agents of its own (its step types, as its binary names them): on
# record as they come, no path of theirs taken for a file it changes.
# Measured on 1.6.2: a sub-agent's own steps each reach the hook, and its stream says none of them,
# nor how `invoke_subagent` or `send_message` ended (`providers.NOT_WATCHED`).
AGY_OTHERS = (
    "invoke_subagent",
    "browser_subagent",
    "define_subagent",
    "manage_subagents",
    "send_message",
    "swarm",
    "schedule",
    "run_workflow",
    "notebook_execution",
    "execute_notebook",
    "run_extension_code",
    "execute_browser_javascript",
    "agency_tool_call",
    "shell_exec",
    "rpc_action",
    "compile",
    "compile_applet",
    "blaze_build_targets",
    "blaze_test_targets",
    "install_applet_dependencies",
    "install_applet_package",
    "deploy_firebase",
    "set_up_firebase",
    "set_up_cloud_sql",
    "cloud_sql_execute_sql",
    "cloud_sql_update_schema",
    "restart_dev_server",
    "git_commit",
)
# Its tools KOLONİ takes away, by what an agent is started without (`run_native`'s `withheld`): its
# web tools and its own sub-agents where the role has no tile for them or the Tools page switched
# them off, the latter where its model is closed to agents too, and all that runs code or starts
# agents where the role runs no commands. (`browser_subagent` opens pages and is an agent: it needs
# the tiles of both.)
# Its hook names its search `search_web` (measured, 1.6.2). shortcut: they hold by these names; its
# init lists the others, its model was offered none of them. Add a name once its hook says one.
AGY_AGENTS = ("invoke_subagent", "browser_subagent", "define_subagent", "swarm")
AGY_WITHHELD = {
    "run": AGY_OTHERS,
    "read_only": AGY_OTHERS,
    "search": ("search_web",),
    "fetch": ("read_url_content", "open_browser_url", "read_browser_page", "browser_subagent"),
    "agents": AGY_AGENTS,
    "spawn": AGY_AGENTS,
}
WITHHELD = {
    "run": "your role runs no commands, and this tool runs code or starts agents",
    "read_only": "your role only reads, and this tool runs code or starts agents",
    "search": "you search no web here: your role has no Search the web tile, or it is switched "
    "off on the Tools page",
    "fetch": "you open no web pages here: your role has no Web requests or Read pages tile, or it "
    "is switched off on the Tools page",
    "agents": "this model is closed to agents, sub-agents of your own among them",
    "spawn": "you open no agents here, none of your own either: your role has no Open sub-agents "
    "tile, or it is switched off on the Tools page",
}
CANNOT_TELL = "KOLONİ cannot tell what this tool would do, so it does not run"
# Where its tools name the file they work on, as measured: write_to_file's "TargetFile"
# (natively, a full path) and view_file's "AbsolutePath"; 1.3.3's hook was told "Path". For a
# tool that was not measured, a parameter named like those, in any case; never what a
# parameter holds (a file's content can be a path).
AGY_PATHS = ("file", "path", "filename", "directory")
WORDS = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z0-9]+")  # the words a parameter's name is made of
# What its tools that only look are asked about as (Claude Code's of the same kind): 1.3.3's
# read_file as measured, the others by the names agy's own documents and stream give them.
AGY_LOOKS = {
    **dict.fromkeys(
        (
            "read_file",
            "view_file",
            "view_file_outline",
            "view_code_item",
            "view_content_chunk",
            "read_notebook",
        ),
        "Read",
    ),
    **dict.fromkeys(("grep_search", "find", "find_by_name", "code_search"), "Grep"),
    **dict.fromkeys(("list_dir", "list_directory"), "LS"),
}
# Its writes that are given the whole of what the file will hold (measured: "Content").
AGY_WHOLE_WRITES = ("write_file", "write_to_file")
# How its hook and its stream may name a tool of KOLONİ's server: one of these, then the tool.
# (Gemini CLI's mcp__<server>__<tool>, and its permission rule's <server>/<tool>: neither was seen
# from agy, whose every call came through `WRAPS` in both, 1.6.2.)
KOLONIS_AS = (f"mcp__{SERVER}__", f"{SERVER}/")
# Its one tool for a tool of any MCP server, and its listings of one.
WRAPS = "call_mcp_tool"
LISTINGS = ("list_resources", "list_tools")
# How they name the server and the tool: ServerName, ToolName and Arguments in the wrapper, in its
# hook and its stream both (measured on 1.6.2, 22 Dec 2026); in any case and however joined. Only
# those keys, each once: any other (a second way of naming a server) leaves the call as it came.
# shortcut: a listing's own keys were not seen; add them here if one is refused in a session.
KEYS = {
    **dict.fromkeys(("server", "servername", "mcpserver", "mcpservername"), "server"),
    **dict.fromkeys(("tool", "toolname", "name", "mcptool", "mcptoolname"), "tool"),
    **dict.fromkeys(("arguments", "args"), "arguments"),
}


def kolonis(name: str, offered: Collection[str]) -> bool:
    """Whether agy names one of KOLONİ's tools it was offered this run (`KOLONIS_AS`): run by
    KOLONİ and held to KOLONİ's rules there, so neither asked about nor on record as agy's own.
    Never a bare name: agy's own write_file is named so. By name only: each such step is
    counted against the calls KOLONİ's server ran (`NOT_KOLONIS`)."""
    return any(name.startswith(lead) and name[len(lead) :] in offered for lead in KOLONIS_AS)


def _parts(args: dict) -> dict[str, object] | None:
    """What a wrapper or a listing was given, by `KEYS`' kinds; None where a key is none of
    them or a kind comes twice."""
    parts: dict[str, object] = {}
    for key, value in args.items():
        kind = KEYS.get(re.sub(r"[^a-z]", "", key.lower()))
        if kind is None or kind in parts:
            return None
        parts[kind] = value
    return parts


def unwrapped(tool: str, args: dict) -> str:
    """The tool name to judge a call by: a tool of KOLONİ's server called through agy's own wrapper
    (`WRAPS`) has its direct-call name - so it is judged the same way (`kolonis`). Any other call
    of the wrapper (another server, no clear name, a key more) is left as it came."""
    parts = _parts(args) if tool == WRAPS else None
    if (
        parts
        and parts.get("server") == SERVER
        and isinstance(inner := parts.get("tool"), str)
        and inner
    ):
        return KOLONIS_AS[0] + inner
    return tool


def own_definition(raw: str, home: Path, offered: Collection[str]) -> bool:
    """Whether agy reads its own definition of a KOLONİ tool offered this run.
    1.4.x reads it before it calls the tool: <tool>.json in .gemini/antigravity-cli/mcp/koloni of
    this run's home, by where the path really leads (a link out of that folder is none). agy writes
    it from what KOLONİ's server lists - a tool's name, description and parameters; the bridge's key
    is only in config/bridge.json, which stays refused.
    shortcut: the file's own layout was not measured; if agy copies the server's command in, that
    names bridge.json's path, never the key."""
    if not Path(raw).is_absolute() or far_or_device(raw):
        return False  # (never resolved: a share would be dialled, a relative path is KOLONİ's)
    try:
        real = Path(raw).resolve(strict=True)
        folder = home.resolve(strict=True) / ".gemini" / "antigravity-cli" / "mcp" / SERVER
    except (OSError, ValueError):
        return False
    # (One more link to the file is a hard link from elsewhere - bridge.json, say.)
    return (
        os.path.normcase(real.parent) == os.path.normcase(folder)
        and real.suffix == ".json"
        and real.stem in offered
        and real.is_file()
        and os.stat(real).st_nlink == 1
    )


def held_back(tool: str, withheld: Collection[str]) -> str | None:
    """Why a tool of its own is refused as one this agent was started without, or None."""
    return next(
        (WITHHELD[what] for what in withheld if tool in AGY_WITHHELD.get(what, ())),
        None,
    )


def _named(args: dict, *words: str) -> list[str]:
    """What `args` holds under a name whose last word is one of `words`, in any case and
    however the words are joined (TargetFile, target_file, TARGET_FILE) - "Profile" is no
    file."""
    return list(
        dict.fromkeys(
            value
            for key, value in args.items()
            if (said := WORDS.findall(key))
            and said[-1].lower() in words
            and isinstance(value, str)
            and value
        )
    )


def asked_as(tool: str, args: dict) -> list[tuple[str, dict]] | str:
    """How KOLONİ is asked about one tool call agy's hook was told of (`AgentRunner._approve`): as
    about Claude Code's own tool of the same kind, one question for each file it names. A tool
    KOLONİ does not know that names files - a move, a delete - is a change of each of them; one
    that names none is asked about, and on record, by its own name. [] for a step that changes
    nothing; the reason it is refused where KOLONİ cannot tell what it would do (a command without
    its line, a change or a read that names no file), so that its limits cannot be kept."""
    paths = _named(args, *AGY_PATHS)
    if tool in AGY_INERT or (tool in LISTINGS and _parts(args) == {"server": SERVER}):
        return []  # (KOLONİ's server lists only what it offers)
    if tool == WRAPS or tool in (*LISTINGS, *AGY_OTHERS):
        return [(tool, args)]  # (whatever path it names)
    if tool in (*AGY_RUNS, AGY_INPUT):
        line = args.get("Input" if tool == AGY_INPUT else "CommandLine")
        cwd = _named(args, "cwd")[:1]
        # (Two names end in "cwd" (`FakeCwd` before `Cwd`); which it runs in is unknown.)
        if sum((WORDS.findall(key) or [""])[-1].lower() == "cwd" for key in args) > 1:
            return CANNOT_TELL
        return (
            [("Bash", {"command": line, **({"cwd": cwd[0]} if cwd else {})})]
            if isinstance(line, str) and line
            else CANNOT_TELL
        )
    content = args.get("Content", args.get("CodeContent"))
    if tool in AGY_LOOKS and AGY_LOOKS[tool] == "Read":
        return [("Read", {"file_path": path}) for path in paths] or CANNOT_TELL
    if tool in AGY_LOOKS and paths:
        held = next((value for key, value in args.items() if key.lower() == "includes"), None)
        return [
            (AGY_LOOKS[tool], {"path": path, **({"glob": held} if held else {})}) for path in paths
        ]
    if tool in AGY_WHOLE_WRITES and isinstance(content, str):
        return [("Write", {"file_path": path, "content": content}) for path in paths] or CANNOT_TELL
    if tool in AGY_WRITES or (paths and tool not in AGY_LOOKS):
        return [("Edit", {**args, "file_path": path}) for path in paths] or CANNOT_TELL
    return [(tool, args)]
