"""Which git lines only read (`commands.only_reads`), beside `app.shell.commands`, which is at its
size limit: the commands, and what a shell reads in their words that is inert. Each runs unasked
at the folder's root (`risk_judge.git_below`), whatever git tracks there."""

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
        "grep",
    }
)
# What none of them is ever told: a file written (`--output`), a program run (an external diff, a
# textconv), a file outside git read as one (`git diff --no-index`), or its manual (`--help`: on
# Windows git opens it in the browser) - by any part of the name git takes for it (`_never`).
NEVER = ("--output", "--ext-diff", "--textconv", "--no-index", "--help")


def _never(word: str, nevers: tuple[str, ...]) -> bool:
    """Whether a word is one of `nevers`, with a value or not, or a part of one's name git takes
    for it (review of 3bfe0828, real git: `--no-ind`, `--textc` were taken as `--no-index`,
    `--textconv`) - but `--text` (`-a`), an option of its own by its exact name. A longer name is
    refused for `NEVER`'s alone (`--output-indicator-new`, `--help-all`): grep's `--file` is no part
    of `--files-with-matches`. sh's `\\--x` is `--x`: read without a leading backslash."""
    name = word.lstrip("\\").split("=", 1)[0]
    return name.startswith(NEVER) or (
        len(name) > 2 and name != "--text" and any(never.startswith(name) for never in nevers)
    )


# The options of `git ls-files` an agent's own look takes: which files, and how they are listed.
LISTS = frozenset(
    {"--others", "--exclude-standard", "--cached", "--modified", "--deleted", "-z"}
    | {"--eol", "--stage", "-s"}
)
# A git a script starts by a whole list of its words, a call's first argument on one line
# (`run(["git", "show", "a1b2:x.py"], ...)`): no shell reads them again. None is one of a sum of
# lists, one kept under a name, or one over several lines (a `'git'` alone on one is read already).
_LISTED = re.compile(
    r"""\([ \t]*\[[ \t]*(['"])git\1"""
    r"""((?:[ \t]*,[ \t]*(?:'[^'"\\\n]*'|"[^'"\\\n]*"))+)[ \t]*,?[ \t]*\](?=[ \t]*[,)])"""
)


def listed(line: str) -> list[list[str]]:
    """The words of each git a script on the line starts so, where it only looks (`LOOKS`): what
    folder the script starts it in is not read, so no other is one."""
    found = [["git", *re.findall(r"['\"]([^'\"]*)['\"]", one[2])] for one in _LISTED.finditer(line)]
    return [words for words in found if words[1] in LOOKS]


# F645 (live: `git diff --word-diff=plain -- docs/guide.md` in a Coder's own branch was the shared
# git card): the options of `git diff`, `log` and `show` that only change how the diff or the
# history is SHOWN, or which commits - none takes a path, a program or a file (`commands._own_git`,
# taken whole as written: a part of a name, `--outp`, is no option of these). Off them: --output,
# --ext-diff, --textconv, -O<orderfile>, --no-index, --word-diff-regex= and -G / -S (a value of
# their own, needed by no reader yet), the prefixes.
SHOWS = frozenset(
    {"--stat", "--numstat", "--shortstat", "--summary", "--compact-summary", "-p", "--patch"}
    | {"--name-only", "--name-status", "--no-color", "--color=never", "--color-words"}
    | {f"--word-diff{how}" for how in ("", "=plain", "=porcelain", "=color", "=none")}
    | {"--no-renames", "-M", "--find-renames", "-w", "--ignore-all-space", "-b"}
    | {"--ignore-space-change", "--ignore-blank-lines", "--function-context", "-W", "--minimal"}
    | {"--patience", "--histogram", "--no-prefix", "--oneline", "--decorate", "--no-merges"}
    | {"--first-parent", "--reverse"}
)
# ...and those whose value is a number or letters, written whole.
SHOWS_VALUED = re.compile(
    r"-U\d{1,4}|--unified=\d{1,4}|--stat=\d{1,4}(?:,\d{1,4}){0,2}|-M\d{1,3}%?"
    r"|--find-renames=\d{1,3}%?|--diff-filter=[ACDMRTUXBacdmrtuxb*]{1,16}|--max-count=\d{1,6}"
    r"|-n\d{1,6}"
)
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
    (`-C`, `--git-dir`) -, a listing `git branch`, a `git grep` of what git tracks (`_greps`) or
    a bare `git remote` (its names), with nothing of `NEVER` and no lone `-h` (help)."""
    if (
        not rest
        or [word.lstrip("\\") for word in rest[1:]] == ["-h"]
        or any(_never(word, NEVER) for word in rest)
    ):
        return False
    command, args = rest[0], rest[1:]
    if command == "branch":
        return _lists_branches(args)
    if command == "grep":
        return _greps(args)
    if command == "remote":  # (its names alone: `-v` and `get-url` print a URL, which may hold a
        return not args  # token - .git/config's -, and `show` asks the remote, off this machine)
    return command in LOOKS


# G48 (live: a Reviewer's `git grep -n x koloni/coder-a368e5 -- app tests` was refused): `git grep`
# reads what git tracks, or a tree-ish's files. Never its options that run a program (`-O`,
# `--open-files-in-pager`: a pager), read what git does not track (`--untracked`,
# `--no-exclude-standard`: an ignored `.env` too; `--no-index`, `NEVER`), another repository
# (`--recurse-submodules`), or patterns from a file (`-f`, `--file`) - by any prefix git takes of
# them (`--open`, `--untr`).
GREP_NEVER = (
    "--open-files-in-pager",
    "--untracked",
    "--no-exclude-standard",
    "--recurse-submodules",
    "--file",
    *NEVER,
)


def _greps(args: list[str]) -> bool:
    """Whether `git grep`'s words only read what git tracks (`GREP_NEVER`): its other options,
    patterns, a tree-ish and paths. EVERY word that starts as an option does before the `--` that
    ends them is read as one - never skipped as an option's value (review of 3bfe0828, real git:
    in `-eA -Ocat` the `A` is `-e`'s pattern, stuck, and `-Ocat` ran its pager), so a pattern
    that starts as `-O` or `-f` does is refused too; a short cluster holding `O` or `f` is. A `--`
    right after an option word may be that option's value (`-e --`): the options go on past it.
    sh's `\\-O` is `-O`: read without a leading backslash."""
    after_option = False
    for raw in args:
        word = raw.lstrip("\\")
        if word == "--" and not after_option:
            return True  # (pathspecs from here: `only_reads` reads them as paths)
        after_option = word.startswith("-") and word != "-"
        if not after_option:
            continue
        if word.startswith("--"):
            if _never(word, GREP_NEVER):
                return False
        elif set(word[1:]) & set("Of"):
            return False
    return True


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


def cleans(sub: str | None, words: list[str]) -> bool:
    """Whether a git line's subcommand (`sub`) is a clean that deletes - no dry run (`dry_run`)."""
    return sub == "clean" and not dry_run(words)


def dry_run(words: list[str]) -> bool:
    """Whether a `git clean`'s words make it a dry run (`-n`, `--dry-run`): it deletes nothing. An
    exclude's pattern is none (`-e -n`, `-xe n`: the pattern "-n", "n"), nor git's own option
    before the subcommand (`git -C -n clean`: a folder "-n") - its words from the first `clean`."""
    args, at = words[words.index("clean") + 1 :] if "clean" in words else [], 0
    if any(one.startswith("--no-") for one in args):
        return False  # (`--no-dry-run` takes back a `-n`: read none of them as a dry run)
    while at < len(args) and args[at] != "--":
        one = args[at]
        if one == "--dry-run":
            return True
        if re.fullmatch(r"-[a-zA-Z]+", one):
            if "n" in one[1:].partition("e")[0]:  # (after an `e`, the rest is its pattern)
                return True
            at += one.endswith("e")  # (its pattern the next word)
        at += one == "--exclude"
        at += 1
    return False
