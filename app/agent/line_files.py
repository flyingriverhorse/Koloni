"""The files a command line runs as its programs, by the names in it, and what they hold: what Full
auto's judge is shown of them (`RiskJudgeMixin`) and what a line's key holds - out of
`app.agent.risk_judge_mixin`."""

import hashlib
import json
import os
import re
from pathlib import Path, PurePosixPath
from typing import NamedTuple

from sqlalchemy import func, literal_column, select

from app import git
from app.agent.ctx import Ctx
from app.checked import ledger, proof
from app.db.models import Conversation, FileChange, Run, ToolCall
from app.judge import risk_judge
from app.judge.outside_read import TEMP_NAMES
from app.shell import command_facts, commands, planted
from app.shell.commands import (
    _INTERPRETER,
    _SHELLS,
    _in_a_shell,
    _program,
    _words,
    is_plain,
    is_wrapped,
    only_reads,
)
from app.shell.quoting import flat, hidden, shown
from app.workspace import MAX_WRITE_BYTES, far_or_device, is_secret

# An option word of an interpreter's after which the line holds its code itself (`python -c`,
# `node -e`, `-p`, `-r`): no file of its own runs (`python -m x` is read as its module's file). A
# shell's: a POSIX shell's cluster with c in it (`bash -c`, `bash -lc`), PowerShell's `-Command` /
# `-EncodedCommand` cut short as it takes them, cmd's `/c` `/k` - `bash -e x.sh` runs x.sh.
_INLINE = re.compile(r"-(?:c|e|p|r|-eval|-print)")
_POSIX_INLINE = re.compile(r"-[a-zA-Z]*c[a-zA-Z]*")
_POWERSHELL_INLINE = re.compile(r"(?i)-c|-co\w*|-en\w*|-ec")
_ENCODED = re.compile(r"(?i)-en\w*|-ec")
_FILE = re.compile(r"(?i)-f(?:i(?:le?)?)?")
_PYTHON = re.compile(r"python[\d.]*w?|pyw?")
# Their options that take a value: the word after one is no script.
_VALUED = frozenset(
    {"-X", "-W", "--require", "--import", "--loader", *("-executionpolicy", "-ep", "-ex")}
    | {"-windowstyle", "-version", "-workingdirectory", "-wd", "-configurationname", "-o"}
    | {"-settingsfile", "-psconsolefile", "-configurationfile", "-inputformat", "-outputformat"}
    | {"-custompipename"}
)
# The options of a Python's, a Node's or a POSIX shell's that load no code but the file it is
# handed: with only these (and any of PowerShell's or cmd's but their code) the file found is the
# whole program it runs (`_Files.exact`); any other (`node --require x`, `ruby -I x`, `bash
# --rcfile x`) may load more, and nothing is kept for the line.
_PYTHON_PLAIN = re.compile(r"-[uBOEsSIPqbdvi]+|-OO|-bb|-[XW]\S*")
# Python's options that keep a PYTHONPATH it is given out (-I, -E), alone or in a bundle.
_PYTHON_ISOLATED = re.compile(r"-[uBOEsSIPqbdvi]*[IE][uBOEsSIPqbdvi]*")
_NODE_PLAIN = frozenset({"--no-warnings", "--enable-source-maps", "--trace-warnings"})
# PowerShell's, as it takes them cut short (`-nop`, `-ep`): any other (`-SettingsFile`,
# `-PSConsoleFile`) may load more.
_POWERSHELL_PLAIN = frozenset(
    {"-noprofile", "-nop", "-noninteractive", "-noni", "-nologo", "-executionpolicy", "-ep"}
    | {"-ex", "-exec", "-windowstyle"}
)
# Interpreters that load the folder's own settings or code before the file they are handed
# (bun's bunfig.toml preload, R's .Rprofile): the file is never all they run.
_LOADS_THE_FOLDERS = frozenset({"bun", "rscript"})
_POSIX_PLAIN = re.compile(r"-[abd-zA-Z]+|-o")
# What a name with no ending may be, as its runner looks: Node's, a Python's folder, and a
# program by its path on Windows (PowerShell's `.\x` runs x.ps1, cmd's x.cmd).
_NODE_ENDINGS = ("", ".js", ".mjs", ".cjs", "/index.js")
_PYTHON_ENDINGS = ("", "/__main__.py")
_RUN_ENDINGS = ("", ".ps1", ".cmd", ".bat")
# A bare name with one of these endings is a script of the folder's, whatever runs it.
_SCRIPT_ENDINGS = frozenset({".ps1", ".cmd", ".bat", ".sh", ".py", ".js", ".mjs", ".cjs", ".ts"})
_MAKEFILES = ["GNUmakefile", "makefile", "Makefile"]
# The programs a line keeps a key for by its words alone, with no file of the folder's hashed:
# one plain command of one of these - and, for those told a file to read their settings or
# commands from (`curl -K x`, `wget -i x`), no word of it naming a path in the folder
# (`_READS_NAMED`).
# shortcut: deliberately small - a program goes in only if it never runs the project's code or
# settings (no hooks, plugins, build, pager, ssh command or config it executes: not git, whose
# `-c core.pager=…`, hooks, `submodule foreach` and filters run what they are told, nor gh, which
# runs git); grow it one measured program at a time, else a line with no file hashed is judged
# at every run (git's ordinary lines are never judged: `risk_judge.ordinary`).
RUNS_NO_LOCAL_CODE = frozenset(
    {"curl", "wget", "rm", "rmdir", "del", "mkdir", "md", "cp", "copy", "mv", "move", "ren"}
    | {"chmod", "touch"}
)
_READS_NAMED = frozenset({"curl", "wget"})


class _Files(NamedTuple):
    """The files a line may run as its program, in the order its runner looks, and whether one
    found is all the line runs *by name* (`exact`: no option that loads more, no shell's code
    around it, no settings of the folder's its runner loads first). What that program imports in
    turn - even a file of the folder's beside it shadowing a standard module (`json.py` beside
    `x.py`) - is not hashed (a known limit of the judge's)."""

    names: list[str]
    exact: bool


_NONE = _Files([], False)


def _endings(name: str, endings: tuple[str, ...]) -> list[str]:
    """`name` and, where it has no ending of its own, `name` with each of `endings`."""
    if PurePosixPath(name.replace("\\", "/")).suffix:
        return [name]
    return [name + one for one in endings]


def _pathlike(word: str) -> bool:
    """Whether a program word names a file of the folder: by its path, or a script's ending."""
    suffix = PurePosixPath(word.replace("\\", "/")).suffix.lower()
    return bool(word) and (bool(re.search(r"[\\/]", word)) or suffix in _SCRIPT_ENDINGS)


def _first_of(code: str) -> _Files:
    """A shell's code (`bash -lc ./x.sh`, `powershell -c "& .\\x.ps1"`, `cmd /c .\\x`): the file
    its first word names, where it is one of the folder's - shown, never the whole of it."""
    words = [word.strip("'\"") for word in _words(code.strip("'\""))]
    first = (words[1:2] if words[:1] in (["&"], ["."]) else words[:1]) or [""]
    return _Files(_endings(first[0], _RUN_ENDINGS), False) if _pathlike(first[0]) else _NONE


def _loads_nothing(program: str, word: str) -> bool:
    """Whether an option of `program`'s loads no code of its own (`_PYTHON_PLAIN` and the rest)."""
    if _PYTHON.fullmatch(program):
        return bool(_PYTHON_PLAIN.fullmatch(word))
    if program.startswith(("node", "bun", "deno")):
        return word in _NODE_PLAIN
    if program in ("powershell", "pwsh"):
        return word.lower() in _POWERSHELL_PLAIN
    if program == "cmd":
        return True
    return program in _SHELLS and bool(_POSIX_PLAIN.fullmatch(word))


def _inline(program: str, word: str, interpreter: bool) -> bool:
    """Whether `word` is an option after which the line holds its code (`_INLINE` and the rest)."""
    if interpreter:
        return bool(_INLINE.fullmatch(word))
    if program in ("powershell", "pwsh"):
        return bool(_POWERSHELL_INLINE.fullmatch(word))
    if program == "cmd":
        return word.lower() in ("/c", "/k")
    return bool(_POSIX_INLINE.fullmatch(word))


def _script(words: list[str]) -> _Files:
    """An interpreter's or a shell's line (`_files`): the script it is handed - its first word
    that is no option, or the value of PowerShell's `-File` -, `python -m x`'s module (x.py,
    x/__main__.py), Node's name with no ending; a shell's code by its first word (`_first_of`;
    encoded: none known); _NONE where an interpreter's line holds its code (`_INLINE`)."""
    program = _program(words[0])
    interpreter = bool(_INTERPRETER.fullmatch(program))
    python, node = bool(_PYTHON.fullmatch(program)), program.startswith(("node", "bun", "deno"))
    exact, rest = program not in _LOADS_THE_FOLDERS, iter(words[1:])
    for word in rest:
        if python and word.startswith("-m"):
            module = (word[2:] or next(rest, "")).replace(".", "/")
            return _Files([f"{module}.py", f"{module}/__main__.py"] if module else [], exact)
        if _inline(program, word, interpreter):
            return _NONE if interpreter or _ENCODED.fullmatch(word) else _first_of(next(rest, ""))
        if program in ("powershell", "pwsh") and _FILE.fullmatch(word):
            return _Files([next(rest, "")], exact)
        if word.startswith("-") or program == "cmd" and word.startswith("/"):
            exact = exact and _loads_nothing(program, word)
            if word in _VALUED or word.lower() in _VALUED:
                next(rest, None)
            continue
        ending = _NODE_ENDINGS if node else _PYTHON_ENDINGS if python else ("",)
        return _Files(_endings(word, ending), exact)
    return _NONE


def _plain_tool(words: list[str]) -> _Files:
    """make's, npm's and docker build's line in its plain form alone, whose file is all it runs
    for the line's key: `make [target...]` / `make -f F [target...]` (F, else GNUmakefile,
    makefile, Makefile), `npm run <script>` / `npm test` (the folder's own package.json - npm
    goes up from a folder with none), `docker build [-f F] [-t T] .` (F, else ./Dockerfile). Any
    other option or form - another folder or project (`-C`, `--prefix`, `-w`, another context),
    `npx`, `npm exec`, `yarn node` - is _NONE: its file is not the one it runs.
    shortcut: what a makefile's recipe, a package script or a Dockerfile runs besides is not
    hashed, as what a program imports is not."""
    program, rest = _program(words[0]), words[1:]
    if program == "make":
        named = rest[1:2] if rest[:1] == ["-f"] else []
        targets = rest[2:] if named else rest
        # (`make SHELL=./x`, `CC=./x`: a variable set on the line runs what it names - none)
        if all(not word.startswith("-") and "=" not in word for word in targets):
            return _Files(named or list(_MAKEFILES), True)
    if program == "npm" and (rest in (["test"], ["t"]) or len(rest) == 2 and rest[0] == "run"):
        return _Files(["package.json"], not rest[-1].startswith("-"))
    if program == "docker" and rest[:1] == ["build"] and rest[-1:] == ["."]:
        options = dict(zip(rest[1:-1:2], rest[2:-1:2], strict=False))
        if len(rest) % 2 == 0 and set(options) <= {"-f", "-t", "--file", "--tag"}:
            return _Files([options.get("-f") or options.get("--file") or "Dockerfile"], True)
    return _NONE


def _files(words: list[str]) -> _Files:
    """The files a line may run as its program, and whether one found is all of it: an
    interpreter's or a shell's (`_script`), a program by its path (`.\\x`, `./x.sh`) or a
    script's ending (`x.ps1`), make's, npm's or docker build's in its plain form (`_plain_tool`);
    _NONE for anything else."""
    program = _program(words[0])
    if _INTERPRETER.fullmatch(program) or program in _SHELLS:
        return _script(words)
    if _pathlike(words[0]):
        return _Files(_endings(words[0], _RUN_ENDINGS), True)
    return _plain_tool(words)


def _sees_python_path(command: str, in_copy: bool) -> bool:
    """Whether a Python's line imports what a PYTHONPATH it is given holds before its script: a
    working copy's commands get the copy and its src first (`host.copy_python_path`), and KOLONİ's
    own environment may set one - there a `sitecustomize.py` or `usercustomize.py` an agent wrote
    runs first, so the script found is not all the line runs. Not with -I or -E (alone or in a
    bundle, `-IB`) before what it runs; an option it cannot read leaves it seeing one."""
    words = [word.strip("'\"") for word in _words(command)]
    words = words[1:] if words[:1] in (["&"], ["."]) else words  # (PowerShell's call)
    if not words or not _PYTHON.fullmatch(_program(words[0])):
        return False
    if not (in_copy or os.environ.get("PYTHONPATH")):
        return False
    for word in words[1:]:
        if not word.startswith("-") or word.startswith(("-m", "-c")):
            break
        if _PYTHON_ISOLATED.fullmatch(word):
            return False
    return True


def _said(root: Path, path: Path) -> str:
    """A file's path as it is said: from `root`, or whole where it is not in it."""
    home = root.resolve()
    return (path.relative_to(home) if path.is_relative_to(home) else path).as_posix()


def _named_file(root: Path, command: str, cwd: str, temp: bool = False) -> tuple[Path | None, bool]:
    """The file `command` (run in `cwd` of `root`: the project, or a copy of it) runs as its
    program (`_files`: `node x.js`, `node x`, `python -m x`, `./x.sh`, `bash x.sh`, `powershell
    -File x.ps1`, `.\\x`, the first word of a shell's code, make's Makefile, a Dockerfile, a
    package.json), its full path - the first that is a file in `root` -, and whether it is all
    of what the line runs (`_Files.exact`). (None, False): none found - and, never looked up, where
    `cwd` or the name is a share's or a device's (`far_or_device`: a share would be dialled).
    `temp`: one in this machine's temporary folder too."""
    # (`node x.js; npm test`: the `;` touches the name)
    words = [word.rstrip(";").strip("'\"") for word in _words(command)]
    words = words[1:] if words[:1] in (["&"], ["."]) else words  # (PowerShell's call)
    names, exact = _files(words) if words else _NONE
    if any(map(far_or_device, [cwd, *names])):
        return None, False
    homes = [root.resolve()]
    homes += [Path(place).resolve() for place in _temp_places()] if temp else []
    for name in names:
        try:
            path = (root / cwd / name).resolve()
            # (by its own spelling: on macOS's case-blind disk `makefile` would find Makefile)
            if (
                name
                and any(map(path.is_relative_to, homes))
                and path.is_file()
                and path.name in os.listdir(path.parent)
            ):
                # (a package's __main__.py: its __init__.py runs first - `python -m pkg`)
                return path, exact and path.name != "__main__.py"
        except (OSError, ValueError):
            continue
    return None, False


def _temp_places() -> list[str]:
    """This machine's temporary folder, as the environment says it."""
    said = [os.environ.get(name, "") for name in TEMP_NAMES]
    return [one for one in said if os.path.isabs(one) and not far_or_device(one)]


# The files a line's parts run that the judge is shown, at most (each its first PROGRAM_BYTES).
MOST_SHOWN = 3
# A stream joined to another or thrown away: no file written.
_THROWN = re.compile(
    r"[\d*]?>\s*(?:\$null|/dev/null)(?![\w/\\.])|[\d*]?>&\d(?![\w.])", re.IGNORECASE
)
# A stage after which which file a later name is is not known: another folder, a value or a name
# set, a line run in this shell, another state of git's (but a look at it).
_ELSEWHERE = re.compile(
    r"(?i)\s*(?:\\|(?:command|builtin)\s+(?:-\w+\s+)*)*"  # (past an alias or a function: `\cd`)
    r"(?:(?:cd|chdir|sl|pushd|popd|(?:set|push|pop)-location|source|eval|exec|export|set"
    r"|declare|typeset|iex|invoke-expression|git)(?![\w-])|\.\s|\$|\w+=)"
)


def _line_files(root: Path, command: str, cwd: str) -> list[tuple[str, Path, bool]]:
    """The first MOST_SHOWN files a line's parts run as their programs (`_named_file`), in order and
    each once: its part's words, the file, and whether a part KOLONİ does not know to only read
    stands before it or beside it (it may be another by the time it runs: the judge is told). None
    named like a secret. The look ends where which file a name is can no longer be known: after a
    `cd`, a value or a name set, a block, a dot-sourced file, a `git switch` (`_ELSEWHERE`). One in
    the temporary folder too, by its variable or not (`temp_known`)."""
    found: dict[Path, tuple[str, bool]] = {}
    # (PowerShell and sh read `%TEMP%` as a folder of that name)
    if "%" not in command or not (far_or_device(cwd) or any(Path(root, cwd).glob("%*%"))):
        command = command_facts.temp_known(command)
    changed = False
    for part in commands._CHAIN.split(hidden(_THROWN.sub(" ", command), True)):
        first, *stages = map(shown, part.split("|"))
        if not (whole := shown(part).strip()):
            continue
        path = _named_file(root, first, cwd, temp=True)[0]
        beside = changed or any(not commands._filters(flat(stage, True)) for stage in stages)
        if path and not is_secret(_said(root, path)):
            words, before = found.get(path, (" ".join(first.split()), False))
            if path in found or len(found) < MOST_SHOWN:
                found[path] = (words, before or beside)
        lost = any(map(_ELSEWHERE.match, [first, *stages])) and not only_reads(whole)
        blocks = re.search(r"[{}()]", flat(whole, True))
        lost = lost or bool(blocks or commands._RENAMES.search(whole))
        if lost or path is not None and path.suffix.lower() == ".ps1":  # (run in this PowerShell)
            break
        changed = changed or not only_reads(whole)
    return [(words, path, may) for path, (words, may) in found.items()]


def _as_git_has(root: Path, commit: str, path: Path) -> bool | None:
    """Whether a file of `root` (a repository's top) holds what `commit` has of it, but for its line
    ends; None where git does not say, or has no such file."""
    if not (root / ".git").exists():
        return None
    try:
        rel = path.relative_to(root.resolve()).as_posix()
        held = git.blob_at(root, commit, rel, MAX_WRITE_BYTES, filters=False)
        if held is None:
            return None
        if path.stat().st_size > 2 * MAX_WRITE_BYTES:
            return False  # (over all it could be with its line ends turned)
        now = path.read_bytes()
    except (git.Refused, OSError, ValueError):
        return None
    return held.replace(b"\r\n", b"\n") == now.replace(b"\r\n", b"\n")


def _no_local_code(root: Path, command: str, cwd: str) -> bool:
    """Whether a line runs none of the folder's code, so its words alone may be its key: one
    plain command (`is_plain`, not wrapped nor in a shell), its program bare and one of
    `RUNS_NO_LOCAL_CODE` - and `curl` / `wget` (`_READS_NAMED`: they read what they are told)
    only as `_only_fetches` reads them. `root` and `cwd`: where it runs (no word is looked up
    there now - fails closed)."""
    del root, cwd
    if not is_plain(command) or is_wrapped(command) or _in_a_shell(command):
        return False
    raw = _words(command.strip())
    program = _program(raw[0].strip("'\"")) if raw else ""
    if not raw or _pathlike(raw[0].strip("'\"")) or program not in RUNS_NO_LOCAL_CODE:
        return False
    return program not in _READS_NAMED or _only_fetches(program, raw[1:])


# `curl` / `wget` with none of the folder's code (fails closed): each word after the
# program a plain http(s) address or one of these value-less flags, matched whole - no quote taken
# off - or the one output target (`-o NAME`; wget's `-O NAME`) to a plain file name of the folder it
# runs in. Any other flag, a value glued on, `-K`, `--config`, `-T`, `-d`, `-i`, `-e`, `@file`, a
# quote, `file://`: not so.
_FETCH_FLAGS = {
    "curl": frozenset(
        {"-s", "-S", "-f", "-L", "-I", "-v", "-sS", "-fsS", "-fsSL", "-sSL", "-fL"}
        | {"--silent", "--show-error", "--fail", "--location", "--head", "--verbose"}
        | {"--compressed"}
    ),
    "wget": frozenset(
        {"-q", "-nv", "--quiet", "--no-verbose", "-S", "--server-response", "--spider"}
    ),
}
_FETCH_OUT = {"curl": "-o", "wget": "-O"}
_PLAIN_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.\-]*")


def _only_fetches(program: str, words: list[str]) -> bool:
    """Whether `curl` / `wget`'s words (as written: quotes kept) are each an http(s) address, a
    flag of `_FETCH_FLAGS`, or its output option followed by a plain file name."""
    at = 0
    while at < len(words):
        word = words[at]
        if word == _FETCH_OUT[program] and at + 1 < len(words):
            if not _PLAIN_NAME.fullmatch(words[at + 1]):
                return False
            at += 2
            continue
        if word not in _FETCH_FLAGS[program] and not word.startswith(("http://", "https://")):
            return False
        at += 1
    return True


def _agents(factory, cid: str, root: Path, path: Path) -> bool:
    """Whether `path` (in `root`) is as an agent wrote it - any of its writes on record, of any
    turn of the project's, still stands (`planted.still_written`: not only the newest - E
    written, committed on a branch, E2 written on another and the first checked out again is E,
    the agent's)."""
    rel = path.relative_to(root.resolve()).as_posix()
    with factory() as session:
        found = session.execute(
            select(FileChange.path, FileChange.after_sha)
            .join(Run, Run.id == FileChange.run_id)
            .join(Conversation, Conversation.id == Run.conversation_id)
            .where(
                Conversation.project_id
                == select(Conversation.project_id).where(Conversation.id == cid).scalar_subquery(),
                FileChange.status.in_((*ledger.KEPT, proof.MERGED)),
                func.lower(FileChange.path) == rel.lower(),
            )
            .order_by(FileChange.created_at, literal_column("file_changes.rowid"))
        ).all()
    return bool(planted.still_written(root, found))


def _told(factory, ctx: Ctx, path: Path) -> bool:
    """Whether a file outside the project is as this agent wrote it in the turn: all its text stands
    in what one of its calls was handed (a here-string, a here-document, a file tool's text) - no
    write there is on record. Any other's text is what a tool gave back, not shown.
    shortcut: not one written in pieces, or in another encoding than UTF-8; add them if met."""
    try:
        if path.stat().st_size > MAX_WRITE_BYTES:
            return False
        text = path.read_text("utf-8-sig").strip()  # (its line ends read as `\n`)
    except (OSError, ValueError):
        return False
    with factory() as session:
        handed = session.scalars(
            select(ToolCall.arguments)
            .where(
                ToolCall.run_id == ctx.run_id,
                ToolCall.agent_id == ctx.agent_id,
                ToolCall.status.in_(("succeeded", "failed")),
                ~ToolCall.provider_call_id.startswith(proof.LISTED_CALL),  # (KOLONİ's)
                func.length(ToolCall.arguments) >= len(text),
            )
            .order_by(literal_column("tool_calls.rowid").desc())
            .limit(risk_judge.EARLIER)
        ).all()
    given = [one for said in handed for one in _texts(said)]
    return bool(text) and any(text in one.replace("\r\n", "\n") for one in given)


def _texts(arguments: str) -> list[str]:
    """The texts a call was handed, as they were."""
    try:
        said = json.loads(arguments)
    except ValueError:
        return []
    return [one for one in said.values() if isinstance(one, str)] if isinstance(said, dict) else []


def _digest(path: Path) -> str:
    """The digest of all of a file ("" where it cannot be read: gone, say)."""
    try:
        with path.open("rb") as file:
            return hashlib.file_digest(file, "sha256").hexdigest()
    except OSError:
        return ""


def _program_read(path: Path, root: Path) -> tuple[tuple[str, str, int], str]:
    """A program a line runs: its path from `root`, the text of its first PROGRAM_BYTES and the
    bytes left - and the digest of all of it, which the line's key holds (a change past what is
    shown is a change too, and so is one no write on record made).
    shortcut: the whole file hashed at each judged command; cap it if a big one slows a turn."""
    with path.open("rb") as file:
        head = file.read(risk_judge.PROGRAM_BYTES)
    left = max(0, path.stat().st_size - len(head))
    return (_said(root, path), head.decode("utf-8", "replace"), left), _digest(path)
