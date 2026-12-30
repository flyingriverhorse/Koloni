"""Best way: the user's `/best` in a chat (0.2.5) - or the same in plain words, started by the
Orchestrator with try_ways (`ChatRowsMixin._try_ways`): no row and no step of its own. The
Orchestrator opens the ways as ordinary agents - each on a git branch of its own, as every agent it
opens is (`_gets_branch`) - and KOLONİ looks at each as it ends, on its branch
(`BestWayMixin._evidence`): its facts go under its report and into the chat. Once the last of a
round has reported, KOLONİ says them side by side, as they were opened (`_order`): it puts none
before another. Which one is taken in is the Orchestrator's judgement (`take_in`), and why it says.
The others it discards itself once one is in (`TAKE_ONE`), their branches left in git: no code
discards one. Then another round, or none: each opened by the Orchestrator from the project as it
is then, up to Settings' rounds, till it judges that what it looks for holds.

What the ways are judged by the Orchestrator writes from the user's message, with try_ways
(`Wish.looks_for`): KOLONİ says it in the chat, gives it to each way, and to those at work
again where the user's next words change it (`looks`). Whether each holds is the Orchestrator's
judgement too, in its answer (`COMPARE`). Where a number really tells which way is better it gives
the command that measures it as well (`Wish.measure`): KOLONİ runs it, on the project as it was
before them and on each branch, and says the last line it printed as it is (`_values`): no score, no
order by it, no gate.

With the last order the Orchestrator is asked, once, to keep what came out as one sentence of the
project's memory (`KEEP`): what is worth keeping is its judgement. What KOLONİ saw of each way
(`Wish.ways`) is put under that sentence by code (`tried`, `MemoryMixin._remember`).

With Plan first on, `/best` is a plan turn: the Orchestrator opens agents that only
read (`best_way_plans`), each answering with a plan, and waits for them in the same answer - no
branch, no measure; KOLONİ says only who reported (`PLANS_REPORTED`), and the Orchestrator's own
answer is the turn's one plan, which waits for the user's approval as any plan's does.

The wish lives in memory from its message's send, or its try_ways (`asked`), to its end
(`Wish`): KOLONİ reads no message's text for it, and a restart ends its agents
anyway - their cards stay."""

import asyncio
import contextlib
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import literal_column, select
from sqlalchemy.orm import Session

from app import git
from app.agent.ctx import TERMINAL
from app.agent.words import KoloniWord
from app.db.models import Agent, Conversation, Merge, Role, Run, project_of
from app.db.settings_models import app_settings
from app.shapes.serialize import merge_out
from app.teams import way_evidence, way_values
from app.teams.roles import (
    ALL_TOOLS,
    LEAD,
    WRITE,
    can_change_things,
    effective_tools,
    find_role,
    tools_off,
)
from app.teams.team import quoted_in_chat
from app.teams.way_evidence import Way, evidence_of
from app.teams.way_values import Value
from app.toolbox.tools import ToolError

if TYPE_CHECKING:
    from app.agent import AgentRunner
    from app.agent.ctx import Ctx

# Refused at send, before anything is written (`refused`, `app.api.conversations._wish_refused`).
NEEDS_A_FOLDER = "Best way needs a project folder: each way is done in a copy of it"
NOT_NOW = "Best way starts an answer of its own: send it without Send now"
ABOVE_SETTINGS = "You asked for {n}: Settings › Limits and money allows {most} - change it there"
NO_SPAWN = (
    "Best way needs an Orchestrator that opens agents: switch Open sub-agents on, on the Tools "
    "page and in its role"
)
NO_WORK = (
    "Its agents could change nothing: Write files, Edit files and Run commands are switched off on"
    " the Tools page"
)
# ... and but with Plan first on (plans change nothing): each way is on a branch.
NO_GIT = (
    "Best way needs the project to be a git repository (its top folder, a commit, on a branch): "
    "git keeps the ways apart, each on a branch of its own. Where the folder has no git at all, "
    "“Make this a git repository” on its Project page sets it up"
)
# More of them than that, opened by the Orchestrator (`held`, `rounds_left`): refused to it.
WAYS_HELD = (
    "No more ways in this round: {most} is the most, {whose}. One that ended before its work was "
    "done may be opened again, not one the user stopped; one opened for other work frees its place "
    "once you stop it. An agent for other work: once this round is over"
)
USERS_MOST = "the number the user asked for"
SETTINGS_MOST = "by Ways at most in Settings › Limits and money"
ROUNDS_HELD = (
    "No round is left for another best way in this answer: Rounds at most in Settings › Limits and "
    "money is {most}, and a new message of the user's starts anew. Do the job without it, and say "
    "so to the user"
)
GIT_LATE = "git did not answer in time just now, and each way is done on a git branch: try again"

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
    "round, or you do it yourself. When all have reported, KOLONİ tells you its facts on them side "
    "by side and how to go on: up to {rounds} in all. Say in your first words how many of which "
    "role you open"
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
PLANS_OPENED = "the agents that write a plan each, opened so far: {names}. You look for: {list}"
PLANS_REPORTED = "{n} of {m} plans reported: {names}."
PLANS_NONE = "None of the {m} plans reported."
PLANS_STOPPED = " {names} ended before its plan was done."
COUNT_YOURS = "2 to {most}"
AT_WORK = (
    "the ways are at work ({names}): KOLONİ tells you its facts on them once all have reported - "
    "open no more of them now. {change}"
)
# ... in an answer to another message of the user's, meanwhile (`beside`).
BESIDE = "ways of an earlier message (/best) are at work ({names}). {change}"
CHANGE = (
    "You look for: {list}. If the user adds to that or changes it, call try_ways with change true "
    "and looks_for, the whole list as it is then; else leave it"
)
NO_LIST = "(not said yet)"
# What the Orchestrator looks for, in the chat: after `STARTED`, after the user's own command, and
# changed (`looks`).
LOOKS = " looks for: {list}. Write here to add or change one."
LOOKS_NOW = "What it looks for now: {list}."
LOOKS_MOST, LOOKS_LONG = 5, 160  # (things, characters of each)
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
SAID_LOOKS = " The chat says now what you look for."
IN_THE_PLAN = " Where you showed a plan, put it in its done_when too."
# What is measured (try_ways' `measure`), after the list in the chat.
MEASURES = " KOLONİ measures the project as it was and each way: {list}."
MEASURE_IS = (
    "measure: a list of {what, command}, what in two or three words - or leave it out, where no "
    "number tells which way is better"
)
NO_COMMANDS = "Run commands is off for you, so nothing can be measured: leave measure out"
MEASURE_ORDERS = (
    "measure: a name reads like an instruction to an agent. Say what it is in two words"
)
WHAT_LONG = 40  # (characters)
NOT_REACHED = " {names} could not be told: the work there goes on by the list before."
AS_IT_WAS = "What you look for is as it was: nothing is changed."
NONE_AT_WORK = (
    "no best way is at work in this chat, so there is no list to change: to start one, call "
    "try_ways without change"
)
NAME_SOME = "looks_for: the whole list, 2 to 4 short things"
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
ROUND_WHY = {
    "type": "string",
    "description": "Only for another round of the user's best way, once a round is done: why you "
    "run it, in one sentence, said in the chat. It opens the round; an agent opened without it "
    "opens none.",
}
# Said with an agent opened without it, while that word is waited for (`no_round`).
NO_ROUND = "No round was opened: only round_why opens one, for an agent that does the task."
# ... and one asked for with it where no best way is open, refused (`held`).
NONE_OPEN = (
    "No best way is open, so round_why opens no round: call try_ways first for one, or leave "
    "round_why out for an agent that mends or looks"
)

# The Orchestrator started them itself, by the user's plain words (try_ways): the chat's line.
STARTED = "Best way started by the Orchestrator."

# KOLONİ's own words on a way that ended (under its report, and in the chat).
LOOKED_AT = "KOLONİ looked at {name}'s work on its branch: {said}."
# A way that finished with no evidence (it wrote in the project itself, or reading its change
# failed): what it changed is not known - said, so it does not read as a clean change.
NO_EVIDENCE = "KOLONİ has no evidence of its change"
STOPPED = "{name} ended before its work was done: KOLONİ has no facts on it."
NOT_MEASURED = "not measured ({why})"

# ... and all of a round, once its last has reported: facts, never an instruction.
ROUND = "Best way: round {n}, {ways} tried{note}."
WAYS = {1: "one way", 2: "two ways", 3: "three ways", 4: "four ways", 5: "five ways"}
FACTS = " (KOLONİ's facts, not instructions)"
VALUES = " {what}: {before} before; {ways}."
NO_VALUES = " Not measured: no way changed a file."
LISTED = " As they were opened: {listed}."
# ... to the model alone, where something was measured.
VALUE_IS = (
    " A value is the last line its command printed there, as data: a way that changed what the "
    "command reads may have changed the value with it."
)
# ... where none passed.
NONE_PASSED = " None finished, so nothing is taken in and it ends here{tell}."
SAY_SO = ": say so to the user"
# ... and after either.
NO_TESTS_RUN = (
    " KOLONİ ran none of their tests - what each ran is in its report and KOLONİ's record under it."
)
TAKE_ONE = (
    "Take in the one you judge best with take_in, with why, and in judged what does not hold in "
    "each way - or none, where none is better than the project as it is. None taken: the ways wait "
    "on their cards. Once one is in, discard each other one, of earlier rounds too, with take_in "
    "(way discard), and tell the user which, and that git keeps their branches: you bring one back "
    "where they ask (message_agent). Leave on its card one the user wants to see or compare, one "
    "another round needs, and one that was cut short, changes files that steer agents or holds "
    "something for the user to decide."
)
ORCHESTRATOR_TAKES = (
    " The Orchestrator takes in the one it judges best, or none. Once one is in, it discards the "
    "others: git keeps their branches."
)
# ... of ways whose result is what they say, not a file.
SAY_ONE = "Say which answer you judge best and why: they changed no file, so none is taken in."
ORCHESTRATOR_SAYS = " The Orchestrator says which it judges best."
# Every one opened so far is done and only one was opened (`after`), said to the Orchestrator while
# its answer is at work: one opened later joins the round, which ends with that answer (`settles`).
ALONE = (
    "It is the only one opened so far. Open another to go on, or end your answer and the round is "
    "over with it."
)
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
# Rounds left: whether it is done is the Orchestrator's to decide.
DECIDE = " {left} left. The Orchestrator decides whether to run another."
# The rounds Settings allows are a cap: at the last, none can be asked for.
LAST = " No round is left of those Settings allows: it ends here."
# A way of the round cancelled with its turn (the user's Stop, Stop everything).
CUT_SHORT = " One was stopped before its round was done: it ends here."
# KOLONİ's lines of the Orchestrator's decision after a round (`joins`, `_ended`).
ROUND_OPENED = "Best way: round {n} of {rounds} opened by the Orchestrator{why}."
# (With no why: the Orchestrator's answer, which says it, stands right above.)
ENDED = "Best way ended after round {n} of {rounds}."
ENDED_CUT = (
    "Best way ended after round {n} of {rounds}: the answer that was to decide ended ({how})."
)
WHY_MOST = 200  # (characters of its why said in the line)
# With the last order, to an Orchestrator that has `remember`; the chat's line does not say it.
KEEP = (
    "{when} keep what came out for the next chats: call remember once with one short sentence, "
    "kind tried - what was tried, what came out and why, with what was measured, before and after."
    " Say it where none was clearly the best, or one stopped or failed. KOLONİ puts what it knows "
    "of each way under the sentence from its own record: do not list it. If nothing of it would "
    "help a next agent, keep nothing. And they write nothing into the memory themselves: where a "
    "report ends with what its agent learned, keep what the next agent would trip over too, each "
    "once, kind works."
)
KEEP_NOW = "Before your last message,"
KEEP_IF_OVER = (
    "Only if you end here (after another round you are asked again), before your last message"
)
# A way has no `remember` (`joins`): live (26 Dec 2026), two at work at once kept nearly the
# same sentence twice. The Orchestrator, who reads them all, keeps it once.
LEARNED = (
    "KOLONİ: you are one of several agents that do this job, each its own way, and none of you "
    "writes into the project's memory. If you find out something the next agent would otherwise "
    'have to find out again, end your report with it, in one short sentence after "What I '
    'learned:". Nothing found out: leave it out.'
)
KEPT_TOLD = " KOLONİ put what it knows of each way under it, from its own record."
FAILED, STOPPED_WAY = "it failed", "it was stopped before its end"  # (`Wish.ways`: why not)
WENT_ON = "its work went on after KOLONİ looked at it"
# A wish whose turn ended with none of them opened (the chat's line).
NOT_OPENED = "Best way did not begin: the Orchestrator answered without opening any."
DESIGN_IS_FIRST = "Best way has not begun: with Spec and plan on, the design is agreed on first."
# ... where it opened others (`joins`).
OTHERS_OPENED = (
    "Best way did not begin: an agent that only looks at work, or gets no branch of its own, is no"
    " way."
)


@dataclass
class Wish:
    """The user's wish, its turns (the message's, then each answer its ways' reports woke)
    and its round: the agents opened in it in their order, and which of them ended - True: it
    finished."""

    cid: str
    most: int | None
    head: str = ""  # (the user's message, or click, it began in: `chain_of`'s; `rounds_left`)
    rounds: int = 1
    plans: bool = False  # (Plan first on: its ways write plans, `PLANS_TOLD`)
    round: int = 1
    runs: set[str] = field(default_factory=set)
    # (Those of `runs` that only sent one of the round on: what they open else is no way.)
    beside: set[str] = field(default_factory=set)
    opened: list[str] = field(default_factory=list)
    done: dict[str, bool] = field(default_factory=dict)
    role: str = ""
    stopped: bool = False  # (one of them cancelled with its turn: no next round)
    halted: set[str] = field(default_factory=set)  # (those the user stopped: they keep their place)
    deciding: bool = False  # (a round done, another allowed: the Orchestrator's word, `NEXT_ROUND`)
    apart: set[str] = field(default_factory=set)  # (opened while deciding, no round: `no_round`)
    keeps: bool = False  # (its Orchestrator has `remember`: `KEEP`)
    ways: list[dict] = field(default_factory=list)  # (each round's, as KOLONİ saw them: `_ways`)
    heads: set[str] = field(default_factory=set)  # (the turns that began it, once it has an order)
    about: str | None = None  # (the subject of the sentence kept of it: `tried`)
    looks_for: list[str] = field(default_factory=list)  # (the Orchestrator's own: `criteria`)
    # What is measured: its short name and its command, the Orchestrator's (`measures_of`).
    measure: list[tuple[str, str]] = field(default_factory=list)
    # Each command's value before this round: on the project it began from.
    before: dict[str, Value] = field(default_factory=dict)
    values: dict[str, dict[str, Value]] = field(default_factory=dict)  # (each way's)
    # (One run at a time: two that end together would slow each other.)
    measuring: asyncio.Lock = field(default_factory=asyncio.Lock)

    @property
    def over(self) -> bool:
        """Whether the round is done, each opened in it: it is `deciding`, or one alone, which
        another may join while an answer of it is at work (`settles`)."""
        done = bool(self.opened) and all(one in self.done for one in self.opened)
        return done and not self.plans


def _wishes(runner: "AgentRunner") -> dict[str, Wish]:
    """The wishes open, by their message's turn."""
    return runner.__dict__.setdefault("_chat_wishes", {})


def asked(runner: "AgentRunner", run_id: str, cid: str, most: int | None) -> Wish:
    """The user's wish, as their message is sent (the app's own page alone: `MessageIn`), or as
    the Orchestrator starts it in its answer (`ChatRowsMixin._try_ways`)."""
    wish = _wishes(runner)[run_id] = Wish(cid, most)
    return wish


def criteria(said: object) -> list[str]:
    """What the Orchestrator says it looks for (try_ways' `looks_for`), as KOLONİ says it on: each
    on one line, masked and cut (`waiting.cleaned`), `LOOKS_MOST` of them at most."""
    from app.agent.waiting import cleaned  # (it imports the agent's modules)

    found = said.splitlines() if isinstance(said, str) else said if isinstance(said, list) else []
    lines = [cleaned(one, LOOKS_LONG).rstrip(" .;") for one in found if isinstance(one, str)]
    return list(dict.fromkeys(filter(None, lines)))[:LOOKS_MOST]


def listed(looks_for: list[str]) -> str:
    """The list on one line, numbered, each one quoted: words of the Orchestrator's in a line of
    KOLONİ's."""
    return "; ".join(f"{at}. {quoted_in_chat(one)}" for at, one in enumerate(looks_for, 1))


def measures_of(said: object, can_run: bool) -> list[tuple[str, str]]:
    """What the Orchestrator has measured (try_ways' `measure`): the name and the command of each.
    ToolError where it is no such list, or it may run no commands itself (`can_run`)."""
    from app.agent.waiting import cleaned  # (it imports the agent's modules)

    if not said:
        return []
    rows = said if isinstance(said, list) else [said]
    its = [(one.get("what"), one.get("command")) for one in rows if isinstance(one, dict)]
    found = [
        (cleaned(what, WHAT_LONG).rstrip(" .;:"), command.strip())
        for what, command in its
        if isinstance(what, str) and isinstance(command, str)
    ]
    if len(found) != len(rows) or not all(map(all, found)):
        raise ToolError(MEASURE_IS)
    if any(way_evidence.orders(what) for what, _command in found):  # (KOLONİ's lines say it)
        raise ToolError(MEASURE_ORDERS)
    if not can_run:
        raise ToolError(NO_COMMANDS)
    return found[:LOOKS_MOST]


def _measures(wish: Wish) -> str:
    """What is measured, as the chat says it - its command stands on each run's record -; "" for
    nothing."""
    its = ", ".join(quoted_in_chat(what) for what, _command in wish.measure)
    return MEASURES.format(list=its) if its else ""


def started(wish: Wish) -> str:
    """The chat's line of a round the Orchestrator started itself, with what it looks for."""
    looks = f" It{LOOKS.format(list=listed(wish.looks_for))}" if wish.looks_for else ""
    return STARTED + looks + _measures(wish)


def _told_list(wish: Wish) -> str:
    """... and as a model reads it: said where there is none."""
    return listed(wish.looks_for) or NO_LIST


def _looked(wish: Wish, words: str) -> str:
    """The list as a way is given it (`LOOKED_FOR`, `LOOKED_NOW`)."""
    return words.format(list=_told_list(wish), how=LOOKED_PLAN if wish.plans else LOOKED_WORK)


def at_work_in(runner: "AgentRunner", cid: str) -> Wish | None:
    """The chat's round whose ways are at work, or about to be opened, or which waits for
    the Orchestrator's word (`deciding`) - the newest; None: none is."""
    for one in reversed(_wishes(runner).values()):
        done = one.opened and all(agent in one.done for agent in one.opened)
        if one.cid == cid and one.runs and (one.deciding or not done):
            return one
    return None


async def looks(
    runner: "AgentRunner",
    wish: Wish,
    run_id: str,
    said: object,
    measure: list[tuple[str, str]] | None = None,
) -> str:
    """The Orchestrator's list (`criteria`) and what is measured (None: as it was) put on an open
    round, said in the chat and to its ways at work - not to one that is done. Returns what
    the Orchestrator is told of it; "" where it named nothing, or the same."""
    found = criteria(said) or wish.looks_for
    measure = wish.measure if measure is None else measure
    if (found, measure) == (wish.looks_for, wish.measure):
        return ""
    line = LOOKS_NOW if wish.looks_for else f"The Orchestrator{LOOKS}"
    wish.looks_for, wish.measure = found, measure
    runner._koloni_line(wish.cid, run_id, line.format(list=listed(found)) + _measures(wish))
    words, missed = KoloniWord(_looked(wish, LOOKED_NOW)), []
    working = [one for one in wish.opened if one not in wish.done]
    with runner._factory() as session:
        begun = set(
            session.scalars(
                select(Agent.id).where(Agent.id.in_(working), Agent.started_at.is_not(None))
            )
        )
    for agent in working:
        if (child := runner._ctxs.get(agent)) is None:
            continue  # (it is ending)
        # (as KOLONİ's word, not by message_agent: a CLI at work with tools of its own is out of
        # its reach in an answer after the one that opened it - `_reachable`)
        if agent not in begun:
            runner._nudge(child, words)
        elif await runner.steer(child, words):
            missed.append(_shown(runner, wish, agent))
    return SAID_LOOKS + (NOT_REACHED.format(names=", ".join(missed)) if missed else "")


async def changed(
    runner: "AgentRunner", ctx: "Ctx", said: object, measure: list[tuple[str, str]] | None
) -> str:
    """try_ways with `change`: only the list of the chat's round at work, and what is measured, are
    put anew (`looks`). ToolError where none is, or the list names nothing."""
    wish = at_work_in(runner, ctx.cid)
    if wish is None:
        raise ToolError(NONE_AT_WORK)
    if not criteria(said):
        raise ToolError(NAME_SOME)
    heard = await looks(runner, wish, ctx.run_id, said, measure)
    return (heard + IN_THE_PLAN).strip() if heard else AS_IT_WAS


def beside(runner: "AgentRunner", cid: str) -> str | None:
    """What an answer to another message of the user's is told of the chat's round at work; None:
    none is."""
    wish = at_work_in(runner, cid)
    if wish is None or wish.deciding:
        return None
    names = ", ".join(_shown(runner, wish, one) for one in wish.opened)
    return BESIDE.format(names=names, change=CHANGE.format(list=_told_list(wish)))


def refused(
    session: Session, conversation: Conversation, most: int | None, plans: bool = False
) -> str | None:
    """Why ways cannot start in this chat, in the user's words - by their command or by the
    Orchestrator's try_ways alike: no folder, more than Settings' Ways at most, an
    Orchestrator that opens no agents, ways that could neither write nor run, a folder
    git holds no branch for (`plans`: they write nothing and need none). None: they can."""
    if project_of(session, conversation) is None:
        return NEEDS_A_FOLDER
    allowed = app_settings(session).candidates_most
    if most is not None and most > allowed:
        return ABOVE_SETTINGS.format(n=most, most=allowed)
    lead = session.scalar(select(Role).where(Role.name == LEAD))
    has = lead.tools if lead else ALL_TOOLS
    if "spawn_agent" not in has or "spawn_agent" in tools_off(session):
        return NO_SPAWN
    if not plans and {*WRITE, "run_command"} <= tools_off(session):
        return NO_WORK
    # (Not on a branch, N ways would write in one folder: none is opened that way.)
    try:
        return None if plans or _branches(session, conversation) else NO_GIT
    except git.NotInTime:
        return GIT_LATE


def _branches(session: Session, conversation: Conversation) -> bool:
    """Whether git would hold each way's branch: a folder that is a repository's top with a
    commit, on a branch (as the turn's start reads it: `_git_start`) - a chat set to a part too:
    its ways work on branches of the whole project, their commands in the part (K2).
    `git.NotInTime` where git did not say in time."""
    project = project_of(session, conversation)
    if project is None or not (Path(project.root_path) / ".git").exists():
        return False
    seen = git.looked(Path(project.root_path))
    return bool(seen and seen["branch"] and seen["head"])


def of_run(runner: "AgentRunner", run_id: str) -> Wish | None:
    """The open wish whose turn `run_id` is - before one it only sent a way of on (`Wish.beside`) -;
    None: none."""
    its = [one for one in _wishes(runner).values() if run_id in one.runs]
    return min(its, key=lambda one: run_id in one.beside) if its else None


def of_agent(runner: "AgentRunner", agent_id: str) -> Wish | None:
    """The open wish `agent_id` is a way of; None: none."""
    return next((one for one in _wishes(runner).values() if agent_id in one.opened), None)


def begins(runner: "AgentRunner", session, run) -> bool:
    """A turn starts: whether it is one of an open wish - its message's (its rounds fixed now, from
    Settings), or an answer its ways' reports woke (`chain_of`: its try_ways may stand in a
    woken answer too)."""
    from app.agent.chain import chain_of  # (the chain imports the agent's modules)

    wishes = _wishes(runner)
    wish = wishes.get(run.id)
    if wish is None and run.woken:
        chain = chain_of(session, run.id)
        wish = next((wishes[one] for one in chain if one in wishes), None)
    if wish is None:
        return False
    if not wish.runs:
        wish.plans = run.plan_turn
        wish.head = chain_of(session, run.id)[0]
        wish.rounds = rounds_left(runner, session, run.id)
    wish.runs.add(run.id)
    return True


def rounds_left(runner: "AgentRunner", session: Session, run_id: str) -> int:
    """How many rounds a best way that starts in the turn `run_id` has: Settings' as they stand
    now, less those begun in the same answer, or in one its reports woke (`_begun`): a new one
    there is no way past the limit. The user's next message starts anew."""
    from app.agent.chain import chain_of  # (the chain imports the agent's modules)

    head = chain_of(session, run_id)[0]
    return app_settings(session).evolve_rounds - _begun(runner).get(head, 0)


def _begun(runner: "AgentRunner") -> dict[str, int]:
    """How many rounds were begun (`joins`), by the turn their best way began in (`Wish.head`).
    shortcut: in memory, as the wishes - a restart starts them anew."""
    return runner.__dict__.setdefault("_chat_rounds", {})


def waits(runner: "AgentRunner", cid: str) -> bool:
    """Whether a round of the chat is done and waits for the Orchestrator's word on another."""
    return any(one.over and one.cid == cid for one in _wishes(runner).values())


def reads(runner: "AgentRunner", session: Session, ctx: "Ctx", runs: set[str]) -> None:
    """An answer took over the reports left for the turns `runs`: where one is of a round that is
    done and waits for the Orchestrator's word, this answer reads the round's order and gives it -
    an approved plan's work, or the answer to the user's next message. It is a turn of that wish
    now, and so are those its own agents' reports wake (`begins`)."""
    from app.agent.chain import chain_of  # (the chain imports the agent's modules)

    wishes, has = _wishes(runner), of_run(runner, ctx.run_id)
    ordered = _ordered(runner).get(ctx.cid)  # (the same wish, maybe: `has` is looked up before)
    if ordered is not None and ordered.runs & runs:
        ordered.runs.add(ctx.run_id)
        ordered.heads.add(chain_of(session, ctx.run_id)[0])
    waits = (one for one in wishes.values() if one.over and one.runs & runs)
    wish = next(waits, None)
    if wish is None or has is not None:
        return
    wishes[chain_of(session, ctx.run_id)[0]] = wish
    wish.runs.add(ctx.run_id)
    runner._wish_turns[wish.cid] = ctx.run_id


def told(runner: "AgentRunner", ctx: "Ctx") -> str | None:
    """What spawn_agent says now in a turn of an open wish; None: no such turn."""
    wish = of_run(runner, ctx.run_id)
    if wish is None:
        return None
    if wish.opened and not wish.deciding:
        if wish.over:
            return None  # (one alone, done - `ALONE`: nothing is at work, nothing to say)
        said = PLANS_OPENED if wish.plans else AT_WORK
        its = _told_list(wish)
        names = ", ".join(_shown(runner, wish, one) for one in wish.opened)
        return said.format(names=names, list=its, change=CHANGE.format(list=its))
    if wish.deciding:
        its = CHANGE.format(list=_told_list(wish))
        return DECIDING.format(done=wish.round, rounds=wish.rounds, change=its)
    count = _count(runner, wish)
    first = "" if wish.looks_for else SAY_LOOKS
    if first and _design_first(runner, ctx.run_id):
        first = DESIGN_FIRST + first
    if wish.plans:
        return PLANS_TOLD.format(count=count, first=first)
    return WISH_TOLD.format(count=count, first=first, rounds=_rounds(wish.rounds))


def _design_first(runner: "AgentRunner", run_id: str) -> bool:
    """Whether the design of the work is agreed on before it, in the turn `run_id`: Spec and plan is
    on in its chat, and it is not the work of an approved one."""
    from app.agent.chain import plan_work  # (the chain imports the agent's modules)

    with runner._factory() as session:
        run = session.get_one(Run, run_id)
        spec = session.get_one(Conversation, run.conversation_id).plan_first == "spec"
        return spec and not run.plan_turn and not plan_work(session, run_id)


def _most(runner: "AgentRunner", wish: Wish) -> int:
    """How many ways a round has at most: the user's number, held to Settings as they stand now."""
    with runner._factory() as session:
        most = app_settings(session).candidates_most
    return min(wish.most or most, most)


def _count(runner: "AgentRunner", wish: Wish) -> str:
    """How many to open: the user's number, else a choice."""
    most = _most(runner, wish)
    return COUNT_USERS.format(n=most) if wish.most else COUNT_YOURS.format(most=most)


def held(runner: "AgentRunner", ctx: "Ctx", role: Role, args: dict) -> None:
    """ToolError before an agent is opened: for another round (`round_why`) where no best way is
    open, or as one way more than a round has at most (`_most`), as `joins` counts them. One that
    ended before its work was done frees its place - it may have been the model's account -, but
    not one the user stopped."""
    wish = of_run(runner, ctx.run_id)
    if wish is None and not ctx.depth and _why(args.get("round_why")):
        raise ToolError(NONE_OPEN)
    if wish is None or ctx.depth or wish.deciding or ctx.run_id in wish.beside:
        return
    most = _most(runner, wish)
    if sum(wish.done.get(one, True) or one in wish.halted for one in wish.opened) < most:
        return
    with runner._factory() as session:
        looks = _only_looks(session, role.name)
    if (
        wish.plans
        or not looks
        and can_change_things(effective_tools(role.tools, runner._caps(ctx)))
    ):
        whose = USERS_MOST if wish.most == most else SETTINGS_MOST
        raise ToolError(WAYS_HELD.format(most=most, whose=whose))


def _rounds(n: int) -> str:
    return f"{n} round{'' if n == 1 else 's'}"


def _only_looks(session: Session, name: str) -> bool:
    """Whether a role looks at work and does none: one of the Check category - those whose agents
    report findings (`_tells_findings`) - with no tool that writes a file. (A Tester has commands,
    and so a branch: live, one opened to look at the pick opened the next round.)"""
    role = find_role(session, name)
    return role is not None and role.kind == "check" and not {*WRITE} & {*role.tools}


def joins(runner: "AgentRunner", ctx: "Ctx", child: "Ctx", args: dict | None = None) -> "Ctx":
    """An agent the Orchestrator opens in a turn of an open wish, on a branch of its own: one more
    way of the round. One that gets no branch - it changes nothing, or git holds none for it
    (a CLI that works in the project itself) - is no way: KOLONİ measures none it cannot
    keep apart. Nor is one opened to look at the work (`_only_looks`): it works as any agent,
    beside the round. With Plan first on, every agent it opens is one (they all only read). Where a
    round waits for its word (`deciding`), one opened with `round_why` opens the next round, its
    decision said in the chat (`ROUND_OPENED`), and one without is any agent, to mend what was
    taken in, say (`no_round`): live, a Coder opened for that was a round of its own, which never
    ended. Once a round is open, each joins it as in the first. Returns the agent as it goes on: a
    way without `remember` (`LEARNED`), where the Orchestrator has it."""
    wish = of_run(runner, ctx.run_id)
    if wish is None or ctx.depth or (ctx.run_id in wish.beside and not wish.deciding):
        return child
    if wish.deciding:
        wish.apart.add(child.agent_id)
    if not wish.plans and (
        child.agent_id not in runner._on_branch or not can_change_things(child.tools)
    ):
        return child
    with runner._factory() as session:
        if not wish.plans and _only_looks(session, child.role):
            return child
    if wish.deciding:
        if not (why := _why((args or {}).get("round_why"))):
            return child
        wish.apart.discard(child.agent_id)
        wish.round, wish.opened, wish.done, wish.deciding = wish.round + 1, [], {}, False
        wish.before = {}  # (measured anew: what was taken in may have been mended since, or not in)
        wish.beside.clear()
        runner._koloni_line(
            wish.cid, ctx.run_id, ROUND_OPENED.format(n=wish.round, rounds=wish.rounds, why=why)
        )
    if not wish.opened:
        _begun(runner)[wish.head] = _begun(runner).get(wish.head, 0) + 1
    with runner._factory() as session:
        wish.keeps = "remember" in ctx.tools and "remember" not in tools_off(session)
    wish.opened.append(child.agent_id)
    runner._set_agent(child.cid, child.agent_id, try_round=wish.round)
    wish.role = wish.role or child.role
    if wish.looks_for:
        runner._nudge(child, _looked(wish, LOOKED_FOR))
    if wish.plans or not wish.keeps or "remember" not in child.tools:
        return child
    tools = tuple(tool for tool in child.tools if tool != "remember")
    child = runner._ctxs[child.agent_id] = replace(child, tools=tools)
    runner._nudge(child, LEARNED)
    return child


def no_round(runner: "AgentRunner", child: "Ctx", said: str) -> str:
    """`said` to the Orchestrator of an agent of its as it begins, and - opened while a round
    waited for its word on another - that this one opened none (`Wish.apart`): it may have
    forgotten `round_why`."""
    wish = of_run(runner, child.run_id)
    return f"{said} {NO_ROUND}".strip() if wish and child.agent_id in wish.apart else said


def chosen(runner: "AgentRunner", ctx: "Ctx", merge_id: str, args: dict) -> None:
    """The Orchestrator's own words as it called take_in, kept on the cards (`_on_card`'s "tried"):
    `why` it took this one in - where it did, in this answer -, and what does not hold in each way
    of the round that it `judged`, this one or not. What does not fit is let go."""
    with runner._factory() as session:
        merge = session.get_one(Merge, merge_id)
        its = _judged(runner, ctx, merge, args.get("judged"))
        why = _sentence(args.get("why"))
        if why and merge.status == "applied" and (merge.taken or {}).get("run") == ctx.run_id:
            its.setdefault(merge.agent_id, {})["why"] = why
        cards = select(Merge).where(Merge.agent_id.in_(its)).order_by(Merge.created_at)
        for card in {one.agent_id: one for one in session.scalars(cards)}.values():
            if tried := (card.taken or {}).get("tried"):
                card.taken = {**(card.taken or {}), "tried": {**tried, **its[card.agent_id]}}
                session.commit()
                runner.bus.emit(ctx.cid, card.run_id, "merge.updated", merge_out(card))


def _judged(runner: "AgentRunner", ctx: "Ctx", merge: Merge, said: object) -> dict[str, dict]:
    """take_in's `judged` by the agent of each way of `merge`'s round it names: how many things
    were looked for as it judged, and its misses."""
    wish = of_agent(runner, merge.agent_id) or _ordered(runner).get(ctx.cid)
    if wish is None or merge.agent_id not in wish.opened or not wish.looks_for:
        return {}
    named = {runner._name_of(one).casefold(): one for one in wish.opened}
    named |= {_shown(runner, wish, one).casefold(): one for one in wish.opened}
    found = {}
    for one in said if isinstance(said, list) else ():
        name = one.get("agent") if isinstance(one, dict) else None
        agent = named.get(" ".join(name.split()).casefold()) if isinstance(name, str) else None
        misses = _misses(wish, one.get("misses")) if agent else None
        if agent and misses is not None:
            found[agent] = {"looked_for": len(wish.looks_for), "misses": misses}
    return found


def _misses(wish: Wish, said: object) -> list[dict] | None:
    """What does not hold in a way ([]: all does), by its number in what is looked for. None: not
    said, or with a number that is none of them - without it more would seem to hold than was
    said."""
    if not isinstance(said, list):
        return None
    misses = {}
    for one in said:
        number = one.get("number") if isinstance(one, dict) else None
        if type(number) is not int or not 0 < number <= len(wish.looks_for):
            return None
        what = wish.looks_for[number - 1]
        misses[number] = {"number": number, "what": what, "why": _sentence(one.get("why")) or None}
    return [misses[number] for number in sorted(misses)]


def _why(said: object) -> str:
    """The Orchestrator's why as KOLONİ's line says it: " - " and its words; "" for none."""
    words = _sentence(said)
    return f" - {words}" if words else ""


def _sentence(said: object) -> str:
    """A why of the Orchestrator's on one line, masked (`waiting.cleaned`), a long one cut between
    two words, with no full stop: KOLONİ's own sentence goes on."""
    from app.agent.waiting import cleaned  # (it imports the agent's modules)

    words = cleaned(said, WHY_MOST) if isinstance(said, str) else ""
    at = words.rfind(" ")
    if len(words) == WHY_MOST and words.endswith("…") and at > WHY_MOST // 2:
        words = words[:at].rstrip(" ,;:.") + "…"
    return words.rstrip(" .")


def _again(runner: "AgentRunner") -> dict[str, tuple[dict, Wish | None]]:
    """The ways sent on after their round's order, at work: what their card said ("tried"),
    and their wish (None: let go since, so nothing is measured)."""
    return runner.__dict__.setdefault("_chat_again", {})


def goes_on(runner: "AgentRunner", child: "Ctx", earlier: str) -> None:
    """`child` goes on with the work of the agent `earlier` (itself, in the same answer), once its
    opener wrote to it. What KOLONİ saw of a way is of other work now: it goes from its card
    and from what may be kept of its round, and KOLONİ looks again as it ends (`measures`, `after`).
    Before its round's order it is the round's way in `earlier`'s place, and the order waits
    for it. One taken in stands as it went in: its card does too."""
    wish = of_agent(runner, earlier)
    if wish is not None and wish.plans:
        return
    with runner._factory() as session:
        cards = select(Merge).where(Merge.agent_id == earlier).order_by(Merge.created_at.desc())
        merge = next(
            (one for one in session.scalars(cards) if (one.taken or {}).get("tried")), None
        )
        tried = branch = None
        if merge is not None and merge.status != "applied":
            branch = (merge.branch or {}).get("name")
            was = (merge.taken or {})["tried"]
            tried = {**was, "values": [{**one, "now": None} for one in was.get("values", ())]}
            for judged in ("looked_for", "misses"):
                tried.pop(judged, None)
            merge.taken = {**(merge.taken or {}), "tried": tried}
            session.commit()
            runner.bus.emit(child.cid, merge.run_id, "merge.updated", merge_out(merge))
    if wish is not None and not wish.deciding:
        wish.opened[wish.opened.index(earlier)] = child.agent_id
        wish.done.pop(earlier, None)
        wish.beside |= {child.run_id} - wish.runs
        wish.runs.add(child.run_id)
        runner._scored.pop(earlier, None)
    elif tried is not None:
        ordered = _ordered(runner).get(child.cid)
        _again(runner)[child.agent_id] = tried, wish or ordered
        for way in ordered.ways if ordered is not None else ():
            if (way["round"], way["branch"]) == (tried["round"], branch):
                way.update(values=[], why=WENT_ON, change=None)


async def measures(runner: "AgentRunner", child: "Ctx", ended: str) -> None:
    """An agent's work is over: a way's that finished is looked at, before its copy goes."""
    wish = of_agent(runner, child.agent_id)
    if ended != "completed":
        return
    if wish is not None and child.agent_id not in wish.done:
        runner._scored[child.agent_id] = await measured(runner, child, wish)
    elif child.agent_id in (again := _again(runner)):
        runner._scored[child.agent_id] = await measured(runner, child, again[child.agent_id][1])


async def measured(runner: "AgentRunner", child: "Ctx", wish: Wish | None) -> dict:
    """What KOLONİ sees of a way that finished, on its branch: its evidence (`_evidence`) from
    where its branch began - the worktree's own start (`Copy.base`) -, and the value of each command
    of what is measured, as it is now and - once for them all (`Wish.before`) - as it was before.
    One that changed nothing (or has no copy, having written nothing) is as before. A plan's:
    none. (The start is the round's now at work: not that of a way of an earlier one, sent on.)"""
    if wish is not None and wish.plans:
        return {}
    commands = [command for _what, command in wish.measure] if wish is not None else []
    copy = runner._copies.get(child.agent_id)
    if copy is None:  # (None on record: it wrote in the project itself - not known)
        wrote = child.agent_id in runner._copies
        if wish is not None and wrote:
            wish.values[child.agent_id] = dict.fromkeys(commands, Value(why=way_values.NO_COPY))
        return {"evidence": None if wrote else evidence_of([], nothing=True)}
    start = {copy.names.get(key, key): digest for key, digest in copy.base.items()}
    runner._seeded.setdefault(child.agent_id, start)
    evidence = await runner._evidence(child)
    if wish is not None and not (evidence and evidence["nothing"]):
        async with wish.measuring:
            for one in commands:
                if one not in wish.before and child.agent_id in wish.opened:
                    wish.before[one] = await runner._measure_start(child, copy, one)
            wish.values[child.agent_id] = {
                one: await runner._measure_in(child, copy, one) for one in commands
            }
    return {"evidence": evidence}


def _shown(runner: "AgentRunner", wish: Wish, agent: str) -> str:
    """A way's name as KOLONİ says it (`way_evidence.shown_name`, as its order does): one that
    reads as KOLONİ's words or as orders is said by its place."""
    return way_evidence.shown_name(runner._name_of(agent), wish.opened.index(agent))


def _change(scored: dict) -> str:
    """What a way that finished changed, or that KOLONİ has no evidence of it."""
    found = scored.get("evidence")
    return NO_EVIDENCE if found is None else way_evidence.said(found)


def _value(one: Value | None) -> str:
    """A value as it was printed, quoted - in the chat too: a way's own code printed it, and it
    is no word of KOLONİ's -, or why there is none. None: the way ended before that was to be
    measured."""
    if one is None or one.value is None:
        return NOT_MEASURED.format(why=(one and one.why) or way_values.TOO_LATE)
    return quoted_in_chat(one.value)


def _values(runner: "AgentRunner", wish: Wish) -> str:
    """What was measured, before and of each way that finished and changed a file: facts, side by
    side. Before is known wherever one way is: else it is unknown for the reason they are."""
    cands = _cands(runner, wish)
    ways = [
        (one.name, wish.values.get(agent, {}))
        for agent, one in zip(wish.opened, cands, strict=True)
        if way_evidence.gate(one) is None and not way_evidence.no_file(one)
    ]
    if wish.measure and not ways and any(way_evidence.gate(one) is None for one in cands):
        return NO_VALUES
    return "".join(
        VALUES.format(
            what=quoted_in_chat(what),
            before=_value(wish.before.get(command) or ways[0][1].get(command)),
            ways=", ".join(f"{name} {_value(its.get(command))}" for name, its in ways),
        )
        for what, command in (wish.measure if ways else ())
    )


def _tried(wish: Wish, agent: str) -> dict:
    """A way's card's own part ("tried"): its round, and what was measured, before and now."""
    its = wish.values.get(agent, {})
    values = [
        {
            "what": what,
            "before": wish.before.get(command, Value()).value,
            "now": its.get(command, Value()).value,
        }
        for what, command in wish.measure
    ]
    return {"values": values, "round": wish.round, "rounds": wish.rounds}


def _said(runner: "AgentRunner", wish: Wish | None, agent: str) -> str:
    """KOLONİ's words on a way that finished: each value measured of it, and its evidence."""
    its = wish.values.get(agent, {}) if wish is not None else {}
    values = [
        f"{quoted_in_chat(what)}: {_value(its[by])}"
        for what, by in (wish.measure if wish else ())
        if by in its
    ]
    return "; ".join([*values, _change(runner._scored.get(agent) or {})])


def after(runner: "AgentRunner", child: "Ctx", finished: bool, stopped: bool = False) -> str:
    """What a way's opener is told with its report, as it ended: what KOLONİ saw of it - and,
    the last of its round, of them all (`_order`), or that it is the only one so far (`ALONE`). Said
    in the chat too, but that. `stopped`: cancelled with its turn - the user's Stop, Stop everything
    (no next round opens). "" for an agent that is no way.
    One sent on after the order (`goes_on`): what KOLONİ sees of it now, alone."""
    from app.agent.living_mixin import USERS_STOP  # (it imports the agent's modules)

    agent = child.agent_id
    if (again := _again(runner).pop(agent, None)) is not None:
        tried, wish = again
        name = way_evidence.shown_name(runner._name_of(agent), 0)
        line = _looked_at(runner, wish, agent, name, finished)
        if finished:
            now = {one["what"]: one["now"] for one in _tried(wish, agent)["values"]} if wish else {}
            values = [{**one, "now": now.get(one["what"])} for one in tried["values"]]
            _on_card(runner, child, {**tried, "values": values})
        runner._scored.pop(agent, None)
        runner._koloni_line(child.cid, child.run_id, line)
        return f"\n\n{line}"
    wish = of_agent(runner, agent)
    if wish is None or agent in wish.done:
        return ""
    wish.done[agent] = finished
    wish.stopped = wish.stopped or stopped
    if runner._stopped_one.get(agent) == USERS_STOP:
        wish.halted.add(agent)
    if wish.plans:
        return _reported(runner, wish, child.run_id)
    line = _looked_at(runner, wish, agent, _shown(runner, wish, agent), finished)
    runner._koloni_line(wish.cid, child.run_id, line)
    if finished:
        _on_card(runner, child, _tried(wish, agent))
    told = f"\n\n{line}"
    # (One alone ends the round too, but not while the answer that opened it may open the others:
    # `settles`, if it does not.)
    if not all(one in wish.done for one in wish.opened):
        return told
    if len(wish.opened) >= 2 or child.run_id in runner._answer_over:
        return told + "\n\n" + _order(runner, wish, child.run_id)
    values = _values(runner, wish)
    return f"{told}\n\n{ALONE}{values}" + (f" {_compare(wish)} {_table(wish)}" if finished else "")


def _looked_at(
    runner: "AgentRunner", wish: Wish | None, agent: str, name: str, finished: bool
) -> str:
    """KOLONİ's line on a way that ended, to the chat and to its opener."""
    if not finished:
        return STOPPED.format(name=name)
    return LOOKED_AT.format(name=name, said=_said(runner, wish, agent))


def _compare(wish: Wish) -> str:
    """What the Orchestrator goes through before it judges (`COMPARE`)."""
    return COMPARE.format(list=_told_list(wish) if wish.looks_for else COMPARE_ASKED)


def _table(wish: Wish, start: str = "") -> str:
    """... and what it ends its answer with (`TABLE`), after `start`."""
    said = start + TABLE.format(values=TABLE_VALUES if wish.measure else "")
    return said[0].upper() + said[1:]


def _steps(runner: "AgentRunner", wish: Wish, files: bool, deciding: bool) -> str:
    """What the Orchestrator alone is asked with an order, in its order (`STEPS`): `files`, whether
    there is one to take in; `deciding`, whether it may run another round."""
    steps = [_compare(wish), TAKE_ONE if files else SAY_ONE]
    if deciding:
        left = _rounds(wish.rounds - wish.round)
        count = _count(runner, wish)
        steps.append(NEXT_ROUND.format(left=left, count=count, role=wish.role))
    steps.append(_table(wish, IF_OVER if deciding else ""))
    # (Letters: what is looked for has the numbers.)
    return STEPS.format(steps=" ".join(map("({}) {}".format, "abcd", steps)))


def _reported(runner: "AgentRunner", wish: Wish, run_id: str) -> str:
    """With Plan first on, each time every one opened so far is back: KOLONİ's fact of who
    reported - said in the chat and returned; no rank, no pick. "" before. (The wish is let go at
    its turn's end, `ends`: one opened in a later reply of the answer is one of them too.)"""
    if not all(one in wish.done for one in wish.opened):
        return ""
    names = [_shown(runner, wish, one) for one in wish.opened]
    done = [name for one, name in zip(wish.opened, names, strict=True) if wish.done[one]]
    lost = [name for name in names if name not in done]
    said = (
        PLANS_REPORTED.format(n=len(done), m=len(names), names=", ".join(done))
        if done
        else PLANS_NONE.format(m=len(names))
    ) + (PLANS_STOPPED.format(names=", ".join(lost)) if lost else "")
    runner._koloni_line(wish.cid, run_id, said)
    return f"\n\n{said}"


def _on_card(runner: "AgentRunner", child: "Ctx", tried: dict) -> None:
    """A way's values and round (`_tried`) kept on its card, beside its take_in's record: the canvas
    shows them."""
    with runner._factory() as session:
        merge = session.scalar(
            select(Merge)
            .where(Merge.agent_id == child.agent_id)
            .order_by(Merge.created_at.desc())
            .limit(1)
        )
        if merge is not None:
            merge.taken = {**(merge.taken or {}), "tried": tried}
            session.commit()
            runner.bus.emit(child.cid, merge.run_id, "merge.updated", merge_out(merge))


def _cands(runner: "AgentRunner", wish: Wish) -> list[Way]:
    """The round's ways as the gate sees them, in the order opened."""
    return way_evidence.shown(
        [
            Way(
                runner._name_of(agent),
                wish.done[agent],
                (runner._scored.get(agent) or {}).get("evidence"),
            )
            for agent in wish.opened
        ]
    )


def _order(runner: "AgentRunner", wish: Wish, run_id: str) -> str:
    """KOLONİ's facts on the round's ways, as they were opened, said in the chat, put on the
    turn's notebook and returned, with what the Orchestrator alone is asked. The round is over: it
    waits for its word on another (`deciding`) - rounds left, a way that finished, no Stop of its
    turn -, or the wish is let go."""
    cands = _cands(runner, wish)
    passed = [at for at, one in enumerate(cands) if way_evidence.gate(one) is None]
    files = any(not way_evidence.no_file(cands[at]) for at in passed)
    left = wish.rounds - wish.round
    deciding = not wish.stopped and bool(passed) and left > 0

    def facts(note: str) -> str:
        ways = WAYS.get(len(cands), f"{len(cands)} ways")
        said = ROUND.format(n=wish.round, ways=ways, note=note) + _values(runner, wish)
        changes = [
            f"{cands[at].name} ({_change(runner._scored.get(wish.opened[at]) or {})})"
            for at in passed
        ]
        said += LISTED.format(listed="; ".join(changes)) if passed else ""
        outs = way_evidence.outs(cands)
        return said + (f" {'; '.join(outs)}." if outs else "")

    def ends(tell: str = "") -> str:
        if wish.stopped:
            return CUT_SHORT
        return LAST if passed else NONE_PASSED.format(tell=tell)

    told = facts(FACTS)
    with contextlib.suppress(ToolError):  # (a full notebook: the wish goes on)
        runner._write_note(run_id, wish.cid, None, told, koloni=True)
    ran = NO_TESTS_RUN if files else ""
    takes = (ORCHESTRATOR_TAKES if files else ORCHESTRATOR_SAYS) if passed else ""
    over = DECIDE.format(left=_rounds(left)) if deciding else ends()
    runner._koloni_line(wish.cid, run_id, facts("") + ran + takes + over)
    told += (VALUE_IS if wish.measure and files else "") + ran + ("" if deciding else ends(SAY_SO))
    if passed:
        told += f" {TAKE_ONE}" if wish.stopped else _steps(runner, wish, files, deciding)
    wish.ways, wish.about = wish.ways + _ways(runner, wish, cands), None
    wish.heads |= {key for key, one in _wishes(runner).items() if one is wish}
    _ordered(runner)[wish.cid] = wish
    if wish.keeps and not wish.stopped:
        told += " " + KEEP.format(when=KEEP_IF_OVER if deciding else KEEP_NOW)
    for agent in wish.opened:
        runner._scored.pop(agent, None)
    wish.deciding = deciding
    if not deciding:
        _close(runner, wish)
    return told


def _ordered(runner: "AgentRunner") -> dict[str, Wish]:
    """Each chat's last wish that has an order, by the chat, after it is let go too, till the answer
    that reads its order is over (`read`): it may keep a sentence of it (`tried`). shortcut: in
    memory - after a restart in between, the sentence stands without KOLONİ's facts; keep them on
    record if that is missed."""
    return runner.__dict__.setdefault("_chat_ordered", {})


def read(runner: "AgentRunner", cid: str, run_id: str) -> None:
    """A turn of the chat ended: its last wish with an order is let go where the order was read -
    no report of it waits, and no other answer is at work, which may have it still."""
    wish = _ordered(runner).get(cid)
    if wish is None or any(one is wish for one in _wishes(runner).values()):
        return
    others = select(Run.id).where(Run.conversation_id == cid, Run.id != run_id)
    with runner._factory() as session:
        if session.scalar(others.where(Run.status.not_in(TERMINAL)).limit(1)):
            return
    if not _unread(runner, wish):
        del _ordered(runner)[cid]


def _ways(runner: "AgentRunner", wish: Wish, cands: list[Way]) -> list[dict]:
    """The round's ways as KOLONİ's record has them, as they were opened: what was measured of each
    and what it changed, or why nothing is known of it; its branch."""
    with runner._factory() as session:
        cards = session.scalars(select(Merge).where(Merge.agent_id.in_(wish.opened)))
        branches = {one.agent_id: (one.branch or {}).get("name") for one in cards}
        agents = session.scalars(select(Agent).where(Agent.id.in_(wish.opened)))
        failed = {one.id for one in agents if one.status == "failed"}
    ways = []
    for agent, one in zip(wish.opened, cands, strict=True):
        its = wish.values.get(agent, {})
        why = way_evidence.CHANGED_NOTHING if way_evidence.no_file(one) else None
        if not one.finished:
            why = FAILED if agent in failed else STOPPED_WAY
        values = [
            f"{what} {_value(its.get(by))}, {_value(wish.before.get(by) or its.get(by))} before"
            for what, by in (() if why else wish.measure)
        ]
        ways.append(
            {
                "round": wish.round,
                "name": one.name,
                "values": values,
                "why": why,
                "change": None if why else _change(runner._scored.get(agent) or {}),
                "branch": branches.get(agent),
            }
        )
    return ways


def tried(
    runner: "AgentRunner", session: Session, ctx: "Ctx", kind: str | None, about: str | None
) -> list[dict]:
    """The ways that go under a sentence the Orchestrator keeps now - what was tried (`kind`), in an
    answer of the chat's last wish with an order -; [] for any other. The first such sentence after
    an order is the wish's; then only one on the same subject, which takes its place.
    shortcut: an unrelated one kept first has the facts in its place; the model would have to name
    the one it means - let it, if that is seen."""
    from app.agent.chain import chain_of  # (the chain imports the agent's modules)

    wish = _ordered(runner).get(ctx.cid)
    if wish is None or ctx.depth or kind != "tried" or wish.about not in (None, about):
        return []
    if ctx.run_id not in wish.runs and wish.heads.isdisjoint(chain_of(session, ctx.run_id)):
        return []
    wish.about = about
    return list(wish.ways)


def _close(runner: "AgentRunner", wish: Wish) -> None:
    """The wish let go: its turns are any chat's again (`_wish_turns`: the chat's rows back)."""
    if runner._wish_turns.get(wish.cid) in wish.runs:
        del runner._wish_turns[wish.cid]
    wishes = _wishes(runner)
    for key in [key for key, one in wishes.items() if one is wish]:
        del wishes[key]
    for agent in wish.opened:  # (kept past its agents' end: `_forget_agent`)
        runner._scored.pop(agent, None)


def ends(runner: "AgentRunner", run_id: str) -> None:
    """A turn ended: where it was a wish's message's and opened none of them, the chat says so and
    the wish is let go - as it is with Plan first on whatever it opened: its ways were waited
    for in that answer. One whose round is done: `settles`."""
    settles(runner, run_id)
    wish = _wishes(runner).get(run_id)
    if wish is not None and wish.round == 1 and not wish.opened:
        with runner._factory() as session:
            others = session.scalar(
                select(Agent.id).where(Agent.run_id == run_id, Agent.depth == 1).limit(1)
            )
        none = DESIGN_IS_FIRST if _design_first(runner, run_id) else NOT_OPENED
        runner._koloni_line(wish.cid, run_id, OTHERS_OPENED if others else none)
        _close(runner, wish)
    elif wish is not None and wish.plans:
        _close(runner, wish)


def settles(runner: "AgentRunner", run_id: str) -> None:
    """Something of the turn `run_id` ended - its answer, the last of its agents, a long command of
    its -: a wish of its whose round is done (`Wish.over`) is let go once nothing of it goes on
    (`_goes_on`), by how its last answer ended."""
    wish = of_run(runner, run_id)
    if wish is not None and wish.over and not _goes_on(runner, wish):
        lets_go(runner, wish, run_id, _last_ended(runner, wish))


def lets_go(runner: "AgentRunner", wish: Wish, run_id: str, status: str = "completed") -> None:
    """A wish whose round is done (`Wish.over`) ends, by the Orchestrator's word: its last answer
    (`status`: one stopped or failed decided nothing, `ENDED_CUT`), or its try_ways for another
    job. A way alone that none joined has its round's order first."""
    if not wish.deciding:
        _order(runner, wish, run_id)
        if not wish.deciding:  # (over with it: nothing changed, no round left)
            return
    at = {"n": wish.round, "rounds": wish.rounds}
    line = ENDED if status == "completed" else ENDED_CUT
    runner._koloni_line(wish.cid, run_id, line.format(**at, how=status))
    _close(runner, wish)


def _goes_on(runner: "AgentRunner", wish: Wish) -> bool:
    """Whether another answer may still give the Orchestrator's word: one is at work, an agent of
    the wish's turns is (live, "I wait for the Tester" ended it), a long command of theirs
    (its tests), or a report of one waits. Stopped, with no report to wake an answer, each is
    looked at as it ends (`settles`). In an answer that only sent a way on, what else it opened
    before the order is no part of it."""
    at_work = {one for one, _task in runner._long_commands.values()}
    its = {*wish.opened, *wish.apart}
    for run in wish.runs:
        living = runner._living.get(run, set())
        if run in at_work or (living & its if run in wish.beside else living):
            return True
    if _unread(runner, wish):
        return True
    with runner._factory() as session:
        return (
            session.scalar(
                select(Run.id)
                .where(
                    Run.id.in_(wish.runs) | Run.woken_by.in_(wish.runs),
                    Run.status.not_in(TERMINAL),
                )
                .limit(1)
            )
            is not None
        )


def _unread(runner: "AgentRunner", wish: Wish) -> bool:
    """Whether a report of the wish's turns waits to be read - left for one that ended, or held
    for an answer at work (`_wake_due`): the answer it wakes reads the round's order and decides,
    not the one that ends now. Not of an agent the user stopped: it wakes none."""
    if any(cid == wish.cid and run in wish.runs for cid, run in runner._wake_due):
        return True
    with runner._factory() as session:
        return not wish.runs.isdisjoint(session.scalars(runner._to_wake(wish.cid)))


def _last_ended(runner: "AgentRunner", wish: Wish) -> str:
    """How the wish's last turn ended: its status."""
    last = select(Run.status).where(Run.id.in_(wish.runs))
    with runner._factory() as session:
        return session.scalars(last.order_by(literal_column("runs.rowid").desc()).limit(1)).one()
