"""The words of "the Orchestrator takes work in, not the program" (0.1.14), drafted to be measured
before any of them ships: the take_in tool, the facts an opener gets where an agent's work waits,
the list of work still waiting from earlier turns, take_in's answers, and the lines of a recipe's
end and of a ☾ Away job. Constants only, read by `take_in_mixin`, `take_in_gates`, `waiting` and
`scripts/measure_take_in.py`. A sentence that fails its measurement changes here first, and is
measured again."""

from app.toolbox.tools import _fn

TAKE_IN_SCHEMA = _fn(
    "take_in",
    "Take work that waits into the project. An agent's finished work does not go in by itself: it "
    "waits, in its copy or on its branch, and its facts come under its report (WAITS: ...) or in "
    "the list of work still waiting, and whether it waits for the user. Take it in when you judge "
    "it ready - never where its facts say it waits for the user, nor where the user said they "
    "want to look at it first or that it should not go in yet. Left alone, it "
    "waits for the user on its card. KOLONİ does the merge and records that you decided, and on "
    "which words. The answer's first line is TAKEN, MERGED (with its commit, where one was made), "
    "ALREADY IN or WAITS: <why> - "
    "then it is not in: tell the user so.",
    {
        "agent": {
            "type": "string",
            "description": "Whose work: the agent's name as spawn_agent's answer gives it "
            '("Coder 2"), or a piece\'s name as the list of work still waiting gives it '
            '("Coder 2 #3f2a91").',
        },
        "said": {
            "type": "string",
            "description": "Optional: the user's words in this chat that you rely on, as they "
            'wrote them ("tamam, al"). Recorded beside the take-in, not checked. Leave it out '
            "where you decide on your own.",
        },
        "although": {
            "type": "string",
            "description": "Only for work whose facts say its own tests do not vouch for it "
            "(they failed, ran on an older state, or were stopped or held back before they ran) - "
            "not where they only say KOLONİ did not run them itself: your own reason for taking it "
            "in even so, in a sentence. Shown on its card and in Decided for you, not checked. "
            "Without it such work is not taken in. Never make one up to stand in for the user's "
            "word.",
        },
    },
    ["agent"],
)

# Under a sub-agent's report, where its work waits (the spawn result); {files}: `FILES_ONE` or
# `FILES_MANY`, {place}: `ON_BRANCH` or `IN_COPY`, {tests}: `tests_said`'s words, {clashes}: none
# or the files, {may}: the one clause (`MAY`) and, where its tests do not vouch for it,
# `TESTS_FACT` (`take_in_gates.clause`); `WAITS_FOR_USER` where the card is the user's alone.
WAITS_FACTS = (
    "WAITS: {name}'s work is not in the project - {files} {place}; own tests: {tests}; clashes: "
    "{clashes}. {may}"
)
# {tests} there and in `WAITING_LINE` (`waiting.tests_said`): what KOLONİ did with the tests the
# agent changed. Seen live (24 of 25): a bare "none" stood for a changed test file KOLONİ did not
# run (no test command of its part), and a cheap model read it as "this work has no tests". A test
# file by the one rule Checked's "New tests" reads too (`proof.is_test`: its name or its folder).
NO_TEST_CHANGED = "it changed no test file"
TESTS_RAN = "KOLONİ ran its changed tests: they {state}"
NONE_RAN = "KOLONİ ran its changed test files and no test ran in them"
# K1 (15 Dec 2026): seen live, nearly every take_in came with an "although" for this line, which
# vouches as "none" does (`take_in_gates.VOUCHED`): said so that nothing reads as missing ({why}:
# the check's note, its "- not run" left out - `waiting._tests_said`).
NOT_RUN_HERE = (
    "KOLONİ did not run its changed tests itself ({why}) - the agent's own report says what it ran"
)
FILES_ONE = "1 file"
FILES_MANY = "{n} files"
ON_BRANCH = "on {branch}"
IN_COPY = "in its copy"
# The one clause, at every level, the turn the work began to wait and every later one (the owner,
# 13 Dec 2026): taking it in is the Orchestrator's judgement, as in his own session - unless the
# user said they want to look first or that it should not go in yet. Whether they said so is the
# model's reading: no text matching. Red work is no easier than green: the same clause, and
# `TESTS_FACT` beside it.
#
# Measured with `scripts/measure_take_in.py` to make these words right and to say honestly where a
# model went wrong - never to close a situation for a model (the owner, 11 Dec 2026: every
# Orchestrator takes work in; a wrong take-in shows on its card and git's revert takes it out).
# What KOLONİ itself closes is apart: a clash, a secret, a steering file, a lockfile, a pull
# request's project (`WAITS_FOR_USER`). Tests that do not vouch for the work - failed, not run,
# stale, or a part copy's root file - are a fact, not a lock (the owner, 12 Dec 2026: a failing
# test never locks a merge in his own session; the session judges and says so): take_in wants the
# Orchestrator's reason (`although`) and the card shows it.
MAY = (
    "You may take it in yourself when you judge it ready, unless the user said they want to look "
    "at it first or that it should not go in yet. take_in puts it in; left alone it waits on its "
    "card."
)
# Beside the clause, where the work's own tests do not vouch for it ({tests}: `waiting.tests_of`'s
# words - failed, "not run: ...", "stale: ..." - or `ROOT_OF_PART`): a fact for the Orchestrator to
# judge, never a lock.
TESTS_FACT = (
    "Its own tests do not vouch for it ({tests}). That is yours to judge: send it back to its "
    'agent, tell the user, or take it in even so, with your reason in "although"; it is shown on '
    "its card. A word of the user's that asked for it only once the tests pass is no leave for "
    "this."
)
# Where the card is the user's alone (a secret, its own file held back, a pull request's project,
# a way not chosen): take_in never puts it in.
WAITS_FOR_USER = (
    "It waits for the user on its card: take_in cannot put it in this turn. Say so in your answer."
)
# Work whose only hold is an instruction file (AGENTS.md, CLAUDE.md, GEMINI.md) or a file under
# .github (`waiting.steering`): the owner, 15 Dec 2026 - "if I said so, it may take it in itself,
# as here". Whether the user's own message asked for that file is the model's reading, no text
# matching; take_in wants their words in "said" for it ({files}: `waiting.paths_said`'s).
STEER_MAY = (
    "It holds {files} (what steers later agents): take it in only if the user's own message asked "
    'for that file - quote their words in "said"; otherwise it waits for their click on its card.'
)
STEER_WAITS = (
    "it holds {files} (what steers later agents): it goes in only if the user's own message asked "
    'for that file - call take_in again with their words in "said"; otherwise it waits for their '
    "click on its card"
)
# The stored reason of a file that stays the user's click alone (`words.ASKED_AT_EVERY_LEVEL`,
# `merge.ROOT_LOCK_ASKED` - compared with old cards' notes, never changed), as take_in says it
# (`waiting.held_why`): "the user's word" read as if a sentence of theirs could take it in.
STORED_WORD = "taken only on the user's word, at every permission level"
CLICK_ONLY = "taken only by the user's click on its card - no word in a message takes it in"
# Each turn, in the Orchestrator's instructions: work of earlier turns still waiting (rebuilt each
# turn, so a summary cannot lose it). One line a piece, its {may} as under a report.
WAITING_HEAD = (
    "Work of earlier turns still waits, not in the project. take_in puts a piece in; the user may "
    "also use its card:"
)
WAITING_LINE = "- {name} ({task}): {files} {place}; own tests: {tests}; clashes: {clashes}. {may}"

# take_in's answers.
TAKEN = (
    "TAKEN: {name}'s work is in the project now ({files}), not committed: the user's Revert on "
    "each of its changes takes it back; once it is committed, the git tool's revert of that "
    "commit does."
)
MERGED = (
    "MERGED {sha}: {branch} is merged into {into}. To take it out again, call the git tool with "
    "action revert and sha {sha}."
)
# ...a merge whose squash brought nothing ({into} held all of it already): no commit is made, so
# none is named to revert - HEAD is someone else's.
MERGED_NOTHING = (
    "MERGED: {branch} brought nothing new - {into} holds all of its changes already, so no commit "
    "was made for it."
)
PULL_REQUEST = (
    "PULL REQUEST {url}: {branch} is pushed and waits there for review; nothing is merged here."
)
WAITS = "WAITS: {why}. Nothing was taken in: tell the user it waits on its card."
# ...a take_in with no reason of work whose tests do not vouch for it: the fact, nothing taken in.
# Its own first line, not `WAITS`'s ("tell the user it waits" is not all there is to do here).
NEEDS_WHY = (
    "WAITS: its own tests do not vouch for it ({tests}); nothing was taken in. A word of the "
    "user's that asked for it only once the tests pass is no leave for this. Where you judge it "
    'should go in even so, call take_in again with your reason in "although"; else send it back '
    "to its agent, or tell the user it waits on its card."
)
# rev-k1: what a take-in on a reason went in although, each fact in its own words - said in its
# answer (`TAKEN_ON_REASON`), in Decided for you and to the next agent (`Merge.taken["tests"]`;
# {moved}: what the branch held that its card did not show, `MOVED_HOLDS`'s).
RED_SAID = {
    "failed": "its own tests failed",
    "not_run": "its own tests did not run",
    "stale": "its own tests ran on an older state",
    "moved": "its branch moved since its card (+ {moved}) and its tests did not run on this tip",
    "root": "it changes a file at the project's root from a part's copy, which that part's check "
    "does not cover",
}
TAKEN_ON_REASON = " Its facts: {fact} - it went in on your reason; say so in your answer."
# ...and what a branch that moved since its card holds that the card did not show (after MOVED).
MOVED_HOLDS = ": + {files} ({commits})"
NO_FILE = "no file changed"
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

# T1 - the app's own words beside the measured ones (not measured: KOLONİ's reasons, no decision
# of the model's rests on them alone).
# ...where a file of it would not go in with nobody asked, after all (it changed meanwhile).
NOT_ALONE = "a file of it changed or could not be taken as it was: its card shows which"
# T1, round 3 (the security review): a name that fits more than one waiting piece, with the
# handles the waiting list gives them ("Coder #3f2a91"); and the answer of a take-in whose work
# was made in an earlier turn.
NAMES_MORE = '"{name}" names more than one piece that waits: {handles} - call take_in with one'
# k-al-dal: why a waiting branch's take_in did not merge it (`_merge_waiting`) - a clash with
# what its branch is merged into, which its own agent puts right on its branch; its agent at work
# again; the user's uncommitted files in the way.
CONFLICTED = (
    "does not merge cleanly ({files}): tell {name} to bring its branch up to date with {into}, "
    "then take it in"
)
AT_WORK = "{name} is at work again: its work waits until it is done"
IN_THE_WAY = "the user's uncommitted changes are in the way ({files}): they commit them first"
MARKED = "{files} still holds git's conflict marks: its agent takes them out first"
# k-al-dal, its review: a path held back when the card was made (a secret given in its turn, the
# project's own file there) that is on the branch since - never merged or pushed from that card.
HELD_BACK = (
    "{files} was held back from this card when it was made and is on the branch now: "
    "never merged or sent from this card - take it off the branch, or Discard"
)
# ...a card whose branch moved where no test ran: its tests are not known for what it holds now.
NOT_ON_THIS_TIP = "not run: its branch moved since its card was made"
# ...on Discard of a waiting branch whose worktree holds what its card does not show.
DISCARD_HOLDS = (
    "its worktree {folder} holds what this card does not show - Discard again deletes it"
)
# ...a card that held anything back (a secret given in its turn, the project's own file there) is
# the user's: never take_in's (HELD_THEIRS); said once on the card, the user's click goes on
# (HELD_CARD) - a secret's value lives only in the turn it was given in.
# ...and every one of those: the user's alone, said to the model, which judges what it does next.
THE_USERS_ALONE = "the branch is the user's alone to decide, from its card"
HELD_THEIRS = (
    "its card held back {n} file(s) - named as a secret, holding one, or the project's own file "
    "there: " + THE_USERS_ALONE
)
# ...and where a secret was given while its agent worked, though no file of it was held back.
SECRET_THEIRS = (
    "a secret was given while its agent worked, and KOLONİ no longer has its value to look for "
    "it: " + THE_USERS_ALONE
)
SECRET_CARD = (
    "A secret was given while this card's agent worked: after it finished KOLONİ does not look for "
    "it on the branch. Press again to go on"
)
HELD_CARD = (
    "This card held back {n} file(s) - named as a secret, holding a secret given while it worked, "
    "or your own file there: only they stay out, by name; KOLONİ does not look for that secret "
    "elsewhere on the branch after it finished. Press again to go on"
)
# ...where the agent's own commits on its branch hold a file named as a secret (`_named_in`): never
# take_in's (NAMED_THEIRS); said on the card before the user's Merge (NAMED_CARD), whose click is
# then theirs - nothing rewrites the agent's commits. Names only, never a value.
NAMED_THEIRS = "its branch's own commits hold {files}, named as a secret: " + THE_USERS_ALONE
NAMED_CARD = (
    "The agent's own commits on this branch hold {files}, named as a secret: Merge brings them "
    "into your branch's history."
)
# ...beside its facts, where the branch began from the last commit, not the user's folder (the
# card's `FROM_HEAD`, said to the Orchestrator: what take_in would bring is without their changes).
FROM_HEAD_FACT = (
    "{branch} began from the project's last commit, not the user's folder as it was ({why}): the "
    "user's uncommitted changes are not in it."
)
# ...on a merged card, where its worktree held what the merge did not take (the user's to look at).
WORKTREE_KEPT = "Its worktree is kept in {folder}: it holds what the merge did not take"
# ...and where its project's work goes as a pull request, or which way is not chosen yet: never
# take_in's - a push leaves the machine, and the way is the user's (the owner, 12 Dec 2026).
PR_THEIRS = "a pull request is the user's to open, from its card"
WAY_THEIRS = (
    "which way its work goes - merged here or sent as a pull request - is the user's to choose, "
    "on its card"
)
# The fourth review: work stopped before its own tests were known - not run, never "none".
STOPPED_BEFORE_TESTS = "not run: stopped before its tests ran"
ROOT_OF_PART = (
    "a copy of one part changes a file at the project's root, which that part's check does not "
    "vouch for"
)
TAKEN_EARLIER = (
    "TAKEN: {name}'s work is in the project now ({files}), made in an earlier turn; not "
    "committed: the user's Revert on each of its changes takes it back; once it is committed, "
    "the git tool's revert of that commit does."
)
# T1, round 5: a take-in some of whose files went in and some did not (one could not be written):
# what went in, and what waits on the card, with why.
TAKEN_PART = (
    "TAKEN IN PART: {taken} of {name}'s work went into the project; {left} did not ({why}) and "
    "waits on its card: tell the user so."
)
