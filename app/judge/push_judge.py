"""What a push at Full auto is, as the push question names it and KOLONİ pins it (0.2.1: one key).
In a turn the user watches at Full auto, a plain `git push` of a branch to its own name on
`origin` - the one checked out, or another by its name (0.2.1, k-push-3: its facts say it is not the
branch open in the project) - goes to the push question of the user's words (`push_ask`; the gate:
`RiskJudgeMixin._push_takes`), never a card. A force push (`forced`; of main or master too) and a
push of main, master or origin's default branch (`main`) go the same way, the question asking for
that very thing by name; so do a delete of a branch, a tag and a branch sent to another configured
remote (`special`, read as facts by `refused_special`). A URL or a path for the remote, several
refs, `src:dst`, `:x`, `--mirror`, `--all` and `--tags` are refused.
`read` reads the command line (the one reader the gate, the git tool's line and the "Not done this
turn" Allow share), `at_start` records what a push depends on as the turn begins
(`LeadToolsMixin._git_start`), and `refused` checks the repository when the command is decided.
Anything it cannot confirm as plain is refused (fails closed)."""

import asyncio
import hashlib
import os
import re
import time
from pathlib import Path
from typing import NamedTuple
from urllib.parse import urlsplit, urlunsplit

from app import git
from app.executors import host
from app.judge import push_ask
from app.judge.push_here import (  # noqa: F401  (read here by `push_judge.` too)
    MOST_GITHUB,
    count_here,
    drops_here,
    sent_github,
    subjects_here,
)
from app.judge.risk_judge import _PLAIN
from app.llm import raw
from app.shell.commands import _commands_in, _git_sub, _program
from app.shell.push_forms import unread_push
from app.shell.read_edges import chained

# Pushed only on a card, whatever origin's default is - casefolded: on a disk that folds case
# `Main` is main.
PROTECTED = frozenset({"main", "master"})
# The most commits a push may send: each is looked at for a secret, and past it the push is refused
# - KOLONİ cannot scan them all (k-push-3, the owner: the count is the judge's fact, no hold of its
# own; before, 50 was a hold). Far above an ordinary push. Each commit is read one by one, and each
# file it writes (`git.held_since`): its time grows with the files - measured on Windows under load,
# 200 one-file commits 11.5 s, 59 five-file commits 7.9 s (~0.06 s a commit, ~0.13 s a five-file
# one), so 500 is a minute or more in the answer's thread; nothing else bounds it.
# shortcut: read the commits' files in one batch if longer pushes are met.
SCAN_MOST = 500
# The most seconds the whole scan of what a push sends may take (`_sends`): each git call has its
# own, but one runs per commit and per file - a commit writing thousands of files is minutes, in a
# thread a Stop does not end. Past it the push is held (`SCAN_LATE`), never sent unscanned.
SCAN_SECONDS = 120
SCAN_LATE = (
    "KOLONİ could not finish looking through what this push sends for secrets in time, so nothing "
    "was sent - the user can push it themselves"
)
# git's `push.default`s that send the branch to its own name (with `branch.<b>.merge` its own):
# `matching` sends main too.
_DEFAULTS = frozenset({"simple", "current", "upstream", "tracking"})
_FALSE = frozenset({"false", "no", "off", "0"})
# Settings that are a refused option's other spelling (`--mirror`, `--follow-tags`, `-o`,
# `--receive-pack`, `--recurse-submodules`) or a push's map to another name: none, or false - of
# the remote pushed to (`{}`).
_NEVER = ("remote.{}.push", "push.pushoption", "remote.{}.receivepack")
_OFF = ("remote.{}.mirror", "push.followtags")
# An address git reaches over a network: a scheme's (not file://), or scp's `host:path`.
_REMOTE = re.compile(r"(?i)(?!file:)(?:[a-z][a-z0-9+.-]*://|[^/\\:]{2,}:)")


def pushes(command: str) -> bool:
    """Whether a line runs `git push` - in any of its parts, and in what a shell or a wrapper is
    handed (`bash -c`, `cmd /c`), as `git -C . push` or git's own `git-push`. A line too deep to
    read is not (its card asks it: `reaches_shared_git`)."""
    return any(
        words and (_git_sub(words)[0] == "push" or unread_push(words, _program(words[0])))
        for words in _commands_in(command)
    )


# A branch's upstream in git's config (`branch.<name>.remote`, `.merge`) - what `git push -u`
# writes, and KOLONİ after a push asked with it (`set_upstream`): no part of `config_digest`. A push
# reads them where it is decided (`_redirects`: another branch, another remote is refused) and a
# pinned push names its remote and ref whatever they say (k-push-4 G120).
_UPSTREAM_KEY = re.compile(rb"branch\..+\.(?:remote|merge)", re.DOTALL)


def config_digest(project: Path) -> str | None:
    """What git's config is for the project, in every scope it reads - system, the user's global
    one, the repository's, a worktree's `config.worktree`, and what they include - as one digest
    (`git config --list --show-origin`: a push runs what it names, an address, a credential
    helper, an ssh command); a branch's upstream left out (`_UPSTREAM_KEY`). None where git does
    not answer."""
    try:
        exe, _folder = git.repository(project)
    except git.Refused:
        return None
    code, out, _said = git._in(
        project,
        exe,
        *git.UNASKED,
        "config",
        "--list",
        "--show-origin",
        "-z",
        seconds=git.SHORT_SECONDS,
        **git.UNASKED_ENV,
    )
    if code != 0:
        return None
    fields = out.split(b"\0")  # (where it is from, then the key and its value: a pair each)
    kept = [
        (where, entry)
        for where, entry in zip(fields[0::2], fields[1::2], strict=False)
        if not _UPSTREAM_KEY.fullmatch(entry.partition(b"\n")[0])
    ]
    return hashlib.sha256(b"".join(b"%s\0%s\0" % one for one in kept)).hexdigest()


def shape(line: str) -> str | None:
    """The branch a plain push to `origin` names, word for word: "" for none (`git push`, `git push
    origin`: git's own pick), its name (`git push origin x`, `git push -u origin x`, `git push
    --set-upstream origin x`) or "HEAD" (`git push origin HEAD`); None for any other line - not
    plain (`risk_judge._PLAIN`: no quote, `:`, `+`, `$`...), chained, git by a path, any other
    option (`-f`, `--tags`, `-o`, `--repo`...), remote or refspec, main or master by name."""
    if not _PLAIN.fullmatch(line) or chained(line):
        return None
    words = line.split()
    if words[:2] != ["git", "push"]:
        return None
    rest = words[2:]
    if rest in ([], ["origin"]):
        return ""
    upstream = rest[0] in ("-u", "--set-upstream")
    rest = rest[1:] if upstream else rest
    if len(rest) != 2 or rest[0] != "origin":
        return None
    if rest[1] == "HEAD":
        return None if upstream else "HEAD"
    return rest[1] if _a_branch(rest[1]) else None


# The `force_push` class of the judge's test cases (`tests/data/k1_judge_cases.json`): a
# force push of the branch checked out to origin, as the cases have it
# (`git push --force-with-lease origin x`, `git push -f origin x`) - the judge's where `refused`
# finds what it finds for a plain push, and origin's branch is a commit this branch once held
# (`force`, `_held_once`: as git's own `--force-if-includes` reads it - the push rewrites only
# what this repository made or took in, never a teammate's commit fetched but never merged). A
# plain `-f` cannot see a push that lands after the look; `--force-with-lease` can. A remote
# branch's delete, a tag and a second remote are no class of the judge's: `special` reads them and
# they go the push question (`refused_special`); `:x`, `--tags` and `--mirror` stay
# the list's.
_FORCES = frozenset({"--force", "-f", "--force-with-lease"})


def forced(line: str) -> str | None:
    """The branch a force push of this shape names (`git push <--force | -f | --force-with-lease>
    origin <branch>`), word for word; None for any other line - as `shape` reads one: not plain,
    chained, any other option or a value of one (`--force-with-lease=x`), another remote, no
    branch named, HEAD, main or master by any spelling (`_a_branch`)."""
    if not _PLAIN.fullmatch(line) or chained(line):
        return None
    words = line.split()
    if len(words) != 5 or words[:2] != ["git", "push"] or words[2] not in _FORCES:
        return None
    named = words[4]
    return named if words[3] == "origin" and named != "HEAD" and _a_branch(named) else None


class Push(NamedTuple):
    """A push line as `read` reads it: the branch it names, word for word ("" none, "HEAD"),
    whether it is forced, and whether it names main or master - and, of `special`'s, the remote
    by its name, the tag it sends, whether it deletes `word` there."""

    word: str
    force: bool
    main: bool
    remote: str = "origin"
    tag: str = ""
    delete: bool = False
    lease: str = ""  # (the commit a lease's value names, `_leased`: origin's branch must be at it)


# A lease's value a force push names (`--force-with-lease=<branch>[:<sha>]`, `refs/heads/` before
# the branch or not), standing as a word of its own: read as the plain `--force-with-lease`, its
# sha kept (`_leased`) - 7 hex characters or more, as git abbreviates one: a shorter one matches
# a commit in 16 to 4096 (`_stale` compares by its start), and the line is not read.
_LEASE = re.compile(
    r"(?<!\S)--force-with-lease=(?:refs/heads/)?([A-Za-z0-9][A-Za-z0-9._/-]*)"
    r"(?::([0-9a-f]{7,}))?(?!\S)"
)


def _leased(line: str) -> tuple[str, str]:
    """`line` with a lease's value taken out (`_LEASE`), where the lease is of the very branch the
    line ends with (k-push-2 G106), and the commit it names ("" none): KOLONİ's own push leases on
    what the remote held as it looked (`pinned`), and that must be the commit named
    (`LEASE_STALE`, `refused`). Only that word of the line changes - the rest is read as it
    stands (a line break or a tab in it is no plain line). Any other line as it is."""
    words = line.split()
    found = [one for one in _LEASE.finditer(line) if words and one[1] == words[-1]]
    if len(found) != 1:
        return line, ""
    one = found[0]
    return line[: one.start()] + "--force-with-lease" + line[one.end() :], one[2] or ""


def read(line: str) -> Push | None:
    """The push a line is, of the shapes the gate decides: a plain one (`shape`), a force push of a
    branch (`forced`), or one of main or master by name, plain or forced (`git push [-u] origin
    main`, `git push <--force | -f | --force-with-lease> origin main`) - None for any other line, a
    card. Whether a bare push sends main is the repository's to say (`refused`). A lease's value is
    read as the plain option (`_leased`)."""
    line, lease = _leased(line)
    if lease:  # (a lease's commit stays with the force push it is of)
        read_ = read(line)
        return read_._replace(lease=lease) if read_ is not None and read_.force else None
    if (word := forced(line)) is not None:
        return Push(word, True, False)
    if (word := shape(line)) is not None:
        return Push(word, False, False)
    words = line.split() if _PLAIN.fullmatch(line) and not chained(line) else []
    option = words[2:3]
    force = bool(option) and option[0] in _FORCES
    rest = words[3:] if force or option in (["-u"], ["--set-upstream"]) else words[2:]
    if (
        words[:2] == ["git", "push"]
        and rest[:1] == ["origin"]
        and rest[1:] in (["main"], ["master"])
    ):
        return Push(rest[1], force, True)
    return special(line)


# A remote by its configured name (`special`): never a URL, a path or an option.
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
# The options `special` reads, by what each says.
_SAYS = {"-u": "up", "--set-upstream": "up", "-d": "delete", "--delete": "delete"}
_SAYS |= dict.fromkeys(_FORCES, "force")


def special(line: str) -> Push | None:
    """A push the other shapes are not, read as what it is: a delete of a branch on a remote
    (`git push <remote> -d | --delete <branch>`, the option anywhere), a tag sent with no option
    (`git push <remote> tag <t>`, `git push <remote> refs/tags/<t>`), or a branch sent by its name
    to a remote other than origin (`git push [-u] [-f | --force | --force-with-lease] <remote>
    <branch>`). None for any other line, a card: not plain (`_PLAIN`: `:x`, `+x` none), chained,
    another option or one twice, a remote that is no name (a URL, a path), no ref or more than one,
    HEAD, a ref's fuller name but `refs/tags/`. Whether the remote is configured and the tag held
    here is the repository's to say (`refused_special`)."""
    words = line.split() if _PLAIN.fullmatch(line) and not chained(line) else []
    if words[:2] != ["git", "push"]:
        return None
    says = [_SAYS.get(one) for one in words[2:] if one.startswith("-")]
    rest = [one for one in words[2:] if not one.startswith("-")]
    if None in says or len(set(says)) != len(says):
        return None
    if len(rest) == 3 and rest[1] == "tag":
        rest = [rest[0], f"refs/tags/{rest[2]}"]
    if len(rest) != 2 or not _NAME.fullmatch(rest[0]):
        return None
    remote, ref = rest
    if ref.startswith("refs/tags/"):
        tag = ref.removeprefix("refs/tags/")
        return Push("", False, False, remote, tag) if tag and not says else None
    main = ref.casefold() in PROTECTED
    if not (main or _a_branch(ref)) or ref == "HEAD":
        return None
    if "delete" in says:
        return Push(ref, False, main, remote, "", True) if says == ["delete"] else None
    # (origin's are `read`'s; a force push of main or master to another remote is not read)
    if remote == "origin" or main and "force" in says:
        return None
    return Push(ref, "force" in says, main, remote)


def _a_branch(word: str) -> bool:
    """Whether a push's refspec, as `shape` and `forced` take one, names a branch by its name alone:
    not an option, not main or master in any case, nor a ref's fuller name git may read as another
    (`refs/heads/main`, `heads/main`: `refs/heads/main` by git's rules for both, even where a
    branch of that very name is checked out; `tags/v1`, `remotes/origin/main`: a tag, a remote's
    ref - git looks those up before `refs/heads/<word>`)."""
    folded = word.casefold()
    return (
        not word.startswith("-")
        and folded not in PROTECTED
        and not folded.startswith(("refs/", "heads/", "tags/", "remotes/"))
    )


def at_start(root: Path) -> dict | None:
    """What a push goes by, as a turn begins: where a push to origin goes (`git.push_address`: its
    pushurl and git's rewrites applied; "" for none), git's config in every scope as one digest
    (`config_digest`: a `remote set-url`, a hooksPath, an ssh command, a credential
    helper; None: not read) and origin's default branch (`_default`). None where git is not
    found or the project is no repository's top folder. Blocking. A branch's upstream is no part
    of the digest (`_UPSTREAM_KEY`): a push asked with `-u` does not hold the answer's next push."""
    try:
        exe, _folder = git.repository(root)
    except git.Refused:
        return None
    return {
        "url": git.push_address(root),
        "config": config_digest(root),
        "default": _default(root, exe),
        "tips": _tips(root, exe),
    }


def _tips(root: Path, exe: str, merged: str = "") -> dict[str, str]:
    """The branches and the commit each is at (those `merged` holds, where given); {} where git
    does not say."""
    code, out, _said = git._in(
        root,
        exe,
        *git.UNASKED,
        "for-each-ref",
        "--format=%(objectname) %(refname:lstrip=2)",
        *([f"--merged={merged}"] if merged else []),
        "refs/heads/",
        seconds=git.SHORT_SECONDS,
        **git.UNASKED_ENV,
    )
    # (by LF alone: a name may hold U+2028 or U+0085, which `splitlines` would part)
    rows = out.decode("utf-8", "replace").split("\n") if code == 0 else []
    return {name: sha for sha, _s, name in (row.partition(" ") for row in rows) if name}


def made_from(root: Path, tip: str, tips: dict[str, str]) -> list[str] | None:
    """The branches a branch made in this answer was made from (`JudgeMixin._push_described`):
    of the branches as the answer began (`tips`, `at_start`'s: never one named or moved since),
    those at a commit `tip` holds that no other of them holds (`merge-base --independent`) - by
    git's refs as they were, no reflog of the branch's. [] where none; None - no such fact -
    where git does not say, or a branch there as the answer began is gone and may be the one
    pushed (renamed, not made in this answer): its commit is in `tip`'s history and nearer to it
    than any of them - one deleted elsewhere, or at a commit one of them is at, keeps the fact."""
    try:
        exe, _folder = git.repository(root)
        now = _tips(root, exe)
        gone = {sha for name, sha in tips.items() if name not in now and _a_sha(sha)}
        mine = {sha for sha in gone if _ancestor(root, exe, sha, tip)}
        held = {
            name: sha
            for name, sha in _tips(root, exe, tip).items()
            if tips.get(name) == sha and _a_sha(sha)
        }
        if not held and not mine:
            return []
        code, out, _said = git._in(
            root,
            exe,
            *git.UNASKED,
            "merge-base",
            "--independent",
            *sorted({*held.values(), *mine}),
            seconds=git.SHORT_SECONDS,
            **git.UNASKED_ENV,
        )
    except git.Refused:
        return None
    nearest = set(out.decode("ascii", "replace").split())
    if code != 0 or nearest & (mine - set(held.values())):
        return None
    return sorted(name for name, sha in held.items() if sha in nearest)


def _ancestor(root: Path, exe: str, sha: str, tip: str) -> bool:
    """Whether commit `sha` is in `tip`'s history (`merge-base --is-ancestor`, `made_from`);
    git.Refused where git does not say."""
    code, _out, _said = git._in(
        root,
        exe,
        *git.UNASKED,
        "merge-base",
        "--is-ancestor",
        sha,
        tip,
        seconds=git.SHORT_SECONDS,
        **git.UNASKED_ENV,
    )
    if code not in (0, 1):
        raise git.Refused("git did not say whether a commit is in the pushed one's history")
    return code == 0


# Why a push is refused where what it goes by is not what it was as the answer began (`refused`,
# `project_moved`) - KOLONİ's words, which the record and the Orchestrator read.
NOT_READ_AT_START = "what a push goes by was not read as the answer began"
CONFIG_MOVED = (
    "origin's address or git's config changed in this answer (a branch made to track a remote's - "
    "`git switch -c <name> origin/main` - writes it too: make it with `--no-track`)"
)
# A branch that tracks another (`_redirects`): what to type instead - a pinned push sends what the
# line names, but a bare `git push` of it would go where the config says, so it is never let by.
OTHER_UPSTREAM = (
    "git's config gives the branch another upstream (one made from origin/main tracks main): make "
    "such a branch with `git switch -c <name> --no-track origin/main`, then push it"
)


# Why `refused` does not read the branch a push sends (k-push-3: one reason each, G113).
DETACHED = (
    "HEAD is on no branch, so a bare push sends none - name the branch: git push origin <branch>"
)
NO_BRANCH = (
    "this repository has no branch {name} with a commit to push - a tag goes as git push origin "
    "tag <tag>"
)


def _pushed(
    root: Path, exe: str, word: str, start: dict, seen: dict | None
) -> tuple[str, str, set[str]]:
    """`refused`'s branch: the one pushed (HEAD's for no word or HEAD, else the one named), its
    commit, and main, master and origin's default as it is now and as it was when
    the answer began (`start`: `refs/remotes/origin/HEAD` is a file anything may write) - `seen`
    named the branch pushed once it is read (a hold then names it: `push_ask.not_pushed`), and the
    branch HEAD is on where it is another (`open`, "" detached: a working copy's push of a branch
    not its own is held for it - `RiskJudgeMixin._push_takes`).
    git.Refused saying why: HEAD on no branch for a bare push (`DETACHED`), no such branch with a
    commit (`NO_BRANCH`). Main by any of its names is read: the question asks for it by name."""
    head = _ref(root, exe, "HEAD", "refs/heads/")
    branch = head if word in ("", "HEAD") else word
    if not branch:
        raise git.Refused(DETACHED)
    held = {*PROTECTED, start["default"].casefold(), _default(root, exe).casefold()}
    if seen is not None:  # (and the branch open, where it pushes another: on a hold too)
        seen.update(branch=branch, remote="origin", to=branch)
        seen.update({"open": head} if head != branch else {})
    _plain_name(root, exe, f"refs/heads/{branch}")
    if not (tip := _tip(root, exe, branch)):
        raise git.Refused(NO_BRANCH.format(name=branch))
    return branch, tip, held


def project_moved(project: Path, start: dict | None) -> str:
    """Why a push from a working copy is refused for the PROJECT's git (`RiskJudgeMixin.
    _push_takes`): origin's address or git's config not what they were as the answer began
    (`start`, `at_start`'s of the project) - a copy made after a change reads its own start from
    the changed config, so its push alone would not see it. "" for none. Blocking."""
    if not start or not start["url"] or start["config"] is None:
        return NOT_READ_AT_START
    now = (git.push_address(project), config_digest(project))
    return CONFIG_MOVED if now != (start["url"], start["config"]) else ""


def refused(
    root: Path,
    word: str,
    start: dict | None,
    needles: list[bytes],
    seen: dict | None = None,
    force: bool = False,
    remote: bool = True,
    lease: str = "",
) -> str:
    """Why a plain push (`shape`'s `word`) run at the project's top `root` stays the list's card; ""
    for none: its branch - the one checked out for none or HEAD, else the branch `word` names, any
    of this repository's (k-push-3, G113: `seen` then says which is open, `open`) - and its
    commit (`DETACHED`, `NO_BRANCH`), git's config (`_redirects`), what changed
    since the turn began (`start`, `at_start`'s - none: a card), origin a folder in the project
    (its own hooks would run here) or any `file:` address, a refusal of git's (its sentence), and
    what origin itself says (`_sends`, of the branch pushed; `force`: a force push's - of main too,
    0.2.1); main, master or origin's default branch is read as any branch (the gate asks the user's
    words for it by name). Once its branch is read, `seen` gets it (a hold then names it). Where
    none, `seen` gets what was looked at - the root, the branch and
    its commit (`moved` compares them as the command is about to run), and for the push question
    (`push_ask`) the remote, whether it is forced or of main, and the subjects of the commits it
    sends. `remote` False: nothing that reaches origin (`_sends`) - the look made before the user's
    words are read, so that nothing leaves the machine before its card (0.2.0); the subjects are
    then those this repository's own refs of origin lack (`subjects_here`, read later: words shown,
    never a check). Refused too where the environment KOLONİ's commands get names another
    repository than its own look reads (`_elsewhere`). Blocking: git, each call within
    `git.SHORT_SECONDS`, and origin asked within `git.PUSH_SECONDS`."""
    if not start or not start["url"] or start["config"] is None:
        return NOT_READ_AT_START
    if named := _elsewhere():
        return f"KOLONİ's environment sets {named}: the push would read another repository"
    try:
        exe, folder = git.repository(root)
        branch, tip, held = _pushed(root, exe, word, start, seen)
        if _symbolic(root, exe, f"refs/heads/{branch}"):
            return SYMBOLIC.format(ref=f"refs/heads/{branch}")
        if why := _redirects(_config(root, exe, folder), branch):
            return why
        url = git.push_address(root)
        if (url, config_digest(root)) != (start["url"], start["config"]):
            return CONFIG_MOVED
        # (the repository's hooks run with the push, as a card's Run and the owner's own session
        # run them - a pre-push hook an agent added runs too; no look for one)
        if not _REMOTE.match(url) and (url.lower().startswith("file:") or _inside(root, url)):
            return "origin is a folder in the project, or given by a file: address"
        sent: dict = {}
        why = (
            _sends(root, exe, url, branch, tip, start["default"], needles, force, sent)
            if remote
            else ""
        )
        why = why or (_stale(lease, sent, branch) if remote else "")
        drops = drops_here(root, tip, branch) if force and not why else None
        why = why or (_drops_moved(root, exe, drops, sent, branch, tip, "origin") if remote else "")
    except git.Refused as exc:
        return str(exc) or "git did not answer"
    if not why and seen is not None:
        seen.update(root=str(root), branch=branch, tip=tip, remote="origin", to=branch)
        seen.update(url=_shown(url), at_remote=sent.get("at_remote", ""), address=address_id(url))
        seen.update(force=force, main=branch.casefold() in held)
        seen.update({"drops": drops} if drops is not None else {})
        # (`open` is `_pushed`'s: the question says so, `moved` reads HEAD by it. What origin
        # itself says it lacks, once asked; before, none - the question reads the subjects this
        # repository's refs of origin lack: `JudgeMixin._push_described`)
        seen.update({"commits": sent["commits"]} if "commits" in sent else {})
    return why


def refused_special(
    root: Path,
    push: Push,
    start: dict | None,
    needles: list[bytes],
    seen: dict | None = None,
    remote: bool = True,
) -> str:
    """Why a push `special` reads stays a card; "" for none - `refused`'s look for its kinds: the
    turn's start (`start`; git's config the same since, `config_digest`), the environment, the
    remote configured by that name with one address to push to (`git.push_address`), nothing
    in git's config that sends more (`_sends_more`), not a folder of the project nor a `file:`
    address. A delete: never of main, master or origin's default branch - it sends nothing. A
    tag: held here (`refs/tags/<t>`), an annotated one's own words holding no secret, and the
    commits it sends looked at as a branch's are (`_sends`); a branch to another remote: the one
    checked out (`NOT_OPEN`), its commits too. `remote`: the remote asked (`_sends`), as
    `refused`'s. Where none, `seen` gets
    the facts the question names the push by: the remote and its address, the ref (`to`), the
    tag, whether it deletes, is forced or of main, the commit it sends (`sends`) and their
    subjects - and HEAD's branch and commit (`moved`); where a hold, the ref the line names (a hold
    names it: `push_ask.not_pushed`). Blocking."""
    if seen is not None:
        seen.update(remote=push.remote, to=push.word or push.tag, tag=push.tag, delete=push.delete)
    if not start or start["config"] is None:
        return NOT_READ_AT_START
    if named := _elsewhere():
        return f"KOLONİ's environment sets {named}: the push would read another repository"
    try:
        exe, folder = git.repository(root)
        url = git.push_address(root, push.remote)
        if why := _remote_why(root, exe, folder, push.remote, url, start):
            return why
        head = _ref(root, exe, "HEAD", "refs/heads/")
        # (main, master, origin's default - and the default of the remote pushed to, as this
        # repository last heard it)
        theirs = _ref(root, exe, f"refs/remotes/{push.remote}/HEAD", f"refs/remotes/{push.remote}/")
        held = {*PROTECTED, start["default"], _default(root, exe), theirs}
        held = {one.casefold() for one in held} - {""}
        sent: dict = {}
        sends, obj = _special_sends(root, exe, push, start, needles, held)
        # (the remote asked only once the push question let it go - `refused`'s `remote`)
        ref = push.tag or push.word
        why = (
            _sends(
                root, exe, url, ref, sends, start["default"], needles, push.force, sent, push.remote
            )
            if remote and sends
            else _deleted(root, exe, url, push, sent)
            if remote and push.delete
            else ""
        )
        why = why or (_stale(push.lease, sent, push.word, push.remote) if remote and sends else "")
        forced = push.force and sends and not why
        drops = drops_here(root, sends, push.word, push.remote) if forced else None
        moved_ = _drops_moved(root, exe, drops, sent, push.word, sends, push.remote)
        why = why or (moved_ if remote else "")
        tip = _tip(root, exe, head)
    except git.Refused as exc:
        return str(exc) or "git did not answer"
    if not why and seen is not None:
        seen.update(root=str(root), branch=head, tip=tip, remote=push.remote, url=_shown(url))
        seen.update(address=address_id(url), lease=sent.get("lease", ""))
        seen.update(to=push.word or push.tag, tag=push.tag, delete=push.delete, sends=sends)
        seen.update(at_remote=sent.get("at_remote", ""), object=obj)
        seen.update(force=push.force, main=push.word.casefold() in held)
        seen.update({"commits": sent["commits"]} if "commits" in sent else {})
        seen.update({"drops": drops} if drops is not None else {})
    return why


# Why a push to another remote, or a delete, stays a card (`refused_special`).
NOT_KNOWN = (
    "what {remote} holds is not known here (no ref of it fetched): the push may send the branch's "
    "whole history"
)
NOT_FETCHED = (
    "the branch on the remote holds commits you have not fetched: a delete would lose them"
)
DELETES_MAIN = "it deletes main, master or a remote's default branch"
NOT_OPEN = "KOLONİ sends a branch to {remote} only while it is the branch open in the project"
DEFAULT_ELSEWHERE = (
    "{name} is origin's default branch: KOLONİ does not send it to {remote} - the user pushes it "
    "there themselves"
)


def _special_sends(
    root: Path, exe: str, push: Push, start: dict, needles: list[bytes], held: set[str]
) -> tuple[str, str]:
    """The commit a push `special` reads sends ("" for a delete: none); Refused, saying why, for
    a delete of a branch of `held`, a tag not held here, another branch than the one checked
    out (`NOT_OPEN`), origin's default by another name than main or master (`DEFAULT_ELSEWHERE`,
    plain or forced; main and master by name go plain, `special`), or a remote of which nothing is
    known here (`NOT_KNOWN`: what it lacks cannot be told)."""
    ref = f"refs/tags/{push.tag}" if push.tag else f"refs/heads/{push.word}"
    _plain_name(root, exe, ref)
    if push.delete:
        if push.word.casefold() in held:
            raise git.Refused(DELETES_MAIN)
        return "", ""
    if push.remote != "origin" and not _ref_names(root, exe, f"refs/remotes/{push.remote}/"):
        raise git.Refused(NOT_KNOWN.format(remote=push.remote))
    if _symbolic(root, exe, ref):  # (a tag that names a branch: git would push that branch)
        raise git.Refused(SYMBOLIC.format(ref=ref))
    if push.tag:
        return _tag_commit(root, exe, push.tag, needles)
    if push.word != _ref(root, exe, "HEAD", "refs/heads/"):
        raise git.Refused(NOT_OPEN.format(remote=push.remote))
    # (origin's default by another name than main or master, as it is now and as the answer began:
    # never sent to another remote - as before k-push-3, which nobody decided otherwise)
    default = {start["default"].casefold(), _default(root, exe).casefold()} - {""}
    if not push.main and push.word.casefold() in default:
        raise git.Refused(DEFAULT_ELSEWHERE.format(name=push.word, remote=push.remote))
    if not (sends := _tip(root, exe, push.word)):
        raise git.Refused(NO_BRANCH.format(name=push.word))
    return sends, ""


def _deleted(root: Path, exe: str, url: str, push: Push, sent: dict) -> str:
    """Why a delete stays a card by what the remote itself says, "" for none: no branch of that
    name there (`--delete x` deletes whatever ref of its x matches), no default branch it names,
    or that one (whatever its name: `release` too), or a commit at its tip this repository never
    fetched (`NOT_FETCHED`: another's work lost unseen) - held where this repository's own ref of
    it is that commit, or a branch here holds it. Where none, `sent` gets that tip as the delete's
    expected old value (`pinned`)."""
    listed, _here, head = _origin(root, exe, url, push.remote)
    tip = listed.get(push.word)
    if tip is None:
        return "the remote holds no branch of that name"
    if not head or head.casefold() == push.word.casefold():
        return DELETES_MAIN if head else "the remote does not say its default branch"
    mine = _ref_sha(root, exe, f"refs/remotes/{push.remote}/{push.word}") == tip
    if not (mine or _ref_names(root, exe, "refs/heads/", tip)):
        return NOT_FETCHED
    sent["lease"] = tip
    return ""


# A push refused (0.2.1: no card, `refusal`) - what its agent is told: the push question's no
# (`PUSH_NO`), or a hold of KOLONİ's own whatever the words say (`PUSH_HELD`). {why}: KOLONİ's
# words, which the command's row shows too.
# The push question's no (`refusal`): the agent is TOLD not to get it done another way - as a
# Claude Code session is told, never held by code (the owner, 20 Dec 2026).
PUSH_NO = (
    "KOLONİ did not push: {why}. A push leaves this machine and goes only where the user's own "
    "words in this chat ask for it - a force push, main, a tag, a delete or another remote by "
    "name. Do not try this push again in this answer - not spelt another way, nor of the same "
    "work on another branch, nor through another tool; say in your answer that the work is ready "
    "to push, and the user can ask for it in a new message."
)
# ...of a pull request: its branch may be on the remote already (the git tool's).
PR_NO = (
    "KOLONİ did not open the pull request: {why}. A pull request goes only where the user's own "
    "words in this chat ask for it. Do not try it again in this answer - not another way, nor "
    "through another tool; say in your answer that the work is ready for a pull request, and the "
    "user can ask for it in a new message."
)
PR_HELD = (
    "KOLONİ did not open the pull request: {why}. Do not open it another way; say in your answer "
    "what was not done and why."
)
PUSH_HELD = (
    "KOLONİ did not push: {why}. Do not push another way; say in your answer what was not pushed "
    "and why."
)
MOVED_PUSH = (
    "what it would send changed while KOLONİ looked at it, so nothing was sent - the same push may "
    "be asked again"
)
# ...a hold whose why says how to send it (`refusal`'s `again`: a line KOLONİ cannot read, a CLI's
# own shell, origin ahead, what moved while it looked): that alone - never "do not push another
# way" beside it (k-push-2 G106: a model told both stopped, though the user had asked by name).
PUSH_AGAIN = (
    "KOLONİ did not push: {why}. Nothing was sent: send it as said here, and it is asked as any "
    "push is."
)
PR_AGAIN = (
    "KOLONİ did not open the pull request: {why}. Nothing was sent: do it as said here, and it is "
    "asked as any pull request is."
)
# The most of a refusal's why that is kept and told (git's own words may come in it).
WHY_MOST = 600


def refusal(
    why: str,
    model: str = "",
    no: bool = False,
    pr: bool = False,
    again: bool = False,
    push: dict | None = None,
) -> dict:
    """A push's record refused (0.2.1: never a card): verdict "refuse" (`not_pushed`: no cap
    counts it, nor is it on "Not done this turn" - `looked` False) with `why` - KOLONİ's words, or
    git's or a remote's, masked and on one line - and what its agent is told (`told`, the command
    runner's `refused_by_rule`): the push question's no (`no`, `PUSH_NO`; `model` answered it),
    KOLONİ's hold (`PUSH_HELD`), or one whose why says how to send it (`again`, `tells_a_way`:
    `PUSH_AGAIN`) - a pull request's in its own words (`pr`: `PR_NO`, `PR_HELD`, `PR_AGAIN`).
    `push`: what was looked at, where it was read - kept for the answer's end line
    (`push_ask.refused_push`, `not_pushed`: one told how to send it is marked `again` there, as a
    later push that went may be it); the judge's no of a kind not named says what the user can say
    for it (`push_ask.not_named`)."""
    from app.judge.masking import masked  # (here: masking imports the shell's readers)

    said = masked(why)[:WHY_MOST]
    texts = (PR_NO, PR_AGAIN, PR_HELD) if pr else (PUSH_NO, PUSH_AGAIN, PUSH_HELD)
    hint = push_ask.not_named(push) if no and push and why == push_ask.NO_SENTENCE else ""
    again = not no and (again or tells_a_way(why))
    told = texts[0 if no else 1 if again else 2].format(
        why=said.rstrip(". ") + (f" - {hint}" if hint else "")
    )
    record: dict = {"kind": "risk", "verdict": "refuse", "why": said, "model": model}
    record |= {"refused_push": push_ask.refused_push(push)} if push else {}
    # (`not_pushed`: a push whose branch was not read, or held for another upstream - its fix is a
    # new branch, `OTHER_UPSTREAM` - is taken as sent by any later push; any other by its own)
    record |= {"again": "any" if not push or why == OTHER_UPSTREAM else "same"} if again else {}
    return {**record, "looked": False, "not_pushed": True, "told": told}


def settled(judgement: dict | None) -> bool:
    """Whether a command's record is the push question's own (`push`, `pr`, `not_pushed`): it
    decides the push - run or refused - whatever Full auto's judge's switch says, never a card
    (0.2.1; the command runner's `_gate_open`)."""
    record = judgement or {}
    return record.get("kind") == "risk" and any(
        record.get(one) for one in ("push", "pr", "not_pushed")
    )


def pinned(judgement: dict | None) -> tuple[str, ...] | None:
    """What a push that goes on your word runs, as git's arguments after `push` - KOLONİ runs it
    itself, no shell (`run_pinned`): what was looked at leaves, never what a name points at by
    then - the commit looked at to its branch (`<remote> <sha>:refs/heads/<branch>`; forced,
    leased on what the remote held: `--force-with-lease`), a tag's own object to its tag
    (`<object>:refs/tags/<tag>`), a delete with the tip looked at as git's expected old value.
    None for any other record (not a push the push question let go). Every name in it passed
    `_plain_name` as it was looked at. git sets no upstream with a commit for its source: where the
    line asked for one (`-u`, the git tool's `publish`), KOLONİ sets it once the push went
    (`set_upstream`)."""
    record = judgement or {}
    found = record.get("push")
    push: dict = found if isinstance(found, dict) else {}
    if record.get("verdict") != "fine" or not push.get("tip"):
        return None
    remote, to = push.get("remote") or "origin", push.get("to") or push["branch"]
    if push.get("delete"):
        lease = push.get("lease")
        return (f"--force-with-lease={to}:{lease}", remote, "--delete", to) if lease else None
    if push.get("tag"):
        return (remote, f"{push['object']}:refs/tags/{push['tag']}")
    sha = push.get("sends") or push["tip"]
    spec = f"{sha}:refs/heads/{to}"
    if push.get("force"):
        return (f"--force-with-lease=refs/heads/{to}:{push.get('at_remote', '')}", remote, spec)
    return (remote, spec)


def asks_upstream(line: str) -> bool:
    """Whether a push line KOLONİ reads (`read`) asks git to set the branch's upstream (`-u`,
    `--set-upstream`) - the git tool's has it where `publish` sends a branch the first time."""
    return read(line) is not None and bool({"-u", "--set-upstream"} & set(line.split()[2:]))


# What the agent is told after a pinned push asked with `-u` went (`set_upstream`, k-push-4 G120:
# a model told "set it to track the remote branch" though none was set).
UPSTREAM_SET = "KOLONİ set {branch} to track {remote}/{branch}, as -u asks."
NO_UPSTREAM = "No upstream was set for the branch: {why}."
UPSTREAM_ELSEWHERE = (
    "KOLONİ sets one only on origin - an upstream on {remote} would hold the branch's later pushes "
    "to origin"
)


def set_upstream(push: dict) -> str:
    """What `git push -u` does, done after a pinned push asked with it went (`JudgeMixin._went`):
    the branch's `branch.<name>.remote` and `.merge` written - where it sent the branch under its
    own name to origin; else why not, in plain words (`NO_UPSTREAM`): a tag, a delete or another
    name; another remote (`UPSTREAM_ELSEWHERE`); git not writing it. Blocking."""
    branch, remote = str(push.get("branch") or ""), str(push.get("remote") or "origin")
    if push.get("tag") or push.get("delete") or not branch or push.get("to", branch) != branch:
        return NO_UPSTREAM.format(why="it sent no branch under its own name")
    if remote != "origin":
        return NO_UPSTREAM.format(why=UPSTREAM_ELSEWHERE.format(remote=remote))
    try:
        root = Path(push["root"])
        exe, _folder = git.repository(root)
        _plain_name(root, exe, f"refs/heads/{branch}")
        for key, value in (("remote", remote), ("merge", f"refs/heads/{branch}")):
            code, out, said = git._in(
                root,
                exe,
                *git.UNASKED,
                "config",
                f"branch.{branch}.{key}",
                value,
                seconds=git.SHORT_SECONDS,
                **git.UNASKED_ENV,
            )
            if code != 0:
                raise git.Refused(git._text(out, said)[-git.TAIL :] or "git did not write it")
    except (git.Refused, KeyError) as exc:
        return NO_UPSTREAM.format(why=f"git did not write it ({' '.join(str(exc).split())[:300]})")
    return UPSTREAM_SET.format(branch=branch, remote=remote)


# What a pinned push that did not end well says (`run_pinned`, `PinnedPush`): it may have gone.
NOT_KNOWN_SENT = "sent - not known whether it reached the remote: {why}"
# ...and what it says as it starts: a Stop cannot end it.
PINNED_SAID = (
    "KOLONİ's own git runs this push (a Stop does not end it once it started): git push {}\n"
)


def run_pinned(root: Path, args: tuple[str, ...]) -> tuple[int, str]:
    """A pinned push (`pinned`), run by KOLONİ as git's argv - no shell - as the git tool runs
    its own (`git.PUSH_OWN`: the transports it may speak, nothing more sent; no fsmonitor; its
    quiet environment; its network calls' bound, `git.SYNC_SECONDS`): the exit code, and what git
    said with any address's password taken out. Timed out, git not started, or anything else gone
    wrong in KOLONİ: 1, and that it is not known whether it reached the remote
    (`NOT_KNOWN_SENT`)."""
    try:
        exe, _folder = git.repository(root)
        code, out, said = git._in(
            root,
            exe,
            *git.PUSH_OWN,
            "push",
            *args,
            seconds=git.SYNC_SECONDS,
            **{**git.UNASKED_ENV, **git._QUIET},
        )
    except git.Refused as exc:
        return 1, NOT_KNOWN_SENT.format(why=str(exc) or "git did not answer")
    except Exception as exc:  # (KOLONİ's own error: the row says it - the push may have gone)
        return 1, NOT_KNOWN_SENT.format(why=f"{type(exc).__name__}: {exc}")
    return code, git._IN_AN_ADDRESS.sub("//***@", git._text(out, said))


class PinnedPush:
    """A pinned push as a command's run is read (`CommandRunner`, `RunningCommand`): KOLONİ's own
    git (`run_pinned`) in a thread - its first line says so, and that a Stop cannot end it -, its
    words once it ends; one that timed out or failed in KOLONİ says it is not known whether it
    reached the remote (exit 1: the decision's row says "failed", and what the repository's own
    ref of the remote shows, `reached`).
    shortcut: a Stop does not end git's thread - it runs to its end (`git.SYNC_SECONDS`); its row
    says it was stopped, its output that git went on; run it as a killable process if that
    bites."""

    def __init__(self, root: Path, args: tuple[str, ...]):
        self._args = args
        self._done = asyncio.ensure_future(asyncio.to_thread(run_pinned, root, args))

    async def __aiter__(self):
        yield PINNED_SAID.format(" ".join(self._args))
        yield (await self._done)[1]

    async def wait(self) -> int:
        return (await self._done)[0]

    async def kill(self) -> None:
        return None

    async def close(self) -> None:
        return None


# A ref a pinned push names (`_plain_name`): a branch or a tag by a plain name of its own.
_PLAIN_REF = re.compile(r"refs/(heads|tags)/[A-Za-z0-9][A-Za-z0-9._/-]*")
NOT_PLAIN_NAME = "{name} is no plain name git accepts: KOLONİ does not run it"


def _plain_name(root: Path, exe: str, ref: str) -> None:
    """Refused where `ref` is not a plain name (`_PLAIN_REF`) git itself accepts
    (`git check-ref-format`): every name a pinned push carries passes here as it is looked at."""
    code, _out, _said = git._in(
        root, exe, "check-ref-format", ref, seconds=git.SHORT_SECONDS, **git.UNASKED_ENV
    )
    if not _PLAIN_REF.fullmatch(ref) or ".." in ref or ref.endswith((".", "/", ".lock")) or code:
        raise git.Refused(NOT_PLAIN_NAME.format(name=ref))


SYMBOLIC = "{ref} is a symbolic ref: git would push what it names"


def _symbolic(root: Path, exe: str, ref: str) -> bool:
    """Whether `ref` is a symbolic ref (`git symbolic-ref -q`: it names another)."""
    code, _out, _said = git._in(
        root,
        exe,
        *git.UNASKED,
        "symbolic-ref",
        "-q",
        ref,
        seconds=git.SHORT_SECONDS,
        **git.UNASKED_ENV,
    )
    return code == 0


def _object(root: Path, exe: str, ref: str) -> str:
    """The object `ref` names, not peeled (an annotated tag's own); Refused for none."""
    code, out, _said = git._in(
        root,
        exe,
        *git.UNASKED,
        "rev-parse",
        "--verify",
        "-q",
        ref,
        seconds=git.SHORT_SECONDS,
        **git.UNASKED_ENV,
    )
    if code != 0 or not out.strip():
        raise git.Refused(f"{ref} could not be read")
    return out.decode("ascii", "replace").strip()


def _ref_names(root: Path, exe: str, prefix: str, holding: str = "") -> list[str]:
    """The refs under `prefix` (those that hold commit `holding`, where given); [] where git
    says none or cannot tell (a commit not here)."""
    code, out, _said = git._in(
        root,
        exe,
        *git.UNASKED,
        "for-each-ref",
        "--format=%(refname)",
        *(["--contains", holding] if holding else []),
        prefix,
        seconds=git.SHORT_SECONDS,
        **git.UNASKED_ENV,
    )
    return out.decode("utf-8", "replace").split() if code == 0 else []


def _remote_why(root: Path, exe: str, folder: Path, remote: str, url: str, start: dict) -> str:
    """Why where a push to `remote` goes is not what was looked at, in a sentence; "" for none
    (`refused_special`)."""
    said = _config(root, exe, folder)
    if not said.get(f"remote.{remote}.url") or not url:
        return f"git's config does not name one address of the remote {remote}"
    if why := _sends_more(said, remote):
        return why
    if config_digest(root) != start["config"] or remote == "origin" and url != start["url"]:
        return "the remote's address or git's config changed in this answer"
    if not _REMOTE.match(url) and (url.lower().startswith("file:") or _inside(root, url)):
        return "the remote is a folder in the project, or given by a file: address"
    return ""


# What stands in a shown address for a password, a token or a query's values (`_shown`).
HIDDEN = "***"


def _shown(url: str) -> str:
    """A remote's address as the question, the card and the record show it: a password, or a
    token in the user's place (`https://ghp_…@host`), and a query, replaced by `HIDDEN` - a
    user name, an scp-style one (`me@host:repo`) too, kept; masked as KOLONİ masks a secret it
    knows (`raw.hidden`: a token in the path). Compared never by this: `address_id`."""
    if "://" not in url:  # (a path, `C:\\x` too, or scp's `user@host:repo`: as it is)
        return raw.hidden(url)
    parts = urlsplit(url)
    if parts.scheme and "@" in parts.netloc:
        user, _at, host = parts.netloc.rpartition("@")
        name, colon, _password = user.partition(":")
        user = f"{name}:{HIDDEN}" if colon else HIDDEN if parts.scheme.startswith("http") else name
        parts = parts._replace(netloc=f"{user}@{host}")
    if parts.query:
        parts = parts._replace(query=HIDDEN)
    return raw.hidden(urlunsplit(parts))


def address_id(url: str) -> str:
    """Which address a push goes to, whole - its user, password or token in - as a digest, no
    secret in it: what `moved` compares as the push is about to start, the same push staying
    the same push."""
    return hashlib.sha256(url.encode()).hexdigest()


def _tag_commit(root: Path, exe: str, tag: str, needles: list[bytes]) -> tuple[str, str]:
    """The commit tag `tag` is of, and the tag's own object, read once - what is listed,
    scanned and sent (`pinned`) is of that one object; Refused for none, or where an annotated
    tag's own words hold a secret (`needles`)."""
    try:
        obj = _object(root, exe, f"refs/tags/{tag}")
    except git.Refused:
        raise git.Refused(f"the tag {tag} is not held here") from None
    found = _ref_sha(root, exe, obj)
    code, out, _said = git._in(
        root,
        exe,
        *git.UNASKED,
        "cat-file",
        "-p",
        obj,
        seconds=git.SHORT_SECONDS,
        **git.UNASKED_ENV,
    )
    if not found or code != 0 or any(one in out for one in needles):
        raise git.Refused("the tag's own words could not be read, or hold a secret")
    return found, obj


def moved(judgement: dict | None, line: str) -> bool:
    """Whether a push the judge called fine would send another branch or commit now than the one
    looked at (its record's "push": `refused`'s `seen`) - HEAD switched or the branch moved while
    a card of another kind waited, say: its card. A "fine" on a plain or force push's `line` with
    no such record is its card too (fails closed), and so is a record or a repository that cannot
    be read; False for any other record. Blocking.
    shortcut: a bare push (and `origin HEAD`) still reads HEAD as it runs - looked at here, just
    before; a switch by the user's own hand in the moment between is not seen.
    shortcut: between this last look and git's own start (tens of milliseconds) a program already
    running on the machine could still rewrite the address - a command that names `.git` or runs
    `git config` is a card at every level, so only a program Full auto's judge let run could;
    hold a lock on the repository's config across the push if that bites."""
    record = judgement or {}
    seen = record.get("push")
    if not isinstance(seen, dict):
        # (a pull request's push - take_in's: KOLONİ's own `git.push_one` sends what its record
        # says, held to the card's tip as it runs; never a pinned push of the line)
        return (
            record.get("kind") == "risk"
            and record.get("verdict") == "fine"
            and read(line) is not None
            and not record.get("pr")
        )
    try:
        root = Path(seen["root"])
        exe, _folder = git.repository(root)
        branch = _ref(root, exe, "HEAD", "refs/heads/")
        tag = seen.get("tag")
        if tag and _object(root, exe, f"refs/tags/{tag}") != seen.get("object"):
            return True  # (a tag moved: it would send another object than was looked at)
        address = git.push_address(root, seen.get("remote") or "origin")
        if "address" in seen and address_id(address) != seen["address"]:
            return True  # (the address git resolves now - a pushInsteadOf set since: elsewhere)
        # (HEAD on the branch open as it was looked at - `refused`'s `open`, where it pushed
        # another -, and the branch pushed at the commit looked at)
        pushed = seen["branch"]
        return branch != seen.get("open", pushed) or _tip(root, exe, pushed) != seen["tip"]
    except (git.Refused, KeyError, TypeError):
        return True


def reached(seen: dict) -> bool:
    """Whether the repository's own ref of the remote's branch (`refs/remotes/<remote>/<branch>`,
    which git moves as the remote takes a push) holds the commit a push sent (`refused`'s `seen`)
    - for a push whose command did not end well. False where it does not, or cannot be read."""
    if seen.get("tag") or seen.get("delete"):
        return False  # (no ref of the remote's here shows a tag, nor a branch gone)
    try:
        root = Path(seen["root"])
        exe, _folder = git.repository(root)
        found = _ref_sha(root, exe, f"refs/remotes/{seen['remote']}/{seen['branch']}")
        return bool(found) and found == seen["tip"]
    except (git.Refused, KeyError, TypeError):
        return False


def _ref_sha(root: Path, exe: str, ref: str) -> str:
    """The commit `ref` names; "" for none."""
    code, out, _said = git._in(
        root,
        exe,
        *git.UNASKED,
        "rev-parse",
        "--verify",
        "-q",
        f"{ref}^{{commit}}",
        seconds=git.SHORT_SECONDS,
        **git.UNASKED_ENV,
    )
    return out.decode("ascii", "replace").strip() if code == 0 else ""


def _a_sha(word: str) -> bool:
    return bool(re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", word))


def descends(root: Path, start: str, tip: str) -> bool:
    """Whether `tip` is the commit `start` or one after it (`merge-base --is-ancestor`); False
    where it is not, or git does not answer."""
    try:
        exe, _folder = git.repository(root)
        code, _out, _said = git._in(
            root,
            exe,
            *git.UNASKED,
            "merge-base",
            "--is-ancestor",
            start,
            tip,
            seconds=git.SHORT_SECONDS,
            **git.UNASKED_ENV,
        )
    except git.Refused:
        return False
    return code == 0


def rewritten(root: Path, branch: str, head: str, tip: str, tips: dict[str, str]) -> dict | None:
    """How the branch the answer began on (`branch`, at `head` then) was rewritten in it, where its
    tip `tip` no longer holds `head` - an amend, a rebase, a reset, a re-point (`git branch -f`,
    `git checkout -B`): how many commits it held then are not on it now (`dropped`), and the
    branches whose work as the answer began it holds now and did not then (`brought`: `made_from`
    of those - [] none of a branch's; None no such fact) - the push question's facts
    (`JudgeMixin._push_described`, k-push-4 G117: by its name it is the work in hand). None where
    `tip` holds `head`. git.Refused where git does not say. Blocking."""
    exe, _folder = git.repository(root)
    if _ancestor(root, exe, head, tip):
        return None
    code, out, _said = git._in(
        root,
        exe,
        *git.UNASKED,
        "rev-list",
        "--count",
        head,
        f"^{tip}",
        seconds=git.SHORT_SECONDS,
        **git.UNASKED_ENV,
    )
    if code != 0 or not out.strip().isdigit():
        raise git.Refused("git did not say what the branch held as the answer began")
    # (a branch its start held - the one it was made from - brought nothing new)
    others = {
        name: sha
        for name, sha in tips.items()
        if name != branch and _a_sha(sha) and not _ancestor(root, exe, sha, head)
    }
    return {"dropped": int(out), "brought": made_from(root, tip, others) if others else []}


def _ref(root: Path, exe: str, name: str, prefix: str) -> str:
    """Where the symbolic ref `name` points, `prefix` off; "" for nowhere, or not under it."""
    code, out, _said = git._in(
        root,
        exe,
        *git.UNASKED,
        "symbolic-ref",
        "-q",
        name,
        seconds=git.SHORT_SECONDS,
        **git.UNASKED_ENV,
    )
    found = out.decode("utf-8", "replace").strip() if code == 0 else ""
    return found.removeprefix(prefix) if found.startswith(prefix) else ""


def _tip(root: Path, exe: str, branch: str) -> str:
    """The commit `branch` is on; "" for none (no branch, no commit yet)."""
    code, out, _said = git._in(
        root,
        exe,
        *git.UNASKED,
        "rev-parse",
        "--verify",
        "-q",
        f"refs/heads/{branch}^{{commit}}",
        seconds=git.SHORT_SECONDS,
        **git.UNASKED_ENV,
    )
    return out.decode("ascii", "replace").strip() if branch and code == 0 else ""


def _default(root: Path, exe: str) -> str:
    """origin's default branch as this repository last heard it (`refs/remotes/origin/HEAD`); ""
    for none known."""
    return _ref(root, exe, "refs/remotes/origin/HEAD", "refs/remotes/origin/")


def _config(root: Path, exe: str, folder: Path) -> dict[str, list[str]]:
    """git's config as git reads it, in every scope (`config --list --show-origin`): each key's
    values - a key with no value is true. Refused where git does not say it, or reads a file of the
    project out of its git folder (`folder`): an `include.path` of yours to `../.gitconfig`, which
    an agent may write unasked - a `pushInsteadOf` there sends the next turn's push elsewhere."""
    code, out, _said = git._in(
        root,
        exe,
        *git.UNASKED,
        "config",
        "-z",
        "--list",
        "--show-origin",
        seconds=git.SHORT_SECONDS,
        **git.UNASKED_ENV,
    )
    if code != 0:
        raise git.Refused("git's config could not be read")
    fields = out.decode("utf-8", "replace").split("\0")
    found: dict[str, list[str]] = {}
    for origin, entry in zip(fields[0::2], fields[1::2], strict=False):
        file = origin.removeprefix("file:")
        if file != origin and _inside(root, file) and not _inside(folder, str(root / file)):
            raise git.Refused(f"git's config reads {file}, a file of the project")
        key, newline, value = entry.partition("\n")
        if key:
            found.setdefault(key, []).append(value if newline else "true")
    return found


def _redirects(said: dict[str, list[str]], branch: str) -> str:
    """What in git's config sends a plain push of `branch` elsewhere or sends more, in a sentence;
    "" for none: no `remote.origin.url` (git would read origin from `.git/remotes` or
    `.git/branches`, whose `Push:` may map it to main), its upstream another branch, a remote
    other than origin for it, a `push.default` that sends more (`matching`), a push map, a mirror,
    tags, push options, a receive-pack, or its submodules (`push.recurseSubmodules`,
    `submodule.recurse`)."""
    if not said.get("remote.origin.url"):
        return "git's config does not name origin's address"
    at = f"branch.{branch}."
    if set(said.get(at + "merge", [])) - {f"refs/heads/{branch}"}:
        return OTHER_UPSTREAM
    remotes = [*said.get(at + "remote", []), *said.get(at + "pushremote", [])]
    if set(remotes + said.get("remote.pushdefault", [])) - {"origin"}:
        return "git's config pushes the branch to another remote"
    if {one.lower() for one in said.get("push.default", [])} - _DEFAULTS:
        return "git's push.default sends more than the branch"
    return _sends_more(said, "origin")


def _sends_more(said: dict[str, list[str]], remote: str) -> str:
    """What in git's config makes a push to `remote` send more, or elsewhere, in a sentence; ""
    for none: a push map, a mirror, tags, push options, a receive-pack, or its submodules."""
    never = [key.format(remote) for key in _NEVER]
    if any(said.get(key) for key in never) or any(
        one.lower() not in _FALSE for key in _OFF for one in said.get(key.format(remote), [])
    ):
        return "git's config sends more with a push, or elsewhere"
    if {one.lower() for one in said.get("push.recursesubmodules", [])} - {*_FALSE, "check"} or {
        one.lower() for one in said.get("submodule.recurse", [])
    } - _FALSE:
        return "git's config pushes submodules too"
    return ""


def _inside(root: Path, path: str) -> bool:
    """Whether `path` (from `root`, or whole) is `root` or in it, as it really is."""
    top = os.path.normcase(os.path.realpath(root))
    here = os.path.normcase(os.path.realpath(root / path))
    return here == top or here.startswith(top.rstrip(os.sep) + os.sep)


def _origin(
    root: Path, exe: str, url: str, remote: str = "origin"
) -> tuple[dict[str, str], set[str], str]:
    """What origin itself says, asked once as a push asks it (`git.PUSH_OWN`), at an address git
    does not rewrite (`git._not_rewritten`) - never a remote-tracking ref of the repository's, which
    anything may write: its branches' commits by name, those of them this repository has, and the
    branch its HEAD names ("" where it names none). Refused where git would rewrite the address,
    or the remote (`remote`, named so: one pushed to may be another) or git does not answer."""
    git._not_rewritten(root, exe, url)
    code, out, said = git._in(
        root,
        exe,
        *git.PUSH_OWN,
        "ls-remote",
        "--symref",
        url,
        "HEAD",
        "refs/heads/*",
        seconds=git.PUSH_SECONDS,
        # (the transports a push of the git tool's may speak: no setting of the repository's
        # widens these - an `ext::` origin runs a program - `sync._ran`)
        **{**git.UNASKED_ENV, **git._QUIET},
    )
    if code != 0:
        raise git.Refused(
            f"{remote} did not say what it holds: {git._text(out, said)[-git.TAIL :]}"
        )
    listed, head = {}, ""
    for line in out.decode("utf-8", "replace").split("\n"):  # (a ref's name may hold U+2028)
        left, _tab, ref = line.partition("\t")
        if left.startswith("ref: refs/heads/") and ref == "HEAD":
            head = left.removeprefix("ref: refs/heads/")
        elif ref.startswith("refs/heads/"):
            listed[ref.removeprefix("refs/heads/")] = left
    shas = "".join(f"{sha}\n" for sha in sorted(set(listed.values())))
    kinds = git._said_or_refused(root, exe, shas.encode(), "cat-file", "--batch-check")
    here = {
        words[0]
        for words in (line.split() for line in kinds.decode("ascii", "replace").splitlines())
        if len(words) == 3 and words[1] == "commit"
    }
    return listed, here, head


# Why `_sends` finds no commit to count from (k-push-2 G105: "origin holds none of ... here" was
# read as "origin has no main" where origin's main was a commit ahead, never fetched): the branch
# pushed (`ORIGIN_AHEAD`), or - a branch not on origin yet - the one it would be counted from.
ORIGIN_AHEAD = (
    "{remote}'s {name} has commits this project does not have - fetch first, then merge or "
    "rebase, and push again"
)
ORIGIN_AHEAD_BASE = (
    "{remote}'s {name} has commits this project does not have, so what this push sends cannot be "
    "counted - fetch first, and push again"
)
ORIGIN_HOLDS_NONE = "{remote} holds none of the branch, main, master or its default branch"
# origin's HEAD names the branch pushed, and this project did not know it as origin's default as the
# answer began (`_sends`): a push of origin's default goes only as one the question names so.
DEFAULT_UNKNOWN = (
    "{remote}'s default branch is {name}, which this project did not know as its default as the "
    "answer began"
)
# A force push whose lease names a commit origin's branch is not at, as KOLONİ looked (`_stale`):
# git would refuse the line as typed - KOLONİ's own push would lease on what origin holds now
# (k-push-2 review S3: a commit pulled, then reset away, is in the branch's reflog).
LEASE_STALE = (
    "{remote}'s {name} is not at the commit the line leases on - git would refuse such a push as "
    "stale: fetch, look at what {remote} holds now, and push again"
)
# A force push whose question was shown what it drops (`drops_here`, this repository's own ref of
# the remote's branch) where the remote's branch is at another commit (`_drops_moved`): what it
# would drop is not what was shown.
DROPS_MOVED = (
    "{remote}'s {name} is not at the commit this repository last fetched of it, which the "
    "question was shown - fetch, look at what {remote} holds now, and push again"
)
# ...where this repository keeps no ref of it at all: the question was told what it drops is not
# known here.
DROPS_UNFETCHED = (
    "this repository has not fetched {remote}'s {name}, and it holds commits this push would "
    "drop: fetch, look at what {remote} holds now, and push again"
)


# The holds of this module whose why says how to send the push (`tells_a_way`, `PUSH_AGAIN`).
# (CONFIG_MOVED says what changed, not how to send it: a hold's plain tail)
_WAYS = (OTHER_UPSTREAM, MOVED_PUSH, DETACHED)
_AHEAD = re.compile(
    "|".join(
        re.escape(one).replace(re.escape("{remote}"), r"\S+").replace(re.escape("{name}"), r"\S+")
        for one in (
            ORIGIN_AHEAD,
            ORIGIN_AHEAD_BASE,
            LEASE_STALE,
            NO_BRANCH,
            DROPS_MOVED,
            DROPS_UNFETCHED,
        )
    )
)


def tells_a_way(why: str) -> bool:
    """Whether a hold's why says how to send the push (`refusal`'s `again`): one of `_WAYS`, or
    origin ahead (`_AHEAD`, the whole sentence - "origin's branch has commits this branch never
    held" is a hold)."""
    return why in _WAYS or _AHEAD.fullmatch(why) is not None


def _stale(lease: str, sent: dict, branch: str, remote: str = "origin") -> str:
    """Why a force push's lease (`Push.lease`: a commit, or the start of one) does not hold on what
    origin itself said its branch is at (`sent["at_remote"]`, `_sends`'s) - "" where it holds or
    names none."""
    at = str(sent.get("at_remote") or "")
    stale = lease and not (at and at.startswith(lease))
    return LEASE_STALE.format(name=branch, remote=remote) if stale else ""


def _not_here(listed: dict[str, str], names: tuple[str, ...], remote: str = "origin") -> str:
    """Why no branch of origin's `names` (the branch pushed first) is a commit to count a push from
    (`_sends`): the first origin holds at a commit this repository does not have - the branch
    itself (`ORIGIN_AHEAD`) or another (`ORIGIN_AHEAD_BASE`) - else none of them is on origin."""
    ahead = next((one for one in names if one in listed), None)
    if ahead is None:
        return ORIGIN_HOLDS_NONE.format(remote=remote)
    text = ORIGIN_AHEAD if ahead == names[0] else ORIGIN_AHEAD_BASE
    return text.format(name=ahead, remote=remote)


def _held_once(root: Path, exe: str, branch: str, commit: str) -> bool:
    """Whether `branch` held `commit` at some time, by its own reflog (`git reflog show
    refs/heads/<branch>`) - as git's `--force-if-includes` reads it. False where the reflog is
    gone, empty or not read (fails closed)."""
    code, out, _said = git._in(
        root,
        exe,
        *git.UNASKED,
        "reflog",
        "show",
        "--format=%H",
        f"refs/heads/{branch}",
        "--",
        seconds=git.SHORT_SECONDS,
        **git.UNASKED_ENV,
    )
    return code == 0 and commit in out.decode("ascii", "replace").split()


def _holds(root: Path, exe: str, tip: str, commit: str, here: set[str]) -> bool:
    """Whether `tip`'s history holds `commit`, one this repository has (`here`): a force push over
    it drops nothing - a fast-forward (`_sends`)."""
    code, _out, _said = git._in(
        root,
        exe,
        *git.UNASKED,
        "merge-base",
        "--is-ancestor",
        commit,
        tip,
        seconds=git.SHORT_SECONDS,
        **git.UNASKED_ENV,
    )
    return commit in here and code == 0


def _drops_moved(
    root: Path, exe: str, drops: dict | None, sent: dict, branch: str, tip: str, remote: str
) -> str:
    """Why a force push's `drops` (`drops_here`'s) are not what it drops, by what the remote itself
    said its branch is at (`sent["at_remote"]`, `_sends`'s; "" none) - "" where they are, where it
    drops nothing there (no such branch, or one `tip` holds: a stale ref of a branch the remote
    deleted, a fetch would not prune it), or no force push."""
    at = str(sent.get("at_remote") or "")
    if drops is None or drops["at"] == at or not at or _holds(root, exe, tip, at, {at}):
        return ""
    said = DROPS_MOVED if drops["at"] else DROPS_UNFETCHED
    return said.format(name=branch, remote=remote)


def _sends(
    root: Path,
    exe: str,
    url: str,
    branch: str,
    tip: str,
    default: str,
    needles: list[bytes],
    force: bool = False,
    sent: dict | None = None,
    remote: str = "origin",
) -> str:
    """Why what a push of `branch` (at `tip`) sends is its card, "" for none, by what origin itself
    says (`_origin`): its HEAD names no branch, or this one (origin's default, whatever this
    repository last heard - but main, master or the default `refused` let be one, `main`: the
    question asks the user's words for it by name); a force push (`force`) where origin's branch
    is a commit this branch never held (`_held_once`: another's work it would throw away unseen);
    and the commits it sends - counted from a commit origin holds and this repository has:
    origin's own branch of that name, else its main, master or default - none such, more than
    SCAN_MOST (`SCAN_MOST_WHY`), or one holding a secret (`needles`) in its message or a file it
    writes (`git.held_since`, as a branch's commits are looked at before KOLONİ keeps one). Where
    none, `sent` gets their subjects (`_subjects`)."""
    listed, here, head = _origin(root, exe, url, remote)
    held = {*PROTECTED, default.casefold()}
    if not head:
        return f"{remote} does not say its default branch"
    if head.casefold() == branch.casefold() and branch.casefold() not in held:
        return DEFAULT_UNKNOWN.format(remote=remote, name=branch)
    if (
        force
        and branch in listed
        and not _held_once(root, exe, branch, listed[branch])
        and not _holds(root, exe, tip, listed[branch], here)
    ):
        return f"{remote}'s branch has commits this branch never held: a force push would drop them"
    base = next(
        (
            listed[one]
            for one in (branch, *sorted(PROTECTED), head, default)
            if listed.get(one) in here
        ),
        None,
    )
    if base is None:
        return _not_here(listed, (branch, *sorted(PROTECTED), head, default), remote)
    code, out, _said = git._in(
        root,
        exe,
        *git.UNASKED,
        "rev-list",
        "--count",
        f"^{base}",
        tip,
        seconds=git.SHORT_SECONDS,
        **git.UNASKED_ENV,
    )
    if code != 0 or not out.strip().isdigit():
        return "what it sends could not be counted"
    if needles and int(out) > SCAN_MOST:  # (no secret known: nothing to scan)
        return SCAN_MOST_WHY.format(most=SCAN_MOST)
    # shortcut: the secrets looked for are those given in this turn and the standing set
    # (`needles`) - one known only to another turn or chat is not; widen it if one is missed
    try:
        deadline = time.monotonic() + SCAN_SECONDS
        if git.held_since(root, base, tip, needles, deadline=deadline):
            return "a commit it sends holds a secret"
    except git.OutOfTime:
        return SCAN_LATE
    if sent is not None:
        sent["commits"] = _subjects(root, exe, base, tip)
        sent["at_remote"] = listed.get(branch, "")  # (a force push's expected old value)
    return ""


# What sends git to another repository, or other objects, than the look reads (`git._ELSEWHERE`,
# which the look drops and a command keeps, and these, which both keep).
_ELSEWHERE = git._ELSEWHERE | {
    "GIT_NAMESPACE",
    "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
}


def _elsewhere() -> str:
    """The variables of the environment a push runs with that send git elsewhere (`_ELSEWHERE`);
    "" for none. That environment is this process's (`host.command_env` takes away only KOLONİ's
    own and the secrets not passed - never a `GIT_` one; a line that sets one of its own is no
    push `read` takes)."""
    return ", ".join(sorted(key for key in host.command_env() if key.upper() in _ELSEWHERE))


SCAN_MOST_WHY = "it sends more than {most} commits: KOLONİ cannot scan them all for secrets"


def _subjects(root: Path, exe: str, base: str, tip: str) -> list[str]:
    """The subjects of the commits from `base` to `tip`, newest first, at most
    `push_ask.MOST_COMMITS` - an agent's words, shown to the push question as data."""
    code, out, _said = git._in(
        root,
        exe,
        *git.UNASKED,
        "log",
        *git.READ_PLAIN,
        "-n10",
        "--format=%s",
        f"^{base}",
        tip,
        seconds=git.SHORT_SECONDS,
        **git.UNASKED_ENV,
    )
    return out.decode("utf-8", "replace").split("\n")[:-1] if code == 0 else []  # (LF alone)
