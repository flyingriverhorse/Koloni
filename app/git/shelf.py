"""Source Control (0.1.11): the repository's stashes - what is set aside, set something aside, bring
one back, drop one. Part of `app.git`.

A stash never leaves the machine. Bringing one back may meet a conflict, which git says and
`state` then lists; dropping one throws work away for good, so a stash is dropped by the commit it
is - not by its place in the list, which moves as stashes come and go - and whoever calls asks
first (the bar confirms, the Orchestrator's tool is a card at every level).
"""

from pathlib import Path

from app import git as core

NO_SUCH_STASH = "there is no such stash any more: the list changed - read it again"
NOTHING_TO_STASH = "there is nothing to set aside: the folder is as the last commit has it"
PARTLY_BACK = (
    "it did not go back on cleanly - a conflict, or a file in the way: part of it may be in "
    "the folder now, and the stash is kept"
)
STASH_MESSAGE = 200
MOST_STASHES = 100


def stashes(project: Path) -> list[dict] | None:
    """The stashes, newest first: each its place in the list (`index`: stash@{index}), the commit
    it is (`sha`), what git or the user said of it (`message`) and when it was made (`at`, the
    seconds of its commit's date). The newest `MOST_STASHES`. Read only, in one look's time; None
    where the project shows no git or git does not answer."""
    try:
        git, until = core._looking(project)
        listed = core._said(
            project,
            git,
            until,
            "stash",
            "list",
            "-z",
            f"--max-count={core.MOST_STASHES}",
            "--format=%H%x1f%ct%x1f%gs",
        )
    except core.Refused:
        return None
    if listed is None:
        return None
    found = []
    for index, one in enumerate(part for part in listed.split("\0") if part.strip()):
        sha, at, message = (one.strip().split("\x1f") + ["", ""])[:3]
        found.append(
            {
                "index": index,
                "sha": sha,
                "at": int(at) if at.isdigit() else None,
                "message": " ".join(message.split())[: core.STASH_MESSAGE],
            }
        )
    return found


def _stash(project: Path, git: str, *args: str, seconds: float | None = None):
    """`git stash ...` in the project, as `_in` runs git - but for its telling git that every
    pathspec is literal: stash has pathspecs of its own (":/", the whole tree, for the new files
    of `--include-untracked`), and read literally they name nothing. No pathspec is given here:
    a stash is named by its place, found from its commit (`_nth`)."""
    return core.run(
        [git, "-c", "core.fsmonitor=false", "-c", "safe.bareRepository=explicit", *args],
        project,
        core.SHORT_SECONDS if seconds is None else seconds,
    )


def _nth(project: Path, git: str, sha: str) -> str:
    """The stash that is this commit, as git names it now (`stash@{n}`). Refused where none is:
    the list moved since it was read."""
    code, out, _said = core._in(project, git, "stash", "list", "-z", "--format=%H")
    held = [one.strip() for one in out.decode("ascii", "replace").split("\0") if one.strip()]
    if code != 0 or not sha or sha not in held:
        raise core.Refused(core.NO_SUCH_STASH)
    return f"stash@{{{held.index(sha)}}}"


def stash_put(
    project: Path, message: str = "", untracked: bool = False, no_hooks: Path | None = None
) -> str:
    """Set aside what is changed in the folder and the index (`git stash push`), with the new
    files too where `untracked` - the folder is then as the last commit has it. `message`: one
    line of the user's for the list. What git said. Refused where there is nothing to set aside,
    or by git in its words. `no_hooks`: as `stage`'s."""
    said = " ".join(message.split())[: core.STASH_MESSAGE]
    git, _folder = core.repository(project)
    seen = core.state(project)
    if seen is None:
        raise core.Refused(core.NO_ANSWER_HERE)
    if not (seen["staged"] or seen["changed"] or seen["conflicted"]) and not (
        untracked and seen["untracked"]
    ):
        raise core.Refused(core.NOTHING_TO_STASH)
    with core._hookless(no_hooks) as hooks:
        code, out, err = core._stash(
            project,
            git,
            *hooks,
            "stash",
            "push",
            *(["--include-untracked"] if untracked else []),
            *([f"--message={said}"] if said else []),
            seconds=core.COMMIT_SECONDS,
        )
    if code != 0:
        raise core.Refused(f"git stash failed: {core._text(out, err)[-core.TAIL :]}")
    return core._text(out, err)[-core.TAIL :]


def stash_apply(project: Path, sha: str, pop: bool = False, no_hooks: Path | None = None) -> str:
    """Bring the stash that is commit `sha` back onto the folder (`git stash apply <commit>`: by
    the commit itself, so no stash that came or went meanwhile can be taken for it) - and, `pop`,
    drop it once it went on cleanly. What git said. Where it does not go on cleanly - a conflict,
    a file in the way - part of it may be in the folder, the stash is kept, `state` lists the
    files in conflict, and that is said (`PARTLY_BACK`) with git's words. Refused where there is
    no such stash any more."""
    git, _folder = core.repository(project)
    core._nth(project, git, sha)  # (a stash still: not any commit of that id)
    with core._hookless(no_hooks) as hooks:
        code, out, err = core._stash(
            project, git, *hooks, "stash", "apply", sha, seconds=core.COMMIT_SECONDS
        )
    if code != 0:
        raise core.Refused(f"{core.PARTLY_BACK}:\n{core._text(out, err)[-core.TAIL :]}")
    if pop:
        core.stash_drop(project, sha)
    return core._text(out, err)[-core.TAIL :]


def stash_drop(project: Path, sha: str) -> None:
    """Drop the stash that is commit `sha`: what it holds is gone for good. git drops a stash by
    its place in the list, which moves as stashes come and go: what it says it dropped is held
    against `sha`, and another one - a stash that came in the moment between - is put back
    (`git stash store`) and the drop refused. Refused where there is no such stash any more."""
    git, _folder = core.repository(project)
    code, out, err = core._stash(project, git, "stash", "drop", core._nth(project, git, sha))
    said = core._text(out, err)
    if code != 0:
        raise core.Refused(f"git stash failed: {said[-core.TAIL :]}")
    dropped = said.rsplit("(", 1)[-1].split(")", 1)[0].strip()  # "Dropped stash@{0} (<sha>)"
    if dropped != sha and len(dropped) == len(sha):
        core._stash(project, git, "stash", "store", "-m", "put back by KOLONI", dropped)
        raise core.Refused(core.NO_SUCH_STASH)
