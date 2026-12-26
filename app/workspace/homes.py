"""Which folder "home" is: the user's own, or the one KOLONİ gave a CLI (`CLI_FOLDERS`)."""

import contextlib
import contextvars
import os
from collections.abc import Generator, Mapping
from pathlib import Path
from types import MappingProxyType


def _home() -> Path:
    # The user's own, from the environment: not what a test (or a library) made of
    # Path.home() - a secret is where it really is.
    return Path(os.path.expanduser("~"))


# The folders KOLONİ gave a CLI by a variable (NAME -> folder: agy's USERPROFILE and HOME, an
# account's CLAUDE_CONFIG_DIR), while what one of its own tools would do is looked at (`given_to`):
# its commands have them too, KOLONİ's own do not.
CLI_FOLDERS: contextvars.ContextVar[Mapping[str, str]] = contextvars.ContextVar(
    "cli_folders", default=MappingProxyType({})
)
HOMES_OF_A_USER = ("USERPROFILE", "HOME")


@contextlib.contextmanager
def given_to(env: Mapping[str, str]) -> Generator[None]:
    """What is asked in here is asked for a CLI started with `env`: of it, the folders KOLONİ gave
    it (`CLI_FOLDERS`) - what stands so in KOLONİ's own environment is the user's."""
    before = CLI_FOLDERS.set(
        {
            name.upper(): value
            for name, value in env.items()
            if os.path.isabs(value) and os.pathsep not in value and os.environ.get(name) != value
        }
    )
    try:
        yield
    finally:
        CLI_FOLDERS.reset(before)


@contextlib.contextmanager
def users_home() -> Generator[None]:
    """What is asked in here is read with the user's own home, whatever home the CLI was given."""
    given = CLI_FOLDERS.get()
    before = CLI_FOLDERS.set({k: v for k, v in given.items() if k not in HOMES_OF_A_USER})
    try:
        yield
    finally:
        CLI_FOLDERS.reset(before)


def cli_home() -> str | None:
    """The home folder KOLONİ gave the CLI that is asked for; None where it has the user's."""
    given = CLI_FOLDERS.get()
    return next((given[name] for name in HOMES_OF_A_USER if name in given), None)


def not_the_users() -> str:
    """What a CLI whose home is KOLONİ's is told of it: it would answer of that one as the user's
    (seen live, agy 1.6.4, 26 Dec 2026)."""
    return (
        "In your commands ~ and USERPROFILE (HOME) are a folder KOLONİ made for this run, not the "
        f"user's home, which is {_home()}: if you mean that, write its path out."
    )


def home_of(named: str) -> str:
    """A path with "~" for the home folder, as Claude Code reads one ("~", "~/", "~\\"), or
    with %USERPROFILE%, written out (`cli_home`, where there is one); any other as it is."""
    home = cli_home() or str(_home())
    if named == "~" or named.startswith(("~/", "~\\")):
        return home + named[1:]
    if named[:13].upper() == "%USERPROFILE%" and named[13:14] in ("", "/", "\\"):
        return home + named[13:]
    return named
