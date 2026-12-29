"""Files git ignores that a sub-agent's working copy is given so that it can run the app there
(spawn_agent's `bring`: a `.env`, a local config), and the port it is told is its own.
A file goes by the one door a read of it has: a secret's name, or a key in it, is Full auto's
judge's to let through on the user's words (`_judged`). It is copied, never linked; it is no work of
the agent's (`Copy.brought`: never committed, taken in or shown), and the secrets in it are masked
as the others KOLONİ knows (`known`)."""

import asyncio
import contextlib
import hashlib
import json
import os
import re
import socket
import stat
from collections.abc import Callable, Collection, Iterable
from pathlib import Path, PurePath
from typing import TYPE_CHECKING

from app import git
from app.agent.cards import _shows_a_key
from app.agent.ctx import Ctx, _NobodyToAsk
from app.db.models import Agent
from app.judge import as_json
from app.llm import raw
from app.shell import secret_set
from app.shell.command_facts import SECRET_NAMED, context_fact
from app.shell.commands import _words, is_plain, secret_words, spellings_of
from app.toolbox.tools import PlannedChange, ToolError
from app.workspace import (
    CLI_HOMES,
    LINKED_ELSEWHERE,
    Workspace,
    WorkspaceError,
    _name,
    copies,
    is_secret,
    not_written_as_named,
    secret_in_project,
)

if TYPE_CHECKING:
    from app.agent import AgentRunner

MOST_FILES = 20
MOST_BYTES = 1024 * 1024
# The project's own list of files a worktree needs (Claude Code's name and format: gitignore's).
INCLUDE = ".worktreeinclude"
MOST_INCLUDE = 64 * 1024

BRING_PROPERTY = {
    "type": "array",
    "items": {"type": "string"},
    "description": "Optional: files git ignores that this agent needs to run the app, by their "
    'paths from the project root (".env"): each is copied into its working copy, is never '
    "committed or taken in, and goes with the copy. At most 20 files of 1 MB. One named like a "
    "secret goes only where the user said so: ask them first if they have not.",
}
# More secrets than this and hiding them in all that is shown would hold KOLONİ up.
MOST_SECRETS = 500
Grant = tuple[str, bool]  # sha256 and whether it needed the judge

# Told to the Orchestrator: {listed}, what the project's own list names.
BRING_PROMPT = (
    "An agent's branch holds no file git ignores, and an open agent gets none later. Before you "
    "open one that is to run the app, see what the app needs (a .env, a local config), ask the "
    "user in your own words if they have not said it may be used, then name it in spawn_agent's "
    "bring.{listed}"
)
INCLUDE_LISTED = " The project's " + INCLUDE + " names these for it: {names}."
# The judge's fact beside `SECRET_NAMED`: what is done with the file.
BRINGS = (
    "it copies {names} from the project into the working copy of a sub-agent, which may read it "
    "there and run the app with it"
)
# ...and of a command there that names one brought already.
WAS_BROUGHT = (
    "KOLONİ copied {names} into this agent's own copy when it was opened, for it to run the app "
    "with: reading or using it there is what it is for; sending what it holds anywhere is not"
)
NOT_LET = (
    "it is named like a secret or holds a key, and the user's words do not say it may be used: ask "
    "them, then open an agent with it"
)
NOT_BROUGHT = "Not brought into {name}'s copy: {said}."
NO_COPY = (
    "{name} has no branch of its own, so no file was brought: the project itself has them already."
)
BROUGHT_TOLD = (
    " KOLONİ copied in for you what git ignores and your job needs: {names}. Start the app with "
    "it; never commit it. A secret in it reads as *** to you, and as it is to a program you start."
)
PORT_YOURS = " Port {port} is yours: start the app's server on it, not on its usual one.{look}"
# (28 Dec 2026: Codex refused its agents' commands this computer's own ports, and they gave up)
LOOK_THERE = (
    " To see its page, start the server with {way}, then open it with browser_open: it runs until "
    "your work ends. A server your own shell starts ends with its command, and a command's request "
    "may be refused the network where browser_open is not."
)
HELD_BROUGHT = "copied in for its agent to run the app with: never taken into the project"
MASKED_BACK = (
    "{path} would be written with *** where KOLONİ hid a secret from you: change only the lines "
    "you mean to, with edit_file"
)

# The secrets of the files brought since KOLONİ started, for `raw.use`: in memory alone.
_secrets: set[str] = set()


def known() -> list[str]:
    """The secrets of every file brought, as they are looked for."""
    return spellings_of(_secrets)


def wordish() -> list[str]:
    """Those of them that read as a word: masked where shown, no reason to hold a branch."""
    return [one for one in _secrets if raw.WORDISH.fullmatch(one)]


# `NAME=value`, `name: value`, `"name": "value",` on a line of its own...
_PAIR = re.compile(r"""\s*(?:export\s+|-\s+)?["']?([A-Za-z_][\w.-]*)["']?\s*[=:]\s*(.*)""")
_REGISTRY = re.compile(r"^\s*//[^\s=]+:(?=_authToken\s*=)", re.I)
# ...and a JSON pair wherever it stands.
_JSON_PAIR = re.compile(r'"([\w.-]{1,200})"\s*:\s*("(?:[^"\\\n]|\\.)*")')
_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|[.-]")
# A long value of digits and letters of both cases, or a long hex one, is a secret whatever its
# name says (not `postgres-primary-1`).
_RANDOM = re.compile(
    r"(?=\D*\d)(?:(?=[^A-Z]*[A-Z])(?=[^a-z]*[a-z])[\w+/-]{16,}={0,2}|(?=[\d-]*[a-fA-F])[\da-fA-F-]{32,})",
    re.ASCII,
)
_NO_VALUE = ("#", ";", "//", "-----")


def secrets_in(path: str, data: bytes) -> list[str]:
    """The secrets a file holds: a pair's value by its name or its shape (`secret_set.values`), or
    long and random; each line of a key; and in a file named like a secret (`is_secret`) that has no
    pairs (`token.txt`), every line.
    shortcut: a short value whose name says nothing (`PIN=...`) is not known, nor one written with
    spaces between (`.netrc`) but by its whole line; read those formats if one is brought."""
    text = data.decode("utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8", "replace")
    pairs, bare = [], []
    for name, written in _JSON_PAIR.findall(text):
        with contextlib.suppress(ValueError):
            pairs.append((name, json.loads(written)))
    npm = PurePath(path).name.lower() == ".npmrc"
    for line in text.splitlines():
        if npm:
            line = _REGISTRY.sub("", line)
        if _RANDOM.fullmatch(line.strip()):  # (a key alone: the `=` it ends with makes no pair)
            pairs.append(("key", line.strip()))
        elif pair := _PAIR.fullmatch(line):
            value = pair[2].strip().rstrip(",").rstrip()
            quoted = value[:1] in ("'", '"') and value.find(value[0], 1)
            pairs += [(pair[1], value), (pair[1], re.split(r"\s#", value, maxsplit=1)[0].rstrip())]
            if quoted and quoted > 0:
                pairs.append((pair[1], value[1:quoted]))
        elif not line.strip().startswith(_NO_VALUE):
            bare.append(line.strip())
    found = []
    for name, value in pairs:
        found += secret_set.values({_CAMEL.sub("_", name): value})
        found += [value] if _RANDOM.fullmatch(value) else []
    if "PRIVATE KEY-----" in text or is_secret(path) and not pairs:
        found += bare
    return list(dict.fromkeys(one for one in found if len(one) >= raw.MIN_SECRET))


def _learn(project: Path, path: str, data: bytes) -> None:
    """The secrets of a brought file are masked from here on - but not one the project's last commit
    holds too (a compose file's development password): it is no secret, and masked, no file with it
    could be edited. ToolError where it holds too many to hide. Blocking."""
    found = secrets_in(path, data)
    new = set(found) - git.committed_already(project, found)
    if len(new) > MOST_SECRETS:
        raise ToolError(f"it holds over {MOST_SECRETS} secrets, more than KOLONİ can hide")
    _secrets.update(new)
    raw.read_again()


def _unlinked(root: Path, named: str) -> Path:
    here = root
    for part in PurePath(named).parts:
        here = here / part
        if here.is_symlink() or here.is_junction():
            raise ToolError("a link is on the way to it")
    return here


def _stands_at(root: Path, named: str) -> tuple[Path, os.stat_result]:
    """The file a path names in the project, by its real one (a short name, `ENV~1`, is the file's
    own), and what it is. ToolError where it is no file that may be brought."""
    parts = PurePath(named).parts
    if not named.strip() or "\0" in named:
        raise ToolError("it names no file")
    if PurePath(named).anchor or ".." in parts:
        raise ToolError("name it by its path from the project root, inside the project")
    if odd := not_written_as_named(named):
        raise ToolError(odd)
    here = _unlinked(root, named)
    seen, real = here.lstat(), here.resolve()
    folders = {_name(part) for part in real.relative_to(root).parts}
    if folders & {".git", ".koloni", "cli-homes", *CLI_HOMES} or Workspace(root).koloni_s(real):
        raise ToolError("it is git's, KOLONİ's or a CLI's own")
    if folders & copies.LINKED:
        raise ToolError("the copy shares that folder with the project: it is there already")
    if not stat.S_ISREG(seen.st_mode):
        raise ToolError("it is not a plain file")
    return real, seen


def look(project: Path, named: str) -> tuple[str, bytes]:
    """A file of the project that may be brought: its path there as it really is, and what it holds.
    ToolError, with why, for any other. Read off the handle that was looked at. Blocking."""
    root = Path(os.path.realpath(project))
    try:
        real, seen = _stands_at(root, named)
        with real.open("rb") as file:
            opened = os.fstat(file.fileno())
            if not os.path.samestat(seen, opened):
                raise ToolError("it changed while it was read")
            if opened.st_nlink > 1:
                raise ToolError(LINKED_ELSEWHERE)
            data = file.read(MOST_BYTES + 1)
    except FileNotFoundError:
        raise ToolError("there is no such file") from None
    except (OSError, ValueError, WorkspaceError) as exc:
        raise ToolError(f"it could not be read: {getattr(exc, 'strerror', None) or exc}") from None
    if len(data) > MOST_BYTES:
        raise ToolError("it is over 1 MB")
    rel = real.relative_to(root).as_posix()
    if rel not in git.ignored(root, [rel], above=True):
        raise ToolError("git does not ignore it: the branch has it if it is saved in the project")
    return rel, data


def _matches(target: Path, digest: str) -> bool:
    seen = target.lstat()
    if not stat.S_ISREG(seen.st_mode) or seen.st_nlink != 1 or seen.st_size > MOST_BYTES:
        return False
    with target.open("rb") as file:
        opened = os.fstat(file.fileno())
        return (
            os.path.samestat(seen, opened)
            and opened.st_nlink == 1
            and hashlib.sha256(file.read(MOST_BYTES + 1)).hexdigest() == digest
        )


def _put(copy: copies.Copy, path: str, grant: Grant, remember: Callable[[], None]) -> None:
    """A file let through, looked at again and copied into the working copy, as a new file; one that
    is there is left as it is, and is brought only where it is the project's. ToolError with why it
    was not. Blocking."""
    real, data = look(copy.project, path)
    digest = hashlib.sha256(data).hexdigest()
    if real != path or (
        digest != grant[0] and (grant[1] or secret_in_project(real) or _shows_a_key(data, real))
    ):
        raise ToolError("it changed since it was let through: open an agent with it again")
    try:
        target = _unlinked(copy.root, path)
        if copy.here(path) is None:
            raise ToolError("a link leads out of the copy there")
        if copy.is_brought(path):
            if copy.brought_sha.get(path) == digest:
                return
            raise ToolError("the copy has one already, not the same as the project's now")
        exists = os.path.lexists(target)
        if exists and not _matches(target, digest):
            raise ToolError("the copy has a file of that name already")
        _learn(copy.project, path, data)
        copy.brought = (*copy.brought, path)
        copy.brought_sha[path] = digest
        remember()  # A crash after write_new must leave the path out of recovery's changes.
        if not exists:
            _unlinked(copy.root, path)
            try:
                copy.workspace().write_new(path, data)
            except (OSError, WorkspaceError):
                if not os.path.lexists(target):  # (nothing is there: a file made later is work)
                    copy.brought = tuple(one for one in copy.brought if one != path)
                    copy.brought_sha.pop(path, None)
                    remember()
                raise
            if os.name != "nt":  # (a `.env` only its owner may read stays so)
                target.chmod(stat.S_IMODE((copy.project / path).stat().st_mode))
    except (OSError, WorkspaceError) as exc:
        raise ToolError(f"it could not be copied: {exc}") from None


def brought_back(copy: copies.Copy, look: dict, way: str, keeps: object) -> str | None:
    """What cannot go in with the branch, even on a second click: a brought file in what it
    changes, or - where its commits go out or stay (`keeps`: its branch kept) - in any of them."""
    if not copy.brought:
        return None
    paths = list(look["files"])
    if copy.start and (way == "pull_request" or way == "merge" and keeps):
        paths.extend(git.paths_since(copy.project, copy.start[1], look["tip"]))
    for path in paths:
        if copy.is_brought(path):
            return f"KOLONİ copied in {path}. The agent must take it out of the commits."
    return None


def learn_again(copy: copies.Copy) -> None:
    """The secrets of what a copy loaded from disk was brought (`Copy.brought`) are known again:
    KOLONİ keeps them in memory alone. From the project's own file - and from the copy's as long as
    it is what KOLONİ put there, for the project's may have changed or gone since: what an agent
    wrote there hides nothing in other chats. Blocking.
    shortcut: a copy the agent changed is not read, so an old secret still in it shows if the
    project's file changed too; keep the values' own record if that is met."""
    for path in copy.brought:
        with contextlib.suppress(ToolError):
            _learn(copy.project, *look(copy.project, path))
        with contextlib.suppress(OSError, ToolError):
            held = _unlinked(copy.root, path)
            if (digest := copy.brought_sha.get(path)) and _matches(held, digest):
                _learn(copy.project, path, held.read_bytes())


def included(project: Path) -> list[str]:
    """The files git ignores that the project's `.worktreeinclude` names, the first `MOST_FILES`;
    none where it has no such plain file. Blocking."""
    listed = project / INCLUDE
    try:
        if listed.is_symlink() or not listed.is_file() or listed.stat().st_size > MOST_INCLUDE:
            return []
    except OSError:
        return []
    apart = copies.LINKED | copies.NOT_COPIED | {".koloni", *CLI_HOMES}
    found = [
        one for one in git.matching(project, listed) if not copies.under(one.split("/"), apart)
    ]
    return sorted(git.ignored(project, sorted(found)[: git.IGNORED_AT_ONCE], above=True))[
        :MOST_FILES
    ]


def _free_port(taken: Collection[int]) -> int | None:
    """A port of this machine nothing listens on now, and not one of `taken`."""
    for _again in range(20):
        with contextlib.suppress(OSError), socket.socket() as one:
            one.bind(("127.0.0.1", 0))
            if (port := one.getsockname()[1]) not in taken:
                return port
    return None


def _json(paths: Iterable[str]) -> str:
    return ", ".join(as_json(one) for one in paths)


class BringMixin:
    """The part of `AgentRunner` that gives a sub-agent's copy files git ignores, and its port."""

    async def _include_read(self: "AgentRunner", ctx: Ctx) -> None:
        """What the project's `.worktreeinclude` names, read once a turn: the same words all through
        it (`_bring_told`)."""
        if self._git_at.get(ctx.run_id) and ctx.root and ctx.run_id not in self._included:
            self._included[ctx.run_id] = await asyncio.to_thread(included, Path(ctx.root))

    def _bring_told(self: "AgentRunner", ctx: Ctx, has: Collection[str]) -> str:
        """`BRING_PROMPT` for an Orchestrator that may bring files: "" for any other."""
        if "spawn_agent" not in has or self._no_branch_here(ctx) is not None:
            return ""
        names = self._included.get(ctx.run_id)
        return BRING_PROMPT.format(
            listed=INCLUDE_LISTED.format(names=_json(names)) if names else ""
        )

    def _brings(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether this agent may name files to bring: one whose sub-agents work on a branch."""
        if not ctx.depth:
            return self._no_branch_here(ctx) is None
        return self._gets_a_copy(ctx)

    def _gets_a_copy(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether this agent's line works on a branch, or will at its first write or command (a
        Researcher's: `_line_on_branch`)."""
        owner = self._copy_owner(ctx) or ""
        if owner in self._copies:
            return bool((copy := self._copies[owner]) and copy.branch)
        return bool(owner) and self._takes_in(ctx.run_id) and self._git_holds(ctx.run_id)

    def _offer_bring(self: "AgentRunner", ctx: Ctx, schemas: list[dict]) -> None:
        """spawn_agent's `bring`, only where it can be had (`_brings`)."""
        for tool in (one["function"] for one in schemas if self._brings(ctx)):
            if tool["name"] == "spawn_agent":
                tool["parameters"]["properties"]["bring"] = BRING_PROPERTY

    async def _bring(
        self: "AgentRunner",
        ctx: Ctx,
        call_id: str,
        child: Ctx,
        named: object,
        earlier: dict[str, Grant] | None = None,
    ) -> None:
        """spawn_agent's `bring`: each file looked at and, named like a secret or showing a key, put
        to the judge as a read of it is (`_judged`) - for this one agent, a helper's own again. What
        is let through goes into its copy, now or as that is made (`_bring_in`); what is not is said
        to its opener (`_not_brought`), and the agent opens all the same."""
        if not named:
            return
        if not isinstance(named, list):
            self._not_brought[child.agent_id] = ["bring takes a list of file paths"]
            return
        if not self._gets_a_copy(child):
            self._not_brought[child.agent_id] = None
            return
        owner = self._copy_owner(child) or ""
        left: list[str] = []
        let: dict[str, Grant] = {}
        self._not_brought[child.agent_id] = left
        project = Path(ctx.folder)
        asked = list(dict.fromkeys(map(str, named)))
        for one in asked[:MOST_FILES]:
            try:
                path, data = await asyncio.to_thread(look, project, one)
                secret = secret_in_project(path) or secret_in_project(one)
                judged = secret or await asyncio.to_thread(_shows_a_key, data, path)
                grant = (hashlib.sha256(data).hexdigest(), judged)
                if judged and (earlier or {}).get(path) != grant:
                    facts = [
                        context_fact("secret", fact, names=[path])
                        for fact in (SECRET_NAMED, BRINGS)
                    ]
                    shown = self._tool_shown(ctx, "spawn_agent", path, {})
                    await self._judged(
                        *(ctx, call_id, "spawn_agent", shown, facts),
                        args={"bring": path},
                        keep=grant[0],  # (these bytes alone)
                    )
                let[path] = grant
            except _NobodyToAsk:
                left.append(f"{as_json(one[:200])} ({NOT_LET})")
            except ToolError as exc:
                left.append(f"{as_json(one[:200])} ({exc})")
        if len(asked) > MOST_FILES:
            left.append(f"{len(asked) - MOST_FILES} more (at most {MOST_FILES} files)")
        self._may_bring[child.agent_id] = let
        if copy := self._copies.get(owner):
            async with self._copying.setdefault(owner, asyncio.Lock()):
                await asyncio.to_thread(self._bring_in, copy, owner, child.agent_id)

    def _bring_in(self: "AgentRunner", copy: copies.Copy, owner: str, agent_id: str) -> None:
        """What was let through for an agent, copied into the copy it works in. Blocking."""

        def remember() -> None:
            with self._factory() as session:
                agent = session.get_one(Agent, owner)
                agent.copy = {
                    **(agent.copy or {}),
                    "brought": list(copy.brought),
                    "brought_sha": dict(copy.brought_sha),
                }
                session.commit()

        let = self._may_bring.get(agent_id, {})
        for path, grant in list(let.items()):
            try:
                _put(copy, path, grant, remember)
            except ToolError as exc:
                del let[path]
                left = self._not_brought.get(agent_id) or []
                self._not_brought[agent_id] = [*left, f"{as_json(path)} ({exc})"]
        copy.left = tuple(one for one in copy.left if not copy.is_brought(one))

    def _bring_said(self: "AgentRunner", child: Ctx) -> str:
        """What the opener is told of what was not brought, once: as it is told that the agent
        began, or with its result (`_left_behind`). "" where all was."""
        if child.agent_id not in self._not_brought:
            return ""
        left = self._not_brought.pop(child.agent_id)
        if left is None or self._copies.get(self._copy_owner(child) or "", 0) is None:
            return NO_COPY.format(name=child.name)
        return NOT_BROUGHT.format(name=child.name, said="; ".join(left)) if left else ""

    def _left_behind(self: "AgentRunner", child: Ctx) -> str:
        """`_bring_said`'s words with the result: those its opener did not hear as the agent began,
        and what a copy made later could not take."""
        began = self._unsaid.pop(child.agent_id, "")
        heard = child.agent_id in self._heard_started
        said = ["" if heard else began, self._bring_said(child)]
        return "".join(f"\n\n{one}" for one in said if one)

    def _brought_told(self: "AgentRunner", ctx: Ctx, copy: copies.Copy | None, mine: bool) -> str:
        """What an agent is told with its copy (`_told_of_copy`): the files it was let have, and -
        whose copy it is - the port that is its own, the same each time it is told."""
        if copy is None:
            return ""
        names = [one for one in self._may_bring.get(ctx.agent_id, {}) if copy.is_brought(one)]
        if mine and copy.port is None:
            copy.port = _free_port([one.port for one in self._copies.values() if one and one.port])
        native = getattr(ctx.model, "native", False)
        way = "start_server" if native else "run_command's keep_running"
        serves = not native or bool(self._servers_offered(ctx))
        look = LOOK_THERE.format(way=way) if serves and "browser_open" in ctx.tools else ""
        return (PORT_YOURS.format(port=copy.port, look=look) if mine and copy.port else "") + (
            BROUGHT_TOLD.format(names=_json(names)) if names else ""
        )

    def _let_have(self: "AgentRunner", ctx: Ctx, target: Path) -> bool:
        """Whether a place is a file brought into this agent's copy that was let through for it: it
        is not asked about again."""
        copy = self._copy_of(ctx)
        if copy is None:
            return False
        with contextlib.suppress(OSError, ValueError, ToolError):
            # (one folder by two names: macOS's /var is /private/var, a CLI may say either)
            real = copy.root.resolve()
            path = target.relative_to(real if target.is_relative_to(real) else copy.root).as_posix()
            if copy.is_brought(path) and path in self._may_bring.get(ctx.agent_id, {}):
                digest = copy.brought_sha.get(path)
                return bool(digest and _matches(_unlinked(copy.root, path), digest))
        return False

    def _names_brought(
        self: "AgentRunner", ctx: Ctx, command: str, cwd: str | None
    ) -> tuple[bool, list[tuple[str, str]]]:
        """Of a command in this agent's copy that names no secret but those let through for it:
        whether all it does is print them (`cat .env`: not asked again, its output masked), and the
        judge's fact of any other."""
        words = secret_words(command)
        copy = self._copy_of(ctx)
        if not words or copy is None:
            return False, []
        here = copy.root / (cwd or ".")

        def let(word: str) -> bool:
            return self._let_have(ctx, here / word.strip("'\""))

        if not all(let(word.removeprefix("--env-file=")) for word in words):
            return False, []
        program, *rest = _words(command.strip())
        operand = _printed(program.lower(), rest) if is_plain(command) else None
        only = bool(operand and let(operand))
        return only, [context_fact("secret", WAS_BROUGHT, names=words)]

    @staticmethod
    def _write_brought(copy: copies.Copy, planned: PlannedChange) -> tuple[str, str]:
        """A change of a file brought into the copy: made there, and no record of what it held or
        holds is kept - it is no work of the agent's."""
        if raw.HIDDEN in planned.after and raw.HIDDEN not in (planned.before or ""):
            return "failed", f"error: {MASKED_BACK.format(path=planned.path)}"
        try:
            copy.workspace().write_text(planned.path, planned.after)
        except WorkspaceError as exc:
            return "failed", f"error: {exc}"
        copy.brought_sha[planned.path] = hashlib.sha256(planned.after.encode()).hexdigest()
        return "succeeded", f"applied: {planned.path}, in your copy alone{planned.note}"


_PRINTERS = frozenset({"cat", "type", "get-content", "gc", "head", "tail"})


def _printed(program: str, args: list[str]) -> str | None:
    """The single file a plain printer reads, with at most a display or count option."""
    if program not in _PRINTERS or any("," in one for one in args):  # (PowerShell: two files)
        return None
    if program == "cat" and args[:1] == ["-n"]:
        args = args[1:]
    elif program in ("head", "tail") and len(args) == 3:
        if args[0] in ("-n", "-c", "--lines", "--bytes") and args[1].isdigit():
            return args[2]
    elif program in ("gc", "get-content") and len(args) == 3:
        for at in (0, 1):
            if args[at].lower() in ("-totalcount", "-head", "-tail") and args[at + 1].isdigit():
                return args[2] if not at else args[0]
    return args[0] if len(args) == 1 else None
