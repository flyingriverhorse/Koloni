"""Which folder "home" is: the user's own, or the one KOLONİ gave a CLI (`CLI_HOME`)."""

import contextlib
import contextvars
import os
from collections.abc import Generator
from pathlib import Path


def _home() -> Path:
    # The user's own, from the environment: not what a test (or a library) made of
    # Path.home() - a secret is where it really is.
    return Path(os.path.expanduser("~"))


# The home a CLI's own tools run in, while what they would do is looked at (`at_home`), where
# KOLONİ gave it another than the user's (agy): `~` leads there, not to the user's.
CLI_HOME: contextvars.ContextVar[str | None] = contextvars.ContextVar("cli_home", default=None)


@contextlib.contextmanager
def at_home(home: Path) -> Generator[None]:
    """What is asked in here is asked for a CLI whose home is `home` (`CLI_HOME`)."""
    before = CLI_HOME.set(str(home))
    try:
        yield
    finally:
        CLI_HOME.reset(before)


def home_of(named: str) -> str:
    """A path with "~" for the home folder, as Claude Code reads one ("~", "~/", "~\\"), or
    with %USERPROFILE%, written out (`CLI_HOME`'s, where one is set); any other as it is."""
    home = CLI_HOME.get() or str(_home())
    if named == "~" or named.startswith(("~/", "~\\")):
        return home + named[1:]
    if named[:13].upper() == "%USERPROFILE%" and named[13:14] in ("", "/", "\\"):
        return home + named[13:]
    return named
