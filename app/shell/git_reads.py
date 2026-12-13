"""Which git lines only read (`commands.only_reads`), beside `app.shell.commands`, which is at its
size limit: the commands, and what a shell reads in their words that is inert. Each runs unasked
only where `commands.reads_here` lets git read (no secret git tracks or history holds)."""

import re

# git's commands that only read what they print (blame and show print content too).
LOOKS = frozenset(
    {
        "status",
        "diff",
        "log",
        "show",
        "for-each-ref",
        "rev-parse",
        "merge-base",
        "blame",
        "ls-files",
    }
)
# What none of them is ever told: a file written (`--output`), a program run (an external diff, a
# textconv), or a file outside git read as one (`git diff --no-index`).
NEVER = ("--output", "--ext-diff", "--textconv", "--no-index")
# `git branch` lists with these alone; patterns follow `--list` / `-l` only (else a name is a new
# branch). Not `-d`, `-m`, `-c`, `-u`, `--set-upstream-to`, `--edit-description`, `-f`, `-t`.
BRANCH_LISTS = frozenset(
    {"--list", "-l", "-a", "--all", "-r", "--remotes", "-v", "-vv", "--verbose", "--show-current"}
    | {"--no-color", "--color", "--column", "--no-column", "-i", "--ignore-case", "--omit-empty"}
)
BRANCH_TAKES = frozenset({"--contains", "--no-contains", "--merged", "--no-merged", "--points-at"})
BRANCH_SET = (
    "--sort=",
    "--format=",
    "--color=",
    "--column=",
    "--abbrev=",
    *(f"{o}=" for o in BRANCH_TAKES),
)


def looks(rest: list[str]) -> bool:
    """Whether git's words (after `git`) only read: a command of `LOOKS` - no option before it
    (`-C`, `--git-dir`) -, a listing `git branch` or `git remote` (`-v`, `get-url`), with nothing of
    `NEVER`."""
    if not rest or any(word.startswith(NEVER) for word in rest):
        return False
    command, args = rest[0], rest[1:]
    if command == "branch":
        return _lists_branches(args)
    if command == "remote":  # (not `show`: it asks the remote, off this machine)
        named = [word for word in args[1:] if not word.startswith("-")]
        return all(word in ("-v", "--verbose") for word in args) or (
            args[:1] == ["get-url"]
            and len(named) <= 1
            and all(word in ("--all", "--push") for word in args[1:] if word.startswith("-"))
        )
    return command in LOOKS


def _lists_branches(args: list[str]) -> bool:
    """Whether `git branch`'s words only list: its listing options, a value after one that takes
    one, and patterns only after `--list` / `-l`."""
    listing, value = bool({"--list", "-l"} & set(args)), False
    for word in args:
        if value:
            value = False
        elif word in BRANCH_TAKES:
            value = True
        elif not (
            word in BRANCH_LISTS or word.startswith(BRANCH_SET) or listing and word[:1] != "-"
        ):
            return False
    return True


# `~N` / `^N` after a ref's own character (`HEAD~1`, `main^2`, `HEAD^`): no shell KOLONİ runs
# reads them there - sh expands `~` only at a word's start or after `=` / `:` (both left out here),
# and leaves `^` alone (no history expansion in `sh -c`); PowerShell leaves both alone in an
# argument. shortcut: cmd.exe - only where PATH's git is a `.cmd` shim - drops a `^` and keeps the
# digit after it (`HEAD^2` is `HEAD2`): another ref read, no command; refuse `^` if a shim is met.
_REF_STEP = re.compile(r"(?<=[A-Za-z0-9_./-])[~^]+[0-9]*")
# A format's value (`--format=%H %s`, `--pretty="format:%h %s"`): its `%x`, a letter after it,
# reads as itself in sh and PowerShell, and in cmd.exe too while no two `%` form a name (`%PATH%`,
# `%H%n`): such a value is left as it is, and refused.
_FORMAT = re.compile(r"""(--(?:format|pretty)=)("[^"]*"|'[^']*'|[^\s"']*)""")
_PAIR = re.compile(r"%[^%\s]*%")


def inert(command: str) -> str:
    """A git line with what is inert in it to every shell KOLONİ uses taken out (`_REF_STEP`, a
    format's `%x`), for `commands.is_plain`; any other line as it is."""
    if command.split()[:1] != ["git"]:
        return command

    def plain(found: re.Match) -> str:
        value = found.group(2)
        return (
            found.group(0)
            if _PAIR.search(value)
            else found.group(1) + re.sub(r"%(?=[A-Za-z])", "", value)
        )

    return _REF_STEP.sub("", _FORMAT.sub(plain, command))
