"""Outside the project: the web tools (`app.toolbox.web`) and their rules, and the tools of the
MCP servers the user added (`app.extensions.mcp_client`). `OutsideMixin` also holds the folders
and files outside a working copy or the project - Full auto's judge of KOLONİ's own file tools'
steps that leave the ordinary (`_judged`), a CLI's own tools' cards (`_ask_outside`) - and a
plain chat's reads.
"""

import asyncio
import hashlib
import json
import logging
import os
import re
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import literal_column, select

from app import levels
from app.agent.cards import _handed, _shows_a_key, folders_of, within
from app.agent.ctx import NO_FOLDER, Ctx, _NobodyToAsk
from app.agent.risk_judge_mixin import (
    FAILED,
    NO_REASON,
    UNLOOKED,
    WORDS_MOVED_RISK,
    _facts_of,
)
from app.agent.words import NOT_IN_THE_PART
from app.db.judge_models import JudgedRead
from app.db.models import (
    AllowedWeb,
    Conversation,
    McpServer,
    project_of,
)
from app.db.settings_models import app_settings
from app.extensions import mcp_client
from app.judge import as_json, injection, no_room, outside_read, risk_judge
from app.judge.risk_judge import CHANGED_AFTER, RUN_AGAIN
from app.llm import raw
from app.memory import knows
from app.shapes.serialize import allowed_web_out, conversation_out
from app.shell import command_facts
from app.shell.command_facts import (
    CWD_ELSEWHERE,
    OUTSIDE,
    READ_ONLY,
    SECRET_NAMED,
    _said,
    context_fact,
)
from app.shell.command_runner import CARRY_ON
from app.shell.commands import hide_keys, web_rules_here
from app.teams.roles import find_role
from app.teams.team import quoted
from app.toolbox import web
from app.toolbox.tools import (
    MAX_LINE_CHARS,
    READ_TOOLS,
    WRITE_TOOLS,
    ToolError,
)
from app.workspace import (
    LINKED_ELSEWHERE,
    MAX_READ_BYTES,
    OWN_RECORD,
    SECRET_CARD,
    CliHome,
    Outside,
    Workspace,
    WorkspaceError,
    copies,
    has_other_names,
    home_of,
    secret_named,
    standing_asks,
    standing_names,
    stands_over_later_turns,
)

if TYPE_CHECKING:
    from app.agent import AgentRunner

log = logging.getLogger("app.agent")
# The first word of a file step's key in the turn's cache of the judge's words (`_file_asked`):
# none of a command's keys starts with it.
READ_KEY = "\x00outside read"
# What an agent is told of a read outside its judge did not let through, or one KOLONİ's tools do
# not read (`_not_read`): why, by the place - never the judge's own sentence (it read the user's
# chat), nor which model.
NOT_READ = (
    "not read: {why} - go another way, or the user can ask for it again, naming its full path"
)
NEVER_READ = "not read: it is, or holds, a place KOLONİ never opens - go another way"
NOT_THERE = "not read: there is no such file or folder"
NOT_READ_WHY = {
    "odd": "KOLONİ's file tools read no such file (a hard link, not text, or larger than 256 KB)",
    "judged": "KOLONİ's judge did not let it through",
}
# What a search looks for, shown to the judge whole up to LOOKS_CHARS; a longer pattern or glob is
# shown cut, and the judge told so (`LOOK_CUT`: S3a's Q1, the owner - never a refusal).
LOOKS_CHARS = 300
LOOK_CUT = "its {what} is {length} characters long: you are shown its first {most}"
# Of what a write would put in a file, what its judge is shown (`OutsideMixin._shown`).
SHOWN_CHARS = 1000
# What a file tool's change in a folder listed to read in only is told: the user's newer word in
# the chat may ask for it (a command's is `READ_ONLY`).
WRITE_READ_ONLY = (
    "it names a folder the user listed to read in only: {names}; a change there is fine only "
    "where their words in this chat ask for it"
)
# Of a step on a secret file, what its judge is told in place of the text (`_shown_texts`).
TEXT_HIDDEN = "its {what} is not shown to you: {length} characters"
# What a write in the user's own programs' data is told (`_write_place_facts`).
DATA_WRITE = "it is where the user's own programs keep their settings and data"
# KOLONİ's own look at a file step failed: it runs, said so (`_judged`).
STEP_NOT_LOOKED = "KOLONİ's own look at this step failed (on its log)"
# Words that read like orders to a model in a file step's call (`_orders_in`): a fact, as a
# command's (`risk_judge.ORDERS`).
TOOL_ORDERS = "what this call names or writes reads like orders to a model"
# A judged file step's row (`ToolCall.why_asked`): what KOLONİ saw, and how it ended.
SAW = "KOLONİ saw: {facts}. {end}"
SAW_OUTSIDE = "it reads outside the project"
LET_THROUGH = "KOLONİ's judge let it through: {why}"
REFUSED_ROW = "KOLONİ's judge refused: {why}"
# What a web request that sends is told (`_send_judged`; 0.2.1's k-ag-kartsiz).
SEND = "it sends data off this machine: {verb} to {host}, {body}, headers {names}"
# What of a send its judge is not shown (`_hidden_said`).
SEND_HIDDEN = (
    "about {length} characters of its {what} are values of fields named like secrets, not shown to "
    "you"
)
SEND_UNREAD = "its {what} could not be read as fields: its {length} characters are not shown to you"
# What a call of an MCP tool is told (`_mcp_judged`): why it is judged.
MCP_UNTRUSTED = (
    "it calls {tool} of the user's MCP server {server}; the user has not trusted this server yet"
)
MCP_ASK = (
    "it calls {tool} of the user's MCP server {server}; the Tools page marks this tool Ask (the "
    "user's own mark, or a tool new or changed since they last looked at the server)"
)
MCP_START = (
    "it starts the user's MCP server {server}, whose program is {files}, in a folder agents can "
    "change"
)
MCP_CHANGED = "what the server runs changed since the user last started it"
MCP_NOT_STARTED = "the user has not started the server as it is now"
# What a write of KOLONİ's own `.koloni` by a file tool is (K2, a code limit: `_write`).
KOLONI_WRITE = command_facts.KOLONI_WRITE


def _shown_texts(shown: dict, args: dict, secret: bool) -> tuple[dict, list[tuple[str, str]]]:
    """What a file tool's call would write, as its judge is shown it (`_judged`): each text's first
    SHOWN_CHARS, its secrets and keys masked before the cut, and a longer one said cut as a fact
    (`LOOK_CUT`, as a command's is) - or, of a step on a secret file, no text at all: its length,
    and a fact that says so (`TEXT_HIDDEN`: what a secret file holds or gets is not sent to the
    judge's provider). Before "by", where a measured case has it."""
    by = shown.pop("by", None)
    facts = []
    for key in ("content", "old_string", "new_string"):
        if not isinstance(text := args.get(key), str):
            continue
        if secret:
            shown[f"{key}_chars"] = len(text)
            facts.append(("secret", TEXT_HIDDEN.format(what=key, length=len(text))))
            continue
        shown[key] = _shown_cut("written_cut", key, text, facts)
    return {**shown, **({"by": by} if by is not None else {})}, facts


def _shown_cut(kind: str, what: str, text: str, facts: list[tuple[str, str]]) -> str:
    """A text of a call as its judge is shown it: its secrets and keys masked, then its first
    SHOWN_CHARS - a longer one said cut as a fact of `kind` (`LOOK_CUT`), added to `facts`."""
    hidden = hide_keys(raw.hidden(text))
    if len(hidden) <= SHOWN_CHARS:
        return hidden
    facts.append((kind, LOOK_CUT.format(what=what, length=len(hidden), most=SHOWN_CHARS)))
    return f"{hidden[:SHOWN_CHARS]} …cut"


def _hidden_said(what: str, given: str, kept: str) -> list[tuple[str, str]]:
    """What of a send's address or body its judge is not shown, said as a fact with its size: the
    values under fields named like secrets (`web.kept_url`, `web.kept_body`), or all of it, where
    it could not be read as fields - a field's name is the agent's to choose."""
    if kept == given:
        return []
    if kept == "***":
        return [("send", SEND_UNREAD.format(what=what, length=len(given)))]
    return [("send", SEND_HIDDEN.format(what=what, length=_hidden_chars(given, kept)))]


def _hidden_chars(given: str, kept: str) -> int:
    """How many characters of `given` its kept form hides: of JSON, the values under fields named
    like secrets (`web._SECRET`) counted themselves - never a difference of two writings, which
    padding can drive to anything -, of a form or an address (kept letter for letter but the
    hidden values, each `***`) what the `***`s stand for."""
    try:
        data = json.loads(given)
    except ValueError:
        return max(1, len(given) - len(kept) + 3 * kept.count("***"))
    total, left = 0, [data]
    while left:
        one = left.pop()
        if isinstance(one, dict):
            for name, value in one.items():
                if web._SECRET.search(name):
                    total += len(value if isinstance(value, str) else json.dumps(value))
                else:
                    left.append(value)
        elif isinstance(one, list):
            left += one
    return max(1, total)


def _by(ctx: Ctx) -> str:
    """Who calls a tool, as its judge is shown it."""
    return "Orchestrator" if not ctx.depth else raw.hidden(f"sub-agent {ctx.role}")


def _looked_at(look: Callable[[], object]) -> object:
    """A look of KOLONİ's at a place before its judge is asked and after (`_judged`): what it
    finds, or - where it fails - what equals no other look: not run, "run it again"."""
    try:
        return look()
    except Exception:
        log.warning("KOLONİ's look at a file step's place failed", exc_info=True)
        return object()


def _orders_in(told: str, earlier: list[str]) -> list[tuple[str, str]]:
    """The `orders` facts of a file step (`_file_asked`): words that read like orders to a model in
    its call, or in an earlier action of the turn (`injection.scan`, as `risk_judge.look_facts`)."""
    found = [("orders", TOOL_ORDERS)] if injection.scan(told, "command") else []
    if any(injection.scan(one, "command") for one in earlier):
        found.append(("orders", risk_judge.ORDERS["earlier"]))
    return found


def _kind_of(project: Path, runtime: Path, ws: Workspace, name: str, path: str, real: Path) -> str:
    """`OutsideMixin._outside_kind`'s look, which may raise OSError. Blocking."""
    if not os.path.lexists(real):
        return "odd"
    kind = outside_read.kind_of(real, real.is_dir(), project, runtime)
    if name != "read_file" or kind in outside_read.REFUSED:
        return kind
    if not real.is_file() or has_other_names(real):
        return "odd"
    granted = Workspace(ws.root, ws.links, [*ws.also, real], judged=True)
    if kind != "app_data":
        return "key" if _shows_a_key(granted, path) else kind
    if real.stat().st_size > MAX_READ_BYTES:
        return "odd"  # (more than read_file shows of a file: not read here, never judged)
    try:
        lines = [one for one, _n in granted.lines(path, MAX_LINE_CHARS)]
    except WorkspaceError:
        return "odd"  # (not text: never put to the judge)
    if any("\x00" in one for one in lines):
        return "odd"  # (UTF-16 with no mark reads as UTF-8 with a NUL in every other place)
    return "key" if any(outside_read.holds_a_login(one) for one in lines) else kind


def _texts(value: object) -> str:
    """Every text in a call's arguments, at any depth (an MCP tool's nest), keys too: where
    `_orders_in` looks."""
    found, left = [], [value]
    while left:
        one = left.pop()
        if isinstance(one, str):
            found.append(one)
        elif isinstance(one, dict):
            left += [*one.keys(), *one.values()]
        elif isinstance(one, list):
            left += one
    return "\n".join(found)


def _looks(name: str, args: dict) -> dict[str, str]:
    """A search's pattern and glob, whole; nothing for another read."""
    if name != "search":
        return {}
    return {one: str(args.get(one) or "") for one in ("pattern", "glob")}


def _leads_to(ws: Workspace, path: str) -> Path | None:
    """Where a path outside `ws` really leads now (`Outside.real`); None for any other answer."""
    try:
        ws.resolve(path)
    except Outside as exc:
        return exc.real
    except (WorkspaceError, OSError, ValueError):
        return None
    return None


OUTSIDE_REJECTED = (
    "rejected: the user declined to let you open {path}, outside the project. This is "
    "their decision, not a tool error: do not reach it another way. " + CARRY_ON
)

SECRET_REJECTED = (
    "rejected: the user declined to let you open {path}, a secret file (keys, passwords). "
    "This is their decision, not a tool error: do not reach it another way. Go on without "
    "it, or ask what they would like instead."
)

OF_THE_PROJECT = (
    "{path!r} is a file of the project itself: use the path relative to your working copy"
)


class OutsideMixin:
    """The agent runner's part that rules what agents reach outside the project."""

    # --- the web tools (`app.toolbox.web`) ---------------------------------------------

    async def _web(
        self: "AgentRunner", ctx: Ctx, call_id: str, name: str, args: dict
    ) -> tuple[str, str]:
        """A web search, an HTTP request or a notification: refused, judged or let through,
        then made. Returns the call's status and its text.

        What is never reachable is refused first, in code, before any judge. A request with a
        body, a header or another verb than GET or HEAD is put to Full auto's judge
        (`_send_judged`); a bare GET or HEAD is not. A search is not judged. A notification goes
        only where the user said.
        """
        cid = ctx.cid
        with self._factory() as session:
            conversation = session.get_one(Conversation, cid)
            project = project_of(session, conversation)
            # An expert's search (while answering) is never paid for by the search: the user
            # switched on something that costs.
            expert = (
                knows.known_here(
                    session,
                    find_role(session, ctx.role),
                    (project.id if project is not None else None),
                )
                is not None
            )
            # (The app's search and notices, a plain chat's too - it has no notify tool.)
            own = app_settings(session)
            search_url, order, search_agy = own.search_url, own.search_order, own.search_agy
            on_desktop = own.notify_desktop
            title = f"KOLONİ — {project.name}" if project is not None else "KOLONİ"
        try:
            if name == "notify":
                return await self._web_notify(ctx, args, on_desktop, title)
            if name == "web_search":
                return await self._web_search(ctx, args, expert, search_url, order, search_agy)
            if name == "read_page":  # a bare GET's rules, all of them (`web.read_page`)
                question = web.question_of(args.get("question"))  # (before anybody is asked)
                args = {"method": "GET", "url": args.get("url"), "question": question}
            verb, url, headers, body = web.planned(
                args.get("method"), args.get("url"), args.get("headers"), args.get("body")
            )
            # Before anything is put on record or judged: no judge covers an address that
            # is inside as it is written. A name is not looked up yet - that already
            # leaves this machine, and a name can carry data; it is looked up, and what
            # it stands for judged, once the request may go (`web.fetch`).
            web.host_of(url)
            # Only a bare GET or HEAD goes unjudged: a body, a header or another verb carries
            # anything out (0.2.1's k-ag-kartsiz: Full auto's judge, no card).
            if not (verb in ("GET", "HEAD") and body is None and not headers):
                await self._send_judged(ctx, call_id, verb, url, headers, args.get("body"))

            if name == "read_page":
                return "succeeded", await web.read_page(url, args["question"], None)
            return "succeeded", await web.request(verb, url, headers, args.get("body"), None)
        except web.WebError as exc:
            raise ToolError(str(exc)) from None

    async def _web_notify(
        self: "AgentRunner", ctx: Ctx, args: dict, on_desktop: bool, title: str
    ) -> tuple[str, str]:
        """Show `_web`'s notification on the user's desktop: refused where the user has not
        switched desktop notifications on, or past 6 a minute for one conversation. A
        `web.WebError` is left for `_web` to turn into a ToolError."""
        if not on_desktop:
            raise ToolError("the user has not switched desktop notifications on in Settings")
        message = web.note(args.get("message"))
        if not self._toasts.take(ctx.cid):
            raise ToolError(
                "at most 6 desktop notifications a minute are shown for one conversation: wait "
                "before the next"
            )
        return "succeeded", await web.show(title, message)

    async def _web_search(
        self: "AgentRunner",
        ctx: Ctx,
        args: dict,
        expert: bool,
        search_url: str | None,
        order: str,
        search_agy: bool,
    ) -> tuple[str, str]:
        """Make `_web`'s search."""
        query = args.get("query")
        if not isinstance(query, str) or not query.strip():
            raise ToolError("missing required argument: query")
        query = web.query_of(query)
        # (the expert's search costs nothing: `paid=not expert`)
        # A search the API made is paid for in tokens: they are this agent's.
        return "succeeded", await web.search(
            query,
            search_url,
            order,
            lambda sent, made: self._count_tokens(ctx, sent, made, step=False),
            agy=search_agy,
            paid=not expert,
        )

    async def _send_judged(
        self: "AgentRunner",
        ctx: Ctx,
        call_id: str,
        verb: str,
        url: str,
        headers: dict[str, str],
        body: object,
    ) -> None:
        """`_web`'s request that sends - a body, a header, another verb - put to Full auto's judge
        (`_judged`), told where it goes (`SEND`): its headers by their names only, its address and
        body masked (`web.kept_url`, `web.kept_body`: as its record keeps them) and cut. Kept by
        the whole request, header values too."""
        text = body if isinstance(body, str) and body else None
        facts = [
            (
                "send",
                SEND.format(
                    verb=verb,
                    host=as_json(web.rule_of(url)),
                    body=f"a body of {len(text)} characters" if text else "no body",
                    names=as_json(sorted(headers)) if headers else "none",
                ),
            )
        ]
        # (what is named like a secret in the address and the body, as its record keeps them)
        shown: dict = {"tool": "http_request", "method": verb}
        kept_url = web.kept_url(url)
        facts += _hidden_said("address", url, kept_url)
        shown["url"] = _shown_cut("send", "url", kept_url, facts)
        shown["headers"] = sorted(headers)
        if text:
            kept_body = web.kept_body(text)
            facts += _hidden_said("body", text, kept_body)
            shown["body"] = _shown_cut("send", "body", kept_body, facts)
        shown["by"] = _by(ctx)
        whole = {"method": verb, "url": url, "headers": headers, "body": text}
        await self._judged(
            ctx, call_id, "http_request", shown, facts, args=whole, where=web.rule_of(url)
        )

    def emit_web_rules(self: "AgentRunner", cid: str | None, project_id: str | None = None) -> None:
        """The chat's web rules as they stand - and those of every other chat of its project
        the user has open, as they are not put on its record: a site is the project's. With
        no chat (a site changed in Settings, or kept on the project): `project_id`'s."""
        with self._factory() as session:
            if cid is not None:
                project_id = session.get_one(Conversation, cid).project_id
            chats = (
                [cid]
                if project_id is None
                else [
                    chat
                    for chat in session.scalars(
                        select(Conversation.id).where(Conversation.project_id == project_id)
                    )
                    if chat == cid or self.bus.watching(chat)
                ]
            )
            payloads = {
                chat: {
                    "rules": [
                        allowed_web_out(rule)
                        for rule in session.scalars(
                            web_rules_here(session.get_one(Conversation, chat)).order_by(
                                AllowedWeb.created_at, literal_column("allowed_web.rowid")
                            )
                        )
                    ]
                }
                for chat in chats
            }
        for chat, payload in payloads.items():
            if chat == cid:
                self.bus.emit(cid, None, "allowed_web.updated", payload)
            else:
                self.bus.emit_transient(chat, "allowed_web.updated", payload)

    # --- the tools of the MCP servers the user added (`app.extensions.mcp_client`) -------------

    def _mcp(self: "AgentRunner", ctx: Ctx) -> dict[str, tuple[McpServer, dict]]:
        """The tools of the user's MCP servers this agent may use right now, each with
        its server, by the name it is offered under: what is offered, and what a call is
        held to. Read off the record each time: a tool the user switches off, and a
        server they delete or switch off, is gone at once.

        A CLI that works with its own tools is offered them too, among KOLONİ's own over its
        MCP bridge: KOLONİ runs each call, held to the same rules, and the CLI is given no
        server, no command and no secret of one. None for a CLI that cannot be handed KOLONİ's
        tools (agy: `_native_work` says so); none in a turn taken to answer somebody, where an
        agent only reads; none in a chat with no project."""
        if not ctx.mcp or ctx.answering or not getattr(ctx.model, "collaborates", True):
            return {}
        with self._factory() as session:
            project = self._project(session, ctx.cid)
            if project is None:
                return {}
            return mcp_client.usable(
                session.scalars(
                    select(McpServer)
                    .where(McpServer.name.in_(ctx.mcp), McpServer.enabled)
                    .order_by(McpServer.created_at, literal_column("mcp_servers.rowid"))
                ).all()
            )

    async def _mcp_call(
        self: "AgentRunner",
        ctx: Ctx,
        call_id: str,
        name: str,
        server: McpServer,
        tool: dict,
        arguments: str,
        args: dict,
    ) -> tuple[str, str]:
        """A call of a tool of an MCP server, run by the agent's own process of that server,
        started now, in an empty folder of its own, if it has none: never where the agent works,
        since no file of a project decides what is started, and so no working copy is made for it.
        It is put to Full auto's judge first (`_mcp_judged`; 0.2.1's k-ag-kartsiz: no card) where
        the user has not trusted the server, the tool is not marked to run without asking, or
        the server would be started from files agents can change - nothing is started before.
        Returns the call's status and its text: what the server said is data, framed and cut, its
        secrets hidden."""
        shown = f"{server.name} · {tool['name']}"
        if len(arguments) > mcp_client.MAX_CALL_ARGUMENTS:
            raise ToolError(
                f"the arguments have at most {mcp_client.MAX_CALL_ARGUMENTS} characters"
            )
        try:
            json.dumps(args, allow_nan=False)
        except ValueError:
            # Python reads 1e999 and NaN as numbers; a server cannot be sent them as JSON.
            raise ToolError(
                "the arguments hold a number that is not finite (NaN, Infinity)"
            ) from None
        key = (ctx.agent_id, server.id)
        # Told the copy's path (`MCP_IN_A_COPY`), its git there is given what the agent's
        # commands' is: no hook of the repository's (`copies.git_env`).
        copy = self._copies.get(self._works_in(ctx) or "")
        git = copies.git_env(copy.root, server.env) if copy is not None else {}
        client = self._servers.get(key)
        # One started before the user changed the server is the program before: ended - and one
        # started before its agent had a copy, or in another.
        starts = (
            client is None
            or not client.alive
            or client.started_as != (server.command, server.env)
            or client.git != git
        )
        server, tool = await self._mcp_judged(ctx, call_id, name, (server, tool), args, starts)
        # (as its process stands once its judge answered: another call may have started it - or a
        # start nobody judged is due: not run, "run it again")
        client = self._servers.get(key)
        due = (
            client is None
            or not client.alive
            or client.started_as != (server.command, server.env)
            or client.git != git
        )
        if due and not starts:
            raise _NobodyToAsk(RUN_AGAIN.format(why=CHANGED_AFTER))
        starts = due
        try:
            if starts or client is None:
                if client is not None:
                    await self._servers.pop(key).end()
                client = self._servers[key] = await mcp_client.Client.start(
                    server.command, server.env, self.settings.mcp_home, git
                )
            failed, text = await client.call(tool["name"], args)
        except mcp_client.McpError as exc:
            # It was ended where it failed: the next call starts another.
            self._servers.pop(key, None)
            raise ToolError(f"the MCP server {quoted(server.name)} {exc}") from None
        told = ["The tool says it failed."] if failed else []
        if len(text) > mcp_client.MAX_RESULT:
            told.append(f"{len(text)} characters, cut at {mcp_client.MAX_RESULT}.")
        return "failed" if failed else "succeeded", "\n".join(
            [*told, web.framed(text[: mcp_client.MAX_RESULT], f"result of the MCP tool {shown}")]
        )

    async def _mcp_judged(
        self: "AgentRunner",
        ctx: Ctx,
        call_id: str,
        name: str,
        found: tuple[McpServer, dict],
        args: dict,
        starts: bool,
    ) -> tuple[McpServer, dict]:
        """`_mcp_call`'s judge (`_judged`), with what KOLONİ knows (`MCP_UNTRUSTED`, `MCP_ASK`,
        `MCP_START`) - asked once for the call and the start together: a server not trusted, a tool
        not marked to run without asking, or a start of a server that runs files from a folder
        agents write in (`mcp_client.in_project`) the user has not started as they are now
        (`trusted_files`: the user's own start on the Tools page - a judge's "fine" does not keep
        it). Returns the server and the tool as they stand once it answered; the server or the tool
        changed meanwhile - not run, "run it again" (K4)."""
        server, tool = found
        named = {"tool": as_json(tool["name"]), "server": as_json(server.name)}
        facts = []
        if not server.trusted:
            facts.append(("mcp", MCP_UNTRUSTED.format(**named)))
        elif tool["mark"] != "free":
            facts.append(("mcp", MCP_ASK.format(**named)))
        files: dict[str, str | None] = {}
        folders: list[Path] = []
        if starts:
            with self._factory() as session:
                folders = mcp_client.agents_folders(session)
                kept = dict(server.trusted_files or {})
            files = await asyncio.to_thread(mcp_client.in_project, server.command, folders)
            if not mcp_client.trusted(kept, files):
                again = any(path in kept for path in files)
                changed = MCP_CHANGED if again else MCP_NOT_STARTED
                facts.append(
                    ("mcp", MCP_START.format(server=named["server"], files=_said(list(files))))
                )
                facts.append(("mcp", changed))
        if not facts:
            return server, tool
        before = (server.command, server.env, server.trusted, tool)
        shown = {"tool": "mcp", "server": server.name, "name": tool["name"]}
        given = json.dumps(args, ensure_ascii=False)
        shown |= {"arguments": _shown_cut("mcp", "arguments' text", given, facts), "by": _by(ctx)}
        look = (lambda: mcp_client.in_project(server.command, folders)) if files else None
        where = f"{server.name} · {tool['name']}"
        # (kept by what the look saw - each file's digest: a program changed again is asked again;
        # never kept where one is too big to hash)
        keep = None if None in files.values() else json.dumps(files, sort_keys=True)
        await self._judged(
            ctx, call_id, "mcp", shown, facts, look=look, args=args, where=where, keep=keep
        )
        # As the server stands now: the user may have changed it while its judge looked.
        now_found = self._mcp(ctx).get(name)
        if now_found is None:
            raise ToolError(f"{name} is no longer available")
        server, tool = now_found
        if (server.command, server.env, server.trusted, tool) != before:
            raise _NobodyToAsk(RUN_AGAIN.format(why=CHANGED_AFTER))
        return server, tool

    def _also_in(self: "AgentRunner", ctx: Ctx, write: bool = True) -> list[str]:
        """The folders outside the project this agent also works in, as the record has them
        now, and, where it is not for a `write`, those it may read in too."""
        listed, read = self._lists(ctx, "read")
        return listed if write else [*listed, *read]

    def _lists(
        self: "AgentRunner", ctx: Ctx, read: str = "read_only"
    ) -> tuple[list[str], list[str]]:
        """The folders to write in and those the user listed to read in only (`read` "read": all it
        reads in unasked, one a message only named too), as the record has them now."""
        with self._factory() as session:
            project = self._project(session, ctx.cid)
            conversation = session.get_one(Conversation, ctx.cid)
            return folders_of(project, conversation, "write"), folders_of(
                project, conversation, read
            )

    def _read_only_over(self: "AgentRunner", ctx: Ctx, target: Path) -> Path | None:
        """The folder to read in only that holds `target` where no folder to write in inside
        it does - the most specific list wins: a folder to write in around one to read in
        does not open it to changes - or None."""
        write, read = (list(map(Path, folders)) for folders in self._lists(ctx))
        for folder in read:
            if within(target, folder) and not any(
                within(target, w) and within(w, folder) for w in write
            ):
                return folder
        return None

    async def _outside(
        self: "AgentRunner", ctx: Ctx, call_id: str, ws: Workspace, name: str, args: dict
    ) -> Workspace:
        """Where a file tool or a command may go: the project, the folders the project and the
        conversation also work in (read off the record each time). Anything else a file tool names
        is put to Full auto's judge, told what KOLONİ knows of it (`_judged`; 0.2.1's
        `k-yol-kartsiz`: no card): a path outside (`_outside_judged`), a file of a CLI's settings
        for the whole computer (`CliHome`), a change in a folder to read in only
        (`_read_only_held`), a secret file in the project or one read_file would show a key in.
        What KOLONİ never opens is refused by the tool itself, nobody asked - in a Full access
        chat only KOLONİ's own places (`never`'s `wide`, `_kolonis_record`). A command's folder is
        told to its own judge (`_noted_for`)."""
        # A change - a command too - goes unjudged only into a folder to write in.
        changes = name in WRITE_TOOLS or name == "run_command"
        owned = self._copy_owner(ctx) and name in WRITE_TOOLS
        listed = [] if owned else self._also_in(ctx, write=changes)
        # (a Full access chat's opens what Full auto never opens but KOLONİ's own: `never`'s `wide`)
        wide = self._full_access(ctx)
        ws = Workspace(ws.root, ws.links, listed, judged=name != "run_command", wide=wide)
        path = args.get("cwd" if name == "run_command" else "path") or "."
        try:
            target = ws.resolve(path)
        except Outside as exc:
            folder, real = exc.folder, exc.real
        except CliHome as exc:
            # A CLI's settings for the whole computer: one file, read or written on the judge's
            # word each call - no folder opened by it.
            # shortcut: list_dir and search there are refused (a walk passes such a folder by,
            # and a search runs in a process of its own); open them the day a user needs them.
            # shortcut: a CLI with tools of its own reaching its home folder is refused
            # (`_native_outside`), and a command that names such a file is its own judge's.
            if name != "read_file" and name not in WRITE_TOOLS:
                return ws  # the tool says what is wrong with it
            facts = [("steering", exc.write_fact if name in WRITE_TOOLS else exc.fact)]
            if name in WRITE_TOOLS:  # (a change: the command judge's, a read: the read's)
                facts.insert(0, context_fact("outside", OUTSIDE, names=[str(exc.real)]))
                shown = self._tool_shown(ctx, name, path, args, exc.real)
            else:
                shown = self._read_shown(ctx, name, path, args, exc.real, "plain")[0]
            await self._judged(ctx, call_id, name, shown, facts, args=args)
            return Workspace(ws.root, ws.links, ws.also, granted=exc.real, judged=True)
        except (WorkspaceError, OSError):
            return ws  # the tool says what is wrong with it
        else:
            await self._held_in_project(ctx, ws, name, path, target)
            await self._read_only_held(ctx, call_id, ws, (name, path, args), target)
            # A secret (.env, a key) in the project: what it holds goes to the model's provider - by
            # a write too, whose answer ("not found") tells what it holds. So is a file read_file
            # would show a key in, whatever its name - judged, not masked: an agent writes back
            # what it read, and `***` would replace the key. (A search hides such a key in its
            # lines instead: `_read`. Out of the project a secret's name is never opened at all:
            # `Workspace.resolve`. One that is not there holds nothing.)
            # shortcut: a hard link in the project is read as any file, though its other name may
            # be a secret's: an agent makes one only with a command, which can read the secret
            # itself, and package managers (pnpm) fill projects with them.
            # shortcut: a write's answer and a CLI's own Read and Grep are not looked into by what
            # a file holds; look there too if a key is seen to pass.
            if (name == "read_file" or name in WRITE_TOOLS) and target.is_file():
                rel = ws.rel(target)
                if name in WRITE_TOOLS and self._steers_asked(ctx, ws, path):
                    return ws  # (asked once, where it is written: `_write` - both facts told)
                if secret_named(path, rel):
                    fact = context_fact("secret", SECRET_NAMED, names=[rel])
                elif name == "read_file" and await asyncio.to_thread(_shows_a_key, ws, path):
                    fact = ("secret", outside_read.PLACE["key"])
                else:
                    return ws
                shown = self._tool_shown(ctx, name, path, args)
                await self._judged(ctx, call_id, name, shown, [fact], args=args)
            return ws
        self._not_the_store(path, folder, wide=ws.wide)
        if Workspace(ctx.folder).is_own(folder):
            return await self._outside_own(ctx, call_id, ws, name, path)
        return await self._outside_judged(ctx, call_id, ws, (name, path, args), folder, real)

    def _steers_asked(self: "AgentRunner", ctx: Ctx, ws: Workspace, path: str) -> bool:
        """Whether `_write` judges this write as a file that steers agents: there, not twice."""
        steers = standing_asks(stands_over_later_turns(ws, path))
        return steers and not self._works_in(ctx) and ws.granted is None

    async def _held_in_project(
        self: "AgentRunner", ctx: Ctx, ws: Workspace, name: str, path: str, target: Path
    ) -> None:
        """`_outside`'s refusals of a path in reach: an agent that works in a copy, at a path of the
        project itself - through a listed folder that holds the project, or by its full path
        before its copy is made: refused (`OF_THE_PROJECT`), the project is changed by Take in only
        (K4: a tool's path is re-pointed into the copy at no cost); and another part, by its path
        in a copy of one part: not there - said so, and where to read it."""
        owner = self._copy_owner(ctx)
        # (Not one through the copy's links into the project's own: `_shared` holds those.)
        linked = any(within(target, there) for there in ws.links.values())
        if (
            owner is not None
            and self._copies.get(owner, True) is not None
            and (Workspace(ctx.folder).is_own(target))
            and not linked
            and (
                not ws.is_own(target)
                or Path(path).is_absolute()
                and self._copies.get(owner) is None
            )
            and not (await self._reads_left_out(ctx, name, target))
        ):  # (as below, `Outside`)
            raise ToolError(OF_THE_PROJECT.format(path=path))
        copy = self._copies.get(owner or "")
        if (
            copy is not None
            and copy.part
            and ws.is_own(target)
            and not os.path.lexists(target)
            and not copy.holds(ws.rel(target))
        ):
            raise ToolError(NOT_IN_THE_PART.format(path=path, part=copy.part, project=copy.project))

    async def _read_only_held(
        self: "AgentRunner",
        ctx: Ctx,
        call_id: str,
        ws: Workspace,
        asked: tuple[str, str, dict],
        target: Path,
    ) -> None:
        """`_outside`'s folders to read in only (`asked`: the tool, the path as written and the
        call's arguments): a change there by a file tool is judged, told so (`READ_ONLY`); a
        command that names one is told to its judge (0.2.1)."""
        name, path, args = asked
        changes = name in WRITE_TOOLS or name == "run_command"
        # A change in a folder to read in only that a folder to write in holds: the most specific
        # list wins.
        over = self._read_only_over(ctx, target) if changes and not ws.is_own(target) else None
        if over is not None and name == "run_command":
            self._noted_for(call_id, READ_ONLY, over)
        elif over is not None:
            if ".koloni" in standing_names(target.parts):  # (K2, before any judge: `_write`'s too)
                raise _NobodyToAsk(risk_judge.NOT_RUN.format(why=KOLONI_WRITE))
            facts = [context_fact("outside", WRITE_READ_ONLY, names=[str(over)])]
            shown = self._tool_shown(ctx, name, path, args, target)
            await self._judged(ctx, call_id, name, shown, facts, args=args)
        # So is a command that names a folder to read in only by its full path. (What
        # it names another way, or a program does unnamed, is not seen.)
        named = self._read_named(ctx, args.get("command")) if name == "run_command" else None
        if over is None and named is not None:
            self._noted_for(call_id, READ_ONLY, named)

    async def _outside_judged(
        self: "AgentRunner",
        ctx: Ctx,
        call_id: str,
        ws: Workspace,
        asked: tuple[str, str, dict],
        folder: Path,
        real: Path,
    ) -> Workspace:
        """`_outside`'s path outside everything listed (`asked`: the tool, the path as written and
        the call's arguments; `real`: where it really leads), on Full auto's judge's word
        (`_judged`): a change told it writes outside the project (and, where so, in a folder to
        read in only; a file that steers later work is judged again as such: `_write`); a read
        told what kind of place it is (`outside_read.kind_of`, `place_facts`) - one of a kind no
        judge is asked of
        (`outside_read.REFUSED`) not read, its agent told why. Through, that call alone may go
        there: a read where it really leads, a change in its folder. A command's folder is told to
        its own judge.
        shortcut: between the tool's own resolve and its open nothing holds the file; a link
        swapped there is read as the tool finds it - hold a handle from the look to the read if a
        swap is ever seen."""
        name, path, args = asked
        if name == "run_command":  # (0.2.1: no command card - its judge is told where it runs)
            self._noted_for(call_id, CWD_ELSEWHERE, real)
            return Workspace(ws.root, ws.links, [*ws.also, folder], wide=ws.wide)
        project = Path(ctx.folder)
        if name in WRITE_TOOLS:
            if ".koloni" in standing_names(real.parts):  # (K2, before any judge: `_write`'s too)
                raise _NobodyToAsk(risk_judge.NOT_RUN.format(why=KOLONI_WRITE))
            facts = [context_fact("outside", OUTSIDE, names=[str(real)])]
            if (over := self._read_only_over(ctx, real)) is not None:
                facts.append(context_fact("outside", WRITE_READ_ONLY, names=[str(over)]))
            facts += await asyncio.to_thread(self._write_place_facts, project, real)
            shown = self._tool_shown(ctx, name, path, args, real)
            await self._judged(ctx, call_id, name, shown, facts, args=args)
            return Workspace(ws.root, ws.links, [*ws.also, folder], judged=True, wide=ws.wide)
        # (Full access: no judge to tell the place's kind - what its tool cannot read, it says)
        kind = "plain"
        if not ws.wide:
            kind = await asyncio.to_thread(self._outside_kind, project, ws, name, path, real)
        if outside_read.decide(name, kind) != "judge":
            raise ToolError(await asyncio.to_thread(self._not_read, real, kind))
        read, facts = self._read_shown(ctx, name, path, args, real, kind)
        await self._judged(
            ctx,
            call_id,
            name,
            read,
            facts,
            kind,
            lambda: (self._outside_kind(project, ws, name, path, real), _leads_to(ws, path)),
            args,
        )
        return Workspace(ws.root, ws.links, [*ws.also, real], judged=True, wide=ws.wide)

    def _write_place_facts(self: "AgentRunner", project: Path, real: Path) -> list[tuple[str, str]]:
        """What a write outside is told of its place, as a read there is (`place_facts`: the
        system's, another user's, KOLONİ's, a store's name) - and the user's own programs' data.
        Blocking."""
        try:
            kind = outside_read.kind_of(real, False, project, self.settings.runtime_root)
        except OSError:
            return []
        if kind == "app_data":
            return [("place", DATA_WRITE)]
        return outside_read.place_facts("read_file", kind, real)

    def _read_shown(
        self: "AgentRunner", ctx: Ctx, name: str, path: str, args: dict, real: Path, kind: str
    ) -> tuple[dict, list[tuple[str, str]]]:
        """A read outside as its judge is shown it (`outside_read.prompt`: the read's JSON, masked)
        and what KOLONİ tells it of the place (`place_facts`) - a search's pattern or glob longer
        than LOOKS_CHARS shown cut, and said so (S3a's Q1, the owner: never a refusal)."""
        facts = outside_read.place_facts(name, kind, real)
        looks = {}
        for one, value in _looks(name, args).items():
            if len(value) > LOOKS_CHARS:
                facts.append(
                    ("cut", LOOK_CUT.format(what=one, length=len(value), most=LOOKS_CHARS))
                )
                value = f"{value[:LOOKS_CHARS]} …cut"
            looks[one] = raw.hidden(value)
        read = {
            "action": outside_read.DOES[name],
            "path": raw.hidden(str(real)),
            # (never a part `..` takes away: it is not read)
            "as_written": raw.hidden(os.path.normpath(path)),
            "by": _by(ctx),
            **looks,
        }
        return read, facts

    @staticmethod
    def _tool_shown(ctx: Ctx, name: str, path: str, args: dict, real: Path | None = None) -> dict:
        """A file tool's call as the command judge is shown it in a command's place (its "tool":
        `risk_judge.TOOL_CALL`): the path as written - and where it really leads, outside the
        project -, and who calls it; what it would write is `_shown_texts`' (by `_judged`)."""
        shown: dict = {"tool": name, "path": raw.hidden(path)}
        if real is not None and str(real) != path:
            shown["leads_to"] = raw.hidden(str(real))
        shown["by"] = _by(ctx)
        return shown

    async def _judged(
        self: "AgentRunner",
        ctx: Ctx,
        call_id: str,
        name: str,
        shown: dict,
        facts: list[tuple[str, str]],
        kind: str = "plain",
        look: Callable[[], object] | None = None,
        args: dict | None = None,
        where: str | None = None,
        keep: str | None = "",
    ) -> None:
        """A step of KOLONİ's own file tools that leaves the ordinary, put to Full auto's judge with
        what KOLONİ knows of it (`facts`) - no card (0.2.1's `k-yol-kartsiz`): a read outside on its
        own prompt (`shown` its read, with "action": `outside_read.prompt`, `kind` its place's),
        any other step in a command's place on the command judge's (`shown` with "tool":
        `_tool_shown`).
        Five ends, the same for every model: its "fine" runs it, kept for Decided for you
        (`JudgedRead`); its "risky" refuses it, its agent told so (`NOT_READ`,
        `risk_judge.REFUSED`) - the user asks again in their own words; where it could not look
        (no model, the turn past its token limit, a failed, late or unread answer, every judge out
        of room, KOLONİ's own failure) it runs, kept as such (`UNLOOKED`); the judge switched off,
        or the chat at Full access (`_not_judged`: then on Decided for you as such too), it runs;
        the user's words, or the place (`look`, called before the judge and after), not what the
        judge was shown once it answered - not run, "run it again" (K4). What KOLONİ saw
        goes on the call's row (`ToolCall.why_asked`). A code limit is the caller's, before this.
        A To-do task's turn is judged as any (S3a). `args`: the call's whole arguments - the
        judge's answer is kept by them, never by what it was shown of them (cut), and its words
        are looked at whole for orders. `where`: what its record names in place of a path - a
        send's host, "<server> · <tool>" (0.2.1's k-ag-kartsiz: those are shown their own way).
        `keep`: what KOLONİ's own look saw that the answer is kept by too (an MCP program's files
        with their digests, a skill's content); None - never kept: asked each time."""
        reads = "action" in shown
        args = args or {}
        if not reads and name in (*READ_TOOLS, *WRITE_TOOLS):
            shown, more = _shown_texts(shown, args, any(one[0] == "secret" for one in facts))
            facts = [*facts, *more]
        if off := self._not_judged(ctx):  # (Settings' switch off, or the chat at Full access)
            if off == levels.NOT_JUDGED:  # (on Decided for you as it ran: `decisions._reads`)
                self._judged_row(ctx, call_id, name, where, shown, {"why": off, "model": ""})
            self._said_on_row(ctx, call_id, facts, off)
            return
        row, total, capped = self._turn_refusals(ctx)
        if capped:  # (the answer's limit of refusals, commands' and steps' alike: refused unasked)
            self._judged_row(
                ctx, call_id, name, where, shown, {"why": risk_judge.CAPPED_WHY, "model": ""}, True
            )
            self._said_on_row(ctx, call_id, facts, REFUSED_ROW.format(why=risk_judge.CAPPED_WHY))
            if reads:
                raise ToolError(NOT_READ.format(why=NOT_READ_WHY["judged"]))
            raise _NobodyToAsk(risk_judge.REFUSED)
        try:
            seen = await asyncio.to_thread(_looked_at, look) if look else None
            record, why = await self._file_asked(ctx, shown, facts, kind, (args, keep))
            moved = look is not None and await asyncio.to_thread(_looked_at, look) != seen
        except (asyncio.CancelledError, ToolError):
            raise
        except Exception:  # (KOLONİ's own failing - a bug: it runs, as a command's does)
            log.warning(
                "run %s: Full auto's judge failed on a file tool", ctx.run_id, exc_info=True
            )
            record, why, moved = None, STEP_NOT_LOOKED, False
        if moved:
            raise (ToolError if reads else _NobodyToAsk)(RUN_AGAIN.format(why=CHANGED_AFTER))
        if record is None:
            said = UNLOOKED.format(why=why)
            self._judged_row(ctx, call_id, name, where, shown, {"why": said, "model": ""})
            self._said_on_row(ctx, call_id, facts, said)
            return
        risky = record["verdict"] != "fine"
        self._judged_row(ctx, call_id, name, where, shown, record, risky)
        end = REFUSED_ROW if risky else LET_THROUGH
        self._said_on_row(ctx, call_id, facts, end.format(why=record["why"] or NO_REASON))
        # (once the answer reaches its limit of refusals, its agent is told to stop trying, once)
        reached = row + 1 >= risk_judge.MOST_REFUSED_IN_A_ROW
        reached = reached or total + 1 >= risk_judge.MOST_REFUSED_IN_A_TURN
        stop = f" {risk_judge.STOP_TRYING}" if reached else ""
        if risky and reads:
            raise ToolError(NOT_READ.format(why=NOT_READ_WHY["judged"]) + stop)
        if risky:
            raise _NobodyToAsk(risk_judge.REFUSED + stop)

    async def _file_asked(
        self: "AgentRunner",
        ctx: Ctx,
        shown: dict,
        facts: list[tuple[str, str]],
        kind: str,
        asked: tuple[dict, str | None],
    ) -> tuple[dict | None, str]:
        """`_judged`'s question, with what the command gate uses: the judges asked one by one
        (`_judges_now`, `_judge_chain`), the user's words as the judge reads them (`_words_read`:
        their messages, their answers to the Orchestrator's questions, their Tells - a chat with no
        project too), the agent's earlier actions (masked) and its strict parser - and words that
        read like orders to a model, in the call or an earlier action, told as a fact. Its record
        ({"verdict", "why", "model"}), kept for the turn by what it was shown, the user's words and
        the agent; or None and why it could not look. The user's words changed while it looked:
        not run ("run it again"). `asked`: the call's whole arguments, and `_judged`'s `keep`."""
        args, keep = asked
        with self._factory() as session:
            conversation = session.get_one(Conversation, ctx.cid)
            said, digest, _leave = self._words_read(session, ctx, project_of(session, conversation))
            earlier = self._risk_earlier(session, ctx)
            judges, why = self._judges_now(session, ctx, conversation)
        told = json.dumps(shown, ensure_ascii=False)
        whole = json.dumps(args, ensure_ascii=False, sort_keys=True, default=str)
        # (each text as written: JSON's `\n` would run a line's last letter into the next word)
        facts = list(dict.fromkeys([*facts, *_orders_in(f"{told}\n{_texts(args)}", earlier)]))
        # (by the whole arguments: two writes, sends or MCP calls alike in what the judge is shown
        # are two questions; a read by what it is shown: its pages - `offset`, `limit` - are one)
        acts = "tool" in shown and shown["tool"] not in READ_TOOLS
        called = hashlib.sha256(whole.encode(errors="surrogatepass")).hexdigest() if acts else ""
        key = (READ_KEY, told, called, json.dumps(facts), digest, ctx.agent_id, keep)
        # (`keep` None: asked each time - a step on a site's page, whose form was typed before it;
        # an MCP program too big to hash)
        cache = {} if keep is None else self._risk_cache.setdefault(ctx.run_id, {})
        if isinstance(found := cache.get(key), dict):
            return found, ""
        if why:
            return None, why
        hidden = [(one, raw.hidden(sentence)) for one, sentence in facts]
        if "action" in shown:
            question = outside_read.prompt(said, shown, earlier, kind, hidden)
        else:
            command = {**shown, **({"facts": [list(one) for one in hidden]} if hidden else {})}
            question = risk_judge.prompt(said, command, earlier, None)
        got, failed, answered, refused = await self._judge_chain(ctx, judges, question)
        if got is None and refused and len(refused) == len(judges):
            return None, no_room.NO_ROOM_WHY.format(names=", ".join(dict.fromkeys(refused)))
        if got is None:
            return None, failed or FAILED
        if not self._words_still(ctx, digest):
            again = RUN_AGAIN.format(why=WORDS_MOVED_RISK)
            raise ToolError(again) if "action" in shown else _NobodyToAsk(again)
        record = {**got, "why": raw.hidden(got["why"]), **answered}
        cache[key] = record
        return record, ""

    def _judged_row(
        self: "AgentRunner",
        ctx: Ctx,
        call_id: str,
        name: str,
        where: str | None,
        shown: dict,
        record: dict,
        refused: bool = False,
    ) -> None:
        """A judged step of a file tool on record (`JudgedRead`): Decided for you lists the ones
        that ran (`decisions._reads`) - the judge's "fine" and those it could not look at (no
        model) -, a refusal is kept with `unread` "judged". Masked and cut to its columns."""
        with self._factory() as session:
            session.add(
                JudgedRead(
                    run_id=ctx.run_id,
                    agent_id=ctx.agent_id,
                    tool_call_id=call_id,
                    action=name,
                    path=where or shown.get("leads_to") or shown["path"],
                    why=record["why"][: risk_judge.WHY_CHARS],
                    model=record["model"][:200],
                    unread="judged" if refused else None,
                )
            )
            session.commit()

    def _said_on_row(self: "AgentRunner", ctx: Ctx, call_id: str, facts, end: str) -> None:
        """What KOLONİ saw of a judged file step, and how it ended, on its call's row
        (`ToolCall.why_asked`; S3a's "KOLONİ saw", masked and cut as a command's record has it)."""
        saw = _facts_of(facts).get("facts") or [SAW_OUTSIDE]
        self._set_call(ctx.cid, call_id, why_asked=SAW.format(facts="; ".join(saw), end=end))

    @staticmethod
    def _not_read(real: Path, why: str) -> str:
        """What the agent is told of a read KOLONİ does not read, the judge not asked
        (`outside_read.REFUSED`: a place never opened, one not there, one its tools do not read)."""
        if why in ("never", "network"):
            return NEVER_READ
        if not os.path.lexists(real):
            return NOT_THERE
        return NOT_READ.format(why=NOT_READ_WHY["odd"])

    def _outside_kind(
        self: "AgentRunner", project: Path, ws: Workspace, name: str, path: str, real: Path
    ) -> str:
        """What kind of place a read outside goes to (`outside_read.kind_of`; `project`: the folder
        the agent works in) - "odd" too where it is not there, or KOLONİ's own look at it fails;
        and, a file to read, "odd" for a hard link (the tool refuses one), "key" where read_file
        would show a key in it (`_shows_a_key`) - in programs' data also where a line holds a login
        (`outside_read.holds_a_login`), and "odd" where it is not text, holds a NUL or is larger
        than MAX_READ_BYTES (by its size: nothing of it read). Blocking."""
        try:
            return _kind_of(project, self.settings.runtime_root, ws, name, path, real)
        except OSError:
            return "odd"

    async def _outside_own(
        self: "AgentRunner", ctx: Ctx, call_id: str, ws: Workspace, name: str, path: str
    ) -> Workspace:
        """A path of the project itself, named from an agent's copy: a read of what the copy left
        out is let through for this call alone (a key in it judged); anything else is refused."""
        real = Path(os.path.realpath(ws.root / path))
        if await self._reads_left_out(ctx, name, real):
            # Granted this path alone, for this call; a secret's name is still refused
            # (`Workspace.resolve`), and a key in it judged.
            ws = Workspace(ws.root, ws.links, [*ws.also, real])
            if name == "read_file" and await asyncio.to_thread(_shows_a_key, ws, path):
                fact = ("secret", outside_read.PLACE["key"])
                await self._judged(
                    ctx, call_id, name, self._tool_shown(ctx, name, path, {}), [fact]
                )
            return ws
        # An agent in a working copy, naming a file of the project itself: what it
        # changes goes into its copy, and is taken in from there.
        raise ToolError(OF_THE_PROJECT.format(path=path))

    async def _reads_left_out(self: "AgentRunner", ctx: Ctx, name: str, target: Path) -> bool:
        """Whether a read tool may open a place of the project itself from the agent's copy: one
        a copy of what git tracks left out (`Copy.left_out`), or another part than the one a
        copy of a part holds. A read alone, never a change or a command.
        shortcut: KOLONİ's own read tools; a CLI's own Read there - another part's too - is as
        any read outside its copy: let its hook through too if CLIs are seen to need it."""
        copy = self._copies.get(self._copy_owner(ctx) or "")
        return (
            name in READ_TOOLS
            and copy is not None
            and bool(copy.git or copy.part)
            and (await asyncio.to_thread(copy.left_out, target))
        )

    def _noted_for(self: "AgentRunner", call_id: str, template: str, place: Path) -> None:
        """A fact of a run_command call's folder, for its gate (`_command_call`)."""
        fact = context_fact("outside", template, names=[str(place)])
        self._command_facts.setdefault(call_id, []).append(fact)

    def _read_named(self: "AgentRunner", ctx: Ctx, command: object) -> Path | None:
        """A folder to read in only (and not one to write in, too) that a command's text
        names by its full path - in any case, with either slash, quoted or not, and as a
        whole name: `D:\\ro` is not `D:\\robots` - or None."""
        if not isinstance(command, str):
            return None
        said = command.casefold().replace("/", "\\")
        write, read = self._lists(ctx)
        for folder in read:
            named = re.escape(folder.casefold().replace("/", "\\").rstrip("\\"))
            if folder not in write and re.search(named + r"(?![^\\\s\"'`;|&<>(),])", said):
                return Path(folder)
        return None

    def _not_the_store(
        self: "AgentRunner", path: str, folder: Path, holds: bool = True, wide: bool = False
    ) -> None:
        """The skills' store is never opened, nobody asked: as `never` has it for the app's
        own runtime folder, here also where a test's settings put it. Not `holds`: a folder
        for a list may hold it, as it may hold any place never opened (`listed_folder`) - nor at
        Full access (`wide`), where a list or search of a folder above it passes KOLONİ's own
        places by (`Workspace._walk`), and only a place KOLONİ keeps is refused."""
        store = (self.settings.runtime_root / "skills").resolve()
        if folder.is_relative_to(store) or holds and not wide and store.is_relative_to(folder):
            raise ToolError(f"{path!r} is never opened: it holds KOLONİ's own store of skills")
        if wide and (why := self._kolonis_record(path, folder)):  # (Full access: `never`'s `wide`)
            raise ToolError(why)

    def _kolonis_record(self: "AgentRunner", path: str, folder: Path) -> str:
        """Why a place KOLONİ keeps is never opened, "" elsewhere - at Full access, where no judge
        is told the place is KOLONİ's: its runtime as this app runs (`never` holds the one it finds
        in the environment, not this app's - a test's), and `outside_read.kolonis` - another
        project's `.koloni` (its agents' browser profiles), its working copies in the user's data
        folder (S2 of the Full access review)."""
        runtime = self.settings.runtime_root.resolve()
        if folder == runtime or folder.is_relative_to(runtime):
            return f"{path!r} is never opened: {OWN_RECORD}"
        if outside_read.kolonis(folder, runtime):
            return f"{path!r} is never opened at Full access: {outside_read.PLACE['koloni']}"
        return ""

    async def _ask_outside(
        self: "AgentRunner",
        ctx: Ctx,
        call_id: str,
        path: str,
        folder: Path | None,
        access: str = "write",
    ) -> str:
        """Ask the user whether a CLI's own tool may go to `path`, outside the project and the
        folders it also works in (`_native_outside`), or open a secret file (`_secret_reads`) -
        since 0.2.1's `k-yol-kartsiz` KOLONİ's own file tools ask Full auto's judge (`_judged`):
        the call is `pending` until they say. "folder" puts `folder` on the conversation's list for
        `access` - only one that is there (a new folder is allowed once: what it would hold is not
        known yet). No `folder`: any yes is for this one call, of a secret file. Their word ("once"
        or "folder"); _NobodyToAsk where the user says no. In a Full access chat no card: "once",
        its row saying so (`levels.NOT_JUDGED`)."""
        if self._full_access(ctx):
            self._set_call(ctx.cid, call_id, why_asked=levels.NOT_JUDGED)
            return "once"
        why = SECRET_CARD if folder is None else None
        secret = folder is None
        future: asyncio.Future[str] = asyncio.get_running_loop().create_future()
        self._outside_asks[call_id] = future
        # On the card: where the path really leads, which "Allow this folder" would open.
        self._set_call(
            ctx.cid,
            call_id,
            status="pending",
            outside_folder=str(folder) if folder and folder.is_dir() else None,
            why_asked=why,
        )
        self._update_run(ctx.run_id, ctx.cid, status="waiting_approval")

        def resolved(*_heard) -> None:
            # Once, and the moment the user has spoken: the agent may stand in line for
            # a place before it goes on, and the card is not left to be decided again.
            if self._outside_asks.pop(call_id, None) is not None:
                self._set_call(ctx.cid, call_id, status="running")

        try:
            word = await self._users_word(ctx, future, resolved)
        finally:
            resolved()
            self._update_run(ctx.run_id, ctx.cid, status="running")
        if word == "reject":
            rejected = SECRET_REJECTED if secret else OUTSIDE_REJECTED
            raise _NobodyToAsk(rejected.format(path=quoted(path)))
        if folder is not None and word == "folder" and folder.is_dir():
            field = "also_in" if access == "write" else "read_in"
            with self._factory() as session:
                conversation = session.get_one(Conversation, ctx.cid)
                if str(folder) not in getattr(conversation, field):
                    setattr(conversation, field, [*getattr(conversation, field), str(folder)])
                    session.commit()
                payload = conversation_out(conversation)
            self.bus.emit(ctx.cid, None, "conversation.updated", payload)
        return word

    def _add_dirs(self: "AgentRunner", ctx: Ctx) -> tuple[str, ...]:
        """The folders to write in that a CLI with tools of its own is given (`--add-dir`):
        none that holds a place KOLONİ never opens, or a folder to read in only."""
        write, read = self._lists(ctx)
        return tuple(f for f in write if _handed(f, write, read))

    async def _plain_read(
        self: "AgentRunner", ctx: Ctx, call_id: str, name: str, args: dict
    ) -> tuple[Workspace, dict]:
        """Where a chat with no folder reads a file, or lists a folder, the user names: by its
        full path ("~" for the home folder), for that one call (put on no list), and the call's
        arguments with where it really leads. Judged as any read outside a project is
        (`_judged`), told the chat has no folder (`outside_read.NO_FOLDER`) - the judge reads the
        chat's own words; a place KOLONİ never opens or a hard link is refused, nobody asked."""
        path = args.get("path")
        path = home_of(path) if isinstance(path, str) else path
        if not isinstance(path, str) or not Path(path).is_absolute():
            raise ToolError(f"path: give the full path of the file or folder - {NO_FOLDER}")
        named = Path(os.path.abspath(path))
        # A root nothing named is in (it is never made): every path is judged as outside.
        root = self.settings.runtime_root / "no-folder"
        also, wide = [named if name == "list_dir" else named.parent], self._full_access(ctx)
        ws = Workspace(root, also=also, judged=True, wide=wide)
        facts = [("place", outside_read.NO_FOLDER)]
        try:
            target = ws.resolve(path)
        except CliHome as exc:  # (a file of a CLI's settings: told so, for read_file only)
            if name != "read_file":
                raise ToolError(str(exc)) from None
            target = exc.real
            facts.append(("steering", exc.fact))
            ws = Workspace(ws.root, also=ws.also, granted=target, judged=True)
        except WorkspaceError as exc:  # (a link that leads elsewhere too: named as it is)
            raise ToolError(str(exc)) from None
        if ws.is_own(target) or wide and self._kolonis_record(path, target):  # (a link there too)
            raise ToolError(f"{path!r} is never opened: it is in KOLONİ's own runtime")
        if target.is_file() and has_other_names(target):
            raise ToolError(f"{path!r} is not read: {LINKED_ELSEWHERE}")
        cli = ws.granted is not None  # (a CLI's settings: its own fact, no place's kind)

        def look() -> tuple[str, Path]:
            kind = "plain" if cli or wide else self._outside_kind(root, ws, name, path, target)
            return kind, ws.resolve(path)

        kind = (await asyncio.to_thread(look))[0]
        if outside_read.decide(name, kind) != "judge":
            raise ToolError(await asyncio.to_thread(self._not_read, target, kind))
        read, more = self._read_shown(ctx, name, path, args, target, kind)
        await self._judged(ctx, call_id, name, read, [*facts, *more], kind, look, args)
        return ws, {**args, "path": str(target)}
