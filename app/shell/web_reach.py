"""What of a command reaches the internet (`reaches_network`), and why it is not run while a web
tool is off on the Tools page (`web_off_reason`) - out of `app.shell.commands`, which it reads."""

import re
from collections.abc import Iterable

from app.shell.commands import (
    _INSTALLERS,
    _SENDING_PROGRAMS,
    _SENDING_WORDS,
    _as_word,
    _commands_in,
    _git_sub,
    _installs_part,
    _module_run,
    _program,
    _readings,
    installs,
)
from app.shell.read_edges import NET_PATH

# What reaches the internet from a command: `_SENDING_PROGRAMS` and these, as
# whole words anywhere in the line - inside `powershell -Command "..."` too, but not as a part
# of a path or a file's name (`tests/aws/x.py`, `docs/curl.md`) - by a program's path where a
# part runs it (`C:\Windows\System32\curl.exe`), .NET's web classes, or an address.
# shortcut: words, not a parser or a sandbox: a script that fetches, an alias, a variable or an
# encoded command is not seen; `curl localhost`, `pip uninstall`, `git submodule status` and a
# word in a message (`git commit -m "nc"`) are carded too. The real cut would be a sandbox with no
# network: KOLONİ has none of its own.
_NET_PROGRAMS = _SENDING_PROGRAMS | {
    "ssh",
    "telnet",
    "start-bitstransfer",
    "test-netconnection",
    "tnc",
    "winget",
    "choco",
    "scoop",
    "install-module",
    "install-package",
    "save-module",
}
_NETWORK = re.compile(
    r"(?<![\w\\/-])(?:"
    + "|".join(map(re.escape, sorted(_NET_PROGRAMS, key=len, reverse=True)))
    + r")(?![\w\\/-]|\.(?!exe\b)\w)"
    r"|\bnet\.(?:webclient|httpwebrequest|webrequest|http|sockets)\b"
    r"|\b(?:https?|ftp)://[^\s'\"`]*",
    re.IGNORECASE,
)
_GIT_REACHES = frozenset({"clone", "fetch", "pull", "push", "ls-remote", "submodule", "lfs"})
# Windows' own tools that download only with these switches (`certutil -hashfile` stays).
_DOWNLOAD_SWITCHES = {"certutil": {"urlcache", "verifyctl"}, "bitsadmin": {"transfer", "addfile"}}
WEB_OFF = (
    "web is off on the Tools page ({tool} is off); this command reaches the internet: "
    "{what} - asked at every level"
)


def reaches_network(command: str) -> str:
    """What in a command reaches the internet - a program, an address, a git fetch, a package
    install or download, a word that publishes (`npm publish`) or bash's `/dev/tcp/`; "" for none.
    A package manager's part reaches it where any of its words is an install verb of its own
    (`_reaches_by_word`: no carve-out - `pip install --dry-run x` resolves from the index too).
    A continued line is read as `_readings` reads it."""
    return next((found for line in _readings(command) if (found := _reaches_of(line))), "")


def _reaches_by_word(words: list[str]) -> bool:
    """Whether a package manager's part holds one of its install verbs anywhere (`uv pip compile`,
    `npm run install`, `pip show install`: over-asks, never fewer)."""
    words = _module_run(words) or words
    program = _program(words[0])
    verbs = _INSTALLERS["pip"] if program.startswith("pip") else _INSTALLERS.get(program, set())
    return any(word.casefold() in verbs or program == "uv" and word == "pip" for word in words[1:])


def _reaches_of(command: str) -> str:
    """What in one reading of a line reaches the internet (`reaches_network`); "" for none."""
    if found := _NETWORK.search(command) or NET_PATH.search(f"{command}\n{_as_word(command)}"):
        return found[0]
    for words in (words for words in _commands_in(command) if words):
        program, sub = _program(words[0]), _git_sub(words)[0]
        said = {word.lower().lstrip("-") for word in words[1:]}
        if program in _NET_PROGRAMS or _DOWNLOAD_SWITCHES.get(program, set()) & {
            word.lower().lstrip("-/") for word in words[1:]
        }:
            return program
        if sub in _GIT_REACHES:
            return f"git {sub}"
        # (an install of the part as a line - its quoted words kept: `git commit -m "run (npm
        # ci) first"` - and of its words split at their spaces: `"pip install" x`)
        quoted = " ".join(f'"{word}"' if re.search(r"\s", word) else word for word in words)
        split = " ".join(words).split()
        if (
            installs(quoted)
            or split
            and _installs_part(split)
            or _reaches_by_word(words)
            or program in ("pip", "pip3")
            and "download" in said
        ):
            return "a package install"
        if (sending := _SENDING_WORDS & said) and sub != "stash":  # (`git stash push` stays)
            return f"{program} {sorted(sending)[0]}"
    return ""


def web_off_reason(command: str, off: Iterable[str]) -> str:
    """Why a command is asked at every level, Full auto too, and refused where nobody watches:
    a web tool is off on the Tools page (either: a command can search or fetch) and it reaches
    the internet; "" while both are on, or for one that does not."""
    tool = next((name for name in ("http_request", "web_search") if name in off), None)
    what = reaches_network(command) if tool else ""
    return WEB_OFF.format(tool=tool, what=what) if what else ""
