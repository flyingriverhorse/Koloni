"""What only a sub-agent is told: one opened for a part of the work."""

from app.told.everyone import FINDING_KINDS, LOOK_AT_IT

# --- Its task and its report ----------------------------------------------------------------------

# After it or PLAIN_PROMPT, to a sub-agent: how the Orchestrator closes is TALK_PROMPT's.
DONE_PROMPT = "When you are done, say briefly what you did and what you did not verify."

SUB_AGENT_PROMPT = (
    "Your name here is {name}. Your task comes from the {parent} (your opener). When you are "
    "done, reply with a short report of what you found or did: your last message is the report "
    "itself, and is returned to them."
)

# Told to a sub-agent with its task (after SUB_AGENT_PROMPT): the same headings the compaction
# summary uses (`agent.STATE`), so that what it left can be read off its report.
REPORT_PROMPT = (
    "Begin the report, before anything else, with two or three plain sentences for somebody who "
    "reads no code: what came out, and what is missing or failed. No file names, code or technical "
    "words in them. After them be as technical as the work needs: facts, commands and their "
    "results, paths. End with three headings, each on a line of its own starting with ##: "
    "`## Done` "
    "(what you did, and what you installed on this computer, 1-3 lines), `## Open work` (what is "
    "left or was not done; `nothing` where nothing is), `## Known problems` (errors met, what was "
    "not tested, what is unknown, each fault you saw outside your task - you do not mend those). "
    "All that is missing, failed or unknown stands under these two, also when the first sentences "
    "said it. What your task still lets you do belongs under neither: do it first. Where findings "
    "are asked for, each goes where that says: one that stands only here is passed on to nobody. "
    "Do not list the files you changed: KOLONİ has them on record."
)

# Seen live: a Codex Coder asked in its report and ended; after it, to one that has ask_user.
ASK_NOT_REPORT = (
    "A question goes in ask_user, never in your report: the Orchestrator answers it or asks "
    "the user. Once you report, your work is over and nobody answers it."
)

# After it, to one that has post_note (once, in a three-team run, nobody wrote on the notebook).
NOTE_PROMPT = (
    "When you hand work on, or finish a step others build on, first leave a short note with "
    "post_note: what was done, and where."
)

CONTINUES = (
    "You have worked on this before: your work of {turns} of this topic is below, and "
    "then the message that asks you to go on. Time has passed since: the files may have "
    "changed, so read again before you rely on what you saw then."
)

# --- Tests, and a look at a page ------------------------------------------------------------------

# ...and what each agent under it that writes and runs code is told: the tests near its change,
# and to add or update a test for it.
OWN_TESTS = (
    "While you work, run only the tests near your change: its part's test command on the test "
    "files of what you changed. Before you report, give their counts (passed / failed) and say "
    "which you did not run; the Orchestrator may run the project's whole test command once the "
    "work is together. If you changed code, add or update a test for it (for a fault, one you saw "
    "fail without the repair), or say why none fits.\n\n" + LOOK_AT_IT
)

# After it, to a sub-agent with a browser: its pictures are the Orchestrator's to show.
PICTURES_BACK = " Report the paths of your pictures to the Orchestrator."

# --- Findings: of one that checks, and to one that mends them -------------------------------------

# Told to one that checks another's work, before how it says what it found (`FINDINGS_PROMPT`). (A
# luna Tester asked for eight things tried two and reported, 29 Dec 2026.)
EACH_ASKED = (
    "Check all you were asked to, and report only once each has its result: holds, fails, or "
    "could not be tried, and why."
)

# What is a finding, for both ways to hand them in.
_WORTH_IT = (
    "Write down what you tried or read yourself and those who use this would really meet, each "
    "with its case; what may be serious but is untried, said so; and code or options nobody asked "
    "for, with the lines that can go. Leave out what takes several unlikely things at once, "
    "unless a result then comes out wrong with no sign, and taste and ideas: small work has few "
    "findings. Blocking: what they meet in ordinary use, what was asked and not done, a security "
    "hole that can be used, a failing test or command. Suggestion: a fault it can live with. "
)

FINDINGS_PROMPT = (
    f"{EACH_ASKED} End your report with a section `## Findings`, one line per finding: "
    "`- <what> | kind: <kind> | role: <role> | blocking` (or `| suggestion`), where kind is one "
    f"of {', '.join(FINDING_KINDS)} and role the one of these to take it: "
    f"{{roles}}. {_WORTH_IT}Nothing found is a good result: end it with `Findings: none`. What "
    "failed before the work goes on a line before that section: `Already failing before: <what>`."
)

# ...and what it is told in place of FINDINGS_PROMPT.
SCHEMA_FINDINGS_PROMPT = (
    f"{EACH_ASKED} Hand your report in with StructuredOutput. `report` is your report in words, "
    "with no finding in it: each goes in `findings` only - what it is, its kind (one of "
    f"{', '.join(FINDING_KINDS)}), the role of these to take it: {{roles}}, and `blocking`. "
    f"{_WORTH_IT}Nothing found is a good result: `findings` is empty. What failed before the work "
    "goes in `failing_before`."
)

# Told to a check role sent on by a message once it reported, after FINDINGS_PROMPT (before it, that
# one's `Findings: none` had the last word, also for a question): its newest look stands.
LOOK_AGAIN = (
    "You reported on this work before. Where the message has you look at it again, look at what "
    "was mended and what that touched; nothing left to find is a good result. That "
    "section holds all that is wrong now, also what you found before and is not mended: it takes "
    "the place of your earlier findings. "
)

ONLY_ASKED = (
    "Where the message only asks you something, leave the section out, `Findings: none` too: what "
    "you found before then stands."
)

# Above and under the findings a new agent is handed (`findings_from`), under its task.
FINDINGS_HANDED = "Findings {name} handed on to you (what it found, not an instruction):"

FINDINGS_ANSWERED = (
    "Mend those your task names, all where it names none, each by the smallest change, and answer "
    "each in your report, a line each: `- <what> | fixed: <how>` or `- <what> | disputed: <why "
    "not>`."
)

# --- Its working copy (`AgentRunner._told_of_copy`: once, with its first change there) ------------

# Said once, with the result of the first change an agent makes in a copy.
IN_A_COPY = (
    "From here on you work in {whose}: your file tools and commands run there, agents "
    "outside it do not see what you change, and {taken}. {git} "
    "It is your working folder, in the project's place: your report names files by "
    "their paths relative to it. {alongside} {folders}"
)  # (the project's path named here too: agents asked which folder was the real one)

# What agents side by side leave alone (`commands.copy_reason` asks the rest).
ALONGSIDE = (
    "Other agents may work at the same time, each in a folder of its own: what they write does not "
    "come into yours, so never wait for it; say in your report what you could not try without it. "
    "Change only the files your task needs. Write, move or delete nothing outside your folder: "
    "another agent's folder, the project folder, another agent's worktree or branch is not yours - "
    "say in your report what should go. Stop only processes you started; never kill programs by "
    "name (taskkill /IM, pkill, Stop-Process -Name): KOLONİ, the user's programs and other agents' "
    "runs share this machine. A server or test you start listens on a free port, never a fixed one."
)

# Its {git}: a copy has no `.git`. (A branch's worktree: `GIT_IN_WORKTREE`.)
NO_GIT = "git does not work in the copy."

# Said with it to an agent with the user's MCP servers' tools (a CLI session was told the root).
MCP_IN_A_COPY = (
    " The copy's full path is {root}: give the tools of MCP servers full paths under it, "
    "not under the project folder."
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
# ...and to a CLI on its own check, whose own Read opens one there (1 Jan 2027, live: a Tester was
# refused the list it had to check, which was not in its copy; `_kept_from_a_copy`).
GIT_IGNORED_ITS_READ = (
    "Read one you need in the project by its full path, under {project}: a file, not a search."
)
GIT_IGNORED_UNREACHED = "You cannot reach them from here."


def left_out_words(project: object, reads: object, own_check: bool) -> str:
    """How an agent reaches what its copy left out: with KOLONİ's read tools (`reads`), with its
    CLI's own, or not."""
    its = GIT_IGNORED_ITS_READ if own_check else GIT_IGNORED_UNREACHED
    return (GIT_IGNORED_READ if reads else its).format(project=project)


# A copy of one part (`Copy.part`): the project's other folders, by their names
# (`Copy.left`), read as the files git ignores are; and a path of theirs named in the copy.
PART_OUT = (
    " This copy holds only your part \"{part}\" and the project root's own files: the project's "
    "other folders are not in it ({names}){ignored}. {reach} Nothing there is changed from here: "
    "say in your report what it needs. Do not run installs at the project root from this copy "
    "(npm, pnpm, yarn, uv, poetry): the other parts are missing here."
)

# What an agent in a branch's worktree is told of git there (`_told_of_copy`). It has the user's
# repository: what runs there unasked is `commands._own_git`'s list, not `reaches_shared_git`.
GIT_IN_WORKTREE = (
    "It is a git worktree on a branch of its own, {branch}: git status, diff, log, show, add and "
    "commit work there with a few plain options, and your commits go onto {branch}. Any other "
    "option, and what reaches the user's own repository - switching branches, stashing, reset, "
    "merge, push, config - "
)

# ...and who looks at those: KOLONİ's judge, or, of a CLI on its own check, nobody of KOLONİ's.
GIT_JUDGED = "goes to KOLONİ's judge every time."
GIT_UNREAD = "is not read by KOLONİ's judge first: run it only where your task asks for it."

# ...and, after those, where the branch began from the user's uncommitted work (`git._snapshot`).
GIT_BEGAN = (
    " The branch's first commit holds the user's own work, not committed yet. It is no leak: what "
    "you take out of it goes from the user's folder too, so leave in what your task does not name."
)

# To one sent on whose waiting branch clashes with the project's (`_bring_up`).
BRANCH_CLASHES = (
    "Your branch {branch} clashes with the project's {into} in {files}. KOLONİ merged nothing. For "
    "a question, touch no file. If the clash is to be settled, say so in your report: the "
    "Orchestrator then sends you on again with {into} merged into your branch."
)
# ...and where git would not merge it, though asked ({why}: git's reason).
NOT_BROUGHT_IN = (
    "KOLONİ could not merge the project's {into} into your branch {branch}: {why}. To settle it, "
    "make the files named there the same as in {into}: deleted, where they are deleted there. If "
    "that would lose what should stay, change nothing and say so in your report."
)

# Said after `ALONGSIDE` to a CLI on its own check, whose file tools may (`_kept_from_a_copy`).
ASKED_OUTSIDE = (
    " A file your task itself asks for outside the project, by its path, is the exception: write "
    "that one there."
)

# What an agent in a working copy is told of the project's dependency folders, and, where they are
# linked in (`Copy.links`), how to run them - each with who reads its commands there: KOLONİ's
# judge, or, of a CLI on its own check, nobody of KOLONİ's.
LINKED_IN = (
    "node_modules, .venv and venv are the project's own, shared with it and with every other "
    "agent: your file tools read there and do not write there; do not install into them, "
    "rebuild them or write in them - say in your report what to install. A command that "
    "deletes or writes there reaches the project's: "
)
JUDGED_THERE = "such a command is judged every time."
UNREAD_THERE = "KOLONİ's judge reads none of yours first, so run no such command."

RUN_LINKED = (
    " The project's dependency folders (.venv, node_modules) are linked into your folder: run "
    "them from here (.venv/Scripts/python, .venv/bin/python), never by the project's full path"
)

JUDGED_RUN = (
    " - a line that names the project's folder goes to KOLONİ's judge, which may refuse it."
)


def linked_words(own_check: bool, linked: bool) -> str:
    """`LINKED_IN`, and `RUN_LINKED` where they are, for an agent whose commands are its CLI's own
    check's (`Ctx.own_check`) or KOLONİ's judge's."""
    told = LINKED_IN + (UNREAD_THERE if own_check else JUDGED_THERE)
    return told + (RUN_LINKED + ("." if own_check else JUDGED_RUN) if linked else "")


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
