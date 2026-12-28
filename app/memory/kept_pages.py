"""The pages a knowledge's last learning read, as KOLONİ kept them, for the user to read on the
Sources page. A page is named by its place in learned.json's list, never by a path."""

import functools
import json
import re
import unicodedata

from app.memory import knowledge
from app.toolbox import web

TITLE_CHARS = 120
_MARKS = re.compile(r"^[\s#>*_`=\-]+|[\s#*_`]+$")  # (markdown's, around a title's words)


def _folded(text: str) -> str:
    """Text to look words up in: no case, no accents, and ı is an i (as `shell/fold.ts`)."""
    plain = unicodedata.normalize("NFD", text.casefold())
    return "".join(ch for ch in plain if not unicodedata.combining(ch)).replace("ı", "i")


# shortcut: one knowledge's pages are held at a time, all their text; read only the opened page's
# parts if hundreds of long pages are felt.
@functools.lru_cache(maxsize=1)
def _texts(root: str, where: str, record: str) -> dict[str, dict]:
    """The text kept of each page, by its source - read once for its learning (`record`: its
    learned.json, as JSON)."""
    return knowledge._kept_texts(root, where, json.loads(record))


def _listed(root: str, known: dict) -> list[tuple[str, str | None]]:
    """Every page in learned.json's list, in its order: its source, and the text kept of it."""
    record = knowledge.learned(root, known) or {}
    kept = _texts(root, knowledge.folder_of(known), json.dumps(record))
    pages = record.get("pages")
    sources = [
        str(one.get("source", "")) if isinstance(one, dict) else ""
        for one in (pages if isinstance(pages, list) else [])
    ]
    return [(one, kept.get(web._line(one, 300), {}).get("text")) for one in sources]


def _title(text: str | None) -> str | None:
    """The first line of a page's text that has a word in it, without markdown's marks."""
    for line in (text or "").splitlines():
        if named := _MARKS.sub("", line):
            return named[:TITLE_CHARS]
    return None


def pages(root: str, known: dict, find: str = "") -> list[tuple[int, str | None]]:
    """Each page's place in the list and its title; only those with `find` in their address or
    their text, where it is given."""
    asked = _folded(find.strip())
    return [
        (at, _title(text))
        for at, (source, text) in enumerate(_listed(root, known))
        if not asked or asked in _folded(f"{source}\n{text or ''}")
    ]


def page(root: str, known: dict, at: int) -> tuple[str, str | None] | None:
    """One page by its place in the list: its source and its text; None where there is none."""
    listed = _listed(root, known)
    return listed[at] if 0 <= at < len(listed) else None
