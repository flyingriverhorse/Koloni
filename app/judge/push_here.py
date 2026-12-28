"""What a push sends and drops, read off this repository's own refs of the remote with nothing
reaching it - the push question's facts (`JudgeMixin._push_described`, `push_judge.refused`); split
from `push_judge` (k-push-3) - and what the branch pushed holds of where the answer began
(`descends`, `made_from`, `rewritten`: k-push-4, read by `push_judge.` too)."""

import re
from pathlib import Path

from app import git
from app.judge.push_ask import MOST_FILES, SUBJECT_CHARS
from app.llm import raw
from app.workspace import standing_names


def only_branch(root: Path, branch: str) -> bool:
    try:
        exe, _ = git.repository(root)
        code, out, warning = git._in(
            root,
            exe,
            *git.UNASKED,
            "for-each-ref",
            "--format=%(refname)",
            "refs/heads/",
            "refs/remotes/origin/",
            seconds=git.SHORT_SECONDS,
            **git.UNASKED_ENV,
        )
    except (git.Refused, OSError):
        return False
    if code or warning:
        return False
    local, origin = "refs/heads/", "refs/remotes/origin/"
    refs = set(out.decode("utf-8", "replace").rstrip("\n").split("\n"))
    others = refs - {local + branch, origin + branch, origin + "HEAD"}
    return local + branch in refs and all(
        ref.startswith((local + git.BRANCH_PREFIX, origin + git.BRANCH_PREFIX)) for ref in others
    )


def _not_on(remote: str | None) -> tuple[str, ...]:
    """What leaves the commits `remote` holds, by this repository's refs of it, out of a listing;
    None: a remote that said itself it holds no branch - nothing is left out, whatever refs of an
    older address of it are still here."""
    return ("--not", f"--remotes={remote}") if remote else ()


def count_here(root: Path, tip: str, remote: str | None = "origin") -> int | None:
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
        *_not_on(remote),
        seconds=git.SHORT_SECONDS,
        **git.UNASKED_ENV,
    )
    return int(out) if code == 0 and out.strip().isdigit() else None


def subjects_here(root: Path, tip: str, remote: str | None = "origin") -> list[str]:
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
        *_not_on(remote),
        "--",
        seconds=git.SHORT_SECONDS,
        **git.UNASKED_ENV,
    )
    return out.decode("utf-8", "replace").split("\n")[:-1] if code == 0 else []  # (LF alone)


# The most files under .github a push's question names (`sent_github`).
MOST_GITHUB = 50


def sent_github(root: Path, tip: str, remote: str | None = "origin") -> list[str]:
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
        "-c",
        "log.showRoot=true",  # (a first commit's files too, whatever the user's config says)
        "log",
        *git.READ_PLAIN,
        "-z",
        "--diff-filter=d",
        "--name-only",
        "--format=",
        tip,
        *_not_on(remote),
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
    held = held_at(root, tip, *github)
    return [one for one in github if one in held][:MOST_GITHUB]


def held_at(root: Path, tip: str, *names: str) -> set[str]:
    """Of `names` (none given: of all its files), those the commit `tip` holds. git.Refused where
    git does not say. Blocking."""
    exe, _folder = git.repository(root)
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
        *names,
        seconds=git.SHORT_SECONDS,
        **git.UNASKED_ENV,
    )
    if code != 0:
        raise git.Refused("git did not say which files the push sends")
    return set(out.decode("utf-8", "replace").split("\0"))


def drops_here(
    root: Path, tip: str, branch: str, remote: str = "origin", began: str | None = None
) -> dict:
    """What a force push of `branch` at `tip` drops, as this repository last fetched `remote`'s
    branch (`refs/remotes/<remote>/<branch>`): that ref's commit (`at`, "" where there is none -
    then nothing more is known here), how many commits it holds that `tip` does not (`count`), and
    the newest 10 of their subjects (`commits`, an agent's words: masked, cut at `SUBJECT_CHARS`)
    - the push question's fact (k-push-3: a force push's lease guards what origin holds now, not
    what nobody read) -, whether that count stops at a shallow clone's edge (`shallow`), and how
    many of them the branch never held here as the answer began (`never`, where `began` - its
    commit then, "" for a branch there was none of - is given and some were). git.Refused where
    git does not answer."""
    exe, _folder = git.repository(root)
    code, out, _said = git._in(
        root,
        exe,
        *git.UNASKED,
        *git.NO_GRAPH,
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
        *git.NO_GRAPH,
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
        *git.NO_GRAPH,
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
    drops = {"at": at, "count": int(out), "commits": commits}
    # (k-push-4 review M1: past a shallow clone's edge git counts nothing - a teammate's 4 commits
    # fetched with --depth=1 read as 1: the count is the least it may be, said so)
    if drops["count"] and _shallow(root, exe):
        drops["shallow"] = True
    # (k-push-4 review S3: after "fetch first" the agent fetches and pushes again in the same
    # answer - which of what it drops was this branch's here, and which came with the fetch; the
    # re-check's F1: by its own reflog too - the user's commit amended before the answer began was
    # this branch's - and by HEAD's: a branch deleted and made again lost its own. The branch's
    # reflog not kept: no such fact, never a false one)
    held = (
        _reflog(root, exe, f"refs/heads/{branch}") if drops["count"] and began is not None else None
    )
    if held is not None:
        held |= _reflog(root, exe, "HEAD") or set()
        fed = "".join(f"^{sha}\n" for sha in sorted({*held, *([began] if began else [])}))
        here = ("rev-list", "--count", "--ignore-missing", at, f"^{tip}", "--stdin")
        never = git._said_or_refused(root, exe, fed.encode(), *here).strip()
        if not never.isdigit():
            raise git.Refused("git did not say what the force push drops")
        drops |= {"never": int(never)} if int(never) else {}
    return drops


def _reflog(root: Path, exe: str, ref: str) -> set[str] | None:
    """The commits the reflog of `ref` names (`drops_here`'s `never`); None where it keeps none (a
    fresh clone's branch, `core.logAllRefUpdates` off) or git does not say."""
    code, out, _said = git._in(
        root,
        exe,
        *git.UNASKED,
        *git.NO_GRAPH,
        "reflog",
        "show",
        "--format=%H",
        ref,
        "--",
        seconds=git.SHORT_SECONDS,
        **git.UNASKED_ENV,
    )
    held = {one for one in out.decode("ascii", "replace").split() if _a_sha(one)}
    return held if code == 0 and held else None


def _shallow(root: Path, exe: str) -> bool:
    """Whether the repository is a shallow clone (`drops_here`): git.Refused where git does not
    say."""
    said = git._said_or_refused(root, exe, None, "rev-parse", "--is-shallow-repository").strip()
    if said not in (b"true", b"false"):
        raise git.Refused("git did not say whether this repository is a shallow clone")
    return said == b"true"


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
        *git.NO_GRAPH,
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


def still_holds(root: Path, sha: str, tip: str) -> bool:
    """Whether commit `sha`, an earlier push's, is in `tip`'s history (`judge_mixin._secrets_of`);
    False where git does not say (rewritten and gone). Blocking."""
    try:
        return _ancestor(root, git.repository(root)[0], sha, tip)
    except git.Refused:
        return False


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
            *git.NO_GRAPH,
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


def rewritten(root: Path, head: str, tip: str) -> dict | None:
    """How the branch the answer began on (at `head` then) was rewritten in it, where its tip `tip`
    no longer holds `head` - an amend, a rebase, a reset, a re-point (`git branch -f`, `git
    checkout -B`): how many commits it held then are not on it now (`dropped`) - the push
    question's fact (`JudgeMixin._push_described`, k-push-4 G117: by its name it is the work in
    hand; whose work it holds now is `from_others`'). None where `tip` holds `head`. git.Refused
    where git does not say. Blocking."""
    exe, _folder = git.repository(root)
    if _ancestor(root, exe, head, tip):
        return None
    out = git._said_or_refused(root, exe, None, "rev-list", "--count", head, f"^{tip}")
    if not out.strip().isdigit():
        raise git.Refused("git did not say what the branch held as the answer began")
    return {"dropped": int(out)}


def from_others(
    root: Path,
    branch: str,
    head: str,
    tip: str,
    tips: dict[str, str],
    remote: str | None = "origin",
) -> dict | None:
    """Of the commits a push of `branch` at `tip` sends that the work of the answer did not begin
    on (after `head`, the commit it began on; none any ref of `remote` here holds), how many the
    OTHER branches held as the answer began (`count`) - by their commit ids then (`tips`,
    `at_start`'s), whatever they are named or at now: a re-point, a merge, a fast-forward of
    another branch's work, that branch deleted or moved since -, and the names of those whose
    commit then is one it sends (`names`). The push question's fact (k-push-4 review S2: under the
    branch's own name another branch's unpublished work goes): an amend, a squash, a rebase onto
    work the remote holds bring none. None where none. git.Refused where git does not say.
    Blocking."""
    others = {name: sha for name, sha in tips.items() if name != branch and _a_sha(sha)}
    if not others:
        return None
    exe, _folder = git.repository(root)
    # (`--stdin` before `--not`: git reads what it is fed where it stands, each `^sha` as written)
    sends = ("rev-list", tip, f"^{head}", "--stdin", *_not_on(remote))
    sent = set(git._said_or_refused(root, exe, b"", *sends).decode("ascii", "replace").split())
    if not sent:
        return None
    fed = "".join(f"^{sha}\n" for sha in sorted(set(others.values()))).encode()
    left = git._said_or_refused(root, exe, fed, "rev-list", "--count", *sends[1:])
    if not left.strip().isdigit():
        raise git.Refused("git did not say what the push sends of other branches")
    count = len(sent) - int(left)
    names = sorted(name for name, sha in others.items() if sha in sent)
    if count <= 0:
        return None
    # (kept as the question shows them: the first `MOST_FILES`, and how many in all past those)
    more = {"named": len(names)} if len(names) > MOST_FILES else {}
    return {"count": count, "names": names[:MOST_FILES], **more}
