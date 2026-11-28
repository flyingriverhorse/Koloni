"""The Orchestrator's `git` tool (0.1.11): the project's own repository through KOLONİ, one action a
call - status, stage, unstage, commit, fetch, pull, push, and a pull request's comments.

Held as a command is. For each action that changes something KOLONİ writes the command line it
stands for itself (`git add -- a.txt`, `git push origin feat/x`: never the model's words), and that
line goes the way a command's does - KOLONİ's own reasons to ask, the check of the user's words,
Full auto's judge, the card, the park while the user is away (`CommandRunner.ask_for`). Once it
may run, KOLONİ does it with the engine of Source Control (`app.git.control`, `app.git.sync`):
paths on git's stdin, a message on its stdin, no shell. So a line that reads oddly can make a
card that need not have been, never an action nobody was asked about.

What no level and no word opens: a secret by its name (or a hard link) is not staged, nothing is
committed while one is staged, and nothing is pushed whose commits bring one in - the user does
those themselves in Source Control. A push to main, master or the remote's default branch is asked
about at every level. Sub-agents are not given the tool (`LeadToolsMixin._at_work_open`).
"""

import asyncio
import re
import shlex
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import select

from app import git, git_looks, parked
from app.agent.ctx import Ctx
from app.command_runner import refused_by_rule, rejected
from app.db.models import Command, Conversation, now
from app.tools import ToolError
from app.workspace import is_secret

if TYPE_CHECKING:
    from app.agent import AgentRunner

# The actions that change nothing outside the repository on this machine: at Auto-edit they are
# not asked about, as a file's edit is not.
LOCAL = frozenset({"stage", "unstage", "commit"})
ACTIONS = (
    "status",
    "stage",
    "unstage",
    "commit",
    "fetch",
    "pull",
    "push",
    "pull_request",
    "pr_comments",
)
TITLE_MOST = 200
BODY_MOST = 20_000
# A branch's plain name, as `judge._BRANCH` reads one on a line.
_BRANCH = re.compile(r"(?!.*\.\.)[A-Za-z0-9_][\w./-]*")
NO_REPOSITORY = "git is not available: the project's folder is not a git repository's top folder"
THE_USERS = "the user does that themselves, in Source Control"
MOST_PATHS = 200
MESSAGE_MOST = 20_000
# What of a commit's first line is shown on its line: letters, digits and plain punctuation.
_NOT_SHOWN = re.compile(r"[^\w .,:;()\[\]/#+=@-]")


def _line(*words: str) -> str:
    """The command line an action stands for, each word quoted where it has to be."""
    return shlex.join(words)


def _subject(message: str) -> str:
    """A commit message's first line as its command line shows it: cut, and what could read as
    anything but text taken out. The whole message is in the call's own record."""
    first = message.strip().splitlines()[0] if message.strip() else ""
    return _NOT_SHOWN.sub("?", first)[:72]


def _texts(seen: dict) -> str:
    """`git.state` as the Orchestrator reads it: the branch, and each list by path and letter."""
    said = [
        f"On {seen['branch'] or 'no branch (detached HEAD)'}"
        + (
            f", upstream {seen['upstream']} (ahead {seen['ahead']}, behind {seen['behind']})"
            if seen["upstream"]
            else ", on no remote yet"
        )
        + (f"; {seen['under_way']} is under way" if seen["under_way"] else "")
        + "."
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
        said.append("git does not know who commits here: the user sets that in Source Control.")
    return "\n".join(said)


def _secret_in_push(root: Path, to: dict) -> list[str]:
    """The secrets by their names in what a push would send: the files its commits touch that
    the remote has not (`<remote>/<to>..HEAD`; of a branch not there yet, what no branch of that
    remote holds)."""
    exe, _folder = git.repository(root)
    since = (
        ["HEAD", "--not", f"--remotes={to['remote']}"]
        if to["publish"]
        else [f"refs/remotes/{to['remote']}/{to['to']}..HEAD"]
    )
    code, out, said = git._in(root, exe, "log", "--format=", "--name-only", "-z", *since, "--")
    if code != 0:
        raise git.Refused(f"what the push would send could not be read: {git._text(out, said)}")
    names = {name for name in out.decode("utf-8", "surrogateescape").split("\0") if name}
    return sorted(name for name in names if is_secret(name))


class GitToolMixin:
    """The `git` tool of the Orchestrator at its own work (`LeadToolsMixin` offers and takes it)."""

    def _git_offered(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether the turn's project is a repository's top folder, as read when the turn began
        (`_git_start`): the same all through the turn."""
        return self._git_at.get(ctx.run_id) is not None

    async def _git_tool(self: "AgentRunner", ctx: Ctx, call_id: str, args: dict) -> tuple[str, str]:
        """One action of the `git` tool: the call's status and what it is told."""
        action = args.get("action")
        if action not in ACTIONS:
            raise ToolError(f"action: one of {', '.join(ACTIONS)}")
        if action == "pr_comments":
            return "succeeded", await self._read_pr_feedback(ctx, call_id, args)
        if not self._git_offered(ctx) or not ctx.root:
            raise ToolError(NO_REPOSITORY)
        root = Path(ctx.root)
        try:
            if action == "status":
                seen = await asyncio.to_thread(git.state, root)
                if seen is None:
                    raise ToolError(git.NO_ANSWER_HERE)
                return "succeeded", _texts(seen)
            line, always, run = await asyncio.to_thread(self._git_planned, root, action, args)
        except git.Refused as refused:
            raise ToolError(str(refused)) from None
        allowed, command_id, said = await self._git_gate(ctx, call_id, action, line, always)
        if not allowed:
            return "denied", said
        try:
            done = await asyncio.to_thread(run)
        except git.Refused as refused:
            self._git_ended(ctx, command_id, 1, str(refused))
            return "failed", str(refused)
        self._git_ended(ctx, command_id, 0, done)
        return "succeeded", done

    def _git_planned(
        self: "AgentRunner", root: Path, action: str, args: dict
    ) -> tuple[str, bool, Callable[[], str]]:
        """What an action is, before anyone is asked: the command line it stands for, whether it
        is asked about at every level, and what does it. Refused (`git.Refused`, `ToolError`) by
        what no word opens. Blocking: it reads the repository."""
        if action in ("stage", "unstage"):
            return self._git_staging(root, action, args)
        if action == "commit":
            return self._git_commit(root, args)
        if action == "fetch":
            return _line("git", "fetch"), False, lambda: git.fetch(root) or "Fetched."
        if action == "pull":
            rebase = args.get("rebase") is True
            how = "--rebase" if rebase else "--ff-only"
            return _line("git", "pull", how), False, lambda: git.pull(root, rebase) or "Pulled."
        if action == "pull_request":
            return self._git_pull_request(root, args)
        return self._git_push(root, args)

    def _git_staging(
        self: "AgentRunner", root: Path, action: str, args: dict
    ) -> tuple[str, bool, Callable[[], str]]:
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
                git.unstage(root, paths)
                return f"Unstaged {len(paths)}: {', '.join(paths)}"

            return _line("git", "restore", "--staged", "--", *paths), False, unstage

        # What it will not take is sorted out before anyone is asked: the card names only the
        # files that are staged by it. (Never `secrets_too`: that is the user's own yes.)
        take, left = git.sorted_to_stage(root, paths)
        if not take:
            raise ToolError(
                f"nothing was staged: each may hold a secret (by its name, or a hard link) - "
                f"{', '.join(left)[:300]}: {THE_USERS}"
            )

        def stage() -> str:
            later = git.stage(root, take)  # (one that became a secret's link meanwhile)
            taken = [one for one in take if one not in later]
            said = f"Staged {len(taken)}: {', '.join(taken)}" if taken else "Nothing was staged."
            out = [*left, *later]
            return said + (
                f"\nLeft out, as each may hold a secret (by its name, or a hard link): "
                f"{', '.join(out)} - {THE_USERS}."
                if out
                else ""
            )

        return _line("git", "add", "--", *take), False, stage

    def _git_commit(
        self: "AgentRunner", root: Path, args: dict
    ) -> tuple[str, bool, Callable[[], str]]:
        message = args.get("message")
        if not isinstance(message, str) or not message.strip() or len(message) > MESSAGE_MOST:
            raise ToolError("message: the commit's message")
        seen = git.state(root)
        if seen is None:
            raise git.Refused(git.NO_ANSWER_HERE)
        if secret := [one["path"] for one in seen["staged"] if one["secret"]]:
            raise ToolError(
                f"a secret by its name is staged ({', '.join(secret)[:300]}): {THE_USERS}"
            )
        signoff = args.get("signoff") is True

        def commit() -> str:
            made = git.commit_own(root, message, signoff=signoff)
            return f"Committed {made[:12]}: {_subject(message)}"

        words = ["git", "commit", *(["--signoff"] if signoff else []), "-m", _subject(message)]
        return _line(*words), False, commit

    def _git_push(
        self: "AgentRunner", root: Path, args: dict
    ) -> tuple[str, bool, Callable[[], str]]:
        to = git.target(root)
        publish = args.get("publish") is True
        if to["publish"] and not publish:
            raise ToolError(
                f"{to['branch']} is not on {to['remote']} yet: call again with publish true to "
                "send it there for the first time"
            )
        if secret := _secret_in_push(root, to):
            raise ToolError(
                f"the commits to push bring in a secret by its name ({', '.join(secret)[:300]}): "
                f"{THE_USERS}"
            )
        spec = to["branch"] if to["to"] == to["branch"] else f"{to['branch']}:{to['to']}"

        def push() -> str:
            # (as it was shown and judged: a branch or an upstream moved meanwhile sends nothing)
            if git.target(root) != to:
                raise git.Refused("where the push goes changed since it was asked about")
            return git.push(root, publish) or "Pushed."

        words = ["git", "push", *(["-u"] if to["publish"] else []), to["remote"], spec]
        # (asked at every level: main, master, the default branch - and a push that goes
        # elsewhere than a plain `git push` would)
        return _line(*words), bool(to["protected"] or to["elsewhere"]), push

    def _git_pull_request(
        self: "AgentRunner", root: Path, args: dict
    ) -> tuple[str, bool, Callable[[], str]]:
        """A pull request of the branch HEAD is on, as it stands on origin, into `into` (the
        remote's default branch where none is given): opened with the user's own gh (`git.open_pr`:
        the body from a file, each value after "=", gh's own hooks folder empty). Only where the
        branch is on the remote and nothing of it waits to be pushed - the request is of what
        was pushed, and a push is its own action, asked about as one."""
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
        if to["publish"] or to["elsewhere"] or seen is None or seen["ahead"] != 0:
            raise ToolError(
                f"{to['branch']} is not on {to['remote']} as it stands here: push it first "
                "(the push action), then open the pull request"
            )
        into = into if isinstance(into, str) and into else git_looks.default_branch(root)
        if not into or not _BRANCH.fullmatch(into) or not _BRANCH.fullmatch(to["branch"]):
            raise ToolError("into: the branch the pull request asks to go into, by its plain name")
        if into == to["branch"]:
            raise ToolError(f"a pull request of {into} into itself: switch to the branch it is of")
        subject = " ".join(title.split())

        def open_it() -> str:
            url = git.open_pr(
                root,
                repo,
                to["branch"],
                into,
                subject,
                body,
                self.settings.runtime_root / "no-hooks",
            )
            return f"Opened {url}"

        words = ["gh", "pr", "create", "--head", to["branch"], "--base", into]
        return _line(*words, "--title", _subject(subject)), False, open_it

    async def _git_gate(
        self: "AgentRunner", ctx: Ctx, call_id: str, action: str, line: str, always: bool
    ) -> tuple[bool, str, str]:
        """The command's gate for an action's line, run at the project's top: whether it may be
        done, its command's id, and - where not - what the Orchestrator is told. At Auto-edit a
        local action (`LOCAL`) is not asked about."""
        root = Path(ctx.root or ".")
        with self._factory() as session:
            mode = session.scalar(
                select(Conversation.permission_mode).where(Conversation.id == ctx.cid)
            )
        ours = self._branch_asks(ctx, line, False)
        night = ours or self._night_asks(ctx, line, ".", ctx.root)
        night, judged = await self._judged(ctx, line, ".", night, asked_anyway=always or bool(ours))
        night, judged = await self._risk_judged(
            ctx, line, ".", root, (night, judged), exempt=always or bool(ours)
        )
        if night:  # (on its card)
            self._set_call(ctx.cid, call_id, why_asked=night)
        allowed, command_id = await self.commands.ask_for(
            ctx.run_id,
            ctx.cid,
            ctx.agent_id,
            call_id,
            line,
            always=always or bool(night),
            reads=mode == "auto_edit" and action in LOCAL,
            cwd=".",
            judgement=judged,
            why=night or "",
            park=self._parker(ctx, None),
        )
        if allowed:
            return True, command_id, ""
        with self._factory() as session:  # (☾ Away: parked for the user)
            row = session.get_one(Command, command_id)
            was_parked, at = row.status == "parked", row.cwd
        said = (
            parked.said(line, at)
            if was_parked
            else refused_by_rule(judged)
            if judged and judged["verdict"] == "refuse"
            else rejected(line)
        )
        return False, command_id, said

    def _git_ended(self: "AgentRunner", ctx: Ctx, command_id: str, code: int, said: str) -> None:
        """An action's command on record as over: KOLONİ did it itself, and what git said."""
        self.commands._set(
            ctx.cid,
            command_id,
            status="exited",
            exit_code=code,
            output=said,
            ended_at=now(),
            origin="koloni",
        )
