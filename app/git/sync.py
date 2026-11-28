"""Source Control (0.1.11): the user's own fetch, pull and push of the project's repository, from
KOLONİ's page. Part of `app.git`.

Each is what the user would type in a terminal - `git fetch`, `git pull --ff-only`, `git push` - run
as they would run it: their remote, their credentials, their hooks. Not an agent's push: that one is
`remote.push_one`, which sends one commit of KOLONİ's making to a branch of KOLONİ's naming and
reads nothing of the repository's it could be steered by. Here the branch and the remote are the
user's own, and the click is theirs (the routes take it from the app's own page only).

What still holds: no protocol that runs a program (`ext::`) and no plain http (`remote.PUSH_OWN`),
no terminal prompt (a missing credential fails, it does not hang), nothing forced, no tag sent
along, a branch named to git by its full ref - never as a word git could read as an option.
"""

from pathlib import Path

from app import git as core

NO_BRANCH = "HEAD is on no branch: switch to one first"
NO_REMOTE = "the repository has no remote to reach"
NO_UPSTREAM = "the branch is on no remote yet: publish it first"
SYNC_SECONDS = 120.0
# The names a push never goes to without the user being asked once more, beside the remote's own
# default branch.
PROTECTED = ("main", "master")
_QUIET = {"GIT_TERMINAL_PROMPT": "0"}


def _head_branch(project: Path, git: str) -> str:
    """The branch HEAD is on. Refused (`NO_BRANCH`) where it is on none."""
    code, out, _said = core._in(project, git, "symbolic-ref", "-q", "--short", "HEAD")
    name = out.decode("utf-8", "replace").strip()
    if code != 0 or not name:
        raise core.Refused(core.NO_BRANCH)
    return name


def _setting(project: Path, git: str, key: str) -> str:
    code, out, _said = core._in(project, git, "config", "--get", key)
    return out.decode("utf-8", "replace").strip() if code == 0 else ""


def _ran(project: Path, git: str, what: str, *args: str) -> str:
    """One of the user's own network commands, run: what git said, its last lines. Refused, with
    those lines, where git did not end well - or not in `SYNC_SECONDS`."""
    under_way = core._under_way(core.repository(project)[1])
    if under_way and what == "pull":
        raise core.Refused(f"{under_way} is under way in the repository: finish or abort it first")
    code, out, said = core._in(
        project, git, *core.PUSH_OWN, *args, seconds=core.SYNC_SECONDS, **core._QUIET
    )
    words = core._text(out, said)[-core.TAIL :]
    if code != 0:
        raise core.Refused(f"git {what} failed: {words}")
    return words


def target(project: Path) -> dict:
    """Where a push of the branch HEAD is on would go: `branch`, the `remote` and the branch
    `to` there (its upstream; where it has none, a branch of its own name on "origin" - or on
    the one remote there is - and `publish` True: it is not there yet), and `protected`: `to` is
    main, master or that remote's default branch. Refused where HEAD is on no branch or the
    repository has no remote."""
    git, _folder = core.repository(project)
    branch = core._head_branch(project, git)
    remote = core._setting(project, git, f"branch.{branch}.remote")
    merged = core._setting(project, git, f"branch.{branch}.merge")
    publish = not (remote and remote != "." and merged.startswith("refs/heads/"))
    if publish:
        code, out, _said = core._in(project, git, "remote")
        remotes = out.decode("utf-8", "replace").split() if code == 0 else []
        if not remotes:
            raise core.Refused(core.NO_REMOTE)
        remote = "origin" if "origin" in remotes else remotes[0]
    to = branch if publish else merged.removeprefix("refs/heads/")
    code, out, _said = core._in(
        project, git, "symbolic-ref", "-q", "--short", f"refs/remotes/{remote}/HEAD"
    )
    default = out.decode("utf-8", "replace").strip().removeprefix(f"{remote}/") if code == 0 else ""
    return {
        "branch": branch,
        "remote": remote,
        "to": to,
        "publish": publish,
        "protected": to.casefold() in core.PROTECTED or to == default,
    }


def fetch(project: Path) -> str:
    """`git fetch`, of the branch's remote (or origin): what git said. The working tree and the
    branches are not touched; what `state` says of ahead and behind is up to date afterwards."""
    git, _folder = core.repository(project)
    return core._ran(project, git, "fetch", "fetch", "--no-recurse-submodules")


def pull(project: Path, rebase: bool = False) -> str:
    """`git pull --ff-only` - the branch moves on to what its upstream has, and only where that
    is a plain step forward - or, `rebase`, the user's own commits put onto it (`--rebase`, no
    autostash: git refuses over files not committed, in its words). What git said. Refused while
    a merge, a rebase or the like is under way."""
    git, _folder = core.repository(project)
    how = ["--rebase", "--no-autostash"] if rebase else ["--ff-only"]
    return core._ran(project, git, "pull", "pull", *how, "--no-recurse-submodules")


def push(project: Path, publish: bool = False) -> str:
    """Push the branch HEAD is on to where `target` says, nothing forced, no tag along: what git
    said. A branch that is on no remote yet goes up only with `publish` (and follows it from
    then on); without, Refused (`NO_UPSTREAM`). Whether a push to a `protected` branch is asked
    about once more is the caller's (the route asks)."""
    to = core.target(project)
    if to["publish"] and not publish:
        raise core.Refused(core.NO_UPSTREAM)
    git, _folder = core.repository(project)
    spec = f"refs/heads/{to['branch']}:refs/heads/{to['to']}"
    follow = ["--set-upstream"] if to["publish"] else []
    return core._ran(project, git, "push", "push", *follow, "--", to["remote"], spec)
