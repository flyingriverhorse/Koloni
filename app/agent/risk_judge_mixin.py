"""Full auto's judge, its gate (`RiskJudgeMixin`): at Full auto (0.2.1: no command card) a command
that harms, or that KOLONİ found a fact of (`command_facts.line_facts`, and the caller's own), and
any other that is no read nor ordinary, is put to a small model once (`app.judge.risk_judge`): its
"fine" runs it, its "risky" refuses it (the user asks again in words, as in a Claude Code
session), and where it could not look the command runs on its agent's own reading, its row saying
so. A few code limits come first (`_limited`: web off, `.koloni`, KOLONİ itself). A push is not
its: it goes on one key, the push question (0.2.1, `_push_goes`) - run, or refused and its agent
told why, never a card."""

import asyncio
import hashlib
import json
import logging
import os
import re
from collections.abc import Sequence
from functools import partial
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, NamedTuple

from sqlalchemy import func, literal_column, select

from app import git, levels
from app.agent import made_here
from app.agent.cards import _answer
from app.agent.ctx import TERMINAL, Ctx
from app.agent.full_access import users_own
from app.agent.judge_mixin import by_now, unshown_of, with_secrets
from app.agent.judge_room_mixin import JudgeRoomMixin
from app.checked import ledger, proof
from app.db.judge_models import PICK, JudgedRead
from app.db.models import (
    Command,
    Conversation,
    FileChange,
    Message,
    Project,
    Provider,
    Run,
    ToolCall,
    project_of,
)
from app.db.settings_models import app_settings
from app.judge import as_json, masking, no_room, push_ask, push_judge, risk_judge
from app.judge.push_judge import MOVED_PUSH, PUSH_HELD, PUSH_NO  # noqa: F401  (named here too)
from app.judge.risk_judge import NOT_RUN, RUN_AGAIN, as_seen, not_run
from app.llm import raw
from app.llm.providers import ask_once
from app.shell import command_facts, commands, link_reads, planted, secret_set
from app.shell.command_runner import _planted
from app.shell.commands import (
    _INTERPRETER,
    _SHELLS,
    _in_a_shell,
    _program,
    _words,
    harms,
    is_plain,
    is_wrapped,
    only_reads,
    with_cwd,
)
from app.shell.quoting import flat, hidden, shown
from app.teams.roles import LEAD, find_role
from app.teams.team import judge_choices, judge_chosen, judge_pick, would_run
from app.workspace import MAX_WRITE_BYTES, far_or_device, homes, is_secret, project_map

if TYPE_CHECKING:
    from app.agent import AgentRunner

log = logging.getLogger("app.agent")
# Why the judge could not look at a line (0.2.1, no command card: it runs on its agent's own
# reading, and its row says so - `UNLOOKED`): no model to ask, the turn past its token limit, no
# answer to go by, KOLONİ's own look failing.
NO_MODEL = (
    "no judge model answered - choose a Judge model in Settings › When you’re asked, or give a "
    "model the Fast tier"
)
NO_ROOM = "{name} has no room for it now"  # (the advisor's and the candidates' Judge's)
OVER_LIMIT = "the work on this message is past its token limit"
UNLOOKED = no_room.UNLOOKED
# A push refused (0.2.1: no card) - what its agent is told: `push_judge.PUSH_NO` (the push
# question's no) or `PUSH_HELD` (a hold of KOLONİ's own). The holds (`_push_held`, `_push_takes`,
# `_push_goes`):
# A push from an agent's working copy is asked as the Orchestrator's is (0.2.1, the owner): its pin,
# its config's look and what it sends are read in its branch's worktree. Where there is none, git
# has nothing of its work to push - mechanics, said as they are:
COPY_NOT_MADE = (
    "this agent has no working copy yet, so none of its work is committed to push - a push now "
    "would send the project's branch, not its work"
)
COPY_NO_GIT = (
    "this agent's working copy is a copy of the files, not a git worktree of the project: there "
    "is no branch of its work to push from it - its work goes out by take_in"
)
# A push from a working copy of another branch than its own (`_push_takes`: `Copy.branch`) - the
# owner opened another branch's push for his chat with the Orchestrator, not a sub-agent's
# (k-push-3).
COPY_OWN_BRANCH = (
    "an agent's working copy pushes only its own branch: the Orchestrator pushes the project's "
    "branches"
)
# ...said with the forms `push_judge.read` reads, exactly (k-push-2 G106).
NOT_READ_PUSH = (
    "KOLONİ reads only one plain push line, alone, run at the project's top folder: `git push`, "
    "`git push origin`, `git push [-u] origin <branch>` (any branch of the project's by name, "
    "main or master too), `git push --force-with-lease[=<branch>[:<sha>]] origin <branch>` (or "
    "-f, --force; main or master too), `git push [-u] [--force-with-lease] <remote> <branch>` "
    "(the branch checked out; main never forced there), `git push <remote> --delete <branch>`, "
    "`git push <remote> tag <tag>` - or the git tool's push, which never forces - where no form "
    "fits, say in your answer what was not pushed"
)
# The git tool's own push of a branch whose upstream has another name (`feature:develop`): a line
# `push_judge.read` does not read - KOLONİ sends a branch under its own name alone.
# shortcut: read `<branch>:<other>` (the pin already sends `<sha>:refs/heads/<name>`) once a user
# needs such a push at Full auto; `refused`'s upstream and origin looks hold to one name today.
NOT_READ_TOOL_PUSH = (
    "the git tool's push here sends the branch to its upstream, a branch of another name, and "
    "KOLONİ sends a branch at Full auto only under its own name - so nothing was sent: the user "
    "can push it themselves"
)
PUSH_FAILED = "KOLONİ's look at this push failed (on its log)"
WORDS_MOVED_PUSH = (
    "the user wrote while KOLONİ read their words for this push - the same push may be asked again"
)
# A push that went where the judge could not look (`_push_goes`): on the record and its row, said
# plainly (the owner, 19 Dec 2026).
NOT_LOOKED_PUSH = (
    "KOLONİ's judge could not look at this push ({why}): it went on the Orchestrator's own "
    "reading of the user's words"
)
# ...and said once a turn in the chat, as such lines may come one after another.
NOT_ASKED_LINE = (
    "Full auto's judge could not be asked in this answer: {why}. Each command it would look at "
    "runs on the agent's own reading; its row says so."
)
CHANGED = "the program it runs changed while it was looked at"
# (its "fine" was to words of the user's that changed while it read them - asked once more)
WORDS_MOVED_RISK = "the user wrote while KOLONİ's judge was reading"
LATE = "it did not answer in time"
UNREAD = "its answer could not be read"
FAILED = "it could not be asked"
NOT_LOOKED = "KOLONİ's own look at this command failed (on its log)"
NO_REASON = risk_judge.NO_REASON
# A line the judge would have looked at, run with its switch off (Settings): on its row.
JUDGE_OFF = "not judged: Full auto's judge is off"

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


# A path a tool call names (`_secret_step`): its JSON's path keys (`risk_judge.PATH_KEYS`).
_PATH_IN = re.compile(rf'"(?:{"|".join(risk_judge.PATH_KEYS)})"\s*:\s*"((?:[^"\\]|\\.)*)"')


def _secret_step(head: str) -> bool:
    """Whether an earlier tool call names a secret file - KOLONİ's own file tools' or a CLI's
    (`.env`, a key; out of a project a store's name too): what it wrote is never shown again.
    shortcut: by the path keys of its first `EARLIER_READ` characters; a patch naming one in its
    text is shown as written - read the patch's paths if one is seen to pass."""
    from app.judge.outside_read import outside_secret
    from app.workspace import is_secret

    return any(
        is_secret(one) or outside_secret(one) for one in map(_unquoted, _PATH_IN.findall(head))
    )


def _unquoted(found: str) -> str:
    """A JSON string's text (`_secret_step`); as found where its escapes are not JSON's."""
    try:
        return json.loads(f'"{found}"')
    except ValueError:
        return found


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


def _named_file(root: Path, command: str, cwd: str) -> tuple[Path | None, bool]:
    """The file `command` (run in `cwd` of `root`: the project, or a copy of it) runs as its
    program (`_files`: `node x.js`, `node x`, `python -m x`, `./x.sh`, `bash x.sh`, `powershell
    -File x.ps1`, `.\\x`, the first word of a shell's code, make's Makefile, a Dockerfile, a
    package.json), its full path - the first that is a file in `root` -, and whether it is all
    of what the line runs (`_Files.exact`). (None, False): none found - and, never looked up, where
    `cwd` or the name is a share's or a device's (`far_or_device`: a share would be dialled)."""
    # (`node x.js; npm test`: the `;` touches the name)
    words = [word.rstrip(";").strip("'\"") for word in _words(command)]
    words = words[1:] if words[:1] in (["&"], ["."]) else words  # (PowerShell's call)
    names, exact = _files(words) if words else _NONE
    if any(map(far_or_device, [cwd, *names])):
        return None, False
    home = root.resolve()
    for name in names:
        try:
            path = (root / cwd / name).resolve()
            # (by its own spelling: on macOS's case-blind disk `makefile` would find Makefile)
            if (
                name
                and path.is_relative_to(home)
                and path.is_file()
                and path.name in os.listdir(path.parent)
            ):
                # (a package's __main__.py: its __init__.py runs first - `python -m pkg`)
                return path, exact and path.name != "__main__.py"
        except (OSError, ValueError):
            continue
    return None, False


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
    `cd`, a value or a name set, a block, a dot-sourced file, a `git switch` (`_ELSEWHERE`)."""
    found: dict[Path, tuple[str, bool]] = {}
    changed = False
    for part in commands._CHAIN.split(hidden(_THROWN.sub(" ", command))):
        first, *stages = map(shown, part.split("|"))
        if not (whole := shown(part).strip()):
            continue
        path = _named_file(root, first, cwd)[0]
        beside = changed or any(not commands._filters(flat(stage)) for stage in stages)
        if path and not is_secret(path.relative_to(root.resolve()).as_posix()):
            words, before = found.get(path, (" ".join(first.split()), False))
            if path in found or len(found) < MOST_SHOWN:
                found[path] = (words, before or beside)
        lost = any(map(_ELSEWHERE.match, [first, *stages])) and not only_reads(whole)
        lost = lost or bool(re.search(r"[{}()]", flat(whole)) or commands._RENAMES.search(whole))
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
    rel = path.relative_to(root.resolve()).as_posix()
    return (rel, head.decode("utf-8", "replace"), left), _digest(path)


def _refused(judged: object) -> bool:
    """Whether a command's record of the judge is its refusal - not a push's (`not_pushed`: the
    push question's, or KOLONİ's hold) nor a code limit's (`not_run`), which no cap counts."""
    return (
        isinstance(judged, dict)
        and judged.get("kind") == "risk"
        and judged.get("verdict") == "refuse"
        and not judged.get("not_pushed")
        and not judged.get("not_run")
    )


def _looked(what: str, unread: list[tuple[str, str]], fallback, look, *args):
    """`look(*args)` - a look of KOLONİ's own at what an agent made: its line, the disk it names -,
    or, where it raised, `fallback` and an `unread` fact into `unread` (`command_facts.look_cut`):
    an agent's input may break such a look (a file held unreadable, a word a parser chokes on), and
    then its line is asked, never run as "could not look" (B1 of the s3a fix round)."""
    try:
        return look(*args)
    except Exception:
        log.warning("KOLONİ's own look at %s failed", what, exc_info=True)
        if (fact := command_facts.look_cut(what)) not in unread:
            unread.append(fact)
        return fallback


def _first_look(
    command: str,
    cwd: str | None,
    root: Path,
    known: bool,
    unread: list[tuple[str, str]],
) -> tuple[bool, bool, bool]:
    """KOLONİ's first look at a line (`_risk_judging`): whether git runs where another repository
    may stand (`risk_judge.git_below`: a folder below, one not known, a bare root), whether it
    harms (`harms`) and whether it only reads - each, where an input broke it, as fails closed
    (`_looked`). Blocking."""
    command = command_facts.read_cut(command)  # (A7: a longer line is told so, and asked)
    line = with_cwd(command, cwd)
    where = cwd if known else None
    below = _looked("git", unread, True, risk_judge.git_below, command, where, root)
    harm = bool(_looked("words", unread, True, harms, line, False))
    return below, harm, _looked("words", unread, False, only_reads, command) and not below


def _held(
    root: Path, command: str, cwd: str | None, project: str | None
) -> tuple[dict, list[tuple[str, str]]]:
    """What a harm names as it is on the disk before the judge is asked (`as_seen`: the gate holds
    a "fine" to it, K3), and the facts of it: where a path it names goes through a link, every
    such landing (`link_reads.landings`: an in-project one too - a path that is a junction to `src`
    deletes `src`; C2 of the s3a fix round), and a look an input broke (`_looked`: held as
    not so - the gate's look then differs, and the line does not run). Blocking."""
    told: list[tuple[str, str]] = []
    held = _looked(
        "held", told, {"on_disk": False, "leads_at": ""}, as_seen, root, command, cwd, project
    )
    if held["on_disk"] is False:
        top = Path(project) if project else None
        landed = _looked("held", told, [], link_reads.landings, command, root, cwd or ".", top)
        named = [f"{piece} lands at {where}" for piece, where in landed or []]
        if named:
            told.append(("lands", command_facts.LANDS.format(names=command_facts._said(named))))
    return held, told


def _roots(root: Path, ctx: Ctx) -> list[Path]:
    """Where a line works and the project it is of (a working copy's: both are no place outside)."""
    return [root, *([Path(ctx.root)] if ctx.root else [])]


def _facts_of(facts: Sequence[tuple[str, str]]) -> dict:
    """What a record keeps of the facts the judge was told: their sentences ("KOLONİ saw") - masked
    as its `why` is (a secret in a path, in a CLI's reason) and cut (R3 of the s3a fix round)."""
    most = risk_judge.FACT_CHARS
    kept = [masking.masked(raw.hidden(sentence))[:most] for _kind, sentence in facts]
    return {"facts": kept} if facts else {}


class _Seen(NamedTuple):
    """What of a line besides it the judge goes by: where it runs (`root`, `cwd`), the file it
    runs by its name (`_named_file`; None: none found, or its folder no fact), that program as
    shown where an agent wrote it (`_risk_line`), its digest ("": none), and what the same agent
    did before it in the turn (`_risk_earlier`)."""

    root: Path
    cwd: str | None  # (None: no fact - `_risk_judged`'s `known`)
    path: Path | None
    program: tuple[str, str, int] | None
    digest: str
    earlier: list[str]
    leads: str = ""  # (where a path it names lands through a link: `link_reads.leads_away`)
    links: str = ""  # (the links git tracks here that lead away: `link_reads.tracked_away`)
    made: dict[str, str] = {}  # (the files it deletes that an agent wrote: `made_here.on_record`)
    files: Sequence[tuple[Path, str]] = ()  # (each it is shown of, `_line_files`, and its digest)


def _asked(
    said: dict[str, list[str]],
    command: str,
    most: int,
    cwd: str | None,
    by: str,
    seen: _Seen,
    facts: Sequence[tuple[str, str]],
    files: Sequence[risk_judge.Shown],
) -> str:
    """The judge's one message of a line (`_risk_asked`), its first `most` characters shown, what
    it reads masked (`raw.hidden`)."""
    program, few = seen.program, risk_judge.SHORT_CHARS
    return risk_judge.prompt(
        said,
        {
            "command": raw.hidden(command[:most] + (" …cut" if len(command) > most else "")),
            "where": raw.hidden(cwd) if cwd else "not known",
            "by": by,
            **({"links": raw.hidden(seen.links[:few])} if seen.links else {}),
            **({"leads": raw.hidden(seen.leads[:few])} if seen.leads else {}),
            **({"facts": [[kind, raw.hidden(one)] for kind, one in facts]} if facts else {}),
        },
        seen.earlier,
        (raw.hidden(program[0]), raw.hidden(program[1]), program[2]) if program else None,
        files=[one._replace(path=raw.hidden(one.path), text=raw.hidden(one.text)) for one in files],
    )


def _shorter(
    said: dict[str, list[str]],
    command: str,
    cwd: str | None,
    by: str,
    seen: _Seen,
    facts: Sequence[tuple[str, str]],
    files: Sequence[risk_judge.Shown],
) -> tuple[str, Sequence[tuple[str, str]]]:
    """`_asked` of a line longer than SHORT_CHARS cut there, and the facts as they then are; "" for
    a line no longer."""
    most = risk_judge.SHORT_CHARS
    if len(command) <= most:
        return "", facts
    cut = ("cut", risk_judge.CUT.format(length=len(command), most=most))
    less = [cut, *(one for one in facts if one[0] != "cut")]
    return _asked(said, command, most, cwd, by, seen, less, files), less


def _pinned(digest: str, links: str) -> str:
    """A key's digest pinned to the links git tracks where it ran (`link_reads.Tree.digest`): a
    verdict kept for a line does not cover it once a link is re-pointed. As it was where there
    are none."""
    said = f"{digest}\0{links}".encode(errors="surrogatepass")  # (a name git read as no UTF-8)
    return hashlib.sha256(said).hexdigest() if links else digest


class RiskJudgeMixin(JudgeRoomMixin):
    """The part of `AgentRunner` that asks Full auto's judge whether a command is risky
    (`_risk_judged`)."""

    async def _limited(
        self: "AgentRunner",
        ctx: Ctx,
        command: str,
        cwd: str | None,
        urls: Sequence[str] = (),
        root: Path | None = None,
    ) -> dict | None:
        """A line one of KOLONİ's few code limits keeps from running (`command_facts.limit`: web off
        on the Tools page, a reach of KOLONİ's own data or its port, a change of its code or of
        KOLONİ's own in `.koloni`, a stop of KOLONİ; and a path that lands there through a link,
        `command_facts.lands_in_koloni`) - its runtime folder or a `.koloni` taken whole too where
        no judge is told (`takes_root`, `takes_whole`: at Full access, and a CLI on its own check)
        -, as its record
        (`not_run`); None for none. Never the judge's to lift.
        `root`: where it works (the project, or its copy). Off the event loop."""
        off, runtime = set(self._off()), self.settings.runtime_root
        why = await asyncio.to_thread(
            command_facts.limit_at, command, cwd, off, urls, root, runtime, self.settings.port
        )
        if not why and (ctx.own_check or self._full_access(ctx)):
            held = await asyncio.to_thread(command_facts.takes_root, command, cwd, root, runtime)
            why = command_facts.KOLONI_DATA if held else ""
            if not why and await asyncio.to_thread(
                command_facts.takes_whole, command, cwd, root or Path(ctx.folder), runtime
            ):
                why = command_facts.KOLONI_REACH
        if not why:
            return None
        held = not_run(why, NOT_RUN + command_facts.way_out(why, command))
        if homes.cli_home():  # (agy's: is it held only as its home is not the user's?)
            with homes.users_home():
                if await self._limited(ctx, command, cwd, urls, root) is None:
                    held["told"] += f" {homes.not_the_users()}"
        return held

    async def _risk_judged(
        self: "AgentRunner",
        ctx: Ctx,
        command: str,
        cwd: str | None,
        root: Path,
        context: Sequence[tuple[str, str]] = (),
        *,
        exempt: bool,
        known: bool = True,
        tool: bool = False,
        program: tuple[str, str, int] | None = None,
        read: str | None = None,
    ) -> dict | None:
        """Full auto's judge of `command` (run in `cwd` of `root`, the project or the copy it works
        in; 0.2.1: no command card): the record its command runs or is refused by - None, not
        judged: it runs. It has three ends: the model's "fine" runs it; its "risky" refuses it, its
        agent told so (`risk_judge.REFUSED`) - the user asks for it again in words; where it
        could not look - no judge model, a failed, late or unreadable answer, every judge refused
        for room, the turn past its token limit, KOLONİ's own look failing - it runs on the agent's
        own reading, its record "unasked" saying why (`UNLOOKED`). It is told what KOLONİ found on
        its own look (`command_facts.line_facts` of the line, and `context`: the caller's own - a
        copy's, a branch's, a CLI's reason, a folder) and judges every line that harms (`harms`) or
        has a fact of the caller's; any other is let by where it only reads, is ordinary, the
        user's own test command (`_risk_judging`).
        Not judged: `exempt` (a skill's script they allowed, a role that runs no command), the
        judge's switch off (Settings: it runs, as with a checker off), a chat with no project. A
        code limit is the caller's, before this (`_limited`). A push (`push_judge.pushes`) is not
        the judge's (0.2.1): in a chat with a project it goes on
        one key, the push question (`_push_goes`) - run, or refused and its agent told why
        (`_push_refused`); one from a working copy git holds no branch of is refused first
        (`_push_held`). `tool`: the git tool's line - its push looks again as it
        runs (`_git_pinned`), its stage is ordinary (`risk_judge.tool_stage`). `known`:
        False where `cwd` is no fact (a CLI's folder not known, or its model's word): no program is
        read, nothing is kept for its line. `program`: the one it runs, as the judge is shown it,
        where the caller knows it (a skill's script, in KOLONİ's store). `read`: the line as
        KOLONİ's look at its words reads it, where that is not `command` (that script's own place
        in the store is no path outside the project: `_limits_read`)."""
        read = read or (tool and risk_judge.tool_stage(command)) or command
        pushes = push_judge.pushes(command) and self._push_judged_on(ctx)
        if pushes and (held := self._push_held(ctx)):
            return self._push_refused(held)[1]
        if exempt:
            return None
        if pushes:
            try:
                return (await self._push_goes(ctx, command, cwd, (root, known), ("", None), tool))[
                    1
                ]
            except asyncio.CancelledError:
                raise
            except Exception:
                log.warning("run %s: KOLONİ's look at a push failed", ctx.run_id, exc_info=True)
                return self._push_refused(PUSH_FAILED)[1]
        facts = list(context)
        try:
            unread: list[tuple[str, str]] = [*command_facts.too_long(command)]
            line = with_cwd(command_facts.read_cut(read), cwd)
            runtime = self.settings.runtime_root
            found = await asyncio.to_thread(
                _looked,
                "words",
                unread,
                [],
                command_facts.line_facts,
                line,
                _roots(root, ctx),
                runtime,
            )
            if len(command) > command_facts.MOST_READ:  # (read over the windows: past its cut)
                found = [one for one in found if one[0] != "own_data"]
                found += await asyncio.to_thread(
                    _looked,
                    "words",
                    unread,
                    [],
                    command_facts.holds_data,
                    read,
                    cwd,
                    root,
                    runtime,
                )
            facts = list(dict.fromkeys([*found, *unread, *context]))
            # (a line KOLONİ found a fact of is asked - C1 of the s3a fix round)
            judged = await self._risk_judging(
                ctx, command, cwd, root, known, facts, bool(facts), program, tool
            )
            return self._risk_refuses(ctx, judged)
        except asyncio.CancelledError:
            raise
        except Exception:  # (Q1: KOLONİ's own failing - a bug; what an input breaks is `_looked`'s)
            log.warning("run %s: Full auto's judge failed", ctx.run_id, exc_info=True)
            record = {"kind": "risk", "verdict": "unasked", "why": "", "model": "", "looked": False}
            return self._unlooked(ctx, {**record, **_facts_of(facts)}, NOT_LOOKED)

    def _unlooked(self: "AgentRunner", ctx: Ctx, record: dict, why: str, say: bool = True) -> dict:
        """A line the judge could not look at (`why`), as it runs: on its agent's own reading, its
        record "unasked" saying so (`UNLOOKED`; `unjudged`: `why` alone, for the lines that count
        such commands, `no_room.unlooked_why`) - never kept for the turn -, and said in the chat:
        the answer's one line of such commands, each reason once (`_unasked_said`; R1 of the s3a
        fix round - a late, unreadable or failed answer, KOLONİ's own look failing, as no room;
        `say` False: said already as `NOT_ASKED_LINE`)."""
        if say:
            self._unasked_said(ctx.cid, ctx.run_id, why)
        said = UNLOOKED.format(why=why)
        return {**record, "verdict": "unasked", "why": said, "unjudged": why, "looked": False}

    def _full_access(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether `ctx`'s turn goes at Full access (`app.levels`): its chat at that level, read
        anew at each step (a level changed meanwhile counts), in an answer the user started and is
        there for (`full_access.users_own`) and still at work - an agent that outlives it goes at
        Full auto (`_answer_over`), as a To-do task's turn does (`_todo_turns`); never while
        KOLONİ runs elevated."""
        if ctx.run_id in self._todo_turns or ctx.run_id in self._answer_over:
            return False
        with self._factory() as session:
            conversation = session.get(Conversation, ctx.cid)
            run = session.get(Run, ctx.run_id)
            if conversation is None or conversation.permission_mode != levels.FULL_ACCESS:
                return False
            own = run is not None and run.status not in TERMINAL and users_own(session, run)
        return own and not levels.elevated()

    def _not_judged(self: "AgentRunner", ctx: Ctx) -> str:
        """Why no judge is asked in `ctx`'s turn now, said on the step's row ("" - one is): its
        chat at Full access (`levels.NOT_JUDGED`), or Full auto's judge switched off in Settings
        (`JUDGE_OFF`). The one reading of both for every judge but the push question's
        (`_push_leave` reads the level alone: its switch never held a push)."""
        if self._full_access(ctx):
            return levels.NOT_JUDGED
        with self._factory() as session:
            return "" if app_settings(session).full_auto_judge else JUDGE_OFF

    def _push_judged_on(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether a push in `ctx`'s turn goes the push question's way (`_push_goes`): in a chat
        with a project - whatever Full auto's judge's switch says (the push question is a push's
        own key, never the judge's: 0.2.1)."""
        with self._factory() as session:
            conversation = session.get(Conversation, ctx.cid)
            return conversation is not None and project_of(session, conversation) is not None

    def _push_held(self: "AgentRunner", ctx: Ctx) -> str:
        """Why a push is refused whatever else is said of it, "" for none: one from a working
        copy not made yet (`COPY_NOT_MADE`) or made of files, no branch's worktree (`COPY_NO_GIT`)
        - mechanics: git there holds nothing of its work. A push from a branch's worktree is asked
        as any push is (`_push_takes` reads it there)."""
        if (owner := self._works_in(ctx)) is None:
            return ""
        copy = self._copies.get(owner)
        if copy is None:
            return COPY_NOT_MADE
        return "" if copy.branch and copy.push_at is not None else COPY_NO_GIT

    @staticmethod
    def _push_refused(
        why: str,
        model: str = "",
        no: bool = False,
        pr: bool = False,
        push: dict | None = None,
        said: dict | None = None,
    ) -> tuple[str, dict]:
        """A push refused (0.2.1: never a card): `push_judge.refusal` - the push question's no
        (`no`, `model` answered it; `said`: its own fields, kept as `judge_said`) or KOLONİ's hold,
        told as one that says how to send it where its why does (`push_judge.tells_a_way`, a line
        not read); `pr`: a pull request's; `push`: what was looked at, for the
        answer's end line (`_not_pushed_said`)."""
        again = why in (NOT_READ_PUSH, WORDS_MOVED_PUSH)
        named = (said or {}).get("named") or ()
        record = push_judge.refusal(why, model, no, pr, again, push, named)
        return "", {**record, "judge_said": said} if said else record

    async def _push_takes(
        self: "AgentRunner",
        ctx: Ctx,
        command: str,
        cwd: str | None,
        root: Path,
        found: tuple[str, dict | None],
        known: bool,
        remote: bool = False,
        tool: bool = False,
        held: dict | None = None,
    ) -> dict | str:
        """What a push line is, as the push question names it and KOLONİ pins it
        (`push_judge.read`: a plain push of the branch checked out, a force push of it, main by
        name; `special`: a delete, a tag, a branch to another remote), run at the top of where its
        agent works - the project, or its branch's worktree (`_push_held`) -, its repository as
        `push_judge.refused` (`refused_special`) reads it against the start there (the answer's,
        `_git_start`; a worktree's own, `Copy.push_at`), the answer's secrets looked for in what it
        sends: what was looked at (the root, the branch, its commit - `push_judge.moved` compares
        them as it runs). Else why it is refused, in KOLONİ's words: a line it cannot read
        (`NOT_READ_PUSH`; the git tool's own, `NOT_READ_TOOL_PUSH`), a hold of `refused`'s.
        `remote`: origin itself asked too (`push_judge.refused`'s) - only once the question said
        yes, or could not look (`_push_goes`): before, nothing reaches origin. `held` gets, of a
        push refused after its ref was read, that ref (its refusal's line names it)."""
        read = push_judge.read(command)
        copy = self._copies.get(self._works_in(ctx) or "")
        top = str(copy.root) if copy is not None else ctx.root
        if (
            read is None
            or not known
            or cwd not in ("", ".")
            or top is None
            or found[1] is not None
            or os.path.normcase(os.path.realpath(root)) != os.path.normcase(os.path.realpath(top))
        ):
            other = tool and read is None and ":" in command  # (`<branch>:<its upstream's name>`)
            return NOT_READ_TOOL_PUSH if other else NOT_READ_PUSH
        start = (
            copy.push_at if copy is not None else (self._git_at.get(ctx.run_id) or {}).get("push")
        )
        secrets = secret_set.checked(self.given_spellings(ctx.run_id))
        needles = [form for one in secrets for form in (one.encode(), one.encode("utf-16-le"))]
        seen: dict = {}
        if read.remote != "origin" or bool(read.tag) or read.delete:
            why = await asyncio.to_thread(
                push_judge.refused_special, root, read, start, needles, seen, remote
            )
        else:
            why = await asyncio.to_thread(
                push_judge.refused,
                root,
                read.word,
                start,
                needles,
                seen,
                read.force,
                remote,
                read.lease,
            )
        if not why and copy is not None:  # (and the project's git as the answer began)
            at = (self._git_at.get(ctx.run_id) or {}).get("push")
            why = await asyncio.to_thread(push_judge.project_moved, copy.project, at)
        # (its own branch, by making - whatever HEAD is on there, and whatever else held it: never
        # told as a way. A copy of files, with no branch, never gets here: `_push_held`)
        if copy is not None and copy.branch and seen.get("branch", copy.branch) != copy.branch:
            why = COPY_OWN_BRANCH
        if why:
            log.info("run %s: a push is refused: %s", ctx.run_id, why)
            if held is not None and seen.get("to"):
                held.update(seen)
            return why
        if copy is not None and seen.get("branch") == copy.branch:  # (its own, by making)
            seen["in_hand"] = True
        # (another remote is one more fact the question names - its name and the address git
        # resolves -, and the user's sentence must name it: no list of addresses run before, as
        # in the owner's own session. An agent that re-points a remote in an earlier answer is not
        # caught here: the question and the record show the address)
        return seen

    async def _push_goes(
        self: "AgentRunner",
        ctx: Ctx,
        command: str,
        cwd: str | None,
        place: tuple[Path, bool],
        found: tuple[str, dict | None],
        tool: bool = False,
    ) -> tuple[str, dict]:
        """Ask about the exact push, then check it against the remote and the latest user words.
        A newly discovered branch, secret name or extra commit can change the question.
        Keep the facts and the judge's answer on the record used to pin the push.
        Where the judge could not look: a force push, main, a tag, a delete, another remote or
        another branch than the one open is refused; an ordinary push of the branch open goes on
        the Orchestrator's own reading (`unjudged`, `NOT_LOOKED_PUSH`). Files named like secrets
        are shown to the judge and on the record, never refused in code (the owner, 21 Dec 2026)."""
        root, known = place
        held: dict = {}
        pushed = await self._push_takes(ctx, command, cwd, root, found, known, tool=tool, held=held)
        if isinstance(pushed, str):
            return self._push_refused(pushed, push=held or None)
        asked = await self._push_leave(ctx, pushed)
        pushed = pushed | (asked.facts or {})
        if asked.no:
            log.info("run %s: a push is refused: %s", ctx.run_id, asked.no)
            no, seen = not asked.held, await with_secrets(pushed, asked.secrets)
            return self._push_refused(asked.no, asked.model, no, push=seen, said=asked.said)
        again = await self._push_takes(
            ctx, command, cwd, root, found, known, remote=True, tool=tool
        )
        if isinstance(again, str):
            return self._push_refused(again, push=pushed)
        sent = ("branch", "tip", "force", "main", "remote", "address", "to", "tag", "delete")
        if any(again.get(one) != pushed.get(one) for one in (*sent, "sends", "drops", "open")):
            return self._push_refused(MOVED_PUSH, push=pushed)
        if again.get("empty"):  # (a force push drops nothing there, whatever the old address held)
            again["drops"] = None
        # (the secrets it sends as origin itself says what it holds - this repository's refs of it
        # are files any script may write: one it was not shown is asked again, shown it; the s3a
        # fix round, the sibling's finding (b)) - and so are commits it was not shown where the
        # remote says it holds none (origin at a new, empty address, the old one's refs still here)
        if asked.not_looked != levels.NOT_JUDGED and (  # (Full access: no question to ask again)
            more := await asyncio.to_thread(unshown_of, again, asked)
        ):
            asked = await self._push_leave(ctx, {**again, **more})
            if asked.no:
                seen = await with_secrets(again | (asked.facts or {}), asked.secrets)
                return self._push_refused(
                    asked.no, asked.model, not asked.held, push=seen, said=asked.said
                )
        push = {**again, **(asked.facts or {})}  # (what it was shown, kept: its row says it)
        record: dict = {"kind": "risk", "verdict": "fine", "model": asked.model, "push": push}
        record |= {"secrets": list(asked.secrets)} if asked.secrets else {}
        record |= {"by": ctx.name or ctx.role} if ctx.depth else {}
        if (leave := asked.leave) is None:
            record |= {"why": "", "looked": False, "unjudged": asked.not_looked}
            log.info("run %s: a push goes unjudged: %s", ctx.run_id, asked.not_looked)
        else:
            # shortcut: between this look (and `push_judge.moved`'s as it starts) and git's own
            # start there is a moment no look covers - a word typed then, or a ref moved, is not
            # seen
            if not self._push_words_still(ctx, asked.digest):
                return self._push_refused(WORDS_MOVED_PUSH, push=push)
            record |= self._judges_yes(ctx, leave)
        pin = push_judge.pinned(record) or ()  # (what KOLONİ runs: what was looked at, by its sha)
        return "", {**record, "ran_as": " ".join(("git", "push", *pin)) if pin else None}

    def _judges_yes(self: "AgentRunner", ctx: Ctx, leave: push_ask.Leave) -> dict:
        """A push's or a pull request's record of the judge's yes (`_push_goes`, `_pr_judged`): its
        quote and why as it gave them (a model's words: masked, cut), whether a standing word, the
        kinds it said the sentence names (`named`), and whether the answer is a woken one."""
        woken = self._words_start(ctx)[1]
        return {
            "quote": masking.masked(leave.quote)[: risk_judge.WHY_CHARS],
            "source": "message",
            "woken": woken,
            "standing": leave.standing,
            "why": masking.masked(leave.why)[: risk_judge.WHY_CHARS],
            "named": list(leave.named),
            "looked": True,
        }

    async def _pr_judged(self: "AgentRunner", ctx: Ctx, push: dict) -> tuple[str, dict] | None:
        """A pull request at Full auto on one key (0.2.1) - take_in's, whose push is KOLONİ's own
        `git.push_one` of the card's work, and the git tool's, of a branch pushed already: the push
        question of `push` (its `pr`, `commits` and `github` given - what is sent, never a pinned
        push of a line's). Its no: refused (`_push_refused`, in a pull request's words). Its yes,
        or no look: what the gate lets run, on record - the judge's quote and why, or why it could
        not look (`unjudged`) - as `pr` (`push_judge.moved` holds no pin to it); kept for the
        answer as gone once it went (`_went`). Whatever Full auto's judge's switch says; None only
        in a chat with no project (`_push_judged_on`): the gate goes as before 0.2.1."""
        if not self._push_judged_on(ctx):
            return None
        if held := self._push_held(ctx):
            return self._push_refused(held, pr=True)
        asked = await self._push_leave(ctx, push)
        if asked.no:
            no, seen = not asked.held, await with_secrets(push, asked.secrets)
            return self._push_refused(asked.no, asked.model, no, True, seen, asked.said)
        pr = {"branch": push["branch"], "into": push["pr"]}
        record: dict = {"kind": "risk", "verdict": "fine", "model": asked.model, "pr": pr}
        record |= {"secrets": list(asked.secrets)} if asked.secrets else {}
        if (leave := asked.leave) is None:
            record |= {"why": "", "looked": False, "unjudged": asked.not_looked}
        elif not self._push_words_still(ctx, asked.digest):
            return self._push_refused(WORDS_MOVED_PUSH, pr=True, push=push)
        else:
            record |= self._judges_yes(ctx, leave)
        return "", record

    def _risk_line(
        self: "AgentRunner",
        ctx: Ctx,
        command: str,
        cwd: str,
        root: Path,
        known: bool,
        below: bool = False,
        judged: bool = False,
        unread: list[tuple[str, str]] | None = None,
        tool: bool = False,
    ) -> tuple[bool, Path | None, tuple[str, str, int] | None, str, bool]:
        """Whether a line is let by unjudged: ordinary (`risk_judge.ordinary`; no git `below`) and
        nothing it runs an agent's (`_planted`); the file it runs as its program (`_named_file`,
        where `known`); that program as the judge is shown it where an agent wrote it (`_agents`);
        its digest whoever wrote it ("": no file found); and whether that file is all the line runs
        (`_Files.exact`). `judged`: an ordinary line judged all the same (for the links git tracks):
        its file is found too, as `_risk_moved` finds it once the judge answered. A file found that
        KOLONİ cannot read (held, denied) is no program shown and no key: its `unread` fact goes
        into `unread`, and the line is judged. `tool`: the git tool's line, whose stage is ordinary
        whatever its files' names hold (`risk_judge.tool_stage`). Blocking."""
        npm = [_program(word) for word in _words(command.strip())[:1]] == ["npm"]  # (npm.cmd)
        # (where it runs and the project's own root - a working copy's base project: `ctx.root` -
        # for the project's own venv's Python; not where `cwd` is no fact)
        here = (root / cwd, Path(ctx.root)) if known and ctx.root else None
        ordinary = not below and (
            (tool and risk_judge.tool_stage(command) != "")
            or risk_judge.ordinary(command, npm_run=True, here=here)
        )
        plain = (
            ordinary
            and _planted(self._factory, ctx.cid, root, command, cwd) is None
            # What `npm test` and `npm run x` run is package.json's - an agent's, where one of
            # its writes of one (or of a lock, a runner's setting) still stands: as npx's reads
            and not (npm and _planted(self._factory, ctx.cid, root, "npx -", cwd))
        )
        path, exact = (
            (None, False)
            if plain and ordinary and not judged or not known
            else _named_file(root, command, cwd)
        )
        if path is None:
            return plain, None, None, "", False
        try:
            shown, digest = _program_read(path, root)
        except (OSError, ValueError):  # (B1: an agent can hold a file unreadable - told, asked)
            rel = path.relative_to(root.resolve()).as_posix()
            fact = ("unread", command_facts.UNREAD_PROGRAM.format(names=as_json(rel)))
            (unread if unread is not None else []).append(fact)
            return False, path, None, "", False
        if not _agents(self._factory, ctx.cid, root, path):
            return plain, path, None, digest, exact
        # (a line that runs an agent's program is judged, its program shown)
        return False, path, shown, digest, exact

    def _made(
        self: "AgentRunner", ctx: Ctx, root: Path, command: str, cwd: str, in_copy: bool
    ) -> tuple[dict[str, str], list[tuple[str, str]]]:
        """What KOLONİ knows of the files a line deletes, where it is sure of them all
        (`made_here`): those on record as an agent's, held to their digests till the judge
        answered, and the fact; or, in a branch's worktree, that it began without them. Blocking."""
        names = made_here.deleted(command, cwd)
        files = (made_here.files_in(root, names) if names else None) or []
        for said, came in ((made_here.MADE, False), (made_here.CAME, True)):
            with self._factory() as session:
                made = made_here.on_record(session, ctx, files, in_copy, came)
            if made and made_here.stand(root, made):
                return made, [command_facts.context_fact("made", said, names=list(made))]
        if files and made_here.since_branch(self._copy_of(ctx), root, names):
            return {}, [command_facts.context_fact("made", made_here.SINCE_BRANCH, names=names)]
        return {}, []

    def _shown_files(
        self: "AgentRunner",
        ctx: Ctx,
        command: str,
        cwd: str,
        root: Path,
        measure: str | None,
        unread: list[tuple[str, str]],
    ) -> tuple[list[risk_judge.Shown], list[tuple[Path, str]], list[tuple[str, str]]]:
        """The files a line's parts run (`_line_files`) as the judge is shown them now, each with
        its digest, and the fact where a part is the project's own measure (`measure`, the user's);
        with it, its script not as git had it as the branch or the turn began (`_words_start`: an
        agent's own commit since hides nothing), or - said only of a branch's start, and not where
        it may change before it runs - as it was. Only one an agent wrote, one git
        has in the project, or the measure's: the text of any other (a fetched `tmp/x.py`) is what
        a tool gave back, not shown. One KOLONİ cannot read goes into `unread`. Blocking."""
        rows, digests, facts = [], [], []
        began = made_here.began(self._copy_of(ctx), root)
        in_project = bool(ctx.root) and root.resolve() == Path(ctx.root).resolve()
        turn = (self._words_start(ctx)[0] or {}).get("head") if in_project else None
        for part, path, may_change in _line_files(root, command, cwd):
            by_agent = _agents(self._factory, ctx.cid, root, path)
            measures = cwd == "." and part == " ".join((measure or "").split())
            commit = began or (measures and turn) or "HEAD"
            same = _as_git_has(root, commit, path) if measures or not by_agent else None
            if not (by_agent or measures) and same is None:
                continue
            try:
                shown_now, digest = _program_read(path, root)
            except (OSError, ValueError):
                rel = path.relative_to(root.resolve()).as_posix()
                fact = ("unread", command_facts.UNREAD_PROGRAM.format(names=as_json(rel)))
                unread.extend([fact] if fact not in unread else [])
                continue
            rows.append(risk_judge.Shown(*shown_now, by_agent, may_change))
            digests.append((path, digest))
            if not measures:
                continue
            said = command_facts.MEASURE.format(part=as_json(part))
            if same is False:
                since = command_facts.TURN_BEGAN if turn else command_facts.LAST_COMMIT
                since = command_facts.BRANCH_BEGAN if began else since
                said += command_facts.NOT_AS_COMMITTED.format(since=since)
            elif same and began and not may_change:
                said += command_facts.AS_COMMITTED.format(since=command_facts.BRANCH_BEGAN)
            facts.append(("measure", said))
        return rows, digests, facts

    async def _risk_judging(
        self: "AgentRunner",
        ctx: Ctx,
        command: str,
        cwd: str | None,
        root: Path,
        known: bool,
        facts: list[tuple[str, str]],
        asked: bool = False,
        given: tuple[str, str, int] | None = None,
        tool: bool = False,
    ) -> dict | None:
        """`_risk_judged`'s work, which may raise (a bug of KOLONİ's: what an input breaks of its
        look is an `unread` fact, `_looked`). A line is judged whatever its words where it harms
        (`harms`), the caller found a fact of its own
        (`asked`: a copy's, a branch's...) or a look of KOLONİ's failed; else it is let by where it
        only reads, is ordinary or the user's own test command, and where git
        tracks no link here that leads away (`_risk_links`)."""
        unread: list[tuple[str, str]] = []
        # (the git tool's commit without its message, which names nothing git touches; a file it
        # stages by its own name, whose links are followed)
        stage = risk_judge.tool_stage(command) if tool else ""
        read = stage if stage.startswith("git commit ") else command
        below, harm, reads = await asyncio.to_thread(_first_look, read, cwd, root, known, unread)
        must = harm or asked or bool(unread)
        with self._factory() as session:
            conversation = session.get_one(Conversation, ctx.cid)
            if project_of(session, conversation) is None:
                return None
        if why := self._not_judged(ctx):  # (Settings' switch off, or the chat at Full access)
            # (R2 of the s3a fix round: the row says nothing was judged, and what KOLONİ saw)
            off = {"kind": "risk", "verdict": "off", "why": why, "model": ""}
            return {**off, "looked": False, **_facts_of(facts)} if must else None
        read = command_facts.read_cut(read)
        links, led, pin = await asyncio.to_thread(
            _looked, "links", unread, ("", "", ""), self._risk_links, ctx, read, cwd, root, known
        )
        must = must or bool(unread)
        if reads and not (links or led or must):
            return None
        with self._factory() as session:
            conversation = session.get_one(Conversation, ctx.cid)
            project = project_of(session, conversation)
            if project is None:
                return None
            own = project_map.own_test(project.test_commands, command, cwd) and not must
            earlier = self._risk_earlier(session, ctx)
            # (anywhere but the project itself - a working copy, a branch's worktree - is a copy)
            in_copy = root.resolve() != Path(project.root_path).resolve()
            measure = project.measure_command
        made: dict[str, str] = {}
        own_copy: list[tuple[str, str]] = []
        if harm and known:
            look = partial(self._made, ctx, root, command, cwd or ".", in_copy)
            made, said = await asyncio.to_thread(_looked, "held", unread, ({}, []), look)
            facts = [*facts, *said]
            if made or not said:  # (`SINCE_BRANCH` says it is its copy)
                look = partial(made_here.in_own, self._copy_of(ctx), root, read, cwd or ".")
                own_copy = await asyncio.to_thread(_looked, "git", unread, [], look)
        plain, path, program, digest, exact = await asyncio.to_thread(
            _looked,
            "program",
            unread,
            (False, None, None, "", False),
            self._risk_line,
            *(ctx, read, cwd or ".", root, known, below, bool(links or led), unread, tool),
        )
        must, program = must or bool(unread), program or given
        own = own and not must
        plain = plain and not must
        exact = exact and not _sees_python_path(command, in_copy)
        # (the user's own test command is theirs - but not where it runs a program an agent wrote)
        if plain and not (links or led) or own and program is None:
            return None
        files: list[risk_judge.Shown] = []
        digests: list[tuple[Path, str]] = []
        if known and not tool and given is None:
            look = partial(self._shown_files, ctx, read, cwd or ".", root, measure, unread)
            files, digests, said = await asyncio.to_thread(
                _looked, "program", unread, ([], [], []), look
            )
            facts = [*facts, *said]
        # (one file, an agent's: shown as it was measured - `risk_judge.prompt`)
        if program and program not in [one[:3] for one in files]:
            files = (
                [risk_judge.Shown(program[0], program[1], program[2], True, False), *files]
                if files
                else []
            )
        elif len(files) == 1 and files[0].by_agent and not files[0].may_change:
            program, files = files[0][:3], []
        # (judged only for the links: its verdict kept for the turn by its words and the list -
        # asked once, again where a link is re-pointed -, never refused for the turn's refusals,
        # run as with the judge off where there is no judge model: `_not_asked`, `_risk_asked`)
        listed = reads or plain
        pin = (
            hashlib.sha256(f"{pin}\0{led}".encode(errors="surrogatepass")).hexdigest()
            if led
            else pin
        )
        # (fails closed: a verdict kept for the turn only where all it runs is known as it is: one
        # plain command, the file found, hashed, all of it, or it runs none of the folder's code -
        # and what KOLONİ found of it: a branch's fact changes in the turn)
        one = is_plain(command) and not is_wrapped(command)
        hashed = bool(digest) and exact and one
        kept = known and (hashed or _no_local_code(root, command, cwd or "."))
        # (and of each file shown as it is: one mended after a refusal is asked anew)
        held = [digest_shown for _path, digest_shown in digests]
        found = "\0".join([*(sentence for _kind, sentence in facts), *held])
        # (a harm's by its words, spaced as they are read, whatever it runs - `rm  -rf src` is the
        # line refused before: its "fine" is never kept, its refusal is - the review of K3)
        words = " ".join(_words(command.strip())) if harm else command.strip()
        key = (
            (words, cwd or "", _pinned(digest if hashed else "", pin), str(root), found)
            if kept or listed or harm
            else None
        )
        record: dict = {"kind": "risk", "verdict": "risky", "why": "", "model": "", "looked": False}
        # (Q1, the owner: a line too long, or words that read like orders - in it, its program, an
        # earlier action, the links - are facts the judge is told, never a refusal of KOLONİ's)
        texts = [one[1] for one in files] or ([program[1]] if program else [])
        look = await asyncio.to_thread(
            _looked,
            "orders",
            unread,
            [],
            risk_judge.look_facts,
            command,
            "\n".join(texts),
            earlier,
            links + led,
        )
        # (`own_copy` is not in `key`: a file more there gets no refused line asked anew)
        facts = list(dict.fromkeys([*facts, *own_copy, *look, *unread]))
        record |= _facts_of(facts)
        settled = self._not_asked(ctx, record, capped=not listed)
        if settled is not None:
            return settled
        where = (cwd or ".") if known else None
        seen = _Seen(
            root, where, path, program, digest, earlier, led, links, made=made, files=digests
        )
        return await self._risk_asked(
            ctx, command, cwd, seen, key, record, facts, listed=listed, harm=harm, files=files
        )

    @staticmethod
    def _risk_links(
        ctx: Ctx, command: str, cwd: str | None, root: Path, known: bool
    ) -> tuple[str, str, str]:
        """What the judge is told of links where a line is judged (`_risk_judging`): the links git
        tracks in `root` that lead away (`link_reads.tracked_away`: "" none) and the digest that
        pins a key to them, and where a path the line names lands (`leads_away` - only in such a
        tree, or as the best-effort look where no git says what the tree holds). Blocking.
        shortcut: where its folder is no fact, paths are followed from the root - a CLI's `cd`
        first is not read."""
        project = Path(ctx.root) if ctx.root else None
        try:
            tree = link_reads.tracked_away(root, project)
        except Exception:  # (fails closed: an index or a `.git` that cannot be read)
            log.warning("run %s: the links git tracks were not read", ctx.run_id, exc_info=True)
            tree = link_reads.closed("the links git tracks here could not be read: none followed")
        if tree is not None and not (tree.said and tree.follow):
            return tree.said, "", tree.digest
        here = (cwd or ".") if known else "."
        led = link_reads.leads_away(command, root, here, project)
        return (tree.said, led, tree.digest) if tree else ("", led, "")

    @staticmethod
    def _risk_earlier(session, ctx: Ctx) -> list[str]:
        """What the same agent did before in the turn (as Claude Code's auto mode's classifier reads
        it): its calls that ended, succeeded or failed - not refused nor turned down - a command, a
        file written or read, a page opened, by name and arguments (`risk_judge.action`), never what
        it gave back -, at most `EARLIER`, oldest first, each's first `EARLIER_READ` characters
        masked - one on a secret file by its path and its texts' lengths only (`_secret_step`)."""
        done = session.execute(
            select(
                ToolCall.id,
                ToolCall.name,
                func.substr(ToolCall.arguments, 1, risk_judge.EARLIER_READ),
            )
            .where(
                ToolCall.run_id == ctx.run_id,
                ToolCall.agent_id == ctx.agent_id,
                ToolCall.status.in_(("succeeded", "failed")),
                ~ToolCall.provider_call_id.startswith(proof.LISTED_CALL),  # (KOLONİ's)
            )
            .order_by(literal_column("tool_calls.rowid").desc())
            .limit(risk_judge.EARLIER)
        ).all()
        return [
            raw.hidden(
                risk_judge.unshown(name, session.get_one(ToolCall, call_id).arguments)
                if _secret_step(head)
                # (a request's headers, what was typed on a page, a key in a send: not shown again)
                else commands.hide_keys(
                    risk_judge.sent(
                        name, (one := session.get_one(ToolCall, call_id)).arguments, one.why_asked
                    )
                )
                if name in risk_judge.SENDS
                else commands.hide_keys(risk_judge.action(name, head))
                if "__" in name
                else risk_judge.action(name, head)
            )
            for call_id, name, head in reversed(done)
        ]

    def _not_asked(self: "AgentRunner", ctx: Ctx, record: dict, capped: bool = True) -> dict | None:
        """A line settled before the judge is asked: a turn past the judge's refusal limits
        (`_turn_refusals`) - each line refused unasked (`risk_judge.CAPPED_WHY`). None: ask the
        judge. Not `capped`: a line judged only for the links git tracks (`_risk_judging`) - asked
        each time, neither refused unasked nor let by for the turn's refusals."""
        if capped and self._turn_refusals(ctx)[2]:
            return {**record, "verdict": "refuse", "why": risk_judge.CAPPED_WHY}
        return None

    def _turn_refusals(self: "AgentRunner", ctx: Ctx) -> tuple[int, int, bool]:
        """`risk_judge.refusals` of this turn's records, by all its agents (read each time), since
        the user's newest word in it: a message of theirs that lands while it works (Send now)
        starts the count again, as a new answer does (S3 of 0.2.1's review) - never an agent's."""
        with self._factory() as session:
            said = session.scalar(
                select(func.max(Message.created_at)).where(
                    Message.run_id == ctx.run_id,
                    Message.role == "user",
                    Message.agent_id.is_(None),
                )
            )
            since = [Command.created_at > said] if said is not None else []
            turn = [
                (at, _refused(judged), started is not None)
                for judged, started, at in session.execute(
                    select(Command.judged, Command.started_at, Command.created_at)
                    .where(Command.run_id == ctx.run_id, *since)
                    .order_by(Command.created_at, literal_column("commands.rowid"))
                )
            ]
            # A judged step of KOLONİ's own tools counts as a command does (0.2.1's k-ag-kartsiz):
            # its refusal ("judged") as one, one that ran ends a row.
            turn += [
                (at, unread == "judged", unread != "judged")
                for unread, at in session.execute(
                    select(JudgedRead.unread, JudgedRead.created_at).where(
                        JudgedRead.run_id == ctx.run_id,
                        JudgedRead.action != PICK,
                        *([JudgedRead.created_at > said] if said is not None else []),
                    )
                )
            ]
        turn.sort(key=lambda one: one[0])  # (stable: a command's rowid order where alike)
        return risk_judge.refusals((refused, ran) for _at, refused, ran in turn)

    def _risk_refuses(self: "AgentRunner", ctx: Ctx, record: dict | None) -> dict | None:
        """The judge's own "risky" (its model looked at the line: `looked`) as it ends (0.2.1: no
        card): its record's verdict "refuse" - the command is not run and its agent is told so; the
        user asks for it again in words. Where the turn's refusals, by all its agents, reach
        `risk_judge.refusals`' limits - 3 in a row (a command that started ends a row), 20 in all,
        read from the turn's records - the agent is told once more, in that refusal's result
        (`capped`: `risk_judge.STOP_TRYING`), to stop trying such commands; each later one is
        refused unasked. The turn's kept verdict stays "risky" (a new record).
        shortcut: two commands judged at once both read the records before either refusal is
        kept - the word to stop may be said twice; hold a count in memory if that is seen."""
        if not (record and record.get("looked") and record["verdict"] == "risky"):
            return record
        row, total, capped = self._turn_refusals(ctx)
        reached = (
            row + 1 >= risk_judge.MOST_REFUSED_IN_A_ROW
            or total + 1 >= risk_judge.MOST_REFUSED_IN_A_TURN
        )
        return {**record, "verdict": "refuse", "capped": reached and not capped}

    def _risk_no_room(self: "AgentRunner", session, ctx: Ctx, picked, project) -> str:
        """Why the judge's model may not be asked now: the turn past its token limit, no room on
        its provider - an agent may bring either about (its own request spends), so its card;
        "" for none. (Full auto's judge itself is always asked: `_judges_now`.)"""
        limit = app_settings(session).turn_token_limit
        if limit and self._turn_spent(session, ctx.run_id)[0] > limit:
            return OVER_LIMIT
        provider = session.get_one(Provider, picked[0].provider_id)
        return (
            "" if self._has_room(session, provider, project) else NO_ROOM.format(name=provider.name)
        )

    def _judges_now(
        self: "AgentRunner",
        session,
        ctx: Ctx,
        conversation: Conversation,
    ) -> tuple[list[tuple[Ctx, str | None, str]], str]:
        """Full auto's judges to ask now, in order, each (as it is asked, its mode, its provider's
        id): the one `judge_pick` picks and after it `no_room.chain`'s. Or none, and why: no model
        (`NO_MODEL`), the turn past its token limit (`OVER_LIMIT`). No reading of a provider's room
        nor the month's budget holds it back (the owner's word, 10 Dec 2026): at a full window it
        spends as agents do."""
        would = would_run(session, find_role(session, LEAD), conversation)
        picked = judge_pick(session, would, self.providers, judge_chosen(session))
        if picked is None:
            return [], NO_MODEL
        limit = app_settings(session).turn_token_limit
        if limit and self._turn_spent(session, ctx.run_id)[0] > limit:
            return [], OVER_LIMIT
        models = no_room.chain(picked, judge_choices(session, would, self.providers))
        return [(*self._on(session, ctx, *one), one[0].provider_id) for one in models], ""

    async def _risk_asked(
        self: "AgentRunner",
        ctx: Ctx,
        command: str,
        cwd: str | None,
        seen: _Seen,
        key: tuple[str, ...] | None,
        record: dict,
        facts: list[tuple[str, str]],
        again: bool = False,
        listed: bool = False,
        harm: bool = True,
        held: dict | None = None,
        files: Sequence[risk_judge.Shown] = (),
    ) -> dict | None:
        """The judge asked (`_risk_asks`) - once a turn for a line with a key and the user's words
        as they are -, what it reads masked (`raw.hidden`), what KOLONİ found in its block
        (`facts`), a line longer than MOST_COMMAND_CHARS shown cut (its `cut` fact says so), and
        one longer than SHORT_CHARS where it is asked a second time. Where no model can be asked
        (`NO_MODEL`) or the turn is past its token limit, it could not look - said once a turn in
        the chat: the line runs, "unasked" (`_unlooked`). Else the judges are asked one by one
        (`_judge_chain`): where every one was refused by its provider for want of room, the line
        runs as with the judge off (`_as_off`); where none gave a verdict for any other reason, it
        could not look. The record names the model that answered (and, one asked
        in place of the first, that one: `instead_of`). A "fine" runs nothing where the user's
        words, gathered again once it answered, are not those it was shown (`_words_still`) - it
        is asked once more of the words now (`again`), and where they changed again, not run
        (`WORDS_MOVED_RISK`); nor where the program it runs changed while it looked (`CHANGED`).
        A "fine" on a harm keeps what it named as it was on the disk as the judge was asked
        (`held`: `on_disk`, `leads_at`): the gate holds it to that as it runs
        (`command_runner._gate_open`). `listed`: a line judged only for the links git tracks,
        which runs where there is no judge model, as with the judge off."""
        by = await asyncio.to_thread(by_now, ctx, self._copy_of(ctx), seen.root, seen.cwd)
        with self._factory() as session:
            conversation = session.get_one(Conversation, ctx.cid)
            project = session.get_one(Project, conversation.project_id)
            said, digest, _leave = self._words_read(session, ctx, project)
            full = (*key, digest, by) if key else None  # (`by`: its branch may have changed)
            cache = self._risk_cache.setdefault(ctx.run_id, {})
            found = cache.get(full) if full else None
            if isinstance(found, dict):
                return found
            judges, why = self._judges_now(session, ctx, conversation)
            if why == NO_MODEL and listed:
                return None
            if why:
                self._koloni_line(ctx.cid, ctx.run_id, NOT_ASKED_LINE.format(why=why))
                return self._unlooked(ctx, record, why, say=False)
        # (a harm's "fine" holds for what it named as it was BEFORE the judge was asked - the gate
        # holds it there; one pinned after the answer let a link made while it read run: K3)
        if harm and held is None:
            held, told = await asyncio.to_thread(_held, seen.root, command, cwd, ctx.root)
            facts = list(dict.fromkeys([*facts, *told]))
            record = {**record, **_facts_of(facts)}
        whole = _asked(said, command, risk_judge.MOST_COMMAND_CHARS, cwd, by, seen, facts, files)
        shorter, less = _shorter(said, command, cwd, by, seen, facts, files)
        got, failed, answered, refused = await self._judge_chain(ctx, judges, whole, shorter)
        record = {**record, **(_facts_of(less) if answered.pop("shorter", False) else {})}
        if got is None and len(refused) == len(judges):
            return self._as_off(ctx, refused, record)
        record = {**record, **answered}
        if got is None:
            return self._unlooked(ctx, record, failed)
        if got["verdict"] == "fine" and not self._words_still(ctx, digest):
            if again:
                return {**record, **not_run(WORDS_MOVED_RISK, RUN_AGAIN)}
            facts = [one for one in facts if one[0] != "made"]  # (written before their new word)
            return await self._risk_asked(
                ctx, command, cwd, seen, key, record, facts, True, listed, harm, held, files
            )
        # ("looked": the model's own verdict on the line as it is)
        record = {**record, **got, "why": raw.hidden(got["why"]), "looked": True}
        if await asyncio.to_thread(self._risk_moved, command, seen):
            return {**record, **not_run(CHANGED, RUN_AGAIN)}
        if got["verdict"] == "fine" and held is not None:
            record |= held
        # (a "fine" on a harm is never kept for the turn: what the turn did since changes it -
        # `rm -rf build` fine once is not after the agent filled `build`)
        if full and not ("on_disk" in record and got["verdict"] == "fine"):
            cache[full] = record
        return record

    @staticmethod
    def _risk_moved(command: str, seen: _Seen) -> bool:
        """Whether what the line runs changed while the judge looked: the file it runs, found anew
        (`_named_file`: a link or a junction set elsewhere meanwhile, one made or taken away), is
        another, or its digest is; or a file it deletes as an agent's own (`made`) was written to,
        or its folder holds one more; or a file it was shown (`files`) is not as it was shown.
        Not for a line whose folder is no fact: nothing was found."""
        if seen.cwd is None:
            return False
        if seen.made and not made_here.stand(seen.root, seen.made):
            return True
        names = made_here.deleted(command, seen.cwd) if seen.made else []
        if names and set(made_here.files_in(seen.root, names) or ()) != set(seen.made):
            return True
        if any(_digest(path) != digest for path, digest in seen.files):
            return True
        path, _exact = _named_file(seen.root, command, seen.cwd)
        return path != seen.path or path is not None and _digest(path) != seen.digest

    async def _risk_asks(
        self: "AgentRunner",
        ctx: Ctx,
        asking: Ctx,
        mode: str | None,
        asked: str,
        room: dict | None = None,
    ) -> tuple[dict | None, str]:
        """The judge's one request (`_judge_once`, `room` with it): its word
        (`risk_judge.verdict`), or None and why - it timed out, failed or said nothing that can be
        read. Stop goes on as Stop."""
        said, failed = await self._judge_once(ctx, asking, mode, asked, room)
        got = risk_judge.verdict(said) if said is not None else None
        return got, failed or ("" if got else UNREAD)

    async def _judge_once(
        self: "AgentRunner",
        ctx: Ctx,
        asking: Ctx,
        mode: str | None,
        asked: str,
        room: dict | None = None,
    ) -> tuple[str | None, str]:
        """One request of a judge of KOLONİ's - Full auto's -, with no tools, in the turn's usage
        (`_own_request`), bounded (`API_SECONDS`, a CLI's `CLI_SECONDS`): what it said, its thinking
        taken off, or None and why - it timed out (`LATE`) or failed (`FAILED`). Stop goes on as
        Stop. Into `room`: where its provider refused this very request for want of room
        (`no_room.refused_for_room`: the client's own class of that answer), "refused" - the reset
        it named (None: none); where it said to ask again in a moment (`ModelUnavailable.retry_in`),
        "retry_in" - its seconds."""
        try:
            try:
                limit = risk_judge.API_SECONDS if mode is None else risk_judge.CLI_SECONDS
                async with asyncio.timeout(limit):
                    said, answer = await ask_once(
                        asking.model, asking.model_name or "", [{"role": "user", "content": asked}]
                    )
            except BaseException:
                self._own_request(ctx, asking, mode, None)  # sent, and not heard out
                raise
            self._own_request(ctx, asking, mode, answer)
        except asyncio.CancelledError:
            raise
        except TimeoutError:
            return None, LATE
        except Exception as exc:
            refused, resets = no_room.refused_for_room(exc)
            if room is not None and refused:
                room["refused"] = resets
            elif room is not None and (wait := getattr(exc, "retry_in", None)) is not None:
                room["retry_in"] = wait
            log.warning("run %s: a judge of KOLONİ's was not answered", ctx.run_id, exc_info=True)
            return None, FAILED
        return _answer(said), ""
