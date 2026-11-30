"""The Code style and types kind of work: the project's own ruff, eslint, tsc and mypy on the files
a turn changed.
Each runs only where the project sets it up AND has it installed here, never a download (no npx, uvx
or pip). Running one runs the project's code (an eslint.config.js is JavaScript, a mypy plugin
Python): it goes as the project's test command goes, a card where no rule covers it
(`KindsMixin._style`). Here is what needs no process: which tools and their lines, and what their
output says. A problem on a line the turn wrote is the turn's.

The tools' output is text from the project's code: each line it gives is cut short, on one line, and
goes to the Orchestrator only as data (`proof_kinds.KINDS_TO_FIX`)."""

import os
import re
import shutil
import sys
import time
from collections import Counter
from collections.abc import Iterable, Mapping
from pathlib import Path, PurePosixPath
from typing import NamedTuple

from app.checked import proof
from app.checked.proof import Row, row
from app.shell.commands import _program
from app.workspace import WorkspaceError, sha256_text

STYLE = "style"
PY = (".py", ".pyi")
JS = (".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".cts", ".vue")
TS = (".ts", ".tsx", ".mts", ".cts")
STYLE_FILES = (*PY, *JS)
MOST_FILES = 50  # a command's
STYLE_SECONDS = 120  # the kind's, every command of it
MOST_SAID = 160  # characters of one problem
MOST_FAILED = 20  # problems a tool fails the turn with, then counted
MOST_CONFIG = 256 * 1024  # of a pyproject.toml or setup.cfg read
# A line of a tool's output is read this far (B2: a regex over a long run of spaces held the GIL).
MOST_LINE = 2048
# A path put in a command line as it is - no quoting needed in PowerShell or sh; another is said.
_PLAIN = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_./@+-]*")
# Colour codes a tool may write all the same (FORCE_COLOR set: NO_COLOR is not enough for ruff),
# and its links around a rule's code (OSC 8: `ESC ] 8 ;; url ESC \`).
_COLOUR = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")
_ESLINT_CONFIGS = (
    *(f"eslint.config.{one}" for one in ("js", "mjs", "cjs", "ts", "mts", "cts")),
    *(f".eslintrc{one}" for one in ("", ".js", ".cjs", ".json", ".yml", ".yaml")),
)
NOT_INSTALLED = "{tool}: not checked - set up in this project, not installed here"
NOT_PLAIN = "Code style not checked: {named} - a name KOLONİ does not put in a command line"
TOO_MANY = "{tool}: {n} more files not checked - at most {most} a run"
CLEAN = "{tool}: no problems on the lines this turn changed ({n} files)"
ELSEWHERE = "{tool}: {n} problems on lines this turn did not change"
WARNED = "{tool}: {n} warnings on the lines this turn changed"
MORE = "{tool}: +{n} more problems on the lines this turn changed"
UNREAD = "{tool}: not checked - its output was not read ({why})"
BY_THEIRS = (
    "{tool}: not run here - the project's own check runs it (its CI lines, its test command)"
)
DECLINED = "declined on its card this turn"
WROTE_IT = "this turn wrote in {folder}: no install of the project's"
WROTE_BARE = "this turn wrote {name} in the folder it runs in"
OUTSIDE = "its program is not in the project ({program})"
NO_FILES = "tsc: not checked - its tsconfig names no files (references)"
NO_TSCONFIG = "tsc: not checked - its tsconfig.json could not be read"
NO_BASE = "tsc: not checked - what its tsconfig.json extends is not read in the project"
PAST = "past the {seconds} s of Code style and types"
NO_ANSWER = "Code style not checked: the Orchestrator's answer is not on record"
NOT_JUDGED = "{tool}: {n} problems not judged - too large to compare in time: {paths}"
CHECKED_NONE = "{tool}: not checked - it found none of the turn's files to check ({said})"
IGNORED = "{tool}: {n} of the turn's files not checked - its settings leave them out"
SETTINGS_CHANGED = "{tool}'s settings changed this turn ({path}) - the check runs by them"


class Run(NamedTuple):
    """One command of a tool: its line, the folder it runs in (from the root, "." the root), and
    the turn's files it reads (from the root)."""

    tool: str
    command: str
    cwd: str
    files: tuple[str, ...]


def _read(path: Path) -> str:
    """A settings file's text, at most MOST_CONFIG bytes of it; "" where it cannot be read."""
    try:
        with path.open("rb") as file:
            return file.read(MOST_CONFIG).decode("utf-8", "replace")
    except OSError:
        return ""


def _has_table(path: Path, table: str) -> bool:
    """Whether a TOML or INI file has `[table]` (or a table under it)."""
    return bool(re.search(rf"(?m)^[ \t]*\[{re.escape(table)}[\].]", _read(path)))


def _ruff_set(folder: Path) -> bool:
    """Whether ruff is set up in `folder`: a ruff.toml, a .ruff.toml or pyproject.toml's
    [tool.ruff]."""
    return (
        (folder / "ruff.toml").is_file()
        or (folder / ".ruff.toml").is_file()
        or _has_table(folder / "pyproject.toml", "tool.ruff")
    )


def _mypy_set(folder: Path) -> bool:
    """Whether mypy is set up in `folder`: a mypy.ini, a .mypy.ini, pyproject.toml's [tool.mypy] or
    setup.cfg's [mypy]."""
    return (
        (folder / "mypy.ini").is_file()
        or (folder / ".mypy.ini").is_file()
        or _has_table(folder / "pyproject.toml", "tool.mypy")
        or _has_table(folder / "setup.cfg", "mypy")
    )


def _venv(root: Path, tool: str) -> str | None:
    """The project's own `.venv` program, as a command line names it from the root."""
    rel = f".venv/Scripts/{tool}.exe" if sys.platform == "win32" else f".venv/bin/{tool}"
    return rel if (root / rel).is_file() else None


def _node(home: Path, tool: str) -> str | None:
    """The folder's own `node_modules/.bin` program (on Windows its .cmd: PowerShell may refuse a
    .ps1 and would open the bare file with another program), as named from that folder."""
    rel = (
        f"node_modules/.bin/{tool}.cmd" if sys.platform == "win32" else f"node_modules/.bin/{tool}"
    )
    return rel if (home / rel).is_file() else None


def _homes(root: Path, rel: str) -> Iterable[str]:
    """The folders from a file's own up to the root, as paths from the root ("" the root)."""
    for parent in PurePosixPath(rel).parents:
        yield "" if str(parent) == "." else str(parent)


def _home(root: Path, rel: str, found) -> str | None:
    """The first of a file's folders, from its own up to the root, where `found` holds; None:
    none."""
    return next((home for home in _homes(root, rel) if found(root / home)), None)


def _line(program: str, words: str, files: Iterable[str]) -> str:
    """A command line: `program`, its `words`, and each of `files` as "./<file>"."""
    return " ".join([program, words, *(f"./{one}" for one in files)]).strip()


def _capped(tool: str, files: list[str]) -> tuple[list[str], list[str]]:
    """At most MOST_FILES of `files`, and the note on the rest (none where nothing is left out)."""
    more = len(files) - MOST_FILES
    return files[:MOST_FILES], (
        [TOO_MANY.format(tool=tool, n=more, most=MOST_FILES)] if more > 0 else []
    )


def configured(root: Path, paths: list[str]) -> bool:
    """Whether a tool is set up for any of these files - else the kind says nothing at all."""
    py = [one for one in paths if one.casefold().endswith(PY)]
    js = [one for one in paths if one.casefold().endswith(JS)]
    return (
        any(_home(root, one, _ruff_set) is not None for one in py)
        or (bool(py) and _mypy_set(root))
        or any(_home(root, one, _eslint_set) is not None for one in js)
        or any(
            _home(root, one, lambda at: (at / "tsconfig.json").is_file()) is not None
            for one in js
            if one.casefold().endswith(TS)
        )
    )


def _eslint_set(folder: Path) -> bool:
    """Whether `folder` holds one of eslint's settings files (`_ESLINT_CONFIGS`)."""
    return any((folder / one).is_file() for one in _ESLINT_CONFIGS)


def planned(root: Path, paths: list[str]) -> tuple[list[Run], list[str]]:
    """The commands for the turn's `paths` (from the root), and what is said instead of one: a
    tool set up but not installed, a name not put in a command line, more files than a run reads.
    ruff and mypy run at the root with the root's `.venv` (ruff: else one on PATH; mypy: its
    settings at the root) - eslint and tsc in the nearest folder up from a file with their
    settings and their own `node_modules/.bin`. What they would write goes nowhere but the work's
    folder: mypy's cache in its `.mypy_cache`; tsc nothing at all (`TSC_WORDS`).
    shortcut: mypy's settings only at the root; a `.venv` only at the root, not `venv/`; eslint's
    settings in package.json are not looked for - add them if a project is met with them.
    shortcut: mypy's cache is put in the folder by `--cache-dir` - what `--no-incremental` alone
    writes is not measured here (no mypy on this machine)."""
    odd = [one for one in paths if not _PLAIN.fullmatch(one)]
    paths = [one for one in paths if _PLAIN.fullmatch(one)]
    notes = []
    if odd:
        notes.append(NOT_PLAIN.format(named=", ".join(odd[:5]) + (" …" if len(odd) > 5 else "")))
    py = [one for one in paths if one.casefold().endswith(PY)]
    runs: list[Run] = []
    for tool, words, ours in (
        ("ruff", "check --no-cache --output-format=concise", [
            one for one in py if _home(root, one, _ruff_set) is not None
        ]),
        ("mypy", "--no-error-summary --no-pretty --cache-dir=.mypy_cache", (
            py if _mypy_set(root) else []
        )),
    ):  # fmt: skip
        if not ours:
            continue
        program = _venv(root, tool) or ("ruff" if tool == "ruff" and _on_path("ruff") else None)
        if program is None:
            notes.append(NOT_INSTALLED.format(tool=tool))
            continue
        files, more = _capped(tool, ours)
        runs.append(Run(tool, _line(program, words, files), ".", tuple(files)))
        notes += more
    for tool, words, set_up, kinds in (
        ("eslint", "--format stylish --no-color", _eslint_set, JS),
        ("tsc", TSC_WORDS, _tsconfig, TS),
    ):
        _node_runs(root, paths, (tool, words, set_up, kinds), runs, notes)
    return runs, notes


# tsc writes nothing: its command line wins over any tsconfig - or one it extends - that is
# composite, incremental with a `tsBuildInfoFile`, or says `generateTrace` (measured, tsc 5.9: a
# composite base reached by `extends` wrote its build info where `tsBuildInfoFile` said, outside
# the project too, until `--composite false` came last; then it type-checks, exit 0).
TSC_WORDS = (
    "--noEmit --pretty false --incremental false -p tsconfig.json"
    " --composite false --generateTrace null"
)


def _tsconfig(folder: Path) -> bool:
    """Whether `folder` holds a tsconfig.json."""
    return (folder / "tsconfig.json").is_file()


def _node_runs(root: Path, paths: list[str], how: tuple, runs: list[Run], notes: list[str]) -> None:
    """`planned`'s eslint or tsc (`how`: its name, its words, where it is set up, the endings it
    reads): one run in each nearest folder with its settings and its program."""
    tool, words, set_up, kinds = how
    by_home: dict[str, list[str]] = {}
    for one in paths:
        if one.casefold().endswith(kinds) and (home := _home(root, one, set_up)) is not None:
            by_home.setdefault(home, []).append(one)
    for home, ours in by_home.items():
        program = _node(root / home, tool)
        if program is None:
            notes.append(NOT_INSTALLED.format(tool=tool))
            continue
        if tool == "tsc" and (why := _tsconfig_says(root / home, root)):
            notes.append(why)
            continue
        files, more = _capped(tool, ours)
        inside = [str(PurePosixPath(one).relative_to(home or ".")) for one in files]
        line = _line(program, words, inside if tool == "eslint" else [])
        runs.append(Run(tool, line, home or ".", tuple(files)))
        notes += more


def _tsconfig_says(folder: Path, root: Path) -> str | None:
    """Why tsc is not run on this folder's tsconfig.json - None: it checks files. One that names
    no files - `files: []` and no `include`, its own or taken from what it `extends` (a
    solution's `references`, as create-vite writes it) - checks nothing: never a pass for that.
    One that cannot be read is said, and so is one whose `extends` leads out of the project
    (`root`), to a file not there, or past MOST_EXTENDS of them. Whatever they say, tsc is told
    to write nothing (`TSC_WORDS`).
    shortcut: a package's config it extends (`@tsconfig/node20`) is not read - such a one names
    no files of a project's; read it if one is met that does."""
    read = 0

    def taken(path: Path) -> dict | str:
        # (`files` and `include` as tsc takes them: its own, else the last base's that has one)
        nonlocal read
        read += 1
        found = _json_config(path) if read <= MOST_EXTENDS + 1 else None
        if found is None:
            return NO_TSCONFIG if read == 1 else NO_BASE
        out = {key: found[key] for key in ("files", "include") if key in found}
        bases = found.get("extends", [])
        for base in reversed(bases if isinstance(bases, list) else [bases]):
            if _package(base):
                continue
            at = _extended(path.parent, base, root)
            theirs = taken(at) if at is not None else NO_BASE
            if isinstance(theirs, str):
                return theirs
            out = {**theirs, **out}
        return out

    found = taken(folder / "tsconfig.json")
    if isinstance(found, str):
        return found
    return NO_FILES if found.get("files") == [] and "include" not in found else None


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
    # Here, not at the top: proof_kinds imports browser → command_runner → this module.
    from app.checked.proof_kinds import _json

    try:
        found, said = _json(_read(path).removeprefix("\ufeff"), "tsconfig.json")
    except WorkspaceError:
        return None
    return found if said is None and isinstance(found, dict) else None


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


def planted(work: Path, project: Path, run: Run, written: Iterable[str]) -> str | None:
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
# W1: the names a program's shim runs bare (npm's `.cmd` runs `node`) - cmd.exe looked for them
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


# W6: what a Python imports from a folder on its path before any installed module - and the two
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


def _on_path(tool: str) -> bool:
    """Whether `tool` is a program on PATH."""
    return shutil.which(tool) is not None


# A check line's commands, and the words before a tool's own in one: a runner of the project's
# installs (`uv run ruff`, `npx tsc`, `python -m mypy`), its options, a variable set for it.
_COMMANDS = re.compile(r"&&|\|\||[;|\n]")
_RUNNERS = frozenset(
    {"uv", "uvx", "run", "npx", "bunx", "pnpx", "pnpm", "yarn", "npm", "exec", "poetry", "pdm"}
    | {"hatch", "pipenv", "python", "python3", "py", "-m", "--", "&"}
)
_ASKS_ONLY = frozenset({"--version", "-V", "--help", "-h"})
_NOT_CHECK = frozenset({"format", "rule", "config", "linter", "clean", "version", "help"})


def runs_tool(line: str, tool: str) -> bool:
    """Whether a check line of the project's (its CI's, its check command) does what this tool's
    run does: the tool as a command's program, after a runner (`uv run`, `npx`, `python -m`) -
    never a word of another's (`pip install ruff`, `pytest -k mypy`), nor its `--version`;
    `ruff format --check` is not `ruff check`. Unsure: no - KOLONİ then runs its own."""
    return any(_runs(command.split(), tool) for command in _COMMANDS.split(line))


def _runs(words: list[str], tool: str) -> bool:
    """Whether one command's words run `tool` as `runs_tool` means: past runners, options and
    variables, not only asking its version or help, and for ruff with a subcommand that checks."""
    at = 0
    while at < len(words) and _program(words[at]) != tool:
        if not (words[at] in _RUNNERS or words[at].startswith("-") or "=" in words[at]):
            return False
        at += 1
    rest = words[at + 1 :]
    if at == len(words) or _ASKS_ONLY & {*rest} or (tool in ("eslint", "tsc") and "-v" in rest):
        return False
    first = next((word for word in rest if not word.startswith("-")), None)
    return tool != "ruff" or (first is not None and first not in _NOT_CHECK)


# --- what a tool said ----------------------------------------------------------------------------

# ruff (concise) and mypy: `path:line:col: said`, `path:line: said`; tsc: `path(line,col): said`;
# eslint (stylish): the file on a line of its own, each problem under it, indented. (B2: no lazy
# part before an optional one - mypy's `[code]` is read off the end by `_mypy`; each line is cut
# at MOST_LINE first.)
_COLON = re.compile(r"^(?P<path>[^\n]+?):(?P<line>\d+):(?:\d+:)?\s+(?P<said>\S.*)$")
_TSC = re.compile(r"^(?P<path>[^\n(]+?)\((?P<line>\d+),\d+\):\s+(?P<said>\S.*)$")
_ESLINT = re.compile(r"^\s+(?P<line>\d+):\d+\s+(?P<said>\S.*)$")
_RUFF = re.compile(r"^(?P<code>[A-Z]+\d+)\s+(?:\[\*\]\s+)?(?P<message>.+)$")
# (W3: a file it cannot parse - `invalid-syntax:` now, `SyntaxError:` before ruff 0.6)
_RUFF_SYNTAX = re.compile(r"^(?:invalid-syntax|SyntaxError):\s*(?P<message>\S.*)$")
_MYPY = re.compile(r"^error:\s+(?P<message>\S.*)$")
_MYPY_CODE = re.compile(r"[\w-]+")
_TS = re.compile(r"^(?P<level>error|warning)\s+(?P<code>TS\d+):\s+(?P<message>.+)$")


class Problem(NamedTuple):
    """One problem a tool said: its file from the root, its line, its words, and whether it is an
    error."""

    path: str  # from the root
    line: int
    said: str  # "ruff F401 - `os` imported but unused"
    error: bool  # (a warning is said, never failed)


def _one_line(text: str) -> str:
    """`text` on one line, cut to MOST_SAID characters with an ellipsis."""
    said = " ".join(text.split())
    return said if len(said) <= MOST_SAID else said[: MOST_SAID - 1] + "…"


def _said(tool: str, said: str) -> tuple[str, bool] | None:
    """A tool's words on one problem, as said here ("ruff F401 - ..."), and whether it is an
    error; None: not a problem's line (a note of mypy's, a summary)."""
    if tool == "ruff":
        if found := _RUFF.match(said):
            return f"ruff {found['code']} - {found['message']}", True
        found = _RUFF_SYNTAX.match(said)
        return (f"ruff invalid-syntax - {found['message']}", True) if found else None
    if tool == "mypy":
        found = _MYPY.match(said)
        return _mypy(found["message"]) if found else None
    if tool == "tsc":
        found = _TS.match(said)
        return (
            (f"tsc {found['code']} - {found['message']}", found["level"] == "error")
            if found
            else None
        )
    # (eslint: "error  'x' is never used  no-unused-vars" - its rule last, after two spaces)
    level, _gap, rest = said.partition(" ")
    if level not in ("error", "warning"):
        return None
    message, _sep, rule = rest.strip().rpartition("  ")
    message, rule = (message, rule) if message else (rule, "")
    return f"eslint{f' {rule.strip()}' if rule else ''} - {message.strip()}", level == "error"


def _mypy(message: str) -> tuple[str, bool]:
    """mypy's error, its `[code]` read off the end (`... [attr-defined]`) by `rpartition`, never by
    a lazy match before an optional group: that is quadratic over a long run of spaces."""
    head, sep, tail = message.rstrip().rpartition(" [")
    if sep and tail.endswith("]") and _MYPY_CODE.fullmatch(tail[:-1]):
        return f"mypy {tail[:-1]} - {head.rstrip()}", True
    return f"mypy - {message.rstrip()}", True


def _from_root(root: Path, cwd: Path, path: str) -> str | None:
    """A tool's path as a path from the root (None: outside it) - by its real place, any case on
    Windows."""
    full = Path(os.path.realpath(cwd / path.strip()))
    base = Path(os.path.realpath(root))
    try:
        rel = full.relative_to(base)
    except ValueError:
        if sys.platform != "win32":
            return None
        try:
            rel = Path(str(full).casefold()).relative_to(str(base).casefold())
        except ValueError:
            return None
    return rel.as_posix()


def problems(tool: str, output: str, root: Path, cwd: str) -> list[Problem]:
    """What `tool` said, line by line - whatever else its output holds (a warning, a summary, its
    colour codes) - each line read to MOST_LINE."""
    folder, found, current = root / cwd, [], None
    for raw in _COLOUR.sub("", output).splitlines():
        text = raw.rstrip("\r")[:MOST_LINE]
        if tool == "eslint":
            if (at := _ESLINT.match(text)) and current is not None:
                said = _said(tool, at["said"])
                if said is not None:
                    found.append(Problem(current, int(at["line"]), *said))
            elif text.strip() and not text[0].isspace() and not text.startswith("✖"):
                current = _from_root(root, folder, text)
            continue
        at = (_TSC if tool == "tsc" else _COLON).match(text)
        said = _said(tool, at["said"]) if at else None
        rel = _from_root(root, folder, at["path"]) if at else None
        if at and said is not None and rel is not None:
            found.append(Problem(rel, int(at["line"]), *said))
    return found


class Changed:
    """The lines the turn added or changed in each file it changed (`proof.changed_lines`), each
    file's worked out once and only when asked: for a file a tool said a problem in, since a large
    file's diff is long work. Only while `until` (`time.monotonic`'s) is not past; None: not judged,
    too large to compare in time."""

    def __init__(self, texts: Mapping[str, tuple[str, str]], until: float) -> None:
        self.texts, self.until = texts, until
        self._lines: dict[str, frozenset[int] | None] = {}

    def get(self, path: str, default: Iterable[int] = ()) -> Iterable[int] | None:
        """The changed lines of `path`: `default` for a file the turn did not change, None where
        they could not be compared in time."""
        if path not in self.texts:
            return default
        if path not in self._lines:
            script = path.casefold().endswith(JS)  # (eslint's and tsc's line ends)
            said = (
                proof.changed_lines(*self.texts[path], script)
                if time.monotonic() < self.until
                else None
            )
            self._lines[path] = None if said is None else frozenset(said)
        return self._lines[path]


# ruff's word that it found nothing to check (its settings left the files out: `force-exclude`)
_NONE_FOUND = re.compile(r"^warning: (No Python files found[^\n]*)", re.M)


def rows_of(
    run: Run,
    code: int | None,
    output: str,
    root: Path,
    added: Changed | Mapping[str, Iterable[int] | None],
) -> list[Row]:
    """A run's lines: each error on a line the turn added or changed in a file it changed is failed
    (at most MOST_FAILED, the rest counted); its warnings there one note, what is on other lines
    another, what is in a file too large to compare (`Changed`) another; none, a pass. An exit with
    nothing read from its output is said, never failed; nor is a run that checked none of the files
    a pass."""
    if code is None:
        return [row(STYLE, "note", UNREAD.format(tool=run.tool, why="it did not end"))]
    if none := _NONE_FOUND.search(_COLOUR.sub("", output)[: MOST_LINE * 8]):
        said = _one_line(CHECKED_NONE.format(tool=run.tool, said=none[1]))
        return [row(STYLE, "note", said)]
    found = problems(run.tool, output, root, run.cwd)
    ignored = sum(one.said.startswith("eslint - File ignored") for one in found)
    found = [one for one in found if not one.said.startswith("eslint - File ignored")]
    if code != 0 and not found:
        return [row(STYLE, "note", UNREAD.format(tool=run.tool, why=f"exit {code}"))]
    ours, unjudged = [], Counter[str]()
    for one in found:
        if (lines := added.get(one.path, ())) is None:
            unjudged[one.path] += 1
        elif one.line in lines:
            ours.append(one)
    mine = [one for one in ours if one.error]
    rows = [
        row(STYLE, "failed", _one_line(f"{one.path}:{one.line}: {one.said}"))
        for one in mine[:MOST_FAILED]
    ]
    if len(mine) > MOST_FAILED:
        rows.append(row(STYLE, "note", MORE.format(tool=run.tool, n=len(mine) - MOST_FAILED)))
    if warned := len(ours) - len(mine):
        rows.append(row(STYLE, "note", WARNED.format(tool=run.tool, n=warned)))
    if elsewhere := len(found) - len(ours) - sum(unjudged.values()):
        rows.append(row(STYLE, "note", ELSEWHERE.format(tool=run.tool, n=elsewhere)))
    if unjudged:
        paths = ", ".join(sorted(unjudged))
        said = NOT_JUDGED.format(tool=run.tool, n=sum(unjudged.values()), paths=paths)
        rows.append(row(STYLE, "note", _one_line(said)))
    if ignored:
        rows.append(row(STYLE, "note", IGNORED.format(tool=run.tool, n=ignored)))
    return rows or [row(STYLE, "passed", CLEAN.format(tool=run.tool, n=len(run.files)))]


# W5: a tool's settings files - one the turn changed where the run is or above it (or above a
# file it checks) changes what it checks: said beside what it found. In a file other tools
# share, its own part: pyproject's [tool.ruff] and [tool.ruff.*] tables, setup.cfg's [mypy].
# shortcut: by its tables' lines - a dotted key outside them (`tool.ruff.x = 1` under [tool])
# is not seen; read the TOML if such a key is met.
_SETTINGS = {
    "ruff": ("ruff.toml", ".ruff.toml", "pyproject.toml"),
    "mypy": ("mypy.ini", ".mypy.ini", "pyproject.toml", "setup.cfg"),
    "eslint": (*_ESLINT_CONFIGS, "package.json"),
    "tsc": ("tsconfig.json", "jsconfig.json"),
}
_PART = {"pyproject.toml": "tool.{tool}", "setup.cfg": "{tool}", "package.json": "eslintConfig"}


def settings_changed(
    run: Run, texts: Mapping[str, tuple[str, str]], gone: Iterable[str] = ()
) -> str | None:
    """The note that `run`'s tool's settings changed this turn (`texts`: each file the turn changed,
    its first before and last after; `gone`: those it deleted); None: they did not."""
    places = [PurePosixPath(run.cwd), *(PurePosixPath(one).parent for one in run.files)]
    places = [PurePosixPath(place.as_posix().casefold()) for place in places]
    for path in sorted({*texts, *gone}):
        named = PurePosixPath(path.casefold())
        if not (
            named.name in _SETTINGS[run.tool]
            or run.tool == "tsc"
            and named.name.startswith("tsconfig.")
            and named.suffix == ".json"
        ):
            continue
        if not any(named.parent == place or named.parent in place.parents for place in places):
            continue
        part = _PART.get(named.name, "").format(tool=run.tool)
        if part and path in texts and _part(texts[path][0], part) == _part(texts[path][1], part):
            continue
        return SETTINGS_CHANGED.format(tool=run.tool, path=path)
    return None


def _part(text: str, name: str) -> list[str]:
    """The lines of `text`'s [name] and [name.*] tables, [name-*] sections (INI: `[mypy-x.*]`) -
    or, in JSON, every line where `name` is a key's (package.json's `eslintConfig`: all of it
    from there on, its end unread)."""
    out, inside = [], False
    for line in text.splitlines():
        head = line.strip()
        if head.startswith("["):
            title = head.lstrip("[").split("]")[0].strip()
            inside = title == name or title.startswith((f"{name}.", f"{name}-"))
        elif f'"{name}"' in head:
            inside = True
        if inside:
            out.append(line)
    return out
