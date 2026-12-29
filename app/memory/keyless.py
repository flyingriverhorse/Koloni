"""What a knowledge is learned from, without the keys that stand in it."""

import re

from app.llm import raw
from app.shell.commands import hide_keys

_MARK = re.compile(r"(-----(?:BEGIN|END) [A-Z0-9 ]*PRIVATE KEY-----)")
_LINE = re.compile(r"[^\r\n]+")
# A line of a private key: 40 of its letters in a row, or nothing but them without what a program or
# a comment puts around them (`_bare`), or the head of an old one's - or an empty line between.
_LETTERS = re.compile(r"[A-Za-z0-9+/]{40}")
_KEYS_OWN = re.compile(r"(?:[A-Za-z0-9+/]{16,}={0,2})?|(?:Proc-Type|DEK-Info):.*")
_KEYS_LAST = re.compile(r"[A-Za-z0-9+/]+={0,2}")  # (its last line can be short)


def _bare(line: str) -> str:
    return line.replace(r"\n", " ").strip(" \t\"'`,;#*>|+\\")


def _cut_off(text: str) -> str:
    """What follows a private key's first line where it has no last one: the lines that are a
    key's hidden, up to the first that is not - a text can name such a line and hold no key."""
    end, key = 0, False
    for line in _LINE.finditer(text):
        bare = _bare(line[0])
        own = _LETTERS.search(line[0]) or _KEYS_OWN.fullmatch(bare)
        if own or (key and _KEYS_LAST.fullmatch(bare)):
            end = line.end()
        if not own:
            break
        key = bool(bare)
    return _LINE.sub(lambda one: raw.HIDDEN if _bare(one[0]) else one[0], text[:end]) + hide_keys(
        text[end:]
    )


def keyless(text: str) -> str:
    """A file's text as it goes to a model and is kept: the keys in it hidden by their shape, as in
    a search's lines (`hide_keys`), and nothing else - line for line, as a scan names its lines. Cut
    at a private key's marks first, so that a text full of them takes no longer than another. One
    with no end may be cut off, or only be named (`_cut_off`)."""
    parts = _MARK.split(text)  # (a text, a mark, a text, …)
    for at in range(0, len(parts), 2):
        if not (at and parts[at - 1].startswith("-----BEGIN")):
            parts[at] = hide_keys(parts[at])
        elif at + 1 < len(parts) and parts[at + 1].startswith("-----END"):
            parts[at] = _LINE.sub(raw.HIDDEN, parts[at])
        else:
            parts[at] = _cut_off(parts[at])
    return "".join(parts)


def keyless_bytes(data: bytes) -> bytes:
    """A file's bytes so; one that is not UTF-8 keeps every byte that is no key's."""
    return keyless(data.decode("utf-8", "surrogateescape")).encode("utf-8", "surrogateescape")
