"""Windows' Start menu: what the user calls their programs, and the id each is opened by."""

import contextlib
import importlib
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


def names() -> list[tuple[str, str]]:
    """The names of the Start menu, each with the id it is opened by (188 in under 1 s)."""
    with contextlib.suppress(Exception):  # (no comtypes, or COM's own refusals: opened without it)
        client: Any = importlib.import_module("comtypes.client")
        shell = client.CreateObject("Shell.Application", dynamic=True)
        return [(one.Name.strip(), one.Path) for one in shell.NameSpace(APPS).Items()]
    return []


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
