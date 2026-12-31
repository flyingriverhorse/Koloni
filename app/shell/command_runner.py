"""Runs one `run_command` tool call: record it, hold it to what was decided of it, execute it,
record the end. At Full auto (0.2.1) no command waits on a card: the gate decided it before."""

import asyncio
import contextlib
import functools
import os
import re
import time
from collections.abc import Awaitable, Callable, Sequence
from pathlib import Path, PurePosixPath
from typing import NamedTuple
from urllib.parse import urlsplit

from sqlalchemy import func, literal_column, or_, select, true

from app.checked import ledger, proof
from app.db.models import (
    Agent,
    Command,
    Conversation,
    FileChange,
    Project,
    Run,
    ToolCall,
    now,
)
from app.db.settings_models import app_settings
from app.executors.base import Executor, StartError
from app.judge import push_judge, risk_judge
from app.llm import raw
from app.shapes.serialize import command_event, command_out
from app.shell import planted
from app.shell.cards import PLANTED, PLANTED_READ, PLANTED_SAYS
from app.shell.commands import (
    _INTERPRETER,
    MAX_STORED_OUTPUT,
    MODEL_HEAD,
    MODEL_TAIL,
    OutputMask,
    _program,
    _words,
    applies_patch,
    danger,
    for_model,
    held_back,
    recallable,
    secret_values,
)
from app.shell.commands import ANSI as _ANSI
from app.shell.foreground import Ended, Foreground, told
from app.toolbox.tools import ToolError, plan_command
from app.workspace import Workspace, far_or_device

FLUSH_SECONDS = 0.5
# How long output may keep arriving after the process itself has exited.
DRAIN_GRACE_SECONDS = 2.0
# How long killing a command may take before we stop waiting for it.
KILL_SECONDS = 20.0
ENDED_SECONDS = 5.0  # (`_end`: the longest a stopped server's processes are waited for)
TRUNCATED_NOTE = "\n[output truncated: more than 1 MiB]"
# command_output: at most this much of a command that keeps running at a time - as much
# as of a command's output the model is shown (`for_model`).
OUTPUT_AT_MOST = MODEL_HEAD + MODEL_TAIL
# stop_command by a sub-agent: the Orchestrator stops any of its chat's.
NOT_YOURS = (
    "command {id} was not started by you, and you stop only one you started: the Orchestrator "
    "or the user (under Preview) stops the others"
)
# A refusal ends that one action, not the task - told "do not try another way" and
# "stop and ask", Codex once gave up the whole task over one part of one command.
CARRY_ON = (
    "Carry on with the rest of the task without it, and say in your report what you could not do."
)


# Seen live: a patch sent as a command, refused, and the agent gave up its change. Not the change
# was refused - the command: it is made with the file tools (B-389, B-393).
FILE_TOOLS = (
    "If the change is still needed, make it with edit_file / write_file (or your own file edit "
    "tool, where you work with your own tools); the user sees it as a file change."
)
SAME_EFFECT = "Do not get the same effect another way."
AS_PATCH = "Do not run it again, or anything else that applies a patch, as a command. " + FILE_TOOLS
AS_WRITE = "Do not run it again, or anything else that writes a file, as a command. " + FILE_TOOLS
# apply_patch as the program a part of the command runs (`'@ | apply_patch`, a line of its own),
# not a word it names (`grep apply_patch`).
APPLY_PATCH = re.compile(r"(?:^|[|;&])\s*apply_patch\b", re.M)
# A file written by PowerShell or .NET, or by a redirection - not one into nothing (`>$null`,
# `2>&1`) nor an arrow or comparison (`=>`, `->`, `>=`).
# shortcut: blind to quotes - `-m "a > b"` gets this wording too; only the wording.
WRITES_FILE = re.compile(
    r"(?i)\[\s*(?:system\s*\.\s*)?io\s*\.\s*file\s*\]\s*::\s*(?:write|append)all"
    r"|\b(?:set-content|add-content|out-file)\b"
    r"|(?<![=<>-])>>?(?![>&=])\s*(?!\$null\b|nul\b|/dev/null\b)[^\s|;&]"
)
# ...and `New-Item … -Value`, looked for part by part: as one pattern, a long line of `new-item`
# with no `-value` took seconds.
NEW_ITEM, WITH_VALUE = re.compile(r"(?i)\bnew-item\b"), re.compile(r"(?i)\s-value\b")


def _writes_file(command: str) -> bool:
    return bool(WRITES_FILE.search(command)) or any(
        NEW_ITEM.search(part) and WITH_VALUE.search(part) for part in re.split(r"[|;&\n]", command)
    )


# (28 Dec 2026: agy opened a server out of sight, was refused, and showed the page without it)
HIDES_SERVER = re.compile(r"\bStart-Process\b.*-WindowStyle\s+Hidden|\bnohup\b", re.I | re.S)
AS_SERVER = (
    "Do not run it out of sight in another way. To leave a server on, start it with run_command's "
    "keep_running, or start_server where you have that: the user sees it, and it stops in time."
)


def refused_by_rule(judgement: dict, command: str = "") -> str:
    """What an agent is told of a command refused: a code limit's or a look's own (`told`: R2, R3,
    a refused push's - `_push_refused`), else the judge's general reason, never its sentence
    (`risk_judge.REFUSED`, R1) - for a patch or a file written by a command (`command`), told to
    make the change with the file tools instead, for a server started out of
    sight how one is left on -, for a skill's script where the user can let it run (`skill_box`,
    its skill's name) - and, where it reached the turn's limits (`capped`), once,
    to stop trying (`STOP_TRYING`)."""
    if told := judgement.get("told"):
        return told
    said = risk_judge.REFUSED
    if applies_patch(command) or APPLY_PATCH.search(command):
        said = said.replace(SAME_EFFECT, AS_PATCH)
    elif _writes_file(command) and not danger(command):  # (a delete's refusal is the delete's)
        said = said.replace(SAME_EFFECT, AS_WRITE)
    elif HIDES_SERVER.search(command):
        said = said.replace(SAME_EFFECT, AS_SERVER)
    if name := judgement.get("skill_box"):
        said += risk_judge.SKILL_WAY.format(name=name)
    return said + (f" {risk_judge.STOP_TRYING}" if judgement.get("capped") else "")


def _gate_open(
    judgement: dict | None, seen: Path | None, command: str, cwd: str, project: str
) -> str:
    """Whether a judge's "fine" on a harm still holds as the command runs (K3: what runs must be
    what was judged): what it names is as it was on the disk - `risk_judge.on_disk` the same, and
    where it was not so, where its paths land through links the same (`risk_judge.as_seen`) - in
    the tree the judge looked at (`seen`: None, a copy not made then - closed). Any other record
    holds as it is. Why it does not hold ("" where it does): `CHANGED_AFTER`, or `TOO_MANY_TO_PIN`
    for a line that names more paths than are pinned. Blocking: a look at the disk."""
    if not isinstance(judgement, dict) or "on_disk" not in judgement:
        return ""
    if judgement.get("leads_at") == risk_judge.TOO_MANY:
        return risk_judge.TOO_MANY_TO_PIN
    if seen is None:
        return risk_judge.CHANGED_AFTER
    now = risk_judge.as_seen(seen, command, cwd, project)
    same = now["on_disk"] == judgement["on_disk"] and now["leads_at"] == judgement["leads_at"]
    return "" if same else risk_judge.CHANGED_AFTER


def _told(why: str) -> str:
    """What an agent is told of a line `_gate_open` holds back."""
    return risk_judge.TOO_MANY_TOLD if why == risk_judge.TOO_MANY_TO_PIN else risk_judge.RUN_AGAIN


def _same_tree(fine: bool, root: Path, seen: Path | None) -> None:
    """A judge's "fine" that opened the gate on a harm (`fine`) holds for the tree it looked at
    (`seen`) alone: where the command would run in another (a copy made anew), it does not start."""
    if fine and seen is not None and root.resolve() != seen.resolve():
        raise ToolError("it would run in another folder than Full auto's judge saw")


def _push_held_to(judgement: dict | None, line: str) -> dict | None:
    """A push let go (`push_judge.settled`) that moved since it was looked at (`push_judge.moved`):
    refused (`MOVED_PUSH`); else what was decided, as it is. Blocking."""
    if push_judge.settled(judgement) and push_judge.moved(judgement, line):
        return push_judge.refusal(push_judge.MOVED_PUSH, push=(judgement or {}).get("push"))
    return judgement


def _why_refused(asked: ToolCall, judgement: dict | None) -> str | None:
    """What a `run_command` its judge refused has on its row (`risk_judge.refused_row`); None for
    any other - a skill's script too: `recallable` reads its row as a file step's."""
    if not (judgement and _refuses(judgement) and asked.name == "run_command"):
        return None
    return risk_judge.refused_row(judgement) or None


def _refuses(judgement: dict | None) -> bool:
    """Whether what was decided of a command refuses it."""
    return judgement is not None and judgement["verdict"] == "refuse"


async def _first_seen(
    where: Callable[[], Awaitable[Workspace]] | None, seen: Path | None, judgement: dict | None
) -> Path | None:
    """The tree a harm's "fine" is held to as it runs (`seen`) - for a sub-agent's first command,
    its copy made only now that it may run (`where`): the judge looked at the project's tree, and
    what it names must be so in the copy too (K3). None: none could be made - not run."""
    if where is None or seen is not None or "on_disk" not in (judgement or {}):
        return seen
    if _refuses(judgement):
        return seen
    try:
        return (await where()).root
    except ToolError:
        return None


def _local(cwd: str | None) -> str:
    """A CLI's folder as the judge's look took it: "." for none, or a share's or a device's."""
    return "." if not cwd or far_or_device(cwd) else cwd


# (where nobody can be asked - a trigger's turn: its leave matches by the line's text too)
PLANTED_REFUSED = "KOLONİ did not run this: {why}, and nobody is here to ask. " + CARRY_ON


# A package runner finds the program it runs by itself - npx, npm exec, yarn, pnpm and bun
# (`corepack` before one: the same) in the node_modules of the folder it runs in or of one above
# it, beside the files that make it run code of their own there: `.npmrc` (`node-options`,
# `script-shell`), yarn's (`yarnPath` names the JS it runs, `.yarn/releases`, Plug'n'Play's
# loader), pnpm's hooks (`.pnpmfile.cjs`), bun's preloads; uv, poetry, pipenv, pdm, hatch and
# `python -m` in an environment: the .venv there or above, or one KOLONİ cannot place - any
# install folder of the project's counts (fails closed). A Python also imports what the folder it
# runs in holds first (`python -m`), and in a working copy what PYTHONPATH names - the copy's root
# and its `src` (`host.copy_python_path`) - `sitecustomize` there before anything it runs.
_NODE_RUNNERS = frozenset({"npx", "pnpx", "bunx", "npm", "pnpm", "yarn", "bun"})
# (yarn's `.env.yarn` and bun's `.env` files go into the environment of what it runs:
# `NODE_OPTIONS=--require x`)
_BUN_ENV = (".env", ".env.local", ".env.production", ".env.development")
_NODE_SETTINGS = {
    "yarn": (
        ".yarnrc.yml",
        ".yarnrc",
        ".yarn",
        ".pnp.cjs",
        ".pnp.loader.mjs",
        ".npmrc",
        ".env.yarn",
    ),
    "pnpm": (".pnpmfile.cjs", ".npmrc"),
    "pnpx": (".pnpmfile.cjs", ".npmrc"),
    "bun": ("bunfig.toml", *_BUN_ENV),
    "bunx": ("bunfig.toml", *_BUN_ENV),
}
# npx and `npm exec` run a name the local package's `bin` gives first (measured, npm 11.9:
# installed into its cache and run from there, never node_modules/.bin), yarn and pnpm a script of
# its own, `npm install` every workspace's lifecycle scripts, and npm reads any `*.npmrc` it
# is pointed at - so an agent's write of any package.json or runner setting in the project
# (`_NODE_EVERYWHERE`, a package's in a node_modules too) has the line judged: an install follows a
# lock's `resolved` address and runs node-gyp on a `binding.gyp`. A line of npm's or pnpm's that
# runs a script by its name (`npm run x`, `npm test`) runs the project's code by design and is not
# so - yarn's and bun's `run` run a bin too, npx's `test` is a package.
_SCRIPT_VERBS = frozenset({"run", "run-script", "test", "t", "tst", "start", "stop", "restart"})
_NODE_EVERYWHERE = frozenset(
    {
        *("package.json", ".yarn", ".pnpmfile.cjs", "pnpm-workspace.yaml", "bunfig.toml"),
        *("package-lock.json", "npm-shrinkwrap.json", "pnpm-lock.yaml", "yarn.lock"),
        *("bun.lockb", "bun.lock", "binding.gyp"),
    }
)


def _node_setting(rel: str) -> str | None:
    """The package.json, lock or runner setting (`.npmrc` / `x.npmrc`, `.yarnrc*`, `.yarn/`,
    `_NODE_EVERYWHERE`) `rel` (from the root) is or is in; None: none."""
    parts = PurePosixPath(rel).parts
    for at, part in enumerate(part.casefold() for part in parts):
        if part in _NODE_EVERYWHERE or part.endswith(".npmrc") or part.startswith(".yarnrc"):
            return PurePosixPath(*parts[: at + 1]).as_posix()
    return None


_PY_RUNNERS = frozenset({"uv", "uvx", "poetry", "pipenv", "pdm", "hatch", "pip", "pip3"})
# (one run as a module is that one - `python -m uv`, `py -m pip` -, and so is `python -m build`)
_PY_RUNNER_MODULES = _PY_RUNNERS | {"build"}
# ...and uv, poetry, pipenv, pdm, hatch resolve `[project.scripts]` and build the project to run
# in it, pip and build the one they install: an agent's `pyproject.toml` (or `setup.py`) there
# stops theirs - but a test run's. So
# does one anywhere in the project (a workspace member's or a path dependency's,
# built with it), and any of their settings, locks and requirements (`_python_setting`).
_PY_MANIFESTS = ("pyproject.toml", "setup.py")
_PY_EVERYWHERE = frozenset(
    {
        *(*_PY_MANIFESTS, "setup.cfg", "uv.toml", "poetry.toml", "pdm.toml", "hatch.toml"),
        *("pipfile", "pipfile.lock", "uv.lock", "poetry.lock", "pdm.lock", "pylock.toml"),
        *(".python-version", ".pdm-python"),  # (the Python uv / pdm run: a path too)
    }
)
_PY_RUNNER_SETTINGS = {"pipenv": (".env",)}  # (loaded into its environment: PATH, PYTHONPATH)


def _python_setting(rel: str, runner: str) -> str | None:
    """`rel` (from the root) where it is a Python runner's manifest, setting or lock
    (`_PY_EVERYWHERE`, the runner's own `_PY_RUNNER_SETTINGS`) or requirements (`requirements*.txt`,
    `requirements/x.txt`); None: none.
    shortcut: by the tools' documents, not measured (no uv, poetry, pipenv, pdm or hatch runs
    here); a file a manifest names by another name (`-r deps.txt`) is not seen - count it if one is
    seen used so."""
    parts = [part.casefold() for part in PurePosixPath(rel).parts]
    name = parts[-1] if parts else ""
    if name in _PY_EVERYWHERE or name in _PY_RUNNER_SETTINGS.get(runner, ()):
        return rel
    named = any(part.startswith("requirements") for part in parts)
    return rel if named and name.endswith(".txt") else None


_PY_INSTALLS = (".venv", "venv", "site-packages")
_PYTHON = re.compile(r"python[\d.]*w?|pyw?")
# (`python -m pytest` imports the project's own modules by design - its tests are its code)
_RUNS_THE_PROJECT = frozenset({"pytest", "unittest"})
_COPY_PATH = (".", "src")  # (`host.copy_python_path`'s, from the copy's root)


class _Reach(NamedTuple):
    """Where a line's program comes from - folders and files from the root (None: its path,
    `planted.wrote_program`), install folders it may take it from anywhere in the project -
    and, of a Python, whether it imports the modules of the folder it runs in first (`python
    -m`), whether it reads PYTHONPATH (a copy's root and `src`), and whether only
    `sitecustomize` / `usercustomize` count (`pytest`'s tests import the project's code anyway -
    those run before anything)."""

    places: list[str] | None
    anywhere: tuple[str, ...] = ()
    reads_cwd: bool = False
    reads_path: bool = False
    startup_only: bool = False
    node_settings: bool = False  # (`_node_setting`: any in the project)
    py_settings: str = ""  # (the Python runner whose `_python_setting` count: any in the project)


def _python_module(words: list[str]) -> tuple[str, str] | None:
    """`python [its options] -m x` (`-mx`, `-Im x` too): x, and the letters of its options before
    it (`-I`, `-P`: not the folder it runs in; `-I`, `-E`: not PYTHONPATH); None: no `-m` before a
    script or `-c`."""
    flags, at = "", 1
    while at < len(words):
        word = words[at]
        if not word.startswith("-") or word in ("-", "--"):
            return None
        head, m, tail = word[1:].partition("m")
        if word.startswith("--"):
            at += 1
            continue
        flags += head
        if m:
            module = tail or (words[at + 1] if at + 1 < len(words) else "")
            return (module, flags) if module else None
        if "c" in head:
            return None
        at += 2 if word in ("-X", "-W") else 1
    return None


def _runner_places(words: list[str], cwd: str) -> _Reach | None:
    """Where a package runner's or a Python's line (`words`) finds what it runs; None: neither."""
    words = words[1:] if words and _program(words[0]) == "corepack" else words
    name = _program(words[0]) if words else ""
    above = [PurePosixPath(cwd), *PurePosixPath(cwd).parents]
    if name in _NODE_RUNNERS:
        script = name in ("npm", "pnpm") and words[1:2] and words[1] in _SCRIPT_VERBS
        names = ("node_modules", *_NODE_SETTINGS.get(name, (".npmrc",)))
        return _Reach(
            [str(folder / one) for folder in above for one in names], node_settings=not script
        )
    python = next((at for at, word in enumerate(words) if _PYTHON.fullmatch(_program(word))), None)
    module = _python_module(words[python:]) if python is not None else None
    ran, flags = (module[0], set(module[1])) if module is not None else (None, set())
    led = ran in _PY_RUNNER_MODULES  # (`python -m uv`, `-m pip`)
    runner = name if name in _PY_RUNNERS or not led or ran is None else ran
    if runner not in _PY_RUNNERS and module is None:
        return None
    skip = ("run", ran if led and ran is not None else "run")
    rest = (w for w in words[1:] if w[:1] != "-" and w not in skip)
    tool = ran if ran is not None and not led else next(rest, "")
    safe_path = bool(os.environ.get("PYTHONSAFEPATH")) and "E" not in flags
    tests = _program(tool.split(".")[0]) in _RUNS_THE_PROJECT
    own = _PY_MANIFESTS if runner in _PY_RUNNER_MODULES and not tests else ()
    return _Reach(
        [str(folder / one) for folder in above for one in (".venv", "venv", *own)],
        _PY_INSTALLS,
        reads_cwd=module is not None and not flags & {"I", "P"} and not safe_path,
        reads_path=not flags & {"I", "E"},
        startup_only=tests,
        py_settings=runner if own else "",
    )


def _program_word(words: list[str]) -> str:
    """The word naming what a line runs: its program, or the script an interpreter is handed
    from an install folder (`node node_modules/typescript/bin/tsc`)."""
    program = words[0] if words else ""
    script = next((word for word in words[1:] if not word.startswith("-")), "")
    parts = PurePosixPath(script.replace("\\", "/")).parts
    if _INTERPRETER.fullmatch(_program(program)) and any(
        part.casefold() in planted.INSTALLS for part in parts
    ):
        return script
    return program


def _path_reach(parts: tuple[str, ...]) -> _Reach:
    """A program named by its path: a console script of a Python environment (`.venv/Scripts/x`,
    `venv/bin/x`) reads PYTHONPATH as its Python does."""
    folded = [part.casefold() for part in parts]
    script = any(
        one in (".venv", "venv") and two in ("scripts", "bin")
        for one, two in zip(folded, folded[1:], strict=False)
    )
    tool = _program(parts[-1]) if parts else ""
    return _Reach(None, reads_path=script, startup_only=tool in _RUNS_THE_PROJECT)


def _reach_of(words: list[str], program: str, cwd: str) -> tuple[_Reach, list[str], bool] | None:
    """Where a line's program comes from (`_Reach`), the names of what a write there is looked up
    by - and whether it runs tsc (tsc's settings count too); None: none of these."""
    parts = PurePosixPath(program.replace("\\", "/")).parts
    # (a runner first: `.venv/Scripts/python.exe -m x` is named by its path, and reads its folder)
    reach = _runner_places(words, cwd)
    tsc = (
        _program(program).removesuffix(".js") in ("tsc", "_tsc")  # (`node …/lib/tsc.js` too)
        or reach is not None
        and reach.node_settings
        and "tsc" in {_program(word) for word in words}
    )
    if reach:
        named = [*{PurePosixPath(place).name for place in reach.places or ()}, *reach.anywhere]
    elif parts and ("/" in program or "\\" in program):
        reach = _path_reach(parts)
        named = [
            next(
                (part for part in parts if part.casefold() in planted.INSTALLS),
                parts[-1].split(".")[0],
            )
        ]
    elif tsc:
        reach, named = _Reach([]), []
    else:
        return None
    return reach, named, tsc


def _written_settings(
    reach: _Reach, root: Path, cwd: str, words: list[str], tsc: bool
) -> tuple[list[str], Callable[[str], str | None]]:
    """The settings files anywhere in the project an agent's write of which has the line judged -
    a node runner's (`_node_setting`), a Python runner's (`_python_setting`), tsc's
    (`planted.tsc_setting`): the names a write's record is looked up by, and the test of its
    path (the place said; None: not one)."""
    names: list[str] = []
    tests: list[Callable[[str], str | None]] = []
    if reach.node_settings:
        names += [*_NODE_EVERYWHERE, "npmrc", ".yarnrc", "node_modules"]
        tests.append(_node_setting)
    if reach.py_settings:
        names += [*_PY_EVERYWHERE, *_PY_RUNNER_SETTINGS.get(reach.py_settings, ()), "requirements"]
        tests.append(functools.partial(_python_setting, runner=reach.py_settings))
    if tsc:
        read = planted.tsc_reads(root, cwd, words)
        names += ["tsconfig", "jsconfig", *map(os.path.basename, read or [".json"])]
        tests.append(functools.partial(planted.tsc_setting, root, read=read))
    return names, lambda rel: next((place for test in tests if (place := test(rel))), None)


def _planted(factory, cid: str, root: Path, command: str, cwd: str) -> str | None:
    """Why an ordinary line, or a skill's script the user lets run, is not let by as it is:
    `command`'s program, named by its path, is one an agent wrote on
    record - any turn's, as it still stands in `root` (`planted.still_written`) -, or is in the
    install folder such a write is in (`planted.wrote_program`); or a package runner's line
    (`_runner_places`) finds its program where such a write is; or a Python imports a module such a
    write is (`planted.shadows`); or such a write is a setting the line reads
    (`_written_settings`). None: no such write. In a thread: the records are matched to the
    program's place first, and only those files are read, once the session is closed.
    shortcut: the program alone - a script an interpreter is given (`node x.js`) is not looked
    at so."""
    words = [word.strip("'\"") for word in _words(command)]
    words = words[1:] if words[:1] in (["&"], ["."]) else words  # (PowerShell's call)
    program = _program_word(words)
    if (reached := _reach_of(words, program, cwd)) is None:
        return None
    reach, named, tsc = reached
    settings, setting = _written_settings(reach, root, cwd, words, tsc)
    with factory() as session:
        project = session.scalar(
            select(Project.root_path)
            .join(Conversation, Conversation.project_id == Project.id)
            .where(Conversation.id == cid)
        )
        in_copy = project is not None and Path(project).resolve() != root
        own = reach.reads_cwd and not reach.startup_only  # (the folder it runs in: `-m`)
        path = in_copy and reach.reads_path  # (a copy's PYTHONPATH)
        looked = [
            one.lower()
            for one in [
                *named,
                *((*planted.MODULE_ENDINGS, "__init__") if own or path else ()),
                *settings,
            ]
        ]
        found = session.execute(
            select(FileChange.path, FileChange.after_sha)
            .join(Run, Run.id == FileChange.run_id)
            .join(Conversation, Conversation.id == Run.conversation_id)
            .where(
                Conversation.project_id
                == select(Conversation.project_id).where(Conversation.id == cid).scalar_subquery(),
                FileChange.status.in_((*ledger.KEPT, proof.MERGED)),
                # (SQLite lowers ASCII alone: another name is looked for in every path)
                or_(*(func.lower(FileChange.path).contains(one, autoescape=True) for one in looked))
                if all(one.isascii() for one in looked)
                else true(),
            )
            .order_by(FileChange.created_at, literal_column("file_changes.rowid"))
        ).all()
    places, anywhere = reach.places, reach.anywhere
    # (the folders a Python imports from first, and whether only its `sitecustomize` counts)
    imported = [(cwd, False)] * own + [(one, reach.startup_only) for one in _COPY_PATH] * path

    def plants(rel: str) -> str | None:
        """Why `rel` has the line judged: its program, or a file it may read or load."""
        if places is None:
            found = planted.wrote_program(root, cwd, program, [rel])
        elif found := planted.planted_in(root, places, anywhere, rel):
            # (an install folder, or yarn's `.yarn` - its release, its unplugged installs - is what
            # it runs; any other place of a runner's is a file it reads or loads: `.npmrc`)
            code = PurePosixPath(found).name.casefold() in (*planted.INSTALLS, "venv", ".yarn")
            return (PLANTED if code else PLANTED_READ).format(place=found)
        module = (one for entry, only in imported if (one := planted.shadows(entry, rel, only)))
        if found := found or next(module, None):
            return PLANTED.format(place=found)
        return PLANTED_READ.format(place=read) if (read := setting(rel)) else None

    # (every version an agent wrote: its file holding any of them is the agent's)
    held = planted.still_written(root, [one for one in found if plants(one[0])])
    said = [one for rel in held if (one := plants(rel))]
    # (a program an agent wrote is said first, whichever write came first: it is what runs)
    return next((one for one in said if one.startswith(PLANTED_SAYS[0])), next(iter(said), None))


# cmd.exe's word for a bare name it did not find - under KOLONİ only on PATH (as under
# git), so a batch file of the user's that calls its neighbour so does not find it.
NOT_RECOGNIZED = "' is not recognized as an internal or external command"
BARE_NAME = (
    "\n(KOLONİ's commands find a program named bare on PATH only, never in the folder they run "
    "in: call {name} as .\\{name} - in a batch file as %~dp0{name}.)"
)


def _bare_name_hint(output: str, folder: Path) -> str:
    """The hint for a bare name cmd.exe did not find (`NOT_RECOGNIZED`) that the run's
    folder has, as it is or with a program's ending; "" for none."""
    output = output[-64 * 1024 :]  # (its last words: the line cmd.exe ended on is there)
    if NOT_RECOGNIZED not in output:
        return ""
    for line in output.splitlines():
        head, found, _rest = line.partition(NOT_RECOGNIZED)
        name = head[head.rfind("'") + 1 :] if found else ""
        if (
            name
            and not set(name) & set('\\/:*?"<>|')
            and any(
                (folder / f"{name}{end}").is_file() for end in ("", ".cmd", ".bat", ".exe", ".com")
            )
        ):
            return BARE_NAME.format(name=name)
    return ""


HELD_BACK = (
    "(secret variables held back from this command: {names} - the user can pass one "
    "on the Project page, under Commands)"
)


# A command that keeps running (a dev server): the tool answers once it printed
# its address, or its output went quiet for SERVE_QUIET after it began, or SERVE_AT_MOST is up.
SERVE_QUIET = 1.0
SERVE_AT_MOST = 10.0
MAX_SERVING = 3
# An address on this machine with its port, as a server prints it - up to the space after it,
# so that one cut between two chunks of output is not taken half.
_LOOPBACK = re.compile(
    r"http://(?:localhost|127\.0\.0\.1|\[::1\]):(\d{1,5})(?:/[^\s'\"<>]*)?(?=[\s'\"<>])"
)


def preview_url(output: str, closed: set[int]) -> str | None:
    """The first address on this machine in a command's output whose port is none of
    `closed` (KOLONİ's own, a model server's), colours aside."""
    for found in _LOOPBACK.finditer(_ANSI.sub("", output)):
        if 0 < int(found[1]) < 65536 and int(found[1]) not in closed:
            return found[0]
    return None


def longest_seconds(session) -> int | None:
    """The longest a command may take (the app's `longest_command`), in seconds: an agent's, and
    KOLONİ's own runs'. None (the default): no limit."""
    return app_settings(session).longest_command * 60 or None


def port_of(url: str | None) -> int | None:
    """An address's port, or its scheme's own (80, 443); None for none, or one that is no port."""
    try:
        parts = urlsplit(url or "")
        return parts.port or {"http": 80, "https": 443}.get(parts.scheme)
    except ValueError:  # not a port at all
        return None


# What a call whose command's end is told (`CommandRunner.tells`) says of it.
TOLD = "\nYou are told when it ends: do not wait for it."
# ...and of a sub-agent's.
WITH_ITS_AGENT = "\nIt is stopped when your work ends."


class CommandRunner:
    """Records agents' commands and gets each decided; runs those of run_command to their end."""

    def __init__(
        self,
        session_factory,
        bus,
        executors: Callable[[Project], Executor],
        update_run: Callable[..., None],
    ):
        self._factory = session_factory
        self.bus = bus
        self._executors = executors
        self._update_run = update_run
        # command id -> (conversation id, output so far) while the command runs
        self._live: dict[str, tuple[str, str]] = {}
        # command id -> what hides the secrets in its output, while it runs
        self._masks: dict[str, OutputMask] = {}
        # command id -> when it last printed or started, while it runs (`heard_at`); one
        # that runs to its end, stopped alone from its row (`Foreground`)
        self._heard: dict[str, float] = {}
        self.foreground = Foreground(session_factory, self._set)
        # The kills under way, each with the folder its command ran in. One that failed
        # stays: its process may still be alive.
        self._ending: dict[asyncio.Future, Path] = {}
        # The ports a served address may not have: KOLONİ's own, the model servers'.
        self.closed_ports: Callable[[], set[int]] = set
        # A turn's secrets the user gave on a card, by run id: name -> value.
        self.secrets: Callable[[str], dict[str, str]] = lambda _run_id: {}
        # A call -> who is told of the command it starts that keeps running (`_long_command_on`):
        # its id, its life, and whether it went on past the call.
        self.tells: dict[str, Callable[[str, asyncio.Future, asyncio.Future], None]] = {}
        # command id -> (conversation id, its task) while a command that keeps running runs
        self._serving: dict[str, tuple[str, asyncio.Task]] = {}
        # ...and the sub-agent it was started by (`end_with`).
        self.with_agent: dict[str, str] = {}
        self._closing = False

    def longest(self, cid: str) -> int | None:
        """The longest a command may take in conversation `cid` (the app's), seconds; None: none."""
        with self._factory() as session:
            return longest_seconds(session)

    def heard_at(self, command_id: str) -> float | None:
        """When a running command last printed (half a line, past what is kept too) or started."""
        return self._heard.get(command_id) if command_id in self._live else None

    def live_outputs(self, conversation_id: str) -> dict[str, str]:
        """The output so far of each command running in a conversation, by the command's id."""
        return {k: text for k, (cid, text) in self._live.items() if cid == conversation_id}

    async def run(
        self,
        run_id: str,
        cid: str,
        agent_id: str,
        ws: Workspace,
        call_id: str,
        args: dict,
        ask: bool = True,
        where: Callable[[], Awaitable[Workspace]] | None = None,
        web_off: bool = False,
        judgement: dict | None = None,
        seen: Path | None = None,
        argv: Sequence[str] | None = None,
    ) -> tuple[str, str]:
        """Returns the tool call's final status and the result text for the model. `ask` is False
        where the command has its leave already (a skill's script the user lets run): it runs,
        whatever the conversation says. `ws` is where it runs: the project folder, or the agent's
        working copy. `where`: asked once the command may run, for where it then runs - an agent's
        working copy is made by its first command, and not for one that is refused. `web_off`: on
        its record. `judgement`: what was decided of it (`AgentRunner._risk_judged`, a code limit:
        `_limited`) - one refused goes on record ended, "refused", and is not run; a judge's "fine"
        on a harm runs only where what it names is as it was (`_gate_open`, K3), else it is not run
        and its agent is told to run it again. `seen`: with `where`, the tree the judge looked
        at - the agent's copy, made already (None: not made yet). `argv`: what `args`' command is
        as a program and its arguments, run so with no shell (KOLONİ's own: a skill's script)."""
        cap = self.longest(cid)
        planned = plan_command(ws, args, cap)
        # Never a program an agent wrote by a trigger's leave, where nobody can be asked: refused.
        planted = (
            None
            if ask
            else await asyncio.to_thread(
                _planted, self._factory, cid, ws.root, planned.command, planned.cwd_rel
            )
        )
        judgement = await asyncio.to_thread(_push_held_to, judgement, planned.command)
        with self._factory() as session:
            conversation = session.get_one(Conversation, cid)
            project = session.get_one(Project, conversation.project_id)
            seen = ws.root if where is None else seen  # (the copy's tree, where it is made)
        seen = await _first_seen(where, seen, judgement)
        if not _refuses(judgement) and (
            moved := await asyncio.to_thread(
                _gate_open, judgement, seen, planned.command, planned.cwd_rel, project.root_path
            )
        ):  # (K3: what it names changed after the judge looked)
            judgement = risk_judge.not_run(moved, _told(moved))
        forbidden = _refuses(judgement)
        with self._factory() as session:
            # (A sub-agent's goes with its work, also one that ended up in the project itself.)
            lead = planned.keep_running and session.get_one(Agent, agent_id).depth == 0
            if planned.keep_running and not forbidden:
                self._may_serve(session, cid, project, ws, ask, where, agent_id, lead)
            # (Its id is said beside a cut output only where recall_output would give it.)
            asked = session.get(ToolCall, call_id) if call_id else None  # (a check: none)
            recall = (
                call_id
                if asked is not None
                and recallable(asked.name, asked.outside_folder, None, planned.command)
                else None
            )
            refused = bool(planted)
            if asked is not None and not asked.why_asked:
                asked.why_asked = planted or _why_refused(asked, judgement)
            # ("approved" from the first: while its start is waited for it is not shown as
            # waiting for anyone, and a turn that ends before it starts does not leave it open)
            command = Command(
                run_id=run_id,
                agent_id=agent_id,
                tool_call_id=call_id,
                command=planned.command,
                cwd=planned.cwd_rel,
                location="host",
                timeout_seconds=planned.timeout or 0,  # (0: none, as a server's)
                status="refused" if forbidden or refused else "approved",
                ended_at=now() if forbidden or refused else None,
                keep_running=planned.keep_running,
                web_off=web_off,
                judged=judgement,
            )
            session.add(command)
            session.commit()
            command_id = command.id
            payload = command_out(command)
        self.bus.emit(cid, run_id, "command.created", payload)
        if forbidden and judgement:
            return "denied", refused_by_rule(judgement, planned.command)
        if refused:
            return "denied", PLANTED_REFUSED.format(why=planted)

        try:
            if where is not None:
                ws = await where()
                planned = plan_command(ws, args, cap)
                _same_tree("on_disk" in (judgement or {}), ws.root, seen)
        except ToolError as exc:  # its folder is not in the copy (one that is left out)
            self._set(
                cid, command_id, status="failed_to_start", output=f"error: {exc}", ended_at=now()
            )
            return "failed", f"error: {exc}"
        closed = self.closed_ports() if planned.keep_running else set()  # (asks the database)
        try:
            in_copy = ws.root != Path(project.root_path).resolve()
            # shortcut: a command that keeps running keeps what it was given after the
            # turn; stop such a one at the turn's end if a secret is ever given to a server.
            given = self.secrets(run_id)
            pin = push_judge.pinned(judgement)  # (KOLONİ runs it)
            start = self._executors(project).start
            running = (
                push_judge.PinnedPush(ws.root, pin)
                if pin
                else await start(
                    command_id,
                    planned.command,
                    planned.cwd_path,
                    copy=ws.root if in_copy else None,
                    secrets=given,
                    argv=argv,
                )
            )
        except StartError as exc:
            # The reason stays on the record, so the user sees it and not only the model.
            self._set(
                cid, command_id, status="failed_to_start", output=f"error: {exc}", ended_at=now()
            )
            return "failed", f"error: {exc}"

        # (Nothing from here on may fail: started, and not yet held by anything that ends it.)
        await self._begun(cid, command_id, running, ws.root)
        self._live[command_id] = (cid, "")
        self._heard[command_id] = time.monotonic()
        # (It gets this machine's environment, `KOLONI_*` and the secret variables the user did
        # not pass aside: a secret is hidden in what it prints.)
        self._masks[command_id] = OutputMask([*secret_values(os.environ), *given.values()])
        # Held back by name, told the model - and that the user can pass one (not one of a card).
        held = [
            name for name in held_back(os.environ, project.pass_env) if name.upper() not in given
        ]
        note = f"\n{HELD_BACK.format(names=', '.join(held))}" if held else ""
        started = time.monotonic()
        if not planned.keep_running:
            watched = self._through(cid, command_id, running, ws.root, planned.timeout)
            ended = await self.foreground.through(cid, command_id, watched)
            status, said = self._told(*ended, planned.timeout, time.monotonic() - started, recall)
            return status, said + _bare_name_hint(ended[2], planned.cwd_path) + note
        heard = {"url": None, "at": None, "scanned": 0, "closed": closed}
        # (Eager, as `Foreground.through`: a Stop before its first step would skip its kill.)
        life = asyncio.Task(
            self._through(cid, command_id, running, ws.root, None, heard),
            loop=asyncio.get_running_loop(),
            eager_start=True,
        )
        self._serving[command_id] = (cid, life)
        life.add_done_callback(lambda _: self._serving.pop(command_id, None))
        if not lead:
            self.with_agent[command_id] = agent_id
            life.add_done_callback(lambda _: self.with_agent.pop(command_id, None))
        if (tell := self.tells.get(call_id)) is None:
            status, said = await self._first_words(cid, command_id, life, heard, started)
            goes = "" if lead or life.done() else WITH_ITS_AGENT
            return status, said + note + goes
        goes_on, over = asyncio.get_running_loop().create_future(), False
        tell(command_id, life, goes_on)  # (before its first words: a Stop now finds it)
        try:
            status, said = await self._first_words(cid, command_id, life, heard, started)
            over = life.done()  # (its end is in what was just said)
        finally:
            goes_on.set_result(not over)
        goes = "" if lead or over else WITH_ITS_AGENT
        return status, said + ("" if over else TOLD) + note + goes

    async def _begun(self, cid: str, command_id: str, running, root: Path) -> None:
        """A started command on record as running - ended where that fails: nothing else would."""
        try:
            self._set(cid, command_id, status="running", started_at=now())
        except BaseException:
            if await self._end(running, True, root):  # (a Stop meanwhile)
                raise asyncio.CancelledError from None
            raise

    async def _through(
        self,
        cid: str,
        command_id: str,
        running,
        root: Path,
        timeout: int | None,
        heard: dict | None = None,
    ) -> Ended:
        """Watch a started command to its end and record it: how it ended, its exit code and
        its output. Raises CancelledError, once that is
        recorded, where it was stopped. `heard`: what a server said of its address."""
        state = {"truncated": False}
        drain = asyncio.ensure_future(self._drain(cid, command_id, running, state, heard))
        code: int | None = None
        cancelled = False
        try:
            code = await asyncio.wait_for(running.wait(), timeout)
            if heard is not None:  # (its launcher ended: the server it left on holds the output)
                await asyncio.wait({drain})
            status = "exited"
            # The process is done. Whatever it left running may still hold the output
            # open, so the rest of the output gets a moment, not forever.
            try:
                with contextlib.suppress(TimeoutError, Exception):
                    await asyncio.wait_for(asyncio.shield(drain), DRAIN_GRACE_SECONDS)
            except asyncio.CancelledError:  # (a Stop now: it ended by itself - its leftovers go)
                cancelled = True
        except TimeoutError:
            status = "timed_out"
        except asyncio.CancelledError:
            # Stop; or, of a server, KOLONİ closing ("stopped when KOLONİ closed").
            status, cancelled = "interrupted" if heard and self._closing else "killed", True
        except Exception:
            status = "killed"
        # From here to the record below nothing may be skipped, whatever arrives:
        # a second Stop must not leave the command "running".
        kill = status != "exited" or cancelled
        cancelled = await self._end(running, kill, root, heard is not None) or cancelled
        drain.cancel()
        # What was held back - half a line, with no end after it - comes out hidden now.
        mask = self._masks.pop(command_id, None)
        if mask is not None and (rest := mask.flush()) and not state["truncated"]:
            self._add_output(cid, command_id, rest, state)
        output = self._live.get(command_id, (cid, ""))[1]
        self._finish(cid, command_id, status, code, state["truncated"])
        if cancelled:
            raise asyncio.CancelledError
        return status, code, output

    _told = staticmethod(told)  # (`app.shell.foreground.told`)

    def _may_serve(
        self,
        session,
        cid: str,
        project: Project,
        ws: Workspace,
        ask: bool,
        where,
        agent_id: str,
        lead: bool = False,
    ) -> None:
        """Why a command may not keep running here, as a ToolError: said before anything of
        it is on record. A sub-agent's goes with its work (`end_with`).
        `lead`: the agent is the turn's Lead."""
        if lead and (where is not None or ws.root != Path(project.root_path).resolve()):
            raise ToolError(
                "keep_running does not run in the copy you work in: start it once the work is "
                "taken into the project (the user's Put it in), or run the server and its test in "
                "one command without keep_running"
            )
        if not ask:
            raise ToolError("keep_running is not for a turn nobody watches")
        if not lead:
            if list(self.with_agent.values()).count(agent_id) >= MAX_SERVING:
                raise ToolError(
                    f"at most {MAX_SERVING} commands of yours keep running: nothing was started. "
                    "stop_command stops one"
                )
            return
        serving = session.scalar(
            select(func.count())
            .select_from(Command)
            .join(Run, Run.id == Command.run_id)
            .where(
                Run.conversation_id == cid,
                Command.keep_running,
                Command.status.in_(("proposed", "approved", "running")),
                Command.id.not_in(self.with_agent),  # (an agent's own)
            )
        )
        if serving >= MAX_SERVING:
            raise ToolError(
                f"at most three commands keep running in a conversation, and {serving} do: "
                "nothing was started. The user can stop one under Preview"
            )

    async def _first_words(
        self,
        cid: str,
        command_id: str,
        life: asyncio.Future[Ended],
        heard: dict,
        started: float,
    ) -> tuple[str, str]:
        """The answer for a command that keeps running: once it said its address, its output
        went quiet or SERVE_AT_MOST is up - or, where it ended first, as any command's."""
        while (
            not life.done()
            and heard["url"] is None
            and (
                (heard["at"] is None or time.monotonic() - heard["at"] < SERVE_QUIET)
                and time.monotonic() - started < SERVE_AT_MOST
            )
        ):
            await asyncio.sleep(0.05)
        if not life.done() and heard["url"] is None and heard["at"] is not None:
            # (one printed last, with nothing after it, is whole once its output went quiet -
            # and still held back, with the half line it is on)
            mask = self._masks.get(command_id)
            output = self._live.get(command_id, (cid, ""))[1] + (mask.peek() if mask else "")
            self._look_for_address(cid, command_id, output + "\n", heard)
        if life.done():
            if life.cancelled():
                return "failed", "error: the command was stopped"
            return self._told(*life.result(), None, time.monotonic() - started)
        last = "\n".join(self._live.get(command_id, (cid, ""))[1].splitlines()[-20:])
        where = (
            f"serving {heard['url']}"
            if heard["url"]
            else "no address on this machine in its output yet"
        )
        return "succeeded", (
            f"keeps running as command {command_id}, {where}. The user sees its page under "
            f"Preview and can stop it there; command_output reads what it prints later, and "
            f"stop_command stops it. Its last lines:\n{for_model(last)}"
        )

    def stop(self, command_id: str) -> bool:
        """Stop a command that keeps running, or one running to its end (its row's), with
        what it started; False if none does."""
        serving = self._serving.get(command_id)
        if serving is None:
            return self.foreground.stop(command_id)
        serving[1].cancel()
        return True

    def serving_here(self, cid: str, whose: str | None = None) -> list[tuple[str, str]]:
        """The commands that keep running in a conversation now - `whose`: those one agent
        started -: (id, command line)."""
        ids = [command_id for command_id, (at, _life) in self._serving.items() if at == cid]
        if not ids:
            return []
        with self._factory() as session:
            return [
                (command_id, line)
                for command_id, line in session.execute(
                    select(Command.id, Command.command)
                    .where(Command.id.in_(ids))
                    .where(Command.agent_id == whose if whose else true())
                )
            ]

    def server(self, cid: str, command_id: str, whose: str | None = None) -> Command:
        """A command that keeps running (or did) in conversation `cid`, by its id - where it is
        none, a ToolError that names the ones running there now (`serving_here`'s `whose`: a line
        may hold what another agent gave it)."""
        with self._factory() as session:
            command = session.scalar(
                select(Command)
                .join(Run, Run.id == Command.run_id)
                .where(
                    Command.id == command_id,
                    Run.conversation_id == cid,
                    Command.keep_running.is_(True),
                )
            )
            if command is not None:
                session.expunge(command)
                return command
        running = "; ".join(f"{one} ({line})" for one, line in self.serving_here(cid, whose))
        raise ToolError(
            f"no command that keeps running in this conversation has the id {command_id!r}: "
            + (f"these run now - {running}" if running else "none runs now")
        )

    def output_of(self, command: Command, since: int | None) -> str:
        """command_output: what a command that keeps running (`server`) printed - hidden as it was
        kept (`_masks`), never the half line still held back - its newest OUTPUT_AT_MOST, or from
        `since` on; of one that ended, its record's."""
        command_id = command.id
        live = self._live.get(command_id) if command_id in self._serving else None
        text = live[1] if live is not None else command.output or ""
        total = len(text)
        start = max(0, total - OUTPUT_AT_MOST) if since is None else min(since, total)
        shown = text[start : start + OUTPUT_AT_MOST]
        end = start + len(shown)
        if live is not None:
            url = f", serving {command.preview_url}" if command.preview_url else ""
            state = f"keeps running{url}"
        else:
            code = f", exit code {command.exit_code}" if command.exit_code is not None else ""
            state = f"has ended ({command.status}{code})"
        said = f"Command {command_id} ({command.command}) {state}. Characters {start}-{end} of "
        said += f"{total} of its output"
        if end < total:
            said += f"; {total - end} more after them: call again with since={end}"
        elif live is not None:
            said += f"; for what it prints next, call again with since={end}"
        if command.output_truncated or text.endswith(TRUNCATED_NOTE):
            said += "; past 1 MiB its output is no longer kept"
        return f"{said}:\n{shown}" if shown else f"{said}: nothing new."

    async def stop_own(self, command: Command, agent_id: str, lead: bool) -> str:
        """stop_command: a command that keeps running (`server`), stopped with what it started -
        any of the chat's for its Orchestrator (`lead`: a new agent in each answer), else only one
        `agent_id` started itself - and waited for until it is on record ended, so that it can be
        started again at once (its port free, MAX_SERVING not reached)."""
        command_id = command.id
        if not lead and command.agent_id != agent_id:
            raise ToolError(NOT_YOURS.format(id=command_id))
        serving = self._serving.get(command_id)
        if serving is None and command.status in ("proposed", "approved"):
            raise ToolError(f"command {command_id} has not started yet: starting")
        if serving is None:
            raise ToolError(f"command {command_id} is not running: it has ended ({command.status})")
        serving[1].cancel()
        await asyncio.wait({serving[1]}, timeout=KILL_SECONDS + DRAIN_GRACE_SECONDS)
        with self._factory() as session:
            status = session.get_one(Command, command_id).status
        if status == "running":
            return f"Command {command_id} ({command.command}) is being stopped: not ended yet."
        return f"Command {command_id} ({command.command}) is stopped ({status})."

    def end_with(self, agent_id: str) -> set[asyncio.Task]:
        """An agent's work is over: what it kept running is stopped, now.
        Their ends, to wait for (`gone`): the copy's files are free then."""
        mine = [one for one, whose in self.with_agent.items() if whose == agent_id]
        lives = {self._serving[one][1] for one in mine if one in self._serving}
        for life in lives:
            if not life.cancelling():  # (a second one would cut its wait for the end short)
                life.cancel()
        return lives

    @staticmethod
    async def gone(lives: set[asyncio.Task]) -> None:
        if lives:
            await asyncio.wait(lives, timeout=KILL_SECONDS + DRAIN_GRACE_SECONDS)

    def stop_all(self, cid: str) -> None:
        """Stop every command of a conversation that keeps running."""
        for command_id, (at, _life) in list(self._serving.items()):
            if at == cid:
                self.stop(command_id)

    async def shutdown(self) -> None:
        """KOLONİ closes: every command that keeps running is stopped, and recorded so."""
        self._closing = True
        lives = [life for _cid, life in self._serving.values()]
        for life in lives:
            life.cancel()
        await asyncio.gather(*lives, return_exceptions=True)

    async def ask_for(
        self,
        run_id: str,
        cid: str,
        agent_id: str,
        call_id: str,
        command: str,
        web_off: bool = False,
        cwd: str | None = None,
        judgement: dict | None = None,
        seen: Path | None = None,
    ) -> tuple[bool, str]:
        """A command a CLI is about to run with a tool of its own: put it on record, held to what
        was decided of it as KOLONİ's own commands are (`run`'s `judgement`), and say
        whether it may run: (False, its id) where refused. KOLONİ does not run it; the record is
        completed when the CLI reports the end. `cwd`: where the CLI says it runs, on the record as
        KOLONİ's own commands' is ("." for the root). What it prints comes from the CLI, hidden
        there (`AgentRunner._observe_command`) for the screen and the record - the CLI's own model
        has read it already. A push's "fine" lapses where it moved (`push_judge.moved`). `seen`: the
        tree the judge looked at (its copy; None: the project)."""
        judgement = await asyncio.to_thread(_push_held_to, judgement, command)
        with self._factory() as session:
            project = session.get_one(
                Project, session.get_one(Conversation, cid).project_id
            ).root_path
        if moved := await asyncio.to_thread(
            # (a share's or a device's folder: judged at the root, never looked up - the CLI sink)
            _gate_open,
            judgement,
            seen or Path(project),
            command,
            _local(cwd),
            project,
        ):  # (K3: what it names changed after the judge looked)
            judgement = risk_judge.not_run(moved, _told(moved))
        forbidden = _refuses(judgement)
        with self._factory() as session:
            row = Command(
                run_id=run_id,
                agent_id=agent_id,
                tool_call_id=call_id,
                command=command,
                cwd=cwd,
                location="host",
                timeout_seconds=0,
                origin="cli",
                web_off=web_off,
                status="refused" if forbidden else "running",
                started_at=None if forbidden else now(),
                ended_at=now() if forbidden else None,
                judged=judgement,
            )
            session.add(row)
            session.commit()
            command_id, payload = row.id, command_out(row)
        self.bus.emit(cid, run_id, "command.created", payload)
        return not forbidden, command_id

    def ending(self, root: Path) -> list[asyncio.Future]:
        """The kills of commands that ran in a folder which are not over, or failed:
        while there is one, a process may still be at work in that folder."""
        return [kill for kill, at in self._ending.items() if at == root]

    async def _end(self, running, kill: bool, root: Path, server: bool = False) -> bool:
        """Kill (if asked) and release a command; returns whether Stop arrived meanwhile. Bounded
        and shielded: a kill that hangs, fails or is interrupted never keeps the caller from
        recording how the command ended. `root`: where it ran. A `server`'s processes are waited
        for: its working copy may be removed next, and Windows keeps their files shut till then."""

        async def end() -> None:
            if kill and server and hasattr(running, "ended"):
                await running.ended(ENDED_SECONDS)
            elif kill:
                await running.kill()
            await running.close()

        task = asyncio.ensure_future(asyncio.wait_for(end(), KILL_SECONDS))
        if kill:
            self._ending[task] = root
            task.add_done_callback(
                lambda done: (
                    None if done.cancelled() or done.exception() else self._ending.pop(done, None)
                )
            )
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError:
            return True  # the kill carries on in the background
        except Exception:
            pass  # could not kill it; the record still says what we know
        return False

    def close_open(
        self, run_id: str, cid: str, agent_id: str | None = None, calls: list[str] | None = None
    ) -> None:
        """Settle whatever a run (or one of its agents, or these of its tool calls) leaves behind: a
        command nobody decided on is rejected, one the user said yes to that never started - its
        agent never got its place, or its start never came back - is interrupted ("rejected" is the
        user's own no), and one still marked running (its task was cut short) is killed."""
        with self._factory() as session:
            query = select(Command).where(
                Command.run_id == run_id,
                Command.status.in_(("proposed", "approved", "running")),
            )
            if agent_id is not None:
                query = query.where(Command.agent_id == agent_id)
            if calls is not None:
                query = query.where(Command.tool_call_id.in_(calls))
            # (A command that keeps running outlives its turn: it is stopped by itself.)
            leftover = [c for c in session.scalars(query) if c.id not in self._serving]
            for command in leftover:
                if command.status == "running":
                    command.output = self._live.pop(command.id, (cid, command.output))[1]
                    self._heard.pop(command.id, None)
                    command.status = "killed"
                else:
                    # (a card of before 0.2.1 nobody decided: rejected, as then)
                    command.status = "interrupted" if command.status == "approved" else "rejected"
                command.ended_at = now()
            session.commit()
            payloads = [command_event(command) for command in leftover]
        for payload in payloads:
            self.bus.emit(cid, run_id, "command.updated", payload)

    # --- steps -----------------------------------------------------------------

    async def _drain(
        self, cid: str, command_id: str, running, state: dict, heard: dict | None = None
    ) -> None:
        """Read the output to the end; keep and publish at most MAX_STORED_OUTPUT of it. Of
        a command that keeps running (`heard`), take the first address it serves on."""
        last_flush = time.monotonic()
        mask = self._masks[command_id]
        async for chunk in running:
            self._heard[command_id] = time.monotonic()
            if state["truncated"]:
                continue  # keep reading so the process is never blocked on a full pipe
            if heard is not None:
                heard["at"] = time.monotonic()
            chunk = mask.feed(chunk)
            if not chunk:
                continue  # half a line: it waits for the rest (a secret may be cut in two)
            output = self._add_output(cid, command_id, chunk, state)
            if heard is not None and heard["url"] is None:
                self._look_for_address(cid, command_id, output, heard)
            if time.monotonic() - last_flush >= FLUSH_SECONDS:
                last_flush = time.monotonic()
                self._save_output(command_id, output)

    def _add_output(self, cid: str, command_id: str, chunk: str, state: dict) -> str:
        """Keep and publish a piece of a command's output, at most MAX_STORED_OUTPUT of it
        in all; returns the output so far."""
        current = self._live[command_id][1]
        room = MAX_STORED_OUTPUT - len(current)
        if len(chunk) > room:
            chunk = chunk[:room] + TRUNCATED_NOTE
            state["truncated"] = True
        self._live[command_id] = (cid, current + chunk)
        self.bus.emit_transient(cid, "command.output", {"command_id": command_id, "text": chunk})
        return current + chunk

    def _look_for_address(self, cid: str, command_id: str, output: str, heard: dict) -> None:
        # (From a little before where the last look ended: an address cut by a chunk is whole.)
        # shortcut: the address is only what the output says - a server that prints none stays
        # "starting"; find the loopback port its process tree listens on if one is seen.
        url = preview_url(output[max(0, heard["scanned"] - 512) :], heard["closed"])
        heard["scanned"] = len(output)
        if url:
            heard["url"] = url
            self._set(cid, command_id, preview_url=url)

    def _save_output(self, command_id: str, output: str) -> None:
        with self._factory() as session:
            session.get_one(Command, command_id).output = output
            session.commit()

    def hide_again(self) -> None:
        """A secret was just given: it is hidden too in what the commands at work printed before -
        as kept, on record and on the pages that are open."""
        for command_id, (cid, output) in list(self._live.items()):
            if (clean := raw.hidden(output)) != output:
                self._live[command_id] = (cid, clean)
                self._save_output(command_id, clean)
                sync = {"command_id": command_id, "output": clean}
                self.bus.emit_transient(cid, "command.sync", sync)

    def _finish(
        self, cid: str, command_id: str, status: str, code: int | None, truncated: bool
    ) -> str:
        """Record how a command ended, with its output (no longer live); returns that output."""
        output = self._live.pop(command_id, (cid, ""))[1]
        self._heard.pop(command_id, None)
        self._set(
            cid,
            command_id,
            status=status,
            exit_code=code if status == "exited" else None,
            output=output,
            output_truncated=truncated,
            ended_at=now(),
        )
        return output

    def _set(self, cid: str, command_id: str, **fields) -> None:
        with self._factory() as session:
            command = session.get_one(Command, command_id)
            for key, value in fields.items():
                setattr(command, key, value)
            session.commit()
            run_id, payload = command.run_id, command_event(command)
        self.bus.emit(cid, run_id, "command.updated", payload)
