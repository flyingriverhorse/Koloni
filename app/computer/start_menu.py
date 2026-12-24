"""Windows' Start menu: what the user calls their programs, and the id each is opened by."""

import contextlib
import importlib
import os
import re
from collections.abc import Callable
from typing import Any

APPS = "shell:AppsFolder"  # the Start menu's list
# Why Windows did not open something, by its code.
NOT_OPENED = {
    2: "Windows could not find it",
    3: "Windows could not find it",
    5: "access is denied",
    1155: "no program is set to open it",
    1223: "the user said no to Windows' own question",
}
# Languages' own programs, in the Start menu too: what they show is the project's (`python app.py`).
# shortcut: one not named here counts as the user's once it is there; add it when seen.
RUNTIMES = re.compile(r"(?:pythonw?|node|electron|javaw?|dotnet|rubyw?)[\d.]*\.exe")


def _entries(says: Callable[[Any], Any]) -> list[Any]:
    """What each entry of the Start menu says (188 in under 1 s); one that fails is left out. Raises
    where it cannot be read at all: no comtypes, or COM's own refusals."""
    found = []
    client: Any = importlib.import_module("comtypes.client")
    shell = client.CreateObject("Shell.Application", dynamic=True)
    for one in shell.NameSpace(APPS).Items():
        with contextlib.suppress(Exception):
            found.append(says(one))
    return found


def names() -> list[tuple[str, str]]:
    """The names of the Start menu, each with the id it is opened by; none where it cannot be read:
    a program is opened without it."""
    with contextlib.suppress(Exception):
        return _entries(lambda one: (one.Name.strip(), one.Path))
    return []


def files() -> list[str]:
    """The files its entries start; "" for a Store app's. Raises as `_entries` does."""
    return _entries(lambda one: one.ExtendedProperty("System.Link.TargetParsingPath") or "")


def spelt(path: str, real: Callable[[str], str] = os.path.realpath) -> str:
    """A path by its full names: Windows names a program as it was started, C:\\PROGRA~1 too. One
    that cannot be resolved as it is."""
    try:
        return real(path) if path else ""
    except (OSError, ValueError):
        return path


def holds(path: str, started: list[str], real: Callable[[str], str] = str) -> bool:
    """Whether a program's file is one the Start menu has, by the files its entries start
    (`files`): that file, one of its name in a folder below it (a version's), any there where the
    entry's is an Update.exe - or a Store app's. Any, but a language's own, where the menu could not
    be read (`started` is empty): the judge is asked then. `real`: resolves an entry's folder, as
    `path` is.
    shortcut: a program its entry starts through a file of another name is missed; add how that one
    is found when it is seen."""
    path = path.casefold()
    name = path.rpartition("\\")[2]
    if RUNTIMES.fullmatch(name):
        return False
    if not started:
        return bool(name)
    for one in started:
        folder, _, its = one.rpartition("\\")
        if not folder or not name or its.casefold() not in (name, "update.exe"):
            continue
        # (with its last mark: "C:" alone is the folder this process is in)
        if path.startswith(real(f"{folder}\\").casefold().rstrip("\\") + "\\"):
            return True
    return "\\windowsapps\\" in path


def found(
    program: str, every: Callable[[], list[tuple[str, str]]] | None = None
) -> tuple[list[str], list[str]]:
    """The ids of what the Start menu has under this name, the one it is opened by first; the other
    names there that hold it. `every`: another list than the Start menu's (a Mac's apps)."""
    word = program.casefold().removesuffix(".exe")
    if not word or any(one in program for one in "\\/:"):  # (a path, an address)
        return [], []
    listed = (every or names)()
    exact = [app for name, app in listed if name.casefold() == program.casefold()]
    others = {name for name, app in listed if word in name.casefold() and app not in exact}
    return exact, sorted(others)
