"""KOLONİ's agent runner: `AgentRunner` runs each agent's turn - model steps, tools, copies,
discussions and the cards the user answers.

What is here, by module (what other code takes from them is importable from `app.agent` too):
- `__init__` (this file): the constants, `AgentRunner`, and the helpers not moved out yet.
- `ctx`: `Ctx`, a turn's transcript and watch state objects, `TERMINAL`, `announce`.
- `words`: words and limits more than one module reads.
- `cards`: card and permission helpers (`sandbox_denied`).
- `merge`: a copy's files against the project's: merge, Take in, recovery at start-up.
- `summary`: history cut to fit (summaries, compaction) and the findings read from a report.
- `<topic>_mixin`: `AgentRunner`'s methods by topic, a mixin class each (`AgentRunner` derives
  from them; each method there takes `self: "AgentRunner"`):
  - `browser_mixin`: the agent's own browser and view_image.
  - `claims_mixin`: who holds which file, and the release of claims.
  - `aside_mixin`: a finished agent's copy kept for the user.
  - `skills_mixin`: skills, and the waiting yes on a skill, an outside folder or a role.
  - `questions_mixin`: questions for the user, the Orchestrator answering for them, words at work.
  - `tiers_mixin`: providers, tiers and tokens; why a model failed, one tier up.
  - `record_mixin`: record keeping - messages, calls, how a run finishes, the next turn.
  - `slots_mixin`: who is at work - the places agents take, queued, lent and given up.
  - `memory_mixin`: the project's memory, briefings, remember / recall.
  - `limits_mixin`: budget, a turn's tokens, a role's steps and tokens.
  - `discussions_mixin`: discussions - rounds of speeches, posts, the user's word, the end.
  - `attachments_mixin`: files the user attached, files handed between agents, notes read.
  - `native_mixin`: a CLI working with its own tools, and the tests it must pass to finish.
  - `approvals_mixin`: a CLI asking leave for a tool of its own (`_approve`), `_ask_leave`.
  - `talk_mixin`: agents talking to each other, offers and hand-ons, the shared notebook.
  - `outside_mixin`: the web and MCP tools, folders outside the project.
  - `observe_mixin`: watching what changes, and putting it on record.
  - `context_mixin`: the history a step is sent, compaction and summaries, what a turn found.
  - `loop_mixin`: opening an agent, its step loop and model step, a CLI session, tool calls.
  - `spawn_mixin`: sub-agents - spawn_agent, its cards, a sub-agent's run.
  - `candidates_mixin`: a candidate of `/candidates` measured, and its evidence.
  - `chat_rows_mixin`: what the chat calls a role, and the turns that asked for candidates.
  - `rooms_mixin`: create_role, lookup and learn, a sub-agent's yes or no (no rooms are left).
  - a Reviewer's commands: `review_mixin`; at Full auto, `judge_mixin` and `risk_judge_mixin`.
  - the Orchestrator's tools: `lead_tools_mixin` (`git_tool_mixin`), `status_tool_mixin`;
    `at_work_mixin`: while its agents are at work;
    `story_branch_mixin`: a branch kept or dropped.

A test that patches a module-level name patches the module whose code reads it.
"""

import asyncio
import contextlib
import logging
import os
import re
import sys
import threading
import time
import uuid
from collections.abc import Callable, Collection
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path
from typing import Any, cast

from sqlalchemy import and_, func, literal_column, or_, select, true, update
from sqlalchemy.orm import Session

from app import git
from app.agent import candidates_plans, card_closed, lead_questions
from app.agent.approvals_mixin import LEAVE_REJECTED as LEAVE_REJECTED
from app.agent.approvals_mixin import NO_CHANGES as NO_CHANGES
from app.agent.approvals_mixin import NO_COMMANDS as NO_COMMANDS
from app.agent.approvals_mixin import ONLY_READS as ONLY_READS
from app.agent.approvals_mixin import READ_ONLY_WRITE as READ_ONLY_WRITE
from app.agent.approvals_mixin import ApprovalsMixin
from app.agent.aside_mixin import AsideMixin
from app.agent.at_work_mixin import AtWorkMixin
from app.agent.attachments_mixin import AttachmentsMixin
from app.agent.browser_mixin import BrowserMixin
from app.agent.candidates_mixin import MEASURE_TAIL as MEASURE_TAIL
from app.agent.candidates_mixin import NO_MEASURE as NO_MEASURE
from app.agent.candidates_mixin import CandidatesMixin
from app.agent.cards import UNASKED_BY_CLI as UNASKED_BY_CLI
from app.agent.cards import _handed, _links_in_copy
from app.agent.cards import _then as _then
from app.agent.cards import folders_of as folders_of
from app.agent.cards import sandbox_denied as sandbox_denied
from app.agent.chain import branch_held as branch_held
from app.agent.chat_rows_mixin import ChatRowsMixin
from app.agent.claims_mixin import ClaimsMixin
from app.agent.context_mixin import ASK_NOT_REPORT as ASK_NOT_REPORT
from app.agent.context_mixin import BRIEF_PROMPT as BRIEF_PROMPT
from app.agent.context_mixin import CHARS_PER_TOKEN as CHARS_PER_TOKEN
from app.agent.context_mixin import FINDINGS_PROMPT as FINDINGS_PROMPT
from app.agent.context_mixin import HAND_ON_PROMPT as HAND_ON_PROMPT
from app.agent.context_mixin import KEPT_ENGLISH as KEPT_ENGLISH
from app.agent.context_mixin import LANGUAGE_PROMPT as LANGUAGE_PROMPT
from app.agent.context_mixin import LEAD_DECIDED as LEAD_DECIDED
from app.agent.context_mixin import MESSAGE_PROMPT as MESSAGE_PROMPT
from app.agent.context_mixin import PROVIDERS_PROMPT as PROVIDERS_PROMPT
from app.agent.context_mixin import REPORT_ONCE as REPORT_ONCE
from app.agent.context_mixin import SUB_ANSWERED as SUB_ANSWERED
from app.agent.context_mixin import SUMMARY_MOST as SUMMARY_MOST
from app.agent.context_mixin import SUMMARY_STUCK as SUMMARY_STUCK
from app.agent.context_mixin import TEAM_PROMPT as TEAM_PROMPT
from app.agent.context_mixin import TRUST_RECORD as TRUST_RECORD
from app.agent.context_mixin import ContextMixin
from app.agent.context_mixin import _taken_from as _taken_from
from app.agent.context_mixin import git_prompt as git_prompt
from app.agent.context_mixin import shell_note as shell_note
from app.agent.ctx import (
    NO_FOLDER,
    Ctx,
    _GateRefused,
    _Hold,
    _NobodyToAsk,
    _Slow,
    _Watch,
)
from app.agent.ctx import TERMINAL as TERMINAL
from app.agent.ctx import announce as announce
from app.agent.ctx import announce_memory as announce_memory
from app.agent.discussions_mixin import DiscussionsMixin
from app.agent.judge_mixin import JudgeMixin
from app.agent.lead_tools_mixin import LeadToolsMixin
from app.agent.limits_mixin import BUDGET_NEAR as BUDGET_NEAR
from app.agent.limits_mixin import OVER_LIMIT as OVER_LIMIT
from app.agent.limits_mixin import LimitsMixin
from app.agent.living_mixin import LivingMixin
from app.agent.loop_mixin import CODEX_TOOLS_OFF as CODEX_TOOLS_OFF
from app.agent.loop_mixin import OVERFLOW as OVERFLOW
from app.agent.loop_mixin import ROLE_WINDOW_LARGER as ROLE_WINDOW_LARGER
from app.agent.loop_mixin import STARTED_AGAIN as STARTED_AGAIN
from app.agent.loop_mixin import SUMMARISED_FOR_NEXT as SUMMARISED_FOR_NEXT
from app.agent.loop_mixin import LoopMixin
from app.agent.memory_mixin import MemoryMixin
from app.agent.merge import (
    _as_branch,
    _digest_now,
    _few,
    _forget_secrets,
    _git_parts,
    _is_stale,
    _kept_as,
    _kept_branch,
    _kept_files,
    _kept_the_projects,
    _line_on_record,
    _made_in,
    _merge_file,
    _moved,
    _no_diff_no_trust,
    _prune_taken_back,
    _secret_forms,
    _secret_in,
    _show_kept,
    _shown_again,
    _text_of,
    kept_on_record,
    prune_commit_sides,
)
from app.agent.merge import _check_is_over as _check_is_over
from app.agent.merge import as_shown as as_shown
from app.agent.merge import not_as_seen as not_as_seen
from app.agent.merge import recover_copies as recover_copies
from app.agent.merge import recover_interrupted as recover_interrupted
from app.agent.merge import unchosen as unchosen
from app.agent.native_mixin import COLLABORATION_TOOLS as COLLABORATION_TOOLS
from app.agent.native_mixin import REPORT_SCHEMA as REPORT_SCHEMA
from app.agent.native_mixin import NativeMixin
from app.agent.observe_mixin import ObserveMixin
from app.agent.outside_mixin import OUTSIDE_REJECTED as OUTSIDE_REJECTED
from app.agent.outside_mixin import OutsideMixin
from app.agent.questions_mixin import LEAD_TOLD as LEAD_TOLD
from app.agent.questions_mixin import USER_TOLD as USER_TOLD
from app.agent.questions_mixin import QuestionsMixin
from app.agent.record_mixin import RecordMixin
from app.agent.review_mixin import ReviewMixin
from app.agent.risk_judge_mixin import RiskJudgeMixin
from app.agent.rooms_mixin import RoomsMixin
from app.agent.skills_mixin import SkillsMixin
from app.agent.slots_mixin import SlotsMixin
from app.agent.spawn_mixin import CLI_TEMP as CLI_TEMP
from app.agent.spawn_mixin import SpawnMixin
from app.agent.spawn_mixin import _relative as _relative
from app.agent.spawn_mixin import _said_from_here as _said_from_here
from app.agent.status_tool_mixin import StatusToolMixin
from app.agent.story_branch_mixin import StoryBranchMixin
from app.agent.summary import COMPACT_FLAG as COMPACT_FLAG
from app.agent.summary import STATE as STATE
from app.agent.summary import THEIRS as THEIRS
from app.agent.summary import TRIMMED as TRIMMED
from app.agent.summary import TRIMMED_TAIL as TRIMMED_TAIL
from app.agent.summary import _blocking, _failing_before, _findings, _handed_findings, _Summary
from app.agent.summary import _carried as _carried
from app.agent.summary import _compacted as _compacted
from app.agent.summary import _in_words as _in_words
from app.agent.summary import _lines_written_out as _lines_written_out
from app.agent.summary import _path_in_text as _path_in_text
from app.agent.summary import _Record as _Record
from app.agent.summary import _sections as _sections
from app.agent.summary import _size as _size
from app.agent.summary import _summarised as _summarised
from app.agent.summary import _theirs as _theirs
from app.agent.summary import _trim_to_budget as _trim_to_budget
from app.agent.summary import compact_at as compact_at
from app.agent.take_in_mixin import NO_BRANCH_ASK, held_name, paths_said, waiting_branch
from app.agent.take_in_ways import origin_here
from app.agent.talk_mixin import AGENT_STEERED as AGENT_STEERED
from app.agent.talk_mixin import MESSAGE_WENT as MESSAGE_WENT
from app.agent.talk_mixin import SENT_WHILE_IT_WORKS as SENT_WHILE_IT_WORKS
from app.agent.talk_mixin import TURN_ENDING as TURN_ENDING
from app.agent.talk_mixin import TalkMixin
from app.agent.tiers_mixin import TiersMixin
from app.agent.words import (
    AGENT_TERMINAL,
    CANARY_REFUSED,
    CANARY_STOPPED,
    CHANGE_REJECTED,
    NO_TRIGGER_ALLOWS,
    NOT_IN_A_COPY,
    NOT_ON_BRANCH_AGAIN,
    OPEN,
    SECRET_IN_COPY,
    SHARED_WITH_PROJECT,
)
from app.agent.words import ANSWER_PREFIX as ANSWER_PREFIX
from app.agent.words import MAX_FINDINGS as MAX_FINDINGS
from app.agent.words import MAX_WHAT as MAX_WHAT
from app.agent.words import NOT_HEARD as NOT_HEARD
from app.agent.words import STEER_UNKNOWN as STEER_UNKNOWN
from app.agent.words import STEERED as STEERED
from app.agent.words import WEB_REJECTED as WEB_REJECTED
from app.checked import ledger
from app.config import is_local
from app.db.models import (
    Agent,
    Command,
    Conversation,
    FileChange,
    Merge,
    Message,
    Project,
    Provider,
    Role,
    Run,
    ToolCall,
    now,
    project_of,
)
from app.db.settings_models import app_settings
from app.executors import executor_for
from app.executors.base import Executor
from app.extensions import mcp_client
from app.git import pr_words
from app.judge import injection, push_judge, risk_judge
from app.judge.outside_read import too_wide
from app.llm import raw
from app.llm.model_client import ModelClient, ToolCallRequest
from app.llm.model_native import Steer
from app.llm.providers import Providers
from app.memory import knowledge
from app.shapes.serialize import (
    conversation_out,
    file_change_out,
    merge_out,
    tool_call_out,
)
from app.shell import disposable
from app.shell.cards import CHECK_ON_CARD as CHECK_ON_CARD
from app.shell.command_facts import BRANCH, IN_COPY, SEARCHED, context_fact, line_facts
from app.shell.command_runner import CARRY_ON as CARRY_ON
from app.shell.command_runner import CommandRunner, port_of, refused_by_rule
from app.shell.commands import (
    CANARY,
    KILLS_BY_NAME,
    POSIX,
    POWERSHELL,
    OutputMask,
    copy_reason,
    harms,
    hide_keys,
    installs,
    plain,
    search_reason,
    sends_canary,
    spellings_of,
    with_cwd,
)
from app.shell.web_reach import web_off_reason
from app.teams import handoff
from app.teams.roles import (
    ALL_TOOLS,
    LEAD,
    LEARN,
    LOOKUP,
    READ,
    WEB,
    find_role,
    shown_name,
    tools_off,
)
from app.teams.team import Entry, only_in_project, quoted, would_run
from app.todo import topics
from app.toolbox import browser, diagram, signs, web
from app.toolbox.tools import (
    BACKLOG_TOOLS,
    BROWSER_TOOLS,
    MAX_WHY_CHARS,
    READ_TOOLS,
    SERVING_TOOLS,
    WEB_SCHEMAS,
    WRITE_TOOLS,
    AlreadyApplied,
    PlannedChange,
    ToolError,
    parse_arguments,
    plan_command,
    plan_write,
    run_read_tool,
)
from app.toolbox.tools import who_line as who_line
from app.toolbox.tools_at_work import AT_WORK_TOOLS
from app.workspace import (
    Workspace,
    WorkspaceError,
    copies,
    home_of,
    is_kept_code,
    judged_in,
    koloni,
    listed_folder,
    project_map,
    project_view,
    secret_named,
    sha256_text,
    standing_asks,
    stands_over_later_turns,
    unified_diff,
    views,
)
from app.workspace.changes import DELETED_SHA, apply_change
from app.workspace.claims import Claims, place
from app.workspace.project_view import standing as standing_files

log = logging.getLogger(__name__)
# (`_disposable`'s shell where the command is KOLONİ's own: `_own_shell` says which.)
OWN_SHELL = "own"

# A chat's title before a message names it.
NEW_CONVERSATION = "New conversation"
# The tools that send something out, where the planted test key is looked for (MCP's too, by "__").
CANARY_WATCHED = frozenset(("run_command", "run_skill_script", *WEB_SCHEMAS, *BROWSER_TOOLS))
CANARY_COMMANDS = frozenset(("run_command", "run_skill_script"))
# An agent's question while a message of the user's waits behind its turn.
USER_WROTE = (
    "The user has written to you; read their message first - their own word: {words} "
    "(It also starts a turn of its own once this one ends.)"
)
# Seen live: a Lead's ask_user offered "Take in, HEAD stays as it is" - only an answer: the
# Take in card waited on its own, and nothing was taken in.
CARD_ACTIONS = re.compile(r"\s*(take\s+(\w+\s+)?in|discard|apply|merge)\b", re.IGNORECASE)
CARD_DECIDES = (
    "Take in and Discard are the user's decision on the Take in card, whether it "
    "still waits for them or they already decided it - an answer here takes nothing "
    "in. Ask only what that card does not ask, without those options"
)
# Why a sub-agent's copy is kept when it did not finish - or, finished, where it waits on no
# branch card (`_into_project`: none in a turn that takes work in).
STOPPED_KEPT = "its agent stopped before it finished"
NOT_WAITING = "its work waits for your Take in"
# What an agent told to go on is told where its earlier work is on a card of the user's - a kept
# card: it goes on on a branch of its own (`_give_back`, `_goes_on_branch`).
KEPT_APART = (
    "\n\nYour earlier changes are not here: {files} went to the user on a card of "
    "their own, at Ready for you (it may wait there still, or be decided). Here those files are "
    "as in the project: read them before you change them."
)


def report_line(report: str | None) -> str:
    """What a report says was done, for its commit line: its first line that says
    anything and is no heading ("## Summary"), its marks off ("> **Done** - b.md" is "Done -
    b.md"); "" when none."""
    for line in (report or "").splitlines():
        if not re.match(r"\s*#", line) and (
            shown := topics.first_line(re.sub(r"\*\*(.+?)\*\*", r"\1", line).lstrip(">*- \t"))
        ):
            return shown
    return ""


HELD_BELOW = (
    "{path} is held by {name}, your sub-agent{still}: leave it to {name}, or change it "
    "once its result has come to you"
)

# What a CLI says of its context and plan goes out at most this often, the latest of it.
LIVE_SECONDS = 1.0


# Where text a tool brought in came from, in a warning's words.
WEB_WHERE = {
    "web_search": "a web search",
    **dict.fromkeys(("http_request", "read_page"), "a web request"),
    # (pages read from the web once, framed as a search's answer is)
    LOOKUP: "a lookup in its knowledge's pages",
}
# What a page in the agent's own browser says - its text, its console, its title in
# every tool's answer - scanned whole (it has no frame).
BROWSER_WHERE = dict.fromkeys(BROWSER_TOOLS, "a page in the agent's browser")
AGENT_WHERE = {"spawn_agent": "a sub-agent's report"}  # (a reply: `_message`)


def _kept_framed(ws: Workspace, name: str, args: dict, output: str) -> str:
    """What read_file or search returns of another project's code a knowledge keeps
    (`is_kept_code`) framed as data, as a fetched page is - its output, so the lines it numbers
    stay the file's."""
    path = args.get("path") if name in ("read_file", "search") else None
    try:  # (by its path in the project - in a copy, through its link: `Workspace.rel`)
        parts = ws.rel(ws.resolve(path)).split("/") if isinstance(path, str) else []
    except (WorkspaceError, ValueError, OSError):
        parts = []
    return web.framed(output, knowledge.WHAT) if is_kept_code(parts[:4]) else output


# A project's file is whoever wrote it - a cloned repository's, a downloaded one's - so
# what read_file and search return is looked at as a web page is (only what they return).
FILE_WHERE = {
    "read_file": "a file it read",
    "search": "a search of the files",
    # (what a server printed holds what any request to it carried)
    "command_output": "a running command's output",
}


# A plan turn's Lead may only read and look things up: a list of what it may
# use, not of what it may not, so a tool added later is not in it unasked.
PLAN_TOOLS = (*READ, "ask_user", "read_notes", "recall")
# What an agent of a plain chat may use: nothing that needs a folder - listed as
# PLAN_TOOLS is. Not add_skill: it reads a skill's folder from disk; nor recall, remember,
# the backlog or notify: those are a project's. A file or folder by its full path is read on
# the user's word each time (`_plain_read`).
PLAIN_READS = ("read_file", "list_dir")
PLAIN_TOOLS = (
    *WEB,
    "spawn_agent",
    "create_role",
    "ask_user",
    "message_agent",
    "discuss",
    "post_note",
    "read_notes",
    *PLAIN_READS,
)
# The chat's part, taken off at the turn's start (`execute`).
PART_GONE = (
    "KOLONİ: this chat was set to work in the project's part {part}, whose folder is "
    "gone or is a link now; it works in the whole project from this turn. Tell the "
    "user so in your answer."
)
PLAN_TURN = (
    "This turn is for a plan only. Read and search the project as much as you need, but "
    "change nothing. Answer with the plan the user will approve, edit or turn down: the "
    "steps in order, the files that will change, which role should do which part, and the "
    "risks. The work itself starts in a later turn, once the user has approved the plan."
)
# A run a trigger started (`runs.unattended`) never runs again: triggers are gone since 0.1.10,
# and no turn of the app's makes one (`_old_trigger_turn`).
OLD_TRIGGER_TURN = "a trigger's turn from before 0.1.10 does not run"
# Nor a side of a comparison (`runs.compare_id`): none is made since 0.1.12 (`_old_side_turn`).
OLD_SIDE_TURN = (
    "a side of a comparison does not run since 0.1.12: choose a side, or discard the comparison"
)
# A CLI that would plan with tools of its own that act unasked, and cannot be started with
# them off.
NO_PLAN_ON = (
    "{provider} cannot write a plan here: it works with its own tools, which write files and "
    "run commands without asking, and cannot be started with them off. Choose another model "
    "for this conversation, give a model the strongest tier, or turn Plan first off."
)
# On an ask_folder card of a CLI that works with its own tools, for a folder it would be
# handed (`_handed`): there its own Read and commands are not held as in the project.
NATIVE_FOLDER_CARD = (
    "With “Add to this chat”, {who} works there with its own tools from its next start: what "
    "it reads and runs there, secret files too, is not asked about."
)
# A secret asked for by its variable's name: what the model is told - never its value.
SECRET_NAME = re.compile(r"[A-Z_][A-Z0-9_]{0,99}")
# What changes how a program runs, or which program runs - not a secret to be given.
RUNS_BY = re.compile(
    r"PATH|PATHEXT|COMSPEC|SYSTEMROOT|WINDIR|HOME|USERPROFILE|APPDATA|LOCALAPPDATA|TEMP|TMP|"
    r"TMPDIR|SHELL|ENV|BASH_ENV|PROMPT_COMMAND|PS4|IFS|NODE_OPTIONS|NODE_PATH|PERL5OPT|"
    r"PERL5LIB|RUBYOPT|RUBYLIB|JAVA_TOOL_OPTIONS|_JAVA_OPTIONS|JDK_JAVA_OPTIONS|"
    r"(PYTHON|LD_|DYLD_|GIT_|DOCKER_|NPM_CONFIG_)\w*|\w*_PROXY",
    re.IGNORECASE,
)
SECRET_GIVEN = (
    "{name} was given: the commands run in this turn have it in their environment under that "
    "name. Its value is not shown to you; it is hidden where a command prints it as it is, "
    "and it is gone when the turn ends."
)
SECRET_DENIED = (
    "rejected: the user declined to give {name}. This is their decision, not a tool error: do "
    "not ask for it again or look for it another way. Go on without it, or ask what they "
    "would like instead."
)

# --- two agents do not change one file at a time (`app.workspace.claims`) ------------------------
# After a wait: the change is not made over what the agent waited for has left.
READ_AGAIN = (
    "conflict: {name} has finished with {path}, and the file is not as you last read "
    "it; read it again, then make your change"
)
# The same for a file the agent has not read (and that is there): nothing is said of what it read.
READ_FIRST = (
    "conflict: {name} has finished with {path}, and you have not read it as it is now; "
    "read it again, then make your change"
)
# Without a wait: whoever changed the file since it was read was done before: nobody is named.
NOT_AS_READ = "conflict: {path} is not as you last read it; read it again, then make your change"
# (A wait that would never end is not begun: `claims_mixin.NEVER_ENDS`.)

# --- each sub-agent changes files in a copy of its own (`app.workspace.copies`) -------------------
# Said once, with the result of the first change an agent makes in a copy.
IN_A_COPY = (
    "From here on you work in {whose}: your file tools and commands run there, agents "
    "outside it do not see what you change, and {taken}. {git} "
    "It is your working folder, in the project's place: your report names files by "
    "their paths relative to it. {alongside} {folders}"
)  # (the project's path named here too: agents asked which folder was the real one)
# What agents side by side leave alone (`commands.copy_reason` asks the rest).
ALONGSIDE = (
    "Other agents may work at the same time, each in a folder of its own. Change only the files "
    "your task needs. Write, move or delete nothing outside your folder: another agent's folder, "
    "the project folder, another agent's worktree or branch is not yours - say in your report what "
    "should go. Stop only processes you started; never kill programs by name (taskkill /IM, "
    "pkill, Stop-Process -Name): KOLONİ, the user's programs and other agents' runs share this "
    "machine. A server or test you start listens on a free port, never a fixed one."
)
# Its {git}: a copy has no `.git`. A branch's worktree has the user's repository - what an agent
# runs there unasked is `commands._own_git`'s list, the rest asked (`reaches_shared_git`).
NO_GIT = "git does not work in the copy."
GIT_ON_BRANCH = (
    "It is a git worktree on a branch of its own, {branch}: git status, diff, log, show, add and "
    "commit work there with a few plain options, and your commits go onto {branch}. Any other "
    "option, and what reaches the user's own repository - switching branches, stashing, reset, "
    "merge, push, config - is asked about every time."
)
# Said with it to an agent with the user's MCP servers' tools (a CLI session was told the root).
MCP_IN_A_COPY = (
    " The copy's full path is {root}: give the tools of MCP servers full paths under it, "
    "not under the project folder."
)
LINKED_IN = (
    "node_modules, .venv and venv are the project's own, shared with it and with every other "
    "agent: your file tools read there and do not write there; do not install into them, "
    "rebuild them or write in them - say in your report what to install. A command that "
    "deletes or writes there reaches the project's: such a command is asked about every time."
)
RUN_LINKED = (  # (said where they are linked in: `Copy.links`)
    " The project's dependency folders (.venv, node_modules) are linked into your folder: run "
    "them from here (.venv/Scripts/python, .venv/bin/python), never by the project's full path - "
    "a line that names the project's folder waits for the user."
)
# A copy made without links (`_links_in_copy`).
NOT_LINKED_IN = (
    "node_modules, .venv and venv are not in the copy: what needs them (a test run, a "
    "build) does not run there, and what is installed there is not taken into the "
    "project. Say in your report what would have to be run in the project itself."
)
# A copy of what git tracks (`copies.make`): what it ignores, by its top names (`Copy.left`) -
# with how it is reached where the agent has KOLONİ's read tools (`_reads_left_out`), else not.
GIT_IGNORED_OUT = (
    " Some files git ignores are not in your folder ({names}). {reach} A test or a command run "
    "here does not find them, and a new file git ignores is not taken into the project: say in "
    "your report what would have to be run in the project itself."
)
GIT_IGNORED_READ = (
    "Read them in the project by their full paths, under {project}, with "
    "read_file, list_dir or search."
)
GIT_IGNORED_UNREACHED = "You cannot reach them from here."
# A copy of one part (`Copy.part`): the project's other folders, by their names
# (`Copy.left`), read as the files git ignores are; and a path of theirs named in the copy.
PART_OUT = (
    " This copy holds only your part \"{part}\" and the project root's own files: the project's "
    "other folders are not in it ({names}){ignored}. {reach} Nothing there is changed from here: "
    "say in your report what it needs. Do not run installs at the project root from this copy "
    "(npm, pnpm, yarn, uv, poetry): the other parts are missing here."
)
MOST_LEFT = 5
# (A copy no turn takes in from a branch card - none is made since K3b-2: its work is kept whole on
# a card for the user's click, `_into_project`.)
TAKEN_LATER = "the changes wait on a card for the user when {when} work is over"
BRANCH_WAITS = "the changes are committed on {branch} and wait on a card until they are taken in"
KEPT = (
    "{name}'s working copy could not be gone through ({why}): what the user was shown "
    "of it and took is in the project; whatever else it holds is not, and is kept in "
    "{folder} for the user to look at"
)
# A line's work on a git branch of its own (`_commit_line`, `_merge_asks`).
BRANCH_THEIRS = (
    "not taken: the project has its own file there, which git leaves out - the "
    "merge would write over it"
)
BRANCH_SECRET = (
    "{files} on the branch holds a secret KOLONİ knows: not merged - take it off "
    "the branch first, or Discard, which deletes the branch"
)
BRANCH_SPECIAL = (
    "{files}: the branch changes how git reads the project (.gitignore, "
    ".gitattributes, .gitmodules), or holds a link or a submodule - look before "
    "you merge; links come in as plain files"
)
# A branch that began from the user's folder as it was (`git.agents_share`): its agents changed
# what the user had not committed then - the merge, or a pull request, waits for their commit.
BRANCH_ON_YOURS = (
    "the agent changed {files} where you had changes not committed when it began: "
    "commit yours, then Merge - nothing is merged or sent over them"
)
# ... and where its work changes what the user had not committed when it began - committed since:
# never merged unasked (an agent that took the snapshot off its branch would take that back) - but
# where KOLONİ's record says it was the chat Orchestrator's own: take_in lets that go, and says so
# (`waiting.lead_look`, `MERGED_OVER`).
BRANCH_OVER_YOURS = (
    "{files}: the agent changed what you had not committed when it began - look "
    "at what Merge brings into them before you merge"
)
# What stands in a branch's way is another agent's Take in, in the folder, not committed.
TAKEN_IN_FIRST = (
    "{files}: {name}'s Take in is in your folder, not committed - commit it with git first, then "
    "Merge"
)
# How many of a project's latest Take in cards are looked at for that (`_taken_in`).
# shortcut: an older one is not named, only its files under "in the way"; look further if missed.
MOST_TAKEN_IN = 20
# What of the user's a branch's snapshot left out (`git._snapshot`): said quietly on its card.
NOT_IN_BRANCH = (
    "Not in its branch: {count} of your files ({files}) - a secret by its name, or through a link"
)
NAMED_LEFT = 3
# A branch that began from the user's last commit, and why.
FROM_HEAD = (
    "{branch} started from your last commit, not your folder as it was: {why}. Your "
    "uncommitted changes were not in it."
)
# A go-on's branch brought up to date where it clashed, for its agent to put together
# (`_bring_up`); the branch kept after its merge (`_keep_branch`); a pull request in place of the
# merge (`_pull_request`).
RESOLVE_WORDS = (
    "KOLONİ merged {into} into your branch {branch}, in your working copy, to bring in what "
    "changed there since you started. These files changed on both sides and now hold git's "
    "conflict marks (<<<<<<<, =======, >>>>>>>): {files}. Put each together - keep what both "
    "sides meant - and take every mark out. KOLONİ commits them when you are done: do not run "
    "git. Say in a sentence what you did."
)
BRANCH_KEPT_TOLD = "The branch {branch} is kept, as you asked"
# ...after take_in's pull request, which keeps it unasked (origin holds one squash commit of it).
BRANCH_KEPT_HERE = "The branch {branch} is kept here"
BRANCH_NOT_KEPT = (
    "The branch {branch} was not kept: one of its agents' commits holds a secret KOLONİ knows - "
    "or could not be read to tell"
)
BRANCH_UNKNOWN = "The branch {branch} was not kept: what it was made from is not known"
# (its body: `pr_words.team_pr_body`)
# (`push_judge.config_digest`: every scope git reads - system, global, the repository's, a
# worktree's, includes - not .git/config alone)
PR_CONFIG = (
    "git's settings for this project (.git/config, or a wider file git reads) changed since this "
    "work began - a push runs what they name (an address, a credential helper, an ssh command): "
    "the user looks at them and opens the pull request from its card"
)
# ... where no digest of them as the work began is on record (an older card, git gave none then).
PR_CONFIG_UNKNOWN = (
    "KOLONİ has no record of git's settings for this project (.git/config, or a wider file git "
    "reads) as they were when this work began, so it cannot say they are unchanged - a push runs "
    "what they name (an address, a credential helper, an ssh command): the user looks at them and "
    "opens the pull request from its card"
)
PR_NAMED_SECRET = "{files}: named as a secret - it goes to GitHub only on your click"
# ... and where the user holds commits origin does not, or a stash: what an agent copied of them
# into a commit of its own (a squash, a pick, an amend) its history does not show - always asked.
PR_UNPUSHED = (  # ("GitHub" only where origin is GitHub's - `pr_words.origin_name`)
    "you have {commits} not on {where} yet: before a push, check its files are the agent's work"
)
# ...on the card where take_in's look said it, which reads no origin (`_pr_asks`'s `here`)...
PR_FETCHED_NOTE = " (as this repository last fetched origin)"
# ...and to take_in itself: the reason, then the way out last - G72 (live, 0.2.1): "fetch first"
# alone sent a model off to fetch, and the reason never reached the user; with the fetch last a
# model fetched, asked again and told the user only "it waits" (`WAITS` ends on the way out).
PR_AS_FETCHED = (
    "the user has {commits} not on {where} yet, and an agent's commit may carry some of them. "
    "That is as this repository last fetched origin: only if you judge that fetch may be old, "
    "fetch with the git tool and call take_in again. Else the user can push them first, "
    "or press Open pull request on its card, which shows its files"
)
# ... said with its commits where another worktree of the user's holds one (`git.unpushed_places`):
# by its folder, and one deleted by hand is still git's until it is pruned.
PR_HELD_IN = "in your worktree {folder}"
PR_HELD_GONE = (
    "in your worktree {folder}, a folder that is gone: `git worktree prune` lets git drop it"
)
# ... and where the branch began from the user's folder with work not committed (its snapshot): an
# agent's copy of a file of it, under another name, is its own work to git.
# ...or where origin did not answer what it holds: nothing of that could be looked at.
PR_NO_ORIGIN = (
    "origin did not answer, so KOLONİ could not check what it holds ({why}): before a pull "
    "request, check its files are the agent's work"
)
PR_SNAPSHOT = (
    "it began from your folder with work not committed: before a pull request, check "
    "its files are the agent's work"
)
# A commit message is proposed as one line of at most this many characters.
COMMIT_LINE = 72


@dataclass
class _LeadTurn:
    """What the parts of `execute` share. `cid` and `idle` are read by its `except` and
    `finally` as far as the turn got; the rest is set before its lead is opened."""

    cid: str | None = None
    # Set once the turn has let go of everything: its lead's summary after it starts then.
    idle: asyncio.Event | None = None
    root: str | None = field(init=False)
    lead_tools: list[str] = field(init=False)
    planning: bool = field(init=False)
    todo_turn: bool = field(init=False)
    provider: Provider = field(init=False)
    strongest: tuple[Entry, str] | None = field(init=False)
    model: ModelClient = field(init=False)
    # The sub-agents CLI openers did not wait for, stopped before its copies go (`_saved`).
    later: list[tuple] = field(default_factory=list)


def _sends_again(t: _LeadTurn) -> bool:
    """Whether the user watches this turn and could send its message again: a chat's own turn
    on their message - not a plan or a To-do task's turn. Only such a turn is
    started again by itself after a refusal for its size (`_loop_again`), or summarised for the
    next after one."""
    return not (t.planning or t.todo_turn)


def _summary_after(t: _LeadTurn, status: str, refused: bool) -> bool | None:
    """Whether a turn's lead is looked at for a summary after it (`_idle_after`): False past
    the threshold, after one that completed; True whatever its size, after one refused for
    its size - the next, sent the same history, would be refused the same way. None: not at
    all - a plan; a turn that failed for another reason or was stopped; nor after a refusal in
    a To-do task's turn: nobody is there to send the message again."""
    if t.planning:
        return None
    if status == "completed":
        return False
    return True if status == "failed" and refused and _sends_again(t) else None


def _project_key(project: Path | str) -> str:
    """A project's folder as one key, however it was spelt: a copy's `project` is resolved, a
    turn's folder may not be (macOS's /var is /private/var)."""
    return os.path.normcase(str(Path(project).resolve()))


class AgentRunner(
    RoomsMixin,
    SpawnMixin,
    LoopMixin,
    ContextMixin,
    ObserveMixin,
    OutsideMixin,
    TalkMixin,
    ApprovalsMixin,
    NativeMixin,
    AttachmentsMixin,
    DiscussionsMixin,
    LimitsMixin,
    MemoryMixin,
    SlotsMixin,
    RecordMixin,
    TiersMixin,
    QuestionsMixin,
    SkillsMixin,
    AsideMixin,
    ClaimsMixin,
    BrowserMixin,
    JudgeMixin,
    RiskJudgeMixin,
    ReviewMixin,
    StoryBranchMixin,
    StatusToolMixin,
    AtWorkMixin,
    LeadToolsMixin,
    CandidatesMixin,
    ChatRowsMixin,
    LivingMixin,
):
    """Runs one turn (a Run) per asyncio task: its lead agent and any sub-agents."""

    def __init__(
        self,
        settings,
        session_factory,
        bus,
        providers: Providers,
        executors: Callable[[Project], Executor] | None = None,
    ):
        self.settings = settings
        project_view.RUNTIME = settings.runtime_root  # (not walked for standing files)
        # (Old copies go - off the way of the start.)
        threading.Thread(
            target=_prune_taken_back, args=(settings.runtime_root,), daemon=True
        ).start()
        self._factory = session_factory
        with session_factory() as session:
            prune_commit_sides(settings.runtime_root, session)
        self.bus = bus
        self.providers = providers
        self._tasks: dict[str, asyncio.Task] = {}
        # Project folder -> held while the git map switches its branch; a turn of it
        # waits for it before it starts (`_attempt`).
        self._switching: dict[str, asyncio.Lock] = {}
        # message id -> (conversation id, text so far) for messages still streaming
        self._live: dict[str, tuple[str, str]] = {}
        # Agent id -> (conversation id, what its CLI last said of its context and plan),
        # while it works; kept nowhere else. And the agents whose latest is about to go out.
        self._cli_live: dict[str, tuple[str, dict]] = {}
        self._live_due: dict[str, asyncio.TimerHandle] = {}
        # file change id -> future resolved with "approve" or "reject"; and the id of a
        # web search or request that was asked about -> "once", "always" or "reject"
        self._decisions: dict[str, asyncio.Future[str]] = {}
        # What goes out in a minute, for each conversation: searches, and requests.
        self._searches, self._requests = web.Rate(10), web.Rate(30)
        # And what is shown on the user's desktop in a minute - one at a time (`_tell_done`).
        self._toasts, self._toast_turn = web.Rate(6), asyncio.Lock()
        # Conversation -> who waits for the user, and on what, till its notice
        self._users_awaited: dict[str, list[tuple[str, bool, asyncio.Future]]] = {}
        # proposed agent id -> future resolved with "approve" or "reject"
        self._spawn_decisions: dict[str, asyncio.Future[str]] = {}
        # PAID_SWITCH: (turn, provider id) -> the user's word on a move onto it; and a proposed
        # agent whose card asks it -> that pair, and whether nothing else asked the card - till
        # its word comes (`_paid_heard`).
        self._paid_word: dict[tuple[str, str], bool] = {}
        self._paid_asked: dict[str, tuple[tuple[str, str], bool]] = {}
        # (turn, expert's folder) learned in that turn on a model paid per token: once a turn.
        self._learned_now: set[tuple[str, str]] = set()
        # add_skill tool call id -> (conversation id, proposed skill, decision future)
        self._skill_requests: dict[str, tuple[str, dict, asyncio.Future[str]]] = {}
        # tool call id -> future resolved with "once", "folder" or "reject": a path
        # outside the project and the folders it also works in
        self._outside_asks: dict[str, asyncio.Future[str]] = {}
        # tool call id -> (run id, variable's name, future resolved with "given" or "reject"):
        # an ask_secret card
        self._secret_asks: dict[str, tuple[str, str, asyncio.Future[str]]] = {}
        # run id -> {name: value} given on those cards: in memory only, until the turn ends.
        self._secrets_given: dict[str, dict[str, str]] = {}
        # run id -> its planted test key, where the app plants one: as a given secret is.
        self._canaries: dict[str, str] = {}
        # agent id -> {folder: "read" or "write"} given on an ask_folder card "This time":
        # that agent's only, never the chat's, until its turn ends.
        self._lent: dict[str, dict[str, str]] = {}
        # question id -> future resolved with the user's answer
        self._answers: dict[str, asyncio.Future[str]] = {}
        # conversation id -> how many of its agents are working with tools of their own
        self._native: dict[str, int] = {}
        # agent id -> its context, for the agents of the turns now running
        self._ctxs: dict[str, Ctx] = {}
        # run id -> the places for agents at work at the same time; who holds one
        self._slots: dict[str, asyncio.Semaphore] = {}
        self._placed: set[str] = set()
        # The agents waiting for room, in the order they came: their project, or their
        # provider, has as many at work as the user lets it (`max_agents`, `max_running`).
        self._line_up: list[tuple[Ctx, asyncio.Future[None]]] = []
        # agent id -> how many words of the user's (a decision, an answer) it waits for
        self._asks: dict[str, int] = {}
        # agent id -> how many others (sub-agents, a reply) it is waiting for
        self._out: dict[str, int] = {}
        # The agents that gave their place up for a wait and are owed one when they
        # wait for nothing any more; and, by agent, the lock under which that place is
        # taken back (`_settle`): two calls of one agent never take one each.
        self._away: set[str] = set()
        self._settling: dict[str, asyncio.Lock] = {}
        # Set while the line is to be looked at again: the limits could not be read.
        self._look_again: asyncio.TimerHandle | None = None
        # run id -> how many decisions the user still owes it
        self._asking: dict[str, int] = {}
        # agent id -> held while it takes a turn on another agent's message
        self._turns: dict[str, asyncio.Lock] = {}
        # The agents taking such a turn now (`_reply_turn`): a card of theirs is that turn's,
        # whose lock its sender holds.
        self._in_reply: set[str] = set()
        # agent id -> what it was (waiting, completed, failed) before it began to answer
        self._answering: dict[str, str] = {}
        # Why an agent's turn could not start, in words for another agent (the record
        # keeps the words for the user); and the agents whose model name on record
        # is one their CLI reported itself.
        self._for_agents: dict[str, str] = {}
        self._reported: set[str] = set()
        # sub-agent id -> the levels its model said it takes (`_run_child`), for a sub-agent
        # asked a level (`_spawn`); None until its model was asked.
        self._took: dict[str, tuple[str, ...] | None] = {}
        # Sub-agents on KOLONİ's level for Auto, said at their first step (`_effort_sent`).
        self._auto_effort: set[str] = set()
        # agent id -> why its model just failed, as its provider said, and when that
        # limit resets: put on its record with the error it belongs to (`_set_agent`).
        self._failed: dict[str, tuple[str, str, datetime | None]] = {}
        # (conversation id, copy owner or None: the project) -> held by the one agent working
        # with tools of its own there (`_native_place`), and the watches kept on such agents
        self._native_turn: dict[tuple[str, str | None], asyncio.Lock] = {}
        # discussion id -> set when the user ends it; whether the user has spoken in the
        # round now going on; and the tokens its speeches' models have reported. All
        # three exist only while the discussion runs.
        self._ending: dict[str, asyncio.Event] = {}
        self._user_spoke: dict[str, bool] = {}
        self._spent_in: dict[str, int] = {}
        # message id -> run id, for the notes left for agents at work in running turns
        self._notes: dict[str, str] = {}
        # agent id -> what the project's memory added to its instructions when it took
        # its first step ("" for nothing): the same for as long as the agent works
        self._briefed: dict[str, str] = {}
        # agent id -> the ended agents whose work that briefing carried
        self._handed_from: dict[str, list[str]] = {}
        # lead's id -> what it is told of the conversation it takes over, made at its
        # first step ("" for nothing): the same for the whole turn
        self._handed: dict[str, str] = {}
        # agent id -> what becomes of each picture of the request about to be made, put on
        # its card once it is known whether its model was reached (`_reached`)
        self._showing: dict[str, dict[str, str]] = {}
        # Call id -> the picture (mime, bytes) a session's call hands its CLI in its
        # MCP result (`_session_loop`), from `_view_image` and `_shot`.
        self._in_result: dict[str, tuple[str, bytes]] = {}
        # Agent id -> its headless browser, from its first browser tool to its end.
        self._browsers: dict[str, browser.Browser] = {}
        self._browser_closing: set[asyncio.Task] = set()
        # agent id -> what its history was summarised to (`_compact`): applied to what it
        # is sent at every step from then on (`_history`); the record is not changed.
        self._summaries: dict[str, _Summary] = {}
        # lead's id -> its older part being summarised after its turn (`_compact_idle`),
        # while that is under way: the next turn's lead waits for it (`_after_idle`).
        self._idle: dict[str, asyncio.Future] = {}
        # The agents whose model is writing a summary of them at a step right now (`_compact`):
        # a correction of theirs meanwhile would be written over (`compacting`).
        self._summarising: set[str] = set()
        # The agents woken after their answer to read what came, told at their next step
        # to give that answer whole again (`ANSWER_AGAIN`)
        self._answer_again: set[str] = set()
        # the agents told KOLONİ's budget is nearly spent (`_near_budget`)
        self._budget_told: set[str] = set()
        # project id -> when its month was last added up for that, and what it then said
        self._budget_read: dict[str, tuple[float, str]] = {}
        # agent id -> what was counted of its own tool calls in its turn (`app.toolbox.signs`),
        # and, in a turn nobody watches, why its work is to end once the calls of the
        # step it is at have run (a CLI's: at once)
        self._counts: dict[str, signs.Counts] = {}
        # and of the commands a CLI ran with its own tools, apart: they never stop it
        self._own_counts: dict[str, signs.Counts] = {}
        self._stuck: dict[str, str] = {}
        # The Orchestrator's call its loop guard stopped it at (`_counted`, `_circled`).
        self._circling: dict[str, str] = {}
        # ...and the Orchestrators told once to try another way (`_circling_goes_on`), and
        # those it ended (`_loop_steps` returns at once)
        self._circling_told: set[str] = set()
        self._guard_ended: set[str] = set()
        # the leads started again from a summary after a refusal for their size, once each
        # (`_summarised_again`)
        self._started_again: set[str] = set()
        # ...and those whose turn ended refused for its size (`loop_mixin.refused_for_size`)
        self._refused_size: set[str] = set()
        # agent id -> when a CLI's text or own tool last put its time on record
        self._touched: dict[str, float] = {}
        # run id -> the record its lead is given (`app.teams.record`): made at its first step
        self._measured: dict[str, str] = {}
        # Whether a turn's agents are told whose tests are whose (`_checks_told`): once a turn.
        self._checks_said: dict[str, frozenset[str]] = {}
        # (run id, whose work: None for the whole turn) -> what a turn that is over did
        # (`ledger.of_turn`): made once, so every later step is given the same words; the
        # LEDGERS_KEPT newest made (one that went is made again, from the same rows).
        self._ledgers: dict[tuple[str, frozenset[str] | None], str | None] = {}
        # run id -> the project's git as the turn began (`git.where`), the CLI agents that
        # ran in it (agent id -> provider) and what they said with report_git.
        # shortcut: in memory - a restart in mid-turn loses them and says nothing of that turn.
        self._git_at: dict[str, dict | None] = {}
        # run id -> the making of the project's map as the turn began (`project_map`), and its
        # brief as the Lead's first step found it (`_map_told`).
        self._map_tasks: dict[str, asyncio.Task] = {}
        self._maps: dict[str, str | None] = {}
        self._noted_said: dict[str, str] = {}  # (`_noted_told`, once a turn)
        self._git_clis: dict[str, dict[str, str]] = {}
        self._git_said: dict[str, list[tuple[str, dict]]] = {}
        # agent id -> the facts in that briefing which, as far as it has been told, still
        # stand: looked at again before each of its steps
        self._given: dict[str, list[str]] = {}
        # agent id -> the records `recall` showed it, each with how its source stood
        # then: watched the same way, for as long as the agent works
        self._looked_up: dict[str, dict[str, str]] = {}
        # agent id -> what of its map's pages its task is about: found once, at
        # its first step - its task does not change, and its brief stays the same for the cache
        self._about: dict[str, str] = {}
        self._watches: dict[str, list[_Watch]] = {}
        # ...and those taken out of it, still at their last look (`_native_work_last_look`).
        self._last_looks: list[_Watch] = []
        # run id -> git's hooks and config (`_git_parts`) when an agent first worked in its
        # project in that turn: a new branch's `Copy.config_at` ("all"), what a pull request's push
        # asks where its config changed.
        # shortcut: one small entry per turn, never dropped; and none after a restart (that
        # turn's commit then asks nothing); keep it on the run if that matters.
        self._git_at_start: dict[str, dict[str, str]] = {}
        # run id -> the turns stopped for going over their budget, with the reason (a number:
        # the limit on tokens it went over - `_why_over` says it in words when the
        # turn has ended)
        self._over: dict[str, str | int] = {}
        # Who holds which file, for every project: an agent about to change a file takes
        # it and keeps it until its work is over; another waits for it (`app.workspace.claims`).
        self.claims = Claims()
        # agent id -> the files it has seen (read, or written itself), each as a digest
        # of what it held then: what a whole write, and any change made after a wait, is
        # checked against
        self._seen: dict[str, dict[tuple[str, str], str | None]] = {}
        # agent id -> how many files it is waiting for (one, but for a CLI that asks
        # for two things at once)
        self._held_up: dict[str, int] = {}
        # project folder -> the claims its conversations were last told of
        self._claims_told: dict[str, list[dict]] = {}
        # ...and who waited for which of them then
        self._waits_told: dict[str, list[tuple[str, str]]] = {}
        # agent id -> the working copy that agent, and the agents it opens, change
        # files in (`app.workspace.copies`); None for a project too big to copy. There from the
        # first change one of them makes until the copy is taken into the project.
        self._copies: dict[str, copies.Copy | None] = {}
        # Owner -> the copy kept for the user when its agent stopped unfinished, given
        # back if the agent goes on in the same turn while its card is still undecided.
        self._kept_live: dict[str, tuple[copies.Copy, str]] = {}
        # ... and, where it could not be given back, the paths of its card: told once.
        self._kept_apart: dict[str, list[str]] = {}
        # ... and the owners whose copy was given back: Stop keeps it for the user again.
        self._given_back: set[str] = set()
        self._copying: dict[str, asyncio.Lock] = {}
        # Agent id -> the short name of the git branch its copy is to be on (the
        # Orchestrator's `on_branch`) - or the whole name of the one it stopped on, `koloni/x`, to
        # go on there (`_branch_again`), with what its record holds of that branch ("branch",
        # "start", "tip"; "at": its last message, where it is told if not); project folder -> its
        # merges, one at a time (two agents finish at once).
        self._on_branch: dict[str, str] = {}
        self._left_on: dict[str, dict] = {}
        self._merging_in: dict[str, asyncio.Lock] = {}
        # The branches the user kept after their merge (`_drop_branch`).
        self._keep_branches: set[str] = set()
        # The agents on record as working in the copy of an agent above them; and the
        # agents that have been told they work in a copy.
        self._below_in_copy: set[str] = set()
        self._told_copy: set[str] = set()
        # The copies waiting for their commands to be gone before they are deleted.
        self._removing: set[asyncio.Future] = set()
        # By turn, its copies' work being saved on a Stop (`_stopped_in_copy`, `_saved`).
        self._saving: dict[str, set[asyncio.Future]] = {}
        # The kept copies (by merge id) a decision is being carried out on right now.
        self._deciding: set[str] = set()
        # merge id -> the wait of a live card on the user's word (`card_closed`). shortcut: since
        # K3b-2 no card is waited on (a turn's card is a kept one): always empty; it goes with
        # `card_closed`'s waits.
        self._merge_decisions: dict[str, asyncio.Future[str]] = {}
        # The clock a turn's minutes are counted by: the event loop's `call_later`,
        # unless another is put here (a test holds the clock instead of waiting).
        self.call_later: Callable[..., asyncio.TimerHandle] | None = None
        # (agent id, MCP server id) -> that agent's own process of that server, from its
        # first allowed call of one of the server's tools until its work is over.
        self._servers: dict[tuple[str, str], mcp_client.Client] = {}
        # Run id -> server id -> one start card of that MCP server at a time in that
        # turn, and the user's answers there - (what it runs from a project, as answered,
        # and whether to start it): no second card for the same answer.
        self._mcp_asking: dict[str, dict[str, asyncio.Lock]] = {}
        self._mcp_said: dict[str, dict[str, tuple[dict, bool]]] = {}
        # The turns on a task's words (`Run.task_id`) - its chat's in all but two things: it ends
        # where nothing moves (`_arm_todo_deadline`), and nobody waits for its answer
        # (`_answer_waits`).
        self._todo_turns: set[str] = set()
        # run -> (agent, question, options) -> how often it was asked, and its answer.
        self._asked_again: dict[str, dict[tuple[str, str, tuple[str, ...]], tuple[int, str]]] = {}
        # Full auto's judge: run -> a line's key -> its record or "approved"; -> why it stood aside
        self._risk_cache: dict[str, dict[tuple, dict | str]] = {}
        # A run_command call's facts `_outside` found (a folder it runs in or names), by call id,
        # for its gate (`_command_call`).
        self._command_facts: dict[str, list[tuple[str, str]]] = {}
        self._away_timers: dict[str, asyncio.TimerHandle] = {}
        # run id -> when a turn nobody watches ends where nothing moved (`_progress`)
        self._progress_timers: dict[str, asyncio.TimerHandle] = {}
        self._agent_clocks: dict[str, asyncio.TimerHandle] = {}  # (`_agent_moved`)
        # ...and when an agent below its Orchestrator last moved something of its work (`_counted`)
        self._worked_below: dict[str, datetime] = {}
        # run id -> a watched turn's Orchestrator whose model is asked (`_slow`)
        self._slow_turns: dict[str, _Slow] = {}
        self._at_work_init()
        self._living_init()
        # The Reviewers that look where the work is, no copy of their own (`_looks_in_place`).
        self._review_commands: set[str] = set()
        # What a chat candidate's measure gave (`chat_candidates.measured`), till its order is said;
        # and its copy as it was once it began: what it changed since (`_evidence`).
        self._scored: dict[str, dict] = {}
        self._seeded: dict[str, tuple[dict, dict]] = {}
        # A spawn call of a reply's several -> the reply's calls not opened yet, and
        # the event their agents start on (`_run_tools`, `_arrive`). (Not `_opening`, below.)
        self._at_once: dict[str, tuple[set[str], asyncio.Event]] = {}
        # The report each agent last handed back in REPORT_SCHEMA, valid (`_found`).
        self._schema_reports: dict[str, dict] = {}
        # The agents stopped with their helpers (`_halt`: Stop on one, say): each stops at its next
        # step, saying why.
        self._halted: set[str] = set()
        self._halt_why: dict[str, str] = {}
        # An agent told this turn that Codex's own tools are off (`CODEX_TOOLS_OFF`) -> its
        # steps in a row since that tried them and asked for none of KOLONİ's.
        self._codex_tries: dict[str, int] = {}
        self._nudges: dict[str, list[tuple[str | None, str]]] = {}
        # agent id -> the agents `discuss` refused it to while it was at work.
        self._discuss_later: dict[str, set[str]] = {}
        # An agent at work in its CLI's own turn -> its run's steer (`delivery`); and
        # words for one in a CLI session, with its next KOLONİ tool result (`steer`).
        self._doors: dict[str, Steer] = {}
        self._heard_later: dict[str, list[str]] = {}
        # agent id -> the user's queued messages it was handed instead of asking
        self._read_first: dict[str, set[str]] = {}
        # The agents a `steer` is on its way to (one at a time).
        self._changing: set[str] = set()
        # An agent -> the answers it did not wait for, and those it was handed to read in a step
        # more; a turn -> those whose asker ended first, the Orchestrator's at its end
        # (`answers_out`).
        self._answers_out: dict[str, list[asyncio.Future]] = {}
        self._answers_read: dict[str, list[tuple[str, str, str]]] = {}
        self._asks_late: dict[str, list[asyncio.Future]] = {}
        # A CLI's spawn_agent over MCP -> what it is answered at once (`_run_from_cli`); a
        # turn -> its openers and the work of each such call, stopped with them (`_end_later`).
        self._opening: dict[str, asyncio.Future[str]] = {}
        # ...the CLI's own spawn_agent calls (not the leads opened beside them), True for one whose
        # agent works in the Orchestrator's own place, both CLIs with tools of their own: waited for
        # till a question comes (`lead_questions.opening`, `one_place`).
        self._one_place: dict[str, bool] = {}
        self._slot_lent: set[str] = set()  # (`_lend_slot`)
        # (project as it resolves, path) -> the digest of what KOLONİ wrote there for an agent
        # (None: removed), until it is seen to hold anything else (`_seen_by_watchers`) or no
        # native agent there is left to look; and how many such agents look there now.
        self._wrote_for: dict[tuple[str, str], str | None] = {}
        self._native_in: dict[str, int] = {}  # (`_native_looks`)
        # Sub-agents whose opener went on beside them (`_see_through`), until the turn's end.
        self._went_on: set[str] = set()
        # The agents the Orchestrator waits for now in a call no question lets go of (a reply turn
        # of a CLI's, a spawn in an answer's call: `lead_questions.hears`); a sub-agent's question
        # with the Orchestrator, by its asker (`lead_questions`).
        self._waited_on: set[str] = set()
        self._to_lead: dict[str, lead_questions._Asked] = {}
        self._later_work: dict[str, list[tuple[str, str, str, asyncio.Future]]] = {}
        self._noting: set[asyncio.Future] = set()  # the Scout's proposals (`_propose_tasks`)
        self._telling: set[asyncio.Future] = set()  # what an agent is told unawaited
        # The turns whose Lead gave its last answer: no agent is opened in them after.
        self._answered: set[str] = set()
        # A turn -> a role refused on a model closed to agents -> what the user is told,
        # at the turn's end, where no agent of that role was opened after all.
        self._closed_said: dict[str, dict[str, str]] = {}
        self._closing = False
        self.commands = CommandRunner(
            session_factory, bus, executors or executor_for, self._update_run
        )
        self.commands.closed_ports = self._closed_ports
        self.commands.secrets = lambda run_id: {
            **self._secrets_given.get(run_id, {}),
            **self._planted(run_id),
        }

    # --- lifecycle -----------------------------------------------------------

    def start(self, run_id: str) -> asyncio.Task:
        task = asyncio.create_task(self.execute(run_id), name=f"run-{run_id}")
        self._tasks[run_id] = task
        task.add_done_callback(lambda _: self._tasks.pop(run_id, None))
        return task

    def switching(self, root: str) -> asyncio.Lock:
        """The lock a branch switch of the project in `root` holds (`_switching`)."""
        return self._switching.setdefault(os.path.normcase(root), asyncio.Lock())

    def is_active(self, run_id: str) -> bool:
        return run_id in self._tasks

    def cancel(self, run_id: str) -> bool:
        task = self._tasks.get(run_id)
        if task is None:
            return False
        task.cancel()
        return True

    async def wait(self, run_id: str) -> None:
        task = self._tasks.get(run_id)
        if task:
            await asyncio.gather(task, return_exceptions=True)

    async def shutdown(self) -> None:
        # From here on nothing new starts; runs cut short are recorded as interrupted.
        self._closing = True
        if self._look_again is not None:
            self._look_again.cancel()
        tasks = [
            *self._tasks.values(),
            *self._idle.values(),
            *self._noting,
            *self._telling,
            *(one[3] for every in self._later_work.values() for one in every),
            *self._run_ending,
        ]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await self.commands.shutdown()
        await asyncio.gather(
            *(one.close() for one in self._browsers.values()),
            *self._browser_closing,
            return_exceptions=True,
        )
        self._browsers.clear()

    def _closed_ports(self) -> set[int]:
        """The ports no preview is opened on: KOLONİ's own, and every model server's on this
        machine - an API's out there is no port of loopback's (counted, its 443 would close
        every https site to the browser)."""
        with self._factory() as session:
            urls = [self.settings.model_base_url, *session.scalars(select(Provider.base_url))]
        return {self.settings.port} | {
            port for url in urls if is_local(url) and (port := port_of(url))
        }

    def pending_skills(self, conversation_id: str) -> list[dict]:
        """Skills agents of this conversation asked to add and nobody decided yet."""
        return [skill for cid, skill, _ in self._skill_requests.values() if cid == conversation_id]

    def live_messages(self, conversation_id: str) -> dict[str, str]:
        return {mid: text for mid, (cid, text) in self._live.items() if cid == conversation_id}

    def live_agents(self, conversation_id: str) -> list[dict]:
        """What the CLIs of its agents at work last said of their context and plan."""
        return [dict(shown) for cid, shown in self._cli_live.values() if cid == conversation_id]

    def _show_live(self, ctx: "Ctx", item: dict) -> None:
        """What its CLI says of its context or plan, kept as the latest, and sent once
        LIVE_SECONDS after the first of it: whatever more comes meanwhile goes in that one."""
        _cid, shown = self._cli_live.setdefault(
            ctx.agent_id, (ctx.cid, {"agent_id": ctx.agent_id, "context": None, "plan": None})
        )
        shown.update({key: item[key] for key in ("context", "plan") if key in item})
        if ctx.agent_id not in self._live_due:
            self._live_due[ctx.agent_id] = asyncio.get_running_loop().call_later(
                LIVE_SECONDS, self._send_live, ctx.agent_id
            )

    def _send_live(self, agent_id: str) -> None:
        self._live_due.pop(agent_id, None)
        if agent_id in self._cli_live:
            cid, shown = self._cli_live[agent_id]
            self.bus.emit_transient(cid, "agent.live", dict(shown))

    def _end_live(self, ctx: "Ctx") -> None:
        """Its CLI has ended: what it said live is shown no longer."""
        # shortcut: on no record - a finished agent's last fill and plan are gone; keep them
        # on its record if they are missed afterwards.
        due = self._live_due.pop(ctx.agent_id, None)
        if due is not None:
            due.cancel()
        if self._cli_live.pop(ctx.agent_id, None) is not None:
            self.bus.emit_transient(
                ctx.cid,
                "agent.live",
                {"agent_id": ctx.agent_id, "context": None, "plan": None},
            )

    # --- one run -------------------------------------------------------------

    async def execute(self, run_id: str) -> None:
        if not (self._old_trigger_turn(run_id) or self._old_side_turn(run_id)):
            await self._execute(run_id)

    async def _execute(self, run_id: str) -> None:
        t = _LeadTurn()
        try:
            ctx, cid = self._lead_turn(run_id, t)
            if t.todo_turn:  # (it ends where nothing moves - its chat's rules else)
                self._todo_turns.add(run_id)
                self._arm_todo_deadline(run_id)
            if t.planning or t.root is None:
                # No MCP server's tool either: such a tool may change anything (`_mcp`), and
                # reads any file.
                ctx = self._ctxs[ctx.agent_id] = replace(ctx, mcp=())
                self._set_agent(cid, ctx.agent_id, mcp=[])
            if (
                t.planning
                and getattr(t.model, "native", False)
                and not (getattr(t.model, "asks", False) or getattr(t.model, "reads", False))
            ):
                status, error = "failed", NO_PLAN_ON.format(provider=t.provider.name)
            else:
                status, error = await self._attempt(ctx, again=_sends_again(t))
            # (Before its copies go; a Stop meanwhile ends the turn as stopped.)
            t.later, stopped = await self._saved(run_id)
            if stopped:
                status = "interrupted" if self._closing else "cancelled"
            status, error = await self._lead_taken(run_id, cid, t, ctx, status, error)
            await self._lead_after(run_id, cid, t, ctx, status, error)
        except Exception as exc:
            # Even the record keeping failed. Close the run as best we can so the
            # conversation's queue is not stranded behind it.
            with contextlib.suppress(Exception):
                # (As above - its sub-agents left at work stopped, and their saving
                # waited for, before its copies go)
                more, _stopped = await self._saved(run_id)
                t.later = [*t.later, *more]
            with contextlib.suppress(Exception):
                self._release_run(run_id)
            t.cid = self._force_fail(run_id, f"internal error: {exc!r}") or t.cid
            if t.cid:
                self.start_next(t.cid)
        finally:
            self._shut_door(run_id, t.cid)  # (a word no step read goes on in its own turn)
            lead_questions.turn_over(self, run_id, t.cid)  # (a question it held: unanswered)
            ended_later = [*t.later, *self._forget_turn(run_id, t.cid)]
            if t.idle is not None:
                t.idle.set()
            if ended_later:
                await self._stopped_later(ended_later)

    def _old_trigger_turn(self, run_id: str) -> bool:
        """Fail closed: a run on record as a trigger's (`runs.unattended`) - only a trigger made
        one, and only a database written by hand or another process could start one now - ends
        failed before anything of it is opened or asked of a model, and the chat's queue goes on.
        Its old message is never a prompt at the chat's level."""
        with self._factory() as session:
            run = session.get(Run, run_id)
            if run is None or not run.unattended:
                return False
        if cid := self._force_fail(run_id, OLD_TRIGGER_TURN):
            self.start_next(cid)
        return True

    def _old_side_turn(self, run_id: str) -> bool:
        """Fail closed: a side of a comparison (`runs.compare_id`) - none is made since 0.1.12;
        only a database from before, or written by hand, holds one not ended - ends interrupted,
        as a restart leaves a side it cut off, before anything of it is opened, copied or asked
        of a model; the chat's queue goes on. Its comparison is still decided by the user
        (`app.api.compares`). One already ended is left as it is."""
        with self._factory() as session:
            run = session.get(Run, run_id)
            if run is None or run.compare_id is None:
                return False
        if cid := self._force_fail(run_id, OLD_SIDE_TURN, "interrupted"):
            self.start_next(cid)
        return True

    def _lead_turn(self, run_id: str, t: _LeadTurn) -> tuple[Ctx, str]:
        """`execute`'s start: the turn's lead, its tools and model set up, opened."""
        with self._factory() as session:
            run = session.get_one(Run, run_id)
            conversation = session.get_one(Conversation, run.conversation_id)
            project = project_of(session, conversation)
            t.root = project.root_path if project else None  # (never "": that is KOLONİ's)
            # The part the user set the chat to - taken off where its folder
            # is gone since, or is a link now (a command given no cwd would fail there), and
            # the Lead told (below), the picker shown the whole project.
            part = (
                conversation.part
                if t.root and conversation.part and project_map.inside(t.root, conversation.part)
                else None
            )
            part_gone, gone_out = (conversation.part if not part else None), None
            if part_gone:
                # (Only while it is still that part: a choice the user made meanwhile stays.)
                session.execute(
                    update(Conversation)
                    .where(Conversation.id == conversation.id, Conversation.part == part_gone)
                    .values(part=None)
                )
                session.commit()
                session.refresh(conversation)
                gone_out = conversation_out(conversation)
            cid = t.cid = conversation.id
            self._wish_begins(session, run, cid)  # (the Candidates its message asked for)
            if project is not None and app_settings(session).canary:
                # Made up for this turn alone, shaped like a real key.
                self._canaries[run_id] = f"sk-koloni-canary-{uuid.uuid4().hex}"
                raw.read_again()
            lead, t.lead_tools, instructions, t.planning = self._lead_tools(
                session, run, project, part_gone
            )
            # (A turn on a task's words - not the user's message.)
            t.todo_turn = run.task_id is not None
            # As the table of who uses what says it for the Lead: its tier too - in a To-do
            # task's turn too, which is its chat's.
            would = would_run(session, lead, conversation, tools=t.lead_tools)
            t.provider, wanted = would.provider, would.model_id
            # Why its tier's model is not the first: said on its row from the start.
            # shortcut: the Lead's own move onto a provider paid per token is not asked
            # (PAID_SWITCH), only shown on the turn by this line; ask before the turn if felt.
            moved = would.moved if would.source == "tier" else None
            # A plan is written by the team guide's strongest model where there is one (one a
            # pick could open with the plan's tools), else the conversation's own.
            t.strongest, stepped = would.pick("strongest") if t.planning else (None, None)
            if t.strongest:
                t.provider = session.get_one(Provider, t.strongest[0].provider_id)
                wanted, moved = t.strongest[1], stepped
            t.model = self.providers.client(t.provider, wanted)
            if (
                t.planning
                and getattr(t.model, "native", False)
                and (
                    not getattr(t.model, "asks", False)
                    or getattr(t.model, "looks_by_running", False)
                )
            ):
                # A CLI that cannot ask before its own tools act plans as it speaks in a
                # discussion: with them off. (One that asks keeps them, and is told no -
                # but not one that can only look by running commands: Codex.)
                talker = getattr(t.model, "talker", None)
                t.model = talker() if talker else t.model
            self._slots[run_id] = asyncio.Semaphore(app_settings(session).spawn_max_parallel)
            # The lead of a topic's later turn goes on from the lead before it.
            before = topics.previous_lead(session, run)
            self._forget_other_topics(run)  # (Copilot's and Codex's of other topics)
            lead_effort = conversation.lead_effort
        ctx = self._open_agent(
            run_id,
            cid,
            t.root,
            None,
            LEAD,
            t.lead_tools,
            None,
            0,
            instructions=instructions,
            provider_name=t.provider.name,
            model=t.model,
            model_name=wanted,
            provider_id=t.provider.id,
            continues=(before, LEAD) if before else None,
            effort=lead_effort,
            chosen_why=moved,
        )
        if part:
            ctx = self._ctxs[ctx.agent_id] = replace(ctx, part=part)
        if gone_out is not None:
            self.bus.emit(cid, None, "conversation.updated", gone_out)
        return ctx, cid

    def _lead_tools(
        self, session: Session, run: Run, project: Project | None, part_gone: str | None
    ) -> tuple[Role | None, list[str], str, bool]:
        """The lead's role, its tools and instructions in this turn, and whether it plans."""
        lead = session.scalar(select(Role).where(Role.name == LEAD))
        lead_tools = list(lead.tools if lead else ALL_TOOLS)
        if project is None:  # a plain chat: what needs no folder, and so for all under it
            lead_tools = [tool for tool in lead_tools if tool in PLAIN_TOOLS]
        elif not app_settings(session).notify_desktop:
            # A notification goes to the user's desktop: with it off there is no such tool
            # in the turn - for the lead, and so for nobody under it.
            lead_tools = [tool for tool in lead_tools if tool != "notify"]
        instructions = lead.instructions if lead else ""
        # shortcut: only a turn the user's message started plans (`post_message`).
        planning = run.plan_turn
        if planning:
            lead_tools = candidates_plans.lead_tools(self, run.id, lead_tools)
            instructions = f"{instructions}\n\n{PLAN_TURN}".strip()
        if part_gone:
            instructions = f"{instructions}\n\n{PART_GONE.format(part=quoted(part_gone))}"
        return lead, lead_tools, instructions, planning

    async def _lead_taken(
        self, run_id: str, cid: str, t: _LeadTurn, ctx: Ctx, status: str, error: str | None
    ) -> tuple[str, str | None]:
        """`execute` once its lead is done: what it said and planned kept, its branch's work
        taken in. The status and error as they stand after."""
        self._answered.add(run_id)
        if status == "completed":
            # Before the turn is on record: what is found of it later is the written answer.
            self._take_say(run_id, ctx)
            if t.planning:
                self._take_plan(run_id, ctx, bool(t.strongest))
            else:
                try:
                    self._roles_not_opened(run_id, cid, ctx)
                except Exception as exc:  # (it fails nothing of the turn)
                    log.warning("run %s: roles named not checked: %r", run_id, exc)
        return status, error

    async def _lead_after(
        self, run_id: str, cid: str, t: _LeadTurn, ctx: Ctx, status: str, error: str | None
    ) -> None:
        """The end of `execute`'s turn: put on record, then what is done after it."""
        with contextlib.suppress(Exception):  # (a push refused in it and not sent after)
            self._not_pushed_said(ctx)
        # Before the turn is on record as over: nothing of it holds a file after.
        await self._keep_given_back(run_id)
        self._release_run(run_id)
        if (full := _summary_after(t, status, ctx.agent_id in self._refused_size)) is not None:
            # Before the next turn can start, which waits for it (`_after_idle`). (The lead
            # as it ran: a model chosen by how hard the message was is its own.)
            try:
                t.idle = self._idle_after(self._ctxs.get(ctx.agent_id, ctx), full)
            except Exception as exc:  # (it fails nothing of the turn)
                log.warning("agent %s: no summary after its turn: %r", ctx.agent_id, exc)
            if full and t.idle is not None:
                error = f"{error}{SUMMARISED_FOR_NEXT}"
        # Where its work is, under the answer - before the turn is over, its copies kept.
        # (Not of a plan: its work waits aside.)
        self._say_landed(cid, run_id, bool(t.root) and not t.planning)
        self._finish(run_id, cid, status, error)
        # After its end: a Stop meanwhile leaves nothing of the turn unfinished.
        try:
            await self._git_after(run_id, cid, Path(t.root) if t.root else None)
        except Exception as exc:  # (it fails nothing of the turn)
            log.warning("run %s: no look at git after it: %r", run_id, exc)
        await self._tell_budget(cid)

    # --- each sub-agent changes files in a copy of its own -------------------------------

    def _copy_owner(self, ctx: Ctx) -> str | None:
        """The agent in whose working copy this agent changes files: itself, or the highest of
        the agents it works for that works in one. None for an agent that works in
        the project: the lead, a CLI with tools of its own that is not started in a copy
        (`only_in_project`), and a Reviewer it opens on no branch that runs commands
        (`_review_commands`: it looks at the work where it is - one that runs none makes no copy,
        and its answer need not wait for it).
        shortcut: there a CLI with tools of its own not started in a copy writes in the project
        all the same; give it the worktree as its folder if such a helper is seen there."""
        if ctx.depth == 0 or only_in_project(ctx.model, ctx.tools):
            return None
        if ctx.depth == 1 and ctx.agent_id in self._review_commands and "run_command" in ctx.tools:
            return None
        owner = ctx
        while owner.parent_id is not None:
            above = self._ctxs.get(owner.parent_id)
            if above is None or above.depth == 0 or only_in_project(above.model, above.tools):
                break
            owner = above
        return owner.agent_id

    def _works_in(self, ctx: Ctx) -> str | None:
        """The owner of the copy this agent's file tools and commands work in: `_copy_owner`'s.
        None for one in the project itself, git holding no branch for it (`_branch_refused`): it
        is asked as the Orchestrator's own action is."""
        owner = self._copy_owner(ctx)
        return None if owner in self._branch_only and self._copies.get(owner, 0) is None else owner

    def _copy_of(self, ctx: Ctx) -> copies.Copy | None:
        """The working copy of this agent's line (`_copy_owner`); None where it has none."""
        return self._copies.get(self._copy_owner(ctx) or "")

    def _ws(self, ctx: Ctx) -> Workspace:
        """Where this agent's file tools and commands work right now: the working copy
        of its line once there is one (`_works_in`), the project until then - and, answering a
        message, the copy its line's work was kept in, set aside: what its line did is there."""
        copy = self._copies.get(self._works_in(ctx) or "")
        if copy is not None:
            return copy.workspace()
        if ctx.answering:  # (read only: an answer changes nothing)
            # (Any kept copy of its line's owner.)
            with self._factory() as session:
                kept = session.scalar(
                    select(Merge.kept_in)
                    .where(
                        Merge.run_id == ctx.run_id,
                        Merge.status == "interrupted",
                        Merge.agent_id == (self._copy_owner(ctx) or ctx.agent_id),
                        Merge.kept_in.is_not(None),
                    )
                    .order_by(Merge.created_at.desc())
                    .limit(1)
                )
            if kept and Path(kept).is_dir():
                return Workspace(kept)
        return Workspace(ctx.folder)

    def _make_copy(
        self, ctx: Ctx, owner: str, name: str, linked: bool, left: dict | None = None
    ) -> Callable[[], copies.Copy]:
        """What makes an owner's working copy, in a thread: on a git branch of its own where its
        opener asked - or the one it stopped on (`left`, `_branch_again`) - or, where git
        refuses that now, a new branch of its own or none (`_branch_refused`).
        One opened again keeps the snapshot it began from, and why it began from a commit.
        Of the whole project, an agent of one part's too (K2): its commands run in its part."""
        short = self._on_branch.pop(owner, None)
        start, tip = (left["start"], left["tip"]) if left else (None, None)

        def make() -> copies.Copy:
            if short:
                try:
                    made = copies.make_branch(
                        Path(ctx.folder),
                        self.settings.runtime_root,
                        name,
                        short,
                        linked,
                        start,
                        tip,
                        (left or {}).get("snapshot"),
                    )
                    if left:
                        made.from_head = left.get("from_head")
                        made.not_taken = tuple(left.get("not_taken") or ())
                    return made
                except git.Refused as exc:
                    return self._branch_refused(ctx, owner, name, linked, left, str(exc), short)
            return copies.make(Path(ctx.folder), self.settings.runtime_root, name, linked)

        return make

    def _no_branch_here(self, ctx: Ctx) -> str | None:
        """Why this agent may not name the git branch one works on (spawn_agent's `on_branch`);
        None where it may - the Orchestrator of a turn not on a branch already, where git holds one
        (`_git_holds`)."""
        if ctx.depth:
            return "on_branch is the Orchestrator's: an agent's helpers work in its copy"
        seen = self._git_at.get(ctx.run_id)
        if seen is None:
            return f"the project is not the top folder of a git repository: {NO_BRANCH_ASK}"
        if not seen["branch"]:
            return f"HEAD is detached (on no branch): {NO_BRANCH_ASK}"
        return None if seen["head"] else f"the project has no commit yet: {NO_BRANCH_ASK}"

    def _branch_again(self, target: Ctx, earlier: str) -> None:
        """An agent told to go on - itself (`_reply_turn`), or one reopened from an
        earlier turn (`_go_on`, `earlier` the agent it goes on from) - whose copy was on a branch
        of KOLONİ's goes on in a worktree of that branch (`_make_copy`): its commits there stay,
        new work goes on top. Where that branch's work went in already (merged, or a pull
        request) it goes on on a new branch of its own (`_goes_on_branch`), and why is told to
        it, as where git refuses the branch now (gone, another of its name, checked out
        elsewhere: `_run_child`); turned down (Discard deleted it), or of a record with no start
        (made before starts were kept), in a copy, unsaid, as before. Its branch waiting on its
        card: it goes on in that worktree (`_waiting_back`).
        shortcut: a branch's worktree kept over a restart or an error (a plain kept card) is not
        taken back - git refuses the branch while it is checked out there: the agent gets a copy."""
        if self._copy_owner(target) != target.agent_id:
            return  # (it works in its opener's copy: a branch is its owner's)
        if self._waiting_back(target, earlier):
            return
        with self._factory() as session:
            record = session.get_one(Agent, earlier).copy or {}
            # (`left_on`: its branch not opened again last time, and still there to try.)
            branch = record.get("on_branch") or record.get("left_on")
            # (Its work went on in a copy then: any of its merges is that work's - taken in, the
            # old branch is not opened over it; turned down, nor is it.)
            mine = (
                [] if not record.get("on_branch") else [Merge.branch["name"].as_string() == branch]
            )
            ways = (
                set(session.scalars(select(Merge.status).where(Merge.agent_id == earlier, *mine)))
                if branch
                else set()
            )
            # (Where it is told it is not on it: after where it stopped - one opened from an
            # earlier turn has no message of its own yet, and `_nudge` would put it last.)
            at = session.scalar(
                select(Message.id)
                .where(Message.agent_id == earlier, Message.role == "assistant")
                .order_by(Message.created_at.desc(), literal_column("messages.rowid").desc())
                .limit(1)
            )
        if not branch or not record.get("start") or "rejected" in ways:
            return
        if "applied" in ways:
            why = (
                f"its branch {branch} was merged, or sent as a pull request, already"
                if mine
                else f"its work went in from a copy since, not from its branch {branch}"
            )
            self._nudges.setdefault(target.agent_id, []).append(
                (at, NOT_ON_BRANCH_AGAIN.format(why=why))
            )
        else:
            self._on_branch[target.agent_id] = branch
            self._left_on[target.agent_id] = {
                "branch": branch,
                "start": record["start"],
                "tip": record.get("tip"),
                "at": at,
                "snapshot": record.get("snapshot"),
                "from_head": record.get("from_head"),
                "not_taken": record.get("not_taken"),
                "config": record.get("config"),
            }

    async def _copy_record(
        self, ctx: Ctx, owner: str, made: copies.Copy | None, left: dict | None
    ) -> dict:
        """What goes on its agent's record with a working copy just made (`_working_copy`)."""
        # Where its files are goes on record with it: what a kept copy's folder
        # happens to hold does not say how it is laid out (`_kept_as`).
        # So does its part, by that tree, None too: the folder says nothing of it
        # (`copies.load`), and a part copy's of before at that place is not this one's.
        where: dict[str, Any] = (
            {"tree": str(made.root), "parts": {str(made.root): made.part}}
            if made is not None
            else {}
        )
        # And the branch it was made on, for its Take in card. shortcut: the branch as the turn
        # began (`_git_start`); an agent's own switch earlier in it is not seen.
        if made is not None and (seen := self._git_at.get(ctx.run_id)):
            where["branch"] = seen["branch"] or None
        if made is not None and made.branch:  # (the git map names its agent)
            # (And where it was made from, and - opened again - where it stopped: `_branch_again`.)
            where["on_branch"], where["start"] = made.branch, made.start
            # (The snapshot of the user's folder it began from, or why from a commit.)
            where["snapshot"], where["from_head"] = made.snapshot_sha, made.from_head
            where["not_taken"] = list(made.not_taken)
            where["new_branch"] = self._new_branch.get(owner)
            if left:
                where["tip"] = left["tip"] or left["start"][1]
            # (git's config as its work begins, if no watch took it yet: a pull
            # request's push asks where it changed - `_pr_held`.)
            if ctx.run_id not in self._git_at_start:
                self._git_at_start[ctx.run_id] = _git_parts(
                    await asyncio.to_thread(standing_files, str(made.project)), made.project
                )
            # (...in every scope: a global one, a worktree's)
            mine = await asyncio.to_thread(push_judge.config_digest, made.project)
            self._git_at_start[ctx.run_id].setdefault("all", mine or "")
            # (A branch opened again: as its work FIRST began - a change in the pause is asked.)
            began = left.get("config") if left else self._git_at_start[ctx.run_id]["all"]
            made.config_at = where["config"] = began or None
            # (what a push from it goes by, read in it: `_push_takes`)
            made.push_at = await asyncio.to_thread(push_judge.at_start, made.root)
        elif left:
            # Its branch not opened again, and still there: a later go-on tries it again
            # (not `on_branch`: the git map would name this copy's agent its owner).
            where.update(
                left_on=left["branch"],
                start=left["start"],
                tip=left["tip"],
                snapshot=left.get("snapshot"),
                from_head=left.get("from_head"),
                not_taken=left.get("not_taken"),
                config=left.get("config"),
            )
        return where

    async def _working_copy(self, ctx: Ctx, owner: str) -> copies.Copy | None:
        """The working copy an agent is about to change a file or run a command in, made now if
        this is the first of its line. None where there is none - a project too big to copy or
        one that could not be copied (its record says which): the agent works in the project as
        before, but a side, a job while the user is away and a candidate do not start."""
        async with self._copying.setdefault(owner, asyncio.Lock()):
            if owner not in self._copies:
                started = now()
                # Not the name of a folder that is still there: a copy of this agent's
                # that was kept, or one whose command could not be killed.
                name = copies.free(self.settings.runtime_root, owner)
                # (A branch opened again keeps its earlier work, whatever happens here.)
                left = self._left_on.pop(owner, None)
                made, state = await self._made_copy(ctx, owner, name, left)
                if made is not None:
                    made.secrets = lambda run_id=ctx.run_id: self.given_spellings(run_id)
                    made.made_at = started
                self._copies[owner] = made
                where = await self._copy_record(ctx, owner, made, left)
                self._set_agent(self._ctxs[owner].cid, owner, copy={"state": state, **where})
        copy = self._copies[owner]
        if copy is None:  # (one nobody waits for never writes in the project: `_outlives`)
            self._no_copy_lives(owner)
        if owner != ctx.agent_id and ctx.agent_id not in self._below_in_copy:
            self._below_in_copy.add(ctx.agent_id)
            state = "parent"
            if copy is None:
                with self._factory() as session:  # why the agent above it has none
                    state = session.get_one(Agent, owner).copy["state"]
            self._set_agent(ctx.cid, ctx.agent_id, copy={"state": state})
        return copy

    async def _made_copy(
        self, ctx: Ctx, owner: str, name: str, left: dict | None
    ) -> tuple[copies.Copy | None, str]:
        """`_working_copy`'s copy, made in a thread (`_make_copy`), and its state: "own", or none
        and why - "too_big", "no_branch", "failed". Stopped meanwhile: neither it nor its new
        branch is left behind. A branch's is made by the one way in (`_way_in`) - its snapshot of
        the user's folder never beside a Take in's writes - held until its thread is over (the
        snapshot within `git.SNAPSHOT_SECONDS`, the worktree checked out within
        `git.COMMIT_SECONDS`), a Stop meanwhile too - a second Stop as well: what is not left
        behind is cleared before the way in is free."""
        again = left is not None
        self._line_on_branch(owner)  # (a take-in turn's owner: on a branch, never a plain copy)
        way = self._way_in(ctx.folder) if owner in self._on_branch else contextlib.nullcontext()
        async with way:
            making = asyncio.ensure_future(
                asyncio.to_thread(
                    self._make_copy(ctx, owner, name, _links_in_copy(self._ctxs[owner].model), left)
                )
            )
            try:
                return await asyncio.shield(making), "own"
            except asyncio.CancelledError:
                # Stopped while the copy was being made: it is not left behind - to its end,
                # whatever Stop comes meanwhile.
                clearing = asyncio.ensure_future(self._unmade(making, name, again))
                while not clearing.done():
                    with contextlib.suppress(asyncio.CancelledError):
                        await asyncio.shield(clearing)
                raise
            except copies.TooBig:
                return None, "too_big"
            except git.Refused:  # (no branch for one the Orchestrator opened: `_branch_refused`)
                return None, "no_branch"
            except Exception:
                # Whatever kept the copy from being made (a file of the project's that cannot be
                # read): the agent works in the project, as it does where that is too big - and
                # is not sent to try again at each change.
                return None, "failed"

    async def _unmade(self, making: asyncio.Future, name: str, again: bool) -> None:
        """A copy stopped while it was being made (`_made_copy`): its thread waited for, its folder
        removed, and its branch where it was a new one."""
        late = None
        with contextlib.suppress(Exception):
            late = await making
        with contextlib.suppress(Exception):
            copies.remove(self.settings.runtime_root, name)
        if late is not None:
            self._drop_branch(late, force=not again)

    def _give_back(self, owner: str) -> copies.Copy | None:
        """An agent that stopped unfinished goes on - its kept copy, if its card is
        still undecided and none of it applied, is its copy again: what it read and wrote
        there holds, and its card is withdrawn (its work comes to the user again when the
        agent is done). None where it cannot be: the agent gets a new copy, and the paths of
        its kept cards - waiting, being decided, or turned down - are taken out of what it
        has seen, and told to it (`_told_of_copy`)."""
        copy, kept_id = self._kept_live.pop(owner, (None, None))
        payload = update = None
        with self._factory() as session:
            kept = list(
                session.scalars(
                    select(Merge).where(
                        Merge.agent_id == owner,
                        Merge.status == "interrupted",
                        Merge.kept_in.is_not(None),
                    )
                )
            )
            mine = session.get(Merge, kept_id) if kept_id else None
            if mine is not None and mine not in kept:
                kept.append(mine)  # (decided by the user since)
            if (
                copy is not None
                and mine is not None
                and mine.status == "interrupted"
                and (
                    mine.kept_in == str(copy.root)
                    and mine.id not in self._deciding
                    and not any(one["state"] == "applied" for one in mine.files)
                )
            ):
                try:
                    copies.relink(copy)
                except OSError:
                    pass
                else:
                    # Withdrawn, not turned down: no files, so no card and no "not applied".
                    update = (mine.branch or {}).get("conflicts") and mine.branch["into"]
                    mine.status, mine.files, mine.kept_in = "discarded", [], None
                    mine.check, mine.decided_at = None, now()
                    session.commit()
                    payload = merge_out(mine)
            # (What of them is in the project is as the agent last saw it.)
            paths = sorted(
                {one["path"] for m in kept for one in m.files if one["state"] != "applied"}
            )
        if payload is not None and copy is not None:
            known = self._ctxs[owner]
            self.bus.emit(known.cid, known.run_id, "merge.updated", payload)
            self._bring_up(owner, copy, update)  # (its branch's clash: brought up to date)
            return copy
        if paths:
            folder = self._ctxs[owner].folder
            keys = {found[0] for path in paths if (found := place(folder, path))}
            for agent in self._line_of(owner):
                seen = self._seen.get(agent, {})
                for key in keys & seen.keys():
                    del seen[key]
            self._kept_apart[owner] = paths
            self._told_copy.discard(owner)
        return None

    def _told_of_copy(self, ctx: Ctx, owner: str, reads: bool | None = None) -> str:
        """What an agent is told of the working copy it is in, with the result of the
        first thing it did there - a change or a command; "" from then on. `reads`: whether
        it has KOLONİ's read tools (default: by its role's, less what is switched off)."""
        if ctx.agent_id in self._told_copy:
            return ""
        self._told_copy.add(ctx.agent_id)
        name, mine, copy = self._name_of(owner), owner == ctx.agent_id, self._copies.get(owner)
        held = copy and copy.branch and self._held_for_lead(self._ctxs.get(owner, ctx), copy)
        taken = (
            BRANCH_WAITS.format(branch=copy and copy.branch)
            if held
            else TAKEN_LATER.format(when="your" if mine else f"{name}'s")
        )
        # shortcut: by the model of the agent it was made for, as when it was made; put
        # it on the copy if an agent is ever seen to change provider with a copy in hand.
        linked = owner not in self._ctxs or _links_in_copy(self._ctxs[owner].model)
        said_of_git = GIT_ON_BRANCH.format(branch=copy.branch) if copy and copy.branch else NO_GIT
        return (
            "\n\n"
            + IN_A_COPY.format(
                whose=(
                    ("a copy of the project of your own", f"{name}'s copy of the project"),
                    ("your own branch's worktree", f"{name}'s branch's worktree"),
                )[bool(copy and copy.branch)][not mine],
                taken=taken,
                git=said_of_git,
                alongside=ALONGSIDE,
                folders=LINKED_IN + (RUN_LINKED if copy and copy.links else "")
                if linked
                else NOT_LINKED_IN,
            )
            + (MCP_IN_A_COPY.format(root=copy.root) if copy is not None and self._mcp(ctx) else "")
            + (
                self._told_left_out(ctx, copy, reads)
                if copy is not None and (copy.git or copy.part)
                else ""
            )
            + (
                KEPT_APART.format(files=_few(apart))
                if mine and (apart := self._kept_apart.pop(owner, None))
                else ""
            )
        )

    def _told_left_out(self, ctx: Ctx, copy: copies.Copy, reads: bool | None) -> str:
        """What an agent is told of what its copy of what git tracks left out - or, for a copy
        of one part, of what is not in it."""
        if reads is None:
            reads = any(tool in ctx.tools for tool in READ_TOOLS - self._off())
        names = ", ".join(copy.left[:MOST_LEFT]) + (
            f" and {len(copy.left) - MOST_LEFT} more" if len(copy.left) > MOST_LEFT else ""
        )
        reach = GIT_IGNORED_READ.format(project=copy.project) if reads else GIT_IGNORED_UNREACHED
        if copy.part:
            return PART_OUT.format(
                part=copy.part,
                names=names or "none",
                reach=reach,
                ignored=(", nor are some files git ignores" if copy.git else ""),
            )
        return GIT_IGNORED_OUT.format(names=names or "deeper in its folders", reach=reach)

    def _line_of(self, owner: str) -> list[str]:
        """The agents that change files in this agent's working copy: it and those below
        - as the records have them for an agent of a turn that is over."""
        if owner not in self._ctxs:
            with self._factory() as session:
                return _line_on_record(session, owner)
        return [
            a for a, known in self._ctxs.items() if a == owner or self._copy_owner(known) == owner
        ]

    def _drop_copy(self, owner: str, became: str = "discarded", leave: bool = False) -> None:
        """A working copy is done with - taken in, merged, turned down, or its turn stopped: what
        of it is still open is closed as not taken, its folder deleted (never what its links lead
        to: `copies.remove`; kept while the app closes, unless turned down), its files free.
        `became`: its changes not in the project go on record as "discarded" (Stop, or nobody
        there to decide), "rejected" (the user turned them down) or "merged" (its branch)."""
        if owner not in self._copies:
            return
        if self._closing and became != "rejected":
            # The app is being closed, which is not Stop: what never reached the project
            # stays on disk, as after any restart (`recover_copies` at the next start). Not
            # what is turned down: a branch holding a secret given this turn among it.
            self._keep_copy(owner, "interrupted by a restart")
            return
        if owner in self._given_back and became == "discarded" and not leave:
            # What it had when it stopped was a card of the user's before it went on - a
            # Stop keeps it as one again, with what it did since (`_keep_given_back`, before).
            # shortcut: here only where the turn broke off in an error - looked at on the
            # event loop; hand it to a thread if that is ever felt.
            self._set_aside(owner, STOPPED_KEPT)
            if owner not in self._copies:
                self._given_back.discard(owner)
                return
        self._given_back.discard(owner)
        copy = self._copies.pop(owner)
        self._copying.pop(owner, None)
        known = self._ctxs.get(owner)
        if copy is None or known is None:
            return
        with self._factory() as session:
            asked = session.scalars(
                select(Merge).where(Merge.agent_id == owner, Merge.status == "pending")
            ).all()
            card_closed.close(self._merge_decisions, session, asked, owner)
            left = session.scalars(
                select(FileChange).where(
                    FileChange.agent_id.in_(self._line_of(owner)),
                    FileChange.status == "in_copy",
                    *_made_in(copy),
                )
            ).all()
            for change in left:
                change.status, change.decided_at = became, now()
            session.commit()
            merges = [merge_out(merge) for merge in asked]
            changes = [file_change_out(change) for change in left]
        for payload in merges:
            self.bus.emit(known.cid, known.run_id, "merge.updated", payload)
        for payload in changes:
            self.bus.emit(known.cid, known.run_id, "file_change.updated", payload)
        if leave:  # (a candidate no pick took in: its folder stays, leading nowhere)
            with contextlib.suppress(OSError, ValueError):
                copies.unlink(self.settings.runtime_root, copy.name)
            return self._release(owner)
        # Thrown away from here on, also where its folder cannot be deleted yet.
        copies.forget(self.settings.runtime_root, copy.name)
        ending = self.commands.ending(copy.workspace().root)  # as its commands knew it
        if ending:
            # A command of the copy's is still being killed (a second Stop did not wait
            # for it): a live process could put a link where the delete is about to go.
            later = asyncio.ensure_future(
                self._remove_copy_later(copy, ending, became in ("rejected", "merged"))
            )
            self._removing.add(later)
            later.add_done_callback(self._removing.discard)
        else:
            # shortcut: deleted on the event loop - a copy near the limit holds every
            # turn up for the seconds that takes; hand it to a thread if that is felt.
            with contextlib.suppress(OSError, ValueError):
                copies.remove(self.settings.runtime_root, copy.name)
            self._drop_branch(copy, became in ("rejected", "merged"))
        self._release(owner)

    async def _remove_copy_later(
        self, copy: copies.Copy, ending: list[asyncio.Future], force: bool = False
    ) -> None:
        """Delete a working copy once the commands that ran in it are gone. Each kill is
        bounded (`KILL_SECONDS`); where one failed its process may be alive, and the copy
        is left for the next start (`recover_copies`) rather than deleted under it. `force`:
        its branch, if it is on one, goes unmerged (`_drop_branch`)."""
        over = await asyncio.gather(*ending, return_exceptions=True)
        if not any(isinstance(one, BaseException) for one in over):
            with contextlib.suppress(OSError, ValueError):
                copies.remove(self.settings.runtime_root, copy.name)
            self._drop_branch(copy, force)

    def _keep_copy(
        self,
        owner: str,
        why: str,
        fresh: dict[str, dict] | None = None,
        check: dict | None = None,
    ) -> None:
        """A working copy whose way into the project broke off where nothing more can be
        asked or recorded as usual: its folder is left on disk - without its links, so
        that nothing in it leads into the project - on record with where it is (as after
        a restart: `kept_on_record`), and its files are free. `why`: what broke it off.
        `fresh`: what it holds, looked at already (`_kept_files`); `check`: what its card
        says of the project's check command."""
        copy = self._copies.pop(owner, None)
        self._copying.pop(owner, None)
        known = self._ctxs.get(owner)
        if copy is None or known is None:
            return
        # shortcut: kept copies have no cap, and only the user's Discard clears them.
        # Settings › Your data lists them, their size and Discard (`/api/storage`);
        # cap them by project if that is not enough.
        with contextlib.suppress(OSError, ValueError):
            copies.unlink(self.settings.runtime_root, copy.name)
        if copy.secrets():  # (refused after the turn too: `copies.load`, `_merge_file`)
            with contextlib.suppress(OSError, ValueError):
                found = [path for path, *_ in copy.changes() if _secret_in(copy, path)]
                # (an earlier turn's stay held: its value is gone from memory, nothing can look)
                copy.secret_held = tuple(dict.fromkeys((*copy.secret_held, *found)))
        # shortcut: where this save fails, `secret_held` found above is not on disk - after a
        # restart such a file is looked at again (`_secret_in` needs the turn's value, gone by
        # then) and may read "ready"; keep the card's own refused row as the hold if that is seen.
        with contextlib.suppress(OSError):
            copy.save()  # what it was made from as it is known here, not as its folder has it
        with contextlib.suppress(Exception), self._factory() as session:
            line = self._line_of(owner)
            merge = kept_on_record(session, copy.root, line, why, always=True)
            shown = card_closed.kept(self._merge_decisions, session, owner, merge)  # (ends waits)
            if merge is not None:
                # Shown at once as after a restart: to be taken or discarded. Where it
                # cannot be looked at it stays as on record - only to discard.
                with contextlib.suppress(Exception):
                    _show_kept(
                        merge,
                        fresh if fresh is not None else _kept_files(copy, False),
                    )
                if check is not None and merge.check is None:
                    merge.check = check
            if copy.branch:  # (the commit its card shows: Discard deletes the branch at it alone)
                agent = session.get_one(Agent, owner)
                agent.copy = {
                    **(agent.copy or {}),
                    "shown": git.branch_tip(copy.project, copy.branch)[0],
                }
            session.commit()
            for one in shown:
                self.bus.emit(known.cid, known.run_id, "merge.updated", merge_out(one))
        self._release(owner)

    async def decide_kept(self, merge_id: str, decision: str, said: dict | None = None) -> bool:
        """The user's decision on a working copy that was kept (its merge is "interrupted"): its
        turn is over, so only files and their records move - no agent, no file held. Take in all
        writes each file still as its card showed it on both sides (`_apply`) - never a conflict
        (a file changed in the project since: the user copies it by hand from the card's folder);
        where a side of a file it would take moved since the card was shown, that file is shown
        again and nothing is taken. The copy stays where a file Take in was asked for was not
        taken, or where it holds a file never offered or refused (a path through a link) - not a
        new file git ignores, nor one whose project's side the user kept on an older card. Else,
        and on Discard, the folder is removed. False where nothing is decided: no such kept copy, a
        decision on it that is under way (the first is the decision), or Take in where the card has
        nothing to take or the copy is not read at all (no record says where its files are, or its
        folder or tree is a link) - such a copy is only to discard. One with nothing to say what it
        was made from is taken as its card showed it: against the project alone (`copies.kept`). A
        waiting branch's Merge is its one step (`_merge_waiting`; `said`: whether the user clicked,
        and their "Keep this branch") - `git.Refused`, with why, where it is not merged."""
        if merge_id in self._deciding:
            return False  # a decision on it is being carried out: that one is the decision
        self._deciding.add(merge_id)
        try:
            return await self._decide_kept(merge_id, decision, said or {})
        finally:
            self._deciding.discard(merge_id)

    async def _kept_taken(self, ctx: Ctx, copy: copies.Copy, files: dict, unattended: bool) -> None:
        """Take in all on a kept copy's card (`_decide_kept`): a file it would take of which a
        side moved since the card was shown is shown again, and nothing is taken (`_moved`);
        else what is still as shown goes in (`_apply`)."""
        taken = None
        async with self._way_in(copy.project), self._looks_held(copy.project):
            again = False
            for path in await asyncio.to_thread(_moved, copy, files):
                if (fresh := _merge_file(copy, path)) is None:
                    del files[path]  # (the copy no longer changes it: it leaves the card)
                else:
                    _shown_again(files[path], fresh)
                    again = True
            if not again:
                taken = self._apply(ctx, copy, files, unattended)
        if taken is not None:
            await self._seen_by_watchers(ctx, taken)
        for one in files.values():  # shown again: labelled as a kept copy's files are
            if one.get("shown"):
                _no_diff_no_trust(one)

    def _kept_closed(
        self,
        ctx: Ctx,
        merge_id: str,
        decision: str,
        files: dict,
        asked: list[str],
        left: bool,
        merged: Collection[str] | None = None,
    ) -> tuple[bool, list[tuple[str, dict]]]:
        """A kept copy's card and its line's records after the user's decision (`_decide_kept`;
        `left`: the copy stays): whether its work was applied, and the events of both. `merged`: a
        branch's paths its merge or pull request took (`_branch_in`) - a record of another path
        (one git ignores) went nowhere: "discarded", not "merged"."""
        with self._factory() as session:
            merge = session.get_one(Merge, merge_id)
            merge.files, merge.decided_at = list(files.values()), now()
            if merge.check and left:
                merge.check = {**merge.check, "stale": _is_stale(merge.check, files)}
            changes = []
            if not left:
                # (A Discard after a Take in of some of it: what was taken is the card's. "sent":
                # a waiting branch sent as a pull request - its files went nowhere here.)
                taken = decision == "sent" or any(
                    one["state"] == "applied" for one in files.values()
                )
                merge.status = (
                    "applied" if taken else "rejected" if decision == "reject" else "discarded"
                )
                merge.kept_in = None
                closed = select(FileChange).where(
                    FileChange.agent_id.in_(_line_on_record(session, ctx.agent_id)),
                    FileChange.status == "in_copy",
                    *_made_in(None, self._copies.get(ctx.agent_id)),
                )
                if ctx.agent_id in self._copies or session.scalar(
                    select(Merge.id).where(
                        Merge.agent_id == ctx.agent_id,
                        Merge.id != merge_id,
                        Merge.status == "interrupted",
                        Merge.kept_in.is_not(None),
                    )
                ):
                    # shortcut: a record does not say which folder it was made in - while
                    # the agent has another copy, only the records of this card's paths
                    # are closed, so two copies that changed one path still close each
                    # other's; put the folder on the record if that is ever seen.
                    closed = closed.where(FileChange.path.in_(list(files) + asked))
                changes = session.scalars(closed).all()
                for change in changes:  # ("merged": a waiting branch's, `_merge_waiting`)
                    change.status = {
                        "reject": "rejected",
                        "merged": "merged",
                        "sent": "merged",
                    }.get(decision, "discarded")
                    if merged is not None and change.path not in merged:
                        change.status = "discarded"  # (P2: not in what git took)
                    change.decided_at = now()
            session.commit()
            applied = merge.status == "applied"
            payloads = [("merge.updated", merge_out(merge))] + [
                ("file_change.updated", file_change_out(change)) for change in changes
            ]
        return applied, payloads

    async def _decide_kept(self, merge_id: str, decision: str, said: dict) -> bool:
        # shortcut: compared and written on the event loop, as a live card's Apply is;
        # hand it to a thread if a large kept copy is felt.
        runtime = self.settings.runtime_root
        with self._factory() as session:
            merge = session.get(Merge, merge_id)
            if merge is None or merge.status != "interrupted" or not merge.kept_in:
                return False
            try:
                name = copies.named(runtime, merge.kept_in)
            except ValueError:
                return False
            agent = session.get_one(Agent, merge.agent_id)
            run = session.get_one(Run, merge.run_id)
            root = session.get_one(
                Project, session.get_one(Conversation, run.conversation_id).project_id
            ).root_path
            ctx = Ctx(
                run.id,
                run.conversation_id,
                root,
                agent.id,
                agent.role_name,
                tuple(agent.tools),
                agent.depth,
                name=agent.name,
            )
            unattended = run.unattended
            files = {one["path"]: dict(one) for one in merge.files}
            tree, recorded, part = _kept_as(session, agent.id, copies.place(runtime, name))
            waits = waiting_branch(merge)  # (its own record, not the agent's: a go-on rewrites it)
            on_branch = waits or _kept_branch(session, agent.id, copies.place(runtime, name))
        # What Take in was asked for: the folder goes only when all of that was taken.
        asked = [path for path, one in files.items() if one["state"] in OPEN]
        kept = (Path(root), name, tree, recorded, part, waits)  # (None: no waiting branch's)
        if (done := await self._waiting_decided(ctx, merge_id, decision, said, kept)) is not None:
            return done  # (a waiting branch: its one step; Discard of a moved one, refused)
        copy = None
        if decision == "approve":
            if not any(one["state"] == "ready" for one in files.values()):
                return False  # nothing on the card can be taken (a conflict is copied by hand)
            try:
                copy = _as_branch(
                    copies.kept(Path(root), runtime, name, tree, recorded, part), on_branch
                )
            except (OSError, ValueError):
                return False
            await self._kept_taken(ctx, copy, files, unattended)
        # (A file the copy no longer changes has left the card: nothing of it is kept.)
        # Nor does it go while it holds files that were never offered, or were refused
        # (a path through a link), or not taken (changed in the project since): what they hold
        # is nowhere else, and deleting it is the user's to say (Discard). A file of which the
        # user kept the project's own on an older card is done with: that was their word on it.
        left = decision == "approve" and any(
            not _kept_the_projects(one)
            and one.get("note") != copies.IGNORED
            and (
                one["state"] in ("left_out", "refused")
                or (path in asked and one["state"] != "applied")
            )
            for path, one in files.items()
        )
        if not left:
            held = copies.place(runtime, name)  # (once gone, no folder says where)
            copies.forget(runtime, name)
            with contextlib.suppress(OSError, ValueError):
                copies.remove(runtime, name)
            self._kept_branch_gone(ctx, Path(root), held, on_branch, decision)
        applied, payloads = self._kept_closed(ctx, merge_id, decision, files, asked, left)
        self._kept_said(ctx, payloads)  # (its line of where its work is, too)
        return True

    async def _take_in(self, ctx: Ctx, status: str, ended: Callable[[], None]) -> str:
        """A sub-agent's work is over (`status`: how it ended): what it, and the agents below
        it, changed in its working copy is taken into the project, put before the user first,
        or kept. Its opener hears back only after this. Returns what the opener is told besides
        the report: "" when nothing is left out, else which changes are not in the project and
        why - and the line on dependency or build folders the agent made in the copy, which Take
        in leaves out (`copies.left_in`; said in the chat too).

        `ended` puts the agent on record as done, and is called here: once its changes are in
        the project where nobody is asked, and before the user is asked where they are, so that
        the agent is not shown at work while it waits for them.

        No copy, or one another agent of its line works in still (`_line_at_work`): nothing is
        taken here. A branch copy waits on its card (`_into_project`)."""
        owner = self._ctxs.get(self._copy_owner(ctx) or "")
        copy = self._copies.get(owner.agent_id) if owner is not None else None
        if owner is not None and copy is not None and self._line_at_work(owner, ctx):
            copy = None
        if owner is None or copy is None:
            ended()  # it worked in the project - or nowhere: `_no_place_told`
            return self._no_place_told(ctx, owner)
        stays = copies.left_in(copy.root)  # (read before the copy is gone)
        left_out = await self._into_project(owner, copy, status, ended)
        if stays:  # (the user is told too, whether its opener passes it on or not)
            self._koloni_line(ctx.cid, ctx.run_id, stays)
        return "\n\n".join(filter(None, [self._no_place_told(ctx, owner), left_out, stays]))

    def _keep_live(
        self,
        owner: str,
        copy: copies.Copy,
        why: str,
        fresh: dict[str, dict] | None = None,
        check: dict | None = None,
    ) -> None:
        """Keep a copy for the user's Take in (`_keep_copy`) so that its agent, told to go on,
        gets it back as its own (`_give_back`)."""
        self._keep_copy(owner, why, fresh, check)
        with self._factory() as session:
            kept_id = session.scalar(
                select(Merge.id).where(Merge.agent_id == owner, Merge.kept_in == str(copy.root))
            )
        if owner not in self._copies and kept_id:
            self._kept_live[owner] = (copy, kept_id)

    async def _into_project(
        self,
        owner: Ctx,
        copy: copies.Copy,
        status: str,
        ended: Callable[[], None],
    ) -> str:
        """A working copy's way into the project once its owner's work is over (`_take_in` says
        when it is): what its opener is told. A branch waits on its card for the Orchestrator's
        take_in or the user's click (`_waits_aside`: a Stop or an error on the way keeps it there).
        KOLONİ takes nothing in by itself (K3b-2): a copy that does not wait there - none, in a turn
        that takes work in - is kept whole for the user's click, never dropped unlooked."""
        if (waits := await self._waits_aside(owner, copy, status, ended)) is not None:
            return waits  # (finished work that waits for the Orchestrator's take_in)
        ended()
        # (No take-in turn reaches here since K3b-2; kept as a net: whatever comes unforeseen is
        # kept whole on a card, never dropped.)
        self._keep_copy(owner.agent_id, STOPPED_KEPT if status != "completed" else NOT_WAITING)
        return ""

    def _way_in(self, project: Path | str) -> asyncio.Lock:
        """The lock that is the one way into a project's folder: an old card's Take in
        (`_kept_taken`) and a branch's merge (`_merge_waiting`) write there in turn, never while
        another is under way. Held only around the last look and the writes - never while a card
        waits."""
        return self._merging_in.setdefault(_project_key(project), asyncio.Lock())

    async def _commit_line(self, ctx: Ctx, copy: copies.Copy, first: str) -> dict[str, str]:
        """Commit on a branch copy's branch, as KOLONİ, the files its agents changed (not one the
        copy leaves out or refuses) or committed since it began (not under `copies.LINKED` or
        `NOT_COPIED`), as the worktree has them now: its tip is what they left, which the squash
        brings in (`git.merge_branch`). Of those, left out and returned by path with why: a file
        holding a secret KOLONİ knows, a new file where the project has its own (`BRANCH_THEIRS`).
        A file named as a secret (.env, id_rsa) is committed as any other: take_in's first call
        names it to the Orchestrator, whose judgement it then is (the owner, 21 Dec 2026:
        `NAMED_TOLD`), and its card names it before the user's Merge (`NAMED_CARD`).
        `git.Refused` as `git.commit_branch`."""
        found = await asyncio.to_thread(copy.changes)
        # (Since the snapshot it began from: the user's own uncommitted work is not theirs.)
        own = (
            await asyncio.to_thread(
                git.committed_since, copy.root, copy.snapshot_sha or copy.start[1]
            )
            if (copy.start)
            else []
        )
        changed = sorted(
            {path for path, _kind, state in found if state not in ("left_out", "refused")}
            | {
                path
                for path in own
                if not copies.under(path.split("/"), copies.LINKED | copies.NOT_COPIED)
            }
        )
        # Not committed: a secret KOLONİ checks, BRANCH_THEIRS's new file.
        held = {
            path: SECRET_IN_COPY
            for path in changed
            if _secret_in(copy, path, True) or held_name(path, copy.secret_held)  # (`_held_before`)
        } | {
            path: BRANCH_THEIRS
            for path, kind, state in found
            if kind == "new" and state == "conflict"
        }
        await asyncio.to_thread(
            git.commit_branch,
            copy.root,
            copy.branch or "",
            [path for path in changed if path not in held],
            self._commit_message(ctx, copy, first),
            self.settings.runtime_root / "no-hooks",
        )
        return held

    async def _keep_branch(self, copy: copies.Copy, said: dict, tip: str) -> list[str] | None:
        """The user's "Keep this branch after merging": kept, unless what it was made from is not
        known or one of its commits since (its agents' own steps, which the squash left out) holds
        a secret KOLONİ knows, which no branch keeps (`git.held_since`). What the card's commit
        step says of it; None where the user did not ask."""
        if not said.get("keep_branch"):
            return None
        if copy.start is None:
            return [BRANCH_UNKNOWN.format(branch=copy.branch)]
        if await asyncio.to_thread(
            git.held_since, copy.project, copy.start[1], tip, _secret_forms(copy), copy.branch
        ):
            return [BRANCH_NOT_KEPT.format(branch=copy.branch)]
        self._keep_branches.add(copy.branch or "")
        kept = BRANCH_KEPT_HERE if said.get("take_in") else BRANCH_KEPT_TOLD
        return [kept.format(branch=copy.branch)]

    async def _pull_request(
        self,
        ctx: Ctx,
        copy: copies.Copy,
        look: dict,
        repo: str,
        first: str,
        sent: dict[str, str],
        seen: str | None,
        words: tuple[str, str] | None = None,
    ) -> dict:
        """A finished branch goes as a pull request (the user's click of Open pull request, their
        consent to push): what `_sent` gives is pushed to "origin" as one commit by KOLONİ
        (`git.push_one`; once a tip, `sent`), and `gh pr create` opens one into the project's branch
        (`git.open_pr`) - titled with the task, the body its files and the agent's notes, each
        secret KOLONİ knows masked (in the title, by its shape too). Both in KOLONİ's process; never
        merged here. Returns the card's commit step. `git.Refused`, with why: git's config changed
        since the click's look (`seen`, its digest); what the branch was made from is not known;
        `_sent` or the push refuses; no pull request opened. `words`: the title and body take_in's
        card showed (`pr_shown`) - sent as they were shown. The step keeps the body as sent (0.2.1,
        gate (f)), and where its push went in an earlier try (`sent`) with another title, that one
        (`pushed_title`: the pushed commit keeps it, gate (j))."""
        branch = copy.branch or ""
        # (take_in's `words` as its card showed them - masked again of what KOLONİ knows now: a
        # secret given since)
        title, body = (
            (pr_words.masked(one, copy.every_secret()) for one in words)
            if words
            else self._pr_words(ctx, copy, look, first)
        )
        kept = None
        if sent.get("tip") == look["tip"]:
            sha = sent["sha"]  # (pushed already: only the pull request failed - opened again)
            kept = sent.get("title") if sent.get("title") not in (None, title) else None
        else:
            # Looked again right before the push (`seen`: git's config as read before the lock).
            config = await asyncio.to_thread(push_judge.config_digest, copy.project)
            if config != seen:
                raise git.Refused("git's config changed just now: look at the card again")
            if copy.start is None:
                raise git.Refused("what the branch was made from is not known")
            # (Held to the branch's own tip too: what it took in that origin does not hold.)
            sha = await asyncio.to_thread(
                git.push_one,
                copy.project,
                await self._sent(copy, look),
                branch,
                look["into"] or "",
                copy.start[1],
                f"{title}\n\nKoloni-Agent: {ctx.name}",
                self.settings.runtime_root / "no-hooks",
                look["tip"],
                copy.snapshot_sha,
                under=copies.folders(self.settings.runtime_root),
            )
            sent.update(tip=look["tip"], sha=sha, title=title)
        try:
            url = await asyncio.to_thread(
                git.open_pr,
                copy.project,
                repo,
                branch,
                look["into"] or "",
                title,
                body,
                self.settings.runtime_root / "no-hooks",
            )
        except git.Refused as exc:
            raise git.Refused(f"{branch} was pushed to origin, but {exc}") from None
        return {
            "state": "pull_request",
            "message": title,
            "body": body,
            **({"pushed_title": kept} if kept else {}),
            "sha": sha,
            "url": url,
            "pushed": f"origin/{branch}",
        }

    def _pr_words(
        self, ctx: Ctx, copy: copies.Copy, look: dict, first: str, message: str | None = None
    ) -> tuple[str, str]:
        """A branch's pull request's title and body (`_pull_request`; take_in's ask shows them):
        the task, its files and what its agent's report says it did and met (its Done and Known
        problems - not its Open work, which spoke of its work waiting here), each secret KOLONİ
        knows masked - in the title by its shape too. `message`: take_in's - its first line the
        title, the rest the body, under the facts only KOLONİ knows (`pr_words.PR_FACTS`). Masked
        whole as it is made (`pr_words.masked`): its card shows what is sent."""
        known = copy.every_secret()  # (its files' names too)
        if message:
            title, _line, rest = message.partition("\n")
            told = pr_words.masked(rest.strip(), known)
            body = pr_words.team_pr_body(
                "", ctx.name, copy.branch or "", look["files"], "", known, told
            )
            return pr_words.masked(" ".join(title.split()), known), body
        with self._factory() as session:
            report = handoff.parse(session.get_one(Agent, ctx.agent_id).report)
        notes = "\n".join(
            f"{head}: {said}"
            for head, said in (("Done", report.done), ("Known problems", report.known_problems))
            if said
        )
        body = pr_words.team_pr_body(
            first, ctx.name, copy.branch or "", look["files"], notes, known
        )
        return pr_words.masked(pr_words.titled(first, known), known), body

    async def _pr_asks(self, copy: copies.Copy, here: bool = False) -> tuple[str, str] | None:
        """Why a pull request of this branch waits for a click at every level, Full auto too - an
        agent may have copied the user's work into a commit of its own, which its history does not
        show: origin did not answer (`PR_NO_ORIGIN`); the user has commits origin lacks, or a stash
        (`git.unpushed_count`; where git does not say, one commit) - not the agent's own commits a
        worktree of theirs holds - with the worktrees that hold them (`PR_UNPUSHED`); or the branch
        began from their uncommitted work (`PR_SNAPSHOT`). None where none of these is so; else
        what the card says, and what take_in is told (`here`: `PR_AS_FETCHED`, the model's)."""
        under = copies.folders(self.settings.runtime_root)
        try:  # (origin asked once, for both)
            # (`here`: what this repository last fetched of origin - nothing reaches out)
            held = origin_here if here else git.origin_held
            origin = await asyncio.to_thread(held, copy.project)
        except git.Refused as exc:
            said = PR_NO_ORIGIN.format(why=exc)
            return said, said
        try:
            commits, stashes = await asyncio.to_thread(
                git.unpushed_count, copy.project, under, copy.branch, origin
            )
            places = (
                await asyncio.to_thread(
                    git.unpushed_places, copy.project, under, copy.branch, origin
                )
                if commits
                else []
            )
        except git.Refused:
            commits, stashes, places = 1, 0, []
        held = "; ".join(
            (PR_HELD_IN if there else PR_HELD_GONE).format(folder=folder)
            for folder, there in places
        )
        said = (
            [f"{commits} commit" + ("s" if commits != 1 else "") + (f" ({held})" if held else "")]
            if commits
            else []
        )
        said += ["a stash" if stashes == 1 else f"{stashes} stashes"] if stashes else []
        if said:
            where = await asyncio.to_thread(pr_words.origin_name, copy.project)
            words = {"commits": " and ".join(said), "where": where}
            note = PR_UNPUSHED.format(**words) + (PR_FETCHED_NOTE if here else "")
            return note, (PR_AS_FETCHED.format(**words) if here else note)
        return (PR_SNAPSHOT, PR_SNAPSHOT) if copy.snapshot_sha else None

    async def _sent(self, copy: copies.Copy, look: dict) -> str:
        """What a branch's pull request pushes (`git.push_one`): its tip - or, of a branch that
        began from the user's folder, its agents' work alone (`git.agents_share`) on where it left
        the user's branch, never their uncommitted work: `git.Refused` where that clashes with it
        (`BRANCH_ON_YOURS`), holds a secret KOLONİ knows (`BRANCH_SECRET`) or git fails."""
        if not copy.snapshot_sha or copy.start is None:
            return look["tip"]
        # Onto where the branch left the user's branch, as `git.push_one` puts any push - not the
        # commit it was made from: where the branch took theirs in since (a resolve, or its agent's
        # own merge), their commits not pushed yet are below it, and `git.push_one` says so.
        onto = await asyncio.to_thread(
            git.merge_base, copy.project, f"refs/heads/{look['into'] or copy.start[0]}", look["tip"]
        )
        share, clash = await asyncio.to_thread(
            git.agents_share, copy.project, copy.snapshot_sha, look["tip"], onto, copy.branch or ""
        )
        if share is None:
            raise git.Refused(BRANCH_ON_YOURS.format(files=_few(clash)))
        if secret := await asyncio.to_thread(
            git.holding,
            copy.project,
            share,
            [path for path, letter in look["files"].items() if letter != "D"],
            _secret_forms(copy),
        ):
            raise git.Refused(BRANCH_SECRET.format(files=_few(secret)))
        return share

    def _branch_notes(
        self, copy: copies.Copy, look: dict, project_id: str
    ) -> tuple[str | None, dict[str, str | None]]:
        """What a branch's card says beside git's look: why its agents' work does not go in over
        what the user had not committed when it began (`BRANCH_ON_YOURS`; None: nothing), and,
        apart from what stands in the way, whose Take in is in it ("taken_in", `_taken_in`), that
        it began from the user's last commit ("started", `FROM_HEAD`) and what of theirs its
        snapshot left out ("not_taken", `NOT_IN_BRANCH`: the first `NAMED_LEFT` of them)."""
        said = paths_said(look.get("yours") or [])
        yours = BRANCH_ON_YOURS.format(files=said) if look.get("yours") else None
        left = list(copy.not_taken)
        more = len(left) - NAMED_LEFT
        return yours, {
            "taken_in": self._taken_in(project_id, look["dirty"]),
            "started": FROM_HEAD.format(branch=copy.branch, why=copy.from_head)
            if (copy.from_head)
            else None,
            "not_taken": NOT_IN_BRANCH.format(
                count=len(left),
                files=", ".join(left[:NAMED_LEFT]) + (f" and {more} more" if more > 0 else ""),
            )
            if left
            else None,
        }

    def _taken_in(self, project_id: str, dirty: list[str]) -> str | None:
        """Where what stands in a branch's way (`dirty`) is another agent's work taken in from
        its copy and not committed: the newest card of the project's that took any of those
        files in from a copy (not a branch), whose commit is not made - whose, and how to commit
        it (`TAKEN_IN_FIRST`: with git - no card offers one since 0.2.0). None where none is
        (the user's own edits). Of the latest `MOST_TAKEN_IN` cards."""
        if not dirty:
            return None
        with self._factory() as session:
            rows = session.execute(
                select(Merge, Agent.name)
                .join(Run, Run.id == Merge.run_id)
                .join(Conversation, Conversation.id == Run.conversation_id)
                .join(Agent, Agent.id == Merge.agent_id)
                .where(Conversation.project_id == project_id, Merge.status == "applied")
                .order_by(Merge.decided_at.desc())
                .limit(MOST_TAKEN_IN)
            ).all()
        for merge, name in rows:
            # (In Python: a None put in a JSON column may be stored as JSON null.)
            commit = merge.commit or {}
            if merge.branch or commit.get("state") == "committed":
                continue
            if files := sorted(
                {one["path"] for one in merge.files if one.get("state") == "applied"} & set(dirty)
            ):
                return TAKEN_IN_FIRST.format(files=_few(files), name=name)
        return None

    async def _run_in_copy(
        self,
        ctx: Ctx,
        ws: Workspace,
        command: str,
        call_id: str,
    ) -> tuple[int | None, str, str, str | None]:
        """KOLONİ's own run of a project command where the agent's commands run (`ws`: its
        working copy, or the project), on record under `call_id` (a candidate's measure): held to
        KOLONİ's code limits and put to Full auto's judge as an agent's own `run_command` is, with
        what KOLONİ knows of it beside its line - what may empty the project's linked dependency
        folders, name the project, move its branch (`_command_context`). Refused: `_GateRefused`,
        saying why (0.2.1: no card); the caller says it. It runs from the root. What it changes
        is changed, a file that steers agents as any other.
        Its exit code (None but where it ran to its end), what it wrote, what the run said of it,
        and how its record ended (None: no record - it never started). A ToolError, or Stop,
        reaches the caller."""
        in_copy = ws.root != Path(ctx.folder).resolve()
        owner = ctx.agent_id if in_copy else None
        context = self._command_context(ctx, command, ".", owner, bool(ws.links), ws.root)
        judged = self._limited(command, ".") or await self._risk_judged(
            ctx, command, ".", ws.root, context, exempt=False, scratch=str(ws.root)
        )
        if judged is not None and judged["verdict"] == "refuse":
            raise _GateRefused(refused_by_rule(judged, command))
        args = {"command": command, "cwd": "."}
        try:
            status, said = await self.commands.run(
                ctx.run_id, ctx.cid, ctx.agent_id, ws, call_id, args, judgement=judged
            )
        finally:
            if ctx.root:  # (git ignores a scratch the command made: KOLONİ's own write)
                koloni.scratch(ctx.folder, made=True)
        with self._factory() as session:
            # The newest of its call's: the merge check runs under its agent's own call, once
            # for each check. (The command as `plan_command` records it.)
            ran = session.scalar(
                select(Command)
                .where(
                    Command.run_id == ctx.run_id,
                    Command.agent_id == ctx.agent_id,
                    Command.tool_call_id == call_id,
                    Command.command == command.strip(),
                )
                .order_by(Command.created_at.desc(), literal_column("commands.rowid").desc())
            )
            if ran is None:
                return None, "", said, None
            return (
                ran.exit_code if ran.status == "exited" else None,
                ran.output or "",
                said,
                ran.status,
            )

    def _taken_now(
        self, copy: copies.Copy, ws: Workspace, files: dict, one: dict, unattended: bool
    ) -> bool:
        """Whether a file of a kept copy's card (`one`, of `files`) is taken right now (`_apply`):
        where it is not, it is marked so, shown again, or leaves the list. Only a file "ready" on
        the card - never a conflict, a file changed in the project since (`two_way` too), nor an
        older card's "merged": the user copies such a file by hand from the card's folder."""
        # (Shown again a moment ago: not what the user said yes to.)
        if one.pop("again", False) or one["state"] != "ready":
            return False
        path = one["path"]
        sides = copy.sides(path)
        found = copy.state(path, sides=sides)
        if found is None:
            # The copy holds what it was made from again: the project gets nothing.
            del files[path]
            return False
        if found[1] in ("refused", "left_out") or tuple(one["shown"]) != sides:
            _shown_again(one, _merge_file(copy, path))
            return False
        # Nobody watched its turn: what no trigger lets such a turn change stays refused.
        if unattended and (name := stands_over_later_turns(ws, path)):
            one["state"], one["note"] = "refused", NO_TRIGGER_ALLOWS.format(name=name)
            return False
        return True

    def _apply(
        self, ctx: Ctx, copy: copies.Copy, files: dict, unattended: bool = False
    ) -> set[str]:
        """Write into the project what of a kept copy's card can be taken right now (the user's
        Take in all): a file that is as the card showed it, in the project and in the copy (its
        "shown": the two digests its diff was made from) - never a conflict (`_taken_now`). Not
        taken, and marked so: a file that is not as it was shown; one whose path leads out of
        the project through a link; and, of a turn nobody watched (`unattended`), a file that
        tells later turns what they may do (`stands_over_later_turns`), with its reason. A file
        the copy no longer changes leaves the list: nothing of it was taken. A file that could
        not be written - one holding
        a secret too (`_apply_file`) - stays to be taken, with why. Nothing here waits. Returns
        the paths written."""
        ws = Workspace(ctx.folder)
        taken: set[str] = set()
        for one in list(files.values()):
            if not self._taken_now(copy, ws, files, one, unattended):
                continue
            path = one["path"]
            try:
                failure = self._apply_file(ctx, copy, ws, path)
            except Exception as exc:
                # One file's fault is not the end of the others, nor of the copy.
                failure = f"could not be taken: {exc}"
            if failure:
                one["note"] = failure
            else:
                copy.taken(path)
                one["state"], one["note"] = "applied", None
                taken.add(path)
        if taken:
            # What it was made from is different now: written down for a restart.
            with contextlib.suppress(OSError):
                copy.save()
        return taken

    def _apply_text(
        self,
        session: Session,
        ctx: Ctx,
        ws: Workspace,
        path: str,
        rows: list[FileChange],
        texts: tuple[str | None, str | None],
        files: tuple[Path, Path],
    ) -> tuple[str | None, list[tuple[str, dict]]]:
        """`_apply_file` for a file that is text on both sides (`texts`: the project's and the
        copy's; `files`: the copy's file and the project's), by the agent's records of it
        (`rows`). Why it could not be written, or None, and the events of its records."""
        (before, after), (here, there) = texts, files
        payloads: list[tuple[str, dict]] = []
        failure = None
        at, last = before, None
        for row in rows:
            # (A deletion - only a CLI with tools of its own records one - leaves
            # no file: what its record holds as "after" is not a file's text.)
            if row.before_content != at:
                row.before_content, row.before_sha = at, sha256_text(at)
                if row.kind != "delete":
                    row.kind = "create" if at is None else "modify"
            at = None if row.kind == "delete" else row.after_content
        if at != after:
            last = FileChange(
                run_id=ctx.run_id,
                agent_id=ctx.agent_id,
                tool_call_id=session.get_one(Agent, ctx.agent_id).tool_call_id,
                path=path,
                before_content=at,
                after_content=after or "",
                kind="delete" if after is None else "create" if at is None else "modify",
                before_sha=sha256_text(at),
                after_sha=sha256_text(after) or DELETED_SHA,
                status="in_copy",
            )
            session.add(last)
            rows.append(last)
        for row in rows:
            try:
                outcome = apply_change(session, ws, row, self.settings.runtime_root)
            except WorkspaceError as exc:
                outcome, failure = "failed", f"could not be written: {exc}"
            payloads.append(
                (
                    "file_change.created" if row is last else "file_change.updated",
                    file_change_out(row),
                )
            )
            if outcome != "applied":
                failure = failure or "it changed on disk while it was being written"
                break
        if failure is None:
            with contextlib.suppress(OSError):  # (its bytes are in: the mode is a nicety)
                copies.keep_mode(here, there)
            session.commit()
        return failure, payloads

    def _apply_file(self, ctx: Ctx, copy: copies.Copy, ws: Workspace, path: str) -> str | None:
        """Make one project file what the working copy's is, as change records like any
        other: the changes the agent made to it in the copy are applied one after the
        other (`apply_change`), so that each can be reverted the way a change made in
        the project can. What a command did to the file in the copy is not on record
        as a change: it is part of the change it came before, and what it did last is a
        record of its own, under the call that opened the agent. A file that is not
        text, or too large for a record, is taken as it is, without one.

        A file held for a secret when its copy was kept (`Copy.secret_held`), one holding a secret
        given in the turn - in its name, the text read here or its bytes (`_secret_in`) - and one
        that cannot be read to look is neither written nor put on record: `SECRET_IN_COPY`; a path
        through a link: `copies.OUTSIDE`. Returns why the file could not be written, or None."""
        there, here = copy.there(path), copy.here(path)
        if there is None or here is None:
            return copies.OUTSIDE  # never through a link, whatever was found before
        # shortcut: the project's file is read again here, after `_apply` compared its digest with
        # the card's - a write between the two reads goes on record as the change's start; compare
        # this text's digest with the one just checked if such a race is ever seen.
        (as_text, before), (is_text, after) = _text_of(there), _text_of(here)
        # (The very text that goes on record is looked in too: the file may change meanwhile.)
        if path in copy.secret_held or _secret_in(copy, path, seen=after):
            return SECRET_IN_COPY  # (written since its card was made, say)
        payloads: list[tuple[str, dict]] = []
        failure = None
        with self._factory() as session:
            rows = list(
                session.scalars(
                    select(FileChange)
                    .where(
                        FileChange.agent_id.in_(self._line_of(ctx.agent_id)),
                        FileChange.status == "in_copy",
                        FileChange.path == path,
                        *_made_in(copy, self._copies.get(ctx.agent_id)),
                    )
                    .order_by(FileChange.created_at, literal_column("file_changes.rowid"))
                )
            )
            if not (as_text and is_text):
                try:
                    copy.put(path)
                except OSError as exc:
                    return f"could not be written: {exc.strerror or exc}"
                for row in rows:
                    row.status, row.decided_at = "applied", now()
                session.commit()
                payloads = [("file_change.updated", file_change_out(row)) for row in rows]
            else:
                before, after = copy.ends_kept(path, before, after, rows)  # (its line ends)
                failure, payloads = self._apply_text(
                    session, ctx, ws, path, rows, (before, after), (here, there)
                )
        for kind, payload in payloads:
            self.bus.emit(ctx.cid, ctx.run_id, kind, payload)
        return failure

    def _saw(self, ctx: Ctx, ws: Workspace, path: object) -> None:
        """This agent has just read the file, or written it: what it holds now is what
        the agent knows of it."""
        found = place(ctx.folder, path)
        if found is not None:
            self._seen.setdefault(ctx.agent_id, {})[found[0]] = _digest_now(ws, found[1])

    def _has_seen(self, ctx: Ctx, path: object) -> bool:
        """Whether this agent has read the file, or written it, in its work so far."""
        found = place(ctx.folder, path)
        return found is not None and found[0] in self._seen.get(ctx.agent_id, {})

    def _as_last_seen(self, ctx: Ctx, ws: Workspace, path: str) -> bool:
        """Whether the file is as this agent last read or wrote it - or, for a file it
        never read, is not there, as it was not when the agent asked."""
        found = place(ctx.folder, path)
        if found is None:
            return True
        return self._seen.get(ctx.agent_id, {}).get(found[0]) == _digest_now(ws, found[1])

    def _off(self) -> frozenset[str]:
        """The tools switched off on the Tools page."""
        with self._factory() as session:
            return tools_off(session)

    def _caps(self, ctx: Ctx) -> tuple[str, ...]:
        """What a sub-agent this agent opens may be given at most: its own role's tiles within the
        turn's - every tool; a chat with no folder's (`PLAIN_TOOLS`), no notification where they
        are off (`_lead_tools`), a turn of plans' candidates' reads (`candidates_plans`). Never its
        opener's tiles: the Orchestrator's say only what it is offered itself. A tool switched off
        on the Tools page is taken off where tools are offered and called (`_offered`)."""
        tools = ALL_TOOLS if ctx.root is not None else PLAIN_TOOLS
        if candidates_plans.of(self, ctx.run_id):
            reads = (*PLAN_TOOLS, *candidates_plans.WEB_READS)
            tools = tuple(tool for tool in tools if tool in reads)
        with self._factory() as session:
            if ctx.root is not None and not app_settings(session).notify_desktop:
                tools = tuple(tool for tool in tools if tool != "notify")
        return tuple(tools)

    def _waiting_for(self, agent_id: str, path: str) -> dict:
        """Where an agent waits for a file another agent holds, perhaps behind another chat's
        Ready for you: the holder, its chat, and whether that chat waits for the user - whose
        answer there frees the file."""
        with self._factory() as session:
            found = session.execute(
                select(Conversation.id, Conversation.title, Run.status)
                .join(Run, Run.conversation_id == Conversation.id)
                .join(Agent, Agent.run_id == Run.id)
                .where(Agent.id == agent_id)
            ).first()
        cid, title, status = found if found is not None else (None, None, None)
        return {
            "agent_id": agent_id,
            "agent_name": self._name_of(agent_id),
            "path": path,
            "conversation_id": cid,
            "conversation_title": title,
            "asks_you": status == "waiting_approval",
        }

    async def _claim(
        self,
        ctx: Ctx,
        path: str,
        hold: "_Hold | None" = None,
        began: Callable[[], None] | None = None,
    ) -> str | None:
        """Take a file for an agent that is about to change it. It is the agent's own
        until its work is over, and nothing is waited for when it is free, the agent's
        already, or held by an agent above it in its own chain.

        Held by anyone else, the call stays open and the agent waits: it is `blocked`,
        its record says for whom and which file, and its place among the agents at work
        is free for another until the file is its own - which it then is, in the order
        the waiters came. Stop, or a budget that runs out, ends the wait at once.

        Returns None when nothing was waited for, else the name of the agent that was (of each,
        where the file passed from one to the next). ToolError when waiting would never end: the
        holder waits, by whatever way round, for this agent - or is a sub-agent below it (a CLI that
        went on beside it). A candidate holds files in its own copy, apart from the project's.
        `hold`: the place of a CLI working with its own tools, given up for the wait. `began`:
        called once, when the wait begins."""
        line = self._line(ctx)
        own = self._copy_owner(ctx) or ""
        folder = ctx.folder
        # A branch's agents hold its files apart (they meet at the merge); in the project, turns.
        apart = own if getattr(self._copies.get(own), "branch", 0) else ""
        holder = self.claims.take(folder, path, ctx.agent_id, line, apart)
        if holder is None:
            self._claims_changed(ctx.root, ctx.cid)
            return None
        if (no := self._no_wait(ctx, holder, path)) is not None:
            raise ToolError(no)  # (it would never end, or the holder's work waits on its card)
        below = self._ctxs.get(holder)
        if below is not None and self._is_above(ctx.agent_id, below):
            # Only a CLI that went on beside its sub-agent gets here (`_run_from_cli`): its
            # call would hang until the sub-agent's work is over.
            with self._factory() as session:
                over = (
                    session.scalar(select(Agent.status).where(Agent.id == holder)) in AGENT_TERMINAL
                )
            raise ToolError(
                HELD_BELOW.format(
                    path=path, name=below.name, still="" if over else ", still at work"
                )
            )
        woke = asyncio.Event()
        wait = self.claims.wait(folder, path, ctx.agent_id, line, woke.set, apart)
        waited_for = [holder]
        self._held_up[ctx.agent_id] = self._held_up.get(ctx.agent_id, 0) + 1
        try:
            # Inside, so that whatever fails here the agent is out of the line again.
            if began is not None:
                began()
            self._set_agent(
                ctx.cid,
                ctx.agent_id,
                status="blocked",
                waiting_for=self._waiting_for(holder, wait.path),
            )
            # The place is given up with the helpers every other wait uses: one count.
            self._step_aside(ctx)
            # Who waits for what is told too: two conversations that want one file are
            # shown it, and the holder's has nothing else to hear it from.
            self._claims_changed(ctx.root, ctx.cid)
            async with hold.away() if hold is not None else contextlib.nullcontext():
                while wait.state == "waiting":
                    await woke.wait()
                    woke.clear()
                    if wait.state == "waiting" and wait.holder != waited_for[-1]:
                        # The file went back to the agent its holder had it from, or
                        # on to a sub-agent of its holder.
                        waited_for.append(wait.holder)
                        self._set_agent(
                            ctx.cid,
                            ctx.agent_id,
                            waiting_for=self._waiting_for(wait.holder, wait.path),
                        )
        except asyncio.CancelledError:
            # The turn is being stopped: nothing to go back to.
            with contextlib.suppress(Exception):
                self._set_agent(ctx.cid, ctx.agent_id, waiting_for=None)
            raise
        finally:
            self.claims.leave(wait)
            self._held_up[ctx.agent_id] -= 1
            if not self._held_up[ctx.agent_id]:
                del self._held_up[ctx.agent_id]
            # Also when the wait was stopped: nobody is shown as waiting who is not.
            with contextlib.suppress(Exception):
                self._claims_changed(ctx.root, ctx.cid)
        if self._held_up.get(ctx.agent_id):
            pass  # still waiting for another file
        elif self._out.get(ctx.agent_id, 0) > 0:
            # It is also waiting for a sub-agent: `_back_to_work` takes its place.
            self._set_agent(ctx.cid, ctx.agent_id, status="waiting", waiting_for=None)
        else:
            free = (
                ctx.agent_id in self._placed
                or self._asks.get(ctx.agent_id)
                or not (self._slots[ctx.run_id].locked() or self._full(ctx))
            )
            self._set_agent(
                ctx.cid,
                ctx.agent_id,
                status="running" if free else "queued",
                waiting_for=None,
            )
            await self._settle(ctx, queued=False)
        if wait.state != "held":  # ("refused": it would never end)
            raise ToolError(self._never_ends(wait.through, path))
        return self._told_of(ctx, waited_for)

    def _record_calls(
        self,
        ctx: Ctx,
        message_id: str,
        requests: list[ToolCallRequest],
        origin: str = "koloni",
        parent: str | None = None,
    ) -> list[tuple[str, dict]]:
        """Write down the calls a model asked for, in order, under its message."""
        run_id, cid = ctx.run_id, ctx.cid
        with self._factory() as session:
            base = session.scalar(
                select(func.count()).select_from(ToolCall).where(ToolCall.run_id == run_id)
            )
            rows = [
                ToolCall(
                    run_id=run_id,
                    agent_id=ctx.agent_id,
                    message_id=message_id,
                    seq=(base or 0) + index,
                    provider_call_id=request.id,
                    name=request.name,
                    # A request's header values are kept nowhere: not here, and so in
                    # no event, snapshot or later request to a model. The call itself
                    # is run with what the agent gave (`request`, as it came).
                    arguments=web.masked(request.arguments)
                    if request.name == "http_request"
                    else request.arguments,
                    origin=origin,
                    parent_call_id=parent,
                )
                for index, request in enumerate(requests, 1)
            ]
            session.add_all(rows)
            session.commit()
            created = [(row.id, tool_call_out(row)) for row in rows]
        if ctx.own_calls is not None:
            ctx.own_calls.update(call_id for call_id, _payload in created)
        for _call_id, payload in created:
            self.bus.emit(cid, run_id, "tool_call.created", payload)
        return created

    async def _run_call(self, ctx: Ctx, call_id: str, request: ToolCallRequest) -> tuple[str, str]:
        """Run one recorded call; returns its final status and the text for the model."""
        # The project folder, or the working copy this agent changes files in. A plain chat
        # has neither, and what it may call needs neither (refused below otherwise).
        ws = self._ws(ctx) if ctx.root is not None else cast(Workspace, None)
        self._set_call(ctx.cid, call_id, status="running", started_at=now())
        self._set_agent(ctx.cid, ctx.agent_id, last_event_at=now())
        try:
            args = self._refuse_call(ctx, call_id, request)
            ws, args = await self._call_where(ctx, call_id, ws, request, args)
            if request.name in READ_TOOLS:
                output = _kept_framed(
                    ws, request.name, args, await self._read(ctx, call_id, ws, request.name, args)
                )
                status = "succeeded"
            elif request.name in WRITE_TOOLS:
                status, output = await self._write(ctx, ws, call_id, request.name, args)
            elif request.name in ("run_command", "run_skill_script"):
                status, output = await self._command_call(ctx, call_id, ws, request, args)
            else:
                status, output = await self._tool_call(ctx, call_id, ws, request, args)
        except _NobodyToAsk as exc:
            status, output = "denied", str(exc)
        except ToolError as exc:
            status, output = "failed", f"error: {exc}"
        finally:
            if request.name in ("http_request", "read_page"):
                # Decided, whichever way - or stopped: nobody is looking at a card any more.
                # Nothing raised here takes the place of the call's own end (or of a Stop).
                with contextlib.suppress(Exception), self._factory() as session:
                    _forget_secrets(session, session.get_one(ToolCall, call_id))
                    session.commit()
        # Text from outside that reads like orders: the agent is told to take it as data,
        # the user is warned - and the call goes on as it is. Of a web or MCP tool's
        # answer only what is inside its frame: the query and the address are the agent's.
        name = LOOKUP if request.name == "recall" and LOOKUP in ctx.tools else request.name
        outside = (
            ("web", WEB_WHERE[name], web.inside(output))  # (recall's pages: a lookup's)
            if name in WEB_WHERE
            else ("mcp", f"the MCP tool {request.name}", web.inside(output))
            if "__" in request.name  # (none of KOLONİ's own tools is named so)
            # (A failed one too: what the page said - a dialog, an address - ends its error.)
            else ("web", BROWSER_WHERE[request.name], output)
            if request.name in BROWSER_WHERE
            # (a server's colours off: a code between two words of a phrase hid it)
            else ("web", FILE_WHERE[request.name], plain(output))
            if request.name in FILE_WHERE
            else ("agent", AGENT_WHERE[request.name], output)
            if request.name in AGENT_WHERE
            else None
        )
        if outside and self._orders(ctx, *outside, call_id=call_id):
            output = f"{injection.NOTE}\n{output}"
        output = self._counted(ctx, call_id, request, status, output)
        # A secret given this turn is not read back another way either - out of a file a
        # command wrote it into. shortcut: hidden after a long line was cut
        # (`MAX_LINE_CHARS`), so one cut through is not; hide before cutting if that is seen.
        if hidden := self.given_spellings(ctx.run_id):
            output = raw.hide(output, hidden)
        self._set_call(ctx.cid, call_id, status=status, result=output, ended_at=now())
        return status, output

    def _copy_linked(self, ctx: Ctx, owner: str | None) -> bool:
        """Whether the working copy of `owner`'s line has the project's dependency folders linked
        in (`copies.LINKED`) - or will: its first change or command makes it.
        shortcut: such a folder deeper in the project (web/.venv) is not foreseen for the first
        command; look for it there too if that is ever needed."""
        made = self._copies.get(owner) if owner else None
        return (
            bool(made.links)
            if made
            else _links_in_copy(ctx.model)
            and any((Path(ctx.folder) / name).is_dir() for name in copies.LINKED)
        )

    def _in_copy_asks(
        self, ctx: Ctx, command: str, linked: bool, own: Path | None, cwd: str | None
    ) -> str:
        """Why a command in a working copy is asked at every level (`copy_reason`): `own` its
        tree (None: not made yet), `cwd` where in it the command runs (None: not known) - beside
        the project's worktrees as git listed them as the turn began (`_git_start`)."""
        seen = self._git_at.get(ctx.run_id) or {}
        return copy_reason(
            command,
            linked,
            ctx.folder,
            self.settings.runtime_root,
            own,
            cwd,
            [one["path"] for one in seen.get("worktrees") or []],
        )

    async def _disposable(
        self,
        ctx: Ctx,
        command: str,
        root: Path | None,
        cwd: str | None,
        in_copy: bool,
        shell: str | None = OWN_SHELL,
    ) -> dict | None:
        """What of a delete is disposable (`disposable.what`) - run in `cwd` of `root` (the project,
        or the tree of the copy it works in: `in_copy`), in `shell` (KOLONİ's own command's by
        default, `_own_shell`; a CLI's as `disposable.cli_shell` knows it) - and whether it goes
        without a card (`allowed`): the chat has a project, the app's settings allow them. None for
        no such
        delete, where the look fails, or where it runs is not known (either None: a copy not made
        yet, a CLI's folder not known or its model's word)."""
        if (
            root is None
            or cwd is None
            or ctx.root is None
            or not any(disposable.disposable_targets(command, one) for one in (POSIX, POWERSHELL))
        ):
            return None
        seen = self._git_at.get(ctx.run_id) or {}
        try:
            what = await asyncio.to_thread(
                disposable.what,
                command,
                Path(ctx.root),
                root,
                cwd,
                in_copy=in_copy,
                copies_at=copies.folders(self.settings.runtime_root),
                keep=seen.get("branch") or None,
                shell=self._own_shell(ctx) if shell == OWN_SHELL else shell,
            )
        except Exception:  # (a look that fails is no disposable delete: it goes as any command)
            log.warning("run %s: the look at a disposable delete failed", ctx.run_id, exc_info=True)
            return None
        if what is None:
            return None
        with self._factory() as session:
            project = self._project(session, ctx.cid)
            on = app_settings(session).disposable_deletes
        return {"what": what, "allowed": project is not None and on}

    def _own_shell(self, ctx: Ctx) -> str:
        """The shell KOLONİ's own command runs in (`executors.host.shell_argv`): PowerShell
        where this machine is Windows, sh elsewhere."""
        return POWERSHELL if sys.platform == "win32" else POSIX

    async def _looked_again(
        self,
        ctx: Ctx,
        command: str,
        root: Path | None,
        cwd: str | None,
        in_copy: bool,
        found: dict | None,
        judged: dict | None,
    ) -> tuple[dict | None, dict | None]:
        """A delete that goes unjudged as disposable (`found`, `_disposable`) looked at again just
        before it runs, and what it is then, with what was decided of it (`judged`): where the
        second look finds other than the first, it is no longer disposable and not run - run it
        again, and it is judged (`disposable.CHANGED`)."""
        if (
            not (found and found["allowed"])
            or await self._disposable(ctx, command, root, cwd, in_copy) == found
        ):
            return found, judged
        return None, risk_judge.not_run(disposable.CHANGED, risk_judge.RUN_AGAIN)

    def _command_context(
        self,
        ctx: Ctx,
        command: str,
        cwd: str | None,
        owner: str | None,
        linked: bool,
        own: Path | None,
    ) -> list[tuple[str, str]]:
        """What KOLONİ's gate knows of a command beside its line (`command_facts`' context facts,
        for the judge): where it runs in a working copy (`owner`; `own` its tree, None: not made
        yet), the place it names outside that copy or the project's folder (`_in_copy_asks`), a
        branch another agent's work stands on or git state the project's other work stands on
        (`_branch_asks`), an install into the project's own dependency folders linked in
        (`_shared_install`)."""
        facts = []
        copied = self._in_copy_asks(ctx, command, linked, own, cwd) if owner else ""
        if copied and copied != KILLS_BY_NAME:  # (a stop by name: the line's own fact)
            facts.append(context_fact("copy", IN_COPY, copied))
        if branch := self._branch_asks(ctx, command, bool(owner)):
            facts.append(context_fact("branch", BRANCH, "it " + branch.removeprefix("it ")))
        if installs := self._shared_install(ctx, command, bool(owner) and linked):
            facts.append(context_fact("copy", IN_COPY, installs))
        return facts

    @staticmethod
    async def _searched(command: str, root: Path, cwd: str | None) -> list[tuple[str, str]]:
        """A search of the whole folder that holds a secret file (`search_reason`), as a fact."""
        said = await asyncio.to_thread(search_reason, command, root, cwd or ".")
        return [context_fact("secret", SEARCHED, said)] if said else []

    def _shared_install(self, ctx: Ctx, command: str, linked: bool) -> str:
        """Why an agent's command in a copy with the project's dependency folders linked in
        (`linked`) is asked at every level, in any turn - it installs into them (`installs`):
        they are the project's own, and every agent's. "" otherwise. KOLONİ's own runs of the
        project's tests do not come here (`_run_in_copy`)."""
        return installs(command) if linked else ""

    async def _command_call(
        self, ctx: Ctx, call_id: str, ws: Workspace, request: ToolCallRequest, args: dict
    ) -> tuple[str, str]:
        """run_command and run_skill_script, for `_run_call`."""
        if self._command_offered_later(ctx, request, args):  # (in the background)
            return await self._command_later(ctx, call_id, request, args)
        run_id, cid = ctx.run_id, ctx.cid
        # A skill's script is a command, with the leave the user gave the skill.
        unasked = False
        if request.name == "run_skill_script":
            args, unasked = self._skill_script(ctx, args)
        # Where it runs: the project, or its working copy (made by its first command).
        owner = self._works_in(ctx)
        judged_in((made := self._copies.get(owner) if owner else None) and made.root)  # (its tree)
        linked = self._copy_linked(ctx, owner)
        planned = plan_command(ws, args, self.commands.longest(cid))
        web_off = web_off_reason(planned.command, self._off())
        # A disposable delete the user allowed goes unjudged (where it runs: a copy not made yet
        # is not known).
        place = made.root if made else None if owner else ws.root
        found = await self._disposable(ctx, planned.command, place, planned.cwd_rel, bool(owner))
        free = bool(found and found["allowed"])
        noted = self._command_facts.pop(call_id, [])  # (`_outside`'s: a folder it runs or names)
        # (a sub-agent's first command that the judge looks at gets its copy first: the judge
        # looks at the tree it runs in - K3 holds it there)
        if owner and made is None and not free and not unasked:
            line = with_cwd(planned.command, planned.cwd_rel)
            if (
                harms(line, False)
                or line_facts(line)
                or noted
                or self._command_context(ctx, planned.command, planned.cwd_rel, owner, linked, None)
            ):
                made = await self._working_copy(ctx, owner)
                judged_in(made and made.root)
                place = made.root if made else None
        context = [
            *noted,
            *self._command_context(
                ctx, planned.command, planned.cwd_rel, owner, linked, made.root if made else None
            ),
            *await self._searched(planned.command, place or ws.root, planned.cwd_rel),
        ]
        judged = None if unasked else self._limited(planned.command, planned.cwd_rel)
        if judged is None:
            judged = await self._risk_judged(
                ctx,
                planned.command,
                planned.cwd_rel,
                place or ws.root,
                context,
                exempt=unasked or free,
                # (a delete only in the scratch is no harm where it runs in the project itself)
                scratch=None if owner else ctx.root,
            )
        await self._why_on(ctx, call_id, planned.command, planned.cwd_rel, place, "", judged)

        async def in_copy(owner: str = owner or "", ws: Workspace = ws) -> Workspace:
            copy = await self._working_copy(ctx, owner)
            # (A folder outside the project is where it is, copy or not.)
            return Workspace(copy.root, copy.links, ws.also) if copy else ws

        # git's hooks and config as the turn's first command finds them (a pull request's push
        # asks where they changed: `_pr_held`).
        if ctx.root and run_id not in self._git_at_start:
            held = await asyncio.to_thread(standing_files, ctx.root)
            self._git_at_start.setdefault(run_id, _git_parts(held, Path(ctx.root)))
        found, judged = await self._looked_again(
            ctx, planned.command, place, planned.cwd_rel, bool(owner), found, judged
        )
        started_ns = time.time_ns()
        try:
            status, output = await self.commands.run(
                run_id,
                cid,
                ctx.agent_id,
                ws,
                call_id,
                args,
                ask=not unasked,
                where=in_copy if owner else None,
                web_off=bool(web_off),
                judgement=judged,
                disposable=found,
                seen=made.root if made else None,  # (the copy the judge looked at, made)
            )
        finally:
            if ctx.root:  # (git ignores a scratch the command made: KOLONİ's own write)
                koloni.scratch(ctx.folder, made=True)
        if push_judge.settled(judged):  # (a push that went: the answer's `gone`)
            self._went(ctx, call_id=call_id)
        # What it made (where it ran: its line's copy, made by this very command
        # maybe). shortcut: by when files were written - in the project, another agent's
        # command or a Take in at the same moment is put down to it too; a server
        # (keep_running) is looked at once it is up.
        # Snapshot per command if any of it is seen.
        made_in = self._copies.get(owner) if owner else None
        if status != "denied" and (made_in is not None or not owner):
            root = made_in.root if made_in else ws.root
            await self._record_made(
                ctx, root, await asyncio.to_thread(views.made_since, root, started_ns), made_in
            )
        if owner and self._copies.get(owner) is not None:
            output += self._told_of_copy(ctx, owner)
        return status, output

    async def _tool_call(
        self, ctx: Ctx, call_id: str, ws: Workspace, request: ToolCallRequest, args: dict
    ) -> tuple[str, str]:
        """The rest of `_run_call`'s tools, in its order: a name an earlier one takes is not
        looked at here (the same goes for each part after this one)."""
        if request.name == "spawn_agent":
            status, output = await self._spawn(ctx, call_id, args)
        elif request.name == "create_role":
            status, output = await self._create_role(ctx, call_id, args)
        elif request.name == LEARN:
            status, output = await self._learn(ctx, args)
        elif request.name in (LOOKUP, "recall"):  # (one look-up, either name)
            status, output = "succeeded", await self._look_up(ctx, request.name, args)
        elif request.name == "add_skill":
            status, output = await self._add_skill(ctx, call_id, args)
        elif request.name == "use_skill":
            status, output = "succeeded", self._use_skill(ctx, args)
        elif request.name == "ask_folder":
            status, output = await self._ask_folder(ctx, call_id, args)
        elif request.name == "ask_secret":
            status, output = await self._ask_secret(ctx, call_id, args)
        else:
            status, output = await self._tool_call_2(ctx, call_id, ws, request, args)
        return status, output

    async def _tool_call_2(
        self, ctx: Ctx, call_id: str, ws: Workspace, request: ToolCallRequest, args: dict
    ) -> tuple[str, str]:
        """`_tool_call`, its part 2."""
        if request.name == "ask_user" and (unread := self._unread_messages(ctx)):
            # (Denied, not failed: asked again once it has read them, it is no failure.)
            status, output = "denied", USER_WROTE.format(words="\n".join(map(quoted, unread)))
        elif request.name == "ask_user" and not ctx.depth and self._card_decides(ctx, args):
            # (Only the Orchestrator's own question is the user's card, not a sub-agent's.)
            status, output = "denied", CARD_DECIDES
        elif request.name == "ask_user":
            # The Orchestrator's own question waits for the user; the Orchestrator answers only
            # its sub-agents'.
            status, output = await self._agents_question(ctx, call_id, args)
        elif request.name == "message_agent":
            status, output = await self._message(ctx, call_id, args)
        elif request.name == "discuss":
            status, output = await self._discuss(ctx, call_id, args)
        else:
            status, output = await self._tool_call_3(ctx, call_id, ws, request, args)
        return status, output

    async def _tool_call_3(
        self, ctx: Ctx, call_id: str, ws: Workspace, request: ToolCallRequest, args: dict
    ) -> tuple[str, str]:
        """`_tool_call`, its part 3."""
        if request.name == "post_note":
            status, output = "succeeded", self._post_note(ctx, args)
        elif request.name == "read_notes":
            status, output = "succeeded", self._read_notes(ctx)
        elif request.name == "remember":
            # What is kept rests on the project's files, not on a copy's.
            status, output = "succeeded", self._remember(ctx, Workspace(ctx.folder), args)
        elif request.name in BACKLOG_TOOLS:
            status, output = "succeeded", self._backlog(ctx, request.name, args)
        elif request.name == "show":
            status, output = "succeeded", self._show(ctx, ws, args)
        elif request.name == "diagram_image":
            status, output = "succeeded", await self._diagram(ctx, ws, call_id, args)
        elif request.name == "view_image":
            status, output = "succeeded", self._view_image(ctx, ws, call_id, args)
        elif request.name == "report_git" and self._reports_git(ctx):
            status, output = "succeeded", self._report_git(ctx, args)
        elif request.name == "read_attachment":
            status, output = "succeeded", self._read_attachment(ctx, args)
        else:
            status, output = await self._tool_call_4(ctx, call_id, ws, request, args)
        return status, output

    async def _tool_call_4(
        self, ctx: Ctx, call_id: str, ws: Workspace, request: ToolCallRequest, args: dict
    ) -> tuple[str, str]:
        """`_tool_call`, its part 4."""
        if request.name == "recall_output":
            status, output = "succeeded", self._recall_output(ctx, args)
        elif request.name == "read_status":  # (the Orchestrator's own)
            status, output = "succeeded", await self._read_status(ctx)
        elif request.name in SERVING_TOOLS:
            status, output = "succeeded", await self._serving_call(ctx, request.name, args)
        elif request.name in AT_WORK_TOOLS:  # (beside the turn's agents)
            status, output = await self._at_work_call(ctx, call_id, request)
        elif request.name in BROWSER_TOOLS:
            status, output = "succeeded", await self._browser(ctx, ws, call_id, request.name, args)
        elif request.name in WEB_SCHEMAS:
            status, output = await self._web(ctx, call_id, request.name, args)
        elif (found := self._mcp(ctx).get(request.name)) is not None:
            # Held to the agent's own servers here, not only when they are offered:
            # no check above knows a name that is not one of KOLONİ's own tools.
            status, output = await self._mcp_call(
                ctx, call_id, request.name, *found, request.arguments, args
            )
            if ctx.root:  # (a server may make the scratch by its full path)
                koloni.scratch(ctx.root, made=True)
        else:
            raise ToolError(f"unknown tool: {request.name}")
        return status, output

    def _refuse_call(self, ctx: Ctx, call_id: str, request: ToolCallRequest) -> dict:
        """`_run_call`'s checks before anything is asked or run: each refuses by raising."""
        run_id, cid = ctx.run_id, ctx.cid
        if ctx.root is None and request.name not in (
            *PLAIN_TOOLS,
            "use_skill",
            "read_attachment",
            "recall_output",
        ):
            # Whatever it was offered: a plain chat has nothing that needs a folder.
            raise ToolError(f"{request.name} is not available: {NO_FOLDER}")
        if request.cut:
            raise ToolError(
                "this call was cut off at the output limit and was not run: ask for "
                "it again, in smaller parts if it was long"
            )
        args = parse_arguments(request.arguments)
        self._review_refuses(ctx, request.name)  # (a plan's candidate only reads)
        # The turn's canary, looked for before anything is asked or run. (Its output is not
        # looked at: reading the environment is no sending out, and the key is hidden there as any
        # secret is.)
        if (
            (canary := self._canaries.get(run_id))
            and (request.name in CANARY_WATCHED | CANARY_COMMANDS or "__" in request.name)
            and sends_canary(request.arguments, canary, request.name in CANARY_COMMANDS)
        ):
            self._set_call(cid, call_id, status="denied", result=CANARY_REFUSED, ended_at=now())
            self._over_budget(run_id, CANARY_STOPPED)
            raise asyncio.CancelledError  # (here, as `_hold_to_limit` does: not at a later wait)
        # (recall and lookup are one look-up, held as either - `_look_up`)
        held = {"recall", LOOKUP} if request.name in ("recall", LOOKUP) else {request.name}
        # (show and recall_output are every agent's at its own work, and no role's: not an
        # answer's either)
        if ctx.answering and (
            request.name in ALL_TOOLS
            and not held & set(ctx.tools)
            or request.name in ("show", "recall_output")
        ):
            if ctx.discussion:
                raise ToolError(
                    f"{request.name} is not available while you are in a discussion: "
                    "you can read files and speak, nothing more"
                )
            raise ToolError(
                f"{request.name} is not available while answering a message: you can "
                "read files and reply, nothing more"
            )
        if request.name == "remember" and ctx.in_turn and not ctx.answering:
            raise ToolError(
                "remember is not available in a turn taken on another agent's "
                "message: nothing is written into the memory there"
            )
        # (show is every agent's at its own work: a role's list does not grant it)
        role_tool = request.name in ALL_TOOLS and request.name != "show"
        if role_tool and not held & set(ctx.tools):
            raise ToolError(f"{request.name} is not available to the {ctx.role} role")
        if request.name in self._off():  # (offered before it was switched off)
            raise ToolError(f"{request.name} is not available")
        return args

    async def _call_where(
        self, ctx: Ctx, call_id: str, ws: Workspace, request: ToolCallRequest, args: dict
    ) -> tuple[Workspace, dict]:
        """Where `_run_call`'s call reads, writes or runs (`_plain_read`, `_outside`)."""
        if ctx.root is None and request.name in PLAIN_READS:
            ws, args = await self._plain_read(ctx, call_id, request.name, args)
        elif (
            request.name in READ_TOOLS
            or request.name in WRITE_TOOLS
            or (request.name == "run_command")
        ):
            # "~" and %USERPROFILE% are the home folder, as in a chat with no folder: not a
            # folder named "~" in the project, behind a card that names ~/.codex.
            if isinstance(args.get("path"), str):
                args = {**args, "path": home_of(args["path"])}
            if request.name == "run_command" and ctx.part and not args.get("cwd"):
                # A part's agent runs it in its part's folder - in its copy, the copy's - unless it
                # names one. (Before anything judges the cwd: all of it judges this one.)
                args = {**args, "cwd": ctx.part}
            ws = await self._outside(ctx, call_id, ws, request.name, args)
        return ws, args

    def _orders(
        self, ctx: Ctx, source: str, where: str, text: str, call_id: str | None = None
    ) -> bool:
        """Whether text from outside reads like orders to the agent; if it does, the user
        is warned (`injection.warn`). Nothing is kept from the agent either way."""
        rules = injection.scan(text, source)
        self._warn(ctx, rules, source, where, call_id)
        return bool(rules)

    def _warn(
        self, ctx: Ctx, rules: list[str], source: str, where: str, call_id: str | None = None
    ) -> None:
        """Warn the user of text from outside that reads like orders (`rules`), if any."""
        if rules:
            # (A warning that cannot be written stops nothing either.)
            with contextlib.suppress(Exception):
                injection.warn(
                    self._factory,
                    self.bus,
                    ctx.cid,
                    ctx.run_id,
                    ctx.agent_id,
                    rules,
                    source,
                    where,
                    call_id,
                )

    def _touch(self, ctx: Ctx) -> None:
        """A CLI said something or did something with its own tools: its time goes on
        record, at most every half a minute - so its node's "last step N s ago" may be that much
        behind; quiet past 5 minutes (past 20 inside a tool), the node counts in minutes."""
        self._slow(ctx)  # (at every word, not every half a minute)
        at = time.monotonic()
        if at - self._touched.get(ctx.agent_id, float("-inf")) >= 30:
            self._touched[ctx.agent_id] = at
            self._set_agent(ctx.cid, ctx.agent_id, last_event_at=now())

    def _counted(
        self,
        ctx: Ctx,
        call_id: str,
        request: ToolCallRequest,
        status: str,
        output: str,
        own: bool = False,
    ) -> str:
        """A call's result with what was counted of it at the end (`app.toolbox.signs`): from the
        third time on, a fact the agent is told, on its record for whoever looks. `own`: a
        command a CLI ran with its own tools - counted the same way and on its record, but
        apart from KOLONİ's own calls, so it never adds to a count that stops the CLI; the
        CLI has its result already.
        shortcut: what else a CLI does with its own tools (reads, edits) is not counted:
        no result of a read is seen, and an edit is a change, which starts counts again."""
        counts = (self._own_counts if own else self._counts).setdefault(
            ctx.agent_id, signs.Counts()
        )
        name, arguments = request.name, request.arguments
        with self._factory() as session:
            # The changes on record, in a copy or taken in: a sub-agent's own - never a
            # sibling's -, and the Orchestrator's turn's (a sub-agent's moves it).
            stamp = tuple(
                session.execute(
                    select(func.count(), func.max(FileChange.decided_at)).where(
                        FileChange.run_id == ctx.run_id,
                        FileChange.agent_id == ctx.agent_id if ctx.depth else true(),
                        FileChange.status.in_(("applied", "in_copy")),
                    )
                ).one()
            )
            code = (
                session.scalar(select(Command.exit_code).where(Command.tool_call_id == call_id))
                if name == "run_command" and status == "succeeded"
                else None
            )
            call = session.get(ToolCall, call_id)
            step = call.message_id if call else None
        earlier = None
        if stamp != counts.stamp:
            if counts.stamp is not None and stamp[0] > counts.stamp[0]:
                self._moved(ctx)  # (a file of its own changed)
            counts.stamp = stamp
            earlier = counts.changed()
            counts.moved()
        # (A command that keeps running has no exit code yet: not a failure.)
        failed = status == "failed" or (
            name == "run_command" and status == "succeeded" and code not in (0, None)
        )
        self._idle_counted(ctx, counts, request, status == "succeeded", failed, output, step)
        found = None
        if failed:
            found = counts.failed(name, arguments, output)
            if name == "edit_file":
                output += counts.missed_edit(arguments)
        elif status == "succeeded" and (
            name in WRITE_TOOLS or name in ("spawn_agent", "message_agent") or name == "run_command"
        ):
            earlier = counts.changed() or earlier
        elif status == "succeeded" and name in READ_TOOLS:
            found = counts.read(name, arguments, output)
        fields: dict = {"last_event_at": now()}
        if found or earlier:
            fields["sign"] = found or earlier
        self._set_agent(ctx.cid, ctx.agent_id, **fields)
        if not own:
            self._stop_if_stuck(ctx, counts, found, call_id)
        if found is None:
            return output
        return f"{output}\n\n[Counted by KOLONİ: {found['text']}]"

    def _idle_counted(
        self,
        ctx: Ctx,
        counts: signs.Counts,
        request: ToolCallRequest,
        succeeded: bool,
        failed: bool,
        output: str,
        step: str | None,
    ) -> None:
        """`_counted`'s part for the call: in its agent's `idle` count (an agent opened, a message
        to one not written to of late, a move), and what of it is real progress - of the turn
        and its agent (`_moved`), or of its agent's own work alone (`_agent_moved`)."""
        name, arguments = request.name, request.arguments
        if counts.heard(name, arguments, output, step):
            self._agent_moved(ctx)  # (a new call: its clock, and the turn's `_progress_due`)
        if name == "run_command" and succeeded and counts.passed(arguments, failed):
            self._moved(ctx)  # (a command that failed passed)
        if name == "spawn_agent" and succeeded:
            counts.moved()
            self._moved(ctx)  # (an agent finished its work)
        elif name == "message_agent" and succeeded:
            counts.wrote_to(arguments)

    def _stop_if_stuck(
        self, ctx: Ctx, counts: signs.Counts, found: dict | None, call_id: str
    ) -> None:
        """`_counted`: every agent going round in circles (`signs.Counts.going_round`) - a
        sub-agent, and the Orchestrator, which counts no steps - stops once the calls of its step
        have run (`_circled`): told once, then a sub-agent ends failed and its opener hears why;
        the Orchestrator ends, or asks."""
        if (why := counts.going_round(found)) is not None:
            self._stuck[ctx.agent_id] = signs.circling(why)
            self._circling[ctx.agent_id] = call_id

    def _not_in_yet(self, session, ctx: Ctx) -> list[str]:
        """The agents this one opened whose work waits in a copy of its own, not in the
        project yet - changed there (the copy is made at its first change), its call not
        returned: at work, or its Take in to come. Only the Orchestrator's helpers each have
        one; where the Orchestrator works in a copy (`_works_in`: a side's, a branch's,
        a night's job's or a Fix it turn) all work in it, which a check reads: none is listed.
        (Opened together in one reply, none has changed anything yet: they work at once.)
        A check opened meanwhile is told them, and where a finished one's work is read
        (`spawn_mixin.CHECK_BESIDE`, G41): no refusal."""
        if ctx.depth or self._works_in(ctx) is not None:
            return []
        return [
            name
            for agent_id, name in session.execute(
                select(Agent.id, Agent.name)
                .join(ToolCall, ToolCall.id == Agent.tool_call_id)
                .where(
                    Agent.run_id == ctx.run_id,
                    Agent.parent_agent_id == ctx.agent_id,
                    ToolCall.status.in_(("pending", "running")),
                )
                .order_by(Agent.created_at)
            )
            if self._copies.get(agent_id) is not None
        ]

    def _tells_findings(self, session, ctx: Ctx) -> bool:
        """Whether a sub-agent is told to end its report with findings (`FINDINGS_PROMPT`; on
        Claude Code, to hand it back in REPORT_SCHEMA): of a check role, at its task - not in a
        turn on a message, whose report is not read."""
        kind_of = find_role(session, ctx.role)
        return ctx.depth > 0 and not ctx.in_turn and kind_of is not None and kind_of.kind == "check"

    def _found(self, child: Ctx, report: str | None) -> list | None:
        """The findings in a check role's report; None: none were looked for, or the report gave
        none to read (empty, or no Findings section) and nothing on record holds it."""
        given = self._schema_reports.get(child.agent_id)  # (handed back in its schema)
        if not report and given is None:
            return None
        with self._factory() as session:
            kind_of = find_role(session, child.role)
            if kind_of is None or kind_of.kind != "check":
                return None
            roles = self._open_roles(session, child)
            agents = {
                agent.name.casefold(): shown_name(agent.role_name)
                for agent in session.scalars(select(Agent).where(Agent.run_id == child.run_id))
            }
            found, before = (
                _handed_findings(given, roles, agents)
                if given is not None
                else (_findings(report or "", roles, agents), _failing_before(report or ""))
            )
            held = [] if _blocking(found) else self._failing_held(session, child, before)
            return [*(found or []), *held] if held else found

    def _failing_held(self, session, child: Ctx, before: list[str]) -> list[dict]:
        """A test run of its own that failed (and no later pass of that line or whole run of its
        tool cleared: `ledger.failed_tests`) is a blocking finding - unless every test it names as
        failing is one the report says was failing before (`ledger.covered`)."""
        ran = ledger.failed_tests(session, child.agent_id)
        if ran is None or ledger.covered(ran, before):
            return []
        return [{"what": ledger.failed_line(ran), "kind": "test", "role": None, "blocking": True}]

    @staticmethod
    async def _changed_nothing(made: copies.Copy) -> bool:
        """Whether a candidate's copy holds no change; False where it cannot be read."""
        try:
            return not await asyncio.to_thread(made.changes, dict(made.base), dict(made.names))
        except OSError:
            return False

    async def _ask_folder(self, ctx: Ctx, call_id: str, args: dict) -> tuple[str, str]:
        """An agent asks, with why, for a folder outside the project to read in or to read and write
        in: the user decides on the card - "Add to this chat" puts it on the conversation's list
        with that access, "This time" lends it to this agent alone; the agent itself never puts one
        on any list. Refused, nobody asked: a why missing or too long, no existing folder KOLONİ
        opens, one in the project, any for a CLI in a working copy, and one too wide not open
        already (a drive's root or right under one, one holding the project, or right under the home
        folder or its parent); one open already is said so, unasked."""
        path, access, why = args.get("path"), args.get("access"), args.get("why")
        if not isinstance(path, str) or not path.strip():
            raise ToolError("path: give the folder's full path")
        if access not in ("read", "write"):
            raise ToolError('access: "read" or "write"')
        if not isinstance(why, str) or not why.strip() or len(why) > MAX_WHY_CHARS:
            raise ToolError(f"why: say in at most {MAX_WHY_CHARS} characters what it is for")
        who = getattr(ctx.model, "label", "") if getattr(ctx.model, "native", False) else ""
        if who and self._copy_of(ctx) is not None:
            # Its outside reads are refused there and it is given no folder (`_approve`,
            # `_native_work`): a yes would open nothing it can reach.
            raise ToolError(
                f"you work in a working copy: {who} is let nowhere outside it, "
                "so no folder can be given to you here"
            )
        try:
            folder = listed_folder(path)
        except (WorkspaceError, OSError) as exc:
            raise ToolError(str(exc)) from None
        self._not_the_store(path, folder, holds=False)
        if Workspace(ctx.folder).is_own(folder):
            # An Orchestrator once offered to ask for the project to write work kept in a copy.
            raise ToolError(
                f"{path!r} is in the project: you work there already. What agents "
                "changed in a working copy goes into the project only by the "
                "user's Take in - never ask for the project to write it there"
            )
        listed = [Path(f) for f in self._also_in(ctx, write=access == "write")]
        verb = "read in" if access == "read" else "read and write in"
        if any(folder == f or folder.is_relative_to(f) for f in listed):
            return "succeeded", f"you may {verb} {folder} already"
        # One click must not open what holds many projects and their secrets: the project's
        # own parents, the home folder's (Documents, OneDrive, source), C:\Users\Public, or
        # what lies in a drive's root (C:\ProgramData). The user may still add one by hand.
        if too_wide(folder, Path(ctx.folder)):
            raise ToolError(
                f"{folder} is too wide to ask for: it holds the project or other "
                "folders of the user's. Ask for a folder inside it instead; the "
                "user can add this one themselves from the folder button"
            )
        write, read = self._lists(ctx)
        # (On the card: a CLI works there with its own tools once it is on the chat's list.)
        handed = (
            bool(who) and access == "write" and _handed(str(folder), [*write, str(folder)], read)
        )
        kept = (
            await self._ask_outside(
                ctx,
                call_id,
                path,
                folder,
                access,
                why=NATIVE_FOLDER_CARD.format(who=who) if handed else None,
            )
            == "folder"
        )
        # A CLI is handed its folders only as it starts, and only those `_add_dirs` gives (none
        # to read in only, none that holds a place never opened); until then what it does
        # there reaches KOLONİ as a request (`_approve`).
        # shortcut: not measured with the real CLIs; Claude Code's Bash may still refuse to
        # `cd` there until its next start - say so if that is seen.
        reach = (
            ""
            if not who
            else (
                f". {who} is given it as a folder of its own from its next turn; until then it "
                "asks KOLONİ each time it goes there"
                if kept and handed
                else f". {who} is not given it as a folder of its own: it asks KOLONİ each time "
                "it goes there"
            )
        )
        if kept:
            return "succeeded", (
                f"approved: you may {verb} {folder} from now on, in this conversation{reach}"
            )
        self._lent.setdefault(ctx.agent_id, {})[str(folder)] = access
        return "succeeded", (
            f"approved for this agent only: you may {verb} {folder} for the "
            f"rest of your work; any other agent asks again{reach}"
        )

    async def _ask_secret(self, ctx: Ctx, call_id: str, args: dict) -> tuple[str, str]:
        """An agent asks, with why, for a secret by its variable's name: the user types it on a
        card, kept in memory for this turn and forgotten when it ends (`_forget_turn`) - for the
        environment of the turn's commands only (`CommandRunner.secrets`). Neither the record nor a
        model is ever given the value. Refused for an agent without run_command or a CLI on its own
        tools, a why missing or too long, and a name not of capitals, digits and _ (no digit first,
        at most 100), KOLONİ's own (KOLONI_*) or one that changes what runs (`RUNS_BY`). A no denies
        the call (`_NobodyToAsk`)."""
        name, why = args.get("name"), args.get("why")
        # shortcut: not for a CLI working with its own tools - its shell's environment is set
        # when it starts; hand the value on there if a native agent ever needs one.
        if "run_command" not in ctx.tools or getattr(ctx.model, "native", False):
            raise ToolError("ask_secret is only for an agent that runs commands with run_command")
        if (
            not isinstance(name, str)
            or not SECRET_NAME.fullmatch(name)
            or name.startswith("KOLONI_")
        ):
            raise ToolError(
                "name: a variable's name in capitals, digits and _, e.g. "
                "STRIPE_API_KEY - and none of KOLONİ's own (KOLONI_*)"
            )
        if RUNS_BY.fullmatch(name):
            raise ToolError(
                f"name: {name} changes what runs, or how (a path, a program's "
                "options, a proxy, git's or Docker's settings): it is not a secret "
                "to be given. Ask for the key itself, e.g. GITHUB_TOKEN"
            )
        if not isinstance(why, str) or not why.strip() or len(why) > MAX_WHY_CHARS:
            raise ToolError(f"why: say in at most {MAX_WHY_CHARS} characters what it is for")
        future: asyncio.Future[str] = asyncio.get_running_loop().create_future()
        self._secret_asks[call_id] = (ctx.run_id, name, future)
        self._set_call(ctx.cid, call_id, status="pending")
        self._update_run(ctx.run_id, ctx.cid, status="waiting_approval")

        def resolved(*_heard) -> None:
            if self._secret_asks.pop(call_id, None) is not None:
                self._set_call(ctx.cid, call_id, status="running")

        try:
            word = await self._users_word(ctx, future, resolved)
        finally:
            resolved()
            self._update_run(ctx.run_id, ctx.cid, status="running")
        if word == "reject":
            raise _NobodyToAsk(SECRET_DENIED.format(name=name))
        return "succeeded", SECRET_GIVEN.format(name=name)

    def give_secret(self, call_id: str, value: str | None) -> bool:
        """The user's word on an ask_secret card: the value, or None for no; a value for a turn
        that is over is not kept. False if nothing waits for it."""
        asked = self._secret_asks.get(call_id)
        if asked is None or asked[2].done():
            return False
        run_id, name, future = asked
        # (Nothing is kept for a turn that is over: it would never be dropped.)
        if value is not None and (self.is_active(run_id) or self._living.get(run_id)):
            self._secrets_given.setdefault(run_id, {})[name] = value
            raw.read_again()
        future.set_result("reject" if value is None else "given")
        return True

    def given_spellings(self, run_id: str | None = None) -> list[str]:
        """The secrets given on a card in a turn, and its planted canary - in every one at work,
        without `run_id` - as they are looked for (`spellings_of`)."""
        turns = [self._secrets_given.get(run_id, {})] if run_id else self._secrets_given.values()
        planted = [self._canaries.get(run_id, "")] if run_id else self._canaries.values()
        return spellings_of(
            [*(value for given in turns for value in given.values()), *filter(None, planted)]
        )

    def _card_decides(self, ctx: Ctx, args: dict) -> bool:
        """Whether an ask_user offers a Take in card's own words (Take in, Discard, Apply,
        Merge) while such a card waits in the chat: a merge asked or a copy kept - of any turn,
        as an earlier turn's kept copy shows the same card - or once this turn has had one at
        all (seen live: after the user rejected the card the Orchestrator offered Take in again).
        shortcut: by the options' leading words, so a real "Apply ... / Merge ..." question of
        another kind is refused while a card waits or once this turn had one; match the card's
        own options if that is seen."""
        options = args.get("options")
        if not isinstance(options, list) or not any(
            isinstance(one, str) and CARD_ACTIONS.match(one) for one in options
        ):
            return False
        with self._factory() as session:
            return (
                session.scalar(
                    select(Merge.id)
                    .join(Run, Run.id == Merge.run_id)
                    .where(
                        Run.conversation_id == ctx.cid,
                        or_(
                            Merge.run_id == ctx.run_id,
                            Merge.status == "pending",
                            and_(Merge.status == "interrupted", Merge.kept_in.is_not(None)),
                        ),
                    )
                    .limit(1)
                )
                is not None
            )

    def _planted(self, run_id: str) -> dict[str, str]:
        """What a turn's commands get that no agent is told of: its canary, a planted test key."""
        return {CANARY: self._canaries[run_id]} if run_id in self._canaries else {}

    async def _read(self, ctx: Ctx, call_id: str, ws: Workspace, name: str, args: dict) -> str:
        """Run a read tool off the event loop; a Stop mid-read still records its result.
        A file that was read is from here on known to the agent as it was read."""
        cid = ctx.cid
        # (A plain chat's file is nobody's to claim: it has no folder.)
        found = (
            place(ctx.folder, args.get("path"))
            if name == "read_file" and ctx.root is not None
            else None
        )
        stop = threading.Event()

        def look() -> tuple[str, str | None]:
            # What the agent is shown and the digest kept of it are of one and the same
            # content: another agent may write the file at any moment, and a digest
            # taken afterwards would be of a file this agent never saw.
            before = _digest_now(ws, found[1]) if found else None
            shown = run_read_tool(ws, name, args, self.settings.search_seconds, stop)
            # A CLI's settings: keys it holds, by their shape, hidden. A search's matching
            # lines (read_file of a file that shows a key waits on its card: `_outside`): only
            # the keys read_file asks about - masked, not asked: a search's lines are not
            # written back whole, and its code lines stay as they are, to be edited from.
            # shortcut: a CLI's own Read and Grep (Claude Code's, Copilot's) are held by the
            # file's name only, and Codex's own reads not at all; gate them by what a file
            # holds if a key is seen to pass there.
            if ws.granted is not None:
                shown = OutputMask(()).hide(shown)
            elif name == "search":
                shown = hide_keys(shown)
            after = _digest_now(ws, found[1]) if found else None
            return shown, before if before == after else "changed while it was read"

        task = asyncio.ensure_future(asyncio.to_thread(look))
        try:
            shown, digest = await asyncio.shield(task)
            if found is not None:
                self._seen.setdefault(ctx.agent_id, {})[found[0]] = digest
            return shown
        except asyncio.CancelledError:
            # The read is already running and cannot be taken back: let it finish and
            # write down what it returned before the run stops. A search is not waited
            # for: its process is ended (`Workspace.search`), and that is its result.
            stop.set()
            hidden = self.given_spellings(ctx.run_id)  # (taken before the turn drops them)
            try:
                self._set_call(
                    cid,
                    call_id,
                    status="succeeded",
                    result=raw.hide((await task)[0], hidden),
                    ended_at=now(),
                )
            except ToolError as exc:
                self._set_call(
                    cid, call_id, status="failed", result=f"error: {exc}", ended_at=now()
                )
            raise

    async def _write(
        self, ctx: Ctx, ws: Workspace, call_id: str, name: str, args: dict
    ) -> tuple[str, str]:
        """Record a file change, get it decided and apply it: asked where the file stands over
        later turns, but an instruction file (`standing_asks`) - never in a working copy, asked
        when it is taken in. Returns the
        tool call's final status and the result text for the model."""
        run_id, cid = ctx.run_id, ctx.cid
        standing = stands_over_later_turns(ws, args.get("path"))
        try:
            planned = plan_write(ws, name, args)
        except AlreadyApplied as exc:
            return "succeeded", str(exc)
        outside = self._write_place(ctx, name, planned)
        # The file is this agent's from here until its work is over - through the
        # user's decision too, where one is asked for. Held by another agent, the call
        # waits here, before any change is put on record.
        waited = await self._claim(ctx, planned.path)
        # A sub-agent changes files in a working copy, made at the first change of its
        # line (`app.workspace.copies`): there no change is asked about - the user is asked once,
        # for all of it, when the copy is taken into the project.
        owner = self._works_in(ctx)
        copy = await self._working_copy(ctx, owner) if owner and not outside else None
        if copy is not None:
            ws = self._copy_ws(copy, planned)
        read = self._has_seen(ctx, planned.path)
        # Not written over what another agent left: the agent looks first. After a wait
        # that goes for every change; without one, for a whole write of a file the agent
        # has read - `edit_file` is made on what the file holds now, or fails for not
        # finding its piece, and a file never read is written with no such look.
        if (waited or (read and name == "write_file")) and not self._as_last_seen(
            ctx, ws, planned.path
        ):
            if not waited:
                return "failed", NOT_AS_READ.format(path=planned.path)
            said = READ_AGAIN if read else READ_FIRST
            return "failed", said.format(name=waited, path=planned.path)
        if waited or copy is not None:
            try:
                planned = plan_write(ws, name, args)
            except AlreadyApplied as exc:  # (by the agent it waited for, or in its copy)
                return "succeeded", str(exc)
        with self._factory() as session:
            change = FileChange(
                run_id=run_id,
                agent_id=ctx.agent_id,
                tool_call_id=call_id,
                path=planned.path,
                kind=planned.kind,
                before_content=planned.before,
                after_content=planned.after,
                before_sha=sha256_text(planned.before),
                after_sha=sha256_text(planned.after),
            )
            session.add(change)
            session.commit()
            change_id, payload = change.id, file_change_out(change)
        self.bus.emit(cid, run_id, "file_change.created", payload)

        decision = "approve"
        # Such a file is asked about, as a secret is (in a copy: when the copy is taken, `_apply`)
        # - but an instruction file alone (`standing_asks`).
        # shortcut: its card is the plain diff card and does not say why it is asked
        # (FileChange has no reason field), add one if users are puzzled by it.
        if standing_asks(standing) and copy is None:
            future: asyncio.Future[str] = asyncio.get_running_loop().create_future()
            self._decisions[change_id] = future
            self._update_run(run_id, cid, status="waiting_approval")
            try:
                decision = await self._users_word(ctx, future, self._change_heard(ctx, change_id))
            finally:
                self._decisions.pop(change_id, None)
                self._update_run(run_id, cid, status="running")

        # No await between writing the file and recording the outcome: the change
        # is either recorded as decided or was never started.
        outcome, failure, payload = self._write_decided(change_id, decision, ws, copy)
        self.bus.emit(cid, run_id, "file_change.updated", payload)
        if outcome == "applied":
            self._saw(ctx, ws, planned.path)
            if copy is None:
                # (A write that made the scratch: git ignores it from now. The
                # write stays on record for its card and undo; no list of the turn's shows it.)
                koloni.scratch(ctx.folder, made=True)
            # (In a copy: beside a CLI that works in the same one, as a sub-agent may.)
            await self._seen_by_watchers(ctx, {planned.path}, copy)
        return self._write_said(ctx, planned, outcome, failure, copy, owner)

    def _write_place(self, ctx: Ctx, name: str, planned: PlannedChange) -> bool:
        """Whether a write (`_write`) is of a file outside the project; refused, with why,
        where the agent may not write the file there."""
        # A file outside the project is written where it is: a copy has none of it (the user
        # said yes to it, on its card).
        # shortcut: and no claim holds it (claims are of project files) - two agents may
        # write it at once; claim it by its full path if that is ever seen.
        # (An agent of one part writes any of the project's files: its branch holds them all, K2.)
        return Path(planned.path).is_absolute()

    def _copy_ws(self, copy: copies.Copy, planned: PlannedChange) -> Workspace:
        """Where a write (`_write`) is made in a working copy; refused where it has no place."""
        ws = copy.workspace()
        # Not what would never reach the project: a folder shared with it, or one
        # that is left out of a copy.
        parts = planned.path.split("/")
        left_out = copies.under(parts, copies.NOT_COPIED)
        if left_out:
            raise ToolError(NOT_IN_A_COPY.format(path=planned.path, name=left_out))
        if not ws.is_own(ws.resolve(planned.path)) or copies.under(parts, copies.LINKED):
            raise ToolError(SHARED_WITH_PROJECT.format(path=planned.path))
        return ws

    def _write_decided(
        self, change_id: str, decision: str, ws: Workspace, copy: copies.Copy | None
    ) -> tuple[str, str, dict]:
        """A change (`_write`) written, or on record as turned down: what came of it, why it
        failed, and its record's event."""
        failure = ""
        with self._factory() as session:
            change = session.get(FileChange, change_id)
            if decision == "reject":
                # (Already on record where its agent had to stand in line first.)
                change.status, change.decided_at = "rejected", change.decided_at or now()
                session.commit()
                outcome = "rejected"
            else:
                try:
                    outcome = apply_change(session, ws, change, self.settings.runtime_root)
                except WorkspaceError as exc:
                    outcome, failure = "failed", str(exc)
                if outcome == "applied" and copy is not None:
                    # Written, in the copy: the project does not have it yet.
                    change.status, change.decided_at = "in_copy", None
                    session.commit()
            payload = file_change_out(change)
        return outcome, failure, payload

    def _write_said(
        self,
        ctx: Ctx,
        planned: PlannedChange,
        outcome: str,
        failure: str,
        copy: copies.Copy | None,
        owner: str | None,
    ) -> tuple[str, str]:
        """A write's (`_write`) final status and its result text for the model."""
        path = planned.path
        if outcome == "applied":
            _, added, removed = unified_diff(planned.before, planned.after, path)
            done = f"applied: {path} (+{added} -{removed}){planned.note}"
            if copy is not None and owner:
                done += self._told_of_copy(ctx, owner)
            return "succeeded", done
        if outcome == "rejected":
            return "denied", CHANGE_REJECTED.format(path=path)
        if outcome == "failed":
            return "failed", f"error: {failure}"
        return (
            "failed",
            f"conflict: {path} changed on disk since it was read; read it again before editing",
        )

    # --- a draw.io diagram as a picture (`app.toolbox.diagram`) ------------------------

    def _diagram_text(self, ws: Workspace, path: str) -> tuple[str, str]:
        """A draw.io file of the project an agent named, by its path there and what it holds."""
        try:
            target = ws.resolve(path)
            rel = ws.rel(target) if ws.is_own(target) else None
            if rel is None or not diagram.is_diagram(rel):
                raise WorkspaceError(
                    f"{path}: only a draw.io file of the project is drawn "
                    "(.drawio, .drawio.xml or .dio)"
                )
            if secret_named(path, rel):
                raise WorkspaceError(
                    f"{path} is a secret file (keys, passwords): it is never opened"
                )
            xml = views.read_file(ws, rel).decode("utf-8")
        except views.Refused as exc:
            raise ToolError(f"{path}: {exc}") from None
        except UnicodeDecodeError:
            raise ToolError(f"{path} is not UTF-8 text: not a draw.io file") from None
        except WorkspaceError as exc:
            raise ToolError(str(exc)) from None
        return rel, xml

    async def _diagram(self, ctx: Ctx, ws: Workspace, call_id: str, args: dict) -> str:
        """diagram_image: the diagram drawn by the viewer in a headless browser that loads
        nothing (`diagram.draw`), its picture written beside it - in the agent's copy where it
        works in one. Nobody is asked: the user gives the tool by role."""
        path, format = args.get("path"), args.get("format") or "png"
        if not isinstance(path, str) or not path.strip():
            raise ToolError("missing required argument: path")
        if format not in diagram.FORMATS:
            raise ToolError('format is "png" or "svg"')
        if ctx.root is None:
            raise ToolError("this chat has no project folder: there is no diagram to draw")
        rel, xml = self._diagram_text(ws, path)
        command = browser.find_browser()
        if command is None:
            raise ToolError(diagram.NO_BROWSER)
        koloni.scratch(ctx.folder)  # (as the browser tools: made here, not as the agent opens)
        try:
            data = await diagram.draw(
                command,
                self._scratch_folder(ctx, "browser/diagram", "nothing is drawn there"),
                call_id,
                xml,
                format,
            )
            out = diagram.write_picture(ws, rel, format, data)
        except browser.BrowserError as exc:
            raise ToolError(f"{rel} could not be drawn: {exc}") from None
        except WorkspaceError as exc:
            raise ToolError(str(exc)) from None
        # No card asked for it: the user sees it beside the chat.
        with contextlib.suppress(ToolError):
            self._show(ctx, ws, {"path": out, "note": f"drawn from {rel}"})
        # shortcut: the picture is not on the change record, so no row's Revert takes it back;
        # record it as a binary change if that is missed.
        return f"drew {rel} as {out} ({len(data):,} bytes), beside it; the user sees it there"
