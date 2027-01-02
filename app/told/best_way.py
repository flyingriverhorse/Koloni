"""What is told where the user asked for the best of several ways (`app.agent.best_way`)."""


# --- To the Orchestrator: beginning ---------------------------------------------------------------

# How what the wish asks (`told`) is said in the answer (`ChatRowsMixin._wish_told`), not on
# spawn_agent: live (26 Dec 2026), Claude Code loads that tool's description once it reaches for it,
# so haiku opened none, 2 of 2; with the words after the message it opened two.
THIS_ANSWER = "(KOLONİ, for this answer only: {said}.)"

# What the Orchestrator is told while the wish is open (`told`).
WISH_TOLD = (
    "the user asked for the best way (/best) in this message: {first}pick the role the task needs "
    "(one that only looks, as a Tester or a Reviewer, is no way) and open {count} of it at once "
    "with spawn_agent - each does the whole task its own way, on a branch of its own, and KOLONİ "
    "looks at each as it ends. Open only the ways now: other work of the message comes after this "
    "round, or you do it yourself. As each ends, KOLONİ tells you its facts on it and you decide "
    "whether to wait for the rest; once none is at work, its facts on all side by side and how to "
    "go on: up to {rounds} in all. Say in your first words how many of which role you open"
)

# ...and before that, while it has not said what it looks for (`Wish.looks_for`).
SAY_LOOKS = (
    "first call try_ways with looks_for, so that KOLONİ can tell the user what you look for (it "
    "starts nothing twice), then "
)

# ...and before both in a chat with Spec and plan on: which comes first.
DESIGN_FIRST = (
    "Spec and plan is on, and the design comes first: open none before the user's yes to it - the "
    "approved work is an answer of its own, and there you start them with try_ways. Where the job "
    "needs no design, "
)
COUNT_USERS = "{n} (the user's number)"

# With Plan first on (`Wish.plans`): what it is told, and KOLONİ's fact once they are back.
PLANS_TOLD = (
    "the user asked for the best way (/best) in this message, with Plan first on: {first}open "
    "{count} agents of the role the task needs at once with spawn_agent - each reads the project "
    "and answers with its own plan for the whole task, changing nothing; their reports come back "
    "to you in this answer. Then tell the user each plan in short and how it meets what you look "
    "for, and end your answer with the one plan you take, written out whole - it is this turn's "
    "plan, which the user approves: say whose it is and why. Say in your first words how many of "
    "which role you open"
)
COUNT_YOURS = "2 to {most}"

CHANGE = (
    "You look for: {list}. If the user adds to that or changes it, call try_ways with change true "
    "and looks_for, the whole list as it is then; else leave it"
)
NO_LIST = "(not said yet)"

# --- To each way ----------------------------------------------------------------------------------

# ... and as a way is given it (`joins`), and one at work as it changes.
LOOKED_FOR = (
    "KOLONİ: several agents do this job at once, each its own way, and the user gets the best. "
    "They are compared by: {list}. {how}"
)

LOOKED_NOW = (
    "KOLONİ: what the ways of this job are compared by has changed. It is now: {list}. {how}"
)

LOOKED_WORK = (
    "Do the job so that each holds, and say for each in your report what you did and how you "
    "checked it, or that you did not check it."
)
LOOKED_PLAN = "Say for each in your plan how it is met."

# A way has no `remember` (`joins`): live (26 Dec 2026), two at work at once kept nearly the
# same sentence twice. The Orchestrator, who reads them all, keeps it once.
LEARNED = (
    "KOLONİ: you are one of several agents that do this job, each its own way, and none of you "
    "writes into the project's memory. If you find out something the next agent would otherwise "
    'have to find out again, end your report with it, in one short sentence after "What I '
    'learned:". Nothing found out: leave it out.'
)

# What a plan's agent is told before its first step.
WAY_PLANS = (
    "KOLONİ: several agents work on this job, each its own way, and Plan first is on: write a plan"
    " only. Read and search the project as much as you need, but change nothing - you have no tool"
    " that writes or runs. Answer with your plan: the steps in order, the files that will change, "
    "and the risks. The Orchestrator reads each plan and proposes one to the user."
)

# --- To the Orchestrator: as a way ends while others work -----------------------------------------

# In the answer its report wakes (`told`). Measured on real work (Jan 2027): the way that was taken
# was ready at 5 to 19 minutes, and the others, then thrown away, were waited for 13 to 23 more.
ONE_ENDED = (
    "{change}. Of the ways of the user's best way (/best) these ended: {ended}; still at work: "
    "{working}. Open no more now, and take one in only once the round is over. Decide now whether "
    "to wait for the rest, and say in one sentence which and why. Where it is a matter of taste, "
    "or the user asked to wait for all (a number only says how many to open), wait: end your "
    "answer, and the next that ends starts you again. Where what you look for can be checked and "
    "one that ended meets it, more ways add little: stop each of the rest with stop_agent - what "
    "it did is kept, and the last stop's answer brings KOLONİ's facts on the round and how to go "
    "on"
)

# --- To the Orchestrator: after a round -----------------------------------------------------------

# ... once a round is done and another may be run (`Wish.deciding`): the Orchestrator decides. With
# the round's order, and in each answer till then a reminder.
DECIDING = (
    "the user's best way (/best) waits for your word after round {done} of {rounds}: another "
    "round, or your answer ends it, as KOLONİ's facts on that round say. {change}"
)

NEXT_ROUND = (
    "Decide on another round: {left} left. It is done when what you look for holds. Look at the "
    "best one as the user would: what is weak in it, what another did better, what a Tester or a "
    "Reviewer found. Only what would make it clearly better is worth a round; a small thing you "
    "mend or say. Where the user said how far to go, go that far without asking; else ask first "
    "with ask_user, in one short question that says what would get better, as it costs about as "
    "much again. For a round, open {count} of {role} at once with spawn_agent, each with round_why "
    "(one without it only mends or looks), and tell them what this round showed: they begin from "
    "the project as it is now."
)

TAKE_ONE = (
    "Take in the one you judge best with take_in, with why, and in judged what does not hold in "
    "each way - or none, where none is better than the project as it is. None taken: the ways wait "
    "on their cards. Once one is in, discard each other one, of earlier rounds too and one you "
    "stopped too, with take_in (way discard), and tell the user which, and that git keeps their "
    "branches: where they ask for one back, take_in with way back. Leave on its card one the user "
    "wants to see or compare, one another round needs, and one that a limit, an error or the user "
    "cut short, changes files that steer agents or holds something for the user to decide."
)

# ... of ways whose result is what they say, not a file.
SAY_ONE = "Say which answer you judge best and why: they changed no file, so none is taken in."

# What the Orchestrator alone is asked with an order, one short list (`_steps`): whether what it
# looks for holds, which it takes, whether to go on - and, where it ends, the table.
STEPS = " Now, in this order: {steps}"
COMPARE = "Go through what you look for one by one, for each way: {list}."
COMPARE_ASKED = "what the user asked for"  # (it named nothing: `Wish.looks_for`)

TABLE = (
    "end your answer with a small table in the user's language: a row for each thing you look for"
    '{values}, a column for the project before and one for each way, "not looked at" where nobody '
    "looked. Say in a sentence what got worse than before."
)
TABLE_VALUES = " with what KOLONİ measured"
IF_OVER = "If you open no other round, say why and "

# With the last order, to an Orchestrator that has `remember`; the chat's line does not say it.
KEEP = (
    "{when} keep what came out for the next chats: call remember once with one short sentence, "
    "kind tried - what was tried, what came out and why, with what was measured, before and after."
    " Say it where none was clearly the best, or one stopped or failed. If nothing of it would "
    "help a next agent, keep nothing. And they write nothing into the memory themselves: where a "
    "report ends with what its agent learned, keep what the next agent would trip over too, each "
    "once, kind works."
)
KEEP_NOW = "Before your last message,"

KEEP_IF_OVER = (
    "Only if you end here (after another round you are asked again), before your last message"
)
