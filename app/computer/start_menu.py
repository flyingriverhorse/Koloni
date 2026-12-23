"""Windows' Start menu: what the user calls their programs, and the id each is opened by."""

import contextlib
import importlib
from typing import Any

from app.computer import base

APPS = "shell:AppsFolder"  # the Start menu's list
WHERE = "the Start menu"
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


def found(program: str) -> tuple[str, list[str]]:
    """The id of what the Start menu has under this name, "" for none; the other names there that
    hold it."""
    return base.named(program, names)
