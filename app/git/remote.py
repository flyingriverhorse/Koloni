"""What leaves this machine: origin, a push of one branch, what of the user's is not on origin
yet, GitHub's `gh` and a pull request. Part of `app.git`."""

import os
import re
import shutil
import tempfile
from collections.abc import Collection, Iterable
from pathlib import Path

from app import git as core

# --- how finished work reaches main: a pull request ------------------------------------------
# KOLONİ pushes ONE commit - the branch's tip tree on where it left the user's branch: what the
# squash would bring in, not the agents' own steps - and runs `gh pr create`; it never merges the
# pull request. Both run in KOLONİ's process, never as an agent's command. Measured on gh 2.91.0
# (3 Nov): `gh auth status` exits 1 logged out; `gh repo view` fails where no remote is GitHub's.
# shortcut: GitHub alone (gh), pushed to the remote "origin" - a fork's (upstream) set-up, GitLab
# and the like are not; and the user's own commits not pushed yet go up under it. A real pull
# request is to be tried live once, with the user's OK.
# shortcut: the repository's own `core.sshCommand`, credential helper, `insteadOf` and proxy run in
# the push - that is how the user reaches GitHub, and blanking them would break it; a config
# changed during the turn is asked about first (`take_in_mixin._pr_held`).
GH_ENV = {
    "GH_PROMPT_DISABLED": "1",
    "GH_NO_UPDATE_NOTIFIER": "1",
    "NO_COLOR": "1",
    "GIT_TERMINAL_PROMPT": "0",
}
PUSH_SECONDS = 120.0
# How a push may reach the remote: no protocol that runs a program (`ext::`), nor plain http;
# a local one (file) for a remote on this machine.
# No tag goes along (`followTags`), nothing is signed, no submodule pushed, no push option of the
# config's sent (an empty `push.pushOption` resets its list).
PUSH_OWN = (
    "-c",
    "protocol.allow=never",
    "-c",
    "protocol.https.allow=always",
    "-c",
    "protocol.ssh.allow=always",
    "-c",
    "protocol.file.allow=always",
    "-c",
    "push.recurseSubmodules=no",
    "-c",
    "push.followTags=false",
    "-c",
    "push.gpgSign=false",
    "-c",
    "push.pushOption=",
)
NO_GH = "gh (GitHub's CLI) is not installed"
NOT_IN = "gh is not logged in: run gh auth login"
NO_ANSWER = "gh did not answer, or the project is no git repository's top folder"


def gh() -> list[str] | None:
    """How gh, GitHub's CLI, is started - found as `find` finds git: a full path, and no batch
    file (Windows reads its line once more: a title is a pull request's task text)."""
    found = shutil.which("gh")
    if not found or not os.path.isabs(found):
        return None
    return None if found.rstrip(". ").lower().endswith((".cmd", ".bat")) else [found]


def _origin(project: Path) -> str:
    """The address of the project's remote "origin" (where a pull request's branch is pushed),
    as its config says it; "" where there is none."""
    try:
        git, _folder = core.repository(project)
    except core.Refused:
        return ""
    code, out, _said = core._in(
        project,
        git,
        *core.UNASKED,
        "config",
        "--get",
        "remote.origin.url",
        seconds=core.SHORT_SECONDS,
        **core.UNASKED_ENV,
    )
    return out.decode("utf-8", "replace").strip() if code == 0 else ""


def github_remote(project: Path) -> bool:
    """Whether the project's "origin" is on github.com - read from its config."""
    return "github.com" in core._origin(project).lower()


def _names(url: str, repo: str) -> bool:
    """Whether a remote's address is GitHub's `repo` ("owner/name"): https or ssh, `.git` or not -
    github.com itself as the host (not `evilgithub.com`, nor a path that holds it)."""
    host = r"(?:^(?:https?|ssh|git)://(?:[^/@]+@)?|^[^/@:]+@)github\.com(?::\d+)?"
    return (
        re.fullmatch(rf"{host}[:/]{re.escape(repo)}(?:\.git)?/?", url.strip(), re.IGNORECASE)
        is not None
    )


def _gh_env(project: Path, empty: str) -> dict[str, str]:
    """gh's environment: the git it runs in the project itself (to read its remotes, its status)
    runs no file watcher, hook or filter of the repository's - as KOLONİ's own git calls."""
    git, _folder = core.repository(project)
    off = core._no_filters(project, git, core.SHORT_SECONDS)
    count = int(off["GIT_CONFIG_COUNT"])
    for at, (key, value) in enumerate(
        (("core.fsmonitor", "false"), ("core.hooksPath", empty)), count
    ):
        off[f"GIT_CONFIG_KEY_{at}"], off[f"GIT_CONFIG_VALUE_{at}"] = key, value
    return {**core.GH_ENV, **off, "GIT_CONFIG_COUNT": str(count + 2)}


def gh_repo(project: Path) -> tuple[str | None, str | None]:
    """The GitHub repository ("owner/name") gh takes the project for, and None - or None and
    why there is none: gh is not installed, not logged in, did not answer (or the project is no
    git repository's top folder), failed by its own words (no network), or no remote is GitHub's."""
    command = core.gh()
    if command is None:
        return None, core.NO_GH
    try:
        with tempfile.TemporaryDirectory(prefix="no-hooks-") as empty:
            env = core._gh_env(project, empty)
            if core.run([*command, "auth", "status"], project, core.SHORT_SECONDS, **env)[0] != 0:
                return None, core.NOT_IN
            code, out, said = core.run(
                [*command, "repo", "view", "--json", "nameWithOwner", "-q", ".nameWithOwner"],
                project,
                core.SHORT_SECONDS,
                **env,
            )
    except core.Refused:
        return None, core.NO_ANSWER
    name = out.decode("utf-8", "replace").strip()
    if code != 0 or "/" not in name or name.startswith("-") or len(name.split()) != 1:
        # shortcut: told apart by origin alone, not by gh's words (not measured); read every
        # remote's address if one on GitHub beside an origin elsewhere is seen
        if not core.github_remote(project):
            return None, "no remote of the project is on GitHub"
        from app.git.pr_words import masked  # (here: they read app.git)
        from app.memory import one_line

        first = one_line(masked(core._text(said)).partition("\n")[0])[:300]
        return None, f"gh could not say: {first}" if first else core.NO_ANSWER
    return name, None


def pr_ready(project: Path) -> tuple[str | None, str | None]:
    """The GitHub repository a pull request of the project goes to (`gh_repo`), and None - or
    None and why there is none."""
    name, why = core.gh_repo(project)
    if name is None:
        return None, why
    if not core._names(core._origin(project), name):
        # (What is pushed goes to origin: the pull request must be of that repository.)
        return None, f"origin is not {name}, the repository gh opens pull requests on"
    return name, None


# Why a pull request is not pushed: the branch took in commits not on origin (`_taken_in_unpushed`)
# - the user's, where their own refs hold them; else whose is not known (a pick of theirs is a new
# commit; the branch's reflog expired).
TAKEN_IN_UNPUSHED = (
    "the branch took in commits of yours not on origin ({commits}): push them "
    "first - a pull request never sends them"
)
TAKEN_IN_UNKNOWN = (
    "the branch holds commits not on origin that KOLONİ cannot attribute "
    "({commits}): its history does not say they were made on it - a pull request "
    "never sends them"
)
NAMED_COMMITS = 3


# How a branch's own reflog says a commit was made on it: by `git commit` (an amend, the end of a
# merge too) or by git's own merge commit. Whatever else moved it - a fast-forward, a rebase, a
# cherry-pick, a reset, a pull - brought a commit made elsewhere.
_MADE_HERE = re.compile(r"commit(?: \((?:amend|merge|initial)\))?: |merge .*: Merge made by ")
# What KOLONİ's own git, and an agent's in its worktree (`copies.git_env`), is told: a branch's
# reflog is kept whatever the repository says - what `_made_on` reads.
KEEP_REFLOG = ("-c", "core.logAllRefUpdates=true")


def _made_on(project: Path, git: str, branch: str) -> set[str]:
    """The commits the branch's own reflog says were made on it (`_MADE_HERE`). Empty where git
    does not list its reflog (none, or an old one expired): nothing is taken for made there
    (fails closed)."""
    code, out, _said = core._in(
        project,
        git,
        *core.UNASKED,
        "log",
        "-g",
        "--format=%H%x09%gs",
        f"refs/heads/{branch}",
        seconds=core.SHORT_SECONDS,
        **core.UNASKED_ENV,
    )
    if code != 0:
        return set()
    return {
        sha
        for sha, _tab, says in (
            line.partition("\t") for line in out.decode("utf-8", "replace").splitlines()
        )
        if core._MADE_HERE.match(says)
    }


def _taken_in_unpushed(
    project: Path,
    git: str,
    source: str,
    start: str,
    branch: str,
    snapshot: str | None,
    origin: Collection[str],
) -> list[str]:
    """Of the commits on the branch since it was made (`start..source`) that no branch of origin's
    holds (`origin`: as origin itself says, `_origin_holds`), those not made on it (`_made_on`; the
    snapshot it began from, KOLONİ's, aside): what came in from elsewhere - the user's branch or
    another merged in (by `merge_in` or by its agent's own merge: a parent of it), fast-forwarded
    to, rebased onto, cherry-picked. Their ids; Refused where git does not say (fails closed).
    What an agent copies of such a commit into a commit of its own (an amend after a fast-forward,
    `reset --soft` and `commit -C`, `merge --squash`, `cherry-pick -n`) is made there to git, and
    some of those run unasked at Full auto: `_users_content` reads the pushed files themselves,
    and a pull request is asked about while the user has commits not on origin
    (`unpushed_count`)."""
    lines = [source.encode(), f"^{start}".encode(), *core._origin_nots(origin)]
    out = core._said_or_refused(project, git, b"\n".join(lines) + b"\n", "rev-list", "--stdin")
    made = core._made_on(project, git, branch) | ({snapshot} if snapshot else set())
    return [sha for sha in out.decode("ascii", "replace").split() if sha not in made]


# Why a pull request is not pushed: a file of it is a file of the user's work not pushed yet.
USERS_CONTENT = (
    "{files} in it is your work not pushed yet (as a commit of yours holds it): push "
    "it first, or take it off the branch - a pull request never sends it"
)


def origin_held(project: Path) -> set[str]:
    """`_origin_held`, asked once for a caller's `unpushed_count` and `unpushed_places`."""
    git, _folder = core.repository(project)
    return core._origin_held(project, git)


def unpushed_count(
    project: Path,
    under: Iterable[Path],
    branch: str | None = None,
    origin: Collection[str] | None = None,
) -> tuple[int, int]:
    """How many commits of the user's no branch of origin's holds, as git last fetched it
    (`_users_unpushed`, `under` KOLONİ's copies folders, `branch` the pull request's) - all of
    theirs where origin has none -, and how many stashes: a stash's own commits (its work, its
    index, its untracked files) are one stash, not commits. Refused as `repository`, and where git
    does not say."""
    git, _folder = core.repository(project)
    origin = core._origin_held(project, git) if origin is None else origin
    found = set(
        core._users_unpushed(project, git, under, branch, origin).decode("ascii", "replace").split()
    )
    stashes = (
        [
            line.split()
            for line in core._said_or_refused(
                project, git, None, "log", "-g", "--format=%H %P", "refs/stash"
            )
            .decode("ascii", "replace")
            .splitlines()
        ]
        if core._verified(project, git, "refs/stash@{0}")
        else []
    )
    own = {sha for made, *parents in stashes for sha in (made, *parents[1:])}
    return len(found - own), len(found & {made for made, *_parents in stashes})


def unpushed_places(
    project: Path,
    under: Iterable[Path],
    branch: str | None = None,
    origin: Collection[str] | None = None,
) -> list[tuple[Path, bool]]:
    """The user's other worktrees whose HEAD, or its reflog, holds a commit of theirs no branch of
    origin's holds (`unpushed_count`) that neither a branch of theirs nor the project's HEAD does:
    each its folder, and whether that is still there (git keeps a worktree whose folder was deleted
    until `git worktree prune`). Refused as `unpushed_count`."""
    git, _folder = core.repository(project)
    origin = core._origin_held(project, git) if origin is None else origin
    found = set(core._users_unpushed(project, git, under, branch, origin).split())
    nots = [
        b"^HEAD",
        *(b"^" + head.encode() for head in core._users_heads(project, git)),
        *core._origin_nots(origin),
    ]
    places = []
    for tip, tree, log, drop in core._users_worktrees(project, git, under) if found else []:
        lines = [
            *([tip.encode()] if tip and core._verified(project, git, tip) else []),
            *(sha.encode() for sha, _says in core._reflog(log) if sha not in drop),
            *nots,
        ]
        if tree is not None and found & set(
            core._said_or_refused(
                project, git, b"\n".join(lines) + b"\n", "rev-list", "--ignore-missing", "--stdin"
            ).split()
        ):
            places.append((tree, tree.is_dir()))
    return places


def _verified(project: Path, git: str, ref: str) -> bool:
    """Whether git can resolve `ref` to an object (`rev-parse --verify`)."""
    return core._in(project, git, "rev-parse", "-q", "--verify", ref)[0] == 0


def _users_heads(project: Path, git: str) -> list[str]:
    """The user's branches: all but KOLONİ's (`BRANCH_PREFIX`)."""
    return [
        one
        for one in core._said_or_refused(
            project, git, None, "for-each-ref", "--format=%(refname)", "refs/heads/"
        )
        .decode("utf-8", "surrogateescape")
        .split()
        if not one.startswith(f"refs/heads/{core.BRANCH_PREFIX}")
    ]


def _origin_nots(origin: Iterable[str]) -> list[bytes]:
    """What origin's branches hold (`origin`: their commits, as origin itself says them -
    `_origin_holds`), as rev-list's --stdin takes it away (`^<commit>`)."""
    return [b"^" + sha.encode() for sha in origin]


def _users_worktrees(
    project: Path, git: str, under: Iterable[Path]
) -> list[tuple[str | None, Path | None, Path, set[str]]]:
    """The repository's other worktrees - the main one (`main-worktree/HEAD`, where the project is a
    linked one), each linked one (`worktrees/<id>/HEAD`) - but KOLONİ's own, in one of `under` (its
    copies folders): each its HEAD, its folder (None where it is not read), its HEAD's reflog file
    and what of that reflog is not the user's. A commit on a detached HEAD in a second worktree of
    the user's is theirs as one in the project is. One on a branch of KOLONİ's (`ref:
    refs/heads/koloni/...`: another runtime's, or the user's own look at an agent's branch) gives no
    HEAD - `_users_unpushed` leaves those branches out - and of its reflog, what that branch's own
    reflog says was made on it (`_made_on`) is the agents': the rest, a commit the user made
    there before, stays theirs."""
    common = Path(
        project,
        core._said_or_refused(project, git, None, "rev-parse", "--git-common-dir")
        .decode("utf-8", "surrogateescape")
        .strip(),
    )

    def real(path: str | Path) -> str:  # (git keeps a worktree's real path: /private/var on macOS)
        return os.path.normcase(os.path.realpath(path))

    here, tops = real(project), tuple(os.path.join(real(one), "") for one in under)
    found: list[tuple[str | None, Path | None, Path, set[str]]] = (
        []
        if real(common) == real(project / ".git")
        else [
            (
                "main-worktree/HEAD",
                common.parent if common.name == ".git" else None,
                common / "logs" / "HEAD",
                set(),
            )
        ]
    )
    admins = sorted((common / "worktrees").iterdir()) if (common / "worktrees").is_dir() else []
    for admin in admins:
        tree: Path | None = None
        try:  # (its worktree's .git file: absolute, or from here - worktree.useRelativePaths)
            tree = Path(
                os.path.normpath(
                    os.path.dirname(
                        os.path.join(admin, (admin / "gitdir").read_text("utf-8").strip())
                    )
                )
            )
            skip = real(tree) == here or os.path.join(real(tree), "").startswith(tops)
        except (OSError, ValueError):
            skip = False  # (not read: taken for the user's)
        if skip:
            continue
        tip: str | None = f"worktrees/{admin.name}/HEAD"
        drop: set[str] = set()
        try:
            on = (admin / "HEAD").read_text("utf-8").strip()
        except (OSError, ValueError):
            on = ""  # (not read: taken for the user's)
        if on.startswith(f"ref: refs/heads/{core.BRANCH_PREFIX}"):
            tip, drop = None, core._made_on(project, git, on.removeprefix("ref: refs/heads/"))
        found.append((tip, tree, admin / "logs" / "HEAD", drop))
    return found


def _reflog(path: Path) -> list[tuple[str, str]]:
    """A reflog file's entries as `git log -g --format=%H%x09%gs` gives them - each one's commit
    and what it says - read from the file: git gives none of a HEAD that names a branch deleted
    since (a dangling symref), and its commits are the user's all the same. A creation's zeros
    left out; [] where there is no file."""
    try:
        text = path.read_bytes().decode("utf-8", "replace")
    except OSError:
        return []
    found = []
    # (by "\n" alone: `splitlines` splits on U+2028 too, which git keeps in a message - a
    # commit's subject would forge an entry)
    for line in text.split("\n"):
        head, _tab, says = line.partition("\t")
        fields = head.split()
        if len(fields) > 1 and re.fullmatch(r"[0-9a-f]{40,64}", fields[1]) and fields[1].strip("0"):
            found.append((fields[1], says))
    return found


def _logged(project: Path, git: str, ref: str) -> list[tuple[str, str]]:
    """A ref's reflog as `_reflog` gives one, by git (none where it has none)."""
    if not core._verified(project, git, f"{ref}@{{0}}"):
        return []
    out = core._said_or_refused(project, git, None, "log", "-g", "--format=%H%x09%gs", ref)
    return [
        (sha, says)
        for sha, _tab, says in (
            line.partition("\t") for line in out.decode("utf-8", "replace").splitlines()
        )
        if sha
    ]


def _users_unpushed(
    project: Path,
    git: str,
    under: Iterable[Path],
    branch: str | None = None,
    origin: Collection[str] = (),
) -> bytes:
    """The commits of the user's that no branch of origin's holds (`origin`: their commits, as
    origin itself says them - `_origin_holds`; never a remote-tracking ref of the repository's,
    which anything there may write: such a ref is one of the user's): what every ref of theirs
    reaches (`--all`: branches, tags, remotes, the stash, this worktree's HEAD - KOLONİ's branches
    aside - and the HEADs of their other worktrees: `_users_worktrees`, KOLONİ's aside)
    and what their branches', the stash's and those HEADs' reflogs do (an amended one, a stash below
    the top, a commit on a detached HEAD, on a branch deleted since) - with the commits stashes keep
    (index, untracked files) as their parents. But, `branch` given, not the commits its reflog says
    were made on it (`_made_on`): a HEAD of the user's on KOLONİ's branch - their look at the
    agent's work - holds the agent's commits, not theirs. Such a commit stays theirs where their
    own reflogs say they made it too (`_MADE_HERE`): an agent that takes their fast-forward back
    and commits it again in the same second (`reset --soft`, then `commit -C ORIG_HEAD`, say)
    makes their very commit again, with the same id. It stays theirs, too, where a branch, a tag
    or a remote other than origin of theirs holds it. One per line. Refused where git does not
    say; an object gone from a reflog is no commit (`--ignore-missing`)."""
    heads = core._users_heads(project, git)
    others = core._users_worktrees(project, git, under)
    entries = [
        entry for ref in (*heads, "refs/stash", "HEAD") for entry in core._logged(project, git, ref)
    ] + [
        (sha, says)
        for _tip, _tree, log, drop in others
        for sha, says in core._reflog(log)
        if sha not in drop
    ]
    tops = [
        tip.encode()
        for tip, _tree, _log, _drop in others
        if tip and core._verified(project, git, tip)
    ]
    # (No empty line: rev-list's --stdin stops reading at one, and the ^origin ones would be lost.)
    lines = [*(sha.encode() for sha, _says in entries), *tops, *core._origin_nots(origin)]
    out = core._said_or_refused(
        project,
        git,
        b"\n".join(lines) + b"\n",
        "rev-list",
        "--ignore-missing",
        "--single-worktree",
        f"--exclude=refs/heads/{core.BRANCH_PREFIX}*",
        "--all",
        "--stdin",
    )
    if branch is None:
        return out
    agents = core._made_on(project, git, branch) - {
        sha for sha, says in entries if core._MADE_HERE.match(says)
    }
    if agents:  # (never one a branch, tag or other remote of the user's holds too)
        agents -= set(
            core._said_or_refused(
                project,
                git,
                b"\n".join(core._origin_nots(origin)) + b"\n",
                "rev-list",
                # (--branches' and --remotes' patterns are their refs' short names)
                "--ignore-missing",
                f"--exclude={core.BRANCH_PREFIX}*",
                "--branches",
                "--tags",
                "--exclude=origin/*",
                "--remotes",
                "--stdin",
            )
            .decode("ascii", "replace")
            .split()
        )
    return b"".join(
        sha + b"\n" for sha in out.split() if sha.decode("ascii", "replace") not in agents
    )


def _new_blobs(raw: bytes) -> dict[str, str]:
    """What `--raw -z` output added or changed: by path, its new object."""
    parts, found = raw.split(b"\0"), {}
    for at, fields in enumerate(parts[:-1]):
        words = fields.decode("ascii", "replace").lstrip(":").split()
        if fields.startswith(b":") and len(words) == 5 and words[4][:1] in "AMT":
            found[core._listed(parts[at + 1])[0]] = words[3]
    return found


def _users_content(
    project: Path,
    git: str,
    base: str,
    tip: str,
    under: Iterable[Path],
    snapshot: str | None = None,
    branch: str | None = None,
    origin: Collection[str] = (),
) -> list[str]:
    """The files a push would add or change (`tip` against `base`) that hold exactly what a commit
    of the user's not on origin introduced (`_users_unpushed`: their branches, stashes, a detached
    HEAD in any worktree of theirs, what their reflogs keep - not what `branch`'s own reflog says
    was made on it) - or what the branch's `snapshot` took of their folder, not committed: their
    work copied onto the branch. An empty file is no one's. Refused where git does not say (fails
    closed)."""
    commits = core._users_unpushed(project, git, under, branch, origin)
    held: set[str] = set()
    if commits.strip():
        held |= set(
            core._new_blobs(
                core._said_or_refused(
                    project,
                    git,
                    commits,
                    "-c",
                    "log.showRoot=true",
                    "log",
                    "--no-walk",
                    "--stdin",
                    "--format=",
                    "--raw",
                    "-z",
                    "--no-abbrev",
                    "--no-renames",
                    "--diff-merges=first-parent",
                )
            ).values()
        )
    if snapshot:
        held |= set(
            core._new_blobs(
                core._said_or_refused(
                    project,
                    git,
                    None,
                    "diff-tree",
                    "-r",
                    "-z",
                    "--no-renames",
                    f"{snapshot}^",
                    snapshot,
                )
            ).values()
        )
    held.discard(
        core._said_or_refused(project, git, b"", "hash-object", "--stdin").decode().strip()
    )
    pushed = core._new_blobs(
        core._said_or_refused(
            project, git, None, "diff-tree", "-r", "-z", "--no-renames", base, tip
        )
    )
    return sorted(path for path, blob in pushed.items() if blob in held)


def push_one(
    project: Path,
    tip: str,
    branch: str,
    into: str,
    start: str,
    message: str,
    no_hooks: Path,
    source: str | None = None,
    snapshot: str | None = None,
    *,
    under: Iterable[Path],
) -> str:
    """Push the branch's commit `tip` to the remote "origin", as `branch` there, as ONE commit
    by KOLONİ - its tree, on where it left the project's branch `into`: what `merge_branch`
    would bring in, not the agents' own steps (a secret committed and taken out). Only where
    origin has that place already (origin's own `<into>`, as origin itself says it - fetched: no
    remote-tracking ref of the repository's is read, `_origin_holds`): the user's own
    commits not pushed yet do not go up under it - nor, `start`, the commit the branch was made
    from (a local branch of theirs it left since) - nor what the branch took in that origin does not
    hold (`_taken_in_unpushed`, of `source`: the branch's own tip, where `tip` is its share;
    `snapshot` the commit it began from):
    once the user rewrote or dropped such a commit, where the branch left theirs is its start, and
    the commit's content would go up under it. Never where origin already has a branch of that
    name, not even as a commit on top of it. No hook, tag, push option or signing; git's own
    receive-pack; to the one address origin was asked at (`push_address`), never rewritten. `under`:
    KOLONİ's copies folders, not the user's (`_users_unpushed`). Returns the commit pushed. Refused,
    with why."""
    if not branch.startswith(core.BRANCH_PREFIX):
        raise core.Refused(f"{branch} is not a branch KOLONİ made")
    git, _folder = core.repository(project)
    if not (url := core.push_address(project)):
        raise core.Refused(core.NO_ADDRESS)
    # (what origin holds, as origin says it - never a remote-tracking ref of the repository's)
    listed, origin = core._origin_holds(project, git, url)
    if branch in listed:
        raise core.Refused(f"origin already has a branch named {branch}: nothing was pushed")
    if into in listed and listed[into] not in origin:
        raise core.Refused(core.FETCH_FIRST.format(into=into))
    code, out, said = core._in(
        project,
        git,
        *core.UNASKED,
        *core.NO_GRAPH,
        "merge-base",
        f"refs/heads/{into}",
        tip,
        seconds=core.SHORT_SECONDS,
        **core.UNASKED_ENV,
    )
    if code != 0:
        raise core.Refused(f"git merge-base failed: {core._text(out, said)[-core.TAIL :]}")
    base = out.decode("ascii", "replace").strip()
    if into not in listed or any(
        core._in(project, git, *core.NO_GRAPH, "merge-base", "--is-ancestor", one, listed[into])[0]
        for one in (base, start)
    ):
        raise core.Refused(
            f"push {into} first: commits of yours not on origin yet would go up with the push"
        )
    if taken := core._taken_in_unpushed(
        project, git, source or tip, start, branch, snapshot, origin
    ):
        # (Named as the user's only those their own refs hold - what they can push; a reflog of
        # the branch's expired or cut by gc leaves the agents' own commits not made on it to git.)
        yours = set(
            core._users_unpushed(project, git, under, branch, origin)
            .decode("ascii", "replace")
            .split()
        )
        mine = [sha for sha in taken if sha in yours]
        said, named = (core.TAKEN_IN_UNPUSHED, mine) if mine else (core.TAKEN_IN_UNKNOWN, taken)
        more = len(named) - core.NAMED_COMMITS
        raise core.Refused(
            said.format(
                commits=", ".join(sha[:10] for sha in named[: core.NAMED_COMMITS])
                + (f" and {more} more" if more > 0 else "")
            )
        )
    if copied := core._users_content(project, git, base, tip, under, snapshot, branch, origin):
        raise core.Refused(
            core.USERS_CONTENT.format(
                files=", ".join(copied[: core.NAMED_COMMITS])
                + (
                    f" and {len(copied) - core.NAMED_COMMITS} more"
                    if len(copied) > core.NAMED_COMMITS
                    else ""
                )
            )
        )
    code, out, said = core._in(
        project,
        git,
        *core.UNASKED,
        "-c",
        "commit.gpgsign=false",
        "commit-tree",
        f"{tip}^{{tree}}",
        "-p",
        base,
        "-m",
        message,
        seconds=core.SHORT_SECONDS,
        **core.UNASKED_ENV,
        **core.KOLONI_ID,
    )
    if code != 0:
        raise core.Refused(f"git commit-tree failed: {core._text(out, said)[-core.TAIL :]}")
    sha = out.decode("ascii", "replace").strip()
    core._no_symbolic_tracking(project, git, branch)
    no_hooks.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="no-hooks-", dir=no_hooks) as empty:
        # (`--receive-pack`, not `-c remote.origin.receivepack`: the repository's config wins
        # over that.)
        code, out, said = core._in(
            project,
            git,
            *core.PUSH_OWN,
            "-c",
            f"core.hooksPath={empty}",
            "push",
            "--no-verify",
            "--quiet",
            "--receive-pack=git-receive-pack",
            url,  # (where origin was asked what it holds: `_origin_holds`)
            f"{sha}:refs/heads/{branch}",
            seconds=core.PUSH_SECONDS,
            **core.UNASKED_ENV,
        )
    if code != 0:
        raise core.Refused(f"git push failed: {core._text(out, said)[-core.TAIL :]}")
    return sha


SYMBOLIC_TRACKING = (
    "{ref} points at another ref: a push that writes it would write that one - nothing was pushed"
)


def _no_symbolic_tracking(project: Path, git: str, branch: str) -> None:
    """Refused where a remote's remote-tracking ref of `branch` is symbolic - a dangling one too
    (`for-each-ref` does not list it): anything in the repository may write one, and git writes
    through it where it updates that ref as it pushes (a newer git may, by origin's address) -
    the user's checked-out branch moved to the pushed commit. Fails closed where git does not
    answer."""
    code, out, _said = core._in(
        project, git, *core.UNASKED, "remote", seconds=core.SHORT_SECONDS, **core.UNASKED_ENV
    )
    if code != 0:
        raise core.Refused("git did not say the repository's remotes: nothing was pushed")
    for one in sorted({"origin", *out.decode("utf-8", "replace").split()}):
        ref = f"refs/remotes/{one}/{branch}"
        code, _out, _said = core._in(
            project,
            git,
            *core.UNASKED,
            "symbolic-ref",
            "-q",
            ref,
            seconds=core.SHORT_SECONDS,
            **core.UNASKED_ENV,
        )
        if code == 0:
            raise core.Refused(core.SYMBOLIC_TRACKING.format(ref=ref))


# Why nothing is pushed: no one address of origin's; one git's config rewrites (an insteadOf: what
# origin is asked and where the push goes could be two repositories); origin's own branch not here.
NO_ADDRESS = "origin has no one address a push goes to"
REWRITTEN = (
    "git's config rewrites the address a push to origin goes to ({key}): what origin is asked and "
    "where the push goes could be two repositories - take that rule off, then Run again"
)
FETCH_FIRST = "origin's {into} holds commits this repository has not fetched: fetch first"


def push_address(project: Path, remote: str = "origin") -> str:
    """Where a push to `remote` goes, as git resolves it now - its pushurl, and a pushInsteadOf or
    insteadOf of any scope of the user's config, applied (`git remote get-url --push --all`). ""
    where there is none, more than one (a push goes to each) or one git would read as an option."""
    try:
        git, _folder = core.repository(project)
    except core.Refused:
        return ""
    code, out, _said = core._in(
        project,
        git,
        *core.UNASKED,
        "remote",
        "get-url",
        "--push",
        "--all",
        remote,
        seconds=core.SHORT_SECONDS,
        **core.UNASKED_ENV,
    )
    found = out.decode("utf-8", "replace").splitlines()
    return found[0] if code == 0 and len(found) == 1 and not found[0].startswith("-") else ""


def _not_rewritten(project: Path, git: str, url: str) -> None:
    """Refused where git would rewrite `url` itself - an `insteadOf` (what `ls-remote` applies)
    or `pushInsteadOf` (what `push` applies) of any scope whose prefix it starts with: the look
    at origin and the push could reach two repositories. And where `ls-remote` would not ask `url`
    as it is."""
    code, out, _said = core._in(
        project,
        git,
        *core.UNASKED,
        "config",
        "-z",
        "--get-regexp",
        r"^url\..*\.(push)?insteadof$",
        seconds=core.SHORT_SECONDS,
        **core.UNASKED_ENV,
    )
    for entry in out.decode("utf-8", "replace").split("\0") if code == 0 else []:
        key, _newline, value = entry.partition("\n")
        if key and url.startswith(value):  # (an empty one rewrites every address)
            raise core.Refused(core.REWRITTEN.format(key=re.sub(r"//[^/@]*@", "//***@", key)))
    got = core._in(
        project,
        git,
        *core.UNASKED,
        "ls-remote",
        "--get-url",
        url,
        seconds=core.SHORT_SECONDS,
        **core.UNASKED_ENV,
    )[1]
    if got.decode("utf-8", "replace").strip() != url:
        raise core.Refused(core.REWRITTEN.format(key="ls-remote"))


def _origin_holds(
    project: Path, git: str, url: str, remote: str = "origin"
) -> tuple[dict[str, str], set[str]]:
    """What origin at `url` holds, as origin itself says (`ls-remote --heads`, by the transports a
    push may use - `PUSH_OWN`): each branch's commit, by its name - and of those the commits this
    repository has (fetched). Never a remote-tracking ref of the repository's (`refs/remotes/
    origin/*`, which anything there may write: a symbolic one too): a commit only such a ref says
    is pushed counts as the user's. Refused where `url` is one git rewrites (`_not_rewritten`) or
    origin - `remote`, named so: `remote_held` asks another - does not answer (fails closed)."""
    core._not_rewritten(project, git, url)
    code, out, said = core._in(
        project,
        git,
        *core.PUSH_OWN,
        "ls-remote",
        "--heads",
        url,
        seconds=core.PUSH_SECONDS,
        **{**core.UNASKED_ENV, **core._QUIET},  # (the transports a push may speak, as `sync._ran`)
    )
    if code != 0:
        raise core.Refused(
            f"{remote} did not say what it holds: {core._text(out, said)[-core.TAIL :]}"
        )
    listed = {
        ref.removeprefix("refs/heads/"): sha
        for sha, _tab, ref in (
            line.partition("\t") for line in out.decode("utf-8", "replace").splitlines()
        )
        if sha
    }
    shas = sorted(set(listed.values()))
    said = core._said_or_refused(
        project, git, "".join(f"{sha}\n" for sha in shas).encode(), "cat-file", "--batch-check"
    )
    here = {
        words[0]
        for words in (line.split() for line in said.decode("ascii", "replace").splitlines())
        if len(words) == 3 and words[1] == "commit"
    }
    return listed, here


def remote_held(project: Path, remote: str) -> tuple[set[str], set[str]]:
    """The commits `remote`'s branches are at, and of those the ones this repository has, as the
    remote itself says them where a push to it goes (`_origin_holds`: never a remote-tracking ref,
    which anything in the repository may write). Network: only for what was asked about. Refused
    where that address cannot be read (none, or more than one) or the remote does not answer -
    fails closed."""
    git, _folder = core.repository(project)
    if not (url := core.push_address(project, remote)):
        raise core.Refused(
            f"where a push to {remote} goes could not be read: none, or more than one"
        )
    listed, here = core._origin_holds(project, git, url, remote)
    return set(listed.values()), here


def _origin_held(project: Path, git: str) -> set[str]:
    """`_origin_holds`' commits this repository has - none where the project has no origin to
    push to (every commit of the user's is then theirs alone). Refused as `_origin_holds`."""
    url = core.push_address(project)
    return core._origin_holds(project, git, url)[1] if url else set()


def open_pr(
    project: Path, repo: str, branch: str, into: str, title: str, body: str, folder: Path
) -> str:
    """`gh pr create` of `branch` (pushed: `push_one`) into `into` on GitHub's `repo`, its body
    from a file in `folder`; returns the pull request's address. Refused, with why."""
    command = core.gh()
    if command is None:
        raise core.Refused(core.NO_GH)
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="pr-", dir=folder) as held:
        written, empty = Path(held) / "body.md", Path(held) / "hooks"
        written.write_text(body, encoding="utf-8")
        empty.mkdir()
        # (Each value with "=": one that starts with a dash is no option.)
        code, out, said = core.run(
            [
                *command,
                "pr",
                "create",
                f"--repo={repo}",
                f"--head={branch}",
                f"--base={into}",
                f"--title={title}",
                f"--body-file={written}",
            ],
            project,
            core.PUSH_SECONDS,
            program="gh",
            **core._gh_env(project, str(empty)),
        )
    if code != 0:
        raise core.Refused(f"gh pr create failed: {core._text(out, said)[-core.TAIL :]}")
    url = next(
        (
            word
            for word in reversed(out.decode("utf-8", "replace").split())
            if word.startswith("https://")
        ),
        None,
    )
    if url is None:
        raise core.Refused(f"gh pr create said no address: {core._text(out, said)[-core.TAIL :]}")
    return url
