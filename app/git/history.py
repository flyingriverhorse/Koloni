"""Source Control (0.1.11): the branch's history - its last commits, read only. Part of `app.git`.

What a commit says of itself - its subject, its author's name - is the repository's words: shown
as text, cut, on one line; never read as anything else.
"""

from pathlib import Path

from app import git as core

LOG_MOST = 200
SUBJECT_MOST = 200
NAME_MOST = 80
# What a commit's line holds, each field ended by a NUL - the one byte no commit, author or ref
# name can hold: what a commit says of itself cannot end a field, start a row or name a ref.
_FIELDS = ("%H", "%P", "%ct", "%an", "%D", "%s")


def _refs(decorated: str) -> list[str]:
    """What points at a commit, by short names, from git's full ones (`--decorate=full`, parted
    by ", " - a ref's name holds no space): a branch `main`, a remote's `origin/main`, a tag
    `tag: v1`, and `HEAD` where HEAD is there. Anything else git says there (a stash, `grafted`
    of a shallow copy) is left out."""
    found: list[str] = []
    for one in decorated.split(", "):
        head, _, ref = one.rpartition("HEAD -> ")
        if one == "HEAD" or head or one.startswith("HEAD -> "):
            found.append("HEAD")
        if ref.startswith("refs/heads/"):
            found.append(ref.removeprefix("refs/heads/"))
        elif ref.startswith("refs/remotes/"):
            found.append(ref.removeprefix("refs/remotes/"))
        elif ref.startswith("tag: refs/tags/"):
            found.append("tag: " + ref.removeprefix("tag: refs/tags/"))
    return sorted(set(found), key=found.index)


def log(project: Path, most: int = 50) -> list[dict] | None:
    """The last `most` commits (at most `LOG_MOST`) that HEAD holds, newest first: each its id
    (`sha`), its parents' ids, its subject and its author's name (one line each, cut), when it
    was committed (`at`, seconds) and the branches and tags that point at it (`refs`, by their
    short names; "HEAD" where HEAD is there). A look as `where` takes one: read only, in its
    time, no program of the repository's run. [] before the first commit; None where the
    project shows no git or git does not answer."""
    most = max(1, min(most, core.LOG_MOST))
    try:
        git, until = core._looking(project)
        if core._said(project, git, until, "rev-parse", "-q", "--verify", "HEAD") is None:
            return []
        said = core._said(
            project,
            git,
            until,
            "log",
            f"--max-count={most}",
            "--no-show-signature",
            "--decorate=full",
            "-z",
            "--format=" + "%x00".join(core._FIELDS),
            "HEAD",
            "--",
        )
    except core.Refused:
        return None
    if said is None:
        return None
    # (-z ends each commit with a NUL too: the fields come six by six)
    fields, width, found = said.split("\0"), len(core._FIELDS), []
    for at in range(0, len(fields) - width + 1, width):
        sha, parents, when, author, decorated, subject = fields[at : at + width]
        if len(sha) != 40:
            break  # (not a line of this format: nothing after it is trusted)
        found.append(
            {
                "sha": sha,
                "parents": parents.split(),
                "at": int(when) if when.isdigit() else None,
                "author": " ".join(author.split())[: core.NAME_MOST],
                "refs": core._refs(decorated),
                "subject": " ".join(subject.split())[: core.SUBJECT_MOST],
            }
        )
    return found
