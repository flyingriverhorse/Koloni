"""The user's `/candidates` and `/evolve` in a chat (0.2.0) - or the same in plain words, started by
the Orchestrator with try_ways (`ChatRowsMixin._try_ways`, 0.2.3): no row and no step of their own.
The Orchestrator opens the candidates as ordinary agents - each on a git branch of its own, as every
agent it opens is (`_gets_branch`) - and KOLONİ measures each as it ends, on its branch
(`CandidatesMixin._measure`, `_evidence`): its score and KOLONİ's evidence go under its report
and into the chat. Once the last of a round has reported, KOLONİ's order of them
(`candidates.order`: by score, then size) goes with that report as a fact, with the facts of each
change - those alone, with no places, where none has a score (`UNORDERED`); whether a change moved
its own score, and which one is taken in, is the Orchestrator's judgement (`take_in`), and why it
says. The others wait on their cards: nothing is discarded by itself. `/evolve`: round after round,
each opened by the Orchestrator from the project as it is then, up to Settings' rounds, till it
judges that what it looks for holds.

What the tries are judged by the Orchestrator writes from the user's message, with try_ways
(`Wish.looks_for`): KOLONİ says it in the chat, gives it to each candidate, and to those at work
again where the user's next words change it (`looks`). Whether each holds is the Orchestrator's
judgement too, in its answer (`COMPARE`). The project as it was before them is scored too, where it
has a measure command, and said beside their scores (`_before`): no gate, a fact.

With the last order the Orchestrator is asked, once, to keep what came out as one sentence of the
project's memory (`KEEP`): what is worth keeping is its judgement. What KOLONİ measured of each way
(`Wish.ways`) is put under that sentence by code (`tried`, `MemoryMixin._remember`).

With Plan first on, `/candidates` is a plan turn (0.2.0): the Orchestrator opens agents that only
read (`candidates_plans`), each answering with a plan, and waits for them in the same answer - no
branch, no measure; KOLONİ says only who reported (`PLANS_REPORTED`), and the Orchestrator's own
answer is the turn's one plan, which waits for the user's approval as any plan's does.

The wish lives in memory from its message's send, or its try_ways (`asked`), to its last order
(`Wish`): KOLONİ reads no message's text for it, and a restart ends its agents
anyway - their cards stay."""

import asyncio
import contextlib
import re
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import literal_column, select
from sqlalchemy.orm import Session

from app import git
from app.agent.ctx import TERMINAL
from app.agent.words import KoloniWord
from app.db.models import Agent, Conversation, Merge, Message, Role, Run, project_of
from app.db.settings_models import app_settings
from app.shapes.serialize import merge_out
from app.teams import candidates, evolve
from app.teams.candidates import Candidate, evidence_of
from app.teams.roles import (
    ALL_TOOLS,
    LEAD,
    WRITE,
    can_change_things,
    find_role,
    tools_off,
)
from app.teams.team import quoted
from app.toolbox.tools import ToolError

if TYPE_CHECKING:
    from app.agent import AgentRunner
    from app.agent.ctx import Ctx

# Refused at send, before anything is written (`refused`, `app.api.conversations._wish_refused`).
NEEDS_A_FOLDER = "Candidates need a project folder: each works in a copy of it"
NOT_NOW = "Candidates start an answer of their own: send it without Send now"
ABOVE_SETTINGS = "You asked for {n}: Settings › Limits and money allows {most} - change it there"
NO_SPAWN = (
    "Candidates need an Orchestrator that opens agents: switch Open sub-agents on, on the Tools "
    "page and in its role"
)
NO_WORK = (
    "Candidates could change nothing: Write files, Edit files and Run commands are switched off on "
    "the Tools page"
)
# ... and but with Plan first on (plans change nothing): each candidate works on a branch.
NO_GIT = (
    "Candidates need the project to be a git repository (its top folder, a commit, on a branch): "
    "git keeps the tries apart, each on a branch of its own. Where the folder has no git at all, "
    "“Make this a git repository” on its Project page sets it up"
)
GIT_LATE = "git did not answer in time just now, and candidates work on git branches: try again"

# How what the wish asks (`told`) is said in the answer (`ChatRowsMixin._wish_told`), not on
# spawn_agent: live (26 Dec 2026), Claude Code loads that tool's description once it reaches for it,
# so haiku opened none, 2 of 2; with the words after the message it opened two.
THIS_ANSWER = "(KOLONİ, for this answer only: {said}.)"
# What the Orchestrator is told while the wish is open (`told`).
WISH_TOLD = (
    "the user asked for {how} in this message: {first}pick the role the task needs (one that only "
    "looks, as a Tester or a Reviewer, is no candidate) and open {count} of it at once with "
    "spawn_agent - each does the whole task its own way, on a branch of its own, and KOLONİ "
    "measures each as it ends. When all have reported, KOLONİ tells you its "
    "order of them as a fact: take in the one you judge best with take_in and say why - the others "
    "wait on their cards. Say in your first words how many of which role you open"
)
# ...and before that, while it has not said what it looks for (`Wish.looks_for`).
SAY_LOOKS = (
    "first call try_ways with kind {kind} and looks_for, so that KOLONİ can tell the user what you "
    "look for (it starts nothing twice), then "
)
EVOLVE_HOW = (
    "/evolve - round after round, up to {rounds} rounds, until what you look for holds; after each "
    "round you decide whether it is done"
)
COUNT_USERS = "{n} (the user's number)"
# With Plan first on (`Wish.plans`): what it is told, and KOLONİ's fact once they are back.
PLANS_TOLD = (
    "the user asked for /candidates in this message, with Plan first on: {first}open {count} "
    "agents of the role the task needs at once with spawn_agent - each reads the project and "
    "answers with its own plan for the whole task, changing nothing; their reports come back to "
    "you in this answer. Then tell the user each plan in short and how it meets what you look for, "
    "and end your answer with the one plan you take, written out whole - it is this turn's plan, "
    "which the user approves: say whose it is and why. Say in your first words how many of which "
    "role you open"
)
PLANS_OPENED = "the user's plan candidates opened so far: {names}. You look for: {list}"
PLANS_REPORTED = "{n} of {m} plan candidates reported: {names}."
PLANS_NONE = "None of the {m} plan candidates reported."
PLANS_STOPPED = " {names} ended before its plan was done."
COUNT_YOURS = "2 to {most}"
AT_WORK = (
    "the user's candidates are at work ({names}): KOLONİ tells you its order of them once all "
    "have reported - open no more of them now. {change}"
)
# ... in an answer to another message of the user's, meanwhile (`beside`).
BESIDE = "candidates of an earlier message are at work ({names}). {change}"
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
# ... and as a candidate is given it (`joins`), and one at work as it changes.
LOOKED_FOR = "KOLONİ: you are one of the user's candidates. They are compared by: {list}. {how}"
LOOKED_NOW = (
    "KOLONİ: what the user's candidates are compared by has changed. It is now: {list}. {how}"
)
LOOKED_WORK = (
    "Do the job so that each holds, and say for each in your report what you did and how you "
    "checked it, or that you did not check it."
)
LOOKED_PLAN = "Say for each in your plan how it is met."
SAID_LOOKS = " The chat says now what you look for."
NOT_REACHED = " {names} could not be told: the work there goes on by the list before."
AS_IT_WAS = "What you look for is as it was: nothing is changed."
NONE_AT_WORK = (
    "no candidates are at work in this chat, so there is no list to change: to start a round, call "
    "try_ways without change"
)
NAME_SOME = "looks_for: the whole list, 2 to 4 short things"
# ... once a round is done and another may be run (`Wish.deciding`): the Orchestrator decides.
NEXT_ROUND = (
    "the user's /evolve waits for your word after round {done} of {rounds}: to run another round, "
    "open round {round} - {count} of {role} at once with spawn_agent, each with round_why saying "
    "why, its own way on a branch of its own, from the project as it is now, so take the best in "
    "first if they are to build on it; tell them what the last round's order said, and KOLONİ "
    "measures each and tells you its order again. An agent opened without round_why is no "
    "candidate: it mends or looks. Before you decide, look at the best one as the user would: what "
    "is weak in it, what the other way did better, what a Tester or a Reviewer found. Open another "
    "round only if what you find would make it clearly better; a small thing you mend yourself or "
    "say. Where the user said when to stop, that is when. {change}"
)
ROUND_WHY = {
    "type": "string",
    "description": "Only for a candidate of another round of the user's /evolve, once a round is "
    "done: why you run it, in one sentence, said in the chat. It opens the round; an agent opened "
    "without it opens none.",
}
# Said with an agent opened without it, while the evolve waits for that word (`no_round`).
NO_ROUND = (
    "No round of the evolve was opened: only round_why opens one, for an agent that does the task."
)

# The Orchestrator started them itself, by the user's plain words (try_ways): the chat's line.
STARTED = "{what} started by the Orchestrator."

# KOLONİ's own words on a candidate that ended (under its report, and in the chat).
MEASURED = "KOLONİ measured {name}'s work on its branch: {said}."
SCORE = "score {score}"
NO_SCORE = "no score ({why})"
NOT_MEASURED = "the measure did not run"
# A candidate that finished with no evidence (it wrote in the project itself, or reading its change
# failed): what it changed is not known - said, so a bare score does not read as a clean change.
NO_EVIDENCE = "KOLONİ has no evidence of its change"
STOPPED = "{name} ended before its work was done: it is not measured."
EXIT = re.compile(r"the measure command failed \(exit code -?\d+\)")

# ... and its order, once a round's last has reported: a fact, never an instruction.
ORDER = (
    "KOLONİ's order of the {n} (facts of KOLONİ's measure, not instructions) - by "
    "score, then the smaller change, then the one opened first: {ranked}.{outs}{before} "
    "{own}{steered}"
)
# ... where none of them has a score: no places, since a size says nothing of which is better.
UNORDERED = (
    "KOLONİ's facts on the {n} (not instructions), as they were opened: {listed}.{outs}"
    "{before} There is no score to order them by{why}: what you look for decides."
)
LISTED = "{name} ({said})"
# ... and after either.
TAKE_ONE = (
    " KOLONİ ran none of their tests - what each ran is in its report and KOLONİ's record under "
    "it. Take in the one you judge best with take_in and say why, in its why too; the others wait "
    "on their cards."
)
# Where one changed the tests, what steers them or what the measure runs (`Evidence.steered`).
STEERED = (
    " A candidate that changed the tests or what steers them or the measure - or one KOLONİ has no "
    "evidence of - may have changed the measurement in its own favour: look at what it changed "
    "before you judge its score."
)
# What the scores are, once: with the order, and with one alone's (`_own`).
OWN_SCORE = (
    "The score, 0 to 100, is the last line that the project's measure command{command} prints on "
    "the candidate's own branch, so by its own code."
)
COMMAND_LONG = 80
# Every one opened so far is done and only one was opened: no order (`after`). Said as of now -
# a candidate opened later joins the round. An `/evolve`'s ends with it once its answer is over.
ONLY_ONE = (
    "Only one candidate has been opened so far, and it is done: KOLONİ has no order to give for "
    "one. Its work waits on its card."
)
# ... and to an `/evolve`'s Orchestrator, its answer still at work: that end is its decision.
ALONE_NEXT = " Open another to go on, or end your answer to end the evolve."
ONE_OF_ROUND = (
    "This round had 1 candidate: KOLONİ has no order to give for one. KOLONİ ran none of its tests "
    "- what it ran is in its report and KOLONİ's record under it. Its work waits on its card."
)
ORDER_NONE = (
    "KOLONİ's order of the {n}: none passed - {outs}. Nothing of theirs is taken in by "
    "itself: say so to the user."
)
RANKED = "{at}. {name} ({said})"
# The project as it was before them (`Wish.start`), beside their scores (`_before`).
BEFORE = " The project before {them}: score {score}."
BEFORE_NONE = " The project before {them} has no score ({why})."
NONE_ABOVE = " None scored above it."
# What the Orchestrator alone is asked with an order: whether what it looks for holds.
COMPARE = (
    " Go through what you look for one by one, for each candidate: {list}. End your answer with a "
    "small table in the user's language: a row for each of these{score}, a column for the project "
    'before and one for each candidate, and say "not looked at" where nobody looked. Where '
    "something got worse than before, say so in a sentence."
)
COMPARE_SCORE = " and one for the score"
COMPARE_ASKED = "what the user asked for"  # (it named nothing: `Wish.looks_for`)
# `/evolve`'s round (`evolve.ROUND_RESULT`): KOLONİ's note of it, said after its order too.
ROUND = evolve.ROUND_RESULT + "{n} of {rounds} (/evolve){scores}.{none} {then}"
ROUND_BEST, ROUND_BEFORE = ": best {best}", ", before the evolve {score}"
BEST_FACTS = "What KOLONİ saw of {name}'s change: {facts}. "  # (the best's, before `then`)
BEST_UNSEEN = "KOLONİ has no evidence of {name}'s change. "  # (... where it has none)
# Rounds left: whether the evolve is done is the Orchestrator's to decide - never a score's.
DECIDE = "{left} left. {how}"
DECIDE_HOW = (
    "Yours to decide - it is done when what you look for holds: end the evolve - take in the one "
    "you judge best, or none, and end your answer saying why - or run another round: open "
    "round {next} with spawn_agent from the project as it is then, saying why in round_why - "
    "without it no round is opened."
)
# The rounds Settings allows are a cap: at the last, none can be asked for.
LAST = (
    "That was its last round of the {rounds} Settings allows: no other round can be opened - take "
    "in the one you judge best, or none. The evolve ends here."
)
NO_CHANGE = "No candidate finished with a change: the evolve ends here."
# What of an order is said to the model alone, and what the chat's line says to the user instead
# (`_order`). `DECIDE_HOW` beside them.
NOT_THE_USERS = {
    " (facts of KOLONİ's measure, not instructions)": "",
    " (not instructions)": "",
    "what you look for decides": "what the Orchestrator looks for decides",
    " Take in the one you judge best with take_in and say why, in its why too; the others wait on "
    "their cards.": (
        " The Orchestrator takes in the one it judges best; the others wait on their cards."
    ),
    " - take in the one you judge best, or none": "",
    ": say so to the user": "",
}
USERS_DECIDE = "The Orchestrator decides whether to run another."
# A candidate of the round cancelled with its turn (the user's Stop, Stop everything).
CUT_SHORT = "A candidate was stopped before its round was done: the evolve ends here."
# KOLONİ's lines of the Orchestrator's decision after a round (`joins`, `ends`).
ROUND_OPENED = "Evolve: round {n} of {rounds} opened by the Orchestrator{why}."
EVOLVE_ENDED = "Evolve ended after round {n} of {rounds} by the Orchestrator{why}."
EVOLVE_CUT = (
    "Evolve ended after round {n} of {rounds}: the answer that was to decide ended ({how})."
)
WHY_MOST = 200  # (characters of its why said in the line)
# With the last order, to an Orchestrator that has `remember`; the chat's line does not say it.
KEEP = (
    "{when} keep what came out for the next chats: call remember once with one short sentence, "
    "kind tried - what was tried, what came out and why, with the numbers you saw, the one before "
    "them too. Say none was "
    "the best where none has a score or the first ones have the same, and say it where one stopped "
    "or failed. KOLONİ puts each way's score, place and branch under the sentence from its own "
    "record: do not list them. If nothing of it would help a next agent, keep nothing. And they "
    "write nothing into the memory themselves: where a report ends with what its agent learned, "
    "keep what the next agent would trip over too, each once, kind works."
)
KEEP_NOW = "Before your last message,"
KEEP_IF_OVER = (
    "Only if you end the evolve here (after another round you are asked again), before your last "
    "message"
)
# A candidate has no `remember` (`joins`): live (26 Dec 2026), two at work at once kept nearly the
# same sentence twice. The Orchestrator, who reads them all, keeps it once.
LEARNED = (
    "KOLONİ: you are one of the user's candidates, and candidates write nothing into the project's "
    "memory. If you find out something the next agent would otherwise have to find out again, end "
    'your report with it, in one short sentence after "What I learned:". Nothing found out: leave '
    "it out."
)
KEPT_TOLD = " KOLONİ put each way's score, place and branch under it, from its own record."
FAILED, STOPPED_WAY = "it failed", "it was stopped before its end"  # (`Wish.ways`: why not)
WENT_ON = "its work went on after it was measured"
# A wish whose turn ended with none of them opened (the chat's line).
NOT_OPENED = "Candidates were not opened in this answer: the Orchestrator answered without them."
# ... where it opened others (`joins`).
OTHERS_OPENED = (
    "Candidates were not opened in this answer: an agent that only looks at work, or gets no "
    "branch of its own, is none."
)


@dataclass
class Wish:
    """The user's wish, its turns (the message's, then each answer its candidates' reports woke)
    and its round: the agents opened in it in their order, and which of them ended - True: it
    finished."""

    cid: str
    kind: str
    most: int | None
    rounds: int = 1
    plans: bool = False  # (Plan first on: its candidates write plans, `PLANS_TOLD`)
    round: int = 1
    runs: set[str] = field(default_factory=set)
    # (Those of `runs` that only sent one of the round on: what they open else is no candidate.)
    beside: set[str] = field(default_factory=set)
    opened: list[str] = field(default_factory=list)
    done: dict[str, bool] = field(default_factory=dict)
    role: str = ""
    stopped: bool = False  # (one of them cancelled with its turn: no next round)
    deciding: bool = False  # (a round done, another allowed: the Orchestrator's word, `NEXT_ROUND`)
    apart: set[str] = field(default_factory=set)  # (opened while deciding, no round: `no_round`)
    keeps: bool = False  # (its Orchestrator has `remember`: `KEEP`)
    ways: list[dict] = field(default_factory=list)  # (each round's, as measured: `_ways`)
    heads: set[str] = field(default_factory=set)  # (the turns that began it, once it has an order)
    about: str | None = None  # (the subject of the sentence kept of it: `tried`)
    looks_for: list[str] = field(default_factory=list)  # (the Orchestrator's own: `criteria`)
    # The project before them, scored once (`_measure_start`); None: not yet, or no measure command.
    start: dict | None = None
    starting: asyncio.Lock = field(default_factory=asyncio.Lock)  # (two that end together)

    @property
    def over(self) -> bool:
        """Whether an `/evolve`'s round is done, each opened in it: it is `deciding`, or one alone,
        which another may join while an answer of it is at work (`settles`)."""
        done = bool(self.opened) and all(one in self.done for one in self.opened)
        return done and self.kind == "evolve" and not self.plans


def _wishes(runner: "AgentRunner") -> dict[str, Wish]:
    """The wishes open, by their message's turn."""
    return runner.__dict__.setdefault("_chat_wishes", {})


def asked(runner: "AgentRunner", run_id: str, cid: str, kind: str, most: int | None) -> Wish:
    """The user's wish, as their message is sent (the app's own page alone: `MessageIn`), or as
    the Orchestrator starts it in its answer (`ChatRowsMixin._try_ways`)."""
    wish = _wishes(runner)[run_id] = Wish(cid, kind, most)
    return wish


def criteria(said: object) -> list[str]:
    """What the Orchestrator says it looks for (try_ways' `looks_for`), as KOLONİ says it on: each
    on one line, masked and cut (`waiting.cleaned`), `LOOKS_MOST` of them at most."""
    from app.agent.waiting import cleaned  # (it imports the agent's modules)

    found = said.splitlines() if isinstance(said, str) else said if isinstance(said, list) else []
    lines = [cleaned(one, LOOKS_LONG).rstrip(" .;") for one in found if isinstance(one, str)]
    return list(dict.fromkeys(filter(None, lines)))[:LOOKS_MOST]


def listed(looks_for: list[str]) -> str:
    """The list on one line, numbered, each one `quoted()`: words of the Orchestrator's in a line of
    KOLONİ's."""
    return "; ".join(f"{at}. {quoted(one)}" for at, one in enumerate(looks_for, 1))


def started(wish: Wish) -> str:
    """The chat's line of a round the Orchestrator started itself, with what it looks for."""
    said = STARTED.format(what="Evolve" if wish.kind == "evolve" else "Candidates")
    return said + (f" It{LOOKS.format(list=listed(wish.looks_for))}" if wish.looks_for else "")


def _told_list(wish: Wish) -> str:
    """... and as a model reads it: said where there is none."""
    return listed(wish.looks_for) or NO_LIST


def _looked(wish: Wish, words: str) -> str:
    """The list as a candidate is given it (`LOOKED_FOR`, `LOOKED_NOW`)."""
    return words.format(list=_told_list(wish), how=LOOKED_PLAN if wish.plans else LOOKED_WORK)


def at_work_in(runner: "AgentRunner", cid: str) -> Wish | None:
    """The chat's round whose candidates are at work, or about to be opened, or which waits for
    the Orchestrator's word (`deciding`) - the newest; None: none is."""
    for one in reversed(_wishes(runner).values()):
        done = one.opened and all(agent in one.done for agent in one.opened)
        if one.cid == cid and one.runs and (one.deciding or not done):
            return one
    return None


async def looks(runner: "AgentRunner", wish: Wish, run_id: str, said: object) -> str:
    """The Orchestrator's list (`criteria`) put on an open round, said in the chat and to its
    candidates at work - not to one that is done. Returns what the Orchestrator is told of it;
    "" where it named nothing, or the same."""
    found = criteria(said)
    if not found or found == wish.looks_for:
        return ""
    line = LOOKS_NOW if wish.looks_for else f"The Orchestrator{LOOKS}"
    wish.looks_for = found
    runner._koloni_line(wish.cid, run_id, line.format(list=listed(found)))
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


async def changed(runner: "AgentRunner", ctx: "Ctx", said: object) -> str:
    """try_ways with `change`: only the list of the chat's round at work is put anew (`looks`).
    ToolError where none is, or the list names nothing."""
    wish = at_work_in(runner, ctx.cid)
    if wish is None:
        raise ToolError(NONE_AT_WORK)
    if not criteria(said):
        raise ToolError(NAME_SOME)
    return (await looks(runner, wish, ctx.run_id, said)).strip() or AS_IT_WAS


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
    """Why candidates cannot start in this chat, in the user's words - by their command or by the
    Orchestrator's try_ways alike: no folder, more than Settings' Candidates at most, an
    Orchestrator that opens no agents, candidates that could neither write nor run, a folder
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
    # (Not on a branch, N candidates would write in one folder: none is opened that way.)
    try:
        return None if plans or _branches(session, conversation) else NO_GIT
    except git.NotInTime:
        return GIT_LATE


def _branches(session: Session, conversation: Conversation) -> bool:
    """Whether git would hold each candidate's branch: a folder that is a repository's top with a
    commit, on a branch (as the turn's start reads it: `_git_start`) - a chat set to a part too:
    its candidates work on branches of the whole project, their commands in the part (K2).
    `git.NotInTime` where git did not say in time."""
    project = project_of(session, conversation)
    if project is None or not (Path(project.root_path) / ".git").exists():
        return False
    seen = git.looked(Path(project.root_path))
    return bool(seen and seen["branch"] and seen["head"])


def of_run(runner: "AgentRunner", run_id: str) -> Wish | None:
    """The open wish whose turn `run_id` is; None: none."""
    return next((one for one in _wishes(runner).values() if run_id in one.runs), None)


def of_agent(runner: "AgentRunner", agent_id: str) -> Wish | None:
    """The open wish `agent_id` is a candidate of; None: none."""
    return next((one for one in _wishes(runner).values() if agent_id in one.opened), None)


def begins(runner: "AgentRunner", session, run) -> bool:
    """A turn starts: whether it is one of an open wish - its message's (its rounds fixed now, from
    Settings), or an answer its candidates' reports woke (`chain_of`: its try_ways may stand in a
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
        if wish.kind == "evolve":
            wish.rounds = app_settings(session).evolve_rounds
    wish.runs.add(run.id)
    return True


def waits(runner: "AgentRunner", cid: str) -> bool:
    """Whether an `/evolve` of the chat waits for the Orchestrator's word on another round."""
    return any(one.over and one.cid == cid for one in _wishes(runner).values())


def reads(runner: "AgentRunner", session: Session, ctx: "Ctx", runs: set[str]) -> None:
    """An answer took over the reports left for the turns `runs`: where one is of an `/evolve` that
    waits for the Orchestrator's word, this answer reads the round's order and gives it - an
    approved plan's work, or the answer to the user's next message. It is a turn of that wish now,
    and so are those its own agents' reports wake (`begins`)."""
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
        if not wish.plans and all(one in wish.done for one in wish.opened):
            return None  # (one alone, done - `ONLY_ONE`: nothing is at work, nothing to say)
        said = PLANS_OPENED if wish.plans else AT_WORK
        its = _told_list(wish)
        names = ", ".join(_shown(runner, wish, one) for one in wish.opened)
        return said.format(names=names, list=its, change=CHANGE.format(list=its))
    with runner._factory() as session:
        most = app_settings(session).candidates_most
    # (The user's number held to Settings as they stand now: they may be lower than at send.)
    count = (
        COUNT_USERS.format(n=min(wish.most, most)) if wish.most else COUNT_YOURS.format(most=most)
    )
    first = "" if wish.looks_for else SAY_LOOKS.format(kind=wish.kind)
    if wish.plans:
        return PLANS_TOLD.format(count=count, first=first)
    if wish.deciding:
        return NEXT_ROUND.format(
            done=wish.round,
            round=wish.round + 1,
            rounds=wish.rounds,
            count=count,
            role=wish.role,
            change=CHANGE.format(list=_told_list(wish)),
        )
    how = EVOLVE_HOW.format(rounds=wish.rounds) if wish.kind == "evolve" else "/candidates"
    return WISH_TOLD.format(how=how, count=count, first=first)


def _only_looks(session: Session, name: str) -> bool:
    """Whether a role looks at work and does none: one of the Check category - those whose agents
    report findings (`_tells_findings`) - with no tool that writes a file. (A Tester has commands,
    and so a branch: live, one opened to look at an evolve's pick opened its next round.)"""
    role = find_role(session, name)
    return role is not None and role.kind == "check" and not {*WRITE} & {*role.tools}


def joins(runner: "AgentRunner", ctx: "Ctx", child: "Ctx", args: dict | None = None) -> "Ctx":
    """An agent the Orchestrator opens in a turn of an open wish, on a branch of its own: one more
    candidate of the round. One that gets no branch - it changes nothing, or git holds none for it
    (a CLI that works in the project itself) - is no candidate: KOLONİ measures none it cannot
    keep apart. Nor is one opened to look at the work (`_only_looks`): it works as any agent,
    beside the round. With Plan first on, every agent it opens is one (they all only read). Where an
    `/evolve` waits for its word (`deciding`), one opened with `round_why` opens the next round, its
    decision said in the chat (`ROUND_OPENED`), and one without is any agent, to mend what was
    taken in, say (`no_round`): live, a Coder opened for that was a round of its own, which never
    ended. Once a round is open, each joins it as in the first. Returns the agent as it goes on: a
    candidate without `remember` (`LEARNED`), where the Orchestrator has it."""
    wish = of_run(runner, ctx.run_id)
    if wish is None or ctx.depth or (ctx.run_id in wish.beside and not wish.deciding):
        return child
    why = _why((args or {}).get("round_why"))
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
        if not why:
            return child
        wish.apart.discard(child.agent_id)
        wish.round, wish.opened, wish.done, wish.deciding = wish.round + 1, [], {}, False
        wish.beside.clear()
        runner._koloni_line(
            wish.cid, ctx.run_id, ROUND_OPENED.format(n=wish.round, rounds=wish.rounds, why=why)
        )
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
    """`said` to the Orchestrator of an agent of its as it begins, and - opened while an `/evolve`
    waited for its word on another round - that this one opened none (`Wish.apart`): it may have
    forgotten `round_why`."""
    wish = of_run(runner, child.run_id)
    return f"{said} {NO_ROUND}".strip() if wish and child.agent_id in wish.apart else said


def chosen(runner: "AgentRunner", ctx: "Ctx", merge_id: str, said: object) -> None:
    """Why the Orchestrator took a candidate in, kept with its score (`_on_card`'s "tried"). None
    said, or a card this answer's take_in did not bring in: nothing is."""
    why = _sentence(said)
    with runner._factory() as session:
        merge = session.get_one(Merge, merge_id)
        taken = merge.taken or {}
        ours = merge.status == "applied" and taken.get("run") == ctx.run_id
        if not (why and ours and taken.get("tried")):
            return
        merge.taken = {**taken, "tried": {**taken["tried"], "why": why}}
        session.commit()
        runner.bus.emit(ctx.cid, merge.run_id, "merge.updated", merge_out(merge))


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


def _again(runner: "AgentRunner") -> dict[str, dict]:
    """The candidates sent on after their round's order, at work: what their card said ("tried")."""
    return runner.__dict__.setdefault("_chat_again", {})


def goes_on(runner: "AgentRunner", child: "Ctx", earlier: str) -> None:
    """`child` goes on with the work of the agent `earlier` (itself, in the same answer), once its
    opener wrote to it. Of a candidate that was measured, that score is of other work now: it goes
    from its card and from what may be kept of its round, and it is measured again as it ends
    (`measures`, `after`). Before its round's order it is the round's candidate in `earlier`'s
    place, and the order waits for it. One taken in was measured as it went in: its card stands."""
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
            tried = {**(merge.taken or {})["tried"], "score": None}
            rest = {key: said for key, said in (merge.taken or {}).items() if key != "measured"}
            merge.taken = {**rest, "tried": tried}
            session.commit()
            runner.bus.emit(child.cid, merge.run_id, "merge.updated", merge_out(merge))
    if wish is not None and not wish.deciding:
        wish.opened[wish.opened.index(earlier)] = child.agent_id
        wish.done.pop(earlier, None)
        wish.beside |= {child.run_id} - wish.runs
        wish.runs.add(child.run_id)
        runner._scored.pop(earlier, None)
    elif tried is not None:
        _again(runner)[child.agent_id] = tried
        ordered = _ordered(runner).get(child.cid)
        for way in ordered.ways if ordered is not None else ():
            if (way["round"], way["branch"]) == (tried["round"], branch):
                way.update(place=None, score=None, tied=False, why=WENT_ON, change=None)


async def measures(runner: "AgentRunner", child: "Ctx", ended: str) -> None:
    """An agent's work is over: a candidate's that finished is measured, before its copy goes."""
    wish = of_agent(runner, child.agent_id)
    waited = wish is not None and child.agent_id not in wish.done
    if ended == "completed" and (waited or child.agent_id in _again(runner)):
        runner._scored[child.agent_id] = await measured(runner, child)


async def measured(runner: "AgentRunner", child: "Ctx") -> dict:
    """A candidate that finished, measured on its branch: the project's measure command and its
    evidence (`_measure`, `_evidence`) from where its branch began - the worktree's own start
    (`Copy.base`). One that wrote nothing has no copy: it changed nothing. A plan's: none. Before
    the first one's, the project as it was, once for them all (`Wish.start`)."""
    wish = of_agent(runner, child.agent_id)
    if wish is not None and wish.plans:
        return {}
    copy = runner._copies.get(child.agent_id)
    if copy is None:  # (None on record: it wrote in the project itself - not known)
        wrote = child.agent_id in runner._copies
        nothing = None if wrote else evidence_of([], nothing=True)
        why = evolve.NO_COPY if wrote else evolve.NOTHING
        return {"score": None, "line": None, "exit_code": None, "why": why, "evidence": nothing}
    start = {copy.names.get(key, key): digest for key, digest in copy.base.items()}
    runner._seeded.setdefault(child.agent_id, (start, start))
    if wish is not None:
        async with wish.starting:
            # (not in a later round: what it began from may have an earlier one's work in it)
            if wish.start is None and wish.round == 1:
                wish.start = await runner._measure_start(child, copy)
    score = await runner._measure(child)
    return {**score, "evidence": await runner._evidence(child)}


def _shown(runner: "AgentRunner", wish: Wish, agent: str) -> str:
    """A candidate's name as KOLONİ says it (`candidates.shown_name`, as its order does): one that
    reads as KOLONİ's words or as orders is said by its place."""
    return candidates.shown_name(runner._name_of(agent), wish.opened.index(agent))


def _said(runner: "AgentRunner", agent: str) -> str:
    """KOLONİ's words on a candidate's measure: its score, or why none (`_unscored`), and its
    evidence (`candidates.said`), or that there is none (`NO_EVIDENCE`): only a candidate
    that finished is said so."""
    scored = runner._scored.get(agent) or {}
    score = (
        SCORE.format(score=evolve.number(scored["score"]))
        if scored.get("score") is not None
        else NO_SCORE.format(why=_unscored(scored))
    )
    said = _change(scored)
    return score + (f"; {said}" if said else "")


def _unscored(scored: dict) -> str:
    """Why a candidate that finished has no score, in KOLONİ's own words alone (`evolve.SAID_WHY`,
    `EXIT`; any other: `NOT_MEASURED`)."""
    why = scored.get("why") or NOT_MEASURED
    return why if why in evolve.SAID_WHY or EXIT.fullmatch(why) else NOT_MEASURED


def _change(scored: dict) -> str:
    """What a candidate that finished changed, or that KOLONİ has no evidence of it."""
    found = scored.get("evidence")
    return NO_EVIDENCE if found is None else candidates.said(found)


def after(runner: "AgentRunner", child: "Ctx", finished: bool, stopped: bool = False) -> str:
    """What a candidate's opener is told with its report, as it ended: KOLONİ's measure of it -
    and, the last of its round, KOLONİ's order of them all (`_order`), or that one alone has none
    (`ONLY_ONE`). Said in the chat too. `stopped`: cancelled with its turn - the user's Stop,
    Stop everything (an `/evolve` opens no next round). "" for an agent that is no candidate.
    One sent on after the order (`goes_on`): its new measure alone."""
    if (tried := _again(runner).pop(child.agent_id, None)) is not None:
        name = candidates.shown_name(runner._name_of(child.agent_id), 0)
        line = STOPPED.format(name=name)
        if finished:
            line = MEASURED.format(name=name, said=_said(runner, child.agent_id))
            scored = runner._scored.pop(child.agent_id, None) or {}
            _on_card(runner, child, line, {**tried, "score": scored.get("score")})
        runner._koloni_line(child.cid, child.run_id, line)
        return f"\n\n{line}"
    wish = of_agent(runner, child.agent_id)
    if wish is None or child.agent_id in wish.done:
        return ""
    wish.done[child.agent_id] = finished
    wish.stopped = wish.stopped or stopped
    if wish.plans:
        return _reported(runner, wish, child.run_id)
    name = _shown(runner, wish, child.agent_id)
    line = (
        MEASURED.format(name=name, said=_said(runner, child.agent_id))
        if finished
        else STOPPED.format(name=name)
    )
    runner._koloni_line(wish.cid, child.run_id, line)
    if finished:
        score = (runner._scored.get(child.agent_id) or {}).get("score")
        before = (wish.start or {}).get("score")
        tried = {"score": score, "round": wish.round, "rounds": wish.rounds, "before": before}
        _on_card(runner, child, line, tried)
    told = f"\n\n{line}"
    # (However many the Orchestrator opened - no gate on the user's number -, two at least; a round
    # of an evolve ends with one too, but not while the answer that opened it may open the others:
    # one that failed at once ended the evolve. `settles`, where none joined.)
    if not all(one in wish.done for one in wish.opened):
        return told
    alone_ends = wish.kind == "evolve" and child.run_id in runner._answer_over
    if len(wish.opened) >= 2 or alone_ends:
        return told + "\n\n" + _order(runner, wish, child.run_id)
    scored = runner._scored.get(child.agent_id) or {}
    alone = ONLY_ONE
    if finished:
        alone += _before(wish, [scored.get("score")], "it")
    if finished and scored.get("score") is not None:
        found = scored.get("evidence")
        unsure = found is None or bool(found.get("steered"))
        alone += f" {_own(scored)}{STEERED if unsure else ''}"
    runner._koloni_line(wish.cid, child.run_id, alone)
    alone += ALONE_NEXT if wish.kind == "evolve" else ""
    return told + "\n\n" + alone + (_compare(wish) if finished else "")


def _own(scored: dict) -> str:
    """What a candidate's score is (`OWN_SCORE`): the measure command named, masked and cut."""
    from app.agent.waiting import cleaned  # (it imports the agent's modules)

    by = scored.get("by")
    return OWN_SCORE.format(command=f" ({cleaned(by, COMMAND_LONG)})" if by else "")


def _none_above(wish: Wish, scores: list) -> str:
    """That no candidate scored above the project before them (`NONE_ABOVE`), where both are known:
    a fact, never a gate."""
    was = (wish.start or {}).get("score")
    known = [one for one in scores if one is not None]
    return NONE_ABOVE if was is not None and known and max(known) <= was else ""


def _before(wish: Wish, scores: list, them: str = "them") -> str:
    """The project before the candidates, said beside their `scores`; "" where it was not measured
    (no measure command)."""
    if wish.start is None:
        return ""
    if wish.start.get("score") is None:
        return BEFORE_NONE.format(them=them, why=_unscored(wish.start))
    score = evolve.number(wish.start["score"])
    return BEFORE.format(them=them, score=score) + _none_above(wish, scores)


def _compare(wish: Wish) -> str:
    """What the Orchestrator alone is asked with an order (`COMPARE`)."""
    return COMPARE.format(
        list=_told_list(wish) if wish.looks_for else COMPARE_ASKED,
        score=COMPARE_SCORE if wish.start else "",
    )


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


def _on_card(runner: "AgentRunner", child: "Ctx", line: str, tried: dict) -> None:
    """KOLONİ's measure kept on the candidate's card (`Merge.taken["measured"]`), beside its
    take_in's record: there after a reload, as the chat's line is. Its score and round apart
    (`tried`), and the project's before them: the canvas shows them in the step it works on.
    shortcut: kept, not drawn on the card yet; draw it there if the chat's line is missed."""
    with runner._factory() as session:
        merge = session.scalar(
            select(Merge)
            .where(Merge.agent_id == child.agent_id)
            .order_by(Merge.created_at.desc())
            .limit(1)
        )
        if merge is not None:
            merge.taken = {**(merge.taken or {}), "measured": line, "tried": tried}
            session.commit()
            runner.bus.emit(child.cid, merge.run_id, "merge.updated", merge_out(merge))


def _order(runner: "AgentRunner", wish: Wish, run_id: str) -> str:
    """KOLONİ's order of the round's candidates, said in the chat (what is said to the model alone
    in the user's words: `NOT_THE_USERS`) and returned - and, `/evolve`, its round's note (`ROUND`);
    the round over: the next opens, or the wish is let go."""
    cands = candidates.shown(
        [
            Candidate(
                runner._name_of(agent),
                wish.done[agent],
                (runner._scored.get(agent) or {}).get("score"),
                (runner._scored.get(agent) or {}).get("evidence"),
            )
            for agent in wish.opened
        ]
    )
    outs, ranked = candidates.outs(cands), candidates.order(cands)
    out_said = f" {'; '.join(outs)}." if outs else ""
    first = runner._scored.get(wish.opened[ranked[0]]) or {} if ranked else {}
    if not ranked:
        said = ORDER_NONE.format(n=_many(cands), outs="; ".join(outs))
    elif len(cands) == 1:
        said = ONE_OF_ROUND + (f" {_own(first)}" if cands[0].score is not None else "")
    elif all(cands[one].score is None for one in ranked):
        ranked = sorted(ranked)
        said = _unordered(runner, wish, cands, ranked, out_said)
    else:
        said = ORDER.format(
            n=_many(cands),
            ranked="; ".join(
                RANKED.format(at=at, name=cands[one].name, said=_said(runner, wish.opened[one]))
                for at, one in enumerate(ranked, 1)
            ),
            outs=out_said,
            # (an /evolve's too: `_round`)
            before=_before(wish, [cands[one].score for one in ranked])
            if wish.kind != "evolve"
            else "",
            # (an /evolve's: on its round's note, before the choice - `_round`)
            steered=STEERED
            if wish.kind != "evolve" and any(_unsure(cands[one]) for one in ranked)
            else "",
            own=_own(first),
        )
        said += TAKE_ONE
    deciding = False
    if wish.kind == "evolve":
        note, deciding = _round(runner, wish, run_id, cands, ranked)
        said += " " + note
    line = said.replace(DECIDE_HOW.format(next=wish.round + 1), USERS_DECIDE)
    for models, users in NOT_THE_USERS.items():
        line = line.replace(models, users)
    runner._koloni_line(wish.cid, run_id, line)
    wish.ways, wish.about = wish.ways + _ways(runner, wish, cands, ranked), None
    wish.heads |= {key for key, one in _wishes(runner).items() if one is wish}
    _ordered(runner)[wish.cid] = wish
    if ranked and not wish.stopped:
        said += _compare(wish)
    if wish.keeps and not wish.stopped:
        said += " " + KEEP.format(when=KEEP_IF_OVER if deciding else KEEP_NOW)
    for agent in wish.opened:
        runner._scored.pop(agent, None)
    wish.deciding = deciding
    if not deciding:
        _close(runner, wish)
    return said


def _many(cands: list) -> str:
    return f"{len(cands)} candidate{'' if len(cands) == 1 else 's'}"


def _unordered(runner: "AgentRunner", wish: Wish, cands: list, passed: list[int], outs: str) -> str:
    """`_order`'s sentence where none that passed has a score (`UNORDERED`): why, said once where it
    is the same for them all."""
    scored = [runner._scored.get(wish.opened[one]) or {} for one in passed]
    whys = {_unscored(one) for one in scored}
    listed = [
        LISTED.format(
            name=cands[at].name,
            said=_change(one) if len(whys) == 1 else _said(runner, wish.opened[at]),
        )
        for at, one in zip(passed, scored, strict=True)
    ]
    before = _before(wish, []) if wish.kind != "evolve" else ""  # (an evolve's: `_round`)
    why = f" ({whys.pop()})" if len(whys) == 1 else ""
    return (
        UNORDERED.format(
            n=_many(cands), listed="; ".join(listed), outs=outs, before=before, why=why
        )
        + TAKE_ONE
    )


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


def _ways(runner: "AgentRunner", wish: Wish, cands: list, ranked: list[int]) -> list[dict]:
    """The round's ways as KOLONİ's record has them, in its order: a place only where there is a
    score (`tied`: another has the same), else why there is none, what it changed, its branch."""
    with runner._factory() as session:
        cards = session.scalars(select(Merge).where(Merge.agent_id.in_(wish.opened)))
        branches = {one.agent_id: (one.branch or {}).get("name") for one in cards}
        agents = session.scalars(select(Agent).where(Agent.id.in_(wish.opened)))
        failed = {one.id for one in agents if one.status == "failed"}
    scores = [cands[at].score for at in ranked]
    ways = []
    for at in [*ranked, *(at for at in range(len(cands)) if at not in ranked)]:
        one, agent = cands[at], wish.opened[at]
        scored = runner._scored.get(agent) or {}
        counts = at in ranked and one.score is not None
        why = (
            (FAILED if agent in failed else STOPPED_WAY)
            if not one.finished
            else None
            if counts
            else candidates.gate(one) or _unscored(scored)
        )
        ways.append(
            {
                "round": wish.round,
                "name": one.name,
                "place": ranked.index(at) + 1 if counts else None,
                "score": one.score if counts else None,
                "tied": counts and scores.count(one.score) > 1,
                "why": why,
                "change": _change(scored) if one.finished and at in ranked else None,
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


def _unsure(one: Candidate) -> bool:
    """Whether KOLONİ says the score may be the candidate's own doing (`STEERED`): it changed the
    tests, what steers them or what the measure runs, or KOLONİ has no evidence of its change."""
    return one.evidence is None or one.evidence["steered"]


def _round(
    runner: "AgentRunner", wish: Wish, run_id: str, cands: list, ranked: list[int]
) -> tuple[str, bool]:
    """`/evolve`'s round note (`ROUND`), KOLONİ's - put on the turn's notebook too -, and whether it
    waits for the Orchestrator's word on another round (`DECIDE`): rounds left, a candidate that
    finished with a change, and no Stop of its turn. Its best is the highest score past the gate
    (`ranked`'s first), with the facts of its change beside it (`BEST_FACTS`) and the project's
    before the evolve: whether it is done is the Orchestrator's to decide, never a score's. What
    ends it here is mechanics: the rounds Settings allows (`LAST`), nothing that was changed
    (`NO_CHANGE`), the user's Stop (`CUT_SHORT`)."""
    top = cands[ranked[0]] if ranked and cands[ranked[0]].score is not None else None
    best = top and top.score
    facts = (top and top.evidence or {}).get("facts")
    beside = (
        ""
        if top is None
        else BEST_UNSEEN.format(name=top.name)
        if top.evidence is None
        else BEST_FACTS.format(name=top.name, facts="; ".join(facts))
        if facts
        else ""
    )
    scores = "" if best is None else ROUND_BEST.format(best=evolve.number(best))
    if wish.start is not None:
        was = wish.start.get("score")
        scores = (scores or ": no score") + ROUND_BEFORE.format(
            score=NO_SCORE.format(why=_unscored(wish.start)) if was is None else evolve.number(was)
        )
    left = wish.rounds - wish.round
    deciding = not wish.stopped and bool(ranked) and left > 0
    then = (
        CUT_SHORT
        if wish.stopped
        else NO_CHANGE
        if not ranked
        else LAST.format(rounds=wish.rounds)
        if not deciding
        else DECIDE.format(
            left=f"{left} round{'' if left == 1 else 's'}",
            how=DECIDE_HOW.format(next=wish.round + 1),
        )
    )
    unsure = best is not None and any(_unsure(cands[one]) for one in ranked)
    note = ROUND.format(
        n=wish.round,
        rounds=wish.rounds,
        scores=scores,
        none=_none_above(wish, [best]),
        then=beside + (STEERED.lstrip() + " " if unsure else "") + then,
    )
    with contextlib.suppress(ToolError):  # (a full notebook: the wish goes on)
        runner._write_note(run_id, wish.cid, None, note, koloni=True)
    return note, deciding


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
    the wish is let go - as it is with Plan first on whatever it opened: its candidates were waited
    for in that answer. An `/evolve`'s whose round is done: `settles`."""
    settles(runner, run_id)
    wish = _wishes(runner).get(run_id)
    if wish is not None and wish.round == 1 and not wish.opened:
        with runner._factory() as session:
            others = session.scalar(
                select(Agent.id).where(Agent.run_id == run_id, Agent.depth == 1).limit(1)
            )
        runner._koloni_line(wish.cid, run_id, OTHERS_OPENED if others else NOT_OPENED)
        _close(runner, wish)
    elif wish is not None and wish.plans:
        _close(runner, wish)


def settles(runner: "AgentRunner", run_id: str) -> None:
    """Something of the turn `run_id` ended - its answer, the last of its agents, a long command of
    its -: an `/evolve` of its whose round is done (`Wish.over`) is let go once nothing of it goes
    on (`_goes_on`), by what its last answer said. A candidate alone that none joined has its
    round's note first."""
    wish = of_run(runner, run_id)
    if wish is None or not wish.over or _goes_on(runner, wish):
        return
    if not wish.deciding:
        _order(runner, wish, run_id)
        if not wish.deciding:  # (over with it: nothing changed, no round left)
            return
    status, words = _answer_of(runner, wish)
    line = (
        EVOLVE_ENDED.format(n=wish.round, rounds=wish.rounds, why=_why(words))
        if status == "completed"
        else EVOLVE_CUT.format(n=wish.round, rounds=wish.rounds, how=status)
    )
    runner._koloni_line(wish.cid, run_id, line)
    _close(runner, wish)


def _goes_on(runner: "AgentRunner", wish: Wish) -> bool:
    """Whether another answer may still give the Orchestrator's word: one is at work, an agent of
    the wish's turns is (live, "I wait for the Tester" ended an evolve), a long command of theirs
    (its tests), or a report of one waits. Stopped, with no report to wake an answer, each is
    looked at as it ends (`settles`)."""
    at_work = {one for one, _task in runner._long_commands.values()}
    if at_work & wish.runs or any(runner._living.get(one) for one in wish.runs):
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


def _answer_of(runner: "AgentRunner", wish: Wish) -> tuple[str, str | None]:
    """How the wish's last turn ended, and the Orchestrator's last words in it: the why of an evolve
    it ended (one stopped or failed decided nothing: `EVOLVE_CUT`)."""
    with runner._factory() as session:
        run = session.scalars(
            select(Run)
            .where(Run.id.in_(wish.runs))
            .order_by(literal_column("runs.rowid").desc())
            .limit(1)
        ).one()
        return run.status, session.scalar(
            select(Message.content)
            .join(Agent, Agent.id == Message.agent_id)
            .where(Message.run_id == run.id, Message.role == "assistant", Agent.depth == 0)
            .order_by(Message.created_at.desc(), literal_column("messages.rowid").desc())
            .limit(1)
        )
