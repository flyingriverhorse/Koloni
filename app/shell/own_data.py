"""KOLONİ's own data folder - its runtime root - as a command line may reach it (A1 of the s3a fix
round, a code limit the main session added on the owner's behalf: `command_facts.KOLONI_DATA`).

That folder holds the database (`koloni.db`): the judge's switch, read at each command, the rules
and messages the judge reads as the user's words, the allow rules, the providers' API keys and the
whole record. One line that runs unjudged there switches the judge off for good, and nothing shows
it; a read hands the keys to a model's provider. So no command line reaches it - a read neither -,
however it is spelt: the root's path as configured or as it really is, an 8.3 short name, `..` from
where the line works, `~` or a home variable, KOLONİ's own variable (its environment is the line's),
the database's name; in an interpreter's inline code too (a name no agent has an honest reason to
write). The working copies made there (`copies.FOLDER`) are the agents' own: not this folder's.
The file tools fence the same places already (`workspace.never`, OWN_RECORD).
shortcut: a name the line builds as it runs (`'kol'+'oni.db'`, `$x$y`) is not read here - the judge
reads such a line; read it if one is seen."""

import ctypes
import functools
import os
import re
import sys
from pathlib import Path

from app.config import REPO_ROOT
from app.shell.commands import _PARTS
from app.workspace import home_of

# The names that hold the folder by themselves: the database's file (and its -wal / -shm beside it)
# and KOLONİ's own variable for the folder.
_NAMES = re.compile(r"(?i)koloni\.db|koloni_runtime_root")
# What ends a path in a line (a word's own letters go on: `runtime2` is another folder).
_END = r"(?![\w.-])"
# A word of a line, as `limit` reads it: between spaces, quotes, chains, groups and redirections.
_WORD = re.compile(r"""[^\s;&|()<>'"`,]+""")
_CD = re.compile(
    r"(?i)^\s*(?:cd|chdir|pushd|sl|set-location|push-location)\s+(?:-\w+\s+)?(\S+)\s*$"
)
# Home by its variables, each shell's (`~` and %USERPROFILE%: `workspace.home_of`).
_HOME = re.compile(r"(?i)^(?:\$\{?home\}?|\$env:(?:userprofile|home))(?=$|[\\/])")


def _short(path: str) -> str:
    """A path's 8.3 short name on Windows (`C:\\PROGRA~1`), where it has one; else itself."""
    if sys.platform != "win32":
        return path
    buffer = ctypes.create_unicode_buffer(32768)
    if ctypes.windll.kernel32.GetShortPathNameW(path, buffer, len(buffer)):  # pyrefly: ignore[missing-attribute]  # (Windows only)
        return buffer.value
    return path


def _plain(path: str) -> str:
    """A path as places are compared here: `/` for `\\`, in any case, no trailing `/`."""
    return os.path.normpath(path).replace("\\", "/").casefold().rstrip("/")


@functools.cache
def _roots(configured: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """The runtime roots (the configured one - `configured`, else `runtime` in the checkout - and
    the checkout's own), each as given, as it really is and by its short name; and the copies'
    folder in each (`copies.FOLDER`, the agents' own: not KOLONİ's data)."""
    given = [Path(configured) if configured else REPO_ROOT / "runtime", REPO_ROOT / "runtime"]
    spelt = {
        _plain(form)
        for one in given
        for real in (str(Path(os.path.abspath(one))), os.path.realpath(one))
        for form in (real, _short(real))
    }
    return tuple(sorted(spelt)), tuple(f"{one}/copies" for one in sorted(spelt))


def _under(path: str, places: tuple[str, ...]) -> bool:
    return any(path == place or path.startswith(place + "/") for place in places)


def reaches(line: str, root: Path | None = None, runtime: Path | None = None) -> bool:
    """Whether a line (`with_cwd`'s: its folder's `cd` first) names KOLONİ's own data folder (this
    app's `runtime`, else as KOLONI_RUNTIME_ROOT says; and the checkout's own): the database's name
    or KOLONİ's variable anywhere in it; a runtime root's spelling anywhere in it, the agents'
    copies there taken off first; or a word that, joined to where its part works (`root` and each
    plain `cd` before it), lands in one - not in its copies."""
    configured = str(runtime) if runtime else os.environ.get("KOLONI_RUNTIME_ROOT", "")
    roots, copies = _roots(configured)
    if _NAMES.search(line):
        return True
    text = line.replace("\\", "/").casefold()
    for copy in copies:
        text = text.replace(copy + "/", " ")
    if any(re.search(re.escape(one) + _END, text) for one in roots):
        return True
    here = os.path.abspath(root) if root is not None else None
    for part in _PARTS.split(line):
        for word in _WORD.findall(part):
            spelt = _HOME.sub(lambda _found: str(Path(home_of("~"))), home_of(word))
            if here is None and not os.path.isabs(spelt):
                continue
            landed = _plain(os.path.join(here or "", spelt))
            if _under(landed, roots) and not _under(landed, copies):
                return True
        if here is not None and (moved := _CD.match(part)):
            here = os.path.join(here, home_of(moved[1]))
    return False
