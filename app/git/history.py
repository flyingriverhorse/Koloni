"""The branch's history: its last commits, read only. Part of `app.git`.

What a commit says of itself - its subject, its author's name - is the repository's words: shown
as text, cut, on one line; never read as anything else.
"""

import re
from pathlib import Path

from app import git as core

LOG_MOST = 200
SUBJECT_MOST = 200
NAME_MOST = 80
# What a commit's line holds, each field ended by a NUL - the one byte no commit, author or ref
# name can hold: what a commit says of itself cannot end a field, start a row or name a ref.
_FIELDS = ("%H", "%P", "%ct", "%an", "%D", "%s")
# A commit's id: SHA-1, or SHA-256 in a repository made so.
AN_ID = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
# A log as KOLONİ reads it, whatever the repository's settings say: no signature checked (that
# runs a program of the repository's), in UTF-8.
READ_PLAIN = ("--no-show-signature", "--encoding=UTF-8")


def _refs(decorated: str, remotes: set[str]) -> list[str]:
    """What points at a commit, by short names, from git's full ones (`--decorate=full`, parted
    by ", " - a ref's name holds no space): a branch `main`, a remote's `origin/main`, a tag
    `tag: v1`, and `HEAD` where HEAD is there. A branch named as one of `remotes`' would be
    (`origin/main`, `foo/bar/main` of a remote `foo/bar`), as `HEAD`, or as one told apart so
    (`heads/x`), is named as git tells it apart - `heads/origin/main`, `heads/heads/x` -, never as
    the remote's, as HEAD or as another branch; a remote's own `HEAD` (`origin/HEAD`) is none of
    its branches - `origin/feature/HEAD` is one. Anything else git says there (a stash,
    `grafted` of a shallow copy) is left out."""
    found: list[str] = []
    for one in decorated.split(", "):
        head, _, ref = one.rpartition("HEAD -> ")
        if one == "HEAD" or head or one.startswith("HEAD -> "):
            found.append("HEAD")
        name = ref.partition("/")[2].partition("/")[2]  # (past refs/<kind>/)
        owner, _, last = name.rpartition("/")
        if ref.startswith("refs/heads/"):
            odd = name == "HEAD" or name.startswith("heads/")
            odd = odd or any(name.startswith(f"{remote}/") for remote in remotes)
            found.append(f"heads/{name}" if odd else name)
        elif ref.startswith("refs/remotes/") and not (
            last == "HEAD" and (owner in remotes or "/" not in owner)
        ):
            found.append(name)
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
        # ("origin" too where no remote is named so yet, as the git tool's branch has it)
        remotes = {"origin", *(core._said(project, git, until, "remote") or "").split()}
        said = core._said(
            project,
            git,
            until,
            "log",
            f"--max-count={most}",
            # (a child before its parents, whatever their dates say - the Graph's lanes lean on it
            # -, else by date: a merged branch's old commits keep no newer one out of the window,
            # as topological order did; the git tool reads the same 30)
            # shortcut: git walks the whole history for this order where the repository has no
            # commit-graph file; read in git's plain order (the Graph skips a parent drawn already)
            # if a large repository's Graph or git tool's log is seen to wait on it.
            "--date-order",
            *core.READ_PLAIN,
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
        if not core.AN_ID.fullmatch(sha):
            break  # (not a line of this format: nothing after it is trusted)
        found.append(
            {
                "sha": sha,
                "parents": parents.split(),
                "at": int(when) if when.isdigit() else None,
                "author": " ".join(author.split())[: core.NAME_MOST],
                "refs": core._refs(decorated, remotes),
                "subject": " ".join(subject.split())[: core.SUBJECT_MOST],
            }
        )
    return found


# As `git revert` writes it, in every language; a merge's goes on ", reversing changes made to ...".
_REVERTS = re.compile(rf"^This reverts commit ({AN_ID.pattern})[.,]", re.MULTILINE)


def reverted(project: Path, since: str | None) -> set[str]:
    """The commits (full ids) taken out by a revert that HEAD holds and `since` does not, by git's
    own sentence in its message - none for a revert that was itself reverted since. A look as
    `where` takes one; Refused where the project shows no git.
    shortcut: a commit cut off (`git reset`), or reverted under other words (a message of one's
    own, `revert.reference`), is not seen; look at what HEAD holds if users are misled by it."""
    git, until = core._looking(project)
    span = f"{since}..HEAD" if since else "HEAD"
    only = "--grep=This reverts commit "
    said = core._said(
        project, git, until, "log", *core.READ_PLAIN, only, "-z", "--format=%H%n%B", span, "--"
    )
    gone: set[str] = set()
    for one in (said or "").split("\0"):  # (newest first: the last word on a commit wins)
        sha, _, message = one.partition("\n")
        if sha not in gone:
            gone.update(core._REVERTS.findall(message))
    return gone
