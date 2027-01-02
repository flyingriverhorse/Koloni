"""The files a command line runs as its programs, by the names in it, and what they hold: what Full
auto's judge is shown of them (`RiskJudgeMixin`) and what a line's key holds - out of
`app.agent.risk_judge_mixin`."""

import glob
import hashlib
import json
import os
import re
import sys
from collections.abc import Sequence
from pathlib import Path, PurePosixPath
from typing import NamedTuple

from sqlalchemy import func, literal_column, select

from app import git
from app.agent.ctx import Ctx
from app.checked import ledger, proof
from app.db.models import Conversation, FileChange, Run, ToolCall
from app.judge import LONE, risk_judge
from app.judge.outside_read import TEMP_NAMES
from app.llm import raw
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
    `x.py`) - is not hashed (a known limit of the judge's). `rivals`: names no text is shown of,
    each of which may be what runs where it is there."""

    names: list[str]
    exact: bool
    rivals: Sequence[str] = ()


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


# A script's path with a space in it, as cmd takes it in quotes: nothing in it cmd gives a meaning.
_SPACED = re.compile(r"(?i)(?=[^ ]+ )[\w.: -]*\\[\w.:\\ -]*\.(?:bat|cmd)")


def _first_of(code: str) -> _Files:
    """A shell's code (`bash -lc ./x.sh`, `powershell -c "& .\\x.ps1"`, `cmd /c .\\x`): the file
    its first word names, where it is one of the folder's - shown, never the whole of it."""
    words = [word.strip("'\"") for word in _words(code.strip("'\""))]
    first = (words[1:2] if words[:1] in (["&"], ["."]) else words[:1]) or [""]
    return _by_path(first[0], False) if _pathlike(first[0]) else _NONE


def _by_path(name: str, exact: bool) -> _Files:
    """A program by its path (`.\\x`), which may be a binary of that name too - on Windows whatever
    else it runs by that name."""
    names = _endings(name, _RUN_ENDINGS)
    rivals = planted.RUNNABLE if sys.platform == "win32" else (".exe", ".com")
    return _Files(names, exact, [name + one for one in rivals] if names[1:] else [])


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
            inner = [f"{module}.py", f"{module}/__init__.py", f"{module}/__main__.py"]
            # (a compiled one goes before m.py: m.pyd, m.cp312-win_amd64.pyd, m.abi3.so)
            built = [f"{module}{one}" for one in (".pyd", ".*.pyd", ".so", ".*.so")]
            return _Files(inner, exact, built) if module else _NONE
        if _inline(program, word, interpreter):
            if interpreter or _ENCODED.fullmatch(word):
                return _NONE
            code = next(rest, "")
            first = _first_of(code)
            # (cmd runs a text in quotes whole where it is a file's name, else its first word)
            whole = program == "cmd" and _SPACED.fullmatch(code)
            return _Files([code, *first.names], False, first.rivals) if whole else first
        if program in ("powershell", "pwsh") and _FILE.fullmatch(word):
            return _Files([next(rest, "")], exact)
        if word.startswith("-") or program == "cmd" and word.startswith("/"):
            exact = exact and _loads_nothing(program, word)
            if word in _VALUED or word.lower() in _VALUED:
                next(rest, None)
            continue
        ending = _NODE_ENDINGS if node else _PYTHON_ENDINGS if python else ("",)
        # (a folder's package.json may name another file than its index.js)
        return _Files(_endings(word, ending), exact, [f"{word}/package.json"] if node else [])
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
        return _by_path(words[0], True)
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


# What a shell may read in a name: another file than the one of that very name then runs.
_ALTERED = re.compile(r"[`^\[\]*?~$%!(){}'\"<>]")


def _may_run(root: Path, command: str, cwd: str) -> tuple[list[Path], bool]:
    """Each file there that `command` may run as its program (`_named_file`), and whether one found
    alone is all of what it runs. None by a name a shell may read as another (`_ALTERED`)."""
    # (`node x.js; npm test`: the `;` touches the name)
    words = [word.rstrip(";").strip("'\"") for word in _words(command)]
    words = words[1:] if words[:1] in (["&"], ["."]) else words  # (PowerShell's call)
    names, exact, rivals = _files(words) if words else _NONE
    if any(map(_ALTERED.search, names)) or any(map(far_or_device, [cwd, *names])):
        return [], False
    others = [one for rival in rivals for one in glob.glob(rival, root_dir=root / cwd)]
    # (sh takes a `\\` out of a name: `bash ev\\il.sh` runs evil.sh)
    others += [name.replace("\\", "") for name in names if "\\" in name]
    found: dict[Path, None] = {}
    for name in [*names, *others]:
        try:
            path = (root / cwd / name).resolve()
            # (by its own spelling: on macOS's case-blind disk `makefile` would find Makefile)
            if path.is_file() and path.name in os.listdir(path.parent):
                found[path] = None
        except (OSError, ValueError):
            continue
    if any(path.name == "__main__.py" for path in found):  # (a package's: `python -m pkg`)
        found = {path: None for path in found if path.name != "__init__.py"}
    return list(found), exact


def _named_file(root: Path, command: str, cwd: str, temp: bool = False) -> tuple[Path | None, bool]:
    """The file `command` (run in `cwd` of `root`: the project, or a copy of it) runs as its
    program (`_files`: `node x.js`, `node x`, `python -m x`, `./x.sh`, `bash x.sh`, `powershell
    -File x.ps1`, `.\\x`, the first word of a shell's code, make's Makefile, a Dockerfile, a
    package.json), its full path - a file in `root` -, and whether it is all of what the line runs
    (`_Files.exact`). (None, False): none found, or two that may be the one (`.\\y` with y.cmd and
    y.bat: each shell looks in its own order) - and, never looked up, where `cwd` or the name is a
    share's or a device's (`far_or_device`: a share would be dialled). `temp`: one in this
    machine's temporary folder too."""
    found, exact = _may_run(root, command, cwd)
    homes = [root.resolve(), *(Path(one).resolve() for one in _temp_places() if temp)]
    if len(found) != 1 or not any(map(found[0].is_relative_to, homes)):
        return None, False
    if found[0].suffix.lower() in (".exe", ".com", ".pyd", ".so"):  # (no text)
        return None, False
    # (a package's __main__.py: its __init__.py runs first - `python -m pkg`)
    return found[0], exact and found[0].name not in ("__main__.py", "__init__.py")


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
# A part after which which file a later name is is not known: one that goes to another folder,
# wherever it says so (`\cd x`, `eval 'cd x'`). Anything else that may change what runs marks it.
_ELSEWHERE = re.compile(
    r"(?i)(?<![\w./-])(?:cd|chdir|sl|pushd|popd|(?:set|push|pop)-location)(?![\w-])"
)
# What may stand before a program on its part of the line: variables set for it, `time`, `env`.
_BEFORE = re.compile(r"\s*(?:(?:(?:time|env)|\w+=(?:[^\s'\"]|'[^']*'|\"[^\"]*\")*)\s+)+")
# A program by a variable that is handed a script as PowerShell or cmd is (`& $ps5 -File x.ps1`,
# `& $c /c x.bat`): which program it is is not known, the file it is handed is.
_BY_VARIABLE = re.compile(
    r"""(?i)^\s*(?:&\s*)?(?:"\$\{?[\w:]+\}?"|\$\{?[\w:]+\}?)(?=\s(?:[^'"]*\s)?(-file|/[ck])\s)"""
)
# A part that is git's alone: it moves no shell, whatever it says (`git commit -m 'cd x'`).
_GITS = re.compile(r"\s*git\s[^|(){}`]*")
# A part that goes on over its line's end: sh's `\` there, a pipe that begins the next line.
_GOES_ON = re.compile(r"\\[\r\n]|[\r\n][ \t]*\|")


# A folder a line gives a variable as it begins, whole and in double quotes: PowerShell's
# `$t = "C:\x";` (no `&&`: its `=` takes in what follows) and sh's `t="$TEMP/x" &&` (Git Bash has
# Windows' TEMP and TMP); only by a name that means nothing to a shell (`$home`, zsh's `path`).
# shortcut: one in other quotes or none, or given after another command, is not read; add it if met.
_BELOW = r"(?:[\\/][\w.][\w. -]*)+"
_HOLDS = re.compile(
    r"\s*(\$)?((?:[A-Za-z]|(?i:tmp|temp|dir|work|base|root))\d?)(?(1)[ \t]*=[ \t]*|=)"
    r"\"((?:[A-Za-z]:|(?i:\$env:(?:te?mp|userprofile|(?:local)?appdata))"
    r"|\$(?:TE?MP|TMPDIR|HOME)|\$\{(?:TE?MP|TMPDIR|HOME)\})?"
    rf"{_BELOW})\"[ \t]*(;|&&|\r?\n)\s*+(?!\|)"
)
# What such a line may do with the file a variable of it names before it runs it, which gives that
# variable no other value: reads it into another, changes its text there, writes it back.
_KEEPS = re.compile(
    r"""(?i)\s*(?:\$\w+\s*=\s*(?:get-content|gc)(?:\s+(?:-raw|-path|"?\$\w+"?))+"""
    r"""|(\$\w+)\s*=\s*\1(?:\.replace\(\s*'[^']*'\s*,\s*'[^']*'\s*\))+"""
    r"""|set-content\s+(?:-path\s+)?"?\$(?P<into>\w+)"?\s+(?:-value\s+)?\$\w+(?:\s+-(?:nonewline|encoding\s+\w+))*)"""
    r"""[ \t]*(?:;|\r?\n)\s*"""
)
_JOINED = re.compile(r"(?i)(=\s*)join-path +(\$env:te?mp) +([\"'])([\w.-]+)\3")


def _held_known(root: Path, line: str) -> str:
    """`line` past the folders it begins by giving variables (`_HOLDS`), with each in place of its
    variable where a path in double quotes starts with it, up to the end of the first command that
    does more than read (`first_run`) past what keeps them (`_KEEPS`); a script's own path by the
    variable alone too. As it is where one may be another by then: given twice,
    named but to read it, a block, PowerShell's `trap` or `--%`, a quote before it, none replaced -
    or where the path is there without the folder too: a shell to which the line's beginning says
    nothing runs that."""
    rest, held = _JOINED.sub(r'\1"\2/\4"', line, count=1), dict[str, str]()
    while found := _HOLDS.match(rest):
        powershell, name, folder, end = found.groups()
        ours = folder.lower().startswith("$env:") == bool(powershell)
        again = name.lower() in map(str.lower, held) or name in TEMP_NAMES
        if again or "$" in folder and not ours or powershell and end == "&&":
            return line
        folder = re.sub(r"^\$\{?(TE?MP)\b\}?", r"$env:\1", folder)
        held[name] = command_facts.folders_known(f'"{folder}"')[1:-1]  # (as it is there)
        rest = rest[found.end() :]
    kept = ""
    while (found := _KEEPS.match(rest)) and (not found["into"] or found["into"] in held):
        kept, rest = kept + found[0], rest[found.end() :]
    at = command_facts.first_run(rest)
    if re.search(r"[(){}`]", flat(rest, True)[:at]) or re.search(r"(?i)\btrap\b|--%", rest):
        return line
    was, rest = rest[:at], rest[at:]
    runs = was
    for name, folder in held.items():
        path = re.compile(rf'(?<!\S)"\${name}({_BELOW})"(?!\S)')
        if PurePosixPath(folder).suffix.lower() in _SCRIPT_ENDINGS:
            # (never where it is given another: `$p =`, `$p +=`, `$p, $q =`)
            path = re.compile(
                rf"""(?<!\S)(?:"\${name}"|\${name})()(?=;|\s*$|\s+[-\w*./"'$>&|](?!=))"""
            )
        # (`\\d+`: a pattern's digit)
        read = re.compile(
            rf"\${name}(?=[\\/](?!=)|[\";|\r\n]|\s+(?!(?i:in)\b)[-\w*.\"$](?!=)|\s*$)|\\{name}(?=[+?{{)\]])"
        )
        if re.search(rf"(?i)(?<!\w){name}(?!\w)", read.sub("", kept + path.sub("", runs) + rest)):
            return line
        for one in path.finditer(runs):
            if "'" in runs[: one.start()] or one[1] and os.path.lexists(Path(root, one[1])):
                return line
        runs = path.sub(lambda one, folder=folder: f'"{folder}{one[1]}"', runs)
        rest = read.sub("$_", rest)  # (`rm -r $tmp` moves no TMP: `folders_known`)
    return kept + runs + rest if runs != was else line


def _line_files(root: Path, command: str, cwd: str) -> list[tuple[str, Path, bool]]:
    """The first MOST_SHOWN files a line's parts run as their programs (`_named_file`), in order and
    each once - in any stage of a pipe, and one handed to a program a variable names
    (`_BY_VARIABLE`) -: its part's words, the file, and whether anything KOLONİ does not know to
    only read stands before it or beside it (it may be another by the time it runs: the judge is
    told) - a part, a pipe's stage, a bracket or a backtick (in a command of several lines, on any:
    a here-document's `$(...)` runs first), a variable or `time` before the program, what runs on
    beside one sent behind (`x.sh & cp a x.sh`). None named like a secret. The look ends
    after a `cd` (`_ELSEWHERE`): which file a name is is not known there. One in the temporary
    folder too, by its variable or not (`folders_known`), or below one the line holds in a variable
    of its own (`_held_known`)."""
    found: dict[Path, tuple[str, bool]] = {}
    command = _held_known(root, command)
    # (PowerShell and sh read `%TEMP%` as a folder of that name)
    if "%" not in command or not (far_or_device(cwd) or any(Path(root, cwd).glob("%*%"))):
        command = command_facts.folders_known(command)
    changed = bool(
        re.search(r"[\r\n]", command)
        and (re.search(r"[{}()`]", flat(command, True)) or _GOES_ON.search(command))
    )
    line = hidden(_THROWN.sub(" ", command), True)
    parts = commands._CHAIN.split(line)
    for at, (part, joined) in enumerate(
        zip(parts, [*commands._CHAIN.findall(line), ""], strict=True)
    ):
        stages = list(map(shown, part.split("|")))
        if not (whole := shown(part).strip()):
            continue
        odd = bool(re.search(r"[{}()`]", flat(whole, True)))
        shapes = [commands._filters(flat(stage, True)) for stage in stages]
        for on, stage in enumerate(stages):
            before = _BEFORE.match(stage)
            called = _BY_VARIABLE.sub(
                lambda by: "powershell" if by[1][0] == "-" else "cmd",
                stage[before.end() :] if before else stage,
            )
            path = _named_file(root, called, cwd, temp=True)[0]
            if not path or is_secret(_said(root, path)):
                continue
            beside = (
                changed
                or odd
                or before is not None
                or not all(shapes[1:on] + shapes[on + 1 :])
                or on > 0
                and not only_reads(stages[0])
                or joined == "&"
                and any(one.strip() and not only_reads(shown(one)) for one in parts[at + 1 :])
            )
            words, marked = found.get(path, (" ".join(stage.split()), False))
            if path in found or len(found) < MOST_SHOWN:
                found[path] = (words, marked or beside)
        reads = command_facts.changes_nothing(stages[0]) and all(
            map(command_facts.shapes_text, stages[1:])
        )
        if not reads and _ELSEWHERE.search(whole) and not _GITS.fullmatch(whole):
            break
        changed = changed or not reads
    return [(words, path, may) for path, (words, may) in found.items()]


# A whole line that hands a shell one file's name and nothing else: cmd's `/c .\x.bat`, PowerShell's
# `-c "& .\x.ps1"` or `-File x.ps1`, a POSIX shell's `-c ./x.sh` or `x.sh`. Only a name the shell
# reads as it stands, and as that file: cmd takes a `/` for an option and a `'` for a letter, sh
# takes a `\` out, and all three look for a bare name on PATH (cmd too, as KOLONİ starts it:
# `host.no_cwd_search`). The shell by its bare name: `./cmd` is another.
# shortcut: `& cmd /c .\x.bat` and a name with a space but cmd's keep the fact; add them if a judge
# refuses one for it.
_ONE_FILE = re.compile(
    r"""(?ix)[ ]*(?P<shell>["']?)(?:
      cmd(?:\.exe)?(?P=shell) (?:[ ]+/[adqsu])* [ ]+/[ck]
        [ ]+(?:(?P<a>"?)[\w.:-]*\\[\w.:\\-]*\.(?:bat|cmd)(?P=a)
          | "(?P<spaced>[\w.:\\-][\w.:\\ -]*\.(?:bat|cmd))")
    | (?:powershell|pwsh)(?:\.exe)?(?P=shell)
      (?:[ ]+-(?:nop|noprofile|noni|noninteractive|nologo|(?:executionpolicy|ep)[ ]+\w+))* [ ]+(?:
        -c(?:ommand)? [ ]+(?P<b>["']?)(?:&[ ]+)?[\w.:-]*[\\/][\w.:\\/-]+(?P=b)
      | -f(?:ile)? [ ]+(?P<c>["']?)[\w.:\\/-]+(?P=c))
    | (?:ba|z)?sh(?:\.exe)?(?P=shell) (?:[ ]+-[eilux]+)* [ ]+(?:
        -[eilux]*c [ ]+(?P<d>["']?)[\w.:-]*/[\w.:/-]+(?P=d)
      | (?P<e>["']?)[\w.:/][\w.:/-]*(?P=e))
    )[ ]*"""
)


def _not_as_shown(file: risk_judge.Shown, shell: str) -> bool:
    """Whether a file's text may not be all of what a shell reads in it: cut, one that may change,
    no text, or bytes that are no UTF-8. And a `.ps1` past ASCII with no mark at its start, in
    Windows' own `powershell` (`pwsh` reads UTF-8): it goes byte by byte, where half of an `Ó` is a
    curly quote that ends a string."""
    unsaid = not (file.text.isascii() or file.text.startswith("\ufeff"))
    odd = "\0" in file.text or "\ufffd" in file.text or bool(LONE.search(file.text))
    odd = odd or unsaid and shell == "powershell" and file.path.lower().endswith(".ps1")
    return bool(file.left or file.may_change or odd)


def runs_script(program: str) -> bool:
    """Whether a program opened by itself (computer_open) is a script or runs one: a picture or a
    README opened is no program of the agent's."""
    name = _program(program)
    script = PurePosixPath(program.replace("\\", "/")).suffix.lower() in _SCRIPT_ENDINGS
    return script or name in _SHELLS or bool(_INTERPRETER.fullmatch(name))


def without_handed(
    command: str, files: Sequence[risk_judge.Shown], facts: Sequence[tuple[str, str]]
) -> list[tuple[str, str]]:
    """`facts` without "KOLONİ could not read what this runs: a part hands a line to a shell", where
    that is not so: all the shell is handed is one file's name (`_ONE_FILE`), and the judge is shown
    that file, all of it, as text."""
    command = command_facts.folders_known(command)
    shell = _program((_words(command) or [""])[0])
    one = _ONE_FILE.fullmatch(command)
    if len(files) != 1 or _not_as_shown(files[0], shell) or not one:
        return list(facts)
    # (no file of that name: cmd runs the one its first word names, and hands it the rest)
    spaced = (one["spaced"] or "").replace("\\", "/").rpartition("/")[2]
    if spaced and spaced != files[0].path.rpartition("/")[2]:
        return list(facts)
    part = command_facts.HANDED_PART.partition("{")[0]  # (as it is said of a line in a subfolder)
    return [one for one in facts if one[1] != command_facts.HANDED and not one[1].startswith(part)]


def _git_has(root: Path, commit: str, path: Path) -> bool:
    """Whether `commit` has a file of `root` (a repository's top); not where git does not say."""
    if not (root / ".git").exists():
        return False
    try:
        rel = path.relative_to(root.resolve()).as_posix()
        return git.blob_at(root, commit, rel, MAX_WRITE_BYTES, filters=False) is not None
    except (git.Refused, OSError, ValueError):
        return False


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


# The calls looked through for a file's text, newest first. (31 Dec 2026, live: the copy of a .bat
# written nine calls before was not shown, so "contents nobody can read": the user's own starter
# was never tried.)
MOST_HANDED = 200


def _told(factory, ctx: Ctx, path: Path) -> bool:
    """Whether a file is as an agent of this chat wrote it: all its text stands in what one of their
    calls was handed (a here-string, a here-document, a file tool's text) - for one whose write is
    not on record: outside the project, or a command's own of a moment ago. Any other's text is
    what a tool gave back, not shown.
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
            .join(Run, Run.id == ToolCall.run_id)
            .where(
                Run.conversation_id == ctx.cid,
                ToolCall.status.in_(("succeeded", "failed")),
                ~ToolCall.provider_call_id.startswith(proof.LISTED_CALL),  # (KOLONİ's)
                func.length(ToolCall.arguments) >= len(text),
            )
            .order_by(literal_column("tool_calls.rowid").desc())
            .limit(MOST_HANDED)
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


def _pinned(digest: str, links: str) -> str:
    """A key's digest pinned to the links git tracks where it ran (`link_reads.Tree.digest`): a
    verdict kept for a line does not cover it once a link is re-pointed. As it was where there
    are none."""
    said = f"{digest}\0{links}".encode(errors="surrogatepass")  # (a name git read as no UTF-8)
    return hashlib.sha256(said).hexdigest() if links else digest


def _digest(path: Path) -> str:
    """The digest of all of a file ("" where it cannot be read: gone, say)."""
    try:
        with path.open("rb") as file:
            return hashlib.file_digest(file, "sha256").hexdigest()
    except OSError:
        return ""


def _program_read(path: Path, root: Path) -> tuple[tuple[str, str, int], str]:
    """A program a line runs: its path from `root`, the text of its first PROGRAM_BYTES (a byte that
    is no UTF-8 a lone surrogate, so that it can be cut again by its bytes) and the bytes left - and
    the digest of all of it, which the line's key holds (a change past what is shown is a change
    too, and so is one no write on record made).
    shortcut: the whole file hashed at each judged command; cap it if a big one slows a turn."""
    most = risk_judge.PROGRAM_BYTES
    with path.open("rb") as file:
        read = file.read(2 * most)  # (past the cut: a secret across it is found whole)
    left = max(0, path.stat().st_size - min(len(read), most))
    text = raw.first_bytes(read, most).decode("utf-8", "surrogateescape")
    return (_said(root, path), text, left), _digest(path)
