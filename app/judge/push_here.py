"""What a push sends and drops, read off this repository's own refs of the remote with nothing
reaching it - the push question's facts (`JudgeMixin._push_described`, `push_judge.refused`); split
from `push_judge` (k-push-3)."""

import re
from pathlib import Path

from app import git
from app.judge.push_ask import SUBJECT_CHARS
from app.llm import raw
from app.workspace import standing_names


def count_here(root: Path, tip: str, remote: str = "origin") -> int | None:
    """How many commits to `tip` no ref of `remote` this repository keeps holds - the push
    question's fact of how many it sends, beside the newest subjects (`subjects_here`); read with
    nothing reaching the remote. None where git does not answer."""
    try:
        exe, _folder = git.repository(root)
    except git.Refused:
        return None
    code, out, _said = git._in(
        root,
        exe,
        *git.UNASKED,
        "rev-list",
        "--count",
        tip,
        "--not",
        f"--remotes={remote}",
        seconds=git.SHORT_SECONDS,
        **git.UNASKED_ENV,
    )
    return int(out) if code == 0 and out.strip().isdigit() else None


def subjects_here(root: Path, tip: str, remote: str = "origin") -> list[str]:
    """The subjects of the commits to `tip` that no ref of `remote` this repository keeps holds,
    newest first, at most 10 - read with nothing reaching origin, for the push question alone
    (`JudgeMixin._push_leave`, once a model may be asked it); [] where git does not answer."""
    try:
        exe, _folder = git.repository(root)
    except git.Refused:
        return []
    code, out, _said = git._in(
        root,
        exe,
        *git.UNASKED,
        "log",
        *git.READ_PLAIN,  # (no signature checked: `log.showSignature` runs a verifier)
        "-n10",
        "--format=%s",
        tip,
        "--not",
        f"--remotes={remote}",
        "--",
        seconds=git.SHORT_SECONDS,
        **git.UNASKED_ENV,
    )
    return out.decode("utf-8", "replace").split("\n")[:-1] if code == 0 else []  # (LF alone)


# The most files under .github a push's question names (`sent_github`).
MOST_GITHUB = 50


def sent_github(root: Path, tip: str, remote: str = "origin") -> list[str]:
    """The files under .github (`workspace.standing_names`) that the commits to `tip` that no ref
    of `remote` holds add or change, and `tip` holds - the push question's fact of them (0.2.1,
    gate (d): GitHub may run them by itself as workflows), read off git with nothing reaching the
    remote; at most `MOST_GITHUB`. Not a repository: none. git.Refused where git does not answer:
    the push is refused, never read as sending none."""
    try:
        exe, _folder = git.repository(root)
    except git.Refused:
        return []
    code, out, _said = git._in(
        root,
        exe,
        *git.UNASKED,
        "log",
        *git.READ_PLAIN,
        "-z",
        "--diff-filter=d",
        "--name-only",
        "--format=",
        tip,
        "--not",
        f"--remotes={remote}",
        "--",
        seconds=git.SHORT_SECONDS,
        **git.UNASKED_ENV,
    )
    if code != 0:
        raise git.Refused("git did not say which files the push sends")
    names = dict.fromkeys(one.strip("\n") for one in out.decode("utf-8", "replace").split("\0"))
    github = [one for one in names if one and ".github" in standing_names(re.split(r"[\\/]", one))]
    if not github:
        return []
    github = github[: MOST_GITHUB * 4]  # (a command line's length: the first ones)
    # (one its commits added and a later one took away is not sent: what `tip` holds)
    code, out, _said = git._in(
        root,
        exe,
        *git.UNASKED,
        "ls-tree",
        "-r",
        "-z",
        "--name-only",
        tip,
        "--",
        *github,
        seconds=git.SHORT_SECONDS,
        **git.UNASKED_ENV,
    )
    if code != 0:
        raise git.Refused("git did not say which files the push sends")
    held = set(out.decode("utf-8", "replace").split("\0"))
    return [one for one in github if one in held][:MOST_GITHUB]


def drops_here(root: Path, tip: str, branch: str, remote: str = "origin") -> dict:
    """What a force push of `branch` at `tip` drops, as this repository last fetched `remote`'s
    branch (`refs/remotes/<remote>/<branch>`): that ref's commit (`at`, "" where there is none -
    then nothing more is known here), how many commits it holds that `tip` does not (`count`), and
    the newest 10 of their subjects (`commits`, an agent's words: masked, cut at `SUBJECT_CHARS`)
    - the push question's fact (k-push-3: a force push's lease guards what origin holds now, not
    what nobody read). git.Refused where git does not answer."""
    exe, _folder = git.repository(root)
    code, out, _said = git._in(
        root,
        exe,
        *git.UNASKED,
        "rev-parse",
        "-q",
        "--verify",
        f"refs/remotes/{remote}/{branch}^{{commit}}",
        seconds=git.SHORT_SECONDS,
        **git.UNASKED_ENV,
    )
    at = out.decode("ascii", "replace").strip() if code == 0 else ""
    if not at:
        return {"at": "", "count": 0, "commits": []}
    code, out, _said = git._in(
        root,
        exe,
        *git.UNASKED,
        "rev-list",
        "--count",
        at,
        f"^{tip}",
        seconds=git.SHORT_SECONDS,
        **git.UNASKED_ENV,
    )
    if code != 0 or not out.strip().isdigit():
        raise git.Refused("git did not say what the force push drops")
    code, said, _err = git._in(
        root,
        exe,
        *git.UNASKED,
        "log",
        *git.READ_PLAIN,
        "-n10",
        "--format=%s",
        at,
        f"^{tip}",
        "--",
        seconds=git.SHORT_SECONDS,
        **git.UNASKED_ENV,
    )
    if code != 0:
        raise git.Refused("git did not say what the force push drops")
    subjects = said.decode("utf-8", "replace").split("\n")[:-1]  # (LF alone)
    # (cut as the question cuts them, on the record too)
    commits = [raw.hidden(one)[:SUBJECT_CHARS] for one in subjects]
    return {"at": at, "count": int(out), "commits": commits}
