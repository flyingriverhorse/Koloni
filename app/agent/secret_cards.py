"""ask_secret: a secret the agent's commands need, asked of the user by its variable's name on a
card that does not hold the agent.

The first call puts the card up and returns (`ASKED`). It stays open on record - "pending", the card
the page draws - until the user's word, which `give` writes there and leaves for the agent as a note
of KOLONİ's, read at its next step. A second call of the agent's for the name waits for that word.
Each agent's card is its own, with its own why; a value given for a name closes them all, a no only
the card it was said on. An agent told that it was given may ask again (a mistyped key): a new card,
whose value takes the old one's place. The agent's work over, its card closes unanswered (`ends`).

The value is kept in memory, for the environment of the answer's commands only
(`CommandRunner.secrets`): no record, note, event or model is given it.

shortcut: an Orchestrator that waits for its agents reads the word once that wait ends; wake it as a
word of the user's does (`_word`) if one is seen waiting long with the key given.

Functions of the runner's: `runner` is the `AgentRunner`."""

import asyncio
import re
from collections.abc import Collection
from dataclasses import dataclass
from typing import TYPE_CHECKING

from app.agent.ctx import Ctx, _NobodyToAsk
from app.agent.planning_mixin import SWITCHED_OFF
from app.db.models import Message, now
from app.llm import raw
from app.toolbox.tools import MAX_WHY_CHARS, ToolError

if TYPE_CHECKING:
    from app.agent import AgentRunner

SECRET_NAME = re.compile(r"[A-Z_][A-Z0-9_]{0,99}")
# What changes how a program runs, or which program runs - not a secret to be given.
RUNS_BY = re.compile(
    r"PATH|PATHEXT|COMSPEC|SYSTEMROOT|WINDIR|HOME|USERPROFILE|APPDATA|LOCALAPPDATA|TEMP|TMP|"
    r"TMPDIR|SHELL|ENV|BASH_ENV|PROMPT_COMMAND|PS4|IFS|NODE_OPTIONS|NODE_PATH|PERL5OPT|"
    r"PERL5LIB|RUBYOPT|RUBYLIB|JAVA_TOOL_OPTIONS|_JAVA_OPTIONS|JDK_JAVA_OPTIONS|"
    r"(PYTHON|LD_|DYLD_|GIT_|DOCKER_|NPM_CONFIG_)\w*|\w*_PROXY",
    re.IGNORECASE,
)
# What the model is told - never the value.
ASKED = (
    "The user is asked for {name} on a card. Go on now with what does not need it: you are told "
    "when they give it or say no. When nothing else is left, call ask_secret with the same name "
    "again: that call waits for them. If you end before they answer, the card closes: say in your "
    "report what was not done for want of it."
)
GIVEN = (
    "{name} was given: the commands you start from now on have it in their environment under that "
    "name, one already running does not. Its value is not shown to you; it is hidden where a "
    "command prints it as it is, and it is gone when the turn ends."
)
DENIED = (
    "rejected: the user declined to give {name}. This is their decision, not a tool error: do "
    "not ask for it again or look for it another way. Go on without it, or ask what they "
    "would like instead."
)


@dataclass
class SecretCard:
    """An open card: whose, the variable, and the user's word once it comes (True: given)."""

    ctx: Ctx
    name: str
    word: asyncio.Future[bool]
    waited: int = 0  # the agent's calls that wait for it now


def _checked(runner: "AgentRunner", ctx: Ctx, args: dict) -> str:
    """The name asked for; ToolError for an agent without run_command or a CLI on its own tools, a
    why missing or too long, and a name not of capitals, digits and _ (no digit first, at most
    100), KOLONİ's own (KOLONI_*) or one that changes what runs (`RUNS_BY`)."""
    name, why = args.get("name"), args.get("why")
    # shortcut: not for a CLI working with its own tools - its shell's environment is set
    # when it starts; hand the value on there if a native agent ever needs one.
    if ctx.answering:
        raise ToolError("ask_secret is not available while answering a message")
    if "run_command" in {*ctx.tools} & runner._off():
        raise ToolError(f"ask_secret is not available without run_command: {SWITCHED_OFF}")
    if "run_command" not in ctx.tools or getattr(ctx.model, "native", False):
        raise ToolError("ask_secret is only for an agent that runs commands with run_command")
    if not isinstance(name, str) or not SECRET_NAME.fullmatch(name) or name.startswith("KOLONI_"):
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
    return name


async def ask(runner: "AgentRunner", ctx: Ctx, call_id: str, args: dict) -> str:
    """An ask_secret call, and what its agent is told: the card put up - nothing is awaited then -,
    a name given in this answer that it was not told of yet, or, its card open, the user's word
    waited for (`_NobodyToAsk` for a no)."""
    name = _checked(runner, ctx, args)
    at = (ctx.run_id, name, ctx.agent_id)
    if name in runner._secrets_given.get(ctx.run_id, {}) and not _told(runner, at):
        runner._secret_told[at] = ""
        return GIVEN.format(name=name)
    card = next(
        (
            one
            for one in runner._secret_asks.values()
            if (one.ctx.agent_id, one.name) == (ctx.agent_id, name)
        ),
        None,
    )
    if card is None:
        card = SecretCard(ctx, name, asyncio.get_running_loop().create_future())
        runner._secret_asks[call_id] = card  # (its row stays open: `_run_call`)
        runner._tell_waits(ctx, card.word)
        return ASKED.format(name=name)
    card.waited += 1
    runner._update_run(ctx.run_id, ctx.cid, status="waiting_approval")
    try:
        # (Shielded: this call given up leaves the card.)
        given = await runner._users_word(ctx, asyncio.shield(card.word), tell=False)
    finally:
        card.waited -= 1
        runner._update_run(ctx.run_id, ctx.cid, status="running")
    if not given:
        raise _NobodyToAsk(DENIED.format(name=name))
    runner._secret_told[at] = ""
    return GIVEN.format(name=name)


def _told(runner: "AgentRunner", at: tuple[str, str, str]) -> bool:
    """Whether an agent was told that a secret was given: by its own call, or a note it has read."""
    if not (note := runner._secret_told.get(at)):
        return note is not None
    with runner._factory() as session:
        return session.get_one(Message, note).delivered_at is not None


def give(runner: "AgentRunner", call_id: str, value: str | None) -> bool:
    """The user's word on a card: the value, or None for no. False if no such card is open, or the
    work it was for is over (the value would never be dropped)."""
    card = runner._secret_asks.get(call_id)
    if card is None:
        return False
    run_id = card.ctx.run_id
    if value is not None:
        if not (runner.is_active(run_id) or runner._living.get(run_id)):
            return False
        # (Known to what hides it before anything is said of it. One it takes the place of stays
        # hidden, under no variable's name: no command gets it - `CommandRunner.secrets`.)
        given = runner._secrets_given.setdefault(run_id, {})
        if (was := given.get(card.name, value)) != value:
            given[f"{card.name} until {call_id}"] = was
        given[card.name] = value
        for at in [at for at in runner._secret_told if at[:2] == (run_id, card.name)]:
            if _told(runner, at):  # (of the old one)
                del runner._secret_told[at]
        raw.read_again()
        runner.commands.hide_again()
    for one_id, one in list(runner._secret_asks.items()):
        same = value is not None and (one.ctx.run_id, one.name) == (run_id, card.name)
        if one is card or same:
            _answered(runner, one_id, one, value is not None)
    return True


def _answered(runner: "AgentRunner", call_id: str, card: SecretCard, given: bool) -> None:
    """The user's word on record on a card, and told its agent - by its own call where one waits."""
    del runner._secret_asks[call_id]
    ctx = card.ctx
    card.word.set_result(given)  # (first: a record that fails leaves no call waiting)
    runner._set_call(
        ctx.cid, call_id, status="succeeded" if given else "denied", ended_at=now()
    )  # (its result stays what the agent was told then)
    if card.waited:
        return
    told = "KOLONİ, of your ask_secret: " + (GIVEN if given else DENIED).format(name=card.name)
    note = runner._send(ctx, ctx, told, delivered=False, koloni=True)
    if given:
        runner._secret_told[ctx.run_id, card.name, ctx.agent_id] = note


def came_late(runner: "AgentRunner", ctx: Ctx) -> bool:
    """Whether a value given for this agent came as it ended, its note unread: it takes a step more
    to use it."""
    mine = [at for at in runner._secret_told if at[2] == ctx.agent_id]
    return not all(_told(runner, at) for at in mine)


def dropped(runner: "AgentRunner", call_ids: Collection[str]) -> None:
    """These calls were closed on record: no card of theirs is answered, or told of, any more."""
    for call_id in call_ids:
        if (card := runner._secret_asks.pop(call_id, None)) is not None:
            card.word.cancel()


def ends(runner: "AgentRunner", ctx: Ctx) -> None:
    """The agent's work is over: its cards close unanswered."""
    for at in [at for at in runner._secret_told if at[2] == ctx.agent_id]:
        del runner._secret_told[at]
    mine = {one for one, card in runner._secret_asks.items() if card.ctx.agent_id == ctx.agent_id}
    if mine:
        runner._interrupt_open_calls(ctx.run_id, ctx.cid, ctx.agent_id, only=mine)
