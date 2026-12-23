"""The user's computer in an agent's hands (`app.computer`): the computer_* tools, which programs it
may use and what a press may do unwatched, and that one agent uses it at a time - `ComputerMixin`.
"""

import asyncio
import contextlib
import re
import sys
from collections.abc import Callable
from dataclasses import dataclass, field, fields
from typing import TYPE_CHECKING

from app.agent.cards import _who
from app.agent.ctx import Ctx, _NobodyToAsk
from app.agent.outside_mixin import TOOL_ORDERS, _by, _shown_cut
from app.agent.words import IMAGE_HERE, IMAGE_SHOWN
from app.computer import base
from app.computer.client import Computer, picture
from app.db.models import Flag, Message
from app.executors.host import STARTED
from app.judge import injection, push_judge
from app.llm import raw
from app.shapes.serialize import message_out
from app.shell.command_facts import context_fact
from app.shell.command_runner import refused_by_rule
from app.shell.commands import hide_keys
from app.teams.roles import COMPUTER_LIGHT
from app.toolbox import web
from app.toolbox.tools import ToolError
from app.workspace import Workspace, WorkspaceError, attachments

if TYPE_CHECKING:
    from app.agent import AgentRunner

# How long a call waits for another agent to be done with the computer.
WAIT_MOST = 600.0
THE_COMPUTER = "the computer"  # (what a waiting agent's row says it waits for)
STILL_USED = (
    "not done: {name} has used the computer for the last {minutes} minutes, and one agent at a "
    "time does. Go on with something else, and try again later"
)
# What a window says is data: named so in its frame (`web.framed`).
IN_A_WINDOW = "content of a window on the user's computer"
SCREEN = "the whole screen"

# Said once, the first time a picture of the computer is taken.
TOLD_FLAG = "computer_told"
FIRST_USE = (
    "An agent looked at your computer for the first time. The picture, and what it reads in a "
    "window, goes to the provider of the model that agent uses. Ctrl+Shift+F9, or Stop on the bar "
    "at the top of the screen, stops it at once; the Tools page switches the Computer tools off."
)

# What Full auto's judge is told (`risk_judge.GUIDANCE`: "program", "button").
PROGRAM = "it would use a program no agent of this chat opened, the user's own - its name: {names}"
WHOLE_SCREEN = "it would look at the whole screen, with everything the user has open on it"
ACT = "in the program {names} it would {said}"
UNSEEN_LINE = (
    "in the terminal of {names} it would press Enter on a line KOLONİ did not see written: it may "
    "run any command"
)

NEEDS_COMMANDS = (
    "not done: it runs commands, and {why}. Say what is to be run in your answer instead"
)
NO_PASTE = (
    "not done: KOLONİ cannot see what a paste would run in a terminal. Write the command itself, "
    "with run_command or computer_type"
)
NO_PUSH = "not done: push with run_command, where KOLONİ can look at what goes out"
NO_ADDRESS = "not opened: a web address is opened with browser_open"
MAC = sys.platform == "darwin"
MAC_LEAVES = ("space", "tab", "q", "esc")
ADDRESS = re.compile(r"^(?:[a-z][a-z0-9+.-]+:|www\.)", re.IGNORECASE)  # (never a drive: 1 letter)

Shown = tuple[str, str]


@dataclass
class Desk:
    """The computer as KOLONİ keeps it: its helper, who uses it, and what was let through."""

    helper: Computer | None = None
    # The agents that use it, the one at it last: a sub-agent takes over from one above it, and
    # hands it back as its work ends.
    line: list[str] = field(default_factory=list)
    last: str = ""  # who used it last (the numbers of its last look are its own)
    freed: asyncio.Condition = field(default_factory=asyncio.Condition)
    # run id -> the programs let through for it (`_let`), by path.
    allowed: dict[str, set[str]] = field(default_factory=dict)
    # (agent id, window) -> what it has written on a terminal's line, not yet run.
    typed: dict[tuple[str, int], str] = field(default_factory=dict)
    # conversation id -> the processes computer_open started for it (id, when it started).
    opened: dict[str, set[tuple[int, int]]] = field(default_factory=dict)
    # conversation id -> the commands and CLIs started for it (`host.STARTED`).
    started: dict[str, list[asyncio.subprocess.Process]] = field(default_factory=dict)
    ending: set[asyncio.Task] = field(default_factory=set)


# --- the calls' arguments ---------------------------------------------------------------------


def _whole(args: dict, key: str, default: int | None = None) -> int:
    value = args.get(key, default)
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if not isinstance(value, int) or isinstance(value, bool):
        raise ToolError(f"{key} must be a whole number" if key in args else f"missing: {key}")
    return value


def _point(args: dict, x: str = "x", y: str = "y") -> list[float] | None:
    """A point's two numbers; None where neither is given."""
    given = [args.get(x), args.get(y)]
    if given == [None, None]:
        return None
    if not all(isinstance(n, int | float) and not isinstance(n, bool) for n in given):
        raise ToolError(f"give both {x} and {y}, as numbers")
    return [float(n) for n in given if n is not None]


def _words_given(args: dict, key: str) -> str:
    value = args.get(key)
    if not isinstance(value, str) or not value:
        raise ToolError(f"missing required argument: {key}")
    return value


def _look_step(args: dict) -> dict:
    part = args.get("part")
    if part is not None and not (
        isinstance(part, list)
        and len(part) == 4
        and all(isinstance(n, int | float) and not isinstance(n, bool) for n in part)
        and min(part[2:]) > 0
    ):
        raise ToolError("part must be [left, top, width, height] in the last picture's pixels")
    return {
        "window": None if args.get("window") is None else _whole(args, "window"),
        "part": part,
    }


def _press_step(args: dict) -> dict:
    at, to = _point(args), _point(args, "to_x", "to_y")
    element = None if args.get("element") is None else _whole(args, "element")
    if (at is None) == (element is None):
        raise ToolError("give an element's number, or a point as x and y")
    if args.get("button", "left") not in ("left", "right"):
        raise ToolError("button is left or right")
    return {
        "element": element,
        "x": at[0] if at else None,
        "y": at[1] if at else None,
        "button": args.get("button", "left"),
        "double": args.get("double") is True,
        "to": to,
    }


def _type_step(args: dict) -> dict:
    element = None if args.get("element") is None else _whole(args, "element")
    return {"element": element, "text": _words_given(args, "text")}


def _keys_step(args: dict) -> dict:
    keys = _words_given(args, "keys")
    base.combo(keys)
    return {"keys": keys, "times": min(max(_whole(args, "times", 1), 1), 50)}


def _scroll_step(args: dict) -> dict:
    at = _point(args) or [None, None]
    return {"dy": min(max(_whole(args, "dy"), -100), 100), "x": at[0], "y": at[1]}


def _window_step(args: dict) -> dict:
    action = args.get("action")
    if action not in ("front", "minimize", "maximize", "restore", "move", "close"):
        raise ToolError("action is front, minimize, maximize, restore, move or close")
    sides = ("left", "top", "width", "height")
    return {
        "action": action,
        "place": {side: _whole(args, side) for side in sides if args.get(side) is not None},
    }


STEPS: dict[str, Callable[[dict], dict]] = {
    "read": lambda _args: {},
    "press": _press_step,
    "type": _type_step,
    "keys": _keys_step,
    "scroll": _scroll_step,
    "window": _window_step,
}


def _step(op: str, args: dict) -> dict:
    """A tool's arguments as the helper takes them; ToolError for one that is missing or wrong."""
    if op == "look":
        return _look_step(args)
    return {"window": _whole(args, "window"), **STEPS[op](args)}


def _target(said: dict) -> base.Target:
    names = {one.name for one in fields(base.Target)}
    return base.Target(**{key: value for key, value in said.items() if key in names})


def _leaves(step: dict) -> bool:
    """Whether a key combination goes to the system and not to the window it is pressed in. On a Mac
    cmd is a program's own shortcut key (`MAC_LEAVES` are not), and cmd+q ends the whole program."""
    if "keys" not in step:
        return False
    mods, key = base.combo(step["keys"])
    if MAC:
        # (cmd+shift+3 … 6: a picture of the screen, the windows no agent sees with it)
        return "meta" in mods and (
            key in MAC_LEAVES or ("shift" in mods and key in ("3", "4", "5", "6"))
        )
    return "meta" in mods or (key == "tab" and "alt" in mods) or (key == "esc" and bool(mods))


def _pastes(op: str, step: dict) -> bool:
    """Whether a step puts the clipboard into a terminal."""
    if op == "press":
        return step["button"] == "right"
    if op != "keys":
        return False
    mods, key = base.combo(step["keys"])
    # (cmd+v is a Mac's; Windows' own is the system's, and never comes here)
    return (key == "v" and bool({"ctrl", "meta"} & set(mods))) or (
        key == "insert" and "shift" in mods
    )


class ComputerMixin:
    """The user's computer in `AgentRunner`: its tools, whose turn it is, what is let through."""

    _desk: Desk

    async def _computer(
        self: "AgentRunner", ctx: Ctx, ws: Workspace, call_id: str, name: str, args: dict
    ) -> str:
        """A computer tool. What it reaches is asked of the helper first; then code's limits
        (`base.never`, in the helper, just before it looks or acts), the judge (`_let`), and the
        step itself, held to what was looked at. What a window says comes back as data, framed."""
        op = name.removeprefix("computer_")
        try:
            if op == "windows":
                return await self._windows_open(ctx)
            if op == "open":
                return await self._program_opened(ctx, ws, call_id, args)
            step = _step(op, args)
            await self._at_computer(ctx)
            if step["window"] is None:
                seen, expect = base.Target(title=SCREEN, program=SCREEN, path=SCREEN), None
            else:
                aimed = {key: step.get(key) for key in ("element", "x", "y")}
                got = await self._asked_helper("target", window=step["window"], **aimed)
                seen, expect = _target(got), got["expect"]
            await self._let(ctx, ws, call_id, (op, step), seen)
            await self._shown_at_work(ctx, seen.program)
            if expect is not None:
                step["expect"] = expect
            said = await self._asked_helper(op, **step)
        except base.ComputerError as exc:
            raise ToolError(raw.hidden(str(exc))) from None
        if op == "look":
            return self._looked(ctx, call_id, seen, said)
        if op == "read":
            return self._from_window("\n".join(said["lines"]))
        return raw.hidden(f"{seen.program}: {said['said']}")

    @staticmethod
    def _from_window(text: str) -> str:
        return web.framed(hide_keys(raw.hidden(text)), IN_A_WINDOW)

    async def _asked_helper(self: "AgentRunner", op: str, **args) -> dict:
        desk = self._desk
        if desk.helper is None:
            desk.helper = Computer(self._computer_stopped, self.settings.port)
        return await desk.helper.call(op, **args)

    async def _windows_open(self: "AgentRunner", ctx: Ctx) -> str:
        """computer_windows: a list, in nobody's way - so it waits for no turn at the computer."""
        said = await self._asked_helper("windows")
        lines = [f"KOLONİ cannot do this here now: {one}" for one in said["missing"]]
        listed = []
        for one in said["windows"]:
            mine = ", opened in this chat" if self._opened_here(ctx, _target(one)) else ""
            what = f"not for agents: {one['never']}" if one["never"] else f'"{one["title"]}"'
            listed.append(f"{one['window']}  {one['program']}  {what}  {one['where']}{mine}")
        return "\n".join([*lines, self._from_window("\n".join(listed) or "no window is open")])

    # --- whose turn it is ---------------------------------------------------------------------

    async def _at_computer(self: "AgentRunner", ctx: Ctx) -> None:
        """The computer is this agent's till its work ends (`_computer_over`): one uses it at a time
        in all of KOLONİ. A sub-agent takes it from one above it, and hands it back so. Any other
        waits, its row saying for whom; ToolError after `WAIT_MOST`."""
        desk, above = self._desk, (ctx.agent_id, *self._line(ctx))

        def free() -> bool:
            return not desk.line or desk.line[-1] in above

        if not free():
            holder = desk.line[-1]
            self._held_up[ctx.agent_id] = self._held_up.get(ctx.agent_id, 0) + 1
            try:
                self._set_agent(
                    ctx.cid,
                    ctx.agent_id,
                    status="blocked",
                    waiting_for=self._waiting_for(holder, THE_COMPUTER),
                )
                self._step_aside(ctx)
                async with desk.freed:
                    await asyncio.wait_for(desk.freed.wait_for(free), WAIT_MOST)
            except TimeoutError:
                name, minutes = self._name_of(holder), int(WAIT_MOST // 60)
                raise ToolError(STILL_USED.format(name=name, minutes=minutes)) from None
            except asyncio.CancelledError:
                with contextlib.suppress(Exception):
                    self._set_agent(ctx.cid, ctx.agent_id, waiting_for=None)
                raise
            finally:
                self._waited(ctx)
            # (taken before the agent's place is: nobody comes between)
            desk.line.append(ctx.agent_id)
            await self._back_from_wait(ctx)
        elif not desk.line or desk.line[-1] != ctx.agent_id:
            desk.line.append(ctx.agent_id)
        if desk.last != ctx.agent_id:
            await self._asked_helper("forget")
            desk.last = ctx.agent_id

    async def _shown_at_work(self: "AgentRunner", ctx: Ctx, program: str) -> None:
        """The bar at the top of the screen says what is used, with its Stop; the light at the
        edges where it is on."""
        await self._asked_helper(
            "show",
            words=f"KOLONİ is using {program}",
            light=COMPUTER_LIGHT not in self._off(),
        )

    def _computer_over(self: "AgentRunner", agent_id: str) -> None:
        """An agent's work is over, however it ended: the computer is free, or again the agent's it
        took it from. With nobody at it the helper ends - its light and bar with it."""
        desk = self._desk
        if agent_id not in desk.line and (desk.line or desk.helper is None):
            return  # (a helper only asked for the windows ends too)
        desk.line = [one for one in desk.line if one != agent_id]
        desk.typed = {key: line for key, line in desk.typed.items() if key[0] != agent_id}
        helper = None
        if not desk.line:
            helper, desk.helper, desk.last = desk.helper, None, ""

        async def told() -> None:
            if helper is not None:
                await helper.close()
            async with desk.freed:
                desk.freed.notify_all()

        task = asyncio.ensure_future(told())
        desk.ending.add(task)
        task.add_done_callback(desk.ending.discard)

    def _computer_stopped(self: "AgentRunner") -> None:
        """The user's Stop on the bar, or Ctrl+Shift+F9: the agent at the computer stops, as by the
        Stop of its box; the Orchestrator, or one with no Stop of its own, with its answer."""
        ctx = self._ctxs.get(self._desk.line[-1]) if self._desk.line else None
        if ctx is None:
            return

        async def stop() -> None:
            if not ctx.depth or await self.stop_agent(ctx.agent_id):
                self.cancel(ctx.run_id)

        task = asyncio.ensure_future(stop())
        self._desk.ending.add(task)
        task.add_done_callback(self._desk.ending.discard)

    async def _computer_closed(self: "AgentRunner") -> None:
        """KOLONİ closes."""
        desk = self._desk
        if desk.helper is not None:
            await desk.helper.close()
        await asyncio.gather(*desk.ending, return_exceptions=True)

    def _starts_kept(self: "AgentRunner", cid: str) -> None:
        """From here on, what this answer's work starts is known for the chat's (`_opened_here`)."""
        kept = [one for one in self._desk.started.get(cid, ()) if one.returncode is None]
        self._desk.started[cid] = kept
        STARTED.set(kept)

    # --- what is let through ------------------------------------------------------------------

    def _opened_here(self: "AgentRunner", ctx: Ctx, one: base.Target) -> bool:
        """Whether an agent of this chat opened the program: it comes from a computer_open of
        this chat, or one of its commands or CLIs at work.
        shortcut: known by the line of processes above it: a program whose starter ended first, or
        that handed its window to a copy the user had open, counts as the user's; ask Windows' jobs
        where that is seen to matter."""
        desk = self._desk
        live = {ran.pid for ran in desk.started.get(ctx.cid, ()) if ran.returncode is None}
        opened = desk.opened.get(ctx.cid, set())
        return any(pid in live or (pid, started) in opened for pid, started in one.line)

    async def _let(
        self: "AgentRunner",
        ctx: Ctx,
        ws: Workspace,
        call_id: str,
        does: tuple[str, dict],
        one: base.Target,
    ) -> None:
        """Whether the step goes on; raises where it does not. A line written into a terminal is a
        command, whoever opened it (`_as_command`). Beyond that a program this chat opened is the
        agent's to use; any other is put to Full auto's judge once an answer, and so is each step
        there that may not be one to take back (`base.weighs`), told what it presses by name."""
        op, step = does
        elsewhere = _leaves(step)  # (the system's own keys: no program's of this chat)
        if one.shell and op in ("type", "keys", "press") and not elsewhere:
            await self._typed_into(ctx, ws, call_id, does, one)
        if self._opened_here(ctx, one) and not elsewhere:
            return
        weighed = None if one.shell and not elsewhere else base.weighs(op, step, one)
        allowed = self._desk.allowed.setdefault(ctx.run_id, set())
        if one.path in allowed and weighed is None:
            return
        facts: list[Shown] = []
        if one.path not in allowed:
            facts.append(
                ("program", WHOLE_SCREEN)
                if one.path == SCREEN
                else context_fact("program", PROGRAM, names=[one.program])
            )
        if weighed is not None:
            facts.append(context_fact("button", ACT, weighed, [one.program]))
        await self._screen_judged(ctx, call_id, does, one, facts)
        allowed.add(one.path)

    async def _screen_judged(
        self: "AgentRunner",
        ctx: Ctx,
        call_id: str,
        does: tuple[str, dict],
        one: base.Target,
        facts: list[Shown],
    ) -> None:
        """A step put to Full auto's judge, asked each time (`keep` None: what a button sends was
        written before it). What goes into a password field is shown by its length."""
        op, step = does
        shown: dict = {"tool": f"computer_{op}", "program": one.program}
        for key, text in (("title", one.title), ("on", f"{one.kind} {one.name}".strip())):
            if text:
                shown[key] = _shown_cut("program", key, text, facts)
        for key, value in step.items():
            if key == "text":
                if one.password:
                    shown["text_chars"] = len(value)
                else:
                    shown[key] = _shown_cut("program", key, value, facts)
            elif key not in ("window", "element", "x", "y") and value:
                shown[key] = value
        # (the window's words: a program's, never KOLONİ's)
        if injection.scan(f"{one.title}\n{one.name}", "command"):
            facts.append(("orders", TOOL_ORDERS))
        shown["by"] = _by(ctx)
        await self._judged(
            ctx, call_id, f"computer_{op}", shown, facts, args=step, where=one.program, keep=None
        )

    async def _typed_into(
        self: "AgentRunner",
        ctx: Ctx,
        ws: Workspace,
        call_id: str,
        does: tuple[str, dict],
        one: base.Target,
    ) -> None:
        """What goes into a terminal, or the system's Run box: the line as it stands with it is held
        to what run_command is (`_as_command`). A paste is refused: nobody sees what it runs. Enter
        on a line KOLONİ did not see written whole goes to the judge, told so."""
        op, step = does
        if _pastes(op, step):
            raise ToolError(NO_PASTE)
        if op == "press":
            return
        at = (ctx.agent_id, one.window)
        line = self._desk.typed.get(at, "")
        if op == "type":
            line += step["text"]
        else:
            mods, key = base.combo(step["keys"])
            if key == "enter":
                self._desk.typed.pop(at, None)
                if not line:
                    fact = context_fact("button", UNSEEN_LINE, names=[one.program])
                    await self._screen_judged(ctx, call_id, does, one, [fact])
                return
            written = " " if key == "space" else "+" if key == "plus" else key
            if len(written) != 1 or set(mods) - {"shift"}:
                # (an arrow, tab, ctrl+c: what the line holds now is not known)
                self._desk.typed.pop(at, None)
                return
            line += written * step["times"]
        await self._as_command(ctx, ws, call_id, f"computer_{op}", line)
        self._desk.typed[at] = "" if line.endswith(("\n", "\r")) else line

    async def _as_command(
        self: "AgentRunner", ctx: Ctx, ws: Workspace, call_id: str, name: str, line: str
    ) -> None:
        """A line a computer tool would run, by the way of a command: the role's leave to run
        one, code's limits, then Full auto's judge. Raises where it does not go."""
        if "run_command" not in ctx.tools:
            raise ToolError(NEEDS_COMMANDS.format(why="your role runs none"))
        line = line.strip()
        if not line:
            return
        if push_judge.pushes(line):
            raise ToolError(NO_PUSH)
        record = await self._limited(ctx, line, None, root=ws.root) or await self._risk_judged(
            ctx, line, None, ws.root, exempt=False, known=False
        )
        if record is None:
            return
        refused = record["verdict"] == "refuse"
        kept = {"why": record.get("why") or "", "model": record.get("model") or ""}
        self._judged_row(ctx, call_id, name, raw.hidden(line)[:200], {}, kept, refused)
        self._set_call(ctx.cid, call_id, why_asked=kept["why"] or None)
        if refused:
            raise _NobodyToAsk(refused_by_rule(record, line))

    async def _program_opened(
        self: "AgentRunner", ctx: Ctx, ws: Workspace, call_id: str, args: dict
    ) -> str:
        """computer_open: a program, or a file of the project in its own - a command by another
        door, so held to what one is (`_as_command`)."""
        program = _words_given(args, "program").strip()
        arguments = args.get("arguments") or ""
        if not isinstance(arguments, str) or "\n" in program + arguments:
            raise ToolError("program and arguments are one line of text each")
        if ADDRESS.match(program):
            raise ToolError(NO_ADDRESS)
        with contextlib.suppress(WorkspaceError, OSError, ValueError):
            if (found := ws.resolve(program)).exists():
                program = str(found)
        await self._as_command(
            ctx, ws, call_id, "computer_open", f'"{program}" {arguments}'.strip()
        )
        await self._at_computer(ctx)
        await self._shown_at_work(ctx, program.replace("\\", "/").rsplit("/", 1)[-1])
        said = await self._asked_helper(
            "open", program=program, arguments=arguments, folder=str(ws.root)
        )
        if said["process"]:
            pid, started = said["process"]
            self._desk.opened.setdefault(ctx.cid, set()).add((pid, started))
        return raw.hidden(said["said"])

    # --- the picture --------------------------------------------------------------------------

    def _looked(self: "AgentRunner", ctx: Ctx, call_id: str, one: base.Target, said: dict) -> str:
        """computer_look's result: the picture under the step for the user, and before the model as
        view_image's is (`_picture_said`)."""
        self._first_look(ctx)
        data = picture(said)
        about = f"{one.program}, {said['width']}×{said['height']}"
        return self._picture_said(ctx, call_id, "screen.png", about, data)

    def _picture_said(
        self: "AgentRunner", ctx: Ctx, call_id: str, name: str, about: str, data: bytes
    ) -> str:
        """A picture KOLONİ made, handed on: `IMAGE_HERE` in a CLI's own result, `IMAGE_SHOWN` at
        an API model's next step, or why it is not shown."""
        in_result = any(getattr(ctx.model, how, False) for how in ("session", "native"))
        with self._factory() as session:
            takes, _without, most = self._takes(session, ctx, in_result)
        copy = self._image_copy(ctx, call_id, name, data, "image/png")
        instead = "computer_read says what is in a window in words"
        if "image" not in takes:
            return f"{about}: {_who(ctx)} does not take images, so {instead}{copy}"
        if len(data) > most:
            return (
                f"{about}: over {attachments.size_text(most)}, too big to show you; {instead}{copy}"
            )
        if in_result:
            self._in_result[call_id] = ("image/png", data)
        return f"{about}: {IMAGE_HERE if in_result else IMAGE_SHOWN}{copy}"

    def _first_look(self: "AgentRunner", ctx: Ctx) -> None:
        """Once on this KOLONİ, in the chat it first happens in: where the pictures go."""
        with self._factory() as session:
            if session.get(Flag, TOLD_FLAG) is not None:
                return
            session.add(Flag(name=TOLD_FLAG, value="1"))
            note = Message(
                conversation_id=ctx.cid, run_id=ctx.run_id, role="koloni", content=FIRST_USE
            )
            session.add(note)
            session.commit()
            payload = message_out(note)
        self.bus.emit(ctx.cid, ctx.run_id, "message.completed", payload)
