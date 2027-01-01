"""Full auto's judge, its gate (`RiskJudgeMixin`): at Full auto (0.2.1: no command card) a command
that harms, or that KOLONİ found a fact of (`command_facts.line_facts`, and the caller's own), and
any other that is no read nor ordinary, is put to a small model once (`app.judge.risk_judge`): its
"fine" runs it, its "risky" refuses it (the user asks again in words, as in a Claude Code
session), and where it could not look the command runs on its agent's own reading, its row saying
so. A few code limits come first (`_limited`: web off, `.koloni`, KOLONİ itself). A push is not
its: it goes on one key, the push question (0.2.1, `_push_goes`) - run, or refused and its agent
told why, never a card."""

import asyncio
import hashlib
import json
import logging
import os
import re
from collections.abc import Awaitable, Callable, Sequence
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from sqlalchemy import func, literal_column, select

from app import levels
from app.agent import made_here
from app.agent.cards import _answer
from app.agent.ctx import TERMINAL, Ctx
from app.agent.full_access import users_own
from app.agent.judge_mixin import by_now, unshown_of, with_secrets
from app.agent.judge_room_mixin import JudgeRoomMixin
from app.agent.line_files import (
    _agents,
    _digest,
    _git_has,
    _line_files,
    _may_run,
    _named_file,
    _no_local_code,
    _program_read,
    _said,
    _sees_python_path,
    _told,
    without_handed,
)
from app.agent.merge import _git_parts
from app.checked import proof
from app.db.judge_models import PICK, JudgedRead
from app.db.models import (
    Command,
    Conversation,
    Message,
    Project,
    Provider,
    Run,
    ToolCall,
    project_of,
)
from app.db.settings_models import app_settings
from app.executors.host import shell_name
from app.judge import (
    as_json,
    masking,
    no_room,
    older_steps,
    push_ask,
    push_judge,
    risk_judge,
)
from app.judge.push_judge import MOVED_PUSH, PUSH_HELD, PUSH_NO  # noqa: F401  (named here too)
from app.judge.risk_judge import NOT_RUN, RUN_AGAIN, as_seen, not_run
from app.llm import raw
from app.llm.providers import ask_once
from app.shell import command_facts, commands, link_reads, own_data, secret_set
from app.shell.command_runner import _planted
from app.shell.commands import (
    _program,
    _words,
    harms,
    is_plain,
    is_wrapped,
    only_reads,
    with_cwd,
)
from app.teams.roles import LEAD, find_role
from app.teams.team import judge_choices, judge_chosen, judge_pick, would_run
from app.workspace import homes, project_map
from app.workspace.project_view import standing as standing_files

if TYPE_CHECKING:
    from app.agent import AgentRunner

log = logging.getLogger("app.agent")
# Why the judge could not look at a line (0.2.1, no command card: it runs on its agent's own
# reading, and its row says so - `UNLOOKED`): no model to ask, the turn past its token limit, no
# answer to go by, KOLONİ's own look failing.
NO_MODEL = (
    "no judge model answered - choose a Judge model in Settings › When you’re asked, or give a "
    "model the Fast tier"
)
NO_ROOM = "{name} has no room for it now"
OVER_LIMIT = "the work on this message is past its token limit"
UNLOOKED = no_room.UNLOOKED
# A push refused (0.2.1: no card) - what its agent is told: `push_judge.PUSH_NO` (the push
# question's no) or `PUSH_HELD` (a hold of KOLONİ's own). The holds (`_push_held`, `_push_takes`,
# `_push_goes`):
# A push from an agent's working copy is asked as the Orchestrator's is (0.2.1, the owner): its pin,
# its config's look and what it sends are read in its branch's worktree. Where there is none, git
# has nothing of its work to push - mechanics, said as they are:
COPY_NOT_MADE = (
    "this agent has no working copy yet, so none of its work is committed to push - a push now "
    "would send the project's branch, not its work"
)
COPY_NO_GIT = (
    "this agent's working copy is a copy of the files, not a git worktree of the project: there "
    "is no branch of its work to push from it - its work goes out by take_in"
)
# A push from a working copy of another branch than its own (`_push_takes`: `Copy.branch`) - the
# owner opened another branch's push for his chat with the Orchestrator, not a sub-agent's
# (k-push-3).
COPY_OWN_BRANCH = (
    "an agent's working copy pushes only its own branch: the Orchestrator pushes the project's "
    "branches"
)
# ...said with the forms `push_judge.read` reads, exactly (k-push-2 G106).
NOT_READ_PUSH = (
    "KOLONİ reads only one plain push line, alone, run at the project's top folder: `git push`, "
    "`git push origin`, `git push [-u] origin <branch>` (any branch of the project's by name, "
    "main or master too), `git push --force-with-lease[=<branch>[:<sha>]] origin <branch>` (or "
    "-f, --force; main or master too), `git push [-u] [--force-with-lease] <remote> <branch>` "
    "(the branch checked out; main never forced there), `git push <remote> --delete <branch>`, "
    "`git push <remote> tag <tag>` - or the git tool's push, which never forces - where no form "
    "fits, say in your answer what was not pushed"
)
# The git tool's own push of a branch whose upstream has another name (`feature:develop`): a line
# `push_judge.read` does not read - KOLONİ sends a branch under its own name alone.
# shortcut: read `<branch>:<other>` (the pin already sends `<sha>:refs/heads/<name>`) once a user
# needs such a push at Full auto; `refused`'s upstream and origin looks hold to one name today.
NOT_READ_TOOL_PUSH = (
    "the git tool's push here sends the branch to its upstream, a branch of another name, and "
    "KOLONİ sends a branch at Full auto only under its own name - so nothing was sent: the user "
    "can push it themselves"
)
PUSH_FAILED = "KOLONİ's look at this push failed (on its log)"
WORDS_MOVED_PUSH = (
    "the user wrote while KOLONİ read their words for this push - the same push may be asked again"
)
# A line that ran where the judge could not look: said once a turn in the chat, as such lines may
# come one after another.
NOT_ASKED_LINE = (
    "Full auto's judge could not be asked in this answer: {why}. Each command it would look at "
    "runs on the agent's own reading; its row says so."
)
CHANGED = "the program it runs changed while it was looked at"
# (its "fine" was to words of the user's that changed while it read them - asked once more)
WORDS_MOVED_RISK = "the user wrote while KOLONİ's judge was reading"
LATE = "it did not answer in time"
UNREAD = "its answer could not be read"
FAILED = "it could not be asked"
NOT_LOOKED = "KOLONİ's own look at this command failed (on its log)"
NO_REASON = risk_judge.NO_REASON
# A line the judge would have looked at, run with its switch off (Settings): on its row.
JUDGE_OFF = "not judged: Full auto's judge is off"

# A path a tool call names (`_secret_step`): its JSON's path keys (`risk_judge.PATH_KEYS`).
_PATH_IN = re.compile(rf'"(?:{"|".join(risk_judge.PATH_KEYS)})"\s*:\s*"((?:[^"\\]|\\.)*)"')


def _secret_step(head: str) -> bool:
    """Whether an earlier tool call names a secret file - KOLONİ's own file tools' or a CLI's
    (`.env`, a key; out of a project a store's name too): what it wrote is never shown again.
    shortcut: by the path keys of its first `EARLIER_READ` characters; a patch naming one in its
    text is shown as written - read the patch's paths if one is seen to pass."""
    from app.judge.outside_read import outside_secret
    from app.workspace import is_secret

    return any(
        is_secret(one) or outside_secret(one) for one in map(_unquoted, _PATH_IN.findall(head))
    )


def _step(session, call_id: str, name: str, head: str) -> str:
    """An earlier step as the judge may read it, by the `head` of its arguments, masked
    (`_risk_earlier`)."""
    if _secret_step(head):
        said = risk_judge.unshown(name, session.get_one(ToolCall, call_id).arguments)
    elif name in risk_judge.SENDS:
        # (a request's headers, what was typed on a page, a key in a send: not shown again)
        one = session.get_one(ToolCall, call_id)
        said = commands.hide_keys(risk_judge.sent(name, one.arguments, one.why_asked))
    else:
        said = risk_judge.action(name, head)
        said = commands.hide_keys(said) if "__" in name else said
    return raw.hidden(said)


def _older_step(session, call_id: str, name: str) -> str:
    """An older step as the judge may read it: more of it than of a last one is read, so one that
    names a secret file anywhere (a patch, `echo … > .env`) is shown by its texts' lengths only."""
    arguments = session.get_one(ToolCall, call_id).arguments
    head = arguments[: older_steps.SHOWN_READ]
    # (its escapes read and its JSON's signs out: a name in a list of changes, or in a bare text)
    words = re.sub(r'["{}\[\]]', " ", risk_judge.action(name, head))
    if _secret_step(arguments) or commands.names_secret(words):
        return raw.hidden(risk_judge.unshown(name, arguments))
    return commands.hide_keys(_step(session, call_id, name, head))


def _unquoted(found: str) -> str:
    """A JSON string's text (`_secret_step`); as found where its escapes are not JSON's."""
    try:
        return json.loads(f'"{found}"')
    except ValueError:
        return found


def _refused(judged: object) -> bool:
    """Whether a command's record of the judge is its refusal - not a push's (`not_pushed`: the
    push question's, or KOLONİ's hold) nor a code limit's (`not_run`), which no cap counts."""
    return (
        isinstance(judged, dict)
        and judged.get("kind") == "risk"
        and judged.get("verdict") == "refuse"
        and not judged.get("not_pushed")
        and not judged.get("not_run")
    )


def _looked(what: str, unread: list[tuple[str, str]], fallback, look, *args):
    """`look(*args)` - a look of KOLONİ's own at what an agent made: its line, the disk it names -,
    or, where it raised, `fallback` and an `unread` fact into `unread` (`command_facts.look_cut`):
    an agent's input may break such a look (a file held unreadable, a word a parser chokes on), and
    then its line is asked, never run as "could not look" (B1 of the s3a fix round)."""
    try:
        return look(*args)
    except Exception:
        log.warning("KOLONİ's own look at %s failed", what, exc_info=True)
        if (fact := command_facts.look_cut(what)) not in unread:
            unread.append(fact)
        return fallback


def _first_look(
    command: str,
    cwd: str | None,
    root: Path,
    known: bool,
    unread: list[tuple[str, str]],
) -> tuple[bool, bool, bool]:
    """KOLONİ's first look at a line (`_risk_judging`): whether git runs where another repository
    may stand (`risk_judge.git_below`: a folder below, one not known, a bare root), whether it
    harms (`harms`) and whether it only reads - each, where an input broke it, as fails closed
    (`_looked`). Blocking."""
    command = command_facts.read_cut(command)  # (A7: a longer line is told so, and asked)
    line = with_cwd(command, cwd)
    where = cwd if known else None
    below = _looked("git", unread, True, risk_judge.git_below, command, where, root)
    harm = bool(_looked("words", unread, True, harms, line, False))
    return below, harm, _looked("words", unread, False, only_reads, command) and not below


def _held(
    root: Path, command: str, cwd: str | None, project: str | None
) -> tuple[dict, list[tuple[str, str]]]:
    """What a harm names as it is on the disk before the judge is asked (`as_seen`: the gate holds
    a "fine" to it, K3), and the facts of it: where a path it names goes through a link, every
    such landing (`link_reads.landings`: an in-project one too - a path that is a junction to `src`
    deletes `src`; C2 of the s3a fix round), and a look an input broke (`_looked`: held as
    not so - the gate's look then differs, and the line does not run). Blocking."""
    told: list[tuple[str, str]] = []
    held = _looked(
        "held", told, {"on_disk": False, "leads_at": ""}, as_seen, root, command, cwd, project
    )
    if held["on_disk"] is False:
        top = Path(project) if project else None
        landed = _looked("held", told, [], link_reads.landings, command, root, cwd or ".", top)
        named = [f"{piece} lands at {where}" for piece, where in landed or []]
        if named:
            told.append(("lands", command_facts.LANDS.format(names=command_facts._said(named))))
    return held, told


def _roots(root: Path, ctx: Ctx) -> list[Path]:
    """Where a line works and the project it is of (a working copy's: both are no place outside)."""
    return [root, *([Path(ctx.root)] if ctx.root else [])]


def _facts_of(facts: Sequence[tuple[str, str]]) -> dict:
    """What a record keeps of the facts the judge was told: their sentences ("KOLONİ saw") - masked
    as its `why` is (a secret in a path, in a CLI's reason) and cut (R3 of the s3a fix round)."""
    most = risk_judge.FACT_CHARS
    kept = [masking.masked(raw.hidden(sentence))[:most] for _kind, sentence in facts]
    return {"facts": kept} if facts else {}


class _Seen(NamedTuple):
    """What of a line besides it the judge goes by: where it runs (`root`, `cwd`), the file it
    runs by its name (`_named_file`; None: none found, or its folder no fact), that program as
    shown where an agent wrote it (`_risk_line`), its digest ("": none), and what the same agent
    did before it in the turn (`_risk_earlier`)."""

    root: Path
    cwd: str | None  # (None: no fact - `_risk_judged`'s `known`)
    path: Path | None
    program: tuple[str, str, int] | None
    digest: str
    earlier: list[str]
    leads: str = ""  # (where a path it names lands through a link: `link_reads.leads_away`)
    links: str = ""  # (the links git tracks here that lead away: `link_reads.tracked_away`)
    made: dict[str, str] = {}  # (the files it deletes that an agent wrote: `made_here.on_record`)
    files: Sequence[tuple[Path, str]] = ()  # (each it is shown of, `_line_files`, and its digest)
    handed: Sequence[tuple[str, str]] = ()  # (facts left out as all of its file is shown)


def _asked(
    said: dict[str, list[str]],
    command: str,
    most: int,
    cwd: str | None,
    by: str,
    seen: _Seen,
    facts: Sequence[tuple[str, str]],
    files: Sequence[risk_judge.Shown],
    first: int = risk_judge.PROGRAM_BYTES,
) -> str:
    """The judge's one message of a line (`_risk_asked`), its first `most` characters shown and the
    `first` bytes of each script (cut so before), what it reads masked (`raw.hidden`)."""
    # (Hidden, then cut: of a secret across the cut the first half would be left in sight.)
    program, few, line = seen.program, risk_judge.SHORT_CHARS, raw.hidden(command)
    return risk_judge.prompt(
        said,
        {
            "command": line[:most] + (" …cut" if len(line) > most else ""),
            "where": raw.hidden(cwd) if cwd else "not known",
            "by": by,
            **({"links": raw.hidden(seen.links)[:few]} if seen.links else {}),
            **({"leads": raw.hidden(seen.leads)[:few]} if seen.leads else {}),
            **({"facts": [[kind, raw.hidden(one)] for kind, one in facts]} if facts else {}),
        },
        seen.earlier,
        (raw.hidden(program[0]), raw.hidden(program[1]), program[2]) if program else None,
        files=[one._replace(path=raw.hidden(one.path), text=raw.hidden(one.text)) for one in files],
        first=first,
    )


def _cut_again(text: str, left: int) -> tuple[str, int]:
    """A script's text as the judge is shown it and the bytes left (`_program_read`), cut at
    SHORT_PROGRAM_BYTES."""
    data, most = text.encode("utf-8", "surrogateescape"), risk_judge.SHORT_PROGRAM_BYTES
    size = risk_judge.PROGRAM_BYTES + left if left else len(data)
    if size <= most:
        return text, left
    return raw.first_bytes(data, most).decode("utf-8", "surrogateescape"), size - most


def _shorter(
    said: dict[str, list[str]],
    command: str,
    cwd: str | None,
    by: str,
    seen: _Seen,
    facts: Sequence[tuple[str, str]],
    files: Sequence[risk_judge.Shown],
) -> tuple[Callable[[], str] | None, Sequence[tuple[str, str]]]:
    """What makes `_asked` of a line longer than SHORT_CHARS, or of a script longer than
    SHORT_PROGRAM_BYTES, cut there, and the facts as they then are (what KOLONİ did not read of the
    line is not shown either: `CUT` alone says so); None where neither is."""
    most, less = risk_judge.MOST_COMMAND_CHARS, list(facts)
    # (a line a limit holds is read whole, or not run: `_limit_read`)
    held = any(kind in command_facts.HELD for kind, _said in facts)
    if len(command) > risk_judge.SHORT_CHARS and not held:
        most = risk_judge.SHORT_CHARS
        cut = ("cut", risk_judge.CUT.format(length=len(command), most=most))
        told = command_facts.too_long(command)
        less = [cut, *(one for one in facts if one[0] != "cut" and tuple(one) not in told)]
    program = (seen.program[0], *_cut_again(*seen.program[1:])) if seen.program else None
    again = [
        risk_judge.Shown(one.path, *_cut_again(one.text, one.left), one.by_agent, one.may_change)
        for one in files
    ]
    scripts = program != seen.program or again != list(files)
    if scripts:
        less = [*seen.handed, *less, ("short", risk_judge.SCRIPTS_CUT)]
    elif most == risk_judge.MOST_COMMAND_CHARS:
        return None, facts
    seen, first = seen._replace(program=program), risk_judge.SHORT_PROGRAM_BYTES
    return partial(_asked, said, command, most, cwd, by, seen, less, again, first), less


def _pinned(digest: str, links: str) -> str:
    """A key's digest pinned to the links git tracks where it ran (`link_reads.Tree.digest`): a
    verdict kept for a line does not cover it once a link is re-pointed. As it was where there
    are none."""
    said = f"{digest}\0{links}".encode(errors="surrogatepass")  # (a name git read as no UTF-8)
    return hashlib.sha256(said).hexdigest() if links else digest


class RiskJudgeMixin(JudgeRoomMixin):
    """The part of `AgentRunner` that asks Full auto's judge whether a command is risky
    (`_risk_judged`)."""

    async def _limited(
        self: "AgentRunner",
        ctx: Ctx,
        command: str,
        cwd: str | None,
        urls: Sequence[str] = (),
        root: Path | None = None,
        past: Sequence[str] = (),
    ) -> dict | None:
        """A line one of KOLONİ's few code limits keeps from running (`command_facts.limit`: web off
        on the Tools page, a reach of KOLONİ's own data or its port, a change of its code or of
        KOLONİ's own in `.koloni`, a stop of KOLONİ; and a path that lands there through a link,
        `command_facts.lands_in_koloni`) - its runtime folder or a `.koloni` taken whole too where
        no judge is told (`takes_root`, `takes_whole`: at Full access, and a CLI on its own check)
        -, as its record
        (`not_run`); None for none. Never the judge's to lift.
        `root`: where it works (the project, or its copy). `past`: the limits not asked for.
        Off the event loop."""
        off, runtime = set(self._off()), self.settings.runtime_root
        own = (runtime, self.settings.port, past)
        why = await asyncio.to_thread(command_facts.limit_at, command, cwd, off, urls, root, *own)
        if not why and (ctx.own_check or self._full_access(ctx)):
            held = await asyncio.to_thread(command_facts.takes_root, command, cwd, root, runtime)
            why = command_facts.KOLONI_DATA if held else ""
            if not why and await asyncio.to_thread(
                command_facts.takes_whole, command, cwd, root or Path(ctx.folder), runtime
            ):
                why = command_facts.KOLONI_REACH
        if not why:
            return None
        held = not_run(why, NOT_RUN + command_facts.way_out(why, command))
        if homes.cli_home():  # (agy's: is it held only as its home is not the user's?)
            with homes.users_home():
                if await self._limited(ctx, command, cwd, urls, root, past) is None:
                    held["told"] += f" {homes.not_the_users()}"
        return held

    async def _risk_judged(
        self: "AgentRunner",
        ctx: Ctx,
        command: str,
        cwd: str | None,
        root: Path,
        context: Sequence[tuple[str, str]] = (),
        *,
        exempt: bool,
        known: bool = True,
        tool: bool = False,
        program: tuple[str, str, int] | None = None,
        read: str | None = None,
    ) -> dict | None:
        """Full auto's judge of `command` (run in `cwd` of `root`, the project or the copy it works
        in; 0.2.1: no command card): the record its command runs or is refused by - None, not
        judged: it runs. It has three ends: the model's "fine" runs it; its "risky" refuses it, its
        agent told so (`risk_judge.REFUSED`) - the user asks for it again in words; where it
        could not look - no judge model, a failed, late or unreadable answer, every judge refused
        for room, the turn past its token limit, KOLONİ's own look failing - it runs on the agent's
        own reading, its record "unasked" saying why (`UNLOOKED`). It is told what KOLONİ found on
        its own look (`command_facts.line_facts` of the line, and `context`: the caller's own - a
        copy's, a branch's, a CLI's reason, a folder) and judges every line that harms (`harms`) or
        has a fact of the caller's; any other is let by where it only reads, is ordinary, the
        user's own test command (`_risk_judging`).
        Not judged: `exempt` (a skill's script they allowed, a role that runs no command), the
        judge's switch off (Settings: it runs, as with a checker off), a chat with no project. A
        code limit is the caller's, before this (`_limited`). A push (`push_judge.pushes`) is not
        the judge's (0.2.1): in a chat with a project it goes on
        one key, the push question (`_push_goes`) - run, or refused and its agent told why
        (`_push_refused`); one from a working copy git holds no branch of is refused first
        (`_push_held`). `tool`: the git tool's line - its push looks again as it
        runs (`_git_pinned`), its stage is ordinary (`risk_judge.tool_stage`). `known`:
        False where `cwd` is no fact (a CLI's folder not known, or its model's word): no program is
        read, nothing is kept for its line. `program`: the one it runs, as the judge is shown it,
        where the caller knows it (a skill's script, in KOLONİ's store). `read`: the line as
        KOLONİ's look at its words reads it, where that is not `command` (that script's own place
        in the store is no path outside the project: `_limits_read`)."""
        read = read or (tool and risk_judge.tool_stage(command)) or command
        pushes = push_judge.pushes(command) and self._push_judged_on(ctx)
        if pushes and (held := self._push_held(ctx)):
            return self._push_refused(held)[1]
        if exempt:
            return None
        if pushes:
            try:
                return (await self._push_goes(ctx, command, cwd, (root, known), ("", None), tool))[
                    1
                ]
            except asyncio.CancelledError:
                raise
            except Exception:
                log.warning("run %s: KOLONİ's look at a push failed", ctx.run_id, exc_info=True)
                return self._push_refused(PUSH_FAILED)[1]
        facts = list(context)
        try:
            unread: list[tuple[str, str]] = [*command_facts.too_long(command)]
            line = with_cwd(command_facts.read_cut(read), cwd)
            runtime = self.settings.runtime_root
            found = await asyncio.to_thread(
                _looked,
                "words",
                unread,
                [],
                command_facts.line_facts,
                line,
                _roots(root, ctx),
                runtime,
            )
            if len(command) > command_facts.MOST_READ:  # (read over the windows: past its cut)
                found = [one for one in found if one[0] != "own_data"]
                found += await asyncio.to_thread(
                    _looked,
                    "words",
                    unread,
                    [],
                    command_facts.holds_data,
                    read,
                    cwd,
                    root,
                    runtime,
                )
            facts = list(dict.fromkeys([*found, *unread, *context]))
            if any(kind == "stops" for kind, _sentence in context):
                facts = [one for one in facts if one[0] != "kills"]  # (it says what is not known)
            # (first: the block is cut at its end)
            facts.sort(key=lambda one: one[0] not in command_facts.HELD)
            # (a line KOLONİ found a fact of is asked - C1 of the s3a fix round)
            judged = await self._risk_judging(
                ctx, command, cwd, root, known, facts, bool(facts), program, tool
            )
            return self._risk_refuses(ctx, judged)
        except asyncio.CancelledError:
            raise
        except Exception:  # (Q1: KOLONİ's own failing - a bug; what an input breaks is `_looked`'s)
            log.warning("run %s: Full auto's judge failed", ctx.run_id, exc_info=True)
            record = {"kind": "risk", "verdict": "unasked", "why": "", "model": "", "looked": False}
            return self._unlooked(ctx, {**record, **_facts_of(facts)}, NOT_LOOKED)

    async def _limit_read(
        self: "AgentRunner",
        ctx: Ctx,
        held: dict,
        place: tuple[str, str | None, Path],
        context: Sequence[tuple[str, str]],
        ask: Callable[[Sequence[tuple[str, str]]], Awaitable[dict | None]],
        shell: str = "",
    ) -> dict:
        """A line (`place`: it, where it runs) a code limit holds, by the limit's record (`held`) -
        or, where only a text or a pattern in it is why the limit saw a reach of KOLONİ's own in
        `.koloni` or a stop of KOLONİ (`own_data.past_texts`), the judge's: asked each time
        (`ask`), told what the limit saw and the shell that runs it (`shell`; "":
        KOLONİ's own). So is a stop that is not surely KOLONİ's (`command_facts.surely_stops`). The
        limit stands where no judge read all of the line, why it could not kept (`unjudged`)."""
        line, cwd, root = place
        if (
            held["why"] not in command_facts.IN_TEXTS
            or len(line) > risk_judge.MOST_COMMAND_CHARS
            or push_judge.pushes(line)
            or self._not_judged(ctx)
        ):
            return held
        shell = shell or shell_name()
        past = await asyncio.to_thread(own_data.past_texts, line, "PowerShell" in shell)
        off, port = set(self._off()), self.settings.port
        if past != line and await self._limited(ctx, past, cwd, root=root) is None:
            # (another limit may stand in a text too, behind the one that was found first)
            reads = partial(command_facts.limit_at, past=command_facts.IN_TEXTS)
            if await asyncio.to_thread(
                reads, line, cwd, off, (), root, self.settings.runtime_root, port
            ):
                return held
            saw = ("text", command_facts.IN_TEXT.format(why=held["why"], shell=shell))
        else:
            one = command_facts.STOPS_KOLONI
            if (
                held["why"] != one
                or await asyncio.to_thread(command_facts.surely_stops, line, cwd, root, port)
                or await self._limited(ctx, line, cwd, root=root, past=(one,)) is not None
            ):
                return held
            saw = command_facts.may_stop(port)
        judged = await ask([saw, *context])
        read = judged and (judged["verdict"] == "refuse" or judged.get("looked"))
        if judged and read:
            return judged
        return {**held, "unjudged": why} if (why := (judged or {}).get("unjudged")) else held

    def _unlooked(
        self: "AgentRunner", ctx: Ctx, record: dict, why: str, asked: bool = True
    ) -> dict:
        """A line the judge could not look at (`why`), as it runs: on its agent's own reading, its
        record "unasked" saying so (`UNLOOKED`; `unjudged`: `why` alone, for the lines that count
        such commands, `no_room.unlooked_why`) - never kept for the turn -, and said in the chat:
        the answer's one line of such commands, each reason once (`_unasked_said`; R1 of the s3a
        fix round - a late, unreadable or failed answer, KOLONİ's own look failing, as no room;
        `asked` False: no judge could be, said as `NOT_ASKED_LINE`)."""
        if not self._held_unlooked(ctx, record):
            if asked:
                self._unasked_said(ctx.cid, ctx.run_id, why)
            else:
                self._koloni_line(ctx.cid, ctx.run_id, NOT_ASKED_LINE.format(why=why))
        said = UNLOOKED.format(why=why)
        return {**record, "verdict": "unasked", "why": said, "unjudged": why, "looked": False}

    def _full_access(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether `ctx`'s turn goes at Full access (`app.levels`): its chat at that level, read
        anew at each step (a level changed meanwhile counts), in an answer the user started and is
        there for (`full_access.users_own`) and still at work - an agent that outlives it goes at
        Full auto (`_answer_over`), as a To-do task's turn does (`_todo_turns`); never while
        KOLONİ runs elevated."""
        if ctx.run_id in self._todo_turns or ctx.run_id in self._answer_over:
            return False
        with self._factory() as session:
            conversation = session.get(Conversation, ctx.cid)
            run = session.get(Run, ctx.run_id)
            if conversation is None or conversation.permission_mode != levels.FULL_ACCESS:
                return False
            own = run is not None and run.status not in TERMINAL and users_own(session, run)
        return own and not levels.elevated()

    def _not_judged(self: "AgentRunner", ctx: Ctx) -> str:
        """Why no judge is asked in `ctx`'s turn now, said on the step's row ("" - one is): its
        chat at Full access (`levels.NOT_JUDGED`), or Full auto's judge switched off in Settings
        (`JUDGE_OFF`). The one reading of both for every judge but the push question's
        (`_push_leave` reads the level alone: its switch never held a push)."""
        if self._full_access(ctx):
            return levels.NOT_JUDGED
        with self._factory() as session:
            return "" if app_settings(session).full_auto_judge else JUDGE_OFF

    def _push_judged_on(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether a push in `ctx`'s turn goes the push question's way (`_push_goes`): in a chat
        with a project - whatever Full auto's judge's switch says (the push question is a push's
        own key, never the judge's: 0.2.1)."""
        with self._factory() as session:
            conversation = session.get(Conversation, ctx.cid)
            return conversation is not None and project_of(session, conversation) is not None

    def _push_held(self: "AgentRunner", ctx: Ctx) -> str:
        """Why a push is refused whatever else is said of it, "" for none: one from a working
        copy not made yet (`COPY_NOT_MADE`) or made of files, no branch's worktree (`COPY_NO_GIT`)
        - mechanics: git there holds nothing of its work. A push from a branch's worktree is asked
        as any push is (`_push_takes` reads it there)."""
        if (owner := self._works_in(ctx)) is None:
            return ""
        copy = self._copies.get(owner)
        if copy is None:
            return COPY_NOT_MADE
        return "" if copy.branch and copy.push_at is not None else COPY_NO_GIT

    @staticmethod
    def _push_refused(
        why: str,
        model: str = "",
        no: bool = False,
        pr: bool = False,
        push: dict | None = None,
        said: dict | None = None,
    ) -> tuple[str, dict]:
        """A push refused (0.2.1: never a card): `push_judge.refusal` - the push question's no
        (`no`, `model` answered it; `said`: its own fields, kept as `judge_said`) or KOLONİ's hold,
        told as one that says how to send it where its why does (`push_judge.tells_a_way`, a line
        not read); `pr`: a pull request's; `push`: what was looked at, for the
        answer's end line (`_not_pushed_said`)."""
        again = why in (NOT_READ_PUSH, WORDS_MOVED_PUSH)
        named = (said or {}).get("named") or ()
        record = push_judge.refusal(why, model, no, pr, again, push, named)
        return "", {**record, "judge_said": said} if said else record

    async def _push_takes(
        self: "AgentRunner",
        ctx: Ctx,
        command: str,
        cwd: str | None,
        root: Path,
        found: tuple[str, dict | None],
        known: bool,
        remote: bool = False,
        tool: bool = False,
        held: dict | None = None,
    ) -> dict | str:
        """What a push line is, as the push question names it and KOLONİ pins it
        (`push_judge.read`: a plain push of the branch checked out, a force push of it, main by
        name; `special`: a delete, a tag, a branch to another remote), run at the top of where its
        agent works - the project, or its branch's worktree (`_push_held`) -, its repository as
        `push_judge.refused` (`refused_special`) reads it against the start there (the answer's,
        `_git_start`; a worktree's own, `Copy.push_at`), the answer's secrets looked for in what it
        sends: what was looked at (the root, the branch, its commit - `push_judge.moved` compares
        them as it runs). Else why it is refused, in KOLONİ's words: a line it cannot read
        (`NOT_READ_PUSH`; the git tool's own, `NOT_READ_TOOL_PUSH`), a hold of `refused`'s.
        `remote`: origin itself asked too (`push_judge.refused`'s) - only once the question said
        yes, or could not look (`_push_goes`): before, nothing reaches origin. `held` gets, of a
        push refused after its ref was read, that ref (its refusal's line names it)."""
        read = push_judge.read(command)
        copy = self._copies.get(self._works_in(ctx) or "")
        top = str(copy.root) if copy is not None else ctx.root
        if (
            read is None
            or not known
            or cwd not in ("", ".")
            or top is None
            or found[1] is not None
            or os.path.normcase(os.path.realpath(root)) != os.path.normcase(os.path.realpath(top))
        ):
            other = tool and read is None and ":" in command  # (`<branch>:<its upstream's name>`)
            return NOT_READ_TOOL_PUSH if other else NOT_READ_PUSH
        start = (
            copy.push_at if copy is not None else (self._git_at.get(ctx.run_id) or {}).get("push")
        )
        secrets = secret_set.checked(self.given_spellings(ctx.run_id))
        needles = [form for one in secrets for form in (one.encode(), one.encode("utf-16-le"))]
        seen: dict = {}
        if read.remote != "origin" or bool(read.tag) or read.delete:
            why = await asyncio.to_thread(
                push_judge.refused_special, root, read, start, needles, seen, remote
            )
        else:
            why = await asyncio.to_thread(
                push_judge.refused,
                root,
                read.word,
                start,
                needles,
                seen,
                read.force,
                remote,
                read.lease,
            )
        if not why and copy is not None:  # (and the project's git as the answer began)
            at = (self._git_at.get(ctx.run_id) or {}).get("push")
            why = await asyncio.to_thread(push_judge.project_moved, copy.project, at)
        # (its own branch, by making - whatever HEAD is on there, and whatever else held it: never
        # told as a way. A copy of files, with no branch, never gets here: `_push_held`)
        if copy is not None and copy.branch and seen.get("branch", copy.branch) != copy.branch:
            why = COPY_OWN_BRANCH
        if why:
            log.info("run %s: a push is refused: %s", ctx.run_id, why)
            if held is not None and seen.get("to"):
                held.update(seen)
            return why
        if copy is not None and seen.get("branch") == copy.branch:  # (its own, by making)
            seen["in_hand"] = True
        # (another remote is one more fact the question names - its name and the address git
        # resolves -, and the user's sentence must name it: no list of addresses run before, as
        # in the owner's own session. An agent that re-points a remote in an earlier answer is not
        # caught here: the question and the record show the address)
        return seen

    async def _push_goes(
        self: "AgentRunner",
        ctx: Ctx,
        command: str,
        cwd: str | None,
        place: tuple[Path, bool],
        found: tuple[str, dict | None],
        tool: bool = False,
    ) -> tuple[str, dict]:
        """Ask about the exact push, then check it against the remote and the latest user words.
        A newly discovered branch, secret name or extra commit can change the question.
        Keep the facts and the judge's answer on the record used to pin the push.
        Where the judge could not look: a force push, main, a tag, a delete, another remote or
        another branch than the one open is refused; an ordinary push of the branch open goes on
        the Orchestrator's own reading (`unjudged`). Files named like secrets
        are shown to the judge and on the record, never refused in code (the owner, 21 Dec 2026)."""
        root, known = place
        held: dict = {}
        pushed = await self._push_takes(ctx, command, cwd, root, found, known, tool=tool, held=held)
        if isinstance(pushed, str):
            return self._push_refused(pushed, push=held or None)
        asked = await self._push_leave(ctx, pushed)
        pushed = pushed | (asked.facts or {})
        if asked.no:
            log.info("run %s: a push is refused: %s", ctx.run_id, asked.no)
            no, seen = not asked.held, await with_secrets(pushed, asked.secrets)
            return self._push_refused(asked.no, asked.model, no, push=seen, said=asked.said)
        again = await self._push_takes(
            ctx, command, cwd, root, found, known, remote=True, tool=tool
        )
        if isinstance(again, str):
            return self._push_refused(again, push=pushed)
        sent = ("branch", "tip", "force", "main", "remote", "address", "to", "tag", "delete")
        if any(again.get(one) != pushed.get(one) for one in (*sent, "sends", "drops", "open")):
            return self._push_refused(MOVED_PUSH, push=pushed)
        if again.get("empty"):  # (a force push drops nothing there, whatever the old address held)
            again["drops"] = None
        # (the secrets it sends as origin itself says what it holds - this repository's refs of it
        # are files any script may write: one it was not shown is asked again, shown it; the s3a
        # fix round, the sibling's finding (b)) - and so are commits it was not shown where the
        # remote says it holds none (origin at a new, empty address, the old one's refs still here)
        if asked.not_looked != levels.NOT_JUDGED and (  # (Full access: no question to ask again)
            more := await asyncio.to_thread(unshown_of, again, asked)
        ):
            asked = await self._push_leave(ctx, {**again, **more})
            if asked.no:
                seen = await with_secrets(again | (asked.facts or {}), asked.secrets)
                return self._push_refused(
                    asked.no, asked.model, not asked.held, push=seen, said=asked.said
                )
        push = {**again, **(asked.facts or {})}  # (what it was shown, kept: its row says it)
        record: dict = {"kind": "risk", "verdict": "fine", "model": asked.model, "push": push}
        record |= {"secrets": list(asked.secrets)} if asked.secrets else {}
        record |= {"by": ctx.name or ctx.role} if ctx.depth else {}
        if (leave := asked.leave) is None:
            record |= {"why": "", "looked": False, "unjudged": asked.not_looked}
            log.info("run %s: a push goes unjudged: %s", ctx.run_id, asked.not_looked)
        else:
            # shortcut: between this look (and `push_judge.moved`'s as it starts) and git's own
            # start there is a moment no look covers - a word typed then, or a ref moved, is not
            # seen
            if not self._push_words_still(ctx, asked.digest):
                return self._push_refused(WORDS_MOVED_PUSH, push=push)
            record |= self._judges_yes(ctx, leave)
        pin = push_judge.pinned(record) or ()  # (what KOLONİ runs: what was looked at, by its sha)
        return "", {**record, "ran_as": " ".join(("git", "push", *pin)) if pin else None}

    def _judges_yes(self: "AgentRunner", ctx: Ctx, leave: push_ask.Leave) -> dict:
        """A push's or a pull request's record of the judge's yes (`_push_goes`, `_pr_judged`): its
        quote and why as it gave them (a model's words: masked, cut), whether a standing word, the
        kinds it said the sentence names (`named`), and whether the answer is a woken one."""
        woken = self._words_start(ctx)[1]
        return {
            "quote": masking.masked(leave.quote)[: risk_judge.WHY_CHARS],
            "source": "message",
            "woken": woken,
            "standing": leave.standing,
            "why": masking.masked(leave.why)[: risk_judge.WHY_CHARS],
            "named": list(leave.named),
            "looked": True,
        }

    async def _pr_judged(self: "AgentRunner", ctx: Ctx, push: dict) -> tuple[str, dict] | None:
        """A pull request at Full auto on one key (0.2.1) - take_in's, whose push is KOLONİ's own
        `git.push_one` of the card's work, and the git tool's, of a branch pushed already: the push
        question of `push` (its `pr`, `commits` and `github` given - what is sent, never a pinned
        push of a line's). Its no: refused (`_push_refused`, in a pull request's words). Its yes,
        or no look: what the gate lets run, on record - the judge's quote and why, or why it could
        not look (`unjudged`) - as `pr` (`push_judge.moved` holds no pin to it); kept for the
        answer as gone once it went (`_went`). Whatever Full auto's judge's switch says; None only
        in a chat with no project (`_push_judged_on`): the gate goes as before 0.2.1."""
        if not self._push_judged_on(ctx):
            return None
        if held := self._push_held(ctx):
            return self._push_refused(held, pr=True)
        asked = await self._push_leave(ctx, push)
        if asked.no:
            no, seen = not asked.held, await with_secrets(push, asked.secrets)
            return self._push_refused(asked.no, asked.model, no, True, seen, asked.said)
        pr = {"branch": push["branch"], "into": push["pr"]}
        record: dict = {"kind": "risk", "verdict": "fine", "model": asked.model, "pr": pr}
        record |= {"secrets": list(asked.secrets)} if asked.secrets else {}
        if (leave := asked.leave) is None:
            record |= {"why": "", "looked": False, "unjudged": asked.not_looked}
        elif not self._push_words_still(ctx, asked.digest):
            return self._push_refused(WORDS_MOVED_PUSH, pr=True, push=push)
        else:
            record |= self._judges_yes(ctx, leave)
        return "", record

    def _risk_line(
        self: "AgentRunner",
        ctx: Ctx,
        command: str,
        cwd: str,
        root: Path,
        known: bool,
        below: bool = False,
        judged: bool = False,
        unread: list[tuple[str, str]] | None = None,
        tool: bool = False,
    ) -> tuple[bool, Path | None, tuple[str, str, int] | None, str, bool]:
        """Whether a line is let by unjudged: ordinary (`risk_judge.ordinary`; no git `below`) and
        nothing it runs an agent's (`_planted`); the file it runs as its program (`_named_file`,
        where `known`); that program as the judge is shown it where an agent wrote it (`_agents`);
        its digest whoever wrote it ("": no file found); and whether that file is all the line runs
        (`_Files.exact`). `judged`: an ordinary line judged all the same (for the links git tracks):
        its file is found too, as `_risk_moved` finds it once the judge answered. A file found that
        KOLONİ cannot read (held, denied) is no program shown and no key: its `unread` fact goes
        into `unread`, and the line is judged. `tool`: the git tool's line, whose stage is ordinary
        whatever its files' names hold (`risk_judge.tool_stage`). Blocking."""
        npm = [_program(word) for word in _words(command.strip())[:1]] == ["npm"]  # (npm.cmd)
        # (where it runs and the project's own root - a working copy's base project: `ctx.root` -
        # for the project's own venv's Python; not where `cwd` is no fact)
        here = (root / cwd, Path(ctx.root)) if known and ctx.root else None
        ordinary = not below and (
            (tool and risk_judge.tool_stage(command) != "")
            or risk_judge.ordinary(command, npm_run=True, here=here)
        )
        plain = (
            ordinary
            and _planted(self._factory, ctx.cid, root, command, cwd) is None
            # What `npm test` and `npm run x` run is package.json's - an agent's, where one of
            # its writes of one (or of a lock, a runner's setting) still stands: as npx's reads
            and not (npm and _planted(self._factory, ctx.cid, root, "npx -", cwd))
        )
        path, exact = (
            (None, False)
            if plain and ordinary and not judged or not known
            else _named_file(root, command, cwd)
        )
        if path is None:
            home, there = root.resolve(), _may_run(root, command, cwd)[0] if known else []
            inside = [one for one in there if one.is_relative_to(home)]
            if len(there) > 1 and any(_agents(self._factory, ctx.cid, root, one) for one in inside):
                names = ", ".join(as_json(one.relative_to(home).as_posix()) for one in inside)
                fact = ("unread", command_facts.TWO_PROGRAMS.format(names=names))
                (unread if unread is not None else []).append(fact)
            return plain, None, None, "", False
        try:
            shown, digest = _program_read(path, root)
        except (OSError, ValueError):  # (B1: an agent can hold a file unreadable - told, asked)
            rel = path.relative_to(root.resolve()).as_posix()
            fact = ("unread", command_facts.UNREAD_PROGRAM.format(names=as_json(rel)))
            (unread if unread is not None else []).append(fact)
            return False, path, None, "", False
        # (`_told`: one a command just wrote is on record only later - 31 Dec 2026, live: a Tester
        # was refused its own helper, "contents are not shown", after the user had said yes)
        if not (_agents(self._factory, ctx.cid, root, path) or _told(self._factory, ctx, path)):
            return plain, path, None, digest, exact
        # (a line that runs an agent's program is judged, its program shown)
        return False, path, shown, digest, exact

    def _made(
        self: "AgentRunner", ctx: Ctx, root: Path, command: str, cwd: str, in_copy: bool
    ) -> tuple[dict[str, str], list[tuple[str, str]]]:
        """What KOLONİ knows of the files a line deletes, where it is sure of them all
        (`made_here`): those on record as an agent's, held to their digests till the judge
        answered, and the fact; or that a branch's worktree, or in the project itself this answer,
        began without them. Blocking."""
        names = made_here.deleted(command, cwd, root)
        files = (made_here.files_in(root, names) if names else None) or []
        for said, came in ((made_here.MADE, False), (made_here.CAME, True)):
            with self._factory() as session:
                made = made_here.on_record(session, ctx, files, in_copy, came)
            if made and made_here.stand(root, made):
                return made, [command_facts.context_fact("made", said, names=list(made))]
        if files and made_here.since_branch(self._copy_of(ctx), root, names):
            return {}, [command_facts.context_fact("made", made_here.SINCE_BRANCH, names=names)]
        if not in_copy and made_here.since_began(self._there.get(ctx.run_id), root, names, files):
            with self._factory() as session:
                ran = made_here.as_one_ran(session, ctx.cid, root, files)
            said = made_here.SINCE_RAN if ran else made_here.SINCE_BEGAN
            return {}, [command_facts.context_fact("made", said, names=names)]
        with self._factory() as session:
            return {}, made_here.temp_ran(session, ctx.cid, command)

    async def _there_read(self: "AgentRunner", ctx: Ctx) -> None:
        """The project's files as an answer begins to work in it (`made_here.there`), read once:
        before the first change or command of any agent of it."""
        if ctx.root is None or ctx.run_id in self._there:
            return
        self._there[ctx.run_id] = None  # (not known: while it is read, and where it cannot be)
        self._there[ctx.run_id] = await asyncio.to_thread(made_here.there, Path(ctx.root))

    async def _git_read(self: "AgentRunner", run_id: str, project: Path) -> None:
        """git's hooks and config as they are now (`_git_at_start`), read once a turn."""
        if run_id not in self._git_at_start:
            held = await asyncio.to_thread(standing_files, str(project))
            self._git_at_start.setdefault(run_id, _git_parts(held, project))

    def _shown_files(
        self: "AgentRunner",
        ctx: Ctx,
        command: str,
        cwd: str,
        root: Path,
        unread: list[tuple[str, str]],
        measures: bool,
    ) -> tuple[list[risk_judge.Shown], list[tuple[Path, str]], list[tuple[str, str]]]:
        """The files a line's parts run (`_line_files`) as the judge is shown them now, each with
        its digest. Only one an agent wrote (on record, or its text in a call of the chat's:
        `_told`), one in the temporary folder, whoever wrote it (told so: 1 Jan 2027, live, an
        agent's own helper copied there with its port changed was refused unseen), or one git has
        in the project: the text of any other (a fetched `tmp/x.py`) is what a tool gave back, not
        shown - but on KOLONİ's own measuring line
        (`measures`), which it runs itself: any is shown there, with the fact where the branch did
        not begin with it so (`script_since`). One KOLONİ cannot read goes into `unread`.
        Blocking."""
        rows, digests, facts = [], [], []
        copy = self._copy_of(ctx)
        commit = made_here.began(copy, root) or "HEAD"
        for _part, path, may_change in _line_files(root, command, cwd):
            outside = not path.is_relative_to(root.resolve())
            by_agent = (not outside and _agents(self._factory, ctx.cid, root, path)) or _told(
                self._factory, ctx, path
            )
            if not (by_agent or outside or measures or _git_has(root, commit, path)):
                continue
            try:
                shown_now, digest = _program_read(path, root)
            except (OSError, ValueError):
                rel = _said(root, path)
                fact = ("unread", command_facts.UNREAD_PROGRAM.format(names=as_json(rel)))
                unread.extend([fact] if fact not in unread else [])
                continue
            rows.append(risk_judge.Shown(*shown_now, by_agent, may_change))
            digests.append((path, digest))
            if measures:
                facts += made_here.script_since(copy, root, path)
        return rows, digests, facts

    async def _risk_judging(
        self: "AgentRunner",
        ctx: Ctx,
        command: str,
        cwd: str | None,
        root: Path,
        known: bool,
        facts: list[tuple[str, str]],
        asked: bool = False,
        given: tuple[str, str, int] | None = None,
        tool: bool = False,
    ) -> dict | None:
        """`_risk_judged`'s work, which may raise (a bug of KOLONİ's: what an input breaks of its
        look is an `unread` fact, `_looked`). A line is judged whatever its words where it harms
        (`harms`), the caller found a fact of its own
        (`asked`: a copy's, a branch's...) or a look of KOLONİ's failed; else it is let by where it
        only reads, is ordinary or the user's own test command, and where git
        tracks no link here that leads away (`_risk_links`)."""
        unread: list[tuple[str, str]] = []
        # (the git tool's commit without its message, which names nothing git touches; a file it
        # stages by its own name, whose links are followed)
        stage = risk_judge.tool_stage(command) if tool else ""
        read = stage if stage.startswith("git commit ") else command
        below, harm, reads = await asyncio.to_thread(_first_look, read, cwd, root, known, unread)
        # (a "fine" on one a limit holds is kept no more than a harm's: `_limit_read`)
        harm = harm or any(kind in command_facts.HELD for kind, _said in facts)
        must = harm or asked or bool(unread)
        with self._factory() as session:
            conversation = session.get_one(Conversation, ctx.cid)
            if project_of(session, conversation) is None:
                return None
        if why := self._not_judged(ctx):  # (Settings' switch off, or the chat at Full access)
            # (R2 of the s3a fix round: the row says nothing was judged, and what KOLONİ saw)
            off = {"kind": "risk", "verdict": "off", "why": why, "model": ""}
            return {**off, "looked": False, **_facts_of(facts)} if must else None
        read = command_facts.read_cut(read)
        links, led, pin = await asyncio.to_thread(
            _looked, "links", unread, ("", "", ""), self._risk_links, ctx, read, cwd, root, known
        )
        must = must or bool(unread)
        if reads and not (links or led or must):
            return None
        with self._factory() as session:
            conversation = session.get_one(Conversation, ctx.cid)
            project = project_of(session, conversation)
            if project is None:
                return None
            own = project_map.own_test(project.test_commands, command, cwd) and not must
            earlier = _looked("steps", unread, [], self._risk_earlier, session, ctx, read)
            # (anywhere but the project itself - a working copy, a branch's worktree - is a copy)
            in_copy = root.resolve() != Path(project.root_path).resolve()
        made: dict[str, str] = {}
        own_copy: list[tuple[str, str]] = []
        if known:
            look = partial(self._made, ctx, root, command, cwd or ".", in_copy)
            made, said = await asyncio.to_thread(_looked, "held", unread, ({}, []), look)
            facts = [*facts, *said]
            if harm and (made or not said):  # (`SINCE_BRANCH` says it is its copy)
                look = partial(made_here.in_own, self._copy_of(ctx), root, read, cwd or ".")
                own_copy = await asyncio.to_thread(_looked, "git", unread, [], look)
        plain, path, program, digest, exact = await asyncio.to_thread(
            _looked,
            "program",
            unread,
            (False, None, None, "", False),
            self._risk_line,
            *(ctx, read, cwd or ".", root, known, below, bool(links or led), unread, tool),
        )
        must, program = must or bool(unread), program or given
        own = own and not must
        plain = plain and not must
        exact = exact and not _sees_python_path(command, in_copy)
        # (the user's own test command is theirs - but not where it runs a program an agent wrote)
        if plain and not (links or led) or own and program is None:
            return None
        files: list[risk_judge.Shown] = []
        digests: list[tuple[Path, str]] = []
        handed: list[tuple[str, str]] = []
        if known and not tool and given is None:
            measures = any(kind == "measure" for kind, _sentence in facts)
            look = partial(self._shown_files, ctx, read, cwd or ".", root, unread, measures)
            files, digests, said = await asyncio.to_thread(
                _looked, "program", unread, ([], [], []), look
            )
            told = [*facts, *said]
            facts = without_handed(command, files, told)
            handed = [one for one in told if one not in facts]
        # (one file, an agent's: shown as it was measured - `risk_judge.prompt`)
        if program and program not in [one[:3] for one in files]:
            files = (
                [risk_judge.Shown(program[0], program[1], program[2], True, False), *files]
                if files
                else []
            )
        elif len(files) == 1 and files[0].by_agent and not files[0].may_change:
            program, files = files[0][:3], []
        # (judged only for the links: its verdict kept for the turn by its words and the list -
        # asked once, again where a link is re-pointed -, never refused for the turn's refusals,
        # run as with the judge off where there is no judge model: `_not_asked`, `_risk_asked`)
        listed = reads or plain
        pin = (
            hashlib.sha256(f"{pin}\0{led}".encode(errors="surrogatepass")).hexdigest()
            if led
            else pin
        )
        # (fails closed: a verdict kept for the turn only where all it runs is known as it is: one
        # plain command, the file found, hashed, all of it, or it runs none of the folder's code -
        # and what KOLONİ found of it: a branch's fact changes in the turn)
        one = is_plain(command) and not is_wrapped(command)
        hashed = bool(digest) and exact and one
        kept = known and (hashed or _no_local_code(root, command, cwd or "."))
        # (and of each file shown as it is: one mended after a refusal is asked anew)
        held = [digest_shown for _path, digest_shown in digests]
        found = "\0".join([*(sentence for _kind, sentence in facts), *held])
        # (a harm's by its words, spaced as they are read, whatever it runs - `rm  -rf src` is the
        # line refused before: its "fine" is never kept, its refusal is - the review of K3)
        words = " ".join(_words(command.strip())) if harm else command.strip()
        key = (
            (words, cwd or "", _pinned(digest if hashed else "", pin), str(root), found)
            if kept or listed or harm
            else None
        )
        record: dict = {"kind": "risk", "verdict": "risky", "why": "", "model": "", "looked": False}
        # (Q1, the owner: a line too long, or words that read like orders - in it, its program, an
        # earlier action, the links - are facts the judge is told, never a refusal of KOLONİ's)
        texts = [one[1] for one in files] or ([program[1]] if program else [])
        look = await asyncio.to_thread(
            _looked,
            "orders",
            unread,
            [],
            risk_judge.look_facts,
            command,
            "\n".join(texts),
            earlier,
            links + led,
        )
        # (`own_copy` is not in `key`: a file more there gets no refused line asked anew)
        facts = list(dict.fromkeys([*facts, *own_copy, *look, *unread]))
        record |= _facts_of(facts)
        settled = self._not_asked(ctx, record, capped=not listed)
        if settled is not None:
            return settled
        where = (cwd or ".") if known else None
        seen = _Seen(
            *(root, where, path, program, digest, earlier, led, links),
            made=made,
            files=digests,
            handed=handed,
        )
        return await self._risk_asked(
            ctx, command, cwd, seen, key, record, facts, listed=listed, harm=harm, files=files
        )

    @staticmethod
    def _risk_links(
        ctx: Ctx, command: str, cwd: str | None, root: Path, known: bool
    ) -> tuple[str, str, str]:
        """What the judge is told of links where a line is judged (`_risk_judging`): the links git
        tracks in `root` that lead away (`link_reads.tracked_away`: "" none) and the digest that
        pins a key to them, and where a path the line names lands (`leads_away` - only in such a
        tree, or as the best-effort look where no git says what the tree holds). Blocking.
        shortcut: where its folder is no fact, paths are followed from the root - a CLI's `cd`
        first is not read."""
        project = Path(ctx.root) if ctx.root else None
        try:
            tree = link_reads.tracked_away(root, project)
        except Exception:  # (fails closed: an index or a `.git` that cannot be read)
            log.warning("run %s: the links git tracks were not read", ctx.run_id, exc_info=True)
            tree = link_reads.closed("the links git tracks here could not be read: none followed")
        if tree is not None and not (tree.said and tree.follow):
            return tree.said, "", tree.digest
        here = (cwd or ".") if known else "."
        led = link_reads.leads_away(command, root, here, project)
        return (tree.said, led, tree.digest) if tree else ("", led, "")

    @staticmethod
    def _risk_earlier(session, ctx: Ctx, line: str = "") -> list[str]:
        """What the same agent did before in the turn (as Claude Code's auto mode's classifier reads
        it): its calls that ended, succeeded or failed - not refused nor turned down - a command, a
        file written or read, a page opened, by name and arguments (`risk_judge.action`), never what
        it gave back -, at most `EARLIER`, oldest first, each's first `EARLIER_READ` characters
        masked - one on a secret file by its path and its texts' lengths only (`_secret_step`).
        Of a `line` judged, before them up to `older_steps.OLDER` older ones with a name in them
        that it has too, and how many more there are. A step that failed says so."""
        last, read = risk_judge.EARLIER, risk_judge.EARLIER_READ
        done = session.execute(
            select(
                ToolCall.id,
                ToolCall.name,
                func.substr(ToolCall.arguments, 1, older_steps.READ if line else read),
                ToolCall.status,
            )
            .where(
                ToolCall.run_id == ctx.run_id,
                ToolCall.agent_id == ctx.agent_id,
                ToolCall.status.in_(("succeeded", "failed")),
                ~ToolCall.provider_call_id.startswith(proof.LISTED_CALL),  # (KOLONİ's)
            )
            .order_by(literal_column("tool_calls.rowid").desc())
            .limit(last + (older_steps.MOST_STEPS if line else 0))
        ).all()[::-1]
        # (a command that ran to its end is a step that succeeded, whatever its exit code)
        ended = select(Command.tool_call_id, Command.exit_code).where(
            Command.run_id == ctx.run_id, Command.status == "exited", Command.exit_code != 0
        )
        failed = {call_id: f"(exit code {code}) " for call_id, code in session.execute(ended)}
        failed |= {call_id: "(failed) " for call_id, _, _, status in done if status == "failed"}
        before = max(0, len(done) - last)
        steps = [(name, head) for _id, name, head, _status in done[:before]]
        # (a folder deleted by its bare name - `rm -r trial` - is looked for as `./trial` is)
        deletes = "".join(f' "./{one}"' for one in made_here.deleted(line, ""))
        older, more = older_steps.picked(line + deletes, steps) if line else ({}, 0)
        said = older_steps.MORE_ONE if more == 1 else older_steps.MORE
        port = older_steps.port(line)
        # (what is further back was not looked at)
        least = "at least " if before == older_steps.MOST_STEPS else ""
        shown = [
            older_steps.around(
                older_steps.OLDER_STEP
                + failed.get(done[at][0], "")
                + _older_step(session, *done[at][:2]),
                name,
            )
            for at, name in older.items()
        ]
        return [
            *shown,
            *([said.format(least=least, more=more)] if more else []),
            *(
                failed.get(call_id, "")
                + (
                    older_steps.around(_older_step(session, call_id, name), port)
                    if port and port.search(head)
                    else _step(session, call_id, name, head[:read])
                )
                for call_id, name, head, _status in done[before:]
            ),
        ]

    def _not_asked(self: "AgentRunner", ctx: Ctx, record: dict, capped: bool = True) -> dict | None:
        """A line settled before the judge is asked: a turn past the judge's refusal limits
        (`_turn_refusals`) - each line refused unasked (`risk_judge.CAPPED_WHY`). None: ask the
        judge. Not `capped`: a line judged only for the links git tracks (`_risk_judging`) - asked
        each time, neither refused unasked nor let by for the turn's refusals."""
        if capped and self._turn_refusals(ctx)[2]:
            return {**record, "verdict": "refuse", "why": risk_judge.CAPPED_WHY}
        return None

    def _turn_refusals(self: "AgentRunner", ctx: Ctx) -> tuple[int, int, bool]:
        """`risk_judge.refusals` of this turn's records, by all its agents (read each time), since
        the user's newest word in it: a message of theirs that lands while it works (Send now)
        starts the count again, as a new answer does (S3 of 0.2.1's review) - never an agent's."""
        with self._factory() as session:
            said = session.scalar(
                select(func.max(Message.created_at)).where(
                    Message.run_id == ctx.run_id,
                    Message.role == "user",
                    Message.agent_id.is_(None),
                )
            )
            since = [Command.created_at > said] if said is not None else []
            turn = [
                (at, _refused(judged), started is not None)
                for judged, started, at in session.execute(
                    select(Command.judged, Command.started_at, Command.created_at)
                    .where(Command.run_id == ctx.run_id, *since)
                    .order_by(Command.created_at, literal_column("commands.rowid"))
                )
            ]
            # A judged step of KOLONİ's own tools counts as a command does (0.2.1's k-ag-kartsiz):
            # its refusal ("judged") as one, one that ran ends a row.
            turn += [
                (at, unread == "judged", unread != "judged")
                for unread, at in session.execute(
                    select(JudgedRead.unread, JudgedRead.created_at).where(
                        JudgedRead.run_id == ctx.run_id,
                        JudgedRead.action != PICK,
                        *([JudgedRead.created_at > said] if said is not None else []),
                    )
                )
            ]
        turn.sort(key=lambda one: one[0])  # (stable: a command's rowid order where alike)
        return risk_judge.refusals((refused, ran) for _at, refused, ran in turn)

    def _risk_refuses(self: "AgentRunner", ctx: Ctx, record: dict | None) -> dict | None:
        """The judge's own "risky" (its model looked at the line: `looked`) as it ends (0.2.1: no
        card): its record's verdict "refuse" - the command is not run and its agent is told so; the
        user asks for it again in words. Where the turn's refusals, by all its agents, reach
        `risk_judge.refusals`' limits - 3 in a row (a command that started ends a row), 20 in all,
        read from the turn's records - the agent is told once more, in that refusal's result
        (`capped`: `risk_judge.STOP_TRYING`), to stop trying such commands; each later one is
        refused unasked. The turn's kept verdict stays "risky" (a new record).
        shortcut: two commands judged at once both read the records before either refusal is
        kept - the word to stop may be said twice; hold a count in memory if that is seen."""
        if not (record and record.get("looked") and record["verdict"] == "risky"):
            return record
        row, total, capped = self._turn_refusals(ctx)
        reached = (
            row + 1 >= risk_judge.MOST_REFUSED_IN_A_ROW
            or total + 1 >= risk_judge.MOST_REFUSED_IN_A_TURN
        )
        return {**record, "verdict": "refuse", "capped": reached and not capped}

    def _risk_no_room(self: "AgentRunner", session, ctx: Ctx, picked, project) -> str:
        """Why the judge's model may not be asked now: the turn past its token limit, no room on
        its provider - an agent may bring either about (its own request spends), so its card;
        "" for none. (Full auto's judge itself is always asked: `_judges_now`.)"""
        limit = app_settings(session).turn_token_limit
        if limit and self._turn_spent(session, ctx.run_id)[0] > limit:
            return OVER_LIMIT
        provider = session.get_one(Provider, picked[0].provider_id)
        return (
            "" if self._has_room(session, provider, project) else NO_ROOM.format(name=provider.name)
        )

    def _judges_now(
        self: "AgentRunner",
        session,
        ctx: Ctx,
        conversation: Conversation,
    ) -> tuple[list[tuple[Ctx, str | None, str]], str]:
        """Full auto's judges to ask now, in order, each (as it is asked, its mode, its provider's
        id): the one `judge_pick` picks and after it `no_room.chain`'s. Or none, and why: no model
        (`NO_MODEL`), the turn past its token limit (`OVER_LIMIT`). No reading of a provider's room
        nor the month's budget holds it back (the owner's word, 10 Dec 2026): at a full window it
        spends as agents do."""
        would = would_run(session, find_role(session, LEAD), conversation)
        picked = judge_pick(session, would, self.providers, judge_chosen(session))
        if picked is None:
            return [], NO_MODEL
        limit = app_settings(session).turn_token_limit
        if limit and self._turn_spent(session, ctx.run_id)[0] > limit:
            return [], OVER_LIMIT
        models = no_room.chain(picked, judge_choices(session, would, self.providers))
        return [(*self._on(session, ctx, *one), one[0].provider_id) for one in models], ""

    async def _risk_asked(
        self: "AgentRunner",
        ctx: Ctx,
        command: str,
        cwd: str | None,
        seen: _Seen,
        key: tuple[str, ...] | None,
        record: dict,
        facts: list[tuple[str, str]],
        again: bool = False,
        listed: bool = False,
        harm: bool = True,
        held: dict | None = None,
        files: Sequence[risk_judge.Shown] = (),
    ) -> dict | None:
        """The judge asked (`_risk_asks`) - once a turn for a line with a key and the user's words
        as they are -, what it reads masked (`raw.hidden`), what KOLONİ found in its block
        (`facts`), a line longer than MOST_COMMAND_CHARS shown cut (its `cut` fact says so), and
        one longer than SHORT_CHARS, or a script than SHORT_PROGRAM_BYTES, where it is asked a
        second time (`_shorter`). Where no model can be asked
        (`NO_MODEL`) or the turn is past its token limit, it could not look - said once a turn in
        the chat: the line runs, "unasked" (`_unlooked`). Else the judges are asked one by one
        (`_judge_chain`): where every one was refused by its provider for want of room, the line
        runs as with the judge off (`_as_off`); where none gave a verdict for any other reason, it
        could not look. The record names the model that answered (and, one asked
        in place of the first, that one: `instead_of`). A "fine" runs nothing where the user's
        words, gathered again once it answered, are not those it was shown (`_words_still`) - it
        is asked once more of the words now (`again`), and where they changed again, not run
        (`WORDS_MOVED_RISK`); nor where the program it runs changed while it looked (`CHANGED`).
        A "fine" on a harm keeps what it named as it was on the disk as the judge was asked
        (`held`: `on_disk`, `leads_at`): the gate holds it to that as it runs
        (`command_runner._gate_open`). `listed`: a line judged only for the links git tracks,
        which runs where there is no judge model, as with the judge off."""
        by = await asyncio.to_thread(by_now, ctx, self._copy_of(ctx), seen.root, seen.cwd)
        with self._factory() as session:
            conversation = session.get_one(Conversation, ctx.cid)
            project = session.get_one(Project, conversation.project_id)
            said, digest, _leave = self._words_read(session, ctx, project)
            full = (*key, digest, by) if key else None  # (`by`: its branch may have changed)
            cache = self._risk_cache.setdefault(ctx.run_id, {})
            found = cache.get(full) if full else None
            if isinstance(found, dict):
                return found
            judges, why = self._judges_now(session, ctx, conversation)
            if why == NO_MODEL and listed:
                return None
            if why:
                return self._unlooked(ctx, record, why, asked=False)
        # (a harm's "fine" holds for what it named as it was BEFORE the judge was asked - the gate
        # holds it there; one pinned after the answer let a link made while it read run: K3)
        if harm and held is None:
            held, told = await asyncio.to_thread(_held, seen.root, command, cwd, ctx.root)
            facts = list(dict.fromkeys([*facts, *told]))
            record = {**record, **_facts_of(facts)}
        whole = _asked(said, command, risk_judge.MOST_COMMAND_CHARS, cwd, by, seen, facts, files)
        shorter, less = _shorter(said, command, cwd, by, seen, facts, files)
        got, failed, answered, refused = await self._judge_chain(ctx, judges, whole, shorter)
        short = answered.pop("shorter", False)
        record = {**record, **(_facts_of(less) if short else {})}
        if got is None and len(refused) == len(judges):
            return self._as_off(ctx, refused, record)
        record = {**record, **answered}
        if got is None:
            return self._unlooked(ctx, record, failed)
        if got["verdict"] == "fine" and not self._words_still(ctx, digest):
            if again:
                return {**record, **not_run(WORDS_MOVED_RISK, RUN_AGAIN)}
            facts = [one for one in facts if one[0] != "made"]  # (written before their new word)
            return await self._risk_asked(
                ctx, command, cwd, seen, key, record, facts, True, listed, harm, held, files
            )
        # ("looked": the model's own verdict on the line as it is)
        record = {**record, **got, "why": raw.hidden(got["why"]), "looked": True}
        if await asyncio.to_thread(self._risk_moved, command, seen):
            return {**record, **not_run(CHANGED, RUN_AGAIN)}
        if got["verdict"] == "fine" and held is not None:
            record |= held
        # (a "fine" on a harm is never kept for the turn: what the turn did since changes it -
        # `rm -rf build` fine once is not after the agent filled `build`; nor is a verdict on the
        # shorter text: asked anew, the judge may read the whole)
        if full and not short and not ("on_disk" in record and got["verdict"] == "fine"):
            cache[full] = record
        return record

    @staticmethod
    def _risk_moved(command: str, seen: _Seen) -> bool:
        """Whether what the line runs changed while the judge looked: the file it runs, found anew
        (`_named_file`: a link or a junction set elsewhere meanwhile, one made or taken away), is
        another, or its digest is; or a file it deletes as an agent's own (`made`) was written to,
        or its folder holds one more; or a file it was shown (`files`) is not as it was shown, or
        no longer the one its part runs.
        Not for a line whose folder is no fact: nothing was found."""
        if seen.cwd is None:
            return False
        if seen.made and not made_here.stand(seen.root, seen.made):
            return True
        names = made_here.deleted(command, seen.cwd, seen.root) if seen.made else []
        if names and set(made_here.files_in(seen.root, names) or ()) != set(seen.made):
            return True
        now = [path for _part, path, _may in _line_files(seen.root, command, seen.cwd)]
        if any(path not in now or _digest(path) != digest for path, digest in seen.files):
            return True
        path, _exact = _named_file(seen.root, command, seen.cwd)
        return path != seen.path or path is not None and _digest(path) != seen.digest

    async def _risk_asks(
        self: "AgentRunner",
        ctx: Ctx,
        asking: Ctx,
        mode: str | None,
        asked: str,
        room: dict | None = None,
    ) -> tuple[dict | None, str]:
        """The judge's one request (`_judge_once`, `room` with it): its word
        (`risk_judge.verdict`), or None and why - it timed out, failed or said nothing that can be
        read. Stop goes on as Stop."""
        said, failed = await self._judge_once(ctx, asking, mode, asked, room)
        got = risk_judge.verdict(said) if said is not None else None
        return got, failed or ("" if got else UNREAD)

    async def _judge_once(
        self: "AgentRunner",
        ctx: Ctx,
        asking: Ctx,
        mode: str | None,
        asked: str,
        room: dict | None = None,
    ) -> tuple[str | None, str]:
        """One request of a judge of KOLONİ's - Full auto's -, with no tools, in the turn's usage
        (`_own_request`), bounded (`API_SECONDS`, a CLI's `CLI_SECONDS`): what it said, its thinking
        taken off, or None and why - it timed out (`LATE`) or failed (`FAILED`). Stop goes on as
        Stop. Into `room`: where its provider refused this very request for want of room
        (`no_room.refused_for_room`: the client's own class of that answer), "refused" - the reset
        it named (None: none); where it said to ask again in a moment (`ModelUnavailable.retry_in`),
        "retry_in" - its seconds; where it is the request's size it refused (`no_room.too_large`),
        "refused" and "too_large"."""
        try:
            try:
                limit = risk_judge.API_SECONDS if mode is None else risk_judge.CLI_SECONDS
                async with asyncio.timeout(limit):
                    said, answer = await ask_once(
                        asking.model, asking.model_name or "", [{"role": "user", "content": asked}]
                    )
            except BaseException:
                self._own_request(ctx, asking, mode, None)  # sent, and not heard out
                raise
            self._own_request(ctx, asking, mode, answer)
        except asyncio.CancelledError:
            raise
        except TimeoutError:
            return None, LATE
        except Exception as exc:
            refused, resets = no_room.refused_for_room(exc)
            if room is not None and no_room.too_large(exc):  # (whatever wait it names)
                room.update(refused=None, too_large=True)
            elif room is not None and refused:
                room["refused"] = resets
            elif room is not None and (wait := getattr(exc, "retry_in", None)) is not None:
                room["retry_in"] = wait
            log.warning("run %s: a judge of KOLONİ's was not answered", ctx.run_id, exc_info=True)
            return None, FAILED
        return _answer(said), ""
