"""A working copy's line that starts the project's own venv Python by its full path, read as the
copy's own: with the project's dependency folders linked in, the copy's `.venv` is the project's
(`commands._copy_reason`). It sits beside `app.shell.commands`, which is at its size limit."""

import functools
import os
import re
import sys

# Either slash on Windows; on Linux and macOS a backslash is part of a name.
_SEP = r"[\\/]" if os.name == "nt" else "/"
_FLAGS = re.IGNORECASE if sys.platform in ("win32", "darwin") else 0  # (as their disks)
# A part's end (`; & | && ||`, never a redirect's `>&`, `>|`, `<&`): what may come before a
# program a part starts - or after it PowerShell's call operator or a dot-source (`& `, `. `),
# never a bracket, nor a line break: a line below the first may be a here-document's or a list's
# data (`_starts`).
_PART_SEP = ";|&"
# ...or what sets a variable to it, alone in its part: `$py = "<path>"`, `py=<path>`.
_ASSIGNED = re.compile(r"[ \t]*(?:\$(\w+)[ \t]*=[ \t]*|([A-Za-z_]\w*)=)")
_PART_ENDS = re.compile(r"[ \t]*(?:;|&&|\|\||\Z)")
# What may set a variable another way: POSIX shells' (PowerShell's: `commands._SETS_VARIABLES`),
# and a script dot-sourced into the line's own scope.
_SETS = re.compile(
    r"(?<![\w-])(?:read|export|declare|typeset|local|readonly|eval|unset|source|mapfile"
    r"|readarray|let|getopts|printf|IFS)(?![\w-])|(?:^|[;\r\n|&])[ \t]*\.[ \t]"
)
# A use of the variable that only starts it: nothing glued after it, no assignment.
_ENDS_USE = re.compile(r"(?![ \t]*[-+*/%?]*=)(?:[ \t\r\n;&|)]|$)")
# "The previous word" - bash's `$_` (the last command's last word), `$$`, `$^`, a history
# expansion (`!!`, `!$`, `!-2`, `!:1`, `!x`) - and PowerShell's `$_`, `$^`.
_PREVIOUS = re.compile(r"\$[_$^](?!\w)|![!$:\w-]")
# A quote, PowerShell's curly ones too, or an escape: before the path, a space may join words.
_QUOTES = re.compile(r"['\"`‘-‟]")


@functools.cache
def _found(project: str, names: str) -> re.Pattern:
    """The project's own venv's Python by its full path, a whole word or quoted whole (1: the
    quote, 2: the path from the venv on) - built once for each project."""
    root = _SEP.join(map(re.escape, re.split(_SEP, project.rstrip("\\/"))))
    return re.compile(
        rf"(['\"]?){root}{_SEP}(\.?venv{_SEP}(?:Scripts|bin){_SEP}(?:{names}))\1"
        r"(?=[ \t\r\n;&|)]|$)",
        _FLAGS,
    )


def _starts(command: str, at: int) -> bool:
    """Whether what stands at `at` is a program its part starts: after the line's start or a
    part's end, maybe past `& ` or `. ` (by the end of the text before it alone) - never in a
    bracket still open before it, where `;` is a list's (`for %i in (x;<path>)`, `@(1; <path>)`)."""
    if command.count("(", 0, at) > command.count(")", 0, at):
        return False
    head = at
    while head and command[head - 1] in " \t":
        head -= 1
    if head and command[head - 1] in "&." and head < at:
        call = head - 1
        while call and command[call - 1] in " \t":
            call -= 1
        if not call or _ends_part(command, call - 1):
            return True
    return not head or _ends_part(command, head - 1)


def _ends_part(command: str, at: int) -> bool:
    """Whether the character at `at` ends a part (`_PART_SEP`): not a redirect's `&` or `|`
    (`>& x`, `2>& x`, `>| x`, `<& x`), which a `>` or `<` stands right before."""
    return command[at] in _PART_SEP and not (command[at] in "&|" and at and command[at - 1] in "<>")


def as_the_copys(command: str, project: str) -> str:
    """`command` with the project's own venv's Python by its full path - as
    `risk_judge.own_python` takes it: the root's `.venv` or `venv`, `Scripts` or `bin`, a name of
    `_VENV_PYTHON`'s - written as the copy's (`.venv\\Scripts\\python.exe`), only on the
    command's first line where a part starts it (`_starts`), or sets a variable to it that the
    line only starts (`_set_to_start`), with no quote before it in the line (in one a space joins
    words), and none in a line that holds `<<` (a here-document). Anywhere else - a value, a
    target, a path built on it - it is the project's path, and names the project; so it does by
    its resolved path or Git Bash's `/c/...`.
    None either in a line that names "the previous word" (`$_`, `$$`, `$^`, `!!`, `!$`): there
    the started path may come back as a value.
    shortcut: by the copy's links as a whole - a `.venv` the project made after the copy, so not
    linked into it, is read as the copy's all the same; what the line does is read as ever.
    shortcut: a path worked out at run time (from the line's own text, or from the copy's link:
    `(Get-Item .venv).Target`) is not seen, as before this change: `NAMES_PROJECT` reads the path
    written out; close it where `_copy_reason` learns to read built targets."""
    from app.judge.risk_judge import _VENV_PYTHON  # (it imports `app.shell.commands`)

    if "<<" in command or _PREVIOUS.search(command):  # (a here-document's data; a word again)
        return command
    quote = _QUOTES.search(command)
    first = quote.start() if quote else len(command)

    def read(one: re.Match) -> str:
        at = one.start()
        if at > first or command.count("(", 0, at) > command.count(")", 0, at):
            return one[0]
        if _starts(command, one.start()):
            return one[1] + one[2] + one[1]
        part = command.rfind(";", 0, one.start()) + 1
        assigned = _ASSIGNED.fullmatch(command, part, one.start())
        if assigned and _set_to_start(command, assigned, one.end()):
            return one[1] + one[2] + one[1]
        return one[0]

    return _found(project, _VENV_PYTHON.pattern).sub(read, command)


def _set_to_start(command: str, assigned: re.Match, end: int) -> bool:
    """Whether a variable set to the interpreter (`assigned`, the value ending at `end`) is set
    alone in its part and only there, and the line names it only to start it (`& $py ...`,
    `"$p" x` at a part's start) - never `${p}`, `$p\\..`, `Split-Path $p`, `$($p)`, `$p.x`, nor
    where anything may set a variable another way (`Set-Variable`, `read`, a dot-source) - each
    use with its quotes paired before it (no escape, no curly quote)."""
    from app.shell.commands import _SETS_VARIABLES  # (it imports this module)

    name = re.escape(assigned[1] or assigned[2])
    if (
        not _PART_ENDS.match(command, end)
        or _SETS_VARIABLES.search(command)
        or _SETS.search(command)
        # (by its bare name - POSIX's own, once; another anywhere)
        or len(re.findall(rf"(?i)(?<![\w$@{{.\\/:-]){name}[ \t]*[-+*/%?]*=(?!=)", command))
        != (0 if assigned[1] else 1)
    ):
        return False
    at, quotes = 0, {"'": 0, '"': 0}
    for use in re.finditer(rf"(?i)[$@]\{{?(?:\w+:)?{name}(?!\w)", command):
        if use.start() < assigned.start():
            return False
        if use.end() <= end:
            continue  # (its own `$py =`)
        quote = command[use.start() - 1] if command[use.start() - 1] in "'\"" else ""
        begins = use.start() - len(quote)
        for mark in _QUOTES.findall(command, at, begins):
            quotes[mark] = quotes.get(mark, 0) + 1
        at = begins
        if not (
            re.fullmatch(rf"(?i)\${name}", use[0])
            and command.startswith(quote, use.end())
            and _ENDS_USE.match(command, use.end() + len(quote))
            and _starts(command, begins)
            and len(quotes) == 2  # (no escape, no curly quote)
            and quotes['"'] % 2 == 0
            and quotes["'"] % 2 == 0
        ):
            return False
    return True
