"""What a knowledge is learned from, without the keys that stand in it."""

import re

from app.llm import raw
from app.shell.commands import hide_keys

_MARK = re.compile(r"(-----(?:BEGIN|END) [A-Z0-9 ]*PRIVATE KEY-----)")


def keyless(text: str) -> str:
    """A file's text as it goes to a model and is kept: the keys in it hidden by their shape, as in
    a search's lines (`hide_keys`), and nothing else - line for line, as a scan names its lines. Cut
    at a private key's marks first, so that a text full of them takes no longer than another. One
    with no end is hidden to the end of the text: a file may hold a key cut off."""
    parts = _MARK.split(text)  # (a text, a mark, a text, …)
    inside = False
    for at, one in enumerate(parts):
        if at % 2:
            inside = one.startswith("-----BEGIN")
        else:
            parts[at] = re.sub(r"[^\r\n]+", raw.HIDDEN, one) if inside else hide_keys(one)
    return "".join(parts)


def keyless_bytes(data: bytes) -> bytes:
    """A file's bytes so; one that is not UTF-8 keeps every byte that is no key's."""
    return keyless(data.decode("utf-8", "surrogateescape")).encode("utf-8", "surrogateescape")
