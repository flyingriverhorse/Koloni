"""Links a folder's tree carries, for Full auto's judge (`RiskJudgeMixin._risk_judging`).

The decision is keyed on the TREE, not on a command's words: `tracked_away` - the links git tracks
in the folder (index entries of mode 120000) that are links on the disk and lead out of the
project, onto a secret's path in it or onto one asked about by its name. Where there is one, a line
that would run unjudged (a plain read, ordinary work, a narrow rule's) is judged, told the list;
where there is none, nothing changes. `leads_away` only adds the judge a line where a path the
command names lands - a miss costs the judge a line, never a card - and is the best-effort look
where no git says what the tree holds."""

import glob
import hashlib
import itertools
import os
import re
import shlex
import sys
import time
from pathlib import Path
from typing import NamedTuple

from app import git
from app.shell import read_edges
from app.shell.commands import _harm, _joined_words, _read_spellings, standing_asked
from app.workspace import far_or_device, secret_in_project

# Tracked links followed at most, and for how long: past either the tree fails closed - it counts
# as one with links that lead away, none followed.
MOST_TRACKED = 512
FOLLOW_SECONDS = 2.0
# What the judge is shown of the list - its first links, each name and place cut - and of a lead:
# both together stay under the command's own limit (`risk_judge.MOST_COMMAND_CHARS`), which
# `LEADS_UNASKED` holds them to.
MOST_SHOWN = 10
SHOWN_CHARS = 200
LEAD_CHARS = 1000
LISTED = "git tracks these links in this folder, and they lead away: "
# A line's candidate paths `leads_away` looks at, at most (each spelling of a word, its pieces).
MOST_NAMED = 256
# Past this many characters a path is not looked at on Windows: where long paths are off, Python's
# own look at it fails (MAX_PATH, 260 with the drive and the end) while git and the shells read it.
_WIN_LONGEST = 247


class Tree(NamedTuple):
    """`tracked_away`'s fact: `said` the judge's list ("" none leads away), `digest` of all of it
    ("" none), `follow` False where a path must not be followed here (a link to a share or a
    device - a look would dial it -, or links not all looked at)."""

    said: str
    digest: str
    follow: bool = True


# (folder, project) -> (the index's stamp, what `_listed` found by it)
_KNOWN: dict[tuple[str, str], tuple[tuple, list[str] | str | None]] = {}


def tracked_away(root: Path, project: Path | None = None) -> Tree | None:
    """Which links git tracks in `root` (a project, or a working copy with its own index - a link
    into the `project` it is made from counts as inside) lead away; None where no git says what the
    tree holds: no `.git` here or above, git not found, or it tracks nothing here. The tracked
    paths are kept by the index's stamp (`_stamp`: a commit, a checkout, a `git add` rewrite it);
    each is looked at on the disk at every call - a link git tracks but the checkout wrote as a
    plain file (`core.symlinks=false`) is none. A link made on this machine and not added is not
    looked at (making one by a command is a card). Fails closed - one entry that says so - where
    git fails (kept by the stamp too), past MOST_TRACKED links or FOLLOW_SECONDS. Blocking: git
    once a stamp, the disk at each call where it tracks links.
    shortcut: a submodule's links are listed (`--recurse-submodules`) but kept by the top index's
    stamp alone, and a repository inside the folder that is no submodule is not looked at; key on
    their indexes too if that is met."""
    stamp = _stamp(root)
    if stamp is None:
        return None
    key = (str(root), str(project))
    known = _KNOWN.get(key)
    if known is None or known[0] != stamp:
        if len(_KNOWN) > 256:  # (copies come and go)
            _KNOWN.clear()
        known = _KNOWN[key] = (stamp, _listed(root))
    paths = known[1]
    if paths is None:
        return None
    if isinstance(paths, str):
        return closed(paths)
    if len(paths) > MOST_TRACKED:
        return closed(f"git tracks more than {MOST_TRACKED} links here: none followed")
    return _followed(root, project, paths)


def closed(why: str) -> Tree:
    return Tree(LISTED + why, hashlib.sha256(why.encode()).hexdigest(), follow=False)


def _stamp(root: Path) -> tuple | None:
    """The index git keeps for `root` - its path, size, times, file id and closing checksum -;
    None where no `.git` stands here or above. Read without git: a `.git` folder's `index`, or
    the one a `.git` file (a worktree's, a submodule's) names."""
    for folder in (root, *root.parents):
        dot = folder / ".git"
        if os.path.isdir(dot):
            index = dot / "index"
        elif os.path.isfile(dot):
            with open(dot, "rb") as said:
                line = said.read(4096).decode("utf-8", "replace").strip()
            index = (folder / line.removeprefix("gitdir:").strip()) / "index"
        else:
            continue
        try:
            seen = os.stat(index)
            with open(index, "rb") as read:
                read.seek(max(seen.st_size - 20, 0))
                end = read.read(20)
        except OSError:  # (no index yet: nothing added)
            return (str(index),)
        return (str(index), seen.st_size, seen.st_mtime_ns, seen.st_ino, end)
    return None


def _listed(root: Path) -> list[str] | str | None:
    """The paths of the links git tracks in `root` (`ls-files -s`, mode 120000), each once, as
    they are spelt (a name not UTF-8 too: `git._listed`); None where git is not found or tracks
    nothing here; why, where git did not answer. A submodule's too, where this git lists them
    (`--recurse-submodules` with `-s`: else the top's alone)."""
    failed = "git could not list the links it tracks here: none followed"
    try:
        found, until = git._looking(root, above=True)
        for more in (("--recurse-submodules",), ()):
            code, out, _said = git._in(
                root,
                found,
                *git.UNASKED,
                *("ls-files", "-s", "-z", *more),
                seconds=git._left(until),
                **git.UNASKED_ENV,
            )
            if code == 0:
                break
        else:
            return failed
    except git.Refused as exc:
        return None if str(exc) == git.NOT_FOUND else failed
    entries = [entry for entry in git._listed(out) if "\t" in entry]
    if not entries:
        return None
    return list(
        dict.fromkeys(entry.split("\t", 1)[1] for entry in entries if entry.startswith("120000 "))
    )


def _followed(root: Path, project: Path | None, paths: list[str]) -> Tree:
    """Of the tracked `paths`, those that are links on the disk and lead away (`_away`), as the
    judge's list. A link whose target is a share or a device is listed unfollowed, and then no
    link is followed (a chain through it would dial it)."""
    tops = [root.resolve(), *([project.resolve()] if project else [])]
    # (one too long to look at on Windows fails closed: listed as leading away)
    long = [f"`{path}` is too long a path to look at" for path in paths if _too_long(root / path)]
    if long:
        return _tree(long, follow=False)
    links = [(path, root / path) for path in paths if _is_link(root / path)]
    targets = [(path, _target(at)) for path, at in links]
    far = [
        f"`{path}` leads to {target}, a share or a device"
        for path, target in targets
        if far_or_device(target)
    ]
    if far:
        return _tree(far, follow=False)
    until = time.monotonic() + FOLLOW_SECONDS
    away = []
    for path, at in links:
        if time.monotonic() > until:
            return closed(f"not all of its {len(links)} links followed in time")
        try:
            where = _away(at.resolve(), tops)
        except (OSError, ValueError, RuntimeError):  # (a loop of links, a name too long)
            where = "where it cannot be followed to its end"
        if where:
            away.append(f"`{path}` leads {where}")
    return _tree(away)


def _tree(away: list[str], follow: bool = True) -> Tree:
    if not away:
        return Tree("", "")
    shown = [one if len(one) <= SHOWN_CHARS else f"{one[:SHOWN_CHARS]} …cut" for one in away]
    more = len(shown) - MOST_SHOWN
    said = "; ".join(shown[:MOST_SHOWN]) + (f"; and {more} more" if more > 0 else "")
    return Tree(LISTED + said, hashlib.sha256("\n".join(away).encode()).hexdigest(), follow)


def _too_long(path: Path) -> bool:
    return sys.platform == "win32" and len(str(path)) > _WIN_LONGEST


def _is_link(path: Path) -> bool:
    try:
        return os.path.islink(path) or os.path.isjunction(path)
    except (OSError, ValueError):
        return False


def _target(path: Path) -> str:
    """Where a link says it leads, as written; a junction's (`\\\\?\\C:\\x`) as its drive's path."""
    try:
        said = os.readlink(path)
    except (OSError, ValueError):
        return ""
    return said[4:] if re.match(r"\\\\\?\\[A-Za-z]:", said) else said


def _away(real: Path, tops: list[Path]) -> str:
    """Where a path, followed to its end (`real`), lands away from `tops` - out of them, on a
    secret's path or on one a line naming it is asked about (`.koloni`: `_harm`) -, "" where not."""
    top = next((top for top in tops if real.is_relative_to(top)), None)
    if top is None:
        return f"out of the project, to {real}"
    rel = real.relative_to(top).as_posix()
    if secret_in_project(rel):
        return f"to {rel}, a secret's path"
    named = f"cat {shlex.quote(rel)}"
    asked = rel != "." and (_harm(named) or standing_asked(named, False))
    return f"to {rel}, a path asked about by its name" if asked else ""


def leads_away(command: str, root: Path, cwd: str = ".", project: Path | None = None) -> str:
    """Where a path the line names really lands, for the judge: each word but its first, each way
    a shell may read it (`_names_in`), named inside `root` (or the `project` a copy is made from)
    and followed through links to a place away (`_away`) - "<path> leads out of the project, to
    …"; "" where none is found. A path its words put outside, a share or a device is the words'
    business: not looked at; a glob's part from its first wildcard is not either. It informs
    only - in a tree with tracked links that lead away (`tracked_away`), and as the best-effort
    look where no git says what the tree holds -, so it never raises: a miss, past MOST_NAMED
    candidates too, is "". Blocking: a look at the disk."""
    try:
        tops = [root.resolve(), *([project.resolve()] if project else [])]
        here = (root / cwd).resolve()
        if not any(here.is_relative_to(top) for top in tops):
            return f"its folder {cwd} leads out of the project, to {here}"
        words = [
            word
            for word in dict.fromkeys(_joined_words(command.strip())[1:])
            if not any(map(far_or_device, _read_spellings(word)))
        ]
        pieces = dict.fromkeys(
            piece
            for word in words
            for name in _names_in(word)
            for piece in (name, *re.split(r"[=:,]", name))
            if piece and not far_or_device(piece)
        )
        for piece in itertools.islice(pieces, MOST_NAMED):
            if where := _lands(here, piece, tops):
                lead = f"{piece} leads {where}"
                return lead if len(lead) <= LEAD_CHARS else f"{lead[:LEAD_CHARS]} …cut"
    except Exception:  # noqa: BLE001  (it only informs: never a card of its own)
        return ""
    return ""


def _lands(here: Path, piece: str, tops: list[Path]) -> str:
    """Where a named path lands away through a link (`_away`), up to its first wildcard part; ""
    where it is outside by its words, no link moves it or it cannot be looked at."""
    parts = itertools.takewhile(lambda part: not glob.has_magic(part), Path(piece).parts)
    path = here.joinpath(*parts)
    try:
        lexical = Path(os.path.normpath(path))
        if not any(lexical.is_relative_to(top) for top in tops):
            return ""
        real = path.resolve()
        # (a name as it is written is the words' business: the gate reads those)
        return "" if os.path.normcase(real) == os.path.normcase(lexical) else _away(real, tops)
    except (OSError, ValueError, RuntimeError):  # (a NUL, a loop of links, a name too long)
        return ""


def _names_in(word: str) -> list[str]:
    """What a read's word may name: the word, unquoted - each spelling (`_read_spellings`) - and,
    for an option, its value (`-Path:x`, `--file=x`) and a short option's tails (`-ifx`: a
    bundle). More candidates cost little: one that is no file lands inside."""
    return [name for spelt in _read_spellings(word) for name in _option_names(spelt)]


def _option_names(word: str) -> list[str]:
    """What a word may name: itself (`-out/x` past `--` is a file), an option's value after `=` /
    `:` and a short one's tails (`read_edges.tails`)."""
    if not word.startswith("-"):
        return [word]
    value = re.split(r"[=:]", word, maxsplit=1)
    return [word, *value[1:], *read_edges.tails(word)]
