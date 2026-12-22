"""A CLI asking leave for a tool of its own: the card that asks the user, or what answers instead -
a refusal, the permission level, the check of the user's own words or
Full auto's judge (`_approve`) - and a question asked in words (`_ask_leave`) - `ApprovalsMixin`."""

import asyncio
import json
import os
import re
from collections.abc import Callable, Sequence
from pathlib import Path, PurePath
from typing import TYPE_CHECKING

from sqlalchemy import select

from app import levels
from app.agent import asks_open
from app.agent.cards import _glob_could_take, _shared
from app.agent.chain import branch_held
from app.agent.ctx import UNSEEN_SUB, Ctx, _NobodyToAsk, _Transcript, _Watch
from app.agent.merge import _planned_edit
from app.agent.words import (
    ANSWER_PREFIX,
    ASKED_AGAIN,
    CANARY_REFUSED,
    CANARY_STOPPED,
    CHANGE_REJECTED,
    NOT_IN_A_COPY,
    NOT_IN_THE_PART,
    SHARED_WITH_PROJECT,
)
from app.db.models import Command, Conversation, FileChange, now
from app.extensions import mcp_client
from app.judge import injection, push_judge, risk_judge
from app.llm import own_check
from app.llm.agy_own import LEFT as LEFT_TO_AGY
from app.llm.codex_own import IN_READ_ONLY
from app.llm.model_native import (
    CLAUDE_READS,
    CLAUDE_RUNS,
    CLAUDE_SHELL_OUTPUT,
    CLAUDE_WRITES,
    INSIDE,
)
from app.llm.model_session import PREFIX
from app.shapes.serialize import command_event, file_change_out
from app.shell import own_port
from app.shell.command_facts import (
    CLI_REASON,
    CWD_ELSEWHERE,
    KOLONI_WRITE,
    OUTSIDE_HERE,
    READ_ONLY,
    SECRET_NAMED,
    STEERS,
    context_fact,
)
from app.shell.command_runner import CARRY_ON, refused_by_rule
from app.shell.commands import (
    harms,
    reaches_shared_git,
    search_reason,
    sends_canary,
    switches_branch,
    with_cwd,
)
from app.shell.web_reach import web_off_reason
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
    judged_in,
    not_written_as_named,
    opened,
    secret_files,
    secret_in_project,
    secret_named,
    sha256_text,
    standing_asks,
    standing_names,
    stands_over_later_turns,
)
from app.workspace.browser_profile import browser_own

if TYPE_CHECKING:
    from app.agent import AgentRunner

# What a CLI started read-only for its role is told when it tries its own (and before:
# `model_native.READ_ONLY_RULES`).
READ_ONLY_READS = "read files with the koloni server's read_file, list_dir and search instead"
READ_ONLY_WRITE = (
    "{who} was started read-only for the {role} role: its own {tool} is refused. Write the "
    "file with the koloni server's write_file or edit_file instead, not in any other way."
)
# What a CLI's own tool is refused with (`AgentRunner._approve`), and KOLONİ's edit a user
# declined: each a no to that action, not to the task.
NO_COMMANDS = "do not run it another way. " + CARRY_ON
NO_CHANGES = "the {role} role may not change files: do not change them another way. " + CARRY_ON
# Claude Code's own web reads, by the web tile that gives each (`_approve_read`).
CLAUDE_WEB_OF = {"web_search": "WebSearch", "http_request": "WebFetch", "read_page": "WebFetch"}
ONLY_READS = (
    "the {role} role has no {lacks}, and KOLONİ cannot tell what {tool} would change: do not "
    "use it, or anything else, to do the same. " + CARRY_ON
)

LEAVE_REJECTED = (
    "rejected: the user declined this. It is their decision on this step, not on "
    "the task: do not do it another way. " + CARRY_ON
)

# As `READ_AGAIN` (after a wait), for a CLI that asks leave for its own write tool: what it
# has read KOLONİ does not see, so it is told when the file changed while its request waited.
READ_AGAIN_ASKED = (
    "{name} has finished with {path}, and the file changed while this change waited "
    "for it: read it again, then make your change"
)

WAITED = "waited for {name} to finish with {path}"
# ...and to one that cannot wait in its hook (`own_check`).
HELD_NOW = (
    "another agent is at work on {path}: go on with something else, then read it again and make "
    "your change"
)
# What the row of a command its CLI's own check decides on says (as `levels.NOT_JUDGED`).
LEFT_TO_ITS_CHECK = "not judged by KOLONİ: left to Claude Code's own check"

OUTSIDE_THE_COPY = (
    "{path} is outside your working copy ({root}): you work on the copy of the project "
    "there, and on nothing else - name the file by its path in the copy"
)

KOLONI_IN_SEARCH = (
    "this search would read {place}, KOLONİ's own code or record, which is never opened: "
    "search a narrower folder that leaves it out"
)

REASON_CHARS = 1000  # of a CLI's reason for its command, as the judge is told it (`_cli_facts`)
CARD_CHARS = 20_000  # of a question asked in words (`_ask_leave`): longer, it is refused


# A tool whose files or command line KOLONİ's limits read where it is asked about them (`_approve`).
_READ_BY_KIND = frozenset({*CLAUDE_RUNS, *CLAUDE_SHELL_OUTPUT, *CLAUDE_WRITES, *CLAUDE_READS})


def _reached(given: object, port: int | None, key: str = "") -> tuple[str, list[str]]:
    """What a CLI's tool that is no command, write or read of a file is handed that KOLONİ's limits
    read, at any depth: the command lines (`command`, `CommandLine`), and the addresses with
    KOLONİ's own `port` - None: every address, those inside a text too (its Monitor's).
    shortcut: no prose (a sub-agent's prompt), no code, no path; docs/reference/known-limits.md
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
    address = re.fullmatch(r"\w+://\S+", text.strip()) or name.endswith(("url", "uri", "address"))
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


def _searched(tool: str, given: dict) -> str:
    """The place a CLI's own Grep or Glob looks in: its `path`, or "." for the folder it works in.
    For a Glob, the fixed part of its pattern (up to the first `*`, `?`, `[` or `{`) from there,
    unless that is absolute or starts with `~`: a pattern is a path too."""
    start = given.get("path") if isinstance(given.get("path"), str) and given["path"] else None
    if tool != "Glob" or not isinstance(given.get("pattern"), str):
        return start or "."
    base = re.split(r"[*?\[{]", given["pattern"])[0] or "."
    return (
        base
        if start is None or Path(base).is_absolute() or base.startswith("~")
        else str(Path(start) / base)
    )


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
        named: object = _searched(tool, given)
    else:
        named = next((given[k] for k in ("path", "file_path") if given.get(k)), None)
    if tool not in ("Grep", "Glob", "LS", "Read") or not isinstance(named, str):
        return []
    target, rel = inside(named)
    if rel is None or tool == "Read" and not target.is_dir():
        return []
    glob = given.get("glob") if tool == "Grep" else given.get("pattern") if tool == "Glob" else None
    return [
        one
        for one in secret_files(root)
        if browser_own(one.casefold().split("/")) and browser_profile.reached(rel, one, glob)
    ]


def _cli_facts(
    given: dict, root: Path, inside: Callable[[str], tuple[Path, str | None]]
) -> list[tuple[str, str]]:
    """What the judge is told of a CLI's own command beside its line (`_approve_command`): its
    reason, the paths it says it touches."""
    # Why it asks (Codex: to leave its sandbox, say) and where it says the command runs are
    # told to the judge (its reason as its agent's words, never read for anything else).
    asked = given.get("reason")
    facts: list[tuple[str, str]] = []
    if isinstance(asked, str) and asked:
        facts.append(context_fact("cli", CLI_REASON, asked[:REASON_CHARS]))
        if injection.scan(asked, "command"):  # (the only model text inside a fact)
            facts.append(("orders", risk_judge.ORDERS["reason"]))
    # What it says the command touches (Copilot: possiblePaths): each path judged as a read or
    # a write of it would be, each a fact.
    for one in [p for p in given.get("paths") or [] if isinstance(p, str) and p]:
        relative = inside(one)[1]
        if relative is None:
            facts.append(context_fact("outside", OUTSIDE_HERE, names=[one]))
        elif secret_named(one, relative):
            facts.append(context_fact("secret", SECRET_NAMED, names=[relative]))
        elif given.get("writes") and stands_over_later_turns(Workspace(root), relative):
            facts.append(context_fact("steering", STEERS, names=[relative]))
    return facts


class ApprovalsMixin:
    # --- a CLI asking leave for a tool of its own -----------------------------

    """The part of the agent runner that answers a CLI's request for leave to use a tool of its own:
    a command, a write or a read, each held to the role's limits and the permission level - and
    why any command waits for the user at every level, for git's sake or for its harm."""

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

    def _harm_asks(self: "AgentRunner", ctx: Ctx, plain: str, cwd: object = None) -> str:
        """Why a command waits for the user at every level; "" for none: its harm (`harms`: it
        deletes or overwrites, opens a secret file, names `.koloni` or another file that steers
        later turns, or sends something off this machine) - at Full auto too, by the user's rule
        that nothing else asks there, though there an instruction file alone is no harm. `plain`
        runs in `cwd` (run_command's), as `with_cwd` judges it."""
        return harms(with_cwd(plain, cwd), False)

    async def _runs_as_patch(
        self: "AgentRunner", ctx: Ctx, watch: "_Watch", arguments: str
    ) -> bool:
        """Whether a patch that Copilot runs as a command (`model_native._heredoc_patch`)
        is asked about as that patch, file by file (True), or as the command it is (False). Its
        shell still starts, so True only where no rule of a command that is not the user's word
        makes it a card, as `_approve` judges one: its role runs commands, it carries no reason of
        the CLI's own, the turn's planted test key (the canary) is not in it, it names no folder out
        of the one it works in (nor a share), and no search, web, working-copy, branch,
        shared-install or harm reason asks about it."""
        try:
            given = json.loads(arguments or "{}")
        except ValueError:
            return False
        command = given.get("command") if isinstance(given, dict) else None
        if not isinstance(command, str) or "run_command" not in ctx.tools or given.get("reason"):
            return False
        if (canary := self._canaries.get(ctx.run_id)) and sends_canary(
            json.dumps(given), canary, True
        ):
            return False
        root, copy, cwd = watch.view.root.resolve(), watch.copy, given.get("cwd")
        judged_in(copy.root if copy is not None else None)  # (its own tree)
        if isinstance(cwd, str) and far_or_device(cwd):
            return False  # (a share would be dialled: never looked at, asked about as a command)
        folder = root / cwd if isinstance(cwd, str) and cwd else root  # (a whole path stays one)
        try:
            where = folder.resolve().relative_to(root).as_posix()
        except (ValueError, OSError):
            return False
        searched = await asyncio.to_thread(search_reason, command, root, str(folder))
        return not (
            web_off_reason(command, self._off())
            or searched
            or copy is not None
            and (self._in_copy_asks(ctx, command, bool(copy.links), copy.root, where))
            or self._branch_asks(ctx, command, copy is not None)
            or self._shared_install(ctx, command, copy is not None and bool(copy.links))
            or self._harm_asks(ctx, command, where)
        )

    async def _approve(  # noqa: C901
        self: "AgentRunner", ctx: Ctx, transcript: "_Transcript", watch: "_Watch", arguments: str
    ) -> dict:
        """Answer a permission request of a CLI working with its own tools, as its protocol takes
        it: allow (what is allowed goes back exactly as it came: what was approved is what runs) or
        deny with words for the CLI. The role's limits first, then the conversation's permission
        rules, the user where they say so.
        Refused with no card, in this order: a request KOLONİ cannot read; a tool of a role run
        inside the CLI that its role does not give - KOLONİ's own tools among them. A tool of
        KOLONİ's own (`koloni_tool`) is then allowed, announced or not: it is judged where it runs.
        Any
        other tool is refused with no card where the CLI did not announce its use (leave is given
        for an announced tool use only); where it is not a write and its input carries the turn's
        planted test key (the turn is stopped).
        A command that names a folder to run in, from a CLI that does not report where its commands
        run, is a card at every level.
        A command goes to `_approve_command`, a write to `_approve_write`, any other tool first to
        `_approve_read`, which refuses some and asks the user about a path outside the project or a
        secret file. The output or end of a command it was let run (`CLAUDE_SHELL_OUTPUT`) is
        allowed where the role runs commands. What is left, where the CLI gives no reason of its
        own, is allowed with no further question (its own sub-agent too); else the user is asked
        in words (`_ask_leave`). In a Full access chat no card at all (`_ask_leave`, `_ask_outside`,
        the diff card allow, each on its row) - but what is kept in code: `.koloni`, KOLONİ's own
        data and browser profile, the role's tiles, the canary, `_limited`. Nor at either level for
        a CLI whose own check decides on its tools (`own_check`: Claude Code, Codex, agy Native -
        Codex asks at Full access and read-only alone, `codex_own`): those code limits alone, no
        judge - and each tool is on record before it runs, but one that writes in
        the folder it works in (read off the disk as it reports it) or ends a command of its."""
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
        watches = ctx.own_check and tool == "Monitor" and not given.get("command")
        if watches or ctx.own_check and tool not in _READ_BY_KIND:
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
                watch,
                tool=tool,
                given=given,
                under=under,
                deny=deny,
                root=root,
                copy=copy,
                inside=inside,
            )
        ) is not None:
            return refused
        shown = json.dumps(given, ensure_ascii=False)
        # (A woken answer's - one an agent's report started -, a tool of the user's own MCP servers
        # too: as in the answer the user typed; the owner, 14 Dec 2026. Such a tool goes unasked,
        # as in a Claude Code session: "Use my own Claude Code setup" is the user's choice; the
        # owner, 19 Dec 2026.)
        # Why it asks (a CLI that gives a reason) makes it a card - a read too
        # (Copilot's, to go outside its sandbox). A sub-agent the CLI opens by itself is no card
        # (the owner, 22 Dec 2026: none when an agent is opened).
        # shortcut: an input over the card's size (`CARD_CHARS`) is refused, not asked.
        if ctx.own_check or not given.get("reason"):
            if ctx.own_check or tool.startswith("mcp__"):
                # What goes out to a server of the user's is on record from now: one whose end
                # never comes (it died, a Stop) is closed "interrupted" (`_settle_watch`).
                watch.asked_other[use_id] = self._note(
                    ctx,
                    transcript,
                    re.sub(r"[^A-Za-z0-9_-]", "_", f"{cli}__{tool}")[:64],
                    given,
                    None,
                    None,
                    parent=under,
                )
            return allow  # (any other is recorded when it reports it done)
        return await self._ask_leave(
            ctx,
            transcript,
            watch,
            use_id,
            tool,
            given,
            allow,
            deny,
            f"{who} wants to use its own tool {tool}: {shown}",
        )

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
        the words the CLI is told. One that names no command (its Monitor watching something else)
        is refused. A command is judged as KOLONİ's own are, in the folder it runs in where that is
        known: it is a card at every level where a reason of KOLONİ's own applies - among them web
        access that is off, a search of a folder that holds a secret, a path it names outside the
        folder or at a secret file, or one it may write that tells later turns what they may do, a
        working-copy, branch or shared-install rule, a folder out of the one it works in, or one to
        read in only named by its full path - or where the CLI gives one itself. A harm
        (`_harm_asks`: a delete, an overwrite, a send off this machine) is a card at every level
        too. Else Full auto's judge decides. Its
        paths
        and addresses, where the CLI reports them, are judged too. A role that may not run commands
        is refused; one started read-only is told to read with KOLONİ's tools. A no is final for
        this call, in KOLONİ's own words."""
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
        # start elsewhere; and a Copilot command KOLONİ read to start a new shell in the project -
        # `new_shell`, read only where the input is KOLONİ's own, "cli", never the model's:
        # `model_native._ShellPatches` - or, in its worktree too, one KOLONİ's own prefix puts at
        # the root at its hook, `at_root`) or not known (None: `with_cwd`). A cwd the
        # model wrote (agy's) is judged as not known as well.
        kind = getattr(ctx.model, "cwd_from", "none")
        new_shell = kind == "cli" and given.get("new_shell") is True
        at_root = new_shell and (copy is None or given.get("at_root") is True)
        unnamed = "." if under is None and (kind == "root" and tool == "Bash" or at_root) else None
        claimed = kind == "model" and isinstance(cwd, str) and bool(cwd)
        # (a share's or a device's folder is never looked at - a share would be dialled: the
        # judge is told where it runs by its words alone, `CWD_ELSEWHERE`)
        far = isinstance(cwd, str) and far_or_device(cwd)
        # An address the CLI says it may reach (Copilot's possibleUrls) counts as in the line.
        urls = [one for one in given.get("urls") or [] if isinstance(one, str)]
        web_off = web_off_reason(" ".join([command, *urls]), self._off())
        where = inside(cwd)[1] if isinstance(cwd, str) and cwd else "."
        # (Judged in its folder, as in the project: the path to the project names no protected
        # folder. One out of it is judged as the CLI gave it, and the judge told so.)
        at = (cwd if where is None else where) if isinstance(cwd, str) and cwd else unnamed
        at = None if far else at
        noted = {"command": command, **({"cwd": cwd} if cwd else {})}
        if "run_command" not in ctx.tools:
            self._note(
                ctx,
                transcript,
                "run_command",
                noted,
                "denied",
                f"the {ctx.role} role may not run commands",
                parent=under,
            )
            # One started read-only reads with KOLONİ's tools - Codex looks at files
            # only by running commands, and is not to stop at this no.
            return deny(
                f"the {ctx.role} role may not run commands; "
                + (READ_ONLY_READS if reads_only(ctx.model, ctx.tools) else NO_COMMANDS),
                fixed=True,
            )
        # Web off on the Tools page, a change of `.koloni`, a stop of KOLONİ: never run; else its
        # own check decides (`own_check`; on its own push too), or Full auto's judge (where it runs:
        # its copy, else the project).
        seen = copy.root if copy is not None else root
        judged = await self._limited(ctx, command, at, urls, seen)
        if judged is None and ctx.own_check:
            # (as it runs: one started before the chat was raised is on its own check still)
            full = self._full_access(ctx) and not checked
            agy = getattr(ctx.model, "command", "") == "agy"
            left = LEFT_TO_AGY if agy else LEFT_TO_ITS_CHECK
            left = IN_READ_ONLY if reads_only(ctx.model, ctx.tools) else left
            why = levels.NOT_JUDGED if full else left
            judged = {"kind": "risk", "verdict": "off", "why": why, "model": "", "looked": False}
        elif judged is None:
            facts = _cli_facts(given, root, inside)
            # (Its paths are read from where it says it runs: a part's folder, say.)
            named = isinstance(cwd, str) and cwd and not (claimed or far)
            here = str(inside(cwd)[0]) if named else "."
            facts += await self._searched(command, root, here)
            if where is None:
                facts.append(context_fact("outside", CWD_ELSEWHERE, names=[str(cwd)]))
            # One that names a folder to read in only by its full path: the judge is told.
            if (read_only := self._read_named(ctx, command)) is not None:
                facts.append(context_fact("outside", READ_ONLY, names=[str(read_only)]))
            facts += self._command_context(
                ctx,
                command,
                where,
                self._works_in(ctx) if copy else None,
                bool(copy and copy.links),
                copy.root if copy is not None else None,
            )
            judged = await self._risk_judged(
                ctx,
                command,
                at,
                seen,
                facts,
                exempt=False,
                known=at is not None and not claimed,
                cli=True,  # (its own shell: a push there is never on the user's word - `pinned`)
            )
        call_id = self._note(ctx, transcript, "run_command", noted, None, None, parent=under)
        if not ctx.own_check:
            await self._why_on(ctx, call_id, command, None if claimed else at, seen, "", judged)
        allowed, command_id = await self.commands.ask_for(
            ctx.run_id,
            ctx.cid,
            ctx.agent_id,
            call_id,
            command,
            web_off=bool(web_off),
            # (One out of the folder it works in: as the CLI gave it. Where it gave none:
            # `unnamed` - "." for Claude Code's Bash tool, whose every call starts in the project
            # (`ClaudeNativeClient.cwd_from`, measured), and Copilot's in a new shell; None for
            # one whose shell may stand anywhere: its PowerShell and Monitor, Codex or agy
            # without one, and Copilot's other commands - its 1.0.91 sends no cwd
            # (measured 24 Oct 2026). Its paths are then judged at the root all the same:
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
        (Copilot's own request after its hook's, saying more: `CopilotNativeClient._permit`): the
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

    async def _approve_write(  # noqa: C901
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
        the words the CLI is told. Refused, nobody asked: by the role (`_write_by_role`); in a
        working copy, a path outside the copy, one the copy leaves out, one shared with the project
        or not of its part - the user is asked once, for what is in the copy, when its work is over;
        a device, a stream, or a file with other hard links (as for KOLONİ's own write tools). A
        path outside the project goes through `_native_outside`. Asked in words whatever the level:
        a change of the CLI's own settings (`.claude`, `.mcp.json`, `.claude.json`), which decide
        what it may do without asking. A file another agent holds is waited for, and the request is
        refused if the file changed meanwhile (`_write_claim`). The change is asked about on a card
        with its diff where a standing file (one that tells later turns what they may do) asks at
        the chat's level, or where the CLI gives a reason - in a working copy only
        where it gives one; otherwise, in the project, it is allowed and recorded when the CLI
        reports it done, and outside it is recorded at once as approved. A change KOLONİ cannot work
        out as a diff is asked in words, or, outside the project at a level that does not ask,
        allowed with no record of its own. A CLI whose own check decides (`own_check`) meets the
        refusals alone, no card."""
        named = str(given.get("file_path") or given.get("notebook_path") or "")
        if (
            no := self._write_by_role(
                ctx, transcript, watch, tool=tool, under=under, deny=deny, who=who, named=named
            )
        ) is not None:
            return no
        target, relative = inside(named)
        if copy is not None:
            # In a working copy only what will be taken into the project is written:
            # nothing outside the copy (the project itself least of all), nothing in
            # a folder it shares with the project or leaves out - as for KOLONİ's
            # own write tools. Refused, not asked about: the user is asked once, for
            # what is in the copy, when its work is over.
            # (By the folders' names as Windows reads them: `dist./x` is in `dist`.)
            parts = (relative or "").split("/")
            left_out = copies.under(parts, copies.NOT_COPIED)
            why = (
                NOT_IN_A_COPY.format(path=relative, name=left_out)
                if left_out
                else SHARED_WITH_PROJECT.format(path=relative or named)
                if _shared(copy, target) or copies.under(parts, copies.LINKED)
                else OUTSIDE_THE_COPY.format(path=named, root=root)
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
            # (Not in a working copy: refused above.) In a folder the project also
            # works in, or one the user allows, it is a file like the project's: on
            # record by its full path, and asked about as the level says.
            why = await self._native_outside(ctx, transcript, under, "edit_file", named, target)
            if why:
                return deny(why, fixed=ctx.own_check)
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
            return deny(why, fixed=ctx.own_check)
        # As for KOLONİ's own write tools, at any depth and as Windows opens the name
        # (outside the project: wherever in that folder's path).
        standing = stands_over_later_turns(Workspace(root), relative)
        # (no card there - but `.koloni` stays KOLONİ's: refused)
        full = ctx.own_check or self._full_access(ctx)
        # (by its path where the CLI works - a copy's own tree may stand in a `.koloni` of its own)
        if full and ".koloni" in (standing, *standing_names(PurePath(relative).parts)):
            why = risk_judge.NOT_RUN.format(why=KOLONI_WRITE)
            self._note(
                ctx, transcript, "edit_file", {"path": relative}, "denied", why, parent=under
            )
            return deny(why, fixed=True)
        if standing in (".claude", ".mcp.json", ".claude.json") and not ctx.own_check:
            # What it is allowed to do next time is decided there: never without asking.
            return await self._ask_leave(
                ctx,
                transcript,
                watch,
                use_id,
                tool,
                given,
                allow,
                deny,
                f"{who} wants to change Claude Code's settings ({relative}), which decide "
                f"what it may do without asking: {json.dumps(given, ensure_ascii=False)}",
            )
        # Why it asks (Codex: for more than its sandbox gives, say): shown with it, and
        # it makes the change one to ask about at every level.
        reason = None if ctx.own_check else given.get("reason")
        # The file is this agent's from here on, as for KOLONİ's own write tools:
        # held by another agent, the request waits - and is refused afterwards if the
        # file is no longer what it was when the CLI asked.
        if (
            no := await self._write_claim(
                ctx, transcript, watch, under=under, deny=deny, target=target, relative=relative
            )
        ) is not None:
            return no
        asks = (standing_asks(standing) or bool(reason)) and (copy is None or bool(reason))
        asks = asks and not full
        if not asks and not outside:
            # Written by the CLI; recorded when it reports it done. In a working copy
            # at every level: the user is asked once, when the copy is taken in.
            return allow
        planned = await asyncio.to_thread(_planned_edit, target, tool, given)
        if planned is None and not asks:
            # shortcut: a change outside the project that cannot be worked out from
            # the request (a notebook, an edit that does not match) is made with no
            # record of its own - no look covers that folder; look there if needed.
            return allow
        if planned is None:
            shown = json.dumps(
                {k: v for k, v in given.items() if k != "file_path"}, ensure_ascii=False
            )
            # shortcut: Codex's patch to a file that is there is asked here, in words
            # with its whole diff; apply the diff to show it as a change if that is wanted.
            return await self._ask_leave(
                ctx,
                transcript,
                watch,
                use_id,
                tool,
                given,
                allow,
                deny,
                f"{who} wants to use its {tool} tool on {relative} (KOLONİ cannot "
                f"show this one as a diff): {shown}",
            )
        before, after = planned
        call_id = self._note(
            ctx,
            transcript,
            "edit_file" if before is not None else "write_file",
            {"path": relative, **({"reason": reason} if reason else {})},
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
        decision = "approve"  # (outside the project, at a level that does not ask)
        if asks:
            future: asyncio.Future[str] = asyncio.get_running_loop().create_future()
            self._decisions[change_id] = future
            self._update_run(ctx.run_id, ctx.cid, status="waiting_approval")
            try:
                decision = await self._users_word(ctx, future, self._change_heard(ctx, change_id))
            finally:
                self._decisions.pop(change_id, None)
                self._update_run(ctx.run_id, ctx.cid, status="running")
        if decision == "reject":
            self._mark_change(ctx, change_id, "rejected")
            why = CHANGE_REJECTED.format(path=relative)
            self._set_call(ctx.cid, call_id, status="denied", result=why, ended_at=now())
            return deny(why, fixed=True)
        # The yes is on record now, also where no place was waited for: the CLI
        # makes the change itself, and may be a while about it - or never do.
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
        too: its tiles, as any role's), and an agent started read-only (it writes with KOLONİ's
        write tools). Returns the refusal as `deny` gives it, or None where none applies."""
        if not any(name in ctx.tools for name in WRITE_TOOLS):
            self._note(
                ctx,
                transcript,
                "edit_file",
                {"path": named},
                "denied",
                f"the {ctx.role} role may not change files",
                parent=under,
            )
            return deny(NO_CHANGES.format(role=ctx.role), fixed=True)
        if reads_only(ctx.model, ctx.tools):
            # Started read-only, it writes with KOLONİ's write tools, not its own.
            why = READ_ONLY_WRITE.format(who=who, role=ctx.role, tool=tool)
            self._note(ctx, transcript, "edit_file", {"path": named}, "denied", why, parent=under)
            return deny(why, fixed=True)
        return None

    async def _write_claim(
        self: "AgentRunner",
        ctx: Ctx,
        transcript: "_Transcript",
        watch: "_Watch",
        *,
        under: str | None,
        deny: Callable[..., dict],
        target: Path,
        relative: str,
    ) -> dict | None:
        """`_approve_write`'s claim on the file, as for KOLONİ's own write tools: a file another
        agent holds is waited for. Returns the refusal where waiting would never end, or the file
        changed while this request waited (the CLI must read it again); None: claimed. A CLI asked
        in its hook (`own_check`) does not wait: past the hook's own limit (not measured) its tool
        would run all the same - it is told to come back to the file, as Codex is."""
        asked_at = await asyncio.to_thread(copies.digest, target, follow=True)
        waiting: list[str] = []

        def began() -> None:
            if ctx.own_check:
                raise ToolError(HELD_NOW.format(path=relative))
            waiting.append(
                self._note(
                    ctx, transcript, "edit_file", {"path": relative}, None, None, parent=under
                )
            )

        try:
            waited = await self._claim(ctx, relative, hold=watch.hold, began=began)
        except ToolError as exc:
            # Waiting would never end: said at once, or when the file went on to
            # an agent that waits for this one.
            if waiting:
                self._set_call(
                    ctx.cid, waiting[0], status="failed", result=f"error: {exc}", ended_at=now()
                )
            else:
                self._note(
                    ctx,
                    transcript,
                    "edit_file",
                    {"path": relative},
                    "failed",
                    f"error: {exc}",
                    parent=under,
                )
            return deny(str(exc), fixed=not waiting)
        if waited:
            changed = await asyncio.to_thread(copies.digest, target, follow=True) != asked_at
            why = READ_AGAIN_ASKED.format(name=waited, path=relative)
            self._set_call(
                ctx.cid,
                waiting[0],
                ended_at=now(),
                status="failed" if changed else "succeeded",
                result=f"conflict: {why}" if changed else WAITED.format(name=waited, path=relative),
            )
            if changed:
                return deny(why)
        return None

    async def _approve_read(  # noqa: C901
        self: "AgentRunner",
        ctx: Ctx,
        transcript: "_Transcript",
        watch: "_Watch",
        *,
        tool: str,
        given: dict,
        under: str | None,
        deny: Callable[..., dict],
        root: Path,
        copy: copies.Copy | None,
        inside: Callable[[str], tuple[Path, str | None]],
    ) -> dict | None:
        """`_approve`'s refusals of any other tool, a read's above all: None where none refuses it,
        and `_approve` goes on. Refused: a tool KOLONİ does not know (an MCP server of the user's, a
        sub-agent), for a role not allowed both to run commands and to change files; in a working
        copy, a read outside the copy (what the copy shares with the project may be read) or of
        another part; outside the project, a path outside the folders it also works in, unless the
        user allows it, and never what KOLONİ never opens; a Grep or Glob over a folder that holds
        KOLONİ's own checkout or record, at every level, with the place to leave out. Then
        `_secret_reads`, but for a CLI whose own check decides (`own_check`)."""
        lacks = [
            what
            for what, has in (
                ("Run commands tile", "run_command" in ctx.tools),
                ("write tiles", any(name in ctx.tools for name in WRITE_TOOLS)),
            )
            if not has
        ]
        # (Its web reads write nothing: let through where the role holds that web tile.)
        reach = any(tool == CLAUDE_WEB_OF.get(tile) for tile in ctx.tools if tile in CLAUDE_WEB_OF)
        if tool not in CLAUDE_READS and not reach and lacks:
            # A tool KOLONİ does not know - an MCP server of the user's, a sub-agent - may
            # write or run anything. A role that may not do both gets none of them.
            self._note(
                ctx,
                transcript,
                re.sub(
                    r"[^A-Za-z0-9_-]", "_", f"{getattr(ctx.model, 'command', 'claude')}__{tool}"
                )[:64],
                given,
                "denied",
                f"the {ctx.role} role has no {' nor '.join(lacks)}",
                parent=under,
            )
            return deny(ONLY_READS.format(role=ctx.role, tool=tool, lacks=" nor ".join(lacks)))
        if copy is not None and tool in CLAUDE_READS:
            # It asks about a read only where it leaves its own folders. Out of a working
            # copy that is the project itself, or anywhere: read in the copy, or in what
            # the copy shares with the project.
            named = next(
                (
                    given[key]
                    for key in ("file_path", "path", "notebook_path")
                    if isinstance(given.get(key), str) and given[key]
                ),
                None,
            )
            why = None
            # (A Glob's pattern is a path too: `../../**` or a full one looks outside.)
            glob_at = _searched(tool, given) if tool == "Glob" else None
            if named and inside(named)[1] is None and not _shared(copy, inside(named)[0]):
                why = OUTSIDE_THE_COPY.format(path=named, root=root)
            elif glob_at and inside(glob_at)[1] is None and not _shared(copy, inside(glob_at)[0]):
                why = OUTSIDE_THE_COPY.format(path=given.get("pattern"), root=root)
            elif (
                named
                and copy.part
                and (in_copy := inside(named)[1]) is not None
                and not (os.path.lexists(inside(named)[0]))
                and not copy.holds(in_copy)
            ):
                # Another part, by its path in a copy of one part - why it is
                # not there, rather than "not found".
                why = NOT_IN_THE_PART.format(path=in_copy, part=copy.part, project=copy.project)
            if why:
                self._note(
                    ctx,
                    transcript,
                    re.sub(
                        r"[^A-Za-z0-9_-]", "_", f"{getattr(ctx.model, 'command', 'claude')}__{tool}"
                    )[:64],
                    given,
                    "denied",
                    why,
                    parent=under,
                )
                return deny(why)
        if copy is None and tool in CLAUDE_READS:
            # A look outside the project, as for KOLONİ's own tools: in a folder it also
            # works in, or one the user allows - never one KOLONİ never opens.
            named = [
                given[key]
                for key in ("file_path", "path", "notebook_path")
                if isinstance(given.get(key), str) and given[key]
            ]
            if tool == "Glob" and isinstance(given.get("pattern"), str):
                named.append(_searched(tool, given))
            looks = {"Grep": "search", "Glob": "search", "LS": "list_dir"}

            def opens(one: str) -> bool:
                try:
                    opened(str(inside(one)[0]))
                    return True
                except (WorkspaceError, OSError):
                    return False

            # What KOLONİ never opens is refused before the user is asked about the rest.
            for one in sorted(named, key=opens):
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
            try:
                folder = inside(_searched(tool, given))[0].resolve()
                held = Workspace(root).koloni_under(folder)
                if held is None and ctx.own_check:  # (outside: no judge is told what it holds)
                    held = _koloni_in(folder, self.settings.runtime_root)
            except (OSError, ValueError):
                held = None
            if held is not None:
                why = KOLONI_IN_SEARCH.format(place=held)
                self._note(ctx, transcript, "search", given, "denied", why, parent=under)
                return deny(why)
        profiles = await asyncio.to_thread(_profiles_reached, tool, given, root, inside)
        # (KOLONİ's own: no card to ask it on)
        if profiles and (ctx.own_check or self._full_access(ctx)):
            why = KOLONI_IN_SEARCH.format(place=profiles[0])
            self._note(ctx, transcript, "search", given, "denied", why, parent=under)
            return deny(why)
        if ctx.own_check:
            return None
        return await self._secret_reads(
            ctx,
            transcript,
            watch,
            tool=tool,
            given=given,
            under=under,
            deny=deny,
            inside=inside,
            held=profiles,
        )

    async def _secret_reads(
        self: "AgentRunner",
        ctx: Ctx,
        transcript: "_Transcript",
        watch: "_Watch",
        *,
        tool: str,
        given: dict,
        under: str | None,
        deny: Callable[..., dict],
        inside: Callable[[str], tuple[Path, str | None]],
        held: Sequence[str] = (),
    ) -> dict | None:
        """`_approve_read`'s secret files, each on the user's word: a read of a secret file in the
        folder the CLI works in is allowed only once the user says so, each time, for each one it
        would open (`_ask_outside`). That covers its Read by path and its Grep by path, or over a
        folder by each secret file there its `glob` could take, as the project's last look listed
        them; Glob and LS, which only list names, are not asked - but for KOLONİ's browser profile
        a search or a listing reaches (`held`: `_profiles_reached`), asked for any of them, as a
        shell's search of it is. Returns the refusal for the first one not allowed; None: all
        were."""
        secrets = list(held)
        if tool in CLAUDE_READS and tool not in ("Glob", "LS"):  # (those two only list names)
            # A secret in the folder it works in, as for KOLONİ's own read_file: read only
            # on the user's word, each time - each one it would open. Every read reaches here
            # through its hook: its Read by its path; its Grep by its path, and over a
            # folder (its own, or the whole one) by each secret file there its `glob` could
            # take, as the project's last look listed them (`ProjectView`).
            # shortcut: a secret in a folder that look leaves out (dist, build) is not seen.
            # (A search over KOLONİ's own checkout or record in the project was refused:
            # `_approve_read`.)
            secrets += [
                one
                for one in (given.get(key) for key in ("file_path", "path", "notebook_path"))
                if isinstance(one, str)
                and one
                and inside(one)[1] is not None
                and secret_named(one, str(inside(one)[1]))
            ]
            searched, start = (
                inside(str(given.get("path") or ".")) if tool == "Grep" else (None, None)
            )
            if searched is not None and start is not None and searched.is_dir():
                async with watch.looking:
                    listed = watch.view.paths()
                secrets += [
                    rel
                    for rel in sorted(listed)
                    if secret_in_project(rel)
                    and (start == "." or rel.startswith(f"{start}/"))
                    and _glob_could_take(given.get("glob"), rel)
                ]
        for one in dict.fromkeys(secrets):
            call_id = self._note(
                ctx, transcript, "read_file", {"path": one}, None, None, parent=under
            )
            try:
                await self._ask_outside(ctx, call_id, one, None)
            except _NobodyToAsk as exc:
                self._set_call(ctx.cid, call_id, status="denied", result=str(exc), ended_at=now())
                return deny(str(exc))
            self._set_call(
                ctx.cid,
                call_id,
                status="succeeded",
                ended_at=now(),
                result=f"allowed: {one}, a secret file, this once",
            )
        return None

    async def _ask_leave(
        self: "AgentRunner",
        ctx: Ctx,
        transcript: "_Transcript",
        watch: "_Watch",
        use_id: str,
        tool: str,
        given: dict,
        allow: dict,
        deny,
        question: str,
    ) -> dict:
        """Ask the user in words (Allow or Deny) about a tool KOLONİ cannot show as a diff or a
        command: allow, or deny with `LEAVE_REJECTED`. The question is shown whole; one too long for
        a card (`CARD_CHARS`) is refused, never cut short: what is after the cut would be allowed
        unseen."""
        cli = getattr(ctx.model, "command", "claude")
        name = re.sub(r"[^A-Za-z0-9_-]", "_", f"{cli}__{tool}")[:64]
        full = self._full_access(ctx)  # (no card in a Full access chat: on its row, as it goes)
        if len(question) > CARD_CHARS and not full:  # (none to show it on there: it runs)
            refused = (
                f"too long to show on a card whole ({len(question)} characters): make "
                "it in smaller parts"
            )
            self._note(ctx, transcript, name, given, "denied", refused, parent=watch.under(use_id))
            return deny(refused)
        call_id = self._note(ctx, transcript, name, given, None, None, parent=watch.under(use_id))
        if full:
            self._set_call(ctx.cid, call_id, why_asked=levels.NOT_JUDGED)
            watch.asked_other[use_id] = call_id
            return allow
        # Headed as KOLONİ's own: what does not show in it (the CLI's words: a path, the
        # tool's inputs) is written out, as where a call of an MCP server's tool is asked about.
        _status, answer = await self._ask_user(
            ctx,
            call_id,
            {"question": mcp_client.visible(question), "options": ["Allow", "Deny"]},
            leave=True,
        )
        if answer.removeprefix(ANSWER_PREFIX).strip().casefold() == "allow":
            watch.asked_other[use_id] = call_id
            return allow
        why = LEAVE_REJECTED
        self._set_call(ctx.cid, call_id, status="denied", result=why, ended_at=now())
        return deny(why, fixed=True)
