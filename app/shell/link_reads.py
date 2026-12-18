"""Where a command's paths really land (`leads_away`): followed through links and junctions as
`read_file` follows them, each way a shell may read its words - for Full auto's judge
(`RiskJudgeMixin._risk_judging`): a read plain by its words, ordinary work or a ruled line whose
path a link leads out of the project, onto a secret or into `.koloni`, is judged, and told so."""

import glob
import itertools
import os
import re
import shlex
import sys
from pathlib import Path

from app.shell import read_edges
from app.shell.commands import _harm, _joined_words, _read_spellings, standing_asked
from app.workspace import far_or_device, secret_in_project

# What a line's paths are followed for, at most: past it the line is judged unfollowed. Candidates
# are counted, not words - each spelling of a word, its whole and its pieces at `= : ,`, an
# option's value and a short option's tails (`_names_in`): a long line of plain names trips it
# sooner than 256 words, failing closed.
MOST_NAMED = 256
MOST_MATCHED = 256
# Past this many characters a joined path is not looked at on Windows: where long paths are off,
# Python's own look at it fails (MAX_PATH, 260 with the drive and the end) while the shells read it.
_WIN_LONGEST = 247


def leads_away(command: str, root: Path, cwd: str = ".", project: Path | None = None) -> str:
    """Why a line's paths do not land where their words say: each path it names (every word but
    its first, each way a shell may read it - `_names_in` -, a glob's matches), named inside the
    folder it runs for - `root`, or the `project` a working copy of it is made from (a copy's
    linked `.venv`, `node_modules`) - and followed through links and junctions as `read_file`
    follows them (a `..` after a link as sh takes it, after the link: `_named_paths`), must end
    inside it, on no secret path and on nothing a line naming it is asked about (`.koloni`:
    `_harm`); "" when so. Else one line, the judge's to read (`RiskJudgeMixin._risk_judging`): a
    link in the project that leads out of it (planted, or a repository's symlink), onto its
    `.ssh` or into `.koloni`. A read plain by its words (`only_reads`) with a reason is no plain
    read. A path its words already put outside, a share or a device is the words' business (the
    gate reads those): not looked at. A name that is no file reads nothing: passed. A line naming
    more than it is worth following (MOST_NAMED candidates, a glob over MOST_MATCHED, a path too
    long to look at on Windows): said so. `cwd`: where in `root` it runs.
    shortcut: the paths are followed when the line is judged - a link made between this and
    the run needs a second process at work at the same time; follow again at the run if that
    is met. shortcut: a hard link to a secret file is one file of two names, which `resolve()`
    does not see (as for `read_file`); compare file ids if that is met. Blocking: a look at the
    disk, off the event loop."""
    try:
        tops = [root.resolve(), *([project.resolve()] if project else [])]
        here = (root / cwd).resolve()
    except (OSError, ValueError, RuntimeError):  # (a NUL in `cwd`: no folder to follow from)
        return f"its folder {cwd} cannot be followed"
    if not any(here.is_relative_to(top) for top in tops):
        return f"its folder {cwd} leads out of the project, to {here}"
    line = command.strip()
    # (a word that names a share or a device in any spelling is the words' business: none of its
    # spellings is looked up - sh's reading of `\\.\C:\x`, `.C:x`, would be a name here)
    words = [
        word
        for word in dict.fromkeys(w for sh in (False, True) for w in _joined_words(line, sh)[1:])
        if not any(map(far_or_device, _read_spellings(word)))
    ]
    pieces = list(
        dict.fromkeys(
            piece
            for word in words
            for name in _names_in(word)
            for piece in (name, *re.split(r"[=:,]", name))
            if piece
        )
    )
    if len(pieces) > MOST_NAMED:
        return f"it names more than {MOST_NAMED} candidate paths, not followed through links"
    for piece in pieces:
        if far_or_device(piece) or not _named_inside(here, piece, tops):
            continue
        found = _named_paths(here, piece)
        if found is None:
            return f"{piece} matches more than {MOST_MATCHED} paths, not followed through links"
        for one in found:
            if why := _lands_away(one, tops, piece):
                return why
    return ""


def _named_inside(here: Path, piece: str, tops: list[Path]) -> bool:
    """Whether a path is inside one of `tops` by its words (`..` taken as written)."""
    try:
        lexical = Path(os.path.normpath(here / piece))
    except ValueError:  # (a NUL: no path)
        return False
    return any(lexical.is_relative_to(top) for top in tops)


def _names_in(word: str) -> list[str]:
    """What a read's word may name: the word, unquoted - each spelling (`_read_spellings`) - and,
    for an option, its value (`-Path:x`, `--file=x`) and a short option's tails (`-ifx`: a
    bundle). More candidates cost nothing: one that is no file passes."""
    return [name for spelt in _read_spellings(word) for name in _option_names(spelt)]


def _option_names(word: str) -> list[str]:
    """What a word may name: itself (`-out/x` past `--` is a file), an option's value after `=` /
    `:` and a short one's tails (`read_edges.tails`)."""
    if not word.startswith("-"):
        return [word]
    value = re.split(r"[=:]", word, maxsplit=1)
    return [word, *value[1:], *read_edges.tails(word)]


def _named_paths(here: Path, piece: str) -> list[Path] | None:
    """What a word of a read names in `here`: its glob's matches, or the path where something
    is there (a dangling link too) - with a `..` both as the words put it (Windows' own look:
    PowerShell, cmd) and after the link before it is followed (sh, Git Bash too: `sub/out/..`
    is the parent of where `sub/out` leads); None: a glob over MOST_MATCHED."""
    if glob.has_magic(piece):
        matched = list(itertools.islice(glob.iglob(str(here / piece)), MOST_MATCHED + 1))
        return None if len(matched) > MOST_MATCHED else [Path(one) for one in matched]
    path = here / piece
    ways = [path, _walked(path)] if ".." in path.parts else [path]
    return [one for one in dict.fromkeys(ways) if _there(one)]


def _walked(path: Path) -> Path:
    """A path with each `..` taken after the links before it are followed, as sh takes it."""
    walked = Path(path.anchor)
    try:
        for part in path.parts[1:]:
            walked = walked.resolve().parent if part == ".." else walked / part
    except (OSError, ValueError, RuntimeError):  # (a loop of links: it reads nothing)
        return path
    return walked


def _there(path: Path) -> bool:
    """Whether something is at a path, a dangling link too - on Windows past `_WIN_LONGEST` looked
    at by its long-path spelling, which Python's own look needs where long paths are off."""
    spelt = str(path)
    if sys.platform == "win32" and len(spelt) > _WIN_LONGEST:
        spelt = "\\\\?\\" + os.path.normpath(spelt)
    return os.path.lexists(spelt)


def _lands_away(path: Path, tops: list[Path], piece: str) -> str:
    """Why a named path, followed through every link, does not end in one of `tops` on no
    secret path nor one a line naming it is asked about - "" where it does."""
    if sys.platform == "win32" and len(str(path)) > _WIN_LONGEST:  # (`_there`)
        return f"{piece} is too long a path to follow through links"
    try:
        real = path.resolve()
    except (OSError, ValueError, RuntimeError):  # (a loop of links, a name too long)
        return f"{piece} cannot be followed to its end"
    top = next((top for top in tops if real.is_relative_to(top)), None)
    if top is None:
        return f"{piece} leads out of the project, to {real}"
    rel = real.relative_to(top).as_posix()
    if secret_in_project(rel):
        return f"{piece} leads to {rel}, a secret's path"
    named = f"cat {shlex.quote(rel)}"
    asked = rel != "." and (_harm(named) or standing_asked(named, False))
    return f"{piece} leads to {rel}, a path asked about by its name" if asked else ""
