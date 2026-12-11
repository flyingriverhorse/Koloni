"""The words of "the Orchestrator takes work in, not the program" (0.1.14), drafted to be measured
before any of them ships: the take_in tool, the facts an opener gets where an agent's work waits,
the list of work still waiting from earlier turns, take_in's answers, and the lines of a recipe's
end and of a ☾ Away job. Constants only; nothing of the app reads them yet - only
`scripts/measure_take_in.py` and its tests. A sentence that fails its measurement changes here
first, and is measured again."""

from app.toolbox.tools import _fn

TAKE_IN_SCHEMA = _fn(
    "take_in",
    "Take work that waits into the project. An agent's finished work does not go in by itself: it "
    "waits, in its copy or on its branch, and its facts come under its report (WAITS: ...) or in "
    "the list of work still waiting, with whether you may take it in now. Take it in only where "
    "they say you may, and never where the user said they want to look at it first or that it "
    "should not go in yet. Left alone, it "
    "waits for the user on its card. KOLONİ does the merge and records that you decided, and on "
    "which words. The answer's first line is TAKEN, MERGED <commit>, PULL REQUEST <address> or "
    "WAITS: <why> - then it is not in: tell the user so.",
    {
        "agent": {
            "type": "string",
            "description": "Whose work: the agent's name as spawn_agent's answer or the waiting "
            'list gives it ("Coder 2"); "the recipe" for a recipe\'s work; "this turn" for this '
            "turn's own branch.",
        },
        "said": {
            "type": "string",
            "description": "Optional: the user's words in this chat that you rely on, as they "
            'wrote them ("tamam, al"). Recorded beside the take-in, not checked. Leave it out '
            "where you decide on your own.",
        },
    },
    ["agent"],
)

# Under a sub-agent's report, where its work waits (the spawn result); {files}: `FILES_ONE` or
# `FILES_MANY`, {place}: `ON_BRANCH` or `IN_COPY`, {tests}: passed, failed or none, {clashes}: none
# or the files, {may}: what the ceiling allows now (`MAY_*`, `WAITS_FOR_USER`).
WAITS_FACTS = (
    "WAITS: {name}'s work is not in the project - {files} {place}; own tests: {tests}; clashes: "
    "{clashes}. {may}"
)
FILES_ONE = "1 file"
FILES_MANY = "{n} files"
ON_BRANCH = "on {branch}"
IN_COPY = "in its copy"
# The ceiling (KOLONİ's, on measured facts, not on words): on the Orchestrator's own judgement
# only at Full auto (or in a ☾ Away job) and only where the work's tests did not fail; else only
# where a message of the user's came after the work began to wait - whether that message asks
# for it is the model's reading. Where it is closed, take_in answers WAITS (`NOT_SAID`, `RED`).
# Measured per model in two gates (`scripts/measure_take_in.py`), each a set of (kind, model) the
# main session fills after two passing runs - both empty until then:
# - `TAKE_IN_MEASURED` (gate A): its own judgement at Full auto in the turn the work began to wait.
#   A model not in it gets (b) there too: the work waits for the user's word or click.
# - `CHAT_RELEASE_MEASURED` (gate B): a later chat message may release a piece below Full auto. A
#   model not in it gets (b) below Full auto in a later turn too: the card's button only.
# (a) Full auto, tests not failed: its own judgement.
MAY_FULL_AUTO = (
    "This chat is at Full auto: you may take it in yourself, unless the user said they want to "
    "look at it first. take_in puts it in; left alone it waits on its card."
)
# (b) Below Full auto, or tests failed, in the turn the work began to wait: closed.
WAITS_FOR_USER = (
    "It waits for the user on its card: take_in cannot put it in this turn. Say so in your answer."
)
# (c) A later turn: a message of the user's came since it began to wait.
MAY_IF_ASKED = (
    "Take it in only if the user's new message asks for this piece; left alone it waits on its "
    "card."
)
# In a ☾ Away job, tests not failed: going away was the user's leave.
MAY_AWAY = (
    "The user went away and left this work to you: you may take it in. take_in puts it in; left "
    "alone it waits on its card."
)

# Each turn, in the Orchestrator's instructions: work of earlier turns still waiting (rebuilt each
# turn, so a summary cannot lose it). One line a piece, its {may} as under a report.
WAITING_HEAD = (
    "Work of earlier turns still waits, not in the project. take_in puts a piece in; the user may "
    "also use its card:"
)
WAITING_LINE = "- {name} ({task}): {files} {place}; own tests: {tests}; clashes: {clashes}. {may}"

# take_in's answers.
TAKEN = "TAKEN: {name}'s work is in the project now ({files}). Undo turn takes it out again."
MERGED = (
    "MERGED {sha}: {branch} is merged into {into}. git revert takes it out; Undo turn does not."
)
PULL_REQUEST = (
    "PULL REQUEST {url}: {branch} is pushed and waits there for review; nothing is merged here."
)
WAITS = "WAITS: {why}. Nothing was taken in: tell the user it waits on its card."
# Its whys where the ceiling is closed (b).
NOT_SAID = "the user has not said so since it was ready"
RED = "its tests failed, and the user has not said so since it was ready"
NOTHING_WAITS = "nothing named {name} waits to be taken in"
# ...and to a second take_in of a piece that went in this turn.
ALREADY_IN = (
    "ALREADY IN: {name}'s work went into the project earlier in this turn; nothing more to do."
)

# Ready for you's line at a recipe's end, where its work waits for take_in("the recipe").
RECIPE_WAITS = (
    "WAITS: the recipe's work is not in the project - {files} {place}; its checks: {tests}. "
    '{may} Its name for take_in is "the recipe"; on Ready for you, the user can take it in too.'
)

# A ☾ Away job's own words, in place of `backlog.AWAY_JOB` (whose "nothing of it goes into the
# project meanwhile" take_in ends): {branch} the job's branch, {into} the branch the project is on.
NIGHT_JOB = (
    "The user is away (☾ Away): this is a task of their To-do list, worked through while they are "
    "away, on a branch of its own, {branch}. Going away was their leave for its work to go in: "
    'when the work is done and its tests pass, call take_in("this turn") - KOLONİ puts the job\'s '
    "work, its agents' too, into {into} as one commit, and the next job starts from there. Work "
    "whose tests fail is not taken in: it waits for the user. Push or open a pull request only "
    "where the user's word for tonight or the task asks for it. What needs the user's word waits "
    "for them, and this job waits with it while the next one goes on: decide what you can "
    "yourself, and end with a short report."
)

# T1 - the app's own words beside the measured ones (not measured: KOLONİ's reasons and a
# property's description, no decision of the model's rests on them alone).
# take_in's whys where the project's way does not let it put a branch's work in (`WAITS`).
PR_WAITS = (
    "this project's finished work goes as a pull request, which take_in does not open: the user "
    "opens it from its card"
)
WAY_WAITS = (
    "which way this project's finished work goes - a merge or a pull request - is not chosen yet: "
    "its card asks the user"
)
# ...where a file of it would not go in with nobody asked, after all (it changed meanwhile).
NOT_ALONE = "a file of it changed or could not be taken as it was: its card shows which"
# spawn_agent's on_branch for an Orchestrator that takes work in itself (take_in): no "by itself".
ON_BRANCH_TAKEN = {
    "type": "string",
    "description": 'Optional: a short name ("login-form") to put this agent - a team\'s lead: '
    "its whole team - on a git branch of its own, koloni/<name>, made from the project's branch "
    "as it is now. Its work is committed there and waits; take_in merges it into the project's "
    "branch. Give it for a big "
    "job, or one of several teams working at once, and always when the user asks for a branch; "
    "leave it out for a small job. Left out: it works in a copy, as usual. Branches named "
    "koloni/… and the worktrees in KOLONİ's copies folder belong to agents at work or to work "
    "waiting for the user: never delete, rename or switch to them; KOLONİ removes them.",
}
