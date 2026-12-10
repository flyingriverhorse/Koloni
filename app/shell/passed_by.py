r"""What a program that only reads is told to pass by - an exclusion's value, which names no place
it opens (`commands._passed_by`): `.koloni` or `.git` named only so is no name of the line's
(`Get-ChildItem -Recurse | Where-Object { $_.FullName -notmatch '[\\/](\.git|\.koloni)[\\/]' }`,
live three times). Each form only for the programs whose own it is; a value holding a variable, a
backtick or a substitution is never one (it may name anything when it runs)."""

import re

# A value as written: single-quoted (text to sh and PowerShell alike) with no space, `;`, `&` or
# redirection in it, double-quoted with nothing expanded in it, or one bare word with nothing that
# joins, redirects or groups. shortcut: cmd.exe reads no `'` as a quote, so a `|` in a single-quoted
# value is a pipe to it (none of KOLONİ's CLIs is measured to run cmd.exe: see `quoting.hidden`).
_VALUE = r"""(?:'[^'\s;&<>`]*'|"[^"$`\r\n]*"|[^\s'"$`;&|<>(){}]+)"""
# rg's `-g '!x'` / `--glob=!x`, grep's `--exclude(-dir)=x`, find's `-not -path x` / `! -path x`
# (not `--exclude-from x`: that one reads x) - never a `$`, a backtick or a bracket, which run code.
# shortcut: such a word given as another option's value (`grep -e --exclude .koloni/x`) passes too.
SEARCHES = re.compile(
    r"""(?i)\s(?:(?:-g|--i?glob)[\s=]+['"]?!|--exclude(?:-dir)?[\s=]+"""
    r"""|(?:-not|!)\s+-i?path\s+)['"]?[^\s'"$`()]+['"]?"""
)
# What each program is told to pass by, by its own words: Get-ChildItem's `-Exclude` (a list; the
# parameter whole, never cut short), Where-Object's `-notmatch` / `-notlike` (`-c…`, `-i…`), GNU
# ls's `--ignore` / `--hide` (not `-I`: BSD ls takes no value there), tree's `-I` and git's
# excluding pathspecs.
_OWN = {
    "get-childitem": re.compile(rf"(?i)\s-Exclude\s+{_VALUE}(?:\s*,\s*{_VALUE})*"),
    "where-object": re.compile(rf"(?i)\s-[ci]?not(?:match|like)\s+{_VALUE}"),
    "ls": re.compile(rf"\s--(?:ignore|hide)(?:=|\s+){_VALUE}"),
    "tree": re.compile(rf"\s-I\s+{_VALUE}"),
    # (git's own pathspec magic, after `--` too: `':!x'`, `':^x'`, `':(exclude)x'` - read-only git's
    # alone, as the caller gives it)
    "git": re.compile(r"""\s['"]?:(?:!|\^|\(exclude(?:,\w+)*\))[^\s'"$`;&|<>]*['"]?"""),
}
_OWN |= {"gci": _OWN["get-childitem"], "where": _OWN["where-object"], "?": _OWN["where-object"]}
# A filter told to keep the lines that do NOT match its one pattern, reading what it is handed (no
# file named: one word besides its options): `findstr /V`, `grep -v`, `Select-String -NotMatch`.
# Its options only these, none that reads a file of patterns (`/G:`, `-f`) or names one.
_INVERTS = {
    "findstr": ({"/v"}, {"/v", "/i", "/r", "/l", "/b", "/e", "/x", "/n"}),
    "grep": ({"-v", "--invert-match"}, {"-v", "--invert-match", "-i", "-e", "-E", "-F", "-w"}),
    "select-string": ({"-notmatch"}, {"-notmatch", "-pattern", "-simplematch", "-casesensitive"}),
}
_INVERTS["sls"] = _INVERTS["select-string"]
_GREP_FLAGS = re.compile(r"-[iEFw]*v[iEFwv]*")  # (grep's own bundled, the inversion in: `-iv`)


def blanked(part: str, words: list[str], program: str, searches: bool) -> str:
    """`part` - one command of a line, its `words` (quotes kept), its `program` - with what it is
    told to pass by blanked: an inverted filter's one pattern (`_inverted`), else a searcher's
    (`searches`: rg, grep, find - `SEARCHES`) and the program's own (`_OWN`). Another part as it
    is; none past a bare `--` (a file's names there)."""
    if "--" in words and program != "git":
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
    return rest[0]
