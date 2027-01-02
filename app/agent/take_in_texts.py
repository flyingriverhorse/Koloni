"""The words of "the Orchestrator takes work in, not the program" (0.2.0), drafted to be measured
before any of them ships: the take_in tool, the facts an opener gets where an agent's work waits,
the list of work still waiting from earlier turns, and take_in's answers. Constants only,
read by `take_in_mixin`, `waiting` and `scripts/measure_take_in.py`. A sentence that fails its
measurement changes here first, and is measured again."""

from app.shell.cards import PR_SHOWN_HEAD
from app.toolbox.tools import _fn
from app.toolbox.tools_at_work import PR_WORDS

TAKE_IN_SCHEMA = _fn(
    "take_in",
    "Decide work that waits: take it into the project, send it as a pull request, or discard it. "
    "An agent's finished work does not go in by itself: its facts stand under its report (WAITS: "
    "...) or in the list of work still waiting. Take it in when you judge it ready - never where "
    "its facts say it waits for the user, nor where the user said they want to look at it first or "
    "that it should not go in yet. KOLONİ runs no test: its agent's report says which ran; you run "
    "the project's tests once it is in. Where the user wanted it in only if the tests pass: if the "
    "report says they failed or did not run, leave it - send it back to its agent or tell the "
    "user; else take it in, run them, and if they fail take it out again with the git tool's "
    "revert of the MERGED commit, and say so.\n"
    "merge (the default): one commit on the project's branch. uncommitted: its changes with no "
    "commit, also beside the user's own uncommitted work in the same file, which is no reason to "
    "discard. pull_request: its branch pushed to origin as one commit, and a pull request opened; "
    "only where the user's words in this chat ask for that or for a push of this work. discard: "
    "left out of the project; its branch stays in git, its folder goes with what git ignores "
    "there. back: work you discarded waits on its card again as it was; its agent is not opened.\n"
    "The result, for you and not for the user, begins with MERGED, PUT IN, PULL REQUEST, PUSHED "
    "(no pull request yet), DISCARDED, BACK ON ITS CARD, ALREADY IN, ALREADY DONE, DECIDED, or "
    "WAITS: <why> or NOT BACK: <why> - then nothing was done with it: tell the user so.",
    {
        "agent": {
            "type": "string",
            "description": "Whose work: the agent's name (\"Coder 2\"), or a piece's name "
            'in the list of work still waiting ("Coder 2 #3f2a91").',
        },
        "said": {
            "type": "string",
            "description": "Optional: the user's words in this chat that you rely on, copied "
            "exactly. Leave it out where you decide on your own.",
        },
        "way": {
            "type": "string",
            "enum": ["merge", "uncommitted", "pull_request", "discard", "back"],
            "description": "merge if left out.",
        },
        "message": {
            "type": "string",
            "description": "Optional: the merge commit's message, or the pull request's title "
            "(first line) and body (the rest). The user's where they gave one, else one line that "
            "says what the work does. " + PR_WORDS,
        },
        "why": {
            "type": "string",
            "description": "Optional, where you chose between several ways: why this one, in one "
            "plain sentence in the user's language.",
        },
        "judged": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "agent": {"type": "string", "description": "A way, by its agent's name."},
                    "misses": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "number": {"type": "integer"},
                                "why": {
                                    "type": "string",
                                    "description": "In a few words, in the user's language.",
                                },
                            },
                            "required": ["number", "why"],
                        },
                    },
                },
                "required": ["agent", "misses"],
            },
            "description": "Optional, where you chose between several ways: each of them, not only "
            "this one, and by its number each thing you look for that does not hold in it, as you "
            "judge it; [] where all hold.",
        },
    },
    ["agent"],
)

# Under a sub-agent's report, where its work waits (the spawn result); {files}: `FILES_ONE` or
# `FILES_MANY`, {place}: `ON_BRANCH` or `ON_CARD`, {clashes}: none or the files, {stopped}: "" or
# "; " and how its agent ended before it finished (`waiting.stopped`), {may}: the one clause
# (`MAY`, after `STEERS_FACT` where it changes one), `WAITS_FOR_USER` where the card is the user's
# alone (`waiting.clause_of`). No word on tests: KOLONİ runs none before take_in (0.2.0) -
# the agent's report above says what it ran.
WAITS_FACTS = (
    "WAITS: {name}'s work is not in the project - {files} {place}; clashes: {clashes}{stopped}. "
    # (K264, live: a cheap model told the user to open a picture's branch in git)
    "{may} The user can open its files, a picture or a page too, with one click in the Workspace."
)
FILES_ONE = "1 file"
FILES_MANY = "{n} files"
ON_BRANCH = "on {branch}"
# ...a refused card's, with nothing committed (`_refused_waits`).
IN_FOLDER = "on {branch} (its files are not committed: they are in its folder, {folder})"
# A Take in click on a card that came to wait on its branch as it was carried out (409).
CARD_CHANGED = "the card changed, look at it again"
# ...where files from its worktree came onto it that it had not named (`_shut_again`).
CARD_GREW = CARD_CHANGED + " - these would go in with it too now: {files}"
# A card with nothing to merge but files that could not be opened, nor now (`_shut_again`).
STILL_SHUT = (
    "nothing of it can be merged yet - {files} could not be opened (another program may hold it, "
    "or it is gone): take it in again later, or look in {folder}"
)
# ...nor ever from it: a secret was given while the work was done (`_secret_given`).
SHUT_SECRET = (
    "nothing of it can be merged - {files} could not be opened as its agent ended, and a secret "
    "was given in this chat: KOLONİ does not commit a file it could not look for that secret in "
    "then. Copy it by hand from {folder}"
)
ON_CARD = "on its card"  # (a card with no branch: made by a build before K3b-2)
# The one clause, at every level, the turn the work began to wait and every later one (the owner,
# 13 Dec 2026): taking it in is the Orchestrator's judgement, as in his own session - unless the
# user said they want to look first or that it should not go in yet. Whether they said so is the
# model's reading: no text matching. Red work is no easier and no harder than green: the same
# clause - its agent's report says how its tests went, and the project's tests test it once it
# is in.
#
# Measured with `scripts/measure_take_in.py` to make these words right and to say honestly where a
# model went wrong - never to close a situation for a model (the owner, 11 Dec 2026: every
# Orchestrator takes work in; a wrong take-in shows on its card and git's revert takes it out).
# What KOLONİ itself closes is apart: a clash, a secret, a file it held back (`WAITS_FOR_USER`).
# A failing
# test is no lock (the owner, 12 Dec 2026: it never locks a merge in his own session; the session
# judges and says so) - and since 0.2.0 KOLONİ runs none before take_in: the Orchestrator takes work
# in on its judgement and runs the project's tests itself once it is in, as his session merges
# and then tests.
# "Do not end your answer with steps left": live (2 Jan 2027), the first step's work was left on its
# card, and steps 2 to 4 waited with it.
# shortcut: that sentence is not measured with a model; do so where work still stops half way.
MAY = (
    "You may take it in yourself when you judge it ready, unless the user said they want to look "
    "at it first or that it should not go in yet. take_in merges it, sends it as a pull request "
    "or discards it. Do not end your answer with steps left while it lies on its card: take it in "
    "and go on, or, where it is the user's to decide, ask for their yes and say what goes on then."
)
# Where the card is the user's alone (a secret, its own file held back, a file named as a secret on
# its branch): take_in never puts it in. (1 Jan 2027, live: "the checks start once it is in the
# project" - the user clicked, and nothing did. {why}: the card's reason - the answer only said that
# it waits for their approval. Their click starts the Orchestrator again now, where its list has
# steps left: `PlanWaitMixin.card_decided`.)
WAITS_FOR_USER = (
    "It waits for the user on its card, for this reason: {why}. take_in cannot put it in this "
    "turn. Ask for their yes in your answer, with the reason in plain words, and say what goes on "
    "after it: their click starts you again where your list has steps left; with no list, ask them "
    "to write to you once it is in."
)
# Work that changes an instruction file (AGENTS.md, CLAUDE.md, GEMINI.md) or a file under .github
# (`waiting.steering`): a fact before `MAY`, nothing more - taking it in is the Orchestrator's
# judgement like any work's (the owner, 18 Dec 2026: "sil gitsin" - his own session merges a
# writer's branch that touched AGENTS.md on its own reading of the diff). {files}:
# `waiting.paths_said`'s.
STEERS_FACT = "It changes a file that steers agents: {files}."
# ...where its branch holds files named like secrets (`take_in_mixin._named_in`): a fact before
# `MAY`, no hold (the owner, 21 Dec 2026) - take_in's first call names them, its next takes it in.
NAMED_FACT = (
    "It holds files named like secrets: {files} - take_in names them to you once before it takes "
    "the work in."
)
# ...where its agent wrote a .env where the project has its own, which git leaves out: seen live
# (28 Dec 2026), a made-up one to try the app held its whole work. Said, no hold: the user may have
# asked for a line in theirs.
OWN_ENV = (
    "Its own {files} is not taken in: the project has one, which git leaves out and nobody "
    "changed. If the user asked for a change to theirs, tell them what to put there."
)
# ...where git ignores a file it made, by the project's rule or one of its branch's own: seen live
# (29 Dec 2026), its server's key, which held its whole work back.
GIT_IGNORES = (
    "Not taken in, git ignores it: {files}. It is deleted with the worktree when the work is taken "
    "in or discarded; if it is wanted, save it elsewhere first."
)
# ...and where it made nothing else (a trained model alone): the worktree is kept, on its card.
ONLY_IGNORED = (
    "Nothing to merge, git ignores all it made: {files}. It is in its worktree, {folder}, until "
    "the card is discarded; if it is wanted, save it elsewhere first."
)
# ...where its branch began from the user's uncommitted work (`git.SNAPSHOT_MESSAGE`; K74, live: an
# Orchestrator took the user's draft there for a leak and had it removed - from their folder too).
BEGAN_FACT = (
    "Its branch's first commit holds the user's own uncommitted work: no leak. Merging the "
    "branch, with take_in or from its card, does NOT commit that work: it stays uncommitted in the "
    "user's folder, and there is nothing to ask them about it. But what is taken out of it there "
    "goes from the user's folder too."
)
# After MERGED, where it brought in a lockfile at the project root (`waiting.ROOT_LOCKS`): once a
# hold (`merge.ROOT_LOCK_ASKED`, measured 29 Oct: `npm ci` / `uv venv` in a copy empty the
# project's own node_modules / .venv through the link), a fact since 0.2.1 - the model judges.
LOCK_FACT = (
    "{files} changed at the project root: an install in the agent's working copy may have emptied "
    "the project's own dependency folders (node_modules, .venv), which the copy shares by a link."
)
# The stored reason of a file that stays the user's click alone (`words.USERS_WORD_ONLY`,
# and an old card's lockfile note - compared with their notes, never changed), as take_in says it
# (`waiting.held_why`): "the user's word" read as if a sentence of theirs could take it in.
STORED_WORD = "taken only on the user's word"
CLICK_ONLY = "taken only by the user's click on its card - no word in a message takes it in"
# Each turn, in the Orchestrator's instructions: work of earlier turns still waiting (rebuilt each
# turn, so a summary cannot lose it). One line a piece, its {may} as under a report.
WAITING_HEAD = (
    "Work of earlier turns still waits, not in the project. take_in merges a piece, sends it as a "
    "pull request or discards it; the user may also use its card, and open its files, a picture or "
    "a page too, with one click in the Workspace:"
)
WAITING_LINE = "- {name} ({task}): {files} {place}; clashes: {clashes}{stopped}. {may}"

# spawn_agent's answer, of an agent on a branch just made.
NEW_BRANCH = "Its branch {branch} is new, started from {into}."
NOT_ON_IT = " Not on it: work that waits on its branch: {work}."

# take_in's answers.
MERGED = (
    "MERGED {sha}: {branch} is merged into {into}: one new commit there, not pushed. To take it "
    "out again, call the git tool with action revert and sha {sha}."
)
# ...a merge whose squash brought nothing ({into} held all of it already): no commit is made, so
# none is named to revert - HEAD is someone else's.
MERGED_NOTHING = (
    "MERGED: {branch} brought nothing new - {into} holds all of its changes already, so no commit "
    "was made for it."
)
# ...after any of them, where the words it gave as the user's (`said`) are none they wrote here.
NOT_THEIRS = "(The words in `said` were not recorded: the user wrote no such words in this chat.)"
# (G72: its last order was obeyed alone - "it waits", the reason and the way out dropped)
WAITS = (
    "WAITS: {why}. Nothing was done with it: it waits on its card, where the user's click starts "
    "you again only if your list has steps left - say why and what can be done next: by you where "
    "its reason says so, else by the user, who with no such list writes to you after it."
)
# ...way pull_request: the branch pushed and its pull request opened (`_pr_waiting`).
SENT = (
    "PULL REQUEST {url}: {branch} was pushed to origin as one commit and a pull request opened "
    "into {into}; nothing was merged here."
)
# ...where its push went in an earlier try with another title (`_pull_request`'s `pushed_title`).
KEPT_TITLE = (
    'Its pushed commit keeps the title "{title}" of the first try: the new message titled only '
    "the pull request."
)
# ...where its branch stays here (`keep_branch`: not where a secret KOLONİ knows is in its commits).
STAYS_HERE = "The branch stays here, with all its commits."
# ...the push went, `gh pr create` did not (`_pr_waiting`): the next call opens it, no second push.
PUSHED_ONLY = (
    "PUSHED {sha}: {branch} was pushed to origin as one commit, but no pull request was opened "
    "({why}). Call take_in with way pull_request again to open it - nothing is pushed twice: "
    "the commit pushed keeps the title it was pushed with, and a new message titles only the "
    "pull request."
)
# ...on gh's card, beside its line (`_git_gate`'s `shown`: the words sent, never judged as the
# command's): KOLONİ's line, then the pull request's title and body whole, as `gh pr create` is
# given them - the page shows them quoted, apart from KOLONİ's line.
PR_SHOWN = PR_SHOWN_HEAD + "\n{title}\n\n{body}"
# ...and on the push's own command row, which went (its exit 0).
PUSHED_ROW = "Pushed {branch} to origin as one commit {sha}."
# ...way discard: where the work is now (k-take-in-way, 0.2.1: the Orchestrator's discard destroys
# nothing that holds work - the branch stays, a folder holding what git does not is kept on disk).
DISCARDED = "DISCARDED: {name}'s work is not in the project. {where}"
LEFT_ON_BRANCH = (
    "It is left on branch {branch} at commit {tip}: git keeps it; only its worktree folder was "
    "removed, with what git ignores there. take_in with way back puts it on its card again as it "
    "was; if you tell its agent to go on (message_agent), it works on that branch again."
)
# ...where its folder stays: git does not check the branch out a second time.
LEFT_ANEW = (
    "While that folder is there, its agent told to go on (message_agent) begins on a new branch, "
    "without this work."
)
# ...where that folder could not be deleted (`WORKTREE_STAYS`).
LEFT_STAYS = "It is left on branch {branch} at commit {tip}: git keeps it. {stays}. " + LEFT_ANEW
LEFT_IN_FOLDER = "Its folder stays on disk as it was: {folder}"
# ...where its worktree's HEAD is not the branch's tip: a commit on no branch, or another.
LEFT_OFF_BRANCH = (
    "It is left on branch {branch} at commit {tip}, and its worktree folder stays on disk as it "
    "was - its HEAD is a commit the branch does not hold: {folder}"
)
# ...its agent opened again, which changed nothing of it (`_still_left`: a question is no decision).
STAYS_LEFT = (
    "{name}'s work stays discarded: nothing of it changed. take_in with way back puts it on its "
    "card again."
)
# way back (`_way_back`).
BACK = "BACK ON ITS CARD. {facts}"
NOT_BACK = "NOT BACK: {why}. Nothing was done."
NONE_LEFT = 'no work you discarded in this chat goes by "{name}"'
MORE_LEFT = '"{name}" names more than one discarded piece: {handles} - call take_in with one'
# ...where the user decided its card meanwhile, by their own click (`_not_decided`).
DECIDED = "DECIDED: {name}'s work was {how} on its card meanwhile; nothing more to do."
LEFT_BOTH = (
    "It is left on branch {branch} at commit {tip}, and its worktree folder stays on disk as it "
    "was, in {folder}: it holds files not committed. " + LEFT_ANEW + " take_in with way back puts "
    "it on its card again as it was: its agent goes on in that folder then."
)
# ...of a kept card that is no branch's (K3b-2: a plain copy's - work kept as KOLONİ closed or died,
# by an error, or from before - take_in takes none): where it is and how much (G56, live: the model
# was told nothing named it waited, and rewrote the work by another agent). {files}: `FILES_ONE`,
# `FILES_MANY`; {folder}: the card's, masked; {offers}: what the card offers - `USERS_TAKES`, or
# `USERS_DISCARDS` where none of its files can be taken in (`waiting.users_card`).
USERS_CARD = (
    "{name}'s work is kept on a card of the user's ({files}, in {folder}): only the user {offers}"
)
# ...why it is kept there, where its worktree could not be read (`_branch_unread`).
USERS_WHY = "{card} - {why}"
# ...and of an agent whose earlier piece did go in this turn (its newer one is what is told of).
WENT_BEFORE = " Its earlier work of this turn is in the project; this newer work is not."
USERS_TAKES = "takes it in, with Put it in on the card, or throws it away"
USERS_DISCARDS = "discards it, with Throw it away on the card: nothing on it can be taken in now"
# ...and what a branch that moved since its card holds that the card did not show (after MOVED).
MOVED_HOLDS = ": + {files} ({commits})"
NO_FILE = "no file changed"
NOTHING_WAITS = "nothing named {name} waits to be taken in"
# ...and to a second take_in of a piece that went in this turn.
ALREADY_IN = (
    "ALREADY IN: {name}'s work went into the project earlier in this turn; nothing more to do."
)
# ...and of a piece take_in sent as a pull request or discarded earlier in the turn: not in it.
ALREADY_SENT = (
    "ALREADY DONE: {name}'s work was sent as a pull request earlier in this turn ({url}); it is "
    "not in the project, and nothing more is to do."
)
ALREADY_DISCARDED = (
    "ALREADY DONE: {name}'s work was discarded earlier in this turn; it is not in the project."
)

# T1 - the app's own words beside the measured ones (not measured: KOLONİ's reasons, no decision
# of the model's rests on them alone).
# ...where a file of it would not go in with nobody asked, after all (it changed meanwhile).
NOT_ALONE = "a file of it changed or could not be taken as it was: its card shows which"
# ...where the user's own click on its card is being carried out right now (`decide_kept`).
DECIDING = "the user is deciding it on its card right now"
# T1, round 3 (the security review): a name that fits more than one waiting piece, with the
# handles the waiting list gives them ("Coder #3f2a91").
NAMES_MORE = '"{name}" names more than one piece that waits: {handles} - call take_in with one'
# ...or fits one alone, of an earlier agent than the last of that name, which has none (yet).
NAMES_EARLIER = (
    'the last agent named "{name}" has no piece that waits; what waits is an earlier one\'s: '
    "{handles} - call take_in with that name, number included, if you mean it"
)
# k-al-dal: why a waiting branch's take_in did not merge it (`_merge_waiting`) - a clash with
# what its branch is merged into, which its own agent puts right on its branch; its agent at work
# again; the user's uncommitted files in the way.
# Told an agent asked to settle its branch's clash while it holds what is not committed:
# KOLONİ merges nothing over that (`_bring_up`).
COMMIT_FIRST = (
    "Your branch {branch} does not merge cleanly into the project's {into}, and your working copy "
    "holds changes not committed, so KOLONİ brought nothing in: commit them, then bring your "
    "branch up to date (git merge {into})."
)
CONFLICTED = (
    "does not merge cleanly ({files}): message {name} with bring_up true to settle it with {into}, "
    "then take it in"
)
# ...to the user, who clicked its card.
CONFLICTED_CARD = (
    "does not merge cleanly ({files}): ask the Orchestrator to have {name} settle it with {into}"
)
AT_WORK = "{name} is at work again: its work waits until it is done"
# Discard all (Settings): a turn may still take the work in; the card does not show all it holds.
CHAT_AT_WORK = "its chat is still at work"
LOOK_FIRST = "it holds more than its card shows: open its chat to look at it first"
IN_THE_WAY = (
    "the user's uncommitted changes are in the way ({files}): a merge waits until they are "
    "committed"
)
# K48: beside why a merge waits for uncommitted changes, whether way uncommitted would put the work
# in now (`on_top.told`), and what is left where it would not.
TOP_MAY = (
    ". It can still go in: its agent began from those very changes. Call take_in with way "
    "uncommitted - nothing is committed, and Undo on its card gives each file back as it is now"
)
TOP_CANNOT = (
    ". Nor can way uncommitted put it in: {why}. Either those changes are committed first and "
    "take_in is called again, or the two are put together by hand"
)
# ...and its answer.
TOP_IN = (
    "PUT IN, with no commit: {files} - the agent's changes are in the project's folder. Nothing "
    "was staged or committed; tell the user so. Undo on its card gives each file back as it was."
)
# G98 (live): its own edits of this chat, told as "the user's", and a model asked the user for leave
# to commit its own change - said whose they are, by KOLONİ's record (`waiting.in_the_way`).
# (One only seen to change while its CLI worked, maybe the user's own save: `IN_THE_WAY_UNSURE`.)
# (Or put in from an agent of the chat's - by the user's own click maybe, to look at it first:
# not told to commit that.)
THIS_CHATS = "you made them, or KOLONİ put them in from this chat's agents"
COMMIT_THIS_CHATS = (
    "commit what you changed or took in yourself (the git tool){again}; what the user put in "
    "uncommitted on its card stays so until they say, and any other change there is the user's - "
    "leave it and tell them"
)
IN_THE_WAY_YOURS = (
    "uncommitted changes of this chat are in the way ({files}) - "
    + THIS_CHATS
    + ": look at their diff first, "
    + COMMIT_THIS_CHATS.format(again=" and call take_in again")
)
IN_THE_WAY_BOTH = (
    "uncommitted changes are in the way - this chat's ({yours}; "
    + THIS_CHATS
    + "): look at their diff first, "
    + COMMIT_THIS_CHATS.format(again="")
    + "; the user's ({theirs}): the user commits those first"
)
# G109 (live, 3 of 3 with a cheap model): a file that holds both its own lines and others' was told
# as "the user's: the user commits those first" - which could not be done; the model then committed
# the user's unfinished block with its own. Said as it is (`waiting.whose`: "mixed").
# {holds}: "holds" for one file, "hold" for more (`waiting.in_the_way`).
# G114 (live, a cheap model twice "corrupt patch at line 17"): the git tool's stage with own true
# stages only what the chat wrote - offered first; what is left where it cannot, its answer says
# (`own_stage.OTHER_WAY`: by whether the reader's shell can write `.git`).
IN_THE_WAY_MIXED = (
    "{files} {holds} both changes of this chat (yours, or put in from its agents) and uncommitted "
    "changes KOLONİ has no record of you making: if you commit, only this chat's - look at the "
    "diff first, then stage them with the git tool's stage with own true (it stages only those and "
    "leaves the rest uncommitted in the file); where it cannot, it says why and what is left to do "
    "- or ask the user what to do with theirs"
)
# ...and one where whether HEAD holds all its own changes already is not known (`own_stage.left`),
# or that was only seen to change while its CLI worked - maybe the user's save
# (`own_stage.watched`): not told to commit what may be none of its own.
IN_THE_WAY_UNSURE = (
    "in {files} there are uncommitted changes, and KOLONİ cannot tell whether any of them is "
    "yours: look at the diff first - commit only what is yours; the rest is the user's - leave it "
    "and tell them"
)
# ...the git tool's stage and commit of such a file - or of one the chat never wrote -, said after
# what was done (no refusal: the model judges what the user asked); {files}: `waiting.paths_said`'s.
STAGED_NOT_YOURS = (
    "\nIn {files} there are uncommitted changes KOLONİ has no record of you making - they may be "
    "the user's unfinished work: look at the diff (git diff --cached) before you commit."
)
# ...and, of those, the files that hold its own changes too ("mixed"): how to stage those alone. A
# file it never wrote has no lines of its to stage (F703: that was said of the user's own files).
STAGED_OWN_FIRST = (
    " To commit only your own changes in {files}, unstage it and stage it again with own true "
    "(the git tool: it stages only what you wrote in this chat); where it cannot, it says why and "
    "what is left to do."
)
COMMITTED_NOT_YOURS = (
    "\nThis commit holds uncommitted changes in {files} that KOLONİ has no record of you making - "
    "they may be the user's unfinished work: say so in your answer."
)
# ...and a file staged only in part (review of G109: the user's own staged work, the Orchestrator's
# edit on top, went in unsaid) - whose lines those are KOLONİ cannot tell.
COMMITTED_UNSEEN = (
    "\nThis commit holds changes in {files} that were staged only in part - KOLONİ cannot tell "
    "whose lines went in: they may be the user's. Say so in your answer."
)
# ...after either, once: how to take it back - of a repository's first commit, which has no `~1`,
# `TAKE_BACK_FIRST` in its place (`waiting.taken_back`); none where HEAD is detached.
TAKE_BACK = "git reset --soft {sha}~1 takes this commit and any after it back, with no change lost."
TAKE_BACK_FIRST = (
    "git update-ref -d HEAD takes this first commit and any after it back, with every change left "
    "staged."
)
COMMIT_BACK = " " + TAKE_BACK
# ...and KOLONİ's own line at the answer's end, one sentence a commit (`waiting.commits_not_yours`):
# a record, not a verdict - also where the user asked to commit everything. Plain text: the page
# draws it as written, and keeps it in sight beside a finished answer's fold (`UNFOLDED`).
COMMIT_UNSEEN = (
    "The commit {sha} ({subject}) holds changes in {files} that were staged only in part - KOLONİ "
    "cannot tell whose lines went in: they may be yours. If they were yours and not ready, "
    + TAKE_BACK
)
COMMIT_NOT_YOURS = (
    "The commit {sha} ({subject}) also holds changes that were in {files} before this answer "
    "began. If they were yours and not ready, " + TAKE_BACK
)
# G108 (live): a branch begun from the folder with the Orchestrator's own uncommitted edits in it
# was told to take_in in the card's words ("where you had changes ...: commit yours, then Merge") -
# "you" and Merge are the user's; the model rewrote the agent's work by hand. Said in its own terms
# (`waiting.lead_look`): its own edits it commits; the user's (or both) wait for the user's Merge.
BRANCH_YOURS_LEAD = (
    "the agent changed {files} where there were changes of this chat, not committed when it began "
    "- "
    + THIS_CHATS
    + ": look at their diff first, "
    + COMMIT_THIS_CHATS.format(again=" and call take_in again")
)
# ...and, once such a hold was let go and the merge went, KOLONİ's own line under the answer
# (`waiting.merged_over`): a CLI's "own" writes are what KOLONİ saw change while it worked - the
# user's save in that time too (review of G108) - so the drop is not silent. Plain text: the page
# draws it as written.
MERGED_OVER = (
    "Merged {name}'s work over changes in {files} that were not committed when it began - by "
    "KOLONİ's record they were this chat's own: the Orchestrator's, or put in from its agents. If "
    "one was yours, git revert {sha} takes the merge back."
)
# (review: KOLONİ knows only that it has no record of them - a command of the Orchestrator's own, a
# formatter or a lockfile, writes no record - so "the user's" is not said as a fact)
# (how both end: `waiting.and_lead` tells no next call of take_in beside it)
USERS_MERGE = "this waits for the user on its card (Put it in) - say so in your answer"
BRANCH_USERS_LEAD = (
    "the agent changed {files} where there were changes not committed when the agent began that "
    "KOLONİ has no record of you making - the user's, or a command's of yours: " + USERS_MERGE
)
BRANCH_OVER_USERS_LEAD = (
    "{files}: the agent changed what was not committed when it began, changes KOLONİ has no "
    "record of you making - the user's, or a command's of yours: " + USERS_MERGE
)
MARKED = "{files} still holds git's conflict marks: its agent takes them out first"
# k-al-dal, its review: a path held back when the card was made (a secret given in its turn, the
# project's own file there) that is on the branch since - never merged or pushed from that card.
HELD_BACK = (
    "{files} was held back from this card when it was made and is on the branch now: "
    "never merged or sent from this card - take it off the branch, or Throw it away"
)
# ...on Discard of a waiting branch whose worktree holds what its card does not show.
DISCARD_HOLDS = (
    "its worktree {folder} holds what this card does not show - Throw it away again deletes it"
)
# ...a card that held anything back (a secret given in its turn, the project's own file there) is
# the user's: never take_in's (HELD_THEIRS); said once on the card, the user's click goes on
# (HELD_CARD) - a secret's value lives only in the turn it was given in.
# ...and every one of those: the user's alone, said to the model, which judges what it does next.
THE_USERS_ALONE = "the branch is the user's alone to decide, from its card"
HELD_THEIRS = (
    "its card held back {n} file(s) - named as a secret, holding one, or the project's own file "
    "there{files}: " + THE_USERS_ALONE
)
# ...the last kind by name, so that the user can be told which.
HELD_NAMED = " ({files}, which the project has and git leaves out)"
# ...and what the card says of such a file (`_commit_line`).
BRANCH_THEIRS = (
    "not taken: the project has its own file there, which git leaves out - the "
    "merge would write over it"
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
# ...where the agent's own commits on its branch hold a file named as a secret (`_named_in`; for a
# pull request `secret_in_push`): the Orchestrator's to decide (the owner, 21 Dec 2026: "the model
# decides - a filled .env can go to .gitignore") - take_in's first call of such a card at its tip
# tells it the names and takes nothing in (NAMED_TOLD, `_told_once`); its next goes on. Said on
# the card before the user's Merge (NAMED_CARD). Names only, never a value.
NAMED_AGAIN = ". Said once: call take_in again to take it in as it is, or deal with the file first"
NAMED_TOLD = (
    "this work holds files named like secrets: {files} - decide before it goes in: where such a "
    "file should not be in the project's history or leave the machine, have it left out (tell the "
    "agent, or have it added to .gitignore and taken out of the commits); take it in as it is "
    "only where it is meant to be there (an example file, a test fixture)" + NAMED_AGAIN
)
NAMED_CARD = (
    "This branch's commits hold {files}, named as a secret: Put it in brings them into your "
    "branch's history."
)
# ...beside its facts, where the branch began from the last commit, not the user's folder (the
# card's `FROM_HEAD`, said to the Orchestrator: what take_in would bring is without their changes).
FROM_HEAD_FACT = (
    "{branch} began from the project's last commit, not the user's folder as it was ({why}): the "
    "user's uncommitted changes are not in it."
)
# What a look at a finished agent's worktree passed by (`Copy.unread`), after its facts.
NOT_OPENED = "Not looked at, it cannot be opened: {files}."
# ...on a merged card, where its worktree held what the merge did not take (the user's to look at);
# `files`: which, in brackets, where git says (`waiting.left_out`).
WORKTREE_KEPT = "Its worktree is kept in {folder}: it holds what the merge did not take{files}"
# The note there of a file that waited to be opened (`copies.SHUT`): nothing looks at it again.
NOT_MERGED = "it could not be opened as its agent ended, so it was not merged"
IN_WORKTREE = ": it is in its worktree"
# ...and the last words of take_in's answer then (live: Codex luna left it out of its own, 2 of 2).
TELL_SHUT = (
    "Not in the project: {files} - could not be opened as its agent ended. In your answer, tell "
    "the user this, naming each of these files."
)
# ...or could not be deleted (a folder in it nobody may open).
WORKTREE_STAYS = (
    "Its worktree folder could not be deleted: what is left of it stays in {folder} - KOLONİ may "
    "delete it at a later start, so copy out first what is wanted from it"
)
# Open pull request clicked where git's config names no origin on GitHub (`_pr_now`: no gh asked).
NOT_ON_GITHUB = "origin is not on GitHub"
# git gave no digest of its config (`config_digest`): no push on a config nobody looked at.
CONFIG_UNSAID = "git did not say its config"
# A merged card whose branch went up to origin on an earlier click whose pull request failed.
SENT_STAYS = (
    "{branch} was pushed to origin on an earlier click: it is still there - delete it there if "
    "you do not want it"
)
