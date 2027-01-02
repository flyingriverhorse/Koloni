"""KOLONİ's own data - the folders of its runtime root that hold the database and the keys - as a
command line may reach it (A1 of the s3a fix round, a code limit the main session added on the
owner's behalf: `command_facts.KOLONI_DATA`).

`data/` holds the database (`koloni.db`, its -wal / -shm and its backups): the judge's switch, read
at each command, the rules and messages the judge reads as the user's words, the allow rules, the
providers' API keys and the whole record. One line that runs unjudged there switches the judge off
for good, and nothing shows it; a read hands the keys to a model's provider. Beside it the CLIs'
sign-ins and kept sessions (`cli-homes/`), agy's homes with the keys to KOLONİ's doors
(`agy-home/`), and a restore's copies of `data/` (`restore*`, `before-restore/`: one staged there is
applied at the next start);
and the skills store (`skills/`; the owner, 31 Dec 2026); and the page's key (`page/`:
`koloni.key`), which answers cards and changes settings.
So no command line reaches those - a read neither -, however a path is spelt: as configured or as
it really is, an 8.3 short name, `..` from where the line works, `~` or a home variable, KOLONİ's
own variable or any other that holds a folder's path (its environment is the line's), a link the
line goes through (`command_facts.limit_at`) - `cd <root>; cd data; cat *` too -, and KOLONİ's own
variable before a held name, as a word or in handed code (`$KOLONI_RUNTIME_ROOT/data/x`), or one of
the others before the rest of the way there (`_tail_held`). Where a line cannot be read - an
interpreter's inline code, a word built from a variable - the database's file name, or the key's,
is enough.
Nothing else (the owner, 24 Dec 2026: only what is read exactly): the runtime root itself named,
its variable alone, a word that equals its name are no limit - nor the rest of the root (a
project, a working copy, a log there), nor the database's bare name in a line (`grep -r koloni.db
app/`). The root, or a folder above it, taken whole (`grep -ra sk- <root>`, `cp -r ~ x`) is told
the judge (`holders`).
The file tools fence the whole runtime root already (`workspace.never`, OWN_RECORD).
shortcut: a name the line builds as it runs (`'kol'+'oni.db'`, `$x$y`) is not read here - the judge
reads such a line; read it if one is seen."""

import contextlib
import ctypes
import fnmatch
import functools
import glob
import itertools
import os
import re
import sys
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path

from app.config import INSTALLED, OWN_CATALOGUE, REPO_ROOT, RUNTIME
from app.shell import taken
from app.shell.commands import (
    _CHAIN,
    _ENCODED,
    _PARTS,
    _RENAMES,
    _SHELLS_OWN,
    _as_read,
    _blanked,
    _data_bodies,
    _expanded,
    _filters,
    _looks_only,
    _words,
    harms,
    may_be_shut,
    only_reads,
    only_searches,
    runs_another,
)
from app.shell.heredocs import heredocs
from app.shell.quoting import followed, hidden
from app.workspace import CLOSED, _name, as_own, far_or_device, home_of
from app.workspace.browser_profile import PROFILE_FILES, browser_own
from app.workspace.homes import CLI_FOLDERS, HOMES_OF_A_USER

# The folders of a runtime root that hold the database and the keys (`docs/reference/folders.md`),
# and what KOLONİ itself runs from: `no-hooks`, the hooks folder its own git is handed (a hook
# planted there runs unjudged), `skills` (what every agent given one reads as instructions, and
# the scripts it runs), `server-homes` (a CLI's settings, its hooks among them), `voice` (the
# graphics card's library, which KOLONİ's speech process loads) and `local-server.json` (the
# program the Server tab starts - S2 of the security re-check).
HELD = (
    "data",
    "cli-homes",
    "agy-home",
    "before-restore",
    "restore",
    "no-hooks",
    "server-homes",
    "local-server.json",
    "skills",
    "voice",
    "page",
)
_HELD = re.compile(
    r"(?i)^(?:data|cli-homes|agy-home|before-restore|no-hooks|server-homes|local-server\.json"
    r"|skills|voice|page|restore(?:[.-][\w.-]*)?)$"
)
# The database's file name, and the page key's: a word naming one runs only as a plain path landing
# outside (`_PLAIN`).
_DB = re.compile(r"(?i)koloni\.(?:db|key(?!\w))")  # (not `koloni.keys()`)
_PLAIN = re.compile(r"[\w./\\:~+=@,-]+")
# KOLONİ's own variable for its runtime root, each shell's spelling - and its bare name, as code
# reads it (`os.environ['KOLONI_RUNTIME_ROOT']`).
_VARIABLE = re.compile(
    r"(?i)\$\{koloni_runtime_root\}|\$env:koloni_runtime_root|%koloni_runtime_root%"
    r"|\$koloni_runtime_root(?!\w)"
)
_NAMED = re.compile(r"(?i)koloni_runtime_root")
# ...a held folder's or file's name after it: what it names in KOLONİ's data (`_variable_held`).
_HELD_WORD = re.compile(
    r"(?i)(?<![\w.-])(?:data|cli-homes|agy-home|before-restore|no-hooks|server-homes"
    r"|local-server\.json|skills|voice|page|restore(?:[.-][\w.-]*)?)(?![\w-])"
)
# An installed KOLONİ's data by the end of its path, which is the same on every machine: the folder
# before it may be worked out (`[Environment]::GetFolderPath(...) + '\KOLONI\runtime\...'`).
_INSTALLED_AT = re.compile(r"(?<![\w.-])koloni/runtime/([\w.-]+)")
# ...beside a held folder's name: code that builds a path into one from it.
# (a folder before the program: never past a chain's mark - `\S*` from each `|` of `a|a|a…` was
# quadratic, 1.3 s on 16 KB)
_INTERPRETER = r"(?:[^\s;&|(]*[\\/])?(?:python|py|node|deno|bun|ruby|perl|php)[\d.]*w?(?:\.exe)?"
_INTERPRETS = re.compile(f"(?i){_INTERPRETER}")
_FED = re.compile(rf"(?i)(?:^|[\s;&|(]){_INTERPRETER}\b[^\n]*?<<")
_PIPED = re.compile(rf"(?i)\|\s*{_INTERPRETER}(?:\s|$)")
# The code an interpreter is handed on the line - quoted, or a PowerShell here-string (`@'…'@`).
CODE = re.compile(
    r"""(?is)(?:^|(?<=[\s;&|(]))(?:[^\s;&|(]*[\\/])?(?:python|py|node|deno|bun|ruby|perl|php)[\d.]*w?"""
    r"""(?:\.exe)?\s+(?:-\w+\s+)*?(?:-c|-e|-p|-r|--eval|--print)\s+"""
    r"""(@'.*?\n'@|@".*?\n"@|"[^"]*"|'[^']*')"""
)
# Each quoted text of a line, in order (M1 of the third pass: a closing quote is never paired with
# the next opening one, which swallowed the command between them).
QUOTED = re.compile(r"'[^']*'|\"[^\"]*\"")
# ...that holds words (a space between two letters): a commit's message, an echo's or a search's
# words (not `".koloni "`, whose end Windows trims).
_HOLDS_WORDS = re.compile(r"\S\s+\S")
# What runs inside double quotes: a substitution.
_RUNS_IN = re.compile(r"\$\(|`")
# Quotes this look cannot pair surely: one escaped (`\"`), or doubled (`""` - cmd's and PowerShell's
# quote inside a quote): such a line is read whole.
_UNSURE_QUOTES = re.compile(r"\\[\"']|\"\"|''")
# What would split a word in a line (`_WORD`, `_PARTS`).
_SPLITS = " \t\r\n\f\v;&|()<>"
# ...each kept as a private-use character - no `\s`, no word's end (the fourth pass: `\x1f` is a
# `\s` to Python, so a quoted text was split into words all the same) - and given back before a
# path is joined (`_unmarked`).
_MARKS = str.maketrans({one: chr(0xE000 + ord(one)) for one in _SPLITS})
_UNMARKS = str.maketrans({chr(0xE000 + ord(one)): one for one in _SPLITS})
_MARKED = re.compile("[\ue000-\ue07f]")


def quotes_unsure(line: str) -> bool:
    """Whether a line's quoting cannot be read surely: a quote escaped (sh's `\\"`, PowerShell's
    backtick), doubled (cmd's and PowerShell's quote inside a quote) or left open."""
    return bool(
        _UNSURE_QUOTES.search(line)
        or re.search(r"`[\"']", line)
        or line.count('"') % 2
        or line.count("'") % 2
    )


def as_shell_splits(line: str, keep: bool = False) -> str:
    """`line` as a shell splits it into commands, for the code limits (no word lifts them): each
    quoted text that holds words one argument, `'words'` - `commands._parts` splits inside quotes,
    which fails closed for the judge, never for a limit: `git commit -m 'Add a file; rm -rf /'` is
    a commit, no sweep (`keep`: every quoted text one word, its own text with what would split it
    marked, `_MARKS` - a path with a space, a pattern `' / '`, as the data folder's look reads
    it). As it is where a part hands a line on (`runs_another`: `bash -c '...'`) or an interpreter
    is handed code (`CODE`), or PowerShell an encoded one, or the line holds a substitution: there
    quoted text runs; nor where a quote is escaped, doubled or left open (`_UNSURE_QUOTES`): read
    whole, it fails closed.
    shortcut: a quoted path with a space in it (`rm -rf "a b/../.koloni"`) is then the judge's
    alone for `.koloni` (it harms: asked) - read such a path's words if one is seen."""
    if (
        runs_another(line)
        or CODE.search(line)
        or _ENCODED.search(line)
        or _RUNS_IN.search(line)
        or _UNSURE_QUOTES.search(line)
        or re.search(r"[\"']", QUOTED.sub("", line))  # (`"KOLONİ's own"` pairs, `it's` does not)
    ):
        return line

    def one(found: re.Match[str]) -> str:
        if keep:  # (any quoted text one word: `' / '` is a pattern, `"data "` a path)
            return found[0].translate(_MARKS)
        if not _HOLDS_WORDS.search(found[0][1:-1]):
            return found[0]  # (a word of its own: `killall "a.exe"`, `'.koloni'`)
        return "'words'"

    return QUOTED.sub(one, line)


# What ends a path in a line (a word's own letters go on: `data2` is another folder).
_END = r"(?![\w.-])"
# A word of a line: between spaces, chains, groups and redirections (its quotes in it).
_WORD = re.compile(r"[^\s;&|()<>]+")
# A brace's choices (`{data,x}`), as bash opens them.
_BRACES = re.compile(r"\{([^{}]*,[^{}]*)\}")
# What an address' braces hold, one name too, and where curl writes each (`-o "#1"`); the most names
# times places that are read: past it the file is taken for KOLONİ's own.
_GLOB = re.compile(r"\{([^{}]*)\}")
_GLOBBED = re.compile(r"#\d")
MOST_GLOBBED = 2_000
# A change of folder wherever it stands in a part (M3 of the security re-check): after `(` or `{`,
# `builtin` / `command`, cmd's `/d`, a switch, a redirection after it.
_CD = re.compile(
    r"(?i)^[\s({]*(?:builtin\s+|command\s+)?(?:cd|chdir|pushd|sl|set-location|push-location)"
    r"(?:\s+(?:-\w+|/d))*\s+"
    r"((?:\"[^\"$`]*\"|'[^']*'|\$\{[^\s;&|()<>]*|[^\s;&|()<>{}])+)"
)
# A part that takes a folder whole: a recursive copy, read, search, archive, change or delete, a
# move - of a folder that holds a runtime root, a fact for the judge (`holders`), never a limit:
# `grep -r foo .` in KOLONİ's own checkout, `cp -r ~ x` (M3 of the third pass).
_OPTS = r"(?:\.exe)?(?:\s[^;&|\n]*?)?\s"
_WHOLE = re.compile(
    r"(?i)(?:^|[\s({])(?:tar|zip|7z|7za|rar|compress-archive|robocopy|xcopy|rsync|scp|find|rg|du"
    r"|tree|mv|move|move-item|mi|ren|rename|rename-item|rd|rmdir)(?:\.exe)?(?=\s|$)"
    r"|(?:^|[\s({])(?:cp|copy|copy-item|cpi|grep|egrep|zgrep|rm|del|erase|remove-item|ri|chmod"
    rf"|chown|chgrp|select-string|sls|dir|gci|get-childitem){_OPTS}(?:-[a-z]*r|-recurse"
    r"|--recursive|/s\b|/e\b)"
    rf"|(?:^|[\s({{])cp{_OPTS}-[a-z]*a"  # (cp -a: an archive copy, recursive)
    rf"|(?:^|[\s({{])ls{_OPTS}(?-i:-[a-zA-Z]*R)"  # (ls -R, not ls -r: that is a reverse sort)
)
# Home by its variables, each shell's (`~` and %USERPROFILE%: `workspace.home_of`).
_HOME = re.compile(r"(?i)^(?:\$\{?(?:home|userprofile)\}?|\$env:(?:userprofile|home))(?=$|[\\/])")
# sh's default for a variable with no value: `${XDG_DATA_HOME:-$HOME/.local/share}` (`-`, `:=`, `=`
# too); and a word that is a variable alone (`echo $VIRTUAL_ENV`).
_DEFAULTED = re.compile(r"\$\{(\w+):?[-=]([^{}]*)\}")
_BARE_VARIABLE = re.compile(r"(?i)[\"']?(?:%\w+%|\$\{?(?:env:)?\w+\}?)[\"']?")
# A variable a line reads (not cmd's: it fills a line in before it runs), and what makes it one the
# line gives a value (`_gives_anew`).
_READ_VARIABLE = re.compile(r"(?i)\$\{?(?:env:)?(\w+)")
_GIVEN = re.compile(r"(?i)\}?\s*\+?=|\s+in\b")
# PowerShell's path of two halves: `(Join-Path $env:UV_TOOL_DIR 'koloni-agent\x')`.
_JOINED = re.compile(
    r"(?i)\(\s*join-path\s+(?:-path\s+)?([^\s()]+)\s+(?:-childpath\s+)?"
    r"('[^'\n]*'|\"[^\"\n]*\"|[^\s()]+)\s*\)"
)
# A variable as each shell reads it, anywhere in a line: cmd's (cut too: `%X:~0,-9%`), PowerShell's,
# sh's (with what it does to it: `${X:-y}`, `${X%/*}`).
_AS_VARIABLE = (
    r"(?i)%(?P<cmd>{0})(?P<cut>:[^%\n]*)?%|!(?P<late>{0})(?P<late_cut>:[^!\n]*)?!"
    r"|\$\{{(?:env:)?(?P<braced>{0})\b(?P<done>[^}}\n]*)\}}?"
    r"|(?:\$(?:env:)?|\benv:|\bprintenv\s+)(?P<plain>{0})\b"
)
# What a CLI's own work names in its account's folder: its skills (their scripts), its plugins, its
# plans, its memory, the pictures it made - never its login nor its record of what was said.
# shortcut: names from memory of each CLI's layout; look at one if it is refused its own.
_ITS_OWN_USE = re.compile(
    r"(?i)[\"']?[\\/]+(?:skills|plugins|plans|memories|generated_images"
    r"|projects[\\/]+[\w.-]+[\\/]+memory)(?=[\\/\s\"');&|]|$)"
)
# ...where nothing leads from there to the folder above: in its own word (`skills/..`, `skills/.?`);
_UP = re.compile(r"\.\.|(?:^|[\\/\s\"'])\.[*?\[]")
# ...anywhere in the line by a variable or a placeholder that may hold it (`$S/..`, `{}/..`), or by
# what gives a folder's parent;
_UP_FROM_IT = re.compile(
    r"(?i)[$%}][^\s;&|<>$%}]*[\\/]\.[.*?\[]|\b(?:dirname|split-path|directoryname)\b|\.parent\b|%~"
)
# ...and by any `..` in the line where that word is the folder the line goes to, or is kept in a
# variable or a loop's (a `cd` may go there).
_GOES_THERE = re.compile(
    r"(?i)(?:\b(?:cd|chdir|pushd|sl|set-location|push-location)\b"
    r"|(?<!\S)(?:-C|--directory|--cwd|-WorkingDirectory))(?:\s*(?:/d|--|-\w+))*[\s=:]*[\"']?$"
    r"|(?:^|[\s;&|({\"'])\$?(?:env:)?\w+\s*=\s*[\"']?$|\bfor(?:each)?\b[^;]*$"
)
_PWD = re.compile(r"(?i)\b(?:old)?pwd\b")
# A change of folder with no folder: sh's and PowerShell's go home (cmd's stays - read as home).
_CD_HOME = re.compile(r"(?i)^[\s({]*(?:builtin\s+|command\s+)?(?:cd|chdir|sl|set-location)\s*$")


def _short(path: str) -> str:
    """A path's 8.3 short name on Windows (`C:\\PROGRA~1`), where it has one; else itself."""
    if sys.platform != "win32":
        return path
    buffer = ctypes.create_unicode_buffer(32768)
    if ctypes.windll.kernel32.GetShortPathNameW(path, buffer, len(buffer)):  # pyrefly: ignore[missing-attribute]  # (Windows only)
        return buffer.value
    return path


def _plain(path: str) -> str:
    """A path as places are compared here: `/` for `\\`, in any case, no trailing `/`."""
    return os.path.normpath(path).replace("\\", "/").casefold().rstrip("/")


@functools.cache
def _roots(configured: str) -> tuple[str, ...]:
    """The runtime roots (the configured one - `configured`, else `runtime` in the checkout - and
    the checkout's own), each as given, as it really is and by its short name."""
    given = [Path(configured) if configured else RUNTIME, RUNTIME]
    return tuple(
        sorted(
            {
                _plain(form)
                for one in given
                for real in (str(Path(os.path.abspath(one))), os.path.realpath(one))
                for form in (real, _short(real))
            }
        )
    )


def held(path: str, runtime: Path | None = None) -> bool:
    """Whether an absolute path is in, or is, one of a runtime root's folders that hold the database
    and the keys (`_HELD`) - by its words, nothing looked up; a wildcard in it that may open one
    (`../../d*`, `<root>/*/koloni.db`, `<parent>/r*/data`) too. The root itself is none."""
    landed = _plain(path)
    wild = glob.has_magic(landed)
    for root in _roots(_configured(runtime)):
        # (`_name`: a stream's name, a dot at the end - `data.`, `local-server.json::$DATA`)
        below = landed.removeprefix(root + "/")
        if below != landed and _HELD.match(_name(below.split("/")[0])):
            return True
        if wild and any(_matches(landed, f"{root}/{name}") for name in HELD):
            return True
    return False


def _configured(runtime: Path | None) -> str:
    """This app's runtime root as given, else as KOLONI_RUNTIME_ROOT says ("": the checkout's)."""
    return str(runtime) if runtime else os.environ.get("KOLONI_RUNTIME_ROOT", "")


def _matches(pattern: str, place: str) -> bool:
    """Whether a path with a wildcard opens `place` or a path in it: part by part, as a shell's."""
    wanted, given = place.split("/"), pattern.split("/")
    return len(given) >= len(wanted) and all(map(fnmatch.fnmatchcase, wanted, given))


def _above(path: str, roots: tuple[str, ...]) -> bool:
    """Whether an absolute path is a runtime root or a folder that holds one (`/`, a drive's top, a
    parent), or a wildcard that may open one (`<parent>/*`, `<parent>/r*`)."""
    landed = _plain(path)
    given = landed.split("/")
    for root in roots:
        wanted = root.split("/")
        if not landed or landed == root or root.startswith(landed + "/"):
            return True
        wild = glob.has_magic(landed) and len(given) <= len(wanted)
        if wild and all(map(fnmatch.fnmatchcase, wanted, given)):
            return True
    return False


def _spellings(word: str, own: str) -> list[str]:
    """A word as the shell may open it: its quotes and escapes dropped (`da''ta`), each brace's
    choice (`{data,x}`), and each piece of an option's or a form's value (`if=…`, `f=@…`) - with
    `~`, a home variable and KOLONİ's own variable read."""
    found = [re.sub(r"[\"'`^]", "", word)]
    while (braced := next((one for one in found if _BRACES.search(one)), None)) and len(found) < 64:
        found.remove(braced)
        choice = _BRACES.search(braced)
        assert choice is not None  # (`braced` has one)
        found += [
            braced[: choice.start()] + one + braced[choice.end() :] for one in choice[1].split(",")
        ]
    pieces = [piece for one in found for piece in (one, *re.split(r"[=@,]", one)) if piece]
    return [
        _VARIABLE.sub(
            lambda _found: own.replace("\\", "/"),
            _HOME.sub(lambda _found: str(Path(home_of("~"))), home_of(piece)),
        )
        for piece in dict.fromkeys(pieces)
    ]


def _filled(path: str) -> str:
    """A word with the folder each variable in it names in its place (`commands._expanded`:
    `$env:LOCALAPPDATA\\KOLONI`, `%APPDATA%\\uv`, `$XDG_DATA_HOME/x`); as it is without one. A
    default in a default is read from the inside out (`${X:-${HOME}/x}`), four deep."""
    if not re.search(r"[$%]", path):
        return path
    for _depth in range(4):
        path = _expanded(
            _DEFAULTED.sub(lambda f: f"${{{f[1]}}}" if os.environ.get(f[1]) else f[2], path)
        )
        if not _DEFAULTED.search(path):
            break
    return path


def _joined(line: str) -> str:
    """A line with each `(Join-Path a b)` written as the path it makes."""

    def one(found: re.Match[str]) -> str:
        path = "/".join(half.strip("\"'") for half in found.groups())
        return f' "{path}" ' if re.search(r"\s", path) else f" {path} "

    return _JOINED.sub(one, line)


def _unread_code(line: str) -> str:
    """The code in a line KOLONİ does not read as a shell's: an interpreter's inline code (`CODE`),
    a here-document an interpreter is handed (`python - <<'EOF'`), and a whole line piped into one
    (`echo "…" | python`)."""
    code = [found[1] for found in CODE.finditer(line)]
    fed = _FED.search(line)
    return "\n".join([*code, line if _PIPED.search(line) else line[fed.end() :] if fed else ""])


def _slashed(text: str) -> str:
    """A text as paths are looked for in it: `/` for `\\` (one, or code's escaped two), no case."""
    return re.sub(r"/+", "/", text.replace("\\", "/")).casefold()


def _spelt_in(line: str, roots: tuple[str, ...]) -> bool:
    """Whether a held folder of a runtime root is spelt out anywhere in a line's text."""
    text = _slashed(line)
    for top in roots:
        found = re.finditer(re.escape(top) + r"/([\w.-]+)" + _END, text)
        if any(_HELD.match(one[1]) for one in found):
            return True
    return False


def _variable_held(text: str) -> bool:
    """Whether KOLONİ's own variable stands before a held name in a text (`_HELD_WORD`): `Join-Path
    $env:KOLONI_RUNTIME_ROOT "data\\koloni.db"`, `os.environ['KOLONI_RUNTIME_ROOT'] + '/data/x'`."""
    named = _NAMED.search(text)
    return bool(named and _HELD_WORD.search(text, named.end()))


def _tail_held(text: str, roots: tuple[str, ...]) -> bool:
    """Whether a variable that holds a folder above a runtime root stands before the rest of the way
    to a held folder there: `Join-Path $env:LOCALAPPDATA 'KOLONI\\runtime\\data\\x'`,
    `os.environ['XDG_DATA_HOME'] + '/KOLONI/runtime/data/x'`; or, of an installed KOLONİ, whether
    that rest stands there at all (`_INSTALLED_AT`).
    shortcut: words alone that say both, in this order, are read so too (a commit's message on where
    the database lies); leave such a text out if one is refused."""
    if INSTALLED and any(map(_HELD.match, _INSTALLED_AT.findall(_slashed(text)))):
        return True
    return any(_spelt_in(after, tails) for after, _above, tails in _after_variables(text, roots))


def _after_variables(
    text: str, places: tuple[str, ...]
) -> Iterator[tuple[str, str, tuple[str, ...]]]:
    """What follows, in a text, each variable that holds a folder above one of `places`, with that
    folder (`/` at its end) and the rest of the way from there to each."""
    text = _slashed(text)
    for name, value in os.environ.items():
        if name in _SHELLS_OWN or name.casefold() not in text or not os.path.isabs(value):
            continue
        said = re.search(rf"(?<!\w){re.escape(name.casefold())}(?!\w)", text)
        above = _plain(value) + "/"
        tails = tuple(one.removeprefix(above) for one in places if one.startswith(above))
        if said and tails:
            yield text[said.end() :], above, tails


def _as_curl_names(line: str) -> str:
    """A line with a curl in it, as curl names the files it writes: `-ofile` as `-o file`, each
    `#1` as a brace of all the names in the line's braces."""
    line = re.sub(r"(\s-[a-zA-Z]{0,9}?o)(?=[^\s=])", r"\1 ", line)
    names = dict.fromkeys(re.sub(r"[\"']", "", ",".join(_GLOB.findall(line))).split(","))
    many = len(names) * len(_GLOBBED.findall(line)) > MOST_GLOBBED
    every = ".koloni/worktrees/x" if many else ",".join(names)
    return _GLOBBED.sub(lambda _found: f"{{{every},}}", line) if any(names) else line


def _places(
    line: str, root: Path | None, own: str, really: dict[str, str]
) -> Iterator[tuple[str, str, str, str | None]]:
    """Each word of a line's parts as the shell may open it (`_spellings`; a quoted text that holds
    words one word, `as_shell_splits`), with where it lands - joined to where its part works (`root`
    and each `cd` wherever it stands; None: a relative word where neither is known) - as (part, the
    word as written, as spelt, landing); and after each `cd`, (part, "", "", the folder it moves
    to). After a `cd` the part works both in the folder as written and where it really is
    (`_really`): a shell resolves a later `..` by the one or the other (Windows' by the written
    path, `cd l1; type ..\\..\\x`), so each landing is yielded for both. Blocking. Where the line
    is read whole (`as_shell_splits`: quoted text that may run), its quoted texts as words are read
    too - a quoted path with a space: `builtin cd "<root>"; cat data/*`. `really`: `_really`'s
    answers for this one line (links change: never kept longer); past MOST_HERES readings one is
    yielded as (CUT, "", "", None), and the rest is read in the first MOST_HERES alone. The
    files a curl writes are read as it names them (`_as_curl_names`)."""
    if re.search(r"(?i)\bcurl\b", line):
        line = _as_curl_names(line)
    read = as_shell_splits(line, keep=True)
    readings = (
        [read] if read != line else [line, QUOTED.sub(lambda f: f[0].translate(_MARKS), line)]
    )
    for reading in dict.fromkeys(readings):
        yield from _places_of(reading, root, own, really)
        if re.search(r"[$%]", reading):  # (`$HOME` is a folder's own name to cmd, `%X%` to sh)
            yield from _places_of(reading, root, own, really, _filled)


# The most folders a part is read in after `cd`s (`_places_of`: as written and as it really is),
# and what `_places` yields where a line goes past them (`lost`).
MOST_HERES = 8
CUT = "\0cut"


def _places_of(
    line: str,
    root: Path | None,
    own: str,
    really: dict[str, str],
    cd_to: Callable[[str], str] = str,
) -> Iterator[tuple[str, str, str, str | None]]:
    """`_places` of one reading of a line; `cd_to`: how the variables in a `cd`'s folder are read,
    as written or `_filled`."""
    # (where the part works: as written, and where it really is - each `cd` adds the second)
    heres: Sequence[str | None] = [os.path.abspath(root) if root is not None else None]
    # (sh's escaped space - `My\\ Koloni` - is a space of the word's own, as a quoted one is)
    marked = line.replace("\\ ", " ".translate(_MARKS))
    for part in _PARTS.split(marked):
        for word in _WORD.findall(part):
            for spelt in _spellings(word, own):
                written = spelt.translate(_UNMARKS)  # (a quoted path with a space: one path)
                # (as written too: the line may give the variable another value)
                for path in dict.fromkeys((written, _filled(written))):
                    if sys.platform == "win32":  # (it trims a name's trailing spaces: `"data "`)
                        path = re.sub(r" +(?=[\\/]|$)", "", path)
                    for here in heres:
                        known = here is not None or os.path.isabs(path)
                        yield part, word, spelt, os.path.join(here or "", path) if known else None
        if heres[0] is not None and (moved := _CD.match(part)):
            to = cd_to((_spellings(moved[1], own) or [""])[0].translate(_UNMARKS))
            # (each as a shell reads `..` in it: by its words - `src/..` is the folder itself -, and
            # where it really lands, the link first - POSIX's `cd -P r/..` is the target's parent)
            joined = [os.path.join(here or "", to) for here in heres]
            written = [os.path.normpath(one) for one in joined]
            found = list(dict.fromkeys([*written, *(_really(one, really) for one in joined)]))
            if len(found) > MOST_HERES:
                yield CUT, "", "", None
            heres = found[:MOST_HERES]
            for here in heres:
                yield part, "", "", here
        elif heres[0] is not None and _CD_HOME.match(part):
            heres = [home_of("~")]


def _climbs(line: str, found: re.Match) -> bool:
    """Whether a line may go up from the folder its variable (`found`) names: by the word the
    variable stands in, or where that is the folder it goes to (`_UP`, `_UP_FROM_IT`)."""
    before = line[: found.start()]
    if quotes_unsure(line) or _GOES_THERE.search(before):
        return bool(_UP.search(line) or _PWD.search(line) or _UP_FROM_IT.search(line))
    quote = ""  # (the one it stands in: the word goes on to its end)
    for one in re.findall(r"[\"']", before):
        quote = "" if one == quote else quote or one
    word = re.compile(
        (rf"[^{quote}]*{quote}?" if quote else "") + r"(?:\"[^\"]*\"|'[^']*'|[^\s;&|()<>\"'])*"
    ).match(line, found.end())
    return bool(word and _UP.search(word[0]) or _UP_FROM_IT.search(line))


def _written_out(line: str) -> str:
    """A line of a CLI's with the folders KOLONİ gave it (`CLI_FOLDERS`: agy's home among the other
    agents', an account's folder) in place of their variables - but where it names the CLI's own
    skills, plugins, plans or memory in its account's (`_ITS_OWN_USE`), and climbs nowhere
    (`_climbs`).
    shortcut: a variable read another way (`eval`, `${!h}`, code's `os.environ`) is not seen; read
    it here if one is met."""
    if not (given := CLI_FOLDERS.get()):
        return line

    def folder(found: re.Match) -> str:
        said = found.groupdict()
        name = str(said["cmd"] or said["late"] or said["braced"] or said["plain"]).upper()
        # (cut or changed, but for sh's default, it is another folder's)
        changed = said["cut"] or said["late_cut"] or (said["done"] or "").strip()
        own = (
            name not in HOMES_OF_A_USER
            and (not changed or re.match(r":?[-=+?]", said["done"] or ""))
            and _ITS_OWN_USE.match(line, found.end())
            and not _climbs(line, found)
        )
        return found[0] if own else given[name]

    return re.sub(_AS_VARIABLE.format("|".join(map(re.escape, given))), folder, line)


def reaches(line: str, root: Path | None = None, runtime: Path | None = None) -> bool:
    """Whether a line (`with_cwd`'s: its folder's `cd` first) reaches KOLONİ's own data (`held`, of
    this app's `runtime`, else as KOLONI_RUNTIME_ROOT says; and the checkout's own): such a
    folder's path, or the root's, spelt anywhere in its text; a word that, as the shell may open it
    and joined to where its part works (`_places`), lands in one or is the root; a `cd` to one,
    where it really lands too; the database's name, or the page key's, in a word that is no plain
    path (`_PLAIN`: a wildcard, a variable - a quoted text of words is one) or in code the line
    hands an interpreter (`_unread_code`), and KOLONİ's variable's name there. The folders KOLONİ
    gave the CLI whose line it is (`CLI_FOLDERS`) are read where their variables stand
    (`_written_out`)."""
    line = _written_out(line)
    configured = _configured(runtime)
    code = _unread_code(line)
    roots = _roots(configured)
    if _DB.search(code) or _variable_held(line) or _spelt_in(line, roots):
        return True
    if _tail_held(line, roots):
        return True
    really: dict[str, str] = {}
    for _part, _word, spelt, landed in _places(line, root, configured or str(RUNTIME), really):
        # (a word the shell builds or widens naming the database - a quoted text of words: none)
        if spelt and _DB.search(spelt) and not (_PLAIN.fullmatch(spelt) or _MARKED.search(spelt)):
            return True
        if landed is not None and (
            held(landed, runtime) if spelt else held(_really(landed, really), runtime)
        ):
            return True
    return False


def holders(
    line: str,
    root: Path | None = None,
    runtime: Path | None = None,
    lost: list | None = None,
    itself: bool = False,
) -> list[str]:
    """The words of a line that name a runtime root, or a folder that holds one (`_above`), where a
    part that takes folders whole (`_WHOLE`: a recursive copy, search, archive, delete, a move)
    TAKES it (`taken.taken`: a source, an archive's member, a searched or walked path, a delete's
    target - never a destination, an extract's folder, a pattern) - the judge's to weigh
    (`command_facts.HOLDS_DATA`), as `reaches` reads them. Where the line's `cd`s lead to more
    folders than are read (`MOST_HERES`), True goes into `lost`. `itself`: a runtime root alone,
    never a folder above it (`command_facts.takes_root`)."""

    def named(path: str) -> bool:
        return _plain(path) in roots if itself else _above(path, roots)

    configured = _configured(runtime)
    roots, own = _roots(configured), configured or str(RUNTIME)
    taken_of: dict[str, list[str]] = {}
    found, really = [], {}
    for part, word, spelt, landed in _places(line, root, own, really):
        if part == CUT and lost is not None:
            lost.append(True)
        # (a lone `\` is sh's escape of a `;` - `find . -exec cat {} \;` - far more often than
        # cmd's top of the drive)
        if spelt in ("", "\\") or landed is None:
            continue
        if part not in taken_of:  # (once a part: each word anew took 18 s on a line of 4 KB)
            taken_of[part] = taken.taken(_WORD.findall(part)) if _WHOLE.search(part) else []
        if word in taken_of[part] and (named(landed) or named(_really(landed, really))):
            found.append(spelt.translate(_UNMARKS))
    return list(dict.fromkeys(found))


def root_in_code(line: str, runtime: Path | None = None) -> bool:
    """Whether a runtime root itself - no path below it - is spelt in code a line hands an
    interpreter (`shutil.rmtree(r'<root>')`)."""
    code = _slashed(_unread_code(line))
    roots = _roots(_configured(runtime))
    return any(re.search(re.escape(top) + r"/?(?![\w./-])", code) for top in roots)


def _really(path: str, known: dict[str, str] | None = None) -> str:
    """Where a path really is (a link `r` to the runtime root: `cd r; cat data/koloni.db`), as
    written where it is not there or is a share's or a device's - never looked up; `known`: the
    answers of this one line so far, kept in it. Blocking."""
    if known is not None and path in known:
        return known[path]
    real = path
    if not far_or_device(path) and os.path.exists(path):
        # (a path that is not there leads nowhere: realpath of a deep one is slow)
        with contextlib.suppress(OSError, ValueError):
            real = os.path.realpath(path)
    if known is not None:
        known[path] = real
    return real


# KOLONİ's own code (the owner, 31 Dec 2026: no command changes it, at any level): its checkout,
# venv with it. A line KOLONİ reads as only a read is none (`_only_looks`: judged at Full auto as
# any outside read) - of a file that holds secrets (`.env`) it is. The runtime root in it is none
# but its held folders (`held`; the owner, 24 Dec).


@functools.cache
def _code() -> tuple[str, ...]:
    """KOLONİ's code folder (its checkout), as `_roots` compares a root: as given, as it really
    is, by its short name."""
    real = (str(REPO_ROOT), os.path.realpath(REPO_ROOT))
    return tuple(sorted({_plain(form) for one in real for form in (one, _short(one))}))


@functools.cache
def _interpreters() -> frozenset[str]:
    """The Python KOLONİ runs on, as `_plain` spells it: running it by its full path reaches no
    more of KOLONİ than a bare `python` on a PATH that holds it does (what it then runs is read
    as any line) - its venv's other files stay KOLONİ's own."""
    found = {sys.executable, getattr(sys, "_base_executable", "") or sys.executable}
    plain = {_plain(form) for one in found for form in (one, os.path.realpath(one))}
    return frozenset({*plain, *(one.removesuffix(".exe") for one in plain)})  # (as typed, too)


def _catalogues(runtime: Path | None) -> list[str]:
    """The user's own catalogue as an installed KOLONİ has it, in its data folder (`llm.catalog`):
    held as a checkout's, which lies in its code folder. None in a checkout."""
    roots = _roots(_configured(runtime)) if INSTALLED else ()
    return [f"{root}/{OWN_CATALOGUE}" for root in roots]


def code_at(path: str, runtime: Path | None = None) -> str | None:
    """Where in KOLONİ's code folder an absolute path is: its path from the folder's top ("" the
    top itself), None out of it, in a runtime root there, or for the Python KOLONİ runs on. By its
    words; a link is the caller's."""
    landed = _plain(path)
    if landed in _interpreters():
        return None
    if landed in _catalogues(runtime):
        return OWN_CATALOGUE
    for top in _code():
        if landed != top and not landed.startswith(top + "/"):
            continue
        inner = (one for one in _roots(_configured(runtime)) if one.startswith(top + "/"))
        if not any(landed == one or landed.startswith(one + "/") for one in inner):
            return landed[len(top) + 1 :]
    return None


def _code_in(code: str, runtime: Path | None) -> bool:
    """Whether KOLONİ's code folder is spelt out in code a line hands an interpreter
    (`_unread_code`), or named by a variable and the rest of the way (`_after_variables`): what that
    does there KOLONİ cannot read as only a read."""
    text = _slashed(code)
    for after, above, tails in _after_variables(code, _code()):
        for tail in tails:
            # (a path, never a bare word that is the folder's name)
            rest = rf"(?<![\w./-])(/?)({re.escape(tail)}(?:/[^\s'\"`,;)]*)?)(?![\w.-])"
            for found in re.finditer(rest, after):
                if "/" in found[0] and code_at(above + found[2], runtime) is not None:
                    return True
    return any(
        code_at(found[0], runtime) is not None
        for top in (*_code(), *_catalogues(runtime))
        for found in re.finditer(re.escape(top) + r"(?:/[^\s'\"`,;)]*)?" + r"(?![\w.-])", text)
    )


# What a path in KOLONİ's code folder is written as where a part is read again (`_only_looks`), and
# git told to work in it: as in the folder it runs in.
_AS_FOLDER = "koloni-folder"
_GIT_IN = re.compile(rf'(?i)^(\s*git(?:\.exe)?)\s+-C\s+"{_AS_FOLDER}[^"]*"')


# A move, rename, copy or extract, which a folder's bare name may be the target of.
_REPLACES = re.compile(
    r"(?i)\s*(?:mv|move|move-item|mi|ren|rename|rename-item|rni|cp|copy|copy-item|cpi|xcopy"
    r"|robocopy|rsync|tar)(?:\.exe)?\s"
)


# A command that goes on over its line's end: `rm -rf \\`, a backtick, PowerShell's `rm a,`, `$d =`.
# With its next line read as a command of its own, `ls <folder>` there was a look (1 Jan 2027).
_ENDS_OPEN = re.compile(r"(?:[\\`^]|(?<=[,=+]))[ \t]*\r?\n")
# ...and a text handed to what runs its words.
_XARGS_FED = re.compile(r"(?i)(?<![\w.-])xargs(?![\w.-])[^\n]*<<")


def _both_ways(line: str) -> tuple[str, ...]:
    """A line as it stands, and with each command that goes on over a line's end on one
    (`_ENDS_OPEN`): which sign does so is each shell's own, and which shell is not known."""
    return tuple(dict.fromkeys((line, _ENDS_OPEN.sub(" ", line))))


def _hands_on(line: str) -> bool:
    """Whether a line that looks at KOLONİ's code may do more with what it read or named: a pipe
    into anything but a filter (`ls <checkout>/app | xargs rm`), or a value filled in as it runs
    (`; rm $_`; not `$?`, a number; nor a folder of this machine's by its variable, `$HOME/x`, but
    where the line may give that one another value: its name stands there by itself too)."""
    handed = re.search(r"\$(?!\?)", _filled(line)) or _XARGS_FED.search(line)
    return bool(handed) or _gives_anew(line) or _piped_on(line)


def _gives_anew(line: str) -> bool:
    """Whether a line may give a variable it reads another value: `read HOME; rm $HOME` (not where
    the name is a folder's in a path: `/home/me`)."""
    names = {found[1] for found in _READ_VARIABLE.finditer(line)}
    rest = _READ_VARIABLE.sub(
        lambda found: found[0] if _GIVEN.match(line, found.end()) else " ", line
    )
    name = f"(?:{'|'.join(map(re.escape, names))})"
    return bool(names) and bool(
        re.search(rf"(?i)(?<![\w\\/]){name}(?!\w)|(?<=[\\/]){name}(?![\w\\/])", rest)
    )


def _piped_on(line: str) -> bool:
    """Whether a line pipes what it read into anything but a filter."""
    chains = (one.split("|") for one in _CHAIN.split(as_shell_splits(line, keep=True)))
    return not all(_filters(stage) for _first, *rest in chains for stage in rest)


def _only_looks(part: str, words: list[tuple[str, str, str]]) -> bool:
    """Whether a part of a line only reads KOLONİ's code folder. `words`: each word of it that
    lands there, as written and as spelt, with where (`code_at`). Read again with each full or
    climbing path written as a plain folder's (`koloni-folder`): a plain read (`only_reads`: no
    secret file, nothing taken whole), or a search of a folder below the top (its
    `.env`). Never a wildcard (PowerShell's `*` takes `.env` too)."""
    below = True
    for word, spelt, rel in words:
        if glob.has_magic(word) or glob.has_magic(rel):
            return False
        path = _filled(spelt.translate(_UNMARKS))
        if not (os.path.isabs(path) or ".." in re.split(r"[\\/]", path)):
            below = False  # (a word of a line at work there: as it stands)
            continue
        if re.search(r"[=@,{]", _filled(word)):
            return False  # (an option's value, a list: `--output=<checkout>/x` is no plain path)
        part = part.replace(word, f'"{_AS_FOLDER}/{rel}"' if rel else f'"{_AS_FOLDER}"', 1)
        below = below and rel.split("/")[0] not in ("", ".git")  # (its config may hold a token)
    plain = _GIT_IN.sub(r"\1", part.translate(_UNMARKS)).strip()
    # (`harms`: a search of a secret file, or of `.git`)
    return only_reads(plain) or below and only_searches(plain) and not harms(plain)


# A wildcard for a folder right in `.koloni`; of stars alone only onto a profile's own name (else
# that is all of it: the judge's).
_BELOW_KOLONI = re.compile(r"(?<=/\.koloni/)(?!\*+/(?!profile))[^/]*[*?\[][^/]*(?=/)")


def _globbed(found: re.Match[str]) -> str:
    """`browser` for a wildcard that takes it: `.koloni/b*/profile-a/Cookies`."""
    return "browser" if fnmatch.fnmatchcase("browser", found[0]) else found[0]


def _opened(line: str) -> str:
    """A line with what a shell is handed in quotes as lines of its own (`sh -c 'cd .koloni; rm -rf
    copies'`); as it is where it runs no other program."""
    if not runs_another(line):
        return line
    return QUOTED.sub(
        lambda found: f"\n{found[0][1:-1]}\n" if _HOLDS_WORDS.search(found[0]) else found[0], line
    )


def _opens_profile(part: str, landed: str) -> bool:
    """Whether a word of a part that lands there opens KOLONİ's browser profile (`browser_own`), or
    takes the profiles' own folder whole (`grep -r x .koloni/browser`)."""
    plain = _BELOW_KOLONI.sub(_globbed, _plain(landed))
    whole = plain.endswith("/.koloni/browser") and _WHOLE.search(part)
    return bool(whole) or browser_own(plain.split("/"))


def reaches_own(line: str, root: Path | None = None, runtime: Path | None = None) -> bool:
    """Whether a line (`with_cwd`'s) may change KOLONİ's own code (`code_at`), reads a secret file
    there, or reaches its agents' browser profile in a project's `.koloni` (`browser_own`: cookies
    and saved logins): a word that, as the shell may open it and joined to where its part works
    (`_places`), lands there, in a part that does more than look (`_only_looks`); or the code
    folder spelt in code the line hands an interpreter, as the data folder is read there. The
    folder itself: by a path (`git -C <checkout>`) or in a part that harms or moves (`rm -rf
    Koloni`, `_REPLACES`), never a word that is its name (`git commit -m Koloni`) - nor one that is
    a variable alone (`echo $VIRTUAL_ENV`), unless it is taken whole (`grep -r x $X`)."""
    return any(_own_reached(one, root, runtime) for one in _both_ways(line))


def _own_reached(line: str, root: Path | None, runtime: Path | None) -> bool:
    """`reaches_own`, of one way to read a line."""
    line = _joined(line)
    if _code_in(_unread_code(line), runtime):
        return True
    configured = _configured(runtime)
    really: dict[str, str] = {}
    if (opened := _opened(line)) != line and any(
        spelt and landed and _opens_profile(part, landed)
        for part, _word, spelt, landed in _places(
            opened, root or _NOWHERE, configured or str(RUNTIME), really
        )
    ):
        return True
    parts: dict[str, list[tuple[str, str, str]]] = {}
    for part, word, spelt, landed in _places(line, root, configured or str(RUNTIME), really):
        if landed is None or spelt in ("", "\\"):  # (a `cd` alone; sh's escape of a `;`)
            continue
        if _opens_profile(part, landed):
            return True
        rel = code_at(landed, runtime)
        if rel is None and word.startswith(("-", "/")) and _code_in(word, runtime):
            return True  # (an option that holds the path: PowerShell's `-Path:<checkout>\\x`)
        if rel is None or _CD.match(part):
            continue
        named = not rel and spelt != "." and not re.search(r"[\\/]", spelt)
        if _BARE_VARIABLE.fullmatch(word):
            named = not _WHOLE.search(part)
        if named and not (_REPLACES.match(part) or harms(part, False)):
            continue
        parts.setdefault(part, []).append((word, spelt, rel))
    return bool(parts) and (
        _hands_on(line) or any(not _only_looks(part, words) for part, words in parts.items())
    )


def _names_koloni(part: str) -> bool:
    """Whether a part of a path is `.koloni` as a shell may open it: any case, a stream or an
    option before or after it (`-Path:.koloni`, `-o.koloni`), a wildcard with a letter or a dot of
    its own that takes it, its short name."""
    for one in part.split(":"):
        name = re.sub(r"^-\w(?=\.)", "", one).rstrip(" .").casefold()
        wild = re.search(r"[*?\[]", name) and re.search(r"[a-z.]", name)
        if (
            name == ".koloni"
            or re.match(r"koloni~\d", name)
            or wild
            and fnmatch.fnmatchcase(".koloni", name)
        ):
            return True
    return False


def _tops(root: Path) -> set[str]:
    """The folder a line works in as `_plain` spells it: as given, as it really is, by its short
    name, and as Git Bash writes a drive's (`/c/...`)."""
    given = (str(root), os.path.realpath(root))
    tops = {_plain(form) for one in given for form in (one, _short(one))} - {""}
    return tops | {f"/{top[0]}{top[2:]}" for top in tops if top[1:2] == ":"}


def _in_koloni(path: str, root: Path) -> list[list[str]]:
    """What follows each part of an absolute path that is `.koloni` (`_names_koloni`), any project's
    - but not in the working copy the line runs in (`root`), nor that copy itself, which stands in
    one: it is the agent's; [] in the list: the folder itself."""
    landed = _plain(path)
    # (off Windows `\..` is left in it: a name to sh, a climb to PowerShell - read as both)
    climbed = _koloni_parts(_plain(landed), root) if "/.." in landed else []
    return [*_koloni_parts(landed, root), *climbed]


def _koloni_parts(landed: str, root: Path) -> list[list[str]]:
    """`_in_koloni`, of a path as `_plain` gives it."""
    # (wherever it stands in a word: `PYTHONPATH=<copy>`, `r'<copy>'` - its `..` are resolved)
    for top in _tops(root):
        landed = re.sub(re.escape(top) + r"(?![\w.-])", "", landed)
    landed = landed.lstrip("/")
    parts = landed.split("/")
    # (a wildcard with no dot of its own only at the top: `src/*i` is no `.koloni`)
    return [
        parts[at + 1 :]
        for at, part in enumerate(parts)
        if _names_koloni(part) and (not at or not glob.has_magic(part) or part[0] == ".")
    ]


def shut(path: str, root: Path) -> bool:
    """Whether an absolute path is KOLONİ's own in a `.koloni` - the agents' working copies, their
    browser's profile (`workspace.CLOSED`) -, or may be (`may_be_shut`), by its words.
    `.koloni/*` is all of it: `takes_koloni`'s."""
    return any(
        after and after[0].strip("*") and may_be_shut(_name(after[0]))
        for after in _in_koloni(path, root)
    )


# One of `CLOSED` joined on to `.koloni` as the line runs, by a variable that holds it
# (`X=.koloni; rm -rf $X/copies`), by a climb from a built place, or by a call; and in code.
# shortcut: a line that builds `.koloni` itself, or the closed name, is not seen - as a secret's.
_SHUT_NAMES = "(?:" + "|".join(CLOSED) + r")(?![\w.-])"
_KOLONI = r"(?:\.koloni|koloni~\d)"
# (each from the line's start, its first `.koloni` atomic: a long line is read once, not per name)
_FIRST = r"\A(?>.*?"
_BUILT_SHUT = [
    re.compile(rf"(?is){one}{_SHUT_NAMES}")
    for one in (
        rf"{_FIRST}{_KOLONI}(?:[\\/][\w\\/.-]*\.\.)?[\\/]*(?![\w.\\/-]))"
        r".*(?:[)}%]|\$[\w:]+)[\\/]+",
        rf"{_FIRST}{_KOLONI})(?>.*?[)}}%$]).*\.\.[\\/]+",
        # (from where its `cd` stands: `$(dirname "$PWD")/copies`)
        rf"{_FIRST}{_KOLONI})(?>.*?(?:dirname|-parent|pwd%)).*[)}}][\\/]+",
        rf"(?:join-path|combine\()[^;|&\n]{{0,200}}{_KOLONI}"
        r"(?:[\\/]*[\s,]+|[^\s,]{0,200}+[\s,]+(?:\.\.[\\/]+)+)",
        rf"{_KOLONI}[\\/]+`\w+ ",
    )
]
_CODE_SHUT = re.compile(rf"(?i)[\"'\\/]{_SHUT_NAMES}")
# A PowerShell literal here-string written to a file: text, whatever it speaks of.
_WRITTEN = re.compile(
    r"(?is)@'\r?\n.*?\n'@(?=\s*\|\s*(?:set-content|add-content|out-file|sc|ac)\b)"
)
# What keeps a here-document as text: a file, a message. Not `git apply`: it writes.
_KEEPS_TEXT = re.compile(r"\s*(?:cat|tee|gh|git\s+(?:commit|tag|notes))\s")
# What only says its words: a path among them is text, but what stands after a redirection.
_SAYS = re.compile(r"(?i)^\s*(?:echo|printf|write-output|write-host)\s[^>]*")


# What is no path in a line of plain statements (`_plain_said`; 29 Dec 2026: a Tester's look at its
# own server was refused for `"--- file ../people.json"`). Text a statement only prints: quoted
# texts alone (never one with a variable), or an echo's.
_TEXT = r"""(?:"[^"$]*"|'[^']*')"""
_PRINTED = re.compile(
    rf"(?i)\s*(?:(?:echo|printf|write-output|write-host)(?:\s+{_TEXT})+|{_TEXT})\s*"
)
# An address of this machine, a variable set to one, and a fetch.
_ADDRESS = r"(?i:https?://(?:127\.0\.0\.1|localhost)(?::\d+)?)"
_SET_ADDRESS = re.compile(rf"\s*(?:\$(\w+)\s*=\s*|(\w+)=)([\"']?){_ADDRESS}/?\3\s*")
_FETCH = re.compile(
    r"(?i)\s*(?:\$\w+\s*=\s*)?(?:curl|invoke-webrequest|iwr|invoke-restmethod|irm)(?:\.exe)?\s"
)
# (an address after any other option may be a file's name: `-o`, `-T`, `-OutFile`)
_TAKES_NO_FILE = re.compile(
    r"-[sSifLkvIgG]+|--(?:silent|show-error|include|fail|location|head|globoff|path-as-is|url)"
    r"|-(?i:uri)"
)
# (nor after an option's plain value; one that may be an option itself, were the first one a value
# too, is none: `-A -w "-o"`)
_VALUE_GIVEN = re.compile(
    r"\s(?:-[sSifLkvIgG]*[XdwomHbcuAe]|--(?:request|data|write-out|output|max-time|header|cookie"
    r"|cookie-jar|user|user-agent|referer))\s+"
    r"(?:\"(?![-@])(?:[^\"$`%]|%\{)*\"|'(?![-@])(?:[^'%]|%\{)*'|[\w./][\w./=:-]*)\s+$"
)
# A statement that sets a variable: what is left without it is what it runs.
_SETS = re.compile(rf"^\s*(?:\$\w+\s*=|\w+=(?:{_TEXT}|[\w./:]*)\s*$)")
# What may take back what a statement prints: a block, a call; the last word.
_TAKEN_BACK = re.compile(r"[(){}]")
_LAST_WORD = re.compile(r"\$[_$^]")
# What may leave a statement out: with one in a line no variable's value is known.
_MAY_SKIP = re.compile(r"(?i)(?<![\w-])(?:if|case|for|foreach|while|until|switch|do)(?![\w-])")
# What a statement may go on after, over a line's end: an operator (not `&&`, `||`).
_GOES_ON = re.compile(r"(?:[^\w\"'\s;&|]|(?<!&)&|(?<!\|)\||\s-\w+)\s*$")


def _plain_said(line: str) -> str:
    """A line with each text it only prints made one word (`_MARKS`) and each address of this
    machine that a fetch asks left out, for the look for paths into a `.koloni` alone. As it is
    where a shell's quoting is not followed, or where text may be handed on: a part that runs
    another program (`runs_another`, each `$x =` aside) or pipes into anything but a filter, a
    block, a rename.
    shortcut: a line over `quoting.MOST` characters or with a `\\` in it, an address with a second
    `&name=`, and a lone `"../x"` (sh runs that file) are read as before; read them if met."""
    bare = QUOTED.sub("", line)
    if not followed(line) or _TAKEN_BACK.search(bare) or _LAST_WORD.search(line):
        return line
    ends = [found.end() for found in re.finditer(r"&&|\|\||[;\n]", hidden(line))]
    pieces = [line[a:b] for a, b in zip([0, *ends], [*ends, len(line)], strict=True)]
    said = [re.sub(r"(?:&&|\|\||[;\n])$", "", piece) for piece in pieces]
    if _RENAMES.search(line) or runs_another("; ".join(_SETS.sub("", one) for one in said)):
        return line
    known, done = _ADDRESS, ""
    for piece, one in zip(pieces, said, strict=True):
        if name := not _MAY_SKIP.search(bare) and _address_set(line, one, done):
            known += rf"|\${name}"
        if _PRINTED.fullmatch(one) and not _GOES_ON.search(done):
            piece = QUOTED.sub(lambda text: text[0].translate(_MARKS), piece)
        elif _FETCH.match(one):
            piece = _blanked(piece, _asked(one, known))
        done += piece
    return done


def _address_set(line: str, one: str, before: str) -> str:
    """The variable that a statement `one` of a line sets to an address of this machine, "" for
    none: where it runs whatever ran `before` it (after no `&&`, `||`, `|`), and the line names it
    nowhere else but to read it (`read b`, `$b += x`: not so; curl's `-b` is no name)."""
    if not (found := _SET_ADDRESS.fullmatch(one)) or before.rstrip().endswith(("&", "|")):
        return ""
    name = found[1] or found[2]
    named = re.finditer(rf"(?i)(\$?)(?<![\w-]){name}(?!\w)(\s*[-+*/%?]*=)?", line)
    return name if sum(1 for at in named if at[2] or not at[1]) == 1 else ""


def _asked(fetch: str, known: str) -> Iterator[tuple[int, int]]:
    """Where a fetch's own addresses (`known`) stand in it: before its first `|`, `&`, `<` or `>`,
    and right after the fetch's name, an option that names no file (`_TAKES_NO_FILE`) or one with
    its value (`_VALUE_GIVEN`: that is looked at itself). None with a `{` or `[`: curl may name the
    files it writes by what they hold (`-o "#1"`)."""
    address = re.compile(rf"[\"']?(?:{known})(?=[/?\"'])[^\s|<>{{}}\[\]]*")
    # (a `<` or `>` in quotes ends it too: no more is let off)
    stage = fetch[: len(re.split(r"[|&<>]", hidden(fetch))[0])]
    # (each quoted text, and each address with no quotes)
    for found in re.finditer(rf"{QUOTED.pattern}|(?:{known})[\w./?=%-]*", stage):
        start, end = found.span()
        if not address.fullmatch(found[0]) or not (stage[start - 1] + stage[end:][:1]).isspace():
            continue
        before = stage[:start].split()[-1].strip("\"'")
        named = _FETCH.fullmatch(stage[:start].rstrip() + " ")
        if named or _TAKES_NO_FILE.fullmatch(before) or _VALUE_GIVEN.search(stage[:start]):
            yield start, end


# Where a line works where no folder is told (`reaches_shut`): a place of no project.
_NOWHERE = Path(os.path.abspath(os.sep), "no-folder")


# What may take up, in the same line, a text a part of it wrote (`_written_later`): a shell, a
# group's or a substitution's output; what may stand before a program.
_TAKES_UP = re.compile(
    r"(?i)(?<![\w.-])(?:(?:ba|z|da|k)?sh|wsl|pwsh|powershell|cmd|eval|source|exec|xargs|alias)"
    r"(?:\.exe)?(?![\w./-])|(?:^|[;&|\n])\s*\.\s"
)
_GROUPED = re.compile(r"[(){}`]|(?:^|[;&|\n])\s*(?:done|fi|esac)(?![\w-])")
_LEADS = re.compile(r"\w+=.*|time|env|nohup|command|sudo|nice|timeout|\d+\w?|-\S+")


# A call that only gives a place, and runs nothing it is handed: `$(cygpath -m "$PWD")`.
_PLACE_CALL = re.compile(
    r"\$\((?:mktemp|cygpath|pwd)(?![\w./-])"
    r"(?:[^()'\"`\\;&|<>\n]|\"[^()'\"`\\;&|<>\n]*\"|'[^()'\"`\\;&|<>\n]*')*\)"
)


def without_written(line: str, root: Path | None) -> str:
    """A line without the here-documents' bodies that are only text, for the looks for a stop: one
    a file or a message keeps, one an interpreter is handed (`p.kill()` in it is the judge's to
    read, as in `node -e`); a body a shell runs, or may later in the line, or that is not read
    surely stays (`_written_later`).
    shortcut: a file handed on by its name to what is no shell there (`make -f x`, `find -exec`,
    `fish x`) is the judge's; a here-string (`Set-Content x.mjs @'...'@`) is read as before."""
    own = _from_own(line, root) if root else line
    text = own  # (each such call a variable of its length: the quotes' readings follow none)
    while (less := _PLACE_CALL.sub(lambda one: "$" + "_" * (len(one[0]) - 1), text)) != text:
        text = less
    spans = _written_later(text, [], every=True)
    return _blanked(own, spans) if spans else line


def _written_later(
    line: str, bodies: list[tuple[int, int]], every: bool = False
) -> list[tuple[int, int]]:
    """Where the here-documents stand that a later part of their line writes as text: `mkdir -p t &&
    cat > t/a.js <<'EOF'` (one that begins its line: `bodies`, found already). It is a
    file's content, as a file tool's is; what then runs the file is another matter (the judge is
    shown this line whole). None where KOLONİ does not follow the line's quotes, or where the line
    may take the text up itself: a shell in it (`_TAKES_UP`), a group (`_GROUPED`), the file run by
    its path. `every` (`without_written`): one that begins its line, one a message keeps and one an
    interpreter is handed too; none where the line runs anything by a path or a variable but an
    interpreter (`$T`, `./x`: it may be the file, by another name)."""
    spans: list[tuple[int, int]] = []
    names: set[str] = set()
    past = 0  # (a `<<` in another's body is that one's text)
    for head, at, mark, start, end, quoted in heredocs(line):
        if at < past:
            continue
        past = end
        read = _blanked(head, [mark])  # (the quotes' readings follow no `<<`)
        bare = re.sub(r"\d?>&\d|&>", lambda found: "_" * len(found[0]), hidden(read))
        joins = [(0, 0), *(join.span() for join in re.finditer(r"&&|\|\||;", bare))]
        first = max(after for _before, after in joins if after <= mark[0])
        last = min((before for before, _after in joins if before > mark[0]), default=len(head))
        words = _words(read[first:last].strip())
        keeps = words[:1] in (["cat"], ["tee"]) and first
        fed = False
        if every:
            leads = list(itertools.takewhile(_LEADS.fullmatch, words))
            led = " ".join(words[len(leads) :][:1]).strip("'\"")
            keeps = _KEEPS_TEXT.match(read, first)
            # (after a lead's option, the word may be its value: `env -u python csh`)
            fed = not any(lead.startswith("-") for lead in leads) and _INTERPRETS.fullmatch(led)
        if (
            (keeps or fed)
            and followed(read)
            # (an interpreter's output is not the text: what stands after its `<<` is `rest`'s)
            and not re.search(r"(?:[|&()`]|\\$)", bare[first : mark[0] if fed else last])
            and (quoted or not _RUNS_IN.search(line[start:end]))
        ):
            spans.append((start, end))
            if not fed:  # (a text an interpreter is handed is in no file)
                names |= {re.split(r"[\\/>]", word.strip("'\""))[-1] for word in words[1:]}
    rest, past = "", 0
    for start, end in sorted([*bodies, *spans]):
        rest, past = rest + line[past:start], max(past, end)
    rest = (rest + line[past:]).replace("<<", "  ")
    if not followed(rest) or _TAKES_UP.search(rest) or _GROUPED.search(QUOTED.sub("", rest)):
        return []
    for part in _PARTS.split(rest):
        words = _words(part.strip())
        leads = list(itertools.takewhile(_LEADS.fullmatch, words))
        led = " ".join(words[len(leads) :][:1]).strip("'\"")
        if re.split(r"[\\/]", led)[-1] in names - {""}:
            return []
        # (after a lead's option, the word may be its value: `sudo -u me ./x`; `! ./x`, `> log ./x`)
        runs = part if any(lead.startswith("-") for lead in leads) else led
        if every and re.search(r"[\\/$*?\[!<>]", runs) and not _INTERPRETS.fullmatch(led):
            return []
    return spans


# A `cd` to a full path that begins a line; a redirection that writes no file.
_BEGINS_IN = re.compile(
    r"(?i)\s*(?:cd|set-location)[ \t]++"
    r"(?:\"([^\"\n]+)\"[ \t\r]*+|'([^'\n]+)'[ \t\r]*+|([^\"'\n;&|]++))(?:&&|;|\n)\s*"
)
_TO_NOWHERE = re.compile(r"(?i)(?<!\S)[\d*]?>(?:&[12]|\s*/dev/null)(?=[\s;|)]|$)")
# PowerShell's `$null`: a variable of sh's where the line may set it, or changes folder.
_TO_NULL = re.compile(r"(?i)(?<!\S)[\d*]?>\s*\$null(?=[\s;|)]|$)")
_NULL_SET = re.compile(
    r"(?i)(?<![$\w/])null(?!\w)"
    r"|(?<![\w.-])(?:cd|chdir|pushd|popd|sl|(?:set|push|pop)-location)(?![\w.-])"
)


def _from_own(line: str, root: Path) -> str:
    """A line without the `cd`s it begins with into the folder it works in (`root`; `with_cwd`'s,
    and the agent's own `cd "<its tree>" && ...`), which change nothing; one into a folder below
    by its path from there: a full path's `\\` would leave the line's quotes unread."""
    at = ""
    while found := _BEGINS_IN.match(line):
        raw = found[1] or found[2] or found[3]
        path = raw.strip().replace("\\", "/").rstrip("/")
        folded = path.casefold()
        top = next((one for one in _tops(root) if f"{folded}/".startswith(f"{one}/")), None)
        # (a `\\` is sh's escape in a path with `/` - `.\\.` is `..` -, and a letter off Windows)
        escaped = "\\" in raw and ("/" in raw or sys.platform != "win32" or raw.endswith("\\"))
        if top is None or escaped:
            break
        below = path.split("/")[top.count("/") + 1 :]
        # (plain folders alone: a shell makes another of `~`, `$x`, `..`; `//` ends in none)
        if not all(re.fullmatch(r"[\w.-]+", one) and one.strip(".") for one in below):
            break
        at, line = f'cd "{"/".join(below)}"; ' if below else "", line[found.end() :]
    return at + line


def _done(line: str, root: Path | None) -> str:
    """A line for the looks at `.koloni`, read from the folder it works in (`_from_own`), without
    its redirections to nowhere, and without the text it only writes: a here-document's body
    handed to what keeps it as text (`_written_later` too), unless it runs something in it, a
    here-string written to a file. shortcut: a script written so by a part that begins its line,
    and run by the same line, is not seen, as in two."""
    line = _TO_NOWHERE.sub(" ", _from_own(line, root) if root else line)
    line = line if _NULL_SET.search(line) else _TO_NULL.sub(" ", line)
    bodies = [
        (start, end)
        for start, end, quoted in _data_bodies(line)
        if (quoted or not _RUNS_IN.search(line[start:end]))
        and _KEEPS_TEXT.match(line, line.rfind("\n", 0, start - 1) + 1)
    ]
    bodies += _written_later(line, bodies)
    return _blanked(line, [*bodies, *(found.span() for found in _WRITTEN.finditer(line))])


def _koloni_words(
    line: str, root: Path | None, runtime: Path | None
) -> Iterator[tuple[str, str, str]]:
    """Each word of a line that lands in a `.koloni` as the shell may open it (`_places`; sh's
    `.k\\oloni` too, and what a shell is handed in quotes, `_opened`): (its part, the word, where it
    lands). A `cd`'s own, and what an echo only says and hands to nothing, are none; nor is what is
    only printed, or an address of this machine that is asked (`_plain_said`)."""
    line = _plain_said(line)
    root, really = root or _NOWHERE, {}
    own = _configured(runtime) or str(RUNTIME)
    seen: set[tuple[str, str, str]] = set()
    for read in dict.fromkeys((line, re.sub(r"\\(?=[\w.])", "", line), _opened(line))):
        says = not _piped_on(read)
        for part, word, spelt, landed in _places(read, root, own, really):
            if not spelt or landed is None or (part, word, landed) in seen or _CD.match(part):
                continue
            runs = _RUNS_IN.search(part) or "(" in QUOTED.sub("", part)  # (`echo $(rm -rf x)`)
            said = _SAYS.match(part) if says and not runs else None
            if said and word not in part[said.end() :]:
                continue
            seen.add((part, word, landed))
            landed = landed.translate(_UNMARKS)
            if _in_koloni(landed, root):
                yield part.translate(_UNMARKS), word, landed


# git's word on whether it ignores a path: it opens nothing there, and runs nothing of a copy's.
_CHECKS = re.compile(
    r"\s*git(?:\.exe)?\s+check-ignore(?:\s+(?:[^\s\"'<>$`()]+|\"[^\"$`]*\"|'[^']*'))+\s*"
)


def _looks(part: str) -> bool:
    """Whether a part of a line only looks at what it names in a `.koloni`."""
    return _looks_only(part) or bool(_CHECKS.fullmatch(part))


# A quoted text right after what looks by a pattern: sed, a searcher, an operator of PowerShell's.
_QUOTED = r"\s+('[^'\n]*'|\"[^\"\n]*\")"
_PATTERN = re.compile(
    r"(?i)(?<![\w-])(?:sed|rg|grep|egrep|fgrep|sls|select-string|findstr)(?:\s+-[\w-]+)*" + _QUOTED
)
_OPERATOR = re.compile(
    r"(?i)(?<![\w-])(?:-[ci]?(?:replace|(?:not)?match|split)|-pattern)" + _QUOTED
)
# (PowerShell ends one at a curly quote too: with one in it, what stands after may run)
HERE_TEXT = re.compile("@'\r?\n[^\u2018-\u201b]*?\n'@")


def past_texts(line: str, powershell: bool) -> str:
    """A line with what looks like a script's text or a pattern in it blank - a here-string, the
    code an interpreter is handed, `_PATTERN` -, but one that names `.koloni`. Never a reason to
    run a line, only to have the judge read one a limit holds (`RiskJudgeMixin._limit_read`): what
    a shell makes of such a text no look at its words can tell. `powershell`: it runs the line; to
    sh its here-strings and operators are none, but words of the command before them."""
    spans = [found.span() for found in HERE_TEXT.finditer(line) if powershell]
    looks = (CODE, _PATTERN, _OPERATOR) if powershell else (CODE, _PATTERN)
    spans += [found.span(1) for look in looks for found in look.finditer(line)]
    spans += [(one.start, one.end) for one in heredocs(line) if _FED.search(one.head)]
    named = re.compile(f"(?i){_KOLONI}")
    return _blanked(line, [(a, b) for a, b in spans if not named.search(line[a:b])])


# The folder of its screenshots made, and nothing else: what an agent does before it puts a picture
# there (1 Jan 2027, live). Not the folder let free: the profile is one `..` away from it.
_MAKES_SHOTS = re.compile(
    r"(?i)\s*(?:mkdir|md|(?:new-item|ni)(?:\s+-force)?\s+-(?:itemtype|type)\s+directory)"
    r"(?:\s+-p|\s+-force)?(?:\s+-path)?\s+([\"']?)\.koloni[\\/]browser(?:[\\/]shots)?[\\/]?\1"
    r"(?:\s+-force)?\s*(\|\s*out-null\s*)?"
)


# What may take that path up again: sh's `$_` with a path after it, PowerShell's `$Error`, a text
# handed in (`xargs rm <<E`).
_TAKES_MADE = re.compile(r"(?i)\$\{?(?:_\}?[\"']?[\\/]|error\b)|<<|@[\"']")


def _makes_shots(line: str, piece: str) -> bool:
    """Whether a piece of a line only makes that folder, its path handed to nothing:
    thrown away, or `_alone`."""
    made = _MAKES_SHOTS.fullmatch(piece)
    return bool(made and not _TAKES_MADE.search(line) and (made[2] or _alone(line, piece)))


def reaches_shut(line: str, root: Path | None = None, runtime: Path | None = None) -> bool:
    """Whether a line (`with_cwd`'s) does more than look at KOLONİ's own in a `.koloni` (`shut`): a
    part with a word that lands there is no look (`commands._looks_only`: a git at work in a working
    copy neither), or the line hands on what it read; or, where it names
    `.koloni` and does more than look, one of those there by a path it builds (`_BUILT_SHUT`: a
    quoted text of words is none, a commit's message). A look that goes no further is no part of
    it (`_listed_alone`)."""
    return any(_shut_reached(one, root, runtime) for one in _both_ways(_done(line, root)))


# A sign of a regular expression whose marks no shell reads (`\w+`, `\p{L}`): after a `.*` it
# passed for a folder's name that is yet to be built (1 Jan 2027, live: a page's own line, mended by
# `.Replace(...)`, was refused). Read without its marks, as a name of one letter, so that what
# stands around it lands where it did. Not `\w*`, which fits `worktrees`, nor bash's `w+(orktrees)`.
_SIGN = re.compile(r"(\\(?:[dws](?=\+(?!\())|[pP](?=\{[A-Za-z]{1,2}\})))(?:\+|\{\w+\})")


def _shut_reached(line: str, root: Path | None, runtime: Path | None) -> bool:
    """`reaches_shut`, of one way to read a line."""
    if not re.search(f"(?i){_KOLONI}", _as_read(line)):  # (there `\p{a}` may be a format's field)
        line = _SIGN.sub(r"\1", line)
    line = "".join(
        " "
        if _looks(one.split("|")[0])
        and not _CD.match(one)
        and _alone(line, one)
        or _makes_shots(line, one)
        else one
        for one in re.split(f"({_CHAIN.pattern})", line)
    )
    text = as_own(line, root)
    named = re.search(f"(?i){_KOLONI}", _as_read(text))
    if (
        named
        and (
            any(one.search(_as_read(as_shell_splits(text))) for one in _BUILT_SHUT[:-1])
            or _BUILT_SHUT[-1].search(text)
            or _CODE_SHUT.search(_unread_code(text))
        )
        and not _looks_only(line)
    ):
        return True
    parts = {
        part
        for part, _w, landed in _koloni_words(line, root, runtime)
        if shut(landed, root or _NOWHERE)
    }
    return any(not _looks(part) for part in parts) or bool(parts) and _hands_on(line)


# What takes a folder it is handed away, or out: a delete, a move, an archive, a link to it, a loop
# over it, what a pipe hands it to; with `_WHOLE`'s recursive ones.
_DELETES = r"(?<!git )rm|del|erase|rd|rmdir|remove-item|ri|git\s+clean"
_TAKES = re.compile(
    rf"(?i)(?:^|[\s({{])(?:{_DELETES}|tar|zip|7z|7za|rar|compress-archive|robocopy|xcopy|rsync|scp"
    r"|mv|move|move-item|mi|ren|rename|rename-item|ln|mklink|xargs|for|foreach"
    r"|git\s+add\s(?:.*\s)?(?:-\w*f\w*|--force))(?:\.exe)?(?=\s|$)|junction|symboliclink"
)
_COPIES = re.compile(r"(?i)^\s*(?:cp|copy|copy-item|cpi|mv|move|move-item|mi|scp)(?:\.exe)?\s")
# (where it goes said apart: `cp -rt x .koloni`, `-Destination:x`, `x -Path .koloni`)
_INTO = re.compile(r"(?i)\s(?:-\w*t|--target|-(?:literal)?path)")
# What an archive or a copy is told to leave out.
_LEFT_OUT = re.compile(r"(?i)\s(?:--exclude(?:-\w+)?|-exclude|/xd)[\s=:]+\S+|\s-x\s+[^\s-]\S*\s*$")


def _is_profile(after: list[str]) -> bool:
    """Whether what follows `.koloni` may be a file of the browser's profile (`browser_own`) by its
    wildcards, short names and variables: `*/*/Cookies`, `t*/browser/profile-a/Cookies`. A document
    (`knowledge/*/guide.md`) is none."""
    if not after or after[-1].endswith(".md"):
        return False
    if "**" in after[:-1]:
        return any(fnmatch.fnmatchcase(name, after[-1]) for name in PROFILE_FILES)
    return any(
        len(after) >= len(place) + 2
        and all(
            fnmatch.fnmatchcase(name, got) or _BUILT.search(got)
            for name, got in zip(place, after, strict=False)
        )
        and (after[len(place)].startswith("profile") or bool(_BUILT.search(after[len(place)])))
        for place in (["browser"], ["tmp", "browser"])
    )


_BUILT = re.compile(r"[*?\[${}%!]|~\d")


def takes_koloni(
    line: str, root: Path | None, runtime: Path | None = None, searched: bool = False
) -> bool:
    """Whether a line takes a `.koloni` whole - the agents' working copies and their browser's
    profile with it - by where a path lands: `rm -rf .koloni`, `cd .koloni/plans; cp -r .. x`,
    `.koloni/*`; hands an interpreter code that names it whole; or reads what may be a file of that
    profile (`_is_profile`). A file put into it (`mv a.md .koloni`) is none. `searched`: a search
    or a listing of all of it too. Told the judge (`command_facts.KOLONI_ALL`); a limit where no
    judge is told (`command_facts.takes_whole`)."""
    line = _done(line, root)
    if re.search(rf"(?i){_KOLONI}[\\/]*[\"']", _unread_code(as_own(line, root))):
        return True
    root, piped = root or _NOWHERE, _piped_on(line)
    for part, word, landed in _koloni_words(line, root, runtime):
        if taken_whole(part, word, landed, root, piped and not _listed_alone(line, part)):
            return True
        if searched and _WHOLE.search(part) and any(map(_all_of, _in_koloni(landed, root))):
            return True
    return False


def _listed_alone(line: str, part: str) -> bool:
    """Whether what a part of a line lists goes no further than its own pipeline of filters,
    whatever the others pipe (`node a.js | node b.js; ls .koloni`): wherever it stands, plain words
    between two joins, in a line with no group, no shell (`_GROUPED`, `_TAKES_UP`) and no last word
    (`; rm $_`) that may take it up."""
    own = [one for one in _CHAIN.split(line) if part.strip() in one]
    return bool(own) and all(_alone(line, one) for one in own)


def _alone(line: str, piece: str) -> bool:
    """`_listed_alone` of a whole piece of a line, between two joins."""
    return (
        bool(re.fullmatch(r"[\w\s./|-]+", piece))
        and all(map(_filters, piece.split("|")[1:]))
        and not _takes_up(line)
    )


@functools.lru_cache(maxsize=8)  # (asked for each part of a line)
def _takes_up(line: str) -> bool:
    """Whether a line may take up what a part of it writes past that part's own pipeline."""
    return bool(
        any(one.lstrip().startswith("|") for one in line.splitlines())
        or _TAKES_UP.search(line)
        or _GROUPED.search(QUOTED.sub("", line))
        or _LAST_WORD.search(line)
    )


def _all_of(after: list[str]) -> bool:
    """Whether what follows `.koloni` is nothing, or stars: all of it."""
    return not after or not after[0].strip("*")


def taken_whole(part: str, word: str, landed: str, root: Path, piped: bool = False) -> bool:
    """`takes_koloni` of one word of a part of a line, where it lands."""
    after = _in_koloni(landed, root)
    if any(map(_is_profile, after)):
        return True
    if not any(map(_all_of, after)) or word not in _LEFT_OUT.sub(" ", part):
        return False
    if re.search(r"(?:^|[\\/])\.\*", word):
        return bool(re.search(rf"(?i)(?:^|[\s({{])(?:{_DELETES})\s", part))
    if _looks_only(part):
        return piped
    last = (_words(part.strip()) or [""])[-1].strip("'\"")
    into = last == word.strip("'\"") and not _INTO.search(part)  # (`mv .koloni ../.koloni` is none)
    if _COPIES.search(part) and into and len(part.split()) > 2 and after == [[]]:
        return False
    # (`cp .koloni/*/x`: files, no `-r`)
    copied = _COPIES.search(part) and [] not in after and not landed.endswith(".md")
    return bool(copied or _TAKES.search(part) or _WHOLE.search(part)) and not re.match(
        r"(?i)\s*(?:du|tree)\s(?!.*\s-o)", part
    )


def link_changes(line: str, piece: str) -> bool:
    """Whether a line may do more than look at what a link's name `piece` leads to in KOLONİ's code
    (`command_facts._lands_in_data`): a part that names it - each after a `cd` into it, every one
    where none does (the line's own folder) - is no plain read, or the line hands it on."""
    parts = [part for part in _PARTS.split(line) if part.strip()]
    first = re.split(r"[\\/]", piece)[0]
    named = [at for at, part in enumerate(parts) if first in part]
    entered = next((at for at in named if _CD.match(parts[at])), None if named else 0)
    looked = parts[entered:] if entered is not None else [parts[at] for at in named]
    reads = all(_CD.match(part) or only_reads(part.strip()) for part in looked)
    return not reads or _hands_on(line)
