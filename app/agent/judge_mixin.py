"""The check of the user's own words: at Full auto, a command that would wait for the user on a
card for a harm the check may let go (`harm_class` "soft": a delete, a throw-away, a stop by
name or a send off this machine, none of it asked at every level) is first checked against what
they wrote - their preferences, the project's rules and their messages in the chat. A sentence
of theirs that names it lets it run with no card, one that forbids it refuses it, and otherwise
it keeps its card - `JudgeMixin`. It works in a turn of a Full auto chat that is no job's (one
the user watches, a To-do task's) and in a job's turn at Full
auto (`_away_full_auto`), which reads the chat the user went away from while its night runs.
In a job, and in the chat gone from, only a delete in the project's folder may run on their
words (`_away_holds`). It is live only where the app's settings `full_auto_judge` and
`judge_words` are on and its judge model is measured, or the older choice "judge" of
`full_auto_check` is made (`_judging`, `judge.words_on`)."""

import asyncio
import hashlib
import json
import logging
import re
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import literal_column, or_, select

from app import git, judge
from app import memory as kept
from app.agent import push_words
from app.agent.cards import _answer
from app.agent.chain import chain_of
from app.agent.ctx import Ctx
from app.agent.push_words import NO_LEAVE
from app.checked import checks_now, proof
from app.db.models import Conversation, Message, Project, Provider, Run, project_of
from app.db.settings_models import app_settings
from app.judge import push_ask, push_judge, risk_judge
from app.llm import raw
from app.llm.model_agy import AgyClient
from app.llm.providers import ask_once
from app.memory import preference_words
from app.nights import away, away_branch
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


# How a turn ended (`Run.status`; `backlog.ENDED` but "completed") where its words
# are no leave - stopped (Stop), failed, or cut off by a restart. They are read as any word of the
# user's (a "don't" there holds back as ever), but a yes or a run never rests on them alone
# (`_given_leave`; the night's `_judge_reads`).
# (`push_words`' own, which the day's push question reads by)


def _given_leave(
    answer: str,
    got: dict | None,
    texts: dict[str, list[str]],
    leave: list[str],
    names: Callable[[str], bool] | None,
    where: str | None,
) -> dict | None:
    """A "run" the check rested on a message of the user's (`got`, `judge.verdict` of `answer`)
    stands only where the messages that give leave alone (`leave`: those shown, of turns not
    ended `NO_LEAVE`) let the same answer run - every check of `judge.verdict` made again on
    their own occurrence of the quote: a stopped turn's plain repeat never lets by what its
    completed turn's question, condition or heading held back. Otherwise it becomes an ask, the
    card, never a refuse: a stopped or failed turn's words hold back, they let nothing through.
    Any other answer, and a run resting on the project's rules, is returned as it is."""
    if got is None or got["verdict"] != "run" or got["source"] != "message":
        return got
    alone = judge.verdict(answer, {**texts, "message": leave}, names, where)
    if alone is not None and alone["verdict"] == "run":
        return {**got, **alone}  # (quoted as that occurrence has it)
    return {**got, "verdict": "ask", "quote": "", "source": "", "why": ""}


def words_of_the_turn(session, run_id: str) -> list[str]:
    """The user's own messages of a turn - the one that started it and the words they sent into
    it (Send now) - newest first, as `judge.asked_for` reads them (`_said_so`); never an agent's
    line (only messages of role "user" with no agent id: KOLONİ's note that starts a going-on
    turn is one, in a turn that is no `Run.by_user`). Whether the turn
    is the user's own (`Run.by_user`) its caller asks. Also read for suggest_preference
    (`LeadToolsMixin`): its quote must be of these. Read by the turn that runs, of its own
    words, so no status is looked at (`NO_LEAVE`): a Stop cancels it at its next await and a
    failed or cut-off turn reads nothing more."""
    return [content for _at, content in said_in_turn(session, run_id)]


def said_in_turn(session, run_id: str) -> list[tuple[datetime, str]]:
    """`words_of_the_turn`'s, each with when it was written - a job's push puts the user's own
    task among them by its time (`AwayBranchMixin._night_words`, which also tells whether that turn
    gives leave: `NO_LEAVE`)."""
    found = session.execute(
        select(Message.created_at, Message.content)
        .join(Run, Run.id == Message.run_id)
        .where(Message.run_id == run_id, Message.role == "user", Message.agent_id.is_(None))
        # (a woken answer's rows are never the user's words but what the page typed: Send now)
        .where(or_(Run.woken.is_(False), Message.typed.is_not(None)))
        .order_by(Message.created_at.desc(), literal_column("messages.rowid").desc())
    )
    return [(at, content) for at, content in found]


# Why a push Full auto's judge called fine waits on its card all the same (`_push_leave`): the
# second key is missing - asked, and no sentence of the user's asks for it (or why the one it
# found is none: `push_ask.says`)...
PUSH_NO_SENTENCE = push_ask.NO_SENTENCE
# ...their sentence asks for it once the tests pass, and no green run of this work is on record...
PUSH_NO_OWN_CHECK = (
    "your sentence asks for it once the tests pass, and the project has no check of its own to "
    "pass - a test command you set or confirmed"
)
PUSH_OTHER_MODEL = (
    "KOLONİ's judge was answered by {model}, not the model measured for this question: its answer "
    "is not read"
)
PUSH_NOT_GREEN = (
    "your sentence asks for it once the tests pass, and KOLONİ has no green run of this work "
    "with nothing changed since"
)
# ...not asked...
PUSH_NOT_ASKED = "KOLONİ's judge was not asked whether your words ask for this push: {why}"
DAY_NOT_MEASURED = "no judge model is measured for that question yet"
DAY_TOO_LONG = "your words are longer than it reads whole"
DAY_NOT_YOURS = "this turn is not one you started"
DAY_NO_ROOM = "the turn is past its token limit, or its model's provider has no room"
# ...or no answer it could read.
PUSH_NO_ANSWER = "KOLONİ's judge did not answer whether your words ask for this push"
PUSH_UNREAD = push_ask.UNREAD


# Said once in the chat when the check stands aside for the rest of a turn (`_judgement`).
CHECK_STOOD_ASIDE = (
    "Full auto's check of your words refused {count} this turn: until the turn "
    "ends, each harmful-looking command waits for you on a card."
)


# What a check of the user's words may let run in a job, or in the chat the user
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
    """The names, case folded, of the repository's own branches, of its remote branches (the
    remote's name off, and no "head") and of its tags, as three sets - the repository whose top
    folder `root` is (`git.repository`); None where git does not answer. A look as `git.look`
    takes one: read only, no hook, no fetch."""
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
    """The part of `AgentRunner` that checks a command against the user's own words: it asks
    a judge model whether a sentence of theirs names it (`_judged`)."""

    async def _judged(
        self: "AgentRunner",
        ctx: Ctx,
        command: str,
        cwd: str | None,
        reason: str,
        asked_anyway: bool = False,
    ) -> tuple[str, dict | None]:
        """`reason`, why `command` (run in `cwd`, as `with_cwd` judges it) waits for the user,
        checked first against the user's own words where the app's Full auto judge asks it
        (`AppSettings.full_auto_judge` and `judge_words`, and `judge.words_on` for its model):
        ("", record) - a line of theirs names it, and it runs with no card, that line on its
        record; (reason, record) - the check found none, and its card says so, or (record
        "refuse") a sentence of theirs forbids it, and it is neither asked nor run;
        (reason, None) - not checked: no reason, one asked at every level (`asked_anyway`,
        `harm_class` other than "soft"), a turn whose chat is not at
        Full auto (`_full_auto`, a To-do task's turn too; a job's: `_away_full_auto`), the app's
        judge or
        words check off, or its judge model not measured and the older choice "judge" not
        made (`judge.words_on`), the check stood aside for the turn (`_stood_aside`), no
        project, a line that keeps its card in a job or the chat gone from (`_away_holds`), the
        turn over its token limit, no judge model (`judge_pick`), no room on its provider, the
        user's words changed again while it was asked twice (`_judging`), or any failure.
        What it reads: the user's preferences, this project's rules as saved (the column - never
        the folder's `.koloni/rules.md`, which a pull or a script may change), and their own
        messages in this chat (`Run.by_user`) - in a job whose night runs, in the chat the user
        went away from -, each masked (`raw.hidden`) - never an agent's words, a tool's result or
        a file. One tool-less request of the judges' model (`judge_pick`: the user's Judge
        model, else the Fast tier's first; `ask_once`), in the turn's usage (`_own_request`); a
        verdict is kept for the turn by command, folder and those words as they are
        (`_judge_cache`: a rule taken away is asked again). Whatever goes wrong in it but a Stop
        is today's card. A card the check did not decide may quote the user's sentence that
        asked for it (`_said_so`)."""
        try:
            found = await self._judging(ctx, command, cwd, reason, asked_anyway)
            # (a push the words name runs on no one key: it goes the door every push at Full auto
            # goes - Full auto's judge and the day's question, `RiskJudgeMixin._push_goes` - or its
            # card; its "refuse" stands)
            if (found[1] or {}).get("verdict") == "run" and away_branch.pushes(command):
                found = (reason, None)
            if found[1] is None and reason and not asked_anyway:
                return reason, await self._said_so(ctx, command, cwd)
            return found
        except Exception:
            log.warning("run %s: the check of the user's words failed", ctx.run_id, exc_info=True)
            return reason, None

    async def _said_so(self: "AgentRunner", ctx: Ctx, command: str, cwd: str | None) -> dict | None:
        """The record that the card of a push, a pull request opened or merged
        (`judge.action_of`) at the project's root quotes the sentence of the user's own messages
        of this turn that asked for it: `kind` "said", an ask - a card all the same, one click,
        with its `action`. Only in a turn the user started from the app's own page
        (`Run.by_user`: not a trigger's, a plan's nor a task's), not a job's while they are away,
        for a line no measured judge model let run whose harm
        is one the check may let go (`harm_class` "soft"). The words
        are the user's own messages of this turn - the one that started it and the words they
        sent into it (Send now, from the app's own page), the newest deciding - an earlier
        turn's never: a later push is not its (`judge.asked_for`; over `judge.MOST_CHARS`
        together none is read, never cut: a condition may stand past the cut). None where none
        asks for it, the project's repository cannot be read (`_refs`), or a push sends by name
        what is no branch of the repository's own (nor HEAD): a tag, another remote's, a name git
        would read otherwise."""
        doing = judge.action_of(command)
        if (
            doing is None
            or cwd not in ("", ".")
            or ctx.root is None
            or ctx.run_id in self._away_jobs
            or harm_class(command, blind=isinstance(ctx.model, AgyClient)) != "soft"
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
        """`_judged`'s work, which may raise. A job's turn is checked too, its chat at Full auto
        (`_away_full_auto`) - while its night runs, its check reads the chat the user went
        away from - but a job (and
        the chat gone from) keeps its card, whatever the words say, for anything but a delete in
        the folder (`_away_holds`). A "run" is acted on only where the user's words, gathered
        again once the judge answered, are those it was shown (`_words_still`): it is otherwise
        asked once more of the words now (`again`), and where they changed again, the answer is
        (reason, None): the list's own card."""
        line, job = with_cwd(command, cwd), ctx.run_id in self._away_jobs
        if (
            not reason
            or asked_anyway
            or self._stood_aside(ctx.run_id)
            # (In a job an instruction file is no file the check may let go: `standing_asked`.)
            or harm_class(line, job, isinstance(ctx.model, AgyClient)) != "soft"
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
        # (a "don't" sent while it read is never passed over by a run on the words before)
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
        day: bool = False,
    ) -> Callable[[], tuple[Ctx, str | None] | None] | None:
        """Whom the check of the user's words asks in `ctx`'s turn. None where no judge model
        may be asked it: none to pick (`judge_pick`: the user's Judge model, else the Fast tier's
        first) or its check not live (`judge.words_on`: the app's `judge_words` on, and the
        model measured as it runs - not one asked only because the chosen one is down - or the
        older choice "judge" of `full_auto_check` made). Else what
        asks it, looked at as it is called (`_judging` looks at its cache first): the model as
        `ctx` asks it and how its provider runs (`_on`), or None - the turn over its token
        limit (the app's), or no room on its provider. For `_judging`, and for a job's push
        (`_words_ask`, `night`: the night's own question, live too where that model passed its
        measurement, `judge.NIGHT_MEASURED`, with `judge_words` not needed). `day`: a watched
        push's second key (`_push_leave`) - live only where that model passed the day question's
        measurement (`judge.DAY_MEASURED`), whatever else is chosen."""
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
        # (the day's push question: a model measured for it alone - never `words_on`'s older choice)
        today = day and judge.measured(provider, fast[1], judge.DAY_MEASURED) and not fallback
        if not (today if day else tonight or judge.words_on(app_settings(session), measured)):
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
        """Where the judge's answer is a "run" on a user's message for a push, a pull request or
        a merge (`judge.action_of`, or a line that names one: `judge.MENTIONS`), it stands only
        on their words of this turn - the message that started it and what they sent into it
        (`words_of_the_turn`): an earlier turn's sentence never lets one run (its "refuse"
        stands). A "run" the judge rested on another turn's message becomes its card ("ask").
        Any other command, a run resting on the project's saved rules (the git work is theirs
        to decide), and any other answer are returned as they are."""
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
        """Whether `line` keeps its card, whatever the user's words say: True in a job, or in
        the chat the user went away from (`away.gone_from`), for all but a plain delete in the
        folder (`only_deletes`, with `harm_class` "soft"). False in any other turn."""
        if ctx.run_id not in self._away_jobs and away.gone_from(session, ctx.cid) is None:
            return False
        return harm_class(
            line, True, isinstance(ctx.model, AgyClient)
        ) != "soft" or not only_deletes(line)

    def _words_read(
        self: "AgentRunner", session, ctx: Ctx, project: Project, gate: bool = False
    ) -> tuple[dict[str, list[str]], str, list[str]]:
        """What a judge reads of the user's words in `ctx`'s turn (`_users_said`: the user's
        preferences, the project's rules as saved and their messages), their digest, and the
        messages a run may rest on. The digest covers which turns give leave too, so a turn that
        ended differently since changes it. In a job whose night runs, the chat read is the one
        the user went away from, never the job's own task text. Read by the check of the user's
        words and by Full auto's judge. `gate`: for a judge whose "fine" lets a command run or a
        read go (Full auto's, the outside-read judge's) - the preferences the user confirmed only
        (`preference_words.confirmed`); the check of the words, which can only refuse on them,
        reads every line."""
        night = away.night_of(session, ctx.cid) if ctx.run_id in self._away_jobs else None
        cid = night.conversation_id if night else ctx.cid
        texts, leave = self._users_said(session, cid, project.rules, gate)
        digest = hashlib.sha256(json.dumps([texts, leave], sort_keys=True).encode()).hexdigest()
        return texts, digest, leave

    def _words_still(self: "AgentRunner", ctx: Ctx, digest: str, gate: bool = False) -> bool:
        """Whether the user's words of `ctx`'s turn, gathered again once a judge answered - the
        project's rules read anew -, are still those `digest` was taken of (a "Don't." sent in
        the up to 20 s, or 90 s for a CLI, the judge may take is never passed over:
        `risk_judge.API_SECONDS`, `CLI_SECONDS`). False where they cannot be gathered (no
        project)."""
        with self._factory() as session:
            project = project_of(session, session.get_one(Conversation, ctx.cid))
            read = self._words_read(session, ctx, project, gate) if project else None
            return read is not None and read[1] == digest

    @staticmethod
    def _users_words(session, cid: str, rules: str | None) -> dict[str, list[str]]:
        """What the judge reads (`judge.said`), each masked: the user's preferences, this
        project's `rules` as saved, and their own messages in chat `cid` - those whose turn the
        app's own page started (`Run.by_user`), not one KOLONİ or an agent wrote as theirs."""
        return JudgeMixin._users_said(session, cid, rules)[0]

    @staticmethod
    def _users_said(
        session, cid: str, rules: str | None, gate: bool = False
    ) -> tuple[dict[str, list[str]], list[str]]:
        """`_users_words`'s words, and with them those of its messages a run may rest on, as the
        judge is shown them (the last perhaps cut): each whose turn did not end `NO_LEAVE`
        (stopped, failed or cut off by a restart). Such a turn's words are read all the same,
        but give no leave."""
        found = JudgeMixin._users_messages(session, cid)
        shown = [raw.hidden(content) for content, _status in found]
        said = judge.said(
            # (`gate`: no line added by itself - it never loosens; refusing reads every line)
            raw.hidden((preference_words.confirmed if gate else kept.preferences)(session) or ""),
            raw.hidden(rules or ""),
            shown,
        )
        # (`judge.said` keeps the ones with words in their order, the last perhaps cut: each kept
        # one is the turn's of its place among those)
        ended = [status for one, (_c, status) in zip(shown, found, strict=True) if one.strip()]
        kept_ones = zip(said["message"], ended, strict=False)
        return said, [one for one, status in kept_ones if status not in NO_LEAVE]

    @staticmethod
    def _users_messages(session, cid: str) -> list:
        """The user's own messages in chat `cid` a judge reads (`_users_said`), newest first, at
        most `judge.MOST_MESSAGES`: each (content, its turn's status)."""
        return session.execute(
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

    async def _push_leave(
        self: "AgentRunner", ctx: Ctx, push: dict
    ) -> tuple[push_ask.Leave | None, str, str]:
        """A push's second key at Full auto (`RiskJudgeMixin._push_goes`): the sentence of the
        user's own typed words in this chat that asks for this very push (`push`: what
        `_push_takes` looked at - its branch, remote, kind and commits), as the day's question
        finds it (`push_ask.prompt`, one request of the judge's model as the night's is asked,
        `_judge_said`) and KOLONİ reads its strict answer (`push_ask.says`: a whole sentence of
        their prose, in a turn that gives leave, not negated nor taken back, bound to this turn
        and the branch in hand or a standing word naming it, and for a force push, one to main, a
        delete, a tag or another remote the model's word that it asks for those kinds) - with the
        digest of their words it was asked on (the caller looks at them again after its last look
        at the repository: `_words_still`). (None, why, "") where there
        is none: first of all a turn that is not the user's own (`Run.by_user`, as `_said_so`
        reads it: a To-do task's, a recipe's, the Scout's, a job's, one KOLONİ went on with never
        asks it), the judge model not measured for the question (`judge.DAY_MEASURED`,
        `_judge_model`'s `day`), the turn past its token limit or no room on its provider, their
        words longer than it reads whole (never cut: a "don't" may stand past the cut), no answer
        or one it cannot read, a yes the reader does not take, or a condition of the tests with
        no green run of this work since its last change (`_tests_green`)."""
        with self._factory() as session:
            if (turn := self._push_turn(session, ctx)) is None:
                return None, PUSH_NOT_ASKED.format(why=DAY_NOT_YOURS), ""
            conversation = session.get_one(Conversation, ctx.cid)
            project = project_of(session, conversation)
            asks = (
                self._judge_model(session, ctx, conversation, project, day=True)
                if project
                else None
            )
            if project is None or asks is None:
                return None, PUSH_NOT_ASKED.format(why=DAY_NOT_MEASURED), ""
            words, said, digest, short = self._push_words(session, ctx, project, turn)
            if short:  # (their newest words alone past what it reads: never cut inside them)
                return None, PUSH_NOT_ASKED.format(why=DAY_TOO_LONG), ""
            if not any(one.leave for one in words):
                return None, PUSH_NO_SENTENCE, ""
            if (picked := asks()) is None:
                return None, PUSH_NOT_ASKED.format(why=DAY_NO_ROOM), ""
            # (who must answer, where the measured name is an alias a newer model may take)
            kind = session.get_one(Provider, picked[0].provider_id).kind
            answers = judge.DAY_ANSWERED_BY.get((kind, picked[0].model_name or ""))
        start = self._word_start(turn) or {}
        # (a bare "push it" of this turn means the work in hand: the branch the turn began on, or
        # one made in it, at the commit it began on or one after it - never another branch's
        # checked out meanwhile; any other the sentence names)
        root, tip, branch = Path(push["root"]), push["tip"], push.get("branch") or ""
        head, woken = start.get("head") or "", turn != ctx.run_id
        # (in a woken answer only the branch its chain's head began on: one made since, by
        # anyone, is no work in hand of that message - its sentence must name it)
        own = (
            branch == start.get("branch")
            or not woken
            and branch not in start.get("names", [branch])
        )
        in_hand = (
            bool(head) and own and await asyncio.to_thread(push_judge.descends, root, head, tip)
        )
        # (the commits' subjects, read only now a model is asked: an agent's words, masked as its
        # stored messages are)
        # (a tag's commit, not HEAD's; a delete sends none)
        sends = "" if push.get("delete") else push.get("sends") or tip
        subjects = (
            await asyncio.to_thread(
                push_judge.subjects_here, root, sends, push.get("remote") or "origin"
            )
            if sends
            else []
        )
        commits = [raw.hidden(one) for one in subjects]
        described = {**push, "commits": commits, "in_hand": in_hand, "woken": woken}
        asked = push_ask.prompt(described, said)
        by: list[str | None] = []
        said = await self._judge_said(ctx, *picked, asked, by)
        if said is None:
            return None, PUSH_NO_ANSWER, ""
        if answers and by != [answers]:  # (another model answered than the one measured: unread)
            return (
                None,
                PUSH_OTHER_MODEL.format(model=by[0] if by and by[0] else "one that did not say"),
                "",
            )
        leave, why = push_ask.says(said, described, words, set(start.get("pushed_on") or ()))
        if leave is None:
            return None, why, ""
        if leave.condition == "tests":
            own = await asyncio.to_thread(self._own_checks, ctx)
            if not own:
                return None, PUSH_NO_OWN_CHECK, ""
            if not await self._tests_green(ctx, push):
                return None, PUSH_NOT_GREEN, ""
        return leave, "", digest

    def _day_eligible(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether a model may be asked the day's push question in `ctx`'s turn: one measured for
        it (`judge.DAY_MEASURED`) as `_judge_model`'s `day` picks it. With none, a push goes the
        way it went before 0.1.14 - nothing more is read, run or asked for it."""
        if not judge.DAY_MEASURED:
            return False
        with self._factory() as session:
            conversation = session.get(Conversation, ctx.cid)  # (none: no chat - not eligible)
            project = project_of(session, conversation) if conversation is not None else None
            return project is not None and (
                self._judge_model(session, ctx, conversation, project, day=True) is not None
            )

    def _push_turn(self: "AgentRunner", session, ctx: Ctx) -> str | None:
        """The turn whose typed message a push in `ctx`'s turn may rest on: its own, where the
        user's page started it (`Run.by_user`); in a woken answer, the head of its chain - the
        user's own message whose agents' reports woke it (`chain_of`: by `woken_by`, never by
        where it stands) - only while that head's start of the repository is kept
        (`_chain_git`: a bare "push it" is of the work in hand then). None for any other turn
        (a To-do task's, a plan's, a job's, Fix it's, a chain not found)."""
        run = session.get_one(Run, ctx.run_id)
        if run.by_user:
            return run.id
        head = chain_of(session, run.id)[0] if run.woken else run.id
        return head if head != run.id and head in self._chain_git else None

    def _words_start(self: "AgentRunner", ctx: Ctx) -> tuple[dict | None, bool]:
        """`_word_start` of `ctx`'s turn of the user's words (`_push_turn`; None for none), and
        whether that is not its own - a woken answer's, on its chain head's word (on record)."""
        with self._factory() as session:
            turn = self._push_turn(session, ctx)
        return (self._word_start(turn) if turn else None), turn not in (None, ctx.run_id)

    def _word_start(self: "AgentRunner", turn: str) -> dict | None:
        """The repository as the turn of the user's words began (`_push_turn`'s): its own, or the
        chain's head's kept for its woken answers."""
        return self._git_at.get(turn) or self._chain_git.get(turn)

    def _push_words(
        self: "AgentRunner", session, ctx: Ctx, project: Project, turn: str | None = None
    ) -> tuple[list[push_ask.Word], list[push_ask.Said], str, bool]:
        """What the day's question reads (`push_words`: what the user typed, the words a yes may
        rest on, and all their words in one timeline - what they typed, which may ask, and what
        can only take an ask back, what they pasted among them) and one digest of it
        all with the preferences and rules a judge reads (`_words_read`) - looked at again after
        the last look at the repository (`_push_words_still`)."""
        also = self._words_read(session, ctx, project, gate=True)[1]
        turn = turn or ctx.run_id
        words, said, short = push_words.read(session, ctx.cid, turn, turn != ctx.run_id)
        return words, said, push_words.digest(words, said, also), short

    def _push_words_still(self: "AgentRunner", ctx: Ctx, digest: str) -> bool:
        """Whether what the day's question read is still what it was (`_push_words`): a "don't"
        typed, answered or told while it read stops the push. False with no project."""
        with self._factory() as session:
            project = project_of(session, session.get_one(Conversation, ctx.cid))
            turn = self._push_turn(session, ctx)
            return (
                project is not None
                and turn is not None
                and self._push_words(session, ctx, project, turn)[2] == digest
            )

    def _own_checks(self: "AgentRunner", ctx: Ctx) -> set[str]:
        """The project's own checks: the test commands the user set or confirmed for it (on the
        map, or a CI line they approved: `proof.TestRun.yours`) - never one a model named for
        this turn. Blocking."""
        with self._factory() as session:
            project = project_of(session, session.get_one(Conversation, ctx.cid))
            return (
                {one.command for one in proof.test_runs(project) if one.yours} if project else set()
            )

    async def _tests_green(self: "AgentRunner", ctx: Ctx, push: dict) -> bool:
        """Whether the work a push sends was tested green, as Checked has it - never a model's
        word: this turn's newest run_checks answer, as it was given (`Proof.answered`: its
        send-back and the Reviewer's hold in), is green, its pass ran the project's own check -
        a row the user's own run made (`own`: set or confirmed by them, never a model's line of
        the same words) - and each such row passed, and the commit it sends holds the very files
        its pass ran on, untracked ones too (`push_judge.tested`, by the pass's look). No such
        answer this turn, or one with no look: not green."""
        held = self._proofs.get(ctx.run_id)
        verdict, look = held.answered if held is not None and held.answered else ("", None)
        if held is None or verdict != checks_now.GREEN or look is None:
            return False
        # (one of the project's own checks ran in the pass, and each of them passed)
        states = {one["state"] for one in held.rows if one["kind"] == "tests" and one.get("own")}
        if states != {"passed"}:
            return False
        # (a tag's tests are of the commit it points at: `sends`)
        tip = (push.get("sends") or "") if push.get("tag") else push["tip"]
        return await asyncio.to_thread(push_judge.tested, Path(push["root"]), look, tip)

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
        """`_judged`'s one request: the record of what the judge said (`kind` "words", the
        verdict as `judge.verdict` reads it, and the model), or None where it failed, timed out
        (Full auto's judge's limits) or said nothing that can be read. A "run" holds only as
        `judge.verdict` and `_given_leave` allow: never beside a line that forbids what `names`
        reads, nor in a folder (`where`) its line does not name (`judge._elsewhere`), nor where
        the messages that give leave alone would not run it. A Stop goes on as a Stop."""
        said = await self._judge_said(ctx, asking, mode, asked)
        got = None if said is None else judge.verdict(said, texts, names, where)
        got = None if said is None else _given_leave(said, got, texts, leave, names, where)
        if got is None:
            return None
        return {"kind": "words", **got, "model": f"{asking.provider} · {asking.model_name}"}

    async def _judge_said(
        self: "AgentRunner",
        ctx: Ctx,
        asking: Ctx,
        mode: str | None,
        asked: str,
        by: list[str | None] | None = None,
    ) -> str | None:
        """`_judge_asks`' request - and a night job's push's (`_judge_reads`): what the judge's
        model answered `asked` (a reasoning model's thinking taken off, `_answer`), in the turn's
        usage (`_own_request`); None where it failed or timed out (Full auto's judge's limits).
        `by` gets the model its answer says answered (None: it did not say). A Stop goes on as a
        Stop."""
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
            if by is not None:
                by.append(getattr(answer, "model", None))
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
        """`_judged`'s answer from a record, which may be one kept for the turn: ("", record)
        where it says run; (reason, record) for any other verdict; (reason, None) where there is
        no record (it failed) or the check stood aside since it was asked. Refusals are counted
        for the turn, by all its agents: in a row and in all, a kept one counting again each
        time it is used; a run or an ask ends a row. The refusal that reaches a limit is one
        still, and the chat is told that the check stands aside (`CHECK_STOOD_ASIDE`)."""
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
