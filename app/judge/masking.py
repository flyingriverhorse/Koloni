"""An agent's or a model's words, or a quote of the user's, as KOLONİ keeps them on record.
Among them: the Orchestrator's reason for a card or a To-do task, a judge's sentence, a plan's
step, a noted decision. They are made whole (a lone surrogate becomes the replacement
character); what nobody sees is taken out (a secret split by a zero-width space is one again);
every secret is masked as the decision log masks what it shows (`decisions.said`): those KOLONİ
knows and those known by their shape (a Bearer token, a password in an address, a value given to
a secret's name); and the words are put on one line. This comes before any cut: a secret cut in
half would no longer be known to hide.
shortcut: `decisions.said` keeps its own copy of the same reading; have it call `masked`."""

import unicodedata
from collections.abc import Iterable

from app.judge import whole
from app.llm import raw

# What shows as nothing and is no Cf: a braille blank, a Hangul filler (`stories.BLANK_LOOKING`),
# the combining grapheme joiner and the emoji variation selector.
_UNSEEN = frozenset("\u2800\u3164\uffa0\u115f\u1160\u034f\ufe0f")


def _shows(ch: str) -> bool:
    """Whether a character shows: not a format one, a control one but whitespace, or `_UNSEEN`."""
    kind = unicodedata.category(ch)
    return not (kind == "Cf" or kind == "Cc" and not ch.isspace() or ch in _UNSEEN)


def _hide(text: str, also: tuple[str, ...] = ()) -> str:
    """`text` with secrets hidden by their shape as `commands.OutputMask.hide` hides them, but with
    the secrets KOLONİ checks (`raw.known`) in place of every value it masks where text is shown:
    a kept reason keeps an MCP server's `production` readable. `also`: more secrets, hidden in the
    same pass.
    shortcut: the shapes are OutputMask's, listed again; give it the set to use if they part."""
    from app.shell.commands import (  # (as `masked`)
        _ADDRESS_PASSWORD,
        _ASSIGNED,
        _BEARER,
        _PEM,
        _TOKENS,
    )

    text = _TOKENS.sub(raw.HIDDEN, raw.hide(text, [*also, *raw.known()]))
    text = _BEARER.sub(rf"\g<1>{raw.HIDDEN}", text)
    text = _PEM.sub(rf"\g<1>\n{raw.HIDDEN}\n\g<2>", text)
    text = _ASSIGNED.sub(rf"\g<1>{raw.HIDDEN}", text)
    return _ADDRESS_PASSWORD.sub(rf"\g<1>{raw.HIDDEN}\g<2>", text)


def masked(text: str, also: Iterable[str] = ()) -> str:
    """`text` as it may be kept on record: whole, what nobody sees taken out, its secrets masked,
    and on one line (the module says why). It is masked again once on one line: a secret with a
    space in it may have been written across a line break. `also`: more secrets to hide (a turn's,
    as they are looked for), in the same pass as KOLONİ's own; one that overlaps a known one
    leaves nothing of either in sight. (`app.shell.commands` is imported only when this is called:
    `app.judge`, which `app.db` imports, calls this.)"""
    more = tuple(also)
    return _hide(" ".join(masked_lines(text, more).split()), more)


def masked_lines(text: str, also: tuple[str, ...] = ()) -> str:
    """`masked` with its lines and spaces kept, for words whose lines mean something (a table).
    shortcut: a secret with a space in it, written across a line break, is not seen here."""
    return _hide("".join(ch for ch in whole(text) if _shows(ch)), also)
