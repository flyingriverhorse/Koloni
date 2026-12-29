"""The user's own fetch, pull and push of the project's repository, from KOLONİ's page.
Part of `app.git`.

Each is what the user would type in a terminal - `git fetch`, `git pull --ff-only`, `git push` - run
as they would run it: their remote, their credentials, their hooks. Not an agent's push: that one is
`remote.push_one`, which sends one commit of KOLONİ's making to a branch of KOLONİ's naming and
reads nothing of the repository's it could be steered by. Here the branch and the remote are the
user's own, and the click is theirs (the routes take it from the app's own page only).

What still holds: no protocol that runs a program (`ext::`) and no plain http (`remote.PUSH_OWN`),
no terminal prompt (a missing credential fails, it does not hang), nothing forced, no tag sent
along, a branch named to git by its full ref - never as a word git could read as an option.
"""

import os
import re
from collections.abc import Sequence
from pathlib import Path

from app import git as core

NO_BRANCH = "HEAD is on no branch: switch to one first"
NO_REMOTE = "the repository has no remote to reach"
NO_UPSTREAM = "the branch is on no remote yet: publish it first"
# The same with the remote's branch of its name there (`there`): pushed once without -u, say.
NOT_TRACKED = "the branch tracks no branch, though {there} is there: track that one first"
NOTHING_TO_TRACK = "the branch tracks one already, or no remote has a branch of its name"
# A push the user pressed, or said yes to, that is of something else by now (`outgoing`).
WAS_MOVED = "This is not what you were shown, and nothing was sent."
SYNC_SECONDS = 120.0
# The names a push never goes to without the user being asked once more, beside the remote's own
# default branch.
PROTECTED = ("main", "master")
# No terminal prompt; and the protocols git may speak, said in its environment - which a setting
# of the repository cannot widen (`protocol.ext.allow=always` in its config beats `-c
# protocol.allow=never`, and an `ext::` remote runs its program).
_QUIET = {"GIT_TERMINAL_PROMPT": "0", "GIT_ALLOW_PROTOCOL": "file:https:ssh"}
# A name and a password in an address git repeats (`https://user:token@host/...`).
# (To the last @ before the path: a password may hold one.)
_IN_AN_ADDRESS = re.compile(r"//([^/\s]+)@([^/\s]*)")
ABORTED = "The rebase met a conflict and was aborted: the branch is as it was."
# A pull of another branch git could not end by itself (`pull`'s `of`), before git's words.
MERGE_OPEN = (
    "The merge of {of} is begun and not finished. In conflict: {files}. Settle each of them (git's "
    "marks <<<<<<< show both sides in the text), stage it (without own), then commit: "
    "that ends the merge. Or call pull with abort true: it gives the merge up."
)
NO_MERGE = "no merge is under way: there is none to give up"


def _head_branch(project: Path, git: str) -> str:
    """The branch HEAD is on. Refused (`NO_BRANCH`) where it is on none. (By its full ref: a
    short name is "heads/main" where a tag is named main too.)"""
    code, out, _said = core._in(project, git, "symbolic-ref", "-q", "HEAD")
    ref = out.decode("utf-8", "replace").strip()
    if code != 0 or not ref.startswith("refs/heads/"):
        raise core.Refused(core.NO_BRANCH)
    return ref.removeprefix("refs/heads/")


def _ways(
    project: Path, git: str, branch: str, until: float | None = None
) -> tuple[tuple[str, str] | None, str, bool]:
    """What git's settings say of `branch`, read at once: the remote and its branch it tracks (None
    where it tracks none on a remote - also half set, or a branch of this repository's own); the
    remote set for its pushes (`branch.<name>.pushRemote`, else `remote.pushDefault`; "" none);
    whether it tracks one of this repository's own (remote "."). `until`: when a look's time is
    up."""
    seconds = core.SHORT_SECONDS if until is None else core._left(until)
    keys = r"^(branch\..*\.(merge|remote|pushremote)|remote\.pushdefault)$"
    code, out, _said = core._in(project, git, "config", "-z", "--get-regexp", keys, seconds=seconds)
    listed = out.decode("utf-8", "replace").split("\0") if code == 0 else []
    # (set twice: git's own last word)
    of = {key: value for key, _, value in (one.partition("\n") for one in listed)}
    merged, remote = of.get(f"branch.{branch}.merge", ""), of.get(f"branch.{branch}.remote", "")
    follows = None
    if merged.startswith("refs/heads/") and remote not in ("", "."):
        follows = remote, merged.removeprefix("refs/heads/")
    pushes = of.get(f"branch.{branch}.pushremote") or of.get("remote.pushdefault", "")
    return follows, pushes, remote == "."


def without_login(text: str) -> str:
    """The text with the name and the password in each address of it taken out - and the host too,
    where a `?` or `#` stands before the @: the host may end there, or it is the password's own."""
    return core._IN_AN_ADDRESS.sub(
        lambda at: "//***" if re.search("[?#]", at[1]) else f"//***@{at[2]}", text
    )


def _ran(project: Path, git: str, what: str, *args: str) -> str:
    """One of the user's own network commands, run: what git said, its last lines - a name and
    a password in an address taken out. Refused, with those lines, where git did not end well -
    or not in `SYNC_SECONDS`."""
    under_way = core._under_way(core.repository(project)[1])
    if under_way and what == "pull":
        raise core.Refused(f"{under_way} is under way in the repository: finish or abort it first")
    code, out, said = core._in(
        project, git, *core.PUSH_OWN, *args, seconds=core.SYNC_SECONDS, **core._QUIET
    )
    words = core.without_login(core._text(out, said))[-core.TAIL :]
    if code != 0:
        raise core.Refused(f"git {what} failed: {words}")
    return words


def _default(project: Path, git: str, remote: str) -> str:
    """The remote's default branch as the repository knows it (`refs/remotes/<remote>/HEAD`);
    "" where it does not."""
    head = f"refs/remotes/{remote}/"
    code, out, _said = core._in(project, git, "symbolic-ref", "-q", f"{head}HEAD")
    ref = out.decode("utf-8", "replace").strip()
    return ref.removeprefix(head) if code == 0 and ref.startswith(head) else ""


def target(project: Path) -> dict:
    """Where a push of the branch HEAD is on would go: `branch`, the `remote` and the branch
    `to` there - its upstream; where it has none, a branch of its own name on "origin" (or, with
    no remote called origin, on the first remote listed), and `publish` True: it is not there yet.
    `protected`: `to` is main, master or that remote's default branch. `elsewhere`: not where a
    plain `git push` would send it without being told - an upstream of another name (git refuses
    that push), or a remote the repository's settings name for pushes (`branch.<name>.pushRemote`,
    `remote.pushDefault`: the branch goes there by its own name). Each of the three is the
    caller's to ask about. Refused where HEAD is on no branch or the repository has no remote.
    shortcut: a remote whose default branch the repository does not know (no
    `refs/remotes/<remote>/HEAD`: a remote added by hand) protects main and master alone; ask
    the remote (`ls-remote --symref`) if that bites."""
    git, _folder = core.repository(project)
    branch = core._head_branch(project, git)
    follows, pushes, _here = core._ways(project, git, branch)
    of, to = follows or (core._home_of(project, git), branch)
    remote, apart = core._goes(of, pushes)
    if apart:  # (as git has it: by the branch's own name)
        to = branch
    return {
        "branch": branch,
        "remote": remote,
        "to": to,
        "publish": follows is None and not apart,
        "protected": to.casefold() in core.PROTECTED or to == core._default(project, git, remote),
        "elsewhere": apart or to != branch,
    }


def _at(project: Path, git: str, branch: str) -> str:
    """The commit a branch is at. Refused where it has none yet."""
    ref = f"refs/heads/{branch}^{{commit}}"
    code, out, _said = core._in(project, git, "rev-parse", "-q", "--verify", ref)
    if code != 0:
        raise core.Refused(core.NO_COMMIT)
    return out.decode("ascii", "replace").strip()


def outgoing(project: Path) -> tuple[dict, str, int | None]:
    """A push as it stands now: its `target`, the commit that would be the branch's there, and how
    many commits that sends - as this repository knows the remote (nothing is fetched): the ones
    its branch there has not or, where that one is not known, none of its branches has. None where
    nothing of that remote is known here."""
    to = core.target(project)
    git, _folder = core.repository(project)
    sha = core._at(project, git, to["branch"])
    refs = f"refs/remotes/{to['remote']}/"
    code, known, _said = core._in(project, git, "for-each-ref", "--format=%(refname)", refs)
    names = known.decode("utf-8", "replace").splitlines() if code == 0 else []
    if not names:
        return to, sha, None
    there = f"{refs}{to['to']}"
    has = [there] if there in names else [f"--remotes={to['remote']}"]
    code, out, _said = core._in(
        project, git, *core.NO_GRAPH, "rev-list", "--count", sha, "--not", *has, "--"
    )
    return to, sha, int(out) if code == 0 else None


def _goes(of: str, pushes: str) -> tuple[str, bool]:
    """The remote a push goes to - the one set for pushes, else the branch's (`of`) -, and whether
    that is another one than the branch's."""
    return (pushes, True) if pushes and pushes != of else (of, False)


def _home(remotes: Sequence[str]) -> str:
    """The remote a branch that tracks none is published to."""
    return "origin" if "origin" in remotes else remotes[0]


# An address on github.com as git writes one - https, ssh, scp-like (`git@github.com:o/r`).
ON_GITHUB = re.compile(
    r"(?:(?:https?|ssh|git)://(?:[^/@]+@)?|[^/@:]+@)github\.com(?::\d+)?[:/]", re.I
)


def _remote_names(
    project: Path, git: str, until: float, seen: dict, remotes: Sequence[str]
) -> dict:
    """What the page calls the remotes of the open branch (`seen`: `_parsed`). `remote`: where a
    push of it goes, as `target` has it (`_goes`) - "GitHub" where that is github.com alone, else
    its own name. `pulls_from`: the one it follows, or would, where its pushes go to another one -
    both by their own names then. `upstream_here`: it follows a branch of this repository's own,
    so no remote. None where there is none, the setting is an address and no remote's name, or
    the look's time ran out: the rest of the state stands. The remote is not asked."""
    names: dict = {"remote": None, "pulls_from": None, "upstream_here": False}
    try:
        follows, pushes, here = core._ways(project, git, seen["branch"] or "", until)
        if seen["upstream"] and here:
            return {**names, "upstream_here": True}
        if not remotes:
            return names
        of = follows[0] if follows else core._home(remotes)
        remote, apart = core._goes(of, pushes)
        if remote not in remotes:
            return names
        if apart:
            return {**names, "remote": remote, "pulls_from": of if of in remotes else None}
        asked = ("remote", "get-url", "--push", "--all", "--", remote)
        at = (core._said(project, git, until, *asked) or "").splitlines()
    except core.Refused:
        return names
    github = at and all(map(core.ON_GITHUB.match, at))
    return {**names, "remote": "GitHub" if github else remote}


def _home_of(project: Path, git: str) -> str:
    """`_home` of the repository's remotes. Refused (`NO_REMOTE`) where it has none."""
    code, out, _said = core._in(project, git, "remote")
    remotes = out.decode("utf-8", "replace").split() if code == 0 else []
    if not remotes:
        raise core.Refused(core.NO_REMOTE)
    return core._home(remotes)


def _there(project: Path, git: str, until: float, branch: str, remotes: Sequence[str]) -> str:
    """The remote's branch of an open branch's name ("origin/main"), where this repository has it
    though the open one tracks none on a remote; "" else. Refused once the look's time is spent."""
    name = f"{core._home(remotes)}/{branch}"
    ref = f"refs/remotes/{name}^{{commit}}"
    if core._said(project, git, until, "rev-parse", "-q", "--verify", ref) is None:
        return ""
    return "" if core._ways(project, git, branch, until)[0] else name


def _open_there(project: Path) -> tuple[str, str]:
    """The open branch, and its `_there`; both "" where HEAD is on none."""
    git, until = core._looking(project)
    try:
        branch = core._head_branch(project, git)
    except core.Refused:
        return "", ""
    remotes = (core._said(project, git, until, "remote") or "").split()
    return branch, core._there(project, git, until, branch, remotes) if remotes else ""


def there(project: Path) -> str:
    """The remote's branch the open branch could track (`_there`)."""
    return core._open_there(project)[1]


def track(project: Path) -> str:
    """The open branch follows the remote's branch of its name (`there`) from now on: what git
    said. Nothing is sent or fetched and no commit moves: a push would be refused where that one is
    ahead, and leave the branch tracking none."""
    git, _folder = core.repository(project)
    branch, there = core._open_there(project)  # (one read: a switch meanwhile changes neither)
    if not there:
        raise core.Refused(core.NOTHING_TO_TRACK)
    asked = ("branch", f"--set-upstream-to=refs/remotes/{there}", branch)
    code, out, said = core._in(project, git, *asked)
    if code != 0:
        raise core.Refused(f"git branch failed: {core._text(out, said)[-core.TAIL :]}")
    return core._text(out, said)


def fetch(project: Path) -> str:
    """`git fetch`, of the branch's remote (or origin): what git said. The working tree and the
    branches are not touched; what `state` says of ahead and behind is up to date afterwards."""
    git, _folder = core.repository(project)
    return core._ran(project, git, "fetch", "fetch", "--no-recurse-submodules")


def _one_file(one: Path, two: Path) -> bool:
    try:
        return os.path.samestat(one.lstat(), two.lstat())
    except OSError:
        return False


def _stands_on(project: Path, git: str, sha: str) -> bool:
    """Whether the user's commits stand on `sha` already, in one line: a rebase writes none anew."""
    if core._in(project, git, "merge-base", "--is-ancestor", sha, "HEAD")[0] != 0:
        return False
    code, merges, _said = core._in(project, git, "rev-list", "-1", "--merges", f"{sha}..HEAD", "--")
    return code == 0 and not merges.strip()


def _written_over(project: Path, git: str, folder: Path, rebase: bool) -> list[str]:
    """The files a pull of what was just fetched (`FETCH_HEAD`) would write over unasked
    (`_in_the_way`). A rebase begins from the remote's commit, and writes the user's own anew one by
    one: a file one of them has, taken out of git since, too. None where HEAD has no commit yet:
    git looks itself there. Nor a tracked file whose name's case alone changes, on a disk that takes
    the two for one: git guards the user's edits in it."""
    if core._in(project, git, "rev-parse", "-q", "--verify", "HEAD")[0] != 0:
        return []
    found: set[str] = set()
    gone: set[str] = set()
    # (a line: the commit, "not-for-merge" or nothing, what it is)
    for line in (folder / "FETCH_HEAD").read_text("utf-8", "replace").splitlines():
        sha, no, _what = line.split("\t", 2)
        if no:
            continue
        touched = core._touched(project, git, sha, "HEAD.." if rebase else "HEAD...")
        deleted = {path for path, (letter, _mode) in touched.items() if letter == "D"}
        found |= touched.keys() - deleted
        gone |= deleted
        if rebase and not core._stands_on(project, git, sha):
            names = ("--format=", "--name-only", "-z", "--no-renames", "--diff-filter=d")
            asked = ("log", "--no-show-signature", *names, f"{sha}..HEAD", "--")
            code, out, said = core._in(
                project,
                git,
                *core.UNASKED,
                *asked,
                seconds=core.SHORT_SECONDS,
                **core.UNASKED_ENV,
            )
            if code != 0:
                raise core.Refused(f"git log failed: {core._text(out, said)[-core.TAIL :]}")
            found |= {path for path in out.decode("utf-8", "replace").split("\0") if path}
    way = core._in_the_way(project, git, found)
    # (A rebase begins only where no tracked file is edited: any tracked twin does there.)
    own = [one for one in core._letters(project, git) if rebase or one in gone] if way else []
    twins = {one.casefold(): one for one in own}

    def renamed(path: str) -> bool:
        twin = twins.get(path.casefold())
        return twin is not None and core._one_file(project / twin, project / path)

    return sorted(path for path in way if not renamed(path))


def _marked_in(project: Path, git: str, refused: core.Refused) -> list[str]:
    # Git lists the files it would overwrite one per line, even in a translated message.
    listed = {line.removeprefix("\t") for line in str(refused).splitlines()}
    return [
        path
        for path, flag in core._letters(project, git).items()
        if (flag.islower() or flag == "S") and path in listed
    ]


def pull(project: Path, rebase: bool = False, of: str = "") -> str:
    """`git pull --ff-only` - the branch moves on to what its upstream has, and only where that
    is a plain step forward - or, `rebase`, the user's own commits put onto it (`--rebase`).
    Never an autostash: git refuses over files not committed, in its words. What git said.
    Refused while a merge, a rebase or the like is under way; a rebase that meets a conflict is
    aborted (`ABORTED`, with git's words) - the bar has no way to go on with one - and the
    branch is as it was. `of`: another branch of the remote (`_home_of`), merged into the open one
    as `git pull --no-rebase origin main` does - a merge git cannot end by itself stays open, the
    conflicts in the files (`Unfinished`, `MERGE_OPEN`); git begins none over files not committed
    that it would write, nor KOLONİ over one git would lose an edit in (`_assumed`). Refused, too,
    over a file git would write over unasked (`_written_over`): it is fetched first, then looked at,
    then pulled.
    shortcut: what is pushed there between that fetch and the pull's own is not looked at; merge
    and rebase the commit fetched by hand if ever seen."""
    git, folder = core.repository(project)
    # (Looked at before it is tried: the rebase aborted below is this pull's own, never one the
    # user had under way.)
    if under_way := core._under_way(folder):
        raise core.Refused(f"{under_way} is under way in the repository: finish or abort it first")
    how, where = ["--rebase"] if rebase else ["--ff-only"], []
    if of:
        core._head_branch(project, git)
        if core.identity(project) is None:  # (git would make a name up, or stop half way)
            raise core.Refused(core.NO_IDENTITY)
        # (`--ff`: the user's `merge.ff=only` - `pull.ff=only` in an older git - refuses a merge)
        how, where = (
            ["--no-rebase", "--ff", "--no-edit"],
            ["--", core._home_of(project, git), f"refs/heads/{of}"],
        )
    # (git before 2.27 takes --no-autostash with --rebase alone)
    plain = [] if not rebase and core._version(git)[1] < (2, 27) else ["--no-autostash"]
    core._ran(project, git, "pull", "fetch", "--no-recurse-submodules", *where)
    if of and (marked := core._assumed(project, git, "FETCH_HEAD")):
        raise core.Refused(core.ASSUMED.format(files=", ".join(marked[:5])))
    if way := core._written_over(project, git, folder, rebase):
        raise core.Refused(core.WRITTEN_OVER.format(files=", ".join(way[:5])))
    try:
        return core._ran(
            project, git, "pull", "pull", *how, *plain, "--no-recurse-submodules", *where
        )
    except core.Refused as refused:
        if of and core._under_way(folder) == "a merge":
            files = ", ".join(core._unmerged(project, git))[: core.TAIL] or "no file"
            raise core.Unfinished(
                f"{core.MERGE_OPEN.format(of=of, files=files)}\n{refused}"
            ) from None
        if not rebase or core._under_way(folder) != "a rebase":
            if marked := core._marked_in(project, git, refused):
                raise core.Refused(core.ASSUMED.format(files=", ".join(marked[:5]))) from None
            raise
        code, out, said = core._in(project, git, "rebase", "--abort", seconds=core.SYNC_SECONDS)
        if code != 0:
            raise core.Refused(
                f"{refused}\nand git rebase --abort failed: {core._text(out, said)[-core.TAIL :]}"
            ) from None
        raise core.Refused(f"{core.ABORTED}\n{refused}") from None


def give_up_merge(project: Path) -> str:
    """`git merge --abort`: the branch and its files as before the merge under way; what was settled
    of it goes. git refuses where a file it brought was changed since and not staged, in its
    words."""
    git, folder = core.repository(project)
    if core._under_way(folder) != "a merge":
        raise core.Refused(core.NO_MERGE)
    code, out, said = core._in(project, git, "merge", "--abort", seconds=core.SYNC_SECONDS)
    if code != 0:
        raise core.Refused(f"git merge --abort failed: {core._text(out, said)[-core.TAIL :]}")
    return core._text(out, said)


def push(project: Path, publish: bool = False, *, shown: tuple[dict, str] | None = None) -> str:
    """Push the branch HEAD is on to where `target` says, nothing forced, no tag along: what git
    said. A branch that is on no remote yet goes up only with `publish` (and follows it from
    then on); without, Refused (`NO_UPSTREAM`, `NOT_TRACKED`). Whether a push to a `protected`
    branch, or one that goes `elsewhere`, is asked about once more is the caller's (the route
    asks). `shown`: the target and the commit the user was shown (`outgoing`) - that commit is sent
    there, whatever the branch or the settings say by now. A publish names the branch to git, so
    that it follows the one there from then on: it is looked at right before, and `Moved` where it
    is at another commit. What is committed in the moment between that look and git's own goes
    along."""
    to, sha = shown or (core.target(project), "")
    if to["publish"] and not publish:
        there = core.there(project)
        raise core.Refused(core.NOT_TRACKED.format(there=there) if there else core.NO_UPSTREAM)
    git, _folder = core.repository(project)
    source, follow = sha or f"refs/heads/{to['branch']}", []
    if to["publish"]:
        source, follow = f"refs/heads/{to['branch']}", ["--set-upstream"]
        if sha and core._at(project, git, to["branch"]) != sha:
            raise core.Moved(core.WAS_MOVED)
    spec = f"{source}:refs/heads/{to['to']}"
    return core._ran(project, git, "push", "push", *follow, "--", to["remote"], spec)
