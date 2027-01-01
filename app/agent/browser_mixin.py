"""The agent's own browser (`app.toolbox.browser`): the browser_* tools, which sites it may open and
what a page may do unwatched, its screenshots, and view_image's copies of pictures (and a CLI's
own look at one) - `BrowserMixin`.
"""

import asyncio
import contextlib
import os
import re
import time
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

from sqlalchemy import select

from app.agent.cards import _who
from app.agent.ctx import Ctx, _Transcript, _Watch
from app.agent.outside_mixin import TOOL_ORDERS, _by, _shown_cut
from app.agent.words import IMAGE_EXT, IMAGE_HERE, IMAGE_MIME, IMAGE_SHOWN
from app.db.models import AllowedWeb, Conversation, Message, ShownFile
from app.judge import as_json, injection
from app.shell.command_facts import context_fact
from app.shell.commands import web_rules_here
from app.toolbox import browser, diagram, web
from app.toolbox.tools import ToolError
from app.workspace import (
    Workspace,
    WorkspaceError,
    attachments,
    copies,
    is_secret,
    koloni,
    project_files,
    views,
)

if TYPE_CHECKING:
    from app.agent import AgentRunner

# view_image - the largest image it reads.
IMAGE_MOST = 10 * 2**20

UNDER_STEP = " (the user sees it under the step: "  # (+ its copy's path and ")": `_picture`)

# Of a screenshot's page that is wider than its window (`Browser.wider`).
WIDE = "the page is wider than this window: it scrolls sideways, or what runs over is cut off; "

# The arguments of a CLI's own image look that name the file (`_own_look`).
LOOK_PATHS = ("path", "file_path", "AbsolutePath")

KEY_HELD = (
    "not pressed: on a site, a key goes into a password field (or a field KOLONİ cannot see, "
    "in a frame) only through browser_type, which KOLONİ's judge looks at first"
)

# What Full auto's judge is told of a step on a site's page (`_page_stop`, `_site`; 0.2.1's
# k-ag-kartsiz: no card) - the page's words in `said`, as JSON: they are the site's, not KOLONİ's.
PAGE_ACT = "on the site {names} it would {said}"
OKS = "and press OK on the question the page then asks, which KOLONİ has not seen"
OPENS = (
    "open a page and press OK on a question it asks as it opens, or on whether to leave the page "
    "open now unsaved; KOLONİ has not seen the question"
)
PAYS = (
    "the page's words on it name a payment, a purchase, an order, a subscription or deleting an "
    "account"
)
ASK_FIRST = "the user marked the site {host} Ask first"


# A page step's arguments its judge is shown (`_page_shown`): its tools' own, in this order -
# never another key a model adds (one named "action" or "tool" would pass for KOLONİ's own).
PAGE_KEYS = ("selector", "text", "key", "x", "y", "mark", "ok")


def _page_shown(
    name: str, site: str | None, args: dict, kind: str, facts: list[tuple[str, str]]
) -> dict:
    """A step on a site's page as its judge is shown it: the tool, the site, then its own
    arguments (`PAGE_KEYS`) - each text masked and cut (`_shown_cut`), and what was typed where
    KOLONİ cannot see (`browser.stop`'s `kind`: a password field, a hidden one, a frame or a page it
    could not read - "sign" of a browser_type) by its length only."""
    hidden = name == "browser_type" and kind in ("password", "field", "sign")
    shown: dict = {"tool": name, "site": site}
    for key in PAGE_KEYS:
        value = args.get(key)
        if key == "text" and hidden and isinstance(value, str):
            shown["text_chars"] = len(value)  # (a password, or what may be one)
        elif isinstance(value, str):
            shown[key] = _shown_cut("page", key, value, facts)
        elif isinstance(value, int | float) and not isinstance(value, bool):
            shown[key] = value
    return shown


def _number(args: dict, key: str) -> float | None:
    """A number argument of a browser tool; None when it is not given (or not a number)."""
    value = args.get(key)
    return float(value) if isinstance(value, int | float) and not isinstance(value, bool) else None


def _ok(args: dict) -> str | None:
    """What a call answers the page's question OK with (`Browser.saying`); None: not said."""
    ok = args.get("ok")
    return ok if isinstance(ok, str) and ok.strip() else None


class BrowserMixin:
    """The agent's own browser in `AgentRunner`: its tools, its site rules, its pictures."""

    # --- the agent's own browser (`app.toolbox.browser`) -----------------------------

    async def _browser(
        self: "AgentRunner", ctx: Ctx, ws: Workspace, call_id: str, name: str, args: dict
    ) -> str:
        """A browser tool: on the agent's own headless browser, started at its first. Only
        this machine's previews are opened (`browser.allowed`) - nor is anything a page loads
        by itself that is not (`Browser._judge`); what was refused ends the result. A preview
        opens unasked: it cannot reach out. A site out on the internet is opened too where the
        user allows it (`_site`, which may ask Full auto's judge), in a browser started for sites
        alone (`Browser.away`) - a preview and a site never share one: opening the other kind
        starts the browser anew, empty. ToolError where no browser is installed (`browser.NONE`),
        or where the agent's browser has ended because its fence no longer held (any tool but
        browser_open; an open starts a new one); a browser error comes back as a ToolError with
        what was refused appended."""
        if args.get("ok") is True:  # (a switch, as models send one)
            args = {**args, "ok": "yes"}
        command = browser.find_browser()
        if command is None:
            raise ToolError(browser.NONE)
        site = self._site_named(ctx, name, args)
        held = site is not None and await self._site(ctx, call_id, args, site)
        if site is not None:
            try:  # (as `_web`: what the name stands for is looked up after the yes, not before)
                await browser.looked_up(args["url"].strip())
            except browser.BrowserError as exc:
                raise ToolError(str(exc)) from None
        one = self._browsers.get(ctx.agent_id)
        if one is not None and (one.gone or name == "browser_open" and one.away != bool(site)):
            # Ended where its fence no longer held (`Browser._die`): a new one only on an open.
            if name != "browser_open":
                raise ToolError(browser.ENDED + one.refused())
            self._browsers.pop(ctx.agent_id, None)
            await one.close()
            one = None
        try:
            if one is None:
                folder = self._own_folder(ctx)  # (made here, not as the agent opens)
                browser.sweep(
                    folder, keep=set(self._browsers), pictures=lambda: self._answer_shots(ctx.cid)
                )
                one = browser.Browser(folder, ctx.agent_id)
                # (In the list while it starts: another agent's sweep keeps its profile then.)
                self._browsers[ctx.agent_id] = one
                try:
                    await one.start(command, ws, self._closed_ports(), away=site is not None)
                except BaseException:
                    self._browsers.pop(ctx.agent_id, None)
                    await one.close()
                    raise
            # (A provider added since: its port is closed from this call on.)
            one.closed = self._closed_ports() | {one.port or 0}
            if one.away:
                # A yes held for this browser (`_site`) lets its pages go on within the site.
                # A site on the list taken off it is out from this call; one marked Ask first
                # too, but for the one this call was just asked about.
                # shortcut: such a yes holds till the browser ends (the agent's work, or an
                # open of a preview); end it with the turn if that is seen to matter.
                rules = self._page_rules(ctx.cid)
                if held:
                    one.once.add(site)
                one.once -= {host for host, ask in rules.items() if ask and host != site}
                one.sites = frozenset(one.once) | {host for host, ask in rules.items() if not ask}
            said = await self._browser_does(ctx, ws, call_id, name, args, one, site)
            return said + one.refused()
        except browser.BrowserError as exc:
            raise ToolError(str(exc) + (one.refused() if one else "")) from None

    def _site_named(self: "AgentRunner", ctx: Ctx, name: str, args: dict) -> str | None:
        """The site out on the internet a browser_open names; None for this machine's page."""
        try:
            return browser.site_of(args.get("url")) if name == "browser_open" else None
        except browser.BrowserError as exc:
            raise ToolError(str(exc)) from None

    def _answer_shots(self: "AgentRunner", cid: str) -> set[str]:
        """All chats in the project share the folder. Each can keep its own pictures."""
        with self._factory() as session:
            project = session.get_one(Conversation, cid).project_id
            chats = select(Conversation.id).where(Conversation.project_id == project)
            shown = set(
                session.execute(
                    select(ShownFile.conversation_id, ShownFile.path).where(
                        ShownFile.conversation_id.in_(chats),
                        ShownFile.path.startswith(".koloni/browser/shots/"),
                    )
                )
            )
            answers = session.execute(
                select(Message.conversation_id, Message.content).where(
                    Message.conversation_id.in_(chats),
                    Message.role == "assistant",
                    Message.content.contains(".koloni/browser/shots/"),
                )
            )
            return {
                PurePosixPath(path).name
                for chat, text in answers
                for path in browser.SHOT.findall(text)
                if (chat, path) in shown
            }

    async def _browser_does(
        self: "AgentRunner",
        ctx: Ctx,
        ws: Workspace,
        call_id: str,
        name: str,
        args: dict,
        one: "browser.Browser",
        site: str | None,
    ) -> str:
        """`_browser`'s tool itself, on the agent's browser as it stands: what it says.
        A name that is none of the others is browser_scroll. On a site's page a click or a
        typed field may go to Full auto's judge first (`_page_stop`). ToolError for a missing
        `text` or `dy`."""
        if name == "browser_open":
            if site is None:
                url = browser.allowed(args.get("url"), ws, one.closed)
            else:
                url = args["url"].strip()
                browser.outside(url, one.sites, one.closed, main=True)
            with one.saying(_ok(args), site):
                said = "opened " + await one.open(url)
        elif name == "browser_console":
            said = one.console()
        elif name == "browser_read":
            said = await one.read()
        elif name == "browser_screenshot":
            await one.window(args.get("width"), args.get("theme"))
            said = await self._shot(ctx, one, call_id, args.get("marks") is True, (ws, args))
        elif name == "browser_click":
            at, named = await one.point(
                args.get("selector"),
                args.get("text"),
                _number(args, "x"),
                _number(args, "y"),
                _number(args, "mark"),
            )
            host = None
            if one.away:
                found = await one.what(at=at)
                host = await self._page_stop(ctx, call_id, one, ("click", found), (name, args))
            with one.saying(_ok(args), host):
                said = await one.click_at(at, named)
        elif name == "browser_type":
            if not isinstance(args.get("text"), str):
                raise ToolError("missing required argument: text")
            said = await one.type(
                args.get("selector"),
                args["text"],
                (lambda found: self._page_stop(ctx, call_id, one, ("type", found), (name, args)))
                if one.away
                else None,
            )
        elif name == "browser_key":
            said = await self._browser_key(ctx, call_id, one, args)
        else:
            dy = _number(args, "dy")
            if dy is None:
                raise ToolError("missing required argument: dy")
            said = await one.scroll(dy)
        return said

    async def _browser_key(
        self: "AgentRunner", ctx: Ctx, call_id: str, one: "browser.Browser", args: dict
    ) -> str:
        """`_browser`'s browser_key: a key pressed, held on a site's page as a click is.
        On a site's page one character goes into a password field (or a field KOLONİ cannot
        see) only through browser_type, which its judge looks at: a key there is refused
        (`KEY_HELD`, K4); Enter, a space or one that says `ok` is judged like a click
        (`_page_stop`)."""
        if not isinstance(args.get("key"), str):
            raise ToolError("missing required argument: key")
        # (Read here, before it is judged: on a site a space may press a button.)
        key = " " if args["key"] == "Space" else args["key"]
        ok, host = _ok(args), None
        if one.away and (ok is not None or len(key) == 1 or key == "Enter"):
            found = await one.what(press=True)
            # (Else a password goes in a key at a time, past its judge.)
            if len(key) == 1 and browser.keys_held(found):
                raise ToolError(KEY_HELD)
            if ok is not None or key in ("Enter", " "):
                act = ("press", found)
                host = await self._page_stop(ctx, call_id, one, act, ("browser_key", args))
        with one.saying(ok, host):
            return await one.key(key)

    async def _site(self: "AgentRunner", ctx: Ctx, call_id: str, args: dict, host: str) -> bool:
        """Whether the agent opens `host`, a site out on the internet (`browser.site_of`), as a
        web request is: unasked, and not put on the list - a site the project allows too (its mark
        False) - but one the user marked Ask first is put to Full auto's judge (`_judged`, told
        `ASK_FIRST`; 0.2.1's k-ag-kartsiz, the owner's Q3: the judge decides in the user's place),
        and so is an open that says `ok` (`OPENS`).
        True: it is held for this browser alone (`Browser.once`) - a marked one let through, or an
        unmarked one. A To-do task's turn opens sites as any."""
        marked, ok, url = self._page_rules(ctx.cid).get(host), _ok(args), args["url"].strip()
        if marked or ok is not None:
            facts = [("site", ASK_FIRST.format(host=as_json(host)))] if marked else []
            shown = {"tool": "browser_open", "site": host}
            shown |= {"url": _shown_cut("site", "url", web.kept_url(url), facts), "by": _by(ctx)}
            if ok is not None:
                facts.append(context_fact("page", PAGE_ACT, OPENS, [host]))
                shown["ok"] = _shown_cut("page", "ok", ok, facts)
            await self._judged(
                ctx, call_id, "browser_open", shown, facts, args=args, where=host, keep=None
            )
        return marked is not False

    async def _page_stop(
        self: "AgentRunner",
        ctx: Ctx,
        call_id: str,
        one: "browser.Browser",
        act: tuple[str, object],
        asked: tuple[str, dict],
    ) -> str:
        """On a site's page, an action (`act`: "click", "type" or "press", and what is there) that
        sends a form, types into a password field or a field KOLONİ cannot see into, clicks words
        like Sign in or Pay, says `ok` to what the page then asks (`OKS`), or acts inside a frame or
        on what cannot be read (`browser.stop` fails closed) is put to Full auto's judge first
        (`_judged`; 0.2.1's k-ag-kartsiz: no card), told what it would do (`PAGE_ACT`) - and, where
        the page's words pay, buy or delete an account, so (`PAYS`; the owner's Q4: fine only on the
        user's own words for it). `asked`: the tool and its arguments - what was typed into a
        password field shown by its length only. Let through, the form it sends may go
        (`Browser.posting`), and an OK of its own to a question of the host given back - the one
        the judge was told, "" where KOLONİ could not tell or nobody was asked."""
        name, args = asked
        ok = act[0] != "type" and _ok(args) is not None  # (browser_type says none)
        stopped = browser.stop(act[1], act[0], ok)
        if stopped is None:
            return ""
        kind, said, host = stopped
        said += f" - {OKS}" if ok else ""
        facts = [context_fact("page", PAGE_ACT, said, [host or "an unknown site"])]
        words = str(act[1].get("words") or "") if isinstance(act[1], dict) else ""
        if kind in ("form", "sign") and browser.PAY_WORDS.search(words):
            facts.append(("pays", PAYS))
        if injection.scan(said, "command"):  # (the page's words: a site's, never KOLONİ's)
            facts.append(("orders", TOOL_ORDERS))
        shown = _page_shown(name, host or None, args, kind, facts)
        shown["by"] = _by(ctx)
        # (asked each time - what a form sends was typed before it: `keep` None)
        await self._judged(
            ctx, call_id, name, shown, facts, args=args, where=host or "?", keep=None
        )
        if kind in ("form", "sign"):
            one.posting = time.monotonic() + browser.LOAD_WAIT
        return host

    def _page_rules(self: "AgentRunner", cid: str) -> dict[str, bool]:
        """The sites the project's agents open, each with its Ask first mark, as they stand
        right now: a site held twice (the chat's and the project's) is asked about if either
        says so."""
        marks: dict[str, bool] = {}
        with self._factory() as session:
            for rule in session.scalars(
                web_rules_here(session.get_one(Conversation, cid)).where(AllowedWeb.kind == "page")
            ):
                marks[rule.host] = marks.get(rule.host, False) or rule.ask_first
        return marks

    def _own_folder(
        self: "AgentRunner",
        ctx: Ctx,
        sub: str = "browser",
        what: str = "the browser is not started there",
    ) -> Path:
        """`.koloni/<sub>` of the project, KOLONİ's own folder (`koloni.own_folder`) made, looked at
        from the root down: a link (a junction at .koloni/browser) would put the profile and the
        screenshots outside it. ToolError, ending with `what`, where it is a link or leads outside
        the project."""
        top = sub.split("/")[0]
        koloni.own_folder(ctx.folder, top)
        root = Path(ctx.folder).resolve()
        try:
            folder = project_files._where(root, f"{koloni.FOLDER}/{sub}")
        except views.Refused:
            raise ToolError(f"the project's .koloni/{top} is a link: {what}") from None
        if not folder.resolve().is_relative_to(root):
            raise ToolError(f"the project's .koloni/{top} leads outside it: {what}")
        return folder

    def _view_image(self: "AgentRunner", ctx: Ctx, ws: Workspace, call_id: str, args: dict) -> str:
        """The view_image tool: an image of the project (or of the agent's copy), read as the
        view beside the chat reads a file (`views.read_file`: never outside, nor a secret, nor a
        hard link) and taken for one by its bytes, never its name. A copy of it in `.koloni/images/`
        is shown to the model at its next step where it takes images (`_history`, as a screenshot
        is) and to the user under the step. Nobody is asked: it only reads, as
        read_file does. The model gets the image's size and where it is shown (`IMAGE_HERE` in
        a CLI session's result, `IMAGE_SHOWN` at its next step), or why it is not: its model
        takes no images, it is over the size the model is sent, or it is not shown. ToolError
        for a missing or unusable `path`, a secret file, an image over `IMAGE_MOST`, a file that
        is no image by its bytes (PNG, JPEG, GIF or WebP)."""
        path = args.get("path")
        if not isinstance(path, str):
            raise ToolError("missing required argument: path")
        try:
            rel = ws.rel(ws.resolve(path))
        except WorkspaceError as exc:
            raise ToolError(str(exc)) from None
        except (OSError, ValueError):  # (a name no file system takes: a NUL in it)
            raise ToolError(f"{path!r} is not a path of a file") from None
        # shortcut: a git-ignored image the agent's git copy left out is "no such file" here,
        # where read_file reaches it in the project (`_reads_left_out`); open it the same way
        # if agents in copies are seen to need one.
        if is_secret(rel) or not os.path.isabs(path) and is_secret(path):
            raise ToolError(f"{path!r} is a secret file (keys, passwords): it is never looked at")
        try:
            data = views.read_file(ws, rel, IMAGE_MOST)
        except views.Refused as exc:
            raise ToolError(
                f"{path!r} is over {IMAGE_MOST // 2**20} MB"
                if exc.status == 413
                else f"{path!r}: {exc}"
            ) from None
        kind, mime = attachments.kind_of(data, rel)
        if kind != "image":
            raise ToolError(f"{path!r} is not an image by its bytes: PNG, JPEG, GIF or WebP")
        size = attachments.image_size(data)
        said = f"{size[0]}×{size[1]}" if size else "?×?"
        said += f", {attachments.size_text(len(data))}"
        in_result = bool(getattr(ctx.model, "session", False))  # (`IMAGE_HERE`)
        with self._factory() as session:
            takes, _without, most = self._takes(session, ctx, in_result)
        copy = self._image_copy(ctx, call_id, rel, data, mime)
        if "image" not in takes:
            return f"{_who(ctx)} does not take images; its size is {said}{copy}"
        if len(data) > most:  # (never more than the view serves: `_history` sends the copy)
            return (
                f"{rel}, {said}: over {attachments.size_text(most)}, too big to be shown "
                f"to {_who(ctx)} as it is{copy}"
            )
        if in_result:
            self._in_result[call_id] = (mime, data)
            return f"{rel}, {said}: {IMAGE_HERE}{copy}"
        if not copy.startswith(UNDER_STEP):  # (`_history` sends the copy: there is none)
            return f"{rel}, {said}: not shown to you{copy}"
        return f"{rel}, {said}: {IMAGE_SHOWN}{copy}"

    def _image_copy(
        self: "AgentRunner", ctx: Ctx, call_id: str, rel: str, data: bytes, mime: str
    ) -> str:
        """A copy of an image an agent looked at, under `.koloni/images/`, put before the user under
        its call's step (`app.api.views` serves it under the call's id). What its result says of
        that, at its end: the copy (`UNDER_STEP`), or why there is none - too big for the view
        (`views.MAX_BYTES`), or not written. It is in a folder of the call's own, by the image's
        own name - what the step and the Workspace tab say - with its type's ending."""
        if len(data) > views.MAX_BYTES:
            return f" (too big to show under the step: over {views.MAX_BYTES // 2**20} MB)"
        # (Short of a file system's 255; a name the view would refuse - a device's, or one
        # that reads as a secret's once its signs are gone - is none of the image's own.)
        stem = re.sub(r"[^\w .()+-]", "_", PurePosixPath(rel).stem)[:100].strip(" .") or "image"
        name = f"{stem}.{IMAGE_EXT[mime]}"
        if views.DEVICES.fullmatch(name) or is_secret(name):
            name = f"image.{IMAGE_EXT[mime]}"
        folder = f"{ctx.agent_id[:8]}-{call_id[:8]}"
        try:
            images = self._own_folder(ctx, "images", "the image is not copied there")
            # (Those over a week old go as a new one comes, as screenshots go as a browser starts -
            # off the event loop: the first sweep after an upgrade may take thousands. This call's
            # folder, made now, is never old enough to go with them.)
            asyncio.get_running_loop().run_in_executor(None, browser.sweep_images, images)
            target = images / folder
            target.mkdir(parents=True, exist_ok=True)
            (target / name).write_bytes(data)
        except OSError as exc:
            return (
                f" (not shown under the step: its copy could not be written: {exc.strerror or exc})"
            )
        copy = f"{koloni.FOLDER}/images/{folder}/{name}"
        with self._factory() as session:
            session.add(
                ShownFile(id=call_id, conversation_id=ctx.cid, agent_id=ctx.agent_id, path=copy)
            )
            session.commit()
        self.bus.emit(
            ctx.cid,
            ctx.run_id,
            "view.shown",
            {"id": call_id, "path": copy, "agent_id": ctx.agent_id, "note": None},
        )
        return f"{UNDER_STEP}{copy})"

    def _own_look(
        self: "AgentRunner",
        ctx: Ctx,
        transcript: "_Transcript",
        watch: "_Watch",
        call_id: str,
        name: str,
        args: dict,
        said: str,
        under: str | None,
        unasked: bool,
    ) -> None:
        """A native CLI looked at an image with a tool of its own (`IMAGE_LOOKS`): its model
        saw it, so the user is shown it under that call as under a view_image's - an image by
        its name, then its bytes. A secret, or a file outside the project, is not copied; one
        KOLONİ was not asked about (`unasked`) gets a note in red, as KOLONİ could not stop it.
        Its model is told nothing. A file that is gone, too big or a hard link shows nothing."""
        path = next(
            (given for key in LOOK_PATHS if isinstance(given := args.get(key), str) and given), None
        )
        if path is None or os.path.splitext(path)[1].lower().lstrip(".") not in {
            *IMAGE_MIME,
            "jpeg",
        }:
            return
        ws = watch.copy.workspace() if watch.copy else Workspace(ctx.folder)
        try:
            rel = ws.rel(ws.resolve(path))
        except (WorkspaceError, OSError, ValueError):
            rel = None
        if rel is None or is_secret(rel):
            if not unasked:  # (it asked, and was let: an added folder, a card's yes)
                return
            # shortcut: an image KOLONİ handed it itself outside the project (an attachment's
            # copy) would be named here too; none is measured to be looked at with these tools.
            what = (
                "outside the project folder" if rel is None else ("a secret file (keys, passwords)")
            )
            self._note(
                ctx,
                transcript,
                "image_look",
                {"path": path},
                "failed",
                f"{name} showed its model {path!r}, {what}: KOLONİ cannot stop a CLI's "
                "own tool; it is not copied for the user",
                parent=under,
            )
            return
        try:
            data = views.read_file(ws, rel, IMAGE_MOST)
            kind, mime = attachments.kind_of(data, rel)
            copy = self._image_copy(ctx, call_id, rel, data, mime) if kind == "image" else ""
        except (views.Refused, ToolError, OSError):
            return  # (gone, too big, a hard link, or .koloni/images a link: nothing shown)
        if copy != "":
            self._set_call(ctx.cid, call_id, result=(said + copy).lstrip())

    async def _shot_saved(
        self: "AgentRunner", ctx: Ctx, ws: Workspace, data: bytes, path: object
    ) -> str:
        """A screenshot also saved where the agent asked (`path`, a new .png - where its
        `write_file` would write: its line's working copy, made now if need be; never `.koloni`, a
        secret's or a steering name, nor through a link: `write_into`), put before the user as a
        drawn diagram is; what the result says of it ("" for no path). Only for a role that
        writes files."""
        if path is None:
            return ""
        if not isinstance(path, str) or not path.casefold().endswith(".png"):
            return "not saved at path: give a .png of the project; "
        if "write_file" not in ctx.tools:
            return f"not saved at {path}: this role cannot write files; "
        if "write_file" in self._off():
            return f"not saved at {path}: write_file is switched off on the Tools page; "
        rel = path.replace("\\", "/").removeprefix("./")
        owner = self._works_in(ctx)
        copy = await self._working_copy(ctx, owner) if owner else None
        ws = copy.workspace() if copy else ws
        if Path(path).is_absolute():  # (as a native CLI names its files: by a short name too)
            try:
                rel = ws.rel(ws.resolve(path))
            except WorkspaceError as exc:
                return f"not saved at {path}: {exc}; "
        # (As `_copy_ws`: never where a copy does not reach the project.)
        if copy and copies.under(rel.split("/"), copies.NOT_COPIED | copies.LINKED):
            return f"not saved at {path}: that folder is not taken in from a working copy; "
        try:
            out = diagram.write_into(ws, rel, data, new=True)
        except WorkspaceError as exc:
            return f"not saved at {path}: {exc}; "
        # (KOLONİ's own write: not put down to a CLI at work beside it - `_write`.)
        await self._seen_by_watchers(ctx, {out}, copy)
        with contextlib.suppress(ToolError):
            self._show(ctx, ws, {"path": out, "note": "a screenshot of the page"})
        return f"also saved at {out}; "

    async def _shot(
        self: "AgentRunner",
        ctx: Ctx,
        one: "browser.Browser",
        call_id: str,
        marks: bool = False,
        asked: tuple[Workspace, dict] | None = None,
    ) -> str:
        """A screenshot: saved in `.koloni/browser/shots/` for the user (and where `asked` - the
        agent's workspace and arguments - names a path, there too: `_shot_saved`), put in the view
        beside the chat under the call's own id (`app.api.views` serves it there), and shown to the
        model at its next step where it takes images (`_history`) - a CLI's, session or native, in
        this result (as `_view_image`'s). With `marks`, numbered, and the list of the numbers first
        in the result, which says the window's size and theme, and of a page wider than it (`WIDE`).
        A model not known to see images is told where the screenshot is saved and to read the page
        with browser_read; so is a CLI's whose image is over the size it is sent."""
        data, listed = await one.screenshot(marks)
        wide = False
        with contextlib.suppress(browser.BrowserError):  # (a page going elsewhere: not known)
            wide = await one.wider()
        # (A name the agent gives in this folder is the picture's: its answer shows it by that name,
        # whatever else the result says - seen of haiku, and the user got a dead link.)
        path = str(asked[1].get("path") or "").replace("\\", "/") if asked else ""
        own = browser.SHOT.search(path)
        rel = (
            own[0] if own else f"{koloni.FOLDER}/browser/shots/{ctx.agent_id[:8]}-{call_id[:8]}.png"
        )
        target = one.profile.parent / "shots" / rel.rsplit("/", 1)[1]
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            with target.open("xb") as file:  # (never over the picture of another answer)
                file.write(data)
        except FileExistsError:
            raise ToolError(
                f"path: {rel} is already there - name another, or leave path out"
            ) from None
        # (A native CLI keeps its own loop, as a session does.)
        in_result = any(getattr(ctx.model, how, False) for how in ("session", "native"))
        with self._factory() as session:
            takes, _without, most = self._takes(session, ctx, in_result)
            session.add(
                ShownFile(id=call_id, conversation_id=ctx.cid, agent_id=ctx.agent_id, path=rel)
            )
            session.commit()
        self.bus.emit(
            ctx.cid,
            ctx.run_id,
            "view.shown",
            {"id": call_id, "path": rel, "agent_id": ctx.agent_id, "note": None},
        )
        # (A sub-agent's `show` may be of its own copy, where this picture is not.)
        front = (
            " - show brings it to the front" if ctx.depth == 0 and "show" not in self._off() else ""
        )
        said = (
            f"marks (for browser_click's mark): {listed}\n" if marks else ""
        ) + f"screenshot saved: {rel} (for the user on a tab beside the chat{front}); "
        said += f"taken at {one.px}x{browser.HEIGHT}, {one.theme} theme; "
        said += WIDE if wide else ""
        if asked is not None and not own:
            said += await self._shot_saved(ctx, asked[0], data, asked[1].get("path"))
        if "image" not in takes:
            return said + (
                "your model is not known to see images, so it is not shown to you: "
                "browser_read gives the page's text and outline"
            )
        if not in_result:
            return said + IMAGE_SHOWN
        if len(data) > most:
            return said + (
                f"over {attachments.size_text(most)}, too big to be shown to you: "
                "browser_read gives the page's text and outline"
            )
        self._in_result[call_id] = ("image/png", data)
        return said + IMAGE_HERE
