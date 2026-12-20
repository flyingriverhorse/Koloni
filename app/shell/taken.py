"""What a command that takes folders whole TAKES - the operands it reads, copies, archives, moves,
deletes or changes - as opposed to where it puts them (a copy's or move's destination, an archive's
own file, an extract's folder), an option's value or a search's pattern (the fourth security pass:
KOLONİ's `own_data` fact is said only of what is taken - `mv out.zip ~` takes nothing of `~`).

The smallest true reading, per program: an option is a word that starts with `-` (cmd's programs:
`/x`; PowerShell's cmdlets: a named parameter); a short option in `_VALUED` takes the next word as
its value, as do the long ones in `_LONG_VALUED` written without `=`; `--` ends the options. Where a
program is not read here, or an option is not known, the word is read as an operand - it may only
add a fact for the judge, never a limit."""

import re

# Programs by what they take.
SEARCH = frozenset({"grep", "egrep", "fgrep", "zgrep", "rg", "select-string", "sls", "findstr"})
COPY = frozenset({"cp", "copy", "mv", "move", "xcopy", "rsync", "scp", "robocopy"})
RENAME = frozenset({"ren", "rename", "rename-item"})
ARCHIVE = frozenset({"tar", "zip", "7z", "7za", "rar", "compress-archive"})
WALK = frozenset({"find", "du", "tree", "ls", "dir", "gci", "get-childitem"})
DELETE = frozenset({"rm", "del", "erase", "rd", "rmdir", "remove-item", "ri"})
CHANGE = frozenset({"chmod", "chown", "chgrp"})
# ...cmd's, whose switches are `/x`; PowerShell's, whose options are named parameters.
_CMD = frozenset({"copy", "move", "xcopy", "robocopy", "findstr", "dir", "del", "erase", "rd"})
_CMD_RMDIR = "rmdir"  # (cmd's and sh's both: a `/s` is cmd's)
_PS = frozenset(
    {"copy-item", "cpi", "move-item", "mi", "rename-item", "remove-item", "ri", "get-childitem"}
    | {"gci", "select-string", "sls", "compress-archive"}
)
# Short options that take the next word as their value.
_VALUED = {
    "grep": "efmABCDd",
    "egrep": "efmABCDd",
    "fgrep": "efmABCDd",
    "zgrep": "efmABCDd",
    "rg": "efgtTmABCjMrE",
    "cp": "tS",
    "mv": "tS",
    "scp": "PiFoJcSl",
    "rsync": "eTf",
    "tar": "fCTXbNKg",
    "zip": "bnt",
    "du": "dBtX",
    "tree": "LPIo",
    "ls": "IwT",
}
_LONG_VALUED = frozenset(
    {"--exclude", "--include", "--exclude-dir", "--exclude-from", "--target-directory"}
    | {"--regexp", "--file", "--max-depth", "--glob", "--type", "--directory", "--files-from"}
    | {"--max-count", "--context", "--after-context", "--before-context", "--suffix"}
)
# PowerShell's named parameters: what each takes (a unique prefix of one is it too).
_PS_PATH = ("-path", "-literalpath")
_PS_PUT = ("-destination", "-destinationpath", "-newname")
_PS_VALUED = ("-pattern", "-filter", "-include", "-exclude", "-encoding", "-depth")
# What a search is told its pattern by (then every operand is a path).
_PATTERN_GIVEN = re.compile(r"(?i)^(?:-[a-z]*[ef]|--regexp|--file|/c:|/g:)")
# A word that starts find's expression.
_EXPRESSION = re.compile(r"^(?:-|\\?\(|!)")


def _plain(word: str) -> str:
    """A word as its program reads it: its quotes and escapes dropped."""
    return re.sub(r"[\"'`^]", "", word)


def program_of(words: list[str]) -> tuple[str, list[str]]:
    """A part's program (its name, in lower case, no folder nor `.exe`) and the words after it -
    `sudo`, `builtin`, `command` and a variable set before it skipped."""
    at = 0
    while at < len(words) and (
        _plain(words[at]).casefold() in ("sudo", "builtin", "command", "{")
        or re.fullmatch(r"[A-Za-z_]\w*=\S*", _plain(words[at]))
    ):
        at += 1
    if at >= len(words):
        return "", []
    name = re.split(r"[\\/]", _plain(words[at]))[-1].casefold()
    return name.removesuffix(".exe"), words[at + 1 :]


def taken(words: list[str]) -> list[str]:
    """The words of a part (its program first) that its program takes whole, as written."""
    program, args = program_of(words)
    if program in _PS:
        return _ps_taken(program, args)
    operands, values, given = _operands(program, args)
    if program in SEARCH:
        # shortcut: a search or a walk with no path (`rg foo`, `find -name x`) takes where it runs -
        # not said (no word to name): read it if one is met
        return operands if given else operands[1:]
    if program in COPY:
        if program == "robocopy":
            return operands[:1]
        return operands if values.get("t") else operands[:-1]
    if program in RENAME:
        return operands[:1]
    if program == "tar":
        return _tar_taken(args, operands, values)
    if program == "zip":
        return operands[1:]
    if program in ("7z", "7za", "rar"):
        return operands[2:] if operands[:1] in (["a"], ["u"]) else []
    if program == "find":
        return _find_taken(args)
    if program in WALK or program in DELETE or program == _CMD_RMDIR:
        return operands
    if program in CHANGE:
        return operands[1:]
    return operands


def _operands(program: str, args: list[str]) -> tuple[list[str], dict[str, str], bool]:
    """A part's operands (as written), the values its short options took (letter -> value), and
    whether a search was told its pattern by an option (`_PATTERN_GIVEN`)."""
    valued = _VALUED.get(program, "")
    operands: list[str] = []
    values: dict[str, str] = {}
    given, ended, at = False, False, 0
    cmd = program in _CMD or program == _CMD_RMDIR
    while at < len(args):
        one, plain = args[at], _plain(args[at])
        if ended or plain[:1] not in ("-", "/") or plain == "-":
            operands.append(one)
        elif plain == "--":
            ended = True
        elif plain[:1] == "/" and not (cmd and re.fullmatch(r"/[A-Za-z?]+(?::.*)?", plain)):
            operands.append(one)  # (an absolute path, not cmd's switch)
        elif plain.startswith("--"):
            long, _equals, value = plain.casefold().partition("=")
            if not _equals and long in _LONG_VALUED and at + 1 < len(args):
                at += 1
                value = args[at]
            if long == "--target-directory":
                values["t"] = value
            given = given or bool(_PATTERN_GIVEN.match(plain))
        elif plain[:1] == "-":
            given = given or bool(_PATTERN_GIVEN.match(plain)) and program in SEARCH
            for letter in plain[1:]:
                if letter in valued and at + 1 < len(args):
                    at += 1
                    values[letter] = args[at]
        else:
            given = given or bool(_PATTERN_GIVEN.match(plain))  # (findstr's /c: /g:)
        at += 1
    return operands, values, given


def _tar_taken(args: list[str], operands: list[str], values: dict[str, str]) -> list[str]:
    """What tar takes: what it puts in an archive it makes (`c`, `r`, `u` - with the folder `-C`
    reads them from); nothing of an extract or a listing."""
    words = [_plain(one) for one in args]
    mode = words[0] if words and not words[0].startswith("-") else ""
    if mode:  # (its first word bundled: `tar cf x.tar a` - its values in the words after it)
        operands, values = _bundled(mode, args[1:])
    letters = mode + "".join(one[1:] for one in words if re.fullmatch(r"-[a-zA-Z]+", one))
    longs = {one.split("=")[0] for one in words if one.startswith("--")}
    if not (set(letters) & set("cru") or longs & {"--create", "--append", "--update"}):
        return []
    return [*operands, *([values["C"]] if "C" in values else [])]


def _bundled(mode: str, rest: list[str]) -> tuple[list[str], dict[str, str]]:
    """tar's bundled first word (`cf`, `xzf`): the values of its letters from the next words, in
    their order; then the rest as `_operands` reads them."""
    values: dict[str, str] = {}
    for letter in mode:
        if letter in _VALUED["tar"] and rest:
            values[letter], rest = rest[0], rest[1:]
    operands, more, _given = _operands("tar", rest)
    return operands, {**values, **more}


def _find_taken(args: list[str]) -> list[str]:
    """find's paths: its words before its expression (its own `-H`, `-L`, `-P` skipped)."""
    paths = []
    for one in args:
        plain = _plain(one)
        if plain in ("-H", "-L", "-P"):
            continue
        if _EXPRESSION.match(plain):
            break
        paths.append(one)
    return paths


def _ps_taken(program: str, args: list[str]) -> list[str]:
    """A PowerShell cmdlet's: its -Path / -LiteralPath, or its first positional word - the second
    for Select-String, whose first is its pattern; never its -Destination."""
    named: list[str] = []
    positional: list[str] = []
    at = 0
    while at < len(args):
        plain = _plain(args[at]).casefold()
        name, _colon, attached = plain.partition(":")
        if plain.startswith("-") and len(plain) > 1:
            known = [
                kind
                for kind, names in (("path", _PS_PATH), ("put", _PS_PUT), ("value", _PS_VALUED))
                if any(one.startswith(name) for one in names)
            ]
            if known and not attached and at + 1 < len(args):
                at += 1
                if known[0] == "path":
                    named.append(args[at])
            elif known and attached and known[0] == "path":
                named.append(args[at].split(":", 1)[1])
        else:
            positional.append(args[at])
        at += 1
    skip = 1 if program in ("select-string", "sls") else 0
    first = positional[skip : skip + 1]
    if program in ("get-childitem", "gci", "remove-item", "ri"):
        first = positional[skip:]
    return [one for word in [*named, *first] for one in word.split(",") if one]
