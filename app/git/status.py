"""What git says of the project and of the user's own branch: the map and the top bar, the Changes
list and its diffs, a branch read without checking it out, switching, the commit of what was taken
in, and what a turn did in git. Part of `app.git`: the package's `__init__` runs git, this module
asks it."""

import contextlib
import os
import re
import shutil
import tempfile
import time
from collections.abc import Iterable
from pathlib import Path, PureWindowsPath

from app import git as core
from app.workspace import in_scratch, is_secret, stray_in_koloni


def summary(project: Path, sha: str) -> str | None:
    """What `git show --stat` says of a commit: the files it changed and by how many lines.
    That is what the commit holds, not the working tree, where the user's own edits stay. None
    where git does not say, and of no commit (""). Refused where the project is no repository
    (`repository`)."""
    if not sha:
        return None
    git, _folder = core.repository(project)
    # (Taken by itself after a commit: it runs nothing of the repository's either - no
    # filter, no hook of an index it would write again, no fetch.)
    code, out, _said = core._in(
        project,
        git,
        *core.UNASKED,
        "-c",
        "log.showRoot=true",
        "-c",
        "core.quotePath=false",
        "show",
        "--format=",
        "--stat=100",
        "--no-color",
        "--no-show-signature",
        "--no-ext-diff",
        "--no-textconv",
        "--ignore-submodules=all",
        sha,
        "--",
        seconds=core.SHORT_SECONDS,
        **core.UNASKED_ENV,
        **core._no_filters(project, git, core.SHORT_SECONDS),
    )
    return core._text(out)[-core.TAIL :] or None if code == 0 else None


# What a commit card says of a file that did not go in as the agent's change alone (`commit`).
IGNORED = "git ignores it"
STAGED = (
    "you have changes staged in it that the file in the project does not hold: commit "
    "or unstage them first"
)
NOT_THERE = "the agent's change is no longer in it as the project has it"
# A commit's own index older than this is left over from one that never ended (`commit`).
STALE_SECONDS = 3600.0


def _to_commit_in(project: Path) -> tuple[str, Path]:
    """For `commit`: git and its folder. Refused where HEAD is on no branch, or a merge or the
    like is under way."""
    git, folder = core.repository(project)
    if core._in(project, git, "symbolic-ref", "-q", "HEAD")[0] != 0:
        raise core.Refused("HEAD is not on a branch")
    under_way = next(
        (what for name, what in core._UNDER_WAY.items() if (folder / name).exists()), None
    )
    if under_way:
        raise core.Refused(f"{under_way} is under way in the repository: finish or abort it first")
    return git, folder


def _drop_stale_indexes(folder: Path) -> None:
    """For `commit`: the indexes left over from commits that never ended (`STALE_SECONDS`)."""
    for stale in folder.glob("koloni-index-*"):
        with contextlib.suppress(OSError):
            if time.time() - stale.stat().st_mtime > core.STALE_SECONDS:
                stale.unlink()


def _into_index(fed, alone: dict[str, str], put: list, whole: list) -> None:
    """For `commit`: the agent's parts (`_agents_parts`) and the files that go in whole, put
    into the commit's own index."""
    # (Every list of paths on stdin: Windows' command line holds a few hundred at most.)
    gone = [path for path, _mode, blob in put if blob is None]
    if known := [(path, mode, blob) for path, mode, blob in put if blob]:
        fed(
            "update-index",
            b"".join(
                f"{mode} {blob}\t".encode("ascii") + core._nul([path]) for path, mode, blob in known
            ),
            "update-index",
            "--add",
            "-z",
            "--index-info",
            **alone,
        )
    if gone:
        fed(
            "update-index",
            core._nul(gone),
            "update-index",
            "--force-remove",
            "-z",
            "--stdin",
            **alone,
        )
    if whole:
        fed("add", core._nul(whole), "update-index", "--add", "--remove", "-z", "--stdin", **alone)


def _hook_changed(project: Path, git: str, tree: str, sha: str, notes: list[str]) -> list[str]:
    """For `commit`: the paths a commit hook changed, with a sentence of it added to `notes`."""
    # What a commit hook put in, or took out, besides.
    code, out, _said = core._in(
        project, git, "diff-tree", "-r", "-z", "--name-only", "--no-renames", tree, sha
    )
    changed = [one.decode("utf-8", "surrogateescape") for one in out.split(b"\0") if one]
    if code != 0 or changed:
        notes.append(
            f"a commit hook changed what went in: {', '.join(changed)}"
            if code == 0
            else "what a commit hook changed could not be read"
        )
    return changed


def commit(
    project: Path,
    paths: list[str],
    message: str,
    no_hooks: Path | None = None,
    sides: dict[str, tuple[Path | None, Path | None]] | None = None,
) -> tuple[str, list[str]]:
    """Commit the agent's part of these files of the project, and nothing else, as the
    user. The commit is made from an index of its own (HEAD, and each file as HEAD has it
    with the agent's change put in): what the user staged of other files stays staged and
    out of it, and their own edits in these files stay in the working tree, not committed.
    The agent's change: from what the file held just before it was taken to just after
    (`sides`: files of KOLONİ's that hold those bytes; None for a side without the file).

    Not as the agent's change alone - and said, in the sentences that come back with the
    commit's id, for its card: a file with no `sides`, or whose change does not go onto
    HEAD's file by itself (the user's own edits touch the same lines, or it is not text),
    goes in whole, as the working tree has it. Left out: a new file git ignores; one whose
    working-tree file no longer holds the agent's change (taken back, written over); one
    the user staged something in that the working tree does not hold - setting the index
    again would lose it. A commit hook that changed what went in is named. Afterwards the
    real index has the committed paths as the commit does (a staged edit of the user's in
    one of them is unstaged, in the working tree still); where git would not, that is said.

    The repository's own identity and its own hooks: it is the user's commit - but for
    `no_hooks`, the user's choice where an agent changed them: git's hooks folder is then
    an empty one, made in that folder of KOLONİ's for this commit alone (not in the temp
    folder, which a sandboxed CLI may write). Refused, with why, where it cannot be made;
    the files then stay as they are."""
    git, folder = core._to_commit_in(project)
    if no_hooks is not None:
        no_hooks.mkdir(parents=True, exist_ok=True)
    core._drop_stale_indexes(folder)
    # (In the git folder, which agents are kept from: not the temp folder.)
    index = folder / f"koloni-index-{os.urandom(8).hex()}"
    alone = {"GIT_INDEX_FILE": str(index)}
    try:
        with tempfile.TemporaryDirectory(prefix="no-hooks-", dir=no_hooks) as empty:
            # (Each index write too: a post-index-change hook runs there.)
            hooks = ("-c", f"core.hooksPath={empty}") if no_hooks is not None else ()

            def fed(what: str, stdin: bytes | None, /, *args: str, **more: str) -> bytes:
                code, out, said = core._fed(
                    project, git, stdin, *hooks, *args, seconds=core.COMMIT_SECONDS, **more
                )
                if code != 0:
                    raise core.Refused(f"git {what} failed: {core._text(out, said)[-core.TAIL :]}")
                return out

            def must(what: str, *args: str, **more: str) -> bytes:
                return fed(what, None, *args, **more)

            born = core._in(project, git, "rev-parse", "-q", "--verify", "HEAD")[0] == 0
            put, whole, left = core._agents_parts(project, git, paths, sides or {}, fed, born)
            notes = (
                [
                    f"{', '.join(whole)} went in whole, as the project has "
                    f"{'it' if len(whole) == 1 else 'them'}: any edits of your own there went "
                    "into this commit too"
                ]
                if whole
                else []
            )
            notes += [f"{path} was left out of the commit: {why}" for path, why in left.items()]
            if born and (folder / "index").exists():
                # The user's index for what it knows of each file (none is read again for
                # nothing), with HEAD's content alone in it. Its own time too: git reads a
                # file changed in the second the index was written again, not by its stat
                # alone (racy git); a copy timed later took a same-size rewrite as unchanged.
                shutil.copy2(folder / "index", index)
            must("read-tree", "read-tree", *(["--reset", "HEAD"] if born else ["--empty"]), **alone)
            core._into_index(fed, alone, put, whole)
            if (
                core._in(
                    project,
                    git,
                    "diff",
                    "--cached",
                    "--quiet",
                    "--no-ext-diff",
                    seconds=core.SHORT_SECONDS,
                    **alone,
                )[0]
                == 0
            ):
                raise core.Refused(
                    "; ".join(
                        [
                            "there is nothing to commit: these files are as the last commit "
                            "has them",
                            *notes,
                        ]
                    )
                )
            tree = must("write-tree", "write-tree", **alone).decode("ascii").strip()
            must("commit", "commit", "-m", message, **alone)
            code, out, _said = core._in(project, git, "rev-parse", "HEAD")
            if code != 0 or not out.strip():
                raise core.Refused("the commit was made, but its id could not be read")
            sha = out.decode("ascii", "replace").strip()
            changed = core._hook_changed(project, git, tree, sha, notes)
            back = [path for path in paths if path not in left]
            back += [path for path in changed if path not in back]
            # The real index has these paths as the commit does; the commit stands whatever
            # this says (the user's own git may hold the index right now).
            if (
                core._fed(
                    project,
                    git,
                    core._nul(back),
                    *hooks,
                    "reset",
                    "-q",
                    "--pathspec-from-file=-",
                    "--pathspec-file-nul",
                    seconds=core.COMMIT_SECONDS,
                )[0]
                != 0
            ):
                named = " ".join(f'"{path}"' if " " in path else path for path in back)
                notes.append(f"KOLONİ couldn't update git's index: run `git reset -- {named}`")
    finally:
        for stale in (index, index.with_name(index.name + ".lock")):
            with contextlib.suppress(OSError):
                stale.unlink()
    return sha, notes


def _entries(out: bytes) -> dict[str, list[str]]:
    """For `_agents_parts`: what `ls-tree -z` or `ls-files -s -z` lists, by path: its fields."""
    found = {}
    for entry in out.split(b"\0"):
        if entry:
            fields, _tab, name = entry.partition(b"\t")
            found[name.decode("utf-8", "surrogateescape")] = fields.decode("ascii").split()
    return found


def _ignored_new(project: Path, git: str, paths: list[str], heads: dict) -> dict:
    """For `_agents_parts`: the paths HEAD does not have that git ignores, each with `IGNORED`."""
    left = {}
    for path in paths:
        if path in heads:
            continue
        # As `git add` has it: a file the index does not track that .gitignore leaves out is
        # not added. (One at a time: the answer is the exit code. Not `_in`: check-ignore
        # refuses --literal-pathspecs; "./" keeps a leading ":" from being pathspec magic.)
        code, out, said = core.run(
            [
                git,
                "-c",
                "core.fsmonitor=false",
                "-c",
                "safe.bareRepository=explicit",
                "check-ignore",
                "-q",
                "--",
                f"./{path}",
            ],
            project,
            core.COMMIT_SECONDS,
        )
        if code not in (0, 1):
            raise core.Refused(f"git check-ignore failed: {core._text(out, said)[-core.TAIL :]}")
        if code == 0:
            left[path] = core.IGNORED
    return left


def _agents_parts(
    project: Path, git: str, paths: list[str], sides: dict, fed, born: bool
) -> tuple[list, list, dict]:
    """For `commit`: each file as HEAD has it with the agent's change put in, as (path,
    mode, blob id; None: no file); the paths that go in whole instead; and those left out,
    with why. Each file is written into git's objects as `git add` would (the repository's
    filters and line ends, by path), and the agent's change put onto another with `git
    merge-file` (git 2.43 or later)."""

    def merged(ours: str | None, base: str | None, theirs: str | None) -> str | None:
        if ours is None or base is None or theirs is None:
            return None
        code, out, _said = core._in(
            project,
            git,
            "merge-file",
            "--object-id",
            ours,
            base,
            theirs,
            seconds=core.COMMIT_SECONDS,
        )
        # (Lines both changed, not text, or a git before 2.43: None.)
        return out.decode("ascii", "replace").strip() if code == 0 else None

    # (All of them, and these paths picked out: no command line on Windows holds a few hundred.
    # `-t`: a folder of that name too, as `ls-tree HEAD -- folder` has it.)
    tree = core._entries(fed("ls-tree", None, "ls-tree", "-r", "-t", "-z", "HEAD")) if born else {}
    heads = {path: (tree[path][0], tree[path][2]) for path in paths if path in tree}
    # (The user's own index: what they staged.)
    index = core._entries(fed("ls-files", None, "ls-files", "-s", "-z"))
    staged = {path: index[path][1] for path in paths if path in index}
    left = core._ignored_new(project, git, paths, heads)
    there = [path for path in paths if path not in left and (project / path).is_file()]
    # (A line each, quoted as C has it: a newline in a name, or a quote first, is the name's.)
    quoted = "".join(
        '"{}"\n'.format(
            path.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "\\r")
        )
        for path in there
    )
    found = iter(
        fed(
            "hash-object",
            quoted.encode("utf-8", "surrogateescape"),
            "hash-object",
            "-w",
            "--stdin-paths",
        )
        .decode("ascii")
        .split()
        if there
        else []
    )
    now = {path: next(found, None) for path in there}
    put, whole = [], []
    for path in paths:
        if path in left:
            continue
        mode, head = heads.get(path, (None, None))
        here = now.get(path)
        if path in staged and staged[path] not in (head, here):
            left[path] = core.STAGED
            continue
        files = [str(side) for side in sides.get(path, ()) if side is not None]
        code, out, _said = (
            core._in(
                project,
                git,
                "hash-object",
                "-w",
                f"--path={path}",
                "--",
                *files,
                seconds=core.COMMIT_SECONDS,
            )
            if files
            else (0, b"", b"")
        )
        ids = iter(out.decode("ascii", "replace").split())
        if path not in sides or code != 0:
            whole.append(path)
            continue
        before, after = (next(ids, None) if side is not None else None for side in sides[path])
        # The agent's change is in the file as the project has it now, or nothing is committed.
        # (A file it made, written to since: whether it still is cannot be told - whole.)
        if here != after and before is None and None not in (here, after):
            whole.append(path)
            continue
        if here != after and (None in (here, before, after) or merged(here, before, after) != here):
            left[path] = core.NOT_THERE
            continue
        if mode is None:  # a new file: as the working tree has it (no such bit on Windows)
            mode = (
                "100755"
                if here and os.name != "nt" and os.stat(project / path).st_mode & 0o100
                else "100644"
            )
        if before == head:  # nothing of the user's in it: the agent's file is the commit's
            put.append((path, mode, after))
        elif (
            None in (before, after, head)
            or mode not in ("100644", "100755")
            or not (together := merged(head, before, after))
        ):
            whole.append(path)
        else:
            put.append((path, mode, together))
    return put, whole, left


# shortcut: only the branches committed to last are compared with the project's (one
# rev-list each); page through the rest if a repository with more is asked about.
MOST_BRANCHES = 10
# shortcut: the map lists this many branches, local and remote-tracking, the latest first; add
# a "more" row if a repository with more is met.
MOST_LISTED = 50
# Each branch, local and remote-tracking (as last fetched - KOLONİ fetches nothing),
# the latest commit first: its full name, whether it only points at another (origin/HEAD), its
# last commit's short id and time, and its subject - last, so a tab in it stays in it.
REFS = (
    "for-each-ref",
    "--sort=-committerdate",
    "--format=%(refname)%09%(symref)%09%(objectname:short)%09%(committerdate:iso-strict)"
    "%09%(contents:subject)",
    "refs/heads/",
    "refs/remotes/",
)


def _worktrees(listed: str) -> list[dict]:
    """`worktree list --porcelain` as {path, branch, locked}: branch None where its HEAD is on
    none; locked whoever locked it (KOLONİ's: `LOCK_REASON`)."""
    found: list[dict] = []
    for block in listed.replace("\r\n", "\n").split("\n\n"):
        lines = {key: value for key, _, value in (one.partition(" ") for one in block.splitlines())}
        if "worktree" in lines and "bare" not in lines:
            branch = lines.get("branch", "")
            found.append(
                {
                    "path": lines["worktree"],
                    "branch": branch.removeprefix("refs/heads/") or None,
                    "locked": "locked" in lines,
                }
            )
    return found


# The project's branches, the latest commit first: a name and its last commit's time.
BRANCHES = (
    "for-each-ref",
    "--sort=-committerdate",
    "--format=%(refname:lstrip=2)%09%(committerdate:iso-strict)",
    "refs/heads/",
)


def _where(project: Path, git: str, until: float) -> dict | None:
    """The project's branch, HEAD, worktrees and branch names for `where`; None if git is silent."""
    branch = core._said(project, git, until, "branch", "--show-current")
    listed = core._said(project, git, until, "worktree", "list", "--porcelain")
    rows = core._said(project, git, until, *core.BRANCHES)
    if branch is None or listed is None or rows is None:
        return None
    # (Nothing of the commit is read: a signature on it is never checked here.)
    head = core._said(project, git, until, "rev-parse", "--verify", "-q", "HEAD")  # None: no commit
    dates = {key: value for key, _, value in (row.partition("\t") for row in rows.splitlines())}
    return {
        "branch": branch.strip(),
        "head": (head or "").strip() or None,
        "worktrees": core._worktrees(listed),
        "names": list(dates),
        "dates": dates,
    }


def where(project: Path) -> dict | None:
    """Where the project stands in git, as a turn's start and end are compared: its branch
    ("" where HEAD is on none), its last commit, its worktrees and its branches' names.
    None where it shows no git: not a repository's top folder (`repository`), no git, or
    one that does not answer in time. Only reads, and runs no program the repository names.
    shortcut: a project in a subfolder of a repository shows no git, as it is offered no
    commit (`repository`); read the repository above it if users of monorepos miss it."""
    try:
        return core._where(project, *core._looking(project))
    except core.Refused:
        return None


RECENT = 5  # commits a new conversation's Orchestrator is told of


def recent(project: Path) -> list[tuple[str, str, str]] | None:
    """The project's last RECENT commits, newest first, each (short id, when, subject) as
    git's log says them - the subject is the repository's words. A look as `where` takes
    one: read only, in its time. None where it shows no git, or has no commit yet."""
    try:
        git, until = core._looking(project)
        said = core._said(
            project,
            git,
            until,
            "log",
            f"-{core.RECENT}",
            "--date=format:%d %b %H:%M",
            "--format=%h%x09%cd%x09%s",
        )
    except core.Refused:
        return None
    return [
        (sha, when, subject)
        for sha, when, subject in (
            line.split("\t", 2) for line in (said or "").splitlines() if line.count("\t") >= 2
        )
    ] or None


def look(project: Path) -> dict | None:
    """The project's git for the top bar and the map, read only: `where`, how many files
    are changed and not committed, its branch's last commit (`current`), and each other
    branch, local or remote-tracking (the latest `MOST_LISTED`), with its last commit - the
    latest `MOST_BRANCHES` also against the project's: ahead, behind -, whether it is joined
    (merged into it) and its worktree's folder. None as for `where`.

    A branch's name is the repository's, which an agent may have written: it is never
    given to git as it is - `refs/heads/<name>` cannot be taken for an option."""
    try:
        git, until = core._looking(project)
        seen = core._where(project, git, until)
        if seen is None:
            return None
        off = core._no_filters(project, git, core._left(until))
        status = core._said(
            project, git, until, "status", "--porcelain", "--ignore-submodules=all", **off
        )
        rows = core._said(project, git, until, *core.REFS)
        if status is None or rows is None:
            return None
        joined = (
            set(
                (
                    core._said(
                        project,
                        git,
                        until,
                        "for-each-ref",
                        "--merged=HEAD",
                        "--format=%(refname)",
                        "refs/heads/",
                        "refs/remotes/",
                    )
                    or ""
                ).split()
            )
            if seen["head"]
            else set()
        )
        folders = {one["branch"]: one["path"] for one in seen["worktrees"] if one["branch"]}
        branches, current = [], None
        for row in rows.splitlines():
            ref, symref, sha, at, subject = (row.split("\t", 4) + [""] * 5)[:5]
            if symref or not ref.startswith(("refs/heads/", "refs/remotes/")):
                continue
            remote = ref.startswith("refs/remotes/")
            name = ref.removeprefix("refs/remotes/" if remote else "refs/heads/")
            one = {
                "name": name,
                "ref": ref,
                "remote": remote,
                "sha": sha or None,
                "subject": subject.strip() or None,
                "last_at": at or None,
                "joined": ref in joined,
                "worktree": None if remote else folders.get(name),
            }
            if not remote and name == seen["branch"]:
                current = {**one, "ahead": 0, "behind": 0}
                continue
            if len(branches) == core.MOST_LISTED:
                break
            counts = (
                core._said(
                    project, git, until, "rev-list", "--left-right", "--count", f"HEAD...{ref}"
                )
                if seen["head"] and len(branches) < core.MOST_BRANCHES
                else None
            )
            # (left: the project's commits the branch lacks; right: the branch's own)
            behind, ahead = (int(n) for n in counts.split()) if counts else (None, None)
            branches.append({**one, "ahead": ahead, "behind": behind})
    except core.Refused:
        return None
    here = core.folder_key(str(project), project)
    return {
        **seen,
        "changed": len(status.splitlines()),
        "branches": branches,
        "current": current,
        "worktrees": [
            {**one, "here": core.folder_key(one["path"], project) == here}
            for one in seen["worktrees"]
        ],
    }


def _letter(xy: str) -> str:
    """One letter for a `status --porcelain` entry's two columns, as the Workspace marks a
    change: D over the rest, R by its new path, A (a copy too), ? untracked, else M."""
    if xy == "??":
        return "?"
    if "D" in xy:
        return "D"
    if xy[0] == "R":
        return "R"
    return "A" if "A" in xy or xy[0] == "C" else "M"


def changes(project: Path) -> list[dict] | None:
    """The files changed in the working tree and not committed, for the Workspace's Changes tab.
    Each is given by its path from the project (git's own slashes) and one letter (`_letter`),
    sorted by path; untracked files one by one, ignored ones not at all, nor a secret by its name
    (`is_secret`: the tree hides it too). A look as `look` takes one: read only, no program of the
    repository's runs. None where the project shows no git (`where`), or git does not answer in
    time.
    shortcut: one look's time (LOOK_SECONDS) for the status of a big repository too - past
    it the tab falls back to KOLONİ's record; give the tab its own, longer time if that is seen.
    shortcut: every row is sent (100k untracked files: one list, one render); cap it as
    `project_files.MOST_LISTED` caps a folder if that is seen."""
    try:
        git, until = core._looking(project)
        off = core._no_filters(project, git, core._left(until))
        listed = core._said(
            project,
            git,
            until,
            "status",
            "--porcelain=v1",
            "-z",
            "--untracked-files=all",
            "--ignore-submodules=all",
            **off,
        )
    except core.Refused:
        return None
    if listed is None:
        return None
    found: list[dict] = []
    entries = iter(listed.split("\0"))
    for entry in entries:
        if len(entry) < 4:
            continue
        if (
            not is_secret(entry[3:])
            and not in_scratch(entry[3:])
            and not stray_in_koloni(entry[3:])
        ):
            found.append({"path": entry[3:], "status": core._letter(entry[:2])})
        if entry[0] in "RC":
            next(entries, None)  # (the path it was renamed or copied from)
    return sorted(found, key=lambda one: one["path"])


def uncommitted(project: Path) -> bool | None:
    """Whether anything in the working tree is not in HEAD's commit, as git's own status says it:
    a tracked change, staged or not, an untracked file (an ignored one is not) and a submodule
    changed or at another commit - a secret-named file too, unlike `changes`: only whether the
    answer is empty leaves here, no name. KOLONİ's own scratch and strays in `.koloni/` are no
    change, as `changes` has it. None where git does not answer in time (`changes`' look)."""
    try:
        git, until = core._looking(project)
        off = core._no_filters(project, git, core._left(until))
        listed = core._said(
            project,
            git,
            until,
            "status",
            "--porcelain=v1",
            "-z",
            "--untracked-files=all",
            "--ignore-submodules=none",
            **off,
        )
    except core.Refused:
        return None
    if listed is None:
        return None
    paths = [one[3:] for one in listed.split("\0") if len(one) >= 4]
    return any(not in_scratch(one) and not stray_in_koloni(one) for one in paths)


# What one file's diff compares (`diff`'s `side`): the folder against HEAD, what is staged against
# HEAD (what the next commit would change in it), or the folder against what is staged.
SIDES = {"head": ["HEAD"], "staged": ["--cached"], "worktree": []}


def diff(project: Path, rel: str, side: str = "head") -> str | None:
    """One file's unified diff against HEAD (or another of `SIDES`, for Source Control's two
    lists), whole (every unchanged line in it, as a
    file change's diff is read whole) - read only, as `changes`. None where HEAD has nothing
    to compare it with: untracked, or no commit yet - the whole file is the change then.
    Refused where the project shows no git, or git does not answer in time.
    shortcut: a file renamed and changed shows as all added (its diff is against its new
    name only); ask `status` for the old name and diff against `HEAD:<old>` if that misleads.
    shortcut: `ls-files` matches the name as given - on Windows a hand-typed `HELLO.PY` for a
    tracked `hello.py` shows as all added (the tab itself sends git's own spelling).
    shortcut: git writes the whole `--unified` diff before its size is checked (`diff_of`) -
    a huge file shrunk or deleted is piped into memory till then, bounded by the look's time;
    ask `cat-file -s HEAD:<rel>` first if that is seen."""
    git, until = core._looking(project)
    off = core._no_filters(project, git, core._left(until))
    # (HEAD's files too: a deletion staged with `git rm` is in neither index nor tree.)
    # (Before the first commit there is no HEAD to list with; what is staged is all added then.)
    born = side == "head" or (
        core._said(project, git, until, "rev-parse", "-q", "--verify", "HEAD") is not None
    )
    # (Not for the folder's side, which compares with the index alone: a file taken out of it
    # with `git rm --cached` and still on disk is new there - all added -, not HEAD's.)
    tree = ["--with-tree=HEAD"] if born and side != "worktree" else []
    named = core._said(project, git, until, "ls-files", "-z", *tree, "--", rel)
    if not named:
        return None
    # (A pathspec: a folder - gone from disk too - would bring every file in it, a secret too.)
    if set(named.split("\0")) - {""} != {rel}:
        raise core.Refused("not one file of the project")
    return core._said(
        project,
        git,
        until,
        "diff",
        *core.SIDES[side],
        "--no-color",
        "--no-ext-diff",
        "--no-textconv",
        "--ignore-submodules=all",
        "--unified=1000000",
        "--",
        rel,
        **off,
    )


# --- a branch, read without switching to it ---------------------------------------------------
# Looks as `look` takes them: read only, in one look's time, no program of the repository's run
# (no filter, textconv or external diff, no fetch). Nothing is checked out, nothing written.


def _branch(project: Path, ref: str) -> tuple[str, float]:
    """git and the look's time for one of the project's branches by its full name (`look`'s
    `ref`). Refused for any other name: what is handed to git is a name it listed, and one
    that starts with "refs/" is never taken for an option."""
    git, until = core._looking(project)
    listed = core._said(
        project, git, until, "for-each-ref", "--format=%(refname)", "refs/heads/", "refs/remotes/"
    )
    if listed is None or ref not in listed.splitlines():
        raise core.Refused("no such branch")
    return git, until


def _tree(said: str) -> list[tuple[str, str, str, str, str]]:
    """`ls-tree -z --long` as (mode, type, object id, size, name)."""
    found = []
    for entry in said.split("\0"):
        fields, tab, name = entry.partition("\t")
        if tab and len(parts := fields.split()) == 4:
            mode, kind, blob, size = parts
            found.append((mode, kind, blob, size, name))
    return found


def folder_at(project: Path, ref: str, rel: str) -> list[dict] | None:
    """One folder of a branch ("" its top), as the Files window lists one: each entry's name,
    kind ("dir", "file") and size - a link or a submodule left out, as a link is in the
    project. None where the branch has no such folder. Refused as `_branch`."""
    git, until = core._branch(project, ref)
    said = core._said(project, git, until, "ls-tree", "-z", "--long", f"{ref}:{rel}")
    if said is None:
        return None
    return [
        {
            "name": name,
            "kind": "dir" if kind == "tree" else "file",
            "size": None if kind == "tree" else int(size),
        }
        for mode, kind, _id, size, name in core._tree(said)
        if kind in ("tree", "blob") and mode != "120000"
    ]


def file_at(project: Path, ref: str, rel: str, most: int) -> bytes | int | None:
    """A file of a branch: its bytes - or only its size, where that is over `most` (nothing
    is read then). None where the branch has no such file: a folder, a link or a submodule is
    none. Refused as `_branch`."""
    git, until = core._branch(project, ref)
    said = core._said(project, git, until, "ls-tree", "-z", "--long", ref, "--", rel)
    found = [entry for entry in core._tree(said or "") if entry[4] == rel]
    if not found or found[0][1] != "blob" or found[0][0] == "120000":
        return None
    _mode, _kind, blob, size, _name = found[0]
    if int(size) > most:
        return int(size)
    code, out, _err = core._in(
        project,
        git,
        *core.UNASKED,
        "cat-file",
        "blob",
        blob,
        seconds=core._left(until),
        **core.UNASKED_ENV,
    )
    return out if code == 0 else None


def changes_at(project: Path, ref: str) -> list[dict] | None:
    """What a branch changed since it left the project's (`git diff HEAD...<ref>`), for the
    Changes tab as `changes` lists the working tree's - no secret by its name, no link or
    submodule on either side. None with no commit of the project's to compare from. Refused
    as `_branch`."""
    git, until = core._branch(project, ref)
    said = core._said(
        project,
        git,
        until,
        "diff",
        "--raw",
        "-z",
        "--no-renames",
        "--no-ext-diff",
        "--no-textconv",
        "--ignore-submodules=all",
        f"HEAD...{ref}",
    )
    if said is None:
        return None
    parts = said.split("\0")
    found = []
    # (each ":<old mode> <new mode> <old id> <new id> <letter>", then its path)
    for fields, path in zip(parts[::2], parts[1::2], strict=False):
        words = fields.lstrip(":").split()
        if (
            len(words) == 5
            and path
            and not is_secret(path)
            and not {"120000", "160000"} & set(words[:2])
        ):
            found.append({"path": path, "status": words[4] if words[4] in "AD" else "M"})
    return sorted(found, key=lambda one: one["path"])


def diff_at(project: Path, ref: str, rel: str) -> str | None:
    """One file's diff from the project's branch to `ref` since they parted (`HEAD...<ref>`),
    whole, as `diff` reads one. None with no commit to compare from. Refused as `_branch`.
    Refused for a path that is not one file it lists (`changes_at`): git takes it for a
    pathspec, and a folder would bring every file in it, a secret too.
    shortcut: as `diff`, the whole diff is piped before its size is checked."""
    listed = core.changes_at(project, ref)
    if listed is None:
        return None
    if rel not in {one["path"] for one in listed}:
        raise core.Refused("not a file this branch changed")
    git, until = core._branch(project, ref)
    return core._said(
        project,
        git,
        until,
        "diff",
        "--no-color",
        "--no-ext-diff",
        "--no-textconv",
        "--ignore-submodules=all",
        "--unified=1000000",
        f"HEAD...{ref}",
        "--",
        rel,
    )


@core._chained
def unsaved(project: Path) -> str | None:
    """Why git keeps the project's branch where it is, in words, for the git map's Switch.
    The reasons: a merge or the like under way, or files changed and not committed - untracked
    ones one by one, a secret too, none in the agents' scratch -, or git that did not say. None
    for none of these. A look as `look` takes one."""
    # (Not taken for clean: `git switch` carries uncommitted edits onto the other branch.)
    silent = "git did not say in time whether files are changed — try again"
    if core._project_of(project) is not None:  # (a branch's worktree: only as KOLONİ made it)
        try:
            core._own_tree(project)
        except core.Refused as exc:
            return str(exc)
    try:
        git, folder = core.repository(project, core.LOOK_SECONDS)
        until = time.monotonic() + core.LOOK_SECONDS
        off = core._no_filters(project, git, core._left(until))
        listed = core._said(
            project,
            git,
            until,
            "status",
            "--porcelain=v1",
            "-z",
            "--untracked-files=all",
            "--ignore-submodules=dirty",
            **off,
        )
    except core.Refused:
        return silent
    if listed is None:
        return silent
    under_way = next(
        (what for name, what in core._UNDER_WAY.items() if (folder / name).exists()), None
    )
    if under_way:
        return f"{under_way} is under way in the repository — finish or abort it first"
    entries, changed = iter(listed.split("\0")), 0
    for entry in entries:
        changed += len(entry) > 3 and not in_scratch(entry[3:])
        if entry[:1] in ("R", "C"):
            next(entries, None)  # (the path it was renamed or copied from)
    if not changed:
        return None
    return (
        f"{changed} {'file' if changed == 1 else 'files'} changed, not saved in git — commit "
        "or set aside first"
    )


def switch(project: Path, name: str, new: bool, no_hooks: Path) -> None:
    """Switch the project to its branch `name` - or to a new one of that name, made where it
    stands (`new`) -, the user's own click in the git map. No hook of the repository's runs:
    git's hooks folder is an empty one made in `no_hooks` (a folder of KOLONİ's, as `commit`
    makes one) - a post-checkout hook, or a `core.hooksPath` folder in the project an agent
    may have written, would run unlooked at. A file git ignores that the branch has is not
    written over (--no-overwrite-ignore: the user's own `.env`). Refused, with why, for a name
    git does not take for a branch, one that is no branch of the project (a remote's is not
    made into one: --no-guess), and where git will not - a file in the way, the branch open
    in another worktree.
    shortcut (security): a filter driver `.git/config` names still runs as files are written
    (smudge); agents are kept from `.git/config`: a write or a command that names it waits for
    the user's word, and one that writes it unnamed has it put back after the command (the write
    audit, `project_view.standing`). Turn filters off here, as `_no_filters` does for a look, if
    that changes."""
    git, _folder = core.repository(project)
    # (Before git sees it: a leading "-" would be an option, and `check-ref-format` takes no "--".)
    if (
        not name
        or name.startswith("-")
        or core._in(project, git, "check-ref-format", "--branch", name)[0] != 0
    ):
        raise core.Refused(f"{name!r} is not a name git takes for a branch")
    there = core._in(project, git, "show-ref", "--verify", "-q", f"refs/heads/{name}")[0] == 0
    if there == new:
        raise core.Refused(
            f"there is a branch {name} already" if new else f"{name} is not a branch of the project"
        )
    no_hooks.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="no-hooks-", dir=no_hooks) as empty:
        code, out, said = core._in(
            project,
            git,
            "-c",
            f"core.hooksPath={empty}",
            "switch",
            "--no-guess",
            "--no-overwrite-ignore",
            *(["-c", name] if new else ["--", name]),
            seconds=core.COMMIT_SECONDS,
        )
    if code != 0:
        told = "\n".join(part.decode("utf-8", "replace") for part in (out, said))
        held = [line.strip() for line in told.splitlines() if line.startswith("\t")]
        if "would be overwritten" in told and held:
            raise core.Refused(
                f"{', '.join(held[:5])} would be written over by {name}'s own: a file "
                "of yours git leaves out - move it aside first"
            )
        raise core.Refused(f"git switch failed: {core._text(out, said)[-core.TAIL :]}")


def folder_key(path: str, project: Path) -> str:
    """A folder as two names of it are compared - relative ones from the project - by its
    name alone: nothing on disk is asked (a network path an agent wrote is never opened)."""
    return os.path.normcase(os.path.normpath(os.path.join(project, path)))


def foreign_folder(path: str, project: Path) -> bool:
    """Whether a folder an agent names is not to be taken: a network path, or an absolute
    one outside the project. (A relative one - a worktree beside it - is.)"""
    if path.startswith(("\\\\", "//")):
        return True
    if not (os.path.isabs(path) or PureWindowsPath(path).anchor):  # (`/x`: 3.13's isabs)
        return False
    root, key = core.folder_key(".", project), core.folder_key(path, project)
    return key != root and not key.startswith(root.rstrip(os.sep) + os.sep)


def turn_note(
    project: Path,
    before: dict,
    after: dict,
    cli: str | None,
    said: list[tuple[str, dict]],
    own: Iterable[str] = (),
    koloni: tuple[Iterable[str], dict[str, str | None]] = ((), {}),
) -> str | None:
    """What a turn did to the project's git, for the chat: its branch switched, a worktree
    opened - each "not reported" where no agent said so with report_git - and what an agent
    said it did that git does not show ("said, not seen in git"). `before` and `after` are
    `where` at the turn's start and end; `cli`: the one CLI agent of the turn, named as the
    doer; None where there were none or several ("during this turn"). `said`: (agent, what
    it reported). `own`: the branch KOLONİ's own `git` tool last switched the project to on an
    agent's call - the call is the report. `koloni` (G21, G22): what KOLONİ did itself this turn -
    its agents' worktrees (no line: KOLONİ opened them) and the branches it merged, each with its
    commit (a reported branch merged and removed is "seen: merged", never "not seen"). None
    where there is nothing to say. Lines of text, never run anywhere."""
    lines = []
    trees = {core.folder_key(one, project) for one in koloni[0]}
    told_branches = {one.get("branch") for _who, one in said} | set(own)
    told_folders = {
        core.folder_key(one["worktree"], project) for _who, one in said if one.get("worktree")
    }
    if after["branch"] != before["branch"]:
        to, was = after["branch"] or "no branch", before["branch"] or "no branch"
        line = (
            f"{cli} switched the project to branch {to}"
            if cli
            else f"The project was switched to branch {to}"
        )
        line += f" during this answer (it was on {was})."
        lines.append(line if after["branch"] in told_branches else f"{line} Not reported.")
    had = {core.folder_key(one["path"], project) for one in before["worktrees"]}
    for one in after["worktrees"]:
        if (key := core.folder_key(one["path"], project)) in had | trees:
            continue
        on = f" on branch {one['branch']}" if one["branch"] else ""
        line = (
            f"{cli} opened a worktree at {one['path']}{on}"
            if cli
            else f"A worktree was opened at {one['path']}{on}"
        ) + " during this answer."
        lines.append(line if key in told_folders else f"{line} Not reported.")
    folders = trees | {core.folder_key(one["path"], project) for one in after["worktrees"]}
    for who, one in said:
        lines += core._said_lines(who, one, before, after, project, folders, koloni[1])
    return "\n".join(lines) or None


def _said_lines(
    who: str,
    one: dict,
    before: dict,
    after: dict,
    project: Path,
    folders: set[str],
    merged: dict[str, str | None],
) -> list[str]:
    """`turn_note`'s lines of what one agent reported: what git does not show ("said, not seen in
    git"), and its branch KOLONİ merged this turn ("seen: merged") - its worktree, KOLONİ's own,
    went with it (`folders` holds KOLONİ's)."""
    # (Commits are looked for on the project's own branch only: made in another worktree
    # or on another branch, its HEAD does not show them.)
    here = not one.get("worktree") and one.get("branch") in (None, after["branch"])
    branch = one.get("branch")
    gone = bool(branch) and branch not in after["names"]
    missing = [
        *([f"branch {branch}"] if gone and branch not in merged else []),
        *(
            [f"a worktree at {one['worktree']}"]
            if one.get("worktree") and core.folder_key(one["worktree"], project) not in folders
            else []
        ),
        *(
            [f"{one['commits']} commits"]
            if one.get("commits")
            and here
            and after["head"] == before["head"]
            and after["branch"] == before["branch"]
            else []
        ),
    ]
    lines = [f"{who} said {', '.join(missing)}: said, not seen in git."] if missing else []
    if gone and branch in merged:
        sha = merged[branch]
        lines.append(f"{who} said branch {branch}: seen: merged{f' ({sha[:12]})' if sha else ''}.")
    return lines


# How much of each field of report_git is kept and shown: the agent's own words.
FIELD_CHARS = 300


def reported(args: dict, project: Path) -> dict:
    """What an agent said with report_git, as KOLONİ keeps, compares and shows it: each text
    field stripped and cut to `FIELD_CHARS`, commits a whole number over 0. ValueError, with
    why, where it says no why, or names a worktree that is a network path or an absolute
    one outside the project (`foreign_folder`): such a folder is never looked at."""
    said: dict = {
        key: value.strip()[: core.FIELD_CHARS]
        for key in ("branch", "worktree", "merge_into", "why")
        if isinstance(value := args.get(key), str) and value.strip()
    }
    commits = args.get("commits")
    if isinstance(commits, int) and not isinstance(commits, bool) and commits > 0:
        said["commits"] = commits
    if "why" not in said:
        raise ValueError("report_git needs why: in a sentence, why it was done")
    if "worktree" in said and core.foreign_folder(said["worktree"], project):
        raise ValueError(
            "worktree: give its folder relative to the project, or a path inside "
            "it; a network path or another place is not taken"
        )
    return said


def restore_at(project: Path, commit: str, rel: str) -> str | None:
    """Put a file of the working tree back as `commit` holds it, by the user's click (Put back).
    It goes through the repository's own filters and line ends (`git restore --source`); the index
    is left as it is. None: done; else why not."""
    if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", commit):
        return "no such commit"
    try:
        git, _folder = core.repository(project)
    except core.Refused as exc:
        return str(exc)
    code, _out, said = core._in(
        project,
        git,
        "restore",
        f"--source={commit}",
        "--worktree",
        "--",
        rel,
        seconds=core.SHORT_SECONDS,
    )
    return (
        None
        if code == 0
        else (said.decode("utf-8", "replace").strip() or "git could not put it back")
    )
