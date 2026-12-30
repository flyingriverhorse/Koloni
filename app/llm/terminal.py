"""A terminal window on this computer with a CLI's own sign-in typed in it, for the user to go
through. What runs is the CLI kind's fixed command (catalog.json) with the program the finder
returned - nothing of a request."""

import os
import shlex
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

from app.executors.host import find_cli, with_node
from app.llm import catalog
from app.llm.model_cli import CMD_ACTS_ON, HOMES, SIGN_INS
from app.llm.providers import CLI_COMMANDS
from app.workspace import opening
from app.workspace.views import Refused

NO_TERMINAL = "No terminal can be opened here: run the command in one yourself."
# How each Linux terminal takes the program it runs.
# shortcut: from their manuals, not measured here - try each on a Linux desktop if one is said not
# to open.
EMULATORS = (
    ("x-terminal-emulator", "-e"),
    ("gnome-terminal", "--"),
    ("konsole", "-e"),
    ("xfce4-terminal", "-x"),
    ("xterm", "-e"),
)
MAC = (
    "on run argv",
    'tell application "Terminal" to do script (item 1 of argv)',
    'tell application "Terminal" to activate',
    "end run",
)


def command(
    program: str,
    rest: list[str],
    env: dict[str, str],
    platform: str,
    which: Callable[[str], str | None] = shutil.which,
) -> str | list[str] | None:
    """What opens a terminal that runs `program` and stays open after it; None: nothing can here.
    `env`: what the window cannot be given otherwise (macOS starts it apart from KOLONİ)."""
    if platform == "win32":
        # cmd.exe reads its line itself: no path it would act on.
        if '"' in program or CMD_ACTS_ON.search(program):
            return None
        shell = os.path.join(os.environ.get("SYSTEMROOT") or "C:\\Windows", "System32", "cmd.exe")
        return f'"{shell}" /d /s /k ""{program}" {" ".join(rest)}"'
    line = shlex.join([program, *rest])
    if platform == "darwin":
        there = "".join(f"{name}={shlex.quote(value)} " for name, value in env.items())
        script = [part for words in MAC for part in ("-e", words)]
        osascript = which("osascript")
        return [osascript, *script, there + line] if osascript else None
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        return None
    for name, runs in EMULATORS:
        if found := which(name):
            return [found, runs, "sh", "-c", f'{line}; exec "${{SHELL:-sh}}"']
    return None


def _sign_in(kind: str, executable: str | None, home: Path | None):
    """(what opens the terminal, the program, its sign-in folder's variable); None: no way."""
    told = catalog.sign_in(kind) if kind in catalog.STATUS else None
    program = find_cli(executable or CLI_COMMANDS[kind]) if told else None
    if told is None or program is None:
        return None
    own = {HOMES[CLI_COMMANDS[kind]]: str(home)} if home else {}
    opens = command(program, told["command"].split()[1:], own, sys.platform)
    return (opens, program, own) if opens else None


def can_open(kind: str, executable: str | None, home: Path | None) -> bool:
    return _sign_in(kind, executable, home) is not None


def open_sign_in(kind: str, executable: str | None, home: Path | None) -> None:
    """Open it, or raise Refused (409). Not waited for: the page reads the sign-in again when it is
    looked at."""
    found = _sign_in(kind, executable, home)
    if found is None:
        raise Refused(409, NO_TERMINAL)
    opens, program, own = found
    env = {name: value for name, value in os.environ.items() if not name.startswith("KOLONI_")}
    if own:  # (signed in by its folder alone, as KOLONİ runs it: `CliStepClient._start`)
        drop = SIGN_INS[CLI_COMMANDS[kind]]
        env = {name: value for name, value in env.items() if not name.upper().startswith(drop)}
        Path(*own.values()).mkdir(parents=True, exist_ok=True)
    try:
        # (a line built here: the finder's program and the kind's fixed words)
        opening.popen(  # noqa: S603
            opens,
            env=with_node(program, env | own),
            cwd=Path.home(),
            creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0),
            start_new_session=True,  # (not Windows': its window outlives KOLONİ by the console)
        )
    except OSError as exc:
        raise Refused(409, f"{NO_TERMINAL} ({exc.strerror or exc})") from None
