"""Windows' Start menu: what the user calls their programs, and the id each is opened by."""

import contextlib
import importlib
from typing import Any

APPS = "shell:AppsFolder"  # the Start menu's list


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
    word = program.casefold().removesuffix(".exe")
    if not word or any(one in program for one in "\\/:"):  # (a path, an address)
        return "", []
    listed = names()
    exact = next((app for name, app in listed if name.casefold() == program.casefold()), "")
    return exact, sorted({name for name, app in listed if word in name.casefold() and app != exact})
