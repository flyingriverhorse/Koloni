"""A CLI run Native asking about a tool of its own before it runs (`_approve`): kept to its role,
its working copy and KOLONİ's code limits, with no judge and no card - its own check decides the
rest - `ApprovalsMixin`."""

import asyncio
import contextlib
import fnmatch
import json
import os
import re
import sys
from collections.abc import Callable, Collection
from functools import partial
from pathlib import Path, PurePath
from typing import TYPE_CHECKING

from sqlalchemy import select

from app import levels
from app.agent import asks_open
from app.agent.cards import _in_open_koloni, _shared
from app.agent.chain import branch_held
from app.agent.ctx import UNSEEN_SUB, Ctx, _Transcript, _Watch
from app.agent.merge import _planned_edit
from app.agent.planning_mixin import SWITCHED_OFF
from app.agent.words import (
    ASKED_AGAIN,
    CANARY_REFUSED,
    CANARY_STOPPED,
    NOT_IN_A_COPY,
    NOT_IN_THE_PART,
    SHARED_WITH_PROJECT,
)
from app.db.models import Command, Conversation, FileChange, now
from app.judge import push_judge, risk_judge
from app.llm import agy_own, agy_tools, copilot_own, own_check
from app.llm.claude_skills import WEB_AGENT
from app.llm.codex_own import IN_READ_ONLY
from app.llm.model_native import (
    CLAUDE_AGENTS,
    CLAUDE_OF,
    CLAUDE_READS,
    CLAUDE_RUNS,
    CLAUDE_SHELL_OUTPUT,
    CLAUDE_WRITES,
    INSIDE,
)
from app.llm.model_session import PREFIX
from app.shapes.serialize import command_event, file_change_out
from app.shell import own_port
from app.shell.command_facts import KOLONI_WRITE
from app.shell.command_runner import CARRY_ON, refused_by_rule
from app.shell.commands import (
    reaches_shared_git,
    sends_canary,
    switches_branch,
)
from app.shell.web_reach import web_off_reason
from app.teams.roles import title_of
from app.teams.team import reads_only
from app.toolbox.tools import WRITE_TOOLS, ToolError
from app.workspace import (
    HARD_LINK,
    OWN_CODE,
    OWN_RECORD,
    Workspace,
    WorkspaceError,
    _cased,
    _never_places,
    browser_profile,
    copies,
    far_or_device,
    has_other_names,
    home_of,
    is_secret,
    judged_in,
    not_written_as_named,
    opened,
    secret_files,
    sha256_text,
    standing_names,
    stands_over_later_turns,
)
from app.workspace.browser_profile import browser_own

if TYPE_CHECKING:
    from app.agent import AgentRunner

# What a CLI started read-only for its role is told when it tries its own (and before:
# `told.clis.READ_ONLY_RULES`).
READ_ONLY_READS = "read files with the koloni server's read_file, list_dir and search instead"
READ_ONLY_WRITE = (
    "{who} was started read-only for the {role} role: its own {tool} is refused. Write the "
    "file with the koloni server's write_file or edit_file instead, not in any other way."
)
# What a CLI's own tool is refused with (`AgentRunner._approve`), and KOLONİ's edit a user
# declined: each a no to that action, not to the task.
NO_COMMANDS = "do not run it another way. " + CARRY_ON
NO_CHANGES = "{why}: do not change files another way. " + CARRY_ON
# A CLI's own web reads, by the web tile that gives each (`_own_reach`): Claude Code's, then agy's
# as its hook names them (its search measured, 1.6.2). shortcut: agy's open_browser_url and
# read_browser_page are not let through to a role that only reads (its models were offered neither).
WEB_OF = {
    "web_search": ("WebSearch", "search_web"),
    "http_request": ("WebFetch", "read_url_content"),
    "read_page": ("WebFetch", "read_url_content"),
}
ONLY_READS = (
    "the {role} role has no {lacks}, and KOLONİ cannot tell what {tool} would change: do not "
    "use it, or anything else, to do the same. " + CARRY_ON
)
# ...a skill KOLONİ did not give it (`model_native.only_given` lets its own by): its `!` line runs
# as it loads, before any hook (`skills.RUNS_AS_IT_LOADS`).
ONLY_ITS_SKILLS = (
    "the {role} role has no {lacks}, so it loads only the skills KOLONİ gives it (koloni:<name>): "
    "any other skill can run a command as it loads, before KOLONİ sees it"
)
# ...a web read or a sub-agent of its own, by the tile the role has not; `web-fetch`
# (`agents_line`) of one that opens no other, to work in a worktree or the cloud, or in a run that
# was not given KOLONİ's.
NO_SEARCH = "the {role} role does not search the web: tick Search the web on it"
NO_PAGES = "the {role} role opens no web pages: tick Web requests or Read pages on it"
NO_AGENTS = "the {role} role opens no agents, none of your own either: tick Open sub-agents on it"
NOT_APART = "web-fetch only reads pages here: start it without isolation"
# ...and one started on a model named for it, where agents may not use them all (`_some_closed`).
NO_MODEL = "agents may not use every model of this provider: leave model out"
NO_WEB_AGENT = "no page is opened here: this Claude Code is too old to be given web-fetch"
# ...one of a kind that is switched off on the Tools page, while the CLI has others left.
OWN_OFF = (
    f"{{tool}} is not available without {{kind}}: {SWITCHED_OFF}. "
    "Do the work with what you still have"
)

# ...where another agent holds the file: a CLI asked in its hook does not wait.
HELD_NOW = (
    "another agent is at work on {path}: go on with something else, then read it again and make "
    "your change"
)
# What the row of a command its CLI's own check decides on says (as `levels.NOT_JUDGED`).
LEFT_TO_ITS_CHECK = "not judged by KOLONİ: left to Claude Code's own check"
# (while it runs: a Copilot command's end says what its check said)
LEFT_TO = {"copilot": copilot_own.LEFT, "agy": agy_own.LEFT}


def own_shell(cli: str, tool: str) -> str:
    """The shell a CLI's own command runs in, as the judge is told it: Claude Code's Bash and
    Monitor are bash on Windows too, Codex and Copilot run PowerShell there; else not known."""
    if cli == "claude":
        return "PowerShell" if tool == "PowerShell" else "bash"
    known = sys.platform == "win32" and cli in ("codex", "copilot")
    return "PowerShell" if known else "a shell KOLONİ does not know"


OUTSIDE_THE_COPY = (
    "{path} is outside your working copy ({root}): you work on the copy of the project "
    "there - name the file by its path in the copy"
)

KOLONI_IN_SEARCH = (
    "this search would read {place}, KOLONİ's own code or record, which is never opened: "
    "search a narrower folder that leaves it out"
)


# A tool whose files or command line KOLONİ's limits read where it is asked about them (`_approve`).
def _own_off(tool: str, off: Collection[str]) -> str:
    """`OWN_OFF` for one of a CLI's own tools, by the switch that took it."""
    kind = next((k for k, own in CLAUDE_OF.items() if k in off and tool in own), "spawn_agent")
    return OWN_OFF.format(tool=tool, kind=kind)


def claude_off(off: Collection[str]) -> set[str]:
    """Claude Code's own tools of the kinds switched off on the Tools page (`off`), but those a kind
    still on has too (Glob: List folders and Search). A page is read by Read pages, whatever else
    gives WebFetch.
    shortcut: Look at images alone leaves Read, which shows a picture as it shows a text; and with
    Read gone its own Edit may refuse a file it has not read (not measured)."""
    kept = {own for kind, tools in CLAUDE_OF.items() if kind not in off for own in tools}
    if "read_page" in off:
        kept.discard("WebFetch")
    return {own for kind in off for own in CLAUDE_OF.get(kind, ())} - kept


_READ_BY_KIND = frozenset({*CLAUDE_RUNS, *CLAUDE_SHELL_OUTPUT, *CLAUDE_WRITES, *CLAUDE_READS})


def _reached(given: object, port: int | None, key: str = "") -> tuple[str, list[str]]:
    """What a CLI's tool that is no command, write or read of a file is handed that KOLONİ's limits
    read, at any depth: the command lines (`command`, `CommandLine`), and the addresses with
    KOLONİ's own `port` - None: every address, those inside a text too (its Monitor's).
    shortcut: no prose (a sub-agent's prompt), no code, no path, no `query` (a tool of the user's
    own MCP servers may fetch the address it is given as one); docs/reference/known-limits.md
    says so. Read a tool's own argument once one is seen to pass a limit by it."""
    if isinstance(given, (dict, list)):
        pairs = given.items() if isinstance(given, dict) else ((key, one) for one in given)
        found = [_reached(value, port, str(name)) for name, value in pairs]
        return "\n".join(line for line, _ in found if line), [
            url for _, urls in found for url in urls
        ]
    if not isinstance(given, str):
        return "", []
    text = re.sub(r"\bws(?=s?://)", "http", given)
    if port is None:
        return "", re.findall(r"\w+://[^\s\"]+", text)
    name = re.sub(r"[^a-z]", "", key.lower())
    if name in ("command", "commandline"):
        return given, []
    # (What a search looks for is words, an address alone too: it opens none.)
    address = name != "query" and re.fullmatch(r"\w+://\S+", text.strip())
    address = address or name.endswith(("url", "uri", "address"))
    return "", [text] if address and own_port.reaches_port(text, port) else []


def koloni_tool(tool: str) -> bool:
    """Whether a Claude Code tool is one of KOLONİ's own server's (`PREFIX`). A server of the
    user's named `koloni_…` gives names whose rest after PREFIX begins with "_" - none of KOLONİ's
    does: such a tool is the user's. (A rest with "__" is KOLONİ's too: the tools of the MCP
    servers added on its Tools page are offered as `<server>__<tool>`, `mcp_client`.)
    A server of the user's named exactly "koloni", or `koloni__<x>`, gives names as KOLONİ's: told
    apart by the names this run offered (`_approve`'s `watch.koloni`, the record's `ours`).
    shortcut: which of the two servers Claude Code keeps under one name is not measured."""
    rest = tool.removeprefix(PREFIX)
    return rest != tool and rest[:1] not in ("", "_")


def _kept_from_a_copy(
    named: str, target: Path, copy: copies.Copy, reads: bool = False
) -> str | None:
    """Why a CLI at work in a working copy may not read or write the path outside it that it names;
    None: decided as the Orchestrator's own step there is. Kept from it: the project itself by any
    spelling or link (the other agents' copies and worktrees in its `.koloni` with it), a folder
    that holds it (a search there reads it), and what KOLONİ's own file tools never open - a
    secret, a key folder, a share, KOLONİ's own places. `reads`, of one file: what the copy left
    out is read in the project (`Copy.left_out`; git may be asked: for a thread)."""
    try:
        real = opened(str(target), judged=True)
    except WorkspaceError as exc:
        return str(exc)
    at, project = _cased(real), _cased(copy.project.resolve())
    own = _cased(copy.root.resolve())
    inside = at.is_relative_to(project) or project.is_relative_to(at) or at.is_relative_to(own)
    # (Copilot lists a folder by the tool that reads a file)
    if inside and not (reads and not real.is_dir() and copy.left_out(real)):
        return OUTSIDE_THE_COPY.format(path=named, root=copy.root)
    if is_secret(str(target)) or is_secret(str(real)):
        return f"{named!r} is never opened: it is a secret"
    return None


# The most patterns a glob's braces are written out to, with the most characters of them all; and
# the most places they may lead to, with the most characters of them all as the pattern has them,
# and put after its `path`. With more it is refused: each place is looked up on the disk first.
MOST_SPELLED, MOST_SPELT = 200, 20_000
MOST_PLACES, MOST_PLACED, MOST_JOINED = 40, 2000, 10_000
TOO_MANY = "this pattern names too many folders: use fewer alternatives"
# A `[` class, as any reader has it: a `]` first in it, escaped, or of a `[:name:]` does not end it.
_CLASS = re.compile(r"\[[!^]?\]?(?:\\.|\[[:.=][^\]]{0,40}[:.=]\]|[^\]\\])*+", re.DOTALL)
BRACE_IN_CLASS = (
    "this pattern has a brace in square brackets after another brace, which KOLONİ cannot read: "
    "leave it out"
)


def _spelled(pattern: str) -> list[str]:
    """A glob with its braces written out: `{a,b}/*` is `a/*` and `b/*` - and, where one is escaped
    (`\\}`), also with that one for a character of a name: a CLI's own Glob may read it either way.
    ValueError where they are too many (counted before they are written: MOST_SPELLED,
    MOST_SPELT), or one stands in a class after a brace: whether it ends the group is each
    reader's own."""
    after = pattern.partition("{")[2]
    if any(re.search(r"[{}]", one[0]) for one in _CLASS.finditer(after)):
        raise ValueError(BRACE_IN_CLASS)
    plain = re.sub(r"\\\\|\\[{}]", lambda m: m[0] if m[0] == "\\\\" else "\\?", pattern)
    todo, done, made, spelt = [*{pattern, plain}], [], 0, 0
    while todo:
        one = todo.pop()
        inner = re.search(r"\{([^{}]*)\}", one)
        if inner is None:
            done.append(one)
            continue
        more = inner[1].count(",") + 1
        made += more
        spelt += more * (len(one) - len(inner[0])) + len(inner[1])
        if made > MOST_SPELLED or spelt > MOST_SPELT:
            raise ValueError(TOO_MANY)
        todo += [one[: inner.start()] + each + one[inner.end() :] for each in inner[1].split(",")]
    return done


# The longest name written with classes that is read for whether it is `..` (`fnmatch` takes the
# square of a name of open brackets alone): a longer one is taken as one.
MOST_CLASSES = 64


def _is_up(name: str) -> bool:
    """Whether a glob's folder name is `..`, also written as classes (`[.][.]`)."""
    if "[" not in name or re.search(r"[*?]", name):
        return name == ".."
    return len(name) > MOST_CLASSES or fnmatch.fnmatchcase("..", name)


def _led_up(pattern: str) -> str:
    """A glob (`_spelled`) with each `..` past its first wildcard put before that one: no further up
    can it lead (`*/../../x*`; `**` may stand for no folder at all). A `..` written as a class
    (`[.][.]`) is one.
    shortcut: read so by the words alone - that a CLI's own Glob follows such a pattern, or an
    extglob (`@(..)`), is not measured; a link a wildcard meets is not looked for."""
    parts = [".." if _is_up(one) else one for one in re.split(r"[\\/]", pattern)]
    wild = next((i for i, one in enumerate(parts) if re.search(r"[*?\[{]", one)), len(parts))
    return "/".join([*parts[:wild], *[".."] * parts[wild:].count(".."), *parts[wild:]])


def _searched(tool: str, given: dict, whole: bool = False) -> list[str]:
    """The places a CLI's own Grep or Glob looks in: its `path`, or "." for the folder it works in.
    For a Glob, the fixed part of its pattern (up to the first `*`, `?`, `[` or `{`) from there,
    unless that is absolute or starts with `~`: a pattern is a path too - and that of each it
    stands for (`_spelled`, `_led_up`). `whole`: up to the last whole folder's name (`../pro*`
    looks in `..`). ValueError, with why, where it is not to be looked up at all."""
    start = given.get("path") if isinstance(given.get("path"), str) and given["path"] else None
    if tool != "Glob" or not isinstance(given.get("pattern"), str):
        return [start or "."]
    spelled = _spelled(given["pattern"])
    written = dict.fromkeys((given["pattern"], *spelled, *map(_led_up, spelled)))
    bases = {one: re.split(r"[*?\[{]", one)[0] for one in written}
    places = set(bases.values())
    if (
        len(places) > MOST_PLACES
        or sum(map(len, places)) > MOST_PLACED
        or len(places) * len(start or "") > MOST_JOINED
    ):
        raise ValueError(TOO_MANY)
    found = []
    for pattern, base in bases.items():
        if whole and base != pattern:
            base = re.sub(r"[^\\/]+$", "", base)
        base = base or "."
        found.append(
            base
            if start is None or Path(base).is_absolute() or base.startswith("~")
            else str(Path(start) / base)
        )
    return list(dict.fromkeys(found))


def _koloni_in(folder: Path, runtime: Path) -> str | None:
    """The first of KOLONİ's own places (its code, its record, `runtime`: this app's) a resolved
    folder holds, by its full path, or None. Not the folder itself (as `Workspace._koloni_inside`):
    only the project itself can be one here - of any other, `_native_outside` refuses it."""
    places = [at for at, why in _never_places() if why in (OWN_RECORD, OWN_CODE)]
    around = _cased(folder)
    held = (at for at in (*places, runtime.resolve()) if around in _cased(at).parents)
    return next((str(at) for at in held), None)


def _profiles_reached(
    tool: str, given: dict, root: Path, inside: Callable[[str], tuple[Path, str | None]]
) -> list[str]:
    """KOLONİ's browser profiles in the folder a CLI works in (`secret_files`) that its own search
    or listing reads (`browser_profile.reached`): a Grep's or Glob's folder (`_searched`) or glob,
    an LS's, a Read of a folder (Copilot's view lists one). A path in a profile is never opened
    (`inside`: `Workspace.koloni_s`); this is the folder above it. Blocking.
    shortcut: Codex's search is a shell's, held as one (`commands.search_reason`)."""
    if tool in ("Grep", "Glob"):
        named: list = _searched(tool, given)
    else:
        named = [next((given[k] for k in ("path", "file_path") if given.get(k)), None)]
    if tool not in ("Grep", "Glob", "LS", "Read"):
        return []
    looked = [inside(one) for one in named if isinstance(one, str)]
    rels = [
        rel for target, rel in looked if rel is not None and (tool != "Read" or target.is_dir())
    ]
    if not rels:
        return []
    glob = given.get("glob") if tool == "Grep" else given.get("pattern") if tool == "Glob" else None
    return [
        one
        for one in secret_files(root)
        if browser_own(one.casefold().split("/"))
        and any(browser_profile.reached(rel, one, glob) for rel in rels)
    ]


class ApprovalsMixin:
    """The part of the agent runner that answers a CLI run Native about a tool of its own - a
    command, a write or a read, each held to the role's and KOLONİ's code limits - and why a
    command is told to Full auto's judge for git's sake."""

    def _branch_asks(self: "AgentRunner", ctx: Ctx, command: str, in_copy: bool) -> str:
        """Why a command waits for the user at every level for the sake of git; "" for none.
        In a branch's worktree (made, or about to be: the first command makes it), where git is
        the user's own repository, what reaches its shared state (`reaches_shared_git`). Else,
        for an agent's own switch of the project's branch (`switches_branch`): another turn of
        the project is at work, or a copy of it is held (an agent of this turn at work in one,
        a Take in or a kept copy waits), so the switch would move the project under that work
        (`branch_held`). Alone it runs, and the turn's end says it (`git.turn_note`). "" too in
        a working copy (`in_copy`), where git is not there, and in a chat with no folder. A push
        line of a shape KOLONİ reads (`push_judge.read`) from a branch's worktree made is no git
        reason of its own: it goes the push question's way (`_push_goes`, read in the
        worktree)."""
        owner = self._works_in(ctx) or ""
        copy = self._copies.get(owner)
        # (Or about to be made: the first command makes it - `_working_copy`.)
        if (
            copy is not None
            and copy.branch
            or owner not in self._copies
            and (owner in self._on_branch)
        ):
            if copy is not None and push_judge.read(command) is not None:
                return ""
            return reaches_shared_git(command, copy.branch if copy is not None else None)
        if in_copy or ctx.root is None or not switches_branch(command):
            return ""
        with self._factory() as session:
            project_id = session.scalar(
                select(Conversation.project_id).where(Conversation.id == ctx.cid)
            )
            held = project_id and branch_held(session, project_id, ctx.run_id, copies=True)
        return f"switches the branch under {held[0]}'s work" if held else ""

    async def _approve(  # noqa: C901
        self: "AgentRunner", ctx: Ctx, transcript: "_Transcript", watch: "_Watch", arguments: str
    ) -> dict:
        """Answer a CLI run Native about a tool of its own before it runs, as its protocol takes
        it: allow (what is allowed goes back exactly as it came) or deny with words for the CLI.
        Its own check decides on its tools (Claude Code, Codex, Copilot, agy: `app.llm.own_check`
        and the `*_own` files; Codex asks at Full access and read-only alone, Copilot's check has
        its word after this): KOLONİ holds each to its limits alone - the role's tiles, the working
        copy, the canary, `_limited`, `.koloni`, KOLONİ's own data and browser profile - at every
        level, with no judge and no card.
        Refused, in this order: a request KOLONİ cannot read; a tool of a role run inside the CLI
        that its role does not give - KOLONİ's own tools among them. A tool of KOLONİ's own
        (`koloni_tool`) is then allowed, announced or not: it is judged where it runs. Any other
        tool is refused where the CLI did not announce its use (leave is given for an announced
        tool use only); where it is not a write and its input carries the turn's planted test key
        (the turn is stopped).
        A command goes to `_approve_command`, a write to `_approve_write`, any other tool first to
        `_approve_read`. The output or end of a command it was let run (`CLAUDE_SHELL_OUTPUT`) is
        allowed where the role runs commands. Each tool is on record before it runs, but one that
        writes in the folder it works in (read off the disk as it reports it) or ends a command of
        its."""
        try:
            asked = json.loads(arguments or "{}")
        except ValueError:
            asked = None
        asked = asked if isinstance(asked, dict) else {}
        tool, given = asked.get("tool_name"), asked.get("input")
        if not isinstance(tool, str) or not tool or not isinstance(given, dict):
            return {"behavior": "deny", "message": "KOLONİ could not read this request"}
        use_id = str(asked.get("tool_use_id") or "")
        under = watch.under(use_id)  # asked from inside one of the CLI's own sub-agents
        allow = {"behavior": "allow", "updatedInput": given}
        who = getattr(ctx.model, "label", "Claude Code")  # (Codex asks here too)
        # (Claude Code's input is the model's own - a `cwd` it writes there
        # is no report of where the command runs, and is not read as one: `cwd_from`.)
        if (
            tool in CLAUDE_RUNS
            and "cwd" in given
            and getattr(ctx.model, "cwd_from", "none") in ("root", "none")
        ):
            given = {key: value for key, value in given.items() if key != "cwd"}

        def deny(why: str, fixed: bool = False) -> dict:
            if use_id:
                watch.denied.add(use_id)
            # `fixed`: KOLONİ's own words, with nothing the CLI sent but a path - what a CLI
            # whose answer has no room for a reason is told in its turn (Codex).
            return {"behavior": "deny", "message": why, **({"koloni": True} if fixed else {})}

        # A role run inside the CLI has its role's tools only - none of KOLONİ's, which would be
        # its opener's; one not offered by KOLONİ (a project's own) has none. On record
        # by its CLI's name: Claude Code's (claude__), or Copilot's (copilot__, `OwnAgents`).
        kind, cli = asked.get("agent_type"), getattr(ctx.model, "command", "claude")
        if (
            isinstance(kind, str)
            and kind.startswith(INSIDE)
            and (tool not in watch.roles.get(kind, ("", []))[1])
        ):
            role = watch.roles.get(kind, (kind, []))[0]
            why = f"{role} (inside {who}) may not use {tool}: its role does not give it that tool"
            self._note(
                ctx,
                transcript,
                re.sub(r"[^A-Za-z0-9_-]", "_", f"{cli}__{tool}")[:64],
                given,
                "denied",
                why,
                parent=under,
            )
            return deny(why)
        if koloni_tool(tool) and tool.removeprefix(PREFIX) in watch.koloni:
            # KOLONİ's own tools: leave for them is not this tool's to give or withhold. (One
            # this run did not offer under that prefix is a server of the user's named `koloni`
            # or `koloni__<x>`: judged below as any tool of the user's own MCP servers.)
            return allow
        # Leave is given for a tool use the CLI itself has announced, and for nothing
        # else: not for a request the model makes up by calling this tool directly.
        # (The announcement comes down another channel and may be a moment behind.)
        for _ in range(30 if use_id else 0):
            if use_id in watch.announced:
                break
            await asyncio.sleep(0.05)
        if use_id not in watch.announced:
            return {"behavior": "deny", "message": "KOLONİ knows of no such tool use"}
        # Read again (what announced it says which sub-agent's it is); one the CLI's hook says is a
        # sub-agent's (`agent_type`) is one where KOLONİ knows none - a Skill's: fails closed.
        under = watch.under(use_id) or (UNSEEN_SUB if kind else None)
        # While its own question waits for the user, a CLI's own tools only read (`asks_open`).
        if tool not in asks_open.CLI_READS and asks_open.waits(self, ctx):
            return deny(asks_open.STILL_OPEN, fixed=True)
        # ...and so while its plan waits on its card.
        if held := self._plan_holds(ctx, tool, asks_open.CLI_READS):
            return deny(held, fixed=True)
        # As for KOLONİ's own tools: no canary in what it runs, fetches or hands an MCP server.
        # shortcut: only what reaches this hook - not a CLI's own web search with none (Codex's,
        # agy's), nor `env | curl -d @-` (it names nothing), nor the key encoded, or written to
        # a file and sent from there.
        if (
            (canary := self._canaries.get(ctx.run_id))
            and tool not in CLAUDE_WRITES
            and (sends_canary(json.dumps(given), canary, tool in CLAUDE_RUNS))
        ):
            self._note(
                ctx,
                transcript,
                "run_command"
                if tool in CLAUDE_RUNS
                else re.sub(r"[^A-Za-z0-9_-]", "_", f"{cli}__{tool}")[:64],
                given,
                "denied",
                CANARY_REFUSED,
                parent=under,
            )
            self._over_budget(ctx.run_id, CANARY_STOPPED)
            return deny(CANARY_REFUSED, fixed=True)

        # Where the CLI works: the project, or the working copy it was started in.
        root, copy = watch.view.root.resolve(), watch.copy
        ours = Workspace(root)

        def inside(named: str) -> tuple[Path, str | None]:
            """A path the CLI names, and what it is called in the folder it works in -
            None for one that leads out of it. "~" is the home folder, as the CLI reads
            it: never a folder of the project's; nor KOLONİ's own code or record in the
            project (`Workspace.koloni_s`): judged as outside, it is never opened."""
            named = home_of(named)
            target = Path(named) if Path(named).is_absolute() else root / named
            # (3.13+ resolve() no longer raises on a NUL; a share would be dialled: `opened`
            # refuses either by its name, never looked up)
            if "\x00" in named or far_or_device(named):
                return target, None
            try:
                real = target.resolve()
                if ours.koloni_s(real):
                    return target, None
                return target, real.relative_to(root).as_posix()
            except (ValueError, OSError):
                return target, None

        # (Its Monitor can watch other things than a command - a socket: its own check's to decide,
        # on record as any other tool, where no web switch or KOLONİ's own address keeps it.)
        watches = tool == "Monitor" and not given.get("command")
        if watches or tool not in _READ_BY_KIND:
            line, urls = _reached(given, None if watches else self.settings.port)
            held = await self._limited(ctx, line, None, urls, root) if line or urls else None
            if held is not None:
                name = re.sub(r"[^A-Za-z0-9_-]", "_", f"{cli}__{tool}")[:64]
                self._note(ctx, transcript, name, given, "denied", held["why"], parent=under)
                return deny(refused_by_rule(held, line or " ".join(urls)), fixed=True)
        if tool in CLAUDE_RUNS and not watches:
            return await self._approve_command(
                ctx,
                transcript,
                watch,
                tool=tool,
                given=given,
                use_id=use_id,
                under=under,
                allow=allow,
                deny=deny,
                root=root,
                copy=copy,
                inside=inside,
                checked=asked.get("permission_mode") != own_check.NO_CHECK,
            )
        if tool in CLAUDE_SHELL_OUTPUT and "run_command" in ctx.tools:
            return allow  # (what a command it was let run says, or its end: no new action)

        if tool in CLAUDE_WRITES:
            return await self._approve_write(
                ctx,
                transcript,
                watch,
                tool=tool,
                given=given,
                use_id=use_id,
                under=under,
                allow=allow,
                deny=deny,
                who=who,
                root=root,
                copy=copy,
                inside=inside,
            )
        if (
            refused := await self._approve_read(
                ctx,
                transcript,
                tool=tool,
                given=given,
                under=under,
                deny=deny,
                root=root,
                copy=copy,
                inside=inside,
                watch=watch,
            )
        ) is not None:
            return refused
        # What goes out to a server of the user's is on record from now: one whose end never comes
        # (it died, a Stop) is closed "interrupted" (`_settle_watch`).
        # (Copilot names its own Read `view`.)
        own = "view" if (cli, tool) == ("copilot", "Read") else tool
        watch.asked_other[use_id] = self._note(
            ctx,
            transcript,
            re.sub(r"[^A-Za-z0-9_-]", "_", f"{cli}__{own}")[:64],
            given,
            None,
            None,
            parent=under,
        )
        return allow

    async def _approve_command(
        self: "AgentRunner",
        ctx: Ctx,
        transcript: "_Transcript",
        watch: "_Watch",
        *,
        tool: str,
        given: dict,
        use_id: str,
        under: str | None,
        allow: dict,
        deny: Callable[..., dict],
        root: Path,
        copy: copies.Copy | None,
        inside: Callable[[str], tuple[Path, str | None]],
        checked: bool = True,
    ) -> dict:
        """`_approve`'s answer to a command of the CLI's own (`CLAUDE_RUNS`): allow, or deny with
        the words the CLI is told. One that names no command is refused, and one of a role that may
        not run commands (one started read-only is told to read with KOLONİ's tools). Its line, the
        folder it runs in where that is known and the addresses the CLI reports are held to
        KOLONİ's code limits (`_limited`); else it runs as its own check decides, on record.
        `checked`: whether that check looks at it (not at Full access)."""
        judged_in(copy.root if copy is not None else None)  # (its own tree)
        if not isinstance(given.get("command"), str) or not given["command"]:
            # (Its Monitor can watch other things than a command: those are not judged.)
            return deny(
                f"KOLONİ judges {tool} by the command it runs, and this one names none", fixed=True
            )
        command = given["command"]
        cwd = given.get("cwd")
        # Where it runs when it names no cwd: the root (Claude Code's Bash tool alone, measured;
        # not its PowerShell or Monitor, nor a sub-agent of its own - `under` -, which may
        # start elsewhere; Copilot's names "." where KOLONİ's own prefix puts it at the root,
        # `model_native._at_root`) or not known (None).
        kind = getattr(ctx.model, "cwd_from", "none")
        unnamed = "." if under is None and kind == "root" and tool == "Bash" else None
        # (a share's or a device's folder is never looked at - a share would be dialled)
        far = isinstance(cwd, str) and far_or_device(cwd)
        # An address the CLI says it may reach (Copilot's possibleUrls) counts as in the line.
        urls = [one for one in given.get("urls") or [] if isinstance(one, str)]
        web_off = web_off_reason(" ".join([command, *urls]), self._off())
        where = inside(cwd)[1] if isinstance(cwd, str) and cwd else "."
        # (Judged in its folder, as in the project: the path to the project names no protected
        # folder. One out of it is judged as the CLI gave it.)
        at = (cwd if where is None else where) if isinstance(cwd, str) and cwd else unnamed
        at = None if far else at
        noted = {"command": command, **({"cwd": cwd} if cwd else {})}
        if "run_command" not in self._now(ctx):
            why = self._not_its_role(ctx, ("run_command",)) or (
                f"the {title_of(ctx.role)} role may not run commands"
            )
            self._note(ctx, transcript, "run_command", noted, "denied", why, parent=under)
            # One started read-only reads with KOLONİ's tools - Codex looks at files
            # only by running commands, and is not to stop at this no.
            return deny(
                f"{why}; " + (READ_ONLY_READS if reads_only(ctx.model, ctx.tools) else NO_COMMANDS),
                fixed=True,
            )
        # Web off on the Tools page, a change of `.koloni`, a stop of KOLONİ: never run; else its
        # own check decides (on its own push too).
        seen = copy.root if copy is not None else root
        judged = await self._limited(ctx, command, at, urls, seen)
        if judged is not None and not web_off:
            # (held for a text in it alone or a stop KOLONİ cannot read: its judge reads that,
            # then its own check)
            ask = partial(self._risk_judged, ctx, command, at, seen, exempt=False)
            ask = partial(ask, known=at is not None)
            shell = own_shell(getattr(ctx.model, "command", ""), tool)
            judged = await self._limit_read(ctx, judged, (command, at, seen), (), ask, shell)
        if judged is None:
            # (as it runs: one started before the chat was raised is on its own check still)
            full = self._full_access(ctx) and not checked
            left = LEFT_TO.get(getattr(ctx.model, "command", ""), LEFT_TO_ITS_CHECK)
            left = IN_READ_ONLY if reads_only(ctx.model, ctx.tools) else left
            why = levels.NOT_JUDGED if full else left
            judged = {"kind": "risk", "verdict": "off", "why": why, "model": "", "looked": False}
        call_id = self._note(ctx, transcript, "run_command", noted, None, None, parent=under)
        allowed, command_id = await self.commands.ask_for(
            ctx.run_id,
            ctx.cid,
            ctx.agent_id,
            call_id,
            command,
            web_off=bool(web_off),
            # (One out of the folder it works in: as the CLI gave it. Where it gave none:
            # `unnamed` - "." for Claude Code's Bash tool, whose every call starts in the project
            # (`ClaudeNativeClient.cwd_from`, measured); None for one whose shell may stand
            # anywhere: its PowerShell and Monitor, Codex or agy without one, and a command of a
            # sub-agent of Copilot's own. Its paths are then judged at the root all the same:
            # `with_cwd`.)
            cwd=(where if where is not None else cwd) if isinstance(cwd, str) and cwd else unnamed,
            judgement=judged,
            seen=seen,
        )
        if not allowed:
            said = refused_by_rule(judged or {}, command)
            self._set_call(ctx.cid, call_id, status="denied", result=said, ended_at=now())
            return deny(said, fixed=True)
        if (earlier := watch.commands.get(use_id)) is not None:
            self._close_asked_again(ctx, *earlier)
        watch.commands[use_id] = (call_id, command_id)
        return allow

    def _close_asked_again(self: "AgentRunner", ctx: Ctx, call_id: str, command_id: str) -> None:
        """Close the record of a command its CLI asked about a second time for the same call
        (Copilot's own request after its hook's, naming more: `CopilotNativeClient._permit`): the
        command runs under the record of the second ask, and the first is closed as interrupted - it
        may have been approved, and is never run under it."""
        with self._factory() as session:
            row = session.get_one(Command, command_id)
            if row.status in ("proposed", "approved", "running"):
                row.status, row.started_at, row.ended_at = "interrupted", None, now()
                session.commit()
            payload = command_event(row)
        self.bus.emit(ctx.cid, ctx.run_id, "command.updated", payload)
        self._set_call(ctx.cid, call_id, status="succeeded", ended_at=now(), result=ASKED_AGAIN)

    async def _approve_write(
        self: "AgentRunner",
        ctx: Ctx,
        transcript: "_Transcript",
        watch: "_Watch",
        *,
        tool: str,
        given: dict,
        use_id: str,
        under: str | None,
        allow: dict,
        deny: Callable[..., dict],
        who: str,
        root: Path,
        copy: copies.Copy | None,
        inside: Callable[[str], tuple[Path, str | None]],
    ) -> dict:
        """`_approve`'s answer to a write of the CLI's own (`CLAUDE_WRITES`): allow, or deny with
        the words the CLI is told. Refused: by the role (`_write_by_role`); in a working copy, a
        path of the project itself or a secret's (`_kept_from_a_copy`), one the copy leaves out,
        one shared with the project or not of its part - the user is asked once, for what is in the
        copy, when its work is over; outside the project, KOLONİ's own places
        (`_native_outside`); a device, a stream, or a file with other
        hard links (as for KOLONİ's own write tools); KOLONİ's own in `.koloni`; a file another
        agent holds.
        Allowed, a change in the project is recorded when the CLI reports it done; one outside it
        at once - but one KOLONİ cannot work out as a diff, which has no record of its own."""
        named = str(given.get("file_path") or given.get("notebook_path") or "")
        if (
            no := self._write_by_role(
                ctx, transcript, watch, tool=tool, under=under, deny=deny, who=who, named=named
            )
        ) is not None:
            return no
        target, relative = inside(named)
        if copy is not None:
            # Of the project only what will be taken into it is written, in the copy:
            # nothing in the project itself, nothing in a folder the copy shares with
            # it or leaves out - as for KOLONİ's own write tools. Refused, not asked
            # about: the user is asked once, for what is in the copy, when its work is over.
            # (By the folders' names as Windows reads them: `dist./x` is in `dist`.)
            parts = (relative or "").split("/")
            left_out = copies.under(parts, copies.NOT_COPIED)
            why = (
                NOT_IN_A_COPY.format(path=relative, name=left_out)
                if left_out
                else SHARED_WITH_PROJECT.format(path=relative or named)
                if _shared(copy, target) or copies.under(parts, copies.LINKED)
                else _kept_from_a_copy(named, target, copy)
                if relative is None
                else NOT_IN_THE_PART.format(path=relative, part=copy.part, project=copy.project)
                if not copy.holds(relative)
                else None
            )
            if why:
                self._note(
                    ctx,
                    transcript,
                    "edit_file",
                    {"path": relative or named},
                    "denied",
                    why,
                    parent=under,
                )
                return deny(why, fixed=True)
        outside = relative is None
        if outside:
            # On record by its full path.
            why = await self._native_outside(ctx, transcript, under, "edit_file", named, target)
            if why:
                return deny(why, fixed=True)
            relative = str(target.resolve())
        odd = not_written_as_named(named)  # (a device, a stream: as for KOLONİ's own tools)
        if odd or has_other_names(target.resolve()):
            # As for KOLONİ's own write tools: refused at every level, nobody asked.
            why = f"{relative!r} is not written: {odd or HARD_LINK}"
            self._note(
                ctx,
                transcript,
                "edit_file",
                {"path": relative},
                "failed",
                f"error: {why}",
                parent=under,
            )
            return deny(why, fixed=True)
        # As for KOLONİ's own write tools, at any depth and as Windows opens the name
        # (outside the project: wherever in that folder's path): what is KOLONİ's in `.koloni`.
        standing = stands_over_later_turns(Workspace(root), relative)
        # (by its path where the CLI works - a copy's own tree may stand in a `.koloni` of its own)
        if ".koloni" in (standing, *standing_names(PurePath(relative).parts)):
            why = risk_judge.NOT_RUN.format(why=KOLONI_WRITE)
            self._note(
                ctx, transcript, "edit_file", {"path": relative}, "denied", why, parent=under
            )
            return deny(why, fixed=True)
        # The file is this agent's from here on, as for KOLONİ's own write tools. A CLI asked in its
        # hook does not wait for one another agent holds: past the hook's own limit (not measured)
        # its tool would run all the same - it is told to come back to the file, as Codex is.
        try:
            await self._claim(ctx, relative, held_now=HELD_NOW)
        except ToolError as exc:
            self._note(
                ctx,
                transcript,
                "edit_file",
                {"path": relative},
                "failed",
                f"error: {exc}",
                parent=under,
            )
            return deny(str(exc), fixed=True)
        if tool == "Write" and copy is None and not outside:
            watch.over[use_id] = await asyncio.to_thread(copies.digest, target)
        if not outside:
            return allow  # Written by the CLI; recorded when it reports it done.
        planned = await asyncio.to_thread(_planned_edit, target, tool, given)
        if planned is None:
            # shortcut: a change outside the project that cannot be worked out from
            # the request (a notebook, an edit that does not match) is made with no
            # record of its own - no look covers that folder; look there if needed.
            return allow
        before, after = planned
        call_id = self._note(
            ctx,
            transcript,
            "edit_file" if before is not None else "write_file",
            {"path": relative},
            None,
            None,
            parent=under,
        )
        with self._factory() as session:
            change = FileChange(
                run_id=ctx.run_id,
                agent_id=ctx.agent_id,
                tool_call_id=call_id,
                path=relative,
                kind="create" if before is None else "modify",
                before_content=before,
                after_content=after,
                before_sha=sha256_text(before),
                after_sha=sha256_text(after),
                origin="cli",
            )
            session.add(change)
            session.commit()
            change_id, payload = change.id, file_change_out(change)
        self.bus.emit(ctx.cid, ctx.run_id, "file_change.created", payload)
        # On record now: the CLI makes the change itself, and may be a while about it - or never do.
        self._mark_change(ctx, change_id, "approved")
        watch.asked[use_id] = (call_id, change_id)
        return allow

    def _write_by_role(
        self: "AgentRunner",
        ctx: Ctx,
        transcript: "_Transcript",
        watch: "_Watch",
        *,
        tool: str,
        under: str | None,
        deny: Callable[..., dict],
        who: str,
        named: str,
    ) -> dict | None:
        """`_approve_write`'s refusals by the role: a role with no write tool (the Orchestrator's
        too: its tiles, as any role's), an agent started read-only (it writes with KOLONİ's
        write tools), and a kind of write that is switched off on the Tools page. Returns the
        refusal as `deny` gives it, or None where none applies."""
        if not self._now(ctx) & WRITE_TOOLS:
            other = self._not_its_role(ctx, WRITE_TOOLS)
            why = other or f"the {title_of(ctx.role)} role may not change files"
            self._note(ctx, transcript, "edit_file", {"path": named}, "denied", why, parent=under)
            return deny(NO_CHANGES.format(why=why), fixed=True)
        if reads_only(ctx.model, ctx.tools):
            # Started read-only, it writes with KOLONİ's write tools, not its own.
            why = READ_ONLY_WRITE.format(who=who, role=title_of(ctx.role), tool=tool)
            self._note(ctx, transcript, "edit_file", {"path": named}, "denied", why, parent=under)
            return deny(why, fixed=True)
        if tool in claude_off(self._off()):
            why = _own_off(tool, self._off())
            self._note(ctx, transcript, "edit_file", {"path": named}, "denied", why, parent=under)
            return deny(why, fixed=True)
        return None

    def _own_reach(
        self: "AgentRunner", ctx: Ctx, watch: "_Watch", tool: str, given: dict, lacks: bool
    ) -> str | None:
        """Why a web read or a sub-agent of the CLI's own is not this agent's: no such tile (its
        role's, or one the turn or the Tools page took), or its model is closed to agents; or it
        names a model where not all are open to them. Its `web-fetch` reads a page: held to those
        tiles, and let through where no other sub-agent is.
        "" for one it may use; None for any other tool, and for a sub-agent of a role that may not
        do both, write and run (`lacks`)."""
        mine, role = self._now(ctx), title_of(ctx.role)
        asks = tool in CLAUDE_AGENTS and given.get("subagent_type") == WEB_AGENT
        used = "WebFetch" if asks else tool
        tiles = {tile for tile, own in WEB_OF.items() if used in own}
        if tiles and not tiles & mine:
            words = NO_SEARCH if "web_search" in tiles else NO_PAGES
            return self._not_its_role(ctx, tiles) or words.format(role=role)
        if tool not in CLAUDE_AGENTS:
            return "" if tiles else None
        closed = ""
        if "spawn_agent" not in mine:
            closed = self._not_its_role(ctx, {"spawn_agent"}) or NO_AGENTS.format(role=role)
        elif self._closed_here(ctx) and given.get("subagent_type") not in watch.roles:
            closed = agy_tools.WITHHELD["agents"]  # (a role inside it has a model that is open)
        if given.get("model") and (asks or not closed) and self._some_closed(ctx):
            return NO_MODEL
        if not asks:
            return None if lacks else closed
        if not (lacks or closed):
            return ""
        return NOT_APART if given.get("isolation") else "" if watch.web_agent else NO_WEB_AGENT

    async def _approve_read(  # noqa: C901
        self: "AgentRunner",
        ctx: Ctx,
        transcript: "_Transcript",
        *,
        tool: str,
        given: dict,
        under: str | None,
        deny: Callable[..., dict],
        root: Path,
        copy: copies.Copy | None,
        inside: Callable[[str], tuple[Path, str | None]],
        watch: "_Watch",
    ) -> dict | None:
        """`_approve`'s refusals of any other tool, a read's above all: None where none refuses it,
        and `_approve` goes on. Refused: a kind switched off on the Tools page (`claude_off`), its
        own sub-agents with Open sub-agents (but the one that reads a page); its web reads and
        sub-agents where the role has no tile for them (`_own_reach`); a tool KOLONİ does not
        know (an MCP server of the user's, a sub-agent), for a role not allowed both to run commands
        and to change files; in a working copy, a read of the project itself or a secret's
        (`_kept_from_a_copy`; what the copy shares with the project, and its `.koloni/` but KOLONİ's
        own in it, may be read) or of another part; outside the project, KOLONİ's own places
        (`_native_outside`); a Grep or Glob over a folder that holds KOLONİ's checkout or record,
        a search or listing that reads its browser profile, at every level, with the place to
        leave out."""
        off, mine = self._off(), self._now(ctx)
        cli = getattr(ctx.model, "command", "claude")
        its = re.sub(r"[^A-Za-z0-9_-]", "_", f"{cli}__{tool}")[:64]  # (its name on record)
        # (Its `web-fetch` sub-agent has WebFetch alone, which comes here too, as a direct one.)
        asks = tool in CLAUDE_AGENTS and given.get("subagent_type") == WEB_AGENT
        opens = tool in CLAUDE_AGENTS and not asks
        used = "WebFetch" if asks else tool
        if (opens and "spawn_agent" in off) or used in claude_off(off):
            why = _own_off(used, off)
            self._note(ctx, transcript, its, given, "denied", why, parent=under)
            return deny(why, fixed=True)
        lacks = [
            f"{what} ({SWITCHED_OFF})"
            if self._not_its_role(ctx, tiles) == SWITCHED_OFF
            else f"{what} {tile}"
            for what, tile, tiles in (
                ("Run commands", "tile", {"run_command"}),
                ("write", "tiles", WRITE_TOOLS),
            )
            if not mine & tiles
        ]
        # (Its web reads write nothing: let through where the role holds that web tile.)
        if why := (reach := self._own_reach(ctx, watch, tool, given, bool(lacks))):
            self._note(ctx, transcript, its, given, "denied", why, parent=under)
            return deny(f"{why}. {CARRY_ON}")
        if tool not in CLAUDE_READS and reach is None and lacks:
            # A tool KOLONİ does not know - an MCP server of the user's, a sub-agent - may
            # write or run anything. A role that may not do both gets none of them.
            lack = " nor ".join(lacks)
            why = f"the {title_of(ctx.role)} role has no {lack}"
            told = ONLY_READS.format(role=title_of(ctx.role), tool=tool, lacks=lack)
            if tool == "Skill":
                why = ONLY_ITS_SKILLS.format(role=title_of(ctx.role), lacks=lack)
                told = f"{why}. {CARRY_ON}"
            self._note(ctx, transcript, its, given, "denied", why, parent=under)
            return deny(told)
        named: list[str] = []
        globbed: list[str] = []
        if tool in CLAUDE_READS:
            named = [
                given[key]
                for key in ("file_path", "path", "notebook_path")
                if isinstance(given.get(key), str) and given[key]
            ]
            # (A Glob's pattern is a path too: `../../**` or a full one looks outside.)
            if tool == "Glob" and isinstance(given.get("pattern"), str):
                try:
                    globbed = _searched(tool, given, whole=copy is not None)
                except ValueError as exc:
                    self._note(ctx, transcript, "search", given, "denied", str(exc), parent=under)
                    return deny(str(exc))
                named += globbed
        if copy is not None:
            # The project itself is read in the copy, or in what the copy shares with it.
            # (or in the project's `.koloni/`: the plan the agent was handed)
            at = {one: inside(one)[0] for one in named}
            named = [
                one
                for one, place in at.items()
                if not (_shared(copy, place) or _in_open_koloni(copy.project, place))
            ]
            why = None
            for one in named:
                target, in_copy = inside(one)
                if in_copy is None:
                    why = why or await asyncio.to_thread(
                        _kept_from_a_copy, one, target, copy, tool == "Read"
                    )
                elif (
                    copy.part
                    and one not in globbed
                    and not os.path.lexists(target)
                    and not copy.holds(in_copy)
                ):
                    # Another part, by its path in a copy of one part - why it is
                    # not there, rather than "not found".
                    why = why or NOT_IN_THE_PART.format(
                        path=in_copy, part=copy.part, project=copy.project
                    )
            if why:
                self._note(ctx, transcript, its, given, "denied", why, parent=under)
                return deny(why)
        # A look outside the project: never one of KOLONİ's own places.
        looks = {"Grep": "search", "Glob": "search", "LS": "list_dir"}
        for one in named:
            if inside(one)[1] is None:
                why = await self._native_outside(
                    ctx, transcript, under, looks.get(tool, "read_file"), one, inside(one)[0]
                )
                if why:
                    return deny(why)
        if tool in ("Grep", "Glob"):
            # KOLONİ's own checkout or record in the project (a folder that holds it, the
            # Desktop: `not_a_project` refuses one in it) is never opened by name; a search
            # of a folder that holds it would read it all - its .env, its logs. Refused at
            # every level, with the place to leave out.
            # (agy's searches come as Grep; Copilot is given none.)
            # shortcut: a glob that keeps the search off it is refused all the same; Codex's
            # own reads have no hook - refuse its searches too if it is ever given one.
            held = None
            for one in _searched(tool, given):
                with contextlib.suppress(OSError, ValueError):
                    folder = inside(one)[0].resolve()
                    held = held or Workspace(root).koloni_under(folder)
                    held = held or _koloni_in(folder, self.settings.runtime_root)
            if held is not None:
                why = KOLONI_IN_SEARCH.format(place=held)
                self._note(ctx, transcript, "search", given, "denied", why, parent=under)
                return deny(why)
        profiles = await asyncio.to_thread(_profiles_reached, tool, given, root, inside)
        if profiles:
            why = KOLONI_IN_SEARCH.format(place=profiles[0])
            self._note(ctx, transcript, "search", given, "denied", why, parent=under)
            return deny(why)
        return None
