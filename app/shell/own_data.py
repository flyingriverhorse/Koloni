"""KOLONİ's own data - the folders of its runtime root that hold the database and the keys - as a
command line may reach it (A1 of the s3a fix round, a code limit the main session added on the
owner's behalf: `command_facts.KOLONI_DATA`).

`data/` holds the database (`koloni.db`, its -wal / -shm and its backups): the judge's switch, read
at each command, the rules and messages the judge reads as the user's words, the allow rules, the
providers' API keys and the whole record. One line that runs unjudged there switches the judge off
for good, and nothing shows it; a read hands the keys to a model's provider. Beside it the CLIs'
sign-ins (`cli-homes/`), agy's homes with the keys to KOLONİ's doors (`agy-home/`), and a restore's
copies of `data/` (`restore*`, `before-restore/`: one staged there is applied at the next start).
So no command line reaches those - a read neither -, however a path is spelt: as configured or as
it really is, an 8.3 short name, `..` from where the line works, `~` or a home variable, KOLONİ's
own variable (its environment is the line's), a link the line goes through (`command_facts
.limit_at`). The rest of the runtime root is no such place (a project, a working copy, a log
there), nor is the database's bare name in a line (`grep -r koloni.db app/`), nor the variable's
name alone (`echo $KOLONI_RUNTIME_ROOT`). Where a line cannot be read - an interpreter's inline
code, a word built from a variable - the database's file name is enough.
The file tools fence the whole runtime root already (`workspace.never`, OWN_RECORD).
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

# The folders of a runtime root that hold the database and the keys (`docs/reference/folders.md`).
_HELD = re.compile(r"(?i)^(?:data|cli-homes|agy-home|before-restore|restore(?:[.-][\w.-]*)?)$")
# The database's file name - read only where a line cannot be (`CODE`, a word built as it runs).
_DB = re.compile(r"(?i)koloni\.db")
# KOLONİ's own variable for its runtime root, each shell's spelling.
_VARIABLE = re.compile(
    r"(?i)\$\{koloni_runtime_root\}|\$env:koloni_runtime_root|%koloni_runtime_root%"
    r"|\$koloni_runtime_root(?!\w)"
)
# The code an interpreter is handed on the line - quoted, or a PowerShell here-string (`@'…'@`).
CODE = re.compile(
    r"""(?is)(?:^|(?<=[\s;&|(]))(?:\S*[\\/])?(?:python|py|node|deno|bun|ruby|perl|php)[\d.]*w?"""
    r"""(?:\.exe)?\s+(?:-\w+\s+)*?(?:-c|-e|-p|-r|--eval|--print)\s+"""
    r"""(@'.*?\n'@|@".*?\n"@|"[^"]*"|'[^']*')"""
)
# What ends a path in a line (a word's own letters go on: `data2` is another folder).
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
def _roots(configured: str) -> tuple[str, ...]:
    """The runtime roots (the configured one - `configured`, else `runtime` in the checkout - and
    the checkout's own), each as given, as it really is and by its short name."""
    given = [Path(configured) if configured else REPO_ROOT / "runtime", REPO_ROOT / "runtime"]
    return tuple(
        sorted(
            {
                _plain(form)
                for one in given
                for real in (str(Path(os.path.abspath(one))), os.path.realpath(one))
                for form in (real, _short(real))
            }
        )
    )


def held(path: str, runtime: Path | None = None) -> bool:
    """Whether an absolute path is in, or is, one of the folders of a runtime root that hold the
    database and the keys (`_HELD`) - by its words, nothing looked up."""
    configured = str(runtime) if runtime else os.environ.get("KOLONI_RUNTIME_ROOT", "")
    landed = _plain(path)
    for root in _roots(configured):
        if landed.startswith(root + "/") and _HELD.match(landed[len(root) + 1 :].split("/")[0]):
            return True
    return False


def reaches(line: str, root: Path | None = None, runtime: Path | None = None) -> bool:
    """Whether a line (`with_cwd`'s: its folder's `cd` first) reaches KOLONİ's own data (`held`, of
    this app's `runtime`, else as KOLONI_RUNTIME_ROOT says; and the checkout's own): such a
    folder's path anywhere in its text; a word that, its KOLONİ variable and home read and joined
    to where its part works (`root` and each plain `cd` before it), lands in one; or the
    database's name in an interpreter's inline code or in a word built from a variable."""
    configured = str(runtime) if runtime else os.environ.get("KOLONI_RUNTIME_ROOT", "")
    roots = _roots(configured)
    if any(_DB.search(found[1]) for found in CODE.finditer(line)):
        return True
    text = line.replace("\\", "/").casefold()
    for top in roots:
        for found in re.finditer(re.escape(top) + r"/([\w.-]+)" + _END, text):
            if _HELD.match(found[1]):
                return True
    own = configured or str(REPO_ROOT / "runtime")
    here = os.path.abspath(root) if root is not None else None
    for part in _PARTS.split(line):
        for word in _WORD.findall(part):
            spelt = _HOME.sub(lambda _found: str(Path(home_of("~"))), home_of(word))
            spelt = _VARIABLE.sub(lambda _found: own.replace("\\", "/"), spelt)
            if _DB.search(spelt) and re.search(r"[$%]", spelt):
                return True  # (a word built as it runs, naming the database)
            if here is None and not os.path.isabs(spelt):
                continue
            if held(os.path.join(here or "", spelt), runtime):
                return True
        if here is not None and (moved := _CD.match(part)):
            here = os.path.join(here, home_of(moved[1]))
    return False
