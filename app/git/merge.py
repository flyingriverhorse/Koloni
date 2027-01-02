"""Take in: an agent's branch merged into the user's, and the git work around that merge.
That is what an agent's branch holds beside the user's, the squash merge into the user's
branch, the user's branch merged into the agent's and its undo, and `git merge-file` for a
file's three sides. Part of `app.git`.
"""

import contextlib
import os
import re
import stat
import tempfile
from collections.abc import Iterable
from pathlib import Path

from app import git as core
from app.workspace import far_or_device, in_trees, is_secret, secret_in_branch


def merge_file(
    folder: Path, project: bytes, base: bytes, agent: bytes, favour: str | None = None
) -> tuple[int, bytes]:
    """Merge the changes from `base` to `agent` into `project`, line by line, as git does
    it: `git merge-file -p project base agent` on three files written into a new folder
    in `folder` (a folder of KOLONİ's own; git looks for no repository in it or above
    it), which is gone afterwards. Returns git's exit code and the merged bytes: 0 where
    everything went together, the number of clashes (up to 127) where the same lines
    changed on both sides - the output then has git's marks in it - and anything else
    where git could not merge at all (a file that is not text). `favour`: "ours" takes
    the project's lines at each clash and "theirs" the agent's; whatever went together
    is kept either way. Refused where git is not there, or does not run."""
    git = core.find()
    if git is None:
        raise core.Refused(core.NOT_FOUND)
    try:
        # (A folder that cannot be deleted right now is no failed merge: it is in the
        # copy's own folder, and goes with it.)
        with tempfile.TemporaryDirectory(
            dir=folder, prefix="merge-", ignore_cleanup_errors=True
        ) as held:
            for name, data in (("project", project), ("base", base), ("agent", agent)):
                (Path(held) / name).write_bytes(data)
            code, out, _said = core.run(
                [
                    git,
                    "merge-file",
                    "-p",
                    *([f"--{favour}"] if favour else []),
                    "project",
                    "base",
                    "agent",
                ],
                Path(held),
                core.SHORT_SECONDS,
                GIT_CEILING_DIRECTORIES=str(folder),
            )
    except OSError as exc:
        raise core.Refused(
            f"the files to merge could not be written: {exc.strerror or exc}"
        ) from None
    return code, out


# What of a branch is never merged unasked: what tells git itself how to read the tree - how it
# turns files on the way in and out (a program may run), where submodules come from - and an entry
# that is no file: a link (120000), a submodule (160000). Not a .gitignore: it runs nothing, its
# change shows and reverts, and a job done while the user was away stopped at one (27 Dec 2026).
GIT_OWN = frozenset({".gitattributes", ".gitmodules", ".lfsconfig"})
NOT_FILES = frozenset({"120000", "160000"})
# ...nor a .gitattributes that only says how lines end or which files are no text
# (`_plain_attributes`): those name no program and no merge driver. A Coder's `*.cmd text eol=crlf`
# held a whole site on its card till the user came (1 Jan 2027). Any other word, a macro or a
# quoted name still waits.
_PLAIN_ATTRIBUTES = re.compile(
    r"[ \t]*(?:#.*|(?![\[\"])[^\s]+"
    r"(?:[ \t]+(?:[-!]?text|text=auto|eol=(?:lf|crlf)|binary))+[ \t]*)?"
)
MOST_ATTRIBUTES = 10_000  # bytes
# A squash that stopped half way (`merge_branch`): what is in the user's tree, and its undo.
HALF_SAID = (
    " - what it wrote is in your working tree and index; `git reset --merge` undoes it, "
    "keeping your own uncommitted edits"
)
WRITTEN_OVER = "{files} would be written over: move it aside first"
ASSUMED = (
    "{files}: git is told to assume it unchanged or skip it. Keep a copy of your edits, "
    "remove the mark with `git update-index --no-assume-unchanged <file>` or "
    "`git update-index --no-skip-worktree <file>`, then try again"
)
HALF_SQUASH = (
    "a half-done squash is in your tree (files staged or unmerged): `git reset "
    "--merge` undoes it - nothing is merged until then"
)


def _plain_attributes(project: Path, git: str, ref: str, path: str) -> bool:
    """Whether `path` is a .gitattributes of nothing but `_PLAIN_ATTRIBUTES`, as `ref` holds it and
    as HEAD does where it has one (a Git LFS line taken out waits too)."""
    # (a name git's bytes do not decode to stands for more than one file: `_touched`)
    if path.rsplit("/", 1)[-1] != ".gitattributes" or "\ufffd" in path:
        return False
    there = core._in(project, git, "cat-file", "-e", f"HEAD:{path}")[0] == 0
    for commit in (ref, "HEAD") if there else (ref,):
        raw = core.blob_at(project, commit, path, core.MOST_ATTRIBUTES, filters=False)
        if raw is None:
            return False
        lines = raw.decode("utf-8", "replace").split("\n")
        if not all(core._PLAIN_ATTRIBUTES.fullmatch(line.removesuffix("\r")) for line in lines):
            return False
    return True


def _touched(
    project: Path, git: str, ref: str, since: str = "HEAD..."
) -> dict[str, tuple[str, str]]:
    """What `ref` changed since it left the project's branch, by path: git's letter and new mode.
    The mode is the new entry's (`diff --raw`; "000000" for one deleted). With `since`
    "<snapshot>..", it is what changed since the snapshot the branch began from. Read only, as
    `look`."""
    code, out, said = core._in(
        project,
        git,
        *core.UNASKED,
        "diff",
        "--raw",
        "-z",
        "--no-renames",
        "--no-ext-diff",
        "--no-textconv",
        f"{since}{ref}",
        seconds=core.SHORT_SECONDS,
        **core.UNASKED_ENV,
    )
    if code != 0:
        raise core.Refused(f"git diff failed: {core._text(out, said)[-core.TAIL :]}")
    parts = out.decode("utf-8", "replace").split("\0")
    found = {}
    # (each ":<old mode> <new mode> <old id> <new id> <letter>", then its path)
    for fields, path in zip(parts[::2], parts[1::2], strict=False):
        words = fields.lstrip(":").split()
        if len(words) == 5 and path:
            found[path] = (words[4][:1], words[1])
    return found


def _letters(project: Path, git: str) -> dict[str, str]:
    """The files git tracks, by path, each with its letter in `ls-files -v`."""
    code, out, said = core._in(
        project,
        git,
        *core.UNASKED,
        "ls-files",
        "-v",
        "-z",
        seconds=core.SHORT_SECONDS,
        **core.UNASKED_ENV,
    )
    if code != 0:
        raise core.Refused(f"git ls-files failed: {core._text(out, said)[-core.TAIL :]}")
    lines = (one.decode("utf-8", "replace") for one in out.split(b"\0") if one)
    return {line[2:]: line[0] for line in lines}


def _assumed(project: Path, git: str, ref: str) -> list[str]:
    """The files marked assume-unchanged (a small letter) that a merge of `ref` may write. Where the
    user edited one, git's merge stops half way with it as it was committed, the edit in no object
    (2.53; not so a step forward, a rebase, or a file marked skip-worktree). What `ref` changed, and
    what is new here since the two parted: git may take it for one `ref` changed under its old
    name."""
    marked = {path for path, letter in core._letters(project, git).items() if letter.islower()}
    if not marked:
        return []
    here = core._touched(project, git, "HEAD", f"{ref}...")
    new = {path for path, (letter, _mode) in here.items() if letter == "A"}
    return sorted(marked & (new | core._touched(project, git, ref).keys()))


def _in_the_way(project: Path, git: str, touched: Iterable[str]) -> set[str]:
    """Of the paths a branch changes, those git would merge over unasked: the project has the
    file on disk and git does not track it (untracked, or one git ignores - `.env`, a local
    config: git takes those for its own to write over), or a folder above it is no plain folder
    there (a file git ignores where the branch needs a folder - `build` - a link, a junction)."""
    tracked = core._letters(project, git)

    def odd(rel: str) -> bool:  # (a folder above: anything but a plain folder git does not track)
        place = project / rel
        return (
            rel not in tracked
            and os.path.lexists(place)
            and (place.is_symlink() or place.is_junction() or not place.is_dir())
        )

    found = set()
    for path in touched:
        parts = path.split("/")
        if (
            path not in tracked
            and os.path.lexists(project / path)
            or any(odd("/".join(parts[:at])) for at in range(1, len(parts)))
        ):
            found.add(path)
    return found


# The commit of a branch's work alone (`agents_share`) - on no ref, never seen by itself: what
# its squash or its pull request's push carries.
SHARE_MESSAGE = "KOLONİ: what the agents changed on {branch}"


def agents_share(
    project: Path, snapshot: str, tip: str, onto: str = "HEAD", branch: str = ""
) -> tuple[str | None, list[str]]:
    """What a branch that began from a snapshot of the user's folder changed since, on `onto`.
    The snapshot is `_snapshot`'s. What the branch changed since is its agents' work alone, never
    the user's uncommitted work the snapshot held, put onto `onto` (the project's commit now; a pull
    request's: the commit it was made from): one commit by KOLONİ on `onto`, on no ref. Returns it,
    and the paths that clash - (None, paths) where the work does not go onto `onto` as it is. Where
    the branch took the user's branch in since (`merge_in`, or an agent's own merge), it is measured
    from the snapshot carried onto where the two met: what came in from the user's is no work of the
    agents'. Read only but for git's objects; Refused as `repository`, and where git fails."""
    git, folder = core.repository(project)
    return core._share(project, git, folder, snapshot, tip, onto, branch)[:2]


def _kolonis_links(project: Path, git: str, base: str, tip: str, onto: str) -> set[str]:
    """What the branch made since `base` that is a link named as the dependency folders KOLONİ
    links into a copy (`copies.LINKED`: node_modules, .venv, venv - at any depth) where `onto` holds
    no link at that path: KOLONİ's own, never the agents' work. On Linux and macOS such a link is
    a symlink, and a .gitignore's `.venv/` names a folder alone: an agent's own `git add -A` in
    its worktree commits it (on Windows it is a junction, a folder to git). Refused where git
    fails."""
    from app.workspace import copies  # (here: copies imports git where it uses it)

    code, out, said = core._in(
        project,
        git,
        *core.UNASKED,
        "diff-tree",
        "-r",
        "-z",
        "--no-renames",
        base,
        tip,
        seconds=core.SHORT_SECONDS,
        **core.UNASKED_ENV,
    )
    if code != 0:
        raise core.Refused(f"git diff-tree failed: {core._text(out, said)[-core.TAIL :]}")
    parts, found = out.split(b"\0"), []
    # (each ":<old mode> <new mode> <old id> <new id> <letter>", then its path)
    for fields, raw in zip(parts[::2], parts[1::2], strict=False):
        words, path = fields.decode("ascii", "replace").lstrip(":").split(), core._listed(raw)
        if (
            len(words) == 5
            and path
            and words[1] == "120000"
            and path[0].rsplit("/", 1)[-1].rstrip(" .").casefold() in copies.LINKED
        ):
            found.append(path[0])
    if not found:
        return set()
    there = core._entries_at(project, git, onto, found)
    return {path for path in found if there.get(path, ("", ""))[0] != "120000"}


def _entries_at(
    project: Path, git: str, commit: str, paths: list[str]
) -> dict[str, tuple[str, str]]:
    """These paths' entries in `commit`, by path: (mode, object); none for a path it lacks."""
    code, out, said = core._fed(
        project,
        git,
        None,
        *core.UNASKED,
        "ls-tree",
        "-z",
        commit,
        "--",
        *paths,
        seconds=core.SHORT_SECONDS,
        **core.UNASKED_ENV,
    )
    if code != 0:
        raise core.Refused(f"git ls-tree failed: {core._text(out, said)[-core.TAIL :]}")
    found = {}
    for entry in out.split(b"\0"):  # ("<mode> <type> <object>\t<path>")
        if entry:
            info, _tab, path = entry.partition(b"\t")
            mode, _kind, oid = info.decode("ascii").split()
            found[core._listed(path)[0]] = (mode, oid)
    return found


def _without(project: Path, git: str, folder: Path, tip: str, base: str, paths: set[str]) -> str:
    """`tip` with these paths as `base` has them (gone where it has none): one commit by KOLONİ on
    `tip`, on no ref - what the agents' share is made of (`_share`)."""
    held = core._entries_at(project, git, base, sorted(paths))
    tree = core._rewritten(
        project,
        git,
        folder,
        f"{tip}^{{tree}}",
        [(*held[path], path) for path in sorted(paths) if path in held],
        [path for path in sorted(paths) if path not in held],
    )
    code, out, said = core._in(
        project,
        git,
        *core.UNASKED,
        "-c",
        "commit.gpgsign=false",
        "commit-tree",
        tree,
        "-p",
        tip,
        "-m",
        "KOLONİ: without its own links",
        seconds=core.SHORT_SECONDS,
        **core.UNASKED_ENV,
        **core.KOLONI_ID,
    )
    if code != 0:
        raise core.Refused(f"git commit-tree failed: {core._text(out, said)[-core.TAIL :]}")
    return out.decode("ascii", "replace").strip()


def merge_base(project: Path, one: str, other: str) -> str:
    """Where two commits parted (`merge-base`). Refused where they never met, or git fails."""
    git, _folder = core.repository(project)
    code, out, said = core._in(
        project,
        git,
        *core.UNASKED,
        "merge-base",
        one,
        other,
        seconds=core.SHORT_SECONDS,
        **core.UNASKED_ENV,
    )
    if code != 0:
        raise core.Refused(f"git merge-base failed: {core._text(out, said)[-core.TAIL :]}")
    return out.decode("ascii", "replace").strip()


def _commit_of(project: Path, git: str, ref: str) -> str:
    """The id of the commit `ref` names; Refused where git knows no such commit."""
    code, out, _said = core._in(project, git, "rev-parse", "--verify", "-q", f"{ref}^{{commit}}")
    if code != 0:
        raise core.Refused(f"{ref} is no commit git knows")
    return out.decode("ascii", "replace").strip()


def _share(
    project: Path, git: str, folder: Path, snapshot: str, tip: str, onto: str, branch: str
) -> tuple[str | None, list[str], str, set[str]]:
    """`agents_share`, with git and its folder found - and the commit the work was measured from:
    the snapshot, or the snapshot carried onto where the branch met the user's (`_carried`; what
    the card's files and diffs are measured from too, `branch_look`'s "since") - and KOLONİ's own
    links the branch holds (`_kolonis_links`), left out of the share."""
    onto, start = core._commit_of(project, git, onto), core._commit_of(project, git, f"{snapshot}^")
    code, out, said = core._in(
        project,
        git,
        *core.UNASKED,
        "merge-base",
        onto,
        tip,
        seconds=core.SHORT_SECONDS,
        **core.UNASKED_ENV,
    )
    if code != 0:
        raise core.Refused(f"git merge-base failed: {core._text(out, said)[-core.TAIL :]}")
    met = out.decode("ascii", "replace").strip()
    base = (
        snapshot
        if met == start or core._in(project, git, "merge-base", "--is-ancestor", start, met)[0] != 0
        else core._carried(project, git, folder, start, met, snapshot, branch)
    )
    links = core._kolonis_links(project, git, base, tip, onto)
    theirs = core._without(project, git, folder, tip, base, links) if links else tip
    return (*core._merged(project, git, base, onto, theirs, branch), base, links)


def _carried(
    project: Path, git: str, folder: Path, start: str, met: str, snapshot: str, branch: str
) -> str:
    """The snapshot carried onto `met`, where the branch took the user's branch in.
    That is `merge_in`, or an agent's own merge. It is what the user had not committed when it
    began, on what they committed since; where the two clash, what they committed stands (their
    later word): line by line in a text file, whole otherwise. One commit by KOLONİ on `met`, on no
    ref. Refused where git fails."""
    code, out, said = core._in(
        project,
        git,
        *core.UNASKED,
        "merge-tree",
        "--write-tree",
        "--no-messages",
        "-z",
        f"--merge-base={start}",
        met,
        snapshot,
        seconds=core.SHORT_SECONDS,
        **core.UNASKED_ENV,
        **core._no_filters(project, git, core.SHORT_SECONDS, merges=True),
    )
    if code not in (0, 1):
        raise core.Refused(f"git merge-tree failed: {core._text(out, said)[-core.TAIL :]}")
    parts = out.split(b"\0")
    tree = parts[0].decode("ascii", "replace").strip()
    if code == 1:
        tree = core._theirs_stand(project, git, folder, tree, parts[1:])
    code, out, said = core._in(
        project,
        git,
        *core.UNASKED,
        "-c",
        "commit.gpgsign=false",
        "commit-tree",
        tree,
        "-p",
        met,
        "-m",
        core.SHARE_MESSAGE.format(branch=branch or "its branch"),
        seconds=core.SHORT_SECONDS,
        **core.UNASKED_ENV,
        **core.KOLONI_ID,
    )
    if code != 0:
        raise core.Refused(f"git commit-tree failed: {core._text(out, said)[-core.TAIL :]}")
    return out.decode("ascii", "replace").strip()


# The most of a file `_theirs_stand` merges line by line: a larger one's committed side stands.
MOST_CARRIED = 8 * 1024 * 1024
TEXT_MODES = frozenset({"100644", "100755"})


def _theirs_stand(project: Path, git: str, folder: Path, tree: str, entries: list[bytes]) -> str:
    """`_carried`'s tree where its merge clashed: each path that clashed as the committed side has
    it (stage 2) - a text file of three sides merged with that side's lines where they clash
    (`merge_file`, "ours") - or gone where that side has none. Written with an index of its own in
    the git folder, no hook (a hooks folder that is not there). Refused where git fails."""
    sides: dict[str, dict[int, tuple[str, str]]] = {}
    for entry in entries:  # ("<mode> <object> <stage>\t<path>", up to an empty one)
        if not entry:
            break
        info, _tab, path = entry.partition(b"\t")
        mode, oid, stage = info.decode("ascii").split()
        sides.setdefault(core._listed(path)[0], {})[int(stage)] = (mode, oid)
    put, gone = [], []
    for path, its in sides.items():
        if 2 not in its:
            gone.append(path)
            continue
        mode, oid = its[2]
        if {1, 3} <= set(its) and all(its[n][0] in core.TEXT_MODES for n in (1, 2, 3)):
            oid = core._favoured(project, git, folder, its[2][1], its[1][1], its[3][1]) or oid
        put.append((mode, oid, path))
    return core._rewritten(project, git, folder, tree, put, gone)


def _rewritten(
    project: Path,
    git: str,
    folder: Path,
    tree: str,
    put: list[tuple[str, str, str]],
    gone: list[str],
) -> str:
    """`tree` with these entries put in ((mode, object, path)) and these paths taken out: written
    with an index of its own in the git folder, no hook (a hooks folder that is not there). The
    new tree's id; Refused where git fails."""
    index = folder / f"koloni-index-{os.urandom(8).hex()}"
    own = (
        *core.UNASKED,
        "-c",
        f"core.hooksPath={folder / ('koloni-no-hooks-' + index.name[13:])}",
        *core._OWN_INDEX,
    )
    alone = {"GIT_INDEX_FILE": str(index), **core.UNASKED_ENV}
    try:
        for args, stdin in (
            (("read-tree", tree), None),
            (
                ("update-index", "-z", "--index-info"),
                b"".join(
                    f"{mode} {oid}\t".encode("ascii") + core._nul([path]) for mode, oid, path in put
                ),
            ),
            (("update-index", "--force-remove", "-z", "--stdin"), core._nul(gone)),
            (("write-tree",), None),
        ):
            code, out, said = core._fed(
                project, git, stdin, *own, *args, seconds=core.SHORT_SECONDS, **alone
            )
            if code != 0:
                raise core.Refused(f"git {args[0]} failed: {core._text(out, said)[-core.TAIL :]}")
        return out.decode("ascii", "replace").strip()
    finally:
        for stale in (index, index.with_name(index.name + ".lock")):
            with contextlib.suppress(OSError):
                stale.unlink()


def _favoured(
    project: Path, git: str, folder: Path, ours: str, base: str, theirs: str
) -> str | None:
    """Three blobs merged line by line, `ours`'s lines where they clash, written as a blob: its
    id. None where one is too large or not text, or git fails."""
    held = []
    for oid in (ours, base, theirs):
        code, out, _said = core._in(
            project,
            git,
            *core.UNASKED,
            "cat-file",
            "blob",
            oid,
            seconds=core.SHORT_SECONDS,
            **core.UNASKED_ENV,
        )
        if code != 0 or len(out) > core.MOST_CARRIED:
            return None
        held.append(out)
    clashes, merged = core.merge_file(folder, held[0], held[1], held[2], "ours")
    if clashes != 0:
        return None
    code, out, _said = core._fed(
        project,
        git,
        merged,
        *core.UNASKED,
        "hash-object",
        "-w",
        "--stdin",
        "--no-filters",
        seconds=core.SHORT_SECONDS,
        **core.UNASKED_ENV,
    )
    return out.decode("ascii", "replace").strip() if code == 0 else None


def _merged(
    project: Path, git: str, base: str, ours: str, theirs: str, branch: str
) -> tuple[str | None, list[str]]:
    """`ours` and `theirs` merged from `base` (`merge-tree --merge-base`), as one commit by
    KOLONİ on `ours` (no ref, no hook, unsigned); (None, the paths that clash) where they do.
    Refused where git fails - any exit but 0 (merged) and 1 (a clash)."""
    code, out, said = core._in(
        project,
        git,
        *core.UNASKED,
        "merge-tree",
        "--write-tree",
        "--name-only",
        "--no-messages",
        "-z",
        f"--merge-base={base}",
        ours,
        theirs,
        seconds=core.SHORT_SECONDS,
        **core.UNASKED_ENV,
        **core._no_filters(project, git, core.SHORT_SECONDS, merges=True),
    )
    if code not in (0, 1):
        raise core.Refused(f"git merge-tree failed: {core._text(out, said)[-core.TAIL :]}")
    parts = out.split(b"\0")
    if code == 1:
        return None, sorted({one.decode("utf-8", "replace") for one in parts[1:] if one})
    code, out, said = core._in(
        project,
        git,
        *core.UNASKED,
        "-c",
        "commit.gpgsign=false",
        "commit-tree",
        parts[0].decode("ascii", "replace").strip(),
        "-p",
        ours,
        "-m",
        core.SHARE_MESSAGE.format(branch=branch or "its branch"),
        seconds=core.SHORT_SECONDS,
        **core.UNASKED_ENV,
        **core.KOLONI_ID,
    )
    if code != 0:
        raise core.Refused(f"git commit-tree failed: {core._text(out, said)[-core.TAIL :]}")
    return out.decode("ascii", "replace").strip(), []


def _from_head(project: Path, git: str, ref: str) -> tuple[list[str], dict, dict]:
    """For `branch_look` of a branch that began at a commit: what clashes with the project's
    branch (`merge-tree`), what the branch changed since they parted, and nothing more."""
    code, out, said = core._in(
        project,
        git,
        *core.UNASKED,
        "merge-tree",
        "--write-tree",
        "--name-only",
        "--no-messages",
        "-z",
        "HEAD",
        ref,
        seconds=core.SHORT_SECONDS,
        **core.UNASKED_ENV,
        **core._no_filters(project, git, core.SHORT_SECONDS, merges=True),
    )
    if code not in (0, 1):
        raise core.Refused(f"git merge-tree failed: {core._text(out, said)[-core.TAIL :]}")
    # (Its first entry is the merged tree's id; on a conflict the files follow.)
    conflicts = {one.decode("utf-8", "replace") for one in out.split(b"\0")[1:] if one}
    return sorted(conflicts), core._touched(project, git, ref), {}


def _names_between(project: Path, git: str, *trees: str) -> set[str]:
    """The paths `diff-tree` names: of one commit, what it changed; of two, what differs."""
    code, out, said = core._in(
        project,
        git,
        *core.UNASKED,
        "diff-tree",
        "-r",
        "-z",
        "--name-only",
        "--no-renames",
        "--no-commit-id",
        *trees,
        seconds=core.SHORT_SECONDS,
        **core.UNASKED_ENV,
    )
    if code != 0:
        raise core.Refused(f"git diff-tree failed: {core._text(out, said)[-core.TAIL :]}")
    return set(core._listed(out))


def _from_snapshot(
    project: Path,
    git: str,
    folder: Path,
    ref: str,
    snapshot: str,
    branch: str,
    uncommitted: set[str],
) -> tuple[list[str], dict, dict]:
    """For `branch_look` of a branch that began from a snapshot: what clashes, what it changed
    since the snapshot, and {"share": its work alone on HEAD (`agents_share`), "yours":
    of what clashes, what the user had not committed when it began and still has not
    (`uncommitted`) - theirs to commit first, not a conflict an agent resolves, "since": what the
    work is measured from (`_share`), "over": what the share changes of what the user had not
    committed when it began - never merged unasked, but by take_in where KOLONİ's record says it
    was the chat Orchestrator's own (`waiting.lead_look`)}."""
    share, clash, since, links = core._share(project, git, folder, snapshot, ref, "HEAD", branch)
    theirs = core._names_between(project, git, snapshot)
    yours = [path for path in clash if path in theirs and path in uncommitted]
    over = sorted(theirs & core._names_between(project, git, "HEAD", share)) if share else []
    touched = {
        path: one
        for path, one in core._touched(project, git, ref, f"{since}..").items()
        if path not in links
    }  # (KOLONİ's own links: not on the card, nor in the way)
    return (
        [path for path in clash if path not in yours],
        touched,
        {"share": share, "yours": yours, "since": since, "over": over},
    )


def _status(project: Path, git: str) -> list[tuple[str, str]]:
    """`git status` of the project as `branch_look` reads it: each entry's two letters and path."""
    code, out, said = core._in(
        project,
        git,
        *core.UNASKED,
        "status",
        "--porcelain=v1",
        "-z",
        "--no-renames",
        "--untracked-files=all",
        "--ignore-submodules=dirty",
        seconds=core.SHORT_SECONDS,
        **core.UNASKED_ENV,
        **core._no_filters(project, git, core.SHORT_SECONDS),
    )
    if code != 0:
        raise core.Refused(f"git status failed: {core._text(out, said)[-core.TAIL :]}")
    return [
        (entry[:2], entry[3:])
        for entry in out.decode("utf-8", "replace").split("\0")
        if len(entry) > 3
    ]


def branch_look(
    project: Path,
    branch: str,
    start: tuple[str, str] | None = None,
    snapshot: str | None = None,
) -> dict:
    """How `branch` would merge into the project's: {"into": the project's branch, "files":
    what the branch changed since they parted, by path, with git's letter (A, M, D, T) - a
    secret too, "conflicts": the files both changed that git does not put together, "dirty":
    what of the user's git would not merge over - any staged change (git refuses a merge then,
    whatever the files), and an uncommitted file the branch changes - or what git would merge
    over unasked (`_in_the_way`), "special": what the branch changes of git's own reading of the
    tree (`GIT_OWN`) or that is no file (`NOT_FILES`) - never merged unasked, "drift": where the
    project is no longer on the branch `start` names (branch, commit), or that branch no longer
    holds that commit (reset) - why the merge is the user's word, None otherwise, "half": where a
    squash that stopped half way is in the project's tree (`SQUASH_MSG`, or files left unmerged)
    - why nothing is merged, None otherwise, "tip": the branch's commit all this is of (what is
    then scanned and merged: `holding`, `merge_branch`)}. Read only, as `look`. Refused as
    `_on_a_branch`.
    `snapshot`: the branch began from that commit of the user's folder (`_snapshot`) - "files"
    are what changed since it ("since": it, or - after the branch took the user's in - it carried
    onto that), "share" what the agents changed alone, on HEAD (`agents_share`):
    what is then scanned and merged, never "tip", which holds the user's uncommitted work too -
    None where it clashes; "yours" the paths that clash where the user had changes not
    committed when it began and still has, in "dirty" too (the rest of a clash is a conflict);
    "over" what the share changes of what the user had not committed when it began."""
    git, folder, into = core._on_a_branch(project)
    code, out, said = core._in(project, git, "rev-parse", "--verify", "-q", f"refs/heads/{branch}")
    if code != 0:
        raise core.Refused(f"there is no branch {branch} any more")
    ref = out.decode("ascii", "replace").strip()  # (pinned: what is looked at is what is merged)
    status = core._status(project, git)
    conflicts, touched, more = (
        core._from_snapshot(
            project, git, folder, ref, snapshot, branch, {path for _xy, path in status}
        )
        if (snapshot)
        else core._from_head(project, git, ref)
    )
    dirty = {
        path
        for xy, path in status
        if not in_trees(path) and (xy[0] not in " ?!" or path in touched)
    }
    dirty |= core._in_the_way(project, git, touched) | set(more.get("yours", ()))
    special = sorted(
        path
        for path, (_letter, mode) in touched.items()
        if mode in core.NOT_FILES
        or path.rsplit("/", 1)[-1].rstrip(" .").casefold() in core.GIT_OWN
        and not core._plain_attributes(project, git, ref, path)
    )
    unmerged = core._in(
        project,
        git,
        *core.UNASKED,
        "ls-files",
        "-u",
        "-z",
        seconds=core.SHORT_SECONDS,
        **core.UNASKED_ENV,
    )[1]
    half = core.HALF_SQUASH if (folder / "SQUASH_MSG").exists() or unmerged else None
    drift = None
    if start is not None:
        made_from, sha = start
        if into != made_from:
            drift = f"made from {made_from}, the project is on {into} now"
        elif core._in(project, git, "merge-base", "--is-ancestor", sha, "HEAD")[0] != 0:
            drift = f"{into} no longer holds the commit {sha[:10]} the branch was made from"
    return {
        "into": into,
        "files": {path: letter for path, (letter, _) in sorted(touched.items())},
        "conflicts": conflicts,
        "dirty": sorted(dirty),
        "special": special,
        "drift": drift,
        "half": half,
        "tip": ref,
        **more,
    }


def branch_diffs(
    project: Path, branch: str, paths: list[str], at: str | None = None
) -> dict[str, str]:
    """Each of these files' diff from where the project's branch and `branch` parted.
    Or, `at`, from that commit (the snapshot it began from, so the user's own uncommitted work is
    not the branch's). Each is taken as a look takes one (`diff_at`): no filter, textconv or
    external diff - and none of a secret by its name (`is_secret`, and the branch rule's:
    `secret_in_branch` - token.json, secrets/db.txt, which KOLONİ's own commit takes since 0.2.1,
    as `branch_rows._written` keeps none on record). `paths`: files, as
    `branch_look` lists them. Refused as `repository`."""
    git, _folder = core.repository(project)
    off = core._no_filters(project, git, core.SHORT_SECONDS)
    # (`branch` may be the commit it was pinned to by the look: diffed as that, never moved)
    ref = branch if re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", branch) else f"refs/heads/{branch}"
    found = {}
    for path in paths:
        if is_secret(path) or secret_in_branch(path):
            continue
        code, out, _said = core._in(
            project,
            git,
            *core.UNASKED,
            "diff",
            "--no-color",
            "--no-ext-diff",
            "--no-textconv",
            "--ignore-submodules=all",
            f"{at}..{ref}" if at else f"HEAD...{ref}",
            "--",
            path,
            seconds=core.SHORT_SECONDS,
            **core.UNASKED_ENV,
            **off,
        )
        if code == 0:
            found[path] = out.decode("utf-8", "replace")
    return found


def blob_at(project: Path, commit: str, path: str, most: int, filters: bool = True) -> bytes | None:
    """A file as `commit` holds it, as git would check it out.
    Its line ends are as the repository's settings and attributes turn them (`cat-file
    --filters`), no filter driver of the repository's run (`_no_filters`): what a branch copy's
    file was made of, for a merge line by line (`copies.Copy.started_from`). `filters` False: as
    stored, nothing turned (`cat-file blob`). None where it is not there, is over `most` bytes
    (asked before it is read), or git does not say. Refused as `repository`."""
    git, _folder = core.repository(project)
    code, out, _said = core._in(
        project,
        git,
        *core.UNASKED,
        "cat-file",
        "-s",
        f"{commit}:{path}",
        seconds=core.SHORT_SECONDS,
        **core.UNASKED_ENV,
    )
    if code != 0 or not out.strip().isdigit() or int(out) > most:
        return None
    code, out, _said = core._in(
        project,
        git,
        *core.UNASKED,
        "cat-file",
        "--filters" if filters else "blob",
        f"{commit}:{path}",
        seconds=core.SHORT_SECONDS,
        **core.UNASKED_ENV,
        **(core._no_filters(project, git, core.SHORT_SECONDS) if filters else {}),
    )
    return out if code == 0 and len(out) <= most else None


@core._chained
def paths_at(project: Path, commit: str) -> list[str]:
    """Every path `commit` holds, as git spells it. Refused where git does not say."""
    git, _folder = core.repository(project)
    asks = ("ls-tree", "-r", "--full-tree", "--name-only", "-z", commit)
    return core._listed(core._said_or_refused(project, git, None, *asks))


def merge_branch(
    project: Path,
    tip: str,
    message: str,
    no_hooks: Path,
    into: str,
    start: str | None = None,
) -> str:
    """Bring a branch's commit `tip` - the one `branch_look` looked at and its scans read - into
    the project's branch as ONE commit (`merge --squash <tip>`, then a commit as KOLONİ of the
    squash's own paths alone - what the user stages meanwhile stays out of it): what the
    agents left, not how they got there - a secret committed and taken out, a file made and
    deleted, stay out of the user's history. No hook, filter, signing, link, submodule update or
    autostash of the repository's. Returns the commit's id - "" where the squash brought nothing
    new (the branch already held all of it): no commit is made, and HEAD is not the merge's.
    shortcut: with filters off a file Git LFS keeps comes in as its pointer text; turn the
    filters on for LFS paths alone if an LFS project is put on a branch.

    Looked at again first, as `branch_look` does, and Refused, with why, with nothing changed:
    the project is not on `into` (the branch the card named), or - `start` - no longer holds
    that commit; something is staged (it would go into the commit); a file git would write over
    unasked (`_in_the_way`), or one it is told to assume unchanged (`_assumed`). Where git stops
    half way on a conflict met since, or the commit fails, what it wrote stays for the user, and the
    refusal says so (`HALF_SAID`: the next look's "half" holds every merge until they settle it) -
    nothing is reset by KOLONİ: what the user staged meanwhile is theirs. A squash that changed
    nothing leaves nothing (its SQUASH_MSG).
    shortcut: a file the user makes in the milliseconds between that look and git's write is
    still written over (git takes an untracked one for its own); hold the files if ever seen."""
    git, folder, now = core._on_a_branch(project)
    if now != into:
        raise core.Refused(f"the project is on {now} now, not {into}: look at the card again")
    if start and core._in(project, git, "merge-base", "--is-ancestor", start, "HEAD")[0] != 0:
        raise core.Refused(
            f"{now} no longer holds the commit {start[:10]} the branch was made from"
        )
    if core._in(project, git, "diff", "--cached", "--quiet", "--no-ext-diff")[0] != 0:
        raise core.Refused("changes are staged in the project: commit or unstage them first")
    ref = tip
    if marked := core._assumed(project, git, ref):
        raise core.Refused(core.ASSUMED.format(files=", ".join(marked[:5])))
    touched = core._touched(project, git, ref)
    if way := sorted(core._in_the_way(project, git, touched)):
        raise core.Refused(core.WRITTEN_OVER.format(files=", ".join(way[:5])))
    off = core._no_filters(project, git, core.SHORT_SECONDS, merges=True)
    no_hooks.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="no-hooks-", dir=no_hooks) as empty:
        own = (
            "-c",
            f"core.hooksPath={empty}",
            "-c",
            "commit.gpgsign=false",
            "-c",
            "core.symlinks=false",
            "-c",
            "submodule.recurse=false",
            "-c",
            "merge.autoStash=false",
            "-c",
            "rebase.autoStash=false",
        )
        code, out, said = core._in(
            project,
            git,
            *core.UNASKED,
            *own,
            "merge",
            "--squash",
            ref,
            seconds=core.COMMIT_SECONDS,
            **core.UNASKED_ENV,
            **core.KOLONI_ID,  # (git asks for a committer: no fast-forward)
            **off,
        )
        if code != 0:
            # (Said as it is: git may have refused before writing anything. A squash that stopped
            # half way on a clash met since stays for the user, as 0.1.13's did.)
            wrote = (folder / "SQUASH_MSG").exists() or core._in(
                project, git, "diff", "--cached", "--quiet", "--no-ext-diff"
            )[0] != 0
            raise core.Refused(
                f"git merge --squash failed{core.HALF_SAID if wrote else ''}: "
                f"{core._text(out, said)[-core.TAIL :]}"
            )
        # The squash's own paths alone, as git names them (raw bytes, NUL-ended): what the user
        # stages meanwhile stays out of KOLONİ's commit.
        try:
            code, staged, said = core._in(
                project, git, *core.UNASKED, "diff", "--cached", "--name-only", "-z", "--no-renames"
            )
        except core.Refused as exc:  # (the squash is staged: said so)
            raise core.Refused(f"git diff failed{core.HALF_SAID}: {exc}") from None
        if code == 0 and not staged:  # (nothing came in: KOLONİ's own note of it goes)
            with contextlib.suppress(OSError):
                (folder / "SQUASH_MSG").unlink()
            return ""
        if code == 0:
            # (The message from a file, as `open_pr`'s body: on Windows' command line one of
            # 16,000 `"` was too long - after the squash was staged. Whatever fails from here on
            # leaves that squash: said so.)
            try:
                # (a file held open meanwhile on Windows: a commit that went is no failure)
                with tempfile.TemporaryDirectory(
                    prefix="message-", dir=no_hooks, ignore_cleanup_errors=True
                ) as held:
                    written = Path(held) / "message"
                    written.write_bytes(message.encode("utf-8"))
                    code, out, said = core._fed(
                        project,
                        git,
                        staged,
                        *core.UNASKED,
                        *own,
                        "commit",
                        "-q",
                        "--no-verify",
                        f"--file={written}",
                        "--pathspec-from-file=-",
                        "--pathspec-file-nul",
                        seconds=core.COMMIT_SECONDS,
                        **core.UNASKED_ENV,
                        **core.KOLONI_ID,
                        **off,
                        GIT_LITERAL_PATHSPECS="1",
                    )
            except (core.Refused, OSError) as exc:
                raise core.Refused(f"git commit failed{core.HALF_SAID}: {exc}") from None
        if code != 0:
            raise core.Refused(
                f"git commit failed{core.HALF_SAID}: {core._text(out, said)[-core.TAIL :]}"
            )
    _code, out, _said = core._in(project, git, "rev-parse", "HEAD")
    return out.decode("ascii", "replace").strip()


def branch_tip(project: Path, branch: str) -> tuple[str | None, bool]:
    """The commit `branch` is at now, and whether git said: (None, True) only where git says it
    is not there (`rev-parse --verify -q`: exit 1, nothing written) - any other failure is not
    knowing, never "absent"."""
    try:
        git, _folder = core.repository(project)
        code, out, said = core._in(
            project, git, "rev-parse", "--verify", "-q", f"refs/heads/{branch}"
        )
    except (core.Refused, OSError):
        return None, False
    if code == 0:
        return out.decode("ascii", "replace").strip(), True
    return None, code == 1 and not out.strip() and not said.strip()


def drop_branch(
    project: Path,
    tree: Path,
    branch: str,
    no_hooks: Path,
    force: bool = False,
    keep: bool = False,
    at: str | None = None,
    held: tuple[str, str] | None = None,
) -> None:
    """A branch's worktree folder is gone: git's record of it goes, and the branch - `at`: only
    while it is still at that commit, and `held`, another branch, at that one (`tip_with`: it holds
    this one's work), in one step (`update-ref`), and no other
    worktree has it checked out (it would stand on no branch); else only where
    it is merged, but for `force` (the user turned it down); never where the user said `keep`
    ("Keep this branch after merging"). Never a branch not KOLONİ's own
    (`BRANCH_PREFIX`), and git's record only once the folder is gone: its files are deleted by
    `copies.remove`, never by git, which would go through a link. No hook of the repository's
    runs (`no_hooks`: where an empty hooks folder is made, as `commit` makes one). Refused
    where git will not: a branch with work on it that is not merged stays."""
    if not branch.startswith(core.BRANCH_PREFIX):
        raise core.Refused(f"{branch} is not a branch KOLONİ made")
    git, _folder = core.repository(project)
    no_hooks.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="no-hooks-", dir=no_hooks) as empty:
        hooks = ("-c", f"core.hooksPath={empty}")
        if not os.path.lexists(tree):
            core._unlocked(project, git, hooks, tree)
            core._in(project, git, *hooks, "worktree", "remove", str(tree))  # (git's record only)
        if keep:
            return
        if at:  # (compare and delete: a commit made on it since keeps it)
            listed = core._said_or_refused(project, git, None, "worktree", "list", "--porcelain")
            own = os.path.normcase(os.path.realpath(tree))
            for one in core._worktrees(listed.decode("utf-8", "surrogateescape")):
                there = os.path.normcase(os.path.realpath(one["path"]))
                # (A record with no folder is no checkout: KOLONİ's own, its worktree gone by hand.)
                if one["branch"] == branch and there != own and os.path.lexists(there):
                    raise core.Refused(f"{branch} is checked out in {one['path']}")
            steps = [f"verify refs/heads/{held[0]}", held[1]] if held else []
            steps += [f"delete refs/heads/{branch}", at]
            code, out, said = core._fed(
                project, git, core._nul(steps), *hooks, "update-ref", "--stdin", "-z"
            )
        else:
            code, out, said = core._in(
                project, git, *hooks, "branch", "-D" if force else "-d", branch
            )
    if code != 0:
        raise core.Refused(f"git branch failed: {core._text(out, said)[-core.TAIL :]}")


def tip_with(project: Path, branch: str, sha: str | None) -> str | None:
    """The commit `branch` is at, where `sha` is in its history; None too where git does not say."""
    if not sha:
        return None
    try:
        git, _folder = core.repository(project)
        asked = ("rev-parse", "-q", "--verify", f"refs/heads/{branch}")
        tip = core._said_or_refused(project, git, None, *asked).decode("ascii", "replace").strip()
        core._said_or_refused(project, git, None, "merge-base", "--is-ancestor", sha, tip)
    except (core.Refused, OSError):
        return None
    return tip


# --- an agent puts a conflict together in the branch's worktree ------------------------------
# The user's branch is merged INTO the koloni branch, in its worktree - the user's own tree and
# branch are not touched - an agent resolves what clashed there, and the branch then merges as
# ever (`branch_look`, `merge_branch`). Nothing of it is left half way: what is not put together
# is undone there (`undo_merge_in`).
# shortcut: a merge driver the repository's own config names (`merge.<name>.driver`, picked by a
# .gitattributes) still runs in this merge, as in `merge_branch`'s squash; blank them as
# `_no_filters` blanks filters if a project with one is put on a branch.
MARKS = (b"<<<<<<< ", b">>>>>>> ")


NOT_OWN_TREE = (
    "its worktree's .git no longer leads to this project's git folder (the project moved, the "
    "worktree went, or a command changed it): KOLONİ runs no git there"
)


def _project_of(tree: Path) -> Path | None:
    """The project whose branch's worktree `tree` is: as KOLONİ's record has it (`vouch`), or by
    where KOLONİ makes one - `<project>/.koloni/worktrees/<runtime>/<name>/tree`
    (`workspace.copies.make_branch`); None for a folder anywhere else."""
    if (vouched := core._VOUCHED.get(core._key(tree))) is not None:
        return vouched
    up = tree.parents
    named = [one.name.casefold() for one in up[2:4]] if len(up) > 4 else []
    return up[4] if named == ["worktrees", ".koloni"] else None


def _line_of(path: Path, most: int = 4096) -> str:
    """A pointer file's one line, read as git reads it, whole: only its line end dropped; OSError
    for one longer than `most` bytes or with a space around it - another path to git."""
    with open(path, "rb") as pointer:
        raw = pointer.read(most + 1)
    said = raw.decode("utf-8", "surrogateescape").rstrip("\r\n")
    if len(raw) > most or said != said.strip():
        raise OSError
    return said


def _own_tree(tree: Path) -> Path:
    """The git folder of the worktree `tree`, where its `.git` is as `git worktree add` made it:
    a file, no link, whose `gitdir:` leads into `worktrees/` of its project's own git folder -
    never a network share or a device, which is not looked at - and where that folder's `gitdir`
    leads back to `tree/.git` and its `commondir` to the project's git folder. Refused otherwise:
    an agent's script that names nothing git-ish can rewrite `.git` to lead to a git folder of
    its own, whose settings name a program (a partial clone's upload-pack) that a git of
    KOLONİ's there would run - on this machine, outside the command gate.
    Every git KOLONİ starts in such a worktree is told this folder (`_pinned`)."""
    git = core.find()
    if git is None:
        raise core.Refused(core.NOT_FOUND)
    project = core._project_of(tree)
    try:
        if project is None or not stat.S_ISREG(os.lstat(tree / ".git").st_mode):
            raise OSError
        line = core._line_of(tree / ".git")
        said = line[8:]
        if not line.startswith("gitdir: ") or said != said.strip() or far_or_device(said):
            raise OSError
        common = core._said_or_refused(project, git, None, "rev-parse", "--git-common-dir")
        common_dir = Path(project, common.decode("utf-8", "surrogateescape").strip())
        admin = Path(os.path.realpath(tree / said))
        if not os.path.samefile(admin.parent, common_dir / "worktrees"):
            raise OSError
        # (In the project's git folder now: git's own files, never an agent's.)
        back, common_said = core._line_of(admin / "gitdir"), core._line_of(admin / "commondir")
        if not (
            os.path.samefile(admin / back, tree / ".git")
            and os.path.samefile(admin / common_said, common_dir)
        ):
            raise OSError
    except (OSError, ValueError):
        raise core.Refused(core.NOT_OWN_TREE) from None
    return admin


def _on(tree: Path, branch: str) -> str:
    """git, where the worktree `tree` is on `branch`; Refused otherwise (an agent's switch), and
    where its `.git` is not as KOLONİ made it (`_own_tree`)."""
    core._admin(tree)  # (its sentence first; every git in it is told that folder: `_pinned`)
    git = core.find()
    if git is None:
        raise core.Refused(core.NOT_FOUND)
    code, out, _said = core._in(tree, git, "symbolic-ref", "-q", "--short", "HEAD")
    if code != 0 or out.decode("utf-8", "replace").strip() != branch:
        raise core.Refused(f"its worktree is no longer on {branch}")
    return git


def _head(tree: Path, git: str, ref: str = "HEAD") -> str | None:
    """The id of the commit `ref` names in a worktree; None where there is none."""
    code, out, _said = core._in(tree, git, "rev-parse", "--verify", "-q", f"{ref}^{{commit}}")
    return out.decode("ascii", "replace").strip() if code == 0 else None


def _unmerged(tree: Path, git: str) -> list[str]:
    """The files a worktree has left unmerged (in conflict), sorted."""
    out = core._in(
        tree,
        git,
        *core.UNASKED,
        "ls-files",
        "-u",
        "-z",
        seconds=core.SHORT_SECONDS,
        **core.UNASKED_ENV,
    )[1]
    return sorted(
        {
            entry.split(b"\t", 1)[1].decode("utf-8", "replace")
            for entry in out.split(b"\0")
            if b"\t" in entry
        }
    )


@core._chained
def merge_in(tree: Path, branch: str, into: str, no_hooks: Path) -> tuple[str, str, list[str]]:
    """Merge the user's branch `into` - its commit now - into `branch`'s worktree `tree`, as
    KOLONİ: no hook, filter, signing, link or autostash of the repository's. Returns the
    worktree's commit before it (what `undo_merge_in` goes back to), the user's commit merged,
    and the files left conflicting there - none where git merged cleanly and committed.
    Refused, with nothing left half way, where the worktree is not on `branch`, there is no branch
    `into` any more, the worktree holds changes not committed (a file held back), git would not
    merge, or a clash has no text lines git marks (deleted on one side, or not text)."""
    git = core._on(tree, branch)
    sha, before = core._head(tree, git, f"refs/heads/{into}"), core._head(tree, git)
    if sha is None or before is None:
        raise core.Refused(f"there is no branch {into} any more")
    off = core._no_filters(tree, git, core.SHORT_SECONDS, merges=True)
    # (An undo is `reset --hard`: not over a change the line left uncommitted - a file held back.)
    code, out, said = core._in(
        tree,
        git,
        *core.UNASKED,
        "status",
        "--porcelain",
        "--untracked-files=no",
        "--ignore-submodules=dirty",  # (`gitlinks`: `reset --hard` leaves what is in one)
        seconds=core.SHORT_SECONDS,
        **core.UNASKED_ENV,
        **off,
    )
    if code != 0:
        raise core.Refused(
            f"git status failed in the branch's worktree: {core._text(out, said)[-core.TAIL :]}"
        )
    if out.strip():
        raise core.NotCommitted(
            "the branch holds changes not committed (a file held back): resolve it yourself"
        )
    no_hooks.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="no-hooks-", dir=no_hooks) as empty:
        own = (
            "-c",
            f"core.hooksPath={empty}",
            "-c",
            "commit.gpgsign=false",
            "-c",
            "core.symlinks=false",
            "-c",
            "submodule.recurse=false",
            "-c",
            "merge.autoStash=false",
            *core.KEEP_REFLOG,
        )
        code, out, said = core._in(
            tree,
            git,
            *core.UNASKED,
            *own,
            "merge",
            "--no-ff",
            "--no-edit",
            "--no-verify",
            "-m",
            f"Merge {into} into {branch}",
            sha,
            seconds=core.COMMIT_SECONDS,
            **core.UNASKED_ENV,
            **core.KOLONI_ID,
            **off,
        )
    if code == 0:
        return before, sha, []
    left = core._unmerged(tree, git)
    if not left:
        core.undo_merge_in(tree, branch, before, no_hooks)
        raise core.Refused(f"git merge failed: {core._text(out, said)[-core.TAIL :]}")
    # A clash git marks no lines of - a file changed on one side and deleted on the other, one that
    # is no text - leaves one side whole, with nothing `resolved` could tell from a choice: not
    # an agent's.
    if unmarked := [path for path in left if not core._marked(tree / path)]:
        core.undo_merge_in(tree, branch, before, no_hooks)
        raise core.Refused(
            f"{', '.join(unmarked[:5])} clashes in no text lines (deleted on one side, "
            "or not text): resolve it yourself"
        )
    return before, sha, left


def _marked(place: Path) -> bool:
    """Whether a file holds a line git marks a conflict with; False where it cannot be read."""
    try:
        return any(line.startswith(core.MARKS) for line in place.read_bytes().splitlines())
    except OSError:
        return False


@core._chained
def resolved(tree: Path, branch: str, before: str, sha: str, paths: Iterable[str]) -> str | None:
    """Why the merge `merge_in` began in a worktree is not put together - None where it is: it
    is committed, holds the user's commit `sha`, and none of `paths` (the files that clashed)
    holds git's conflict marks at that commit. Fails closed: one that cannot be read there
    counts as marked; one deleted there does not."""
    git = core._on(tree, branch)
    head = core._head(tree, git)
    if core._head(tree, git, "MERGE_HEAD") or core._unmerged(tree, git) or head in (None, before):
        return "the merge was not committed"
    if core._in(tree, git, "merge-base", "--is-ancestor", sha, "HEAD")[0] != 0:
        return "the branch does not hold your branch's commit"
    marked = []
    for path in paths:
        code, out, _said = core._in(
            tree,
            git,
            *core.UNASKED,
            "cat-file",
            "blob",
            f"HEAD:{path}",
            seconds=core.SHORT_SECONDS,
            **core.UNASKED_ENV,
        )
        if (
            code == 0
            and any(line.startswith(core.MARKS) for line in out.splitlines())
            or (code != 0 and core._in(tree, git, "cat-file", "-e", f"HEAD:{path}")[0] == 0)
        ):
            marked.append(path)
    return f"{', '.join(marked[:5])} still holds git's conflict marks" if marked else None


@core._chained
def undo_merge_in(tree: Path, branch: str, before: str, no_hooks: Path) -> None:
    """Back to `before` in a branch's worktree: a merge under way there is undone, and what was
    committed since - the agents' work before it is on `before`. In KOLONİ's worktree alone, no
    hook or filter of the repository's. Refused where the worktree is not on `branch`."""
    git = core._on(tree, branch)
    off = core._no_filters(tree, git, core.SHORT_SECONDS)
    no_hooks.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="no-hooks-", dir=no_hooks) as empty:
        code, out, said = core._in(
            tree,
            git,
            *core.UNASKED,
            "-c",
            f"core.hooksPath={empty}",
            "-c",
            "core.symlinks=false",
            "-c",
            "submodule.recurse=false",
            "reset",
            "-q",
            "--hard",
            before,
            seconds=core.COMMIT_SECONDS,
            **core.UNASKED_ENV,
            **off,
        )
    if code != 0:
        raise core.Refused(f"git reset failed: {core._text(out, said)[-core.TAIL :]}")
