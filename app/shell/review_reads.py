"""What a Reviewer may run beside a plain read (`commands.reads_here`) - seen live (k-kayit-3): the
Coder's `rg -n -C 8 "…" app/index.html` and `git show koloni/x:f | Select-Object -First 175` ran,
the Reviewer's same lines were refused. An rg search of named files, and a read piped into stages
that only pick from its text. Every later stage is judged by one rule (`_picks`), and a line as
each shell KOLONİ hands it to reads it (sh, PowerShell): where they may read it otherwise - a
quote, a program by its path - it is refused; a refused line costs the Reviewer one round, an
admitted bad one runs with no card. The secret shield is every agent's: a secret's name in the
line, or a search whose reach holds a secret file, is refused after this
(`ReviewMixin._asked_anyway`: `names_secret`, `search_reason`)."""

import json
import re
from collections.abc import Callable
from pathlib import Path

from app.shell import commands, git_reads
from app.shell.read_edges import SINKS

# rg's options that only shape its match: flags (a cluster of them), a count given with them, and
# those that take the next word (a count, a type). Any other is refused - `-e`/`-f` give the
# pattern (the first other word is a path then), `-z`/`--pre` run a program. `--hidden`,
# `--no-ignore` and `-u` change only what a folder's walk reaches: the paths are named files here.
_RG_FLAG = re.compile(
    r"-[niSsFwlcvxoHNIua]+|-[ABCm]\d+|--(?:context|after-context|before-context|max-count)=\d+"
    r"|--(?:no-heading|heading|line-number|ignore-case|smart-case|fixed-strings|word-regexp)"
    r"|--(?:invert-match|only-matching|count|files-with-matches|no-filename|with-filename)"
    r"|--(?:text|hidden|no-ignore)"
)
# Why a Reviewer's rg search is refused, by the word it does not take (`rg_refused`; G47, live:
# the refusal named no part, and the Reviewer gave up its search).
# ({word}: the model's own, quoted and cut - `_said` -, so it never reads as KOLONİ's words.)
RG_REFUSED = "{command} is not available: a Reviewer's rg does not take {why}"
RG_OPTION = (
    "{word}: only options that shape its match or what it prints are taken (-n, -i, -l, -C 3, "
    "--fixed-strings, --hidden, --text …)"
)
RG_FOLDER = (
    "{word}, a folder: a search of a folder can reach .git, whose config may hold a remote's "
    "token - name the files to search, or use the search tool"
)
RG_NOT_FILE = (
    "{word}: it is no file of the folder (spelt plain, with no `..` nor `\\`, not in .git)"
)
# ...one out of the project, by how it is written: never looked at, so nothing of it is told.
RG_OUTSIDE = "{word}: it is not a file of this project"
RG_NO_FILE = "a search with no file named: name the files to search, or use the search tool"
# What of the model's word a reason quotes.
SAID_MOST = 120
_RG_VALUED = re.compile(r"-[ABCmt]|--(?:context|after-context|before-context|max-count|type)")
# A content filter: handed a lister's file objects, Select-String opens each (`ls | sls url`
# printed `.git\config`'s token) - so only after a first stage that hands text lines (`_TEXT`).
_CONTENT = frozenset({"select-string", "sls", "grep", "egrep", "fgrep", "findstr"})
# What hands a pipe text lines: a file's content, a search's or git's output (not a lister's).
_TEXT = frozenset(
    {"cat", "type", "get-content", "gc", "head", "tail", "strings", "wc", "rg", "ripgrep", "git"}
    | {"grep", "egrep", "fgrep", "findstr"}
)
# Select-String's options that only shape its match of the pipe's text (never `-Path`).
_SLS_OPTIONS = frozenset(
    {"-pattern", "-simplematch", "-casesensitive", "-notmatch", "-allmatches", "-context"}
    | {"-quiet", "-list", "-raw"}
)
# A quoted piece of a word, as both shells pair its quotes.
_QUOTED = re.compile(r"'[^']*'|\"[^\"]*\"")
# findstr's options that only shape its match (never /S, /G:, /F:, /D:, which reach files).
_FINDSTR = re.compile(r"(?i)/[inr]|/c:.+")


def reviewer_reads(command: str, root: Path, cwd: str = ".") -> bool:
    """Whether a Reviewer's command only reads: a plain read (`reads_here`) or a search of named
    files (`_search`), alone or piped into stages that only pick from its text (`_picks`) - each
    stage's program a plain name, no word of a piped one naming `.git` (`_odd`). Blocking: it
    follows the paths named, as `reads_here` does."""
    stages = _stages(command)
    if not stages or any(_odd(stage, len(stages) > 1) or _network(stage) for stage in stages):
        return False
    first, *rest = stages
    if not (
        commands.reads_here(first, root, cwd == ".", cwd)
        or _search(first, root, cwd)
        or _git_grep(first, root, cwd)
    ):
        return False
    words = commands._words(first)
    text = words[0].casefold() in _TEXT and not {"ls-files", "ls-tree"} & set(words)
    return all(_picks(stage, root, cwd, text) for stage in rest)


def _stages(command: str) -> list[str] | None:
    """A line's stages, split at each `|` outside quotes; None where it is more than one pipeline
    or redirects (`;`, `&`, a line break, `<`, `>` outside quotes), has an empty stage, or may be
    read otherwise by sh and PowerShell: any character but a printable ASCII one (PowerShell's
    curly quotes; a tab, a line break, 0x1C - Python splits at it, PowerShell does not), `$`, a
    backtick,
    a backslash before a quote, a `|`, a space or the end (sh's `\\"` is no quote, `x\\|` one
    word), a quote not paired or one a word goes on past (PowerShell's `"url"src` is two words,
    sh's one; `"a""b"` is its `a"b`) - or, piped, a `;`, `&` or `|` inside quotes."""
    if re.search(r"[^\x20-\x7e]|[$`]|\\(?=['\"| ]|$)", command) or re.search(
        rf"(?:{_QUOTED.pattern})[^ |]", command
    ):
        return None
    stages, stage, quote, inside = [], "", "", False
    for char in command:
        if quote:
            quote = "" if char == quote else quote
            inside |= bool(quote) and char in ";&|"
        elif char in "'\"":
            quote = char
        elif char in ";&<>":
            return None
        elif char == "|":
            stages, stage = [*stages, stage.strip()], ""
            continue
        stage += char
    stages.append(stage.strip())
    return None if quote or not all(stages) or inside and len(stages) > 1 else stages


def _odd(stage: str, piped: bool) -> bool:
    """Whether a stage's program is no plain name (by a path, an extension or quoted - `.\\ft`,
    `head.exe`, `"head"` - it may be a file of the folder's own) or, `piped`, a word of it names
    `.git` in a shell's spelling (a filter may open what `ls .git` lists: `.git/config` may hold a
    remote's token; alone, a listing is names, and a lone read's paths are `reads_here`'s)."""
    words = commands._joined_words(stage)
    return (
        not re.fullmatch(r"[A-Za-z][A-Za-z0-9-]*", words[0])
        or piped
        and any(
            ".git" in (piece.casefold().rstrip(". ") for piece in re.split(r"[\\/:=,]", spelt))
            for word in words
            for spelt in commands._read_spellings(word)
        )
    )


def _network(stage: str) -> bool:
    """Whether a word of a stage - in a shell's spelling, an option's value, a piece of it as
    `_named_here` splits one - names a place at another host (`//host`, `\\\\host`, `/\\host`): on
    Windows a look at it signs in there with the user's credentials, so it is refused before any
    look (review of G47)."""
    return any(
        re.match(r"[\\/]{2}", piece)
        for word in commands._joined_words(stage)
        for name in commands._names_in(word)
        for piece in (name, *re.split(r"[=:,]", name))
    )


def _search(part: str, root: Path, cwd: str) -> bool:
    """A lone rg search (`only_searches`) of named files alone (`_rg_files`) - never a folder:
    an ignore file can bring `.git` into its reach - in the folder, no secret path among them
    (`_named_here`), doing no harm (`_harm`), no wildcard sh expands (`'.g'*` is `.git`). A word
    but its pattern that leads out of the folder by how it is written (`_far`) is refused before
    any of it is looked up. Not a grep's: `grep -r` reads `.git` too (a grep of named files is
    `only_reads`')."""
    words = commands._joined_words(part)
    told = [commands._dequoted(word) for word in words[1:]]
    pattern = _rg_parsed(told)[0]
    return (
        words[0].casefold() in ("rg", "ripgrep")
        and not re.search(r"[*?\[]|(?<!\S)~", _QUOTED.sub("", part))
        and not any(_far(word) for at, word in enumerate(words[1:]) if at != pattern)
        and commands.only_searches(part)
        and not commands._harm(part)
        and commands._named_here(part, root, cwd)
        and _rg_files(told, root, root / cwd)
    )


_EXCLUDE = re.compile(r"(?<= )(['\"]?):[!^]")


def _git_grep(part: str, root: Path, cwd: str) -> bool:
    """G48 (live: a Reviewer's `git grep -n x koloni/coder-a368e5 -- app tests` was refused, as a
    search of the whole folder): a `git grep` by its bare name that reads only what git tracks, or
    a tree-ish's files (`git_reads.looks`: no pager, no untracked or ignored file, no submodule, no
    pattern file) - where git's own reads run (`commands.reads_here`'s rule: at the folder's root,
    git tracking and holding no file named as a secret), its words plain, harmless, naming no path
    out of the folder or on a secret. An exclude pathspec's short magic (`:!src`, `:^src`) is
    judged as the path it names: it reads what git tracks but that. Blocking."""
    from app.shell.git_looks import git_secret

    part = _EXCLUDE.sub(r"\1", part)
    words = commands._joined_words(part)
    rest = [commands._dequoted(word) for word in words[1:]]
    return (
        words[:2] == ["git", "grep"]
        and commands.is_plain(git_reads.inert(part))
        and not commands._harm(part)
        and git_reads.looks(rest)
        and not any(_far(word) for word in words[1:])
        and commands._named_here(part, root, cwd)
        and cwd == "."
        and not commands.looks_bare(root)
        and git_secret(root) is None
    )


def search_why(command: str, root: Path, cwd: str = ".") -> str:
    """`commands.search_reason` for a Reviewer's line: none for a `git grep` of what git tracks
    (`_git_grep`, piped on into what only picks) - an untracked secret on disk is never read by it,
    and git tracks or held none there; any other line's as it is. Blocking."""
    stages = _stages(command) or [command]
    # (its later stages as a pipe feeds them - `| sls ONE` filters the grep's lines, no folder)
    if _git_grep(stages[0], root, cwd) and not commands.searches_folder(
        " | ".join(["echo x", *stages[1:]])
    ):
        return ""
    return commands.search_reason(command, root, cwd)


def _far(word: str) -> bool:
    """Whether a word - in a shell's spelling, an option's value, a piece of it - leads out of the
    folder by how it is written (`commands._outside`: a root, a drive, home, `..` past it)."""
    return any(
        commands._outside(piece)
        for name in commands._names_in(word)
        for piece in (name, *re.split(r"[=:,]", name))
    )


def _said(word: str) -> str:
    """The model's word as a reason quotes it: in quotes, cut at SAID_MOST characters."""
    return json.dumps(word[:SAID_MOST], ensure_ascii=False)


def rg_refused(command: str, root: Path, cwd: str = ".") -> str:
    """For a lone rg line, the first word of it `_rg_files` does not take and why (`RG_OPTION`,
    `RG_FOLDER`, …) - "" where it takes them all, or for any other line: then `reviewer_reads`
    refused it for something else, said as before. Blocking."""
    stages = _stages(command)
    words = commands._joined_words(stages[0]) if stages and len(stages) == 1 else [""]
    if words[0].casefold() not in ("rg", "ripgrep"):
        return ""
    return _rg_said([commands._dequoted(word) for word in words[1:]], root, root / cwd)


def _rg_files(words: list[str], root: Path, here: Path) -> bool:
    """Whether rg's words (as the shell hands them on) are its options that only shape its match
    (`_RG_FLAG`, `_RG_VALUED` with its value), its pattern - the first other word, never looked
    up: `rg tests a.py` searches a.py - and one path at least, each a file (`_a_file`)."""
    return not _rg_said(words, root, here)


def _rg_said(words: list[str], root: Path, here: Path) -> str:
    """`_rg_files`' verdict: why its words are not such a search, by the first word it does not
    take; "" where they are. A path out of the folder by how it is written, or spelt otherwise
    than plain, is never looked at: whether it is a folder is said only of one in the project."""
    _pattern, paths, why = _rg_parsed(words)
    if why or not paths:
        return why or RG_NO_FILE
    for path in (words[at] for at in paths):
        if _far(path):
            return RG_OUTSIDE.format(word=_said(path))
        if not _a_file(path, root, here):
            folder = not _odd_path(path) and _looked((here / path).is_dir)
            return (RG_FOLDER if folder else RG_NOT_FILE).format(word=_said(path))
    return ""


def _looked(look: Callable[[], bool]) -> bool:
    """A look at the disk for a word of the command: one that raises - a name too long for the
    platform (POSIX raises where Windows says False), a NUL, a device name, a loop of links - is
    no file of this project, so the command is refused as for any other, never a crash."""
    try:
        return look()
    except (OSError, ValueError, RuntimeError):
        return False


def _rg_parsed(words: list[str]) -> tuple[int | None, list[int], str]:
    """rg's words (as the shell hands them on) as rg reads them: where its pattern is, where its
    paths are, and why an option is not taken (`_RG_FLAG`, `_RG_VALUED` with its value) - ""
    where none, `RG_NO_FILE` for a value missing. Reads no disk."""
    paths: list[int] = []
    pattern, value, ended = None, False, False
    for at, word in enumerate(words):
        if value:
            value = False
        elif word == "--" and not ended:
            ended = True
        elif word.startswith("-") and not ended:
            value = bool(_RG_VALUED.fullmatch(word))
            if not value and not _RG_FLAG.fullmatch(word):
                return pattern, paths, RG_OPTION.format(word=_said(word))
        elif pattern is None:
            pattern = at
        else:
            paths.append(at)
    return pattern, paths, RG_NO_FILE if value else ""


def _odd_path(word: str) -> bool:
    """Whether a path is spelt otherwise than plain: a backslash (sh and PowerShell read one
    otherwise), a `..`, or out of the folder (`_far`)."""
    return "\\" in word or ".." in word.split("/") or _far(word)


def _a_file(word: str, root: Path, here: Path) -> bool:
    """Whether a path an rg search is handed is a file there, outside `.git` (`GIT~1` too, as it
    resolves), spelt plain (`_odd_path`) - one that is not is never looked up."""
    path = here / word
    return not _odd_path(word) and _looked(
        lambda: (
            path.is_file()
            and ".git"
            not in (p.casefold() for p in path.resolve().relative_to(root.resolve()).parts)
        )
    )


def _picks(stage: str, root: Path, cwd: str, text: bool) -> bool:
    """A later stage that only picks from the text it is handed: its program one of `_LATER`'s,
    its words what that one allows - a content filter only after a first stage that hands text
    lines (`_TEXT`) -, plain (`is_plain`: no block, variable, wildcard or redirection), doing no
    harm, naming no path out of the folder or on a secret (`_named_here`): the guards of the
    first stage's `only_reads`, one set for every stage."""
    words = commands._joined_words(stage)
    program = words[0].casefold()
    allows = _LATER.get(program)
    # (findstr's words name no file - `_findstr` -, and its `/C` is a drive's `C:\C` to a path)
    named = program if program == "findstr" else stage
    return (
        allows is not None
        and (text or program not in _CONTENT)
        and commands.is_plain(stage)
        and not commands._harm(stage)
        and commands._named_here(named, root, cwd)
        and allows(stage, [commands._dequoted(word) for word in words[1:]])
    )


def _pattern_only(_stage: str, rest: list[str]) -> bool:
    """Whether Select-String's words give it a pattern and `_SLS_OPTIONS` alone - no file: one
    word that is no option's value at most (a second is its `-Path`), none beside `-Pattern`."""
    plain, value = 0, False
    for word in rest:
        low = word.casefold()
        if value:
            value = False
        elif low.startswith("-"):
            if low not in _SLS_OPTIONS:
                return False
            value = low in ("-pattern", "-context")
            plain += low == "-pattern"
        else:
            plain += 1
    return plain <= 1 and not value


def _findstr(_stage: str, rest: list[str]) -> bool:
    """Whether findstr's words are `_FINDSTR`'s options and its one string - none but `/C:`'s
    where that is given: any other word is a file it opens."""
    options = [word for word in rest if word.startswith(("/", "-"))]
    given = any(word[:3].casefold() == "/c:" for word in options)
    return all(map(_FINDSTR.fullmatch, options)) and len(rest) - len(options) == (0 if given else 1)


def _shapes(_stage: str, _rest: list[str]) -> bool:
    """A cmdlet that only shapes what it is handed: none of its options opens or writes a file."""
    return True


def _as_alone(stage: str, _rest: list[str]) -> bool:
    """A POSIX filter that only reads as it is alone (`only_reads`: `grep -r`, `head *` are not)."""
    return commands.only_reads(stage)


def _bare(_stage: str, rest: list[str]) -> bool:
    """sort and uniq with no word (`sort -o x`, `uniq a b` write a file); `measure` too: in sh it
    is whatever is on PATH by that name."""
    return not rest


# What a later stage may be, and what its words may be (not every Format-*: Format-Hex opens one).
_LATER: dict[str, Callable[[str, list[str]], bool]] = {
    **dict.fromkeys(SINKS - {"select-string", "sls"}, _shapes),
    **dict.fromkeys(("format-table", "format-list", "format-wide", "format-custom"), _shapes),
    **dict.fromkeys(("select-string", "sls"), _pattern_only),
    **dict.fromkeys(("head", "tail", "wc", "grep", "egrep", "fgrep"), _as_alone),
    "findstr": _findstr,
    **dict.fromkeys(("sort", "uniq", "measure"), _bare),
}
