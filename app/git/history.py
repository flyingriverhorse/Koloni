"""Source Control (0.1.11): the branch's history - its last commits, read only. Part of `app.git`.

What a commit says of itself - its subject, its author's name - is the repository's words: shown
as text, cut, on one line; never read as anything else.
"""

from pathlib import Path

from app import git as core

LOG_MOST = 200
SUBJECT_MOST = 200
NAME_MOST = 80
_FIELD, _RECORD = "\x1f", "\x1e"


def log(project: Path, most: int = 50) -> list[dict] | None:
    """The last `most` commits (at most `LOG_MOST`) that HEAD holds, newest first: each its id
    (`sha`), its parents' ids, its subject and its author's name (one line each, cut), when it
    was committed (`at`, seconds) and the branches and tags that point at it (`refs`, by their
    short names; "HEAD" where HEAD is there). A look as `where` takes one: read only, in its
    time, no program of the repository's run. [] before the first commit; None where the
    project shows no git or git does not answer."""
    most = max(1, min(int(most), core.LOG_MOST))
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
            "--decorate=short",
            f"--format=%H{core._FIELD}%P{core._FIELD}%ct{core._FIELD}%an{core._FIELD}%D"
            f"{core._FIELD}%s{core._RECORD}",
            "HEAD",
            "--",
        )
    except core.Refused:
        return None
    if said is None:
        return None
    found = []
    for record in said.split(core._RECORD):
        fields = record.strip("\n").split(core._FIELD)
        if len(fields) < 6 or len(fields[0]) != 40:
            continue
        sha, parents, at, author, refs = fields[:5]
        subject = core._FIELD.join(fields[5:])  # (a subject may hold the separator itself)
        found.append(
            {
                "sha": sha,
                "parents": parents.split(),
                "at": int(at) if at.isdigit() else None,
                "author": " ".join(author.split())[: core.NAME_MOST],
                "refs": [
                    one.strip().removeprefix("HEAD -> ") for one in refs.split(",") if one.strip()
                ]
                + (["HEAD"] if "HEAD -> " in refs else []),
                "subject": " ".join(subject.split())[: core.SUBJECT_MOST],
            }
        )
    return found
