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
BACK_NOT_DROPPED = "it is back in the folder, but the stash was not dropped"
KOLONI_STAYS = "not set aside, as nothing in .koloni/ is - KOLONİ's own, it stays as it is"
KOLONI_STAGED = (
    "nothing was set aside: a change in .koloni/ is staged, and a stash would take it along - "
    "unstage it first (KOLONİ's own folder stays as it is)"
)
KOLONI_HELD = (
    "not brought back: this stash holds files in .koloni/, KOLONİ's own folder, which KOLONİ "
    "does not write from a stash - it is yours to apply with git yourself"
)
STASH_MADE = (
    "a stash was made all the same - it is in the list - and the folder still holds the changes"
)
NO_STASH_MADE = "nothing was set aside: git made no stash"
STASH_MESSAGE = 200
MOST_STASHES = 100
# What a stash KOLONİ makes never holds: KOLONİ's own folder (`:/`-rooted, any case).
NOT_KOLONI = ":(exclude,top,icase).koloni"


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
            *core.READ_PLAIN,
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
        if not core.AN_ID.fullmatch(sha):
            break  # (not a line of this format: nothing after it is trusted)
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
    of `--include-untracked`), and read literally they name nothing - nor where the environment
    says so (`GIT_LITERAL_PATHSPECS`). The pathspecs given here are KOLONİ's own (`NOT_KOLONI`,
    `_koloni_in`); a stash is named by its place, found from its commit (`_nth`)."""
    return core.run(
        [git, "-c", "core.fsmonitor=false", "-c", "safe.bareRepository=explicit", *args],
        project,
        core.SHORT_SECONDS if seconds is None else seconds,
        GIT_LITERAL_PATHSPECS="0",
    )


def _koloni_in(project: Path, git: str, *args: str) -> list[str]:
    """What of `.koloni` - KOLONİ's own folder, or a file of that name; `:/`-rooted, any case - a
    git command that lists paths (`-z`) names, run as `_stash` runs one. Refused where it fails:
    nothing is taken for none."""
    code, out, err = core._stash(project, git, *args, "--", ":(top,icase).koloni")
    if code != 0:
        raise core.Refused(f"git {args[0]} failed: {core._text(out, err)[-core.TAIL :]}")
    return core._listed(out)


def _nth(project: Path, git: str, sha: str) -> tuple[str, dict[str, str]]:
    """The stash that is this commit, as git names it now (`stash@{n}`), and what was said of
    each stash then (`%gs`, by its commit). Refused where none is: the list moved since it was
    read."""
    code, out, _said = core._in(
        project, git, "stash", "list", "-z", *core.READ_PLAIN, "--format=%H%x1f%gs"
    )
    rows = [
        one.strip().split("\x1f", 1) + [""] for one in out.decode("utf-8", "replace").split("\0")
    ]
    held = [row[0] for row in rows if row[0]]
    if code != 0 or not sha or sha not in held:
        raise core.Refused(core.NO_SUCH_STASH)
    return f"stash@{{{held.index(sha)}}}", {row[0]: row[1] for row in rows}


def stash_put(
    project: Path, message: str = "", untracked: bool = False, no_hooks: Path | None = None
) -> str:
    """Set aside what is changed in the folder and the index (`git stash push`), with the new
    files too where `untracked` - the folder is then as the last commit has it, but for
    `.koloni/`: KOLONİ's own is never set aside (`NOT_KOLONI`), and what of it stays is said
    (`KOLONI_STAYS`). `message`: one line of the user's for the list. What git said. Refused
    where there is nothing else to set aside, where a change of `.koloni/` is staged (a stash's
    trees are made of the whole index: it would go in - `KOLONI_STAGED`), where git made no
    stash, or by git in its words - and where it failed after it made one, that is said
    (`STASH_MADE`). `no_hooks`: as `stage`'s."""
    said = " ".join(message.split())[: core.STASH_MESSAGE]
    git, _folder = core.repository(project)
    seen = core.state(project)
    if seen is None:
        raise core.Refused(core.NO_ANSWER_HERE)
    # (read from the index itself: `state` leaves some of KOLONİ's own paths out, and a rename's
    # other side counts too)
    staged = core._koloni_in(project, git, "diff", "--cached", "--name-only", "--no-renames", "-z")
    if staged:
        raise core.Refused(f"{core.KOLONI_STAGED}: {', '.join(staged)[:500]}")
    lists = ("staged", "changed", "conflicted", *(["untracked"] if untracked else []))
    paths = [one["path"] for name in lists for one in seen[name]]
    stays = sorted({path for path in paths if path.casefold().partition("/")[0] == ".koloni"})
    stayed = f"\n{core.KOLONI_STAYS}: {', '.join(stays)[:500]}" if stays else ""
    if len(stays) == len(set(paths)):
        raise core.Refused(core.NOTHING_TO_STASH + stayed)

    def held() -> int:  # (how many stashes there are: one more where git made one)
        listed = core._in(project, git, "stash", "list", *core.READ_PLAIN, "--format=%H")
        return len(listed[1].split())

    before = held()
    with core._hookless(no_hooks) as hooks:
        code, out, err = core._stash(
            project,
            git,
            *hooks,
            # (git sets the changes back with `git apply`: a repository's `apply.whitespace=error`
            # would fail it on a line of the last commit's, after the stash was made)
            *("-c", "apply.whitespace=nowarn"),
            "stash",
            "push",
            *(["--include-untracked"] if untracked else []),
            *([f"--message={said}"] if said else []),
            "--",
            core.NOT_KOLONI,
            seconds=core.COMMIT_SECONDS,
        )
    words, made = core._text(out, err)[-core.TAIL :], held() > before
    if code != 0:
        raise core.Refused(f"git stash failed: {words}" + (f"\n{core.STASH_MADE}" if made else ""))
    if not made:  # (git said "No local changes to save", in its words)
        raise core.Refused(f"{core.NO_STASH_MADE}: {words}{stayed}")
    return words + stayed


def stash_apply(project: Path, sha: str, pop: bool = False, no_hooks: Path | None = None) -> str:
    """Bring the stash that is commit `sha` back onto the folder (`git stash apply <commit>`: by
    the commit itself, so no stash that came or went meanwhile can be taken for it) - and, `pop`,
    drop it once it went on cleanly. What git said. Where it does not go on cleanly - a conflict,
    a file in the way - part of it may be in the folder, the stash is kept, `state` lists the
    files in conflict, and that is said (`PARTLY_BACK`) with git's words. Refused where there is
    no such stash any more - and, popped, where it went back on but was not dropped
    (`BACK_NOT_DROPPED`). Refused, nothing of it applied, where it holds anything of `.koloni/`,
    whoever made it (`KOLONI_HELD`). `no_hooks`: as `stage`'s, for the drop too."""
    git, _folder = core.repository(project)
    core._nth(project, git, sha)  # (a stash still: not any commit of that id)
    # (what it would write there: its change of the files git tracks, and the new files it holds)
    listing = ("diff-tree", "-r", "--root", "--no-commit-id", "--name-only", "--no-renames", "-z")
    found = core._koloni_in(project, git, *listing, f"{sha}^1", sha)
    if core._in(project, git, "rev-parse", "-q", "--verify", f"{sha}^3")[0] == 0:
        found += core._koloni_in(project, git, *listing, f"{sha}^3")
    if found:
        raise core.Refused(f"{core.KOLONI_HELD}: {', '.join(sorted(set(found)))[:500]}")
    with core._hookless(no_hooks) as hooks:
        code, out, err = core._stash(
            project, git, *hooks, "stash", "apply", sha, seconds=core.COMMIT_SECONDS
        )
    if code != 0:
        raise core.Refused(f"{core.PARTLY_BACK}:\n{core._text(out, err)[-core.TAIL :]}")
    if pop:
        try:
            core.stash_drop(project, sha, no_hooks)
        except core.Refused as refused:
            raise core.Refused(f"{core.BACK_NOT_DROPPED}: {refused}") from None
    return core._text(out, err)[-core.TAIL :]


def stash_drop(project: Path, sha: str, no_hooks: Path | None = None) -> None:
    """Drop the stash that is commit `sha`: what it holds is gone for good. git drops a stash by
    its place in the list, which moves as stashes come and go: the id git says it dropped (on its
    output; a hook's words go to its errors) is held against `sha`, and another one - a stash that
    came in the moment between - is put back on top (`git stash store`), with what was said of it,
    and the drop refused; where it cannot be put back its id is said, to bring it back by. Where
    git names no id the drop is said to have failed, with git's words: it may be gone. Refused
    where there is no such stash any more. `no_hooks`: as `stage`'s."""
    git, _folder = core.repository(project)
    place, said_of = core._nth(project, git, sha)
    with core._hookless(no_hooks) as hooks:
        code, out, err = core._stash(project, git, *hooks, "stash", "drop", place)
        if code != 0:
            raise core.Refused(f"git stash failed: {core._text(out, err)[-core.TAIL :]}")
        dropped = core.AN_ID.findall(out.decode("ascii", "replace"))
        if sha in dropped:
            return
        if len(dropped) != 1:
            raise core.Refused(
                f"git dropped {place} and did not say which stash that was - read the list "
                f"again: {core._text(out, err)[-core.TAIL :]}"
            )
        (other,) = dropped
        if other not in said_of:  # (it came after the list was read: its commit says it too)
            told = core._in(project, git, "log", "-1", *core.READ_PLAIN, "--format=%s", other, "--")
            said_of[other] = told[1].decode("utf-8", "replace").strip()
        code, out, err = core._stash(
            project, git, *hooks, "stash", "store", f"--message={said_of[other]}", other
        )
    if code != 0:
        raise core.Refused(
            f"git dropped another stash, one that came in meanwhile, and could not put it back: "
            f"it is commit {other} (git stash store {other} brings it back) - "
            f"{core._text(out, err)[-core.TAIL :]}"
        )
    raise core.Refused(core.NO_SUCH_STASH)
