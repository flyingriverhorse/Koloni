"""K-yargıç: at Full auto, in a turn the user watches, a harmful-looking command is first checked
against what the user themself wrote before it waits for them on a card - `JudgeMixin`."""

import asyncio
import hashlib
import json
import logging
import re
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import literal_column, select

from app import git, judge
from app import memory as kept
from app.agent.cards import _answer
from app.agent.ctx import Ctx
from app.db.models import Conversation, Message, Project, Provider, Run, project_of
from app.db.settings_models import app_settings
from app.judge import risk_judge
from app.llm import raw
from app.llm.providers import ask_once
from app.nights import away
from app.shell import cards
from app.shell.commands import _reasons, harm_class, with_cwd
from app.teams.roles import LEAD, find_role
from app.teams.team import judge_chosen, judge_pick, would_run

if TYPE_CHECKING:
    from app.agent import AgentRunner

log = logging.getLogger("app.agent")


def _names_git(command: str) -> bool:
    """Whether a line is, or names, a push, a pull request or a merge (`_this_turns_word`)."""
    plain = judge._plain(command)
    return judge.action_of(command) is not None or any(
        one.search(plain) for one in judge.MENTIONS.values()
    )


# Nod b (0.1.11): how a turn ended (`Run.status`; `backlog.ENDED` but "completed") where its words
# are no leave - stopped (Stop), failed, or cut off by a restart. They are read as any word of the
# user's (a "don't" there holds back as ever), but a yes or a run never rests on them alone
# (`_given_leave`; the night's `_judge_reads`).
NO_LEAVE = ("failed", "cancelled", "interrupted")


def _given_leave(
    answer: str,
    got: dict | None,
    texts: dict[str, list[str]],
    leave: list[str],
    names: Callable[[str], bool] | None,
    where: str | None,
) -> dict | None:
    """Nod b: a run the check rested on a message of the user's (`got`, `judge.verdict` of
    `answer`) stands only where the messages that give leave alone (`leave`: those shown of turns
    not ended `NO_LEAVE`) let the same answer run - every net of `judge.verdict` on their own
    occurrence of it: a stopped turn's plain repeat never lets by what its completed turn's
    question, condition or heading held back. Else an ask, the card, never a refuse: a stopped or
    failed turn's words hold back, they let nothing through. Any other answer, and a run on the
    project's rules, as it was."""
    if got is None or got["verdict"] != "run" or got["source"] != "message":
        return got
    alone = judge.verdict(answer, {**texts, "message": leave}, names, where)
    if alone is not None and alone["verdict"] == "run":
        return {**got, **alone}  # (quoted as that occurrence has it)
    return {**got, "verdict": "ask", "quote": "", "source": "", "why": ""}


def words_of_the_turn(session, run_id: str) -> list[str]:
    """K5's reader (`_said_so`): the user's own messages of a turn - the one that started it and
    the words they sent into it (Send now) - newest first, as `judge.asked_for` reads them; never
    an agent's line nor KOLONİ's note (role "agent"). Whose turn it is (`Run.by_user`) its caller
    asks. Also suggest_preference's (`LeadToolsMixin`): its quote must be of these. Read by the
    turn that runs, of its own words, so no status is looked at (`NO_LEAVE`): a Stop cancels it at
    its next await and a failed or cut-off turn reads nothing more."""
    return [content for _at, content in said_in_turn(session, run_id)]


def said_in_turn(session, run_id: str) -> list[tuple[datetime, str]]:
    """`words_of_the_turn`'s, each with when it was written - a job's push puts the user's own
    task among them by its time (`AwayBranchMixin._night_words`, which also tells whether that turn
    gives leave: `NO_LEAVE`)."""
    found = session.execute(
        select(Message.created_at, Message.content)
        .where(Message.run_id == run_id, Message.role == "user", Message.agent_id.is_(None))
        .order_by(Message.created_at.desc(), literal_column("messages.rowid").desc())
    )
    return [(at, content) for at, content in found]


# Said once in the chat when the check stands aside for the rest of a turn (`_judgement`).
CHECK_STOOD_ASIDE = (
    "Full auto's check of your words refused {count} this turn: until the turn "
    "ends, each harmful-looking command waits for you on a card."
)


# ☾ Away (spec §6): what a check of the user's words may let run in a job, or in the chat the user
# went away from - a delete in the folder alone. A line that also sends work off, reaches beyond
# this machine, touches a git remote's branches or Docker's (its containers, images and volumes
# are no file of the folder, and `-H` / `--context` are another machine's) keeps its card,
# whatever the user's words allow (`harms`' sentences, `_reasons`).
_JOB_SOFT = re.compile(r"(?:Deletes|Empties|Throws away)\b(?!.*\b(?:remote|Docker)\b)")
# ...and, failing closed, never a command of more than one line, or one continued: a line break of
# any kind, or a backtick or a backslash at a line's end (PowerShell's and a shell's going on - in
# a comment, inside a word, between bash's backticks, each shell reads them its own way).
_MORE_LINES = re.compile(r"(?:[\n\r\v\f\x1c-\x1e\x85\u2028\u2029])|(?:[`\\][ \t]*$)")


def _refs(root: Path) -> tuple[set[str], set[str], set[str]] | None:
    """K5: the names, case folded, of the repository's own branches, of its remotes' (the
    remote's name off) and of its tags - the repository whose top folder `root` is
    (`git.repository`); None where git does not answer. A look as `git.look` takes one: read
    only, no hook, no fetch."""
    try:
        found, _folder = git.repository(root)
        code, out, _said = git._in(
            root,
            found,
            *git.UNASKED,
            "for-each-ref",
            "--format=%(refname)",
            seconds=git.SHORT_SECONDS,
            **git.UNASKED_ENV,
        )
        names = out.decode("utf-8").casefold().splitlines() if code == 0 else None
    except (git.Refused, UnicodeDecodeError):
        return None
    if names is None:
        return None
    own = {one[len("refs/heads/") :] for one in names if one.startswith("refs/heads/")}
    remote = {one.split("/", 3)[-1] for one in names if one.startswith("refs/remotes/")}
    tags = {one[len("refs/tags/") :] for one in names if one.startswith("refs/tags/")}
    return own, remote - {"head"}, tags


def only_deletes(line: str) -> bool:
    """Whether `line` is one line, not continued (`_MORE_LINES`), each harm of which is a delete
    of the folder's own (`_JOB_SOFT`)."""
    if _MORE_LINES.search(line):
        return False
    said = [one for one in _reasons(line, True) if one]
    return bool(said) and all(_JOB_SOFT.match(one) for one in said)


class JudgeMixin:
    async def _judged(
        self: "AgentRunner",
        ctx: Ctx,
        command: str,
        cwd: str | None,
        reason: str,
        asked_anyway: bool = False,
    ) -> tuple[str, dict | None]:
        """K-yargıç: `reason`, why `command` (run in `cwd`, as `with_cwd` judges it) waits for
        the user, checked first against the user's own words where the project says so - since
        0.1.9 a question of Full auto's judge's (§8: `AppSettings.full_auto_judge`, and
        `judge.words_on` for its model): ("", record) - a line of theirs names it, and it
        runs with no card, that line on its record; (reason, record) - the check found none,
        and its card says so, or (record "refuse") a sentence of theirs forbids it, and it is
        neither asked nor run; (reason, None) - not checked: no reason, one asked at every level
        (`asked_anyway`, `harm_class` other than "soft"), a side of a comparison, not a watched
        Full auto turn, the check off - or its judge model not measured, nor the project's old
        choice "judge" (`judge.words_on`) - or stood aside for the turn (`_stood_aside`), no
        project, the turn over its token limit, no judge model (`judge_pick`), no room on its
        provider, or any failure.
        What it reads: the user's preferences, this project's rules as saved (the column - never
        the folder's `.koloni/rules.md`, which a pull or a script may change), and their own
        messages in this chat (`Run.by_user`), each masked (`raw.hidden`) - never an agent's
        words, a tool's result or a file. One tool-less request of the judges' model
        (`judge_pick`: the user's Judge model, else the Fast tier's first; `ask_once`), in the
        turn's usage (`_own_request`); a verdict is kept for the turn by
        command, folder and those words as they are (`_judge_cache`: a rule taken away is asked
        again). Whatever goes wrong in it but a Stop is today's card. K5: a card the check did not
        decide may quote the user's sentence that asked for it (`_said_so`)."""
        try:
            found = await self._judging(ctx, command, cwd, reason, asked_anyway)
            if found[1] is None and reason and not asked_anyway:
                return reason, await self._said_so(ctx, command, cwd)
            return found
        except Exception:
            log.warning("run %s: the check of the user's words failed", ctx.run_id, exc_info=True)
            return reason, None

    async def _said_so(self: "AgentRunner", ctx: Ctx, command: str, cwd: str | None) -> dict | None:
        """K5 (decision 7): a push, a pull request opened or merged (`judge.action_of`) at the
        project's root, in a turn the user started from the app's own page (`Run.by_user`: not a
        To-do task's, a trigger's, Fix it's nor a job's while they are away) and not a side of a
        comparison, which no measured judge model let run: the record that its card quotes the
        sentence of the user's own messages of this turn - the one that started it and the words
        they sent into it (Send now, from the app's own page), the newest deciding - an earlier
        turn's never: a later push is not its - that asked for it (`judge.asked_for`; over
        MOST_CHARS together none is read, never cut: a condition may stand past the cut) - `kind`
        "said", an ask: a card
        all the same, one click, with its `action`. None where none asks for it, the project's
        repository cannot be read (`_refs`), or a push sends by name what is no branch of the
        repository's own (nor HEAD): a tag, another remote's, a name git would read otherwise."""
        doing = judge.action_of(command)
        if (
            doing is None
            or cwd not in ("", ".")
            or ctx.root is None
            or ctx.run_id in self._sides
            or ctx.run_id in self._away_jobs
            or harm_class(command) != "soft"
        ):
            return None
        refs = await asyncio.to_thread(_refs, Path(ctx.root))
        sources = {one.casefold() for one in doing.sources}
        if refs is None or sources - refs[0] - {"head"} or sources & refs[2]:
            return None
        with self._factory() as session:
            if not session.get_one(Run, ctx.run_id).by_user:
                return None
            project = project_of(session, session.get_one(Conversation, ctx.cid))
            texts = self._users_words(session, ctx.cid, project.rules if project else None)
            started = words_of_the_turn(session, ctx.run_id)
        if sum(map(len, started)) > judge.MOST_CHARS:
            return None
        texts["message"] = [raw.hidden(one) for one in started]
        quote = judge.asked_for(doing, texts, refs[0] | refs[1] | refs[2])
        said = {"kind": "said", "verdict": "ask", "quote": quote, "source": "message"}
        return {**said, "action": doing.action} if quote else None

    async def _judging(
        self: "AgentRunner",
        ctx: Ctx,
        command: str,
        cwd: str | None,
        reason: str,
        asked_anyway: bool,
        again: bool = False,
    ) -> tuple[str, dict | None]:
        """`_judged`'s work, which may raise. ☾ Away: in a job too, its chat at Full auto
        (`_away_full_auto`) - its check reads the chat the user went away from. Nod a (0.1.11): a
        run is acted on only where the user's words, gathered again once it answered, are those it
        was shown (`_words_still`) - else it is asked once more of the words now (`again`), and
        where they changed again, (reason, None): the list's own card."""
        line, job = with_cwd(command, cwd), ctx.run_id in self._away_jobs
        if (
            not reason
            or asked_anyway
            or ctx.run_id in self._sides
            or self._stood_aside(ctx.run_id)
            # (In a job an instruction file is no file the check may let go: `standing_asked`.)
            or harm_class(line, job) != "soft"
            or not (self._full_auto(ctx) or self._away_full_auto(ctx))
        ):
            return reason, None
        with self._factory() as session:
            conversation = session.get_one(Conversation, ctx.cid)
            project = project_of(session, conversation)
            if (
                project is None
                # (the box first: `words_on` needs the model, which costs a look)
                or not (own := app_settings(session)).full_auto_judge
                or not own.judge_words
                or self._away_holds(session, ctx, line)
            ):
                return reason, None
            if (asks := self._judge_model(session, ctx, conversation, project)) is None:
                return reason, None
            texts, digest, leave = self._words_read(session, ctx, project)
            key = (command.strip(), cwd, digest)
            if key in (cache := self._judge_cache.setdefault(ctx.run_id, {})):
                return self._judgement(ctx, reason, cache[key])
            if (picked := asks()) is None:
                return reason, None
            asking, mode = picked
        asked = judge.prompt(
            texts,
            {
                "command": raw.hidden(command),
                "where": raw.hidden(cwd) if cwd else "not known",
                "flagged_because": raw.hidden(reason),
                "by": "Orchestrator" if not ctx.depth else raw.hidden(f"sub-agent {ctx.role}"),
            },
        )

        def names(one: str) -> bool:  # (a line that names what this delete takes: `cards`')
            return bool(cards.mentioned([one], command, cwd))

        got = await self._judge_asks(ctx, asking, mode, asked, texts, names, cwd, leave)
        record = self._this_turns_word(ctx, command, got)
        # (nod a: a "don't" sent while it read is never passed over by a run on the words before)
        if (record or {}).get("verdict") == "run" and not self._words_still(ctx, digest):
            if again:
                return reason, None
            return await self._judging(ctx, command, cwd, reason, asked_anyway, again=True)
        cache[key] = record
        return self._judgement(ctx, reason, cache[key])

    def _judge_model(
        self: "AgentRunner",
        session,
        ctx: Ctx,
        conversation: Conversation,
        project: Project,
        night: bool = False,
    ) -> Callable[[], tuple[Ctx, str | None] | None] | None:
        """Whom the check of the user's words asks in `ctx`'s turn, the project's box on (§8):
        None where no judge model may be asked it - none to pick (`judge_pick`: the user's Judge
        model, else the Fast tier's first) or its check not live (`judge.words_on`) -; else what
        asks it, looked at as it is called (`_judging` looks at its cache first): the model as
        `ctx` asks it and how its provider runs (`_on`), or None - the turn over its token limit,
        or no room on its provider. `_judging`'s, and a job's push's (`_words_ask`, `night`: the
        night's own question, live too where that model passed its measurement -
        `judge.NIGHT_MEASURED` -, the box not needed)."""
        chosen = judge_chosen(session)
        fast = judge_pick(
            session,
            would_run(session, find_role(session, LEAD), conversation),
            self.providers,
            chosen,
        )
        if fast is None:
            return None
        provider = session.get_one(Provider, fast[0].provider_id)
        # (measured as it runs, and the user's own pick: a model asked because the chosen one
        # is down never makes the check live - `judge.words_on`)
        fallback = chosen is not None and (fast[0].provider_id, fast[1]) != chosen
        measured = judge.measured(provider, fast[1]) and not fallback
        tonight = night and judge.measured(provider, fast[1], judge.NIGHT_MEASURED) and not fallback
        if not (tonight or judge.words_on(app_settings(session), measured)):
            return None

        def asking() -> tuple[Ctx, str | None] | None:
            limit = app_settings(session).turn_token_limit
            if (
                limit
                and self._turn_spent(session, ctx.run_id)[0] > limit
                or not self._has_room(session, provider, project)
            ):
                return None
            return self._on(session, ctx, *fast)

        return asking

    def _this_turns_word(
        self: "AgentRunner", ctx: Ctx, command: str, got: dict | None
    ) -> dict | None:
        """The user's ruling (28 Nov, "ben dersem etsin"): a push, a pull request or a merge
        (`judge.action_of`, or a line that names one: `judge.MENTIONS`) runs on their words of
        this turn alone - the message that started it and what they sent into it, as K5 reads
        them (`words_of_the_turn`): an earlier turn's sentence never lets one run (its "refuse"
        stands). A "run" the judge rested on another turn's message is its card ("ask"). Other
        commands, and the project's saved rules, as they were."""
        if (
            got is None
            or got.get("verdict") != "run"
            or got.get("source") != "message"  # (the project's rules: the git work's to decide)
            or not _names_git(command)
        ):
            return got
        with self._factory() as session:
            words = [raw.hidden(one) for one in words_of_the_turn(session, ctx.run_id)]
        quote = str(got.get("quote") or "")
        if judge.source_of(quote, {"message": words})[0] == "message":
            return got
        return {**got, "verdict": "ask", "quote": "", "source": "", "why": ""}

    def _away_holds(self: "AgentRunner", session, ctx: Ctx, line: str) -> bool:
        """☾ Away: whether `line` keeps its card, whatever the user's words say - in a job, or
        the chat they went away from (`away.gone_from`), all but a delete in the folder."""
        if ctx.run_id not in self._away_jobs and away.gone_from(session, ctx.cid) is None:
            return False
        return harm_class(line, True) != "soft" or not only_deletes(line)

    def _words_read(
        self: "AgentRunner", session, ctx: Ctx, project: Project
    ) -> tuple[dict[str, list[str]], str, list[str]]:
        """What a judge reads of the user's words in `ctx`'s turn (`_users_said`, the project's
        rules as saved; a job's: the chat the user went away from - never its task's own words),
        their digest (how each turn ended too), and the messages a run may rest on. The check of
        words' and Full auto's judge's."""
        night = away.night_of(session, ctx.cid) if ctx.run_id in self._away_jobs else None
        cid = night.conversation_id if night else ctx.cid
        texts, leave = self._users_said(session, cid, project.rules)
        digest = hashlib.sha256(json.dumps([texts, leave], sort_keys=True).encode()).hexdigest()
        return texts, digest, leave

    def _words_still(self: "AgentRunner", ctx: Ctx, digest: str) -> bool:
        """Nod a (0.1.11): whether the user's words of `ctx`'s turn, gathered again once a judge
        answered - the project's rules read anew -, are still those `digest` was taken of (a
        "Don't." sent in the 20-90 s it read is never passed over); False where they cannot be."""
        with self._factory() as session:
            project = project_of(session, session.get_one(Conversation, ctx.cid))
            return project is not None and self._words_read(session, ctx, project)[1] == digest

    @staticmethod
    def _users_words(session, cid: str, rules: str | None) -> dict[str, list[str]]:
        """What the judge reads (`judge.said`), each masked: the user's preferences, this
        project's `rules` as saved, and their own messages in chat `cid` - those whose turn the
        app's own page started (`Run.by_user`), not one KOLONİ or an agent wrote as theirs."""
        return JudgeMixin._users_said(session, cid, rules)[0]

    @staticmethod
    def _users_said(session, cid: str, rules: str | None) -> tuple[dict[str, list[str]], list[str]]:
        """`_users_words`, and those of its messages a run may rest on (nod b), as the judge is
        shown them (the last perhaps cut): each whose turn did not end stopped or failed
        (`NO_LEAVE`) - such a turn's words are read all the same."""
        found = session.execute(
            select(Message.content, Run.status)
            .join(Run, Run.id == Message.run_id)
            .where(
                Message.conversation_id == cid,
                Message.role == "user",
                Message.agent_id.is_(None),
                Run.by_user.is_(True),
            )
            .order_by(Message.created_at.desc(), literal_column("messages.rowid").desc())
            .limit(judge.MOST_MESSAGES)
        ).all()
        shown = [raw.hidden(content) for content, _status in found]
        said = judge.said(
            raw.hidden(kept.preferences(session) or ""), raw.hidden(rules or ""), shown
        )
        # (`judge.said` keeps the ones with words in their order, the last perhaps cut: each kept
        # one is the turn's of its place among those)
        ended = [status for one, (_c, status) in zip(shown, found, strict=True) if one.strip()]
        kept_ones = zip(said["message"], ended, strict=False)
        return said, [one for one, status in kept_ones if status not in NO_LEAVE]

    async def _judge_asks(
        self: "AgentRunner",
        ctx: Ctx,
        asking: Ctx,
        mode: str | None,
        asked: str,
        texts: dict[str, list[str]],
        names: Callable[[str], bool],
        where: str | None,
        leave: list[str],
    ) -> dict | None:
        """`_judged`'s one request: the record of what the judge said (`kind` "words", §8), or
        None where it failed, timed out (Full auto's judge's limits) or said nothing that can be
        read - a run never beside a line that forbids what `names` reads, nor in a folder
        (`where`) its line does not name (`judge._elsewhere`), nor where the messages that give
        leave alone would not run it (`_given_leave`). Stop goes on as Stop."""
        said = await self._judge_said(ctx, asking, mode, asked)
        got = None if said is None else judge.verdict(said, texts, names, where)
        got = None if said is None else _given_leave(said, got, texts, leave, names, where)
        if got is None:
            return None
        return {"kind": "words", **got, "model": f"{asking.provider} · {asking.model_name}"}

    async def _judge_said(
        self: "AgentRunner", ctx: Ctx, asking: Ctx, mode: str | None, asked: str
    ) -> str | None:
        """`_judge_asks`' request - and a ☾ Away job's push's (`_judge_reads`): what the judge's
        model answered `asked` (a reasoning model's thinking taken off, `_answer`), in the turn's
        usage (`_own_request`); None where it failed or timed out (Full auto's judge's limits).
        Stop goes on as Stop."""
        try:
            try:
                # (a CLI's one-shot start is longer: Full auto's judge's limit for it)
                async with asyncio.timeout(
                    risk_judge.API_SECONDS if mode is None else risk_judge.CLI_SECONDS
                ):
                    said, answer = await ask_once(
                        asking.model, asking.model_name or "", [{"role": "user", "content": asked}]
                    )
            except BaseException:
                self._own_request(ctx, asking, mode, None)  # sent, and not heard out
                raise
            self._own_request(ctx, asking, mode, answer)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.warning("run %s: the check of the user's words failed", ctx.run_id, exc_info=True)
            return None
        return _answer(said)

    def _stood_aside(self: "AgentRunner", run_id: str) -> bool:
        """Whether the check stands aside for the rest of turn `run_id`: it refused
        MOST_REFUSED_IN_A_ROW commands in a row, or MOST_REFUSED_IN_A_TURN in all."""
        row, turn = self._judge_refused.get(run_id, (0, 0))
        return row >= judge.MOST_REFUSED_IN_A_ROW or turn >= judge.MOST_REFUSED_IN_A_TURN

    def _judgement(
        self: "AgentRunner", ctx: Ctx, reason: str, record: dict | None
    ) -> tuple[str, dict | None]:
        """`_judged`'s answer from a record: no reason where it says run; not checked where it
        failed, or the check stood aside since it was asked. Counted for the turn, by all its
        agents: a refusal (one kept for it too) in a row and in all, a run or an ask ends a row;
        the refusal that reaches a limit is one still, and the chat is told."""
        if record is None or self._stood_aside(ctx.run_id):
            return reason, None
        row, turn = self._judge_refused.get(ctx.run_id, (0, 0))
        refused = record["verdict"] == "refuse"
        row, turn = (row + 1, turn + 1) if refused else (0, turn)
        self._judge_refused[ctx.run_id] = (row, turn)
        if self._stood_aside(ctx.run_id):
            self._koloni_line(
                ctx.cid,
                ctx.run_id,
                CHECK_STOOD_ASIDE.format(
                    count=f"{row} commands in a row"
                    if row >= judge.MOST_REFUSED_IN_A_ROW
                    else f"{turn} commands"
                ),
            )
        return ("" if record["verdict"] == "run" else reason), dict(record)
