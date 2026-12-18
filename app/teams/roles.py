"""Roles: what an agent is for and which tools it may use."""

import itertools
import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from typing import NamedTuple

from sqlalchemy import func, literal_column, select
from sqlalchemy.orm import Session

from app.db.models import Category, Flag, Role, RoleTeam, Team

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
# A draw.io diagram drawn as a picture beside it - a file written, unasked. It is
# given by role, to those who write documents, designs and code (not the
# Architect, told not to change files: the user may give it on the Tools tab).
DIAGRAM = ("diagram_image",)
# shortcut: `show` is offered to every agent at its own work whatever its role, so
# a role's `show` only says what the role is for; make it a real grant when a role must be
# kept from showing files.
# add_skill only proposes: a skill is added on the user's card; so does ask_folder
# a folder outside the project. add_task and change_task do not since 0.2.0: a task is added or
# changed at once, on the record, for the user to remove or reopen.
# shortcut: the Lead holds every tool, so the backlog's four schemas (some 500 tokens) ride on
# each of its steps - it must have them to hand them on (`effective_tools`). Tell "may hand
# on" apart from "offered to itself" if small local models suffer for it.
ALL_TOOLS = (
    *READ,
    *WRITE,
    "show",
    *DIAGRAM,
    "run_command",
    *WEB,
    *BROWSER,
    "notify",
    "spawn_agent",
    "create_role",
    "add_skill",
    "ask_user",
    "ask_folder",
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
# KOLONİ's own tools the user may switch off on the Tools page - then no agent is
# offered one, whatever its role lists (`app.agent`, `_offered`).
# A CLI working natively loses its own of the same kind (`withheld` "search" / "fetch"): Claude
# Code's WebSearch / WebFetch, Codex's search. Copilot is given neither of its own: it has KOLONİ's
# over its bridge (`native_mixin`), and one switched off is not offered there.
# shortcut: agy's own web tools are not known by name - they are asked about as any tool of its
# KOLONİ does not know; and a CLI session is offered KOLONİ's once as it starts (one switched
# off later is refused when called). Name agy's when measured.
SWITCHABLE = ("web_search", "http_request", "read_attachment", "recall_output", *DIAGRAM)
# A Flag's name, before the tool's: there while the tool is off, so a missing row is on.
OFF = "tool_off:"


def tools_off(session: Session) -> frozenset[str]:
    """The tools switched off on the Tools page.
    Only tools that can still be switched count: one that left `SWITCHABLE` is never kept off by a
    row left behind."""
    off = frozenset(
        name.removeprefix(OFF)
        for name in session.scalars(
            select(Flag.name).where(Flag.name.startswith(OFF, autoescape=True))
        )
    ) & frozenset(SWITCHABLE)
    # A page read is a web request: off with http_request, no switch of its own.
    return off | {"read_page"} if "http_request" in off else off


# The project's backlog: read it, add to it and change it - at once, on the record (0.2.0).
BACKLOG = ("read_backlog", "add_task", "change_task", "assess_task")
# The shared notebook: a note changes nothing, so every role may write and read them.
NOTEBOOK = ("post_note", "read_notes")
# The project's memory: a note in its journal changes nothing in the project either.
MEMORY = ("remember", "recall")
LEAD = "Lead"
# An expert advises and reads only (`expert_tools`); `learn` is offered to it on top of its
# role's tools, as `show` is to every agent (`app.agent`), not one a role lists. What it may hold:
# reading, and talking with the team - no web of its own, no agent or role it opens.
LEARN = "learn"
# Offered so too, to any role that uses a knowledge (`knows`) - it reads only
# that knowledge's pages. Not in `EXPERT_MAY`, as no role lists it.
LOOKUP = "lookup"
EXPERT_MAY = (*READ, "ask_user", "message_agent", "discuss", *NOTEBOOK, *MEMORY)
# The To-do list's two roles (their old titles were company jargon),
# named for KOLONİ's hive - by these constants, never by words written out, so a later rename
# reaches every place. A role of the user's own that had one of these names keeps it; the built-in
# then bears BUILT_IN after its name (migration 0174) - `builtin_name` reads it back.
HIVE_KEEPER = "Hive keeper"
SCOUT = "Scout"
JUDGE = "Judge"
BUILT_IN = " (built-in)"
_BUILT_IN = re.compile(r" \(built-in(?: \d+)?\)$")  # (or "(built-in 2)", where that was taken too)
# What the two were named before 0.1.7 (case and spaces evened out): an agent reading older turns
# may ask for one.
WAS_NAMED = {"product owner": HIVE_KEEPER, "assistant product owner": SCOUT}
# A checking role's "verified" stands on a run of its own (migration 0131 for installs).
RAN = (
    'Say "verified" or "works" only of what you ran yourself in this turn, and list each '
    'test or command under "ran:" in your report; say "not run" of anything else.'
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


# The roles that are always there: no team holds them back, and they are never off.
ALWAYS = frozenset({LEAD, "Planner"})
# Some roles must always be there: the built-in roles that do
# KOLONİ's ready recipes' work are never off, and keep the tools their job needs - a team's
# door still holds them back, as any role's (not `ALWAYS`). Migration 0161 for installs.
CORE: dict[str, tuple[str, ...]] = {
    "Coder": (*READ, *WRITE, "run_command"),
    "Tester": (*READ, "run_command"),
    "Reviewer": READ,
    "Debugger": (*READ, *WRITE, "run_command"),
    "Security reviewer": READ,
}


def locked_tools(role: Role) -> tuple[str, ...]:
    """The tools a role keeps whatever the user takes away (`CORE`): none but a core role's."""
    return CORE.get(role.name, ()) if role.builtin else ()


# KOLONİ's ready teams, made once by migration 0065; a built-in role added later
# joins those of them that are still there. Three since 0.1.10 (the eleven before
# were more than a chat picks from): migration 0194 takes the others away where the user left
# them as they came - their roles stay, and so does a team the user changed or picked.
READY_TEAMS = {
    "Web app": (
        "Coder",
        "UI designer",
        "Tester",
        "Reviewer",
        "Debugger",
        "Refactorer",
        # No migration - `seed_builtin_roles` adds them on installs too.
        "SEO specialist",
        "Copywriter",
        "Accessibility reviewer",
    ),
    "Docs": ("Docs writer", "Spec writer", "Translator", "Summarizer"),
    "Quality": ("Tester", "Reviewer", "Security reviewer", "Debugger"),
}
# A team's stages to begin with: today's kinds of work, a role in the one of its
# kind (`place_in_stages`).
STAGES = (("plan", "Plan"), ("build", "Build"), ("check", "Check"), ("write", "Write & keep up"))
# The Data, ML and Ops categories (0103) are no stage of a team's - their roles
# work in Build; the Data scientist, who plans the experiment, in Plan.
STAGE_OF = {"data": "build", "ml": "build", "ops": "build"}
DATA_SCIENTIST = "Data scientist"
# Where a role made with no category lands: the built-in "build", while it is there.
LANDING_KIND = "build"


def landing_kind(session: Session, kind: str = LANDING_KIND) -> str:
    """The category a role is put in: `kind`, if there is such a category, else the first there is.
    A built-in role's own kind is given, "build" for a role made with none."""
    if session.get(Category, kind) is not None:
        return kind
    return session.scalar(select(Category.key).order_by(Category.position)) or kind


# A team's lead: a role its team names (`is_team_lead`), in no list of roles and
# opened only to run its team's recipe, or its team beside another. Its kind is drawn as "lead".
LEAD_KIND = "lead"
LEADS = select(Team.lead_role_id).where(Team.lead_role_id.is_not(None))
LEAD_DESCRIPTION = "Runs its team's recipe, and its stages when the team works beside another team."
# A lead may open several agents of one role for a big job - and is not pushed to
# do so. Role instructions are the user's, in the record: migration 0105 adds it where they
# are still KOLONİ's words; a recipe's step says it too (`AgentRunner._where`).
SPLITS = (
    "When a job is big and splits into independent parts (separate files or modules), "
    "you may give each part its own agent{within}, asked for in one reply, never the same "
    "file to two; a small job {small}."
)
WHO_SPLITS = SPLITS.format(within="", small="stays with you")
# Seen live: a team's lead has no tool that writes - told a small job stayed with it, one set
# out to write a page itself. Migration 0153 says it where its words are still KOLONİ's.
TEAM_SPLITS = SPLITS.format(within=", within what your step draws", small="goes to one agent")
LEAD_INSTRUCTIONS = (
    "Run your team's stages in order with the recipe you were given. Your roles "
    "do the work: hand every file job and every finding to the right role - you "
    f"write no file yourself; report to the Orchestrator. {TEAM_SPLITS}"
)
# (discuss: a team's lead talks with its step's roles too.)
LEAD_TOOLS = (
    *READ,
    "spawn_agent",
    "ask_user",
    "message_agent",
    "discuss",
    *NOTEBOOK,
    *MEMORY,
)


BUILTIN_ROLES: dict[str, RoleSpec] = {
    LEAD: RoleSpec(
        "Talks with the user and carries the work, alone or by handing parts to sub-agents.",
        "Do small jobs yourself. Hand a part of the work to a sub-agent when it is a "
        "separate job for another role, and tell them everything they need: they see "
        f"only the task you write. {WHO_SPLITS}",
        ALL_TOOLS,
        "plan",
    ),
    "Planner": RoleSpec(
        "Breaks a job into steps and says who should do each one.",
        "Read enough of the project to plan well. Produce a short, ordered plan; do not "
        "make the changes yourself.",
        (
            *READ,
            "spawn_agent",
            "create_role",
            "ask_user",
            "ask_folder",
            "message_agent",
            "discuss",
            *NOTEBOOK,
            *MEMORY,
        ),
        "plan",
    ),
    "Coder": RoleSpec(
        "Writes and changes code.",
        "Make the change asked for, keep it small, and run the relevant checks before you report.",
        (
            *READ,
            *WRITE,
            *DIAGRAM,
            "run_command",
            *BROWSER,
            "spawn_agent",
            "ask_user",
            "message_agent",
            *NOTEBOOK,
            *MEMORY,
        ),
        "build",
    ),
    "Tester": RoleSpec(
        "Runs the tests and reports what passes and what fails.",
        "Run the checks you are asked to run and report the results exactly. Do not "
        f"change files. {RAN}",
        (*READ, "run_command", *BROWSER, "ask_user", "message_agent", *NOTEBOOK, *MEMORY),
        "check",
    ),
    "Reviewer": RoleSpec(
        "Reviews changes and reports problems.",
        "Read the code under review and report concrete problems with file and line. "
        f"Say plainly when you find none. Do not change files. {RAN}",
        (*READ, "run_command", "ask_user", "message_agent", *NOTEBOOK, *MEMORY),
        "check",
    ),
    "Researcher": RoleSpec(
        "Finds things out in the codebase.",
        "Answer the question from what the files actually say, and name the files you relied on.",
        (*READ, *WEB, *BROWSER, "ask_user", "message_agent", *NOTEBOOK, *MEMORY),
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
            *BROWSER,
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
        "Read the code as an attacker would: what comes in from outside, what is trusted, "
        "where secrets go. Report concrete problems with file and line, and how each "
        f"could be used. Say plainly when you find none. Do not change files. {RAN}",
        (*READ, "run_command", "ask_user", "message_agent", *NOTEBOOK, *MEMORY),
        "check",
    ),
    "Docs writer": RoleSpec(
        "Writes and updates documentation.",
        "Write what the code actually does, for the person who will read it: short, with "
        "a working example where one helps. Change only documentation files; if the code "
        "looks wrong, say so in your report and leave it.",
        (*READ, *WRITE, *DIAGRAM, "ask_user", "message_agent", *NOTEBOOK, *MEMORY),
        "write",
    ),
    "Refactorer": RoleSpec(
        "Simplifies code without changing what it does.",
        "Run the tests before you change anything and again after: they must pass both "
        "times. Change the shape of the code, never its behaviour, in small steps. Say so "
        "when what you are asked to simplify has no test.",
        (*READ, *WRITE, "run_command", "ask_user", "message_agent", *NOTEBOOK, *MEMORY),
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
        (*READ, *WRITE, "show", "run_command", "ask_user", "message_agent", *NOTEBOOK, *MEMORY),
        "check",
    ),
    "DevOps": RoleSpec(
        "Looks after CI, Docker, build and deployment scripts.",
        "Read the pipeline and the scripts as they are before you change them. Keep each "
        "change small and run it where you can; never put a secret in a file, and say what "
        "you could not run here. You may have a Security reviewer or Dependency keeper look "
        "with spawn_agent.",
        (
            *READ,
            *WRITE,
            "run_command",
            "web_search",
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
        (*READ, *WRITE, "run_command", "ask_user", "message_agent", *NOTEBOOK, *MEMORY),
        "check",
    ),
    "Database engineer": RoleSpec(
        "Works on the schema, migrations and queries without harming the data.",
        "Read the schema and the existing migrations first. Say plainly about every step "
        "that deletes or converts data, and write how to undo it.",
        (*READ, *WRITE, "run_command", "ask_user", "message_agent", *NOTEBOOK, *MEMORY),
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
            "web_search",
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
            "spawn_agent",
            "ask_user",
            "message_agent",
            *NOTEBOOK,
            *MEMORY,
        ),
        "data",
    ),
    "ML engineer": RoleSpec(  # (the Coder's tools)
        "Writes training and evaluation code, feature extraction and model packaging.",
        "Make the change asked for and keep it small. Fix the random seeds you can, run the "
        "training or evaluation on a small sample before you report, and say what you could "
        "not run here.",
        (
            *READ,
            *WRITE,
            "run_command",
            "spawn_agent",
            "ask_user",
            "message_agent",
            *NOTEBOOK,
            *MEMORY,
        ),
        "ml",
    ),
    DATA_SCIENTIST: RoleSpec(  # (the Researcher's tools: it writes no file)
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
        "you could not run here. You may have a Security reviewer or Dependency keeper look with "
        "spawn_agent.",
        (
            *READ,
            *WRITE,
            "run_command",
            "web_search",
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
        (*READ, *WRITE, *BROWSER, "ask_user", "message_agent", *NOTEBOOK, *MEMORY),
        "build",
    ),
    "Copywriter": RoleSpec(
        "Writes a site's words: headlines, buttons, descriptions, messages.",
        "Read the site's pages and the words it already uses before you write, the built page "
        "too where you can. Write for its audience, in their language: short, plain, sentence "
        "case, one voice throughout; a button says what it does, an error what to do next. "
        "Change only the text, not the layout, styles or code around it; if those need a change, "
        "say so in your report.",
        (*READ, *WRITE, *BROWSER, "ask_user", "message_agent", *NOTEBOOK, *MEMORY),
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
        f"{RAN}",
        (*READ, *BROWSER, "ask_user", "message_agent", *NOTEBOOK, *MEMORY),
        "check",
    ),
    # Asked by KOLONİ in one request, never opened as an agent (`closed`): no tools; its words
    # sit inside KOLONİ's fixed frame (`candidates_judge.brief`). Not "check": not one who checks.
    JUDGE: RoleSpec(
        "Compares candidates' work on the same task and scores each against the user's request.",
        "Weigh what the user asked for first: a change that does all of it beats one that does "
        "part of it well. A failing test on KOLONİ's record, or a test missing where the change "
        "needs one, counts against a candidate; a shorter change "
        "is better only where it does as much.",
        (),
        "plan",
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


# What people and agents read for the chat's top agent, and for a team's lead.
ORCHESTRATOR = "Orchestrator"
COORDINATOR = "lead"


def title_of(role_name: str, team: str | None = None) -> str:
    """A role's name in sentences and on screen.
    The Lead role is the Orchestrator, a team's lead (`team`: its team's name) is the "<Team>
    lead" (F640: "coordinator" until 0.2.0), any other its name as `shown_name` gives it. Its name,
    in the API and in `spawn_agent` stays "Lead" / "<Team> lead".
    shortcut: a role of the user's own named "Orchestrator" clashes with the Lead's title in
    text only; refuse that name in `check_name` if a user is seen to make one."""
    if team:
        return f"{shown_name(team)} {COORDINATOR}"
    return ORCHESTRATOR if role_name == LEAD else shown_name(role_name)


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


def expert_tools(tools: list[str], knowledge: object) -> list[str]:
    """The tools of a role as they are kept.
    When `knowledge` is not None the role is an expert, which advises and reads only: a tool
    outside `EXPERT_MAY` raises ValueError."""
    if knowledge is not None and (beyond := [one for one in tools if one not in EXPERT_MAY]):
        raise ValueError(f"an expert advises and reads only: it has no {', '.join(beyond)}")
    return tools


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


def list_roles(session: Session) -> list[Role]:
    """Built-in roles first, in their fixed order, then the rest by creation.
    Not the teams' leads: each is its team's (`app.api.teams`)."""
    order = {name: index for index, name in enumerate(BUILTIN_ROLES)}
    roles = session.scalars(
        select(Role)
        .where(Role.id.not_in(LEADS))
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


def find_agent_role(session: Session, name: str) -> Role | None:
    """`find_role` for opening an agent: a team's lead is no role one is opened in.
    Only the Orchestrator opens one, by spawn_agent (`AgentRunner._team_lead`)."""
    role = find_role(session, name)
    return None if role is None or is_team_lead(session, role) else role


def is_team_lead(session: Session, role: Role) -> bool:
    """Whether the role is a team's lead: its team says so, not its kind (a user's own kind
    of work may read "lead")."""
    return (
        role.id is not None
        and session.scalar(select(Team.id).where(Team.lead_role_id == role.id)) is not None
    )


def effective_tools(role_tools: Iterable[str], parent_tools: Iterable[str] | None) -> list[str]:
    """What an agent may use: its role's tools, never more than `parent_tools` (what its
    opener may hand on: the Orchestrator's, `AgentRunner._caps`)."""
    wanted = set(role_tools)
    if parent_tools is not None:
        wanted &= set(parent_tools)
    return [tool for tool in ALL_TOOLS if tool in wanted]


def can_change_things(tools: Iterable[str]) -> bool:
    """Whether an agent with these tools can alter files or run commands."""
    return any(tool in tools for tool in CHANGES)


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


class Door(NamedTuple):
    """The teams the agents of a chat keep to.
    `teams` are the chat's rows, the user's or the Lead's; none means any role. With `lead`, the
    Lead decides: its picks are where it starts, not a fence. Any built-in role opens beside them,
    and before it has picked, any role does; never one only in teams the Lead may not pick."""

    teams: list[Team]
    lead: bool = False
    # While a row's recipe runs, the roles (casefolded) its opener may open now in
    # place of the teams', and where the recipe is, as its opener is told.
    step: tuple[frozenset[str], str] | None = None


def chat_teams(session: Session, conversation) -> Door:
    """The `Door` of `closed` for the agents of a conversation now.
    Its `teams_mode` "none" gives no teams; otherwise the chat's own rows, with `lead` set where
    the mode is "lead"."""
    if conversation.teams_mode == "none":
        return Door([])
    rows = [session.get_one(Team, row.team_id) for row in conversation.teams]
    return Door(rows, lead=conversation.teams_mode == "lead")


def pickable(session: Session) -> list[Team]:
    """The teams the Lead may pick itself (`lead_may_pick`), in the Agents page's order."""
    return list(
        session.scalars(
            select(Team)
            .where(Team.lead_may_pick)
            .order_by(Team.created_at, literal_column("teams.rowid"))
        )
    )


def team_roles(session: Session, team: Team) -> list[str]:
    """The names of a team's roles that are on, sorted, as spawn_agent takes them."""
    return list(
        session.scalars(
            select(Role.name)
            .join(RoleTeam, RoleTeam.role_id == Role.id)
            .where(RoleTeam.team_id == team.id, Role.enabled)
            .order_by(Role.name)
        )
    )


def stage_roles(session: Session, team: Team) -> list[tuple[str, tuple[str, ...]]]:
    """A team's stages in their order, each with the names of its roles that are on."""
    return [
        (
            stage.name,
            tuple(
                session.scalars(
                    select(Role.name)
                    .join(RoleTeam, RoleTeam.role_id == Role.id)
                    .where(RoleTeam.team_id == team.id, RoleTeam.stage_id == stage.id, Role.enabled)
                    .order_by(Role.name)
                )
            ),
        )
        for stage in team.stages
    ]


def stage_order(session: Session, team: Team) -> str:
    """The team's stages that hold a role, in order, as a team's lead with no recipe is told them.
    For example "Plan (Spec writer) → Build (Coder)"; "" with fewer than two stages, which have no
    order to say."""
    held = [f"{name} ({', '.join(roles)})" for name, roles in stage_roles(session, team) if roles]
    return " → ".join(held) if len(held) > 1 else ""


def is_judge(role: Role) -> bool:
    """The built-in Judge: KOLONİ asks it itself (`candidates_judge`); no agent opens it."""
    return role.builtin and builtin_name(role) == JUDGE


def closed(role: Role, door: Door, named: frozenset[str]) -> str | None:
    """Why no agent of `role` is opened now, in the words its opener is told; None: it may
    be. It is off, or outside the chat's teams (`chat_teams`) - unless the user names it in
    the turn's own message (`named`: `names_said`). The Lead and the Planner always may, the
    built-in Judge never (KOLONİ asks it, `candidates_judge`). While
    a recipe runs, its step's roles are the door (`Door.step`), whatever team they are in.
    Where the Lead decides, a built-in role outside its picks opens too (a role of the user's
    own keeps to them: its teams are the user's), and none only in teams it may not pick.
    shortcut: a CLI working with its own tools (Claude Code's Agent/Task) opens sub-agents of
    its own that never pass here: the chat's teams do not hold them; keep such a CLI from them
    while a chat has teams if that is met."""
    if is_judge(role):  # (before a message naming it lets it in)
        return f"the {role.name} role is asked by KOLONİ itself to compare candidates, never opened"
    if door.step is not None and role.builtin and role.name == LEAD:
        # Seen live: refused the Coder at the spec step, the Lead opened a "Lead 2" to write it.
        return f"{door.step[1]}: no Lead is opened under the Orchestrator while a recipe runs"
    if role.builtin and role.name in ALWAYS or role.name.casefold() in named:
        return None
    if not role.enabled:
        return (
            f"the {role.name} role is off: it is opened only when the user names it in "
            "their message"
        )
    if door.step is not None:
        allowed, where = door.step
        # (Seen live: refused the Coder, the Lead asked the user which role to open.)
        return (
            None
            if role.name.casefold() in allowed
            # (Seen live: a ready row's refusal had a stronger model open a role it offered none.)
            else f"{where}: the {role.name} role is not one of its roles now - none of its steps "
            "is open: open no agent for it"
            if not allowed
            else (
                f"{where}: the {role.name} role is not one of its roles now - open the step's role "
                "named there now, with spawn_agent; do not ask the user which"
            )
        )
    if (
        door.lead
        and role.teams
        and not any(team.lead_may_pick or team in door.teams for team in role.teams)
    ):
        return (
            f"the {role.name} role is only in teams the Orchestrator may not pick "
            f"({', '.join(team.name for team in role.teams)}): the user picks those in "
            "Teams for this chat (Manual)"
        )
    if (
        door.teams
        and not (door.lead and role.builtin)
        # (a team's lead is no member of it, but its - G27, live: "the Backend / API lead role is
        # in none of this chat's teams (Web app, Backend / API)")
        and not any(
            team in role.teams or (team.lead_role_id or "") == role.id for team in door.teams
        )
    ):
        return (
            f"the {role.name} role is neither in nor the lead of any of this chat's teams "
            f"({', '.join(team.name for team in door.teams)}): open one of their roles. The "
            "user changes the teams in Teams for this chat"
        )
    return None


def seed_builtin_roles(session: Session) -> None:
    """Add any built-in role that is missing; existing ones are left as the user has them -
    also a role of the user's own whose name reads as a built-in one's (`name_key`: a role is
    opened by its name, `find_role`): then that built-in is not added - but the Judge, which
    KOLONİ asks by its flag (`judge_role`), is, as "Judge (built-in)" (migration 0174's way). One
    that is added joins the ready teams that hold it, where they are still there - never a team
    of the user's own by such a name."""
    rows = session.execute(select(Role.name, Role.builtin)).all()
    # (a built-in that bears BUILT_IN is there too: never added again beside it)
    builtins = {name_key(_BUILT_IN.sub("", name)) for name, builtin in rows if builtin}
    existing = builtins | {name_key(name) for name, _builtin in rows}
    # (Migration 0093's rule: the ready teams are the first ever made, 0103's given their time.)
    first = select(func.min(Team.created_at)).scalar_subquery()
    teams = {
        team.name: team for team in session.scalars(select(Team).where(Team.created_at == first))
    }
    for name, spec in BUILTIN_ROLES.items():
        key = name_key(name)
        if key in builtins or key in existing and name != JUDGE:
            continue
        session.add(
            Role(
                name=name if key not in existing else _beside(name, existing),
                description=spec.description,
                instructions=spec.instructions,
                tools=list(spec.tools),
                kind=landing_kind(session, spec.kind),
                builtin=True,
                teams=[
                    teams[team]
                    for team, held in READY_TEAMS.items()
                    if name in held and team in teams
                ],
            )
        )
    place_in_stages(session)
    session.commit()


def _beside(name: str, taken: set[str]) -> str:
    """A built-in's name where another role reads as it (`name_key`): "Judge (built-in)", else
    "Judge (built-in 2)" ... - as `builtin_name` reads it back."""
    return next(
        one
        for n in itertools.count(1)
        if name_key(one := f"{name} (built-in{f' {n}' if n > 1 else ''})") not in taken
    )


def judge_role(session: Session) -> Role | None:
    """KOLONİ's own Judge, by its flag: never a role found by the name, which may be another's
    (`seed_builtin_roles`). None: there is none (not seeded yet)."""
    return next(
        (
            r
            for r in session.scalars(
                select(Role).where(Role.builtin).order_by(Role.created_at, Role.id)
            )
            if builtin_name(r) == JUDGE
        ),
        None,
    )


def place_in_stages(session: Session) -> None:
    """Give each role put in a team without a stage one.
    It is the stage named after the role's kind of work where the team still has it, else the
    team's first.
    shortcut: matched by the stage's name, so once the user renames "Build" to "Code" a new
    build role lands in the first stage; keep the kind a stage began as if that is felt."""
    session.flush()
    loose = session.execute(
        select(RoleTeam, Role.kind, Role.name)
        .join(Role, Role.id == RoleTeam.role_id)
        .where(RoleTeam.stage_id.is_(None))
    ).all()
    titles = dict(STAGES)
    for link, kind, name in loose:
        stages = session.get_one(Team, link.team_id).stages
        kind = "plan" if name == DATA_SCIENTIST else STAGE_OF.get(kind, kind)
        named = next((s for s in stages if s.name == titles.get(kind)), None)
        link.stage_id = (named or stages[0]).id if stages else None
    session.flush()
