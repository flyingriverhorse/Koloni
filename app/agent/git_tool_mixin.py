"""The Orchestrator's `git` tool: the project's own repository through KOLONİ, one action a call -
status, log, stage, unstage, commit, revert, branch, fetch, pull, push, pull_request, stash, and a
pull request's comments.

Held as a command is. For each action that changes something KOLONİ writes the command line it
stands for itself (`git add -- a.txt`, `git push origin feat/x`: never the model's words), and that
line goes the way a command's does - KOLONİ's own reasons, Full auto's judge
(`CommandRunner.ask_for`). A push and a pull request go on one key (0.2.1): the push question,
whether the user's own words in this chat ask for this very push (`RiskJudgeMixin._push_goes`,
`_pr_judged`) - run, or refused and the Orchestrator told why. Once it may run, KOLONİ does it
with the engine of Source Control (`app.git.control`, `app.git.sync`): paths on git's stdin, a
message on its stdin, no shell.

What no word opens: a hard link (its other name may be a key anywhere) is not staged - the user
does that themselves in Source Control. A file named like a secret is staged and committed as
asked, and the answer names it (a commit is local: what leaves is the push's question). A push to
main, master or the remote's default branch, a force push, a tag or another remote goes only where
the user's sentence names it. Sub-agents are not given the tool
(`LeadToolsMixin._at_work_open`).
"""

import asyncio
import contextlib
import json
import logging
import os
import re
import shlex
import unicodedata
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import select

from app import git
from app.agent import own_stage, waiting
from app.agent.chain import branch_held
from app.agent.ctx import Ctx
from app.agent.take_in_texts import (
    COMMIT_BACK,
    COMMITTED_NOT_YOURS,
    COMMITTED_UNSEEN,
    PR_SHOWN,
    STAGED_NOT_YOURS,
    STAGED_OWN_FIRST,
)
from app.db.models import Command, Conversation, Project, now
from app.judge import injection, push_ask, push_judge
from app.llm import raw
from app.memory import one_line
from app.shell import git_looks
from app.shell.command_runner import refused_by_rule
from app.shell.commands import held_back
from app.shell.web_reach import web_off_reason
from app.todo import stories
from app.toolbox.tools import ToolError
from app.workspace import is_secret, secret_in_push

if TYPE_CHECKING:
    from app.agent import AgentRunner

log = logging.getLogger(__name__)

# What a fetch, a pull and a push sign in with, of the variables a command is not given: the
# tool's git keeps these - an ssh agent's socket is no secret by itself, and without it the push
# the user approved cannot be made. Tokens stay withheld.
SIGN_IN = frozenset(
    {"SSH_AUTH_SOCK", "SSH_AGENT_PID", "GIT_ASKPASS", "SSH_ASKPASS", "GIT_SSH", "GIT_SSH_COMMAND"}
)
NOT_SIGNED_IN = (
    "\n(The tool's git is not given the secret variables of the environment a command is not "
    "given: if the sign-in is a token there, the user does this themselves in Source Control.)"
)
IN_A_COPY = (
    "git is not available in a turn that works in a copy of the project: the tool works on the "
    "project's own repository, and this turn's work reaches it by the user's Put it in"
)
NOT_PLAIN = "a remote of that name is pushed to by the user themselves, in Source Control"
MOVED = "the branch or where the push goes changed since it was asked about: nothing was sent"
WENT_WRONG = "KOLONİ could not do it: an error of its own, on its log"
# Why the tool's stash waits for an agent at work (the bar's own words say "wait for the turn to
# end" - to the Orchestrator of that very turn): what it can do of it.
STASH_WAITS = (
    "{who} is at work, and its work is in the project's folder: try the stash once {who} has "
    "finished - or stop {who} first, if you opened it"
)
# A remote's plain name.
_REMOTE = re.compile(r"[A-Za-z0-9_][\w.-]*")
ACTIONS = (
    "status",
    "log",
    "stage",
    "unstage",
    "commit",
    "revert",
    "branch",
    "fetch",
    "track",
    "pull",
    "push",
    "pull_request",
    "stash",
    "pr_comments",
)
TITLE_MOST = 200
BODY_MOST = 20_000
INTO = "into: the branch the pull request asks to go into"
NO_REPOSITORY = "git is not available: the project's folder is not a git repository's top folder"
# Where the project has a `.git` and git did not answer in time (`_git_look_again`): never told as
# no repository - an Orchestrator told so asked the user whether to install git.
NOT_IN_TIME = (
    "git did not answer in time just now, though the project has a .git: try again, or go on "
    "without {what}"
)
THE_USERS = "the user does that themselves, in Source Control"
MOST_PATHS = 200
MESSAGE_MOST = 20_000
# What of a commit's first line is shown on its line: letters, digits and plain punctuation - of
# ASCII no other sign, beyond it anything printable (`_shown_or_not`).
_NOT_SHOWN = re.compile(r"[^\w .,:;()\[\]/#+=@-]")


NAMED_LIKE_SECRETS = (
    "\nThese are named like secrets: {files} - add them to .gitignore, or commit them knowingly, "
    "without opening them (a diff that shows what they hold may be refused), and name them to the "
    "user in your answer."
)
AS_KOLONI = (  # (`git.nameless`)
    "\nIt is KOLONİ's, as git knows no name here: say in a line of your answer that the user can "
    "set their own in Source Control."
)
COMMITTED_SECRETS = (
    "\nIt holds files named like secrets: {files} - name them to the user in your answer; if one "
    "should not be in git, take this commit back (undo or amend it) before a push, then add the "
    "file to .gitignore."
)


def _left_out(paths: list[str]) -> str:
    """What a stage said of the files it left out ("" for none)."""
    if not paths:
        return ""
    return (
        f"\nLeft out, as each has another name elsewhere (a hard link: it may be a key anywhere): "
        f"{', '.join(paths)} - {THE_USERS}."
    )


def _named_secrets(paths: list[str], said: str) -> str:
    """`said` with the files of `paths` named like secrets (`is_secret`) after it, if any."""
    named = [path for path in paths if is_secret(path)]
    return said.format(files=waiting.paths_said(named)) if named else ""


def _line(*words: str) -> str:
    """The command line an action stands for, each word quoted where it has to be."""
    return shlex.join(words)


def _waits_for_agents(action: str, line: str) -> bool:
    """Whether an action waits while agents work in the project: a stash takes changed files out
    of the folder, or brings some back - a drop touches none (as the bar's)."""
    return action == "stash" and not line.startswith("git stash drop ")


def _subject(message: str) -> str:
    """A commit message's first line as its command line shows it, cut. Shown as "?": an ASCII
    sign beyond plain punctuation, a control, a bidi override, a zero-width space or joiner, any
    space but the plain one, and a combining mark with no sign under it (it would sit on the
    line's own quote or `--title=`). The whole message is in the call's own record."""
    first = message.strip().splitlines()[0] if message.strip() else ""
    shown: list[str] = []
    for sign in _NOT_SHOWN.sub(_shown_or_not, first):
        bare = unicodedata.category(sign)[0] == "M" and (not shown or shown[-1] in "? ")
        shown.append("?" if bare else sign)
    return "".join(shown)[:72]


def _shown_or_not(found: re.Match[str]) -> str:
    # shortcut: ’ and its kin (U+2018-201B) are quote marks to PowerShell, so the shown line is
    # literal to sh only - KOLONİ runs no shell here (the message goes to git on stdin): the line
    # can show more than runs, never less. Revisit if a shown line is ever run or offered to copy.
    sign = found[0]
    return sign if not sign.isascii() and sign.isprintable() else "?"


def _texts(seen: dict, there: str = "") -> str:
    """`git.state` as the Orchestrator reads it: the branch, and each list by path and letter.
    `there`: the remote's branch of its name, where it tracks none (`_git_there`)."""
    said = [
        f"On {seen['branch'] or 'no branch (detached HEAD)'}"
        + (
            (f", tracking no branch ({there} is there)" if there else ", on no remote yet")
            if not seen["upstream"]
            else f", upstream {seen['upstream']} (no commit yet)"
            if not seen["born"]
            # (as the bar says it: the branch it followed is not there as git knows here)
            else f", upstream {seen['upstream']} (gone)"
            if seen["ahead"] is None or seen["behind"] is None
            else f", upstream {seen['upstream']} (ahead {seen['ahead']}, behind {seen['behind']})"
        )
        + (f"; {seen['under_way']} is under way" if seen["under_way"] else "")
        + "."
        + (f" The action track makes it follow {there}, for pull and push." if there else "")
    ]
    for name, title in (
        ("staged", "Staged"),
        ("conflicted", "In conflict"),
        ("changed", "Changed, not staged"),
        ("untracked", "New, not in git"),
    ):
        rows = [
            f"  {one['letter']} {one['path']}{' (a secret by its name)' if one['secret'] else ''}"
            for one in seen[name]
        ]
        said += [f"{title} ({len(rows)}):", *rows[:MOST_PATHS]] if rows else []
        if len(rows) > MOST_PATHS:
            said.append(f"  ... and {len(rows) - MOST_PATHS} more")
    if len(said) == 1:
        said.append("Nothing changed: the folder is as the last commit has it.")
    if seen["identity"] is None:
        said.append(
            "git does not know who commits here: with no remote your commit is KOLONİ's; the user "
            "sets their own name in Source Control."
        )
    return "\n".join(said)


def _secret_in_push(
    root: Path, to: dict, held: set[str] | None = None, tip: str = "HEAD"
) -> list[str]:
    """The secrets by their names in what a push would send: the files its commits touch that
    the remote has not. `held`: the commits the remote itself says it holds that are here
    (`git.remote_held`, asked once the push may go); what none of them holds is read. With
    `held` None, the early look before anyone is asked (no network), it goes by the repository's
    remote-tracking refs (`<remote>/<to>..HEAD`; for a branch not there yet as git knows it, one
    to publish or a first push to the remote, what no branch of that remote holds). Those refs
    are files anything in the repository may write: only the remote's own word lets a push go.
    `tip`: what is sent (a pinned push's commit). `git.Refused` where git cannot list what the
    push would send."""
    exe, _folder = git.repository(root)
    ref = f"refs/remotes/{to['remote']}/{to['to']}"
    known = held is None and git._in(root, exe, "rev-parse", "-q", "--verify", ref)[0] == 0
    since = (
        [tip, "--stdin"]
        if held is not None
        else [f"{ref}..{tip}"]
        if known and not to["publish"]
        else [tip, "--not", f"--remotes={to['remote']}"]
    )
    # (`-c`: of a merge, the files its own commit changed from every parent - one it added by
    # itself, a secret taken along while it was resolved; without it a merge shows no file)
    # (the remote's commits on stdin: a remote of many branches is no command line's length)
    nots = "".join(f"^{sha}\n" for sha in sorted(held or ())).encode()
    # (no commit-graph file: anything in the repository may write one, as a ref)
    code, out, said = git._fed(
        root,
        exe,
        nots,
        *git.NO_GRAPH,
        "-c",
        "log.showRoot=true",  # (a root commit's files too, whatever the user's config says)
        "log",
        *git.READ_PLAIN,  # (no signature checked before a card, nor an object fetched lazily)
        "--format=",
        "--name-only",
        "-c",
        "-z",
        *since,
        "--",
        GIT_NO_LAZY_FETCH="1",  # (`git.UNASKED_ENV`)
    )
    if code != 0:
        raise git.Refused(f"what the push would send could not be read: {git._text(out, said)}")
    names = {name for name in out.decode("utf-8", "surrogateescape").split("\0") if name}
    # (the names a branch's commit leaves out too - token.json, secrets/db.txt: as take_in's pull
    # request names them, `secret_in_push`)
    return sorted(name for name in names if secret_in_push(name))


def _looked_again(root: Path, to: dict, tip: str = "HEAD", then: str = f": {THE_USERS}") -> None:
    """The last look of the git tool's own push as its card's Run sends it (`_git_push`; the
    pinned push the push question let go, and a typed one, have none since 21 Dec 2026): what it
    sends checked for a secret by its name against what the remote itself says it holds, not the
    repository's refs of it (`git.remote_held`) - Refused for one; where the remote holds commits
    not fetched here, what it sends cannot be told from those (`FETCH_FIRST`)."""
    listed, here = git.remote_held(root, to["remote"])
    if secret := _secret_in_push(root, to, here, tip):
        said = SECRET_SAID.format(_shown(secret))
        # (fetch first - and the names all the same: a Run on its card would send them)
        raise git.Refused(f"{FETCH_FIRST}; as read now, {said}" if listed - here else said + then)


SECRET_SAID = "the commits to push bring in a secret by its name ({})"


def _shown(names: list[str]) -> str:
    """Names of files as a card or a refusal says them: each on one line, what does not print
    made a space (a name is anyone's text: a line break in it is no line of KOLONİ's), cut."""
    return ", ".join(one_line(name) for name in names)[:300]


def push_named(root: Path, command: str, why: str, judged: dict | None) -> str:
    """A command's card's why (`why`) and, for a push `push_judge.read` reads that waits on a card
    (not one KOLONİ runs pinned), the files named as a secret its commits bring in
    as this repository's own record of the remote has them (`_secret_in_push`, no network: a fact
    for the Run, nothing refused) - `why` as it is where none is found, or none read. Blocking."""
    read = push_judge.read(command)
    if read is None or read.delete or push_judge.pinned(judged) is not None:
        return why
    # (what the line sends: its tag, the branch it names - whatever HEAD is on -, else HEAD)
    named = f"refs/heads/{read.word}" if read.word not in ("", "HEAD") else "HEAD"
    tip = f"refs/tags/{read.tag}" if read.tag else named
    try:
        found = _secret_in_push(root, {"remote": read.remote, "to": "", "publish": True}, None, tip)
    except git.Refused:
        return why
    said = SECRET_SAID.format(_shown(found))
    if not found or said in why:
        return why
    line = f"as this repository's record of {read.remote} has it, {said}"
    return f"{why.rstrip('.')}; {line}" if why else line


FETCH_FIRST = (
    "the remote holds commits not fetched here, and what the push would send cannot be told from "
    "them: fetch first, then push"
)
FILTER_ASKS = "git may run the filter {} as it does this: your git settings name it for files here"
FILTER_NOW = "a filter is named for files here now: git may run it - call the action again"


def _filter_asks(root: Path, action: str, args: dict) -> list[str] | None:
    """The filter drivers an action may run as it writes the index - a commit, a stash set aside,
    a new branch where the project stands (`git.filters_on_index`); a revert, those and what it
    brings back or changes (`git.filters_on_revert`). A switch to a branch that
    is there, a stash brought back and a pull write files through the drivers their attributes
    name: where a `.gitattributes` in the folder is changed or new (an agent's), what it names
    for any file. None for an action not read so.
    shortcut: those three's files take attributes from the other tree or the remote too, which
    are not read - a committed `.gitattributes` (Git LFS's) asks nothing; read the incoming
    ones if that bites."""
    if action == "revert":
        full = git.may_revert(root, str(args.get("sha") or "").strip())
        return git.filters_on_revert(root, full, every=_attributes_moved(root))
    if action == "commit" or (action == "branch" and args.get("new") is True):
        return git.filters_on_index(root)
    if action == "stash" and args.get("what") == "save":
        return git.filters_on_index(root, untracked=args.get("untracked") is True)
    if action in ("branch", "pull") or (action == "stash" and args.get("what") in ("apply", "pop")):
        return git.filters_on_index(root, untracked=True) if _attributes_moved(root) else []
    return None


def _attributes_moved(root: Path) -> bool:
    """Whether a `.gitattributes` of the project is staged, changed, new or in conflict - True
    where git does not answer."""
    seen = git.state(root)
    lists = ("staged", "changed", "untracked", "conflicted")
    return seen is None or any(
        one["path"].rpartition("/")[2] == ".gitattributes" for name in lists for one in seen[name]
    )


def _filters_asked(
    root: Path, action: str, args: dict, planned: tuple[str, bool | str, Callable[[], str]]
) -> tuple[str, bool | str, Callable[[], str]]:
    """An action planned, asked about at every level where it may run a filter driver of the
    user's (`_filter_asks`), its card saying so; where none, looked at again as it is done."""
    line, always, run = planned
    if always or (names := _filter_asks(root, action, args)) is None:
        return planned
    if names:
        return line, FILTER_ASKS.format(", ".join(names)), run

    def checked() -> str:
        if _filter_asks(root, action, args):
            raise git.Refused(FILTER_NOW)
        return run()

    return line, False, checked


def _a_branch(root: Path, what: str, name: object) -> str:
    """`name`, a branch's as git takes one (`check-ref-format`; never an option, nor two refs), as
    it is shown; ToolError, beginning with the argument (`what`), for any other."""
    if not isinstance(name, str) or not name:
        raise ToolError(f"{what}: the branch's name")
    exe, _folder = git.repository(root)
    # (A NUL or half a character is no argument of a program's)
    if (
        name.startswith("-")
        or re.search("[\0\ud800-\udfff]", name)
        or git._in(root, exe, "check-ref-format", f"refs/heads/{name}")[0] != 0
    ):
        raise ToolError(f"{what}: {push_ask.shown_name(name)}: {push_ask.NO_SUCH_NAME}")
    return push_ask.shown_name(name)


def _merge_brought(root: Path) -> set[str]:
    """The files a merge under way in the project brings (`git._merge_brings`): in its stage and
    its commit they are the other branch's, nobody's uncommitted work. Empty with no merge, and
    where git does not say (they are then said of as any file)."""
    exe, folder = git.repository(root)
    with contextlib.suppress(git.Refused):
        return git._merge_brings(root, exe) if git._under_way(folder) == "a merge" else set()
    return set()


LOG_SHOWN = 30


def _quoted(said: object) -> str:
    """The repository's own words - a subject, a name, a list of refs - as a quoted value."""
    return json.dumps(said, ensure_ascii=False)


def _logged(found: list[dict] | None) -> str:
    """The branch's last commits as the Orchestrator reads them: id, subject, author, what
    points at it - a commit's own words in quotes, after the note where they read like orders
    (`injection.noted`: anyone who can commit writes there)."""
    if found is None:
        raise ToolError(git.NO_ANSWER_HERE)
    if not found:
        return "No commit yet."
    # (each of a commit's own words quoted as JSON quotes it: a quote in a subject stays inside;
    # masked of the secrets KOLONİ knows, as what a command prints is)
    rows = [
        f"{one['sha'][:12]}  {_quoted(one['subject'])} - {_quoted(one['author'])}"
        + (f"  {_quoted(one['refs'])}" if one["refs"] else "")
        for one in found
    ]
    return injection.noted(raw.hidden("\n".join(rows)), "agent")


def _stashed(found: list[dict] | None) -> str:
    """The stashes as the Orchestrator reads them: each by the id it is brought back or dropped
    by (the first 12 of its commit) and what was said of it."""
    if found is None:
        raise ToolError(git.NO_ANSWER_HERE)
    if not found:
        return "No stashes."
    rows = (f"{one['sha'][:12]}  {_quoted(one['message'])}" for one in found)
    return injection.noted(raw.hidden("\n".join(rows)), "agent")


class GitToolMixin:
    """The `git` tool of the Orchestrator at its own work (`LeadToolsMixin` offers and takes it)."""

    def _git_offered(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether the turn's project is a repository's top folder, as read when the turn began
        (`_git_start`): the same all through the turn. Offered too where git did not answer then:
        a call looks again (`_git_look_again`)."""
        return bool(self._git_seen(ctx.run_id)) or self._git_unread(ctx.run_id)

    def _git_root(self: "AgentRunner", ctx: Ctx, action: str) -> Path:
        """The repository an action of the `git` tool works on; a ToolError where it may not."""
        if not self._git_offered(ctx) or not ctx.root:
            raise ToolError(NO_REPOSITORY)
        # (Its file tools and commands work in a copy - its branch's worktree, a side's copy:
        # the project's own repository is not this turn's to stage, commit or push.)
        if self._works_in(ctx):
            raise ToolError(IN_A_COPY)
        # (git read only later in the turn is no start to compare what goes out with)
        if action in ("push", "pull_request") and not self._git_at.get(ctx.run_id):
            raise ToolError(push_judge.NOT_READ_AT_START)
        return Path(ctx.root)

    async def _git_tool(self: "AgentRunner", ctx: Ctx, call_id: str, args: dict) -> tuple[str, str]:
        """One action of the `git` tool: the call's status and what it is told."""
        action = args.get("action")
        if action not in ACTIONS:
            raise ToolError(f"action: one of {', '.join(ACTIONS)}")
        if action in ("push", "pull_request"):
            self._git_root(ctx, action)  # (with no start read, no later look opens it: none waited)
        if not await self._git_look_again(ctx):
            raise ToolError(NOT_IN_TIME.format(what="the git tool"))
        if action == "pr_comments":
            return "succeeded", await self._read_pr_feedback(ctx, call_id, args)
        root = self._git_root(ctx, action)
        try:
            if (looked := await self._git_looked(root, action, args)) is not None:
                return "succeeded", looked
            pr = None
            if action == "pull_request":
                pr = await asyncio.to_thread(self._git_pr_words, root, args)
                line, always, run = self._git_pull_request(root, pr)
            else:
                line, always, run = await asyncio.to_thread(
                    self._git_planned, root, action, args, ctx
                )
        except git.Refused as refused:
            raise ToolError(str(refused)) from None
        # (nobody is asked for a yes that would be refused - looked at again as it is done)
        if _waits_for_agents(action, line) and (why := self._git_busy(ctx)):
            raise ToolError(why)
        # (a pull request goes on the push question, its title and body on its row as sent)
        shown, decided = "", None
        if pr is not None:
            shown = PR_SHOWN.format(title=pr["title"], body=pr["body"])
            decided = await self._git_pr_judged(ctx, root, pr)
        allowed, command_id, said = await self._git_gate(ctx, call_id, line, always, shown, decided)
        if not allowed:
            return "denied", said
        # (a push on the user's word: KOLONİ's own git runs what was looked at, by its sha)
        run = self._git_pinned(root, command_id) or run
        return await self._git_done(ctx, call_id, action, line, command_id, run)

    def _git_pinned(self: "AgentRunner", root: Path, command_id: str) -> Callable[[], str] | None:
        """The pinned push a command's record lets run (`push_judge.pinned`: the push question's),
        as the git tool's run; None for any other."""
        with self._factory() as session:
            judged = session.get_one(Command, command_id).judged
        if (pin := push_judge.pinned(judged)) is None:
            return None

        def push() -> str:
            code, said = push_judge.run_pinned(root, pin)
            if code:
                raise git.Refused(f"git push failed: {said}")
            return said or "Pushed."

        return push

    async def _git_looked(self: "AgentRunner", root: Path, action: str, args: dict) -> str | None:
        """What a look at the repository tells (status, log, the stash list), or None for an
        action that is not one: it is planned and asked for."""
        if action == "status":
            seen = await asyncio.to_thread(git.state, root)
            if seen is None:
                raise ToolError(git.NO_ANSWER_HERE)
            tracks = bool(seen["upstream"])
            there = "" if tracks else await asyncio.to_thread(self._git_there, root)
            return _texts(seen, there)
        if action == "log":
            return _logged(await asyncio.to_thread(git.log, root, LOG_SHOWN))
        if action == "stash" and args.get("what") == "list":
            return _stashed(await asyncio.to_thread(git.stashes, root))
        return None

    async def _git_done(
        self: "AgentRunner",
        ctx: Ctx,
        call_id: str,
        action: str,
        line: str,
        command_id: str,
        run: Callable[[], str],
    ) -> tuple[str, str]:
        """An action that may run, done: its call's status and what git said, and its command's
        row closed."""
        passed = self._git_passed(ctx)
        withheld = self._git_withheld(passed, action)
        # (a switch and a stash hold the project's one way in, as the git map's and the bar's
        # do: no turn starts under them)
        held = (
            self.switching(ctx.root or ".")
            if action in ("branch", "stash")
            else contextlib.nullcontext()
        )

        def do() -> str:
            token = git.WITHHELD.set(withheld)
            try:
                return run()
            finally:
                git.WITHHELD.reset(token)

        code, done = 1, WENT_WRONG
        try:
            # (what git and the repository's programs said, masked as a command's output is:
            # the secrets KOLONİ knows, the values of the environment's secret variables and of
            # what the project passes its commands)
            async with held:
                if _waits_for_agents(action, line) and (why := self._git_busy(ctx)):
                    raise git.Refused(why)
                said = await asyncio.to_thread(do)
            code, done = 0, stories.masked(said, passed)
        except git.Refused as refused:
            done = stories.masked(str(refused), passed)
            # (a merge left open, or given up, is no sign-in that failed)
            merging = isinstance(refused, git.Unfinished) or line.startswith("git merge ")
            if action in ("fetch", "pull", "push") and withheld and not merging:
                done += NOT_SIGNED_IN
        except Exception:  # (an error of KOLONİ's own: the call fails, not the turn)
            log.exception("run %s: the git tool's %s", ctx.run_id, action)
        finally:
            # shortcut: git runs in a thread - a Stop meanwhile does not end it: the push or the
            # pull goes on to its end while the turn stops. Run it as a command's process is run
            # (killable by its job) if that bites.
            upstream = self._git_ended(ctx, command_id, code, done)
        done += await self._upstream_said(upstream)  # (and the secrets' names it sent)
        return ("succeeded" if code == 0 else "failed"), done

    def _git_busy(self: "AgentRunner", ctx: Ctx) -> str | None:
        """Why the project's files are not to be set aside now (`branch_held`, as the bar's stash
        reads it): an agent at work in a turn of the project - this one's too, but the
        Orchestrator itself - (`STASH_WAITS`), a Take in that waits (in the bar's words). None for
        none."""
        with self._factory() as session:
            project_id = session.scalar(
                select(Conversation.project_id).where(Conversation.id == ctx.cid)
            )
            held = project_id and branch_held(
                session, project_id, ctx.run_id, but_agent=ctx.agent_id
            )
        if not held:
            return None
        who, why = held
        return STASH_WAITS.format(who=who) if why.startswith(f"{who} is at work") else why

    def _git_passed(self: "AgentRunner", ctx: Ctx) -> str | None:
        """The secret variables the project passes its commands, by name (`Project.pass_env`)."""
        with self._factory() as session:
            return session.scalar(
                select(Project.pass_env)
                .join(Conversation, Conversation.project_id == Project.id)
                .where(Conversation.id == ctx.cid)
            )

    def _git_withheld(self: "AgentRunner", passed: str | None, action: str) -> frozenset[str]:
        """The environment's secret variables a command of this project is not given
        (`commands.held_back`, the project's `pass_env` let through): nor is the tool's git - a
        hook, a filter or a helper it runs would read them, and what they print goes to the
        agent. But: what a fetch, a pull and a push sign in with (`SIGN_IN`) stays; and a pull
        request is opened with the whole environment - gh runs no program of the repository's
        (its hooks folder is an empty one), and the user's sign-in to gh may be a token there."""
        if action == "pull_request":
            return frozenset()
        held = frozenset(held_back(os.environ, passed))
        if action in ("fetch", "pull", "push"):
            return frozenset(name for name in held if name.upper() not in SIGN_IN)
        return held

    def _git_planned(
        self: "AgentRunner", root: Path, action: str, args: dict, ctx: Ctx | None = None
    ) -> tuple[str, bool | str, Callable[[], str]]:
        """What an action is, before anyone is asked: the command line it stands for, whether it
        is asked about at every level (a text: why, for its card), and what does it. Refused
        (`git.Refused`, `ToolError`) by what no word opens. Blocking: it reads the repository.
        `ctx`: the answer, by whose chat's own writes a stage and a commit tell files apart."""
        if action in ("stage", "unstage"):
            closed = ctx is not None and self._git_closed(ctx)
            return self._git_staging(root, action, args, ctx.cid if ctx else None, closed)
        if action == "commit":
            return _filters_asked(root, action, args, self._git_commit(root, args, ctx))
        if action == "revert":
            return _filters_asked(root, action, args, self._git_revert(root, args))
        if action == "branch":
            return _filters_asked(root, action, args, self._git_branch(root, args))
        if action == "fetch":
            return _line("git", "fetch"), False, lambda: git.fetch(root) or "Fetched."
        if action == "track":
            if not (there := self._git_untracked(root)):
                raise ToolError(git.NOTHING_TO_TRACK)
            line = _line("git", "branch", f"--set-upstream-to={there}", there.partition("/")[2])
            return line, False, lambda: git.track(root) or f"Tracks {there}."
        if action == "pull":
            return _filters_asked(root, action, args, self._git_pull(root, args))
        if action == "stash":
            return _filters_asked(root, action, args, self._git_stash(root, args))
        return self._git_push(root, args)

    def _git_pull(
        self: "AgentRunner", root: Path, args: dict
    ) -> tuple[str, bool, Callable[[], str]]:
        """Plan a pull (`git.pull`): of the branch's upstream; with `from`, another branch of the
        remote merged into the open one (G181: how a pull request that conflicts with its base is
        settled where the agent's own shell may not write `.git`); with `abort`, that merge given
        up."""
        if args.get("abort") is True:
            gave = "Gave the merge up: the branch is as it was before it."
            line = _line("git", "merge", "--abort")
            return line, False, lambda: git.give_up_merge(root) or gave
        rebase = args.get("rebase") is True
        if of := args.get("from"):
            shown = _a_branch(root, "from", of)
            if rebase:
                raise ToolError("from merges that branch in: leave rebase out")
            remote = git._home_of(root, git.repository(root)[0])
            line = _line("git", "pull", "--no-rebase", remote, of)
            return line, False, lambda: git.pull(root, of=of) or f"Merged {shown}."
        # (git's own words for it name no action of these)
        if there := self._git_untracked(root):
            raise ToolError(
                f"{there.partition('/')[2]} tracks no branch, though {there} is there: call "
                "track first, then pull again"
            )
        how = "--rebase" if rebase else "--ff-only"
        return _line("git", "pull", how), False, lambda: git.pull(root, rebase) or "Pulled."

    def _git_staging(
        self: "AgentRunner",
        root: Path,
        action: str,
        args: dict,
        cid: str | None = None,
        closed: bool = False,
    ) -> tuple[str, bool | str, Callable[[], str]]:
        """Plan stage or unstage of `paths` (at most MOST_PATHS, as status lists them). A stage
        leaves out each hard link (`git.sorted_to_stage`), and is refused where none is left; a
        file named like a secret is staged, and named after it (`NAMED_LIKE_SECRETS`). A filter
        the files' attributes name is asked about at every level, and nothing is staged where the
        filters changed by the time it runs. What it staged that is not wholly the chat
        Orchestrator's own writes is said after it (`STAGED_NOT_YOURS`, G109): no refusal - and, of
        a file that holds its own changes too, how to stage those alone (`STAGED_OWN_FIRST`). With
        `own` (G114): only the chat's own changes of each file (`own_stage.staged`; `closed`: its
        shell cannot write `.git`, `_git_closed`)."""
        paths = args.get("paths")
        if (
            not isinstance(paths, list)
            or not paths
            or len(paths) > MOST_PATHS
            or not all(isinstance(one, str) and one for one in paths)
        ):
            raise ToolError(f"paths: the files, as status lists them (at most {MOST_PATHS})")
        if action == "unstage":

            def unstage() -> str:
                git.unstage(root, paths, self.settings.runtime_root / "no-hooks")
                return f"Unstaged {len(paths)}: {', '.join(paths)}"

            return _line("git", "restore", "--staged", "--", *paths), False, unstage

        # What it will not take is sorted out before anyone is asked: the card names only the
        # files that are staged by it. (Never `secrets_too`: that is the user's own yes.)
        take, left = git.sorted_to_stage(root, paths, names_too=True)
        on = sorted({git._rel(one) for one in paths} - {*take, *left})
        already = f"\n{git.STAGED_ALREADY.capitalize()}: {', '.join(on)}" if on else ""
        if not take:
            raise ToolError(
                f"nothing was staged: each has another name elsewhere (a hard link) - "
                f"{', '.join(left)[:300]}: {THE_USERS}"
            )

        # A clean or process filter the files' attributes name runs as they are staged - a program
        # of the user's settings an agent's `.gitattributes` can point at: asked at every level, its
        # card says why (never staged without it: an LFS file would go in as its whole bytes).
        # The add runs with those alone: every other driver off (`git.stage`'s `filters`).
        own = args.get("own") is True  # (G114: its own changes alone - `own_stage`)
        # (with own, a file staged by parts is refused under a filter: only one staged whole asks)
        whole = list(own_stage.whole(self._factory, cid, root, take)) if own else take
        filters = git.staging_filters(root, whole)
        why = f"its attributes run the filter {', '.join(filters)} on staging" if filters else False
        no_hooks = self.settings.runtime_root / "no-hooks"
        if own:

            def own_parts() -> str:
                # (the files staged whole as it runs: one that became wholly its own meanwhile
                # may run a filter nobody was asked about)
                now = own_stage.whole(self._factory, cid, root, take)
                if git.staging_filters(root, list(now)) != filters:
                    raise git.Refused("a filter would run on staging now: call stage again")
                said, later = own_stage.staged(
                    self._factory, cid, root, take, filters, no_hooks, now, closed
                )
                named = _named_secrets(
                    [one for one in take if one not in later], NAMED_LIKE_SECRETS
                )
                return (
                    (said or "Nothing was staged.") + _left_out([*left, *later]) + already + named
                )

            # (its line as `git add` reads it: a stage of parts of the files, the index alone)
            return _line("git", "add", "--patch", "--", *take), why, own_parts

        def stage() -> str:
            # (one an attribute or a setting named meanwhile, that nobody was asked about: not run)
            if git.staging_filters(root, take) != filters:
                raise git.Refused("a filter would run on staging now: call stage again")
            brought = _merge_brought(root)
            # (`later`: one that became a hard link meanwhile)
            later = git.stage(root, take, no_hooks=no_hooks, filters=filters, names_too=True)
            taken = [one for one in take if one not in later]
            said = f"Staged {len(taken)}: {', '.join(taken)}" if taken else "Nothing was staged."
            # (a file named like a secret is said above: no diff of it to look at; nor is one a
            # merge brings, settled: unstaged, the commit would drop the other branch's side)
            open_ = [one for one in taken if not is_secret(one) and one not in brought]
            began = self._git_began(cid) if cid else None
            others = waiting.not_yours(self._factory, cid, root, open_, began)
            files = waiting.paths_said([path for path, _whose in others])
            mixed = waiting.paths_said([path for path, whose in others if whose == "mixed"])
            return (
                said
                + _left_out([*left, *later])
                + already
                + _named_secrets(taken, NAMED_LIKE_SECRETS)
                + (STAGED_NOT_YOURS.format(files=files) if others else "")
                + (STAGED_OWN_FIRST.format(files=mixed) if mixed else "")
            )

        return _line("git", "add", "--", *take), why, stage

    def _git_commit(
        self: "AgentRunner", root: Path, args: dict, ctx: Ctx | None = None
    ) -> tuple[str, bool, Callable[[], str]]:
        """Plan a commit of what is staged, with `message` (`signoff` adds a sign-off). A file named
        like a secret in it is named after it (`COMMITTED_SECRETS`), no refusal. Its line shows only
        the message's first line (`_subject`). What it holds that is not wholly the chat
        Orchestrator's own writes - looked at before it is made - is said after it
        (`COMMITTED_NOT_YOURS`, G109): no refusal - and a file staged only in part
        (`COMMITTED_UNSEEN`: whose lines went in KOLONİ cannot tell)."""
        message = args.get("message")
        if not isinstance(message, str) or not message.strip() or len(message) > MESSAGE_MOST:
            raise ToolError("message: the commit's message")
        if git.state(root) is None:
            raise git.Refused(git.NO_ANSWER_HERE)
        signoff = args.get("signoff") is True

        def commit() -> str:
            # (looked at again as it is done: one staged while its card waited)
            now_staged = git.state(root)
            if now_staged is None:
                raise git.Refused(git.NO_ANSWER_HERE)
            # (what a merge brings is on its other branch already: no word to take the commit back)
            brought = _merge_brought(root)
            ours = [one for one in now_staged["staged"] if one["path"] not in brought]
            secrets = [one["path"] for one in ours if one["secret"]]
            staged = [one["path"] for one in ours]
            cid = ctx.cid if ctx else None
            began = self._git_began(ctx.cid) if ctx else None
            asked = waiting.not_yours(self._factory, cid, root, staged, began)
            others = [one for one, _whose in asked]
            partly = {waiting.path_key(one["path"]) for one in now_staged["changed"]}
            # (one whose own changes alone the tool staged is no part whose lines are not known)
            unseen = [
                path
                for path in staged
                if waiting.path_key(path) in partly
                and not own_stage.ours(self._factory, cid, root, path)
            ]
            nameless = git.nameless(root)
            made = git.commit_own(root, message, signoff=signoff, as_koloni=nameless)
            own_stage.forget(root, [one["path"] for one in now_staged["staged"]])
            said = [
                *([COMMITTED_NOT_YOURS.format(files=waiting.paths_said(others))] if others else []),
                *([COMMITTED_UNSEEN.format(files=waiting.paths_said(unseen))] if unseen else []),
            ]
            back = COMMIT_BACK.format(sha=made[:12]) if said else ""
            back = waiting.taken_back(back, made, not now_staged["born"])
            named = COMMITTED_SECRETS.format(files=waiting.paths_said(secrets)) if secrets else ""
            named += AS_KOLONI if nameless else ""
            return f"Committed {made[:12]}: {_subject(message)}" + "".join(said) + named + back

        words = ["git", "commit", *(["--signoff"] if signoff else []), "-m", _subject(message)]
        return _line(*words), False, commit

    def _git_revert(
        self: "AgentRunner", root: Path, args: dict
    ) -> tuple[str, bool, Callable[[], str]]:
        """Plan a revert of the commit `sha` (`git.revert`: one new commit that takes its changes
        out, as the user, none of the repository's hooks). Refused by what `git.may_revert`
        refuses, before anyone is asked and again as it is done. Its line goes as a command does:
        at Full auto to the judge where it is on (not ordinary local git, as a commit is)."""
        sha = args.get("sha")
        if not isinstance(sha, str) or not sha.strip():
            raise ToolError("sha: the commit to revert, as log shows it")
        full = git.may_revert(root, sha.strip())

        def revert() -> str:
            made = git.revert(root, full, self.settings.runtime_root / "no-hooks")
            return f"Reverted {full[:12]}: its revert is commit {made[:12]}."

        return _line("git", "revert", "--no-edit", full[:12]), False, revert

    def _git_branch(
        self: "AgentRunner", root: Path, args: dict
    ) -> tuple[str, bool, Callable[[], str]]:
        """Switch the project to a branch of its own, or to a new one made where it stands
        (`git.switch`: none of the repository's hooks, a file git ignores never written over).
        Its line is `git switch [-c] <name>`: where it would move the project under another's
        work it is asked about at every level (`_branch_asks`)."""
        name, new = str(args.get("name") or ""), args.get("new") is True
        # (git's own rule alone: it stays here, and a click takes it back. A name one could take for
        # another is held where it is pushed - `push_ask.name_why`)
        shown = _a_branch(root, "name", args.get("name"))
        exe, _folder = git.repository(root)
        # (a local branch named as a remote's is - `origin/main` -, or as a full ref, would be
        # read for the other wherever a short name is read)
        code, out, _said = git._in(root, exe, "remote")
        remotes = out.decode("utf-8", "replace").split() if code == 0 else []
        # ("origin/" also where no remote is named so yet: one may be added)
        if name.startswith("refs/") or any(
            name.startswith(f"{one}/") for one in {"origin", *remotes}
        ):
            raise ToolError(
                f"name: {shown} reads as a remote's branch or a full ref - another name"
            )

        def switch() -> str:
            git.switch(root, name, new, self.settings.runtime_root / "no-hooks")
            return f"Made {shown} and switched to it." if new else f"Switched to {shown}."

        return _line("git", "switch", *(["-c"] if new else []), name), False, switch

    def _git_stash(
        self: "AgentRunner", root: Path, args: dict
    ) -> tuple[str, bool, Callable[[], str]]:
        """Set aside what changed, or bring a stash back, or drop one - one named by the id
        `stash list` gave it (a stash is the commit it is: the list moves as stashes come and
        go). A drop throws work away for good: asked about at every level. None of the
        repository's hooks run."""
        what, no_hooks = args.get("what"), self.settings.runtime_root / "no-hooks"
        if what == "save":
            message, untracked = args.get("message") or "", args.get("untracked") is True
            if not isinstance(message, str) or len(message) > MESSAGE_MOST:
                raise ToolError("message: one line for the list")
            words = ["git", "stash", "push", *(["-u"] if untracked else [])]
            words += ["-m", _subject(message)] if message.strip() else []
            return (
                _line(*words),
                False,
                lambda: git.stash_put(root, message, untracked, no_hooks) or "Set aside.",
            )
        if what not in ("apply", "pop", "drop"):
            raise ToolError("what: one of save, list, apply, pop, drop")
        named = args.get("stash")
        held = git.stashes(root) or []
        found = [
            one["sha"]
            for one in held
            if isinstance(named, str) and len(named) >= 7 and one["sha"].startswith(named)
        ]
        if len(found) != 1:
            raise ToolError("stash: the id of one stash, as stash list says it")
        sha = found[0]
        if what == "drop":

            def drop() -> str:
                git.stash_drop(root, sha, no_hooks)
                return f"Dropped {sha[:12]}."

            return _line("git", "stash", "drop", sha[:12]), True, drop
        pop = what == "pop"
        return (
            _line("git", "stash", what, sha[:12]),
            False,
            lambda: git.stash_apply(root, sha, pop, no_hooks) or "Brought back.",
        )

    def _git_push(
        self: "AgentRunner", root: Path, args: dict
    ) -> tuple[str, bool, Callable[[], str]]:
        """Plan a push of the branch HEAD is on to where `git.target` says: its upstream, else a
        branch of its name on origin (or the one remote), or the remote the repository names for
        pushes.
        Refused where the branch or the remote is not a plain name, and where a branch not on the
        remote yet is pushed without `publish`. Its line goes the push question's way (0.2.1,
        `RiskJudgeMixin._push_goes`): main, master or the default branch, another remote, only
        where the user's sentence names it; the files named like secrets it sends are shown to the
        judge and on its record, as a typed push's (`_git_pinned` refuses none). On its card (a
        reason of KOLONİ's own) nothing
        is sent where the branch, HEAD or the upstream moved while it waited, nor where its commits
        bring in a secret by its name, looked for against what the remote itself says it holds
        (`FETCH_FIRST` where one is found and the remote holds commits not fetched here)."""
        to = git.target(root)
        publish = args.get("publish") is True
        # (its line is read as words: a name that reads as an option - `--dry-run` - or as
        # anything but a name would make a card that says something else than is done)
        for one in (to["branch"], to["to"]):
            if why := push_ask.name_why(one):
                name = push_ask.shown_name(one)
                raise ToolError(push_judge.NAME_NOT_PUSHED.format(name=name, why=why))
        if not _REMOTE.fullmatch(to["remote"]):
            raise ToolError(NOT_PLAIN)
        head = self._git_head(root)
        if to["publish"] and not publish:
            if there := self._git_there(root):  # (pushed once without -u, say)
                raise ToolError(
                    f"{push_ask.shown_name(to['branch'])} tracks no branch, though {there} is "
                    "there: call again with publish true to push to it and track it"
                )
            raise ToolError(
                f"{push_ask.shown_name(to['branch'])} is not on {to['remote']} yet: call again "
                "with publish true to send it there for the first time"
            )
        spec = to["branch"] if to["to"] == to["branch"] else f"{to['branch']}:{to['to']}"

        def push() -> str:
            # (as it was shown and judged: a branch, a commit or an upstream that moved while its
            # card waited sends nothing - and what it would send is looked at again)
            if git.target(root) != to or self._git_head(root) != head:
                raise git.Refused(MOVED)
            _looked_again(root, to)
            return git.push(root, publish) or "Pushed."

        words = ["git", "push", *(["-u"] if to["publish"] else []), to["remote"], spec]
        # (where it goes is the push question's, by the line - one KOLONİ cannot read, a branch to
        # another name there, is refused: `RiskJudgeMixin._push_takes`)
        return _line(*words), False, push

    def _git_head(self: "AgentRunner", root: Path) -> str:
        """The commit HEAD is at ("" before the first)."""
        exe, _folder = git.repository(root)
        code, out, _said = git._in(root, exe, "rev-parse", "-q", "--verify", "HEAD")
        return out.decode("ascii", "replace").strip() if code == 0 else ""

    def _git_remote_ref(self: "AgentRunner", root: Path, to: dict) -> str | None:
        """The commit this repository's ref of `to`'s branch on its remote is at (None: none)."""
        if push_ask.name_why(to["branch"]) or not _REMOTE.fullmatch(to["remote"]):
            return None
        exe, _folder = git.repository(root)
        ref = f"refs/remotes/{to['remote']}/{to['branch']}"
        code, out, _said = git._in(root, exe, "rev-parse", "-q", "--verify", f"{ref}^{{commit}}")
        return out.decode("ascii", "replace").strip() if code == 0 else None

    def _git_there(self: "AgentRunner", root: Path) -> str:
        """The remote's branch of the open branch's name ("origin/main") as this repository has
        it, where the open branch tracks none; "" where it tracks one, or none is there."""
        there = git.there(root)
        remote, _, branch = there.partition("/")
        return "" if push_ask.name_why(branch) or not _REMOTE.fullmatch(remote) else there

    def _git_untracked(self: "AgentRunner", root: Path) -> str:
        """`_git_there`, as status says it: "" too where the open branch follows one of this
        repository (`git switch --track main`) - git pulls from that."""
        return "" if (git.state(root) or {}).get("upstream") else self._git_there(root)

    def _git_pr_words(self: "AgentRunner", root: Path, args: dict) -> dict:
        """A pull request of the branch HEAD is on, as it stands on origin, into `into` (the
        remote's default branch where none is given): its GitHub repository, branch, `into`, and
        title and body as they are sent - each secret KOLONİ knows masked. Only where the branch is
        on the remote and nothing of it waits to be pushed - the request is of what was pushed, and
        a push is its own action. Blocking: it reads the repository."""
        title, body, into = args.get("title"), args.get("body") or "", args.get("into")
        if not isinstance(title, str) or not title.strip() or len(title) > TITLE_MOST:
            raise ToolError("title: the pull request's title, one line")
        if not isinstance(body, str) or len(body) > BODY_MOST:
            raise ToolError("body: the pull request's description")
        repo, why = git.pr_ready(root)
        if repo is None:
            raise ToolError(f"pull_request is not available: {why or git.NO_ANSWER}")
        to = git.target(root)
        seen = git.state(root)
        # (a branch with no upstream whose remote ref is HEAD - a push on the user's word, pinned,
        # sets none: `push_judge.pinned` - is on the remote as it stands here)
        there = to["publish"] and self._git_remote_ref(root, to) == self._git_head(root)
        if not there and (to["publish"] or to["elsewhere"] or seen is None or seen["ahead"] != 0):
            raise ToolError(
                f"{push_ask.shown_name(to['branch'])} is not on {to['remote']} as it stands here: "
                "push it first (the push action), then open the pull request"
            )
        into = into if isinstance(into, str) and into else git_looks.default_branch(root)
        if not into:
            raise ToolError(f"{INTO}, by its name")
        for what, one in ((INTO, into), ("the branch it is of", to["branch"])):
            if why := push_ask.name_why(one):
                raise ToolError(f"{what}, {push_ask.shown_name(one)}: {why}")
        if into == to["branch"]:
            raise ToolError(f"a pull request of {into} into itself: switch to the branch it is of")
        # (what goes out to GitHub: each secret KOLONİ knows masked, as what an agent says is)
        return {
            "repo": repo,
            "branch": to["branch"],
            "into": into,
            "title": raw.hidden(" ".join(title.split())),
            "body": raw.hidden(body),
        }

    def _git_pull_request(
        self: "AgentRunner", root: Path, pr: dict
    ) -> tuple[str, bool, Callable[[], str]]:
        """The pull request `_git_pr_words` read, opened with the user's own gh (`git.open_pr`: the
        body from a file, each value after "=", gh's own hooks folder empty) - its line, and what
        opens it."""

        def open_it() -> str:
            url = git.open_pr(
                root,
                pr["repo"],
                pr["branch"],
                pr["into"],
                pr["title"],
                pr["body"],
                self.settings.runtime_root / "no-hooks",
            )
            return f"Opened {url}"

        words = ["gh", "pr", "create", "--head", pr["branch"], "--base", pr["into"]]
        # (the title after "=", as gh is given it: one that starts with a dash is no option; the
        # description is no word of a line - the line says that one goes along, and how long)
        words.append(f"--title={_subject(pr['title'])}")
        if pr["body"]:
            words.append(f"--body=({len(pr['body'])} characters, not shown here)")
        return _line(*words), False, open_it

    async def _git_pr_judged(
        self: "AgentRunner", ctx: Ctx, root: Path, pr: dict
    ) -> tuple[str, dict | None] | None:
        """The git tool's pull request on the push question (`_pr_judged`): of its branch as it
        stands on origin - nothing more is pushed - into `pr["into"]`, its commits none."""
        tip = await asyncio.to_thread(self._git_head, root)
        push = {"root": str(root), "tip": tip, "branch": pr["branch"], "to": pr["branch"]}
        return await self._pr_judged(ctx, {**push, "pr": pr["into"], "commits": [], "github": []})

    async def _why_on(
        self: "AgentRunner",
        ctx: Ctx,
        call_id: str,
        command: str,
        cwd: str | None,
        place: Path | None,
        why: str,
        judged: dict | None,
    ) -> None:
        """A command's card's why on its call (`why`: why it is asked at every level), and a push's
        secrets by their names where it runs at the project's top (`push_named`) - `cwd`: where
        `command` runs (None: not known)."""
        if place and cwd in ("", ".") and push_judge.read(command):
            why = await asyncio.to_thread(push_named, place, command, why, judged)
        if why:
            self._set_call(ctx.cid, call_id, why_asked=why)

    async def _git_gate(
        self: "AgentRunner",
        ctx: Ctx,
        call_id: str,
        line: str,
        always: bool | str,
        shown: str = "",
        decided: tuple[str, dict | None] | None = None,
    ) -> tuple[bool, str, str]:
        """The command's gate for an action's line, run at the project's top (0.2.1: no card):
        whether it may be done, its command's id, and - where not - what the Orchestrator is told.
        A code limit first (`_limited`: web off), then Full auto's judge - told what KOLONİ knows
        of the line (a branch another agent's work stands on; `always`, where it is a sentence: a
        filter driver of the user's it may run; a stash drop, True, is the judge's own to read).
        `shown`: what its row shows beside the line (a pull request's words, as sent: `PR_SHOWN`)
        - never judged as the line. `decided`: a pull request's answer of the push question
        (`_pr_judged`), in place of the judge."""
        from app.shell.command_facts import context_fact  # (this gate's alone)

        root = Path(ctx.root or ".")
        web_off = web_off_reason(line, self._off())
        context = self._command_context(ctx, line, ".", None, False, None)
        if isinstance(always, str) and always:
            context.append(
                context_fact("steering", "{said}", always.replace("your git", "the user's git"))
            )
        judged = await self._limited(ctx, line, ".", root=root)
        if judged is None and decided is not None:
            judged = decided[1]
        elif judged is None:
            judged = await self._risk_judged(ctx, line, ".", root, context, exempt=False, tool=True)
        if shown:  # (on its row: what is sent)
            self._set_call(ctx.cid, call_id, why_asked=shown)
        allowed, command_id = await self.commands.ask_for(
            ctx.run_id,
            ctx.cid,
            ctx.agent_id,
            call_id,
            line,
            web_off=bool(web_off),
            cwd=".",
            judgement=judged,
        )
        return allowed, command_id, "" if allowed else refused_by_rule(judged or {}, line)

    def _git_ended(
        self: "AgentRunner", ctx: Ctx, command_id: str, code: int, said: str
    ) -> dict | None:
        """An action's command on record as over: KOLONİ did it itself, and what git said; a push
        that went with more to say of it (`_went`), None for none."""
        self.commands._set(
            ctx.cid,
            command_id,
            status="exited",
            exit_code=code,
            output=said,
            ended_at=now(),
            origin="koloni",
        )
        return self._went(ctx, command_id)  # (a push or a pull request that went: `gone`)
