"""Which programs and settings an agent planted: the facts the command gate and the Code style kind
go by (a command that runs a program an agent wrote goes to a card).
Real paths, casefolded; what the turn wrote on record only."""

import json
import os
import re
from collections.abc import Iterable
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

from app.workspace import sha256_text

if TYPE_CHECKING:
    from app.checked.proof_style import Run


MOST_CONFIG = 256 * 1024  # of a pyproject.toml or setup.cfg read
WROTE_IT = "this turn wrote in {folder}: no install of the project's"
WROTE_BARE = "this turn wrote {name} in the folder it runs in"
OUTSIDE = "its program is not in the project ({program})"


def _read(path: Path) -> str:
    """A settings file's text, at most MOST_CONFIG bytes of it; "" where it cannot be read."""
    try:
        with path.open("rb") as file:
            return file.read(MOST_CONFIG).decode("utf-8", "replace")
    except OSError:
        return ""


# tsc writes nothing: its command line wins over any tsconfig - or one it extends - that is
# composite, incremental with a `tsBuildInfoFile`, or says `generateTrace` (measured, tsc 5.9: a
# composite base reached by `extends` wrote its build info where `tsBuildInfoFile` said, outside
# the project too, until `--composite false` came last; then it type-checks, exit 0).
TSC_WORDS = (
    "--noEmit --pretty false --incremental false -p tsconfig.json"
    " --composite false --generateTrace null"
)

MOST_EXTENDS = 8
MOST_TSC_READS = 32


def tsc_reads(root: Path, cwd: str, words: Iterable[str]) -> set[str] | None:
    """The settings a tsc line reads, by real paths, casefolded: the nearest tsconfig.json from
    `cwd` up, a folder's tsconfig.json or a `.json` any of its words names (`-p`'s, in any spelling,
    after `=` too), and what each of them `extends` or `references` in the project (`root`). None:
    more than MOST_TSC_READS (any JSON may be one).
    shortcut: a package's config it extends (`@tsconfig/node20`) is not followed - an agent's write
    there is under node_modules, or named tsconfig (`tsc_setting`)."""
    here = root / cwd
    nearest = (one / "tsconfig.json" for one in (here, *here.parents) if _inside(one, root))
    todo = [next((one for one in nearest if one.is_file()), here / "tsconfig.json")]
    for word in words:
        for one in (word, word.partition("=")[2]):
            if one.casefold().endswith(".json") or one and (here / one).is_dir():
                todo.append(here / one)
    read: set[str] = set()
    while todo:
        path = todo.pop()
        path = path / "tsconfig.json" if path.is_dir() else path
        if not _inside(path, root) or not path.is_file() or (real := _real(path)) in read:
            continue
        if len(read) == MOST_TSC_READS:
            return None
        read.add(real)
        found = _json_config(path) or {}
        bases, refs = found.get("extends", []), found.get("references", [])
        for base in bases if isinstance(bases, list) else [bases]:
            todo += [at] if (at := _extended(path.parent, base, root)) else []
        for ref in refs if isinstance(refs, list) else []:
            at = ref.get("path") if isinstance(ref, dict) else None
            todo += [path.parent / at] if isinstance(at, str) and at else []
    return read


def tsc_setting(root: Path, rel: str, read: set[str] | None) -> str | None:
    """`rel` (from the root) where tsc may read it as a setting: a `tsconfig*.json` or
    `jsconfig*.json` anywhere, or one of what a line reads (`tsc_reads`; None: any JSON). tsc's
    settings make it write: `generateTrace`, a composite build's info where `tsBuildInfoFile` says,
    outside the project too (measured, tsc 5.9)."""
    name = PurePosixPath(rel).name.casefold()
    a_json = name.endswith(".json")
    named = a_json and name.startswith(("tsconfig", "jsconfig"))
    return rel if named or (a_json if read is None else _real(root / rel) in read) else None


def _json_config(path: Path) -> dict | None:
    """A tsconfig as tsc reads it - with comments, trailing commas and a BOM -, None: not one."""
    found = _jsonc(_read(path).removeprefix("\ufeff"))
    return found if isinstance(found, dict) else None


# How deep a tsconfig nests, at most, to be read - a parser recurses: a deeper one is no config
# anyone writes.
MOST_DEPTH = 100
_BRACKET = re.compile(r"[\[\]{}]")
# (Each one unended - a lone backslash before the end too - runs to the end of its line in one
# match: never read again from each later quote, which takes time squared. Each repeat is
# possessive: one that may give back keeps ~140 B of the matcher's stack a character.)
_QUOTED = r'"(?:[^"\\\n]|\\.)*+(?:"|\\?(?:\n|\Z))'
_JSON_STRING = re.compile(_QUOTED)
# Its comments left out, then its trailing commas - a comment between one and its bracket too -
# its lines kept where they were, its strings as they are.
_JSONC = re.compile(rf"({_QUOTED})|//[^\r\n\u2028\u2029]*|/\*[\s\S]*?(?:\*/|\Z)")
_TRAILING = re.compile(rf"({_QUOTED})|,(?=\s*[}}\]])")


def _jsonc(text: str) -> object:
    """JSON with comments and trailing commas, as tsc reads it; None: not that, or nested over
    MOST_DEPTH, or with NaN / Infinity (no JSON)."""
    depth = 0
    for found in _BRACKET.finditer(_JSON_STRING.sub("", text)):
        depth += 1 if found.group() in "[{" else -1
        if depth > MOST_DEPTH:
            return None
    # (A block comment within a line is a space: `1/**/2` is no 12.)
    text = _JSONC.sub(lambda m: m.group(1) or "\n" * m.group(0).count("\n") or " ", text)
    text = _TRAILING.sub(lambda m: m.group(1) or "", text)
    try:
        return json.loads(text, parse_constant=_no_constant)
    except (ValueError, RecursionError):  # (a JSONDecodeError is a ValueError)
        return None


def _no_constant(name: str) -> object:
    raise ValueError(name)


def _package(name: object) -> bool:
    """Whether a tsconfig's `extends` names a package (`@tsconfig/node20`), not a path."""
    plain = str(name).replace("\\", "/")
    return (
        isinstance(name, str)
        and bool(name)
        and not plain.startswith(("./", "../", "/"))
        and plain not in (".", "..")
        and not Path(name).is_absolute()
    )


def _extended(folder: Path, name: object, root: Path) -> Path | None:
    """The file a tsconfig in `folder` names by its path in `extends`, as tsc finds it (`./base`:
    `base.json` where `base` is no file). None: not a string, or no such file in the project
    (`root`, by its path)."""
    if not isinstance(name, str) or not name:
        return None
    found = [folder / name, *([] if name.endswith(".json") else [folder / f"{name}.json"])]
    return next((one for one in found if _inside(one, root) and one.is_file()), None)


def _inside(path: Path, root: Path) -> bool:
    """Whether `path` is `root` or under it, by its normalized path (no link followed)."""
    return _within(*(os.path.normcase(os.path.normpath(one)) for one in (path, root)))


def _real(path: Path) -> str:
    """A path's real place (links followed), normcased and casefolded."""
    return os.path.normcase(os.path.realpath(path)).casefold()


def _within(path: str, folder: str) -> bool:
    """Whether the normalized `path` is `folder` or under it."""
    return path == folder or path.startswith(folder.rstrip("\\/") + os.sep)


def planted(work: Path, project: Path, run: "Run", written: Iterable[str]) -> str | None:
    """Why `run`'s program is not run; None: it may be.
    Its real place is in neither the work's folder nor the project (a link leading out: a copy's
    `node_modules` and `.venv` are links into the project, so both are its places); or a file the
    turn wrote (`written`, from the root) is that program, or in the folder it is installed in or a
    `node_modules` above it (`wrote_program`): a program planted by the turn, whatever case its
    folder was written in (Windows' and macOS's file systems ignore it) and through any link; or the
    turn wrote a `node.cmd`, a `python.exe` (a name a shim runs bare) in the folder it runs in. By
    real paths, casefolded on every system. A program on PATH (ruff's) is no file of the project's.
    shortcut: what the turn wrote on record only - a file a command made unrecorded is not seen;
    `proof.unrecorded` says a turn had such a command."""
    written = list(written)
    here = _real(work / run.cwd)
    for rel in written:
        stem, ext = os.path.splitext(PurePosixPath(rel).name.casefold())
        if stem in _BARE and ext in RUNNABLE and _real((work / rel).parent) == here:
            return WROTE_BARE.format(name=PurePosixPath(rel).name)
    program = run.command.split()[0]
    if "/" not in program:
        return None
    if not any(_within(_real(work / run.cwd / program), _real(root)) for root in (work, project)):
        return OUTSIDE.format(program=program)
    place = wrote_program(work, run.cwd, program, written)
    return WROTE_IT.format(folder=place) if place else None


# The folders a tool's program is installed in: an agent's write under one is a program planted.
INSTALLS = ("node_modules", ".venv", "site-packages")
# The names a program's shim runs bare (npm's `.cmd` runs `node`) - cmd.exe looked for them
# in the folder it runs in first (`host.no_cwd_search` stops that where KOLONİ starts it) -, and
# the endings Windows runs a file by (PATHEXT's, and none).
_BARE = ("node", "python", "python3", "pythonw", "py")
RUNNABLE = (
    *("", ".exe", ".cmd", ".bat", ".com", ".ps1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh"),
    ".msc",
)


def wrote_program(work: Path, cwd: str, program: str, written: Iterable[str]) -> str | None:
    """Where a file of `written` (from the work's root) plants `program`, named by its path and run
    in `cwd`, said from the root.
    That is the install folder it is in (the first of its folders named in INSTALLS: what its `.cmd`
    shim runs is there too), else the program itself, written as it is named or as a file Windows
    runs by that name (`check.cmd` for `check`); and, for a program in a `node_modules`, each
    `node_modules` above that one up to the root: Node loads what the program needs from them too (a
    subfolder's eslint, the root's `espree`). None: no such write. By real paths, casefolded,
    through any link."""
    parts = PurePosixPath(program.replace("\\", "/")).parts
    at = next((n for n, part in enumerate(parts) if part.casefold() in INSTALLS), None)
    named = PurePosixPath(*(parts if at is None else parts[: at + 1]))
    places = [PurePosixPath(cwd, named)]
    if at is not None and parts[at].casefold() == "node_modules":
        home = PurePosixPath(os.path.normpath(places[0].parent).replace("\\", "/"))
        places += [one / "node_modules" for one in home.parents]
    reals = [(_real(work / str(place)), place) for place in places]
    for rel in written:
        mine = _real(work / rel)
        stem, ext = os.path.splitext(mine)
        for real, place in reals:
            if (
                _within(mine, real)
                if at is not None
                else mine == real or (stem == real and ext in RUNNABLE)
            ):
                return place.as_posix()
    return None


def planted_in(work: Path, places: Iterable[str], anywhere: Iterable[str], rel: str) -> str | None:
    """The place of `places` (a folder or a file, from the root) that `rel` is in, by real paths,
    casefolded, through any link; else the install folder named one of `anywhere` that it is in,
    from the root. None: neither."""
    mine = _real(work / rel)
    for place in places:
        if _within(mine, _real(work / place)):
            return PurePosixPath(place).as_posix()
    parts = PurePosixPath(rel).parts
    at = next((n for n, part in enumerate(parts) if part.casefold() in anywhere), None)
    return None if at is None else PurePosixPath(*parts[: at + 1]).as_posix()


# What a Python imports from a folder on its path before any installed module - and the two
# its `site` imports before anything it runs (`sitecustomize`: measured through PYTHONPATH, under
# `-P` too).
MODULE_ENDINGS = (".py", ".pyc", ".pyd", ".so")
_STARTUP = ("sitecustomize", "usercustomize")


def shadows(folder: str, rel: str, startup_only: bool = False) -> str | None:
    """Where `rel` is a module that a Python with `folder` on its path imports before the standard
    one or the tool's own, said from the root; None: it is not.
    `rel` is from the root: a `subprocess.py` in `folder`, or a package folder's `__init__.py` there
    (then the package folder is said). `startup_only`: a `sitecustomize` / `usercustomize` alone. (A
    file in a package of the project's own is not: a tool imports no package of the project's by its
    name.)"""
    here, mine = PurePosixPath(folder.casefold()), PurePosixPath(rel.casefold())
    if mine.suffix not in MODULE_ENDINGS:
        return None
    if mine.parent == here:
        module, place = mine.stem, PurePosixPath(rel)
    elif mine.parent.parent == here and mine.stem == "__init__":
        module, place = mine.parent.name, PurePosixPath(rel).parent
    else:
        return None
    return place.as_posix() if not startup_only or module in _STARTUP else None


def still_written(work: Path, records: Iterable[tuple[str, str]]) -> list[str]:
    """Of an earlier turn's writes under an install folder (`records`: path from the root, the
    digest of what the agent wrote), those whose file still holds it in the work's folder.
    Such a file is a program an agent planted in an earlier turn, run by a rule now: an Always rule
    matches by its text, in any folder. One the user's install wrote over since is theirs again; a
    file that cannot be read is not listed. The text is compared as it is and with CRLF read as LF.
    A path may come with several digests (each version an agent wrote): its file holding any of them
    is the agent's (one it wrote, committed and checked out again after a later write). Each path is
    read once, said once."""
    wrote: dict[str, set[str]] = {}
    for rel, digest in records:
        wrote.setdefault(rel, set()).add(digest)
    held = []
    for rel, digests in wrote.items():
        try:
            text = (work / rel).read_bytes().decode("utf-8", "replace")
        except OSError:
            continue
        if digests & {sha256_text(text), sha256_text(text.replace("\r\n", "\n"))}:
            held.append(rel)
    return held
