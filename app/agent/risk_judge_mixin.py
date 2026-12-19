"""Full auto's judge, its gate (`RiskJudgeMixin`): at Full auto, before a command the list does not
stop runs, a small model is asked once whether it is risky (`app.judge.risk_judge`). Some of the
list's own cards are put to it too, in place of the card: a plain delete, emptying, throw-away or
stop by name in the folder (`_risk_takes`). A push is not its: it goes on one key, the push
question (0.2.1, `_push_goes`) - run, or refused and its agent told why, never a card."""

import asyncio
import hashlib
import logging
import os
import re
from collections.abc import Sequence
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, NamedTuple

from sqlalchemy import func, literal_column, select
from sqlalchemy.exc import IntegrityError

from app import git
from app.agent.cards import _answer
from app.agent.ctx import Ctx, _GateRefused
from app.agent.judge_room_mixin import JudgeRoomMixin
from app.checked import ledger, proof
from app.db.judge_models import JudgeAllowed
from app.db.models import (
    Command,
    Conversation,
    FileChange,
    Project,
    Provider,
    Run,
    ToolCall,
    project_of,
)
from app.db.settings_models import app_settings
from app.judge import masking, no_room, push_ask, push_judge, risk_judge
from app.judge.push_judge import MOVED_PUSH, PUSH_HELD, PUSH_NO  # noqa: F401  (named here too)
from app.llm import raw
from app.llm.model_agy import AgyClient
from app.llm.providers import ask_once
from app.memory import one_line
from app.shell import commands, link_reads, planted, secret_set
from app.shell.command_runner import _planted
from app.shell.commands import (
    _BLOCKS,
    _INTERPRETER,
    _SHELLS,
    _commands_in,
    _hands_on,
    _in_a_shell,
    _program,
    _words,
    danger,
    harm_class,
    harms,
    is_exactly,
    is_plain,
    is_wrapped,
    names_secret,
    only_reads,
    rules_here,
    standing_asked,
    with_cwd,
)
from app.teams.roles import LEAD, find_role
from app.teams.team import judge_choices, judge_chosen, judge_pick, would_run
from app.workspace import far_or_device, in_scratch, project_map

if TYPE_CHECKING:
    from app.agent import AgentRunner

log = logging.getLogger("app.agent")
CARD = risk_judge.CARD
# Its card where it may not be asked now - no model to ask (fails closed, as Claude Code's
# auto mode does where its classifier cannot answer) or the turn past its token limit -, or was
# asked and gave no answer to go by: never a run.
NO_MODEL = (
    "no judge model answered - choose a Judge model in Settings › When you’re asked, or give a "
    "model the Fast tier"
)
NO_ROOM = "{name} has no room for it now"  # (the advisor's and the candidates' Judge's)
OVER_LIMIT = "the work on this message is past its token limit"
NOT_ASKED = "it could not be asked: {why}"
# A push refused (0.2.1: no card) - what its agent is told: `push_judge.PUSH_NO` (the push
# question's no) or `PUSH_HELD` (a hold of KOLONİ's own). The holds (`_push_held`, `_push_takes`,
# `_push_goes`):
CLI_PUSH = (
    "a CLI's own shell sends a push KOLONİ cannot hold to what was looked at - use KOLONİ's git "
    "tool, action push"
)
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
NOT_READ_PUSH = (
    "KOLONİ sends only a push it can read, one a line, run at the project's top folder - the "
    "branch checked out, a force push of it, main, a tag, a delete or another remote by its name: "
    "use the git tool's push"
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
# ...and said once a turn in the chat, as such cards may come one after another.
NOT_ASKED_LINE = (
    "Full auto's judge could not be asked in this answer: {why}. Each command it would look at "
    "asks you."
)
CHANGED = "the program it runs changed while it was looked at"
# A check's command that asks where no card can be put up (the Lead's own copy - a recipe's at
# Ready for you, its branch, Close the story): not run, and the way to have it run said.
NO_CARD_HERE = "no card can be shown here"
MAKE_IT_YOURS = (
    "make it your own test command on the project map (Project page › Tests and git) to have it run"
)
NO_CALL_FOR_CARD = "{why} - and " + NO_CARD_HERE + ": " + MAKE_IT_YOURS
# (its "fine" was to words of yours that changed while it read them - asked once more)
WORDS_MOVED_RISK = "you wrote while KOLONİ's judge was reading: asked again, and you wrote again"
LATE = "it did not answer in time"
UNREAD = "its answer could not be read"
FAILED = "it could not be asked"
NOT_LOOKED = "it could not look at this command"
NO_REASON = risk_judge.NO_REASON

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
    `x.py`) - is not hashed (a known limit of the judge's: `planted_program`'s shortcut)."""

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
    hashed, as what a program imports is not (`planted_program`'s shortcut)."""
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
    words = [word.strip("'\"") for word in _words(command)]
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


def _agents(factory, cid: str, root: Path, path: Path, scratch: bool = True) -> bool:
    """Whether `path` (in `root`) is as an agent wrote it - any of its writes on record, of any
    turn of the project's, still stands (`planted.still_written`: not only the newest - E
    written, committed on a branch, E2 written on another and the first checked out again is E,
    the agent's) - or, with `scratch`, in the agents' scratch, theirs whoever wrote it there
    (`workspace.in_scratch`)."""
    rel = path.relative_to(root.resolve()).as_posix()
    if scratch and in_scratch(rel):
        return True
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


def planted_program(factory, cid: str, root: Path, command: str, cwd: str) -> Path | None:
    """The file `command` runs by its name (`_named_file`) where an agent wrote it (`_agents`):
    its full path. None: no such file, one out of `root`, or the user's own (none on record, or
    changed since). Blocking: off the event loop.
    shortcut: by the line's first file alone - one it imports, or a tool an agent changed but
    did not write, is not seen (the judge's known limits)."""
    path = _named_file(root, command, cwd)[0]
    return path if path is not None and _agents(factory, cid, root, path) else None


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


# Tools whose `run` builds the folder's code and runs it (`cargo run`, `go run .`, `dotnet run`):
# what an agent wrote there is no one file KOLONİ finds, so a rule never lets such a line by.
_BUILDS_AND_RUNS = commands._RUNS_AFTER_DASHES | {("go", "run")}


def _builds_and_runs(command: str) -> bool:
    """Whether a line is one of `_BUILDS_AND_RUNS`'s, by its program and first word."""
    words = [word.strip("'\"") for word in _words(command.strip())]
    return len(words) > 1 and (_program(words[0]), words[1].lower()) in _BUILDS_AND_RUNS


def _never_allowed(command: str, line: str, blind: bool = False) -> bool:
    """Whether a line may never run on the user's Allow on "Not done this turn": a push (forced
    too), a send off this machine (`harms` but no delete or overwrite: `danger`), anything asked at
    every level (`harm_class` "always"; `blind`: agy's line, split blind to quotes as its shell is
    not measured). The whole line, and each of its parts as harm cuts
    them (`_commands_in`: `rm -rf build && git push` pushes); a part not read is never allowed."""
    parts = _commands_in(line, at=_BLOCKS)
    if [commands.UNREAD] in parts:
        return True
    pieces = [" ".join(words) for words in parts if any(words)]
    return _never_one(command, line, blind) or any(_never_one(p, p, blind) for p in pieces)


def _never_one(command: str, line: str, blind: bool) -> bool:
    """`_never_allowed` of one line or part."""
    always = harm_class(line, blind=blind) == "always"
    if push_judge.read(command) is not None or always:
        return True
    return bool(harms(line, False)) and not danger(line, False)


def _refused(judged: object) -> bool:
    """Whether a command's record of the judge is its refusal (Refuse and go on) - not a push's
    (`not_pushed`: the push question's, or KOLONİ's hold), which no cap counts."""
    return (
        isinstance(judged, dict)
        and judged.get("kind") == "risk"
        and judged.get("verdict") == "refuse"
        and not judged.get("not_pushed")
    )


class _Seen(NamedTuple):
    """What of a line besides it the judge goes by: where it runs (`root`, `cwd`), the file it
    runs by its name (`_named_file`; None: none found, or its folder no fact), that program as
    shown where an agent wrote it (`_risk_line`), its digest ("": none), and what the same agent
    did before it in the turn (`_risk_earlier`)."""

    root: Path
    cwd: str | None  # (None: no fact - `_risk_judged`'s `known`)
    path: Path | None
    program: tuple[str, str | None, int] | None
    digest: str
    earlier: list[str]
    leads: str = ""  # (where a path it names lands through a link: `link_reads.leads_away`)
    links: str = ""  # (the links git tracks here that lead away: `link_reads.tracked_away`)


def _pinned(digest: str, links: str) -> str:
    """A key's digest pinned to the links git tracks where it ran (`link_reads.Tree.digest`): a
    Run or "don't ask again" kept for a line does not cover it once a link is re-pointed. As it
    was where there are none: a kept key of before holds."""
    return hashlib.sha256(f"{digest}\0{links}".encode()).hexdigest() if links else digest


def _named_in(root: Path, push: dict, shown: Sequence[str] = ()) -> str:
    """Why a push the push question let go is refused after all, "" for none: the git tool's last
    look of the very commit pinned (`_secret_in_push` by what the remote itself holds) finds a file
    named like a secret the question did not show the judge (`shown`: those it did are the judge's
    to weigh - the owner, 20 Dec 2026), or that look is not read. A delete sends no commit."""
    from app.agent.git_tool_mixin import (  # (a cycle: by `app.agent`)
        FETCH_FIRST,
        SECRET_SAID,
        _secret_in_push,
        _shown,
    )

    if push.get("delete"):
        return ""
    to = {"remote": push.get("remote") or "origin", "to": push["to"], "publish": False}
    try:
        listed, here = git.remote_held(root, to["remote"])
        found = _secret_in_push(root, to, here, push.get("sends") or push["tip"])
    except git.Refused as refused:  # (git's words, or the remote's: one line, cut)
        return one_line(str(refused))[:600] or "what the push would send could not be read"
    # (the one line that makes the names a hold again: `unseen = found`)
    unseen = [one for one in found if raw.hidden(one) not in set(shown)]
    if not unseen:
        return ""
    said = SECRET_SAID.format(_shown(unseen))
    return (
        f"{FETCH_FIRST}; as read now, {said}"
        if listed - here
        else f"{said}, not shown to the judge"
    )


class RiskJudgeMixin(JudgeRoomMixin):
    """The part of `AgentRunner` that asks Full auto's judge whether a command is risky
    (`_risk_judged`)."""

    def _card_on(self: "AgentRunner", call_id: str | None, why: str) -> str:
        """The message a card of KOLONİ's own run goes under (`_run_in_copy`): its agent's spawn
        call's. The Lead has none - its own copy, a recipe's at Ready for you - nor has a call
        whose row is gone: the command is not run, never unasked (`_GateRefused`)."""
        with self._factory() as session:
            call = session.get(ToolCall, call_id) if call_id else None
            if call is not None:
                return call.message_id
        raise _GateRefused(NO_CALL_FOR_CARD.format(why=why))

    async def _tests_judged(
        self: "AgentRunner", ctx: Ctx, run: proof.TestRun, line: str, root: Path
    ) -> tuple[str, dict | None]:
        """KOLONİ's own run of a test line that is not the user's - one the Orchestrator named -
        judged as an agent's own `run_command` is (`_command_call`): Full auto's judge on it in
        `run.cwd` of `root` (`_risk_judged`: its switch, places, prompt and cache; whatever
        fails, its card), its reason - a card, at every level (`_run_in_copy`'s `why`) -, its
        record. The line judged:
        `run.command` where that is ordinary work (the coverage flags KOLONİ adds to `line` are
        its own, no other work); else `line`, as it will run - so its verdict, cache and a Run on
        its card are of one line.
        The user's own line and an approved CI line are not judged when KOLONİ runs them
        (("", None)); an agent's `run_command` of the user's own line is, where it runs a
        program an agent wrote (`_risk_judging`)."""
        if run.yours or run.ci:
            return "", None
        # (where it runs and the project's own root, as `_risk_line` reads it: its venv's Python)
        here = (root / run.cwd, Path(ctx.root)) if ctx.root else None
        plain = await asyncio.to_thread(risk_judge.ordinary, run.command, True, here)
        judged = run.command if plain else line
        reason, record = await self._risk_judged(
            ctx, judged, run.cwd, root, ("", None), exempt=False, shell=self._own_shell(ctx)
        )
        return reason, record

    async def _risk_judged(
        self: "AgentRunner",
        ctx: Ctx,
        command: str,
        cwd: str | None,
        root: Path,
        found: tuple[str, dict | None],
        *,
        exempt: bool,
        known: bool = True,
        shell: str | None = None,
        spends: bool = True,
        cli: bool = False,
        tool: bool = False,
    ) -> tuple[str, dict | None]:
        """Full auto's judge: why `command` (run in `cwd` of `root`, the project or the copy it
        works in) waits for the user on a card though KOLONİ found no reason of its own - asked
        only where none was found (`found`: KOLONİ's reason, and no record - given back as it
        is). ("", record) - it runs, its record "fine";
        ("", None) - not judged; (`CARD`, record "risky") - its card; ("", record "refuse") - not
        run, its agent told so (`risk_judge.REFUSED`).
        Judged in any turn (a To-do task's too); not judged: a line the user lets
        run or KOLONİ asks of anyway (`exempt`: a skill's script they allowed, a disposable
        delete, a reason in a working copy, a role that runs no command), the app's switch off
        (`AppSettings.full_auto_judge`, read at each command; every judge refused for want of
        room is done as that: `_as_off`), one that only reads (and an
        ordinary line: git's at the root alone, `risk_judge.git_below`), their own test
        command (but where the program it runs is an agent's or in the agents' scratch), one asked
        at every level anyway
        (a secret, a file that steers later turns), an ordinary line (`risk_judge.ordinary`, what
        it runs not an agent's: `_planted`), one a narrow "Always run" rule of the chat covers at
        the project's root in a turn that is no job's nor a To-do task's (`_risk_line`: never a
        broad one, `risk_judge.broad_rule`, nor one that runs a program an agent wrote), one they
        said Run to on its card this turn - or not to ask about again here (`JudgeAllowed`). A
        read, an ordinary line or a ruled one is judged all the same, whatever its words, where
        git tracks a link in the folder that leads out of the project or onto a secret or
        `.koloni` in it (`link_reads.tracked_away`) - or, where no git says what the folder holds,
        where a path it names lands so (`link_reads.leads_away`, a best effort); the judge is told
        the list ("links") and where a path it names lands ("leads") of any line, and a key kept
        for its line holds only while the list is the same. A card unasked:
        `risk_judge.risky_unasked` (of the list and where a link leads too: `LEADS_UNASKED`); one
        with no model to ask, `_risk_asked`.
        `tool`: the git tool's line - its push looks again as it runs (`_git_pinned`). `cli`: a
        CLI's own shell's line.
        `spends`: False for a call made inside a CLI's own sub-agent (its Lead's ctx, `under`): it
        never spends its Lead's allowance (`_not_asked`).
        `known`: False where `cwd` is no fact (a CLI's folder not known, or its model's word):
        then no program is read. Nothing is kept for such a line - neither its verdict, nor a Run
        on its card -, nor for one but where the file it runs was found, hashed, and is all it
        runs (`_named_file`), or it runs none of the folder's code (`_no_local_code`): what it
        runs may change unseen, the same words in another folder be another line. A line judged
        only for the links git tracks keeps its verdict for the turn all the same, its folder known
        or not (by its words, the list and where its path leads: never a Run on its card).
        `shell`: the one it runs in where that is KOLONİ's own PowerShell (a `\\` there is no
        escape).
        In a turn at Full auto that is no job's its own "risky" may be refused instead
        (`_risk_refuses`).
        Whatever goes wrong in it but a Stop is its card, never a run nor a refusal.
        As Claude Code's auto mode does, the list's own card that is the judge's to decide
        (`_risk_takes`: a plain delete, emptying, throw-away or stop by name in the folder, in a
        watched turn) is put to it too - its "risky" kept for the turn, never its "fine" nor a Run
        on its card -, and runs only on the model's own "fine", what it names looked at again
        (`risk_judge.on_disk`); any other answer but its "risky" (no verdict, not asked, the switch
        off) gives the card back.
        A push (`push_judge.pushes`) is not the judge's (0.2.1): in a chat with a project, whatever
        the judge's switch says (`_push_judged_on`), it goes on one key, the push question
        (`_push_goes`) - run, or refused and its agent told why (`_push_refused`), never a card; a
        CLI's own push, and one from a working copy git holds no branch of, are refused first,
        whatever else asks (`_push_held`). A reason of KOLONİ's own (`exempt`: one asked at every
        level - Web off, a branch's, a secret's) keeps its card.
        A sub-agent's "fine" in a watched turn holds only in its copy, made before the
        judge looked (`CommandRunner.run`'s `seen`; none made yet: its card)."""
        pushes = push_judge.pushes(command) and self._push_judged_on(ctx)
        if pushes and (held := self._push_held(ctx, cli)):
            return self._push_refused(held)
        if exempt:
            return found
        if pushes:
            try:
                return await self._push_goes(ctx, command, cwd, (root, known), found, tool)
            except asyncio.CancelledError:
                raise
            except Exception:
                log.warning("run %s: KOLONİ's look at a push failed", ctx.run_id, exc_info=True)
                return self._push_refused(PUSH_FAILED)
        try:
            # (the list's own card stays one where the look at it fails: below)
            takes = self._risk_takes(ctx, command, cwd, root, found, known, shell)
            if found != ("", None) and not takes:
                return found
            judged = await self._risk_judging(ctx, command, cwd, root, known, takes, spends)
            if takes and not (judged[1] or {}).get("looked"):
                return found
            # (what it names looked at again once the judge said fine - a link may have been
            # made meanwhile; KOLONİ's own command is looked at once more as it runs: `_gate_open`)
            if (
                takes
                and not judged[0]
                and not await asyncio.to_thread(risk_judge.on_disk, root, with_cwd(command, cwd))
            ):
                return found
            return self._risk_refuses(ctx, *judged)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.warning("run %s: Full auto's judge failed", ctx.run_id, exc_info=True)
            return found if found != ("", None) else (CARD.format(why=NOT_LOOKED), None)

    def _risk_takes(
        self: "AgentRunner",
        ctx: Ctx,
        command: str,
        cwd: str | None,
        root: Path,
        found: tuple[str, dict | None],
        known: bool,
        shell: str | None = None,
        push: bool = False,
    ) -> bool:
        """Whether the list's own card (`found`: its reason, and no record) is Full auto's judge's
        to decide: each harm of the line
        one it takes (`risk_judge.judges`), where it runs a fact (`known`), in a turn the user
        watches - not a To-do task's -, and what it names on the disk where it is written
        (`risk_judge.on_disk`, under `root`). Every turn nobody watches keeps the list as it is.
        `push`: a push's, whose line and
        repository `_push_takes` reads - the turn alone is looked at here."""
        reason, record = found
        line = with_cwd(command, cwd)
        if not (
            reason
            and known
            and record is None
            and ctx.run_id not in self._todo_turns
            and (push or risk_judge.judges(line, shell))
            and (push or risk_judge.on_disk(root, line))
        ):
            return False
        return self._watched(ctx)

    def _watched(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether the user watches this turn: not a To-do task's - where the judge decides in
        place of a card (the list's own, a read outside the project)."""
        return ctx.run_id not in self._todo_turns

    def _push_judged_on(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether a push in `ctx`'s turn goes the push question's way (`_push_goes`): in a chat
        with a project - whatever Full auto's judge's switch says (the push question is a push's
        own key, never the judge's: 0.2.1)."""
        with self._factory() as session:
            conversation = session.get(Conversation, ctx.cid)
            return conversation is not None and project_of(session, conversation) is not None

    def _push_held(self: "AgentRunner", ctx: Ctx, cli: bool) -> str:
        """Why a push is refused whatever else is said of it, "" for none: a CLI's own shell's
        (`CLI_PUSH`: KOLONİ cannot hold what it sends to what was looked at); one from a working
        copy not made yet (`COPY_NOT_MADE`) or made of files, no branch's worktree (`COPY_NO_GIT`)
        - mechanics: git there holds nothing of its work. A push from a branch's worktree is asked
        as any push is (`_push_takes` reads it there)."""
        if cli:
            return CLI_PUSH
        if (owner := self._works_in(ctx)) is None:
            return ""
        copy = self._copies.get(owner)
        if copy is None:
            return COPY_NOT_MADE
        return "" if copy.branch and copy.push_at is not None else COPY_NO_GIT

    @staticmethod
    def _push_refused(
        why: str, model: str = "", no: bool = False, pr: bool = False
    ) -> tuple[str, dict]:
        """A push refused (0.2.1: never a card): `push_judge.refusal` - the push question's no
        (`no`, `model` answered it) or KOLONİ's hold; `pr`: a pull request's."""
        return "", push_judge.refusal(why, model, no, pr)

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
        yes, or could not look (`_push_goes`): before, nothing reaches origin."""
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
            return NOT_READ_TOOL_PUSH if tool and read is None else NOT_READ_PUSH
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
                push_judge.refused, root, read.word, start, needles, seen, read.force, True, remote
            )
        if not why and copy is not None:  # (and the project's git as the answer began)
            at = (self._git_at.get(ctx.run_id) or {}).get("push")
            why = await asyncio.to_thread(push_judge.project_moved, copy.project, at)
        if why:
            log.info("run %s: a push is refused: %s", ctx.run_id, why)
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
        """A push at Full auto on one key (0.2.1, "as it is in a Claude Code session"): what it is
        (`_push_takes`; else refused, saying why), then the push question - the judge model's
        reading of whether the user's own words ask for this very push (`_push_leave`). Its no:
        refused, the agent told why and not to try it again another way in this answer
        (`push_judge.PUSH_NO`) - where the judge could not look, so is a force push, main, a tag, a
        delete or another remote. Its yes, or no look at all at an ordinary push (no judge model,
        a failed or late request, an empty answer: it goes on the Orchestrator's own reading of
        the user's words, and its record says so - `unjudged`, `NOT_LOOKED_PUSH`): what it sends
        is looked at again (`_push_takes`: the question may take seconds; it must be the push
        asked of; only now is origin asked) and for a secret by its name in what it brings in
        (`_named_in`: the git tool's last look; `tool`: its own push, which takes it as it runs);
        on a yes their words are looked at after that last look (`_push_words_still`: a "don't"
        sent meanwhile stops it). What went is kept for the answer once its command ended well
        (`_went`: the next push's question shows it, with the sentence it went on). Its record
        keeps what was looked at (`push`), who pushed (`by`: a sub-agent from its worktree), and
        on a yes the judge's quote and why (`quote`, `source`, `standing`, `why`, `named`): the
        decision log's row of it
        (`decisions._pushed_row`). `place`: where it runs, and whether that is a fact."""
        root, known = place
        pushed = await self._push_takes(ctx, command, cwd, root, found, known, tool=tool)
        if isinstance(pushed, str):
            return self._push_refused(pushed)
        asked = await self._push_leave(ctx, pushed)
        if asked.no:
            log.info("run %s: a push is refused: %s", ctx.run_id, asked.no)
            return self._push_refused(asked.no, asked.model, no=not asked.held)
        again = await self._push_takes(
            ctx, command, cwd, root, found, known, remote=True, tool=tool
        )
        if isinstance(again, str):
            return self._push_refused(again)
        sent = ("branch", "tip", "force", "main", "remote", "address", "to", "tag", "delete")
        if any(again.get(one) != pushed.get(one) for one in (*sent, "sends")):
            return self._push_refused(MOVED_PUSH)
        if not tool and (named := await asyncio.to_thread(_named_in, root, again, asked.secrets)):
            return self._push_refused(named)
        record: dict = {"kind": "risk", "verdict": "fine", "model": asked.model, "push": again}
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
                return self._push_refused(WORDS_MOVED_PUSH)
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

    async def _pr_judged(
        self: "AgentRunner", ctx: Ctx, push: dict, pushes: bool = False
    ) -> tuple[str, dict] | None:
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
        if held := self._push_held(ctx, False):
            return self._push_refused(held, pr=True)
        asked = await self._push_leave(ctx, push)
        if asked.no:
            return self._push_refused(asked.no, asked.model, no=not asked.held, pr=True)
        pr = {"branch": push["branch"], "into": push["pr"]}
        record: dict = {"kind": "risk", "verdict": "fine", "model": asked.model, "pr": pr}
        record |= {"secrets": list(asked.secrets)} if asked.secrets else {}
        # (take_in's push of its card's work, `pushes`: a file named like a secret the judge was not
        # shown is refused - a typed push's rule, `_named_in`; the git tool's sends nothing more)
        root = Path(push["root"])
        if pushes and (named := await asyncio.to_thread(_named_in, root, push, asked.secrets)):
            return self._push_refused(named, pr=True)
        if (leave := asked.leave) is None:
            record |= {"why": "", "looked": False, "unjudged": asked.not_looked}
        elif not self._push_words_still(ctx, asked.digest):
            return self._push_refused(WORDS_MOVED_PUSH, pr=True)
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
        ruled: bool = False,
        below: bool = False,
        judged: bool = False,
    ) -> tuple[bool, Path | None, tuple[str, str | None, int] | None, str, bool]:
        """Whether a line is let by unjudged: ordinary (`risk_judge.ordinary`; no git `below`) or
        by a narrow rule (`ruled`), nothing it runs an agent's (`_planted`; a ruled line's program
        not an agent's either, nor in the agents' scratch: `_agents`), and a ruled line whose
        program runs what its words name (`_hands_on`: an interpreter, a package runner) or that
        builds and runs the folder's code (`_builds_and_runs`) has its file found; the file it
        runs as its program (`_named_file`, where `known`); that
        program as the judge is shown it where an agent wrote it (`_agents`) - its text only where
        a write of an agent's on record made it, never one in the scratch it did not (a command's
        output, a fetched page; text None) -; its digest whoever wrote it ("": no file found); and
        whether that file is all the line runs (`_Files.exact`). `judged`: an ordinary line judged
        all the same (for the links git tracks): its file is found too, as `_risk_moved` finds it
        once the judge answered. Blocking."""
        npm = [_program(word) for word in _words(command.strip())[:1]] == ["npm"]  # (npm.cmd)
        # (where it runs and the project's own root - a working copy's base project: `ctx.root` -
        # for the project's own venv's Python; not where `cwd` is no fact)
        here = (root / cwd, Path(ctx.root)) if known and ctx.root else None
        ordinary = risk_judge.ordinary(command, npm_run=True, here=here) and not below
        plain = (
            (ordinary or ruled)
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
            # (a ruled interpreter's or runner's line whose file is not found - `uv run python
            # x.py`, `npx x` -, or a tool's run that builds the folder's code - `cargo run`, `go
            # run .` - is judged: what it runs is not known. shortcut: what a found file runs in
            # turn - a Makefile recipe's script, a package script - is not looked at)
            unknown = ruled and not ordinary and (_hands_on(command) or _builds_and_runs(command))
            return plain and not unknown, None, None, "", False
        shown, digest = _program_read(path, root)
        written = _agents(self._factory, ctx.cid, root, path, scratch=False)
        if not (written or in_scratch(shown[0])):
            return plain, path, None, digest, exact
        # (a ruled line that runs an agent's program is judged: no rule covers what an agent wrote)
        return False, path, shown if written else (shown[0], None, 0), digest, exact

    async def _risk_judging(
        self: "AgentRunner",
        ctx: Ctx,
        command: str,
        cwd: str | None,
        root: Path,
        known: bool,
        takes: bool = False,
        spends: bool = True,
    ) -> tuple[str, dict | None]:
        """`_risk_judged`'s work, which may raise. `takes`: the list's own card put to the judge -
        no Run on its card nor "don't ask again" is kept for its line, nor its "fine" (what the
        turn did before it changes); its "risky" is, as any line's: not asked again and again."""
        line = with_cwd(command, cwd)
        # (git where another repository may stand: a folder below, or one not known; a bare root)
        below = await asyncio.to_thread(risk_judge.git_below, command, cwd if known else None, root)
        reads = only_reads(command) and not below
        with self._factory() as session:
            conversation = session.get_one(Conversation, ctx.cid)
            if (
                project_of(session, conversation) is None
                or not app_settings(session).full_auto_judge
                or names_secret(line)
                or standing_asked(line, False)
            ):
                return "", None
        links, led, pin = await asyncio.to_thread(self._risk_links, ctx, command, cwd, root, known)
        if reads and not (links or led):
            return "", None
        with self._factory() as session:
            conversation = session.get_one(Conversation, ctx.cid)
            project = project_of(session, conversation)
            if project is None:
                return "", None
            # (a narrow "Always run" rule lets a line by as Claude Code's auto
            # mode does - in a turn the user watches, its folder known; a broad one never)
            narrow = [
                rule.prefix
                for rule in session.scalars(rules_here(conversation))
                if not risk_judge.broad_rule(rule.prefix)
            ]
            # (only its very line - one word more and it is another task, its
            # program's options or a file it is told to load -, at the project's root - the same
            # words in another folder run another file -, in a turn the user watches: not a To-do
            # task's, which may run with nobody there)
            ruled = (
                known
                and (cwd or ".") == "."
                and ctx.run_id not in self._todo_turns
                and any(is_exactly(command, one) for one in narrow)
            )
            project_id = project.id
            own = project_map.own_test(project.test_commands, command, cwd)
            earlier = self._risk_earlier(session, ctx)
            # (anywhere but the project itself - a working copy, a branch's worktree - is a copy)
            in_copy = root.resolve() != Path(project.root_path).resolve()
        plain, path, program, digest, exact = await asyncio.to_thread(
            self._risk_line, ctx, command, cwd or ".", root, known, ruled, below, bool(links or led)
        )
        exact = exact and not _sees_python_path(command, in_copy)
        # (the user's own test command is theirs - but not where it runs a program an agent wrote)
        if plain and not (links or led) or own and program is None:
            return "", None
        # (judged only for the links: its verdict kept for the turn by its words and the list -
        # asked once, again where a link is re-pointed -, never refused for the turn's refusals,
        # run as with the judge off where there is no judge model: `_not_asked`, `_risk_asked`)
        listed = reads or plain
        pin = hashlib.sha256(f"{pin}\0{led}".encode()).hexdigest() if led else pin
        # (fails closed: a key - its verdict kept for the turn, a Run on its card, "don't ask again
        # here" - only where all it runs is known as it is: one plain command, the file found,
        # hashed, all of it - never a chain, pipe, redirection or substitution after it (`python
        # k.py && python e.py` is never kept on k.py) -, or it runs none of the folder's code;
        # else what it runs may change unseen. A shell handed a script file is kept as `python
        # x.py` is; a shell's code never is: `_named_file`'s exact)
        one = is_plain(command) and not is_wrapped(command)
        hashed = bool(digest) and exact and one
        kept = known and (hashed or _no_local_code(root, command, cwd or "."))
        # (a `takes` line's "risky" is kept for the turn by its words alone - a refusal kept
        # loosens nothing -, its "fine" never: `_risk_asked`)
        key = (
            # (a `takes` line's by its words, spaced as they are read: `rm  -rf src` is the line
            # refused before)
            (
                " ".join(_words(command.strip())) if takes else command.strip(),
                cwd or "",
                _pinned(digest if hashed else "", pin),
                str(root),
            )
            if kept or takes or listed
            else None
        )
        if (
            key
            and not takes
            and (
                self._risk_cache.get(ctx.run_id, {}).get(key) == "approved"
                or self._risk_allowed(project_id, key)
            )
        ):
            return "", None
        # ("program", "root": the line's key, for `_risk_approved` - "program" None: none;
        # "looked": False until the model's verdict is had - no fields of `schemas.Judged`)
        record: dict = {"kind": "risk", "verdict": "risky", "why": "", "model": "", "looked": False}
        # ("file": the digest of the file it runs whoever wrote it, "" none - an Allow's key too)
        record |= {"program": _pinned(digest, pin) if kept and not takes else None}
        record["root"] = str(root)
        record["file"] = digest
        why = risk_judge.risky_unasked(command, program[1] if program else None, earlier)
        # (the list and where a link leads are the judge's to read too - a repository names its
        # links and where they lead as it likes)
        if not why and (links or led) and risk_judge.risky_unasked(f"{links}\n{led}", None):
            why = risk_judge.LEADS_UNASKED
        if why:
            return CARD.format(why=why), {**record, "why": why}
        settled = self._not_asked(ctx, command, cwd, takes, record, spends, capped=not listed)
        if settled is not None:
            return settled
        seen = _Seen(
            root, (cwd or ".") if known else None, path, program, digest, earlier, led, links
        )
        return await self._risk_asked(ctx, command, cwd, seen, key, record, takes, listed=listed)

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
        """What the same agent did before in the turn (as Claude Code's auto mode's classifier
        reads it): its tool calls that ended, succeeded or failed - not refused nor turned down -
        a command, a file written or read, a page opened, by its name and arguments
        (`risk_judge.action`), never what it gave back -, at most `EARLIER`, oldest first, each's
        first `EARLIER_READ` characters masked (`raw.hidden`)."""
        done = session.execute(
            select(ToolCall.name, func.substr(ToolCall.arguments, 1, risk_judge.EARLIER_READ))
            .where(
                ToolCall.run_id == ctx.run_id,
                ToolCall.agent_id == ctx.agent_id,
                ToolCall.status.in_(("succeeded", "failed")),
            )
            .order_by(literal_column("tool_calls.rowid").desc())
            .limit(risk_judge.EARLIER)
        ).all()
        return [raw.hidden(risk_judge.action(*one)) for one in reversed(done)]

    def _risk_allowed(self: "AgentRunner", project_id: str, key: tuple[str, ...]) -> bool:
        """Whether the user said on a judge's card not to ask about this line again here: its
        command, folder and program digest (in any copy of the project)."""
        command, cwd, digest = key[:3]
        with self._factory() as session:
            found = session.scalar(
                select(JudgeAllowed.id).where(
                    JudgeAllowed.project_id == project_id,
                    JudgeAllowed.command == command,
                    JudgeAllowed.cwd == cwd,
                    JudgeAllowed.program_sha == digest,
                )
            )
        return found is not None

    def _not_asked(
        self: "AgentRunner",
        ctx: Ctx,
        command: str,
        cwd: str | None,
        takes: bool,
        record: dict,
        spends: bool = True,
        capped: bool = True,
    ) -> tuple[str, dict | None] | None:
        """A line settled before the judge is asked: the user's Allow on "Not done this turn" for
        this very turn, once, of this line in this folder running this very file (`_allowed_once`:
        a file changed since is judged as any line) - it runs, its record says by whom; a watched
        turn past the judge's refusal limits (`_turn_refusals`) - each judge-only line refused
        unasked (`risk_judge.CAPPED_WHY`; the list's own card the judge would take: its card).
        None: ask the judge. Not `spends`: a CLI's own sub-agent's call, never on an allowance.
        Not `capped`: a line judged only for the links git tracks (`_risk_judging`) - asked each
        time, neither refused unasked nor let by for the turn's refusals."""
        key = ("command", command.strip(), cwd or "", record["file"], record["root"])
        # (first: a push, a send or what asks at every level never runs on an allowance - it goes
        # its own way, as with none, whatever the user allowed; the list never holds one anyway)
        never = _never_allowed(command, with_cwd(command, cwd), isinstance(ctx.model, AgyClient))
        if spends and not never and self._allowed_once(ctx, key):
            # ("looked": the user's word stands for the judge's - the list's own card the judge
            # takes runs on it, where what it names is still on the disk as it was: `_risk_judged`)
            return "", {**record, "verdict": "allowed", "by": "you", "why": "", "looked": True}
        if capped and (self._turn_refusals(ctx) or (0, 0, False))[2]:
            return "", record if takes else {
                **record,
                "verdict": "refuse",
                "why": risk_judge.CAPPED_WHY,
            }
        return None

    def _turn_refusals(self: "AgentRunner", ctx: Ctx) -> tuple[int, int, bool] | None:
        """`risk_judge.refusals` of this turn's records, by all its agents - in a turn the user
        watches where they chose Refuse and go on (read at each command); None else."""
        with self._factory() as session:
            if app_settings(session).judge_risky != "refuse":
                return None
            turn = session.execute(
                select(Command.judged, Command.started_at)
                .where(Command.run_id == ctx.run_id)
                .order_by(Command.created_at, literal_column("commands.rowid"))
            ).all()
        return risk_judge.refusals(
            (_refused(judged), started is not None) for judged, started in turn
        )

    def _risk_refuses(
        self: "AgentRunner", ctx: Ctx, why: str, record: dict | None
    ) -> tuple[str, dict | None]:
        """The judge's own "risky" (its model looked at the line: `looked`), where the user chose
        Refuse and go on (`AppSettings.judge_risky` "refuse", the default since 0.1.13; "ask" is its
        card - read at each command): no card, its record's verdict "refuse" - the command is not
        run and its agent is told so. Any other card stays one - KOLONİ's own before it was asked,
        or one the model gave no verdict for (fails closed: the user decides). Where the turn's
        refusals, by all its agents, reach `risk_judge.refusals`' limits - 3 in a row (a command
        that started ends a row), 20 in all, read from the turn's records - the agent is told once
        more, in that refusal's result (`capped`: `risk_judge.STOP_TRYING`), to stop trying such
        commands; each later one is refused all the same, never a card. The turn's kept verdict
        stays "risky" (a new record).
        shortcut: two commands judged at once both read the records before either refusal is
        kept - the word to stop may be said twice; hold a count in memory if that is seen."""
        if not (record and record["looked"] and record["verdict"] == "risky"):
            return why, record
        if (counted := self._turn_refusals(ctx)) is None:
            return why, record
        row, total, capped = counted
        reached = (
            row + 1 >= risk_judge.MOST_REFUSED_IN_A_ROW
            or total + 1 >= risk_judge.MOST_REFUSED_IN_A_TURN
        )
        return "", {**record, "verdict": "refuse", "capped": reached and not capped}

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
        takes: bool = False,
        again: bool = False,
        listed: bool = False,
    ) -> tuple[str, dict | None]:
        """The judge asked (`_risk_asks`) - once a turn for a line with a key and the user's words
        as they are (`takes`, the list's own card: its "fine" never kept) -, what it reads masked
        (`raw.hidden`); a verdict whose program changed while it was asked is a card (`CHANGED`).
        Where no model can be asked (`NO_MODEL`: fails closed) or the turn is past its token limit,
        its card - said once a turn in the chat. Else the judges are asked one by one
        (`_judge_chain`): where every one was refused by its provider for want of room, the line
        is done as with the judge off (`_as_off`) - a line it called risky earlier in the turn and
        kept by its key (the cache, above) and one that reads like orders (`risky_unasked`,
        before it) stay cards; where none gave a verdict for any other reason, its card. The
        record names the model that answered (and, one asked in place of the first, that one:
        `instead_of`). A "fine" runs nothing where
        the user's words, gathered again once it answered, are not those it was shown
        (`_words_still`) - it is asked once more of the words now (`again`), and where they
        changed again, its card (`WORDS_MOVED_RISK`). `listed`: a line judged only for the links
        git tracks, which runs where there is no judge model (`NO_MODEL`), as with the judge
        off."""
        with self._factory() as session:
            conversation = session.get_one(Conversation, ctx.cid)
            project = session.get_one(Project, conversation.project_id)
            # shortcut: Full auto's judge reads a stopped turn's words like any other - its
            # verdict quotes none of the user's, so nothing can be told to rest on one; tell them
            # apart in its prompt once that is measured
            said, digest, _leave = self._words_read(session, ctx, project)
            full = (*key, digest) if key else None
            cache = self._risk_cache.setdefault(ctx.run_id, {})
            found = cache.get(full) if full else None
            if isinstance(found, dict) and not (takes and found["verdict"] == "fine"):
                why = found["why"] or NO_REASON
                return ("" if found["verdict"] == "fine" else CARD.format(why=why)), found
            judges, why = self._judges_now(session, ctx, conversation)
            if why == NO_MODEL and listed:
                return "", None
            if why:
                self._koloni_line(ctx.cid, ctx.run_id, NOT_ASKED_LINE.format(why=why))
                why = NOT_ASKED.format(why=why)
                return CARD.format(why=why), {**record, "why": why}
        program = seen.program
        asked = risk_judge.prompt(
            said,
            {
                "command": raw.hidden(command),
                "where": raw.hidden(cwd) if cwd else "not known",
                "by": "Orchestrator" if not ctx.depth else raw.hidden(f"sub-agent {ctx.role}"),
                **({"links": raw.hidden(seen.links)} if seen.links else {}),
                **({"leads": raw.hidden(seen.leads)} if seen.leads else {}),
            },
            seen.earlier,
            (raw.hidden(program[0]), program[1] and raw.hidden(program[1]), program[2])
            if program
            else None,
        )
        got, failed, answered, refused = await self._judge_chain(ctx, judges, asked)
        if got is None and len(refused) == len(judges):
            return self._as_off(ctx, refused, record, takes)
        record = {**record, **answered}
        if got is None:
            return CARD.format(why=failed), {**record, "why": failed}
        if got["verdict"] == "fine" and not self._words_still(ctx, digest):
            if again:  # (as a card it could not look for: "looked" False, never kept)
                return CARD.format(why=WORDS_MOVED_RISK), {**record, "why": WORDS_MOVED_RISK}
            return await self._risk_asked(
                ctx, command, cwd, seen, key, record, takes, again=True, listed=listed
            )
        # ("looked": the model's own verdict on the line as it is - the one record a Run on its card
        # may keep the line for: `risk_judge.kept`)
        record = {**record, **got, "why": raw.hidden(got["why"]), "looked": True}
        if await asyncio.to_thread(self._risk_moved, command, seen):
            changed = {"verdict": "risky", "why": CHANGED, "looked": False}
            return CARD.format(why=CHANGED), {**record, **changed}
        if full and not (takes and got["verdict"] == "fine"):
            cache[full] = record
        why = record["why"] or NO_REASON
        return ("" if got["verdict"] == "fine" else CARD.format(why=why)), record

    @staticmethod
    def _risk_moved(command: str, seen: _Seen) -> bool:
        """Whether what the line runs changed while the judge looked: the file it runs, found anew
        (`_named_file`: a link or a junction set elsewhere meanwhile, one made or taken away), is
        another, or its digest is. Not for a line whose folder is no fact: nothing was found."""
        if seen.cwd is None:
            return False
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
        """One request of a judge of KOLONİ's - Full auto's, the Judge at a pick
        (`candidates_judged`) -, with no tools, in the turn's usage (`_own_request`), bounded
        (`API_SECONDS`, a CLI's `CLI_SECONDS`): what it said, its thinking taken off, or None and
        why - it timed out (`LATE`) or failed (`FAILED`). Stop goes on as Stop. Into `room`: where
        its provider refused this very request for want of room (`no_room.refused_for_room`: the
        client's own class of that answer), "refused" - the reset it named (None: none); where it
        said to ask again in a moment (`ModelUnavailable.retry_in`), "retry_in" - its seconds."""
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

    def _risk_approved(self: "AgentRunner", command_id: str, remember: bool) -> None:
        """The user's Run on a card of Full auto's judge: its line - the command, its folder, the
        digest of the program it ran as the judge saw it and where it ran (a copy, say) - is not
        asked again this turn, and with `remember` (its card's "Don't ask about this line again
        here") nor in this project again, in any copy. Nothing for another card, nor for one
        with no key (`_risk_judging`'s `kept`, as `risk_judge.kept` reads it from the record)."""
        with self._factory() as session:
            row = session.get(Command, command_id)
            record = row.judged if row is not None else None
            if row is None or not risk_judge.kept(record):
                return
            key = (row.command.strip(), row.cwd or "", record["program"], record.get("root", ""))
            self._risk_cache.setdefault(row.run_id, {})[key] = "approved"
            project_id = session.scalar(
                select(Conversation.project_id)
                .join(Run, Run.conversation_id == Conversation.id)
                .where(Run.id == row.run_id)
            )
            if not remember or project_id is None:
                return
            command, cwd, digest = key[:3]
            session.add(
                JudgeAllowed(project_id=project_id, command=command, cwd=cwd, program_sha=digest)
            )
            try:
                session.commit()
            except IntegrityError:  # (said before)
                session.rollback()
