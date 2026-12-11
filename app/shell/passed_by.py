r"""What a program that only reads is told to pass by - an exclusion's value, which names no place
it opens (`commands._passed_by`): `.koloni` or `.git` named only so is no name of the line's
(`Get-ChildItem -Recurse | Where-Object { $_.FullName -notmatch '[\\/](\.git|\.koloni)[\\/]' }`,
live three times). Each form only for the programs whose own it is; a value holding a variable, a
backtick or a substitution is never one (it may name anything when it runs)."""

import re

from app.shell.quoting import MOST, PS_SPACES

# A value as written: single-quoted (text to sh and PowerShell alike) with no space, `;`, `&` or
# redirection in it, double-quoted with nothing expanded in it, or one bare word with nothing that
# joins, redirects or groups. shortcut: cmd.exe reads no `'` as a quote, so a `|` in a single-quoted
# value is a pipe to it (none of KOLONİ's CLIs is measured to run cmd.exe: see `quoting.hidden`).
_VALUE = r"""(?:'[^'\s;&<>`]*'|"[^"$`\r\n]*"|[^\s'"$`;&|<>(){}]+)"""
# rg's `-g '!x'` / `--glob=!x`, grep's `--exclude(-dir)=x`, find's `-not -path x` / `! -path x`
# (not `--exclude-from x`: that one reads x) - never a `$`, a backtick or a bracket, which run code,
# nor a redirection or a join (`--exclude=x>.koloni/rules.md` writes it).
# shortcut: such a word given as another option's value (`grep -e --exclude .koloni/x`) passes too.
SEARCHES = re.compile(
    r"""(?i)\s(?:(?:-g|--i?glob)[\s=]+['"]?!|--exclude(?:-dir)?[\s=]+"""
    r"""|(?:-not|!)\s+-i?path\s+)['"]?[^\s'"$`()<>;&|]+['"]?"""
)
# What each program is told to pass by, by its own words: Get-ChildItem's `-Exclude` (a list; the
# parameter whole, never cut short), GNU ls's `--ignore` / `--hide` (not `-I`: BSD ls takes no
# value there), tree's `-I` and git's excluding pathspecs.
_OWN = {
    "get-childitem": re.compile(rf"(?i)\s-Exclude\s+{_VALUE}(?:\s*,\s*{_VALUE})*"),
    "ls": re.compile(rf"\s--(?:ignore|hide)(?:=|\s+){_VALUE}"),
    "tree": re.compile(rf"\s-I\s+{_VALUE}"),
    # (git's own pathspec magic, after `--` too: `':!x'`, `':^x'`, `':(exclude)x'` - read-only git's
    # alone, as the caller gives it)
    "git": re.compile(r"""\s['"]?:(?:!|\^|\(exclude(?:,\w+)*\))[^\s'"$`;&|<>]*['"]?"""),
}
_OWN |= {"gci": _OWN["get-childitem"]}
# A Where-Object stage that only drops what matches: its whole words `{ $_.FullName -notmatch V }`
# (the block's first word the item itself) or `FullName -notmatch V` (`-c…`, `-i…`, `-notlike`) -
# a block that runs anything else (`{ awk 1 $_ -notmatch f }`) is none.
# Only by the item's whole path: a `.Name` that matches `.koloni` drops that folder, never what is
# in it (`.koloni/rules.md` is named `rules.md`).
_NOT = rf"-[ci]?not(?:match|like)\s+{_VALUE}"
_PATH = r"(?:FullName|PSPath|Path|DirectoryName|PSParentPath)"
_WHERE = re.compile(
    rf"(?i)\s*\S+\s+(?:\{{\s*\$(?:_|PSItem)\.{_PATH}\s+{_NOT}\s*\}}|{_PATH}\s+{_NOT})\s*"
)
# Get-ChildItem's `-Exclude` with `-Recurse` (or `-Depth`, a parameter cut short to `-r…`/`-de…`)
# still goes into the folder it leaves out and lists what is in it: no exclusion then. And find's
# `-not -path` filters only what comes after it: an action before or beside it (`-exec cat {} +
# -not -path ./.koloni/*`) still runs on every path.
_RECURSES = re.compile(r"(?i)\s-(?:r|de)\w*")
_FIND_ACTS = re.compile(r"\s-(?:exec|execdir|ok|okdir|delete|fprint\w*|fls)\b")
_WHERES = frozenset({"where-object", "where", "?"})
# A filter told to keep the lines that do NOT match its one pattern, reading what it is handed (no
# file named: one word besides its options): `findstr /V`, `grep -v`, `Select-String -NotMatch`.
# Its options only these, none that reads a file of patterns (`/G:`, `-f`) or names one, none
# that takes a value (`-e`: `grep -e -E .koloni/rules.md -v` prints the file); its pattern never a
# word that starts as an option (`/G:x`, `-Path:x`, `--file=x`).
_INVERTS = {
    "findstr": ({"/v"}, {"/v", "/i", "/r", "/l", "/b", "/e", "/x", "/n"}),
    "grep": ({"-v", "--invert-match"}, {"-v", "--invert-match", "-i", "-E", "-F", "-w"}),
    "select-string": ({"-notmatch"}, {"-notmatch", "-pattern", "-simplematch", "-casesensitive"}),
}
_INVERTS["sls"] = _INVERTS["select-string"]
_GREP_FLAGS = re.compile(r"-[iEFw]*v[iEFwv]*")  # (grep's own bundled, the inversion in: `-iv`)


def blanked(part: str, words: list[str], program: str, searches: bool) -> str:
    """`part` - one command of a line, its `words` (quotes kept), its `program` - with what it is
    told to pass by blanked: an inverted filter's one pattern (`_inverted`), else a searcher's
    (`searches`: rg, grep, find - `SEARCHES`) and the program's own (`_OWN`, `_WHERE`). Another
    part as it is; none past a bare `--` (a file's names there), nor one that runs code another
    program reads its words in (`_runs_code`: `tree $(grep . -I .env)`), nor one holding a space
    only PowerShell splits at (`quoting.PS_SPACES`)."""
    if len(part) > MOST:  # (a long part: a search's exclusions alone, as before)
        return part if "--" in words or not searches else SEARCHES.sub(" ", part)
    if "--" in words and program != "git" or _runs_code(part) or PS_SPACES.search(part):
        return part
    if program in _WHERES:
        return words[0] if _WHERE.fullmatch(part) else part
    if (
        program in ("get-childitem", "gci")
        and _RECURSES.search(part)
        or (program == "find" and _FIND_ACTS.search(part))
    ):
        return part
    if (at := _inverted(program, words)) is not None:
        return " ".join(words[:at] + words[at + 1 :])
    part = SEARCHES.sub(" ", part) if searches else part
    return _OWN[program].sub(" ", part) if program in _OWN else part


def _inverted(program: str, words: list[str]) -> int | None:
    """Where an inverted filter's one pattern is (`_INVERTS`): its options all its own (grep's in
    their case, the others' in any), one of them the inversion, and one other word - quoted with
    nothing expanded, or plain; None for none."""
    if program not in _INVERTS:
        return None
    inverts, allowed = _INVERTS[program]
    grep = program == "grep"

    def said(word: str) -> str:
        return word if grep else word.casefold()

    def option(word: str) -> bool:
        return said(word) in allowed or grep and bool(_GREP_FLAGS.fullmatch(word))

    flags = [said(word) for word in words[1:] if option(word)]
    rest = [at for at, word in enumerate(words) if at and not option(word)]
    inverted = any(flag in inverts or grep and _GREP_FLAGS.fullmatch(flag) for flag in flags)
    if not inverted or len(rest) != 1 or not re.fullmatch(_VALUE, words[rest[0]]):
        return None
    return None if words[rest[0]].startswith(("-", "/")) else rest[0]


def _runs_code(part: str) -> bool:
    """Whether a part holds code a shell runs before the program reads its words: `$(` or a
    backtick outside single quotes, a bracket (`(`, `@(`) outside quotes. Linear."""
    quote = ""
    for at, char in enumerate(part):
        if quote and char == quote:
            quote = ""
        elif not quote and char in "'\"":
            quote = char
        elif (
            quote != "'" and (char == "`" or part.startswith("$(", at)) or not quote and char == "("
        ):
            return True
    return False
