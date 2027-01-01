"""Runs commands on this machine, in the project folder, as the app's own user."""

import asyncio
import codecs
import contextlib
import contextvars
import functools
import ntpath
import os
import posixpath
import re
import shutil
import signal
import subprocess
import sys
import time
from collections.abc import AsyncIterator, Iterable, Iterator, Mapping, Sequence
from pathlib import Path

from app.executors.base import StartError
from app.executors.winjob import Job, resume
from app.shell.commands import held_back
from app.workspace import copies

CHUNK = 4096
# On Windows a process is started suspended and runs only once it is in its
# job (`_job_for`): one put there after it started could start children first, outside it,
# and they outlived Stop. (CREATE_SUSPENDED; Popen refuses creationflags off Windows.)
SUSPENDED: dict = {"creationflags": 0x4} if sys.platform == "win32" else {}

# The commands and CLIs started in the work under way, kept for whoever set a list: a program one
# of them opened is that chat's own (`ComputerMixin._opened_here`).
STARTED: contextvars.ContextVar[list | None] = contextvars.ContextVar("started", default=None)

# Windows PowerShell writes program and cmdlet output in the OEM code page unless told
# otherwise, which turns "ş" into "s" or "?". Ask for UTF-8 before anything runs.
# 5.1 also reads a file without a BOM in the ANSI code page ("KÃ¼Ã§Ã¼k"), so files are
# read as UTF-8 - and written so too: read right but written in ANSI, "ş" comes back as "s"
# (measured). The cost: Set-Content and Out-File (and `>`) start a file with a UTF-8 BOM (5.1
# has no UTF-8 without one; before, Set-Content wrote ANSI and `>` UTF-16LE); Add-Content to a
# file that is there adds none. A file in an ANSI code page (cp1252, cp1254) reads with U+FFFD
# for its non-ASCII letters, and read, changed and written back it loses them (EF BF BD in
# the file) - where the old round trip kept its bytes by chance.
# PowerShell 7 (`pwsh`) is preferred where it is. Measured (7.6.9): its console is
# still ibm437 without the first line ("ş" printed as "s"), and with 'UTF8' its Set-Content,
# Out-File, `>` and Add-Content all write without a BOM - the same prologue serves both.
_PS_PROLOGUE = (
    # 7 colours its errors with ANSI escapes even into a pipe (measured); 5.1 has no $PSStyle.
    "if ($PSStyle) { $PSStyle.OutputRendering = 'PlainText' }; "
    "[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false); "
    "$OutputEncoding = [Console]::OutputEncoding; "
    "$PSDefaultParameterValues = @{'Get-Content:Encoding' = 'UTF8'; "
    "'Set-Content:Encoding' = 'UTF8'; 'Add-Content:Encoding' = 'UTF8'; "
    "'Out-File:Encoding' = 'UTF8'}\n"
    # `gci | select name` once printed only "\n". The whole -Command script is
    # one pipeline into one Out-Default, whose table formatter holds objects with no
    # predefined view until that pipeline ends - and the epilogue's `exit` ends it before
    # then (measured 5.1 and 7.6.9: nothing even after a Start-Sleep; `gci` alone, with a
    # view, streamed). So the command is a pipeline of its own, dot-sourced to keep its scope
    # and `$?`: its table is written out before `exit` comes.
    # `$true` first: a command ending in a top-level `return` leaves the block before `$?` is
    # taken, and exits 0 as it did.
    # shortcut: an unbalanced `}` in the command is reported at the epilogue's line, not the
    # command's; objects left on the pipeline before an in-command `exit` or `throw` are still
    # lost (as before); Write-Host text comes before a later table. Upgrade if an agent is
    # seen misled by any of these.
    "$koloniOk = $true; . {\n"
)
# What the agent is told of it with where its commands run (`AgentRunner`'s shell_note),
# in 5.1 alone (`shell_writes`).
SHELL_WRITES = (
    " In this shell Set-Content, Out-File and > write UTF-8 with a BOM: write JSON, "
    "TOML and scripts with write_file instead."
    if sys.platform == "win32"
    else ""
)
# PowerShell itself exits 0 or 1 whatever happened inside. Report the last statement:
# success is 0; a failed program passes its own exit code on; a failed cmdlet is 1.
_PS_EPILOGUE = (
    "\n$koloniOk = $? } | Out-Default; "
    "if ($koloniOk) { exit 0 } "
    "elseif ($LASTEXITCODE) { exit $LASTEXITCODE } "
    "else { exit 1 }"
)


@functools.cache
def _pwsh_found() -> tuple[str, ...]:
    """Every pwsh in sight, once per process: an install under Program Files first, then
    each on PATH - `which` gives only the first, and the Store alias may stand before an
    install (or this process may have started before it was installed). Empty off Windows."""
    if sys.platform != "win32":
        return ()
    installed = Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "PowerShell"
    on_path = (
        shutil.which("pwsh", path=entry)
        for entry in os.environ.get("PATH", "").split(os.pathsep)
        if entry
    )
    return tuple(
        dict.fromkeys(
            str(p) for p in (*sorted(installed.glob("7*/pwsh.exe")), *filter(None, on_path))
        )
    )


def _pwsh() -> str | None:
    """PowerShell 7 to run commands with; None where there is none, or only the Store's -
    then Windows PowerShell 5.1 runs them as before.
    shortcut: the Store package (under WindowsApps) is not used - measured 29 Oct, pwsh
    7.6.9: a command's children are not in KOLONİ's job (IsProcessInJob 0) and outlive its
    kill; upgrade when a Store pwsh is measured to keep them in it."""
    return next((p for p in _pwsh_found() if "\\windowsapps\\" not in p.lower()), None)


STORE_PWSH_NOTE = (
    "PowerShell 7 from the Store cannot be used (its commands' child processes escape KOLONİ's "
    "kill): install it with winget install --id Microsoft.PowerShell -e --source winget; until "
    "then commands run in Windows PowerShell 5.1 (Set-Content writes a UTF-8 BOM)"
)


def store_pwsh_note() -> str | None:
    """Why a pwsh that is there is not the shell, for the Commands settings; None otherwise."""
    return STORE_PWSH_NOTE if _pwsh_found() and not _pwsh() else None


def shell_argv(command: str) -> list[str]:
    """The command line that runs `command` in the shell. On Windows: PowerShell 7 where there
    is one, else powershell.exe, with `-NoProfile -NonInteractive`, the command wrapped in the
    UTF-8 prologue and the epilogue that reports the last statement's exit code. Elsewhere:
    `/bin/sh -c`."""
    if sys.platform == "win32":
        script = f"{_PS_PROLOGUE}{command}{_PS_EPILOGUE}"
        return [_pwsh() or "powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script]
    return ["/bin/sh", "-c", command]


def shell_name() -> str:
    """The shell's name: `sh` off Windows; on Windows `PowerShell 7` or `Windows PowerShell`."""
    if sys.platform != "win32":
        return "sh"
    return "PowerShell 7" if _pwsh() else "Windows PowerShell"


def shell_writes() -> str:
    """The BOM warning, for the shell that writes one (Windows PowerShell 5.1); "" for any
    other."""
    return "" if _pwsh() else SHELL_WRITES


def copy_python_path(copy: Path, already: str | None) -> str:
    """PYTHONPATH for a command run in a working copy: the copy's own code first (its `src`
    folder too, where there is one), then `already`, the value the command had. The
    `.venv` it uses is the project's, linked - and a package installed there to be
    edited in place (`pip install -e .`) names the project's folder, not the copy's."""
    first = [str(copy), *([str(copy / "src")] if (copy / "src").is_dir() else [])]
    return os.pathsep.join([*first, *([already] if already else [])])


# A caller's word that a working copy's code is not put first on PYTHONPATH (Code style's own
# tools: a `mypy/__init__.py` an agent wrote in the copy is never imported before the tool's
# own) - taken out of what the command gets. Any other run in a copy has the copy first.
NO_COPY_PATH = "KOLONI_NO_COPY_PATH"


class ProcessCommand:
    """A running child process whose merged output is read as text."""

    def __init__(self, process: asyncio.subprocess.Process, job: Job | None = None):
        self._process = process
        self._job = job
        self._killed = False

    async def __aiter__(self) -> AsyncIterator[str]:
        assert self._process.stdout is not None
        # Incremental: a multi-byte character may be split across two reads.
        decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        while chunk := await self._process.stdout.read(CHUNK):
            if text := decoder.decode(chunk):
                yield text
        if tail := decoder.decode(b"", final=True):
            yield tail

    async def wait(self) -> int:
        """The exit code, once the process has ended."""
        # (Not asyncio's own wait(): on 3.12 it is over only once the output closes too, and a
        # program the command left behind may hold that open. `returncode` is set at the exit.)
        while self._process.returncode is None:
            await asyncio.sleep(0.05)
        return self._process.returncode

    async def kill(self) -> None:
        """End the process and everything it started, even if the shell already exited - but
        where Windows refused a job, `taskkill /T` reaches the children only while the shell
        lives."""
        if self._killed:
            return
        self._killed = True
        await self._kill_tree()

    async def close(self) -> None:
        """Called once the command is over: nothing it started is left running."""
        await self.kill()

    async def ended(self, seconds: float) -> None:
        """`kill`, then wait - at most `seconds` - till nothing of its tree runs: a process lets go
        of its files only once it has ended (a browser's profile, which is removed next). On
        Windows every process of its job (Windows ends them after the job is terminated); else
        its own process."""
        deadline = time.monotonic() + seconds
        if self._job is not None and not self._killed:
            self._job.terminate(keep=True)
            while self._job.alive() and time.monotonic() < deadline:
                await asyncio.sleep(0.05)
        await self.kill()
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(self._process.wait(), max(0.1, deadline - time.monotonic()))

    async def _kill_tree(self) -> None:
        """End the tree: terminate the job; without one, `taskkill /F /T` on Windows, SIGKILL to
        the process group elsewhere."""
        pid = self._process.pid
        if self._job is not None:
            self._job.terminate()
        elif sys.platform == "win32":
            # No job (Windows refused one): /T reaches the children while the shell lives.
            killer = await asyncio.create_subprocess_exec(
                "taskkill",
                "/F",
                "/T",
                "/PID",
                str(pid),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            await killer.wait()
        else:
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.killpg(pid, signal.SIGKILL)


def no_cwd_search(env: dict[str, str]) -> dict[str, str]:
    """`env` where cmd.exe finds a bare program name (an npm `.cmd` shim's `node`) on PATH
    alone, never first in the folder it runs in - where an agent may have written a `node.cmd` -
    over any spelling of it the user's own holds (Windows' names ignore case: two would both go
    to the process); the git `app.git` starts is given the same variable. And no `CDPATH`:
    `cd src` is the folder's own `src`, never one a CDPATH names."""
    return {
        **{
            k: v
            for k, v in env.items()
            if k.upper() not in ("NODEFAULTCURRENTDIRECTORYINEXEPATH", "CDPATH")
        },
        "NoDefaultCurrentDirectoryInExePath": "1",
    }


def command_env(passed: str | None = None) -> dict[str, str]:
    """This machine's environment as a program KOLONİ starts gets it: KOLONİ's own settings (a
    model server's key among them: every `KOLONI_` variable) are not its to see, nor a secret
    variable the user did not pass (`passed`, a project's `pass_env`) - what it prints is kept.
    No search of its folder for a bare name (`no_cwd_search`)."""
    held = set(held_back(os.environ, passed))
    return no_cwd_search(
        {
            k: v
            for k, v in os.environ.items()
            if not k.upper().startswith("KOLONI_") and k not in held
        }
    )


@functools.cache
def _starts(*words: str) -> bool:
    """Whether the Python `words` name starts at all - asked of it once per process: Windows' Store
    puts a `python.exe` on PATH that only says Python was not found, and a `py` may have no Python
    to start. Blocking.
    shortcut: a Python installed after a no is seen from KOLONİ's next start on."""
    # (Python's install manager fetches a missing one unless told not to: nothing is installed)
    env = {**command_env(), "PYTHON_MANAGER_AUTOMATIC_INSTALL": "false"}
    try:
        done = subprocess.run(
            [*words, "-I", "-c", ""],
            env=env,
            cwd=os.path.dirname(words[0]),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return done.returncode == 0


def python_words(
    path: str, windows: bool = sys.platform == "win32", batch: bool = True
) -> list[str] | None:
    """The Python KOLONİ runs a script of its own picking with (a skill's `.py`), as a line's first
    words: `python` on `path`, else `python3` (on Windows `py -3`), else the one KOLONİ's own was
    made from - never KOLONİ's venv for want of another. None: no Python there. One of the Store's
    aliases, or a launcher, only where it starts (`_starts`). Its bare name only where the shell
    finds that very file by it; else (an alias that does not start, or a folder not named in full,
    stands before it on `path`) its full path, to be run with no shell. A batch file (pyenv's
    `python.bat`) only with `batch`: it cannot be handed arguments (`program_argv`). Blocking."""
    for name, *options in (("python",), ("py", "-3")) if windows else (("python",), ("python3",)):
        bare = True
        for entry in path.split(os.pathsep):
            found = shutil.which(os.path.join(entry, name)) if os.path.isabs(entry) else None
            if found is None:
                bare = bare and os.path.isabs(entry)
                continue
            alias = "/microsoft/windowsapps/" in found.replace("\\", "/").lower()
            shim = found.lower().endswith((".bat", ".cmd"))
            # (a shim is run by its bare name alone: a shell's)
            if (shim and not (batch and bare)) or (
                (alias or options) and not _starts(found, *options)
            ):
                bare = False
                continue
            return [name if bare else found, *options]
    base = getattr(sys, "_base_executable", "") or sys.executable
    return [base] if base and os.path.isfile(base) else None


# VS Code puts this folder on the user's PATH: its `copilot` starts the real one where there is one,
# else offers to install it (seen on Windows, 1 Jan 2027). It is no sign that Copilot is there.
COPILOT_SHIM = "copilot-shim"


def _first(name: str, folders: Iterable[str]) -> str | None:
    """The program `name` in the first of `folders` that has it (`COPILOT_SHIM` is passed over)."""
    real = (one for one in folders if Path(one).name.lower() != COPILOT_SHIM)
    return next(filter(None, (shutil.which(os.path.join(one, name)) for one in real)), None)


# Where a CLI's own installer or npm puts it, though PATH may not name it: Claude Code's (seen on
# Windows), npm's global folder (`scripts/cli-surface.ps1`), Copilot's alias
# (`CopilotSessionClient._command`).
# shortcut: Homebrew's, npm's folder off Windows and Node version managers' are not here, as no
# install into them was looked at: PATH has them where KOLONİ starts from the user's terminal; add
# one once it is.
CLI_FOLDERS = {
    True: ("~/.local/bin", r"%APPDATA%\npm", r"%LOCALAPPDATA%\Microsoft\WindowsApps"),
    False: ("~/.local/bin",),
}


def _registry() -> list[dict[str, str]]:
    """The machine's variables and then the user's, as Windows gives them to a terminal opened now
    (their %NAMES% not yet read); empty off Windows."""
    machine: dict[str, str] = {}
    user: dict[str, str] = {}
    if sys.platform == "win32":
        import winreg

        at = r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"
        for root, key, told in (
            (winreg.HKEY_LOCAL_MACHINE, at, machine),
            (winreg.HKEY_CURRENT_USER, "Environment", user),
        ):
            with contextlib.suppress(OSError), winreg.OpenKey(root, key) as opened:
                for one in range(winreg.QueryInfoKey(opened)[1]):
                    name, value, _ = winreg.EnumValue(opened, one)
                    told[name.upper()] = str(value)
    machine.pop("USERNAME", None)  # (it is SYSTEM there: a terminal has the user's own)
    return [machine, user]


def _path_now() -> list[str]:
    """The folders of Windows' PATH as it is now. A %NAME% is the registry's, which may be newer
    than KOLONİ (nvm-windows' %NVM_HOME%), else KOLONİ's own; one nobody knows is left as it is."""
    machine, user = _registry()
    known = {name.upper(): value for name, value in os.environ.items()} | machine | user
    path = ";".join(one.get("PATH", "") for one in (machine, user))
    for _ in range(2):  # (a value may name another: %LOCALAPPDATA%\pnpm)
        path = re.sub("%([^%;]+)%", lambda named: known.get(named[1].upper(), named[0]), path)
    return path.split(";")


def _later_folders(windows: bool = sys.platform == "win32") -> Iterator[str]:
    """Where a CLI is looked for after KOLONİ's own PATH, which is as old as its start: on Windows
    PATH as it is now, then CLI_FOLDERS. Only folders named in full."""
    paths = ntpath if windows else posixpath
    if windows:
        yield from filter(ntpath.isabs, _path_now())
    for one in CLI_FOLDERS[windows]:
        if paths.isabs(folder := paths.expanduser(paths.expandvars(one))):
            yield folder


def _on_path(path: str) -> list[str]:
    """The folders of `path` that are named in full."""
    return [one for one in path.split(os.pathsep) if os.path.isabs(one)]


def cli_off_path(name: str) -> str | None:
    """The CLI `name` in full where KOLONİ's own PATH has none, so that the user's terminal may not
    know its name either; None where PATH has it, or it is nowhere."""
    if _first(name, _on_path(os.environ.get("PATH", ""))):
        return None
    return _first(name, _later_folders())


def find_cli(name: str) -> str | None:
    """The user's CLI called `name`, wherever one is looked for or started: on KOLONİ's PATH, then
    in `_later_folders` - so one installed while KOLONİ runs is found, and none it had is replaced.
    Never in KOLONİ's own folder or by a folder not named in full (Windows' search looks there
    first). A path the user gave is that file alone."""
    if os.path.dirname(name):
        return shutil.which(name)
    return _first(name, _on_path(os.environ.get("PATH", ""))) or cli_off_path(name)


def with_node(program: str, env: dict[str, str]) -> dict[str, str]:
    """`env` for the CLI at `program`. Where PATH has neither it nor `node`, which npm's CLIs start
    by name, the folder of the `node` found as a CLI is comes last on it. Nothing else is added:
    a CLI's commands get this PATH too."""
    on_path = _on_path(env.get("PATH", ""))
    if _first(os.path.basename(program), on_path) or _first("node", on_path):
        return env
    if (node := _first("node", _later_folders())) is None:
        return env
    return {**env, "PATH": os.pathsep.join(filter(None, [env.get("PATH"), os.path.dirname(node)]))}


def program_argv(argv: Sequence[str], path: str) -> list[str]:
    """`argv` with its program (a bare name) found on `path` alone, as the shell would find it:
    Windows' own search looks in KOLONİ's folder and the one it runs in first, where an agent may
    have written one. One named by its full path is that file. StartError where it is not there,
    and where it is a batch file: cmd.exe would read its arguments again, as a command line."""
    named = os.path.isabs(argv[0])
    found = _first(argv[0], [""] if named else _on_path(path))
    if found is None:
        raise StartError(f"{argv[0]} is not installed here (not on PATH)")
    if found.lower().endswith((".bat", ".cmd")):
        raise StartError(
            f"{argv[0]} is a batch file here ({found}), which cannot be given arguments as they "
            "are: run the script without args"
        )
    return [found, *argv[1:]]


class HostExecutor:
    """Runs commands on this machine, in the folder given, as the app's own user.
    `pass_env`: the secret variables it is given all the same (a project's `pass_env`)."""

    def __init__(self, pass_env: str | None = None):
        self._pass_env = pass_env  # the secret variables it is given all the same

    async def start(
        self,
        command_id: str,
        command: str,
        cwd: Path,
        copy: Path | None = None,
        secrets: Mapping[str, str] | None = None,
        env: Mapping[str, str] | None = None,
        argv: Sequence[str] | None = None,
    ) -> ProcessCommand:
        """Start `command` in the shell, in the folder `cwd` - or, where given, the program and
        arguments it stands for (`argv`, `program_argv`), no shell; the running `ProcessCommand`.
        StartError where `cwd` is not a folder or the shell cannot be started. The command gets
        this machine's environment less what is held back (`command_env`), then `secrets` (the
        variables the user gave this turn on a card) and `env` (what KOLONİ sets besides; its
        `NO_COPY_PATH` is read here and not passed on), and Python's UTF-8 mode, no `__pycache__`
        and, unless the user set it otherwise, unbuffered output. In a working copy (`copy`) the
        copy's code is first on PYTHONPATH - not where `env` has `NO_COPY_PATH` - and git never
        answers with a repository the copies folder is in, nor runs a hook of the one it finds.
        Off Windows the command has a process group of its own. On Windows it is started
        suspended and let run once it is put in a job (`_job_for`); where Windows refuses a job it
        runs without one, and `kill` then reaches its children only while the shell lives."""
        if not cwd.is_dir():
            raise StartError(f"{cwd} is not a folder")
        copy_first = NO_COPY_PATH not in (env or {})
        # Python programs would otherwise print in the ANSI code page - and leave __pycache__/
        # in the project (live). (What the user gave on a card goes in over what was held back.)
        env = {
            **command_env(self._pass_env),
            **(secrets or {}),
            **{k: v for k, v in (env or {}).items() if k != NO_COPY_PATH},
            "PYTHONUTF8": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        # Its output is read as UTF-8: the user's own setting is kept only where it is UTF-8 too
        # (utf-8:surrogateescape, say).
        if not env.get("PYTHONIOENCODING", "").lower().startswith(("utf-8", "utf8")):
            env["PYTHONIOENCODING"] = "utf-8"
        # Python buffers what it prints to a pipe: once a server's "Serving on ..." never came
        # and its preview waited for an address. A user's own setting is kept.
        env.setdefault("PYTHONUNBUFFERED", "1")
        if copy is not None and copy_first:
            env["PYTHONPATH"] = copy_python_path(copy, env.get("PYTHONPATH"))
        try:
            if copy is not None:
                # git in a copy never answers with a repository the copies folder is in, nor runs
                # a hook of the one it finds (a branch's worktree is the user's own repository).
                # (Its empty hooks folder made: OSError.)
                env.update(await asyncio.to_thread(copies.git_env, copy, env))
            process = await asyncio.create_subprocess_exec(
                *(program_argv(argv, env.get("PATH", "")) if argv else shell_argv(command)),
                cwd=cwd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                env=env,
                # Its own process group, so the whole tree can be signalled at once.
                # shortcut: on POSIX nothing ends that group if KOLONİ itself is killed (-9,
                # OOM; Windows has its kill-on-close job): a keep_running server lives on.
                # PR_SET_PDEATHSIG reaches only the shell, and needs
                # preexec_fn; a sweep at the next start needs each command's pgid and start
                # time kept (a pgid alone may be the user's own by then). Do the sweep if
                # ghost servers are seen on Linux or macOS.
                start_new_session=sys.platform != "win32",
                **SUSPENDED,
            )
        except OSError as exc:
            what = argv[0] if argv else "the shell"
            raise StartError(f"could not start {what}: {exc.strerror or exc}") from None
        return ProcessCommand(process, _job_for(process))


def _job_for(process: asyncio.subprocess.Process) -> Job | None:
    """Its job, None where there is none (off Windows, or where Windows refused one). A process
    started SUSPENDED is let run from here on - inside its job where it has one - so whoever
    starts one so calls this at once, with no await between. Where its handle cannot be read, or
    Windows will not let it run, the process is killed: it is never left suspended."""
    if (started := STARTED.get()) is not None:
        started.append(process)
    if sys.platform != "win32":
        return None
    try:
        # asyncio keeps the Popen object, and with it the Windows process handle.
        popen = getattr(process, "_transport").get_extra_info("subprocess")  # noqa: B009
        handle = int(popen._handle)
    except Exception:
        with contextlib.suppress(Exception):
            process.kill()  # (started suspended, nothing here could let it run)
        return None
    try:
        return Job.for_process(handle)  # pyrefly: ignore[unbound-name]  # (Linux: never reached)
    except Exception:
        return None
    finally:
        if not resume(handle):  # pyrefly: ignore[unbound-name]  # (Linux: never reached)
            with contextlib.suppress(OSError):
                popen.kill()  # pyrefly: ignore[unbound-name]  # (Linux: never reached) never left suspended: it is seen to end instead
