"""How a shell line holds its words together: its quotes and brackets (`shell_words`, `holding`) -
the gate's quote-aware reading (`app.shell.commands`) - and what of it joins commands only as text
in quotes (`hidden`, `shown`)."""

import functools
import re

# The doors read here are for short plain lines (a quoted pipe, an exclusion, a job's identity): a
# longer line is read as before - CI measured a 20,000-character line's gate three times dearer.
MOST = 2000

# What joins commands (`;` `&` `|` a line's end), and what stands in for it in `hidden`.
_JOINS = ";&|\r\n"
_STAND_INS = ""
_HIDE = str.maketrans(_JOINS, _STAND_INS)
_JOIN = re.compile("[;&|\r\n]")
# What throws a program's words away, no target of a stop's (`kill $S 2>/dev/null`, `2>$null`).
TO_NOWHERE = re.compile(r"(?i)(?<!\S)[\d*&]?>(?:&[12]|\s*(?:/dev/null|\$null))(?=[\s;|)]|$)")
_ESCAPED_JOIN = re.compile("[\\\\`^][;&|\r\n]")
_QUOTES = re.compile("['\"\u2018-\u201e]")
# A run of backslashes before anything but a quote, a backtick, a join or a line's end: a path's.
_PATH_SLASH = re.compile("\\\\+(?=[^\\\\'\"`;&|\r\n\u2018-\u201e])")
_SHOW = str.maketrans(_STAND_INS, _JOINS)
# What the two readings in `hidden` do not follow, anywhere on a line: PowerShell's smart quotes
# (quotes to it), its stop-parsing `--%` (a `|` after it is a pipe even in quotes), a here-string
# that runs what it holds (`@"`), sh's heredoc (`<<`: its body is no quote), a lone `\r` (a
# line's end to PowerShell), and the stand-ins.
_UNFOLLOWED = re.compile('[‘-„-]|--%|@"|<<|\r(?!\n)')
# A PowerShell literal here-string's start: `@'` and the line's end (its end: `'@` starting a line).
_HERE = re.compile(r"@'\r?\n")
_INDENTED_END = re.compile(r"\n[ \t]+'@")
# What a reading does not follow outside single quotes: an escape (`\` sh's, a backtick
# PowerShell's - and sh's command), a parameter's expansion and sh's `$'...'`, `$"..."`, and a
# substitution (`$(case x in x) a | b;; esac)`: a case pattern's `)` would close it early here).
# Where KOLONİ reads a word as the shell does not split it (`shlex`): the spaces PowerShell splits
# words at besides a space, a tab and a line's end - a line holding one is asked where a plain one
# would not be (`git log --format=%h<U+00A0>--output=../x` is two words to it).
PS_SPACES = re.compile("[\x0b\x0c\x85\xa0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]")
_ESCAPES = ("\\", "`", "${", "$'", '$"', "$(")


@functools.lru_cache(maxsize=256)  # (one decision reads a line many times; bounded)
def hidden(line: str, paths: bool = False) -> str:
    """`line` with what joins commands (`;` `&` `|` a line's end) made a stand-in where it is text
    in quotes - in sh's reading and in PowerShell's both (its literal here-strings `@'...'@` text
    too), so neither shell runs a command there: `git log --format="%an | %cn"` is one stage; one
    either reading has outside quotes stays (`"$(a | b)"` is a pipe to both). A line
    holding what neither reading follows - an escape, a comment, an unclosed quote or bracket,
    `_UNFOLLOWED`, `_ESCAPES` - is given back as it is: split blind to quotes, as before. `paths`:
    a path's backslash is no escape (`_path_readings`): for what the judge is told alone.
    shortcut: a CLI that runs its lines in cmd.exe, where `'` is no quote, is not read so (none is
    measured to); read a third reading if one is."""
    if (readings := _path_readings(line) if paths else _readings(line)) is None:
        return line
    sh, ps = readings
    return "".join(
        char.translate(_HIDE) if sh[at] and ps[at] else char for at, char in enumerate(line)
    )


def followed(line: str) -> bool:
    """Whether both readings follow a line (`hidden`): each join it shows is one to either shell."""
    return _readings(line) is not None


def unseen_join(line: str) -> bool:
    r"""Whether a line holds a join (`;` `&` `|` a line's end) that may be none to the shell: an
    escaped one (`cp a\;grep -v f` copies three words; ``a`;b``, `a^&b`, a line continued), or
    one where quotes stand that the readings here do not follow (`cp 'a;grep' -v f; echo ${X}`) -
    so a part cut there blind is none of its (a search's exclusions, a read: `commands._path_parts`,
    `names_standing`). A Windows path's backslash, where it stands before neither a quote, a join
    nor a line's end, escapes nothing that matters here: the line is read again with it neutral
    (`rg "foo" .\.github; dir` reads), and is unseen only where a join then stands in quotes in
    either reading. On purpose still unseen: a backslash right before a quote (`"C:\my src\" |
    head`), which sh reads as an escape and PowerShell not."""
    if _ESCAPED_JOIN.search(line):
        return True
    if not (_JOIN.search(line) and _QUOTES.search(line)) or _readings(line) is not None:
        return False
    read = _readings(_PATH_SLASH.sub(lambda run: "/" * len(run[0]), line))
    if read is None:
        return True
    sh, ps = read
    return any(char in _JOINS and (sh[at] or ps[at]) for at, char in enumerate(line))


@functools.lru_cache(maxsize=256)
def _readings(line: str) -> tuple[list[bool], list[bool]] | None:
    """Both readings of a line (`_quoted`: sh's, PowerShell's); None where one is not followed,
    the line is over `MOST` or holds `_UNFOLLOWED`."""
    if len(line) > MOST or _UNFOLLOWED.search(line):
        return None
    sh, ps = _quoted(line, False), _quoted(line, True)
    return None if sh is None or ps is None else (sh, ps)


def _path_readings(line: str) -> tuple[list[bool], list[bool]] | None:
    """`_readings` of a line, a path's backslashes (`_PATH_SLASH`) read as `/` where they are in
    the way: they stand before neither a quote, a join nor a line's end, so they move none."""
    return _readings(line) or _readings(_PATH_SLASH.sub(lambda run: "/" * len(run[0]), line))


# G35: `| Where-Object { $_.X -notmatch '<re>' }` (or `where`, `?`; -notlike; G46: -notin,
# -notcontains, a comma list of such names): the command of a stage after a pipe, not sh's `>|`
# (k-canli-2a review: `cat -- where { … }` reads it), each pattern one quoted run of no space nor
# `;&<>$"^%` and backtick - no path, no command - on one line: past a line break (PowerShell's
# list or operator goes on, sh's command ends) sh runs the next word. shortcut: `-and`, a `#`
# comment, `-Exclude`, `tree -I`, `ls --ignore`, an `if (… -notin …)` in a loop's body stay cards;
# cmd.exe is not read (as `hidden`); widen if one is met live.
_LITERAL = r"'[^'\s;&<>`$\"^%]*'"
_FILTER = re.compile(
    r"(?i)((?<!>)\|[ \t]*(?:where(?:-object)?|\?)[ \t]*\{[ \t]*\$(?:_|psitem)(?:\.\w+)*[ \t]+"
    rf"-[ic]?not(?:match|like|in|contains)[ \t]+)({_LITERAL}(?:[ \t]*,[ \t]*{_LITERAL})*)"
)


# F639 (live at Full auto: `git ls-files | Select-String -Pattern "app/|\.koloni"` was the card
# "Names .koloni"): a filter of piped lines handed only its pattern - Select-String (`sls`) with
# options that take no value, findstr with one-letter ones - reads no file: its pattern names no
# place. The stage must end after it (no `-Path`, no second word: PowerShell's second positional
# is a path, findstr's every other word a file). A pattern: one literal in single or double quotes,
# or a bare word, of no space nor `;&<>$^%` and backtick - a double-quoted one of no `"` either -,
# never one that starts as an option does (`/g:x` is findstr's pattern file, quoted or not).
# Review of 3bfe0828: a lone grep's (one-letter options that take no value, grep's `_V`; `-e`), a
# cluster of findstr's (`/in`), and Select-String's list of patterns (`'a','b'`) too.
_SLS_FLAG = r"-(?:simplematch|casesensitive|notmatch|allmatches|quiet|list|raw)"
_FINDSTR_FLAG = r"/[ilnrvxbemop]+"
_GREP_FLAG = r"(?-i:-[iwxFEncvo]+)"
_PATTERN = r"""'[^'\s;&<>`$\"^%]*'|"[^"\s;&<>`$^%]*"|[^\s'";&<>`$^%|(){}*?\[\]~,]+"""
_PATTERNS = rf"(?:{_PATTERN})(?:[ \t]*,[ \t]*(?!['\"\\]*[-/])(?:{_PATTERN}))*"
_PICKS = [
    re.compile(
        rf"(?i)((?<!>)\|[ \t]*{program}(?:[ \t]+{flag})*[ \t]+{named})(?!['\"\\]*[-/])({patterns})"
        rf"(?=(?:[ \t]+{flag})*[ \t]*(?:\||$))",
        re.M,
    )
    for program, flag, named, patterns in (
        ("(?:select-string|sls)", _SLS_FLAG, "(?:-pattern[ \t]+)?", _PATTERNS),
        ("findstr", _FINDSTR_FLAG, "", _PATTERN),
        ("grep", _GREP_FLAG, "(?-i:-e[ \t]+)?", _PATTERN),
    )
]


def filtered_out(line: str) -> str:
    """`line` with each such filter's pattern blanked (`''`) - where both readings see its `|` and
    its quotes unquoted and what they hold quoted - so the `|`s it may hold cut no part and its
    words name no file (`commands._path_parts`, `commands._reasons`). A path's backslash elsewhere
    on the line is read as `unseen_join` reads it (`.\\src`): one before a quote, a join or a
    line's end is not followed."""
    if (readings := _path_readings(line)) is None:
        return line
    sh, ps = readings

    def plain(found: re.Match, quoted: str = _LITERAL) -> bool:
        # (`|` and what stands between the names unquoted in both readings; each name's opening
        # quote unquoted, all after it to its closing one quoted)
        inner = {
            at
            for one in re.finditer(quoted, found[2])
            for at in range(found.start(2) + one.start() + 1, found.start(2) + one.end())
        }
        return not (sh[found.start()] or ps[found.start()]) and all(
            (sh[at] and ps[at]) if at in inner else not (sh[at] or ps[at])
            for at in range(found.start(2), found.end())
        )

    for picks in _PICKS:  # (first, each blank of its length: the readings' places stay)
        line = picks.sub(
            lambda found: (
                found[1] + " " * len(found[2]) if plain(found, "'[^']*'|\"[^\"]*\"") else found[0]
            ),
            line,
        )
    return _FILTER.sub(lambda found: found[1] + "''" if plain(found) else found[0], line)


def flat(line: str, paths: bool = False) -> str:
    """`line` with a bracket, an `@` and a `<` made a `_` where both readings hold it in quotes:
    there it opens nothing (`Select-String "^(a|b)"`). So is a `$` where no double quote stands on
    the line, in which one is a variable (`Select-String 'ok$'`). As it is where one is not
    followed (`paths`: as in `hidden`)."""
    if (readings := _path_readings(line) if paths else _readings(line)) is None:
        return line
    sh, ps = readings
    opens = "(){}@<" if re.search('["\u201c-\u201e]', line) else "(){}@<$"
    return "".join(
        "_" if char in opens and sh[at] and ps[at] else char for at, char in enumerate(line)
    )


def shown(text: str) -> str:
    """Text of a `hidden` line as it was written."""
    return text.translate(_SHOW)


def _quoted(line: str, here: bool) -> list[bool] | None:
    """Whether each character of `line` is in quotes (sh's reading; with PowerShell's literal
    here-strings, `here`, its) - None where the line holds what it does not follow: a comment (`#`
    outside quotes), an escape (`_ESCAPES`) outside single quotes, an unclosed quote or bracket.
    Linear: a here-string's end is looked for once."""
    marks: list[bool] = []
    held: list[str] = []
    at = 0
    while at < len(line):
        top = held[-1] if held else ""
        quoted = top in ("'", '"')
        if here and not quoted and line.startswith("@'", at):
            if not _HERE.match(line, at):  # (another header, `@'` and spaces: not followed)
                return None
            end = line.find("\n'@", at)
            # (an end indented - one a newer PowerShell may take - is not followed either)
            if end < 0 or _INDENTED_END.search(line, at, end + 1):
                return None
            marks += [True] * (end + 3 - at)
            at = end + 3
            continue
        if (not quoted and line[at] == "#") or (top != "'" and line.startswith(_ESCAPES, at)):
            return None
        marks.append(quoted)
        holding(line[at], line[at - 1 : at], held)
        at += 1
    return None if held else marks


def shell_words(line: str) -> list[str]:
    """A line's words with what each holds kept whole - its quotes, a `$( ... )` and a `( ... )`
    with the spaces and quotes inside (`"$(dirname "$(git rev-parse --git-dir)")/x"`, `((Split-Path
    $p) + '/x')`) - and what joins or redirects commands (`;` `&` `|` `<` `>` `>&` `,` a line's
    end) as words of their own. Linear; a quote or a bracket that does not close holds the rest.
    shortcut: an escaped quote (`"a\\"b"`) closes its quotes here; read escapes if that is met."""
    words: list[str] = []
    word: list[str] = []
    held: list[str] = []
    for at, char in enumerate(line):
        if holding(char, line[at - 1 : at], held) or not (char.isspace() or char in ";&|<>,"):
            word.append(char)
            continue
        if word:
            words.append("".join(word))
            word = []
        if char in "&|" and words and words[-1] == ">":  # (`2>&1`, `>& f`; `>|`: a write)
            words[-1] = ">" + char
        elif not char.isspace() or char == "\n":
            words.append(char)
    return [*words, "".join(word)] if word else words


def _joined_words(command: str) -> list[str]:
    """A line's words as a shell splits them: at whitespace outside quotes - a word's quoted
    pieces stay one word (`".e"nv`, which `shlex`'s non-POSIX split cuts in two)."""
    words: list[str] = []
    word, quote = "", ""
    for char in command:
        if quote:
            word += char
            quote = "" if char == quote else quote
        elif char in "'\"":
            word, quote = word + char, char
        elif char.isspace():
            words, word = (words + [word]) if word else words, ""
        else:
            word += char
    return [*words, word] if word else words


def holding(char: str, before: str, held: list[str]) -> bool:
    """Whether `char` is in quotes or a bracket, or opens or closes one (for `shell_words`);
    `held`: the ones open, innermost last. In double quotes `$(` opens a bracket; in a bracket
    quotes open anew."""
    top = held[-1] if held else ""
    if top in ("'", '"'):
        if char == top:
            held.pop()
        elif top == '"' and char == "(" and before == "$":
            held.append("(")
        return True
    if char in "'\"(":
        held.append(char)
        return True
    if char == ")" and top == "(":
        held.pop()
        return True
    return bool(held)


def ids_said(command: str, name: str) -> str:
    """A line without the id of a started process (`name`: `$p.id`) where a double-quoted string on
    one line says it as `$($p.Id)` and holds no other `$` and no backtick (`"STARTED PID
    $($p.Id)"`): it is only read there. Those letters alone are taken out: whatever else names the
    variable, in the string too, is still found. sh's names (`$pid`): as it is."""
    if not name.endswith(".id"):
        return command
    said = rf"\$\({re.escape(name)}\)"
    whole = re.compile(rf'(?i)"(?:[^"`$\r\n]|{said})*"')
    return whole.sub(lambda found: re.sub(rf"(?i){said}", " ", found[0]), command)
