"""What keeps a line a read, and what makes one that looks like a lone search or a look do more.
It sits beside `app.shell.commands`, which is at its size limit. Claude Code's own exceptions to
its read-only list are among them."""

import os
import re
from collections.abc import Callable
from pathlib import Path

# What a pipe may hand a read's text to that only picks, sorts, counts or lays it out,
# writing nothing (not `sort`: sort.exe's `/o` and `sort -o` write a file).
SINKS = frozenset(
    {"select-object", "select", "select-string", "sls", "sort-object", "measure-object"}
    | {"out-string", "ft", "fl", "fw"}
)
# What a search may be told that writes or runs something: find's actions, rg's preprocessor and
# its replace and hostname program, ag's/ack's pager (`--pag` too: they take it cut short) and
# ack's `--output`, which ack 2.x runs as Perl (`-r` is rg's and ag's replace, grep's not).
SEARCH_DOES = re.compile(
    r"(?i)-exec|-execdir|-ok|-okdir|-delete|-fprint0?|-fprintf|-fls|--output(?:=.*)?"
    r"|--pre(?:=.*)?|--replace(?:=.*)?|--pag(?:e|er)?(?:=.*)?|--hostname-bin(?:=.*)?"
)
# A connection bash (and ksh) opens where a redirection names one of these - `cat <
# /dev/tcp/host/80`, `exec 3<>/dev/udp/host/53`: the internet, with no program's name in the line;
# and a part after `/dev/` the shell builds as it runs (`/dev/$t/h/80`, `$'/dev/tc\x70/h/80'`).
NET_PATH = re.compile(
    r"(?<![\w./~-])/dev/(?:(?:tcp|udp)/|[^\s;&|<>()/]*[$\\`])[^\s;&|<>()]*", re.IGNORECASE
)
# What sh expands in a word: a wildcard, and a brace (`{a,-}*`).
_EXPANDS = frozenset("*?[{")
# git's own commands that rewrite `.git/config` in their ordinary work: a remote, a branch's
# upstream, a new repository (the write audit lets that stand: `git_writes`).
_CONFIG_WRITERS = frozenset({"init", "remote", "branch", "checkout", "switch"})
# `git submodule`'s verbs that rewrite `.git/config` as they work (`update` with `--init`), and
# of them those that write `.gitmodules` too. Never `foreach` (it runs any command), `status`,
# `summary` nor a bare `git submodule`.
_SUBMODULE_CONFIG = frozenset({"add", "init", "sync", "set-url", "set-branch", "deinit"})
_SUBMODULE_GITMODULES = frozenset({"add", "set-url", "set-branch"})
# git commands that run a command they are handed with an option: its long name and its letter.
_HANDS_ON = {
    "rebase": ("--exec", "x"),
    "difftool": ("--extcmd", "x"),
    "grep": ("--open-files-in-pager", "O"),
}


def globs_an_option(line: str) -> bool:
    """Whether a word of a line holds a wildcard sh expands - not quoted, not after a backslash
    - that may expand to an option of its program: with nothing before it in the word (`*`,
    `*.py`, `''*`), or after an option's name it may finish (`-*`, `--p*`; not `--glob=*.py`,
    whose name is fixed). In a folder holding a file named `-delete` or `--pre=x`, `find *` is a
    delete and `rg foo *` runs a program (Claude Code asks of such a glob too). `src/*.py`, `./*`
    and a quoted `'*.py'` expand to no option.
    shortcut: read by sh's quotes and backslash - in PowerShell, which hands a program its `*` as
    it is, such a line is no read either; tell its lines apart if that is met often."""
    before, quote, chars = "", "", iter(line)
    for char in chars:
        if char == quote:
            quote = ""
        elif quote == '"' and char == "\\":
            before += next(chars, "")  # (sh's `\"` in double quotes: no end of them)
        elif quote:
            before += char
        elif char in "'\"":
            quote = char
        elif char.isspace() or char in ";&|<>()":
            before = ""  # (a word of its own starts)
        elif char == "\\":
            before += next(chars, "").strip("\r\n")  # (before a line break: the line goes on)
        elif char in _EXPANDS and (not before or before[0] == "-" and "=" not in before):
            return True
        else:
            before += char
    return False


def chained(line: str, handed: bool = False) -> bool:
    """Whether a line holds a `;`, `&` or line break that may end a command and start another:
    any of them - but in a simple line, one inside its quotes (`bare`: `rg '&&' .github`).
    shortcut: the simple line alone - a quoted `;` in any other line is a card; tell more lines
    apart if that is met often. cmd keeps no `'` quote: a line it runs comes as `cmd /c …`, whose
    program is no search, and what it hands on is `handed` (`bare`)."""
    return bool(re.search(r"[;&\r\n]", bare(line, handed)))


_QUOTED = re.compile(r"'[^']*'|\"[^\"]*\"")


def bare(line: str, handed: bool = False) -> str:
    """A simple line with each `'…'` and `"…"` blanked, its quotes too (`_` for each character):
    what is left is what sh and PowerShell (the shells a bare line runs in) both read out of
    quotes; any other line as it is. Simple: no backslash, backtick or `$` (sh does not end `"…"`
    at a backslash's `"`; in PowerShell a backslash before `'` escapes nothing, so the `'` opens
    a quote), no `#` (out of quotes it starts a comment, and a quote in that is none), no line
    break, nothing past ASCII (PowerShell's typographic quotes are quotes too), every quote
    paired - and not `handed` on to a shell (`cmd /c "…"`, `bash -c '…'`: cmd keeps no `'`
    quote, and a `>` in it writes)."""
    if handed or re.search(r"[\\`$#\r\n]|[^\x00-\x7f]", line):
        return line
    blank = _QUOTED.sub(lambda found: "_" * len(found[0]), line)
    return line if re.search("['\"]", blank) else blank  # (a quote not paired: no simple line)


def split(at: re.Pattern, line: str, whole: Callable[[str], bool]) -> list[str]:
    """`at.split(line)` - but a piece of it cut only inside a simple line's quotes (`bare`) is
    one where it is `whole` (a lone search, `commands.only_searches`: `rg 'a|b' .github`).
    A quoted word is a line again to a shell, a wrapper, `ssh` or `gdb -ex`, and cmd keeps no
    `'` quote: no other piece is kept whole, nor one of a line handed on (`commands._parts`)."""
    cuts = [0, *(end for found in at.finditer(bare(line)) for end in found.span()), len(line)]
    pieces = (line[start:end] for start, end in zip(cuts[::2], cuts[1::2], strict=True))
    return [
        one
        for piece in pieces
        for one in (at.split(piece) if at.search(piece) and not whole(piece) else [piece])
    ]


# A value set, as PowerShell writes one at a command's start - a cast, `${x}`, a member or an
# index, `+=` too: what follows runs as a line does (`$x = rg KEY ..`, `[string]$h.k += rg x`).
# (Only at a command's start: tried from every place, a run of `[a]` took half a second.)
def seen_in(found: re.Match) -> str:
    """`commands._QUOTED_VALUE`'s match as the scope reader reads it: what leads to the pattern,
    then the pattern as `pattern_seen` gives it."""
    return found[1] + pattern_seen(found)


def pattern_seen(found: re.Match) -> str:
    """A search's quoted pattern (`commands._QUOTED_VALUE`'s second group) as the scope reader
    sees it. Surely a pattern - after `-Pattern`, or right after a searcher's or a filter's name -:
    one placeholder word in its quotes, never a path nor a wildcard (F640, live: `git diff a b |
    Select-String -Pattern '^[+-].*x'` read as a wildcard, "searches the whole folder"). Else
    (`-e`, which another program takes for its code - `perl -e` -, or past options, one of which
    may take it for its value - `rg -g '*.env'`): its words kept, only what chains (`|;&<>`) out.
    Past options that take no value it is sure too: findstr's (`/r`), a lone grep's (`-E`, `-v`)."""
    sure = (
        r"(?i)\s*(?:(?:rg|grep|egrep|fgrep|sls|select-string)\s+|findstr(?:\s+/[ilnrvxbemop]+)*\s+"
        r"|grep(?:\s+(?-i:-[iwxFEncvo]+))*\s+(?-i:-e\s+)?)?(?:-pattern\s+)?"
    )
    if re.fullmatch(sure, found[1]):
        return found[2][0] + "p" + found[2][-1]
    return re.sub(r"[|;&<>]", " ", found[2])


VALUE_SET = re.compile(
    r"(?:(?<=[;&|(){}\n])|^)[ \t]*(?:\[[\w.]+\][ \t]*)*"
    r"\$\{?[\w:]+\}?(?:\.\w+|\[[^\]\n]*\])*[ \t]*[-+*/%]?=(?!=)",
    re.M,
)
# cmd's walks of every folder below: `for /r`, `forfiles /s` (a reader in the line reads each file).
CMD_WALKS = re.compile(r"(?i)(?<![\w-])for\s+/r\b|(?<![\w-])forfiles\b[^\n]*?\s[/-]s\b")
# A shell that runs the text a pipe hands it: sh with no `-c` (or with `-s`), pwsh with
# `-Command -` or no line, Invoke-Expression, cmd with no `/c` (`echo "rg KEY .." | sh`).
_POSIX_SHELLS = frozenset({"sh", "bash", "zsh", "dash"})


def runs_its_input(program: str, rest: list[str]) -> bool:
    """Whether `program` (a pipe's stage, its words past it) runs what the pipe hands it as a
    line. shortcut: pwsh told an option's value (`-ExecutionPolicy Bypass`) is taken for one
    given a script; read its options if that is met."""
    low = [word.lower() for word in rest]
    if program in _POSIX_SHELLS:
        return "-s" in low or not any(re.fullmatch(r"-[a-z]*c[a-z]*", word) for word in low)
    if program in ("pwsh", "powershell"):
        return "-" in low or all(word.startswith("-") for word in low)
    if program == "cmd":
        return not any(re.match(r"/[ck]", word) for word in low)
    return program in ("iex", "invoke-expression")


# What only says or records a message: a quoted word handed to one runs nothing where it holds no
# `$(` and no backtick - its brackets hold no group (`git commit -m "fix (rg x)"`). Not a shell's
# (`bash -c '...'`, `pwsh -c "..."`, `iex "..."`): that is a line again.
_SAYERS = frozenset({"git", "gh", "echo", "printf", "write-host", "write-output"})
_QUOTE = re.compile(r"\"[^\"]*\"|'[^']*'")


def _said(line: str) -> str:
    """A line with the brackets of each quoted message handed to one of `_SAYERS` made spaces."""
    plain = _QUOTE.sub(lambda found: "_" * len(found[0]), line)
    out = list(line)
    for part in re.finditer(r"[^;&|\n(){}]+", plain):  # (a part's quotes are whole in it)
        head = part[0].split()[:1]
        if not head or re.split(r"[\\/]", head[0])[-1].lower().removesuffix(".exe") not in _SAYERS:
            continue
        for found in _QUOTE.finditer(line, part.start(), part.end()):
            if not re.search(r"\$\(|`", found[0]):
                for at in range(found.start(), found.end()):
                    out[at] = " " if out[at] in "(){}" else out[at]
    return "".join(out)


def grouped(line: str) -> str:
    """What a line's brackets hold - `( )`, `{ }`, `$( )`, in quotes too (a shell's own line) -
    each stretch between two brackets a line of its own, read once whatever the nesting: a
    bracket that closes nothing is passed, one never closed holds the rest of the line. Where a
    bracket opens inside one, a wildcard stands for what it holds (`gc (Join-Path $d '*')`); a
    value set (`$x = rg KEY ..`) and a loop's variable (`foreach ($f in rg -l KEY ..)`) run as a
    line does; quotes are taken out; a quoted message's brackets are none (`_said`).
    `commands._search_scopes` reads it. shortcut: other quoted brackets are read through - a
    pattern `rg "(ls|cat)" src` asks beside a secret file -, and a lister is seen only as a
    part's program (not behind a wrapper, `% { sudo ls -R $_ } | cat`, nor `gi`); read more if
    that is met."""
    line = _said(line)
    depth, start, held = 0, 0, []
    for mark in re.finditer(r"[(){}]", line):
        if depth:
            held.append(line[start : mark.start()] + (" *" if mark[0] in "({" else ""))
        depth, start = max(0, depth + (1 if mark[0] in "({" else -1)), mark.end()
    text = "\n".join([*held, line[start:] if depth else ""])
    unset = re.sub(rf"{VALUE_SET.pattern}|\$[\w:]+\s+in\b", " ", text, flags=re.M)
    return re.sub(r"[\"']", " ", unset)


def path_splits(word: str, sh: bool) -> list[list[str]]:
    """A word's path parts as each shell may read them (`commands._path_parts`): as written, split
    at `\\` and `/`; with `sh`, its escapes resolved (`unescaped`) and split at `/` - each with
    its short option's stuck values too (`tails`)."""
    forms = [(word, r"[\\/]"), *([(unescaped(word), "/")] if sh and "\\" in word else [])]
    return [re.split(at, one) for spelt, at in forms for one in [spelt, *tails(spelt)]]


def tails(word: str) -> list[str]:
    """A short option's value stuck to it, after each of its leading letters (`-o.git/x`,
    `-xzvpf.koloni/x`: a bundle) - at most 32 letters in, a bounded look; none for a long option
    or a word that is no option."""
    letters = re.match(r"-[A-Za-z]{1,32}", word)
    return [word[at:] for at in range(2, letters.end() + 1)] if letters else []


def unescaped(word: str) -> str:
    """A word as sh hands it on: its backslash escapes resolved - any outside quotes (`ou\\t`
    is `out`, `.e\\nv` is `.env`), only `\\ " $ ` ` in double quotes, none in single ones -
    and its quotes gone."""
    out: list[str] = []
    quote, at = "", 0
    while at < len(word):
        char = word[at]
        if (
            char == "\\"
            and quote != "'"
            and at + 1 < len(word)
            and (not quote or word[at + 1] in '\\"$`')
        ):
            out.append(word[at + 1])
            at += 2
            continue
        if char in "'\"" and quote in ("", char):
            quote = "" if quote else char
        else:
            out.append(char)
        at += 1
    return "".join(out)


def rejoined(words: list[str]) -> str:
    """A part's words (`split`) as a line again, a word that holds a separator or a bracket
    quoted as it was - not chained: `rg "&&" .github`."""
    return " ".join(
        (f"'{word}'" if '"' in word else f'"{word}"') if re.search(r"[;&|(){}]", word) else word
        for word in words
    )


# `git remote`'s verbs that change a remote in `.git/config` - its address, name, default or
# branches. For origin, where a push the judge decides goes (`push_judge`: compared within a turn,
# not across turns), they set git's config as `git config` does: asked at every level. Another
# remote's (`git remote add upstream x`) stay as they were.
_REMOTE_CHANGES = frozenset(
    {"add", "set-url", "remove", "rm", "rename", "set-head", "set-branches"}
)
_CONFIG_WRITES = ("--unset", "--add", "--replace", "--rename", "--remove", "--edit", "-e")
# A remote's name as it is written plainly: any other (a quote inside it, an escape, a backtick, a
# variable) may be origin to the shell (`ori''gin`), and is read as origin.
_PLAIN_REMOTE = re.compile(r"[A-Za-z0-9._-]+")


def sets_git_config(parts: list[tuple[str | None, list[str]]]) -> bool:
    """Whether a line's parts (each git's command and its words past it, `commands._git_sub`) set
    git's config: `git config` setting or taking off a value - not one that only reads (`--get…`,
    `--list`, `-l`, a key alone, git 2.46's `get` and `list`) - or a `git remote` verb that changes
    origin (`_changes_origin`). git's words in any case (`git REMOTE Set-Url`: a case-blind disk
    finds its program)."""
    for sub, rest in parts:
        sub = (sub or "").casefold()
        if sub == "remote" and _changes_origin(rest):
            return True
        if sub != "config" or rest[:1] in (["get"], ["list"]):
            continue
        if not any(w.startswith(("--get", "--list", "-l")) for w in rest) and (
            len([w for w in rest if not w.startswith("-")]) > 1
            or any(w.startswith(_CONFIG_WRITES) for w in rest)
        ):
            return True
    return False


def _changes_origin(rest: list[str]) -> bool:
    """Whether `git remote`'s words (past `remote`) are a verb of `_REMOTE_CHANGES` whose remote -
    the first name past it (`add`'s past the values of its `-t` and `-m`), both of `rename`'s - is
    origin with every quote taken out, or no plain name (`_PLAIN_REMOTE`)."""
    at = next((n for n, word in enumerate(rest) if not word.startswith("-")), len(rest))
    verb = rest[at].casefold() if at < len(rest) else ""
    if verb not in _REMOTE_CHANGES:
        return False
    names, value = [], False
    for word in rest[at + 1 :]:
        if value:
            value = False
        elif word.startswith("-"):
            value = verb == "add" and word in ("-t", "-m")
        else:
            names.append(word)
    return any(
        not _PLAIN_REMOTE.fullmatch(name) or re.sub(r"['\"]", "", name) == "origin"
        for name in names[: 2 if verb == "rename" else 1]
    )


def looks_bare(root: Path) -> bool:
    """Whether a folder with no `.git` holds a `HEAD`: git may take it for a repository of its
    own - a bare one, one whose `objects` is a file, or whose `commondir` leads elsewhere -,
    whose config an agent could have written (no `.git` name to ask of). Blocking: a look at
    the disk."""
    return not os.path.lexists(root / ".git") and os.path.lexists(root / "HEAD")


def git_writes(parts: list[tuple[str | None, list[str]]]) -> frozenset[str]:
    """What of git's own files a chain of git's own commands (each part's command and its words,
    `commands._git_alone`) rewrites as it works, for the write audit to let stand: `.git/config`
    (`git init`, `git remote add`, `git push -u`, `git checkout --track`, `git config` not
    `--global`, a `git submodule` verb's), `.gitmodules` too (`git submodule add`). Nothing where
    a part runs a command it is handed (`_runs_one`): what that wrote there is not git's."""
    if any(_runs_one(sub, rest) for sub, rest in parts):
        return frozenset()
    written: set[str] = set()
    for sub, rest in parts:
        if sub == "submodule":
            written |= _submodule_writes(rest)
        elif (
            sub in _CONFIG_WRITERS
            or sub == "push"
            and bool({"-u", "--set-upstream"} & set(rest))
            or sub == "config"
            and not {"--global", "--system"} & set(rest)
        ):
            written.add(".git/config")
    return frozenset(written)


def _runs_one(sub: str | None, rest: list[str]) -> bool:
    """Whether a git command runs a command it is handed: `submodule foreach`, `bisect run`,
    `filter-branch` (its `--*-filter`s: all of it), and one with its option for that
    (`_HANDS_ON`: `rebase -x`, `difftool --extcmd`, `grep -O`) - by the option's long name or a
    part of it, as git takes one (`--exe=`), or its letter in a bundle of short ones (over-read,
    never under)."""
    verb = next((word for word in rest if not word.startswith("-")), None)
    if sub == "filter-branch":
        return True
    if sub in ("submodule", "bisect"):
        return verb == ("foreach" if sub == "submodule" else "run")
    long, short = _HANDS_ON.get(sub or "", ("", ""))
    return bool(long) and any(
        long.startswith(word.partition("=")[0])
        and len(word.partition("=")[0]) > 2
        or word.startswith("-")
        and not word.startswith("--")
        and short in word
        for word in rest
    )


def _submodule_writes(rest: list[str]) -> frozenset[str]:
    """What of git's own files a `git submodule` line (its words past `submodule`) rewrites as it
    works: `.git/config`, and `.gitmodules` for `add`, `set-url`, `set-branch`; nothing for
    `foreach`, `status`, `summary` or a bare one."""
    verb = next((word for word in rest if not word.startswith("-")), None)
    if verb in _SUBMODULE_GITMODULES:
        return frozenset({".git/config", ".gitmodules"})
    if verb in _SUBMODULE_CONFIG or verb == "update" and "--init" in rest:
        return frozenset({".git/config"})
    return frozenset()
