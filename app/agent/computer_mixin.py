"""The user's computer in an agent's hands (`app.computer`): the computer_* tools, which programs it
may use and what a press may do unwatched, and that one agent uses it at a time - `ComputerMixin`.
"""

import asyncio
import contextlib
import logging
import math
import os
import re
import time
from collections.abc import AsyncGenerator, Callable, Collection, Sequence
from dataclasses import dataclass, field, fields
from itertools import groupby
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import unquote

from app.agent.cards import _who
from app.agent.ctx import Ctx, _NobodyToAsk
from app.agent.line_files import runs_script
from app.agent.outside_mixin import SHOWN_CHARS, STEP_NOT_LOOKED, TOOL_ORDERS, _by, _shown_cut
from app.agent.risk_judge_mixin import NO_REASON, UNLOOKED
from app.agent.words import IMAGE_HERE, IMAGE_SHOWN, STOP_FINISHED
from app.computer import base
from app.computer.client import Computer, picture
from app.db.models import Agent, Conversation, Flag, Message, project_of
from app.executors.host import STARTED
from app.judge import injection, push_judge
from app.judge.risk_judge import TYPED_HIDDEN
from app.llm import raw
from app.shapes.serialize import message_out
from app.shell import own_data
from app.shell.command_facts import context_fact
from app.shell.command_runner import refused_by_rule
from app.shell.commands import hide_keys
from app.teams.roles import COMPUTER_LIGHT, computer_way
from app.toolbox import web
from app.toolbox.computer_tools import THEN
from app.toolbox.tools import ToolError
from app.workspace import Workspace, WorkspaceError, attachments, is_secret, opened

if TYPE_CHECKING:
    from app.agent import AgentRunner

log = logging.getLogger("app.agent")

# How long a call waits for another agent to be done with the computer; how long the computer stays
# an agent's after its last step there; a second Stop so soon after the first is the same one.
WAIT_MOST, FREE_AFTER, SAME_STOP = 600.0, 60.0, 2.0
THE_COMPUTER = "the computer"  # (what a waiting agent's row says it waits for)
STILL_USED = (
    "not done: one agent at a time uses the computer, and {name} was still at it after "
    "{minutes} minutes. Go on with something else, and try again later"
)
# ...and where the holder works for the one that asks, at once. (31 Dec 2026, live: an Orchestrator
# stood still for its own Tester, and what the user wrote meanwhile was not even read.)
YOURS_AT_IT = (
    "not done: one agent at a time uses the computer, and {name}, who works for you, is at it. Do "
    "not wait for it: go on with what needs no window, and try again once {name} is back"
)
# What an agent that waits for the user to pause waits for: a wait as one for a file, held by "you".
YOU = {"agent_id": "", "agent_name": "you", "path": "the mouse and keyboard"}
UNSHOWN = (
    "The bar and the light at the edges of the screen could not be shown while an agent uses your "
    "computer ({why}). {stops} it."
)
STOPS = "Ctrl+Shift+F9 and this chat's Stop still stop"
STOPS_HERE = "This chat's Stop still stops"  # (on a Mac the keys may be gone with the bar)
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

# What Full auto's judge is told (`risk_judge.GUIDANCE`: "program", "work", "button").
PROGRAM = "it would use a program no agent of this chat opened, the user's own - its name: {names}"
PROGRAM_STARTED = (
    "it would use a program that is the user's own as far as KOLONİ can tell, and may be signed in "
    "as them; a command of this chat started it - its name: {names}"
)
WHOLE_SCREEN = "it would look at the whole screen, with everything the user has open on it"
WORK = "it would go on working in {names} for the rest of this answer, not asked at each step"
# What a step brings back of the window it was done in (`_led_to`), and how long it waits for that
# to stop changing: after a step, and of a program just opened. (s)
SETTLES, STARTS = 2.0, 3.0
NOW = "Window {window} now:\n{shown}"
SAME = "as the last reading of it says, whose numbers still hold"
GONE = "Window {window} is gone."
CAME = "Its program shows these windows now that were not there:\n{listed}"
LEFT = "Its program still shows these windows:\n{listed}"
NOT_NOW = "The step is done; what it led to in window {window} is not shown here: {why}"
MOST_STEPS = 100  # in one call
ROW_CHARS = 80  # of what a call's steps did, on its row
STEPS_DONE = "did all {n} steps"
STEPS_CUT = "{done} Step {at} was not done, nor what comes after it: {why}"
FIRST_DONE = "Of {n} steps the first {done} are done."
ELSEWHERE = "the window shows another program or site than at the first step"
ANOTHER = "the step before it led to another window"
EARLIER = "done_before_it_in_the_same_call"  # (as the judge is shown a call's earlier steps)
# The agent's choice (Tools page: "Its choice"), and what it cannot know of the user.
IDLE = "The user last touched the mouse or keyboard {ago} ago."
TOUCHED = "The user touched the mouse or keyboard: the front is theirs again, you go on behind"
STAYS_BEHIND = "You go on behind: the user set that agents work behind their windows"
SET_FRONT = "not done: the user set that agents work in front, where they can watch"
OWN_STEP = "read it in a step of its own (computer_read)"
NO_WINDOW = "No new window yet: it may still be starting, or it was open already (computer_windows)"
OPEN_ALREADY = "No new window came: it was open already, in this one:"
OPENED = "an agent of this chat opened that program"
CONSOLES = (
    "every console KOLONİ sees in that window was started by what an agent of this chat opened: "
    "{names}"
)
CONSOLES_OTHER = (
    "that window also holds a console KOLONİ did not see an agent of this chat open: closing it "
    "ends that one too"
)
CONSOLES_UNKNOWN = (
    "KOLONİ cannot tell whose program runs in {n} of the {all} consoles it sees in that window: "
    "closing it ends them all"
)
# A window that came up as an agent of this chat opened something, and what is in it since.
CAME_UP = "this window came up within {within} s of an agent of this chat opening {{names}}"
# (Measured, 30 Dec 2026: told only that no other console is in it, haiku refused the agent its own
# window three times of three; told so, not once in three.)
CAME_ALONE = (
    "; all KOLONİ sees in it is what that open started, so what could be lost is the agent's own"
)
CAME_MORE = (
    "; consoles in it now that did not come with it: {more} - closing it ends those too, and "
    "KOLONİ cannot tell whose they are"
)
CAME_SINCE = "; what else was opened in it since, KOLONİ does not know"
FILES = "it is the system's file manager: what is deleted or overwritten in it are the user's files"
TERMINAL = "it is a program made as a browser, with no web address: it may hold a terminal"
BEHIND = (
    "its window is behind the user's: what has the keyboard in it may be another thing than named"
)
EACH = "each step in it that may not be taken back is asked about: {said}"
ACT = "in the program {names} it would {said}"
# ...and what the row of the step says where it may.
WORKS = "KOLONİ's judge let the agent work in {where} for this answer: {why}"
UNSEEN_LINE = (
    "in the terminal of {names} it would press Enter on a line KOLONİ did not see whole: it may "
    "run any command"
)
PIECES = "what KOLONİ knows of that line, in order: {said}"
BEFORE = "what was on it already, not known"
CUT = "that step stopped part of the way"
LEFT_OUT = "{n} of the steps on that line that wrote nothing are left out, the oldest"
LAST = "what was written on that line is too long: you are shown its last {most} characters"
SYSTEM = "the system itself"
TO_SYSTEM = "it would {said}: they go to the system, not to a program"
ADDRESSED = "it would open an address in whatever program the user has for it: {names}"
MENU = "the {where} opens that name by this id, or this file: {{names}}"
MENU_FIRST = "the {where} has several entries of that name, and the first of these opens: {{names}}"
OPENS = "it opens {names}, which the agent then works in"
WORKS_IN = {
    "fine": "The agent may work in it unasked for this answer. ",
    "risky": "In it each step that may not be taken back is asked about. ",
}

NEEDS_COMMANDS = (
    "not done: it runs commands, and your role runs none. Say what is to be run in your answer "
    "instead"
)
NO_PASTE = (
    "not done: KOLONİ cannot see what a paste would run in a terminal, nor what is dropped or "
    "chosen in a menu there. Write the command itself"
)
NO_PUSH = (
    "not done: KOLONİ cannot look at what goes out there. Run the push as a command, not on the "
    "screen"
)
MAC_LEAVES = ("space", "tab", "q", "esc")
NOT_THERE = "not written: {why}"

Shown = tuple[str, str]


@dataclass
class Line:
    """What was done on a terminal's line since the last Enter that ran."""

    text: str = ""  # all that was written, for the limits code has
    did: list[str] = field(default_factory=list)  # each step, for the judge; none: it is empty


@dataclass
class Came:
    """A window that was not there before a computer_open (`_program_opened`)."""

    process: tuple[int, int]  # the one that shows it: a window's number may be given out again
    name: str  # what was opened
    within: int  # s it took to come, at most
    consoles: list[tuple[int, int, bool]]


@dataclass
class Desk:
    """The computer as KOLONİ keeps it: its helper, who uses it, and what was let through."""

    helper: Computer | None = None
    # The agents that use it, the one at it last: a sub-agent takes over from one above it, and
    # hands it back as its work ends.
    line: list[str] = field(default_factory=list)
    # Whose helper it is, the last at a step last: it ends with the last of them.
    users: list[str] = field(default_factory=list)
    steps: int = 0  # under way now
    idle: asyncio.TimerHandle | None = None  # (`FREE_AFTER`)
    stopped: float = -SAME_STOP  # when the user last pressed Stop
    paused: bool = False  # it waits for the user to pause
    front: bool = False  # its agent chose to work in front of the user's windows
    call: bool = False  # several steps of one call are under way (`_front_kept`)
    touched: bool = False  # the user took that front back, and its agent is not told yet
    # agent id -> whether the user was away, as it was told last.
    away: dict[str, bool] = field(default_factory=dict)
    last: str = ""  # who used it last (the numbers of its last look are its own)
    freed: asyncio.Condition = field(default_factory=asyncio.Condition)
    # run id -> the programs let through for it (`_let`), by path.
    allowed: dict[str, set[str]] = field(default_factory=dict)
    # run id -> the user's words those two rest on (`_words_heard`).
    words: dict[str, str] = field(default_factory=dict)
    # run id -> whether its agents work there unasked, as the judge said, by `base.place`.
    free: dict[str, dict[str, bool]] = field(default_factory=dict)
    # window -> how its agent saw it last, "read" or "look".
    way: dict[int, str] = field(default_factory=dict)
    # window -> its terminal's line, not yet run - whoever wrote it.
    typed: dict[int, Line] = field(default_factory=dict)
    # conversation id -> the processes computer_open started for it (id, when it started), each
    # with the name of what was opened.
    opened: dict[str, dict[tuple[int, int], str]] = field(default_factory=dict)
    # conversation id -> the windows that came up with those, by their number, till seen gone.
    # shortcut: one closed unseen stays, and its number may be given to another of its process; ask
    # the helper whether each still is there if one is seen mistaken.
    came: dict[str, dict[int, Came]] = field(default_factory=dict)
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
    text = _words_given(args, "text")
    if any(one < " " and one not in "\n\r\t" or one == "\x7f" for one in text):
        raise ToolError("text holds a control character: press keys with computer_keys")
    return {"element": element, "text": text}


def _keys_step(args: dict) -> dict:
    keys = _words_given(args, "keys")
    base.combo(keys)
    return {"keys": keys, "times": min(max(_whole(args, "times", 1), 1), 50)}


def _scroll_step(args: dict) -> dict:
    element = None if args.get("element") is None else _whole(args, "element")
    at = _point(args) or [None, None]
    if element is not None and at[0] is not None:
        raise ToolError("give an element's number, or a point as x and y: not both")
    dy = min(max(_whole(args, "dy"), -100), 100)
    return {"dy": dy, "element": element, "x": at[0], "y": at[1]}


def _window_step(args: dict) -> dict:
    action = args.get("action")
    if action not in ("front", "behind", "minimize", "maximize", "restore", "move", "close"):
        raise ToolError("action is front, behind, minimize, maximize, restore, move or close")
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


def _several(tools: Collection[str], args: dict) -> list[tuple[str, dict, str | None]]:
    """The steps of one call: what each is, its arguments as the helper takes them, and the name its
    element is found by. ToolError for a wrong one, or one not in `tools`, before any is done."""
    given = args["steps"]
    if not isinstance(given, list) or not 0 < len(given) <= MOST_STEPS:
        raise ToolError(f"steps is a list of 1 to {MOST_STEPS} steps")
    if any(args.get(key) is not None for key in ("element", "x", "y")):
        raise ToolError("give steps, or one element or point: not both")
    found = []
    for at, one in enumerate(given, 1):
        try:
            if not isinstance(one, dict):
                raise ToolError('each is an object, such as {"element": 4}')
            kinds = (("text", "type"), ("keys", "keys"), ("dy", "scroll"))
            op = next((op for key, op in kinds if one.get(key) is not None), "press")
            if f"computer_{op}" not in tools:
                raise ToolError(f"you have no computer_{op}")
            name = _words_given(one, "name") if one.get("name") is not None else None
            if name is not None and (op == "keys" or one.get("element") is not None):
                raise ToolError("a name is given in place of an element's number")
            step = STEPS[op]({**one, "element": 0} if name is not None else one)
            found.append((op, {"window": _whole(args, "window"), **step}, name))
        except (ToolError, base.ComputerError) as exc:
            raise ToolError(f"nothing was done. Step {at}: {exc}") from None
    return found


def _then(args: dict) -> str:
    """How the window is to come back with a step, "" where that was left out."""
    if (then := args.get("then")) not in (None, *THEN):
        raise ToolError("then is read, look or nothing")
    return then or ""


def _target(said: dict) -> base.Target:
    names = {one.name for one in fields(base.Target)}
    return base.Target(**{key: value for key, value in said.items() if key in names})


def _leaves(step: dict) -> bool:
    """Whether a key combination goes to the system and not to the window it is pressed in. On a Mac
    cmd is a program's own shortcut key (`MAC_LEAVES` are not), and cmd+q ends the whole program."""
    if "keys" not in step:
        return False
    mods, key = base.combo(step["keys"])
    if base.MAC:
        # (cmd+shift+3 … 6: a picture of the screen, the windows no agent sees with it)
        return "meta" in mods and (
            key in MAC_LEAVES or ("shift" in mods and key in ("3", "4", "5", "6"))
        )
    return "meta" in mods or (key == "tab" and "alt" in mods) or (key == "esc" and bool(mods))


def _listed(one: dict, more: str) -> str:
    """A window's line in a list."""
    what = f"not for agents: {one['never']}" if one["never"] else f'"{one["title"]}"'
    return f"{one['window']}  {one['program']}  {what}  {more}".rstrip()


def _orders(one: base.Target) -> bool:
    """Whether a window's words (a program's, never KOLONİ's) read like orders to a model."""
    return bool(injection.scan(f"{one.title}\n{one.name}", "command"))


def _place(op: str, step: dict, one: base.Target) -> str:
    """`base.place`, but where the window's words read like orders: each step there is asked about,
    whatever was said of the program."""
    return "" if _orders(one) else base.place(op, step, one)


def _pastes(op: str, step: dict, kind: str = "") -> bool:
    """Whether a step puts the clipboard into a terminal, or opens a menu of it that can."""
    if op == "press":
        # (a Mac's terminals write what is chosen in them where it is dropped; Windows' only choose)
        drags = base.MAC and bool(step.get("to"))
        return step["button"] == "right" or kind == "menu item" or drags
    if op != "keys":
        return False
    mods, key = base.combo(step["keys"])
    menu = key == "menu" or (key == "f10" and "shift" in mods)
    menu = menu or ("alt" in mods and key in ("", "space"))
    # (cmd+v is a Mac's; win+v opens what was copied before)
    pasted = key == "v" and bool({"ctrl", "meta"} & set(mods))
    return menu or pasted or (key == "insert" and "shift" in mods)


def _line_with(step: dict, line: Line, one: base.Target) -> Line:
    """A terminal's line with a step on it. An Enter in it is a line end in its text."""
    if "text" in step:
        text = step["text"].replace("\r\n", "\n").replace("\r", "\n")
        did = "wrote" if step["element"] is None else "wrote into an element of the window"
        did += f" {len(text)} characters" if one.password else f" {text!r}"
    elif "keys" in step:
        mods, key = base.combo(step["keys"])
        # (ctrl+m, j, o: Enter by other names)
        enter = key == "enter" or ("ctrl" in mods and key in ("j", "m", "o"))
        text = {"space": " ", "plus": "+"}.get(key, key)
        text = "\n" if enter else text if len(text) == 1 and not {*mods} - {"shift"} else ""
        text, did = text * step["times"], f"pressed the keys {step['keys']}, {step['times']} times"
        if text.strip("\n"):
            did = "wrote " + (f"{len(text)} characters" if one.password else repr(text))
            did += f" with the keys {step['keys']}"
    else:
        text, did = "", f"clicked the {one.kind or 'point'} {one.name!r}"
    return Line(line.text + text, [*line.did, did])


def _did(op: str, step: dict, one: base.Target) -> str:
    """A step done, as the judge of a later one in the same call is told it."""
    if op == "scroll":
        return f"scrolled {step['dy']}"
    if step.get("to"):
        return f"dragged from the {one.kind or 'point'} {one.name!r}"
    return _line_with(step, Line(), one).did[0]


def _in_short(op: str, step: dict, one: base.Target) -> tuple[str, str]:
    """A step done, for the row of its call: what was done, and with what."""
    if op == "type":
        return "wrote", "a password" if one.password else step["text"]
    if op == "keys":
        return "pressed", "a key" if one.password else step["keys"]
    if op == "scroll":
        return "scrolled", "down" if step["dy"] > 0 else "up"
    return "dragged" if step.get("to") else "pressed", one.name or f"a {one.kind or 'point'}"


def _briefly(steps: list[tuple[str, str]]) -> str:
    """The steps of a call on one line, ROW_CHARS at most: "pressed 7, +, 5, =; wrote tea" (the
    page shows it on the call's row: `toolSummary`)."""
    said = []
    for verb, each in groupby(steps, key=lambda one: one[0]):
        runs = [(what, len([*same])) for what, same in groupby(what for _verb, what in each)]
        said.append(f"{verb} " + ", ".join(f"{what} ×{n}" if n > 1 else what for what, n in runs))
    line = " ".join("; ".join(said).split())
    return line if len(line) <= ROW_CHARS else f"{line[:ROW_CHARS]}…"


def _once_run(line: Line) -> Line:
    """What stands on a terminal's line after a step: what was written after its last Enter; all of
    it where the shell waits for the line's rest, or a click may have left it for another pane or
    tab, where what was written still stands."""
    ran, enter, rest = line.text.rpartition("\n")
    did = [one.partition(" ")[0] for one in line.did]
    left = "wrote" in did and "clicked" in did[did.index("wrote") :]
    if not enter or left or ran.endswith(("\\", "`", "^")):
        return line
    return Line(rest, [f"wrote {rest!r}"] if rest else [])


def _told(line: Line, facts: list[Shown]) -> str:
    """What was done on a line as its judge is shown it, in SHOWN_CHARS: a step done again and again
    once; then what wrote nothing left out, the oldest first; then the last of what was written.
    What is not shown is said, in `facts`."""
    every = [(one, len([*same])) for one, same in groupby(line.did)]
    every = [f"{one}, {times} times over" if times > 1 else one for one, times in every]
    kept = [*every]
    for one in every:
        if len("; ".join(kept)) > SHOWN_CHARS and not one.startswith("wrote"):
            kept.remove(one)
    if len(kept) < len(every):
        facts.append(("program", LEFT_OUT.format(n=len(every) - len(kept))))
    said = hide_keys(raw.hidden("; ".join(kept)))
    if len(said) > SHOWN_CHARS:
        facts.append(("program", LAST.format(most=SHOWN_CHARS)))
        said = f"cut… {said[-SHOWN_CHARS:]}"
    return said


def _never_opened(text: str, runtime: Path) -> str:
    """Why a path written whole into a window (a file dialog's field), or one of several there, each
    in quotes, is none a file tool of KOLONİ's opens: its own data and code, a secret place. "" for
    any other text.
    shortcut: a name with no folder, a path written in pieces and one chosen with the mouse are not
    seen; docs/reference/known-limits.md says so."""
    text = text.strip()
    quoted = re.fullmatch(r'(?:"[^"]*"\s*)*"[^"]*"?', text)
    paths = re.findall(r'"([^"]*)"?', text) if quoted else [text.strip('"')]
    return next((why for one in paths if (why := _path_refused(one, runtime))), "")


def _path_refused(path: str, runtime: Path) -> str:
    """The same of one path."""
    if path[:5].casefold() == "file:":  # ("file:///C:/x", "file:///home/x")
        path = re.sub(r"^/+(?=[A-Za-z]:)", "", unquote(path[5:]))
    path = os.path.expandvars(path)
    path = os.path.expanduser(path) if path[:2] in ("~/", "~\\") else path
    if len(path) > 1000 or "\n" in path or not os.path.isabs(path):
        return ""
    try:
        real = str(opened(path, judged=True))
    except WorkspaceError as exc:
        return str(exc)
    if own_data.held(real, runtime) or is_secret(path) or is_secret(real):
        return f"{path!r} is never opened: it is a secret, or KOLONİ's own data"
    return ""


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
            if op == "press" and args.get("steps") is not None:
                return await self._steps_done(ctx, ws, call_id, args)
            step, then, led = _step(op, args), _then(args), ""
            async with self._at_computer(ctx):
                if (action := step.get("action")) in ("front", "behind"):
                    self._chosen(action == "front")
                seen, said = await self._step_done(ctx, ws, call_id, op, step)
                if op in ("look", "read"):
                    self._desk.way[seen.window] = op
                else:
                    how = then or self._way(step)
                    led = self._idle_said(ctx, said)
                    if action == "front" and not self._in_front():
                        led += f"\n{STAYS_BEHIND}"
                    led += await self._led_to(ctx, ws, call_id, seen.window, how)
        except base.ComputerError as exc:
            why = raw.hidden(str(exc))
            named = f"\n{self._from_window(exc.seen)}" if exc.seen else ""
            raise ToolError(why + named) from None
        if op == "look":
            return self._looked(ctx, call_id, seen, said)
        if op == "read":
            self._first_look(ctx)
            return self._from_window("\n".join(said["lines"]))
        return raw.hidden(f"{seen.program}: {said['said']}") + led

    async def _steps_done(
        self: "AgentRunner", ctx: Ctx, ws: Workspace, call_id: str, args: dict
    ) -> str:
        """Several steps in one call. Each goes the whole way of a step alone (`_step_done`), its
        judge told those done before it. The first that fails, is refused, or finds the window
        elsewhere ends the call; it says which were done, and shows what they led to."""
        steps, then, desk = _several(self._now(ctx), args), _then(args), self._desk
        window, stopped = _whole(args, "window"), desk.stopped
        did: list[str] = []
        short: list[tuple[str, str]] = []
        said: dict = {}
        first: base.Target | None = None
        async with self._at_computer(ctx), self._front_kept():
            for op, step, name in steps:
                try:
                    if desk.stopped != stopped:  # (pressed between two steps)
                        raise base.Stopped("stopped")
                    if did:
                        came = await self._asked_helper("came", window=window)
                        if came["gone"] or came["windows"]:
                            raise ToolError(ANOTHER)
                    if name is not None:
                        got = await self._asked_helper(
                            "find", window=window, element=None, name=name
                        )
                        step["element"] = got["element"]
                    seen, said = await self._step_done(ctx, ws, call_id, op, step, (first, did))
                except (base.ComputerError, ToolError) as exc:
                    if first is None:
                        raise
                    why = raw.hidden(str(exc))
                    if isinstance(exc, base.ComputerError) and exc.seen:
                        why += f"\n{self._from_window(exc.seen)}"
                    done = FIRST_DONE.format(n=len(steps), done=len(did))
                    cut = STEPS_CUT.format(done=done, at=len(did) + 1, why=why)
                    # (a failed call shows no picture: its window comes as its reading)
                    how = "nothing" if desk.stopped != stopped else "read"
                    led = await self._led_to(ctx, ws, call_id, window, how, pictures=False)
                    failed = type(exc) if isinstance(exc, ToolError) else ToolError
                    raise failed(cut + led) from None
                first = first or seen
                did.append(_did(op, step, seen))
                short.append(_in_short(op, step, seen))
            how = then or self._way(steps[-1][1])
            led = self._idle_said(ctx, said)
            led += await self._led_to(ctx, ws, call_id, window, how)
        done = f"{first.program if first else ''}: {STEPS_DONE.format(n=len(steps))}"
        return f"{raw.hidden(done)}\n{self._from_window(_briefly(short))}{led}"

    @contextlib.asynccontextmanager
    async def _front_kept(self: "AgentRunner") -> AsyncGenerator[None]:
        """The steps of one call: a window that needs the real mouse or keyboard stays in front from
        one to the next (a rename box, an open menu), and is given back as the call ends."""
        self._desk.call = True
        try:
            yield
        finally:
            self._desk.call = False
            if not self._in_front():
                with contextlib.suppress(base.ComputerError):
                    await self._asked_helper("way", way="behind")

    async def _step_done(
        self: "AgentRunner",
        ctx: Ctx,
        ws: Workspace,
        call_id: str,
        op: str,
        step: dict,
        after: tuple[base.Target | None, list[str]] | None = None,
    ) -> tuple[base.Target, dict]:
        """A step let through and done: what it reached, and what the helper gave back. `after`, of
        a call of several: what its first step reached, and what was done in it so far."""
        if step["window"] is None:
            seen = base.Target(title=SCREEN, program=SCREEN, path=SCREEN, browser=False)
            expect = None
        else:
            got = await self._step_reaches(op, step, after is not None and bool(after[1]))
            seen, expect = _target(got), got["expect"]
        told = step
        if after is not None and after[0] is not None:
            if (seen.path, base.site(seen)) != (after[0].path, base.site(after[0])):
                raise ToolError(ELSEWHERE)
            told = {**step, EARLIER: after[1]}
        line = await self._let(ctx, ws, call_id, (op, told), seen)
        if op == "type" and seen.password:  # (what was typed is then never shown: `sent`)
            self._row_says(ctx, call_id, f"KOLONİ saw: {TYPED_HIDDEN[0]}")
        if expect is not None:
            step["expect"] = self._held_to(ctx, op, step, seen, expect)
        if after is not None and after[1]:
            step["later"] = True
        try:
            if "settle" not in step and (after is None or not after[1]):
                await self._shown_at_work(ctx, seen.program)
            said = await self._asked_helper(op, **step)
        except BaseException:  # (how much of it reached the line is not known, nor whether it ran)
            if line is not None:
                line = Line(line.text.replace("\n", " "), [*line.did, CUT])
                self._desk.typed[seen.window] = line
            raise
        if line is not None:
            self._desk.typed[seen.window] = _once_run(line)
        return seen, said

    async def _step_reaches(self: "AgentRunner", op: str, step: dict, later: bool) -> dict:
        """What a step reaches now. Of a call's `later` step, an element made anew by the one before
        it is found again: the only one of its kind and name."""
        window, element = step["window"], step.get("element")
        aimed = {"window": window, "element": element, "x": step.get("x"), "y": step.get("y")}
        aimed["clicks"] = base.clicks(op, step)
        try:
            return await self._asked_helper("target", **aimed)
        except base.ComputerError as gone:
            if not later or element is None:
                raise
            try:
                await self._asked_helper("find", window=window, element=element, name=None)
            except base.ComputerError:
                raise gone from None
        return await self._asked_helper("target", **aimed)

    def _way(self: "AgentRunner", step: dict) -> str:
        """How the window comes back with a step that does not say: as it was reached, by a number
        or by a point; else as its agent saw it last."""
        if _leaves(step) or step.get("action") == "minimize":
            return "nothing"
        if step.get("element") is not None:
            return "read"
        return "look" if step.get("x") is not None else self._desk.way.get(step["window"], "read")

    async def _led_to(
        self: "AgentRunner",
        ctx: Ctx,
        ws: Workspace,
        call_id: str,
        window: int,
        how: str,
        pictures: bool = True,
    ) -> str:
        """What a step led to, to go behind its own words: the window once it stopped changing, by
        its reading or its picture (`how`), and the windows of its program that came. Looked at by
        the way of a step of its own, but a step done never comes back as failed: what cannot be
        shown is said, and nobody is asked for it. Not `pictures`: by readings alone. Nothing for
        an agent with neither computer_look nor computer_read."""
        if how == "nothing" or not {"computer_look", "computer_read"} & self._now(ctx):
            return ""
        looks = (SETTLES, pictures)
        parts, shot = await self._window_now(ctx, ws, call_id, window, how, *looks)
        try:
            came = await self._asked_helper("came", window=window)
        except base.ComputerError:
            return self._joined(ctx, call_id, parts, shot)
        if came["gone"]:
            for kept in self._desk.came.values():
                kept.pop(window, None)
            parts, shot = [GONE.format(window=window)], None
        if came["windows"]:
            listed = self._from_window("\n".join(_listed(one, "") for one in came["windows"]))
            parts.append((LEFT if came["gone"] else CAME).format(listed=listed))
            first = next((one["window"] for one in came["windows"] if not one["never"]), None)
            if first is not None and not came["gone"]:  # (what is left was not asked for)
                more, its = await self._window_now(ctx, ws, call_id, first, how, *looks)
                parts, shot = [*parts, *more], its or shot  # (a step's result holds one picture)
        return self._joined(ctx, call_id, parts, shot)

    async def _window_now(
        self: "AgentRunner",
        ctx: Ctx,
        ws: Workspace,
        call_id: str,
        window: int,
        how: str,
        settle: float,
        pictures: bool = True,
        starts: bool = False,
    ) -> tuple[list[str], tuple[base.Target, dict] | None]:
        """A window once it stopped changing: its reading, and its picture where that is asked for
        or the reading shows next to nothing - to an agent whose model takes one. Each only with the
        tool that gives it, the other in its place where one is off."""
        now_ = self._now(ctx)
        reads, pictures = "computer_read" in now_, pictures and "computer_look" in now_
        with self._factory() as session:
            sees = pictures and "image" in self._takes(session, ctx, self._in_results(ctx))[0]
        parts, shot, few = [], None, False
        step = {"window": window, "settle": settle, "starts": starts}
        try:
            if reads and (how == "read" or not sees):
                _seen, said = await self._step_done(ctx, ws, call_id, "read", {**step})
                self._first_look(ctx)
                shown = SAME if said["same"] else self._from_window("\n".join(said["lines"]))
                parts.append(NOW.format(window=window, shown=shown))
                few = len(said["lines"]) <= base.FEW
            if sees and (how == "look" or few or not reads):
                shot = await self._step_done(ctx, ws, call_id, "look", {**step, "part": None})
        except (base.ComputerError, ToolError) as exc:
            parts.append(NOT_NOW.format(window=window, why=raw.hidden(str(exc))))
        if parts or shot:
            self._desk.way[window] = "look" if shot else "read"
        return parts, shot

    def _joined(
        self: "AgentRunner",
        ctx: Ctx,
        call_id: str,
        parts: list[str],
        shot: tuple[base.Target, dict] | None,
    ) -> str:
        """The parts of a step's answer after its own words, the picture's last (`_picture`)."""
        if shot is not None:
            shown = self._looked(ctx, call_id, *shot)
            parts = [*parts, NOW.format(window=shot[0].window, shown=shown)]
        return "".join(f"\n{one}" for one in parts)

    @staticmethod
    def _from_window(text: str) -> str:
        return web.framed(hide_keys(raw.hidden(text)), IN_A_WINDOW)

    async def _asked_helper(self: "AgentRunner", op: str, **args) -> dict:
        desk = self._desk
        if desk.helper is None:
            desk.helper = Computer(self._computer_heard, self.settings.port)
        try:
            return await desk.helper.call(op, **args)
        finally:
            if desk.paused:  # (it ended without a word that the wait is over)
                self._pause_awaited(False)

    def _computer_heard(self: "AgentRunner", said: dict) -> None:
        """What the helper says while it works (`base.Backend.show`)."""
        if said["event"] == "stop":
            self._computer_stopped()
        elif said["event"] in ("waiting", "resumed"):
            self._pause_awaited(said["event"] == "waiting")
        elif said["event"] == "note":
            log.warning("the computer's helper: %s", said["why"])
        elif said["event"] == "touched":
            self._desk.front, self._desk.touched = False, True
        elif said["event"] == "unshown" and (ctx := self._ctxs.get(self._desk.last)):
            stops = STOPS if said.get("keys", True) else STOPS_HERE
            why = raw.hidden(str(said["why"]))[:200]
            self._koloni_says(ctx, UNSHOWN.format(why=why, stops=stops))

    def _pause_awaited(self: "AgentRunner", on: bool) -> None:
        """The agent at the computer waits for the user's hands to rest, or goes on: its row says
        so. One that waits for something else, or ended, is left as it is."""
        self._desk.paused = on
        if (ctx := self._ctxs.get(self._desk.last)) is None:
            return
        with self._factory() as session:
            agent = session.get(Agent, ctx.agent_id)
            now = (agent.status, agent.waiting_for) if agent else None
        if now is not None and (now[0] == "running" if on else now == ("blocked", YOU)):
            status, waits = ("blocked", YOU) if on else ("running", None)
            self._set_agent(ctx.cid, ctx.agent_id, status=status, waiting_for=waits)

    async def _windows_open(self: "AgentRunner", ctx: Ctx) -> str:
        """computer_windows: a list, in nobody's way - so it waits for no turn at the computer."""
        if ctx.agent_id not in self._desk.users:
            self._desk.users.insert(0, ctx.agent_id)
        said = await self._asked_helper("windows")
        lines = [f"KOLONİ cannot do this here now: {one}" for one in said["missing"]]
        lines += self._idle_said(ctx, said, always=True).splitlines()[1:]
        listed, there = [], {one["window"] for one in said["windows"]}
        for cid, kept in self._desk.came.items():
            self._desk.came[cid] = {at: one for at, one in kept.items() if at in there}
        for one in said["windows"]:
            of = _target(one)
            by = (self._built_here, self._started_here, self._opened_here)
            mine = ", opened in this chat" if any(one(ctx, of) for one in by) else ""
            listed.append(_listed(one, one["where"] + mine))
        return "\n".join([*lines, self._from_window("\n".join(listed) or "no window is open")])

    # --- whose turn it is ---------------------------------------------------------------------

    @contextlib.asynccontextmanager
    async def _at_computer(self: "AgentRunner", ctx: Ctx) -> AsyncGenerator[None]:
        """A step at the computer. It is this agent's till its work ends (`_computer_over`) or no
        step came for `FREE_AFTER`: one uses it at a time in all of KOLONİ. A sub-agent takes it
        from one above it, and hands it back so; one above it is told so at once (`YOURS_AT_IT`).
        Any other waits, its row saying for whom; ToolError after `WAIT_MOST`."""
        desk, above = self._desk, (ctx.agent_id, *self._line(ctx))

        def free() -> bool:
            return not desk.line or desk.line[-1] in above

        if not free():
            holder = desk.line[-1]
            if (at_it := self._ctxs.get(holder)) and ctx.agent_id in self._line(at_it):
                raise ToolError(YOURS_AT_IT.format(name=self._name_of(holder)))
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
            waited = True
        else:
            waited = False
        # (taken before the agent's place is: nobody comes between)
        if not desk.line or desk.line[-1] != ctx.agent_id:
            desk.line.append(ctx.agent_id)
        desk.users = [*(one for one in desk.users if one != ctx.agent_id), ctx.agent_id]
        desk.steps += 1
        if desk.idle is not None:
            desk.idle.cancel()
        try:
            if waited:
                await self._back_from_wait(ctx)
            if desk.last != ctx.agent_id:
                await self._asked_helper("forget")
                desk.last = ctx.agent_id
                desk.way.clear()
                desk.front, desk.touched = False, False
            yield
        finally:
            desk.steps -= 1
            if not desk.steps:
                loop = asyncio.get_running_loop()
                desk.idle = loop.call_later(FREE_AFTER, self._computer_idle)

    async def _shown_at_work(self: "AgentRunner", ctx: Ctx, program: str) -> None:
        """The bar at the top of the screen says what is used, and whether behind the user or in
        front, with its Stop; the light at the edges where it is on."""
        behind = "call" if self._desk.call else "behind"
        await self._asked_helper(
            "show",
            words=f"KOLONİ is using {program}",
            light=COMPUTER_LIGHT not in self._off(),
            way="front" if self._in_front() else behind,
        )

    def _in_front(self: "AgentRunner") -> bool:
        """Whether its agent works in front of the user's windows: as the Tools page says, else as
        it chose."""
        return (self._ways() or ("front" if self._desk.front else "behind")) == "front"

    def _ways(self: "AgentRunner") -> str:
        """The Tools page's word on it: "behind", "front", or "" - the agent's choice."""
        with self._factory() as session:
            return computer_way(session)

    def _chosen(self: "AgentRunner", front: bool) -> None:
        """Its agent's choice, kept till it ends or the user touches mouse or keyboard. Where the
        user set one that holds: ToolError in front; behind, a window is still shown, that once."""
        says = self._ways()
        if says == "front" and not front:
            raise ToolError(SET_FRONT)
        self._desk.front = front and not says

    def _idle_said(self: "AgentRunner", ctx: Ctx, said: dict, always: bool = False) -> str:
        """What the agent cannot know, for its choice: that the user took the front back, and how
        long ago they touched mouse or keyboard - where that is asked for (`always`), else as they
        come or go. "" for nothing new."""
        desk, told = self._desk, []
        if desk.touched:
            desk.touched = False
            told.append(TOUCHED)
        idle = said.get("idle")
        if idle is not None and not self._ways():
            away = idle >= base.AWAY
            if always or desk.away.get(ctx.agent_id, away) != away:
                ago = f"{idle / 60:.0f} min" if away else f"{idle:.0f} s"
                told.append(IDLE.format(ago=ago))
            desk.away[ctx.agent_id] = away
        return "".join(f"\n{one}" for one in told)

    def _computer_idle(self: "AgentRunner") -> None:
        """No step came for `FREE_AFTER`: the computer is free, the light and the bar go. The helper
        stays, with the numbers and pictures of the last look, for the agent that goes on."""
        self._desk.line = []
        self._computer_free(None)

    def _computer_over(self: "AgentRunner", agent_id: str, lives_on: bool = False) -> None:
        """An agent's work is over, however it ended: the computer is free, or again the agent's it
        took it from. The helper ends with the last agent that used it - its light and bar with it.
        `lives_on`: its answer alone is over, and it takes its turn again as any other."""
        desk = self._desk
        if agent_id not in desk.users:
            return
        desk.line = [one for one in desk.line if one != agent_id]
        if desk.last == agent_id:  # (its next answer may find the user at the computer)
            desk.front = desk.touched = False
        if not lives_on:
            desk.users.remove(agent_id)
        helper = None
        if not desk.users:
            helper, desk.helper, desk.last = desk.helper, None, ""
        self._computer_free(helper)

    def _computer_free(self: "AgentRunner", over: Computer | None) -> None:
        """Whoever waits for the computer hears it may be free; `over`, the helper nobody uses any
        more, ends first, and one that stays shows nothing while nobody is at it."""
        desk = self._desk

        async def told() -> None:
            if over is not None:
                await over.close()
            elif desk.helper is not None and not desk.line:
                with contextlib.suppress(base.ComputerError):
                    await desk.helper.call("show", words="", light=False, way="")
            async with desk.freed:
                desk.freed.notify_all()

        task = asyncio.ensure_future(told())
        desk.ending.add(task)
        task.add_done_callback(desk.ending.discard)

    def _computer_stopped(self: "AgentRunner") -> None:
        """The user's Stop on the bar, or Ctrl+Shift+F9: the agent at the computer stops, as by the
        Stop of its box; the Orchestrator, or one with no Stop of its own, with its answer. Pressed
        twice, it is one Stop: it does not reach the agent the computer goes back to."""
        desk = self._desk
        # (with nobody at a step now: the last that was, its work still under way)
        ctx = self._ctxs.get((desk.line or desk.users or [""])[-1])
        again = time.monotonic() - desk.stopped < SAME_STOP
        if ctx is None or again:
            return
        desk.stopped = time.monotonic()

        async def stop() -> None:
            why = await self.stop_agent(ctx.agent_id) if ctx.depth else STOP_FINISHED
            if why and why != STOP_FINISHED.format(name=ctx.name):
                self.cancel(ctx.run_id)

        task = asyncio.ensure_future(stop())
        desk.ending.add(task)
        task.add_done_callback(desk.ending.discard)

    async def _computer_closed(self: "AgentRunner") -> None:
        """KOLONİ closes."""
        desk = self._desk
        if desk.idle is not None:
            desk.idle.cancel()
        if desk.helper is not None:
            await desk.helper.close()
        await asyncio.gather(*desk.ending, return_exceptions=True)

    def _starts_kept(self: "AgentRunner", cid: str) -> None:
        """From here on, what this answer's work starts is known for the chat's (`_built_here`)."""
        kept = [one for one in self._desk.started.get(cid, ()) if one.returncode is None]
        self._desk.started[cid] = kept
        STARTED.set(kept)

    # --- what is let through ------------------------------------------------------------------

    def _built_here(self: "AgentRunner", ctx: Ctx, one: base.Target) -> bool:
        """Whether the program is one the chat works on: its file is in the project or in the
        agent's copy, or a command or CLI of its started it and it is none the user has installed
        (`Target.installed`: a closed browser or mail program opens in their accounts). A terminal
        stays the chat's: what is written there is a command, whoever opened it."""
        if self._started_here(ctx, one) and (one.shell or not one.installed):
            return True
        copy = self._copy_of(ctx)
        places = [ctx.root, str(copy.root) if copy is not None else None]
        return any(Path(one.path).is_relative_to(os.path.realpath(at)) for at in places if at)

    def _started_here(self: "AgentRunner", ctx: Ctx, one: base.Target) -> bool:
        """Whether a command or CLI of this chat, still at work, started the program.
        shortcut: known by the line of processes above it: one whose starter ended first, or that
        handed its window to a copy the user had open, counts as the user's; ask Windows' jobs
        where that is seen to matter."""
        live = {ran.pid for ran in self._desk.started.get(ctx.cid, ()) if ran.returncode is None}
        return any(pid in live for pid, _started in one.line)

    def _whose(self: "AgentRunner", ctx: Ctx, one: base.Target) -> Shown:
        """What the judge is told of a program of the user's."""
        words = PROGRAM_STARTED if self._started_here(ctx, one) else PROGRAM
        return context_fact("program", words, names=[one.program])

    def _opened_here(self: "AgentRunner", ctx: Ctx, one: base.Target) -> bool:
        """Whether a computer_open of this chat started the program."""
        mine = self._desk.opened.get(ctx.cid, {})
        return any((pid, started) in mine for pid, started in one.line)

    def _window_told(self: "AgentRunner", ctx: Ctx, one: base.Target) -> tuple[list[Shown], bool]:
        """What the judge is told of a window that would be closed: whose consoles KOLONİ sees in a
        terminal's, or that it came up with an open of this chat; and whether its program is still
        said to be the user's: it is, but where all consoles in it came with it - any other may be
        one of the user's that came up at that moment, or was hidden. Facts, no leave: whether each
        tab is seen is not measured."""
        mine = self._desk.opened.get(ctx.cid, {})
        names = [mine.get((pid, started)) for pid, started, _its in one.consoles]
        if names and None not in names:
            known = [*dict.fromkeys(filter(None, names))]
            return [context_fact("button", CONSOLES, names=known)], False
        others = [it for it, name in zip(one.consoles, names, strict=True) if name is None]
        came = self._desk.came.get(ctx.cid, {}).get(one.window)
        if came and one.line and came.process == tuple(one.line[0]):
            more = sum(it not in came.consoles for it in others)
            since = CAME_ALONE if one.consoles else CAME_SINCE
            since = CAME_MORE.format(more=more) if more > 0 else since
            told = context_fact(
                "button", CAME_UP.format(within=came.within) + since, names=[came.name]
            )
            return [told], more > 0 or not one.consoles
        if any(its for _pid, _started, its in others):
            return [("button", CONSOLES_OTHER)], True
        unknown = CONSOLES_UNKNOWN.format(n=len(others), all=len(names))
        return [("button", unknown)] if others else [], True

    async def _let(
        self: "AgentRunner",
        ctx: Ctx,
        ws: Workspace,
        call_id: str,
        does: tuple[str, dict],
        one: base.Target,
    ) -> Line | None:
        """Whether the step goes on; raises where it does not. Gives a terminal's line with it
        (`_typed_into`). A line written into a terminal is a command, whoever opened it; keys of
        the system's own go to the judge, as no program's. Beyond that the program the chat works on
        is the agent's to use (`_built_here`). In any other the first step that may not be one to
        take back (`base.weighs`), or its first use where this chat did not open it, asks Full
        auto's judge about the program (`_program_free`). Where that is no yes, or never holds
        (`base.place`), each such step is asked about, told what it presses by name."""
        op, step = does
        line = await self._typed_into(ctx, ws, call_id, does, one) if one.shell else None
        if _leaves(step):
            fact = context_fact("button", TO_SYSTEM, f"press the keys {step['keys']}")
            system = base.Target(program=SYSTEM, path=SYSTEM, browser=False)
            await self._screen_judged(ctx, call_id, does, system, [fact])
            return line
        if op == "type" and (
            why := await asyncio.to_thread(_never_opened, step["text"], self.settings.runtime_root)
        ):
            raise ToolError(NOT_THERE.format(why=why))
        if self._built_here(ctx, one):
            return line
        ours = self._opened_here(ctx, one)
        # (closed by who opened it, as `stop_command` is: a program asks first what it would lose)
        closing = op == "window" and step.get("action") == "close"
        closes = ours and closing
        weighed = None if closes else base.weighs(op, step, one)
        self._words_heard(ctx)
        allowed = self._desk.allowed.setdefault(ctx.run_id, set())
        known = one.path in allowed or ours
        if known and weighed is None and not _orders(one):
            return line
        if "settle" in step and not self._not_judged(ctx):  # (what a step led to asks nobody)
            raise ToolError(OWN_STEP)
        facts: list[Shown] = []
        place = _place(op, step, one)
        if place and await self._program_free(ctx, call_id, does, one, place, facts):
            allowed.add(one.path)
            return line
        told, users = self._window_told(ctx, one) if closing else ([], True)
        # (a window that is the agents': "the user's own" beside it misled the judge)
        if not known and users:
            facts.append(("program", WHOLE_SCREEN) if one.path == SCREEN else self._whose(ctx, one))
        if weighed is not None:
            facts.append(context_fact("button", ACT, weighed, [one.program]))
        facts += told
        if op == "keys" and not one.front:
            facts.append(("button", BEHIND))
        await self._screen_judged(ctx, call_id, does, one, facts)
        if not closing:  # (a yes to one window's close is none to work in the program's others)
            allowed.add(one.path)
        return line

    def _words_heard(self: "AgentRunner", ctx: Ctx) -> None:
        """What was let through for this answer ends as the user's words change: "don't send it",
        sent into the running turn, is not passed over (as `_words_still` does for a command)."""
        with self._factory() as session:
            project = project_of(session, session.get_one(Conversation, ctx.cid))
            digest = self._words_read(session, ctx, project)[1]
        if self._desk.words.setdefault(ctx.run_id, digest) != digest:
            self._desk.words[ctx.run_id] = digest
            self._desk.allowed.pop(ctx.run_id, None)
            self._desk.free.pop(ctx.run_id, None)

    def _held_to(
        self: "AgentRunner", ctx: Ctx, op: str, step: dict, one: base.Target, expect: dict
    ) -> dict:
        """What must still be so when the step is done. `free`: let through for where it is done,
        not for what it does - a browser's then for its site, but where no judge is asked."""
        if self._built_here(ctx, one) or self._not_judged(ctx):
            return {**expect, "free": True, "site": ""}
        said, place = self._desk.free.get(ctx.run_id, {}), _place(op, step, one)
        return {**expect, "free": said.get(place, False)}

    async def _program_free(
        self: "AgentRunner",
        ctx: Ctx,
        call_id: str,
        does: tuple[str, dict],
        one: base.Target,
        place: str,
        each: list[Shown],
    ) -> bool:
        """Whether the agent goes on unasked in a program, in a browser on a site: Full auto's
        judge asked once an answer, whether the user's words call for it too where this chat did not
        open it. Its risky refuses nothing: what it says of the program is one more fact (`each`)
        for the step's own question. Where it could not look, this step runs, as any."""
        free = self._desk.free.setdefault(ctx.run_id, {})
        if place in free:
            return free[place]
        if self._not_judged(ctx) or self._turn_refusals(ctx)[2]:  # (`_judged` says it on the row)
            return False
        where = f"{one.program} {base.site(one)}".strip()
        facts = [context_fact("work", WORK, names=[where])]
        opened_here = self._opened_here(ctx, one)
        facts.append(("work", OPENED) if opened_here else self._whose(ctx, one))
        if one.program.casefold() in base.FILES:
            facts.append(("work", FILES))
        shown = self._screen_shown(ctx, does, one, facts)
        try:
            record, why = await self._file_asked(ctx, shown, facts, "plain", (does[1], None))
        except (asyncio.CancelledError, ToolError):
            raise
        except Exception:  # (KOLONİ's own failing: it runs, as a step's does)
            log.warning("run %s: Full auto's judge failed on a program", ctx.run_id, exc_info=True)
            record, why = None, STEP_NOT_LOOKED
        if record is not None:
            why = record["why"] or NO_REASON
            free[place] = record["verdict"] == "fine"
            if not free[place]:
                each.append(context_fact("each", EACH, why))
                return False
        said = UNLOOKED.format(why=why) if record is None else WORKS.format(where=where, why=why)
        kept = {"why": said, "model": record["model"] if record else ""}
        self._judged_row(ctx, call_id, shown["tool"], one.program, shown, kept)
        self._said_on_row(ctx, call_id, facts, said)
        return True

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
        shown = self._screen_shown(ctx, does, one, facts)
        name = shown["tool"]
        await self._judged(
            ctx, call_id, name, shown, facts, args=does[1], where=one.program, keep=None
        )

    @staticmethod
    def _screen_shown(
        ctx: Ctx, does: tuple[str, dict], one: base.Target, facts: list[Shown]
    ) -> dict:
        """A step as its judge is shown it; what is cut of it, and orders in it, go to `facts`."""
        op, step = does
        shown: dict = {"tool": f"computer_{op}", "program": one.program}
        on = f"{one.kind} {one.name}".strip()
        for key, text in (("title", one.title), ("site", base.site(one)), ("on", on)):
            if text:
                shown[key] = _shown_cut("program", key, text, facts)
        for key, value in step.items():
            if key == "text":
                if one.password:
                    shown["text_chars"] = len(value)
                else:
                    shown[key] = _shown_cut("program", key, value, facts)
            elif key == EARLIER:
                shown[key] = _told(Line(did=value), facts)
            elif key not in ("window", "element", "x", "y") and value:
                # ("action" in what is shown is a file read's: `_judged`)
                shown["does" if key == "action" else key] = value
        if one.browser and not base.site(one).startswith(("http", base.EMPTY)):
            facts.append(("terminal", TERMINAL))
        if _orders(one):
            facts.append(("orders", TOOL_ORDERS))
        shown["by"] = _by(ctx)
        return shown

    async def _typed_into(
        self: "AgentRunner",
        ctx: Ctx,
        ws: Workspace,
        call_id: str,
        does: tuple[str, dict],
        one: base.Target,
    ) -> Line | None:
        """What goes into a terminal, or the system's Run box, is held to what run_command is. A
        paste is refused: nobody sees what it runs. Text with its Enter in one step, on a line that
        is empty (an agent's Enter ran the last, or computer_open just opened the window), is judged
        as that command. Any other Enter goes to the judge as one on a line KOLONİ did not see
        whole, told all that was done there since the last. One on a line that is empty is
        asked of nobody: it runs no command, but may answer one that still runs, which was judged
        itself. Gives the line with the step; None for a step that does nothing to it."""
        op, step = does
        if _pastes(op, step, one.kind):
            raise ToolError(NO_PASTE if "run_command" in self._now(ctx) else NEEDS_COMMANDS)
        new = Line(did=[] if self._opened_here(ctx, one) else [BEFORE])
        was = self._desk.typed.get(one.window, new)
        # (a click on the terminal's own text may go to another pane of it)
        own = op == "press" and base.is_line(op, step, one) and not was.did
        if own or op not in ("type", "keys", "press"):
            return None
        line = _line_with(step, was, one)
        added = line.text[len(was.text) :]
        whole = op == "type" and not was.did and step["element"] is None and "\t" not in added
        whole = whole and "\n" in added and bool(added.strip())
        if added:
            await self._as_command(ctx, ws, call_id, f"computer_{op}", line.text, judge=whole)
        if "\n" in added and not whole and (was.did or added.strip("\n")):
            facts = [context_fact("button", UNSEEN_LINE, names=[one.program])]
            facts.append(context_fact("button", PIECES, _told(line, facts)))
            await self._screen_judged(ctx, call_id, does, one, facts)
        return line

    async def _as_command(
        self: "AgentRunner",
        ctx: Ctx,
        ws: Workspace,
        call_id: str,
        name: str,
        line: str,
        facts: Sequence[Shown] = (),
        judge: bool = True,
        known: bool = False,
    ) -> dict:
        """A line a computer tool would run, by the way of a command: the role's leave to run
        one, code's limits, then Full auto's judge (`judge`; `facts`: what it is told besides;
        `known`: it runs in the project's folder - a terminal's own is no fact).
        Gives its record, {} for none. Raises where it does not go."""
        if "run_command" not in set(ctx.tools) - self._off():
            raise ToolError(NEEDS_COMMANDS)
        line = line.strip()
        if not line:
            return {}
        if push_judge.pushes(line):
            raise ToolError(NO_PUSH)
        record = await self._limited(ctx, line, None, root=ws.root)
        if record is None and judge:
            record = await self._risk_judged(
                ctx, line, "." if known else None, ws.root, facts, exempt=False, known=known
            )
        if record is None:
            return {}
        refused = record["verdict"] == "refuse"
        works = "" if refused else WORKS_IN.get(record.get("work", ""), "")
        kept = {"why": works + (record.get("why") or ""), "model": record.get("model") or ""}
        self._judged_row(ctx, call_id, name, raw.hidden(line)[:200], {}, kept, refused)
        if kept["why"]:
            self._row_says(ctx, call_id, kept["why"])
        if refused:
            raise _NobodyToAsk(refused_by_rule(record, line))
        return record

    async def _program_opened(
        self: "AgentRunner", ctx: Ctx, ws: Workspace, call_id: str, args: dict
    ) -> str:
        """computer_open: a program, or a file of the project in its own - a command by another
        door, so held to what one is (`_as_command`). The judge that lets it through says in the
        same answer whether the agent works in it unasked (`_settled`)."""
        program = _words_given(args, "program").strip()
        arguments = args.get("arguments") or ""
        if not isinstance(arguments, str) or "\n" in program + arguments:
            raise ToolError("program and arguments are one line of text each")
        address = base.ADDRESS.match(program)
        with contextlib.suppress(WorkspaceError, OSError, ValueError):
            if (found := ws.resolve(program)).exists():
                program = str(found)
        then, line = _then(args), f'"{program}" {arguments}'.strip()
        name = program.replace("\\", "/").rsplit("/", 1)[-1]
        facts = []
        if address:
            facts.append(context_fact("program", ADDRESSED, names=[program]))
        elif not self._not_judged(ctx):
            facts.append(context_fact("opens", OPENS, names=[name]))
            if not arguments and (ids := await self._ids_of(program)):
                where = "Applications folder" if base.MAC else "Start menu"
                more = (MENU_FIRST if len(ids) > 1 else MENU).format(where=where)
                facts.append(context_fact("opens", more, names=ids))
            self._words_heard(ctx)
        # (a picture, a document: opened, not run - nothing of it is shown; a page of the web is no
        # file of the project's, whatever it ends with)
        web = address and address[0].lower() in ("http:", "https:", "www.")
        runs = not web and runs_script(program)
        let = await self._as_command(ctx, ws, call_id, "computer_open", line, facts, known=runs)
        async with self._at_computer(ctx):
            held_to = ""
            if args.get("front") is not None and not self._ways():
                self._desk.front = args["front"] is True
            elif args.get("front") is True and not self._in_front():
                held_to = f"\n{STAYS_BEHIND}"
            await self._shown_at_work(ctx, name)
            asked = time.monotonic()
            said = await self._asked_helper(
                "open", program=program, arguments=arguments, folder=str(ws.root)
            )
            within = math.ceil(time.monotonic() - asked)
            self._opened_kept(ctx, said, name, within)
            for one in said["windows"]:
                self._settled(ctx, _target(one), let.get("work"))
            told = held_to + self._idle_said(ctx, said, always=True)
            first = next((one for one in said["windows"] if not one["never"]), None)
            led = ""
            if first is not None and then != "nothing":
                parts, shot = await self._window_now(
                    *(ctx, ws, call_id, first["window"], then or "read", STARTS),
                    starts=not first["before"],
                )
                led = self._joined(ctx, call_id, parts, shot)
        done, _, names = said["said"].partition("\n")  # (the rest: `base.Backend.open`)
        also = f"\n{self._from_window(names)}" if names else ""
        if not said["windows"]:
            return raw.hidden(f"{done}. {NO_WINDOW}") + also + told
        new = "\n".join(_listed(one, "") for one in said["windows"])
        heads = OPEN_ALREADY if said["windows"][0]["before"] else "New windows since:"
        return raw.hidden(f"{done}. {heads}\n") + self._from_window(new) + also + told + led

    def _opened_kept(self: "AgentRunner", ctx: Ctx, said: dict, name: str, within: int) -> None:
        """What a computer_open started, and the windows that came up with it (`Desk`)."""
        if said["process"]:
            pid, started = said["process"]
            self._desk.opened.setdefault(ctx.cid, {})[pid, started] = name
        new_ones = [one for one in map(_target, said["windows"]) if not one.before]
        for one in new_ones:
            if one.line:
                pid, started = one.line[0]
                # (Of two that came up, one may be a terminal the user opened: no console of theirs
                # is said to have come with it. shortcut: one of theirs that came up alone, while
                # what was opened showed nothing, is; until a console's own program is read.)
                consoles = one.consoles if len(new_ones) == 1 else []
                new = Came((pid, started), name, within, consoles)
                self._desk.came.setdefault(ctx.cid, {})[one.window] = new

    async def _ids_of(self: "AgentRunner", program: str) -> list[str]:
        """What the system opens by that name, for the judge, who sees the name alone."""
        try:
            return (await self._asked_helper("named", program=program))["ids"]
        except base.ComputerError:  # (it opens nothing then, or says why itself)
            return []

    def _settled(self: "AgentRunner", ctx: Ctx, one: base.Target, work: str | None) -> None:
        """What the judge said of the work in a program as it let it be opened (`work`), kept as its
        word on that program: its first step asks nobody. Only for a window the system says is the
        opened program's; not a browser's (asked by its site), nor the file manager's, a terminal's
        or one whose title reads like orders."""
        place = _place("look", {}, one)
        plain = place and not one.browser and one.program.casefold() not in base.FILES
        if work and plain and one.opened and not one.before:
            self._desk.allowed.setdefault(ctx.run_id, set()).add(one.path)
            self._desk.free.setdefault(ctx.run_id, {})[place] = work == "fine"

    # --- the picture --------------------------------------------------------------------------

    def _looked(self: "AgentRunner", ctx: Ctx, call_id: str, one: base.Target, said: dict) -> str:
        """computer_look's result: the picture under the step for the user, and before the model as
        view_image's is (`_picture_said`)."""
        self._first_look(ctx)
        data = picture(said)
        about = f"{one.program}, {said['width']}×{said['height']}"
        about += f" ({said['note']})" if said["note"] else ""
        return self._picture_said(ctx, call_id, "screen.png", about, data)

    def _picture_said(
        self: "AgentRunner", ctx: Ctx, call_id: str, name: str, about: str, data: bytes
    ) -> str:
        """A picture KOLONİ made, handed on: `IMAGE_HERE` in a CLI's own result, `IMAGE_SHOWN` at
        an API model's next step, or why it is not shown."""
        in_result = self._in_results(ctx)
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

    @staticmethod
    def _in_results(ctx: Ctx) -> bool:
        """Whether a picture is handed to the agent in its call's own result (a CLI's)."""
        return any(getattr(ctx.model, how, False) for how in ("session", "native"))

    def _first_look(self: "AgentRunner", ctx: Ctx) -> None:
        """Once on this KOLONİ, in the chat it first happens in: where what is in a window goes."""
        with self._factory() as session:
            if session.get(Flag, TOLD_FLAG) is not None:
                return
            session.add(Flag(name=TOLD_FLAG, value="1"))
            session.commit()
        self._koloni_says(ctx, FIRST_USE)

    def _koloni_says(self: "AgentRunner", ctx: Ctx, words: str) -> None:
        """A line of KOLONİ's own in the agent's chat."""
        with self._factory() as session:
            note = Message(conversation_id=ctx.cid, run_id=ctx.run_id, role="koloni", content=words)
            session.add(note)
            session.commit()
            payload = message_out(note)
        self.bus.emit(ctx.cid, ctx.run_id, "message.completed", payload)
