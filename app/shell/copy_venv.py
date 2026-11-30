"""A working copy's line that runs the project's own venv Python by its full path, read as the
copy's own: with the project's dependency folders linked in, the copy's `.venv` is the project's
(`commands._copy_reason`). It sits beside `app.shell.commands`, which is at its size limit."""

import os
import re
import sys

# Either slash on Windows; on Linux and macOS a backslash is part of a name.
_SEP = r"[\\/]" if os.name == "nt" else "/"
_FLAGS = re.IGNORECASE if sys.platform in ("win32", "darwin") else 0  # (as their disks)


def as_the_copys(command: str, project: str) -> str:
    """`command` with the project's own venv's Python by its full path - as
    `risk_judge.own_python` takes it: the root's `.venv` or `venv`, `Scripts` or `bin`, a name of
    `_VENV_PYTHON`'s - written as the copy's (`.venv\\Scripts\\python.exe`): where it starts a word
    (the line's start, a shell's own space, `; & | ( = < >`) and ends one (a space, `; & | )`, the
    line's end), or is quoted whole, and no quote stands before it in the line (in one a space
    joins words: the path would go on). By the project's path as given - not resolved, nor Git
    Bash's `/c/...`: those still name the project.
    shortcut: by the copy's links as a whole - a `.venv` the project made after the copy, so not
    linked into it, is read as the copy's all the same; what the line does is read as ever."""
    from app.judge.risk_judge import _VENV_PYTHON  # (it imports `app.shell.commands`)

    root = _SEP.join(map(re.escape, re.split(_SEP, project.rstrip("\\/"))))
    found = re.compile(
        rf"(?:^|(?<=[ \t\r\n;&|(=<>]))(['\"]?){root}{_SEP}"
        rf"(\.?venv{_SEP}(?:Scripts|bin){_SEP}(?:{_VENV_PYTHON.pattern}))\1(?=[ \t\r\n;&|)]|$)",
        _FLAGS,
    )
    quote = re.search("['\"`]", command)
    first = quote.start() if quote else len(command)
    return found.sub(
        lambda one: one[1] + one[2] + one[1] if one.start() <= first else one[0], command
    )
