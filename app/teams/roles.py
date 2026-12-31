"""Roles: what an agent is for and which tools it may use."""

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass

from sqlalchemy import literal_column, select
from sqlalchemy.orm import Session

from app.computer import base as computer
from app.db.models import Category, Flag, Role

# view_image reads a file too, so whoever reads files is given it.
READ = ("list_dir", "read_file", "search", "view_image")
WRITE = ("write_file", "edit_file")
# What alters files or runs commands.
CHANGES = (*WRITE, "run_command")
# What reaches outside this machine: a search and a request, which can be asked about, and
# a notification, which goes only where the user said (`app.toolbox.web`).
# A page read is a GET too, through a CLI where one can read (`web.read_page`).
WEB = ("web_search", "http_request", "read_page")
# A headless browser of the agent's own: this machine's previews, and sites the user allows; it
# runs unasked on a preview (a site is asked for), so a role is given it or not (the Tools tab).
BROWSER = (
    "browser_open",
    "browser_screenshot",
    "browser_click",
    "browser_type",
    "browser_key",
    "browser_scroll",
    "browser_read",
    "browser_console",
)
# The user's own computer: a desktop program looked at, read and pressed (`ComputerMixin`).
# In the roles that look at a page; offered only where KOLONİ can (`computer.supported`).
COMPUTER = (
    "computer_windows",
    "computer_look",
    "computer_read",
    "computer_press",
    "computer_type",
    "computer_keys",
    "computer_scroll",
    "computer_window",
    "computer_open",
)
# A draw.io diagram drawn as a picture beside it - a file written, unasked. It is
# given by role, to those who write files.
DIAGRAM = ("diagram_image",)
# shortcut: `show` is offered to every agent at its own work whatever its role, so
# a role's `show` only says what the role is for (the Tools page's switch takes it from all); make
# it a real grant when a role must be kept from showing files.
# add_skill adds a skill on Full auto's judge's word (0.2.1). add_task and change_task do not
# since 0.2.0: a task is added or changed at once, on the record, for the user to remove or reopen.
# The Lead holds every tool by default; its tiles say only what it is offered itself - a sub-agent
# is bounded by its own role's (`effective_tools`, `AgentRunner._caps`).
ALL_TOOLS = (
    *READ,
    *WRITE,
    "show",
    *DIAGRAM,
    "run_command",
    *WEB,
    *BROWSER,
    *COMPUTER,
    "notify",
    "spawn_agent",
    "add_skill",
    "ask_user",
    "message_agent",
    "discuss",
    "read_backlog",
    "add_task",
    "change_task",
    "assess_task",
    "post_note",
    "read_notes",
    "remember",
    "recall",
)
# What a role can do, by the tools that let it: the sides of its cell on the Agents page
# (frontend/src/agents/sides.ts, kept alike by tests/test_role_sides.py), its "use a screen" in two.
SIDES = (
    ("read files", READ),
    ("change files", WRITE),
    ("run commands", ("run_command",)),
    ("use the web", WEB),
    ("open pages", BROWSER),
    ("use the computer", COMPUTER),
    ("open agents", ("spawn_agent",)),
)
# KOLONİ's own tools the user may switch off on the Tools page, every one it shows: no agent is
# then given it, whatever its role lists - as if every role's tile were unticked (`_lead_tools`,
# `_caps`), and one switched off in the middle of an answer is offered and run no more (`_offered`,
# `_refuse_call`).
# A CLI working natively loses its own of the same kind as an unticked tile takes them (`withheld`)
# and its web tools too ("search" / "fetch"): Claude Code's WebSearch /
# WebFetch, Codex's search. Copilot is given neither of its own: it has KOLONİ's over its bridge
# (`native_mixin`). agy's are refused by KOLONİ's hook, by their names (`agy_tools.AGY_WITHHELD`).
# shortcut: a CLI is given its tools once as it starts (KOLONİ's, switched off later, is refused
# when called; its own stays until its next run).
# Not assess_task: it has no tile and no row there.
SWITCHABLE = (
    *(tool for tool in ALL_TOOLS if tool not in (*COMPUTER, "assess_task")),
    "read_attachment",
    "recall_output",
    "learn_source",
)
# All of the computer tools, by one switch, and the light at the screen's edges while they are
# used - shown on the Tools page where KOLONİ can use the computer (`switches`).
COMPUTER_ON, COMPUTER_LIGHT = "computer", "computer_light"
# The tools that go off with another's switch too: a page read is a web request, a program is
# opened as a command is.
GOES_WITH = {
    "read_page": ("http_request",),
    **{tool: (COMPUTER_ON,) for tool in COMPUTER},
    "computer_open": (COMPUTER_ON, "run_command"),
}
# A Flag's name, before the tool's: there while the tool is off, so a missing row is on.
OFF = "tool_off:"


def switches() -> tuple[str, ...]:
    """What the Tools page switches on this computer."""
    here = (COMPUTER_ON, *COMPUTER, COMPUTER_LIGHT) if computer.supported() else ()
    return (*SWITCHABLE, *here)


COMPUTER_WAY = "computer_way"  # a Flag: "behind" or "front"; none is the agent's own choice


def computer_way(session: Session) -> str:
    """How agents use the computer, as the Tools page says: "behind" the user's windows, "front",
    or "" - each time as the agent judges."""
    kept = session.get(Flag, COMPUTER_WAY)
    return kept.value if kept is not None else ""


def tools_off(session: Session) -> frozenset[str]:
    """The tools switched off on the Tools page.
    Only tools that can still be switched count: one that left `SWITCHABLE` is never kept off by a
    row left behind."""
    off = frozenset(
        name.removeprefix(OFF)
        for name in session.scalars(
            select(Flag.name).where(Flag.name.startswith(OFF, autoescape=True))
        )
    ) & frozenset(switches())
    off |= {tool for tool, others in GOES_WITH.items() if off & {*others}}
    return off if computer.supported() else off | {*COMPUTER}


# Told to an agent whose role has a tool that is switched off: its role's own words may name it, and
# a file is written with a command where no tool writes. (With only the computer's off, luna said
# the browser's were, and tried none: 30 Dec 2026.)
OFF_TOLD = (
    "\n\nThe user switched these KOLONİ tools off on the Tools page, for every agent in every "
    "project: {tools}. No other tool of yours is off: use them for the work, but never get round a "
    "switch with a command. If the task needed one that is off, say in your answer which, and that "
    "the Tools page switches it on. Write nothing of it into Memory: it may be on again tomorrow."
)
OFF_ASKING = " What you would have asked, decide yourself and say what you decided."


def off_told(session: Session, role_name: str, off: frozenset[str]) -> str:
    """`OFF_TOLD` for an agent of that role, of its tiles in `off`; "" for none. (`off`: those of
    `tools_off` it would have, `TalkMixin._off_told`.)"""
    role = find_role(session, role_name)
    here = off & {*switches()} & {*(role.tools if role else ())}  # (not one this computer has not)
    if not here:
        return ""
    said = OFF_TOLD.format(tools=", ".join(tool for tool in ALL_TOOLS if tool in here))
    return said + (OFF_ASKING if "ask_user" in here else "")


# The project's backlog: read it, add to it and change it - at once, on the record (0.2.0).
BACKLOG = ("read_backlog", "add_task", "change_task", "assess_task")
# The shared notebook: a note changes nothing, so every role may write and read them.
NOTEBOOK = ("post_note", "read_notes")
# The project's memory: a note in its journal changes nothing in the project either.
MEMORY = ("remember", "recall")
LEAD = "Lead"
# What a built-in role bears after its name where a role of the user's own had that name first
# (migration 0174) - `builtin_name` reads it back: "(built-in 2)" where that was taken too.
_BUILT_IN = re.compile(r" \(built-in(?: \d+)?\)$")
# A checking role's next look, after what it found was mended (the Orchestrator goes round).
AGAIN = (
    "Asked to look again, try first what you found, then what the mending may have broken, and "
    "say plainly when nothing is left to mend."
)
# ...and its "verified" stands on a run of its own (migration 0131 for installs).
RAN = (
    'Say "verified" or "works" only of what you ran yourself in this turn, and list each '
    'test or command under "ran:" in your report; say "not run" of anything else. ' + AGAIN
)


@dataclass(frozen=True)
class RoleSpec:
    """What a built-in role is: its description, its instructions, its tools and its kind."""

    description: str
    instructions: str
    tools: tuple[str, ...]
    # The group the Agents page draws it in (`Role.kind`). No tier: the Lead picks one for
    # each job.
    kind: str


# The role that is always there: it is never off (the Orchestrator).
ALWAYS = frozenset({LEAD})


# The built-in categories: today's kinds of work, a role in the one of its
# kind (`place_in_stages`).
STAGES = (("plan", "Plan"), ("build", "Build"), ("check", "Check"), ("write", "Write & keep up"))
# Where a role made with no category lands: the built-in "build", while it is there.
LANDING_KIND = "build"


def landing_kind(session: Session, kind: str) -> str:
    """The category a role is put in: `kind`, if there is such a category, else the first there is.
    A built-in role's own kind is given, "build" for a role made with none."""
    if session.get(Category, kind) is not None:
        return kind
    return session.scalar(select(Category.key).order_by(Category.position)) or kind


# What the two that make things come with: the Coder and the Worker.
MAKER_TILES = (
    *READ,
    *WRITE,
    "show",
    *DIAGRAM,
    "run_command",
    *WEB,
    *BROWSER,
    *COMPUTER,
    "spawn_agent",
    "ask_user",
    "message_agent",
    *NOTEBOOK,
    *MEMORY,
)

BUILTIN_ROLES: dict[str, RoleSpec] = {
    LEAD: RoleSpec(
        "Talks with the user and carries the work, alone or by handing parts to sub-agents.",
        # (Which part gets an agent: `BRIEF_PROMPT`.)
        "For more than a small change, work as someone good at that job would: first find what "
        "good looks like (what is there already, a good example of its kind, who will use it and "
        "how), and look up a craft you do not know. Before you show the result, use it as they "
        "will and hold it against the example. Where taste decides, show an early version with "
        "your pick. Put the same into each task you write.",
        ALL_TOOLS,
        "plan",
    ),
    "Coder": RoleSpec(
        "Writes and changes code: features, faults, refactoring, tests, data and models, "
        "databases, CI and dependencies.",
        "Make the smallest change that does all that was asked, with what is there, and run the "
        "relevant checks before you report. First see that a fault you are told of is there; if "
        "not, say so instead. Make a place found at fault again simpler, not longer. Name the "
        "decisions you took. To tidy or speed up code, run its tests, or the measurement, "
        "before and after, and report both. Say which step deletes or converts data, and how to "
        "undo it.",
        MAKER_TILES,
        "build",
    ),
    "Worker": RoleSpec(
        "Does any other piece of work from start to end, where no agent here fits better: "
        "documents, letters, translations, slide decks, designs, checking a list, working "
        "something out.",
        "Do the work you are handed from start to end, and see that it does what it is for before "
        "you report. Change only what you were asked for, and name the decisions you took. In a "
        "translation or another text, names, placeholders and the project's own terms stay the "
        "same. A page, design or slide deck is one self-contained file: the preview has no "
        "network.",
        MAKER_TILES,
        "build",
    ),
    # Measured (31 Dec 2026): a Tester sat out a sign-in lock with `sleep 480`, 8 of its 13
    # minutes, and 900 s in another trial.
    "Tester": RoleSpec(
        "Runs the tests, or uses the app as a user would, and reports what passes and what fails.",
        "Run the checks you are asked to run and report the results exactly. Asked to use the "
        "app, be the person it is made for, without reading its code. First number your cases, as"
        " many as the work needs, a handful for a small page or script: what was asked, done from"
        " start to end the way they will use it, and the other side where there is one (a guest "
        "books, the owner looks for it); then the few ways it would most likely break for them. "
        "Send all the clicks, typing and reads of a case in one reply, with one picture at the "
        "end, wide and narrow, and look at the whole of it with your own eyes, not only whether a"
        " thing is there. What comes only after a while (a lock that ends, the next day) try with "
        "that time made short in a copy, or say it was not tried; never sit it out. What does not "
        "work or comes out wrong, or looks done and does nothing, is blocking; what would really "
        "trip them up is a finding too, no wish and no matter of taste, each with the steps that "
        "show it. "
        f"Do not change files. {RAN} "
        "Asked about accessibility, hold the site to WCAG 2.2 AA, find the line in the code "
        "afterwards and name the criterion each finding fails. Asked about a model, put its "
        "numbers beside the previous model's and look for test data leaking into training.",
        (
            *READ,
            "run_command",
            *BROWSER,
            *COMPUTER,
            "ask_user",
            "message_agent",
            *NOTEBOOK,
            *MEMORY,
        ),
        "check",
    ),
    "Reviewer": RoleSpec(
        "Reviews changes and reports problems.",
        # ("here to run": `REVIEW_TESTS_WHERE` says which work is not.)
        "Look for what is wrong. Where reading does not settle it and you can run the work under "
        "review here, try it with a small script of your own in the temp folder. Say of each "
        "problem, all in its finding's line, the file and line, the case that shows it, what the "
        "user would meet and the smallest mend. A problem too: a test that would pass without "
        "the change, a sentence that is no longer true. Do not change the project's files. "
        f"{RAN}",
        (*READ, "run_command", "ask_user", "message_agent", *NOTEBOOK, *MEMORY),
        "check",
    ),
    "Researcher": RoleSpec(
        "Finds things out in the project and on the web, and works out a plan or a design with "
        "its options.",
        "Answer the question from what the files and web pages actually say, and name the files "
        "and the web addresses you relied on. Where there is a choice, lay out the options with "
        "what each costs and risks, and say which you would take.",
        (*READ, *WEB, *BROWSER, *COMPUTER, "ask_user", "message_agent", *NOTEBOOK, *MEMORY),
        "plan",
    ),
    # Measured with Opus (31 Dec 2026): hardening and floods came as blocking, none let anybody in,
    # and mending them all took a small job from 5 to 29 minutes.
    "Security reviewer": RoleSpec(
        "Reviews code for security problems.",
        "Read the code as an attacker would: what comes in from outside, what is trusted, where "
        "secrets go. Where reading does not settle it and you can run the work under review here, "
        "try it in the temp folder, with made-up secrets. Say of each hole, all in its finding's "
        "line, the file and line, how it would be used step by step, what is lost and the smallest "
        "mend; leave out what cannot really happen, floods of requests that only slow it down, and "
        "hardening whose lack opens nothing. Blocking: what lets someone in, lets them read, "
        "change or run what is not theirs (a password kept readable or hashed fast, a session one "
        "can guess, an address nobody checks), or lets a single request bring it down. A limit "
        "that stops honest use is a finding too. "
        f"Do not change the project's files. {RAN}",
        (*READ, "run_command", "ask_user", "message_agent", *NOTEBOOK, *MEMORY),
        "check",
    ),
}


MAX_NAME = 60


NOT_A_ROLE = frozenset({"you", "user", "the user", "koloni", "koloni̇"})


def plain_name(name: str, what: str) -> str:
    """A name with tidy spacing, for a role, a provider or an agent; `what` names it in the error.
    Agents are told these names as they are and address each other by them: one that holds anything
    that does not print (a control character, one that turns the direction of the text, one with no
    width) is refused with a ValueError, not tidied."""
    name = " ".join(name.split())
    if not name.isprintable():
        raise ValueError(f"{what} cannot contain control or invisible characters")
    return name


def shown_name(name: str) -> str:
    """A name from before the check of `plain_name`, as agents are shown it: what does not print is
    left out. The record itself is not changed."""
    return " ".join("".join(ch if ch.isprintable() else " " for ch in name).split())


# What people and agents read for the chat's top agent.
ORCHESTRATOR = "Orchestrator"


def title_of(role_name: str) -> str:
    """A role's name in sentences and on screen.
    The Lead role is the Orchestrator, any other its name as `shown_name` gives it. Its name on
    record and in the API stays "Lead"; an agent, told it by its title alone, may name it by either
    (`named_role`, `on_record_as`).
    shortcut: a role of the user's own named "Orchestrator" reads as the Lead does, and is the
    one meant by it; refuse that name in `check_name` if a user is seen to make one."""
    return ORCHESTRATOR if role_name == LEAD else shown_name(role_name)


def on_record_as(name: str) -> str:
    """The name on record of an agent named by an agent: the top agent's title is "Lead" there."""
    return LEAD if name.casefold() == ORCHESTRATOR.casefold() else name


def check_name(name: object, keep: str = "") -> str:
    """A role name with tidy spacing; raises ValueError saying what is wrong with it. A name
    ending as a built-in's does beside another role's ("(built-in)", "(built-in 2)") is KOLONİ's
    own - refused, but for `keep`: the name the role already has."""
    if not isinstance(name, str) or not " ".join(name.split()):
        raise ValueError("name is empty")
    name = plain_name(name, "a role name")
    if len(name) > MAX_NAME:
        raise ValueError(f"a role name has at most {MAX_NAME} characters")
    if name.casefold() in NOT_A_ROLE:
        # Agents are told who wrote a note or a message by name: no agent is "the user".
        raise ValueError(f"{name} cannot be a role's name: it would read as the user")
    if name != keep and _BUILT_IN.search(name_key(name)):
        raise ValueError(
            f"{name} cannot be a role's name: an ending like \"(built-in)\" is KOLONİ's own, for "
            "its built-in roles"
        )
    return name


def check_tools(tools: object) -> list[str]:
    """The role's tools in their fixed order; raises ValueError naming an unknown one."""
    if not isinstance(tools, list) or not all(isinstance(tool, str) for tool in tools):
        raise ValueError("tools must be a list of tool names")
    for tool in tools:
        if tool not in ALL_TOOLS:
            raise ValueError(f"unknown tool: {tool}")
    if not tools:
        raise ValueError("a role needs at least one tool")
    return effective_tools(tools, None)


def name_key(name: str) -> str:
    """What a role's name reads as, for telling whether another's is taken (`name_taken`): its
    spacing tidied (never `plain_name`, which raises on what a model may spell), then NFKC (a
    full-width or decomposed letter is the plain one), casefold (case, and "ſ", "ß", "ﬁ"), NFKC
    again (what casefold leaves decomposed), and the Turkish dotted and dotless i read as "i"
    (casefold keeps "İ" and "ı" apart from "i", a regular expression's IGNORECASE does not)."""
    folded = unicodedata.normalize("NFKC", " ".join(name.split()))
    folded = unicodedata.normalize("NFKC", folded.casefold())
    return folded.replace("̇", "").replace("ı", "i")


def name_taken(session: Session, name: str) -> Role | None:
    """The role whose name reads as `name` - its casefold or its `name_key` the same - so no
    two roles are told apart by case or a look-alike letter alone; None: the name is free.
    shortcut: two makers of one name in the same instant both find it free (the unique index is
    on the exact name); add a unique `name_key` column if that is ever seen."""
    wanted, key = " ".join(name.split()).casefold(), name_key(name)
    return next(
        (
            role
            for role in session.scalars(
                select(Role).order_by(Role.created_at, literal_column("roles.rowid"))
            )
            if role.name.casefold() == wanted or name_key(role.name) == key
        ),
        None,
    )


def find_role(session: Session, name: str) -> Role | None:
    """The role with this name, whatever its case (casefold - never coarser: what is opened by
    it is compared casefolded from there on) - or, for a name from before names were checked,
    the role that is shown by this name. Two of one casefold (a database from before
    `name_taken`): neither."""
    wanted = " ".join(name.split()).casefold()
    found = [
        id_
        for id_, held in session.execute(select(Role.id, Role.name))
        if " ".join(held.split()).casefold() == wanted  # (spacing as names are kept since)
    ]
    if found:
        return session.get(Role, found[0]) if len(found) == 1 else None
    shown = [
        role
        for role in session.scalars(select(Role))
        if role.name != shown_name(role.name) and shown_name(role.name).casefold() == wanted
    ]
    # Two old names that read alike: there is no telling which is meant, and neither
    # is opened in the other's place.
    return shown[0] if len(shown) == 1 else None


def named_role(session: Session, name: str) -> Role | None:
    """`find_role` for a name an agent wrote: the Lead by its title too (`title_of`)."""
    title = " ".join(name.split()).casefold() == ORCHESTRATOR.casefold()
    return find_role(session, name) or (find_role(session, LEAD) if title else None)


def list_roles(session: Session) -> list[Role]:
    """Built-in roles first, in their fixed order, then the rest by creation."""
    order = {name: index for index, name in enumerate(BUILTIN_ROLES)}
    roles = session.scalars(
        select(Role).order_by(Role.created_at, literal_column("roles.rowid"))
    ).all()
    return sorted(roles, key=lambda r: (not r.builtin, order.get(builtin_name(r), 0)))


def builtin_name(role: Role) -> str:
    """A role's name as KOLONİ's own list knows it (`BUILTIN_ROLES`).
    A built-in's loses the "(built-in)" it bears where a role of the user's own has its name."""
    return _BUILT_IN.sub("", role.name) if role.builtin else role.name


def effective_tools(role_tools: Iterable[str], parent_tools: Iterable[str] | None) -> list[str]:
    """What an agent may use: its role's tools, never more than `parent_tools` (the turn's,
    `AgentRunner._caps` - not its opener's tiles)."""
    wanted = set(role_tools)
    if parent_tools is not None:
        wanted &= set(parent_tools)
    return [tool for tool in ALL_TOOLS if tool in wanted]


def can_change_things(tools: Iterable[str]) -> bool:
    """Whether an agent with these tools can alter files or run commands."""
    return any(tool in tools for tool in CHANGES)


def can_do(tools: Iterable[str], caps: Iterable[str] = ALL_TOOLS) -> str:
    """What an agent of a role with `tools` can do, of what any may be given now (`caps`), as the
    Agents page says it (`SIDES`): what it cannot, where that is only one or two."""
    given = {*tools} & {*caps}
    has = {
        words: len(given & {*side}) / len(side)
        for words, side in SIDES
        if side is not COMPUTER or computer.supported()
    }
    cannot = [words for words, part in has.items() if not part]
    can = [words if part == 1 else f"{words} (in part)" for words, part in has.items() if part]
    if {*has.values()} <= {0, 1} and len(cannot) < 3:
        return f"cannot {', '.join(cannot)}" if cannot else "can do everything"
    return f"can only {', '.join(can) or 'talk'}"


def typed_said(typed: str, pasted: list) -> str:
    """What the user typed of a message (`Message.typed`) with each range they pasted
    (`Message.pasted`) cut out, a line break in its place: a typed piece never joins a pasted one,
    and a name they typed on a pasted line's own line still counts (`names_said`)."""
    ends = [0, *(end for _start, end in pasted)]
    starts = [*(start for start, _end in pasted), len(typed)]
    return "\n".join(typed[a:b] for a, b in zip(ends, starts, strict=True))


def names_said(names: Iterable[str], said: str | None) -> frozenset[str]:
    """The roles (of `names`) the user's message names, casefolded.
    Each counts as a word, whatever its case ("Translator", "Translator'ı", what `/Translator`
    sends). The longest names go first and their words are then taken out: "Security reviewer"
    does not name the Reviewer too."""
    found, rest = set(), said or ""
    for name in sorted(names, key=len, reverse=True):
        rest, hits = re.subn(rf"(?<!\w){re.escape(name)}(?!\w)", " ", rest, flags=re.IGNORECASE)
        if hits:
            found.add(name.casefold())
    return frozenset(found)


def closed(role: Role, named: frozenset[str]) -> str | None:
    """Why no agent of `role` is opened now, in the words its opener is told; None: it may
    be. It is off - unless the user named it in this chat, in a message or in their answer to the
    Orchestrator's own question (`named`: `SpawnMixin._named`).
    The Lead always may."""
    if role.builtin and role.name in ALWAYS or role.name.casefold() in named:
        return None
    if not role.enabled:
        return (
            f"the {role.name} role is off: it is opened only in a chat where the user "
            "named it, in a message or in their answer to a question of yours"
        )
    return None


def seed_builtin_roles(session: Session) -> None:
    """Add any built-in role that is missing; existing ones are left as the user has them -
    also a role of the user's own whose name reads as a built-in one's (`name_key`: a role is
    opened by its name, `find_role`): then that built-in is not added."""
    rows = session.execute(select(Role.name, Role.builtin)).all()
    # (a built-in that bears "(built-in)" is there too: never added again beside it)
    builtins = {name_key(_BUILT_IN.sub("", name)) for name, builtin in rows if builtin}
    existing = builtins | {name_key(name) for name, _builtin in rows}
    for name, spec in BUILTIN_ROLES.items():
        if name_key(name) in existing:
            continue
        session.add(
            Role(
                name=name,
                description=spec.description,
                instructions=spec.instructions,
                tools=list(spec.tools),
                kind=landing_kind(session, spec.kind),
                builtin=True,
            )
        )
    session.commit()
