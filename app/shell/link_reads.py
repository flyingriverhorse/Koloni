"""Links a folder's tree carries, for Full auto's judge (`RiskJudgeMixin._risk_judging`).

The decision is keyed on the TREE, not on a command's words: `tracked_away` - the links git tracks
in the folder (index entries of mode 120000) that are links on the disk and lead out of the
project, onto a secret's path in it, onto one asked about by its name, or up the tree. Where there
is one, a line that would run unjudged (a plain read, ordinary work, a narrow rule's) is judged,
told the list; where there is none, nothing changes. `leads_away` only adds the judge a line where
a path the command names lands - a miss costs the judge a line, never a card - and is the
best-effort look where no git says what the tree holds. Names and places are quoted as JSON
strings (`_q`): a link's name cannot read as another entry."""

import glob
import hashlib
import itertools
import json
import os
import re
import shlex
import sys
import time
from pathlib import Path, PurePosixPath
from typing import NamedTuple

from app import git
from app.shell import read_edges
from app.shell.commands import _harm, _read_spellings, standing_asked
from app.shell.quoting import _joined_words
from app.workspace import SECRET_FOLDERS, SECRET_PAIRS, far_or_device, secret_in_project

# Tracked links followed at most, and for how long: past either the rest are listed by what they
# say (`os.readlink`) as not looked at - the tree counts as one with links that lead away.
MOST_TRACKED = 512
FOLLOW_SECONDS = 2.0
# What the judge is shown of the list - its first links, each name and place cut, then how many
# more - and of a lead: both together stay under the command's own limit
# (`risk_judge.SHORT_CHARS`), past which the judge is shown them cut (`look_facts`).
MOST_SHOWN = 10
SHOWN_CHARS = 200
LEAD_CHARS = 1000
LISTED = "git tracks these links in this folder, and they lead away: "
# A line's candidate paths looked at, at most (each spelling of a word, its pieces): more than an
# ordinary line of 16,000 characters has (`command_facts.MOST_LIMITED`; measured: source code 889
# in 0.13 s, a script of 4,100 characters 564 in 0.09 s, made-up words of three letters 3,975 in
# 0.5 s) - 256 refused a script handed to `python -` for the words in it (K305).
MOST_NAMED = 4096
# Past this many characters a path is not looked at on Windows: where long paths are off, Python's
# own look at it fails (MAX_PATH, 260 with the drive and the end) while git and the shells read it.
_WIN_LONGEST = 247
# A failure of git's to list them is asked again after this long, the index as it was.
RETRY_SECONDS = 60.0
# Folders whose files are secrets by the pair they make (`.git/config`) or by being in one (`.ssh`):
# a link landing in one is read through by a name no secret's (`g/config`, `g/../config`).
_SECRET_HOMES = frozenset({pair[0] for pair in SECRET_PAIRS} | SECRET_FOLDERS)


class Tree(NamedTuple):
    """`tracked_away`'s fact: `said` the judge's list ("" none leads away), `digest` of all of it
    ("" none), `follow` False where a path must not be followed here (a link to a share or a
    device: a look would dial it)."""

    said: str
    digest: str
    follow: bool = True


class _Known(NamedTuple):
    stamp: tuple  # (the index's, and each submodule's: `_stamps`)
    links: list[str] | str | None  # (`_listed`)
    subs: list[str]
    when: float


# (folder, project) -> what `_listed` found by the index's stamp; (a link's path, its own lstat,
# the tops) -> what it says and where it lands (`_looked`)
_KNOWN: dict[tuple[str, str], _Known] = {}
_LOOKED: dict[tuple, str] = {}


def _q(text: object) -> str:
    return json.dumps(str(text), ensure_ascii=False)


def tracked_away(root: Path, project: Path | None = None) -> Tree | None:
    """Which links git tracks in `root` (a project, or a working copy with its own index - a link
    into the `project` it is made from counts as inside) lead away; None where no git says what the
    tree holds: no `.git` here or above, git not found, git answering that there is no repository
    here (or none of the user's: `safe.directory`), or it tracks nothing here. The tracked paths
    are kept by the stamps of the index and of each submodule's (`_stamps`: a commit, a checkout,
    a `git add`, a submodule set up rewrite one); each link is looked at on the disk at every call,
    what it found kept by the link's own lstat (`_looked`) - a link git tracks but the checkout
    wrote as a plain file (`core.symlinks=false`) is none. A link made on this machine and not
    added is not looked at (making one by a command is a card). Where git fails (a time-out, an
    error in a repository) it fails closed - one entry that says so -, asked again after
    RETRY_SECONDS. Blocking: git once a stamp, the disk at each call where it tracks links.
    shortcut: a repository inside the folder that is no submodule is not looked at; list its
    links too if that is met."""
    stamp = _stamp(root)
    if stamp is None:
        return None
    key = (str(root), str(project))
    known = _KNOWN.get(key)
    if (
        known is None
        or known.stamp != _stamps(root, stamp, known.subs)
        or isinstance(known.links, str)
        and time.monotonic() - known.when > RETRY_SECONDS
    ):
        if len(_KNOWN) > 256:  # (copies come and go)
            _KNOWN.clear()
        links, subs = _listed(root)
        known = _KNOWN[key] = _Known(_stamps(root, stamp, subs), links, subs, time.monotonic())
    if known.links is None:
        return None
    if isinstance(known.links, str):
        return closed(known.links)
    return _followed(root, project, known.links)


def closed(why: str) -> Tree:
    return Tree(LISTED + why, hashlib.sha256(why.encode()).hexdigest(), follow=False)


def _stamps(root: Path, stamp: tuple, subs: list[str]) -> tuple:
    """The index's stamp and each submodule's own (one set up later has an index of its own)."""
    return (stamp, *(_stamp(root / sub) for sub in subs))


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


def _listed(root: Path) -> tuple[list[str] | str | None, list[str]]:
    """The paths of the links git tracks in `root` (`ls-files -s`, mode 120000), each once, as
    they are spelt (a name not UTF-8 too: `git._listed`) - None where git is not found, says
    there is no repository here or tracks nothing here; why, where it failed -, and its
    submodules' paths (mode 160000). A submodule's links too, where this git lists them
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
            return failed, []
    except git.Refused as exc:
        # (only a time-out is a failure of a repository's: any other refusal says there is none)
        return (failed if str(exc).startswith("git did not") else None), []
    entries = [entry.split("\t", 1) for entry in git._listed(out) if "\t" in entry]
    if not entries:
        return None, []
    links = [path for mode, path in entries if mode.startswith("120000 ")]
    subs = [path for mode, path in entries if mode.startswith("160000 ")]
    return list(dict.fromkeys(links)), list(dict.fromkeys(subs))


def _followed(root: Path, project: Path | None, paths: list[str]) -> Tree:
    """Of the tracked `paths`, those that are links on the disk and lead away (`_looked`), as the
    judge's list, the most telling first (`_rank`: out of the project and onto a secret before
    the rest) and cut at MOST_SHOWN. Where one says it leads to a share or a device nothing is
    followed (a chain through it would dial it): each link is judged by what it says (`_says`),
    those that say a place away listed, shares first, none cut by count - a list too long is
    shown the judge cut (`risk_judge.look_facts`). Past MOST_TRACKED or FOLLOW_SECONDS the rest are
    listed by what they say. One too long to look at on Windows is listed as leading away."""
    tops = [root.resolve(), *([project.resolve()] if project else [])]
    away = [f"{_q(path)} is too long a path to look at" for path in paths if _too_long(root / path)]
    links = [(path, root / path) for path in paths if not _too_long(root / path)]
    links = [(path, at, seen) for path, at in links if (seen := _link_stat(at)) is not None]
    said = {path: _target(at) for path, at, _seen in links}  # (a link's own text: dials nothing)
    if any(map(far_or_device, said.values())):
        away += [
            f"{_q(path)} leads to {_q(text)}, a share or a device"
            for path, text in said.items()
            if far_or_device(text)
        ]
        away += [
            f"{_q(path)} says it leads {where}, not followed"
            for path, text in said.items()
            if not far_or_device(text) and (where := _says(path, text, tops))
        ]
        return _tree(sorted(away, key=_rank), follow=False, cut=False)
    until = time.monotonic() + FOLLOW_SECONDS
    for at_most, (path, at, seen) in enumerate(links):
        if at_most >= MOST_TRACKED or time.monotonic() > until:
            away += [
                f"{_q(one)} says it leads to {_q(said[one])}, not looked at"
                for one, *_ in links[at_most:]
            ]
            break
        if where := _looked(path, at, seen, said[path], tops):
            away.append(f"{_q(path)} leads {where}")
    return _tree(sorted(away, key=_rank))


def _rank(entry: str) -> int:
    """Where an entry stands in the judge's list: a share, then out of the project, then a
    secret's path, then the rest (a cut list drops these last)."""
    for at, words in enumerate(
        ("a share or a device", "leads out of the project", "a secret's path")
    ):
        if words in entry:
            return at
    return 3


def _looked(path: str, at: Path, seen: tuple, text: str, tops: list[Path]) -> str:
    """Where a tracked link lands away (`_away`, with its own depth: `up the tree`), kept by its
    own lstat and that of the place it leads to - a place made or replaced later is looked at
    anew. A link whose place is not there yet (a clone's: git tracks no empty folder) is judged
    by what it says (`_says`), never kept."""
    try:
        landed = os.stat(at)
    except (OSError, ValueError):  # (it dangles: its place may be made later)
        return _says(path, text, tops)
    key = (
        str(at),
        seen,
        (landed.st_ino, landed.st_mode, landed.st_mtime_ns),
        tuple(map(str, tops)),
    )
    if (kept := _LOOKED.get(key)) is None:
        if len(_LOOKED) > 4096:
            _LOOKED.clear()
        try:
            real = at.resolve()
            where = _away(real, tops, len(PurePosixPath(path).parts) if real.is_dir() else None)
        except (OSError, ValueError, RuntimeError):  # (a loop of links, a name too long)
            where = "where it cannot be followed to its end"
        kept = _LOOKED[key] = where
    return kept


def _says(path: str, text: str, tops: list[Path]) -> str:
    """Where a link's own text (`text`, from its folder, `..` taken by the words) leads away
    (`_away`, its depth as a folder's - a place not there yet may be one -, but where a file
    stands there: `f/..` climbs nowhere), "" where not. (Windows cannot follow a relative link
    written with `/` - `../a.py` -: such a link is looked at by its text.)"""
    if not text:
        return ""
    try:
        place = Path(os.path.normpath((tops[0] / path).parent / text))
        depth = None if os.path.isfile(place) else len(PurePosixPath(path).parts)
    except ValueError:
        return ""
    return _away(place, tops, depth)


def _tree(away: list[str], follow: bool = True, cut: bool = True) -> Tree:
    if not away:
        return Tree("", "")
    shown = [one if len(one) <= SHOWN_CHARS else f"{one[:SHOWN_CHARS]} …cut" for one in away]
    more = len(shown) - MOST_SHOWN if cut else 0
    said = "; ".join(shown[: MOST_SHOWN if cut else None]) + (
        f"; and {more} more" if more > 0 else ""
    )
    return Tree(LISTED + said, hashlib.sha256("\n".join(away).encode()).hexdigest(), follow)


def _too_long(path: Path) -> bool:
    return sys.platform == "win32" and len(str(path)) > _WIN_LONGEST


def _link_stat(path: Path) -> tuple | None:
    """A link's own lstat (its times, its file id), None where no link is there."""
    try:
        if not (os.path.islink(path) or os.path.isjunction(path)):
            return None
        seen = os.lstat(path)
    except (OSError, ValueError):
        return None
    return (seen.st_mtime_ns, seen.st_ino, seen.st_size)


def _target(path: Path) -> str:
    """Where a link says it leads, as written; a junction's (`\\\\?\\C:\\x`) as its drive's path."""
    try:
        said = os.readlink(path)
    except (OSError, ValueError):
        return ""
    return said[4:] if re.match(r"\\\\\?\\[A-Za-z]:", said) else said


def _away(real: Path, tops: list[Path], depth: int | None = None) -> str:
    """Where a path, followed to its end (`real`), lands away from `tops` - out of them; on a
    secret's path or in a folder of secrets (`_SECRET_HOMES`: `.git`, whose `config` is one); on
    one a line naming it is asked about (`.koloni`: `_harm`); or, for a folder link standing
    `depth` parts below the top, up the tree: shallower than it stands, so `link/..` taken as many
    times as the link is deep - words still inside - climbs out of the project from where it lands
    (`here -> .`: `cat here/../x`) -, "" where not."""
    top = next((top for top in tops if real.is_relative_to(top)), None)
    if top is None:
        return f"out of the project, to {_q(real)}"
    rel = real.relative_to(top).as_posix()
    parts = [] if rel == "." else rel.split("/")
    if secret_in_project(rel) or any(part.lower().rstrip(". ") in _SECRET_HOMES for part in parts):
        return f"to {_q(rel)}, a secret's path"
    named = f"cat {shlex.quote(rel)}"
    if rel != "." and (_harm(named) or standing_asked(named, False)):
        return f"to {_q(rel)}, a path asked about by its name"
    if depth is not None and len(parts) < depth:
        return f"up the tree, to {_q(rel)}: a `..` after it climbs out of the project"
    return ""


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
        if far_or_device(cwd):  # (a share would be dialled: never looked up)
            return f"its folder {_q(cwd)} is a share's or a device's, not looked at"
        tops = [root.resolve(), *([project.resolve()] if project else [])]
        here = (root / cwd).resolve()
        if not any(here.is_relative_to(top) for top in tops):
            return f"its folder {_q(cwd)} leads out of the project, to {_q(here)}"
        for piece in itertools.islice(_pieces(command), MOST_NAMED):
            if where := _lands(here, piece, tops):
                lead = f"{_q(piece)} leads {where}"
                return lead if len(lead) <= LEAD_CHARS else f"{lead[:LEAD_CHARS]} …cut"
    except Exception:  # noqa: BLE001  (it only informs: never a card of its own)
        return ""
    return ""


def _pieces(command: str) -> dict[str, None]:
    """The candidate paths of a line (`leads_away`, `landings`): each word but its first (that one
    too where it is no program: PowerShell's here-string), each way a shell may read it
    (`_names_in`), and its pieces between `=`, `:` and `,` - none a share's or a device's (a share
    would be dialled)."""
    said = _joined_words(command.strip())
    words = [
        word
        for word in dict.fromkeys(said if command.lstrip().startswith(("@'", '@"')) else said[1:])
        if not any(map(far_or_device, _read_spellings(word)))
    ]
    return dict.fromkeys(
        piece
        for word in words
        for name in _names_in(word)
        for piece in (name, *re.split(r"[=:,;&|]", name))  # (`k;`: a separator stuck to it)
        if piece and not far_or_device(piece)
    )


def landings(
    command: str, root: Path, cwd: str = ".", project: Path | None = None
) -> list[tuple[str, str]] | None:
    """EVERY path a line names that a link moves - inside the project too, as `leads_away` does
    not say -: (the piece as named, where it really lands: its path from the project's top, or its
    full path out of it), in the order named; its folder itself where that is a share's or a
    device's (not looked up) or leads away. None past MOST_NAMED candidates: too many to pin (the
    gate then holds nothing it was not shown, `risk_judge.as_seen`). Blocking: a look at the disk.
    """
    if far_or_device(cwd):
        return [(cwd, "a share's or a device's folder, not looked at")]
    tops = [root.resolve(), *([project.resolve()] if project else [])]
    here = (root / cwd).resolve()
    if not any(here.is_relative_to(top) for top in tops):
        return [(cwd, str(here))]
    pieces = list(itertools.islice(_pieces(command), MOST_NAMED + 1))
    if len(pieces) > MOST_NAMED:
        return None
    return [(piece, where) for piece in pieces if (where := _landing(here, piece, tops))]


def _landing(here: Path, piece: str, tops: list[Path]) -> str:
    """Where a named path really lands, up to its first wildcard part, where a link moves it
    (`landings`): its path from the top it is in, or its full path; "" where nothing moves it but
    Windows, which drops the spaces and dots a name ends in (`' '` is the folder itself: K343), it
    is outside by its words, or it cannot be looked at."""
    parts = itertools.takewhile(lambda part: not glob.has_magic(part), Path(piece).parts)
    path = here.joinpath(*parts)
    try:
        lexical = Path(os.path.normpath(path))
        if not any(lexical.is_relative_to(top) for top in tops):
            return ""
        real = path.resolve()
        plain = Path(*(part.rstrip(" .") for part in lexical.parts))
        ways = [lexical, *lexical.parents]
        read_so = plain != lexical and not any(one.is_symlink() for one in ways)
    except (OSError, ValueError, RuntimeError):  # (a NUL, a loop of links, a name too long)
        return ""
    if os.path.normcase(real) in map(os.path.normcase, [lexical, *([plain] if read_so else [])]):
        return ""
    top = next((top for top in tops if real.is_relative_to(top)), None)
    return real.relative_to(top).as_posix() if top else str(real)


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
