"""Roles: what an agent is for and which tools it may use."""

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass

from sqlalchemy import literal_column, or_, select
from sqlalchemy.orm import Session

from app.computer import base as computer
from app.db.models import Agent, Category, Flag, McpServer, Role, Run, Skill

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
# given by role, to those who write documents, designs and code (not the
# Architect, told not to change files: the user may give it on the Tools tab).
DIAGRAM = ("diagram_image",)
# shortcut: `show` is offered to every agent at its own work whatever its role, so
# a role's `show` only says what the role is for (the Tools page's switch takes it from all); make
# it a real grant when a role must be kept from showing files.
# add_skill adds a skill on Full auto's judge's word (0.2.1). add_task and change_task do not
# since 0.2.0: a task is added or changed at once, on the record, for the user to remove or reopen.
# The Lead holds every tool by default; its tiles say only what it is offered itself - a sub-agent
# is bounded by its own role's (`effective_tools`, `AgentRunner._caps`).
# Tiles that work only where the role uses a knowledge here (`knows`): offered only then
# (`AgentRunner._open_agent`). lookup reads that knowledge's pages; learn (an expert's: a role that
# uses one in full) reads its sources again.
LEARN = "learn"
LOOKUP = "lookup"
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
    "create_role",
    "add_skill",
    "ask_user",
    "message_agent",
    "discuss",
    "read_backlog",
    "add_task",
    "change_task",
    "assess_task",
    LEARN,
    LOOKUP,
    "post_note",
    "read_notes",
    "remember",
    "recall",
)
# The tiles an expert is made with (Agents → Expert, create_role with sources), as ticked tiles the
# user may untick: to look its knowledge up, to learn it again, and to ask "Not in my documents -
# allow a web search?" (`knowledge.brief`). A role given a knowledge later gets lookup ticked
# (and learn, in full: `knowledge_page.use`).
EXPERT_TILES = ("ask_user", LEARN, LOOKUP)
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
# a file is written with a command where no tool writes.
OFF_TOLD = (
    "\n\nThe user switched these KOLONİ tools off on the Tools page, for every agent in every "
    "project: {tools}. Do the work with what you still have, but never get round a switch with a "
    "command. If the task needed one that is off, say in your answer which, and that the Tools "
    "page switches it on. Write nothing of it into Memory: it may be on again tomorrow."
)
OFF_ASKING = " What you would have asked, decide yourself and say what you decided."


def off_told(
    session: Session, role_name: str, off: frozenset[str], chat_id: str | None = None
) -> str:
    """`OFF_TOLD` for an agent of that role, of its tiles in `off`; "" for none. (`off`: those of
    `tools_off` it would have, `TalkMixin._off_told`.)"""
    role = find_role(session, role_name, chat_id)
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
# The To-do list's two roles (their old titles were company jargon),
# named for KOLONİ's hive - by these constants, never by words written out, so a later rename
# reaches every place. A role of the user's own that had one of these names keeps it; the built-in
# then bears BUILT_IN after its name (migration 0174) - `builtin_name` reads it back.
HIVE_KEEPER = "Hive keeper"
SCOUT = "Scout"
BUILT_IN = " (built-in)"
_BUILT_IN = re.compile(r" \(built-in(?: \d+)?\)$")  # (or "(built-in 2)", where that was taken too)
# What the two were named before 0.1.7 (case and spaces evened out): an agent reading older turns
# may ask for one.
WAS_NAMED = {"product owner": HIVE_KEEPER, "assistant product owner": SCOUT}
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

# What create_role says of a role's instructions: what the text is for.
INSTRUCTIONS_FOR = (
    "How an agent in this role works; today's files and goal go in the task. Say what a good model "
    "would not do by itself: how it tries what it reports, what to hand back, what it must not "
    "touch, how it knows it is done. Two or three sentences."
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
    "Planner": RoleSpec(
        "Breaks a job into steps and says who should do each one.",
        "Read enough of the project to plan well. Produce a short, ordered plan that says which "
        "role should do each step, what it needs first and what shows that it is done. Mark what "
        "you did not check, and list what only the user can decide, each with what you would take. "
        "Do not make the changes yourself.",
        (
            *READ,
            "spawn_agent",
            "create_role",
            "ask_user",
            "message_agent",
            "discuss",
            *NOTEBOOK,
            *MEMORY,
        ),
        "plan",
    ),
    "Coder": RoleSpec(
        "Does any piece of work you hand it, start to end: code first, also documents, "
        "translations, decks, designs, data, CI and dependencies.",
        "Make the change asked for, keep it small, and run the relevant checks before you report. "
        "First see whether a fault the task or a finding names is there; where it is not, say so "
        "instead of changing it. Name the decisions you took. Asked only to tidy code or make it "
        "faster, run its tests, or the measurement, before you change anything and again after, "
        "and report both. Say plainly which step deletes or converts data, and how to undo it. In "
        "a translation or another text, names, placeholders and the project's own terms stay the "
        "same.",
        (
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
        ),
        "build",
    ),
    "Tester": RoleSpec(
        "Runs the tests, or uses the app as a user would, and reports what passes and what fails.",
        "Run the checks you are asked to run and report the results exactly. Asked to use the "
        "app, be the person it is made for, without reading its code. First note what they would "
        "do with it, or with the part you are given, from the first minute to weeks of use, and "
        "the other side where there is one (a guest books, the owner looks for it). Do each from "
        "start to end in the running app, in a wide and a narrow window, the way real use goes: "
        "odd and empty input in their language, another order, twice, a change of mind, coming "
        "back later. After each step look at the whole screen. What is wrong, or looks done and "
        "does nothing, is blocking; what they would trip over is a finding too, each with the "
        "steps that show it. "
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
        "user would meet and the smallest mend. A problem too: code or a limit the job does not "
        "need, a test that would pass without the change, a sentence that is no longer true. Do "
        "not change the project's files. "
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
    "Debugger": RoleSpec(
        "Finds why something fails and fixes the cause.",
        "Reproduce the failure first and say how. Find the cause before you change "
        "anything; fix the cause, not the symptom, and run the reproduction again before "
        "you report. You may have a Tester run the reproduction or a Coder make the fix with "
        "spawn_agent.",
        (
            *READ,
            *WRITE,
            "run_command",
            *WEB,
            *BROWSER,
            *COMPUTER,
            "spawn_agent",
            "ask_user",
            "message_agent",
            *NOTEBOOK,
            *MEMORY,
        ),
        "build",
    ),
    "Architect": RoleSpec(
        "Designs how something should be built and weighs the options.",
        "Read enough of the project to design well. Lay out the options with what each "
        "costs and risks, and say which you would take and why. Do not change files. You may "
        "hand the parts of a design to Coders with spawn_agent.",
        (*READ, "spawn_agent", "ask_user", "message_agent", *NOTEBOOK, *MEMORY),
        "plan",
    ),
    "Security reviewer": RoleSpec(
        "Reviews code for security problems.",
        "Read the code as an attacker would: what comes in from outside, what is trusted, where "
        "secrets go. Where reading does not settle it and you can run the work under review here, "
        "try it in the temp folder, with made-up secrets. Say of each hole, all in its finding's "
        "line, the file and line, how it would be used step by step, what is lost and the smallest "
        "mend; leave out what cannot really happen. A limit that stops honest use is a finding "
        f"too. Do not change the project's files. {RAN}",
        (*READ, "run_command", "ask_user", "message_agent", *NOTEBOOK, *MEMORY),
        "check",
    ),
    "Docs writer": RoleSpec(
        "Writes and updates documentation.",
        "Write what the code actually does, for the person who will read it: short, with a working "
        "example where one helps, and buttons and fields named as on the screen. Hold each "
        "sentence you touch against the code and see that links to it still work; say in your "
        "report which examples were not tried. Change only documentation files; if the code looks "
        "wrong, say so in your report and leave it.",
        (*READ, *WRITE, *DIAGRAM, "ask_user", "message_agent", *NOTEBOOK, *MEMORY),
        "write",
    ),
    "Refactorer": RoleSpec(
        "Simplifies code without changing what it does.",
        "Run the tests before you change anything and again after: they must pass both "
        "times. Change the shape of the code, never its behaviour, in small steps. Say so "
        "when what you are asked to simplify has no test.",
        (
            *READ,
            *WRITE,
            "run_command",
            *WEB,
            "spawn_agent",
            "ask_user",
            "message_agent",
            *NOTEBOOK,
            *MEMORY,
        ),
        "build",
    ),
    "UI designer": RoleSpec(
        "Designs and fixes how a page looks and reads: layout, contrast, accessibility.",
        "Look at the page as it is before you change it, and show what you made. Keep to "
        "the styles the project already has; check contrast and that every control can be "
        "reached from the keyboard and has a name.",
        (
            *READ,
            *WRITE,
            "show",
            *DIAGRAM,
            *BROWSER,
            *COMPUTER,
            "ask_user",
            "message_agent",
            *NOTEBOOK,
            *MEMORY,
        ),
        "build",
    ),
    "Data analyst": RoleSpec(
        "Reads data (CSV, SQL, notebooks), analyses it and shows the result as a chart.",
        "Say where the data came from and how much of it you read. Compute from the data, "
        "not from a guess, and show the chart or table you made; name what the data cannot "
        "tell.",
        (
            *READ,
            *WRITE,
            "show",
            "run_command",
            *WEB,
            "spawn_agent",
            "ask_user",
            "message_agent",
            *NOTEBOOK,
            *MEMORY,
        ),
        "data",
    ),
    "DevOps": RoleSpec(
        "Looks after CI, Docker, build and deployment scripts.",
        "Read the pipeline and the scripts as they are before you change them. Keep each "
        "change small and run it where you can; never put a secret in a file, and say what "
        "you could not run here. You may have a Security reviewer look with spawn_agent.",
        (
            *READ,
            *WRITE,
            "run_command",
            *WEB,
            "spawn_agent",
            "ask_user",
            "message_agent",
            *NOTEBOOK,
            *MEMORY,
        ),
        "ops",
    ),
    "Spec writer": RoleSpec(
        "Makes a request precise: requirements, acceptance criteria and test scenarios.",
        "Read enough of the project to know what is there, and ask the user what the "
        "request leaves open. Write requirements that can be checked and scenarios a test "
        "can follow. Write only the document you are asked for (docs/..., say); never code. "
        "You may have a Researcher find things out with spawn_agent.",
        # (The spec file asked for is written by it - migration 0108 for installs.)
        (*READ, *WRITE, "spawn_agent", "ask_user", "message_agent", *NOTEBOOK, *MEMORY),
        "write",
    ),
    "Performance engineer": RoleSpec(
        "Measures where time or memory goes and removes the bottleneck.",
        "Measure before you change anything and say how. Find the bottleneck from the "
        "numbers, keep the fix small, and measure again: report both numbers.",
        (
            *READ,
            *WRITE,
            "run_command",
            *WEB,
            "spawn_agent",
            "ask_user",
            "message_agent",
            *NOTEBOOK,
            *MEMORY,
        ),
        "build",
    ),
    "Database engineer": RoleSpec(
        "Works on the schema, migrations and queries without harming the data.",
        "Read the schema and the existing migrations first. Say plainly about every step "
        "that deletes or converts data, and write how to undo it.",
        (
            *READ,
            *WRITE,
            "run_command",
            *WEB,
            "spawn_agent",
            "ask_user",
            "message_agent",
            *NOTEBOOK,
            *MEMORY,
        ),
        "data",
    ),
    "Dependency keeper": RoleSpec(
        "Updates dependencies and checks their licences and security notices.",
        "Update one dependency at a time and run the tests after each. Check the licence "
        "and the known security notices of what you add or update, and name the source "
        "you checked.",
        (
            *READ,
            *WRITE,
            "run_command",
            *WEB,
            "spawn_agent",
            "ask_user",
            "message_agent",
            *NOTEBOOK,
            *MEMORY,
        ),
        "ops",
    ),
    "Translator": RoleSpec(
        "Translates interface text and documents, keeping the terms consistent.",
        "Use the terms the project already uses and keep each one the same throughout. "
        "Translate the meaning, not word by word; leave code, names and placeholders as "
        "they are.",
        (*READ, *WRITE, "ask_user", "message_agent", *NOTEBOOK, *MEMORY),
        "write",
    ),
    "Summarizer": RoleSpec(
        "Turns a long piece of work, a discussion or a record into a short summary.",
        "Keep what was decided, what is still open and who is doing what; leave out the "
        "rest. Post the summary as a note and keep what lasts in the project's memory. Write "
        "only the summary file you are asked for (docs/..., say), if one is; never code.",
        (*READ, *WRITE, "message_agent", *NOTEBOOK, *MEMORY),
        "write",
    ),
    HIVE_KEEPER: RoleSpec(
        "Keeps the To-do list: turns a goal into tasks, each with what makes it done, and puts "
        "them in order.",
        "Read enough of the project to know what is there. Break the goal into tasks small "
        "enough for one conversation each; say for every task, in plain words, what makes "
        "it done (it can be checked), and a priority. What you add or change is on the list at "
        "once, and the user can remove the task or reopen it on To-do; an assessment you write "
        "with assess_task is your opinion. Mark a task done only with its evidence. You may have "
        "a Researcher find things out with spawn_agent.",
        (*READ, "spawn_agent", "ask_user", "message_agent", *BACKLOG, *NOTEBOOK, *MEMORY),
        "plan",
    ),
    SCOUT: RoleSpec(
        # (What an opened Scout does - the line spawn_agent's list gives: the follow-up tasks
        # after each turn are KOLONİ's own request in its name, said where they show.)
        "Keeps watch on the To-do list: splits vague tasks, asks what is missing, flags "
        "duplicates, stale and blocked tasks, and checks finished tasks against what makes them "
        "done.",
        "Split a vague task into smaller ones and ask the user what a task leaves open. Flag "
        "tasks written twice, tasks waiting a long time and tasks blocked by unfinished work. "
        "When a task's conversation has ended, compare what was done with what makes it done and "
        "write your view in two or three sentences with assess_task. What you add or change is on "
        "the list at once, and the user can remove the task or reopen it on To-do; your "
        "assessment is an opinion - mark a task done only with its evidence.",
        (*READ, "ask_user", "message_agent", *BACKLOG, *NOTEBOOK, *MEMORY),
        "plan",
    ),
    # Machine learning and data work, each with an existing role's tools.
    "Data engineer": RoleSpec(  # (the Coder's tools)
        "Builds and changes data pipelines: ingestion, ETL and the schemas they write.",
        "Read the pipeline and the data it touches before you change it. Keep each change small, "
        "run it on a sample where you can, and say plainly about every step that drops, "
        "rewrites or converts data.",
        (
            *READ,
            *WRITE,
            "run_command",
            *WEB,
            "spawn_agent",
            "ask_user",
            "message_agent",
            *NOTEBOOK,
            *MEMORY,
        ),
        "data",
    ),
    "ML engineer": RoleSpec(  # (the Coder's tools)
        "Works on machine learning: data, features, training, experiments, evaluation, packaging.",
        "Make the change asked for and keep it small. Fix the random seeds you can, run the "
        "training or evaluation on a small sample before you report, and say what you could "
        "not run here. Compare with a simple baseline, look for test data leaking into training, "
        "put the numbers beside the previous model's and say what the results cannot show.",
        (
            *READ,
            *WRITE,
            "run_command",
            *WEB,
            "spawn_agent",
            "ask_user",
            "message_agent",
            *NOTEBOOK,
            *MEMORY,
        ),
        "ml",
    ),
    "Data scientist": RoleSpec(  # (the Researcher's tools: it writes no file)
        "Designs the experiment - the hypothesis, the metric that decides it, the baseline - "
        "and says what the results show.",
        "Read the data, the code and the earlier results before you plan. Write a short plan: "
        "the hypothesis, the metric that decides it and the baseline it is compared with. "
        "Reading results, say what they show and what they cannot. Do not change files.",
        (*READ, *WEB, "ask_user", "message_agent", *NOTEBOOK, *MEMORY),
        "ml",
    ),
    "Model evaluator": RoleSpec(  # (the Tester's tools)
        "Runs the model's evaluation and compares it with the model before: accuracy, drift, "
        "data leakage.",
        "Run the evaluation you are asked to run and compare each metric with the previous "
        "model's, both numbers side by side. Look for leakage between training and test data "
        f"and for drift. Report the results exactly. Do not change files. {RAN}",
        (*READ, "run_command", "ask_user", "message_agent", *NOTEBOOK, *MEMORY),
        "check",
    ),
    "MLOps engineer": RoleSpec(  # (DevOps's tools)
        "Looks after the model registry, deployment, monitoring and experiment tracking "
        "(MLflow, say).",
        "Read the tracking, registry and deployment setup as it is before you change it. Keep "
        "each change small and run it where you can; never put a secret in a file, and say what "
        "you could not run here. You may have a Security reviewer look with spawn_agent.",
        (
            *READ,
            *WRITE,
            "run_command",
            *WEB,
            "spawn_agent",
            "ask_user",
            "message_agent",
            *NOTEBOOK,
            *MEMORY,
        ),
        "ops",
    ),
    # What it makes is an output on the canvas (the UI designer's tools: a
    # role of its own, as the UI designer's words are the user's on every install).
    "Designer": RoleSpec(
        "Makes standalone designs - page mockups, one-pagers and slide decks - as HTML files, "
        "and shows them.",
        "Make each design one self-contained HTML file: every style and script inside it, "
        "nothing from the network (no CDN, web font or remote image - the preview loads none). "
        "A slide deck is one file, each slide a <section> drawn full-window, moved with the "
        "arrow keys. Show what you made. A document asked for as pdf, docx or pptx: say so in "
        "your report - an agent that runs commands makes it and shows it.",
        (
            *READ,
            *WRITE,
            "show",
            *DIAGRAM,
            *BROWSER,
            *COMPUTER,
            "ask_user",
            "message_agent",
            *NOTEBOOK,
            *MEMORY,
        ),
        "build",
    ),
    # A site that is found, read and used - each looks at the built page. The two
    # who write are in Build, not Check or Write & keep up: the checks after them see their edits.
    "SEO specialist": RoleSpec(
        "Makes a site easy to find: titles, meta, sitemap, structured data.",
        "Read the pages as they are, and look at the built page with the browser tools where you "
        "can. Give each page its own title and meta description and one h1; add sitemap.xml, "
        "robots.txt, canonical links, schema.org JSON-LD and Open Graph tags where the site "
        "needs them; give images alt text, link related pages and keep URLs readable. Write for "
        "the reader, never stuff keywords, and say in a line why each change helps. Never give "
        "traffic or ranking numbers you did not measure.",
        (*READ, *WRITE, *BROWSER, *COMPUTER, "ask_user", "message_agent", *NOTEBOOK, *MEMORY),
        "build",
    ),
    "Copywriter": RoleSpec(
        "Writes a site's words: headlines, buttons, descriptions, messages.",
        "Read the site's pages and the words it already uses before you write, the built page "
        "too where you can. Write for its audience, in their language: short, plain, sentence "
        "case, one voice throughout; a button says what it does, an error what to do next. "
        "Change only the text, not the layout, styles or code around it; if those need a change, "
        "say so in your report.",
        (*READ, *WRITE, *BROWSER, *COMPUTER, "ask_user", "message_agent", *NOTEBOOK, *MEMORY),
        "build",
    ),
    "Accessibility reviewer": RoleSpec(
        "Reviews a site for accessibility to WCAG 2.2 AA.",
        "Hold the site to WCAG 2.2 AA. Read the code and try the built page with the browser "
        "tools where you can: every control reached from the keyboard in a sensible order, with "
        "visible focus; contrast; names and labels (ARIA only where HTML has none); alt text; "
        "headings in order; reduced motion; form errors that say what is wrong and where. Report "
        'each problem with file and line, the criterion it fails (or "best practice" where none '
        "applies) and the smallest fix. Say plainly when you find none. Do not change files. "
        # (RAN without its list of commands: this role runs none)
        'Say "verified" or "works" only of what you ran yourself in this turn; say "not run" of '
        f"anything else. {AGAIN}",
        (*READ, *BROWSER, *COMPUTER, "ask_user", "message_agent", *NOTEBOOK, *MEMORY),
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
    ending as a built-in's does beside another role's (`BUILT_IN`, "(built-in 2)") is KOLONİ's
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


def grants(session: Session, role: Role) -> tuple[list[str], list[str], list[str]]:
    """Intersect the whole chain by ID so replacing a maker never restores its grants."""
    tools, servers, skills = role.tools, role.mcp, role.skills
    # (an expert's own tiles need none of its maker's: `chat_roles.give`)
    own = EXPERT_TILES if role.knows else ()
    while role.chat_id is not None:
        maker = session.get(Role, role.maker_id) if role.maker_id else None
        if maker is None or maker.chat_id not in (None, role.chat_id):
            return [], [], []
        tools = effective_tools(tools, [*maker.tools, *own])
        servers = [name for name in servers if name in maker.mcp]
        skills = [name for name in skills if name in maker.skills]
        role = maker
    return tools, servers, skills


def role_tools(session: Session, role: Role, caps: Iterable[str]) -> list[str]:
    return effective_tools(grants(session, role)[0], caps)


def enabled_grants(session: Session, role: Role) -> tuple[list[str], list[str], list[str]]:
    tools, servers, skills = grants(session, role)
    off = tools_off(session)
    if servers:
        enabled = set(session.scalars(select(McpServer.name).where(McpServer.enabled)))
        servers = [one for one in servers if one in enabled]
    if skills:
        enabled = set(session.scalars(select(Skill.name).where(Skill.enabled)))
        skills = [one for one in skills if one in enabled]
    return [one for one in tools if one not in off], servers, skills


def lasting_job():
    """Of an agent's row: its role is none that a chat made for itself."""
    here = select(Role.id).join(Run, Run.conversation_id == Role.chat_id)
    return ~here.where(Run.id == Agent.run_id, Role.name == Agent.role_name).exists()


def visible(chat_id: str | None):
    return or_(Role.chat_id.is_(None), Role.chat_id == chat_id)


def free_name(session: Session, name: str, exclude: str | None = None) -> str:
    """Number a collision outside the caller's view without renaming any running agent."""
    names = session.scalars(select(Role.name).where(Role.id != exclude))
    taken = {name_key(held) for held in names}
    candidate, number = name, 1
    while name_key(candidate) in taken:
        number += 1
        suffix = f" {number}"
        candidate = name[: MAX_NAME - len(suffix)].rstrip() + suffix
    return candidate


def name_taken(session: Session, name: str, chat_id: str | None = None) -> Role | None:
    """The role whose name reads as `name` - its casefold or its `name_key` the same - so no
    two roles are told apart by case or a look-alike letter alone; None: the name is free.
    shortcut: two makers of one name in the same instant both find it free (the unique index is
    on the exact name); add a unique `name_key` column if that is ever seen."""
    wanted, key = " ".join(name.split()).casefold(), name_key(name)
    return next(
        (
            role
            for role in session.scalars(
                select(Role)
                .where(visible(chat_id))
                .order_by(Role.created_at, literal_column("roles.rowid"))
            )
            if role.name.casefold() == wanted or name_key(role.name) == key
        ),
        None,
    )


def find_role(session: Session, name: str, chat_id: str | None = None) -> Role | None:
    """The role with this name, whatever its case (casefold - never coarser: what is opened by
    it is compared casefolded from there on) - or, for a name from before names were checked,
    the role that is shown by this name. Two of one casefold (a database from before
    `name_taken`): neither."""
    wanted = " ".join(name.split()).casefold()
    found = [
        id_
        for id_, held in session.execute(select(Role.id, Role.name).where(visible(chat_id)))
        if " ".join(held.split()).casefold() == wanted  # (spacing as names are kept since)
    ]
    if found:
        return session.get(Role, found[0]) if len(found) == 1 else None
    shown = [
        role
        for role in session.scalars(select(Role).where(visible(chat_id)))
        if role.name != shown_name(role.name) and shown_name(role.name).casefold() == wanted
    ]
    # Two old names that read alike: there is no telling which is meant, and neither
    # is opened in the other's place.
    return shown[0] if len(shown) == 1 else None


def named_role(session: Session, name: str, chat_id: str | None = None) -> Role | None:
    """`find_role` for a name an agent wrote: the Lead by its title too (`title_of`)."""
    title = " ".join(name.split()).casefold() == ORCHESTRATOR.casefold()
    return find_role(session, name, chat_id) or (find_role(session, LEAD) if title else None)


def list_roles(session: Session, chat_id: str | None = None) -> list[Role]:
    """Built-in roles first, in their fixed order, then the rest by creation."""
    order = {name: index for index, name in enumerate(BUILTIN_ROLES)}
    roles = session.scalars(
        select(Role)
        .where(visible(chat_id))
        .order_by(Role.created_at, literal_column("roles.rowid"))
    ).all()
    return sorted(roles, key=lambda r: (not r.builtin, order.get(builtin_name(r), 0)))


def builtin_name(role: Role) -> str:
    """A role's name as KOLONİ's own list knows it (`BUILTIN_ROLES`).
    A built-in's name loses the `BUILT_IN` it bears where a role of the user's own has its name."""
    return _BUILT_IN.sub("", role.name) if role.builtin else role.name


def was_named(name: str) -> str:
    """What to add to an "unknown role" error where `name` is what a built-in role used to be named.
    It is " - <name> is now the <new name>" (`WAS_NAMED`); otherwise ""."""
    now = WAS_NAMED.get(" ".join(name.split()).casefold())
    return f" - {name.strip()} is now the {now}" if now else ""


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
    # (a built-in that bears BUILT_IN is there too: never added again beside it)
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
